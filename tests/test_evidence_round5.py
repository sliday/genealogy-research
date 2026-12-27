"""Audit synthetic conclusions and repeat imports without private case data."""
import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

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


class TestConclusions(Case):
    def setUp(self):
        super().setUp()
        self.write("person-register.csv", {"person_id": "P-1"}, {"person_id": "P-2"})
        self.write("artifact-register.csv",
                   dict(artifact_id="A-1", independence_group="book", directness="direct", originality="original",
                        provenance_level="verified", archival_reference="Act 12", status="verified"),
                   dict(artifact_id="A-2", independence_group="list", status="verified"),
                   dict(artifact_id="A-3", independence_group="index", status="LEAD-ONLY",
                        directness="direct", originality="original", provenance_level="verified", archival_reference="12"))
        self.tie = dict(relationship_id="R-1", person_a_id="P-1", person_b_id="P-2", status="Probable",
                        relationship_type="parent-of", biological_legal_household="biological", supporting_artifact_ids="A-1")

    def warnings(self):
        result = audit.audit_case(self.case)
        self.assertEqual(result["errors"], [])
        self.assertNotIn("Private", str(result["warnings"]))
        return result["warnings"]

    def test_lead_cannot_supply_a_second_chain_or_the_only_direct_record(self):
        claim = dict(claim_id="C-1", status="Proven", rationale="Both name the child.")
        for ids, expected in (("A-1;A-3", 1), ("A-2;A-3", 2), ("A-1;A-2;A-3", 0)):
            self.write("claims-register.csv", dict(claim, artifact_ids=ids))
            warnings = self.warnings()
            self.assertEqual(len(warnings), expected)
            if expected:
                self.assertRegex(warnings[0], "C-1.*lead-only")
            if expected == 2:
                self.assertRegex(warnings[1], "C-1.*no direct original")

    def test_placeholder_and_inherited_chains(self):
        self.write("claims-register.csv", dict(claim_id="C-1", artifact_ids="A-2", status="Possible"),
                   dict(claim_id="C-2", status="Proven", artifact_ids="A-1;A-2", rationale="?"),
                   dict(claim_id="C-3", status="Disproven", rationale="?"))
        self.write("relationship-register.csv", dict(self.tie, claim_ids="C-1"))
        warnings = self.warnings()
        self.assertEqual(len(warnings), 3)
        for owner, warning in zip(("C-2", "C-3", "R-1"), warnings):
            self.assertRegex(warning, f"{owner}.*rationale")
        self.write("relationship-register.csv", dict(self.tie, claim_ids="C-1", rationale="Unresolved namesake."))
        self.assertEqual(len(self.warnings()), 2)

    def test_reciprocal_parents_and_refuted_spouses(self):
        reverse = dict(self.tie, relationship_id="R-2", person_a_id="P-2", person_b_id="P-1")
        self.write("relationship-register.csv", self.tie, reverse)
        self.assertRegex(self.warnings()[0], "R-2.*R-1.*parent")
        refuted = dict(self.tie, relationship_id="R-2", status="Disproven", rationale="Different couple.")
        self.write("relationship-register.csv", self.tie, dict(refuted, biological_legal_household="legal"),
                   dict(reverse, relationship_id="R-3", status="Possible"))
        self.assertEqual(self.warnings(), [])
        spouse = dict(self.tie, relationship_type="spouse")
        opposite = dict(refuted, relationship_type="spouse-of", person_a_id="P-2", person_b_id="P-1")
        for rows in ((spouse, opposite), (opposite, spouse), (self.tie, refuted)):
            self.write("relationship-register.csv", *rows)
            self.assertRegex(self.warnings()[0], "conflicting grades")

    def test_negative_search_with_a_blocker(self):
        self.write("search-log.csv", *(dict(search_id=f"S-{i}", query="surname Mill", result_status=status, blocker=blocker)
                                       for i, (status, blocker) in enumerate((
                                           ("not-found", "Private"), ("partial", "Private"),
                                           ("blocked", "Private"), ("NOT-FOUND", "N/A")))))
        warnings = self.warnings()
        self.assertEqual(len(warnings), 1)
        self.assertRegex(warnings[0], "S-0.*not-found.*blocker")


