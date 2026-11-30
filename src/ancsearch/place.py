"""Assign path addresses to an imported person graph and merge into a workspace.

Every importer (GEDCOM, 23andMe tree, ...) converts its input into a list of
:class:`Person` records with parent/partner links, then calls :func:`place`.

``place`` walks outward from a start person whose address is known (normally
the root ``0``), deriving every other address from the grammar in paths.py.
Before creating a new profile it tries to *match* an existing one (same
person already imported from another source) and merges into it instead.
"""
from __future__ import annotations

import datetime as _dt
import re
import unicodedata
from collections import deque
from dataclasses import dataclass, field

from .paths import Address
from .profiles import Profile, Store, blank, year_of
from .sources import add_citation


@dataclass
class Person:
    id: str
    given: str = ""
    surname: str = ""
    suffix: str = ""
    sex: str = "U"
    alt_names: list[dict] = field(default_factory=list)
    vitals: dict = field(default_factory=dict)      # birth/death/... -> {date, place, sources}
    events: list[dict] = field(default_factory=list)
    citations: list[dict] = field(default_factory=list)
    living: object = "unknown"
    notes: list[str] = field(default_factory=list)
    father: str | None = None
    mother: str | None = None
    parents_unknown_role: list[str] = field(default_factory=list)
    partners: list[str] = field(default_factory=list)   # ordered
    extra: dict = field(default_factory=dict)

    @property
    def birth_year(self) -> int | None:
        return year_of((self.vitals.get("birth") or {}).get("date"))

    @property
    def display(self) -> str:
        return f"{self.given} {self.surname}".strip() or f"<{self.id}>"

    def parent_ids(self) -> list[str]:
        out = [x for x in (self.father, self.mother) if x]
        return out + [x for x in self.parents_unknown_role if x not in out]


@dataclass
class PlaceResult:
    assigned: dict[str, str] = field(default_factory=dict)   # person id -> address
    created: list[str] = field(default_factory=list)
    merged: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    roots: list[str] = field(default_factory=list)


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z ]", "", s.lower()).strip()


def _first(s: str) -> str:
    n = _norm(s).split()
    return n[0] if n else ""


def given_eq(a: str, b: str) -> bool:
    """Equal first given names, allowing spelling/transcription variants
    (Marta ~ Martha and Kathy ~ Kathleen match; Wm ~ William is NOT handled)."""
    if not a or not b:
        return False
    if a == b:
        return True
    if min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a)):
        return True
    return min(len(a), len(b)) >= 4 and a[:3] == b[:3]


def names_of_profile(p: Profile) -> list[tuple[str, str]]:
    ident = p.data.get("identity") or {}
    out = []
    for n in [ident.get("name") or {}] + list(ident.get("alt_names") or []):
        if isinstance(n, dict):
            out.append((_first(n.get("given", "")), _norm(n.get("surname", ""))))
    return out


def names_of_person(x: Person) -> list[tuple[str, str]]:
    out = [(_first(x.given), _norm(x.surname))]
    for n in x.alt_names:
        out.append((_first(n.get("given", "")), _norm(n.get("surname", ""))))
    return out


def is_match(p: Profile, x: Person, *, strict: bool = True) -> bool:
    """Same person?  Requires a given+surname match and compatible birth year/sex."""
    if x.sex in "MF" and p.sex in "MF" and x.sex != p.sex:
        return False
    pn, xn = names_of_profile(p), names_of_person(x)
    if not strict and not any(b[0] or b[1] for b in xn):
        return True        # an unnamed placeholder adds nothing that could conflict
    name_ok = any(given_eq(a[0], b[0]) and a[1] and a[1] == b[1] for a in pn for b in xn)
    if not name_ok:
        if strict:
            return False
        # positional (same slot) checks: given name alone is enough (surnames
        # change at marriage); with no given name on either side, use surname
        # surnames may legitimately differ for women (marriage) or when one is missing
        surname_free = "F" in (p.sex, x.sex) or not any(a[1] for a in pn) or not any(b[1] for b in xn)
        given_ok = surname_free and any(given_eq(a[0], b[0]) for a in pn for b in xn)
        no_given = not any(a[0] for a in pn) or not any(b[0] for b in xn)
        surname_ok = any(a[1] and a[1] == b[1] for a in pn for b in xn)
        if not (given_ok or (no_given and surname_ok)):
            return False
    by, xy = p.birth_year, x.birth_year
    if by and xy:
        return abs(by - xy) <= 2
    # without two birth years a name match is only trusted positionally
    return not strict


