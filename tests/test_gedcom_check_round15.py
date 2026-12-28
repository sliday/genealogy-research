"""Fictional GEDCOM trees for the fifteenth review of gedcom_check."""
from __future__ import annotations

import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

from scripts import gedcom_check


class Clock(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 27)


def person(number: int, name: str, sex: str, born: str, died: str, *links: str) -> str:
    return (f"0 @I{number}@ INDI\n1 NAME {name}\n1 SEX {sex}\n1 REFN P-000{number}\n1 BIRT\n2 DATE {born}\n2 SOUR @S1@\n3 PAGE act {number}\n"
            f"1 DEAT\n2 DATE {died}\n2 SOUR @S1@\n3 PAGE act 1{number}\n" + "".join(f"1 {link}\n" for link in links))


HEAD = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"
FAMILIES = ("0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n1 CHIL @I3@\n1 CHIL @I4@\n1 MARR\n2 DATE 10 FEB 1878\n2 SOUR @S1@\n3 PAGE act 3\n"
            "0 @F2@ FAM\n1 HUSB @I3@\n1 WIFE @I5@\n1 CHIL @I6@\n1 MARR\n2 DATE 10 FEB 1908\n2 SOUR @S1@\n3 PAGE act 4\n")
TREE = (HEAD + person(1, "Jan /Mill/", "M", "12 MAR 1851", "4 APR 1915", "FAMS @F1@") + person(2, "Anna /Nowak/", "F", "3 JUN 1855", "9 JAN 1920", "FAMS @F1@")
        + person(3, "Karol /Mill/", "M", "5 MAY 1880", "1 FEB 1950", "FAMC @F1@", "FAMS @F2@") + person(4, "Zofia /Mill/", "F", "8 SEP 1883", "2 MAR 1960", "FAMC @F1@")
        + person(5, "Ewa /Lis/", "F", "9 SEP 1885", "2 MAR 1961", "FAMS @F2@") + person(6, "Piotr /Mill/", "M", "9 SEP 1910", "2 MAR 1981", "FAMC @F2@")
        + FAMILIES + "0 @S1@ SOUR\n1 TITL Parish book\n0 TRLR\n")
PEOPLE = ("person_id,preferred_label,living_status,candidate_status\nP-0001,Jan Mill,deceased,\nP-0002,Anna Nowak,deceased,\nP-0003,Karol Mill,deceased,\n"
          "P-0004,Zofia Mill,deceased,\nP-0005,Ewa Lis,deceased,\nP-0006,Piotr Mill,deceased,\n")
RELATIONS = ("relationship_id,person_a_id,relationship_type,person_b_id,status\nR-1,P-0001,parent-of,P-0003,Proven\nR-2,P-0002,parent-of,P-0003,Proven\n"
             "R-3,P-0001,parent-of,P-0004,Proven\nR-4,P-0002,parent-of,P-0004,Proven\nR-5,P-0003,parent-of,P-0006,Proven\nR-6,P-0005,parent-of,P-0006,Proven\n"
             "R-7,P-0001,spouse-of,P-0002,Proven\nR-8,P-0003,spouse-of,P-0005,Proven\n")
EVENTS = "event_id,person_ids,event_type,date_sorted,status\n"


