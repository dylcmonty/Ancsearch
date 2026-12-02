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
    assert 'id="pages"' in home and ">Tree</a>" in home and "Pedigree" not in home   # the paged Tree view is home
    assert 'id="tree"' in c.get("/tree/0?view=lines").get_data(as_text=True)          # the lines drawing stays
    t = c.get("/api/tree").get_json()
    assert t["nodes"][0]["id"] == "0" and {n["id"] for n in t["nodes"]} >= {"0-M", "0-F", "0-MM", "0-MF"}
    ped = c.get("/tree/0-M?view=cards&gens=5").get_data(as_text=True)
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
    page = c.get("/map")
    assert page.status_code == 200 and b"data-chip" in page.data and b'data-all="none"' in page.data   # line switches
    d = c.get("/api/map?gens=2").get_json()
    # the two paternal lines and the mother's maternal line; the father's mother's line has no haplogroup, so it is left out
    assert [l["key"] for l in d["lines"]] == ["MM", "FM", "FF"] and d["lines"][0]["people"][0]["id"] == "0-MM"
    father = next(p for p in d["core"] if p["suffix"] == "M")
    assert (father["id"], father["lat"], father["lon"], father["approx"]) == ("0-M", 40.0, -90.0, True)
    assert father["birth"]["approx"] is True and father["birth"]["inferred"] is True
    assert father["inferred"] is True and b"inferred" in c.get("/p/0-M").data
    assert c.get("/static/world.json").get_json()["land"]


def test_lineage_stacks(imported):
    from ancsearch.web import views
    from ancsearch.web.app import create_app
    store, _ = imported
    for a, hg in (("0-M", {"y": {"value": "R-M269", "status": "observed"}, "mt": {"value": "K1", "status": "observed"}}),
                  ("0-F", {"mt": {"value": "H1", "status": "observed"}})):
        p = store.load(a)
        p.data["genetics"] = {"haplogroups": hg}
        store.save(a, p.data)
    c = create_app(store).test_client()
    assert c.get("/lineage").status_code == 200 and c.get("/network").status_code == 200
    d = c.get("/api/lineage?gens=2").get_json()
    lines = {l["key"]: l for l in d["lines"]}
    assert list(lines) == ["MM", "MF", "FM", "FF"] and d["root"]["id"] == "0"
    assert lines["MM"]["parent"]["id"] == "0-M" and lines["MM"]["chain"][0]["id"] == "0-MM"
    assert lines["MM"]["terminal"]["value"] == "R-M269"          # the father's Y: a white tint
    assert lines["MM"]["color"] == views.HAPLO_COLORS["MMMM"] and lines["FM"]["color"] == views.LINE_COLORS["FMMM"]
    assert (lines["FM"]["follows"], lines["FM"]["terminal"]) == ("father", None)       # a mother carries no Y
    fm = lines["MF"]                                             # the father's mt: his mother's maternal line
    assert (fm["follows"], fm["chain"][0]["id"], fm["start"]["id"], fm["terminal"]["value"]) == ("mother", "0-MF", "0-MF", "K1")
    assert fm["title"] == "Father's mother's maternal line" and fm["color"] == views.HAPLO_COLORS["MFFF"]
    mt = lines["FF"]                                             # the mother's maternal line
    assert (mt["follows"], mt["side"], mt["start"]["id"], mt["terminal"]["value"]) == ("mother", "mother", "0-F", "H1")
    assert mt["title"] == "Mother's maternal line"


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
    d = views.lineage(g, "0", gens=2)
    assert d["lines"][0]["chain"][0]["id"] == "0-MM" and d["choices"][0]["active"] is False
    assert d["choices"][0]["alternate"]["id"] == "1" and d["choices"][0]["recorded"]["id"] == "0-MM"
    alt = views.lineage(g, "0", {"0-M": "1"}, gens=2)
    assert alt["lines"][0]["chain"][0]["id"] == "1" and alt["choices"][0]["active"] is True
    assert [l["chain"] for l in alt["lines"][1:]] == [l["chain"] for l in d["lines"][1:]]    # the other lines are unchanged
    row = next(r for r in frontier(g, "0") if r["address"] == "1")
    assert row["via"] == "alternate father of 0-M"
    c = create_app(store).test_client()
    assert c.get("/api/lineage?gens=2&use=0-M:1").get_json()["lines"][0]["chain"][0]["id"] == "1"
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
    d = c.get("/api/map?gens=2").get_json()
    row = next(p for l in d["lines"] for p in l["people"] if p["id"] == "0-MM")
    assert {k: row["burial"][k] for k in ("lat", "lon", "place", "exact")} == \
        {"lat": 39.781712, "lon": -89.65, "place": "Example Cemetery, Springfield", "exact": True}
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


