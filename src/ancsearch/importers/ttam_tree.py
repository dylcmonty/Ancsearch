"""23andMe ``family_tree.json`` -> person records.

The 23andMe tree mixes DNA-predicted placements with user edits, and many
nodes are unnamed placeholders.  Everything imported is ``imported-tree``
evidence with research status ``provisional``.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..place import Person
from ..sources import Catalog, citation


def _occ(o: Any) -> dict:
    """Normalise a 23andMe *_occurrence value to {date, place}."""
    if not o:
        return {}
    if isinstance(o, str):
        return {"date": o}
    if isinstance(o, dict) and o.get("year"):
        date = "-".join(f"{int(o[k]):0{w}d}" for k, w in (("year", 4), ("month", 2), ("day", 2))
                        if str(o.get(k) or "").isdigit())
        place = o.get("location") or ", ".join(
            str(o[k]) for k in ("city", "county", "state", "country") if o.get(k))
        return {k: v for k, v in {"date": date, "place": place}.items() if v}
    if isinstance(o, dict):
        date = o.get("date") or o.get("date_string")
        if isinstance(date, dict):
            date = "-".join(str(date[k]) for k in ("year", "month", "day") if date.get(k))
        place = o.get("place") or o.get("location") or o.get("location_string")
        if isinstance(place, dict):
            place = ", ".join(str(v) for v in place.values() if v and isinstance(v, (str, int)))
        return {k: v for k, v in {"date": date, "place": place}.items() if v}
    return {}


def _sex(v: Any) -> str:
    s = str(v or "").strip().upper()[:1]
    return s if s in ("M", "F") else "U"


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def people(data: dict, catalog: Catalog | None, label: str,
           skip_unnamed_leaves: bool = True) -> tuple[dict[str, Person], str]:
    trees = data.get("trees") or []
    if not trees:
        raise ValueError("no trees in file")
    tree = max(trees, key=lambda t: len(t.get("nodes") or []))
    ann_by_node: dict[str, dict] = {}
    ann_by_id: dict[str, dict] = {}
    for a in data.get("annotations") or []:
        if a.get("tree_node_id"):
            ann_by_node[a["tree_node_id"]] = a
        if a.get("id"):
            ann_by_id[a["id"]] = a
    src_id = None
    if catalog is not None:
        src_id = catalog.find(title=f"23andMe family tree export ({label})")
        if not src_id:
            src_id = catalog.add(title=f"23andMe family tree export ({label})", type="family-tree",
                                 evidence_class="imported-tree", repository="23andMe",
                                 extra={"tree_version": tree.get("tree_version")})
    out: dict[str, Person] = {}
    start = None
    for n in tree.get("nodes") or []:
        a = ann_by_node.get(n["id"]) or ann_by_id.get(n.get("annotation_id") or "") or {}
        given = a.get("first_name") or n.get("first_name") or ""
        surname = a.get("last_name") or n.get("last_name") or ""
        x = Person(id=n["id"], given=given, surname=surname, sex=_sex(a.get("sex") or n.get("sex")))
        if a.get("married_name"):
            x.alt_names.append({"given": given, "surname": a["married_name"], "type": "married"})
        b, d = _occ(a.get("birth_occurrence")), _occ(a.get("death_occurrence"))
        if b:
            x.vitals["birth"] = b
        if d:
            x.vitals["death"] = d
        r = _occ(a.get("residence_occurrence"))
        if r:
            x.events.append({"type": "residence", **r})
        if a.get("deceased") is True or d:
            x.living = False
        rel = n.get("relationship_id") or a.get("relationship_id")
        bits = [f"23andMe relationship to tester: {rel}"] if rel else []
        if n.get("num_shared"):
            bits.append("genetically matched relative in 23andMe")
        if a.get("is_adopted"):
            bits.append("marked adopted in 23andMe")
        if src_id:
            x.citations.append(citation(src_id, entry=n["id"], evidence="; ".join(bits) or "tree node"))
        x.extra.update({"ttam_node": n["id"], "ttam_relationship": rel,
                        "ttam_dna_match": bool(n.get("num_shared"))})
        pids = [p for p in n.get("parent_ids") or [] if p]
        x.parents_unknown_role = pids
        x.partners = [p for p in n.get("partner_ids") or [] if p]
        if rel == "you":
            start = n["id"]
        out[n["id"]] = x
    # resolve parent roles from sex
    for x in out.values():
        rest = []
        for p in x.parents_unknown_role:
            if p in out and out[p].sex == "M" and not x.father:
                x.father = p
            elif p in out and out[p].sex == "F" and not x.mother:
                x.mother = p
            else:
                rest.append(p)
        x.parents_unknown_role = rest
    if skip_unnamed_leaves:
        _prune(out, keep={start} if start else set())
    if start is None:
        raise ValueError("no 'you' node in tree")
    return out, start


def _prune(people: dict[str, Person], keep: set[str]) -> None:
    """Drop unnamed placeholders that do not lead to any named person."""
    changed = True
    while changed:
        changed = False
        deg: dict[str, int] = {k: 0 for k in people}
        for x in people.values():
            for o in x.parent_ids() + x.partners:
                if o in people:
                    deg[x.id] += 1
                    deg[o] += 1
        for pid, x in list(people.items()):
            if pid in keep or x.given or x.surname:
                continue
            if deg[pid] <= 1:
                del people[pid]
                changed = True
        for x in people.values():
            x.father = x.father if x.father in people else None
            x.mother = x.mother if x.mother in people else None
            x.parents_unknown_role = [p for p in x.parents_unknown_role if p in people]
            x.partners = [p for p in x.partners if p in people]
