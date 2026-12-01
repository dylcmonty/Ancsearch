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
                          str(v.get("place") or ""), str(v.get("note") or ""), sources=list(v.get("sources") or [])))
    for e in d.get("events") or []:
        detail = "; ".join(str(x) for x in (e.get("value") or e.get("description"), e.get("note")) if x)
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


# ------------------------------------------------------------------ whole tree: ancestor lines
def node_info(g: Graph, a: str) -> dict:
    """Everything the hover card needs for one person."""
    p = g.nodes[a]
    v = p.data.get("vitals") or {}
    b, d = v.get("birth") or {}, v.get("death") or {}
    hg = (p.data.get("genetics") or {}).get("haplogroups") or {}
    hyp = (p.data.get("research") or {}).get("hypotheses") or []
    # a placeholder (no dates yet) explains itself with its first research hypothesis
    note = str(hyp[0]) if hyp and not (b.get("date") or d.get("date")) else ""
    return {"id": a, "name": p.name, "years": p.lifespan(), "sex": p.sex, "status": p.status, "note": note,
            "birth": " · ".join(str(x) for x in (b.get("date"), b.get("place")) if x),
            "death": " · ".join(str(x) for x in (d.get("date"), d.get("place")) if x),
            "y": (hg.get("y") or {}).get("value"), "mt": (hg.get("mt") or {}).get("value"),
            "dna": bool((p.data.get("genetics") or {}).get("samples"))}


def _anchor(g: Graph, a: str) -> tuple[str, dict] | None:
    """The descends_from anchor that continues a line past a research gap."""
    for link in ((g.nodes[a].data.get("research") or {}).get("descends_from") or []):
        t = g.aliases.get(str(link.get("address")), str(link.get("address")))
        if t in g.nodes:
            return t, link
    return None


