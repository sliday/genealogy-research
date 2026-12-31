"""Offline checks for the round ancestor poster: the same privacy as the family tree, safe files, sectors, repeats and broken input. The people are fictional."""
from __future__ import annotations

import json
import math
import os
import random
import re
import subprocess
import sys
import time
from datetime import timedelta

from tests.test_family_tree_round17 import SECRETS, TODAY, YOUNG, born, day, fam, indi, members, model
from tests.test_files_round8 import ROOT, Folder

from scripts import ancestor_fan, family_tree


def old(year: int, *more: str) -> tuple[str, ...]:
    return ("1 BIRT", f"2 DATE {year}", "2 PLAC Mill", *more)


OLD = old(1851)


def tips(page: str) -> dict:
    """Return the heading and the lines of each place on the poster, by ahnentafel number."""
    return {int(n): lines for n, lines in json.loads(re.search(r'id="fan-data">(.*?)</script>', page, re.S)[1]).items()}


def words(page: str) -> str:
    """Return all that a reader of the source can read, without styles, code and coordinates."""
    page = re.sub(r"<style>.*?</style>|<script>.*?</script>", "", page, flags=re.S)
    return "\n".join([*re.findall(r">([^<>]+)<", page), *re.findall(r'(?:aria-label|title)="([^"]*)"', page)])


def ancestors(rings: int, lines=lambda n: OLD, name=lambda n: f"Vārds{n} /Uzvārds{n}/") -> list[str]:
    """Make each ancestor of @P1@ in this number of rings. @P2@ and @P3@ are the parents of @P1@."""
    people = [indi(f"P{n}", name(n), *lines(n)) for n in range(1, 2 ** (rings + 1))]
    return people + [fam(f"F{n}", *members(f"P{2 * n}", f"P{2 * n + 1}", f"P{n}")) for n in range(1, 2 ** rings)]


def sectors(page: str) -> dict:
    """Return ring, start angle and end angle of each sector, and check that it lies between the centre and the rim."""
    found = {}
    for number, ring, shape in re.findall(r'data-a="(\d+)" data-g="(\d+)"[^>]*><path class="fw[^"]*" d="([^"]+)"', page):
        at = re.fullmatch(r"M(\S+) (\S+)A(\S+) \S+ 0 [01] 1 (\S+) (\S+)L(\S+) (\S+)A(\S+) \S+ 0 [01] 0 (\S+) (\S+)Z", shape)
        x1, y1, outer, x2, y2, x3, y3, inner, x4, y4 = map(float, at.groups())
        for x, y, radius in ((x1, y1, outer), (x2, y2, outer), (x3, y3, inner), (x4, y4, inner)):
            assert abs(math.hypot(x - ancestor_fan.CX, y - ancestor_fan.CY) - radius) < 0.1, shape
        assert ancestor_fan.R_CENTRE[10] <= inner < outer <= ancestor_fan.R_OUT + 0.1, shape
        start, end = (math.atan2(ancestor_fan.CX - x, y - ancestor_fan.CY) % (2 * math.pi) for x, y in ((x1, y1), (x2, y2)))
        found[int(number)] = (int(ring), start, end if end > start else end + 2 * math.pi)
    return found


