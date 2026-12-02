"""The paged family view of the Tree tab: the tree as a set of pages, loaded one at a time.

A *page* is one couple of the root's ancestors with their descendants, drawn like a genogram sheet:

* ``path`` names the page's top ancestor by the steps from the root (``M`` father, ``F`` mother: ``"FMM"`` is the
  root's mother's father's father) and ``d`` (1 to 3) how many generations the page reaches down.  The *focus* is
  the ancestor at ``path[:-d]``; the page shows the top couple's descendants down to the focus's generation, with
  the line from the top ancestor to the focus starred.
* ``path == ""`` is the root's own page: the root and partners with three generations of descendants.
* People who are not blood relatives of the root are shaded; a partner other than the one the line runs through
  (or, off the line, other than the partner with the most children) is joined by a dashed line.

Moving down has one way: the page whose top row holds the current focus.  Moving up has four: the focus's four
great-grandparent couples (the outer ring of the fan), or nearer couples where the tree stops short.  Every page
carries what the rulers need (the ancestor slots of its top generation, the depth of the tree), so the client can
jump to any part of the tree without loading the rest.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import product

from ..tree import Graph

DEPTH = 3          # generations from a page's top couple down to its focus
SLOT = 124         # pixels per person across
ROW = 150          # pixels per generation down
GAP = 22           # extra pixels between the children of different couples
MAX_SLOTS = 4096   # ruler slots listed per generation (pedigree collapse can multiply paths)
TOP = 40           # pixels above the first row (room for the up arrows)


def ancestor(g: Graph, root: str, path: str) -> str | None:
    """The person reached from ``root`` by ``path`` (M = father, F = mother), or None where the tree stops."""
    cur: str | None = root
    for ch in path:
        cur = (g.father if ch == "M" else g.mother).get(cur)   # type: ignore[arg-type]
        if cur is None:
            return None
    return cur


@dataclass
class Context:
    """What every page of one tree needs; cached by the app while the profiles are unchanged."""
    g: Graph
    root: str
    _blood: set[str] | None = None
    _depth: int | None = None
    _memo: dict[str, int] = field(default_factory=dict)

    @property
    def blood(self) -> set[str]:
        """The root, the root's ancestors and everyone descended from any of them."""
        if self._blood is None:
            g, anc, stack = self.g, {self.root}, [self.root]
            while stack:
                x = stack.pop()
                for t in (g.father, g.mother):
                    y = t.get(x)
                    if y and y not in anc:
                        anc.add(y)
                        stack.append(y)
            out, stack = set(anc), list(anc)
            while stack:
                x = stack.pop()
                for c in g.children.get(x, ()):
                    if c not in out:
                        out.add(c)
                        stack.append(c)
            self._blood = out
        return self._blood

    @property
    def depth(self) -> int:
        """Generations in the longest line above the root."""
        if self._depth is None:
            def up(x: str, seen: frozenset) -> int:
                if x in self._memo:
                    return self._memo[x]
                best = 0
                for t in (self.g.father, self.g.mother):
                    y = t.get(x)
                    if y and y not in seen:
                        best = max(best, 1 + up(y, seen | {y}))
                self._memo[x] = best
                return best
            self._depth = up(self.root, frozenset({self.root}))
        return self._depth


# ---------------------------------------------------------------- people and couples
def _birth_key(g: Graph, a: str):
    y = g.nodes[a].birth_year if a in g.nodes else None
    return (y is None, y or 0, a)


def _kids_with(g: Graph, p: str, q: str | None) -> list[str]:
    """Children of ``p`` whose other parent is ``q`` (``None``: no other parent known)."""
    out = []
    for c in g.children.get(p, ()):
        others = g.parents.get(c, set()) - {p}
        if (q is None and not others) or (q is not None and q in others):
            out.append(c)
    return sorted(out, key=lambda c: _birth_key(g, c))


