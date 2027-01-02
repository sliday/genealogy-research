# Evidence-Safe GEDCOM Enrichment

Use this workflow when the task is to extend, correct, or reconcile a `.ged` tree from external sources. It is deliberately conservative: discovery may be automated; conclusions and GEDCOM mutations require traceable evidence and conflict review.

Normative references:
- FamilySearch GEDCOM 7 specifications: https://gedcom.io/specs
- Current GEDCOM repository and releases: https://github.com/FamilySearch/GEDCOM
- Board for Certification of Genealogists, standards and Genealogical Proof Standard overview: https://www.bcgcertification.org/ethics-standards/
- FamilySearch GEDCOM X specifications, useful when consuming FamilySearch APIs: https://github.com/FamilySearch/gedcomx

## Non-negotiable rules

1. **Never merge a hint directly.** User trees, search hints, indexes, OCR, and AI transcriptions are leads until verified against an identifiable record or a defensible body of correlated evidence.
2. **Preserve the input.** Work on a copy; do not renumber existing XREF IDs unnecessarily; retain the original file and a change log.
3. **Attach provenance at assertion level.** A source on a person is not enough. Cite the source from each event, name, relationship, or other assertion it supports.
4. **Keep record text separate from interpretation.** Preserve literal transcription, normalized value, translation, and inference as different fields or notes.
5. **Do not silently resolve conflicts.** Record conflicting dates, names, places, and relationships; explain the resolution or leave the conclusion open.
6. **Protect living people.** Do not send living-person details to third-party services without authorization. Do not publish private records, contact details, DNA data, or credentials in GEDCOM notes.
7. **Respect access rules.** Prefer official APIs, exports, OAI-PMH, IIIF, and bulk datasets. Never bypass login, CAPTCHA, paywalls, rate limits, robots controls, or technical restrictions.

## Phase 1: Inspect and preserve the GEDCOM

1. Detect GEDCOM version and character encoding from `HEAD`.
2. Save a byte-identical backup and compute a checksum.
3. Parse the file with a GEDCOM-aware parser; do not edit it as unstructured text unless the change is trivial and validation is available.
4. Inventory:
   - individuals and families;
   - names and aliases;
   - dates and date ranges;
   - places and historical jurisdictions;
   - relationships;
   - existing sources, repositories, notes, media, and external IDs;
   - living or possibly living people.
5. List the sources the tree already cites. Use `python3 scripts/gedcom_check.py FILE.ged --list-sources @I12@` for one person with their families. Without the ID it covers the whole tree and shows only the first five facts for each page of a source. It also takes a register ID such as `P-0001`, if the person holds it in a `REFN` line. Open the promising ones before you search for new records. The output can name living people, so keep it private.
   To plan the next search, run `--list-gaps @I1@`. It lists each ancestor whose father or mother is missing, nearest generation first, and says on whose side each one stands. If it says that the gap lies above an uncited parent link, prove that link before you search further up. To name how two people are related, run `--kinship @I1@ @I9@` (both also take a register ID such as `P-0001`) and copy the path and its uncited links into the answer. Do not count generations by eye.
6. Run a baseline validator appropriate to the declared GEDCOM version. Preserve pre-existing errors separately from new errors.

If `gedcom_check.py` says that it cannot decode the character set, or that the letters are a guess, export the tree again as UTF-8 before you copy a name.

Check `chronology_warnings` in the JSON output of `gedcom_check.py`. `dates_in_warnings` gives the compared dates by line number. Review any baptism, christening, death or burial before birth. Check for burial before death. Compare Gregorian dates even with a `TIME` field. Leave overlapping intervals, repeated events, qualified dates and other calendars for manual review. A warning calls for source review. It does not authorize an edit or change the exit code.

Check `parse_problems` before you use counts or compare relationships. Exit code 1 includes unreadable lines, skipped levels and malformed direct family pointers. Exit code 2 covers invalid arguments and file access errors. Check for repeated children and competing spouse links within one family. Cite a will (`WILL`) and probate (`PROB`) separately from the death.

