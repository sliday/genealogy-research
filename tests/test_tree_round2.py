"""Synthetic GEDCOM integrity, source and privacy checks."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

from scripts import gedcom_check


class TestGedcomIntegrity(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tree.ged"

    def check(self, records: str, expected: int = 0, version: str = "7.0") -> dict:
        text = f"0 HEAD\n1 GEDC\n2 VERS {version}\n{records}\n0 TRLR\n" if version else records
        self.path.write_text(text, encoding="utf-8")
        with redirect_stdout(io.StringIO()) as output:
            code = gedcom_check.main([str(self.path), "--json"])
        self.assertEqual(self.path.read_text(encoding="utf-8"), text)
        self.assertEqual(code, expected, output.getvalue())
        return json.loads(output.getvalue())

    def test_bad_input_fails_without_echoing_text(self):
        for data, line in (
            ("", 1), ("  \n\t", 1), ("0 HEAD\nPrivate text\n0 TRLR", 2),
            ("0 HEAD\n2 GEDC\n0 TRLR", 2), ("1 NAME Private", 1),
        ):
            with self.subTest(data=data):
                errors = self.check(data, 1, version="")["parse_problems"]
                self.assertIn(f"line {line}:", errors[0])
                self.assertNotIn("Private", str(errors))

    def test_malformed_family_links_and_void(self):
        for root, tag in (("INDI", "FAMC"), ("INDI", "FAMS"), ("FAM", "CHIL"),
                          ("FAM", "HUSB"), ("FAM", "WIFE")):
            for value in ("", "Private", "@@", "@A@ @B@", "@#DATE@"):
                with self.subTest(tag=tag, value=value):
                    report = self.check(f"0 @X@ {root}\n1 {tag} {value}", 1)
                    self.assertIn(f"line 5: {root} {tag}", report["parse_problems"][0])
                    self.assertNotIn("Private", str(report["parse_problems"]))
        self.check("0 @I@ INDI\n1 FAMS @VOID@\n0 @F@ FAM\n1 HUSB @VOID@\n1 CHIL @VOID@")
        self.check("0 @I@ INDI\n1 FAMS @VOID@", 1, "5.5.1")

    def test_identity_hints_and_missing_references(self):
        records = "0 INDI\n0 FAM"
        for version in ("5.5", "5.5.1"):
            errors = self.check(records, 1, version)["parse_problems"]
            self.assertEqual(errors, ["line 4: INDI has no XREF", "line 5: FAM has no XREF"])
        hints = self.check(records)["format_warnings"]
        self.assertEqual(len(hints), 2)
        self.assertIn("line 4: INDI", hints[0])
        self.assertIn("line 5: FAM", hints[1])
        self.assertTrue(self.check(records + "\n1 CHIL @missing@", 1)["dangling_references"])

    def test_conflicting_roles_despite_reciprocal_links(self):
        for role, back in (("WIFE", ""), ("CHIL", "1 FAMC @F@\n")):
            report = self.check(
                f"0 @I@ INDI\n1 NAME Private\n1 FAMS @F@\n{back}"
                f"0 @F@ FAM\n1 HUSB @I@\n1 {role} @I@", 1,
            )
            issues = report["reciprocity_issues"]
            self.assertEqual(len(issues), 1)
            self.assertIn("HUSB (line ", issues[0])
            self.assertIn(f"{role} (line ", issues[0])
            self.assertNotIn("Private", issues[0])

    def test_distinct_roles_across_families_and_nested_event_ages(self):
        self.check(
            "0 @I@ INDI\n1 FAMS @A@\n1 FAMC @B@\n2 PEDI ADOPTED\n"
            "0 @A@ FAM\n1 WIFE @I@\n1 MARR\n2 WIFE\n3 AGE 24y\n"
            "0 @B@ FAM\n1 CHIL @I@"
        )

    def test_citation_content_and_null_pointer(self):
        for source in ("", " @VOID@", " @VOID@\n3 QUAY 2", " @VOID@\n3 PAGE  "):
            report = self.check(f"0 @I@ INDI\n1 NAME Private\n2 SOUR{source}")
            self.assertEqual(report["uncited_assertions"], ["line 5: @I@ NAME without a usable SOUR"])
        report = self.check(
            "0 @I@ INDI\n1 BIRT\n2 SOUR @VOID@\n3 PAGE Test register, act 2\n"
            "1 NAME Test\n2 SOUR\n2 SOUR @S@\n0 @S@ SOUR\n1 TITL Book"
        )
        self.assertEqual(report["uncited_assertions"], [])
        inline = self.check("0 @I@ INDI\n1 BIRT\n2 SOUR\n3 CONT Test register", version="5.5.1")
        self.assertEqual(inline["uncited_assertions"], [])

    def test_negative_death_statement_keeps_privacy_review_open(self):
        recent = f"0 @I@ INDI\n1 NAME Private\n1 BIRT\n2 DATE {date.today().year - 5}\n1 DEAT N"
        living = self.check(recent)["possibly_living"]
        self.assertEqual(len(living), 1)
        self.assertIn("line 8: @I@ DEAT N", living[0])
        self.assertNotIn("Private", living[0])
        for event in ("1 BURI Y", "1 DEAT Y", "1 DEAT\n2 DATE 2026"):
            self.assertEqual(self.check(recent + "\n" + event)["possibly_living"], [])
