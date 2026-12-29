# Search Result Validation, Historical Place Decoding, and Research Continuity

Reviewed: 2026-11-26. Use this guide when validating zero-result or unexpected searches, reconciling catalog vs. book contradictions, decoding garbled/vanished place names, or resuming long-running and multi-agent genealogy projects.

## Check for record gaps

Before a collection search, check the exact place, responsible office or parish, denomination, record type and years. Reuse an existing check if the scope and sources still match. Skip this check for a transcription of a supplied page.

1. Check the archive inventory, series notes and local loss notices in the record language. Check the years within each section of a mixed volume.
2. Compare the inventory with digitization lists, index coverage and the first and last relevant entries if accessible. Check for missing leaves inside the range.
3. Split the date range wherever coverage changes. Apply a loss to the specific copy and record type the source identifies.
4. Choose the next route for each interval.

| What you can establish | Next check |
|---|---|
| An archive documents a loss | Cite the exact notice. Skip that copy for those years. Check consistory or court returns, civil copies, extracts and substitute series. |
| A local history mentions a fire or one catalog omits a year | Keep survival unknown. Check an inventory, transfer list or archivist's reply before you rule out a book. |
| The book survives but the index omits the years | Browse the relevant pages or yearly indexes. |
| The book lacks online scans or you cannot open the viewer | Distinguish offline holdings from blocked access. Check another authorized copy or prepare a request. |
| Some pages are missing, illegible or out of sequence | Mark the exact gap. Check duplicates and adjacent sections. Limit conclusions to what you read. |

For a quick lookup, state the relevant limit in the answer. For a case, keep one cited line per interval in the current tracker. Update the line when new evidence changes the scope.

```text
Place / parish or office / denomination | record type and copy | dates | survival | online / index | pages read | source and locator / date checked | next route
```

If you use `search-log.csv` as the tracker, put the scope and coverage in `filters`. Use `source_or_domain` for the inventory citation and `timestamp` for the check date. Record the limit in `blocker` and the alternative in `next_step`. Keep the CSV headers intact.

In a fictional case, a town archivist reports the loss of the 1862 birth register. The archive holds the court return for January through June. Search the return for a March birth. Leave July through December open. Count a copy and its original as one chain for the copied facts.

## 1. Search Result Validation (Preventing False Negatives & False Hits)

Check which people the original series covers before you evaluate its index. An absence from a casualty list cannot exclude military service. Look for a service roll for that unit and period.

Give a route through the catalog if the volume lacks a name index. For example, “Mill parish → 1872 volume → baptisms → May.” Cite the route you verified. For an unverified lead, label it a suggestion. Give the catalog name and search terms without guessing an item URL.

Include the query when you import FamilySearch or GWAR results. Treat an empty export without a query as partial. Check any `not-found` search with artifact IDs. Keep leading and trailing spaces, commas and semicolons out of register IDs.

Name the index and searchable role. State whether anyone inspected the original pages. For example, “Your Vale index query returned no groom named Lin in 1880, and the marriage pages remain unchecked.”

After a correction, keep the old query for history. Withdraw any inference that relied on its invalid filter. For example, a groom-only query cannot exclude Lin as a witness. Check whether the index covers witnesses before using it again. Otherwise inspect the witness column on the relevant pages.

Give the result and its boundary in one sentence. For example, “I found no Lee in Mill births, 1872, frames 006–008, but damage obscures 009 and I have yet to check 010.” Attribute secondhand observations to the reader. Keep the case open for the missing scope.

Never accept a zero-hit or noisy search output at face value. Check these nine failure modes before logging a result:

1. **Query applicability:** Before making a negative inference from a previous search, verify its exact filters, roles, date range, geography, result cap, and pages actually viewed. A marriage query filtered by groom surname is *not* a list of all parish marriages. Whenever you correct a name, role, date, or place, re-check which prior searches relied on the wrong value and run targeted re-queries linked to the original search ID.
2. **Indexed field semantics:** A form label does not prove what the historical source actually recorded. Examples:
   - In GWAR (WWI Russian records), fields named `birth_place*` in the JSON correspond to the public form's *"Place of residence / place of draft"*—verify actual birthplace on the card image.
   - In child/orphan books, a column indexed as "birth year" may be calculated from a rounded age at admission.
   - In AI-indexed event/participant filters (e.g., Yandex Archive Search), a patronymic may be inferred into a separate parent entity, or a bride's surname normalized inaccurately—always inspect the scan.
