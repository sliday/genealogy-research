"""Synthetic GEDCOM comparison, calendar and privacy cases."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

from scripts import gedcom_check


def tree(records: str, version: str = "7.0") -> str:
    return f"0 HEAD\n1 GEDC\n2 VERS {version}\n{records}\n0 TRLR\n"


class TestGedcomReview(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tree.ged"
        self.baseline = self.path.with_name("old.ged")

    def check(self, text: str, code: int = 0, baseline: str | None = None) -> dict:
        self.path.write_text(text, encoding="utf-8")
        args = [str(self.path), "--json"]
        if baseline is not None:
            self.baseline.write_text(baseline, encoding="utf-8")
            args.extend(["--baseline", str(self.baseline)])
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gedcom_check.main(args), code, out.getvalue())
        self.assertEqual(self.path.read_text(encoding="utf-8"), text)
        if baseline is not None:
            self.assertEqual(self.baseline.read_text(encoding="utf-8"), baseline)
        return json.loads(out.getvalue())

    def test_compare_root_type_and_text_without_echoing_content(self):
        original = tree("0 @N@ SNOTE Private A\n0 @I@ INDI\n0 @X@ SOUR")
        revised = tree("0 @N@ SNOTE Private B\n0 @I@ SOUR\n0 @X@ SOUR")
        result = self.check(revised, baseline=original)
        self.assertEqual(result["diff"]["changed"], ["@I@ SOUR", "@N@ SNOTE"])
        self.assertNotIn("Private", str(result))
        self.assertEqual(self.check(original, baseline=original)["diff"]["changed"], [])

    def test_skip_counts_if_either_input_cannot_support_comparison(self):
        good = tree("0 @I@ INDI")
        for bad in ("", tree("Private text"), tree("0 @I@ INDI\n0 @I@ INDI")):
            for side, old, new in (("current", good, bad), ("baseline", bad, good)):
                with self.subTest(bad=bad, side=side):
                    result = self.check(new, 1, baseline=old)
                    self.assertEqual(set(result["diff"]), {"skipped"})
                    self.assertIn(side + " line ", result["diff"]["skipped"][0])
                    self.assertNotIn("Private", str(result))
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gedcom_check.main([str(self.path), "--baseline", str(self.baseline)]), 1)
        self.assertIn("Comparison skipped", out.getvalue())
        self.assertNotIn("Changed records", out.getvalue())

    def test_nonpositive_windows_stop_before_file_access(self):
        for value in (0, -1):
            with self.subTest(value=value), redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit) as exc:
                    gedcom_check.main([str(self.path), "--privacy-years", str(value)])
                self.assertEqual(exc.exception.code, 2)
                self.assertIn("--privacy-years", err.getvalue())
                with self.assertRaises(ValueError):
                    gedcom_check.analyze(self.path, value)

    def test_competing_birth_dates_trigger_one_review_in_either_order(self):
        year = date.today().year - 3
        for events in (
            f"1 BIRT\n2 DATE 1800\n1 BIRT\n2 DATE {year}",
            f"1 BIRT\n2 DATE {year}\n1 BIRT\n2 DATE 1800",
            f"1 BIRT\n2 DATE 1800\n2 DATE {year}",
        ):
            review = self.check(tree(f"0 @I@ INDI\n1 NAME Private\n{events}"))["possibly_living"]
            self.assertEqual(len(review), 1)
            self.assertIn("@I@ BIRT", review[0])
            self.assertNotIn("Private", review[0])
            self.assertNotIn(" b. ", review[0])

    def test_recent_rites_never_invent_a_birth_year(self):
        for tag in ("CHR", "BAPM"):
            records = f"0 @I@ INDI\n1 {tag}\n2 DATE {date.today().year}"
            review = self.check(tree(records))["possibly_living"]
            self.assertIn(f"line 6: @I@ {tag}", review[0])
            self.assertNotIn(" b. ", review[0])
            self.assertEqual(self.check(tree(records + "\n1 DEAT Y"))["possibly_living"], [])

    def test_impossible_gregorian_dates_are_warnings(self):
        for value in ("31 APR 1950", "GREGORIAN 29 FEB 1900", "@#DGREGORIAN@ 00 MAY 1890"):
            report = self.check(tree(f"0 @I@ INDI\n1 BIRT\n2 DATE {value}", "5.5.1"))
            self.assertIn("line 6: invalid Gregorian DATE", report["format_warnings"])
            self.assertEqual(report["chronology_warnings"], [])
        for value in (
            "29 FEB 2000", "FEB 1900", "JULIAN 29 FEB 1900", "@#DJULIAN@ 29 FEB 1900",
            "ABT 31 APR 1950", "31 APR 1950\n3 PHRASE uncertain", "BET 1898 AND 1900",
        ):
            warnings = self.check(tree(f"0 @I@ INDI\n1 BIRT\n2 DATE {value}"))["format_warnings"]
            self.assertNotIn("invalid Gregorian DATE", str(warnings))

    def test_void_depends_on_position_and_version(self):
        self.check(tree("0 @I@ INDI\n1 FAMS @VOID@"))
        issue = self.check(tree("0 @VOID@ INDI"), 1)["parse_problems"]
        self.assertIn("line 4:", issue[0])
        self.assertIn("@VOID@", issue[0])
        self.check(tree("0 @VOID@ INDI\n1 FAMS @F@\n0 @F@ FAM\n1 WIFE @VOID@", "5.5.1"))

    def test_escaped_text_and_actual_pointer(self):
        for version in ("5.5.1", "7.0"):
            report = self.check(tree("0 @I@ INDI\n1 NOTE @@example@@", version))
            self.assertEqual(report["dangling_references"], [])
            self.assertEqual(report["format_warnings"], [])
        report = self.check(tree("0 @I@ INDI\n1 SNOTE @N@"), 1)
        self.assertIn("@N@", report["dangling_references"][0])