def test_lines_and_map_layers(imported):
    """Four generations up gives 8 paternal lines (cool on the father's side, warm on the mother's) and the mother's
    maternal line; a known haplogroup tints a line white.  The map rows carry birth, death, burial and lived places."""
    from ancsearch.web import views
    from ancsearch.web.app import create_app
    store, _ = imported
    for a, given, sex in (("0-MMM", "Amos", "M"), ("0-MMMM", "Eli", "M"), ("0-MMMMM", "Old", "M")):
        p = store.load(a) if store.exists(a) else None
        data = p.data if p else {"identity": {"name": {"given": given, "surname": "Example"}, "sex": sex}}
        store.save(a, data)
    p = store.load("0-MMMM")
    p.data["vitals"] = {"death": {"date": "1900", "place": "Springfield, Example County, USA"},
                        "burial": {"place": "Example Cemetery", "coords": [40.1, -90.1]}}
    p.data["events"] = [{"type": "residence", "date": "1880", "place": "Example County, USA"},
                        {"type": "census", "date": "1870", "place": "Example County, USA"},
                        {"type": "residence", "place": "Nowhere Land"}]
    p.data.setdefault("genetics", {})["haplogroups"] = {"y": {"value": "R-M269", "status": "observed"}}
    store.save("0-MMMM", p.data)
    (store.ws.research / "places.yaml").write_text('"Example County, USA": [40.0, -90.0]\n')
    c = create_app(store).test_client()
    d = c.get("/api/lineage").get_json()
    assert d["gens"] == 4 and len(d["lines"]) == 9 and d["lines"][0]["suffix"] == "MMMM" and d["lines"][-1]["key"] == "FFFF"
    assert set(d["ancestors"]) >= {"M", "F", "MM", "MF", "MMM"}
    first = d["lines"][0]
    assert first["chain"][0]["id"] == "0-MMMM" and first["chain"][1]["id"] == "0-MMMMM" and first["surname"] == "Example"
    assert first["terminal"]["value"] == "R-M269" and first["color"] == views.HAPLO_COLORS["MMMM"]
    assert all(l["side"] == ("father" if l["suffix"][0] == "M" else "mother") for l in d["lines"])
    assert len({l["color"] for l in d["lines"]}) == 9 and [l["suffix"][-1] for l in d["lines"]].count("F") == 1
    assert views.line_color("MM") == views.LINE_COLORS["MMMM"] and views.line_color("MM", True) == views.HAPLO_COLORS["MMMM"]
    assert views.line_color("MF") == views.HAPLO_COLORS["MFFF"] and views.line_title("MF") == "Father's mother's line"
    assert views.line_color("MFMM", True) == views._tint(views.LINE_COLORS["MFMM"])
    m = c.get("/api/map").get_json()
    row = m["lines"][0]["people"][0]
    assert row["death"]["lat"] == 40.0 and row["death"]["approx"] is True
    assert row["burial"] == {"date": "", "inferred": False, "place": "Example Cemetery", "lat": 40.1, "lon": -90.1,
                             "approx": False, "exact": True, "label": "Example Cemetery"}
    lived = {l["place"]: l for l in row["lived"]}
    assert lived["Example County, USA"]["dates"] == ["1880", "1870"] and "lat" not in lived["Nowhere Land"]
    assert "Nowhere Land" in m["missing"] and m["lines"][0]["child"] == "MMM"
    assert "lived" in c.get("/map").get_data(as_text=True)


