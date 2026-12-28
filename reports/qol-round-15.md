# Fifteenth review of the genealogy skill

[Full ranking](qol-rice.csv) · [Ranking method](qol-ranking-review.md) · [Previous review](qol-round-14.md)

We added 100 ideas to the list, which now holds 1,500. We selected 87 of the 432 open ideas, the top fifth: 66 new ones and 21 earlier proposals. The list now contains 1,000 completed changes, 155 covered ideas and 345 open ideas.

## Method

Four reviewers used the tools as a researcher does and looked for wrong, missing or unclear answers. They ran each idea on fictional files first and kept the result as evidence.

Raters from two model families scored each new idea without sight of the other scores or the ranking. We kept the best 100 and saved the rest for the next review. Two more raters scored 85 ideas near the cut. Their answers changed 13 places in the selection. The [ratings](qol-ratings.csv) hold each answer.

The estimates concern development priorities. They play no part in grading family claims. Filter `round_15_rank` from 1 to 87 to see the selection.

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Relatives in trees](../tests/test_gedcom_check_round15.py) | Q1311, Q1402, Q1404, Q1405, Q918 | Find duplicates whose names differ in order or accents. Question a couple who are close relatives, an event over 105 years after the birth, and a child born decades away from the marriage. Accept a second family that a note calls a step link. |
| [Dates and structure in trees](../tests/test_gedcom_check_round15.py) | Q1410, Q1415, Q1418, Q519, Q910, Q1010 | Flag `188O` or `18880`, a date that hangs on a person, and damaged letters in a place. Say how to repair `CONC`. Read trees with their declared code page. Show the archive, call number and author of a source. |
| [Private data in trees](../tests/test_gedcom_check_round15.py) | Q1406, Q1407, Q1120 | List notes with a recent birth, home folder paths, identity numbers and DNA kit numbers, without the value. |
| [Tree comparison](../tests/test_gedcom_check_round15.py) | Q1207, Q1408, Q1414 | Say that two files may be swapped. Count new people, new warnings and reused IDs in the last line. List replaced dates of an occupation, school, confirmation or custom event. |
| [Tree against registers](../tests/test_gedcom_check_round15.py) | Q1321, Q1419, Q1420, Q1421, Q1422 | Compare marriages, baptisms, burials and emigration. Name a reversed parent row, a relative or date that the tree lacks, and an ID without a register row. |
| [Case dates](../tests/test_evidence_audit_round15.py) | Q1441, Q1443, Q1445, Q1447, Q1448, Q1430 | Read `15 December 1879`, `le 15 mars 1879` and month-only dates. Name a missing sorted date, and a birth that rests only on earlier records. |
| [People in the registers](../tests/test_evidence_audit_round15.py) | Q1428, Q1429, Q1431, Q1432, Q1434 | Question a claim about another person, a claim that names a rejected one, and a person entered twice. Ask for the death record of a recent person. |
| [Living people in reports](../tests/test_evidence_audit_round15.py) | Q1433, Q1435 | Find a maiden name. Say when a living person has no name to search for. |
| [Reports against registers](../tests/test_evidence_audit_round15.py) | Q867, Q1043, Q1423, Q1424, Q1425, Q1426, Q1450 | Compare dates, people and records in a report with the registers. Accept `Prawdopodobne (Probable)`. List empty template rows. |
| [Audit messages and files](../scripts/evidence_audit.py) | Q541, Q855, Q927, Q1436, Q1439, Q1440, Q1442, Q1469 | Name a semicolon or tab separator, hashes that nothing compared, and a crop without its note. Print complete commands. |
| [Transcription search](../tests/test_scan_tools_round15.py) | Q1174, Q1452, Q1459, Q1471, Q1472, Q1474 | Find `Бѣлая` for `Белый` and `Petri` for `Petrus`. Read `[illegible: 2 letters]` as a gap. Mark `Kowalski` for `Kowal` and `Поливановъ` for `Иванов`. Search table cells. |
| [Pages behind a miss](../tests/test_scan_tools_round15.py) | Q1061, Q1456, Q1457, Q1458, Q1461 | Name scans without text, lines without text, pages with equal text, and a login page saved as a page. List the lines of further matches. |
| [Scan log](../tests/test_scan_tools_round15.py) | Q1160, Q1274, Q1466, Q1467, Q1468 | Say at once when a save jumps over images, leaps in years or starts a unit with almost the same name. Name a second copy of the log. |
| [Scan images](../scripts/scan_montage.py) | Q982, Q1367, Q1451 | Sort Dropbox and Telegram photos by time. Build sheets of a narrow column. Skip a needless checksum warning. |
| [Reports to send](../tests/test_import_and_report_round15.py) | Q765, Q1188, Q1477, Q1478, Q1479, Q1480, Q1487, Q1494, Q1496, Q1497, Q1498, Q1500 | Note more share links, DNA files, phone signs and home folder paths. Question `Not proven` in green, life years that run backwards, and a kinship row without a source. |
| [Imports and downloads](../scripts/register_search.py) | Q1483, Q1484, Q1486, Q1488, Q1491 | Read totals such as `1,234`. Name the ID of a person. Never advise a rename onto an existing file. Warn about a recording that holds only zeros. |
| [Guides](../tests/test_guides_round15.py) | Q1464 | Say that `Łucki` and `Луцкий` count as short names in a search. |

