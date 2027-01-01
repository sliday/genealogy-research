"""Round 21: the title note without accents, the summary line, small years, undated ancestors and separate groups. All people are fictional."""
from __future__ import annotations

from datetime import date

from scripts import ancestor_fan, family_tree
from tests.test_family_tree_round17 import fam, indi
from tests.test_files_round8 import Folder

OLD = ("1 BIRT", "2 DATE 1850", "1 DEAT", "2 DATE 1900")
YOUNG = ("1 BIRT", f"2 DATE {date.today().year - 60}")


class TestTreesRound21(Folder):
    def draw(self, tool, *records: str, flags: tuple = ()) -> tuple[str, str]:
        source = self.root / "in.ged"
        source.write_text("\n".join(["0 HEAD", "1 CHAR UTF-8", *records, "0 TRLR", ""]), encoding="utf-8")
        code, out, err = self.run_tool(tool, source, "-o", self.root / f"{tool.__name__}.html", *flags)
        self.assertEqual(code, 0, err)
        return out, err

    def line(self, ref: str) -> int:
        return (self.root / "in.ged").read_text(encoding="utf-8").split("\n").index(f"0 @{ref}@ INDI") + 1

    def test_a_title_without_the_accents(self) -> None:
        """Q1989"""
        people = (indi("I1", "Anna /Kalniņa/", *YOUNG), indi("I2", "Łucja /Żółć/", *YOUNG), indi("I3", "Jānis /Kalniņš/", *OLD))
        for tool in (family_tree, ancestor_fan):
            for title, ref in (("Ancestors of Anna Kalnina", "I1"), ("Ancestors of Anna Kalniņa", "I1"), ("LUCJA ZOLC", "I2"), ("Janis Kalnins", ""), ("Kalnina family", ""), ("Anna", "")):
                with self.subTest(tool=tool.__name__, title=title):
                    err = self.draw(tool, *people, flags=("--title", title, "--person", "@I3@"))[1]
                    self.assertEqual("the title names the person" in err, bool(ref), err)
                    if ref:
                        self.assertIn(f"at line {self.line(ref)}, whom", err)

    def test_a_dead_namesake_without_accents_covers_nobody(self) -> None:
        """Q1989: the exact name of the hidden person counts first."""
        people = (indi("I1", "Anna /Kalniņa/", *YOUNG), indi("I2", "Anna /Kalnina/", *OLD))
        self.assertIn("the title names the person", self.draw(family_tree, *people, flags=("--title", "Anna Kalniņa"))[1])
        self.assertEqual(self.draw(family_tree, *people, flags=("--title", "Anna Kalnina"))[1], "")

    def test_the_summary_line(self) -> None:
        """Q1999"""
        people = (indi("I1", "Jan /Mill/", *OLD), indi("I2", "Ada /Mill/", *OLD), fam("F1", "1 HUSB @I1@", "1 CHIL @I2@"))
        self.assertEqual(self.draw(family_tree, *people, flags=("--paper", "A4"))[0], "2 people, 1 union, 0 hidden, A4, nothing left out.\n")
        self.assertRegex(self.draw(family_tree, *people)[0], r"^2 people, 1 union, 0 hidden, [\d.]+ × [\d.]+ cm, nothing left out\.\n\Z")
        # Three men who each have a child with three women: some lines have to cross.
        crossed = [indi(f"{s}{n}", f"{s} /Mill/", *OLD) for s in "MWC" for n in range(9 if s == "C" else 3)]
        crossed += [fam(f"F{n}", f"1 HUSB @M{n // 3}@", f"1 WIFE @W{n % 3}@", f"1 CHIL @C{n}@") for n in range(9)]
        self.assertRegex(self.draw(family_tree, *crossed)[0], r" 0 hidden, [1-9]\d* crossings?, ")

    def test_years_too_small_to_read(self) -> None:
        """Q1990"""
        def row(count: int, dates: tuple = OLD) -> list[str]:
            return [*(indi(f"I{n}", "Jan /Mill/", *(("1 BIRT", "2 DATE 1820", *OLD[2:]) if not n and dates else dates)) for n in range(count)), fam("F1", "1 HUSB @I0@", *(f"1 CHIL @I{n}@" for n in range(1, count)))]
        err = self.draw(family_tree, *row(22), flags=("--paper", "A3"))[1]
        self.assertRegex(err, r"^Note: on A3 the years are only [45]\.\d pt high, too small to read\. Use --paper A\d, or draw a part")
        larger = err.partition("--paper ")[2][:2]
        self.assertEqual(self.draw(family_tree, *row(22), flags=("--paper", larger))[1], "")
        self.assertIn("on A4 the names are only", self.draw(family_tree, *row(22), flags=("--paper", "A4"))[1])
        self.assertEqual(self.draw(family_tree, *row(3), flags=("--paper", "A4"))[1], "")
        # No card shows a year.
        self.assertNotIn("pt high", self.draw(family_tree, *row(22, ()), flags=("--paper", "A3"))[1])

    def test_undated_people_on_the_round_poster(self) -> None:
        """Q1991"""
        people = (indi("I1", "Ada /Roe/", *OLD, "1 FAMC @F1@"), indi("NINA", "Nina /Roe/"), indi("I3", "Tom /Roe/", *YOUNG), indi("I4", "Ole /Roe/"),
                  fam("F1", "1 HUSB @I3@", "1 WIFE @NINA@", "1 CHIL @I1@"))
        out, err = self.draw(ancestor_fan, *people, flags=("--person", "@I1@"))
        self.assertEqual(err, "")
        self.assertIn(f'  Note: the file gives no date of birth or death for 1 of 2 hidden people, see line {self.line("NINA")}. If a source shows that a person died, add the date, or "1 DEAT Y".\n', out)
        self.assertIn("Private: 2 of the ancestors.", out)
        self.assertNotIn("Note: ", self.draw(ancestor_fan, *people[:1], people[2], people[3], fam("F1", "1 HUSB @I3@", "1 CHIL @I1@"), flags=("--person", "@I1@"))[0])

    def test_groups_without_a_link(self) -> None:
        """Q2000"""
        main = (indi("I1", "Jan /Mill/", *OLD), indi("I2", "Ada /Mill/", *OLD), indi("I3", "Tom /Mill/", *OLD), fam("F1", "1 HUSB @I1@", "1 CHIL @I2@", "1 CHIL @I3@"))
        second = (indi("I8", "Eva /Roe/", *OLD), indi("SECRET", "Ola /Roe/", *YOUNG), fam("F2", "1 WIFE @I8@", "1 CHIL @SECRET@"))
        self.assertNotIn("group", self.draw(family_tree, *main)[0])
        out = self.draw(family_tree, *main, *second)[0]
        self.assertIn(f", 1 hidden, 2 family groups without a link, see line {self.line('I8')}, ", out)
        # The smaller group can come first, and a part of the tree holds one group.
        out = self.draw(family_tree, *second, *main)[0]
        self.assertIn(f"2 family groups without a link, see line {self.line('I8')}, ", out)
        self.assertNotIn("group", self.draw(family_tree, *main, *second, flags=("--person", "@I1@", "--generations", "1"))[0])
        out = self.draw(family_tree, *main, *(indi(f"X{n}", "Ole /Roe/", *OLD) for n in range(9)))[0]
        self.assertRegex(out, r"10 family groups without a link, see lines (\d+, ){5}\d+ and 3 more, ")
