# Phase 1 — Baseline and QC

Goal: an honest inventory of the workspace before any new research.

## Steps

1. **Rebuild and validate.**
   ```bash
   ancsearch index rebuild
   ancsearch validate
   ```
   Treat every **error** as a queue item. Chronology errors (a parent younger than 12 at a child's birth, a birth after the mother's death) almost always mean a wrong date or a person attached to the wrong family. They are rarely real.
2. **Review import conflicts.** Every import writes `research/conflicts/<date>-<file>.yaml`. Typical causes:
   * Two exports of the same tree disagree on a date. Keep both values (`vitals.<event>.alternatives`) and queue the question.
   * A DNA-company tree places a match as a half-relative or partner where the documentary tree has a parent. The documentary tree is usually right about structure; the DNA tree is usually right that the people are related.
3. **Find duplicates.** Look for the same name with compatible years at two addresses, and for small disconnected roots (`2.yaml`, `3.yaml`…) that an export left unattached. Fold them in:
   ```bash
   ancsearch merge 2 0-MFM                  # dry run: read it
   ancsearch merge 2 0-MFM --no-dry-run     # 2 becomes an alias of 0-MFM
   ```
   Use `--drop-position` only when the source position is itself wrong (no alias is kept).
4. **Fix misplaced branches** with `graft OLD NEW`. It merges into people who already exist at the destination and renumbers the rest. Never move files by hand.
5. **Gap report.** For each generation from the root, list who is missing a birth, death, place, or any citation:
   ```bash
   ancsearch lineage y 0 --json
   ancsearch lineage mt 0 --json
   ancsearch profiles list 0-M --json      # then 0-F
   ```
6. **Write the queue.** One YAML file per theme in `research/queue/`, items with `id`, `about` (addresses), `question`, `status: open`.

## Done when

`validate` shows no errors you have not queued, the known duplicates are merged, and the queue lists the gaps for the next three or four generations.
