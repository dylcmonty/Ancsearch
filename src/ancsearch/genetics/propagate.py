"""Write observed haplogroups to the tested person's profile and inferred
constraints to every profile on the same uninterrupted uniparental line.

* Y-DNA follows father->son links (up the M-chain and down to sons).
* mtDNA follows mother->child links (up the F-chain, down to all children of
  women on the line, then onward only through daughters).

Inferred values are an *upper-resolution bound*: a modern terminal subclade may
have formed after an older ancestor lived, so older generations are compatible
with the observed haplogroup or one of its ancestral branches.
"""
from __future__ import annotations

from collections import deque

from ..profiles import Store
from ..tree import Graph, build


def _line_members(g: Graph, start: str, kind: str) -> list[str]:
    seen = {start}
    q = deque([start])
    out = []
    while q:
        a = q.popleft()
        # upward
        up = g.father.get(a) if kind == "y" else g.mother.get(a)
        if up and up not in seen and (kind == "mt" or g.nodes[up].sex != "F"):
            seen.add(up)
            out.append(up)
            q.append(up)
        # downward
        node = g.nodes[a]
        if kind == "y" and node.sex == "F":
            continue
        if kind == "mt" and node.sex == "M":
            continue
        for c in g.children.get(a, ()):
            parent_ok = (g.father.get(c) == a) if kind == "y" else (g.mother.get(c) == a)
            if not parent_ok or c in seen:
                continue
            if kind == "y" and g.nodes[c].sex == "F":
                continue
            seen.add(c)
            out.append(c)
            q.append(c)
    return out


def record(store: Store, address: str, kind: str, result: dict, sample_id: str) -> list[str]:
    """Store an observed result and propagate; return the addresses updated."""
    p = store.load(address)
    gen = p.data.setdefault("genetics", {})
    gen.setdefault("samples", [])
    if sample_id not in gen["samples"]:
        gen["samples"].append(sample_id)
    hg = gen.setdefault("haplogroups", {})
    hg[kind] = {**result, "status": "observed", "sample": sample_id}
    store.save(address, p.data)
    updated = [address]
    g = build(store)
    for a in _line_members(g, str(p.address), kind):
        q = store.load(a)
        qh = q.data.setdefault("genetics", {}).setdefault("haplogroups", {})
        cur = qh.get(kind) or {}
        if cur.get("status") == "observed":
            continue
        qh[kind] = {
            "value": result.get("value"),
            "status": "inferred",
            "from_profile": address,
            "sample": sample_id,
            "note": "inherited along an uninterrupted line; older generations may sit on an "
                    "ancestral branch of this haplogroup",
        }
        store.save(a, q.data)
        updated.append(a)
    return updated
