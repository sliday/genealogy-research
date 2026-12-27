# Quality of life review, 17 December 2026

[Ranked backlog](qol-rice.csv) · [Earlier review](skills-review.md) · [Original scores](https://github.com/sliday/genealogy-research/blob/597e537/reports/skills-rice.csv)

We started from `a3238b3`. We kept the 78 directory entries and their original scores for the weekly comparison. We narrowed the 35 deferred proposals to specific tasks and added 65 new ideas. This gives 100 candidates for the current skill. We chose the first 20 by score.

## Priorities

Help a family member find the answer, see the source and understand what remains uncertain. Save work when a search stops. Keep routine lookups short. Preserve the thresholds for proof, consent and access.

## Scoring

We estimated reach per 100 tasks over one quarter. We used the earlier mix of 20 extracts, 20 comparisons, 15 catalog searches and 15 scan runs. The remaining 30 include 10 GEDCOM checks, 10 narratives, five visual tasks and five DNA questions. One task can benefit from several changes.

We used `reach × impact × confidence_pct / 100 ÷ effort_hours`. We ranked by full scores, then by stable idea ID. Each row gives the acceptance check and the original search position where applicable. These are planning estimates. We have no usage telemetry.

Since 27 December 2026 a test sets the confidence of a tested idea, and several raters set the other factors. See the [ranking review](qol-ranking-review.md).

| Factor | Scale |
|---|---|
| Impact | 0.5 for convenience, 1 for a useful step, 2 for a material correction, 3 for a major error or omission |
| Confidence | 50% for a tentative benefit, 80% for a concrete gap, 100% for a directly measurable result on a fixed test |
| Effort | Estimated hours for implementation, documentation and tests |

For example, we estimated that short answers help 42 tasks. With impact 1, confidence 80% and two hours of effort, Q037 scores 16.80. We use confidence here to plan work. We never use these scores to grade a family relationship.

## Top 20

Five ideas came from the previous review. Look up Q008, Q013, Q017, Q021 and Q023 by `previous_position` in the [original scores](https://github.com/sliday/genealogy-research/blob/597e537/reports/skills-rice.csv). We kept the other 30 proposals and 50 new ideas open.

| Rank | ID | Score | Change and check |
|---:|---|---:|---|
| 1 | Q038 | 28.00 | [Name the source at hand](../SKILL.md#give-the-answer-first). Credit the family for a note about an unseen image. |
| 2 | Q023 | 25.60 | [Preserve a quotation](../references/research-strategy-and-citations.md#short-answers). Keep the question mark in “book-bndr.?”. |
| 3 | Q039 | 25.60 | [Separate reading from identity](../references/evidence-and-identity-protocol.md#5-identity-resolution--namesake-disambiguation). Keep a clear name and an Unresolved identity. |
| 4 | Q041 | 22.40 | [Bound a negative result](../references/search-validation-and-continuity.md#1-search-result-validation-preventing-false-negatives--false-hits). Separate checked frames from damage and gaps in one sentence. |
| 5 | Q036 | 20.00 | [Route by task](../SKILL.md). Keep the entry guide under 1,200 words with links to all 18 references. |
| 6 | Q043 | 19.20 | [Compare namesakes](../references/evidence-and-identity-protocol.md#5-identity-resolution--namesake-disambiguation). Lead with the different trades and missing field. |
| 7 | Q013 | 18.13 | [Explain terms once](../references/research-strategy-and-citations.md#6-proof-write-up). Explain a folio in family language. |
| 8 | Q037 | 16.80 | [Answer one field](../evals/18-short-answers-and-updates.md#one-field). Give the occupation and locator without a case file. |
| 9 | Q008 | 13.33 | [Write one line](../evals/18-short-answers-and-updates.md#abstract). Preserve the birth date, mother and act number. |
| 10 | Q021 | 12.80 | [Choose one record](../evals/18-short-answers-and-updates.md#a-second-candidate). Explain how the witness's trade would distinguish the two men. |
| 11 | Q044 | 12.00 | [Reuse a short key](../evals/18-short-answers-and-updates.md#short-citations). Give the exact line beside each claim. |
| 12 | Q046 | 12.00 | [Find a prior unit](../tests/test_scan_qol.py). List exact labels and counts without private notes. |
| 13 | Q040 | 11.73 | [Start with the change](../references/search-validation-and-continuity.md#resuming-cleanly-after-a-break). Show the prior grade, current grade, reason and consequence. |
| 14 | Q048 | 10.00 | [Speed up fuzzy search](../tests/test_htr_qol.py). Compare scores and order with the previous method. |
| 15 | Q051 | 10.00 | [Check links](../tests/test_html_qol.py). Catch missing targets and duplicate IDs before export. |
| 16 | Q052 | 10.00 | [Compare linked grades](../tests/test_html_qol.py). Flag the wrong father label without blaming the mother. |
| 17 | Q017 | 9.60 | [Ask one question](../evals/18-short-answers-and-updates.md#first-question). Request one useful starting point for a new family. |
| 18 | Q045 | 9.60 | [Summarize a scan plan](../references/search-validation-and-continuity.md#save-each-image-result). Separate pending images from missing entries. |
| 19 | Q050 | 9.60 | [Flag leftover prompts](../tests/test_report_prompts.py). Give line numbers and preserve uncertainty marks. |
| 20 | Q047 | 8.00 | [Locate text hits](../tests/test_htr_qol.py). Show one or two transcription lines and preserve existing output by default. |

Q004, a time budget for stalled lines, came next at 5.60. The cutoff depends on the work mix. With 10 scan runs instead of 15, Q047 would score 5.33 and fall below Q004.

## Verification

We tried [six fictional prompts](../evals/18-short-answers-and-updates.md). One first answer implied direct review of a family transcript. We clarified the attribution rule and repeated that prompt with a fresh reader. The second answer credited the family and kept the two men separate.

We compared Python 3.15.2 on this checkout with `a3238b3`. We took the median of five runs per version. Times exclude file access and image review.

| Local test | Before | After | Speed ratio |
|---|---:|---:|---:|
| Fuzzy distance for 1,000 lines | 197.84 ms | 35.05 ms | 5.65× |
| Search and rank 40 pages for two terms | 81.64 ms | 26.70 ms | 3.06× |

To reproduce the first test, use `random.Random(47)`. Generate 1,000 strings with `''.join(rng.choices(string.ascii_lowercase, k=80))`. Compare `substring_distance('kowalskiew', line)` for each line. Both versions gave the same distances, with a total of 6,956.

For the page test, replace the first 11 characters of every 47th line with `'kowalskiew '`, starting at index zero. Group 25 lines per page. Use `parse_terms(['kowalskiew', 'martinez'])` and `search_page` with default edit limits. Sort by descending score. Both versions found the same 22 pages with the same scores, excerpts and order.

Use [the maintenance instructions](../maintenance/README.md#improve-the-shared-skill) to add ideas and recalculate scores. Check ambiguous labels and free text by hand. The HTML check compares a card to one explicit grade in the linked relationship row.
