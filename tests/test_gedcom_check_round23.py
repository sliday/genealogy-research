"""Fictional GEDCOM trees for the twenty-third review of gedcom_check, family_tree and ancestor_fan."""
from __future__ import annotations

import csv
import io
import json
import re
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

from scripts import ancestor_fan, family_tree, gedcom_check

HEAD = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"
BOOK = "0 @S1@ SOUR\n1 TITL Registos paroquiais de Vilar\n"
RECENT = date.today().year - 40
NAMES = ("Rosa /Barradela/", "Łucja /Żak/", "Анна /Мельник/", "Оксана /Їжак/", "Jürgen /Groß/")


def person(number: int, name: str, body: str = "") -> str:
    return f"0 @I{number}@ INDI\n1 NAME {name}\n{body}"


def life(born: object, died: object = None) -> str:
    return f"1 BIRT\n2 DATE {born}\n" + (f"1 DEAT\n2 DATE {died}\n" if died else "")


def couple(body: str = "", own: str = "", wife: str = "", child: str = "") -> str:
    """Return Manuel and Rosa with their child Bento. No text gives a date by itself."""
    return (person(1, "Manuel /Quintelas/", "1 SEX M\n" + own + "1 FAMS @F1@\n") + person(2, "Rosa /Barradela/", "1 SEX F\n" + wife + "1 FAMS @F1@\n")
            + person(3, "Bento /Quintelas/", (child or "1 BAPM\n2 DATE 4 MAR 1792\n") + "1 FAMC @F1@\n") + f"0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n1 CHIL @I3@\n{body}")


