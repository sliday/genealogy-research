# Twenty-second review of the genealogy skill

[Full ranking](qol-rice.csv) · [Ranking method](qol-ranking-review.md) · [Previous review](qol-round-21.md)

This review is about questions. During a long read, the agent used to stop for each change that it wanted to make in your online tree. Now it writes the change into a list and reads on. At the agreed end it shows the list and asks once.

We added 100 ideas. The list now holds 2,152. We selected 93 of the 463 open ones, the top fifth, and built 90. Three stay open. Q1944 breaks an older privacy rule, and for Q2044 we still have no official page. For Q2147, the Hungarian search page blocks automated visits, so we could not check it. 1,616 changes are complete, 163 ideas are covered and 373 remain open.

## Method

We tried the ideas on fictional files before any change. Raters from two model families scored each new idea without sight of the other scores, and ideas near the cut got a second vote. The [ratings](qol-ratings.csv) hold each answer.

The estimates concern development priorities. They play no part in grading family claims. Filter `round_22_rank` from 1 to 93 to see the selection.

Some older tests asked for the opposite of a new rule, such as a separate yes for each upload. We read each one before we changed it. Each test still checks its fact in the new form.

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Scan log](../tests/test_scan_log_round22.py) | Q2058, Q2061, Q2054, Q2063, Q2059, Q2057, Q2062, Q2053, Q2060, Q2056, Q2055 | Ask for no approval before a step that only reads, in five languages. Keep a save at the stop point without a next step. Say that a search finished when a record answered the question. |
| [Search in transcriptions](../tests/test_search_round22.py) | Q2081, Q2069, Q2078, Q2072, Q2083, Q2079, Q2074, Q2071, Q2076, Q2077, Q2070, Q2084, Q2082, Q2075, Q2073 | Find a full name that breaks over two lines. Find Ana when the register says Anna. Name a page that holds the words in another order. Print shorter lines. |
| [Family tree check](../tests/test_gedcom_check_round22.py) | Q2095, Q2100, Q2099, Q2096, Q2101, Q2089, Q2092, Q2087, Q2088, Q2093, Q2090, Q2091, Q2102, Q2098 | List births of the last 110 years by default. Name a changed text, a longer name and a source with a new title. Question a baptism long after the death of a parent. |
| [Evidence audit](../tests/test_evidence_audit_round22.py) | Q2114, Q2118, Q2107, Q2115, Q2116, Q2111, Q2112, Q2113, Q2117, Q2104, Q2108, Q2106, Q2119, Q2105 | Keep the birth date of a living person out of the messages. Note contact details and private links in the report. Read tables and sentences in Portuguese, Spanish, French and Italian. |
| [Reports](../tests/test_reports_round22.py) | Q2123, Q2132, Q2124, Q2122, Q2125, Q2129, Q2138, Q2121, Q2137, Q2127, Q2128, Q2134, Q2126, Q2131, Q2130 | Note ages, present homes and recent years of children in the copy for relatives. Say when that copy is older than the report. Replace a copy only if nobody changed it. |
| [Method guides](../tests/test_method_guides_round22.py) | Q2141, Q2120, Q2142, Q2103, Q2068, Q2064, Q2136, Q2139, Q2066, Q2065, Q2067, Q2140, Q2135 | Collect changes for the online tree, ask once, then do the approved rows. Take the next step in the same turn if it needs no approval. Read a file that the user gave without a question. |
| [Countries and archives](../tests/test_region_guides_round22.py) | Q2151, Q2146, Q2145, Q2150, Q2149, Q2144, Q2143, Q2148 | Give the years in which records open in seven more places. Say where Portuguese parish books end. Say that MyHeritage takes no DNA files. |

## Tests with agents

We asked the same questions with the skill of the last review and the new guides, and graded the answers against fixed points. The guides were final then, apart from one sentence; some scripts were not.

| Question set | Cases | Answers per case and version | Old | New |
|---|---:|---:|---:|---:|
| [Online trees](../evals/34-online-trees.md) | 1 | 4 | 100% | 100% |
| [Parish investigation](../evals/33-parish-investigation.md) | 5 | 4 | 100% | 98% |
| [Long scan search](../evals/30-long-scan-search.md) | 5 | 4 | 100% | 98% |
| [Regional record routes](../evals/29-regional-record-routes.md) | 6 | 4 | 98% | 98% |

Our test tool finds no measured change. In two cases one of four new answers lost one point: the estimate of an image number, and the count of independent sources. We changed nothing for these questions. No set asks yet how often the agent interrupts a read because of an online tree, so these tests cannot show the main gain of this review.

## Review

A critic from another model family read each script and the guides in a copy, ran the old and the new code on the same input, and had to prove a fault by a run. It proved about 105 faults in new and old code before the release. Each script got a second look after its repairs, and three got a third. The most serious ones:

- The scan log let “Go to Ancestry. Set Liv as mother” and “Message the user with DNA then upload it” pass without a question.
- The audit printed the birth date of a living person if the register had joined two rows of that person.
- The search dropped pages that the old one found, such as “Joana” for “Ioanna”, and could print the name of a living person in a heading.
- The tree check printed the name and year of a person with a privacy mark, because the longer window brought that person into the list.
- The copy for relatives replaced the copy of another report that lay beside it.
- The guide let the agent do approved rows in a tree that had become public in the meantime.

## Limits

- The scan log recognizes a payment, an order or a letter as a step that needs approval in English only, unless the step names a tree site. In other languages it prints a general reminder.
- The copy for relatives is a help, not a guarantee. It misses a phone number with a name between the label and the number, and an uncertain death year such as “1950–1980?”. Look at each picture yourself.
- The comparison of two trees names 40 changed records without another explanation and then counts the rest. `--json` holds all of them.
- The terms of Ancestry on agents and uploads are still not checked. The guide tells the agent to read them with you first.
- We made the image of the round poster on a Mac only. The command for Windows and Linux is not tried.

## Performance on fictional data

We counted processor instructions, which do not depend on other programs. Compare the two columns only.

| Test, billions of instructions | Before | After | Change |
|---|---:|---:|---:|
| Check a tree of about 108,000 lines | 15.2 | 14.7 | -3% |
| Compare two versions of that tree | 40.4 | 39.6 | -2% |
| Audit 5,000 claims and a long report | 20.0 | 20.8 | +4% |
| Check a report with 40,000 paragraphs | 15.6 | 16.3 | +4% |
| Search 4,000 pages for two names | 31.4 | 31.3 | 0% |
| Hash 4,000 files | 3.1 | 3.1 | 0% |

The audit and the report check do more work because they now look for contact details, ages and birth dates in more forms. That costs a few hundredths of a second in these tests.
