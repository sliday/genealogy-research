# Sixth review of the genealogy skill

[Full ranking](qol-rice.csv) · [Scoring scale](qol-review.md#scoring) · [Previous review](qol-round-5.md)

We retained the earlier 500 ideas and added 100. We excluded 232 completed changes and three ideas that the current code already covers. We selected 73 of the 365 open ideas, the top fifth rounded up.

We implemented 54 new ideas and 19 earlier proposals. The full list now contains 305 completed changes, 3 covered ideas and 292 open ideas.

## Method

Four reviewers each read one group of tools: tree, case, scans or report. They ran the tools on small fictional files and wrote down the wrong or missing result. We merged their proposals, removed repeats and dropped the four weakest.

We used the [original mix](qol-review.md#scoring) of 100 hypothetical tasks per quarter. We calculated `reach × impact × confidence_pct / 100 ÷ effort_hours`. These estimates concern development priorities. They play no part in grading family claims.

We sorted by the full score and then by permanent ID. Ten candidates tied at 10.00. Four fit before the cutoff at Q513. Q514 starts the next group. Filter `round_6_rank` from 1 to 73 to see the selection. Use `round_5_score` to check earlier estimates. Run `python3 maintenance/rank_qol.py` to reproduce the full ranking. Add `--next` to preview the next 59 proposals.

## Earlier estimates

We tested the open ideas again. Q200, Q337 and Q357 already work, so we marked them `covered`. We revised 21 other estimates.

| ID | Before | Now | Reason |
|---|---:|---:|---|
| Q123 | 10.00 | 16.00 | A byte order mark hid a web page saved as CSV, JSON or XML. |
| Q126 | 2.56 | 6.40 | The scan log already holds the latest status. A count per reason needs one hour. |
| Q216 | 2.40 | 12.00 | A repeat import returned no search ID. The matching row was already at hand. |
| Q227 | 2.40 | 12.00 | An image with no `alt` attribute passed. One condition finds it. |
| Q296 | 2.40 | 4.00 | We reproduced two readings of one line counted as two terms. |
| Q350 | 3.20 | 12.00 | One good and one missing file printed an object instead of an array. |
| Q351 | 3.20 | 10.00 | A second spelling of one path printed a false duplicate. |
| Q359 | 3.20 | 4.00 | We reproduced a match across an empty line. It adds a candidate only. |
| Q364 | 3.60 | 18.00 | In a test print, a photo and its caption landed on different pages. |
| Q409 | 7.00 | 3.50 | The false join adds a candidate only. We lowered impact to 1. |
| Q413 | 3.20 | 6.00 | Both BigTIFF byte orders gave a false warning. |
| Q414 | 10.67 | 10.67 | We reproduced it for data exports only. Reach and effort both fell. |
| Q417 | 2.80 | 10.67 | A two-page TIFF gave page 1 with no notice. |
| Q434 | 10.67 | 3.20 | Snapshots sit in a folder per source. Only a hand-edited file can cause this. |
| Q435 | 8.00 | 2.13 | The script writes the filter field, so a stray key is rare. |
| Q438 | 2.40 | 8.00 | Missing-ID errors lack a line number. The scan already knows the place. |
| Q439 | 2.40 | 2.00 | A repeat import already restores the lost search row. |
| Q454 | 12.00 | 8.00 | A cut UTF-16 file is rare. We lowered reach to 2. |
| Q456 | 3.20 | 12.00 | We reproduced an old broken reference reported as new. |
| Q457 | 4.00 | 13.33 | We reproduced a second uncited event lost in a comparison. |
| Q458 | 8.00 | 0.50 | A family with 2,000 children took 0.25 seconds. Real families are far smaller. |

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Evidence chains](../tests/test_evidence_round6.py) | Q527, Q528, Q529, Q530 | Exclude leads however they are typed. Count dash variants once and empty marks never. Question groups that cite one locator. |
| [Claims](../scripts/evidence_audit.py) | Q531, Q532, Q533, Q539 | Compare stored hashes. Find links that no claim cites, grades above their support and a death before birth. |
| [Report audit](../tests/test_evidence_round6.py) | Q534, Q536, Q538, Q548 | Read typed variants of statuses and IDs. Skip link addresses. Print on consoles without Cyrillic. |
| [Imports](../scripts/register_search.py) | Q216, Q544, Q551, Q552, Q553 | Return the search ID. Skip empty rows. Mark unknown capture dates. Name the accepted fields. |
| [Tree privacy](../tests/test_tree_round6.py) | Q501, Q504, Q518 | List people without dates as unassessed. Flag stored tokens without printing them. Name people an edit exposes. |
| [Tree comparison](../scripts/gedcom_check.py) | Q456, Q457, Q502, Q503 | Keep repeat counts. Name lost events and citations. Question a reused ID. |
| [Tree chronology](../tests/test_tree_round6.py) | Q448, Q449, Q450, Q506, Q507, Q509, Q510 | Check cremation, divorce, children, events after death and future dates. Report dates the checks skip. |
| [Tree structure](../scripts/gedcom_check.py) | Q447, Q451, Q505, Q512, Q513, Q517, Q522 | Find duplicate links, versions and couples. Find text read as a tag. Check more uncited facts. |
| [Transcription search](../tests/test_transcription_round6.py) | Q405, Q571, Q572, Q573, Q574, Q577, Q581, Q582 | Name folders and files left out. Join old hyphens. Fold izhitsa. Count other matches. |
| [Scan log and montage](../tests/test_scan_round6.py) | Q417, Q583, Q584, Q587, Q589, Q592, Q593, Q594 | Name missing frames and new folders or units. Keep 16-bit tones. Include more image types. |
| [Downloads](../scripts/hash_artifact.py) | Q123, Q350, Q351, Q414, Q596, Q597 | Detect saved web pages and cut files. Keep one JSON shape. Hash each path once. |
| [Crops](../scripts/evidence_crop.py) | Q599, Q600 | Compare the scan with its registered hash. Ask for a page of a multipage TIFF. |
| [Report links](../tests/test_report_round6.py) | Q556, Q557, Q560 | Compare citation numbers with the printed list. Find missing linked scans. |
| [Report images and grades](../scripts/build_pdf.py) | Q227, Q364, Q555, Q558, Q559 | Require alt text and usable formats. Match a grade to its color. Find every template prompt. |
| [Guides](../references/evidence-and-identity-protocol.md) | Q470, Q474, Q492 | State what a checksum shows. Ask for consent to publish. Separate a clerk's copy from literacy. |

## Verification

We wrote a failing test for each tool change first. We changed four older tests. Three used an empty source record or an outdated grade color as filler. One expected a single JSON object from a batch with a missing file.

A second model from another company then read the tool changes. It reproduced 14 problems. We fixed these 12:

- A future death with a place closed the privacy review. So did a birth year of `0000`.
- A comparison missed a date removed from an event that stayed.
- Long notes took too long to scan for links.
- An imported lead gave a false hash warning for its local file.
- The check ignored a step-parent link on the child's side.
- Equal fonds and file numbers in two archives looked like one source.
- The report check missed a source ID inside a list item.
- A damaged later page of a TIFF stopped the contact sheet.
- A JPEG or PDF cut at an early end marker passed as complete.
- A PNG passed when its notes held the word `IEND`.
- A wrapped name went uncounted beside a complete one.

A last review of the finished change found four more faults and one older one. We fixed all five:

- Equal references with plural sheet words, such as `лл. 4`, looked like one source in two archives.
- A contact sheet stopped when a browser had numbered separate pages that share one name.
- A person with a dated cremation was listed as having no confirmed death.
- A case with `—` for an unknown source group failed the audit.
- The list of uncited facts could print part of a password when a long line split the link. The previous version did this too.

We left two as they are. A lone file such as `Mill 1850 (1)` could be a copy or the first of a series, so we read it as a copy. The scan log reads its earlier lines before each save to spot a new unit label.

We compared the three new guide rules with the previous version on 68 fictional scenarios. No scenario got worse, 67 stayed the same and one got better. The better one covers a mother named in a census. No new rule addresses it, so chance may explain the gain.

In a test print from Chrome, the old template put a photo on page 1 and its caption on page 2. The new one keeps both on page 2.

We simulated a Windows console with code page 1252 on macOS. We did not run the tools on Windows.

## Performance on fictional data

We alternated the previous version and this one on one busy Mac with Python 3.15.3. The table gives the best or median CPU time, or elapsed time for searches and files.

| Test | Before | After | Note |
|---|---:|---:|---|
| Check a tree of 124,107 lines | 0.36 s | 0.56 s | 21 more checks |
| Audit 50,000 artifacts and 25,000 claims | 1.60 s | 2.64 s | More checks. Local files with a hash add reading time. |
| Repeat an import into that case | 0.55 s | 0.38 s | |
| Check a report with 20,000 rows | 1.24 s | 1.48 s | |
| Search 5,000 pages for one name | 0.59 s | 0.64 s | Same matches |
| Search 5,000 pages for two rare names | 7.50 s | 7.41 s | Same matches |
| Search 5,000 pages with `--top 5000` | 0.57 s | 2.86 s | Counts the other matching lines of each page shown |
| Hash 1,000 files of 1 MB | 0.47 s | 0.49 s | Same hashes |

## What you may notice

- `evidence_audit.py --strict` can fail on a case that passed before, because it asks more questions.
- `build_pdf.py --check-only` can fail on an older report with missing alt text, a missing linked scan or a grade in the wrong color.
- `gedcom_check.py` returns 1 when a person lists the same family twice in one role.
- `htr_search.py` reports incomplete coverage when a folder holds unsearched subfolders or other file types.
- `scan_montage.py` now reads WebP, JFIF and JPEG 2000 files. If `f1.jpg` and `f1.webp` sit in one folder, it stops and reports a duplicate frame.
- `hash_artifact.py --json` returns a list for every call with two or more files.