class TestReport(unittest.TestCase):
    def test_current_labels_and_unfinished_grades(self):
        text = ("### C-1\nPrior status: Proven\nStatus: Proven\nCurrent status: Possible\n"
                "**Status:**\nStatus: Probable?\n**Current status:** **Probable**?\n"
                "Status: [C-1: Probable]\nCurrent status: **Probable**\nStatus: Probable. See evidence.")
        errors, _ = audit.audit_markdown_report(text, {"C-": {"C-1"}}, {"C-1": "Probable"})
        self.assertEqual(len(errors), 5)
        for number, message in enumerate(errors, 3):
            self.assertIn(f"final-report.md:{number}: C-1", message)

    def test_custom_prefixes_keep_error_order_and_ignore_years(self):
        known = {f"C{i}-": {f"C{i}-1"} for i in range(200)}
        text = ("This sample family list contains one direct source. " * 2 + "\n") * 600
        text += " ".join(f"C{i}-1 C{i}-2" for i in range(200))
        expected = [f"final-report.md: cites {p}2, which does not exist in registers" for p in sorted(known)]
        self.assertEqual(audit.audit_markdown_report(text, known, {}), (expected, {}))
        known.update({"": {"1"}, "C-": set(), "C.": {"C.3"}})
        errors, _ = audit.audit_markdown_report("Year 1882. C-8 C-8 XC-7 C.3 C.4", known, {})
        self.assertEqual([msg.split()[2].rstrip(",") for msg in errors], ["C-8", "C.4"])


class TestImports(Case):
    def setUp(self):
        super().setUp()
        self.input = self.case.parent / "export.json"

    def capture(self, *ids):
        data = dict(source="manual", source_or_domain="Test", query="Trial",
                    items=[dict(id=i, source_title="Record") for i in ids])
        self.input.write_text(json.dumps(data), encoding="utf-8")
        return leads.register(self.case, self.input, "Check the index")

    def test_blank_goal_and_invalid_unicode_before_writes(self):
        with self.assertRaisesRegex(leads.RegisterError, "research goal"):
            leads.register(self.case, self.input, " \t")
        with patch.object(leads, "atomic_write_bytes", side_effect=AssertionError("unexpected write")):
            with self.assertRaisesRegex(leads.RegisterError, "Unicode") as ctx:
                self.capture("1", "Private\ud800")
            self.assertNotIn("Private", str(ctx.exception))
        self.assertFalse((self.case / "sources/manual").exists())
        self.assertEqual(self.capture("1", "2\U0001f600")["added_artifacts"], 2)

    def test_reused_snapshot_requires_the_same_hash_before_any_writes(self):
        self.capture("1", "1")
        path, = (self.case / "sources/manual").iterdir()
        with patch.object(leads, "atomic_write_bytes", side_effect=AssertionError("unexpected write")):
            self.assertFalse(self.capture("1", "1")["added_search_log"])
            path.write_bytes(b"Private")
            with self.assertRaisesRegex(leads.RegisterError, "A-0001.*SHA-256"):
                self.capture("2", "1")
            self.assertEqual(path.read_bytes(), b"Private")
            path.unlink()
            with self.assertRaisesRegex(leads.RegisterError, "A-0001.*missing"):
                self.capture("2", "1")
            self.assertFalse(path.exists())

    def test_conflicting_keys_stop_before_reuse(self):
        self.capture("1")
        register = self.case / "artifact-register.csv"
        fields, rows = leads.read_register(register, "artifact_id")
        leads.save_register(register, fields, [*rows, dict(rows[0], artifact_id="A-0002")])
        with self.assertRaisesRegex(leads.RegisterError, "source_key"):
            self.capture("1")

    def test_collector_ids_and_indexed_field_errors(self):
        good = dict(rid=7, record=dict(persons={"Private": {"name": "Private"}}))
        for bad in ("  ", [], ["Private"], {}, {"id": 1}, True, 0, -1):
            with self.assertRaisesRegex(leads.RegisterError, "candidate #2.*rid"):
                leads.fs_items({"candidates": [good, dict(good, rid=bad)]})
            with self.assertRaisesRegex(leads.RegisterError, "hit #1.*_id"):
                leads.gwar_items({"hits": [dict(_source={}, _id=bad)]})
        self.assertEqual(leads.fs_items({"candidates": [good]})[0]["id"], "7")
        self.assertEqual(leads.gwar_items({"hits": [dict(_source={}, _id=7)]})[0]["id"], "||7")
        for field, value in (("ark", None), ("ark", "https://[Private"), ("names", ["Private", 1]), ("names", {})):
            broken = dict(good, record=dict(persons={"Private": {field: value}}))
            with self.assertRaisesRegex(leads.RegisterError, f"candidate #2.*{field}") as ctx:
                leads.fs_items({"candidates": [good, broken]})
            self.assertNotIn("Private", str(ctx.exception))
