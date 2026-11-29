import pytest

from ancsearch.paths import Address, AddressError

CASES = ["0", "0-M", "0-MM", "0-M1", "0-M1S1", "0-M1-1", "0-M1K2-1", "0-MK0-1", "0-MK1-1",
         "0-M1S1MM", "0-M1-1S1", "1", "1-1", "1-1-2", "0-1", "0-K2-1", "0-MS1K2-1", "12-FFM3"]


@pytest.mark.parametrize("s", CASES)
def test_round_trip(s):
    assert str(Address.parse(s)) == s


def test_bare_s_means_s1():
    assert str(Address.parse("0-M1S")) == "0-M1S1"


@pytest.mark.parametrize("bad", ["", "x", "0-", "0--M", "0-MK1", "0-M0", "0-MKa-1", "0-MQ", "0-M-x"])
def test_invalid(bad):
    with pytest.raises(AddressError):
        Address.parse(bad)


def p(s):
    return [str(x) for x in Address.parse(s).parents()]


def test_parents():
    assert p("0") == ["0-M", "0-F"]
    assert p("0-M") == ["0-MM", "0-MF"]
    assert p("0-M1") == ["0-MM", "0-MF"]            # sibling shares parents
    assert p("0-MK0-1") == ["0-M", "0-F"]           # root's full sibling
    assert p("0-MK1-1") == ["0-M", "0-MS1"]         # paternal half-sibling
    assert p("0-FK1-1") == ["0-FS1", "0-F"]         # maternal half-sibling: father is mother's partner
    assert p("0-M1-1") == ["0-M1", "0-M1S1"]        # default union of a collateral = S1
    assert p("0-M1K2-1") == ["0-M1", "0-M1S2"]


def test_child_and_sibling_constructors():
    A = Address.parse
    assert str(A("0-MM").child(1)) == "0-M1"
    assert str(A("0-M").child(1)) == "0-MK0-1"
    assert str(A("0-M").child(1, union=2)) == "0-MK2-1"
    assert str(A("0-M1").child(1)) == "0-M1-1"
    assert str(A("0").sibling(2)) == "0-MK0-2"
    assert str(A("0-M1S1").sibling(1)) == "0-M1S1MK0-1"


def test_canonical():
    assert str(Address.parse("0-M1M").canonical()) == "0-MM"
    assert str(Address.parse("0-MMK0-3").canonical()) == "0-M3"


def test_generation_and_describe():
    assert Address.parse("0-MMF").generation() == 3
    assert Address.parse("0-M1-1").generation() == 0
    assert Address.parse("0-MF").describe() == "paternal grandmother"
    assert Address.parse("0-FFMM").describe() == "maternal great-great-grandfather"


def test_rebase():
    a = Address.parse("0-M1-1S1")
    assert str(a.rebase(Address.parse("0-M1"), Address.parse("0-M3"))) == "0-M3-1S1"
