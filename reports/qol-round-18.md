# Eighteenth review of the genealogy skill

[Full ranking](qol-rice.csv) · [Ranking method](qol-ranking-review.md) · [Previous review](qol-round-17.md)

This review answers two open requests of users: [issue 30](https://github.com/sliday/genealogy-research/issues/30) about access to FamilySearch, and [issue 31](https://github.com/sliday/genealogy-research/issues/31) with field notes from Austrian Galicia. It also covers work that people do every day: long reads of parish books, Portuguese records, trips to an archive and changes in an online tree.

We added 100 ideas. The list now holds 1,752. We selected 84 of the 418 open ones, the top fifth, and built 83 of them. We built six more that users need, although their scores were lower. 1,260 changes are complete, 163 ideas are covered and 329 remain open.

## Method

We tried most ideas on fictional files, or gave them to an agent as a question, before any change. Raters from two model families scored each new idea without sight of the other scores. Two more raters scored the ideas near the cut. The [ratings](qol-ratings.csv) hold each answer.

We did not build Q1028, a check of event order for `BEF`, `AFT` and `BET` dates. Four older test files require that the check stays silent on such dates, and we kept that rule.

The nine ideas for the search in transcriptions came in a later pull request, because a review found faults in them first.

The estimates concern development priorities. They play no part in grading family claims. Filter `round_18_rank` from 1 to 84 to see the selection. The six extra ideas are Q1664, Q1676, Q1677, Q1696, Q1702 and Q1703.

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Long reads](../tests/test_flow_round18.py) | Q1653, Q1654, Q1655, Q1656, Q1657, Q1658, Q1659, Q1661, Q1662, Q1663, Q1667, Q1668, Q1163, Q1158 | Read to the agreed end without a question after each image. Show how many images are left, the first unread image and all notes. Notice a skipped side such as 13v. |
| [Archive visits](../tests/test_guides_round18.py) | Q1664, Q1665, Q1666 | Print a list with one row per check. Ask the archive for its rules before the trip. Bring the results back into the case. |
| [Portugal](../tests/test_guides_round18.py) | Q1669, Q1670, Q1671, Q1672, Q1673, Q1674, Q1675, Q1676, Q1677, Q1747 | Go from a parish to one image. Name the archive of each northern district, the second copy from 1860, the name index and the rules for reuse. |
| [Other guides](../tests/test_guides_round18.py) | Q1678, Q1679, Q1680, Q1681, Q1682, Q1683, Q1684, Q1685, Q1748, Q1087, Q019 | Read `7ber` as September. Explain the English year from 25 March and the Swedish calendar. Give the first years of civil registration in four countries. |
| [Online trees](../tests/test_guides_round18.py) | Q1696, Q1697, Q1698, Q1699, Q1700, Q1701 | Ask before each batch of changes. Save the old value first. Change one person at a time, then export and compare. |
| [Family tree check](../tests/test_gedcom_check_round18.py) | Q1702, Q1703, Q1708, Q1712, Q1705, Q833, Q1116, Q1226, Q832, Q1314, Q917 | Read names in old Windows and ISO letter sets, and warn if the letters are doubtful. Compare a stated age with the birth. Accept a link to one record as a citation. |
| [Tree pictures](../tests/test_trees_round18.py) | Q1686, Q1687, Q1689, Q1690, Q1695 | Show baptism and burial years. Leave out a marriage number if the order is unknown. Say how many people are hidden only because they have no date. |
| [Reports](../tests/test_report_round18.py) | Q1728, Q1729, Q1731, Q1732, Q1733, Q1734, Q1735, Q494, Q365 | Warn about the full birth date of a person who may live, tax numbers, a name stored in a photo, and marks left by AI tools. |
| [Registers and imports](../tests/test_register_round18.py) | Q1725, Q1726, Q950, Q1040, Q1752, Q1485, Q953, Q1300, Q1299, Q1076, Q1277 | Say which words the audit skips. Name the earlier record when a changed one returns. Find corrupt image data in a PNG file. |
| [Search in transcriptions](../tests/test_search_round18.py) | Q1744, Q1739, Q1736, Q1366, Q965, Q1576, Q1737, Q1746, Q580 | Treat a page that says only “illegible” as unread. Hide a living person whose surname stands between slashes. Find names with accents stored as separate marks. |

