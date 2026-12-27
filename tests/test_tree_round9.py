"""Fictional GEDCOM trees for the ninth review."""
import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import gedcom_check

HOME = "Users"  # Joined below, so no real-looking home path stands in this file.


class TestTreeRound9(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tree.ged"
        self.baseline = self.path.with_name("old.ged")

    @staticmethod
    def tree(body: str, version: str = "5.5.1") -> str:
        return f"0 HEAD\n1 GEDC\n2 VERS {version}\n{body}\n0 TRLR\n"

    def run_main(self, *args: str, code: int = 0) -> dict:
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gedcom_check.main([str(self.path), *args, "--json"]), code, out.getvalue())
        with redirect_stdout(io.StringIO()) as text:
            self.assertEqual(gedcom_check.main([str(self.path), *args]), code)
        self.text = text.getvalue()
        return json.loads(out.getvalue())

    def review(self, body: str, *, old: str | None = None, version: str = "5.5.1", code: int = 0, args=()) -> dict:
        """The first line of body is line 4 of the file."""
        self.path.write_text(self.tree(body, version), encoding="utf-8", newline="")
        if old is None:
            return self.run_main(*args, code=code)
        self.baseline.write_text(self.tree(old, version), encoding="utf-8", newline="")
        return self.run_main("--baseline", str(self.baseline), *args, code=code)

    def compare(self, old: str, new: str, **options) -> dict:
        return self.review(new, old=old, **options)["diff"]

    def removed(self, old: str, new: str, **options) -> list[str]:
        return self.compare(old, new, **options)["removed_facts"]

    # Comparison

    def test_a_new_child_link_without_a_citation_is_newly_uncited(self):
        """Q815"""
        source = "\n0 @S1@ SOUR\n1 TITL Register"
        old = f"0 @I1@ INDI\n1 SEX F\n0 @F1@ FAM{source}"
        linked = f"0 @I1@ INDI\n1 SEX F\n1 FAMC @F1@\n0 @F1@ FAM\n1 CHIL @I1@{source}"
        found = self.compare(old, linked)["new_uncited"]
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].startswith("line 6: @I1@ FAMC @F1@"), found)
        cited = linked.replace("CHIL @I1@", "CHIL @I1@\n1 SOUR @S1@")
        self.assertEqual(self.compare(old, cited)["new_uncited"], [])
        shifted = "0 @N1@ NOTE Shared\n" + linked
        self.assertEqual(self.compare(linked, shifted)["new_uncited"], [])
        self.assertEqual(self.compare(linked, old)["new_uncited"], [])
        beside = self.compare(old, linked.replace("1 SEX F", "1 SEX F\n1 OCCU Miller"))["new_uncited"]
        self.assertEqual(len(beside), 2, beside)

    def test_lost_media_links(self):
        """Q822"""
        media = "\n0 @M1@ OBJE\n1 FILE a.jpg\n0 @M2@ OBJE\n1 FILE b.jpg"
        old = "0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n2 OBJE @M1@\n1 OBJE @M2@" + media
        self.assertEqual(self.removed(old, old.replace("\n1 OBJE @M2@", "")), ["@I1@: OBJE @M2@ (baseline line 8)"])
        self.assertEqual(self.removed(old, old.replace("\n2 OBJE @M1@", "")), ["@I1@: BIRT OBJE @M1@ (baseline line 7)"])
        self.assertEqual(len(self.removed(old, old.replace("\n2 OBJE @M1@", "").replace("\n1 OBJE @M2@", ""))), 2)
        # A new picture must not hide the lost one.
        swapped = old.replace("1 OBJE @M2@", "1 OBJE @M3@") + "\n0 @M3@ OBJE\n1 FILE c.jpg"
        self.assertEqual(self.removed(old, swapped), ["@I1@: OBJE @M2@ (baseline line 8)"])
        cited = "0 @I1@ INDI\n1 BIRT\n2 SOUR @S1@\n3 OBJE @M1@\n0 @S1@ SOUR\n1 TITL Book" + media
        self.assertEqual(self.removed(cited, cited.replace("\n3 OBJE @M1@", "")),
                         ["@I1@: BIRT citation @S1@ OBJE @M1@ (baseline line 7)"])
        inline = "0 @I1@ INDI\n1 OBJE\n2 FILE C:\\photos\\Zdjęcie.jpg\n2 FORM jpg"
        self.assertEqual(self.removed(inline, "0 @I1@ INDI"), ["@I1@: OBJE (baseline line 5)"])

    def test_media_links_that_only_moved_to_another_form_stay_quiet(self):
        """Q822"""
        inline = "0 @I1@ INDI\n1 OBJE\n2 FILE C:\\photos\\Zdjęcie.jpg\n2 FORM jpg"
        for old, new in (
            (inline, inline.replace("C:\\photos\\", "media/")),
            (inline, inline.replace("Zdjęcie", "Фото")),
            (inline, inline + "\n2 TITL Hochzeit"),
            ("0 @I1@ INDI\n1 OBJE @M1@\n1 BIRT\n2 DATE 1850\n0 @M1@ OBJE\n1 FILE a.jpg",
             "0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n2 OBJE @M1@\n0 @M1@ OBJE\n1 FILE a.jpg"),
            (inline, "0 @I1@ INDI\n1 OBJE @M9@\n0 @M9@ OBJE\n1 FILE media/Zdjęcie.jpg"),
            ("0 @I1@ INDI\n1 OBJE @M1@\n1 OBJE @M2@\n0 @M1@ OBJE\n1 FILE a.jpg\n0 @M2@ OBJE\n1 FILE b.jpg",
             "0 @I1@ INDI\n1 OBJE @O2@\n1 OBJE @O1@\n0 @O1@ OBJE\n1 FILE x/a.jpg\n0 @O2@ OBJE\n1 FILE x/b.jpg"),
        ):
            with self.subTest(new=new):
                self.assertEqual(self.removed(old, new), [])

    citation = ("0 @I1@ INDI\n1 BIRT\n2 SOUR @S1@\n3 PAGE 5\n3 QUAY 3\n3 DATA\n4 TEXT Jan, son of Piotr\n3 NOTE Probable, claim C-1"
                "\n0 @S1@ SOUR\n1 TITL Register")

    def test_details_lost_from_a_kept_citation(self):
        """Q816"""
        for gone, item in (("\n3 QUAY 3", "QUAY (baseline line 8)"), ("\n3 DATA\n4 TEXT Jan, son of Piotr", "TEXT (baseline line 10)"),
                           ("\n3 NOTE Probable, claim C-1", "NOTE (baseline line 11)")):
            with self.subTest(gone=gone):
                self.assertEqual(self.removed(self.citation, self.citation.replace(gone, "")), [f"@I1@: BIRT citation @S1@ {item}"])
                self.assertNotIn("Piotr", self.text)
        both = self.citation.replace("\n3 QUAY 3", "").replace("\n3 NOTE Probable, claim C-1", "")
        self.assertEqual(len(self.removed(self.citation, both)), 2)
        two = self.citation.replace("\n0 @S1@", "\n2 SOUR @S1@\n3 PAGE 9\n0 @S1@", 1)
        moved = two.replace("\n3 NOTE Probable, claim C-1", "").replace("3 PAGE 9", "3 PAGE 9\n3 NOTE New remark")
        self.assertEqual(self.removed(two, moved), ["@I1@: BIRT citation @S1@ NOTE (baseline line 11)"])

    def test_edited_citation_details_stay_quiet(self):
        """Q816"""
        for before, after in (("QUAY 3", "QUAY 2"), ("Jan, son of Piotr", "Ян, син Петра"), ("Probable", "Proven"),
                              ("3 DATA\n4 TEXT", "3 TEXT"), ("3 NOTE Probable, claim C-1", "3 SNOTE @N1@"),
                              ("3 PAGE 5\n3 QUAY 3", "3 QUAY 3\n3 PAGE 5"), ("3 QUAY 3", "3 QUAY 3\n3 DATA\n4 DATE 1900")):
            with self.subTest(after=after):
                shared = "\n0 @N1@ SNOTE Probable"
                self.assertEqual(self.removed(self.citation + shared, self.citation.replace(before, after) + shared, version="7.0"), [])
        self.assertEqual(self.removed(self.citation, self.citation.replace(
            "\n2 SOUR @S1@\n3 PAGE 5\n3 QUAY 3\n3 DATA\n4 TEXT Jan, son of Piotr\n3 NOTE Probable, claim C-1", "")),
            ["@I1@: BIRT citation @S1@"])

    def test_replaced_dates_are_listed(self):
        """Q821"""
        body = "0 @I1@ INDI\n1 BIRT\n2 DATE {}\n1 DEAT\n2 DATE {}\n0 @F1@ FAM\n1 MARR\n2 DATE {}"
        old = body.format("3 MAY 1850", "1900", "1875")
        found = self.compare(old, body.format("5 MAR 1850", "1900", "1875"))
        self.assertEqual(len(found["changed_dates"]), 1, found)
        for part in ("@I1@: BIRT", "3 MAY 1850", "5 MAR 1850", "baseline line 6", "current line 6"):
            self.assertIn(part, found["changed_dates"][0])
        self.assertEqual(found["removed_facts"], [])
        self.assertIn("Replaced birth, baptism, marriage, death and burial dates: 1", self.text)
        self.assertEqual([item.split(" DATE")[0] for item in self.compare(old, body.format("1851", "1901", "1876"))["changed_dates"]],
                         ["@F1@: MARR", "@I1@: BIRT", "@I1@: DEAT"])
        for first, second in (("3 MAY 1850", "3 may  1850"), ("3 MAY 1850", "03 MAY 1850"), ("3 MAY 1850", "@#DGREGORIAN@ 3 MAY 1850"),
                              ("@#DJULIAN@ 3 MAY 1850", "JULIAN 3 MAY 1850"), ("about 1850", "ABT 1850"), ("około 1850", "ABT 1850"),
                              ("um 1850", "ABT 1850"), ("до 1850", "BEF 1850"), ("1850", "")):
            with self.subTest(second=second):
                self.assertEqual(self.compare(body.format(first, "1900", "1875"), body.format(second, "1900", "1875"))["changed_dates"], [])
        added = old.replace("1 DEAT", "1 BIRT\n2 DATE 1875\n1 DEAT")
        self.assertEqual(self.compare(old, added)["changed_dates"], [])
        secret = body.format("(https://example.org/?token=abc123def)", "1900", "1875")
        self.assertNotIn("abc123def", str(self.compare(old, secret)["changed_dates"]))
        for private in ("(Contact ada@example.invalid for the date)", "1850 (tel. 0151 234 567)", "0151 234 567", "Ada Roe 1850"):
            with self.subTest(private=private):
                found = self.compare(body.format(private, "1900", "1875"), old)["changed_dates"]
                self.assertEqual(len(found), 1)
                self.assertNotIn(private, found[0] + self.text)
                self.assertIn("a text (baseline line 6) is now 3 MAY 1850 (current line 6)", found[0])
        for shown in ("BET 1 JAN 1850 AND MAR 1851", "@#DJULIAN@ 3 MAY 1850", "FROM 1850 TO 1860", "ABT 1850/51", "JULIAN 144 BCE", "15 marca 1851"):
            self.assertIn(f"BIRT DATE {shown} ", self.compare(body.format(shown, "1900", "1875"), old)["changed_dates"][0])

    def test_an_emptied_fact_is_lost(self):
        """Q824"""
        old = "0 @I1@ INDI\n1 OCCU Miller\n2 DATE 1850\n1 OCCU Smith\n2 DATE 1860"
        self.assertEqual(self.removed(old, old.replace("OCCU Miller", "OCCU")), ["@I1@: OCCU text (baseline line 5)"])
        self.assertNotIn("Miller", self.text)
        # A new job must not hide the emptied one.
        self.assertEqual(self.removed(old, old.replace("OCCU Miller", "OCCU") + "\n1 OCCU Baker\n2 DATE 1870"),
                         ["@I1@: OCCU text (baseline line 5)"])
        self.assertEqual(len(self.removed(old, old.replace("OCCU Miller", "OCCU").replace("OCCU Smith", "OCCU"))), 2)
        for before, after in (("Miller", "Müller"), ("Miller", "Młynarz"), ("Miller", "Мельник"), ("Miller", "Мірошник"),
                              ("OCCU Miller", "OCCU\n2 TYPE Miller"), ("1 OCCU Miller", "1 OCCU Mil\n2 CONC ler")):
            with self.subTest(after=after):
                self.assertEqual(self.removed(old, old.replace(before, after)), [])
        self.assertEqual(self.removed("0 @I1@ INDI\n1 DEAT Y\n2 DATE 1900", "0 @I1@ INDI\n1 DEAT\n2 DATE 1900"), [])
        self.assertEqual(self.removed(old, "0 @I1@ INDI\n1 OCCU Smith\n2 DATE 1860\n1 OCCU Miller\n2 DATE 1850"), [])

    def test_a_name_edit_does_not_renew_old_uncited_events(self):
        """Q826"""
        old = "0 @I1@ INDI\n1 NAME Jan /Mill/\n1 BIRT\n2 DATE 1850\n1 DEAT\n2 DATE 1900\n1 OCCU Miller\n1 RESI\n2 DATE 1880"
        self.assertEqual(self.compare(old, old.replace("/Mill/", "/Mills/"))["new_uncited"], ["@I1@ Jan Mills: NAME Jan /Mills/"])
        both = self.compare(old, old.replace("/Mill/", "/Mills/") + "\n1 CENS\n2 DATE 1890")["new_uncited"]
        self.assertEqual(both, ["@I1@ Jan Mills: CENS 1890", "@I1@ Jan Mills: NAME Jan /Mills/"])
        self.assertEqual(self.compare(old, old.replace("1880", "1881"))["new_uncited"], ["@I1@ Jan Mill: RESI 1881"])

    def test_a_note_cut_short(self):
        """Q823"""
        text = "Emigrated twice. " * 11
        old = (f"0 @I1@ INDI\n1 NOTE {text}\n2 CONC {text}\n2 CONT Then back\n1 BIRT\n2 NOTE @N1@\n0 @N1@ NOTE First\n1 CONT Second\n1 CONT Third"
               "\n0 @S1@ SOUR\n1 TITL Book\n1 TEXT Row one\n2 CONT Row two")
        for new, item in ((old.replace(f"\n2 CONC {text}\n2 CONT Then back", ""), "@I1@: NOTE cut short (baseline line 5"),
                          (old.replace("\n1 CONT Second\n1 CONT Third", ""), "@N1@: NOTE cut short (baseline line 10"),
                          (old.replace("NOTE First\n1 CONT Second\n1 CONT Third", "NOTE"), "@N1@: NOTE cut short (baseline line 10"),
                          (old.replace("\n2 CONT Row two", ""), "@S1@: TEXT cut short (baseline line 15")):
            with self.subTest(item=item):
                found = self.removed(old, new)
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith(item), found)
                self.assertNotIn("Emigrated", self.text)
        for before, after in (("Then back", "Then home"), ("Row two", "Row three"), ("First", "Pierwszy"), ("Third", "Third\n1 CONT Fourth"),
                              ("1 NOTE Emi", "1 NOTE Он эми"), ("twice. \n", "twice.\n")):
            with self.subTest(after=after):
                self.assertEqual(self.removed(old, old.replace(before, after)), [])
        two = "0 @I1@ INDI\n1 NOTE One two three\n1 NOTE Vier fünf\n1 NOTE Сім"
        self.assertEqual(len(self.removed(two, "0 @I1@ INDI\n1 NOTE One two\n1 NOTE Сім")), 2)
        cited = self.citation.replace("3 NOTE Probable, claim C-1", "3 NOTE Probable")
        self.assertEqual(self.removed(self.citation, cited),
                         ["@I1@: BIRT citation @S1@ NOTE cut short (baseline line 11, current line 11)"])
        event = "0 @I1@ INDI\n1 BIRT\n2 NOTE One two three\n1 DEAT\n2 NOTE One"
        self.assertEqual(self.removed(event, event.replace(" two three", "")), ["@I1@: BIRT NOTE cut short (baseline line 6, current line 6)"])

    def test_many_edited_notes_stay_fast(self):
        """Q823"""
        old = "0 @I1@ INDI\n" + "\n".join(f"1 NOTE old {n} remark" for n in range(6000))
        start = time.process_time()
        self.assertEqual(self.removed(old, old.replace("old", "new")), [])
        self.assertLess(time.process_time() - start, 6)

    def test_parts_lost_from_a_kept_fact(self):
        """Q825"""
        parts = (("NAME Zofia /Mill/", "NICK Zosia"), ("NAME Zofia /Mill/", "TYPE married"), ("EVEN", "TYPE Military"),
                 ("RESI", "ADDR 12 Mill St"), ("MARR", "AGNC Mill Court"), ("NAME Иван /Мельник/", "ROMN Ivan /Melnik/"),
                 ("NAME 明 /王/", "FONE Ming /Wang/"), ("NAME Иван /Мельник/", "TRAN Ivan /Melnik/"))
        for fact, part in parts:
            with self.subTest(part=part):
                record = "0 @F1@ FAM" if fact == "MARR" else "0 @I1@ INDI"
                old = f"{record}\n1 {fact}\n2 {part}\n2 NOTE kept"
                xref, tag = record.split()[1], fact.split()[0]
                self.assertEqual(self.removed(old, old.replace(f"\n2 {part}", "")), [f"{xref}: {tag} {part.split()[0]} (baseline line 6)"])
                self.assertEqual(self.removed(old, old.replace(f"2 {part}", f"2 {part.split()[0]} Inne")), [])
        homes = "0 @I1@ INDI\n1 RESI\n2 DATE 1900\n2 ADDR\n3 ADR1 12 Mill St\n3 CITY Mill\n1 RESI\n2 DATE 1910"
        self.assertEqual(self.removed(homes, homes.replace("2 ADDR\n3 ADR1 12 Mill St\n3 CITY Mill\n", "") + "\n2 ADDR Neue Str. 1"),
                         ["@I1@: RESI ADDR (baseline line 7)"])
        # Edited dates and a new order still leave each detail in place.
        jobs = "0 @I1@ INDI\n1 RESI\n2 DATE 1850\n2 ADDR Mill St\n1 RESI\n2 DATE 1860"
        self.assertEqual(self.removed(jobs, jobs.replace("1860", "1861").replace("1850", "1860")), [])
        plain = "0 @I1@ INDI\n1 EVEN\n2 TYPE A\n1 EVEN\n2 NOTE x"
        self.assertEqual(self.removed(plain, "0 @I1@ INDI\n1 EVEN\n2 NOTE y\n1 EVEN\n2 TYPE B"), [])
        self.assertEqual(self.removed(plain, "0 @I1@ INDI\n1 EVEN\n2 NOTE y\n1 EVEN\n2 PLAC B"), ["@I1@: EVEN TYPE"])
        for old, new in (("1 RESI\n2 ADDR 12 Mill St", "1 RESI\n2 PLAC 12 Mill St, Mill"),
                         ("1 RESI\n2 ADDR 12 Mill St", "1 RESI\n2 ADDR\n3 ADR1 12 Mill St"),
                         ("1 NAME Zofia /Mill/\n2 NICK Zosia", "1 NAME Zofia \"Zosia\" /Mill/"),
                         ("1 NAME Иван /Мельник/\n2 ROMN Ivan", "1 NAME Иван /Мельник/\n2 TRAN Ivan"),
                         ("1 NAME Zofia /Mill/\n2 TYPE birth", "1 NAME Zofia /Mill/")):
            with self.subTest(new=new):
                self.assertEqual(self.removed(f"0 @I1@ INDI\n{old}", f"0 @I1@ INDI\n{new}"), [])

    def test_a_changed_version_or_character_set(self):
        """Q608"""
        def header(version, char):
            return f"0 HEAD\n1 GEDC\n2 VERS {version}\n{char}0 @I@ INDI\n1 SEX F\n0 TRLR\n"
        def changes(old, new):
            self.baseline.write_text(header(*old), encoding="utf-8")
            self.path.write_text(header(*new), encoding="utf-8")
            return self.run_main("--baseline", str(self.baseline))["diff"]["header_changes"]
        utf = "1 CHAR UTF-8\n"
        found = changes(("5.5.1", utf), ("7.0", ""))
        self.assertEqual(len(found), 1, found)
        self.assertIn("5.5.1", found[0])
        self.assertIn("7.0", found[0])
        self.assertIn(found[0], self.text)
        self.assertEqual(len(changes(("5.5.1", "1 CHAR ANSEL\n"), ("5.5.1", utf))), 1)
        self.assertEqual(len(changes(("5.5", "1 CHAR ANSEL\n"), ("5.5.1", utf))), 2)
        for old, new in ((("5.5.1", utf), ("5.5.1", utf)), (("5.5.1", utf), ("5.5.1", "1 CHAR utf-8\n")), (("5.5.1", utf), ("5.5.1", "1 CHAR UTF8\n"))):
            self.assertEqual(changes(old, new), [])

    def test_sources_that_vanished_with_a_removed_person(self):
        """Q712"""
        source = "\n0 @S1@ SOUR\n1 TITL One\n0 @S2@ SOUR\n1 TITL Two"
        kept = "0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n2 SOUR @S1@\n3 PAGE f. 1"
        gone = "\n0 @I2@ INDI\n1 NAME A /Roe/\n2 SOUR @S1@\n3 PAGE f. 1\n1 BIRT\n2 DATE 1850\n2 SOUR @S2@\n3 PAGE f. 3"
        found = self.compare(kept + gone + source, kept + source)
        self.assertEqual(found["lost_sources"], ["@I2@: BIRT citation @S2@ (baseline line 15)"])
        self.assertIn("Sources lost with removed records: 1", self.text)
        merged = kept + "\n2 SOUR @S2@\n3 PAGE  F. 3" + source
        self.assertEqual(self.compare(kept + gone + source, merged)["lost_sources"], [])
        # The same source with another page does not hold the lost one.
        other = kept + "\n2 SOUR @S2@\n3 PAGE f. 4" + source
        self.assertEqual(len(self.compare(kept + gone + source, other)["lost_sources"]), 1)
        nested = "\n0 @F2@ FAM\n1 MARR\n2 DATE 1870\n2 NOTE x\n3 SOUR @S2@\n1 SOUR Private words"
        found = self.compare(kept + nested + source, kept + source)["lost_sources"]
        self.assertEqual(found, ["@F2@: MARR citation @S2@ (baseline line 13)", "@F2@: record citation in plain text (baseline line 14)"])
        self.assertNotIn("Private", self.text)
        for old, new in ((kept + source, kept + source), (kept + source, kept + gone + source), (kept + "\n0 @I2@ INDI\n1 SEX F" + source, kept + source)):
            self.assertEqual(self.compare(old, new)["lost_sources"], [])

    def test_change_stamps_are_no_change(self):
        """Q716"""
        old = "0 @I1@ INDI\n1 SEX F\n1 CHAN\n2 DATE 1 JAN 2020\n3 TIME 10:00\n0 @I2@ INDI\n1 SEX M"
        stamped = old.replace("1 JAN 2020", "1 DEC 2025")
        found = self.compare(old, stamped)
        self.assertEqual((found["changed"], found["restamped"]), ([], ["@I1@ INDI (no name)"]))
        self.assertIn("Records with only a new change date: 1", self.text)
        self.assertEqual(self.compare(old, old + "\n1 CHAN\n2 DATE 1 JAN 2020")["restamped"], ["@I2@ INDI (no name)"])
        found = self.compare(old, stamped.replace("1 SEX F", "1 SEX U"))
        self.assertEqual((found["changed"], found["restamped"]), (["@I1@ INDI (no name)"], []))
        self.assertEqual(self.compare(old, old)["restamped"], [])
        noted = old.replace("3 TIME 10:00", "3 TIME 10:00\n2 NOTE Checked against the register.")
        for first, second in ((noted, old), (old, noted), (noted, noted.replace("Checked", "Not checked"))):
            found = self.compare(first, second)
            self.assertEqual((found["changed"], found["restamped"]), (["@I1@ INDI (no name)"], []))
        self.assertEqual(self.compare(noted, noted.replace("1 JAN 2020", "1 DEC 2025"))["restamped"], ["@I1@ INDI (no name)"])
        self.assertEqual(self.compare(old, old.replace("1 SEX M", "1 BIRT\n2 DATE 1900"))["restamped"], [])

    def test_a_renumbered_tree(self):
        """Q717"""
        people = [("1", "Ada /Roe/"), ("2", "Jan /Młyn/"), ("3", "Иван /Мельник/")]
        def body(prefix, names=people):
            return "\n".join(f"0 @I{prefix}{n}@ INDI\n1 NAME {name}\n2 SOUR Book" for n, name in names)
        found = self.compare(body(""), body("50"))
        self.assertEqual(len(found["comparison_limits"]), 1, found)
        self.assertIn("3 names", found["comparison_limits"][0])
        self.assertIn("renumbered", found["comparison_limits"][0])
        other = [("1", "Eva /Holt/"), ("2", "Unknown /Unknown/")]
        for old, new in ((body(""), body("")), (body(""), body("", people[:2])), (body(""), body("50", other)),
                         (body("", other[1:]), body("50", other[1:])), (body(""), body("", people[:1]) + "\n" + body("50", people[1:])), ("0 @N@ NOTE x", body("50"))):
            with self.subTest(new=new):
                self.assertEqual(self.compare(old, new)["comparison_limits"], [])

    # Review

    @staticmethod
    def family(father="1800", child="1 MAR 1808", mother="", link="", chil="", extra=""):
        wife = f"\n0 @M@ INDI\n1 SEX F\n1 BIRT\n2 DATE {mother}\n1 FAMS @F@" if mother else ""
        return (f"0 @P@ INDI\n1 SEX M\n1 BIRT\n2 DATE {father}\n1 FAMS @F@\n0 @C@ INDI\n1 BIRT\n2 DATE {child}\n1 FAMC @F@{link}{extra}\n"
                f"0 @F@ FAM\n1 HUSB @P@\n1 CHIL @C@{chil}{chr(10) + '1 WIFE @M@' if mother else ''}{wife}")

    def ages(self, *args, **options) -> list[str]:
        return self.review(self.family(*args, **options))["parent_age_review"]

    def test_implausible_age_of_a_parent(self):
        """Q801"""
        found = self.ages("1 JAN 1800")
        self.assertEqual(len(found), 1, found)
        for part in ("@C@", "parent @P@", "under 14", "BIRT line 11", "@P@ BIRT line 7", "Review"):
            self.assertIn(part, found[0])
        found = self.ages("1800", "1880", "1820")
        self.assertEqual(len(found), 2, found)
        self.assertIn("over 75", found[0])
        self.assertIn("over 55", found[1])
        for father, child, mother in (
            ("1800", "1814", ""), ("1 JAN 1800", "1 JAN 1814", ""), ("1800", "1876", ""), ("1 JUN 1800", "1 MAR 1876", ""),
            ("1800", "1850", "1795"), ("1800", "1850", "ABT 1840"), ("ABT 1800", "1808", ""), ("1800", "BET 1808 AND 1815", ""),
            ("BEF 1800", "1880", ""), ("@#DJULIAN@ 1800", "1808", ""), ("1800", "", ""),
        ):
            with self.subTest(father=father, child=child, mother=mother):
                self.assertEqual(self.ages(father, child, mother), [])

    def test_ties_other_than_birth_have_no_age_limits(self):
        """Q801"""
        for link in ("\n2 PEDI adopted", "\n2 PEDI foster", "\n2 STAT disproven", "\n2 NOTE Stepchild of the husband", "\n2 NOTE pasierb męża",
                     "\n2 NOTE Stiefsohn", "\n2 NOTE пасынок", "\n2 NOTE пасинок", "\n2 NOTE przysposobiony", "\n2 _FREL Step", "\n2 NOTE @N@"):
            with self.subTest(link=link):
                shared = "\n0 @N@ NOTE Adopted in 1812" if "@N@" in link else ""
                self.assertEqual(self.review(self.family(link=link) + shared)["parent_age_review"], [])
        for extra in ("\n1 ADOP Y", "\n1 ADOP\n2 FAMC @F@", "\n1 EVEN\n2 TYPE Adoption"):
            self.assertEqual(self.ages(extra=extra), [])
        self.assertEqual(self.ages(chil="\n2 _FREL Adopted"), [])
        self.assertEqual(self.ages(chil="\n2 NOTE stepson"), [])
        self.assertEqual(len(self.ages(link="\n2 PEDI birth")), 1)
        self.assertEqual(len(self.ages(link="\n2 NOTE Baptism act 12")), 1)
        # Two parents of one sex cannot both be the birth parents.
        self.assertEqual(self.review(self.family("1800", "1880", "1820").replace("SEX F", "SEX M"))["parent_age_review"], [])

    def test_born_before_a_parent_is_reported_once(self):
        """Q801"""
        self.assertEqual(self.ages("1800", "1790"), [])
        self.assertEqual(len(self.run_main()["chronology_warnings"]), 1)
        old, new = self.family(child="1830"), self.family()
        self.assertEqual(len(self.compare(old, new)["new_parent_age_review"]), 1)
        self.assertEqual(self.compare(new, "0 @N@ NOTE x\n" + new)["new_parent_age_review"], [])

    def test_facts_cited_only_to_another_tree(self):
        """Q812"""
        def cited(title, second="", tail=""):
            return (f"0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n2 SOUR @S2@{second}\n0 @S2@ SOUR\n1 TITL {title}{tail}\n0 @S1@ SOUR\n1 TITL Register")
        for title in ("Ancestry Family Trees", "Public Member Trees", "ancestry.com. Public Member Trees", "MyHeritage Family Trees",
                      "FamilySearch Family Tree", "OneWorldTree", "WikiTree", "GEDCOM import 3 May 2010", "Import from GEDCOM", "roe_family.ged",
                      "Geneanet Community Trees Index", "World Family Tree Vol. 3", "Öffentliche Mitglieder-Stammbäume"):
            with self.subTest(title=title):
                report = self.review(cited(title))
                self.assertEqual(report["tree_only_facts"], [f"line 5: @I1@ BIRT cites only another family tree (@S2@)."])
                self.assertEqual(report["uncited_assertions"], [])
                self.assertEqual(self.review(cited(title, "\n2 SOUR @S1@"))["tree_only_facts"], [])
        self.assertIn("Facts cited only to another family tree: 0", self.text)
        found = self.review(cited("Ancestry", tail="\n1 PUBL Original data: Family Tree files submitted by Ancestry members."))
        self.assertEqual(len(found["tree_only_facts"]), 1)
        self.assertEqual(len(self.review("0 @I1@ INDI\n1 BIRT\n2 SOUR Ancestry Family Trees\n1 DEAT\n2 SOUR WikiTree")["tree_only_facts"]), 2)
        for title in ("Trees of Testford", "Family Trees of the Roe Clan", "Drzewa genealogiczne szlachty polskiej", "Родословное древо Мельников",
                      "Родовід Мельників", "Stammbaum der Familie Müller", "Ancestry.com. Poland, Church Books, 1600-1900", "Ancestry and Trees of Kent",
                      "FamilySearch, Poland Lublin baptisms", "Geneanet: Family tree of the Counts Roe (book, 1890)", "Importers of Testford, 1880",
                      "The Family Tree Inn, licence book", "Register of members"):
            with self.subTest(title=title):
                self.assertEqual(self.review(cited(title))["tree_only_facts"], [])
        inline = "0 @I1@ INDI\n1 BIRT\n2 SOUR Baptism register of Testford, found through Ancestry Family Trees"
        self.assertEqual(self.review(inline)["tree_only_facts"], [])

    def test_email_addresses_inside_notes(self):
        """Q828"""
        body = ("0 @I1@ INDI\n1 NOTE Cousin Anna, anna.roe@@example.org, tel. later\n1 NOTE First\n2 CONT Kuzyn: jan.m@example.com.pl.\n2 CONT End"
                "\n1 NOTE Write to eva@exam\n2 CONC ple.org\n0 @N1@ NOTE пишите: ivan@example.org\n0 @S1@ SOUR\n1 TITL Book\n1 TEXT ask ed@@example.org")
        found = self.review(body)["contact_details"]
        self.assertEqual([f.split(".")[0] for f in found],
                         ["line 5: @I1@ NOTE", "line 7: @I1@ NOTE", "line 9: @I1@ NOTE", "line 11: @N1@ NOTE", "line 14: @S1@ TEXT"])
        listed = self.text.split("Contact details")[1].split("\n\n")[0]
        for secret in ("anna", "example", "jan.m"):
            self.assertNotIn(secret, str(found) + listed)
        for note in ("He owned 3 mills", "See @I1@.", "2 funty@@3 grosze", "Sold 10 @@ 2.50", "Handle @@anna on the site", "https://example.com/@anna.roe",
                     "Akt 12@@1880", "Метрика 5, арк. 3", "Brief vom 3. Mai", "user@@localhost", "Матеріали: ф. 5@@оп. 2"):
            with self.subTest(note=note):
                self.assertEqual(self.review(f"0 @I1@ INDI\n1 NOTE {note}")["contact_details"], [])
        quiet = "0 @R1@ REPO\n1 NAME Archive\n1 NOTE Orders: desk@@example.org"
        self.assertEqual(self.review(quiet)["contact_details"], [])
        self.path.write_text("0 HEAD\n1 NOTE help@@example.org\n1 GEDC\n2 VERS 5.5.1\n0 TRLR\n", encoding="utf-8")
        self.assertEqual(self.run_main()["contact_details"], [])

    def test_long_text_stays_fast(self):
        """Q801, Q806, Q812, Q813 and Q828"""
        patterns = [getattr(gedcom_check, name) for name in ("EMAIL_RE", "FULL_PATH_RE", "TREE_SOURCE_RE", "TREE_FILES_RE", "AGE_RE", "OTHER_TIE_RE")]
        for unit in ("a", "a.", "a@", "a-", "1", " ", "1 ", "import ", "family ", "ancestry ", "member ", "/", "gedcom ", "public "):
            for pattern in patterns:
                with self.subTest(unit=unit, pattern=pattern.pattern[:30]):
                    text = (unit * 20000)[:20000]
                    start = time.process_time()
                    for sample in (text, "x@" + text):
                        pattern.search(sample)
                        pattern.fullmatch(sample)
                    self.assertLess(time.process_time() - start, 1)

    def test_media_paths_that_show_a_user_name(self):
        """Q806"""
        paths = (f"C:\\{HOME}\\Testuser\\Pictures\\john.jpg", f"/{HOME}/testuser/x.jpg", "/home/testuser/x.jpg", f"file:///{HOME}/testuser/x.jpg",
                 f"file:///C:/{HOME}/testuser/x.jpg", "D:/scans/x.jpg")
        for path in paths:
            with self.subTest(path=path):
                found = self.review(f"0 @I1@ INDI\n1 OBJE\n2 FILE {path}\n2 FORM jpg")
                self.assertEqual(len(found["full_file_paths"]), 1)
                self.assertTrue(found["full_file_paths"][0].startswith("line 6: @I1@ FILE"))
                self.assertIn("relative path", found["full_file_paths"][0])
                self.assertNotIn("estuser", self.text)
                self.assertEqual(found["contact_details"], [])
        for path in ("photos/john.jpg", "john.jpg", "./media/x.jpg", "../home/x.jpg", "home/x.jpg", "https://example.org/home/x.jpg", "zdjęcia\\ślub.jpg",
                     "фото/дом.jpg", "Users/x.jpg", "http://example.org/Users/x.jpg", ""):
            with self.subTest(path=path):
                self.assertEqual(self.review(f"0 @I1@ INDI\n1 OBJE\n2 FILE {path}\n2 FORM jpg")["full_file_paths"], [])
        both = self.review(f"0 @I1@ INDI\n1 OBJE\n2 FILE {paths[0]}\n1 PHON 555-0100\n0 @M1@ OBJE\n1 FILE {paths[2]}")
        self.assertEqual((len(both["full_file_paths"]), len(both["contact_details"])), (2, 1))

    def death_age(self, age, birth="1 JAN 1800", death="1 JAN 1850", version="5.5.1") -> list[str]:
        return self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE {birth}\n1 DEAT\n2 DATE {death}\n2 AGE {age}", version=version)["chronology_warnings"]

    def test_stated_age_at_death_against_the_dates(self):
        """Q813"""
        found = self.death_age("71y")
        self.assertEqual(len(found), 1, found)
        for part in ("@I1@", "AGE line 9", "BIRT line 6", "1778 to 1779", "Review"):
            self.assertIn(part, found[0])
        for age in ("40y", "CHILD", "INFANT", "stillborn", "> 60y", "<10y", "30y 6m", "11m", "3d", "71 years", "71 lat", "71 Jahre", "71 лет", "71 років"):
            with self.subTest(age=age):
                self.assertEqual(len(self.death_age(age)), 1)
        for age in ("50y", "49y", "53y", "47y", "50y 0m 0d", "> 40y", "< 60y", "50", "71", "", "unknown", "ok. 71 lat", "um 71", "71?", "LXXI"):
            with self.subTest(age=age):
                self.assertEqual(self.death_age(age), [])
        for birth, death in (("ABT 1800", "1850"), ("1800", "BEF 1850"), ("BET 1778 AND 1800", "1850"), ("@#DJULIAN@ 1800", "1850"), ("1778", "1850")):
            with self.subTest(birth=birth, death=death):
                self.assertEqual(self.death_age("71y", birth, death), [])
        self.assertEqual(self.death_age("INFANT", "1 JAN 1850", "4 JAN 1850"), [])
        self.assertEqual(self.death_age("CHILD", "1843", "1850"), [])
        buried = "0 @I1@ INDI\n1 BIRT\n2 DATE 1800\n1 DEAT\n2 DATE 1850\n2 AGE {}\n1 BURI\n2 DATE 1850\n2 AGE {}"
        self.assertEqual(len(self.review(buried.format("71y", "71y"))["chronology_warnings"]), 1)
        self.assertIn("AGE line 12", self.review(buried.format("50y", "71y"))["chronology_warnings"][0])
        twice = "1 JAN 1800\n1 BIRT\n2 DATE {}"
        self.assertEqual(len(self.death_age("71y", twice.format("1 JAN 1800"))), 1)
        for second in ("1779", "ABT 1779", "1800\n1 BIRT N"):
            self.assertEqual(self.death_age("71y", twice.format(second)), [])
        # With two death dates, each age belongs to its own date.
        deaths = "0 @I1@ INDI\n1 BIRT\n2 DATE 1 JAN 1900\n1 DEAT\n2 DATE 1 JAN 1970\n2 AGE {}\n1 DEAT\n2 DATE 1 JAN 1980\n2 AGE {}\n1 BURI\n2 DATE 2 JAN 1980"
        self.assertEqual(self.review(deaths.format("70y", "80y"))["chronology_warnings"], [])
        self.assertIn("AGE line 9", self.review(deaths.format("80y", "80y"))["chronology_warnings"][0])
        reversed_dates = self.death_age("71y", "1860", "1850")
        self.assertEqual(reversed_dates, ["@I1@: death before birth (DEAT line 8, BIRT line 6)"])

    def test_citations_without_a_page(self):
        """Q808"""
        body = ("0 @I1@ INDI\n1 BIRT\n2 SOUR @S1@\n3 PAGE f. 3\n1 DEAT\n2 SOUR @S1@\n1 SOUR @S1@\n2 PAGE\n1 RESI\n2 SOUR Letter from Anna\n0 @F1@ FAM\n1 MARR"
                "\n2 SOUR @S1@\n3 PAGE\n4 CONT act 5\n0 @S1@ SOUR\n1 TITL Register")
        for version in ("5.5.1", "7.0"):
            report = self.review(body, version=version)
            self.assertEqual(report["citations_without_page"], [
                "line 9: @I1@ DEAT cites @S1@ without a page or entry.", "line 10: @I1@ whole record cites @S1@ without a page or entry."])
            self.assertIn("without a page or entry (a source with one document needs none): 2", self.text)
        self.assertEqual(self.review("0 @I1@ INDI\n1 BIRT\n2 SOUR @VOID@\n3 PAGE Letter of 1880", version="7.0")["citations_without_page"], [])
        many = "0 @S1@ SOUR\n1 TITL Register\n0 @I1@ INDI" + "\n1 RESI\n2 SOUR @S1@" * 50
        self.assertEqual(len(self.review(many)["citations_without_page"]), 50)
        section = self.text.split("without a page or entry (")[1].split("\n\n")[0]
        self.assertLess(section.count("\n"), 13)
        self.assertIn("more", section)

    def test_godparents_are_associates(self):
        """Q616"""
        body = "0 @I1@ INDI\n1 NAME Ada /Roe/\n1 FAMS @F1@\n1 ASSO @I2@\n2 RELA godparent\n0 @F1@ FAM\n1 WIFE @I1@\n0 @I2@ INDI\n1 NAME Bo /Doe/"
        report = self.review(body)
        self.assertEqual((report["unlinked_individuals"], report["associates_only"]), ([], ["@I2@ Bo Doe"]))
        self.assertIn("People linked only as associates: 1", self.text)
        event = body.replace("1 ASSO @I2@\n2 RELA godparent", "1 CHR\n2 ASSO @I2@\n3 ROLE GODP")
        self.assertEqual(self.review(event, version="7.0")["unlinked_individuals"], [])
        for alone in (body.replace("1 ASSO @I2@\n2 RELA godparent", "1 NOTE @N1@") + "\n0 @N1@ NOTE x",
                      body.replace("1 ASSO @I2@\n2 RELA godparent\n", "") + "\n1 ASSO @I2@"):
            report = self.review(alone)
            self.assertEqual((report["unlinked_individuals"], report["associates_only"]), (["@I2@ Bo Doe"], []))
        # The person who names a godparent can still lack a family.
        report = self.review(body.replace("1 FAMS @F1@\n", "").replace("\n0 @F1@ FAM\n1 WIFE @I1@", ""))
        self.assertEqual((report["unlinked_individuals"], report["associates_only"]), (["@I1@ Ada Roe"], ["@I2@ Bo Doe"]))

    def test_records_marked_confidential(self):
        """Q709"""
        body = "0 @I1@ INDI\n1 NAME Ada /Roe/\n1 RESN {}\n1 BIRT\n2 DATE 1850\n2 RESN {}\n2 NOTE private words\n0 @F1@ FAM\n1 RESN {}"
        report = self.review(body.format("confidential", "PRIVACY", "locked"))
        self.assertEqual([item.split(".")[0] for item in report["restricted_records"]],
                         ["line 6: @I1@ is marked confidential", "line 9: @I1@ BIRT is marked privacy"])
        section = self.text.split("Records marked confidential or private")[1].split("\n\n")[0]
        self.assertNotIn("private words", section)
        self.assertEqual(len(self.review(body.format("LOCKED, CONFIDENTIAL", "locked", "Privacy"), version="7.0")["restricted_records"]), 2)
        for value in ("locked", "LOCKED", "", "none", "public", "not confidential"):
            with self.subTest(value=value):
                self.assertEqual(self.review(body.format(value, "", ""))["restricted_records"], [])

    # Registers

    def registers(self, rows: str, people: str = "P-1,deceased\nP-2,deceased\nP-3,deceased\n") -> list[str]:
        case = self.path.parent
        (case / "person-register.csv").write_text("person_id,living_status\n" + people, encoding="utf-8")
        (case / "relationship-register.csv").write_text(
            "relationship_id,person_a_id,relationship_type,person_b_id,status\n" + rows, encoding="utf-8")
        return ["--case-dir", str(case)]

    register_tree = ("0 @I1@ INDI\n1 REFN P-1\n1 FAMS @F1@\n0 @I2@ INDI\n1 REFN P-2\n1 FAMC @F1@\n2 NOTE Stepchild of the husband\n0 @I3@ INDI\n1 REFN P-3\n1 FAMS @F1@"
                     "\n0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I3@\n1 CHIL @I2@")
    spouse = "R-8,P-1,spouse-of,P-3,Proven\n"
    mother = "R-9,P-3,parent-of,P-2,Proven\n"

    def test_a_step_or_adoptive_row_explains_the_link(self):
        """Q706"""
        for kind in ("step-parent-of", "Step_parent of", "adoptive-parent-of", "stepfather-of", "foster-parent-of", "guardian-of"):
            with self.subTest(kind=kind):
                report = self.review(self.register_tree, args=self.registers(self.spouse + self.mother + f"R-1,P-1,{kind},P-2,Proven\n"))
                self.assertEqual(report["register_errors"], [])
                self.assertEqual(len(report["register_warnings"]), 1)
                self.assertIn("R-1", report["register_warnings"][0])
        for row in ("", "R-1,P-2,step-parent-of,P-1,Proven\n", "R-1,P-1,godparent-of,P-2,Proven\n", "R-1,P-1,not-parent-of,P-2,Proven\n",
                    "R-1,P-1,sibling-of,P-2,Proven\n", "R-1,P-1,step-parent-of,P-2,Disproven\n", "R-1,P-1,step-parent-of,P-2,Possible\n"):
            with self.subTest(row=row):
                report = self.review(self.register_tree, args=self.registers(self.spouse + self.mother + row), code=1)
                self.assertEqual(len(report["register_errors"]), 1)
        report = self.review(self.register_tree, args=self.registers(self.spouse + "R-1,P-1,step-parent-of,P-2,Proven\n"), code=1)
        self.assertEqual((len(report["register_errors"]), len(report["register_warnings"])), (1, 1))

    def test_relationship_types_with_spaces(self):
        """Q732"""
        for parent, spouse in (("parent of", "spouse of"), ("Parent_of", "Spouse_Of"), ("parent-of", "spouse")):
            with self.subTest(parent=parent):
                rows = f"R-1,P-1,{parent},P-2,Proven\nR-2,P-3,{parent},P-2,Probable\nR-3,P-1,{spouse},P-3,Proven\n"
                report = self.review(self.register_tree, args=self.registers(rows))
                self.assertEqual((report["register_errors"], report["register_warnings"]), ([], []))
        rows = self.spouse + self.mother + "R-1,P-1,not parent of,P-2,Proven\n"
        self.assertEqual(len(self.review(self.register_tree, args=self.registers(rows), code=1)["register_errors"]), 1)

    def test_people_that_the_register_check_skipped(self):
        """Q723"""
        def body(count):
            return self.register_tree + "".join(f"\n0 @X{n:02}@ INDI\n1 REFN Q-{n}" for n in range(1, count + 1))
        args = self.registers(self.spouse + self.mother + "R-1,P-1,parent-of,P-2,Proven\n")
        found = self.review(body(25), args=args)["register_warnings"]
        self.assertEqual(len(found), 1, found)
        for part in ("25", "@X20@", "and 5 more"):
            self.assertIn(part, found[0])
        self.assertNotIn("@X21@", found[0])
        found = self.review(body(2), args=args)["register_warnings"]
        self.assertIn("@X01@, @X02@", found[0])
        self.assertNotIn("more", found[0])
        self.assertEqual(self.review(body(0), args=args)["register_warnings"], [])

    def test_the_check_ends_with_its_result(self):
        """Q724"""
        def last():
            return self.text.rstrip("\n").splitlines()[-1]
        report = self.review("0 @I1@ INDI\n1 SEX F\n1 NOTE @X@\n1 NOTE @Y@\n1 BIRT\n2 DATE 1.2.1850", code=1)
        self.assertTrue(last().startswith("Result: 2 errors, 1 warning. Exit code 1"), last())
        self.assertNotIn("result", report)
        self.review("0 @I1@ INDI\n1 SEX F")
        self.assertTrue(last().startswith("Result: 0 errors, 0 warnings. Exit code 0"), last())
        self.review("0 @I1@ INDI\n1 SEX F", old="0 @I1@ INDI\nbroken", code=1)
        self.assertTrue(last().startswith("Result: 1 error, 0 warnings. Exit code 1"), last())


if __name__ == "__main__":
    unittest.main()