def ancestor_lines(g: Graph, root: str = "0", maternal: str = "mt", branches: bool = False) -> dict:
    """The two direct lines of ``root``: father-to-father (Y) above, mother-to-mother (mt) below.

    By default only those two chains are returned (plus the root): ``col`` is the position along
    the chain, ``lane`` is -1 for the father's line and +1 for the mother's, and the page wraps
    each chain into as many left-to-right rows as fit the window.  A ``research.descends_from``
    link on the last person of a chain continues it across a dashed gap (its optional
    ``waypoints`` become milestone markers inside the gap), and the root's Y / mt haplogroups end
    the chains on dotted connectors.

    With ``branches=True`` every other direct ancestor is added too: each mother met along a
    father line (and each father met along a mother line) starts a new lane next to it;
    ``maternal="surname"`` then makes the mother's side follow fathers as well.
    """
    placed: dict[str, tuple[int, int]] = {}
    edges: list[dict] = []
    waypoints: dict[str, dict] = {}
    father = lambda a: parents_of(g, a)[0]
    mother = lambda a: parents_of(g, a)[1]

    def block(start: str, col: int, follow, branch) -> list[list[tuple[str, int]]]:
        row: list[tuple[str, int]] = []
        a, c = start, col
        seen_here: set[str] = set()
        while a and a not in seen_here:
            seen_here.add(a)
            row.append((a, c))
            nxt = follow(a)
            if nxt and nxt in {x for x, _ in row}:
                break
            if not nxt:
                anc = _anchor(g, a)
                if anc and anc[0] not in seen_here:
                    prev, label = a, str(anc[1].get("gap") or "gap")
                    for i, wp in enumerate(anc[1].get("waypoints") or []):   # milestones inside the gap
                        wid = f"wp:{a}:{i}"
                        waypoints[wid] = wp
                        c += 1
                        row.append((wid, c))
                        edges.append({"source": prev, "target": wid, "kind": "gap", "label": label})
                        prev, label = wid, ""
                    edges.append({"source": prev, "target": anc[0], "kind": "gap", "label": label})
                    a, c = anc[0], c + 1
                    continue
                break
            edges.append({"source": a, "target": nxt, "kind": "line"})
            a, c = nxt, c + 1
        subs = []
        for a, c in row if branches else ():
            b = None if a in waypoints else branch(a)
            if b:
                edges.append({"source": a, "target": b, "kind": "branch"})
                subs.append((c, b))
        rows = [row]
        for c, b in sorted(subs, key=lambda t: -t[0]):
            rows += block(b, c + 1, follow, branch)
        return rows

    out_nodes, cols = [], [0]
    out_nodes.append({**node_info(g, root), "col": 0, "lane": 0, "side": "root"})
    f, m = parents_of(g, root)
    top = block(f, 1, father, mother) if f else []
    if maternal == "surname" and branches:
        bottom = block(m, 1, father, mother) if m else []
    else:
        bottom = block(m, 1, mother, father) if m else []
    if f:
        edges.append({"source": root, "target": f, "kind": "branch"})
    if m:
        edges.append({"source": root, "target": m, "kind": "branch"})
    # top half: row i at lane i - len(top);  bottom half mirrored: row i at lane len(bottom) - i
    lanes = [(r, i - len(top), "father") for i, r in enumerate(top)]
    lanes += [(r, len(bottom) - i, "mother") for i, r in enumerate(bottom)]
    dup: set[str] = {root}
    for row, lane, side in lanes:
        for a, c in row:
            if a in dup:                    # pedigree collapse: keep the first placement
                continue
            dup.add(a)
            placed[a] = (c, lane)
            cols.append(c)
            if a in waypoints:
                wp = waypoints[a]
                out_nodes.append({"id": a, "name": str(wp.get("label") or "?"), "years": str(wp.get("when") or ""),
                                  "waypoint": {"label": str(wp.get("label") or ""), "when": str(wp.get("when") or ""),
                                               "detail": str(wp.get("detail") or "")},
                                  "col": c, "lane": lane, "side": side})
                continue
            out_nodes.append({**node_info(g, a), "col": c, "lane": lane, "side": side})

    def chain_end(start, step):
        a, seen = start, set()
        while a and a not in seen:
            seen.add(a)
            nxt = step(a)
            if not nxt:
                anc = _anchor(g, a)
                nxt = anc[0] if anc else None
            if not nxt or nxt not in placed:
                return a
            a = nxt
        return a

    hg = (g.nodes[root].data.get("genetics") or {}).get("haplogroups") or {}
    term_col = max(cols) + 1
    terminals = []
    for key, start, step, title in (("y", f, father, "Y-DNA"), ("mt", m, mother, "mtDNA")):
        h = hg.get(key) or {}
        if not start or not h.get("value"):
            continue
        end = chain_end(start, step)
        ref = h.get("refined") or {}
        label = f"{title} {ref.get('value') or h['value']}"
        sub = []
        if ref.get("candidate"):
            sub.append(f"candidate {ref['candidate']} ({ref.get('candidate_status', 'unconfirmed')})")
        sub.append(f"{h.get('status', '')} from {h.get('from_profile') or root}".strip())
        tid = f"hap:{key}"
        terminals.append({"id": tid, "label": label, "detail": "; ".join(sub), "col": term_col,
                          "lane": placed[end][1] if end in placed else 0, "kind": key,
                          "path": ref.get("candidate_path") or ""})
        edges.append({"source": end, "target": tid, "kind": "haplo"})
    keep = set(placed) | {root} | {t["id"] for t in terminals}
    edges = [e for e in edges if e["source"] in keep and e["target"] in keep]
    return {"nodes": out_nodes, "edges": edges, "terminals": terminals,
            "rows": {"father": len(top), "mother": len(bottom)}}


# ------------------------------------------------------------------ lineage: four stacks
LINEAGE = (  # key, title, which parent, which grandparent, step followed after that, haplogroup carried
    ("ff", "Father's father's line", 0, 0, 0, "y"),
    ("fm", "Father's mother's line", 0, 1, 1, "mt"),
    ("mf", "Mother's father's line", 1, 0, 0, "y"),
    ("mm", "Mother's mother's line", 1, 1, 1, "mt"),
)


