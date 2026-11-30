import yaml

from conftest import EXPECTED
from ancsearch.tree import build


def test_gedcom_placement(imported):
    store, res = imported
    assert res.assigned == EXPECTED
    assert res.roots == ["0", "1"]
    assert not res.conflicts


def test_profile_content(imported):
    store, _ = imported
    p = store.load("0-M")
    assert p.name == "Thomas Lee Example"
    assert p.data["vitals"]["birth"]["date"] == "1960"
    assert any(e["type"] == "occupation" for e in p.data["events"])
    cite = p.data["sources"][0]
    assert cite["page"] == "Sheet 4, line 12"
    assert cite["url"].endswith("12345:6224")
    assert "parents" not in p.data and "children" not in p.data
    mom = store.load("0-F")
    assert mom.data["identity"]["alt_names"][0]["type"] == "married"


def test_graph_relationships(imported):
    store, _ = imported
    g = build(store)
    assert g.father["0"] == "0-M" and g.mother["0"] == "0-F"
    assert g.siblings("0") == {"0-MK0-1", "0-MK1-1"}
    assert g.father["0-MK1-1"] == "0-M" and g.mother["0-MK1-1"] == "0-MS1"
    assert g.line("0", "M") == ["0-M", "0-MM"]
    path = g.path_between("0", "0-M1-1")
    assert path[0][0] == "0" and path[-1][0] == "0-M1-1"


def test_reimport_merges(imported, ged_file):
    from ancsearch.importers.gedcom import GedcomImport
    from ancsearch.place import place
    from ancsearch.sources import Catalog
    store, _ = imported
    before = len(store.addresses())
    gi = GedcomImport(ged_file.read_text(), Catalog(store.ws), "example.ged")
    res = place(gi.people(), "@I1@", "0", store, {"importer": "gedcom"})
    assert len(store.addresses()) == before
    assert not res.created


def test_ttam_tree_merges_and_extends(imported, ttam_file):
    from ancsearch.importers import ttam_tree
    from ancsearch.place import place
    from ancsearch.sources import Catalog
    store, _ = imported
    people, start = ttam_tree.people(ttam_tree.load(ttam_file), Catalog(store.ws), "tree.json")
    assert "n5" not in people                       # unnamed leaf pruned
    res = place(people, start, "0-M", store, {"importer": "23andme-tree"})
    assert res.assigned["n2"] == "0-MM"             # merged into existing William
    assert res.assigned["n4"] == "0-MMM"            # new great-grandfather
    assert "0-MMM" in res.created
    w = store.load("0-MM")
    assert any(c.get("entry") == "n2" for c in w.data["sources"])


def test_vcard_keeps_only_genealogy(imported, tmp_path):
    from ancsearch.importers import vcard
    store, _ = imported
    card = "\r\n".join([
        "BEGIN:VCARD", "VERSION:3.0", "N:Example;Beth;;;", "FN:Beth Example", "BDAY:1993-04-02",
        "TEL;type=CELL:+1 555 010 9999", "EMAIL:beth@example.invalid",
        "ADR;type=HOME:;;12 Secret Lane;Springfield;EX;00000;Exampleland",
        "item1.X-ABRELATEDNAMES:Thomas Example", "item1.X-ABLABEL:_$!<Father>!$_",
        "NOTE:call 555-010-1234 about the family bible", "END:VCARD", ""])
    f = tmp_path / "c.vcf"
    f.write_text(card)
    res = vcard.apply(store, vcard.load(f), "c.vcf")
    assert res["matched"] == ["0-MK0-1"]
    text = store.path_for("0-MK0-1").read_text()
    assert "555" not in text and "@example.invalid" not in text and "Secret Lane" not in text
    assert "Springfield" in text and "father: Thomas Example" in text
    d = yaml.safe_load(text)
    assert d["vitals"]["birth"]["date"] == "1993"   # existing value kept, same year


def test_genome_register_and_summary(imported, genome_zip):
    from ancsearch.importers import genome
    store, _ = imported
    sid = genome.register(store.ws, [genome_zip], label="test", profile="0-M")
    assert sid == "DNA-000001"
    raw = genome.raw_file(store.ws, sid)
    s = genome.summarize(raw)
    assert s["markers"] == 293
    assert s["inferred_sex"] == "M"
    assert s["reference_build"] == "GRCh37"


