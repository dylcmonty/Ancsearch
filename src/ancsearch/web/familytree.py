"""The Tree view: the root at the foot of a trunk, the ancestor lines as coloured branches.

What is drawn
-------------
* ``root`` and ``core``: the root and every ancestor up to the line heads.  Their edges carry one strand per
  line passing through them, so the trunk is a bundle that splits generation by generation.
* ``line``: each line's head and its earlier generations, in the line's colour: a man's paternal (surname) line
  through every earlier father; a woman's maternal line through every earlier mother, drawn only when its mt
  haplogroup is known or it is the root's own (see ``views.lineage``).  A ``descends_from`` gap is a dashed stretch
  as tall as the generations it is thought to span.
* ``side`` (only with ``sides=True``): a direct paternal line that joins a coloured line through a woman: the
  mother of a man on a line followed up through her fathers.  Drawn as a thinner tributary in the same colour
  when it is at least ``side_min`` men long, or holds a notable person or a coat of arms.
* ``branch``: gray twigs leading from anything above to notable people (titles found in the name, such as
  "King of ...", or a ``notable`` field on the profile).  The people in between are plain gray dots.

Each node gets ``x``/``y`` in pixels (``y`` grows upward from the root at 0, so the page flips it).  The layout
is a tidy tree: every subtree is packed against its neighbours level by level (Reingold-Tilford style contours),
a line stays straight, and a fork sits between its two parents.
"""
from __future__ import annotations

import re
from itertools import product

from ..tree import Graph
from . import views

GY = 52            # pixels per generation
SEP = 12           # minimum gap between neighbouring dots (pixels)
RADIUS = {"root": 20, "core": 13, "head": 13, "line": 9, "end": 13, "side": 7, "side-end": 9,
          "branch": 3.5, "notable": 11, "extra": 8}

# Title words, most prominent first.  A title counts when it is followed by "of" ("Edward I King of England",
# "Henry Count of Portugal"), so given names such as Earl or Duke are not mistaken for titles.  Titles listed in
# ``identity.titles`` count without the "of".
TITLE_RANK = (
    (1, ("emperor", "empress", "king", "queen", "tsar", "tsarina")),
    (2, ("prince", "princess", "duke", "duchess", "archduke", "archduchess")),
    (3, ("count", "countess", "earl", "margrave", "marquess", "marquis", "marchioness", "viscount", "viscountess",
         "landgrave")),
    (4, ("baron", "baroness", "lord", "lady", "laird", "thane")),
)
RANK_OF = {w: r for r, ws in TITLE_RANK for w in ws}
RANK_LABEL = {1: "emperors, kings and queens", 2: "also princes and dukes", 3: "also earls, counts and viscounts",
              4: "also barons and lords"}


def notability(p) -> tuple[int, str]:
    """(rank, title) of a person: 1 = monarchs ... 4 = lesser titles; (0, "") when not notable.

    ``notable: false`` on a profile hides someone; ``notable: true``, a reason string, or ``{rank, reason}``
    marks them by hand (rank 1 unless given)."""
    n = p.data.get("notable")
    if n is False:
        return 0, ""
    if isinstance(n, dict):
        return max(1, int(n.get("rank") or 1)), str(n.get("reason") or "notable")
    if n:
        return 1, ("notable" if n is True else str(n))
    best = (0, "")
    titles = (p.data.get("identity") or {}).get("titles") or []
    for text, need_of in [(p.name, True)] + [(str(t), False) for t in (titles if isinstance(titles, list) else [titles])]:
        words = text.replace(",", " ").split()
        for i, w in enumerate(words):
            r = RANK_OF.get(w.lower())
            if not r or (need_of and (i + 1 >= len(words) or words[i + 1].lower() != "of")):
                continue
            if not best[0] or r < best[0]:
                best = (r, " ".join(words[i:]))
    return best


def _media(p, kind: str) -> dict | None:
    m = (p.data.get("media") or {}).get(kind)
    if isinstance(m, str):
        m = {"file": m}
    return m if isinstance(m, dict) and m.get("file") else None


class Images:
    """Picture for a dot: the person's own coat of arms, else arms carried down their father's line (crossing a
    ``descends_from`` gap), else their portrait; None means the page draws a man or woman silhouette."""

    def __init__(self, g: Graph):
        self.g, self._arms = g, {}

    def arms(self, a: str) -> tuple[dict, str] | None:
        todo, found = [], None
        while a and a in self.g.nodes and a not in self._arms:
            self._arms[a] = None                       # cycle guard
            todo.append(a)
            own = _media(self.g.nodes[a], "arms")
            if own:
                found = (own, a)
                break
            f = views.parents_of(self.g, a)[0]
            if not f:
                anc = views._anchor(self.g, a)
                f = anc[0] if anc else None
            a = f
        else:
            found = self._arms.get(a) if a else None
        for t in todo:
            self._arms[t] = found
        return found

    def image(self, a: str) -> dict | None:
        p = self.g.nodes[a]
        hit = self.arms(a)
        if hit:
            m, owner = hit
            return {"src": str(m["file"]), "kind": "arms", "own": owner == a,
                    "from": "" if owner == a else self.g.nodes[owner].name,
                    "family": str(m.get("family") or ""), "blazon": str(m.get("blazon") or "")}
        m = _media(p, "portrait")
        if m:
            return {"src": str(m["file"]), "kind": "portrait", "own": True, "from": "", "family": "", "blazon": ""}
        return None


