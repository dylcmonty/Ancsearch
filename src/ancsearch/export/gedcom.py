"""Export the workspace as GEDCOM 5.5.1 (widest import compatibility).

Living people are reduced to "Living <surname>" unless ``include_living``.
"""
from __future__ import annotations

import datetime as _dt

from ..profiles import Store
from ..sources import Catalog
from ..tree import build

VITAL_TAGS = {"birth": "BIRT", "baptism": "CHR", "death": "DEAT", "burial": "BURI"}
EVENT_TAGS = {"residence": "RESI", "occupation": "OCCU", "education": "EDUC",
              "immigration": "IMMI", "naturalization": "NATU", "census": "CENS",
              "probate": "PROB", "religion": "RELI"}


def export(store: Store, include_living: bool = False) -> str:
    g = build(store)
    cat = Catalog(store.ws).data
    ids = {a: f"@I{i+1}@" for i, a in enumerate(sorted(g.nodes))}
    src_ids = {s: f"@S{i+1}@" for i, s in enumerate(sorted(cat))}
    out = ["0 HEAD", "1 SOUR ANCSEARCH", "1 GEDC", "2 VERS 5.5.1", "2 FORM LINEAGE-LINKED",
           "1 CHAR UTF-8", f"1 DATE {_dt.date.today().strftime('%d %b %Y').upper()}"]
    fams: dict[tuple[str | None, str | None], dict] = {}
    for a, p in g.nodes.items():
        fa, mo = g.father.get(a), g.mother.get(a)
        if not (fa or mo):
            others = sorted(g.parents.get(a, ()))
            if others:
                fa = others[0]
                mo = others[1] if len(others) > 1 else None
        if fa or mo:
            fams.setdefault((fa, mo), {"children": []})["children"].append(a)
    for a, others in g.partners.items():
        for b in others:
            key = (a, b) if g.nodes[a].sex != "F" else (b, a)
            fams.setdefault(key, {"children": []})
    fam_ids = {k: f"@F{i+1}@" for i, k in enumerate(fams)}
    for a in sorted(g.nodes):
        p = g.nodes[a]
        living = p.living is True
        name = (p.data.get("identity") or {}).get("name") or {}
        out.append(f"0 {ids[a]} INDI")
        if living and not include_living:
            out.append(f"1 NAME Living /{name.get('surname','')}/")
        else:
            out.append(f"1 NAME {name.get('given','')} /{name.get('surname','')}/".rstrip())
        out.append(f"1 SEX {p.sex if p.sex in 'MF' else 'U'}")
        out.append(f"1 REFN {a}")
        out.append("2 TYPE ancsearch-address")
        if not (living and not include_living):
            for k, tag in VITAL_TAGS.items():
                v = p.vital(k)
                if v:
                    out.append(f"1 {tag}")
                    if v.get("date"):
                        out.append(f"2 DATE {v['date']}")
                    c = v.get("coords")
                    if v.get("place") or c:
                        out.append(f"2 PLAC {v.get('place') or ''}".rstrip())
                    if isinstance(c, (list, tuple)) and len(c) == 2:
                        try:
                            la, lo = float(c[0]), float(c[1])
                            out += ["3 MAP", f"4 LATI {'N' if la >= 0 else 'S'}{abs(la):.6f}",
                                    f"4 LONG {'E' if lo >= 0 else 'W'}{abs(lo):.6f}"]
                        except (TypeError, ValueError):
                            pass
            for e in p.data.get("events") or []:
                tag = EVENT_TAGS.get(e.get("type"))
                if not tag:
                    continue
                val = (" " + str(e["value"]).splitlines()[0]) if e.get("value") and tag in ("OCCU", "EDUC", "RELI") else ""
                out.append(f"1 {tag}{val}")
                if e.get("date"):
                    out.append(f"2 DATE {e['date']}")
                if e.get("place"):
                    out.append(f"2 PLAC {e['place']}")
            for c in p.data.get("sources") or []:
                if c.get("id") in src_ids:
                    out.append(f"1 SOUR {src_ids[c['id']]}")
                    if c.get("page"):
                        out.append(f"2 PAGE {c['page']}")
        for k, f in fam_ids.items():
            if a in fams[k]["children"]:
                out.append(f"1 FAMC {f}")
            if a in k:
                out.append(f"1 FAMS {f}")
    for k, f in fam_ids.items():
        out.append(f"0 {f} FAM")
        fa, mo = k
        if fa:
            out.append(f"1 HUSB {ids[fa]}")
        if mo:
            out.append(f"1 WIFE {ids[mo]}")
        for c in fams[k]["children"]:
            out.append(f"1 CHIL {ids[c]}")
    for s, sid in src_ids.items():
        e = cat[s]
        out.append(f"0 {sid} SOUR")
        out.append(f"1 TITL {e.get('title','')}")
        if e.get("url"):
            out.append(f"1 NOTE {e['url']}")
    out.append("0 TRLR")
    return "\n".join(out) + "\n"
