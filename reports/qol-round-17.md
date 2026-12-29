# Seventeenth review of the genealogy skill

[Full ranking](qol-rice.csv) · [Ranking method](qol-ranking-review.md) · [Previous review](qol-round-16.md)

We put the open requests of users into the master list. 31 new entries come from field reports, a user's request for better family tree pictures and three neighboring projects. 21 more had waited since the last review. The list now holds 1,652 ideas. We selected 80 of the 398 open ones, the top fifth, and built two picture tools on direct request. 1,171 changes are complete, 163 ideas are covered and 318 remain open.

## Method

We ran each request on fictional files or gave it to an agent as a question before any change. Seven requests turned out to work already: agents gave two good answers without a new rule. We count them as covered.

Raters from two model families scored each new idea without sight of the other scores or the ranking. Two more raters scored the ideas near the cut. The [ratings](qol-ratings.csv) hold each answer.

One selected idea, Q1470, would have read scans in gray to save time. A measurement showed that it changes pixels by up to 41 of 255 steps. We closed it, and the next idea in the ranking took its place.

The two picture tools did not compete. A user asked for them, and their scores alone would have put them near ranks 178 and 402.

The estimates concern development priorities. They play no part in grading family claims. Filter `round_17_rank` from 1 to 80 to see the selection.

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Family tree picture](../tests/test_family_tree_round17.py) | Q1601 | Draw one connected tree from a GEDCOM file as an offline page and poster. Number and color each marriage, and hang each child under its own two parents. Name full, half and step-siblings. Keep every name, date and place of a hidden person out of the page source. |
| [Ancestor poster](../tests/test_ancestor_fan_round17.py) | Q1602 | Draw up to ten generations of one person's ancestors in rings. Mark an ancestor who stands in two places, an adoption and a disputed link. |
| [Relations and gaps in a tree](../tests/test_gedcom_check_round17.py) | Q1605, Q1606, Q1603, Q1608, Q810, Q909, Q1310, Q818 | Say how two people are related, with the path and its uncited links. List the ancestors where each line ends. Name a loop, a sex that conflicts with a role, and a couple born 40 or more years apart. |
| [Tree comparison](../tests/test_gedcom_compare_round17.py) | Q1001, Q1004, Q1126, Q1204, Q1218, Q831 | List facts that vanished with a merged person, a lost witness role and a replaced transcript, with the old line. Ignore rewrapped notes and restored accents. |
| [Sources in a tree](../tests/test_gedcom_compare_round17.py) | Q098, Q720, Q916, Q1012, Q1013, Q1513, Q1223, Q1212, Q1305 | Count gaps by event type. List unused sources, equal titles and events that stand twice. Accept `P-0001`. Keep the privacy review when the death place says that the person lives. |
| [Records behind a claim](../tests/test_evidence_audit_round17.py) | Q1609, Q1611, Q1612, Q1610, Q1536, Q1444, Q1613, Q1048 | Count one scan once when two links differ only in zoom. Question an exact birth date that rests on an age, one image for two years, and a quotation that differs from the saved reading. Give the last access state of each site. |
| [Registers and reports](../tests/test_evidence_audit_b_round17.py) | Q1238, Q952, Q838, Q1130, Q1141, Q847, Q852, Q1449, Q1246 | Report a merge into a missing person and a loop of parents. Read `[C-0001: Proven; C-0002: Possible]`. Leave film numbers alone. Keep an open birth such as `1850+` in the privacy review. |
| [Search for a whole case](../tests/test_search_round17.py) | Q1616 | Search the saved pages for all people in the register at once. Leave out people who may be living. |
| [Scan log](../tests/test_search_round17.py) | Q126, Q1067, Q1161, Q1162 | Count `001-012` as 12 images, and open images by reason. Ask whether `14V` is the page logged as `14v`. |
| [Search in transcriptions](../tests/test_transcription_round17.py) | Q409, Q579, Q880, Q888, Q966, Q967, Q1156, Q1172, Q1273, Q1377, Q1454, Q1455, Q1473 | Show the closest line for a known name that the search missed. Group a repeated signature. Count a page once in two formats. Keep Belarusian and Serbian letters. |
| [Imports and downloads](../tests/test_import_round17.py) | Q1192, Q1492, Q1075, Q887 | Keep a scan location that arrives with a known lead. Name curly quotes in a broken file. Drop an invented midnight. Flag a PDF that stops in a later part. |
| [Reports](../tests/test_report_round17.py) | Q1599, Q985, Q993, Q1283, Q1082, Q858, Q567 | Warn when a photo holds the place where someone took it. Name a misspelled grade, Markdown marks and another text encoding, with the line. Show the size of the files to send. |
| [Scans](../tests/test_scan_images_round17.py) | Q1614, Q1064, Q983, Q1368, Q585 | Cut a page into overlapping tiles for close reading. Read frame 36 from `f_0036_300dpi.jpg`. Question a spread made of two double pages. |
| [Guides](../tests/test_guides_round17.py) | Q1620, Q1621, Q1622, Q1626, Q999, Q1630 | Offer goals when the user names none. Give new, confirmed, corrected and open items at a checkpoint. Rank leads by what each could settle. State the FamilySearch rules for apps and AI. Test an ancestor known only from online trees. |


