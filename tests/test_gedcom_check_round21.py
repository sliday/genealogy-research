"""Fictional GEDCOM trees for the twenty-first review of gedcom_check."""
from __future__ import annotations

import csv
import io
import json
import re
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import evidence_audit, gedcom_check

HEAD = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"
BOOKS = "0 @S1@ SOUR\n1 TITL Parish register\n0 @S2@ SOUR\n1 TITL Ancestry Family Trees\n0 @S3@ SOUR\n1 TITL Civil register\n"


def person(number: int, name: str, body: str = "") -> str:
    return f"0 @I{number}@ INDI\n1 NAME {name}\n{body}"


def life(born: object, died: object = None) -> str:
    return f"1 BIRT\n2 DATE {born}\n" + (f"1 DEAT\n2 DATE {died}\n" if died else "")


def family(number: int, body: str) -> str:
    return f"0 @F{number}@ FAM\n{body}"


class TestGedcomCheckRound21(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def run_raw(self, text: str, *args: str) -> str:
        path = self.folder / "tree.ged"
        path.write_text(text, encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            gedcom_check.main([str(path), "--privacy-years", "110", *args])
        return out.getvalue()

    def run_check(self, text: str, *args: str, baseline: str | None = None) -> str:
        if baseline is not None:
            (self.folder / "old.ged").write_text(f"{HEAD}{baseline}0 TRLR\n", encoding="utf-8")
            args = ("--baseline", str(self.folder / "old.ged"), *args)
        return self.run_raw(f"{HEAD}{text}0 TRLR\n", *args)

    def report(self, text: str, **kwargs) -> dict:
        return json.loads(self.run_check(text, "--json", **kwargs))

    @staticmethod
    def part(text: str, title: str) -> list[str]:
        """Return the lines under the first list with this title."""
        found = re.search(rf"^{re.escape(title)}[^\n]*: \d+\n((?:  .*\n)*)", text, re.M)
        return [line.strip() for line in found[1].splitlines()] if found else []

    # Lists for the whole tree

    def test_source_list_shows_five_facts_for_each_page(self):
        """Q1984"""
        tree = "".join(person(n, f"Jan{n} /Mill/", "2 SOUR @S1@\n3 PAGE act 1\n" + ("1 SOUR @S3@\n" if n < 6 else "")) for n in range(1, 126)) + BOOKS
        text = self.run_check(tree, "--list-sources")
        self.assertEqual(text.count("cited by:"), 10)
        self.assertEqual(re.findall(r"^ *\.\.\. .*$", text, re.M), ["   ... 120 more. Give an ID to see them."])
        self.assertEqual(sum(len(item["cited_by"]) for item in json.loads(self.run_check(tree, "--list-sources", "--json"))["sources"]), 130)
        many = person(1, "Jan /Mill/", "".join(f"1 RESI\n2 DATE {1850 + n}\n2 SOUR @S1@\n1 {tag}\n2 SOUR @S1@\n" for n, tag in enumerate(("OCCU x", "CENS", "BURI", "DEAT", "BIRT", "EDUC x", "RELI x")))) + BOOKS
        asked = self.run_check(many, "--list-sources", "@I1@")
        self.assertEqual(asked.count("cited by:"), 8)
        self.assertNotIn("more. Give", asked)

    def test_short_lines_for_uncited_child_links(self):
        """Q1979"""
        tree = (person(1, "Karl /Wronk/", life(1800, 1860) + "1 FAMS @F1@\n") + person(2, "Emil /Wronk/", life(1830, 1880) + "1 FAMC @F1@\n")
                + person(3, "Rosa /Wronk/", "1 RESN confidential\n" + life(1832, 1880) + "1 FAMC @F1@\n") + person(4, "Ivo /Wronk/", life(1990) + "1 FAMC @F1@\n")
                + person(5, "Zoe /Wronk/", life(1834, 1880) + "1 FAMC @F1@\n2 RESN privacy\n")
                + family(1, "1 HUSB @I1@\n" + "".join(f"1 CHIL @I{n}@\n" for n in range(2, 6))))
        lines = self.part(self.run_check(tree), "Child links with no citation")
        self.assertEqual(lines[:4], ["- line 18: @I2@ Emil Wronk, child in @F1@", "- line 26: @I3@, child in @F1@", "- line 31: @I4@, child in @F1@", "- line 38: @I5@, child in @F1@"])
        self.assertEqual(self.report(tree)["uncited_child_links"][0], "line 18: @I2@ FAMC @F1@ has no citation on the link, the family or the birth. Cite the record that names the parents.")

    def test_advice_on_family_events_comes_once(self):
        """Q1978"""
        people = "".join(person(n, f"Jan{n} /Mill/", life(1990) + f"1 FAMS @F{n}@\n") for n in range(1, 61))
        tree = people + "".join(family(n, f"1 HUSB @I{n}@\n1 MARR\n2 DATE 2015\n") for n in range(1, 60)) + family(
            60, "1 HUSB @I60@\n1 MARR\n2 PLAC Leeds\n1 DIV\n2 DATE 2018\n1 NOTE They met in 2014.\n")
        text = self.run_check(tree)
        lines = self.part(text, "Family events of people who may be living")
        found = self.report(tree)["living_couple_events"]
        self.assertEqual(len(lines), 61)
        number = found[0].partition(":")[0]
        self.assertEqual(lines[0], f"- {number}: @F1@ has MARR, and @I1@ may be living")
        last = int(found[59][5:].partition(":")[0])
        self.assertEqual(lines[59], f"- line {last}: @F60@ has MARR, DIV (line {last + 2}) and NOTE (line {last + 4}), and @I60@ may be living")
        self.assertEqual(text.count("Review the events and notes before you share the tree."), 1)
        self.assertIn("with a date, place or note, and @I1@ may be living. Review the events before you share the tree.", found[0])

    def test_a_fact_from_another_tree_has_no_second_line(self):
        """Q1982"""
        tree = (person(1, "Jan /Mill/", "2 SOUR @S1@\n1 BIRT\n2 DATE 1820\n2 SOUR @S1@\n1 DEAT\n2 DATE 1880\n2 SOUR @S2@\n1 BURI\n2 DATE 1880\n2 SOUR @S2@\n2 SOUR @S1@\n") + BOOKS)
        text = self.run_check(tree)
        self.assertEqual(self.part(text, "Facts cited only to another family tree"), ["- line 11: @I1@ DEAT cites only another family tree (@S2@)."])
        self.assertEqual([line.split(" without")[0] for line in self.part(text, "Citations without a page or entry")], [
            "- line 7: @I1@ NAME cites @S1@", "- line 10: @I1@ BIRT cites @S1@", "- line 16: @I1@ BURI cites @S2@", "- line 17: @I1@ BURI cites @S1@"])
        self.assertEqual(len(self.report(tree)["citations_without_page"]), 5)
        many = "".join(person(n, f"Jan{n} /Mill/", "2 SOUR @S1@\n1 DEAT Y\n2 SOUR @S2@\n") for n in range(12)) + BOOKS
        self.assertIn("Citations without a page or entry (a source with one document needs none): 12\n  By type: NAME 12\n", self.run_check(many))
        only = person(1, "Jan /Mill/", "2 SOUR @S2@\n") + BOOKS
        self.assertIn("Citations without a page or entry (a source with one document needs none): 0", self.run_check(only))

    def test_no_line_break_after_the_last_line(self):
        """Q1983"""
        whole = HEAD + person(1, "Jan /Mill/", life(1820, 1880)) + "0 TRLR"
        for text in (whole, whole + "\n"):
            found = json.loads(self.run_raw(text, "--json"))
            self.assertEqual((found["format_warnings"], found["summary"]["warnings"]), ([], 0))
            self.assertNotIn("newline", self.run_raw(text))
        for cut in (whole[:-7], whole[:-1], whole[:-7] + "1", whole + "\n1 NOTE Jan was bo", whole.replace("2 DATE 1880\n0 TRLR", "2 DATE 18")):
            self.assertIn("trailing newline", self.run_raw(cut), cut[-20:])
        # A comparison names no new warning either.
        (self.folder / "old.ged").write_text(whole + "\n", encoding="utf-8")
        found = json.loads(self.run_raw(whole, "--json", "--baseline", str(self.folder / "old.ged")))
        self.assertEqual(found["diff"]["new_format_warnings"], [])
        self.assertNotIn("new warning", found["summary"]["sentence"])

    # The register

    def register_warnings(self, tree: str, rows: list[tuple[str, str]], ties: str = "") -> list[str]:
        with (self.folder / "person-register.csv").open("w", encoding="utf-8", newline="") as handle:
            csv.writer(handle).writerows([("person_id", "living_status", "candidate_status"), *((pid, "deceased", status) for pid, status in rows)])
        (self.folder / "relationship-register.csv").write_text("relationship_id,person_a_id,relationship_type,person_b_id,status\n" + ties, encoding="utf-8")
        return self.report_args(tree, "--case-dir", str(self.folder))["register_warnings"]

    def report_args(self, tree: str, *args: str) -> dict:
        return json.loads(self.run_check(tree, "--json", *args))

    def test_rejected_and_merged_statuses_as_in_the_audit(self):
        """Q1323"""
        tree = person(1, "Jan /Mill/", "1 REFN P-0001\n" + life(1820, 1880))
        left = ("merged with P-0009", "same as P-0009", "same person as P-0009", "duplicate of P-0009", "odrzucona", "wykluczona", "отклонена", "исключён", "исключен", "відхилена", "ausgeschlossen",
                "abgelehnt: anderes Dorf", "rejected namesake", "excluded namesake", "rejected - other parish", "rejected", "excluded", "merged into P-0009", "merge into P-0009", "descartado", "rejeté",
                "rejete\u0301")
        kept = ("", "accepted", "candidate", "not rejected", "nie odrzucona", "не отклонена", "nicht ausgeschlossen", "merged from P-0002", "merged with P-0009?", "same as in the census", "same as P-0009b",
                "different person", "not the same person: other parish", "a different person", "rejected once, but", "rejection under review", "established", "potwierdzona", "merge into P-0009?")
        for status in left + kept:
            with self.subTest(status=status):
                found = [item for item in self.register_warnings(tree, [("P-0001", status), ("P-0009", "")]) if "still in the tree" in item]
                audit = bool(evidence_audit.MERGED_RE.match(status) or evidence_audit.REJECTED_RE.match(status) and not evidence_audit.NAMESAKE_STATUS_RE.match(status))
                self.assertEqual(bool(gedcom_check.LEFT_TREE_RE.match(status)), audit)
                if status != "rejected once, but":
                    self.assertEqual(len(found), status in left)

    def test_two_rows_that_name_each_other(self):
        """Q1323: the row of the person who stays can say "merged with" too."""
        one, two = (person(n, f"Jan{n} /Mill/", f"1 REFN P-000{n}\n" + life(1820, 1880)) for n in (1, 2))
        rows = [("P-0001", "merged with P-0002"), ("P-0002", "same as P-0001")]
        self.assertEqual([item for item in self.register_warnings(one, rows) if "still in the tree" in item], [])
        self.assertEqual(len([item for item in self.register_warnings(one + two, rows) if "still in the tree" in item]), 2)
        ties = "R-1,P-0002,parent-of,P-0003,corroborated\n"
        child = person(3, "Ewa /Mill/", "1 REFN P-0003\n" + life(1850, 1880))
        # Neither of the two is in the tree, so the missing parent still gets a line.
        self.assertTrue(any(item.startswith("P-0002: no person in the tree") for item in self.register_warnings(child, [*rows, ("P-0003", "")], ties)))

    def test_register_pattern_stays_fast(self):
        """Q1323"""
        start = time.process_time()
        for unit in ("merged with ", "merged into ", "merge to ", "rejected ", "same as ", "a", "exclui\u0301", " "):
            text = unit * (100_000 // len(unit))
            gedcom_check.LEFT_TREE_RE.match(text)
            gedcom_check.LEFT_TREE_RE.match("rejected" + text)
        self.assertLess(time.process_time() - start, 5)

    # The comparison

    def test_added_undated_child_of_a_living_parent(self):
        """Q1975"""
        old = (person(5, "Grace /Colley/", "1 SEX F\n" + life(1965) + "1 FAMS @F3@\n") + person(6, "Jan /Mill/", life(1845, 1900) + "1 FAMC @F4@\n")
               + family(3, "1 WIFE @I5@\n") + family(4, "1 CHIL @I6@\n"))
        child = old.replace("1 WIFE @I5@\n", "1 WIFE @I5@\n1 CHIL @I7@\n") + person(7, "Lucy /Colley/", "1 FAMC @F3@\n")
        found = self.report(child, baseline=old)
        self.assertEqual(found["diff"]["new_privacy_review"], ["@I7@"])
        self.assertEqual(len(found["diff"]["new_privacy_review_people"]), 1)
        self.assertIn("1 new person for privacy review", found["summary"]["sentence"])
        husband = old.replace("1 WIFE @I5@\n", "1 WIFE @I5@\n1 HUSB @I7@\n") + person(7, "Piotr /Lind/", "1 FAMS @F3@\n")
        self.assertEqual(self.report(husband, baseline=old)["diff"]["new_privacy_review"], ["@I7@"])
        father = old.replace("1 CHIL @I6@\n", "1 CHIL @I6@\n1 HUSB @I8@\n") + person(8, "Karl /Mill/", "1 FAMS @F4@\n")
        self.assertEqual(self.report(father, baseline=old)["diff"]["new_privacy_review"], [])
        # An old father beside a child of a living parent: one line only.
        both = child.replace("1 CHIL @I6@\n", "1 CHIL @I6@\n1 HUSB @I8@\n") + person(8, "Karl /Mill/", "1 FAMS @F4@\n")
        self.assertEqual(self.report(both, baseline=old)["diff"]["new_privacy_review"], ["@I7@"])

    def names(self, old: str, new: str) -> list[str]:
        """Compare two versions of the lines after NAME."""
        rest = "1 SEX F\n" + life(1820, 1880)
        self.old, self.new = (f"0 @I1@ INDI\n{names}{rest}" for names in (old, new))
        return self.report(self.new, baseline=self.old)["diff"]["shortened_names"]

    def test_a_deleted_surname_or_given_name(self):
        """Q1970"""
        for old, new, shown in (
            ("Ruth /Sykes/", "Ruth //", "Ruth Sykes (baseline line 6) is now Ruth (current line 6)"), ("Albert /Colley/", "/Colley/", "Albert Colley (baseline line 6) is now Colley (current line 6)"),
            ("Анна /Мельник/", "Анна //", "Анна Мельник (baseline line 6) is now Анна (current line 6)"), ("/Nagy/ István", "/Nagy/", "Nagy István (baseline line 6) is now Nagy (current line 6)"),
            ("Jan Piotr /Łoś/", "Jan /Łoś/", "Jan Piotr Łoś (baseline line 6) is now Jan Łoś (current line 6)"), ("Ruth /Nowak (Sykes)/", "Ruth /Nowak/", "Ruth Nowak (Sykes) (baseline line 6) is now Ruth Nowak (current line 6)"),
            ("James /James/", "James //", "James James (baseline line 6) is now James (current line 6)"), ("Ruth /Sykes/", "//", "Ruth Sykes (baseline line 6) is now a blank name (current line 6)"),
            ("Ruth /Sykes/", "? /Sykes/", "Ruth Sykes (baseline line 6) is now ? Sykes (current line 6)"), ("Jürgen /Groß/", "Jürgen //", "Jürgen Groß (baseline line 6) is now Jürgen (current line 6)"),
        ):
            with self.subTest(new=new):
                found = self.names(f"1 NAME {old}\n", f"1 NAME {new}\n")
                self.assertEqual(len(found), 1)
                self.assertIn(shown, found[0])
                self.assertIn("1 replaced value", self.report(self.new, baseline=self.old)["summary"]["sentence"])
                self.assertEqual(len(self.part(self.run_check(self.new, baseline=self.old), "Replaced names")), 1)

    def test_names_that_lost_nothing(self):
        """Q1970"""
        for old, new in (("Ruth /Sykes/", "Martha Ruth /Sykes/"), ("Jozef /Los/", "Józef /Łoś/"), ("Ruth /Sykes/", "Living /Sykes/"), ("Ruth /Sykes/", "Private //"), ("Анна /Мельник/", "Живая /Мельник/"),
                         ("Ruth /Sykes/", "Żyjąca //"), ("Ruth /Sykes/", "RUTH /SYKES/"), ("/Nagy/ István", "István /Nagy/"), ("Mueller /Groß/", "Müller /Gross/"), ("Unknown /Sykes/", "/Sykes/"),
                         ("Ruth /Sykes/", "Lebende /Sykes/"), ("Ruth, /Sykes/", "Ruth /Sykes/")):
            with self.subTest(new=new):
                self.assertEqual(self.names(f"1 NAME {old}\n", f"1 NAME {new}\n"), [])
        # A mark for a missing part is no name.
        for old, new in (("Ruth _____ /Sykes/", "Ruth /Sykes/"), ("Ruth - /Sykes/", "Ruth /Sykes/"), ("Ruth … /Sykes/", "Ruth /Sykes/"), ("Ruth /Sykes/ ?", "Ruth /Sykes/"), ("Ruth /desconocido/", "Ruth //"),
                         ("Ruth /N. N./", "Ruth //"), ("Ruth /unk/", "Ruth")):
            with self.subTest(old=old):
                self.assertEqual(self.names(f"1 NAME {old}\n", f"1 NAME {new}\n"), [])
                self.assertEqual(self.part(self.run_check(self.new, baseline=self.old), "New uncited assertions"), [])
        # These words are also surnames or initials.
        for old, new in (("Ruth /Sin/", "Ruth //"), ("Ruth /No/", "Ruth //"), ("Ruth /Nie/", "Ruth //"), ("Ruth N. /Sykes/", "Ruth /Sykes/")):
            self.assertEqual(len(self.names(f"1 NAME {old}\n", f"1 NAME {new}\n")), 1, old)
        # The parts went to two lines. A joining word is no part.
        for word in ("née", "z domu", "geb.", "урождённая"):
            self.assertEqual(self.names(f"1 NAME Ruth /Sykes {word} Colley/\n", "1 NAME Ruth /Sykes/\n1 NAME Ruth /Colley/\n"), [], word)
        self.assertEqual(len(self.names("1 NAME Ruth /Sykes née Colley/\n", "1 NAME Ruth /Sykes/\n")), 1)
        self.assertEqual(len(self.names("1 NAME Ruth Ann /Sykes née Colley/\n", "1 NAME Ruth /Sykes/\n1 NAME Ruth /Colley/\n")), 1)
        # The list of removed facts names an emptied NAME.
        self.assertEqual(self.names("1 NAME Ruth /Sykes/\n", "1 NAME\n"), [])
        last = self.run_check(self.new, baseline=self.old).splitlines()[-1]
        self.assertIn("1 removed fact", last)
        self.assertNotIn("replaced value", last)
        # Another line holds the word, or took it.
        self.assertEqual(self.names("1 NAME Ruth /Sykes/\n", "1 NAME Ruth //\n1 NAME Ruth /Sykes/\n"), [])
        self.assertEqual(self.names('1 NAME Ruth "Ruthie" /Sykes/\n', "1 NAME Ruth /Sykes/\n2 NICK Ruthie\n"), [])
        # The list of removed facts names a whole line that went.
        self.assertEqual(self.names("1 NAME Ruth /Sykes/\n1 NAME Ruth /Colley/\n", "1 NAME Ruth /Sykes/\n"), [])
        # The text of a new citation is no name line.
        self.assertEqual(len(self.names("1 NAME Ruth /Sykes/\n", "1 NAME Ruth //\n2 SOUR @S1@\n3 DATA\n4 TEXT Ruth Sykes\n")), 1)
        # A part line that was there before hides nothing, and neither does a second name.
        self.assertEqual(len(self.names("1 NAME Ruth /Sykes/\n2 SURN Sykes\n", "1 NAME Ruth //\n2 SURN Sykes\n")), 1)
        self.assertEqual(len(self.names("1 NAME Ruth /Sykes/\n1 NAME Ruth /Colley/\n", "1 NAME Ruth /Sykes/\n1 NAME Ruth //\n")), 1)

    def test_a_deleted_name_of_a_private_person(self):
        """Q1970"""
        old = person(1, "Tomas /Quill/", life(1990))
        found = self.report(old.replace("/Quill/", "//"), baseline=old)["diff"]["shortened_names"]
        self.assertEqual(len(found), 1)
        self.assertNotRegex(found[0], "Tomas|Quill")

    def test_deleted_name_beside_another_birth(self):
        """Q1970"""
        old = person(1, "Ruth /Sykes/", life(1820, 1880))
        self.assertEqual(len(self.report(person(1, "Ruth //", life(1850, 1880)), baseline=old)["diff"]["shortened_names"]), 1)

    def test_counts_of_uncited_facts_before_and_after(self):
        """Q1985"""
        old = person(1, "Jan /Mill/", life(1820, 1880) + "1 FAMC @F1@\n") + family(1, "1 CHIL @I1@\n") + BOOKS
        line = "Facts without a citation: 3 before, 2 now. Child links without a citation: 1 before, 0 now."
        cited = old.replace("2 DATE 1820\n", "2 DATE 1820\n2 SOUR @S1@\n")
        self.assertEqual(self.run_check(cited, baseline=old).count(line), 1)
        found = self.report(cited, baseline=old)["diff"]["uncited_counts"]
        self.assertEqual(found, {"facts": [3, 2], "child_links": [1, 0]})
        for same in (old, old + "0 @N1@ NOTE Mill\n"):
            self.assertNotIn(" before, ", self.run_check(same, baseline=old))
        self.assertNotIn(" before, ", self.run_check(cited + person(1, "Ewa /Mill/"), baseline=old))

    def fresh(self, old: str, new: str) -> list[str]:
        """Return the new uncited facts of the text report."""
        return [line.partition(": ")[2] for line in self.part(self.run_check(new + BOOKS, baseline=old + BOOKS), "New uncited assertions")]

    def test_changed_text_makes_no_new_uncited_line(self):
        """Q1977"""
        old = person(1, "Ruth /Sykes/", life(1863, 1900) + "1 OCCU weaver\n")
        for new in (old.replace("Ruth", "Martha Ruth"), old.replace("1863", "ABT 1863"), old.replace("1863", "1864"), old.replace("weaver", "baker"), old.replace("weaver", " WEAVER "),
                    old.replace("/Sykes/", "//"), old.replace("/Sykes/", "/Colley/"), old.replace("2 DATE 1863\n", "")):
            with self.subTest(new=new):
                self.assertEqual(self.fresh(old, new), [])
                self.assertNotIn("new fact without", self.run_check(new, baseline=old))
        found = self.report(old.replace("Ruth", "Martha Ruth"), baseline=old)["diff"]
        self.assertEqual((found["new_uncited"], found["new_uncited_lines"], found["new_uncited_edited_lines"]), (["@I1@ Martha Ruth Sykes: NAME Martha Ruth /Sykes/"], [6], [6]))

    def test_new_uncited_facts_stay_in_the_list(self):
        """Q1977"""
        old = person(1, "Ruth /Sykes/", life(1863, 1900) + "1 FAMC @F1@\n") + family(1, "1 CHIL @I1@\n")
        self.assertEqual(self.fresh(old, old.replace("Ruth", "Martha Ruth").replace("1 FAMC", "1 OCCU weaver\n1 FAMC")), ["@I1@ Martha Ruth Sykes: OCCU weaver"])
        cited = old.replace("2 DATE 1863\n", "2 DATE 1863\n2 SOUR @S1@\n")
        self.assertEqual(self.fresh(cited, old), ["@I1@ Ruth Sykes: BIRT 1863", "@I1@ FAMC @F1@ has no citation on the link, the family or the birth. Cite the record that names the parents."])
        self.assertEqual(len(self.fresh(cited, old.replace("1863", "1864"))), 2)
        alone = person(1, "Ruth /Sykes/", life(1863, 1900))
        self.assertEqual(len(self.fresh(alone, old)), 1)
        # A value that no other list names as replaced keeps its line.
        job = person(1, "Ruth /Sykes/", life(1863, 1900) + "1 OCCU coal miner\n")
        self.assertEqual(self.fresh(job, job.replace("coal miner", "miner")), ["@I1@ Ruth Sykes: OCCU miner"])
        # DEAT Y says that the death took place. A date says so too.
        dead = person(1, "Ruth /Sykes/", "1 BIRT\n2 DATE 1863\n1 DEAT Y\n")
        self.assertEqual(self.fresh(dead, dead.replace("DEAT Y", "DEAT")), ["@I1@ Ruth Sykes: DEAT"])
        self.assertEqual(self.fresh(dead, dead.replace("DEAT Y", "DEAT\n2 DATE 1900")), [])
        self.assertEqual(self.fresh(dead.replace("DEAT Y", "DEAT"), dead), ["@I1@ Ruth Sykes: DEAT Y"])
        self.assertEqual(self.fresh(dead, dead.replace("Ruth", "Martha Ruth")), [])

    def test_a_claim_added_to_an_uncited_fact_stays_in_the_list(self):
        """Q1977"""
        old = person(1, "Ruth /Sykes/", life(1863, 1900) + "1 EVEN wounded\n2 TYPE War\n1 RESI\n2 TYPE census\n1 OCCU coal-miner\n")
        for first, second in (("wounded", "wounded and deserted at Mukden"), ("coal-miner", "coal-miner, thief"), ("coal-miner", "no coal-miner")):
            new = old.replace(first, second)
            self.assertEqual(len([line for line in self.fresh(old, new) if second in line]), 1, second)
            self.assertIn("1 new fact without a citation", self.run_check(new, baseline=old).splitlines()[-1])
        self.assertEqual(self.fresh(old, old.replace("wounded", "Wounded").replace("coal-miner", "COAL-MINER")), [])
        for first, second in (("1.5 acres", "15 acres"), ("weaver?", "weaver"), ("+", "-"), ("wevaer", "weaver"), ("Lodz", "Łódź")):
            fact = person(1, "Ruth /Sykes/", f"1 EVEN {first}\n2 TYPE Land\n")
            self.assertEqual(self.fresh(fact, fact.replace(first, second)), [f"@I1@ Ruth Sykes: EVEN (Land) {second}"], first)
        # Another name of the person has no line elsewhere, so the added word stays.
        two = person(1, "Ruth /Sykes/", life(1863, 1900) + "1 NAME Ruth /Colley/\n")
        self.assertEqual(self.fresh(two, two.replace("Ruth /Colley/", "Ruth Ada /Colley/")), ["@I1@ Ruth Sykes: NAME Ruth Ada /Colley/"])
        # The edit hid one partner and added a claim to the marriage.
        pair = person(1, "Ruth /Sykes/", life(1863, 1900) + "1 FAMS @F1@\n") + person(2, "Karl /Mill/", "1 FAMS @F1@\n") + family(1, "1 HUSB @I2@\n1 WIFE @I1@\n1 EVEN apart\n2 TYPE Home\n")
        found = self.fresh(pair, pair.replace("Karl /Mill/", "Living /Mill/").replace("apart", "apart and divorced"))
        self.assertEqual(len([line for line in found if "EVEN" in line]), 1)

    def test_another_value_of_an_uncited_fact_with_a_date(self):
        """Q1977"""
        title = "Replaced occupations, titles and other facts"
        for tag, first, second in (("EVEN", "wounded", "not wounded"), ("NCHI", "3 children", "8 children"), ("OCCU", "miner", "miner?"), ("OCCU", "3", "8"), ("RESI", "3 rooms", "8 rooms"),
                                   ("FACT", "1.5 acres", "15 acres"), ("EVEN", "wounded", "killed")):
            fact = f"1 {tag} {first}\n2 TYPE War\n2 DATE 1815\n"
            old = person(1, "Ruth /Sykes/", life(1790, 1860) + fact) + BOOKS
            new = old.replace(fact, fact.replace(first, second))
            with self.subTest(tag=tag, second=second):
                text = self.run_check(new, baseline=old)
                self.assertEqual(self.part(text, title), [f"- @I1@ Ruth Sykes: {tag} has another value (baseline line 11, current line 11). Check the source, and keep both if both are true."])
                self.assertEqual(self.part(text, "New uncited assertions"), [])
                self.assertIn("Compared with the baseline: 1 replaced value.", text.splitlines()[-1])
        text = self.run_check(old.replace("wounded", "Wounded "), baseline=old)
        self.assertEqual(self.part(text, title), [])
        # Without a date, or with another one, the fact stands in the list of uncited facts.
        for new in (old.replace("wounded", "not wounded").replace("1815", "1816"), ):
            text = self.run_check(new, baseline=old)
            self.assertEqual((len(self.part(text, title)), len(self.part(text, "New uncited assertions"))), (0, 1))
        bare = old.replace("2 DATE 1815\n", "")
        self.assertEqual(self.part(self.run_check(bare.replace("wounded", "not wounded"), baseline=bare), title), [])
        # A date says that the event took place, and a lost text has its own line.
        dead = person(1, "Ruth /Sykes/", "1 DEAT Y\n2 DATE 1860\n") + BOOKS
        self.assertEqual(self.part(self.run_check(dead.replace("DEAT Y", "DEAT"), baseline=dead), title), [])
        self.assertEqual(self.part(self.run_check(dead, baseline=dead.replace("DEAT Y", "DEAT")), title), [])
        text = self.run_check(old.replace("1 EVEN wounded", "1 EVEN"), baseline=old)
        self.assertEqual((self.part(text, title), len(self.part(text, "Facts or citations removed"))), ([], 2))
        found = self.report(old.replace("wounded", "not wounded"), baseline=old)["diff"]
        self.assertEqual((found["changed_facts"], len(found["changed_uncited_values"])), ([], 1))

    def test_an_emptied_second_name_counts_once(self):
        """Q1970"""
        for cite in ("", "2 SOUR @S1@\n"):
            old = f"0 @I1@ INDI\n1 NAME Ruth /Sykes/\n{cite}1 NAME Ruta /Colley/\n{cite}" + life(1820, 1880) + BOOKS
            second = 7 + bool(cite)
            for first, replaced in (("Ruth /Sykes/", ""), ("Ruth //", "1 removed fact, 1 replaced value.")):
                text = self.run_check(old.replace("1 NAME Ruta /Colley/", "1 NAME").replace("Ruth /Sykes/", first), baseline=old)
                last = text.splitlines()[-1]
                self.assertIn(replaced or "Compared with the baseline: 1 removed fact.", last)
                self.assertEqual(self.part(text, "Facts or citations removed")[0], f"- @I1@: NAME text (baseline line {second})")
                self.assertEqual(len(self.part(text, "Replaced names")), bool(replaced))

    def test_a_line_goes_only_if_another_list_prints_the_change(self):
        """Q1976 and Q1977"""
        # The IDs sort as text, so @I9@ comes last of 41.
        def tree(day: str, last: str, cited: str) -> str:
            return "".join(person(n, f"Jan{n} /Mill/", f"2 SOUR @S1@\n1 BIRT\n2 DATE {last if n == 9 else day}\n{cited}1 DEAT\n2 DATE 1890\n2 SOUR @S1@\n") for n in range(1, 42)) + BOOKS
        old, new = tree("1830", "ABT 1830", "2 SOUR @S1@\n"), tree("1834", "1830", "2 SOUR @S1@\n")
        text = self.run_check(new, baseline=old)
        self.assertEqual(len([line for line in self.part(text, "Facts or citations removed") if "@I9@: BIRT DATE lost ABT" in line]), 1)
        self.assertIn("1 removed fact,", text.splitlines()[-1])
        text = self.run_check(tree("1834", "1834", ""), baseline=tree("1830", "1830", ""))
        self.assertEqual(len([line for line in self.part(text, "New uncited assertions") if "@I9@" in line]), 1)
        # A first date beyond the end of the list of added facts.
        bare = tree("1830", "1830", "").replace("2 DATE 1830\n", "2 PLAC Leeds\n")
        text = self.run_check(bare.replace("2 PLAC Leeds\n", "2 DATE 1830\n2 PLAC Leeds\n"), baseline=bare)
        self.assertEqual([line for line in self.part(text, "New uncited assertions") if "@I40@" in line], [])
        self.assertEqual(len([line for line in self.part(text, "New uncited assertions") if "@I9@" in line]), 1)
        # So is a given name that only the list of changed records shows.
        many = "".join(person(n, f"Jan{n} /Mill/", life(1830, 1890)) for n in range(1, 42))
        self.assertEqual(len(self.fresh(many, many.replace("1 NAME ", "1 NAME Karol "))), 1)

    def test_hidden_people_keep_their_old_links_out(self):
        """Q1977"""
        old = (person(1, "Ruth /Sykes/", life(1990) + "2 SOUR @S1@\n1 FAMC @F1@\n").replace("2 DATE 1990\n2 SOUR", "2 DATE 1990\n2 SOUR") + person(2, "Karl /Sykes/", life(1863, 1900) + "1 FAMS @F1@\n1 FAMC @F2@\n")
               + family(1, "1 HUSB @I2@\n1 CHIL @I1@\n") + family(2, "1 CHIL @I2@\n1 SOUR @S1@\n"))
        hidden = old.replace("Ruth /Sykes/", "Living /Sykes/").replace("1 BIRT\n2 DATE 1990\n2 SOUR @S1@\n", "")
        self.assertEqual(self.fresh(old, hidden), [])
        # The citation of another person went in the same edit.
        found = self.fresh(old, hidden.replace("1 CHIL @I2@\n1 SOUR @S1@\n", "1 CHIL @I2@\n"))
        self.assertEqual([item[:16] for item in found], ["@I2@ FAMC @F2@ h"])

    def test_a_more_exact_date_stands_once(self):
        """Q1976"""
        old = person(1, "Jan /Mill/", life("ABT 1830", 1880)) + BOOKS
        for exact in ("12 JUN 1830", "12 JUN 1838"):
            new = old.replace("ABT 1830", exact)
            text = self.run_check(new, baseline=old)
            self.assertEqual(len(self.part(text, "Replaced birth, baptism, marriage, death and burial dates")), 1)
            self.assertEqual(self.part(text, "Facts or citations removed"), [])
            last = text.splitlines()[-1]
            self.assertIn("1 replaced value", last)
            self.assertNotIn("removed fact", last)
            found = self.report(new, baseline=old)["diff"]
            self.assertEqual((len(found["removed_facts"]), found["removed_facts_also_replaced"]), (1, [8]))
        # A real loss stands beside it.
        text = self.run_check(old.replace("ABT 1830", "12 JUN 1830").replace("1 DEAT\n2 DATE 1880\n", ""), baseline=old)
        self.assertEqual(self.part(text, "Facts or citations removed"), ["- @I1@: DEAT (baseline line 9)", "Names: @I1@ Jan Mill"])
        self.assertIn("1 removed fact,", text.splitlines()[-1])
        bare = self.run_check(old.replace("ABT 1830", "1830"), baseline=old)
        self.assertRegex(bare, r"ABT 1830 \(baseline line 8\) is now 1830|BIRT DATE lost ABT")

    def further(self, old: str, new: str) -> list[str]:
        self.old, self.new = (person(1, "Jan /Mill/", "1 BIRT\n2 DATE 1820\n" + body) + BOOKS for body in (old, new))
        return self.report(self.new, baseline=self.old)["diff"]["further_cited"]

    def test_a_further_citation(self):
        """Q1973"""
        for first in ("@S1@", "@S2@", "Act 5 of Leeds"):
            found = self.further(f"2 SOUR {first}\n", f"2 SOUR {first}\n2 SOUR @S3@\n3 PAGE act 9\n")
            self.assertEqual(found, ["@I1@: BIRT has a further citation (current line 10)"], first)
            text = self.run_check(self.new, baseline=self.old)
            self.assertEqual(self.part(text, "Facts that gained a citation"), ["- @I1@ Jan Mill: BIRT has a further citation (current line 10)"])
            self.assertIn("1 fact that gained a citation", text.splitlines()[-1])
        # Two facts side by side.
        self.assertEqual(len(self.further("2 SOUR @S1@\n1 DEAT Y\n2 SOUR @S1@\n", "2 SOUR @S1@\n2 SOUR @S3@\n1 DEAT Y\n2 SOUR @S1@\n2 SOUR @S3@\n")), 2)

    def test_a_further_citation_beside_a_lost_one(self):
        """Q1973"""
        rest = "1 DEAT Y\n2 SOUR @S1@\n"
        self.assertEqual(len(self.further("2 SOUR @S1@\n" + rest, "2 SOUR @S1@\n2 SOUR @S3@\n1 DEAT Y\n")), 1)

    def test_no_further_citation(self):
        """Q1973"""
        one = "2 SOUR @S1@\n"
        for old, new in ((one, one + "3 PAGE act 3\n"), (one, one + "2 SOUR @S1@\n3 PAGE act 4\n"), (one, one + "2 SOUR\n"), (one, one + "2 SOUR @S9@\n"), (one, "2 SOUR @S3@\n"),
                         (one + "2 SOUR @S3@\n", "2 SOUR @S3@\n" + one), (one + "1 SOUR @S3@\n", one + "2 SOUR @S3@\n"), (one + "1 DEAT Y\n2 SOUR @S3@\n", one + "2 SOUR @S3@\n1 DEAT Y\n"),
                         (one + "2 SOUR Act 5\n", one + "2 SOUR Act 5, page 2\n"), ("", one + "2 SOUR @S3@\n"), (one, "")):
            self.assertEqual(self.further(old, new), [], new)
        private = person(1, "Tomas /Quill/", life(1990) + one) + BOOKS
        self.assertIn("  - @I1@: BIRT has a further citation", self.run_check(private.replace(one, one + "2 SOUR @S3@\n"), baseline=private))


if __name__ == "__main__":
    unittest.main()
