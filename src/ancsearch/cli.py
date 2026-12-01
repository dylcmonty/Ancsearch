"""`ancsearch` command line: the stable surface for humans and AI agents."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Optional

import typer
import yaml

from . import index as index_mod
from . import maintenance, validate as validate_mod
from .paths import Address, AddressError
from .profiles import Store
from .workspace import WorkspaceError, init as ws_init, locate

app = typer.Typer(no_args_is_help=True, add_completion=False,
                  help="Local-first genealogical research workspace tools.")
imp = typer.Typer(no_args_is_help=True, help="Import exports into the workspace.")
prof = typer.Typer(no_args_is_help=True, help="Inspect profiles.")
gen = typer.Typer(no_args_is_help=True, help="Genetic samples and haplogroups.")
idx = typer.Typer(no_args_is_help=True, help="Search index.")
exp = typer.Typer(no_args_is_help=True, help="Export.")
res = typer.Typer(no_args_is_help=True, help="Research loop: frontier, search ledger, findings files.")
app.add_typer(imp, name="import")
app.add_typer(prof, name="profiles")
app.add_typer(gen, name="genetics")
app.add_typer(idx, name="index")
app.add_typer(exp, name="export")
app.add_typer(res, name="research")

WS = typer.Option(None, "--workspace", "-w", envvar="ANCSEARCH_WORKSPACE",
                  help="Workspace directory (or set ANCSEARCH_WORKSPACE).")
JSON = typer.Option(False, "--json", help="Machine-readable output.")


def _store(ws: Optional[Path]) -> Store:
    try:
        return Store(locate(ws))
    except WorkspaceError as e:
        typer.secho(str(e), fg="red", err=True)
        raise typer.Exit(2)


def _out(obj, as_json: bool) -> None:
    if as_json:
        typer.echo(json.dumps(obj, indent=2, default=str, ensure_ascii=False))
    else:
        typer.echo(yaml.safe_dump(obj, sort_keys=False, allow_unicode=True, width=100).rstrip())


def _copy_in(src: Path, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    if src.resolve() != dest.resolve():
        shutil.copy2(src, dest)
    return dest


# ------------------------------------------------------------------ init
@app.command()
def init(path: Path = typer.Argument(..., help="Where to create the private workspace.")):
    """Create a private workspace (refuses to create one inside a git repo)."""
    try:
        ws = ws_init(path)
    except WorkspaceError as e:
        typer.secho(str(e), fg="red", err=True)
        raise typer.Exit(2)
    typer.echo(f"workspace ready: {ws.root}\nexport ANCSEARCH_WORKSPACE={ws.root}")


# ------------------------------------------------------------------ imports
@imp.command("gedcom")
def import_gedcom(file: Path, home: str = typer.Option(..., help="Home person: GEDCOM xref or name."),
                  address: str = typer.Option("0", help="Address for the home person."),
                  merge_only: bool = typer.Option(False, help="Only enrich existing profiles; report the rest."),
                  new_roots: bool = typer.Option(True, help="Put people not connected to the home person "
                                                 "into new roots. Use --no-new-roots for an older export of the same tree."),
                  dry_run: bool = False, ws: Optional[Path] = WS, as_json: bool = JSON):
    """Import a GEDCOM file, placing everyone relative to the home person."""
    from .importers.gedcom import GedcomImport, load_text
    from .importers.genome import sha256
    from .place import place
    from .sources import Catalog
    store = _store(ws)
    local = _copy_in(file, store.ws.imports / "gedcom")
    cat = Catalog(store.ws)
    gi = GedcomImport(load_text(local), None if dry_run else cat, file_label=local.name)
    hits = gi.find(home)
    if len(hits) != 1:
        typer.secho(f"--home matched {len(hits)} people; use the xref. Candidates:", fg="yellow", err=True)
        for h in hits[:20]:
            typer.echo(f"  {h}  {gi.indi[h].val('NAME')}", err=True)
        raise typer.Exit(1)
    people = gi.people()
    res = place(people, hits[0], address, store,
                {"importer": "gedcom", "file": local.name, "sha256": sha256(local)}, dry_run=dry_run,
                merge_only=merge_only, new_roots=new_roots)
    _out({"people": len(people), "created": len(res.created), "merged": len(set(res.merged)),
          "roots": res.roots, "conflicts": res.conflicts}, as_json)


@imp.command("23andme-tree")
def import_ttam(file: Path, address: str = typer.Option(..., help="Address of the tree's 'you' person."),
                keep_unnamed: bool = typer.Option(False, help="Keep unnamed placeholder nodes."),
                merge_only: bool = typer.Option(False, help="Only enrich existing profiles; report the rest."),
                dry_run: bool = False, ws: Optional[Path] = WS, as_json: bool = JSON):
    """Import a 23andMe family_tree.json, matching people already in the workspace."""
    from .importers import ttam_tree
    from .place import place
    from .sources import Catalog
    store = _store(ws)
    local = _copy_in(file, store.ws.imports / "23andme")
    people, start = ttam_tree.people(ttam_tree.load(local), None if dry_run else Catalog(store.ws),
                                     local.name, skip_unnamed_leaves=not keep_unnamed)
    res = place(people, start, address, store, {"importer": "23andme-tree", "file": local.name},
                dry_run=dry_run, merge_only=merge_only)
    _out({"people": len(people), "created": len(res.created), "merged": len(set(res.merged)),
          "roots": res.roots, "conflicts": res.conflicts}, as_json)


@imp.command("vcard")
def import_vcard(files: list[Path], ws: Optional[Path] = WS, as_json: bool = JSON):
    """Merge genealogical facts from contact cards; contact details are discarded."""
    from .importers import vcard
    store = _store(ws)
    cards = []
    for f in files:
        cards += vcard.load(f)
    res = vcard.apply(store, cards, label=f"{len(files)} vcf file(s)")
    _out({"cards": len(cards), "matched": len(res["matched"]),
          "unmatched": [u["name"] for u in res["unmatched"]]}, as_json)


@imp.command("genome")
def import_genome(files: list[Path], profile: str = typer.Option(..., help="Profile address of the tested person."),
                  label: str = typer.Option("", help="Free-text label (kept private)."),
                  provider: str = "23andMe", sample: Optional[str] = typer.Option(None, help="Add to an existing DNA-ID."),
                  ws: Optional[Path] = WS):
    """Register DNA export files as a genetic sample linked to a profile."""
    from .importers import genome
    store = _store(ws)
    Address.parse(profile)
    sid = genome.register(store.ws, files, label=label or profile, profile=profile,
                          provider=provider, sample_id=sample)
    if store.exists(profile):
        p = store.load(profile)
        g = p.data.setdefault("genetics", {}).setdefault("samples", [])
        if sid not in g:
            g.append(sid)
            store.save(profile, p.data)
    typer.echo(sid)


# ------------------------------------------------------------------ profiles
@prof.command("list")
def profiles_list(prefix: str = typer.Argument("", help="Only addresses under this branch."),
                  ws: Optional[Path] = WS, as_json: bool = JSON):
    store = _store(ws)
    try:
        pre = Address.parse(prefix) if prefix else None
    except AddressError as e:
        typer.secho(f"invalid address {prefix!r}: {e}", fg="red", err=True)
        raise typer.Exit(2)
    rows = []
    for p in store.all():
        if pre and not p.address.startswith(pre):
            continue
        rows.append({"address": str(p.address), "name": p.name, "years": p.lifespan(),
                     "status": p.status})
    rows.sort(key=lambda r: (r["address"].split("-")[0], len(r["address"]), r["address"]))
    if as_json:
        _out(rows, True)
    else:
        for r in rows:
            typer.echo(f"{r['address']:<16} {r['name']:<34} {r['years']:<11} {r['status']}")


@prof.command("show")
def profiles_show(address: str, ws: Optional[Path] = WS, as_json: bool = JSON):
    store = _store(ws)
    p = store.load(address)
    d = dict(p.data)
    d["_address"] = str(p.address)
    d["_describe"] = p.address.describe()
    _out(d, as_json)


@prof.command("search")
def profiles_search(query: str, limit: int = 25, ws: Optional[Path] = WS, as_json: bool = JSON):
    store = _store(ws)
    rows = index_mod.search(store, query, limit)
    if as_json:
        _out(rows, True)
    else:
        for r in rows:
            typer.echo(f"{r['address']:<16} {r['name']:<34} {r['birth_year'] or ''}-{r['death_year'] or ''}  {r['hit']}")


@prof.command("new")
def profiles_new(address: str, given: str = "", surname: str = "", sex: str = "U",
                 ws: Optional[Path] = WS):
    """Create an empty profile at an address."""
    from .profiles import blank
    store = _store(ws)
    Address.parse(address)
    if store.exists(address):
        typer.secho(f"{address} exists", fg="red", err=True)
        raise typer.Exit(1)
    store.save(address, blank(given, surname, sex), backup=False)
    typer.echo(store.path_for(address))


@app.command()
def alias(alias_address: str, same_as: str, note: str = "", ws: Optional[Path] = WS):
    """Declare that two addresses are the same person (pedigree collapse / convergence)."""
    store = _store(ws)
    if store.path_for(alias_address).exists():
        typer.secho(f"{alias_address} has a full profile; merge it into {same_as} first", fg="red", err=True)
        raise typer.Exit(1)
    typer.echo(store.write_alias(alias_address, same_as, note))


# ------------------------------------------------------------------ tree
@app.command()
def tree(address: str = typer.Argument("0"), up: int = 3, down: int = 1,
         ws: Optional[Path] = WS):
    """Print ancestors (and descendants) of a person."""
    from .tree import build
    store = _store(ws)
    g = build(store)
    a = store.resolve(address)
    if a not in g.nodes:
        typer.secho(f"no profile {a}", fg="red", err=True)
        raise typer.Exit(1)

    def label(x: str) -> str:
        p = g.nodes[x]
        return f"{x}  {p.name} {p.lifespan()}"

    def ancestors(x: str, depth: int, pad: str) -> None:
        if depth == 0:
            return
        for role, table in (("father", g.father), ("mother", g.mother)):
            par = table.get(x)
            if par:
                typer.echo(f"{pad}{role}: {label(par)}")
                ancestors(par, depth - 1, pad + "    ")

    def descendants(x: str, depth: int, pad: str) -> None:
        if depth == 0:
            return
        for c in sorted(g.children.get(x, ())):
            typer.echo(f"{pad}child: {label(c)}")
            descendants(c, depth - 1, pad + "    ")

    typer.echo(label(a))
    ancestors(a, up, "    ")
    descendants(a, down, "    ")


@app.command()
def lineage(kind: str = typer.Argument(..., help="y (paternal) or mt (maternal)"),
            address: str = typer.Argument("0"), ws: Optional[Path] = WS, as_json: bool = JSON):
    """List the uninterrupted paternal or maternal line from a person."""
    from .tree import build
    store = _store(ws)
    g = build(store)
    line = g.line(store.resolve(address), "M" if kind.lower() == "y" else "F")
    rows = []
    for a in line:
        p = g.nodes[a]
        hg = ((p.data.get("genetics") or {}).get("haplogroups") or {}).get("y" if kind == "y" else "mt")
        rows.append({"address": a, "name": p.name, "years": p.lifespan(),
                     "haplogroup": hg.get("value") if hg else None,
                     "haplogroup_status": hg.get("status") if hg else None})
    _out(rows, as_json)


@app.command()
def relate(a: str, b: str, ws: Optional[Path] = WS):
    """Show the shortest relationship path between two people."""
    from .tree import build
    store = _store(ws)
    g = build(store)
    path = g.path_between(a, b)
    if not path:
        typer.echo("no connection in the current tree")
        raise typer.Exit(1)
    for x, rel in path:
        typer.echo(f"{rel:>8} -> {x}  {g.nodes[x].name}")


# ------------------------------------------------------------------ genetics
@gen.command("list")
def genetics_list(ws: Optional[Path] = WS, as_json: bool = JSON):
    from .importers.genome import load_meta
    store = _store(ws)
    rows = []
    for d in sorted(store.ws.samples.glob("DNA-*")):
        m = load_meta(store.ws, d.name)
        rows.append({"sample": d.name, "profile": m.get("profile"), "provider": m.get("provider"),
                     "files": [f"{f['kind']}{' (empty)' if f.get('empty') else ''}" for f in m.get("files", [])],
                     "summary": m.get("summary", {}).get("inferred_sex") and
                     {k: m["summary"][k] for k in ("markers", "call_rate", "inferred_sex")}})
    _out(rows, as_json)


@gen.command("summary")
def genetics_summary(sample: str, ws: Optional[Path] = WS, as_json: bool = JSON):
    """Compute QC statistics for a sample's raw genotype file (stored in sample.yaml)."""
    from .importers import genome
    store = _store(ws)
    raw = genome.raw_file(store.ws, sample)
    if not raw:
        typer.secho("sample has no raw genotype file", fg="red", err=True)
        raise typer.Exit(1)
    s = genome.summarize(raw)
    m = genome.load_meta(store.ws, sample)
    m["summary"] = s
    genome.save_meta(store.ws, sample, m)
    _out(s, as_json)


