from ancsearch import index, maintenance, validate
from ancsearch.export.gedcom import export


def test_validate_clean(imported):
    store, _ = imported
    r = validate.run(store)
    assert r.ok, r.errors


def test_validate_catches_chronology(imported):
    store, _ = imported
    p = store.load("0")
    p.data["vitals"]["birth"]["date"] = "1950"
    store.save("0", p.data)
    r = validate.run(store)
    assert any("gap" in e for e in r.errors)


def test_index_search(imported):
    store, _ = imported
    assert index.rebuild(store) == 12
    hits = index.search(store, "carpent")
    assert [h["address"] for h in hits] == ["0-M"]
    assert index.search(store, "Springfield")[0]["address"] == "0"


def test_rename_branch(imported):
    store, _ = imported
    plan = maintenance.rename(store, "0-M1", "0-M2", dry_run=True)
    assert ("0-M1-1.yaml", "0-M2-1.yaml") in plan
    maintenance.rename(store, "0-M1", "0-M2", dry_run=False)
    assert store.exists("0-M2-1") and store.exists("0-M2S1") and not store.exists("0-M1")


def test_alias_resolution(imported):
    store, _ = imported
    store.write_alias("0-FM", "0-MM", note="pedigree collapse test")
    assert store.resolve("0-FM") == "0-MM"
    assert validate.run(store).ok


def test_export_gedcom(imported):
    store, _ = imported
    text = export(store)
    assert text.count(" INDI") == 12
    assert "Living /Example/" in text


def test_web_smoke(imported):
    from ancsearch.web.app import create_app
    store, _ = imported
    c = create_app(store).test_client()
    assert c.get("/").status_code == 200
    g = c.get("/api/graph").get_json()
    assert len(g["elements"]["nodes"]) == 12
    page = c.get("/p/0-M").get_data(as_text=True)
    assert "Thomas Lee Example" in page and "0-MM" in page
    r = c.post("/p/0-M/edit", data={"yaml": "identity: [broken"})
    assert r.status_code == 200 and b"error" in r.data
    r = c.post("/p/0-MM/add/father")
    assert r.status_code == 302 and store.exists("0-MMM")
    assert c.get("/search?q=Ruth").status_code == 200
    home = c.get("/").get_data(as_text=True)
    assert 'class="pedigree vertical"' in home and "/tree/0-M" in home      # pedigree is the home page
    ped = c.get("/tree/0-M?gens=5").get_data(as_text=True)
    assert "/tree/0-MM" in ped and "vtoggle" in ped              # vertical tree, ancestors fold per person
    assert c.get("/family/0-M").status_code == 302               # family view retired: goes to the person page
    assert c.get("/network").status_code == 200
    ppl = c.get("/people").get_data(as_text=True)
    assert "Example" in ppl and "/tree/0-MM" in ppl
    prof = c.get("/p/0-MM").get_data(as_text=True)
    assert "Facts and events" in prof and "Family members" in prof
    assert c.get("/tree/9-9").status_code == 404


def test_timeline_and_dates():
    from ancsearch.web.views import parse_date, initials
    assert parse_date("16 Dec 1961") == (1961, 12, 16)
    assert parse_date("abt 1830") == (1830, 0, 0)
    assert parse_date("1950-03-26") == (1950, 3, 26)
    assert initials("Mary Ann Example") == "ME" and initials("") == "?"


def test_merge_duplicate_root(imported):
    from ancsearch.profiles import blank
    from ancsearch.tree import build
    store, _ = imported
    d = blank("William", "Example", "M")
    d["vitals"] = {"birth": {"date": "1931"}, "death": {"date": "2000", "place": "Example Town"}}
    store.save("2", d, backup=False)
    notes = maintenance.merge(store, "2", "0-MM")
    assert notes == ["birth year 1930 vs 1931 (merged 2)"]
    assert store.resolve("2") == "0-MM"
    mm = store.load("0-MM").data
    assert mm["vitals"]["death"]["place"] == "Example Town"
    assert mm["vitals"]["birth"]["alternatives"][0]["date"] == "1931"
    assert validate.run(store).ok


def test_alias_position_adds_parent_links(imported):
    from ancsearch.profiles import blank
    from ancsearch.tree import build
    store, _ = imported
    store.save("1-1", blank("Kid", "Person", "M"), backup=False)
    store.write_alias("1-1", "0-M1")        # 0-M1 is also child of root 1
    g = build(store)
    assert "1" in g.parents["0-M1"]


