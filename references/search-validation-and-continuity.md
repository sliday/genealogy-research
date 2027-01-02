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

To find an earlier unit, list exact labels with counts of read and pending images. With several units, the helper also names the next image of the newest ones, newest first. Units with a finished step come last. If the user says “go on”, compare the date of the `Resume Point` in `research-state.md` with the `last_entry` of the first open unit in that list. Start from the newer of the two. The helper keeps next steps in words out of this list, because they can name people: read them with `--resume`. To check a numeric plan without notes, use its exact label and range.

```sh
python3 scripts/scan_log.py --case-dir "$CASE" --list-units
python3 scripts/scan_log.py --case-dir "$CASE" --unit "Archive B, vol. 4, births 1872" \
  --resume --range 030 034 --summary
```

In this example, the plan contains five images. Match the exact zero padding. With 031 partial and no other entries, expect zero read, one pending and four unlogged. Without `--summary`, the gaps stand as `"unlogged": [["030","030"],["032","034"]]`, and each pair includes both endpoints. Start at `first_unlogged` (030) for new work or `first_incomplete` (031) for review. A null value means none in that range. Count the last status per exact image ID. Keep labels private too.

Use the same unit label for the same source, volume and search question. For a new question on the same book, keep the label and start the added part with “search”, such as “..., search Lee”. The helper then names an earlier read of that book. Check its notes for leads first: its pages do not count as read for the new question. Preserve the exact image ID, including any leading zeros. Put the folio, act, observation and any saved file reference in the note. Use a short description of the blocker for inaccessible images.

