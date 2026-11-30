# AGENTS.md: rules for AI agents working with Ancsearch

These rules apply to any AI agent (Claude Code, Codex, Gemini CLI, or a local model) operating on an Ancsearch workspace. The goal is to make sessions interchangeable. A new agent must be able to resume from the workspace alone, without the previous conversation.

## 1. Where things are

| Path (in the workspace) | Meaning |
|---|---|
| `profiles/<address>.yaml` | One person per position. The filename is the relationship. See `docs/filename-grammar.md` |
| `profiles/<address>.alias.yaml` | `same_as:` pointer for one person reached by several paths |
| `sources/SRC-NNNNNN.*` + `sources/catalog.yaml` | Original documents, stored once, plus their shared metadata |
| `genetics/samples/DNA-NNNNNN/` | Original DNA exports plus `sample.yaml` (metadata and derived summaries) |
| `research/queue/` | Open tasks. Read this first |
| `research/hypotheses/`, `research/conflicts/` | Unproven claims and contradictions |
| `research/ledger.yaml` | Every search made: where, for whom, the outcome, and places still to look (`ancsearch research ledger`) |
| `research/history/*.log.yaml` | Append-only log of what was done |
| `indexes/` | Rebuildable cache. Never edit by hand |

## 2. Operating rules

1. **Search local data before going outside.** `ancsearch profiles search`, `profiles show --json` and `index rebuild` come first. Re-fetching a source already in `sources/catalog.yaml` is wasted work.
2. **Reuse identifiers.** Cite existing `SRC-` IDs. Never create a second profile for someone who already has one: use `ancsearch alias`.
3. **Never invent facts.** Every new date, place or relationship needs a citation entry (`sources:` in the profile) pointing to a catalogued source. If you cannot cite it, write it under `research.hypotheses` instead.
4. **Keep hypotheses apart from facts.** New people found through another person's tree, a forum post or a DNA match start as `research.status: hypothesis` or `provisional`. Promote them to `documented` or `proven` only with documentary evidence (see `docs/evidence-model.md`).
5. **Never silently overwrite.** If new evidence contradicts a profile, keep both: put the alternative under `vitals.<event>.alternatives` and add a line to `research.conflicts`.
6. **Never move or rename profile files directly.** Use `ancsearch rename`, `merge` or `graft` (dry run first). They cascade to descendants and aliases and keep a backup.
7. **Raw genomes are off-limits.** Do not open, print, summarise line-by-line, upload or paste raw genotype, phased or imputed files. Use only `ancsearch genetics …` commands and the derived values in `sample.yaml` and profiles.
8. **Nothing leaves the machine without explicit human approval.** This covers uploads to GEDmatch, FTDNA, YFull, WikiTree, forums or any other service, and posting questions that include living people's details.
9. **Respect source terms.** Check `config/sources.yaml` before you automate access. `access: manual` means a human downloads the record, and you work from the saved copy. Do not scrape sites whose terms forbid it (Ancestry, MyHeritage, FamilySearch, Find a Grave and similar).
10. **Protect living people.** Do not search the open web for living relatives' contact details. Do not write living people's data into anything that will be shared.
11. **Log your work, including what failed.** Record each search with `ancsearch research log`: a search that found nothing, or a source that refused access, is logged so the next session does not repeat it, and a record you could not reach is logged as a `todo` naming exactly what to pull.
     At the end of a session, append a summary to `research/history/` (commands such as `place`, `rename` and `classify` log automatically). Update or close tasks in `research/queue/`.
12. **Never commit workspace content to the Ancsearch repository.**

## 3. Recommended session loop

```text
ancsearch validate                      # baseline: fix errors first
cat research/queue/*.yaml               # pick a task
ancsearch research frontier             # or: who still lacks a parent, a vital or a record
ancsearch research ledger <addr>        # what was already searched for this person
ancsearch profiles show <addr> --json   # read only what the task needs
… research (docs/operations/) …
ancsearch research log --who <addr> --source … --outcome hit|partial|nothing|blocked|todo
save document -> sources/ via catalog, cite in profile, update status
   (or write a findings file and `ancsearch research apply` it)
ancsearch validate && ancsearch index rebuild
log summary, update queue
```

See `docs/operations/` for the phased research playbook, including how to use haplogroup projects and genetic-genealogy forums to extend older lines.
