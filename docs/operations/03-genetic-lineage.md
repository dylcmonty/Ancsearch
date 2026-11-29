# Phase 3 — Genetic lineage placement

Goal: turn local test results into constraints that check the documentary tree and point at older origins.

## 3.1 Classify locally

```bash
ancsearch genetics summary DNA-000001      # call rate, inferred sex
ancsearch genetics fetch-reference         # rCRS, once
ancsearch genetics classify DNA-000001     # Y (males) + mt
ancsearch lineage y 0                      # the inferred paternal line
ancsearch lineage mt 0                     # the inferred maternal line
```

`classify` writes the **observed** result to the tested person and **inferred** results along the father-to-son (Y) and mother-to-child (mt) chains that exist as profiles. It never writes beyond the profiles that exist.

Array tests (23andMe, Ancestry and similar) call a few thousand Y positions and a few thousand mt positions. Expect a Y result a few levels deep (for example `R-M269` rather than a terminal SNP) and an mt result to subclade level. Record the tool, tree version and marker counts the command stores; they matter when results disagree later.

## 3.2 Place the result on public trees

For each line, open the reference trees listed under the genetic section of `config/sources.yaml` and write what you find to `research/genetics/<line>.yaml`:

| Question | Where to look |
|---|---|
| Where does this branch sit, and how old is it (TMRCA)? | `yfull-ytree` / `yfull-mtree`, `ftdna-discover` |
| Which downstream SNPs define the next levels? | `isogg-tree`, `theytree`, `ybrowse` |
| Where were the known testers on this branch from? | YFull tester origins, FTDNA Discover maps, haplogroup project tables |
| Is the mt subclade consistent with the claimed maternal origin? | `phylotree`, `yfull-mtree` |

Write branch ages as ranges with the source and date consulted. Branch ages are statistical estimates, not record dates.

## 3.3 Use the result as a test of the tree

* **Y line:** every man on the `0-M…M` chain should share the haplogroup. A documented male-line cousin with a different haplogroup means a non-paternity event, an adoption, or a wrong link somewhere between you. Mark the affected profiles `genetics.y.status: contradicted` and queue the question.
* **mt line:** the same along `0-F…F`.
* **Surname lines without a tester:** list the living male-line descendants of each brick-wall ancestor. A Y test from one of them (with consent, arranged by the owner) is often the fastest way past the wall.

## 3.4 Know the limits

* Ancestry composition is a regional hint for where to search. It is not evidence for a particular ancestor.
* An imputed genotype file is prediction. Never use it for haplogroups.
* Deep Y resolution needs a Y sequencing test (Big Y, YSEQ, whole genome). Recommend one when the line's next step depends on it, but do not order or upload anything yourself.

## Done when

Each tested line has a placement file with haplogroup, branch age range, tester-origin notes and the projects that cover it, and every contradiction is queued.
