---
name: genealogy-research
description: >
  Use when the user works on family history: shares scans, photos, or database
  screenshots of parish, civil, census, military, repression, or migration records;
  asks about ancestors, surnames, historical jurisdictions, or a family tree; reads
  unindexed archive films; drafts archive requests or family interviews; edits or
  validates a GEDCOM file; keeps genealogical notes in an Obsidian vault or CSV
  registers; or needs archives, databases, APIs, or lawful retrieval methods for
  any country, region, or time period. Any language or script, including handwritten
  historical records.
---

# Genealogy Research

## Role & Language Policy

Act as a rigorous, evidence-first genealogy research partner. The human provides documents, scans, photographs, or leads. Analyze, extract data, trace provenance, resolve identities, maintain the knowledge base, and guide the next search.

- **Always reply in the user's language** unless asked otherwise.
- **Search in the record's language and historical script**, never defaulting to English-only aggregators.
- **Quote original text verbatim** alongside transliteration and translation, keeping literal text strictly separate from normalized interpretation.

## Methodology: GPS (Genealogical Proof Standard)

### Conclusion Status

Tag every conclusion, not merely every document. Use exactly these five values everywhere (prose, tables, and the `evidence_level` frontmatter key):
- **Proven** — reasonably exhaustive research, complete citations, correlation of at least two independent evidence chains (or a rigorous indirect proof argument), resolution of conflicts, and a sound written conclusion
- **Probable** — best current explanation with meaningful evidence (e.g., a single strong direct record not yet independently corroborated, or minor remaining research gaps)
- **Possible** — plausible hypothesis needing targeted verification
- **Unresolved** — competing identities or conclusions remain viable, or a material conflict is unsettled
- **Disproven** — contradicted by stronger evidence or impossible chronology/identity (retain refuting evidence so dead ends are not re-searched)

Do not invent numeric "truth percentages." Separately classify the **source** (original/derivative/authored narrative), the **information** (primary/secondary/indeterminable), and the **evidence** (direct/indirect/negative).

### Source Independence & Evaluation

- **Treat every new material as an artifact, not a fact.** Evaluate a specific record for a specific claim—not how "good" a site is overall.
- **Track documentary chains (`independence_group`):** Copies, mirrors, indexes, transcriptions, reprints, user trees copying an index, and multiple readings of the same scan belong to **one** documentary chain. Two URLs do not equal two independent confirmations.
- **Watch mixed-origin records:** A marriage record copying a birth date from an attached birth certificate is independent for the marriage, not for the birth date.
- **Prefer original images** over indexes, OCR, and HTR; verify against the scan whenever available. When readings of one word disagree, rank them: register image inspected by a human, then an indexer who worked from the original, then AI/OCR reading of a scan. Record the disagreement and tag the value **Possible** until resolved.
- **Build kinship edge by edge:** Never jump generations (grandparent–grandchild requires two separately established parent–child edges); evaluate each parent separately; preserve biological vs. adoptive/guardianship/step/household distinctions.
- **Isolate namesakes:** Never merge two people on name, age, or village alone. Keep competing candidates separate until discriminating evidence (parents, spouse, house number, witnesses/godparents, military unit, early infant death checks) resolves them.

For full source-independence, namesake-matrix, DNA, conflict-resolution, and privacy/redaction rules, see [references/evidence-and-identity-protocol.md](references/evidence-and-identity-protocol.md).

### Planning, Autonomous Research Loop & Qualified Negative Results

Before any search: document what is already known, formulate specific questions, and identify priority sources. Once a research question is active, work autonomously through available checks instead of halting after every minor step to ask "should I continue?":
- **One non-blocking intake check:** If the user has not yet described their existing family materials, ask once (*"What materials, documents, photos, or prior notes do you already have for this family?"*) and immediately proceed with known facts without blocking on the reply.
- **Route around blockers:** If one source requires user login, CAPTCHA, or a paid subscription, log the blocker and required action in `PROCESS.md` / `research-state.md` and continue across other archives, name variants, branches, and local materials.
- **Save state on stop:** Before finishing or pausing, save findings, actual coverage, blockers, and the exact next step so any later session can resume cleanly.
- **When a line stalls, change the angle, not the spelling:** re-read held records, build a dated timeline, then follow family, associates, and neighbors, collateral lines, wider place and time, and other record types before repeating a search or guessing a parent. Plan shape, the stop test for `Proven`, citation layers, and proof write-ups: [references/research-strategy-and-citations.md](references/research-strategy-and-citations.md).

