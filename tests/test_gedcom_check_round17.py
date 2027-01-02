"""Fictional GEDCOM trees for the seventeenth review of gedcom_check."""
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
        return cls(2026, 12, 29)


def head(version: str = "5.5.1") -> str:
    return f"0 HEAD\n1 GEDC\n2 VERS {version}\n" + ("1 CHAR UTF-8\n" if version.startswith("5") else "")


def couple(husband: str, wife: str, husband_sex: str = "M", wife_sex: str = "F") -> str:
    """The BIRT dates stand on lines 9 and 16 of a 5.5.1 file."""
    return (f"0 @I1@ INDI\n1 NAME Karol /Wit/\n1 SEX {husband_sex}\n1 BIRT\n2 DATE {husband}\n1 DEAT Y\n1 FAMS @F1@\n"
            f"0 @I2@ INDI\n1 NAME Maria /Mill/\n1 SEX {wife_sex}\n1 BIRT\n2 DATE {wife}\n1 DEAT Y\n1 FAMS @F1@\n"
            "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n")


def tree(people: str, *families: tuple, more: dict | None = None, extra: str = "", version: str = "5.5.1") -> str:
    """Build a tree. People are words such as 1M, 2F or 3?, and a family is (husband, wife, child, ...).

    A child can be (number, lines under FAMC). More holds further lines of one person, under its number.
    """
    links: dict[int, str] = {}
    records = ""
    for number, (husband, wife, *children) in enumerate(families, 1):
        records += f"0 @F{number}@ FAM\n"
        for role, spouse in (("HUSB", husband), ("WIFE", wife)):
            if spouse:
                records += f"1 {role} @I{spouse}@\n"
                links[spouse] = links.get(spouse, "") + f"1 FAMS @F{number}@\n"
        for child in children:
            child, below = child if isinstance(child, tuple) else (child, "")
            records += f"1 CHIL @I{child}@\n"
            links[child] = links.get(child, "") + f"1 FAMC @F{number}@\n{below}"
    text = head(version)
    for word in people.split():
        number, sex = int(word[:-1]), word[-1]
        text += (f"0 @I{number}@ INDI\n1 NAME Person{number} /Mill/\n" + (f"1 SEX {sex}\n" if sex != "?" else "")
                 + "1 DEAT\n2 DATE 1900\n" + links.get(number, "") + (more or {}).get(number, ""))
    return text + records + extra + "0 TRLR\n"


