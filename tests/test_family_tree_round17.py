"""Offline checks for the family tree picture: privacy in the page source, broken input, marriages and relations. The people are fictional."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import date, timedelta
from unittest import mock, skipUnless

from tests.test_files_round8 import ROOT, Folder

from scripts import family_tree, gedcom_check

TODAY = date.today()
YOUNG = TODAY.year - 60
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
SECRETS = ("Zelma", "Slepenā", "Paslēptuve", "Zelmiņa", "Mežvidiņa", "piezīme", "SLEPENS")


def day(when: date) -> str:
    return f"{when.day} {MONTHS[when.month - 1]} {when.year}"


def born(when: object = YOUNG, *more: str) -> tuple[str, ...]:
    return ("1 BIRT", f"2 DATE {when}", "2 PLAC Paslēptuve", *more)


def indi(xref: str, name: str | None, *lines: str) -> str:
    return "\n".join([f"0 @{xref}@ INDI", *([] if name is None else [f"1 NAME {name}"]), *lines])


def fam(xref: str, *lines: str) -> str:
    return "\n".join([f"0 @{xref}@ FAM", *lines])


def members(husband: str = "", wife: str = "", *children: str) -> list[str]:
    links = [("HUSB", husband), ("WIFE", wife), *(("CHIL", child) for child in children)]
    return [f"1 {tag} @{xref}@" for tag, xref in links if xref]


def model(page: str) -> dict:
    return json.loads(re.search(r"^<script>const data=(.*);$", page, re.M)[1])


def words(page: str) -> str:
    """Return all that a reader of the page source can read: texts, labels and data, but no coordinates and no styles."""
    data = model(page)
    data.pop("start")
    page = re.sub(r"<style>.*?</style>|<script>.*?</script>", "", page, flags=re.S)
    return "\n".join([*re.findall(r">([^<>]+)<", page), *re.findall(r'(?:aria-label|title|placeholder)="([^"]*)"', page),
                      json.dumps(data, ensure_ascii=False)])


class TestFamilyTreeRound17(Folder):
    def draw(self, *records: str, flags: tuple = (), code: int = 0) -> str:
        """Run the tool and keep its messages. Return the page, or the error text."""
        source, target = self.root / "in.ged", self.root / "tree.html"
        source.write_text("\n".join(["0 HEAD", "1 CHAR UTF-8", *records, "0 TRLR", ""]), encoding="utf-8")
        target.unlink(missing_ok=True)
        result, self.out, self.err = self.run_tool(family_tree, source, "-o", target, *flags)
        self.assertEqual(result, code, self.err)
        self.assertNotIn("Traceback", self.err)
        if code:
            self.assertFalse(target.exists())
            self.assertRegex(self.err, r"\AError: [^\n]+\n\Z")
            return self.err
        return target.read_text(encoding="utf-8")

    def assert_hidden(self, page: str, person: int = 0) -> None:
        self.assertEqual(model(page)["people"][person], {"hidden": True, "partial": False})
        text = words(page)
        for secret in (*SECRETS, str(YOUNG)):
            self.assertNotIn(secret, text)

    def zelma(self, *lines: str) -> str:
        return indi("SLEPENS", "Zelma /Slepenā/", "2 NICK Zelmiņa", "2 _MARNM Mežvidiņa", "1 NOTE piezīme", *lines)

    # Privacy

    def test_a_doubtful_death_keeps_the_person_hidden(self):
        future = TODAY + timedelta(days=400)
        cases = [
            (), ("1 DEAT",), ("1 DEAT N",), ("1 DEAT Y", "1 DEAT N"), ("1 DEAT Y", "1 DEAT", "2 NOTE still alive"),
            ("1 DEAT", f"2 DATE {day(future)}"), ("1 DEAT", f"2 DATE BEF {future.year + 1}"), ("1 DEAT Y", f"2 DATE {day(future)}"),
            ("1 BURI", f"2 DATE {future.year + 1}"), ("1 BURI N", "2 PLAC Kapi"), ("1 BURI reserved plot", "2 PLAC Kapi"),
            ("1 DEAT", "2 DATE (living in 2020)"), ("1 DEAT", "2 DATE 2020", "3 PHRASE dzīva"), ("1 DEAT", "2 PLAC living"),
            *(("1 DEAT", f"2 PLAC {word}") for word in ("unknown", "Nieznane", "unbekannt", "неизвестно", "невідомо", "nezināms", "inconnu", "desconocido", "?", "żyje", "lebt", "vive", "private")),
            ("1 DEAT possibly", "2 DATE 1999"), ("1 DEAT died", "2 DATE 199?"), ("1 DEAT father died", "2 DATE 1999"), ("1 DEAT", "2 DATE unknown"),
            ("1 DEAT", f"2 DATE AFT {YOUNG + 20}"), ("1 DEAT", f"2 DATE FROM {YOUNG + 20}"),
            ("1 DEAT Y", "1 _LIVING Y"), ("1 DEAT Y", "1 _FLGS", "2 __LIVING"),
        ]
        for lines in cases:
            for birth in ((), born()):
                with self.subTest(lines=lines, birth=bool(birth)):
                    self.assert_hidden(self.draw(self.zelma(*birth, *lines)))

    def test_a_death_date_that_can_end_after_today_proves_no_death(self):
        year, later = TODAY.year, TODAY.year + 20
        doubtful = [f"BET 2020 AND {later}", f"FROM 2020 TO {later}", f"2020-{later}", f"2020–{later}", f"2020/{later % 100}", f"между 2020 и {later}", f"{year // 10 * 10}s", f"{year // 10}?", f"BET {year - 5} AND {year}", f"TO {year}",
                    f"BET 1 JAN {year} AND 31 DEC {year + 1}", f"ABT {year}", f"EST {later}", "BET 2020 AND", "AFT 1990", "20??", f"@#DHEBREW@ {year + 3780}", f"BET @#DHEBREW@ 5780 AND @#DHEBREW@ {year + 3780}", f"{later}0101"]
        for tag in ("DEAT", "BURI", "CREM"):
            for when in doubtful:
                for lines in ((), ("2 PLAC Rīga",)):
                    with self.subTest(tag=tag, when=when, lines=lines):
                        self.assert_hidden(self.draw(self.zelma(*born(), f"1 {tag}", f"2 DATE {when}", *lines)))
        for phrase in ("after 2010", "2010 or later", "после 2010", "nach März 2010", "from 2010", f"or {later}"):
            with self.subTest(phrase=phrase):
                self.assert_hidden(self.draw(self.zelma(*born(), "1 DEAT", "2 DATE 2010", f"3 PHRASE {phrase}")))
        for when in ("BET 1990 AND 1999", "FROM 1990 TO 1999", "1990s", "199?", "1999-2001", "1999/00", "ABT 1999", "EST 1999", f"BEF {year}", f"BET {year - 9} AND {year - 1}", "@#DHEBREW@ 5760", "BET @#DHEBREW@ 5750 AND @#DHEBREW@ 5760"):
            with self.subTest(when=when):
                self.assertEqual(model(self.draw(self.zelma(*born(), "1 DEAT", f"2 DATE {when}")))["people"][0]["surname"], "Slepenā")
        self.assert_hidden(self.draw(self.zelma(*born(), "1 DEAT Y", f"2 DATE BET 2020 AND {later}")))
        for lines in (("2 DATE AFT 1990",), ("2 DATE 1999", "3 PHRASE from the parish register")):
            with self.subTest(lines=lines):
                self.assertFalse(model(self.draw(self.zelma(*born(), "1 DEAT Y", *lines)))["people"][0]["hidden"])
        self.assertFalse(model(self.draw(self.zelma(*born(), "1 DEAT", "2 DATE 1999", "3 PHRASE from the parish register")))["people"][0]["hidden"])

    def test_a_death_date_of_this_year_counts_only_when_it_is_read_and_over(self):
        year, later = TODAY.year, TODAY + timedelta(1)
        for when in (*(later.strftime(form) for form in ("%Y-%m-%d", "%Y/%m/%d", "%d.%m.%Y", "%m/%d/%Y", "%d-%m-%Y", "%Y%m%d", "%Y %m %d", "INT %Y-%m-%d", "BEF 31.12.%Y")), f"31 декабря {year}", f"31 December {year}",
                     f"{year}-31-12", str(year), f"DEC {year}", f"{year}-12", f"12.{year}", f"{year}-00-00", f"@#DHEBREW@ 1 ELL {year + 3760}"):
            for lines in ((), ("2 PLAC Rīga",)):
                with self.subTest(when=when, lines=lines):
                    self.assert_hidden(self.draw(self.zelma(*born(), "1 DEAT", f"2 DATE {when}", *lines)))
        self.assert_hidden(self.draw(self.zelma(*born(), "1 DEAT Y", f"2 DATE {later:%Y-%m-%d}")))
        for lines in (*(("1 DEAT", f"2 DATE {when}") for when in ("2020-05-01", "01.05.2020", "12/31/2020", "2020-05", f"{TODAY:%Y-%m-%d}", f"01/01/{year}", f"1 JAN {year}", f"BEF {year}", f"INT {year}-01-01 (a stone)")), ("1 DEAT Y", f"2 DATE {year}")):
            with self.subTest(lines=lines):
                self.assertFalse(model(self.draw(self.zelma(*born(), *lines)))["people"][0]["hidden"])

    def test_a_year_of_zeros_proves_nothing_and_is_not_printed(self):
        for zero in ("0000", "00/00/0000", "0000-00-00", "1 JAN 0000", "ABT 0000", "BET 1850 AND 0000", "01/01/0001"):
            for lines in (("1 BIRT", f"2 DATE {zero}"), ("1 CHR", f"2 DATE {zero}", "1 BIRT"), *((*born(), f"1 {tag}", f"2 DATE {zero}", *place) for tag in ("DEAT", "BURI") for place in ((), ("2 PLAC Rīga",)))):
                with self.subTest(lines=lines):
                    self.assert_hidden(self.draw(self.zelma(*lines)))
            if "1850" not in zero:
                with self.subTest(zero=zero):
                    page = self.draw(self.zelma("1 BIRT", f"2 DATE {zero}", "1 CHR", "2 DATE 1850", "1 DEAT Y", f"2 DATE {zero}"))
                    self.assertEqual([model(page)["people"][0][key] for key in ("hidden", "born", "died")], [False, "", ""])
                    self.assertNotIn('class="dates"', page)

    def test_a_death_date_that_can_mean_a_day_ahead_proves_no_death(self):
        """On 5 March, 04/03/2030 is yesterday or 4 weeks ahead."""
        class Day(date):
            @classmethod
            def today(cls):
                return cls(2030, 3, 5)

        with mock.patch.object(family_tree.datetime, "date", Day):
            for text, sure in (("04/03/2030", False), ("03/04/2030", False), ("04/02/2030", False), ("02/03/2030", True), ("04/03/2029", True), ("4 MAR 2030", True), ("4 APR 2030", False)):
                with self.subTest(text):
                    death = gedcom_check.parse(f"0 @I1@ INDI\n1 DEAT Y\n2 DATE {text}\n0 TRLR\n")[0][0].children[0]
                    self.assertEqual(family_tree.confirmed(death), sure)

    def test_a_planted_link_beside_the_page_is_left_alone(self):
        victim, page = self.root / "victim.txt", self.root / "out" / "tree.html"
        victim.write_text("keep")
        page.parent.mkdir()
        (page.parent / f".{os.getpid()}-tree.html").symlink_to(victim)
        family_tree.write_page(page, "new")
        self.assertEqual((victim.read_text(), page.read_text()), ("keep", "new"))
        self.assertEqual(len(list(page.parent.iterdir())), 2)

    def test_a_grave_that_waits_for_a_person_proves_no_death(self):
        plans = ("Plot reserved for future burial", "reserved", "plot bought", "plot purchased in 2010", "future burial", "pre-paid", "Will be buried here", "Grave not yet used",
                 "место зарезервировано", "участок куплен заранее", "будущее захоронение", "купил место", "місце зарезервовано", "ділянку придбано", "майбутнє поховання", "куплене місце",
                 "miejsce zarezerwowane", "grób kupiony", "wykupione miejsce", "przyszły pochówek", "vieta rezervēta", "nopirkta kapavieta", "nākotnes apbedījums", "Grab reserviert", "Grabstelle gekauft", "künftiges Begräbnis", "vorgesehen",
                 "parcela reservada", "tumba comprada", "futuro entierro", "Compró la parcela", "emplacement réservé", "concession achetée", "future inhumation", "prévu ici", "RESERVE", "reserve")
        for note in plans:
            with self.subTest(note=note):
                self.assert_hidden(self.draw(self.zelma(*born(), "1 BURI", "2 PLAC Meža kapi", f"2 NOTE {note}")))
        for lines in (("1 CREM", "2 PLAC Rīga", "2 NOTE prepaid"), ("1 BURI", "2 PLAC Meža kapi (plot reserved)"), ("1 BURI", "2 PLAC Meža kapi", "2 TYPE reserved plot"), ("1 BURI", "2 DATE 2010", "2 PLAC Meža kapi", "2 NOTE plot bought"),
                      ("1 BURI Y", "2 PLAC Meža kapi", "2 NOTE reserved"), ("1 BURI", "2 PLAC Meža kapi", "2 NOTE Row 4", "3 CONT Plot re", "3 CONC served"), ("1 BURI", "2 PLAC Meža kapi", "2 NOTE @N1@"), ("1 BURI", "2 PLAC Meža kapi", "2 SNOTE @N2@"),
                      ("1 BURI purchased plot", "2 DATE 2010"), ("1 BURI", "2 DATE 2010", "3 PHRASE bought in 2010", "2 PLAC Meža kapi"), ("1 DEAT", "2 PLAC Rīga", "2 NOTE @N3@")):
            with self.subTest(lines=lines):
                self.assert_hidden(self.draw(self.zelma(*born(), *lines), "0 @N1@ NOTE Row 4", "1 CONT Plot reserved", "0 @N2@ SNOTE Plot reserved", "0 @N3@ NOTE still alive"))
        for lines in (("1 BURI", "2 PLAC Meža kapi", "2 NOTE Row 4, beside his wife"), ("1 BURI", "2 PLAC Pine Ridge Reservation"), ("1 BURI", "2 PLAC Meža kapi", "2 NOTE @N4@"), ("1 DEAT", "2 DATE 1999", "1 BURI", "2 PLAC Meža kapi", "2 NOTE Plot bought in 1980"),
                      ("1 DEAT Y", "2 NOTE Buried in the plot that he bought"), ("1 BURI", "2 PLAC Meža kapi", "2 SOUR @S1@", "3 PAGE Plots bought, p. 4")):
            with self.subTest(lines=lines):
                self.assertFalse(model(self.draw(self.zelma(*born(), *lines), "0 @N4@ NOTE Row 4"))["people"][0]["hidden"])
        self.assertFalse(model(self.draw(self.zelma("1 BURI", "2 DATE 1850", "2 NOTE Plot bought in 1840")))["people"][0]["hidden"])

    def test_open_words_in_a_phrase_count_like_an_open_date(self):
        for phrase in ("after 1850", "After about 1850", "1850 or later", "since 1850", "from 1850", "from March 1850", "после 1850", "після 1850", "po 1850", "nach 1850", "ab 1850", "pēc 1850", "después de 1850", "après 1850", "с 1850", "> 1850"):
            for tag in ("BIRT", "CHR"):
                with self.subTest(phrase=phrase, tag=tag):
                    self.assert_hidden(self.draw(self.zelma(f"1 {tag}", "2 DATE 1850", f"3 PHRASE {phrase}")))
        for phrase in ("before 1851", "about 1850", "in the year 1850", "from the parish register", "na podstawie aktu", "from 1840 to 1850"):
            with self.subTest(phrase=phrase):
                self.assertFalse(model(self.draw(self.zelma("1 BIRT", "2 DATE 1850", f"3 PHRASE {phrase}")))["people"][0]["hidden"])

    def test_a_date_that_can_be_recent_keeps_the_person_hidden(self):
        edge = TODAY.year - 110
        cases = [
            "AFT 1850", "FROM 1850", "1850 or later", "1850+", "after 1850", "after about 1850", "since 1850", "po 1850", "nach 1850", "после 1850", "після 1850", "pēc 1850",
            "después de 1850", "après 1850", "depuis 1850", "195x", "195-", "ABT 195", "1850?", "185?", "BET 1850 AND 1950", "INT 1850 (perhaps 1950)", "1890-1950",
            "@#DHEBREW@ 13 CSH 5711", "@#DISLAMIC@ 1370", "@#DUNKNOWN@ 1370", "1370 AH", "HEBREW 5711", "١٣٧٠", "1 1370/1950", "19500512", "12051850", "1", "XIX",
            f"{edge // 10 * 10}S", f"{edge // 10 * 10}s", f"{edge // 10 * 10}-ые", "1900s", "1900-99", f"{edge}", f"31 DEC {edge}", f"{edge - 1}/{edge % 100:02}",
        ]
        for when in cases:
            with self.subTest(when=when):
                self.assert_hidden(self.draw(self.zelma(*born(when))))
        for lines in (born(1850, *born()), born(1850, "1 CHR", f"2 DATE {YOUNG}"), born(1850, "1 _LIVING Y"),
                      ("1 BIRT", "2 DATE 1850", "3 PHRASE or 1950")):
            with self.subTest(lines=lines):
                self.assert_hidden(self.draw(self.zelma(*lines)))

    def test_an_old_birth_or_a_sure_death_shows_the_person(self):
        old = ["1850", "ABT 1850", "BEF 1850", "BET 1840 AND 1850", "12 MAR 1850", "1850/51", "1850-60", "FROM 1840 TO 1850", "@#DJULIAN@ 1 MAR 1850", "ok. 1850", "1850s", "12 мая 1850"]
        cases = [born(when) for when in old] + [("1 CHR", "2 DATE 1850"), born(1850, "1 DEAT N"), born(1850, "1 DEAT Y", "1 _LIVING Y"), born(1850, "1 _LIVING N")] + [
            born(YOUNG, *lines) for lines in (
                ("1 DEAT Y",), ("1 DEAT", "2 DATE 1999"), ("1 DEAT", "2 DATE BEF 1999"), ("1 DEAT", "2 DATE BET 1990 AND 1999"), ("1 DEAT", "2 PLAC Rīga"),
                ("1 DEAT", "2 PLAC Living Springs"), ("1 BURI", "2 DATE 1999"), ("1 BURI", "2 PLAC Meža kapi"), ("1 CREM", "2 DATE 1999"), ("1 BURI Meža kapi", "2 DATE 1999"),
                ("1 DEAT", f"2 DATE {day(TODAY)}"), ("1 DEAT killed in action", "2 DATE 1999"), ("1 DEAT Died", "2 DATE 1999"), ("1 DEAT Y", "1 BURI N"))]
        for lines in cases:
            with self.subTest(lines=lines):
                self.assertEqual(model(self.draw(self.zelma(*lines)))["people"][0]["surname"], "Slepenā")

    def test_a_person_without_dates_is_hidden_as_gedcom_check_asks(self):
        for lines in (members("SLEPENS", "", "C"), members("M", "SLEPENS", "D"), members("D", "", "SLEPENS")):
            page = self.draw(self.zelma(), indi("C", "Berta /Kalna/", *born(1850)), indi("M", "Miks /Kalns/", *born(1850)),
                             indi("D", "Dana /Kalna/", *born(1880), "1 DEAT", "2 DATE 1890"), fam("F", *lines))
            self.assertEqual(model(page)["people"][0], {"hidden": True, "partial": False})
            self.assertNotIn("Zelma", page)

    def test_a_restricted_record_stays_hidden_even_with_show_living(self):
        for mark in (("1 RESN confidential",), ("1 RESN PRIVACY",), ("1 RESN CONFIDENTIAL, LOCKED",), ("1 _PRIV Y",), ("1 _PRIVATE",), ("1 _FLGS", "2 __PRIVATE")):
            for flags in ((), ("--show-living",)):
                with self.subTest(mark=mark, flags=flags):
                    self.assert_hidden(self.draw(self.zelma(*born(1850), "1 DEAT Y", *mark), flags=flags))
        for mark in ("1 RESN locked", "1 _PRIV N"):
            with self.subTest(mark=mark):
                self.assertFalse(model(self.draw(self.zelma(*born(1850), mark)))["people"][0]["hidden"])

    def test_a_restricted_event_leaves_its_date_and_place_out(self):
        page = self.draw(indi("A", "Anna /Kalna/", *born(1851, "2 RESN confidential"), "1 DEAT", "2 DATE 1888", "2 RESN privacy", "1 CHR", "2 DATE 1852"),
                         indi("B", "Berts /Kalns/", *born(1853)), fam("F", *members("B", "A"), "1 MARR", "2 DATE 1877", "2 RESN privacy"))
        self.assertEqual(model(page)["people"][0]["given"], "Anna")
        for value in ("1851", "1888", "1877"):
            self.assertNotIn(value, words(page))

    def test_the_marriage_of_a_hidden_person_tells_no_date_place_or_divorce(self):
        page = self.draw(indi("A", "Aldis /Kalns/", *born(1961), "1 DEAT Y", "1 FAMS @F@"), self.zelma(*born(), "1 SEX F", "1 FAMS @F@"),
                         indi("C", "Celma /Slepenā/", *born(YOUNG + 20), "1 SEX F", "1 FAMC @F@", "2 PEDI adopted", "2 STAT challenged"),
                         fam("F", *members("A", "SLEPENS", "C"), "1 MARR", "2 DATE 1987", "2 PLAC Paslēptuve", "1 DIV", "2 DATE 1993", "1 NOTE piezīme"))
        data, text = model(page), words(page)
        self.assertEqual([p["hidden"] for p in data["people"]], [False, True, True])
        family = data["families"][0]
        self.assertEqual((family["kind"], family["wed"], family["end"], family["children"]), ("Married", "", "", {"2": ""}))
        body = re.sub(r"<script>.*?</script>", "", page, flags=re.S)
        for secret in ("1987", "1993", "Zelma", "Celma", "Slepenā", "piezīme"):
            self.assertNotIn(secret, text)
        for sign in ("Divorced", "Adopted", "Disputed", "adopted", 'class="cut"'):
            self.assertNotIn(sign, re.sub(r"<style>.*?</style>", "", body, flags=re.S))

    def test_the_order_of_a_hidden_couple_does_not_tell_who_is_the_husband(self):
        couple = [self.zelma(*born()), indi("B", "Boriss /Kalns/", *born())]
        pages = [self.draw(*couple, fam("F", *members(*pair))) for pair in (("SLEPENS", "B"), ("B", "SLEPENS"))]
        self.assertEqual(*pages)

    def test_a_restricted_family_tells_no_date_or_divorce(self):
        page = self.draw(indi("A", "Aldis /Kalns/", *born(1851)), indi("B", "Berta /Kalna/", *born(1852)),
                         fam("F", *members("A", "B"), "1 RESN confidential", "1 MARR", "2 DATE 1877", "1 DIV", "2 DATE 1883"))
        self.assertEqual({key: model(page)["families"][0][key] for key in ("kind", "wed", "end")}, {"kind": "Married", "wed": "", "end": ""})

    def test_show_living_says_so_on_the_page(self):
        for lang, texts in family_tree.LANGUAGES.items():
            with self.subTest(lang=lang):
                shown = self.draw(self.zelma(*born()), indi("B", "Berta /Kalna/", *born(1852)), flags=("--show-living", "--lang", lang))
                self.assertEqual(model(shown)["people"][0]["given"], "Zelma")
                note = re.escape(texts["living"])
                self.assertRegex(shown, f'<div id="living">{note}</div>')
                self.assertRegex(re.search(r"<svg .*?id=\"plate\".*?</svg>\n", shown, re.S)[0], f">{note}</text>")
                self.assertIn("living people shown", self.out)
        alone = self.draw(self.zelma(*born()), flags=("--show-living",))
        self.assertIn(">Living people are shown</text>", alone)
        plain = self.draw(self.zelma(*born()))
        self.assertNotIn('<div id="living">', plain)
        self.assertNotIn(">Living people are shown</text>", plain)
        self.assertNotIn("living people shown", self.out)

    def test_the_page_holds_no_record_id_and_no_file_name(self):
        page = self.draw(indi("SLEPENS", "Anna /Kalna/", *born(1851)), indi("SLEPENS2", "Berts /Kalns/", *born()), fam("SLEPENS3", *members("SLEPENS2", "SLEPENS")))
        for value in ("SLEPENS", "in.ged", str(self.root)):
            self.assertNotIn(value, page)

    # Input

    def test_a_loop_names_the_people_and_the_families(self):
        message = self.draw(*(indi(ref, name, "1 DEAT", "2 DATE 1900") for ref, name in (("A", "Aldis /Kalns/"), ("B", "Berta /Kalna/"), ("C", "Celma /Kalna/"), ("D", "Dana /Kalna/"))),
                            fam("F1", *members("A", "", "B")), fam("F2", *members("", "B", "A", "C")), fam("F3", *members("", "C", "D")), code=2)
        self.assertIn("@A@ is their own ancestor", message)
        self.assertIn("@A@ is a parent of @B@ in @F1@, @B@ is a parent of @A@ in @F2@", message)
        for value in ("@C@", "@D@", "@F3@", "Aldis", "Berta"):
            self.assertNotIn(value, message)
        self.assertIn("@A@ is a parent of @A@ in @F1@", self.draw(indi("A", "Aldis /Kalns/", "1 DEAT", "2 DATE 1900"), fam("F1", *members("A", "", "A")), code=2))
        ring = [indi(f"I{n}", "Ivars /Kalns/", "1 DEAT", "2 DATE 1900") for n in range(300)] + [fam(f"F{n}", *members(f"I{n}", "", f"I{(n + 1) % 300}")) for n in range(300)]
        message = self.draw(*ring, code=2)
        self.assertLess(len(message), 700)
        self.assertRegex(message, r"and \d+ more links")

    def test_a_loop_through_a_foster_link_gives_a_page_without_this_link(self):
        aldis, ilze = indi("A", "Aldis /Kalns/", *born(1850), "1 SEX M"), indi("I", "Ilze /Kalna/", *born(1880))
        for lines, link in ((("1 FAMC @F2@", "2 PEDI foster"), ()), (("1 FAMC @F2@", "2 PEDI adopted"), ()), (("1 FAMC @F2@", "2 PEDI step", "2 STAT challenged"), ()), (("1 FAMC @F2@", "1 ADOP", "2 FAMC @F2@"), ()),
                            (("1 ADOP", "2 FAMC @F2@"), None), ((), ("2 _FREL Foster",)), (("1 FAMC @F2@", "1 ADOP", "2 FAMC @F2@", "2 RESN privacy"), ())):
            with self.subTest(lines=lines, link=link):
                child = [] if link is None else ["1 CHIL @A@", *link]
                page = self.draw("\n".join([aldis, *lines]), ilze, fam("F1", *members("A", "", "I")), fam("F2", *members("I"), *child))
                self.assertEqual([family["children"] for family in model(page)["families"]], [{"1": ""}, {}])
                self.assertRegex(self.out, r"cm, 1 foster, adoptive or step link left out because it makes a loop: @A@ in @F2@\.\s*$")
        # Two foster links make the loop: one of them stays.
        page = self.draw(aldis + "\n1 FAMC @F2@\n2 PEDI foster", ilze + "\n1 FAMC @F1@\n2 PEDI foster", fam("F1", *members("A")), fam("F2", *members("I")))
        self.assertEqual(sorted(len(family["children"]) for family in model(page)["families"]), [0, 1])
        self.assertIn(", 1 foster, adoptive or step link left out", self.out)
        # A foster link that makes no loop stays, and a loop of birth links stays an error.
        page = self.draw(aldis + "\n1 FAMC @F2@\n2 PEDI foster\n1 FAMC @F3@\n2 PEDI foster", ilze, indi("G", "Gusts /Liepa/", *born(1815)), fam("F1", *members("A", "", "I")), fam("F2", *members("I")), fam("F3", *members("G")))
        self.assertEqual([family["children"] for family in model(page)["families"]], [{"1": ""}, {}, {"0": "Foster"}])
        message = self.draw(aldis + "\n1 FAMC @F2@", ilze + "\n1 FAMC @F3@\n2 PEDI foster", fam("F1", *members("A", "", "I")), fam("F2", *members("I")), fam("F3", *members("A")), code=2)
        self.assertRegex(message, r"@A@ is a parent of @I@ in @F1@, @I@ is a parent of @A@ in @F2@\. Correct")
        # Only the stepmother makes the loop. The father stays the father.
        page = self.draw(aldis, ilze, indi("G", "Gusts /Kalns/", *born(1815), "1 SEX M"), fam("F1", *members("A", "", "I")), fam("F2", *members("G", "I", "A"), "2 _FREL Natural", "2 _MREL Step"))
        families = model(page)["families"]
        self.assertEqual([(family["parents"], family["children"]) for family in families], [([0], {"1": ""}), ([2, 1], {}), ([2], {"0": ""})])
        # The page and the message do not tell what the link of a hidden person was.
        old = [indi("K", "Klāvs /Kalns/", *born(1850)), fam("F2", *members("K"))]
        hidden = self.draw(self.zelma(*born(), "1 FAMC @F2@", "2 PEDI foster"), *old, fam("F1", *members("SLEPENS", "", "K")))
        self.assertEqual(hidden, self.draw(self.zelma(*born()), *old, fam("F1", *members("SLEPENS", "", "K"))))
        self.draw(self.zelma(*born(), "1 FAMC @F2@", "2 PEDI foster"), *old, fam("F1", *members("SLEPENS", "", "K")))
        self.assertRegex(self.out, r"1 foster, adoptive or step link left out because it makes a loop\.\s*$")

    def test_a_text_that_goes_on_in_the_next_lines_is_whole(self):
        otto = indi("O", "Otto /Lind", "2 CONC berg/", "1 BIRT", "2 DATE 18", "3 CONC 50", "2 PLAC Rī", "3 CONC ga, Vid", "3 CONC zeme", "1 DEAT", "2 DATE BET 1901", "3 CONC  AND 1902")
        page = self.draw(otto)
        person = model(page)["people"][0]
        self.assertEqual([person[key] for key in ("given", "surname", "born", "died", "place")], ["Otto", "Lindberg", "1850", "1901–1902", "Rīga, Vidzeme"])
        self.assertIn("Lindberg", re.search(r"<title>(.*?)</title>", page)[1])
        for lines in (("Otto", "2 CONT /Lindberg/"), ("Ot", "2 CONC to /Lind", "2 GIVN Other", "2 CONC berg/"), ("", "2 GIVN Ot", "3 CONC to", "2 SURN Lind", "3 CONC berg")):
            with self.subTest(lines=lines):
                person = model(self.draw(indi("O", *lines, *born(1850))))["people"][0]
                self.assertEqual((person["given"], person["surname"]), ("Otto", "Lindberg"))
        # The rest of a line can hold the word that keeps a person hidden.
        for lines in (("1 BIRT", "2 DATE 1850", "3 PHRASE aft", "4 CONC er 1850"), (*born(), "1 DEAT", "2 DATE BET 2020 AND", f"3 CONC  {TODAY.year + 20}"), (*born(1850), "1 RESN", "2 CONC confidential"),
                      (*born(), "1 DEAT", "2 PLAC still li", "3 CONC ving"), (*born(), "1 BURI", "2 PLAC Meža kapi", "3 CONC  (reserved)")):
            with self.subTest(lines=lines):
                self.assert_hidden(self.draw(self.zelma(*lines)))
        self.draw(indi("S", "Zel", "2 CONC ma /Slep", "2 CONC enā/", *born()), flags=("--title", "Zelma Slepenā"))
        self.assertIn("the title names the person at line 3, whom the picture hides", self.err)

    def test_wrong_paths_get_one_clear_sentence(self):
        source = self.root / "in.ged"
        source.write_text("0 HEAD\n" + indi("A", "Anna /Kalna/", *born(1851)) + "\n0 TRLR\n", encoding="utf-8")
        before = source.read_bytes()
        (self.root / "folder.html").mkdir()
        (self.root / "mine.html").write_text("<p>My own page</p>", encoding="utf-8")
        os.link(source, self.root / "linked.html")
        cases = [
            ((self.root / "none.ged", "-o", self.root / "a.html"), f"Error: file not found: {self.root / 'none.ged'}\n"),
            ((self.root, "-o", self.root / "a.html"), f"Error: this is a folder: {self.root}. Name a GEDCOM file\n"),
            ((source, "-o", source), "Error: the GEDCOM file and the output page must be different files.\n"),
            ((source, "-o", self.root / "linked.html"), "Error: the GEDCOM file and the output page must be different files.\n"),
            ((source, "-o", self.root / "folder.html"), f"Error: the output path is a folder: {self.root / 'folder.html'}. Name an HTML file, such as {self.root / 'folder.html' / 'tree.html'}\n"),
            ((source, "-o", self.root / "tree"), f"Error: the output file must end in .html: {self.root / 'tree'}. Use a name such as tree.html\n"),
            ((source, "-o", self.root / "mine.html"), f"Error: another program made the existing page {self.root / 'mine.html'}. Use --output with another name, or move that file\n"),
            ((source, "-o", source / "a.html"), None),
        ]
        for args, message in cases:
            with self.subTest(args=args):
                code, out, err = self.run_tool(family_tree, *args)
                self.assertEqual((code, out), (2, ""))
                self.assertRegex(err, r"\AError: [^\n]+\n\Z")
                self.assertNotIn("Errno", err)
                if message:
                    self.assertEqual(err, message)
        self.assertEqual(source.read_bytes(), before)
        self.assertEqual((self.root / "mine.html").read_text(encoding="utf-8"), "<p>My own page</p>")

    def test_a_new_run_replaces_its_own_page(self):
        first = self.draw(indi("A", "Anna /Kalna/", *born(1851)))
        source, target = self.root / "in.ged", self.root / "new folder" / "tree.html"
        self.assertEqual(self.run_tool(family_tree, source, "-o", target)[0], 0)
        self.assertEqual(target.read_text(encoding="utf-8"), first)
        self.assertEqual(self.run_tool(family_tree, source, "-o", target, "--title", "Kalnu dzimta")[0], 0)
        self.assertIn("<title>Kalnu dzimta</title>", target.read_text(encoding="utf-8"))
        self.assertEqual([p.name for p in target.parent.iterdir()], ["tree.html"])
        target.write_text("", encoding="utf-8")
        self.assertEqual(self.run_tool(family_tree, source, "-o", target)[0], 0)

    def test_hostile_names_stay_text(self):
        hostile = '</script><script>alert(1)</script>"\'&amp;<img src=x onerror=alert(2)>{{search}}@@TITLE@@\u2028]]>'
        page = self.draw(indi("A", "", f"2 GIVN {hostile}", f"2 SURN {hostile}", "1 BIRT", "2 DATE 1851", f"2 PLAC {hostile}"), indi("B", f"x /{hostile}/", *born(1852)),
                         flags=("--title", hostile))
        self.assertEqual(model(page)["people"][0]["given"], hostile)
        self.assertEqual(page.count("<script"), 1)
        self.assertEqual(page.count("</script>"), 1)
        self.assertNotIn("<img", page)
        self.assertNotIn(family_tree.T["search"] + "@@TITLE@@", page)

    def test_odd_records_still_give_a_page(self):
        parents = [indi("A", "Aldis /Kalns/", *born(1851)), indi("B", "Berta /Kalna/", *born(1852))]
        cases = {
            "no name": [indi("A", None, *born(1851))], "empty name": [indi("A", "", *born(1851))], "slashes": [indi("A", "//", *born(1851))],
            "surname only": [indi("A", "/Kalns/", *born(1851))], "long name": [indi("A", "Ā" * 5000 + " /" + "Kalns " * 900 + "/", *born(1851))],
            "right to left": [indi("A", "משה /כהן/", *born(1851))], "marks only": [indi("A", "\u0301\u200f /\u202e/", *born(1851))],
            "two husbands": [*parents, fam("F", "1 HUSB @A@", "1 HUSB @B@", "1 MARR Y")],
            "one partner twice": [*parents, fam("F", "1 HUSB @A@", "1 WIFE @A@", "1 CHIL @B@")],
            "twins without sex": [*parents, *(indi(x, "Dvīnis /Kalns/", "1 BIRT", "2 DATE 3 MAY 1880") for x in "CD"), fam("F", *members("A", "B", "C", "D"))],
            "child of two families": [*parents, indi("C", "Celma /Kalna/", *born(1880), "1 FAMC @F@", "1 FAMC @G@", "2 PEDI adopted"),
                                      indi("D", "Dana /Kalna/", *born(1853)), fam("F", *members("A", "B", "C")), fam("G", *members("", "D", "C"))],
            "cousins marry": [*parents, *(indi(x, f"{x} /Kalns/", *born(1880 + 30 * (x in "EF"))) for x in "CDEFG"), fam("F1", *members("A", "B", "C", "D")),
                              fam("F2", *members("C", "", "E")), fam("F3", *members("", "D", "F")), fam("F4", *members("E", "F", "G"))],
            "child listed twice": [*parents, fam("F", *members("A", "", "B", "B"))], "empty family": [*parents, fam("F")],
        }
        for name, records in cases.items():
            with self.subTest(name=name):
                page = self.draw(*records)
                self.assertEqual(len(model(page)["people"]), sum(r.count(" INDI") for r in records))
        for tags in (["HUSB", "WIFE", "WIFE"], ["HUSB", "HUSB", "HUSB"]):
            with self.subTest(tags=tags):
                people = [indi(x, f"{x} /Kalns/", *born(1851)) for x in "ABC"]
                message = self.draw(*people, fam("F", *(f"1 {tag} @{x}@" for tag, x in zip(tags, "ABC"))), code=2)
                self.assertIn("@F@", message)
        self.assertIn("@A@", self.draw(*parents, indi("A", "Cits /Kalns/", *born(1851)), code=2))
        self.assertIn("no people", self.draw(code=2))
        self.assertIn("gedcom_check.py", self.draw(*parents, "text from a broken note", code=2))
        self.draw(*parents, fam("F", *members("A", "NONE", "B")))
        self.assertIn("unresolved", self.out)

    def test_a_long_name_is_cut_on_the_card_and_full_in_the_data(self):
        name = "Aleksandrs" * 30
        page = self.draw(indi("A", f"{name} /Kalns/", *born(1851)))
        self.assertEqual(model(page)["people"][0]["given"], name)
        card = re.search(r">(Aleks[^<]*)</text>", page)[1]
        self.assertTrue(card.endswith("…"))
        self.assertLess(len(card), 100)

    def test_a_part_of_a_tree_keeps_its_lines_clear_of_the_cards(self):
        # Two families of a parent outside the part gave one more line in a row with no room for it.
        people = [indi(x, f"{x} /Kalns/", *born(year)) for x, year in (("A", 1800), ("B", 1825), ("D", 1826), ("E", 1850), ("G", 1851))]
        families = [fam("F1", *members("A", "", "B")), fam("F2", *members("B", "", "G")), fam("F3", *members("D", "", "E")), fam("F4", *members("D", "", "G"))]
        for focus in "ABDEG":
            for depth in "0123":
                with self.subTest(focus=focus, depth=depth):
                    self.draw(*people, *families, flags=("--focus", focus, "--generations", depth))

    def test_other_encodings(self):
        source, target = self.root / "in.ged", self.root / "tree.html"
        text = "\n".join(["0 HEAD", "1 CHAR {}", indi("A", "Žanis /Bērziņš/", *born(1851)), "0 TRLR", ""])
        source.write_bytes(text.format("UNICODE").encode("utf-16"))
        self.assertEqual(self.run_tool(family_tree, source, "-o", target)[0::2], (0, ""))
        self.assertIn("Bērziņš", target.read_text(encoding="utf-8"))
        source.write_bytes(text.format("UNICODE").encode("utf-16")[:-1])
        self.assertEqual(self.run_tool(family_tree, source, "-o", target)[0], 2)
        source.write_bytes("0 HEAD\n1 CHAR ANSEL\n0 @A@ INDI\n1 NAME J\u00e8urgen /Kalns/\n1 DEAT Y\n0 TRLR\n".encode("latin-1"))
        code, _, err = self.run_tool(family_tree, source, "-o", target)
        self.assertEqual(code, 0)
        self.assertRegex(err, r"\ANote: .*letters.*UTF-8.*\n\Z")

    def test_options(self):
        family = [indi("A", "Aldis /Kalns/", *born(1851)), indi("B", "Berta /Kalna/", *born(1880)), indi("C", "Celma /Kalna/", *born(1900)),
                  indi("D", "Dana /Kalna/", *born(1910)), fam("F1", *members("A", "", "B")), fam("F2", *members("", "B", "C")), fam("F3", *members("", "C", "D"))]
        page = self.draw(*family, flags=("--focus", "A", "--generations", "1", "--paper", "A3", "--lang", "ru", "--title", "Калнс & <Ко>"))
        self.assertEqual([p["given"] for p in model(page)["people"]], ["Aldis", "Berta"])
        self.assertEqual(model(page)["focus"], 0)
        self.assertIn("2 people and 4 links outside", self.out)
        self.assertIn('<html lang="ru">', page)
        self.assertIn("<title>Калнс &amp; &lt;Ко&gt;</title>", page)
        self.assertRegex(page, r"@page\{size:(?:297\.00mm 420\.00mm|420\.00mm 297\.00mm)")
        self.assertIn("@NONE@", self.draw(*family, flags=("--focus", "@NONE@"), code=2))

    def test_too_many_people_stop_with_advice(self):
        crowd = [indi(f"I{n}", "Ivars /Kalns/") for n in range(5001)]
        self.assertIn("--focus @ID@ --generations", self.draw(*crowd, code=2))
        self.assertEqual(len(model(self.draw(*crowd, flags=("--focus", "@I7@", "--generations", "2")))["people"]), 1)

    # Dates

    def card(self, date: str, *flags: str) -> tuple[str, str]:
        """Return the dates on the card and in the panel for a dead person with this birth date."""
        page = self.draw(indi("C", "Celma /Kalna/", "1 BIRT", f"2 DATE {date}", "1 DEAT Y"), flags=flags)
        return " ".join(re.findall(r'class="dates"[^>]*>([^<]*)<', page)), model(page)["people"][0]["born"]

    def test_a_year_that_is_not_exact_keeps_a_word_for_it(self):
        for date, wanted in (("FROM 1850", "from 1850"), ("TO 1850", "to 1850"), ("BEF 1850", "bef. 1850"), ("AFT 1850", "aft. 1850"), ("BET 1850 AND 1860", "1850–1860"), ("BEF @#DJULIAN@ 1 MAY 1850", "bef. 1850"),
                             ("@#DJULIAN@ BEF 1850", "bef. 1850"), ("before 1850", "bef. 1850"), ("После 1850", "aft. 1850"), ("since 1850", "aft. 1850"), ("с 1850", "from 1850"), ("> 1850", "aft. 1850"), ("not later than 1850", "to 1850"),
                             ("(about 1850)", "c. 1850"), ("1850?", "c. 1850"), ("1850s", "c. 1850"), ("INT 1850 (told after 1912)", "int. 1850"), ("12 MAR 1850", "1850"), ("1850/60", "1850"), ("@#DGREGORIAN@ 1850", "1850")):
            with self.subTest(date=date):
                self.assertEqual(self.card(date), ("b. " + wanted, wanted))
        self.assertEqual(self.card("FROM 1850", "--lang", "lv")[1], "no 1850")

    def test_a_year_with_two_numbers_keeps_both(self):
        for date, wanted in (("12 FEB 1731/32", "1731/32"), ("1731/2", "1731/2"), ("ABT 1699/00", "c. 1699/00"), ("BET 1731/32 AND 2 FEB 1739/40", "1731/32–1739/40"), ("@#DJULIAN@ 12 FEB 1731/32", "1731/32")):
            with self.subTest(date=date):
                self.assertEqual(self.card(date), ("b. " + wanted, wanted))

    def test_a_year_of_another_calendar_is_named_and_stays_off_the_card(self):
        for date, wanted in (("@#DHEBREW@ 1 TSH 5700", "5700 (Hebrew calendar)"), ("HEBREW 1 TSH 5700", "5700 (Hebrew calendar)"), ("BEF @#DHEBREW@ 5700", "bef. 5700 (Hebrew calendar)"), ("BET @#DHEBREW@ 5600 AND @#DHEBREW@ 5610", "5600–5610 (Hebrew calendar)"),
                             ("@#DFRENCH R@ 11 NIVO 6", "6 (French Republican calendar)"), ("FRENCH_R 12", "12 (French Republican calendar)"), ("TO @#DFRENCH R@ 1 VEND 12", "to 12 (French Republican calendar)"),
                             ("@#DFRENCH R@ 1 VEND", ""), ("@#DHEBREW@ TSH", ""), ("@#DISLAMIC@ 1300", ""), ("BET @#DHEBREW@ 5700 AND @#DGREGORIAN@ 1940", "")):
            with self.subTest(date=date):
                self.assertEqual(self.card(date), ("", wanted))
        for lang in family_tree.LANGUAGES:
            self.assertRegex(self.card("@#DHEBREW@ 5700", "--lang", lang)[1], r"^5700 \([^()]*\w{5}[^()]*\)$")
        # The number counts in no range of years, and in no order of marriages.
        page = self.draw(indi("A", "Aldis /Kalns/", "1 BIRT", "2 DATE @#DHEBREW@ 5610", "1 DEAT Y"), *(indi(x, f"{x}da /Kalna/", *born(year)) for x, year in (("B", 1851), ("D", 1852), ("K", 1880))),
                         fam("F1", *members("A", "B", "K"), "1 MARR", "2 DATE @#DHEBREW@ 5639"), fam("F2", *members("A", "D"), "1 MARR", "2 DATE 1895"))
        self.assertEqual([family["numbers"]["0"] for family in model(page)["families"]], [1, 2])
        self.assertEqual([family["wed"] for family in model(page)["families"]], ["5639 (Hebrew calendar)", "1895"])
        self.assertNotRegex(re.sub(r"<script>.*?</script>", "", page, flags=re.S), r">[^<]*56[13]\d")
        page = self.draw(self.zelma("1 BIRT", "2 DATE @#DHEBREW@ 1 TSH 5750"))
        self.assert_hidden(page)
        self.assertNotIn("5750", words(page))

    # Marriages and relations

    MARRIAGES = [
        indi("H", "Kārlis /Kalns/", *born(1838), "1 SEX M"),
        *(indi(f"W{n}", f"Sieva{n} /Kalna/", *born(1840 + n), "1 SEX F") for n in (1, 2, 3)),
        *(indi(f"K{n}{side}", f"Bērns{n}{side} /Kalns/", *born(1860 + 5 * n), f"1 SEX {sex}") for n in (1, 2, 3) for side, sex in (("a", "M"), ("b", "F"))),
        indi("X", "Pameita /Liepa/", *born(1866), "1 SEX F"), indi("Y", "Tēvs /Liepa/", *born(1839), "1 SEX M"),
        # The file gives the last marriage first.
        fam("F3", *members("H", "W3", "K3a", "K3b"), "1 MARR", "2 DATE 1874"), fam("F1", *members("H", "W1", "K1a", "K1b"), "1 MARR", "2 DATE 4 MAR 1864"),
        fam("F2", *members("H", "W2", "K2a", "K2b"), "1 MARR", "2 DATE 5 MAY 1868"), fam("G", *members("Y", "W2", "X"), "1 MARR", "2 DATE 1865"),
    ]

    def test_marriages_are_numbered_in_time_order_with_their_children(self):
        page = self.draw(*self.MARRIAGES)
        data = model(page)
        self.assertEqual([family["numbers"].get("0") for family in data["families"]], [3, 1, 2, None])
        self.assertEqual([family["wed"] for family in data["families"]], ["1874", "1864", "1868", "1865"])
        self.assertEqual(data["families"][3]["numbers"], {"2": 1})
        self.assertEqual(data["families"][2]["numbers"], {"0": 2, "2": 2})
        inks = [family["ink"] for family in data["families"][:3]]
        self.assertEqual(len(set(inks)), 3)
        ties = dict(re.findall(r'<g class="tie" data-f="(\d+)" [^>]*>(.*?)</g>(?=<g )', page, re.S))
        for f, family in enumerate(data["families"]):
            piece = page[page.index(f'<g class="tie" data-f="{f}"'):]
            piece = piece[:min(i for i in (piece.find('<g class="tie"', 5), piece.find('class="union"')) if i > 0)]
            self.assertEqual(set(re.findall(r'data-c="(\d+)"', piece)), set(family["children"]), ties.keys())
            self.assertEqual(set(re.findall(r'data-p="(\d+)"', piece)), {str(p) for p in family["parents"]})
            names = {data["people"][int(c)]["given"][5] for c in family["children"]}
            self.assertEqual(len(names), 1)

    def test_eight_marriages(self):
        people = [indi("H", "Kārlis /Kalns/", *born(1838)), *(indi(f"W{n}", f"Sieva /S{n}/", *born(1840)) for n in range(8)), *(indi(f"K{n}", f"Bērns /K{n}/", *born(1870)) for n in range(8))]
        families = [fam(f"F{n}", *members("H", f"W{n}", f"K{n}"), "1 MARR", f"2 DATE {1868 - n}") for n in range(8)]
        data = model(self.draw(*people, *families))
        self.assertEqual([family["numbers"]["0"] for family in data["families"]], [8, 7, 6, 5, 4, 3, 2, 1])

    @skipUnless(shutil.which("node"), "The labels need a JavaScript engine")
    def test_full_half_and_step_siblings_get_their_labels(self):
        page = self.draw(*self.MARRIAGES)
        script = re.search(r"<script>(.*)</script>", page, re.S)[1]
        start, end = script.index("const people="), script.index("let selected")
        parts = [script[:script.index("\n")], re.sub(r"const (?:byId|coords)=.*", "", script[start:end].replace("const dates=i=>byId", "const dates=i=>[]")),
                 script[script.index("function kin("):script.index("function annotate(")]]
        ask = ("const r=relations(4),name1=c=>people[c].given;"
               "const pick=t=>r[t].map(c=>[name1(c),word(t,c),t==='half'?side(r,c):'']);"
               "console.log(JSON.stringify([pick('full'),pick('half'),pick('step'),relations(7).step.map(name1),relations(7).half.map(c=>name1(c)+' '+side(relations(7),c))]))")
        run = subprocess.run(["node", "-e", "\n".join([*parts, ask])], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        full, half, step, _, others = json.loads(run.stdout)
        self.assertEqual(full, [["Bērns1b", "full sister", ""]])
        self.assertEqual(half, [["Bērns2a", "half-brother", "same father"], ["Bērns2b", "half-sister", "same father"],
                                ["Bērns3a", "half-brother", "same father"], ["Bērns3b", "half-sister", "same father"]])
        self.assertEqual(step, [["Pameita", "step-sister", ""]])
        self.assertIn("Pameita same mother", others)

    # Parents who are not birth parents

    def ask(self, page: str, question: str):
        """Run the relation and panel code of the page in Node with plain objects in place of the browser, and return the answer."""
        script = re.search(r"<script>(.*)</script>", page, re.S)[1]
        start, end = script.index("const people="), script.index("let selected")
        code = [script[:script.index("\n")], """const el=tag=>({tag,textContent:'',children:[],style:{},append(...x){this.children.push(...x)},prepend(){},
            setAttribute(k,v){this[k]=v},replaceChildren(){this.children=[]},querySelector:()=>({textContent:''})});
            const document={createElement:el,createElementNS:(_,tag)=>el(tag)},panel=el('aside'),plate={},stage={classList:{add(){}}},$=()=>({});""",
                re.sub(r"const (?:byId|coords)=.*", "", re.sub(r"const dates=.*", "const dates=i=>people[i].born;", script[start:end])),
                script[script.index("function kin("):script.index("function setActive(")], """const at=n=>people.findIndex(p=>p.given===n),given=list=>list.map(i=>people[i].given).sort();
            const kinOf=n=>{const r=relations(at(n));return Object.fromEntries(['above','below','full','half','possible','step','bonds'].map(k=>[k,given(r[k]).join(' ')]).filter(([k,v])=>v))};
            const panelOf=n=>{drawPanel(at(n),relations(at(n)));return panel.children.filter(e=>e.tag==='h2'||e.tag==='button').map(e=>e.tag==='h2'?'# '+e.textContent:e.children.map(c=>c.textContent).join(' | '))};
            const labelOf=(n,m)=>{const e=el('g');annotate(e,at(m),at(n),relations(at(n)));return e['aria-label'].trim()};""", f"console.log(JSON.stringify({question}))"]
        run = subprocess.run(["node", "-e", "\n".join(code)], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    PAIR = [indi("A", "Aldis /Kalns/", *born(1850), "1 SEX M"), indi("B", "Berta /Kalna/", *born(1851), "1 SEX F")]
    # Ilze was born to Aldis and Berta, and lived with Dāvids and Elza. Dāvids is a son of Gusts.
    FOSTER = [*PAIR, indi("D", "Dāvids /Liepa/", *born(1845), "1 SEX M"), indi("E", "Elza /Liepa/", *born(1846), "1 SEX F"), indi("G", "Gusts /Liepa/", *born(1815), "1 SEX M"),
              indi("I", "Ilze /Kalna/", *born(1880), "1 SEX F", "1 FAMC @F1@", "1 FAMC @F2@", "2 PEDI foster"), indi("S", "Sofija /Kalna/", *born(1878), "1 SEX F"),
              indi("K", "Klāvs /Liepa/", *born(1875), "1 SEX M"), indi("L", "Līna /Ozola/", *born(1877), "1 SEX F", "1 FAMC @F2@", "2 PEDI FOSTER"),
              fam("F1", *members("A", "B", "I", "S")), fam("F2", *members("D", "E", "K", "I", "L")), fam("F3", *members("G", "", "D"))]
    # Jānis is the son of Berta and Dāvids. Ilze came with her mother, and Zane with her father.
    STEP = [*PAIR, *FOSTER[2:4], indi("I", "Ilze /Kalna/", *born(1880), "1 SEX F"), indi("J", "Jānis /Liepa/", *born(1890), "1 SEX M"), indi("Z", "Zane /Liepa/", *born(1874), "1 SEX F"),
            fam("F1", *members("A", "B", "I")), fam("F2", *members("D", "B", "J"), "1 CHIL @I@", "2 _FREL Step", "2 _MREL Natural"), fam("F3", *members("D", "E", "Z"))]

    def test_each_link_that_is_no_birth_link_gets_a_dashed_line_and_its_word(self):
        for child, link, mark, sign in (
                (("2 PEDI adopted",), (), "Adopted", "+"), (("2 PEDI Adopted",), (), "Adopted", "+"), (("2 PEDI foster",), (), "Foster", "="), (("2 PEDI FOSTER",), (), "Foster", "="),
                (("2 PEDI Step",), (), "Stepparent", "~"), (("2 PEDI OTHER", "3 PHRASE Stepchild"), (), "Stepparent", "~"), (("2 PEDI SEALING",), (), "Nonbirth", "!"), (("2 PEDI guardian",), (), "Nonbirth", "!"),
                ((), ("2 _FREL Adopted", "2 _MREL Adopted"), "Adopted", "+"), ((), ("2 _FREL foster", "2 _MREL FOSTER"), "Foster", "="), (("2 _FREL Step", "2 _MREL Step"), (), "Stepparent", "~"),
                ((), ("2 _FREL Unknown", "2 _MREL Unknown"), "Nonbirth", "!"), (("2 PEDI foster", "2 STAT challenged"), (), "Foster, Challenged", "?"), (("2 PEDI adopted", "2 STAT challenged"), (), "Adopted, Challenged", "?"), ((), ("2 _FREL Challenged", "2 _MREL Challenged"), "Challenged", "?")):
            with self.subTest(child=child, link=link):
                page = self.draw(*self.PAIR, indi("C", "Celma /Kalna/", *born(1880), "1 FAMC @F@", *child), fam("F", *members("A", "B", "C"), *link))
                family = model(page)["families"][0]
                self.assertEqual(family["children"], {"2": mark})
                self.assertNotIn("ties", family)
                wire = "adopted challenged" if ", " in mark else "challenged" if mark == "Challenged" else "adopted"
                self.assertIn(f'class="wire child {wire}" data-c="2"', page)
                self.assertIn(f">{sign}</text></g>", page)
                texts = {**family_tree.LANGUAGES["en"], **family_tree.TIES["en"]}
                legend = set(re.findall(r'class="key"[^>]*>([^<]*)<', page))
                self.assertEqual({word for key in family_tree.SIGNS for word in [texts[key]] if word in legend}, {texts[key] for key in mark.split(", ")})

    def test_a_birth_link_leaves_the_page_as_it_is(self):
        def page(child=(), link=()):
            return self.draw(*self.PAIR, indi("C", "Celma /Kalna/", *born(1880), "1 FAMC @F@", *child), fam("F", *members("A", "B", "C"), *link))
        plain = page()
        self.assertEqual(model(plain)["ui"], family_tree.LANGUAGES["en"])
        self.assertNotIn("ties", model(plain)["families"][0])
        for child, link in ((("2 PEDI birth",), ()), (("2 PEDI BIRTH",), ()), (("2 PEDI",), ()), ((), ("2 _FREL Natural", "2 _MREL Natural")), ((), ("2 _FREL biological", "2 _MREL Birth")), ((), ("2 _FREL",))):
            with self.subTest(child=child, link=link):
                self.assertEqual(page(child, link), plain)

    def test_each_parent_can_have_a_link_of_its_own(self):
        child = indi("C", "Celma /Kalna/", *born(1880))
        man, woman = self.PAIR
        for lines, ties in ((("1 HUSB @A@", "1 WIFE @B@"), {"0": "Stepparent", "1": ""}), (("1 WIFE @B@", "1 HUSB @A@"), {"0": "Stepparent", "1": ""}), (("1 PART @B@", "1 PART @A@"), {"0": "Stepparent", "1": ""}),
                            (("1 HUSB @B@", "1 HUSB @A@"), {"0": "", "1": "Stepparent"}), (("1 HUSB @A@",), None), (("1 WIFE @B@",), None)):
            with self.subTest(lines=lines):
                family = model(self.draw(man, woman, child, fam("F", *lines, "1 CHIL @C@", "2 _FREL Step", "2 _MREL Natural")))["families"][0]
                self.assertEqual(family.get("ties"), {"2": ties} if ties else None)
                self.assertEqual(family["children"], {"2": "" if lines == ("1 WIFE @B@",) else "Stepparent"})
        # PEDI speaks of both parents. The link to the mother is a birth link in the first family, so only the man is meant.
        page = self.draw(*self.PAIR, self.FOSTER[2], indi("C", "Celma /Kalna/", *born(1880), "1 FAMC @F1@", "1 FAMC @F2@", "2 PEDI step"), fam("F1", *members("A", "B", "C")), fam("F2", *members("D", "B", "C")))
        self.assertEqual([family.get("ties") for family in model(page)["families"]], [None, {"3": {"2": "Stepparent", "1": ""}}])

    def test_an_adoption_event_marks_the_link_to_each_parent_that_it_names(self):
        def records(lines, link=(), listed=True):
            return [*self.PAIR, indi("C", "Celma /Kalna/", *born(1880), *lines), fam("F", *members("A", "B", *(["C"] if listed else [])), *link)]
        home, event, words = "1 FAMC @F@", ("1 ADOP", "2 FAMC @F@"), {"birth": "", "adoptive": "Adopted", "foster": "Foster", "step": "Stepparent"}
        for lines, link, man, woman in (
                ((home, *event), (), "Adopted", "Adopted"), ((home, "1 ADOP Y", "2 FAMC @F@", "3 ADOP BOTH"), (), "Adopted", "Adopted"), ((home, *event, "3 ADOP HUSB"), (), "Adopted", ""), ((home, *event, "3 ADOP wife"), (), "", "Adopted"),
                ((home, "2 PEDI birth", *event), (), "", ""), ((home, "2 PEDI birth", *event, "3 ADOP HUSB"), (), "Adopted", ""), ((home, "2 PEDI adopted", *event), (), "Adopted", "Adopted"),
                ((home, "2 PEDI adopted", *event, "3 ADOP HUSB"), (), "Adopted", "Nonbirth"), ((home, "2 PEDI foster", *event), (), "Adopted", "Adopted"), ((home, "2 PEDI foster", *event, "3 ADOP WIFE"), (), "Foster", "Adopted"),
                ((home, *event), ("2 _FREL Natural",), "", "Adopted"), ((home, *event), ("2 _FREL Step", "2 _MREL Natural"), "Stepparent", ""), (event, (), "Adopted", "Adopted"), ((*event, "3 ADOP HUSB"), (), "Adopted", "")):
            with self.subTest(lines=lines, link=link):
                family = model(self.draw(*records(lines, link)))["families"][0]
                self.assertEqual(family["children"], {"2": ", ".join(key for key in family_tree.SIGNS if key in (man, woman))})
                self.assertEqual(family.get("ties"), {"2": {"0": man, "1": woman}} if man != woman else None)
                # The checker reads the same kinds.
                roots = gedcom_check.parse("\n".join(records(lines, link)))[0]
                ties = gedcom_check.FamilyLinks({n.xref: n for n in roots}).parents("@C@")
                self.assertEqual({tie.parent: words.get(tie.kind, "Nonbirth") for tie in ties}, {"@A@": man, "@B@": woman})
        # Only the event names the family.
        self.assertEqual(self.draw(*records(event, listed=False)), self.draw(*records((home, *event))))
        plain = self.draw(*records((home,)))
        for lines in (("1 ADOP",), ("1 ADOP", "2 DATE 1885"), ("1 ADOP N", "2 FAMC @F@"), (*event, "2 RESN confidential"), ("1 ADOP", "2 FAMC @X@")):
            with self.subTest(lines=lines):
                self.assertEqual(self.draw(*records((home, *lines))), plain)

    def test_a_disproven_link_is_not_drawn_and_is_counted(self):
        def page(*lines, link=("1 CHIL @C@",), more=()):
            return self.draw(*self.PAIR, indi("C", "Celma /Kalna/", *born(1880), *lines), indi("K", "Klāvs /Kalns/", *born(1875), *more), fam("F", *members("A", "B", "K"), *link))
        nothing = page(link=())
        self.assertRegex(self.out, r", nothing left out\.\s*$")
        for lines, link in ((("1 FAMC @F@", "2 STAT disproven"), ("1 CHIL @C@",)), (("1 FAMC @F@", "2 STAT DISPROVEN"), ()), (("1 FAMC @F@", "2 PEDI birth", "2 STAT Disproven", "1 ADOP", "2 FAMC @F@"), ("1 CHIL @C@",)),
                            ((), ("1 CHIL @C@", "2 _FREL Disproven", "2 _MREL disproven"))):
            with self.subTest(lines=lines, link=link):
                self.assertEqual(page(*lines, link=link), nothing)
                self.assertRegex(self.out, r"cm, 1 disproven link left out\.\s*$")
        gone = ("1 FAMC @F@", "2 STAT disproven")
        self.assertEqual([family["children"] for family in model(page(*gone, more=gone))["families"]], [{}])
        self.assertRegex(self.out, r", 2 disproven links left out\.\s*$")
        page(*gone, "1 FAMC @X@")
        self.assertRegex(self.out, r", left out unresolved links \(1 FAMC\), 1 disproven link left out\.\s*$")
        # Another line of the same person can still name the family.
        self.assertEqual(page(*gone, "1 FAMC @F@"), page())
        # A disproven link closes no loop.
        self.draw(indi("A", "Aldis /Kalns/", *born(1850), "1 FAMC @G@", "2 STAT disproven"), indi("C", "Celma /Kalna/", *born(1880)), fam("F", *members("A", "", "C")), fam("G", *members("C", "", "A")))

    @skipUnless(shutil.which("node"), "The lists need a JavaScript engine")
    def test_one_disproven_parent_is_left_out_and_the_other_stays(self):
        father, mother = indi("I2", "Wrong /Father/", "1 DEAT Y"), indi("I3", "Actual /Mother/", "1 DEAT Y")
        for tag, stays in (("_FREL", 2), ("_MREL", 1)):
            for lines, link in (((), (f"2 {tag} disproven",)), (("1 FAMC @F1@", f"2 {tag} Disproven"), ()), (("1 FAMC @F1@", "2 PEDI foster", f"2 {tag} disproven"), ())):
                with self.subTest(tag=tag, lines=lines, link=link):
                    page = self.draw(indi("I1", "Child /Test/", "1 DEAT Y", *lines), father, mother, fam("F1", *members("I2", "I3", "I1"), *link))
                    self.assertEqual([(family["parents"], family["children"]) for family in model(page)["families"]], [([1, 2], {}), ([stays], {"0": "Foster" if "2 PEDI foster" in lines else ""})])
                    self.assertRegex(self.out, r"cm, 1 disproven link left out\.\s*$")
        # Such a link makes no loop.
        page = self.draw(indi("I1", "Child /Test/", "1 DEAT Y", "1 FAMC @F1@", "2 _FREL disproven"), father + "\n1 FAMC @F2@", mother, fam("F1", *members("I2", "I3")), fam("F2", *members("I1")))
        self.assertEqual([(family["parents"], family["children"]) for family in model(page)["families"]], [([1, 2], {}), ([0], {"1": ""}), ([2], {"0": ""})])
        self.assertRegex(self.out, r"cm, 1 disproven link left out\.\s*$")

    def test_a_disproven_parent_is_in_no_list_of_relatives(self):
        child, brother = indi("C", "Celma /Kalna/", *born(1880), "1 SEX F"), indi("K", "Klāvs /Kalns/", *born(1875), "1 SEX M")
        page = self.draw(*self.PAIR, child + "\n1 FAMC @F@\n2 STAT disproven", brother, fam("F", *members("A", "B", "C", "K")))
        self.assertEqual(self.ask(page, "['Celma','Klāvs','Aldis'].map(kinOf)"), [{}, {"above": "Aldis Berta"}, {"below": "Klāvs"}])
        # Only the father is disproven. The two children share the mother, and the page does not know the father of Celma.
        page = self.draw(*self.PAIR, child, brother, fam("F", *members("A", "B", "K", "C"), "2 _FREL Disproven", "2 _MREL Natural"))
        self.assertEqual([(family["parents"], family["children"]) for family in model(page)["families"]], [([0, 1], {"3": ""}), ([1], {"2": ""})])
        self.assertEqual(self.ask(page, "['Celma','Klāvs','Aldis'].map(kinOf)"), [{"above": "Berta", "possible": "Klāvs"}, {"above": "Aldis Berta", "possible": "Celma"}, {"below": "Klāvs"}])
        self.assertIn("1 disproven link left out", self.out)

    @skipUnless(shutil.which("node"), "The lists need a JavaScript engine")
    def test_a_foster_sibling_is_no_full_or_half_sibling(self):
        page = self.draw(*self.FOSTER)
        kin = self.ask(page, "['Ilze','Klāvs','Līna','Dāvids','Aldis'].map(kinOf)")
        self.assertEqual(kin, [{"above": "Aldis Berta", "full": "Sofija", "bonds": "Klāvs Līna"}, {"above": "Dāvids Elza Gusts", "bonds": "Ilze Līna"}, {"bonds": "Ilze Klāvs"}, {"above": "Gusts", "below": "Klāvs"}, {"below": "Ilze Sofija"}])
        self.assertEqual(self.ask(page, "panelOf('Ilze')")[:11], ["# Parents", "Aldis Kalns | 1850", "Berta Kalna | 1851", "# Parents · Foster family", "Dāvids Liepa | 1845", "Elza Liepa | 1846", "# Full siblings", "Sofija Kalna | 1878",
                                                                   "# Siblings not by birth", "Klāvs Liepa | Foster family · 1875", "Līna Ozola | Foster family · 1877"])
        self.assertIn("Ilze Kalna | Foster family · 1880", self.ask(page, "panelOf('Dāvids')"))
        self.assertIn("Ilze Kalna | 1880", self.ask(page, "panelOf('Aldis')"))
        self.assertIn("Ilze Kalna | 1880", self.ask(page, "panelOf('Sofija')"))
        self.assertEqual(self.ask(page, "[['Ilze','Dāvids'],['Ilze','Aldis'],['Dāvids','Ilze'],['Dāvids','Klāvs'],['Ilze','Klāvs'],['Klāvs','Līna'],['Ilze','Sofija']].map(p=>labelOf(...p))"),
                         ["father (Foster family)", "father", "daughter (Foster family)", "son", "brother (Foster family)", "sister (Foster family)", "full sister"])
        # The lists stay the same when the parents are cut off, and when a birth sibling came to the same foster home.
        self.assertEqual(self.ask(self.draw(*self.FOSTER, flags=("--focus", "I", "--generations", "0")), "kinOf('Ilze')"), {"full": "Sofija", "bonds": "Klāvs Līna"})
        both = [record.replace("1 SEX F", "1 SEX F\n1 FAMC @F2@\n2 PEDI foster") if "Sofija" in record else record for record in self.FOSTER]
        self.assertEqual(self.ask(self.draw(*both), "kinOf('Ilze')"), {"above": "Aldis Berta", "full": "Sofija", "bonds": "Klāvs Līna"})

    @skipUnless(shutil.which("node"), "The lists need a JavaScript engine")
    def test_a_step_parent_makes_step_and_half_siblings(self):
        for records in (self.STEP, [record for record in self.STEP if "@F1@ FAM" not in record]):
            page = self.draw(*records)
            above = "Aldis Berta" if len(records) == len(self.STEP) else "Berta"
            self.assertEqual(self.ask(page, "['Ilze','Jānis','Zane'].map(kinOf)"), [{"above": above, "half": "Jānis", "step": "Zane"}, {"above": "Berta Dāvids", "half": "Ilze Zane"}, {"above": "Dāvids Elza", "half": "Jānis", "step": "Ilze"}])
            self.assertEqual(self.ask(page, "[['Ilze','Dāvids'],['Dāvids','Ilze'],['Ilze','Jānis'],['Jānis','Ilze'],['Zane','Ilze']].map(p=>labelOf(...p))"),
                             ["stepfather", "stepdaughter", "half-brother (same mother)", "half-sister (same mother)", "step-sister"])
            panel = self.ask(page, "panelOf('Ilze')")
            self.assertEqual(panel[panel.index("Dāvids Liepa | Step-parent · 1845") - 1:][:3], ["# Parents", "Dāvids Liepa | Step-parent · 1845", "Berta Kalna | 1851"])
            self.assertIn("Ilze Kalna | Step-parent · 1880", self.ask(page, "panelOf('Dāvids')"))
            self.assertIn("Ilze Kalna | 1880", self.ask(page, "panelOf('Berta')"))
            self.assertEqual(self.ask(self.draw(*records, flags=("--focus", "I", "--generations", "0")), "kinOf('Ilze').half"), "Jānis")
        # One family with a child from each side: the two children share no parent.
        page = self.draw(*self.PAIR, indi("X", "Ksenija /Kalna/", *born(1880)), indi("Y", "Juris /Kalns/", *born(1881)),
                         fam("F", *members("A", "B"), "1 CHIL @X@", "2 _FREL Natural", "2 _MREL Step", "1 CHIL @Y@", "2 _FREL Step", "2 _MREL Natural"))
        self.assertEqual(self.ask(page, "['Ksenija','Juris'].map(kinOf)"), [{"above": "Aldis", "step": "Juris"}, {"above": "Berta", "step": "Ksenija"}])
        # A stepchild and a foster child of one couple stand in the same list from both sides.
        page = self.draw(*self.PAIR, indi("X", "Ksenija /Kalna/", *born(1880), "1 FAMC @F@", "2 PEDI step"), indi("Y", "Juris /Kalns/", *born(1881), "1 FAMC @F@", "2 PEDI foster"), fam("F", *members("A", "B", "X", "Y")))
        self.assertEqual(self.ask(page, "['Ksenija','Juris'].map(kinOf)"), [{"step": "Juris"}, {"step": "Ksenija"}])

    def test_a_foster_child_does_not_change_the_order_of_the_marriages(self):
        # Ilze was born before both marriages of her stepfather. Zane is older than Jānis.
        page = self.draw(*(record.replace("1874", "1885") for record in self.STEP))
        self.assertEqual([family["numbers"].get("2") for family in model(page)["families"]], [None, 2, 1])

    def test_the_page_of_a_hidden_child_does_not_tell_that_the_parents_are_no_birth_parents(self):
        pair = [record.replace("Paslēptuve", "Mill") for record in self.PAIR]

        def page(*link, child=()):
            return self.draw(*pair, self.zelma(*born(), "1 FAMC @F@", *child), indi("K", "Klāvs /Kalns/", "1 BIRT", "2 DATE 1875"), fam("F", *members("A", "B", "K"), "1 CHIL @SLEPENS@", *link))
        plain = page()
        self.assert_hidden(plain, 2)
        for child, link in ((("2 PEDI foster",), ()), (("2 PEDI step", "2 STAT challenged"), ()), ((), ("2 _FREL Step", "2 _MREL Natural")), ((), ("2 _FREL Foster", "2 _MREL Adopted")), (("2 PEDI other", "3 PHRASE piezīme"), ()),
                            (("1 ADOP", "2 FAMC @F@"), ()), (("1 ADOP", "2 FAMC @F@", "3 ADOP HUSB", "2 NOTE piezīme"), ())):
            with self.subTest(child=child, link=link):
                self.assertEqual(page(*link, child=child), plain)
        # An adoption that only the event names, and a link that is disproven, leave the page of a child without parents.
        alone = [*pair, indi("K", "Klāvs /Kalns/", "1 BIRT", "2 DATE 1875"), fam("F", *members("A", "B", "K"))]
        nothing = self.draw(*alone[:2], self.zelma(*born()), *alone[2:])
        for lines in (("1 ADOP", "2 FAMC @F@"), ("1 FAMC @F@", "2 STAT disproven")):
            with self.subTest(lines=lines):
                self.assertEqual(self.draw(*alone[:2], self.zelma(*born(), *lines), *alone[2:]), nothing)
        # A child who died can be shown. The words name the link, and nothing of the hidden parent.
        page = self.draw(self.zelma(*born(), "1 SEX M"), pair[1], indi("C", "Celma /Kalna/", "1 BIRT", "2 DATE 1890"), fam("F", *members("SLEPENS", "B"), "1 CHIL @C@", "2 _FREL Step", "2 _MREL Natural", "3 NOTE piezīme"))
        self.assert_hidden(page)
        self.assertEqual(model(page)["families"][0]["ties"], {"2": {"0": "Stepparent", "1": ""}})

    # The page as a whole

    def test_no_outside_address_and_the_same_page_twice(self):
        records = [*self.MARRIAGES, self.zelma(*born())]
        first = self.draw(*records)
        self.assertEqual(set(re.findall(r"\w+://[^\s\"'<>)]+", first)), {"http://www.w3.org/2000/svg"})
        self.assertNotRegex(first, r"<link|<img|<iframe|@import|url\((?!#)|fetch\(|XMLHttp|sendBeacon|import\(")
        for seed in ("1", "2"):
            target = self.root / f"again{seed}.html"
            subprocess.run([sys.executable, str(ROOT / "scripts/family_tree.py"), str(self.root / "in.ged"), "-o", str(target)],
                           check=True, capture_output=True, env={**os.environ, "PYTHONHASHSEED": seed}, timeout=120)
            self.assertEqual(target.read_text(encoding="utf-8"), first)

    def test_all_languages_have_all_texts(self):
        def shape(value):
            if isinstance(value, dict):
                return {key: shape(part) for key, part in value.items()}
            return len(value) if isinstance(value, list) else str
        english = shape(family_tree.LANGUAGES["en"])
        self.assertEqual(set(family_tree.LANGUAGES), {"en", "ru", "uk", "pl", "de", "lv", "es", "fr"})
        for lang, texts in family_tree.LANGUAGES.items():
            with self.subTest(lang=lang):
                self.assertEqual(shape(texts), english)
                self.assertTrue(all(isinstance(t, dict) or t.strip() for t in texts.values()))
                self.assertIn("{name}", texts["template"])
                self.assertEqual(shape(family_tree.TIES[lang]), shape(family_tree.TIES["en"]))
                self.assertTrue(all(map(str.strip, [t for t in family_tree.TIES[lang].values() if isinstance(t, str)])))
                self.assertFalse(set(texts) & set(family_tree.TIES[lang]))
                records = [*self.FOSTER, indi("C", "Celma /Kalna/", *born(1880), "1 FAMC @F1@", "2 PEDI step"), indi("H", "Hugo /Kalns/", *born(1880), "1 FAMC @F1@", "2 PEDI other")]
                legend = re.findall(r'class="key"[^>]*>([^<]*)<', self.draw(*records, flags=("--lang", lang)))
                self.assertLessEqual({family_tree.TIES[lang][key] for key in ("Foster", "Stepparent", "Nonbirth")}, set(legend))
        source = (ROOT / "scripts/family_tree.py").read_text(encoding="utf-8")
        used = set(re.findall(r"\{\{(\w+)\}\}", source)) | set(re.findall(r"\bT\['(\w+)'\]", source)) | set(re.findall(r"\bT\.(\w+)\b(?!\()", family_tree.SCRIPT))
        self.assertLessEqual(used, set(english) | set(family_tree.TIES["en"]))

    def test_four_thousand_people(self):
        people = [indi(f"I{n}", f"Vārds{n} /Kalns{n % 40}/", *born(1700 + min(n.bit_length() * 14, 200))) for n in range(1, 4001)]
        families = [fam(f"F{n}", *members(f"I{n}", "", *(f"I{c}" for c in (2 * n, 2 * n + 1) if c <= 4000))) for n in range(1, 2001)]
        start = time.process_time()
        self.draw(*people, *families)
        self.assertLess(time.process_time() - start, 60)
        self.assertIn("4000 people, 2000 unions, 0 hidden", self.out)


if __name__ == "__main__":
    import unittest

    unittest.main()
