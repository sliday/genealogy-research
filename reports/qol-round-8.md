# Eighth review of the genealogy skill

[Full ranking](qol-rice.csv) · [Scoring scale](qol-review.md#scoring) · [Previous review](qol-round-7.md)

We retained the earlier 700 ideas and added 100. We excluded 383 completed changes and eight ideas that the code already covered. We selected 82 of the 409 open ideas, the top fifth rounded up.

We implemented 35 new ideas and 47 earlier proposals. The full list now contains 465 completed changes, 8 covered ideas and 327 open ideas.

## Method

Four reviewers each read one group: tree, case, scans or report with guides. They ran the tools on small fictional files and wrote down the wrong or missing result. We combined their 73 proposals with 87 that we saved in the last review and tested the saved ones again. We removed repeats, kept 100 and saved 57 for the next review.

We used the [original mix](qol-review.md#scoring) of 100 hypothetical tasks per quarter. We calculated `reach × impact × confidence_pct / 100 ÷ effort_hours`. These estimates concern development priorities. They play no part in grading family claims.

We sorted by the full score and then by permanent ID. The cutoff falls inside the group at 8.00, after Q537. Q540 starts the open list. Filter `round_8_rank` from 1 to 82 to see the selection. Run `python3 maintenance/rank_qol.py` to reproduce the full ranking. Add `--next` to preview the next 66 proposals.

## Earlier estimates

We tested the open ideas again and revised six estimates.

| ID | Before | Now | Reason |
|---|---:|---:|---|
| Q196 | 3.20 | 1.00 | The search already joins most ALTO words split across lines. |
| Q339 | 5.33 | 0.67 | The person keeps the name, and no common program writes such a line. |
| Q360 | 1.33 | 1.60 | The JSON output already shows the patterns. The rest is a small fix. |
| Q521 | 10.00 | 5.00 | The JSON output already lists all format warnings. Only the terminal text stops at 40. |
| Q564 | 8.00 | 24.00 | Chrome hung in two of three exports. The tool then discarded a finished PDF after six minutes. |
| Q666 | 10.00 | 4.00 | The guide now puts the index state inside each record, and the import keeps it. |

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Tree comparison](../tests/test_tree_round8.py) | Q710, Q701, Q702, Q524 | Name lost associates, register IDs, privacy marks, adoption marks and date qualifiers. Warn when both files hold the same bytes. |
| [Tree dates](../scripts/gedcom_check.py) | Q713, Q703, Q508, Q511 | Give the GEDCOM 7 form of a Julian date. List date text that the checks cannot read, reversed ranges and marriages outside a spouse's life. |
| [Tree privacy](../tests/test_tree_round8.py) | Q714, Q715, Q514 | Accept an execution or shooting as text for a dated death. Use a child's christening. List contact details and identity numbers. |
| [Tree people and links](../scripts/gedcom_check.py) | Q515, Q516, Q615 | Name two birth families, possible duplicates and child links without a source. |
| [Tree files](../tests/test_tree_round8.py) | Q704, Q619, Q520, Q523, Q454 | Warn about wrong letters and skipped version checks. Split lines at real line ends. Explain a cut-off UTF-16 file. |
| [Report grades](../scripts/evidence_audit.py) | Q727, Q741, Q738, Q740, Q754, Q663 | Read more grade forms and `report.html`. |
| [Case audit](../tests/test_evidence_round8.py) | Q632, Q630, Q633, Q547, Q549, Q550, Q438, Q537 | Compare events with their claims. Accept a resolved conflict. Shorten repeated warnings and show the first line of an unknown ID. |
| [Imports](../scripts/register_search.py) | Q728, Q546, Q734 | Never reuse the ID of a deleted lead. Keep the UTF-8 marker. Name the unread part of an import. |
| [PDF export](../scripts/build_pdf.py) | Q564, Q767, Q768, Q646 | Keep a finished PDF when the browser hangs. Refuse to replace a PDF from another program. Print closed sections. |
| [Report check](../tests/test_files_round8.py) | Q759, Q764, Q766, Q566, Q647, Q565, Q226 | Turn doubtful citation numbers into notes. Name links without `https://`, paths tied to one computer and comments that remain. |
| [Downloads and images](../scripts/hash_artifact.py) | Q691, Q650 | Check JFIF, JPEG 2000 and DjVu scans. Reject a report image that lost its end. |
| [Contact sheets and scan log](../tests/test_scan_round8.py) | Q787, Q678, Q682, Q588, Q591, Q788, Q684 | Explain empty results, left pages and a shifted sample. Skip the number that Finder adds to a copy. Keep 12-bit scans visible. |
| [Crops](../scripts/evidence_crop.py) | Q774, Q685, Q688, Q782 | Name a missing or unreadable scan. State the direction of rotation. Print on older consoles. |
| [Transcription search](../tests/test_transcription_round8.py) | Q786, Q784, Q783, Q785, Q696, Q575, Q698, Q777 | Find names split across lines and names with mixed scripts. Name the fields and the image of a page. |
| [Guides](../tests/test_guides_round8.py) | Q707, Q761, Q708, Q757, Q762, Q664, Q672, Q736, Q244, Q385, Q386, Q467, Q479, Q478 | Correct calendar, privacy, grade and source rules. Keep deleted text, declined questions and withdrawn identifications apart from other notes. |

## Verification

We wrote a failing test for each tool change first. We changed older tests in two places. One expected an error for a plain number beyond the source list, which is now a note. The other expected one fixed next step after a partial import.

One result differs from the plan. `[9, f. 14v]` fails when the list has fewer than nine sources, but `[2, 9]` gives a note, because 9 can be a page.

A second model from another company then read all tool changes. It reproduced 18 problems that we fixed. Six examples:

- Text such as `stracony kontakt` (lost contact) beside a date counted as an execution.
- A birth range `1900–99` hid a person who may be living.
- A register could reuse a deleted ID written with a wide dash.
- `Jan Kowal` above a line that starts with `skarżył` (complained) counted as the surname Kowalski.
- A browser that closed could leave a helper program running.
- An escaped prompt with one bold word passed without a message.

It named other cases that we left as they are:

- A dark 16-bit scan with no value above 4095 counts as a 12-bit scan, so the sheet shows it brighter.
- A page read with an old encoding counts as UTF-8 when all its bytes are valid UTF-8. The search names each such file.
- An export folder without pages gives an error even if another export inside it holds pages.
- The suggested command for a JSON field whose name starts with a hyphen needs `--json-field=NAME`.
- The PDF tool can mishandle artificial input: a browser that stops for over a second in the middle of a PDF with an early end marker, a helper that ignores the stop signal, a prompt padded with 201 spaces, or one tag with thousands of escaped attributes.
- A note on a link tied to one computer prints that path in your terminal.

We compared the first 15 guide changes with the previous version on 68 fictional scenarios. All 68 stayed the same: none got better and none got worse. We made these changes to correct facts and commands, and each has its own test. Short notes on the new lists came after that comparison. We checked them against the tools.

We exported three reports with the installed Chrome. Each took about one second and left no program running. We did not run the tools on Windows, where the export stops a browser in a different way.

## Performance on fictional data

We alternated the previous version and this one on one Mac. The table gives the best CPU time of four runs.

| Test | Before | After | Note |
|---|---:|---:|---|
| Check a tree of about 108,000 lines | 0.74 s | 0.83 s | More date and name checks |
| Compare two versions of that tree | 1.09 s | 1.31 s | More lists |
| Audit 5,000 claims and a long report | 0.38 s | 0.44 s | More grade forms |
| Search 4,000 pages for two names | 2.56 s | 3.03 s | Names split across lines |
| Check a report with 40,000 paragraphs | 0.33 s | 0.39 s | |
| Hash 3,000 files | 0.24 s | 0.25 s | |

## What you may notice

- `build_pdf.py` prints `Note:` lines. Read them and decide. They do not stop the export.
- `build_pdf.py --out` refuses to replace a PDF that another program made.
- `evidence_audit.py` can fail on a report that passed before, because it reads more grade forms and `report.html`.
- `htr_search.py` can return a name joined from two lines without a hyphen. It marks the guess and ranks it last. Check the image. Use `--max-edits 0` to turn these joins off.
- `scan_montage.py --spread` names its output `spread-` unless you give a prefix.
- `gedcom_check.py` can list many people under the new notes on dates, duplicates and child links. Each note asks for a look at the record.
