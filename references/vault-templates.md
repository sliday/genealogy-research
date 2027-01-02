# Obsidian Vault Templates for Genealogy Research

Reviewed: 2026-12-01. Status values are the five from SKILL.md: Proven, Probable, Possible, Unresolved, Disproven.

## Person File Template

Create one file per person in `vault/People/`:

```yaml
---
title: Firstname Lastname
aliases:
  - Alternate Spelling
  - Name in Other Language
  - Maiden Name (for women)
tags:
  - person
  - generation/3
birth_year: 1879
birth_place: "[[Place Name]]"
death_year: "about 1945"   # an estimate keeps its word
death_place: "[[Place Name]]"
living_status: deceased   # living | deceased | unknown
father: "[[Father Name]]"
mother: "[[Mother Name (Maiden Name)]]"
spouse: "[[Spouse Name]]"
evidence_level: probable   # proven | probable | possible | unresolved | disproven
---

# Firstname Lastname

## Biographical Data
| Field | Value | Source | Status |
|-------|-------|--------|--------|
| Birth | 1879-03-15 (Julian), Korzeniówka | Geneteka index and register image, Dołubowo, act #28, 1879 | Probable |
| Baptism | 1879-03-17 (Julian) | same act | Probable |
| Marriage | 1902-11-26 (Julian) | SzukajWArchiwach, Boćki, act #39, 1902 | Probable |
| Death | ~1945 | family oral history | Possible |

Use `living_status: unknown` when no record shows the death. Check it before you share a note. See [privacy](evidence-and-identity-protocol.md#9-privacy-living-people-and-sensitive-findings).

An index and its register image are one source. A second independent record is needed for Proven, not enough for it: see [what Proven requires](../SKILL.md#apply-the-genealogical-proof-standard). Name the calendar beside a converted or Julian date. In `event-register.csv`, `date_sorted` takes the Gregorian date, here 1879-03-27.

## Parents
- Father: [[Father Name]]
- Mother: [[Mother Name (Maiden Name)]]

## Spouse(s)
1. [[Spouse Name]] — married [date], [place] (source)

## Children
1. [[Child 1]] (born [year])
2. [[Child 2]] (born [year])

## Notes
- [Any relevant observations, discrepancies, research leads]

## Sources
1. [Full source citation]
2. [Full source citation]
```

## Place File Template

Create in `vault/Places/`:

```yaml
---
title: Place Name
aliases:
  - Historical Name
  - Name in Other Language
tags:
  - place
  - parish
coordinates: [52.4567, 22.8901]
coordinate_precision: settlement
coordinate_source: [gazetteer or map, date checked]
modern_country: Poland
historical_region: Podlasie
---

# Place Name

## Location
- Modern: [modern administrative location]
- Historical: [historical jurisdiction by period]
- Parish: [[Parish Name]]
- Coordinates: [lat, lon] ([building, settlement, parish, district or region]; [source])

## Families Connected
- [[Family 1]]
- [[Family 2]]

## Notes
- [Church history, administrative changes, etc.]
```

## Document File Template

Create in `vault/Documents/`:

```yaml
---
title: Document Description
tags:
  - document
  - birth-record
document_type: birth_record
date: 1879-03-15
calendar: Julian   # Julian | Gregorian | Hebrew | French_R | unknown
parish: Dołubowo
archive: "Archiwum Państwowe w Białymstoku"
archive_reference: "f. ..., op. ..., d. ..., l. ..., act #28"
originality: image-of-original   # original | image-of-original | official-extract | index | transcription | derivative | unknown
provenance_level: archive-scan   # archive-scan | official-extract | family-archive | published | unknown
independence_group: "AP-BIALYSTOK-DOLUBOWO-1879-ACT28"
legibility: clear   # clear | partial | poor | unreadable
source_url: "https://..."
scan_file: "sources/filename.jpg"
sha256: ""
accessed: 2026-11-26
---

# Document Description

## Summary
| Field | Value |
|-------|-------|
| Type | Birth/Marriage/Death Record |
| Date | 1879-03-15 |
| Parish | Dołubowo |
| Act Number | 28 |
| Archive | AP Białystok |

## Transcription
[Full or partial transcription of the document]

## Translation
[Translation if in foreign language]

## People Mentioned
- [[Person 1]] — role (newborn, parent, witness, etc.)
- [[Person 2]] — role

## Notes
- [Observations about handwriting, damage, unusual entries]
```

