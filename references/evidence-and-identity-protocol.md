# Evidence Protocol, Source Independence, Identity Resolution, and Privacy

Reviewed: 2026-11-26. Companion to [SKILL.md](../SKILL.md) and [gedcom-enrichment-workflow.md](gedcom-enrichment-workflow.md).

Use this guide when evaluating complex evidence chains, separating copies from independent proof, resolving namesakes, assessing DNA matches, handling living people or sensitive topics, or preparing a shareable report.

## 1. Core Concepts

- **Artifact** — any preserved object of research: document scan, database entry, photograph, letter, interview note, archival extract, or search capture. Treat every new item as an *artifact*, never automatically as a *fact*.
- **Claim** — a single testable proposition extracted from one or more artifacts (e.g., "Ivan Kulesh was born 15 Mar 1879 in Korzeniówka").
- **Documentary chain (`independence_group`)** — the lineage from one originating record or informant to all its copies, indexes, transcriptions, mirrors, and retellings.
- **Identity candidate** — a distinct person record (`P-xxxx` or separate Person note) kept isolated until discriminating evidence safely merges or separates namesakes.
- **Kinship edge** — one direct relationship between two people, evaluated separately from identity and from other edges.

Evaluate **a specific record for a specific claim**, not how "good" a website is in general. A death certificate may provide primary information for the death date and secondary or erroneous information for the birthplace.

## 2. Artifact Assessment

Record known provenance fields and explicitly mark unknowns rather than guessing:

1. **Provenance & locators:** Custodian/archive, fonds/series/inventory/file (*фонд/опись/дело*), folio/leaf and recto/verso, printed page, PDF page, viewer frame, act number, stable record ID, URL, access date, and SHA-256 checksum for saved local files.
   - Keep numbering systems separate: a filename like `2515.jpg` or viewer frame 2515 does not establish archive folio 2515.
   - Multiple photographs of the same leaf have different SHA-256 hashes (different bytes) but represent the **same historical record**; do not double-count them in coverage or evidence.
2. **Originality classes:** `original`, `image-of-original`, `official-extract`, `index`, `transcription`, `derivative` (trees, articles, forums, retellings), `unknown`.
   - On family web pages or user trees, evaluate attached scans separately from the page prose: a scanned certificate from a family archive is `image-of-original`, while the contributor's narrative is `derivative` / oral testimony. If the prose only summarizes the scan, assign both the same `independence_group`.
3. **Contemporaneity & informant:** Who supplied each fact, when, and how could they know?
   - Distinguish the clerk, witness, signer and informant. Mark the informant as unknown if the record gives no attribution. Use `indeterminable` for information of unknown origin.
   - If someone signed on another person's behalf, name both roles. A proxy signature or a mark alone cannot establish literacy. Quote any stated reason separately.
   - In a clerk's copy, the clerk wrote every name. The copy can show that the act was signed. It cannot show that the person could write.
   - Keep a blank parent field distinct from “father unknown” or an explicit denial. Quote the declaration as written. A blank tells you only that the field contains no entry. Neither establishes absence or identity. Keep surname and patronymic clues in the search notes until you find evidence for a specific parent.
   - A doctor can attest a death. The same form may give a birthplace without a named informant. Explain the difference in the claim rationale. Do not assign the birthplace to the doctor or a relative by assumption.
   - In family testimony, preserve exact wording on counts and order: *"five children total"* ≠ *"fifth child"*; *"I remember three"* does not establish how many existed or survived; not remembering a relative does not prove early death.
4. **Directness (per claim):** `direct`, `indirect`, `negative` (only with verified expected appearance and coverage), `lead-only`.
5. **Legibility:** `clear`, `partial`, `poor`, `unreadable`. Mark illegible passages `[illegible]` and tentative readings `[tentative: ...]` without silently regularizing.

### Keep calculations traceable

Keep the literal field, its locator and any estimate apart. In the existing note or rationale, label the estimate and give its inputs, rule and assumptions.

