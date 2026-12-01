# Architecture

```
external sources ──(authorised API / manual download)──► workspace/sources + catalog
consumer exports (GEDCOM, 23andMe, vCard, DNA) ──importers──► profiles/ + genetics/samples/
                                                     │
                       profiles/*.yaml  (truth)  ◄───┴──► tree.py derives the family graph
                                │                                 │
                     index.py (SQLite FTS5 cache)        web/ (Flask, 127.0.0.1)
                                │
               CLI (`ancsearch …`, --json)  ◄── any AI agent, following AGENTS.md
```

## Principles

1. **Local-first, AI-agnostic.** All state is plain files in a private workspace. AI agents call the CLI, which they do not depend on and which does not depend on them.
2. **Filename = position.** Relationship data is derived from addresses, never stored (see `filename-grammar.md`).
3. **Evidence is stored once.** Binary originals are kept once and cited many times. Viewers highlight cited regions without modifying the file.
4. **Deterministic work in Python, judgement in the agent.** Parsing, placement, matching, validation, indexing and genetic processing are code. Interpreting records and planning research is the agent's job.
5. **Rebuildable caches.** `indexes/` can be deleted at any time.
6. **Privacy by construction.** The repository holds code only, the workspace refuses to live inside a git repo, and a pre-commit guard backs this up (see `SECURITY.md`).

## Modules (`src/ancsearch/`)

| Module | Responsibility |
|---|---|
| `paths.py` | Address grammar: parse/format, parents, partners, children, siblings, canonical forms, generations |
| `workspace.py` | Workspace layout, discovery, research log |
| `profiles.py` | YAML profile IO, validation, backups, aliases |
| `sources.py` | `SRC-` catalog, binary registration, citations |
| `place.py` | Turns an imported person graph into addresses; matches and merges existing profiles |
| `tree.py` | Derived graph: parents, partners, lines, relationship paths, layout |
| `importers/` | `gedcom`, `ttam_tree` (23andMe), `vcard`, `genome` (DNA sample registration and QC) |
| `genetics/` | `haplo` (yhaplo / HaploGrep 3 wrappers), `propagate` (line inference) |
| `index.py` | SQLite FTS5 search cache |
| `validate.py` | Grammar, references, chronology |
| `maintenance.py` | Safe branch rename, duplicate merge, and branch graft |
| `export/gedcom.py` | GEDCOM 5.5.1 export |
| `web/` | Three tree views, profile view/edit, source viewer with highlights, search. **Pedigree**: a vertical tree with the focus person at the bottom and ancestors above; each person's parents fold open and shut. **Lineage**: four stacks from the root: through the father, his father's-father line and his mother's-mother line; through the mother, her father's-father line and her mother's-mother line. Parents and grandparents are cards; every earlier generation is one bar (hover for a person card, click for a local tree), `research.descends_from` links show as gap markers, and each stack ends in the haplogroup that line carries when one is recorded (the mother's father's line has none unless that grandfather's Y is known). Where a profile records an alternate parent (`research.alternate_parents`), a switch above the stacks follows either one, and the Map follows the same choice. **Map**: the birthplaces along the same four lines, in the same colours, on a bundled offline outline map (Natural Earth, no tile server); coordinates come from the workspace file `research/places.yaml` (`"place as written": [lat, lon]`), falling back to a listed region or country, and places not yet listed are shown for the user to add. A **burials** switch adds a square per person whose burial is placed (solid = coordinates on the profile, hollow = the burial place found in `research/places.yaml`). **Burial location** (`/p/<address>/burial`, linked from each deceased person's profile): pick the grave on a satellite map, or type coordinates, then confirm; saved as `vitals.burial.coords: [lat, lon]` with the cemetery as `place`. This is the only page that reaches the internet, and only after the user clicks *Show satellite imagery*: the browser then requests map tiles (Esri World Imagery by default) and sends nothing but tile numbers. `ancsearch serve --tiles off` removes the online map; `--tiles <url with {z} {x} {y}>` uses another tile server. |
| `cli.py` | `ancsearch` command (Typer) |

## Workspace layout

```
workspace/
├── ancsearch.yaml                 marker + settings
├── profiles/                      0.yaml, 0-M.yaml, …, *.alias.yaml
├── sources/                       SRC-000001.jpg …, catalog.yaml
├── imports/{gedcom,23andme,vcard,documents}/   original exports as received
├── genetics/
│   ├── samples/DNA-000001/        original DNA files + sample.yaml
│   ├── processed/                 tool inputs/outputs (yhaplo, haplogrep)
│   ├── references/                public reference data (rCRS, trees)
│   └── tools/                     locally installed tools (HaploGrep 3)
├── research/{queue,hypotheses,conflicts,history}/
├── indexes/  exports/  backups/
```
