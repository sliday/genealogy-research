"""Fictional GEDCOM trees for the sixth review."""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path

from scripts import gedcom_check

SCRIPT = Path(gedcom_check.__file__)


class TestTreeRound6(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tree.ged"
        self.baseline = self.path.with_name("old.ged")

    @staticmethod
    def tree(body: str, version: str = "5.5.1") -> str:
        return f"0 HEAD\n1 GEDC\n2 VERS {version}\n{body}\n0 TRLR\n"

    def review(self, body: str, *, old: str | None = None, version: str = "5.5.1", code: int = 0) -> dict:
        """The first line of body is line 4 of the file."""
        self.path.write_text(self.tree(body, version), encoding="utf-8")
        args = [str(self.path)]
        if old is not None:
            self.baseline.write_text(self.tree(old, version), encoding="utf-8")
            args += ["--baseline", str(self.baseline)]
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gedcom_check.main([*args, "--json"]), code, out.getvalue())
        with redirect_stdout(io.StringIO()) as text:
            self.assertEqual(gedcom_check.main(args), code)
        self.text = text.getvalue()
        return json.loads(out.getvalue())

    def compare(self, old: str, new: str, code: int = 0) -> dict:
        return self.review(new, old=old, code=code)["diff"]

    # Privacy

    def test_a_split_login_stays_out_of_the_uncited_list(self):
        for body in ("see https://user:pa\n2 CONC ss@example.org/x", "see https://user:pass\n2 CONC @example.org/x",
                     "see https:\n2 CONC //user:pass@example.org/x", "a\n2 CONT https://example.org/x?tok\n2 CONC en=pass"):
            with self.subTest(body=body):
                found = self.review(f"0 @I1@ INDI\n1 NAME Ada /Test/\n1 EVEN {body}")["uncited_assertions"]
                self.assertNotRegex(" ".join(found) + self.text, "user:|:pa|=pass")
        found = self.review("0 @I1@ INDI\n1 EVEN Moved to M\n2 CONC ill")["uncited_assertions"]
        self.assertEqual(found, ["@I1@ (no name): EVEN Moved to M"])

    def test_a_cremation_confirms_a_death(self):
        year = date.today().year - 40
        self.assertEqual(self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE {year}\n1 CREM\n2 DATE {year + 9}")["possibly_living"], [])

    def test_people_without_a_birth_date_are_listed_as_not_assessed(self):
        """Q501"""
        report = self.review(
            "0 @I1@ INDI\n1 NAME Private One\n1 RESI\n2 DATE 2019\n"
            "0 @I2@ INDI\n1 NAME Private Kid\n1 FAMC @F1@\n"
            "0 @I3@ INDI\n1 NAME Mother Roe\n1 BIRT\n2 DATE 1960\n1 FAMS @F1@\n"
            "0 @I4@ INDI\n1 BIRT\n2 DATE (unknown)\n1 DEAT N\n"
            "0 @F1@ FAM\n1 WIFE @I3@\n1 CHIL @I2@")
        listed = report["privacy_not_assessed"]
        self.assertEqual([item.split()[2] for item in listed], ["@I1@", "@I2@", "@I4@"])
        self.assertIn("line 4: @I1@", listed[0])
        self.assertNotIn("Private", str(listed))
        self.assertEqual(report["possibly_living"], ["@I3@ Mother Roe b. 1960"])
        self.assertIn("Not assessed for privacy", self.text)
        for events in ("1 DEAT Y", "1 BURI\n2 DATE 1800", "1 CREM\n2 DATE 1800", "1 BIRT\n2 DATE 1700", "1 CHR\n2 DATE ABT 1700",
                       "1 BIRT\n1 BIRT\n2 DATE BEF 1700", "1 BIRT\n2 DATE 2015"):
            with self.subTest(events=events):
                self.assertEqual(self.review(f"0 @I@ INDI\n{events}")["privacy_not_assessed"], [])

    def test_future_dates_warn_and_do_not_confirm_a_death(self):
        """Q509"""
        person = "0 @I@ INDI\n1 NAME Private\n1 BIRT\n2 DATE 1950\n1 DEAT\n2 DATE "
        for value in ("12 MAY 2098", "2098", "AFT 2098", "BET 2098 AND 2099", "ABT 2098", "FROM 2098 TO 2099"):
            with self.subTest(value=value):
                report = self.review(person + value)
                self.assertEqual(sum("line 9: DATE is later than today" in w for w in report["format_warnings"]), 1)
                self.assertIn("line 8: @I@ DEAT lacks confirmation", report["possibly_living"][0])
        today = date.today()
        month = gedcom_check.MONTHS[today.month - 1]
        for value in (f"{today.day} {month} {today.year}", str(today.year), "1998", "BEF 2098", "BET 1998 AND 2098",
                      "@#DHEBREW@ 12 TSH 5760"):
            with self.subTest(value=value):
                report = self.review(person + value)
                self.assertNotIn("later than today", str(report["format_warnings"]))
                self.assertEqual(report["possibly_living"], [])
        nextday = today + timedelta(days=1)
        value = f"{nextday.day} {gedcom_check.MONTHS[nextday.month - 1]} {nextday.year}"
        self.assertIn("later than today", str(self.review(person + value)["format_warnings"]))
        self.assertEqual(self.review(person.replace("DEAT", "DEAT Y") + "2098")["possibly_living"], [])

    def test_comparison_names_people_newly_open_to_privacy_review(self):
        """Q518"""
        old = "0 @I1@ INDI\n1 NAME Private\n1 BIRT\n2 DATE 1950\n1 DEAT Y"
        self.assertEqual(self.compare(old, old.replace("\n1 DEAT Y", ""))["new_privacy_review"], ["@I1@"])
        self.assertIn("New people for privacy review: 1\n  - @I1@", self.text)
        undated = "0 @I1@ INDI\n1 NAME Private\n1 DEAT Y"
        self.assertEqual(self.compare(undated, undated.replace("\n1 DEAT Y", ""))["new_privacy_review"], ["@I1@"])
        living = "0 @I1@ INDI\n1 BIRT\n2 DATE 1950"
        self.assertEqual(self.compare(living, "0 @N@ NOTE Added\n" + living)["new_privacy_review"], [])
        self.assertEqual(self.compare(living, living + "\n1 DEAT Y")["new_privacy_review"], [])
        ancient = old.replace("1950", "1750")
        self.assertEqual(self.compare(ancient, ancient.replace("\n1 DEAT Y", ""))["new_privacy_review"], [])

    def test_login_tokens_are_located_and_never_printed(self):
        """Q504"""
        link = "https://example.org/a?token=abc123"
        for body, line in (
            (f"0 @S1@ SOUR\n1 TITL Mill {link}", 5),
            ("0 @S1@ SOUR\n1 TITL Mill https://example.org/a?tok\n2 CONC en=abc123", 5),
            (f"0 @S1@ SOUR\n1 NOTE First\n2 CONT Second\n2 CONT {link}", 7),
            (f"0 @S1@ SOUR\n1 NOTE First\n2 SOUR {link}", 6),
            (f"0 @I@ INDI\n1 DEAT Y\n1 EVEN {link}\n1 FACT {link}", 6),
            ("0 @S1@ SOUR\n1 WWW https://user:abc123@@example.org/a", 5),
        ):
            with self.subTest(body=body):
                report = self.review(body)
                found = [w for w in report["format_warnings"] if "login" in w]
                self.assertTrue(found[0].startswith(f"line {line}: "), found)
                self.assertEqual(len(found), body.count("abc123"))
                self.assertNotIn("abc123", json.dumps(report) + self.text)
        for url in ("https://example.org/a?page=12", "https://example.org/a?token=[hidden].", "https://example.org/a?token=",
                    "https://example.org/a?code=F12", "https://example.org/token/abc"):
            with self.subTest(url=url):
                self.assertNotIn("login", str(self.review(f"0 @S1@ SOUR\n1 TITL {url}")["format_warnings"]))

    # Citations

    def test_all_standard_events_and_attributes_need_a_citation(self):
        """Q505"""
        report = self.review(
            "0 @I@ INDI\n1 NAME Private\n2 SOUR Book\n1 DEAT Y\n2 SOUR Book\n1 EDUC Secret school\n1 FACT Secret\n"
            "1 CONF\n1 RETI\n1 RELI Secret\n1 SSN 000-00-0000\n1 FAMS @F@\n1 SEX F\n1 NOTE Text\n"
            "0 @F@ FAM\n1 WIFE @I@\n1 ENGA\n1 MARB\n1 ANUL")
        uncited = report["uncited_assertions"]
        self.assertEqual([item.split()[3] for item in uncited],
                         ["EDUC", "FACT", "CONF", "RETI", "RELI", "SSN", "ENGA", "MARB", "ANUL"])
        self.assertIn("line 9: @I@ EDUC", uncited[0])
        for detail in ("Secret", "000-00", "Private"):
            self.assertNotIn(detail, str(uncited))
        self.assertEqual(self.review("0 @I@ INDI\n1 EDUC School\n2 SOUR Book\n1 SEX M")["uncited_assertions"], [])
        old_style = self.review("0 @I@ INDI\n1 NAME A Roe\n2 SOUR Book\n1 RESI\n2 DATE 1900")
        self.assertEqual(old_style["uncited_assertions"], ["@I@ A Roe: RESI 1900"])

    # Dates

    def test_numeric_dates_are_located(self):
        """Q510"""
        for value in ("15.03.1879", "1860-01-02", "ABT 15/03/1879", "15. 03. 1879", "03.1879", "@#DJULIAN@ 15.03.1700"):
            with self.subTest(value=value):
                found = [w for w in self.review(f"0 @I@ INDI\n1 BIRT\n2 DATE {value}")["format_warnings"] if "numeric" in w]
                self.assertEqual(len(found), 1)
                self.assertIn("line 6: ", found[0])
                self.assertIn("15 MAR 1879", found[0])
        for value in ("15 MAR 1879", "1699/00", "30 JAN 1648/49", "BET 1699/00 AND 1701/02", "1860-1865", "1860-61",
                      "(15.03.1879)", "INT 1879 (15.03.1879)", "@#DHEBREW@ 15.03.5600", "FROM 1900 TO 1910", "12 B.C."):
            with self.subTest(value=value):
                self.assertNotIn("numeric", str(self.review(f"0 @I@ INDI\n1 BIRT\n2 DATE {value}")["format_warnings"]))

    def test_unknown_month_codes_on_full_dates(self):
        """Q450"""
        for value in ("12 XYZ 1881", "GREGORIAN 12 XYZ 1881", "12 March 1881", "12 TSH 1881"):
            with self.subTest(value=value):
                warnings = self.review(f"0 @I@ INDI\n1 BIRT\n2 DATE {value}")["format_warnings"]
                self.assertEqual(len([w for w in warnings if "line 6: unknown month" in w]), 1)
        for value in ("12 MAR 1881", "12 mar 1881", "XYZ 1881", "@#DHEBREW@ 12 TSH 5600", "HEBREW 12 TSH 5600",
                      "@#DFRENCH R@ 12 VEND 1800", "FRENCH_R 12 VEND 11", "JULIAN 12 MAR 1700", "(12 XYZ 1881)"):
            with self.subTest(value=value):
                self.assertNotIn("unknown month", str(self.review(f"0 @I@ INDI\n1 BIRT\n2 DATE {value}")["format_warnings"]))

    def chronology(self, body: str) -> list[str]:
        return self.review(body)["chronology_warnings"]

    def test_cremation_before_death_or_birth(self):
        """Q448"""
        body = "0 @I@ INDI\n1 DEAT\n2 DATE 1900\n1 CREM\n2 DATE "
        self.assertEqual(self.chronology(body + "1899"), ["@I@: cremation before death (CREM line 8, DEAT line 6)"])
        self.assertEqual(self.chronology(body.replace("DEAT", "BIRT") + "1899"),
                         ["@I@: cremation before birth (CREM line 8, BIRT line 6)"])
        for value in ("1900", "1901", "ABT 1899", "BEF 1900", "1899/00", "@#DJULIAN@ 1899", "JAN 1900"):
            self.assertEqual(self.chronology(body + value), [])

    def test_divorce_before_marriage(self):
        """Q449"""
        body = "0 @F@ FAM\n1 MARR\n2 DATE 1880\n1 DIV\n2 DATE "
        self.assertEqual(self.chronology(body + "1870"), ["@F@: divorce before marriage (DIV line 8, MARR line 6)"])
        for value in ("1880", "1890", "ABT 1870", "1870\n1 MARR\n2 DATE 1860", "@#DJULIAN@ 1870"):
            self.assertEqual(self.chronology(body + value), [])
        self.assertEqual(self.chronology(body.replace("DIV", "DIV N") + "1870"), [])

    def test_life_events_after_death(self):
        """Q507"""
        body = "0 @I@ INDI\n1 DEAT\n2 DATE 1850\n"
        warnings = self.chronology(body + "1 CENS\n2 DATE 1841\n1 CENS\n2 DATE 1871\n1 CHR\n2 DATE 1860")
        self.assertEqual(warnings, ["@I@: census after death (CENS line 10, DEAT line 6)",
                                    "@I@: christening after death (CHR line 12, DEAT line 6)"])
        self.assertEqual(len(self.chronology(body + "1 OCCU Miller\n2 DATE 1871\n1 RESI Mill\n2 DATE 1861")), 2)
        for events in ("1 CENS\n2 DATE 1850", "1 CENS\n2 DATE ABT 1871", "1 CENS\n2 DATE BEF 1871", "1 CENS N\n2 DATE 1871",
                       "1 WILL\n2 DATE 1851", "1 PROB\n2 DATE 1851", "1 BURI\n2 DATE 1851", "1 CREM\n2 DATE 1851",
                       "1 RESI\n2 DATE @#DJULIAN@ 1871", "1 RESI\n2 DATE FROM 1840 TO 1871", "1 CENS\n2 DATE 1849/50",
                       "1 DEAT\n2 DATE 1880\n1 CENS\n2 DATE 1871"):
            with self.subTest(events=events):
                self.assertEqual(self.chronology(body + events), [])

    @staticmethod
    def family(child: str, link: str = "", chil: str = "", role: str = "WIFE", parent: str = "1880", death: str = "1890"):
        return (f"0 @P@ INDI\n1 NAME Private\n1 BIRT\n2 DATE {parent}\n1 DEAT\n2 DATE {death}\n1 FAMS @F@\n"
                f"0 @C@ INDI\n1 BIRT\n2 DATE {child}\n1 FAMC @F@{link}\n0 @F@ FAM\n1 {role} @P@\n1 CHIL @C@{chil}")

    def test_child_born_before_parent_or_after_mothers_death(self):
        """Q506"""
        self.assertEqual(self.chronology(self.family("1850")),
                         ["@C@: born before parent @P@ (BIRT line 13, @P@ BIRT line 7)"])
        self.assertEqual(len(self.chronology(self.family("1850", role="HUSB"))), 1)
        self.assertEqual(self.chronology(self.family("1892")),
                         ["@C@: born after the death of mother @P@ (BIRT line 13, @P@ DEAT line 9)"])
        self.assertEqual(self.chronology(self.family("1892", role="HUSB")), [])
        for change in ({"child": "1890"}, {"child": "1880"}, {"child": "ABT 1850"},
                       {"child": "1879/80"}, {"child": "@#DJULIAN@ 1850"},
                       {"child": "1850", "link": "\n2 STAT challenged"}, {"child": "1850", "link": "\n2 STAT disproven"},
                       {"child": "1850", "link": "\n2 PEDI adopted"}, {"child": "1892", "link": "\n2 PEDI foster"},
                       {"child": "1850", "link": "\n1 ADOP\n2 FAMC @F@"}, {"child": "1850", "chil": "\n2 _MREL Step"},
                       {"child": "1850", "link": "\n2 _MREL step"}):
            with self.subTest(change=change):
                self.assertEqual(self.chronology(self.family(**change)), [])
        for change in ({"child": "BEF 1870"}, {"child": "1850", "parent": "AFT 1880"}):
            with self.subTest(change=change):
                self.assertEqual(self.chronology(self.family(**change)), ["@C@: born before parent @P@ (BIRT line 13, @P@ BIRT line 7)"])
        self.assertEqual(len(self.chronology(self.family("1850", link="\n2 PEDI birth", chil="\n2 _MREL Natural"))), 1)

    # Structure

    def test_competing_version_lines(self):
        """Q451"""
        self.path.write_text("0 HEAD\n1 SOUR App\n2 VERS 9.1\n1 GEDC\n2 VERS 5.5.1\n2 VERS 7.0\n0 TRLR\n", encoding="utf-8")
        warnings = gedcom_check.analyze(self.path, 100)["format_warnings"]
        self.assertEqual(len(warnings), 1)
        self.assertIn("line 6: GEDC VERS 7.0 conflicts with 5.5.1 on line 5", warnings[0])
        for gedc in ("2 VERS 5.5.1", "2 VERS 5.5.1\n2 VERS 5.5.1", "2 VERS 5.5.1\n2 FORM LINEAGE-LINKED\n3 VERS 5.5"):
            self.path.write_text(f"0 HEAD\n1 SOUR App\n2 VERS 9.1\n1 GEDC\n{gedc}\n0 TRLR\n", encoding="utf-8")
            self.assertEqual(gedcom_check.analyze(self.path, 100)["format_warnings"], [])

    def test_note_text_read_as_a_tag(self):
        """Q512"""
        report = self.review("0 @I@ INDI\n1 NOTE He moved on\n1 May 1850 to Mill town\n2 sons and a daughter died")
        found = [w for w in report["format_warnings"] if "capitals" in w]
        self.assertEqual([w.split(":")[0] for w in found], ["line 6", "line 7"])
        for word in ("May", "Mill", "sons", "daughter"):
            self.assertNotIn(word.casefold(), str(report["format_warnings"]).casefold())
        clean = self.review("0 @I@ INDI\n1 NOTE He moved on\n2 CONT 1 May 1850\n1 _Custom value\n1 _milt Army")
        self.assertEqual(clean["format_warnings"], [])

    def test_repeated_personal_link_to_one_family(self):
        """Q447"""
        body = "0 @I@ INDI\n1 {0} @A@\n1 {0} @B@{1}\n0 @A@ FAM\n1 {2} @I@\n0 @B@ FAM\n1 {2} @I@"
        for tag, role in (("FAMS", "WIFE"), ("FAMC", "CHIL")):
            self.assertEqual(self.review(body.format(tag, "", role))["reciprocity_issues"], [])
            issues = self.review(body.format(tag, f"\n1 {tag} @A@", role), code=1)["reciprocity_issues"]
            self.assertEqual(issues, [f"@I@: repeated {tag} @A@ (lines 5 and 7)"])
        for extra in ("\n1 FAMC @A@\n2 STAT disproven", "\n1 FAMC @A@\n2 PEDI adopted"):
            self.assertEqual(self.review(body.format("FAMC", extra, "CHIL"))["reciprocity_issues"], [])
        self.assertEqual(self.review("0 @I@ INDI\n1 FAMS @VOID@\n1 FAMS @VOID@", version="7.0")["reciprocity_issues"], [])

    def test_two_family_records_for_one_couple(self):
        """Q517"""
        people = "0 @I1@ INDI\n1 FAMS @F1@\n1 FAMS @F2@\n0 @I2@ INDI\n1 FAMS @F1@\n1 FAMS @F2@\n"
        body = people + "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n0 @F2@ FAM\n1 HUSB @I1@\n1 WIFE @I2@"
        found = [w for w in self.review(body)["format_warnings"] if "same couple" in w]
        self.assertEqual(len(found), 1)
        self.assertIn("line 13: @F2@", found[0])
        self.assertIn("@F1@", found[0])
        self.assertIn("remarriage", found[0])
        half = ("0 @I1@ INDI\n1 FAMS @F1@\n1 FAMS @F2@\n0 @I2@ INDI\n1 FAMS @F1@\n"
                "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n0 @F2@ FAM\n1 HUSB @I1@")
        self.assertNotIn("same couple", str(self.review(half)["format_warnings"]))
        both_half = "0 @I1@ INDI\n1 FAMS @F1@\n1 FAMS @F2@\n0 @F1@ FAM\n1 HUSB @I1@\n0 @F2@ FAM\n1 HUSB @I1@"
        self.assertNotIn("same couple", str(self.review(both_half)["format_warnings"]))

    def test_names_outside_the_console_code_page(self):
        """Q522"""
        name = "Jan \u0141uk"
        self.path.write_text(self.tree(f"0 @I@ INDI\n1 NAME {name}\n2 SOUR {name}"), encoding="utf-8")
        for encoding in ("cp1252", "utf-8"):
            env = {**os.environ, "PYTHONIOENCODING": encoding}
            for args in ([], ["--json"], ["--list-sources"], ["--list-sources", "--json"]):
                with self.subTest(encoding=encoding, args=args):
                    run = subprocess.run([sys.executable, str(SCRIPT), str(self.path), *args], env=env, capture_output=True)
                    self.assertEqual((run.returncode, run.stderr), (0, b""))
                    text = run.stdout.decode(encoding)
                    self.assertIn("Jan \\u0141uk" if encoding == "cp1252" else name, text)
                    if "--json" in args:
                        self.assertIn(name, json.dumps(json.loads(text), ensure_ascii=False))

    # Comparison

    person = "0 @I1@ INDI\n1 NAME A /Roe/\n1 BIRT\n2 DATE 1850\n2 SOUR @S1@\n2 SOUR @S2@\n1 DEAT\n2 DATE 1900\n2 SOUR @S1@"
    sources = "\n0 @S1@ SOUR\n1 TITL One\n0 @S2@ SOUR\n1 TITL Two"

    def test_identical_trees_compare_quietly(self):
        """Q456, Q457, Q502, Q503 and Q518 together"""
        body = (self.person + self.sources + "\n0 @I2@ INDI\n1 NAME Kid\n1 BIRT\n2 DATE 2015\n1 RESI\n1 RESI\n1 NOTE @X@\n"
                "0 @I3@ INDI\n1 EDUC\n1 FAMS @F@\n0 @F@ FAM\n1 HUSB @I2@")
        result = self.compare(body, body, code=1)
        self.assertLessEqual({"id_reused", "removed_facts", "new_privacy_review"}, set(result))
        self.assertEqual({key: value for key, value in result.items() if value}, {})

    def test_reused_id_names_both_people(self):
        """Q503"""
        old = "0 @I1@ INDI\n1 NAME A /Roe/\n1 BIRT\n2 DATE 1850"
        found = self.compare(old, "0 @I1@ INDI\n1 NAME Zed /Quill/\n1 BIRT\n2 DATE 1700")
        self.assertEqual(found["changed"], ["@I1@ INDI Zed Quill"])
        self.assertEqual(len(found["id_reused"]), 1)
        for part in ("@I1@", "A Roe", "Zed Quill", "possible different person"):
            self.assertIn(part, found["id_reused"][0])
        self.assertIn("Possible different person under one ID: 1", self.text)
        for name, birth in (("Zed /Quill/", "1850"), ("A /Roe/", "1700"), ("A  /ROE/", "1700"), ("A Maria /Roe/", "1851"),
                            ("Zed /Quill/", "12 MAR 1850"), ("Zed /Quill/", "ABT 1700"), ("Zed /Quill/", "1699/00"),
                            ("Zed /Quill/\n1 NAME A /Roe/", "1700")):
            with self.subTest(name=name, birth=birth):
                self.assertEqual(self.compare(old, f"0 @I1@ INDI\n1 NAME {name}\n1 BIRT\n2 DATE {birth}")["id_reused"], [])

    def test_repeated_uncited_event_is_counted(self):
        """Q457"""
        old = "0 @I1@ INDI\n1 NAME A Roe\n1 RESI\n2 DATE 1900\n2 PLAC Mill"
        event = "\n1 RESI\n2 DATE 1900\n2 PLAC Mill"
        self.assertEqual(self.compare(old, old + event)["new_uncited"], ["@I1@ A Roe: RESI 1900"])
        self.assertEqual(self.compare(old + event, old + event)["new_uncited"], [])
        self.assertEqual(self.compare(old + event, old)["new_uncited"], [])

    def test_shifted_lines_do_not_renew_old_problems(self):
        """Q456"""
        old = "0 @I1@ INDI\n1 NOTE @X@\n1 NAME A\n2 SOUR\n0 @I2@ INDI\n1 NOTE @I1@"
        shifted = "0 @S@ SOUR\n1 TITL Book\n" + old
        result = self.compare(old, shifted, code=1)
        self.assertEqual({key: value for key, value in result.items() if value}, {"added": ["@S@ SOUR"]})
        for extra in ("\n1 NOTE @Y@", "\n1 NOTE @X@"):
            found = self.compare(old, shifted + extra, code=1)["new_dangling"]
            self.assertEqual(len(found), 1)
            self.assertIn("line 12: INDI @I2@", found[0])

    def test_lost_events_and_citations_are_named(self):
        """Q502"""
        old = self.person + self.sources
        self.assertEqual(self.compare(old, old.replace("2 SOUR @S2@\n", ""))["removed_facts"], ["@I1@: BIRT citation @S2@"])
        self.assertEqual(self.compare(old, old.replace("\n1 DEAT\n2 DATE 1900\n2 SOUR @S1@", ""))["removed_facts"],
                         ["@I1@: DEAT (baseline line 10)"])
        self.assertIn("Facts or citations removed: 1", self.text)
        for before, after in (("2 DATE 1850", "2 DATE 1851"), ("NAME A", "NAME B"), ("2 DATE 1900", "2 DATE 1900\n2 PLAC Mill"),
                              ("1 DEAT", "1 RESI\n1 DEAT"), ("2 SOUR @S1@\n2 SOUR @S2@", "2 SOUR @S2@\n2 SOUR @S1@")):
            with self.subTest(after=after):
                self.assertEqual(self.compare(old, old.replace(before, after, 1))["removed_facts"], [])
        homes = "0 @I1@ INDI\n1 SOUR @S1@\n1 RESI\n2 DATE 1901\n1 RESI\n2 DATE 1902\n2 SOUR Private text" + self.sources
        self.assertEqual(self.compare(homes, homes.replace("1 RESI\n2 DATE 1901\n", ""))["removed_facts"],
                         ["@I1@: RESI (baseline line 6)"])
        self.assertEqual(self.compare(homes, homes.replace("1 SOUR @S1@\n", ""))["removed_facts"], ["@I1@: record citation @S1@"])
        self.assertEqual(self.compare(homes, homes.replace("Private text", "Private words"))["removed_facts"], [])
        self.assertEqual(self.compare(homes, homes.replace("\n2 SOUR Private text", ""))["removed_facts"],
                         ["@I1@: RESI citation in plain text"])


    def test_unusable_dates_leave_privacy_open(self):
        """Q501"""
        for body in ("1 BIRT\n2 DATE 0000", f"1 DEAT\n2 DATE {date.today().year + 70}\n2 PLAC Mill"):
            with self.subTest(body=body):
                self.assertEqual(len(self.review(f"0 @I1@ INDI\n{body}")["privacy_not_assessed"]), 1)
        report = self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE 2000\n1 DEAT\n2 PLAC Mill\n2 DATE {date.today().year + 70}")
        self.assertEqual(len(report["possibly_living"]), 1)

    def test_details_lost_from_a_kept_event(self):
        """Q502"""
        old = "0 @I1@ INDI\n1 BIRT\n2 DATE 1800\n2 PLAC Mill\n1 DEAT Y"
        self.assertEqual(self.compare(old, old.replace("2 DATE 1800\n", ""))["removed_facts"], ["@I1@: BIRT DATE"])
        self.assertEqual(self.compare(old, old.replace("PLAC Mill", "PLAC"))["removed_facts"], ["@I1@: BIRT PLAC"])
        self.assertEqual(self.compare(old, old.replace("1800", "ABT 1801"))["removed_facts"], [])

    def test_long_notes_stay_fast(self):
        """Q504"""
        note = gedcom_check.Node(1, None, "NOTE", "https://example.org/?token=", 1)
        note.children = [gedcom_check.Node(2, None, "CONC", "x" * 200, n) for n in range(2, 6000)]
        self.assertEqual(gedcom_check._login_link_lines(note), [1])

    def test_an_empty_source_record_covers_nothing(self):
        """Q513"""
        body = "0 @I1@ INDI\n1 NAME Ann /Mill/\n2 SOUR @S1@\n0 @S1@ SOUR"
        for extra in ("", "\n1 CHAN\n2 DATE 1 JAN 2020\n1 RIN 7", "\n1 TITL"):
            with self.subTest(extra=extra):
                self.assertEqual(self.review(body + extra)["uncited_assertions"],
                                 ["line 5: @I1@ NAME without a usable SOUR"])
        for good in (body + "\n1 TITL Register", body + "\n1 REPO @R1@\n0 @R1@ REPO",
                     body.replace("SOUR @S1@\n0", "SOUR Act 12\n0"),
                     body.replace("@S1@\n0", "@S1@\n3 PAGE f. 3\n0")):
            with self.subTest(good=good):
                self.assertEqual(self.review(good)["uncited_assertions"], [])


if __name__ == "__main__":
    unittest.main()