def alternate_parents(g: Graph, a: str) -> list[dict]:
    """Other parents recorded for ``a`` (``research.alternate_parents``) that have a profile."""
    if a not in g.nodes:
        return []
    out = []
    for alt in (g.nodes[a].data.get("research") or {}).get("alternate_parents") or []:
        b = g.aliases.get(str(alt.get("address")), str(alt.get("address")))
        if b in g.nodes and alt.get("role") in ("father", "mother"):
            out.append({"child": a, "role": alt["role"], "address": b, "status": alt.get("status", "hypothesis"),
                        "basis": str(alt.get("basis") or "")})
    return out


def parents_using(g: Graph, a: str, use: dict[str, str] | None) -> tuple[str | None, str | None]:
    """Recorded parents of ``a``, unless ``use`` picks one of its alternate parents (``{child: parent}``)."""
    f, m = parents_of(g, a)
    pick = (use or {}).get(a)
    for alt in alternate_parents(g, a) if pick else []:
        if alt["address"] == pick:
            f, m = (pick, m) if alt["role"] == "father" else (f, pick)
    return f, m


def _chain(g: Graph, start: str | None, which: int, use: dict[str, str] | None = None) -> list[dict]:
    """``start`` and then each father (which=0) or mother (which=1), crossing ``descends_from`` gaps."""
    out, a, seen, gap = [], start, set(), ""
    while a and a in g.nodes and a not in seen:
        seen.add(a)
        out.append({**node_info(g, a), "gap": gap})
        gap = ""
        nxt = parents_using(g, a, use)[which]
        if not nxt and which == 0:
            anc = _anchor(g, a)
            if anc:
                nxt, gap = anc[0], str(anc[1].get("gap") or "research gap")
        a = nxt
    return out


def _haplo(g: Graph, key: str, carriers: list[str | None], root: str) -> dict | None:
    """The haplogroup a line carries, read from the first profile on it that has one."""
    found = [(a, ((g.nodes[a].data.get("genetics") or {}).get("haplogroups") or {}).get(key) or {})
             for a in carriers if a and a in g.nodes]
    found = [(a, h) for a, h in found if h.get("value")]
    if not found:
        return None
    a, h = next(((a, h) for a, h in found if h.get("refined")), found[0])
    ref = h.get("refined") or {}
    sub = []
    if ref.get("candidate"):
        sub.append(f"candidate {ref['candidate']} ({ref.get('candidate_status', 'unconfirmed')})")
    sub.append(f"{h.get('status', '')} on {a}".strip())
    return {"kind": key, "value": str(ref.get("value") or h["value"]),
            "label": f"{'Y-DNA' if key == 'y' else 'mtDNA'} {ref.get('value') or h['value']}",
            "detail": "; ".join(sub), "path": ref.get("candidate_path") or ""}


def lineage(g: Graph, root: str = "0", use: dict[str, str] | None = None) -> dict:
    """Four stacks for the Lineage view: through each parent, the father's-father and the
    mother's-mother style lines of both grandparents.

    Each line has the parent, the grandparent that heads it (``chain[0]``) and then every earlier
    father (Y lines) or mother (mt lines).  ``terminal`` is the haplogroup that line carries when a
    profile on it records one: the father's Y, the father's mt, the mother's father's Y, the
    mother's mt.  A woman carries no Y, so the mother's father's line has a terminal only if that
    grandfather (or someone above him) has a recorded Y haplogroup.

    ``use`` (``{child: parent}``) follows an alternate parent where one is recorded; ``choices``
    lists every such fork on the four lines so the page can offer the switch.
    """
    parents = parents_using(g, root, use)
    lines, choices = [], []

    def fork(a: str | None, roles: tuple[str, ...]) -> None:
        for alt in alternate_parents(g, a) if a else []:
            if alt["role"] in roles and not any(c["child"]["id"] == a and c["alternate"]["id"] == alt["address"] for c in choices):
                rec = parents_of(g, a)[0 if alt["role"] == "father" else 1]
                choices.append({"child": node_info(g, a), "role": alt["role"], "recorded": node_info(g, rec) if rec else None,
                                "alternate": node_info(g, alt["address"]), "status": alt["status"], "basis": alt["basis"],
                                "active": (use or {}).get(a) == alt["address"]})

    fork(root, ("father", "mother"))
    for key, title, pi, gi, step, hap in LINEAGE:
        parent = parents[pi]
        fork(parent, ("father", "mother"))
        head = parents_using(g, parent, use)[gi] if parent else None
        chain = _chain(g, head, step, use)
        for c in chain:
            fork(c["id"], ("father",) if step == 0 else ("mother",))
        # who shares this haplogroup besides the line itself (a woman carries no Y)
        extra = {"ff": [root if g.nodes[root].sex != "F" else None, parent], "fm": [parent],
                 "mf": [], "mm": [root, parent]}[key]
        carriers = extra + [c["id"] for c in chain]
        lines.append({"key": key, "title": title, "parent": node_info(g, parent) if parent else None,
                      "chain": chain, "terminal": _haplo(g, hap, carriers, root) if chain or parent else None})
    return {"root": node_info(g, root), "lines": lines, "choices": choices}