def test_family_tree_view(imported, tmp_path):
    """The Tree: coloured lines, gray branches to titled ancestors, side paternal lines, arms carried down."""
    from ancsearch import tree
    from ancsearch.web import familytree as ft
    from ancsearch.web.app import create_app
    store, _ = imported
    mk = lambda a, given, sex, **kw: store.save(a, {"identity": {"name": {"given": given, "surname": kw.pop("surname", "Example")},
                                                                  "sex": sex}, **kw})
    mk("0-MMM", "Amos", "M")
    mk("0-MMMM", "Eli", "M", media={"arms": {"file": "arms/example.svg", "family": "Example"}})
    mk("0-MMMMM", "Old", "M")
    mk("0-MMMMF", "Ann", "F", surname="Royal")
    mk("0-MMMMFM", "Edmund", "M", surname="Royal")
    mk("0-MMMMFF", "Matilda", "F", surname="Royal")
    mk("0-MMMMFFM", "Robert I King of Exampleland", "M", surname="")
    mk("0-MMMMFMM", "Hugh", "M", surname="Royal")
    mk("0-MMMMFMMM", "Osbert", "M", surname="Royal")
    mk("0-MMMMFMMMM", "Earl Smith", "M", surname="")
    g = tree.build(store)
    assert ft.notability(g.nodes["0-MMMMFFM"]) == (1, "King of Exampleland")
    assert ft.notability(g.nodes["0-MMMMFMMMM"]) == (0, "")              # a given name, not a title
    by = {n["id"]: n for n in ft.family_tree(g, "0", rank=2)["nodes"]}      # default: coloured lines + gray branches
    assert by["0-MMMMF"]["kind"] == "branch" and "0-MMMMFMMMM" not in by
    d = ft.family_tree(g, "0", rank=2, sides=True)
    by = {n["id"]: n for n in d["nodes"]}
    assert by["0"]["kind"] == "root" and by["0-MMMM"]["kind"] == "head" and by["0-MMMMM"]["kind"] == "end"
    assert by["0-MMMMM"]["line"] == "MMMM" and by["0-MMMMF"]["kind"] == "side"
    assert by["0-MMMMFFM"]["kind"] == "notable" and by["0-MMMMFF"]["kind"] == "branch"
    assert by["0-MMMMFM"]["kind"] == "side" and by["0-MMMMFMMMM"]["kind"] == "side-end"     # 4 men: a tributary
    assert by["0-MMMM"]["image"]["kind"] == "arms" and by["0-MMMM"]["image"]["own"] is True
    assert by["0-MMM"]["image"]["from"] == "Eli Example" and by["0-MMMMF"]["image"] is None  # down the father's line only
    assert by["0-MMMM"]["y"] > by["0-MMM"]["y"] > by["0"]["y"] == 0
    levels = {}
    for n in d["nodes"]:
        levels.setdefault(n["level"], []).append(n["x"])
    assert all(len(set(xs)) == len(xs) for xs in levels.values())         # no two dots on one spot
    assert not any(n["kind"] in ("branch", "notable") for n in ft.family_tree(g, "0", rank=0)["nodes"])
    c = create_app(store).test_client()
    assert c.get("/api/tree?rank=1").get_json()["rank"] == 1
    # pictures: upload, serve with a script-blocking policy, remove
    import io
    r = c.post("/p/0-MM/media", data={"kind": "arms", "family": "Example", "file": (io.BytesIO(b"<svg xmlns='http://www.w3.org/2000/svg'/>"), "a b.svg")},
               content_type="multipart/form-data")
    assert r.status_code == 302
    m = store.load("0-MM").data["media"]["arms"]
    assert m["family"] == "Example" and m["file"].startswith("arms/") and m["file"].endswith("-a-b.svg")
    got = c.get("/media/" + m["file"])
    assert got.status_code == 200 and "default-src 'none'" in got.headers["Content-Security-Policy"]
    assert c.get("/media/../profiles/0.yaml").status_code == 404
    assert c.post("/p/0-MM/media", data={"kind": "arms", "file": (io.BytesIO(b"x"), "x.exe")},
                  content_type="multipart/form-data").status_code == 200
    assert "Coat of arms" in c.get("/p/0-MM").get_data(as_text=True)
    assert c.post("/p/0-MM/media", data={"kind": "arms", "remove": "1"}).status_code == 302
    assert "media" not in store.load("0-MM").data