def test_graft_merges_and_moves(imported):
    from ancsearch.profiles import blank
    store, _ = imported
    # an import wrongly filed William's father as Thomas's partner's father, with a child
    store.save("0-MS1M", blank("", "", "M"), backup=False)              # unnamed placeholder
    store.save("0-MS1MF", blank("Greta", "Example", "F"), backup=False)
    store.save("0-MS1M-1", blank("Otto", "Example", "M"), backup=False)
    plan = maintenance.graft(store, "0-MS1M", "0-MM", dry_run=True)
    assert ("0-MS1M", "0-MM", "merge") in plan
    assert ("0-MS1MF", "0-MMF", "move") in plan
    # child of 0-MS1M (K0 with 0-MS1F) becomes a K0 child of 0-MM = a new sibling of 0-M;
    # index 1 is taken by John (0-M1), so it gets the next free index
    assert ("0-MS1M-1", "0-M2", "move") in plan
    maintenance.graft(store, "0-MS1M", "0-MM", dry_run=False)
    assert store.exists("0-MMF") and store.exists("0-M2") and not store.exists("0-MS1M")
    assert store.load("0-M1").name == "John Example"
    assert validate.run(store).ok


def test_male_surname_mismatch_not_positional():
    from ancsearch.place import Person, is_match
    from ancsearch.profiles import Profile, blank
    from ancsearch.paths import Address
    p = Profile(Address.parse("0-M1"), None, blank("Charles", "Sample", "M"))
    assert not is_match(p, Person("x", given="Charles", surname="Other", sex="M"), strict=False)
    q = Profile(Address.parse("0-F"), None, blank("Mary", "Sample", "F"))
    assert is_match(q, Person("y", given="Mary", surname="Example", sex="F"), strict=False)


def test_graft_renumbers_partner_and_children_together(imported):
    from ancsearch.profiles import blank
    from ancsearch.tree import build
    store, _ = imported
    # destination already has a placeholder partner S1
    store.save("0-M1S2", blank("", "", "F"), backup=False)
    store.save("1", blank("John", "Example", "M"), backup=False)         # misfiled copy of 0-M1
    store.save("1-S1", blank("Lena", "Wed", "F"), backup=False)
    store.save("1-1", blank("Kid", "Example", "M"), backup=False)
    maintenance.graft(store, "1", "0-M1", dry_run=False)
    g = build(store)
    lena = next(a for a, p in g.nodes.items() if p.name == "Lena Wed")
    kid = next(a for a, p in g.nodes.items() if p.name == "Kid Example")
    assert g.parents[kid] == {"0-M1", lena}


def test_whole_tree_lines(imported):
    from ancsearch.web.app import create_app
    store, _ = imported
    p = store.load("0-MM")
    p.data["research"]["descends_from"] = [{"address": "1", "status": "hypothesis", "gap": "~2 generations"}]
    store.save("0-MM", p.data)
    p = store.load("0")
    p.data["genetics"] = {"haplogroups": {"y": {"value": "R-M269", "status": "inferred"},
                                          "mt": {"value": "H1", "status": "inferred"}}}
    store.save("0", p.data)
    c = create_app(store).test_client()
    d = c.get("/api/lines").get_json()                               # default: the two direct lines only
    assert {n["id"] for n in d["nodes"]} == {"0", "0-M", "0-MM", "1", "0-F"}
    assert {n["id"]: n["side"] for n in d["nodes"]}["1"] == "father"
    p = store.load("0-MM")
    p.data["research"]["descends_from"][0]["waypoints"] = [{"label": "Y branch ancestor", "when": "c. 1700"}]
    store.save("0-MM", p.data)
    assert "note" in d["nodes"][0]                                   # placeholders explain themselves
    d = c.get("/api/lines").get_json()                               # a waypoint sits inside the gap
    cols = {n["id"]: n["col"] for n in d["nodes"]}
    assert cols["wp:0-MM:0"] == 3 and cols["1"] == 4
    assert {"source": "wp:0-MM:0", "target": "1", "kind": "gap", "label": ""} in d["edges"]
    assert {"source": "1", "target": "hap:y", "kind": "haplo"} in d["edges"]
    del p.data["research"]["descends_from"][0]["waypoints"]
    store.save("0-MM", p.data)
    d = c.get("/api/lines?branches=1").get_json()                    # every direct ancestor
    pos = {n["id"]: (n["col"], n["lane"]) for n in d["nodes"]}
    assert pos["0"] == (0, 0)
    assert pos["0-M"][1] < 0 < pos["0-F"][1]                       # father's side above, mother's below
    assert pos["0-MM"] == (2, pos["0-M"][1])                       # Y line runs along one row
    assert pos["1"] == (3, pos["0-M"][1])                          # continued across the research gap
    assert pos["0-MF"][0] == 2 and pos["0-M"][1] < pos["0-MF"][1] < 0
    assert {"source": "0-MM", "target": "1", "kind": "gap", "label": "~2 generations"} in d["edges"]
    y = next(t for t in d["terminals"] if t["kind"] == "y")
    assert y["col"] > max(c for c, _ in pos.values()) and y["lane"] == pos["0-M"][1]
    assert {"source": "1", "target": "hap:y", "kind": "haplo"} in d["edges"]
    loc = c.get("/api/local/0-M").get_json()
    roles = {n["id"]: (n["role"], n["y"]) for n in loc["nodes"]}
    assert roles["0-M"] == ("focus", 0.0) and roles["0-MM"][1] == -1.0 and roles["0"] == ("child", 1.0)
    assert c.get("/api/local/0-MM").get_json()["nodes"][1]["id"] == "1"   # gap anchor shown above
    assert c.get("/network/all").status_code == 200
    p = store.load("0-MM")
    p.data["research"]["descends_from"] = [{"status": "hypothesis"}]
    from ancsearch.profiles import validate_data
    assert any("descends_from" in e for e in validate_data(p.data))