# ------------------------------------------------------------------ vertical pedigree
def ancestor_tree(g: Graph, focus: str, depth: int = 60) -> dict:
    """Nested ancestors of ``focus`` for the vertical pedigree; a ``descends_from`` anchor stands in
    for a missing father and is marked ``gap``."""
    def build(a: str, seen: frozenset, left: int, gap: str = "") -> dict:
        node = {"a": a, "gap": gap, "father": None, "mother": None}
        if left <= 0:
            return node
        f, m = parents_of(g, a)
        fgap = ""
        if not f:
            anc = _anchor(g, a)
            if anc:
                f, fgap = anc[0], str(anc[1].get("gap") or "research gap")
        if f and f in g.nodes and f not in seen:
            node["father"] = build(f, seen | {f}, left - 1, fgap)
        if m and m in g.nodes and m not in seen:
            node["mother"] = build(m, seen | {m}, left - 1)
        return node
    return build(focus, frozenset({focus}), depth)


# ------------------------------------------------------------------ local vertical tree
def local_tree(g: Graph, focus: str, up: int = 3) -> dict:
    """Focus in the centre, ``up`` generations of ancestors above, children and grandchildren
    below, siblings to the left and partners to the right.  Positions are in card units."""
    nodes: dict[str, dict] = {}
    edges: list[dict] = []

    def put(a, x, y, role):
        if a and a not in nodes:
            nodes[a] = {**node_info(g, a), "x": x, "y": y, "role": role}

    put(focus, 0.0, 0.0, "focus")
    span = 2 ** (up - 1)
    level = [focus]
    for k in range(1, up + 1):
        nxt = []
        w = 2 * span / 2 ** k
        for i, a in enumerate(level):
            pair = parents_of(g, a) if a else (None, None)
            single = sum(1 for x in pair if x) == 1
            for j, par in enumerate(pair):
                slot = 2 * i + j
                if par and par not in nodes:
                    # a lone known parent sits straight above the child instead of in its half-slot
                    x = nodes[a]["x"] if single else (slot + 0.5) * w - span
                    put(par, x, -float(k), "ancestor")
                    edges.append({"source": par, "target": a, "kind": "parent"})
                nxt.append(par if par in nodes and nodes[par]["role"] == "ancestor" else None)
        level = nxt
    f, m = parents_of(g, focus)
    anc = _anchor(g, focus) if not f else None
    if anc:                                 # line continues across a research gap
        put(anc[0], 0.0, -1.0, "anchor")
        edges.append({"source": anc[0], "target": focus, "kind": "gap", "label": str(anc[1].get("gap") or "gap")})
    for i, s in enumerate(siblings(g, focus)):
        put(s, -(i + 1.0) * 1.05, 0.0, "sibling")
        for par in (f, m):
            if par and s in nodes:
                edges.append({"source": par, "target": s, "kind": "parent"})
    for i, u in enumerate(unions(g, focus)):
        if u.partner:
            put(u.partner, (i + 1.0) * 1.05, 0.0, "partner")
            edges.append({"source": focus, "target": u.partner, "kind": "partner"})
    kids = [c for u in unions(g, focus) for c in u.children]
    widths = {c: max(1, len(g.children.get(c, ()))) for c in kids}
    total = sum(widths.values())
    x = -total / 2
    for c in kids:
        cx = x + widths[c] / 2
        put(c, cx * 1.05, 1.0, "child")
        edges.append({"source": focus, "target": c, "kind": "parent"})
        gk = sorted(g.children.get(c, ()), key=lambda a: (g.nodes[a].birth_year or 9999, a))
        for j, gc in enumerate(gk):
            put(gc, (x + j + 0.5) * 1.05, 2.0, "grandchild")
            edges.append({"source": c, "target": gc, "kind": "parent"})
        x += widths[c]
    return {"focus": focus, "nodes": list(nodes.values()),
            "edges": [e for e in edges if e["source"] in nodes and e["target"] in nodes]}


