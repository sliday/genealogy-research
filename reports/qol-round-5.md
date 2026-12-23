# Fifth review of the genealogy skill

[Full ranking](qol-rice.csv) · [Scoring scale](qol-review.md#scoring) · [Previous review](qol-round-4.md)

We retained the earlier 400 ideas and added 100. We excluded 164 completed changes. We selected 68 of the 336 open ideas, the top fifth rounded up.

We implemented 50 new ideas and 18 earlier proposals. The full list now contains 232 completed changes and 268 open ideas.

## Directory review, 17 December 2026

We checked the [genealogy search](https://www.skills.sh/?q=genealogy) through its [public results](https://www.skills.sh/api/search?q=genealogy&limit=1000). We retrieved the instructions for all 109 listings from 37 sources. We compared the text after whitespace normalization. We found 103 distinct texts. All 78 previous texts matched. Three install counts changed. We ran no third-party skills.

We linked each of the 31 additions to one proposal in the [directory ranking](https://github.com/sliday/genealogy-research/blob/597e537/reports/skills-rice.csv). We implemented 21 of those proposals. We kept the rest for later review. The [snapshot](https://github.com/sliday/genealogy-research/blob/597e537/reports/skills-snapshot.json) retains the page hashes and topic labels for the [weekly check](../maintenance/README.md).

| Published guidance | Our adaptation |
|---|---|
| [Database searches](https://www.skills.sh/ilenkov4you/claude-genealogy-skills/genealogy-db-search) and [catalogs](https://www.skills.sh/ilenkov4you/claude-genealogy-skills/genealogy-sources-catalog) | Check who qualifies for inclusion. Give a catalog route without guessing a URL. |
| [Quick transcription](https://www.skills.sh/rfsbraz/genealogy-agent-skills/genealogy-transcribe-quick) and [archive transcription](https://www.skills.sh/ilenkov4you/claude-genealogy-skills/archive-transcription) | Bound the entry before extraction. Verify names and dates before excluding someone. |
| [Historical translation](https://www.skills.sh/rfsbraz/genealogy-agent-skills/genealogy-historical-translation) and [identity](https://www.skills.sh/rfsbraz/genealogy-agent-skills/genealogy-identity-resolution) | Distinguish a readable term from an uncertain relationship. Test facts that separate namesakes. |
| [Document processing](https://www.skills.sh/rfsbraz/genealogy-agent-skills/genealogy-document-processing) and [OCR](https://www.skills.sh/ilenkov4you/claude-genealogy-skills/bulk-ocr) | Verify a page after frame numbers change. Supply a separate search form for each script. |
| [Reporting](https://www.skills.sh/rfsbraz/genealogy-agent-skills/genealogy-reporting) and [origin research](https://www.skills.sh/rfsbraz/genealogy-agent-skills/genealogy-origin-source-discovery) | Explain the missing link beside the grade. Keep citizenship, birthplace and ancestry separate. |

We rank opportunities for this skill. A directory row records one proposal per listing. Its permanent `position` links to `previous_position` in the backlog. The `directory_position` column records the latest search order. We preserved the [original scores](skills-review.md) and updated five earlier decisions to reflect later work.

## Selection

We used the [original mix](qol-review.md#scoring) of 100 hypothetical tasks per quarter. We estimated reach, impact, confidence and hours without usage data. We calculated `reach × impact × confidence_pct / 100 ÷ effort_hours`. These estimates concern development priorities. They play no part in grading family claims.

We sorted by the full score and then by permanent ID. Eighteen candidates tied at 12.00. Fourteen fit before the cutoff at Q446. Q448 starts the next group. Filter `round_5_rank` from 1 to 68 to see the selection. Use `round_4_score` to check earlier estimates. Run `python3 maintenance/rank_qol.py` to reproduce the full ranking. Add `--next` to preview the next 54 proposals.

## Earlier estimates

We revised 18 earlier estimates after checks with fictional records. Reach stayed constant. We kept Q123 open.

| ID | Before | Now | Reason |
|---|---:|---:|---|
| Q107 | 8.00 | 12.00 | We traced a null record reference to one candidate. One hour covers the field and row checks. |
| Q109 | 4.27 | 12.00 | We reproduced silent reuse of a changed snapshot. We raised impact to 3 and confidence to 100%. We estimated two hours. |
| Q123 | 2.00 | 10.00 | A byte order mark hid an HTML response. We estimated half an hour at 100% confidence. |
| Q197 | 10.00 | 20.00 | One check before file discovery replaces a failure per file. We estimated half an hour. |
| Q205 | 4.27 | 16.00 | We reproduced unusable contrast settings. We set impact to 2 and confidence to 100% for one hour. |
| Q219 | 3.73 | 14.00 | We reproduced silent selection of the first matching key. We estimated one hour at 100% confidence. |
| Q288 | 8.00 | 16.00 | A duplicate child passed the reciprocal checks. We raised impact to 2. |
| Q293 | 6.00 | 12.00 | One invalid row prevented review of the page. We raised impact to 2. |
| Q295 | 4.80 | 12.00 | A successful match hid an empty folder. We estimated one hour at 100% confidence. |
| Q312 | 2.00 | 12.00 | A test with 200 prefixes exposed repeated scans. We set impact to 2 and effort to one hour. |
| Q328 | 10.00 | 15.00 | Two candidates for one spouse role passed the cross-check. We raised impact to 3. |
| Q329 | 12.00 | 24.00 | We could reuse the event list for both tags in half an hour. |
| Q330 | 8.00 | 12.00 | We could reuse existing date bounds for both rites in one hour. |
| Q334 | 8.00 | 12.00 | A blank ID could clear an exported link. We raised impact to 3. |
| Q335 | 8.00 | 12.00 | An incomplete quotation could clear an exported link. We raised impact to 3. |
| Q343 | 10.67 | 16.00 | A padded identifier split one review in two. One hour covers both fields. |
| Q348 | 10.67 | 16.00 | We found a login page in a test CSV. One hour covers the shared signature check. |
| Q356 | 8.00 | 12.00 | We measured repeated work for one query. One hour covers bounded reuse. |

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Quick answers](../SKILL.md) | Q463, Q476, Q486 | Answer one field in context. Attribute unseen material. Skip setup questions. |
| [Family reports](../assets/final-report.template.md) | Q469, Q475 | Explain the missing link. Omit unsupported motives and dialogue. |
| [Kinship](../references/dating-estimation-and-kin-terms.md) | Q380, Q481, Q483 | Keep the literal kin term. Distinguish ambiguous meanings from unreadable text. Preserve guardianship. |
| [Namesakes](../references/evidence-and-identity-protocol.md) | Q473, Q477, Q480 | Keep origin claims separate. Retain rival villages. Discount shared traits. |
| [Planning](../references/research-strategy-and-citations.md) | Q466, Q472 | Predict results for both candidates. Distinguish a budget limit from a complete search. |
| [Discovery](../references/search-validation-and-continuity.md) | Q461, Q462, Q465 | Check the eligible population. Give a browse route. Label unverified suggestions. |
| [Handwriting](../references/unindexed-scans-and-paleography.md) | Q471, Q484, Q490, Q493 | Check decisive strokes and digits. Cite the heading and any correction separately. |
| [Corrections](../references/search-validation-and-continuity.md#resuming-cleanly-after-a-break) | Q464, Q485 | Match physical pages after a rescan. Trace stale statements into reports and trees. |
| [Search](../tests/test_search_round5.py) | Q197, Q293, Q295, Q402, Q403, Q404, Q489 | Check the encoding, fields and row. Report unsupported pages and empty folders. Supply cross-script variants. |
| [Search speed](../scripts/htr_search.py) | Q356, Q401 | Reuse pattern masks. Skip decomposition for ASCII. Preserve results and tie order. |
| [Scans and files](../tests/test_search_round5.py) | Q205, Q343, Q348, Q411, Q412, Q416 | Check contrast, frame limits and log IDs. Distinguish HTML from data exports. Check Office signatures. |
| [Evidence](../tests/test_evidence_round5.py) | Q421, Q422, Q423, Q426, Q430 | Reject reliance on leads. Review missing reasons and blocked searches before a negative conclusion. |
| [Relationships](../scripts/evidence_audit.py) | Q424, Q425 | Flag circular parent claims and opposing grades for the same relationship. |
| [Report audit](../tests/test_evidence_round5.py) | Q312, Q427, Q428, Q429 | Check plain labels and doubtful grades. Skip bare years. Search all ID prefixes together. |
| [Imports](../scripts/register_search.py) | Q107, Q109, Q219, Q431, Q432, Q433 | Identify invalid fields before writes. Verify stored hashes. Stop on duplicate snapshot keys. |
| [Tree structure](../tests/test_tree_round5.py) | Q288, Q328, Q443, Q453 | Report duplicate children, competing spouses, spaced identifiers and unreadable files. |
| [Tree evidence](../scripts/gedcom_check.py) | Q329, Q330, Q444, Q445, Q446 | Check wills, probate, baptism and dates with times. Keep uncertain birth dates and conflicting death markers under privacy review. |
| [Tree export](../tests/test_tree_round5.py) | Q334, Q335, Q441, Q442, Q452 | Catch incomplete quotations, duplicate headers, blank IDs and list separators before matching relatives. |

## Verification

Three fresh readers each answered two [fictional questions](../evals/22-record-scope.md) with the skill. Three other readers answered the same questions without it. Both groups kept the year and the groom's identity open. With the skill, readers also cited the separate heading and flagged prior searches that depended on the disputed year. This small comparison tests specific behaviors. It cannot establish an overall accuracy rate.

We ran 180 Python tests on Python 3.15.2 and 14 Chromium checks across desktop and phone layouts. We tested all eight helpers from the unpacked skill. We checked the README diagram at 930 and 390 pixels. We used Google Nano Banana 3 on Replicate for the diagram.

## Performance on fictional data

We compared warm runs with [the previous version](https://github.com/sliday/genealogy-research/tree/c1c8e7c) on one Mac with Python 3.15.2. We alternated versions and measured median CPU time. These tests exclude network and archive access.

| Test | Before | After | Result check |
|---|---:|---:|---|
| Search 1,000 ASCII lines five times for one name | 21.08 ms | 14.48 ms | Same matches, 31% less CPU time |
| Audit a 65,579-byte report with 200 distinct ID prefixes | 139.56 ms | 1.25 ms | Same 200 missing IDs in order |

For the [page search](../scripts/htr_search.py), use `random.Random(44)`. Draw 15 lowercase ASCII letters per line with `choices`. Pass each line as a single variant to `search_page`. Use `parse_terms(["Kowalski"])` and one edit. Time five passes per sample for 11 samples. The table gives the time for all five passes.

For the report, use the [custom prefix fixture](../tests/test_evidence_round5.py) in `test_custom_prefixes_keep_error_order_and_ignore_years`. Time the first `audit_markdown_report` call on that text seven times after warmup. Compare the error lists before you compare times.
