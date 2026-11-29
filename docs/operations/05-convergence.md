# Phase 5 — Convergence

Goal: join hypothesis roots and leads to the main tree only where records support the join.

## Work from both ends

* **Bottom-up:** keep extending `0` upward (Phase 2).
* **Top-down:** extend each hypothesis root downward through its documented children and grandchildren. Most connections happen in the middle (1750–1850), where both directions have records.

## Test each candidate join

Before joining person `A` (main tree) with person `B` (under a root), check:

1. **Identity:** name, birth year (±2), place, spouse and children agree, or the differences are explained.
2. **Chronology:** `ancsearch validate` stays clean after a dry run.
3. **Genetics:** the Y haplogroup (male line) or mt haplogroup (female line) is compatible. A contradicted haplogroup blocks the join unless a documented adoption or non-paternity explains it.
4. **Exclusion:** you have looked for other people of the same name in the same place and ruled them out.

## Join

| Situation | Command |
|---|---|
| The same person was entered twice | `ancsearch merge B A` (B becomes an alias) |
| A root's branch belongs under a main-tree person | `ancsearch graft 1-2 0-MMMMF` |
| One person is reached by two genuine paths (pedigree collapse) | `ancsearch alias 0-MFMM 0-FFMF` |

Always read the dry-run plan. `graft` stops if a parent slot already holds someone incompatible; resolve that first, don't force it.

After any join, run `ancsearch validate` and `ancsearch genetics classify` again, so inferred haplogroups flow up the newly connected line, and log the reasoning in the session log.

## Done when

Every hypothesis root is joined with recorded reasoning, explicitly ruled out, or parked in the queue with the record or test that would decide it.
