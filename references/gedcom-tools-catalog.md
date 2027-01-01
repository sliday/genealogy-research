# GEDCOM jobs: tool, order and limits

> **Stop: gedcom.tools is gone (checked 2027-01-01).** Its addresses open the site of another company, which asks for an account and DNA files. Send neither a person nor a file there.

Do each job with `scripts/gedcom_check.py` or a program on the person's own computer. Work on a copy. **Two records that look alike are only a lead, never a merge.** No tool here proves a family fact: the [enrichment workflow](gedcom-enrichment-workflow.md) says what may enter a tree.

## Privacy gate

A family file can hold living people. [Workflow rule 6](gedcom-enrichment-workflow.md#non-negotiable-rules) applies: what you read or the checker prints enters your context. Read a file that the user gave or named for this task at once. Ask before you open another. Upload the file nowhere without their approval.

## Which tool for which job

[Gramps](https://gramps-project.org/) is free and runs on the person's computer. Its manual describes [import and export](https://www.gramps-project.org/wiki/index.php/Gramps_6.0_Wiki_Manual_-_Manage_Family_Trees) and the [tools](https://www.gramps-project.org/wiki/index.php/Gramps_6.0_Wiki_Manual_-_Tools) named below.

| Job | Use |
|---|---|
| The file does not open, or has broken links | `gedcom_check.py FILE.ged` gives the line. Export again from the program that made the file |
| Wrong letters, such as `MÃ¼ller` | The checker names the lines. Export again as UTF-8 from the program that made the file. If that program is gone or its tree shows the same letters, [repair a copy](#repair-wrong-letters). If Gramps shows wrong letters after an ANSEL import, undo it and choose another character set |
| Impossible dates, loops, duplicates | `gedcom_check.py FILE.ged`. Gramps: Verify the Data, Find Possible Duplicate People |
| How two people are related | `--kinship ID ID` |
| Where a line ends, what to search next | `--list-gaps ID`, then the [source guides](worldwide-sources.md) |
| Which sources the tree cites | `--list-sources` |
| Hide the living, cut a branch | Gramps export: living filter and person filter. The living filter is off at first, and it guesses who lives |
| A picture of the tree | [Family tree pictures](family-tree-pictures.md) |

Gramps writes GEDCOM 5.5.1 and [drops some details](https://www.gramps-project.org/wiki/index.php/Gramps_and_GEDCOM). Keep the original file.

## Repair wrong letters

For a UTF-8 file in which `ü` has become `Ã¼`. It repairs each line that it can read back and leaves the others. It never writes over a file.

```bash
python3 - OLD.ged NEW.ged <<'END'
import sys
def fix(line):
    try:
        return line.encode("cp1252").decode("utf-8")
    except UnicodeError:
        return line
with open(sys.argv[1], encoding="utf-8-sig", newline="") as old, open(sys.argv[2], "x", encoding="utf-8", newline="") as new:
    new.writelines(map(fix, old))
END
```

Then check the new file, compare it with the old one and show the person a few repaired names.

## Order

- **Repair:** open the file, fix the encoding, check it, fix broken links, and only then look for duplicates. With wrong letters, `MÃ¼ller` and `Müller` count as two names and a real duplicate stays hidden. A broken link can make one person look like two.
- **Before you share or upload:** Hide the living on a copy: everyone that `gedcom_check.py` lists as possibly living, with their notes. Keep the ID and the family links, write `1 NAME Living //`, and delete the person's other lines and the events of the couple's family. A surname can point to the living family: leave it out if you can. Run the check on the copy again. Hidden people stay under “Not assessed for privacy” as `Living`. No other living person may remain. Only then cut the branch, and check it too.
- **After each new file,** compare it with the old one:

```bash
python3 scripts/gedcom_check.py NEW.ged --baseline ORIGINAL.ged --json > check.json
```

Read only `summary` and `diff` in that file first, above all `removed_facts`, `id_reused` and `comparison_limits`. Then open the top-level lists one by one ([Phase 8](gedcom-enrichment-workflow.md#phase-8-validate-and-reconcile)).

## Mutation gate

**May be applied without asking** (form only, on a copy): encoding repair and structural fixes that change no link.

**Must stop and show the person:** any merge, any change to a parent, spouse or child link, any deleted record, any rewritten date, and any format conversion that loses data. Show the patch, the evidence and the conflict that stays open.

## Limits to state

- A duplicate list compares names and dates. Identity needs records (Phase 6 of the workflow).
- A clean check, or a high “tree health” score elsewhere, shows form and completeness. The tree can still follow the wrong man.
- A program's advice or hint is a lead under [workflow rule 1](gedcom-enrichment-workflow.md#non-negotiable-rules).
- Give the line and record of each finding, and the number of findings that you left out.
