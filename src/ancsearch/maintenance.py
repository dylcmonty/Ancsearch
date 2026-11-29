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


def _merge_data(dst: dict, src: dict, src_addr: str) -> list[str]:
    """Fold profile ``src`` into ``dst``; conflicting facts become alternatives."""
    from .profiles import year_of
    notes: list[str] = []
    di, si = dst.setdefault("identity", {}), src.get("identity") or {}
    dn, sn = di.setdefault("name", {}), si.get("name") or {}
    for k, v in sn.items():
        if v and not dn.get(k):
            dn[k] = v
    alts = di.setdefault("alt_names", [])
    cand = [sn] + list(si.get("alt_names") or [])
    for n in cand:
        if not isinstance(n, dict):
            continue
        key = (str(n.get("given", "")).lower(), str(n.get("surname", "")).lower())
        have = {(str(m.get("given", "")).lower(), str(m.get("surname", "")).lower()) for m in [dn] + alts}
        if (key[0] or key[1]) and key not in have:
            alts.append({k: v for k, v in n.items() if v} | {"source": f"merged:{src_addr}"})
    if di.get("sex", "U") == "U" and si.get("sex") in ("M", "F"):
        di["sex"] = si["sex"]
    elif si.get("sex") in ("M", "F") and di.get("sex") in ("M", "F") and si["sex"] != di["sex"]:
        notes.append(f"sex {di['sex']} vs {si['sex']} (merged {src_addr})")
    if di.get("living", "unknown") == "unknown":
        di["living"] = si.get("living", "unknown")
    dv = dst.setdefault("vitals", {})
    for k, v in (src.get("vitals") or {}).items():
        if not v:
            continue
        if not dv.get(k):
            dv[k] = v
            continue
        a, b = year_of(dv[k].get("date")), year_of(v.get("date"))
        if a and b and a != b:
            dv[k].setdefault("alternatives", []).append(v | {"from": f"merged:{src_addr}"})
            notes.append(f"{k} year {a} vs {b} (merged {src_addr})")
        else:
            for f in ("date", "place"):
                if v.get(f) and not dv[k].get(f):
                    dv[k][f] = v[f]
            for s in v.get("sources") or []:
                if s not in dv[k].setdefault("sources", []):
                    dv[k]["sources"].append(s)
    ev = dst.setdefault("events", [])
    seen = {(e.get("type"), str(e.get("date")), e.get("place"), e.get("value")) for e in ev}
    for e in src.get("events") or []:
        k = (e.get("type"), str(e.get("date")), e.get("place"), e.get("value"))
        if k not in seen:
            ev.append(e)
            seen.add(k)
    srcs = dst.setdefault("sources", [])
    keys = {(c.get("id"), c.get("page"), c.get("entry")) for c in srcs}
    for c in src.get("sources") or []:
        if (c.get("id"), c.get("page"), c.get("entry")) not in keys:
            srcs.append(c)
    dg, sg = dst.setdefault("genetics", {}), src.get("genetics") or {}
    for s in sg.get("samples") or []:
        dg.setdefault("samples", [])
        if s not in dg["samples"]:
            dg["samples"].append(s)
    for k, v in (sg.get("haplogroups") or {}).items():
        dg.setdefault("haplogroups", {}).setdefault(k, v)
    if src.get("biography"):
        b = dst.get("biography") or ""
        if src["biography"] not in b:
            dst["biography"] = (b + "\n\n" + src["biography"]).strip()
    dr, sr = dst.setdefault("research", {}), src.get("research") or {}
    for k in ("questions", "conflicts", "hypotheses"):
        for q in sr.get(k) or []:
            if q not in dr.setdefault(k, []):
                dr[k].append(q)
    dr.setdefault("conflicts", []).extend(n for n in notes if n not in dr.get("conflicts", []))
    md = dst.setdefault("metadata", {})
    md.setdefault("imported_from", []).extend((src.get("metadata") or {}).get("imported_from") or [])
    md.setdefault("merged_from", []).append({"address": src_addr, "uid": src.get("uid")})
    return notes


