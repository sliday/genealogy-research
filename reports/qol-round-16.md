# Sixteenth review of the genealogy skill

[Full ranking](qol-rice.csv) · [Ranking method](qol-ranking-review.md) · [Previous review](qol-round-15.md)

We added 100 ideas to the list, which now holds 1,600. We selected 89 of the 445 open ideas, the top fifth: 63 new ones and 26 earlier proposals. The list now contains 1,089 completed changes, 155 covered ideas and 356 open ideas.

## Method

Four reviewers used the tools as a researcher does and looked for wrong, missing or unclear answers. They ran each idea on fictional files first and kept the result as evidence.

Raters from two model families scored each new idea without sight of the other scores or the ranking. We kept the best 100 and saved the rest for the next review. Two more raters scored 94 ideas near the cut. Their answers changed 11 places in the selection. The [ratings](qol-ratings.csv) hold each answer.

The estimates concern development priorities. They play no part in grading family claims. Filter `round_16_rank` from 1 to 89 to see the selection.

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Private data in trees](../tests/test_gedcom_check_round16.py) | Q1524, Q1525, Q1522, Q819, Q827 | Find recent births in source titles, pages and photo titles, and `(1988- )` after a name. List what a hidden record still holds. Confirm a death by `umarł` or `gest.`, but not by the death of a relative. Leave an archive's phone alone. |
| [Dates in trees](../tests/test_gedcom_check_round16.py) | Q1508, Q1510, Q1514, Q1018, Q1017, Q1416, Q904, Q1224 | Question events before the birth, a year with a gap, two dates in one event, probate before the death. Name `BEF` and `ABT` for more languages. Call an exact date after a rough one a refinement. |
| [People and families in trees](../tests/test_gedcom_check_round16.py) | Q1516, Q925, Q809, Q1403, Q1417, Q1107 | Find duplicates in old Russian letters and names that mix alphabets. Question siblings born too close together and a family with more children than recorded. Give the line of a one-sided link. |
| [Tree comparison](../tests/test_gedcom_check_round16.py) | Q1003, Q1115, Q1203, Q1512 | List a replaced sex, register ID, associate or note, and a lost call number. The JSON output has the closing line under `summary`. |
| [Tree against registers](../tests/test_gedcom_check_round16.py) | Q1521, Q1507, Q1210, Q1526, Q459 | Name dates that a spreadsheet rewrote, a missing marriage date, and a spouse without a register ID. Read `P-1` as `P-0001`. |
| [Records behind a claim](../tests/test_evidence_audit_round16.py) | Q1533, Q1534, Q1544, Q1545, Q1535, Q1543, Q1551, Q1552, Q937 | Question a death that rests on older records, records about other people, a grandparent entered as parent, and a claim whose date differs from its event. |
| [Dates and numbers in registers](../tests/test_evidence_audit_round16.py) | Q1537, Q1538, Q1546 | Name dates and call numbers that a spreadsheet changed. Read weekdays, Latin openings and Lithuanian word order. |
| [Reports against registers](../tests/test_evidence_audit_round16.py) | Q1591, Q1554, Q1589, Q1556, Q1532, Q1550, Q1553, Q1592 | Compare search results, names, artifacts, dates and grade ranges with the registers, in `report.html` too. |
| [Case folders](../tests/test_evidence_audit_round16.py) | Q1548, Q1147, Q1149, Q957 | Name saved searches without a register row. Count a photo register and notes in any case file. Suggest the right folder. |
| [Word forms in a search](../tests/test_scan_round16.py) | Q1560, Q1575, Q1574, Q1573, Q1578, Q1577, Q1561, Q1453 | Find `Olai` for Olaus, `Біла` for `Білий`, `Malá` for `Malý` and `Krawca` for Krawiec. Mark Karolina for Karol. Read `[unclear]` as a gap. Explain that OR does not work in a term. |
| [Pages and files](../tests/test_scan_round16.py) | Q1565, Q1559, Q1566, Q1570, Q1569, Q1572, Q408, Q1567 | Refuse a server error as a page. Name a file with several pages, the line in the file, and a crop that shows another artifact. |
| [Scan log](../tests/test_scan_round16.py) | Q1571, Q1165, Q055 | Question a year outside the unit label. Show the last entry of one image with `--find-image`. |
| [Family cards](../tests/test_import_and_report_round16.py) | Q1582, Q1590, Q1597, Q1584, Q1583, Q1598, Q1600 | Print each grade in its color. Question a recent birth without a death, a name that the evidence row lacks, and a parent born after the child. |
| [Sources and private numbers in reports](../tests/test_import_and_report_round16.py) | Q1579, Q1581, Q1585, Q1586, Q1594, Q1596, Q1587, Q1593 | Note identity numbers, empty sources, unknown source numbers, two grades for one pair, open prompts and days that do not exist. |
| [Guides](../tests/test_guides_round16.py) | Q1549, Q1520, Q1191 | Name the lead wording to replace after promotion. Say what the duplicate and age lists hold. Give the Swedish death index its own row. |

