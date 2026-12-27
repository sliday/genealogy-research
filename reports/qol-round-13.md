# Thirteenth review of the genealogy skill

[Full ranking](qol-rice.csv) · [Ranking method](qol-ranking-review.md) · [Previous review](qol-round-12.md)

We added 100 ideas to the list, which now holds 1,300. We selected 79 of the 394 open ideas, the top fifth: 56 new ones and 23 earlier proposals. The list now contains 830 completed changes, 155 covered ideas and 315 open ideas.

## Method

Four reviewers looked from sides that earlier reviews had missed: the first hour of a beginner, a Windows console and Python 3.9, a wrong merge and its repair, a folder that a cousin or an archive receives, and the checks of the last review on ordinary records in six languages. They ran each idea on small fictional files. They found 104 new ideas and kept 14 saved ones that are still open.

Raters from two model families scored each idea without sight of the other scores or the ranking. We kept the best 100 and saved 18 for the next review. Two more raters scored 68 ideas near the cut. Their answers changed 14 places in the selection. The [ratings](qol-ratings.csv) hold each answer.

The estimates concern development priorities. They play no part in grading family claims. Filter `round_13_rank` from 1 to 79 to see the selection.

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Tree privacy](../tests/test_gedcom_check_round13.py) | Q1211, Q1201, Q1221, Q1214, Q1215, Q1109, Q1022 | Keep a person under review if the death place says `No consta` or the birth says `después de 1910`. Find phone numbers, IDs and illnesses labelled in Spanish, French or Italian. Name the line and reason for each person, and a redacted name that another note still holds. |
| [Tree review](../scripts/gedcom_check.py) | Q1216, Q1217, Q1112, Q1222, Q807, Q525 | Count Ancestral File as another person's tree. Warn about an `ANSI` file. Print empty lists on one line. Compare the parts of a name and the number of children. Keep `www` links whole. |
| [Tree comparison and register](../tests/test_gedcom_check_round13.py) | Q1206, Q1005, Q1026, Q1209, Q1213, Q919 | List replaced dates and places of emigration, census and residence, lost ages at marriage and IDs that moved to other people. Compare merged people, birth and death with the case registers. |
| [Case dates](../tests/test_evidence_audit_round13.py) | Q1249, Q1241, Q1243, Q1250, Q1233, Q1239, Q1242 | Name an event type in another language that skips the date checks. Question a date after today, a death before the birth and a living person with a burial. Read more words for “about” and for the Julian calendar. |
| [Case proof](../scripts/evidence_audit.py) | Q1228, Q1255, Q1235, Q1230, Q1236, Q1253, Q1229, Q729 | Question a `Probable` link on a weaker claim and a `Disproven` claim whose contrary record you rejected. Name unknown IDs in a text, a claim without text or people, and the checks that a missing column turned off. |
| [Case files and reports](../tests/test_evidence_audit_round13.py) | Q1245, Q1232, Q1234, Q1144, Q854, Q1289, Q1290, Q1240, Q744 | Name files outside the folder and register copies that the audit skips. Accept empty spreadsheet columns and a page note after a file name. Check a colored tag that holds an ID, and a report that still names a merged person. |
| [Imports](../tests/test_import_and_report_round13.py) | Q1275, Q1278, Q1276, Q1286, Q1296, Q1295, Q1092, Q435 | Stop a “complete” search that lists unread pages under another name. Say that an import is saved on a console without Cyrillic letters. Question a film label given as a record ID and a capture date in the future. |
| [Reports](../scripts/build_pdf.py) | Q1281, Q1291, Q1284, Q229, Q1081 | Keep contact lists and working files off the send list. Give the register ID a place in the evidence rows. Name a PDF older than its report, a repeated source number and garbled letters. |
| [Transcription search](../tests/test_scan_tools_round13.py) | Q1270, Q1267, Q1256, Q883, Q1268, Q1058, Q963 | Search a JSON page with one text field. Mark a patronymic, a longer surname and a match across two words. Find a name with `[illegible]` inside it and read Church Slavonic letters. |
| [Scans and downloads](../scripts/scan_montage.py) | Q1248, Q1247, Q1260, Q1259, Q795, Q977, Q874, Q877 | Name an error message saved as a scan, a wrong file extension and a folder in place of a file. Give an install step for Pillow that works. Order phone photos by time and point to the folders that hold the scans. |
| [Guides and package](../tests/test_guides_round13.py) | Q1265, Q1264, Q1251, Q1266, Q1292, Q1220, Q1294, Q1293 | Correct the record languages of the Prussian partition and limit the dates of 1808 and 1868 to the Kingdom of Poland. Link each Russian archive. Name columns and fields that exist. Pack the skill in its own folder. |