def test_hsd_and_yhaplo_inputs(genome_zip, tmp_path):
    from ancsearch.genetics.haplo import write_hsd, write_yhaplo_input
    n, poly = write_hsd(genome_zip, "GATCACAGG", tmp_path / "x.hsd", "S1")
    assert (n, poly) == (2, 1)        # pos 3 = T matches ref; pos 7 G differs from A; pos 9 no-call
    line = (tmp_path / "x.hsd").read_text()
    assert line.startswith("S1\t3;7\t?")
    called = write_yhaplo_input(genome_zip, tmp_path / "y.genos.txt", "S1")
    assert called == 40


def test_propagation(imported):
    from ancsearch.genetics.propagate import record
    store, _ = imported
    updated = record(store, "0-M", "y", {"value": "R-U106"}, "DNA-000001")
    # Y follows every father->son link: up to 0-MM, down to sons, uncle 0-M1 and his son
    assert set(updated) == {"0-M", "0-MM", "0", "0-MK1-1", "0-M1", "0-M1-1"}
    assert store.load("0-MM").data["genetics"]["haplogroups"]["y"]["status"] == "inferred"
    assert store.load("0-M").data["genetics"]["haplogroups"]["y"]["status"] == "observed"
    mt = record(store, "0-F", "mt", {"value": "H1"}, "DNA-000002")
    assert set(mt) == {"0-F", "0", "0-MK0-1"}


def test_merge_only_does_not_create(imported, ttam_file):
    from ancsearch.importers import ttam_tree
    from ancsearch.place import place
    store, _ = imported
    before = set(map(str, store.addresses()))
    people, start = ttam_tree.people(ttam_tree.load(ttam_file), None, "tree.json")
    res = place(people, start, "0-M", store, {"importer": "t"}, merge_only=True)
    assert set(map(str, store.addresses())) == before
    assert any("Henry" in c and "not found" in c for c in res.conflicts)


def test_given_name_variants():
    from ancsearch.place import given_eq
    assert given_eq("marta", "martha") and given_eq("kathy", "kathleen") and given_eq("tom", "thomas") is False


def test_child_reached_from_partner_side(store):
    from ancsearch.place import Person, place
    people = {
        "a": Person("a", given="Avery", surname="Example", sex="M"),
        "b": Person("b", given="Bea", surname="Other", sex="F", partners=["a"]),
        "c": Person("c", given="Cal", surname="Example", sex="M", mother="b"),   # father link missing
    }
    people["c"].father = "a"
    people["a"].partners = ["b"]
    # start from the partner so the child is reached through her first
    res = place(people, "b", "0", store, {"importer": "t"})
    assert res.assigned["a"] == "0-S1"
    assert res.assigned["c"] == "0-1"            # child of 0 with S1 (default union)
    store2 = store
    from ancsearch.tree import build
    g = build(store2)
    assert g.parents["0-1"] == {"0", "0-S1"}


def test_vcard_married_name_and_typo(imported, tmp_path):
    from ancsearch.importers import vcard
    store, _ = imported
    f = tmp_path / "m.vcf"
    f.write_text("\n".join(["BEGIN:VCARD", "N:Example;Mary;;;", "FN:Mary Example", "END:VCARD",
                            "BEGIN:VCARD", "N:Examplle;William;;;", "BDAY:1930-01-01", "END:VCARD",
                            "BEGIN:VCARD", "N:Married;Ruth;;;", "X-MAIDENNAME:Older", "BDAY:1604-05-06", "END:VCARD", ""]))
    res = vcard.apply(store, vcard.load(f), "m.vcf")
    assert sorted(res["matched"]) == ["0-F", "0-MF", "0-MM"]


def test_no_new_roots_adds_connected_only(store):
    from ancsearch.place import Person, place
    people = {
        "a": Person("a", given="Avery", surname="Example", sex="M"),
        "b": Person("b", given="Bo", surname="Example", sex="M", father="a"),
        "z": Person("z", given="Zed", surname="Loner", sex="M"),     # not connected
    }
    res = place(people, "a", "0", store, {"importer": "t"}, new_roots=False)
    assert sorted(res.created) == ["0", "0-1"]
    assert any("Zed Loner" in c and "not connected" in c for c in res.conflicts)


