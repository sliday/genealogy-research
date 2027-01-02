# Genealogy Research Skill

[Install the skill](#installation) · [Try a question](#usage) · [Changelog](CHANGELOG.md)

## Researcher feedback

<img width="448" height="177" alt="CleanShot 2026-12-01 at 16 47 51" src="https://github.com/user-attachments/assets/7c26b084-7b6f-4681-aea0-fd9c92337d88" />
<img width="416" height="113" alt="CleanShot 2026-12-01 at 16 48 16" src="https://github.com/user-attachments/assets/c45cea9a-0f65-4de3-9d09-ef0916723604" />

_https://x.com/dom_sipowicz FDE at Vercel, London/Kraków_

<img width="584" height="112" alt="CleanShot 2026-12-28 at 22 01 45" src="https://github.com/user-attachments/assets/405f0bfd-a233-4433-ad2e-7ec1adc133b6" />

_https://x.com/na_si_jia Auckland, New Zealand_

<img width="447" height="121" alt="CleanShot 2026-12-27 at 01 21 07" src="https://github.com/user-attachments/assets/54006bb3-f7b2-4631-b5c4-42484a0dc9fd" />

_https://x.com/Konst_Vatruba Serial Entrepreneur, Santiago, Chile_

<img width="289" height="369" alt="CleanShot 2026-12-26 at 20 35 01" src="https://github.com/user-attachments/assets/612e33c2-59b4-4599-a7e8-6fa71275a193" />

_https://x.com/dofornop Global Commerce Leader, US_

<img width="591" height="196" alt="CleanShot 2026-12-02 at 15 46 48" src="https://github.com/user-attachments/assets/3728cfbf-1c09-49e7-b24b-f1ae66c2755c" />

_https://x.com/sklyarov_

<img width="420" height="136" alt="CleanShot 2026-12-03 at 19 48 32" src="https://github.com/user-attachments/assets/31576e0b-472c-4934-9ca5-3819a4875c4f" />

_https://x.com/claudeyslav_

Ask a question about a relative, a record or a family story. Get a clear answer with sources and a confidence grade for each conclusion.

[![A family question leads to a quick lookup or a longer case. Both paths include identity and source checks before a graded answer with citations.](docs/research-workflow.webp)](docs/research-workflow.webp)

Ask in your own words. You can [look up one entry or continue a case](#choose-the-scope) without a setup menu.

<details>
<summary>Read the four steps as text</summary>

1. Ask a question about a relative.
2. For a lookup, read one entry in context. For a case, check for gaps and save each observation.
3. Check who the record describes. Count copies of one entry once.
4. Give each conclusion a grade and citation. Explain any missing link in plain language.

</details>

A comprehensive, **global**, evidence-first genealogy skill for AI coding agents (Claude Code, Codex, Copilot CLI, Gemini CLI, Cursor, and any runtime supporting [agentskills.io](https://agentskills.io/specification)), built on the [Genealogical Proof Standard](https://www.bcgcertification.org/ethics-standards/) (GPS).

Covers family history worldwide—Europe, UK & Ireland, the Americas, Oceania, **and full archival/regional depth across all 15 former Soviet republics, the USSR, and the Russian Empire**—from unindexed handwritten parish registers and revision lists to civil registries, military/repression/migration archives, Obsidian vaults, auditable CSV registers, GEDCOM enrichment, and standalone editorial HTML/PDF family reports.

## What It Does

- **Global + Complete Former-USSR Coverage**: National, provincial/departmental, oblast, diocesan, municipal, society, military (WWI/WWII), repression/deportation, Ostarbeiter, cemetery, newspaper, and migration sources across Europe, UK & Ireland, all 15 former Soviet republics, the Americas, and Oceania. Includes guides to African American research, Africa, Asia and every South American country
- **Analyzes historical documents across languages and scripts**: Preserves literal text, script, transliteration, translation, and normalized interpretation separately, with an anti-hallucination visual verification protocol for handwritten records and unindexed scan volumes
- **Tracks source independence & identity rigor**: Separates copies, mirrors, indexes, and multiple readings into `independence_group`s; isolates namesakes with multi-attribute matrices; builds kinship edge by edge; evaluates authorized DNA data conservatively
- **Delivers Obsidian vaults, auditable CSV registers, and standalone HTML/PDF reports**: Maintains Obsidian notes (`People`, `Places`, `Documents`, `Events`, `Research`), `PROCESS.md`, `research-state.md`, `photos/README.md`, auditable CSV registers (`scripts/evidence_audit.py` + `scripts/register_search.py`), a standalone editorial HTML report with click-to-evidence family tree (`assets/report.template.html`), and optional verified static-HTML-to-PDF export (`scripts/build_pdf.py`)
- **Shows the handwriting behind a claim**: Mark a passage in `artifact-region.csv` and cut it with `scripts/evidence_crop.py`. Each crop keeps its page view, locator and scan hash. Optional event and place registers record dates and period jurisdictions
- **Prevents false negatives & decodes garbled places**: Validates search results against unloaded JS tables, encoding traps (`windows-1251` vs. UTF-8), unapplied URL filters, and catalog-vs-book conflicts; decodes vanished/distorted place names via converging spellings
- **Triages unindexed scans & local HTR/OCR**: Includes `scripts/scan_montage.py` (column-strip contact sheets), `scripts/htr_search.py` (fuzzy multi-term search across PAGE/ALTO/JSON/TXT with diacritic & pre-reform Cyrillic normalization), and `scripts/hash_artifact.py` (SHA-256 + magic-byte verification)
- **Guides FamilySearch / MCP, archive correspondence, family interviews, & photo research**: Scoped FamilySearch MCP & unindexed film workflows, targeted archive/civil-registry requests (including named-field extracts and proof-of-kinship chains), non-leading relative interviews, and provenance-grounded photo identification and dating
- **Draws the family tree**: `scripts/family_tree.py` turns a GEDCOM file into one offline page with a printable poster: half-siblings, several marriages, adoptions and side branches, in eight languages. `scripts/ancestor_fan.py` draws the ancestors of one person as a round poster. Both hide people who may be living
- **Works conservatively with GEDCOM**: Builds evidence packets, proposes reviewable patches, cites assertions, enforces privacy redaction, and validates structure, link reciprocity, CSV register alignment (`--case-dir`), and semantic diffs with `scripts/gedcom_check.py`

## Installation

Copy or clone this directory into your runtime's skills folder:

| Runtime | Path |
|---------|------|
| Claude Code | `~/.claude/skills/genealogy-research/` (or `.claude/skills/` inside a project) |
| Codex, Copilot CLI, Gemini CLI | `~/.agents/skills/genealogy-research/` |
| Cursor | `.cursor/skills/genealogy-research/` inside the project |

```bash
# Skills CLI (Claude Code, Codex, Gemini CLI, Cursor, etc.). It needs Node.js
npx skills add https://github.com/sliday/genealogy-research

# Or clone directly, without Node.js
git clone https://github.com/sliday/genealogy-research ~/.claude/skills/genealogy-research
```

`genealogy-research.skill` is the same content zipped for Claude Code's skill importer. Rebuild it with `sh scripts/package.sh` after editing. The scripts need Python 3.9 or later. Most use only its standard library; `scripts/scan_montage.py` and `scripts/evidence_crop.py` need `Pillow` and print the install steps if it is missing.

```
genealogy-research/
├── SKILL.md
├── CHANGELOG.md
├── references/
│   ├── evidence-and-identity-protocol.md
│   ├── research-strategy-and-citations.md
│   ├── dating-estimation-and-kin-terms.md
│   ├── unindexed-scans-and-paleography.md
│   ├── search-validation-and-continuity.md
│   ├── archive-requests-interviews-photos.md
│   ├── ex-ussr-sources-and-regions.md
│   ├── worldwide-sources.md
│   ├── poland-sources.md
│   ├── germany-austria-sources.md
│   ├── france-benelux-switzerland-sources.md
│   ├── italy-spain-portugal-sources.md
│   ├── portugal-parish-records.md
│   ├── nordic-baltic-sources.md
│   ├── central-southeast-europe-sources.md
│   ├── north-america-sources.md
│   ├── australia-new-zealand-sources.md
│   ├── african-american-research.md
│   ├── africa-sources.md
│   ├── south-america-sources.md
│   ├── asia-sources.md
│   ├── uk-ireland-local-sources.md
│   ├── source-access-catalog.md
│   ├── iiif-views.md
│   ├── naming-conventions.md
│   ├── common-pitfalls.md
│   ├── family-tree-pictures.md
│   ├── gedcom-enrichment-workflow.md
│   ├── online-tree-updates.md
│   ├── gedcom-tools-catalog.md
│   ├── familysearch-and-mcp.md
│   └── vault-templates.md
├── assets/
│   ├── report.template.html
│   └── final-report.template.md
├── scripts/
│   ├── family_tree.py
│   ├── ancestor_fan.py
│   ├── gedcom_check.py
│   ├── evidence_audit.py
│   ├── register_search.py
│   ├── build_pdf.py
│   ├── htr_search.py
│   ├── scan_log.py
│   ├── scan_montage.py
│   ├── evidence_crop.py
│   ├── hash_artifact.py
│   └── package.sh
├── docs/
│   └── research-workflow.webp
├── tests/
├── maintenance/
│   ├── rank_qol.py
│   └── try_ideas.py
├── reports/
└── evals/
```

## Usage

Start a conversation with your agent in your family history project directory (keep private case data outside the skill repository). The skill triggers automatically when you:

- Share a scan, photo, or database screenshot of a historical document
- Ask about ancestors, historical jurisdictions, or family history
- Work with an Obsidian vault, CSV research registers, or GEDCOM files
- Read unindexed parish/civil/census films or draft archive requests and relative interviews

If you have no name or place yet, ask “How do we start?”. You get one first step and one question.

### Choose the scope

**Light mode** is the default for one lookup, transcription, translation or citation. You get a short answer with the source, locator and uncertainty. Ask for verbatim text alone to copy a field without commentary. The agent skips case setup unless you request it.

> My transcript says “guardian of Lina” beside Jo’s name on page 6. Can I list Jo as Lina’s father?

**Example answer**

Jo’s role as Lina’s father remains Unresolved (your transcript, p. 6). The entry identifies Jo as Lina’s guardian. Check Lina’s birth record for a named father.

**Case mode** covers longer searches, proof arguments, updates and reports. The agent checks the relevant years for [record gaps](references/search-validation-and-continuity.md#check-for-record-gaps) before a collection search. During scan runs, the agent [saves each image result](references/search-validation-and-continuity.md#save-each-image-result) in your case folder. You can resume without CSV registers. The agent saves after each image, so your app may ask for permission each time. If you want, allow this one script (`scan_log.py`) in the app's settings, and leave the questions on for all other commands.

> Check the town marriage books for 1888. Look for court copies if the originals are missing. Save the findings in my case folder.

Both modes use the same evidence rules. A blocked viewer or an unreadable page leaves a gap. Family reports start with the answer in plain language and cite the source behind it.

In either mode, the agent [asks you to complete browser verification](references/iiif-views.md#ask-for-browser-verification) when a site requires it. You get the tab or item link and the exact page to check when known.

### Example Starter Prompt

```
You are a genealogy research partner. My project is in this directory.

Region: Poland / Russian Empire partition, 19th century
Languages: Polish, Russian, Latin
Obsidian vault: vault/

I have scans of parish registers in sources/.
Start by analyzing the documents and building a research plan.
```

## What's Included

| File | Purpose |
|------|---------|
| `SKILL.md` | Core GPS methodology, language policy, workflow, helper index, and guardrails |
| `references/evidence-and-identity-protocol.md` | Source independence (`independence_group`), namesake matrices, edge-by-edge kinship, DNA protocol, privacy & redaction checklist |
| `references/research-strategy-and-citations.md` | Research plan shape, stop test for reasonably exhaustive research, stalled-line playbook (FAN, collateral lines, timeline), hypothesis test, layered citations, proof write-ups |
| `references/dating-estimation-and-kin-terms.md` | Lookup tables: Orthodox feast and fast dates, marriage seasons, Church Slavonic numerals, birth-year estimation windows, tree plausibility flags, Shared cM Project 4.0 ranges, Russian kinship, estate, and place terms |
| `references/unindexed-scans-and-paleography.md` | Navigating unindexed films, book numbering/totals, anti-hallucination visual reading protocol, record-type tactics (revisions, confessional lists, *brachnye obyski*, early ZAGS) |
| `references/search-validation-and-continuity.md` | Ruling out false-empty searches (JS shells, encoding, URL filters), catalog-vs-book reconciliation, 7-step distorted place-name decoding, multi-session & parallel coordination |
| `references/archive-requests-interviews-photos.md` | Institutional & civil-registry request drafting (`online`/`hybrid`/`offline`), non-leading family interviews, photo discovery, provenance-based identification & dating |
| `references/ex-ussr-sources-and-regions.md` | Comprehensive guide to all 15 former Soviet republics & Russian Empire: Russia (GIS UIAD, Yandex Archive Search, ZAGS *Иные сведения*, repression/rehabilitation law), Ukraine, Belarus, Moldova/Bessarabia, Habsburg Galicia/Bukovina, South Caucasus, Central Asia & 1944 deportations, WWI GWAR/POWs, WWII & Ostarbeiter/Germany |
| `references/worldwide-sources.md` | Guide for each region, search steps, services for many countries, Jewish records and DNA |
| `references/poland-sources.md` | Polish indexes, scans, search words and Geneteka icon meanings |
| `references/germany-austria-sources.md` | German and Austrian church books, emigration lists, indexes, archives and search words |
| `references/france-benelux-switzerland-sources.md` | French, Belgian, Luxembourg, Dutch and Swiss archives, indexes and search words |
| `references/italy-spain-portugal-sources.md` | Italian, Spanish and Portuguese archives, indexes and search words |
| `references/portugal-parish-records.md` | Portuguese parish books: from parish to image, missing books, name indexes, passports, image reuse |
| `references/nordic-baltic-sources.md` | Nordic and Baltic church books, indexes, newspapers and search words, with help for Norwegian farm names and Swedish household lines |
| `references/central-southeast-europe-sources.md` | Czechia, Slovakia, Hungary, Romania, the Balkans, Greece, Cyprus and Turkey, with a table of Czech archives by region |
| `references/north-america-sources.md` | United States, Canada and Mexico by state and province, with steps to find an immigrant's birthplace |
| `references/australia-new-zealand-sources.md` | Australian state and New Zealand indexes, archives and newspapers |
| `references/african-american-research.md` | Work back to 1870 and across it: Bureau, bank, pension, court and estate records, with tests for a candidate enslaver |
| `references/africa-sources.md` | African name indexes, archives and records of enslaved and liberated Africans, with coverage limits |
| `references/south-america-sources.md` | Name indexes and starting points for every South American country, with access limits and search terms |
| `references/asia-sources.md` | Open name indexes and starting points for every Asian country, with community, privacy and calendar limits |
| `references/uk-ireland-local-sources.md` | Deeper UK and Ireland county/archive/society catalog |
| `references/familysearch-and-mcp.md` | FamilySearch indexed/unindexed collections (`Explore Images`, DGS, Full-Text) and scoped FamilySearch MCP read/write/merge workflows |
| `references/source-access-catalog.md` | Official APIs, open-data protocols (IIIF, OAI-PMH, SRU), exports, manual-only services, and access rules |
| `references/iiif-views.md` | Browser checks for EAIS, ePaveldas, JBC and Szukaj w Archiwach, plus IIIF URLs and crop presets |
| `references/naming-conventions.md` | Surname, patronymic, pre-reform Cyrillic, Slavic, Germanic, Romance/Romanian, Scandinavian, Jewish, Armenian, Turkic/Caucasian patterns, and exact-match query matrices |
| `references/common-pitfalls.md` | Indexing gaps, copy-chain inflation, visual reading & encoding traps, calendar/date traps, military/repression caveats, oral-history drift |
| `references/gedcom-enrichment-workflow.md` | Conservative `.ged` enrichment: backups, evidence packets, single-parent FAM separation, calendar portability, patch gates, citations, privacy, and validation |
| `references/online-tree-updates.md` | Changes in an online tree such as Ancestry: approval, backup, one person at a time, image rights, check after each save |
| `references/family-tree-pictures.md` | Draw a whole family or the ancestors of one person from a GEDCOM file, and what to check before you share the picture |
| `references/gedcom-tools-catalog.md` | GEDCOM jobs: which tool, order, privacy and limits. The site `gedcom.tools` is gone: do not use it |
| `references/vault-templates.md` | Obsidian templates (`People`, `Places`, `Documents`, `Events`, `Research`), `PROCESS.md`, `SOURCES.md`, `research-state.md`, `photos/README.md`, `case-intake.yaml`, and CSV register headers |
| `assets/report.template.html` | Standalone print-ready, responsive, multilingual editorial HTML family-history report with click-to-evidence family tree |
| `assets/final-report.template.md` | Structured Markdown final report template audited against CSV registers |
| `scripts/gedcom_check.py` | Stdlib GEDCOM 5.5.1/7.0 checker: record counts, duplicate XREFs, dangling pointers, target-type mismatches, `INDI`↔`FAM` reciprocity, format warnings, optional `--case-dir` register cross-check, uncited assertions, possibly-living people and people without dates, login details in links, private marks, parent ages, facts that rest on another tree, baseline diffs with lost facts, dates and citations |
| `scripts/evidence_audit.py` | Stdlib CSV register scaffolder (`--init`) & auditor: referential integrity, optional region, event and place registers, malformed CSV detection, `independence_group` backing, conclusion-status discipline, `final-report.md` cross-checks, search-log linkage |
| `scripts/family_tree.py` | Draw a whole family from a GEDCOM file as one offline HTML page with search, relation labels and a poster from A4 to A0. Hides people who may be living. |
| `scripts/ancestor_fan.py` | Draw up to ten generations of one person's ancestors as a round poster. Hides people who may be living. |
| `scripts/register_search.py` | Import `manual`, `familysearch` or `gwar` leads outside the skill. Repeat imports preserve unchanged registers. Keep `blocked_pages` and `unresolved_pages` in `coverage` for partial searches. |
| `scripts/build_pdf.py` | Stdlib static-HTML validator & headless Chrome/Chromium/Edge PDF exporter (strict CSP, rejects scripts/remote images/unfilled placeholders, atomic write) |
| `scripts/htr_search.py` | Search PAGE XML, ALTO XML, JSON and TXT. Use `--locations` for line numbers. Use `--top 3` to retain three hits while you count all matches. Use `--known CSV` to test the search on names you have read on the images. Use `--people person-register.csv` to search for all people of a case. |
| `scripts/scan_log.py` | Save each image result. Find a unit with `--list-units`. Use `--unit LABEL --resume --range 006 010 --summary` for counts and gaps. |
| `scripts/scan_montage.py` | Column-strip contact-sheet builder for fast visual triage of uniform archival scans (optional `Pillow`). `--spread` puts one band of two facing pages side by side. `--tiles 2x2` cuts pages into overlapping parts for small script. `--audit-only` lists missing frame numbers. |
| `scripts/evidence_crop.py` | Cut boxes from `artifact-region.csv` with a margin, a marked page view and a source note (needs `Pillow`) |
| `scripts/hash_artifact.py` | Check file types and SHA-256 hashes. A warning names a file that looks incomplete. Look for `duplicate_of` in batch JSON before counting downloads. |
| `tests/` | Automated `unittest` suite covering all helper scripts (`python3 -m unittest discover -s tests`) |
| `evals/` | Scenario prompts with pass/fail criteria for testing agent behavior |
| [Browser tests](evals/e2e/README.md) | Check the report on desktop and phone layouts. Compare how agents judge a disputed family link. |

## Evidence checks

- Check the informant for each fact. Grade a path through the family tree apart from facts about each person.
- Compare conflicting statements and amendments with their exact locators. Keep age estimates apart from recorded dates.
- For a Markdown report with registers, use tags such as `[C-0001: Possible]`. Run `python3 scripts/evidence_audit.py --case-dir DIR --strict`. Check the line numbers for unfinished prompts in `final-report.md`.
- Run `python3 scripts/build_pdf.py --html DIR/report.html --check-only` before you share a report. Use `--family-copy` to write a copy that hides contact details, identity numbers and comments. It names the lines that it changed and the pictures to send along. The tool cannot find them all: read the whole copy for phone numbers, home addresses, names and pictures before you send it. Correct each error. Read each `Note:` line and decide: it does not stop the export. Match each numbered citation to its source link. Give each linked summary grade one matching grade in its evidence row. Send the files that the check lists together with the HTML. The PDF leaves out links to local scans, because they would show your folder names. Review the prose by hand.
- Inspect `chronology_warnings` in the JSON output of `gedcom_check.py` for events out of order, including baptism before birth. Verify the record before any edit.

## Maintenance

Update the [changelog](CHANGELOG.md) before you rebuild the skill. The package includes a copy for offline use.

We ranked [2,252 ideas by RICE](reports/qol-rice.csv) and implemented 1,706 across twenty-three reviews. See the [latest 90 changes](reports/qol-round-23.md) and their checks. We also [tested the ranking](reports/qol-ranking-review.md): 163 ideas turned out to be covered and 383 remain open.

We compare each change to the skill with the version on `main` by [running the evals](evals/README.md#compare-two-versions). A change needs a better result and no worse case. We exclude maintenance tools and reports from the distributed skill.

## Methodology

Based on the Genealogical Proof Standard (GPS):

1. **Conclusion status**: Proven / Probable / Possible / Unresolved / Disproven, based on the whole evidence body
2. **Evidence & independence analysis**: Source type, information quality, direct/indirect/negative evidence, and `independence_group` copy-chain discipline evaluated separately
3. **Planning & validation**: Document knowns, formulate bounded questions, verify technical search validity before treating zero hits as negative evidence
4. **Edge-by-edge kinship & namesake isolation**: Never jump generations or merge same-name candidates without correlated discriminating evidence
5. **API/export before scraping; strict lawful access**: Use documented interfaces and never bypass logins, CAPTCHAs, paywalls, or rate limits
6. **Patch & privacy gates**: Review relationship edits, merges, deletions, and external inquiries before execution; redact living people thoroughly before sharing
7. **Human + AI workflow**: Scripts and APIs provide reproducible artifacts and triage; humans handle restricted access, archive fees/submissions, and ambiguous judgments

## Origin & Acknowledgments

Born from a real family history project that reconstructed 8 generations (1760s–2013) across Poland, Russia, New Zealand, and the USA in two days of systematic research. Enriched with evidence-protocol, paleography/scan-triage, search-validation, correspondence, and former-USSR/Russian Empire field methodology inspired by [DenisSergeevitch/ex-ussr-kinship-research](https://github.com/DenisSergeevitch/ex-ussr-kinship-research) (MIT License). Research planning, stalled-line, and citation guidance draws on [emaynard/claude-family-history-research-skill](https://github.com/emaynard/claude-family-history-research-skill) (MIT License). Feast-date, numeral, estimation, and glossary tables draw on [igormel81/genealogy-mcp](https://github.com/igormel81/genealogy-mcp) (MIT License); shared-cM figures come from the Shared cM Project 4.0 (CC BY 4.0).

## License

MIT