def to_profile_data(x: Person, provenance: dict) -> dict:
    d = blank(x.given, x.surname, x.sex)
    if x.suffix:
        d["identity"]["name"]["suffix"] = x.suffix
    d["identity"]["alt_names"] = list(x.alt_names)
    d["identity"]["living"] = x.living
    d["vitals"] = {k: v for k, v in x.vitals.items() if v}
    d["events"] = list(x.events)
    for c in x.citations:
        add_citation(d, c)
    if x.notes:
        d["research"]["questions"] = []
        d["biography"] = "\n\n".join(x.notes)
    d["research"]["status"] = "provisional"
    d["metadata"]["imported_from"] = [provenance]
    return d


def merge_into(data: dict, x: Person, provenance: dict) -> list[str]:
    """Fill gaps in an existing profile from ``x``; return conflict notes."""
    conflicts: list[str] = []
    ident = data.setdefault("identity", {})
    name = ident.setdefault("name", {})
    if not name.get("given") and x.given:
        name["given"] = x.given
    if not name.get("surname") and x.surname:
        name["surname"] = x.surname
    if ident.get("sex", "U") == "U" and x.sex in "MF":
        ident["sex"] = x.sex
    known = {(_first(n.get("given", "")), _norm(n.get("surname", "")))
             for n in [name] + list(ident.get("alt_names") or []) if isinstance(n, dict)}
    for n in [{"given": x.given, "surname": x.surname}] + x.alt_names:
        key = (_first(n.get("given", "")), _norm(n.get("surname", "")))
        full_known = {(_norm(m.get("given", "")), _norm(m.get("surname", "")))
                      for m in [name] + list(ident.get("alt_names") or []) if isinstance(m, dict)}
        if (key[0] or key[1]) and (_norm(n.get("given", "")), key[1]) not in full_known:
            if key not in known or _norm(n.get("given", "")) != _norm(name.get("given", "")):
                ident.setdefault("alt_names", []).append(
                    {k: v for k, v in n.items() if v} | {"source": provenance.get("importer")})
                known.add(key)
    vit = data.setdefault("vitals", {})
    for k, v in x.vitals.items():
        if not v:
            continue
        cur = vit.get(k)
        if not cur:
            vit[k] = v
            continue
        cy, ny = year_of(cur.get("date")), year_of(v.get("date"))
        if cy and ny and cy != ny:
            conflicts.append(f"{k} year {cy} vs {ny} ({provenance.get('importer')})")
            cur.setdefault("alternatives", []).append(v | {"from": provenance.get("importer")})
        else:
            for f in ("date", "place", "note"):
                if not cur.get(f) and v.get(f):
                    cur[f] = v[f]
            for alt in v.get("alternatives") or []:
                if alt not in cur.setdefault("alternatives", []):
                    cur["alternatives"].append(alt)
            for s in v.get("sources", []):
                if s not in cur.setdefault("sources", []):
                    cur["sources"].append(s)
    evs = data.setdefault("events", [])
    seen = {(e.get("type"), str(e.get("date")), e.get("place"), e.get("value")) for e in evs}
    for e in x.events:
        key = (e.get("type"), str(e.get("date")), e.get("place"), e.get("value"))
        if key not in seen:
            evs.append(e)
            seen.add(key)
        elif e.get("note"):                      # the same event again, now with detail: keep the detail
            for old in evs:
                if (old.get("type"), str(old.get("date")), old.get("place"), old.get("value")) == key and not old.get("note"):
                    old["note"] = e["note"]
    for c in x.citations:
        add_citation(data, c)
    if ident.get("living", "unknown") == "unknown" and x.living != "unknown":
        ident["living"] = x.living
    md = data.setdefault("metadata", {})
    md.setdefault("imported_from", []).append(provenance)
    if conflicts:
        data.setdefault("research", {}).setdefault("conflicts", []).extend(conflicts)
    return conflicts