def _partners(g: Graph, p: str, prefer: str | None = None) -> list[str]:
    """Partners of ``p``, the main one first: ``prefer`` (the partner the starred line runs through), else the
    partner with the most children together, then the rest in address order."""
    ps = set(g.partners.get(p, ()))
    for c in g.children.get(p, ()):
        ps |= g.parents.get(c, set()) - {p}
    ps.discard(p)
    order = sorted(ps, key=lambda q: (q != prefer, -len(_kids_with(g, p, q)), q))
    return order


@dataclass
class Union:
    left: int                 # member indexes in the unit's row
    right: int | None
    dashed: bool
    kids: list["Unit"]


@dataclass
class Unit:
    members: list[str]        # left to right on one row
    blood_idx: list[int]      # members whose children are drawn
    unions: list[Union]
    row: int
    w: float = 0
    mw: float = 0
    cw: float = 0


class _Builder:
    def __init__(self, ctx: Context, d: int, star: list[str]):
        self.ctx, self.g, self.d, self.star = ctx, ctx.g, d, star
        # the partner each starred person's line runs through: the other parent of the next starred person
        self.prefer: dict[str, str] = {}
        for a, b in zip(star, star[1:]):
            other = self.g.parents.get(b, set()) - {a}
            if other:
                self.prefer[a] = sorted(other)[0]

    def unit(self, anchors: list[str], row: int) -> Unit:
        """A row group: the anchors (blood people, normally one) with their partners, and below them the children
        of each couple.  Two anchors are the page's top couple."""
        g = self.g
        if row >= self.d:                                    # the focus generation: people only
            return Unit(members=list(anchors), blood_idx=[], unions=[], row=row)
        if len(anchors) == 2:                                # top couple: [left's others..., left, right, right's others...]
            a, b = anchors
            left_others = [q for q in _partners(g, a, b) if q != b]
            right_others = [q for q in _partners(g, b, a) if q != a]
            members = list(reversed(left_others)) + [a, b] + right_others
            ia, ib = len(left_others), len(left_others) + 1
            pairs = [(ia, ib, False)] + [(ia, members.index(q), True) for q in left_others] \
                + [(ib, members.index(q), True) for q in right_others] + [(ia, None, False), (ib, None, False)]
            blood_idx = [ia, ib]
        else:
            a = anchors[0]
            others = _partners(g, a, self.prefer.get(a))
            members = [a] + others
            pairs = [(0, i + 1, i > 0) for i in range(len(others))] + [(0, None, False)]
            blood_idx = [0]
        unions = []
        for li, ri, dashed in pairs:
            q = members[ri] if ri is not None else None
            kids = _kids_with(g, members[li], q)
            unions.append(Union(li, ri, dashed, [self.unit([c], row + 1) for c in kids]))
        return Unit(members=members, blood_idx=blood_idx, unions=unions, row=row)


def _measure(u: Unit) -> float:
    u.mw = len(u.members) * SLOT
    groups = [sum(_measure(k) for k in un.kids) for un in u.unions if un.kids]
    u.cw = sum(groups) + GAP * max(0, len(groups) - 1)
    u.w = max(u.mw, u.cw)
    return u.w


def _y(row: int) -> float:
    return TOP + row * ROW + 24


