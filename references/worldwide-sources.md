# Worldwide sources

Reviewed: 2026-12-01. Recheck links, coverage and access before use. For permission to automate a service, see [source access](source-access-catalog.md).

## Contents

- [Guides by region](#guides-by-region)
- [How to search](#how-to-search)
- [Native-language query construction](#native-language-query-construction)
- [Services for many countries](#services-for-many-countries)
- [Jewish records](#jewish-records)
- [DNA](#dna)
- [Sparse-online jurisdictions](#sparse-online-jurisdictions)

## Guides by region

Open the guide for the place of the event. Open a second one only if the family crossed a border or the first guide sends you there for these records.

| Region | Guide |
|---|---|
| Poland and the former Polish lands | [Poland](poland-sources.md) |
| Germany, Austria, German-speaking Switzerland | [Germany and Austria](germany-austria-sources.md) |
| France, Belgium, Luxembourg, Netherlands, Switzerland | [France and neighbors](france-benelux-switzerland-sources.md) |
| Italy, Spain | [Southern Europe](italy-spain-portugal-sources.md) |
| Portugal | [Portuguese parish books](portugal-parish-records.md), then [other services](italy-spain-portugal-sources.md) |
| Sweden, Norway, Denmark, Finland, Iceland, Estonia, Latvia, Lithuania | [Nordic and Baltic](nordic-baltic-sources.md) |
| Czechia, Slovakia, Hungary, Romania, the Balkans, Greece, Cyprus, Turkey | [Central and Southeast Europe](central-southeast-europe-sources.md) |
| Russia, Ukraine, Belarus, Moldova, Caucasus, Central Asia | [Former USSR](ex-ussr-sources-and-regions.md) |
| England, Wales, Scotland, Ireland, Isle of Man, Channel Islands | [UK and Ireland](uk-ireland-local-sources.md) |
| United States, Canada, Mexico | [North America](north-america-sources.md), [African American](african-american-research.md) |
| Australia, New Zealand | [Australia and New Zealand](australia-new-zealand-sources.md) |
| Other continents | [South America](south-america-sources.md), [Africa](africa-sources.md), [Asia](asia-sources.md) |

## How to search

1. Resolve the event-year jurisdiction before choosing a database.
2. Search the national catalog, then the state/province/department archive, diocese,
   municipality, and local indexing project.
3. Search in the current local language, the record language, and any former ruling
   language or script.
4. Record literal place/name text before transliteration or normalization.
5. Check collection coverage before treating zero hits as negative evidence.
6. Use indexes to locate records; cite and inspect the image, certificate, or archive
   unit whenever available.
7. Assume **manual** access unless the service documents an API, bulk export, OAI-PMH,
   IIIF, SRU, or other machine interface.

### European name indexes and register scans

For a Geneteka-style search, start with the guide for the region. A **name index**
searches transcribed entries. A **register browser** finds books by place,
denomination, record type, and year; an **archive catalog** finds described units.

### No book online

The book can be offline, closed or lost. [Find out which](search-validation-and-continuity.md#check-for-record-gaps) before you count a miss. Then try a second copy of the register, or ask the archive. For an event of the last 100 years or so, first see [too recent to be online](#too-recent-to-be-online).

### Too recent to be online

Many countries close recent civil records by law. Such a record is closed, not missing.

1. Work out the opening year: the year of the event plus the closure period. Some laws count from the last entry of the book or from its closing, so the year can be later. The guides for [Poland](poland-sources.md), [Germany](germany-austria-sources.md), [France, Belgium and the Netherlands](france-benelux-switzerland-sources.md), [Norway](nordic-baltic-sources.md), [Czechia and Hungary](central-southeast-europe-sources.md), [Ukraine](ex-ussr-sources-and-regions.md), [Ireland and Northern Ireland](uk-ireland-local-sources.md), and [New Zealand, Victoria and Queensland](australia-new-zealand-sources.md) give the periods. Scans can come online later than that.
2. Log the search as `blocked`, not `not-found`, with the opening year as the next step.
3. Ask the registry office that made the record. Many offices give a copy to a child or grandchild before the period ends. Ask which proof of kinship they need.
4. Try the death or marriage record too. It often opens before the birth, and it can name the parents.

## Native-language query construction

Build queries from five components:

`[record type] + [name variant] + [place/parish] + [year/range] + [archive term]`

Run all relevant scripts and historical terms. Examples:

- Polish/Russian partition: `akt urodzenia`, `księga metrykalna`, `urodzonych`,
  `метрическая книга`, `о родившихся`, parish name in Polish and Cyrillic.
- French: `état civil`, `naissances`, `mariages`, `décès`, `registres paroissiaux`,
  `tables décennales`, commune and department.
- German: `Standesamt`, `Geburtsregister`, `Heiratsregister`, `Sterberegister`,
  `Kirchenbuch`, historical Kreis and confession.

Never replace a literal form with the translated form. Store all three when needed:

```yaml
literal: "Иван Кулеш"
transliteration: "Ivan Kulesh"
normalized: "Jan Kulesza"
normalization_status: hypothesis
```

## Services for many countries

| Service | URL | What it contains | Access |
|---------|-----|-----------------|--------|
| FamilySearch | familysearch.org | Largest free base: vitals, censuses, immigration, military | Free (registration) |
| Ancestry | ancestry.com | Censuses, immigration, military, newspapers | Subscription |
| MyHeritage | myheritage.com | Records, DNA tests, Smart Matches | Subscription |
| YourRoots | yourroots.com | US census record index with page images, public tree profiles, GEDCOM map, FamilySearch-connected genealogy hints, AI research, DNA matching | Free/premium; manual account. Terms ban bots and AI agents: ask the user to search. |
| Geneanet | geneanet.org | European genealogy, user-submitted trees | Free/subscription |
| FindAGrave | findagrave.com | Cemetery records worldwide | Free |
| BillionGraves | billiongraves.com | GPS-tagged headstone photos | Free/subscription |
| WikiTree | wikitree.com | Collaborative single world tree | Free |
| Geni | geni.com | World family tree, collaborative | Free/subscription |

## Jewish records

| Service | URL | What it contains | Access |
|---------|-----|-----------------|--------|
| JRI-Poland | jri-poland.org | Jewish Records Indexing — Poland | Free |
| Yad Vashem | yadvashem.org | Holocaust victims database | Free |
| JewishGen | jewishgen.org | Jewish genealogy databases worldwide | Free (registration) |
| YIVO | yivo.org | Yiddish cultural/genealogical archives | Visit/mail |
| Gesher Galicia | geshergalicia.org | Galician Jewish records | Free/subscription |

## DNA

| Service | URL | What it offers |
|---------|-----|---------------|
| AncestryDNA | ancestry.com/dna | Largest database, ethnicity + matches |
| 23andMe | 23andme.com | Health + ancestry, smaller match DB |
| MyHeritage DNA | myheritage.com/dna | Good European coverage. Needs its own test: it [no longer takes DNA files](https://www.myheritage.com/help/en/articles/12852724-why-can-t-i-upload-my-dna-data-file) from other companies (seen 2027-01-01) |
| FamilyTreeDNA | familytreedna.com | Y-DNA, mtDNA, autosomal |
| GEDmatch | gedmatch.com | Free comparison tool (upload from any service) |
| DNAPainter | dnapainter.com | Chromosome mapping tool |

**Tips:**
- Start with AncestryDNA (largest database) or MyHeritage (best for European roots, own kit needed)
- GEDmatch compares kits from different companies. Upload raw DNA only after the tested person agrees to that site and its terms (see [DNA rules](evidence-and-identity-protocol.md#7-dna-evidence-protocol))
- Y-DNA traces paternal line; mtDNA traces maternal line; autosomal covers all ancestors (fades after ~6 generations)

## Sparse-online jurisdictions

In some countries, online name-level data is genuinely limited. Do not fill the gap
with unsourced trees. Use:

1. national and regional archive catalogs;
2. civil-registry certificate procedures;
3. diocesan/parish/community archive contacts;
4. published fonds inventories and local archival guides;
5. FamilySearch catalog film/image availability;
6. local historical/genealogical societies;
7. a bounded archive request listing place, denomination, event type and years.

This is often the correct workflow for Belarus, much of the Balkans, Greece, Cyprus,
Turkey/Ottoman material, parts of Latin America, and jurisdictions with strict living-
person or civil-register access rules.