class TestAncestorFanRound17(Folder):
    def draw(self, *records: str, flags: tuple = (), code: int = 0, tool=ancestor_fan, person: str = "C", name: str = "fan.html") -> str:
        """Run a tool and keep its messages. Return the page, or the error text."""
        source, target = self.root / "in.ged", self.root / name
        source.write_text("\n".join(["0 HEAD", "1 CHAR UTF-8", *records, "0 TRLR", ""]), encoding="utf-8")
        target.unlink(missing_ok=True)
        result, self.out, self.err = self.run_tool(tool, source, "-o", target, *(["--person", person] if person else []), *flags)
        self.assertEqual(result, code, self.err)
        self.assertNotIn("Traceback", self.err)
        if code:
            self.assertFalse(target.exists())
            self.assertRegex(self.err, r"\AError: [^\n]+\n\Z")
            return self.err
        return target.read_text(encoding="utf-8")

    def assert_no_secret(self, page: str) -> None:
        for secret in (*SECRETS, str(YOUNG)):
            self.assertNotIn(secret, page)

    def zelma(self, *lines: str) -> str:
        return indi("SLEPENS", "Zelma /Slepenā/", "2 NICK Zelmiņa", "2 _MARNM Mežvidiņa", "1 NOTE piezīme", *lines)

    # Privacy

    def test_the_same_people_are_private_as_in_the_family_tree(self):
        future = TODAY + timedelta(days=400)
        dates = ("1850", "ABT 1850", "AFT 1850", "FROM 1850", "195x", "1850?", "1900-99", "19500512", "1 JAN 1950", "BEF 1850", "BET 1850 AND 1950", "1895", str(TODAY.year - 110), str(TODAY.year - 111),
                 str(YOUNG), "@#DHEBREW@ 13 CSH 5711", "(living in 2020)", "unknown", day(future), "1999", "после 1850", "1910s")
        places = ("Paslēptuve", "unknown", "living", "private", "?")
        rng = random.Random(17)

        def life(n: int) -> list[str]:
            lines = []
            for tag, chance in (("BIRT", 0.7), ("CHR", 0.15), ("DEAT", 0.6), ("BURI", 0.2), ("CREM", 0.05)):
                if rng.random() < chance:
                    lines.append(f"1 {tag} {rng.choice(('', '', 'Y', 'N', 'possibly', 'killed')) if tag == 'DEAT' else ''}".rstrip())
                    lines += [f"2 DATE {rng.choice(dates)}"] * (rng.random() < 0.8) + [f"2 PLAC {rng.choice(places)}"] * (rng.random() < 0.4) + ["2 RESN privacy"] * (rng.random() < 0.05)
            return lines + rng.choice(([],) * 8 + (["1 RESN confidential"], ["1 RESN locked"], ["1 _LIVING Y"], ["1 _PRIV Y"]))

        shown = 0
        for flags in ((), (), (), ("--show-living",)):
            records = ancestors(8, life)
            tree = model(self.draw(*records, flags=flags, tool=family_tree, person=""))["people"]
            page = self.draw(*records, flags=flags, person="P1")
            places_of = tips(page)
            self.assertEqual(len(places_of), len(tree))
            text = words(page)
            named = set(map(int, re.findall(r"(?:Vārds|Uzvārds|V\. Uzvārds)(\d+)", text)))
            for n, person in enumerate(tree, 1):
                self.assertEqual(places_of[n][0] == "Private", person["hidden"], records[n - 1])
                self.assertEqual(n in named, not person["hidden"], records[n - 1])
                shown += not person["hidden"]
            self.assertIn(f"Private: {sum(p['hidden'] for p in tree[1:])}", text)
            self.assertIn(f"Surnames: {sum(not p['hidden'] for p in tree)}", text)
        self.assertTrue(200 < shown < 1800, shown)

    def test_a_doubtful_death_keeps_the_person_hidden(self):
        later = TODAY.year + 20
        for lines in ((*born(), "1 DEAT", f"2 DATE BET 2020 AND {later}"), (*born(), "1 DEAT", "2 DATE AFT 1990", "2 PLAC Paslēptuve"), (*born(), "1 BURI", "2 PLAC Paslēptuve", "2 NOTE Plot reserved for future burial"),
                      (*born(), "1 BURI", "2 PLAC Paslēptuve", "2 NOTE @N1@"), ("1 BIRT", "2 DATE 1850", "3 PHRASE after 1850")):
            with self.subTest(lines=lines):
                self.assert_no_secret(self.draw(self.zelma(*lines), "0 @N1@ NOTE plot bought", person="SLEPENS"))

    def test_a_death_date_of_this_year_counts_only_when_it_is_read_and_over(self):
        later = TODAY + timedelta(1)
        for when in (*(later.strftime(form) for form in ("%Y-%m-%d", "%d.%m.%Y", "%m/%d/%Y")), f"31 декабря {TODAY.year}", str(TODAY.year)):
            with self.subTest(when=when):
                self.assert_no_secret(self.draw(self.zelma(*born(), "1 DEAT", f"2 DATE {when}"), person="SLEPENS"))
        for when in ("2020-05-01", f"{TODAY:%Y-%m-%d}"):
            with self.subTest(when=when):
                self.assertEqual(tips(self.draw(self.zelma(*born(), "1 DEAT", f"2 DATE {when}"), person="SLEPENS"))[1][2], f"Death: {when[:4]}")

    def test_a_year_of_zeros_proves_nothing_and_is_not_printed(self):
        for zero in ("0000", "00/00/0000", "1 JAN 0000", "0000-00-00", "01.01.0001"):
            for lines in (("1 BIRT", f"2 DATE {zero}"), (*born(), "1 DEAT", f"2 DATE {zero}", "2 PLAC Paslēptuve")):
                with self.subTest(lines=lines):
                    self.assert_no_secret(self.draw(self.zelma(*lines), person="SLEPENS"))
            page = self.draw(indi("C", "Celma /Kalna/", "1 BIRT", f"2 DATE {zero}", "1 DEAT Y", f"2 DATE {zero}"))
            self.assertEqual(tips(page)[1], ["Celma Kalna", "Person in the centre"])

    def test_a_hidden_person_leaves_nothing_in_the_source(self):
        adopted = ("1 FAMC @F2@", "2 PEDI adopted", "1 FAMC @F9@", "2 STAT disproven")
        grand = [indi("G", "Gusts /Vecais/", *OLD), indi("H", "Hermīne /Vecā/", *OLD), fam("F2", *members("G", "H", "SLEPENS")), fam("F9")]
        # As the person in the centre, with an adoption.
        page = self.draw(self.zelma(*born(), "1 SEX F", *adopted), *grand, person="slepens")
        self.assert_no_secret(page)
        self.assertEqual(tips(page)[1], ["Private", "Person in the centre"])
        self.assertIn("<title>Ancestors</title>", page)
        self.assertNotIn("adoptive", page)
        self.assertNotIn("stroke-dasharray=\"7 4\"", page)
        self.assertIn("Earliest year: 1851", page)
        # As a parent whom the file calls a husband although SEX says F. The mark, the legend and the counts name nobody.
        child = indi("C", "Celma /Kalna/", *old(1890))
        page = self.draw(child, self.zelma(*old(1700), "1 RESN confidential", "1 SEX F", *adopted), *grand, fam("F1", *members("SLEPENS", "", "C")))
        self.assert_no_secret(page)
        self.assertEqual(tips(page)[2][:2], ["Private", "Father"])
        self.assertNotIn("1700", page)
        self.assertNotIn("adoptive", page)
        self.assertIn("Private: 1", page)
        # As an ancestor in two places, in the second ring, where the colors of the branches start.
        page = self.draw(child, *(indi(x, f"{x}da /Kalna/", *old(1870)) for x in "AB"), self.zelma(*born()), fam("F1", *members("A", "B", "C")), fam("F2", *members("SLEPENS", "", "A", "B")))
        self.assert_no_secret(page)
        self.assertIn("1 = Private.", page)
        self.assertEqual({n: lines[0] for n, lines in tips(page).items()}, {1: "Celma Kalna", 2: "Ada Kalna", 3: "Bda Kalna", 4: "Private", 5: "?", 6: "Private", 7: "?"})

    def test_a_restricted_event_leaves_its_date_and_place_out(self):
        page = self.draw(indi("C", "Celma /Kalna/", "1 BIRT", "2 DATE 1851", "2 PLAC Paslēptuve", "2 RESN privacy", "1 DEAT", "2 DATE 1900", "2 PLAC Mill"))
        self.assertEqual(tips(page)[1], ["Celma Kalna", "Death: 1900, Mill", "Person in the centre"])
        self.assertNotIn("1851", page)
        self.assertNotIn("Paslēptuve", page)

    def test_show_living_says_so_on_the_poster(self):
        records = [indi("C", "Celma /Kalna/", *born()), self.zelma(*born(), "1 RESN privacy"), fam("F", *members("", "SLEPENS", "C"))]
        for lang, texts in family_tree.LANGUAGES.items():
            for name in ("fan.html", "fan.svg"):
                with self.subTest(lang=lang, name=name):
                    page = self.draw(*records, flags=("--lang", lang, "--show-living"), name=name)
                    self.assertEqual(page.count(texts["living"]), 2 if name == "fan.html" else 1)
                    self.assertIn("Celma", page)
                    self.assertNotIn("Zelma", page)
                    self.assertIn("living people shown", self.out)
                    self.assertNotIn(texts["living"], self.draw(*records, flags=("--lang", lang), name=name))

    def test_a_title_that_names_a_hidden_person_gets_a_note(self):
        people = [indi("C", "Celma Rūta /Kalna/", *born()), indi("A", "Jānis /Kalns/", *born()), indi("B", "Jānis /Kalns/", *OLD), fam("F", *members("A", "", "C")), fam("G", *members("B", "", "A"))]
        for tool, person in ((ancestor_fan, "C"), (family_tree, "")):
            for title, note in (("Ancestors of Celma Kalna", True), ("CELMA RŪTA KALNA, 2020", True), ("Kalna family", False), ("Jānis Kalns", False), ("Celma", False)):
                with self.subTest(tool=tool.__name__, title=title):
                    self.assertIn(title, self.draw(*people, flags=("--title", title), tool=tool, person=person))
                    self.assertEqual(bool(re.match(r"Note: the title names the person at line \d+, ", self.err)), note, self.err)
            self.draw(*people, flags=("--title", "Celma Kalna", "--show-living"), tool=tool, person=person)
            self.assertEqual(self.err, "")

    # Files and options

    def test_wrong_paths_get_one_clear_sentence_and_keep_each_file(self):
        self.draw(indi("C", "Celma /Kalna/", *OLD))
        source, page = self.root / "in.ged", self.root / "fan.html"
        whole = source.read_bytes()
        os.link(source, self.root / "hard.html")
        (self.root / "soft.svg").symlink_to(source)
        (self.root / "folder.html").mkdir()
        self.draw(indi("C", "Celma /Kalna/", *OLD), tool=family_tree, person="", name="tree.html")
        for name, text in (("other.html", "<html>mine</html>"), ("other.svg", "<svg/>")):
            (self.root / name).write_text(text, encoding="utf-8")
        for name, message in (("in.ged", "must be different files"), ("hard.html", "must be different files"), ("soft.svg", "must be different files"), ("folder.html", "is a folder"), ("fan.pdf", "must end in .html or .svg"),
                              ("fan", "must end in .html or .svg"), ("other.html", "another program made"), ("other.svg", "another program made"), ("tree.html", "another program made")):
            with self.subTest(name=name):
                before = (self.root / name).read_bytes() if (self.root / name).is_file() else None
                code, _, err = self.run_tool(ancestor_fan, source, "--person", "C", "-o", self.root / name)
                self.assertEqual(code, 2)
                self.assertRegex(err, r"\AError: [^\n]+\n\Z")
                self.assertIn(message, err)
                self.assertEqual((self.root / name).read_bytes() if (self.root / name).is_file() else None, before)
        self.assertEqual(source.read_bytes(), whole)
        for path, message in (("gone.ged", "file not found"), (".", "is a folder")):
            code, _, err = self.run_tool(ancestor_fan, self.root / path, "--person", "C", "-o", self.root / "new.html")
            self.assertEqual((code, message in err, err[:7]), (2, True, "Error: "))
        # A new run replaces its own page and picture, and makes the folder.
        for name in ("fan.html", "sub/fan.svg", "sub/fan.svg"):
            self.assertEqual(self.run_tool(ancestor_fan, source, "--person", "C", "-o", self.root / name)[0], 0)
        self.assertIn("Celma", page.read_text(encoding="utf-8"))
        self.assertEqual(sorted(p.name for p in (self.root / "sub").iterdir()), ["fan.svg"])
        # The default page stands beside the GEDCOM file, with the same care.
        self.assertEqual(self.run_tool(ancestor_fan, source, "--person", "C")[0], 0)
        (self.root / "in-fan.html").write_text("mine", encoding="utf-8")
        self.assertEqual(self.run_tool(ancestor_fan, source, "--person", "C")[0], 2)

    def test_both_tools_take_the_same_option_words(self):
        family = [indi("I1", "Aldis /Kalns/", *OLD), indi("I2", "Berta /Kalna/", *old(1820)), fam("F", *members("", "I2", "I1"))]
        for tool, title in ((ancestor_fan, "Ancestors of Berta Kalna"), (family_tree, '"focus":1')):
            for option in ("--person", "--focus"):
                for wanted in ("@I2@", "I2", "i2", " @i2@ ", "@I2"):
                    with self.subTest(tool=tool.__name__, option=option, wanted=wanted):
                        self.assertIn(title, self.draw(*family, flags=(option, wanted, "--generations", "1", "--paper", "a3"), tool=tool, person="").replace('"focus":0', '"focus":1'))
            message = self.draw(*family, flags=("--person", "I9"), tool=tool, person="", code=2)
            self.assertIn("no person has the ID I9", message)
            self.assertIn("@I1@", message)
        self.assertIn("--person", self.draw(*family, person="", code=2))
        with self.assertRaises(SystemExit) as stop:
            self.run_tool(ancestor_fan, self.root / "in.ged", "--person", "I1", "--generations", "0")
        self.assertEqual(stop.exception.code, 2)

    def test_a_damaged_file_stops_as_in_the_family_tree(self):
        person = indi("C", "Celma /Kalna/", *OLD)
        for records, message in (([person, "RESN confidential"], "gedcom_check.py"), ([person, "4 NOTE x"], "gedcom_check.py"), ([], "no people"),
                                 ([person, indi("C", "Cita /Kalna/", *OLD)], "repeats the ID @C@"), ([person, "0 INDI"], "has no ID")):
            with self.subTest(message=message, records=records[1:]):
                error = self.draw(*records, code=2)
                self.assertIn(message, error)
                self.assertEqual(error, self.draw(*records, code=2, tool=family_tree, person=""))
        three = [person, *(indi(x, f"{x}da /Kalna/", *OLD) for x in "ABD")]
        self.assertRegex(self.draw(*three, fam("F", "1 HUSB @A@", "1 WIFE @B@", "1 WIFE @D@", "1 CHIL @C@"), code=2), r"@F@ \(line \d+\) has more than two partners")
        # A wrong family elsewhere does not touch this poster.
        self.draw(*three, fam("F", "1 HUSB @A@", "1 WIFE @B@", "1 WIFE @D@"))

    # Names

    def test_a_text_that_goes_on_in_the_next_lines_is_whole(self):
        father = indi("O", "Otto /Lind", "2 CONC berg/", "1 SEX M", "1 BIRT", "2 DATE 18", "3 CONC 50", "2 PLAC Rī", "3 CONC ga, Vid", "3 CONC zeme")
        page = self.draw(indi("C", "Ada /Mill/", *OLD), father, fam("F", *members("O", "", "C")))
        head, *lines = tips(page)[2]
        self.assertEqual(head, "Otto Lindberg")
        self.assertRegex(lines[0], "1850, Rīga, Vidzeme$")
        self.assertIn("Lindberg", words(page))
        for lines in (("Otto", "2 CONT /Lindberg/"), ("Ot", "2 CONC to /Lind", "2 GIVN Other", "2 CONC berg/"), ("", "2 GIVN Ot", "3 CONC to", "2 SURN Lind", "3 CONC berg"), ("Otto /Lindberg/ J", "2 CONC r.")):
            with self.subTest(lines=lines):
                self.assertEqual(tips(self.draw(indi("C", *lines, *OLD)))[1][0], "Otto Lindberg" + " Jr." * (len(lines) == 2 and "J" in lines[0]))
        for lines in (("1 BIRT", "2 DATE 1850", "3 PHRASE aft", "4 CONC er 1850"), (*born(), "1 DEAT", "2 DATE BET 2020 AND", f"3 CONC  {TODAY.year + 20}")):
            with self.subTest(lines=lines):
                self.assert_no_secret(self.draw(self.zelma(*lines), person="SLEPENS"))

    def test_odd_names_give_a_poster_in_a_short_time(self):
        def family(name):
            return [indi("C", "Celma /Kalna/", *old(1890)), indi("A", name, *OLD), indi("B", "Berta /Kalna/", *OLD), indi("D", name, *OLD), fam("F", *members("A", "B", "C")), fam("G", *members("D", "", "A"))]

        start = time.process_time()
        for label, name in (("one word", "Ā" * 5000 + " /Kalns/"), ("syllables", "kala" * 2000 + " /Kalns/"), ("many words", "Kalns " * 2000 + "/Mill/"), ("words of the surname", "Ada /" + "Kalns " * 2000 + "/"), ("hyphens", "Ada /" + "Mill-" * 2000 + "/"),
                            ("surname", "Ada /" + "K" * 5000 + "/"), ("no letters", "\u200f\u202e"), ("no width", "Ada /\u200f\u202e/"), ("accent", "\u0301 /\u0301/"), ("none", None), ("empty", "//"), ("right to left", "משה /כהן/")):
            with self.subTest(label=label):
                page = self.draw(*family(name), flags=("--focus", "C"))
                self.assertEqual(len(tips(page)), 5)
                whole = " ".join((name or "").replace("/", " ").split())
                if whole.isprintable() and len(whole) > 5 and whole.isascii():
                    self.assertEqual(tips(page)[2][0], whole)
                # The footer and the legend cut a very long name, so it stays on the paper.
                self.assertLess(max(map(len, re.findall(r'class="f[hs]"[^>]*>([^<]*)<', page))), 300)
                self.assertRegex(self.draw(*family(name), person="A"), r'class="fr(?: fi)?"[^>]*>[^<]+<')
        page = self.draw(*family("Ada /" + "K" * 300 + "/"))
        for x, size, text in re.findall(r'<text x="([\d.]+)"[^>]* class="fs" font-size="([\d.]+)" text-anchor="start">([^<]*)', page):
            self.assertLess(float(x) + ancestor_fan.em(text, "s") * float(size), ancestor_fan.PAGE_W - 60, text)
        for title in (" ", "\u200f", "Ā" * 5000, ""):
            with self.subTest(title=title[:3]):
                self.draw(*family("Ada /Mill/"), flags=("--title", title))
        self.assertLess(time.process_time() - start, 60)

    def test_one_very_long_name_does_not_make_the_other_names_small(self):
        def sizes(father):
            page = self.draw(*ancestors(3, name=lambda n: father if n == 2 else f"Vārds{n} /Kalns{n}/"), person="P1")
            found = {int(n): float(size) for n, size in re.findall(r'data-a="(\d+)"(?:(?!data-a=).)*?class="fn" font-size="([\d.]+)"', page, re.S)}
            self.assertEqual(tips(page)[2][0], " ".join(father.replace("/", " ").split()))
            return found
        plain = sizes("Vārds2 /Kalns2/")
        for name in ("Wilhelmine Auguste Friederike Charlotte Dorothea /von Kalnberg zu Altenmill und Neumill/", "Ada /" + "K" * 300 + "/", "Kalns " * 150 + "/Mill/", "Ada /" + "Kalns-" * 30 + "Mill/"):
            with self.subTest(name=name[:20]):
                found = sizes(name)
                self.assertIn(2, found)
                self.assertEqual(set(plain), set(found))
                self.assertGreater(min(found[n] / plain[n] for n in plain if n != 2), 0.85)
        self.assertIn("Names made shorter: 1 cut short.", self.out)

    def test_hostile_names_stay_text(self):
        name = "</script><script>alert(1)</script><img src=x onerror=alert(2)> {0} {title} %s & \" ' \u2028 /<b>Kalns/"
        for target in ("fan.html", "fan.svg"):
            page = self.draw(indi("C", name, *old(1890)), indi("A", name, "1 BIRT", "2 DATE 1851", "2 PLAC <i onload=x>"), fam("F", *members("A", "", "C")), flags=("--title", "</title><script>x</script>"), name=target)
            self.assertEqual(page.count("<script"), 2 if target == "fan.html" else 0)
            self.assertNotRegex(page, r"<(?:img|b>Kalns|i )")
        import xml.etree.ElementTree as ElementTree
        ElementTree.fromstring(page.encode("utf-8"))

    # The chart

    def test_ten_rings_of_sectors_lie_inside_the_circle(self):
        page = self.draw(*ancestors(11), person="P1")
        found = sectors(page)
        self.assertEqual(sorted(found), list(range(2, 2 ** 11)))
        self.assertEqual({n: lines[0] for n, lines in tips(page).items()}, {n: f"Vārds{n} Uzvārds{n}" for n in range(1, 2 ** 11)})
        self.assertIn("beyond ring 10", self.out)
        for ring in range(1, 11):
            row = sorted((start, end) for r, start, end in found.values() if r == ring)
            self.assertEqual(len(row), 2 ** ring)
            self.assertTrue(all(one[1] < two[0] + 1e-3 for one, two in zip(row, row[1:])), ring)
        for number, (ring, start, end) in found.items():
            self.assertEqual(ring, number.bit_length() - 1)
            if ring > 1:  # The parents stand behind their child.
                middle, (_, low, high) = (start + end) / 2, found[number // 2]
                self.assertTrue(low <= middle <= high or low <= middle + 2 * math.pi <= high or low <= middle - 2 * math.pi <= high, number)
        # The father's side lies on the left.
        self.assertLess(found[2][1], math.pi / 2)
        self.assertGreater(found[3][1], math.pi - 0.1)
        self.assertEqual(max(r for r, *_ in sectors(self.draw(*ancestors(5), person="P1", flags=("--generations", "3"))).values()), 3)

    def test_cousins_who_marry_give_one_mark_in_each_place(self):
        people = {"C": 1890, "A": 1860, "B": 1861, "D": 1830, "E": 1831, "G": 1800, "H": 1801, "K": 1770}
        records = [indi(x, f"{x}da /Kalns/", *old(year)) for x, year in people.items()]
        # The parents of @A@ and @B@ are children of @G@ and @H@. @K@ is the father of @G@.
        records += [fam("F1", *members("A", "B", "C")), fam("F2", *members("D", "", "A")), fam("F3", *members("", "E", "B")), fam("F4", *members("G", "H", "D", "E")), fam("F5", *members("K", "", "G"))]
        page = self.draw(*records)
        places = {n: lines[0][0] for n, lines in tips(page).items() if lines[0] != "?"}
        self.assertEqual(places, {1: "C", 2: "A", 3: "B", 4: "D", 7: "E", 8: "G", 9: "H", 14: "G", 15: "H", 16: "K", 28: "K"})
        self.assertIn("Also stands as: mother's mother's father", tips(page)[8])
        self.assertEqual(set(re.findall(r'data-a="(\d+)"[^>]* data-t="(\d+)"', page)), {("8", "14"), ("14", "8"), ("9", "15"), ("15", "9"), ("16", "28"), ("28", "16")})
        self.assertIn("1 = Gda Kalns; 2 = Hda Kalns.", " ".join(re.findall(r">([^<>]+)</text>", page)))
        self.assertIn("Known ancestors: 7", page)
        self.assertRegex(self.out, r"Mark 1: @G@ Gda Kalns stands in 2 places")

    def test_adoption_and_a_disputed_parent_get_a_dashed_edge(self):
        dashed = 'stroke-dasharray="7 4"'
        people = [indi(x, f"{x}da /Kalna/", *OLD) for x in "ABDE"]
        families = [fam("F", *members("A", "B", "C")), fam("G", *members("D", "E", "C"))]
        for links, father, dashes, note in ((("1 FAMC @F@", "2 PEDI adopted"), "A", 2, "adoptive or foster"), (("1 FAMC @F@", "2 STAT challenged"), "A", 2, "as disputed"),
                                            (("1 FAMC @F@", "2 PEDI ADOPTED", "1 FAMC @G@", "2 PEDI BIRTH"), "D", 0, ""), (("1 FAMC @F@", "2 PEDI adopted", "1 FAMC @G@"), "D", 0, ""),
                                            (("1 FAMC @F@", "2 STAT disproven", "1 FAMC @G@"), "D", 0, "")):
            with self.subTest(links=links):
                page = self.draw(indi("C", "Celma /Kalna/", *old(1890), *links), *people, *(families if len(links) != 2 else families[:1]))
                self.assertEqual((tips(page)[2][0][0], page.count(dashed)), (father, dashes))
                self.assertIn(note, page)
                self.assertRegex(self.out, "with a dashed edge" if dashes else r"follows @G@ .*Not followed: @F@")

    DASHED = 'stroke-dasharray="7 4"'
    COUPLES = [indi("A", "Aldis /Kalns/", *OLD, "1 SEX M"), indi("B", "Berta /Kalna/", *OLD, "1 SEX F"), indi("D", "Dāvids /Liepa/", *OLD, "1 SEX M"), indi("E", "Elza /Liepa/", *OLD, "1 SEX F")]

    def test_the_chart_follows_the_birth_family_before_each_other_family(self):
        for child, link in ((("1 FAMC @F@", "2 PEDI foster", "1 FAMC @G@"), ()), (("1 FAMC @F@", "2 PEDI STEP", "1 FAMC @G@", "2 PEDI birth"), ()), (("1 FAMC @F@", "2 PEDI sealing"), ()), ((), ("2 _FREL Foster", "2 _MREL Foster")),
                            ((), ("2 _FREL Step", "2 _MREL Natural")), ((), ("2 _FREL Natural", "2 _MREL Adopted"))):
            with self.subTest(child=child, link=link):
                page = self.draw(indi("C", "Celma /Kalna/", *old(1890), *child), *self.COUPLES, fam("F", *members("A", "B", "C"), *link), fam("G", *members("D", "E", "C")))
                self.assertEqual([tips(page)[n][0] for n in (2, 3)], ["Dāvids Liepa", "Elza Liepa"])
                self.assertNotIn(self.DASHED, page)
                self.assertRegex(self.out, r"the chart follows @G@ .*Not followed: @F@ \(")

    def test_a_lone_foster_or_step_family_is_drawn_and_named(self):
        nobody, foster, step = "", "Not a birth parent: Foster family.", "Not a birth parent: Step-parent."
        whole = "no birth family. The chart follows @F@ ({}) with a dashed edge."
        for child, link, father, mother, note in (
                (("2 PEDI foster",), (), foster, foster, whole.format("foster")), (("2 PEDI Step",), (), step, step, whole.format("step")), ((), ("2 _FREL Foster", "2 _MREL Foster"), foster, foster, whole.format("foster")),
                (("2 PEDI sealing",), (), "No birth link recorded.", "No birth link recorded.", whole.format("no birth link recorded")), ((), ("2 _FREL Step", "2 _MREL Natural"), step, nobody, "one parent in @F@ is no birth parent (step), and has a dashed edge."),
                ((), ("2 _FREL Natural", "2 _MREL Foster"), nobody, foster, "one parent in @F@ is no birth parent (foster), and has a dashed edge.")):
            with self.subTest(child=child, link=link):
                page = self.draw(indi("C", "Celma /Kalna/", *old(1890), "1 FAMC @F@", *child), *self.COUPLES[:2], fam("F", *members("A", "B", "C"), *link))
                self.assertEqual([lines[-1] if len(lines) > 4 else "" for n in (2, 3) for lines in [tips(page)[n]]], [father, mother])
                self.assertEqual(page.count(self.DASHED), bool(father) + bool(mother))
                self.assertIn("A dashed edge: no birth link recorded (adoptive, foster or step-parent)", " ".join(re.findall(r">([^<>]+)</text>", page)))
                self.assertIn("@C@ Celma Kalna: " + note, self.out)
        # An adoption keeps its words.
        page = self.draw(indi("C", "Celma /Kalna/", *old(1890), "1 FAMC @F@", "2 PEDI adopted"), *self.COUPLES[:2], fam("F", *members("A", "B", "C")))
        self.assertIn("A dashed edge: adoptive parents, or a link that is disputed.", page)

    def test_an_adoption_event_marks_the_parents_that_it_names(self):
        def poster(*lines, listed=("C",)):
            return self.draw(indi("C", "Celma /Kalna/", *old(1890), *lines), *self.COUPLES, fam("F", *members("A", "B", *listed)), fam("G", *members("D", "E")))
        home, event = "1 FAMC @F@", ("1 ADOP", "2 FAMC @F@")
        plain = poster(home)
        adopted = "Not a birth parent: adopted"
        for lines, father, mother in (((home, *event), 1, 1), ((home, *event, "3 ADOP BOTH"), 1, 1), ((home, *event, "3 ADOP HUSB"), 1, 0), ((home, *event, "3 ADOP Wife"), 0, 1), ((home, "2 PEDI birth", *event), 0, 0),
                                      ((home, "2 PEDI birth", *event, "3 ADOP HUSB"), 1, 0), ((home, "1 ADOP"), 0, 0), ((home, "1 ADOP N", "2 FAMC @F@"), 0, 0), ((home, *event, "2 RESN privacy"), 0, 0), (event, 1, 1)):
            with self.subTest(lines=lines):
                page = poster(*lines, listed=() if lines == event else ("C",))
                self.assertEqual([len(tips(page)[n]) > 4 for n in (2, 3)], [bool(father), bool(mother)], adopted)
                self.assertEqual(page.count(self.DASHED), father + mother)
                if father + mother == 0:
                    self.assertEqual(page, plain)
                else:
                    self.assertRegex(self.out, r"@C@ Celma Kalna: [^\n]*\(adopted\)")
        # The birth family comes first, also when the adoption is confidential.
        for lines in ((home, *event, "1 FAMC @G@"), (home, *event, "2 RESN confidential", "1 FAMC @G@"), (*event, "1 FAMC @G@")):
            with self.subTest(lines=lines):
                page = poster(*lines, listed=())
                self.assertEqual((tips(page)[2][0], page.count(self.DASHED)), ("Dāvids Liepa", 0))

    def test_a_disputed_link_that_is_no_birth_link_tells_both(self):
        dispute = "The file marks the link to this parent as disputed."
        for word, note, kind in (("adopted", "Not a birth parent: the file gives an adoptive or foster family.", "adopted"), ("foster", "Not a birth parent: Foster family.", "foster"), ("sealing", "No birth link recorded.", "no birth link recorded")):
            for lines, link in ((("2 STAT challenged", f"2 PEDI {word}"), ()), ((f"2 PEDI {word}", "2 STAT CHALLENGED"), ())):
                with self.subTest(lines=lines):
                    page = self.draw(indi("C", "Celma /Kalna/", *old(1890), "1 FAMC @F@", *lines), *self.COUPLES[:2], fam("F", *members("A", "B", "C"), *link))
                    self.assertEqual([tips(page)[n][-2:] for n in (2, 3)], [[note, dispute]] * 2)
                    self.assertIn(f"The chart follows @F@ ({kind}, challenged) with a dashed edge.", self.out)

    def born(self, date: str, *flags: str) -> tuple[str, str]:
        """Return the years in the centre and the line for the birth of a dead person with this birth date."""
        page = self.draw(indi("C", "Celma /Kalna/", "1 BIRT", f"2 DATE {date}", "1 DEAT Y"), flags=flags)
        return " ".join(text for text in re.findall(r">([^<>]+)</text>", page) if re.search(r"\d{2}", text) and text.startswith("b. ")), next((line for line in tips(page)[1] if line.startswith("Birth")), "")

    def test_a_year_that_is_not_exact_keeps_a_word_for_it(self):
        for date, years, wanted in (("FROM 1850", "from 1850", ""), ("TO 1850", "to 1850", ""), ("BEF 1850", "bef. 1850", ""), ("AFT 1850", "aft. 1850", ""), ("BET 1850 AND 1860", "c. 1855", "between 1850 and 1860"), ("FROM 1850 TO 1860", "c. 1855", "between 1850 and 1860"),
                                    ("1850-1860", "c. 1855", "between 1850 and 1860"), ("BEF @#DJULIAN@ 1 MAY 1850", "bef. 1850", ""), ("since 1850", "aft. 1850", ""), ("с 1850", "from 1850", ""), ("> 1850", "aft. 1850", ""), ("not later than 1850", "to 1850", ""),
                                    ("(about 1850)", "c. 1850", ""), ("INT 1850 (told after 1912)", "c. 1850", ""), ("1850s", "c. 1850", ""), ("EST 1850", "c. 1850", ""), ("12 MAR 1850", "1850", ""), ("1850/60", "1850", "")):
            with self.subTest(date=date):
                self.assertEqual(self.born(date), ("b. " + years, "Birth: " + (wanted or years)))

    def test_a_year_with_two_numbers_keeps_both(self):
        for date, years, wanted in (("12 FEB 1731/32", "1731/32", ""), ("1731/2", "1731/2", ""), ("ABT 1699/00", "c. 1699/00", ""), ("BET 1731/32 AND 2 FEB 1739/40", "c. 1735", "between 1731/32 and 1739/40")):
            with self.subTest(date=date):
                self.assertEqual(self.born(date), ("b. " + years, "Birth: " + (wanted or years)))

    def test_a_year_of_another_calendar_is_named_and_stays_out_of_the_lifespan(self):
        for date, wanted in (("@#DHEBREW@ 1 TSH 5700", "5700 (Hebrew calendar)"), ("BEF @#DHEBREW@ 5700", "bef. 5700 (Hebrew calendar)"), ("@#DFRENCH R@ 11 NIVO 6", "6 (French Republican calendar)"), ("FRENCH_R 1 VEND 12", "12 (French Republican calendar)")):
            with self.subTest(date=date):
                self.assertEqual(self.born(date), ("", "Birth: " + wanted))
        self.assertEqual(self.born("@#DISLAMIC@ 1300"), ("", ""))
        # A baptism with an ordinary year gives the lifespan.
        page = self.draw(indi("C", "Celma /Kalna/", "1 BIRT", "2 DATE @#DHEBREW@ 5610", "1 CHR", "2 DATE 1850", "1 DEAT Y"))
        self.assertIn(">bap. 1850<", page)
        page = self.draw(self.zelma("1 BIRT", "2 DATE @#DHEBREW@ 1 TSH 5750"), person="SLEPENS")
        self.assertNotIn("5750", page)

    def test_one_disproven_parent_is_left_out_and_the_other_stays(self):
        page = self.draw(indi("C", "Child /Test/", "1 DEAT Y", "1 FAMC @F1@", "2 _FREL disproven"), indi("I2", "Wrong /Father/", "1 DEAT Y"), indi("I3", "Actual /Mother/", "1 DEAT Y"), fam("F1", *members("I2", "I3", "C")))
        self.assertEqual({n: lines[0] for n, lines in tips(page).items()}, {1: "Child Test", 2: "?", 3: "Actual Mother"})
        self.assertIn("the link to one parent in @F1@ is disproven. The chart leaves this parent out.", self.out)

    def test_a_person_with_disproven_parents_only_is_not_called_a_person_without_parents(self):
        gone, none = "The file marks the recorded parents as disproven.", "No parents are recorded for this person."
        def poster(*lines, first=None, flags=()):
            return self.draw(first or indi("C", "Celma /Kalna/", *old(1890), *lines), *self.COUPLES[:2], fam("F", *members("A", "B")), person="SLEPENS" if first else "C", flags=flags)
        page = poster("1 FAMC @F@", "2 STAT disproven")
        self.assertIn(f">{gone}</text>", page)
        self.assertEqual(tips(page)[1][-1], gone)
        self.assertNotIn("No parents are recorded", page + self.out)
        self.assertIn(f"  {gone} The poster shows the centre alone.", self.out)
        page = poster()
        self.assertIn(f">{none}</text>", page)
        self.assertIn(f"  {none} The poster shows the centre alone.", self.out)
        page = poster(first=self.zelma(*born(), "1 FAMC @F@", "2 STAT disproven"))
        self.assertNotIn("disproven", page + self.out)
        for lang, texts in ancestor_fan.WORDS.items():
            self.assertIn(texts["disproven"], poster("1 FAMC @F@", "2 STAT disproven", flags=("--lang", lang)))

    def test_a_loop_through_a_foster_link_leaves_only_this_link_out(self):
        aldis, ilze = indi("A", "Aldis /Kalns/", *OLD, "1 SEX M"), indi("I", "Ilze /Kalna/", *old(1880))
        families = [fam("F1", *members("A", "", "I")), fam("F2", *members("I"))]
        for lines in (("1 FAMC @F2@", "2 PEDI foster"), ("1 FAMC @F2@", "2 PEDI adopted"), ("1 ADOP", "2 FAMC @F2@")):
            with self.subTest(lines=lines):
                page = self.draw("\n".join([aldis, *lines]), ilze, *families, person="I")
                self.assertEqual({n: line[0] for n, line in tips(page).items()}, {1: "Ilze Kalna", 2: "Aldis Kalns", 3: "?"})
                self.assertNotIn("ancestor of itself", self.out)
                self.assertIn("@A@ Aldis Kalns: no parent family is followed. The file gives @F2@ (no birth link, makes a loop).", self.out)
                page = self.draw("\n".join([aldis, *lines]), ilze, *families, person="A")
                self.assertEqual(list(tips(page)), [1])
                self.assertIn(">The file names other parents (adoptive or disputed). They are not drawn.</text>", page)
                self.assertNotIn("No parents are recorded", page + self.out)
        # The birth family comes first, and only the stepmother is left out.
        gusts = indi("G", "Gusts /Kalns/", *old(1815), "1 SEX M")
        page = self.draw(aldis, ilze, gusts, families[0], fam("F2", *members("G", "I", "A"), "2 _FREL Natural", "2 _MREL Step"), person="A")
        self.assertEqual({n: line[0] for n, line in tips(page).items()}, {1: "Aldis Kalns", 2: "Gusts Kalns", 3: "?"})
        self.assertIn("the link to one parent in @F2@ is no birth link and makes a loop. The chart leaves this parent out.", self.out)
        # The poster of a hidden person is the poster without this link.
        def poster(*lines):
            return self.draw(self.zelma(*born(), *lines), indi("K", "Klāvs /Kalns/", *OLD), fam("F1", *members("SLEPENS", "", "K")), fam("F2", *members("K")), person="SLEPENS") + self.out
        self.assertEqual(poster("1 FAMC @F2@", "2 PEDI foster"), poster())
        self.draw(aldis + "\n1 FAMC @F2@", ilze, *families, person="I")
        self.assertIn("is an ancestor of itself in the file", self.out)

    def test_the_chart_does_not_follow_a_disproven_parent(self):
        def poster(*lines, link=()):
            return self.draw(indi("C", "Celma /Kalna/", *old(1890), *lines), *self.COUPLES[:2], fam("F", *members("A", "B", "C"), *link))
        for link, father, mother in ((("2 _FREL Disproven", "2 _MREL Natural"), "?", "Berta Kalna"), (("2 _MREL disproven",), "Aldis Kalns", "?")):
            with self.subTest(link=link):
                page = poster("1 FAMC @F@", link=link)
                self.assertEqual([tips(page)[n][0] for n in (2, 3)], [father, mother])
                self.assertNotIn(self.DASHED, page)
                self.assertIn("@C@ Celma Kalna: the link to one parent in @F@ is disproven. The chart leaves this parent out.", self.out)
        for lines, link in ((("1 FAMC @F@", "2 STAT Disproven"), ()), (("1 FAMC @F@", "2 STAT disproven", "1 ADOP", "2 FAMC @F@"), ()), ((), ("2 _FREL Disproven", "2 _MREL Disproven"))):
            with self.subTest(lines=lines, link=link):
                self.assertEqual(list(tips(poster(*lines, link=link))), [1])
                self.assertIn("no parent family is followed. The file gives @F@ (disproven).", self.out)
        self.assertEqual(tips(poster("1 FAMC @F@", "2 STAT disproven", "1 FAMC @F@"))[2][0], "Aldis Kalns")

    def test_a_link_of_a_hidden_person_stays_out_of_the_poster_and_the_summary(self):
        def poster(child=(), link=()):
            return self.draw(self.zelma(*born(), "1 FAMC @F@", *child), *self.COUPLES, fam("F", *members("A", "B"), "1 CHIL @SLEPENS@", *link), person="SLEPENS")
        plain, quiet = poster(), self.out
        self.assert_no_secret(plain)
        for child, link in ((("2 PEDI adopted",), ()), (("2 PEDI foster",), ()), (("2 PEDI step", "2 STAT challenged"), ()), ((), ("2 _FREL Step", "2 _MREL Natural"))):
            with self.subTest(child=child, link=link):
                self.assertEqual((poster(child, link), self.out), (plain, quiet))
        for child in (("1 ADOP", "2 FAMC @F@"), ("1 ADOP", "2 FAMC @F@", "3 ADOP WIFE", "2 NOTE piezīme")):
            with self.subTest(child=child):
                self.assertEqual((poster(child), self.out), (plain, quiet))
        # An adoption that only the event names, and a disproven link, leave the poster of a person without parents.
        nothing, *others = [self.draw(self.zelma(*born(), *lines), *self.COUPLES[:2], fam("F", *members("A", "B")), person="SLEPENS") + self.out for lines in ((), ("1 ADOP", "2 FAMC @F@"), ("1 FAMC @F@", "2 STAT disproven"))]
        self.assertEqual(others, [nothing, nothing])
        self.draw(self.zelma(*born(), "1 FAMC @F@", "2 PEDI foster", "1 FAMC @G@"), *self.COUPLES, fam("F", *members("A", "B")), fam("G", *members("D", "E")), person="SLEPENS")
        self.assertRegex(self.out, r"@SLEPENS@ \(private\): the file names more than one parent family\. The chart follows @G@\.")
        self.assertNotIn("foster", self.out)

    def test_a_parent_stands_on_the_poster_however_the_file_names_the_link(self):
        child = indi("C", "Celma /Kalna/", *old(1890), "1 FAMC @F@")
        man, woman = indi("A", "Aldis /Kalns/", *OLD, "1 SEX M", "1 FAMS @F@"), indi("B", "Berta /Kalna/", *OLD, "1 SEX F", "1 FAMS @F@")
        for lines, wanted in (((), {2: "Aldis Kalns", 3: "Berta Kalna"}), (("1 WIFE @B@",), {2: "Aldis Kalns", 3: "Berta Kalna"}), (("1 PART @B@", "1 PART @A@"), {2: "Aldis Kalns", 3: "Berta Kalna"}),
                              (("1 HUSB @A@", "1 WIFE @A@", "1 WIFE @B@"), {2: "Aldis Kalns", 3: "Berta Kalna"}), (("1 HUSB @B@", "1 WIFE @A@"), {2: "Aldis Kalns", 3: "Berta Kalna"})):
            with self.subTest(lines=lines):
                page = tips(self.draw(child, woman, man, fam("F", *lines)))
                self.assertEqual({n: page[n][0] for n in (2, 3)}, wanted)
        page = tips(self.draw(child, woman, fam("F", "1 HUSB @B@", "1 WIFE @B@")))
        self.assertEqual({n: lines[0] for n, lines in page.items()}, {1: "Celma Kalna", 2: "?", 3: "Berta Kalna"})
        # A loop ends the line with a message.
        self.draw(child, man, fam("F", *members("A", "", "C")), fam("G", *members("C", "", "A")))
        self.assertIn("is an ancestor of itself in the file, through @A@", self.out)

    # The page as a whole

    def test_all_languages_have_all_texts(self):
        def fields(texts):
            return {key: fields(value) if isinstance(value, dict) else sorted(re.findall(r"\{(\w+)\}", value)) if isinstance(value, str) else len(value) for key, value in texts.items()}

        self.assertEqual(set(ancestor_fan.WORDS), set(family_tree.LANGUAGES))
        self.assertEqual(set(ancestor_fan.MONTHS), set(family_tree.LANGUAGES))
        for lang, texts in ancestor_fan.WORDS.items():
            with self.subTest(lang=lang):
                self.assertEqual(fields(texts), fields(ancestor_fan.WORDS["en"]))
                self.assertEqual(len(ancestor_fan.MONTHS[lang].split()), 12)
                page = self.draw(*ancestors(2), person="P1", flags=("--lang", lang))
                self.assertIn(f'<html lang="{lang}">', page)
                self.assertNotRegex(words(page), r"\{\w*\}|None")
                page = self.draw(indi("C", "Celma /Kalna/", *old(1890), "1 FAMC @F@", "2 PEDI foster"), *self.COUPLES[:2], fam("F", *members("A", "B", "C")), flags=("--lang", lang))
                self.assertIn(family_tree.TIES[lang]["Foster"], tips(page)[2][-1])
                self.assertNotIn(texts["how_dash"], page)

    def test_no_outside_address_and_the_same_page_twice(self):
        self.draw(*ancestors(6, lambda n: OLD if n % 5 else ()), person="P1")
        pages = []
        for seed in ("1", "2"):
            for name in ("fan.html", "fan.svg"):
                run = subprocess.run([sys.executable, str(ROOT / "scripts/ancestor_fan.py"), str(self.root / "in.ged"), "--person", "P1", "-o", str(self.root / name)],
                                     env={**os.environ, "PYTHONHASHSEED": seed}, capture_output=True, text=True, encoding="utf-8", timeout=120)
                self.assertEqual((run.returncode, run.stderr), (0, ""))
                page = (self.root / name).read_text(encoding="utf-8")
                self.assertEqual(set(re.findall(r"\w+://[^\s\"'<>)]+", page)) - {"http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink"}, set())
                self.assertNotRegex(page, r"@import|url\((?!#)|\bsrc=|(?<!:)href=\"(?!#)|\bfetch\(|@P\d+@")
                pages.append(re.sub(r'<text [^>]*class="fs fd"[^>]*>[^<]*', "", page))  # The month of the print.
        self.assertEqual(pages[:2], pages[2:])

    def test_a_full_poster_from_a_large_file_is_fast(self):
        others = [indi(f"X{n}", f"Cits{n} /Mill/", *OLD, "1 FAMS @Y@") for n in range(20_000)]
        many = [fam(f"Z{n}", *members("P1", "", f"X{n}")) for n in range(10_000)]
        records = [*ancestors(10), *others, fam("Y"), *many]
        start = time.process_time()
        self.draw(*records, person="P1")
        self.assertLess(time.process_time() - start, 60)
        self.assertIn("2046 ancestors", self.out)


if __name__ == "__main__":
    import unittest

    unittest.main()
