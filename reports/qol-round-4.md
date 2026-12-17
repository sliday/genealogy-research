# Fourth review of the genealogy skill

[Full ranking](qol-rice.csv) · [Scoring scale](qol-review.md#scoring) · [Previous review](qol-round-3.md)

We added 100 ideas to the previous 300. We kept 105 completed items out of the selection. We chose the top 59 of 295 open ideas.

We implemented 50 new ideas and nine earlier proposals. That brings the total to 164 completed and 236 open. The next fifth contains 48 ideas after rounding up.

## Selection

We estimated reach per 100 research tasks with the [original mix](qol-review.md#scoring). We used planning estimates without usage telemetry. RICE confidence measures the expected benefit of a change. It has no role in the grade of a family claim.

We used `reach × impact × confidence_pct / 100 ÷ effort_hours`. We ranked by the full score and broke ties by permanent ID. Seven proposals scored 12 at the cutoff. We selected Q305, Q323, Q325, Q326 and Q327. Q329 and Q380 remain open.

Filter `round_4_rank` to 1 through 59 for this selection. Use `rank` for all 400. We saved prior scores in `round_3_score` and preserved the earlier ranks. Run `python3 maintenance/rank_qol.py` to reproduce the full CSV. Add `--next` to preview the next group.

## Earlier estimates

We revised 13 estimates after checks on fictional data. Reach stayed constant.

| ID | Before | Now | Basis for the change |
|---|---:|---:|---|
| Q049 | 8.00 | 13.33 | We could limit stored hits with a fixed heap in 1.5 hours. |
| Q187 | 9.60 | 16.00 | We missed `AFT 1850`. We reduced effort to 1.5 hours with the shared date check. |
| Q197 | 5.00 | 10.00 | A bad encoding stopped a batch. We raised impact to 2. |
| Q226 | 4.27 | 8.00 | We confirmed ambiguous numbered links in the template. We set confidence to 100% and effort to one hour. |
| Q228 | 1.92 | 6.00 | A blank title passed inspection. We set confidence to 100% and effort to one hour. |
| Q278 | 9.60 | 20.00 | A rejection without reasons passed the audit. We set confidence to 100% and effort to 1.5 hours. |
| Q285 | 8.00 | 16.00 | Null links hid people and families without connections. We estimated one hour for both checks. |
| Q288 | 3.20 | 8.00 | A repeated child link passed. We could reuse role checks in one hour with 100% confidence. |
| Q289 | 8.00 | 16.00 | We traced missed chronology checks to one ID condition. We reduced effort to one hour. |
| Q292 | 10.67 | 16.00 | Duplicate keys erased a reading. We raised impact to 3. |
| Q294 | 10.67 | 16.00 | We found embedded NULs in a misread UTF-16 file. We estimated one hour for detection. |
| Q299 | 10.00 | 20.00 | We could reuse the match totals in half an hour. |
| Q300 | 4.27 | 16.00 | We reproduced incomplete input with successful hits. We set impact to 2, confidence to 100% and effort to one hour. |

## Changes and checks

| Area | IDs | Result |
|---|---|---|
| [Family answers](../evals/21-family-notes.md) | Q371, Q372, Q373, Q381 | Pair readings with readers and locators. Preserve doubt and punctuation. Separate a clearer letter from stronger proof of identity. |
| [Households](../references/evidence-and-identity-protocol.md) | Q374, Q378, Q379 | Keep a grouped surname, a parent's address and a later spouse separate from facts about a child. |
| [Dates](../references/dating-estimation-and-kin-terms.md#3-estimating-a-birth-year) | Q375, Q376, Q377, Q382 | Keep each age with its own estimate. Recalculate after corrections. Resolve relative dates from the writer's date. |
| [Quotations](../references/research-strategy-and-citations.md#quotations-across-sources-or-pages) | Q383, Q384 | Cite both pages of a split quote. Credit the work you saw when it quotes another source. |
| [Evidence](../tests/test_evidence_round4.py) | Q278, Q301, Q302, Q303, Q304 | Flag unexplained rejections, reliance on leads, placeholder origins or locators and malformed hashes. |
| [Conflicts](../scripts/evidence_audit.py) | Q305, Q306, Q307 | Flag conflicts within one source chain, unexplained contrary evidence and negative searches with results. |
| [Markdown](../tests/test_evidence_round4.py) | Q308, Q309, Q310, Q311 | Check padded, empty and misspelled grades. Preserve register findings if the report has invalid text. |
| [Imports](../scripts/register_search.py) | Q313, Q314, Q315, Q316 | Keep empty exports without queries out of negative evidence. Reject nonfinite numbers and ambiguous IDs before writes. |
| [Privacy](../tests/test_tree_round4.py) | Q187, Q321, Q322, Q323, Q324 | Review open ranges, both endpoints, qualified years, bare death or burial tags and uncertain death labels. |
| [Tree review](../scripts/gedcom_check.py) | Q285, Q289, Q325, Q326, Q327 | Exclude null links. Locate anonymous records by line. Check chronology, duplicate source IDs and dates with times. |
| [Tree export](../tests/test_tree_round4.py) | Q331, Q332, Q333 | Check for opposing grades. Index parent links, couples and previous person mappings in one pass. |
| [Search results](../tests/test_search_round4.py) | Q049, Q299, Q300 | Keep the requested hits in memory. Report omitted matches and incomplete input coverage. |
| [Search inputs](../scripts/htr_search.py) | Q292, Q294, Q353, Q354, Q355 | Flag duplicate fields, embedded NULs and invalid XML encodings. Reject short stems and empty alternatives. |
| [Scan logs](../scripts/scan_log.py) | Q341, Q342 | Identify the line with repeated fields or invalid Unicode without exposing family notes. |
| [Downloads](../scripts/hash_artifact.py) | Q347, Q349 | Check ZIP signatures. Continue after a file read error and return a failure code. |
| [HTML reports](../tests/test_html_qol.py) | Q361, Q362, Q363, Q367, Q368 | Check the summary target, missing or multiple grades, blank labels and numbered citations before printing. |

## Performance on fictional data

We compared Python 3.15.2 with commit `77057ba` on the same machine. We alternated versions after a warm-up. These results apply to the workloads below.

| Workload | Before | After |
|---|---:|---:|
| Peak traced allocations for 100 matches | 182,948 bytes | 39,758 bytes |
| Peak traced allocations for 5,000 matches | 7,937,754 bytes | 39,370 bytes |
| Register check for one family | 0.067 ms | 0.071 ms |
| Register check for 100 families | 6.318 ms | 1.166 ms |
| Register check for 800 families | 326.143 ms | 9.260 ms |

For search, we measured the median peak with `tracemalloc` over five runs of `--term Anna --top 3 --json`. We prepared paths from `fake0.txt` onward. Each page had one line with “Anna”, its file stem and 50 repeats of “abcdefghijklmnop”. We checked the hits and counts against the prior version. We excluded file discovery and disk access. Paths, failures and empty pages still use memory.

For trees, we measured median process CPU time across nine runs of `check_case_registers`, including CSV reads. We parsed the tree before each series. Each family had two parents, one child, one Proven spouse link and two Probable parent links. We used distinct IDs and marked all people deceased. Both versions returned zero warnings and errors.

## Reader checks

Two independent readers tried the five [fictional prompts](../evals/21-family-notes.md) with the skill. They kept the corrected birth ranges separate and preserved the writer's doubt across a page break. They also distinguished household membership from parentage and a clearer rescan from independent proof.

One reader dropped a final period. We revised the verbatim rule. A fresh reader returned `weav[?]r.` with the period intact.

## Release checks

We passed 152 tests on Python 3.15.2 and 150 on Python 3.11. The second environment lacked Pillow for two optional tests. We passed 14 Chromium checks on fictional family reports. We compared all 29 runtime files with the package and ran all eight helpers after extraction.

We used Google Nano Banana 3 on Replicate for the [workflow illustration](../docs/research-workflow.webp). We checked the four captions and three arrows at full size. We previewed the README at 930 and 390 pixels in Chrome. The small captions led us to include a text version and a full-size link.
