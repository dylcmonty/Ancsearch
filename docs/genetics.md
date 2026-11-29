# Genetic genealogy

## What the consumer exports are good for

| 23andMe export | Value | Use in Ancsearch |
|---|---|---|
| Raw data (`genome_<name>_v5_Full_*.zip`) | Very high | Measured calls (~630k markers on v5). Source for Y and mt classification, QC, inferred sex, kinship |
| Phased genotype (`phased_genome_*`, plus a `*_statistical_*` variant) | High | Haplotype-aware segment work (for example 23andMe `phasedibd`) and parental-side assignment when several relatives tested |
| Imputed genotype R6 | Moderate | Predicted markers. Never use alone for haplogroups. Often delivered empty ("no data found") |
| Ancestry composition 0.5 (`*.csv`) | Moderate | Chromosome painting (GRCh37 coordinates). Suggests regions to search, never proof |
| Family tree (`family_tree.json`) | High as a finding aid | DNA-guided placement of relatives. Imported as `imported-tree` evidence |
| DNA Relatives data (separate request) | Very high | Matches and shared segments. Request it from 23andMe if available |
| Ancestry.com tree (GEDCOM inside a ZIP) | Very high | Names, dates, places and Ancestry record links (`_APID`) |

Despite "Full" in the filename, a v5 file is a genotyping-array export, not a whole genome. It covers a limited set of Y and mt positions, which caps how deep a subclade can be called. For deep Y resolution, consider Y-SNP testing (e.g. FTDNA Big Y, YSEQ) or whole-genome sequencing.

## Commands

```bash
ancsearch import genome genome_*.zip phased*.zip *ancestry_composition*.zip --profile 0-M
ancsearch genetics summary DNA-000001     # markers, call rate, inferred sex, build
ancsearch genetics fetch-reference        # public rCRS mtDNA reference (NC_012920.1)
ancsearch genetics classify DNA-000001    # Y (males) + mt; writes results and line inferences
ancsearch lineage y 0                     # show the paternal line with haplogroup status
```

## Tools

| Tool | Purpose | Install |
|---|---|---|
| [yhaplo](https://github.com/23andMe/yhaplo) | Y-DNA haplogroup from array genotypes (ISOGG-based tree) | `pip install 'ancsearch[genetics]'` (installs from 23andMe's GitHub; not on PyPI) |
| [HaploGrep 3](https://github.com/genepi/haplogrep3) | mtDNA haplogroup (PhyloTree 17.3 / rCRS by default) | Download the release into `<workspace>/genetics/tools/` (Java 11+), or set `HAPLOGREP3_JAR` |
| [PLINK 2](https://www.cog-genomics.org/plink/2.0/), [KING](https://www.kingrelatedness.com/) | Kinship between local samples | planned |
| [phasedibd](https://github.com/23andMe/phasedibd), [IBIS](https://github.com/williamslab/ibis) | IBD segments between local samples | planned |
| bcftools / pysam | VCF conversion for other tools | planned |

## How results flow

1. The observed result is written to the tested person's profile (`status: observed`) and to `sample.yaml`, with tool and version.
2. `propagate` follows father→son links (Y) and mother→child links (mt) through existing profiles, writing `status: inferred` with `from_profile`.
3. Compare the result against reference trees (YFull, FTDNA Discover, ISOGG, PhyloTree) and haplogroup projects. See `docs/operations/` phase 3–4.

Raw genotype files are never converted to YAML or JSON and never shown to AI agents. Only derived results are.
