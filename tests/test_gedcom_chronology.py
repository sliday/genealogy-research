"""Synthetic GEDCOM date consistency checks."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import gedcom_check  # noqa: E402


class TestGedcomChronology(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tree.ged"

    def warnings(self, events: str) -> list[str]:
        self.path.write_text(
            "0 HEAD\n0 @I1@ INDI\n1 NAME Test /Person/\n" + events + "\n0 TRLR\n",
            encoding="utf-8",
        )
        return gedcom_check.analyze(self.path, privacy_years=100)["chronology_warnings"]

    def test_read_only_reports_and_exit_codes(self) -> None:
        events = "1 BIRT\n2 DATE MAR 1900\n1 DEAT Y\n2 DATE FEB 1900"
        issue = "@I1@: death before birth (DEAT line 7, BIRT line 5)"
        self.assertEqual(self.warnings(events), [issue])
        before = self.path.read_bytes()
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gedcom_check.main([str(self.path)]), 0)
        self.assertIn("Chronology warnings: 1\n  - " + issue, out.getvalue())
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gedcom_check.main([str(self.path), "--json"]), 0)
        self.assertEqual(json.loads(out.getvalue())["chronology_warnings"], [issue])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.warnings(events + "\n0 @I1@ INDI"), [])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(gedcom_check.main([str(self.path)]), 1)

    def test_burial_reversals(self) -> None:
        self.assertEqual(
            self.warnings("1 DEAT\n2 DATE GREGORIAN 1 MAR 2000\n1 BURI\n2 DATE 29 FEB 2000"),
            ["@I1@: burial before death (BURI line 7, DEAT line 5)"],
        )
        self.assertEqual(
            self.warnings("1 BURI\n2 DATE @#DGREGORIAN@ 1899\n1 BIRT\n2 DATE 1900"),
            ["@I1@: burial before birth (BURI line 5, BIRT line 7)"],
        )

    def test_overlapping_intervals_and_same_day(self) -> None:
        for birth, death in (
            ("31 DEC 1900", "1900"), ("29 FEB 2000", "FEB 2000"),
            ("MAR 1900", "1 MAR 1900"), ("1 JAN 1900", "1 JAN 1900"),
        ):
            with self.subTest(birth=birth, death=death):
                self.assertEqual(self.warnings(f"1 BIRT\n2 DATE {birth}\n1 DEAT\n2 DATE {death}"), [])

    def test_skip_uncertain_invalid_or_conflicting_dates(self) -> None:
        for death in (
            "ABT 1900", "EST 1900", "1899/1900",
            "@#DJULIAN@ 1900", "JULIAN 1900", "29 FEB 1900", "31 APR 1900", "0000",
            "ABC 1900", "1900\n3 PHRASE uncertain", "1900\n2 DATE 1940",
            "1900\n1 DEAT\n2 DATE 1940",
        ):
            with self.subTest(death=death):
                self.assertEqual(self.warnings(f"1 BIRT\n2 DATE 1920\n1 DEAT\n2 DATE {death}"), [])
        for death in ("BEF 1900", "BET 1898 AND 1900"):
            with self.subTest(death=death):
                self.assertEqual(self.warnings(f"1 BIRT\n2 DATE 1920\n1 DEAT\n2 DATE {death}"), ["@I1@: death before birth (DEAT line 7, BIRT line 5)"])

    def test_no_inferences_from_family_links_or_nested_dates(self) -> None:
        events = (
            "1 DEAT\n2 DATE DEC 1900\n1 FAMS @F1@\n"
            "0 @I2@ INDI\n1 BIRT\n2 DATE JAN 1901\n1 DEAT\n2 SOUR @S1@\n3 DATA\n4 DATE 1890\n"
            "1 FAMC @F1@\n2 PEDI adopted\n0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n0 @S1@ SOUR"
        )
        self.assertEqual(self.warnings(events), [])
