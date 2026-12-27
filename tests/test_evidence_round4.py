"""Verify proof, report and import decisions on fictional family records."""
import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import evidence_audit as audit, register_search as leads


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.case = Path(folder.name) / "case"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(audit.init_case(self.case), 0)

    def write(self, name, *rows):
        with (self.case / name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=audit.REGISTER_SCHEMAS[name])
            writer.writeheader()
            writer.writerows(rows)


class TestProof(Case):
    def setUp(self):
        super().setUp()
        self.write("person-register.csv", {"person_id": "P-1"}, {"person_id": "P-2"})
        self.first = dict(artifact_id="A-1", independence_group="École", directness="direct",
                          originality="original", provenance_level="verified", archival_reference="Act 12")
        self.second = dict(artifact_id="A-2", independence_group="List")
        self.claim = dict(claim_id="C-1", status="Probable", artifact_ids="A-1")
        self.tie = dict(relationship_id="R-1", relationship_type="parent-of", person_a_id="P-1", person_b_id="P-2",
                        status="Probable", claim_ids="C-1")

    def warnings(self):
        self.write("artifact-register.csv", self.first, self.second)
        self.write("claims-register.csv", self.claim)
        self.write("relationship-register.csv", self.tie)
        report = audit.audit_case(self.case)
        self.assertEqual(report["errors"], [])
        self.assertNotIn("Private", str(report["warnings"]))
        return report["warnings"]

    def test_leads_alone_do_not_support_a_strong_conclusion(self):
        self.first.update(status="LEAD-ONLY")
        self.second.update(status="lead-only")
        self.tie.update(status="Proven", supporting_artifact_ids="A-2", rationale="Both name the child.")
        warnings = self.warnings()
        self.assertEqual(len(warnings), 3)
        self.assertTrue(all("lead-only" in w for w in warnings[:2]))
        self.assertRegex(warnings[2], "R-1.*no direct original")
        self.claim.update(status="Possible")
        self.second.update(status="verified")
        warnings = self.warnings()
        self.assertEqual(len(warnings), 2)
        self.assertRegex(warnings[0], "R-1.*lead-only")
        self.assertRegex(warnings[1], "R-1.*no direct original")
        self.first.update(status="verified")
        self.assertEqual(self.warnings(), [])

    def test_placeholder_provenance_and_alternative_locator(self):
        self.claim.update(status="Proven", artifact_ids="A-1;A-2", rationale="Both name the child.")
        self.tie.update(rationale="The second record omits the parent.")
        self.first.update(provenance_level="?")
        self.assertRegex(self.warnings()[0], "C-1.*provenance")
        self.first.update(provenance_level="verified", archival_reference=" UNKNOWN ", source_url_or_path="n/a")
        self.assertRegex(self.warnings()[0], "C-1.*locator")
        self.first.update(source_url_or_path="unknown-register/act12.jpg")
        self.assertEqual(self.warnings(), [])

    def test_hash_shape_without_field_disclosure(self):
        for value in ("same", "x" * 64, "ab" * 31, "Private"):
            with self.subTest(value=value):
                self.second.update(sha256=value)
                warnings = self.warnings()
                self.assertEqual(len(warnings), 1)
                self.assertRegex(warnings[0], "A-2.*invalid SHA-256")
                self.assertNotIn(value, warnings[0])

    def test_same_chain_on_both_sides_including_linked_claims(self):
        self.second.update(independence_group="e\u0301cole")
        self.claim.update(contradicting_artifact_ids="A-2", rationale="Prefer the original.")
        self.tie.update(rationale="Check the original.", supporting_artifact_ids="A-1")
        warnings = self.warnings()
        self.assertEqual(len(warnings), 2)
        for owner, warning in zip(("C-1", "R-1"), warnings):
            self.assertRegex(warning, f"{owner}.*source chain.*A-1.*A-2")
        self.second.update(independence_group="Ecole")
        self.assertEqual(self.warnings(), [])

    def test_explain_probable_despite_conflict_and_unexplained_rejections(self):
        self.claim.update(contradicting_artifact_ids="A-2")
        warnings = self.warnings()
        self.assertEqual(len(warnings), 2)
        self.assertTrue(all("rationale" in w for w in warnings))
        self.claim.update(status="Disproven")
        self.tie.update(status="contradicted")
        self.assertEqual(self.warnings(), [])
        self.claim.update(contradicting_artifact_ids="")
        self.assertEqual(len(self.warnings()), 2)
        for row in (self.claim, self.tie):
            row.update(rationale="The proposed parent died before the event.")
        self.assertEqual(self.warnings(), [])

    def test_not_found_with_results_and_unreadable_report(self):
        self.write("search-log.csv", dict(search_id="S-1", result_status="NOT-FOUND", artifact_ids="A-1"),
                   dict(search_id="S-2", result_status="partial", artifact_ids="A-2"))
        warnings = self.warnings()
        self.assertEqual(len(warnings), 1)
        self.assertRegex(warnings[0], "S-1.*not-found")
        (self.case / "final-report.md").write_bytes(b"Private\xff")
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(audit.main(["--case-dir", str(self.case), "--json"]), 1)
        report = json.loads(out.getvalue())
        self.assertEqual(report["warnings"], warnings)
        self.assertRegex(report["errors"][0], "final-report.md.*UTF-8")
        self.assertNotIn("Private", out.getvalue())