def wed(when: object) -> str:
    return f"1 MARR\n2 DATE {when}\n"


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def run_check(self, text: str, *args: str, baseline: str | None = None) -> str:
        path = self.folder / "tree.ged"
        path.write_text(f"{HEAD}{text}0 TRLR\n", encoding="utf-8")
        if baseline is not None:
            (self.folder / "old.ged").write_text(f"{HEAD}{baseline}0 TRLR\n", encoding="utf-8")
            args = ("--baseline", str(self.folder / "old.ged"), *args)
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            gedcom_check.main([str(path), *args])
        return out.getvalue()

    def report(self, text: str, *args: str, **kwargs) -> dict:
        return json.loads(self.run_check(text, "--json", *args, **kwargs))

    def part(self, text: str, title: str) -> list[str]:
        """Return the lines under the title of a list."""
        return next((block.splitlines()[1:] for block in text.split("\n\n") if block.lstrip("\n").startswith(title)), [])

    def draw(self, text: str, *args: str, tool=family_tree) -> tuple[str, str]:
        """Return the page and the messages of one picture."""
        source, page = self.folder / "picture.ged", self.folder / f"{tool.__name__.rpartition('.')[2]}.html"
        source.write_text(f"{HEAD}{text}0 TRLR\n", encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = tool.main([str(source), "-o", str(page), *args])
        self.assertEqual(code, 0, out.getvalue())
        return page.read_text(encoding="utf-8"), out.getvalue()

    def both(self, text: str, *args: str, centre: str = "@I3@") -> list[tuple[str, str]]:
        return [self.draw(text, *args), self.draw(text, "--person", centre, *args, tool=ancestor_fan)]

    def listed(self, tree: str, who: str = "@I1@", *args: str) -> str:
        found = self.report(tree, *args)
        lists = [name for name in ("possibly_living_people", "privacy_not_assessed_people", "historic_by_own_event") if any(f"{who} " in item for item in found[name])]
        self.assertEqual(len(lists), 1, lists)
        return lists[0]

    def shown(self, tree: str, name: str = "Manuel") -> bool:
        """Tell whether both pictures give a name. They must agree."""
        found = {name in page for page, _ in self.both(tree)}
        self.assertEqual(len(found), 1)
        return found.pop()

    def hidden(self, tree: str) -> None:
        self.assertEqual(self.listed(tree), "privacy_not_assessed_people")
        self.assertFalse(self.shown(tree))


class TestListsRound23(Base):
    def test_child_links_give_each_name_once(self):
        """Q2196"""
        for name in NAMES:
            with self.subTest(name=name):
                shown = self.part(self.run_check(person(1, name, life(1850, 1900) + "1 FAMC @F1@\n") + "0 @F1@ FAM\n1 CHIL @I1@\n1 NCHI 3\n"), "Child links with no citation")
                self.assertEqual(shown, [f"  - line 11: @I1@ {name.replace('/', '')}, child in @F1@"])
        # A list whose lines hold only an ID keeps the names.
        text = self.run_check(person(1, "Rosa /Barradela/", life(1850, 1840)))
        self.assertIn("  Names: @I1@ Rosa Barradela", self.part(text, "Chronology warnings"))

    def test_the_advice_of_the_privacy_lists_stands_once(self):
        """Q2197"""
        tree = "".join(person(n, NAMES[n % 5], life(RECENT - n % 9)) for n in range(1, 94))
        found = self.part(self.run_check(tree), "Possibly living")
        self.assertEqual(len([line for line in found if line.startswith("  - ")]), 93)
        self.assertEqual("\n".join(found).count("Review privacy."), 1)
        self.assertIn("without a death or burial. Review privacy.", found[0])
        self.assertEqual(found[1], f"  - @I1@ Łucja Żak (line 8): born {RECENT - 1}")
        self.assertTrue(all("Review privacy." in item for item in self.report(tree)["possibly_living_people"]))
        # Another reason stays in its row.
        mixed = tree + person(94, "Ana /Areosa/", f"1 BIRT\n2 DATE {RECENT}\n1 DEAT N\n") + person(95, "Eva /Lind/", f"1 BIRT\n2 DATE BET 1900 AND {RECENT}\n")
        found = self.part(self.run_check(mixed), "Possibly living")
        self.assertEqual("\n".join(found).count("Review privacy."), 3)
        self.assertRegex(found[-2], r"@I94@ Ana Areosa .*DEAT N\. Review privacy\.")
        self.assertRegex(found[-1], r"@I95@ Eva Lind .*may fall within the privacy window\. Review privacy\.")
        # One row stays as it was.
        self.assertRegex(self.part(self.run_check(person(1, "Rosa /Barradela/", life(RECENT))), "Possibly living")[0], r"born \d+, without a death or burial\. Review privacy\.\Z")
        found = self.part(self.run_check("".join(person(n, name) for n, name in enumerate(NAMES, 1))), "Not assessed for privacy")
        self.assertEqual((len(found), "\n".join(found).count("Review privacy.")), (6, 1))
        self.assertEqual(found[1], "  - @I1@ Rosa Barradela (line 5)")

    def test_english_qualifiers_count_as_their_codes(self):
        """Q2188"""
        def found(born: str, died: str, name: str = NAMES[0]) -> dict:
            return self.report(person(1, name, life(born, died)))

        for name in NAMES:
            with self.subTest(name=name):
                plain, spelled = found("ABT 1850", "12 May 1821", name), found("Abt. 1850", "12 May 1821", name)
                self.assertEqual(len(spelled["age_review"]), 1)
                self.assertEqual((spelled["age_review"], spelled["format_warnings"]), (plain["age_review"], []))
        for written, code in (("About 1850", "ABT 1850"), ("Before 1840", "BEF 1840"), ("Bef. 1840", "BEF 1840"), ("Aft. 1860", "AFT 1860"), ("After 1860", "AFT 1860"), ("Bet. 1850 and 1855", "BET 1850 AND 1855"),
                              ("Between 1850 and 1855", "BET 1850 AND 1855"), ("circa 1850", "ABT 1850"), ("Est. May 1850", "EST MAY 1850"), ("Cal. 1850", "CAL 1850"), ("@#DJULIAN@ Abt. 1850", "@#DJULIAN@ ABT 1850")):
            for other in ("1821", "1839", "1845", "1852", "1859", "1990"):
                with self.subTest(written=written, other=other):
                    for pair in ((written, other), (other, written)):
                        spelled, plain = found(*pair), found(*(code if part == written else part for part in pair))
                        keys = "age_review", "chronology_warnings", "format_warnings", "conflicting_dates", "possibly_living", "privacy_not_assessed"
                        self.assertEqual([spelled[key] for key in keys], [plain[key] for key in keys])
        # A close case stays quiet: each date keeps ten years on each side.
        self.assertEqual(found("Abt. 1850", "1841")["age_review"], [])
        self.assertEqual(found("Bef. 1840", "1840")["chronology_warnings"], [])
        text = self.run_check(person(1, NAMES[0], life("Before 1840") + "1 DEAT\n2 DATE Bet. 1900 and 1800\n") + person(2, NAMES[1], life("Aft. 1860", "1850")))
        self.assertIn("DATE range ends before it starts", text)
        self.assertIn("line 14: Aft. 1860", text)

    def test_other_words_before_a_date_still_warn(self):
        """Q2188: a doubtful word, a foreign word and a date that no code can hold."""
        for written in ("perhaps 1850", "około 1850", "около 1850", "близько 1850", "um 1850", "vers 1850", "Abt. 1850?", "About March 1850", "Bet. 1850-1855", "Bet. 1850", "Abt. 1850 (family story)",
                        "Abt. 12 May, 1850", "about 1850 or 1851", "Abt. 31 FEB 1850", "Abt. 1850/60"):
            with self.subTest(written=written):
                found = self.report(person(1, NAMES[0], f"1 CENS\n2 DATE {written}\n"))["format_warnings"]
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith("line 8: "))
        # Two faults side by side.
        found = self.report(person(1, NAMES[0], "1 CENS\n2 DATE Abt. 1850\n1 RESI\n2 DATE perhaps 1850\n1 OCCU\n2 DATE ok. 1850\n"))["format_warnings"]
        self.assertEqual([item.partition(":")[0] for item in found], ["line 10", "line 12"])
        self.assertEqual(gedcom_check._coded_date("Bet. 1850 and Abt. 1855"), "BET. 1850 AND ABT. 1855")

    def test_a_hidden_child_needs_no_citation(self):
        """Q2200"""
        def tree(name: str, more: str = "") -> str:
            return (person(1, name, more + "1 FAMC @F1@\n") + person(2, "Rui /Areosa/", life(1850, 1900) + "1 FAMC @F1@\n") + person(3, "Ana /Areosa/", life(1852, 1901) + "1 FAMC @F1@\n")
                    + "0 @F1@ FAM\n1 CHIL @I1@\n1 CHIL @I2@\n1 CHIL @I3@\n" + BOOK)

        old = tree("Rita /Areosa/", f"1 BIRT\n2 DATE {RECENT}\n2 SOUR @S1@\n3 PAGE 4\n")
        for name in ("Living /Areosa/", "Living //", "/Living/", "Private", "żyjąca /Areosa/", "Живая /Areosa/", "приховано //", "Lebend /Areosa/"):
            with self.subTest(name=name):
                found = self.report(tree(name), baseline=old)
                self.assertEqual([item.split()[2] for item in found["uncited_child_links"]], ["@I2@", "@I3@"])
                self.assertEqual(found["diff"]["uncited_counts"].get("child_links", [2, 2]), [2, 2])
        bare = self.report(tree("Living /Areosa/"), baseline=tree("Rita /Areosa/", f"1 BIRT\n2 DATE {RECENT}\n"))
        self.assertEqual(bare["diff"]["uncited_counts"]["child_links"], [2, 2])
        # A name that is only unknown, and a dead person, stay in the list.
        for name, more in (("Unknown /Areosa/", ""), ("Rita /Areosa/", ""), ("Maria Living /Areosa/", ""), ("Private /Areosa/", life(1890, 1917)), ("NN //", "")):
            with self.subTest(name=name):
                self.assertEqual(len(self.report(tree(name, more))["uncited_child_links"]), 3)


