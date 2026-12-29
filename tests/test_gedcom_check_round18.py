"""Fictional GEDCOM trees for the eighteenth review of gedcom_check."""
from __future__ import annotations

import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import family_tree, gedcom_check


def head(char: str = "UTF-8", version: str = "5.5.1") -> str:
    return f"0 HEAD\n1 GEDC\n2 VERS {version}\n" + (f"1 CHAR {char}\n" if version.startswith("5") and char else "")


def born(value: str) -> str:
    return f"1 BIRT\n2 DATE {value}\n"


def died(value: str) -> str:
    return f"1 DEAT\n2 DATE {value}\n"


class TestGedcomCheckRound18(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = self.folder / "tree.ged"

    def run_check(self, text: str, *args: str, codec: str = "utf-8", header: str | None = None) -> int:
        self.path.write_bytes(((head() if header is None else header) + text + "0 TRLR\n").encode(codec))
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = gedcom_check.main([str(self.path), *args])
        self.out, self.err = out.getvalue(), err.getvalue()
        return code

    def report(self, text: str, *args: str, **kwargs) -> dict:
        self.run_check(text, "--json", *args, **kwargs)
        return json.loads(self.out)

    # Character sets

    def names(self, char: str, name: str, codec: str) -> tuple[list[str], list[str]]:
        """Return the names and the character set warnings, and compare the names of the picture tools."""
        report = self.report(f"0 @I1@ INDI\n1 NAME {name}\n", codec=codec, header=head(char))
        note = io.StringIO()
        with redirect_stderr(note):
            people, _ = family_tree.read_records(self.path)
        self.picture_note = note.getvalue()
        self.picture_name = people["@I1@"].first("NAME").value
        return report["unlinked_individuals"], [w for w in report["format_warnings"] if "CHAR" in w or "character set" in w]

    def test_a_declared_code_page_gives_the_right_letters(self):
        """Q1702"""
        for char, name, codec, page in (
                ("WINDOWS-1257", "Žemaitė /Šimkutė/", "cp1257", "cp1257"), ("WINDOWS-1254", "Ayşe /Yıldız/", "cp1254", "cp1254"),
                ("CP1253", "Μαρία /Παππά/", "cp1253", "cp1253"), ("windows-1255", "שרה /לוי/", "cp1255", "cp1255"),
                ("ISO-8859-13", "Žemaitė /Šimkutė/", "iso8859-13", "iso8859-13"), ("ISO 8859-9", "Ayşe /Yıldız/", "iso8859-9", "iso8859-9"),
                ("ISO-8859-7", "Μαρία /Παππά/", "iso8859-7", "iso8859-7"),
                ("WINDOWS-1250", "Łucja /Żółw/", "cp1250", "cp1250"), ("WINDOWS-1251", "Иван /Петров/", "cp1251", "cp1251")):
            with self.subTest(char=char):
                names, warnings = self.names(char, name, codec)
                self.assertEqual(names, ["@I1@ " + name.replace("/", "")])
                self.assertEqual(self.picture_name, name)
                self.assertEqual(len(warnings), 1)
                self.assertIn(f"line 4: CHAR says {char.upper()}, so this check read the bytes as {page}.", warnings[0])

    def test_western_files_stay_quiet_and_keep_their_letters(self):
        """Q1702 and Q1703, the neighbours"""
        for char, name, codec in (("ANSI", "Jürgen /Müller/", "cp1252"), ("WINDOWS-1252", "Zoë /Ærø/", "cp1252"), ("WINDOWS-1252", "Šárka /O’Brien/", "cp1252"),
                                  ("IBM WINDOWS", "Jürgen /Müller/", "cp1252"), ("LATIN1", "Jürgen /Müller/", "latin-1"), ("ISO-8859-1", "Jürgen /Müller/", "latin-1"),
                                  ("ISO-8859-15", "Žofie /Müller/", "iso8859-15"), ("UTF-8", "Žemaitė /Šimkutė/", "utf-8")):
            with self.subTest(char=char, name=name):
                names, warnings = self.names(char, name, codec)
                self.assertEqual((names, warnings), (["@I1@ " + name.replace("/", "")], []))
                self.assertEqual(self.picture_name, name)

    def test_a_byte_outside_the_declared_page(self):
        """Q1702"""
        _, warnings = self.names("WINDOWS-1257", "Jan \xa1 /Mill/", "latin-1")
        self.assertIn("line 6 holds a byte that is not in that code page", warnings[0])
        self.assertIn("wrong letters", self.picture_note)

    def test_an_unknown_character_set_gives_a_warning(self):
        """Q1703"""
        for char, codec in (("MACROMAN", "mac-roman"), ("CP850", "cp850"), ("CP437", "cp437"), ("OEM", "cp437"), ("IBM DOS", "cp850"), ("IBMPC", "cp437"),
                            ("LATIN5", "iso8859-9"), ("SOMETHING", "cp1252")):
            with self.subTest(char=char):
                _, warnings = self.names(char, "Jürgen /Müller/", codec)
                self.assertEqual(warnings, [f"line 4: CHAR says {char}, which this check cannot decode. Names can show wrong letters. Export the file again as UTF-8."])
                self.assertIn("wrong letters", self.picture_note)
                self.assertEqual(self.names(char, "Jurgen /Muller/", codec)[1], [])
        for char in ("ASCII", "UNICODE"):
            with self.subTest(char=char):
                self.assertIn("but the bytes are not in that set", self.names(char, "Jürgen /Müller/", "cp1252")[1][0])
        # Signs from 0x80 to 0x9F are no Western letters in ISO-8859-1, and ANSI does not say which page holds them.
        for char in ("LATIN1", "ISO-8859-1", "IBM WINDOWS", "ANSI"):
            with self.subTest(char=char):
                self.assertEqual(len(self.names(char, "Šimon /Mill/", "cp1252")[1]), 1)
        self.assertIn("read as UTF-8", self.names("WINDOWS-1257", "Žemaitė /Šimkutė/", "utf-8")[1][0])

    # Citations and dates

    def test_a_record_number_or_link_names_the_entry(self):
        """Q1708"""
        def listed(lines: str) -> int:
            return len(self.report(f"0 @I1@ INDI\n1 NAME Jan /Mill/\n{born('1850')}2 SOUR @S1@\n{lines}0 @S1@ SOUR\n1 TITL Census of Milltown\n")["citations_without_page"])
        for lines in ("3 _APID 1,7602::12345\n", "3 DATA\n4 WWW https://records.example/entry/77\n", "3 WWW www.records.example/entry/77\n",
                      "3 _LINK https://records.example/?id=77\n", "3 PAGE f. 3\n"):
            with self.subTest(lines=lines):
                self.assertEqual(listed(lines), 0)
        for lines in ("", "3 _APID 1,7602::0\n", "3 _APID\n", "3 WWW\n", "3 DATA\n4 WWW https://records.example/\n", "3 WWW https://records.example\n", "3 DATA\n4 DATE 1850\n",
                      "3 NOTE seen in 1990\n"):
            with self.subTest(lines=lines):
                self.assertEqual(listed(lines), 1)

    def test_a_query_must_name_an_entry(self):
        """Q1708, review: language, tracking and session keys name no record."""
        def named(link: str) -> bool:
            text = f"0 @I1@ INDI\n1 NAME Jan /Mill/\n{born('1850')}2 SOUR @S1@\n3 DATA\n4 WWW {link}\n0 @S1@ SOUR\n1 TITL Census of Milltown\n"
            return not self.report(text)["citations_without_page"]
        site = "https://archive.example"
        for end in ("/?lang=en", "?lang=en", "/?HL=pl&utm_source=mail&utm_medium=x", "/?locale=de;sid=8f3a", "/?PHPSESSID=77", "/?fbclid=1&gclid=2", "/?id=", "/?", "/#top", "/?lang=en#top", "/index.php", "/index.html", "/index.php?lang=en",
                    "/en/", "/en/index.php", "/pt-BR/home", "/home/", "/Default.aspx", "/search", "/#/", "/#/home", "/#lang=en"):
            with self.subTest(end=end):
                self.assertFalse(named(site + end))
        for end in ("/?id=77", "?image=12", "/?lang=en&id=77", "/?sid=8f3a&page=4", "/?ark=61903/1:1:X", "/?77", "/entry/77", "/entry/77?lang=en", "/en/entry", "/?lang=en#/entry/77", "/#entry=77",
                    "/index.php?id=77", "/index.php/entry/77", "/index-1850.html", "/search?id=77", "/#/entry", "/ark:/61903/1:1:X"):
            with self.subTest(end=end):
                self.assertTrue(named(site + end))

    def date_warnings(self, value: str, version: str = "5.5.1") -> list[str]:
        return self.report(f"0 @I1@ INDI\n1 NAME Jan /Mill/\n{born(value)}{died('1900')}", header=head(version=version))["format_warnings"]

    def test_a_qualifier_without_a_date(self):
        """Q1712"""
        for value in ("BEF", "ABT", "aft", "BET", "BET AND", "FROM", "INT", "About", "@#DJULIAN@ BEF"):
            for version in ("5.5.1", "7.0"):
                with self.subTest(value=value, version=version):
                    found = [w for w in self.date_warnings(value, version) if "no date after" in w]
                    self.assertEqual(len(found), 1)
                    self.assertRegex(found[0], rf"^line {8 if version == '5.5.1' else 7}: no date after {value.upper().split()[0] if '@' not in value else 'BEF'} in DATE")
        for value in ("BEF 1850", "ABT MAR 1850", "", "BET 1850 AND 1860", "FROM 1850", "(before the war)", "(BEF)"):
            with self.subTest(value=value):
                self.assertEqual(self.date_warnings(value), [])

    def test_the_form_of_quarters_and_year_ranges(self):
        """Q1314"""
        quarter = "BET JAN 1880 AND MAR 1880"
        for value, form in (("JAN-MAR 1880", quarter), ("Mar Q 1880", quarter), ("Q1 1880", quarter), ("1880 Q1", quarter), ("Jan/Feb/Mar 1880", quarter),
                            ("Jan, Feb, Mar 1880", quarter), ("March Qtr 1880", quarter), ("1st Quarter 1880", quarter), ("Jan – Mar 1880", quarter),
                            ("Sept Q 1880", "BET JUL 1880 AND SEP 1880"), ("Dec Q 1880", "BET OCT 1880 AND DEC 1880"), ("Q4 1880", "BET OCT 1880 AND DEC 1880"),
                            ("Mar-Apr 1881", "BET MAR 1881 AND APR 1881"), ("1880-1890", "BET 1880 AND 1890"), ("1880 – 1890", "BET 1880 AND 1890")):
            with self.subTest(value=value):
                found = self.date_warnings(value)
                self.assertEqual(len(found), 1)
                self.assertIn(f"write {form}.", found[0])
                self.assertRegex(form, gedcom_check.GEDCOM_DATE_RE)
        for value in ("Dec-Jan 1880", "1890-1880", "Feb Q 1880", "Q5 1880", "Jan/Mar/Apr 1880", "1880-1880", "około 1880-1890", "весна 1880"):
            with self.subTest(value=value):
                self.assertNotIn("BET JAN", " ".join(self.date_warnings(value)))
                self.assertNotIn("BET 1880 AND 1890", " ".join(self.date_warnings(value)))
        for value in ("BET JAN 1880 AND MAR 1880", "MAR 1880", "BET 1880 AND 1890", "FROM 1880 TO 1890", "(1880-1890)"):
            with self.subTest(value=value):
                self.assertEqual(self.date_warnings(value), [])

    # IDs and names on the command line

    people = ("0 @I1@ INDI\n1 NAME Jan /Mill/\n1 SEX M\n1 REFN P-0001\n1 FAMS @F1@\n0 @I2@ INDI\n1 NAME A. /Roe/\n1 SEX F\n1 REFN P-0002\n1 FAMS @F1@\n"
              "0 @I3@ INDI\n1 NAME Ewa /Mill/\n1 SEX F\n1 REFN P-0003\n1 FAMC @F1@\n0 @I4@ INDI\n1 NAME Łucja /Żółw/\n1 REFN P-0009\n0 @I5@ INDI\n1 NAME Joanna /Mill/\n1 REFN P-0009\n"
              "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n1 CHIL @I3@\n")

    def test_a_register_id_names_a_person(self):
        """Q1705"""
        for option, ids, register_ids in (("--kinship", ["@I3@", "@I1@"], ["P-0003", "P-0001"]), ("--kinship", ["I3", "I1"], ["p-0003", "@I1@"]),
                                          ("--list-gaps", ["@I3@"], ["P-0003"])):
            with self.subTest(ids=register_ids):
                self.assertEqual(self.run_check(self.people, option, *ids), 0)
                expected = self.out
                self.assertEqual(self.run_check(self.people, option, *register_ids), 0)
                self.assertEqual(self.out, expected)
        for option, ids in (("--kinship", ["P-0099", "I1"]), ("--list-gaps", ["P-0099"])):
            with self.subTest(option=option):
                self.assertEqual(self.run_check(self.people, option, *ids), 2)
                self.assertIn("no person with ID @P-0099@", self.err)
        for option, ids in (("--kinship", ["P-0009", "I1"]), ("--list-gaps", ["P-0009"]), ("--list-sources", ["P-0009"])):
            with self.subTest(option=option):
                self.assertEqual(self.run_check(self.people, option, *ids), 2)
                self.assertRegex(self.err, r"REFN P-0009 stands on @I4@ \(line 20\) and @I5@ \(line 23\)")
        self.assertEqual(self.run_check(self.people, "--kinship", "P-0001", "I1"), 2)
        self.assertIn("two different people", self.err)
        # A family is no person.
        self.assertEqual(self.run_check(self.people, "--list-gaps", "F1"), 2)
        self.assertEqual(self.run_check(self.people, "--list-sources", "F1"), 0)

    def test_a_name_lists_the_ids(self):
        """Q833"""
        for name, ids in (("A Roe", ["@I2@"]), ("roe", ["@I2@"]), ("Mill", ["@I1@", "@I3@", "@I5@"]), ("Mill Jan", ["@I1@"]), ("lucja zolw", ["@I4@"])):
            with self.subTest(name=name):
                self.assertEqual(self.run_check(self.people, "--list-sources", name), 2)
                self.assertEqual([x for x in ("@I1@", "@I2@", "@I3@", "@I4@", "@I5@") if x in self.err], ids)
        for name in ("Ann", "Jan Roe", "???"):
            with self.subTest(name=name):
                self.assertEqual(self.run_check(self.people, "--list-sources", name), 2)
                self.assertNotIn("fits", self.err)

    # Order and age

    def person(self, body: str) -> dict:
        return self.report(f"0 @I1@ INDI\n1 NAME Jan /Mill/\n{body}")

    def test_warnings_show_the_dates(self):
        """Q1116"""
        text = f"0 @I1@ INDI\n1 NAME Jan /Mill/\n{born('4 MAY 1860')}{died('1840')}"
        report = self.report(text)
        self.assertEqual(report["chronology_warnings"], ["@I1@: death before birth (DEAT line 10, BIRT line 8)"])
        self.assertEqual(report["dates_in_warnings"], {"8": "4 MAY 1860", "10": "1840"})
        self.run_check(text)
        self.assertIn("death before birth (DEAT line 10, BIRT line 8). Dates: line 10: 1840; line 8: 4 MAY 1860.", self.out)
        self.run_check(f"0 @I1@ INDI\n1 NAME Jan /Mill/\n{born('1850')}{born('1861')}{died('1900')}")
        self.assertRegex(self.out, r"two birth dates disagree \(BIRT line 8 and 10\).*Dates: line 8: 1850; line 10: 1861\.")
        # A date without a fault has no place in the list.
        self.assertEqual(self.person(born("1850") + died("1900"))["dates_in_warnings"], {})
        with self.subTest("free text"):
            lines = ["0 HEAD", "0 @I1@ INDI", "1 BIRT", "2 DATE call Jan 555 123 456"]
            roots = gedcom_check.parse("\n".join(lines))[0]
            self.assertEqual(gedcom_check._dates_in_warnings(["@I1@: issue (BIRT line 4)"], roots, lines, {}, 100), {"4": "hidden for privacy"})
            lines += ["1 DEAT", "2 DATE 1900"]
            roots = gedcom_check.parse("\n".join(lines))[0]
            self.assertEqual(gedcom_check._dates_in_warnings(["@I1@: issue (BIRT line 4, DEAT line 6)"], roots, lines, {}, 100), {"4": "a text", "6": "1900"})
        with self.subTest("private record"):
            self.run_check(text.replace("1 BIRT", "1 RESN confidential\n1 BIRT"))
            self.assertIn("Dates: line 11: hidden for privacy; line 9: hidden for privacy.", self.out)

    def test_the_age_at_a_marriage(self):
        """Q1226"""
        def ages(age: str, wedding: str = "1845", birth: str = "1820", role: str = "HUSB") -> list[str]:
            return self.report(f"0 @I1@ INDI\n1 NAME Jan /Mill/\n{born(birth)}{died('1900')}1 FAMS @F1@\n"
                               f"0 @F1@ FAM\n1 {role} @I1@\n1 MARR\n2 DATE {wedding}\n2 {role}\n3 AGE {age}\n")["age_review"]
        for role in ("HUSB", "WIFE"):
            found = ages("40y", role=role)
            self.assertEqual(len(found), 1)
            self.assertIn("means a birth in 1804 to 1805", found[0])
            self.assertIn("(AGE line 17, MARR line 15, @I1@ BIRT line 8)", found[0])
        for age, wedding, birth in (("23y", "1845", "1820"), ("30y", "1845", "1820"), ("19y", "1845", "1820"), (">21y", "1845", "1820"), ("40", "1845", "1820"), ("40y", "ABT 1845", "1820"),
                                    ("40y", "1845", "ABT 1820"), ("unknown", "1845", "1820"), ("ok. 40", "1845", "1820")):
            with self.subTest(age=age, wedding=wedding, birth=birth):
                self.assertEqual(ages(age, wedding, birth), [])

    def test_a_denied_event_has_no_age(self):
        """Q1226, review: MARR N and CENS N deny the event."""
        for mark, count in (("", 1), (" Y", 1), (" N", 0), (" n", 0)):
            with self.subTest(mark=mark):
                family = self.report(f"0 @I1@ INDI\n1 NAME Jan /Mill/\n{born('1820')}{died('1900')}1 FAMS @F1@\n"
                                     f"0 @F1@ FAM\n1 HUSB @I1@\n1 MARR{mark}\n2 DATE 1845\n2 HUSB\n3 AGE 40y\n")
                self.assertEqual(len(family["age_review"]), count)
                self.assertEqual(len(self.person(f"{born('1820')}1 CENS{mark}\n2 DATE 1851\n2 AGE 50y\n{died('1900')}")["age_review"]), count)

    def test_the_age_in_a_census(self):
        """Q1226"""
        found = self.person(born("1820") + "1 CENS\n2 DATE 1851\n2 AGE 50y\n1 CENS\n2 DATE 1861\n2 AGE 41y\n1 RESI\n2 DATE 1871\n2 AGE 70y\n" + died("1880"))["age_review"]
        self.assertEqual(len(found), 1)
        self.assertIn("the census AGE line 11 means a birth in 1800 to 1801; the residence AGE line 17 means a birth in 1800 to 1801.", found[0])
        self.assertEqual(self.person(born("1820") + "1 CENS\n2 DATE 1851\n2 AGE 35y\n1 IMMI\n2 DATE 1840\n2 AGE 20y 3m\n" + died("1880"))["age_review"], [])
        hidden = self.person("1 RESN confidential\n" + born("1820") + "1 CENS\n2 DATE 1851\n2 AGE 50y\n" + died("1880"))["age_review"]
        self.assertEqual(len(hidden), 1)
        self.assertNotIn("1800", hidden[0])

    def test_a_stated_age_gives_no_private_birth_year(self):
        """Q1226, review: a mark on the person, the event or the birth, and a person who may be living, hide the years."""
        census = "1 CENS\n2 DATE 2000\n2 AGE 40y\n"
        for name, body in (("living", born("1980") + census), ("living, private event", born("1980") + census + "2 RESN privacy\n"),
                           ("private event", born("1820") + "1 CENS\n2 DATE 1851\n2 AGE 50y\n2 RESN privacy\n" + died("1880")),
                           ("private birth", born("1820") + "2 RESN confidential\n1 CENS\n2 DATE 1851\n2 AGE 50y\n" + died("1880"))):
            with self.subTest(name=name):
                found = self.person(body)["age_review"]
                self.assertEqual(len(found), 1)
                self.assertIn("the census AGE line", found[0])
                self.assertNotIn("means a birth", found[0])

        def wedding(birth: str, year: str, mark: str = "", end: str = died("1900")) -> str:
            found = self.report(f"0 @I1@ INDI\n1 NAME Jan /Mill/\n{birth}{end}1 FAMS @F1@\n0 @F1@ FAM\n1 HUSB @I1@\n1 MARR\n2 DATE {year}\n{mark}2 HUSB\n3 AGE 40y\n")["age_review"]
            self.assertEqual(len(found), 1)
            return found[0]
        self.assertIn("means a birth", wedding(born("1820"), "1845"))
        for name, text in (("living", wedding(born("1980"), "2005", end="")), ("private marriage", wedding(born("1820"), "1845", "2 RESN privacy\n")),
                           ("private birth", wedding(born("1820") + "2 RESN privacy\n", "1845"))):
            with self.subTest(name=name):
                self.assertNotIn("means a birth", text)
                self.assertIn("is over 5 years off", text)

    def test_the_age_at_death_gives_no_private_birth_year(self):
        """Q1226, review: the warning stays and the years go."""
        old, dead = born("1820"), died("1880") + "2 AGE 30y\n"
        self.assertIn("(AGE line 11 means a birth in 1849 to 1850, BIRT line 8)", self.person(old + dead)["chronology_warnings"][0])
        for name, body in (("person", "1 RESN confidential\n" + old + dead), ("birth", old + "2 RESN privacy\n" + dead), ("death", old + dead + "2 RESN privacy\n"),
                           ("burial", old + "1 BURI\n2 DATE 1880\n2 AGE 30y\n2 RESN privacy\n"),
                           ("second birth", old + born("1821") + "2 RESN privacy\n" + dead), ("living", born("1950") + "1 DEAT N\n" + "1 DEAT Y\n2 DATE 2010\n2 AGE 30y\n")):
            with self.subTest(name=name):
                found = [w for w in self.person(body)["chronology_warnings"] if "stated age at death" in w]
                self.assertEqual(len(found), 1)
                self.assertRegex(found[0], r"\(AGE line \d+, BIRT line \d+\)")
                self.assertNotIn("means a birth", found[0])

    def test_a_gap_gives_no_private_birth_date(self):
        """Q1116, review: the date of one person and a gap give the date of the other person."""
        def couple(mark: str) -> str:
            found = self.report(f"0 @I1@ INDI\n1 SEX M\n{born('1800')}{died('1870')}1 FAMS @F1@\n0 @I2@ INDI\n1 SEX F\n{born('1847')}{mark}{died('1900')}1 FAMS @F1@\n"
                                "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n")
            found = [w for key in ("parent_age_review", "age_review") for w in found[key] if "the couple" in w]
            self.assertEqual(len(found), 1)
            return found[0]
        self.assertIn("were born 47 years apart", couple(""))
        for mark in ("2 RESN privacy\n", "1 RESN confidential\n"):
            self.assertIn("were born 40 or more years apart", couple(mark))

        def siblings(mark: str) -> str:
            found = self.report(f"0 @I1@ INDI\n1 SEX F\n{born('1820')}{died('1900')}1 FAMS @F1@\n0 @I2@ INDI\n{born('1 JAN 1850')}{died('1900')}1 FAMC @F1@\n"
                                f"0 @I3@ INDI\n{born('11 APR 1850')}{mark}{died('1900')}1 FAMC @F1@\n0 @F1@ FAM\n1 WIFE @I1@\n1 CHIL @I2@\n1 CHIL @I3@\n")["chronology_warnings"]
            self.assertEqual(len(found), 1)
            return found[0]
        self.assertIn("born 100 days apart", siblings(""))
        for mark in ("2 RESN privacy\n", "1 RESN confidential\n"):
            self.assertIn("born under seven months apart", siblings(mark))

    def test_many_events_take_little_time(self):
        """Q1116, review: the dates in the warnings need time in step with the number of events."""
        for name, body in (("events", born("1900") + died("1980") + "1 CENS\n2 DATE 1800\n" * 12000),
                           ("dates in one event", born("1900") + died("1980") + "1 CENS\n" + "2 DATE 1800\n" * 12000),
                           ("marriages", born("1820") + died("1900") + "1 FAMS @F1@\n0 @F1@ FAM\n1 HUSB @I1@\n" + "1 MARR\n2 DATE 1845\n2 HUSB\n3 AGE 40y\n" * 12000)):
            with self.subTest(name=name):
                started = time.process_time()
                self.person(body)
                self.assertLess(time.process_time() - started, 8)

    def test_order_with_several_birth_dates(self):
        """Q832"""
        found = self.person(born("1850") + born("1840") + died("1830"))
        self.assertEqual(found["chronology_warnings"], ["@I1@: death before birth (DEAT line 12, BIRT line 10)"])
        self.assertEqual(len(found["conflicting_dates"]), 1)
        self.assertEqual(self.person(born("1850") + born("1840") + "1 CENS\n2 DATE 1831\n" + died("1900"))["chronology_warnings"],
                         ["@I1@: census before birth (CENS line 12, BIRT line 10)"])
        for births in (("1850", "1820"), ("1850", "ABT 1840"), ("1850", "(unknown)"), ("1850", "1840-1845")):
            with self.subTest(births=births):
                self.assertEqual(self.person("".join(map(born, births)) + died("1830"))["chronology_warnings"], [])

        # Review: a second birth without a date can lie before the death.
        self.assertEqual(self.person(born("1850") + "1 BIRT\n2 SOUR Another birth record\n" + died("1830"))["chronology_warnings"], [])

        def family(parent: str, child: str) -> list[str]:
            return self.report(f"0 @I1@ INDI\n1 NAME Jan /Mill/\n1 SEX M\n{parent}{died('1900')}1 FAMS @F1@\n0 @I2@ INDI\n1 NAME Ewa /Mill/\n{child}{died('1900')}1 FAMC @F1@\n"
                               "0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n")["chronology_warnings"]
        self.assertEqual(len(family(born("1850") + born("1852"), born("1840"))), 1)
        self.assertEqual(len(family(born("1850"), born("1840") + born("1841"))), 1)
        self.assertEqual(family(born("1850") + born("1815"), born("1840")), [])
        self.assertEqual(family(born("1850"), born("1840") + born("1880")), [])

    # Registers

    def test_a_note_marks_a_step_tie(self):
        """Q917"""
        (self.folder / "person-register.csv").write_text("person_id,living_status\nP-1,deceased\nP-2,deceased\nP-3,deceased\n", encoding="utf-8")

        def warnings(note: str, row: str) -> list[str]:
            (self.folder / "relationship-register.csv").write_text(
                f"relationship_id,person_a_id,relationship_type,person_b_id,status\nR-8,P-1,spouse-of,P-3,Proven\n{row}", encoding="utf-8")
            text = (f"0 @I1@ INDI\n1 REFN P-1\n1 FAMS @F1@\n0 @I2@ INDI\n1 REFN P-2\n1 FAMC @F1@\n{note}0 @I3@ INDI\n1 REFN P-3\n1 FAMS @F1@\n"
                    "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I3@\n1 CHIL @I2@\n0 @N1@ NOTE Stepchild of the wife\n")
            return [w for w in self.report(text, "--case-dir", str(self.folder))["register_warnings"] if "Mark the kind" in w]
        step = "R-1,P-3,step-parent-of,P-2,Proven\nR-2,P-1,parent-of,P-2,Proven\n"
        for note in ("2 NOTE Stepchild of the wife\n", "2 NOTE @N1@\n", "2 NOTE Step\n3 CONC child of the wife\n"):
            with self.subTest(note=note):
                self.assertEqual(warnings(note, step), [])
        for note in ("", "2 NOTE Copied from the register\n", "2 NOTE Stepchild of the husband\n", "2 NOTE not a stepchild of the wife\n", "2 NOTE Stiefkind\n", "2 NOTE Stepchild\n"):
            with self.subTest(note=note):
                self.assertEqual(len(warnings(note, step)), 1)
        both = "R-1,P-3,step-parent-of,P-2,Proven\nR-2,P-1,step-parent-of,P-2,Proven\n"
        self.assertEqual(len(warnings("2 NOTE Stepchild of the wife\n", both)), 1)
        # Review: a link that says birth contradicts the register, whatever a note says.
        for mark in ("2 PEDI birth\n", "2 PEDI BIRTH\n", "2 _MREL Natural\n"):
            with self.subTest(mark=mark):
                self.assertEqual(len(warnings(mark + "2 NOTE Stepchild of the wife\n", step)), 1)
        self.assertEqual(warnings("2 _FREL Natural\n2 NOTE Stepchild of the wife\n", step), [])

    def test_a_note_marks_only_the_parent_that_it_names(self):
        """Q917, second review"""
        (self.folder / "person-register.csv").write_text("person_id,living_status\nP-1,deceased\nP-2,deceased\nP-3,deceased\n", encoding="utf-8")
        (self.folder / "relationship-register.csv").write_text(
            "relationship_id,person_a_id,relationship_type,person_b_id,status,biological_legal_household\n"
            "R-1,P-1,parent-of,P-3,Proven,legal\nR-2,P-2,parent-of,P-3,Proven,legal\nR-3,P-1,spouse-of,P-2,Proven,\n", encoding="utf-8")
        both, husband, wife, nobody = ["R-1", "R-2"], ["R-2"], ["R-1"], []
        # The second value names the rows that still need a mark in the tree.
        for note, rows in (("Stepchild of wife; biological child of husband.", wife), ("Biological child of the husband and stepchild of the wife", wife),
                           ("Stepchild of the wife and biological child of the husband", wife), ("Child of the husband, adopted by the wife", wife),
                           ("Stepchild of the wife from the husband's first marriage", wife), ("Stepchild of the wife while the biological child of the husband", both),
                           ("Adopted by the husband after he married the mother", husband), ("Adopted by the husband.", husband), ("The wife is the stepmother", wife),
                           ("Adopted by the husband and the wife", nobody), ("Adopted by husband and wife", nobody), ("Adopted by the wife; adopted by the husband", nobody),
                           ("Not the biological child of the husband", husband), ("Adopted", both), ("Adopted in Milltown", both), ("not adopted by the wife", both),
                           ("The wife is the mother", both)):
            with self.subTest(note=note):
                text = (f"0 @I1@ INDI\n1 REFN P-1\n1 FAMS @F1@\n0 @I2@ INDI\n1 REFN P-2\n1 FAMS @F1@\n0 @I3@ INDI\n1 REFN P-3\n1 FAMC @F1@\n2 NOTE {note}\n"
                        "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n1 CHIL @I3@\n")
                found = [w for w in self.report(text, "--case-dir", str(self.folder))["register_warnings"] if "Mark the kind" in w]
                self.assertEqual([row for row in ("R-1", "R-2") if any(row in w for w in found)], rows)

    def test_a_birth_mark_conflicts_with_a_legal_row(self):
        """Q917, review"""
        (self.folder / "person-register.csv").write_text("person_id,living_status\nP-1,deceased\nP-2,deceased\n", encoding="utf-8")
        (self.folder / "relationship-register.csv").write_text(
            "relationship_id,person_a_id,relationship_type,person_b_id,status,biological_legal_household\nR-1,P-1,parent-of,P-2,Proven,legal\n", encoding="utf-8")
        for lines, count in (("2 PEDI birth\n2 NOTE Adopted by the father.\n", 1), ("2 NOTE Adopted by the father.\n", 0), ("2 PEDI birth\n", 1), ("", 1)):
            with self.subTest(lines=lines):
                text = f"0 @I1@ INDI\n1 REFN P-1\n1 FAMS @F1@\n0 @I2@ INDI\n1 REFN P-2\n1 FAMC @F1@\n{lines}0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n"
                found = self.report(text, "--case-dir", str(self.folder))["register_warnings"]
                self.assertEqual(len([w for w in found if "Mark the kind" in w]), count)

    def test_long_text_takes_little_time(self):
        """Q917, Q1314, Q1708 and Q1712: no pattern goes back over a long line."""
        started = time.process_time()
        for value in ("JAN" * 30000, "JAN-" * 30000 + "1880", "1880-" * 30000, "BET " * 30000, "Q1 " * 30000 + "1880", " " * 100000 + "1880-1890x", "BEF" + " " * 100000):
            gedcom_check._unread_date(value, False)
        for text in ("adopted by the husband " * 5000, "and " * 25000, "adopted and " * 9000 + "wife", "not adopted " * 9000 + "wife", "husband " * 13000 + "adopted", "a, " * 30000):
            gedcom_check._other_parents(text)
        for link in ("https://archive.example" + "/en" * 30000, "https://archive.example/" + "a" * 100000, "https://archive.example/#" + "/index" * 20000, "a:" * 50000):
            gedcom_check._is_entry_link(link)
        self.assertLess(time.process_time() - started, 5)


if __name__ == "__main__":
    unittest.main()
