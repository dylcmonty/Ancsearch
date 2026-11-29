# Evidence model

## Evidence classes (`evidence_class` in the source catalog)

| Class | Examples | Weight |
|---|---|---|
| `documentary` | Census pages, certificates, registers, wills, deeds, newspapers | Primary basis for conclusions |
| `measured-genetic` | Directly assayed genotypes (23andMe/AncestryDNA raw file) | Strong for biological links and haplogroups |
| `phased-genetic` | Phased haplotypes | Derived from measured data. Good for segment work |
| `imputed-genetic` | Imputed genotypes | Prediction. Never use it alone to call a haplogroup |
| `interpreted-genetic` | Haplogroup calls, kinship estimates, shared-segment matches | Depends on the tool, its version and the reference tree |
| `imported-tree` | Ancestry/23andMe/WikiTree trees, other people's GEDCOMs | A finding aid, not proof |
| `statistical` | Ancestry composition / ethnicity estimates | Suggests regions to search. Proves nothing about individuals |
| `ai-hypothesis` | Connections proposed by an AI agent | A research lead only |
| `personal-knowledge` | Family recollection, interviews | Record who said it and when |

## Genetic status (`genetics.haplogroups.<y|mt>.status`)

| Status | Meaning |
|---|---|
| `observed` | Measured from this person's own sample |
| `inferred` | Inherited along an uninterrupted Y (father→son) or mt (mother→child) line from an observed sample |
| `compatible` | Not contradicted by the available genetic evidence |
| `contradicted` | Reliable genetic evidence conflicts with the proposed line |
| `unknown` | Not enough information |

Inferred values set an upper limit on resolution. A modern tester's terminal subclade may have formed *after* an older ancestor lived, so that ancestor carried the same haplogroup or one of its parent branches. Branch age estimates (TMRCA from YFull or FTDNA) show how far back a subclade can reasonably be applied.

## Rules

1. A haplogroup match never identifies a specific named ancestor. It can only **rule a paternal or maternal line in or out**.
2. A confident, incompatible Y or mt result between two people supposed to share a line is a *conflict* to investigate: a non-paternity event, adoption, or a tree error.
3. A DNA match supports a relationship *hypothesis*. The documentary chain still has to connect the two people.
4. Keep the genetic tree (phylogeny) separate from the family tree. Never merge them automatically.
