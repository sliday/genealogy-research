"""Fictional GEDCOM trees for the twenty-second review of gedcom_check and family_tree."""
from __future__ import annotations

import io
import json
import re
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from itertools import permutations
from pathlib import Path
from unittest.mock import patch

from scripts import family_tree, gedcom_check

HEAD = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"
BOOKS = "0 @S1@ SOUR\n1 TITL Registos paroquiais de Vilar\n0 @S2@ SOUR\n1 TITL Ancestry Family Trees\n0 @S3@ SOUR\n1 TITL Civil register\n"


class Clock(date):
    @classmethod
    def today(cls):
        return cls(2027, 1, 1)


def person(number: int, name: str, body: str = "") -> str:
    return f"0 @I{number}@ INDI\n1 NAME {name}\n{body}"


def life(born: object, died: object = None) -> str:
    return f"1 BIRT\n2 DATE {born}\n" + (f"1 DEAT\n2 DATE {died}\n" if died else "")


def christened(day: object, died: object = None) -> str:
    return f"1 CHR\n2 DATE {day}\n" + (f"1 DEAT\n2 DATE {died}\n" if died else "")


def family(number: int, body: str) -> str:
    return f"0 @F{number}@ FAM\n{body}"


def home(father: str, mother: str, *children: str, wed: str = "", link: str = "") -> str:
    """Return one couple with its children. Each text is the body of a person."""
    names = ("José", "Ana", "Luís", "Clara", "Rui")
    return (person(1, "Manuel /Roriz/", "1 SEX M\n" + father + "1 FAMS @F1@\n") + person(2, "Rosa /Pires/", "1 SEX F\n" + mother + "1 FAMS @F1@\n")
            + "".join(person(n, f"{names[n - 3]} /Roriz/", body + "1 FAMC @F1@\n" + link * (n == 3)) for n, body in enumerate(children, 3))
            + family(1, "1 HUSB @I1@\n1 WIFE @I2@\n" + "".join(f"1 CHIL @I{n}@\n" for n in range(3, 3 + len(children))) + (f"1 MARR\n2 DATE {wed}\n" if wed else "")))