3. **Unloaded JS / SPA result shells:** An HTML response showing table headers with zero rows, or a browser counter briefly showing `0` before rows render (observed on Geneteka, FamilySearch, Karlag Museum, and modern archive portals), proves **nothing** about record absence. Wait for actual loading completion, result counts, or an explicit "no results" state; if unverified, log `partial` or `blocked`—never `not-found`.
4. **URL parameters not actually applied:** Opening a crafted URL with query parameters does not guarantee the web form applied them (e.g., date filters in URLs on some portals are ignored unless set via the UI form, or `%20` vs `+` space encoding changes results). Verify visible active filters against the returned rows.
5. **Positive control query & character encoding checks:**
   - When a new URL pattern, filter, or fetch method returns 0 hits, test it on a **known-present record** in the same index. A failed control invalidates the search method (log `blocked`/`partial`); a passing control validates the query mechanism (not full collection coverage).
   - If saved HTML contains mojibake or replacement characters (U+FFFD, shown as `�`), inspect the raw bytes, BOM, HTTP `Content-Type`, and HTML `<meta charset>` before searching it. Many legacy Eastern European genealogy forums and memorial books use `windows-1251` or `iso-8859-2`—decoding them as UTF-8 silently turns Cyrillic/diacritic searches into false zero hits!
6. **Mismatched or degraded responses:** If a database suddenly returns rows unrelated to your surname/location filter, or returns the total collection count instead of a filtered count (e.g., missing session state or soft rate-limiting), do **not** record it as a hit or as negative evidence. Stop rapid requests, log `partial`/`blocked`, and switch to normal UI use or another source.
7. **Pagination & multi-page traps:** A forum thread or catalog URL may open on the **last page** instead of page 1, or reorder items across paginated fetches. Verify first/last page numbers, item IDs, and unique counts before claiming full coverage of a thread or result set.
8. **Match unit (record vs. page vs. document):** Confirm whether full-text search matches within one act or anywhere on a page/inventory. A surname and a village appearing on the same inventory page often belong to two unrelated files.
9. **Blurred / paywalled placeholder stubs:** Some commercial portals render blurred dummy values (fake town or social status) in the DOM before a paid plan is activated. Never extract blurred/locked DOM text as historical data—treat locked fields as **unknown**.

## 2. Reconciling Archive Catalogs, Call Numbers, and Transferred Files

Track **declared catalog coverage**, **online scan availability**, and **actually read pages/sections** separately. An available scan is not a read scan; a missing year in one catalog does not prove destruction.

- **Church dedication vs. village name:** An inventory entry like *"Metric book of St. Dmitriy Church"* may name the patron saint's church in a completely different village rather than a village named Dmitriyevka. Always verify the full file title, parish list, and interior title pages.
- **One series in several inventories:** Books for the same place, year and event can sit under two or more inventories of one fonds. Check the fonds' inventory list before you claim coverage. Name the inventories you read. Limit a catalog miss to those.
- **Two records one year apart:** Check the year of both entries on the images first. A clerk's heading, a catalog date or an index can be wrong by a year. For an entry without a year, use a dated page or a monthly total in the same section. If the year holds, look for a family explanation.
- **A title that promises people:** An inventory can file land valuation under “census”. Read the column headings on an opening. Count land rows as land evidence and leave the household search open.
- **Conflicting description levels:** Portal metadata, inventory line, microfilm target frame, and interior title page often disagree on dates, parish, or act type (e.g., a file labeled "Births" containing marriages, or a multi-parish bundle whose target village appears at the end of a truncated title). Inspect the interior title page and actual entries, record both descriptions, and note which one governs.
- **Suspected call-number typo:** Keep the cited reference, the contradiction, and any candidate replacement separate. A citation to *"folio 61"* in an 8-folio file requires checking foliation and integrity; a neighboring call number with matching place/year stays a **candidate** until confirmed by file contents or an official concordance table.
- **Transferred / re-filed units:** An inventory note such as *"attached to another file / transferred to another fonds"* (*выбыло в другой фонд*) defines a chain of custody. Log the old call number, inventory number, intermediate file, and destination fonds separately; do not guess the new file number by matching titles alone.
- **Case title with surname only:** When an archival file title gives only a surname (e.g., a petition), cross-check any separate name list by petition date and incoming registry number rather than assuming the first namesake in the list is the petitioner.
- **Reference articles & bibliographic indexes:**
  - Separate the **index's** publication year and page from the **indexed article's** year and page; verify OCR'd reference numbers against the scan before ordering library copies.
  - Check **other language editions** of encyclopedia/Wikipedia articles—local-language editions often cite primary archives and footnotes absent from English versions (cite revision ID/permalink + access date). Follow footnotes to primary sources rather than citing the summary alone.

