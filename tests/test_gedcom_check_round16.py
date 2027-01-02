"""Fictional GEDCOM trees for the sixteenth review of gedcom_check."""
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
        return cls(2026, 12, 28)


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
CHECKS = ("format_warnings", "chronology_warnings", "parent_age_review", "age_review", "conflicting_dates")


class TestGedcomCheckRound16(unittest.TestCase):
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

    def check(self, tree: str, *args: str, old: str | None = None, code: int = 0) -> dict:
        self.path.write_text(tree, encoding="utf-8")
        if old is not None:
            self.baseline.write_text(old, encoding="utf-8")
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

    def swap(self, first: str, second: str, tree: str = TREE) -> str:
        self.assertIn(first, tree)
        return tree.replace(first, second, 1)

    def dates(self, found: dict) -> list[str]:
        return [item for key in CHECKS for item in found[key]]

    @staticmethod
    def line_of(tree: str, text: str, after: str = "") -> int:
        return tree[:tree.index(text, tree.index(after))].count("\n") + 1

    def test_the_base_tree_is_clean(self):
        """The tree of the other tests gives no warning."""
        found = self.registers(events="E-1,P-0001,birth,1851-03-12,Proven\n")
        self.assertEqual((found["register_errors"], found["register_warnings"], self.dates(found)), ([], [], []))

    # Privacy

    def test_recent_births_outside_notes(self):
        """Q1524"""
        text = "Ewa Mill, born 12 May 1988"
        places = {"TITL (media record)": f"0 @O1@ OBJE\n1 TITL {text}", "NOTE (media record)": f"0 @O1@ OBJE\n1 NOTE {text}", "TITL (source)": f"0 @S1@ SOUR\n1 TITL {text}",
                  "NOTE (source)": f"0 @S1@ SOUR\n1 NOTE {text}", "TITL": f"0 @I1@ INDI\n1 OBJE\n2 TITL {text}", "PAGE": f"0 @I1@ INDI\n1 OCCU\n2 SOUR @S1@\n3 PAGE {text}\n0 @S1@ SOUR",
                  "EVEN": f"0 @I1@ INDI\n1 EVEN {text}", "FACT": f"0 @I1@ INDI\n1 FACT {text}", "_BIO": f"0 @I1@ INDI\n1 _BIO {text}", "OCCU": f"0 @I1@ INDI\n1 OCCU {text}",
                  "DSCR": f"0 @I1@ INDI\n1 DSCR {text}", "TITL (split)": "0 @S1@ SOUR\n1 TITL Ewa Mill, bo\n2 CONC rn 12 May 1988"}
        for tag, body in places.items():
            with self.subTest(tag=tag):
                found = self.body(body)["births_in_notes"]
                self.assertEqual(len(found), 1, found)
                self.assertIn(f" {tag.split()[0]}. The text gives a birth", found[0])
                self.assertNotIn("Ewa", found[0])
        self.assertIn("1 note line with a recent birth", self.text)
        for title in ("Births 1930-1935", "Born 1988", "Index of persons born 1930-1935", "Urodzenia 1930-1935", "Метрическая книга, родившиеся 1930", "Geburten 1930-1940", "People born 1880", "Народження 1930-1935"):
            with self.subTest(title=title):
                self.assertEqual(self.body(f"0 @S1@ SOUR\n1 TITL {title}\n0 @I1@ INDI\n1 OCCU\n2 SOUR @S1@\n3 PAGE {title}")["births_in_notes"], [])
        self.assertEqual(self.body("0 @I1@ INDI\n1 BIRT\n2 DATE (born 12 May 1988)\n1 _UPD born 1988\n0 @R1@ REPO\n1 NAME Archive")["births_in_notes"], [])

    def test_open_life_in_a_note(self):
        """Q1525"""
        def births(text: str, record: str = "0 @I1@ INDI\n1 BIRT\n2 DATE 1851\n1 DEAT Y\n1 NOTE") -> int:
            return len(self.body(f"{record} {text}")["births_in_notes"])

        for text in ("Children: Ewa Mill (1988- ), Tom Mill (1991-)", "Ewa Mill (1988 - living)", "Ewa Mill (1988–)", "Ewa Mill (1988 - ?)", "Dzieci: Ewa Młyn (1988- żyje)", "Дети: Анна Мельник (1988- )",
                     "Діти: Оксана Коваль (1988 – жива)", "Kinder: Jörg MÜLLER (1988 - lebt)", "Ewa Mill (12 May 1988 - )", "Ewa Mill (1988- ), Tom Mill died 1990", "Living /Mill/ (1988-)"):
            with self.subTest(text=text):
                self.assertEqual(births(text), 1)
        for text in ("Ewa Mill (1931-1999)", "In these years 1988- the house stood", "fond 12 (1988-)", "Ewa Mill (1888- )", "Rocznik Lubelski (1988- )", "Genealogical Journal (1988-)", "He lived in Kutno (1988-)",
                     "Газета Вестник (1988- )", "Zeitschrift für Ostforschung (1988- )", "mieszkał w Kutnie (1988-)"):
            with self.subTest(text=text):
                self.assertEqual(births(text), 0)
        self.assertEqual(births("Ewa Mill (1988- )", "0 @O1@ OBJE\n1 TITL"), 1)
        self.assertEqual(births("Studia Podlaskie (1988- )", "0 @S1@ SOUR\n1 TITL"), 0)
        # The note repeats the birth of the dead person of the record.
        self.assertEqual(self.body("0 @I1@ INDI\n1 NAME Ewa /Mill/\n1 BIRT\n2 DATE 1931\n1 DEAT\n2 DATE 1999\n1 NOTE Ewa Mill (1931- )")["births_in_notes"], [])

    def test_hidden_record_with_details(self):
        """Q1522"""
        details = "1 OCCU dentist\n1 EDUC Medical University\n2 DATE 2012\n1 RESI\n2 ADDR Long Street 5\n1 OBJE\n2 FILE a.jpg\n1 _HOBBY chess"
        found = self.body(f"0 @I7@ INDI\n1 NAME Living /Mill/\n1 SEX F\n{details}\n1 _UID 12345")["hidden_records_with_details"]
        self.assertEqual(found, ["line 7: @I7@ hides the name of a person, but it still holds OCCU (line 7), EDUC (line 8), RESI (line 10), OBJE (line 12), _HOBBY (line 14). "
                                 "Remove what the person did not agree to share."])
        self.assertIn("1 hidden record with details", self.text.splitlines()[-1])
        for body in ("1 NAME Living /Mill/\n1 SEX F\n1 REFN 5\n1 RESN privacy\n1 CHAN\n2 DATE 1 MAY 2020\n1 BIRT\n1 DEAT N\n1 _LIVING Y\n1 _UID 12345", f"1 NAME Ewa /Mill/\n{details}",
                     # A private is also a soldier. This one is dead.
                     f"1 NAME Private John /Hart/\n1 DEAT\n2 DATE 1916\n{details}"):
            with self.subTest(body=body):
                self.assertEqual(self.body(f"0 @I7@ INDI\n{body}")["hidden_records_with_details"], [])
        for name in ("Żyjąca /Młyn/", "Живая /Мельник/", "Lebend /Müller/", "Прихована /Коваль/", "Приховано /Коваль/"):
            with self.subTest(name=name):
                self.assertEqual(len(self.body(f"0 @I7@ INDI\n1 NAME {name}\n1 OCCU x1")["hidden_records_with_details"]), int(name != "Прихована /Коваль/"))

    def test_phone_of_an_archive_is_public(self):
        """Q827"""
        lines = "1 PHON +48 85 555 01 02\n1 EMAIL office@archive.example\n1 FAX +48 85 555 01 03"
        self.assertEqual(self.body(f"0 @R1@ REPO\n1 NAME State Archive\n{lines}")["contact_details"], [])
        for record in ("0 @U1@ SUBM\n1 NAME Ida", "0 @I1@ INDI\n1 NAME Ida /Vale/"):
            with self.subTest(record=record):
                self.assertEqual(len(self.body(f"{record}\n{lines}")["contact_details"]), 3)

    def test_common_death_words(self):
        """Q819"""
        def living(value: str) -> int:
            return len(self.body(f"0 @I1@ INDI\n1 BIRT\n2 DATE 1940\n1 DEAT {value}\n2 DATE 1990")["possibly_living"])

        for value in ("umarł", "Umarła w Łodzi", "скончался", "Скончалась в Киеве", "gest. in Berlin", "zm. w Łodzi", "ум. в Киеве", "Passed away"):
            with self.subTest(value=value):
                self.assertEqual(living(value), 0)
        for value in ("zaginął", "Vermisst", "not passed away", "gestern gesehen", "zmiana adresu", "nie umarł", "ум", "умный", "зм. адреса"):
            with self.subTest(value=value):
                self.assertEqual(living(value), 1)

    # Dates

    def test_custom_event_before_birth(self):
        """Q1508"""
        def found(event: str) -> list[str]:
            return self.dates(self.body(f"0 @I1@ INDI\n1 BIRT\n2 DATE 10 MAR 1851\n1 DEAT\n2 DATE 2 FEB 1910\n{event}"))

        item, = found("1 EVEN\n2 TYPE Military Service\n2 DATE 1780")
        self.assertIn("EVEN (Military Service) line 11", item)
        self.assertIn("BIRT line 6", item)
        self.assertIn("parent", item)
        for event in ("1 FACT\n2 TYPE Arrival\n2 DATE 12 MAY 1845", "1 WILL\n2 DATE 1845"):
            self.assertEqual(len(found(event)), 1)
        self.assertNotIn("Cancer", found("1 EVEN\n2 TYPE Cancer of Ewa\n2 DATE 1780")[0])
        for event in ("1 EVEN\n2 TYPE Obituary\n2 DATE 1912", "1 EVEN\n2 TYPE Military Service\n2 DATE 1851", "1 EVEN\n2 TYPE Arrival\n2 DATE ABT 1845", "1 EVEN N\n2 DATE 1780", "1 PROB\n2 DATE 1911",
                      "1 FACT farmer\n2 TYPE Zawód\n2 DATE 1880", "1 EVEN\n2 TYPE Прибытие\n2 DATE 1870"):
            with self.subTest(event=event):
                self.assertEqual(found(event), [])
        self.assertEqual(len(found("1 EVEN\n2 TYPE Arrival\n2 DATE 1780\n1 FACT\n2 DATE 1790")), 1)
        # An ordinary fact beside it keeps its own warning.
        self.assertEqual(len(found("1 EVEN\n2 TYPE Arrival\n2 DATE 1780\n1 OCCU smith\n2 DATE 1790")), 2)

    def test_a_year_with_a_gap(self):
        """Q1510"""
        def found(value: str) -> list[str]:
            return self.body(f"0 @I1@ INDI\n1 BIRT\n2 DATE {value}")["format_warnings"]

        for value in ("5 MAY 188 0", "18 80", "188 0", "MAY 18 80", "ABT 18 80", "5 May 188 0", "1 880"):
            with self.subTest(value=value):
                items = found(value)
                self.assertEqual(len(items), 1, items)
                self.assertTrue(items[0].startswith("line 6: the year in DATE has a gap, so the date checks skip it."), items[0])
        for value in ("UNKNOWN", "(stillborn)", "(18 80)", "12 80", "18", "987", "nieznana", "неизвестно", "unbekannt", "невідомо", "5 MAY 188", "MAY 1880", "@#DHEBREW@ 5 TSH", "stillborn", "Easter"):
            with self.subTest(value=value):
                self.assertEqual(found(value), [])
        self.assertEqual(self.body("0 @I1@ INDI\n1 BIRT\n2 DATE\n3 PHRASE 18 80", version="7.0")["format_warnings"], [])
        self.assertIn("two digits", found("12 MAR 81")[0])

    def test_approximate_dates_in_the_wrong_order(self):
        """Q1018"""
        def person_dates(born: str, died: str) -> list[str]:
            return self.dates(self.body(f"0 @I1@ INDI\n1 BIRT\n2 DATE {born}\n1 DEAT\n2 DATE {died}"))

        for born, died in (("ABT 1880", "1850"), ("1880", "ABT 1850"), ("EST 1880", "CAL 1850"), ("ABT MAY 1880", "3 MAY 1850")):
            with self.subTest(born=born, died=died):
                found = person_dates(born, died)
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], r"DEAT line 8, BIRT line 6.*Review")
        for born, died in (("ABT 1850", "1845"), ("ABT 1850", "1840"), ("ABT 1850", "ABT 1835"), ("BEF 1880", "1850"), ("ABT 1850", "1900")):
            with self.subTest(born=born, died=died):
                self.assertEqual(person_dates(born, died), [])
        self.assertEqual(person_dates("AFT 1880", "BEF 1850"), ["@I1@: death before birth (DEAT line 8, BIRT line 6)"])

        def family(father: str, child: str, link: str = "") -> dict:
            return self.body(f"0 @I1@ INDI\n1 SEX M\n1 BIRT\n2 DATE {father}\n1 FAMS @F1@\n0 @I2@ INDI\n1 BIRT\n2 DATE {child}\n1 FAMC @F1@{link}\n0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@")

        found = self.dates(family("ABT 1880", "ABT 1840"))
        self.assertEqual(len(found), 1, found)
        self.assertRegex(found[0], r"@I2@.*parent @I1@.*BIRT line 11, @I1@ BIRT line 7")
        self.assertEqual(len(family("ABT 1880", "1840")["parent_age_review"]), 1)
        self.assertEqual(len(family("1880", "1840")["chronology_warnings"]), 1)
        for father, child, link in (("ABT 1850", "ABT 1880", ""), ("ABT 1850", "1845", ""), ("ABT 1880", "ABT 1840", "\n2 PEDI adopted")):
            with self.subTest(father=father, child=child):
                self.assertEqual(self.dates(family(father, child, link)), [])

    def test_julian_and_gregorian_dates_years_apart(self):
        """Q1017"""
        def found(born: str, died: str, more: str = "") -> dict:
            return self.body(f"0 @I1@ INDI\n1 SEX M\n1 BIRT\n2 DATE {born}\n1 DEAT\n2 DATE {died}\n1 FAMS @F1@\n0 @I2@ INDI\n1 FAMC @F1@{more}\n0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@")

        items = found("@#DJULIAN@ 5 MAR 1880", "7 MAY 1850")["chronology_warnings"]
        self.assertEqual(items, ["@I1@: death before birth (DEAT line 9, BIRT line 7)"])
        items = found("@#DJULIAN@ 5 MAR 1880", "7 MAY 1920", "\n1 BIRT\n2 DATE @#DJULIAN@ 5 MAR 1860")["chronology_warnings"]
        self.assertEqual(items, ["@I2@: born before parent @I1@ (BIRT line 14, @I1@ BIRT line 7)"])
        for born, died in (("@#DJULIAN@ 5 MAR 1880", "5 MAR 1880"), ("17 MAR 1880", "@#DJULIAN@ 5 MAR 1880"), ("19 MAR 1880", "@#DJULIAN@ 5 MAR 1880"), ("@#DJULIAN@ 5 MAR 1880", "7 MAY 1920")):
            with self.subTest(born=born, died=died):
                self.assertEqual(self.dates({**found(born, died), "format_warnings": []}), [])
        two = self.body("0 @I1@ INDI\n1 BIRT\n2 DATE @#DJULIAN@ 5 MAR 1880\n1 BIRT\n2 DATE 17 MAR 1880")
        self.assertEqual(two["conflicting_dates"], [])
        self.assertEqual(len(self.body("0 @I1@ INDI\n1 BIRT\n2 DATE @#DJULIAN@ 5 MAR 1980")["possibly_living"]), 1)

    def test_foreign_words_for_before_and_about(self):
        """Q1416"""
        def advice(value: str) -> str:
            item, = self.body(f"0 @I1@ INDI\n1 BIRT\n2 DATE {value}")["format_warnings"]
            return item

        for code, values in (("BEF", ("voor 1850", "före 1850", "før 1850", "ennen 1850", "před 1850", "înainte de 1850", "πριν 1850", "vor 1850", "fo\u0308re 1850")),
                             ("ABT", ("omstreeks 1850", "omkring 1850", "noin 1850", "kolem 1850", "în jur de 1850", "um 1850")), ("AFT", ("na 1900", "efter 1900", "etter 1900", "po 1900"))):
            for value in values:
                with self.subTest(value=value):
                    self.assertIn(f"Write {code}, as in {code} 1850", advice(value))
        self.assertIn("cannot read this DATE", advice("vooraan 1850"))
        old, new = (f"0 @I1@ INDI\n1 BIRT\n2 DATE {value}" for value in ("voor 1850", "BEF 1850"))
        found = self.body(new, old=f"0 HEAD\n1 GEDC\n2 VERS 5.5.1\n{old}\n0 TRLR\n")["diff"]
        self.assertEqual((found["changed_dates"], found["removed_facts"]), ([], []))

    def test_probate_and_family_events_around_a_death(self):
        """Q1224"""
        def found(events: str, family: str = "") -> list[str]:
            return self.dates(self.body(f"0 @I1@ INDI\n1 SEX M\n1 DEAT\n2 DATE 5 MAY 1880\n{events}1 FAMS @F1@\n0 @F1@ FAM\n1 HUSB @I1@{family}"))

        self.assertEqual(found("1 PROB\n2 DATE 1 JAN 1870\n"), ["@I1@: probate before death (PROB line 9, DEAT line 7)"])
        self.assertEqual(found("", "\n1 ENGA\n2 DATE 1885\n1 DIV\n2 DATE 1886"), ["@F1@: engagement after the death of @I1@ (ENGA line 12, @I1@ DEAT line 7)",
                                                                              "@F1@: divorce after the death of @I1@ (DIV line 14, @I1@ DEAT line 7)"])
        for events, family in (("1 PROB\n2 DATE 1 JAN 1881\n", ""), ("1 PROB\n2 DATE 1880\n", ""), ("", "\n1 DIV"), ("", "\n1 DIV Y"), ("", "\n1 DIV N\n2 DATE 1886"), ("", "\n1 DIV\n2 DATE 1879\n1 ENGA\n2 DATE 1870")):
            with self.subTest(events=events, family=family):
                self.assertEqual(found(events, family), [])

    def test_siblings_too_close_together(self):
        """Q809"""
        def found(first: str, second: str, wives: str = "WW", link: str = "", more: str = "") -> list[str]:
            """WX gives two wives of one father, and WW gives a second family of the mother. Both children are in the first one if wives has one letter."""
            homes = "@F1@", "@F2@" if len(wives) == 2 else "@F1@"
            body = "0 @I1@ INDI\n1 SEX M\n" + "".join(f"1 FAMS {x}\n" for x in dict.fromkeys(homes) if x == "@F1@" or wives == "WX")
            body += "0 @I2@ INDI\n1 SEX F\n" + "".join(f"1 FAMS {x}\n" for x in dict.fromkeys(homes) if x == "@F1@" or wives == "WW") + "0 @I5@ INDI\n1 SEX F" + ("\n1 FAMS @F2@" if wives == "WX" else "\n1 NAME Ida /Vale/")
            body += f"\n0 @I3@ INDI\n1 BIRT\n2 DATE {first}\n1 FAMC @F1@\n0 @I4@ INDI\n1 BIRT\n2 DATE {second}\n1 FAMC {homes[1]}{link}\n0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n1 CHIL @I3@"
            body += "\n1 CHIL @I4@" if len(wives) == 1 else f"\n0 @F2@ FAM{'' if wives == 'WW' else chr(10) + '1 HUSB @I1@'}\n1 WIFE {'@I2@' if wives == 'WW' else '@I5@'}\n1 CHIL @I4@"
            return self.dates(self.body(body + more))

        for wives in ("W", "WW"):
            items = found("1 MAR 1808", "1 JUL 1808", wives)
            self.assertEqual(len(items), 1, items)
            self.assertRegex(items[0], r"@I3@ and @I4@.*122 days apart.*@I2@.*BIRT line \d+ and line \d+")
        for first, second, wives, link in (("1 MAR 1808", "3 MAR 1808", "W", ""), ("1808", "1 JUL 1808", "W", ""), ("MAR 1808", "JUL 1808", "W", ""), ("1 MAR 1808", "1 JUL 1808", "WX", ""), ("1 MAR 1808", "1 JAN 1809", "W", ""),
                                           ("1 MAR 1808", "1 JUL 1808", "W", "\n2 PEDI adopted"), ("ABT 1808", "1 JUL 1808", "W", ""), ("1 MAR 1808", "1 JUL 1808", "W", "\n2 NOTE stepson of Anna")):
            with self.subTest(first=first, second=second, wives=wives, link=link):
                self.assertEqual(found(first, second, wives, link), [])

    # Tree review

    def test_duplicates_in_old_russian_letters(self):
        """Q1516"""
        def pairs(first: str, second: str) -> int:
            return len(self.body("\n".join(f"0 @I{i}@ INDI\n1 NAME {name}\n1 BIRT\n2 DATE 4 MAY 1850" for i, name in enumerate((first, second), 1)))["possible_duplicates"])

        for first, second in (("Алексѣй /Бѣлов/", "Алексей /Белов/"), ("Ѳедоръ /Мельникъ/", "Федор /Мельник/"), ("Марія /Мельникъ/", "Мария /Мельник/")):
            with self.subTest(first=first):
                self.assertEqual(pairs(first, second), 1)
        for first, second in (("Марина /Мельник/", "Мария /Мельник/"), ("Петр /Белов/", "Павел /Белов/")):
            self.assertEqual(pairs(first, second), 0)

    def test_event_with_two_dates(self):
        """Q1514"""
        lost = self.swap("1 DEAT\n2 DATE 4 APR 1915", "2 DATE 4 APR 1915")
        found = self.check(lost, old=TREE)
        item, = found["format_warnings"]
        self.assertTrue(item.startswith("line 10: BIRT holds two DATE lines (lines 10 and 13)"), item)
        self.assertIn("1 DEAT", item)
        self.assertEqual(found["diff"]["new_format_warnings"], [item])
        item, = self.body("0 @I1@ INDI\n1 OCCU smith\n2 DATE 1880\n2 PLAC Kutno\n2 DATE 2 FEB 1910\n2 PLAC Bielsk")["format_warnings"]
        self.assertIn("(lines 6 and 8)", item)
        item, = self.body("0 @I1@ INDI\n1 OCCU smith\n2 PLAC Kutno\n2 PLAC Bielsk")["format_warnings"]
        self.assertIn("PLAC lines (lines 6 and 7)", item)
        self.assertNotIn("date checks", item)
        for body in ("1 OCCU smith\n2 DATE 1880\n3 PHRASE about 1880", "1 OCCU smith\n2 DATE 1880\n1 OCCU miller\n2 DATE 1890", "1 BIRT\n2 DATE 1880\n2 SOUR @S1@\n3 DATA\n4 DATE 1900"):
            with self.subTest(body=body):
                self.assertEqual(self.body(f"0 @I1@ INDI\n{body}\n0 @S1@ SOUR", version="7.0")["format_warnings"], [])

    def test_name_with_two_alphabets(self):
        """Q925"""
        def found(name: str) -> list[str]:
            return self.body(f"0 @I1@ INDI\n1 NAME {name}")["format_warnings"]

        item, = found("Иван /Иванoв/")
        self.assertTrue(item.startswith("line 5: a word in NAME mixes Latin and Cyrillic letters"), item)
        self.assertIn("Latin: o", item)
        self.assertEqual(len(found("Иван /Иванoв/\n2 SURN Иванoв")), 1)
        self.assertIn("Cyrillic: а", found("Jаn /Mill/")[0])
        for name in ("Иван /Smith/", "Иван IV /Грозный/", "Иван/Smith/", "Łucja /Żółw/", "Оксана /Ґалаґан-Smith/", "Jörg /Müller/", "Ivan (Иван) /Petrov/"):
            with self.subTest(name=name):
                self.assertEqual(found(name), [])

    def test_names_and_events_that_need_no_citation(self):
        """Q1107"""
        def uncited(body: str) -> list[str]:
            return self.body(f"0 @I1@ INDI\n{body}")["uncited_assertions"]

        for body in ("1 NAME //", "1 NAME ? /?/", "1 NAME Living /Hart/", "1 NAME N.N. /N.N./", "1 DEAT N", "1 NAME Unknown", "1 NAME Żyjący /Młyn/", "1 NAME Неизвестно", "1 NAME Unbekannt /Unbekannt/"):
            with self.subTest(body=body):
                self.assertEqual(uncited(body), [])
        for body in ("1 NAME Anna /Hart/", "1 DEAT Y", "1 NAME Anna /?/", "1 NAME ? /Hart/", "1 NAME Private John /Hart/", "1 BIRT\n2 DATE 1880", "1 NAME //\n2 GIVN Anna", "1 BIRT\n2 NOTE at home", "1 OCCU smith", "1 MARR Y", "1 NAME Невядомая /Мельник/"):
            with self.subTest(body=body):
                self.assertEqual(len(uncited(body)), 1)

    def test_one_sided_link_names_the_repair(self):
        """Q1417"""
        tree = self.swap("1 CHIL @I4@\n", "")
        found = self.check(tree, code=1)
        line = self.line_of(tree, "1 FAMC @F1@", "0 @I4@")
        self.assertEqual(found["reciprocity_issues"], [f"@I4@ FAMC @F1@: @F1@ is missing @I4@ as CHIL (line {line}). Add 1 CHIL @I4@ to @F1@, or remove the link on line {line} if it is wrong."])
        tree = self.swap("1 FAMC @F1@\n1 FAMS @F2@", "1 FAMC @F1@")
        item, = self.check(tree, code=1)["reciprocity_issues"]
        self.assertEqual(item, f"@F2@ HUSB @I3@: @I3@ is missing FAMS @F2@ (line {self.line_of(tree, '1 HUSB @I3@')}). Add 1 FAMS @F2@ to @I3@, or remove the link on line "
                               f"{self.line_of(tree, '1 HUSB @I3@')} if it is wrong.")
        item, = self.check(self.swap("1 WIFE @I5@\n", ""), code=1)["reciprocity_issues"]
        self.assertIn("Add 1 WIFE @I5@ to @F2@", item)
        # A second wife in the same place would be the next error.
        item, = self.check(self.swap("1 FAMC @F1@\n0 @I5@", "1 FAMC @F1@\n1 FAMS @F2@\n0 @I5@"), code=1)["reciprocity_issues"]
        self.assertNotIn("Add 1 WIFE", item)
        self.assertIn("@I4@ FAMS @F2@", item)
        moved = self.swap("1 SEX M\n", "1 SEX M\n1 NOTE a new line above\n", self.swap("1 CHIL @I4@\n", ""))
        self.assertEqual(self.check(moved, old=self.swap("1 CHIL @I4@\n", ""), code=1)["diff"]["new_reciprocity_issues"], [])

    def test_more_children_than_recorded(self):
        """Q1403"""
        def found(number: int, link: str = "") -> dict:
            return self.check(self.swap("1 CHIL @I3@\n", f"1 NCHI {number}\n2 SOUR @S1@\n3 PAGE act 9\n1 CHIL @I3@\n", TREE.replace("1 FAMC @F1@\n", f"1 FAMC @F1@\n{link}")))

        item, = found(1)["more_children_than_recorded"]
        self.assertRegex(item, r"^line \d+: @F1@ NCHI gives 1, but the tree links 2\. ")
        self.assertEqual(found(1)["children_to_find"], [])
        for number, link in ((2, ""), (3, ""), (0, "2 PEDI adopted\n"), (0, "2 PEDI foster\n")):
            with self.subTest(number=number, link=link):
                self.assertEqual(found(number, link)["more_children_than_recorded"], [])
        self.assertEqual(len(found(3)["children_to_find"]), 1)

    # Case registers

    def test_event_dates_of_a_spreadsheet(self):
        """Q1521"""
        def found(*dates: str) -> list[str]:
            return self.registers(events="".join(f"E-00{i},P-0003,birth,{day},Proven\n" for i, day in enumerate(dates, 1)))["register_warnings"]

        for day in ("05/05/1890", "05.05.1890", "5 May 1890", "1890-13-05"):
            with self.subTest(day=day):
                item, = found(day)
                self.assertTrue(item.startswith("E-001: "), item)
                self.assertIn("YYYY-MM-DD", item)
        item, = found(*["05/05/1880"] * 7)
        self.assertTrue(item.startswith("E-001, E-002, E-003 and 4 more: "), item)
        self.assertEqual(found("", "1880-05-05", "1880-05", "1880"), [])
        self.assertEqual(len(found("05/05/1890", "1890-05-05")), 2)
        self.assertEqual(self.registers(events="E-1,P-0003,letter,05/05/1890,Proven\nE-2,P-0099,birth,05/05/1890,Proven\nE-3,P-0003,birth,05/05/1890,Unproven\n")["register_warnings"], [])

    def test_marriage_without_a_date_in_the_tree(self):
        """Q1507"""
        event = "E-006,P-0003;P-0005,marriage,1908-02-10,Proven\n"
        for tree in (self.swap("2 DATE 10 FEB 1908\n", ""), self.swap("1 MARR\n2 DATE 10 FEB 1908\n2 SOUR @S1@\n3 PAGE act 4\n", "")):
            item, = self.registers(tree, events=event)["register_warnings"]
            self.assertTrue(item.startswith("E-006: event-register.csv gives the marriage of P-0003 and P-0005 as 1908-02-10 (Proven), but @F2@ has no marriage date in the tree."), item)
        item, = self.registers(tree, PEOPLE.replace("Ewa Lis,deceased", "Ewa Lis,presumed-deceased"), events=event)["register_warnings"][:1]
        self.assertNotIn("1908", item)
        two = self.swap("0 @S1@ SOUR", "0 @F3@ FAM\n1 HUSB @I3@\n1 WIFE @I5@\n0 @S1@ SOUR", tree.replace("1 FAMS @F2@", "1 FAMS @F2@\n1 FAMS @F3@"))
        for name, other in (("about", self.swap("10 FEB 1908", "ABT 1908")), ("two families", two), ("complete", TREE), ("denied", self.swap("1 MARR\n2 DATE 10 FEB 1908\n", "1 MARR N\n"))):
            with self.subTest(name=name):
                self.assertFalse([item for item in self.registers(other, events=event)["register_warnings"] if "no marriage date" in item])

    def test_partners_without_a_marriage(self):
        """Q1210"""
        relations = RELATIONS.replace("P-0003,spouse-of,P-0005,Proven", "P-0003,partner-of,P-0005,{}")
        found = self.registers(relations=relations.format("Proven"))
        self.assertEqual((found["register_errors"], found["register_warnings"]), ([], []))
        partner = self.registers(relations=relations.format("Disproven"), code=1)
        spouse = self.registers(relations=relations.format("Disproven").replace("partner-of", "spouse-of"), code=1)
        self.assertEqual(partner["register_errors"], spouse["register_errors"])
        self.assertEqual(partner["register_warnings"], [])
        # An established marriage stands, also beside a partner row that failed.
        found = self.registers(relations=RELATIONS + "R-9,P-0003,partner-of,P-0005,Disproven\nR-10,P-0001,partner-of,P-0005,Proven\n")
        self.assertEqual((found["register_errors"], found["register_warnings"]), ([], []))
        self.assertIn("has no spouse-of/spouse row", self.registers(relations=RELATIONS.replace("R-8,P-0003,spouse-of,P-0005,Proven\n", ""))["register_warnings"][0])

    def test_register_id_in_another_form(self):
        """Q1526"""
        for refn in ("p-0003", "P0003", "P-3", "Р-0003", "p 3"):
            with self.subTest(refn=refn):
                tree = self.swap("REFN P-0003", f"REFN {refn}")
                found = [item for item in self.registers(tree)["register_warnings"] if "couple" not in item.casefold()]
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith(f"line {self.line_of(tree, 'REFN ' + refn)}: @I3@ has REFN {refn}, which seems to mean P-0003"), found[0])
        found = self.registers(self.swap("REFN P-0003", "REFN P-0033"))["register_warnings"]
        self.assertTrue(any("person-register.csv has no such person" in item for item in found))
        self.assertTrue(any("Add the person" in item for item in found))
        both = self.registers(self.swap("REFN P-0003", "REFN p-3"), PEOPLE + "P-3,Ida Vale,deceased,\n")["register_warnings"]
        self.assertFalse([item for item in both if "seems to mean" in item])
        every = self.registers(TREE.replace("REFN P-", "REFN p-"))["register_warnings"]
        self.assertEqual(sum("seems to mean" in item for item in every), 6)
        self.assertEqual(self.registers(self.swap("REFN P-0001", "REFN P-0001\n1 REFN p-0002"))["register_warnings"], [])

    def test_couple_with_one_unmapped_spouse(self):
        """Q459"""
        found = self.registers(self.swap("1 REFN P-0005\n", ""))["register_warnings"]
        items = [item for item in found if "@F2@" in item]
        self.assertEqual(len(items), 1, found)
        self.assertRegex(items[0], r"1 couple.*@F2@ \(P-0003 and @I5@\)")
        found = self.registers(TREE.replace("1 REFN P-0005\n", "").replace("1 REFN P-0002\n", ""))["register_warnings"]
        items = [item for item in found if "ouples" in item]
        self.assertEqual(len(items), 1, found)
        self.assertIn("@F1@ (P-0001 and @I2@), @F2@ (P-0003 and @I5@)", items[0])
        self.assertFalse([item for item in self.registers(TREE.replace("1 REFN P-0005\n", "").replace("1 REFN P-0003\n", ""))["register_warnings"] if "@F2@" in item])

    # Comparison

    def test_result_in_the_json_output(self):
        """Q1512"""
        for tree, old, code in ((TREE, None, 0), (self.swap("1 CHIL @I4@\n", ""), None, 1), (self.swap("5 MAY 1880", "5 MAY 1840"), TREE, 0)):
            with self.subTest(code=code):
                result = self.check(tree, old=old, code=code)["summary"]
                self.assertEqual(result["sentence"], self.text.rstrip("\n").splitlines()[-1])
                self.assertEqual(result["exit_code"], code)
                self.assertTrue(result["sentence"].startswith(f"Result: {result['errors']} error"))
                self.assertIn(f", {result['warnings']} warning", result["sentence"])
        self.assertGreater(result["warnings"], 0)

    def test_a_more_exact_date_is_no_conflict(self):
        """Q904"""
        def changed(first: str, second: str) -> str:
            old = f"0 HEAD\n1 GEDC\n2 VERS 5.5.1\n0 @I1@ INDI\n1 BIRT\n2 DATE {first}\n0 TRLR\n"
            item, = self.body(f"0 @I1@ INDI\n1 BIRT\n2 DATE {second}", old=old)["diff"]["changed_dates"]
            return item

        for first, second in (("1850", "12 MAR 1850"), ("MAR 1850", "12 MAR 1850"), ("1850", "MAR 1850"), ("ABT 1850", "12 MAR 1850")):
            with self.subTest(first=first, second=second):
                self.assertNotIn("conflicting", changed(first, second))
                self.assertIn("more exact", changed(first, second))
        for first, second in (("1850", "12 MAR 1851"), ("12 MAR 1850", "1850"), ("ABT 1850", "12 MAR 1851"), ("1850", "@#DJULIAN@ 12 MAR 1850")):
            with self.subTest(first=first, second=second):
                self.assertIn("keep a conflicting date in a note", changed(first, second))

    def test_replaced_marks(self):
        """Q1003"""
        old = self.swap("1 REFN P-0001\n", "1 REFN P-0001\n1 ASSO @I5@\n2 RELA godfather\n")
        new = self.swap("1 SEX M\n1 REFN P-0001\n1 ASSO @I5@", "1 SEX F\n1 REFN P-0002\n1 ASSO @I6@", old)
        self.assertEqual(self.check(new, old=old)["diff"]["changed_marks"], [
            "@I1@: SEX M (baseline line 7) is now F (current line 7). Check the new value against the source.",
            "@I1@: REFN P-0001 (baseline line 8) is now P-0002 (current line 8). Check the new value against the source.",
            "@I1@: ASSO @I5@ (baseline line 9) is now @I6@ (current line 9). Check the new value against the source."])
        self.assertIn("3 replaced values", self.text)
        for second in (old, old.replace("1 SEX M", "1 SEX m"), old.replace("REFN P-0001\n", "REFN P-0001\n1 REFN 77\n"), old.replace("1 ASSO @I5@\n2 RELA godfather\n", "")):
            self.assertEqual(self.check(second, old=old)["diff"]["changed_marks"], [])
        self.assertEqual(self.check(old, old=old.replace("1 SEX M", "1 SEX U"))["diff"]["changed_marks"], [])
        item, = self.check(self.swap("REFN P-0001", "REFN ida@post.example"), old=TREE)["diff"]["changed_marks"]
        self.assertNotIn("ida", item)

    def test_replaced_note(self):
        """Q1115"""
        def notes(first: str, second: str, shared: bool = False) -> list[str]:
            form = "0 @I1@ INDI\n1 NOTE @N1@\n0 @N1@ NOTE {}" if shared else "0 @I1@ INDI\n1 NOTE {}"
            return self.body(form.format(second), old=f"0 HEAD\n1 GEDC\n2 VERS 5.5.1\n{form.format(first)}\n0 TRLR\n")["diff"]["removed_facts"]

        text = "Syn Jana, zmarł w Kutnie 1939"
        self.assertEqual(notes(text, "x"), ["@I1@: NOTE replaced by another text (baseline line 5, current line 5)"])
        self.assertEqual(notes(text, "x", True), ["@N1@: NOTE replaced by another text (baseline line 6, current line 6)"])
        for second in (text, "Syn Jana, zmarł w Kutnie w roku 1939", "Zmarł w Kutnie, syn Jana", "Jan zmarł w Kutnie", f"Added. {text}", f"x\n1 NOTE {text}", f"x\n1 OCCU smith\n2 NOTE {text}", f"x\n1 NOTE @N5@\n0 @N5@ NOTE {text}"):
            with self.subTest(second=second):
                self.assertEqual(notes(text, second), [])
        self.assertEqual(len(notes(f"{text}\n1 NOTE Kept words here", "Other story entirely\n1 NOTE Kept words here")), 1)
        self.assertEqual(notes(f"a1\n1 OCCU smith\n2 NOTE {text}", "a1\n1 OCCU smith\n2 NOTE x"), ["@I1@: OCCU NOTE replaced by another text (baseline line 7, current line 7)"])

    def test_source_details_lost(self):
        """Q1203"""
        source = ("0 @S1@ SOUR\n1 TITL Book\n1 REPO @R1@\n2 CALN 12/3\n3 MEDI book\n1 DATA\n2 EVEN BIRT, DEAT\n3 DATE FROM 1880 TO 1890\n3 PLAC Kutno\n2 AGNC Parish Kutno\n0 @R1@ REPO\n1 NAME Archive")
        old = f"0 HEAD\n1 GEDC\n2 VERS 5.5.1\n{source}\n0 TRLR\n"

        def lost(*parts: str) -> list[str]:
            text = source
            for part in parts:
                text = self.swap(part, "", text)
            return self.body(text, old=old)["diff"]["removed_facts"]

        self.assertEqual(lost("2 CALN 12/3\n3 MEDI book\n", "2 AGNC Parish Kutno\n"), ["@S1@: DATA AGNC (baseline line 13)", "@S1@: REPO CALN (baseline line 7)"])
        self.assertEqual(lost("3 MEDI book\n"), ["@S1@: REPO CALN MEDI (baseline line 8)"])
        self.assertEqual(lost("3 DATE FROM 1880 TO 1890\n"), ["@S1@: DATA EVEN DATE (baseline line 11)"])
        self.assertEqual(lost("1 REPO @R1@\n2 CALN 12/3\n3 MEDI book\n"), ["@S1@: REPO"])
        self.assertEqual(self.body(source, old=old)["diff"]["removed_facts"], [])
        self.assertEqual(self.body(source.replace("12/3", "12/4"), old=old)["diff"]["removed_facts"], [])

    # Points of the second review

    def test_death_of_a_relative(self):
        """The death of a relative keeps the person in the privacy review."""
        def living(value: str) -> int:
            return len(self.body(f"0 @I1@ INDI\n1 NAME Ewa /Mill/\n1 BIRT\n2 DATE 1988\n1 DEAT {value}\n2 DATE 2020")["possibly_living"])

        for value in ("Father passed away", "Passed away: her father", "Father, J. Mill, passed away", "umarł ojciec", "Ojciec umarł", "umarł jej ukochany ojciec", "zmarła matka", "zmarł mąż",
                      "скончался отец", "Отец скончался", "умерла её мать", "скончалась жена", "помер батько", "Чоловік помер", "Vater gestorben", "gestorben ist ihre Großmutter",
                      "Her brother was killed", "Child died", "Wife died in an accident", "Accident: father died", "Grandmother passed away"):
            with self.subTest(value=value):
                self.assertEqual(living(value), 1)
        for value in ("Passed away", "Died as a child", "als Kind gestorben", "zmarł jako dziecko", "umarł, syn Jana", "Died in Kutno, son of Jan", "Died in an accident. Father died 1950",
                      "Died at the Sisters of Mercy hospital", "Died at the Children's Hospital", "zmarł w Synagodze", "скончался в Киеве"):
            with self.subTest(value=value):
                self.assertEqual(living(value), 0)

    def test_death_of_any_other_named_person(self):
        """Q819: a word before the death word can name a relative that no list holds."""
        for text in ("Ciocia umarła", "Dziadzio zmarł", "Grandpa died", "Тётушка умерла", "Schwägerin gestorben", "Her godmother passed away"):
            with self.subTest(text=text):
                found = self.body(f"0 @I1@ INDI\n1 NAME Ewa /Mill/\n1 BIRT\n2 DATE 1988\n1 DEAT {text}\n2 DATE 2020\n")
                self.assertTrue(found["possibly_living"])
        for text in ("She died", "umarła", "Она умерла", "Sie ist gestorben", "10 May 2020 died", "Died in Kutno"):
            with self.subTest(text=text):
                found = self.body(f"0 @I1@ INDI\n1 NAME Ewa /Mill/\n1 BIRT\n2 DATE 1988\n1 DEAT {text}\n2 DATE 2020\n")
                self.assertFalse(found["possibly_living"])

    def test_surname_that_looks_like_a_privacy_word(self):
        """Q1522"""
        rest = "1 BIRT\n2 DATE 1990\n1 OCCU Teacher\n"
        self.assertEqual([], self.body(f"0 @I1@ INDI\n1 NAME Anna /Privat/\n{rest}")["hidden_records_with_details"])
        for name in ("Privat /Hart/", "/Privat/", "Living /Hart/", "Anna /Private/"):
            with self.subTest(name=name):
                self.assertEqual(1, len(self.body(f"0 @I1@ INDI\n1 NAME {name}\n{rest}")["hidden_records_with_details"]))

    def test_replaced_kit_number_stays_out(self):
        """Q1003"""
        tree = HEAD + "0 @I1@ INDI\n1 NAME Living\n1 REFN A123456\n2 TYPE GEDmatch kit\n0 TRLR\n"
        found = json.dumps(self.check(tree.replace("A123456", "A654321"), old=tree)["diff"]["changed_marks"])
        self.assertIn("REFN", found)
        self.assertNotRegex(found, "123456|654321")

    def test_register_messages_hide_private_ids(self):
        """An ID with private text gives way to the line of its row."""
        def warnings(event: str, tree: str = TREE, people: str = PEOPLE) -> str:
            found = "\n".join(self.registers(tree, people, events=event)["register_warnings"])
            self.assertNotIn("example", found + self.text)
            return found

        self.assertIn("line 2: date_sorted in event-register.csv", warnings("ewa@example.invalid,P-0001,birth,05/05/1890,Proven\n"))
        self.assertIn("line 2: event-register.csv gives the birth of P-0001", warnings("ewa@example.invalid,P-0001,birth,1890,Proven\n"))
        self.assertIn("line 2: event-register.csv gives the birth of P-0001", warnings("ewa@example.invalid,P-0001,birth,1851,Proven\n", self.swap("2 DATE 12 MAR 1851\n", "")))
        for value in ("+48 600 700 800", "ewa@example.invalid", "/Users/example/a", "https://example.org/?token=abc", "19880512123"):
            with self.subTest(value=value):
                self.assertNotIn(value, warnings(f"{value},P-0001,birth,05/05/1890,Proven\n"))
        self.assertIn("EV_12.a: date_sorted", warnings("EV_12.a,P-0001,birth,05/05/1890,Proven\n"))

    def test_replaced_marks_hide_private_values(self):
        """A passport number, a phone number and a free privacy mark stay out of the comparison."""
        for tag, value in (("REFN", "AB1234567"), ("REFN", "60070080"), ("RESN", "ask Ewa Mill")):
            with self.subTest(value=value):
                old = self.swap("1 REFN P-0001\n", "1 REFN P-0001\n1 RESN locked\n")
                item, = self.check(self.swap({"REFN": "REFN P-0001", "RESN": "RESN locked"}[tag], f"{tag} {value}", old), old=old)["diff"]["changed_marks"]
                self.assertNotIn(value, item + self.text)
                self.assertIn("is now a text", item)

    def test_signs_in_a_name(self):
        """A sign of the Cyrillic block or a multiplication sign is no letter."""
        for name in ("Jan /A\u0482/", "Jan /\u0482A/", "Jan /\u00d7Б/", "Jan /A\u0488/", "\u0482\u00d7"):
            with self.subTest(name=name):
                self.assertFalse([item for item in self.body(f"0 @I1@ INDI\n1 NAME {name}")["format_warnings"] if "mixes" in item])

    def test_open_life_in_a_title(self):
        """A title or cited page with a surname of the tree gives an open life. A journal does not."""
        def births(text: str, form: str) -> int:
            return len(self.body("0 @I1@ INDI\n1 NAME Anna /Mill/\n1 BIRT\n2 DATE 1850\n2 SOUR @S1@\n3 PAGE " + (text if form == "PAGE" else "1") + "\n0 @I2@ INDI\n1 NAME Jan /Warszawski/\n0 @S1@ SOUR\n1 TITL "
                                 + (text if form == "TITL" else "Book"))["births_in_notes"])

        for form in ("TITL", "PAGE"):
            for text in ("Ewa Mill (1988- )", "Mill, Ewa (1988- )", "Letters of Ewa Mill (1988 - living)", "Ewa Warszawska (1988-)"):
                with self.subTest(form=form, text=text):
                    self.assertEqual(births(text, form), 1)
            for text in ("Gazeta Warszawska (1988-)", "Kurier Warszawski (1988-)", "Głos Warszawski (1988-)", "Życie Warszawy (1988-)", "Nowe Książki (1988-)", "Mill (1988-)", "Mill Museum (1988-)", "Mill Street (1988-)",
                         "Ewa Mill (1988-2001)", "Ewa Mill (1888- )", "The Mill (1988-)", "Old Mill (1988-)"):
                with self.subTest(form=form, text=text):
                    self.assertEqual(births(text, form), 0)

    def test_range_of_birth_years_of_one_person(self):
        """A range of years after the name of a person is a birth. A range after the name of a register is not."""
        def births(text: str, tag: str) -> int:
            return len(self.body(f"0 @S1@ SOUR\n1 {tag} {text}")["births_in_notes"])

        for tag in ("TITL", "NOTE"):
            for text in ("Ewa Mill, born 1988-1990", "Ewa Mill born 1988/1990", "Letter of Ewa Mill, born 1988-1990", "Ewa Młyn, ur. 1988-1990", "Анна Мельник, родилась 1988-1990"):
                with self.subTest(tag=tag, text=text):
                    self.assertEqual(births(text, tag), 1)
            for text in ("Births 1930-1935", "Index of persons born 1930-1935", "Index of Persons born 1930-1935", "Kutno Parish, born 1930-1935", "Parafia Kutno, urodzeni 1930-1935", "Kutno, born 1930-1935",
                         "Метрическая Книга, родившиеся 1930-1935", "Kirchenbuch Kutno, geboren 1930-1935", "Children of Kutno born 1930-1935", "Ewa Mill, born 1850-1852"):
                with self.subTest(tag=tag, text=text):
                    self.assertEqual(births(text, tag), 0)

    def test_replaced_note_beside_another(self):
        """An unchanged note with some of the same words does not keep the text that went."""
        def lost(second: str, other: str = "Syn Jana, mieszkał w Kutnie") -> list[str]:
            form = "0 @I1@ INDI\n1 NAME Jan /Mill/\n1 NOTE {}\n1 NOTE {}"
            old = f"0 HEAD\n1 GEDC\n2 VERS 5.5.1\n{form.format('Syn Jana, zmarł w Kutnie 1939', other)}\n0 TRLR\n"
            return self.body(form.format(second, other), old=old)["diff"]["removed_facts"]

        self.assertEqual(lost("x"), ["@I1@: NOTE replaced by another text (baseline line 6, current line 6)"])
        self.assertEqual(lost("Jan zmarł w Kutnie"), [])
        self.assertEqual(lost("x", "Mieszkał w Kutnie. Syn Jana, zmarł w Kutnie 1939"), [])

    def test_many_marks_compare_in_linear_time(self):
        """4,000 marks, notes, associates and citations on one person take little time."""
        forms = {"REFN": "1 REFN P-%05d\n", "ASSO": "1 ASSO @I%d@\n2 RELA friend\n", "NOTE": "1 NOTE Word%d story%d in Kutno\n", "SOUR": "1 SOUR @S1@\n2 PAGE act %d\n", "ALIA": "1 ALIA @I%d@\n"}
        for tag, form in forms.items():
            for edit in ("add", "all"):
                with self.subTest(tag=tag, edit=edit):
                    sides = []
                    for start in (0, 5000 if edit == "all" else 0):
                        path = self.path.with_name(f"{len(sides)}.ged")
                        path.write_text(HEAD + "0 @I1@ INDI\n1 NAME Jan /Mill/\n1 BIRT\n2 DATE 1850\n" + "".join(form.replace("%d", str(i)).replace("%05d", f"{i:05d}") for i in range(start, start + 4000))
                                        + "1 OCCU smith\n" * len(sides) + "0 TRLR\n", encoding="utf-8")
                        sides.append(gedcom_check.analyze(path, 100))
                    start = time.process_time()
                    gedcom_check.diff(*sides)
                    self.assertLess(time.process_time() - start, 1.5)  # Work in the square of 4,000 marks takes far longer.

    # Speed

    def test_new_patterns_stay_fast(self):
        """Each pattern of this round reads long repeated text in linear time."""
        for unit in ("a", "A", "(", "(1988", "Ewa (1988- ", "1 8 ", "5 MAY ", "born ", "Аa", "18 80 ", "12 May 1988 ", "father died ", "grand", "Ewa Mill born 1988-1990 "):
            text = unit * 30000
            start = time.process_time()
            node = gedcom_check.Node(1, None, "NOTE", text, 5)
            gedcom_check._recent_birth_lines(node, gedcom_check.Node(0, "@I1@", "INDI", "", 4), 1926, 2026)
            gedcom_check._recent_birth_lines(node, gedcom_check.Node(0, "@S1@", "SOUR", "", 4), 1926, 2026, {"mill"})
            gedcom_check._names_death(gedcom_check.Node(1, None, "DEAT", text, 5))
            gedcom_check._unread_date(text[:30000], False)
            gedcom_check.MIXED_WORD_RE.search(text)
            gedcom_check.DEATH_TEXT_RE.search(text)
            gedcom_check.FOREIGN_QUALIFIER_RE.match(text)
            self.assertLess(time.process_time() - start, 5, unit)


if __name__ == "__main__":
    unittest.main()