## Review by a second model

A model from another family read each group of changes and ran its own examples. It returned 35 points. We corrected 31 of them with tests. The most serious ones: the note that a father died ended the privacy review of his living child. "Died: no data" counted as a death. Messages printed an identity number and an email address. An error page from a server counted as a page that somebody had read. The audit compared the death date of a father with the death of his son.

A last review of all changes found five more points. We corrected all five with tests. A comparison printed a DNA kit number. "Ciocia umarła" (the aunt died) ended the review of her living niece, so an unknown word before the death word now keeps the review. The surname Privat counted as a hidden name. A transcription with `"error": false` counted as a server error, and an odd first character stopped the file check. The review of the pull request found two more, both corrected: a message of the report builder printed an Italian fiscal code, and two image tests failed without Pillow.

## Limits

- Older tests fix some behavior, so these ideas give less than planned. Q1512 puts the closing line under `summary`. Q1510 stays quiet on `5 MAY` without a year. Q1107 still lists an empty birth. Q1017 compares only dates with a day. Q1565 stays quiet on a web page without a file extension, unless its name has a digit or its text asks for a login or denies access.
- Q1524 reads a source title or page only if it ends in a full name with a surname of the tree. Other titles with open years look the same as journals.
- Q1544, Q1551 and Q1552 warn only if the row's own records, date or people leave no other reading.
- Q1149 accepts any mention of a file in a case note, even a note that the file still needs a register row.
- Q1581 stays quiet if a source list has no text at all and no `source-` IDs. Q1594 stays quiet on `¹²`, which can mean sources 1 and 2.
- A search marks `Новаків` as a form of Новак. The same word can be the plural.
- We compared old and new guides on three scenario files (four scenarios) and measured no change. No new answer opened the three changed guides `dating-estimation-and-kin-terms.md`, `nordic-baltic-sources.md` and `vault-templates.md`, so this comparison does not test their new text.

## Performance on fictional data

The Mac was busy, so we counted processor instructions, which do not depend on other programs. Compare the two columns only.

| Test, billions of instructions | Before | After | Change |
|---|---:|---:|---:|
| Check a tree of about 108,000 lines | 13.1 | 13.8 | +5% |
| Compare two versions of that tree | 34.7 | 36.2 | +4% |
| Audit 5,000 claims and a long report | 14.9 | 15.6 | +4% |
| Search 4,000 pages for two names | 47.9 | 46.7 | -3% |
| Check a report with 40,000 paragraphs | 12.1 | 12.2 | +1% |
| Hash 2,000 files | 1.80 | 1.84 | +2% |

The new checks in the tree and case tools cost this time. We found no single cause to remove.

## What you may notice

- `evidence_audit.py --strict` can warn on a case that passed before, such as one whose `report.html` gives another date than the event register.
- `build_pdf.py` stops for a family card with an unknown color class and for a square prompt left from the template.
- `hash_artifact.py` exits with 1 for a tree, table or office file that holds a server error.
- `htr_search.py` refuses a server error as page text.
- New JSON keys: `summary`, `hidden_records_with_details`, `more_children_than_recorded` and `changed_marks` in the tree check, and `file_lines` in the search.
- New option: `scan_log.py --resume --find-image IMAGE`.
