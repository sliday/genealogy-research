# Change an Online Tree in the Browser

Reviewed: 2026-12-29. Use this guide when the user asks you to change a tree on a site such as Ancestry, MyHeritage or Geneanet, or to add register images to it. For a GEDCOM file on the computer, use the [GEDCOM workflow](gedcom-enrichment-workflow.md). For the shared FamilySearch tree, read its [guide](familysearch-and-mcp.md) too.

A change on a site is live at once, and there may be no undo.

## Before the first change

1. **Name the tree.** Write down its title and link. A user can have several trees with the same people.
2. **Check the role of the user:** owner, editor or guest. In the tree of another person, ask the owner first.
3. **Check who can see it.** Treat a public or shared tree as published.
4. **Read the current terms of the site** with the user: may an agent click for a member, and what may a member upload? If the terms forbid it or leave doubt, prepare the table below and let the user click.
5. **Work only in the user's own session and tree.** The user signs in. Do not collect profiles of other members. Stop at a block, a CAPTCHA or a warning about automated use.
6. **Make a backup.** Export the GEDCOM file and save it with the tree name and the date. Open it and check that it holds the people whom you will change. An export can lack pictures, stories and comments. List or copy these from each profile that will change. For one changed date on a profile without media, the export is enough.

**Not checked for this guide:** the terms of Ancestry on agents and on uploads, and what its export leaves out. Read its terms and help pages on the day you start.

## Get approval for each batch

Show the user the planned rows and wait for a yes. A yes covers these rows only. A new row, a merge, a deletion or an upload needs its own yes. Put no more people in a batch than the user can check in one sitting.

| Time | Profile link | Field | Old value | New value | Source | State |
|---|---|---|---|---|---|---|
| 29 Dec 2026, 14:05 | (link to Rosa Mill) | Birth date | 1871 | 3 Apr 1872 | Mill parish, baptisms 1872, act 42 | read back |
| | (link to Rosa Mill) | Mother | none | Ada Roe | same act | approved 29 Dec 2026 |
| | (link to Rosa Mill) | Death place | none | Vale | Vale burials 1930, act 7 | planned |

Copy the old value and the link before you change anything. An empty field gets “none”. Fill in `Time` with the date when you save the change, and leave it empty in a planned row. The states are `planned`, `approved DATE`, `refused`, `saved` and `read back`. Set `approved DATE` after the yes. In a later session, do approved rows without a second question and show the `planned` rows for a yes. If the new value changes, set the row back to `planned`. Mark a row that the user refuses `refused`, and do not propose it again without new evidence. Keep the table in `online-changes.md` in the case folder, and write the new state there after each row. Reading alone needs no table and no file.

## Change one person at a time

- Do one profile first and show it to the user. Then do the rest of the batch.
- Read the profile again before you write. If a value differs from the old value in the table, stop and show both.
- Search the tree for the person before you add one. Show possible matches to the user.
- Do not accept a hint as a whole. A hint can bring wrong parents, dates and living relatives with it. Enter the facts that the record supports.
- Save, load the profile again and compare it with the table. Then set the state to `read back`.
- In a new session, open `online-changes.md` first. After a timeout, an error or a new session, read the profile before you repeat a row. The first try may have worked, and a second one adds the same child twice.
- **After each added child, check both parents.** If a parent has several partners, choose the other parent on purpose, or leave that parent unknown. A site may offer the current partner. Then read the profile of the child and of each half-sibling. A family with one couple needs only the normal check.
- **To correct a wrong link, remove the relationship and keep the person.** Deleting a person needs its own approval and a copy of their sources and media.

## Living people

Do not add or change a living person, or a person who may be living, without that person's consent. The user's request is not that consent. For a child, ask a parent. Follow the [privacy rules](evidence-and-identity-protocol.md#9-privacy-living-people-and-sensitive-findings). Check that the site marks these people as living, and look at the profile as a visitor sees it. Never mark a living person as dead to get past a required field.

## Upload a register image

The approval of the user is not the permission of the archive. Find the rule of the archive that holds the book, and write it down when you download the image. The file itself often does not hold it.

| Holder | Rule | What to do |
|---|---|---|
| Portugal: Torre do Tombo and the district archives in Digitarq (such as Viana do Castelo, Porto, Vila Real, Bragança, Aveiro, Viseu) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), as the [archive network](https://dglab.gov.pt/area-arquivos/) states and the viewer shows (checked 2026-12-29) | Upload with the archive, reference code, license name and link, and a note of any change such as a crop. A changed copy keeps the same license |
| Portugal: district archive of Braga (University of Minho) | [No publication without written permission](http://www.adb.uminho.pt/disclaimer_pt-PT.htm) (checked 2026-12-29) | Cite and link. Upload only with the written permission in the case folder |
| Any other archive, or no rule found | Unknown | Ask the archive first. Until it answers, cite and link |

We did not check whether the upload terms of Ancestry fit the share-alike part of CC BY-SA. Tell the user, and use a link if in doubt. For a copy that an archive made to order, follow the terms of that order.

An image alone is no source. Enter the citation too, as in [Image on an online tree](research-strategy-and-citations.md#image-on-an-online-tree). Attach it to the fact that it supports. Upload the image once and link it to each person in the entry. A newer page can name living people in its margin or in the next entry. Leave such a page out.

## After the last change

Export the tree again and compare it with the backup:

```sh
python3 scripts/gedcom_check.py AFTER.ged --baseline BEFORE.ged
```

Read the part “Diff vs baseline”. Tell the user each change that is not in your table, in a plain sentence with the name, the old value and the new value, such as “Rosa Mill's birthplace changed from Mill to Vale”.

Start with “Added records” and “New people for privacy review”. Then look at removed records, replaced names, added, replaced or removed facts and citations, and replaced dates and places. Look at sources and facts lost with removed records too, at new family links, and at “New reciprocity issues”, which are links that no longer match on both sides. For “People no longer under privacy review”, check that each of them may be shown. Check “Replaced sex, register IDs, privacy marks and associates” too, above all a changed privacy mark. If a list ends with “... more”, add `--json` for the full list. [Phase 8](gedcom-enrichment-workflow.md#phase-8-validate-and-reconcile) of the GEDCOM workflow explains the lists.

If “Limits of this comparison” (`comparison_limits` in JSON) says that the program renumbered the tree, the lists by ID are not reliable. Then compare the changed people by name. The comparison does not cover pictures, stories and comments: open these profiles and check them against your list from the start. If the user cannot export, read back each row of the table.

Give the user the table, both exports and the rows that you did not finish.
