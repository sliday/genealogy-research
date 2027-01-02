"""Keep the guide rules of the eighth review in step with the tools."""
import io
import json
import re
import shlex
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import evidence_audit, gedcom_check, scan_montage

ROOT = Path(__file__).resolve().parents[1]

PERSON = ("0 HEAD\n1 GEDC\n2 VERS 5.5.1\n2 FORM LINEAGE-LINKED\n1 CHAR UTF-8\n1 SOUR T\n1 SUBM @U@\n"
          "0 @U@ SUBM\n1 NAME T\n0 @I@ INDI\n1 NAME Ada /Mill/\n1 BIRT\n2 DATE 1 JAN 1920\n")
DEATH = "1 DEAT\n2 DATE 1 JAN 1990\n"


def guide(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def run(module, argv: list[str]) -> str:
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(io.StringIO()):
        try:
            module.main(argv)
        except SystemExit:
            pass
    return out.getvalue()


class TestGuides(unittest.TestCase):
    def folder(self) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return Path(temp.name).resolve()

    def test_final_comparison_uses_the_wide_privacy_window(self):
        """Q707: the documented command must show a person of about 106 whose death the edit removed."""
        text = guide("references/gedcom-enrichment-workflow.md")
        command = next(line for line in text.splitlines() if "NEW.ged --baseline ORIGINAL.ged" in line)
        self.assertNotIn("--privacy-years", command)
        self.assertRegex(text, r"[Ll]eave out `--case-dir")
        self.assertIn("- `new_uncited`:", text)
        folder = self.folder()
        old, new = folder / "old.ged", folder / "new.ged"
        old.write_text(PERSON + DEATH + "0 TRLR\n", encoding="utf-8")
        new.write_text(PERSON + "0 TRLR\n", encoding="utf-8")
        argv = shlex.split(command.replace("--case-dir CASE_DIR", ""))[2:]
        argv = [{"NEW.ged": str(new), "ORIGINAL.ged": str(old)}.get(a, a) for a in argv]
        diff = json.loads(run(gedcom_check, argv + ["--json"]))["diff"]
        self.assertTrue(diff["new_privacy_review"])
        self.assertIn("new_uncited", diff)

    def test_web_tools_output_gets_compared(self):
        """Q708"""
        text = guide("references/gedcom-tools-catalog.md")
        self.assertIn("scripts/gedcom_check.py NEW.ged --baseline ORIGINAL.ged", text)
        free = text.split("**May be applied without asking**")[1].split("**Must stop")[0]
        stop = text.split("**Must stop")[1].split("\n\n")[0]
        self.assertNotIn("format conversion", free)
        self.assertIn("conversion", stop)

    def test_calendar_comes_from_the_register(self):
        """Q761"""
        text = guide("references/common-pitfalls.md")
        self.assertNotRegex(text, r"(?m)^- Church records in Russian Empire: Julian dates$")
        self.assertNotRegex(text, r"(?m)^- Civil records in Austrian Empire: Gregorian dates$")
        self.assertIn("ex-ussr-sources-and-regions.md", text.split("### Julian vs. Gregorian")[1].split("###")[0])

    def test_matricula_needs_the_user(self):
        """Q762: the site's terms ban agents, so each table row that sends you there says who opens it."""
        rows = [(path.name, line) for path in sorted((ROOT / "references").glob("*.md"))
                for line in path.read_text(encoding="utf-8").splitlines()
                if line.startswith("|") and re.search(r"[Mm]atricula", line)
                and "museudaimigracao" not in line]
        self.assertGreater(len(rows), 6)
        for name, line in rows:
            self.assertIn("ask the user to open", line, name)

    def test_register_values_match_the_tools(self):
        """Q757"""
        text = guide("references/vault-templates.md")

        def values(column: str) -> set[str]:
            line = next(row for row in text.splitlines() if row.startswith(f"- `{column}`"))
            return set(re.findall(r"`([^`]+)`", line.split(":", 1)[1].split(". ")[0]))

        self.assertEqual(values("confidence"), evidence_audit.VALID_CONFIDENCE - {""})
        self.assertEqual(values("living_status"), {"living", "deceased", "unknown"})
        self.assertTrue({"birth", "death"} <= values("event_type"))

        def row(rid: str, kind: str, status: str) -> dict[str, str]:
            return {"relationship_id": rid, "person_a_id": "P-0001", "person_b_id": "P-0002",
                    "relationship_type": kind, "status": status}

        # The audit compares two rows only when it knows their type.
        for kind in values("relationship_type"):
            rows = [row("R-0001", kind, "Probable"), row("R-0002", kind, "Disproven")]
            self.assertTrue(evidence_audit.relationship_warnings(rows, {"P-0001", "P-0002"}), kind)

    def test_person_template_has_living_status(self):
        """Q736"""
        block = guide("references/vault-templates.md").split("## Person File Template")[1].split("```")[1]
        self.assertRegex(block, r"(?m)^living_status: \w+ +# living \| deceased \| unknown$")

    def test_report_template_keeps_english_grades(self):
        """Q664"""
        note = guide("assets/final-report.template.md").split("-->")[0]
        self.assertIn("in English", note)
        for grade in evidence_audit.GPS_STATUSES:
            self.assertIn(grade.capitalize(), note)

    def test_tree_guide_names_the_real_date_checks(self):
        """Q672: run the checks that the guide says exist."""
        text = guide("references/dating-estimation-and-kin-terms.md")
        self.assertNotIn("not ages, so apply these", text)
        for phrase in ("Death before birth", "after the mother's death", "after the father's death"):
            self.assertIn(phrase, text)
        path = self.folder() / "a.ged"
        path.write_text(
            PERSON + "1 DEAT\n2 DATE 1 JAN 1910\n1 FAMS @F@\n1 SEX F\n0 @C@ INDI\n1 NAME Bo /Mill/\n1 BIRT\n2 DATE 1 JAN 1915\n"
            "1 FAMC @F@\n0 @F@ FAM\n1 WIFE @I@\n1 CHIL @C@\n0 TRLR\n", encoding="utf-8")
        found = " ".join(json.loads(run(gedcom_check, [str(path), "--json"]))["chronology_warnings"])
        for phrase in ("death before birth", "after the death of mother", "born before parent"):
            self.assertIn(phrase, found)

    def test_iiif_guide_warns_about_rotation(self):
        """Q685: IIIF turns clockwise, and the local tools turn counterclockwise."""
        line = next(x for x in guide("references/iiif-views.md").splitlines() if "counterclockwise" in x)
        self.assertRegex(line, r"IIIF[^.]*\bclockwise")
        self.assertIn("--rotate", line)
        self.assertRegex(" ".join(run(scan_montage, ["--help"]).split()), "positive value turns the scan counterclockwise")

    def test_small_rules_are_present(self):
        """Q244, Q385, Q386, Q467, Q478, Q479"""
        for name, pattern in (
            ("references/research-strategy-and-citations.md", r"reverse side.*margin.*before you pay"),
            ("references/unindexed-scans-and-paleography.md", r"crossed-out name.*own bracket"),
            ("references/evidence-and-identity-protocol.md", r"rejected match.*private notes.*descendant list"),
            ("references/gedcom-enrichment-workflow.md", r"read the current entry.*newer correction"),
            ("references/evidence-and-identity-protocol.md", r"question and the evidence.*before.*draft verdict"),
            ("references/archive-requests-interviews-photos.md", r"declin.*“declined to answer”"),
        ):
            self.assertTrue(any(re.search(pattern, line) for line in guide(name).splitlines()), (name, pattern))


if __name__ == "__main__":
    unittest.main()