class TestGedcomCheckRound15(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tree.ged"
        self.baseline = self.path.with_name("old.ged")
        self.case = self.path.with_name("case")
        self.case.mkdir()
        clock = patch.object(gedcom_check, "date", Clock)
        clock.start()
        self.addCleanup(clock.stop)

    def check(self, tree: str | bytes, *args: str, old: str | bytes | None = None, code: int = 0) -> dict:
        self.path.write_bytes(tree if isinstance(tree, bytes) else tree.encode("utf-8"))
        if old is not None:
            self.baseline.write_bytes(old if isinstance(old, bytes) else old.encode("utf-8"))
            args = ("--baseline", str(self.baseline), *args)
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gedcom_check.main([str(self.path), *args, "--json"]), code, out.getvalue())
        with redirect_stdout(io.StringIO()) as text:
            self.assertEqual(gedcom_check.main([str(self.path), *args]), code)
        self.text = text.getvalue()
        return json.loads(out.getvalue())

    def body(self, body: str, *args: str, version: str = "5.5.1", **more) -> dict:
        """The first line of body is line 4 of the file."""
        return self.check(f"0 HEAD\n1 GEDC\n2 VERS {version}\n{body}\n0 TRLR\n", *args, **more)

    def registers(self, tree: str = TREE, people: str = PEOPLE, relations: str = RELATIONS, events: str | None = None, code: int = 0) -> dict:
        (self.case / "person-register.csv").write_text(people, encoding="utf-8")
        (self.case / "relationship-register.csv").write_text(relations, encoding="utf-8")
        if events is not None:
            (self.case / "event-register.csv").write_text(EVENTS + events, encoding="utf-8")
        return self.check(tree, "--case-dir", str(self.case), code=code)

    def last(self) -> str:
        return self.text.rstrip("\n").splitlines()[-1]

    @staticmethod
    def line_of(tree: str, text: str, after: str = "") -> int:
        return tree[:tree.index(text, tree.index(after))].count("\n") + 1

    def test_the_base_tree_is_clean(self):
        """The tree of the other tests gives no warning."""
        found = self.registers(events="E-1,P-0001,birth,1851-03-12,Proven\n")
        self.assertEqual((found["register_errors"], found["register_warnings"]), ([], []))
        self.assertIn("Result: 0 errors, 0 warnings.", self.last())
        self.assertNotIn("Before you share", self.last())

    # Input

    def test_repair_of_conc_and_long_lines(self):
        """Q1415"""
        found = self.body("0 @I1@ INDI\n1 NOTE He came to Bie\n2 CONC lsk in 1870", version="7.0")["format_warnings"]
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("line 6: CONC is removed in GEDCOM 7. "), found[0])
        self.assertIn("join its text to the line above, then remove the line", found[0])
        found = self.body("0 @I1@ INDI\n1 NOTE " + "word " * 60 + "end")["format_warnings"]
        self.assertEqual(len(found), 1)
        self.assertRegex(found[0], r"^line 5: 310 chars exceeds GEDCOM 5\.5\.1 255-char limit\. .*inside a word.*CONC")
        self.assertEqual(self.body("0 @I1@ INDI\n1 NOTE He came to Bie\n2 CONC lsk in 1870")["format_warnings"], [])
        long = "0 @I1@ INDI\n1 NOTE " + "a" * 300
        self.assertEqual(self.body(long + "b", old=HEAD.replace("1 CHAR UTF-8\n", "") + long + "\n0 TRLR\n")["diff"]["new_format_warnings"], [])

    def test_declared_code_pages(self):
        """Q519"""
        def tree(char: str, name: str, charset: str) -> dict:
            return self.check(f"0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR {char}\n0 @I1@ INDI\n1 NAME {name}\n1 SEX M\n0 TRLR\n".encode(charset))

        for char, page, name in (("WINDOWS-1251", "cp1251", "Иван /Петров/"), ("CP1251", "cp1251", "Гі /Ґалаґан/"), ("windows-1250", "cp1250", "Łucja /Żółw/"), ("CP1250", "cp1250", "Jiří /Dvořák/"),
                                 ("ISO-8859-2", "iso8859-2", "Łucja /Żółw/"), ("KOI8-R", "koi8-r", "Иван /Петров/"), ("CP852", "cp852", "Łucja /Żółw/"), ("CP866", "cp866", "Иван /Петров/")):
            with self.subTest(char=char):
                found = tree(char, name, page)
                self.assertTrue(found["encoding_detected"].startswith(page), found["encoding_detected"])
                self.assertIn("HEAD.CHAR", found["encoding_detected"])
                self.assertEqual(found["unlinked_individuals"], [f"@I1@ {name.replace('/', '')}"])
                self.assertIn(f"bytes decoded as {page}", self.text)
                self.assertEqual(len(found["format_warnings"]), 1, found["format_warnings"])
                self.assertTrue(found["format_warnings"][0].startswith(f"line 4: CHAR says {char.upper()}, so this check read the bytes as {page}."), found["format_warnings"][0])
                self.assertNotIn("do not look right", found["format_warnings"][0])

    def test_a_wrong_code_page_stays_visible(self):
        """Q519"""
        def tree(char: str, name: str, charset: str, **more) -> dict:
            return self.check(f"0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR {char}\n0 @I1@ INDI\n1 NAME {name}\n0 TRLR\n".encode(charset), **more)

        for char, name, charset in (("WINDOWS-1251", "Jörg /Müller/", "cp1252"), ("WINDOWS-1251", "Łucja /Żółw/", "cp1250"), ("WINDOWS-1250", "Иван /Петров/", "cp1251"),
                                    ("WINDOWS-1251", "Иван /Петров/", "koi8-r"), ("WINDOWS-1251", "Иван /Петров/", "cp866"), ("ISO-8859-2", "Иван /Петров/", "cp866")):
            with self.subTest(char=char, charset=charset):
                found = tree(char, name, charset)["format_warnings"]
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith(f"line 4: CHAR says {char}"), found[0])
                self.assertRegex(found[0], r"do not look right.*first at line 6\. The declaration may be wrong|line 6 .*not in that code page")
        # A byte that the code page lacks keeps the old reading.
        found = tree("WINDOWS-1250", "A\x98b\xe9 /Berg/", "latin-1")
        self.assertTrue(found["encoding_detected"].startswith("latin-1"), found["encoding_detected"])
        self.assertRegex(found["format_warnings"][0], r"^line 4: CHAR says WINDOWS-1250, but line 6 holds a byte that is not in that code page")
        # The other sets behave as before.
        for char, name, charset, start in (("ANSI", "Иван /Петров/", "cp1251", "latin-1"), ("UTF-8", "Иван /Петров/", "cp1251", "latin-1"), ("WINDOWS-1251", "Иван /Петров/", "utf-8", "utf-8"),
                                           ("WINDOWS-1251", "Ivan /Petrov/", "ascii", "utf-8"), ("ANSEL", "Łucja /Żółw/", "cp1250", "latin-1")):
            with self.subTest(char=char, start=start):
                self.assertTrue(tree(char, name, charset)["encoding_detected"].startswith(start))
        # A comparison across two encodings finds no change, unless the declaration looks wrong.
        text = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR {}\n0 @I1@ INDI\n1 NAME Иван /Петров/\n0 TRLR\n"
        found = self.check(text.format("UTF-8"), old=text.format("WINDOWS-1251").encode("cp1251"))["diff"]
        self.assertEqual((found["changed"], found["comparison_limits"]), ([], []))
        found = self.check(text.format("UTF-8"), old=text.format("WINDOWS-1251").encode("koi8-r"))["diff"]
        self.assertTrue(found["comparison_limits"][0].startswith("baseline: CHAR gives WINDOWS-1251"), found["comparison_limits"])
        self.path.write_bytes((HEAD.replace("UTF-8", "WINDOWS-1251") + "0 @I1@ INDI\n1 BIRT\n2 SOUR Книга\n0 TRLR\n").encode("cp1251"))
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(gedcom_check.main([str(self.path), "--list-sources"]), 0)
        self.assertIn("Книга", out.getvalue())
        self.assertIn("read the bytes as cp1251", err.getvalue())

    def test_date_and_place_lines_on_the_wrong_level(self):
        """Q1410"""
        tree = TREE.replace("1 BIRT\n2 DATE 5 MAY 1880", "1 BIRT\n1 DATE 5 MAY 1880")
        at = self.line_of(tree, "1 DATE 5 MAY 1880")
        found = self.check(tree)["format_warnings"]
        self.assertEqual(found, [f"line {at}: DATE sits directly under @I3@, so it belongs to no event and the checks skip it. If it belongs to BIRT on line {at - 1}, set its level to 2."])
        for tag in ("NAME", "SEX", "REFN"):
            head = "0 @I1@ INDI\n1 NAME Jan /Mill/\n1 SEX M\n1 REFN P-1\n1 DEAT Y"
            start = head.index(f"1 {tag}")
            end = head.index("\n", start)
            with self.subTest(tag=tag):
                found = self.body(head[:end] + "\n2 DATE 5 MAY 1880\n2 PLAC Bielsk" + head[end:])["format_warnings"]
                self.assertEqual(len(found), 1, found)
                line = 5 + ("NAME", "SEX", "REFN").index(tag)
                self.assertTrue(found[0].startswith(f"line {line + 1}: DATE and PLAC (line {line + 2}) sit under {tag}, "), found[0])
                self.assertIn("level 1", found[0])
        self.assertEqual(len(self.body("0 @I1@ INDI\n1 PLAC Bielsk\n1 DEAT Y")["format_warnings"]), 1)
        found = self.body("0 @F1@ FAM\n1 MARR\n2 DATE 1880\n2 SOUR @S1@\n1 PAGE act 3\n0 @S1@ SOUR\n1 TITL Book")["format_warnings"]
        self.assertEqual(len(found), 1)
        self.assertIn("If it belongs to SOUR on line 7, set its level to 3.", found[0])
        found = self.body("0 @I3@ INDI\n1 FAMC @F1@\n0 @F1@ FAM\n1 CHIL @I3@\n2 DATE 1880")["format_warnings"]
        self.assertIn("line 8: DATE sits under CHIL", found[0])
        quiet = ("0 @I1@ INDI\n1 NAME Jan /Mill/\n2 TYPE birth\n2 SOUR @S1@\n3 DATA\n4 DATE 1900\n3 PAGE 4\n3 QUAY 2\n1 REFN 12\n2 TYPE file\n1 BIRT\n2 DATE 1850\n2 PLAC Bielsk\n1 DEAT\n2 AGE 40y\n2 CAUS typhus\n"
                 "1 CHAN\n2 DATE 1 JAN 2020\n1 OBJE\n2 FILE a.jpg\n2 _DATE 1900\n1 _MILT\n2 DATE 1870\n1 FAMS @F1@\n2 NOTE x\n0 @F1@ FAM\n1 HUSB @I1@\n1 MARR\n2 DATE 1870\n2 HUSB\n3 AGE 20y\n1 NCHI 0\n0 @S1@ SOUR\n1 DATA\n2 EVEN BIRT\n3 DATE 1850")
        self.assertEqual(self.body(quiet)["format_warnings"], [])

    # Dates

    def test_a_year_with_five_digits_or_a_letter(self):
        """Q1418"""
        def warnings(value: str) -> list[str]:
            return self.body(f"0 @I1@ INDI\n1 BIRT\n2 DATE {value}\n1 DEAT Y")["format_warnings"]

        for value in ("5 MAY 18880", "5 MAY 188O", "MAY l880", "188O", "ABT 18O0", "BET 1850 AND 5 MAY 186O", "5 May 18880", "MAY 18I0", "FROM 188O TO 1890", "12 MAR 19520"):
            with self.subTest(value=value):
                found = warnings(value)
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], "^line 6: .*year.*mistyped.*skip it")
        for value in ("@#DHEBREW@ 5 TSH 5640", "HEBREW 5 TSH 56400", "@#DFRENCH R@ 12 VEND 12", "(in May 188O)", "INT 1880 (written 188O)", "44 BCE", "MAY 44 B.C.", "12 MAR 10000 BCE", "(18880)", "5 MAY 1880", "ABT 1880",
                      "11 FEB 1731/32", "BET 1850 AND 1860", "TO 1880", "OCT 1880", "(около 1880)", "(vol. 18880)"):
            with self.subTest(value=value):
                self.assertEqual(warnings(value), [])

    # Review

    def test_a_life_event_long_after_the_birth(self):
        """Q1404"""
        def ages(*events: str, death: str = "") -> list[str]:
            return self.body("0 @I4@ INDI\n1 BIRT\n2 DATE 8 SEP 1883" + "".join(f"\n1 {tag}\n2 DATE {when}" for tag, when in (e.split(" ", 1) for e in events)) + death)["age_review"]

        found = ages("CENS 1997")
        self.assertEqual(found, ["@I4@: the census is over 105 years after the birth (BIRT line 6, CENS line 8). Check both years, a namesake, and privacy."])
        self.assertIn(found[0], self.text)
        self.assertEqual(len(ages("CENS 1997", "RESI 2015")), 1)
        self.assertIn("RESI line 10", ages("CENS 1997", "RESI 2015")[0])
        self.assertEqual(len(ages("CENS 1997", death="\n1 DEAT\n2 DATE 1999")), 1)
        for events in (("CENS 1978",), ("RESI 1988",), ("CENS ABT 1997",), ("OCCU 1910", "RESI 1950")):
            with self.subTest(events=events):
                self.assertEqual(ages(*events), [])
        self.assertEqual(self.body("0 @I4@ INDI\n1 BIRT\n2 DATE ABT 1883\n1 CENS\n2 DATE 1997")["age_review"], [])

    def test_a_child_decades_away_from_the_marriage(self):
        """Q1405"""
        def ages(tree: str) -> list[str]:
            return [item for item in self.check(tree)["parent_age_review"] if "marriage" in item]

        undated = TREE.replace("9 SEP 1885", "ABT 1885").replace("5 MAY 1880", "ABT 1880").replace("1 FEB 1950", "ABT 1990")
        for tree, word in ((TREE.replace("10 FEB 1908", "10 FEB 1948"), "over 25 years before"), (undated.replace("10 FEB 1908", "10 FEB 1948"), "over 25 years before"),
                           (undated.replace("9 SEP 1910", "9 SEP 1970"), "over 45 years after")):
            with self.subTest(word=word):
                found = ages(tree)
                self.assertEqual(len(found), 1, found)
                birth = self.line_of(tree, "2 DATE", "0 @I6@")
                self.assertTrue(found[0].startswith(f"@I6@: born {word} the marriage of the parents in @F2@ (BIRT line {birth}, MARR line {self.line_of(tree, '2 DATE', '0 @F2@')})"), found[0])
        late = TREE.replace("10 FEB 1908", "10 FEB 1948")
        for tree in (TREE, TREE.replace("10 FEB 1908", "10 FEB 1920"), TREE.replace("10 FEB 1908", "10 FEB 1935"), late.replace("1 MARR\n2 DATE 10 FEB 1948", "1 MARR\n2 DATE 10 FEB 1948\n1 MARR\n2 DATE 1909"),
                     late.replace("1 MARR\n2 DATE 10 FEB 1948", "1 MARR\n2 DATE 10 FEB 1948\n1 MARR\n2 TYPE civil"), late.replace("1 FAMC @F2@", "1 FAMC @F2@\n2 PEDI adopted"),
                     late.replace("1 FAMC @F2@", "1 FAMC @F2@\n2 NOTE Stepson of Karol"), late.replace("1 CHIL @I6@", "1 CHIL @I6@\n2 _FREL Step"), TREE.replace("10 FEB 1908", "ABT 1948")):
            with self.subTest(tree=tree[-250:]):
                self.assertEqual(ages(tree), [])

    def test_a_name_of_many_words_stays_fast(self):
        name = "a " * 20000 + "/Berg/"
        start = time.process_time()
        found = self.body("".join(f"0 @I{n}@ INDI\n1 NAME {name}\n1 BIRT\n2 DATE 5 MAY 1880\n" for n in (1, 2)).strip())
        self.assertEqual(len(found["possible_duplicates"]), 1)
        self.assertLess(time.process_time() - start, 5)

    def test_a_couple_of_near_relatives(self):
        """Q1402"""
        def couples(tree: str) -> list[str]:
            return [item for item in self.check(tree)["format_warnings"] if "Close marriages" in item]

        siblings = TREE.replace("1 WIFE @I5@", "1 WIFE @I4@").replace("act 14\n1 FAMC @F1@", "act 14\n1 FAMC @F1@\n1 FAMS @F2@").replace("act 15\n1 FAMS @F2@\n", "act 15\n")
        found = couples(siblings)
        self.assertEqual(found, [f"line {self.line_of(siblings, '0 @F2@')}: @I3@ and @I4@, the couple of @F2@, are both children of @F1@. Check for a wrong ID. Close marriages also occur."])
        third = "0 @F3@ FAM\n1 HUSB @I6@\n1 WIFE @I5@\n0 @S1@"
        parent = TREE.replace("act 16\n", "act 16\n1 FAMS @F3@\n").replace("act 15\n", "act 15\n1 FAMS @F3@\n").replace("0 @S1@", third)
        found = couples(parent)
        self.assertEqual(found, [f"line {self.line_of(parent, '0 @F3@')}: @I5@ is a parent of @I6@ in @F2@, and both are the couple of @F3@. Check for a wrong ID. Close marriages also occur."])
        self.assertEqual(couples(TREE), [])
        for mark in ("2 PEDI adopted", "2 STAT disproven", "2 NOTE Stepson of Karol", "2 _MREL Step"):
            with self.subTest(mark=mark):
                self.assertEqual(couples(siblings.replace("1 FAMC @F1@\n1 FAMS @F2@", f"1 FAMC @F1@\n{mark}\n1 FAMS @F2@", 2)), [])
                self.assertEqual(couples(parent.replace("1 FAMC @F2@", f"1 FAMC @F2@\n{mark}")), [])
        for mark in ("2 NOTE Not adopted.", "2 NOTE Birth child, not adopted"):
            self.assertEqual(len(couples(siblings.replace("1 FAMC @F1@\n1 FAMS @F2@", f"1 FAMC @F1@\n{mark}\n1 FAMS @F2@"))), 1, mark)
        self.assertEqual(couples(siblings.replace("0 @I4@ INDI", "0 @I4@ INDI\n1 ADOP\n2 FAMC @F1@")), [])
        cousins = ("0 @I1@ INDI\n1 FAMC @F0@\n1 FAMS @F1@\n0 @I2@ INDI\n1 FAMC @F0@\n1 FAMS @F2@\n0 @I3@ INDI\n1 FAMC @F1@\n1 FAMS @F3@\n0 @I4@ INDI\n1 FAMC @F2@\n1 FAMS @F3@\n"
                   "0 @F0@ FAM\n1 CHIL @I1@\n1 CHIL @I2@\n0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I3@\n0 @F2@ FAM\n1 HUSB @I2@\n1 CHIL @I4@\n0 @F3@ FAM\n1 HUSB @I3@\n1 WIFE @I4@")
        self.assertEqual(self.body(cousins)["format_warnings"], [])

    def test_a_note_that_marks_the_step_link(self):
        """Q918"""
        def warnings(first: str = "", second: str = "", chil: str = "") -> list[str]:
            return self.body(f"0 @I3@ INDI\n1 FAMC @F1@{first}\n1 FAMC @F2@{second}\n0 @F1@ FAM\n1 CHIL @I3@\n0 @F2@ FAM\n1 CHIL @I3@{chil}\n0 @N1@ NOTE Pasierb gospodarza")["format_warnings"]

        for note in ("Stepchild of the husband", "stepson", "Stiefkind des Mannes", "Пасынок хозяина", "Adopted in 1890", "@N1@"):
            with self.subTest(note=note):
                self.assertEqual(warnings(second="\n2 NOTE " + note), [])
        self.assertEqual(warnings(chil="\n2 NOTE Stepchild of the husband"), [])
        for more in ({}, {"second": "\n2 NOTE Parish register 1880"}, {"first": "\n2 NOTE Birth child, not adopted"}, {"second": "\n2 NOTE Leibliches Kind, nicht adoptiert"}):
            with self.subTest(more=more):
                found = warnings(**more)
                self.assertEqual(len(found), 1)
                self.assertIn("more than one birth family", found[0])

    def test_damaged_letters_in_places_and_titles(self):
        """Q910"""
        def warnings(*places: str) -> list[str]:
            return self.body("0 @I1@ INDI\n1 NAME Anna /Berg/" + "".join(f"\n1 RESI\n2 PLAC {place}" for place in places) + "\n1 DEAT Y")["format_warnings"]

        found = warnings("München", "MÃ¼nchen", "KÃ¶ln, Rheinland", "Bonn")
        self.assertEqual(found, ["line 9: 2 line(s) hold PLAC text whose letters a wrong character conversion seems to have damaged. Repair the encoding in the source program "
                                 "before you edit or compare them."])
        for place in ("München", "São Paulo", "Łódź", "Besançon, Franche-Comté", "Мінск", "Гомель, Беларусь", "Þórshöfn", "Ærøskøbing", "Ålesund, Møre", "Đà Nẵng", "Αθήνα", "Târgu Mureș", "Žďár nad Sázavou"):
            with self.subTest(place=place):
                self.assertEqual(warnings(place), [])
        found = self.body("0 @S1@ SOUR\n1 TITL Taufbuch MÃ¼nchen\n0 @I1@ INDI\n1 DEAT\n2 PLAC MÃ¼nchen")["format_warnings"]
        self.assertEqual([item.split(" text")[0] for item in found], ["line 5: 1 line(s) hold TITL", "line 8: 1 line(s) hold PLAC"])

    def test_duplicates_with_other_order_or_accents(self):
        """Q1311"""
        def pairs(first: str, second: str, day: str = "3 MAY 1850", other: str = "3 MAY 1850") -> list[str]:
            return self.body(f"0 @I1@ INDI\n1 NAME {first}\n1 BIRT\n2 DATE {day}\n0 @I2@ INDI\n1 NAME {second}\n1 BIRT\n2 DATE {other}")["possible_duplicates"]

        for first, second in (("/Nagy/ István", "István /Nagy/"), ("József /Müller/", "Jozsef /Muller/"), ("Olaf /Hansen/", "Hansen, Olaf"), ("Olaf Per /Hansen/", "Hansen, Olaf Per"), ("Иван /Петров/", "Иванъ /Петровъ/"), ("Łucja /Żółw/", "Lucja /Zolw/")):
            with self.subTest(first=first):
                found = pairs(first, second)
                self.assertEqual(len(found), 1)
                self.assertTrue(found[0].startswith("@I1@ (line 4) and @I2@ (line 8): "), found[0])
                self.assertIn("differ only in order", found[0])
                self.assertEqual(pairs(first, second, other="4 MAY 1850"), [])
        self.assertIn(": same name and birth date.", pairs("Jan /Mill/", "Jan /Mill/")[0])
        for first, second in (("Jan /Mill/", "Karol /Mill/"), ("Anna /Mill/", "Hanna /Mill/"), ("/Nagy/", "/Nagy/"), ("Jan /?/", "Jan /?/"), ("/Unknown/ Jan", "Jan /Unknown/"), ("Baby /Mill/", "/Mill/ Baby"),
                              ("Jan /Kowalski/", "Janina /Kowalska/"), ("Anna Maria /Mill/", "Maria Anna /Mill/")):
            with self.subTest(first=first, second=second):
                self.assertEqual(pairs(first, second), [])

    # Registers

    def test_an_established_date_that_the_tree_lacks(self):
        """Q1422"""
        events = "E-3,P-0003,birth,1880-05-05,Proven\nE-4,P-0003,death,1950-02-01,Proven\n"
        birth, death = ("1 BIRT\n2 DATE 5 MAY 1880\n2 SOUR @S1@\n3 PAGE act 3\n", "2 DATE 1 FEB 1950\n")
        self.assertEqual(self.registers(TREE.replace(birth, ""), events=events)["register_warnings"],
                         ["E-3: event-register.csv gives the birth of P-0003 as 1880-05-05 (Proven), but @I3@ has no birth date in the tree. Add it with its source, or correct the register."])
        found = self.registers(TREE.replace(death, ""), events=events)["register_warnings"]
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("E-4: event-register.csv gives the death of P-0003"), found[0])
        found = self.registers(TREE.replace(birth, ""), events=events + "E-9,P-0003,birth,1880,Proven\n")["register_warnings"]
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("E-3, E-9: "), found[0])
        for when in ("ABT 1880", "@#DHEBREW@ 5 TSH 5640", "(in the spring)", "BEF 1881"):
            with self.subTest(when=when):
                self.assertEqual(self.registers(TREE.replace("5 MAY 1880", when), events=events)["register_warnings"], [])
        self.assertEqual(self.registers(TREE.replace(birth, ""), events=events.replace("05,Proven", "05,Candidate"))["register_warnings"], [])
        # The date of a person who may be living stays out.
        found = self.registers(TREE.replace(birth, ""), people=PEOPLE.replace("Karol Mill,deceased", "Karol Mill,living"), events=events)["register_warnings"]
        self.assertTrue(any(item.startswith("E-3: ") for item in found))
        self.assertFalse(any("1880" in item for item in found), found)

    def test_other_dates_of_the_event_register(self):
        """Q1321"""
        def found(events: str, tree: str = TREE) -> list[str]:
            return self.registers(tree, events=events)["register_warnings"]

        for ids in ("P-0001;P-0002", '"P-0001, P-0002"', "P-0002"):
            with self.subTest(ids=ids):
                items = found(f"E-5,{ids},marriage,1875-02-10,Proven\n", TREE.replace("10 FEB 1878", "10 FEB 1885"))
                items = [item for item in items if item.startswith("E-5")]
                self.assertEqual(len(items), 1)
                for part in ("the marriage of P-0", "1875-02-10", "@F1@ MARR", "10 FEB 1885"):
                    self.assertIn(part, items[0])
                self.assertEqual(found(f"E-5,{ids},marriage,1878-02-10,Proven\n"), [])
        tree = TREE.replace("1 DEAT\n2 DATE 4 APR 1915", "1 BAPM\n2 DATE 2 MAR 1855\n1 EMIG\n2 DATE 1888\n1 BURI\n2 DATE 7 APR 1915\n1 DEAT\n2 DATE 4 APR 1915")
        for kind, wrong, right in (("baptism", "1850-03-02", "1855-03-02"), ("christening", "1850-03-02", "1855"), ("burial", "1901", "1915-04-07"), ("emigration", "1899", "1888")):
            with self.subTest(kind=kind):
                items = found(f"E-6,P-0001,{kind},{wrong},Proven\n", tree)
                self.assertEqual(len(items), 1, items)
                self.assertTrue(items[0].startswith(f"E-6: event-register.csv gives the {kind} of P-0001 as {wrong} (Proven), but @I1@ "), items[0])
                self.assertEqual(found(f"E-6,P-0001,{kind},{right},Proven\n", tree), [])
                self.assertEqual(found(f"E-6,P-0001,{kind},{wrong},Candidate\n", tree), [])
        # A second marriage, a rite that the tree lacks and a second emigration are no conflict.
        second = TREE.replace("0 @S1@", "0 @F3@ FAM\n1 HUSB @I3@\n0 @S1@").replace("1 FAMS @F2@\n0 @I4@", "1 FAMS @F2@\n1 FAMS @F3@\n0 @I4@")
        self.assertEqual(found("E-7,P-0003,marriage,1920-01-01,Proven\n", second), [])
        self.assertEqual(found("E-7,P-0001,baptism,1851,Proven\nE-8,P-0001;P-0005,marriage,1851,Proven\n"), [])
        self.assertEqual(found("E-6,P-0001,emigration,1899,Proven\n", tree.replace("1 EMIG", "1 EMIG\n2 DATE 1899\n1 EMIG")), [])

    def test_a_parent_row_the_wrong_way_round(self):
        """Q1420"""
        turned = RELATIONS.replace("R-5,P-0003,parent-of,P-0006", "R-5,P-0006,parent-of,P-0003")
        found = self.registers(relations=turned, code=1)
        self.assertEqual(found["register_warnings"], [])
        self.assertEqual(found["register_errors"], ["@F2@: P-0003 parent-of P-0006 is missing from relationship-register.csv, but R-5 gives the link in the other direction (P-0006 parent-of P-0003). "
                                                    "The first person in a parent-of row is the parent. Compare the source, then correct the row or the tree."])
        found = self.registers(relations=RELATIONS.replace("R-5,P-0003,parent-of,P-0006,Proven\n", ""), code=1)
        self.assertEqual(found["register_errors"], ["@F2@: P-0003 parent-of P-0006 is missing from relationship-register.csv"])
        # A disproven row says that the other direction is wrong, so it does not replace the missing one.
        found = self.registers(relations=turned.replace("P-0003,Proven\nR-6", "P-0003,Disproven\nR-6"), code=1)
        self.assertEqual(found["register_errors"], ["@F2@: P-0003 parent-of P-0006 is missing from relationship-register.csv"])

    def test_a_registered_relative_whom_the_tree_lacks(self):
        """Q1421"""
        at = TREE.index("0 @I6@"), TREE.index("0 @F1@")
        tree = (TREE[:at[0]] + TREE[at[1]:]).replace("1 CHIL @I6@\n", "")
        found = self.registers(tree)
        self.assertEqual(found["register_errors"], [])
        self.assertEqual(found["register_warnings"], ["P-0006: no person in the tree has this REFN, but established rows link P-0006 to people in the tree: R-5 (P-0003 parent-of P-0006), "
                                                      "R-6 (P-0005 parent-of P-0006). Add the person, or note why the tree leaves the person out."])
        for people in (PEOPLE.replace("Piotr Mill,deceased,", f"Piotr Mill,deceased,{status}") for status in ("candidate", "merged into P-0003", "rejected: no source", "excluded", "duplicate of P-0003")):
            with self.subTest(people=people[-40:]):
                self.assertEqual(self.registers(tree, people=people)["register_warnings"], [])
        self.assertEqual(self.registers(tree, relations=RELATIONS.replace("P-0006,Proven", "P-0006,Candidate"))["register_warnings"], [])
        self.assertEqual(self.registers(tree, relations=RELATIONS.replace("P-0006,Proven", "P-0006,Proven", 1) + "R-9,P-0003,parent-of,P-0006,Disproven\n")["register_warnings"][0].count("R-5"), 0)

    def test_a_refn_without_a_register_row(self):
        """Q1419"""
        tree = TREE.replace("1 REFN P-0004", "1 REFN P-0044")
        people = PEOPLE.replace("P-0004,Zofia Mill,deceased,\n", "")
        relations = "".join(line for line in RELATIONS.splitlines(True) if "P-0004" not in line)
        line = self.line_of(tree, "1 REFN P-0044")
        found = self.registers(tree, people, relations)["register_warnings"]
        self.assertEqual(found, [f"@I4@ has REFN P-0044 on line {line}, but person-register.csv has no such person. Check for a typing error or a deleted row."])
        found = self.registers(tree.replace("1 REFN P-0006", "1 REFN MH:1").replace("1 REFN P-0005\n", ""), people, relations)["register_warnings"]
        self.assertIn("INDI without matching REFN person_id (unchecked, 2 in total): @I5@, @I6@", found)
        self.assertEqual(sum("P-0044" in item for item in found), 1)
        self.assertFalse(any("MH:1" in item for item in found))
        for value in ("12", "P 0044 b", "https://example.org/P-0044", "S-0044", "P-0044-old"):
            with self.subTest(value=value):
                self.assertEqual(self.registers(TREE.replace("1 REFN P-0004", f"1 REFN {value}"), people, relations)["register_warnings"],
                                 ["INDI without matching REFN person_id (unchecked, 1 in total): @I4@"])

    # Comparison

    def test_the_last_line_counts_what_is_new(self):
        """Q1408"""
        daughter = "0 @I7@ INDI\n1 NAME Ada /Mill/\n1 SEX F\n1 BIRT\n2 DATE 3 MAY 1990\n1 FAMC @F2@\n0 @F1@"
        new = TREE.replace("0 @F1@", daughter, 1).replace("1 CHIL @I6@", "1 CHIL @I6@\n1 CHIL @I7@")
        found = self.check(new, old=TREE)["diff"]
        count = sum(len(found[key]) for key in ("new_format_warnings", "new_chronology_warnings", "new_parent_age_review", "new_age_review", "new_conflicting_dates"))
        self.assertGreaterEqual(count, 4)
        self.assertTrue(self.last().endswith(f" Compared with the baseline: 1 added record, {count} new warnings, 1 new person for privacy review."), self.last())
        self.check(TREE.replace("Zofia /Mill/", "Tekla /Rak/").replace("8 SEP 1883", "8 SEP 1889"), old=TREE)
        self.assertIn("1 replaced value, 1 ID with a possible different person.", self.last())
        self.check(TREE.replace("1 CHIL @I6@\n", ""), old=TREE, code=1)
        self.assertIn("1 new error", self.last())
        self.check(TREE.replace("0 @S1@ SOUR", "0 @S2@ SOUR\n1 TITL Other book\n0 @S1@ SOUR"), old=TREE)
        self.assertTrue(self.last().endswith("Compared with the baseline: 1 added record. The comparison found nothing removed or replaced."), self.last())
        self.check(TREE.replace("2 DATE 5 MAY 1880", "2 DATE 5 MAY 1880\n2 PLAC Bielsk"), old=TREE)
        self.assertTrue(self.last().endswith(" The comparison found nothing removed or replaced, but 1 record changed."), self.last())
        self.check(TREE, old=TREE)
        self.assertTrue(self.last().endswith(" The comparison found nothing removed or replaced."), self.last())

    def test_replaced_dates_of_more_events(self):
        """Q1414"""
        events = "0 @I1@ INDI\n1 GRAD\n2 DATE {}\n2 PLAC {}\n1 OCCU Farmer\n2 DATE {}\n1 CONF\n2 DATE {}\n1 EVEN\n2 TYPE Military\n2 DATE {}\n1 EVEN\n2 TYPE Journey\n2 DATE 1873\n1 FACT Tall\n2 TYPE Height\n1 DEAT Y"
        head, tail = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n", "\n0 TRLR\n"
        old = head + events.format("1870", "Bielsk", "1880", "1865", "1872") + tail
        found = self.check(head + events.format("1970", "Lomza", "1980", "1965", "1972") + tail, old=old)["diff"]
        self.assertCountEqual([item.split(". ")[0] for item in found["changed_dates"]],
                              ["@I1@: GRAD DATE 1870 (baseline line 6) is now 1970 (current line 6)", "@I1@: OCCU DATE 1880 (baseline line 9) is now 1980 (current line 9)",
                          "@I1@: CONF DATE 1865 (baseline line 11) is now 1965 (current line 11)", "@I1@: EVEN DATE 1872 (baseline line 14) is now 1972 (current line 14)"])
        self.assertEqual(len(found["changed_places"]), 1)
        self.assertIn("Replaced dates of other events: 4", self.text)
        added = self.check(old.replace("1 FACT Tall\n2 TYPE Height", "1 FACT Tall\n2 TYPE Height\n2 DATE 1875\n1 OCCU Miller\n2 DATE 1890\n1 EVEN\n2 TYPE Pilgrimage\n2 DATE 1891"), old=old)["diff"]
        self.assertEqual(added["changed_dates"], [])
        # Another occupation or kind of event is another fact, also in another order.
        two = head + "0 @I1@ INDI\n1 OCCU Farmer\n2 DATE 1880\n1 OCCU Miller\n2 DATE 1890\n1 DEAT Y" + tail
        self.assertEqual(self.check(head + "0 @I1@ INDI\n1 OCCU Miller\n2 DATE 1890\n1 OCCU farmer\n2 DATE 1880\n1 DEAT Y" + tail, old=two)["diff"]["changed_dates"], [])
        found = self.check(two.replace("1880", "1980").replace("1890", "1990"), old=two)["diff"]["changed_dates"]
        self.assertEqual([item.split(". ")[0] for item in found], ["@I1@: OCCU DATE 1880 (baseline line 6) is now 1980 (current line 6)", "@I1@: OCCU DATE 1890 (baseline line 8) is now 1990 (current line 8)"])

    def test_a_baseline_with_the_later_export_date(self):
        """Q1207"""
        def limits(current: str, baseline: str) -> list[str]:
            head = "0 HEAD\n{}1 GEDC\n2 VERS 5.5.1\n0 @I1@ INDI\n1 DEAT Y\n0 TRLR\n"
            return self.check(head.format(current), old=head.format(baseline))["diff"]["comparison_limits"]

        self.assertEqual(limits("1 DATE 1 JAN 2026\n", "1 DATE 1 DEC 2026\n2 TIME 10:00\n"),
                         ["The baseline has the later export date in HEAD (1 DEC 2026, current file 1 JAN 2026), so the two files may be swapped. Check the order of the files in your command."])
        for current, baseline in (("1 DATE 1 JAN 2026\n", "1 DATE 1 JAN 2026\n"), ("1 DATE 1 DEC 2026\n", "1 DATE 1 JAN 2026\n"), ("", "1 DATE 1 DEC 2026\n"), ("1 DATE 1 JAN 2026\n", ""),
                                  ("1 DATE 2026\n", "1 DATE 1 DEC 2026\n"), ("1 SOUR X\n2 DATA Y\n3 DATE 1 JAN 2020\n", "1 DATE 1 DEC 2026\n")):
            with self.subTest(current=current, baseline=baseline):
                self.assertEqual(limits(current, baseline), [])

    # Privacy

    def test_recent_births_in_notes(self):
        """Q1406"""
        def lines(note: str, tag: str = "NOTE") -> list[str]:
            return self.body(f"0 @I1@ INDI\n1 BIRT\n2 DATE 1851\n1 DEAT Y\n1 {tag} {note}", "--privacy-years", "110")["births_in_notes"]

        for note in ("Granddaughter Ida Berg, born 12 MAY 1988, now a teacher in Bielsk.", "Ida Berg ur. 1988", "Ида Берг, род. 1988", "Ida Berg geb. 12.5.1988", "Ida Berg, née en 1988", "Ida, née le 12 mai 1988 à Lyon",
                     "Ida urodzona w Bielsku w 1988 r.", "Ида родилась 12 мая 1988 г.", "Ида Берг, 1988 г.р.", "Іда народилася у 1988", "Іда, 1988 р.н.", "Ida, geboren am 12. Mai 1988", "Ida b. 1988", "Ida, date of birth: 12/05/1988",
                     "Jan born 1850, granddaughter Ida born 1988", "Ida born 1988, her mother died 1990", "Ada born 1950, died 1990. Ida born 1988.", "Ida born 1988. Jan died 1990.",
                     "Ida ur. 1988. Jan zmarł 1990.", "Ида род. 1988. Иван умер в 1990.", "Ida geb. 1988. Johann gestorben 1990.", "Ida born 1988\n2 CONT Jan died 1990", "Іван народжений 1988 року.", "Ida born\n2 CONT 1988", "Ida Berg, born 1988, presumed dead", "Ida born 1988, probably died 1990", "Ida born 1988, died?", "Ida ur. 1988, zm. (?)"):
            with self.subTest(note=note):
                self.assertEqual(lines(note), ["line 8: @I1@ NOTE. The text gives a birth within the privacy window. Review it before you share the tree."])
                self.assertIn("1 note line with a recent birth", self.last())
                self.assertNotIn("Ida", self.text)
        for note in ("Jan born 1850", "The house was built in 1988", "Ida Berg, born 1988, died 1990", "Ida ur. 1988, zm. 1990", "Ида род. 1988, ум. 1990", "Ida geb. 1988, gest. 1990", "Ida, née en 1988, décédée en 1990", "Ida * 1988 † 1990",
                     "Jan ur. 1850, emigrował 1988", "born 1850; photo of 1988", "Born in Bielsk", "newborn ward opened 1988", "Anna Berg geb. Müller, Foto 1988", "Urząd 1988", "нар. суд, 1988", "Birth certificate, copy of 1988",
                     "act 1988, urząd gminy", "Народный дом 1988", "Ida born 1988 in Bielsk and died in 1990",
                     "Ida born 1988. She died 1990.", "Ida born 1988\n2 CONT died 1990", "Ida ur. 1988 r. Zmarła 1990", "Ida born in Bielsk\n2 CONT Photo of 1988"):
            with self.subTest(note=note):
                self.assertEqual(lines(note), [])
        found = self.body("0 @F1@ FAM\n1 HUSB @I1@\n1 NOTE @N1@\n0 @I1@ INDI\n1 DEAT Y\n1 FAMS @F1@\n1 BIRT\n2 DATE 1851\n2 SOUR @S1@\n3 DATA\n4 TEXT Ida, bo\n5 CONC rn 1988\n0 @N1@ NOTE Family\n1 CONT Ida ur. 1988\n0 @S1@ SOUR\n1 TITL Born 1988")
        self.assertEqual([int(item.split(":")[0][5:]) for item in found["births_in_notes"]], [14, 17])
        # The note repeats the birth of a person who is dead.
        self.assertEqual(self.body("0 @I1@ INDI\n1 BIRT\n2 DATE 1988\n1 DEAT\n2 DATE 1990\n1 NOTE Born 1988 in Bielsk")["births_in_notes"], [])
        self.assertEqual(self.body("0 @I1@ INDI\n1 NAME Mira /Vale/\n1 BIRT\n2 DATE 1930\n1 DEAT\n2 DATE 2000\n1 NOTE She was born 1930.")["births_in_notes"], [])
        self.assertEqual(len(self.body("0 @I1@ INDI\n1 BIRT\n2 DATE 1988\n1 DEAT\n2 DATE 1990\n1 NOTE Born 1988, sister Ida born 1986")["births_in_notes"]), 1)

    def test_home_folder_paths_in_notes_and_custom_tags(self):
        """Q1407"""
        for line in (r"1 NOTE scan: C:\Users\Ola\Desktop\act12.jpg", r"1 _FILE C:\Users\Ola\x.jpg", "1 _PHOTO /Users/ola/Pictures/x.jpg", '1 NOTE see "/home/ola/x.jpg"', "1 NOTE (/Users/ola/x.jpg)",
                     r"1 NOTE \\server\Ola\x.jpg", "1 NOTE file:///Users/ola/x.jpg", "1 NOTE https://example.org/a and ~/scans/ola.jpg", "1 _SCAN see /home/ola/x.jpg"):
            with self.subTest(line=line):
                found = self.body("0 @I1@ INDI\n1 DEAT Y\n" + line)["full_file_paths"]
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith("line 6: @I1@ " + line.split()[1] + ". "), found[0])
                self.assertIn("1 full file path", self.last())
                self.assertNotIn("ola", self.text.split("Files with a full path")[1].casefold())
        for line in ("1 NOTE https://example.org/home/ola/x.jpg", "1 NOTE www.example.org/Users/ola", "1 _URL https://example.org/Users/ola/x", "1 _FILE scans/act12.jpg", "1 NOTE scans/home/act12.jpg", "1 NOTE Akta 12/1880, k. 4", "1 NOTE and/or home/farm",
                     "1 NOTE op. 1/home", "1 NOTE Zapis: a/b, c: d", "1 _NOTE Дом / двор", "1 NOTE ftp://example.org/home/ola"):
            with self.subTest(line=line):
                self.assertEqual(self.body("0 @I1@ INDI\n1 DEAT Y\n" + line)["full_file_paths"], [])
        found = self.body("0 @I1@ INDI\n1 DEAT Y\n1 NOTE Act\n2 CONT C:\\Us\n2 CONC ers\\Ola\\x.jpg\n1 BIRT\n2 DATE 1850\n2 SOUR @S1@\n3 PAGE /home/ola/a.jpg\n0 @S1@ SOUR\n1 TEXT /home/ola/b.jpg")["full_file_paths"]
        self.assertEqual([item.split(". ")[0] for item in found], ["line 7: @I1@ NOTE", "line 12: @I1@ PAGE", "line 14: @S1@ TEXT"])

    def test_identity_and_kit_numbers_in_notes(self):
        """Q1120"""
        def lines(note: str) -> list[str]:
            return self.body(f"0 @I1@ INDI\n1 DEAT Y\n1 NOTE {note}")["contact_details"]

        for note in ("PESEL 44051401359", "SSN 123-45-6789", "GEDmatch kit A123456", "passport AB1234567", "PESEL: 44051401359, Bielsk", "Social Security number 123-45-6789", "СНИЛС 112-233-445 95", "паспорт № 1234 567890", "ІПН 1234567890",
                     "Reisepass Nr. C01234567", "dowód osobisty ABC 123456", "DNA kit no. 7654321", "FTDNA kit B123456", "DNI 12345678Z", "kit A123456 on GEDmatch"):
            with self.subTest(note=note):
                self.assertEqual(lines(note), ["line 6: @I1@ NOTE. An identity or DNA kit number seems to stand in the text. Review it before you share the tree."])
        for note in ("PESEL introduced in 1979", "Social Security Death Index", "Social Security Death Index, 1935-2014", "passport of 1912", "passport 12.05.1912", "passport 1979-1985", "passport, fond 12, op. 3, d. 456", "DNA test 2019-2020",
                     "za 3 dni 1234567", "army kit 123456", "паспорт 1912 года", "GEDmatch, 2020-05-12", "kit 12", "Akt 123456 z 1880", "ИНН с 1999"):
            with self.subTest(note=note):
                self.assertEqual(lines(note), [])
        found = self.body("0 @I1@ INDI\n1 DEAT Y\n1 NOTE PESEL 440514\n2 CONC 01359\n2 CONT tel. 601234567")["contact_details"]
        self.assertEqual(len(found), 2)
        self.assertNotIn("44051", self.text)
        found = self.body("0 @I1@ INDI\n1 DEAT Y\n1 OCCU\n2 CONT PESEL 44051401359")["contact_details"]
        self.assertEqual(found, ["line 7: @I1@ OCCU. An identity or DNA kit number seems to stand in the text. Review it before you share the tree."])

    # Sources

    def test_author_and_web_address_in_the_source_list(self):
        """Q1010"""
        def listed(source: str, repo: str = "\n0 @R1@ REPO\n1 NAME State Archive\n1 WWW https://archive.example/?token=abc123def\n1 PHON 601234567") -> dict:
            self.path.write_text(HEAD + "0 @I1@ INDI\n1 BIRT\n2 SOUR @S1@\n3 PAGE sheet 4\n0 @S1@ SOUR\n1 TITL Metric book" + source + repo + "\n0 TRLR\n", encoding="utf-8")
            outs = []
            for args in (("--json",), ()):
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(gedcom_check.main([str(self.path), "--list-sources", *args]), 0)
                outs.append(out.getvalue())
            self.text = outs[1]
            return json.loads(outs[0])["sources"][0]

        found = listed("\n1 AUTH Ida Berg, researcher@@example.org, SSN 123-45-6789, tel. 601 234 567")
        self.assertEqual(found["author"], "Ida Berg, [hidden], [hidden], [hidden]")
        self.assertNotIn("6789", self.text)
        self.assertEqual(listed("\n1 AUTH Ida Berg, /Users/ola/private/notes.txt")["author"], "Ida Berg, [hidden]")
        self.assertEqual(listed("\n1 AUTH Ida Berg, https://example.org/a/b")["author"], "Ida Berg, https://example.org/a/b")
        found = listed("\n1 AUTH Parish of\n2 CONC  St Anna\n1 REPO @R1@\n2 CALN fond 37, op. 1, d. 212")
        self.assertEqual(found["author"], "Parish of St Anna")
        self.assertEqual(found["repositories"], [{"repository_id": "@R1@", "name": "State Archive", "call_numbers": ["fond 37, op. 1, d. 212"], "links": ["https://archive.example/?token=[hidden]"]}])
        for part in ("   author: Parish of St Anna\n", "repository: State Archive; call number: fond 37, op. 1, d. 212; web: https://archive.example/?token=[hidden]\n"):
            self.assertIn(part, self.text)
        self.assertNotIn("abc123def", self.text)
        self.assertNotIn("601234567", self.text)
        self.assertIsNone(listed("")["author"])
        self.assertNotIn("author", self.text)

    # Speed

    def test_new_checks_stay_fast_on_long_text(self):
        """Speed of the patterns of this review."""
        start = time.process_time()
        for text in ("born " * 8000, "born 12 " * 5000, "née en " * 6000, "ur. w " * 6000, "b. 1" * 10_000, "1988 " * 8000, "born 1988 " * 4000, "born 1988 and " * 3000, "a" * 100_000, "1" * 100_000, "1 " * 20_000, "pesel " * 6000, "passport nr " * 4000,
                     "kit A12345" * 4000, "c:/ " * 10_000, "/home " * 8000, "/media/a" * 8000, " /media/a b" * 4000, "\\" * 40_000, "ж" * 100_000, "жb" * 30_000, "stepson not " * 4000, "18O" * 20_000, "MAY 1" * 10_000, "BET MAY 18O " * 3000):
            node = gedcom_check.Node(1, None, "NOTE", text, 1)
            gedcom_check._recent_birth_lines(node, gedcom_check.Node(0, "@I1@", "INDI", "", 1), 1926, 2026)
            gedcom_check._identity_lines(node)
            gedcom_check._path_lines(node)
            gedcom_check._unread_date(text, False)
            gedcom_check._names_step_tie(text)
            gedcom_check.WRONG_PAGE_RE.search(text)
        self.assertLess(time.process_time() - start, 10)


if __name__ == "__main__":
    unittest.main()
