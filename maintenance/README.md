# Maintenance

## Test a change to the skill

1. Write the eval case first, with fictional people. Run it on the current skill. If it passes, leave the skill alone.
2. Make the smallest change that fixes the case.
3. Run `python3 -m unittest discover -s tests`.
4. [Compare the versions](../evals/README.md#compare-two-versions) on all cases. Merge only if something improves and nothing gets worse. Tools, bug fixes and checked source links need their own tests.
5. Rebuild the package with `sh scripts/package.sh`.

## Rank ideas

The [backlog](../reports/qol-rice.csv) holds 700 ideas from seven reviews. See the [seventh review](../reports/qol-round-7.md) for the method.

Run `python3 maintenance/rank_qol.py` to preview the full order. Save the output to a temporary file before you replace the CSV. Run `python3 maintenance/rank_qol.py --next` to preview the top fifth of deferred rows. Never replace the full CSV with that subset. Keep the historical columns. Update `status` and `completed_round` after verification. Use the status `covered` for an idea that the current code already solves.
