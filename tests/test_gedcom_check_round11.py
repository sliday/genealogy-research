"""Fictional GEDCOM trees for the eleventh review of gedcom_check."""
from __future__ import annotations

import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

from scripts import gedcom_check


class Clock(date):
    @classmethod
    def today(cls):
        return cls(2026, 6, 15)


class TestGedcomCheckRound11(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tree.ged"
        self.baseline = self.path.with_name("old.ged")
        clock = patch.object(gedcom_check, "date", Clock)
        clock.start()
        self.addCleanup(clock.stop)

    def run_main(self, *args: str) -> dict:
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gedcom_check.main([str(self.path), *args, "--json"]), 0, out.getvalue())
        with redirect_stdout(io.StringIO()) as text:
            self.assertEqual(gedcom_check.main([str(self.path), *args]), 0)
        self.text = text.getvalue()
        return json.loads(out.getvalue())

    def review(self, body: str, old: str | None = None, version: str = "5.5.1", args: tuple[str, ...] = ()) -> dict:
        """The first line of body is line 4 of the file."""
        tree = "0 HEAD\n1 GEDC\n2 VERS " + version + "\n{}\n0 TRLR\n"
        self.path.write_bytes(tree.format(body).encode())
        if old is None:
            return self.run_main(*args)
        self.baseline.write_bytes(tree.format(old).encode())
        return self.run_main("--baseline", str(self.baseline), *args)

    def compare(self, old: str, new: str, version: str = "5.5.1") -> dict:
        return self.review(new, old, version)["diff"]

    def section(self, title: str) -> str:
        return self.text.split(f"\n{title}")[1].split("\n\n")[0]

    def test_the_privacy_lists_show_each_person(self):
        """Q1025"""
        people = "\n".join(f"0 @I{n}@ INDI\n1 NAME P{n} /Roe/\n1 BIRT\n2 DATE 1960\n0 @U{n}@ INDI\n1 NAME U{n} /Roe/\n1 _EMAIL a@@example.org\n1 RESN privacy"
                           for n in range(60))
        self.review(people)
        for title, who in (("Possibly living", "@I59@"), ("Not assessed for privacy", "@U59@"), ("Contact details", "@U59@"),
                           ("Records marked confidential", "@U59@")):
            with self.subTest(title=title):
                listed = self.section(title)
                self.assertEqual(listed.count("\n  - "), 60)
                self.assertIn(who, listed)
                self.assertNotIn("more", listed.split("\n", 1)[1])
        links = self.section("Individuals with no family link")
        self.assertEqual(links.count("\n  - "), 40)
        self.assertIn("... 80 more. Use --json for the full list.", links)
        self.review(people, people.replace("DATE 1960", "DATE 1860"))
        self.assertEqual(self.section("New people for privacy review").count("\n  - "), 60)
        self.review("0 @I1@ INDI\n1 NAME A /Roe/")
        self.assertNotIn("--json", self.text)

    def test_the_privacy_window_is_named(self):
        """Q1024"""
        body = "0 @I1@ INDI\n1 NAME Ada /Roe/\n1 BIRT\n2 DATE 1920"
        found = self.review(body, args=("--privacy-years", "100"))
        self.assertEqual((found["privacy_years"], found["privacy_cutoff"], found["possibly_living"]), (100, "1926-06-15", []))
        self.assertIn("110", found["privacy_note"])
        listed = self.section("Possibly living")
        for part in ("100 years", "1926-06-15"):
            self.assertIn(part, listed)
        self.assertIn("shorter than the 110 years", self.text)
        wide = self.review(body, args=("--privacy-years", "110"))
        self.assertEqual((wide["privacy_years"], wide["privacy_cutoff"], len(wide["possibly_living"])), (110, "1916-06-15", 1))
        self.assertIn("110 years", self.section("Possibly living"))
        self.assertIsNone(wide["privacy_note"])
        self.assertNotIn("--privacy-years", self.text)
        self.assertEqual(self.review(body, args=("--privacy-years", "9000"))["privacy_cutoff"], "0001-06-15")
        with patch.object(Clock, "today", classmethod(lambda cls: cls(2028, 2, 29))):
            self.assertEqual(self.review(body, args=("--privacy-years", "110"))["privacy_cutoff"], "1918-02-28")

    def test_school_and_church_dates_outside_the_life(self):
        """Q1019"""
        body = "0 @I1@ INDI\n1 BIRT\n2 DATE 1860\n1 DEAT\n2 DATE 1900\n"
        found = self.review(body + "1 GRAD\n2 DATE 1840\n1 EDUC school\n2 DATE 1845\n1 ORDN\n2 DATE 1950\n1 EVEN\n2 TYPE Military\n2 DATE 1850")
        self.assertEqual(found["chronology_warnings"], [
            "@I1@: graduation before birth (GRAD line 10, BIRT line 6)", "@I1@: education before birth (EDUC line 12, BIRT line 6)",
            "@I1@: ordination after death (ORDN line 14, DEAT line 8)"])
        for tag, word in (("CONF", "confirmation"), ("FCOM", "first communion"), ("RETI", "retirement")):
            self.assertIn(f"{word} before birth", self.review(f"{body}1 {tag}\n2 DATE 1850")["chronology_warnings"][0])
            self.assertIn(f"{word} after death", self.review(f"{body}1 {tag}\n2 DATE 1901")["chronology_warnings"][0])
        for event in ("GRAD\n2 DATE 1882", "EDUC szkoła\n2 DATE FROM 1840 TO 1870", "ORDN\n2 DATE 1900", "CONF N\n2 DATE 1840", "RETI\n2 DATE ABT 1902",
                      "FCOM\n2 DATE @#DJULIAN@ 1850", "GRAD", "EDUC школа"):
            with self.subTest(event=event):
                self.assertEqual(self.review(f"{body}1 {event}")["chronology_warnings"], [])

    def test_a_date_with_a_phrase_is_checked(self):
        """Q1016"""
        def tree(birth: str, death: str = "1850") -> dict:
            return self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE {birth}\n1 DEAT\n2 DATE {death}", version="7.0")

        for phrase in ("dnia 28 lutego", "zwölfter März", "12 марта 1881 года", "12 березня", "as the register says", "St Gregory's day",
                       "entry\n4 CONT 12"):
            with self.subTest(phrase=phrase):
                self.assertEqual(len(tree(f"12 MAR 1881\n3 PHRASE {phrase}")["chronology_warnings"]), 1)
                found = tree(f"31 FEB 1881\n3 PHRASE {phrase}", "1890")
                self.assertEqual([w for w in found["format_warnings"] if "DATE" in w], ["line 6: invalid Gregorian DATE"])
                self.assertEqual(tree(f"12 MAR 1881\n3 PHRASE {phrase}", "1890")["format_warnings"], [])
        both = tree("12 MAR 1881\n3 PHRASE a", "31 APR 1850\n3 PHRASE b")
        self.assertEqual(both["format_warnings"], ["line 9: invalid Gregorian DATE"])
        for phrase in ("uncertain", "estimate", "probably 1881", "1881?", "1881 or 1841", "około 1881", "ok. 1881", "prawdopodobnie 1881", "um 1881",
                       "vermutlich 1881", "circa 1881", "около 1881", "примерно", "близько 1881", "ймовірно", "about\n4 CONT 1881", "age\n4 CONT uncertain",
                       "12 marca 1881 st. st.", "1 March, Old Style", "1 марта ст. ст."):
            with self.subTest(phrase=phrase):
                self.assertEqual(tree(f"12 MAR 1881\n3 PHRASE {phrase}")["chronology_warnings"], [])
        self.assertEqual(tree("12 MAR 1881", "1850\n3 PHRASE still living")["chronology_warnings"], [])
        # A phrase can hold a doubt in any words, so the privacy list keeps the year of the cutoff.
        self.assertEqual(len(self.review("0 @I1@ INDI\n1 BIRT\n2 DATE 1 JAN 1926\n3 PHRASE New Year", version="7.0")["possibly_living"]), 1)

    def head(self, lines: str) -> list[str]:
        self.path.write_text(f"0 HEAD\n1 SOUR Program\n2 CORP Maker\n3 ADDR 1 Mill Lane\n4 CONT help@@maker.example.org\n3 PHON 555-0102\n3 EMAIL eva@@example.org\n"
                             f"1 GEDC\n2 VERS 5.5.1\n{lines}\n0 TRLR\n", encoding="utf-8")
        return [item.split(".")[0] for item in self.run_main()["contact_details"]]

    def test_the_email_of_the_owner_in_the_header(self):
        """Q1015"""
        self.assertEqual(self.head("1 NOTE Send corrections to ewa@@example.org"), ["line 10: HEAD line 1 NOTE"])
        self.assertEqual(self.head("1 COPR Ewa ewa@@example.org"), ["line 10: HEAD line 1 COPR"])
        self.assertNotIn("ewa", self.text)
        self.assertEqual(self.head("1 NOTE Tree of Ewa\n2 CONT Write to ewa@exam\n2 CONC ple.org\n1 COPR ewa@@example.org"),
                         ["line 11: HEAD line 1 NOTE", "line 13: HEAD line 1 COPR"])
        self.assertEqual(self.head("1 NOTE help@@example.org or ewa@@example.org"), ["line 10: HEAD line 1 NOTE"])
        for line in ("NOTE Export of 3 May 2020", "COPR (c) 2020 Ewa Testowa", "NOTE Eksport z programu, wersja 5", "NOTE Экспорт от 3 мая",
                     "NOTE Експорт дерева", "NOTE Datei vom 3. Mai", "NOTE Questions about the program: support@@example.org"):
            with self.subTest(line=line):
                self.assertEqual(self.head(f"1 {line}"), [])

    def test_a_private_or_living_death_field_keeps_the_review(self):
        """Q1011"""
        born = "0 @I1@ INDI\n1 NAME Private\n1 BIRT\n2 DATE 1960\n"
        for part in ("DATE Private", "PLAC Private", "DATE private", "DATE (Private)", "DATE vivant", "DATE vive", "DATE vivante", "PLAC En vie", "DATE En vie",
                     "DATE Живий", "DATE живе", "PLAC Живий", "DATE withheld", "PLAC Withheld", "DATE Details withheld", "DATE prywatne", "DATE privat", "DATE приватно",
                     "DATE Date of death private", "DATE see notes", "DATE do uzupełnienia", "DATE siehe Notiz", "DATE Priv\n3 CONC ate",
                     "DATE Private\n2 PLAC Private", "DATE не умер", "DATE nicht gestorben", "DATE nie zmarł", "DATE not yet died"):
            with self.subTest(part=part):
                self.assertEqual(len(self.review(f"{born}1 DEAT\n2 {part}")["possibly_living"]), 1)
                self.assertEqual(len(self.review(f"0 @I1@ INDI\n1 DEAT\n2 {part}")["privacy_not_assessed"]), 1)
        for part in ("DATE 1990", "PLAC Akron", "DATE Private\n2 PLAC Akron", "PLAC Private hospital, Leeds", "DATE ABT 1990", "DATE (died young)",
                     "DATE zmarła", "DATE gestorben", "DATE погиб на войне", "DATE помер", "DATE Deceased", "DATE décédée", "DATE in infancy", "DATE stillborn",
                     "PLAC Viveiro", "PLAC Kraków", "DATE maj 1990", "PLAC Privatklinik Berlin", "DATE Dec\n3 CONC eased"):
            with self.subTest(part=part):
                found = self.review(f"{born}1 DEAT\n2 {part}")
                self.assertEqual((found["possibly_living"], found["privacy_not_assessed"]), ([], []))

    def test_a_family_site_is_another_tree(self):
        """Q1014"""
        def facts(source: str) -> int:
            return len(self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n2 SOUR @S5@\n0 @S5@ SOUR\n{source}")["tree_only_facts"])

        title = "1 AUTH Ewa Testowa\n1 TITL Testowa Web Site"
        for tail in ("1 TEXT MyHeritage.com family tree\n2 CONT\n2 CONT Family site: Testowa Web Site", "1 _TYPE smart_matching", "1 _TYPE Smart_Matching",
                     "1 TEXT MyHeritage.com fam\n2 CONC ily tree", "1 TEXT\n2 CONT MyHeritage family tree.", "1 TEXT Notes\n1 TEXT MyHeritage.com family tree"):
            with self.subTest(tail=tail):
                self.assertEqual(facts(f"{title}\n{tail}"), 1)
        for source in (title, "1 TITL Mill Web Site\n1 TEXT History of the parish of Mill", f"{title}\n1 _TYPE record",
                       f"{title}\n1 TEXT Baptism act 12\n2 CONT MyHeritage.com family tree", f"{title}\n1 TEXT Found through a MyHeritage family tree, then read in the register",
                       "1 TITL Księga metrykalna\n1 TEXT Akt 12", "1 TITL Метрическая книга\n1 TEXT Запись 5", "1 TITL Метрична книга\n1 TEXT Запис 5",
                       "1 TITL Kirchenbuch\n1 TEXT Eintrag 5"):
            with self.subTest(source=source):
                self.assertEqual(facts(source), 0)

    def test_a_new_spelling_of_a_date_is_no_new_uncited_fact(self):
        """Q1007"""
        old = "0 @I1@ INDI\n1 NAME Ada /Roe/\n1 BIRT\n2 DATE {}\n0 @F1@ FAM\n1 MARR\n2 DATE {}"
        for before, after in (("Abt. 1898", "ABT 1898"), ("12 MAR 1881", "12 Mar 1881"), ("około 1850", "ABT 1850"), ("um 1850", "ABT 1850"),
                              ("ок. 1850", "ABT 1850"), ("близько 1850", "ABT 1850"), ("05 MAR 1881", "5 MAR 1881"), ("@#DGREGORIAN@ 1881", "1881")):
            with self.subTest(before=before):
                self.assertEqual(self.compare(old.format(before, before), old.format(after, after))["new_uncited"], [])
        for before, after in (("1898", "1899"), ("Abt. 1898", "1898"), ("ABT 1898", "BEF 1898"), ("12 MAR 1881", "13 Mar 1881")):
            with self.subTest(after=after):
                self.assertEqual(self.compare(old.format(before, 1900), old.format(after, 1900))["new_uncited"], [f"@I1@ Ada Roe: BIRT {after}"])
        both = self.compare(old.format("Abt. 1898", 1900), old.format("ABT 1898", 1900) + "\n1 DIV\n2 DATE 1910")["new_uncited"]
        self.assertEqual(both, ["@F1@: DIV 1910"])
        self.assertEqual(self.review(old.format("Abt. 1898", 1900))["uncited_assertions"][1], "@I1@ Ada Roe: BIRT Abt. 1898")

    def couple(self, events: str, first: str = "", second: str = "") -> list[str]:
        return self.review(f"0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n{events}\n0 @I1@ INDI\n1 FAMS @F1@{first}\n0 @I2@ INDI\n1 FAMS @F1@{second}"
                           )["living_couple_events"]

    def test_marriages_of_living_couples_are_listed(self):
        """Q1021"""
        dead = "\n1 BIRT\n2 DATE 1930\n1 DEAT\n2 DATE 1990"
        events = "1 MARR\n2 DATE 12 JUN 1995\n2 PLAC Krakow\n1 DIV\n2 DATE 2009"
        found = self.couple(events)
        self.assertEqual(len(found), 1)
        for part in ("line 7: @F1@", "MARR", "DIV (line 10)", "@I1@", "@I2@"):
            self.assertIn(part, found[0])
        self.assertNotIn("Krakow", found[0])
        self.assertIn("@F1@", self.section("Family events of people who may be living"))
        one = self.couple(events, dead)
        self.assertEqual(len(one), 1)
        self.assertNotIn("@I1@", one[0])
        self.assertEqual(len(self.couple("1 MARR\n2 PLAC Mill", dead, "\n1 BIRT\n2 DATE 1960")), 1)
        self.assertEqual(len(self.couple("1 DIV\n2 NOTE In court", dead, "\n1 BIRT\n2 DATE 1960")), 1)
        self.assertEqual(len(self.couple("1 MARR\n2 DATE AFT 1900")), 1)
        self.assertEqual(len(self.couple("1 MARR\n2 DATE 1895", dead, "\n1 BIRT\n2 DATE 1960")), 1)
        self.assertEqual(self.couple(events, dead, dead), [])
        for quiet in ("1 MARR", "1 MARR Y", "1 MARR\n2 DATE Private\n2 PLAC Private", "1 MARR\n2 DATE", "1 NCHI 3", "1 NOTE Text",
                      # Nobody who married a century ago is alive.
                      "1 MARR\n2 DATE 1850\n2 PLAC Mill", "1 MARR\n2 DATE BET 1850 AND 1860", "1 MARR\n2 DATE około 1850\n1 DIV\n2 PLAC Mill"):
            with self.subTest(quiet=quiet):
                self.assertEqual(self.couple(quiet), [])

    def test_a_replaced_name_is_named(self):
        """Q921"""
        def names(before: str, after: str) -> list[str]:
            return self.compare(f"0 @I1@ INDI\n1 NAME {before}", f"0 @N@ NOTE x\n0 @I1@ INDI\n1 NAME {after}")["changed_names"]

        found = names("Anna /Berg/\n1 SEX F", "Otto /Lind/\n1 SEX M")
        self.assertEqual(len(found), 1)
        for part in ("@I1@", "Anna Berg (baseline line 5)", "Otto Lind (current line 6)", "SEX F is now M"):
            self.assertIn(part, found[0])
        self.assertIn("Otto Lind", self.section("Replaced names"))
        self.assertNotIn("SEX", names("Anna /Berg/", "Otto /Lind/\n1 SEX M")[0])
        self.assertEqual(len(names("Anna /Berg/\n1 BIRT\n2 DATE 1850", "Otto /Lind/\n1 BIRT\n2 DATE 1850")), 1)
        self.assertIn("Otto Lindberg", names("Anna /Berg/", "Otto /Lind\n2 CONC berg/")[0])
        for before, after in (("Anna /Berg/", "Anna Maria /Berg/"), ("Anna /Berg/", "ANNA /BERG/"), ("Anna Maria /Berg/", "Anna /Berg/"),
                              ("Jan /Łoś/", "jan  /ŁOŚ/"), ("Иван /Мельник/", "Иван Петрович /Мельник/"), ("Іван /Мельник/", "Іван /Мельник/"),
                              ("Jürgen /Roß/", "Ju\u0308rgen /Roß/"), ("Unknown /Berg/", "Anna /Berg/"), ("? /Berg/", "Anna /Berg/"), ("J. /Mill/", "J /Mill/"),
                              ("Anna /Berg/", "Otto /Lind/\n1 NAME Anna /Berg/"), ("Anna /Berg/", ""), ("Anna /Berg/", "Living /Berg/"), ("Anna /Berg/", "Private")):
            with self.subTest(after=after):
                self.assertEqual(names(before, after), [])
        self.assertEqual(len(names("Anna /Berg/", "Unknown /Berg/")), 1)
        reused = self.compare("0 @I1@ INDI\n1 NAME Anna /Berg/\n1 BIRT\n2 DATE 1850", "0 @I1@ INDI\n1 NAME Otto /Lind/\n1 BIRT\n2 DATE 1700")
        self.assertEqual((len(reused["id_reused"]), reused["changed_names"]), (1, []))

    def buried(self, end: str = "1 BURI\n2 DATE 1 MAY 1840", born: str = "1855", married: str = "1850", census: str = "1851") -> list[str]:
        return self.review(f"0 @I1@ INDI\n1 SEX M\n{end}\n1 FAMS @F1@\n0 @I2@ INDI\n1 SEX F\n{end}\n1 CENS\n2 DATE {census}\n1 FAMS @F1@\n"
                           f"0 @I3@ INDI\n1 BIRT\n2 DATE {born}\n1 FAMC @F1@\n0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n1 CHIL @I3@\n1 MARR\n2 DATE {married}"
                           )["chronology_warnings"]

    def test_a_burial_stands_for_a_missing_death_date(self):
        """Q905"""
        found = self.buried()
        self.assertEqual(found, [
            "@I2@: census after burial (CENS line 14, BURI line 12)",
            "@F1@: marriage after the burial of @I1@ (MARR line 25, @I1@ BURI line 7)",
            "@F1@: marriage after the burial of @I2@ (MARR line 25, @I2@ BURI line 12)",
            "@I3@: born over a year after the burial of father @I1@ (BIRT line 18, @I1@ BURI line 7)",
            "@I3@: born after the burial of mother @I2@ (BIRT line 18, @I2@ BURI line 12)"])
        self.assertEqual(len(self.buried("1 DEAT Y\n1 BURI\n2 DATE 1 MAY 1840")), 5)
        self.assertEqual(len(self.buried("1 DEAT\n2 DATE Unknown\n1 BURI\n2 DATE 1 MAY 1840")), 5)
        self.assertEqual(self.buried(born="1839", married="1830", census="1831"), [])
        for end in ("1 BURI\n2 DATE ABT 1840", "1 BURI N\n2 DATE 1840", "1 BURI\n2 PLAC Mill", "1 DEAT N\n1 BURI\n2 DATE 1840",
                    "1 DEAT\n2 DATE living\n1 BURI\n2 DATE 1840", "1 DEAT\n2 DATE ABT 1870\n1 BURI\n2 DATE 1840", "1 DEAT\n2 DATE 1870\n1 BURI\n2 DATE 1871",
                    "1 BURI\n2 DATE 1840\n1 BURI\n2 DATE 1870"):
            with self.subTest(end=end):
                self.assertEqual(self.buried(end), [])
        self.assertEqual(self.buried("1 BURI\n2 DATE BEF 1840"), found)
        self.assertTrue(all("DEAT line" in item for item in self.buried("1 DEAT\n2 DATE 30 APR 1840\n1 BURI\n2 DATE 1 MAY 1840")))

    def phones(self, text: str, tag: str = "NOTE") -> list[str]:
        return [item.split(".")[0] for item in self.review(f"0 @I1@ INDI\n1 {tag} {text}")["contact_details"]]

    def test_phone_numbers_inside_notes(self):
        """Q913"""
        for text in ("Cousin Anna, tel. +48 601 234 567", "+48601234567", "Phone: 555-0101", "phone number (555) 555-0101", "tel. 22-34-56", "Telefon 030/1234567",
                     "kom. 601 234 567", "тел. 8 (912) 345-67-89", "Телефон: 044 234 56 78", "mobile 0601 234 567", "Handy 0171 2345678", "tél. 06.12.34.56.78",
                     "nr tel.: 601-234-567", "* 1920 +12.05.1990, wnuk tel. 601 234 567", "tel. +48 60\n2 CONC 1 234 567", "(+44) 20 7946 0018", "Phone no. 5550101"):
            with self.subTest(text=text):
                self.assertEqual(self.phones(text), ["line 5: @I1@ NOTE"])
        listed = self.section("Contact details")
        self.assertIn("phone number", listed)
        self.assertNotIn("0101", listed)
        self.assertEqual(self.phones("Anna\n2 CONT tel. 601 234 567\n2 CONT end\n1 NOTE +49 30 1234567\n1 NOTE a@@example.org"),
                         ["line 6: @I1@ NOTE", "line 8: @I1@ NOTE", "line 9: @I1@ NOTE"])
        for text in ("film 1 234 567", "act 601/1890", "FHL film 1234567, item 3", "* 05.03.1820 +12.05.1890", "+ 12.05.1890", "+1820-1890", "+12 05 1890 akt 5", "+1890-05-12",
                     "Rozmowa tel. 12.05.2010 10:30", "tel. 12-05-2010", "Phone call, 12 May 2010", "Bell Telephone 1920-1945", "Telephone, 1920 1945", "Tel Aviv 1948-1950",
                     "Telefonbuch Berlin 1943, S. 1234", "Akta kom. 123/1950", "Kom. 1234567", "Ф. 384, оп. 15, д. 1234567", "Тело найдено 12.05.1943", "+52.229676 +21.012229",
                     "Sygn. 58/12/0/3/1234", "Microfilm C-9956", "https://example.com/?q=a+48601234567", "https://example.com/+48601234567", "He owned a telephone",
                     "KZ-Nr. 12345678", "матеріали 12345678", "phone 1234"):
            with self.subTest(text=text):
                self.assertEqual(self.phones(text), [])
        self.assertEqual(self.review("0 @R1@ REPO\n1 NAME Archive\n1 NOTE tel. +48 22 123 45 67")["contact_details"], [])

    def cited(self, first: str, second: str, tail: str = "") -> list[str]:
        body = "0 @I1@ INDI\n1 BIRT\n2 SOUR @S1@\n3 {}" + tail + "\n0 @S1@ SOUR\n1 TITL Register"
        return self.compare(body.format(first), body.format(second))["changed_citations"]

    def test_a_replaced_page_or_mark_is_named(self):
        """Q903"""
        start = "@I1@: BIRT citation @S1@"
        self.assertEqual([item.split(". ")[0] for item in self.cited("PAGE entry 12", "PAGE entry 21")],
                         [f"{start} PAGE replaced (baseline line 7, current line 7)"])
        self.assertIn("PAGE replaced", self.section("Replaced pages and quality marks"))
        self.assertNotIn("entry", self.section("Replaced pages and quality marks"))
        self.assertEqual([item.split(". ")[0] for item in self.cited("QUAY 1", "QUAY 3")], [f"{start} QUAY replaced (baseline line 7, current line 7)"])
        self.assertEqual(len(self.cited("PAGE entry 12\n3 QUAY 1", "PAGE entry 21\n3 QUAY 3")), 2)
        self.assertEqual(len(self.cited("PAGE entry\n4 CONC  12", "PAGE entry\n4 CONC  21")), 1)
        self.assertEqual(len(self.cited("PAGE entry 1", "PAGE entry 12")), 1)
        for before, after in (("QUAY 1", "QUAY 1\n3 PAGE entry 12"), ("PAGE", "PAGE entry 12"), ("PAGE Entry 12", "PAGE entry  12"), ("PAGE p. 12", "PAGE p.12"),
                              ("PAGE akt 12", "PAGE Akt 12"), ("PAGE арк. 3", "PAGE Арк.3"), ("PAGE S. 14", "PAGE s.14"), ("PAGE запись 5", "PAGE запись\n4 CONC  5"),
                              ("PAGE entry 12", "PAGE entry 12, f. 3"), ("PAGE entry 12", "QUAY 1"), ("QUAY 1", "PAGE entry 12")):
            with self.subTest(after=after):
                self.assertEqual(self.cited(before, after), [])
        two = "\n2 SOUR @S1@\n3 PAGE entry {}"
        self.assertEqual(self.cited("PAGE a 1" + two.format(2), "PAGE entry 2" + two.format(1).replace("entry", "a")), [])
        self.assertEqual(len(self.cited("PAGE a 1" + two.format(2), "PAGE a 1" + two.format(3))), 1)
        # One of two went, so the page of the other has no sure counterpart.
        self.assertEqual(self.cited("PAGE a 1" + two.format(2), "PAGE b 3"), [])
        homes = "0 @I1@ INDI\n1 RESI\n2 DATE {}\n2 SOUR @S1@\n3 PAGE {}\n1 RESI\n2 DATE 1900\n2 SOUR @S1@\n3 PAGE 9\n1 SOUR @S1@\n2 PAGE {}\n0 @S1@ SOUR\n1 TITL Register"
        self.assertEqual(self.compare(homes.format(1880, 5, 1), homes.format(1890, 6, 1))["changed_citations"], [])
        found = self.compare(homes.format(1880, 5, 1), homes.format(1880, 6, 2))["changed_citations"]
        self.assertEqual([item.split(" PAGE")[0] for item in found], ["@I1@: RESI citation @S1@", "@I1@: record citation @S1@"])
        plain = "0 @I1@ INDI\n1 BIRT\n2 SOUR {}\n3 PAGE {}"
        self.assertEqual(self.compare(plain.format("Book A", 1), plain.format("Book B", 2))["changed_citations"], [])
        self.assertEqual(len(self.compare(plain.format("Book A", 1), plain.format("Book A", 2))["changed_citations"]), 1)

    def test_words_beside_a_date_that_hide_nothing(self):
        """Q905, Q913, Q1011, Q1016, Q1021"""
        person = "0 @I1@ INDI\n1 NAME Ada /Mill/\n"
        for phrase in ("um 10 Uhr", "um 10:30 Uhr", "po południu", "после полудня", "після обіду", "at 9 o'clock", "about 10 a.m."):
            with self.subTest(phrase=phrase):
                rep = self.review(person + f"1 BIRT\n2 DATE 12 MAR 1881\n3 PHRASE {phrase}\n1 DEAT\n2 DATE 1850", version="7.0")
                self.assertEqual(len(rep["chronology_warnings"]), 1)
        for phrase in ("um 1881", "около 81", "after 12 MAR", "um den 10. März", "nach dem Taufbuch um 1880"):
            with self.subTest(phrase=phrase):
                rep = self.review(person + f"1 BIRT\n2 DATE 12 MAR 1881\n3 PHRASE {phrase}\n1 DEAT\n2 DATE 1850", version="7.0")
                self.assertEqual(rep["chronology_warnings"], [])
        rep = self.review(person + "1 DEAT\n2 DATE deceased\n1 BURI\n2 DATE 1840\n1 CENS\n2 DATE 1851")
        self.assertIn("census after burial", rep["chronology_warnings"][0])
        for word in ("pochowany", "interred", "buried", "похоронен", "похований", "beerdigt", "begraben"):
            with self.subTest(word=word):
                self.assertEqual(self.review(person + f"1 BIRT\n2 DATE 1960\n1 BURI\n2 DATE {word}")["possibly_living"], [])
        for words in ("possibly buried", "buried?", "prawdopodobnie zmarł", "возможно умер"):
            with self.subTest(words=words):
                self.assertEqual(len(self.review(person + f"1 BIRT\n2 DATE 1960\n1 BURI\n2 DATE {words}")["possibly_living"]), 1)
        for number, count in (("+ 48 601 234 567", 1), ("+ 12.03.1881", 0), ("+ 12 03 1881", 0), ("+ 1881-1890", 0)):
            with self.subTest(number=number):
                self.assertEqual(len(self.review(person + "1 NOTE " + number)["contact_details"]), count)
        couple = person + "1 FAMS @F1@\n0 @F1@ FAM\n1 HUSB @I1@\n1 MARR\n2 DATE 1840"
        self.assertEqual(self.review(couple)["living_couple_events"], [])
        self.assertEqual(self.review(couple + "\n1 DIV\n2 DATE 1850")["living_couple_events"], [])
        for later in ("AFT 2000", "FROM 1990"):
            old_divorce = couple.replace("1840", later) + "\n1 DIV\n2 DATE 1850"
            self.assertEqual(len(self.review(old_divorce)["living_couple_events"]), 1)
        self.assertEqual(len(self.review(couple.replace("1840", "1920") + "\n1 DIV\n2 DATE 2000")["living_couple_events"]), 1)

    def test_long_text_stays_fast(self):
        """Q913, Q1011, Q1016"""
        patterns = [getattr(gedcom_check, name) for name in ("PHONE_RE", "DATE_DOUBT_RE", "DEATH_WORD_RE", "LIVING_RE", "SERVICE_MAIL_RE")]
        for unit in ("a", "1", " ", "+", "+1", "1 ", "tel ", "tel. nr ", "tel 1 2 ", "kom", "(", "+1-", "phone number ", "en ", "vi", "not ", "тел. "):
            for pattern in patterns:
                with self.subTest(unit=unit, pattern=pattern.pattern[:30]):
                    start = time.process_time()
                    pattern.search(unit * 30000)
                    self.assertLess(time.process_time() - start, 0.5)


if __name__ == "__main__":
    unittest.main()
