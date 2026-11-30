"""GEDCOM 5.5.x (Ancestry, MyHeritage, Gramps, ...) -> path-addressed profiles.

All imported relationships are provisional: an exported tree is secondary
evidence (``imported-tree``) until documents confirm it.
"""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..place import Person
from ..sources import Catalog, citation

LINE = re.compile(r"^\s*(\d+)\s+(?:(@[^@]+@)\s+)?(\S+)(?:\s(.*))?$")


@dataclass
class Node:
    level: int
    tag: str
    value: str = ""
    xref: str | None = None
    children: list["Node"] = field(default_factory=list)

    def first(self, tag: str) -> "Node | None":
        return next((c for c in self.children if c.tag == tag), None)

    def all(self, tag: str) -> list["Node"]:
        return [c for c in self.children if c.tag == tag]

    def val(self, tag: str, default: str = "") -> str:
        n = self.first(tag)
        return n.value if n else default

    def text(self) -> str:
        """Value with CONT/CONC continuation lines joined."""
        out = self.value
        for c in self.children:
            if c.tag == "CONT":
                out += "\n" + c.value
            elif c.tag == "CONC":
                out += c.value
        return out


def parse(text: str) -> list[Node]:
    roots: list[Node] = []
    stack: list[Node] = []
    for raw in text.splitlines():
        raw = raw.lstrip("﻿")
        if not raw.strip():
            continue
        m = LINE.match(raw)
        if not m:
            continue
        lvl, xref, tag, val = int(m.group(1)), m.group(2), m.group(3), m.group(4) or ""
        node = Node(lvl, tag, val, xref)
        while stack and stack[-1].level >= lvl:
            stack.pop()
        if stack:
            stack[-1].children.append(node)
        else:
            roots.append(node)
        stack.append(node)
    return roots


EVENT_MAP = {
    "RESI": "residence", "OCCU": "occupation", "EDUC": "education",
    "EMIG": "immigration", "IMMI": "immigration", "NATU": "naturalization",
    "CENS": "census", "PROB": "probate", "WILL": "probate", "RELI": "religion",
    "_MILT": "military", "MILI": "military", "_MILI": "military", "PROP": "property",
    "EVEN": "other", "GRAD": "education", "RETI": "other", "DSCR": "other",
    "_DSCR": "other", "TITL": "other", "NATI": "other",
}
VITAL_MAP = {"BIRT": "birth", "CHR": "baptism", "BAPM": "baptism", "DEAT": "death",
             "BURI": "burial", "CREM": "burial"}

TYPE_HINTS = [
    (r"census", "census"), (r"find a grave|cemetery|burial|grave", "cemetery"),
    (r"obituar", "obituary"), (r"newspaper", "newspaper"),
    (r"marriage|birth|death|baptism|christening|vital|index", "vital-record"),
    (r"draft|military|army|navy|veteran|enlist|war ", "military"),
    (r"passenger|immigra|arrival|border", "immigration"),
    (r"naturali", "naturalization"), (r"social security", "vital-record"),
    (r"directory|directories", "directory"), (r"family tree|member tree|family data", "family-tree"),
    (r"land|homestead|deed", "land"), (r"probate|will", "probate"),
]


def guess_type(title: str) -> str:
    t = (title or "").lower()
    for pat, ty in TYPE_HINTS:
        if re.search(pat, t):
            return ty
    return "other"


def apid_url(apid: str) -> str | None:
    """Ancestry _APID '1,7602::12345' -> record URL."""
    m = re.match(r"\s*\d+,(\d+)::(\d+)", apid or "")
    if not m:
        return None
    return f"https://www.ancestry.com/discoveryui-content/view/{m.group(2)}:{m.group(1)}"


def split_name(n: Node) -> dict:
    raw = n.value or ""
    m = re.match(r"^(.*?)/(.*?)/(.*)$", raw)
    given = n.val("GIVN") or (m.group(1).strip() if m else raw.strip())
    surname = n.val("SURN") or (m.group(2).strip() if m else "")
    suffix = n.val("NSFX") or (m.group(3).strip() if m else "")
    out = {"given": given, "surname": surname}
    if suffix:
        out["suffix"] = suffix
    if n.val("TYPE"):
        out["type"] = n.val("TYPE")
    if n.val("NICK"):
        out["nickname"] = n.val("NICK")
    return out


