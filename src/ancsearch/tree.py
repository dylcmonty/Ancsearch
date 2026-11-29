"""Derive the family graph from profile filenames (plus alias files).

Nothing here is persisted: the graph is rebuilt from ``profiles/`` each time.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field

from .paths import Address
from .profiles import Profile, Store


@dataclass
class Graph:
    nodes: dict[str, Profile] = field(default_factory=dict)
    father: dict[str, str] = field(default_factory=dict)
    mother: dict[str, str] = field(default_factory=dict)
    parents: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    children: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    partners: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    aliases: dict[str, str] = field(default_factory=dict)
    conflicts: list[str] = field(default_factory=list)

    def neighbors(self, a: str):
        for b in self.parents.get(a, ()):
            yield b, "parent"
        for b in self.children.get(a, ()):
            yield b, "child"
        for b in self.partners.get(a, ()):
            yield b, "partner"

    def siblings(self, a: str) -> set[str]:
        out: set[str] = set()
        for p in self.parents.get(a, ()):
            out |= self.children.get(p, set())
        out.discard(a)
        return out

    def path_between(self, a: str, b: str) -> list[tuple[str, str]] | None:
        """Shortest relationship path as [(address, step-into-it), ...]."""
        a, b = self.aliases.get(a, a), self.aliases.get(b, b)
        if a not in self.nodes or b not in self.nodes:
            return None
        prev: dict[str, tuple[str, str] | None] = {a: None}
        q = deque([a])
        while q:
            x = q.popleft()
            if x == b:
                break
            for y, rel in self.neighbors(x):
                if y not in prev:
                    prev[y] = (x, rel)
                    q.append(y)
        if b not in prev:
            return None
        out = []
        cur = b
        while prev[cur] is not None:
            x, rel = prev[cur]  # type: ignore[misc]
            out.append((cur, rel))
            cur = x
        out.append((a, "start"))
        return list(reversed(out))

    def line(self, start: str, letter: str) -> list[str]:
        """Existing profiles on the uninterrupted paternal (M) / maternal (F) line."""
        out = []
        cur = self.aliases.get(start, start)
        table = self.father if letter == "M" else self.mother
        seen = set()
        while cur in table and cur not in seen:
            seen.add(cur)
            cur = table[cur]
            out.append(cur)
        return out


def build(store: Store) -> Graph:
    g = Graph()
    g.aliases = {k: store.resolve(k) for k in store.aliases()}
    for p in store.all():
        g.nodes[str(p.address)] = p

    def res(a: Address | str) -> str:
        s = str(a)
        s = g.aliases.get(s, s)
        if s not in g.nodes:
            c = str(Address.parse(s).canonical())
            s = g.aliases.get(c, c)
        return s

    entries = [(a, p.address) for a, p in g.nodes.items()]
    # an alias position also implies parents for the person it points at
    entries += [(t, Address.parse(al)) for al, t in g.aliases.items() if t in g.nodes]
    for a_str, a in entries:
        prof = g.nodes[a_str]
        if a.last is not None and a.last.kind == "SP":
            other = res(a.prefix)
            if other in g.nodes:
                g.partners[a_str].add(other)
                g.partners[other].add(a_str)
        pair = a.parents()
        if not pair:
            continue
        pa, pb = res(pair[0]), res(pair[1])
        present = [x for x in (pa, pb) if x in g.nodes and x != a_str]
        for x in present:
            g.parents[a_str].add(x)
            g.children[x].add(a_str)
        if len(present) == 2:
            g.partners[pa].add(pb)
            g.partners[pb].add(pa)
        # roles
        roles: list[tuple[str, str]] = []
        if a.parent_roles_known():
            roles = [(pa, "father"), (pb, "mother")]
        else:
            roles = [(x, {"M": "father", "F": "mother"}.get(g.nodes[x].sex, "")) for x in present]
        for x, role in roles:
            if x not in g.nodes or not role:
                continue
            table = g.father if role == "father" else g.mother
            if a_str in table and table[a_str] != x:
                g.conflicts.append(f"{a_str}: two {role}s ({table[a_str]} via filename, {x} via {a})")
                continue
            table[a_str] = x
    return g


def generation_layout(g: Graph) -> dict[str, tuple[float, float]]:
    """Simple deterministic positions: y by generation, x by address order."""
    rows: dict[int, list[str]] = defaultdict(list)
    for a, p in g.nodes.items():
        rows[p.address.root * 1000 + p.address.generation()].append(a)
    pos = {}
    for key, addrs in rows.items():
        root, gen = divmod(key, 1000)
        if gen > 500:  # negative generations wrap with divmod
            root, gen = root + 1, gen - 1000
        addrs.sort(key=_sort_key)
        for i, a in enumerate(addrs):
            pos[a] = (i * 190.0 - len(addrs) * 95.0 + root * 4000.0, -gen * 140.0)
    return pos


def _sort_key(a: str):
    # paternal side left, maternal right
    return a.replace("M", "0").replace("F", "1")
