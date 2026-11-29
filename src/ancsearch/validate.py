"""Integrity checks: grammar, aliases, references, and chronology."""
from __future__ import annotations

from dataclasses import dataclass, field

import yaml

from .importers.genome import DNA_RE
from .paths import Address, AddressError
from .profiles import Store, validate_data
from .sources import Catalog
from .tree import build


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def run(store: Store) -> Report:
    r = Report()
    files = list(store.files())
    # grammar ------------------------------------------------------------
    for p in files:
        stem = p.name[: -len(".alias.yaml")] if p.name.endswith(".alias.yaml") else p.stem
        try:
            a = Address.parse(stem)
        except AddressError as e:
            r.errors.append(f"{p.name}: invalid address ({e})")
            continue
        if str(a) != stem:
            r.warnings.append(f"{p.name}: non-canonical spelling, prefer {a}.yaml")
        c = a.canonical()
        if str(c) != str(a):
            r.warnings.append(f"{p.name}: equivalent shorter address {c}")
        if p.name.endswith(".alias.yaml"):
            d = yaml.safe_load(p.read_text()) or {}
            tgt = d.get("same_as")
            if not tgt:
                r.errors.append(f"{p.name}: alias without same_as")
            elif not store.path_for(store.resolve(tgt)).exists():
                r.errors.append(f"{p.name}: alias target {tgt} does not exist")
            if store.path_for(stem).exists():
                r.errors.append(f"{stem}: both a profile and an alias exist")
    # content ------------------------------------------------------------
    cat = Catalog(store.ws).data
    samples = {p.name for p in store.ws.samples.glob("DNA-*")}
    uids: dict[str, str] = {}
    for prof in store.all():
        a = str(prof.address)
        for e in validate_data(prof.data):
            r.errors.append(f"{a}: {e}")
        uid = prof.data.get("uid")
        if uid in uids:
            r.errors.append(f"{a}: uid {uid} duplicates {uids[uid]} (use an alias instead)")
        elif uid:
            uids[uid] = a
        for c in prof.data.get("sources") or []:
            if c.get("id") and c["id"] not in cat:
                r.errors.append(f"{a}: citation {c['id']} not in sources/catalog.yaml")
        for s in (prof.data.get("genetics") or {}).get("samples") or []:
            if not DNA_RE.match(str(s)) or s not in samples:
                r.errors.append(f"{a}: genetic sample {s} not registered")
    for sid, entry in cat.items():
        f = entry.get("file")
        if f and not (store.ws.root / f).exists():
            r.errors.append(f"catalog {sid}: file {f} missing")
    # chronology ---------------------------------------------------------
    g = build(store)
    for c in g.conflicts:
        r.warnings.append(f"graph: {c}")
    for a, prof in g.nodes.items():
        by = prof.birth_year
        if prof.death_year and by and prof.death_year < by:
            r.errors.append(f"{a}: death ({prof.death_year}) before birth ({by})")
        if by and prof.death_year and prof.death_year - by > 115:
            r.warnings.append(f"{a}: lifespan over 115 years")
        for role, table in (("father", g.father), ("mother", g.mother)):
            par = table.get(a)
            if not par:
                continue
            pp = g.nodes[par]
            if pp.birth_year and by:
                gap = by - pp.birth_year
                if gap < 12:
                    r.errors.append(f"{a}: born {by}, {role} {par} born {pp.birth_year} (gap {gap})")
                elif gap > (60 if role == "mother" else 80):
                    r.warnings.append(f"{a}: {role} {par} {gap} years older")
            if pp.death_year and by:
                limit = pp.death_year + (1 if role == "father" else 0)
                if by > limit:
                    r.warnings.append(f"{a}: born {by} after {role} {par} died {pp.death_year}")
            if pp.sex == ("F" if role == "father" else "M"):
                r.warnings.append(f"{a}: {role} slot {par} has sex {pp.sex}")
    return r