def merge(store: Store, src: str, dst: str, *, note: str = "", keep_alias: bool = True,
          dry_run: bool = False) -> list[str]:
    """Merge profile ``src`` into ``dst`` and (by default) leave ``src`` as an alias.

    Use keep_alias=False when the src *position* is wrong (e.g. an imported tree
    put someone in an impossible slot); the facts are kept, the position is not.
    """
    s_addr, d_addr = store.resolve(src), store.resolve(dst)
    if s_addr == d_addr:
        raise ValueError("same profile")
    sa, da = Address.parse(s_addr), Address.parse(d_addr)
    if da.startswith(sa):
        raise ValueError(f"{d_addr} lies under {s_addr}; merge the other way round")
    if not keep_alias:
        under = [str(a) for a in store.addresses() if a.startswith(sa) and str(a) != s_addr]
        if under:
            raise ValueError(f"{s_addr} still has {len(under)} profile(s) under it ({', '.join(under[:4])}); "
                             "merge or rename them first")
    sp, dp = store.load(s_addr), store.load(d_addr)
    notes = _merge_data(dp.data, sp.data, s_addr)
    if note and not keep_alias:
        dp.data.setdefault("research", {}).setdefault("conflicts", []).append(
            f"position {s_addr} from an import was dropped: {note}")
    if dry_run:
        return notes
    store.save(d_addr, dp.data)
    bdir = store.ws.backups / "merged"
    bdir.mkdir(parents=True, exist_ok=True)
    sp.path.replace(bdir / sp.path.name)
    if keep_alias:
        store.write_alias(s_addr, d_addr, note or "merged duplicate")
    store.ws.log("merge", src=s_addr, dst=d_addr, alias=keep_alias, notes=notes, note=note)
    return notes


def _compatible(p, q) -> bool:
    from .place import names_of_profile, given_eq
    pn, qn = names_of_profile(p), names_of_profile(q)
    if not any(a[0] or a[1] for a in pn) or not any(b[0] or b[1] for b in qn):
        return True
    if p.sex in "MF" and q.sex in "MF" and p.sex != q.sex:
        return False
    for a in pn:
        for b in qn:
            if given_eq(a[0], b[0]) and (a[1] == b[1] or "F" in (p.sex, q.sex) or not a[1] or not b[1]):
                return True
    return False


