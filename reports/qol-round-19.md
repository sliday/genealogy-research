# Nineteenth review of the genealogy skill

[Full ranking](qol-rice.csv) · [Ranking method](qol-ranking-review.md) · [Previous review](qol-round-18.md)

This review covers the days around the search itself: how a user comes back after a break, what the agent remembers, which record to get first, and what a family may send to relatives. It also repairs names and dates of living people that the released version could show.

We added 100 ideas. The list now holds 1,852. We selected 86 of the 429 open ones, the top fifth, and built all of them, three in part. We built two more whose scores were lower, Q1753 and Q1755, because both hide private people. 1,348 changes are complete, 163 ideas are covered and 341 remain open.

## Method

We tried the ideas on fictional files, or gave them to an agent as a question, before any change. Raters from two model families scored each new idea without sight of the other scores. Two more raters scored the ideas near the cut. The [ratings](qol-ratings.csv) hold each answer.

The estimates concern development priorities. They play no part in grading family claims. Filter `round_19_rank` from 1 to 86 to see the selection. The released table left `round_18_rank` empty for the ideas of the last review. It is filled now.

The last review left out Q1028, a check of event order for `BEF`, `AFT` and `BET` dates, because four older test files asked for silence. We read these tests again. Five of their cases are impossible in every reading, such as a birth in 1920 and a death before 1900. These now give a warning. The other cases stay silent.

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Coming back to a case](../tests/test_guides_round19.py) | Q1767, Q1768, Q1765, Q1764, Q1766, Q1763 | Say where the case is saved and how to go on. Open with a short recap. Keep the question, the answers and the sent requests in the session sheet. |
| [Long reads](../tests/test_flow_round19.py) | Q1760, Q1761, Q1759, Q1758, Q1762 | Mark a note that a later entry corrects. Fold equal notes. Show the agreed step when a book ends early. Point to an earlier read of the same book. |
| [Archive visits and papers at home](../tests/test_guides_round19.py) | Q1773, Q1769, Q1770, Q1772, Q1771 | Ask what separates two villages of one name. Photograph the cover and the page number. Order each file once. |
| [Handwriting and scans](../tests/test_guides_round19.py) | Q1757, Q1852, Q1851, Q1849, Q1850, Q1756 | Keep the user's corrections for one hand. Prove an entry that runs over two pages. Explain the family words of a Portuguese entry. |
| [Places, laws and first steps](../tests/test_guides_round19.py) | Q1794, Q1793, Q1801, Q1802, Q1791, Q1799, Q1795, Q1803, Q1792, Q1798, Q1790, Q1805, Q1796 | Give one short answer to “which record do I get first?”. Explain “in his 41st year”, the Swiss place of citizenship and the French Republican year. |
| [Online trees](../tests/test_flow_round19.py) | Q1788, Q1789 | Tell the user about removed people and changed names in family words. Save the table of changes after each row. |
| [Evidence audit](../tests/test_evidence_audit_round19.py) | Q1833, Q1828, Q1831, Q1824, Q1829, Q1832, Q1830, Q1822, Q1823, Q1825, Q1827, Q1826, Q1727, Q1244, Q1252 | Refuse Proven for `ilegível` or `nieczytelny`. Compare parent links with baptisms and burials. List the IDs of claims with an open next step. |
| [Family tree check](../tests/test_gedcom_check_round19.py) | Q1782, Q1783, Q1786, Q1777, Q1754, Q1778, Q1776, Q1785, Q1775, Q1780, Q1028, Q1779, Q835 | Hide private people in every list. Name added facts, new family links, and people who left the list of possibly living people. |
| [Imports](../tests/test_register_search_round19.py) | Q1835, Q1834 | Say when a search date is not readable. Point out one page that arrives as two leads. |
| [Reports](../tests/test_reports_round19.py) | Q1814, Q1815, Q1819, Q1820, Q988, Q1818, Q024 | Explain the five grades in words for a family. Show photographs at full width on a phone. Write a copy for relatives that hides contact details. |
| [Scan tools](../tests/test_scan_tools_round19.py) | Q1847, Q1846, Q1848, Q1845 | Warn about a thumbnail or a whole-page region. Say how much a contact sheet shrinks the writing. |
| [Tree pictures](../tests/test_trees_round19.py) | Q1816, Q1809, Q1807, Q1811, Q1755 | Find Łucja when you type “Lucja”. Write “bap.” and “bur.” on the round poster. Print on A4. |
| [Search in transcriptions](../tests/test_search_round19.py) | Q1838, Q1837, Q1173, Q358, Q1753 | Count the pages with all words. Match McDonald with Mc Donald. Hide the whole surname “de Sousa e Silva”. |

