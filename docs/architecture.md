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
| `web/` | Tree views, profile view/edit, source viewer with highlights, search. **Tree** (home page; `pages.py`) is a paged family view that loads one page at a time and prefetches its neighbours. A page is one couple of the root's ancestors with their descendants down to a focus person three generations below. The page is named by its path from the root (`M` father, `F` mother) and its depth `d`, as in `/tree/0?path=FMM&d=3`. People are drawn genogram-style: men as triangles, women as circles. The line from the top couple to the focus is starred. People who are not blood relatives of the root are shaded, and partners other than the main one are joined by dashed lines. There is one way down (↓, the page whose top row holds the focus) and up to four ways up: the ↑ on either top person, and a fan of the focus's great-grandparents whose outer ring holds the four couples above. Two rulers reach any part of the tree. Along the top are all the root's ancestor slots at the page's top generation (Ahnentafel order, father's side then mother's side; ticks when there are more than 32). Down the side are the generations of the current line. The graph is cached until a profile file changes (`Store.signature`). **Lines** (`/tree/<address>?view=lines`; `familytree.py`): the root at the foot of a trunk and one coloured line per great-great-grandparent who heads one: each great-great-grandfather's surname (direct paternal) line, in cool colours on the father's side and warm on the mother's (`views.LINE_COLORS`), and a great-great-grandmother's direct maternal line wherever its mt haplogroup is known, plus always the root's own maternal line. A line whose haplogroup is known (Y for a paternal line, mt for a maternal one) is drawn in a white tint instead (`views.HAPLO_COLORS`), and a maternal line is labelled with the woman nearest the root on it. A findings file can record a haplogroup reported for a person (`haplogroups:`), for example from a relative's test. The generations below the line heads are bundles of strands that split as they rise, and a `research.descends_from` gap is a dashed stretch as tall as the generations it is thought to span. (`family_tree(..., sides=True)` adds thinner tributaries: paternal lines that join a coloured line through a woman.) Gray twigs lead to notable ancestors (titles such as "King of …" found in the name, `identity.titles`, or a `notable` field); the people in between are small gray dots, and a select chooses how far down the titles to go. Every dot shows the person's coat of arms (their own or one carried down the father's line), else their portrait, else a man or woman silhouette; hover for the person, click to open the profile. Layout is a tidy tree (contour packing), done on the server. The older folding card pedigree is at `/tree/<address>?view=cards`. **Lineage**: one stack per line, with the people between the root and the heads as a fork of cards; every earlier generation is one bar (hover for a person card, click for a local tree), gaps show as markers, and a stack ends in the haplogroup it carries when one is recorded. Where a profile records an alternate parent (`research.alternate_parents`), a switch above the stacks follows either one, and the Tree and Map follow the same choice. **Map**: the same lines in the same colours on a bundled offline outline map (Natural Earth, no tile server): births (with a route from each generation's birthplace to the next), deaths, burials, places lived (residence and census events) and each person's life path, each a switch. A row of line chips at the top of the side panel shows or hides each line (double-click a chip to show only that line), with father's side / mother's side / all / none presets. Coordinates come from the workspace file `research/places.yaml` (`"place as written": [lat, lon]`), falling back to a listed region or country (drawn hollow); coordinates on a vital (`coords`) are exact. Places not yet listed are shown for the user to add. **Burial location** (`/p/<address>/burial`): pick the grave on a satellite map, or type coordinates, then confirm; saved as `vitals.burial.coords: [lat, lon]` with the cemetery as `place`. This is the only page that reaches the internet, and only after the user clicks *Show satellite imagery*: the browser then requests map tiles (Esri World Imagery by default) and sends nothing but tile numbers. `ancsearch serve --tiles off` removes the online map; `--tiles <url with {z} {x} {y}>` uses another tile server. **Picture** (`/p/<address>/media`): attach a coat of arms or portrait; files go to the workspace `media/` folder and are served from `/media/` with a policy that stops an SVG from running scripts. |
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
