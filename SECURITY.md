# Security and privacy

Genealogical and genetic data is sensitive, and it concerns relatives who never agreed to its publication. Ancsearch is built so that **the public repository can never hold that data**.

## Boundaries

| Public repository | Private workspace (outside the repo) |
|---|---|
| Python source, templates, docs | Real profiles, sources, photographs |
| Source registry, configuration templates | API keys (`.env`) |
| Fictional examples and tests | DNA exports, haplogroup results, matches |
| AI operating rules | Research logs, hypotheses, contact-derived facts |

Safeguards:

1. `ancsearch init` refuses to create a workspace inside any git repository.
2. Each workspace includes its own `.gitignore` containing `*`.
3. The repository `.gitignore` blocks GEDCOM, vCard, ZIP, genotype, phased, imputed, ancestry-composition and family-tree exports, along with databases and `.env`.
4. `scripts/install-hooks.sh` installs a pre-commit hook. It rejects private file types, files over 1 MB, genotype rows, GEDCOM and vCard content, and any whole word listed in your private denylist `~/.config/ancsearch/denylist.txt` (surnames, kit IDs, and so on). The denylist itself is never committed.
5. The web app binds to `127.0.0.1` by default and makes no outside requests. The one exception is the opt-in satellite map in the burial-location editor: only after you click to show it does the browser fetch map tiles, and it sends just the tile coordinates, with `referrerpolicy=no-referrer`. Even so, the tile server can see roughly which area you are viewing. To remove the map, run `serve --tiles off`. Pictures added on a profile's Picture page (coats of arms, portraits) stay in the workspace `media/` folder; they are served only to the local browser, with a content policy that stops an uploaded SVG from running scripts.
6. `export gedcom` redacts living people unless `--include-living` is given.
7. The vCard importer discards phone numbers, emails, street addresses, photos and URLs, and redacts phone numbers and emails found in notes.

## AI agents

A "local" CLI agent may still send its context to a remote model provider. `AGENTS.md` forbids agents from reading raw genome files and from uploading anything without explicit approval. Keep raw DNA files readable only by your user (`chmod -R go-rwx <workspace>/genetics`). Consider encrypting the workspace at rest (for example with an encrypted home directory or a VeraCrypt/LUKS volume).

## Reporting

Please report security issues privately through GitHub's "Report a vulnerability" on this repository.