def place(people: dict[str, Person], start_id: str, start_addr: str, store: Store,
          provenance: dict, *, dry_run: bool = False, merge_only: bool = False,
          new_roots: bool = True) -> PlaceResult:
    """Place ``people`` relative to ``start_id`` at ``start_addr``.

    new_roots: put people not connected to the start person into new roots
    (1, 2, ...).  Turn off when re-importing an older export of the same tree:
    connected newcomers are still added, disconnected leftovers are reported.

    merge_only: only enrich profiles that already exist; people who cannot be
    matched are reported (not created) and the walk does not continue past them.
    """
    res = PlaceResult()
    existing = {str(a): None for a in store.addresses()}
    used: set[str] = set(existing) | set(store.aliases())
    claimed: set[str] = set()          # existing profiles already matched this run
    cache: dict[str, Profile] = {}

    # complete reciprocal links ------------------------------------------
    children: dict[str, list[str]] = {pid: [] for pid in people}
    for pid, x in people.items():
        for par in x.parent_ids():
            if par in people:
                children[par].append(pid)
        pids = [p for p in x.parent_ids() if p in people]
        if len(pids) == 2:
            a, b = pids
            if b not in people[a].partners:
                people[a].partners.append(b)
            if a not in people[b].partners:
                people[b].partners.append(a)
    for pid, x in people.items():
        for q in list(x.partners):
            if q in people and pid not in people[q].partners:
                people[q].partners.append(pid)

    def load(addr: str) -> Profile | None:
        if addr not in existing:
            return None
        if addr not in cache:
            cache[addr] = store.load(addr)
        return cache[addr]

    def find_existing(x: Person, preferred: str | None, candidates: list[str]) -> str | None:
        for cand in ([preferred] if preferred else []) + candidates:
            if cand in existing and cand not in claimed:
                p = load(cand)
                if p and is_match(p, x, strict=False):
                    return cand
        for addr in existing:
            if addr in claimed:
                continue
            p = load(addr)
            if p and is_match(p, x, strict=True):
                return addr
        return None

    def assign(pid: str, addr: str, candidates: list[str] | None = None) -> str:
        x = people[pid]
        candidates = candidates or []
        hit = find_existing(x, addr, candidates)
        if hit:
            claimed.add(hit)
            res.assigned[pid] = hit
            res.merged.append(hit)
            if not dry_run:
                p = load(hit)
                assert p is not None
                notes = merge_into(p.data, x, provenance | {"ref": pid})
                res.conflicts += [f"{hit}: {n}" for n in notes]
                store.save(hit, p.data)
            if hit != addr and hit not in candidates:
                res.conflicts.append(
                    f"{x.display}: matched existing {hit} but import path suggests {addr}")
            return hit
        if merge_only:
            res.conflicts.append(f"{x.display}: not found in workspace (import suggests {addr})")
            return ""
        if addr in used:
            res.conflicts.append(f"{x.display}: slot {addr} occupied by someone else")
            return ""
        used.add(addr)
        res.assigned[pid] = addr
        res.created.append(addr)
        if not dry_run:
            store.save(addr, to_profile_data(x, provenance | {"ref": pid}), backup=False)
        return addr

    def next_free(make) -> str:
        n = 1
        while str(make(n)) in used:
            n += 1
        return str(make(n))

    def existing_under(make, start: int = 1) -> list[str]:
        """Existing addresses make(start), make(start+1)... (stops at a gap of 5)."""
        out, gap, n = [], 0, start
        while gap < 5 and n < 200:
            a = str(make(n))
            if a in existing:
                out.append(a)
                gap = 0
            else:
                gap += 1
            n += 1
        return out

    def walk(start: str, addr: str) -> None:
        got = assign(start, addr)
        if not got:
            return
        q = deque([start])
        while q:
            pid = q.popleft()
            x = people[pid]
            A = Address.parse(res.assigned[pid])
            # 1. parents --------------------------------------------------
            pair = A.parents()
            if pair:
                fa, mo = str(pair[0]), str(pair[1])
                todo: list[tuple[str, str]] = []
                if A.parent_roles_known():
                    if x.father in people and x.father not in res.assigned:
                        todo.append((x.father, fa))
                    if x.mother in people and x.mother not in res.assigned:
                        todo.append((x.mother, mo))
                    for u in x.parents_unknown_role:
                        if u in people and u not in res.assigned:
                            slot = fa if people[u].sex == "M" else mo
                            todo.append((u, slot))
                else:
                    known_pre = str(A.prefix)
                    for par in x.parent_ids():
                        if par in people and par not in res.assigned:
                            # the prefix person is already assigned (we came from them)
                            todo.append((par, mo if fa == known_pre else fa))
                for par, slot in todo:
                    if assign(par, slot):
                        q.append(par)
            # 2. partners -------------------------------------------------
            for q_id in x.partners:
                if q_id not in people or q_id in res.assigned:
                    continue
                # (an ancestor's co-parent is reached through their shared child
                # first, so any partner still unassigned here is an extra union)
                slot = next_free(lambda k: A.partner(k))
                cands = existing_under(lambda k: A.partner(k))
                if A.ends_in_parent:
                    cands.insert(0, str(A.partner(0)))
                if assign(q_id, slot, cands):
                    q.append(q_id)
            # 3. children -------------------------------------------------
            kids = sorted((c for c in children.get(pid, []) if c not in res.assigned),
                          key=lambda c: (people[c].birth_year or 9999, c))
            for c in kids:
                other = next((p for p in people[c].parent_ids() if p != pid), None)
                union = None
                base = A
                if (other and other in res.assigned and A.last is not None and A.last.kind == "SP"
                        and res.assigned[other] == str(A.prefix)):
                    # reached from the partner's side: the child belongs to the
                    # prefix person's union K<k> with this partner
                    base, union = A.prefix, int(A.last.value)
                elif other and other in res.assigned:
                    oa = res.assigned[other]
                    if A.ends_in_parent and oa == str(A.partner(0)):
                        union = 0
                    else:
                        for k in range(1, 50):
                            if oa == str(A.partner(k)):
                                union = k
                                break
                if union is None:
                    if other is None:
                        union = A.default_union()
                    else:
                        # partner placed elsewhere (e.g. matched existing); give
                        # the union a fresh index without a partner file
                        union = 1
                        while str(A.partner(union)) in used and union < 50:
                            union += 1
                slot = next_free(lambda n: base.child(n, union))
                cands = existing_under(lambda n: base.child(n, union))
                if assign(c, slot, cands):
                    q.append(c)

    walk(start_id, start_addr)
    res.roots.append(start_addr)
    # disconnected components become additional roots --------------------
    remaining = [] if (merge_only or not new_roots) else [pid for pid in people if pid not in res.assigned]
    if not new_roots and not merge_only:
        left = [people[p].display for p in people if p not in res.assigned]
        res.conflicts += [f"{n}: not connected to the start person; skipped (new_roots off)" for n in left]
    while remaining:
        pid = min(remaining, key=lambda p: (people[p].birth_year or 9999, p))
        roots_used = {int(str(a).split("-")[0]) for a in used} | {0}
        r = max(roots_used) + 1
        walk(pid, str(r))
        if pid in res.assigned:
            res.roots.append(res.assigned[pid].split("-")[0])
        remaining = [p for p in people if p not in res.assigned]
        if pid in remaining:  # could not place at all
            remaining.remove(pid)
            res.conflicts.append(f"{people[pid].display}: could not be placed")
    # second parent families in the import: keep them on the child as alternatives --------------
    for pid, x in people.items():
        child = res.assigned.get(pid)
        for alt in x.extra.get("alternate_parents") or []:
            other = res.assigned.get(alt["ref"])
            name = people[alt["ref"]].display if alt["ref"] in people else alt["ref"]
            res.conflicts.append(f"{child or x.display}: the import also names {name} as {alt['role']}"
                                 + (f" ({alt['kind']})" if alt.get("kind") else "")
                                 + (f", placed at {other}" if other else ", not placed"))
            if dry_run or not child or not other:
                continue
            if not store.exists(child):
                continue
            p = store.load(child)                      # fresh: the walk above may have written it
            r = p.data.setdefault("research", {})
            entry = {"role": alt["role"], "address": other, "status": "hypothesis",
                     "basis": f"second {alt['role']} recorded in {provenance.get('file') or provenance.get('importer')}"
                              + (f" as {alt['kind']}" if alt.get("kind") else "; the import does not say which is biological")}
            if not any(e.get("address") == other and e.get("role") == alt["role"] for e in r.setdefault("alternate_parents", [])):
                r["alternate_parents"].append(entry)
                store.save(child, p.data, backup=False)
    if not dry_run and res.conflicts:
        import yaml
        d = store.ws.research / "conflicts"
        d.mkdir(parents=True, exist_ok=True)
        stamp = _dt.datetime.now().strftime("%Y%m%dT%H%M%S")
        name = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(provenance.get("file") or provenance.get("importer")))
        (d / f"{stamp}-{name}.yaml").write_text(yaml.safe_dump(
            {"provenance": provenance, "conflicts": res.conflicts}, sort_keys=False, allow_unicode=True))
    if not dry_run:
        store.ws.log("place", provenance=provenance, created=len(res.created),
                     merged=len(set(res.merged)), conflicts=res.conflicts[:200],
                     at=_dt.datetime.now().isoformat(timespec="seconds"))
    return res
