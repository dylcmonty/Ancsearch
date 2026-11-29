# Phase 4 — Community and forum leverage

Goal: avoid redoing work others have done. Surname projects, haplogroup projects and old message boards often already hold reconstructed lines going back to the 1600s–1700s, along with the reasoning. Use them as **leads**, never as proof.

## 4.1 Find the communities

For each brick-wall surname, and each tested haplogroup:

| Community | What it gives you | How to find it |
|---|---|---|
| FTDNA surname projects (`ftdna-projects`) | Public Y-STR/SNP result tables grouped into lineages, often with each tester's earliest known ancestor | Search the surname on the group-project page. Note the lineage group and the administrator |
| FTDNA haplogroup projects | Subclade groupings, SNP-testing advice, sometimes a tree of genealogical clusters | Search by haplogroup or its parent clade |
| FTDNA geographic projects | Regional clusters (county, island, emigrant group) | Search the origin region |
| WikiTree DNA and surname projects (`wikitree-dna`) | Collaborative profiles with sources and DNA-confirmation flags | Search the surname plus the earliest place |
| ISOGG wiki (`isogg-wiki`) | Methodology and lists of projects and tools | Search the haplogroup or topic |
| YFull branch pages | Testers' declared origins on each branch | Open the branch from Phase 3 |
| Reddit (`reddit-genealogy`) | Help reading records, foreign scripts, DNA match interpretation | Ask without living people's details |
| RootsWeb / Genealogy.com archives (`rootsweb-boards`) | Decades of surname and county queries, transcriptions | Web search: `"<surname>" "<county>" site:rootsweb.com` or the archived boards |
| County GenWeb sites (`usgenweb`) | Local transcriptions, cemetery lists, queries | Open the county page for the place of the brick wall |

Before automating anything on these sites, check the registry entry. Most are `access: manual`: read and quote, do not scrape.

## 4.2 Extract a lead

For each useful find, fill a lead file ([template](templates/forum-lead.yaml)) in `research/leads/`:

* the URL, the date you read it, and a saved copy (catalogued as a source),
* the claimed lineage, written as a chain of people with their dates and places,
* what that claim rests on: records the author cites, Y-STR or SNP matches, or nothing,
* how it would connect to your tree, and what single record or test would confirm the connection.

## 4.3 Turn a strong lead into a hypothesis root

When a lead names an established early ancestor (for example the immigrant of a surname cluster that matches your Y result), create him as a **new root**, not as part of your tree:

```bash
ancsearch profiles new 1 --given "<given>" --surname "<surname>"
```

Set `research.status: hypothesis`, cite the lead, and build his documented descendants downward (`1-1`, `1-2`…) from records, exactly as in Phase 2. Your own line keeps climbing from `0` independently. Phase 5 joins them. A hypothesis root that never connects stays a hypothesis. That is acceptable.

## 4.4 Asking for help

Draft questions for the owner to send. Include only deceased people, dates, places and the haplogroup or STR markers the owner agreed to share. Project administrators respond best to: the earliest known ancestor with sources, the test results, and a specific question ("which lineage group does this fit?").

## Red flags

* A tree that jumps from the 1700s to nobility or a famous figure without records.
* Dates copied identically across many online trees with no source (one error replicated).
* A DNA "match" claim with no shared-cM figure or no common surname cluster.
* Lineages that rely on a single published genealogy from before 1900 with no primary records.

## Done when

Each brick-wall surname and each tested haplogroup has been checked against its projects and archives, leads are written down, and the strong ones exist as hypothesis roots.
