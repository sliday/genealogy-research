"""Audit synthetic registers, linked evidence and Markdown status columns."""
import csv
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import evidence_audit as audit


class TestEvidenceLinks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.case = Path(folder.name)
        self.people = [{"person_id": "P-1"}, {"person_id": "P-2"}]
        self.artifacts = [
            dict(artifact_id="A-1", independence_group="book", sha256="ab" * 32,
                 directness="direct", originality="original", provenance_level="verified",
                 archival_reference="Private folio"),
            dict(artifact_id="A-2", independence_group="index", sha256="AB" * 32),
        ]
        self.claim = dict(claim_id="C-1", artifact_ids="A-1", status="Possible")
        self.tie = dict(relationship_id="R-1", person_a_id="P-1", person_b_id="P-2",
                        relationship_type="parent-of", claim_ids="C-1", status="Probable")
        self.searches = [dict(search_id="S-1", target_person_ids="P-1;P-2", query="Private query", result_status="partial")]

    def check_case(self):
        entries = {
            "person-register.csv": self.people, "artifact-register.csv": self.artifacts,
            "claims-register.csv": [self.claim], "relationship-register.csv": [self.tie],
            "search-log.csv": self.searches,
        }
        for name, rows in entries.items():
            with (self.case / name).open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=audit.REGISTER_SCHEMAS[name])
                writer.writeheader()
                writer.writerows(rows)
        result = audit.audit_case(self.case)
        diagnostics = str(result["errors"] + result["warnings"])
        self.assertNotIn("Private", diagnostics)
        self.assertNotIn("ab" * 32, diagnostics.casefold())
        return result["errors"], result["warnings"]

    def test_hash_review_on_claim_and_inherited_relationship_support(self):
        self.claim.update(artifact_ids="A-1;A-2", status="Proven", rationale="Check both entries")
        self.tie.update(status="Proven", supporting_artifact_ids="A-1", rationale="Compare entries")
        errors, warnings = self.check_case()
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 2)
        for owner, warning in zip(("C-1", "R-1"), warnings):
            self.assertIn(owner, warning)
            self.assertIn("A-1, A-2", warning)
            self.assertIn("SHA-256", warning)
            self.assertIn("composite", warning)
        with redirect_stdout(io.StringIO()):
            args = ["--case-dir", str(self.case)]
            self.assertEqual(audit.main(args), 0)
            self.assertEqual(audit.main([*args, "--strict"]), 1)

    def test_hash_review_needs_cited_distinct_groups_and_a_full_match(self):
        self.tie.update(status="Proven", supporting_artifact_ids="A-2", rationale="Compare entries")
        self.assertIn("SHA-256", self.check_case()[1][0])
        for digest in ("", "ba" * 32):
            with self.subTest(digest=digest):
                self.artifacts[1]["sha256"] = digest
                self.assertEqual(self.check_case(), ([], []))
        self.artifacts[1].update(sha256="AB" * 32, independence_group="BOOK")
        warnings = self.check_case()[1]
        self.assertEqual(len(warnings), 1)
        self.assertIn("fewer than 2", warnings[0])

    def test_conflicting_support_direct_and_across_claims(self):
        self.tie.update(contradicting_artifact_ids="A-1", rationale="The margin disputes the main entry.")
        errors, warnings = self.check_case()
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("R-1", warnings[0])
        self.assertIn("A-1", warnings[0])
        self.claim.update(contradicting_artifact_ids="A-1")
        warnings = self.check_case()[1]
        self.assertEqual(len(warnings), 2)
        self.assertIn("C-1", warnings[0])

    def test_probable_needs_support_but_linked_artifacts_count(self):
        self.assertEqual(self.check_case(), ([], []))
        self.claim.update(artifact_ids="")
        self.assertIn("supporting_artifact_ids", self.check_case()[1][0])
        self.tie.update(supporting_artifact_ids="A-2")
        self.assertEqual(self.check_case(), ([], []))

    def test_self_link_and_dangling_person_or_search_references(self):
        self.people[0]["source_artifact_ids"] = "A-1,A-99"
        self.tie.update(person_b_id="P-1")
        self.searches[0].update(target_person_ids="P-1;P-99")
        errors, warnings = self.check_case()
        self.assertEqual(warnings, [])
        self.assertEqual(len(errors), 3)
        self.assertRegex(errors[0], "P-1.*source_artifact_ids.*A-99")
        self.assertRegex(errors[1], "R-1.*person_a_id.*person_b_id")
        self.assertRegex(errors[2], "S-1.*target_person_ids.*P-99")

    def test_distinct_nonblank_search_ids(self):
        self.searches.extend([dict(search_id=" S-1 ", result_status="partial"), dict(search_id=" ")])
        errors, warnings = self.check_case()
        self.assertEqual(warnings, [])
        self.assertEqual(len(errors), 2)
        self.assertIn("S-1", errors[0])
        self.assertIn("blank search_id", errors[1])


class TestReportTable(unittest.TestCase):
    def test_explicit_status_beats_other_grades_and_resets_after_table(self):
        text = (
            "| Claim ID | Claim | **Status** | Rationale |\n"
            "|---|---|---|---|\n"
            "| C-1 | Birth \\| baptism | **Proven** | Possible |\n"
            "| C-1 | Death \\| burial | Possible | Proven |\n\n"
            "Status | Relationship ID | Notes\n"
            "--- | --- | ---\n"
            "Private wording | R-1 | Possible\n"
            "Possible | R-1 | Disproven\n\n"
            "| R-1 | Unresolved |"
        )
        errors, _ = audit.audit_markdown_report(text, {}, {"C-1": "Possible", "R-1": "Possible"})
        self.assertEqual(len(errors), 3)
        self.assertIn("md:3: C-1", errors[0])
        self.assertIn("md:8: R-1", errors[1])
        self.assertIn("md:11: R-1", errors[2])
        self.assertNotIn("Private", str(errors))
