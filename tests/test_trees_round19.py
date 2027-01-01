"""Round 19: the messages of both pictures name a hidden person by the line in the file, because an ID can hold a name. The search takes plain letters, and both draw on A4. The people are fictional."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from unittest import skipUnless

from tests.test_family_tree_round17 import born, fam, indi, members
from tests.test_files_round8 import Folder

from scripts import ancestor_fan, family_tree

OLD = ("1 BIRT", "2 DATE 1850", "1 DEAT", "2 DATE 1900")
PEOPLE = {name: indi(f"{name}_Example", f"{name} /Example/", *born()) for name in ("Alice", "Berta", "Clara", "Dana")}


class TestTreesRound19(Folder):
    def say(self, tool, *records: str, person: str = "", code: int = 0, flags: tuple = ()) -> str:
        """Draw the file. Return each printed line, without the name of the page."""
        self.source, page = self.root / "in.ged", self.root / f"{tool.__name__.rpartition('.')[2]}.html"
        self.source.write_text("\n".join(["0 HEAD", "1 CHAR UTF-8", *records, "0 TRLR", ""]), encoding="utf-8")
        result, out, err = self.run_tool(tool, self.source, "-o", page, *(("--person", person) if person else ()), *flags)
        self.assertEqual(result, code, err)
        if not code:
            self.assertNotIn("_Example", page.read_text(encoding="utf-8"))
        return out + err

    def line(self, ref: str) -> int:
        return next(n for n, line in enumerate(self.source.read_text(encoding="utf-8").split("\n"), 1) if line.startswith(f"0 @{ref}@ "))

    def assert_no_names(self, text: str, *names: str) -> None:
        for name in names or PEOPLE:
            self.assertNotIn(name, text)

    def test_a_wrong_id_gives_ids_of_shown_people_only(self):
        for tool in (family_tree, ancestor_fan):
            with self.subTest(tool=tool.__name__):
                text = self.say(tool, PEOPLE["Alice"], indi("K1", "Karl /Lind/", *OLD), PEOPLE["Berta"], person="nobody", code=2)
                self.assertIn("no person has the ID nobody. The IDs in this file look like @K1@.", text)
                self.assert_no_names(text)
                text = self.say(tool, PEOPLE["Alice"], person="nobody", code=2)
                self.assertIn("no person has the ID nobody. Look for the lines that end in INDI: the ID stands before this word.", text)
                self.assert_no_names(text)
                self.assertIn("look like @Alice_Example@.", self.say(tool, PEOPLE["Alice"], person="nobody", code=2, flags=("--show-living",)))

    def test_the_example_for_the_person_in_the_centre(self):
        self.assertIn("for example --person @K1@.", self.say(ancestor_fan, PEOPLE["Alice"], indi("K1", "Karl /Lind/", *OLD), code=2))
        text = self.say(ancestor_fan, PEOPLE["Alice"], code=2)
        self.assertIn("name the person in the centre with --person @ID@. The ID stands before INDI in the file.", text)
        self.assert_no_names(text)

    def test_a_family_of_a_hidden_person_is_named_by_its_line(self):
        """The ID of a family can hold the names of the couple."""
        home = fam("Alice_and_Berta", "1 HUSB @K1@", "1 WIFE @Alice_Example@", "1 WIFE @Berta_Example@", "1 CHIL @K2@")
        shown = [indi(f"K{n}", "Karl /Lind/", *OLD) for n in (1, 2, 3, 4)]
        for tool, person in ((family_tree, ""), (ancestor_fan, "K2")):
            with self.subTest(tool=tool.__name__):
                text = self.say(tool, *shown, PEOPLE["Alice"], PEOPLE["Berta"], home, person=person, code=2)
                self.assertIn(f"Error: the family at line {self.line('Alice_and_Berta')} has more than two partners. Give each", text)
                self.assert_no_names(text)
                text = self.say(tool, *shown, fam("F9", "1 HUSB @K1@", "1 WIFE @K3@", "1 WIFE @K4@", "1 CHIL @K2@"), person=person, code=2)
                self.assertRegex(text, r"Error: @F9@ \(line \d+\) has more than two partners")

    def test_a_loop_of_a_foster_link_keeps_the_family_of_a_hidden_person_secret(self):
        records = (indi("K1", "Karl /Lind/", *OLD, "1 FAMC @Alice_home@", "2 PEDI foster"), PEOPLE["Alice"],
                   fam("F1", *members("K1", "", "Alice_Example")), fam("Alice_home", *members("Alice_Example")))
        text = self.say(family_tree, *records)
        self.assertIn(f"makes a loop: @K1@ in the family at line {self.line('Alice_home')}.", text)
        self.assert_no_names(text)

    def test_the_fan_names_hidden_ancestors_by_line(self):
        """The user typed the ID of the person in the centre, so the summary can repeat it. Each other hidden person is a line."""
        start = indi("Dana_Example", "Dana /Example/", *born(), "1 FAMC @F1@")
        two = PEOPLE["Alice"] + "\n1 FAMC @F2@\n1 FAMC @F3@\n2 PEDI adopted"
        text = self.say(ancestor_fan, start, two, PEOPLE["Berta"], PEOPLE["Clara"], fam("F1", *members("Alice_Example")),
                        fam("F2", *members("Berta_Example")), fam("F3", *members("Clara_Example")), person="dana_example")
        self.assertIn("ancestors of @Dana_Example@ (private) in", text)
        self.assertIn(f"  Parent family: line {self.line('Alice_Example')} (private): the file names more than one parent family. "
                      f"The chart follows the family at line {self.line('F2')}.", text)
        self.assert_no_names(text, "Alice", "Berta", "Clara")
        # A shown person keeps the ID and the name.
        text = self.say(ancestor_fan, indi("K1", "Karl /Lind/", *OLD, "1 FAMC @F1@", "1 FAMC @Alice_home@", "2 PEDI foster"), indi("K2", "Ivo /Lind/", *OLD), PEOPLE["Alice"],
                        fam("F1", *members("K2", "", "K1")), fam("Alice_home", *members("Alice_Example")), person="K1")
        self.assertIn(f"@K1@ Karl Lind: the chart follows @F1@ (the birth family). Not followed: the family at line {self.line('Alice_home')} (foster).", text)
        self.assert_no_names(text)

    def test_a_loop_in_the_fan(self):
        text = self.say(ancestor_fan, indi("K1", "Karl /Lind/", *OLD), PEOPLE["Alice"], PEOPLE["Berta"], fam("F1", *members("Alice_Example", "", "K1")),
                        fam("F2", *members("Berta_Example", "", "Alice_Example")), fam("F3", *members("Alice_Example", "", "Berta_Example")), person="K1")
        self.assertIn(f"  Loop: line {self.line('Alice_Example')} (private) is an ancestor of itself in the file, through line {self.line('Berta_Example')}. The line stops there.", text)
        self.assert_no_names(text)

    def test_a_loop_of_birth_links_in_the_tree(self):
        """Q1755: The error names hidden people and their families by line, and shown people by ID."""
        text = self.say(family_tree, indi("K1", "Karl /Lind/", *OLD), PEOPLE["Alice"], fam("Alice_home", *members("Alice_Example", "", "K1")),
                        fam("Karl_home", *members("K1", "", "Alice_Example")), code=2)
        alice, first, second = map(self.line, ("Alice_Example", "Alice_home", "Karl_home"))
        self.assertEqual(text, f"Error: @K1@ is their own ancestor: @K1@ is a parent of the person at line {alice} in the family at line {second}, "
                               f"the person at line {alice} is a parent of @K1@ in the family at line {first}. Correct the wrong link.\n")
        text = self.say(family_tree, PEOPLE["Alice"], fam("Alice_home", *members("Alice_Example", "", "Alice_Example")), code=2)
        self.assertIn(f"Error: the person at line {self.line('Alice_Example')} is their own ancestor: ", text)
        self.assert_no_names(text)

    def test_the_title_note_gives_the_line(self):
        for tool in (family_tree, ancestor_fan):
            with self.subTest(tool=tool.__name__):
                text = self.say(tool, indi("K1", "Karl /Lind/", *OLD), PEOPLE["Alice"], person="K1", flags=("--title", "Tree of Alice Example"))
                self.assertIn(f"Note: the title names the person at line {self.line('Alice_Example')}, whom the picture hides. Choose another --title", text)
                self.assert_no_names(text)

    def test_a_repeated_id_of_a_hidden_person_or_a_family_gives_two_lines(self):
        shown, secret = indi("Alice_Example", "Alice /Example/", *OLD), indi("Alice_Example", "Alice /Example/", *OLD, "1 RESN", "2 CONC confidential")
        for tool in (family_tree, ancestor_fan):
            for records, second in (((PEOPLE["Alice"], shown), 8), ((shown, PEOPLE["Alice"]), 9), ((shown, secret), 9), ((shown, fam("Alice_Example")), 9)):
                with self.subTest(tool=tool.__name__, records=records):
                    text = self.say(tool, *records, person="K1", code=2)
                    self.assertEqual(text, f"Error: the record at line {second} repeats the ID of the record at line 3. Give one of the two records a new ID.\n")
            self.assertIn("the record at line 9 repeats the ID @Alice_Example@. Give", self.say(tool, shown, shown, person="K1", code=2))
            self.assertIn("the record at line 8 repeats the ID @Alice_Example@. Give", self.say(tool, PEOPLE["Alice"], shown, person="K1", code=2, flags=("--show-living",)))

    def test_a_hidden_person_in_two_places(self):
        """Alice stands on both sides of the fan."""
        kids = [indi(f"K{n}", "Karl /Lind/", *OLD) for n in (1, 2, 3)]
        text = self.say(ancestor_fan, *kids, PEOPLE["Alice"], fam("F1", *members("K2", "K3", "K1")), fam("F2", *members("Alice_Example", "", "K2")),
                        fam("F3", *members("Alice_Example", "", "K3")), person="K1")
        self.assert_no_names(text)

    @skipUnless(shutil.which("node"), "The search needs a JavaScript engine")
    def test_the_search_takes_plain_letters(self):
        """Q1809: a letter such as ł has no accent to take off, so the search needs a list."""
        names = ("Łucja /Wałęsa/", "Søren /Sørensen/", "Karl /Groß/", "Đuro /Ærlig/", "Işık /Œuvre/", "João /Lind/", "Пётр /Ковалёв/", "Anna /Walker/")
        self.say(family_tree, *(indi(f"K{n}", name, *OLD) for n, name in enumerate(names)))
        script = (self.root / "family_tree.html").read_text(encoding="utf-8")
        fold = re.search(r"^const letters=.*\nconst fold=.*$", script, re.M)[0]
        plain = [name.replace("/", "") for name in names]
        typed = {"walesa": [0], "lucja": [0], "WAŁĘSA": [0], "sorensen": [1], "Sørensen": [1], "gross": [2], "GROß": [2], "duro aerlig": [3], "isik oeuvre": [4],
                 "joao": [5], "ковалев": [6], "wales": [0], "walker": [7], "walk": [7]}
        ask = f"console.log(JSON.stringify({json.dumps(list(typed))}.map(q=>{json.dumps(plain)}.flatMap((n,i)=>fold(n).includes(fold(q))?[i]:[]))))"
        run = subprocess.run(["node", "-e", fold + ask], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(dict(zip(typed, json.loads(run.stdout))), typed)

    def test_both_draw_on_a4(self):
        """Q1807: A4 is the sheet of a home printer. The larger sheets and the default stay."""
        for paper, sizes in (("A4", (210, 297)), ("a4", (210, 297)), ("A3", (297, 420)), ("A0", (841, 1189))):
            with self.subTest(paper=paper):
                self.say(ancestor_fan, indi("K1", "Karl /Lind/", *OLD), person="K1", flags=("--paper", paper))
                self.assertRegex((self.root / "ancestor_fan.html").read_text(encoding="utf-8"), r"@page\s*\{\s*size:\s*%dmm %dmm" % sizes)
                self.say(family_tree, indi("K1", "Karl /Lind/", *OLD), flags=("--paper", paper))
                self.assertRegex((self.root / "family_tree.html").read_text(encoding="utf-8"), r"@page\s*\{\s*size:\s*(%d\.00mm %d\.00mm|%d\.00mm %d\.00mm)" % (*sizes, *sizes[::-1]))
        self.assertEqual((next(iter(ancestor_fan.PAPER)), next(iter(family_tree.PAPERS))), ("A4", "A4"))

    def test_a_large_tree_on_a4_names_a_larger_sheet(self):
        """Q1807: the note about small names still comes, and a small tree has none."""
        wide = [indi("K1", "Karl /Lind/", *OLD), fam("F0", *members("K1", "", *(f"C{n}" for n in range(40))))]
        for n in range(40):
            wide += [indi(f"C{n}", f"Karl{n} /Lind/", *OLD), indi(f"D{n}", f"Anna{n} /Lind/", *OLD), fam(f"F{n + 1}", *members(f"C{n}", "", f"D{n}"))]
        self.assertRegex(self.say(family_tree, *wide, flags=("--paper", "A4")), r"on A4 the names are only \d\.\d pt high, too small to read\. Use --paper A[0-3], or")
        self.assertNotIn("too small", self.say(family_tree, wide[0], flags=("--paper", "A4")))

    def test_the_sector_names_a_baptism_and_a_burial(self):
        """Q1811: the fan marks the year of a church event with the words of the tree page."""
        def event(tag, date):
            return (f"1 {tag}", f"2 DATE {date}")
        for lines, sector in (((*event("BAPM", 1801), *event("DEAT", 1860)), "bap. 1801–1860"), ((*event("CHR", 1801), *event("CREM", 1860)), "bap. 1801–crem. 1860"),
                              (event("BURI", 1860), "bur. 1860"), ((*event("CHR", 1801), "1 DEAT Y"), "bap. 1801"), ((*event("BAPM", "ABT 1801"), *event("DEAT", 1860)), "bap. c. 1801–1860"), ((*event("CHR", 1801), *event("BURI", "ABT 1860")), "bap. 1801–bur. c. 1860"), (event("BURI", "BEF 1860"), "bur. bef. 1860"),
                              ((*event("CHR", "AFT 1801"), *event("DEAT", 1860)), "bap. aft. 1801–1860"), (event("BURI", "BET 1860 AND 1862"), "bur. c. 1861"), (event("BURI", "INT 1860 (told)"), "bur. c. 1860"), (event("DEAT", "ABT 1860"), "d. c. 1860"),
                              ((*event("BIRT", 1801), *event("DEAT", 1860)), "1801–1860"), (event("DEAT", 1860), "d. 1860")):
            with self.subTest(sector=sector):
                self.say(ancestor_fan, indi("K1", "Karl /Lind/", *OLD), indi("K2", "Karl /Lind/", *lines), fam("F1", *members("K2", "", "K1")), person="K1")
                self.assertIn(f">{sector}<", (self.root / "ancestor_fan.html").read_text(encoding="utf-8"))

    def test_a_narrow_sector_keeps_its_years_without_the_words(self):
        """Q1811: the words for a church event are longer. Where they do not fit, the years stay in the old form, and the legend explains it."""
        def person(n, tag, last):
            year = 1900 - 32 * (n.bit_length() - 1)
            links = [f"1 FAMS @F{n // 2}@"] * (n > 1) + [f"1 FAMC @F{n}@"] * (n < 128)
            return indi(f"K{n}", ("Johann Friedrich /Berg/", "Karl /Lind/", "Anna /Brandenburger/", "Ilse /Zielinski/", "Maria /Hofstetter/")[n % 5], f"1 {tag}", f"2 DATE {year}", f"1 {last}", f"2 DATE {year + 59}", *links)

        def draw(tag, last, paper, count=255):
            people = [person(n, tag, last) for n in range(1, count + 1)]
            homes = [fam(f"F{n}", *members(f"K{2 * n}", f"K{2 * n + 1}", f"K{n}")) for n in range(1, count // 2 + 1)]
            self.say(ancestor_fan, *people, *homes, person="K1", flags=("--paper", paper))
            page = (self.root / "ancestor_fan.html").read_text(encoding="utf-8")
            return [text for text in re.findall(r">([^<>]{4,40})</text", page) if re.search(r"1[6-9]\d\d", text)], "Where space is short, “c.” can be a baptism" in re.sub(r"</text>\s*<text[^>]*>", " ", page)

        def years(labels):
            return sum("–" in label for label in labels)

        labels, told = draw("CHR", "BURI", "A3")
        self.assertTrue(any(label.startswith("bap. ") for label in labels))
        self.assertTrue(any(re.match(r"c\. \d{4}–\d{4}$", label) for label in labels))
        self.assertTrue(told)
        self.assertEqual(years(labels), years(draw("BIRT", "DEAT", "A3")[0]))
        styles = {}
        for label in labels:
            if "–" in label:
                styles.setdefault(re.search(r"\d{4}", label)[0], set()).add(label.startswith("bap. "))
        self.assertIn({True, False}, styles.values())  # Each ring has its own year of birth. A sector with room keeps the words beside one without.
        self.assertFalse(any(label.startswith("d. ") for label in draw("NOTE", "BURI", "A3")[0]))
        for tag, last, count in (("BIRT", "DEAT", 255), ("CHR", "BURI", 7)):
            labels, told = draw(tag, last, "A4", count)
            self.assertFalse(told)
            self.assertFalse(any(label.startswith("c. ") for label in labels))

    def test_the_centre_keeps_the_size_of_its_name(self):
        """Q1811: the words of a church event cost the name in the centre at most a fifth of its size, as in the rings."""
        def size(tag, last, lang):
            self.say(ancestor_fan, indi("K1", "Ada /Roe/", f"1 {tag}", "2 DATE 1800", f"1 {last}", "2 DATE 1850"), person="K1", flags=("--lang", lang))
            return float(re.search(r'class="fr" font-size="([\d.]+)"', (self.root / "ancestor_fan.html").read_text(encoding="utf-8"))[1])

        for lang, words in family_tree.LANGUAGES.items():
            with self.subTest(lang=lang):
                self.assertLessEqual(0.79 * size("BIRT", "DEAT", lang), size("CHR", "BURI", lang))
                self.assertIn(f">{words['bap']} 1800–{words['bur']} 1850<", (self.root / "ancestor_fan.html").read_text(encoding="utf-8"))

    def test_a_long_guide_takes_room_from_a_short_list_of_surnames(self):
        """Q1811: on A4 the guide to a poster with many marks is not smaller than the smallest name."""
        def person(n):
            links = [f"1 FAMC @F{n}@"] if n < 32 else ["1 FAMC @F99@"] if n == 40 else []
            dates = ("1 CHR", f"2 DATE {1900 - 32 * (n.bit_length() - 1)}", "1 BURI", "2 DATE ABT 1950") if n != 33 else ("1 BIRT", "2 DATE 2000")
            return indi(f"K{n}", ("Johann Friedrich /Berg/", "Karl /Lind/", "Anna /Brandenburger/")[n % 3], *dates, *links)

        def parents(n):
            """The couples of the last ring stand in two places. K31 has no known mother."""
            first = 2 * n if n < 16 else 32 + 2 * (n % 8)
            return fam(f"F{n}", *members(f"K{first}", "" if n == 31 else f"K{first + 1}", f"K{n}"))

        people = [*map(person, range(1, 50)), *map(parents, range(1, 32)), fam("F99", *members("K49", "", "K40"))]
        for lang in ancestor_fan.WORDS:
            with self.subTest(lang=lang):
                self.say(ancestor_fan, *people, person="K1", flags=("--lang", lang, "--paper", "A4", "--generations", "5", "--show-living"))
                page = (self.root / "ancestor_fan.html").read_text(encoding="utf-8")
                sizes = [float(size) for size in re.findall(r'<text x="120\.0" y="2[12]\d\d\.\d" class="fs" font-size="([\d.]+)"', page)]
                self.assertGreater(len(sizes), 3)
                self.assertGreaterEqual(min(sizes) * 210 / 1800 / 0.3528, 5.5)
                foot = [float(y) for y in re.findall(r'<text x="120\.0" y="(2[12]\d\d\.\d|2[34]\d\d\.\d)" class="fs"', page)]
                self.assertLess(max(foot), 2446 - 24)  # The line about living people stands at 2446.


if __name__ == "__main__":
    import unittest

    unittest.main()
