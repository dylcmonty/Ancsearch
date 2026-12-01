"""View models for the web UI: pedigree slots, family groups, and life timelines."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..profiles import coords_error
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


# ------------------------------------------------------------------ lineage: the surname lines and the haplogroup lines
# Every ancestor ``gens`` generations up heads one line, keyed by the path from the root to the head (M = father,
# F = mother).  A man heads his paternal (surname) line, always drawn; a woman heads her maternal line, drawn when its
# mt haplogroup is known or when it is the root's own.  The father's side is drawn in cool colours and the mother's
# side in warm ones; a line whose haplogroup is known is drawn in a white tint instead.
LINE_COLORS = {
    "MMMM": "#a9c9a9", "MMFM": "#3fb3a3", "MFMM": "#a6cf5b", "MFFM": "#b77fd6",   # sea foam, teal, lime, violet
    "FMMM": "#e2cd82", "FMFM": "#c7714f", "FFMM": "#d652a3", "FFFM": "#b0405f",   # pastel yellow, terracotta, magenta, burgundy
}
HAPLO_COLORS = {
    "MMMM": "#d6f0c8",                                                             # white green
    "MMMF": "#e3dbf8", "MMFF": "#d3e6fa", "MFMF": "#dadcfb", "MFFF": "#fbd3c3",   # white lavender, blue, periwinkle, salmon
    "FMMF": "#f9d6e3", "FMFF": "#efe2c2", "FFMF": "#fbdcc2", "FFFF": "#f8efb2",   # white pink, sand, peach, yellow
}
COLOR_NAMES = dict(zip(LINE_COLORS, ("sea foam", "teal", "lime", "violet", "pastel yellow", "terracotta", "magenta",
                                     "burgundy")))
HAPLO_NAMES = dict(zip(HAPLO_COLORS, ("white green", "white lavender", "white blue", "white periwinkle", "white salmon",
                                      "white pink", "white sand", "white peach", "white yellow")))


def _tint(color: str, f: float = 0.7) -> str:
    """``color`` mixed with white (``f`` = share of white)."""
    return "#" + "".join(f"{round(int(color[i:i + 2], 16) * (1 - f) + 255 * f):02x}" for i in (1, 3, 5))


def line_color(suffix: str, known: bool = False) -> str:
    """Colour of the line whose head is reached from the root by ``suffix``: shorter or longer paths reuse the colour
    of the first four steps (padded with the line's own step), so every depth gets a stable colour.  A maternal line
    (ending in F), or any line whose haplogroup is ``known``, gets a white tint."""
    s = (suffix + suffix[-1] * 4)[:4] if suffix else "MMMM"
    if known or s[-1] == "F":
        return HAPLO_COLORS.get(s) or _tint(LINE_COLORS.get(s, "#9b9b97"))
    return LINE_COLORS.get(s, "#9b9b97")


def line_title(suffix: str) -> str:
    """``MF`` -> "Father's mother's line"."""
    words = ["father" if c == "M" else "mother" for c in suffix]
    t = "'s ".join(words) + "'s line"
    return t[:1].upper() + t[1:]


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


def lineage(g: Graph, root: str = "0", use: dict[str, str] | None = None, gens: int = 4) -> dict:
    """The Lineage view's stacks: one line per ancestor ``gens`` generations up (the head, ``chain[0]``).

    A man heads his paternal (surname) line, continuing through every earlier father and crossing ``descends_from``
    gaps.  A woman heads her maternal line (``follows`` "mother"), continuing through every earlier mother; it is
    listed only when it carries a known mt haplogroup or is the root's own (all mothers).  ``suffix`` (also the
    ``key``) is the path from the root to the head (``MFFM`` = father's mother's mother's father); for a maternal
    line, ``start`` is the woman nearest the root on it, whose maternal line it is.  ``ancestors`` holds the people
    between the root and the heads, keyed by their suffix, so a page can draw the fork.  ``terminal`` is the
    haplogroup the line carries when a profile on it (or below it, on the same uninterrupted father or mother line)
    records one; a woman carries no Y.  ``color`` is a white tint when the haplogroup is known (``line_color``).

    ``use`` (``{child: parent}``) follows an alternate parent where one is recorded; ``choices`` lists every
    such fork so the page can offer the switch.
    """
    from itertools import product
    gens = max(1, min(6, int(gens)))
    lines, choices = [], []

    def fork(a: str | None, roles: tuple[str, ...]) -> None:
        for alt in alternate_parents(g, a) if a else []:
            if alt["role"] in roles and not any(c["child"]["id"] == a and c["alternate"]["id"] == alt["address"] for c in choices):
                rec = parents_of(g, a)[0 if alt["role"] == "father" else 1]
                choices.append({"child": node_info(g, a), "role": alt["role"], "recorded": node_info(g, rec) if rec else None,
                                "alternate": node_info(g, alt["address"]), "status": alt["status"], "basis": alt["basis"],
                                "active": (use or {}).get(a) == alt["address"]})

    at: dict[str, str | None] = {"": root}

    def node_at(s: str) -> str | None:
        if s not in at:
            child = node_at(s[:-1])
            at[s] = parents_using(g, child, use)[0 if s[-1] == "M" else 1] if child else None
        return at[s]

    fork(root, ("father", "mother"))
    ancestors = {}
    for k in range(1, gens):
        for t in product("MF", repeat=k):
            s = "".join(t)
            a = node_at(s)
            if a:
                fork(a, ("father", "mother"))
                ancestors[s] = node_info(g, a)

    def add_line(s: str) -> None:
        step = 0 if s[-1] == "M" else 1                     # a man's paternal line, a woman's maternal line
        head = node_at(s)
        chain = _chain(g, head, step, use)
        # people below the head who carry the same haplogroup: the same uninterrupted father (Y) or mother (mt) line
        follow = "M" if step == 0 else "F"
        carriers = []
        for i in range(len(s)):
            n = node_at(s[:i])
            if n and all(c == follow for c in s[i:]) and (step == 1 or g.nodes[n].sex != "F"):
                carriers.append(n)
        carriers += [c["id"] for c in chain if step == 1 or g.nodes[c["id"]].sex != "F"]
        parent = node_at(s[:1])
        terminal = _haplo(g, "y" if step == 0 else "mt", carriers, root) if chain or parent else None
        if step == 1 and not terminal and s != "F" * len(s):
            return                                          # an untested maternal line is left out
        for c in chain:
            fork(c["id"], ("father",) if step == 0 else ("mother",))
        start = node_at(s.rstrip("F") + "F") if step == 1 else None
        hp = g.nodes[head].data.get("identity", {}).get("name", {}) if head and step == 0 else {}
        title = line_title(s) if step == 0 else line_title(s.rstrip("F") + "F")[:-len("line")] + "maternal line"
        lines.append({"key": s, "suffix": s, "title": title, "side": "father" if s[0] == "M" else "mother",
                      "follows": "father" if step == 0 else "mother", "color": line_color(s, bool(terminal)),
                      "surname": str((hp or {}).get("surname") or ""), "start": node_info(g, start) if start else None,
                      "parent": node_info(g, parent) if parent else None, "chain": chain, "terminal": terminal})

    for t in product("MF", repeat=gens):
        add_line("".join(t))
    return {"root": node_info(g, root), "gens": gens, "ancestors": ancestors, "lines": lines, "choices": choices}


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


def _located(gaz: dict, place: str, missing: list[str]) -> dict:
    """{place, lat, lon, approx, label} for a place string, or just {place} when the gazetteer cannot place it."""
    place = str(place or "")
    row: dict = {"place": place}
    hit = locate_place(gaz, place) if place else None
    if hit:
        row.update(lat=hit[0], lon=hit[1], approx=not hit[2], label=_matched_name(place, hit[2], gaz))
    elif place and place not in missing:
        missing.append(place)
    return row


def life_places(g: Graph, gaz: dict, a: str, missing: list[str]) -> dict:
    """Where one person was born, died and was buried, and where they lived (residence and census events), each
    located through the gazetteer; coordinates recorded on a vital (``coords``) win and are ``exact``."""
    d = g.nodes[a].data
    v = d.get("vitals") or {}
    out: dict = {}
    for kind in ("birth", "death", "burial"):
        e = v.get(kind) or {}
        place, coords = str(e.get("place") or ""), e.get("coords")
        if not place and not coords:
            continue
        row = {"date": str(e.get("date") or ""), "inferred": bool(e.get("inferred"))}
        if isinstance(coords, (list, tuple)) and len(coords) == 2 and not coords_error(coords):
            row.update(place=place, lat=float(coords[0]), lon=float(coords[1]), approx=False, exact=True,
                       label=place.split(",")[0])
        else:
            row.update(_located(gaz, place, missing))
        out[kind] = row
    lived: dict[str, dict] = {}
    for ev in d.get("events") or []:
        if not isinstance(ev, dict) or ev.get("type") not in ("residence", "census") or not ev.get("place"):
            continue
        place = str(ev["place"])
        row = lived.get(place) or lived.setdefault(place, {**_located(gaz, place, missing), "dates": []})
        if ev.get("date") and str(ev["date"]) not in row["dates"]:
            row["dates"].append(str(ev["date"]))
    out["lived"] = sorted(lived.values(), key=lambda r: parse_date(r["dates"][0]) if r["dates"] else (9999, 0, 0))
    return out


def line_places(g: Graph, gaz: dict, root: str = "0", use: dict[str, str] | None = None, gens: int = 4) -> dict:
    """Everything the Map view draws for the lineage lines (``lineage``).

    ``core`` is the root and the ancestors between the root and the line heads (``suffix`` says where each sits);
    each line's ``people`` run from its head upward.  Every person row carries ``birth``, ``death`` and ``burial``
    ({place, date, lat, lon, approx, exact, label} where located) and ``lived`` (residence and census places,
    with their ``dates``).  For a quick birthplace route the birth fields are also copied onto the row itself
    (``place``, ``date``, ``lat``, ``lon``, ``approx``, ``label``, ``inferred``).  ``missing`` lists place strings
    the gazetteer could not place, for ``research/places.yaml``.
    """
    missing: list[str] = []
    data = lineage(g, root, use, gens)

    def row(n: dict, **extra) -> dict:
        lp = life_places(g, gaz, n["id"], missing)
        b = lp.get("birth") or {}
        flat = {k: b[k] for k in ("lat", "lon", "approx", "label") if k in b}
        places = {k: lp.get(k) for k in ("birth", "death", "burial")} | {"lived": lp["lived"]}
        return {**n, **extra, **places, "place": b.get("place", ""), "date": b.get("date", ""),
                "inferred": bool(b.get("inferred")), **flat}

    core = [row(data["root"], suffix="")]
    core += [row(n, suffix=s) for s, n in sorted(data["ancestors"].items(), key=lambda t: (len(t[0]), t[0].replace("M", "0")))]
    lines = [{k: line[k] for k in ("key", "suffix", "title", "side", "follows", "color", "surname", "start")} |
             {"child": line["suffix"][:-1], "people": [row(n) for n in line["chain"]]} for line in data["lines"]]
    return {"root": root, "gens": data["gens"], "core": core, "lines": lines, "missing": missing, "choices": data["choices"]}
