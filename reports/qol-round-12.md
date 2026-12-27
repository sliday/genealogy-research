# Twelfth review of the genealogy skill

[Full ranking](qol-rice.csv) · [Ranking method](qol-ranking-review.md) · [Previous review](qol-round-11.md)

We added 100 ideas to the list, which now holds 1,200. We selected 74 of the 368 open ideas, the top fifth: 35 new ones and 39 earlier proposals. The list now contains 751 completed changes, 155 covered ideas and 294 open ideas.

One fault from our own eleventh review could not wait for a ranking. Three scripts did not start on Python 3.9, 3.10 and 3.11, and macOS ships Python 3.9. We corrected them in [pull request 20](https://github.com/sliday/genealogy-research/pull/20), with a test that reads each script by the rules of Python 3.9.

## Method

Four reviewers played the work of a user: check a tree, build a case, read scans and transcriptions, import results and write a report. They ran each idea on small fictional files. We merged repeats and dropped one idea whose claim proved false. That left 114: 91 new ones and 23 saved from the last review. Raters from two model families scored each idea without sight of the other scores or the ranking. We kept the best 100 and saved 14 for the next review.

Two more raters scored 111 ideas near the cut. Their answers changed 15 places in the selection. The [ratings](qol-ratings.csv) hold each answer.

The estimates concern development priorities. They play no part in grading family claims. Filter `round_12_rank` from 1 to 74 to see the selection.

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Tree privacy](../tests/test_gedcom_check_round12.py) | Q1111, Q1103, Q1114 | Name the open privacy counts in the last line. Keep births such as `after 1910` and `1910s` under review. Read family notes and separation tags of living couples. |
| [Tree review](../scripts/gedcom_check.py) | Q906, Q924, Q908, Q521, Q802 | Use a baptism to check the age of a parent. Name an uncited custom event, a year cut short, a life over 105 years and a marriage under 15. Show rare format warnings among many repeated ones. |
| [Tree comparison and export](../tests/test_gedcom_check_round12.py) | Q922, Q911, Q336, Q526 | List replaced places. Compare parent roles and spouse links with the register. Show the archive and call number of a source. |
| [Case dates and living people](../scripts/evidence_audit.py) | Q1138, Q932, Q1050 | Say when a row with several people skips the date checks. Allow for `about`. Ask to update an unknown living status after a death. |
| [Case proof](../tests/test_evidence_audit_round12.py) | Q1134, Q1135, Q1133, Q849, Q1146, Q1136, Q848, Q1131, Q839, Q958, Q1139 | Question a link that cites a claim about other people or a weaker claim. Name unknown IDs in a rationale. Let a written reason settle contrary evidence, a shared scan and an indirect proof. Compare a path heading with its weakest link. |
| [Case files and searches](../tests/test_evidence_audit_round12.py) | Q1143, Q1148, Q751, Q845, Q1137, Q1140, Q846 | Shorten the file lists, leave out frames that the scan log covers, name a missing crop and a newer spreadsheet copy. Read more words for a result and more forms of a status tag. |
| [Imports](../tests/test_import_and_report_round12.py) | Q1182, Q1197, Q1196, Q1194, Q1128, Q857, Q841, Q215, Q1094, Q938, Q666, Q752 | Keep the search date, the index state, the people searched for and the language. Show the new IDs. Name the repair for a semicolon file or a wrong encoding. Do not reuse a deleted ID. |
| [Reports](../scripts/build_pdf.py) | Q1186, Q1189, Q1187, Q562, Q1183, Q1185, Q1190, Q987 | Keep private file types off the send list. Note phone numbers, email addresses outside the text, working marks, login pages saved as scans and an unclosed comment. Read more citation labels. |
| [Scan log and crops](../tests/test_scan_tools_round12.py) | Q1164, Q1168, Q1159, Q1070, Q1066, Q208, Q875, Q980 | List skipped images on a resume. Do not count a jump to a year as skipped pages. Withdraw a wrong year. Give the whole-page box of a half-page strip. Keep the home folder out of a crop note. |
| [Transcription search](../scripts/htr_search.py) | Q1170, Q1175, Q1167, Q1171, Q1060, Q881, Q984, Q879, Q1157 | Say that an asterisk is no wildcard and that no term covers a script. Rank the name itself above longer names. Find Марія for Марья and Boehm for Böhm. Join names split across numbered lines. |
| [Guides](../tests/test_guides_round12.py) | Q1193, Q1000, Q926, Q790 | Separate the Austrian dates of civil registration from the German one. Restore a lost character. Name rules that exist. Export one page of a PDF or TIFF. |

## Facts checked

| Change | Source |
|---|---|
| Austria: state registers for marriages from 1 August 1938, births and deaths from 1 January 1939; Burgenland from 1 October 1895 | [Tiroler Landesarchiv, guide to church books and civil registers](https://www.tirol.gv.at/fileadmin/themen/kunst-kultur/landesarchiv/downloads/Kirchenbuch-Personenstandsbuch-Tirol.PDF) |
| `pdftoppm -singlefile` and `magick 'book.tif[6]'` export one page | We ran both commands on small files |

## Review by a second model

A model from another family read each group of changes and ran its own examples. It reported 18 faults. We corrected 17 of them with a test each. The most serious ones: a message could repeat a password from a link, a bare list of IDs could settle a warning about a shared scan, and a scan of one book could count as read because another book has a file of the same name.

A last review of all changes found five more faults, and we corrected each with a test: a replaced place could show a home folder, a repeated column name could show an email address, a line break hid the label of an illness, a short name inside a longer word did not count as loose, and a search for Böhm took 17 seconds on one joined word of 100,000 letters. That word now takes the time of any other.

We kept one point as it is: a linked scan file of a single byte gets no note. Older tests use such a file in place of a scan, and a saved error message is longer.

## Limits

- Older tests fix five behaviors, so these ideas give a softer message than planned: Q1050, Q1137, Q1146, Q751 and Q1133.
- The tree check still prints the text of an uncited custom event that has no date. Read the list before you share it.
- A birth written as `1910-` does not count as an open date.
- A search for Böhm finds Boehm, and one for Марья finds Марія, if the rest of the name is exact. A search for Boehm or Марія finds the other form as a loose match.
- An image that you sorted by eye and gave a year does not start a note about skipped images.
- If the artifact register cannot be read, the audit also reports unknown IDs in other registers. Repair that register first.
- The privacy checks list people and lines to review. They can miss a person whom the report names in a new way.
- We compared old and new answers from 8 of the 30 scenario files: 20 prompts, 180 calls. We measured no change. The report does not show whether an answer opened a changed guide.

## Performance on fictional data

We alternated the previous version and this one on one Mac and took the best CPU time of twelve runs. The Mac was busy with other programs, so the times are about twice those of the last review. Compare the two columns only.

| Test | Before | After |
|---|---:|---:|
| Check a tree of about 108,000 lines | 1.10 s | 1.10 s |
| Compare two versions of that tree | 2.73 s | 2.79 s |
| Audit 5,000 claims and a long report | 1.20 s | 1.35 s |
| Search 4,000 pages for two names | 4.20 s | 3.95 s |
| Check a report with 40,000 paragraphs | 0.80 s | 1.00 s |
| Hash 3,000 files | 0.30 s | 0.29 s |

## What you may notice

- `evidence_audit.py --strict` can warn on a case that passed before, such as one where a link cites a claim about other people. A rationale can now settle some warnings that stayed before.
- `gedcom_check.py` ends with a line of open privacy counts and keeps more people under review.
- Text search puts all terms on one line above terms spread across a page, so the order of your results can change.
- An import stops at a candidate field that it would drop.
