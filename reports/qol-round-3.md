# Third review of the genealogy skill

[Full ranking](qol-rice.csv) · [First review](qol-review.md) · [Second review](qol-round-2.md)

We retained the 200 earlier ideas and added 100. We excluded the 56 completed items. We selected 49 of 244 open proposals, the top fifth rounded up.

We implemented 42 new ideas and seven earlier ones. That brings the total to 105 completed and 195 open. The next fifth contains 39 ideas.

## Reproduce the selection

We used the [original estimates and scale](qol-review.md#scoring) for the mix of research tasks. We estimated reach per 100 tasks, without usage telemetry. We calculated `reach × impact × confidence_pct / 100 ÷ effort_hours`. RICE confidence concerns the proposed improvement. It does not grade evidence.

We sorted by the full score, then by permanent ID. Six ideas tied at 10⅔. We selected Q188, Q225, Q286 and Q287. Q292 and Q294 fell below the cutoff.

Use `rank` for the whole list. Filter `round_3_rank` to 1 through 49 for this selection. Use `first_rank`, `first_score`, `round_2_rank` and `round_2_score` to check earlier reviews. Run `python3 maintenance/rank_qol.py` to recalculate the order. Add `--next` to preview the next group.

## Changes to earlier estimates

We changed nine estimates after local checks. We kept reach constant.

| ID | Before | Now | Observation and change |
|---|---:|---:|---|
| Q057 | 4.80 | 12.00 | We could not tell which half of a spread we saw. We raised impact to 2 and confidence to 100%. |
| Q107 | 2.40 | 8.00 | We reproduced a crash on a malformed candidate. We set impact to 2, confidence to 100% and effort to 1.5 hours. |
| Q172 | 6.40 | 12.00 | We passed a strong relationship through the audit despite a refuted claim. We set confidence to 100% and effort to two hours. |
| Q187 | 6.40 | 9.60 | We missed a privacy check for `AFT 1850`. We set confidence to 100% and effort to 2.5 hours. |
| Q188 | 4.27 | 10.67 | We reproduced a missing warning for an impossible date. We set confidence to 100% and effort to 1.5 hours. |
| Q189 | 12.00 | 24.00 | We traced missed changes to one exclusion of root records. We reduced effort to one hour. |
| Q191 | 12.00 | 16.00 | We could reuse the normalized search patterns to detect overlap. We reduced effort to 1.5 hours. |
| Q193, Q194 | 8.00 | 12.00 | We missed entire pages with text at word level or in `PlainText`. We raised impact to 3 for both. |

Q107 and Q187 remain open. Check malformed FamilySearch candidates before import. Review open date ranges by hand before you share a tree.

## Changes and checks

| Area | IDs | Result |
|---|---|---|
| [Family answers](../evals/20-portable-claims.md) | Q231, Q232, Q241 | Distinguish a lack of proof from contrary evidence. Put the grade and locator with each fact. |
| [Translations](../references/unindexed-scans-and-paleography.md) | Q233, Q234, Q235, Q239 | Preserve editorial brackets, uncertain letters and partial dates. Count two readings of one entry as one source. |
| [Parentage and signatures](../references/evidence-and-identity-protocol.md) | Q236, Q237, Q238 | Distinguish a blank from an explicit statement. Avoid inferring parentage from a surname or literacy from a proxy signature. |
| [Search corrections](../references/search-validation-and-continuity.md) | Q242, Q243 | Withdraw an invalid filter. Distinguish a missed index match from a search of the pages. |
| [Register checks](../tests/test_proof_round3.py) | Q271, Q272, Q273, Q274 | Flag broken CSV quotations, ambiguous headers, separators in IDs and collisions between claims and relationships. |
| [Proof](../scripts/evidence_audit.py) | Q172, Q275, Q276, Q277 | Count equivalent group names once. Exclude unknown groups. Flag missing grades and strong relationships that cite refuted claims. |
| [Report checks](../tests/test_proof_round3.py) | Q279, Q280 | Check a current grade even after an earlier grade or inside Markdown emphasis. |
| [Imports](../scripts/register_search.py) | Q211, Q212, Q213, Q214 | Preserve a single name. Reject duplicate JSON keys, broken CSV quotations and missing columns before writes. |
| [Scan sheets](../tests/test_input_round3.py) | Q057, Q201, Q202, Q203, Q204 | Keep side labels and padded frame numbers visible. Catch duplicates before sampling. Separate output from source scans. |
| [Transcription search](../tests/test_search_round3.py) | Q191, Q193, Q194, Q291, Q298 | Reject overlapping terms. Read text within one page, including word entries and plain text. Reuse matches for repeated lines. |
| [Tree comparisons](../tests/test_tree_round3.py) | Q188, Q189, Q281, Q286, Q287 | Check impossible dates, root changes, reserved IDs and escaped text. Skip comparisons with parse errors or duplicate IDs. |
| [Privacy](../references/gedcom-enrichment-workflow.md) | Q282, Q283, Q284 | Require a positive review period. Check competing birth dates. Identify christenings and baptisms by event. |
| [Family reports](../evals/e2e/tests/report.e2e.ts) | Q221, Q222, Q224, Q225 | Keep the relationship and grade visible on phones. Link the grade to evidence. Omit unsupported connectors. Separate testimony from grades. |
| [HTML checks](../tests/test_html_qol.py) | Q223 | Compare a linked summary grade with its evidence before export. |

## Results on fictional cases

We ran four prompts from [evaluation 20](../evals/20-portable-claims.md) with the skill. Readers left paternity and literacy open, preserved the uncertain year and withdrew an invalid absence claim. One reader put a grade in a separate sentence. We revised the instructions. A fresh reader kept both grades and locators with their claims.

> Ada lived in West End (Probable, my copy of the parish list, row 11).

We passed all 121 tests on Python 3.15.2. On Python 3.11, we passed 119 and skipped two tests that require Pillow. We compared the 29 packaged files with the source files, byte for byte.

We passed 14 Chromium checks at 1280 × 900 and 390 × 844. The narrow viewport simulates a phone.

## Search performance

We compared local CPU time against the second review on Python 3.15.2. We verified identical scores, excerpts and locations on 700 synthetic pages with multiple scripts.

| Text per page | Before | After | Change in median CPU time |
|---|---:|---:|---:|
| Five lines repeated 20 times | 84.020 ms | 28.203 ms | 66% less |
| 100 distinct lines | 88.792 ms | 89.865 ms | 1.2% more |

Prepare both samples before you measure CPU time.

```python
import random
import string
from scripts.htr_search import parse_terms, search_page

rng = random.Random(298)
unique = [["".join(rng.choices(string.ascii_lowercase, k=20))] for _ in range(100)]
repeated = unique[:5] * 20
terms = parse_terms(["Kowalski"])
```

Measure 100 calls to `search_page("A", lines, terms, None)` per run. Alternate versions after five calls. Compare the medians of 11 runs. These figures describe text search on this sample. They exclude image recognition and downloads.