- Use `read` for full inspection of the relevant entry or page. State the finding or “no match on this page” in the note.
- Use `partial`, `unreadable`, `blocked`, `triaged` or `skipped` for incomplete work. One smudged entry or an unread margin makes the page `partial`. A page that shows only a loading sign is `blocked`. Log thumbnail checks as `triaged`, and a text search of a whole book in the [search log](unindexed-scans-and-paleography.md#fuzzy-search-in-local-htrocr-outputs-scriptshtr_searchpy). None establishes absence.
- Leave `--next` out if the next image follows in order: the save prints it. Else set it to the next frame or action, including a return to a skipped image. Stop the run if a save fails.

The helper appends one timestamped line to `scan-log.jsonl` without CSV setup. Use `--resume` after a break. Read `last.next`. If you had checked an earlier page again, start at `next_unlogged` or take `next_step` instead. Check `pending` for earlier gaps. A later `read` clears the image from `pending` and keeps the earlier note.

The fields `last` and `pending` still cover the whole unit. Compare nonnumeric or irregular IDs with the original list by hand.

At handoff, compare the planned places, periods and series with the actual review. Name each omission and the reason. A complete log proves neither page legibility nor full coverage of the historical series.

Review the notes since the last handoff (`--resume --list-notes --since 2026-05-02`) for findings that still need citations in the tracker. `--list-units --list-notes --since DATE` gives the new notes of all books. Equal notes on consecutive images share a line. If a line points to a later entry for its image, read both: the later one can correct the first or add to it. If the last line ends mid-entry, preserve the original log. Recover complete lines in a separate private folder. Check the last image again before you resume.

### Set a stop point and find a year

A long page search needs a limit that survives a break. If the user named an end, such as image 120 or the whole book, set the limit there and do not propose a lower one midway. Otherwise choose the limit from the odds. Do not ask for it. Say in the first message what you will read, what counts as a hit, the limit and what could stop you. Then start.

Read from image to image without a question until the stop point, and stop earlier only for the reasons under “Scans” in [SKILL.md](../SKILL.md). If one site blocks you, go on with the images that you can open.

Decide before the read which result ends it early, for example: “End early if a baptism names both parents.” At any other possible hit, save it, check the full entry, report it in one line and read on. Put an upload, message or relationship change that you want because of it into [`online-changes.md`](online-tree-updates.md#get-approval-for-each-batch) as `planned`. It needs a yes before you make it, but it does not stop the read.

Set the limit with the first image. It counts images, so 40 to 99 is 60:

```sh
python3 scripts/scan_log.py --case-dir "$CASE" --unit "Parish C, baptisms, no index" \
  --image 40 --status read --note "No match on this page." --next 41 --year 1758 \
  --stop-after 60 --then "Draft the archive request for the 1820 marriage book and ask the user to send it."
```

Until then, each save prints how many images are left (`stop_point_left` in `--resume`). If the book ends first, write `--next "end of book"`: the save then names the agreed step and the images still open. If a record answered the question, write `--next "search finished"` with `--then done`: the save then skips the agreed step, and `--list-units` lists the unit as finished. From the 60th image on, each save and `--resume` name that step (`stop_point`). The limit counts every image logged in this unit, also blocked ones, but not images that were only triaged before you set it: these count once you open them. `stop_point_images` tells how many you read. Give the user your recommendation there: the pages read, the finds, the odds that remain and the step you saved. Show all `planned` rows with one question. Take the saved step in the same turn if it is reading or drafting. End the turn only for a yes, a login or money: if planned rows wait, or if the step itself needs one, such as an upload. The next book gets its own limit. When the step is done, run `--unit U --then done`, so a later session does not take it twice. A contact sheet or double page logged as `001-012` or `008-009` counts as 12 or 2 images, up to 50. Raise the limit only if a finding gives a reason or the user asks for it. Do not argue with that wish. Write the new total: `--stop-after 100` for 40 more.

Without `--range`, `--resume` lists images that you jumped over in `skipped`. If the log has a second copy, such as `scan-log 2.jsonl`, the helper names it. Compare the two before you go on. Add `--year` as a plain number when you read a date on an image. The helper questions a year 30 or more years after the dated image before it. If you misread it, log the image again with `--year unknown`. Then ask where another year starts:

```sh
python3 scripts/scan_log.py --case-dir "$CASE" --unit "Parish C, baptisms, no index" --resume --find-year 1767
python3 scripts/scan_log.py --case-dir "$CASE" --unit "Parish C, baptisms, no index" --resume --find-image 0031
```

`--find-image` shows the last entry of one image. The answer of `--find-year` is an estimate from the nearest dated images. Open that image, read its date and log it. If the year is already dated, `starts_in` names the images where it can begin. Pages per year change with the clerk and the parish, so do not carry one rate through a book. If the years run backwards, `out_of_order` names the two images: read both dates again.

One reading by eye can miss an entry. Before you call a range empty, read a few pages again, the smudged ones first. Say “no match in images 40 to 99, read once”, and keep the smudged pages apart.

### Resuming cleanly after a break

When the user returns after a break, open with at most three sentences: the question, the last finding with its grade, and the next step. Call a Possible finding possible and not sure. If nothing is found yet, say that no record names the person yet and which pages were read. Use names and places, not register IDs. Then start that step without asking, unless it needs an approval or a login. If the user says “go on” in the same session, skip the recap.

If the user brings a question, a paper or a reply, deal with that first. Then name the next step in one sentence, without the recap and without a question about `Waiting For`.

On a return or a “go on” after a break, look into the case folder. If `online-changes.md` has rows marked `approved` or `saved`, name them and [read those profiles](online-tree-updates.md#change-one-person-at-a-time) before you change a tree again. Name `planned` rows in one sentence; they need a yes, not a login. Otherwise do not mention the file.

At the start of a later session, open each image logged as `blocked` once more (`pending` in `--resume`), but first let the user finish an [open site check](iiif-views.md#ask-for-browser-verification). If it opens, read it and log the result. If not, leave it, and if the site blocks you again, leave its other images too. Do not try again in the same session after a rate limit, a regional block or a CAPTCHA that the user has not solved.

> We are looking for the parents of Jan Roe of Mill. His mother was Ewa Roe (Probable, from his baptism in 1872). I now read on in the Mill marriages at image 41.

Before you ask anything, read `Answers and Decisions` in `research-state.md`. Do not repeat a question that has an answer there, also “does not know” or “no”. If `Waiting For` has a line that nobody has asked about yet, add one question after the three sentences: whether it has arrived. Write the date under `last asked` and go on without waiting for the answer. Ask again only after the reply date that the archive gave, or else after about a month. For an archive visit, ask for the filled sheet once, after the visit date. If nothing is due or the list is empty, ask nothing.

Check the edition before you reuse a frame number. Match a folio, entry number and nearby text against the last observation. In a new scan, record both frame numbers for a confirmed match. Leave unmatched pages unchecked. Resume from the last confirmed entry and inspect any inserts.

Start the update with the decision that changed. Use the actual earlier grade. If none exists, state the current grade without inventing a change.

> Parentage changed from Possible to Unresolved. The second baptism names a different father (Mill register, acts 8 and 12). Keep the two households separate.

For a checkpoint after several finds, use four short parts: **new**, **confirmed**, **corrected** and **open**. Give each item its record. Under “corrected”, give the old value, the new value and the reason. Under “open”, name the books that nobody has read yet. Say for each item whether it concerns a direct ancestor or a side line, so the user sees what the pass was worth.

> Corrected: Jan was born in 1874, not 1876. The baptism (act 9) replaces the year on the grave. Open: marriages 1901–1905, because the site was down.

During a read, a checkpoint is a statement. At a find, and about every 20 images, send one line with the range read, finds, gaps and images left. End it without a question and open the next image in the same turn. The report at the [stop point](#set-a-stop-point-and-find-a-year) gives your recommendation. It can end the turn only for a yes, a login or money.

> Images 40 to 60 done. No match on the pages I could read. Image 52 is torn and stays open. 39 images left. I read on at 61.

For an unchanged decision, name the detail that changed and the remaining gap. Count two views of one entry once.

> The rescan resolves the first letter as “M” (Mill act 8, frames 21 and 48). Parentage remains Possible because both views omit the mother's surname.

For a correction, keep both readings in the tracker. Recalculate dependent dates. Withdraw the old search window without erasing its results. Reopen only searches that used the old value. Follow the citation into the report, captions and tree. Flag stale claims and labels before you share another copy. Propose tree edits for approval.

> I corrected the completed age from 30 to 35 (1880 list, row 6). The birth estimate moves from 1849–1850 to 1844–1845. Our earlier search missed both years.

- **Read current files, not stale summaries:** Always reconcile the live tracker (`research-state.md`, or an older `PROCESS.md`), Vault/CSV registers, recent corrections, and the user's latest decisions before repeating any search or question.
- **Record real timestamps and actual coverage:** Use system time (with timezone/UTC offset) for log updates; never fabricate timestamps or overwrite an earlier date without preserving history. Clearly distinguish four coverage tiers for every archival unit:
  1. *cataloged / located*
  2. *downloaded / accessible*
  3. *skimmed / triaged* (contact strips or thumbnails; a text search of a whole book goes into the search log)
  4. *read in full* (specific folios, recto/verso, sections, and unreadable gaps)
- **Summaries.** At a handoff or change of direction, link the image log from the tracker. Summarize findings, coverage gaps and the next step once.
- **Safe register updates:** When editing shared CSV registers or GEDCOM files, write atomically or keep backups, preserve unknown columns, and check IDs/counts before replacing the file.

### Bring back the results of an archive visit

Ask for one photo of each filled sheet and for the photos of the records. Read the rows back in a short table and ask only about words that you cannot read. If the user has already typed the results, ask for no photo of the list. Still ask for a photo of each record with a find.

Enter each filled row of the [visit list](vault-templates.md#archive-visitmd-printable-list-for-an-archive-visit) in the tracker: who read it, date, call number, folio, the words as copied and the photo file. A tick without text means “read by the user, no match” in the whole range of the row. Log “read to folio 40” as `partial` and keep the rest unread. If the user did not get the file, log the row as `blocked`, with the reason from the list. A row without a tick or text stays unread. Keep the original file name of each photo in the tracker, and save a copy in `sources/` under its call number and folio. Attribute the reading to the user until you have read a photo of the page yourself.

If the row came from an image that is still open in the scan log, log that image again, so that it leaves `pending`. Use the same unit and image number, and give in `--next` the image where your own reading goes on. Use `read` only if the user read the whole page:

```sh
python3 scripts/scan_log.py --case-dir "$CASE" --unit "Vale, marriages 1861" --image 0008 --status read \
  --note "Read by the user at the archive, 4 May 2026: f. 12v, act 9, photo IMG_0412." --next 0031
```

A row for a book without images goes into the tracker alone. An empty row changes nothing in the log.

> Row 2: read by the user on 4 May, f. 12v, act 9, “Jan, son of Ewa”, photo IMG_0412. Row 3: empty, so 1862 stays unread.

### Multi-agent / parallel research hygiene
- **Single-writer discipline for shared files:** Assign clear ownership of branches/files, or designate one writer for shared registers and GEDCOM files. Allocate disjoint ID ranges or prefixes if parallel workers create records, and never overwrite another branch's newer decisions from a stale snapshot.
- **Shared access limits.** Pause all workers on that domain after HTTP `429`, a block or a login screen. Record the blocker and resume point. For a verification page, have one worker [ask the user for help](iiif-views.md#ask-for-browser-verification) right away. Respect rate limits. Continue with local files or other sources.
- **Check what a download holds.** Before you plan the reading, compare the file names and image IDs with the range you asked for. If you selected 010–019 and got only 027 and 028, record those two as received and unread. Leave 010–019 unsearched. Keep the unexpected images: they can matter too.
- **Share out images before readers start.** Give each reader separate images from one total for the question. If the limit is 12 and the log counts four, blocked ones included, eight remain: 005–008 for one reader, 009–012 for the other. `scan_log.py` counts logged images only, so note assignments in the tracker. Release what a reader did not open, and check the gaps with `--resume --range` before the next batch. An assigned image is not a searched one.
- **Tell a planned second reading from an accidental one.** Plan one for a reason, such as a doubtful name or a key link: the second reader reads the image without sight of the first reading, logs it as a second reading of the same image, and you compare the two. If two readers got one image by accident, keep one reading and count the image once. Neither is a second source.
- **No duplicate external requests:** Assign external archive/institution inquiries to one owner and verify sent records immediately before any submission.
- **Verify applied outputs:** A prepared patch, generated local HTML, or queued task is not a verified update—inspect the resulting file or target state before declaring a step complete.
- **Proportional tooling:** Before building custom indexes or bulk parsers, confirm what specific research question they answer; reuse proven tools (`scripts/gedcom_check.py`, `scripts/evidence_audit.py`, `scripts/htr_search.py`, `scripts/scan_montage.py`) instead of reinventing infrastructure.