class TestComparisonRound23(Base):
    def added(self, more: str, base: str = life(1850, 1901), rest: str = BOOK, name: str = NAMES[0]) -> list[str]:
        text = self.run_check(person(1, name, base + more) + rest, baseline=person(1, name, base) + rest)
        return [line for line in self.part(text, "Added facts of records") if line.startswith("  - ")]

    def test_added_facts_give_date_place_and_page(self):
        """Q2193"""
        for name, place in zip(NAMES, ("Santa Eulália", "Kraków", "Полтава", "Київ", "Köln")):
            with self.subTest(name=name):
                self.assertEqual(self.added(f"1 BAPM\n2 DATE 10 Jan 1850\n2 PLAC {place}\n2 SOUR @S1@\n3 PAGE fl. 7\n", name=name),
                                 [f"  - @I1@ {name.replace('/', '')}: BAPM 10 Jan 1850, {place}; cites fl. 7 (current line 11)"])
        for more, shown in (("1 OCCU Lavradeira\n", "OCCU Lavradeira; no source (current line 11)"), ("1 RESI\n2 DATE 1871\n", "RESI 1871; no source (current line 11)"),
                            ("1 CENS\n2 PLAC Vilar\n2 SOUR @S1@\n", "CENS Vilar; cites a source without a page (current line 11)"),
                            ("1 EVEN\n2 TYPE secret errand\n2 DATE 1880\n", "EVEN 1880; no source (current line 11)"), ("1 EVEN\n2 TYPE illness\n2 DATE 1880\n", "EVEN added (current line 11)"), ("1 DSCR lame\n", "DSCR added; no source (current line 11)"),
                            ("1 RESI\n2 DATE Before 1871\n", "RESI Before 1871; no source (current line 11)"),
                            ("1 RESI\n2 DATE ask Ana\n2 PLAC ana@example.org\n", "RESI a text, a text; no source (current line 11)")):
            with self.subTest(more=more):
                self.assertEqual(self.added(more), [f"  - @I1@ Rosa Barradela: {shown}"])
        self.assertLess(len(self.added("1 RESI\n2 PLAC " + "Vilar de Cima, " * 12 + "\n")[0]), 170)
        # A date that an old event gained.
        found = self.run_check(person(1, NAMES[0], "1 BIRT\n2 DATE 1850\n2 PLAC Vilar\n1 DEAT Y\n") + BOOK, baseline=person(1, NAMES[0], "1 BIRT\n2 DATE 1850\n1 DEAT Y\n") + BOOK)
        self.assertEqual(self.part(found, "Added facts of records")[1], "  - @I1@ Rosa Barradela: BIRT PLAC Vilar; no source (current line 9)")
        self.assertEqual(found.count("Check it against its source"), 0)
        self.assertEqual(self.part(found, "Added facts of records")[0], "  Check each against its source.")
        # Two people side by side.
        old, new = (person(1, NAMES[0], life(1850, 1901) + more) + person(2, NAMES[1], life(1852, 1903) + more) + BOOK for more in ("", "1 CENS\n2 DATE 1871\n"))
        self.assertEqual([line.partition(": ")[2] for line in self.part(self.run_check(new, baseline=old), "Added facts of records")[1:]], ["CENS 1871; no source (current line 11)", "CENS 1871; no source (current line 19)"])

    def test_added_facts_of_people_under_review_give_the_tag_only(self):
        """Q2193"""
        event = "1 OCCU Costureira\n2 DATE 1877\n2 PLAC Porto\n2 SOUR @S1@\n3 PAGE fl. 7\n"
        secrets = ("Costureira", "1877", "Porto", "fl. 7")
        for base in (life(RECENT), "", "1 RESN confidential\n" + life(1850, 1901), "1 _LIVING Y\n", life(RECENT) + "1 DEAT N\n", "1 BIRT\n2 DATE AFT 1900\n", "1 RESN privacy\n" + life(1850, 1901)):
            with self.subTest(base=base):
                line = self.added(event + "1 RESI\n2 DATE AFT 1877\n", base)[0]
                self.assertRegex(line, r"\A  - @I1@.*: OCCU added \(current line \d+\)\Z")
                found = self.report(person(1, NAMES[0], base + event + "1 RESI\n2 DATE AFT 1877\n") + BOOK, baseline=person(1, NAMES[0], base) + BOOK)["diff"]
                text = json.dumps([found["added_facts"], found["added_fact_details"]], ensure_ascii=False)
                self.assertEqual([word for word in secrets if word in text], [])
        # The mark of the event, a recent date without a death, and a name that the lists hide.
        self.assertRegex(self.added("1 OCCU Costureira\n2 RESN privacy\n")[0], r": OCCU added \(current line \d+\)\Z")
        self.assertRegex(self.added(f"1 RESI\n2 DATE {RECENT}\n", life(1850))[0], r": RESI added \(current line \d+\)\Z")
        rest = person(2, "Teresa /Areosa/", life(RECENT)) + BOOK
        self.assertNotIn("Teresa", self.added("1 CENS\n2 DATE 1871\n2 PLAC with Teresa Areosa\n", rest=rest)[0])

        def family(own: str, body: str) -> str:
            return self.part(self.run_check(couple(body, own, life(1770, 1840)), baseline=couple("", own, life(1770, 1840))), "Added facts of records")[1]
        self.assertRegex(family("", "1 MARR\n2 DATE AFT 1790\n2 PLAC Vilar\n"), r": MARR added \(current line \d+\)\Z")
        self.assertRegex(family(life(RECENT), "1 MARR\n2 PLAC Vilar\n"), r": MARR added \(current line \d+\)\Z")
        self.assertRegex(family(life(1765, 1830), "1 MARR\n2 PLAC Vilar\n"), r": MARR Vilar; no source \(current line \d+\)\Z")

    def test_removed_facts_give_the_lost_value(self):
        """Q2194"""
        def removed(more: str, less: str = "", base: str = life(1824, 1890), name: str = NAMES[0]) -> list[str]:
            text = self.run_check(person(1, name, base + less), baseline=person(1, name, base + more))
            return [line.partition(": ")[2] for line in self.part(text, "Facts or citations removed") if line.startswith("  - ")]

        for name, place in zip(NAMES, ("Vilar de Cima", "Kraków", "Полтава", "Київ", "Köln")):
            with self.subTest(name=name):
                self.assertEqual(removed(f"1 RESI\n2 DATE 1850\n2 PLAC {place}\n", name=name), [f"RESI 1850, {place} (baseline line 11)"])
                self.assertEqual(removed(f"1 CENS\n2 DATE 1850\n2 PLAC {place}\n", "1 CENS\n2 DATE 1850\n", name=name), [f"CENS PLAC {place} (baseline line 13)"])
        self.assertEqual(removed("1 OCCU Lavradeira\n"), ["OCCU Lavradeira (baseline line 11)"])
        self.assertEqual(removed("1 DSCR lame\n"), ["DSCR (baseline line 11)"])
        self.assertEqual(removed("1 NOTE Lame since 1850\n"), ["NOTE (baseline line 11)"])
        self.assertEqual(removed("1 RESI\n2 DATE 1850\n1 OCCU Lavradeira\n"), ["OCCU Lavradeira (baseline line 13)", "RESI 1850 (baseline line 11)"])
        self.assertLess(len(removed("1 RESI\n2 PLAC " + "Vilar de Cima, " * 12 + "\n")[0]), 120)
        event = "1 RESI\n2 DATE 1850\n2 PLAC Vilar\n"
        for base in (life(RECENT), "", "1 RESN confidential\n" + life(1824, 1890), life(1824, 1890) + "1 _LIVING Y\n"):
            with self.subTest(base=base):
                self.assertRegex(removed(event, base=base)[0], r"\ARESI \(baseline line \d+\)\Z")
                found = self.report(person(1, NAMES[0], base), baseline=person(1, NAMES[0], base + event))["diff"]
                self.assertNotIn("Vilar", json.dumps(found))
        self.assertEqual(removed(event.replace("2 DATE", "2 RESN privacy\n2 DATE")), ["RESI (baseline line 11)"])
        # A removed death leaves a person whom nobody has assessed.
        self.assertEqual(removed("1 DEAT\n2 DATE 1890\n2 PLAC Vilar\n", base=""), ["DEAT (baseline line 7)"])


