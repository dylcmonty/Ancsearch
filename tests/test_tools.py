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
    assert 'class="pedigree"' in home and "/tree/0-M" in home      # pedigree is the home page
    ped = c.get("/tree/0-M?gens=5").get_data(as_text=True)
    assert "/tree/0-MM" in ped
    assert c.get("/family/0-M").status_code == 200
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
