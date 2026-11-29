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