Check `diff.skipped` for parse errors or duplicate IDs in either file. Correct the input before you compare changes. Review `format_warnings` for impossible Gregorian dates. Check the source before you correct a date.

Use the file's declared version. [GEDCOM 5.5.1](https://gedcom.io/specifications/ged551.pdf#page=24) requires IDs on individual and family records. [GEDCOM 7](https://gedcom.io/specifications/FamilySearchGEDCOMv7.html) permits an unreferenced record without an ID. Review the line hint before you compare links. A bare `SOUR @VOID@` gives no citation. Inspect any accompanying `PAGE` description for source details.

The privacy review covers births of the last 110 years, as the [privacy rule](evidence-and-identity-protocol.md#9-privacy-living-people-and-sensitive-findings) asks. Before you share a tree, read `privacy_not_assessed` too: these people have no usable birth date and no confirmed death. Check competing birth dates, both ends of a range and any open `AFT` or `FROM` dates. Preserve qualifiers such as `ABT`. Review christening (`CHR`) and baptism (`BAPM`) dates as separate events.

Keep a birth at the privacy cutoff under review through its last possible day. Check recent births with `DEAT N`, conflicting `DEAT Y` and `DEAT N`, or bare death or burial tags. Use `deceased` in the person register only with evidence. Check the record before you share details about anyone who might be alive.

Use the source line to locate people without IDs. Check duplicate source IDs before you trust a citation. Resolve opposing grades on a parent or spouse link before export.

## Phase 2: Define a bounded research question

Work one relationship or event at a time. Good questions look like:
- Who were the parents of Maria Nowak, married in Łomża about 1888?
- Is the Jan Kowalski in the 1900 census the same person as the 1894 immigrant?
- Which source supports the death date currently stored for X?

For the target person, create an anchor packet:
- all recorded name forms and scripts;
- sex/gender as recorded, not guessed from name alone;
- date ranges with uncertainty;
- places plus parish/civil jurisdiction for the relevant year;
- relatives, associates, witnesses, occupations, religion, addresses, and migration clues;
- known contradictions;
- prior searches and coverage gaps.

## Phase 3: Build a source ladder

Choose sources by the claim being tested, jurisdiction, time, denomination, and likely record survival.

| Claim | Start with | Corroborate with |
|---|---|---|
| Parent-child link | Birth/baptism, guardianship, probate | Census/household register, marriage, obituary, DNA cluster |
| Spousal link | Marriage license/register | Church marriage, census, probate, newspaper notice |
| Birth | Civil/church birth record | Census, school, military, death record |
| Death | Civil death record, burial register | Probate, obituary, cemetery image |
| Residence | Census/household register | Directory, tax/land, electoral register |
| Migration | Passenger/border record | Naturalization, passport, alien file, census |
| Military service | Service/pension file | Draft card, casualty list, unit history |
| Name change/alias | Court/naturalization record | Repeated records linking family, address, occupation |

An index locates a record. A scan or archival image is usually stronger than the index, but even an original record can contain incorrect informant or clerk information. Evaluate each information item, not just the container.

## Phase 4: Search reproducibly

For every query, log:
- research question and target person;
- service and collection;
- stable collection/catalog URL;
- exact query, filters, spelling variants, and date/place radius;
- search date;
- result count or negative result;
- collection coverage and known gaps;
- API version, endpoint, pagination cursor, and response timestamp when applicable.

Search exact anchors first, then relax one dimension at a time. Generate variants for diacritics, transliteration, patronymics, maiden/married forms, aliases, and historical place names. Do not treat fuzzy search scores as evidence.

A negative search becomes evidence only when:
1. the person should reasonably appear in that record set;
2. the relevant jurisdiction, event type, denomination, and years are covered;
3. spelling/indexing limitations were tested; and
4. the search can be reproduced.

Otherwise record **not indexed**, **not online**, **coverage unknown**, or **not searched**—not “absent.”

## Phase 5: Create an evidence packet for every candidate

Store the raw response or full archival image before interpretation. Each packet should contain:

```yaml
candidate_id: local-stable-id
research_question: "..."
target_xref: "@I42@"
service: "..."
collection_title: "..."
collection_id: "..."
record_id: "..."
record_url: "https://..."
repository: "..."
archive_reference: "fonds/series/unit/page or film/image"
accessed: "YYYY-MM-DD"
record_type: "birth|marriage|death|census|..."
record_date_literal: "..."
record_place_literal: "..."
transcription_literal: "..."
normalized_fields: {}
translation: "..."
people_as_recorded: []
informant_and_role: "..."
image_or_raw_response: "relative/path"
rights_or_access_note: "..."
coverage_note: "..."
conflicts: []
identity_assessment: "accept|reject|unresolved"
reasoning: "..."
```

Use repository call number, film, volume, page, act/certificate number, image number, and stable record ID whenever available. A URL alone is not a durable citation.

## Phase 6: Resolve identity before adding facts

Compare candidates on independent dimensions:
- name and variant plausibility;
- age/date compatibility;
- exact place and historical jurisdiction;
- parents, spouse, children, witnesses, and associates;
- occupation, religion, address, military unit, or migration chain;
- chronology and biological plausibility;
- contradictions and common-name collision risk.

### Decision gate

**Accept** only when the candidate is uniquely consistent with the anchor packet and no unresolved hard contradiction remains.

**Reject** when a hard contradiction cannot be explained—for example, incompatible spouse/parents, simultaneous residences that cannot coexist, impossible chronology, or a different stable identity.

**Unresolved** when several people remain plausible or the only support is another tree, an index without enough identifiers, OCR, or a name/date coincidence.

Do not use a numeric match score as a substitute for written reasoning. Scores may rank candidates, but they do not prove identity.

### Relatives named by a family member

A relative's account is a lead. Before you propose a tree change, put each person that it names into a review list:

| Said by | Exact words | Who is meant | Open question | Decision |
|---|---|---|---|---|
| Aunt of the user, call of 3 May | “Rosa's brother Jan went to sea” | Jan, brother of Rosa Mill | Full or half-brother? | keep in list |
| Same | “She raised him after his mother died” | “she”: Rosa or the aunt's mother; “him”: Jan? | Who is “she”? | ask again |

Keep the speaker and the words with each name. Do not resolve “he”, “she” or “our grandfather” by guess. List each person who fits and ask the speaker. A person moves from the list into the proposal below when the identity is clear, with the account as the source and the grade that it earns. Leave living people out of the tree without their consent.

## Phase 7: Draft a patch, do not mutate blindly

Produce a human-reviewable proposal first:

| Target | Proposed change | Evidence | Conflicts | Decision |
|---|---|---|---|---|
| `@I42@ BIRT` | Add `12 MAR 1881`, Dołubowo | archive citation + image | Census implies 1880 | Accept as recorded birth; retain census discrepancy |
| `@F9@ CHIL` | Link `@I42@` | Birth act names both parents | none | Accept |
| `@I42@ DEAT` | Replace 1945 with 1944 | index only | family note says 1945 | Unresolved; no mutation |

Unless the user explicitly authorizes automatic application, stop at the proposal for relationship changes, merges, and deletions.

When applying:
- **check a saved proposal against the current file:** read the current entry before you apply each row. If someone changed it after you wrote the proposal, keep the newer correction and show both versions to the user;
- **find before create:** search the tree for an existing `REPO`, `SOUR`, place form, and person before adding one; show possible person matches to the user instead of creating a second record;
- **enter in dependency order:** repository, then source, then citation, then event, then the people in it with their roles, then the family link the event evidences;
- **keep the link type:** mark an adoptive or foster tie on the child's family link, with `2 PEDI adopted` or `2 PEDI foster` under `1 FAMC` (in 7.0, `2 PEDI ADOPTED` or `2 PEDI FOSTER`), so an importer does not read it as a birth tie. `PEDI` has no value for a step tie. In 5.5.1, leave `PEDI` out and write `2 NOTE Stepchild of the husband`. In 7.0, write `2 PEDI OTHER` with `3 PHRASE Stepchild of the husband`;
- **keep witnesses, godparents, and sureties as data** (`ASSO` with `RELA` in 5.5.1, `ASSO` with `ROLE` in 7.0) when the target program preserves them, with the same names in `NOTE` as a fallback; these associates feed later identity work;
- **keep date qualifiers honest:** `ABT` for a date the record gives loosely, `EST` for your own estimate, `CAL` for a date computed from another value such as an age, `BEF`/`AFT`/`BET … AND …` for bounds; never write a computed year as an exact date;
- **a tree in a live system** (FamilySearch, Gramps Web, or another program reached through a connected tool) follows the same gates: back up or export first, show the rows and wait for a yes, find before create, read back after each write. For a site that you change in the browser, such as Ancestry, follow [this guide](online-tree-updates.md);
- **join the tree to the case registers:** give each person the ID from `person-register.csv` in a `REFN` line, as below. `gedcom_check.py FILE.ged --case-dir CASE_DIR` then compares parent links with `relationship-register.csv`. Without `REFN` it skips the check and says so;
- add or reuse a `SOUR` record with repository and bibliographic details;
- attach a source citation to the exact event/name/relationship;
- preserve literal page/act/image locator in the citation (`PAGE`); for unpaginated or oral sources, record the real locator rather than inventing page numbers;
- **evaluate each parent edge separately:** if only one parent (e.g., the father) is evidenced, do **not** place the child in a `FAM` with the father's known spouse unless her maternity is also evidenced—create a single-parent `FAM` instead;
- **do not equate `QUAY` with GPS status:** GEDCOM `QUAY` (0–3) scores citation data quality, not proof level—state the GPS conclusion status (`Proven`/`Probable`/`Possible`/`Unresolved`/`Disproven`) and claim/evidence IDs explicitly in `NOTE`;
- **keep calendars explicit & watch importer drops:** in GEDCOM 5.5.1, Julian dates use `@#DJULIAN@` (in GEDCOM 7, `JULIAN`). Some web importers (reported for MyHeritage on 5.5.1 imports) silently drop `@#DJULIAN@` event dates into blank fields while other importers preserve them. Keep the canonical portable `.ged` with calendar escapes intact; only if a specific destination drops them, produce a separate destination copy with verified Gregorian equivalents in `DATE` plus the verbatim original date, calendar, and conversion note in `NOTE`;
- **watch `CONC` UTF-8 & whitespace splits (GEDCOM 5.5.1):** never split a multibyte UTF-8 character across a `CONC` boundary, and avoid breaking on leading/trailing spaces (some importers strip them). In GEDCOM 7, `CONC` is removed and shared notes use `SNOTE` instead of `0 @N1@ NOTE`;
- **preserve unknown tags on format conversion:** changing `GEDC.VERS` in the header does not convert 5.5.1 to 7.0; retain the original file, document any dropped constructs, and do not strip valid `PLAC`/`SOUR`/`NOTE` fields to mimic a target app's export;
- **re-import overwrite hazard:** online tree platforms (e.g., Familio and several commercial sites) may overwrite or delete previously imported people when re-importing a partial `.ged`. Never upload a trimmed test or diagnostic `.ged` over an active tree—use a separate test tree and keep backups;
- add transcription or extracted text without overwriting normalized values;
- preserve conflicting values in notes or parallel assertions supported by their own citations;
- record service record IDs and access date;
- use standard GEDCOM tags where possible and document any extension tags;
- never embed API keys, session URLs, cookies, or private DNA identifiers.

```gedcom
0 @I1@ INDI
1 NAME Jan /Mill/
1 REFN P-0001
```

## Phase 8: Validate and reconcile

After mutation:
1. serialize to a new file;
2. run syntax validation for the declared GEDCOM version;
3. re-parse the output;
4. compare record counts and XREF references;
5. check for dangling family/person/source/repository/media links;
6. check date and relationship plausibility;
7. verify every new assertion has a citation;
8. confirm living-person redaction policy;
9. generate a semantic diff and research log entry.

For steps 2 to 9, run one command:

```bash
python3 scripts/gedcom_check.py NEW.ged --baseline ORIGINAL.ged --case-dir CASE_DIR
```

Leave out `--case-dir CASE_DIR` if the case has no registers. Read “Diff vs baseline” first. An empty list does not print. For the whole tree, run the check once more without `--baseline`. If a list ends in “... more”, add `--json > check.json` and read that list in the file. Both outputs are private: `diff` can name living people too (`new_privacy_review_people`). Keep the file beside the tree.

The lists below carry their JSON names. The headings in the text say the same in words, such as “Facts or citations removed” for `removed_facts`.

A person without a birth date or a death counts as historic if an own event is older than 110 years. `historic_by_own_event` lists them with the event. Check that the event belongs to that person before you share the file. `living_people_in_notes` lists note lines that may say where a relative lives today. It reads English only: read notes in another language by eye.

Check these lists under `diff` before you deliver the file:

- `removed_facts`: an event, note, picture, family link, adoption mark, associate, register ID, privacy mark, date qualifier, citation, page reference or custom tag that the edit lost, or a text that the edit cut short. Restore it or explain the removal.
- `changed_dates`: a date of a birth, marriage, death, residence, occupation, emigration or similar event that another date replaced. Check the source and keep a conflicting date in a note.
- `changed_places`: a place of such an event that another place replaced. Check the source and keep a conflicting place in a note.
- `extended_places`: a place to which the edit added a town, region or country. Check that the source or a map supports the addition.
- `new_family_links`: a parent, partner or child that the edit joined to a person, also with a citation. Check each one against its record.
- `changed_facts`: an occupation, title, religion or similar fact that another value replaced. Check the source, and keep both if both are true.
- `changed_names`: a record that now holds another name. Check that the ID still names the same person.
- `added_facts`: facts new on a record that the baseline holds. Check that each one is in your change log.
- `added_notes`, `newly_cited` and `further_cited`: new notes, pictures and associates, facts that gained a first citation, and cited facts that got another one (“has a further citation”). Check each against your change log.
- `left_privacy_review`: people who no longer stand in the list of possibly living people. Check the death or date that removed them before you share the file.
- `changed_marks`: a sex, register ID, privacy mark or associate that another value replaced. Check that the change was on purpose.
- `changed_citations`: a page or quality mark that another value replaced in a citation. Check it against the source.
- `lost_sources`: citations that went with a removed person or family and that no other record holds. Move them to the person who stays.
- `lost_facts_of_removed_records`: facts that went with a removed or merged person or family and that no matching record holds. Move them or explain the loss.
- `header_changes`: a new GEDCOM version or character set. Check names with special letters.
- `id_reused`: an ID that may now name another person. Check it before you trust any other change to that record.
- `new_uncited`: names, events or family links without a citation that the original did not list. Add the source or remove the assertion. An old uncited fact with changed text stands here too. The text report names it once, here or under “Replaced occupations, titles and other facts”, and leaves it out of “New uncited assertions” if only capitals or spaces changed. `uncited_counts` gives the number of uncited facts before and after.
- `new_privacy_review`: people whom the edit exposes. Review them before you share the file. `new_privacy_review_people` gives their names and the reason.
- `redacted_names_in_text`: notes, citations and source titles that still name a person whom you hid or removed. Remove the name there too.
- `new_format_warnings`, `new_chronology_warnings`, `new_conflicting_dates`, `new_parent_age_review` and `new_age_review`: problems that the edit added. Correct them or explain them.
- `comparison_limits`: records and lines that the comparison could not judge, and a hint if you may have swapped the two files. Compare them by hand.

`restamped` lists records with only a new change date. They need no review.

Read these lists at the top level too:

- `identical_files`: both paths hold the same bytes, so you compared the wrong file.
- `possible_duplicates`: people with one name and one full birth date, also when the names differ only in order, accents or old spelling. They can still be two people. Compare parents and sources before you propose a merge.
- `repeated_events`: one event that stands twice on a person or family with the same details. If they are one event, keep one and move its citations, notes and pictures there.
- `possible_duplicate_sources` and `uncited_sources`: sources that look the same, and sources that no fact cites. Compare the titles and call numbers before you join two.
- `parent_age_review` and `age_review`: a parent outside the usual ages, a spouse under 15, a life or event over 105 years after the birth, a burial over 60 days after the death, and a child born decades from the marriage. `format_warnings` names a couple who are siblings or parent and child. Look for a wrong date or a namesake. A rare age can be true.
- `children_to_find`: families whose recorded number of children is higher than the number of linked children.
- `more_children_than_recorded`: families with more linked children than the recorded number. Look for a stepchild, a namesake or a child entered twice.
- `uncited_child_links`: a child with no citation on the link, the family or the birth.
- `conflicting_dates`: a person with two birth or death dates that disagree. Compare the sources and keep both until you resolve the conflict.
- `contact_details`: lines with a phone, an email address, the address of the submitter, an identity number, a DNA kit or a medical fact. The list leaves out the value. Remove such lines from a shared copy.
- `births_in_notes`: notes that give a birth recent enough for a living person. The list leaves out the text. Remove the birth from a shared copy.
- `living_couple_events`: a marriage, divorce or other family event with a date, place or note and a spouse who may be living. Remove these details from a shared copy.
- `hidden_records_with_details`: people with a hidden name whose record still holds dates, places or notes. Remove these from a shared copy.
- `restricted_records` and `full_file_paths`: records that someone marked confidential or private, and media paths that can show a user name. Settle both before you share the file.
- `tree_only_facts` and `citations_without_page`: facts that rest on another family tree, and citations that name no page or entry. Look for the record itself.
- `citation_gaps_by_type`: the same gaps counted by kind of fact, such as birth or occupation. Start with births, marriages and parent links.
- `associates_only`: people whom only a godparent or witness link joins to the tree. Do not delete them as unlinked.
- `separate_family_groups`: groups that no family link joins to the main tree. Ask the user whether they belong to it before you delete or join one.

If the user imports the file into an online tree, check the site after the import. Look for duplicate people, old profiles that stay public, and match decisions that the import reset. Report them and let the user delete.

Deliver:
- original path and enriched path;
- validator results;
- additions, corrections, merges, and unresolved candidates;
- source list with stable identifiers;
- negative searches and coverage gaps;
- exact next research actions.

## Automation policy

| Access | Allowed behavior |
|---|---|
| Official API | Use documented endpoints, auth, pagination, attribution, and rate limits; cache raw responses |
| Official bulk/open dataset | Preserve version/date/license and source institution; verify record-level identifiers |
| OAI-PMH / IIIF / SRU | Use published interfaces; retain manifest/record IDs and rights statements |
| User export/download | Analyze locally; preserve export timestamp and provider IDs |
| Public web page with permissive terms | Fetch conservatively only after reviewing terms and `robots.txt`; identify the client and rate-limit |
| Login, subscription, CAPTCHA, or bot protection | Human/browser workflow only unless the provider has granted API access |
| Undocumented endpoint | Treat as unstable; do not build bulk collection around it without permission; prefer manual capture or official export |

`robots.txt` is not a license and terms are not replaced by technical accessibility. When permission is ambiguous, default to manual retrieval and ask the user to provide the record or export.

## Anti-patterns

- Adding ancestors from another user's tree with no underlying sources
- Converting an index match into a “proven” fact without checking identifiers and coverage
- Declaring someone absent because one spelling returned zero hits
- Scraping commercial sites because an internal JSON endpoint is visible
- Overwriting a date instead of preserving and explaining conflict
- Merging same-name people without family, place, and chronology correlation
- Citing only a homepage or search-results URL
- Uploading a GEDCOM containing living people to a third party without consent
- Treating DNA ethnicity estimates as proof of a specific relationship
