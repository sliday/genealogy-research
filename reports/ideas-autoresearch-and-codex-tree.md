# Ideas from autoresearch-genealogy and the Codex family tree

Date: 2026-12-22. Status: study only. No skill file changed.

## Sources

- [mattprusak/autoresearch-genealogy](https://github.com/mattprusak/autoresearch-genealogy), MIT, last commit 2026-06-29. I read the README, 7 of 13 prompts, 3 scripts, DNA rules, image workflow and one of 24 archive guides in full. I did not read the other archive guides.
- [Tyler Beauchamp's post](https://x.com/TylerJBeauchamp/status/2135126507156906114). I viewed 18 frames from the 50 s video. No code or prompt is public. Counts at time of study: 3.6M views, 15,872 likes, 25,638 bookmarks.

## Main finding

Our proof rules are stronger than both. Our output is weaker. We give a static report on one small branch. The video gives a family one place to walk through people, papers, dates and maps. The repo gives a loop that keeps work moving across a whole tree.

Add three things: an explorer, a tree-wide work loop, and marked regions on document images.

## What the video shows

| Screen | Content | Our state |
|---|---|---|
| Tree | Fan chart, 19 generations, colour per grandparent line, zoom, hover name | Static cards: parents, spouse, child |
| Person panel | Kin term ("10th great-grandfather"), "3 family paths to Tyler", story, images, life events, source list per event | Report rows, no person page |
| Artifacts | 1,228 images, gallery and index | One photo block, one table |
| Document view | Scan beside summary, marked regions, "Compare" with other papers, parsed text by language, source link, linked people | IIIF crop advice only; no saved region |
| Timeline | "Stories" and "All events" | One table |
| Places | Map with event counts, year filter, people per place, "Some locations approximate" | One table |
| Summary | Family book: chapters, footnotes, row crops in the text, download | Report prose |

I saw no evidence grade in any of the 18 frames. The text does state doubt ("A link between the two lives is still missing"). Grades on every link would be our clear advantage.

## Add first

### 1. Family explorer

**Gap:** no fan chart, person page, gallery or map in our assets.

**Add:** `assets/explorer.template.html` and `scripts/build_explorer.py`. Input: case registers, or GEDCOM for tree and events only. Output: a private folder that opens offline, with no server and no network calls.

- First version: fan chart, person panel, search, document view, timeline.
- Second version: places. Use an offline outline map. Show approximate places as approximate.
- Draw grade on each parent link. Fade everything past the first Unresolved link. Show the weakest link on the path to the root person.
- Hide living and possibly living people by default.
- Draw known people only. Generation 19 has 262,144 ancestor positions.
- Keep images as files with small previews. Do not put 1,000 scans inside one HTML file.
- Keep the report as it is. `build_pdf.py` rejects `<script>`, so the explorer needs its own check.

**Data needed:** `event-register.csv` (person, type, date as written, sorted date, place ID, artifact IDs, status) and `place-register.csv` (name as written, period jurisdiction, modern name, coordinates, precision, source). Today we have neither. `person-register.csv` holds places as free text.

**Done when:** a synthetic case with 200 people, one missing parent, one repeated ancestor and one living person builds, passes desktop and phone browser tests, and leaks no living name in the output folder.

### 2. Tree-wide work loop

**Gap:** our plan covers one question. "Do the same for my family" has no path in the skill.

**Take from the repo:** goal, measure, check, limits and stop count for each run. Its best rule: if the tree grew and source quality did not, the run failed.

**Add:** a short `references/tree-expansion-loop.md` and one line in `SKILL.md`.

1. Audit the existing tree before any growth.
2. List end-of-line people. Rank by open records, known place and date, and few generations so far.
3. Work one parent link at a time. Grade it. Save misses with coverage.
4. After each round, report links by grade, rejected links, blocked sources and the next link.
5. Stop a line at the first Unresolved parent link. Stop the run at the agreed limit, or after two rounds with no new evidence.

**Change from the repo:** its rule can mark a question RESOLVED on one primary source, and it settles conflicts by source rank. Keep our proof standard for both. Never use person count as the goal.

**Done when:** a new eval gives the agent a tempting user-made tree with six more generations, and the agent keeps them as leads.

### 3. Marked regions on document images

**Status 2026-12-22:** built, with event and place registers. Item 8 is built too, with guides for Africa and South America.

**Gap:** we tell the agent to crop. We do not save which part of the image supports which claim.

**Add:** `artifact-region.csv` with artifact ID, claim ID, percent box, label, reading, translation and reader. Add `scripts/evidence_crop.py` to cut the region with the full entry and a margin.

**Take from the repo:** view each crop before use; keep the parent and witness lines; name the file by place, name, event, year and image ID.

**Use:** crops in the report now, marked regions in the explorer later. A relative can see the handwriting behind a claim.

**Done when:** a box outside the image fails, and each crop links back to the full scan and locator.

## Add next (small)

| # | Add | Why | Where |
|---|---|---|---|
| 4 | Expected-record table per person: event, years, office, FOUND / OPEN / LOST / NOT DUE | Our plan lists expected records for one question. A table finds gaps across the tree. `LOST` needs a cited loss. | `vault-templates.md` |
| 5 | People named but not identified: name, role, record, date, next check | Our FAN advice has no place to store recurring witnesses. Keep paid or official witnesses apart from kin. | `vault-templates.md` |
| 6 | Repeated ancestors: one person, many paths | No guidance today. Never copy the person. Show each path with its own weakest link. | `evidence-and-identity-protocol.md`, explorer |
| 7 | Old new-year dates | We cover years from Creation, not years that began at Easter or 25 March. The video has a real case: January 1520 is 1521 by our count. Keep the date as written; use a dual year. | `dating-estimation-and-kin-terms.md` |
| 8 | African American research guide | Our US lists have no Freedmen's Bureau, Freedman's Bank, slave schedules, Enslaved.org or Last Seen. The 1870 census needs its own method. | new reference |
| 9 | Family book rules: one chapter per household, a note for each fact, a row crop beside the text | The video shows that story and proof can sit together. Context must stay apart from facts about the person. | `final-report.template.md` |
| 10 | Four start paths: stories only, box of papers, existing tree, DNA results | New users get a first step without a menu. | README |
| 11 | DNA percentages: under 1% is noise; never read a percentage as an exact ancestor fraction | We bar them as proof. We do not explain how to read them. Check figures against provider papers first. | evidence protocol §7 |

## Do not copy

- **Their three confidence tiers.** Ours carry more meaning.
- **Fixed source rank as a tie-breaker.** An official death record can be wrong on a birth date. Judge the informant for each fact.
- **Requirement for two sources per person as a measure.** Two copies of one record would pass.
- **Thirteen long prompts with blanks to fill.** Our skill reads scope from the request.
- **Tree split across Markdown files, plus their locator script.** Our IDs and CSV files solve this.
- **Their links without a check.** `african-american.md` gives one URL for both Freedmen's Bureau and Freedman's Bank. FamilySearch returned 403 to my check, so I could not tell which is right. Enslaved.org and informationwanted.org both answered 200.
- **"Send this video to Codex."** It gives a look, with no proof rules.

## Order

1. Item 3, with the event and place registers. The explorer needs this data.
2. Item 2, plus items 4 and 5. They share one table design.
3. Item 1, first version.
4. Items 6 to 11 in any order. Item 1 second version.

Credit the repo (MIT) in the README if we reuse its text. Credit the post as design reference. Do not copy its artwork.

## Unknown

- How long the Codex tree took, what it cost, and who checked it. The post does not say.
- How correct the 19 generations are.
- How many of our users want an explorer. Bookmarks show interest in the idea, not in our skill.