def _gap_gens(label: str) -> int:
    """Generations a research gap is thought to span, from its label ("count estimated (8, +/-1)" -> 8)."""
    m = re.search(r"\((\d{1,2})\b", label or "") or re.search(r"~\s*(\d{1,2})\s*gen", label or "")
    return max(1, min(30, int(m.group(1)))) if m else 1


def family_tree(g: Graph, root: str = "0", use: dict[str, str] | None = None, gens: int = 4, rank: int = 2,
                side_min: int = 3, limit: int = 900, sides: bool = False, opened: dict[str, int] | None = None,
                closed: set[str] | None = None) -> dict:
    """Nodes and edges of the Tree view, laid out.  ``rank`` (0-4) chooses how far down the titles the gray
    branches reach (0 = no branches); ``limit`` caps how many branch dots are added.

    ``opened`` maps a drawn person to a number of generations: all their ancestors that far up are added (kind
    ``extra``), so a branch can be loaded a chunk at a time.  ``closed`` people have everything above them taken
    off.  Every node reports ``more`` (parents in the tree but not drawn) and ``hidden`` (people a close removed)."""
    data = views.lineage(g, root, use, gens)
    gens = data["gens"]
    images = Images(g)
    nodes: dict[str, dict] = {}
    colors = {ln["suffix"]: ln["color"] for ln in data["lines"]}
    suffixes = [ln["suffix"] for ln in data["lines"]]

    def add(a: str, kind: str, level: float, down: str | None, line: str = "", gap: str = "", lines=(), side=""):
        if a in nodes or a not in g.nodes:
            return False
        nr, title = notability(g.nodes[a])
        nodes[a] = {**views.node_info(g, a), "kind": kind, "level": level, "down": down, "up": [], "main": None,
                    "line": line, "color": colors.get(line) or (views.line_color(line) if line else ""), "gap": gap,
                    "lines": list(lines), "side": side, "rank": nr, "title": title, "image": images.image(a)}
        if down:
            nodes[down]["up"].append(a)
        return True

    add(root, "root", 0, None, lines=suffixes)
    at = {"": root}
    for k in range(1, gens):
        for t in product("MF", repeat=k):
            s = "".join(t)
            a = data["ancestors"].get(s, {}).get("id")
            below = at.get(s[:-1])
            if a and below and add(a, "core", k, below, lines=[x for x in suffixes if x.startswith(s)],
                                   side="father" if s[0] == "M" else "mother"):
                at[s] = a

    # coloured lines, from their heads up
    line_nodes: list[tuple[str, dict]] = []
    for ln in data["lines"]:
        s, below, level = ln["suffix"], at.get(ln["suffix"][:-1]), len(ln["suffix"])
        side = ln["side"]
        for i, c in enumerate(ln["chain"]):
            if not below:
                break
            gap = c.get("gap") or ""
            level += _gap_gens(gap) if (i and gap) else (1 if i else 0)
            kind = "head" if i == 0 else ("end" if i == len(ln["chain"]) - 1 else "line")
            if not add(c["id"], kind, level, below, line=s, gap=gap, side=side,
                       lines=[x for x in suffixes if x.startswith(s)] if i == 0 else [s]):
                break
            if i:
                nodes[below]["main"] = c["id"]
            else:
                at[s] = c["id"]
            line_nodes.append((c["id"], ln))
            below = c["id"]

    # side lines: direct paternal lines joining a coloured line
    def fathers(a: str) -> list[str]:
        out, seen = [], set()
        while a and a in g.nodes and a not in seen:
            seen.add(a)
            out.append(a)
            a = views.parents_using(g, a, use)[0]
        return out

    for a, ln in (line_nodes if sides else []):
        f, m = views.parents_using(g, a, use)
        off = m if ln["follows"] == "father" else f
        if not off or off in nodes:
            continue
        run = ([off] + fathers(views.parents_using(g, off, use)[0])) if g.nodes[off].sex == "F" else fathers(off)
        run = [x for x in run if x]
        men = sum(1 for x in run if g.nodes[x].sex != "F")
        special = any(_media(g.nodes[x], "arms") for x in run) or \
            any(0 < notability(g.nodes[x])[0] <= max(rank, 1) for x in run)
        if men < side_min and not special:
            continue
        below, level = a, nodes[a]["level"]
        for i, x in enumerate(run):
            level += 1
            if not add(x, "side-end" if i == len(run) - 1 else "side", level, below, line=ln["suffix"], lines=[ln["suffix"]],
                       side=ln["side"]):
                break
            if i:
                nodes[below]["main"] = x
            below = x

    # gray branches to notable ancestors: breadth-first from everything drawn so far, shortest attachment wins
    if rank > 0:
        pred: dict[str, str] = {}
        frontier = list(nodes)
        order: list[str] = []
        while frontier:
            nxt = []
            for a in frontier:
                for p in views.parents_using(g, a, use):
                    if p and p in g.nodes and p not in nodes and p not in pred:
                        pred[p] = a
                        order.append(p)
                        nxt.append(p)
            frontier = nxt
        targets = [a for a in order if 0 < notability(g.nodes[a])[0] <= rank]
        targets.sort(key=lambda a: notability(g.nodes[a])[0])          # stable: nearer first within a rank
        added = 0
        for t in targets:
            path, a = [], t
            while a not in nodes:
                path.append(a)
                a = pred[a]
            if added + len(path) > limit:
                continue
            for x in reversed(path):
                below = pred[x]
                side = nodes[below]["side"] or ("father" if (g.nodes[below].sex != "F") else "mother")
                nr = notability(g.nodes[x])[0]
                add(x, "notable" if 0 < nr <= rank else "branch", nodes[below]["level"] + 1, below, side=side)
                added += 1

    # branches the user opened: all ancestors of the person, ``opened[a]`` generations up (a chunk at a time)
    pending = dict(opened or {})
    while pending:
        ready = [a for a in pending if a in nodes]
        if not ready:
            break
        for a in ready:
            frontier = [a]
            for _ in range(max(1, min(8, int(pending.pop(a) or 3)))):
                nxt = []
                for x in frontier:
                    f, m = views.parents_using(g, x, use)
                    for p, role in ((f, "father"), (m, "mother")):
                        if p and add(p, "extra", nodes[x]["level"] + 1, x, side=nodes[x]["side"] or role):
                            nxt.append(p)
                frontier = nxt

    # closed branches: take off everything above the person
    shut = {a for a in (closed or ()) if a in nodes and a != root}
    hidden: dict[str, int] = {}
    for a in sorted(shut, key=lambda a: nodes[a]["level"] if a in nodes else 0):
        if a not in nodes:
            continue                                   # inside a branch closed further down
        gone, stack = [], list(nodes[a]["up"])
        while stack:
            x = stack.pop()
            if x in nodes:
                gone.append(x)
                stack.extend(nodes[x]["up"])
        for x in gone:
            del nodes[x]
        nodes[a]["up"], nodes[a]["main"] = [], None
        hidden[a] = len(gone)
    for a, n in nodes.items():
        n["more"] = sum(1 for p in views.parents_using(g, a, use) if p and p in g.nodes and p not in nodes)
        n["closed"] = a in hidden
        n["hidden"] = hidden.get(a, 0)

    # order each node's parents: the line itself in the middle, extras on the outer side of the tree
    for n in nodes.values():
        if n["main"] and len(n["up"]) > 1:
            extra = [u for u in n["up"] if u != n["main"]]
            n["up"] = extra + [n["main"]] if n["side"] == "father" else [n["main"]] + extra
        elif not n["main"] and len(n["up"]) == 2:
            f, m = views.parents_using(g, n["id"], use)
            n["up"].sort(key=lambda u: 0 if u == f else 1)
    _layout(nodes, root, gens)
    edges = [{"source": n["down"], "target": a, "gap": bool(n["gap"]) and n["kind"] not in ("head",)}
             for a, n in nodes.items() if n["down"]]
    legend = [{k: ln[k] for k in ("suffix", "title", "side", "follows", "color", "surname")} |
              {"start": ln["start"]["name"] if ln["start"] else ""} |
              {"head": ln["chain"][0]["name"] if ln["chain"] else "", "gens": len(ln["chain"]),
               "end": ln["chain"][-1]["name"] if ln["chain"] else "",
               "terminal": ln["terminal"]["label"] if ln["terminal"] else ""} for ln in data["lines"]]
    return {"root": root, "gens": gens, "rank": rank, "nodes": list(nodes.values()), "edges": edges,
            "lines": legend, "choices": data["choices"]}


