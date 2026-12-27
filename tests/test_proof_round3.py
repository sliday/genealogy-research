"""Audit fictional registers and distinguish current grades from earlier decisions."""
import csv
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import evidence_audit as audit


class TestRegisterIntegrity(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.case = Path(folder.name)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(audit.init_case(self.case), 0)

    def write(self, name, *rows):
        with (self.case / name).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=audit.REGISTER_SCHEMAS[name])
            writer.writeheader()
            writer.writerows(rows)

    def check_case(self):
        result = audit.audit_case(self.case)
        messages = result["errors"] + result["warnings"]
        self.assertNotIn("Private", str(messages))
        return result["errors"], result["warnings"]

    def test_strict_csv_preserves_valid_multiline_notes(self):
        path = self.case / "person-register.csv"
        path.write_text('person_id,notes\nP-1,"Private note\nP-2,other\n', encoding="utf-8")
        before = path.read_bytes()
        errors, _ = self.check_case()
        self.assertIn("person-register.csv", errors[0])
        self.assertEqual(path.read_bytes(), before)
        self.write(path.name, {"person_id": "P-1", "notes": 'Private "issue"\nP-2,other'})
        self.assertEqual(self.check_case(), ([], []))
        self.assertEqual(audit.audit_case(self.case)["counts"]["persons"], 1)

    def test_refuse_duplicate_or_blank_headers_even_in_optional_logs(self):
        for name in audit.REGISTER_SCHEMAS:
            path = self.case / name
            original = path.read_bytes()
            for extra in ("", " Private ,Private"):
                with self.subTest(register=name, extra=extra):
                    malformed = original.rstrip() + b"," + extra.encode() + b"\n"
                    path.write_bytes(malformed)
                    errors, _ = self.check_case()
                    self.assertIn(name, errors[0])
                    self.assertIn("blank or duplicate", errors[0])
                    self.assertEqual(path.read_bytes(), malformed)
            path.write_bytes(original)

    def test_list_separators_in_primary_keys_only(self):
        for name, fields in audit.REGISTER_SCHEMAS.items():
            for separator in (",", ";"):
                with self.subTest(register=name, separator=separator):
                    self.write(name, {fields[0]: f"Private{separator}name"})
                    errors, _ = self.check_case()
                    self.assertRegex(errors[0], f"{name}.*line 2.*{fields[0]}")
            self.write(name)
        self.write("person-register.csv", *[{"person_id": p} for p in ("ID-a", "ID-b", "ID-c")])
        self.write("search-log.csv", dict(search_id="Run-1", result_status="partial", target_person_ids="ID-a, ID-b;ID-c"))
        self.assertEqual(self.check_case(), ([], []))

    def test_collision_prevents_ambiguous_status_comparison(self):
        self.write("person-register.csv", dict(person_id="P-1"), dict(person_id="P-2"))
        self.write("claims-register.csv", dict(claim_id="T-1", status="Possible"))
        self.write("relationship-register.csv", dict(relationship_id="T-1", relationship_type="parent-of", person_a_id="P-1",
                                                       person_b_id="P-2", status="Unresolved"))
        (self.case / "final-report.md").write_text("[T-1: Possible]", encoding="utf-8")
        errors, warnings = self.check_case()
        self.assertEqual(len(errors), 1)
        self.assertRegex(errors[0], "T-1.*claim_id.*relationship_id")
        self.assertEqual(warnings, [])

    def test_blank_grades_trigger_review_without_defaulting(self):
        self.write("person-register.csv", dict(person_id="P-1"), dict(person_id="P-2"))
        self.write("claims-register.csv", dict(claim_id="C-1", status="  "))
        self.write("relationship-register.csv", dict(relationship_id="R-1", relationship_type="parent-of", person_a_id="P-1", person_b_id="P-2"))
        errors, warnings = self.check_case()
        self.assertEqual(errors, [])
        self.assertEqual(warnings, ["C-1: blank status", "R-1: blank status"])
        self.assertEqual(audit.audit_case(self.case)["summary"]["claims_by_status"], {"(blank)": 1})

    def set_evidence(self, first, second, declared):
        self.write("person-register.csv", dict(person_id="P-1"), dict(person_id="P-2"))
        self.write("artifact-register.csv",
                   dict(artifact_id="A-1", independence_group=first, sha256="a" * 64, directness="direct",
                        originality="original", provenance_level="verified", archival_reference="Private"),
                   dict(artifact_id="A-2", independence_group=second, sha256="a" * 64))
        self.write("claims-register.csv", dict(claim_id="C-1", status="Proven", artifact_ids="A-1;A-2",
                                              supporting_independence_groups=declared, rationale="Private"))
        self.write("relationship-register.csv", dict(relationship_id="R-1", relationship_type="parent-of", status="Proven", claim_ids="C-1",
                                                       person_a_id="P-1", person_b_id="P-2",
                                                       independence_groups=declared, rationale="Private"))

    def test_unicode_equivalence_for_chains_declarations_and_shared_hashes(self):
        self.set_evidence("MÜL", "Mu\u0308l", "mu\u0308l")
        errors, warnings = self.check_case()
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 2)
        self.assertTrue(all("found 1" in w for w in warnings))
        self.set_evidence("Mu\u0308l", "Mul", "MÜL;Mul")
        errors, warnings = self.check_case()
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 2)
        self.assertTrue(all("SHA-256" in w for w in warnings))

    def test_placeholder_is_neither_a_chain_nor_an_independent_hash(self):
        for marker in ("?", "Unverified", "UNKNOWN", "n/a"):
            with self.subTest(marker=marker):
                self.set_evidence("unknown-branch", marker, "unknown-branch")
                errors, warnings = self.check_case()
                self.assertEqual(errors, [])
                self.assertIn("A-2: missing independence_group", warnings)
                self.assertEqual(sum("found 1" in w for w in warnings), 2)
                self.assertFalse(any("SHA-256" in w for w in warnings))
        self.set_evidence("g-1", "unknown", "g-1;unknown")
        errors, _ = self.check_case()
        self.assertEqual(sum("not backed" in e for e in errors), 2)

    def test_linked_refutation_requests_review_without_regrading(self):
        self.set_evidence("g-1", "g-2", "g-1;g-2")
        self.write("artifact-register.csv", dict(artifact_id="A-1", independence_group="g-1", directness="direct",
                                                 originality="original", provenance_level="verified", archival_reference="Private"),
                   dict(artifact_id="A-2", independence_group="g-2"))
        for grade, refutation, review in (("Proven", "Disproven", True), ("Probable", "contradicted", True),
                                          ("Possible", "Disproven", False), ("Proven", "Unresolved", False)):
            with self.subTest(grade=grade, refutation=refutation):
                self.write("claims-register.csv", dict(claim_id="C-1", status=refutation, artifact_ids="A-1",
                                                       rationale="The recorded age conflicts with the proposed birth."))
                self.write("relationship-register.csv", dict(relationship_id="R-1", relationship_type="parent-of", person_a_id="P-1",
                           person_b_id="P-2", claim_ids="C-1;C-1", supporting_artifact_ids="A-2",
                           status=grade, rationale="Private"))
                errors, warnings = self.check_case()
                self.assertEqual(errors, [])
                self.assertEqual(len(warnings), int(review))
                if review:
                    self.assertRegex(warnings[0], "R-1.*C-1.*refutes")
                self.assertEqual(audit.audit_case(self.case)["summary"]["relationships_by_status"], {grade: 1})


class TestMarkdownGrades(unittest.TestCase):
    def errors(self, text):
        return audit.audit_markdown_report(text, {"C-": {"C-1"}}, {"C-1": "Possible"})[0]

    def test_emphasis_inside_tags(self):
        for emphasis in ("*", "**", "_", "__", "`"):
            with self.subTest(emphasis=emphasis):
                self.assertEqual(self.errors(f"[C-1: {emphasis}Possible{emphasis}]"), [])
                errors = self.errors(f"Details\n[C-1: {emphasis}Proven{emphasis}]")
                self.assertRegex(errors[0], "md:2: C-1.*Proven.*Possible")
        self.assertNotIn("Private", str(self.errors("[C-1: **Private**]")))

    def test_earlier_status_neither_overrides_nor_masks_the_decision(self):
        self.assertEqual(self.errors("### C-1\n**Previous status:** Proven\n**Status:** Possible"), [])
        errors = self.errors("### C-1\n**Old:** Possible\n**Status:** **Proven**\n**Current status:** _Probable_")
        self.assertEqual(len(errors), 2)
        self.assertIn("md:3: C-1", errors[0])
        self.assertIn("md:4: C-1", errors[1])