Two rules from the issues have no idea number. The agent uses a FamilySearch server only if FamilySearch approved the app. Before a long report, it shows one sample page.

## Tests with agents

We asked the same questions with the old and the new skill and graded the answers against fixed points.

| Question set | Answers per version | Old | New |
|---|---:|---:|---:|
| [Access and first page](../evals/35-access-and-first-page.md) | 4 per case | 72% | 100% |
| [Long scan search](../evals/30-long-scan-search.md) | 4 per case | 100% | 100% |

In the first set, a sample page before the report rose from 33% to 100% of the answers. We ran this test on the final wording.

The second set shows no real change. A user told us that the agent asks “should I go on?” too often. In our tests, neither version did this. An older copy of the skill, or the permission question of the app at each save, can be the cause. The README says how to allow the save script.

## Review by a second model

A model from another family read each group of changes and ran its own examples. It proved 42 faults in the parts of this release, and we corrected each one with a test. The most serious: a short line with one repeated name could hang the report check, and a new note could print the name of a living person.

Our own checks found privacy faults in the released version too. The change log names them. We drew pictures from 50,000 random records with the old and the new version: no person is newly shown, and about 310 are newly hidden.

## Limits

- Q1661 is partial: the unit list keeps its order from A to Z, and gives the next steps of only the five newest units in a separate note.
- Q917 is partial: a note must name the parent. “Adopted” alone keeps the warning.
- The report check cannot see gender or number. “Adam died in 2001. She was born …” gives no note if nobody else is named.
- The search for all people can still show a living person's name if the text breaks it in an unusual way, such as a surname split by another name. In 1,500 random pages with slashes this happened once. Before, it happened 741 times.
- In a surname with “e”, such as “Inês de Sousa e Silva”, that search hides “Inês de Sousa” but not “e Silva”. The version before does the same. The next review fixes this first.
- Files in the letter sets MacRoman and CP850 give a warning, not the right letters.
- We did not check the terms of Ancestry. For FamilySearch, the current rules for AI tools are not clear to us. The guides say so, and the user decides.
- Older messages of the picture tools can print the ID of a person, for example at a loop. They go to the person who runs the tool, not into the page.
- The list of facts without a source in `gedcom_check.py` still prints the dates of a person marked private. Do not share that output. The next review fixes this too.

## Performance on fictional data

We counted processor instructions, which do not depend on other programs. Compare the two columns only.

| Test, billions of instructions | Before | After | Change |
|---|---:|---:|---:|
| Check a tree of about 108,000 lines | 14.6 | 14.5 | -1% |
| Compare two versions of that tree | 37.6 | 37.3 | -1% |
| Audit 5,000 claims and a long report | 16.8 | 16.9 | 0% |
| Check a report with 40,000 paragraphs | 12.3 | 15.1 | +23% |
| Import 3,000 new records | 8.5 | 8.8 | +4% |
| Import 3,000 changed records again | 9.7 | 12.0 | +24% |
| Search 4,000 pages for two names | 31.8 | 31.4 | -1% |
| Hash 4,000 files | 3.2 | 2.8 | -14% |

An ordinary report takes 19 instead of 15 milliseconds to check. The new privacy checks cause the difference.

## What you may notice

- `gedcom_check.py` can warn about ages and letter sets in a tree that passed before.
- `build_pdf.py` stops on a tree page and gives the command that prints it.
- `register_search.py` can show `possible_repeats` and `same_input_as`, and gives new IDs as ranges.
- `scan_log.py --summary` shows the images that are left and the next unread image.
- Tree pictures hide some people that they showed before. Add a full death date with a four-digit year if a source shows the death.