def test_findings_media_and_notable(imported, tmp_path):
    """Findings can attach a coat of arms and a notable reason; neither replaces a value already set."""
    from ancsearch.profiles import validate_data
    from ancsearch.research import apply_findings
    store, _ = imported
    f = tmp_path / "R1-arms.yaml"
    f.write_text("""
meta: {tag: R1-arms, date: 2026-01-02}
people:
  - address: 0-MM
    media: {arms: {file: arms/example.svg, family: Example, blazon: "Azure, three fleurs-de-lis Or"}, crest: {file: x.svg}}
    notable: first of the name in Exampleland
    birth: {place: "Old Town, Exampleland", inferred: true, note: "son born there"}
""")
    assert not apply_findings(store.ws, f)["errors"]
    d = store.load("0-MM").data
    assert d["media"] == {"arms": {"file": "arms/example.svg", "family": "Example", "blazon": "Azure, three fleurs-de-lis Or"}}
    assert d["notable"] == "first of the name in Exampleland" and d["vitals"]["birth"]["inferred"] is True
    f.write_text(f.read_text().replace("arms/example.svg", "arms/other.svg").replace("first of", "last of"))
    apply_findings(store.ws, f)
    d = store.load("0-MM").data
    assert d["media"]["arms"]["file"] == "arms/example.svg" and d["notable"].startswith("first")
    assert validate_data({"identity": {}, "media": {"arms": {"file": "../x.svg"}}})


def test_paternal_and_maternal_lines(imported, tmp_path):
    """Men head paternal lines; a woman's maternal line is drawn when its mt haplogroup is known (here from a
    findings file) or when it is the root's own."""
    from ancsearch import tree
    from ancsearch.research import apply_findings
    from ancsearch.web import familytree as ft
    from ancsearch.web import views
    store, _ = imported
    for a, given, sex, sur in (("0-F", "Mae", "F", "Sample"), ("0-FF", "Ida", "F", "Old"), ("0-FFF", "Ora", "F", "Elder"),
                               ("0-FFFF", "Una", "F", "Carr"), ("0-FFFFM", "Abe", "M", "Carr"), ("0-FFFFF", "Eve", "F", "Stone"),
                               ("0-FFFFFF", "Ivy", "F", "Moss"), ("0-MM", "Ned", "M", "Example"), ("0-MMM", "Amos", "M", "Example"),
                               ("0-MMMF", "Ruth", "F", "Wells"), ("0-MMMFM", "Josiah", "M", "Wells"), ("0-MMF", "Fern", "F", "Dale"),
                               ("0-MMFF", "Gail", "F", "Hart")):
        if not store.exists(a):
            store.save(a, {"identity": {"name": {"given": given, "surname": sur}, "sex": sex}})
    f = tmp_path / "R2-mt.yaml"
    f.write_text("""
meta: {tag: R2-mt, date: 2026-01-02}
people:
  - {address: 0-MMF, haplogroups: {mt: {value: U5, status: inferred, basis: "maternal-line cousin's test"}}}
  - {address: 0-MMMF, haplogroups: {mt: {value: J1, status: maybe}}}
""")
    rep = apply_findings(store.ws, f)
    assert len(rep["errors"]) == 1 and "status" in rep["errors"][0]
    assert store.load("0-MMF").data["genetics"]["haplogroups"]["mt"]["value"] == "U5"
    g = tree.build(store)
    lines = {l["key"]: l for l in views.lineage(g, "0")["lines"]}
    assert "MMMF" not in lines and lines["MMMM"]["follows"] == "father"     # an untested woman heads no line
    own = lines["FFFF"]
    assert [c["id"] for c in own["chain"]] == ["0-FFFF", "0-FFFFF", "0-FFFFFF"] and own["start"]["id"] == "0-F"
    hart = lines["MMFF"]
    assert (hart["chain"][0]["id"], hart["start"]["id"], hart["terminal"]["value"]) == ("0-MMFF", "0-MMF", "U5")
    assert hart["title"] == "Father's father's mother's maternal line" and hart["color"] == views.HAPLO_COLORS["MMFF"]
    by = {n["id"]: n for n in ft.family_tree(g, "0", rank=0)["nodes"]}
    assert by["0-FFFF"]["kind"] == "head" and by["0-FFFFF"]["down"] == "0-FFFF" and by["0-FFFFF"]["line"] == "FFFF"
    assert "FFFF" in by["0-FF"]["lines"] and "MMFF" in by["0-MM"]["lines"] and by["0-MMFF"]["down"] == "0-MMF"
    assert "0-FFFFM" not in by and "0-MMMF" not in by
    m = views.line_places(g, {}, "0")
    mt = next(l for l in m["lines"] if l["key"] == "FFFF")
    assert mt["child"] == "FFF" and mt["people"][0]["id"] == "0-FFFF" and mt["start"]["id"] == "0-F"


