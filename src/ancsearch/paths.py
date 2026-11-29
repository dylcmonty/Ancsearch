"""Genealogical path addresses.

A profile's filename *is* its position in the family graph.  No relationship
data is stored anywhere else; parents, partners, siblings and children are all
derived from the address grammar defined here (see docs/filename-grammar.md).

    address   := ROOT [ "-" group ( "-" group )* ]
    group     := [ CHILD ] step* [ UNION ]
    step      := "M" | "F" | "M" SIB | "F" SIB | "S" [ IDX ]
    CHILD     := IDX            child n of the current person
    SIB       := IDX            sibling n (only directly after M or F)
    UNION     := "K" IDX        selects the union the *next* child group belongs to

Examples::

    0           root person
    0-M         father            0-F    mother
    0-MM        paternal grandfather
    0-M1        father's sibling (1st allocated)
    0-M1S1      that sibling's partner
    0-M1-1      that sibling's child (default union = with S1)
    0-M1K2-1    that sibling's child with partner S2
    0-MK0-1     root's full sibling (child of 0-M with 0-F)
    0-MK1-1     paternal half-sibling (child of 0-M with 0-MS1)
    1           an independent historical research root
    1-1-2       that root's grandchild
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterator

__all__ = [
    "Token", "Address", "AddressError", "parse", "fmt", "is_valid",
]


class AddressError(ValueError):
    pass


@dataclass(frozen=True)
class Token:
    kind: str           # "P" parent, "SIB" sibling, "SP" partner, "CH" child
    value: str | int    # "M"/"F" for P, index for SIB/SP
    union: int | None = None  # CH only: explicit union index (K); None = default
    index: int = 0      # CH only: child index

    def __str__(self) -> str:  # pragma: no cover - debug helper
        return fmt_tokens(0, (self,))


_ROOT_RE = re.compile(r"^(\d+)(?:-(.*))?$")


def _parse_groups(rest: str) -> tuple[Token, ...]:
    tokens: list[Token] = []
    groups = rest.split("-")
    pending_union: int | None = None
    for gi, g in enumerate(groups):
        if g == "":
            raise AddressError("empty group (double '-' or trailing '-')")
        i = 0
        # optional leading child index
        m = re.match(r"\d+", g)
        if m:
            n = int(m.group())
            if n < 1:
                raise AddressError("child index must be >= 1")
            tokens.append(Token("CH", "", union=pending_union, index=n))
            pending_union = None
            i = m.end()
        elif gi > 0:
            raise AddressError(f"group '{g}' must start with a child index")
        if pending_union is not None:
            raise AddressError("K<n> must be followed by '-<child>'")
        while i < len(g):
            c = g[i]
            if c in "MF":
                tokens.append(Token("P", c))
                i += 1
                m = re.match(r"\d+", g[i:])
                if m:
                    n = int(m.group())
                    if n < 1:
                        raise AddressError("sibling index must be >= 1")
                    tokens.append(Token("SIB", n))
                    i += m.end()
            elif c == "S":
                i += 1
                m = re.match(r"\d+", g[i:])
                n = int(m.group()) if m else 1
                if n < 1:
                    raise AddressError("partner index must be >= 1")
                tokens.append(Token("SP", n))
                i += m.end() if m else 0
            elif c == "K":
                i += 1
                m = re.match(r"\d+", g[i:])
                if not m:
                    raise AddressError("K requires a union index")
                pending_union = int(m.group())
                i += m.end()
                if i != len(g):
                    raise AddressError("K<n> must end its group")
                if gi == len(groups) - 1:
                    raise AddressError("K<n> must be followed by '-<child>'")
            else:
                raise AddressError(f"unexpected character '{c}'")
    return tuple(tokens)


def fmt_tokens(root: int, tokens: tuple[Token, ...]) -> str:
    groups = [""]
    for t in tokens:
        if t.kind == "CH":
            if t.union is not None:
                groups[-1] += f"K{t.union}"
            groups.append(str(t.index))
        elif t.kind == "P":
            groups[-1] += str(t.value)
        elif t.kind == "SIB":
            groups[-1] += str(t.value)
        elif t.kind == "SP":
            groups[-1] += f"S{t.value}"
    parts = groups if groups[0] else groups[1:]
    return f"{root}-" + "-".join(parts) if parts else str(root)


@dataclass(frozen=True)
class Address:
    root: int
    tokens: tuple[Token, ...] = ()

    # ---- construction -------------------------------------------------
    @classmethod
    def parse(cls, s: str) -> "Address":
        s = s.strip()
        if s.endswith(".yaml"):
            s = s[:-5]
        m = _ROOT_RE.match(s)
        if not m:
            raise AddressError(f"'{s}' does not start with a numeric root")
        root = int(m.group(1))
        rest = m.group(2)
        tokens = _parse_groups(rest) if rest is not None else ()
        return cls(root, tokens)

    def __str__(self) -> str:
        return fmt_tokens(self.root, self.tokens)

    def __repr__(self) -> str:
        return f"Address('{self}')"

    def _with(self, *extra: Token) -> "Address":
        return Address(self.root, self.tokens + extra)

    # ---- navigation ---------------------------------------------------
    @property
    def last(self) -> Token | None:
        return self.tokens[-1] if self.tokens else None

    @property
    def prefix(self) -> "Address":
        if not self.tokens:
            raise AddressError("root has no prefix")
        return Address(self.root, self.tokens[:-1])

    @property
    def is_root(self) -> bool:
        return not self.tokens

    @property
    def ends_in_parent(self) -> bool:
        return bool(self.tokens) and self.tokens[-1].kind == "P"

    @property
    def is_direct_ancestor(self) -> bool:
        """True for root+M/F chains only (0-M, 0-MF, 0-FFM ...)."""
        return bool(self.tokens) and all(t.kind == "P" for t in self.tokens)

    def father_slot(self) -> "Address":
        return self._with(Token("P", "M"))

    def mother_slot(self) -> "Address":
        return self._with(Token("P", "F"))

    def partner(self, k: int) -> "Address":
        """Partner in union k. k=0 is the implicit co-parent of an ancestor."""
        if k == 0:
            if not self.ends_in_parent:
                raise AddressError(f"{self}: K0 only exists for addresses ending in M/F")
            other = "F" if self.last.value == "M" else "M"  # type: ignore[union-attr]
            return Address(self.root, self.tokens[:-1] + (Token("P", other),))
        return self._with(Token("SP", k))

    def default_union(self) -> int:
        return 0 if self.ends_in_parent else 1

    def child(self, n: int, union: int | None = None) -> "Address":
        """Child n. Uses the short sibling form for K0 children of ancestors."""
        u = self.default_union() if union is None else union
        if u == 0 and self.ends_in_parent:
            base = self.prefix
            if base.ends_in_parent:
                # 0-MM + K0 child n  ==  0-M + sibling n  ->  "0-M<n>"
                return base._with(Token("SIB", n))
            return self._with(Token("CH", "", union=0, index=n))
        if u == self.default_union():
            return self._with(Token("CH", "", union=None, index=n))
        return self._with(Token("CH", "", union=u, index=n))

    def sibling(self, n: int) -> "Address":
        """Full sibling n (shares both parents)."""
        if self.ends_in_parent:
            return self._with(Token("SIB", n))
        return self.father_slot().child(n, union=0)

    def parents(self) -> tuple["Address", "Address"] | None:
        """Return (parent_a, parent_b).

        For ancestor/partner/root addresses this is (father, mother) slots.
        For child addresses it is (prefix, partner-in-union); which of those is
        the father depends on sex, so callers resolve roles with profile data.
        Returns (father, mother) ordering whenever it can be determined from
        the address alone (see ``parent_roles_known``).
        """
        if not self.tokens or self.last.kind in ("P", "SP"):  # type: ignore[union-attr]
            return self.father_slot(), self.mother_slot()
        t = self.last
        if t.kind == "SIB":
            return self.prefix.parents()
        # CH
        pre = self.prefix
        u = pre.default_union() if t.union is None else t.union
        other = pre.partner(u)
        if pre.ends_in_parent:
            return (pre, other) if pre.last.value == "M" else (other, pre)  # type: ignore[union-attr]
        return pre, other

    def parent_roles_known(self) -> bool:
        if not self.tokens or self.last.kind in ("P", "SP", "SIB"):  # type: ignore[union-attr]
            return True
        return self.prefix.ends_in_parent

    def generation(self) -> int:
        """Generations above the root (+1 per parent step, -1 per child)."""
        g = 0
        for t in self.tokens:
            if t.kind == "P":
                g += 1
            elif t.kind == "CH":
                g -= 1
        return g

    def canonical(self) -> "Address":
        """Reduce trivially equivalent forms.

        * X<n>M  -> XM   (a full sibling's father is one's own father)
        * XP K0-n where XP's prefix ends in M/F -> short sibling form
        * S (bare) is always printed as S1
        """
        toks: list[Token] = []
        for t in self.tokens:
            if t.kind == "P" and toks and toks[-1].kind == "SIB":
                toks.pop()
            if (t.kind == "CH" and t.union == 0 and len(toks) >= 2
                    and toks[-1].kind == "P" and toks[-2].kind == "P"):
                toks.pop()
                t = Token("SIB", t.index)
            toks.append(t)
        return Address(self.root, tuple(toks))

    def startswith(self, other: "Address") -> bool:
        return self.root == other.root and self.tokens[: len(other.tokens)] == other.tokens

    def rebase(self, old: "Address", new: "Address") -> "Address":
        if not self.startswith(old):
            raise AddressError(f"{self} is not under {old}")
        return Address(new.root, new.tokens + self.tokens[len(old.tokens):])

    def lineage(self, letter: str) -> Iterator["Address"]:
        """Yield the uninterrupted M-chain (Y) or F-chain (mt) slots upward."""
        a = self
        while True:
            a = a.father_slot() if letter == "M" else a.mother_slot()
            yield a

    def describe(self) -> str:
        if self.is_root:
            return "research root"
        if self.is_direct_ancestor:
            n = len(self.tokens)
            first = self.tokens[0].value
            side = "paternal" if first == "M" else "maternal"
            role = "father" if self.tokens[-1].value == "M" else "mother"
            if n == 1:
                return role
            if n == 2:
                return f"{side} grand{role}"
            greats = "great-" * (n - 2) if n <= 4 else f"{n - 2}x great-"
            return f"{side} {greats}grand{role}"
        t = self.last
        assert t is not None
        if t.kind == "P":
            return f"{'father' if t.value == 'M' else 'mother'} of {self.prefix}"
        if t.kind == "SP":
            return f"partner of {self.prefix}"
        if t.kind == "SIB":
            return f"sibling of {self.prefix}"
        return f"child of {self.prefix}"


def parse(s: str) -> Address:
    return Address.parse(s)


def fmt(a: Address) -> str:
    return str(a)


def is_valid(s: str) -> bool:
    try:
        Address.parse(s)
        return True
    except AddressError:
        return False
