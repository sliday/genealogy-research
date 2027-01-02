"""Round 23: living people in the family copy and its PDF, private files, pictures on paper, and lives told in one text. All data is fictional."""
from __future__ import annotations

import os
import re
import time
from pathlib import Path
from unittest.mock import patch

from scripts import build_pdf
from tests.test_reports_round20 import Copies, page

NOW = time.localtime().tm_year
OLD, CHILD, YOUNG = NOW - 105, NOW - 74, NOW - 46  # Each birth stays in the last 110 years.
PHONE = "912 345 678"


class Reports(Copies):
    def notes(self, *lines: str, word: str = "") -> list[str]:
        """Give the notes of the family copy that hold a word."""
        return [line for line in self.copy(*lines)[2].splitlines() if word in line]

    def checked(self, *lines: str, name: str = "report.html") -> str:
        (self.root / name).write_text(page(*lines), encoding="utf-8")
        code, _, err = self.run_tool(build_pdf, "--html", self.root / name, "--check-only")
        self.assertEqual(code, 0, err)
        return err

    def noted(self, word: str, *texts: str) -> None:
        for text in texts:
            with self.subTest(noted=text):
                found = self.notes(text if text.startswith("<") else f"<p>{text}</p>", word=word)
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], r" on line 2\b")

    def silent(self, word: str, *texts: str) -> None:
        for text in texts:
            with self.subTest(quiet=text):
                self.assertEqual(self.notes(text if text.startswith("<") else f"<p>{text}</p>", word=word), [])

    def printed(self, name: str, *options: str) -> str:
        """Run the export with a stand-in for the browser, and give the notes."""
        def write(chrome: str, html_path: Path, out_path: Path, report: bool = True) -> int:
            out_path.write_bytes(b"%PDF-1.4\n%%EOF\n")
            return 0

        with patch.object(build_pdf, "find_chrome", return_value="x"), patch.object(build_pdf, "print_pdf", side_effect=write), patch.object(build_pdf, "made_here", return_value=True):
            code, out, err = self.run_tool(build_pdf, "--html", self.root / name, *options)
        self.assertEqual(code, 0, err)
        self.assertIn("Built PDF", out)
        return err


class TestThePdfOfTheCopy(Reports):
    LINES = ("<p>Ines lives in Braga.</p>", "<p>Teresa is 74.</p>", f"<p>Interview with Teresa Costa, 3 December {NOW - 1}.</p>", f"<p>Eva was born in {YOUNG}.</p>")

    def test_same_notes_as_the_check(self) -> None:
        """Q2224"""
        err = self.copy(*self.LINES)[2]
        self.assertRegex(err, "present life on lines 2, 3, 5: ")
        self.assertRegex(err, "review the name on line 4: ")
        self.assertEqual(self.printed("report-family.html"), err)
        text = (self.root / "report-family.html").read_text(encoding="utf-8")
        (self.root / "for-maria.html").write_text(text, encoding="utf-8")  # Another name keeps the mark.
        self.assertEqual(self.printed("for-maria.html"), err)

    def test_the_private_report_keeps_its_short_notes(self) -> None:
        """Q2224"""
        self.copy(*self.LINES)
        self.assertEqual(self.printed("report.html"), "")
        self.assertEqual(self.checked(*self.LINES), "")


class TestWorkingFiles(Reports):
    def test_change_table_and_visit_list_stay_back(self) -> None:
        """Q2210"""
        for name in ("online-changes.md", "archive-visit.md", "archive-visit.html", "notes/Online-Changes.md", "archive-visit-braga.md", "online-changes.md.bak", "sources/act-12.jpg", "archive-visitors.md"):
            self.file(name)
            text = page(f'<p><a href="{name}">File</a></p>')
            (self.root / "report.html").write_text(text, encoding="utf-8")
            _, out, err = self.run_tool(build_pdf, "--html", self.root / "report.html", "--check-only")
            with self.subTest(name=name):
                private = "act-12" not in name and "visitors" not in name
                self.assertEqual("this case file can hold living people" in err, private, err)
                self.assertEqual(f"  {name}\n" in out, not private, out)

    def test_phone_number_in_a_file_name(self) -> None:
        """Q2210"""
        name = "archive-visit-Ana-912345678.md"
        self.file(name)
        err = self.copy(f'<p><a href="{name}">Notes</a></p>')[2]
        self.assertIn("review the link to a case file on line 2: this case file", err)
        self.assertNotIn("912345678", err)


class TestPicturesOnPaper(Reports):
    def test_rules_for_pictures(self) -> None:
        """Q2233, Q2234: a browser showed the pages, and these rules made the difference."""
        css = build_pdf.TEMPLATE.read_text(encoding="utf-8")
        screen, _, paper = css.partition("@media print {")
        self.assertRegex(paper, r"\n \.photos img \{ max-height:90mm; width:auto; object-fit:contain; \}")
        self.assertNotIn("90mm", screen)
        rule = re.search(r"\n\.docfig img \{([^}]*)\}", screen)[1]
        for part in ("width:auto;", "max-width:100%;", "margin:0 auto;", "max-height:225mm;", "border:1px"):
            self.assertIn(part, rule)
        self.assertIn(".docfig:not(.full) img { max-height:120mm; }", paper)


