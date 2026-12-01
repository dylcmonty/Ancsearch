# Ancsearch

Ancestry data sources and pipelines for **local, agent-assisted genealogy research** using public records, genetic-genealogy tools and haplogroup communities.

Ancsearch is a local-first, AI-agnostic research framework. It does not depend on any AI provider or commercial genealogy platform. It gives any CLI AI agent (Claude Code, Codex, Gemini CLI, and others) or any person a stable set of files and commands to work with, so research builds up between sessions and is never repeated.

* **Profiles are YAML files whose filename is the person's position** in the family (`0.yaml` you, `0-M.yaml` father, `0-MF.yaml` paternal grandmother, `0-M1-1.yaml` a first cousin). Relationships are never stored separately. They are derived from the filenames.
* **Evidence is stored once.** Binary sources live in one folder (`sources/SRC-000001.jpg`). Each profile cites them, down to the page, row and highlighted region.
* **Genetic genealogy runs locally.** 23andMe/AncestryDNA raw files are registered as samples (`DNA-000001`). Y and mt haplogroups are classified with open tools and spread along the uninterrupted paternal and maternal lines.
* **Research runs in both directions.** Independent historical roots (`1.yaml`, `2.yaml`, …) let you research *forward* from a known 1600s ancestor while researching *backward* from the living, then join the two lines when they meet.
* **The local website** shows the tree, profiles and sources, highlights cited rows, and lets you edit profiles.

> This repository contains **software, documentation and fictional examples only**. Your real family data lives in a private workspace outside the repo. See [SECURITY.md](SECURITY.md).

## Quick start

```bash
git clone https://github.com/dylcmonty/Ancsearch.git
cd Ancsearch
python3 -m venv ../.venv && ../.venv/bin/pip install -e '.[dev]'
scripts/install-hooks.sh                 # privacy pre-commit guard

# try the fictional example family
../.venv/bin/ancsearch serve -w examples/workspace     # http://127.0.0.1:5170

# start your own private workspace OUTSIDE the repo
../.venv/bin/ancsearch init ../my-workspace
export ANCSEARCH_WORKSPACE=$(realpath ../my-workspace)
ancsearch import gedcom ~/Downloads/MyTree.ged --home "Your Name"
ancsearch import 23andme-tree ~/Downloads/family_tree.json --address 0
ancsearch import genome ~/Downloads/genome_*_v5_Full_*.zip --profile 0
ancsearch genetics summary DNA-000001
ancsearch genetics classify DNA-000001          # needs yhaplo / HaploGrep 3 (see docs/genetics.md)
ancsearch index rebuild && ancsearch validate
ancsearch serve
```

## Commands

| Command | Purpose |
|---|---|
| `init PATH` | Create a private workspace (refuses to create one inside a git repo) |
| `import gedcom FILE --home X` | Import an Ancestry/MyHeritage/Gramps GEDCOM relative to the home person (`--merge-only` to only enrich existing profiles; `--no-new-roots` to also add connected newcomers from an older export without creating disconnected roots) |
| `import 23andme-tree FILE --address A` | Merge a 23andMe `family_tree.json`; `A` is the tester's address |
| `import vcard FILES…` | Add names, birthdays and places from contact cards. Phone numbers, emails and street addresses are dropped |
| `import genome FILES… --profile A` | Register raw, phased or ancestry-composition exports as a `DNA-` sample |
| `profiles list/show/search/new` | Inspect profiles (`--json` for agents) |
| `tree A`, `lineage y\|mt A`, `relate A B` | Navigate the derived family graph |
| `alias A B` | Mark one person reached by two paths (pedigree collapse or joined lines) |
| `genetics list/summary/classify/fetch-reference` | Local genetic processing |
| `index rebuild` | Rebuild the SQLite FTS5 search cache |
| `validate` | Check grammar, references and chronology |
| `rename OLD NEW --no-dry-run` | Move a whole branch to a free address |
| `merge SRC DST --no-dry-run` | Fold a duplicate profile into another; SRC becomes an alias (`--drop-position` if SRC's position is wrong) |
| `graft OLD NEW --no-dry-run` | Move a misplaced branch onto its correct position, merging with people already there |
| `export gedcom` | GEDCOM 5.5.1 export (living people redacted by default) |
| `serve` | Local website on 127.0.0.1: the Tree (ancestor lines drawn as a tree, with coats of arms or silhouettes on the dots), the Lineage stacks (the great-great-grandfathers' surname lines, plus the maternal lines whose haplogroup is known), the Map (births, deaths, burials and places lived, per line), person pages with a facts timeline, people list, search, a picture page for arms and portraits, and a burial-location editor. The editor's satellite map is the only online part, and it stays off until you click to show it. Use `--tiles off` to remove it. |

## Documentation

* [docs/architecture.md](docs/architecture.md): components, data flow, and the public/private split
* [docs/filename-grammar.md](docs/filename-grammar.md): the address convention, formally
* [docs/profile-spec.md](docs/profile-spec.md): YAML profile sections and source citations
* [docs/evidence-model.md](docs/evidence-model.md): evidence classes and status vocabularies
* [docs/genetics.md](docs/genetics.md): which DNA files matter, and the classification tools
* [docs/operations/](docs/operations/): the phased research playbook for agents
* [SOURCES.md](SOURCES.md) and [config/sources.yaml](config/sources.yaml): the source registry
* [AGENTS.md](AGENTS.md): operating rules for any AI agent working in a workspace

## Status

v0.1: workspace, grammar, importers (GEDCOM, 23andMe tree, vCard, genomes), haplogroup wrappers, index, validation, maintenance, export and the local web app. Adapters for external archives are catalogued in the source registry. They are implemented one at a time, after each source's terms are checked.

## License

MIT for this software. External data, reference trees and tools keep their own licenses and terms.