For example, “Age 30” on 10 May 1900 gives a birth interval from 11 May 1869 through 10 May 1870. This assumes completed years, an accurate age and one calendar. A rounded age weakens both bounds. Use the interval for a search. Do not enter 1870 as an exact birth year in GEDCOM.

Mark inferred map coordinates and relationship labels in the same way. Recalculate dependent estimates after a correction. A calculation adds no source chain.

## 3. Source Independence (`independence_group`)

For registered cases, run `python3 scripts/evidence_audit.py --case-dir DIR --strict`. The line “Open next actions” (`open_next_actions` in the JSON) names the claims with a step still open: read the step in the tracker. If the audit says that the report holds no claim or relationship ID, put a tag such as `[C-0001: Probable]` behind each important sentence of the report and run it again: then it compares each date, the parents and the grades. If the record itself shows that a baptism came years after the birth, write “adult baptism” in the notes of its event. Do not write it only to stop a question of the audit. A path such as `sandbox:/mnt/data/` opens only inside one AI chat: save the scan in the case folder and write that path. Review identical SHA-256 values across groups on a corroborated claim. A page can contain separate entries. Check the entry numbers before you merge groups. Review sources on both sides of a claim and Probable relationships that lack supporting artifacts. Follow linked claims as well as direct citations. After you inspect an original, replace `original unverified` in `provenance_level`. The audit does not count that row as an original until you do. For a second report, such as a copy for a relative, run the audit again with `--report FILE`. Read the list of notes too, because notes do not change the exit code.

Use distinct IDs for claims and relationships. Review a Proven or Probable relationship if it cites a Disproven claim. Check the role of that claim before you change the grade.

If you ask someone to review a conclusion, give them the question and the evidence first. Record their answer before you show the draft verdict. If they saw it earlier, say so in the note.

Explain contrary evidence for a Probable conclusion. For a Disproven claim, cite the contrary evidence or explain the rejection. Compare opposing readings of one source before you count the evidence.

Verify leads before you rely on them. Give direct records a traceable origin and a usable locator. Supply all 64 hexadecimal digits of a SHA-256 digest or leave it blank.

Count equivalent Unicode forms of one group name once. Exclude placeholders such as `?`, `unknown` and `n/a` from the count. Trace each source to its origin before you assign a group.

Before adding an artifact, check the existing case for its archive, series, volume, act or page and date. Compare stable IDs, URLs and filenames as clues. Check earlier exclusions and the reasons for them. A new URL or a name match alone cannot identify a document or a person.

For the same entry, link the new view and its locator to the prior decision. Keep distinct versions and their provenance. For a rejected match, state which new detail warrants a second look. Otherwise preserve the exclusion. Keep a rejected match in your private notes with the reason, and leave that person out of a new family story or descendant list. For weak OCR, inspect the original and adjacent entries before repeating the same query.

Never treat copies, mirrors, indexes, transcriptions, reprints, or derivative trees of one underlying record as independent confirmations.

Assign one `independence_group` token per originating documentary line (case-insensitive when auditing), for example:
- `AP-BIALYSTOK-F12-1879-ACT28` — register scan, Geneteka index entry, Skanoteka image, and user tree copying that index
- `OBD-CARD-12345` — military loss card, Memorial Book reprint derived from it, and aggregator mirrors
- `FAMILY-ORAL-P0003` — multiple retellings tracing back to one informant

### Independence rules
- **Two URLs ≠ two independent chains.** Aggregators, mirrors, and regional memorial books frequently reprint the exact same archival card or register entry.
- **Multiple readings of one image ≠ independent confirmation.** A second human reader, a second AI model, or OCR + human reading of the same scan can improve transcription accuracy, but remains one documentary chain.
- **Mixed-origin documents:** A single document can be dependent for one claim and independent for another. For example, a marriage record that copies the groom's birth date from an attached birth certificate is **dependent** for the birth date (same chain as the birth record) but **independent** for the marriage event itself. Explain mixed dependencies in the rationale rather than declaring the whole document independent or discarding it.
- **Archival clerk / parish / archive overlap:** Sharing the same archive or parish does not automatically make two records dependent; coming from different institutions or forms does not automatically make them independent. Check where the information came from. If origin is unclear, record the uncertainty conservatively instead of claiming independence.
- **An order that cites a list:** A military order can name its source, such as “list, incoming no. 214”. Match the number, office and date on the list itself. Numbers repeat in separate series. If the order copied the family detail, both share one group. If you cannot read the list, claim neither copying nor independence.
- **Composite summaries:** If a single artifact combines multiple independent originals (e.g., a biographical encyclopedia entry), split extracted claims or cite the underlying originals separately rather than stuffing multiple groups into one `independence_group` cell.