class TestGedcomCheckRound22(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        clock = patch.object(gedcom_check, "date", Clock)
        clock.start()
        self.addCleanup(clock.stop)

    def run_check(self, text: str, *args: str, baseline: str | None = None) -> str:
        if baseline is not None:
            (self.folder / "old.ged").write_text(f"{HEAD}{baseline}0 TRLR\n", encoding="utf-8")
            args = ("--baseline", str(self.folder / "old.ged"), *args)
        path = self.folder / "tree.ged"
        path.write_text(f"{HEAD}{text}0 TRLR\n", encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            gedcom_check.main([str(path), *args])
        return out.getvalue()

    def report(self, text: str, **kwargs) -> dict:
        return json.loads(self.run_check(text, "--json", **kwargs))

    def compare(self, old: str, new: str) -> dict:
        return self.report(new, baseline=old)["diff"]

    @staticmethod
    def part(text: str, title: str) -> list[str]:
        """Return the lines under the first list with this title."""
        found = re.search(rf"^{re.escape(title)}[^\n]*: \d+\n((?:  .*\n)*)", text, re.M)
        return [line.strip() for line in found[1].splitlines()] if found else []

    # The privacy window

    def test_the_default_window_is_the_rule_for_sharing(self):
        """Q2095"""
        old = person(1, "Ada /Roe/", life(1850, 1900))
        new = old + person(2, "Jan /Mill/", life(1920)) + person(3, "Eva /Lind/", life(1915))
        text = self.run_check(new)
        listed = self.part(text, "Possibly living")
        self.assertEqual(len(listed), 1, listed)
        self.assertIn("Jan Mill", listed[0])
        self.assertNotIn("This run used", text)
        self.assertNotIn("--privacy-years", text)
        self.assertIn("Jan Mill", " ".join(self.part(self.run_check(new, baseline=old), "New people for privacy review")))
        short = self.run_check(new, "--privacy-years", "100")
        self.assertNotIn("Jan Mill (", "".join(self.part(short, "Possibly living")))
        self.assertIn("shorter than the 110 years", short)
        self.assertNotIn("Run the check with", short)

    # Christenings in place of births

    def ages(self, text: str) -> list[str]:
        found = self.report(text)
        self.assertEqual(found["chronology_warnings"], [])
        return found["parent_age_review"] + found["age_review"]

    def test_child_and_marriage_before_a_christening(self):
        """Q2099"""
        found = self.ages(home(christened(1830, 1880), christened(1835, 1880), christened(1805, 1870), wed="1820"))
        self.assertEqual(len([item for item in found if item.startswith("@I3@: this baptism stands before the christening of parent")]), 2, found)
        self.assertEqual(len([item for item in found if item.startswith("@F1@: this marriage stands before the christening of spouse")]), 2, found)
        for item in found:
            self.assertIn("An adult baptism is also possible", item)
        self.assertEqual(self.ages(home(christened(1780, 1840), christened(1782, 1840), christened(1805, 1870), wed="1804")), [])
        # One year for both can be the right order, and so can an approximate date.
        for day in ("1805", "ABT 1806", "BEF 1830", ""):
            self.assertFalse([item for item in self.ages(home(christened(day, 1880), "", christened(1805, 1870))) if "stands before" in item], day)
        # An adopted child can be older than the christening.
        self.assertEqual(self.ages(home(christened(1830, 1880), "", christened(1805, 1870), link="2 PEDI adopted\n")), [])
        # With births the warnings stay as they are.
        found = self.report(home(life(1830, 1880), life(1835, 1880), life(1805, 1870), wed="1820"))
        self.assertNotIn("christening", str(found["parent_age_review"] + found["age_review"]))
        self.assertTrue(found["chronology_warnings"])

    def test_christening_long_after_the_death_of_a_parent(self):
        """Q2100"""
        found = self.ages(home("1 DEAT\n2 DATE 1860\n", "1 DEAT\n2 DATE 5 MAY 1870\n", christened("7 MAR 1875", 1920)))
        self.assertEqual(len(found), 2, found)
        self.assertIn("@I3@: christened over two years after the death of father @I1@", found[0] + found[1])
        self.assertIn("@I3@: christened over a year after the death of mother @I2@", found[0] + found[1])
        for item in found:
            self.assertIn("late baptism is possible", item.lower())
        for father, mother in (("5 MAY 1873", "5 MAY 1874"), ("8 MAR 1873", "7 MAR 1874"), ("1875", "1875"), ("ABT 1860", "ABT 1860"), ("AFT 1860", "AFT 1860")):
            self.assertEqual(self.ages(home(f"1 DEAT\n2 DATE {father}\n", f"1 DEAT\n2 DATE {mother}\n", christened("7 MAR 1875", 1920))), [], father)
        # A foster child, and a child with a birth date, need no such hint.
        gone = ("1 DEAT\n2 DATE 1860\n", "1 DEAT\n2 DATE 5 MAY 1870\n")
        self.assertEqual(self.ages(home(*gone, christened("7 MAR 1875", 1920), link="2 PEDI foster\n")), [])
        self.assertEqual(self.ages(home(*gone, life(1858) + christened("7 MAR 1875", 1920))), [])

    def test_baptisms_too_close_for_one_mother(self):
        """Q2101"""
        def close(*days: str, **more: str) -> list[str]:
            return [item for item in self.ages(home("", "", *(christened(day, 1920) for day in days), **more)) if "baptized" in item]

        found = close("7 MAR 1866", "7 JUL 1866")
        self.assertEqual(len(found), 1)
        self.assertIn("late baptism or another mother", found[0])
        self.assertIn("122 days apart", found[0])
        self.assertEqual(re.findall(r"CHR line (\d+)", found[0]), ["16", "23"])
        for days in (("7 MAR 1866", "7 MAR 1866"), ("7 MAR 1866", "6 APR 1866"), ("7 MAR 1866", "7 OCT 1866"), ("7 MAR 1866", "1866"), ("7 MAR 1866", "ABT JUL 1866")):
            self.assertEqual(close(*days), [], days)
        self.assertEqual(close("7 MAR 1866", "7 JUL 1866", link="2 PEDI adopted\n"), [])
        # Two pairs in one family give two hints.
        self.assertEqual(len(close("7 MAR 1866", "7 JUL 1866", "7 JUL 1870", "7 SEP 1870")), 2)
        # The days of children who may be living stay out.
        living = self.report(home("", "", christened("7 MAR 1990"), christened("7 JUL 1990")))["parent_age_review"]
        self.assertEqual(len(living), 1)
        self.assertNotRegex(living[0], "1990|122|Roriz|José|Ana")

    def test_dates_of_children_in_the_list_of_missing_parents(self):
        """Q2096"""
        def children(*bodies: str) -> str:
            text = self.run_check(home(life(1840, 1900), life(1842, 1900), *bodies), "--list-gaps", "@I1@")
            return next(line.strip() for line in text.splitlines() if line.strip().startswith("child"))

        self.assertRegex(children(christened("2 APR 1870\n2 PLAC Rio Bom", 1920)), r"^child: @I3@ José Roriz, CHR 2 APR 1870, Rio Bom \(line \d+\)$")
        self.assertEqual(children("1 DEAT\n2 DATE 1920\n"), "child: @I3@ José Roriz")
        self.assertEqual(children("1 DEAT\n2 DATE 1920\n", "1 DEAT\n2 DATE 1920\n"), "children: @I3@ José Roriz, @I4@ Ana Roriz")
        mixed = children(christened(1872, 1920), "1 DEAT\n2 DATE 1920\n", life(1870, 1920))
        self.assertIn("@I4@ Ana Roriz;", mixed)
        self.assertEqual(re.findall(r"(CHR|BIRT) (\d{4})", mixed), [("CHR", "1872"), ("BIRT", "1870")])
        many = children(christened(1872, 1920), christened(1868, 1920), christened(1870, 1920), christened(1876, 1920), christened(1874, 1920))
        self.assertEqual(re.findall(r"CHR (\d{4})", many), ["1868", "1876"])
        self.assertEqual(many.count("Roriz"), 5)
        hidden = self.run_check(home(life(1840, 1900), life(1842, 1900), christened("2 APR 1990"), "1 RESN confidential\n" + christened(1871, 1920)), "--list-gaps", "@I1@")
        self.assertNotRegex(hidden, "José|Ana|1990|1871")
        found = self.report_gaps(home(life(1840, 1900), life(1842, 1900), christened(1872, 1920), "1 DEAT\n2 DATE 1920\n"))
        self.assertEqual([child["event"] and child["event"]["tag"] for child in found["ancestors"][0]["children"]], ["CHR", None])

    def report_gaps(self, text: str) -> dict:
        return json.loads(self.run_check(text, "--list-gaps", "@I1@", "--json"))["gaps"]

    def test_child_twice_when_one_record_has_no_surname(self):
        """Q2102"""
        def twice(first: str, second: str, one: str = christened("3 APR 1866"), two: str = christened("3 APR 1866")) -> list[str]:
            text = home(life(1830, 1900), life(1832, 1900), one, two)
            text = re.sub("(José|Ana) /Roriz/", lambda m: first if m[1] == "José" else second, text)
            return [item for item in self.report(text)["possible_duplicates"] if "surname" in item]

        for first, second in (("Ana /Roriz/", "Ana //"), ("Ana", "Ana /Roriz/"), ("Łucja", "Lucja /Żółw/"), ("Анна", "Анна /Мельник/"), ("Оксана //", "Оксана /Їжак/"), ("Jürgen /?/", "Jürgen /Groß/"), ("Ana //", "ANA //")):
            for body in (christened("3 APR 1866"), life("3 APR 1866")):
                found = twice(first, second, body, body)
                self.assertEqual(len(found), 1, (first, second))
                self.assertIn("possible duplicates", found[0])
        for first, second in (("Ana /Roriz/", "Rosa //"), ("Ana Maria /Roriz/", "Ana //"), ("?", "?"), ("Unknown", "Unknown //"), ("Ana /Roriz/", "//")):
            self.assertEqual(twice(first, second), [], (first, second))
        # The second Ana was born after the first one died.
        self.assertEqual(twice("Ana /Roriz/", "Ana //", life("3 APR 1866", 1867), life("9 MAY 1868", 1930)), [])
        self.assertEqual(twice("Ana /Roriz/", "Ana //", life(1866), life(1866)), [])
        self.assertEqual(twice("Jan /Roriz/", "Jan //", "1 SEX M\n" + life("3 APR 1866"), "1 SEX F\n" + life("3 APR 1866")), [])

    # Citations

    def test_cited_birth_covers_the_name(self):
        """Q2093"""
        def names(body: str, more: str = "") -> list[str]:
            return [item for item in self.report(person(1, "Rosa /Pires/", more + body) + BOOKS)["uncited_assertions"] if " NAME" in item]

        for tag in ("BIRT", "CHR", "BAPM"):
            self.assertEqual(names(f"1 {tag}\n2 DATE 1850\n2 SOUR @S1@\n"), [], tag)
        for body in ("1 BIRT\n2 DATE 1850\n", "1 BIRT\n2 DATE 1850\n2 SOUR @S2@\n", "1 BIRT\n2 DATE 1850\n2 SOUR @S9@\n", "1 BIRT\n2 DATE 1850\n2 SOUR\n", "1 DEAT\n2 DATE 1900\n2 SOUR @S1@\n", "1 CHR N\n2 SOUR @S1@\n"):
            self.assertEqual(len(names(body)), 1, body)
        cited = "1 BIRT\n2 DATE 1850\n2 SOUR @S1@\n"
        self.assertEqual(len(names(cited + "1 NAME Rosa /Roriz/\n")), 1)
        self.assertEqual(len(names(cited, "2 TYPE married\n")), 1)
        # A new person with a cited birth brings no uncited name, and one without brings it.
        old = person(1, "Rosa /Pires/", cited)
        found = self.compare(old + BOOKS, old + person(2, "Ana /Roriz/", cited) + person(3, "Rui /Roriz/", life(1850)) + BOOKS)["new_uncited"]
        self.assertEqual([item for item in found if "NAME" in item], ["@I3@ Rui Roriz: NAME Rui /Roriz/"])

    # Comparison

    def test_changed_value_of_a_cited_fact(self):
        """Q2087"""
        cited = "2 DATE 1880\n2 SOUR @S1@\n"
        old = person(1, "Rosa /Pires/", life(1850, 1900) + f"1 EVEN 3 children\n2 TYPE Family\n{cited}1 RESI Lugar do Outeiro\n{cited}") + BOOKS
        new = old.replace("3 children", "8 children").replace("Lugar do Outeiro", "Lugar da Igreja")
        lines = self.part(self.run_check(new, baseline=old), "Replaced occupations, titles and other facts")
        self.assertEqual([re.search("EVEN|RESI", line)[0] for line in lines], ["EVEN", "RESI"])
        self.assertNotRegex(" ".join(lines), "children|Igreja|Outeiro")
        self.assertIn("2 replaced values", self.run_check(new, baseline=old).splitlines()[-1])
        for other in (old.replace("3 children", "3  Children"), old.replace("Lugar do Outeiro", "LUGAR DO OUTEIRO")):
            self.assertEqual(self.compare(old, other)["changed_cited_values"], [])
        # A second home is an addition.
        self.assertEqual(self.compare(old, old.replace("0 @S1@", "1 RESI Lugar da Igreja\n2 DATE 1890\n2 SOUR @S1@\n0 @S1@", 1))["changed_cited_values"], [])

    def test_changed_source_title(self):
        """Q2089"""
        cited = "1 BIRT\n2 DATE 1850\n2 SOUR @S1@\n1 DEAT\n2 DATE 1900\n2 SOUR @S1@\n"
        old = person(1, "Rosa /Pires/", cited) + BOOKS
        new = old.replace("de Vilar", "de Caminha")
        lines = self.part(self.run_check(new, baseline=old), "Replaced source titles")
        self.assertEqual(len(lines), 1)
        number = (HEAD + old).splitlines().index("1 TITL Registos paroquiais de Vilar") + 1
        self.assertIn(f"@S1@: TITL replaced (baseline line {number}, current line {number}). 2 facts cite this source.", lines[0])
        for other in ("REGISTOS PAROQUIAIS DE VILAR", "Registos  paroquiais de Vilar", "Registos paroquiaís de Vilar"):
            self.assertEqual(self.compare(old, old.replace("Registos paroquiais de Vilar", other))["changed_source_titles"], [], other)
        self.assertIn("No fact cites", self.compare(old, old.replace("Civil register", "Census"))["changed_source_titles"][0])

    def test_name_that_an_edit_made_longer(self):
        """Q2088"""
        def grown(before: str, after: str, body: str = life(1850, 1900)) -> dict:
            self.old, self.new = person(1, before, body), person(1, after, body)
            return self.compare(self.old, self.new)

        found = grown("Rosa /Pires/", "Rosa Maria /Pires de Lima/")
        self.assertEqual(len(found["lengthened_names"]), 1)
        self.assertIn("Rosa Pires (baseline line 6) is now Rosa Maria Pires de Lima (current line 6)", found["lengthened_names"][0])
        self.assertEqual(len(self.part(self.run_check(self.new, baseline=self.old), "Replaced names")), 1)
        for before, after in (("Rosa /Pires/", "ROSA /PIRES/"), ("Jose /Lima/", "José /Lima/"), ("Lucja /Zolw/", "Łucja /Żółw/"), ("Rosa /Pires/", "Rosa /Pires/\n2 NICK Rosinha"),
                              ("Rosa /Pires/", "/Pires/ Rosa"), ("Jurgen /Gross/", "Jürgen /Groß/"), ("Семён /Мельник/", "Семен /Мельник/")):
            found = grown(before, after)
            self.assertEqual((found["lengthened_names"], found["added_facts"]), ([], []), after)
        found = grown("Ana //", "Ana /Roriz/")
        self.assertEqual((found["lengthened_names"], len(found["added_facts"])), ([], 1))
        self.assertIn("surname added", found["added_facts"][0])
        found = grown("Rosa /Pires/", "Rosa Maria /Pires de Lima/", life(1990))
        self.assertNotRegex(str(found), "Rosa|Maria|Lima")

    def test_records_that_no_list_explains(self):
        """Q2090"""
        title = "Changed, but no list above says how"
        plain = person(2, "Rosa /Pires/", life(1850, 1900)) + person(3, "Rui /Mill/", life(1820, 1870) + "1 RESI\n2 DATE 1850\n2 SOUR @S1@\n3 PAGE act 4\n") + BOOKS
        dated = plain.replace("1850\n1 DEAT", "1851\n1 DEAT")
        text = self.run_check(dated, baseline=plain)
        self.assertNotIn("Changed records", text)
        self.assertEqual(self.part(text, title), [])
        self.assertEqual(self.compare(plain, dated)["changed"], ["@I2@ INDI Rosa Pires"])
        noted = plain.replace("2 DATE 1900\n", "2 DATE 1900\n2 NOTE The stone is lost.\n")
        self.assertEqual(self.part(self.run_check(noted, baseline=plain), title), ["- @I2@ Rosa Pires (line 5)"])
        self.assertEqual(self.part(self.run_check(plain.replace("3 PAGE act 4\n", "3 PAGE act 4\n3 PAGE act 9\n"), baseline=plain), title), ["- @I3@ Rui Mill (line 11)"])
        # A change of capitals stands in no other list.
        self.assertEqual(self.part(self.run_check(plain.replace("Civil register", "CIVIL REGISTER"), baseline=plain), title), ["- @S3@ SOUR (line 25)"])
        self.assertEqual(self.part(self.run_check(plain.replace("Civil register", "Civil  register"), baseline=plain), title), [])
        # The uncited name has another form and no line of its own.
        bare = person(2, "Ana //", "1 DEAT\n2 DATE 1860\n")
        self.assertEqual(self.part(self.run_check(bare.replace(" //", ""), baseline=bare), title), ["- @I2@ Ana (line 5)"])
        # A replaced date does not explain the note beside it.
        self.assertEqual(self.part(self.run_check(noted.replace("1850\n1 DEAT", "1851\n1 DEAT"), baseline=plain), title), ["- @I2@ Rosa Pires (line 5)"])
        # The name of a person who may be living stays out.
        young = person(2, "Rosa /Pires/", life(1990) + "1 OCCU baker\n")
        shown = self.part(self.run_check(young.replace("baker\n", "baker\n2 NOTE Good bread\n"), baseline=young), title)
        self.assertEqual(len(shown), 1)
        self.assertNotRegex(shown[0], "Rosa|Pires")

    def test_comparison_counts_the_lists_of_the_tree(self):
        """Q2091"""
        old = person(1, "Rosa /Pires/", life(1850, 1840)) + person(2, "Rui /Mill/", life(1990))
        new = old + "1 FAMC @F9@\nbroken line\n"
        text = self.run_check(old, baseline=old.replace("1840", "1841"))
        whole = text.split("== Whole tree ==")[1]
        self.assertNotIn("  - ", whole)
        self.assertRegex(whole, r"Chronology warnings 1, .*Possibly living 1")
        self.assertIn("Run the check without --baseline to read these lists.", whole)
        broken = self.run_check(new, baseline=old)
        self.assertEqual(len(self.part(broken, "Parse problems")), 1)
        self.assertEqual(len(self.part(broken, "Dangling references")), 1)
        plain = self.run_check(old)
        self.assertNotIn("Not printed here", plain)
        self.assertEqual(len(self.part(plain, "Possibly living")), 1)
        self.assertEqual(len(self.report(old, baseline=old)["possibly_living"]), 1)

    def test_empty_lists_give_their_number(self):
        """Q2092"""
        text = self.run_check(person(1, "Rosa /Pires/", "2 SOUR @S1@\n3 PAGE act 1\n1 DEAT\n2 DATE 1900\n2 SOUR @S1@\n3 PAGE act 2\n") + "0 @S1@ SOUR\n1 TITL Register\n")
        lines = [line for line in text.splitlines() if "empty" in line]
        self.assertEqual(len(lines), 1)
        self.assertRegex(lines[0], r"^The other \d+ lists are empty\.$")
        self.assertNotIn("Nothing found", text)
        self.assertEqual(len(self.part(text, "Individuals with no family link")), 1)
        self.assertEqual(self.report(person(1, "Rosa /Pires/", life(1850, 1900)))["parse_problems"], [])

    def test_long_names_take_little_time(self):
        """The name rules of this review read long text once."""
        long = person(1, "a" * 100_000 + " " + "b " * 15_000 + "//", life("3 APR 1866", 1900)) + "1 RESI " + "- " * 15_000 + "\n"
        started = time.process_time()
        self.compare(long, long.replace("//", "/Roe/"))
        self.assertLess(time.process_time() - started, 20)

    def part_of(self, text: str, title: str) -> str:
        """Return the list under a title of the comparison, or an empty text."""
        return next((block for block in text.split("== Whole tree ==")[0].split("\n\n") if block.startswith(title)), "")

    def test_review_list_hides_a_marked_person(self):
        """A person with a mark keeps the entry and loses the name and the year."""
        for mark in ("1 RESN privacy\n", "1 RESN confidential\n", "1 _PRIV Y\n"):
            marked = person(1, "Una /Lumara/", mark + life(1920))
            report = self.report(marked)
            shown = json.dumps([report["possibly_living"], report["possibly_living_people"]], ensure_ascii=False)
            self.assertEqual(len(report["possibly_living"]), 1)
            self.assertIn("@I1@ (name hidden for privacy)", shown)
            self.assertNotRegex(shown, "Lumara|1920")
            text = self.part_of(self.run_check(marked, baseline=person(2, "Ivo /Mill/", life(1700, 1750))), "New people for privacy review")
            self.assertIn("@I1@ (name hidden for privacy)", text)
            self.assertNotRegex(text, "Lumara|1920")
        # A mark on one event hides the name too.
        for body in ("1 BIRT\n2 DATE 1920\n2 RESN privacy\n", "1 BIRT\n2 DATE 1920\n1 DEAT N\n2 RESN confidential\n", life(1920) + "1 RESI Vilar\n2 RESN privacy\n"):
            found = self.report(person(1, "Una /Lumara/", body))["possibly_living_people"]
            self.assertEqual(len(found), 1)
            self.assertNotRegex(found[0] + self.run_check(person(1, "Una /Lumara/", body)), "Lumara|born 1920")
        self.assertIn("Una Lumara (line 8): born 1920", self.report(person(1, "Una /Lumara/", life(1920)))["possibly_living_people"][0])

    def test_interval_beside_a_hidden_baptism(self):
        """The days between an open and a hidden date give the hidden one."""
        days = ("1 CHR\n2 DATE 7 MAR 1866\n", "1 CHR\n2 DATE 7 JUL 1866\n")
        for marks in (("2 RESN privacy\n", ""), ("", "2 RESN confidential\n")):
            found = self.report(home(life(1830, 1900), life(1840, 1900), *(day + mark for day, mark in zip(days, marks))))["parent_age_review"]
            self.assertIn("baptized a few months apart", found[0])
            self.assertNotIn("122", found[0])
        self.assertIn("baptized 122 days apart", self.report(home(life(1830, 1900), life(1840, 1900), *days))["parent_age_review"][0])
        births = [day.replace("CHR", "BIRT") for day in days]
        self.assertNotIn("122", json.dumps(self.report(home(life(1830, 1900), life(1840, 1900), births[0] + "2 RESN privacy\n", births[1]))))

    def test_living_flag_that_an_edit_changed(self):
        for old, new, said in (("", "1 _LIVING Y\n", "_LIVING Y added (current line 9)"), ("", "1 _FLGS\n2 __LIVING\n3 NOTE x\n", None), ("", "1 _FLGS\n2 __LIVING Y\n", "__LIVING Y added (current line 10)"),
                               ("1 _LIVING N\n", "1 _LIVING Y\n", "_LIVING N (baseline line 9) is now Y (current line 9)"), ("1 _LIVING Y\n", "1 _LIVING y\n", None)):
            text = self.run_check(person(1, "Ana /Roe/", life(1920) + new), baseline=person(1, "Ana /Roe/", life(1920) + old)).split("== Whole tree ==")[0]
            if said:
                self.assertIn(said, text)
                self.assertNotIn("no list above says how", text)
            else:
                self.assertNotRegex(text, "LIVING y|LIVING Y")

    def test_changed_mark_of_a_marked_person(self):
        """The comparison names the change and keeps both values out."""
        private = person(1, "Ana /Roe/", "1 RESN privacy\n")
        for old, new in (("1 _LIVING Y\n", "1 _LIVING N\n"), ("", "1 _LIVING Y\n"), ("1 _FLGS\n2 __LIVING N\n", "1 _FLGS\n2 __LIVING Y\n")):
            for args in ((), ("--json",)):
                text = self.run_check(private + new, *args, baseline=private + old)
                self.assertIn("@I1@: a privacy mark", text)
                self.assertNotRegex(text, r"LIVING [YN]\b|is now [YN]\b")
        found = self.compare(private, private.replace("privacy", "confidential"))["changed_marks"]
        self.assertRegex(found[0], r"a privacy mark changed \(baseline line 7, current line 7\)")
        found = self.compare(private + "1 REFN 15\n", private + "1 REFN 16\n")["changed_marks"]
        self.assertIn("REFN hidden for privacy", found[0])
        self.assertNotRegex(found[0], "15|16")

    def test_hidden_date_of_a_child_with_two_records(self):
        children = (christened("7 MAR 1866", 1867), christened("7 MAR 1866", 1867))
        text = home("", "", *children).replace("José /Roriz/", "Ana")
        self.assertIn("given names and baptism date", json.dumps(self.report(text)))
        hidden = home("", "", children[0].replace("1866\n", "1866\n2 RESN privacy\n"), children[1]).replace("José /Roriz/", "Ana")
        self.assertNotIn("given names and baptism date", json.dumps(self.report(hidden)))
        self.assertIn("same parents, given names, but", json.dumps(self.report(hidden)))

    def test_changed_record_that_only_another_record_names(self):
        private, title = person(1, "Ana /Roe/", "1 RESN privacy\n"), "Changed, but no list above says how"
        text = self.run_check(private + "1 FAMS @F1@\n" + family(1, "1 HUSB @I1@\n"), baseline=private)
        self.assertIn("@I1@", self.part_of(text, title))

    def test_value_that_looks_like_a_line_or_an_id(self):
        """A place or a name of one record explains no change of another one."""
        title = "Changed, but no list above says how"
        for label in ("County line {}", "{}", "(current line {})", "@I2@", "line {}: @I2@", "baseline line {}"):
            old = person(1, "Ana /Roe/", "1 RESI\n2 PLAC Riverside\n") + person(2, "Eva /Mill/", "1 NOTE one\n")
            for line in range(5, 13):
                new = old.replace("Riverside", label.format(line)).replace("one", "two")
                self.assertIn("  - @I2@ Eva Mill", self.part_of(self.run_check(new, baseline=old), title), (label, line))
        old = person(1, "Ana /Roe/") + person(2, "Eva /Mill/", "1 NOTE one\n")
        for line in range(5, 11):
            new = old.replace("Ana /Roe/", f"Ana baseline line {line} /Roe/").replace("one", "two")
            self.assertIn("  - @I2@ Eva Mill", self.part_of(self.run_check(new, baseline=old), title), line)

    def test_family_tree_as_source_covers_no_name(self):
        """Q2102"""
        for source in ("Family Tree", "Family  Tree", "Ancestry  Family Trees", "family trees", "The Roe Family Tree", "Stammbaum", "Stammbaum Familie Berg", "Albero genealogico", "Генеалогическое древо", "Árvore genealógica"):
            self.assertEqual(self.report(person(1, "Una /Lumara/", f"1 BIRT\n2 SOUR {source}\n"))["uncited_assertion_lines"], [6], source)
            self.assertEqual(self.report(person(1, "Una /Lumara/", "1 BIRT\n2 SOUR @S9@\n") + f"0 @S9@ SOUR\n1 TITL {source}\n")["uncited_assertion_lines"], [6], source)
        for source in ("Civil register", "Kirchenbuch Berg", "Livro de batismos"):
            self.assertEqual(self.report(person(1, "Una /Lumara/", f"1 BIRT\n2 SOUR {source}\n"))["uncited_assertion_lines"], [], source)

    def test_order_of_the_events_changes_no_result(self):
        """Q2102"""
        for other, cited in (("Civil", True), ("@S1@", True), ("Family Tree", False), ("Ancestry Family Trees", False)):
            events = ("1 NAME Una /Lumara/\n", f"1 BIRT\n2 SOUR {other}\n", "1 DEAT Y\n2 SOUR Ancestry Family Trees\n")
            for order in permutations(events):
                text = "0 @I1@ INDI\n" + "".join(order)
                line = 5 + text.split("\n").index("1 NAME Una /Lumara/")
                self.assertEqual(self.report(text + BOOKS)["uncited_assertion_lines"], [] if cited else [line], order)

    def test_line_that_a_list_cuts_explains_nothing(self):
        """Each changed record stands in a printed line or in the last list."""
        books = "0 @S1@ SOUR\n1 TITL Book\n"
        many = lambda line: "0 @I1@ INDI\n" + "".join(line.format(n) for n in range(40)) + "0 @I2@ INDI\n" + line.format(55) + books
        crowd = lambda line: "".join(f"0 @I{n}@ INDI\n" + line.format(n) for n in range(1, 42)) + books
        for old, new in (("1 EVEN a{}\n2 DATE 1830\n2 SOUR @S1@\n", "1 EVEN a{}\n2 DATE 1837\n2 SOUR @S1@\n"), ("1 BIRT\n2 DATE 1830\n2 SOUR @S1@\n", "1 BIRT\n2 DATE 1837\n2 SOUR @S1@\n"),
                         ("1 EVEN a{}\n2 PLAC Vilar\n2 SOUR @S1@\n", "1 EVEN a{}\n2 PLAC Kutno\n2 SOUR @S1@\n"), ("1 SEX M\n", "1 SEX F\n")):
            text = self.run_check(crowd(new), baseline=crowd(old)).split("== Whole tree ==")[0]
            self.assertIn("  ... 1 more.", text, new)
            self.assertIn("compare both versions): 1\n", self.part_of(text, "Changed, but no list above says how"), new)
            self.assertEqual([n for n in range(1, 42) if f"@I{n}@" not in text], [], new)
        for old, new in (("1 EVEN a{}\n2 DATE 1830\n2 SOUR @S1@\n", "1 EVEN b{}\n2 DATE 1830\n2 SOUR @S1@\n"), ("", "1 EVEN a{}\n2 SOUR @S1@\n"), ("1 EVEN a{}\n2 SOUR @S1@\n", ""),
                         ("", "1 EVEN a{}\n"), ("1 EVEN a{}\n", "1 EVEN a{}\n2 SOUR @S1@\n")):
            text = self.run_check(many(new), baseline=many(old)).split("== Whole tree ==")[0]
            self.assertIn("  ... 1 more.", text, new)
            self.assertIn("@I2@", self.part_of(text, "Changed, but no list above says how"), new)
            self.assertNotIn("@I1@", self.part_of(text, "Changed, but no list above says how"), new)

    def test_second_page_beside_a_changed_value(self):
        old = person(1, "Ana /Roe/", "2 SOUR @S1@\n1 EVEN z\n2 DATE 1830\n2 SOUR @S1@\n3 PAGE 1\n") + BOOKS
        title = "Changed, but no list above says how"
        for new in (old.replace("EVEN z", "EVEN w").replace("PAGE 1\n", "PAGE 1\n3 PAGE 2\n"), old.replace("EVEN z", "EVEN w").replace("PAGE 1\n", "PAGE 1\n3 QUAY 3\n")):
            text = self.run_check(new, baseline=old)
            self.assertIn("EVEN has another value", text)
            self.assertIn("@I1@", self.part_of(text, title))
        for new in (old.replace("EVEN z", "EVEN w"), old.replace("PAGE 1", "PAGE 7"), old.replace("EVEN z", "EVEN w").replace("3 PAGE 1\n", ""), old.replace("3 PAGE 1\n", "3 PAGE 1\n2 SOUR @S3@\n")):
            self.assertEqual(self.part_of(self.run_check(new, baseline=old), title), "")

    def test_source_title_counts_whole_records_apart(self):
        old = person(1, "Ana /Roe/", "1 SOUR @S1@\n1 SOUR @S1@\n") + BOOKS
        for extra, said in (("", "1 whole record cites this"), (person(2, "Eva /Roe/", "1 SOUR @S1@\n"), "2 whole records cite this"), (person(2, "Eva /Roe/", "2 SOUR @S1@\n"), "1 fact and 1 whole record cite this"),
                            (person(2, "Eva /Roe/", "2 SOUR @S1@\n1 DEAT\n2 SOUR @S1@\n"), "2 facts and 1 whole record cite this")):
            self.assertIn(said, self.compare(extra + old, extra + old.replace("paroquiais", "civis"))["changed_source_titles"][0])

    def test_many_changed_names_take_little_time(self):
        """Compare the time of two sizes, so that a slow computer changes nothing."""
        def seconds(size: int) -> float:
            old = "0 @I1@ INDI\n" + "".join(f"1 NAME Ana{n} /Roe/\n" for n in range(size))
            start = time.process_time()
            found = self.compare(old, old.replace("/Roe/", "/Roe Lind/"))
            self.assertEqual(len(found["lengthened_names"]), size)
            return time.process_time() - start

        self.assertLess(seconds(1600), 9 * max(seconds(400), 0.02))


class TestFamilyTreeRound22(unittest.TestCase):
    def title(self, text: str, *args: str) -> str:
        with tempfile.TemporaryDirectory() as folder:
            source, target = Path(folder, "tree.ged"), Path(folder, "tree.html")
            source.write_text(f"{HEAD}{text}0 TRLR\n", encoding="utf-8")
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(family_tree.main([str(source), "-o", str(target), *args]) or 0, 0)
            return re.search("<title>([^<]*)", target.read_text(encoding="utf-8"))[1]

    def people(self, *names: str, start: int = 1) -> str:
        return "".join(person(n, name, life(1850, 1900)) for n, name in enumerate(names, start))

    def test_title_from_a_part_of_double_surnames(self):
        """Q2098"""
        main = ("João /Roriz/", "António /Roriz/", "Manuel /Alves Roriz/", "Ana /Alves Pires Roriz/", "Rosa /Pires/", "José /Pires/", "Rui /da Silva/", "Eva /de Sousa/", "Ivo /da Costa/")
        self.assertEqual(self.title(self.people(*main)), "Roriz Family Tree")
        # Three people each: García stands in three generations.
        text = (person(1, "Juan /García López/", life(1850, 1900) + "1 FAMS @F1@\n") + person(2, "Luis /García Ruiz/", life(1880, 1940) + "1 FAMC @F1@\n1 FAMS @F2@\n")
                + person(3, "Eva /Díaz Gil/", life(1882, 1940) + "1 FAMS @F2@\n") + person(4, "Pedro /García Díaz/", life(1905, 1910) + "1 FAMC @F2@\n") + person(5, "José /Díaz Gil/", life(1884, 1940))
                + family(1, "1 HUSB @I1@\n1 CHIL @I2@\n") + family(2, "1 HUSB @I2@\n1 WIFE @I3@\n1 CHIL @I4@\n"))
        self.assertEqual(self.title(text), "García Family Tree")
        self.assertEqual(self.title(text, "--title", "Our family"), "Our family")
        # Accents and capitals make no second surname, and a hyphen joins two.
        self.assertEqual(self.title(self.people("A /Żółw-Mill/", "B /Żółw/", "C /ŻÓŁW/", "F /Zolw/", "D /Mill/", "E /Roe/")), "Żółw Family Tree")
        self.assertEqual(self.title(self.people("A /Gomes Gomes/", "B /Gomes Gomes/", "C /Gomes Alves/", "D /Mill/")), "Gomes Family Tree")
        # Hidden people do not count.
        hidden = "".join(person(n, f"X{n} /Quill/", life(2010)) for n in range(20, 25))
        self.assertEqual(self.title(self.people(*main) + hidden), "Roriz Family Tree")

    def test_title_of_single_surnames_stays(self):
        """Q2098"""
        self.assertEqual(self.title(self.people("A /Mill/", "B /Berg/", "C /Berg/")), "Berg Family Tree")
        self.assertEqual(self.title(self.people("A /Mill/", "B /Berg/")), "Mill Family Tree")
        self.assertEqual(self.title(self.people("A /von Berg/", "B /von Berg/", "C /van Mill/", "D /Roe Lind/")), "von Berg Family Tree")
        self.assertEqual(self.title(self.people("A /Мельник/", "B /Їжак/", "C /Їжак/")), "Їжак Family Tree")
        self.assertEqual(self.title(self.people("A", "B")), "Family Tree")

    def test_title_from_a_surname_that_is_also_a_joining_word(self):
        """Q2098"""
        for name in ("Lo", "Van", "Ten", "Du"):
            self.assertEqual(self.title(self.people(f"A /{name}/", f"B /{name}/", f"C /{name}/", "D /Bos Mar/", "E /Bos/")), f"{name} Family Tree")
        self.assertEqual(self.title(self.people("A /Lo Bianco/", "B /Lo Bianco/", "C /Lo Verde/", "D /Roe Lind/")), "Lo Bianco Family Tree")


if __name__ == "__main__":
    unittest.main()