## Event File Template

Create in `vault/Events/` for migrations, wars, epidemics, parish closures, border changes:

```yaml
---
title: Event Name
tags:
  - event
  - migration
date_start: 1905-04
date_end: 1905-06
places:
  - "[[Place Name]]"
people:
  - "[[Person Name]]"
evidence_level: probable
---

# Event Name

## What happened
[One paragraph: who, where, when, why it matters for the family]

## Evidence
| Claim | Source | Status |
|-------|--------|--------|
| Family left village X | Passenger manifest, ship Y, line 12 | Probable |

## Effects on research
- [Which parish/archive/jurisdiction to search after this event]
```

## Research Note Template

Create in `vault/Research/` for one bounded question:

```yaml
---
title: "Question: parents of Firstname Lastname"
tags:
  - research
status: open   # open | answered | parked
people:
  - "[[Firstname Lastname]]"
---

# Question

[One sentence]

## What is known
- [Fact] — [source] — [status]

## Candidates
| Candidate | For | Against | Status |
|-----------|-----|---------|--------|

## Searches
| Date | Source / collection | Parameters | Coverage | Result |
|------|---------------------|------------|----------|--------|

## Conclusion
[Status and reasoning, or "open" with the next step]
```

## Session Sheet

### `research-state.md` (Compact Session Continuity Sheet)

Save this sheet at the first stop of a case that lasts more than one session. A case with one line needs only `Question`, `Answers and Decisions`, `Waiting For` and `Resume Point`. Write the last finding with its grade in `Resume Point`. Such a case needs no CSV register. A lookup in light mode creates no file.

```markdown
# Research State: [Family / Case]

## Question
[the family's question, in their words]

## Verification Queue
<!-- one line per step: question/edge -> source -> exact check -> dependency -->
- [ ]

## Known losses and gaps
<!-- Place / office / denomination | record type and copy | dates | survival | online / index | pages read | source and locator / date checked | next route -->
-

## Blocked Routes
<!-- source, blocker (login / CAPTCHA / paywall / offline), date, user action needed -->
-

## Excluded Candidates
<!-- person_id or label, discriminating reason, supporting artifact IDs -->
-

## Open Questions for User
-

## Answers and Decisions
<!-- date | question | answer or decision, also “does not know” and “no”. Answers can name living people: keep this file private -->
-

## Waiting For
<!-- who | what (reply, photo, answer) | sent on | reference number | reply date, if the archive gave one | last asked. Remove a line when it arrives -->
-

## Resume Point
<!-- Date and time zone | image log and unit | actual coverage | gaps | exact next step -->
```

## PROCESS.md Template

Optional, beside the session sheet. Keep it at the project root:

