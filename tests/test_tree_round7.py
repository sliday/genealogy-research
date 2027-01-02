"""Fictional GEDCOM trees for the seventh review."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import gedcom_check


class TestTreeRound7(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tree.ged"
        self.baseline = self.path.with_name("old.ged")

    @staticmethod
    def tree(body: str, version: str = "5.5.1") -> str:
        return f"0 HEAD\n1 GEDC\n2 VERS {version}\n{body}\n0 TRLR\n"

    def run_main(self, *args: str, code: int = 0) -> dict:
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gedcom_check.main([str(self.path), *args, "--json"]), code, out.getvalue())
        with redirect_stdout(io.StringIO()) as text:
            self.assertEqual(gedcom_check.main([str(self.path), *args]), code)
        self.text = text.getvalue()
        return json.loads(out.getvalue())

    def review(self, body: str, *, old: str | None = None, version: str = "5.5.1", code: int = 0) -> dict:
        """The first line of body is line 4 of the file."""
        self.path.write_text(self.tree(body, version), encoding="utf-8")
        if old is None:
            return self.run_main(code=code)
        self.baseline.write_text(self.tree(old, version), encoding="utf-8")
        return self.run_main("--baseline", str(self.baseline), code=code)

    def compare(self, old: str, new: str, **options) -> dict:
        return self.review(new, old=old, **options)["diff"]

    def raw(self, data: bytes, code: int = 0) -> list[str]:
        self.path.write_bytes(data)
        return self.run_main(code=code)["format_warnings"]

    def date_warnings(self, value: str, version: str = "5.5.1") -> list[str]:
        found = self.review(f"0 @I@ INDI\n1 RESI\n2 DATE {value}", version=version)["format_warnings"]
        return [w for w in found if "importer support" not in w]

    # Registers

    def test_empty_register_rows_are_skipped(self):
        """Q620"""
        self.path.write_text(self.tree("0 @I@ INDI\n1 REFN A"), encoding="utf-8")
        case = self.path.parent
        (case / "relationship-register.csv").write_text(
            "relationship_id,person_a_id,relationship_type,person_b_id,status\n,,,,\n", encoding="utf-8")
        people = case / "person-register.csv"
        for rows, errors in ((",,\n", 0), (" , ,\n,,\n", 0), (",Ada Roe,\n", 1), ("B,Ada\n", 1)):
            with self.subTest(rows=rows):
                people.write_text("person_id,name,living_status\nA,Jo,deceased\n" + rows, encoding="utf-8")
                self.assertEqual(len(self.run_main("--case-dir", str(case), code=errors)["register_errors"]), errors)

    # Comparison

    family = ("0 @I1@ INDI\n1 NAME Kid\n1 FAMC @F1@\n0 @P1@ INDI\n1 FAMS @F1@\n0 @P2@ INDI\n1 FAMS @F2@\n"
              "0 @F1@ FAM\n1 HUSB @P1@\n1 CHIL @I1@\n0 @F2@ FAM\n1 HUSB @P2@")

    def test_moved_family_links_are_named(self):
        """Q604"""
        moved = self.family.replace("FAMC @F1@", "FAMC @F2@").replace("\n1 CHIL @I1@", "") + "\n1 CHIL @I1@"
        self.assertEqual(self.compare(self.family, moved)["removed_facts"],
                         ["@F1@: CHIL @I1@ (baseline line 13). Now FAMC @F2@", "@I1@: FAMC @F1@ (baseline line 6). Now FAMC @F2@"])
        gone = self.family.replace("\n1 FAMC @F1@", "").replace("\n1 CHIL @I1@", "")
        self.assertEqual(self.compare(self.family, gone)["removed_facts"],
                         ["@F1@: CHIL @I1@ (baseline line 13)", "@I1@: FAMC @F1@ (baseline line 6)"])
        reordered = self.family.replace("1 HUSB @P1@\n1 CHIL @I1@", "1 CHIL @I1@\n1 HUSB @P1@")
        self.assertEqual(self.compare(self.family, reordered)["removed_facts"], [])
        self.assertEqual(self.compare(gone, self.family)["removed_facts"], [])

    def test_new_warnings_are_separate_from_inherited_ones(self):
        """Q099"""
        bad = "0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n1 DEAT\n2 DATE 1840\n1 RESI\n2 DATE 1.2.1845\n2 NOTE " + "x" * 260
        julian = "\n0 @I2@ INDI\n1 RESI\n2 DATE @#DJULIAN@ 1845\n0 @I3@ INDI\n1 RESI\n2 DATE @#DJULIAN@ 1846"
        shifted = "0 @S@ SOUR\n1 TITL Book\n" + (bad + julian + "\n0 @I4@ INDI").replace(" @#DJULIAN@ 1846", " 1846") + "\n1 SEX F"
        result = self.compare(bad + julian + "\n0 @I4@ INDI", shifted.replace("x" * 260, "x" * 270))
        self.assertEqual((result["new_format_warnings"], result["new_chronology_warnings"]), ([], []))
        self.assertNotIn("New format warnings", self.text)
        clean = "0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n1 DEAT\n2 DATE 1890"
        result = self.compare(clean, clean.replace("1890", "1840") + "\n1 RESI\n2 DATE 1.2.1838")
        self.assertEqual(result["new_chronology_warnings"], ["@I1@: death before birth (DEAT line 8, BIRT line 6)"])
        self.assertEqual(len(result["new_format_warnings"]), 1)
        self.assertIn("line 10: numeric", result["new_format_warnings"][0])
        self.assertIn("New chronology warnings: 1", self.text)
        swap = "0 @I1@ INDI\n1 RESI\n2 DATE {}\n0 @I2@ INDI\n1 RESI\n2 DATE {}"
        found = self.compare(swap.format("1.2.1845", "1846"), swap.format("1845", "1.2.1846"))["new_format_warnings"]
        self.assertEqual([w.split(":")[0] for w in found], ["line 9"])

    def test_lost_custom_tags_and_their_sources_are_named(self):
        """Q011"""
        old = ("0 @I1@ INDI\n1 _DNA y\n2 SOUR @S1@\n1 BIRT\n2 _PRIM Y\n1 _UID 7\n0 @S1@ SOUR\n1 TITL One\n1 _APID 4\n"
               "0 @O1@ OBJE\n1 FILE a.jpg\n1 _CROP 5")
        self.assertEqual(self.compare(old, old.replace("1 _DNA y\n2 SOUR @S1@\n", ""))["removed_facts"],
                         ["@I1@: _DNA (baseline line 5)"])
        self.assertEqual(self.compare(old, old.replace("2 SOUR @S1@\n", ""))["removed_facts"], ["@I1@: _DNA citation @S1@"])
        self.assertEqual(self.compare(old, old.replace("\n2 _PRIM Y", ""))["removed_facts"],
                         ["@I1@: BIRT _PRIM (baseline line 8)"])
        self.assertIn("@S1@: _APID", str(self.compare(old, old.replace("\n1 _APID 4", ""))["removed_facts"]))
        self.assertEqual(self.compare(old, old.replace("\n1 _CROP 5", ""))["removed_facts"], ["@O1@: _CROP (baseline line 15)"])
        for before, after in (("_DNA y", "_DNA n"), ("1 _UID 7", "1 _UID 7\n1 _NEW 1"), ("FILE a", "FILE b")):
            self.assertEqual(self.compare(old, old.replace(before, after))["removed_facts"], [])

    def test_lost_page_references_are_named(self):
        """Q605"""
        old = ("0 @I1@ INDI\n1 BIRT\n2 SOUR @S1@\n3 PAGE act 14, f. 3\n1 SOUR @S1@\n2 PAGE f. 9\n0 @S1@ SOUR\n1 TITL One")
        self.assertEqual(self.compare(old, old.replace("\n3 PAGE act 14, f. 3", ""))["removed_facts"],
                         ["@I1@: BIRT citation @S1@ PAGE (baseline line 7)"])
        self.assertEqual(self.compare(old, old.replace("PAGE f. 9", "PAGE"))["removed_facts"],
                         ["@I1@: record citation @S1@ PAGE (baseline line 9)"])
        self.assertEqual(self.compare(old, old.replace("f. 3", "f. 4"))["removed_facts"], [])
        self.assertEqual(self.compare(old, old.replace("\n2 SOUR @S1@\n3 PAGE act 14, f. 3", ""))["removed_facts"],
                         ["@I1@: BIRT citation @S1@"])

    def test_a_lost_citation_does_not_hide_a_lost_page(self):
        """Q605"""
        old = ("0 @I1@ INDI\n1 BIRT\n2 SOUR @S1@\n3 QUAY 1\n2 SOUR @S1@\n3 PAGE act 14\n3 QUAY 3\n0 @S1@ SOUR\n1 TITL One")
        first, page = "\n2 SOUR @S1@\n3 QUAY 1", "\n3 PAGE act 14"
        citation = "@I1@: BIRT citation @S1@"
        for new, lost in (
            (old.replace(first, "").replace(page, ""), [citation, f"{citation} PAGE (baseline line 9)"]),
            (old.replace(first, ""), [citation]),
            (old.replace(first, "").replace("act 14", "act 15"), [citation]),
            (old.replace("\n2 SOUR @S1@\n3 PAGE act 14\n3 QUAY 3", ""), [citation]),
            (old.replace("QUAY 1", "QUAY 2").replace("QUAY 3", "QUAY 1"), []),
        ):
            with self.subTest(new=new):
                self.assertEqual(self.compare(old, new)["removed_facts"], lost)

    def test_lost_notes_are_named_without_text(self):
        """Q606"""
        old = "0 @I1@ INDI\n1 BIRT\n2 NOTE The clerk wrote Rowe\n1 NOTE Emigrated twice\n2 CONT Then back\n1 NOTE @N1@\n0 @N1@ NOTE Shared"
        new = old.replace("\n2 NOTE The clerk wrote Rowe", "").replace("\n1 NOTE Emigrated twice\n2 CONT Then back", "")
        self.assertEqual(self.compare(old, new)["removed_facts"],
                         ["@I1@: BIRT NOTE (baseline line 6)", "@I1@: NOTE (baseline line 7)"])
        for word in ("clerk", "Emigrated"):
            self.assertNotIn(word, self.text)
        self.assertEqual(self.compare(old, old.replace("twice", "once"))["removed_facts"], [])
        self.assertEqual(self.compare(old, old.replace("1 NOTE @N1@", "1 SNOTE @N1@"), code=1)["removed_facts"], [])

    def test_details_lost_from_a_source_or_repository(self):
        """Q607"""
        old = ("0 @S1@ SOUR\n1 TITL Register\n1 AUTH Parish\n1 REPO @R1@\n1 CHAN\n2 DATE 1 JAN 2020\n"
               "0 @R1@ REPO\n1 NAME Archive\n1 ADDR Mill")
        self.assertEqual(self.compare(old, old.replace("1 AUTH Parish\n", ""))["removed_facts"], ["@S1@: AUTH"])
        self.assertEqual(self.compare(old, old.replace("AUTH Parish", "AUTH"))["removed_facts"], ["@S1@: AUTH"])
        self.assertEqual(self.compare(old, old.replace("\n1 ADDR Mill", ""))["removed_facts"], ["@R1@: ADDR"])
        for before, after in (("Parish", "Town"), ("1 CHAN\n2 DATE 1 JAN 2020\n", ""), ("1 ADDR", "1 WWW x\n1 ADDR")):
            self.assertEqual(self.compare(old, old.replace(before, after))["removed_facts"], [])

    def test_records_without_an_id_limit_the_comparison(self):
        """Q290"""
        old = "0 @I1@ INDI\n1 NAME Ann\n0 INDI\n1 NAME Secret"
        limits = self.compare(old, "0 @I1@ INDI\n1 NAME Ann", version="7.0")["comparison_limits"]
        self.assertEqual(limits, [
            "baseline: compared 1 of 2 records by ID. No ID: 1 INDI, first at line 6. Compare them by hand.",
            "current: compared 1 of 1 records by ID."])
        self.assertIn("Limits of this comparison: 2", self.text)
        self.assertEqual(self.compare(self.family, self.family)["comparison_limits"], [])

    # Bytes

    def test_declared_character_set_is_compared_with_the_bytes(self):
        """Q618"""
        text = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR {}\n0 @I@ INDI\n1 NAME {}\n0 TRLR\n"
        for char, name, encoding in (("UTF-8", "M\u00fcller", "latin-1"), ("ANSEL", "M\u00fcller", "utf-8"),
                                     ("ANSI", "\u0416\u0443\u043a", "utf-8"), ("UTF-8", "M\u00fcller", "utf-16")):
            with self.subTest(char=char, encoding=encoding):
                found = self.raw(text.format(char, name).encode(encoding))
                self.assertEqual(len(found), 1, found)
                self.assertIn(f"line 4: CHAR says {char}", found[0])
        self.assertIn("first at line 6", self.raw(text.format("UTF-8", "M\u00fcller").encode("latin-1"))[0])
        for char, name, encoding in (("UTF-8", "\u0141uk", "utf-8"), ("UTF-8", "\u0416\u0443\u043a", "utf-8-sig"),
                                     ("ANSEL", "Muller", "utf-8"), ("ANSI", "M\u00fcller", "latin-1"),
                                     ("UNICODE", "M\u00fcller", "utf-16"), ("ASCII", "Muller", "ascii"),
                                     ("UTF-8", "Muller", "ascii")):
            with self.subTest(char=char, encoding=encoding):
                self.assertEqual(self.raw(text.format(char, name).encode(encoding)), [])

    def test_unreadable_bytes_are_located(self):
        """Q340"""
        good = b"\xef\xbb\xbf" + self.tree("0 @I@ INDI\n1 NAME M\u00fcller").encode("utf-8")
        bad = good.replace(b"M\xc3", b"\xffM\xc3")
        found = self.raw(bad)
        self.assertEqual(len(found), 1)
        self.assertIn("line 5: some bytes are not UTF-8", found[0])
        self.assertEqual(self.raw(good), [])
        self.baseline.write_bytes(bad)
        limits = self.run_main("--baseline", str(self.baseline))["diff"]["comparison_limits"]
        self.assertEqual(len(limits), 1)
        self.assertIn("baseline: 1 line(s) hold bytes that are not UTF-8, first at line 5", limits[0])

    # Privacy

    def test_a_death_field_that_says_living_keeps_the_review_open(self):
        """Q601"""
        born = "0 @I@ INDI\n1 NAME Private\n1 BIRT\n2 DATE 1990\n"
        for death in ("1 DEAT\n2 DATE (living)", "1 DEAT\n2 DATE Living", "1 DEAT\n2 PLAC Living", "1 DEAT\n2 DATE (Still alive)",
                      "1 DEAT\n2 PLAC [living]\n2 DATE 1999", "1 DEAT Y\n2 DATE living", "1 DEAT Living\n2 DATE 2019",
                      "1 DEAT\n2 DATE INT 2019 (alive then)", "1 DEAT\n2 DATE \u017cyje", "1 DEAT\n2 DATE \u0436\u0438\u0432\u0430",
                      "1 DEAT\n2 DATE lebt", "1 DEAT\n2 PLAC Mill\n2 DATE\n3 PHRASE Living", "1 DEAT\n2 DATE living\n1 BURI\n2 PLAC Mill"):
            with self.subTest(death=death):
                notice = self.review(born + death)["possibly_living"]
                self.assertEqual(notice, ["line 8: @I@ DEAT says living. Review privacy."])
                undated = self.review("0 @I@ INDI\n" + death)
                self.assertEqual(len(undated["privacy_not_assessed"]), 1)
        for death in ("1 DEAT\n2 PLAC Living Springs", "1 DEAT\n2 DATE 1999", "1 DEAT Y",
                      "1 DEAT\n2 PLAC \u017bywiec", "1 DEAT\n2 PLAC \u0416\u0438\u0432\u043e\u0442\u0438\u043d\u043e",
                      "1 DEAT\n2 PLAC Lebus"):
            with self.subTest(death=death):
                report = self.review(born + death)
                self.assertEqual((report["possibly_living"], report["privacy_not_assessed"]), ([], []))

    def test_a_dated_death_with_a_cause_confirms_the_death(self):
        """Q602"""
        born = "0 @I@ INDI\n1 BIRT\n2 DATE 1930\n"
        for death in ("1 DEAT Heart failure\n2 DATE 5 MAY 1990\n2 PLAC Mill", "1 BURI Oak Hill\n2 DATE 8 MAY 1990",
                      "1 DEAT zawa\u0142 serca\n2 DATE 1990", "1 DEAT \u0442\u0438\u0444\n2 DATE 1990", "1 DEAT Herzschlag\n2 DATE ABT 1990",
                      "1 DEAT zmarł na raka\n2 DATE 1990", "1 DEAT killed in action\n2 DATE 1944", "1 DEAT погиб\n2 DATE 1944"):
            with self.subTest(death=death):
                self.assertEqual(self.review(born + death)["possibly_living"], [])
        for death in ("1 DEAT N\n2 DATE 1990", "1 DEAT n", "1 DEAT Heart failure", "1 DEAT Heart failure\n2 PLAC Mill",
                      "1 DEAT Heart failure\n2 DATE Unknown", "1 DEAT Heart failure\n2 DATE 2098", "1 DEAT not confirmed\n2 DATE 1990",
                      "1 DEAT No\n2 DATE 1990", "1 DEAT brak danych\n2 DATE 1990", "1 DEAT offen\n2 DATE 1990",
                      "1 DEAT возможно умер\n2 DATE 1990", "1 DEAT unproven\n2 DATE 1990", "1 DEAT see file\n2 DATE 1990", "1 DEAT vermutlich gefallen\n2 DATE 1990", "1 DEAT Unknown\n2 DATE AFT 1990", "1 DEAT nie \u017cyje?\n2 DATE 1990",
                      "1 DEAT \u043d\u0435\u0442\n2 DATE 1990"):
            with self.subTest(death=death):
                self.assertEqual(len(self.review(born + death)["possibly_living"]), 1)
        text = self.review("0 @I@ INDI\n1 NAME Private\n1 BIRT At home\n2 DATE 1990")["possibly_living"]
        self.assertEqual(text, ["line 7: @I@ BIRT date may fall within the privacy window. Review privacy."])

    # Chronology

    def chronology(self, body: str) -> list[str]:
        return self.review(body)["chronology_warnings"]

    def test_event_text_does_not_hide_a_reversed_date(self):
        """Q603"""
        body = "0 @I@ INDI\n1 BIRT\n2 DATE 1830\n1 DEAT {}\n2 DATE {}"
        self.assertEqual(self.chronology(body.format("Heart failure", "5 MAY 1790")),
                         ["@I@: death before birth (DEAT line 8, BIRT line 6)"])
        for text, value in (("N", "1790"), ("n", "1790"), ("living", "1790"), ("brak danych", "1790"), ("Heart failure", "1890"), ("Heart failure", "ABT 1790")):
            self.assertEqual(self.chronology(body.format(text, value)), [])

    def test_life_events_before_birth(self):
        """Q612"""
        body = "0 @I@ INDI\n1 BIRT\n2 DATE 1850\n"
        self.assertEqual(self.chronology(body + "1 CENS\n2 DATE 1841\n1 IMMI\n2 DATE 1840\n1 DEAT\n2 DATE 1900"),
                         ["@I@: census before birth (CENS line 8, BIRT line 6)", "@I@: immigration before birth (IMMI line 10, BIRT line 6)"])
        self.assertEqual(self.chronology(body + "1 CHR\n2 DATE 1841"), ["@I@: christening before birth (CHR line 8, BIRT line 6)"])
        for event in ("1 CENS\n2 DATE 1850", "1 CENS\n2 DATE ABT 1841", "1 CENS N\n2 DATE 1841", "1 RESI\n2 DATE FROM 1840 TO 1860",
                      "1 CENS\n2 DATE 1861", "1 EVEN\n2 DATE 1841", "1 CENS\n2 DATE @#DJULIAN@ 1841"):
            with self.subTest(event=event):
                self.assertEqual(self.chronology(body + event), [])

    def test_child_born_long_after_the_fathers_death(self):
        """Q613"""
        def family(birth, link="", sex="M", death="1850"):
            return (f"0 @P@ INDI\n1 SEX {sex}\n1 DEAT\n2 DATE {death}\n1 FAMS @F@\n0 @C@ INDI\n1 BIRT\n2 DATE {birth}\n"
                    f"1 FAMC @F@{link}\n0 @F@ FAM\n1 HUSB @P@\n1 CHIL @C@")
        self.assertEqual(self.chronology(family("1865")),
                         ["@C@: born over a year after the death of father @P@ (BIRT line 11, @P@ DEAT line 7)"])
        self.assertEqual(len(self.chronology(family("3 JAN 1851", death="1 JAN 1850"))), 1)
        for args in ({"birth": "1851"}, {"birth": "1 JAN 1851", "death": "1 JAN 1850"}, {"birth": "ABT 1865"},
                     {"birth": "1865", "link": "\n2 PEDI adopted"}, {"birth": "1865", "link": "\n2 _FREL step"},
                     {"birth": "1865", "sex": "F"}, {"birth": "1840"}):
            with self.subTest(args=args):
                self.assertEqual(self.chronology(family(**args)), [])

    # Dates

    ordinary = ("ABT 1850", "abt 1850", "CAL 1850", "EST 1850", "BEF MAR 1850", "AFT 12 MAR 1850", "BET JAN 1850 AND MAR 1851",
                "FROM 1 JAN 1850 TO 29 FEB 1852", "(about 1850)", "INT 1850 (about March 12, 1850)", "12 MAR 1881", "MAR 1881",
                "1699/00", "29 FEB 1699/00", "(ok. 1850)", "(\u043e\u043a\u043e\u043b\u043e 1850)", "(um 1850)", "ABT 29 FEB 1904", "31 DEC 1900",
                "(M\u00e4rz 1850)", "JULIAN 29 FEB 1900", "@#DJULIAN@ 29 FEB 1900", "ABT @#DJULIAN@ 29 FEB 1900",
                "@#DJULIAN@ ABT 29 FEB 1900", "@#DHEBREW@ 30 SHV 5600", "@#DFRENCH R@ 30 VEND 1800", "")

    def test_ordinary_dates_stay_quiet(self):
        """Q609, Q610 and Q611"""
        for value in self.ordinary:
            with self.subTest(value=value):
                self.assertEqual(self.date_warnings(value), [])

    def test_impossible_days_in_qualified_dates(self):
        """Q610"""
        for value in ("ABT 31 FEB 1900", "BET 31 FEB 1900 AND 1905", "BET 1899 AND 29 FEB 1900", "FROM 31 APR 1900", "BEF 32 JAN 1900"):
            with self.subTest(value=value):
                found = self.date_warnings(value)
                self.assertEqual(len(found), 1)
                self.assertIn("line 6: invalid DATE", found[0])

    def test_impossible_days_in_julian_dates(self):
        """Q609"""
        for value, version in (("@#DJULIAN@ 31 FEB 1880", "5.5.1"), ("JULIAN 31 FEB 1880", "7.0"), ("@#DJULIAN@ 29 FEB 1901", "5.5.1")):
            with self.subTest(value=value):
                found = self.date_warnings(value, version)
                found = [w for w in found if "GEDCOM 7 requires" not in w]
                self.assertEqual(len(found), 1)
                self.assertIn("line 6: invalid DATE", found[0])

    def test_spelled_out_and_month_first_dates(self):
        """Q611"""
        for value, form in (("March 12, 1881", "12 MAR 1881"), ("Mar 12 1881", "12 MAR 1881"), ("12-MAR-1881", "12 MAR 1881")):
            with self.subTest(value=value):
                found = self.date_warnings(value)
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith("line 6: "))
                self.assertIn(form, found[0])
        for value in ("about 1850", "ca. 1850", "c1850", "before 1850", "Aft. MAR 1850", "between 1850 and 1860"):  # Q2188: the checks read these
            with self.subTest(value=value):
                self.assertEqual(self.date_warnings(value), [])

    # Notes and links

    def test_note_lines_on_the_wrong_level(self):
        """Q617"""
        found = self.review("0 @I@ INDI\n1 NOTE first\n1 CONT second\n1 CONC x")["format_warnings"]
        self.assertEqual([w.split(" sits")[0] for w in found], ["line 6: CONT", "line 7: CONC"])
        self.assertNotIn("second", str(found))
        for body in ("0 @I@ INDI\n1 NOTE first\n2 CONT second\n2 CONC x", "0 @N@ NOTE first\n1 CONT second\n1 CONC x",
                     "0 @S@ SOUR Old book\n1 CONT second", "0 @S@ SOUR\n1 TITL Ksi\u0119ga\n2 CONC metrykalna",
                     "0 @I@ INDI\n1 NOTE \u041f\u0435\u0440\u0432\u0430\u044f\n2 CONT \u0432\u0442\u043e\u0440\u0430\u044f",
                     "0 @I@ INDI\n1 NOTE Stra\u00dfe\n2 CONT zweite"):
            with self.subTest(body=body):
                self.assertEqual(self.review(body)["format_warnings"], [])

    def test_record_keys_are_no_login(self):
        """Q614"""
        link = "https://example.org/view?"
        for name in ("record_key", "sort_key", "image_key", "author_key", "page-key", "sygn_key"):
            with self.subTest(name=name):
                body = f"0 @I@ INDI\n1 BIRT\n2 SOUR @S@\n3 PAGE {link}{name}=12345\n0 @S@ SOUR\n1 TITL Book"
                self.assertEqual(self.review(body)["format_warnings"], [])
                self.assertIn(f"{name}=12345", json.dumps(self.run_main("--list-sources")))
        for name in ("key", "api_key", "apikey", "x-api-key", "access_key", "auth_key", "private-key", "secret_key", "token",
                     "session_key", "subscription-key", "api.key", "user_key",
                     "credential_key", "record_api_key", "clé_key"):
            with self.subTest(name=name):
                found = self.review(f"0 @S@ SOUR\n1 TITL {link}{name}=12345")["format_warnings"]
                self.assertEqual(len(found), 1)
                self.assertEqual(gedcom_check._clean_url(f"{link}{name}=12345"), f"{link}{name}=[hidden]")


if __name__ == "__main__":
    unittest.main()
