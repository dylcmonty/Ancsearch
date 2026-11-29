# Phase 2 — Documentary ascent

Goal: every person on the direct lines, generation by generation, carries at least one primary record for birth, marriage and death, plus census placement.

## Order of work

Work upward one generation at a time, closest first. A wrong parent four generations back invalidates everything above it. For each person on the queue:

1. **Search locally** (`ancsearch profiles search`, the saved files in `sources/`). Re-fetching something already catalogued wastes effort.
2. **Pick sources by place and period** from `config/sources.yaml`:

   | Need | Try first | Then |
   |---|---|---|
   | US 1850–1950 household | Tier 1 census APIs / NARA (`census-1950`, `censusapi`) | FamilySearch, Ancestry (manual) |
   | Births, marriages, deaths | State archives, county records, church archives | FamilySearch catalog (manual) |
   | Obituaries, notices | `chronicling-america`, `loc` | Newspapers.com (manual) |
   | Military, pension, immigration | `nara`, `ellis-island`, `fold3` (manual) | |
   | Land | `blm-glo`, county deeds | |
   | UK / Ireland / Scandinavia / Europe | `uk-tna`, `genuki`, `irishgenealogy`, `scotlandspeople`, `riksarkivet`, `open-archives`, `europeana` | |
   | Burial | `findagrave`, `billiongraves` (manual; save the page) | |
   | Published family histories | `internet-archive`, `hathitrust`, `google-books` | |

3. **Save, catalogue, cite.** Store the image or PDF under `sources/` (it receives an `SRC-` ID) and cite it in the profile with page, entry, transcription and, for images, a bounding box so the viewer can highlight the line.
4. **Classify the evidence** using [`docs/evidence-model.md`](../evidence-model.md): original or derivative record, primary or secondary information, direct or indirect evidence.
5. **Record conflicts instead of choosing silently.** If a census age disagrees with a baptism, keep both and explain under `research.conflicts`.

## Signals that a branch is wrong

* A parent born fewer than 15 or more than 50 (mother) / 70 (father) years before the child.
* A child born after the mother's death, or more than a year after the father's.
* Residence in two distant counties in the same census year.
* Every source for a link is someone else's online tree.

Queue the branch for Phase 5 (`graft`) rather than patching dates to fit.

## Done when

Each direct ancestor up to the documented limit has cited vitals, and the limit itself (the oldest person you cannot get past) is written down in the queue as a brick wall with what has been searched.
