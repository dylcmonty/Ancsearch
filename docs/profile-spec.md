# Profile specification (YAML)

One file per address in `profiles/`. Sections are optional unless marked otherwise. Unknown keys are preserved, so add your own fields freely. **There are no parent, partner, child or sibling fields.** Those come from the filename.

```yaml
uid: P-1a2b3c4d             # permanent random id; survives renames
identity:                   # required
  name: {given: Thomas Lee, surname: Example, suffix: Jr}
  alt_names:                # spellings, maiden/married names, nicknames, transcription variants
    - {given: Tho., surname: Exampel, type: transcription, source: gedcom}
  sex: M                    # M | F | U | X
  living: false             # true | false | unknown
vitals:                     # birth | baptism | death | burial  (mapping each)
  birth:
    date: 12 MAR 1860       # GEDCOM-style or ISO; free text allowed ("abt 1860")
    place: Springfield, Example County, Exampleland
    sources: [SRC-000004]
    inferred: true          # optional: the place/date is reasoned (say how in `note`), not recorded
    note: family seat at the time; no birth record
    alternatives:           # conflicting evidence is kept, never overwritten
      - {date: 1861, from: 23andme-tree}
  burial:
    date: 3 JAN 1931
    place: Example Cemetery, Springfield, Example County, Exampleland   # cemetery name first
    coords: [39.7817, -89.6501]   # optional [lat, lon], decimal degrees (any vital may have them);
    coords_note: placed on satellite map 2026-12-01   #   set from the profile page's "Burial location" editor
events:                     # residence | occupation | education | military | immigration |
  - type: census            # naturalization | property | probate | marriage | divorce |
    date: '1880'            # census | religion | other
    place: Example Township
    value: farmer
    sources: [SRC-000042]
media:                      # optional pictures, files inside the workspace media/ folder (Picture page or findings)
  arms:                     # coat of arms / sigil: shown on this person and carried down the father's line on the Tree
    file: arms/example-of-exampleton.svg
    family: Example of Exampleton
    blazon: Azure, three fleurs-de-lis Or
    source: https://commons.wikimedia.org/wiki/File:…
    license: CC BY-SA 4.0
    credit: …
  portrait: {file: portraits/P-1a2b3c4d-thomas.jpg, source: family photo}   # used only where no arms apply
notable: "first of the name in Exampleland"   # optional: a reason string, true, {rank: 1-4, reason}, or false to hide;
                                               #   titles in the name ("… King of …", "… Earl of …") count without it
genetics:
  samples: [DNA-000001]     # only for people who were tested
  haplogroups:
    y:  {value: R-U106, status: observed, tool: yhaplo, tool_version: 2.1.x, sample: DNA-000001}
    mt: {value: H1c, status: inferred, from_profile: 0-F, sample: DNA-000002}
biography: |
  Free narrative and consolidated notes.
sources:                    # person-specific citations of catalogued sources
  - id: SRC-000042          # required: key in sources/catalog.yaml
    page: Sheet 7
    entry: line 23          # row / entry on the page
    bbox: [20, 92, 860, 44] # x, y, w, h in source pixels: highlighted by the viewer
    record_date: '1880-06-01'
    accessed: '2026-11-29'
    url: https://…          # deep link if different from the catalog URL
    transcription: "Thomas Example, Son, 19, Laborer"
    evidence: birth c.1861; residence 1880; parents' names
    status: reviewed        # unreviewed | reviewed | disputed
    notes: age differs from baptism by one year
research:
  status: documented        # hypothesis | provisional | documented | proven | disputed
  questions: [Which parish holds the 1861 baptism?]
  conflicts: [birth year 1860 vs 1861 (23andme-tree)]
  hypotheses: [Possibly the Thomas Example in the 1870 census of Example County]
  searched: [1870 and 1880 census of Example County, county marriage index 1855-1865]
  alternate_parents:        # optional: a second father or mother on record (disputed parentage, adoption,
  - role: father            #   an import that names two).  The filename still gives the recorded parents;
    address: 0-MF2S1        #   this names the other candidate, who has a profile of their own.
    status: hypothesis      # hypothesis | provisional | documented | proven | disputed
    basis: named as father in a relative's tree; no record found
  descends_from:            # optional: link the top of a line to an anchor root across a gap
  - address: 3-1            # the anchor profile this line is believed to descend from
    status: hypothesis
    gap: ~2 generations (1690-1750)
    basis: Y-DNA subclade shared with documented descendants of 3-1
    sources: [SRC-000051]
    waypoints:              # optional milestones inside the gap (not people), nearest first
    - {label: Y-DNA branch ancestor, when: c. 1650-1700, detail: common ancestor of three tested lines}
metadata:
  created: '2026-11-29'
  updated: '2026-11-29'
  imported_from: [{importer: gedcom, file: tree.ged, ref: '@I123@'}]
```

`alternate_parents` records a second candidate for a parent without choosing: the person page shows both, the Lineage and Map views offer a switch between the recorded and the alternate parent, and `research frontier` lists the ancestors of both. Importers write it when an export gives a child two fathers or two mothers.

`descends_from` is how the whole-tree view continues a direct line past a research gap: it draws a
dashed connector from the profile to `address` and carries on up that anchor's father (or mother) line.

## Source catalog (`sources/catalog.yaml`)

Shared description of each source, keyed by `SRC-NNNNNN`:

```yaml
SRC-000042:
  title: 1880 United States Federal Census, Example Township
  type: census                 # see sources.SOURCE_TYPES
  evidence_class: documentary  # see evidence-model.md
  repository: Example National Archive
  url: https://…
  file: sources/SRC-000042.jpg # optional local original (never modified)
  sha256: …
  added: '2026-11-29'
```

A census page that names six household members is one catalog entry and one file, cited by six profiles, each with its own `entry` and `bbox`.

## Status meanings

| research.status | Use when |
|---|---|
| `hypothesis` | Suggested by a tree, forum, DNA match or AI reasoning; nothing confirms it yet |
| `provisional` | Imported from an existing tree, or partly supported |
| `documented` | Key facts cite original records |
| `proven` | Meets the Genealogical Proof Standard (exhaustive search, citations, analysis, conflicts resolved, written conclusion) |
| `disputed` | Credible evidence contradicts it |

## Placeholder profiles

When the number of generations in a gap is known or closely estimated, the missing people can be
held by placeholder profiles: a name such as `Unknown <Surname>`, empty vitals,
`research.status: hypothesis`, and the reasoning in `research.hypotheses` (the first entry is shown
on the hover card). Fill the fields in as evidence turns up; if the count is still an estimate, keep
a `descends_from` link at the top of the placeholder run and say so in its `gap` text.
