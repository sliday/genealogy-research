# FamilySearch: Targeted Search, Unindexed Films, and Connected MCP Workflows

Reviewed: 2026-12-29. Applies globally across all FamilySearch collections, catalogs, unindexed image groups, and connected FamilySearch MCP servers.

## 1. Using a Connected FamilySearch MCP Server

**Use a server only if FamilySearch approved its app.** A connected server is no sign of approval. Check before the first call:

| What you find | What you do |
|---|---|
| The maker names FamilySearch's approval, the user signs in on FamilySearch's own page, and the maker has written permission to pass content to an AI | Use the server for the user's task and within their permissions. |
| One of these is missing, or you cannot tell | Do not call the server, and name what is missing. Prepare the search, and let the user run it. |
| The server reads browser cookies, asks for the FamilySearch password or gives a false browser name | Do not call it. Say that FamilySearch did not approve this access, and advise the user to remove the server: the account at risk is theirs. |

To prepare a search, give the user the collection or tab, names with spellings, place, years and parents to type, and the detail that tells the right person from a namesake. Ask them to save the record page or image, or to send its link and text. Then read what they saved. In the user's own browser, open only the pages that the question needs, one at a time, and never as a batch: FamilySearch's [terms](https://www.familysearch.org/en/legal/terms) forbid harvesting. If the user prefers to open the pages themselves, prepare the search in the same way. The approval rules in the table bind makers of apps. The terms bind the user's own account, and we could not confirm what they say about AI. Tell the user this once, and let them decide whether you read FamilySearch pages or files. In a case, write the decision with its date under `Answers and Decisions` in `research-state.md`. A later session reads it there and does not ask again. If the user changes their mind, replace it. For a lookup without a case, ask once and write no file.

If no server is connected, proceed with the user's browser, exports, and local files. Installing external apps, configuring MCP servers, or automatically syncing external trees is outside the skill's scope unless the user asks.

### Discover actual capabilities first
- Inspect the server's actual tool schemas before calling them—do not assume every FamilySearch MCP supports DGS lookup, date ranges, parent filters, or image viewing.
- Check account, environment (**Beta vs. Production**), and target tree scope when diagnostic tools are available. A write in Beta does not update Production; an ambiguous account or target tree blocks only that write, not the rest of the research.
- **Presence of an MCP does not change the deliverable:** If the user asked for a local GEDCOM or Obsidian vault update, do not push changes to FamilySearch Tree without explicit instruction.
- **Never extract browser cookies/tokens or spoof clients** to configure or work around an MCP or API rejection.
- **How approval works.** FamilySearch gives a Beta or Production key only after its [compatibility review](https://developers.familysearch.org/main/docs/compatibility-review-process) of a registered business or nonprofit. The same page says that partners may never feed FamilySearch content into an AI system. So approval alone is not enough: ask the maker for the written permission.

### Reading vs. writing & read-back verification
- **Tree profiles, hints, and attached sources are leads (`Possible`):** Always evaluate underlying record images, source independence, and identity correlation under [evidence-and-identity-protocol.md](evidence-and-identity-protocol.md). A Memory or source title is not a substitute for reading the document.
- **Read the history of a shared profile:** Before you accept or reject the parents of a deceased person, open the Details tab, then **Latest Changes** and **Show All**. Note each parent, spouse or source that someone removed, with the date and the reason. Treat each one as a lead: another user may have removed a correct link. Restore nothing without the user's request.
- **Before any authorized tree edit:** Read the current target profile first; preserve citations and reasoning; never silently overwrite another researcher's sourced facts; never add a spouse as a child's second parent solely because of marriage.
- **Scope fidelity:** If the tool cannot express a hypothesis or target a private/Family Group Tree properly, keep the finding in local registers instead of writing into the wrong scope. Never fabricate a living status just to satisfy a required field.
- **Read-back after every write or merge:** Re-read the modified profile/relationship, save the remote FamilySearch PID/ARK alongside your local ID, and on timeout or ambiguous error **read before retrying** to avoid duplicate non-idempotent writes.
- **Merges & Family Group Trees:** Preview both profiles, relationships, and surviving fields before any authorized merge; save both old IDs and rationales locally. Postpone a merge if the interface forces dropping conflicting evidence. Note that Family Group Trees allow group members to view living profiles and merge duplicates within that group—verify visibility and rules before acting. Undo availability depends on subsequent edits.
- **Memories detach/reattach noise:** If Memories appear missing, check change history to distinguish a full list refresh (detach + immediate reattach of the same object) from actual deletion.
- **Privacy & uploads:** Permission to edit facts/links does **not** automatically authorize uploading private family files or photos to public FamilySearch Memories. Treat public tree profiles and Memories as public by default.

## 2. Searching Indexed vs. Unindexed Collections

FamilySearch has four distinct discovery surfaces—each has different coverage and search engines:
1. **Historical Records Search** (name-indexed entries)
2. **Full-Text Search** (HTR/OCR on selected collections—coverage is partial and varies heavily on handwritten books)
3. **Catalog** (microfilms/DGS groups organized by locality, author, film/DGS number)
4. **Explore Historical Images** (browseable image groups, often including newly digitized files not yet indexed or not linked to a parish catalog card!)

### High-leverage tactics & traps
- **Explore Images vs. Catalog gaps:** Parish books and Soviet-era village-council/district files frequently appear in **Explore Images** under the historical province, uyezd, or Soviet *raion* (distinct from the Imperial uyezd!) even when missing from the parish's Catalog card. Narrow large image-group lists by Date.
- **DGS numbers with leading zeros:** When an archive concordance (e.g., Duck Inspector or a Wikisource inventory) gives a DGS / Image Group Number, enter the **full number including leading zeros** in the Catalog's Film/Fiche/Image Group Number field or Explore Images. Having a DGS number does not guarantee viewing permission (`Image Restricted` may still apply).
- **Per-frame index status:** Inside an indexed collection, individual frames may display *"Image Index: No indexes are available"*—record the exact scope (frame vs. film vs. collection) rather than assuming the whole collection is unindexed or indexed. Similarly, *"Full-Text Search unavailable"* does not mean an Image Index is absent.
- **Parent-pair search for children:** Search by both parents' names + locality + year range to reconstruct sibling clusters. Watch out for index quirks where a **father's patronymic** was indexed in the surname field (observed in several Russian Imperial metric collections)—test that as a variant when standard surname searches fail.
- **Manual vs. automated discrepancy:** If manual Cyrillic/native-script search finds hits that an automated/tool query misses, compare the exact search tab (`Records` vs. `Full-Text`), exact-match checkboxes, collection scope, and run a positive control query on a known record ([search-validation-and-continuity.md](search-validation-and-continuity.md)).
- **Ambiguous/empty states:** Empty JSON `{}`, a blank viewer panel, or a temporary `0` result counter before rows load is **`unresolved`** (never `not-indexed` or negative evidence). Use `not-indexed` only when the interface explicitly states no index exists; use `blocked` on login/restriction screens. These words describe the page. In `search-log.csv`, log an empty or half-loaded page as `partial`, a login or restriction screen as `blocked`, and a loaded page that says there are no results as `not-found`.

## 3. Lawful Local Fragments & Registering Leads

Respect [FamilySearch Terms of Use](https://www.familysearch.org/en/legal/terms)—never bulk-download or scrape entire collections or films. For small, user-permitted record fragments captured during a lawful session:
- Preserve the record URL/ARK (or image ARK `/ark:/61903/3:1:...` plus a local observation label like `<DGS>:<frame>:<row>` when no record ARK exists), capture timestamp, exact query/scope, `index_state`, verbatim names, and observed text for all mentioned relatives and witnesses.
- Register leads into case CSV registers via `python3 scripts/register_search.py --case-dir CASE_DIR --input fragment.json --research-goal "..."` (records stay `lead-only` with blank `independence_group` until verified against the original scan). `fragment.json` needs this shape. This record is fictional:

  ```json
  {
    "source": "familysearch",
    "query": "surname Mill, place Vale, births 1870-1880, Records tab",
    "coverage": {"complete": false},
    "candidates": [
      {
        "rid": "FICT-0001",
        "record": {
          "browser_url": "https://www.familysearch.org/ark:/61903/1:1:FICT-0001",
          "captured_at": "2026-12-26T10:00:00Z",
          "index_state": "indexed",
          "persons": {
            "p1": {"principal": true, "names": ["Ada Mill"]},
            "p2": {"names": ["Jan Mill"], "role": "father"}
          }
        }
      }
    ]
  }
  ```

  If you saw the scan, add its place beside `rid` and `record`: `"locations": [{"dgs": "008123456", "image": 212}]`. If you import a known lead again with a new place, the register row gets it, and the output lists it under `new_locations`.

  If the row has no record ARK, put your local label in `rid` and add `"identifier_kind": "local-browser-observation"` to `record`. Without it, the import stops at a film label such as `004567890:45:3`, and stores another label as a FamilySearch record ID.

  Set `complete` to `true` only after you saw every result of the query. The import keeps the whole `record` in its snapshot. If pages are left, list them in `coverage` as `unresolved_pages` or `blocked_pages`, such as `"unresolved_pages": [7, 8]`. If the site gives a number of results, write it there as `total_results`. If you read them all and saved only some, add `results_read` with that number. In `record` you can add `record_date` and `place_as_written`; the import copies them to the register. A `captured_at` at the top level is the date of your search. Write a full date, such as `2026-05-04`; the import stops at a part of a date or a future date. The search log and the new leads show it.

  For another site, use `"source": "manual"` with `source_or_domain`, `query` and `items`. You can add `captured_at`, `coverage`, `blocked` and `index_state`. Write `captured_at` as a full date, such as `2026-05-04`; a search without results is otherwise logged under the day of the import, with a note. The search log keeps `index_state` in `filters`. Give each item an `id` and a `source_title`. Its optional `source_type` is `derivative`, `image-of-original`, `index`, `transcription`, `unknown` or `user-tree`. Use `user-tree` for a page from an online family tree. The import refuses other top-level fields, so put notes in an item's `summary`.

  Add `--person P-0001` and `--language pl` to the import command to fill `target_person_ids` and `language_locale` in the search log. Repeat `--person` for more people. The import stops for a person whom the register shows as merged into another one, and names the ID to use.

  The output lists the IDs of new leads in `new_artifact_ids`. Read `already_reviewed` in the output. It lists the leads that you worked on before, with their status. `possible_repeats` names a new lead that has the record ID of an earlier one with other content: compare both snapshots before you count two records. It also names an earlier lead whose link opens the same page, from any search tool. With `"more_repeats": true`, the list stops at 20 and more exist. `same_input_as` names an earlier search that read the same file. Above ten IDs, the text output prints ranges such as `A-0001 to A-0040`.
- Always download images only via the viewer's lawful Download button when enabled (never screenshot around contractual download restrictions), verify the downloaded file with `scripts/hash_artifact.py`, and read unindexed films using [unindexed-scans-and-paleography.md](unindexed-scans-and-paleography.md).
