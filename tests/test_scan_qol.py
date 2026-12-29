"""Synthetic cases for the two compact views of a private scan log."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import scan_log  # noqa: E402


class TestScanRecovery(unittest.TestCase):
    summary = ["--unit", "A", "--resume", "--summary", "--range"]

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / "scan-log.jsonl"
        self.case = ["--case-dir", folder.name]

    def record(self, image: str, status: str, unit: str = "A") -> None:
        scan_log.append_image(self.log, {
            "timestamp": "2026-01-01T00:00:00Z", "unit": unit, "image": image,
            "status": status, "note": "Private text", "next": "Private action",
        })

    def view(self, *args: str) -> dict:
        before = self.log.read_bytes()
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(scan_log.main([*self.case, *args]), 0)
        self.assertEqual(self.log.read_bytes(), before)
        return json.loads(output.getvalue())

    def test_summary_filters_by_unit_padding_and_plan_before_counting(self) -> None:
        self.record("004", "blocked")
        self.record("004", "read")
        self.record("005", "read", "a")
        self.record("5", "partial")
        self.record("005v", "partial")
        self.record("008", "triaged")
        self.record("006", "read")
        self.record("006", "unreadable")
        self.record("009", "skipped")
        self.assertEqual(self.view(*self.summary, "004", "008"), {
            "planned": 5, "read": 1, "pending": 2, "unlogged": 2,
            "first_unlogged": "005", "first_incomplete": "006",
            "pending_by_status": {"unreadable": 1, "triaged": 1},
        })

    def test_summary_complete_and_unstarted_plans(self) -> None:
        self.record("0", "read")
        self.assertEqual(self.view(*self.summary, "0", "0"), {
            "planned": 1, "read": 1, "pending": 0, "unlogged": 0,
            "first_unlogged": None, "first_incomplete": None,
            "pending_by_status": {},
        })
        self.assertEqual(self.view(*self.summary, "01", "02"), {
            "planned": 2, "read": 0, "pending": 0, "unlogged": 2,
            "first_unlogged": "01", "first_incomplete": None,
            "pending_by_status": {},
        })

    def test_large_sparse_plan_uses_numeric_order(self) -> None:
        self.record("10", "skipped")
        self.record("9", "partial")
        self.assertEqual(self.view(*self.summary, "9", "1000000000000"), {
            "planned": 999999999992, "read": 0, "pending": 2, "unlogged": 999999999990,
            "first_unlogged": "11", "first_incomplete": "9",
            "pending_by_status": {"partial": 1, "skipped": 1},
        })

    def test_list_units_reports_only_labels_and_latest_counts(self) -> None:
        self.record("01", "blocked", "Łódź")
        self.record("01", "read", "Łódź")
        self.record("01", "read")
        self.record("01", "triaged")
        self.record("1", "read")
        self.record("folio 5v", "partial")
        listed = self.view("--list-units")
        self.assertTrue(all(unit.pop("last_entry") for unit in listed["units"]))
        self.assertEqual(listed, {"units": [
            {"unit": "A", "read": 1, "pending": 2},
            {"unit": "Łódź", "read": 1, "pending": 0},
        ]})

    def test_mixed_modes_fail_before_writes(self) -> None:
        for args in [
            ["--list-units", "--unit", "A"], ["--list-units", "--resume"],
            ["--list-units", "--range", "1", "2"], ["--list-units", "--summary"],
            ["--list-units", "--note", "Private"], ["--unit", "A", "--resume", "--summary"],
            [*self.summary, "1", "2", "--image", "2"],
            ["--unit", "A", "--summary", "--image", "1", "--status", "read", "--note", "x", "--next", "2"],
        ]:
            with self.subTest(args=args), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as exc:
                    scan_log.main([*self.case, *args])
                self.assertEqual(exc.exception.code, 2)
        self.assertFalse(self.log.exists())

    def test_refuse_symlinked_log_for_both_views(self) -> None:
        self.record("1", "read")
        target = self.log.rename(self.log.with_name("private.jsonl"))
        try:
            self.log.symlink_to(target)
        except OSError as exc:
            self.skipTest(str(exc))
        for args in [["--list-units"], [*self.summary, "1", "2"]]:
            output, error = io.StringIO(), io.StringIO()
            with self.subTest(args=args), redirect_stdout(output), redirect_stderr(error):
                self.assertEqual(scan_log.main([*self.case, *args]), 1)
                self.assertIn("symlink", error.getvalue())
                self.assertEqual(output.getvalue(), "")

    def test_invalid_tail_prevents_partial_results(self) -> None:
        self.record("1", "read")
        self.record("2", "partial", "B")
        truncated = self.log.read_bytes()[:-1]
        self.log.write_bytes(truncated)
        for args in [["--list-units"], [*self.summary, "1", "2"]]:
            output, error = io.StringIO(), io.StringIO()
            with self.subTest(args=args), redirect_stdout(output), redirect_stderr(error):
                self.assertEqual(scan_log.main([*self.case, *args]), 1)
                self.assertIn("line 2", error.getvalue())
                self.assertEqual(output.getvalue(), "")
                self.assertEqual(self.log.read_bytes(), truncated)