```markdown
# Research Process: [Family Name]

## Current Hypothesis
[Main working hypothesis, updated as findings accumulate]

## Completed Actions
### [Date]: [Topic]
- [x] Action — result (source)
- [x] Action — read each page of the births, parish Y, 1840–1860; no entry for X (negative evidence for this register only)
- [x] Action — index gave 0 records for the variants tried; register pages unread (an index miss, not negative evidence)
- [x] Action — 0 records found; coverage unknown (NOT negative evidence; check coverage table)

### [Date]: [Topic]
- [x] Action — result

## Pending Tasks
### Priority 1: [description]
- [ ] Specific action (database, parameters)
- [ ] Specific action

### Priority 2: [description]
- [ ] Specific action
- [ ] Specific action

## Key Findings
| Finding | Status | Source | Date Found |
|---------|---------------|--------|------------|
| X is son of Y | Proven | Birth act #N + Y's will, two independent records; no open conflict; written conclusion in [[Parents of X]] | 2026-03-22 |
| A married B | Possible | Index only, no scan | 2026-03-22 |

## Unresolved Questions
1. [Question] — what would resolve it, where to look
2. [Question] — what would resolve it, where to look

## Dead Ends
| Question | Searched | Variants | Coverage | Result | Date |
|----------|----------|----------|----------|--------|------|
| Birth of X | Geneteka (parish Y, births 1840–1860) | X, Xa, Кс | Index lists 1840–1860; register pages unread | 0 results — index miss; read the pages next | 2026-03-22 |
| Birth of Z | Geneteka (parish Y, births 1870–1880) | Z | Not indexed after 1868 | 0 results — coverage gap, not negative | 2026-03-22 |
```

## SOURCES.md Template

Maintain this file at the project root:

```markdown
# Research Sources: [Family Name]

## Online Databases
| Service | URL | What it Contains | Access | Notes |
|---------|-----|-----------------|--------|-------|
| Geneteka | geneteka.genealodzy.pl | Parish record indexes | Free | Use 15km checkbox |
| FamilySearch | familysearch.org | Microfilms, records | Free | Login: [username] |

## Archives (for personal contact)
| Archive | Holdings | Contact | Notes |
|---------|----------|---------|-------|
| [Name] | [What they keep] | [Address/email/phone] | [Status of inquiry] |

## Key Parishes
| Parish | Denomination | Records Available | Online? |
|--------|-------------|-------------------|---------|
| [Name] | Catholic | Births 1808-1870, Marriages 1808-1850 | Geneteka (indexed), Skanoteka (scans) |

## Forums and Communities
| Resource | URL | Description |
|----------|-----|------------|
| [Forum name] | [URL] | [What it's useful for] |

## Tools
| Tool | URL | Purpose |
|------|-----|---------|
| GEDmatch | gedmatch.com | DNA cross-matching |
| Hebcal | hebcal.com | Hebrew calendar conversion |

## Contacts
| Person | Role | Contact | Notes |
|--------|------|---------|-------|
| [Name] | Local researcher | [email] | [Status] |
```

## File Naming Conventions

- **People:** Use the primary name form: `Firstname Lastname.md` or native script: `Имя Фамилия.md`
- **Places:** Use modern name: `Dziadkowice.md`, with historical names as aliases
- **Documents:** Descriptive: `Birth Record - Jan Kowalski 1879.md` or by archive reference: `Act 28 Dołubowo 1879.md`
- **Keep consistent** within a project — pick one convention and stick with it

---

## Optional Structured Registers & Continuity Templates (Large / Multi-Branch Cases)

For complex, multi-branch, or auditable investigations, maintain lightweight CSV registers alongside (or instead of) Obsidian notes, and validate them with `python3 scripts/evidence_audit.py --case-dir CASE_DIR`. Keep private case files outside the skill repository.

### `archive-visit.md` (Printable List for an Archive Visit)

Make it when the user plans a visit or asks for work to do offline. Skip it for a lookup, or if all pages are online. Use one table per archive, one row per check. Put the most useful file first and keep all checks of one file together, so the user orders it once. If the archive limits the files a day, add a row “End of day 1” after the last file of that day. For print, write the same table as `archive-visit.html`, because `build_pdf.py` reads no Markdown. Put this style into its `<head>`. Reports stay upright.

```html
<style>
@page { size:A4 landscape; margin:12mm; }
table { width:100%; border-collapse:collapse; }
th, td { border:1px solid #000; padding:2mm; text-align:left; vertical-align:top; }
td { height:18mm; }
th:last-child { width:35%; }
</style>
```

```sh
python3 scripts/build_pdf.py --html archive-visit.html
```

