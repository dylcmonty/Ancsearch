# Sources

Human-readable view of [`config/sources.yaml`](config/sources.yaml), the registry agents read before contacting any source.
Columns `access` and `ai_use` are **gates**: automate a source only when access is `api`/`bulk`, ai_use is `allowed`,
and someone has recorded the date they read its terms (`terms_checked`). Everything else is worked manually by a person,
with saved copies stored in the workspace and cited.

## Tier 1: programmatic historical sources

| Source | Records | Access | AI use | Notes |
|---|---|---|---|---|
| [U.S. National Archives Catalog](https://www.archives.gov/research/catalog/help/api) | military, immigration, naturalization, federal, land | api | unverified |  |
| [1950 U.S. Census (NARA)](https://www.archives.gov/developer/1950-census) | census | bulk | unverified |  |
| [Library of Congress APIs](https://www.loc.gov/apis/) | books, manuscripts, maps, photographs | api | unverified |  |
| [Chronicling America (LOC historic newspapers)](https://www.loc.gov/collections/chronicling-america/) | newspaper, obituary | api | unverified | OCR text and page images; bulk OCR available |
| [Open Archives (openarchieven.nl)](https://www.openarchieven.nl/api/docs/?lang=en) | vital-record, church-record, notarial, population-register | api | unverified | person-level indexes; bulk data and an MCP server are advertised |
| [UK National Archives Discovery API](https://discovery.nationalarchives.gov.uk/API) | catalogue descriptions | api | unverified | searches catalogue descriptions, mostly not names inside documents |
| [Europeana](https://pro.europeana.eu/page/apis) | archival, photographs, books | api | unverified |  |
| [Digital Public Library of America](https://pro.dp.la/developers) | archival, photographs, books | api | unverified |  |
| [Riksarkivet (Swedish National Archives)](https://data.riksarkivet.se/) | church-record, census, tax | api | unverified |  |
| [Internet Archive](https://archive.org/developers/) | book, county-history, directory, family-history | api | unverified | many digitised county histories and published genealogies |
| [Reclaim the Records](https://www.reclaimtherecords.org/) | vital-record indexes | bulk | unverified |  |
| [Wikidata](https://www.wikidata.org/) | notable people, places | api | allowed | SPARQL; CC0 data |
| [WikiTree API](https://github.com/wikitree/wikitree-api) | family-tree, dna-project | api | unverified | read-only; collaborative one-world tree; profiles cite sources. Treat as imported-tree evidence. |
| [GeoNames](https://www.geonames.org/) | gazetteer | api | allowed |  |
| [USGS GNIS](https://www.usgs.gov/us-board-on-geographic-names) | gazetteer | bulk | allowed |  |
| [BLM General Land Office Records](https://glorecords.blm.gov/) | land | search-only | unverified |  |

## Tier 2: valuable, manual or pending terms review

| Source | Records | Access | AI use | Notes |
|---|---|---|---|---|
| [CensusAPI (open historical census index)](https://censusapi.org/) | census | api | unverified |  |
| [IPUMS USA](https://usa.ipums.org/) | census microdata | bulk | restricted | named full-count data needs a separate agreement |
| [HathiTrust](https://www.hathitrust.org/) | book | search-only | unverified |  |
| [Google Books API](https://developers.google.com/books) | book | api | unverified |  |
| [Statue of Liberty-Ellis Island passenger search](https://www.statueofliberty.org/discover/passenger-ship-search/) | immigration | manual | unverified |  |
| [Find a Grave](https://www.findagrave.com/) | cemetery | manual | restricted | no automated collection; save memorial pages manually |
| [BillionGraves](https://billiongraves.com/) | cemetery | manual | unverified |  |
| [GENUKI](https://www.genuki.org.uk/) | guides, parish lists | manual | unverified |  |
| [IrishGenealogy.ie](https://www.irishgenealogy.ie/) | civil, church-record | manual | unverified |  |
| [ScotlandsPeople](https://www.scotlandspeople.gov.uk/) | vital-record, census, church-record | manual | unverified |  |
| [JewishGen](https://www.jewishgen.org/) | vital-record, burial, yizkor | manual | unverified |  |
| [USGenWeb / county GenWeb sites](http://www.usgenweb.org/) | transcriptions, queries, county guides | manual | unverified |  |
| State archives and vital-records offices | vital-record, probate, court | manual | unverified |  |
| County courthouses (deeds | land, probate, court | manual | unverified |  |
| Diocesan and denominational archives | church-record | manual | unverified |  |

## Tier 3: commercial platforms (manual exports only)

| Source | Records | Access | AI use | Notes |
|---|---|---|---|---|
| [Ancestry](https://www.ancestry.com/) | all | manual | restricted | terms restrict automated collection; use your own GEDCOM export and manually saved records |
| [FamilySearch](https://www.familysearch.org/) | all | manual | restricted | developer API exists but restricts use of content with AI; search and save manually |
| [MyHeritage](https://www.myheritage.com/) | all | manual | prohibited | external AI agents prohibited; own export only |
| [Fold3](https://www.fold3.com/) | military | manual | restricted |  |
| [Newspapers.com](https://www.newspapers.com/) | newspaper | manual | restricted |  |
| [23andMe](https://www.23andme.com/) | dna, family-tree | manual | restricted | download raw data, tree, DNA Relatives from account settings |
| [GEDmatch](https://www.gedmatch.com/) | dna-matches | manual | unverified | upload only with the tested person's explicit consent |
| [FamilyTreeDNA](https://www.familytreedna.com/) | dna-matches, y-dna, mtdna | manual | unverified |  |

## Genetic references and haplogroup communities

Used in the playbook phases 3 and 4 to place haplogroups and to find lines that others have already researched.

| Resource | Kind | Notes |
|---|---|---|
| [ISOGG Y-DNA Haplogroup Tree](https://isogg.org/tree/) | y-reference |  |
| [ISOGG Wiki](https://isogg.org/wiki/) | methodology |  |
| [YFull YTree](https://www.yfull.com/tree/) | y-reference | branch ages (TMRCA), tester origins |
| [YFull MTree](https://www.yfull.com/mtree/) | mt-reference |  |
| [FamilyTreeDNA Discover](https://discover.familytreedna.com/) | y-mt-reference | haplogroup ages, migration, notable and ancient connections |
| [FamilyTreeDNA group projects](https://www.familytreedna.com/group-project) | community | surname, haplogroup and geographic projects; public Y-STR/SNP result tables and administrators who know the lines |
| [TheYtree](https://www.theytree.com/) | y-reference |  |
| [YBrowse](https://ybrowse.org/) | y-snp-annotation |  |
| [PhyloTree / HaploGrep trees](https://genepi.github.io/haplogrep-trees/) | mt-reference |  |
| [NCBI dbSNP](https://www.ncbi.nlm.nih.gov/snp/) | variant-reference |  |
| [Ensembl](https://www.ensembl.org/) | genome-reference |  |
| [1000 Genomes](https://www.internationalgenome.org/) | population-reference |  |
| [Allen Ancient DNA Resource](https://doi.org/10.7910/DVN/FFIDCW) | ancient-dna | population context only; does not identify named ancestors |
| [WikiTree DNA and surname projects](https://www.wikitree.com/wiki/Project:DNA) | community |  |
| [Reddit genealogy communities (r/Genealogy, r/23andme, r/AncestryDNA)](https://www.reddit.com/r/Genealogy/) | community | ask without living people's details |
| [RootsWeb / Genealogy.com archived message boards and mailing lists](https://www.rootsweb.com/) | community-archive | decades of surname and county queries; search via web search |
| [DNA Painter](https://dnapainter.com/) | tool | chromosome mapping, Shared cM Project tool |

Adding a source: add an entry to `config/sources.yaml` (with the terms page you read and the date), then regenerate this table.
