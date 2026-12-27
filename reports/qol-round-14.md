# Fourteenth review of the genealogy skill

[Full ranking](qol-rice.csv) · [Ranking method](qol-ranking-review.md) · [Previous review](qol-round-13.md)

We added 100 ideas to the list, which now holds 1,400. We selected 83 of the 415 open ideas, the top fifth: 62 new ones and 21 earlier proposals. The list now contains 913 completed changes, 155 covered ideas and 332 open ideas.

## Method

Four reviewers changed their point of view. They put one fact through two tools and looked for a disagreement. They wrote files the way Gramps, Ancestry, MyHeritage, Excel and Transkribus write them, tried cases with thousands of rows, and used names and dates from regions with less testing. They also ran the checks of the last review on ordinary records in several languages. They ran each idea on small fictional files. They found 100 new ideas and kept 18 saved ones that are still open. Two pairs said the same thing, so we joined them.

Raters from two model families scored each new idea without sight of the other scores or the ranking. We kept the best 100 and saved 16 for the next review. Two more raters scored 91 ideas near the cut. Their answers changed 19 places in the selection. The [ratings](qol-ratings.csv) hold each answer.

The estimates concern development priorities. They play no part in grading family claims. Filter `round_14_rank` from 1 to 83 to see the selection.

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Hidden people in trees](../tests/test_gedcom_check_round14.py) | Q1325, Q1326, Q1327, Q1331, Q1306 | Find the old name of a hidden person in a file name, a fact, an author, a nickname or a second given name. List private marks of Legacy and Family Historian, and a living couple's event that holds only a photo. |
| [Contact data in trees](../tests/test_gedcom_check_round14.py) | Q1328, Q1329, Q1330, Q1316, Q1308 | Find a phone number after a German, Nordic, Dutch, Spanish, Portuguese or Greek label, also in a citation or a cause of death. Read `unknown` as a death place in 20 more languages, and `efter 1910` as an open birth date. |
| [Tree review](../scripts/gedcom_check.py) | Q803, Q820, Q1108, Q1225, Q1309, Q1312, Q1313 | Count family groups without a link to the main tree. Check religious rites and a late burial against birth and death. Count GEDBAS and WorldConnect as user trees. |
| [Tree comparison](../tests/test_gedcom_check_round14.py) | Q1104, Q1113, Q1125, Q1315, Q1320, Q1322 | Name an occupation that another word replaced, and lost ordinances, links and IDs. Count the findings in the last line. Name a person who is living in the register and dead in the tree. |
| [Living people in reports](../tests/test_evidence_audit_round14.py) | Q1039, Q1334, Q1353, Q1355, Q1357 | Match `Müller` and `Mueller`, two kinds of apostrophe, Slavic and Baltic case endings, one of two surnames, and a name split over table cells. |
| [Proof](../tests/test_evidence_audit_round14.py) | Q1132, Q1254, Q1333, Q1343 | Compare support and conflict within each claim. Leave `onbekend` or `неизвестна` out of the count of source groups. Count WikiTree and Geni as family trees. |
| [Case dates](../scripts/evidence_audit.py) | Q1335, Q1336, Q1337, Q1338, Q1339, Q1344, Q1345, Q1346, Q1351, Q1352 | Use a burial as the end of life. Question a parent far above childbearing age, a sorted day that the written date lacks, and `15-Mar-05` from a spreadsheet. Read `birth (civil register)` as a birth. |
| [Case files and log](../tests/test_evidence_audit_round14.py) | Q1340, Q1341, Q1342, Q1350, Q1375 | Name rows with `#NAME?` or damaged letters without the private name. Skip no register copy in silence. Keep a search open if the result came earlier. List blocked images apart from read ones. |
| [Grades in reports](../tests/test_evidence_audit_round14.py) | Q1145, Q1347, Q1348 | Compare a claim under `## Proven`, in a task list, a wikilink or a callout with its register row. Name the English word for a translated grade. |
| [Imports](../tests/test_import_and_report_round14.py) | Q1389, Q1390 | Question a complete search that states more results than it holds. Stop for a merged person and name the ID to use. |
| [Reports to send](../tests/test_import_and_report_round14.py) | Q1282, Q1386, Q1393, Q1394, Q1395, Q1396, Q1397, Q1398 | Keep DNA files, tree files and translated register copies off the send list. Ask for consent before an interview goes out. Note share links, more phone labels, and a linked document that is a login page. |
| [Source numbers](../scripts/build_pdf.py) | Q1198, Q1285, Q1287 | Read `sources 1, 2 and 3`, `źródło nr 1` and raised digits as citations. |
| [Transcription search](../tests/test_scan_tools_round14.py) | Q1176, Q1269, Q1359, Q1361, Q1362, Q1363, Q1364, Q1369, Q1376, Q1379, Q1380, Q1381 | Find a name with `[?]` inside it or `[illegible]` at its start or end, and skip `[sic]`. Mark `Hansen` when you search `Hans`. Name pages with damaged letters or an unreadable script. Search Markdown notes with `--include-notes`. |
| [Scans and downloads](../scripts/scan_montage.py) | Q876, Q979, Q1371, Q1372 | List error messages, blank downloads and mislabeled HEIC files. Flag a recording or photo that stopped copying early. Treat `IMG_1234(1).jpg` as a copy. |
| [Guides](../tests/test_guides_round14.py) | Q829, Q890, Q1391, Q1392 | Correct the Galician calendar gap and the GEDCOM 7 adoption marks. Say how to log a register that an archive reports lost. Name the lists for early marriages and long lives. |

