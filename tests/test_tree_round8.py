"""Fictional GEDCOM trees for the eighth review."""
import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import gedcom_check


class TestTreeRound8(unittest.TestCase):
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

    def review(self, body: str, *, old: str | None = None, version: str = "5.5.1", code: int = 0, args=()) -> dict:
        """The first line of body is line 4 of the file."""
        self.path.write_text(self.tree(body, version), encoding="utf-8", newline="")
        if old is None:
            return self.run_main(*args, code=code)
        self.baseline.write_text(self.tree(old, version), encoding="utf-8", newline="")
        return self.run_main("--baseline", str(self.baseline), *args, code=code)

    def removed(self, old: str, new: str, **options) -> list[str]:
        return self.review(new, old=old, **options)["diff"]["removed_facts"]

    def raw(self, data: bytes, code: int = 0) -> list[str]:
        self.path.write_bytes(data)
        return self.run_main(code=code)["format_warnings"]

    def date_warnings(self, value: str, version: str = "5.5.1") -> list[str]:
        found = self.review(f"0 @I@ INDI\n1 RESI\n2 DATE {value}", version=version)["format_warnings"]
        return [w for w in found if "importer support" not in w]

    # Comparison

    def test_lost_associates_register_ids_and_privacy_marks(self):
        """Q710"""
        person = "0 @I@ INDI\n1 NAME Ada /Roe/"
        other = "\n0 @J@ INDI\n1 NAME Bo /Doe/\n0 @K@ INDI\n1 NAME Cy /Doe/"
        lines = {"ASSO": ("1 ASSO @J@\n2 RELA godfather", "1 ASSO @K@\n2 RELA godfather"), "REFN": ("1 REFN P-0001", "1 REFN P-0002"),
                 "RESN": ("1 RESN confidential", "1 RESN locked"), "SEX": ("1 SEX F", "1 SEX U"), "ALIA": ("1 ALIA @J@", "1 ALIA @K@")}
        for tag, (line, edited) in lines.items():
            with self.subTest(tag=tag):
                self.assertEqual(self.removed(f"{person}\n{line}{other}", person + other), [f"@I@: {tag} (baseline line 6)"])
                self.assertEqual(self.removed(f"{person}\n{line}{other}", f"{person}\n{edited}{other}"), [])
                self.assertEqual(self.removed(person + other, f"{person}\n{line}{other}"), [])
        both = f"{person}\n1 REFN P-0001\n1 RESN confidential\n1 REFN P-0002"
        self.assertEqual(self.removed(both, f"{person}\n1 REFN P-0002"),
                         ["@I@: REFN (baseline line 6)", "@I@: RESN (baseline line 7)"])

    def test_an_emptied_privacy_mark_is_lost(self):
        """Q710"""
        person = "0 @I@ INDI\n1 NAME Ada /Roe/"
        self.assertEqual(self.removed(f"{person}\n1 RESN confidential", f"{person}\n1 RESN"), ["@I@: RESN (baseline line 6)"])
        self.assertEqual(self.removed(f"{person}\n1 BIRT\n2 DATE 1850\n2 RESN confidential", f"{person}\n1 BIRT\n2 DATE 1850"),
                         ["@I@: BIRT RESN (baseline line 8)"])

    def test_lost_adoption_and_disproven_marks(self):
        """Q701"""
        def body(marks, second=""):
            return (f"0 @I@ INDI\n1 NAME Ada /Roe/\n1 FAMC @F@{marks}\n1 FAMC @G@{second}"
                    "\n0 @F@ FAM\n1 CHIL @I@\n0 @G@ FAM\n1 CHIL @I@")
        self.assertEqual(self.removed(body("\n2 PEDI adopted"), body("")), ["@I@: FAMC @F@ PEDI (baseline line 7)"])
        self.assertEqual(self.removed(body("\n2 STAT disproven"), body("")), ["@I@: FAMC @F@ STAT (baseline line 7)"])
        self.assertEqual(self.removed(body("\n2 PEDI adopted\n2 STAT disproven"), body("")),
                         ["@I@: FAMC @F@ PEDI (baseline line 7)", "@I@: FAMC @F@ STAT (baseline line 8)"])
        self.assertEqual(self.removed(body("\n2 PEDI adopted", "\n2 PEDI foster"), body("", "")),
                         ["@I@: FAMC @F@ PEDI (baseline line 7)", "@I@: FAMC @G@ PEDI (baseline line 9)"])
        # The mark moved to the other family, so the first family lost it.
        self.assertEqual(self.removed(body("\n2 PEDI adopted"), body("", "\n2 PEDI adopted")), ["@I@: FAMC @F@ PEDI (baseline line 7)"])
        self.assertEqual(self.removed(body("\n2 PEDI OTHER\n3 PHRASE ward"), body("\n2 PEDI OTHER"), version="7.0"),
                         ["@I@: FAMC @F@ PEDI PHRASE (baseline line 8)"])
        for old, new in (("\n2 PEDI adopted", "\n2 PEDI foster"), ("\n2 STAT disproven", "\n2 STAT proven"), ("", "\n2 PEDI adopted"),
                         ("\n2 PEDI birth", ""), ("\n2 PEDI adopted\n2 STAT proven", "\n2 STAT proven\n2 PEDI adopted")):
            with self.subTest(old=old, new=new):
                self.assertEqual(self.removed(body(old), body(new)), [])

    def test_dates_that_lost_a_qualifier(self):
        """Q702"""
        def body(date, death="1900"):
            return f"0 @I1@ INDI\n1 NAME Ada /Roe/\n1 BIRT\n2 DATE {date}\n1 DEAT\n2 DATE {death}"
        for value, code in (("ABT 1850", "ABT"), ("bef 1850", "BEF"), ("BET 1850 AND 1855", "BET"), ("FROM 1850 TO 1851", "FROM"),
                            ("INT 1850 (spring)", "INT"), ("ca. 1850", "ABT"), ("EST @#DJULIAN@ 1850", "EST")):
            with self.subTest(value=value):
                found = self.removed(body(value), body("1850"))
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith(f"@I1@: BIRT DATE lost {code} (baseline line 7, current line 7)"), found)
        self.assertEqual(len(self.removed(body("ABT 1850", "BEF 1900"), body("1850"))), 2)
        for old, new in (("1850", "ABT 1850"), ("ABT 1850", "ABT 1850"), ("ABT 1850", "EST 1851"), ("ABT 1850", "about 1850"),
                         ("ABT 1850", "(about 1850)"), ("ABT 1850", "około 1850"), ("ABT 1850", "1850?"), ("1850", "1851"),
                         ("(ABT 1850)", "(1850)")):
            with self.subTest(old=old, new=new):
                self.assertEqual(self.removed(body(old), body(new)), [])

    def test_identical_files(self):
        """Q524"""
        body = "0 @I@ INDI\n1 NAME Ada /Roe/"
        found = self.review(body, old=body)["identical_files"]
        for name in (str(self.path), str(self.baseline)):
            self.assertIn(name, found)
            self.assertIn(name, self.text)
        self.assertNotIn("identical_files", self.review(body, old=body + "\n1 SEX F"))
        self.assertNotIn("identical", self.text)
        broken = body + "\nbroken"
        self.assertIn("same bytes", self.review(broken, old=broken, code=1)["identical_files"])

    # Deaths

    executed = ("расстрелян", "Расстрел", "розстріляний", "казнён", "страчений", "Executed", "shot in Kharkiv", "hanged",
                "natural causes", "KIA", "rozstrzelany", "stracony", "hingerichtet", "erschossen", "Приговорен к ВМН, расстрелян")
    unsure = ("not executed", "не расстрелян", "не розстріляний", "не казнён", "nie rozstrzelany", "nie stracony", "nicht hingerichtet",
              "nicht erschossen", "executed?", "possibly shot", "executor of the will", "приговорен к расстрелу", "приговор: расстрел",
              "расстрел заменен на 10 лет", "sentenced to be shot", "execution commuted", "skazany na rozstrzelanie", "kontakt stracony",
              "казначей", "soll erschossen worden sein", "screenshot", "shot, survived", "Execution of will")

    def test_an_execution_confirms_a_dated_death(self):
        """Q714"""
        for text, sure in [(t, True) for t in self.executed] + [(t, False) for t in self.unsure]:
            with self.subTest(text=text):
                found = self.review(f"0 @I@ INDI\n1 NAME Ada /Roe/\n1 BIRT\n2 DATE 1950\n1 DEAT {text}\n2 DATE 1938")
                self.assertEqual(len(found["chronology_warnings"]), int(sure))
                found = self.review(f"0 @I@ INDI\n1 NAME Ada /Roe/\n1 BIRT\n2 DATE 1917\n1 DEAT {text}\n2 DATE 5 MAY 1938",
                                    args=("--privacy-years", "150"))
                self.assertEqual(len(found["possibly_living"]), int(not sure))

    # Input

    def test_names_in_an_ansel_or_undeclared_file(self):
        """Q704"""
        def data(char, name):
            return b"0 HEAD\n1 GEDC\n2 VERS 5.5.1\n" + char + b"0 @I@ INDI\n1 NAME " + name + b"\n0 TRLR\n"
        ansel = data(b"1 CHAR ANSEL\n", b"M\xe8uller /\xa1omza/")
        for content in (ansel, data(b"", b"\xa3om\xbfa /Roe/"), data(b"1 CHAR\n", b"\xa3om\xbfa /Roe/")):
            with self.subTest(content=content):
                found = self.raw(content)
                self.assertEqual(len(found), 1, found)
                self.assertIn("UTF-8", found[0])
        self.assertEqual(len([w for w in self.raw(b"0 @I@ INDI\n1 NAME \xa3om\xbfa /Roe/\n0 TRLR\n") if "UTF-8" in w]), 1)
        for content in (data(b"1 CHAR ANSI\n", b"M\xfcller /Roe/"), data(b"1 CHAR ANSEL\n", b"Muller /Roe/"), data(b"", b"Muller /Roe/"),
                        data(b"", "Müller /Łomża/".encode()), data(b"1 CHAR WINDOWS-1251\n", "Иван /Петров/".encode("cp1251"))):
            with self.subTest(content=content):
                self.assertEqual(self.raw(content), [])
        self.baseline.write_bytes(ansel)
        self.path.write_bytes(data(b"1 CHAR UTF-8\n", "Müller /Łomża/".encode()))
        limits = self.run_main("--baseline", str(self.baseline))["diff"]["comparison_limits"]
        self.assertEqual(len(limits), 1)
        self.assertTrue(limits[0].startswith("baseline: "))
        self.path.write_bytes(ansel + b"\n")
        self.assertEqual(self.run_main("--baseline", str(self.baseline))["diff"]["comparison_limits"], [])

    def test_old_calendar_escape_in_gedcom_7(self):
        """Q713"""
        for value, form in (("@#DJULIAN@ 5 MAY 1880", "JULIAN 5 MAY 1880"), ("@#DHEBREW@ 1 TSH 5610", "HEBREW 1 TSH 5610"),
                            ("@#DFRENCH R@ 1 VEND 9", "FRENCH_R 1 VEND 9"), ("ABT @#DGREGORIAN@ 1880", "ABT GREGORIAN 1880"),
                            ("BET @#DJULIAN@ 1880 AND @#DJULIAN@ 1881", "BET JULIAN 1880 AND JULIAN 1881")):
            with self.subTest(value=value):
                found = self.review(f"0 @I@ INDI\n1 RESI\n2 DATE {value}", version="7.0")["format_warnings"]
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith("line 6: "))
                self.assertIn(form, found[0])
                self.assertNotIn("doubling", found[0])
        self.assertEqual(self.date_warnings("JULIAN 5 MAY 1880", "7.0"), [])
        self.assertEqual(self.date_warnings("@#DJULIAN@ 5 MAY 1880"), [])
        self.assertIn("1 event(s) use @#DJULIAN@", str(self.review("0 @I@ INDI\n1 RESI\n2 DATE @#DJULIAN@ 1880")["format_warnings"]))
        self.assertIn("doubling", str(self.review("0 @I@ INDI\n1 NOTE @home", version="7.0")["format_warnings"]))
        self.assertNotIn("Write ROMAN", str(self.date_warnings("@#DROMAN@ 5 MAY 80", "7.0")))

    odd_dates = (("3 X 1850", "3 OCT 1850"), ("XII 1850", "DEC 1850"), ("1.V.1840", "1 MAY 1840"), ("ABT IV 1850", "ABT APR 1850"),
                 ("BET I 1850 AND XI 1851", "BET JAN 1850 AND NOV 1851"), ("około 1850", "ABT 1850"), ("ok. 1850", "ABT 1850"),
                 ("um 1850", "ABT 1850"), ("до 1850", "BEF 1850"), ("около 1850", "ABT 1850"), ("близько 1850", "ABT 1850"),
                 ("przed 1850", "BEF 1850"), ("po 1850", "AFT 1850"), ("nach 1850", "AFT 1850"), ("1850?", "ABT 1850"),
                 ("maja 1881", "MAR 1881"), ("BET 1850 TO 1860", "BET 1850 AND 1860"), ("1850s", "BET 1850 AND 1860"), ("3 VIII 1850", "JAN to DEC"))

    def test_dates_that_the_checks_cannot_read(self):
        """Q703"""
        for value, form in self.odd_dates:
            for version in ("5.5.1", "7.0"):
                with self.subTest(value=value, version=version):
                    found = self.date_warnings(value, version)
                    self.assertEqual(len(found), 1, found)
                    self.assertTrue(found[0].startswith("line 6: "))
                    self.assertIn(form, found[0])
        for value in ("(około 1850)", "1860-61", "1860–61", "@#DHEBREW@ 3 TSH 5610", "@#DHEBREW@ TSH 5610", "@#DFRENCH R@ 3 VEND 1800",
                      "5 MAY 1850", "may 1850", "1850", "850", "ABT 1850", "TO 1850", "FROM 1850", "FROM 1850 TO MAY 1851", "44 B.C.", "INT 1850 (rok)",
                      "5 FEB 1699/1700", "@#DJULIAN@ BEF 1850", "BEF @#DJULIAN@ 5 MAY 1850", "unknown", "nieznana", "", "(1850?)",
                      "(3 X 1850)", "1850 (3 X)"):
            with self.subTest(value=value):
                self.assertEqual(self.date_warnings(value), [])
        for value in ("HEBREW 3 TSH 5610", "FRENCH_R 3 VEND 1800", "GREGORIAN 5 MAY 1850", "1000 BCE", "BET JULIAN 1850 AND GREGORIAN 1851"):
            with self.subTest(value=value):
                self.assertEqual(self.date_warnings(value, "7.0"), [])
        found = self.review("0 @I@ INDI\n1 BIRT\n2 DATE 3 X 1850\n1 DEAT\n2 DATE 1 V 1840")["format_warnings"]
        self.assertEqual([w.split(":")[0] for w in found], ["line 6", "line 8"])

    def test_ranges_that_end_before_they_start(self):
        """Q511"""
        for value in ("BET 1905 AND 1900", "FROM 1920 TO 1910", "BET 5 MAY 1900 AND 4 MAY 1900", "BET @#DJULIAN@ 1905 AND @#DJULIAN@ 1900",
                      "bet 1905 and 1900", "FROM JUN 1900 TO MAY 1900"):
            with self.subTest(value=value):
                found = self.date_warnings(value)
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith("line 6: "))
        for value in ("BET 1900 AND 1905", "BET 1900 AND 1900", "BET DEC 1900 AND 1900", "BET 1900 AND JAN 1900", "FROM 1910 TO 1920",
                      "BET 5 MAY 1700 AND 5 FEB 1700/01", "BET 12 MAY 1900 AND @#DJULIAN@ 1 MAY 1900", "FROM 50 B.C. TO 44 B.C.",
                      "(BET 1905 AND 1900)"):
            with self.subTest(value=value):
                self.assertEqual(self.date_warnings(value), [])

    def test_names_damaged_by_a_wrong_conversion(self):
        """Q619"""
        damaged = ["Mü".encode().decode("latin-1") + "ller", "MÃ¼ller", "SCHÃ–N", "Oâ€™Brien", "FranÃ§ois"]
        for name in ("Müller", "Łódź", "Żółć", "Иван", "Ян", "Шевченко", "Größe", "Böß", "José", "Józef", "Çelik"):
            for charset in ("cp1250", "cp1251", "cp1252"):
                damaged.append("".join(bytes([b]).decode(charset, "ignore") or chr(b) for b in name.encode()))
        damaged.append("Иванов".encode("cp1251").decode("latin-1"))
        for name in damaged:
            with self.subTest(name=name):
                found = self.review(f"0 @I@ INDI\n1 NAME Ada /{name}/")["format_warnings"]
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith("line 5: "))
                self.assertNotIn(name, found[0])
        for name in ("Müller", "São", "Łucja", "Żółkiewski", "ŻÓŁTY", "KÓŁKO", "MĘŻYK", "WĘŻ", "GDAŃSKI", "Größe", "GROẞ", "Groß’", "Strauß–Bär", "„Bär“",
                      "Лі", "Гі", "ГІ", "Єі", "Рі", "Її", "Їжак", "Іванів", "Объедков", "Ёлкин", "Ян", "D’Été", "François", "CRĂŞMARU", "Ștefan",
                      "Ñuñez", "Åström", "Đặng", "Ægir Þór", "Dvořák", "VĹČKO", "Παπάς", "כהן", "O’Brien", "Noël", "Saÿs", "Ŝ"):
            with self.subTest(name=name):
                self.assertEqual(self.review(f"0 @I@ INDI\n1 NAME {name} /{name}/")["format_warnings"], [])
        found = self.review("0 @I@ INDI\n1 NAME Müller /MÃ¼ller/\n2 SURN MÃ¼ller\n1 NAME Ada /Roe/\n2 SURN MÃ¼ller")["format_warnings"]
        self.assertEqual([w.split(":")[0] for w in found], ["line 5", "line 8"])

    def test_names_that_only_this_check_misreads_stay_quiet(self):
        """Q619: one Latin-1 byte makes the script read a sound UTF-8 file as Latin-1."""
        found = self.raw("0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n0 @I@ INDI\n1 NAME Müller /Łoś/\n1 NOTE ".encode() + b"\xe9t\n0 TRLR\n")
        self.assertEqual(len(found), 1, found)

    def test_unusual_line_separators(self):
        """Q520"""
        for mark in ("\u2028", "\u2029", "\x85", "\x0b", "\x0c", "\x1c"):
            with self.subTest(mark=mark):
                found = self.review(f"0 @I@ INDI\n1 NOTE one{mark}two\n1 BIRT\n2 DATE 31 FEB 1900")
                self.assertEqual([w.split(":")[0] for w in found["format_warnings"]], ["line 7"])
        self.assertEqual(self.raw(b"0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR ANSI\n0 @I@ INDI\n1 NOTE one\x85two\n0 TRLR\n"), [])
        for end in ("\r", "\r\n", "\n"):
            with self.subTest(end=end):
                found = self.raw(self.tree("0 @I@ INDI\n1 BIRT\n2 DATE 31 FEB 1900").replace("\n", end).encode())
                self.assertEqual([w.split(":")[0] for w in found], ["line 6"])

    def test_missing_version(self):
        """Q523"""
        for head in ("0 HEAD\n1 CHAR UTF-8", "0 HEAD\n1 GEDC\n2 FORM LINEAGE-LINKED", "0 HEAD\n1 GEDC\n2 VERS"):
            with self.subTest(head=head):
                found = self.raw(f"{head}\n0 TRLR\n".encode())
                self.assertEqual(len(found), 1)
                self.assertTrue(found[0].startswith("line 1: "))
                self.assertIn("5.5.1", found[0])
                self.assertIn("7.0", found[0])
        for version in ("5.5", "5.5.1", "7.0", "7.0.14"):
            self.assertEqual(self.review("0 @I@ INDI", version=version)["format_warnings"], [])

    def test_truncated_utf_16_file(self):
        """Q454"""
        whole = self.tree("0 @I@ INDI\n1 NAME Secret /Roe/")
        good = self.tree("0 @I@ INDI\n1 NAME Secret /Roe/").encode("utf-16")
        for data in (good[:-1], whole.encode("utf-16") + "\U0001f600".encode("utf-16-le")[:2]):
            self.path.write_bytes(data)
            self.baseline.write_bytes(good)
            for args in ([self.path], [self.baseline, "--baseline", self.path], [self.path, "--list-sources"]):
                with self.subTest(args=args), redirect_stderr(io.StringIO()) as err, redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(gedcom_check.main([str(a) for a in args]), 2)
                self.assertIn("UTF-16", err.getvalue())
                self.assertNotIn("Secret", err.getvalue() + out.getvalue())
                self.assertNotIn("Traceback", err.getvalue())
        self.assertEqual(self.raw(good), [])

    # Review

    def test_child_christened_before_a_parent_was_born(self):
        """Q715"""
        def family(child, parent="1 BIRT\n2 DATE 1880", link=""):
            return (f"0 @M@ INDI\n{parent}\n1 FAMS @F@\n0 @C@ INDI\n{child}\n1 FAMC @F@{link}\n0 @F@ FAM\n1 WIFE @M@\n1 CHIL @C@")
        for tag in ("CHR", "BAPM"):
            found = self.review(family(f"1 {tag}\n2 DATE 5 MAY 1850"))["chronology_warnings"]
            self.assertEqual(found, [f"@C@: christened before parent @M@ was born ({tag} line 10, @M@ BIRT line 6)"])
        chr_ = "1 CHR\n2 DATE 5 MAY 1850"
        for body in (family(chr_, "1 DEAT\n2 DATE 1840"), family("1 CHR\n2 DATE 5 MAY 1881"), family("1 CHR\n2 DATE 1880"),
                     family("1 CHR\n2 DATE ABT 1850"), family("1 CHR N"), family(chr_, link="\n2 PEDI adopted"),
                     family(chr_, link="\n2 STAT disproven"), family(f"{chr_}\n1 BIRT\n2 DATE ABT 1885"), family(f"{chr_}\n1 CHR\n2 DATE 1900")):
            with self.subTest(body=body):
                self.assertEqual(self.review(body)["chronology_warnings"], [])
        found = self.review(family(f"{chr_}\n1 BIRT\n2 DATE 1850"))["chronology_warnings"]
        self.assertEqual(len(found), 1)
        self.assertIn("born before parent", found[0])

    def test_marriage_outside_the_life_of_a_spouse(self):
        """Q508"""
        def family(marriage, wife="1 BIRT\n2 DATE 1850", husband="1 BIRT\n2 DATE 1810"):
            return (f"0 @H@ INDI\n{husband}\n1 FAMS @F@\n0 @W@ INDI\n{wife}\n1 FAMS @F@\n0 @F@ FAM\n1 HUSB @H@\n1 WIFE @W@\n{marriage}")
        found = self.review(family("1 MARR\n2 DATE 1840"))["chronology_warnings"]
        self.assertEqual(found, ["@F@: marriage before the birth of @W@ (MARR line 16, @W@ BIRT line 10)"])
        found = self.review(family("1 MARR\n2 DATE 1880", "1 DEAT\n2 DATE 1870", "1 DEAT Y\n2 DATE 1871"))["chronology_warnings"]
        self.assertEqual(found, ["@F@: marriage after the death of @H@ (MARR line 16, @H@ DEAT line 6)",
                                 "@F@: marriage after the death of @W@ (MARR line 16, @W@ DEAT line 10)"])
        for marriage in ("1 MARR\n2 DATE 1870", "1 MARR\n2 DATE 1850", "1 MARR\n2 DATE ABT 1840", "1 MARR N\n2 DATE 1840", "1 MARR Y",
                         "1 MARB\n2 DATE 1840", "1 DIV\n2 DATE 1840"):
            with self.subTest(marriage=marriage):
                self.assertEqual(self.review(family(marriage))["chronology_warnings"], [])
        self.assertEqual(self.review(family("1 MARR\n2 DATE 1870", "1 DEAT\n2 DATE 1870"))["chronology_warnings"], [])

    def test_contact_details_and_identity_numbers(self):
        """Q514"""
        body = ("0 @U@ SUBM\n1 NAME Ada\n1 PHON 555-0100\n1 EMAIL ada@@example.org\n0 @I@ INDI\n1 SSN 000-00-0000\n1 RESI\n2 PHON 555-0101"
                "\n1 IDNO 12345\n2 TYPE passport\n1 _EMAIL x@@example.org\n1 FACT 98765\n2 TYPE PESEL\n1 FACT tall\n2 TYPE Height\n1 PHON"
                "\n1 RESI\n2 ADDR Mill Lane\n1 NOTE He owned a telephone")
        found = self.review(body)["contact_details"]
        self.assertEqual([f.split(".")[0] for f in found], [
            "line 6: @U@ PHON", "line 7: @U@ EMAIL", "line 9: @I@ SSN", "line 11: @I@ PHON", "line 12: @I@ IDNO", "line 14: @I@ _EMAIL",
            "line 15: @I@ FACT"])
        listed = self.text.split("Contact details")[1].split("\n\n")[0]
        for secret in ("555", "example.org", "000", "12345", "98765"):
            self.assertNotIn(secret, str(found) + listed)
        self.path.write_text("0 HEAD\n1 SOUR Program\n2 CORP Maker\n3 PHON 555-0102\n1 GEDC\n2 VERS 5.5.1\n0 TRLR\n", encoding="utf-8")
        self.assertEqual(self.run_main()["contact_details"], [])

    def test_two_unexplained_birth_families(self):
        """Q515"""
        def body(first="", second="", extra="", chil=""):
            return (f"0 @I@ INDI\n1 FAMC @F1@{first}\n1 FAMC @F2@{second}{extra}\n0 @F1@ FAM\n1 CHIL @I@{chil}\n0 @F2@ FAM\n1 CHIL @I@")
        found = self.review(body())["format_warnings"]
        self.assertEqual(len(found), 1)
        for part in ("@I@", "@F1@", "@F2@", "line 5", "line 6"):
            self.assertIn(part, found[0])
        for args in (("\n2 PEDI adopted",), ("", "\n2 PEDI foster"), ("\n2 PEDI birth",), ("\n2 STAT disproven",), ("", "\n2 STAT challenged"),
                     ("", "\n2 _FREL step"), ("", "", "\n1 ADOP\n2 FAMC @F2@"), ("", "", "", "\n2 _MREL adopted")):
            with self.subTest(args=args):
                self.assertEqual(self.review(body(*args))["format_warnings"], [])
        self.assertEqual(self.review("0 @I@ INDI\n1 FAMC @F1@\n0 @F1@ FAM\n1 CHIL @I@")["format_warnings"], [])

    def test_child_links_without_a_citation(self):
        """Q615"""
        def body(link="", birth="", fam="", chil="", marr=""):
            return (f"0 @S@ SOUR\n1 TITL Book\n0 @I@ INDI\n1 NAME Ada /Roe/\n1 BIRT\n2 DATE 1850{birth}\n1 FAMC @F@{link}"
                    f"\n0 @F@ FAM\n1 CHIL @I@{chil}\n1 MARR{marr}{fam}")
        found = self.review(body())["uncited_child_links"]
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("line 10: @I@ FAMC @F@"))
        self.assertEqual(len(self.review(body(marr="\n2 SOUR @S@"))["uncited_child_links"]), 1)
        self.assertEqual(len(self.review(body(birth="\n2 SOUR"))["uncited_child_links"]), 1)
        for args in ({"birth": "\n2 SOUR @S@"}, {"link": "\n2 SOUR @S@"}, {"fam": "\n1 SOUR @S@"}, {"chil": "\n2 SOUR @S@"},
                     {"birth": "\n1 CHR\n2 SOUR @S@"}, {"link": "\n2 STAT disproven"}):
            with self.subTest(args=args):
                self.assertEqual(self.review(body(**args))["uncited_child_links"], [])

    def test_possible_duplicate_people(self):
        """Q516"""
        def people(*rows):
            return "\n".join(f"0 @I{i}@ INDI\n1 NAME {name}\n1 BIRT\n2 DATE {date}" for i, (name, date, *_) in enumerate(rows, 1))
        found = self.review(people(("A Roe", "3 MAY 1850"), ("B Roe", "3 MAY 1850"), ("a /Roe/", "3 may 1850")))["possible_duplicates"]
        self.assertEqual(len(found), 1)
        for part in ("@I1@ (line 4)", "@I3@ (line 12)"):
            self.assertIn(part, found[0])
        self.assertNotIn("@I2@", found[0])
        found = self.review(people(*[("Jan /Żak/", "3 MAY 1850")] * 3, *[("Анна /Іванів/", "4 MAY 1850")] * 2))["possible_duplicates"]
        self.assertEqual(len(found), 2)
        for rows in ([("Jan /Kowalski/", "1850")] * 2, [("Jan /Kowalski/", "MAY 1850")] * 2, [("Иван /Иванов/", "ABT 1850")] * 2,
                     [("Hans /Müller/", "3 MAY 1850"), ("Hans /Muller/", "4 MAY 1850")], [("Anna Maria /Weiß/", "3 MAY 1850"), ("Maria Anna /Weiß/", "3 MAY 1850")],
                     [("/Roe/", "3 MAY 1850")] * 2, [("N.N. /Roe/", "3 MAY 1850")] * 2, [("Unknown /Roe/", "3 MAY 1850")] * 2, [("Syn /Żak/", "3 MAY 1850")] * 2,
                     [("неизвестный /Иванов/", "3 MAY 1850")] * 2, [("Jean /Petit/", "3 MAY 1850"), ("Jean /Petit/", "@#DJULIAN@ 3 MAY 1850")]):
            with self.subTest(rows=rows):
                self.assertEqual(self.review(people(*rows))["possible_duplicates"], [])
        mixed = "0 @I1@ INDI\n1 NAME Andrea /Roe/\n1 SEX {}\n1 BIRT\n2 DATE 3 MAY 1850\n0 @I2@ INDI\n1 NAME Andrea /Roe/\n1 SEX {}\n1 BIRT\n2 DATE 3 MAY 1850"
        self.assertEqual(self.review(mixed.format("M", "F"))["possible_duplicates"], [])
        self.assertEqual(len(self.review(mixed.format("M", "U"))["possible_duplicates"]), 1)

    # Faults that a second reviewer found

    def test_uncertain_execution_keeps_the_privacy_review(self):
        for text in ("stracony kontakt", "Hinrichtung ausgesetzt", "казнь отложена", "расстрел отсрочен", "execution postponed"):
            with self.subTest(text=text):
                found = self.review(f"0 @I@ INDI\n1 BIRT\n2 DATE 1980\n1 DEAT {text}\n2 DATE 2020")
                self.assertTrue(found["possibly_living"])
        for text in ("расстрел, Бутово", "Execution by firing squad", "Hinrichtung in Berlin", "расстрел (ВМН)"):
            with self.subTest(text=text):
                found = self.review(f"0 @I@ INDI\n1 BIRT\n2 DATE 1980\n1 DEAT {text}\n2 DATE 2020")
                self.assertEqual(found["possibly_living"], [])

    def test_calendar_advice_keeps_private_text_out(self):
        for text in ("email=alice@example.invalid", "Alice Smith", "+48 600700800"):
            with self.subTest(text=text):
                found = self.review(f"0 @I@ INDI\n1 BIRT\n2 DATE @#DGREGORIAN@ 1 JAN 2000 {text}", version="7.0")
                advice = " ".join(found["format_warnings"])
                self.assertIn("Write GREGORIAN before the date", advice)
                self.assertNotIn(text, advice)

    def test_empty_mark_keeps_its_notes(self):
        body = "0 @I@ INDI\n1 SEX\n2 PHRASE unclear"
        self.assertEqual(self.removed(body + "\n2 NOTE Two readings", body, version="7.0"), ["@I@: SEX NOTE (baseline line 7)"])

    def test_two_families_marked_as_birth(self):
        body = ("0 @I@ INDI\n1 FAMC @F@\n2 PEDI birth\n1 FAMC @G@\n2 PEDI {}\n0 @F@ FAM\n1 CHIL @I@\n0 @G@ FAM\n1 CHIL @I@")
        self.assertIn("more than one birth family", " ".join(self.review(body.format("birth"))["format_warnings"]))
        self.assertNotIn("birth family", " ".join(self.review(body.format("adopted"))["format_warnings"]))

    def test_reversed_range_with_two_double_years(self):
        self.assertIn("ends before", " ".join(self.date_warnings("BET 10 FEB 1700/01 AND 5 FEB 1700/01")))
        for value in ("BET 5 FEB 1700/01 AND 10 FEB 1700/01", "BET 10 DEC 1700 AND 5 FEB 1700/01", "BET 10 FEB 1700/01 AND 1700"):
            self.assertEqual(self.date_warnings(value), [], value)

    def test_long_values_stay_fast(self):
        """Q514, Q516, Q619, Q702 and Q703"""
        rows = []
        for char in ("1", "X", " ", "ok. ", "Ã¼", "Рі", "é", "А", "(", "/", "BET 1 ", "1850 "):
            text = (char * 20000)[:20000]
            rows.append(f"1 NAME {text}\n1 BIRT\n2 DATE {text}1850\n1 DEAT {text}\n2 DATE 1938 {text}\n1 FACT x\n2 TYPE {text}")
        same = [f"0 @D{i}@ INDI\n1 NAME A /Roe/\n1 BIRT\n2 DATE 3 MAY 1850" for i in range(5000)]
        self.path.write_text(self.tree("0 @I@ INDI\n" + "\n".join(rows + same)), encoding="utf-8")
        start = time.process_time()
        gedcom_check.analyze(self.path, 100)
        self.assertLess(time.process_time() - start, 4)


if __name__ == "__main__":
    unittest.main()