## 4. Mapping GPS Conclusion Statuses to Evidence Chains

Continue using the five canonical GPS statuses from [SKILL.md](../SKILL.md):

| Status | Operational requirements |
|---|---|
| **Proven** | Reasonably exhaustive research; complete citations; correlated independent evidence chains (at least two independent `independence_group`s, including at least one direct record with established provenance unless proven via a rigorous indirect proof argument); competing candidates checked and excluded; all material conflicts resolved in writing. |
| **Probable** | Strongest current explanation with meaningful evidence (e.g., a single strong direct record not yet independently corroborated, or correlated indirect evidence with minor remaining gaps or uninspected scans). |
| **Possible** | Plausible working hypothesis supported by leads, single derivative/index hits, oral history, or partial matches needing targeted verification. |
| **Unresolved** | Competing identity candidates remain viable, evidence is dependent/insufficient, or a material conflict cannot yet be settled. |
| **Disproven** | Contradicted by stronger independent evidence or impossible chronology/biology/identity; retain supporting leads alongside the refuting record so the path is not re-searched. |

Do **not** invent numeric "truth percentages" (e.g., "87% sure"). Use qualitative confidence (`low`, `moderate`, `high`) only alongside an explicit written rationale, and never raise confidence merely by counting dependent copies.

## 5. Identity Resolution & Namesake Disambiguation

Keep place and role with the named person at the stated date. A father's residence does not establish a child's birthplace. A spouse in a later census does not establish the other parent of an earlier child. Check the child's own entry.

Quote the recorded nationality under its own label. Leave birthplace and ancestry open without separate evidence. For two places with the same name, retain both with their period districts. Check a parish or district in a dated source before you choose.

Lead a short answer with the difference that matters. Save shared details for the case notes. Distinguish the words you can read from the identity you can establish.

> The two candidates had different fathers, Arun and Ben (your family notes, pp. 2 and 4).
> Your transcript of marriage act 8 gives “J. Lee” clearly but omits the father. Identity remains Unresolved.
> Check the father's name on the marriage application to distinguish the two candidates.

Check who supplied that field before you count the application as independent evidence.

Never merge two records on name, approximate age, or village alone. Compare candidates across a multi-attribute matrix:

| Dimension | What to compare |
|---|---|
| Name & variants | Exact `as_written` forms, scripts, maiden/married names, patronymics |
| Dates / age | Exact vs. approximate vs. calculated ranges; calendar system |
| Place & jurisdiction | Settlement, parish/congregation, district/province at event date |
| Parents | Full names, patronymics, social status/estate, whether living/deceased |
| Spouse & children | Names, birth spacing, marriage sequence (1st/2nd marriage) |
| Occupation / estate | Social status, ascription (*приписка*), trade, landholding |
| Household / address | House/yard number (verify numbering stability first), neighbors |
| Military / migration | Unit, rank, draft office, departure/arrival chain |
| Associates (FAN club) | Witnesses, godparents (*восприемники*), marriage guarantors (*поручители*) |

