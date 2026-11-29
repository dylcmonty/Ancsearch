# Phase 6 — Proof review

Goal: decide, person by person, how much confidence the evidence supports, using the Genealogical Proof Standard (GPS).

## Checklist per profile and per parent link

1. **Reasonably exhaustive search:** the record types expected for that place and period have been checked, listed in `research.searched`.
2. **Complete and accurate citations:** every claim points to an `SRC-` entry with page or entry detail.
3. **Analysis and correlation:** each source is classified (original or derivative, primary or secondary, direct or indirect) and compared with the others.
4. **Resolution of conflicts:** every item under `research.conflicts` is explained or still open.
5. **Written conclusion:** a short paragraph in `biography` or `research.notes` explaining why the link holds.

## Status changes

| From | To | Requires |
|---|---|---|
| `hypothesis` | `provisional` | One credible source or a strong lead, with no contradiction |
| `provisional` | `documented` | Direct primary evidence for the key facts, citations complete |
| `documented` | `proven` | All five GPS points written down, including conflict resolution |
| any | down a level | A new contradiction that is not resolved |

Genetic statuses (`observed`, `inferred`, `compatible`, `contradicted`, `unknown`) are reviewed separately. An `inferred` haplogroup on an ancestor becomes `compatible` once a second, independent male-line (or female-line) descendant tests to the same branch.

## Before anything is shared

Exports and uploads happen only with the owner's explicit approval:

```bash
ancsearch export gedcom --out family.ged   # living people redacted by default
```

Review the file for living people before it goes anywhere, and record what was shared and with whom in the session log.
