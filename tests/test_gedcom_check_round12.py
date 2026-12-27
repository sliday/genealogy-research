"""Fictional GEDCOM trees for the twelfth review of gedcom_check."""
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
        return cls(2026, 12, 27)


class TestGedcomCheckRound12(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tree.ged"
        self.baseline = self.path.with_name("old.ged")
        clock = patch.object(gedcom_check, "date", Clock)
        clock.start()
        self.addCleanup(clock.stop)

    def run_main(self, *args: str, code: int = 0) -> dict:
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gedcom_check.main([str(self.path), *args, "--json"]), code, out.getvalue())
        with redirect_stdout(io.StringIO()) as text:
            self.assertEqual(gedcom_check.main([str(self.path), *args]), code)
        self.text = text.getvalue()
        return json.loads(out.getvalue())

    def review(self, body: str, old: str | None = None, version: str = "5.5.1", args: tuple[str, ...] = (), code: int = 0) -> dict:
        """The first line of body is line 4 of the file."""
        tree = "0 HEAD\n1 GEDC\n2 VERS " + version + "\n{}\n0 TRLR\n"
        self.path.write_bytes(tree.format(body).encode("utf-8"))
        if old is None:
            return self.run_main(*args, code=code)
        self.baseline.write_bytes(tree.format(old).encode("utf-8"))
        return self.run_main("--baseline", str(self.baseline), *args, code=code)

    def section(self, title: str) -> str:
        return self.text.split(f"\n{title}")[1].split("\n\n")[0]

    def last(self) -> str:
        return self.text.rstrip("\n").splitlines()[-1]

    # Privacy

    def test_the_last_line_names_the_open_privacy_counts(self):
        """Q1111"""
        living = "\n".join(f"0 @I{n}@ INDI\n1 BIRT\n2 DATE 1960" for n in range(93))
        self.review(living + "\n0 @U@ INDI\n1 NAME U /Roe/\n1 PHON 1\n1 EMAIL a@@example.org")
        self.assertTrue(self.last().startswith("Result: 0 errors, 0 warnings. Exit code 0: No errors."), self.last())
        self.assertTrue(self.last().endswith("Before you share: 93 people who may be living, 1 not assessed, 2 contact lines."), self.last())
        self.review("0 @I1@ INDI\n1 BIRT\n2 DATE 1960")
        self.assertTrue(self.last().endswith("Before you share: 1 person who may be living, 0 not assessed, 0 contact lines."), self.last())
        self.review("0 @S@ SUBM\n1 PHON 1")
        self.assertTrue(self.last().endswith("0 people who may be living, 0 not assessed, 1 contact line."), self.last())
        self.review("0 @I1@ INDI\n1 BIRT\n2 DATE 1960\n1 NOTE @X@", code=1)
        self.assertIn("Exit code 1", self.last())
        self.assertIn("1 person who may be living", self.last())
        self.review("0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n1 DEAT\n2 DATE 1900")
        self.assertEqual(self.last(), "Result: 0 errors, 0 warnings. Exit code 0: No errors. Review the warnings and the lists above.")

    def test_births_without_an_end_stay_under_review(self):
        """Q1103"""
        def living(value: str) -> list[str]:
            return self.review(f"0 @I1@ INDI\n1 NAME Ada /Roe/\n1 BIRT\n2 DATE {value}", args=("--privacy-years", "110"))["possibly_living"]

        for value in ("AFT 1910", "after 1910", "AFT. 1910", "Aft 1910", "po 1910", "nach 1910", "после 1910", "після 1910", "après 1910", "1910+", "1910 +",
                      ">1910", "> 1910", "(after 1910)", "not before 1910", "nie wcześniej niż 1910", "1910 or later", "1910 lub później", "since 1910",
                      "od 1910", "seit 1910"):
            with self.subTest(value=value):
                found = living(value)
                self.assertEqual(len(found), 1)
                self.assertIn("no upper bound", found[0])
        for value in ("1910s", "1910S", "1910's", "ABT 1910s", "1910er", "1910er Jahre", "1910-е", "lata 1910-1920", "1880s-1910s", "1900s"):
            with self.subTest(value=value):
                self.assertEqual(len(living(value)), 1)
        for value in ("before 1910", "BEF 1910", "1880s", "1880er Jahre", "1880-е", "przed 1910", "vor 1910", "до 1910", "1910", "ABT 1910", "około 1910",
                      "FROM 1890 TO 1895", "od 1890 do 1895", "since 1890 until 1895", "BET 1890 AND 1900", "10 AUG 1900", "+ 1890", "1890 St. Paul"):
            with self.subTest(value=value):
                self.assertEqual(living(value), [])
        dead = "0 @I1@ INDI\n1 BIRT\n2 DATE after 1910\n1 DEAT\n2 DATE 1950"
        self.assertEqual(self.review(dead, args=("--privacy-years", "110"))["possibly_living"], [])

    def couple(self, events: str, first: str = "", second: str = "") -> list[str]:
        return self.review(f"0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n{events}\n0 @I1@ INDI\n1 FAMS @F1@{first}\n0 @I2@ INDI\n1 FAMS @F1@{second}"
                           )["living_couple_events"]

    def test_family_notes_and_separation_tags_of_living_couples(self):
        """Q1114"""
        young, other = "\n1 BIRT\n2 DATE 1970", "\n1 BIRT\n2 DATE 1972"
        dead = "\n1 BIRT\n2 DATE 1930\n1 DEAT\n2 DATE 1990"
        for events, tag in (("1 NOTE Rozwód w sądzie, 2010", "NOTE"), ("1 _SEPR\n2 DATE 2010", "_SEPR"), ("1 _STAT Never Married", "_STAT"),
                            ("1 _MSTAT Partners", "_MSTAT"), ("1 _SEPR\n2 PLAC Mill", "_SEPR"), ("1 NOTE\n2 CONT Geschieden", "NOTE"),
                            ("1 NOTE @N@", "NOTE"), ("1 _SEPR Y", "_SEPR")):
            with self.subTest(events=events):
                shared = "\n0 @N@ NOTE Развод в 2010 году"
                found = self.couple(events, young, other + shared)
                self.assertEqual(len(found), 1)
                self.assertTrue(found[0].startswith("line 7: @F1@ has "), found)
                self.assertIn(f"{tag} (line 7)", found[0])
                self.assertIn("@I1@ and @I2@ may be living", found[0])
                self.assertNotIn("2010", found[0])
                self.assertEqual(self.couple(events, dead, dead + shared), [])
        found = self.couple("1 MARR\n2 DATE 1995\n1 _SEPR\n2 DATE 2009\n1 NOTE Rozwód\n1 _STAT Never Married", young, dead)
        self.assertEqual(len(found), 1)
        for part in ("MARR (line 7)", "_SEPR (line 9)", "NOTE (line 11)", "_STAT (line 12)"):
            self.assertIn(part, found[0])
        for quiet in ("1 _UPD 12 JAN 2020 10:00:00 GMT", "1 _UID 0123456789ABCDEF", "1 _SEPR", "1 _STAT", "1 NOTE", "1 NOTE Private", "1 _SEPR N", "1 _FSFTID ABCD-123",
                      "1 CHAN\n2 DATE 2020", "1 _CREA\n2 DATE 2020", "1 RIN 7", "1 REFN 7", "1 NCHI 3", "1 SOUR Act 5\n2 NOTE x"):
            with self.subTest(quiet=quiet):
                self.assertEqual(self.couple(quiet, young, other), [])
        # Nobody who separated a century ago is alive.
        self.assertEqual(self.couple("1 _SEPR\n2 DATE 1850\n1 NOTE Text"), [])
        self.assertEqual(len(self.couple("1 _SEPR\n2 DATE 2010")), 1)
        self.assertEqual(len(self.couple("1 NOTE Rozwód w sądzie, 2010")), 1)
        self.assertEqual(self.couple("1 NOTE Text"), [])

    # Review lists

    def test_parent_age_at_a_baptism(self):
        """Q906"""
        def ages(baptism: str, link: str = "", father: str = "1845", tag: str = "BAPM") -> list[str]:
            return self.review(f"0 @F@ FAM\n1 HUSB @H@\n1 WIFE @W@\n1 CHIL @C@\n0 @H@ INDI\n1 SEX M\n1 FAMS @F@\n1 BIRT\n2 DATE {father}\n0 @W@ INDI\n1 SEX F\n1 FAMS @F@"
                               f"\n1 BIRT\n2 DATE 1846\n0 @C@ INDI\n1 {tag}\n2 DATE {baptism}\n1 FAMC @F@{link}")["parent_age_review"]

        for tag in ("BAPM", "CHR"):
            found = ages("1850", tag=tag)
            self.assertEqual(len(found), 2)
            for item, parent, line in zip(found, ("@H@", "@W@"), (12, 17)):
                for part in (f"@C@: parent {parent} was under 14", f"{tag} line 20", f"{parent} BIRT line {line}"):
                    self.assertIn(part, item)
        self.assertEqual(ages("1870"), [])
        self.assertEqual(ages("ABT 1850"), [])
        # The parent was not born yet, which the chronology list says.
        self.assertEqual(len(ages("1850", father="1855")), 1)
        for link in ("\n2 PEDI adopted", "\n2 NOTE Stepchild of the husband", "\n2 NOTE Pasierb", "\n1 ADOP Y"):
            with self.subTest(link=link):
                self.assertEqual(ages("1850", link), [])

    def test_long_lives_and_young_spouses(self):
        """Q802"""
        def life(birth: str, death: str, more: str = "") -> list[str]:
            return self.review(f"0 @I1@ INDI\n1 NAME Ada /Roe/\n1 BIRT\n2 DATE {birth}\n1 DEAT\n2 DATE {death}{more}")["age_review"]

        found = life("1800", "1935")
        self.assertEqual(len(found), 1)
        for part in ("@I1@", "over 105", "BIRT line 7", "DEAT line 9"):
            self.assertIn(part, found[0])
        self.assertIn("@I1@", self.section("Ages to review"))
        self.assertIn("1 warning.", self.last())
        for birth, death in (("1800", "1890"), ("1800", "1905"), ("ABT 1800", "1935"), ("1800", "BEF 1935"), ("1800", "Private"), ("około 1800", "1935"),
                             ("BET 1800 AND 1850", "1935"), ("1935", "1800")):
            with self.subTest(birth=birth, death=death):
                self.assertEqual(life(birth, death), [])
        # The stated age already points at the same conflict.
        self.assertEqual(life("1800", "1935", "\n2 AGE 35y"), [])
        buried = "0 @I1@ INDI\n1 BIRT\n2 DATE 1800\n1 BURI\n2 DATE 1935"
        self.assertIn("BURI line 8", self.review(buried)["age_review"][0])

        def wedding(born: str, married: str, more: str = "") -> list[str]:
            return self.review(f"0 @F@ FAM\n1 HUSB @H@\n1 WIFE @W@\n1 MARR\n2 DATE {married}{more}\n0 @H@ INDI\n1 FAMS @F@\n1 BIRT\n2 DATE 1800\n0 @W@ INDI\n1 FAMS @F@"
                               f"\n1 BIRT\n2 DATE {born}")["age_review"]

        found = wedding("1815", "1825")
        self.assertEqual(len(found), 1)
        for part in ("@F@", "@W@", "under 15", "MARR line 8", "@W@ BIRT line 16"):
            self.assertIn(part, found[0])
        self.assertEqual(len(wedding("1815", "1825", "\n1 MARR\n2 DATE 1826\n2 TYPE civil")), 1)
        for born, married in (("1815", "1830"), ("1815", "1835"), ("ABT 1815", "1825"), ("1815", "AFT 1825"), ("1815", "BET 1825 AND 1840"), ("1815", "po 1825"),
                              ("1815", "etwa 1825"), ("1830", "1825")):
            with self.subTest(born=born, married=married):
                self.assertEqual(wedding(born, married), [])
        tree = "0 @I1@ INDI\n1 BIRT\n2 DATE 1800\n1 DEAT\n2 DATE {}"
        self.assertEqual(len(self.review(tree.format(1935), old=tree.format(1890))["diff"]["new_age_review"]), 1)
        self.assertEqual(self.review("0 @N@ NOTE x\n" + tree.format(1935), old=tree.format(1935))["diff"]["new_age_review"], [])

    def test_a_replaced_place_is_named(self):
        """Q922"""
        body = "0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n2 PLAC {}\n2 SOUR Act 5"

        def places(before: str, after: str) -> list[str]:
            return self.review("0 @N@ NOTE x\n" + body.format(after), old=body.format(before))["diff"]["changed_places"]

        found = places("Testford", "Neudorf")
        self.assertEqual(len(found), 1)
        for part in ("@I1@: BIRT PLAC", "Testford (baseline line 7)", "Neudorf (current line 8)"):
            self.assertIn(part, found[0])
        self.assertIn("Neudorf", self.section("Replaced birth, baptism, marriage, death and burial places"))
        for before, after in (("Testford", "Testford, Kent"), ("Testford", "testford"), ("Testford,Kent", "Testford , Kent"), ("Łomża", "Łomża, Polska"),
                              ("Kent, Testford", "Testford, Kent"), ("Лида", "Лида, Гродненская губерния"), ("Neudorf", "Neudorf (Kreis Lyck)"),
                              ("unknown", "Testford"), ("nieznane", "Łomża"), ("Kent, England", "Testford, Kent, England")):
            with self.subTest(before=before, after=after):
                self.assertEqual(places(before, after), [])
        found = self.review("0 @F@ FAM\n1 MARR\n2 PLAC Neudorf\n2 DATE 1851", old="0 @F@ FAM\n1 MARR\n2 PLAC Testford\n2 DATE 1850")["diff"]
        self.assertEqual((len(found["changed_places"]), len(found["changed_dates"])), (1, 1))
        for private in ("a@@example.org", "https://ann:pw12@example.org/x", "tel. 601 234 567", "601 234 567"):
            with self.subTest(private=private):
                found = places("Testford", private)
                self.assertIn("is now a text", found[0])
                self.assertNotIn(private, found[0])
        # An added second event keeps the first place.
        self.assertEqual(self.review(body.format("Testford") + "\n1 BIRT\n2 PLAC Neudorf", old=body.format("Testford"))["diff"]["changed_places"], [])

    def test_the_kind_of_an_uncited_custom_event(self):
        """Q924"""
        body = "0 @I1@ INDI\n1 NAME A /B/\n2 SOUR Act 5\n1 EVEN\n2 TYPE {}\n2 DATE 1900"
        self.assertEqual(self.review(body.format("Military"))["uncited_assertions"], ["@I1@ A B: EVEN (Military) 1900"])
        self.assertIn("EVEN (Military) 1900", self.section("Assertions without SOUR citation"))
        for kind, shown in (("Służba wojskowa", " (Służba wojskowa)"), ("Mili\n3 CONC tary", " (Military)"), ("", ""),
                            # The lists of private facts name the line and hide the words.
                            ("Medical condition", ""), ("a@@example.org", ""), ("call tel. 601 234 567", "")):
            with self.subTest(kind=kind):
                self.assertEqual(self.review(body.format(kind))["uncited_assertions"], [f"@I1@ A B: EVEN{shown} 1900"])
        login = self.review(body.format("https://example.org/?token=abc123"))["uncited_assertions"]
        self.assertNotIn("abc123", login[0])
        self.assertEqual(self.review("0 @I1@ INDI\n1 NAME A /B/\n2 SOUR Act 5\n1 BIRT\n2 TYPE Normal\n2 DATE 1900")["uncited_assertions"], ["@I1@ A B: BIRT 1900"])
        both = body.format("Military") + "\n1 EVEN\n2 TYPE Census\n2 DATE 1900"
        self.assertEqual(self.review(both, old=body.format("military"))["diff"]["new_uncited"], ["@I1@ A B: EVEN (Census) 1900"])

    def test_an_unusual_event_kind_stays_hidden(self):
        """Q924"""
        body = "0 @I1@ INDI\n1 NAME A /B/\n2 SOUR Act 5\n1 EVEN\n2 TYPE {}\n2 DATE 1900"
        for kind in ("HIV positive", "HIV dodatni", "HIV-положительный", "ВІЛ-позитивний", "HIV-positiv", "Military HIV", "Abortion", "Suicide attempt", "Aresztowanie",
                     "Psychiatric hospital", "Conversion therapy", "Kennkarte 12345", "Zdrowie", "Passport", "Military 601234567"):
            with self.subTest(kind=kind):
                self.assertEqual(self.review(body.format(kind))["uncited_assertions"], ["@I1@ A B: EVEN 1900"])
                self.assertIn("line 7: @I1@ A B: EVEN 1900", self.section("Assertions without SOUR citation"))
                self.assertNotIn(kind, self.text)
        for kind in ("Military Service", "Education", "emigration", "Land purchase", "Award", "Służba wojskowa", "Emigracja", "Военная служба", "Образование", "Військова служба",
                     "Militärdienst", "Auswanderung", "Arrival"):
            with self.subTest(kind=kind):
                self.assertEqual(self.review(body.format(kind))["uncited_assertions"], [f"@I1@ A B: EVEN ({kind}) 1900"])

    def test_only_the_english_1900s_can_mean_the_century(self):
        """Q1103"""
        for value, count in (("1900er Jahre", 0), ("1900er", 0), ("1900-е годы", 0), ("1900-ті роки", 0), ("1900-х", 0), ("1900s", 1), ("1900's", 1), ("1910er Jahre", 1),
                             ("1910-ті роки", 1)):
            with self.subTest(value=value):
                found = self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE {value}", args=("--privacy-years", "110"))
                self.assertEqual(len(found["possibly_living"]), count)

    def test_an_ancient_date_is_not_cut_short(self):
        """Q908"""
        def warnings(value: str) -> list[str]:
            return self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE {value}")["format_warnings"]

        for era in ("v. Chr.", "v.Chr.", "n. Chr.", "vor Christus", "до н. э.", "до н.э.", "н. э.", "до н. е.", "p.n.e.", "p. n. e.", "n.e.", "przed n.e.", "B.C.E.", "av. J.-C."):
            with self.subTest(era=era):
                self.assertEqual(warnings(f"12 MAR 81 {era}"), [])
                self.assertEqual(warnings(f"187? {era}"), [])
        for value in ("12 MAR 81", "12 MAR 81 Neudorf", "12 MAR 81 в Лиде", "12 MAR 81 nad ranem"):
            with self.subTest(value=value):
                self.assertEqual(len(warnings(value)), 1)

    def test_contact_lines_are_counted_once(self):
        """Q1111"""
        both = "0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n1 NOTE a@@example.org, tel. 601 234 567"
        self.assertEqual(len(self.review(both)["contact_details"]), 2)
        self.assertTrue(self.last().endswith(" 1 contact line."), self.last())
        self.review(both + "\n1 PHON 1")
        self.assertTrue(self.last().endswith(" 2 contact lines."), self.last())

    def test_a_year_that_is_cut_short(self):
        """Q908"""
        def warnings(value: str, version: str = "5.5.1") -> list[str]:
            return self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE {value}", version=version)["format_warnings"]

        for value in ("12 MAR 81", "187?", "18__", "12 Mar '81", "12 March 81", "187_", "18??", "187-", "18--", "ABT 187?", "12 MAR 18__", "BET 12 MAR 81 AND 15 MAR 81",
                      "12 MAR 81?", "@#DJULIAN@ 12 MAR 81"):
            for version in ("5.5.1", "7.0") if "@" not in value else ("5.5.1",):
                with self.subTest(value=value, version=version):
                    found = [item for item in warnings(value, version) if "DJULIAN" not in item]
                    self.assertEqual(len(found), 1, found)
                    self.assertTrue(found[0].startswith("line 6: "), found)
                    self.assertIn("year", found[0])
        for value in ("987", "81 B.C.", "12 MAR 81 B.C.", "12 MAR 81 BC", "12 MAR 81 BCE", "@#DHEBREW@ 12 TSH 5641", "@#DFRENCH R@ 12 VEND 8", "@#DHEBREW@ 12 MAR 81", "12 MAR 987",
                      "12 MAR", "MAR 1881", "(12 Mar 81)", "(187?)", "unknown", "?", "Private", "18", "12 MAR 81 AD", "nieznana", "неизвестно", "unbekannt", "5 MAR 1699/00",
                      "XIX w.", "19. Jahrhundert", "(akt 12-81)", "w wieku 81 lat"):
            with self.subTest(value=value):
                self.assertEqual(warnings(value), [])
        self.assertEqual(self.review("0 @I1@ INDI\n1 BIRT\n2 DATE\n3 PHRASE 187?", version="7.0")["format_warnings"], [])
        two = self.review("0 @I1@ INDI\n1 BIRT\n2 DATE 12 MAR 81\n1 DEAT\n2 DATE 191?")["format_warnings"]
        self.assertEqual([item.split(":")[0] for item in two], ["line 6", "line 8"])

    def test_rare_format_warnings_stay_visible(self):
        """Q521"""
        body = "\n".join(f"0 @N{n}@ NOTE a@b" for n in range(60)) + "\n0 @I1@ INDI\n1 BIRT\n2 DATE 31 FEB 1850"
        report = self.review(body)
        self.assertEqual(len(report["format_warnings"]), 61)
        shown = self.section("Format warnings: 61")
        self.assertIn("line 66: invalid Gregorian DATE", shown)
        self.assertIn("60 of this kind", shown)
        self.assertIn("line 4: single '@'", shown)
        self.assertIn("Use --json for the full list.", shown)
        self.assertLess(shown.count("\n"), 6)
        self.assertIn("61 warnings.", self.last())
        # Two kinds stand side by side, and each has its own count.
        self.review(body + "".join(f"\n0 @X{n}@ INDI\n1 BIRT\n2 DATE 1.2.1850\n1 DEAT\n2 DATE after 1860" for n in range(5)))
        shown = self.section("Format warnings: 71")
        self.assertEqual(shown.count("(5 of this kind"), 2)
        self.assertIn("invalid Gregorian DATE", shown)
        # The advice for one line does not stand for a line with another qualifier or date.
        words = [f"{word} {year}" for word in ("about", "before") for year in range(1850, 1855)] + [f"{year}?" for year in range(1860, 1866)]
        self.review(body + "".join(f"\n0 @X{n}@ INDI\n1 BIRT\n2 DATE {word}" for n, word in enumerate(words)))
        shown = self.section("Format warnings: 77")
        for part in ("Write ABT, as in ABT 1850. (5 of this kind", "Write BEF, as in BEF 1850. (5 of this kind", "write ABT 1860.\n", "write ABT 1861.\n",
                     "write ABT 1862. (6 of this kind"):
            self.assertIn(part, shown)
        few = "\n".join(f"0 @N{n}@ NOTE a@b" for n in range(40))
        self.assertEqual(len(self.review(few)["format_warnings"]), 40)
        shown = self.section("Format warnings: 40")
        self.assertEqual(shown.count("\n  - line "), 40)
        self.assertNotIn("kind", shown)
        self.review(body, old="0 @I1@ INDI")
        self.assertIn("invalid Gregorian DATE", self.section("New format warnings: 61"))

    # Registers and sources

    tree = ("0 @H@ INDI\n1 REFN P-1\n1 FAMS @F@\n0 @W@ INDI\n1 REFN P-3\n1 FAMS @F@\n0 @C@ INDI\n1 REFN P-2\n1 FAMC @F@{}"
            "\n0 @F@ FAM\n1 HUSB @H@\n1 WIFE @W@\n1 CHIL @C@{}")

    def registers(self, body: str, *rows: str, code: int = 0) -> list[str]:
        case = self.path.parent
        (case / "person-register.csv").write_text("person_id,living_status\n" + "".join(f"P-{n},deceased\n" for n in range(1, 6)), encoding="utf-8")
        (case / "relationship-register.csv").write_text(
            "relationship_id,person_a_id,relationship_type,person_b_id,biological_legal_household,status\n" + "\n".join(rows) + "\n", encoding="utf-8")
        report = self.review(body, args=("--case-dir", str(case)), code=code)
        return report["register_warnings"]

    def test_a_legal_parent_row_that_the_tree_shows_as_birth(self):
        """Q911"""
        rest = ("R-8,P-1,spouse-of,P-3,legal,Proven", "R-9,P-3,parent-of,P-2,biological,Proven")
        plain = self.tree.format("", "")
        for kind in ("legal", "household", "Legal", "adoptive", "step", "legal; household"):
            with self.subTest(kind=kind):
                found = self.registers(plain, *rest, f"R-1,P-1,parent-of,P-2,{kind},Proven")
                self.assertEqual(len(found), 1, found)
                for part in ("R-1", "@F@ CHIL @C@", "P-1", "P-2"):
                    self.assertIn(part, found[0])
        for kind in ("biological", "", "Biological", "birth", "biological; legal", "unknown"):
            with self.subTest(kind=kind):
                self.assertEqual(self.registers(plain, *rest, f"R-1,P-1,parent-of,P-2,{kind},Proven"), [])
        legal = "R-1,P-1,parent-of,P-2,legal,Proven"
        self.assertEqual(self.registers(plain, *rest, legal, "R-2,P-1,parent-of,P-2,biological,Probable"), [])
        self.assertEqual(self.registers(self.tree.format("", "\n2 _FREL Step"), *rest, legal), [])
        self.assertEqual(len(self.registers(self.tree.format("", "\n2 _MREL Step"), *rest, legal)), 1)
        marked = self.registers(self.tree.format("\n2 PEDI adopted", ""), *rest, legal)
        self.assertEqual(len(marked), 1)
        self.assertIn("skipped", marked[0])
        both = self.registers(plain, rest[0], legal, "R-9,P-3,parent-of,P-2,household,Proven")
        self.assertEqual(["R-1" in both[0], "R-9" in both[1]], [True, True])

    def test_an_established_couple_that_the_tree_lacks(self):
        """Q336"""
        people = "0 @H@ INDI\n1 REFN P-1\n0 @W@ INDI\n1 REFN P-3"
        row = "R-8,P-1,spouse-of,P-3,legal,Proven"
        found = self.registers(people, row)
        self.assertEqual(len(found), 1)
        for part in ("R-8", "P-1", "P-3", "omitted from GEDCOM"):
            self.assertIn(part, found[0])
        found = self.registers(people, row, "R-7,P-3,spouse,P-1,,Probable")
        self.assertEqual(len(found), 1)
        for part in ("R-8", "R-7"):
            self.assertIn(part, found[0])
        for quiet in ("R-8,P-1,spouse-of,P-3,,Possible", "R-8,P-1,spouse-of,P-3,,Disproven", "R-8,P-1,spouse-of,P-4,,Proven", "R-8,P-1,sibling-of,P-3,,Proven",
                      "R-8,P-1,spouse-of,P-1,,Proven", row + "\nR-7,P-1,spouse-of,P-3,,Disproven"):
            with self.subTest(quiet=quiet):
                self.assertEqual(self.registers(people, quiet), [])
        couple = "0 @H@ INDI\n1 REFN P-1\n1 FAMS @F@\n0 @W@ INDI\n1 REFN P-3\n1 FAMS @F@\n0 @F@ FAM\n1 HUSB @W@\n1 WIFE @H@"
        self.assertEqual(self.registers(couple, row), [])
        # A second marriage beside an exported one is still missing.
        third = self.registers(couple + "\n0 @X@ INDI\n1 REFN P-4", row, "R-6,P-1,spouse-of,P-4,,Proven")
        self.assertEqual(len(third), 1)
        self.assertIn("R-6", third[0])

    def test_sources_show_the_repository_and_call_number(self):
        """Q526"""
        def sources(body: str, version: str = "5.5.1") -> list[dict]:
            self.path.write_text(f"0 HEAD\n1 GEDC\n2 VERS {version}\n0 @I1@ INDI\n1 BIRT\n2 SOUR @S1@\n3 PAGE act 5\n0 @S1@ SOUR\n1 TITL Mill births{body}\n0 TRLR\n", encoding="utf-8")
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(gedcom_check.main([str(self.path), "--list-sources", "--json"]), 0)
            with redirect_stdout(io.StringIO()) as text:
                self.assertEqual(gedcom_check.main([str(self.path), "--list-sources"]), 0)
            self.text = text.getvalue()
            return json.loads(out.getvalue())["sources"]

        archive = "\n0 @R1@ REPO\n1 NAME Mill Archive\n1 PHON 601234567"
        found = sources("\n1 REPO @R1@\n2 CALN F-12/3\n3 MEDI microfilm" + archive)
        self.assertEqual(found[0]["repositories"], [{"repository_id": "@R1@", "name": "Mill Archive", "call_numbers": ["F-12/3"]}])
        lines = self.text.splitlines()
        at = next(n for n, line in enumerate(lines) if "Mill births" in line)
        self.assertIn("Mill Archive", lines[at + 1])
        self.assertIn("F-12/3", lines[at + 1])
        self.assertNotIn("601234567", self.text)
        found = sources("\n1 REPO @R1@\n2 CALN F-12/3\n2 CALN F-12/4\n1 REPO Archiwum w Łomży" + archive)
        self.assertEqual([(r["name"], r["call_numbers"]) for r in found[0]["repositories"]], [("Mill Archive", ["F-12/3", "F-12/4"]), ("Archiwum w Łomży", [])])
        self.assertIn("F-12/3, F-12/4", self.text)
        self.assertEqual(sources("")[0]["repositories"], [])
        self.assertNotIn("repository", self.text)
        self.assertEqual(sources("\n1 REPO\n2 NOTE x")[0]["repositories"], [])
        sources("\n1 REPO @R9@\n2 CALN F-1")
        self.assertIn("F-1", self.text)
        self.assertIn("record missing", self.text)
        self.assertEqual(sources("\n1 REPO @VOID@\n2 CALN F-1", "7.0")[0]["repositories"], [{"repository_id": None, "name": None, "call_numbers": ["F-1"]}])
        sources("\n1 REPO @R1@\n2 CALN https://example.org/?token=abc123" + archive)
        self.assertNotIn("abc123", self.text)

    def test_long_text_stays_fast(self):
        """Q1103, Q908, Q922, Q521"""
        start = time.process_time()
        for unit in ("1", "187", "12 MAR ", "1910 ", "+ ", "> ", "(", "18_", "1910s ", "od ", ", ", "a", "1910 or "):
            text = unit * 30000
            self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE {text}\n2 PLAC {text}\n1 EVEN\n2 TYPE {text}", old="0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n2 PLAC x")
        self.assertLess(time.process_time() - start, 30)


if __name__ == "__main__":
    unittest.main()
