"""Run the examples in the guides and keep their rules in step, for the seventh review."""
import io
import json
import re
import shlex
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import evidence_audit, gedcom_check, htr_search, register_search, scan_montage

ROOT = Path(__file__).resolve().parents[1]


def guide(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


class TestGuides(unittest.TestCase):
    def folder(self) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return Path(temp.name).resolve()

    def test_vault_examples_keep_the_proof_rule(self):
        """Q642: one act is one chain, so an example with one act is not Proven."""
        text = guide("references/vault-templates.md")
        rows = [line for line in text.splitlines() if re.search(r"\|\s*Proven\s*\|", line)]
        self.assertTrue(rows)
        for row in rows:
            self.assertRegex(row, r"\S \+ \S.*independent|Definition|Meaning", row)
        self.assertNotIn("evidence_level: proven", text)

    def test_index_miss_is_not_negative_evidence(self):
        """Q643"""
        for line in guide("references/vault-templates.md").splitlines():
            if "eneteka" in line and "0 results" in line:
                self.assertNotRegex(line, r"0 results — negative evidence")

    def test_familysearch_example_imports(self):
        """Q665"""
        block = re.search(r"```json\n(.*?)```", guide("references/familysearch-and-mcp.md"), re.S)[1]
        case, lead = self.folder() / "case", self.folder() / "fragment.json"
        lead.write_text(block, encoding="utf-8")
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(evidence_audit.init_case(case), 0)
            code = register_search.main(["--case-dir", str(case), "--input", str(lead), "--research-goal", "Test"])
        self.assertIn(code, (0, None), out.getvalue())
        rows = (case / "artifact-register.csv").read_text(encoding="utf-8")
        self.assertIn(json.loads(block)["candidates"][0]["record"]["browser_url"], rows)

    def test_montage_command_parses_as_written(self):
        """Q686"""
        for block in re.findall(r"```bash\n(.*?)```", guide("references/unindexed-scans-and-paleography.md"), re.S):
            for line in block.splitlines():
                if "scan_montage.py" in line:
                    self.assertNotRegex(line, r"[\[\]]")
                    folder = self.folder()
                    words = shlex.split(line)[2:]
                    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
                        scan_montage.main([str(folder / w) if w.endswith("/") else w for w in words])
                    self.assertNotIn("unrecognized", err.getvalue())

    def test_guides_name_real_options_and_fields(self):
        """Q621, Q622, Q671, Q687"""
        tree = guide("references/gedcom-enrichment-workflow.md")
        self.assertRegex(tree, r"1 REFN P-0001")
        for word in ("--case-dir", "--baseline", "last 110 years", "removed_facts", "id_reused",
                     "new_privacy_review", "privacy_not_assessed"):
            self.assertIn(word, tree)
        source = Path(gedcom_check.__file__).read_text(encoding="utf-8")
        for word in ("removed_facts", "id_reused", "new_privacy_review", "privacy_not_assessed", "--privacy-years"):
            self.assertIn(word, source)
        scans, source = guide("references/unindexed-scans-and-paleography.md"), Path(htr_search.__file__).read_text(encoding="utf-8")
        for word in ("--recursive", "unsearched_folders", "skipped_files"):
            self.assertIn(word, scans)
            self.assertIn(word, source)
        self.assertEqual(gedcom_check.SHARING_YEARS, 110)
        self.assertIn("last 110 years", guide("references/evidence-and-identity-protocol.md"))

    def test_refn_example_joins_the_register(self):
        """Q621"""
        folder = self.folder()
        example = re.search(r"```gedcom\n(0 @I1@ INDI\n.*?)```", guide("references/gedcom-enrichment-workflow.md"), re.S)[1]
        (folder / "t.ged").write_text(f"0 HEAD\n1 GEDC\n2 VERS 5.5.1\n{example}0 TRLR\n", encoding="utf-8")
        with redirect_stdout(io.StringIO()):
            evidence_audit.init_case(folder / "case")
        with (folder / "case/person-register.csv").open("a", encoding="utf-8") as out:
            out.write("P-0001" + "," * (len(evidence_audit.REGISTER_SCHEMAS["person-register.csv"]) - 1) + "\n")
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gedcom_check.main([str(folder / "t.ged"), "--case-dir", str(folder / "case")]), 0)
        self.assertNotIn("skipped", out.getvalue())

    def test_one_rule_for_rival_readings(self):
        """Q667"""
        for name in ("SKILL.md", "references/common-pitfalls.md"):
            line = next(x for x in guide(name).splitlines() if "reading" in x and "Possible" in x)
            self.assertIn("Unresolved", line)

    def test_dna_upload_asks_for_consent(self):
        """Q670"""
        line = next(x for x in guide("references/worldwide-sources.md").splitlines() if "raw DNA" in x)
        self.assertRegex(line, r"(?i)tested person agree")

    def test_julian_example(self):
        """Q669: 20 January 1900 Julian is 1 February, still 12 days apart."""
        text = guide("references/common-pitfalls.md")
        self.assertRegex(text, r"\+12.*1 March 1800")
        self.assertRegex(text, r"20 January 1900.*1 February 1900")


if __name__ == "__main__":
    unittest.main()
