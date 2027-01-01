"""Round 20: words for a couple without a marriage in the file, and the picture in a report. All people are fictional."""
from __future__ import annotations

import html
import json
import re
import shlex
from datetime import date

from scripts import ancestor_fan, build_pdf, family_tree
from tests.test_family_tree_round17 import fam, indi
from tests.test_files_round8 import ROOT, Folder

OLD = ("1 BIRT", "2 DATE 1850", "1 DEAT", "2 DATE 1900")
WORDS = {"en": "Marriage not entered", "ru": "Брак не указан", "uk": "Шлюб не вказано", "pl": "Ślub nie wpisany", "lv": "Laulība nav ievadīta", "de": "Heirat nicht eingetragen", "es": "Matrimonio no indicado", "fr": "Mariage non indiqué"}
NO_RECORD = ("No marriage record", "Нет записи", "Немає запису", "Brak zapisu", "nav laulības", "Nav laulības", "Kein Heiratseintrag", "Sin constancia", "non documenté")


class TestTreesRound20(Folder):
    def draw(self, tool, *records: str, flags: tuple = (), name: str = "tree.html") -> str:
        source = self.root / "in.ged"
        source.write_text("\n".join(["0 HEAD", "1 CHAR UTF-8", *records, "0 TRLR", ""]), encoding="utf-8")
        code, _, err = self.run_tool(tool, source, "-o", self.root / name, *flags)
        self.assertEqual(code, 0, err)
        return html.unescape((self.root / name).read_text(encoding="utf-8"))

    def test_a_couple_without_a_marriage_in_the_file(self) -> None:
        """Q1894"""
        people = [indi(f"I{n}", f"{name} /Mill/", *OLD) for n, name in enumerate(("Jan", "Ada", "Tom", "Eva", "Ole"), 1)]
        couple = ("1 HUSB @I1@", "1 WIFE @I2@", "1 CHIL @I3@")
        for lang, words in WORDS.items():
            with self.subTest(lang=lang):
                text = self.draw(family_tree, *people, fam("F1", *couple, "1 MARB", "2 DATE 1874", "1 NOTE Married 12 Feb 1874"), flags=("--lang", lang))
                self.assertIn(words, self.shown(text))
                self.assertEqual(family_tree.LANGUAGES[lang]["Union unrecorded"], words)  # The panel takes the same word.
                for old in NO_RECORD:
                    self.assertNotIn(old, text)
        legend = self.shown(self.draw(family_tree, *people, fam("F1", *couple, "1 MARR", "2 DATE 1874"), fam("F2", "1 HUSB @I4@", "1 CHIL @I5@")))
        self.assertIn("Married", legend)
        self.assertIn("Unknown parent", legend)
        self.assertNotIn(WORDS["en"], legend)

    @staticmethod
    def shown(text: str) -> str:
        return re.sub(r"<script.*?</script>", "", text, flags=re.S)

    def test_the_picture_of_the_guide(self) -> None:
        """Q1901"""
        guide = (ROOT / "references/family-tree-pictures.md").read_text(encoding="utf-8")
        part = guide[guide.index("## Put a picture in a report"):guide.index("## Before the user shares it")]
        command = shlex.split(re.search(r"python3 scripts/ancestor_fan\.py .*", part)[0])
        self.assertEqual(command[command.index("--paper") + 1], "A4")
        self.assertEqual(command[command.index("--generations") + 1], "4")
        figure = re.search(r'<figure class="docfig">.*?</figure>', part, re.S)[0]
        self.assertRegex(figure, r'<a href="fan\.svg"><img src="fan\.svg" alt="[^"]+"></a>')
        people = [indi("I1", "Ada /Roe/", *OLD, "1 FAMC @F1@"), indi("I2", "Tom /Roe/", *OLD, "1 FAMS @F1@")]
        picture = self.draw(ancestor_fan, *people, fam("F1", "1 HUSB @I2@", "1 CHIL @I1@"), flags=("--person", "@I1@", "--paper", "A4", "--generations", "4"), name="fan.svg")
        self.assertIn("<svg", picture)
        self.assertEqual(self.check(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Roe</title></head><body>{figure}</body></html>'), (0, ""))

    def panel(self, page: str) -> list:
        return json.loads(re.search(r"const data=(\{.*?\});\n", page)[1])["people"]

    def test_the_panel_gives_the_full_date(self) -> None:
        """Q1902"""
        # The date in the file, the years on the sheet and the text of the panel.
        for value, year, full in (("3 MAY 1850", "1850", "3 May 1850"), ("MAY 1850", "1850", "May 1850"), ("1850-05-03", "1850", "3 May 1850"), ("25/12/1850", "1850", "25 December 1850"),
                                  ("BEF 3 MAY 1850", "bef. 1850", "bef. 3 May 1850"), ("AFT 3 MAY 1850", "aft. 1850", "aft. 3 May 1850"), ("@#DGREGORIAN@ 3 MAY 1850", "1850", "3 May 1850"),
                                  ("ABT 1820", "c. 1820", None), ("1850", "1850", None), ("05/06/1850", "1850", None), ("BET 3 MAY 1850 AND 4 JUN 1851", "1850–1851", None),
                                  ("3 FEB 1750/51", "1750/51", None), ("@#DJULIAN@ 3 MAY 1850", "1850", None), ("JULIAN 3 MAY 1850", "1850", None), ("INT 3 MAY 1850 (after the harvest)", "int. 1850", None)):
            with self.subTest(value=value):
                page = self.draw(family_tree, indi("I1", "Jan /Mill/", "1 BIRT", f"2 DATE {value}", "1 DEAT Y"), indi("I2", "Ada /Mill/", "1 BIRT", "2 DATE 1801", "1 DEAT", f"2 DATE {value}"))
                born, died = self.panel(page)
                self.assertEqual((born["born"], born.get("bornFull")), (year, full))
                self.assertEqual((died["died"], died.get("diedFull")), (year, full))
                self.assertIn(year, self.shown(page))
                self.assertNotIn(full or "3 May", self.shown(page))
        # A hidden person has no date in the page.
        page = self.draw(family_tree, indi("I1", "Jan /Mill/", "1 BIRT", "2 DATE 3 MAY 1850", "1 DEAT Y"), indi("I2", "Ada /Mill/", "1 BIRT", "2 DATE 7 AUG 1996"))
        self.assertNotIn("1996", page)
        self.assertNotIn("August", page)

    def test_the_full_date_in_each_language(self) -> None:
        """Q1902"""
        full = {"en": "3 May 1850", "ru": "3 мая 1850", "uk": "3 травня 1850", "pl": "3 maja 1850", "lv": "1850. gada 3. maijs", "de": "3. Mai 1850", "es": "3 de mayo de 1850", "fr": "3 mai 1850"}
        for lang, words in full.items():
            with self.subTest(lang=lang):
                people = self.panel(self.draw(family_tree, indi("I1", "Jan /Mill/", "1 BIRT", "2 DATE 3 MAY 1850", "1 DEAT", "2 DATE BEF JUN 1901"), flags=("--lang", lang)))
                self.assertEqual(people[0]["bornFull"], words)
                # After a word such as "before", a month alone needs a case in some languages.
                self.assertEqual("diedFull" in people[0], lang in ("en", "de", "es", "fr"))

    def test_the_sides_of_the_round_poster(self) -> None:
        """Q1896"""
        def line(side: str, count: int) -> list[str]:
            """One side with `count` generations, two parents each."""
            records, rows = [], [f"{side}1"]
            for _ in range(count):
                rows, children = [f"{child}{letter}" for child in rows for letter in "AB"], rows
                for child, *pair in zip(children, rows[::2], rows[1::2]):
                    records.append(fam(f"F{child}", f"1 HUSB @{pair[0]}@", f"1 WIFE @{pair[1]}@", f"1 CHIL @{child}@"))
                records += [indi(name, f"Jan {name.title()} /Borekowski/", *OLD) for name in rows]
            return records
        root = [indi("C", "Jan /Mill/", *OLD), indi("X1", "Tom /Mill/", *OLD), indi("Y1", "Eva /Mill/", *OLD), fam("F0", "1 HUSB @X1@", "1 WIFE @Y1@", "1 CHIL @C@")]
        for father, mother, kept in ((3, 3, True), (4, 0, False), (0, 4, False)):
            with self.subTest(father=father, mother=mother):
                page = self.draw(ancestor_fan, *root, *line("X", father), *line("Y", mother), flags=("--person", "@C@"))
                self.assertEqual("side is on the left" in page, kept)
                self.assertIn("Start with the person in the centre.", page)

    def test_an_open_date_is_no_known_year(self) -> None:
        """Q1895"""
        for value, poster, sheet in (("BEF 1795", "bef. 1795", "bef. 1795"), ("1795", "1795", "1795"), ("AFT 1795", "aft. 1795", "aft. 1795"), ("BET 1790 AND 1795", "between 1790 and 1795", "1790–1795"), ("TO 1795", "to 1795", "to 1795"), ("FROM 1795", "from 1795", "from 1795")):
            with self.subTest(value=value):
                records = (indi("I1", "Jan /Mill/", "1 BIRT", "2 DATE 1850", "1 DEAT Y"), indi("I2", "Tom /Mill/", "1 BIRT", f"2 DATE {value}", "1 DEAT Y"), fam("F1", "1 HUSB @I2@", "1 CHIL @I1@"))
                self.assertRegex(self.draw(ancestor_fan, *records, flags=("--person", "@I1@"), name="fan.html"), rf"Earliest year: {re.escape(poster)}\s+·")
                self.assertEqual(re.findall(r'class="range"[^>]*>([^<]*)<', self.draw(family_tree, *records)), [sheet, "1850"])
        # Beside exact years the range stays, and an exact year counts before an open one of the same number.
        for first, second, sheet in (("ABT 1820", "1825", "1820–1825"), ("BEF 1795", "1810", "bef. 1795–1810"), ("TO 1795", "1810", "to 1795–1810"), ("1795", "AFT 1810", "1795–aft. 1810"), ("AFT 1795", "1810", "1795–1810"), ("1795", "BEF 1810", "1795–1810"),
                                     ("BEF 1795", "1790", "1790–1795"), ("BET 1790 AND 1800", "1810", "1790–1810"), ("1795", "FROM 1801 TO 1810", "1795–1810"), ("ABT 1820", "1820", "1820"), ("BEF 1820", "1820", "1820")):
            with self.subTest(first=first, second=second):
                records = (indi("I1", "Jan /Mill/", "1 BIRT", "2 DATE 1850", "1 DEAT Y"), indi("I2", "Tom /Mill/", "1 BIRT", f"2 DATE {first}", "1 DEAT Y"), indi("I3", "Eva /Mill/", "1 BIRT", f"2 DATE {second}", "1 DEAT Y"),
                           fam("F1", "1 HUSB @I2@", "1 WIFE @I3@", "1 CHIL @I1@"))
                self.assertEqual(re.findall(r'class="range"[^>]*>([^<]*)<', self.draw(family_tree, *records)), [sheet, "1850"])
                if second == "1820":
                    self.assertRegex(self.draw(ancestor_fan, *records, flags=("--person", "@I1@"), name="fan.html"), r"Earliest year: 1820\s+·")

    def test_two_open_dates_in_a_row(self) -> None:
        """Q1895: the two marks do not fit on one line."""
        records = (indi("I1", "Jan /Mill/", "1 BIRT", "2 DATE 1850", "1 DEAT Y"), indi("I2", "Tom /Mill/", "1 BIRT", "2 DATE BEF 1795", "1 DEAT Y"), indi("I3", "Eva /Mill/", "1 BIRT", "2 DATE AFT 1810", "1 DEAT Y"),
                   fam("F1", "1 HUSB @I2@", "1 WIFE @I3@", "1 CHIL @I1@"))
        for lang, words in (("en", ["bef. 1795–", "aft. 1810", "1850"]), ("es", ["antes de 1795–", "después de 1810", "1850"])):
            with self.subTest(lang=lang):
                self.assertEqual(re.findall(r'class="range"[^>]*>([^<]*)<', self.draw(family_tree, *records, flags=("--lang", lang))), words)

    def test_the_sheet_gives_its_month(self) -> None:
        """Q1898"""
        today = date.today()
        one, pair = (indi("I1", "Jan /Mill/", *OLD),), (indi("I1", "Jan /Mill/", *OLD), indi("I2", "Ada /Mill/", *OLD), fam("F1", "1 HUSB @I1@", "1 WIFE @I2@", "1 MARR"))
        for lang, names in ancestor_fan.MONTHS.items():
            made = ancestor_fan.WORDS[lang]["date"].format(month=names.split()[today.month - 1], year=today.year)
            for records in (one, pair, pair + (indi("I3", "Ole /Roe/", *OLD),)):
                with self.subTest(lang=lang, people=len(records)):
                    sheet = re.search(r'<svg[^>]*id="plate".*?</svg>', self.draw(family_tree, *records, flags=("--lang", lang)), re.S)[0]
                    self.assertEqual(sheet.count(f">{made}</text>"), 1)
        page = self.draw(family_tree, *pair, indi("I3", "Ole /Roe/", "1 BIRT", "2 DATE 1996"), flags=("--show-living",))
        self.assertIn('<div id="living">', page)
        self.assertIn(f"{today.year}</text>", page)

    def test_a_living_person_keeps_the_year_only(self) -> None:
        """Q1902: with --show-living the page holds no day and no month of a person who may be living."""
        year = date.today().year
        records = (indi("I1", "Ada /Mill/", "1 BIRT", f"2 DATE 7 AUG {year - 40}"), indi("I2", "Tom /Mill/", "1 BIRT", f"2 DATE 9 SEP {year - 60}", "1 DEAT", f"2 DATE 2 FEB {year - 5}"),
                   indi("I3", "Jan /Mill/", "1 BIRT", "2 DATE 3 MAY 1850"), fam("F1", "1 HUSB @I2@", "1 CHIL @I1@"))
        page = self.draw(family_tree, *records, flags=("--show-living",))
        ada, tom, jan = self.panel(page)
        self.assertEqual((ada["born"], "bornFull" in ada, "living" in ada), (str(year - 40), False, False))
        self.assertNotIn("August", page)
        self.assertEqual((tom["bornFull"], tom["diedFull"]), (f"9 September {year - 60}", f"2 February {year - 5}"))
        self.assertEqual(jan["bornFull"], "3 May 1850")  # Too old to be living.