class TestPrivacyRound23(Base):
    def test_the_register_answers_for_a_person_without_dates(self):
        """Q2219"""
        case = self.folder / "case"
        case.mkdir()

        def check(born: str, status: str = "unknown", own: str = "", child: str = "", name: str = "António /Silva/") -> tuple[bool, bool, str]:
            with (case / "person-register.csv").open("w", encoding="utf-8", newline="") as handle:
                csv.writer(handle).writerows([["person_id", "preferred_label", "living_status", "birth_estimate", "candidate_status"], ["P-0002", "António Silva", status, born, ""]])
            (case / "relationship-register.csv").write_text("relationship_id,person_a_id,person_b_id,relationship_type,status\n", encoding="utf-8")
            tree = person(2, name, f"1 REFN P-0002\n{own}1 FAMS @F1@\n") + person(3, "Rui /Silva/", (child or life(1890, 1950)) + "1 FAMC @F1@\n") + "0 @F1@ FAM\n1 HUSB @I2@\n1 CHIL @I3@\n"
            found = self.report(tree, "--case-dir", str(case))
            text = self.run_check(tree, "--case-dir", str(case))
            self.assertEqual(found["register_errors"], [])
            self.assertEqual(len(found["privacy_not_assessed"]), len(found["privacy_not_assessed_people"]))
            return bool(found["privacy_not_assessed"]), any("living_status" in item for item in found["register_warnings"]), text

        for born, name in zip(("about 1860", "1860", "około 1860", "12 March 1860", "before 1870", "ABT 1860"), (*NAMES, NAMES[0])):
            with self.subTest(born=born):
                listed, warned, text = check(born, name=name)
                self.assertEqual((listed, warned), (False, False))
                self.assertNotIn("not assessed,", text.replace("0 not assessed,", ""))
                self.assertEqual(self.part(text, "Not assessed for privacy"), [])
        for born, status in (("about 1930", "unknown"), ("after 1860", "unknown"), ("", "unknown"), ("about 1860", "living"), ("1860-", "unknown"), ("perhaps 1860", "unknown"), ("about 1860", "living person")):
            with self.subTest(born=born, status=status):
                self.assertEqual(check(born, status)[:2], (True, True))
        # The tree knows better: a living mark, a recent event or a recent child.
        for more in ({"own": f"1 RESI\n2 DATE {RECENT}\n"}, {"child": life(RECENT)}):
            with self.subTest(more=more):
                self.assertEqual(check("about 1860", **more)[:2], (True, True))
        self.assertTrue(check("about 1860", own="1 _LIVING Y\n")[1])
        self.assertTrue(check("about 1860", own=life(RECENT))[1])


NOTES = ("está viva", "She has not died", "仍健在", "She is not\n2 CONT dead", "żyje", "жива", "sie lebt noch", "è ancora viva", "toujours en vie", "존명", "Two sons")


