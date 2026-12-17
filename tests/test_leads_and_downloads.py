"""Private, synthetic imports and artifact checks."""
import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import evidence_audit, hash_artifact, register_search as leads


class TestLeadImports(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.case = self.root / "case"
        self.path = self.root / "leads.json"
        self.artifacts = self.case / "artifact-register.csv"
        self.log = self.case / "search-log.csv"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(evidence_audit.init_case(self.case), 0)

    def capture(self, ids=(), **extra):
        data = dict(source="manual", source_or_domain="Test", query="Trial",
                    items=[dict(id=str(n), source_title="Record") for n in ids])
        self.path.write_text(json.dumps({**data, **extra}), encoding="utf-8")
        return leads.register(self.case, self.path, "Trial")

    def test_refuse_skill_and_linked_snapshot_before_write(self):
        for path in (leads.SKILL_ROOT, leads.SKILL_ROOT / "case"):
            with self.assertRaises(leads.RegisterError):
                leads.register(path, self.path, "Test")
        before = self.artifacts.read_bytes()
        skill = self.root / "skill"
        skill.mkdir()
        (self.case / "sources/manual").symlink_to(skill, target_is_directory=True)
        with patch.object(leads, "SKILL_ROOT", skill), self.assertRaises(leads.RegisterError):
            self.capture([1])
        self.assertEqual(list(skill.iterdir()), [])
        self.assertEqual(self.artifacts.read_bytes(), before)

    def test_coverage_with_open_pages_never_becomes_a_negative(self):
        for source, field in (("manual", "items"), ("gwar", "hits"), ("familysearch", "candidates")):
            for gap in ("blocked_pages", "unresolved_pages"):
                with self.subTest(source=source, gap=gap):
                    data = {"source": source, field: [], "coverage": {"complete": True, gap: [4]}}
                    self.assertEqual(self.capture(**data)["result_status"], "partial")
        self.assertEqual(self.capture(coverage={"complete": True})["result_status"], "not-found")
        self.assertEqual(self.capture(coverage={"complete": True}, blocked="login")["result_status"], "blocked")

    def test_reuse_keys_and_allocate_above_maximum_once(self):
        fields, _ = leads.read_register(self.artifacts, "artifact_id")
        key = leads.snapshot_key("manual", "1", dict(source_or_domain="Test", id="1", source_title="Record"))
        leads.save_register(self.artifacts, fields, [
            dict(artifact_id="A-9999", access_notes=f"source_key={key}0"),
            dict(artifact_id="custom", access_notes="manual lead"),
            dict(artifact_id="A-0002"),
        ])
        with patch.object(leads, "next_number", wraps=leads.next_number) as calls:
            result = self.capture([1, 1, 2, 3])
        self.assertEqual(sum(call.args[1] == "artifact_id" for call in calls.call_args_list), 1)
        self.assertEqual(result["artifact_ids"], ["A-10000", "A-10001", "A-10002"])
        with patch.object(leads, "atomic_write_bytes", side_effect=AssertionError("unexpected write")):
            self.assertFalse(self.capture([1, 1, 2, 3])["added_search_log"])
        with patch.object(leads, "save_register", wraps=leads.save_register) as saves:
            again = self.capture([3, 1], query="Second query")
            self.assertEqual(again["artifact_ids"], ["A-10002", "A-10000"])
            self.assertEqual([call.args[0] for call in saves.call_args_list], [self.log])

    def test_ambiguous_columns_leave_case_untouched(self):
        for file in (self.log, self.artifacts):
            original = file.read_bytes()
            for column in ("  ", "note", " note "):
                with self.subTest(file=file.name, column=column):
                    with file.open("w", newline="", encoding="utf-8") as dest:
                        csv.writer(dest).writerow([original.decode().split(",")[0], "note", column])
                    before = file.read_bytes()
                    with self.assertRaisesRegex(leads.RegisterError, file.name):
                        self.capture([1])
                    self.assertEqual(file.read_bytes(), before)
                    self.assertFalse((self.case / "sources/manual").exists())
            file.write_bytes(original)


class TestByteTwins(unittest.TestCase):
    def test_identical_contents_across_names_preserve_integrity_status(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder) / name for name in ("1.pdf", "2.pdf", "3.pdf", "4.pdf")]
            for file, value in zip(paths, (b"A", b"B", b"A", b"A")):
                file.write_bytes(b"%PDF-" + value)
            args = list(map(str, paths))
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(hash_artifact.main([*args, "--json"]), 0)
            rows = json.loads(out.getvalue())
            self.assertEqual([r.get("duplicate_of") for r in rows], [None, None, args[0], args[0]])
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(hash_artifact.main(args), 0)
            self.assertEqual(out.getvalue().count("Same bytes as " + args[0]), 2)