class _Placer:
    def __init__(self, b: _Builder, focus: str | None):
        self.b, self.g, self.ctx, self.focus = b, b.g, b.ctx, focus
        self.nodes: list[dict] = []
        self.edges: list[dict] = []
        self.count: dict[str, int] = {}
        self.starset = set(b.star)

    def node(self, a: str, x: float, row: int, member_of_top: bool) -> dict:
        g, p = self.g, self.g.nodes.get(a)
        k = self.count.get(a, 0)
        self.count[a] = k + 1
        hidden = 0
        if row >= self.b.d:
            hidden = len(g.children.get(a, ())) + len(g.partners.get(a, ()))
        n = {
            "id": a if k == 0 else f"{a}#{k}", "addr": a, "x": round(x, 1), "y": round(_y(row), 1), "row": row,
            "name": p.name if p else a, "years": p.lifespan() if p else "", "sex": p.sex if p else "U",
            "status": p.status if p else "", "blood": a in self.ctx.blood, "star": a in self.starset,
            "focus": a == self.focus, "top": member_of_top, "more": hidden, "again": k > 0,
        }
        self.nodes.append(n)
        return n

    def place(self, u: Unit, x0: float) -> list[dict]:
        if u.cw >= u.mw:
            mx, cx = x0 + (u.cw - u.mw) / 2, x0
        else:
            mx, cx = x0, x0 + (u.mw - u.cw) / 2
        y = _y(u.row)
        made = [self.node(a, mx + SLOT / 2 + i * SLOT, u.row, u.row == 0) for i, a in enumerate(u.members)]
        for un in u.unions:                                   # couple lines first, so drops start on them
            if un.right is None:
                continue
            xa, xb = made[un.left]["x"], made[un.right]["x"]
            lift = 12 * (abs(un.right - un.left) - 1)       # skip over the people in between
            if lift:
                self.edges += [{"x1": xa, "y1": y, "x2": xa, "y2": y - 18 - lift, "dash": un.dashed},
                               {"x1": xa, "y1": y - 18 - lift, "x2": xb, "y2": y - 18 - lift, "dash": un.dashed},
                               {"x1": xb, "y1": y - 18 - lift, "x2": xb, "y2": y, "dash": un.dashed}]
            else:
                self.edges.append({"x1": xa, "y1": y, "x2": xb, "y2": y, "dash": un.dashed})
        x = cx
        groups = [un for un in u.unions if un.kids]
        bar_y = y + ROW * 0.5
        for un in groups:
            heads = []
            for k in un.kids:
                kn = self.place(k, x)
                heads.append(kn[0])
                x += k.w
            x += GAP
            if un.right is None:
                mid, top_y = made[un.left]["x"], y + 22
            else:
                xa, xb = made[un.left]["x"], made[un.right]["x"]
                lift = 12 * (abs(un.right - un.left) - 1)
                mid, top_y = (xa + xb) / 2, (y - 18 - lift) if lift else y
            xs = [h["x"] for h in heads] + [mid]
            self.edges.append({"x1": mid, "y1": top_y, "x2": mid, "y2": bar_y, "dash": un.dashed})
            self.edges.append({"x1": min(xs), "y1": bar_y, "x2": max(xs), "y2": bar_y, "dash": False})
            for h in heads:
                self.edges.append({"x1": h["x"], "y1": bar_y, "x2": h["x"], "y2": h["y"] - 22, "dash": False})
        return made


# ---------------------------------------------------------------- navigation data
def _slot_index(path: str) -> int:
    return int(path.replace("M", "0").replace("F", "1"), 2) if path else 0


def slots(ctx: Context, gen: int) -> dict:
    """The root's ancestors ``gen`` generations up, as ruler slots (Ahnentafel order: fathers first)."""
    g, level, cut = ctx.g, [("", ctx.root)], False
    for _ in range(gen):
        nxt = []
        for p, a in level:
            for ch, t in (("M", g.father), ("F", g.mother)):
                y = t.get(a)
                if y:
                    nxt.append((p + ch, y))
        if len(nxt) > MAX_SLOTS:
            nxt, cut = nxt[:MAX_SLOTS], True
        level = nxt
    return {"gen": gen, "total": 2 ** gen, "truncated": cut,
            "list": [[_slot_index(p), p, a, g.nodes[a].name] for p, a in level if a in g.nodes]}


