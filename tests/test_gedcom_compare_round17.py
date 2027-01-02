"""Fictional GEDCOM trees for the seventeenth review of gedcom_check: comparison, sources and registers."""
from __future__ import annotations

import io
import json
import re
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
        return cls(2026, 12, 28)


HEAD = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"
CITED = "2 SOUR @S1@\n3 PAGE act 4\n"
BOOK = "0 @S1@ SOUR\n1 TITL Testford baptisms 1840-1860\n1 AUTH Testford parish\n"
JAN = "0 @I1@ INDI\n1 NAME Jan /Mill/\n" + CITED + "1 BIRT\n2 DATE 5 MAY 1850\n2 PLAC Testford, Testland\n" + CITED + "1 DEAT\n2 DATE 1910\n" + CITED
NEW_LISTS = ("repeated_events", "possible_duplicate_sources", "uncited_sources")


class TestGedcomCompareRound17(unittest.TestCase):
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

    def run_main(self, *args: str) -> tuple[int, str, str]:
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = gedcom_check.main([str(self.path), *args])
        return code, out.getvalue(), err.getvalue()

    def check(self, body: str, *args: str, old: str | None = None, code: int = 0) -> dict:
        """The first line of body is line 5 of the file."""
        self.path.write_text(f"{HEAD}{body}0 TRLR\n", encoding="utf-8")
        if old is not None:
            self.baseline.write_text(f"{HEAD}{old}0 TRLR\n", encoding="utf-8")
            args = ("--baseline", str(self.baseline), *args)
        found, out, _ = self.run_main(*args, "--json")
        self.assertEqual(found, code, out)
        self.text = self.run_main(*args)[1]
        self.assertNotIn("\x1f", out + self.text)
        self.assertNotIn("\\u001f", out)
        return json.loads(out)

    def compare(self, old: str, new: str) -> dict:
        return self.check(new, old=old)["diff"]

    def sources(self, body: str, *ids: str) -> list[dict]:
        self.path.write_text(f"{HEAD}{body}0 TRLR\n", encoding="utf-8")
        code, out, err = self.run_main("--list-sources", *ids, "--json")
        self.assertEqual(code, 0, err)
        self.text = self.run_main("--list-sources", *ids)[1]
        return json.loads(out)["sources"]

    # Privacy

    def test_a_death_place_that_says_the_person_lives(self):
        """Q1305"""
        born = "0 @I1@ INDI\n1 NAME Ola /Mill/\n1 BIRT\n2 DATE 1960\n1 DEAT\n2 PLAC "

        def private(place: str) -> bool:
            report = self.check(born + place + "\n")
            return bool(report["possibly_living"] or report["privacy_not_assessed"])

        for place in ("lebt noch", "still alive in 2020", "Living in Testville", "nog in leven", "sigue vivo", "żyje nadal", "wciąż żyje", "жив и здоров", "ещё жива",
                      "досі живий", "toujours en vie", "Testford, still living", "vive ancora", "lebt in Testdorf", "not dead"):
            with self.subTest(place=place):
                self.assertTrue(private(place))
        for place in ("Living Springs, Testland", "Leven, Fife", "Alive Bay", "Vivero, Testland", "Живописное", "Żywiec", "Leben an der Test", "Testford", "nie żyje", "lebt nicht mehr"):
            with self.subTest(place=place):
                self.assertFalse(private(place))

    # Comparison

    def test_facts_that_vanished_with_a_merged_person(self):
        """Q1001"""
        double = ("0 @I9@ INDI\n1 NAME Jan /Mill/\n1 REFN P-0009\n1 BIRT\n2 DATE 5 MAY 1850\n2 PLAC Testford\n1 EMIG\n2 DATE 1912\n2 PLAC Port Test\n1 OCCU Miller\n"
                  "1 NOTE A letter names a sister, ola@example.org\n1 OBJE\n2 FILE jan1912.jpg\n1 ASSO @I1@\n2 RELA twin\n")
        place = JAN.count("\n") + 5
        lost = self.compare(JAN + double + BOOK, JAN + BOOK)["lost_facts_of_removed_records"]
        self.assertEqual(lost, [f"@I9@: REFN (baseline line {place + 2}), EMIG (baseline line {place + 6}), OCCU (baseline line {place + 9}), "
                                f"NOTE (baseline line {place + 10}), OBJE (baseline line {place + 11}), ASSO (baseline line {place + 13})"])
        self.assertIn("Facts, notes and media lost with removed records", self.text)
        self.assertIn("1 removed record with facts that no kept record holds", self.text)
        self.assertNotIn("example.org", self.text)
        # The kept person took all of it over, in another order, with more detail and another line break.
        moved = ("1 ASSO @I1@\n2 RELA twin\n1 OBJE\n2 FILE jan1912.jpg\n1 NOTE Seen in 2020. A letter names a si\n2 CONC ster, ola@example.org\n1 OCCU miller\n1 EMIG\n"
                 "2 DATE 3 MAR 1912\n2 PLAC Port Test, Testland\n1 REFN P-0009\n")
        self.assertEqual(self.compare(JAN + double + BOOK, JAN + moved + BOOK)["lost_facts_of_removed_records"], [])
        self.assertNotIn("removed record with facts", self.text)
        # The same trade of a father with the same name is no copy of the fact.
        father = "0 @I7@ INDI\n1 NAME Jan /Mill/\n1 BIRT\n2 DATE 1820\n1 OCCU Miller\n"
        self.assertIn("OCCU", self.compare(father + JAN + double + BOOK, father + JAN + BOOK)["lost_facts_of_removed_records"][0])
        # A merge under another spelling of the name.
        for spelled in ("0 @I9@ INDI\n1 NAME Johann /Mill/\n1 BIRT\n2 DATE 5 MAY 1850\n1 OCCU Miller\n",
                        "0 @I9@ INDI\n1 NAME Иван /Мельник/\n1 BIRT\n2 DATE 5 MAY 1850\n2 PLAC Testford\n1 OCCU Miller\n"):
            self.assertEqual(self.compare(JAN + spelled + BOOK, JAN + BOOK)["lost_facts_of_removed_records"], [f"@I9@: OCCU (baseline line {place + spelled.count(chr(10)) - 1})"])

    def test_another_person_holds_no_fact_of_a_removed_one(self):
        """Q1001: a shared census day, birthday or first name of a father is no merge."""
        def lost(kept: str, gone: str) -> list[str]:
            found = self.compare(kept + gone, kept)["lost_facts_of_removed_records"]
            return re.findall(r"([A-Z]+) \(baseline", found[0]) if found else []

        census = "1 CENS\n2 DATE 1 JUN 1900\n1 OCCU Farmer\n"
        ada, bert = "0 @I1@ INDI\n1 NAME Ada /Example/\n1 BIRT\n2 DATE {}\n" + census, "0 @I2@ INDI\n1 NAME Bert /Different/\n1 BIRT\n2 DATE {}\n" + census
        self.assertEqual(lost(ada.format(1850), bert.format(1860)), ["BIRT", "CENS", "OCCU"])
        self.assertEqual(lost(ada.format("1 JAN 1900"), bert.format("1 JAN 1900")), ["BIRT", "CENS", "OCCU"])
        self.assertEqual(lost(ada.format(1820), ada.replace("@I1@", "@I2@").format(1850)), ["BIRT", "CENS", "OCCU"])
        self.assertEqual(lost(ada.format(1850) + "1 SEX F\n", bert.replace("Bert /Different/", "Adam /Example/").format(1850) + "1 SEX M\n"), ["BIRT", "CENS", "OCCU"])
        self.assertEqual(lost(ada.format(1850), ada.replace("@I1@", "@I2@").format("ABT 1850")), [])
        # The father of the same name does not hide a merge under another spelling.
        spelled = ada.replace("@I1@", "@I3@").replace("Ada /Example/", "Adela /Example/").format("5 MAY 1850")
        self.assertEqual(lost(ada.format(1820) + spelled, ada.replace("@I1@", "@I2@").format("5 MAY 1850")), [])
        # Another child of the family is no replacement either.
        family = "0 @F1@ FAM\n1 CHIL {}\n"
        old = ada.format(1850) + bert.format(1860) + "1 FAMC @F1@\n" + family.format("@I2@")
        new = ada.format(1850) + "1 FAMC @F1@\n" + family.format("@I1@")
        self.assertEqual(len(re.findall("baseline", self.compare(old, new)["lost_facts_of_removed_records"][0])), 3)

    def test_links_without_a_record(self):
        """Q1001: a null pointer or a dangling link in the place of the removed person."""
        old = "0 @I1@ INDI\n1 NAME Ada /Example/\n1 FAMC @F1@\n1 FAMS @F2@\n1 OCCU Farmer\n0 @F1@ FAM\n1 CHIL @I1@\n0 @F2@ FAM\n1 WIFE @I1@\n1 MARR\n2 DATE 1875\n"
        for link in ("@VOID@", "@MISSING@", "@N1@"):
            with self.subTest(link=link):
                new = f"0 @F1@ FAM\n1 CHIL {link}\n0 @N1@ NOTE Fictional\n"
                for tree, version in ((new, "7.0"), (new, "5.5.1")):
                    self.path.write_text(f"{HEAD.replace('5.5.1', version)}{tree}0 TRLR\n", encoding="utf-8")
                    self.baseline.write_text(f"{HEAD.replace('5.5.1', version)}{old}0 TRLR\n", encoding="utf-8")
                    found = json.loads(self.run_main("--baseline", str(self.baseline), "--json")[1])["diff"]["lost_facts_of_removed_records"]
                    self.assertEqual(found, ["@F2@: MARR (baseline line 14)", "@I1@: OCCU (baseline line 9)"])
        gone = "0 @I1@ INDI\n1 NAME Ada /Example/\n1 FAMC @VOID@\n1 FAMS @MISSING@\n1 ASSO @VOID@\n2 RELA Godmother\n1 NOTE @VOID@\n1 OBJE @MISSING@\n"
        self.check(gone + gone.replace("@I1@", "@I2@"), old=gone + gone.replace("@I1@", "@I3@"), code=1)
        self.path.write_text(f"{HEAD}{gone}0 TRLR\n", encoding="utf-8")
        self.assertEqual(self.run_main("--list-sources", "I1")[0], 0)
        # A family that names itself as the husband.
        loop = "0 @F1@ FAM\n1 HUSB @F1@\n1 MARR\n2 DATE 1875\n"
        self.assertEqual(len(self.check(loop, old=loop + loop.replace("@F1@", "@F2@"), code=1)["diff"]["lost_facts_of_removed_records"]), 1)

    def test_new_lists_name_no_private_person(self):
        """No new list gives a title, place, value or name. The text can hold the old name of a person whom the tree hides now."""
        secret = ("Ada", "Secretperson", "Hidetown", "Spy")
        person = ("0 @I1@ INDI\n1 NAME Ada /Secretperson/\n1 BIRT\n2 DATE 2000\n2 PLAC Hidetown\n1 BIRT\n2 DATE 2000\n2 PLAC Hidetown\n1 OCCU Spy\n1 OCCU Spy\n"
                  "1 ASSO Ada Secretperson\n2 RELA Spy\n1 BAPM\n2 SOUR @S2@\n3 DATA\n4 TEXT Ada Secretperson of Hidetown\n")
        books = "".join(f"0 @S{n}@ SOUR\n1 TITL Interview with Ada Secretperson\n1 TEXT Told in Hidetown\n" for n in (1, 2, 3)) + "1 RESN confidential\n"
        edited = person.replace("2 RELA Spy\n", "").replace("Ada Secretperson of Hidetown", "Another text")
        for name, new in (("same", person), ("edited", edited), ("hidden", "0 @I1@ INDI\n1 NAME Private\n1 BIRT\n2 DATE 2000\n"), ("removed", "0 @I2@ INDI\n1 NAME Private\n")):
            with self.subTest(name=name):
                report = self.check(new + books, old=person.replace("Told", "Said") + books.replace("Told in", "Said by a man in"))
                lists = [report[key] for key in (*NEW_LISTS, "citation_gaps_by_type")] + [report["diff"][key] for key in ("lost_facts_of_removed_records", "removed_facts", "changed_citations")]
                self.assertTrue(report["uncited_sources"] and report["possible_duplicate_sources"])
                for word in secret:
                    self.assertNotIn(word, json.dumps(lists))
                    if name in ("hidden", "removed"):
                        for title in ("Source records that nothing cites", "Possible duplicate sources", "Facts, notes and media lost"):
                            self.assertNotIn(word, self.text.partition(title)[2].partition("\n\n")[0])

    def test_facts_that_vanished_with_a_merged_family(self):
        """Q1001"""
        people = JAN + "1 FAMS @F1@\n0 @I2@ INDI\n1 NAME Ola /Mill/\n1 FAMC @F1@\n"
        family = "0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n1 MARR\n2 DATE 1875\n"
        old = people.replace("1 FAMC @F1@", "1 FAMC @F9@").replace("1 FAMS @F1@", "1 FAMS @F1@\n1 FAMS @F9@")
        double = "0 @F9@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n1 MARR\n2 DATE 7 MAY 1876\n2 PLAC Port Test\n"
        lost = self.compare(old + family.replace("1 CHIL @I2@\n", "") + double + BOOK, people + family + BOOK)["lost_facts_of_removed_records"]
        self.assertEqual(len(lost), 1)
        self.assertRegex(lost[0], r"\A@F9@: MARR \(baseline line \d+\)\Z")
        same = double.replace("7 MAY 1876\n2 PLAC Port Test", "1875")
        self.assertEqual(self.compare(old + family.replace("1 CHIL @I2@\n", "") + same + BOOK, people + family + BOOK)["lost_facts_of_removed_records"], [])

    def test_a_transcript_that_another_text_replaced(self):
        """Q1204"""
        old = JAN.replace(CITED, CITED + "3 DATA\n4 TEXT Jan, son of Karl and Ewa\n") + BOOK
        found = self.compare(old, old.replace("Karl and Ewa", "Otto and Ola", 1))["changed_citations"]
        self.assertEqual(len(found), 1)
        for part in ("@I1@", "NAME", "@S1@", "TEXT", "baseline line 10", "current line 10"):
            self.assertIn(part, found[0])
        for name in ("Karl", "Ewa", "Otto", "Ola"):
            self.assertNotIn(name, found[0])
        self.assertEqual(len(self.compare(old, old.replace("Karl and Ewa", "Otto and Ola"))["changed_citations"]), 3)
        for kept in ("Jan, son of\n5 CONT Karl and Ewa", "Jan, son of Karl and\n5 CONC  Ewa", "Act 4. Jan, son of Karl the miller and Ewa", "Jan,  son of Karl and Ewa"):
            with self.subTest(kept=kept):
                self.assertEqual(self.compare(old, old.replace("Jan, son of Karl and Ewa", kept))["changed_citations"], [])
        book = BOOK + "1 TEXT Baptisms of Karl and Ewa\n"
        found = self.compare(JAN + book, JAN + book.replace("Karl and Ewa", "Otto and Ola"))["changed_citations"]
        self.assertEqual(len(found), 1)
        self.assertRegex(found[0], r"\A@S1@: TEXT .*baseline line \d+, current line \d+")
        self.assertNotIn("Otto", found[0])

    def test_restored_letters_in_a_name(self):
        """Q1126"""
        def names(old: str, new: str) -> list[str]:
            return self.compare(JAN.replace("Jan /Mill/", old) + BOOK, JAN.replace("Jan /Mill/", new) + BOOK)["changed_names"]

        for old, new in (("Stanislaw /Michalowski/", "Stanisław /Michałowski/"), ("Hans /Mueller/", "Hans /Müller/"), ("Hans /Muller/", "Hans /Müller/"),
                         ("Пётр /Королёв/", "Петр /Королев/"), ("Joergen /Soerensen/", "Jørgen /Sørensen/"), ("Hans /Gross/", "Hans /Groß/"), ("Jose /Nunez/", "José /Núñez/")):
            with self.subTest(old=old):
                self.assertEqual(names(old, new), [])
                self.assertEqual(names(new, old), [])
        for old, new in (("Hans /Muller/", "Hans /Miller/"), ("Jan /Mill/", "Jan /Mall/"), ("Петр /Королев/", "Петр /Ковалев/"), ("Hans /Müller/", "Hans /Möller/")):
            with self.subTest(old=old):
                self.assertEqual(len(names(old, new)), 1)

    def test_a_kept_associate_without_the_role(self):
        """Q1004"""
        rest = "0 @I5@ INDI\n1 NAME Ewa /Lis/\n" + BOOK

        def lost(old: str, new: str) -> list[str]:
            return self.compare(JAN + old + rest, JAN + new + rest)["removed_facts"]

        line = JAN.count("\n") + 5
        link = "1 ASSO @I5@\n"
        self.assertEqual(lost(link + "2 RELA Godmother\n", link), [f"@I1@: ASSO @I5@ RELA (baseline line {line + 1})"])
        self.assertEqual(lost(link + "2 ROLE GODP\n", link), [f"@I1@: ASSO @I5@ ROLE (baseline line {line + 1})"])
        self.assertEqual(lost(link + "2 ROLE OTHER\n3 PHRASE Godmother\n", link + "2 ROLE OTHER\n"), [f"@I1@: ASSO @I5@ PHRASE (baseline line {line + 2})"])
        event = "1 CHR\n2 DATE 6 MAY 1850\n2 ASSO @I5@\n"
        self.assertEqual(lost(event + "3 RELA Godmother\n", event), [f"@I1@: CHR ASSO @I5@ RELA (baseline line {line + 3})"])
        # Two associates lost their role side by side.
        two = "1 ASSO @I5@\n2 RELA {}\n1 ASSO @I1@\n2 RELA {}\n"
        self.assertEqual(len(lost(two.format("Godmother", "witness"), "1 ASSO @I5@\n1 ASSO @I1@\n")), 2)
        for new in ("2 ROLE OTHER\n3 PHRASE Godmother\n", "2 ROLE GODP\n3 PHRASE godmother\n", "2 RELA godmother\n", "2 RELA Godmother\n2 NOTE Seen\n"):
            with self.subTest(new=new):
                self.assertEqual(lost(link + "2 RELA Godmother\n", link + new), [])
        self.assertEqual(lost(link + "2 RELA aunt\n" + link + "2 RELA Godmother\n", link + "2 RELA Godmother\n" + link + "2 RELA aunt\n"), [])
        self.assertEqual(lost(link, link), [])

    def test_lines_of_lost_parts_and_new_uncited_facts(self):
        """Q1218"""
        old = JAN + BOOK
        new = JAN.replace("2 DATE 5 MAY 1850\n2 PLAC Testford, Testland\n" + CITED, "2 NOTE Copy\n") + BOOK
        found = self.compare(old, new)
        self.assertEqual(found["removed_facts"], ["@I1@: BIRT DATE", "@I1@: BIRT PLAC", "@I1@: BIRT citation @S1@"])
        self.assertEqual(found["removed_facts_lines"], [10, 11, 12])
        self.assertEqual((found["new_uncited"], found["new_uncited_lines"]), (["@I1@ Jan Mill: BIRT"], [9]))
        for line in ("@I1@: BIRT DATE 5 MAY 1850 (baseline line 10)", "@I1@: BIRT PLAC Testford, Testland (baseline line 11)", "@I1@: BIRT citation @S1@ (baseline line 12)", "line 9: @I1@ Jan Mill: BIRT"):
            self.assertIn(f"  - {line}\n", self.text)
        # A line that the message already gives comes once.
        found = self.compare(JAN + "1 NOTE A mill\n" + BOOK, old)
        self.assertEqual(found["removed_facts_lines"], [JAN.count("\n") + 5])
        self.assertEqual(self.text.count("baseline line"), 1)
        kept = self.compare(old, old)
        self.assertEqual((kept["removed_facts"], kept["removed_facts_lines"], kept["new_uncited_lines"]), ([], [], []))

    def test_a_note_with_other_line_breaks(self):
        """Q831"""
        note = "1 NOTE The mill burned in a dry summer.\n"
        for new in ("1 NOTE The mill bur\n2 CONC ned in a dry summer.\n", "1 NOTE The m\n2 CONC ill burned in\n2 CONC  a dry summer.\n"):
            with self.subTest(new=new):
                self.assertEqual(self.compare(JAN + note + BOOK, JAN + new + BOOK)["changed"], [])
                self.assertEqual(self.compare(JAN + new + BOOK, JAN + note + BOOK)["changed"], [])
        for new in ("1 NOTE The mill bur\n2 CONC ned in a wry summer.\n", "1 NOTE The mill burned\n2 CONT in a dry summer.\n"):
            with self.subTest(new=new):
                self.assertEqual(self.compare(JAN + note + BOOK, JAN + new + BOOK)["changed"], ["@I1@ INDI Jan Mill"])

    # Review lists

    def test_an_event_that_one_person_holds_twice(self):
        """Q1223"""
        birth = "1 BIRT\n2 DATE 12 MAR 1881\n2 PLAC Testford\n"

        def repeated(body: str) -> list[str]:
            self.report = self.check("0 @I1@ INDI\n1 NAME Jan /Mill/\n" + body)
            return self.report["repeated_events"]

        found = repeated(birth + birth)
        self.assertEqual(len(found), 1)
        for part in ("@I1@", "BIRT", "lines 7 and 10", "citations"):
            self.assertIn(part, found[0])
        self.assertIn("Events that one person or family holds twice: 1", self.text)
        self.assertEqual(self.report["conflicting_dates"], [])
        self.assertEqual(self.report["summary"]["warnings"], 0)
        self.assertEqual(repeated(birth + "1 BIRT\n2 DATE 12 MAR 1882\n2 PLAC Testford\n"), [])
        self.assertEqual(len(self.report["conflicting_dates"]), 1)
        # Two repeated events side by side. Only the citations can differ.
        self.assertEqual(len(repeated(birth + "1 OCCU Smith\n1 OCCU Smith\n2 SOUR Letter of Ola\n" + birth.replace("2 DATE 12", "2 _UID 77\n2 DATE 12") + "2 SOUR Letter of Ola\n")), 2)
        clerk = "1 OCCU Clerk\n2 DATE 1900\n2 PLAC Testford\n"
        self.assertEqual(len(repeated(clerk + "2 AGNC Mill A\n" + clerk + "2 AGNC Mill A\n")), 1)
        for tag in ("AGNC", "TYPE", "CAUS", "ADDR", "NOTE", "AGE", "OBJE\n3 FILE"):
            for start in (clerk, birth):
                with self.subTest(tag=tag, start=start):
                    self.assertEqual(repeated(f"{start}2 {tag} First\n{start}2 {tag} Second\n"), [])
                    self.assertEqual(repeated(f"{start}2 {tag} First\n{start}"), [])
        for body in ("1 OCCU Smith\n2 DATE 1900\n1 OCCU Smith\n2 DATE 1910\n", "1 OCCU Smith\n1 OCCU Miller\n", "1 RESI\n2 DATE 1900\n2 PLAC Testford\n1 RESI\n2 DATE 1900\n2 PLAC Port Test\n",
                     birth + "1 CHR\n2 DATE 12 MAR 1881\n2 PLAC Testford\n", "1 EVEN\n2 TYPE Sale\n2 DATE 1900\n1 EVEN\n2 TYPE Loan\n2 DATE 1900\n",
                     "1 EVEN\n2 TYPE Sale\n2 DATE 1900\n2 NOTE North field\n1 EVEN\n2 TYPE Sale\n2 DATE 1900\n2 NOTE South field\n", birth + "1 BIRT\n2 DATE 12 MAR 1881\n2 PLAC Port Test\n",
                     "1 NAME Jan /Mill/\n", "1 OCCU kowal\n2 DATE 1900\n1 OCCU młynarz\n2 DATE 1900\n", "1 OCCU кузнец\n1 OCCU мельник\n", "1 OCCU коваль\n1 OCCU мірошник\n",
                     "1 OCCU Müller\n1 OCCU Schmied\n", "1 DEAT Y\n1 DEAT\n2 DATE 1950\n"):
            with self.subTest(body=body):
                self.assertEqual(repeated(body), [])

    def test_two_source_records_with_one_title(self):
        """Q916"""
        def alike(first: str, second: str) -> list[str]:
            return self.check(JAN.replace("act 4", "act 5", 1) + f"1 RESI\n2 DATE 1880\n2 SOUR @S2@\n3 PAGE 6\n0 @S1@ SOUR\n{first}0 @S2@ SOUR\n{second}")["possible_duplicate_sources"]

        same = "1 TITL Testford baptisms 1840-1860\n1 AUTH Testford parish\n"
        found = alike(same, same.replace("Testford baptisms", "TESTFORD  baptisms"))
        self.assertEqual(len(found), 1)
        first = JAN.count("\n") + 9
        for part in (f"@S1@ (line {first})", f"@S2@ (line {first + 3})", "same title and author", "Compare"):
            self.assertIn(part, found[0])
        self.assertIn("Possible duplicate sources: 1", self.text)
        self.assertEqual(len(alike(same, same + "1 REPO @R@\n2 CALN 12/3\n".replace("@R@", "Test archive"))), 1)
        for second in (same.replace("Testford parish", "Port Test parish"), same.replace("1840-1860", "1861-1880"), "1 TITL Księga chrztów\n", "1 TITL Метрическая книга\n",
                       "1 TITL Метрична книга\n", "1 TITL Taufbuch Testdorf\n", "1 AUTH Testford parish\n"):
            with self.subTest(second=second):
                self.assertEqual(alike(same, second), [])
        volume = same + "1 DATA\n2 EVEN BIRT\n3 DATE FROM {} TO {}\n1 REPO Test archive\n2 CALN {}\n"
        self.assertEqual(alike(volume.format(1840, 1850, 7), volume.format(1851, 1860, 7)), [])
        self.assertEqual(alike(volume.format(1840, 1850, 7), volume.format(1840, 1850, 8)), [])
        self.assertEqual(alike("1 AUTH Testford parish\n", "1 AUTH Testford parish\n"), [])
        # One title and call number in two archives. A second import also doubles the archive record.
        held = same + "1 REPO @R{}@\n2 CALN 12\n"
        archives = "0 @R1@ REPO\n1 NAME North archive\n0 @R2@ REPO\n1 NAME {} archive\n"
        self.assertEqual(alike(held.format(1), held.format(2) + archives.format("South")), [])
        self.assertEqual(len(alike(held.format(1), held.format(2) + archives.format("North"))), 1)

    def test_a_source_that_nothing_cites(self):
        """Q720"""
        found = self.check(JAN + BOOK + "0 @S9@ SOUR\n1 TITL Testford burials\n")["uncited_sources"]
        line = (JAN + BOOK).count("\n") + 5
        self.assertEqual(found, [f"line {line}: @S9@"])
        self.assertIn("Source records that nothing cites", self.text)
        # A citation in a note or a photo counts too.
        cited = "0 @N1@ NOTE A story\n1 SOUR @S9@\n"
        self.assertEqual(self.check(JAN + BOOK + "0 @S9@ SOUR\n1 TITL Testford burials\n" + cited)["uncited_sources"], [])

    def test_counts_by_type_before_a_long_list(self):
        """Q098"""
        people = "".join(f"0 @I{n}@ INDI\n1 NAME Jan{n} /Mill/\n1 BIRT\n2 DATE 1800\n1 DEAT\n2 DATE 1870\n" for n in range(30))
        report = self.check(people + "0 @I99@ INDI\n1 OCCU Smith\n")
        self.assertEqual(report["citation_gaps_by_type"], {"uncited_assertions": {"BIRT": 30, "DEAT": 30, "NAME": 30, "OCCU": 1}, "tree_only_facts": {}, "citations_without_page": {}})
        self.assertIn("Assertions without SOUR citation: 91\n  By type: BIRT 30, DEAT 30, NAME 30, OCCU 1\n  - line 7: ", self.text)
        cited = "".join(f"0 @I{n}@ INDI\n1 NAME Jan{n} /Mill/\n2 SOUR @S1@\n1 SOUR @S1@\n" for n in range(8))
        report = self.check(cited + BOOK)
        self.assertEqual(report["citation_gaps_by_type"]["citations_without_page"], {"NAME": 8, "whole record": 8})
        self.assertIn("By type: NAME 8, whole record 8", self.text)
        self.check("0 @I1@ INDI\n1 NAME Jan /Mill/\n1 BIRT\n2 DATE 1800\n")
        self.assertNotIn("By type", self.text)

    # Source list

    def test_pages_of_one_source_stand_together(self):
        """Q1013"""
        body = "".join(f"0 @I{n}@ INDI\n1 NAME Jan{n} /Mill/\n2 SOUR @S{n % 2 + 1}@\n3 PAGE act {n}\n" for n in range(130))
        found = self.sources(body + BOOK + "0 @S2@ SOUR\n1 TITL Zgony Testowo\n1 NOTE https://example.org/zgony\n")
        self.assertEqual(len(found), 130)
        self.assertIn("Sources cited: 2, pages: 130.", self.text)
        self.assertEqual(re.findall(r"^\d+\. .*$", self.text, re.M), ["1. Testford baptisms 1840-1860 [@S1@]", "2. Zgony Testowo [@S2@]"])
        self.assertEqual(self.text.count("example.org"), 1)
        first, second = self.text.split("\n2. ")
        self.assertEqual((first.count("page: act"), second.count("page: act")), (65, 65))
        self.assertIn("   page: act 2\n     cited by: @I2@ Jan2 Mill: NAME\n", first)
        self.sources("0 @I1@ INDI\n1 NAME Jan /Mill/\n2 SOUR @S1@\n1 BIRT\n2 SOUR Letter of Ola\n" + BOOK)
        self.assertIn("Sources cited: 2, pages: 0.", self.text)
        self.assertIn("   page: none given\n   cited by: @I1@ Jan Mill: NAME\n", self.text)

    def test_the_ancestry_record_number_of_a_citation(self):
        """Q1012"""
        body = JAN.replace("3 PAGE act 4\n", "3 PAGE act 4\n3 _APID 1,2442::33445566\n", 1)
        found = self.sources(body + BOOK + "1 _APID 1,2442::0\n")
        self.assertEqual([item["record_numbers"] for item in found], [["1,2442::33445566"]])
        self.assertEqual(self.text.count("Ancestry record number: 1,2442::33445566\n"), 1)
        for value in ("1,2442::0", "", "ola@example.org", "9" * 100_000):
            with self.subTest(value=value[:20]):
                found = self.sources(body.replace("1,2442::33445566", value) + BOOK + "1 _APID 1,2442::0\n")
                self.assertEqual([item["record_numbers"] for item in found], [[]])
                self.assertNotIn("record number", self.text)

    def test_a_register_id_chooses_the_person(self):
        """Q1513"""
        ola = "0 @I2@ INDI\n1 NAME Ola /Mill/\n1 REFN {}\n1 BIRT\n2 SOUR Letter of Ola\n"
        tree = JAN + "1 REFN P-0001\n" + ola.format("P-0002") + BOOK
        for chosen in ("P-0001", "p-0001", "@I1@", "I1"):
            with self.subTest(chosen=chosen):
                self.assertEqual([item["source_id"] for item in self.sources(tree, chosen)], ["@S1@"])
        self.assertEqual(len(self.sources(tree, "P-0001", "I2")), 2)
        self.path.write_text(f"{HEAD}{tree}0 TRLR\n", encoding="utf-8")
        code, _, error = self.run_main("--list-sources", "P-0009")
        self.assertEqual(code, 2)
        self.assertIn("no person or family with ID @P-0009@ and no person with REFN P-0009", error)
        self.path.write_text(f"{HEAD}{JAN}1 REFN P-0001\n{ola.format('P-0001')}{BOOK}0 TRLR\n", encoding="utf-8")
        code, _, error = self.run_main("--list-sources", "P-0001")
        self.assertEqual(code, 2)
        for part in ("P-0001", "@I1@ (line 5)", "@I2@ (line "):
            self.assertIn(part, error)
        self.assertEqual(self.run_main("--list-sources", "@I1@")[0], 0)

    # Registers

    def test_a_register_with_another_separator_or_encoding(self):
        """Q1212"""
        relations = "relationship_id,person_a_id,relationship_type,person_b_id,status\n"
        people = "person_id,preferred_label,living_status\nP-0001,Józef Mill,deceased\n"

        def errors(data: bytes, code: int = 1) -> list[str]:
            (self.case / "person-register.csv").write_bytes(data)
            (self.case / "relationship-register.csv").write_text(relations, encoding="utf-8")
            return self.check(JAN + "1 REFN P-0001\n" + BOOK, "--case-dir", str(self.case), code=code)["register_errors"]

        for data in (people.replace(",", ";"), '"person_id";"preferred_label"\n"P-0001";"Jan, Mill"\n', "\ufeff" + people.replace(",", ";")):
            with self.subTest(data=data):
                self.assertEqual(errors(data.encode()), ["person-register.csv: the columns are separated by semicolons. Save the file as CSV with commas."])
        self.assertEqual(errors(people.replace(",", "\t").encode()), ["person-register.csv: the columns are separated by tabs. Save the file as CSV with commas."])
        for name in ("cp1250", "utf-16", "utf-16-le"):
            with self.subTest(name=name):
                found = errors(people.encode(name))
                self.assertEqual(len(found), 1)
                self.assertRegex(found[0], r"\Aperson-register\.csv: read error: .*save it as CSV UTF-8\.\Z")
        for data in (people, "\ufeff" + people, 'person_id,"label; note; more"\nP-0001,Jan; Mill\n'):
            with self.subTest(data=data):
                self.assertEqual(errors(data.encode(), code=0), [])
        self.assertIn("missing required columns", errors(b"name,label\nJan,Mill\n")[0])

    # Ordinary trees and speed

    def test_ordinary_trees_stay_quiet(self):
        """A correct tree in five languages gives none of the new lists, and it equals itself."""
        for name, trade, place, title in (("Jan /Mill/", "Miller", "Testford, Testland", "Testford baptisms"), ("Stanisław /Młynarz/", "młynarz", "Testowo, Polska", "Księga chrztów Testowo"),
                                          ("Пётр /Мельников/", "мельник", "Тестово, Россия", "Метрическая книга Тестово"), ("Петро /Мірошник/", "мірошник", "Тестівка, Україна", "Метрична книга Тестівка"),
                                          ("Jürgen /Müller/", "Müller", "Testdorf, Preußen", "Taufbuch Testdorf")):
            with self.subTest(name=name):
                body = (JAN.replace("Jan /Mill/", name).replace("Testford, Testland", place) + f"1 OCCU {trade}\n2 DATE 1880\n{CITED}1 OCCU {trade}\n2 DATE 1890\n{CITED}"
                        f"1 RESI\n2 DATE 1880\n2 PLAC {place}\n{CITED}1 CHR\n2 DATE 6 MAY 1850\n2 PLAC {place}\n2 ASSO @I2@\n3 RELA Godmother\n{CITED}"
                        f"0 @I2@ INDI\n1 NAME Ola /Lis/\n{CITED}1 DEAT Y\n{CITED}" + BOOK.replace("Testford baptisms", title)
                        + f"0 @S2@ SOUR\n1 TITL {title} 1861-1880\n1 AUTH Testford parish\n0 @N1@ NOTE See the next book\n1 SOUR @S2@\n")
                report = self.check(body, old=body)
                self.assertEqual({key: report[key] for key in NEW_LISTS}, {key: [] for key in NEW_LISTS})
                self.assertEqual({key: found for key, found in report["diff"].items() if found}, {})

    def test_large_trees_take_little_time(self):
        """Removed people with one name, repeated events, equal titles and roles compare in linear time."""
        count = 3000
        kept = "".join(f"0 @I{n}@ INDI\n1 NAME Jan /Mill/\n1 BIRT\n2 DATE {1700 + n % 150}\n1 CENS\n2 DATE 1 JAN 1900\n2 PLAC Town {n}\n1 OCCU Miller\n1 NOTE Story {n}\n" for n in range(count))
        gone = "".join(f"0 @X{n}@ INDI\n1 NAME Jan /Mill/\n1 BIRT\n2 DATE {1700 + n % 150}\n1 OCCU Smith {n}\n1 NOTE Text {n}\n" for n in range(count))
        one = "0 @Y@ INDI\n1 NAME Ola /Mill/\n" + "".join(f"1 BIRT\n2 DATE 5 MAY 1850\n2 PLAC Town {n}\n1 OCCU Miller\n1 ASSO @I1@\n2 RELA friend {n}\n" for n in range(count))
        books = "".join(f"0 @S{n}@ SOUR\n1 TITL Parish book\n1 PUBL {n % 3}\n" for n in range(count))
        files = []
        for name, body in (("a.ged", gone + kept + one + books), ("b.ged", kept + one.replace("2 RELA friend", "2 _X") + books)):
            files.append(self.path.with_name(name))
            files[-1].write_text(f"{HEAD}{body}0 TRLR\n", encoding="utf-8")
        start = time.process_time()
        old, new = (gedcom_check.analyze(path, 100) for path in files)
        found = gedcom_check.diff(old, new)
        self.assertLess(time.process_time() - start, 25)
        self.assertEqual(len(found["lost_facts_of_removed_records"]), count)
        self.assertEqual(len(found["removed_facts"]), count)
        self.assertEqual(len(new["possible_duplicate_sources"]), 3)
        self.assertEqual(len(new["repeated_events"]), 1)
        self.assertLess(max(map(len, found["lost_facts_of_removed_records"] + new["repeated_events"] + new["possible_duplicate_sources"])), 1000)

    def test_new_patterns_stay_fast(self):
        """Each pattern of this round reads long repeated text in linear time."""
        for unit in ("a", "lebt ", "still ", "living in ", "ещё ", "żyje ", ", ", "(", "1,2::", "0", "1,1::0", "ü", "\0", "vivo en 19", "ł"):
            text = unit * 30000
            start = time.process_time()
            gedcom_check._place_says_living(text)
            gedcom_check.ANCESTRY_RECORD_RE.fullmatch(text)
            gedcom_check._spellings(text)
            gedcom_check._plain_letters(text)
            self.assertLess(time.process_time() - start, 3, unit)


if __name__ == "__main__":
    unittest.main()