## Review by a second model

A model from another family read each group of changes and ran its own examples. It proved 45 faults, and we corrected 44 with tests. Later reads of the picture tools and of the pull request proved more, among them a name cut at a line break in the file and a death range that ends in the future. We corrected those too. The most serious ones: a picture tool could write over the GEDCOM file through a hard link, and several new outputs printed the name of a living person. Long names, names wrapped over two lines, other case forms and confidential family records each gave such a leak. A list of italic names could hold the audit for 32 seconds. The builders then tried random registers and trees to look for more leaks, and corrected what they found.

We kept one behavior that the reviewer called wrong. If a register names two people as each other's parent, the audit asks you to check the direction, even if one of the two links is a step link. A person can be the stepparent of their own parent only after a marriage to a grandparent. A reversed row is more likely.

A fresh agent received two short family notes in Russian and one sentence as its task. It built one connected tree of 28 people, with three marriages, half-siblings and a stepson in the right places.

## Limits

- Q1283 is half complete: the report check does not name a missing PDF, because older tests fix that silence.
- Q1368 is partial. A Linux screenshot name such as `Screenshot from 2026-07-12 10-18-33` still sorts by its date.
- Q1067 stops after two dated labels.
- Q1618 counts as covered, although the test answers did not mention the number of people.
- `gedcom_check.py --kinship` is slow on a made-up line of 50,000 generations.
- The whole-family tree repeats its colors after four marriages of one person. The numbers still tell them apart.
- A person without any date shows as “Private” in both picture tools, even if a child was born long ago.
- Two Matricula links that differ only in the language count as two sources.
- The audit does not read ages written in words. In a loose search, “Marta” can match “Maria”.
- We compared old and new guides on nine scenarios and measured no change. Two of them (GEDCOM edits and online GEDCOM tools) got 20 answers per version, the other seven one or two. No answer opened the new picture guide, so only the trial above tests it.

## Performance on fictional data

We counted processor instructions, which do not depend on other programs. Compare the two columns only.

| Test, billions of instructions | Before | After | Change |
|---|---:|---:|---:|
| Check a tree of about 108,000 lines | 13.8 | 14.6 | +6% |
| Compare two versions of that tree | 36.1 | 37.5 | +4% |
| Audit 5,000 claims and a long report | 15.5 | 16.7 | +8% |
| Search 4,000 pages for two names | 35.1 | 31.6 | -10% |
| Check a report with 40,000 paragraphs | 12.1 | 12.2 | +1% |
| Hash 4,000 files | 3.2 | 2.9 | -9% |

A privacy check first made the tree check 40% slower. It now reads a date only if a place holds a word such as “living”, and the output is the same.

The whole-family tree of 3,947 people takes about half a second. The round poster takes 0.1 seconds for the same file, and 2.7 seconds for a file with 239,811 people.

## What you may notice

- Suggested search commands stand in double quotes, so they also work in the Windows terminal.
- `htr_search.py --people` hides a line if it can name a living person. In random pages it hid about 3 of 100 lines without need.
- `htr_search.py` counts a file with another reading of a line as a page of its own.
- `scan_log.py --summary` holds `pending_by_status`, which is `{}` if nothing is pending.
- `evidence_audit.py` shows `site_access` and `living_names_in_report` in its JSON, and can warn on a case that passed before.
- `gedcom_check.py --list-gaps` and `--kinship` leave out confidential families and give only their number.
- `build_pdf.py` names photos that hold the place where someone took them.
