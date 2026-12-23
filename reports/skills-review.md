# Genealogy skill review, 16 December 2026

We reviewed all 78 [genealogy search results](https://www.skills.sh/?q=genealogy) from 35 sources. We adopted 16 improvements. The highest priorities concern who supplied a fact, earlier source decisions and uncertain links in a family tree.

- [Original 78 proposals and scores](https://github.com/sliday/genealogy-research/blob/c1c8e7c/reports/skills-rice.csv)
- [Original inventory](https://github.com/sliday/genealogy-research/blob/c1c8e7c/reports/skills-snapshot.json)
- [Latest review](qol-round-5.md) and [current inventory](https://github.com/sliday/genealogy-research/blob/597e537/reports/skills-rice.csv)
- [Ranking and eval procedure](../maintenance/README.md)

## Scope and method

We matched the browser results with the [public search response](https://www.skills.sh/api/search?q=genealogy&limit=1000). We read the published instructions, including the hidden continuation on 69 pages. A second live scan matched all 78 texts. We did not install or run the listed skills. This comparison covers their directory text. Authors may ship other material in their repositories.

We compared each idea against [our starting version](https://github.com/sliday/genealogy-research/tree/e20b57c). We kept light mode, the proof rules, human verification and private records. We wrote our own examples and code. The ranking measures potential improvements here. It does not rate entire products or their authors.

| Decision | Count | Reason |
|---|---:|---|
| Implemented | 16 | Top fifth of the full search, rounded up |
| Defer | 35 | Additional value at lower estimated benefit per hour |
| Overlap | 3 | Another proposal covers the same behavior |
| Mirror | 6 | Another listing has the same normalized text |
| Outside | 17 | No distinct family research task in scope |
| Baseline | 1 | Our own listing |

We found 72 distinct texts after removing markup and normalizing whitespace. Search positions 12/17, 18/19/67, 57/68, 60/72 and 69/77 share text within each group. We counted each idea once and kept each ID for later checks. Equal text does not establish authorship.

## RICE assumptions

We adapted [Intercom’s RICE method](https://www.intercom.com/blog/rice-simple-prioritization-for-product-managers) to small changes. For each proposal, we calculated `reach × impact × (confidence_pct / 100) / effort_hours`. We sorted by the full score and broke ties by original search position. We show two decimal places. We used `ceil(78 × 0.20) = 16` before exclusions.

| Factor | Estimate |
|---|---|
| Reach | Relevant cases per hypothetical quarter of 100 tasks |
| Impact | 3 for a major false conclusion or omission, 2 for a material correction, 1 for a useful step, 0.5 for convenience |
| Confidence | 80% for a concrete gap with a direct test, 50% for a more tentative benefit or specialist dependency |
| Effort | Estimated person-hours for a useful change, documentation and verification |

We assumed 20 record extracts, 20 comparisons, 15 catalog searches, 15 scan runs, 10 GEDCOM reviews, 10 narratives, 5 visual tasks and 5 DNA cases. A change can help across categories. We estimated reach and effort without product analytics. We used install counts for context alone. For rows without a distinct proposal, we recorded zeroes and skipped division.

For example, the informant check could help 20 extracts, 20 comparisons and five narratives. Its score is `45 × 2 × 0.8 / 2 = 36`. Our starting guide asked who supplied each fact. It lacked a specific rule for an unnamed informant on a signed form.

The cutoff depends on the case mix. At eight cemetery cases, the inscription proposal scores 6.40 instead of 3.20. It would displace the two-sided card check at 5.60. Revisit that choice if cemetery work grows.

## What changed

The source column links to the public instructions. The last column links to the local adaptation. Use the CSV for individual assessments of the other 62 results.

| Rank | Source | RICE | Test the change |
|---:|---|---:|---|
| 1 | [GRA](https://www.skills.sh/digitalarchivst/open-genealogy/gra) | 36.00 | [Keep an unattributed birthplace separate from the doctor’s signature.](../references/evidence-and-identity-protocol.md#2-artifact-assessment) |
| 2 | [Family Tree Kit](https://www.skills.sh/elboletaire/family-tree-kit/genealogy-research) | 24.00 | [Check prior exclusions and match the physical entry across URLs.](../references/evidence-and-identity-protocol.md#3-source-independence-independence_group) |
| 3 | [Family tree research](https://www.skills.sh/tomerbod/family-tree-research/family-tree-research) | 24.00 | [Limit a path to its weakest link without downgrading an ancestor’s birth.](../references/evidence-and-identity-protocol.md#grade-the-full-path) |
| 4 | [Family history notes](https://www.skills.sh/phillips-jon/note-taking-skills/family-history-notes) | 19.20 | [Compare conflicting years with both locators and a test for namesakes.](../references/evidence-and-identity-protocol.md#compare-conflicting-accounts-in-one-note) |
| 5 | [Data modeling](https://www.skills.sh/jonaseck2/slaktforskning/data-modeling) | 17.60 | [Derive an interval from an age and retain the formula and inputs.](../references/evidence-and-identity-protocol.md#keep-calculations-traceable) |
| 6 | [OCR and HTR](https://www.skills.sh/digitalarchivst/open-genealogy/ocr-htr-transcription-tool) | 16.00 | [Preserve insertions, deleted words and uncertain text across two copies.](../references/unindexed-scans-and-paleography.md#exact-transcription-and-optional-reading-copy) |
| 7 | [Genealogy Eyes](https://www.skills.sh/digitalarchivst/open-genealogy/genealogy-eyes) | 14.40 | [Separate a stamp, a caption and a family attribution.](../references/archive-requests-interviews-photos.md#identification-rules) |
| 8 | [Fact Narrator](https://www.skills.sh/digitalarchivst/open-genealogy/fact-narrator) | 10.00 | [Detect a status change in a tagged Markdown summary.](../scripts/evidence_audit.py) |
| 9 | [Family Migration Story](https://www.skills.sh/f/family-migration-story/family-migration-story) | 9.60 | [Distinguish a border change from a trip or a personal motive.](../references/research-strategy-and-citations.md#migration-and-place-history) |
| 10 | [PDF Conversion Tool](https://www.skills.sh/digitalarchivst/open-genealogy/pdf-conversion-tool) | 9.60 | [Check row order and image-only pages before a negative result.](../references/unindexed-scans-and-paleography.md#mixed-pdfs) |
| 11 | [Deep Research](https://www.skills.sh/tamvodopad/genealogy-deep-research/genealogy-deep-research) | 9.00 | [Detect frames outside the log, apart from known incomplete images.](../scripts/scan_log.py) |
| 12 | [Image Citation Builder](https://www.skills.sh/digitalarchivst/open-genealogy/image-citation-builder) | 8.00 | [Trace edits from the inspected crop to the last known source.](../references/archive-requests-interviews-photos.md#storage-rights-and-privacy) |
| 13 | [Facts Extractor](https://www.skills.sh/digitalarchivst/open-genealogy/facts-extractor) | 8.00 | [Record an amendment without replacing unrelated facts.](../references/evidence-and-identity-protocol.md#distinguish-a-source-amendment-from-a-revised-reading) |
| 14 | [Rodovid Case](https://www.skills.sh/4l1ce/rodovid/rodovid-case) | 8.00 | [Disclose exposure to the index and verify the same entry.](../references/unindexed-scans-and-paleography.md) |
| 15 | [Genealogy Analyzer](https://www.skills.sh/tamvodopad/claude-code-skill-genealogy-analyzer/genealogy-analyzer) | 6.00 | [Flag reversed dates for one person without imposing local marriage customs.](../scripts/gedcom_check.py) |
| 16 | [Draft cards](https://www.skills.sh/digitalarchivst/open-genealogy/world-war-2-draft-card-extraction-and-analysis) | 5.60 | [Check identifiers on both sides and distinguish contacts from relatives.](../references/unindexed-scans-and-paleography.md) |

## Verification and next decisions

Run the [automated tests](../tests/) for score order, duplicate handling, weekly rotation, partial dates, missing frames and report tags. Use [scan recovery](../evals/15-quick-lookup-and-scan-recovery.md) to check continuity.

We tested four fictional prompts with agents that could read the local skill. We withheld the evaluation criteria.

| Trial | Observed result |
|---|---|
| [Mixed evidence](../evals/16-mixed-evidence-and-paths.md) | The first summary preserved uncertainty but omitted inline tags. We added an example to the main guide. A fresh agent used both tags and kept the grandmother link Possible. |
| Conflict and migration | The agent derived the full birth interval, sought independent birth entries and left the journey open. |
| [Image integrity](../evals/17-image-and-text-integrity.md) | The agent kept A17 and B17 separate and requested visual checks for both PDF pages. |
| Transcription | The agent preserved the deletion and insertion. It flagged prior exposure to the index. |

These trials used descriptions of sources. They measure responses to the prompts. They cannot establish accuracy on unseen handwriting or real family trees.

The Markdown audit checks explicit tags, sections and register tables. Read plain prose and HTML yourself. Compare the family summary with the evidence before release. A chronology warning requires a source check. A complete image log cannot establish that an archive holds the entire period.

Revisit [cemetery inscriptions](https://www.skills.sh/digitalarchivst/open-genealogy/cemetery-transcriber), [uncited people](https://www.skills.sh/jasiek/genealogy-plugin/research-person) and [regional source maps](https://www.skills.sh/4l1ce/rodovid/source-map-ua) first. Check local holdings before generalizing a regional rule. Keep DNA uploads, third-party services and public tree changes subject to the existing approval rules.
