"""Synthetic trees and case registers for the fifth review."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

from scripts import gedcom_check


class TestTreeReview(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tree.ged"

    def review(self, body: str, *args: str, code: int = 0) -> dict:
        original = f"0 HEAD\n1 GEDC\n2 VERS 7.0\n{body}\n0 TRLR\n"
        self.path.write_text(original, encoding="utf-8")
        with redirect_stdout(io.StringIO()) as out:
            result = gedcom_check.main([str(self.path), "--json", *args])
        self.assertEqual(result, code, out.getvalue())
        self.assertEqual(self.path.read_text(encoding="utf-8"), original)
        return json.loads(out.getvalue())

    def test_child_repetition_is_local_to_one_family(self):
        body = ("0 @C@ INDI\n1 FAMC @A@\n1 FAMC @B@\n0 @A@ FAM\n1 CHIL @C@\n"
                "0 @B@ FAM\n1 CHIL @C@\n1 CHIL @VOID@\n1 CHIL @VOID@")
        self.assertEqual(self.review(body)["reciprocity_issues"], [])
        issues = self.review(body + "\n1 CHIL @C@", code=1)["reciprocity_issues"]
        self.assertEqual(len(issues), 1)
        self.assertIn("@B@: repeated CHIL @C@ (lines 10 and 13)", issues[0])

    def test_different_people_in_one_spouse_role(self):
        body = "0 @A@ INDI\n1 FAMS @F@\n0 @B@ INDI\n1 FAMS @F@\n0 @F@ FAM"
        for role in ("HUSB", "WIFE"):
            issues = self.review(body + f"\n1 {role} @A@\n1 {role} @B@", code=1)["reciprocity_issues"]
            self.assertEqual(len(issues), 1)
            self.assertIn(f"{role} links to @A@ (line 9) and @B@ (line 10)", issues[0])
        self.assertEqual(self.review(body + "\n1 HUSB @A@\n1 WIFE @B@")["reciprocity_issues"], [])

    def test_citations_remain_local_to_each_estate_event(self):
        body = "0 @S@ SOUR\n1 TITL Register\n0 @I@ INDI\n1 DEAT\n2 SOUR @S@\n1 WILL\n1 PROB"
        self.assertEqual(self.review(body)["uncited_assertions"], ["@I@ (no name): WILL", "@I@ (no name): PROB"])
        cited = body.replace("1 WILL", "1 WILL\n2 SOUR @S@") + "\n2 SOUR @S@"
        self.assertEqual(self.review(cited)["uncited_assertions"], [])

    def test_rites_before_birth_require_disjoint_dates(self):
        body = "0 @I@ INDI\n1 BIRT\n2 DATE 1801\n1 BAPM\n2 DATE 1800\n1 CHR\n2 DATE 1800"
        warnings = self.review(body)["chronology_warnings"]
        self.assertEqual(len(warnings), 2)
        self.assertIn("baptism before birth (BAPM line 8, BIRT line 6)", warnings[0])
        self.assertIn("christening before birth (CHR line 10, BIRT line 6)", warnings[1])
        for value in ("JAN 1801", "ABT 1800", "BET 1800 AND 1801"):
            self.assertEqual(self.review(body.replace("1800", value))["chronology_warnings"], [])

    def test_time_preserves_date_comparison_without_inventing_order_within_one_day(self):
        body = ("0 @I@ INDI\n1 BIRT\n2 DATE 2 JAN 1800\n3 TIME 09:00\n"
                "1 DEAT\n2 DATE 1 JAN 1800\n3 TIME 08:00")
        self.assertIn("death before birth", self.review(body)["chronology_warnings"][0])
        self.assertEqual(self.review(body.replace("1 JAN", "2 JAN"))["chronology_warnings"], [])
        self.assertEqual(self.review(body + "\n3 PHRASE uncertain")["chronology_warnings"], [])

    def test_space_inside_record_id_blocks_comparison(self):
        baseline = self.path.with_name("baseline.ged")
        baseline.write_text("0 HEAD\n0 @I@ INDI\n0 TRLR\n", encoding="utf-8")
        for space in (" ", "\t"):
            rep = self.review(f"0 @I{space}D@ INDI", "--baseline", str(baseline), code=1)
            self.assertIn("line 4: whitespace in record XREF", rep["parse_problems"])
            self.assertEqual(rep["diff"], {"skipped": ["current line 4: parse errors"]})

    def test_privacy_cutoff_uses_last_possible_day(self):
        class Clock(date):
            @classmethod
            def today(cls):
                return cls(2026, 6, 15)

        with patch.object(gedcom_check, "date", Clock):
            for value in ("1926", "JUN 1926", "15 JUN 1926", "16 JUN 1926", "BET 1900 AND 1926"):
                notice = self.review(f"0 @I@ INDI\n1 NAME Private\n1 BIRT\n2 DATE {value}", "--privacy-years", "100")["possibly_living"]
                self.assertIn("line 7: @I@ BIRT", notice[0])
                self.assertNotIn("Private", notice[0])
            for value in ("1925", "MAY 1926", "14 JUN 1926"):
                self.assertEqual(self.review(f"0 @I@ INDI\n1 BIRT\n2 DATE {value}", "--privacy-years", "100")["possibly_living"], [])

    def test_conflicting_death_markers_keep_recent_birth_under_review(self):
        body = f"0 @I@ INDI\n1 NAME Private\n1 BIRT\n2 DATE {date.today().year - 5}"
        for first, last in (("N", "Y"), ("Y", "N")):
            notice = self.review(body + f"\n1 DEAT {first}\n1 DEAT {last}")["possibly_living"]
            self.assertEqual(len(notice), 1)
            self.assertIn("DEAT N conflicts with DEAT Y", notice[0])
            self.assertNotIn("Private", notice[0])
        self.assertEqual(self.review(body + "\n1 DEAT Y")["possibly_living"], [])

    def test_missing_tree_or_baseline_gives_role_and_exit_code(self):
        missing = str(self.path.with_name("missing.ged"))
        self.path.write_text("0 HEAD\n0 TRLR\n", encoding="utf-8")
        for role, args in (("input", [missing]), ("baseline", [str(self.path), "--baseline", missing])):
            with redirect_stderr(io.StringIO()) as err, redirect_stdout(io.StringIO()) as out:
                self.assertEqual(gedcom_check.main([*args, "--json"]), 2)
            self.assertIn(f"GEDCOM {role}", err.getvalue())
            self.assertNotIn("Traceback", err.getvalue())
            self.assertEqual(out.getvalue(), "")

    def test_check_registers_before_matching_parent_links(self):
        body = ("0 @A@ INDI\n1 REFN A\n1 FAMS @F@\n0 @B@ INDI\n1 REFN B\n1 FAMC @F@\n"
                "0 @F@ FAM\n1 HUSB @A@\n1 CHIL @B@")
        people = 'person_id,living_status,note\nA,deceased,"a,b;c"\nB,deceased,\n'
        links = 'relationship_id,person_a_id,relationship_type,person_b_id,status\nR,A,parent-of,B,"Proven"\n'
        args = ("--case-dir", str(self.path.parent))
        for persons, relations, issue in (
            (people, links, ""),
            (people, links.replace("status", "status,status").replace(',"Proven"', ',Disproven,"Proven"'), "duplicate"),
            (people.replace("note", "person_id"), links, "duplicate"),
            (people, links[:-2], "read error"),
            (people.replace("A,", "  ,"), links, "line 2 has a blank person_id"),
            (people, links.replace("R,A", ",A"), "line 2 has a blank relationship_id"),
            (people.replace("A,", '"A,C",'), links, "list separator in person_id"),
            (people, links.replace("R,A", "R;S,A"), "list separator in relationship_id"),
            (people, links.replace(",A,", ',"A,C",'), "list separator in person_a_id"),
            (people, links.replace(",B,", ",B;C,"), "list separator in person_b_id"),
        ):
            with self.subTest(issue=issue):
                self.path.with_name("person-register.csv").write_text(persons, encoding="utf-8")
                self.path.with_name("relationship-register.csv").write_text(relations, encoding="utf-8")
                result = self.review(body, *args, code=int(bool(issue)))
                self.assertEqual(result["register_warnings"], [])
                if issue:
                    self.assertIn(issue, result["register_errors"][0])
                else:
                    self.assertEqual(result["register_errors"], [])