### Namesake tactics
- **Keep competing candidates split** (`P-0001`, `P-0002`, ...) and investigate distinguishing records in parallel rather than prematurely guessing.
- **Early infant death checks (necronyms):** When two same-name infants appear in the same parish or family, check death registers for the birth year and the following 1–2 years first. A confirmed death before a later event eliminates that candidate (while still requiring positive verification for the surviving candidate). Remember families frequently reused a deceased child's name (*necronym*).
- **Separate identity from kinship:** Confirming that a record belongs to Person X does not automatically make every relationship mentioned in it Proven; conversely, a direct parent-child statement in a record does not prove the named person is *your* Person X rather than a namesake.
- **Compare differences.** Count a patronymic and the father's given name as one clue. A trade or address common to both candidates favors neither. Distinguish birthplace from residence even if they coincide. Predict [which result would favor each person](research-strategy-and-citations.md#4-hypothesis-test).
- **Both signed?** [Compare the signatures](unindexed-scans-and-paleography.md#3-visual-verification-protocol-anti-hallucination-for-handwriting).
- **Check ages across records:** birth years implied by two records more than about 10 years apart usually mean two people ([windows and thresholds](dating-estimation-and-kin-terms.md#3-estimating-a-birth-year)).
- **Record every merge and split rationale** explicitly, including which candidate was ruled out and on which exact distinguishing attribute.

## 6. Edge-by-Edge Kinship Verification

Construct family graphs one edge at a time:

- **Parent–child:** Strong base is a birth/baptism, adoption, or vital record naming both parties; corroborate via marriage, household/confessional list, census, probate, or military/personnel file.
  - Evaluate **each parent separately**. If only the father is established, do **not** attach the child to a family unit with the father's known wife unless her maternity is also evidenced (a child may be from a prior or unregistered union).
  - A patronymic suggests a father's given name as a hypothesis; by itself it does not prove paternity.
- **Spouses:** Strong base is a marriage act, corroborated by children's births, household registers, probate, or death records. Co-residence alone does not prove marriage.
- **Siblings:** Prove shared parent(s) for each sibling individually. Same surname, patronymic, or yard does not prove full siblinghood (half-siblings, cousins, or fostered children often share households).
- **Multi-generation links (e.g., grandparent–grandchild):** Never infer in one jump. Prove each intervening parent–child edge separately.
- **Biological vs. legal vs. household:** Preserve the record's exact category (`biological`, `adoptive`, `guardianship`, `step`, `foster`, `household`). Never silently convert a legal or household tie into a biological one.
  - Record a guardian in that role. Leave both parents unknown unless a source identifies them. Check for an adoption order before you add an adoptive tie.
- **Computing kinship labels for readers:** Calculate cousin/collateral labels strictly by counting parent–child steps from each person to the Most Recent Common Ancestor (MRCA)—never by age or visual chart alignment. Example: 4 steps from each person to a shared great-great-grandparent = **third cousins** (Russian: *четвероюродные брат/сестра*). For unequal generations, state the explicit chain or removal count.
- **Reader-facing connected trees:** When a user asks for a connected family tree, separate unlinked research candidates from proven/attributed family members. Documented internal links inside a candidate family do not prove a bridge to the user's family—never fabricate intermediate generations for connectivity.

### Grade the full path

List the required identities and relationship IDs in order. Preserve the type of each link. Name the least certain step and the record that could settle it.

- Use the weakest supported status as a ceiling, from Proven through Probable to Possible. Assess the full argument before assigning a status.
- Use Unresolved for a missing step, competing identities or a material conflict. Leave the gap visible.
- A Disproven step rules out that path. Evaluate other paths separately.

For example, Ana → Ben is Proven and Ben → Cara is Possible. Ana’s descent from Cara remains at most Possible. Cara’s documented birth can remain Proven. If two people could be Ben, mark the path Unresolved and seek a record that distinguishes them.

## 7. DNA Evidence Protocol

Use DNA only when explicitly provided and authorized by the user.

- **Consent & upload prohibition:** Never upload raw DNA files, segment tables, or match lists to third-party platforms without explicit user approval. Respect platform terms of service (e.g., automated scraping of match cabinets like GEDmatch is prohibited by ToS and risks account termination).
- **Tested person and kit manager:** A match belongs to the person who gave the sample. Put that person in the match row and the manager in a contact field. If the profile does not say who was tested, ask the manager for that person's relation to the family, and ask nothing about living people beyond that.
- **Separate observation from inference:** Record the platform, kit/match internal ID, analysis date/version (if shown), total shared cM, longest segment, segment count, and coordinates where available. The observation *"Platform X reports Match M shares Y cM with Kit K"* is distinct from any inferred genealogical path. A shared-cM figure fits several relationships at once; use the [range table](dating-estimation-and-kin-terms.md#5-shared-cm-and-relationship-ranges) to list them all before choosing.
- **DNA independence groups:**
  - Re-uploading the same raw DNA kit to another site or viewing the same match on two platforms is **one** `independence_group`, not two.
  - Matches with a relative and that relative's descendants sharing the same inherited segment are **dependent** through that segment.
  - A DNA match's attached family tree is `derivative` (`user-tree`); check whether it merely copies an existing documentary source before treating it as independent.
- **Narrowing the MRCA:**
  - Shared surname or geography in a match's tree or a platform's "possible common ancestor" widget is a lead (`Possible`), not proof of a branch or origin.
  - Absence of a match in a full sibling does **not** disprove distant kinship or assign a maternal/paternal side (siblings inherit different DNA segments). Absence of a shared X-chromosome segment likewise does not by itself rule out all paths.
  - Overlapping segment coordinates do not automatically prove identical-by-descent inheritance through one specific ancestor without triangulation and documentary verification.
  - Y-DNA and mtDNA trace only direct patrilineal and direct matrilineal lines; a shared haplogroup alone does not identify a recent common ancestor.
  - **Ethnicity / admixture estimates** depend on reference panels and algorithm versions; never use them to prove an ancestor. Many small shared segments can reflect endogamy, distant population history, or chance rather than a single recent link.
- **Platform UI traps:** When reading match lists manually, verify active tag/shared-match filters (some cabinets update asynchronously after switching filters, or apply Enter-typed text as a place tag rather than a surname filter). Never log an empty filtered view as a negative result until active filters and list refresh are confirmed.

### A match wrote to you

This person wrote first, so a reply is no unsolicited contact.

1. Take the shared cM and who was tested, such as the user or an aunt, from the message or screenshot. Ask the user only for what it lacks.
2. List the relationships that the number allows, from the [range table](dating-estimation-and-kin-terms.md#5-shared-cm-and-relationship-ranges). The number alone fixes none of them.
3. Draft a short reply: the dead ancestors who could be shared, with places and years, and one question, such as the home village of the match's great-grandparents. If nobody knows who was tested, ask that instead.
4. Leave out living relatives, also the one who was tested for the user: no name, age, home or contact. Write “a relative of mine”, and name a side only if you know it. In doubt, a person counts as living. Attach no tree file and no match list.
5. Let the user send it. Tell them what you left out. If the number could point to an unknown parent or half sibling, say so to the user alone, before they reply.

## 8. Conflict Resolution & Reading Corrections

When sources disagree:
1. Log the conflict explicitly as a separate claim or note—never average dates or silently pick the "cleaner" value.
2. Test whether the records actually describe **two different people**.
3. Compare creation time, informant knowledge, originality, and directness.
4. Check calendar shifts, age rounding, indexing/OCR errors, and place renamings. Test whether both values hold at different levels (born in one village and baptized or raised in another; hamlet vs. parish seat; the same place under an earlier and a later jurisdiction). Weigh informant motive: an age shifted for conscription, marriage, or a pension; estate, religion, or ethnicity restated under political pressure or stigma.
5. Search for an independent third record containing a discriminating attribute.
6. **When correcting a prior reading:** Preserve both the old and new readings, the exact line/frame locator, and the basis for correction. Re-evaluate every dependent person, relationship, event, and export—ensure the corrected spelling does not re-enter from an old report as a duplicate person, and re-check searches whose queries relied on the misread name or place.

### Compare conflicting accounts in one note

Check that both accounts concern the same person, event, date system and place. Preserve each version beside its source. Use existing notes or a short comparison like this fictional example.

| Birth year as written | Source and locator | Informant and dependency |
|---|---|---|
| “1874” | Marriage file, act 6, line 8 | Groom, own account |
| “1876” | Death register, act 22, line 4 | Son, basis unknown |

Keep the year Unresolved. Seek the birth entry for each year with both parents and the same address. Explain which result would distinguish a namesake from a reporting error.

### Distinguish a source amendment from a revised reading

For a correction on the record, quote the old and new values with both locators. Give the author, date and authority if known. Identify the exact field and any ambiguity about the correction. Retain the original event date apart from the amendment date.

If a clerk corrected the surname in 1912, revisit dependent searches, claims, estimates and proposed exports. Leave unrelated dates intact. The amendment alone supplies neither an independent chain nor grounds to merge two people.

## 9. Privacy, Living People, and Sensitive Findings

### Data minimization for living and possibly-living people
- Restrict research strictly to family-history scope. **Never** look up current home addresses, phone numbers, personal emails, workplaces, social-media accounts, financial data, or government ID numbers of living people.
- **Minors:** Never perform web tracing on minors; exclude their personal details beyond the minimal kinship link provided by the user if strictly necessary.
- **Unknown living status:** If someone born within the last 110 years has no confirmed death record, treat them as *possibly living* (`living_status: unknown`) and apply living-person safeguards. If the birth year is uncertain, count from the latest possible year. Someone without a birth date counts as possibly living too, unless a source shows the death or an own event over 110 years ago. Before you share a tree, run `gedcom_check.py`: it lists births of the last 110 years and, apart, people [not assessed for privacy](gedcom-tools-catalog.md#order). Before proposing an action that assumes someone is alive (e.g., interviewing them, DNA testing, filing a request in their name), verify `living_status` from existing materials or ask one targeted question.
- **Prohibited sources & methods:** Never use leaked/breached databases, people-finder/doxxing aggregators, compromised accounts, pretexting to enter private groups, or bypassing paywalls, CAPTCHAs, geo-blocks, or rate limits.

### Handling sensitive findings
Topics such as adoption, misattributed parentage/DNA surprises, political repression, criminal convictions, deportation, captivity, ethnic/religious identity, or medical history must be handled with care:
1. Report neutrally and only insofar as directly relevant to the research question.
2. Quote record wording separately from interpretation (e.g., quote an archival "basis for arrest/dekulakization" verbatim as a record statement, never as a judgment of the family).
3. Do not draw psychological, moral, or biological conclusions beyond the source.
4. Do not automatically recommend unsolicited contact with newly discovered living relatives.

### Text for other people
Only the living person can agree to share their details. A request from the user does not replace that.
- **No consent reported:** write only the kinship, such as "a living niece". Leave out the name, birth date, contacts, home, workplace and all details about children. Leave no blanks for them. Outside the text, tell the user what you left out and that the person must agree first.
- **The user says the adult agreed:** share exactly what the person agreed to, with that recipient. Ask for no proof.
- **Children:** a child's agreement does not count. Leave their details out.
- **Dead people:** give names and old addresses as the records do.

### Shareable / Redacted Report Pre-Flight Checklist
Before sharing a report, vault export, or GEDCOM with relatives or third parties:
1. Replace living and possibly-living people (including **informants and correspondents outside the tree**) with a plain kinship label, initials or opaque IDs (`P-xxxx`). Use initials or an ID for people outside the family. Keep only what an adult agreed to share with that recipient, as [above](#text-for-other-people).
2. Unless that consent covers them, strip current contacts and exact modern addresses. Strip document/passport numbers, and sensitive appendices.
3. **Full-text leak scan:** Search the entire shareable output—including prose narratives, interview transcripts, `NOTE` fields, source titles, file/attachment names, image captions, and reconstructed GEDCOM `CONC`/`CONT` lines—for known name variants, maiden names, transliterations, and kinship descriptors that identify redacted individuals, such as "Aunt Maria". A plain label such as "a living aunt" may stay.
4. Inspect included images and attachments for unredacted names, signatures, or modern metadata.
5. Neutralize revealing source titles or filenames (e.g., rename `"Interview with Aunt Maria Ivanova 2026"` to `"Family interview (Informant 1, 2026)"`) while preserving the private mapping in the working project.
6. State plainly in the shared copy that details were redacted for privacy. If updating a previously shared version, compare against the earlier copy and notify the user if a confirmed earlier share contained unredacted data.
