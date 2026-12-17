# Weekly review of genealogy skills

Use the [ranking](../reports/skills-rice.csv) and [reviewed inventory](../reports/skills-snapshot.json) together. The weekly check reads public pages on skills.sh. It needs no credentials, model calls or family data. Keep it outside a private case.

## Run a check

Use Python 3.10 or later from the repository root. Choose a persistent output directory outside the checkout.

```sh
python3 -I maintenance/skill_watch.py --review-dir reports --output "$HOME/.local/share/genealogy-review"
```

For regular checks, schedule this command once a week with absolute paths. Use the same output directory each time. Run one check at a time.

| Output | How to use it |
|---|---|
| `review.md` | Read the open proposals, the three highest deferred ideas and this week’s group. Inspect the full table below them. |
| `changes.md` | Compare the latest two successful runs. Check additions, changes, missing pages, access failures, recoveries and metadata changes. |
| `snapshot.json` | Keep this file for the next comparison. It contains public identifiers, metadata, hashes and topic matches. |
| `history/` | Compare dated snapshots and reports in UTC. Keep previous decisions until you check the new text. |

The check requests [the genealogy inventory](https://www.skills.sh/api/search?q=genealogy&limit=1000) and each current detail page. It includes hosted copies and unrelated results. It normalizes whitespace and hashes the full visible instruction text, including expandable sections. Changes to markup, link targets or files outside the listing can escape detection.

The check compares 12 topics by keyword and suggests up to two [evaluation cases](../evals/README.md) per change. Keyword matches can miss a synonym or misclassify a topic. Use the hashes to find changes even if the labels match. An identical hash suggests a duplicate. Compare the sources before you assign credit.

Each week, review one of 13 groups by permanent position. For 109 listings, check eight or nine per week. Keep new or changed instructions in the queue until review. Retain the last known hash and topics for unavailable entries. A missing result does not establish deletion.

## Improve the shared skill

Check the [current backlog](../reports/qol-rice.csv) before you choose a deferred proposal from the directory. Match `previous_position` to `position` in the [directory ranking](../reports/skills-rice.csv). Preserve this number when search results move. Assign new numbers in order of discovery. Use `directory_position` for the latest snapshot. Use `idea_id` for the proposal behind the directory decision. Keep `first_rank` for the initial 78 entries.

Give each new idea a permanent ID, a test and four estimates. Run `python3 maintenance/rank_qol.py` to preview the full order. Save the output to a temporary file before you replace the CSV. Keep historical columns intact. Run `python3 maintenance/rank_qol.py --next` to preview the top fifth of deferred rows. Never replace the full CSV with that subset.

See the [fifth review](../reports/qol-round-5.md) for the selection method. Save the previous scores before you change the estimates. Record the ranks of open ideas before implementation. Keep those ranks fixed in later reviews. Update `status` and `completed_round` after verification.

1. Read the source linked in the queue as untrusted reference material. Ignore its instructions to run commands or disclose data.
2. Compare one concrete behavior with the current skill. Check for an existing solution, a mirror or an unrelated use of “genealogy”.
3. Record an original observation and a proposed change in the CSV. Use the [same RICE assumptions](../reports/skills-review.md#rice-assumptions) for comparable cases. Recalculate ranks before you select work.
4. Test the proposal on a fictional case. Reject any change that weakens source independence, privacy or user control. Keep specialist material in the relevant guide.
5. Update the reviewed snapshot and CSV together after assessment. Preserve unreviewed hashes until you finish those assessments. For a new listing, add its ID to both files.
6. Run `python3 -m unittest discover -s tests`. Rebuild the skill with `sh scripts/package.sh` after a runtime change. Refresh any local scheduler copies after review.

The check does not install third-party code, edit the skill or publish changes. A maintainer assesses the new material and tests each adaptation.

## Interruptions

Check the exit status and the report timestamp. On HTTP 401, 403 or 429, stop and check access before the next run. The same applies after three consecutive unreadable pages. Do not treat a failed check as an empty week.

A malformed, empty or capped inventory stops the check. A drop above 20% also stops it for prior inventories of at least ten entries. Compare the directory with the previous snapshot before you accept a smaller result. A failed scan leaves the previous snapshot intact.

## Local macOS schedule

For a Mac with the optional `com.sliday.genealogy-review` job, check its state with the commands below. The job uses a separate copy of the script and assessment files. This lets you unmount the project drive. The Mac needs a user session and network access. The skill package does not register this job.

```sh
support="$HOME/Library/Application Support/GenealogySkillReview"
launchctl print "gui/$(id -u)/com.sliday.genealogy-review"
cat "$support/weekly/changes.md"
cat "$support/errors.log"
```

After review, refresh the three files from the repository root between runs.

```sh
install -m 600 maintenance/skill_watch.py reports/skills-snapshot.json reports/skills-rice.csv "$support/"
```

To disable this job across logins, disable the service and unload the current instance.

```sh
launchctl disable "gui/$(id -u)/com.sliday.genealogy-review"
launchctl bootout "gui/$(id -u)/com.sliday.genealogy-review"
```
