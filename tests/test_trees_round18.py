"""Round 18: church dates, sure marriage order and notes in the family tree picture, and the guide for online trees. The people are fictional."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from unittest import mock

from tests import test_family_tree_round17 as round17  # The class stays in its module, so its tests run once.
from tests.test_family_tree_round17 import YOUNG, born, fam, indi, members, model, words
from tests.test_files_round8 import ROOT, Folder

from scripts import ancestor_fan, family_tree

JOSE = indi("A", "José /Rocha/", "1 CHR", "2 DATE 4 MAY 1761", "2 PLAC Afife", "1 BURI", "2 DATE 9 JAN 1820")


def dates(page: str) -> list[str]:
    return re.findall(r'class="dates"[^>]*>([^<]*)<', page)


def digits(page: str) -> list[str]:
    return re.findall(r'class="digit"[^>]*>(\d+)<', page)


def guide(name: str) -> str:
    return (ROOT / "references" / name).read_text(encoding="utf-8")


class TestTreesRound18(Folder):
    draw = round17.TestFamilyTreeRound17.draw

    # Q1686

    def test_church_dates_stand_in_for_missing_dates_in_each_language(self):
        """Q1686: the baptism and the burial show with their word on the card, in the panel data and in the range of the generation."""
        for lang, texts in family_tree.LANGUAGES.items():
            with self.subTest(lang=lang):
                page = self.draw(JOSE, flags=("--lang", lang))
                person = model(page)["people"][0]
                self.assertEqual(dates(page), [f"{texts['bap']} 1761 – {texts['bur']} 1820"])
                self.assertEqual([person[key] for key in ("born", "died", "baptised", "font", "buried", "rite")], ["", "", "1761", "Afife", "1820", "bur"])
                self.assertEqual(len({texts[key] for key in ("birth", "death", "bap", "bur", "crem")}), 5)
                self.assertEqual(len({texts[key] for key in ("born", "died", "baptised", "buried", "cremated")}), 5)
        self.assertEqual(dates(self.draw(JOSE)), ["bap. 1761 – bur. 1820"])
        page = self.draw(JOSE, indi("B", "Rita /Rocha/", *born(1790), "1 DEAT Y"), fam("F", *members("A", "", "B")))
        self.assertEqual(re.findall(r'class="range"[^>]*>([^<]*)<', page), ["1761", "1790"])

    def test_church_dates_mix_with_dates_of_birth_and_death(self):
        """Q1686: a date of birth or death wins, and a baptism is never called a birth."""
        for lines, wanted in (
                ((*born(1760), "1 CHR", "2 DATE 1761", "1 DEAT", "2 DATE 1819", "1 BURI", "2 DATE 1820"), "1760 – 1819"),
                ((*born(1760), "1 BURI", "2 DATE 1820"), "1760 – bur. 1820"),
                (("1 BAPM", "2 DATE ABT 1761", "1 DEAT", "2 DATE 1819"), "bap. c. 1761 – 1819"),
                (("1 BIRT", "2 PLAC Riga", "1 CHR", "2 DATE 1761", "1 DEAT Y"), "bap. 1761"),
                (("1 BIRT Y", "1 CREM", "2 DATE 1890"), "crem. 1890"),
                (("1 CHR", "1 BAPM", "2 DATE 12 FEB 1731/32", "1 DEAT Y"), "bap. 1731/32"),
                ((*born(1760), "1 DEAT Y"), "b. 1760"), (("1 DEAT", "2 DATE 1819"), "d. 1819")):
            with self.subTest(lines=lines):
                self.assertEqual(dates(self.draw(indi("A", "Anna /Kalna/", *lines))), [wanted])
        person = model(self.draw(indi("A", "Anna /Kalna/", *born(1760), "1 DEAT", "2 DATE 1819")))["people"][0]
        self.assertFalse({"baptised", "font", "buried", "rite"} & set(person))

    def test_church_dates_keep_secrets(self):
        """Q1686: no church date for a hidden person, a restricted event, a restricted birth or a grave for later."""
        old = ("1 DEAT Y",)
        for lines in (("1 CHR", f"2 DATE {YOUNG}", "2 PLAC Paslēptuve"), ("1 CHR", "2 DATE 1761", "1 RESN confidential", *old),
                      ("1 CHR", "2 DATE 1761", "1 DEAT N", "1 BAPM", f"2 DATE {YOUNG}")):
            with self.subTest(lines=lines):
                page = self.draw(indi("A", "Zelma /Slepenā/", *lines))
                self.assertEqual(model(page)["people"][0], {"hidden": True, "partial": False})
                for secret in ("Zelma", "Paslēptuve", "1761", str(YOUNG)):
                    self.assertNotIn(secret, words(page))
        for lines in (("1 CHR", "2 DATE 1761", "2 RESN confidential", *old), ("1 BIRT", "2 DATE 1760", "2 RESN privacy", "1 CHR", "2 DATE 1761", *old),
                      ("1 BIRT", "2 RESN privacy", "1 CHR", "2 DATE 1761", *old), ("1 CHR N", "2 DATE 1761", *old),
                      ("1 DEAT Y", "2 RESN confidential", "1 BURI", "2 DATE 1761")):
            with self.subTest(lines=lines):
                self.assertNotRegex(words(self.draw(indi("A", "Anna /Kalna/", *lines))), "176[01]")
        for grave in (("1 BURI reserved", "2 DATE 1999"), ("1 BURI", "2 DATE 1999", "2 NOTE Plot bought for later"), ("1 BURI", "2 DATE 2999")):
            page = self.draw(indi("A", "Anna /Kalna/", *born(1950), *grave), flags=("--show-living",))
            self.assertEqual(dates(page), ["b. 1950"], grave)

    # Q1687

    def order(self, *weddings: tuple[str, ...]) -> tuple[list[int], str]:
        """Draw a man with these marriages. Return the number of each marriage in the order of the file, and the page."""
        wives = [indi(f"W{n}", f"Eva /W{n}/", "1 DEAT Y") for n in range(len(weddings))]
        children = [indi(f"C{n}", f"Jan /C{n}/", "1 DEAT Y", *lines[1:]) for n, lines in enumerate(weddings)]
        families = [fam(f"F{n}", *members("A", f"W{n}", f"C{n}"), *(("1 MARR", f"2 DATE {lines[0]}") if lines[0] else ())) for n, lines in enumerate(weddings)]
        page = self.draw(indi("A", "Pavel /Novak/", "1 DEAT Y"), *wives, *children, *families)
        return [family["numbers"]["0"] for family in model(page)["families"]], page

    def test_marriages_without_dates_get_a_color_and_no_number(self):
        """Q1687: the order of the records in the file is no order of the marriages."""
        found, page = self.order(("",), ("",))
        self.assertEqual((found, digits(page)), ([0, 0], []))
        self.assertEqual(len({family["ink"] for family in model(page)["families"]} - {""}), 2)
        self.assertNotIn("Union order", re.sub(r"<script>.*?</script>", "", page, flags=re.S))

    def test_marriages_get_the_numbers_that_the_dates_decide(self):
        """Q1687: a marriage gets its number if each other one is surely earlier or later."""
        child, birth = ("", "1 CHR", "2 DATE 1862"), ("", "1 BIRT", "2 DATE 1862")
        for weddings, wanted in (
                ((("1874",), ("1864",)), [2, 1]), ((birth, ("1850",)), [2, 1]), ((child, ("1850",)), [0, 0]), ((child, ("1870",)), [1, 2]), ((("1850",), ("",)), [0, 0]), ((("1850",), ("1860",), ("",)), [0, 0, 0]),
                ((("1860",), ("1850",), ("1860",)), [0, 1, 0]), ((("3 MAY 1860",), ("1 APR 1860",)), [2, 1]), ((("3 MAY 1860",), ("1860",)), [0, 0]),
                ((("BEF 1870",), ("1865",)), [0, 0]), ((("BEF 1860",), ("1865",)), [1, 2]), ((("AFT 1870",), ("1865",)), [2, 1]),
                ((("AFT 1860",), ("1865",)), [0, 0]), ((("BET 1860 AND 1870",), ("1865",)), [0, 0])):
            with self.subTest(weddings=weddings):
                found, page = self.order(*weddings)
                self.assertEqual(found, wanted)
                self.assertEqual(sorted(digits(page)), sorted([*(str(n) for n in wanted if n), *("12" if any(wanted) else "")]))

    def limits(self, first: tuple[str, ...], second: str, *child: str) -> list[int]:
        """Return the numbers of two marriages: one with these lines and one child, and one with this wedding date."""
        page = self.draw(*(indi(ref, f"Eva /{ref}/", "1 DEAT Y") for ref in "PAB"), indi("C", "Jan /C/", "1 DEAT Y", *child),
                         fam("F", *members("P", "A", "C"), *first), fam("G", *members("P", "B"), "1 MARR", f"2 DATE {second}"))
        return [family["numbers"]["0"] for family in model(page)["families"]]

    def test_a_late_baptism_does_not_move_a_divorced_marriage(self):
        """Second review: the child was baptised as an adult in 1900, and the divorce of 1860 still comes before the wedding of 1870."""
        baptism, divorce = ("1 BAPM", "2 DATE 1900"), ("1 DIV", "2 DATE 1860")
        self.assertEqual(self.limits(divorce, "1870", *baptism), [1, 2])
        self.assertEqual(self.limits(divorce, "1870"), [1, 2])
        self.assertEqual(self.limits(divorce, "1850"), [0, 0])  # A divorce gives no first day of the marriage.
        self.assertEqual(self.limits((), "1870", *baptism), [0, 0])
        self.assertEqual(self.limits(("1 MARR", "2 DATE AFT 1850", *divorce), "1870"), [1, 2])

    def test_the_end_of_a_range_keeps_its_month_and_day(self):
        """Second review: BET 1 JAN 1860 AND 1 FEB 1860 is over on 1 March 1860."""
        for text, second, wanted in (
                ("BET 1 JAN 1860 AND 1 FEB 1860", "1 MAR 1860", [1, 2]), ("BET 1 JAN 1860 AND 1 FEB 1860", "1 FEB 1860", [0, 0]),
                ("BET 1 JAN 1859 AND FEB 1860", "1 MAR 1860", [1, 2]), ("FROM 01/01/1860 TO 01/02/1860", "1 MAR 1860", [1, 2]),
                ("BET 1 JAN 1859 AND 1860", "1 MAR 1860", [0, 0]), ("BET JAN AND FEB 1860", "1 FEB 1860", [0, 0])):
            with self.subTest(text=text, second=second):
                self.assertEqual(self.limits(("1 MARR", f"2 DATE {text}"), second), wanted)

    def test_a_date_before_a_day_leaves_that_day_out(self):
        """Second review: BEF 1 JAN 1860 ends on 31 December 1859."""
        for text, second, wanted in (("BEF 1 JAN 1860", "1 JAN 1860", [1, 2]), ("BEF 1860", "1 JAN 1860", [1, 2]), ("BEF 2 JAN 1860", "1 JAN 1860", [0, 0]),
                                     ("BEF FEB 1860", "1 FEB 1860", [1, 2]), ("TO 1 JAN 1860", "1 JAN 1860", [0, 0])):
            with self.subTest(text=text, second=second):
                self.assertEqual(self.limits(("1 MARR", f"2 DATE {text}"), second), wanted)

    def test_a_date_after_a_day_or_a_year_leaves_it_out(self):
        """Second look: AFT 1860 starts in 1861 and AFT 1 JAN 1860 on 2 January. FROM, SINCE and 1860+ keep the first year."""
        for text, second, wanted in (
                ("AFT 1860", "1860", [2, 1]), ("AFT 1860", "3 MAY 1860", [2, 1]), ("AFT 1860", "1861", [0, 0]), ("AFT 1 JAN 1860", "1 JAN 1860", [2, 1]),
                ("AFT 1 JAN 1860", "2 JAN 1860", [0, 0]), ("AFT JAN 1860", "31 JAN 1860", [2, 1]), ("AFT JAN 1860", "FEB 1860", [0, 0]), ("AFT DEC 1860", "31 DEC 1860", [2, 1]),
                ("AFT 05/06/1860", "7 MAY 1860", [0, 0]), ("после 1860", "1860", [2, 1]), ("(after 1860)", "1860", [2, 1]),
                ("FROM 1860", "1860", [0, 0]), ("SINCE 1860", "1860", [0, 0]), ("1860+", "1860", [0, 0]), ("NOT BEFORE 1860", "1860", [0, 0])):
            with self.subTest(text=text, second=second):
                self.assertEqual(self.limits(("1 MARR", f"2 DATE {text}"), second), wanted)

    # Q1690

    BIG = [*(indi(f"I{n}", f"Jan /Kalns{n}/", *born(1700 + 25 * n.bit_length())) for n in range(1, 201)),
           *(fam(f"F{n}", *members(f"I{n}", "", *(f"I{c}" for c in (2 * n, 2 * n + 1) if c <= 200))) for n in range(1, 101))]

    def test_small_names_on_paper_give_a_note_with_the_next_step(self):
        """Q1690: a crowded sheet says the size of the names. A small tree is quiet."""
        # The births stay before the privacy limit.
        big = [record.replace("DATE 1900", "DATE 1890") for record in self.BIG]
        self.draw(*big, flags=("--paper", "A3"))
        found = re.search(r"Note: on A3 the names are only (\d\.\d) pt high, too small to read\. Use --paper A\d, or draw a part of the tree with --person @ID@", self.err)
        self.assertTrue(found and float(found[1]) < 5.5, self.err)
        self.assertEqual(self.out.count("\n"), 1)
        self.draw(*big)
        self.assertRegex(self.err, r"Note: the sheet of [\d.]+ × [\d.]+ cm is larger than A0, .*--generations\.\n\Z")
        small = round17.TestFamilyTreeRound17.MARRIAGES
        for flags in ((), ("--paper", "A3"), ("--paper", "A0")):
            self.draw(*small, flags=flags)
            self.assertEqual(self.err, "")

    # Q1695

    def test_people_hidden_for_lack_of_a_date_are_listed_by_line(self):
        """Q1695: the note counts them and gives the lines of the file. An ID can hold a name, so neither the note nor the page has one."""
        page = self.draw(JOSE, indi("ROSA", "Rosa /Lima/"), indi("R2", "Rita /Lima/", "1 BIRT", "2 DATE unknown"), indi("YOUNG", "Jan /Lima/", *born()),
                         indi("SECRET", "Eva /Lima/", "1 RESN confidential"), indi("ALIVE", "Ada /Lima/", "1 _LIVING Y"), indi("NODEATH", "Ivo /Lima/", "1 DEAT N"))
        lines = (self.root / "in.ged").read_text(encoding="utf-8").split("\n")
        rosa, rita = (next(n for n, line in enumerate(lines, 1) if line.startswith(f"0 @{ref}@ INDI")) for ref in ("ROSA", "R2"))
        self.assertIn(f"Note: the file gives no date of birth or death for 2 of 6 hidden people, see lines {rosa}, {rita}. If a source shows", self.err)
        for hidden in ("@", "ROSA", "R2", "YOUNG", "SECRET", "ALIVE", "NODEATH", "Lima", "Rosa"):
            self.assertNotIn(hidden, self.err)
        self.assertNotIn("ROSA", page)
        self.assertIn(" 6 hidden, ", self.out)
        self.draw(*(indi(f"P{n}", "Rosa /Lima/") for n in range(9)))
        self.assertRegex(self.err, r"for 9 of 9 hidden people, see lines (\d+, ){5}\d+ and 3 more\.")
        self.draw(indi("Alice_Example", "Alice /Example/"))
        self.assertRegex(self.err, r"for 1 of 1 hidden people, see line \d+\. If")
        self.assertNotIn("Alice", self.err + self.out)

    def test_no_list_when_each_hidden_person_has_a_recent_birth(self):
        """Q1695: a recent birth is a reason of its own, and a person outside the drawn part is not listed."""
        self.draw(indi("A", "Jan /Lima/", *born()), JOSE.replace("@A@", "@B@"))
        self.assertEqual(self.err, "")
        self.draw(JOSE, indi("B", "Rosa /Lima/"), flags=("--person", "A", "--generations", "1"))
        self.assertEqual(self.err, "")

    # Guides

    def test_the_picture_guide_makes_a_file_to_send(self):
        """Q1689, Q1695, Q1686: the guide gives the PDF command and warns about 1 DEAT Y."""
        text = guide("family-tree-pictures.md")
        for part in ("python3 scripts/build_pdf.py --html family-tree.html", "`build_pdf.py` takes the pages of both helpers", "only if a source shows the death", "bap. 1761 – bur. 1820"):
            self.assertIn(part, text)

    def test_the_online_tree_guide(self):
        """Q1696, Q1697, Q1698, Q1700, Q1701: scope, backup, table, comparison and parents."""
        text = guide("online-tree-updates.md")
        for part in ("Name the tree", "owner, editor or guest", "who can see it", "current terms of the site", "Not checked for this guide", "pictures, stories and comments",
                     "| Time | Profile link | Field | Old value | New value | Source | State |", "before you repeat a row", "check both parents", "remove the relationship and keep the person",
                     "gedcom_check.py AFTER.ged --baseline BEFORE.ged", "removed facts and citations", "sources and facts lost with removed records", "replaced dates", "renumbered the tree", "without that person's consent",
                     "CC BY-SA 4.0", "Upload only with the written permission"):
            self.assertIn(part, text)
        self.assertIn("(online-tree-updates.md)", guide("gedcom-enrichment-workflow.md"))
        for name, anchor in re.findall(r"\]\(([\w-]+\.md)(?:#([\w-]+))?\)", text):
            heads = [re.sub(r"[^\w\- ]", "", line.lstrip("# ").lower()).replace(" ", "-") for line in guide(name).splitlines() if line.startswith("#")]
            self.assertTrue(not anchor or anchor in heads, (name, anchor))

    def test_the_citation_of_an_uploaded_image(self):
        """Q1699: a filled example with the fields of a site."""
        part = guide("research-strategy-and-citations.md").split("### Image on an online tree")[1].split("\n## ")[0]
        for field in ("Title:", "Archive:", "Entry:", "Viewed:", "Transcript:", "Credit:", "folio", "image 19", "accessed", "Attach the source to the fact", "keep the link"):
            self.assertIn(field, part)

    def test_relatives_from_an_interview_wait_in_a_review_list(self):
        """Q019: the speaker, the words and an unclear pronoun stay together."""
        part = guide("gedcom-enrichment-workflow.md").split("### Relatives named by a family member")[1].split("\n## ")[0]
        for text in ("Said by", "Exact words", "Who is meant", "Do not resolve", "by guess"):
            self.assertIn(text, part)

    # Late review of the pull request of round 17

    def test_a_death_that_can_be_ahead_hides_the_person_in_both_pictures(self):
        """On 15 June 2026, 05/07/2026 is a day in May or in July. DEAT Y does not settle it, whatever words stand beside the date."""
        class Day(date):
            @classmethod
            def today(cls):
                return cls(2026, 6, 15)

        source, page = self.root / "late.ged", self.root / "late.html"
        with mock.patch.object(family_tree.datetime, "date", Day):
            for text, shown in (
                    ("05/07/2026", False), ("07/05/2026", False), ("5.7.2026", False), ("5. 7. 2026", False), ("05 07 2026", False), ("(05/07/2026)", False),
                    ("INT 05/07/2026 (card)", False), ("AFT 05/07/2026", False), ("BET 05/07/2026 AND 2027", False), ("AFT 2026-07-05", False),
                    ("05/06/2026", True), ("AFT 05/06/2026", True), ("AFT 2026-05-07", True), ("05/07/2025", True), ("5 MAY 2026", True),
                    ("BET 05/07/2025 AND 05/07/2026", False), ("FROM 5 MAY 2020 TO 5 JUL 2026", False),
                    ("BET 2020 AND 2030", False), ("2020-2030", False), ("BET 05/07/2024 AND 05/07/2025", True), ("BET 1 JAN 2026 AND 1 JUN 2026", True), ("AFT 1990", True),
                    ("05/07/26", False), ("5 JUL 26", False), ("5.7.03", False), ("'26", False), ("05/07/98", True), ("98-07-05", True), ("26 JUL", True), ("26 JUL 98", True),
                    ("1926 (card of 05/07/2026)", True)):
                source.write_text("\n".join(["0 HEAD", "1 GEDC", "2 VERS 5.5.1", "1 CHAR UTF-8", "0 @A@ INDI", "1 NAME Zelma /Kalna/", "1 BIRT",
                                             "2 DATE 1950", "1 DEAT Y", f"2 DATE {text}", "0 TRLR", ""]), encoding="utf-8")
                for script in (family_tree, ancestor_fan):
                    with self.subTest(text=text, script=script.__name__):
                        page.unlink(missing_ok=True)
                        self.run_quietly(script, source, page)
                        self.assertEqual("zelma" in page.read_text(encoding="utf-8").lower(), shown)

    def test_a_death_that_can_be_ahead_hides_nobody_over_the_age_limit(self):
        """Another date over 110 years ago, or another sure death, decides the case."""
        for when in ("BET 2020 AND 2090", "05/07/26"):
            for lines, hidden in ((("1 BIRT", "2 DATE 1850"), False), (("1 BIRT", "2 DATE 1850", "1 CHR", "2 DATE 0000"), False), (("1 OCCU miller", "2 DATE 1880"), False),
                                  (("1 BURI", "2 DATE 1926"), False), (("1 BIRT", f"2 DATE {YOUNG}"), True), ((), True), (("1 BIRT", "2 DATE 1850", "1 _LIVING Y"), False)):
                with self.subTest(when=when, lines=lines):
                    page = self.draw(indi("A", "Zelma /Kalna/", *lines, "1 DEAT Y", f"2 DATE {when}"))
                    self.assertEqual(model(page)["people"][0]["hidden"], hidden)

    def test_a_bought_grave_of_a_dead_person_is_shown_in_both_pictures(self):
        """Second review: the family bought the grave after the burial. Without a sure death, or with a grave that waits, nothing changes."""
        source, page = self.root / "grave.ged", self.root / "grave.html"
        sure, bought = "1 DEAT Y", "Grave purchased by daughter after the burial."
        for death, note, shown in (
                (sure, bought, True), ("1 DEAT\n2 PLAC Riga", bought, True), (sure, "Miejsce wykupione przez córkę", True), (sure, "Grab gekauft 2001", True),
                (sure, "Plot reserved for future burial", False), (sure, "Plot bought and reserved", False), (sure, "Plot bought for later", False),
                (sure, "Pre-purchased plot", False), (sure, "Will be buried here", False), (sure + "\n1 _LIVING Y", bought, False),
                (sure + "\n2 RESN privacy", bought, False), ("1 DEAT N", bought, False), ("1 SEX F", bought, False)):
            source.write_text("\n".join(["0 HEAD", "1 GEDC", "2 VERS 5.5.1", "1 CHAR UTF-8", "0 @A@ INDI", "1 NAME Zelma /Kalna/", "1 BIRT", "2 DATE 1930",
                                         death, "1 BURI", "2 DATE 2 MAY 2000", "2 PLAC Oak Cemetery", f"2 NOTE {note}", "0 TRLR", ""]), encoding="utf-8")
            for script, words_shown in ((family_tree, "bur. 2000"), (ancestor_fan, "Burial: 2000, Oak Cemetery")):
                for flags in ((), ("--show-living",)):
                    with self.subTest(death=death, note=note, script=script.__name__, flags=flags):
                        page.unlink(missing_ok=True)
                        self.run_quietly(script, source, page, *flags)
                        text = page.read_text(encoding="utf-8")
                        self.assertEqual(words_shown in text, shown)
                        if death in ("1 DEAT N", "1 SEX F") and not flags:
                            self.assertNotIn("zelma", text.lower())

    def run_quietly(self, script, source, page, *flags):
        with mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            self.assertFalse(script.main([str(source), "--person", "@A@", "--output", str(page), *flags]))

    def test_the_name_of_the_part_file_fits_in_bytes(self):
        """A Linux disk takes 255 bytes. The part file keeps its 16 random digits, is cut between letters and opens only as a new file."""
        real, seen = Path.open, []

        def opened(path, mode="r", *args, **kwargs):
            seen.append((path.name, mode))
            return real(path, mode, *args, **kwargs)

        for letter, count in (("Ж", 120), ("家", 80), ("😀", 60), ("a", 240)):
            with self.subTest(letter), mock.patch.object(Path, "open", opened):
                target = self.root / (letter * count + ".html")
                self.assertLessEqual(len(target.name.encode()), 255)
                seen.clear()
                family_tree.write_page(target, "page")
                (name, mode), = [entry for entry in seen if entry[0] != target.name]
                self.assertLessEqual(len(name.encode()), 255)
                self.assertRegex(name, rf"\A\.[0-9a-f]{{16}}-{letter}+\Z")
                self.assertEqual(mode, "xb")
                self.assertEqual([p.name for p in self.root.iterdir() if p.name.startswith(".")], [])
                self.assertTrue(target.exists())

    def test_a_date_that_the_picture_shows_many_times_is_read_once(self):
        """The label of a date is kept as text, and the word of the language joins it later, so a second language is right."""
        family_tree.year_parts.cache_clear()
        people = [indi(f"I{n}", "Anna /Kalna/", "1 CHR", "2 DATE ABT 1761", "1 DEAT Y") for n in range(20)]
        self.assertEqual(dates(self.draw(*people)), ["bap. c. 1761"] * 20)
        self.assertEqual(family_tree.year_parts.cache_info().misses, 1)
        texts = family_tree.LANGUAGES["de"]
        self.assertEqual(dates(self.draw(*people, flags=("--lang", "de"))), [f"{texts['bap']} {texts['ABT']} 1761"] * 20)

    def test_the_fan_shows_church_years_and_keeps_the_same_secrets(self):
        """The fan names the baptism and the burial, but never beside a private birth or death, and no grave for later."""
        source, page = self.root / "church.ged", self.root / "church.html"

        def fan(*lines, flags=()):
            source.write_text("\n".join(["0 HEAD", "1 GEDC", "2 VERS 5.5.1", "1 CHAR UTF-8", "0 @A@ INDI", "1 NAME Zelma /Kalna/", *lines, "0 TRLR", ""]), encoding="utf-8")
            page.unlink(missing_ok=True)
            self.run_quietly(ancestor_fan, source, page, *flags)
            return page.read_text(encoding="utf-8")

        text = fan("1 CHR", "2 DATE 1761", "2 PLAC Afife", "1 BURI", "2 DATE 1820")
        self.assertIn("Baptism: 1761, Afife", text)
        self.assertIn("Burial: 1820", text)
        for lines in (("1 BIRT", "2 DATE 1761", "2 RESN confidential", "1 CHR", "2 DATE 1761", "1 DEAT Y"),
                      ("1 CHR N", "2 DATE 1761", "1 DEAT Y"),
                      ("1 DEAT Y", "2 DATE 1761", "2 RESN privacy", "1 BURI", "2 DATE 1761")):
            with self.subTest(lines=lines):
                text = fan(*lines)
                self.assertIn("Zelma", text)
                self.assertNotIn("1761", text)
        self.assertNotIn("1998", fan("1 BIRT", "2 DATE 1950", "1 BURI", "2 DATE 1998", "2 NOTE Plot reserved for future burial", flags=("--show-living",)))

if __name__ == "__main__":
    import unittest

    unittest.main()