def test_second_father_and_event_notes(store):
    """An export that gives a child two fathers keeps the second as an alternative; event notes survive."""
    from ancsearch.importers.gedcom import GedcomImport
    from ancsearch.place import place
    from ancsearch.sources import Catalog
    lines = [
        "0 HEAD", "1 CHAR UTF-8",
        "0 @I1@ INDI", "1 NAME Alex /Example/", "1 SEX M", "1 BIRT", "2 DATE 1990", "1 FAMC @F1@",
        "0 @I2@ INDI", "1 NAME Thomas /Example/", "1 SEX M", "1 BIRT", "2 DATE 1960", "1 FAMC @F2@", "1 FAMC @F3@", "1 FAMS @F1@",
        "1 RESI", "2 DATE 1970", "2 PLAC Springfield", "2 NOTE Relation to Head of House: Stepson",
        "1 MARR", "2 DATE 4 MAY 1985", "2 PLAC Example County", "1 BIRT", "2 DATE 1961", "2 PLAC Shelbyville",
        "1 DEAT", "2 DATE 2001", "2 NOTE Age at death: 41",
        "0 @I3@ INDI", "1 NAME William /Example/", "1 SEX M", "1 BIRT", "2 DATE 1930", "1 FAMS @F2@",
        "0 @I4@ INDI", "1 NAME Ruth /Older/", "1 SEX F", "1 BIRT", "2 DATE 1932", "1 FAMS @F2@", "1 FAMC @F4@",
        "0 @I5@ INDI", "1 NAME Noah /Other/", "1 SEX M", "1 BIRT", "2 DATE 1928", "1 FAMS @F3@", "1 FAMC @F5@",
        "0 @I6@ INDI", "1 NAME Amos /Older/", "1 SEX M", "1 FAMS @F4@",
        "0 @I7@ INDI", "1 NAME Hannah /Older/", "1 SEX F", "1 FAMC @F4@", "1 FAMS @F6@",
        "0 @I8@ INDI", "1 NAME Seth /Other/", "1 SEX M", "1 FAMS @F6@", "1 FAMC @F5@",
        "0 @I9@ INDI", "1 NAME Jonas /Other/", "1 SEX M", "1 FAMS @F5@",
        "0 @F1@ FAM", "1 HUSB @I2@", "1 CHIL @I1@",
        "0 @F2@ FAM", "1 HUSB @I3@", "1 WIFE @I4@", "1 CHIL @I2@",
        "0 @F3@ FAM", "1 HUSB @I5@", "1 CHIL @I2@",
        "0 @F4@ FAM", "1 HUSB @I6@", "1 CHIL @I4@", "1 CHIL @I7@",
        "0 @F5@ FAM", "1 HUSB @I9@", "1 CHIL @I5@", "1 CHIL @I8@",
        "0 @F6@ FAM", "1 HUSB @I8@", "1 WIFE @I7@",
        "0 TRLR",
    ]
    people = GedcomImport("\n".join(lines), Catalog(store.ws), "two-fathers.ged").people()
    res = place(people, "@I1@", "0", store, {"importer": "gedcom", "file": "two-fathers.ged"})
    assert res.assigned["@I3@"] == "0-MM"                         # the first family listed stays the recorded father
    alt = store.load("0-M").data["research"]["alternate_parents"]
    assert alt == [{"role": "father", "address": res.assigned["@I5@"], "status": "hypothesis", "basis": alt[0]["basis"]}]
    assert "does not say which is biological" in alt[0]["basis"]
    assert any("also names Noah Other as father" in c for c in res.conflicts)
    ev = next(e for e in store.load("0-M").data["events"] if e["type"] == "residence")
    assert ev["note"] == "Relation to Head of House: Stepson"
    d = store.load("0-M").data
    # a marriage written on the person, a second birth record and a note on the death are all kept
    assert {"type": "marriage", "date": "4 MAY 1985", "place": "Example County"} in d["events"]
    assert d["vitals"]["birth"]["date"] == "1960"
    assert d["vitals"]["birth"]["alternatives"] == [{"date": "1961", "place": "Shelbyville", "from": "two-fathers.ged"}]
    assert d["vitals"]["death"]["note"] == "Age at death: 41"