def test_tree_pages(imported):
    """The paged Tree view: a couple and their descendants per page; one way down, up to four ways up."""
    from ancsearch.web.app import create_app
    store, _ = imported
    c = create_app(store).test_client()
    first = c.get("/api/page").get_json()
    assert first["path"] == "MM" and first["d"] == 2                     # the deepest couple (up to 3) above the root
    by = {n["addr"]: n for n in first["nodes"]}
    assert set(by) >= {"0-MM", "0-MF", "0-M", "0-M1", "0-F", "0-MS1", "0", "0-MK0-1", "0-MK1-1", "0-M1-1"}
    assert by["0-MM"]["star"] and by["0-M"]["star"] and by["0"]["star"] and by["0"]["focus"]
    assert not by["0-MF"]["star"] and not by["0-M1"]["star"]
    assert not by["0-MS1"]["blood"] and by["0-MK1-1"]["blood"] and by["0-F"]["blood"]   # second wife shaded
    assert not by["0-M1S1"]["blood"]                                    # an uncle's wife is not a blood relative
    assert any(e["dash"] for e in first["edges"])                        # the second wife: dashed
    assert first["down"] == {"path": "", "d": 0}
    assert first["ups"]["0-MM"]["options"] == []                         # nobody above the grandparents yet
    assert [s["suffix"] for s in first["fan"] if s["addr"]] == ["M", "F", "MM", "MF"]
    assert [x[:2] for x in first["slots"]["list"]] == [[0, "MM"], [1, "MF"]] and first["slots"]["total"] == 4
    near = c.get("/api/page?path=M&d=1").get_json()
    assert near["title"].startswith("Thomas Lee Example") and near["down"] == {"path": "", "d": 0}
    assert {n["addr"] for n in near["nodes"]} == {"0-M", "0-F", "0-MS1", "0", "0-MK0-1", "0-MK1-1"}
    assert near["ups"]["0-M"]["options"] == [{"path": "MM", "d": 1}]     # only his parents are known above him
    root = c.get("/api/page?path=").get_json()
    assert root["top"] == ["0"] and root["down"] is None and root["ups"]["0"]["options"][0]["d"] == 2
    assert c.get("/api/page?path=FFF").status_code == 404
