# Eleventh review of the genealogy skill

[Full ranking](qol-rice.csv) · [Ranking method](qol-ranking-review.md) · [Previous review](qol-round-10.md)

We added 100 ideas to the list, which now holds 1,100. We selected 67 of the 335 open ideas, the top fifth: 45 new ones and 22 earlier proposals. The list now contains 677 completed changes, 155 covered ideas and 268 open ideas.

We also fixed two faults in the scan log that our own tenth review had added. They stand outside the ranking:

- `--find-year` could send you back to an image that you had dated or that was blocked. It now names the images between two dates that you can still open.
- After a stop, a new limit of 40 for “40 more images” was already passed, because the limit counts all images. The notice now gives the right number, such as `--stop-after 102`.

## Method

Four reviewers played the work of a user: prepare a tree to share, build a case, read a long book, import search results and write a report. They ran each idea on small fictional files and kept only faults that they could show, 123 after we merged repeats. Two raters from different model families then scored each idea without sight of the other scores or the ranking. We kept the best 100 and saved 23 for the next review. Two more raters scored the 78 ideas near the cut. The [ratings](qol-ratings.csv) hold each answer.

The estimates concern development priorities. They play no part in grading family claims. Filter `round_11_rank` from 1 to 67 to see the selection.

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Tree privacy](../tests/test_gedcom_check_round11.py) | Q1025, Q1024, Q1015, Q1011, Q1021, Q913 | Show how to see the whole privacy list, the years behind the cutoff, contact details in the file header, a hidden death date, wedding dates of living couples and phone numbers in notes. |
| [Tree dates and sources](../scripts/gedcom_check.py) | Q1019, Q1016, Q905, Q1014 | Compare school, degree and ordination dates with the life dates. Read a date that has a phrase, use a burial as a latest date and know more online trees. |
| [Tree comparison](../scripts/gedcom_check.py) | Q1007, Q921, Q903 | Ignore a new spelling of the same date. Name a record that now holds another person, and a changed page or grade of a citation. |
| [Case dates](../tests/test_evidence_audit_round11.py) | Q1034, Q1035, Q840, Q951, Q1033, Q931 | Read Julian labels and event words in more languages, double dates and dates that a spreadsheet changed. Compare a baptism with the birth and a burial with the death. |
| [Case people and ties](../scripts/evidence_audit.py) | Q1032, Q1049, Q1031 | Name unchecked child links, a living person with old dates and rows that still name a merged person. |
| [Case privacy](../tests/test_evidence_audit_round11.py) | Q1046, Q1029, Q1047, Q1038 | Find living people without diacritics, by a short name, and in file names and page descriptions. Flag paths that show a user name. |
| [Case files and searches](../scripts/evidence_audit.py) | Q1036, Q1037, Q1030, Q320, Q1052 | Name missing files, files that no row names and the sources of a single chain. Leave out rejected leads and searches that you finished later. |
| [Case reports](../tests/test_evidence_audit_round11.py) | Q1044, Q947, Q1045, Q945, Q939, Q946 | Check unknown IDs in the web report, any other report with `--report`, grades for two claims and grades in more tables. |
| [Scan log](../tests/test_scan_tools_round11.py) | Q1055, Q1069, Q1056, Q1057, Q1071, Q978, Q775, Q128 | Count read and pending images apart. Name skipped images, years that run backward, a changed result and a damaged line. |
| [Text search and crops](../scripts/htr_search.py) | Q1059, Q976, Q1062, Q981 | Rank a whole word and a near spelling above a part of a word. Show the scan's file name from ALTO. Hide login values in a crop note. |
| [Imports](../tests/test_import_and_report_round11.py) | Q1074, Q1090, Q1083, Q1051, Q1091, Q942 | Refuse misspelled fields. Keep the source type, record date and place. Log the date of the search and list leads that you reviewed before. |
| [PDF and web reports](../scripts/build_pdf.py) | Q1077, Q1078, Q1085, Q996, Q1079, Q866, Q1080, Q998, Q1084 | Note private files, email addresses, hidden text, shared cloud keys, files outside the folder, a missing encoding and sources that the text never cites. Check the color of a worded grade. |
| [Guides](../tests/test_guides_round11.py) | Q1086, Q994, Q1088 | Follow a person across Swedish household books. Correct the start of Italian civil registration by region. Say what the duplicate list can find. |

## Facts checked

| Change | Source |
|---|---|
| A Swedish household book covers several years, often five to ten | [Swedish National Archives, an example volume](https://sok.riksarkivet.se/?postid=ArkisRef+SE%2FVALA%2F00056%2FA+I) |
| Italian civil registration by region, with Sicily from 1820 | [FamilySearch: Italy Civil Registration](https://www.familysearch.org/en/wiki/Italy_Civil_Registration) |
| Veneto from 1 September 1871 | [Regione del Veneto](https://www.regione.veneto.it/web/veneti-nel-mondo/ricercheanagrafiche) |

Sources give both 1870 and 1871 for Rome. The guide says so.

