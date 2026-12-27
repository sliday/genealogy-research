"""Fictional GEDCOM trees for the fourteenth review of gedcom_check."""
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


class TestGedcomCheckRound14(unittest.TestCase):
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

    def run_main(self, *args: str, code: int = 0) -> dict:
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gedcom_check.main([str(self.path), *args, "--json"]), code, out.getvalue())
        with redirect_stdout(io.StringIO()) as text:
            self.assertEqual(gedcom_check.main([str(self.path), *args]), code)
        self.text = text.getvalue()
        return json.loads(out.getvalue())

    def review(self, body: str, old: str | None = None, args: tuple[str, ...] = (), code: int = 0, version: str = "5.5.1") -> dict:
        """The first line of body is line 4 of the file."""
        tree = "0 HEAD\n1 GEDC\n2 VERS " + version + "\n{}\n0 TRLR\n"
        self.path.write_bytes(tree.format(body).encode("utf-8"))
        if old is None:
            return self.run_main(*args, code=code)
        self.baseline.write_bytes(tree.format(old).encode("utf-8"))
        return self.run_main("--baseline", str(self.baseline), *args, code=code)

    def last(self) -> str:
        return self.text.rstrip("\n").splitlines()[-1]

    @staticmethod
    def lines(items: list[str]) -> list[int]:
        return [int(item.split(":")[0].split()[1]) for item in items]

    # Privacy

    def test_an_unknown_death_place_in_twenty_more_languages(self):
        """Q1316"""
        born = "0 @I1@ INDI\n1 BIRT\n2 DATE 3 MAR 1960\n1 DEAT\n2 PLAC "
        for place in ("okänd", "Okänd ort", "ukjent", "ukendt", "onbekend", "Onbekende plaats", "ismeretlen", "necunoscut", "loc necunoscut", "neznámé", "neznámo", "nežinoma", "nezināms",
                      "teadmata", "tuntematon", "άγνωστο", "Άγνωστος", "անհայտ", "უცნობი", "לא ידוע", "غير معروف", "不明", "bilinmiyor", "nepoznato", "непознато", "невядома"):
            with self.subTest(place=place):
                self.assertEqual(self.review(born + place)["possibly_living"], ["line 7: @I1@ DEAT has an unknown date or place. Review privacy."])
        for place in ("Oslo", "Ort, Oberösterreich", "Plaats, Limburg", "Necunoscu", "Nežin", "Loc-Maria, Morbihan", "Hely, Miskolc", "ירושלים", "معروف", "不来方", "Αθήνα"):
            with self.subTest(place=place):
                found = self.review(born + place)
                self.assertEqual((found["possibly_living"], found["privacy_not_assessed"]), ([], []))

    def test_contact_data_in_citations_and_facts(self):
        """Q1330"""
        found = self.review("0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n2 SOUR Letter from Rob Hart, rob@@mail.example, 2019\n1 OCCU Teacher, ask Rob, tel. 0521 123456\n"
                            "1 DEAT Told by rob@@mail.example\n2 CAUS fever (rob@@mail.example)\n2 AGNC Hart, rob@@mail.example\n2 PLAC Mill, tel. 0521 123456\n"
                            "1 EVEN ask rob@@mail.example\n2 TYPE told by rob@@mail.example\n1 RESI rob@@mail.example\n1 FACT rob@@mail\n2 CONC .example\n1 NAME rob@@mail.example")
        self.assertEqual(self.lines(found["contact_details"]), [7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18])
        for value in ("rob", "0521"):
            self.assertNotIn(value, str(found["contact_details"]).lower())
        self.assertIn("phone", found["contact_details"][1])
        quiet = ("0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n2 PLAC Tel Aviv, 32.0853 34.7818\n2 SOUR @S1@\n1 OCCU Telefonistka, akt 1234/1920\n1 DEAT Y\n2 CAUS tyfus, akt 612 345\n"
                 "1 RESI Handy 12, Dom 345 678\n1 EVEN Telefon seit 1925\n1 OCCU Funker, Fernsprechamt 030 1914-1918\n1 FACT Номер дела 123 456 789\n0 @S1@ SOUR\n1 TITL Akta 601 234 567")
        self.assertEqual(self.review(quiet)["contact_details"], [])

    def test_family_events_known_by_a_citation_or_a_photo(self):
        """Q1306"""
        def events(marriage: str, birth: str = "\n1 BIRT\n2 DATE 1960") -> list[str]:
            return self.review(f"0 @I1@ INDI{birth}\n1 FAMS @F1@\n0 @I2@ INDI{birth}\n1 FAMS @F1@\n0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n1 MARR{marriage}\n"
                               "0 @S1@ SOUR\n1 TITL Register\n0 @M1@ OBJE\n1 FILE wedding_1985.jpg")["living_couple_events"]

        for marriage in ("\n2 SOUR @S1@\n3 PAGE 12 May 1985, Testville", "\n2 SOUR @S1@\n3 PAGE\n4 CONC 12 May 1985", "\n2 SOUR @S1@\n3 DATA\n4 TEXT Married 12 May 1985", "\n2 SOUR @S1@\n3 DATA\n4 DATE 12 MAY 1985",
                         "\n2 SOUR Certificate of 12 May 1985", "\n2 OBJE @M1@", "\n2 OBJE\n3 FILE wedding_1985.jpg", "\n2 SOUR @S1@\n3 OBJE @M1@", " Y\n2 SOUR @S1@\n3 NOTE 12 May 1985"):
            with self.subTest(marriage=marriage):
                found = events(marriage)
                self.assertEqual(len(found), 1)
                self.assertIn("MARR (line 15) with", found[0])
                self.assertIn("citation", found[0])
        for marriage in (" Y", "", "\n2 TYPE Civil", "\n2 SOUR @S1@", "\n2 SOUR @S1@\n3 QUAY 3", "\n2 SOUR @S1@\n3 PAGE", "\n2 OBJE", "\n2 SOUR @S1@\n3 PAGE unknown"):
            with self.subTest(marriage=marriage):
                self.assertEqual(events(marriage), [])
        # A couple without dates is not listed for an old record.
        self.assertEqual(events("\n2 SOUR @S1@\n3 PAGE act 14, 1820", ""), [])
        self.assertEqual(len(events("\n2 SOUR @S1@\n3 PAGE act 14, 1985", "")), 1)

    robert = "0 @I1@ INDI\n1 NAME Robert /Hart/\n1 BIRT\n2 DATE 3 MAR 1960\n"

    def named(self, new: str, old: str | None = None) -> list[str]:
        return self.review(new, old=self.robert.rstrip("\n") if old is None else old)["diff"]["redacted_names_in_text"]

    def test_old_names_in_file_names_facts_and_authors(self):
        """Q1327"""
        rest = ("0 @I9@ INDI\n1 NAME Jan /Mill/\n1 BIRT\n2 DATE 1850\n1 DEAT Told by Robert Hart\n2 DATE 1900\n2 CAUS says Robert Hart\n1 OBJE\n2 FILE photos/Robert_Hart_1985.jpg\n"
                "1 OBJE\n2 FILE photos/Hart-Robert%20old.jpg\n1 OBJE\n2 FILE photos/RobertHart1985.jpg\n1 EVEN Reported by Robert Hart\n2 TYPE Family story\n1 _INFO Told by Robert Hart\n"
                "1 FACT Robert\n2 CONC  Hart\n1 OCCU Clerk\n2 SOUR Letter of Robert Hart\n0 @S1@ SOUR\n1 TITL Letters\n1 AUTH Robert Hart\n1 PUBL Printed by Robert Hart\n"
                "1 AUTH Roberta Hartley\n1 NOTE Hart family. Robert Mill\n1 _FILE Robert_Mill_and_Hart.jpg")
        found = self.named("0 @I1@ INDI\n1 NAME Living /Hart/\n" + rest, self.robert + rest)
        self.assertEqual(self.lines(found), [10, 12, 14, 16, 18, 19, 21, 22, 25, 28, 29])
        self.assertNotIn("Robert", str(found))
        self.assertIn("line 14: @I9@ FILE still holds the old name of @I1@.", found[2])
        # Nobody is hidden here.
        self.assertEqual(self.named(self.robert + rest + "\n1 NOTE new", self.robert + rest), [])

    def test_phone_words_in_more_languages(self):
        """Q1328"""
        def contacts(text: str) -> list[str]:
            return self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n1 NOTE {text}")["contact_details"]

        for text in ("Mobil: 0171 1234567", "tlf 22 33 44 55", "móvil 612 345 678", "mo\u0301vil 612 345 678", "cellulare 347 123 4567", "WhatsApp 0171 1234567", "Mobilnummer 0171 1234567",
                     "telefoon 020 123 4567", "telefone 11 91234-5678", "celular 11 91234-5678", "GSM 0471 23 45 67", "τηλ. 210 1234567", "Τηλέφωνο: 210 1234567", "puh. 040 123 4567",
                     "Puhelin: 040 123 4567", "Teléfono: 11 4567 8901", "Móvil: 612 345 678", "Cellulare: 333 1234567", "טלפון: 03-1234567", "teléfono móvil: 612 345 678", "Handynummer 0171 1234567",
                     "tfn 08-123 45 67", "Telefonszám: 06 1 234 5678", "telemóvel 912 345 678", "Portable : 06 12 34 56 78", "tel. 0521 123456"):
            with self.subTest(text=text):
                self.assertEqual(contacts(text), ["line 7: @I1@ NOTE. A phone number seems to stand in the text. Review it before you share the tree."])
        for text in ("act 612 345", "t. 123 456", "film 1 234 567", "Mobil 1914 1918", "GSM 12 345", "Cel podróży 1 234 567", "Automobil 0171 1234567", "Telefonbuch 1925, Seite 123456", "mobil seit 12.05.1945",
                     "telefonista, legajo 123 456", "Zelle 12, Akte 123 456 789", "Teléfonos, acta 612 345"):
            with self.subTest(text=text):
                self.assertEqual(contacts(text), [])

    def test_old_names_after_any_redaction_word_or_initials(self):
        """Q1325"""
        note = "0 @I9@ INDI\n1 NAME Jan /Mill/\n1 BIRT\n2 DATE 1850\n1 DEAT Y\n1 NOTE Robert Hart sent the photo."
        for name in ("Living /Hart/", "Privat", "Privat /Hart/", "Lebend", "Hidden", "Частное", "R. /Hart/", "R /Hart/", "R. /H./", "Robert /H./", "Żyjący", "Vivant", "Privé", "Prywatna", "x", "Redacted /Hart/",
                     "Жива /Hart/", "Unknown /Hart/", "Levende /Hart/", "Z\u0307yja\u0328cy"):
            with self.subTest(name=name):
                found = self.named(f"0 @I1@ INDI\n1 NAME {name}\n{note}", self.robert + note)
                self.assertEqual([item.split(" still")[0] for item in found], ["line 11: @I9@ NOTE"])
        for name in ("Robert /Hart/", "Bob /Hart/", "Robert J. /Hart/", "Roberts /Hart/", "Robert /Harte/", "T. /Hart/"):
            with self.subTest(name=name):
                self.assertEqual(self.named(f"0 @I1@ INDI\n1 NAME {name}\n{note}", self.robert + note), [])
        # A second name as written in a source hides nobody.
        self.assertEqual(self.named(f"0 @I1@ INDI\n1 NAME R. /Hart/\n1 NAME Robert /Hart/\n{note}", self.robert + note), [])
        # The word was part of the old name.
        old = self.robert.replace("Hart", "Vivant") + note
        self.assertEqual(self.named(old.replace("Robert /", "Bob /"), old), [])
        # A hidden name is no replaced name.
        self.assertEqual(self.review(f"0 @I1@ INDI\n1 NAME Privat /Hart/\n{note}", old=self.robert + note)["diff"]["changed_names"], [])
        self.assertEqual(len(self.review(f"0 @I1@ INDI\n1 NAME Unknown /Hart/\n{note}", old=self.robert + note)["diff"]["changed_names"]), 1)

    def test_personal_web_pages_of_people_who_may_be_living(self):
        """Q1329"""
        person = "0 @I1@ INDI\n1 BIRT\n2 DATE {}\n1 RESI\n2 WWW https://www.facebook.com/rob.hart.test\n1 URL www.hart.example\n1 _URL https://hart.example\n1 PHON 1\n1 WWW"
        found = self.review(person.format(1960))["contact_details"]
        self.assertEqual(self.lines(found), [8, 9, 10, 11])
        self.assertNotIn("hart", str(found))
        self.assertIn("line 8: @I1@ WWW.", found[0])
        self.assertEqual(self.lines(self.review(person.format("1850\n1 DEAT Y"))["contact_details"]), [12])
        self.assertEqual(len(self.review(person.replace("2 DATE {}", "2 PLAC Testville"))["contact_details"]), 4)
        for body in ("0 @R1@ REPO\n1 NAME Archive\n1 WWW https://archive.example", "0 @S1@ SOUR\n1 TITL Book\n1 WWW https://archive.example",
                     "0 @I1@ INDI\n1 BIRT\n2 DATE 1960\n2 SOUR Register\n3 WWW https://archive.example"):
            with self.subTest(body=body):
                self.assertEqual(self.review(body)["contact_details"], [])

    def test_names_left_in_a_hidden_record(self):
        """Q1326"""
        def left(more: str, name: str = "Living /Hart/", old: str = "Robert /Hart/") -> list[int]:
            return self.lines(self.named(f"0 @I1@ INDI\n1 NAME {name}{more}", self.robert.replace("Robert /Hart/", old).rstrip("\n")))

        self.assertEqual(left("\n2 GIVN Robert\n2 SURN Hart\n1 NAME Bobby /Hart/\n2 TYPE aka\n1 _AKA Robert Hart\n1 NAME x /Hart/\n2 NICK Bob\n1 NAME\n2 GIVN Living"), [6, 8, 10, 12])
        self.assertEqual(left("\n2 _AKA Bobby Hart\n2 ROMN Robert Hart"), [6, 7])
        self.assertEqual(left("\n2 GIVN Robert", "R. /Hart/"), [6])
        self.assertEqual(left("\n2 GIVN Istva\u0301n", old="/Nagy/ István", name="Living /Nagy/"), [6])
        self.assertEqual(left("", "Living Robert /Hart/"), [5])
        # The surname is hidden too, so a part must not give it.
        self.assertEqual(left("\n2 SURN Hart", "Living"), [6])
        self.assertNotIn("Robert", str(self.named("0 @I1@ INDI\n1 NAME Living /Hart/\n2 GIVN Robert")))
        for more, name, old in (("", "Living /Hart/", "Robert /Hart/"), ("\n2 GIVN Living\n2 SURN Hart", "Living /Hart/", "Robert /Hart/"), ("\n2 GIVN R.", "R. /Hart/", "Robert /Hart/"),
                                ("\n2 SURN Hart", "Living /Hart/ Jr.", "Robert /Hart/ Jr."), ("\n1 _AKA Hart\n1 NAME /Hart/", "Living /Hart/", "Robert /Hart/"),
                                ("", "Living de /Souza/", "Maria de /Souza/"), ("\n1 _UID 0123AB\n1 _MARNM Hart", "Living /Hart/", "Robert /Hart/"),
                                ("\n2 GIVN Robert\n1 NAME Bobby /Hart/", "Robert /Hart/", "Robert /Hart/")):
            with self.subTest(more=more, name=name):
                self.assertEqual(left(more, name, old), [])

    def test_private_and_living_marks_of_other_programs(self):
        """Q1331"""
        def marks(body: str) -> dict:
            return self.review(f"0 @I1@ INDI\n1 NAME Rob /Hart/\n{body}")

        found = marks("1 _PRIV Y\n1 BIRT\n2 DATE 1850\n2 _PRIV Y\n1 _FLGS\n2 __PRIVATE\n2 __LIVINGROOM\n1 RESN confidential\n1 DEAT Y")["restricted_records"]
        self.assertEqual([item.split(". Ask")[0] for item in found], ["line 6: @I1@ is marked private", "line 9: @I1@ BIRT is marked private", "line 11: @I1@ is marked private", "line 13: @I1@ is marked confidential"])
        for body in ("1 _PRIV N", "1 _PRIV no", "1 _PRIV 0", "1 _FLGS\n2 __DONE", "1 _LIVING N", "1 _PRIVY Y"):
            with self.subTest(body=body):
                found = marks(body + "\n1 BIRT\n2 DATE 1850")
                self.assertEqual((found["restricted_records"], found["possibly_living"]), ([], []))
        for body, tag in (("1 _LIVING Y", "_LIVING"), ("1 _FLGS\n2 __LIVING", "__LIVING")):
            line = 6 + body.count("\n")
            for birth in ("\n1 BIRT\n2 DATE 1912", "", "\n1 BIRT\n2 DATE 1960"):
                with self.subTest(body=body, birth=birth):
                    found = marks(body + birth)
                    self.assertEqual(found["possibly_living"], [f"line {line}: @I1@ {tag} says living. Review privacy."])
                    self.assertEqual((found["privacy_not_assessed"], found["restricted_records"]), ([], []))
            # An old, dated life outweighs a stale mark. A recent one needs the review.
            self.assertEqual(marks(body + "\n1 BIRT\n2 DATE 1850\n1 DEAT\n2 DATE 1900")["possibly_living"], [])
            self.assertEqual(len(marks(body + "\n1 BIRT\n2 DATE 1960\n1 DEAT\n2 DATE 1990")["possibly_living"]), 1)

    def test_births_after_a_year_in_nordic_baltic_and_other_languages(self):
        """Q1308"""
        def listed(value: str) -> int:
            return len(self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE {value}", args=("--privacy-years", "110"))["possibly_living"])

        for value in ("efter 1910", "etter 1910", "na 1910", "1910 után", "1910. után", "după 1910", "dupa\u0306 1910", "μετά το 1910", "ΜΕΤΑ ΤΟ 1910", "pēc 1910", "pärast 1910", "från 1910", "vanaf 1910", "sonra 1910", "1910'dan sonra",
                      "nakon 1910", "след 1910", "1910 jälkeen", "jälkeen 1910", "Efter ca. 1910", "po 1910", "after abt 1910", "från 1910 (enligt modern)"):
            with self.subTest(value=value):
                self.assertEqual(listed(value), 1)
        for value in ("efteråret 1910", "från 1905 till 1910", "vanaf 1905 tot 1910", "före 1910", "voor 1910", "1910 előtt", "înainte de 1910", "πριν το 1910", "naar 1910", "NA", "1910", "fra 1905 e 1910", "следующий 1910"):
            with self.subTest(value=value):
                self.assertEqual(listed(value), 0)

    # Comparison

    def test_the_last_line_counts_the_comparison(self):
        """Q1320"""
        old = "0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n2 SOUR @S1@\n3 PAGE 4\n1 DEAT\n2 DATE 1900\n0 @S1@ SOUR\n1 TITL Register"
        self.review(old.replace("2 SOUR @S1@\n3 PAGE 4\n", ""), old=old)
        self.assertTrue(self.last().startswith("Result: 0 errors, 0 warnings. Exit code 0: No errors. Review the warnings and the lists above."), self.last())
        self.assertRegex(self.last(), r"Compared with the baseline: 1 removed fact\.")
        self.review(old + "\n0 @I2@ INDI\n1 DEAT Y", old=old)
        self.assertRegex(self.last(), r"The comparison found nothing removed or replaced\.$")
        self.review(old.replace("1900", "1901").replace("2 DATE 1850\n", "").split("\n0 @S1@")[0], old=old, code=1)
        for part in ("1 removed record", "1 removed fact", "1 replaced value"):
            self.assertIn(part, self.last())
        self.review(old.replace("0 @I1@", "0"), old=old.replace("0 @I1@", "0"), code=1)
        self.review(old)
        self.assertNotIn("baseline", self.last())
        # Records without an ID have no counterpart, so the line must not promise too much.
        unnamed = old + "\n0 NOTE Text"
        self.review(unnamed + "\n0 @I2@ INDI\n1 DEAT Y", old=unnamed)
        self.assertIn("limits of this comparison", self.last())

    def test_lost_ordinances_links_and_external_ids(self):
        """Q1315"""
        facts = ("1 BAPL\n2 DATE 1 JAN 1900\n1 CONL\n2 DATE 1 JAN 1901\n1 ENDL\n2 DATE 1 JAN 1901\n1 SLGC\n2 FAMC @F1@\n1 WWW https://x.example\n1 AFN ABC-1\n1 EXID 77\n1 ANCI @U1@")
        tree = "0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n1 DEAT Y\n{}\n1 FAMC @F1@\n0 @F1@ FAM\n1 CHIL @I1@\n{}\n0 @U1@ SUBM\n1 NAME X"
        old = tree.format(facts, "1 SLGS\n2 DATE 1 JAN 1900")
        self.assertEqual([item.split(" (")[0] for item in self.review(tree.format("1 SEX F", "1 NCHI 1"), old=old)["diff"]["removed_facts"]],
                         ["@F1@: SLGS"] + [f"@I1@: {tag}" for tag in ("AFN", "ANCI", "BAPL", "CONL", "ENDL", "EXID", "SLGC", "WWW")])
        for new in (old.replace("1 JAN 1900", "2 JAN 1900"), old.replace("EXID 77", "EXID 78"), old + "\n1 PHON 1", old.replace("1 DEAT Y", "1 DEAT Y\n1 CHAN")):
            with self.subTest(new=new[-40:]):
                self.assertEqual(self.review(new, old=old)["diff"]["removed_facts"], [])

    def test_a_respelled_name_is_no_new_uncited_fact(self):
        """Q1104"""
        def fresh(old: str, new: str) -> list[str]:
            return self.review(f"0 @I1@ INDI\n1 NAME {new}\n1 DEAT Y", old=f"0 @I1@ INDI\n1 NAME {old}\n1 DEAT Y")["diff"]["new_uncited"]

        for old, new in (("Jan /KOWALSKI/", "Jan /Kowalski/"), ("Jan  /Kowalski/", "Jan /Kowalski/"), ("Jo\u0301zef /Nowak/", "Józef /Nowak/"), ("Jan/Kowalski/", "Jan /Kowalski/"), ("ИВАН /ПЕТРОВ/", "Иван /Петров/")):
            with self.subTest(old=old):
                self.assertEqual(fresh(old, new), [])
        for old, new in (("Jan /Kowalski/", "Jan /Nowak/"), ("Jan /Kowalski/", "Jan /Kowalska/"), ("Jan /Kowalski/", "Jan Piotr /Kowalski/")):
            with self.subTest(new=new):
                self.assertEqual(len(fresh(old, new)), 1)
                self.assertIn(new, fresh(old, new)[0])

    def test_a_replaced_occupation_or_title(self):
        """Q1113"""
        def replaced(old: str, new: str) -> list[str]:
            return self.review(f"0 @I1@ INDI\n1 DEAT Y\n{new}", old=f"0 @I1@ INDI\n1 DEAT Y\n{old}")["diff"]["changed_facts"]

        found = replaced("1 OCCU kowal\n2 DATE 1890", "1 SEX M\n1 OCCU stolarz\n2 DATE 1890")
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("@I1@: OCCU "), found[0])
        self.assertIn("(baseline line 6, current line 7)", found[0])
        self.assertIn(found[0], self.text)
        for old, new, count in (("1 OCCU kowal", "1 OCCU stolarz", 1), ("1 RELI Secret one", "1 RELI Other two", 1), ("1 FACT Tall\n2 TYPE Look", "1 FACT Small\n2 TYPE Look", 1),
                                ("1 OCCU master of arts", "1 OCCU clerk of court", 1), ("1 OCCU kowal\n2 DATE 1890\n1 OCCU rolnik\n2 DATE 1900", "1 OCCU stolarz\n2 DATE 1890\n1 OCCU młynarz\n2 DATE 1900", 2),
                                ("1 OCCU kowal\n2 DATE 1890", "1 OCCU kowal, wójt\n2 DATE 1890", 0), ("1 OCCU kowal", "1 OCCU Kowal.", 0), ("1 OCCU unknown", "1 OCCU kowal", 0), ("1 OCCU kowal", "1 OCCU kowal\n1 OCCU stolarz", 0),
                                ("1 OCCU kowal\n2 DATE 1890\n1 OCCU stolarz\n2 DATE 1900", "1 OCCU stolarz\n2 DATE 1900\n1 OCCU kowal\n2 DATE 1890", 0), ("1 FACT Tall\n2 TYPE Look", "1 FACT 12\n2 TYPE Shoes", 0),
                                # Two facts that change places between their dates are two replacements. A moved date is none.
                                ("1 OCCU kowal\n2 DATE 1890\n1 OCCU stolarz\n2 DATE 1900", "1 OCCU stolarz\n2 DATE 1890\n1 OCCU kowal\n2 DATE 1900", 2),
                                ("1 OCCU kowal\n2 DATE 1890", "1 OCCU stolarz\n2 DATE 1890\n1 OCCU kowal\n2 DATE 1900", 1), ("1 OCCU kowal\n2 DATE 1890", "1 OCCU kowal\n2 DATE 1891", 0),
                                ("1 OCCU kowal", "1 OCCU stolarz\n1 OCCU kowal\n2 DATE 1900", 0), ("1 OCCU kowal\n2 DATE 1890", "1 OCCU stolarz\n2 DATE 1890\n1 OCCU kowal\n2 DATE 1890", 0),
                                ("1 OCCU мельник", "1 OCCU Мельник в селе", 0), ("1 OCCU Müller", "1 OCCU Mu\u0308ller", 0)):
            with self.subTest(old=old, new=new):
                found = replaced(old, new)
                self.assertEqual(len(found), count)
                self.assertNotIn("Secret", str(found))

    def test_lost_program_tags_are_counted_once(self):
        """Q1125"""
        def tree(more: str, job: str = "\n1 OCCU Miller", name: str = "\n1 _MARNM Berg") -> str:
            return "\n".join(f"0 @I{n}@ INDI\n1 DEAT Y{name if n == 7 else ''}{job if n == 5 else ''}{more}" for n in range(1, 21))

        old = tree("\n1 _UPD 1 JAN 2020\n1 _UID A1\n1 BIRT\n2 DATE 1850\n2 _APID 1,2::3")
        diff = self.review(tree("\n1 BIRT\n2 DATE 1850", "", ""), old=old)["diff"]
        self.assertEqual([item.split(" (")[0] for item in diff["removed_facts"][:2]], ["@I5@: OCCU", "@I7@: _MARNM"])
        self.assertEqual(len(diff["removed_facts"]), 5)
        for tag in ("_UPD", "_UID", "_APID"):
            self.assertEqual(sum(f"dropped {tag} in 20 records" in item for item in diff["removed_facts"][2:]), 1)
        self.assertEqual(diff["dropped_program_tags"], {"_APID": 20, "_UID": 20, "_UPD": 20})
        self.assertIn("2 removed facts, 3 kinds of program tags", self.last())
        # A few losses keep their lines. An edited stamp is no loss.
        few = self.review(old.replace("\n1 _UID A1", "", 2), old=old)["diff"]
        self.assertEqual(self.lines([item.split("baseline ")[1].replace(")", ":") for item in few["removed_facts"]]), [7, 14])
        self.assertEqual(few["dropped_program_tags"], {})
        self.assertEqual(self.review(old.replace("2020", "2021"), old=old)["diff"]["removed_facts"], [])

    # Review

    def test_more_sites_with_user_trees(self):
        """Q1313"""
        def cited(title: str) -> list[str]:
            return self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n2 SOUR @S2@\n0 @S2@ SOUR\n1 TITL {title}")["tree_only_facts"]

        for title in ("GEDBAS", "GEDBAS: Müller", "RootsWeb WorldConnect Project", "Genealogie Online", "Stamboom Jansen op Genealogie Online", "MyHeritage-stambomen", "Geneanet Arbres en ligne", "Rodovid", "rodovid.org", "OneGreatFamily",
                      "MyHeritage släktträd", "Árboles genealógicos de MyHeritage", "Alberi genealogici MyHeritage", "MyHeritage slektstrær", "Drzewa genealogiczne MyHeritage", "Árvores genealógicas do MyHeritage", "Geneanet, arbres généalogiques"):
            with self.subTest(title=title):
                self.assertEqual(cited(title), ["line 5: @I1@ BIRT cites only another family tree (@S2@)."])
        for title in ("Geneanet, registres paroissiaux", "Genealogie online: Ein Leitfaden für Archive", "Rodovid rodyny Shevchenko, rękopis", "One great family of Akron", "Släktträd i Uppland, bok", "Stamboom van de familie Jansen, Rijksarchief",
                      "Geneanet, livre: Les arbres de Paris", "MyHeritage, Danish census 1880", "Bibliothèque, arbre généalogique imprimé"):
            with self.subTest(title=title):
                self.assertEqual(cited(title), [])

    def test_people_linked_by_custom_associations(self):
        """Q1309"""
        people = "0 @I1@ INDI\n1 NAME Jan /Mill/\n1 FAMC @F1@\n1 BAPM\n2 DATE 1850\n2 _ASSO @I2@\n3 RELA Godparent\n2 _SHAR @I3@\n0 @F1@ FAM\n1 CHIL @I1@\n1 MARR\n2 _SHAR @I5@\n"
        found = self.review(people + "0 @I2@ INDI\n1 NAME Ola /Hart/\n0 @I3@ INDI\n1 NAME Ula /Berg/\n0 @I4@ INDI\n1 NAME Eva /Roe/\n1 _SHAR @I4@\n0 @I5@ INDI\n1 NAME Tom /Roe/")
        self.assertEqual(found["associates_only"], ["@I2@ Ola Hart", "@I3@ Ula Berg", "@I5@ Tom Roe"])
        self.assertEqual(found["unlinked_individuals"], ["@I4@ Eva Roe"])

    def test_religious_rites_and_adoption_against_a_life(self):
        """Q1312"""
        def warnings(body: str) -> list[str]:
            return self.review("0 @I1@ INDI\n1 BIRT\n2 DATE 1880\n1 DEAT\n2 DATE 1900" + body)["chronology_warnings"]

        found = warnings("".join(f"\n1 {tag}\n2 DATE {year}" for tag, year in (("BARM", 1870), ("BLES", 1870), ("ADOP", 1870), ("BASM", 1910), ("CHRA", 1920))))
        self.assertEqual([item.split(" (")[0].split(": ")[1] for item in found],
                         ["bar mitzvah before birth", "blessing before birth", "adoption before birth", "bat mitzvah after death", "adult christening after death"])
        self.assertEqual(warnings("".join(f"\n1 {tag}\n2 DATE {year}" for tag, year in (("BARM", 1893), ("BLES", 1880), ("ADOP", 1885), ("BASM", 1893), ("CHRA", 1900)))), [])

    def test_a_residence_with_only_contact_data_needs_no_citation(self):
        """Q1108"""
        def uncited(body: str) -> list[str]:
            return self.review(f"0 @I1@ INDI\n1 DEAT Y\n2 SOUR Book\n{body}")["uncited_assertions"]

        self.assertEqual(uncited("1 RESI\n2 EMAIL a@@example.org\n2 PHON 1"), [])
        self.assertEqual(self.lines(self.review("0 @I1@ INDI\n1 RESI\n2 EMAIL a@@example.org\n2 PHON 1")["contact_details"]), [6, 7])
        self.assertEqual(uncited("1 RESI\n2 WWW https://a.example\n2 RIN MH:IF1\n2 _UID A1"), [])
        for body in ("1 RESI", "1 RESI Mill\n2 EMAIL a@@example.org", "1 RESI\n2 EMAIL a@@example.org\n2 DATE 1900", "1 RESI\n2 PHON 1\n2 PLAC Mill", "1 RESI\n2 ADDR Mill\n2 PHON 1", "1 RESI\n2 _UID A1", "1 EVEN\n2 PHON 1"):
            with self.subTest(body=body):
                self.assertEqual(len(uncited(body)), 1)

    def registers(self, body: str, people: str) -> list[str]:
        (self.case / "person-register.csv").write_text("person_id,living_status\n" + people, encoding="utf-8")
        (self.case / "relationship-register.csv").write_text("relationship_id,person_a_id,relationship_type,person_b_id,status\n", encoding="utf-8")
        return self.review(body, args=("--case-dir", str(self.case)))["register_warnings"]

    def test_a_living_status_against_a_death_in_the_tree(self):
        """Q1322"""
        def warnings(status: str, death: str) -> list[str]:
            return self.registers(f"0 @I1@ INDI\n1 REFN P-0001\n1 BIRT\n2 DATE 1930\n{death}", f"P-0001,{status}\n")

        found = warnings("living", "1 DEAT\n2 DATE 5 MAY 1990")
        self.assertEqual(len(found), 1)
        for part in ("@I1@ (P-0001): living_status is 'living'", "death", "5 MAY 1990", "line 8", "review privacy", "namesake"):
            self.assertIn(part, found[0])
        for status, death, parts in (("unknown", "1 DEAT\n2 DATE 1850", ("tree gives a death", "1850", "line 8", "Write deceased")), ("", "1 DEAT Y", ("tree gives a death", "line 8", "Write deceased")),
                                     ("Living", "1 BURI\n2 DATE 1990", ("tree gives a burial", "1990", "namesake")), ("living (private)", "1 DEAT\n2 PLAC Mill", ("tree gives a death", "namesake")),
                                     ("unknown", "1 DEAT\n2 DATE (told by Rob on 5 May 1990)", ("tree gives a death",))):
            with self.subTest(status=status, death=death):
                found = warnings(status, death)
                self.assertEqual(len(found), 1)
                for part in parts:
                    self.assertIn(part, found[0])
                self.assertNotIn("Rob", found[0])
        for status, death in (("living", "1 DEAT N"), ("living", "1 DEAT living"), ("unknown", "1 DEAT\n2 PLAC unknown"), ("unknown", "1 SEX F"), ("living", "1 DEAT Y\n1 DEAT N")):
            with self.subTest(status=status, death=death):
                self.assertEqual(warnings(status, death), [f"@I1@ (P-0001): living_status is {status!r}; review privacy redaction before sharing"])
        self.assertEqual(warnings("deceased", "1 DEAT\n2 DATE 1990"), [])

    def test_a_burial_long_after_the_death(self):
        """Q1225"""
        def ages(death: str, burial: str) -> list[str]:
            return self.review(f"0 @I1@ INDI\n1 DEAT\n2 DATE {death}\n1 BURI\n2 DATE {burial}")["age_review"]

        found = ages("5 MAY 1880", "20 AUG 1889")
        self.assertEqual(len(found), 1)
        for part in ("@I1@", "DEAT line 6", "BURI line 8", "misread year", "reburial"):
            self.assertIn(part, found[0])
        self.assertEqual(len(ages("1880", "1882")), 1)
        for death, burial in (("5 MAY 1880", "8 MAY 1880"), ("5 MAY 1880", "4 JUL 1880"), ("1880", "1881"), ("1880", "1880"), ("DEC 1880", "1881"), ("5 MAY 1880", "ABT 1889"), ("5 MAY 1880", "1880"), ("5 MAY 1880", "1 MAY 1880")):
            with self.subTest(death=death, burial=burial):
                self.assertEqual(ages(death, burial), [])

    def test_separate_family_groups_are_counted(self):
        """Q803"""
        tree = ("0 @I1@ INDI\n1 NAME A /Mill/\n1 FAMS @F1@\n0 @I2@ INDI\n1 NAME B /Mill/\n1 FAMS @F1@\n0 @I3@ INDI\n1 NAME C /Mill/\n1 FAMC @F1@\n0 @I4@ INDI\n1 NAME D /Mill/\n1 FAMC @F1@\n"
                "0 @I5@ INDI\n1 NAME E /Mill/\n1 FAMC @F1@{}\n0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n1 CHIL @I3@\n1 CHIL @I4@\n1 CHIL @I5@\n"
                "0 @I6@ INDI\n1 NAME F /Berg/\n1 FAMS @F2@\n0 @I7@ INDI\n1 NAME G /Berg/\n1 FAMS @F2@{}\n0 @F2@ FAM\n1 HUSB @I6@\n1 WIFE @I7@")
        found = self.review(tree.format("", ""))
        self.assertEqual(found["family_group_count"], 2)
        self.assertEqual(len(found["separate_family_groups"]), 1)
        self.assertTrue(found["separate_family_groups"][0].startswith("line 25: @I6@ F Berg is the first of 2 people in a family group"), found["separate_family_groups"][0])
        self.assertIn("\nFamily groups: 2\n", self.text)
        self.assertIn(found["separate_family_groups"][0], self.text)
        self.assertEqual(found["unlinked_individuals"], [])
        # An unlinked person is in the list of unlinked people. A godparent joins the groups.
        for body in (tree.format("\n1 FAMS @F2@", "").replace("1 HUSB @I6@", "1 HUSB @I6@\n1 HUSB @I5@"), tree.format("", "\n1 ASSO @I1@"), tree.split("0 @I6@")[0].format("") + "0 @I8@ INDI\n1 NAME H /Roe/"):
            with self.subTest(body=body[-60:]):
                found = self.review(body, code=1 if "@I5@\n1 WIFE" in body else 0)
                self.assertEqual((found["family_group_count"], found["separate_family_groups"]), (1, []))
        self.assertEqual(self.review("0 @I1@ INDI\n1 NAME A /Mill/")["family_group_count"], 0)

    def test_the_source_list_warns_of_wrong_letters(self):
        """Q820"""
        def listed(char: str, charset: str, *args: str) -> str:
            text = f"0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR {char}\n0 @I1@ INDI\n1 BIRT\n2 SOUR @S1@\n0 @S1@ SOUR\n1 TITL Księga\n0 TRLR\n"
            self.path.write_bytes(text.encode(charset) if charset != "ascii" else text.replace("ę", "e").encode())
            with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
                self.assertEqual(gedcom_check.main([str(self.path), "--list-sources", *args]), 0)
            self.out = out.getvalue()
            return err.getvalue()

        for args in ((), ("--json",)):
            found = listed("ANSEL", "cp1250", *args)
            self.assertEqual(found.count("\n"), 1)
            self.assertIn("line 4: CHAR says ANSEL", found)
            self.assertIn("wrong letters", found)
        self.assertEqual(len(json.loads(self.out)["sources"]), 1)
        self.assertIn("not UTF-8", listed("UTF-8", "cp1250"))
        for char, charset in (("UTF-8", "utf-8"), ("ANSEL", "ascii"), ("ANSI", "utf-8"), ("UTF-8", "utf-8-sig"), ("UNICODE", "utf-16")):
            with self.subTest(char=char, charset=charset):
                self.assertEqual(listed(char, charset), "")

    # Speed

    def test_new_patterns_stay_fast_on_long_text(self):
        """Speed of the patterns of this review."""
        start = time.process_time()
        for text in ("telefon " * 3000, "mobil " * 5000, "tel" * 30_000, "whatsapp 1 " * 3000, "a" * 100_000, "1" * 30_000, "1 " * 15_000, "stamboom a " * 3000, "arbres en ligne " * 2000, "genealogie online " * 2000,
                     "från 1910 " * 3000, "fra 1 " * 5000, "Robert_" * 15_000, "aB1" * 30_000, "_" * 30_000):
            for pattern in (gedcom_check.PHONE_RE, gedcom_check.TREE_SOURCE_RE, gedcom_check.LOST_STAMP_RE):
                pattern.search(text)
            gedcom_check._last_year(text)
            gedcom_check._date_qualifier(text.upper())
            gedcom_check._phone_lines(gedcom_check.Node(1, None, "NOTE", text, 1))
        self.assertLess(time.process_time() - start, 10)

    def test_calendar_labels_that_the_audit_reads(self):
        """Q1344"""
        for label in ("stil vechi", "iulian", "παλαιό ημερολόγιο", "јулијански", "julijanski", "стар стил", "gamla stilen", "vana kalender", "vecais stils", "senasis stilius", "julián"):
            with self.subTest(label=label):
                self.assertTrue(gedcom_check.JULIAN_CALENDAR_RE.search(label))
        for label in ("", "Gregorian", "stil nou", "νέο ημερολόγιο", "нов стил", "nya stilen", "uus kalender", "nowy styl"):
            with self.subTest(label=label):
                self.assertFalse(gedcom_check.JULIAN_CALENDAR_RE.search(label))


if __name__ == "__main__":
    unittest.main()
