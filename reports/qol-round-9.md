# Ninth review of the genealogy skill

[Full ranking](qol-rice.csv) · [Scoring scale](qol-review.md#scoring) · [Previous review](qol-round-8.md)

We retained the earlier 800 ideas and added 100. We excluded 465 completed changes and eight ideas that the code already covered. We selected 86 of the 427 open ideas, the top fifth rounded up.

We implemented 33 new ideas and 53 earlier proposals. The full list now contains 551 completed changes, 8 covered ideas and 341 open ideas.

## Method

One reviewer studied how other tools help with the same work. Four reviewers each read one group: tree, case, scans or report with guides. They ran the tools on small fictional files and wrote down the wrong or missing result. We removed repeats, kept 100 ideas and saved 42 for the next review.

Twelve selected changes started from another tool or guide:

| Source | What we took from it |
|---|---|
| [Gramps](https://www.gramps-project.org/wiki/index.php/Gramps_6.0_Wiki_Manual_-_Tools) and its [verify tool](https://raw.githubusercontent.com/gramps-project/gramps/master/gramps/plugins/tool/verify.py) | Review the ages of parents. Prefer media paths that work on another computer. |
| [Transkribus tags](https://help.transkribus.org/textual-tags) and [smart search](https://help.transkribus.org/smart-search) | Search stored expansions. Explain which readings an export leaves out. |
| [Autoresearch genealogy](https://github.com/mattprusak/autoresearch-genealogy/blob/main/checklists/verify-an-ai-finding.md) | Question a fact that rests only on another family tree. |
| [Genealogy MCP](https://github.com/ondrnovy/genealogy-mcp) | Compare a stated age with the dates. Count citations without a page. |
| [Cowork genealogy](https://raw.githubusercontent.com/PioneerAIAcademy/cowork-genealogy/main/docs/catalog.md) | Check ages in case events and removed relatives in a shared tree. |
| [Genea](https://github.com/jrumanov/genea) | Check a machine transcript for loops and a missing end. |
| [A study of census counts of children](https://pmc.ncbi.nlm.nih.gov/articles/PMC8631723/) | Use the children born and living to look for missing children. |

We took ideas and wrote our own code. The study has gaps. The WikiTree pages opened empty, and we read about webtrees, RootsMagic and Family Tree Maker only through search summaries.

We used the [original mix](qol-review.md#scoring) of 100 hypothetical tasks per quarter. We calculated `reach × impact × confidence_pct / 100 ÷ effort_hours`. These estimates concern development priorities. They play no part in grading family claims.

We sorted by the full score and then by permanent ID. The cutoff falls inside the group at 8.00, after Q798. Q799 starts the open list. Filter `round_9_rank` from 1 to 86 to see the selection. Run `python3 maintenance/rank_qol.py` to reproduce the full ranking. Add `--next` to preview the next 69 proposals.

## Earlier estimates

We tested the open ideas again and revised nine estimates. For Q789 the factors changed and the score stayed at 8.00.

| ID | Before | Now | Reason |
|---|---:|---:|---|
| Q129 | 2.00 | 0.80 | The scan log already names most labels with different zero padding. |
| Q209 | 2.00 | 13.33 | The frame check called a HEIC scan missing and did not mention the file. |
| Q339 | 0.67 | 2.00 | One small check is enough. |
| Q418 | 2.40 | 4.00 | The run already prints the totals, so little work remains. |
| Q419 | 4.27 | 8.00 | The advice exists elsewhere and needs one more place. |
| Q460 | 2.00 | 5.00 | We reproduced the gap, and the line number is at hand. |
| Q561 | 8.00 | 12.00 | The report check already stores most line numbers. |
| Q705 | 6.00 | 2.00 | The list took 2 seconds for 20,000 citations, so few people wait. |

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Tree comparison](../tests/test_tree_round9.py) | Q815, Q822, Q816, Q821, Q823, Q824, Q825, Q826, Q712 | Name replaced dates, texts cut short, emptied facts, lost pictures and sources lost with a removed person. |
| [Tree comparison limits](../scripts/gedcom_check.py) | Q608, Q716, Q717 | Name a new version or character set, records with only a new change date, and a renumbered tree. |
| [Tree dates and sources](../tests/test_tree_round9.py) | Q801, Q813, Q812, Q808 | List unusual parent ages and a stated age that does not fit. List facts that rest on another tree and citations without a page. |
| [Tree privacy](../scripts/gedcom_check.py) | Q828, Q806, Q709 | Find email addresses in notes, paths that show a user name and records marked confidential. |
| [Tree and registers](../tests/test_tree_round9.py) | Q616, Q706, Q723, Q732, Q724 | Keep godparents out of the unlinked list. Accept step and adoptive rows. End with one result line. |
| [Case proof](../scripts/evidence_audit.py) | Q850, Q628, Q629, Q836, Q730, Q746 | Question a grade that rests on an online tree or an unreadable record. Recognize one FamilySearch record behind two links. |
| [Case events](../tests/test_evidence_round9.py) | Q851, Q731, Q540 | Flag a parent under 14, an event outside a person's life and a Julian date that nobody converted. |
| [Case files](../scripts/evidence_audit.py) | Q837, Q641, Q735, Q749, Q750, Q554 | Name living people whom a report names. Check search IDs, Windows paths and crop hashes. |
| [Report grades](../tests/test_evidence_round9.py) | Q742, Q743, Q758 | Read a wrapped tag, an ID with a wide dash and the chronology table. |
| [Imports](../scripts/register_search.py) | Q545, Q635, Q745 | Name the damaged row or file. Accept a checked lead that holds the hash of its scan. |
| [Report check](../tests/test_files_round9.py) | Q561, Q860, Q861, Q862, Q863, Q864, Q563, Q651, Q760 | Give line numbers. Check spoken and superscript source numbers, dead links and remote images. List the files to send with the report. |
| [PDF and downloads](../scripts/build_pdf.py) | Q770, Q793, Q794 | Keep folder names out of the PDF. Find TIFF, ZIP and WebP files that lost their end. |
| [Frame checks and sheets](../tests/test_scan_round9.py) | Q209, Q872, Q871, Q789, Q781 | Name scans in other formats and login pages saved as images. Turn a page before the half is cut. |
| [Scan log and crops](../scripts/scan_log.py) | Q419, Q776, Q798, Q773, Q791 | Suggest a close label. Refuse a blank case folder. Hide login values in a crop note. |
| [Transcription search](../tests/test_transcription_round9.py) | Q869, Q797, Q578, Q697, Q699, Q779, Q780 | Search stored expansions and text kept for a whole region. Name the likely encoding of a file. |
| [Guides](../tests/test_guides_round9.py) | Q895, Q892, Q896, Q891, Q897, Q893, Q894, Q725, Q726, Q739, Q756, Q763 | Correct census, proof, name and date rules. Remove advice to automate a site that asks for a person. |

## Verification

We wrote a failing test for each tool change first. We changed one older test helper, because the report check now prints a list of files after its result.

A second model from another company read all tool changes. It reproduced ten problems that we fixed:

- Two different readings of one page region joined into a surname that neither holds.
- A page number after a source number failed the report check, and so did a spoken list of two sources.
- A WebP file without its last byte and a ZIP file without its last ten bytes passed as complete.
- “Not yet Proven” in a chronology table counted as Proven.
- A repeat import accepted a changed capture time in a snapshot that nobody had checked yet.
- A date comparison printed private text from a date line.
- A deleted note about a change counted as a new change date only.
- Two death dates with two fitting ages gave a false age warning.

A review of the pull request then found two more, which we fixed too. A page number after a linked `[1]` failed the report check. The crop tool did not read register paths written on Windows.

Limits that remain:

- With the default window of 100 years, a birth written `1924-30` counts as 1924, so the person can stay out of both privacy lists. Write such a range as `BET 1924 AND 1930`, or use `--privacy-years 110`. The idea stays on the open list.
- The search for living people in a report needs the full name as the register writes it. It misses inflected names and `Mill, Anna`.
- The check for cut files can miss a JPEG-compressed TIFF that lost only its last few bytes.
- Phone numbers inside notes are not flagged.

We compared the guide changes in the first two commits with the previous version on 68 fictional scenarios. One got better, none got worse and 67 stayed the same. The better one adds a mother from a census to a tree. Its score rose from 86% to 98% over 20 answers for each version. Later notes on the new lists came after that comparison. We checked them against the tools.

We did not run the tools on Windows.

## Performance on fictional data

We alternated the previous version and this one on one Mac. The table gives the best CPU time of four runs. Other programs kept the Mac busy, so all figures are higher than in the last review. Read a small gain as noise. The comparison of two trees takes about a third longer, because it now looks for more kinds of loss.

| Test | Before | After | Note |
|---|---:|---:|---|
| Check a tree of about 108,000 lines | 0.94 s | 0.98 s | More lists |
| Compare two versions of that tree | 2.12 s | 2.83 s | More kinds of loss |
| Audit 5,000 claims and a long report | 0.83 s | 1.03 s | More checks |
| Search 4,000 pages for two names | 4.55 s | 3.86 s | Noise |
| Check a report with 40,000 paragraphs | 0.56 s | 0.52 s | Line numbers |
| Hash 3,000 files | 0.27 s | 0.24 s | |

## What you may notice

- `evidence_audit.py` can warn on a case that passed before. A grade that rests only on an online tree, or on a record that nobody can read, now asks for a review.
- `gedcom_check.py` can list many citations without a page. A source with one document needs none.
- `scan_montage.py --half` now cuts the half after `--rotate`. A saved command for sideways spreads can give the other half.
- The PDF leaves out links to local scans. The HTML keeps them.
- `build_pdf.py --check-only` lists the files to send with the report after its result line.
- A blank `--case-dir` is an error. Use `.` for the current folder.