def _half_width(n: dict) -> tuple[float, float]:
    """Space a dot needs to its left and right; permanent labels sit to the right."""
    r = RADIUS.get(n["kind"], 8)
    right = r
    if n["kind"] in ("root", "core", "head", "end", "side-end", "notable", "extra") or (n["image"] and n["image"]["own"]):
        right += 8 + min(13, len(n["name"])) * 6.5      # room for the start of the name; the page hides labels that collide
    return r, right


def level_y(level: float, gens: int) -> float:
    """Height of a generation above the root.  The generations up to the line heads get taller steps, the lowest
    tallest, so the bundle rises like a trunk before it forks; beyond the heads every generation is ``GY``."""
    y, k = 0.0, 1
    while k <= level:
        y += GY * (1 + max(0, gens - k + 1) * 0.55) if k <= gens else GY
        k += 1
    return y + (level - int(level)) * GY


def _layout(nodes: dict[str, dict], root: str, gens: int = 4) -> None:
    """Tidy-tree placement: sets ``x`` and ``y`` on every node."""
    off: dict[str, float] = {}

    def walk(a: str):
        n = nodes[a]
        lvl = n["level"]
        hl, hr = _half_width(n)
        if not n["up"]:
            return {lvl: -hl}, {lvl: hr}
        acc_l: dict[float, float] = {}
        acc_r: dict[float, float] = {}
        offs = []
        for i, k in enumerate(n["up"]):
            lk, rk = walk(k)
            if i == 0:
                o = 0.0
            else:
                common = [acc_r[l] - lk[l] + SEP for l in lk if l in acc_r]
                o = max(common) if common else offs[-1] + SEP
                o = max(o, offs[-1] + SEP)
            offs.append(o)
            for l, v in lk.items():
                acc_l[l] = min(acc_l.get(l, v + o), v + o)
            for l, v in rk.items():
                acc_r[l] = max(acc_r.get(l, v + o), v + o)
        if n["main"] in n["up"]:
            x = offs[n["up"].index(n["main"])]
        elif len(offs) == 1:
            x = offs[0]
        else:
            x = (offs[0] + offs[-1]) / 2
        for k, o in zip(n["up"], offs):
            off[k] = o - x
        acc_l = {l: v - x for l, v in acc_l.items()}
        acc_r = {l: v - x for l, v in acc_r.items()}
        acc_l[lvl] = min(acc_l.get(lvl, -hl), -hl)
        acc_r[lvl] = max(acc_r.get(lvl, hr), hr)
        return acc_l, acc_r

    walk(root)
    stack = [(root, 0.0)]
    while stack:
        a, x = stack.pop()
        n = nodes[a]
        n["x"], n["y"] = round(x, 1), round(level_y(n["level"], gens), 1)
        stack.extend((k, x + off[k]) for k in n["up"])