## Review by a second model

A model from another family read each group of changes and ran its own examples. It returned 28 points. We corrected 20 of them with tests. The most serious ones: a note printed private text beside a grade. The source list printed an author's email address and identity number. The death of one person hid the recent birth of another in the same note. A report titled “Family history” turned off its checks against the registers. A scan counted as read because another scan had a longer name. The rest stand under Limits.

A last review of all changes found five more points. We corrected all five with tests. The source list could show a home folder path in the author field, “presumed dead” hid a recent birth, and an extreme table cell stopped the report check.

The automatic review on GitHub found six more. We corrected all six. The one that matters for safety: the audit printed a command with an unquoted ID from the case file, so a crafted ID could run other code if you pasted the command.

## Limits

- Older tests fix some behavior, so these ideas give less than planned. Q1448 accepts a sorted day within a week of the right one. Q1443 needs `Gregorian` in the calendar column. Q1435 stays quiet if two people share the maiden name. Q1431 accepts a claim about an excluded person alone. Q1420 also says "missing" for a reversed parent row. Q1421 needs a parent row for the absent person. Q1408 keeps its old sentence for a comparison that only adds records. Q1468 does not list a first jump at `--resume`. Q1477 reads only whole translated grades, and Q1478 leaves Google Docs edit links out.
- The checks of chronology dates, people, records and empty template rows read Markdown reports, not HTML.
- A search finds `Petri` for `Petrus` but does not mark it as a case form. It misses the Ukrainian `Біла` for `Білий`.
- The tree check skips identity numbers in source titles and page references, because archive titles hold such numbers too.
- It misses a birth written as `Ida (b 1988)`, and a wrong year after a month name in another language, such as `5 MAI 188O`.
- The scan log questions a leap of 30 years or more. The search compares page texts of 20 letters or more.
- The report check reads `/home/anna` as a path only with a folder below it.
- We compared old and new answers on 3 of the 30 scenario files, those with changed guides, and measured no change. This cannot rule out a loss of a few points.

## Performance on fictional data

We alternated the previous version and this one on one Mac and took the best CPU time of three runs. The Mac was busy with other programs. Compare the two columns only.

| Test | Before | After |
|---|---:|---:|
| Check a tree of about 108,000 lines | 0.68 s | 0.67 s |
| Compare two versions of that tree | 1.76 s | 1.78 s |
| Audit 5,000 claims and a long report | 0.73 s | 0.76 s |
| Search 4,000 pages for two names | 2.55 s | 2.48 s |
| Check a report with 40,000 paragraphs | 0.55 s | 0.59 s |
| Hash 3,000 files | 0.14 s | 0.14 s |

A comparison of two much larger trees took 1 to 10% longer in separate runs.

## What you may notice

- `evidence_audit.py --strict` can warn on a case that passed before, such as one whose report cites a record that the claim does not list.
- `hash_artifact.py` exits with 1 for a file that holds only zeros, whatever its type.
- `register_search.py --person P-1` names P-0001, and an import accepts `results_read` such as `1-340`.
- The scan log refuses a year in the future. One line without recognized text makes the coverage of a search incomplete.
- New JSON keys: `births_in_notes` in the tree check, `hashes_not_compared` in the audit, and `pages_with_empty_lines`, `scans_without_text`, `same_text_files` and `other_transcription_lines` in the search.
