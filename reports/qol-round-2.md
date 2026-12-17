# Second review of the genealogy skill

[Full ranking](qol-rice.csv) · [First review](qol-review.md)

We kept the first 100 ideas and added 100. We excluded the 20 completed items from selection. The top fifth of 180 open ideas gives 36 changes in this round.

We prioritized mistakes that change a family conclusion, then time saved on repeated tasks. We kept the first review's task mix and RICE scale. Reach and effort are estimates.

## Reproduce the selection

We used `reach × impact × confidence_pct / 100 ÷ effort_hours`. We ranked by the full score and broke ties by permanent idea ID. See [the scale and example](qol-review.md#scoring). Confidence measures our evidence for a proposed change. It says nothing about a family claim.

Read `rank` for the full list and `round_2_rank` for this selection. Use `first_rank` and `first_score` to reconstruct the earlier order. We kept each earlier estimate except for two changes in transcription search.

| ID | Before | Now | Reason |
|---|---:|---:|---|
| Q060 | 4.80 | 16.00 | We reproduced a search for Li or Lee that silently dropped Li and labeled Lee as Li. |
| Q049 | 2.67 | 8.00 | We confirmed that the helper kept all page results in memory even for a short requested list. |

For both proposals we revised impact from 1 to 2 and confidence from 80% to 100% after direct checks. Estimated effort fell from 2 to 1.5 hours for Q060 and from 3 to 2.5 for Q049. Reach stayed at 12 and 10 tasks.

Q113, Q189 and Q191 tied at 12.00 for the last place. Q113 won on ID. We completed 35 new ideas and one earlier proposal, Q060. We kept 144 open ideas for later review. Preview the next group with `python3 maintenance/rank_qol.py --next`.

## Changes and checks

| Area | IDs | Result |
|---|---|---|
| [Short answers](../evals/19-multiple-claims-and-partial-evidence.md) | Q131, Q132, Q133, Q135 | Distinguish the recorded statement from each conclusion. Preserve kinship direction and pair each date with its event. |
| [Cropped records](../references/unindexed-scans-and-paleography.md#3-visual-verification-protocol-anti-hallucination-for-handwriting) | Q134, Q137 | Separate blank, unreadable and missing fields. Request the smallest useful addition. |
| [Corrections](../references/search-validation-and-continuity.md#resuming-cleanly-after-a-break) | Q136 | Report the affected facts and reopen searches that depended on the error. |
| [Lead imports](../tests/test_leads_and_downloads.py) | Q101, Q105, Q106 | Keep private cases outside the skill. Flag incomplete searches and refuse ambiguous CSV headers. |
| [Batch imports](../scripts/register_search.py) | Q102, Q103, Q104 | Index source keys once, allocate IDs in sequence and leave unchanged registers intact. |
| [Downloads](../scripts/hash_artifact.py) | Q121 | Identify byte-for-byte copies in a batch without merging records. |
| [Search](../tests/test_search_round2.py) | Q060, Q192, Q195, Q199 | Reject short alternatives and unsafe edit limits. Join two more hyphen forms. Check for exact matches before fuzzy comparison. |
| [Evidence](../tests/test_proof_round2.py) | Q171, Q173, Q174 | Flag repeated hashes across groups, unsupported Probable links and sources on both sides of a claim. |
| [Register links](../scripts/evidence_audit.py) | Q175, Q176, Q177, Q178 | Find self-links, missing person or source references and duplicate or blank search IDs. |
| [Tree structure](../tests/test_tree_round2.py) | Q181, Q182, Q183, Q184 | Detect broken lines, bad pointers and conflicting roles. Check missing identifiers by GEDCOM version. |
| [Citations and privacy](../references/gedcom-enrichment-workflow.md) | Q185, Q186 | Check for empty citations. Keep recent births under review when the only death marker is negative. |
| [Family reports](../evals/e2e/tests/report.e2e.ts) | Q111, Q112 | Highlight the selected citation and wrap long references and labels on small screens. |
| [HTML checks](../tests/test_html_qol.py) | Q113, Q114 | Check references to accessible labels and descriptions. Catch unfinished titles. |
| [Markdown checks](../tests/test_proof_round2.py) | Q179 | Read the Status column even when another grade appears in the rationale. |

## Local evidence

Three fresh readers answered the fictional prompts in [evaluation 19](../evals/19-multiple-claims-and-partial-evidence.md). They distinguished the two April dates, named the missing wage column and reopened the June search. We tested the report in Chromium at 1280 × 900 and 390 × 844. The narrow viewport simulates a phone.

We measured local medians with Python 3.15.2. The baseline uses the first review's code. These results apply to the specified workloads.

| Task | Before | After | Sample |
|---|---:|---:|---|
| Repeat the same import | 19.66 ms | 6.19 ms | Five runs of 600 fictional manual leads |
| Search with a late exact hit | 86.665 ms | 27.793 ms | Nine runs of 200 pages each |
| Search without a hit | 87.867 ms | 87.936 ms | Same test with 81 unrelated lines |

For imports, use one local manual query with IDs 0 through 599 and titles “Example 0” through “Example 599”. Load the batch once before timing. Verify that every repeat returns the same IDs and adds zero leads or searches.

For search, parse “Kowalski” once. Call `search_page` with default limits on 80 lines of “another unrelated entry” followed by “Kowalski”. For the control, replace the last line with the unrelated text. Alternate the order of the two versions. We also compared scores, excerpts and locations on 700 synthetic pages with multiple scripts.

Keep human review for a page with several entries. Matching hashes establish identical bytes. A scan can contain different records, and two different images can show the same record.