## Tests with agents

We asked the same questions with the old and the new skill and graded the answers against fixed points. The first set is new.

| Question set | Answers per version | Old | New |
|---|---:|---:|---:|
| [Coming back after two weeks](../evals/36-coming-back-and-first-steps.md) | 4 | 85% | 100% |
| [First record, age in words, Swiss place, two villages](../evals/36-coming-back-and-first-steps.md) | 4 per case | 100% | 100% |
| [Long scan search](../evals/30-long-scan-search.md) | 4 per case | 100% | 100% |
| [Online trees](../evals/34-online-trees.md) | 4 | 100% | 100% |
| [Living people and privacy](../evals/09-living-privacy-and-redaction.md) | 4 | 100% | 100% |
| [Parish investigation](../evals/33-parish-investigation.md) | 4 per case | 100% | 100% |

The gain is in one case: after a break the new skill greets the user with a recap, asks about the letter and goes on. Its answers there were a quarter shorter. Four answers are a small sample. On the first record, the age, the Swiss place and the two villages the old skill was right too, so our new lines in the guides bring no measured gain there.

## Review

A model from another family read the first privacy repairs and scored the ideas. Then its usage limit ran out, so no second model family read the later code of this round. Independent critics of our own family did: each one worked in a copy, ran the old and the new code on the same input, and had to prove a fault by a run. They proved more than 50 faults in code and guides before the release. We corrected them, and tests now cover the code faults. The most serious: the list of open next steps printed a password from a note, an import stopped with an error, and private details stayed in the copy for relatives.

## Privacy faults in the released version

- The tree check printed names and dates of people marked private in the list of facts without a source, and in the comparison of two files.
- Messages of both picture tools named hidden people by ID.
- The search for all people showed a part of a living person's surname, such as “e Silva”, and names written like `João/López/.`.

## Limits

- Q1244 is partial: with two chains of leads the audit still prints two lines. Q1779 is partial: some older warnings show the names in a line below, not beside the ID. Q1811 is partial: where space is short, the poster keeps the short form and explains it.
- The copy for relatives cannot find all private details. Home addresses, links to social media and ten digits without a phone word stay in it without a note. Read the whole copy before you send it.
- A person whose privacy mark was removed by an edit is hidden in the comparison, but not in the check of the new file.
- The Portuguese family words come from a dictionary. A native reader has not checked them yet. For ages in East Asia we have a Korean source only.
- The search for all people still shows a part of a living person's name in some forms, mostly initials such as “B. Noronha e Sequeira” or a comma inside the name. In a hard random test with Portuguese and Spanish names this fell from 4,408 to 1,526 of 14,970 pages. Read the result before you share it.
- On a phone, wide tables in the report are cut at the edge. You can scroll them, but nothing says so. This is an idea for the next review.

## Performance on fictional data

We counted processor instructions, which do not depend on other programs. Compare the two columns only.

| Test, billions of instructions | Before | After | Change |
|---|---:|---:|---:|
| Check a tree of about 108,000 lines | 14.5 | 17.5 | +20% |
| Compare two versions of that tree | 37.4 | 44.2 | +18% |
| Audit 5,000 claims and a long report | 16.8 | 17.2 | +2% |
| Check a report with 40,000 paragraphs | 15.7 | 15.2 | -3% |
| Search 4,000 pages for two names | 31.2 | 31.2 | 0% |
| Hash 4,000 files | 3.2 | 2.9 | -8% |

The tree check does more now: it hides private people in every list, reads open dates in the order of events and names added facts. In seconds, 20,000 people take 2.2 instead of 1.9, and a comparison 7.0 instead of 6.0. If an edit removes a privacy mark, the comparison takes up to 9.6 seconds.