def test_map_birthplaces(tmp_path):
    from ancsearch.web import views
    gaz = {"springfield, example county, usa": (40.0, -90.0), "usa": (39.0, -98.0)}
    assert views.locate_place(gaz, "Springfield,  Example County, USA (per family bible)") == (40.0, -90.0, True)
    assert views.locate_place(gaz, "Shelbyville, Other County, USA") == (39.0, -98.0, False)     # falls back to the country
    assert views.locate_place(gaz, "Atlantis") is None
    f = tmp_path / "places.yaml"
    f.write_text('"Springfield, Example County, USA": [40.0, -90.0]\nbad: nope\n')
    assert views.load_gazetteer(f) == {"springfield, example county, usa": (40.0, -90.0)}
    assert views.load_gazetteer(tmp_path / "none.yaml") == {}


def test_map_view(imported):
    from ancsearch.web.app import create_app
    store, _ = imported
    p = store.load("0-M")
    p.data["vitals"]["birth"] = {"date": "1950", "place": "Springfield, Example County, USA", "inferred": True}
    store.save("0-M", p.data)
    (store.ws.research / "places.yaml").write_text('"Example County, USA": [40.0, -90.0]\n')
    c = create_app(store).test_client()
    assert c.get("/map").status_code == 200
    d = c.get("/api/map").get_json()
    father = next(l for l in d["lines"] if l["key"] == "ff")["people"][0]
    assert (father["id"], father["lat"], father["lon"], father["approx"]) == ("0-M", 40.0, -90.0, True)
    assert father["inferred"] is True and b"inferred" in c.get("/p/0-M").data
    assert c.get("/static/world.json").get_json()["land"]


def test_lineage_stacks(imported):
    from ancsearch.web.app import create_app
    store, _ = imported
    for a, hg in (("0-M", {"y": {"value": "R-M269", "status": "observed"}, "mt": {"value": "K1", "status": "observed"}}),
                  ("0-F", {"mt": {"value": "H1", "status": "observed"}})):
        p = store.load(a)
        p.data["genetics"] = {"haplogroups": hg}
        store.save(a, p.data)
    c = create_app(store).test_client()
    assert c.get("/lineage").status_code == 200 and c.get("/network").status_code == 200
    d = c.get("/api/lineage").get_json()
    lines = {l["key"]: l for l in d["lines"]}
    assert list(lines) == ["ff", "fm", "mf", "mm"] and d["root"]["id"] == "0"
    assert lines["ff"]["parent"]["id"] == "0-M" and lines["ff"]["chain"][0]["id"] == "0-MM"
    assert lines["ff"]["terminal"]["value"] == "R-M269"          # the father's Y
    assert lines["fm"]["terminal"]["value"] == "K1"              # the father's mt is his mother's line
    assert lines["mm"]["terminal"]["value"] == "H1"
    assert lines["mf"]["terminal"] is None                       # a mother carries no Y