@gen.command("classify")
def genetics_classify(sample: str, kind: str = typer.Option("both", help="y, mt or both"),
                      propagate: bool = typer.Option(True, help="Write inferred values along the line."),
                      ws: Optional[Path] = WS, as_json: bool = JSON):
    """Classify Y and/or mt haplogroups locally and record them on profiles."""
    from .genetics import haplo
    from .genetics.propagate import record
    from .importers import genome
    store = _store(ws)
    meta = genome.load_meta(store.ws, sample)
    raw = genome.raw_file(store.ws, sample)
    if not raw:
        typer.secho("sample has no raw genotype file", fg="red", err=True)
        raise typer.Exit(1)
    sex = (meta.get("summary") or {}).get("inferred_sex") or genome.summarize(raw)["inferred_sex"]
    out = {}
    kinds = ["y", "mt"] if kind == "both" else [kind]
    for k in kinds:
        if k == "y" and sex != "M":
            out["y"] = "skipped: sample is not male"
            continue
        try:
            r = haplo.run_yhaplo(store.ws, sample, raw) if k == "y" else haplo.run_haplogrep(store.ws, sample, raw)
        except haplo.ToolMissing as e:
            out[k] = f"tool missing: {e}"
            continue
        meta.setdefault("haplogroups", {})[k] = r
        genome.save_meta(store.ws, sample, meta)
        if meta.get("profile") and propagate:
            r["updated_profiles"] = record(store, meta["profile"], k, r, sample)
        out[k] = r
    store.ws.log("genetics.classify", sample=sample, result={k: (v.get("value") if isinstance(v, dict) else v)
                                                            for k, v in out.items()})
    _out(out, as_json)