# ---------------------------------------------------------------- map of birthplaces
def _place_key(place: str) -> str:
    """Normalise a place string for gazetteer lookup: no brackets, tidy commas, lower case."""
    t = re.sub(r"\([^)]*\)", " ", str(place or ""))
    parts = [re.sub(r"\s+", " ", x).strip().lower() for x in t.split(",")]
    return ", ".join(x for x in parts if x)


def load_gazetteer(path) -> dict[str, tuple[float, float]]:
    """Read ``research/places.yaml``: ``"Place, Region, Country": [lat, lon]``."""
    import yaml
    try:
        raw = yaml.safe_load(open(path, encoding="utf-8")) or {}
    except OSError:
        return {}
    out = {}
    for k, v in raw.items():
        if isinstance(v, (list, tuple)) and len(v) == 2:
            try:
                out[_place_key(k)] = (float(v[0]), float(v[1]))
            except (TypeError, ValueError):
                pass
    return out


def locate_place(gaz: dict, place: str):
    """(lat, lon, exact) for a place: the full string, else its region, else its country."""
    parts = _place_key(place).split(", ")
    for i in range(len(parts)):
        hit = gaz.get(", ".join(parts[i:]))
        if hit:
            return hit[0], hit[1], i == 0
    return None


def _matched_name(place: str, exact: bool, gaz: dict) -> str:
    """Short map label: the place itself, or the region that was actually located."""
    parts = _place_key(place).split(", ")
    if not exact:
        for i in range(len(parts)):
            if ", ".join(parts[i:]) in gaz:
                return parts[i].title()
    return parts[0].title()


def line_places(g: Graph, gaz: dict, root: str = "0", use: dict[str, str] | None = None) -> dict:
    """Birthplaces along the four lineage stacks, in generation order, with coordinates where known.
    Each row also carries ``burial`` ({lat, lon, place, exact}) when the burial is placed: exact = coordinates on the
    profile, otherwise the gazetteer position of the burial place."""
    lines, missing = [], []
    data = lineage(g, root, use)
    for line in data["lines"]:
        people = []
        for n in ([line["parent"]] if line["parent"] else []) + line["chain"]:
            b = ((g.nodes[n["id"]].data.get("vitals") or {}).get("birth") or {})
            place = str(b.get("place") or "")
            row = {**n, "place": place, "date": str(b.get("date") or ""), "inferred": bool(b.get("inferred"))}
            hit = locate_place(gaz, place) if place else None
            if hit:
                row.update(lat=hit[0], lon=hit[1], approx=not hit[2], label=_matched_name(place, hit[2], gaz))
            elif place and place not in missing:
                missing.append(place)
            bu = ((g.nodes[n["id"]].data.get("vitals") or {}).get("burial") or {})
            bc, bplace = bu.get("coords"), str(bu.get("place") or "")
            if isinstance(bc, (list, tuple)) and len(bc) == 2:
                try:
                    row["burial"] = {"lat": float(bc[0]), "lon": float(bc[1]), "place": bplace, "exact": True}
                except (TypeError, ValueError):
                    pass
            elif bplace:
                bh = locate_place(gaz, bplace)
                if bh:
                    row["burial"] = {"lat": bh[0], "lon": bh[1], "place": bplace, "exact": False}
            people.append(row)
        lines.append({"key": line["key"], "title": line["title"], "shared_parent": line["key"] in ("fm", "mf"), "people": people})
    return {"root": root, "lines": lines, "missing": missing, "choices": data["choices"]}
