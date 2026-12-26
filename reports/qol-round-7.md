# Seventh review of the genealogy skill

[Full ranking](qol-rice.csv) · [Scoring scale](qol-review.md#scoring) · [Previous review](qol-round-6.md)

We retained the earlier 600 ideas and added 100. We excluded 305 completed changes and eight ideas that the current code already covers. We selected 78 of the 387 open ideas, the top fifth rounded up.

We implemented 71 new ideas and 7 earlier proposals. The full list now contains 383 completed changes, 8 covered ideas and 309 open ideas.

## Method

Four reviewers each read one group: tree, case, scans or report with guides. They ran the tools on small fictional files and wrote down the wrong or missing result. We merged 192 raw proposals, removed repeats and kept 100. We saved the other reproduced ideas for the next review.

We used the [original mix](qol-review.md#scoring) of 100 hypothetical tasks per quarter. We calculated `reach × impact × confidence_pct / 100 ÷ effort_hours`. These estimates concern development priorities. They play no part in grading family claims.

We sorted by the full score and then by permanent ID. The cutoff falls inside the group at 10.67, after Q631. Q632 starts the open list. Filter `round_7_rank` from 1 to 78 to see the selection. Run `python3 maintenance/rank_qol.py` to reproduce the full ranking. Add `--next` to preview the next 62 proposals.

## Earlier estimates

We tested the open ideas again. Q085, Q096, Q127, Q246 and Q346 already work, so we marked them `covered`. We revised 12 other estimates.

| ID | Before | Now | Reason |
|---|---:|---:|---|
| Q011 | 3.20 | 16.00 | A deleted custom tag gave no notice. The comparison needs one more counter. |
| Q099 | 1.75 | 18.67 | The comparison had no list of new date or format warnings. The code already ignores shifted lines. |
| Q129 | 1.17 | 2.00 | An earlier change solved part of it. |
| Q228 | 6.00 | 12.00 | An empty title passed with no message. One check finds it. |
| Q290 | 6.40 | 10.67 | Only the count inside a comparison was missing. |
| Q297 | 3.20 | 12.00 | We reproduced a term that lost its Hebrew letters without notice. |
| Q338 | 3.00 | 5.33 | A birth in 1999 BCE counts as possibly living. The fix is small. |
| Q340 | 6.00 | 12.00 | One bad byte showed only in the header. The reader already knows the state. |
| Q344 | 4.00 | 5.33 | The summary already covers most of it. |
| Q366 | 8.00 | 4.00 | Two titles in one report are rare. |
| Q542 | 8.00 | 12.00 | A long transcription stopped the audit. One limit in two files fixes it. |
| Q564 | 4.00 | 8.00 | A finished PDF was lost when the browser returned an error. |

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Tree comparison](../tests/test_tree_round7.py) | Q604, Q605, Q606, Q607, Q011, Q099, Q290 | Name lost links, pages, notes, tags and source details. List new warnings and records left out. |
| [Tree dates](../scripts/gedcom_check.py) | Q603, Q609, Q610, Q611, Q612, Q613 | Find impossible days and unusual forms. Compare life events with birth and a child with the father's death. |
| [Tree privacy](../tests/test_tree_round7.py) | Q601, Q602, Q614 | Keep a person marked living under review. Accept a dated death with a cause. Tell record keys from login keys. |
| [Tree files](../scripts/gedcom_check.py) | Q340, Q617, Q618, Q620 | Name bad bytes, a wrong character set and misplaced note lines. Skip empty spreadsheet rows. |
| [Evidence chains](../tests/test_evidence_round7.py) | Q624, Q625, Q626, Q627, Q631, Q634, Q638 | Join lookalike labels and links. Check a verified lead against its own scan. Read other spellings of a value. |
| [Report grades](../scripts/evidence_audit.py) | Q655, Q656, Q657, Q658, Q659, Q660, Q661, Q662 | Compare more grade forms and headings with the registers. Name the report and what it leaves out. |
| [Imports](../scripts/register_search.py) | Q542, Q636, Q637, Q639, Q640 | Accept long text and each ARK form. Refuse unknown fields. Keep the home folder private. |
| [Report check and PDF](../scripts/build_pdf.py) | Q228, Q645, Q648, Q649, Q652, Q653, Q654 | Find files, titles, images and citations without content. Print page numbers and source addresses. |
| [Downloads](../tests/test_files_round7.py) | Q690, Q692 | Name the file in each warning. Find a login page behind an XML declaration. |
| [Scan audit, log and crops](../tests/test_scan_round7.py) | Q675, Q676, Q677, Q679, Q680, Q681, Q683, Q689 | List empty and unplanned images and each duplicate. Refuse repeated options and region IDs. |
| [Transcription search](../tests/test_transcription_round7.py) | Q297, Q674, Q693, Q694, Q695, Q700 | Explain short names, word order and dropped letters. Skip export metadata. Print on older consoles. |
| [Guides](../tests/test_guides_round7.py) | Q621, Q622, Q623, Q642, Q643, Q644, Q665, Q667, Q668, Q669, Q670, Q671, Q673, Q686, Q687 | Correct calendar, language, proof and consent rules. Run the command and lead file as written. |

## Verification

We wrote a failing test for each tool change first. We changed one older test, which used an empty file in place of an image.

A second model from another company then read the tool changes. It reproduced eight problems, and we fixed all eight:

- Text such as `brak danych` (no data) beside a date counted as a confirmed death. Now only a word for death or a known cause does.
- A link could print the value of a key with an unknown name. The check now hides each key except those that name a record, image or order.
- The date check used the death field of a person marked living.
- A long table cell took seconds to read.
- The report check read `[7] January 1879` as a citation. It also misread `1 [13] stycznia` when the month was in italics.
- A heading that denies a biological parent counted as a claim of one.
- A search counted an export file without pages as complete when another file held text.

Automatic reviews of the pull request then found three more. We fixed them too:

- A lost citation could hide a page lost from another citation of the same source.
- A table row with two claims passed when an old grade stood in a remark, as in `Proven (was Probable)`.
- In a search of several exports, one with pages hid another without any.

One older fault stays open: the audit rejects `[C-0001: Probable; C-0002: Proven]`. Write one tag for each claim.

We compared the first 15 guide changes with the previous version on 68 fictional scenarios. No scenario got worse, 67 stayed the same and one got better. The better one asks for a disputed kinship path. Three short notes on tool use came after that comparison. We checked the import example in them with the importer.

We simulated a Windows console with code page 1252 on macOS. We did not run the tools on Windows.

## Performance on fictional data

We alternated the previous version and this one on one busy Mac. The table gives the best CPU time.

| Test | Before | After | Note |
|---|---:|---:|---|
| Check a tree of 108,009 lines | 0.71 s | 0.79 s | |
| Compare two versions of that tree | 1.55 s | 1.81 s | More lists |
| Audit 10,000 artifacts, 5,000 claims and a long report | 0.62 s | 0.91 s | More grade forms and headings |
| Check a report with 200,000 citations | 0.09 s | 0.18 s | |
| Hash 3,000 files | 0.26 s | 0.46 s | |
| Import 1,000 leads | 0.42 s | 0.43 s | |

Searches of 4,000 pages, audits of 20,000 images and scan logs of 200,000 lines took about the same time as before.

## What you may notice

- `evidence_audit.py` can fail on a report that passed before, because it now reads more grade forms and headings.
- `build_pdf.py --check-only` can fail on an older report with a citation number beyond the source list, an empty title or an error message saved as an image.
- `build_pdf.py --out` needs a name that ends in `.pdf`.
- `register_search.py` refuses a manual file with unknown top-level fields.
- `scan_montage.py --audit-only` returns 1 when an image file is empty.
- A comparison lists each lost custom tag. If a program drops one tag from each person, the list is long.