class GedcomImport:
    def __init__(self, text: str, catalog: Catalog | None = None, file_label: str = ""):
        self.roots = parse(text)
        self.catalog = catalog
        self.file_label = file_label
        self.indi = {r.xref: r for r in self.roots if r.tag == "INDI" and r.xref}
        self.fam = {r.xref: r for r in self.roots if r.tag == "FAM" and r.xref}
        self.sour = {r.xref: r for r in self.roots if r.tag == "SOUR" and r.xref}
        self.obje = {r.xref: r for r in self.roots if r.tag == "OBJE" and r.xref}
        self.repo = {r.xref: r for r in self.roots if r.tag == "REPO" and r.xref}
        self._src_ids: dict[str, str] = {}

    # ---- sources ---------------------------------------------------------
    def source_id(self, xref: str) -> str | None:
        if xref in self._src_ids:
            return self._src_ids[xref]
        s = self.sour.get(xref)
        if s is None or self.catalog is None:
            return None
        title = s.first("TITL").text() if s.first("TITL") else xref
        existing = self.catalog.find(gedcom_ref=xref, gedcom_file=self.file_label)
        if existing:
            self._src_ids[xref] = existing
            return existing
        ty = guess_type(title)
        repo = None
        r = s.first("REPO")
        if r is not None and r.value in self.repo:
            repo = self.repo[r.value].val("NAME")
        sid = self.catalog.add(
            title=title, type=ty, repository=repo,
            evidence_class="imported-tree" if ty == "family-tree" else "documentary",
            url=apid_url(s.val("_APID")) or None,
            extra={"author": s.val("AUTH"), "publication": s.first("PUBL").text() if s.first("PUBL") else "",
                   "gedcom_ref": xref, "gedcom_file": self.file_label})
        self._src_ids[xref] = sid
        return sid

    def cites(self, node: Node, fact: str) -> list[dict]:
        out = []
        for s in node.all("SOUR"):
            if not s.value.startswith("@"):
                continue
            sid = self.source_id(s.value)
            if not sid:
                continue
            note = s.first("NOTE")
            out.append(citation(
                sid, page=s.val("PAGE") or None, url=apid_url(s.val("_APID")),
                evidence=fact, notes=note.text() if note else None,
                accessed=None))
        return out

    # ---- persons ---------------------------------------------------------
    def people(self) -> dict[str, Person]:
        people: dict[str, Person] = {}
        own: dict[str, list[dict]] = {}          # marriages recorded on the person, added after the family ones
        for xref, n in self.indi.items():
            names = n.all("NAME")
            primary = split_name(names[0]) if names else {"given": "", "surname": ""}
            x = Person(id=xref, given=primary.get("given", ""), surname=primary.get("surname", ""),
                       suffix=primary.get("suffix", ""), sex=(n.val("SEX") or "U")[:1].upper())
            if x.sex not in "MF":
                x.sex = "U"
            x.alt_names = [split_name(a) for a in names[1:]]
            all_cites: list[dict] = []
            for tag, key in VITAL_MAP.items():
                for ev in n.all(tag):
                    c = self.cites(ev, key)
                    all_cites += c
                    v = {"date": ev.val("DATE") or None, "place": ev.val("PLAC") or None,
                         "note": _notes(ev) or None}
                    if c:
                        v["sources"] = sorted({ci["id"] for ci in c})
                    if tag == "CREM":
                        v["type"] = "cremation"
                    v = {k: val for k, val in v.items() if val}
                    if key not in x.vitals:
                        x.vitals[key] = v
                    elif (v.get("date"), v.get("place")) != (x.vitals[key].get("date"), x.vitals[key].get("place")) \
                            and (v.get("date") or v.get("place")):
                        # a second record of the same event: keep it as an alternative, never drop it
                        alt = {"date": v.get("date"), "place": v.get("place"), "from": self.file_label or "gedcom"}
                        alts = x.vitals[key].setdefault("alternatives", [])
                        if alt not in alts:
                            alts.append({k: val for k, val in alt.items() if val})
            for c in n.children:
                if c.tag in EVENT_MAP:
                    e = {"type": EVENT_MAP[c.tag], "date": c.val("DATE") or None,
                         "place": c.val("PLAC") or None, "value": c.text() or c.val("TYPE") or None,
                         # record detail kept by the exporting site: occupation, relation to head of household…
                         "note": _notes(c) or None}
                    if c.tag == "EVEN" and c.val("TYPE"):
                        e["value"] = f"{c.val('TYPE')}: {c.text()}".strip(": ")
                    cc = self.cites(c, e["type"])
                    all_cites += cc
                    if cc:
                        e["sources"] = sorted({ci["id"] for ci in cc})
                    x.events.append({k: v for k, v in e.items() if v})
                elif c.tag in ("MARR", "DIV"):
                    # some sites export a marriage on the person instead of (or as well as) on the family
                    e = {"type": "marriage" if c.tag == "MARR" else "divorce", "date": c.val("DATE") or None,
                         "place": c.val("PLAC") or None, "note": _notes(c) or None}
                    cc = self.cites(c, e["type"])
                    all_cites += cc
                    if cc:
                        e["sources"] = sorted({ci["id"] for ci in cc})
                    if e["date"] or e["place"]:
                        own.setdefault(xref, []).append({k: v for k, v in e.items() if v})
            all_cites += self.cites(n, "person")
            for o in n.all("OBJE"):
                obj = self.obje.get(o.value) if o.value.startswith("@") else o
                if obj is None:
                    continue
                f = obj.first("FILE")
                if f is None or self.catalog is None:
                    continue
                title = f.val("TITL") or obj.val("TITL") or "media"
                sid = self.catalog.find(gedcom_ref=o.value or f.value, gedcom_file=self.file_label)
                if not sid:
                    sid = self.catalog.add(
                        title=title, type="photograph", url=f.value or None,
                        evidence_class="documentary",
                        extra={"gedcom_ref": o.value or f.value, "gedcom_file": self.file_label,
                               "format": f.val("FORM"), "description": obj.val("_DSCR")})
                all_cites.append(citation(sid, evidence="media"))
            merged: dict[tuple, dict] = {}
            for c in all_cites:
                k = (c["id"], c.get("page"))
                if k in merged:
                    ev = merged[k].get("evidence", "")
                    if c.get("evidence") and c["evidence"] not in ev.split(", "):
                        merged[k]["evidence"] = f"{ev}, {c['evidence']}" if ev else c["evidence"]
                else:
                    merged[k] = dict(c)
            x.citations = list(merged.values())
            for note in n.all("NOTE"):
                if not note.value.startswith("@"):
                    x.notes.append(note.text())
            x.living = _living(x)
            x.extra["gedcom_xref"] = xref
            people[xref] = x
        # families -----------------------------------------------------------
        for fxref, f in self.fam.items():
            h, w = f.val("HUSB") or None, f.val("WIFE") or None
            if h in people and w in people:
                if w not in people[h].partners:
                    people[h].partners.append(w)
                if h not in people[w].partners:
                    people[w].partners.append(h)
            for tag, ty in (("MARR", "marriage"), ("DIV", "divorce")):
                ev = f.first(tag)
                if ev is None:
                    continue
                for me, other in ((h, w), (w, h)):
                    if me in people:
                        e = {"type": ty, "date": ev.val("DATE") or None, "place": ev.val("PLAC") or None,
                             "value": f"with {people[other].display}" if other in people else None}
                        cc = self.cites(ev, ty)
                        if cc:
                            e["sources"] = sorted({c["id"] for c in cc})
                            for c in cc:
                                people[me].citations.append(c)
                        people[me].events.append({k: v for k, v in e.items() if v})
            for ch in f.all("CHIL"):
                cid = ch.value
                if cid not in people:
                    continue
                c = people[cid]
                # skip non-biological links when marked (Ancestry _FREL/_MREL)
                frel = (ch.val("_FREL") or "").lower()
                mrel = (ch.val("_MREL") or "").lower()
                # a second set of parents is kept as an alternative, never dropped: the export does not
                # say which link is biological unless it is marked
                for par, rel, role in ((h, frel, "father"), (w, mrel, "mother")):
                    if par not in people:
                        continue
                    if rel not in ("", "natural", "birth", "biological"):
                        c.notes.append(f"Non-biological {role} link in import ({rel}): {people[par].display}")
                        c.extra.setdefault("alternate_parents", []).append({"role": role, "ref": par, "kind": rel})
                    elif getattr(c, role) in (None, par):
                        setattr(c, role, par)
                    else:
                        c.extra.setdefault("alternate_parents", []).append({"role": role, "ref": par, "kind": ""})
        for xref, evs in own.items():
            have = {(e.get("type"), _datekey(e.get("date"))) for e in people[xref].events}
            for e in evs:
                if (e["type"], _datekey(e.get("date"))) not in have or not e.get("date"):
                    if not any(e.get("date") == o.get("date") and e.get("place") == o.get("place") and e["type"] == o.get("type")
                               for o in people[xref].events):
                        people[xref].events.append(e)
                        have.add((e["type"], _datekey(e.get("date"))))
        return people

    def find(self, query: str) -> list[str]:
        """Find INDI xrefs by xref or case-insensitive name substring."""
        if query in self.indi:
            return [query]
        if f"@{query.strip('@')}@" in self.indi:
            return [f"@{query.strip('@')}@"]
        q = query.lower()
        out = []
        for xref, n in self.indi.items():
            for nm in n.all("NAME"):
                if q in nm.value.replace("/", "").lower():
                    out.append(xref)
                    break
        return out


def _notes(node: Node) -> str:
    """Inline NOTE text under an event (not pointers to shared note records)."""
    return "; ".join(t.text() for t in node.all("NOTE") if not t.value.startswith("@"))


def _datekey(date: str | None) -> str:
    return re.sub(r"\s+", " ", str(date or "").strip().lower())


def _living(x: Person):
    if "death" in x.vitals or "burial" in x.vitals:
        return False
    by = x.birth_year
    if by is None:
        return "unknown"
    return (_dt.date.today().year - by) < 105


def load_text(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")