@gen.command("fetch-reference")
def genetics_fetch_reference(ws: Optional[Path] = WS):
    """Download the public rCRS mitochondrial reference (needed for mt classification)."""
    from .genetics import haplo
    store = _store(ws)
    typer.echo(haplo.fetch_rcrs(store.ws))


# ------------------------------------------------------------------ index / validate / maintenance
@idx.command("rebuild")
def index_rebuild(ws: Optional[Path] = WS):
    store = _store(ws)
    typer.echo(f"indexed {index_mod.rebuild(store)} profiles")


@app.command()
def validate(ws: Optional[Path] = WS, as_json: bool = JSON, strict: bool = False):
    """Check grammar, references and chronology."""
    store = _store(ws)
    r = validate_mod.run(store)
    _out({"errors": r.errors, "warnings": r.warnings}, as_json)
    if r.errors or (strict and r.warnings):
        raise typer.Exit(1)


@app.command()
def merge(src: str, dst: str, note: str = "",
          drop_position: bool = typer.Option(False, help="Do not keep SRC as an alias (its position was wrong)."),
          dry_run: bool = typer.Option(True, help="Show conflicts only."), ws: Optional[Path] = WS):
    """Merge duplicate profile SRC into DST (SRC becomes an alias unless --drop-position)."""
    store = _store(ws)
    try:
        notes = maintenance.merge(store, src, dst, note=note, keep_alias=not drop_position, dry_run=dry_run)
    except (ValueError, AddressError) as e:
        typer.secho(str(e), fg="red", err=True)
        raise typer.Exit(1)
    for n in notes:
        typer.echo(f"conflict kept: {n}")
    typer.echo("(dry run; pass --no-dry-run to apply)" if dry_run else f"merged {src} -> {dst}")