class TestReviewRound23(Base):
    """The faults that a reviewer proved in the first version. Each name has the number of the fault."""

    def test_06_names_of_private_people_on_a_page(self):
        """Q2193, Q2194"""
        dead = person(1, "Rosa /Barradela/", "1 DEAT Y\n{}")
        fact = "1 BAPM\n2 PLAC Vilar\n2 SOUR @S1@\n3 PAGE {}\n"
        for name, page in (("明 /林/", "林明"), ("明 /林/", "林 明"), ("明 /林/", "明林, 7"), ("민준 /김/", "김민준"), ("J /Żak/", "J Żak"), ("Анна /Мельник/", "Мельник Анна")):
            hidden = person(2, name, "1 RESN privacy\n") + BOOK
            for old, new in ((dead.format("") + hidden, dead.format(fact.format(page)) + hidden), (dead.format(fact.format(page)) + hidden, dead.format("") + hidden)):
                with self.subTest(page=page):
                    self.assertNotIn(page, self.run_check(new, baseline=old))
        old = dead.format("") + person(2, "Teresa /Areosa/") + BOOK
        new = dead.format(fact.format("Teresa Areosa")) + person(2, "Living //") + BOOK
        self.assertNotIn("Teresa Areosa", self.run_check(new, baseline=old))
        self.assertIn("cites 林明", self.run_check(dead.format(fact.format("林明")) + person(2, "Rui /Areosa/", life(1850, 1900)) + BOOK, baseline=dead.format("") + person(2, "Rui /Areosa/", life(1850, 1900)) + BOOK))

    def test_07_the_register_calls_a_person_living(self):
        """Q2193, Q2194, Q2190"""
        case = self.folder / "case"
        case.mkdir()

        def compare(status: str, born: str = "", reverse: bool = False, refn: str = "P-0001") -> tuple[str, str]:
            (case / "person-register.csv").write_text(f"person_id,living_status,birth_estimate\nP-0001,{status},{born}\n", encoding="utf-8")
            (case / "relationship-register.csv").write_text("relationship_id,person_a_id,relationship_type,person_b_id,status\n", encoding="utf-8")
            trees = [couple("", f"1 OCCU\n2 DATE 1790\n1 REFN {refn}\n" + own) for own in ("", "1 RESI\n2 PLAC Milldale\n")]
            old, new = trees[::-1] if reverse else trees
            return self.run_check(new, "--case-dir", str(case), baseline=old), self.listed(new, "@I1@", "--case-dir", str(case))

        for reverse in (False, True):
            for status, born in (("living", ""), ("Living", "about 1860"), ("unknown", "after 1900")):
                with self.subTest(status=status, reverse=reverse):
                    text, where = compare(status, born, reverse)
                    self.assertEqual(where, "historic_by_own_event")
                    self.assertNotIn("Milldale", text)
            self.assertNotIn("Milldale", compare("living", "", reverse, "p-1")[0])
            self.assertIn("Milldale", compare("deceased", "", reverse)[0])
            self.assertIn("Milldale", compare("unknown", "", reverse)[0])
        # Nobody can tell who lives by a register without the right columns.
        (case / "person-register.csv").write_text("person_id;living_status\nP-0001;living\n", encoding="utf-8")
        self.assertNotIn("Milldale", self.run_check(couple("", "1 OCCU\n2 DATE 1790\n1 REFN P-0001\n1 RESI\n2 PLAC Milldale\n"), "--case-dir", str(case), baseline=couple("", "1 OCCU\n2 DATE 1790\n1 REFN P-0001\n")))

    def test_07_a_family_without_the_link_back_and_a_person_under_review_before(self):
        """Q2193, Q2194"""
        tree = person(1, "Rosa /Barradela/", "1 _LIVING Y\n1 FAMS @F1@\n") + "0 @F1@ FAM\n"
        more = tree + "1 MARR\n2 PLAC Milldale\n"
        self.assertNotIn("Milldale", self.run_check(more, baseline=tree))
        self.assertNotIn("Milldale", self.run_check(tree, baseline=more))
        self.assertNotIn("Milldale", self.run_check(person(1, NAMES[0], "1 DEAT Y\n"), baseline=person(1, NAMES[0], "1 RESI\n2 PLAC Milldale\n")))

    def test_08_a_first_name_that_also_joins_surnames(self):
        """Q2222"""
        for name, title in (("Van /Nuvak/", "Van Nuvak"), ("Ben /Groß/", "Für Ben Groß"), ("San /Żak/", "San Żak")):
            for _, said in self.both(person(1, name) + person(3, "Rui /Areosa/", life(1850, 1900)), "--title", title):
                with self.subTest(title=title):
                    self.assertIn("the title names the person at line 5", said)
        for _, said in self.both(person(1, "Jan /van Nuvak/") + person(3, "Rui /van Nuvak/", life(1850, 1900)), "--title", "The van Nuvak family"):
            self.assertNotIn("the title", said)

    def test_08_a_namesake_outside_the_picture(self):
        """Q2222"""
        tree = person(1, "Yara /Nivo/") + person(3, "Yara /Nivo/", "1 DEAT Y\n")
        for tool, more in ((family_tree, ("--generations", "0")), (ancestor_fan, ())):
            self.assertIn("the title names the person at line 5", self.draw(tree, "--title", "Yara Nivo", "--person", "@I1@", *more, tool=tool)[1])
        self.assertNotIn("the title", self.draw(tree, "--title", "Yara Nivo")[1])

    def test_09_an_open_estimate_in_the_register(self):
        """Q2219"""
        case = self.folder / "case"
        case.mkdir()

        def notices(born: str, own: str = "") -> int:
            (case / "person-register.csv").write_text(f"person_id,living_status,birth_estimate\nP-0001,unknown,{born}\n", encoding="utf-8")
            (case / "relationship-register.csv").write_text("relationship_id,person_a_id,relationship_type,person_b_id,status\n", encoding="utf-8")
            found = self.report(person(1, NAMES[0], "1 REFN P-0001\n" + own), "--case-dir", str(case))
            return len(found["privacy_not_assessed_people"]) + sum("living_status" in item for item in found["register_warnings"])

        for born in ("después de 1900", "después de 1900", "desde 1860", "depois de 1860", "dopo il 1860", "nach 1860", "po 1860", "после 1860", "після 1860", "après 1860", "1860-", "1860?", "1860+", "> 1860", "≥1860", "from 1860", "1860 or later",
                     "not before 1860", "1860…", "18600", "186", "1860 to ?", "late 1860s?", "1860 -"):
            with self.subTest(born=born):
                self.assertEqual(notices(born), 2)
        for born in ("about 1860", "before 1870", "około 1860", "около 1860", "12 March 1860", "between 1850 and 1860", "1850-1860", "1860"):
            with self.subTest(born=born):
                self.assertEqual(notices(born), 0)
        for own in ("1 _MILT\n2 DATE 2022\n", "1 NO DEAT\n", "1 RESI\n2 DATE AFT 1890\n", "1 NOTE She is still alive.\n"):
            with self.subTest(own=own):
                self.assertEqual(notices("about 1860", own), 2)

    def test_10_a_slash_in_a_residence(self):
        """Q2193, Q2194"""
        dead = person(1, "Rosa /Barradela/", "1 DEAT Y\n")
        self.assertIn("RESI Flat 1/2; no source (current line 8)", self.run_check(dead + "1 RESI Flat 1/2\n", baseline=dead))
        self.assertIn("RESI Flat 1/2 (baseline line 8)", self.run_check(dead, baseline=dead + "1 RESI Flat 1/2\n"))

    def test_11_a_title_of_one_word(self):
        """Q2222"""
        rest = person(3, "Rui /Areosa/", life(1850, 1900))
        for name, title in (("Teresa /Nuvak/", "Teresa"), ("Teresa /Nuvak/", "NUVAK"), ("Łucja /Żak/", "Lucja"), ("Анна /Мельник/", "Анна!"), ("Оксана /Їжак/", "Їжак"), ("Jürgen /von Groß/", "Groß"), ("Ana /Sá/", "Ana"), ("明 /林/", "林明")):
            for _, said in self.both(person(1, name) + rest, "--title", title):
                with self.subTest(title=title):
                    self.assertRegex(said, r"Note: the title gives [\w ]+ of the person at line 5, whom the picture hides\.")
        for name, title in (("Teresa /Areosa/", "Areosa"), ("Rui /Żak/", "Rui"), ("Teresa /Nuvak/", "Ancestors"), ("Jürgen /von Groß/", "von"), ("Teresa /Nuvak/", "1900")):
            for _, said in self.both(person(1, name) + rest, "--title", title, centre="@I3@"):
                with self.subTest(title=title):
                    self.assertNotIn("the title", said)


