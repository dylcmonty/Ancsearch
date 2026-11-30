# Research operations playbook

A phased procedure for a human, or any AI agent, working in an Ancsearch workspace. It assumes the rules in [`AGENTS.md`](../../AGENTS.md) and the source registry in [`config/sources.yaml`](../../config/sources.yaml).

The work runs as a loop. Phases 1–3 establish what you have. Phase 4 borrows research others have already done. Phases 5–6 join the pieces and decide what counts as proven.

| Phase | Goal | Output in the workspace |
|---|---|---|
| [1. Baseline and QC](01-baseline.md) | Know what is in the tree and what is wrong with it | `research/queue/*.yaml`, clean `validate` |
| [2. Documentary ascent](02-documentary-ascent.md) | Cite every generation upward from the root with records | `sources/`, citations in profiles |
| [3. Genetic lineage placement](03-genetic-lineage.md) | Turn Y and mt results into constraints on the direct lines | `genetics:` sections, `research/genetics/*.yaml` |
| [4. Community and forum leverage](04-community-forums.md) | Find older lines already reconstructed by projects and forums | extra roots (`1.yaml`…) marked `hypothesis`, leads |
| [5. Convergence](05-convergence.md) | Connect anchors to the main tree, top-down and bottom-up | `graft`, `alias`, merged profiles |
| [6. Proof review](06-proof-review.md) | Apply the Genealogical Proof Standard; promote or demote | updated `research.status` |

The [research loop](07-research-loop.md) is how phases 2 to 5 are repeated: it lists who still needs work (`research frontier`), remembers every search including the empty ones (`research log`), and applies what was found (`research apply`).

## Operating rules for every phase

* **One session, one log.** Start by reading the newest file in `research/history/`, the open items in `research/queue/` and the open leads in the ledger (`ancsearch research ledger --todo`). End by writing a session log ([template](templates/session-log.yaml)).
* **Log the search, not only the find.** Every search goes into the ledger with its outcome, including `nothing` and `blocked`. See [the research loop](07-research-loop.md).
* **Dry run first.** `rename`, `merge` and `graft` default to a dry run. Read the plan before you pass `--no-dry-run`.
* **Cite or park.** A fact without a catalogued source goes under `research.hypotheses`, not into `vitals`.
* **Nothing leaves the machine** (uploads, forum posts, emails to project administrators) without the owner's explicit approval. Draft the text; the human sends it.
* **Respect `access` and `ai_use`.** A `manual` source means a person opens the site and saves the record into `sources/`. Agents work from the saved copy.

## Adapting the playbook locally

The repository copy stays generic. To tailor it to one family, copy the phase you are working on into `<workspace>/research/playbook/` and edit it there: name the surnames, counties and haplogroup projects that apply. The workspace copy never goes back into the repository. Agents should prefer the workspace copy when it exists.