def fan(ctx: Context, fpath: str) -> list[dict]:
    """Three rings of the focus's ancestors: 2 parents, 4 grandparents, 8 great-grandparents."""
    out = []
    for k in range(1, DEPTH + 1):
        for i, s in enumerate("".join(t) for t in product("MF", repeat=k)):
            a = ancestor(ctx.g, ctx.root, fpath + s)
            p = ctx.g.nodes.get(a) if a else None
            out.append({"ring": k, "i": i, "suffix": s, "addr": a, "name": p.name if p else "",
                        "sex": p.sex if p else ("M" if s[-1] == "M" else "F")})
    return out


def up_options(ctx: Context, px: str) -> list[dict]:
    """Pages above the ancestor at ``px``: their great-grandparent couples (up to four), else grandparent
    couples, else their parents."""
    for k in (3, 2, 1):
        opts = []
        for pre in ("".join(t) for t in product("MF", repeat=k - 1)):
            m, f = ancestor(ctx.g, ctx.root, px + pre + "M"), ancestor(ctx.g, ctx.root, px + pre + "F")
            if m or f:
                opts.append({"path": px + pre + ("M" if m else "F"), "d": k})
        if opts:
            return opts
    return []


def default_path(ctx: Context) -> str:
    """The first page: the root's great-grandparent couple on the father's father's side, or the nearest that
    exists; the root's own page when the root has no parents."""
    for k in (3, 2, 1):
        for s in ("".join(t) for t in product("MF", repeat=k)):
            if ancestor(ctx.g, ctx.root, s):
                return s
    return ""


def page(ctx: Context, path: str, d: int | None = None) -> dict:
    """One page (see the module docstring).  Raises KeyError when ``path`` leads off the tree."""
    g, root = ctx.g, ctx.root
    path = "".join(ch for ch in path.upper() if ch in "MF")
    top = ancestor(g, root, path)
    if top is None:
        raise KeyError(path)
    if path:
        d = max(1, min(DEPTH, d or DEPTH, len(path)))
        fpath = path[:-d]
        star = [ancestor(g, root, path[:len(path) - k]) for k in range(d + 1)]   # top ... focus
        other = ancestor(g, root, path[:-1] + ("F" if path[-1] == "M" else "M"))
        anchors = [top, other] if other else [top]
    else:
        d, fpath, star, anchors = DEPTH, "", [root], [root]
    star = [s for s in star if s]
    focus = ancestor(g, root, fpath)
    b = _Builder(ctx, d, star)
    u = b.unit(anchors, 0)
    _measure(u)
    pl = _Placer(b, focus)
    pl.place(u, 0)
    # up arrows: on each top-row person who is the root's ancestor on this path (the top couple)
    ups = {}
    if path:
        for a, px in ((top, path), (other, path[:-1] + ("F" if path[-1] == "M" else "M"))):
            if a:
                ups[a] = {"path": px, "options": up_options(ctx, px)}
    else:
        ups[root] = {"path": "", "options": up_options(ctx, "")}
    down = None
    if path:
        k = min(DEPTH, len(fpath))
        down = {"path": fpath, "d": k} if k else {"path": "", "d": 0}
    chain = []
    for k in range(len(path) + 1):
        a = ancestor(g, root, path[:k])
        chain.append({"gen": k, "addr": a, "name": g.nodes[a].name if a in g.nodes else ""})
    fp = g.nodes.get(focus) if focus else None
    tp = g.nodes.get(top)
    op = g.nodes.get(anchors[1]) if len(anchors) > 1 else None
    return {
        "root": root, "path": path, "d": d, "focus": focus, "focus_path": fpath,
        "focus_name": fp.name if fp else "", "top": list(anchors),
        "title": (f"{tp.name} & {op.name}" if op else tp.name) if tp else "",
        "nodes": pl.nodes, "edges": pl.edges, "w": round(u.w, 1), "h": TOP + (d + 1) * ROW,
        "ups": ups, "down": down, "fan": fan(ctx, fpath),
        "slots": slots(ctx, len(path)) if path else None, "depth": ctx.depth, "chain": chain,
    }
