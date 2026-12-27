# Tenth review of the genealogy skill

[Full ranking](qol-rice.csv) · [Ranking method](qol-ranking-review.md) · [Previous review](qol-round-9.md)

We added 100 ideas to the list, which now holds 1,000. We selected 59 of the 294 open ideas, the top fifth rounded up: 32 new ones and 27 earlier proposals. The list now contains 610 completed changes, 155 covered ideas and 235 open ideas.

We also fixed two faults that a user reported from a real search. They stand outside the ranking.

## A report from a real search

A user's assistant read about 90 images of a baptism book without an index and found nothing. The report names what worked: direct reading of the registers, notes that survive a restart, and the rule to ask before an edit. It also names faults. We turned them into six prompts and asked the skill as it was, up to three answers each.

| Fault in the report | Test on a fresh prompt | What we did |
|---|---|---|
| The assistant offered to read on and did not recommend the archive request | Passed in two of three answers | The rule existed, but a long run lost it. `scan_log.py --stop-after N --then STEP` now saves a limit and repeats the next step after each image from there on. |
| The image-to-year estimate slipped more than once | Failed in two of three answers | `--year` saves a date read on an image. `--find-year` estimates another year from the nearest dated images and names dates that run backwards. |
| “No match” is no proof, above all on smudged pages | Passed | The guide says that one unread entry makes a page `partial`, and that you read the smudged pages again first. |
| The browser dropped batches of five images | Passed | The guide logs a page with a loading sign as `blocked`. |
| Hours went to a line with poor records | Passed after we corrected our own check | No change. |

The two strongest cases stay as a [permanent test](../evals/30-long-scan-search.md). In 20 answers per version, both versions passed the stop case in full, and the year case scored 93% before and 95% after. One question therefore shows no gain from the new text. The report describes a run of about 90 images, which no single question can repeat. That is why the script, and not only the guide, now keeps the limit.

## Method

Four reviewers read one group of tools each and ran every idea on small fictional files. We kept only faults that they could show, 129 after we merged repeats. Two raters from different model families then scored each idea without sight of the other scores or the ranking. We kept the best 100 and saved 29 for the next review.

`rank_qol.py --close` listed 67 ideas near the cut. Two more raters scored those. Their ratings moved eight ideas out of the top fifth and eight in, among them Q902, a privacy gap. The [ratings](qol-ratings.csv) hold each answer.

The estimates concern development priorities. They play no part in grading family claims. Filter `round_10_rank` from 1 to 59 to see the selection.

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Tree privacy](../tests/test_gedcom_check_round10.py) | Q817, Q902, Q914, Q912, Q915 | Keep people born 1924-30 and people with an unknown death date under review. List home addresses, email addresses, DNA kits and medical facts. |
| [Tree comparison and facts](../scripts/gedcom_check.py) | Q923, Q907, Q460 | List replaced baptism and burial dates, two different birth or death dates, and the line of each uncited event. |
| [Case privacy](../tests/test_evidence_audit_round10.py) | Q949, Q943, Q929, Q948, Q959, Q748 | Name people of unknown living status, also by a maiden name or surname first. Question login keys in links and an unknown or contradicted status. |
| [Case proof and ties](../scripts/evidence_audit.py) | Q733, Q853, Q933, Q934, Q843, Q935 | Question a rejected source behind a claim, a type of tie that the audit skips, impossible parent dates and a pair with two roles. |
| [Case dates and searches](../scripts/evidence_audit.py) | Q930, Q936, Q318, Q436 | Compare a sorted year with the written one. Ask for the scope and outcome of a search. List unfinished searches. |
| [Report grades](../tests/test_evidence_audit_round10.py) | Q842, Q844, Q928, Q868, Q737 | Read a grade in a list line or before the ID, and “father of” in a heading. Use one heading for open questions and ask for the preparation date. |
| [Scans](../tests/test_scan_tools_round10.py) | Q970, Q961, Q971, Q962, Q800 | Find scans cut off during download, FamilySearch image IDs read as frame numbers and login pages under an image name. |
| [Text search](../scripts/htr_search.py) | Q975, Q059, Q778, Q799, Q576 | Keep Cyrillic patterns off Latin pages. List terms without a hit. Mark a match across two words. |
| [Imports and reports](../tests/test_import_and_report_round10.py) | Q940, Q956, Q995, Q997, Q115 | Protect IDs that vault notes use. Note links to private registers and login keys before you share a report. |
| [Guides on dates, names and places](../tests/test_guides_round10.py) | Q900, Q989, Q990, Q991, Q755 | Correct the Western Trinity Sunday, the Easter of Protestant parishes and a Gaelic name. |
| [Guides on tools and sources](../tests/test_guides_round10.py) | Q992, Q969, Q944, Q898 | Name register values, the order of crop and turn, the field for a row without a record ID and services that refuse bots. |
| Guides, tested with answers | Q270, Q498, Q007, Q004, Q148, Q063 | Six prompts failed before the change. All six passed after it, with two good answers each. |

## Facts checked

| Change | Source |
|---|---|
| Western Trinity Sunday a week after Pentecost | [Trinity Sunday](https://en.wikipedia.org/wiki/Trinity_Sunday) |
| German Protestant Easter from 1700, with different dates in 1724 and 1744 | [R. H. van Gent, Utrecht University](https://webspace.science.uu.nl/~gent0113/easter/easter_text3b.htm) |
| Mairead for Margaret, Màiri for Mary | [Scottish Gaelic given names](https://en.wikipedia.org/wiki/List_of_Scottish_Gaelic_given_names) |

## Limits

- We ran 70 prompts from 30 scenarios with the old and the new skill, 819 calls plus 72 for one repeat. No prompt got better or worse beyond chance. The average stayed at 97%.
- Case 01 first fell from 92% to 84% on five answers. With 20 answers per version both stand at 87%.
- The six guide ideas failed before and passed after with two answers each. Two answers can hide chance.
- Nobody has yet used the stop point in a real search of a long book.
- The estimate for a year assumes an even pace between two dated images. Read the image to confirm it.
- The privacy checks list people and lines to review. They can miss a person whom the report names in a new way.
- Two rare report lines escape the grade check: “Proven, rather than Probable”, and a current list below a heading about earlier grades.
- The audit can list Anna Mill for review if a report says “Jan MILL, Anna Berg”. We kept that, because a missed living person is worse.
- An email address typed straight into a source line of a tree is not listed.

## Performance on fictional data

We alternated the previous version and this one on one Mac and took the best CPU time of four runs. Other programs kept the Mac busy. Read a small difference as noise.

| Test | Before | After |
|---|---:|---:|
| Check a tree of about 108,000 lines | 1.16 s | 1.28 s |
| Compare two versions of that tree | 3.11 s | 3.05 s |
| Audit 5,000 claims and a long report | 0.76 s | 0.87 s |
| Search 4,000 pages for two names | 3.76 s | 3.55 s |
| Check a report with 40,000 paragraphs | 0.47 s | 0.48 s |
| Hash 3,000 files | 0.24 s | 0.24 s |

A save to a scan log of 20,000 images takes 0.10 s in place of 0.05 s.

## What you may notice

- `evidence_audit.py --strict` can warn on a case that passed before, such as one with a blank `result_status` or a login key in a link.
- The audit now reads grades in list lines and before an ID. A wrong grade there is an error.
- `gedcom_check.py` keeps more people under privacy review, and an age or a cause without a date or place no longer confirms a death. Two of its headings have new words.
- `scan_montage.py --audit-only` fails on a scan that was cut off, and on a FamilySearch image ID without a frame number.
- Search results can say “crosses words, check the image”.