```markdown
# [Archive], [address]: visit on [date]
Opening days, order rules, photos: [answer, source, date checked]

| ☐ | Place | Call number (as the archive writes it) | Book, years | Folio or act | Person, question | Result (words as written, folio, photo no.) |
|---|-------|----------------------------------------|-------------|--------------|------------------|---------------------------------------------|
| ☐ | Mill | f. 12, inv. 3, file 45 | Marriages 1860–1862 | from f. 14; act unknown | Jan Roe: who were his parents? | |

Tick a row only if you read its whole range. A tick without text means no match in that range.
If you stop early, leave the box empty and write “read to folio ...”.
If you did not get the file, leave the box empty and write why: lost, on loan, in repair, closed, or not ordered.
If the archive allows photos, take three for each find: the cover or label with the call number,
the whole page with its folio, and the entry close up. Write their numbers in the last column.
```

- A viewer image number does not find a page in a paper book. Give the folio, act or date. If you know only the image, say so.
- Leave out living people and private notes. The sheet can get lost.
- Take open work from what you have. `scan_log.py --list-units --list-notes --open` lists the open images of all books with their last note: folio, act and reason. `--unit LABEL --resume --range FIRST LAST` lists unread images of one book. On a later day than the block, open each `blocked` image [once more](search-validation-and-continuity.md#resuming-cleanly-after-a-break) before you list it. Torn and unreadable pages go on the list at once. In `search-log.csv`, look for `blocked` and `partial` rows: `source_or_domain`, `filters` and `next_step` give book, years and question. In `artifact-register.csv`, `repository_or_archive` and `archival_reference` give archive and call number. Nothing fills the list for you, so check each row.

Add a line for the visit results to `Waiting For` in `research-state.md`, with the archive, the visit date and the file name `archive-visit.md`. Remove the line when the results are entered. After the visit, [bring back the results](search-validation-and-continuity.md#bring-back-the-results-of-an-archive-visit).

### `photos/README.md` (Historical Photograph Inventory)

```markdown
# Photographs: [Full Name] ([Life Years])

Collected: YYYY-MM-DD. Sources: [user albums / archive / family pages].

| File | Subject & Group Position | Date / Hypothesis Basis | Source (URL / Archive / Album) | SHA-256 (prefix) |
|------|--------------------------|-------------------------|--------------------------------|------------------|
| 01_portrait_c1938.jpg | [subject; caption provenance] | c. 1938 (studio stamp / uniform) | [source] | [sha256] |

## Notes
- **Captions & identification:** [what rests on family caption vs. documentary proof]
- **Conflicts with records:** [caption date/place discrepancies]
- **Unchecked photo leads / negative searches:** [sources checked with 0 photos found]
```

### `case-intake.yaml` (Scope, Privacy & Authorization)

`evidence_audit.py --init --case-dir CASE_DIR` writes this file. Fill in only what the user has already said. Ask nothing for it.

### CSV Register Headers (Audited by `scripts/evidence_audit.py`)

Keep CSV column names and IDs (`P-0001`, `A-0001`, `C-0001`, `R-0001`, `S-0001`) untranslated; separate multiple IDs inside a cell with `;`.

Use one unique header per column. Keep list separators out of individual IDs. Check the direction of each `parent-of` link. Resolve competing grades for the same relationship before export.

When a Proven claim has contrary artifacts, name each one in `rationale` and say why the claim still holds.

Keep imported leads separate from verified records. A `lead-only` entry cannot supply a second independent chain or a direct record. Explain any unresolved conflict in `rationale`. For a Probable link with several source groups, specify the missing evidence. Use `blocked` or `partial` for gaps in access.

Before a repeat import, keep each snapshot with its original key and SHA-256. If a key has two owners, compare the register rows with the original export. Recover missing or changed files from a trusted copy before reuse. Preserve both versions for review.

- **`person-register.csv`**:
  `person_id,preferred_label,living_status,names_as_written,normalized_name_variants,birth_estimate,death_estimate,places,historical_jurisdictions,relatives_as_reported,occupation_or_status,confession_or_community_as_recorded,source_artifact_ids,candidate_status,merge_or_split_rationale,notes`
- **`artifact-register.csv`**:
  `artifact_id,captured_at,source_title,source_url_or_path,source_type,repository_or_archive,archival_reference,record_date,place_as_written,language_script,person_ids,names_as_written,summary,provenance_level,directness,originality,independence_group,legibility,access_notes,sha256,related_claim_ids,reliability_notes,status`
- **`claims-register.csv`**:
  `claim_id,claim_text,subject_person_ids,claim_type,artifact_ids,supporting_independence_groups,contradicting_artifact_ids,status,confidence,rationale,next_action`
- **`relationship-register.csv`**:
  `relationship_id,person_a_id,relationship_type,person_b_id,biological_legal_household,claim_ids,supporting_artifact_ids,contradicting_artifact_ids,independence_groups,status,confidence,rationale`
- **`search-log.csv`**:
  `search_id,timestamp,target_person_ids,research_goal,query,language_locale,source_or_domain,filters,result_status,artifact_ids,blocker,next_step`
- **`artifact-region.csv`** (optional):
  `region_id,artifact_id,claim_ids,image_path,locator,box,rotation,label,reading,translation,reader,notes`
- **`event-register.csv`** (optional):
  `event_id,person_ids,event_type,date_as_written,calendar,date_sorted,place_id,claim_ids,artifact_ids,status,notes`
- **`place-register.csv`** (optional):
  `place_id,name_as_written,period_jurisdiction,modern_name,latitude,longitude,precision,source,notes`

When a lead becomes a verified record, change these fields in `artifact-register.csv` after you read the original image:

1. `status`: replace `lead-only`, for example with `verified`.
2. `directness`: `direct` if the record states the fact itself.
3. `originality`: `original`, `image-of-original` or `official-extract`.
4. `provenance_level`: say where the record comes from. Fill in `archival_reference` too.
5. `independence_group`: use one label for all copies and indexes of the same record.
6. `sha256`: the hash of the scan that you saved. An imported lead holds the hash of its search snapshot instead. Replace that hash and add the path of your scan to `access_notes`, such as `scan=sources/act-12.jpg`. The audit then checks the scan.
7. `source_type`, `repository_or_archive`, `summary` and `reliability_notes`: an imported lead still says `index`, `verify from source` and `Unverified lead` here. Write the kind of record, the archive that holds it, what the record says and what limits its value. In `summary`, keep the record's own words and any birth date it gives, because the audit compares both. If one image holds two records, say so in `reliability_notes`.

Then grade the claim again. A verified record does not make a claim Proven by itself.

The tools read these values:

- `candidate_status`: write `merged into P-0001`, `duplicate of P-0001`, `excluded` or `rejected: REASON` for a person who left the tree. The audit then questions each established claim or relationship that still names a merged person. For an excluded person it questions the relationships, and a claim or event that also names someone else or rests on records about others. Facts of their own may stay.
- `source_type`: write `user-tree` for a page from an online family tree. The audit warns if a Proven or Probable grade rests on nothing else.
- `legibility`: `clear`, `partial`, `poor` or `unreadable`. An unreadable record cannot support a Proven grade on its own.
- `living_status`: `living`, `deceased` or `unknown`. The tree check asks for a privacy review of anyone not marked `deceased`.
- `relationship_type`: `parent-of`, `spouse-of`. The first person in a `parent-of` row is the parent. For a couple without a marriage, write `partner-of`, with `household` in the next field. The audit does not compare other types. It names the words that it skips, so you can correct a typing error.
- `biological_legal_household`: write `biological` for a birth tie, or `adoptive`, `step`, `legal` or `household`. Only `biological` turns on the check of a parent's age and the count of birth parents. A blank cell or `birth` turns them off.
- `confidence`: `low`, `moderate`, `high`. Leave it blank if you use only the status.
- `rationale`: name each contrary artifact by its ID and say why it does not change the grade. An ID alone settles nothing. For two entries on one scan, name both artifacts and say how the entries differ. If the proof rests on indirect records alone, start with `Indirect proof:` and give the argument. The audit accepts it with two independent chains of checked records.
- `event_type`: `birth`, `death`. Use one row for each person, because the audit skips the date checks of a birth or death row with several people. Any other type is free text, such as marriage or residence. Do not write “born” or “died”, because the audit compares the dates of these two. It also compares a `baptism` or `christening` with the birth and a `burial` with the death. It also flags a `marriage`, `divorce`, `census`, `residence`, `occupation`, `immigration`, `emigration` or `naturalization` outside the person's life.

Use one of these values for `result_status` in `search-log.csv`:

- `found`: the search gave at least one lead or record. List its `artifact_ids`.
- `not-found`: the search worked, and nothing matched in the scope you name in `query` and `filters`. The audit warns if both are blank. It says nothing about pages that nobody read.
- `partial`: you saw only part of the results or pages.
- `blocked`: a login, CAPTCHA, restriction or fault stopped the search. Name it in `blocker`. Use `blocked` also for a register that the archive reports lost or destroyed. Write the loss, the years and the letter or page that states it in `blocker`, and a duplicate or substitute record to try in `next_step`. A lost register says nothing about the event.

Write the reason in `blocker`, `filters` or `next_step`, and keep `result_status` to the one word. The audit warns if `result_status` is blank or misspelled. It lists `partial` and `blocked` searches as unfinished.

Use the optional registers for a case with many scans, moves or events. Older cases stay valid without them.

- **Regions** (`X-0001`): set `box` to fractions of the upright image, `x0,y0,x1,y1`. Give `image_path` relative to the case folder. `rotation` turns the image counterclockwise before the crop: `0`, `90`, `-90` or `180`. Name the `reader` of each reading. If you exported the scan from a PDF or another file, write “exported from” and the file name in `notes`. Without that, the audit asks why the hashes differ.
- **Events** (`E-0001`): keep `date_as_written`. Put `YYYY`, `YYYY-MM` or `YYYY-MM-DD` in `date_sorted`, in the Gregorian calendar. Note the original `calendar`. Leave `date_sorted` blank for a range or an undated event. The audit warns if it repeats the day of a Julian date. It also compares the birth events of a biological parent and child, and flags a parent under 14, a marriage under 14, a life of more than 105 years and a date after today. Use the same grades as claims.
- **Places** (`L-0001`): use one row for each period jurisdiction. Give decimal coordinates with a `precision` of building, settlement, parish, district or region, and cite the source. A modern map point cannot locate a vanished farm.

The audit does not check region, event or place IDs in `final-report.md`. Cite artifact and claim IDs there. Notes name the lines with contact details, private links or the birth date of a living person: review them before you share the report. Put the artifact ID directly after a quotation, so the audit can compare the words with that record.

The audit compares each grade in `final-report.md` with its register. Use `[C-0001: Possible]`, or `[C-0001, C-0002: Possible]` for one shared grade. Separate two grades with a semicolon: `[C-0001: Proven; C-0002: Possible]`. It also reads `C-0001 (Possible)`, `Possible (C-0001)`, `(Possible, C-0001)`, a list line such as `- C-0001: Possible`, a grade at the end of a heading, a `**Status:**` line under a heading, and a grade column or an “Event and status” column in a table. It checks that each `S-` ID is in `search-log.csv`. It reads a range such as `[C-0001–C-0003: Possible]`, and compares the date in a sentence, the `Dates` column of a people table and the dates in the claims table with the events. In `report.html` it compares the grades beside register IDs and the rows of tables. It also compares a heading such as `R-0001: P-0001 parent-of P-0002` with its register row.
