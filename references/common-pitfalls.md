# Common Pitfalls in Genealogy Research

Reviewed: 2026-12-01.

## Table of Contents
- [Document and Record Issues](#document-and-record-issues)
- [Database and Indexing Issues](#database-and-indexing-issues)
- [Geographic and Jurisdictional Issues](#geographic-and-jurisdictional-issues)
- [Calendar and Dating Issues](#calendar-and-dating-issues)
- [Identity Confusion](#identity-confusion)
- [Research Process Mistakes](#research-process-mistakes)

---

## Document and Record Issues

### Damaged or Illegible Scans
- 19th-century books often damaged by mold, water, fire, insects
- Multiple experts may give different readings of the same word
- **Guideline:** Rank readings: register image inspected by a human, then an indexer who worked from the original, then AI/OCR reading of a scan. If readings disagree, mark each reading Possible and the value Unresolved. Say what would decide between them

### Language Switches in Records
- Same parish may switch languages across time periods:
  - Kingdom of Poland: civil acts in Polish 1808–1867, then in Russian from 1868. The church's own registers stay in Latin. Grodno and Białystok followed other dates (see [Poland](poland-sources.md#tips))
  - Prussian partition: Catholic books mostly in Latin, Protestant books in German, and civil registers in German from October 1874
  - Latin → Polish (after 1918 independence)
- A single record may mix languages (Latin template, local-language names)

### Margin Notes and Corrections
- Later additions (marriage notes on birth records, death dates) may be in different handwriting
- Cross-references ("see act #X") are extremely valuable — always follow them
- Corrections may indicate errors in the original entry
- **Administrative marginalia ("issued" / "re-issued" / *выслано* / *повторно*):** Record as a separate administrative claim—do **not** assume the subject was alive on that date, who requested the extract, or how the requester was related

### Visual Reading, Gutter Loss, and Folio vs. Frame Confusion
- Never confuse archive folio (`л.`), printed page, PDF page, viewer frame, and image filename (`2515.jpg` ≠ folio 2515). To cite a folio, tell the user to read the leaf number on the page and to check the target frame and the file's title page.
- Always map columns and rows before reading handwriting; distinguish blank cells, illegible ink, and ditto marks (`то же`, `idem`) strictly within their own column
- Check high-resolution crops from originals rather than downscaled full-page thumbnails; never use AI generative upscaling as evidence of strokes
- Reconstructing a gutter-obscured surname from another record must be explicitly separated from visible text in the transcription
- Full protocol: [unindexed-scans-and-paleography.md](unindexed-scans-and-paleography.md)

### Missing Pages
- Pages torn, cut, or missing from bound volumes
- Page numbering gaps indicate missing content
- Microfilm may skip pages if the operator missed them

---

## Database and Indexing Issues

### Indexing Gaps
- **Most critical pitfall.** Online databases rarely cover 100% of years for any parish
- Typical pattern: indexed 1808–1844, then 1851, then 1862 — the years in between are unindexed
- **Always check date coverage** before concluding "not found"
- Solution: find original scans (Skanoteka, Szukaj w Archiwach, FamilySearch microfilms) and browse manually

### Discovery Result Mistaken for Evidence
- Search hints, user trees, indexes, OCR, and AI transcriptions identify candidates; they do not by themselves prove identity or relationship
- Preserve the provider's record ID and collection metadata, then inspect the underlying image or archival record when available
- Attach the citation to the exact GEDCOM assertion it supports, not merely to the person
- A site's match grade, reliability letter, or researcher count is the site's suggestion, not evidence
- One public tree profile often states the same claim several times (summary, biography, FAQ, timeline, embedded page metadata); these are one tree, one `independence_group`
- Check what a profile's "source" link opens: a collection title, a located entry in that collection, or a record image. Only a located entry or an image you read supports a claim, and only the claim it names
- When a profile summary and its full family list disagree (one spouse vs. two), report both as tree claims and check whether the relative's own profile lists the reciprocal link

### Undocumented Endpoint Mistaken for Permission
- A JSON request visible in browser developer tools is not automatically a supported public API
- Prefer official APIs, exports, bulk datasets, IIIF, OAI-PMH, SRU, and OpenSearch
- Do not bypass login, CAPTCHA, paywalls, rate limits, robots controls, or provider restrictions
- For subscription/manual-only services, use the user's browser or official download and analyze the artifact locally

### Indexer Errors
- Volunteer indexers make mistakes: wrong names, transposed digits, misread letters
- **Never trust an index as the final source** — always verify against the scan when available
- Common index errors: confusing similar letters (s/f in old handwriting), wrong year, wrong act number

### Duplicate Entries
- Same record may appear in multiple databases with conflicting data
- Church copy and civil copy of the same event may differ
- Always cite which specific copy you used

### Search Limitations
- Many databases don't support fuzzy/wildcard search
- Diacritical marks: searching "Łukasiuk" won't find "Lukasiuk" in some systems
- **Tip:** Search with and without diacritics, try multiple spelling variants
- A capped results page (*"50 shown, more available"*) is not a total count; narrow the query or page through before stating coverage
- Relax one filter at a time (exact match, year range, place) and log the filter set that produced the hit, so the search can be repeated
- **False-empty technical traps:** Unloaded JS/SPA tables (headers with 0 rows or temporary `0` counters), URL filters not applied by the form, `windows-1251`/legacy HTML decoded as UTF-8 (producing the replacement character U+FFFD, shown as `�`, and false zero hits), pagination landing on the last page, and blurred/paywalled placeholder stubs in the DOM—never log these as negative evidence (see [search-validation-and-continuity.md](search-validation-and-continuity.md))

### Source Dependence & Copy-Chain Inflation
- Two URLs or two databases do **not** equal two independent confirmations: indexes, mirrors (e.g., *Open List* / *Memo.ru* / *Bessmertny Barak*), newspaper reprints, user trees copying an index, and multiple readings of the same scan share **one `independence_group`**
- A marriage act that copies a birth date from an attached birth certificate is independent for the marriage, not for the birth date
- Full independence rules: [evidence-and-identity-protocol.md](evidence-and-identity-protocol.md)

---

## Geographic and Jurisdictional Issues

### Parish vs. Civil Registration
- Church parish boundaries ≠ civil administrative boundaries
- A village may belong to one parish but a different gmina/volost
- After a church closes, the village may be reassigned to a distant parish

### Church Closures and Reassignments
- Political events cause mass parish closures:
  - Poland 1867: Russian authorities closed many Catholic parishes after January Uprising
  - German Kulturkampf (1870s): affected Catholic parishes in Prussian partition
- Families then registered in neighboring parish — search 15 km radius
- The "wrong" parish may become the right one for a specific time period

### Border Changes
- Borders in Central/Eastern Europe shifted dramatically:
  - Partitions of Poland (1772, 1793, 1795)
  - Napoleon's Duchy of Warsaw (1807–1815)
  - Congress Poland under Russia (1815–1918)
  - Interwar period (1918–1939)
  - WWII occupation and post-war shifts
- Same village may have Polish, Russian, German, and Austrian records depending on period
- **Always determine which jurisdiction the village was in for the specific year**

### Place Name Changes
- Villages renamed across regimes: Polish → Russian → German → Polish again
- Mergers: small villages absorbed into larger ones
- Transliteration variations: Dziadkowice → Дзядковице → Dziadkowize
- **Use historical gazetteers** (Słownik Geograficzny Królestwa Polskiego, Volostnoj Atlas) to map old names to modern ones

### Multiple Places with Same Name
- "Korzeniówka" may exist in 5+ locations — verify the correct one by checking parish/powiat/gubernia
- Cross-reference with surrounding village names mentioned in documents

---

## Calendar and Dating Issues

### Julian vs. Gregorian Calendar
- Russia used Julian calendar until **February 14, 1918** (= Feb 1 Julian)
- Days to add to a Julian date: +10 until February 1700, +11 from 1 March 1700, +12 from 1 March 1800, +13 from 1 March 1900. The change comes on 1 March of the Julian year, not on 1 January
- Sweden and Finland had their own calendar [from 1 March 1700 to 30 February 1712](https://webspace.science.uu.nl/~gent0113/easter/easter_text3c.htm), one day ahead of the Julian one: add +10, not +11. The date 30 February 1712 is real. Then they used Julian dates (+11) until they took the Gregorian calendar in 1753
- Example: 20 January 1900 Julian is 1 February 1900 Gregorian (+12)
- First guess only: Julian for church registers in the Russian Empire, Gregorian for civil and Roman Catholic registers in the Habsburg lands. Greek Catholic and Orthodox books in Habsburg lands can differ, and civil registers in Russian Poland often give both dates
- Confirm the calendar in the register's header or a double date. The empire alone does not settle it. See the notes for [Galicia and Bukovina](ex-ussr-sources-and-regions.md#4-habsburg-galicia--bukovina)
- **When converting, note which calendar in your records**

### English year from 25 March
- In England and Wales the legal year began on 25 March [through 1751](https://www.legislation.gov.uk/apgb/Geo2/24/23). A date from 1 January to 24 March can carry the year before ours
- Keep the year as written and add both: 10 February 1720 becomes 10 February 1720/21. Some clerks already began the year in January, so check the order of the entries
- Expect the same in Ireland, but we have not checked it in an Irish source. Scotland differed: its year already began on 1 January
- Dates from 25 March to 31 December, and dates from 1752 on, need no note

### Months written with numbers
- `7ber`, `8ber`, `9ber` and `10ber` or `Xber` are September, October, November and December, not July to October. So are forms such as `7bris` and `7bro` ([Brigham Young University handout](https://familyhistory.lib.byu.edu/0000018f-c0fb-d70f-a3df-caffc8610000/belgium-church-records-latin-handout-liz-hutchison-19-aug-2022-pdf)). A plain number, as in `5/7`, is a different case: there 7 can be July

### Hebrew Calendar
- Jewish records may use Hebrew calendar dates
- Conversion tools: hebcal.com
- Year 5700 (Hebrew) ≈ 1939/1940 CE

### French Republican Calendar
- Used 1793–1805 in France and occupied territories
- Month order: Vendémiaire, Brumaire, Frimaire, Nivôse, Pluviôse, Ventôse, Germinal, Floréal, Prairial, Messidor, Thermidor, Fructidor. Each has 30 days. Five or six extra days end the year
- Year I began on 22 September 1792. Year N runs from September of 1791 + N to September of 1792 + N. The first day falls on 22, 23 or 24 September. The calendar ended on 1 January 1806
- Vendémiaire to early Nivôse (about day 10) fall in the first of the two years, and the rest in the second. So 15 Vendémiaire an VII is 6 October 1798, and 15 Pluviôse an VII is 3 February 1799. For the exact day, use the [French Senate's table](https://www.senat.fr/connaitre-le-senat/lhistoire-du-senat/dossiers-dhistoire/le-senat-conservateur/tableau-de-concordance-entre-les-calendriers-republicain-et-gregorien.html). Keep the date as written beside yours

### Estimated Dates
- Ages in documents are often approximate (± 2–5 years common)
- "Age 60" in a death record from 1909 gives a birth in 1848–1849. Search 1846–1851, because stated ages drift. See the [birth year table](dating-estimation-and-kin-terms.md)
- Cross-reference multiple documents to narrow birth year range (estimation windows, feast-day dating, and letter numerals: [dating-estimation-and-kin-terms.md](dating-estimation-and-kin-terms.md))
- **Birth vs. Baptism vs. Name Day vs. Registration Date:** A later document's "birth date" may actually reflect baptism, saint's name day (*именины*), or delayed civil registration. Keep event date, baptism date, and registration date separate; verify `DD/MM` vs. `MM/DD` on international/wartime forms before normalizing
- **Falsified Soviet death certificates (1955 KGB directive):** Soviet ZAGS death certificates issued for relatives arrested and executed extrajudicially often carry fabricated death dates (within 10 years of arrest) and invented causes of death—verify against investigative/rehabilitation files (see [ex-ussr-sources-and-regions.md](ex-ussr-sources-and-regions.md))
- **Messaging-export photo dates:** Dates on files exported from Telegram/WhatsApp reflect forwarding or export time, not when the historical photograph was taken

### Military & Repression Record Pitfalls
- **OBD Memorial default filters:** Basic search often omits *Books of Memory* and draft/transit/personnel lists—use Advanced Search even for relatives remembered as civilians or *Trudarmiya* workers
- **Reverse side of WWII award sheets (*наградные листы*):** Final approvals, downgrades, and order numbers appear on the back; check both sides
- **Long-service awards (1944–1957):** Medals like *For Battle Merit*, *Red Star*, *Red Banner*, and *Lenin* were also awarded for 10/15/20/25 years of service—verify the decree title before treating them as combat awards
- **Church dedication ≠ village name:** *"Metric book of St. Dmitriy Church"* may name the saint's dedication in a different village, not a village named Dmitriyevka

---

## Identity Confusion

### Same Name, Different Person
- Common names (Jan Kowalski, Ivan Petrov) appear repeatedly in the same parish
- **Distinguish by:** parents' names, spouse name, age, village, witnesses
- Build a cluster of evidence, not a single record

### Different Name, Same Person
- See [naming-conventions.md](naming-conventions.md) for full details
- One person may appear under maiden name, married name, widow's name, nickname
- Spelling variants across documents make the same person look like different people

### Godparents and Witnesses ≠ Relatives (Usually)
- Godparents were often neighbors or friends, not necessarily blood relatives
- BUT patterns emerge: if the same person appears as godparent for all children, they're likely close family
- Witnesses at marriages often are relatives — note their surnames

### Children of Multiple Marriages
- Widowers/widows frequently remarried
- Children from first and second marriages share a father (or mother) but not the other parent
- In records: "first wife" (priore matrimonio) vs. "second wife" — track carefully

---

## Research Process Mistakes

### Confirmation Bias
- Wanting to find a connection makes you see connections that aren't there
- **Every identification must have evidence.** "Same first name in same village" is not proof — it's a hypothesis
- Always consider: could this be a different person?

### Automated Same-Person Merges
- A name/date similarity score can rank candidates but cannot prove identity
- Require correlation across place, chronology, relatives/associates, occupation/address/religion, and record identifiers
- Treat incompatible parents/spouses, impossible chronology, or irreconcilable simultaneous residences as hard contradictions
- Present merges, relationship changes, and deletions as reviewable patches before editing the GEDCOM

### Ignoring Negative Evidence
- "Not found" is not nothing — it's data that eliminates possibilities
- Document every zero-result search: database, collection, parameters, date range, place, denomination, variants, and coverage
- Treat the result as negative evidence only if the person should have appeared and the relevant records are substantially complete and searchable
- Otherwise label it "not indexed," "not online," "coverage unknown," or "not searched"

### Single-Source Reliance
- One index entry is a lead, not a conclusion
- "Proven" needs two independent chains with a direct record, or a rigorous indirect proof in writing. It also needs reasonably exhaustive research, complete citations and resolved conflicts. Many copies of one record are still one chain. See the [status table](evidence-and-identity-protocol.md)
- Even original documents can contain errors (scribe mistakes, informant inaccuracies); evaluate each information item and informant
- Multiple databases may repeat the same underlying record and are not independent corroboration

### Weak or Non-Durable Citations
- A homepage, search-results URL, or screenshot without context is not enough
- Capture repository, collection/fonds/series, unit or volume, page/act/certificate/image, stable record ID, URL, and access date
- Cite what you consulted: an index hit is an index entry `citing` the register, never the register itself (layers and templates in [research-strategy-and-citations.md](research-strategy-and-citations.md#5-citations))
- Save raw API responses and full images before cropping or normalizing; preserve rights/access notes
- Put literal transcription, translation, normalized values, and interpretation in separate fields or notes

### Privacy Leakage
- Do not upload a GEDCOM containing living people to a third party without authorization
- Do not embed API keys, cookies, signed URLs, raw DNA, match identities, contact details, or private correspondence in GEDCOM notes
- Respect provider privacy controls and record closure periods even when a URL is technically reachable

### Not Checking All Record Types
For each time period, check:
- Birth/baptism records
- Marriage records (contain parents' names — often the most informative)
- Death records (contain age, spouse, sometimes parents)
- Census/revision lists
- Confessional lists (annual parish census in Russian Empire)
- Military records
- Immigration/emigration records
- Land records / tax rolls

### Not Working Backwards
- Always work from known to unknown — from yourself backward in time
- Jumping ahead ("I know my ancestor came from village X in 1700") without proving each generation leads to wrong-line errors
- Each generation link must have evidence

### Overreliance on Family Oral History
- Family stories preserve core truths but garble details
- "Grandma came from Germany" might mean Prussian Poland, Volga German colony in Russia, or Austrian Galicia
- **Preserve exact counts & kinship perspective:** *"five children total"* ≠ *"fifth child"*; *"I remember three"* ≠ *"only three existed"*; clarify whose perspective *"Mom"* or *"Uncle"* refers to
- Use oral history as a **starting hypothesis**, then verify with documents (see [archive-requests-interviews-photos.md](archive-requests-interviews-photos.md))
