"""Fictional GEDCOM records for range, identity and export checks."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

from scripts import gedcom_check


class TestTreeReview(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tree.ged"

    def review(self, body: str, version: str = "7.0", *, case: bool = False, code: int = 0) -> dict:
        original = f"0 HEAD\n1 GEDC\n2 VERS {version}\n{body}\n0 TRLR\n"
        self.path.write_text(original, encoding="utf-8")
        args = [str(self.path), "--json"]
        if case:
            args.extend(["--case-dir", str(self.path.parent)])
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gedcom_check.main(args), code, out.getvalue())
        self.assertEqual(self.path.read_text(encoding="utf-8"), original)
        return json.loads(out.getvalue())

    def test_open_and_closed_dates(self):
        for value in ("AFT 1850", "from 1850", "BET 1888 AND 1999", "FROM 1900 TO 2010",
                      "BET 2010 AND 1800", "FROM 1 FEB 1850 TO 15 DEC 2020"):
            for tag in ("BIRT", "CHR", "BAPM"):
                with self.subTest(value=value, tag=tag):
                    body = f"0 @I@ INDI\n1 NAME Private\n1 {tag}\n2 DATE {value}"
                    review = self.review(body)["possibly_living"]
                    self.assertEqual(len(review), 1)
                    self.assertIn(f"line 7: @I@ {tag}", review[0])
                    self.assertNotIn(" b. ", review[0])
                    self.assertNotIn("Private", review[0])
        for value in ("BET 1600 AND 1700", "FROM 1850 TO 1899", "TO 1800", "BEF 1800", "1850"):
            self.assertEqual(self.review(f"0 @I@ INDI\n1 BIRT\n2 DATE {value}")["possibly_living"], [])

    def test_qualified_dates_do_not_become_exact(self):
        for value in ("ABT 2010", "BEF 1999", "EST 2000", "CAL 1980", "2000\n3 PHRASE uncertain"):
            with self.subTest(value=value):
                notice = self.review(f"0 @I@ INDI\n1 BIRT\n2 DATE {value}")["possibly_living"]
                self.assertIn("line 6: @I@ BIRT", notice[0])
                self.assertNotIn(" b. ", notice[0])
        year = date.today().year - 3
        exact = self.review(f"0 @I@ INDI\n1 BIRT\n2 DATE 12 MAY {year}")["possibly_living"]
        self.assertIn(f" b. {year}", exact[0])

    def test_empty_endings_require_review(self):
        person = "0 @I@ INDI\n1 NAME Private\n1 BIRT\n2 DATE 2010\n"
        for tag in ("DEAT", "BURI"):
            for suffix in ("", " N", "\n2 DATE"):
                with self.subTest(tag=tag, suffix=suffix):
                    notice = self.review(person + "1 " + tag + suffix)["possibly_living"]
                    self.assertIn(f"line 8: @I@ {tag}", notice[0])
                    self.assertNotIn("Private", notice[0])
            for suffix in (" Y", "\n2 DATE 2020", "\n2 PLAC Test"):
                self.assertEqual(self.review(person + "1 " + tag + suffix)["possibly_living"], [])

    def test_null_links_only_count_as_ids_before_version_seven(self):
        body = "0 @I@ INDI\n1 FAMS @VOID@\n1 FAMC @VOID@\n0 @F@ FAM\n1 CHIL @VOID@"
        report = self.review(body)
        self.assertEqual(report["unlinked_individuals"], ["@I@ (no name)"])
        self.assertEqual(report["empty_families"], ["@F@"])
        for ident, version in (("@I@", "7.0"), ("@VOID@", "5.5.1")):
            body = f"0 {ident} INDI\n1 FAMC @F@\n0 @F@ FAM\n1 CHIL {ident}"
            report = self.review(body + ("\n1 CHIL @VOID@" if version == "7.0" else ""), version)
            self.assertEqual(report["empty_families"], [])
            self.assertEqual(report["unlinked_individuals"], [])

    def test_locate_anonymous_individuals_and_families(self):
        report = self.review(
            "0 INDI\n1 BIRT\n2 DATE 1890\n1 DEAT\n2 DATE 1840\n"
            "0 INDI\n1 BIRT\n2 DATE 1890\n0 FAM\n1 MARR"
        )
        self.assertEqual(report["chronology_warnings"], ["INDI line 4: death before birth (DEAT line 8, BIRT line 6)"])
        self.assertIn("INDI line 4", report["unlinked_individuals"][0])
        self.assertIn("INDI line 9", report["unlinked_individuals"][1])
        self.assertEqual(report["empty_families"], ["FAM line 12"])
        for index, label in ((0, "INDI line 4"), (2, "INDI line 9"), (3, "FAM line 12")):
            self.assertIn(label, report["uncited_assertions"][index])
        self.assertNotIn("None", str(report["uncited_assertions"]))

    def test_ambiguous_source_cannot_cover_an_assertion(self):
        report = self.review(
            "0 @I@ INDI\n1 BIRT\n2 SOUR @S@\n3 PAGE 1\n1 DEAT\n2 SOUR @S@\n2 SOUR @T@\n"
            "0 @S@ SOUR\n0 @S@ SOUR\n0 @T@ SOUR\n1 TITL Register", code=1,
        )
        self.assertEqual(report["uncited_assertions"], ["line 5: @I@ BIRT without a usable SOUR"])

    def test_time_preserves_the_calendar_check(self):
        for value, bad in (("31 FEB 2020", True), ("29 FEB 2020", False), ("JULIAN 29 FEB 1900", False),
                           ("31 FEB 2020\n3 PHRASE estimate", False)):
            report = self.review(f"0 @I@ INDI\n1 BIRT\n2 DATE {value}\n3 TIME 09:00")
            self.assertEqual("line 6: invalid Gregorian DATE" in report["format_warnings"], bad)

    def register(self, rows: str, status: str = "deceased"):
        self.path.with_name("person-register.csv").write_text(
            f"person_id,living_status\nA,{status}\nB,deceased\nC,deceased\n", encoding="utf-8")
        self.path.with_name("relationship-register.csv").write_text(
            "relationship_id,person_a_id,relationship_type,person_b_id,status\n" + rows, encoding="utf-8")

    def test_deceased_requires_an_explicit_status(self):
        for status, review in (("DeCeAsEd", False), ("deceased?", True), ("deceased or living", True), ("", True)):
            self.register("", status)
            report = self.review("0 @I@ INDI\n1 REFN A", case=True)
            self.assertEqual(bool(report["register_warnings"]), review)

    family = ("0 @I@ INDI\n1 REFN A\n1 FAMS @F@\n0 @J@ INDI\n1 REFN B\n1 FAMS @F@\n"
              "0 @K@ INDI\n1 REFN C\n1 FAMC @F@\n0 @F@ FAM\n1 HUSB @I@\n1 WIFE @J@\n1 CHIL @K@")
    ties = "R1,B,spouse,A,Proven\nR2,A,parent-of,C,Probable\nR3,B,parent-of,C,corroborated\n"

    def test_opposing_grades_include_the_relationship_ids(self):
        for conflict, original in (("A,spouse-of,B,Disproven", "R1"), ("A,parent-of,C,contradicted", "R2")):
            for order in (self.ties + f"R4,{conflict}\n", f"R4,{conflict}\n" + self.ties):
                self.register(order)
                errors = self.review(self.family, case=True, code=1)["register_errors"]
                self.assertEqual(len(errors), 1)
                self.assertIn(original, errors[0])
                self.assertIn("R4", errors[0])
                self.assertIn("conflicting", errors[0])

    def test_distinct_directions_and_kinds_preserve_earlier_checks(self):
        self.register(self.ties + "R4,C,parent-of,A,Disproven\nR5,A,parent-of,C,Possible\nR6,A,parent-of,B,Proven\n")
        result = self.review(self.family, case=True)
        self.assertEqual(len(result["register_warnings"]), 1)
        self.assertIn("R6: established A parent-of B", result["register_warnings"][0])
        self.register(self.ties.replace("A,parent-of,C", "C,parent-of,A"))
        errors = self.review(self.family, case=True, code=1)["register_errors"]
        self.assertIn("A parent-of C is missing", errors[0])

    def test_duplicate_mapping_at_the_end_of_an_export(self):
        self.register(self.ties)
        report = self.review(self.family + "\n0 @Z@ INDI\n1 REFN A", case=True, code=1)
        self.assertIn("@Z@: person_id A is already mapped", report["register_errors"][0])