## 3. Decoding Distorted or Vanished Place Names

When a place name in a record cannot be found on modern maps or in standard gazetteers, **never guess a similar-sounding village by phonetic similarity alone**. Use this 7-step converging-spellings method:

1. **Preserve verbatim (`place_as_written`) and inspect the scan:** Distinguish a contemporary clerk's phonetic spelling ("so in original") from a modern indexer/OCR misreading of handwriting.
2. **Collect peer records from the same administrative unit:** Pull a small targeted set of records from the **same province, district/uyezd, and volost/parish** (or the same military draft office)—e.g., fellow villagers, comrades, or namesakes—and list how their place names are spelled.
3. **Compare against historical inventories for that exact unit:** Parish/deanery inventories (*приходы и приписные деревни*), provincial Lists of Populated Places (*Списки населённых мест*), historical cadastral/military maps (e.g., Mapire, Schubert/Strelbitsky, Ordnance Survey), or Słownik Geograficzny. A valid candidate must have existed in that jurisdiction at the event date.
4. **Explain the scribal transformation specifically:** Identify concrete mechanisms—phonetic voicing/devoicing (`д`/`т`, `б`/`п`), vowel shifts, cursive glyph confusion (`т`/`п`/`н`, `и`/`н`, `ш`/`щ`), saint-name translation across languages, suffix substitution (`-ovka`/`-evka`/`-itsy`/`-eny`/`-eshty`), dropped prefixes (`Novo-`, `Staro-`, `Sloboda-`), or regime renamings (e.g., 1944 Soviet deportations, post-war border shifts). Never invent arbitrary multi-step letter swaps to force a match.
5. **Look for independent converging spellings:** Several independently recorded forms from the same volost that vary differently yet converge on one gazetteer entry (e.g., *"Novoberezhka"*, *"Novoberezka"*, *"Novo-Berezovka"* → *Novoberezovka*) form a strong hypothesis. One ambiguous form matching several villages stays a candidate list.
6. **Check independence:** Multiple index cards copied from one military or census list repeat one scribe's spelling—they are not independent confirmations even if they name different soldiers.
7. **Verify in local records:** A decoded place stays **Possible** until the person or family is actually located in that settlement's parish books, revision lists, or civil records. A negative check on Candidate A does not eliminate Candidate B.

Also remember **geo-gazetteer caution**: Crowd-edited databases like GeoNames are discovery leads, not proof of historical existence or parish affiliation; a village's modern "official founding year" may reflect a renaming or status change; and always distinguish *"born in"* from *"lived in"* or *"ascribed to"* (*приписан к*).

## 4. Long-Running Projects, Session Continuity, and Coordination

Genealogy projects span days or weeks and may involve subagents or parallel search tracks.

### Save each image result

For a scan run, save one short observation **before you advance to the next image**. Include images with no match. Use an existing per-image log or the helper below. Keep one writer per log. Respect a request for read-only work. If you cannot save, state the limit and give the last locator in chat.

For a damaged log, preserve the original. Check the reported line for duplicate fields or invalid Unicode. Verify the observation against the image before you resume.

Set `CASE` to a private directory outside the skill. Run the commands from the skill folder.

```sh
python3 scripts/scan_log.py --case-dir "$CASE" --unit "Archive B, vol. 4, births 1872" \
  --image 031 --status partial --note "Folio 16v, act 42. Surname illegible at fold." --next 032
python3 scripts/scan_log.py --case-dir "$CASE" --unit "Archive B, vol. 4, births 1872" --resume
```

To find an earlier unit, list exact labels with counts of read and pending images. To check a numeric plan without notes, use its exact label and range.

```sh
python3 scripts/scan_log.py --case-dir "$CASE" --list-units
python3 scripts/scan_log.py --case-dir "$CASE" --unit "Archive B, vol. 4, births 1872" \
  --resume --range 030 034 --summary
```