def graft(store: Store, old: str, new: str, *, dry_run: bool = True,
          note: str = "") -> list[tuple[str, str, str]]:
    """Move branch ``old`` onto ``new``, merging into people who already exist.

    The plan is built top-down.  Each moved person either merges with a
    compatible person already at the destination (same slot, or an existing
    sibling/partner/child of the mapped parent) or takes the next free index.
    Partner (S) renumbering is carried into union (K) numbers of children.
    Returns [(src, dest, action)]; nothing changes if any parent-slot collision
    is incompatible.
    """
    from .paths import Token
    o, n = Address.parse(store.resolve(old)), Address.parse(store.resolve(new))
    if n.startswith(o):
        raise ValueError("cannot graft a branch under itself")
    existing = {str(a) for a in store.addresses()}
    # partners before children at the same depth, so S renumbering reaches K unions
    branch = sorted((a for a in store.addresses() if a.startswith(o)),
                    key=lambda x: (len(x.tokens), 0 if x.last is not None and x.last.kind == "SP" else 1))
    moving = {str(a) for a in branch}
    taken: set[str] = set()                      # destinations claimed by this plan
    mapping: dict[str, Address] = {}
    partner_map: dict[str, dict[int, int]] = {}
    plan: list[tuple[str, str, str]] = []
    problems: list[str] = []

    def occupied(addr: str) -> bool:
        return (addr in existing and addr not in moving) or addr in taken

    def named(p) -> bool:
        n = (p.data.get("identity") or {}).get("name") or {}
        return bool(n.get("given") or n.get("surname"))

    def decide(src: Address, cands: list[Address], fresh) -> Address | None:
        # indexed slots (siblings/partners/children) only merge named, compatible people;
        # an unnamed placeholder child could stand for any sibling
        sp = store.load(str(src))
        for c in cands:
            cs = str(c)
            if cs in existing and cs not in moving and cs not in taken:
                cp = store.load(cs)
                if named(sp) and named(cp) and _compatible(sp, cp):
                    return c
        return fresh()

    for a in branch:
        if str(a) == str(o):
            dest = n
            if occupied(str(n)) and not _compatible(store.load(str(a)), store.load(str(n))):
                problems.append(f"{a} -> {n}: {store.load(str(a)).name} vs {store.load(str(n)).name}")
        else:
            pre, t = a.prefix, a.last
            mp = mapping[str(pre)]
            if t.kind == "P":
                dest = mp._with(t)
                if occupied(str(dest)) and not _compatible(store.load(str(a)), store.load(str(dest))):
                    problems.append(f"{a} -> {dest}: parent slot holds someone else")
            elif t.kind == "SP":
                cands = [mp.partner(k) for k in range(1, 30)]
                if mp.ends_in_parent:
                    cands.insert(0, mp.partner(0))

                def fresh_sp():
                    k = 1
                    while occupied(str(mp.partner(k))):
                        k += 1
                    return mp.partner(k)
                dest = decide(a, cands, fresh_sp)
                newk = 0 if dest.last.kind == "P" else dest.last.value
                partner_map.setdefault(str(pre), {})[t.value] = newk
            elif t.kind == "SIB":
                base = mp if mp.ends_in_parent else None
                if base is None:
                    problems.append(f"{a}: sibling form under non-parent {mp}")
                    continue

                def fresh_sib():
                    k = 1
                    while occupied(str(base.sibling(k))):
                        k += 1
                    return base.sibling(k)
                dest = decide(a, [base.sibling(k) for k in range(1, 40)], fresh_sib)
            else:  # CH
                u = pre.default_union() if t.union is None else t.union
                if u == 0:
                    u2 = 0 if mp.ends_in_parent else partner_map.get(str(pre), {}).get(0, 1)
                else:
                    u2 = partner_map.get(str(pre), {}).get(u, u)

                def fresh_ch():
                    k = 1
                    while occupied(str(mp.child(k, u2))):
                        k += 1
                    return mp.child(k, u2)
                dest = decide(a, [mp.child(k, u2) for k in range(1, 40)], fresh_ch)
        dest = dest.canonical()
        mapping[str(a)] = dest
        ds = str(dest)
        action = "merge" if occupied(ds) and ds not in taken else "move"
        if ds in taken:
            problems.append(f"{a}: destination {ds} claimed twice")
        taken.add(ds)
        plan.append((str(a), ds, action))
    if problems:
        raise ValueError("incompatible collisions: " + "; ".join(problems[:10]))
    if dry_run:
        return plan
    stage = store.dir / ".graft"
    stage.mkdir(exist_ok=True)
    for src, dest, action in plan:              # stage moves so swaps cannot clobber
        if action == "move":
            store.path_for(src).replace(stage / f"{dest}.yaml")
    for src, dest, action in sorted(plan, key=lambda x: -len(Address.parse(x[0]).tokens)):
        if action == "merge":
            merge(store, src, dest, keep_alias=False, note=note or f"grafted {old} onto {new}")
    for f in stage.glob("*.yaml"):
        f.replace(store.dir / f.name)
    stage.rmdir()
    for p in store.dir.glob("*.alias.yaml"):
        d = yaml.safe_load(p.read_text()) or {}
        t = str(d.get("same_as") or "")
        if t in mapping:
            d["same_as"] = str(mapping[t])
            p.write_text(yaml.safe_dump(d, sort_keys=False))
    store.ws.log("graft", old=old, new=new, plan=plan, note=note)
    return plan