class TestGedcomCheckRound17(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tree.ged"
        self.baseline = self.path.with_name("old.ged")
        clock = patch.object(gedcom_check, "date", Clock)
        clock.start()
        self.addCleanup(clock.stop)

    def run_main(self, *args: str, code: int = 0) -> str:
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(gedcom_check.main([str(self.path), *args]), code, out.getvalue() + err.getvalue())
        self.err = err.getvalue()
        return out.getvalue()

    def check(self, text: str, *args: str, code: int = 0) -> dict:
        self.path.write_text(text, encoding="utf-8")
        self.text = self.run_main(*args, code=code)
        return json.loads(self.run_main(*args, "--json", code=code))

    # Births of a couple

    def apart(self, husband: str, wife: str) -> list[str]:
        found = self.check(head() + couple(husband, wife) + "0 TRLR\n")
        self.assertEqual(found["summary"]["errors"], 0)
        return [item for item in found["age_review"] if "years apart" in item]

    def test_couple_born_forty_years_apart(self):
        """Q1608: births 40 or more years apart give one review line with both lines of the file."""
        found = self.apart("1812", "1861")
        self.assertEqual(len(found), 1)
        for part in ("@F1@", "@I1@", "@I2@", "49 years apart", "BIRT line 9", "BIRT line 16", "namesake"):
            self.assertIn(part, found[0])
        self.assertIn(found[0], self.text)
        self.assertEqual(len(self.apart("1861", "1812")), 1)
        for husband, wife in (("1812", "1852"), ("5 JAN 1812", "6 JAN 1852"), ("ABT 1810", "1855"), ("EST 1810", "ABT 1856"),
                              ("@#DJULIAN@ 3 MAR 1810", "3 MAR 1851")):
            with self.subTest(husband=husband, wife=wife):
                self.assertEqual(len(self.apart(husband, wife)), 1)

    def test_couple_with_a_common_age_gap_stays_quiet(self):
        """Q1608: a gap of 25 years, a rough date with a gap below 45 and a bound give no line."""
        for husband, wife in (("1812", "1837"), ("1812", "1851"), ("5 JAN 1812", "4 JAN 1852"), ("ABT 1812", "1856"), ("1812", "EST 1856"),
                              ("CAL 1812", "ABT 1856"), ("BEF 1812", "1861"), ("AFT 1812", "1861"), ("BET 1800 AND 1850", "1861"), ("1812?", "1861"),
                              ("(około 1812)", "1861"), ("około 1812", "1861"), ("до 1812", "1861"), ("um 1812", "1861"), ("", "1861")):
            with self.subTest(husband=husband, wife=wife):
                self.assertEqual(self.apart(husband, wife), [])

    def test_age_gap_is_new_against_the_baseline(self):
        """Q1608: a comparison names a gap that an edit brought in."""
        self.baseline.write_text(head() + couple("1832", "1861") + "0 TRLR\n", encoding="utf-8")
        found = self.check(head() + couple("1812", "1861") + "0 TRLR\n", "--baseline", str(self.baseline))
        self.assertEqual(len(found["diff"]["new_age_review"]), 1)

    # Sex and role

    def sexes(self, text: str) -> list[str]:
        found = self.check(text)
        self.assertEqual((found["summary"]["errors"], found["summary"]["exit_code"]), (0, 0))
        lines = [item for item in found["format_warnings"] if "SEX" in item]
        for line in lines:
            self.assertIn(line, self.text)
            self.assertRegex(line, r"[Rr]eview|[Cc]heck")
        return lines

    def test_person_with_two_sexes(self):
        """Q1603: SEX F and SEX M on one person give one line, also for a spouse."""
        text = head() + couple("1850", "1855").replace("1 SEX F\n", "1 SEX F\n1 SEX M\n") + "0 TRLR\n"
        found = self.sexes(text)
        self.assertEqual(len(found), 1)
        self.assertIn("@I2@", found[0])
        self.assertIn("SEX F (line 14)", found[0])
        self.assertIn("SEX M (line 15)", found[0])

    def test_sex_against_the_role(self):
        """Q1603: a husband with SEX F and a wife with SEX M each give one line with the line numbers."""
        found = self.sexes(tree("1F 2? 3? 4M", (1, 2), (3, 4)))
        self.assertEqual(len(found), 2)
        lines = self.path.read_text(encoding="utf-8").splitlines()
        for item, person, link in ((found[0], "@I1@", "1 HUSB @I1@"), (found[1], "@I4@", "1 WIFE @I4@")):
            start = lines.index(f"0 {person} INDI")
            self.assertIn(person, item)
            self.assertIn(f"(line {start + 3})", item)
            self.assertIn(f"(line {lines.index(link) + 1})", item)

    def test_one_cause_gives_one_sex_line(self):
        """Q1603: a wrong sex shows once for three marriages, and swapped roles show once for the couple."""
        found = self.sexes(tree("1F 2? 3? 4?", (1, 2), (1, 3), (1, 4)))
        self.assertEqual(len(found), 1)
        for family in ("@F1@", "@F2@", "@F3@"):
            self.assertIn(family, found[0])
        found = self.sexes(tree("1F 2M", (1, 2)))
        self.assertEqual(len(found), 1)
        self.assertIn("swapped", found[0])
        # Two faults side by side stay two lines.
        found = self.sexes(tree("1F 2F 3M", (1, 2), (3, None), more={2: "1 SEX M\n"}))
        self.assertEqual(len(found), 2)

    def test_couple_of_one_sex(self):
        """Q1603: two men or two women in a family give one hint to review and no error."""
        for version in ("7.0", "5.5.1"):
            for people, word in (("1M 2M", "two men"), ("1F 2F", "two women")):
                with self.subTest(version=version, people=people):
                    found = self.sexes(tree(people, (1, 2), version=version))
                    self.assertEqual(len(found), 1)
                    self.assertIn(word, found[0])

    def test_sex_that_fits_stays_quiet(self):
        """Q1603: a common couple, U, X, a missing or empty sex, small letters and the same sex twice give no line."""
        for people in ("1M 2F", "1U 2X", "1X 2U", "1? 2?", "1M 2?", "1m 2f", "1X 2F", "1M 2U"):
            with self.subTest(people=people):
                self.assertEqual(self.sexes(tree(people, (1, 2), version="7.0")), [])
        self.assertEqual(self.sexes(tree("1M 2F", (1, 2), more={1: "1 SEX M\n", 2: "1 SEX U\n"})), [])
        self.assertEqual(self.sexes(tree("1? 2F", (1, 2), more={1: "1 SEX\n"})), [])

    # Kinship

    def kin(self, text: str, first: int = 1, second: int = 9, *args: str) -> dict:
        return self.check(text, "--kinship", f"@I{first}@", f"@I{second}@", *args)["kinship"]

    def names(self, text: str, first: int = 1, second: int = 9) -> list[str]:
        found = self.kin(text, first, second)
        self.assertEqual(found["related"], bool(found["relations"]))
        for item in found["relations"]:
            self.assertIn(item["relation"], self.text)
            people = [step["id"] for step in item["path"]]
            self.assertEqual((people[0], people[-1], len(people)), (f"@I{first}@", f"@I{second}@", item["links"] + 1))
            self.assertEqual(len(set(people)), len(people))
        # The other order gives the reverse names.
        turned = self.kin(text, second, first)
        self.assertEqual(sorted(i["reverse_relation"] for i in turned["relations"]), sorted(i["relation"] for i in found["relations"]))
        self.kin(text, first, second)
        return [item["relation"] for item in found["relations"]]

    @staticmethod
    def lines_from_couple(up: int, down: int, last: str, one_parent: bool = False) -> str:
        """Join person 1 and person 9 to one couple, up and down generations away."""
        people = ["1M", f"9{last}", "50M", "51F"]
        first = [1, *range(100, 99 + up)] if up else []
        second = [9, *range(200, 199 + down)] if down else []
        people += [f"{n}M" for n in first[1:] + second[1:]]
        families = [(parent, None, child) for side in (first, second) for child, parent in zip(side, side[1:])]
        tops = [side[-1] for side in (first, second) if side]
        if not up or not down:
            top = 9 if up else 1
            return tree(" ".join(p for p in people if p not in {"50M", "51F"}), *families, (top, None, *tops) if last == "M" or not up else (None, top, *tops))
        if one_parent:
            people += ["52F"]
            return tree(" ".join(people), *families, (50, 51, tops[0]), (50, 52, tops[1]))
        return tree(" ".join(people), *families, (50, 51, *tops))

    def test_names_of_blood_relations(self):
        """Q1605: the two distances to the shared couple name the relation at any distance."""
        for up, down, sex, name in (
                (1, 0, "M", "father"), (1, 0, "F", "mother"), (2, 0, "F", "grandmother"), (3, 0, "M", "great-grandfather"), (4, 0, "F", "great-great-grandmother"),
                (6, 0, "F", "4th great-grandmother"), (13, 0, "M", "11th great-grandfather"), (24, 0, "M", "22nd great-grandfather"),
                (0, 1, "F", "daughter"), (0, 1, "U", "child"), (0, 2, "M", "grandson"), (0, 3, "X", "great-grandchild"),
                (1, 1, "M", "brother"), (1, 1, "F", "sister"), (1, 1, "?", "sibling"), (2, 1, "M", "uncle"), (2, 1, "F", "aunt"), (2, 1, "U", "uncle or aunt"),
                (3, 1, "M", "great-uncle"), (4, 1, "F", "great-great-aunt"), (1, 2, "F", "niece"), (1, 2, "?", "nephew or niece"), (1, 3, "M", "great-nephew"),
                (2, 2, "M", "first cousin"), (2, 3, "F", "first cousin once removed"), (3, 3, "M", "second cousin"), (3, 4, "M", "second cousin once removed"),
                (5, 3, "F", "second cousin twice removed"), (3, 6, "F", "second cousin three times removed"), (13, 13, "F", "12th cousin")):
            with self.subTest(up=up, down=down, sex=sex):
                self.assertEqual(self.names(self.lines_from_couple(up, down, sex)), [name])
                if up and down:
                    way = self.kin(self.lines_from_couple(up, down, sex))["relations"][0]
                    self.assertEqual([p["id"] for p in way["shared_ancestors"]], ["@I50@", "@I51@"])
                    self.assertEqual((way["generations"], way["half"]), ([up, down], False))

    def test_half_relations(self):
        """Q1605: one shared parent at the top makes the relation half. An unknown second parent leaves it open."""
        for up, down, sex, name in ((1, 1, "M", "half-brother"), (2, 1, "M", "half-uncle"), (1, 2, "F", "half-niece"), (3, 1, "F", "half great-aunt"),
                                    (2, 2, "F", "half first cousin"), (3, 4, "M", "half second cousin once removed")):
            with self.subTest(name=name):
                text = self.lines_from_couple(up, down, sex, one_parent=True)
                self.assertEqual(self.names(text), [name])
                way = self.kin(text)["relations"][0]
                self.assertEqual(([p["id"] for p in way["shared_ancestors"]], way["half"]), (["@I50@"], True))
        # One family with one named parent is one couple.
        self.assertEqual(self.names(tree("1M 9M 2F", (None, 2, 1, 9))), ["brother"])
        # Another family without a named mother can hide the same mother.
        text = tree("1M 9M 2M 3F", (2, 3, 1), (2, None, 9))
        self.assertEqual(self.names(text), ["brother or half-brother"])
        self.assertIsNone(self.kin(text)["relations"][0]["half"])
        # Two records of one couple still give full siblings.
        self.assertEqual(self.names(tree("1M 9M 2M 3F", (2, 3, 1), (2, 3, 9))), ["brother"])

    def test_adoptive_foster_and_step_links(self):
        """Q1605: the kind of a link names the relation, from PEDI, _FREL, an adoption event or a note."""
        for below, name in (("2 PEDI adopted\n", "adoptive father"), ("2 PEDI ADOPTED\n", "adoptive father"), ("2 PEDI foster\n", "foster father"),
                            ("2 PEDI step\n", "stepfather"), ("2 PEDI birth\n", "father"), ("2 _FREL Step\n", "stepfather"), ("2 _MREL Step\n", "father"),
                            ("2 _FREL Natural\n2 PEDI adopted\n", "father"), ("2 NOTE pasierb\n", "stepfather"), ("2 NOTE Он был усыновлён\n", "adoptive father"),
                            ("2 NOTE not adopted\n", "father"), ("2 NOTE stepmother Anna\n", "father"), ("2 NOTE metryka 12/1870\n", "father"),
                            ("2 PEDI OTHER\n3 PHRASE Stepchild\n", "stepfather"),
                            ("1 ADOP\n2 FAMC @F1@\n", "adoptive father"), ("1 ADOP\n2 FAMC @F1@\n3 ADOP WIFE\n", "father"),
                            ("2 PEDI sealing\n", "father through a sealing link")):
            with self.subTest(below=below):
                self.assertEqual(self.names(tree("1M 9M 2F", (9, 2, (1, below)))), [name])
        self.assertEqual(self.names(tree("1M 9F 2M", (2, 9, (1, "2 NOTE stepmother Anna\n")))), ["stepmother"])
        adopted = "2 PEDI adopted\n"
        self.assertEqual(self.names(tree("1M 9F 2M", (1, None, (9, adopted)))), ["adopted daughter"])
        self.assertEqual(self.names(tree("1M 9F 2M 3F", (2, 3, 1, (9, adopted)))), ["adoptive sister"])
        self.assertEqual(self.names(tree("1M 9M 2M", (9, None, 2), (2, None, (1, adopted)))), ["grandfather by adoption"])
        self.assertEqual(self.names(tree("1M 9M 2M 3M 4M 5F", (4, 5, 2, 3), (2, None, (1, adopted)), (3, None, 9))), ["first cousin by adoption"])
        # Father 2 brought child 9 along, and child 1 is from the first marriage of mother 3.
        self.assertEqual(self.names(tree("1M 9F 2M 3F 4M", (2, 3, 9), (4, 3, 1))), ["half-sister"])
        # An adoption event that names no family leaves the kind of the only link open.
        self.assertEqual(self.names(tree("1M 9M 2F", (9, 2, 1), more={1: "1 ADOP\n2 DATE 1880\n"})), ["father through a link that may not be a birth link"])

    def test_disproven_link_is_no_path(self):
        """Q1605: a link marked as disproven or challenged joins nobody, and the answer names its line."""
        for below in ("2 STAT disproven\n", "2 STAT CHALLENGED\n", "2 _FREL Disproven\n"):
            with self.subTest(below=below):
                found = self.kin(tree("1M 9M", (9, None, (1, below))))
                self.assertFalse(found["related"])
                self.assertRegex(" ".join(found["notes"]), r"lines? 10\b")

    def test_people_without_a_path(self):
        """Q1605: two people without a path get that answer and exit code 0."""
        found = self.kin(tree("1M 9M 2F", (1, 2)))
        self.assertEqual((found["related"], found["relations"]), (False, []))
        self.assertRegex(self.text, r"no path between @I1@ Person1 Mill and @I9@ Person9 Mill")
        # An associate is no relative.
        self.assertFalse(self.kin(tree("1M 9M", more={1: "1 ASSO @I9@\n2 RELA godfather\n"}))["related"])

    def test_marriage_links(self):
        """Q1605: a path that needs a marriage gets the in-law or step name, and the words of the path."""
        for text, name, full in (
                (tree("1M 9F", (1, 9)), "wife", None),
                (tree("1M 9F 2F", (1, 2), (None, 9, 2)), "mother-in-law", "mother of the wife"),
                (tree("1M 9F 2M", (1, None, 2), (2, 9)), "daughter-in-law", "wife of a son"),
                (tree("1M 9F 2F 3M 4F", (1, 2), (3, 4, 2, 9)), "sister-in-law", "sister of the wife"),
                (tree("1M 9F 2M 3M 4F", (2, 9), (3, 4, 1, 2)), "sister-in-law", "wife of a brother"),
                (tree("1M 9F 2M 3F", (2, 3, 1), (2, 9)), "stepmother", "wife of the father"),
                (tree("1M 9F 2F 3M", (1, 2), (3, 2, 9)), "stepdaughter", "daughter of the wife"),
                (tree("1M 9F 2M 3F 4F 5M", (2, 3, 1), (2, 4), (5, 4, 9)), "stepsister", "daughter of the wife of the father"),
                (tree("1M 9F 2M 3M 4F 5M", (2, None, 1), (3, 4, 2, 5), (5, 9)), "aunt by marriage", "wife of an uncle"),
                (tree("1M 9F 2M 3M 4F 5M 6M", (2, None, 1), (3, 4, 2, 5), (5, None, 6), (6, 9)), "wife of a first cousin", None),
                (tree("1M 9M 2F 3M 4F 5F", (1, 2), (3, 4, 2, 5), (9, 5)), "husband of a sister of the wife", None)):
            with self.subTest(name=name, full=full):
                self.assertEqual(self.names(text), [name])
                found = self.kin(text)["relations"][0]
                self.assertEqual((found["in_full"], found["by"], found["shared_ancestors"]), (full or name, "marriage", []))
                self.assertIn(full or name, self.text)
                self.assertIn("no shared ancestor", self.text)

    def test_marriage_words_follow_the_events(self):
        """Q1605: a divorce gives a former wife, NO MARR gives a partner, and a couple of two women gives a wife."""
        for lines, name in (("1 DIV\n2 DATE 1880\n", "former wife"), ("1 DIV N\n", "wife"), ("1 NO MARR\n", "partner"), ("1 MARR N\n", "partner"), ("1 MARR Y\n", "wife")):
            with self.subTest(lines=lines):
                self.assertEqual(self.names(tree("1M 9F", (1, 9), extra=lines)), [name])
        self.assertEqual(self.names(tree("1M 9F", (1, 9), (1, 9), extra="1 DIV Y\n")), ["former wife"])
        self.assertEqual(self.names(tree("1M 9F", (1, 9), (1, 9), extra="1 MARR Y\n")), ["wife"])
        self.assertEqual(self.names(tree("1F 9F", (9, 1), version="7.0")), ["wife"])
        self.assertEqual(self.names(tree("1M 9X", (1, 9), version="7.0")), ["spouse"])

    def test_people_related_in_two_ways(self):
        """Q1605: each independent way counts once, the closest first, and no way repeats a nearer one."""
        # Cousins who married.
        text = tree("1M 9F 2M 3M 4M 5F", (4, 5, 2, 3), (2, None, 1), (3, None, 9), (1, 9))
        self.assertEqual(self.names(text), ["wife", "first cousin"])
        self.assertIn("2 ways", self.text)
        # Double first cousins: two brothers married two sisters.
        double = tree("1M 9F 2M 3F 4M 5F 10M 11F 12M 13F", (10, 11, 2, 4), (12, 13, 3, 5), (2, 3, 1), (4, 5, 9))
        self.assertEqual(self.names(double), ["first cousin", "first cousin"])
        # The parents of two brothers are first cousins. The brothers are brothers.
        text = tree("1M 9M 2M 3F 4M 5M 6M 7F", (6, 7, 4, 5), (4, None, 2), (5, None, 3), (2, 3, 1, 9))
        self.assertEqual(self.names(text), ["brother"])
        # A man married the daughter of his brother: 9 is an uncle of the father's child, and an uncle of the mother.
        text = tree("1M 9M 2M 3F 4M 5F 6M", (4, 5, 2, 9, 6), (6, None, 3), (2, 3, 1))
        self.assertEqual(self.names(text), ["uncle", "great-uncle"])
        # A grandfather adopted the child of his daughter.
        text = tree("1M 9M 2F", (9, None, 2, (1, "2 PEDI adopted\n")), (None, 2, 1))
        self.assertEqual(self.names(text), ["adoptive father", "grandfather"])

    def test_path_and_links_without_a_citation(self):
        """Q1605: the path names each person and family, and each link without a citation shows with its line."""
        source = "0 @S1@ SOUR\n1 TITL Parish book\n"
        text = tree("1M 9F 2M 3M 4M 5F", (4, 5, 2, 3), (2, None, 1), (3, None, 9), more={
            2: "1 BIRT\n2 SOUR @S1@\n3 PAGE act 4\n", 9: "1 BIRT\n2 SOUR @S7@\n"}, extra=source)
        self.path.write_text(text, encoding="utf-8")
        found = self.kin(text)
        path = found["relations"][0]["path"]
        self.assertEqual([(s["id"], s["step"], s["family"], s["cited"]) for s in path], [
            ("@I1@", "start", None, None), ("@I2@", "parent", "@F2@", False), ("@I4@", "parent", "@F1@", True),
            ("@I3@", "child", "@F1@", False), ("@I9@", "child", "@F3@", False)])
        lines = text.splitlines()
        self.assertEqual(len(found["uncited_links"]), 3)
        for number, item in zip((1, 3, 9), found["uncited_links"]):
            start = lines.index(f"0 @I{number}@ INDI")
            famc = next(at for at in range(start, len(lines)) if lines[at].startswith("1 FAMC"))
            self.assertIn(f"line {famc + 1}: @I{number}@", item)
            self.assertIn(item, self.text)
        for name in ("Person1 Mill", "Person2 Mill", "Person4 Mill", "Person5 Mill", "Person3 Mill", "Person9 Mill"):
            self.assertIn(name, self.text)
        # The marriage is a link too.
        found = self.kin(tree("1M 9F", (1, 9), extra="1 MARR\n2 SOUR @S1@\n3 PAGE act 4\n" + source))
        self.assertEqual(found["uncited_links"], [])
        found = self.kin(tree("1M 9F", (1, 9)))
        self.assertEqual(len(found["uncited_links"]), 1)
        self.assertIn("@F1@", found["uncited_links"][0])
        # A cited birth proves no adoption.
        cited = "1 BIRT\n2 SOUR @S1@\n3 PAGE act 4\n"
        self.assertEqual(len(self.kin(tree("1M 9M", (9, None, (1, "2 PEDI adopted\n")), more={1: cited}, extra=source))["uncited_links"]), 1)
        self.assertEqual(self.kin(tree("1M 9M", (9, None, (1, "2 PEDI adopted\n2 SOUR @S1@\n3 PAGE act 4\n")), extra=source))["uncited_links"], [])

    def test_living_people_in_the_answer(self):
        """Q1605: the answer names the people as --list-sources does, and says who may be living."""
        text = tree("1M 9M 2M", (2, None, 1, 9)).replace("1 NAME Person9 /Mill/\n1 SEX M\n1 DEAT\n2 DATE 1900\n", "1 NAME Person9 /Mill/\n1 SEX M\n1 BIRT\n2 DATE 1980\n")
        found = self.kin(text)
        self.assertEqual(found["may_be_living"], ["@I9@"])
        self.assertRegex(self.text, r"may be living.*@I9@")
        self.assertEqual(self.kin(tree("1M 9M 2M", (2, None, 1, 9)))["may_be_living"], [])
        self.assertNotIn("may be living", self.text)
        # Contact details inside a name stay out.
        for private in ("jan@example.org", "tel. 601 555 012", "PESEL 80010112345"):
            text = tree("1M 9M", (9, None, 1)).replace("Person9 /Mill/", f"Person9 /Mill/ {private}")
            self.kin(text)
            self.assertNotIn(private, self.text + self.run_main("--kinship", "@I1@", "@I9@", "--json"))

    def test_wrong_use_of_kinship(self):
        """Q1605: an unknown ID, a family ID, one ID twice and a second mode end with exit code 2."""
        self.path.write_text(tree("1M 9M", (9, None, 1)), encoding="utf-8")
        for ids, word in ((("@I1@", "@I77@"), "@I77@"), (("@F1@", "@I1@"), "@F1@"), (("@I1@", "I1"), "two different")):
            with self.subTest(ids=ids):
                self.assertEqual(self.run_main("--kinship", *ids, code=2), "")
                self.assertIn(word, self.err)
        self.assertIn("father", self.run_main("--kinship", "I1", "I9"))
        for args in (("--list-sources",), ("--baseline", str(self.path))):
            with self.subTest(args=args), self.assertRaises(SystemExit) as stop, redirect_stderr(io.StringIO()):
                gedcom_check.main([str(self.path), "--kinship", "@I1@", "@I9@", *args])
            self.assertEqual(stop.exception.code, 2)

    def test_damaged_links(self):
        """Q1605: a one-sided link still counts with a note, and a person who is an own ancestor does not stop the search."""
        text = tree("1M 9M 2F", (9, 2, 1)).replace("1 CHIL @I1@\n", "")
        self.assertEqual(self.names(text), ["father"])
        self.assertIn("one side", " ".join(self.kin(text)["notes"]))
        self.assertEqual(self.names(tree("1M 9M 2F", (9, 2, 1)).replace("1 FAMC @F1@\n", "")), ["father"])
        text = tree("1M 9M 2M 3M", (2, None, 1), (3, None, 2), (2, None, 3), (3, None, 9))
        self.assertIn("uncle or half-uncle", self.names(text))
        self.assertIn("circle", " ".join(self.kin(text)["notes"]))
        text = tree("1M 9M", (9, None, 1), extra="0 @I9@ INDI\n1 NAME Other /Lis/\n")
        self.assertIn("@I9@", " ".join(self.kin(text)["notes"]))
        self.assertFalse(self.kin(tree("1M 9M", version="7.0", more={1: "1 FAMC @VOID@\n", 9: "1 FAMC @VOID@\n"}))["related"])

    def test_kinship_in_a_large_tree(self):
        """Q1605: thirty generations of cousin marriages and a chain of marriages end soon."""
        people, families, last = ["10M", "11F"], [(10, 11, 20, 21, 22, 23)], [20, 21, 22, 23]
        people += [f"{n}{'MF'[n % 2]}" for n in last]
        for level in range(3, 33):
            new = [level * 10 + n for n in range(4)]
            people += [f"{n}{'MF'[n % 2]}" for n in new]
            families += [(last[0], last[1], new[0], new[3]), (last[2], last[3], new[1], new[2])]
            last = new
        text = tree(" ".join(people), *families)
        start = time.process_time()
        found = self.kin(text, last[0], last[1])
        self.assertLess(time.process_time() - start, 5)
        self.assertEqual(found["relations"][0]["relation"], "first cousin")
        # Father 1, 4, 7 ... with a daughter and a son, and each son marries the next daughter.
        count = 2000
        chain = tree(" ".join(f"{n}{'FMM'[n % 3 - 2]}" for n in range(1, 3 * count + 1)),
                     *[(n, None, n + 1, n + 2) for n in range(1, 3 * count, 3)], *[(n + 2, n + 4) for n in range(1, 3 * count - 3, 3)])
        start = time.process_time()
        way = self.kin(chain, 2, 3 * count)["relations"][0]
        self.assertLess(time.process_time() - start, 10)
        self.assertEqual((way["relation"], way["links"]), (f"relative through {count - 1} marriages", 3 * count - 1))
        self.assertEqual(self.kin(chain, 2, 3 * 2)["relations"][0]["relation"], "brother of the wife of a brother")

    # Ends of lines

    def gaps(self, text: str, start: int = 1, *args: str) -> dict:
        return self.check(text, "--list-gaps", f"@I{start}@", *args)["gaps"]

    def test_ends_of_the_lines(self):
        """Q1606: each ancestor with a missing parent is listed with events, spouse and children, the nearest generation first."""
        born = "1 BIRT\n2 DATE {}\n2 PLAC {}\n"
        text = tree("1M 2M 3F 4M 5F 6M 7F 8M 20M", (2, 3, 1, 20), (4, 5, 2), (6, None, 3), (None, 7, 6), (4, 7, 8), more={
            1: born.format("1880", "Kutno"), 4: born.format("ABT 1820", "Łęczyca, Polska") + "1 OCCU młynarz\n2 DATE 1845\n2 PLAC Krośniewice\n1 BURI\n2 PLAC Kutno\n",
            20: born.format("1885", "Kutno")}, extra="1 MARR\n2 DATE 3 FEB 1839\n2 PLAC Żychlin\n")
        found = self.gaps(text)
        self.assertEqual([(a["id"], a["generation"], a["relation"], a["missing"]) for a in found["ancestors"]], [
            ("@I3@", 1, "mother", ["mother"]), ("@I4@", 2, "grandfather", ["father", "mother"]), ("@I5@", 2, "grandmother", ["father", "mother"]),
            ("@I6@", 2, "grandfather", ["father"]), ("@I7@", 3, "great-grandmother", ["father", "mother"])])
        grandfather = found["ancestors"][1]
        lines = text.splitlines()
        events = {e["tag"]: (e["date"], e["place"]) for e in grandfather["events"]}
        self.assertEqual(events, {"BIRT": ("ABT 1820", "Łęczyca, Polska"), "OCCU": ("1845", "Krośniewice"), "DEAT": ("1900", None), "BURI": (None, "Kutno")})
        self.assertEqual({lines[e["line"] - 1].split()[1] for e in grandfather["events"]}, set(events))
        self.assertEqual([(s["id"], [(m["date"], m["place"]) for m in s["marriages"]]) for s in grandfather["spouses"]], [("@I5@", []), ("@I7@", [("3 FEB 1839", "Żychlin")])])
        self.assertEqual([c["id"] for c in grandfather["children"]], ["@I2@", "@I8@"])
        self.assertEqual(found["living_not_named"], 0)
        shown = [self.text.index(f"{x} Person") for x in ("@I3@", "@I4@", "@I5@", "@I6@", "@I7@")]
        self.assertEqual(len(shown), 5)
        for part in ("Generation 1", "Generation 3", "father and mother missing", "Łęczyca, Polska", "3 FEB 1839", "Person8 Mill"):
            self.assertIn(part, self.text)
        self.assertLess(self.text.index("Generation 1"), self.text.index("Generation 2"))
        # A person at the end of a line is the only entry.
        alone = self.gaps(text, 7)["ancestors"]
        self.assertEqual([(a["id"], a["generation"], a["missing"]) for a in alone], [("@I7@", 0, ["father", "mother"])])

    def test_living_people_in_the_gaps_are_counted(self):
        """Q1606: a person who may be living is counted and not named, also as a spouse or a child."""
        dead = "1 DEAT\n2 DATE 1900\n"
        text = tree("1M 2M 3F 4M 5F 6F", (2, 3, 1), (4, 5, 2, 6))
        for number, year in ((1, 1990), (2, 1960), (3, 1962), (6, 1964)):
            text = text.replace(f"1 NAME Person{number} /Mill/\n1 SEX {'M' if number in (1, 2) else 'F'}\n{dead}",
                                f"1 NAME Person{number} /Mill/\n1 SEX {'M' if number in (1, 2) else 'F'}\n1 BIRT\n2 DATE {year}\n2 PLAC Hidden Town\n")
        found = self.gaps(text)
        self.assertEqual(([a["id"] for a in found["ancestors"]], found["living_not_named"]), (["@I4@", "@I5@"], 1))
        self.assertEqual([(a["children"], a["living_relatives_not_named"]) for a in found["ancestors"]], [([], 2), ([], 2)])
        output = self.text + self.run_main("--list-gaps", "@I1@", "--json")
        for private in ("Person1 ", "Person2 ", "Person3 ", "Person6 ", "@I3@", "Hidden Town", "1962"):
            self.assertNotIn(private, output)
        self.assertIn("1 person who may be living", self.text)

    def test_undated_ancestors_of_old_people_are_named(self):
        """Q1606: a record without dates is named only if a relative shows that the person was born before the privacy window."""
        def undated(text: str, *numbers: int) -> str:
            for number in numbers:
                text = text.replace(f"1 NAME Person{number} /Mill/\n1 SEX M\n1 DEAT\n2 DATE 1900\n", f"1 NAME Person{number} /Mill/\n1 SEX M\n")
            return text

        def named(text: str) -> tuple:
            found = self.gaps(text)
            return [a["id"] for a in found["ancestors"]], found["living_not_named"]

        old, young = "1 BIRT\n2 DATE 1850\n", "1 BIRT\n2 DATE 1960\n1 DEAT\n2 DATE 1999\n"
        line = ((2, None, 1), (3, None, 2))
        self.assertEqual(named(undated(tree("1M 2M 3M", *line, more={1: old}), 2, 3)), (["@I1@", "@I2@", "@I3@"], 0))
        self.assertEqual(named(undated(tree("1M 2M 3M", *line, more={1: young}), 1, 2, 3)), (["@I1@"], 2))
        # An old marriage and an old residence show it too.
        self.assertEqual(named(undated(tree("1M 2M 3M", *line, more={1: young, 3: "1 RESI\n2 DATE 1880\n"}), 1, 2, 3)), (["@I1@", "@I3@"], 1))
        self.assertEqual(named(undated(tree("1M 2M 3M", *line, more={1: young, 3: "1 RESI\n2 DATE AFT 1880\n"}), 1, 2, 3)), (["@I1@"], 2))

    def test_undated_spouse_and_child_of_an_early_ancestor(self):
        """Q1606: a spouse or child without dates is named if the ancestor died or was born long before the privacy window."""
        text = tree("1M 2F 3F", (1, 2, 3))
        for number in (2, 3):
            text = text.replace(f"1 NAME Person{number} /Mill/\n1 SEX F\n1 DEAT\n2 DATE 1900\n", f"1 NAME Person{number} /Mill/\n1 SEX F\n")
        for death, named in (("1 DEAT\n2 DATE 1900\n", True), ("1 BIRT\n2 DATE 1810\n1 DEAT Y\n", True), ("1 DEAT\n2 DATE 1926\n", False), ("1 DEAT\n2 DATE AFT 1900\n", False),
                             ("1 BIRT\n2 DATE 1850\n1 DEAT Y\n", False)):
            with self.subTest(death=death):
                found = self.gaps(text.replace("1 DEAT\n2 DATE 1900\n", death))["ancestors"][0]
                self.assertEqual(([x["id"] for x in found["spouses"]], [x["id"] for x in found["children"]], found["living_relatives_not_named"]),
                                 (["@I2@"], ["@I3@"], 0) if named else ([], [], 2))

    def test_adoptive_and_disproven_parents_are_no_line(self):
        """Q1606: an adoptive parent is shown but not followed, and a disproven link leaves the parent missing."""
        found = self.gaps(tree("1M 2M 3M", (2, None, (1, "2 PEDI adopted\n")), (3, None, 2)))
        self.assertEqual([(a["id"], a["missing"], [(p["id"], p["link"]) for p in a["other_parents"]]) for a in found["ancestors"]],
                         [("@I1@", ["father", "mother"], [("@I2@", "adoptive")])])
        text = tree("1M 2M", (2, None, (1, "2 STAT DISPROVEN\n")))
        found = self.gaps(text)
        self.assertEqual([a["id"] for a in found["ancestors"]], ["@I1@"])
        self.assertRegex(" ".join(found["notes"]), r"challenged or disproven .* lines 10, 20\.")
        # A parent of unknown sex in the role of the wife is the mother, and two parents are never a gap.
        self.assertEqual(self.gaps(tree("1M 2?", (None, 2, 1)))["ancestors"][0]["missing"], ["father"])
        self.assertEqual([a["id"] for a in self.gaps(tree("1M 2F 3F", (2, 3, 1), version="7.0"))["ancestors"]], ["@I2@", "@I3@"])

    def test_wrong_use_of_the_gap_list(self):
        """Q1606: an unknown ID and a second mode end with exit code 2, and private text in a place stays out."""
        self.path.write_text(tree("1M 9M", (9, None, 1)), encoding="utf-8")
        self.assertEqual(self.run_main("--list-gaps", "@I77@", code=2), "")
        self.assertIn("@I77@", self.err)
        for args in (("--kinship", "@I1@", "@I9@"), ("--list-sources",), ("--baseline", str(self.path))):
            with self.subTest(args=args), self.assertRaises(SystemExit) as stop, redirect_stderr(io.StringIO()):
                gedcom_check.main([str(self.path), "--list-gaps", "@I1@", *args])
            self.assertEqual(stop.exception.code, 2)
        for private in ("jan@example.org", "tel. 601 555 012", "PESEL 80010112345", "/Users/ewa/tree/scan.jpg", "https://ex.org/?token=abc123def"):
            with self.subTest(private=private):
                self.gaps(tree("1M", more={1: f"1 BIRT\n2 DATE 1850\n2 PLAC Kutno {private}\n"}))
                self.assertNotIn(private, self.text + self.run_main("--list-gaps", "@I1@", "--json"))

    # Loops

    def loops(self, text: str) -> list[str]:
        found = self.check(text)
        self.assertEqual(found["summary"]["exit_code"], 0, found["summary"])
        return [item for item in found["format_warnings"] if "own ancestor" in item]

    def test_two_people_as_father_of_each_other(self):
        """Q810: a loop gives one message with the IDs in order and the lines of the links."""
        found = self.loops(tree("1M 2M", (2, None, 1), (1, None, 2)))
        self.assertEqual(len(found), 1)
        self.assertRegex(found[0], r"^line \d+: .*@I1@ \(line \d+\), @I2@ \(line \d+\), @I1@\.")
        found = self.loops(tree("5M 1M 2F 3M 4F", (1, 2, 3), (3, 4, 5), (5, None, 1)))
        self.assertEqual(len(found), 1)
        self.assertRegex(found[0], r"@I5@ \(line \d+\), @I3@ \(line \d+\), @I1@ \(line \d+\), @I5@\.")
        # Two loops side by side are two messages. One wrong person in two loops is one.
        self.assertEqual(len(self.loops(tree("1M 2M 3M 4M", (2, None, 1), (1, None, 2), (4, None, 3), (3, None, 4)))), 2)
        found = self.loops(tree("1M 2F 3M", (1, 2, 3), (3, None, 1, 2)))
        self.assertEqual(len(found), 1)
        self.assertRegex(found[0], r"1 more loop .*@[I][12]@")

    def test_ordinary_families_are_no_loop(self):
        """Q810: cousins who marry, double cousins, a step or adoptive tie and a disproven link give no message."""
        for families in (((4, 5, 2, 3), (2, None, 1), (3, None, 9), (1, 9, 10)), ((10, 11, 2, 4), (12, 13, 3, 5), (2, 3, 1), (4, 5, 9)), ((2, 3, 1), (2, 3, 9)),
                         ((2, None, 1), (1, None, (2, "2 PEDI step\n"))), ((2, None, 1), (1, None, (2, "2 PEDI adopted\n"))),
                         ((2, None, 1), (1, None, (2, "2 STAT DISPROVEN\n"))), ((2, None, 1), (1, None, (2, "2 NOTE pasierb\n")))):
            with self.subTest(families=families):
                people = sorted({x[0] if isinstance(x, tuple) else x for family in families for x in family if x})
                self.assertEqual(self.loops(tree(" ".join(f"{n}?" for n in people), *families)), [])

    def test_loops_in_a_large_tree(self):
        """Q810: a line of 50,000 generations ends without a recursion error, with and without a loop."""
        count = 50000
        lines = [head()]
        for n in range(count):
            lines.append(f"0 @I{n}@ INDI\n1 NAME A /B/\n1 DEAT Y\n1 FAMC @F{n + 1}@\n1 FAMS @F{n}@\n0 @F{n}@ FAM\n1 HUSB @I{n}@\n" + (f"1 CHIL @I{n - 1}@\n" if n else ""))
        text = "".join(lines) + f"0 @F{count}@ FAM\n1 CHIL @I{count - 1}@\n0 TRLR\n"
        roots, *_ = gedcom_check.parse(text)
        start = time.process_time()
        self.assertEqual(gedcom_check._ancestor_loops(roots, set()), [])
        roots, *_ = gedcom_check.parse(text.replace(f"0 @F{count}@ FAM\n", f"0 @F{count}@ FAM\n1 HUSB @I0@\n"))
        self.assertEqual(len(gedcom_check._ancestor_loops(roots, set())), 1)
        self.assertEqual(len(gedcom_check.list_gaps(gedcom_check.parse(text)[0], "@I0@", 100)["ancestors"]), count)
        self.assertLess(time.process_time() - start, 60)

    # Children on a person

    def children(self, text: str) -> list[str]:
        return self.check(text)["children_to_find"]

    def test_number_of_children_on_a_person(self):
        """Q1310: NCHI on a person counts the children of all families of that person."""
        found = self.children(tree("1M 2F 3M", (1, 2, 3), more={1: "1 NCHI 7\n"}))
        self.assertEqual(found, ["line 11: @I1@ NCHI gives 7, and the tree links 1 in all families of this person. 6 children remain to find. Check what the number counts."])
        self.assertIn(found[0], self.text)
        self.assertEqual(len(self.children(tree("1M", more={1: "1 NCHI 2\n"}))), 1)
        self.assertIn("links 2 ", self.children(tree("1M 2F 3M 4F 5F", (1, 2, 3), (1, 4, 5), more={1: "1 NCHI 3\n"}))[0])
        for value in ("1", "0", "", "siedem", "7 or 8", "0-7", "@N1@"):
            with self.subTest(value=value):
                self.assertEqual(self.children(tree("1M 2F 3M", (1, 2, 3), more={1: f"1 NCHI {value}\n"}, extra="0 @N1@ NOTE x\n")), [])
        self.assertEqual(self.children(tree("1M 2F 3M 4F 5F", (1, 2, 3), (1, 4, 5), more={1: "1 NCHI 2\n"})), [])

    def test_one_number_of_children_gives_one_line(self):
        """Q1310: the same number on the family, the husband and the wife is one finding."""
        both = {1: "1 NCHI 7\n", 2: "1 NCHI 7\n"}
        found = self.children(tree("1M 2F 3M", (1, 2, 3), more=both))
        self.assertEqual(len(found), 1)
        self.assertIn("@I1@ and @I2@ (line 18)", found[0])
        self.assertEqual(len(self.children(tree("1M 2F 3M", (1, 2, 3), more=both, extra="1 NCHI 7\n"))), 1)
        # Another marriage of the husband can hide more children.
        found = self.children(tree("1M 2F 3M 4F", (1, 4), (1, 2, 3), more={1: "1 NCHI 9\n"}, extra="1 NCHI 3\n"))
        self.assertEqual([item.split(",")[0].split(": ")[1] for item in found], ["@F2@ NCHI gives 3", "@I1@ NCHI gives 9"])

    # Duplicates

    def alike(self, *names: str, day: str = "12 MAR 1850", sexes: str = "") -> list[str]:
        rows = [f"0 @I{n}@ INDI\n1 NAME {name}\n" + (f"1 SEX {sexes[n - 1]}\n" if sexes else "") + f"1 BIRT\n2 DATE {day}\n1 DEAT Y\n" for n, name in enumerate(names, 1)]
        return self.check(head() + "".join(rows) + "0 TRLR\n")["possible_duplicates"]

    def test_duplicate_with_a_middle_name(self):
        """Q909: one surname, one birth date and one more given name make a possible duplicate."""
        found = self.alike("Anna /Berg/", "Anna Maria /Berg/")
        self.assertEqual(found, ["@I1@ (line 5) and @I2@ (line 10): same surname and birth date, and one record has more given names. "
                                 "Review them as possible duplicates before you merge or add people."])
        for names in (("Maria /Berg/", "Anna Maria /Berg/"), ("Иванъ /Петровъ/", "Иван Иванович /Петров/"), ("/Nagy/ István", "/Nagy/ István Béla"), ("Jozef /Zolw/", "Józef Jan /Żółw/"),
                      ("Hans /von Berg/", "Hans Georg /von Berg/"), ("Анна /Шевченко/", "Анна Олексіївна /Шевченко/")):
            with self.subTest(names=names):
                self.assertEqual(len(self.alike(*names)), 1)
        self.assertEqual(self.alike("Anna /Berg/", "Anna Maria /Berg/", sexes="FM"), [])
        self.assertEqual(len(self.alike("Anna /Berg/", "Anna Maria /Berg/", sexes="FU")), 1)
        # The same name twice stays one finding, and the longer name is a second one.
        self.assertEqual(len(self.alike("Anna /Berg/", "Anna /Berg/")), 1)
        found = self.alike("Anna /Berg/", "Anna /Berg/", "Anna Maria /Berg/")
        self.assertEqual(len(found), 2)
        self.assertIn("same name and birth date", found[0])

    def test_different_given_names_are_no_duplicate(self):
        """Q909: twins, another surname, another day, a title alone and an unnamed child give no line."""
        for names in (("Anna Maria /Berg/", "Anna Rosa /Berg/"), ("Anna Maria /Berg/", "Maria Anna /Berg/"), ("Anna /Berg/", "Hanna Maria /Berg/"), ("Anna /Berg/", "Anna Maria /Berger/"),
                      ("Анна Ивановна /Петрова/", "Мария Ивановна /Петрова/"), ("Dr. /Berg/", "Dr. Anna /Berg/"), ("Baby /Berg/", "Baby Anna /Berg/"), ("N. /Berg/", "N. Maria /Berg/"),
                      ("Johann Peter /Weiß/", "Johann Adam /Weiß/"), ("? /Berg/", "Anna /Berg/"), ("Anna", "Anna Maria"), ("Anna //", "Anna Maria //"), ("J. /Berg/", "J. Maria /Berg/")):
            with self.subTest(names=names):
                self.assertEqual(self.alike(*names), [])
        for day in ("1850", "MAR 1850", "ABT 12 MAR 1850"):
            self.assertEqual(self.alike("Anna /Berg/", "Anna Maria /Berg/", day=day), [])
        start = time.process_time()
        self.alike("a " * 20000 + "/Berg/", "b " * 20000 + "/Berg/", *[f"Anna{n} Maria{n} /Berg/" for n in range(2000)])
        self.assertLess(time.process_time() - start, 10)

    # Slash dates

    def slashes(self, value: str, version: str = "5.5.1") -> list[str]:
        found = self.check(f"0 HEAD\n1 GEDC\n2 VERS {version}\n0 @I1@ INDI\n1 BIRT\n2 DATE {value}\n1 DEAT Y\n0 TRLR\n")["format_warnings"]
        return [item for item in found if "slash" in item]

    def test_slash_date_that_is_a_span(self):
        """Q818: a second year that is not the next year asks for BET or FROM."""
        for value, first, last in (("1850/60", 1850, 1860), ("1914/18", 1914, 1918), ("1899/05", 1899, 1905), ("1850/1860", 1850, 1860), ("ABT 1850/60", 1850, 1860), ("1850/52", 1850, 1852)):
            for version in ("5.5.1", "7.0"):
                with self.subTest(value=value, version=version):
                    found = self.slashes(value, version)
                    self.assertEqual(len(found), 1)
                    self.assertTrue(found[0].startswith("line 6: "))
                    self.assertIn(f"BET {first} AND {last} or FROM {first} TO {last}", found[0])
        for value in ("5 MAR 1850/60", "BET 1850/60 AND 1870", "1850/50", "1850/49", "1850/1849"):
            with self.subTest(value=value):
                self.assertEqual(len(self.slashes(value)), 1)
        # A second number up to 12 can be a month.
        self.assertIn("MAY 1850", self.slashes("1850/05")[0])
        self.assertNotIn("month", self.slashes("1850/60")[0])

    def test_dual_years_stay_quiet(self):
        """Q818: one year in two calendars, a phrase, another calendar and other separators give no slash line."""
        for value in ("1699/00", "1850/51", "30 JAN 1648/49", "BET 1699/00 AND 1701/02", "5 FEB 1699/1700", "1899/1900", "1899/00", "ABT 1850/51", "@#DJULIAN@ 11 FEB 1731/32", "(1850/60)",
                      "INT 1850 (akt 12/60)", "@#DHEBREW@ 5610/15", "1860-61", "1850-1860", "15/03/1879", "BET 1850 AND 1860", "FROM 1914 TO 1918", "1850", "1850 akt 1234/60", ""):
            with self.subTest(value=value):
                self.assertEqual(self.slashes(value), [])

    # Faults from the review

    MARKS = ("1 RESN confidential\n", "1 RESN Locked, PRIVACY\n", "1 _PRIV Y\n", "1 _FLGS\n2 __PRIVATE\n")

    def test_marked_people_are_not_named_in_the_gap_list(self):
        """Q1606: a dead person whose record is marked confidential or private is counted and not named, also as a spouse or child."""
        def built(mark: str, *numbers: int) -> str:
            return tree("1M 2M 3F 4M", (2, 3, 1), (4, None, 2), more={n: mark + "1 BIRT\n2 DATE 1840\n2 PLAC Kutno\n" for n in numbers})

        for mark in self.MARKS:
            with self.subTest(mark=mark):
                found = self.gaps(built(mark, 1, 3))
                self.assertEqual(([a["id"] for a in found["ancestors"]], found["marked_not_named"], found["living_not_named"]), (["@I2@", "@I4@"], 1, 0))
                self.assertEqual((found["person"]["name"], found["person"]["marked_private"], found["person"]["may_be_living"]), (None, True, False))
                output = self.text + self.run_main("--list-gaps", "@I1@", "--json")
                for private in ("Person1 ", "Person3 ", "@I3@", "Kutno", "1840"):
                    self.assertNotIn(private, output)
                self.assertIn("1 person whose record is marked confidential or private", self.text)
                found = self.gaps(built(mark, 2), 4)["ancestors"][0]
                self.assertEqual((found["children"], found["marked_relatives_not_named"], found["living_relatives_not_named"]), ([], 1, 0))
                self.assertNotIn("Person2 ", self.text)
        for mark in ("1 RESN locked\n", "1 _PRIV N\n"):
            self.assertEqual([a["id"] for a in self.gaps(built(mark, 3))["ancestors"]], ["@I2@", "@I3@", "@I4@"])

    def test_marked_events_are_left_out_of_the_gap_list(self):
        """Q1606: an event or a family with a mark gives no date, place or name of a relative."""
        event = "1 OCCU\n2 DATE 1851\n2 PLAC Turek\n"
        marriage = "1 MARR\n2 DATE 1852\n2 PLAC Konin\n"
        found = self.gaps(tree("1M 2F", (1, 2), more={1: event + "2 RESN confidential\n" + event.replace("1851", "1861")}, extra=marriage + "2 RESN privacy\n"))
        self.assertEqual([e["date"] for e in found["ancestors"][0]["events"]], ["1900", "1861"])
        self.assertEqual([(s["id"], s["marriages"]) for s in found["ancestors"][0]["spouses"]], [("@I2@", [])])
        for private in ("1851", "1852", "Konin"):
            self.assertNotIn(private, self.text)
        found = self.gaps(tree("1M 2F 3M", (1, 2, 3), extra="1 RESN confidential\n" + marriage))["ancestors"][0]
        self.assertEqual((found["spouses"], found["children"], found["marked_relatives_not_named"]), ([], [], 2))
        self.assertNotIn("Konin", self.text)

    def test_marked_people_are_not_named_in_the_kinship(self):
        """Q1605: the answer gives the ID and not the name of a marked person."""
        for mark in self.MARKS:
            with self.subTest(mark=mark):
                found = self.kin(tree("1M 2M 9M", (2, None, 1), (9, None, 2), more={2: mark, 9: mark}))
                output = self.text + self.run_main("--kinship", "@I1@", "@I9@", "--json")
                self.assertNotIn("Person2 ", output)
                self.assertNotIn("Person9 ", output)
                self.assertEqual((found["marked_private"], found["relations"][0]["relation"]), (["@I2@", "@I9@"], "grandfather"))
                self.assertIn("marked confidential or private", self.text)
                self.assertIn("Person1 Mill", self.text)
        self.assertEqual(self.kin(tree("1M 9M", (9, None, 1), more={9: "1 RESN locked\n"}))["marked_private"], [])

    def test_slash_years_of_private_records_are_not_quoted(self):
        """Q818: the message for a marked record, a marked event or a person who may be living holds no year of the record."""
        for lines in ("1 DEAT Y\n1 RESN confidential\n1 BIRT\n2 DATE 1850/67\n", "1 DEAT Y\n1 BIRT\n2 DATE 1850/67\n2 RESN privacy\n", "1 BIRT\n2 DATE 1950/67\n"):
            with self.subTest(lines=lines):
                found = [item for item in self.check(head() + "0 @I1@ INDI\n" + lines + "0 TRLR\n")["format_warnings"] if "slash" in item]
                self.assertEqual(len(found), 1)
                self.assertRegex(found[0], r"write BET .* or FROM ")
                self.assertNotRegex(found[0], r"1950|67")

    def test_denied_adoption_makes_no_link(self):
        """Q1605: ADOP N joins no family, supports no link and leaves the kind of the other links alone."""
        text = tree("1M 2M 9M", (2, None, 1), (9, None), more={1: "1 ADOP N\n2 FAMC @F2@\n"})
        self.assertFalse(self.kin(text)["related"])
        self.assertEqual([a["other_parents"] for a in self.gaps(text)["ancestors"]], [[], []])
        self.assertEqual(self.names(text.replace("1 ADOP N", "1 ADOP Y")), ["adoptive father"])
        for denied in ("1 ADOP N\n", "1 ADOP N\n2 FAMC @F1@\n"):
            with self.subTest(denied=denied):
                self.assertEqual(self.names(tree("1M 9M", (9, None, 1), more={1: denied})), ["father"])

    def test_citation_of_another_adoption(self):
        """Q1605: a citation on an adoption counts for the family that the event names. Without a family it counts for the only adoptive one."""
        def uncited(event: str, *families: tuple) -> list[str]:
            text = tree("1M 2M 3F 9M", *families, more={1: event}, extra="0 @S1@ SOUR\n1 TITL Register\n")
            return self.kin(text)["uncited_links"]

        adopted, both = (1, "2 PEDI adopted\n"), ((2, None, (1, "2 PEDI adopted\n")), (9, None, (1, "2 PEDI adopted\n")))
        for event, families, count in (
                ("1 ADOP\n2 FAMC @F1@\n2 SOUR @S1@\n", both, 1), ("1 ADOP\n2 FAMC @F2@\n2 SOUR @S1@\n", both, 0), ("1 ADOP\n2 SOUR @S1@\n", both, 1),
                ("1 ADOP\n2 SOUR @S1@\n", ((2, None, 1), (9, None, adopted)), 0), ("1 ADOP N\n2 FAMC @F2@\n2 SOUR @S1@\n", both, 1),
                ("1 ADOP\n2 FAMC @F1@\n3 ADOP WIFE\n2 SOUR @S1@\n", ((9, 3, adopted),), 1), ("1 ADOP\n2 FAMC @F1@\n3 ADOP HUSB\n2 SOUR @S1@\n", ((9, 3, adopted),), 0),
                ("1 ADOP\n2 FAMC @F1@\n2 SOUR @S1@\n", ((2, None, adopted), (9, None, (1, "2 PEDI birth\n"))), 1)):
            with self.subTest(event=event, families=families):
                found = uncited(event, *families)
                self.assertEqual(len(found), count)
                if count:
                    self.assertRegex(found[0], r"@I1@ FAMC @F\d@ has no citation")

    def test_both_lines_of_married_cousins(self):
        """Q1605: two lines of one length through the two parents are two ways."""
        cousins = ((10, None, 7, 6), (7, None, 4, 5), (4, None, 2), (5, None, 3), (2, 3, 1), (6, None, 9))
        people = "1M 2M 3F 4M 5M 6M 7M 9M 10M"
        self.assertEqual(self.names(tree(people, *cousins)), ["first cousin twice removed"] * 2)
        found = self.kin(tree(people, *cousins))
        self.assertEqual((sorted(i["path"][1]["id"] for i in found["relations"]), found["more_relations"]), (["@I2@", "@I3@"], 0))
        self.assertEqual([i["relation"] for i in self.kin(tree(people, *cousins), 1, 10)["relations"]], ["great-great-grandfather"] * 2)

    def test_many_cousin_marriages_stay_fast(self):
        """Q1605: sixty generations of cousin marriages hold more lines than anyone can list, so the rest is counted."""
        def married(depth: int) -> str:
            # Two couples in each generation. The son of each marries the daughter of the other. Person 9 is a child of the first man at the top.
            people, families = ["1M", "9M"], []
            for n in range(depth):
                a, b, c, d = (100 + 4 * n + k for k in range(4))
                people += [f"{a}M", f"{b}F", f"{c}M", f"{d}F"]
                families += [(a, d, *((1,) if not n else (a - 4, b - 4)))] + ([(c, b, c - 4, d - 4)] if n else [])
            return tree(" ".join(people), *families, (100 + 4 * depth - 4, None, 9))

        start = time.process_time()
        for depth, count in ((2, 1), (3, 2), (4, 4), (12, 1024), (60, 1000000)):
            with self.subTest(depth=depth):
                found = self.kin(married(depth))
                self.assertEqual((len(found["relations"]), len(found["relations"]) + found["more_relations"]), (min(count, 50), count))
                self.assertEqual(len({tuple(p["id"] for p in i["path"]) for i in found["relations"]}), len(found["relations"]))
                self.assertEqual({i["links"] for i in found["relations"]}, {depth + 1})
                self.assertEqual(any("more than 1000000 ways" in note for note in found["notes"]), depth == 60)
        self.assertLess(time.process_time() - start, 20)

    def test_kinship_on_one_long_line(self):
        """Q1605: a line of 20,000 generations takes no time that grows with its square."""
        count = 20000
        text = head() + "".join(f"0 @I{n}@ INDI\n1 NAME A /B/\n1 DEAT Y\n1 FAMC @F{n + 1}@\n1 FAMS @F{n}@\n0 @F{n}@ FAM\n1 HUSB @I{n}@\n" + (f"1 CHIL @I{n - 1}@\n" if n else "")
                                for n in range(count)) + f"0 @F{count}@ FAM\n1 CHIL @I{count - 1}@\n0 TRLR\n"
        roots, *_ = gedcom_check.parse(text)
        start = time.process_time()
        self.assertEqual(gedcom_check.kinship(roots, "@I0@", "@I9@", 100)["relations"][0]["relation"], "7th great-grandparent")
        self.assertLess(time.process_time() - start, 20)

    # Faults from the second review

    def test_adoption_by_one_parent(self):
        """Q1605: an adoption that names one parent leaves the kind of the other link open, also if PEDI or a note speaks of the whole family."""
        unsure = "through a link that may not be a birth link"
        for below, father, mother in (
                ("2 PEDI adopted\n1 ADOP\n2 FAMC @F1@\n3 ADOP HUSB\n", "adoptive father", f"mother {unsure}"),
                ("2 PEDI adopted\n1 ADOP\n2 FAMC @F1@\n3 ADOP WIFE\n", f"father {unsure}", "adoptive mother"),
                ("2 NOTE Adopted\n1 ADOP\n2 FAMC @F1@\n3 ADOP HUSB\n", "adoptive father", f"mother {unsure}"),
                ("2 PEDI birth\n1 ADOP\n2 FAMC @F1@\n3 ADOP HUSB\n", "adoptive father", "mother"),
                ("2 PEDI adopted\n2 _MREL Natural\n1 ADOP\n2 FAMC @F1@\n3 ADOP HUSB\n", "adoptive father", "mother"),
                ("2 PEDI adopted\n1 ADOP\n2 FAMC @F1@\n3 ADOP BOTH\n", "adoptive father", "adoptive mother"),
                ("2 PEDI adopted\n1 ADOP\n2 FAMC @F1@\n", "adoptive father", "adoptive mother"),
                ("2 PEDI adopted\n", "adoptive father", "adoptive mother"), ("1 ADOP\n2 FAMC @F1@\n3 ADOP HUSB\n", "adoptive father", "mother")):
            with self.subTest(below=below):
                self.assertEqual(self.names(tree("1M 9M 2F", (9, 2, (1, below)))), [father])
                self.assertEqual(self.names(tree("1M 2M 9F", (2, 9, (1, below)))), [mother])

    def test_places_in_another_order_are_no_repeat(self):
        """Q1223: the order of the parts of a place names the larger and the smaller place."""
        def repeated(first: str, second: str) -> int:
            return len(self.check(tree("1M", more={1: "".join(f"1 RESI\n2 DATE 1900\n2 PLAC {place}\n" for place in (first, second))}))["repeated_events"])

        for first, second in (("Washington, Virginia", "Virginia, Washington"), ("New York, New York", "New York"), ("Testford, Mill, North", "Testford, North, Mill")):
            with self.subTest(first=first):
                self.assertEqual(repeated(first, second), 0)
        for first, second in (("Washington, Virginia", "washington,  Virginia"), ("Testford (Mill)", "Testford, Mill")):
            with self.subTest(first=first):
                self.assertEqual(repeated(first, second), 1)

    def test_dated_death_in_a_place_named_like_a_living_word(self):
        """Q1305: a dated death or burial wins over the word in PLAC. The word in DEAT itself still counts."""
        def living(lines: str) -> bool:
            found = self.check(head() + "0 @I1@ INDI\n1 NAME Ada /Mill/\n1 BIRT\n2 DATE 1950\n" + lines + "0 TRLR\n")
            return bool(found["possibly_living"] or found["privacy_not_assessed"])

        for lines in ("1 DEAT\n2 DATE 2020\n2 PLAC Vivo\n", "1 DEAT\n2 DATE 3 MAY 2020\n2 PLAC Vivo\n", "1 DEAT Y\n2 DATE ABT 2020\n2 PLAC Vivo\n", "1 DEAT\n2 PLAC Vivo\n1 BURI\n2 DATE 2020\n",
                      "1 DEAT\n2 PLAC Vivo\n1 CREM\n2 DATE 2020\n2 PLAC Testford\n", "1 BURI\n2 DATE 2020\n2 PLAC Vivo\n", "1 DEAT\n2 DATE BET 2019 AND 2020\n2 ADDR Vivo\n"):
            with self.subTest(lines=lines):
                self.assertFalse(living(lines))
        for lines in ("1 DEAT\n2 PLAC Vivo\n", "1 DEAT vivo\n2 DATE 2020\n", "1 DEAT still living\n1 BURI\n2 DATE 2020\n", "1 DEAT living\n2 DATE 2020\n2 PLAC Testford\n", "1 DEAT\n2 DATE 2020\n3 PHRASE still living\n2 PLAC Vivo\n",
                      "1 DEAT\n2 DATE AFT 2020\n2 PLAC Vivo\n", "1 DEAT\n2 DATE 2090\n2 PLAC Vivo\n", "1 DEAT\n2 DATE 12 MAY\n2 PLAC Vivo\n", "1 DEAT\n2 DATE 2020?\n2 PLAC Vivo\n", "1 DEAT\n2 PLAC Vivo\n1 BURI\n",
                      "1 DEAT\n2 PLAC Vivo\n1 BURI N\n2 DATE 2020\n", "1 DEAT\n2 PLAC Vivo\n1 BURI\n2 DATE AFT 2020\n", "1 DEAT\n2 DATE 2020\n2 PLAC [living]\n", "1 DEAT\n2 DATE 2020\n2 AGE still alive in 2020\n", "1 DEAT N\n2 DATE 2020\n2 PLAC Vivo\n"):
            with self.subTest(lines=lines):
                self.assertTrue(living(lines))

    def test_in_law_names_after_a_divorce(self):
        """Q1605: a divorce shows in the short name too, both ways. Without a marriage nobody is an in-law."""
        for text, name in (
                ("1M 9M 2F", "former father-in-law"), ("1M 9M 2F 3M", "former brother-in-law"), ("1M 9M 2M 3F", "former stepfather"), ("1M 9M 2M 3F 4M 5F", "former stepbrother")):
            with self.subTest(name=name):
                families = {"former father-in-law": ((9, None, 2), (1, 2)), "former brother-in-law": ((3, None, 2, 9), (1, 2)), "former stepfather": ((2, 3, 1), (9, 3)),
                            "former stepbrother": ((2, 3, 1), (4, 5, 9), (4, 3))}[name]
                found = self.kin(tree(text, *families, extra="1 MARR Y\n1 DIV Y\n"))
                self.assertEqual([i["relation"] for i in found["relations"]], [name])
                self.assertIn(f"{'the' if 'father-' in name else 'a'} {name} of", self.text)
                self.assertTrue(found["relations"][0]["reverse_relation"].startswith("former "))
                self.assertEqual(any("not certain" in note for note in found["notes"]), any("not certain" in note for note in self.kin(tree(text, *families, extra="1 MARR Y\n"))["notes"]))
                self.assertEqual(self.kin(tree(text, *families, extra="1 MARR Y\n1 DIV N\n"))["relations"][0]["relation"], name.replace("former ", ""))
        self.assertEqual(self.names(tree("1M 9M 2F", (9, None, 2), (1, 2), extra="1 MARR Y\n1 DIV Y\n")), ["former father-in-law"])
        self.assertEqual([i["reverse_relation"] for i in self.kin(tree("1M 9M 2F", (9, None, 2), (1, 2), extra="1 MARR Y\n1 DIV Y\n"))["relations"]], ["former son-in-law"])
        self.assertEqual(self.names(tree("1M 9M 2F", (9, None, 2), (1, 2), extra="1 MARR N\n")), ["father of the partner"])

    def test_denied_adoption_in_the_older_checks(self):
        """ADOP N leaves the birth link as it is, also if the event names the family."""
        def parents(event: str) -> dict:
            return self.check(tree("1M 2M", (2, None, 1), more={1: "1 BIRT\n2 DATE 1850\n" + event, 2: "1 BIRT\n2 DATE 1848\n"}))

        self.assertIn("@I1@", " ".join(parents("1 ADOP N\n2 FAMC @F1@\n")["parent_age_review"]))
        self.assertNotIn("@F1@", " ".join(parents("1 ADOP\n2 FAMC @F1@\n")["parent_age_review"]))
        self.assertEqual(parents("1 ADOP N\n2 FAMC @F1@\n")["parent_age_review"], parents("1 EVEN\n2 TYPE sale\n")["parent_age_review"])
        two = lambda event: [i for i in self.check(tree("1M 2M 3M", (2, None, 1), (3, None, 1), more={1: event}))["format_warnings"] if "more than one birth family" in i]
        self.assertEqual((len(two("1 ADOP N\n2 FAMC @F2@\n")), len(two("1 ADOP\n2 FAMC @F2@\n"))), (1, 0))
        couple = lambda event: [i for i in self.check(tree("1M 2F 3M", (3, None, 1, 2), (1, 2), more={1: event}))["format_warnings"] if "are both children of" in i]
        self.assertEqual((len(couple("1 ADOP N\n2 FAMC @F1@\n")), len(couple("1 ADOP\n2 FAMC @F1@\n"))), (1, 0))

    # Faults from the third review

    def test_living_mark_wins_over_an_old_event_in_the_gap_list(self):
        """Q1606: a record that says that the person lives gives no name, unless it also gives the date of a death or burial."""
        old = "1 RESI\n2 DATE 1905\n"
        born = "1 BIRT\n2 DATE 1850\n"
        for lines, hidden in (
                ("1 DEAT\n2 PLAC living\n", True), ("1 DEAT still living\n", True), ("1 DEAT\n2 DATE living\n", True), ("1 DEAT N\n", True), ("1 _LIVING Y\n", True), ("1 _FLGS\n2 __LIVING\n", True),
                ("1 _LIVING Y\n1 DEAT Y\n", True), ("1 DEAT N\n2 DATE 1910\n", True), ("1 DEAT Y\n", False), ("1 _LIVING N\n", False), ("1 _LIVING Y\n1 DEAT\n2 DATE 1910\n", False),
                ("1 DEAT\n2 PLAC Vivo\n1 BURI\n2 DATE 1910\n", False), ("1 DEAT N\n1 BURI\n2 DATE 1910\n", False), ("", False)):
            for more in (old, born + old):
                with self.subTest(lines=lines, more=more):
                    text = head() + f"0 @I1@ INDI\n1 NAME Person1 /Mill/\n{lines}{more}1 FAMC @F1@\n0 @I2@ INDI\n1 NAME Person2 /Mill/\n1 DEAT Y\n{old}1 FAMS @F1@\n0 @F1@ FAM\n1 HUSB @I2@\n1 CHIL @I1@\n0 TRLR\n"
                    found = self.gaps(text)
                    self.assertEqual((found["person"]["name"] is None, found["person"]["may_be_living"], found["living_not_named"]), (hidden, hidden, int(hidden)))
                    self.assertEqual("Person1" in self.text + self.run_main("--list-gaps", "@I1@", "--json"), not hidden)
                    self.assertEqual("Person1" in json.dumps(self.gaps(text, 2)), not hidden)
        found = self.kin(tree("1M 9M", (9, None, 1), more={9: "1 BIRT\n2 DATE 1850\n"}).replace("1 NAME Person9 /Mill/\n1 SEX M\n1 DEAT\n2 DATE 1900\n", "1 NAME Person9 /Mill/\n1 SEX M\n1 DEAT\n2 PLAC living\n"))
        self.assertEqual(found["may_be_living"], ["@I9@"])

    def test_marked_family_links_are_not_followed(self):
        """Q1606, Q1605: a mark on a family, a link or an adoption keeps the parents, spouses and children in it out of the answers."""
        def built(record: str = "", below: str = "", more: str = "") -> str:
            return tree("1M 9M 3F 4M", (9, 3, (1, below)), (4, None, 9), more={1: more}).replace("0 @F1@ FAM\n", "0 @F1@ FAM\n" + record)

        cases = [dict(record=mark) for mark in self.MARKS] + [dict(below="2 RESN confidential\n"), dict(more="1 ADOP\n2 FAMC @F1@\n2 RESN confidential\n")]
        for case in cases:
            with self.subTest(case=case):
                found = self.gaps(built(**case))
                output = self.text + self.run_main("--list-gaps", "@I1@", "--json")
                for private in ("Person9", "Person3", "Person4", "@I9@", "@F1@"):
                    self.assertNotIn(private, output)
                self.assertNotIn("names both parents", self.text)
                self.assertEqual(found["known_ancestors"], 0)
                if "more" in case:
                    # An adoptive family is no line of birth, so both parents are still missing.
                    self.assertEqual([(a["id"], a["missing"], a["marked_relatives_not_named"]) for a in found["ancestors"]], [("@I1@", ["father", "mother"], 2)])
                else:
                    self.assertEqual((found["ancestors"], found["marked_links_not_followed"]), ([], 1))
                    self.assertIn("Not followed: the parent links of 1 person, in records marked confidential or private", self.text)
                found = self.kin(built(**case))
                self.assertEqual((found["related"], found["marked_families_left_out"]), (False, 1))
                self.assertIn("1 family record holds links that are marked confidential or private", self.text)
                for private in ("@F1@", "Person3"):
                    self.assertNotIn(private, self.text)
                self.assertNotIn("Person1", json.dumps(self.gaps(built(**case), 9)["ancestors"]))
        self.assertEqual(self.gaps(built(record="1 RESN locked\n"))["marked_links_not_followed"], 0)
        self.assertEqual(self.kin(built(record="1 RESN locked\n"))["marked_families_left_out"], 0)
        # Another way without the marked record still counts. A marked marriage joins no couple.
        self.assertEqual(self.names(tree("1M 9M 2M 3M", (9, None, 2), (2, None, 1), (9, None, (1, "2 PEDI adopted\n2 RESN privacy\n")))), ["grandfather"])
        self.assertFalse(self.kin(tree("1M 9F", (1, 9), extra="1 RESN confidential\n"))["related"])

    def test_dates_on_odd_levels(self):
        """Q818: a date on the first line of a record, or below a line with a jump in its level, gives a warning and no crash."""
        def slashes(text: str) -> list[str]:
            self.path.write_text(text, encoding="utf-8")
            return [i for i in gedcom_check.analyze(self.path, 100)["format_warnings"] if "slash" in i]

        self.assertEqual(len(slashes("0 DATE 1850/60\n")), 1)
        self.assertRegex(slashes(head() + "0 @I1@ INDI\n1 DEAT Y\n1 RESN confidential\n0 DATE 1850/67\n0 TRLR\n")[0], "67 is not the year after 1850")
        for event in ("2 BIRT\n3 DATE 1850/67\n3 RESN confidential\n", "2 DATE 1850/67\n3 RESN confidential\n", "1 RESN confidential\n0 DATE 5\n0 @I2@ INDI\n1 RESN privacy\n3 DATE 1850/67\n"):
            with self.subTest(event=event):
                found = slashes(head() + "0 @I1@ INDI\n1 DEAT Y\n" + event + "0 TRLR\n")
                self.assertEqual(len(found), 1)
                self.assertNotIn("67", found[0])


if __name__ == "__main__":
    unittest.main()