In this example, the plan contains five images. With 031 partial and no other entries, expect zero read, one pending and four unlogged. Start at `first_unlogged` (030) for new work or `first_incomplete` (031) for review. A null value means none in that range. Count the last status per exact image ID. Keep labels private too.

Use the same unit label for the same source, volume and search question. Preserve the exact image ID, including any leading zeros. Put the folio, act, observation and any saved file reference in the note. Use a short description of the blocker for inaccessible images.

- Use `read` for full inspection of the relevant entry or page. State the finding or “no match on this page” in the note.
- Use `partial`, `unreadable`, `blocked`, `triaged` or `skipped` for incomplete work. One smudged entry or an unread margin makes the page `partial`. A page that shows only a loading sign is `blocked`. Log thumbnail or OCR checks as `triaged`. None establishes absence.
- Set `--next` to the next frame or action, including a return to a skipped image. Stop the run if a save fails.

The helper appends one timestamped line to `scan-log.jsonl` without CSV setup. Use `--resume` after a break. Read `last.next`. Check `pending` for earlier gaps. A later `read` clears the image from `pending` and keeps the earlier note.

For a consecutive numeric plan, add `--range 030 034` to the resume command. Match the exact zero padding. If you logged only 031 as partial, expect `"unlogged": [["030","030"],["032","034"]]`. Each pair includes both endpoints. The fields `last` and `pending` still cover the whole unit. Compare nonnumeric or irregular IDs with the original list by hand.

At handoff, compare the planned places, periods and series with the actual review. Name each omission and the reason. A complete log proves neither page legibility nor full coverage of the historical series.

Review the notes since the last handoff for findings that still need citations in the tracker. If the last line ends mid-entry, preserve the original log. Recover complete lines in a separate private folder. Check the last image again before you resume.

### Set a stop point and find a year

A long page search needs a limit that survives a break. Set it with the first image:

```sh
python3 scripts/scan_log.py --case-dir "$CASE" --unit "Parish C, baptisms, no index" \
  --image 40 --status read --note "No match on this page." --next 41 --year 1758 \
  --stop-after 60 --then "Send the archive request for the 1820 marriage book."
```

From the 60th image on, each save and `--resume` name that step (`stop_point`). The limit counts every image logged in this unit, also blocked ones. `stop_point_images` tells how many you read. Give the user your recommendation there: the step you saved, the pages read and the odds that remain. Raise the limit only if a finding gives a reason, and write the new total: `--stop-after 100` for 40 more.

Without `--range`, `--resume` lists images that you jumped over in `skipped`. If the log has a second copy, such as `scan-log 2.jsonl`, the helper names it. Compare the two before you go on. Add `--year` when you read a date on an image. The helper questions a year 30 or more years after the dated image before it. If you misread it, log the image again with `--year unknown`. Then ask where another year starts:

```sh
python3 scripts/scan_log.py --case-dir "$CASE" --unit "Parish C, baptisms, no index" --resume --find-year 1767
```

The answer is an estimate from the nearest dated images. Open that image, read its date and log it. If the year is already dated, `starts_in` names the images where it can begin. Pages per year change with the clerk and the parish, so do not carry one rate through a book. If the years run backwards, `out_of_order` names the two images: read both dates again.

One reading by eye can miss an entry. Before you call a range empty, read a few pages again, the smudged ones first. Say “no match in images 40 to 99, read once”, and keep the smudged pages apart.

### Resuming cleanly after a break

Check the edition before you reuse a frame number. Match a folio, entry number and nearby text against the last observation. In a new scan, record both frame numbers for a confirmed match. Leave unmatched pages unchecked. Resume from the last confirmed entry and inspect any inserts.

Start the update with the decision that changed. Use the actual earlier grade. If none exists, state the current grade without inventing a change.

> Parentage changed from Possible to Unresolved. The second baptism names a different father (Mill register, acts 8 and 12). Keep the two households separate.

For an unchanged decision, name the detail that changed and the remaining gap. Count two views of one entry once.

> The rescan resolves the first letter as “M” (Mill act 8, frames 21 and 48). Parentage remains Possible because both views omit the mother's surname.

For a correction, keep both readings in the tracker. Recalculate dependent dates. Withdraw the old search window without erasing its results. Reopen only searches that used the old value. Follow the citation into the report, captions and tree. Flag stale claims and labels before you share another copy. Propose tree edits for approval.

> I corrected the completed age from 30 to 35 (1880 list, row 6). The birth estimate moves from 1849–1850 to 1844–1845. Our earlier search missed both years.

