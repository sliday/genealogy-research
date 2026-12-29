# Maintenance

## Test a change to the skill

1. Write the eval case first, with fictional people. Run it on the current skill. If it passes, leave the skill alone.
2. Make the smallest change that fixes the case.
3. Run `python3 -m unittest discover -s tests`.
4. [Compare the versions](../evals/README.md#compare-two-versions) on all cases. Merge only if something improves and nothing gets worse. Tools, bug fixes and checked source links need their own tests.
5. Rebuild the package with `sh scripts/package.sh`.

## Rank ideas

The [backlog](../reports/qol-rice.csv) holds 1,652 ideas from seventeen reviews. The [ranking review](../reports/qol-ranking-review.md) explains the method.

1. Test each new idea on the current skill. For a guide, add a case to [qol-cases.json](../reports/qol-cases.json) and run `python3 maintenance/try_ideas.py --out DIR --only ID`. For a script, run the acceptance case. Write `reproduced`, `passes` or `rated` in the `evidence` column.
2. Ask at least two raters from different model families for the four factors. Hide the old scores. Add each answer to [qol-ratings.csv](../reports/qol-ratings.csv). Copy the result of `combine()` to the backlog. A test overrides the confidence.
3. Run `python3 maintenance/rank_qol.py --close`. Give the listed ideas one more rater.
4. Run `python3 maintenance/rank_qol.py` to preview the full order. Save it to a temporary file before you replace the CSV. `--next` shows the top fifth of deferred rows. Never replace the full CSV with that subset.

Keep the historical columns. Update `status` and `completed_round` after verification. Use the status `covered` for an idea that the current skill already solves.
