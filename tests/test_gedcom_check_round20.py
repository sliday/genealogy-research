"""Fictional GEDCOM trees for the twentieth review of gedcom_check."""
from __future__ import annotations

import io
import json
import re
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import gedcom_check

HEAD = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"


def person(number: int, name: str, body: str = "") -> str:
    return f"0 @I{number}@ INDI\n1 NAME {name}\n{body}"


def life(born: object, died: object = None) -> str:
    return f"1 BIRT\n2 DATE {born}\n" + (f"1 DEAT\n2 DATE {died}\n" if died else "")


def family(number: int, body: str) -> str:
    return f"0 @F{number}@ FAM\n{body}"


class TestGedcomCheckRound20(unittest.TestCase):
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
            gedcom_check.main([str(path), "--privacy-years", "110", *args])
        return out.getvalue()

    def report(self, text: str, **kwargs) -> dict:
        return json.loads(self.run_check(text, "--json", **kwargs))

    @staticmethod
    def names_under(text: str, title: str) -> str:
        """Return the Names line of one list."""
        part = text.split(f"\n{title}", 1)[1].split("\n\n", 1)[0]
        return next((line.strip() for line in part.splitlines() if line.startswith("  Names: ")), "")

    # Speed

    def test_plain_lines_take_no_slow_path(self):
        """Q1886: the quick look at plain lines must not skip a line that a rule concerns."""
        body = ("1 BIRT see mail ada@example.org\n2 DATE 31 FEB 1820\n1 DEAT\n2 CONC ada@example.org\n2 DATE @#DJULIAN@ 3 MAY 1850\n"
                "1 BURI\n2 DATE 12 MAR 2999\n1 CHR\n2 DATE 5 XYZ 1820\n")
        found = self.report(person(1, "Ada /Test/", body))
        self.assertEqual(sum("email" in item for item in found["contact_details"]), 2)
        for part in ("invalid Gregorian", "@#DJULIAN@", "later than today", "unknown month code"):
            self.assertTrue(any(part in item for item in found["format_warnings"]), part)
        new = self.folder / "seven.ged"
        new.write_text("0 HEAD\n1 GEDC\n2 VERS 7.0\n0 @I1@ INDI\n1 BIRT\n2 DATE @#DGREGORIAN@ 3 MAY 1820\n0 TRLR\n", encoding="utf-8")
        self.assertTrue(any("calendar escape" in item for item in gedcom_check.analyze(new, 110)["format_warnings"]))

    def test_walk_keeps_the_order_of_the_file(self):
        """Q1886"""
        roots, *_ = gedcom_check.parse("0 @I1@ INDI\n1 BIRT\n2 DATE 1820\n3 TIME 1\n2 PLAC Kutno\n1 SEX M\n")
        self.assertEqual([n.line_no for n in roots[0].walk()], [1, 2, 3, 4, 5, 6])

    # Names of people who may be living

    def test_undated_spouse_in_the_list_of_uncited_facts(self):
        """Q1870"""
        tree = (person(1, "Tomas /Quill/", "1 SEX M\n" + life("3 MAR 1968") + "1 FAMS @F1@\n")
                + person(2, "Livia /Marrow/", "1 SEX F\n1 OCCU Nurse\n1 FAMS @F1@\n")
                + family(1, "1 HUSB @I1@\n1 WIFE @I2@\n1 MARR\n2 DATE 5 JUN 1995\n")
                + person(3, "Jan /Kos/", "1 SEX M\n" + life(1820, 1880) + "1 FAMS @F2@\n")
                + person(4, "Ewa /Kos/", "1 SEX F\n1 FAMS @F2@\n")
                + family(2, "1 HUSB @I3@\n1 WIFE @I4@\n1 MARR\n2 DATE 1845\n"))
        found = self.report(tree)["uncited_assertions"]
        self.assertIn("@I2@: NAME hidden for privacy", found)
        self.assertIn("@I2@: OCCU hidden for privacy", found)
        self.assertFalse([item for item in found if re.search("Livia|Marrow|Nurse", item)])
        self.assertIn("@I4@ Ewa Kos: NAME Ewa /Kos/", found)
        text = self.run_check(tree).split("Assertions without SOUR citation", 1)[1].split("\n\n")[0]
        self.assertNotIn("Livia", text)

    def test_undated_spouse_without_a_link_back(self):
        """Q1870: the lists of people without a family link."""
        tree = (person(1, "Tomas /Quill/", life("3 MAR 1968") + "1 FAMS @F1@\n1 ASSO @I3@\n") + person(2, "Livia /Marrow/") + person(3, "Nora /Lind/")
                + family(1, "1 HUSB @I1@\n1 WIFE @I2@\n1 WIFE @I3@\n1 MARR\n2 DATE 5 JUN 1995\n") + person(4, "Ewa /Kos/", life(1820, 1880)))
        found = self.report(tree)
        self.assertEqual(found["unlinked_individuals"], ["@I2@ (name hidden for privacy)", "@I4@ Ewa Kos"])
        self.assertEqual(found["associates_only"], ["@I3@ (name hidden for privacy)"])

    def test_names_beside_the_ids(self):
        """Q1877"""
        twin = "1 SEX M\n" + life("4 MAY 1831", 1880)
        tree = (person(3, "Emil /Wronk/", twin + "1 FAMC @F1@\n1 NCHI 2\n") + person(4, "Emil /Wronk/", twin)
                + person(1, "Karl /Wronk/", life(1800, 1860) + "1 FAMS @F1@\n") + family(1, "1 HUSB @I1@\n1 CHIL @I3@\n1 NCHI 3\n"))
        text = self.run_check(tree)
        self.assertEqual(self.names_under(text, "Possible duplicate people"), "Names: @I3@ Emil Wronk; @I4@ Emil Wronk")
        links = text.split("\nChild links with no citation", 1)[1].split("\n\n", 1)[0]
        self.assertEqual((links.count("Emil Wronk"), "Names:" in links), (1, False))  # Q2196: the line itself names the child
        self.assertEqual(self.names_under(text, "Families with fewer children"), "Names: @F1@ Karl Wronk; @I3@ Emil Wronk")
        self.assertIn("- @I3@ (line 5) and @I4@ (line 14): same name and birth date.", text)
        self.assertNotIn("Names", json.dumps(self.report(tree)))
        more = (family(1, "1 HUSB @I1@\n1 CHIL @I3@\n1 CHIL @I4@\n1 NCHI 1\n") + person(1, "Karl /Wronk/", life(1800, 1860) + "1 FAMS @F1@\n")
                + "".join(person(x, "Emil /Wronk/", life(1830 + x, 1880) + "1 FAMC @F1@\n") for x in (3, 4)))
        self.assertEqual(self.names_under(self.run_check(more), "Families with more children"), "Names: @F1@ Karl Wronk")

    def test_names_of_private_people_stay_out(self):
        """Q1877: also the undated spouse, children and grandchildren of a person who may be living."""
        tree = (person(1, "Tomas /Quill/", "1 SEX M\n" + life("3 MAR 1968") + "1 NCHI 4\n1 FAMS @F1@\n1 FAMC @F9@\n")
                + person(2, "Livia /Marrow/", "1 SEX F\n1 NCHI 5\n1 FAMS @F1@\n1 FAMC @F9@\n")
                + person(3, "Nora /Quill/", "1 FAMC @F1@\n1 FAMS @F2@\n") + person(4, "Ivo /Lind/", "1 FAMS @F2@\n1 NCHI 6\n1 FAMC @F9@\n")
                + person(5, "Zoe /Lind/", "1 FAMC @F2@\n") + family(1, "1 HUSB @I1@\n1 WIFE @I2@\n1 CHIL @I3@\n1 NCHI 3\n")
                + family(2, "1 WIFE @I3@\n1 HUSB @I4@\n1 CHIL @I5@\n1 NCHI 3\n")
                + person(6, "Ada /Test/", "1 RESN confidential\n" + life(1820, 1880) + "1 FAMC @F9@\n")
                + family(9, "1 CHIL @I1@\n1 CHIL @I2@\n1 CHIL @I4@\n1 CHIL @I6@\n"))
        text = self.run_check(tree)
        for title in ("Child links with no citation", "Families with fewer children"):
            self.assertNotRegex(text.split(f"\n{title}", 1)[1].split("\n\n", 1)[0], "Tomas|Livia|Nora|Ivo|Zoe|Ada", title)
        old = (person(1, "Jan /Kos/", life(1820, 1880) + "1 FAMS @F1@\n") + person(2, "Nora /Kos/", "1 FAMC @F1@\n")
               + family(1, "1 HUSB @I1@\n1 CHIL @I2@\n"))
        self.assertIn("Nora Kos", self.run_check(old).split("\nChild links with no citation", 1)[1].split("\n\n", 1)[0])

    def test_a_double_of_a_private_person_keeps_the_bare_id(self):
        """Q1877: "same name" beside one name gives the other name."""
        born = "1 SEX F\n1 BIRT\n2 DATE 4 MAY 1931\n"
        tree = (person(1, "Rosa /Wronk/", born + "1 DEAT\n2 DATE 1990\n") + person(2, "Rosa /Wronk/", born)
                + person(3, "Rosa Maria /Wronk/", born + "1 DEAT\n2 DATE 1991\n"))
        text = self.run_check(tree)
        self.assertIn("Possible duplicate people: ", text)
        self.assertEqual(self.names_under(text, "Possible duplicate people"), "")

    # The last line of a comparison

    def test_last_line_counts_new_facts_and_links(self):
        """Q1885"""
        old = person(1, "Jan /Mill/", life(1820, 1880)) + person(2, "Ewa /Mill/", life(1790, 1850))
        new = (person(1, "Jan /Mill/", life(1820, 1880) + "1 OCCU miller\n1 FAMC @F1@\n") + person(2, "Ewa /Mill/", life(1790, 1850) + "1 FAMS @F1@\n")
               + family(1, "1 WIFE @I2@\n1 CHIL @I1@\n"))
        found = self.report(new, baseline=old)
        last = found["summary"]["sentence"]
        self.assertIn(f"{len(found['diff']['new_uncited'])} new facts without a citation", last)
        self.assertIn("1 new family link", last)
        self.assertIn("1 added fact", last)
        self.assertIn("nothing removed or replaced", last)
        self.assertTrue(self.run_check(new, baseline=old).rstrip().endswith(last))
        for other in (old, old + "0 @N1@ NOTE Mill\n"):
            self.assertNotRegex(self.report(other, baseline=old)["summary"]["sentence"], "without a citation|family link|added fact")

    # Births in notes

    def births(self, *notes: str) -> list[bool]:
        """Tell for each note whether the list of recent births holds it."""
        tree = person(1, "Jan /Mill/", life(1820, 1880) + "".join(f"1 NOTE {note}\n" for note in notes))
        lines = {int(re.match(r"line (\d+)", item)[1]) for item in self.report(tree)["births_in_notes"]}
        return [11 + at in lines for at in range(len(notes))]

    def test_recent_baptism_in_a_note(self):
        """Q1873"""
        listed = ("Olga Mill, baptised 3 May 1960 in Leeds", "Olga Mill was baptized in 1960.", "Olga Mill, christened 1960", "Olga Mill, baptised as a child in 1960",
                  "Olga Mill, b 1950", "Olga Mill (b 1950)", "Olga Mill, b 3 May 1950 in Leeds", "Children: Olga, b 1950; Jan, b 1952", "Ольга Мельник, b 1950")
        self.assertEqual(self.births(*listed), [True] * len(listed))
        quiet = ("Olga Mill, baptised 3 May 1860", "plot b 1950", "Series B 1950", "Olga Mill, b 1850", "Section 4, b 1950", "Row C, b 1950", "Olga Mill, b 1950, d 1990",
                 "Olga Mill, baptised 1950, died 1990", "The minister baptised 40 children in 1950.", "The ship was christened in 1950.", "Dział b 1950, ochrzczony 1850",
                 "Getauft 1850, Reihe b 1950", "Опись б 1950", "Фонд 12, опис b 1950", "Grave 12, plot b 1950")
        self.assertEqual(self.births(*quiet), [False] * len(quiet))
        self.assertEqual(self.births("Olga Mill, b 1850, Ewa Mill, b 1950", "Jan Mill, b 1850, baptised 1950"), [True, True])

    def test_birth_words_stay_fast(self):
        """Q1873"""
        for unit in ("Mill, b ", "baptised ", "baptised a a ", "x"):
            start = time.process_time()
            self.births(unit * (100_000 // len(unit)) + " 1950")
            self.assertLess(time.process_time() - start, 5, unit)

    # Ages counted from a christening

    def ages(self, father: str, child: str = "1 BIRT\n2 DATE 4 MAY 1839\n", wedding: str = "1838", link: str = "") -> list[str]:
        tree = (person(1, "Jan /Mill/", "1 SEX M\n" + father + "1 DEAT\n2 DATE 1880\n1 FAMS @F1@\n") + person(2, "Teofil /Mill/", child + "1 DEAT\n2 DATE 1890\n1 FAMC @F1@\n" + link)
                + family(1, f"1 HUSB @I1@\n1 CHIL @I2@\n1 MARR\n2 DATE {wedding}\n"))
        found = self.report(tree)
        return [item for item in found["parent_age_review"] + found["age_review"] if "@I1@" in item]

    def test_age_of_a_parent_and_a_spouse_from_the_christening(self):
        """Q1875"""
        for tag in ("CHR", "BAPM"):
            found = self.ages(f"1 {tag}\n2 DATE 4 MAY 1831\n")
            self.assertEqual(len(found), 2, found)
            for item, start in zip(found, ("@I2@: parent @I1@ ", "@F1@: spouse @I1@ ")):
                self.assertTrue(item.startswith(start), item)
                self.assertIn("christened", item)
                self.assertIn(f"@I1@ {tag} line ", item)
                self.assertIn("adult baptism is also possible", item)
        self.assertEqual(len(self.ages("1 CHR\n2 DATE 1831\n", "1 CHR\n2 DATE 4 MAY 1839\n")), 2)

    def test_christening_gives_no_false_age(self):
        """Q1875"""
        for father in ("1 CHR\n2 DATE 4 MAY 1810\n", "1 BIRT\n2 DATE 1805\n1 CHR\n2 DATE 1831\n", "1 BIRT\n2 DATE ABT 1805\n1 CHR\n2 DATE 1831\n", "1 CHR\n2 DATE ABT 1831\n",
                       "1 CHR\n", "1 CHRA\n2 DATE 1831\n"):
            self.assertEqual(self.ages(father), [], father)
        self.assertEqual([item for item in self.ages("1 CHR\n2 DATE 1850\n") if "stands before the christening" not in item], [])
        self.assertEqual(self.ages("1 CHR\n2 DATE 1831\n", wedding="1860", link="2 PEDI adopted\n"), [])
        self.assertEqual(len(self.ages("1 BIRT\n2 DATE 1831\n1 CHR\n2 DATE 1831\n")), 2)
        self.assertNotIn("christened", " ".join(self.ages("1 BIRT\n2 DATE 1831\n1 CHR\n2 DATE 1831\n")))

    # What an edit achieved

    def compare(self, old: str, new: str, key: str) -> list[str]:
        """Return one list of a comparison of two versions of Jan Mill."""
        rest = "0 @S1@ SOUR\n1 TITL Register\n0 @N1@ NOTE Shared text\n"
        start = "1 SEX M\n" + life(1820, 1880)
        self.old, self.new = (person(1, "Jan /Mill/", body if body.startswith("1 SEX") else start + body) + rest for body in (old, new))
        return self.report(self.new, baseline=self.old)["diff"][key]

    def test_facts_that_gained_a_citation(self):
        """Q1878"""
        bare = "1 SEX M\n1 BIRT\n2 DATE 1820\n"
        self.assertEqual(self.compare(bare, bare + "2 SOUR @S1@\n3 PAGE act 3\n", "newly_cited"), ["@I1@: BIRT now has a citation (current line 8)"])
        text = self.run_check(self.new, baseline=self.old)
        self.assertIn("Facts that gained a citation: 1\n  - @I1@ Jan Mill: BIRT now has a citation (current line 8)", text)
        self.assertIn("1 fact that gained a citation", text.splitlines()[-1])
        # The date became exact in the same edit, and the next fact stays uncited.
        both = "1 SEX M\n1 BIRT\n2 DATE 3 MAY 1820\n2 SOUR @S1@\n1 OCCU miller\n"
        self.assertEqual(self.compare(bare + "1 OCCU miller\n", both, "newly_cited"), ["@I1@: BIRT now has a citation (current line 8)"])

    def test_no_gained_citation(self):
        """Q1878"""
        bare = "1 SEX M\n1 BIRT\n2 DATE 1820\n"
        cited = bare + "2 SOUR @S1@\n"
        for old, new in ((cited, cited + "3 PAGE act 3\n"), (bare, bare + "2 SOUR\n"), (bare, bare + "1 OCCU miller\n2 SOUR @S1@\n"), (cited, cited + "2 SOUR @S1@\n"),
                         (bare, bare + "2 PLAC Łódź\n"), (cited, bare)):
            self.assertEqual(self.compare(old, new, "newly_cited"), [], new)
            self.assertNotIn("gained", self.report(self.new, baseline=self.old)["summary"]["sentence"])

    def test_gained_citation_of_a_private_person_has_no_name(self):
        """Q1878"""
        old = person(1, "Tomas /Quill/", "1 BIRT\n2 DATE 3 MAR 1968\n") + "0 @S1@ SOUR\n1 TITL Register\n"
        text = self.run_check(old.replace("1968\n", "1968\n2 SOUR @S1@\n"), baseline=old)
        self.assertIn("  - @I1@: BIRT now has a citation", text)

    def test_added_notes_pictures_and_associates(self):
        """Q1879"""
        for old, new, found in (
            ("", "1 NOTE Secret words.\n", ["NOTE added (current line 12)"]),
            ("1 NOTE Moved to Leeds.\n", "1 NOTE Moved to Leeds. Secret words.\n", ["NOTE text added (current line 12)"]),
            ("1 NOTE Moved to Łódź.\n", "1 NOTE Moved to\n2 CONC  Łódź.\n2 CONT Secret words.\n", ["NOTE text added (current line 12)"]),
            ("", "1 OBJE\n2 FILE secret.jpg\n", ["OBJE added (current line 12)"]), ("", "1 ASSO @I9@\n2 RELA secret\n", ["ASSO added (current line 12)"]),
            ("", "1 NOTE @N1@\n", ["NOTE added (current line 12)"]),
            # Two faults side by side.
            ("1 NOTE Moved to Leeds.\n", "1 NOTE Moved to Leeds. Secret words.\n1 NOTE Secret too.\n1 OBJE\n2 FILE a.jpg\n",
             ["NOTE text added (current line 12)", "NOTE added (current line 13)", "OBJE added (current line 14)"]),
        ):
            lines = self.compare(old, new, "added_notes")
            self.assertEqual(lines, [f"@I1@: {item}. Check it against its source." for item in found], new)
            self.assertNotIn("ecret", self.run_check(self.new, baseline=self.old).split("== Whole tree")[0])

    def test_no_added_note(self):
        """Q1879"""
        for old, new in (("1 NOTE Moved to Leeds in 1850.\n", "1 NOTE Moved to Le\n2 CONC eds in 1850.\n"), ("1 NOTE Ślub w Łodzi.\n", "1 NOTE Ślub w Łodzi.\n1 CHAN\n2 DATE 1 JAN 2020\n"),
                         ("1 NOTE Переехал в Минск.\n1 NOTE b\n", "1 NOTE b\n1 NOTE Переехал в Минск.\n"), ("1 NOTE Переїхав до Києва.\n", "1 NOTE Переїхав\n2 CONC  до Києва.\n"),
                         ("1 NOTE Zog nach Köln.\n", "1 NOTE Er zog nach Köln.\n"), ("1 OBJE\n2 FILE a.jpg\n", "1 OBJE\n2 FILE a.jpg\n2 TITL Jan\n"),
                         ("1 ASSO @I9@\n", "1 ASSO @I9@\n2 RELA godfather\n"), ("1 NOTE Shared text\n", "1 NOTE  Shared  text\n"), ("1 NOTE a\n1 NOTE b\n", "1 NOTE a\n"), ("", "1 NOTE\n")):
            self.assertEqual(self.compare(old, new, "added_notes"), [], new)

    def test_exact_date_inside_the_old_one(self):
        """Q1880"""
        for old, new, exact in (("BET 1819 AND 1822", "3 MAY 1821", True), ("ABT 1820", "3 MAY 1820", True), ("BEF 1822", "3 MAY 1821", True), ("AFT 1819", "1820", True),
                                ("EST 1820", "MAY 1820", True), ("CAL 1820", "3 MAY 1820", True), ("1820", "3 MAY 1820", True), ("ABT MAR 1820", "3 APR 1820", False), ("CAL 3 MAY 1820", "1820", False), ("CAL 3 MAY 1820", "9 NOV 1820", False), ("ABT 3 MAY 1820", "28 DEC 1820", False), ("ABT 1820", "1820", False),
                                ("BET 1819 AND 1822", "1830", False), ("ABT 1820", "3 MAY 1821", False), ("BEF 1822", "1823", False), ("BEF 1822", "1822", False), ("AFT 1819", "1818", False),
                                ("AFT 1819", "3 MAY 1819", False), ("3 MAY 1820", "ABT 1820", False), ("BET 1819 AND 1822", "BET 1821 AND 1824", False)):
            found = self.compare(f"1 SEX M\n1 BIRT\n2 DATE {old}\n", f"1 SEX M\n1 BIRT\n2 DATE {new}\n", "changed_dates")
            self.assertEqual(len(found), 1, old)
            self.assertEqual("The new date is more exact. Check that the source gives it." in found[0], exact, f"{old}, {new}")
            self.assertEqual("keep a conflicting date in a note" in found[0], not exact)

    def test_place_that_regained_its_accents(self):
        """Q1881"""
        for old, new, same in (("Lodz, Poland", "Łódź, Poland", True), ("Koln", "Köln", True), ("Orel", "Orël", True), ("Артемьево", "Артемьёво", False), ("Łódź", "Lodz", False), ("Münster", "Munster", False), ("はた", "ばだ", False), ("Köln", "Kôln", False), ("Lodz", "Lublin", False),
                               ("Łódź", "Łuck", False), ("Київ", "Харків", False)):
            found = self.compare(f"1 SEX M\n1 BIRT\n2 DATE 1820\n2 PLAC {old}\n", f"1 SEX M\n1 BIRT\n2 DATE 1820\n2 PLAC {new}\n", "changed_places")
            self.assertEqual(len(found), not same, new)
        self.compare("1 SEX M\n1 BIRT\n2 PLAC Lodz\n", "1 SEX M\n1 BIRT\n2 PLAC Łódź\n", "changed_places")
        self.assertNotIn("replaced value", self.report(self.new, baseline=self.old)["summary"]["sentence"])
        self.assertEqual(len(self.compare("1 SEX M\n1 BIRT\n2 PLAC Lodz\n", "1 SEX M\n1 BIRT\n2 PLAC Łódź, Poland\n", "extended_places")), 1)

    # The length of a life

    def test_long_life_from_the_christening(self):
        """Q1874"""
        def long_lives(body: str) -> list[str]:
            return [item for item in self.report(person(1, "Jan /Mill/", body))["age_review"] if "over 105" in item]

        for tag in ("CHR", "BAPM"):
            found = long_lives(f"1 {tag}\n2 DATE 4 MAY 1831\n1 DEAT\n2 DATE 5 JUN 1980\n")
            self.assertEqual(len(found), 1)
            self.assertIn(f"this life is over 105 years long ({tag} line 8, DEAT line 10)", found[0])
        found = long_lives("1 CHR\n2 DATE 4 MAY 1831\n1 RESI\n2 DATE 1950\n")
        self.assertEqual(len(found), 1)
        self.assertIn("after the christening (CHR line 8, RESI line 10)", found[0])
        both = "1 BIRT\n2 DATE 1 MAY 1831\n1 CHR\n2 DATE 4 MAY 1831\n1 DEAT\n2 DATE 5 JUN 1980\n"
        self.assertEqual(len(long_lives(both)), 1)
        self.assertIn("(BIRT line 8, DEAT line 12)", long_lives(both)[0])
        for quiet in ("1 CHR\n2 DATE 1831\n1 DEAT\n2 DATE 1880\n", "1 BIRT\n2 DATE ABT 1900\n1 CHR\n2 DATE 1831\n1 DEAT\n2 DATE 1980\n", "1 CHR\n2 DATE ABT 1831\n1 DEAT\n2 DATE 1980\n",
                      "1 CHR\n2 DATE 1831\n1 CENS\n2 DATE 1881\n", "1 CHR\n1 DEAT\n2 DATE 1980\n", "1 CHRA\n2 DATE 1831\n1 DEAT\n2 DATE 1980\n"):
            self.assertEqual(long_lives(quiet), [], quiet)

    # Undated children

    def test_undated_child_of_a_person_who_may_be_living(self):
        """Q1871"""
        def tree(born: str, job: str, name: str = "Nora /Quill/", body: str = "") -> str:
            return (person(1, "Tomas /Quill/", "1 SEX M\n" + born + "1 FAMS @F1@\n") + person(3, name, job + body + "1 FAMC @F1@\n1 FAMS @F2@\n") + family(1, "1 HUSB @I1@\n1 CHIL @I3@\n")
                    + person(4, "Zoe /Lind/", "1 OCCU Pilot\n1 FAMC @F2@\n") + family(2, "1 WIFE @I3@\n1 CHIL @I4@\n"))

        recent, old = life("3 MAR 1968"), life(1820, 1880)
        for before in (tree(recent, ""), tree(recent, "", "Hanna /Quill/"), tree(recent, "").replace("1 CHIL @I3@\n", "").replace("1 FAMC @F1@\n", "")):
            text = self.run_check(tree(recent, "1 OCCU Nurse\n2 PLAC Leeds\n"), baseline=before)
            self.assertIn("Not assessed for privacy", text)
            lists, _, review = text.partition("Not assessed for privacy")
            self.assertNotRegex(lists, "Nora|Hanna|Nurse|Zoe|Pilot")
            self.assertIn("Nora Quill", self.run_check(tree(recent, "1 OCCU Nurse\n2 PLAC Leeds\n")).partition("Not assessed for privacy")[2].split("\n\n")[0])
        text = self.run_check(tree(old, "1 OCCU Nurse\n"), baseline=tree(old, ""))
        self.assertIn("@I3@ Nora Quill: OCCU Nurse", text)
        text = self.run_check(tree(recent, "1 OCCU Nurse\n", body="1 CENS\n2 DATE 1841\n"))
        self.assertIn("@I3@ Nora Quill: OCCU Nurse", text)

    def test_undated_child_of_a_parent_born_in_the_window(self):
        """Q1871: the father is dead, but the child can live."""
        def tree(born: int, died: int, name: str, body: str = "") -> str:
            return (person(1, "Tomas /Quill/", "1 SEX M\n" + life(born, died) + "1 FAMS @F1@\n") + person(3, name, body + "1 FAMC @F1@\n") + family(1, "1 HUSB @I1@\n1 CHIL @I3@\n"))

        def check(*years: int) -> tuple[str, str]:
            text = self.run_check(tree(*years, "Nora /Lind/", "1 OCCU Nurse\n1 EVEN\n2 PLAC Leeds\n"), baseline=tree(*years, "Hanna /Quill/", "1 EVEN\n2 PLAC Kutno\n"))
            lists, _, review = self.run_check(tree(*years, "Nora /Lind/", "1 OCCU Nurse\n1 EVEN\n2 PLAC Leeds\n")).partition("Not assessed for privacy")
            return text + lists, review.split("\n\n")[0]

        lists, review = check(1950, 2010)
        self.assertNotRegex(lists, "Nora|Hanna|Nurse|Leeds|Kutno")
        self.assertIn("@I1@ Tomas Quill", lists)
        self.assertIn("Nora Lind", review)
        lists, _ = check(1820, 1880)
        self.assertIn("@I3@: Hanna Quill (baseline line 14) is now Nora Lind", lists)
        self.assertIn("@I3@ Nora Lind: OCCU Nurse", lists)

    # Notes about living people

    def living_notes(self, *notes: str) -> list[bool]:
        tree = person(1, "Jan /Mill/", life(1820, 1880) + "".join(f"1 NOTE {note}\n" for note in notes))
        found = self.report(tree)["living_people_in_notes"]
        self.assertFalse([item for item in found if re.search("Peter|Leeds", item) or "may speak of a living person" not in item])
        lines = {int(re.match(r"line (\d+): @I1@ NOTE\.", item)[1]) for item in found}
        return [11 + at in lines for at in range(len(notes))]

    def test_note_that_a_named_relative_lives(self):
        """Q1872"""
        listed = ("His great-grandson Peter Mill lives in Leeds.", "Peter Mill is still alive.", "Peter Mill still lives there.", "Letter from Peter Mill, who now lives in Leeds",
                  "Jan died in 1880. His great-grandson Peter Mill lives in Leeds.", "Łucja Młyn lives in Łódź", "Peter Mill (a teacher) is living in Leeds", "Peter Mill lives in Leeds since 1990.")
        self.assertEqual(self.living_notes(*listed), [True] * len(listed))
        quiet = ("He lived in Leeds", "The family lives in Kutno in 1850", "lives of the saints", "Lives of the Saints, in Polish", "He lives in Leeds.", "Jan Mill lives in Leeds.", "Peter Mill lives in Leeds in 1850.",
                 "Peter Mill was still alive.", "Many lost their lives in the war.", "The Mill family still lives there.", "In 1851 Peter Mill is still alive.", "Rodzina mieszka w Kutnie.", "Семья живёт в Минске.",
                 "Родина живе у Києві.", "Die Familie lebt in Köln.", "Nobody lives in the house.", "Widow lives in Leeds", "Peter Mill is living with his parents, census of 1861", "Peter Mill lives at no 5 (1841)")
        self.assertEqual(self.living_notes(*quiet), [False] * len(quiet))
        text = self.run_check(person(1, "Jan /Mill/", life(1820, 1880) + "1 NOTE Jan was a miller.\n2 CONT Peter Mill lives in\n2 CONC  Leeds. Olga Mill, born 1950, is his aunt.\n2 CONT Ewa Mill\n2 CONT still lives there.\n"))
        part = text.split("Notes that may speak of a living person: ")[1].split("\n\n")[0]
        self.assertEqual(re.findall(r"line (\d+)", part), ["12", "14"])
        self.assertIn("2 note lines that may speak of a living person", text.splitlines()[-1])
        self.assertIn("1 note line with a recent birth", text.splitlines()[-1])

    def test_living_words_stay_fast(self):
        """Q1872"""
        for unit in ("Peter lives in ", "is still alive ", "still now ", "Mill-", "live"):
            start = time.process_time()
            self.living_notes(unit * (100_000 // len(unit)))
            self.assertLess(time.process_time() - start, 5, unit)

    # Sides of a family

    def test_side_of_each_ancestor(self):
        """Q1883"""
        def tree(sex: str = "M", shared: bool = False, father: str = "") -> str:
            return (person(1, "Ada /Mill/", life(1880, 1950) + "1 FAMC @F1@\n") + family(1, "1 HUSB @I2@\n1 WIFE @I3@\n1 CHIL @I1@\n")
                    + person(2, "Jan /Mill/", f"1 SEX {sex}\n{father or life(1850, 1900)}1 FAMC @F2@\n1 FAMS @F1@\n") + person(3, "Ewa /Horn/", "1 SEX F\n" + life(1855, 1900) + f"1 FAMC @F{2 if shared else 3}@\n1 FAMS @F1@\n")
                    + person(4, "Karl /Mill/", "1 SEX M\n" + life(1820, 1880) + "1 FAMS @F2@\n") + family(2, "1 HUSB @I4@\n1 CHIL @I2@\n" + ("1 CHIL @I3@\n" if shared else ""))
                    + ("" if shared else person(5, "Paul /Horn/", "1 SEX M\n" + life(1825, 1880) + "1 FAMS @F3@\n") + family(3, "1 HUSB @I5@\n1 CHIL @I3@\n")))

        def sides(text: str) -> dict[str, str | None]:
            return {item["id"]: item["side"] for item in json.loads(self.run_check(text, "--list-gaps", "I1", "--json"))["gaps"]["ancestors"]}

        text = self.run_check(tree(), "--list-gaps", "I1")
        self.assertIn("@I4@ Karl Mill, grandfather on the father's side (line", text)
        self.assertIn("@I5@ Paul Horn, grandfather on the mother's side (line", text)
        self.assertEqual(sides(tree()), {"@I2@": None, "@I3@": None, "@I4@": "father", "@I5@": "mother"})
        self.assertIn("@I2@ Jan Mill, father (line", text)
        self.assertIn("@I4@ Karl Mill, grandfather on both sides (line", self.run_check(tree(shared=True), "--list-gaps", "I1"))
        self.assertEqual(sides(tree(shared=True))["@I4@"], "both")
        for shared in (False, True):
            self.assertIsNone(sides(tree("U", shared))["@I4@"])
        self.assertIn("@I4@ Karl Mill, grandfather (line", self.run_check(tree("U"), "--list-gaps", "I1"))
        hidden = self.run_check(tree(father="1 RESN confidential\n" + life(1850, 1900)), "--list-gaps", "I1")
        self.assertIn("grandfather on the father's side", hidden)
        self.assertNotIn("Jan", hidden)

    # Duplicates by christening

    def test_duplicates_by_the_christening(self):
        """Q1876"""
        def doubles(first: str, second: str, name: str = "Teofil /Wronk/") -> list[str]:
            return self.report(person(1, "Teofil /Wronk/", first + "1 DEAT\n2 DATE 1880\n") + person(2, name, second + "1 DEAT\n2 DATE 1880\n"))["possible_duplicates"]

        day = "1 CHR\n2 DATE 4 MAY 1831\n"
        for first, second in ((day, day), (day.replace("CHR", "BAPM"),) * 2, (day, day.replace("CHR", "BAPM")), (day + "1 BIRT\n", day)):
            found = doubles(first, second)
            self.assertEqual(len(found), 1, first)
            self.assertIn("same name and christening date. Review them", found[0])
        self.assertIn("same christening date, and names that differ only in", doubles(day, day, "Wronk /Teofil/")[0])
        for first, second in ((day, day.replace("4 MAY", "5 MAY")), (day.replace("4 MAY ", ""),) * 2, (day, day.replace("CHR", "BIRT")), (day + "1 BIRT\n2 DATE 1831\n", day),
                              (day.replace("CHR", "CHRA"),) * 2, (day.replace("4 MAY", "ABT 4 MAY"),) * 2):
            self.assertEqual(doubles(first, second), [], first + second)
        self.assertEqual(doubles(day, day, "Emil /Wronk/"), [])
        self.assertIn("same name and birth date", doubles(*(day.replace("CHR", "BIRT") + day,) * 2)[0])


    # Faults that a critic found

    def test_child_of_a_parent_with_a_recent_death(self):
        """Q1871"""
        def names(father: str) -> bool:
            tree = person(1, "Zed /Hall/", "1 FAMC @F1@\n") + person(3, "Pa /Hall/", father + "1 FAMS @F1@\n") + family(1, "1 HUSB @I3@\n1 CHIL @I1@\n")
            lists, _, review = self.run_check(tree).partition("Not assessed for privacy")
            self.assertIn("@I1@ Zed Hall", review.split("\n\n")[0])
            self.assertIn("  - line 9: @I3@ Pa Hall: ", lists)
            # The list of child links stands after the list for review.
            return "@I1@ Zed Hall" in lists + review.split("\n\n", 1)[1]

        for hidden in (life(1915, 1990), "1 DEAT\n2 DATE 2010\n", "1 BURI\n2 DATE 3 MAY 2010\n", life(1950, 2010)):
            self.assertFalse(names(hidden), hidden)
        for shown in (life(1820, 1880), "1 DEAT\n2 DATE 1880\n", life(1830, 1925), life(1890, 1915)):
            self.assertTrue(names(shown), shown)

    def test_separate_family_group_of_a_private_couple(self):
        """Q1870"""
        def groups(born: int) -> str:
            tree = (person(1, "Jan /Mill/", life(1820, 1880) + "1 FAMS @F1@\n") + person(2, "Ewa /Mill/", life(1820, 1880) + "1 FAMS @F1@\n") + person(3, "Olga /Mill/", life(1845, 1880) + "1 FAMC @F1@\n")
                    + family(1, "1 HUSB @I1@\n1 WIFE @I2@\n1 CHIL @I3@\n") + person(4, "Livia /Marrow/", "1 FAMS @F2@\n") + person(6, "Tomas /Hall/", life(born) + "1 FAMS @F2@\n")
                    + family(2, "1 HUSB @I6@\n1 WIFE @I4@\n"))
            return " ".join(self.report(tree)["separate_family_groups"])

        self.assertIn("@I4@ (name hidden for privacy) is the first", groups(1968))
        self.assertIn("@I4@ Livia Marrow is the first", groups(1820))

    def test_lost_accents_are_a_change(self):
        """Q1881"""
        for old, new, count in (("Łódź", "Lodz", 1), ("Lodz", "Łódź", 0)):
            self.compare(f"1 SEX M\n1 BIRT\n2 DATE 1820\n2 PLAC {old}\n1 RESI\n2 PLAC {old}\n", f"1 SEX M\n1 BIRT\n2 DATE 1820\n2 PLAC {new}\n1 RESI\n2 PLAC {new}\n", "changed_places")
            last = self.report(self.new, baseline=self.old)["summary"]["sentence"]
            self.assertEqual("2 replaced values" in last, bool(count), last)

    def test_another_fact_gained_no_citation(self):
        """Q1878"""
        for old, new, count in (("1 EVEN\n2 TYPE Strike\n", "1 EVEN\n2 TYPE Pardon\n2 SOUR @S1@\n", 0), ("1 OCCU miller\n", "1 OCCU baker\n2 SOUR @S1@\n", 0), ("1 RESI\n2 DATE 1850\n", "1 RESI\n2 DATE 1860\n2 SOUR @S1@\n", 0),
                                ("1 EVEN\n2 TYPE Strike\n", "1 EVEN\n2 TYPE strike\n2 SOUR @S1@\n", 1), ("1 OCCU Miller\n", "1 OCCU miller\n2 DATE 1850\n2 SOUR @S1@\n", 1),
                                ("1 RESI\n2 DATE 1850\n", "1 RESI\n2 DATE MAR 1850\n2 SOUR @S1@\n", 1), ("1 BURI Y\n", "1 BURI\n2 DATE 1880\n2 SOUR @S1@\n", 1)):
            self.assertEqual(len(self.compare(old, new, "newly_cited")), count, new)

    def test_changed_fact_is_not_called_new(self):
        """Q1885"""
        for old, new, count in (("1 OCCU Cook\n", "1 OCCU Cook\n2 SOUR\n", 0), ("1 BURI\n2 DATE 1881\n", "1 BURI\n2 DATE 1882\n", 0), ("1 OCCU Cook\n2 SOUR @S1@\n", "1 OCCU Cook\n", 0),
                                ("1 OCCU Cook\n", "1 OCCU Cook\n1 BURI\n2 DATE 1882\n", 1), ("1 EVEN\n2 TYPE Military\n2 DATE 1850\n", "1 EVEN\n2 TYPE Census\n2 DATE 1850\n", 1), ("1 OCCU Cook\n", "1 OCCU Cook\n2 SOUR\n1 RESI\n2 DATE 1850\n", 1)):
            self.compare(old, new, "new_uncited")
            last = self.report(self.new, baseline=self.old)["summary"]["sentence"]
            self.assertEqual("1 new fact without a citation" in last, bool(count), new)
            self.assertEqual("without a citation" in last, bool(count), new)

    def test_old_text_about_a_named_person(self):
        """Q1872"""
        def found(body: str) -> int:
            return len(self.report(person(1, "Jan /Mill/", life(1820, 1880) + body))["living_people_in_notes"])

        for quiet in ("1 CENS\n2 DATE 1851\n2 NOTE Karl Hall is living with the family.\n", "1 NOTE 1851 census: Leeds. His son Peter Mill lives in Leeds.\n", "1 NOTE Saint Mary lives in heaven\n",
                      "1 NOTE St. Anna lives in heaven\n", "1 RESI\n2 DATE BET 1850 AND 1855\n2 NOTE Karl Hall lives in Leeds.\n", "1 NOTE Census of 1851\n2 CONT Karl Hall lives in Leeds.\n",
                      "1 NOTE Letter of 1905. Peter Mill lives in Ohio.\n", "1 NOTE Kutno directory, 1898. Peter Mill lives in Ohio.\n"):
            self.assertEqual(found(quiet), 0, quiet)
        for listed in ("1 CENS\n2 DATE 1951\n2 NOTE Karl Hall is living with the family.\n", "1 CENS\n2 NOTE Karl Hall is living with the family.\n", "1 NOTE Jan was born 1820 and d. 1880. His son Peter J. Mill lives in Leeds.\n",
                       "1 NOTE Interview of 1999. Mary Mill lives in Leeds.\n", "1 NOTE He emigrated in 1905. His great-grandson Peter Mill lives in Ohio.\n",
                       "1 NOTE They married in 1845. Grandson Peter Mill is still alive.\n", "1 NOTE The farm was built in 1850. His grandson Peter Mill lives in Leeds.\n", "1 NOTE Letter of 1999. Peter Mill lives in Ohio.\n", "1 NOTE St John Hall lives in Leeds\n"):
            self.assertEqual(found(listed), 1, listed)

    def test_things_and_places_have_no_birth(self):
        """Q1873"""
        quiet = ("The bell was christened in 1955", "Kutno Parish, b 1950", "The new boat was christened 1955", "The bell of our church was christened in 1955", "Jan gave money. The parish organ was christened in 1955", "Parafia, b 1950")
        self.assertEqual(self.births(*quiet), [False] * len(quiet))
        listed = ("The child was christened in 1955", "Olga Mill was christened in 1955", "The eldest daughter was baptised in 1955", "Olga Parish was christened in 1955", "Ewa Kutno, b 1950", "The bell rang. Olga Mill was christened in 1955",
                  "In Leeds church Olga Mill was christened in 1960", "At the church Olga Mill, baptised 3 May 1960", "Parish church, baptised 1960", "The bell ringer Olga Mill was baptised in 1960",
                  "The bride was baptised in 1960", "The organist was born in 1960", "The organist was baptised in 1960", "The church organist was baptised in 1960", "The ship captain was baptised in 1960",
                  "The minister of the church was baptised in 1960", "The baby on the ship was christened in 1960", "The Bells were baptised in 1960", "church was baptised in 1960")
        self.assertEqual(self.births(*listed), [True] * len(listed))
        named = self.report(person(1, "Jan /Parish/", life(1820, 1880) + "1 NOTE Olga Parish, b 1950\n"))
        self.assertEqual(len(named["births_in_notes"]), 1)


if __name__ == "__main__":
    unittest.main()