class TestTheOldPdfOfTheCopy(Reports):
    def pair(self) -> tuple[Path, Path]:
        return self.root / "report-family.html", self.root / "report-family.pdf"

    def again(self, text: str) -> tuple[int, str, str]:
        (self.root / "report.html").write_text(page(text), encoding="utf-8")
        return self.run_tool(build_pdf, "--html", self.root / "report.html", "--family-copy")

    def test_a_new_copy_names_the_old_pdf(self) -> None:
        """Q2228: also right after the export, as in one run of a script."""
        self.copy("<p>Ada, 1871</p>")
        made, pdf = self.pair()
        pdf.write_bytes(b"%PDF-1.4\n")
        code, out, _ = self.again("<p>Ada, 1872</p>")
        last = out.splitlines()[-1]
        self.assertEqual(code, 0)
        self.assertIn("Replaced the earlier copy", out)
        self.assertRegex(last, r"^report-family\.pdf .* is older than report-family\.html .* export it again: `python3 .*build_pdf\.py.* --html .*report-family\.html'? --out .*report-family\.pdf'?`$")

    def test_quiet_without_a_pdf_or_a_change(self) -> None:
        """Q2228"""
        self.copy("<p>Ada, 1871</p>")
        made, pdf = self.pair()
        self.assertNotIn("family.pdf", self.again("<p>Ada, 1872</p>")[1])
        pdf.write_bytes(b"%PDF-1.4\n")
        for path, when in ((self.root / "report.html", 1_000), (made, 1_100), (pdf, 1_200)):
            os.utime(path, (when, when))
        code, out, err = self.run_tool(build_pdf, "--html", self.root / "report.html", "--family-copy")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("still fits the report", err)
        self.assertEqual(self.run_tool(build_pdf, "--html", self.root / "report.html", "--check-only")[2], "")

    def test_check_of_the_report_names_it(self) -> None:
        """Q2228"""
        self.copy("<p>Ada, 1871</p>")
        made, pdf = self.pair()
        pdf.write_bytes(b"%PDF-1.4\n")
        report = self.root / "report.html"
        for when, parts in (((1_000, 3_000, 2_000), ("report-family.pdf (", "--html")), ((5_000, 3_000, 4_000), ("Before you send it or report-family.pdf, make the copy again", "--family-copy"))):
            for path, at in zip((report, made, pdf), when):
                os.utime(path, (at, at))
            err = self.run_tool(build_pdf, "--html", report, "--check-only")[2]
            with self.subTest(when=when):
                self.assertEqual(err.count("Note: "), 1, err)
                for part in parts:
                    self.assertIn(part, err)


TREE = f"""0 HEAD
1 GEDC
2 VERS 5.5.1
1 CHAR UTF-8
0 @I1@ INDI
1 NAME António /Silva Rocha/
1 BIRT
2 DATE 1871
1 DEAT
2 DATE 1938
1 FAMS @F0@
0 @I2@ INDI
1 NAME Rosa /Lima/
1 BIRT
2 DATE 1875
1 DEAT
2 DATE 1940
1 FAMS @F0@
0 @I3@ INDI
1 NAME Maria Teresa /Silva Rocha/
1 BIRT
2 DATE {CHILD}
1 FAMC @F0@
1 FAMS @F1@
0 @I4@ INDI
1 NAME Pedro /Costa/
1 BIRT
2 DATE {CHILD}
1 FAMS @F1@
0 @I5@ INDI
1 NAME Ines /Costa/
1 BIRT
2 DATE {YOUNG}
1 FAMC @F1@
0 @I6@ INDI
1 NAME Rosa /Costa/
1 BIRT
2 DATE {YOUNG}
1 FAMC @F1@
0 @I7@ INDI
1 NAME Ewa /Nowak/
1 BIRT
2 DATE {YOUNG}
0 @I8@ INDI
1 NAME Anna /Martin/
1 DEAT Y
0 @I9@ INDI
1 NAME Martin /Roe/
1 BIRT
2 DATE {YOUNG}
0 @I10@ INDI
1 NAME May /Roe/
0 @F0@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I3@
0 @F1@ FAM
1 HUSB @I4@
1 WIFE @I3@
1 CHIL @I5@
1 CHIL @I6@
0 TRLR
"""


