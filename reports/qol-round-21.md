# Twenty-first review of the genealogy skill

[Full ranking](qol-rice.csv) · [Ranking method](qol-ranking-review.md) · [Previous review](qol-round-20.md)

This review covers what a check leaves unsaid. An audit without faults now names the living people in your report. The comparison of two trees names a surname that an edit deleted. A long read that stops for your approval says so again when you come back.

We added 100 ideas. The list now holds 2,052. We selected 91 of the 452 open ones, the top fifth, and built 89. Two stay open. Q1944 breaks an older privacy rule: a page with a hidden person stays in the list, with the name withheld. For Q2044 we found no official page that we could open with the closure years of Italian records. 1,526 changes are complete, 163 ideas are covered and 363 remain open.

## Method

We tried the ideas on fictional files before any change. Raters from two model families scored each new idea without sight of the other scores, and 39 ideas near the cut got a second vote. The [ratings](qol-ratings.csv) hold each answer.

The estimates concern development priorities. They play no part in grading family claims. Filter `round_21_rank` from 1 to 91 to see the selection.

Some older tests asked for the opposite of a new rule, such as three rows on Portuguese archives in two guides. We read each one before we changed it. Each test still checks its fact, in the one place where the fact now stands.

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Scan log](../tests/test_scan_log_round21.py) | Q1954, Q1953, Q1959, Q1955, Q1958, Q1957, Q1960, Q1956 | Repeat the need for approval when you resume. Keep a relative's name out of the list of books. Fill in the next image after a double page. |
| [Search in transcriptions](../tests/test_search_round21.py) | Q2006, Q2009, Q2007, Q2008, Q2005, Q2010, Q2004, Q974 | Say when two names stand far apart on a page. Name a short form such as “Ant.o”. Find “Ioannis” for “Joannes”. Put the priest's signature below other exact hits. |
| [Family tree check](../tests/test_gedcom_check_round21.py) | Q1984, Q1975, Q1979, Q1970, Q1985, Q1977, Q1976, Q1983, Q1982, Q1973, Q1978, Q1323 | Name a part of a name that an edit deleted. Put an added child without dates under privacy review. Count the facts without a source before and after. |
| [Evidence audit](../tests/test_evidence_audit_round21.py) | Q2028, Q2036, Q2033, Q2023, Q2035, Q2026, Q2030, Q2031, Q2034, Q2029, Q2032, Q2024, Q2021, Q2020 | Compare the dates in tables, headings and sentences without a tag. Say one cause once. End with the privacy review. |
| [Reports](../tests/test_reports_round21.py) | Q1995, Q1994, Q1998, Q2001, Q1987, Q1993, Q1996 | Put the pictures inside the copy for relatives, without the data that a camera adds. Keep the box with the main finds on one page. |
| [Family tree pictures](../tests/test_trees_round21.py) | Q1989, Q1999, Q1990, Q1991, Q2000, Q1997 | Print a tree page with one short command. Name the family groups without a link. |
| [Reading old books](../tests/test_method_guides_round21.py) | Q2012, Q2013, Q2011, Q2016, Q2018, Q2017, Q2015, Q2014 | Check a date in words against its neighbours. Start on the old German hand. Write the full form of a shortened word in one way. |
| [Method guides](../tests/test_method_guides_round21.py) | Q1980, Q2047, Q2002, Q1986, Q1968, Q1962, Q1967, Q1969, Q1965, Q1963, Q1966, Q2003 | Your own wish is reason enough to read on. Find the home village when you know only the country. Compare the trees in plain text first. |
| [Countries and archives](../tests/test_region_guides_round21.py) | Q2040, Q2037, Q2052, Q2048, Q2042, Q2051, Q2038, Q2019, Q2043, Q2046, Q2049, Q2039, Q2045, Q2050 | Give the start of civil registration for South America. Say that a great-grandchild can get a Polish copy, and that Spanish copies are free. |

## Tests with agents

We asked the same questions with the skill of the last review and the new guides, and graded the answers against fixed points. The guides were final then, apart from a few lines; the scripts were not.

| Question set | Cases | Answers per case and version | Old | New |
|---|---:|---:|---:|---:|
| [Online trees](../evals/34-online-trees.md) | 1 | 4 | 100% | 100% |
| [Parish investigation](../evals/33-parish-investigation.md) | 5 | 4 | 98% | 98% |
| [Long scan search](../evals/30-long-scan-search.md) | 5 | 4 | 100% | 100% |
| [Regional record routes](../evals/29-regional-record-routes.md) | 6 | 4 | 98% | 99% |

Our test tool finds no measured change in the first three sets. In the last one it calls one case better: a Norwegian search with too many hits went from 90% to 100%. We changed nothing for that question, so chance can explain it. In another case of that set, one of four new answers did not say that an online family tree is public; all four old answers said it. That case went from 100% to 95%, which the tool counts as the same. Most questions were easy for the old version too, so these tests can show only that nothing got clearly worse.

## Review

Independent critics worked in copies, ran the old and the new code on the same input, and had to prove a fault by a run. They were models of our own family; no second model family read the code of this round. They proved 49 faults in scripts and guides before the release. Each script got a second look after its repairs. The most serious ones:

- The audit printed the birth date of a living person if the register did not know the ID of the event.
- Loose matches pushed 12 pages with the exact name off the list.
- The scan log called a book finished after “end of births”, while the marriages were still open.
- A broken SVG picture kept the copy for relatives busy for 15 minutes. SVG files now stay outside the copy, as before.
- The guide for Italy gave a 70-year rule that ended in 2018.

## Limits

- The comparison of two trees can still miss a changed text in a fact that has both a date and a source, such as “3 children” and then “8 children”. It names the same change in a fact without a source.
- The copy for relatives asks about ages and birthdays, but not about “Anna is 84” or ages in words, because old texts use the same forms. It gives a few needless notes about people who died. Look at each picture yourself: no check reads the names on a photo.
- The audit compares dates only where the row, the heading or the full name makes the person clear. Two of its messages about the registers can still print the birth date of a living person. Do not share the output of the audit.
- After the early end of a book, the scan log keeps the book open if its label names more than one kind of record or a volume. It may then ask you once more.
- The search still takes a few ordinary short words for names, such as “Stan. cywilny”. It calls each of them a possible short form, not a match.
- We made the image of the round poster on a Mac only. The command for Windows and Linux is not tried.
- The first years for Ecuador and Peru come from secondary pages, because we could not open an official one.

## Performance on fictional data

We counted processor instructions, which do not depend on other programs. Compare the two columns only.

| Test, billions of instructions | Before | After | Change |
|---|---:|---:|---:|
| Check a tree of about 108,000 lines | 15.1 | 15.1 | 0% |
| Compare two versions of that tree | 39.4 | 40.1 | +2% |
| Audit 5,000 claims and a long report | 18.7 | 19.9 | +7% |
| Check a report with 40,000 paragraphs | 15.3 | 15.6 | +2% |
| Search 4,000 pages for two names | 31.8 | 30.7 | -4% |
| Hash 4,000 files | 2.7 | 2.7 | 0% |

The audit does more work because it now compares the dates of each table row and sentence. That costs about a tenth of a second for 5,000 claims.