def test_research_loop(imported, tmp_path):
    from ancsearch import tree
    from ancsearch.research import Ledger, apply_findings, frontier
    from ancsearch.sources import Catalog
    store, _ = imported
    lg = Ledger.of(store.ws)
    a = lg.add(source="example-archive", outcome="todo", who=["0-MM"], topic="parents", next="county marriage index")
    b = lg.add(source="example-archive", outcome="nothing", who=["0-MM"], query="marriage index 1850-1870", closes=[a["id"]])
    assert (a["id"], b["id"]) == ("L-000001", "L-000002") and lg.open_leads() == []
    lg.add(source="state census", outcome="todo", who=["0-MM"])
    assert len(lg.open_leads()) == 1 and len(lg.for_address("0-MM")) == 3
    rows = frontier(tree.build(store), "0", lg, Catalog(store.ws).data)
    row = next(r for r in rows if r["address"] == "0-MM")
    assert row["searches"] == 1 and row["open_leads"] == 1 and row["line"] == "ff"
    (tmp_path / "page.txt").write_text("Baptised: Josiah son of Amos Example and Ruth his wife")
    f = tmp_path / "R1-example.yaml"
    f.write_text("""
meta: {tag: R1-example, date: 2026-01-02}
sources:
  parish-book: {title: Example parish register, type: church-record, evidence_class: documentary, file: page.txt}
people:
  - address: 0-MMMM
    given: Amos
    surname: Example
    birth: {date: abt 1790, place: "Springfield, Example County"}
    status: documented
    cites: [{source: parish-book, page: f. 12, quote: "Josiah son of Amos Example", supports: [birth]}]
    questions: ["Where was Amos baptised?"]
  - {relation: sibling, of: 0-MM, given: Josiah, surname: Example, sex: M, birth: {date: 1821}, cites: [{source: parish-book}]}
  - {relation: sibling, of: 0-MM, given: Jos., surname: Example, death: {date: 1890}, ref: jos}
  - {relation: spouse, of: jos, given: Hannah, surname: Sample, sex: F}
  - {address: 0-MMMM, birth: {date: 1791}, status: hypothesis, cites: [{source: nowhere}]}
""")
    dry = apply_findings(store.ws, f, dry_run=True)
    assert not store.exists("0-MMMM") and len(dry["created"]) == 3
    rep = apply_findings(store.ws, f)
    assert len(rep["created"]) == 3 and len(rep["updated"]) == 1 and len(rep["errors"]) == 1   # unknown source key
    assert rep["created"][2].split()[0] == rep["created"][1].split()[0] + "S1"                 # spouse of the `ref` entry
    d = store.load("0-MMMM").data
    assert d["research"]["status"] == "documented" and d["vitals"]["birth"]["sources"]
    sib = store.load(rep["created"][1].split()[0]).data                # the two Josiah entries are one person
    assert sib["vitals"]["death"]["date"] == "1890" and sib["vitals"]["birth"]["date"] == "1821"
    from ancsearch.web.app import create_app
    page = create_app(store).test_client().get("/p/0-MM?tab=research").get_data(as_text=True)
    assert "Search log" in page and "marriage index 1850-1870" in page and "to do" in page
    again = apply_findings(store.ws, f)                                 # a second run adds nobody
    assert again["created"] == [] and Catalog(store.ws).find(key="parish-book")


def test_alternate_parent_lines(imported):
    """Where a second father is recorded, the lineage can follow either and the frontier covers both."""
    from ancsearch import tree
    from ancsearch.research import frontier
    from ancsearch.web import views
    from ancsearch.web.app import create_app
    store, _ = imported
    p = store.load("0-M")                                  # recorded father 0-MM; alternate: the unconnected root 1
    p.data.setdefault("research", {})["alternate_parents"] = [
        {"role": "father", "address": "1", "status": "hypothesis", "basis": "second father in an import"}]
    store.save("0-M", p.data)
    g = tree.build(store)
    d = views.lineage(g, "0")
    assert d["lines"][0]["chain"][0]["id"] == "0-MM" and d["choices"][0]["active"] is False
    assert d["choices"][0]["alternate"]["id"] == "1" and d["choices"][0]["recorded"]["id"] == "0-MM"
    alt = views.lineage(g, "0", {"0-M": "1"})
    assert alt["lines"][0]["chain"][0]["id"] == "1" and alt["choices"][0]["active"] is True
    assert alt["lines"][1]["chain"][0]["id"] == "0-MF"                 # the mother's side is unchanged
    row = next(r for r in frontier(g, "0") if r["address"] == "1")
    assert row["via"] == "alternate father of 0-M"
    c = create_app(store).test_client()
    assert c.get("/api/lineage?use=0-M:1").get_json()["lines"][0]["chain"][0]["id"] == "1"
    assert c.get("/api/map?use=0-M:1").get_json()["choices"][0]["active"] is True
    assert "also recorded as father" in c.get("/p/0-M").get_data(as_text=True)