def _living(p) -> bool:
    if p.living in (True, False):
        return p.living
    v = p.data.get("vitals") or {}
    if (v.get("death") or {}).get("date") or (v.get("burial") or {}).get("date"):
        return False
    m = re.search(r"\b(1[89]\d\d|20\d\d)\b", str((v.get("birth") or {}).get("date") or ""))
    return bool(m) and int(m.group(1)) >= 1926


def card_people(g: Graph, roots: list[str], use: dict[str, str] | None = None, gens: int = 4) -> dict:
    """People for the card tree (the Tree tab): each of ``roots`` and their ancestors ``gens`` generations up.
    Each person names their father and mother (``f``, ``m``) even at the top generation, whose parents are not
    included, so the page knows a branch goes on and can ask for the next chunk.  A ``research.descends_from``
    anchor stands in for an unrecorded father and is marked ``gap``."""
    images = Images(g)
    out: dict[str, dict] = {}
    frontier = [r for r in roots if r in g.nodes]
    for depth in range(gens + 1):
        nxt = []
        for a in frontier:
            if a in out:
                continue
            p = g.nodes[a]
            f, m = views.parents_using(g, a, use)
            gap = ""
            if not f:
                anc = views._anchor(g, a)
                if anc:
                    f, gap = anc[0], str(anc[1].get("gap") or "research gap")
            f = f if f and f in g.nodes else None
            m = m if m and m in g.nodes else None
            img = images.image(a)
            info = views.node_info(g, a)
            living = _living(p)
            by = (info["years"].split("–")[0] or "").strip("?") if info["years"] else ""
            out[a] = {**info, "f": f, "m": m, "gap": gap, "living": living,
                      "life": (f"{by} – Living" if by else "Living") if living else (info["years"] or ""),
                      "photo": img["src"] if img and img["kind"] == "portrait" else "",
                      "arms": img["src"] if img and img["kind"] == "arms" else "",
                      "arms_from": (img or {}).get("from", "") if img and img["kind"] == "arms" else ""}
            if depth < gens:
                nxt += [x for x in (f, m) if x]
        frontier = nxt
    return {"people": out}