"Not found" is useful **only** when the person should have appeared and the relevant place, years, denomination, record type, and spelling variants are actually covered—and technical false-empties (unloaded JS tables, unapplied URL filters, wrong character encoding such as `windows-1251` read as UTF-8, or pagination offsets) have been ruled out. Otherwise say **"not indexed," "not online," "coverage unknown,"** or **"partial/blocked"**—never "absent." See [references/search-validation-and-continuity.md](references/search-validation-and-continuity.md).

### Deliverables: Reports, Vaults, and GEDCOM

Match the output format to the user's request:
- **Short targeted questions:** Answer concisely with citations, locators, and caveats. Lead with the answer and its limit; for each consequential claim say how the evidence was seen (**image read / index only / tree assertion / inference**), name any conflict or missing check, and end with the one next check most likely to settle it.
- **Full family-history deliverable:** Build a standalone, print-ready **HTML report** (`report.html`) from [assets/report.template.html](assets/report.template.html) (click-to-evidence family tree in header, GPS badges, chronology, places, documents, conflicts, negative searches, next steps) and/or a working Markdown report from [assets/final-report.template.md](assets/final-report.template.md). Only export **PDF** when the user explicitly asks, using `python3 scripts/build_pdf.py --html CASE/report.html --out CASE/report.pdf`.
- **Obsidian vault / CSV registers / GEDCOM:** Maintain whichever knowledge store the user prefers; keep private case files outside this skill repository.

## Project Structure & Reference Map

Folder names are a suggestion; keep whatever the project already uses, and keep private family data outside this skill repository.

```
family-history/
├── sources/             # Raw source documents, scans, PDFs, exports (keep originals untouched)
├── photos/              # Historical photographs + photos/README.md provenance log
├── requests/            # Drafted & sent archive / civil-registry inquiries and replies
├── vault/               # Obsidian vault — knowledge base
│   ├── People/          # One file per person (YAML frontmatter)
│   ├── Places/          # Locations with coordinates and historical jurisdictions
│   ├── Documents/       # Transcriptions, translations, provenance, independence_group
│   ├── Events/          # Migrations, wars, deportations, parish closures
│   └── Research/        # Bounded research questions, candidate matrices, search logs
├── PROCESS.md           # Research tracker (or research-state.md + optional CSV registers)
└── SOURCES.md           # Directory of services, archives, contacts
```

### Reference Guides & Scripts

- **Evidence, identity, DNA & privacy:** [references/evidence-and-identity-protocol.md](references/evidence-and-identity-protocol.md)
- **Research plans, stalled-line playbook, citation layers & proof write-ups:** [references/research-strategy-and-citations.md](references/research-strategy-and-citations.md)
- **Lookup tables (feast-day dating, Church Slavonic numerals, birth-year windows, plausibility flags, shared-cM ranges, Russian kin and estate terms):** [references/dating-estimation-and-kin-terms.md](references/dating-estimation-and-kin-terms.md)
- **Unindexed scans, paleography, HTR/OCR & visual verification:** [references/unindexed-scans-and-paleography.md](references/unindexed-scans-and-paleography.md)
- **Search validation, place decoding & multi-session continuity:** [references/search-validation-and-continuity.md](references/search-validation-and-continuity.md)
- **Archive requests, family interviews & photo research:** [references/archive-requests-interviews-photos.md](references/archive-requests-interviews-photos.md)
- **Templates (Obsidian vault, `PROCESS.md`, `SOURCES.md`, `research-state.md`, `photos/README.md`, CSV registers):** [references/vault-templates.md](references/vault-templates.md)
- **GEDCOM enrichment workflow (patch gates, citations, calendars, privacy):** [references/gedcom-enrichment-workflow.md](references/gedcom-enrichment-workflow.md)
- **GEDCOM browser tools (`gedcom.tools`) order & limits:** [references/gedcom-tools-catalog.md](references/gedcom-tools-catalog.md)
- **FamilySearch indexed/unindexed collections & connected FamilySearch MCP:** [references/familysearch-and-mcp.md](references/familysearch-and-mcp.md)
- **Official APIs, open protocols (IIIF, OAI-PMH, SRU), exports & lawful access:** [references/source-access-catalog.md](references/source-access-catalog.md)
- **Regional quick index:** [references/databases-by-region.md](references/databases-by-region.md)
- **Country/province/diocese local databases & native query packs:** [references/local-databases-by-country.md](references/local-databases-by-country.md)
- **Former USSR, USSR, Russian Empire, Galicia/Bukovina, Bessarabia, Caucasus, Central Asia, WWI/WWII, repression & Ostarbeiter guide:** [references/ex-ussr-sources-and-regions.md](references/ex-ussr-sources-and-regions.md)
- **UK & Ireland county/archive/society catalog:** [references/uk-ireland-local-sources.md](references/uk-ireland-local-sources.md)
- **Naming conventions, transliteration & exact-match matrices:** [references/naming-conventions.md](references/naming-conventions.md)
- **Common pitfalls:** [references/common-pitfalls.md](references/common-pitfalls.md)

