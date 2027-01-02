# Twenty-third review of the genealogy skill

[Full ranking](qol-rice.csv) · [Ranking method](qol-ranking-review.md) · [Previous review](qol-round-22.md)

This review is about old spellings and quieter checks. Parish clerks shortened names and wrote them in many ways, and the search missed such pages. The scan log and the checks also said more than a reader needs.

We added 100 ideas. The list now holds 2,252. We selected 95 of the 473 open ones, the top fifth, and built 90. 1,706 changes are complete, 163 ideas are covered and 383 remain open.

Five stay open:

- Q1944 breaks an older privacy rule.
- For Q2147, the Hungarian search page blocks automated visits, so we could not check it.
- We built Q2189 and Q2190 and took them out again. They showed a person without a birth date by name if an own marriage was over 110 years old. To be safe, no recent date may stand near that person, and then the rule helped nobody in files that carry a date of the last change.
- We also took out Q2231. It dropped a privacy note when a death stood some sentences after the birth. Sentences such as “She did not die in 2013” or two women of one name make that unsafe.

## Method

We tried the ideas on fictional files before any change. Raters from two model families scored each new idea without sight of the other scores, and ideas near the cut got a second vote. The [ratings](qol-ratings.csv) hold each answer.

The estimates concern development priorities. They play no part in grading family claims. Filter `round_23_rank` from 1 to 95 to see the selection.

## Changes and checks

| Area | IDs | Check |
|---|---|---|
| [Scan log and contact sheets](../tests/test_scan_log_round23.py) | Q2159, Q2154, Q2155, Q2160, Q2156, Q2157, Q2164, Q2153, Q2158, Q2161, Q2163, Q2169, Q2162 | Say nothing about approval before one plain reading step in nine languages. List the open images of all books for an archive visit. Build a contact sheet without a damaged page and name that page. |
| [Search in transcriptions](../tests/test_search_round23.py) | Q2175, Q2187, Q2184, Q2170, Q2176, Q2181, Q2177, Q2173, Q2183, Q2171, Q2180, Q2185, Q2179, Q2220, Q2182, Q2174, Q2172, Q2178 | Find “Maria Roza Pinto” for Maria Rosa Pinto and “Manoel Per.ª” for Manuel Pereira. Put pages with several people of the register first. Keep a page back if it names a person who may be living. |
| [Family tree check and pictures](../tests/test_gedcom_check_round23.py) | Q2196, Q2197, Q2188, Q2199, Q2200, Q2219, Q2193, Q2222, Q2194, Q2227 | Use “Abt. 1850” in the age checks. Say each thing once. Show the value that a changed file lost. |
| [Evidence audit](../tests/test_evidence_audit_round23.py) | Q2214, Q2229, Q2186, Q2215, Q2211, Q2213, Q2212, Q2209, Q2206, Q2208, Q2216, Q2207, Q2217, Q2204, Q2218, Q2205 | Compare the tables of the report with the registers. Read a date that a Portuguese register writes in words. Question an approved tree change whose claim is now weak. |
| [Reports](../tests/test_reports_round23.py) | Q2224, Q2210, Q2233, Q2234, Q2228, Q2223, Q2221, Q2237, Q2225, Q2230, Q2232 | Give the privacy notes also when a PDF is made. Note a home address and a phone number without the word “phone”. Keep a tall photo on its page. |
| [Method guides](../tests/test_guides_round23.py) | Q2245, Q2242, Q2192, Q2238, Q2250, Q2251, Q2240, Q2167, Q2165, Q2243, Q2248, Q2244, Q2203, Q2246, Q2249, Q2202, Q2247, Q2166, Q2252, Q2201, Q2241, Q2239 | Read only the linked section of a guide. Start with the file when somebody says “fix my tree”. Answer a DNA match. Three new question sets for agents. |

## Tests with agents

We asked the same questions with the skill of the last review and with the new guides, four answers per case and version, and graded the answers against fixed points. The guides were final then; some scripts were not.

| Question set | Cases | Old | New |
|---|---:|---:|---:|
| [Online tree batches, new](../evals/37-online-tree-batches.md) | 3 | 100% | 100% |
| [Language of the user, new](../evals/38-language-of-the-user.md) | 2 | 100% | 100% |
| [Text in records, new](../evals/39-text-in-records.md) | 2 | 100% | 100% |
| [Short answers and updates](../evals/18-short-answers-and-updates.md) | 6 | 98% | 97% |
| [Multiple claims](../evals/19-multiple-claims-and-partial-evidence.md) | 3 | 100% | 100% |
| [Portable claims](../evals/20-portable-claims.md) | 4 | 99% | 100% |
| [Family notes](../evals/21-family-notes.md) | 5 | 100% | 100% |
| [Record scope](../evals/22-record-scope.md) | 6 | 98% | 97% |

Our test tool finds no measured change in these 31 cases. The three new sets guard rules that the last version already kept. In two cases both versions lose points: a record that could name a witness by trade, and the reminder to look at the image after an index hit.

## Review

A critic from another model family read each script and the guides in a copy, ran the old and the new code on the same input, and had to prove a fault by a run. The five script parts got three or more looks. It proved about 130 faults in new and old code before the release. The most serious ones:

- The new privacy rules for the copy for relatives lost 665 of 1,536 notes on test stories. The final rule lost none on the same stories. In 12,000 more, notes are gone only under a heading that gives the whole life and the same birth year.
- The scan log lost the line about approval for steps such as “Search for Ava… Publish her birth record”. Now each part of a step must be plain reading by itself. 47,160 mixed steps in nine languages kept their line or question.
- The search showed living people through a shortened or swapped name. Now each new way to find a name also hides one. On 15,366 generated pages, no living name came through. The old version printed “Janusz Nowak”, who is living, in a search for the dead Jan Nowak. The new one does not.
- The audit printed a living person's birth date when a claim carried the wrong person ID.
- The audit needed 1.5 times as long for 10,000 events. It now needs the same time as before.

## Limits

- The agent tests show no gain. They guard rules; they do not measure the saved time of a reader.
- A search counts pages where the name can belong to a living person, and does not list them. If such a page also names your dead relative beside a close living name, read the images around it yourself.
- The comparison of two trees writes “a text” in place of a value if one word of it, even “de” or “P.”, stands in the name of a hidden person.
- The copy for relatives still notes some dead people, because it stays careful when the text is unclear. It misses a few deaths of somebody else that follow a birth, for example “Carlos nasceu em 1935, filho de Joaquim. Ele morreu em 2010.” The last version missed them too.
- A harmless step with a comma, such as “Read the next book, marriages 1840-1845”, still shows the line about approval.
- We did not check the terms of Ancestry on agents and uploads. The guide tells the agent to read them with you first.

## Performance on fictional data

We counted processor instructions, which do not depend on other programs. Compare the two columns only.

| Test, billions of instructions | Before | After | Change |
|---|---:|---:|---:|
| Check a tree of about 108,000 lines | 14.8 | 14.9 | +1% |
| Compare two versions of that tree | 39.6 | 40.0 | +1% |
| Audit 5,000 claims and a long report | 20.7 | 21.0 | +1% |
| Check a report with 40,000 paragraphs | 16.1 | 18.9 | +17% |
| Search 4,000 pages for two names | 31.5 | 30.9 | -2% |
| Hash 4,000 files | 2.7 | 2.7 | 0% |

The report check now also looks for home addresses, phone numbers and conflicting years. Its test page holds a number in each of 40,000 paragraphs, which is the worst case. Large normal reports need up to 3% less than before. A search for all people of a big register needs up to 7% more when its pages are full of shortened surnames, because the script now reads those.