- **Read current files, not stale summaries:** Always reconcile the live tracker (`PROCESS.md` / `research-state.md`), Vault/CSV registers, recent corrections, and the user's latest decisions before repeating any search or question.
- **Record real timestamps and actual coverage:** Use system time (with timezone/UTC offset) for log updates; never fabricate timestamps or overwrite an earlier date without preserving history. Clearly distinguish four coverage tiers for every archival unit:
  1. *cataloged / located*
  2. *downloaded / accessible*
  3. *skimmed / triaged* (contact strips, thumbnails, or OCR)
  4. *read in full* (specific folios, recto/verso, sections, and unreadable gaps)
- **Summaries.** At a handoff or change of direction, link the image log from the tracker. Summarize findings, coverage gaps and the next step once.
- **Safe register updates:** When editing shared CSV registers or GEDCOM files, write atomically or keep backups, preserve unknown columns, and check IDs/counts before replacing the file.

### Multi-agent / parallel research hygiene
- **Single-writer discipline for shared files:** Assign clear ownership of branches/files, or designate one writer for shared registers and GEDCOM files. Allocate disjoint ID ranges or prefixes if parallel workers create records, and never overwrite another branch's newer decisions from a stale snapshot.
- **Shared access limits.** Pause all workers on that domain after HTTP `429`, a block or a login screen. Record the blocker and resume point. For a verification page, have one worker [ask the user for help](iiif-views.md#ask-for-browser-verification) right away. Respect rate limits. Continue with local files or other sources.
- **No duplicate external requests:** Assign external archive/institution inquiries to one owner and verify sent records immediately before any submission.
- **Verify applied outputs:** A prepared patch, generated local HTML, or queued task is not a verified update—inspect the resulting file or target state before declaring a step complete.
- **Proportional tooling:** Before building custom indexes or bulk parsers, confirm what specific research question they answer; reuse proven tools (`scripts/gedcom_check.py`, `scripts/evidence_audit.py`, `scripts/htr_search.py`, `scripts/scan_montage.py`) instead of reinventing infrastructure.

### Share one scan limit across readers

Use this when several readers have permission to inspect the same collection. For a small lookup, one reader can do both passes.

1. **Define the decision.** Which relationship could change? Which field would separate the candidates? Rank a record naming the parents ahead of a distant namesake. Check the existing log and local images before opening a new site.
2. **Check what arrived.** Compare archive member names and image IDs with the requested range. If a gallery selection of 010–019 gives you only 027 and 028, record those two as received. Leave 010–019 unsearched unless earlier work covers them. Check for duplicate images, missing headings and continuations before splitting a spread.
3. **Reserve work before dispatch.** Use one coordinator and a single total for the question. Suppose the unit limit is 12 distinct images and the log already counts four, including one blocked image. At most eight new images remain. For local images 005–012, assign 005–008 to one reader and 009–012 to another. Reserve a separate allowance for second readings, say two disputed rows. A reread takes time even though it adds no new image. The [scan log](#set-a-stop-point-and-find-a-year) counts logged images in one unit. It cannot reserve assignments, cap reader time or enforce a total across units.
4. **Give each reader a narrow task.** For example, “Find the bride's parents. Save each result before advancing. Return image ID, page and row, column heading, exact words with doubt marks, missing context and next image. Report misses too. Stop at a decisive hit, a block or your last assigned image.” Use separate working notes or send observations to the single log writer. Keep private images within the approved workspace. On a block, apply the shared access rule above immediately.
5. **Resolve only material disagreements.** Give a second reader the original row, headings and adjacent handwriting without suggesting the first reading. Compare letters by the same hand. Keep competing readings with their locators if the strokes do not decide. Two readers of one image still give one source.
6. **Reconcile before another batch.** The coordinator checks the original for each proposed link, saves the observations in the existing tracker and releases unused assignments. If the first reader finished and the second stopped after 010, leave 011–012 unlogged. Check gaps with `--resume --range` before assigning more work. A reserved range is never evidence of coverage.

At handoff, say what changed for the family, what you corrected, what remains open and which record is worth the next effort. For example, “We found a likely sister. The direct line is unchanged. We withdrew the link to a second household because the grandparents differ. Next, check the bride's parents in the marriage entry.” If the user wants a printout, check one sample at print size before making a batch. Include the book, the marked row, a plain reading and the limit of the evidence.