class TestSecondReviewRound23(Base):
    """The second look: an old marriage opens nobody, and a value stays out if anything near the person is late or unclear."""

    def compare(self, before: str, added: str, after: str = "") -> str:
        """Return the text and the JSON of both directions, for a fact that stands in one file only."""
        trees = before + after, before + added + after
        return "".join(self.run_check(new, *more, baseline=old) for old, new in (trees, trees[::-1]) for more in ((), ("--json",)))

    def test_1_to_4_an_old_marriage_opens_nobody(self):
        """Q2190, Q2189 are out: in real files nobody gains from them."""
        cases = {"marriage": "", "late mother": "1 FAMC @F2@\n", "late partner": "", "adoption": "1 ADOP\n2 FAMC @F2@\n", **{note: f"1 NOTE {note}\n" for note in NOTES}}
        for name, own in cases.items():
            tree = couple(wed("7 MAY 1790"), own, wife="1 BIRT\n2 DATE 1900\n" if name == "late partner" else "") + person(4, "Ana /Areosa/", "1 BIRT\n2 DATE 1900\n1 FAMS @F2@\n") + (
                "0 @F2@ FAM\n1 WIFE @I4@\n1 RESI\n2 DATE 2020\n")
            with self.subTest(name=name):
                self.hidden(tree)
        for own in ("1 OCCU\n2 DATE 1795\n", ""):
            self.assertFalse(self.shown(couple(wed("1790"), own)))

    def test_5_a_private_name_without_latin_word_borders(self):
        """Q2193, Q2194"""
        dead = person(1, "Rosa /Barradela/", "1 DEAT Y\n")
        for name, page in (("林明", "林明"), ("林明", "明林 7"), ("林 明", "林明"), ("/林/ 明", "林明"), ("김민준", "김민준"), ("สมชาย ใจดี", "สมชายใจดี"), ("やまだ はなこ", "やまだはなこ"), ("Teresa", "Teresa, fl. 7"), ("Оксана", "Оксана")):
            hidden = person(2, name, "1 RESN privacy\n") + BOOK
            with self.subTest(name=name, page=page):
                self.assertNotIn(page, self.compare(dead, f"1 BAPM\n2 PLAC Vilar\n2 SOUR @S1@\n3 PAGE {page}\n", hidden))
        self.assertIn("北京, fl. 7", self.compare(dead, "1 BAPM\n2 SOUR @S1@\n3 PAGE 北京, fl. 7\n", person(2, "林明", "1 RESN privacy\n") + BOOK))

    def test_6_an_unclear_year_or_a_late_relative_keeps_the_value_out(self):
        """Q2193, Q2194"""
        fact = "1 RESI\n2 PLAC Starwick\n"
        alone = ["1 BIRT\n2 DATE 12020\n", "1 BIRT\n2 DATE 1900\n3 PHRASE actually 2000\n", life(1800) + "1 NO DEAT\n2 DATE 2023\n", life(1800, 1850) + "1 NO DEAT\n", life(1800) + "1 OCCU\n2 DATE 31 FEB 1830\n",
                 life(1800) + "1 OCCU\n2 DATE AFT 1830\n", life(1800) + "1 CENS\n2 DATE recent\n", life("BET 1772 AND 32"), life("1750 B.C."), life("1776/66"), life("1790/95")] + [f"1 OCCU\n2 DATE 1890\n1 NOTE {note}\n" for note in NOTES]
        for own in alone:
            with self.subTest(own=own):
                self.assertNotIn("Starwick", self.compare(person(1, "Rosa /Barradela/", own), fact))
        mother = person(4, "Ana /Areosa/", "{}1 FAMS @F2@\n")
        for link in ("1 FAMC @F2@\n", "1 ADOP\n2 FAMC @F2@\n", "1 FAMS @F2@\n"):
            for body, event in (("1 BIRT\n2 DATE 1930\n", ""), ("1 BIRT\n2 DATE 12020\n", ""), ("", "1 RESI\n2 DATE 2020\n"), ("1 FAMS @F3@\n", "")):
                end = mother.format(body) + f"0 @F2@ FAM\n1 WIFE @I4@\n{event}" + "0 @F3@ FAM\n1 CHIL @I5@\n" + person(5, "Rui /Areosa/", life(2000) + "1 FAMC @F3@\n")
                text = self.compare(person(1, "Rosa /Barradela/", life(1800) + link), fact, end)
                with self.subTest(link=link, body=body, event=event):
                    # A mother can have children in another family. That tells nothing of her first child.
                    (self.assertIn if "F3" in body and "FAMS" not in link else self.assertNotIn)("Starwick", text)
        for own in (life(1800), life("7 MAY 1800"), life("BET 1800 AND 1805"), life("5 FEB 1799/00"), life("ABT 1800"), life("BEF 1800") + "1 CHAN\n2 DATE 3 MAR 2024\n", "1 DEAT Y\n1 NOTE Two sons\n", life(1800, 1850) + "1 NOTE está viva\n"):
            with self.subTest(quiet=own):
                self.assertIn("Starwick", self.compare(person(1, "Rosa /Barradela/", own), fact))

    def test_6_a_birth_year_of_five_digits_asks_for_a_review(self):
        """Q2193, Q2194"""
        for when in ("12020", "7 MAY 12020", "ABT 18500"):
            with self.subTest(when=when):
                tree = person(1, "Rosa /Barradela/", f"1 BIRT\n2 DATE {when}\n1 DEAT N\n")
                self.assertEqual(self.listed(tree), "privacy_not_assessed_people")
                self.assertNotIn("Rosa", self.run_check(tree))
        self.assertEqual(self.report(person(1, "Rosa /Barradela/", life(1850)))["privacy_not_assessed"], [])

    def test_the_register_clears_nobody_with_a_note_or_a_late_relative(self):
        """Q2219"""
        case = self.folder / "case"
        case.mkdir()
        (case / "person-register.csv").write_text("person_id,living_status,birth_estimate\nP-0001,unknown,about 1860\n", encoding="utf-8")
        (case / "relationship-register.csv").write_text("relationship_id,person_a_id,relationship_type,person_b_id,status\n", encoding="utf-8")
        late = {"mother": "1 FAMC @F2@\n", "adoption": "1 ADOP\n2 FAMC @F2@\n", "partner": "1 FAMS @F2@\n", **{note: f"1 NOTE {note}\n" for note in NOTES}}
        for name, own in {**late, "": ""}.items():
            tree = person(1, "Rosa /Barradela/", "1 REFN P-0001\n" + own) + person(4, "Ana /Areosa/", "1 BIRT\n2 DATE 1930\n1 FAMS @F2@\n") + "0 @F2@ FAM\n1 WIFE @I4@\n"
            with self.subTest(name=name):
                self.assertEqual(any("@I1@" in item for item in self.report(tree, "--case-dir", str(case))["privacy_not_assessed_people"]), bool(name))