@app.command()
def graft(old: str, new: str, note: str = "",
          dry_run: bool = typer.Option(True, help="Show the plan only."), ws: Optional[Path] = WS):
    """Move a misplaced branch onto its correct position, merging where people already exist."""
    store = _store(ws)
    try:
        plan = maintenance.graft(store, old, new, dry_run=dry_run, note=note)
    except (ValueError, AddressError) as e:
        typer.secho(str(e), fg="red", err=True)
        raise typer.Exit(1)
    for a, b, act in plan:
        typer.echo(f"{act:5} {a} -> {b}")
    if dry_run:
        typer.echo("(dry run; pass --no-dry-run to apply)")


@app.command()
def rename(old: str, new: str, dry_run: bool = typer.Option(True, help="Show the plan only."),
           ws: Optional[Path] = WS):
    """Move a branch (address and everything under it) to a new address."""
    store = _store(ws)
    try:
        pairs = maintenance.rename(store, old, new, dry_run=dry_run)
    except (FileExistsError, AddressError) as e:
        typer.secho(str(e), fg="red", err=True)
        raise typer.Exit(1)
    for a, b in pairs:
        typer.echo(f"{a} -> {b}")
    if dry_run:
        typer.echo("(dry run; pass --no-dry-run to apply)")


@exp.command("gedcom")
def export_gedcom(out: Optional[Path] = None, include_living: bool = False, ws: Optional[Path] = WS):
    from .export.gedcom import export
    store = _store(ws)
    text = export(store, include_living=include_living)
    dest = out or store.ws.exports / "ancsearch-export.ged"
    dest.write_text(text, encoding="utf-8")
    typer.echo(dest)