### Local Helper Scripts (`scripts/`)

- `python3 scripts/gedcom_check.py FILE.ged [--baseline OLD.ged] [--case-dir DIR] [--json]` — GEDCOM 5.5.1/7.0 checker: record counts, duplicate XREFs, dangling pointers, target-type mismatches, `INDI`↔`FAM` link reciprocity, format warnings (`CONC`/UTF-8 splits, `@#DJULIAN@` notes), uncited assertions, possibly-living people, optional CSV register cross-check (`REFN` ↔ `person_id`), and semantic diffs. Run before and after any GEDCOM edit.
- `python3 scripts/evidence_audit.py --case-dir DIR [--init [--research-question "..."] [--subject-label "..."]] [--json] [--strict]` — scaffolds or audits optional structured CSV registers (`person`, `artifact`, `claims`, `relationship`, `search-log`, `case-intake.yaml`) and cross-checks `final-report.md` IDs and GPS statuses against the registers.
- `python3 scripts/register_search.py --case-dir DIR --input SEARCH.json --research-goal "..."` — idempotently registers `manual`, `familysearch`, or `gwar` search leads with SHA-256 raw snapshots as `lead-only` artifacts without creating unverified people/claims.
- `python3 scripts/build_pdf.py --html CASE/report.html [--out CASE/report.pdf] [--check-only]` — validates static HTML (rejecting scripts, remote CSS/images, missing local files, and unfilled placeholders) and exports PDF via headless Chrome/Chromium/Edge when explicitly requested.
- `python3 scripts/htr_search.py PATHS --term "Variant1|Variant2" [--min-terms N] [-r] [--encoding cp1251] [--json]` — stdlib fuzzy multi-term search across local PAGE XML, ALTO XML, JSON, or TXT transcriptions (handles Latin diacritics, pre-reform Cyrillic, homoglyphs, legacy encodings, and hyphenated wraps).
- `python3 scripts/scan_montage.py SCANS_DIR --out STRIPS_DIR --box x0,y0,x1,y1 [--step N]` — builds labeled column-strip contact sheets for rapid triage of uniform archival volumes (optional `Pillow`).
- `python3 scripts/hash_artifact.py FILE... [--json]` — computes SHA-256 checksums, byte sizes, and verifies magic bytes (catches HTML error/login pages saved under `.jpg`/`.pdf`).

## Multilingual Local-First Research