class TestLivingPeopleOfTheTree(Reports):
    WORD = "GEDCOM file"

    def setUp(self) -> None:
        super().setUp()
        (self.root / "Silva family.ged").write_text(TREE, encoding="utf-8")

    def test_living_people_are_noted(self) -> None:
        """Q2223"""
        self.noted(self.WORD, "Ines Costa chose the photographs for this book.", "three grandchildren: Ines, Tomás and Rita.", "Album of Maria Teresa Silva Rocha.", "Teresa married Pedro Costa in Braga.",
                   "INES COSTA", "Costa, Rosa", "<p>Rosa <b>Costa</b></p>", "<p>Rosa<br>Costa</p>", "<p>Rosa\nCosta</p>", "Ine\u0302s drew it.", "List dla Ewy.", "Martin came.", "May came.", '<p aria-label="Ines at school">x</p>')

    def test_the_dead_are_quiet(self) -> None:
        """Q2223"""
        self.silent(self.WORD, "António and Rosa lived in Braga.", "António Silva Rocha married Rosa Lima.", "Rosa, a cook, met António.", "Anna Martin baked bread.", "In May 1921 and on 3 May António was ill.", "The church of Santa Teresa", "Parafia św. Ewy w Radomiu", "Any news of Tomás?",
                    "António, Rosa", "Rosa Costa (1870\u20131940)")

    def test_the_note_gives_no_name_and_the_check_repeats_it(self) -> None:
        """Q2223"""
        lines = "<p>Ada</p>", "<p>Ines</p>", "<p>Ada</p>", "<p>Pedro Costa</p>"
        err = self.copy(*lines)[2]
        self.assertRegex(err, r"on lines 3, 5: it fits a person in the GEDCOM file who may be living")
        self.assertNotRegex(err, "Ines|Pedro|Silva")
        self.assertEqual(self.printed("report-family.html"), err)
        self.assertNotIn(self.WORD, self.checked(*lines))

    def test_surname_with_a_small_word(self) -> None:
        """Q2223, critic fault 9"""
        for name, living in (("Eva /de Melo/", True), ("eva /de melo/", True), ("Eva /Melo/", True), ("Eva /Roe/", False)):
            (self.root / "Silva family.ged").write_text(f"0 HEAD\n1 CHAR UTF-8\n0 @I1@ INDI\n1 NAME {name}\n1 BIRT\n2 DATE {YOUNG}\n0 @I2@ INDI\n1 NAME Eva /Vale/\n1 DEAT Y\n0 TRLR\n", encoding="utf-8")
            (self.noted if living else self.silent)(self.WORD, "Eva de Melo")

    def test_years_of_an_ancestor_with_the_same_name(self) -> None:
        """Q2223"""
        self.silent(self.WORD, "Ines Costa (1840\u20131910)", "Ines (1840\u20131910)")
        self.noted(self.WORD, "Ines Costa (1980\u20132099)")

    def test_a_tree_that_comes_later(self) -> None:
        """Q2223: the copy stays the same, and the new GEDCOM file tells more about it."""
        tree = self.root / "Silva family.ged"
        text = tree.read_text(encoding="utf-8")
        tree.unlink()
        self.assertNotIn(self.WORD, self.copy("<p>Ines</p>")[2])
        tree.write_text(text, encoding="utf-8")
        code, _, err = self.run_tool(build_pdf, "--html", self.root / "report.html", "--family-copy")
        self.assertEqual(code, 2)
        self.assertRegex(err, "review the name on line 2: .*GEDCOM file")

    def test_no_file_two_files_and_a_broken_file(self) -> None:
        """Q2223"""
        tree = self.root / "Silva family.ged"
        (self.root / "._other.ged").write_text("x", encoding="utf-8")
        (self.root / "old.GED").write_text(TREE, encoding="utf-8")
        found = self.notes("<p>Ines</p>", word=self.WORD)
        self.assertEqual(len(found), 1)
        self.assertRegex(found[0], r"holds 2 GEDCOM files, .* Name the right file with --gedcom\.$")
        report = self.root / "report.html"
        (self.root / "report-family.html").unlink()
        err = self.run_tool(build_pdf, "--html", report, "--family-copy", "--gedcom", tree)[2]
        self.assertIn("on line 2: it fits a person", err)
        with self.assertRaises(SystemExit):
            self.run_tool(build_pdf, "--html", report, "--check-only", "--gedcom", tree)
        self.assertEqual(self.run_tool(build_pdf, "--html", report, "--family-copy", "--gedcom", self.root / "no.ged")[0], 2)
        (self.root / "old.GED").unlink()
        tree.write_text("no tree", encoding="utf-8")
        self.assertRegex(self.notes("<p>Ines</p>", word=self.WORD)[0], "could not read the GEDCOM file")
        tree.unlink()
        self.assertEqual(self.notes("<p>Ines</p>"), [])