class TestThirdReviewRound23(Base):
    """The last look: a printed value is surely safe, and no warning of the version before is lost."""
    compare = TestSecondReviewRound23.compare

    def test_1_any_word_of_a_withheld_name_keeps_a_value_out(self):
        """Q2193, Q2194"""
        def told(before: str, fact: str, after: str) -> str:
            """Return the lines on Nebo. Other lists may name the person under review."""
            return "\n".join(line for line in self.compare(before, fact, after).splitlines() if "@I1@" in line)

        dead = person(1, "Nebo /Folen/", "1 DEAT\n2 DATE 1860\n")
        pages = (("Yến /Lê/", "Yến Lê"), ("Yến /Lê/", "Le, fl. 7"), ("Yến /Lê/", "YEN"), ("Yến /Lê/", "Ye\u0302\u0301n"), ("Zira /Zira/", "Zira Zira"), ("M Vera", "M Vera"), ("J. Ana /Żak/", "book of J"), ("Łucja /Żak/", "Zak 1850"),
                 ("Jürgen /Groß/", "Juergen"), ("Jürgen /Groß/", "GROSS"), ("Оксана /Їжак/", "Їжак"), ("Rui /Areosa/\n2 NICK Tito", "Tito"), ("Rui /Areosa/\n1 NAME Van /Nuva/", "Van"), ("Rui /Areosa/\n1 _MARNM Odra", "Odra"))
        for mark in ("1 RESN privacy\n", "1 _LIVING Y\n", "1 __LIVING Y\n", life(RECENT), ""):
            for name, page in pages:
                for fact in (f"1 BAPM\n2 SOUR @S1@\n3 PAGE {page}\n", f"1 RESI\n2 PLAC {page}\n2 SOUR @S1@\n", f"1 OCCU {page}\n2 SOUR @S1@\n"):
                    with self.subTest(mark=mark, name=name, fact=fact):
                        found = told(dead, fact, person(2, name, mark) + BOOK)
                        self.assertIn(fact[2:6], found)
                        self.assertNotIn(page, found)
        # The names of dead people, and a number in a name, keep nothing out.
        for name, own, page in (("Yến /Lê/", life(1800, 1850), "Yến Lê"), ("Rui 7 /Areosa/", "1 RESN privacy\n", "fl. 7"), ("Yến /Lê/", "1 RESN privacy\n", "Leiria, fl. 7")):
            with self.subTest(name=name, page=page):
                self.assertEqual(self.compare(dead, f"1 BAPM\n2 SOUR @S1@\n3 PAGE {page}\n", person(2, name, own) + BOOK).count(f"cites {page}"), 2)
        # A person who left the tree.
        self.assertNotIn("with Teresa", self.run_check(dead + "1 RESI\n2 PLAC with Teresa\n" + BOOK, baseline=dead + person(2, "Teresa /Areosa/") + BOOK))

    def test_2_a_family_value_needs_a_spouse_and_no_open_member(self):
        """Q2193, Q2194"""
        fact = "1 RESI\n2 PLAC Starwick\n"
        old, child = life(1800, 1850), "1 CHIL @I1@\n"

        def family(own: str, links: str = child, spouse: str = "", back: str = "1 FAMC @F1@\n") -> str:
            return person(1, "Zorina /Nuvak/", own + back) + (person(2, "Rui /Nuvak/", spouse) if spouse else "") + f"0 @F1@ FAM\n{links}"

        wife = child + "1 WIFE @I2@\n"
        for name, tree in {
                "only a marked child": family("1 _LIVING Y\n"), "only a private child": family("1 RESN privacy\n"), "only a dead child": family(old), "nobody": "0 @F1@ FAM\n", "marked child": family("1 _LIVING Y\n", wife, old),
                "private child": family("1 RESN privacy\n", wife, old), "recent child": family(life(RECENT), wife, life(1800, 1990)), "child without dates": family("", wife, "1 DEAT Y\n"), "child with one link": family("1 _LIVING Y\n", "1 WIFE @I2@\n", old),
                "adopted child": family("1 _LIVING Y\n", "1 WIFE @I2@\n", old, "1 ADOP\n2 FAMC @F1@\n"), "lost child": family(old, wife + "1 CHIL @I9@\n", old), "lost spouse": family(old, wife + "1 HUSB @I9@\n", old), "living spouse": family(old, wife, "1 _LIVING Y\n")}.items():
            with self.subTest(name=name):
                self.assertNotIn("Starwick", self.compare(tree, fact))
        for name, tree in {"all dead": family(old, wife, old), "old dates": family(life(1800), wife, life(1770)), "spouse with one link": family(old, child, old + "1 FAMS @F1@\n"), "no child": person(2, "Rui /Nuvak/", old) + "0 @F1@ FAM\n1 HUSB @I2@\n"}.items():
            with self.subTest(name=name):
                self.assertIn("Starwick", self.compare(tree, fact))
        # One file with an open child is enough.
        self.assertNotIn("Starwick", self.run_check(family(old, wife, old) + fact, baseline=family("1 _LIVING Y\n", wife, old)))

    def test_3_and_4_a_title_with_a_full_or_other_name_of_a_hidden_person(self):
        """Q2222"""
        rest = person(3, "Rui /Areosa/", life(1850, 1900))
        for name, title in (("Nilo /Nuva/\n1 NAME Van /Nuva/", "Van Nuva"), ("Aye /Aye/", "For Aye Aye"), ("Nilo /Nuva/\n1 NAME Ben /Żak/", "ben zak")):
            for _, said in self.both(person(1, name, "1 _LIVING Y\n") + rest, "--title", title, centre="@I1@"):
                with self.subTest(title=title):
                    self.assertEqual(said.count("the title names the person at line 5"), 1)
        for other in ("Rose /Dale/\n1 NAME Robin /May/", "Robin /May/\n1 NAME Rose /Dale/"):
            for _, said in self.both(person(1, "Rose /May/", "1 _LIVING Y\n") + person(3, other, life(1850, 1900)), "--title", "Rose May"):
                with self.subTest(other=other):
                    self.assertEqual(said.count("the title names the person at line 5"), 1)
        for _, said in self.both(person(1, "Rose /May/", "1 _LIVING Y\n") + person(3, "Rose /May/", life(1850, 1900)), "--title", "Rose May"):
            self.assertNotIn("the title", said)

    def test_5_an_initial_hides_no_child_link(self):
        """Q2200"""
        def links(name: str, own: str = life(1736)) -> tuple[int, int]:
            old, family = person(1, name, own), "1 FAMC @F1@\n0 @F1@ FAM\n1 CHIL @I1@\n"
            found = self.report(old + family, baseline=old)
            return len(found["uncited_child_links"]), len(found["diff"]["new_uncited"])

        for name in ("X /Zino/\n1 NAME Xavier /Zino/", "X /Zino/", "XX /Zino/", "Living /Zino/\n1 NAME Xavier /Zino/"):
            with self.subTest(name=name):
                self.assertEqual(links(name), (1, 1))
        for name in ("Living /Zino/", "Private //", "Living X /Zino/"):
            with self.subTest(name=name):
                self.assertEqual(links(name, ""), (0, 0))
        # The note on people without dates follows the same rule.
        self.assertIn("see line 5", self.draw(person(1, "X /Zino/") + person(3, "Rui /Areosa/", life(1850, 1900)))[1])