## Facts checked

| Change | Source |
|---|---|
| GEDCOM 7 writes the link types `ADOPTED` and `FOSTER` in capitals | [GEDCOM 7: PEDI values](https://gedcom.io/terms/v7/enumset-PEDI) |
| The two calendars differ by 11 days until February 1800, 12 until February 1900 and 13 later | Arithmetic: 1800 and 1900 are leap years in the Julian calendar only |

## Review by a second model

A model from another family read each group of changes and ran its own examples. It returned 20 points in all; one pass over the search tool found no fault. We corrected 12 of them, most with a new test. The most serious ones: with columns in another order, the audit printed a private name in a warning. A result from an earlier day closed a later search when the log mixed two date forms. A PDF scan in the case folder could miss the list of files to send. The limits below name the rest.

A last review of all changes found four more points. We corrected two with a test: a warning could show an unknown column header, which can hold an email address, and an example in a block of code counted as a grade. We corrected the text for the third, `[?]` at the end of a name. The fourth is a limit.

One older test expected that second fault, so we changed the one value in it.

## Limits

- Older tests fix some behavior, so these ideas give less than planned: Q1335 gives a note, not a warning, for a burial before the birth. Q1338 accepts a shift of one day if the calendar column is blank. Q1350 leaves `claims-register-old.csv` out. Q1145 names only known translations of a grade. Q1039 leaves out a case ending that is also a woman's surname, such as `Петра Семенова`.
- Under a heading such as `## Proven`, the audit compares no line that holds another grade word, such as `unresolved`.
- The list of living people to review can name a person through a middle name. `Ada Violet Finch` also lists a living `Ada Violet Reed`, because the audit does not know that Violet is a given name.
- In a search, `[?]` at the start or end of a name marks a doubtful reading, not missing letters.
- `IMG_1234(1).jpg` counts as a copy only if the folder holds `IMG_1234.jpg`.
- The audit counts a folder as read if the log names it and one entry for it was read. An entry for the image itself says more.
- The PDF check accepts a PDF that holds only a header, and a login page in UTF-16 under a `.docx` name. It reads `source 1 and 2 witnesses` as two sources.
- The copy check can call a sound recording short if its last block has an odd length. A search misses `Kowal-[sic]` before a line break.
- A search of a folder that holds only Markdown notes ends with an error. Add `--include-notes`.
- We compared old and new answers on 6 of the 30 scenario files and measured no change. Two files looked lower after five answers per version, so we ran 20: 76% and 73% of the checks for the tree patch, 91% and 88% for the feast date. The test counts such a difference as chance. It cannot rule out a loss of a few points.

## Performance on fictional data

We alternated the previous version and this one on one Mac and took the best CPU time of four runs. The Mac was busy with other programs. Compare the two columns only.

| Test | Before | After |
|---|---:|---:|
| Check a tree of about 108,000 lines | 0.67 s | 0.68 s |
| Compare two versions of that tree | 1.70 s | 1.74 s |
| Audit 5,000 claims and a long report | 0.65 s | 0.72 s |
| Search 4,000 pages for two names | 2.37 s | 2.47 s |
| Check a report with 40,000 paragraphs | 0.55 s | 0.55 s |
| Hash 3,000 files | 0.15 s | 0.14 s |

An extreme case with 2,500 living people takes 2.75 s, up from 1.60 s. The audit now finds all 2,500 names in the report. Before, it found 1,582.

## What you may notice

- `gedcom_check.py` counts the findings of a comparison in its last line, and prints the number of separate family groups. The JSON output has new keys, such as `changed_facts` and `separate_family_groups`.
- `evidence_audit.py --strict` can warn on a case that passed before, such as one with damaged names or a parent far above childbearing age.
- A search that you logged as blocked can show as unfinished again, if its result has an earlier date.
- `scan_montage.py --audit-only` exits with 1 if it finds an unreadable file. JSON output of the audit has a new key, `files_logged_but_not_read`.
- An import that you run again stops if it names a person whom you have merged into another one.