class TestPrivateContacts(Reports):
    def test_phone_numbers_without_a_phone_word(self) -> None:
        """Q2221"""
        texts = (f"Write to Pedro Costa, {PHONE}.", f"Call Pedro on {PHONE}.", f"Contact: Pedro Costa, {PHONE}", "Anna Kowalska 601 234 567", f"Contacto: Ines Costa, {PHONE}", f"<p>Pedro Costa<br>{PHONE}</p>", f"<p>Pedro <b>Costa</b>: {PHONE}</p>",
                 f"<table><tr><td>Pedro Costa</td><td>{PHONE}</td></tr></table>", "PEDRO COSTA 912345678", "Пишите Анне Петровой, 067 123 45 67", "Skontaktuj się z Anną: 601 234 567", f"Pedro Costa, my cousin, {PHONE}",
                 f"Pedro Costa, archivist, {PHONE}", f"Ines Church, {PHONE}", f"Arquivo Distrital de Braga, ask for Pedro Costa, {PHONE}", f'<p><img src="x" alt="Pedro Costa {PHONE}"></p>')
        self.file("x", b"GIF89a")
        for text in texts:
            line = text if text.startswith("<") else f"<p>{text}</p>"
            with self.subTest(text=text):
                with patch.object(build_pdf, "image_problem", return_value=""):
                    made, _, err = self.copy(line)
                    self.assertRegex(err, r"review the email address, phone number or phone link on line 2: ")
                    self.assertNotRegex(err, "912|601|067")
                    self.assertIn("review the email address, phone number", self.checked(line))

    def test_numbers_of_records_and_archives(self) -> None:
        """Q2221"""
        self.silent("phone number", "FamilySearch film 004 567 890", "António, soldier number 912345678", "act 912 345", "Processo 912345678", "Дело 912345678", "Case 912 345 678", f"a population of {PHONE}", f"Arquivo Distrital de Braga, {PHONE}", f"Write to the Arquivo Distrital de Braga, {PHONE}.",
                    "Call the archive on 253 204 000.", "Urząd Stanu Cywilnego w Radomiu, 601 234 567", "Государственный архив, 067 123 45 67", "António Silva, film 004567890", "<table><tr><td>António Silva</td><td>912345678</td></tr></table>",
                    "António Silva, 1921-1988", "António Silva, 03.05.1921", f'<ol class="src"><li>Arquivo Distrital de Braga, passport of Pedro Costa, {PHONE}</li></ol>')

    def test_home_addresses(self) -> None:
        """Q2237"""
        self.noted("street address", "Write to Ines Costa, Rua das Flores 12, 4900-123 Viana do Castelo.", "Ines Costa, 14 Mill Lane, Leeds LS1 4AB", "<p>Ines Costa<br>Rua das Flores 12<br>4900-123 Viana</p>",
                   "Anna Nowak, ul. Długa 5/7, 00-950 Warszawa", "Eva Roe, Hauptstraße 12, 10115 Berlin", "Анна Петрова, 101000, Москва, ул. Мира, д. 5", "Eva Roe, 14 Mill Street, Springfield, IL 62704",
                   "Arquivo Distrital de Braga; Ines Costa, Rua das Flores 12, 4900-123 Viana", "<table><tr><td>Ines Costa</td><td>Rua das Flores 12, 4900-123 Viana</td></tr></table>", "Ines Costa, Av. Central 12, 1900-123 Lisboa",
                   '<ol class="src"><li>Letter of Ines Costa, 14 Mill Lane, Leeds LS1 4AB</li></ol>')
        self.assertNotRegex(self.copy("<p>Ines Costa, 14 Mill Lane, Leeds LS1 4AB</p>")[2], "Mill|LS1|Ines")

    def test_addresses_of_offices_and_old_records(self) -> None:
        """Q2237"""
        self.silent("street address", "Rua das Flores 12, 1911", "António lived at Rua das Flores 12, Viana, in 1911.", "Arquivo Distrital de Viana do Castelo, Rua Manuel Espregueira 12, 4900-318 Viana do Castelo", "The National Archives, 4 Bessant Drive, Richmond TW9 4DU",
                    "Archiwum Państwowe w Krakowie, ul. Sienna 16, 30-960 Kraków", "<h3>Arquivo Distrital</h3><p>Rua X 12, 4700-123 Braga</p>", "Landesarchiv Berlin, Eichborndamm 115, 13403 Berlin", "António Silva, act 12, 1911-123", "António Silva, sygn. 12-345 Kraków, 5",
                    "Main Street 12, act 12345", "Rua Nova 5, livro 12345", '<ol class="src"><li>Registry Office, Ines Costa, 14 Mill Lane, Leeds LS1 4AB</li></ol>')

    def test_call_and_capitals(self) -> None:
        """Q2221, critic fault 7"""
        self.noted("phone number", "Call Ana Page 912345678", "ANA LI 912345678", "Call:912345678", "Ana 912&nbsp;345 678", "Ana 912\n345 678", "Archive. Ana 912 345 678.", "<p>Ana Vale</p><p>912345678</p>")
        self.silent("phone number", "Call number 912345678", "Arquivo Distrital, Archive Page 912345678", "film:912345678", "act AB 912345678")

    def test_more_forms_of_an_address(self) -> None:
        """Q2237, critic fault 8"""
        self.noted("street address", "Ana, 1 Oak Lane 12345", "Ana, 1900 Oak St, 12345", "Ana, 1 Oak St, ls1 4ab", "Ana, 1 Oak Lane, 12345. See archive.", "Ana, 12 Museum St, 12345")
        self.silent("street address", "In 1900 Oak Street burned, act 12345", "Museum of Leeds, 12 Oak Street, Leeds LS1 4AB", "António, 1 Oak Lane, vol. a1 2nd")

    def test_rooms_of_an_archive(self) -> None:
        """Q2221, Q2237, critic fault 11"""
        self.silent("phone", "Archive, Reading Room 912 345 678", "Archive, Reading Room, 1 Oak St, 12345")
        self.silent("street address", "The mill of Ada stood in Oak Street [10001].")
        self.noted("phone", "Archive, Ana Room 912 345 678")

    def test_all_lines(self) -> None:
        """Q2221: the family copy names each line, also behind the tenth."""
        err = self.copy(*[f"<p>Ana {PHONE}</p>"] * 12)[2]
        self.assertIn("on lines 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13: ", err)

    def test_speed(self) -> None:
        """Q2221, Q2237: about 1 second on a quiet computer."""
        start = time.process_time()
        for part in (f"Ana Silva, {PHONE} ", "Rua 12, 4900-123 B ", "Aa ", "a", "1", "1 ", "parish a ", "12-345 A"):
            build_pdf.named_phones(part * (30_000 // len(part)))
            build_pdf.home_addresses(part * (30_000 // len(part)))
        self.assertLess(time.process_time() - start, 15)


class TestBirthsOfTheDead(Reports):
    """The family copy says less about births, but each doubt keeps the note."""

    WORD = "review the birth"

    def test_years_in_the_heading_or_the_card(self) -> None:
        """Q2230"""
        self.silent(self.WORD,
            '<h3>António Silva Rocha (1921–1988)</h3><p>António was born on 3 February 1921 in Areosa and was baptised a week later.</p>',
            '<h3>António Silva Rocha (1921–1988)</h3><p>He was born on 3 February 1921.</p>',
            '<h3>António Silva Rocha (1921–1988)</h3><p>António nasceu a 3 de fevereiro de 1921.</p>',
            '<h3>António Silva Rocha (1921–1988)</h3><p>He was born in 1921.</p>',
            '<h3>António Silva Rocha</h3><p>1921–1988</p><p>António was born on 3 February 1921.</p>',
            '<h3>António Silva Rocha</h3><p>1921–1988</p><p>He was born in 1921.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div><p>He was born on 3 February 1921 in Areosa.</p>',
        )

    def test_another_person_under_the_heading(self) -> None:
        """Q2230"""
        self.noted(self.WORD,
            '<h3>António Silva Rocha (1921–1988)</h3><p>Ines was born in 1980.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div><h2>Story</h2><p>António was born on 3 February 1921 in Areosa.</p>',
            '<h3>António Silva Rocha (1921–1988)</h3><p>António was born on 3 February 1922.</p>',
            '<h3>António Silva Rocha (1921–1988)</h3><p>His son António was born on 3 February 1921.</p>',
            '<h3>António Silva Rocha (1921–1988)</h3><p>Ines was born on 3 February 1921.</p>',
            '<h3>António Silva Rocha (1921–1988)</h3><p>António married Rosa. She was born on 3 February 1921.</p>',
            '<h3>Rosa and António Silva (1921–1988)</h3><p>Rosa was born on 3 February 1921.</p>',
            '<h3>Daughter of António Silva (1921–1988)</h3><p>She was born on 3 February 1921.</p>',
            '<h3>António Silva Rocha (1921–1988)</h3><p>The daughter was born on 3 February 1921.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div><div class="person-card"><div class="person-name">António Silva Costa</div><div class="person-years">b. 1950</div></div><h2>Story</h2><p>António was born on 3 February 1921 in Areosa.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div><h2>Story</h2><p>António Costa was born on 3 February 1921 in Areosa.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div><h2>Story</h2><p>António was born on 3 February 1921. António Costa came.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–</div></div><h2>Story</h2><p>António was born on 3 February 1921.</p>',
        )

    def test_years_of_somebody_else_or_no_whole_life(self) -> None:
        """Q2230, critic faults 5 and 6."""
        card = '<div class="person-card"><span class="person-name">Ana Vale</span> <span class="person-years">1980\u20132000</span></div>'
        self.noted(self.WORD,
            "<h2>Ana remembers Eva (1980\u20132000)</h2><p>Ana born 1 May 1980.</p>", "<h2>Ana remembers Eva (1980\u20132000)</h2><p>Ana born in 1980.</p>", "<h2>ANA AND EVA (1980\u20132000)</h2><p>ANA born 1 May 1980.</p>", "<h2>Daughter of Ana (1980\u20132000)</h2><p>Ana was born in 1980.</p>",
            card + "<h2>Ana de la Cruz</h2><p>Ana born 1 May 1980.</p>", card + "<h2>Lima, Ana</h2><p>Ana born 1 May 1980.</p>", "<h3>Ana (1980\u20132000)</h3><p>Another Ana born 1 May 1980.</p>", "<h3>Ana Kim (1980\u20132000)</h3><p>Another girl, Kim, was born on 1 May 1980.</p>",
            "<h2>Ana (1980\u20132000)</h2><p>李雷 born 1 May 1980</p>", "<h2>Ana (1980\u20132099)</h2><p>Ana born 1 May 1980.</p>", "<h2>Ana (1980\u20132099)</h2><p>Ana born in 1980.</p>", "<p>Ana</p><p>1980\u20131970</p><p>Ana born 1 May 1980</p>", "<h2>Ana (1980\u2013probably 2000)</h2><p>Ana born 1 May 1980</p>",
            "<h2>Family history (1980\u20132000)</h2><p>She was born on 1 May 1980.</p>", "<h2>Ana Reis (1980\u20132000)</h2><p>He was born on 1 May 1980.</p>")
        self.silent(self.WORD, card + "<p>Ana was born on 1 May 1980.</p>", "<h2>Ana Reis (1980\u20132000)</h2><p>Ana born 1 May 1980.</p>", "<h2>Jan Borek of Radom (1920\u20131985)</h2><p>Jan was born in 1920.</p>")

    def test_death_later_in_the_story(self) -> None:
        """Q2231 was taken out: a death in another sentence or paragraph never silences a birth, so the note stays."""
        self.noted(self.WORD,
            '<p>António was born in 1921 in Areosa.</p><p>He was a mason. He worked in a mill.</p><p>He died in 1988.</p>',
            '<p>Jan urodził się w 1921 roku w Radomiu.</p><p>On zmarł w 1988 roku.</p>',
            '<p>Anita was born on 20 August 1976.</p><p>Anita died in 2013.</p><p>She called us this morning.</p>',
            '<p>Anita was born on 20 August 1976.</p><p>Two women bore the name Anita.</p><p>Anita died in 2013.</p>',
        )

    def test_another_person_or_no_death(self) -> None:
        """Q2231, critic faults 1 to 4, and the two old gaps."""
        for born in ("Ana was born in 1980.", "Ana was born on 1 May 1980."):
            for rest in ("She inherited from Eva (d. 2010).", "She was driving and killed a man in 2010.", "She killed a man.", "She drowned a man in 2010.", "She was a nurse and buried two men in 2010.", "She was dead tired in 2010.", "She was lost at sea in 2010 but survived.",
                         "She was missing in action in 2010 but returned.", "He died in 2010.", "She died in 2099.", "She died in 2010. She recovered."):
                self.noted(self.WORD, f"<p>{born}</p><p>{rest}</p>", f"<p>{born} {rest}</p>")
        self.noted(self.WORD, "<p>Jan urodził się 1 maja 1980.</p><p>Ona zmarła w 2010.</p>", "<p>Ana born 1 May 1980, fell in the war in 2010 but survived.</p>", "<p>Ines was born in 1950 to António. He died in 1988.</p>", "<p>António was born in 1950. He killed a wolf in 1988.</p>",
                   "<p>João was born in 1950, son of Manuel. He died in 1988.</p>", "<h2>Manuel</h2><p>António was born in 1950.</p><p>He died in 1988.</p>", "<p>António was born in 1950.</p><p>He met a soldier.</p><p>He died in 1988.</p>", "<p>António was born in 1950.</p><p>He lived with his grandfather.</p><p>António died in 1988.</p>",
                   "<p>António was born in 1950.</p><p>He died in 1988?</p>", "<p>Robin was born in 1950.</p><p>He died in 1988.</p>", '<p>António was born in 1950.</p><p>He died in 1988. <span class="tag no">Disproven</span></p>')

    def test_death_of_another_person_in_the_story(self) -> None:
        """Q2231"""
        self.noted(self.WORD,
            '<p>Teresa was born in 1952. Her father António died in 1988.</p>',
            '<p>António was born in 1950. He married Rosa. She died in 1988.</p>',
            '<p>António was born in 1950. He buried a friend in 1988.</p>',
            '<p>António was born in 1950. His father died in 1988.</p>',
            '<p>António was born in 1950. He was ill when his father died in 1988.</p>',
            '<p>António was born in 1950. He nearly died in 1988.</p>',
            '<p>António was born in 1950. He perhaps died in 1988.</p>',
            '<p>António was born in 1950.</p><h3>Manuel</h3><p>He died in 1988.</p>',
            '<p>António was born in 1950.</p><ul><li>He died in 1988.</li></ul>',
            '<p>António was born in 1950. He came home. Manuel died in 1988.</p>',
            '<p>Carlos, born in 1950, fell in love in 1970.</p>',
            '<p>Carlos, born in 1950, fell ill in the war in 1970.</p>',
            '<p>António was born in 1950. He lived with a brother. He died in 1988.</p>',
            '<p>António was born in 1950. He did not die in 1988.</p>',
            '<p>António was born in 1950. He was not killed in 1988.</p>',
            '<p>António was born in 1950. The doctor died in 1988.</p>',
            '<p>António was born in 1950. He saw that the doctor died in 1988.</p>',
            '<p>António was born in 1950. He had a friend who died in 1988.</p>',
            '<p>António was born in 1950, as was Rosa. He died in 1988.</p>',
        )

    def test_words_under_the_heading(self) -> None:
        """Q2230: the text up to the next heading may hold only plain words of the past. Each other word keeps the note."""
        head = "<h2>Rose (1990\u20132010)</h2><p>Rose born 2 May 1990.</p>"
        self.silent(self.WORD, head, head + "<p>She worked in a mill and married in 2005.</p><p>She died in Leeds in 2010 and was buried in Leeds.</p>", head + "<h2>Alice</h2><p>Alice married in 2015.</p>",
            "<h2>Halina (1990\u20132010)</h2><p>Halina urodziła się 2 maja 1990 roku w Radomiu.</p><p>Ona zmarła w 2010 roku.</p>", "<h2>Лидия (1990\u20132010)</h2><p>Лидия родилась 2 мая 1990 года.</p>")
        for sign in ("She is alive.", "She did not die in 2010.", "We saw her alive in Oxford.", "She called us.", "She wrote in 2009.", "We saw her in 2016.", "Rose lives in Leeds.", "Rose married in 2015.", "She lived.", "Rose born 1930.", "False claim:", "Two women bore the name Rose.", "Another Rose lived nearby.", "Was 90.", "Died in 2010?",
                     "She died in 2010. She moved to Leeds.", "Nunca morreu.", "Hoje mora em Braga.", "Ona żyje.", "To błąd.", "Vive en Vigo.", "Elle vit en France.", "È viva.", "Sie lebt in Bonn.", "Она жива.", "Вона живе у Львові."):
            with self.subTest(sign=sign):
                self.noted(self.WORD, f"{head}<p>{sign}</p>", f"{head}<p>She was a cook.</p><h3>Notes</h3><p>{sign}</p>", f"<h2>Rose (1990\u20132010)</h2><p>{sign}</p><p>Rose born 2 May 1990.</p>")

    def test_speed_of_many_lives(self) -> None:
        """Q2230: the script reads each section once, so the time grows with the length of the text."""
        for unit in ("<h2>Rose (1930\u20132010)</h2><p>Rose born 2 May 1930.</p>\n", "<p>Rose born 2 May 1930.</p>\n"):
            took = []
            for size in (500, 2000):
                start = time.process_time()
                build_pdf.inspect_html("<title>x</title><h1>Rose (1930\u20132010)</h1>" + unit * size, self.root / "x.html", None, [], None, None, True)
                took.append(time.process_time() - start)
            self.assertLess(took[1], 9 * took[0] + 0.5)

    def test_birthday_without_a_person(self) -> None:
        """Q2232"""
        self.silent(self.WORD,
            '<p>For a 75th birthday</p>',
            '<p>Happy 75th birthday!</p>',
            '<p>HAPPY 75TH BIRTHDAY</p>',
            '<p>For a 75th birthday</p><h1>The family Silva Rocha from Areosa</h1>',
        )

    def test_birthday_of_a_person(self) -> None:
        """Q2232"""
        self.noted(self.WORD,
            '<p>For Teresa, on her 75th birthday</p>',
            '<p>Teresa is 75.</p>',
            '<p>For your 75th birthday</p>',
            '<p>For grandma, on a 75th birthday</p>',
            '<h1>Teresa Silva</h1><p>For a 75th birthday</p>',
            '<p>Happy 75th birthday!</p><p>Teresa</p>',
            '<p>Happy 75th birthday, Teresa!</p>',
            '<p>李雷’s 75th birthday</p>',
            '<p>Happy 75th birthday, Uma!</p>',
            '<p>HAPPY 75TH BIRTHDAY, UMA</p>',
            '<h2>For my mother Rose</h2><p>Happy 75th birthday!</p>',
            '<p>For my mother</p><p>Happy 75th birthday!</p>',
            '<p>Happy 75th birthday, auntie!</p>',
        )

    def test_speed(self) -> None:
        """Q2230, Q2231, Q2232: about 2 seconds on a quiet computer."""
        start = time.process_time()
        for part in ("António was born in 1950. ", "He was born in 1950. ", "António was born in 1950.</p><p>", "He came. ", "Happy 75th birthday! ", "A", "<h3>A (1950\u20131960)</h3><p>A was born on 3 May 1950.</p>"):
            notes: list[str] = []
            build_pdf.inspect_html(f"<title>x</title><p>António was born in 1950. {part * (40_000 // len(part))}</p>", self.root / "x.html", None, notes, None, None, True)
        self.assertLess(time.process_time() - start, 30)


class TestTwoYearsOfOnePerson(Reports):
    def test_two_years(self) -> None:
        """Q2225"""
        for text in (
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>António was born on 2 February 1922 in Areosa.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<table class="chronology"><tr><th>Date</th><th>Event</th><th>Status</th></tr>\n<tr><td>2 February 1922</td><td>Birth of António Silva Rocha, Areosa</td><td>Proven</td></tr></table>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>António Silva Rocha (1922–1988) was a mason.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>António Silva Rocha died in 1989.</p>',
            '<h3>António Silva Rocha (1921–1988)</h3>\n<p>António was born in 1922.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<table><tr><th>Relation</th><th>Name</th><th>Years</th></tr><tr><td>Father</td><td>António Silva Rocha</td><td>1922–1988</td></tr></table>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>António nasceu a 2 de fevereiro de 1922.</p>',
            '<div class="person-card"><div class="person-name">Jan Nowak</div><div class="person-years">1871–1938</div></div>\n<p>Jan urodził się w 1872 roku.</p>',
            '<div class="person-card"><div class="person-name">Анна Петрова</div><div class="person-years">1871–1938</div></div>\n<p>Анна родилась в 1872 году.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<table class="chronology"><tr><th>Date</th><th>Event</th><th>Status</th></tr>\n<tr><td>2 February 1922</td><td>António was born</td><td>Proven</td></tr></table><p>António was born on 2 February 1922.</p>',
        ):
            with self.subTest(noted=text):
                self.assertRegex(self.checked(text), r"review the (birth|death) year of \w[\w ]+: 1\d+ on line 2, 1\d+ on lines? \d+\. The report gives one person two years")

    def test_lines(self) -> None:
        """Q2225"""
        card = '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921\u20131988</div></div>'
        story = "<p>António was born on 2 February 1922.</p>"
        self.assertIn("review the birth year of António Silva Rocha: 1921 on line 2, 1922 on lines 3, 5. ", self.checked(card, story, "<p>x</p>", story))

    def test_two_people_rough_years_and_compared_years(self) -> None:
        """Q2225"""
        for text in (
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1950–2001</div></div>\n',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>António was born c. 1922.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>António was born about 1922.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<table class="chronology"><tr><th>Date</th><th>Event</th><th>Status</th></tr>\n<tr><td>1922</td><td>Baptism of António Silva Rocha</td><td>Proven</td></tr></table>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<table class="chronology"><tr><th>Date</th><th>Event</th><th>Status</th></tr>\n<tr><td>2 February 1922</td><td>Birth of António Silva Rocha</td><td>Unresolved</td></tr></table>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>António was born in 1921 or 1922.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>António was born in 1922, not in 1921.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<h2>Conflicts</h2><p>António was born in 1922.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<h2>Conflicts &amp; Discrepancies</h2><h3>Birth</h3><p>António was born in 1922.</p><ul><li>António Silva Rocha (1922–1988)</li></ul>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>António was born on 3 February 1921.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>António Costa came. António was born in 1922.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>António was born in 1950.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<blockquote>António was born in 1922.</blockquote>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>The son of António was born in 1922.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>Ines was born in 1922.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">c. 1921–1988</div></div>\n<p>António was born in 1922.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>António Silva Rocha Jr. was born in 1922.</p>',
            '<div class="person-card"><div class="person-name">António Silva</div><div class="person-years">b. 1950</div></div>\n<p>António was born in 1951.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>The passport says that António was born in 1922.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>António was born in 1922 according to the passport.</p>',
            '<div class="person-card"><div class="person-name">Jan Nowak</div><div class="person-years">1871–1938</div></div>\n<p>Jan urodził się około 1872 roku.</p>',
            '<div class="person-card"><div class="person-name">Jan Nowak</div><div class="person-years">1871–1938</div></div>\n<p>Jan urodził się w 1871 roku, zmarł w 1938.</p>',
            '<div class="person-card"><div class="person-name">Anna Weiß</div><div class="person-years">1871–1938</div></div>\n<p>Anna wurde 1871 geboren und starb 1938.</p>',
            '<div class="person-card"><div class="person-name">Анна Петрова</div><div class="person-years">1871–1938</div></div>\n<p>Анна родилась в 1871 году. Анна умерла в 1938 году.</p>',
            '<div class="person-card"><div class="person-name">Олена Бондар</div><div class="person-years">1871–1938</div></div>\n<p>Олена народилася близько 1872 року.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<ol class="src"><li id="source-1">Passport of António Silva Rocha (1922–1988)</li></ol>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>António was born in 1921. He married in 1922.</p>',
            '<div class="person-card"><div class="person-name">António Silva Rocha</div><div class="person-years">1921–1988</div></div>\n<p>António Silva Rocha (1921/22–1988)</p>',
            '<p>Ana (1980–living 2020). Ana killed a man in 2019.</p>',  # Critic fault 10.
            '<p>Ana (1980–2020). Ana killed a man in 2019.</p>',
            '<p>Ana (1980–living 2020). Ana born 1981.</p>',
            '<p>Ana (1980–2020) or Ana (1981–2020).</p>',
            '<p>Ana (1980–2020).</p><p>Ana was born in 1981. <span class="tag no">Unresolved</span></p>',
        ):
            with self.subTest(quiet=text):
                self.assertNotIn("one person two years", self.checked(text))

    def test_speed(self) -> None:
        """Q2225: about 1 second on a quiet computer."""
        start = time.process_time()
        for part in ("A (1921\u20131988) ", "A was born in 1922. ", "Aa ", "A. ", "1921\u20131988 ", "a", "("):
            build_pdf.inspect_html(f"<title>x</title><p>A B (1921\u20131988) {part * (40_000 // len(part))}</p>", self.root / "x.html", None, [])
        self.assertLess(time.process_time() - start, 20)