class TestPicturesRound23(Base):
    def test_no_advice_for_people_hidden_on_purpose(self):
        """Q2199"""
        rest = person(3, "Bento /Areosa/", life(1850, 1900) + "1 FAMC @F1@\n") + "0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I3@\n"
        for name in ("Living //", "Living /Quintelas/", "/Living/", "Private", "żyjący /Żak/", "Живой /Мельник/", "приховано //", "Lebend /Groß/", "//", ""):
            with self.subTest(name=name):
                for _, said in self.both(person(1, name, "1 FAMS @F1@\n") + rest):
                    self.assertNotIn("DEAT Y", said)
        for name in (*NAMES, "Unknown /Areosa/", "NN /Areosa/", "Living Maria /Areosa/"):
            with self.subTest(name=name):
                for _, said in self.both(person(1, name, "1 FAMS @F1@\n") + rest):
                    self.assertIn('gives no date of birth or death for 1 of 1 hidden people, see line 5. If a source shows that a person died, add the date, or "1 DEAT Y".', said)

    def test_the_title_gives_the_first_name_and_one_surname_of_a_hidden_person(self):
        """Q2222"""
        tree = (person(1, "Maria Teresa /Silva Rocha/", life(RECENT) + "1 FAMC @F1@\n") + person(2, "Rosa Lima /Barbosa/", life(1850, 1900) + "1 FAMS @F1@\n") + "0 @F1@ FAM\n1 WIFE @I2@\n1 CHIL @I1@\n")
        for title in ("Maria Teresa Rocha", "Teresa Silva Rocha", "Teresa Rocha", "For Teresa, 75 years", "Maria Teresa Silva Rocha", "MARIA SILVA", "Rocha, Teresa"):
            for _, said in self.both(tree, "--title", title, centre="@I1@"):
                with self.subTest(title=title):
                    self.assertIn("at line 5", said)
                    self.assertRegex(said, r"Note: the title .* Choose another --title before you share it\.")
                    self.assertNotIn("Teresa", said)
        for title in ("Silva Rocha family", "Areosa 1889", "Rosa Lima", "Rosa Barbosa", "Silva and Rocha", "Família Silva", "Teresina de Cima"):
            for _, said in self.both(tree, "--title", title, centre="@I1@"):
                with self.subTest(title=title):
                    self.assertNotIn("the title", said)

    def test_titles_in_other_languages(self):
        """Q2222"""
        def note(hidden: str, title: str, *shown: str) -> bool:
            tree = person(1, hidden, life(RECENT)) + "".join(person(n, name, life(1850, 1900)) for n, name in enumerate(shown, 2))
            return "the title" in self.draw(tree, "--title", title)[1]

        for hidden, title in (("Łucja /Żak-Nowak/", "Łucja Nowak i jej rodzina"), ("Łucja /Żak/", "Dla: Lucja Zak"), ("Анна /Мельник/", "Анна Мельник и предки"), ("Оксана /Їжак/", "Оксана, 60 років"),
                              ("Jürgen Karl /von der Groß/", "Jürgen Groß 1950"), ("/Nagy/ István", "Nagy István"), ("Ana /de Souza/", "Ana de Souza"), ("Juan /García y Vega/", "Juan Vega"), ("J. /Silva/", "J Silva family")):
            with self.subTest(title=title):
                self.assertTrue(note(hidden, title, "Rui /Areosa/"))
        for hidden, title, *shown in (("Łucja /Żak/", "Rodzina Żak", "Jan /Żak/"), ("Анна /Мельник/", "Семья Мельник", "Иван /Мельник/"), ("Анна /Мельник/", "Анна Мельник", "Анна /Мельник/"), ("Jürgen /von der Groß/", "Die Familie von der Groß", "Karl /Groß/"),
                                      ("Ana /de Souza/", "Casa de Ana Areosa", "Ana /Areosa/"), ("Ana /Souza/", "Ana 1889", "Rui /Areosa/"), ("Maria /Silva/", "Maria, 1889", "Maria /Areosa/"),
                                      ("Оксана /Їжак/", "Рід Їжак", "Іван /Їжак/"), ("Maria Areosa /Silva/", "Areosa 1889", "Rui /Areosa/")):
            with self.subTest(title=title, hidden=hidden):
                self.assertFalse(note(hidden, title, *shown))

    def test_a_new_drawing_names_the_older_pdf_and_image(self):
        """Q2227"""
        chrome = b"%PDF-1.4\n<</Creator (Mozilla/5.0 HeadlessChrome/159.0.0.0)\n/Producer (Skia/PDF m159)>>\n%%EOF\n"
        tree = couple(wed("7 MAY 1790"))
        for tool, stem, args in ((family_tree, "family_tree", ()), (ancestor_fan, "ancestor_fan", ("--person", "@I3@"))):
            def said() -> list[str]:
                return [line for line in self.draw(tree, *args, tool=tool)[1].splitlines() if ".pdf" in line or ".png" in line]
            with self.subTest(tool=stem):
                pdf, png = (self.folder / f"{stem}.{kind}" for kind in ("pdf", "png"))
                pdf.write_bytes(chrome)
                self.assertEqual(said(), [], "first drawing")
                line, = said()
                for word in (f"{stem}.pdf", "build_pdf.py --html"):
                    self.assertIn(word, line)
                self.assertNotIn(".png", line)
                png.write_bytes(b"\x89PNG\r\n")
                line, = said()
                for word in (f"{stem}.pdf", f"{stem}.png", "build_pdf.py --html"):
                    self.assertIn(word, line)
                pdf.unlink()
                line, = said()
                self.assertIn(f"{stem}.png", line)
                png.unlink()
                self.assertEqual(said(), [])
                pdf.write_bytes(b"%PDF-1.4\n<</Creator (Word)>>\n%%EOF\n")
                self.assertEqual(said(), [], "a PDF of another program")
                pdf.unlink()

    def test_long_texts_take_little_time(self):
        """Each pattern of this round reads a long text once."""
        started = time.process_time()
        for text in ("Abt. " * 6000, "Bet. 1850 and " * 2500, "about " + "1" * 30000, "A" * 100000, "Bet. " + " " * 30000 + "1850", "~" * 30000):
            gedcom_check._coded_date(text)
            self.run_check(person(1, NAMES[0], f"1 CENS\n2 DATE {text}\n"))
        for title in ("Teresa " * 5000, "A" * 100000):
            self.draw(person(1, "Maria Teresa /Silva Rocha/", life(RECENT)) + person(2, "Rui /Areosa/", life(1850, 1900)), "--title", title)
        self.assertLess(time.process_time() - started, 30)


if __name__ == "__main__":
    unittest.main()