class TestGrades(unittest.TestCase):
    def check(self, text):
        return audit.audit_markdown_report(text, {"C-": {"C-1"}}, {"C-1": "Possible"})[0]

    def test_padded_missing_and_malformed_inline_grades(self):
        text = "[ C-1 : **Proven**  ]\n[C-1: ]\n[C-1: Possible?]\n[C-1: Private]\n[C-1: Very likely]"
        errors = self.check(text)
        self.assertEqual(len(errors), 5)
        for number, error in enumerate(errors, 1):
            self.assertIn(f"final-report.md:{number}: C-1", error)
        self.assertIn("Proven", errors[0])
        self.assertNotIn("Private", str(errors))
        self.assertEqual(self.check("[C-1: __Possible__ ] [предположительно: Пётр] [note: possibly born here]"), [])
        self.assertEqual(self.check("[C-1: See evidence](#details)"), [])
        for suffix in ("(#source-1)", "[C-1: Possible]"):
            self.assertIn("Proven", self.check("[C-1: Proven]" + suffix)[0])

    def test_explicit_section_grade_and_unrelated_notes(self):
        text = "## C-1\n**Prior status:** Unknown\n**Note:** Private\n**Current status:** Probble\n**Status:** [C-1: Possible]"
        errors = self.check(text)
        self.assertEqual(len(errors), 1)
        self.assertRegex(errors[0], "md:4: C-1.*unrecognized")
        self.assertNotIn("Probble", errors[0])


class TestImports(Case):
    def capture(self, text):
        path = self.case.parent / "input.json"
        path.write_text(text, encoding="utf-8")
        return leads.register(self.case, path, "Check the index")

    def reject(self, text, reason):
        def contents():
            return {p: p.read_bytes() for p in self.case.rglob("*") if p.is_file()}

        before = contents()
        with self.assertRaisesRegex(leads.RegisterError, reason):
            self.capture(text)
        self.assertEqual(contents(), before)

    def test_missing_query_cannot_produce_a_negative(self):
        for source, field in (("familysearch", "candidates"), ("gwar", "hits")):
            search = {"source": source, field: [], "coverage": {"complete": True}}
            self.assertEqual(self.capture(json.dumps(search))["result_status"], "partial")
            for query in ("  ", None, {}, [], {"name": "  "}, {"filters": [None, {}]}, [None]):
                result = self.capture(json.dumps(dict(search, query=query)))
                self.assertEqual(result["result_status"], "partial")
            for query in ({"name": "Jan"}, {"filters": [{"born": 1870}]}):
                result = self.capture(json.dumps(dict(search, query=query)))
                self.assertEqual(result["result_status"], "not-found")

    def test_nested_nonfinite_numbers_stop_before_import(self):
        payload = json.dumps(dict(source="manual", source_or_domain="archive", query="Jan", items=[
            dict(id="one", source_title="Record", snapshot={"values": [0.125]})]))
        for token in ("NaN", "Infinity", "-Infinity", "1e500"):
            self.reject(payload.replace("0.125", token), "Nonfinite")
        self.assertEqual(self.capture(payload)["added_artifacts"], 1)

    def test_invalid_existing_ids_stop_before_allocating_an_artifact(self):
        payload = json.dumps(dict(source="manual", source_or_domain="archive", query="Jan",
                                  items=[dict(id="one", source_title="Record")]))
        for name, key in (("artifact-register.csv", "artifact_id"), ("search-log.csv", "search_id")):
            for value, reason in ((" A-0001", "whitespace"), ("S-1 ", "whitespace"),
                                  ("S-1,S-2", "separator"), ("A-1;A-2", "separator")):
                self.write(name, {key: value})
                self.reject(payload, f"{name}.*{reason}.*{key}")
            self.write(name)