# ------------------------------------------------------------------ research loop
LEDGER = typer.Option(None, "--ledger", envvar="ANCSEARCH_LEDGER",
                      help="Ledger file (default: <workspace>/research/ledger.yaml).")


def _ledger(store: Store, path: Optional[Path]):
    from .research import Ledger
    return Ledger(path) if path else Ledger.of(store.ws)


@res.command("frontier")
def research_frontier(root: str = "0", limit: int = typer.Option(40, help="Rows to show (0 = all)."),
                      line: Optional[str] = typer.Option(None, help="Only one Lineage line: ff, fm, mf or mm."),
                      ledger: Optional[Path] = LEDGER, ws: Optional[Path] = WS, as_json: bool = JSON):
    """Direct ancestors that still need work, most pressing first."""
    from . import tree
    from .research import frontier
    from .sources import Catalog
    store = _store(ws)
    rows = frontier(tree.build(store), store.resolve(root), _ledger(store, ledger), Catalog(store.ws).data)
    if line:
        rows = [r for r in rows if r["line"] == line]
    rows = rows[:limit] if limit else rows
    if as_json:
        return _out(rows, True)
    for r in rows:
        typer.echo(f"{r['address']:<16} g{r['generation']:<2} {r['line'] or '--':<2} {r['status'][:5]:<5} "
                   f"{(r['name'] + ' ' + r['years'])[:42]:<42} tried {r['searches']:<2} leads {r['open_leads']:<2} "
                   f"needs: {', '.join(r['needs'])}")