def test_findings_name_a_placeholder(imported, tmp_path):
    """A surname-only placeholder takes the researched name; a named person keeps theirs."""
    from ancsearch.profiles import blank
    from ancsearch.research import apply_findings
    store, _ = imported
    store.save("0-FM", blank("", "Sample", "M"), backup=False)          # placeholder: surname only, no vitals
    f = tmp_path / "R1-names.yaml"
    f.write_text("""
sources:
  reg: {title: Example parish register, type: church-record, evidence_class: documentary}
people:
  - {address: 0-FM, given: Amos, surname: Sample, birth: {date: 1935}, status: provisional, cites: [{source: reg}]}
  - {address: 0-MM, given: Bill, surname: Example, cites: [{source: reg}]}
""")
    res = apply_findings(store.ws, f)
    assert not res["errors"]
    assert store.load("0-FM").name == "Amos Sample"
    assert {"given": "", "surname": "Sample"} in store.load("0-FM").data["identity"]["alt_names"]
    assert store.load("0-MM").name == "William Example"                  # not renamed
    assert {"given": "Bill", "surname": "Example"} in store.load("0-MM").data["identity"]["alt_names"]


def test_burial_location_editor(imported):
    from ancsearch.profiles import validate_data
    from ancsearch.web.app import create_app
    store, _ = imported
    app = create_app(store)
    c = app.test_client()
    assert b"set location on map" in c.get("/p/0-MM").data          # deceased: burial row offered
    page = c.get("/p/0-MM/burial").get_data(as_text=True)
    assert "Show satellite imagery" in page and "arcgisonline" in page and "William Example" in page
    assert c.post("/p/0-MM/burial", data={"place": "X", "lat": "abc", "lon": "1"}).status_code == 200   # rejected, re-shown
    r = c.post("/p/0-MM/burial", data={"place": "Example Cemetery, Springfield", "lat": "39.78171234", "lon": "-89.65"})
    assert r.status_code == 302
    b = store.load("0-MM").data["vitals"]["burial"]
    assert b["coords"] == [39.781712, -89.65] and b["place"] == "Example Cemetery, Springfield"
    assert b"39.78171" in c.get("/p/0-MM").data
    from ancsearch.export.gedcom import export
    assert "4 LATI N39.781712" in export(store) and "4 LONG W89.650000" in export(store)
    d = c.get("/api/map").get_json()
    row = next(p for l in d["lines"] for p in l["people"] if p["id"] == "0-MM")
    assert row["burial"] == {"lat": 39.781712, "lon": -89.65, "place": "Example Cemetery, Springfield", "exact": True}
    c.post("/p/0-MM/burial", data={"clear": "1", "lat": "", "lon": ""})
    assert "coords" not in store.load("0-MM").data["vitals"]["burial"]
    assert validate_data({"identity": {}, "vitals": {"burial": {"coords": [91, 0]}}})
    assert not validate_data({"identity": {}, "vitals": {"burial": {"coords": [45.1, -120]}}})
    off = create_app(store, tiles="off").test_client().get("/p/0-MM/burial").get_data(as_text=True)
    assert "arcgisonline" not in off and "turned off" in off


def test_findings_burial_coords(imported, tmp_path):
    import yaml
    from ancsearch.research import apply_findings
    store, _ = imported
    f = tmp_path / "R9-bur.yaml"
    f.write_text(yaml.safe_dump({"meta": {"tag": "R9-bur"}, "sources": {"cem": {"title": "Example cemetery survey"}},
        "people": [{"address": "0-MM", "burial": {"place": "Example Cemetery", "coords": [39.5, -89.25]},
                    "cites": [{"source": "cem"}]}]}))
    apply_findings(store.ws, f)
    assert store.load("0-MM").data["vitals"]["burial"]["coords"] == [39.5, -89.25]
    f.write_text(f.read_text().replace("39.5", "40.5"))
    apply_findings(store.ws, f)                                          # a differing position is kept as an alternative
    b = store.load("0-MM").data["vitals"]["burial"]
    assert b["coords"] == [39.5, -89.25] and b["alternatives"][0]["coords"] == [40.5, -89.25]
