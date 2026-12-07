# Research Strategy, Stalled Lines, Citations, and Proof Write-Ups

Reviewed: 2026-12-07. Companion to [SKILL.md](../SKILL.md) and [evidence-and-identity-protocol.md](evidence-and-identity-protocol.md).

Use this guide when opening a new research question, when a line stalls after the obvious sources are spent, when writing a citation, or when writing up a conclusion.

## 1. Research Plan

Write the plan into the `vault/Research/` note or `PROCESS.md` before the first search of a new question. The plan runs inside the autonomous loop: it does not wait for user approval, and it changes as findings arrive.

1. **Objective:** one sentence naming the person, the fact sought, the place, and the period (*"Who were the parents of X, married 1874 in parish Y?"*).
2. **Questions:** 3–7 narrow questions, each answerable by a record. Keep identity questions (*"is this the same Ivan?"*) apart from kinship questions (*"who was his father?"*).
3. **Known and unknown:** established claims with GPS status and artifact IDs, the gaps, and sources already searched with their coverage.
4. **Expected record types** for that jurisdiction in the event year, and which institution created each (state, church, estate owner, military, court, municipality). Note known losses (fire, war, evacuation, transfer) before reading silence as absence.
5. **Order:** rank searches by expected evidentiary value against effort, cost, and access. An original register image ranks above one more index site.
6. **Proof target:** state up front which independent chains would make the conclusion `Proven`, and which finding would disprove it.
7. **Next actions:** 5–10 concrete steps, each with source, interface, and parameters.

Keep about three questions active at once and park the rest. A question waiting on the user (login, fee, a relative's answer) is parked with the blocker named; do not log further searches against it until the blocker clears.

## 2. Reasonably Exhaustive Research: Stop Test

Answer these before tagging a conclusion `Proven`:

- Is every record type that should name this person in this place and period either searched or logged as lost, closed, or not online?
- Were original images read wherever they exist, beyond their indexes?
- Do the supporting records come from at least two record types made by different creators?
- Were family, associates, and neighbors checked (section 3)?
- Does each negative search carry its coverage?
- Could a specific unsearched source overturn the conclusion? If yes, the status stays `Probable` and that source goes into the next steps.

Exhaustive does not mean every source in existence. List sources unlikely to hold the person, or closed with no lawful access, as limits.

## 3. Stalled-Line Playbook

Work down the list; cheaper steps come first.

1. **Re-read what you hold.** Witnesses, godparents, sureties, marginal notes, house numbers, *"son of the late"*, widow status, estate, occupation. Check earlier readings against the scan again.
2. **Build a dated timeline** of every claim for the person and household. Look for long gaps, overlaps that cannot belong to one person (two namesakes merged), and unexplained changes of place.
3. **Follow family, associates, and neighbors (FAN).** Trace the people who recur around the subject: godparents, witnesses, sureties, co-signers, heirs, adjoining landholders, fellow recruits, travel companions. Their records often name the origin village or a relationship the subject's own records omit. Repeated witnesses across several acts mark a kin cluster.
4. **Work collateral lines.** A sibling's marriage or death record may name the parents or birthplace when the ancestor's own does not. Check siblings born after a record reform, siblings who emigrated, second marriages, and the spouse's family.
5. **Widen the place.** Neighboring parishes, mother and filial churches, both sides of a border, predecessor and successor jurisdictions, the same landowner's other villages, garrison towns. Children's birthplaces map a family's movement; search origin, destination, and points between. A marriage was most often recorded in the bride's parish, so start there. Search the birth of every child: one of the acts may name a grandparent, an origin village, or a godparent of the same surname.
6. **Widen the time.** Ages drift by several years between records. Allow for delayed registration, remarriage, and an event falling in the year before or after the expected one.
7. **Change the record type.** Land, tax, and household lists; court and notarial files; inheritance and guardianship; conscription lists; school, guild, and employer records; newspapers; cemeteries; emigration records at both the departure and arrival ends.
8. **Change the name form.** See [naming-conventions.md](naming-conventions.md).
9. **Escalate.** Authorized DNA ([evidence protocol §7](evidence-and-identity-protocol.md#7-dna-evidence-protocol)), an archive request, or a local researcher ([archive-requests-interviews-photos.md](archive-requests-interviews-photos.md)).

Do not repeat a search that already returned nothing with the same parameters, and do not fill the gap with a guessed parent.

## 4. Hypothesis Test

1. State the hypothesis as one claim (*"Jan, born c. 1848, was the son of Mateusz of Dołubowo"*).
2. List the records that must exist if it is true, and the findings that would contradict it.
3. Search for the contradicting evidence first: an earlier death of the candidate, a second namesake in the parish, a will or household list that omits the child.
4. Log the outcome as a claim with status `Possible`, `Probable`, or `Disproven`, and keep the refuting record with it.

## 5. Citations

Keep three forms per source. The Document note or artifact register row holds the **full reference**. Reports cite the artifact ID with a **short form** after the first mention. The report's artifact summary serves as the **source list**.

### Layers

Write a full reference in layers, separated by semicolons:

1. **The record:** creator (parish, registry office, court, unit), register type, volume or year, folio or page, act number, and the entry (person, event, date as written).
2. **What you viewed:** `digital image`, `index entry`, `transcription`, `official extract`, or `original at the archive`; the site or repository; a stable URL or record ID; the access date; the image or frame number.
3. **`citing`:** the archive reference the provider gives for the original.

### Rules

- **Cite what you consulted.** An index hit is cited as an index entry that cites the register. Never cite a register as read when only its index was seen; add *"original image not viewed"*.
- **Keep the archive's own reference form and order** (`ф. / оп. / д. / л.`, `zespół / sygnatura`, `Bestand / Signatur`). Do not translate call numbers.
- **Keep numbering systems apart:** folio with recto/verso, printed page, act number, image or frame number.
- **A URL alone is not a citation.** Prefer a stable record ID, ARK, or permalink over a search-results URL.
- **Privately held items:** describe the item, the holder (initials or an opaque ID for a living person), the town, and the year seen. Leave out home addresses.
- **Interviews:** informant, interviewer, date, medium, and who holds the recording or notes.

### Templates

Register image viewed online:

```
[Parish or office, place], [register type], [year or volume], [folio/page], act [no.],
[event] of [name as written], [date as written]; digital image, [site] ([stable URL] :
accessed [date]), image [n]; citing [archive], [reference in native form].
```

Index entry only:

```
"[Database or collection title]," index entry for [name], [event, year, place],
[site] ([URL] : accessed [date]); citing [register reference as the index gives it].
Original image not viewed.
```

Short form: `[Parish] [register type] [year], act [no.], [name].`

Source list entry: `[Jurisdiction]. [Creator]. [Record series], [years]. [Archive, reference]. Digital images, [site].`

## 6. Proof Write-Up

Scale the write-up to the difficulty of the question:

- **Direct, unconflicted evidence:** one sentence with its citations.
- **Several sources or a minor conflict:** a short paragraph.
- **Indirect or conflicting evidence:** a full argument.

Order of a full argument:

1. The conclusion and its GPS status.
2. The strongest evidence first, each item with its source, information, and evidence class and its `independence_group`.
3. Every conflict, and the reason one reading stands.
4. Limits: sources lost, closed, or unread.
5. The specific record that would raise or lower the status.

Weigh by informant, timing, and independence. Three records that repeat one informant's statement count once. Do not assign percentage weights.

---

Sections 1–3 and 5 draw on ideas from [emaynard/claude-family-history-research-skill](https://github.com/emaynard/claude-family-history-research-skill) (MIT License), reworked for multi-country research.
