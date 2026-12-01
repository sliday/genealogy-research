# Search Result Validation, Historical Place Decoding, and Research Continuity

Reviewed: 2026-11-26. Use this guide when validating zero-result or unexpected searches, reconciling catalog vs. book contradictions, decoding garbled/vanished place names, or resuming long-running and multi-agent genealogy projects.

## 1. Search Result Validation (Preventing False Negatives & False Hits)

Never accept a zero-hit or noisy search output at face value. Check these nine failure modes before logging a result:

1. **Query applicability:** Before making a negative inference from a previous search, verify its exact filters, roles, date range, geography, result cap, and pages actually viewed. A marriage query filtered by groom surname is *not* a list of all parish marriages. Whenever you correct a name, role, date, or place, re-check which prior searches relied on the wrong value and run targeted re-queries linked to the original search ID.
2. **Indexed field semantics:** A form label does not prove what the historical source actually recorded. Examples:
   - In GWAR (WWI Russian records), fields named `birth_place*` in the JSON correspond to the public form's *"Place of residence / place of draft"*—verify actual birthplace on the card image.
   - In child/orphan books, a column indexed as "birth year" may be calculated from a rounded age at admission.
   - In AI-indexed event/participant filters (e.g., Yandex Archive Search), a patronymic may be inferred into a separate parent entity, or a bride's surname normalized inaccurately—always inspect the scan.
3. **Unloaded JS / SPA result shells:** An HTML response showing table headers with zero rows, or a browser counter briefly showing `0` before rows render (observed on Geneteka, FamilySearch, Karlag Museum, and modern archive portals), proves **nothing** about record absence. Wait for actual loading completion, result counts, or an explicit "no results" state; if unverified, log `partial` or `blocked`—never `negative`.
4. **URL parameters not actually applied:** Opening a crafted URL with query parameters does not guarantee the web form applied them (e.g., date filters in URLs on some portals are ignored unless set via the UI form, or `%20` vs `+` space encoding changes results). Verify visible active filters against the returned rows.
5. **Positive control query & character encoding checks:**
   - When a new URL pattern, filter, or fetch method returns 0 hits, test it on a **known-present record** in the same index. A failed control invalidates the search method (log `blocked`/`partial`); a passing control validates the query mechanism (not full collection coverage).
   - If saved HTML contains mojibake or replacement characters (``), inspect the raw bytes, BOM, HTTP `Content-Type`, and HTML `<meta charset>` before searching it. Many legacy Eastern European genealogy forums and memorial books use `windows-1251` or `iso-8859-2`—decoding them as UTF-8 silently turns Cyrillic/diacritic searches into false zero hits!
6. **Mismatched or degraded responses:** If a database suddenly returns rows unrelated to your surname/location filter, or returns the total collection count instead of a filtered count (e.g., missing session state or soft rate-limiting), do **not** record it as a hit or as negative evidence. Stop rapid requests, log `partial`/`blocked`, and switch to normal UI use or another source.
7. **Pagination & multi-page traps:** A forum thread or catalog URL may open on the **last page** instead of page 1, or reorder items across paginated fetches. Verify first/last page numbers, item IDs, and unique counts before claiming full coverage of a thread or result set.
8. **Match unit (record vs. page vs. document):** Confirm whether full-text search matches within one act or anywhere on a page/inventory. A surname and a village appearing on the same inventory page often belong to two unrelated files.
9. **Blurred / paywalled placeholder stubs:** Some commercial portals render blurred dummy values (fake town or social status) in the DOM before a paid plan is activated. Never extract blurred/locked DOM text as historical data—treat locked fields as **unknown**.

## 2. Reconciling Archive Catalogs, Call Numbers, and Transferred Files

Track **declared catalog coverage**, **online scan availability**, and **actually read pages/sections** separately. An available scan is not a read scan; a missing year in one catalog does not prove destruction.

- **Church dedication vs. village name:** An inventory entry like *"Metric book of St. Dmitriy Church"* may name the patron saint's church in a completely different village rather than a village named Dmitriyevka. Always verify the full file title, parish list, and interior title pages.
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

### Resuming cleanly after a break
- **Read current files, not stale summaries:** Always reconcile the live tracker (`PROCESS.md` / `research-state.md`), Vault/CSV registers, recent corrections, and the user's latest decisions before repeating any search or question.
- **Record real timestamps and actual coverage:** Use system time (with timezone/UTC offset) for log updates; never fabricate timestamps or overwrite an earlier date without preserving history. Clearly distinguish four coverage tiers for every archival unit:
  1. *cataloged / located*
  2. *downloaded / accessible*
  3. *skimmed / triaged* (contact strips, thumbnails, or OCR)
  4. *read in full* (specific folios, recto/verso, sections, and unreadable gaps)
- **Batch large scan reviews:** Break multi-hundred-page scan runs into small batches (by year, section, or frame range). After each batch, record compact findings + exact resume frame + coverage gaps in `PROCESS.md` / `research-state.md`.
- **Safe register updates:** When editing shared CSV registers or GEDCOM files, write atomically or keep backups, preserve unknown columns, and check IDs/counts before replacing the file.

### Multi-agent / parallel research hygiene
- **Single-writer discipline for shared files:** Assign clear ownership of branches/files, or designate one writer for shared registers and GEDCOM files. Allocate disjoint ID ranges or prefixes if parallel workers create records, and never overwrite another branch's newer decisions from a stale snapshot.
- **Shared rate-limit discipline:** Coordinate request rates across parallel workers targeting the same archive or account. If any worker hits HTTP `429`, a block, or a CAPTCHA/login wall, immediately pause automated requests to that domain across all workers, record the blocker and resume point, and pivot to already-saved local files or other sources.
- **No duplicate external requests:** Assign external archive/institution inquiries to one owner and verify sent records immediately before any submission.
- **Verify applied outputs:** A prepared patch, generated local HTML, or queued task is not a verified update—inspect the resulting file or target state before declaring a step complete.
- **Proportional tooling:** Before building custom indexes or bulk parsers, confirm what specific research question they answer; reuse proven tools (`scripts/gedcom_check.py`, `scripts/evidence_audit.py`, `scripts/htr_search.py`, `scripts/scan_montage.py`) instead of reinventing infrastructure.
