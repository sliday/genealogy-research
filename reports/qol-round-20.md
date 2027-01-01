# Twentieth review of the genealogy skill

[Full ranking](qol-rice.csv) · [Ranking method](qol-ranking-review.md) · [Previous review](qol-round-19.md)

This review covers the work after a find: changes in an online tree that need your approval, a copy for relatives that is safe to send, and a long read of a book that ends before the plan does. It also hides living people in more of the forms in which old pages write a name.

We added 100 ideas. The list now holds 1,952. We selected 89 of the 441 open ones, the top fifth, and built 88. Q1944 works only in part, so it stays open. We built one more whose score was lower, Q1886, because it makes the tree check faster. 1,437 changes are complete, 163 ideas are covered and 352 remain open.

## Method

We tried the ideas on fictional files before any change. Raters from two model families scored each new idea without sight of the other scores. The [ratings](qol-ratings.csv) hold each answer.

The estimates concern development priorities. They play no part in grading family claims. Filter `round_20_rank` from 1 to 89 to see the selection.

Ten places in older tests asked for the opposite of a new rule, such as silence when a report gives a wrong birth year. We read each one before we changed it.

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Coming back to a case](../tests/test_flow_round20.py) | Q1865, Q1860, Q1859, Q1864, Q1868, Q1862, Q1861, Q1863, Q1866, Q1869, Q1867 | Answer the user's new question before the recap. Look for tree changes that were not finished, and mark the ones the user approved. Ask about a sent letter once. |
| [Closure years and online sources](../tests/test_guides_round20.py) | Q1919, Q1904, Q1903, Q1905, Q1911, Q1906, Q1912, Q1908, Q1916, Q1907, Q1910, Q1913, Q1914, Q1917, Q1915 | Say that a recent record is closed, not missing, and who can give it. Give the years for Poland, France, Norway, the Netherlands and Belgium. Replace dead links. |
| [Scan log](../tests/test_scan_tools_round20.py) | Q1856, Q1951, Q1952, Q1855, Q1858, Q1950, Q1854, Q1857, Q1853 | Name the images that are still open when a book ends. Ask for approval before a step that writes, calls, asks a person or changes an online tree. Take the following image as the next one only in a plain run. |
| [Contact sheets](../tests/test_scan_tools_round20.py) | Q1949, Q1947, Q1948 | Keep the frame numbers readable. Print the label for the log when a frame is missing. Show both halves of each spread in one run. |
| [Search in transcriptions](../tests/test_search_round20.py) | Q1943, Q1945, Q1940, Q1939, Q1946, Q1942, Q1941 | Hide living people written as “B. Noronha”, “Fran.co” or between the labels of a form. Put “Ant.o Prata” first when you search for Antonio. |
| [Family tree check](../tests/test_gedcom_check_round20.py) | Q1870, Q1885, Q1877, Q1873, Q1875, Q1878, Q1874, Q1871, Q1872, Q1881, Q1879, Q1876, Q1880, Q1883, Q1886 | List facts that gained a source and notes that were added. Treat “about 1850” and then “12 March 1850” as a better date. Say on whose side a missing ancestor stands. |
| [Evidence audit](../tests/test_evidence_audit_round20.py) | Q1921, Q1933, Q1929, Q1925, Q1926, Q1922, Q1923, Q1924, Q1935, Q1934, Q1928, Q1927, Q1920, Q1931, Q1932, Q1930, Q1936 | Compare years, tables and headings of the report with the events. Question a sentence that turns parent and child round. |
| [Reports and pictures](../tests/test_reports_round20.py) | Q1894, Q1888, Q1900, Q1887, Q1901, Q1891, Q1889, Q1895, Q1902, Q1896, Q1898, Q1890 | Name the lines that the copy for relatives hid, and the files to send with it. Keep the grade of each event visible on a phone. |

## Tests with agents

We asked the same questions with the skill of the last review and the new guides, and graded the answers against fixed points. The guides were final then; the scripts were not.

| Question set | Answers per version | Old | New |
|---|---:|---:|---:|
| [Programs for a tree file](../evals/06-gedcom-tools-order.md) | 4 per case | 84% | 91% |
| [Online trees](../evals/34-online-trees.md) | 4 | 100% | 100% |
| [Coming back and first steps](../evals/36-coming-back-and-first-steps.md) | 4 per case | 98% | 100% |

Our test tool calls all of these results “no measured change”: with four answers, a difference of this size can be chance. They show that nothing got worse. Most changes of this review are in scripts, and the tests in the table above check those.

## Review

Independent critics worked in copies, ran the old and the new code on the same input, and had to prove a fault by a run. They were models of our own family; no second model family read the code of this round. In the scripts for scans, search, trees, reports and the audit they proved more than 40 faults before the release. Each script got a second look after its repairs. The most serious faults:

- The audit took a person marked as alive off the list for a privacy review.
- The copy for relatives kept one letter of a passport number.
- A search result showed the line of a living person who shares a surname with an ancestor.
- The tree comparison no longer listed a change from “Münster” to “Munster”.

## Limits

- Q1944 is partial: a page on which only a hidden living person bears the surname still stands in the list “Surname alone”, without the name. Q1931 gives a note and no warning.
- The search hides too much in rare cases. If an ancestor and a living relative fit the same short form, such as “W.m Bosch”, the line is hidden. Search with `--term` and the full name.
- A first name alone can still show a living child. The output says so.
- The copy for relatives does not know a number such as “ABCD1234567” or “A1B2345678”. Read the whole copy before you send it.
- The tree check finds relatives who “live in Leeds” in English notes only. A note under an old event stays quiet, even if it speaks of a living person.
- A people table in the report gets no check of birth and death dates if it has a column for sources.

## Performance on fictional data

We counted processor instructions, which do not depend on other programs. Compare the two columns only.

| Test, billions of instructions | Before | After | Change |
|---|---:|---:|---:|
| Check a tree of about 108,000 lines | 17.4 | 15.0 | -14% |
| Compare two versions of that tree | 44.3 | 39.4 | -11% |
| Audit 5,000 claims and a long report | 18.0 | 17.8 | -1% |
| Check a report with 40,000 paragraphs | 15.2 | 15.2 | +1% |
| Search 4,000 pages for two names | 31.8 | 31.2 | -2% |
| Hash 4,000 files | 2.7 | 2.7 | -1% |

The search for all people of a case takes about 6% longer, 2.1 instead of 2.0 seconds for 400 pages and 3,000 people, because it reads more forms of a name.
