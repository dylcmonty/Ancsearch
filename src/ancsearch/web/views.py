"""View models for the web UI: pedigree slots, family groups, and life timelines."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..tree import Graph

MONTHS = {m: i for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split(), start=1)}
VITAL_ORDER = ["birth", "christening", "baptism", "marriage", "divorce", "death", "burial", "cremation", "probate"]
VITAL_LABEL = {"birth": "Birth", "christening": "Christening", "baptism": "Baptism", "marriage": "Marriage",
               "divorce": "Divorce", "death": "Death", "burial": "Burial", "cremation": "Cremation",
               "probate": "Probate"}


def parse_date(s) -> tuple[int, int, int]:
    """Best-effort (year, month, day) for sorting; zeros where unknown."""
    s = str(s or "").lower()
    y = re.search(r"\b(\d{4})\b", s)
    if not y:
        return (0, 0, 0)
    m = next((v for k, v in MONTHS.items() if re.search(rf"\b{k}", s)), 0)
    iso = re.search(r"(\d{4})-(\d{1,2})(?:-(\d{1,2}))?", s)
    if iso:
        return (int(iso.group(1)), int(iso.group(2)), int(iso.group(3) or 0))
    d = re.search(r"\b(\d{1,2})\b(?!\d)", s.replace(y.group(1), ""))
    return (int(y.group(1)), m, int(d.group(1)) if d and m else 0)


def year_of(s) -> int | None:
    y = parse_date(s)[0]
    return y or None


# ------------------------------------------------------------------ pedigree
@dataclass
class Slot:
    level: int
    index: int
    address: str | None
    role: str                      # "self", "father", "mother"
    child: str | None = None       # address of the person this slot is a parent of
    more: bool = False             # has parents beyond the shown generations


def parents_of(g: Graph, a: str) -> tuple[str | None, str | None]:
    f, m = g.father.get(a), g.mother.get(a)
    rest = [x for x in sorted(g.parents.get(a, ())) if x not in (f, m)]
    if not f and rest:
        f = rest.pop(0)
    if not m and rest:
        m = rest.pop(0)
    return f, m


def pedigree(g: Graph, focus: str, gens: int = 4) -> list[list[Slot]]:
    cols: list[list[Slot]] = [[Slot(0, 0, focus, "self")]]
    for level in range(1, gens):
        col = []
        for s in cols[-1]:
            f = m = None
            if s.address:
                f, m = parents_of(g, s.address)
            col.append(Slot(level, s.index * 2, f, "father", s.address))
            col.append(Slot(level, s.index * 2 + 1, m, "mother", s.address))
        cols.append(col)
    for s in cols[-1]:
        if s.address:
            s.more = any(parents_of(g, s.address))
    return cols


# ------------------------------------------------------------------ family groups
@dataclass
class Union:
    partner: str | None
    children: list[str] = field(default_factory=list)


def unions(g: Graph, a: str) -> list[Union]:
    out: dict[str | None, Union] = {p: Union(p) for p in sorted(g.partners.get(a, ()))}
    for c in sorted(g.children.get(a, ()), key=lambda c: (g.nodes[c].birth_year or 9999, c)):
        others = [x for x in g.parents.get(c, ()) if x != a]
        key = others[0] if others else None
        out.setdefault(key, Union(key)).children.append(c)
    return sorted(out.values(), key=lambda u: (u.partner is None, u.partner or ""))


def siblings(g: Graph, a: str) -> list[str]:
    return sorted(g.siblings(a), key=lambda c: (g.nodes[c].birth_year or 9999, c))


# ------------------------------------------------------------------ timeline
@dataclass
class Fact:
    key: tuple[int, int, int]
    date: str
    title: str
    place: str = ""
    detail: str = ""
    sources: list[str] = field(default_factory=list)
    family: str | None = None      # address of the relative for family events
    kind: str = "fact"             # fact | family
    age: int | None = None


def timeline(g: Graph, a: str) -> list[Fact]:
    p = g.nodes[a]
    d = p.data
    facts: list[Fact] = []
    vit = d.get("vitals") or {}
    for k in sorted(vit, key=lambda k: VITAL_ORDER.index(k) if k in VITAL_ORDER else 99):
        v = vit[k] or {}
        if not isinstance(v, dict):
            continue
        facts.append(Fact(parse_date(v.get("date")), str(v.get("date") or ""),
                          VITAL_LABEL.get(k, k.replace("_", " ").title()),
                          str(v.get("place") or ""), sources=list(v.get("sources") or [])))
    for e in d.get("events") or []:
        detail = e.get("value") or e.get("description") or ""
        facts.append(Fact(parse_date(e.get("date")), str(e.get("date") or ""),
                          str(e.get("type") or "event").replace("_", " ").title(),
                          str(e.get("place") or ""), str(detail), list(e.get("sources") or [])))
    by, dy = p.birth_year, p.death_year
    lo, hi = by or -10**6, dy or (by + 110 if by else 10**6)

    def fam(addr: str, what: str, rel: str):
        q = g.nodes.get(addr)
        if not q:
            return
        v = ((q.data.get("vitals") or {}).get(what) or {})
        date = v.get("date") if isinstance(v, dict) else None
        y = year_of(date)
        if not y or not (lo <= y <= hi):
            return
        label = {"birth": "Birth of", "death": "Death of"}[what]
        facts.append(Fact(parse_date(date), str(date), f"{label} {rel}", str(v.get("place") or ""),
                          q.name, family=addr, kind="family"))

    for c in g.children.get(a, ()):
        rel = {"M": "son", "F": "daughter"}.get(g.nodes[c].sex, "child")
        fam(c, "birth", rel)
        fam(c, "death", rel)
    for s in g.siblings(a):
        fam(s, "death", {"M": "brother", "F": "sister"}.get(g.nodes[s].sex, "sibling"))
    f, m = parents_of(g, a)
    if f:
        fam(f, "death", "father")
    if m:
        fam(m, "death", "mother")
    for s in g.partners.get(a, ()):
        fam(s, "death", {"M": "husband", "F": "wife"}.get(g.nodes[s].sex, "spouse"))
    for x in facts:
        if by and x.key[0]:
            x.age = x.key[0] - by
    # undated facts keep their place after dated ones of the same kind
    order = {"Birth": 0, "Death": 8, "Burial": 9}
    facts.sort(key=lambda x: (x.key[0] == 0 and x.title not in ("Birth",),
                              x.key if x.key[0] else (0, 0, 0), order.get(x.title, 5)))
    return facts


def initials(name: str) -> str:
    parts = [w for w in re.split(r"\s+", name or "") if w and w[0].isalpha()]
    if not parts:
        return "?"
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()