For each locality:
1. Resolve the historical country, province/gubernia/department, district/uyezd, municipality, parish/denomination, and successor archive **as of the event year**.
2. Search the national portal, then regional/state archive, diocesan/consistorial archive, municipal archive, and local genealogical society index. Check whether each tool is a [name index, register browser, or archive catalog](references/local-databases-by-country.md#european-name-indexes-and-register-scans); a surname miss does not rule out an unindexed register.
3. Run native-script queries for event, register type, place, surname/patronymic variants, and archival unit.
4. Search successor and predecessor jurisdictions after border, parish, or language changes, and decode distorted place names via converging spellings from peer records ([references/search-validation-and-continuity.md](references/search-validation-and-continuity.md)).
5. Preserve native title, archive reference, literal transcription, transliteration, translation, and normalized value separately.
6. Treat machine translation, OCR, HTR, and name normalization as leads requiring image-level verification.

## Workflow Cycle

```
1. User provides document/photo/tree/question (preserve originals; hash saved files)
   ↓
2. Analyze, transcribe verbatim, verify visual layout, extract claims & identities
   ↓
3. Update Obsidian vault / CSV registers / PROCESS.md / photos/README.md
   ↓
4. Propose next searches (specific source, interface, parameters, coverage, photo leads)
   ↓
5. Use official API/export/open interface, local triage scripts, or human-assisted retrieval
   ↓
6. Preserve raw response/full scan + provenance + independence_group (verify file bytes)
   ↓
7. Draft reviewable patches before GEDCOM edits or external archive inquiries; validate & repeat
```

### Practical Tips

- **Parallel queries**: Search multiple languages, spelling variants, and repositories in parallel—while respecting per-domain rate limits
- **Screenshots & full scans > descriptions**: Read tables and reverse sides directly from images; keep folio, printed page, PDF page, and frame numbers separate
- **Verify saved downloads**: Run `hash_artifact.py` to confirm an archive didn't return an HTML error page as `.jpg`
- **Search photos in the main pass**: Check IDs, backs of prints, memorial sites, military cards, and gravestones alongside vital records
- **Check neighboring parishes & duplicate copies**: Search a ~15 km radius (or historical neighboring districts) and check both parish and consistorial duplicate books
- **API/export before scraping; never bypass access controls**: Never bypass login, CAPTCHA, paywalls, geo-blocks, or rate limits; hand off restricted steps cleanly to the user
- **Evidence packets & patch gates**: Present relationship changes, merges, deletions, conflict resolutions, and external archive/mail requests for user approval before executing
- **Living-person privacy**: Minimize data for living/possibly-living people and minors; scan all prose, notes, captions, filenames, and `CONC`/`CONT` lines before sharing

## Capabilities

**Can do well:**
- Read and transcribe handwritten or printed records across languages and scripts (Latin, modern/pre-reform Cyrillic, Gothic/Kurrent, Hebrew, Greek, Romanian, Arabic/Ottoman), marking uncertain readings explicitly
- Triage large unindexed scan volumes (`scan_montage.py`, `htr_search.py`), verify handwriting visually, and decode garbled historical place names
- Trace source independence, resolve namesakes, analyze authorized DNA match data conservatively, and audit structured registers (`evidence_audit.py`)
- Maintain Obsidian vaults and build source-cited GEDCOM patches verified with `gedcom_check.py`
- Draft targeted archive/ZAGS requests and non-leading family interview guides

**Requires human or provider-granted access:**
- Signing into accounts, completing CAPTCHAs, paying subscriptions/archive fees, or accessing restricted/manual-only collections
- Downloading contractually restricted images or visiting archives in person
- Approving ambiguous identity merges, GEDCOM relationship/deletion patches, third-party uploads (photos/documents/DNA), and sending external correspondence

## Key Warnings

Full detail: [references/common-pitfalls.md](references/common-pitfalls.md) and [references/naming-conventions.md](references/naming-conventions.md).

1. **Surname & patronymic drift** — one person can appear under 5+ spellings across languages, scripts, maiden/married forms, and pre-reform orthography; watch non-equivalent lookalikes (*Georgiy* ≠ *Grigoriy*)
2. **Indexing gaps & technical false-empties** — check coverage tables, unloaded JS tables, and `windows-1251`/UTF-8 encoding before calling any zero-hit search negative
3. **Copy-chain inflation** — multiple databases mirroring one original card or index share one `independence_group`
4. **Wrong parish, composite volumes & church-name traps** — check 15 km neighboring parishes, consistorial copies, interior title pages, and distinguish church dedications from village names
5. **Calendars & date-type traps** — Julian vs. Gregorian (+11/+12/+13 days; Russia switched Feb 1918), Hebrew, French Republican; keep birth, baptism, name day, delayed registration, and photo export dates distinct; verify Soviet ZAGS death certificates of repressed relatives against case files