## Facts checked

| Change | Source |
|---|---|
| Prussian partition: civil registers from 1 October 1874, Catholic books usually in Latin | [FamilySearch: Posen Civil Registration](https://www.familysearch.org/en/wiki/Posen,_German_Empire_Civil_Registration) |
| Białystok, Grodno and Sokółka deaneries: Latin until 1827, Polish until 1848/49, then Russian | [Study of Catholic entries in the Vilna diocese](https://www.researchgate.net/publication/316003539_Struktura_i_tresc_notacji_metrykalnych_kosciola_rzymsko-katolickiego_w_okresie_zaboru_rosyjskiego_w_diecezji_wilenskiej), abstract |
| The 1808 and 1868 dates belong to the Kingdom of Poland, not to Grodno | [Warren Blatt, Polish-Jewish Genealogical Research](https://jgscv.org/pdf/handouts/Handout%20-%20Polish%20Lecture%20-%202007.pdf), as a search summary gives it |
| The site of the Imperial Army archive is ргвиа.рф | [RGVIA](https://xn--80adcv1b.xn--p1ai/) |

## Review by a second model

A model from another family read each group of changes and ran its own examples. It found no fault in the search and scan tools and 14 points elsewhere. We corrected 7 of them with a test each. The most serious ones: a warning could repeat an identity number, the search for names of hidden people missed `Robert Hart Jr.`, and a file in Windows-1251 gave no warning about wrong letters. The other 7 stay as they are; the limits below name most of them.

We also found a false alarm before the review ended: a birth estimate such as `<1880` counted as an exact year. A last review of all changes found six more points, and we corrected five with a test. An email address in the name of a register copy no longer shows, phone photos with and without milliseconds sort by time, and a header with thousands of columns no longer slows the audit. The sixth stays: the command that exports an old PDF again shows the full path on your computer, so that it works from any folder.

## Limits

- Older tests fix some behavior, so these ideas give less than planned: Q1109 puts the names and reasons in new lists, Q1217 warns about an `ANSI` file only if its names show wrong letters, Q1228 gives a note for a `Possible` claim, Q1144 folds a list of leads only for candidates, and Q1234 still refuses a header that ends with a comma in an empty register.
- `final-report.md` stays on the send list, because people do send that report. Read it for living people first.
- A search without results keeps an odd `captured_at` in its log row and does not stop.
- The PDF check does not see garbled letters that bold text splits. It does not check the numbers of a `reversed` source list.
- The tree check questions a marriage under 15, and the audit one under 14.
- The search for texts that name a redacted person misses inflected names, such as `Roberta Harta`.
- A search does not find a name with an illegible part that runs over two lines.
- A person merged into another one gets no note if the same line of the report names the person who stays, even in another sentence.
- We compared old and new answers on 8 of the 30 scenario files. The first run found one change for the worse: with a new sentence about a free way to share a branch, more answers cut the branch before they hid the living people. We rewrote the sentence so that hiding comes first, and measured no change in a second run with 20 answers per version (88% and 89% of the checks). The other seven files showed no change. We corrected scripts, but no other guide, after those runs.

## Performance on fictional data

We alternated the previous version and this one on one Mac and took the best CPU time of four runs. The Mac was busy with other programs. Compare the two columns only.

| Test | Before | After |
|---|---:|---:|
| Check a tree of about 108,000 lines | 0.85 s | 0.83 s |
| Compare two versions of that tree | 2.01 s | 2.11 s |
| Audit 5,000 claims and a long report | 0.80 s | 0.73 s |
| Search 4,000 pages for two names | 2.39 s | 2.91 s |
| Check a report with 40,000 paragraphs | 0.81 s | 0.76 s |
| Hash 3,000 files | 0.28 s | 0.27 s |

The search takes about a fifth longer on these pages, because `Kowal syn` stands on most of them and looks like `Kowalski`. The search now measures such a page word by word to mark a match across two words.

## What you may notice

- `gedcom_check.py` puts lists without findings on one line that starts with `Nothing found`. The JSON output keeps all lists and has new ones, such as `possibly_living_people` and `redacted_names_in_text`.
- `evidence_audit.py --strict` can warn on a case that passed before, such as one with a life over 105 years or a marriage under 14.
- A text search ranks a match across two words, and a name with an illegible part, below other hits.
- An import that you run again stops if an old file holds leads with a wrong capture date, or a film label as the record ID without `"identifier_kind": "local-browser-observation"`.
- A report made from the template needs the register ID in each row of the kinship table. Without registers, remove the prompt, or the PDF export stops.
- The package file holds one folder, `genealogy-research/`. If you unzip it by hand, the paths have changed.
