"""Synthetic scan plans and inline evidence labels."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import evidence_audit  # noqa: E402
import scan_log  # noqa: E402


class TestScanRanges(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / "scan-log.jsonl"
        self.args = ["--case-dir", folder.name, "--unit", "Volume A"]

    def record(self, image: str, status: str = "read", unit: str = "Volume A") -> None:
        scan_log.append_image(self.log, {
            "timestamp": "2026-01-01T00:00:00Z", "unit": unit, "image": image,
            "status": status, "note": "Check entry 3", "next": "Review",
        })

    def resume(self, *args: str) -> dict:
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(scan_log.main([*self.args, "--resume", *args]), 0)
        return json.loads(output.getvalue())

    def test_exact_unit_and_padding_with_repeated_observations(self) -> None:
        self.record("008", "blocked")
        self.record("008", "partial")
        self.record("004", "blocked")
        self.record("004")
        self.record("005", unit="Volume B")
        self.record("6")
        self.record("007v")
        self.record("011", "skipped")
        before = self.log.read_bytes()
        result = self.resume("--range", "003", "010")
        self.assertEqual(result.pop("unlogged"), [["003", "003"], ["005", "007"], ["009", "010"]])
        self.assertEqual(result["pending"], {"008": "partial", "011": "skipped"})
        self.assertEqual(result["last"]["image"], "011")
        self.assertEqual(set(result), {"pending", "last"})
        self.assertEqual(self.resume(), result)
        self.assertEqual(self.log.read_bytes(), before)

    def test_single_frame_and_sparse_plan(self) -> None:
        self.record("0")
        self.record("999999999999", "blocked")
        self.assertEqual(self.resume("--range", "0", "0")["unlogged"], [])
        self.assertEqual(self.resume("--range", "1", "1")["unlogged"], [["1", "1"]])
        self.assertEqual(self.resume("--range", "0", "1000000000000")["unlogged"],
                         [["1", "999999999998"], ["1000000000000", "1000000000000"]])

    def test_reject_invalid_bounds_and_writes_with_range(self) -> None:
        self.record("1")
        before = self.log.read_bytes()
        for first, last in [("2", "1"), ("-1", "3"), ("1a", "3"), ("01", "2"), ("1", "02")]:
            with self.subTest(first=first, last=last), redirect_stderr(io.StringIO()):
                self.assertEqual(scan_log.main([*self.args, "--resume", "--range", first, last]), 1)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            scan_log.main([*self.args, "--range", "1", "2", "--image", "2",
                           "--status", "read", "--note", "Entry 3", "--next", "3"])
        self.assertEqual(exc.exception.code, 2)
        self.assertEqual(self.log.read_bytes(), before)


class TestInlineStatuses(unittest.TestCase):
    ids = {"C-": {"C-0001"}, "R-": {"R-0001"}}
    statuses = {"C-0001": "Possible", "R-0001": "Unresolved"}

    def test_matching_labels_and_legacy_markers(self) -> None:
        text = "Birth [C-0001: possible], parent [R-0001: Unresolved]. [illegible]"
        errors, markers = evidence_audit.audit_markdown_report(text, self.ids, self.statuses)
        self.assertEqual(errors, [])
        self.assertEqual(markers, {"illegible": 1})

    def test_each_mismatch_in_prose_heading_and_table(self) -> None:
        text = ("## Birth [C-0001: Proven]\n"
                "Birth [C-0001: Probable], parent [R-0001: Proven].\n"
                "| 1830 | Birth [C-0001: Disproven] |\n")
        errors, _ = evidence_audit.audit_markdown_report(text, self.ids, self.statuses)
        expected = [(1, "C-0001", "Proven"), (2, "C-0001", "Probable"),
                    (2, "R-0001", "Proven"), (3, "C-0001", "Disproven")]
        self.assertEqual(len(errors), len(expected))
        for error, (line, item, label) in zip(errors, expected):
            self.assertIn(f"final-report.md:{line}: {item}", error)
            self.assertIn(label, error)
            self.assertIn(self.statuses[item], error)

    def test_unknown_inline_id(self) -> None:
        errors, _ = evidence_audit.audit_markdown_report("[C-0002: Proven]", self.ids, self.statuses)
        self.assertEqual(len(errors), 1)
        self.assertIn("C-0002", errors[0])
