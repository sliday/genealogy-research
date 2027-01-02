# United States, Canada and Mexico

Reviewed: 2026-12-01. Recheck links, coverage and access before use.

An index covers only part of the books. On a miss, check its coverage for the parish, event and year. Then browse the register. [No book online?](worldwide-sources.md#no-book-online) Record what you checked: service, parish, event, years and spellings. Use each service by hand unless [source access](source-access-catalog.md) lists an API or export. For search steps and services without a border, see [worldwide sources](worldwide-sources.md).

**Tell the user:** an index entry and the register it comes from are one source, not two.

Search the state, province or territory first. Use the directories below to reach each county.

## United States

| Service | Local scope and records | Access and evidence use |
|---|---|---|
| **NARA state archives directory** — https://www.archives.gov/research/alic/reference/state-archives.html | Routes to US state archives | Start here for state vital, probate, land, court, prison and military records. |
| **USGenWeb state/county projects** — https://www.usgenweb.org/ | Volunteer county pages, cemetery, church, tax and local transcriptions | Leads/derivative; verify official/local source. |
| **Reclaim the Records** — https://www.reclaimtherecords.org/ | Acquired US vital and government indexes/datasets | Public datasets; preserve provenance and seek certificates/images. |
| **New York State Archives** — https://digitalcollections.archives.nysed.gov/ | State government, military, institutional and selected vital/local records | Official digital collection/manual. |
| **NYC Historical Vital Records** — https://a860-historicalvitalrecords.nyc.gov/ | Digitized New York City birth, marriage and death certificates by borough and certificate number | Official/free/manual downloads. Cite borough, event, certificate number and image. |
| **NYC name indexes to those certificates** — births https://data.cityofnewyork.us/d/5gq7-rgmv ; deaths https://data.cityofnewyork.us/d/797j-9xvg ; marriages https://data.cityofnewyork.us/d/j62e-7maa | Name, borough, date and certificate number: births 1855–1909, deaths 1862–1948 with age, marriages 1866–1937. Digitized certificates only | Official/free, no account. API: `https://data.cityofnewyork.us/resource/5gq7-rgmv.json?$where=upper(last_name)='BOGART' AND year='1899'` (URL-encode it). Without `upper()`, `BOGART` gives zero rows and no error, because the index holds `Bogart`. Bride and groom have a row each: search the same number, borough and year for the partner. The marriage `soundex` often belongs to another name, so do not search by it. An index row is a lead; read the certificate image. |
| **Missouri Digital Heritage** — https://www.sos.mo.gov/mdh/ | Death certificates, military, naturalization, land and local collections | Official state portal; inspect document image. |
| **Illinois State Archives databases** — https://www.ilsos.gov/departments/archives/databases.html | State/county marriage, death, military, land, probate and local-government indexes | Official/manual finding aids; request or inspect the underlying record. |
| **Michiganology vital records** — https://michiganology.org/vital-records/ | Michigan historical death certificates and related state records | Official state archive portal; cite certificate/image and registration details. |
| **Washington State Digital Archives** — https://digitalarchives.wa.gov/ | Birth, marriage, death, naturalization, census and government records | Official searchable state archive. |
| **Minnesota People Records Search** — https://www.mnhs.org/search/people | Minnesota births, deaths, state censuses, veterans' graves and First World War records | Official society/state partner index and images where available. |
| **Library of Virginia Chancery Records Index** — https://www.lva.virginia.gov/chancery/ | Virginia county/city chancery causes, many with digitized case files | Official index/images; case packets can establish kinship indirectly. Cite locality, case and image. |
| **BLM General Land Office Records** — https://glorecords.blm.gov/ | US federal land patents, survey plats and tract books | Official/manual images/data; useful for residence, associates and property identity, not direct kinship unless stated. |
| **California Digital Newspaper Collection** — https://cdnc.ucr.edu/ | California historical newspapers | OCR/manual; verify page. |
| **Ellis Island** — heritage.statueofliberty.org | Immigration records (1892–1957) | Free |
| **Pre-Ellis Island arrivals (1820–1891)** — familysearch.org / heritage.statueofliberty.org / archives.gov | New York passenger lists: indexes and images. castlegarden.org holds an index without images and was offline for months in 2026; try it, but do not depend on it | Free |
| **Fold3** — fold3.com | Military records | Subscription |
| **Newspapers.com** — newspapers.com | Historical newspapers | Subscription |
| **SSDI** — familysearch.org | Social Security Death Index | Free |
| **Social Security NUMIDENT** — https://aad.archives.gov/aad/series-description.jsp?s=5057 | Applications and claims, 1936–2007, can give birthplace and parents. The separate death files, like the SSDI, do not | Free/by hand; the site blocks scripts. See [the search steps](#find-an-immigrants-birthplace). |
| **Ship passenger data 1820–1912** — https://aad.archives.gov/aad/series-description.jsp?s=5218 | 11.2 million arrivals, by nationality group | Free/by hand index; find the list image. |
| **NARA** — archives.gov | National Archives (censuses, military, naturalization) | Free/visit |

For Black families, including the step before 1870, use [African American research](african-american-research.md).

**Tips:**
- Federal census every 10 years (1790–1950 public). 1890 census mostly destroyed by fire
- The censuses from 1790 to 1840 name [only the head of the household](https://www.archives.gov/research/census/about) and count the others by age group. A miss for a wife or child is then no evidence. From 1850 all household members are listed; in 1850 and 1860 this means free people. The forms of 1850 to 1870 state no relationship, so a shared house does not prove a parent. The [1880 form](https://www.census.gov/programs-surveys/decennial-census/technical-documentation/questionnaires.1880_Census.html) states it. For enslaved people, use [African American research](african-american-research.md)
- The 1900 and 1910 forms count each mother's children. See [children counted in a census](research-strategy-and-citations.md#children-counted-in-a-census)
- Immigration: passenger lists, naturalization records, alien registration
- State vital records: varies by state (some from 1600s, most from late 1800s)

### Find an immigrant's birthplace

1. Search the NUMIDENT **application** and **claim** files. The files are split by surname, and one person can have several entries. Try married, maiden and changed names.
2. A miss proves nothing. Entries are missing, most deaths before 1962 are thin, and many deaths reported by states are left out. A missing death is no proof that the person lives.
3. Ask the Social Security Administration for a copy of the original application, form SS-5. It shows what the person wrote. The copy can come with the parents' names blacked out. Send proof of each parent's death with the request, such as a death certificate or an obituary. In [a case of 2016](https://www.archives.gov/files/ogis/assets/2016-03-24-final-letter-201600396.pdf) the agency also gave the names if the parents were born over 120 years ago or the applicant was at least 100. Check the current rule. If a name is hidden, appeal with the proof.
4. Compare the birthplace with a church book, naturalization file or passenger list from the time.

**“A clerk at Ellis Island changed our name.”** Treat this family story as a lead. [US immigration historians](https://www.uscis.gov/records/genealogy/genealogy-notebook/immigrant-name-changes) seldom find support for it: the passenger list was made abroad, from the sale of the ticket on, and the inspector worked from that list. A ticket clerk or a later copyist could still misspell a name, and many immigrants changed theirs after arrival. Search the list under the old spelling first. Then put the naturalization file, censuses and family records in date order to see when the new name begins. Naturalization papers had to record a change only from 1906.

## Canada

| Service | Local scope and records | Access and evidence use |
|---|---|---|
| **Library and Archives Canada Collection Search** — https://recherche-collection-search.bac-lac.gc.ca/eng/ | Federal census, immigration, military, land and archival records | Official/manual; cite MIKAN/item. |
| **Library and Archives Canada census search** — https://recherche-collection-search.bac-lac.gc.ca/eng/census/index | Censuses from 1825 to 1931 by name. [National censuses](https://www.canada.ca/en/library-archives/collection/research-help/genealogy-family-history/censuses/general-guide.html) run from 1871; 1931 is the newest open one (checked 2027-01-01), because each opens after 92 years. Newfoundland was apart: its censuses of 1921, 1935 and 1945 are at [The Rooms](https://therooms.ca/) | Official/manual. A later Canadian census is closed, so a miss there is no evidence. Before 1851, and in Nova Scotia until 1861, only heads of households are named. On [some pages of 1931](https://www.canada.ca/en/library-archives/collection/research-help/genealogy-family-history/censuses/dominion-canada/1931.html) the names are cut off. |
| **LAC provincial, territorial, and religious archive links** — https://www.canada.ca/en/library-archives/collection/research-help/genealogy-family-history/links.html (verify; page did not respond on 2026-09-01) | Current official routing page for provincial/territorial archives and civil/church record custodians | Search province for vital, land, probate and local-government records. |
| **BAnQ Advitam / collections (Québec)** — https://advitam.banq.qc.ca/ | Québec civil/notarial, census, land, judicial and archival descriptions | Official/manual; French query terms and notarial districts matter. |
| **Archives of Ontario: births, marriages and deaths** — https://www.archives.gov.on.ca/topic/birth-marriage-and-death/ | Ontario registrations since 1869: births to 1920, marriages to 1945, deaths to 1955 (checked 2027-01-01). Later ones are with the Ontario Registrar General: order through ServiceOntario | Images: FamilySearch, free account, births to 1912, marriages to 1927, deaths to 1937; Ancestry, births to 1919, marriages to 1943, deaths to 1953. |
| **Royal BC Museum genealogy search** — https://genealogy.royalbcmuseum.bc.ca/ | British Columbia historical birth, marriage, death, colonial marriage and baptism indexes | Official/manual. Order or inspect the registration where available. |
| **Provincial Archives of New Brunswick databases** — https://archives.gnb.ca/Search/ | Vital, land, immigration, newspapers and government databases | Official/free/manual. |
| **Nova Scotia Historical Vital Statistics** — https://archives.novascotia.ca/vital-statistics | Searchable births, marriages and deaths linked to digitized records. [Births and deaths](https://archives.novascotia.ca/vital-statistics/background/) were registered from 1864 to 1877, with gaps, and again from 1 October 1908. Only the City of Halifax has death registers for 1890 to 1908. Marriages run on from 1864 | Official/free/manual images. A miss for a birth between 1877 and 1908 is no evidence against the birth. Try delayed registrations, church books and the census. |
| **Manitoba Vital Statistics Genealogy Search** — https://vitalstats.gov.mb.ca/Query.php | Historical births, marriages and deaths outside statutory privacy windows | Official/free index; order the fuller registration. |
| **Saskatchewan Genealogy Index / Provincial Archives of Alberta** — https://www.ehealthsask.ca/residents/genealogy/Pages/default.aspx ; https://www.provincialarchives.alberta.ca/how-to/search-your-genealogy | Provincial historical vital indexes and Alberta genealogy/archive guidance | Official provincial resources/manual; coverage and statutory cutoffs differ. |
| **Canadiana / Héritage** — canadiana.ca / heritage.canadiana.ca | Digitized publications and LAC archival microfilm | Free |
| **Ancestry.ca** — ancestry.ca | Canadian records | Subscription |

## Mexico

| Service | Local scope and records | Access and evidence use |
|---|---|---|
| **Archivo General de la Nación México** — https://www.gob.mx/agn | Mexican national archival guidance and collections | Official catalog/request; state and diocesan archives hold most vital records. |

FamilySearch holds many Mexican church and civil registers. See [South America](south-america-sources.md#search-well) for Spanish search words and two-surname rules.

## Search pattern

**North American query pattern:** `[state/province] archives genealogy`, `[county]
probate index`, `[state] death certificates`, `[town] city directory`, `[religion]
archives [diocese/synod]`, plus the record creator's official terminology.
