"""Safe branch renames.  AI agents must use this instead of moving files.

Renaming ``old`` to ``new`` moves ``old`` and every address underneath it
(``old`` as a token prefix), rewrites alias files that point into the branch,
and logs the change.  Collisions abort the whole operation.
"""
from __future__ import annotations

from pathlib import Path

import yaml

from .paths import Address
from .profiles import Store


def plan_rename(store: Store, old: str, new: str) -> list[tuple[Path, Path]]:
    o, n = Address.parse(old), Address.parse(new)
    moves: list[tuple[Path, Path]] = []
    for p in store.files():
        alias = p.name.endswith(".alias.yaml")
        stem = p.name[: -len(".alias.yaml")] if alias else p.stem
        try:
            a = Address.parse(stem)
        except Exception:
            continue
        if a.startswith(o):
            b = a.rebase(o, n)
            dest = store.dir / (f"{b}.alias.yaml" if alias else f"{b}.yaml")
            moves.append((p, dest))
    srcs = {m[0] for m in moves}
    for _, dest in moves:
        if dest.exists() and dest not in srcs:
            raise FileExistsError(f"{dest.name} already exists; rename would overwrite it")
    return moves


def rename(store: Store, old: str, new: str, *, dry_run: bool = False) -> list[tuple[str, str]]:
    moves = plan_rename(store, old, new)
    pairs = [(m[0].name, m[1].name) for m in moves]
    if dry_run or not moves:
        return pairs
    tmp = []
    for src, dest in moves:
        t = src.with_name(src.name + ".renaming")
        src.rename(t)
        tmp.append((t, dest))
    for t, dest in tmp:
        t.rename(dest)
    o, n = Address.parse(old), Address.parse(new)
    for p in store.dir.glob("*.alias.yaml"):
        d = yaml.safe_load(p.read_text()) or {}
        tgt = d.get("same_as")
        if tgt:
            ta = Address.parse(str(tgt))
            if ta.startswith(o):
                d["same_as"] = str(ta.rebase(o, n))
                p.write_text(yaml.safe_dump(d, sort_keys=False))
    store.ws.log("rename", old=old, new=new, moved=pairs)
    return pairs