@res.command("log")
def research_log(source: str = typer.Option(..., help="Where the search was made (registry id or a short name)."),
                 outcome: str = typer.Option(..., help="hit | partial | nothing | blocked | todo"),
                 who: list[str] = typer.Option([], help="Address the search concerns (repeat for several)."),
                 topic: str = "", query: str = "", url: str = "", note: str = "",
                 next: str = typer.Option("", help="What to try next."),
                 by: str = "", closes: list[str] = typer.Option([], help="Ledger id of a todo this search settles."),
                 ledger: Optional[Path] = LEDGER, ws: Optional[Path] = WS):
    """Record one search: where, for whom, what came of it.  Log the empty and blocked ones too."""
    from .research import Ledger, ResearchError
    lg = Ledger(ledger) if ledger else _ledger(_store(ws), None)
    try:
        e = lg.add(source=source, outcome=outcome, who=who, topic=topic, query=query, url=url, note=note,
                   next=next, by=by, closes=closes)
    except ResearchError as err:
        typer.secho(str(err), fg="red", err=True)
        raise typer.Exit(2)
    typer.echo(e["id"])


@res.command("ledger")
def research_ledger(address: Optional[str] = typer.Argument(None, help="Only searches about this person."),
                    todo: bool = typer.Option(False, "--todo", help="Only open leads (places still to look)."),
                    source: Optional[str] = typer.Option(None, help="Only this source."),
                    ledger: Optional[Path] = LEDGER, ws: Optional[Path] = WS, as_json: bool = JSON):
    """Show what has been searched, so the next round does not repeat it."""
    from .research import Ledger
    lg = Ledger(ledger) if ledger else _ledger(_store(ws), None)
    rows = lg.open_leads() if todo else lg.entries()
    if address:
        rows = [e for e in rows if address in (e.get("who") or [])]
    if source:
        rows = [e for e in rows if source.lower() in str(e.get("source", "")).lower()]
    if as_json:
        return _out(rows, True)
    for e in rows:
        typer.echo(f"{e['id']} {str(e.get('at', ''))[:10]} {e['outcome']:<7} {','.join(e.get('who') or []) or '-':<14} "
                   f"{e.get('source', '')}: {e.get('query') or e.get('topic') or ''}"
                   + (f"  => {e['note']}" if e.get("note") else "") + (f"  [next: {e['next']}]" if e.get("next") else ""))


@res.command("apply")
def research_apply(files: list[Path] = typer.Argument(..., exists=True, dir_okay=False),
                   dry_run: bool = typer.Option(False, "--dry-run", help="Check the files and report; change nothing."),
                   ws: Optional[Path] = WS, as_json: bool = JSON):
    """Apply findings files (people, facts, citations) to the profiles."""
    from .research import apply_findings
    store = _store(ws)
    bad = 0
    for f in files:
        rep = apply_findings(store.ws, f, dry_run=dry_run)
        bad += len(rep["errors"])
        if as_json:
            _out({"file": str(f), **rep}, True)
            continue
        typer.echo(f"{f.name}: {len(rep['created'])} new, {len(rep['updated'])} updated, {len(rep['sources'])} sources"
                   + (" (dry run)" if dry_run else ""))
        for e in rep["errors"]:
            typer.secho(f"  error: {e}", fg="red", err=True)
    if bad:
        raise typer.Exit(1)


@app.command()
def serve(host: str = "127.0.0.1", port: int = 5170, ws: Optional[Path] = WS,
          tiles: str = typer.Option("esri", help="Satellite tiles for the burial-location editor: 'esri', 'off', "
                                                  "or a URL template with {z} {x} {y}. Fetched only after you opt in on that page.")):
    """Run the local family-tree website (binds to localhost by default)."""
    from .web.app import DEFAULT_TILES, create_app
    store = _store(ws)
    if host not in ("127.0.0.1", "localhost", "::1"):
        typer.secho("warning: serving private data beyond localhost", fg="yellow", err=True)
    create_app(store, tiles=DEFAULT_TILES if tiles == "esri" else tiles).run(host=host, port=port, debug=False)


def main() -> None:  # pragma: no cover
    app()


if __name__ == "__main__":  # pragma: no cover
    main()
