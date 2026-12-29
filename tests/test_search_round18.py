"""Check unread pages, scan names, hidden names, the known-names table and short patronymics of htr_search.py on fictional data."""
import json
import time
import unicodedata

from scripts import htr_search as htr
from tests.test_search_round17 import LINE, PAGE, People


class Pages(People):
    def terms(self, *args):
        """Search the pages for terms. Return the JSON report and the plain text."""
        code, out, err = self.run_main(self.pages, *args, "--json")
        self.assertIn(code, (0, 1), err)
        return json.loads(out), self.run_main(self.pages, *args)[1]

    def page(self, name, text, scan=""):
        """Write a PAGE file with one line and the name of its scan."""
        body = PAGE.format(LINE.format("", text))
        return self.write(name, body.replace('imageFilename="scan7.jpg"', f'imageFilename="{scan}"' if scan else ""))


class TestCoverage(Pages):
    def unread(self, name, text):
        self.write(name, text)
        report, out = self.terms("--term", "Müller", "--json-field", "text", "--json-field", "alternative")
        (self.pages / name).unlink()
        self.assertEqual(report["input_coverage_complete"], not report["pages_without_text"])
        self.assertEqual("Pages without text" in out, bool(report["pages_without_text"]))
        self.assertEqual(report["pages_with_text"] + len(report["pages_without_text"]), report["pages_total"])
        return len(report["pages_without_text"]), report["pages_matched"]

    def test_a_page_with_only_a_gap_note_is_unread(self):
        """Q1744"""
        notes = ("[unleserlich]", "[nieczytelne]", "[неразборчиво]")
        for number, note in enumerate(notes):
            self.write(f"n{number}.txt", note)
        report, out = self.terms("--term", "Roiz|Иван")
        self.assertEqual(report["pages_without_text"], [str(self.pages / f"n{number}.txt") for number in range(3)])
        self.assertEqual((report["pages_with_text"], report["input_coverage_complete"], report["pages_failed"]), (0, False, []))
        self.assertIn("Pages without text (3): ", out)
        self.assertIn("with text: 0", out)
        for number in range(3):
            (self.pages / f"n{number}.txt").unlink()
        for name, text in (("p.txt", " [illegible]\n\n[illegible: 2 letters].\n"), ("p.txt", "[illegible] [нрзб]"), ("p.json", '{"text": "[unleserlich]", "alternative": "[illegible]"}'),
                           ("p.xml", PAGE.format(LINE.format("", "[nieczytelne]") * 2))):
            with self.subTest(text=text):
                self.assertEqual(self.unread(name, text), (1, 0))

    def test_a_page_with_a_note_and_text_counts_as_read(self):
        """Q1744"""
        for name, text in (("p.txt", "[unleserlich] Clara Müller"), ("p.txt", "[illegible]\nClara Mül[...]ler\n[illegible]"), ("p.txt", "Müller"),
                           ("p.json", '{"text": "[unleserlich]", "alternative": "Clara Müller"}')):
            with self.subTest(text=text):
                self.assertEqual(self.unread(name, text), (0, 1))
        for text in ("[Müllerin]\nAnna", "[unleserlich] 12 Lis", "Strona nieczytelna", "(sic)\nLis", "Seite 4"):
            with self.subTest(text=text):
                self.assertEqual(self.unread("p.txt", text)[0], 0)

    def missing(self, *scans):
        """Return the scans that the report calls unread, with these scans in the folder."""
        for path in self.pages.glob("*.[jt][pi][gf]"):
            path.unlink()
        for name in scans:
            self.write(name, "x")
        report, _ = self.terms("--term", "Roiz")
        self.assertEqual(report["input_coverage_complete"], not report["scans_without_text"])
        return [name.rsplit("/", 1)[-1] for name in report["scans_without_text"]]

    def test_a_page_belongs_to_the_scan_that_it_names(self):
        """Q1739"""
        self.page("40.xml", "João Roiz", "41.jpg")
        self.assertEqual(self.missing("40.jpg", "41.jpg"), ["40.jpg"])
        self.assertEqual(self.missing("41.jpg"), [])
        self.assertEqual(self.missing("40.jpg"), [])  # Without the named scan, the name of the file decides.
        self.assertEqual(self.missing("40.jpg", "41.tif"), ["41.tif"])
        self.page("40.xml", "João Roiz", "C:\\scans\\41.JPG")
        self.assertEqual(self.missing("40.jpg", "41.jpg"), ["40.jpg"])
        # The same text in another format belongs to the same scan. Another text of that name does not.
        self.write("40.txt", "João Roiz")
        self.assertEqual(self.missing("40.jpg", "41.jpg"), ["40.jpg"])
        self.write("40.txt", "Anna Lis")
        self.assertEqual(self.missing("40.jpg", "41.jpg"), [])
        (self.pages / "40.txt").unlink()
        self.write("40.xml", '<alto><Description><sourceImageInformation><fileName>41.jpg</fileName></sourceImageInformation></Description><Layout><Page>'
                             '<TextLine><String CONTENT="Roiz"/></TextLine></Page></Layout></alto>')
        self.assertEqual(self.missing("40.jpg", "41.jpg"), ["40.jpg"])

    def test_two_formats_that_name_two_scans(self):
        """Q1739: the link of one copy replaced the link of the other."""
        for folder in ("page", "alto", "images"):
            (self.pages / folder).mkdir()
        self.write("images/40.jpg", "x")
        self.write("images/41.jpg", "x")
        for first, second, missing in (("40.jpg", "41.jpg", []), ("41.jpg", "40.jpg", []), ("41.jpg", "", ["40.jpg"]), ("", "41.jpg", ["40.jpg"]),
                                       ("40.jpg", "", ["41.jpg"]), ("", "", ["41.jpg"])):
            with self.subTest(page=first, alto=second):
                self.page("page/40.xml", "Jan Nowak", first)
                self.page("alto/40.xml", "Jan Nowak", second)
                report, _ = self.terms("-r", "--term", "Nowak")
                self.assertEqual(len(report["other_formats"]), 1)
                self.assertEqual(report["scans_without_text"], [str(self.pages / "images" / name) for name in missing])

    def test_ordinary_scan_names_give_no_gap(self):
        """Q1739"""
        self.page("40.xml", "João Roiz", "40.tif")
        self.assertEqual(self.missing("40.jpg", "40.tif"), [])  # Two copies of one scan.
        self.page("41.xml", "Anna Lis", "40.tif")
        self.page("40.xml", "João Roiz", "41.jpg")
        self.assertEqual(self.missing("40.tif", "41.jpg"), [])
        for name in ("40.xml", "41.xml"):
            self.page(name, "João Roiz " + name, "0001.jpg")
        self.assertEqual(self.missing("40.jpg", "41.jpg"), [])
        self.page("41_ocr.xml", "Anna Kos", "42.jpg")
        self.assertEqual(self.missing("40.jpg", "41.jpg", "42.jpg", "43.jpg"), ["43.jpg"])


class TestPrivacy(People):
    def lines(self, text, *living, dead="Jan Nowak", args=()):
        """Return the lines of the JSON report. The plain text shows the same lines."""
        self.people(dead, *({"preferred_label": label, "living_status": "living"} for label in living))
        self.write("p.txt", text)
        report, out = self.report(*args), self.search(*args)[1]
        lines = [match["line"] for entry in report["people"] + report["surname_only"] for match in entry["matches"]]
        for line in lines:
            self.assertIn(repr(line), out)
        return lines

    def test_slashes_around_a_surname_hide_no_less(self):
        """Q1736"""
        for name, living in (("Inês /Prata/", "Inês Prata"), ("INÊS /PRATA/", "Inês Prata"), ("Inês Clara /Prata/", "Inês Clara Prata"), ("/Prata/ Inês", "Inês Prata"),
                             ("/Prata/, Inês", "Inês Prata"), ("Inês/Prata/", "Inês Prata"), ("Inês /von der Heide/", "Inês von der Heide"), ("Inês /García López/", "Inês García López"),
                             ("Inês /Lis-Sowa/", "Inês Lis-Sowa"), ("Инесъ /Мельникъ/", "Инес Мельник"), ("Inês /Prata", "Inês Prata"), ("/Inês Prata/", "Inês Prata"),
                             ("Inês / Prata /", "Inês Prata"), ("/ Prata /, Inês", "Inês Prata"), ("Inês / von der Heide /", "Inês von der Heide"), ("Inês /Prata /", "Inês Prata"), ("Inês / García López /", "Inês García López")):
            with self.subTest(name=name):
                self.assertEqual(self.lines(f"Jan Nowak e {name}\n", living), ["Jan Nowak e [name withheld]"])
                self.assertEqual(self.lines(f"Jan Nowak e {name} 12/3/1890\n", living), ["Jan Nowak e [name withheld] 12/3/1890"])
                self.assertEqual(self.lines(f"{name}; Jan Nowak\n", living), ["[name withheld]; Jan Nowak"])
        for text in ("Zofia /Lis\n//Prata//, Inês i Jan Nowak", "Zofia /Lis\n/ Prata / Inês i Jan Nowak", "Zofia Lis i / Pra\nta / Inês i Jan Nowak", "Inês /Pra-\nta/ i Jan Nowak", "Inês\n/Prata/ i Jan Nowak", "Inês /Pra\nta/ i Jan Nowak"):
            with self.subTest(text=text):
                self.assertEqual(self.lines(text, "Inês Prata")[0].split(" | ")[-1], "[name withheld] i Jan Nowak")

    def test_surname_slashes_beside_a_slash_between_people(self):
        """Q1736"""
        for text, shown in (("Jan Nowak / Zofia Lis / /Prata/, Inês", "Jan Nowak / Zofia Lis / [name withheld]"),
                            ("Inês /Prata/ / Zofia Lis / Jan Nowak", "[name withheld] / Zofia Lis / Jan Nowak"),
                            ("Inês / Prata / / Zofia Lis i Jan Nowak", "[name withheld] / Zofia Lis i Jan Nowak"),
                            ("Inês /Prata i Jan /Nowak/", "[name withheld] i Jan /Nowak/"),
                            ("Jan /Nowak i //Prata// Inês", "Jan /Nowak i [name withheld]"),
                            ("Zofia /Lis i / Prata / Inês i Jan /Nowak/", "Zofia /Lis i [name withheld] i Jan /Nowak/"),
                            ("Zofia /Lis\ni / Prata / Inês i Jan /Nowak/", "i [name withheld] i Jan /Nowak/"),
                            ("Jan Nowak / von der / Inês Prata", "Jan Nowak / von der / [name withheld]"),
                            ("/Nowak/ Jan / / Prata /, Inês / Zofia /Lis/", "/Nowak/ Jan / [name withheld] / Zofia /Lis/")):
            with self.subTest(text=text):
                self.assertEqual(self.lines(text + "\n", "Inês Prata"), [shown])

    def test_a_slash_between_people_shows_no_more_than_before(self):
        """Q1736: the pair of slashes around Maria took the end of one name for the start of a surname."""
        for text, shown in (("/ Pardo López / Maria / Prata, Inês / Anna Lis", "/ Pardo López / Maria / [name withheld] / Anna Lis"),
                            ("/ Pardo López / Maria / Prata, Inês", "/ Pardo López / Maria / [name withheld]"),
                            ("/ Pardo López / Maria / Inês Prata", "/ Pardo López / Maria / [name withheld]"),
                            ("/ Pardo López / Maria / Prata / Inês", "/ Pardo López / Maria / [name withheld]")):
            with self.subTest(text=text):
                self.assertEqual(set(self.lines(text + "\n", "Inês Prata", dead="Maria Pardo López")), {shown})

    def test_a_near_given_name_of_a_dead_person_keeps_no_living_name(self):
        """Q1736: Maria is one letter from Marta."""
        for dead in ("Jan Marta Rosa Prata", "Jan Ana-Maria Marta Rosa Prata"):
            with self.subTest(dead=dead):
                self.assertEqual(self.lines("Rosa Jan Maria Prata\n", "Rosa Jan Maria Prata", dead=dead), ["[name withheld]"])
                self.assertEqual(self.lines("Rosa Jan Maria /Prata/\n", "Rosa Jan Maria Prata", dead=dead), ["[name withheld]"])
                self.assertEqual(self.lines("Jan Marta Rosa Prata\n", "Rosa Jan Maria Prata", dead=dead), ["Jan Marta Rosa Prata"])

    def test_a_name_of_many_words(self):
        """Q1736: a limit of 12 words left the last given name of a living person."""
        given = "Inês Clara Rosa Maria Anna Zofia Helena Marta Julia Laura Eva Olga Vera Nina Irena Alina Celina Dorota Emilia".split()
        for size in (12, 13, 14, 19):
            names = " ".join(given[:size])
            for name in (f"{names} Prata", f"Prata {names}", f"Prata, {names}", f"{names} /Prata/", f"/Prata/ {names}", f"{names}\nPrata", f"Prata {names[:40]}\n{names[40:].strip()}"):
                with self.subTest(size=size, name=name):
                    self.assertEqual(self.lines(f"Jan Nowak; {name}\n", f"{names} Prata")[0].split(" | ")[0], "Jan Nowak; [name withheld]")
            # A given name that this person does not bear stays.
            self.assertEqual(self.lines(f"Jan Nowak; Prata {names} Ludwik\n", f"{names} Prata"), ["Jan Nowak; [name withheld] Ludwik"])

    def test_a_long_surname_between_slashes(self):
        for name in ("de Sousa e Silva da Costa Prata", "de Sousa e Silva da Costa Prata Lopes e Mendes"):
            for text in (f"Inês / {name} /", f"Inês /{name}/", f"/ {name} / Inês"):
                with self.subTest(text=text):
                    line, = self.lines(f"Jan Nowak; {text}\n", f"Inês {name}")
                    self.assertIn("[name withheld]", line)
                    self.assertNotIn("Inês", line)

    def test_a_name_repeated_on_a_whole_line(self):
        """Q1736: without its slashes, each name grew over all the others."""
        long = "Inês Clara Rosa Maria Anna Zofia Helena Marta Julia Laura Eva Olga Vera Nina Prata "
        self.people("Jan Nowak", *({"preferred_label": name.strip(), "living_status": "living"} for name in ("Inês Prata", long)))
        for name in ("Inês /Prata/ ", "Inês / Prata / ", "Inês Prata ", long):
            with self.subTest(name=name):
                self.write("p.txt", name * 2000 + "i Jan Nowak\n")
                start = time.process_time()
                report = self.report()
                self.assertLess(time.process_time() - start, 3)
                self.assertEqual(report["people"][0]["matches"][0]["line"], "[name withheld] i Jan Nowak")

    def test_other_names_and_slashes_stay(self):
        """Q1736"""
        for text in ("Jan Nowak e Anna /Lis/", "Jan Nowak 12/3/1890 /Prata/", "Jan Nowak/Zofia Prata/Inês Lis", "Jan Nowak 1/2 Prata", "Jan Nowak /Inês/; Zofia /Prata/",
                     "Inês Lis / Zofia Prata / Jan Nowak", "Jan Nowak e Inês / Zofia Prata / Lis", "Jan Nowak / 1 / Prata"):
            with self.subTest(text=text):
                self.assertEqual(self.lines(text + "\n", "Inês Prata"), [text])
        # The slashes give no new hit, and a searched person keeps the name.
        self.assertEqual(self.full("Inês /Prata/\n", "Inês Prata"), [])
        self.assertEqual(self.lines("Jan Nowak e Inês /Nowak/\n", "Inês Clara Nowak", dead="Inês Nowak"), ["Jan Nowak e Inês /Nowak/"])

    def selected(self, term, *people):
        self.people("Jan Nowak", *({"preferred_label": label, "living_status": "living"} if isinstance(label, str) else label for label in people))
        code, out, err = self.search("--term", term, "--json")
        return ([entry["person_id"] for entry in json.loads(out)["people"]], out) if code != 2 else (None, out + err)

    def test_a_short_name_of_two_living_people_selects_nobody(self):
        """Q1737"""
        self.write("p.txt", "Inês Clara Prata\nInês Rosa Prata\nJan Nowak\n")
        names = ("Inês Clara Prata", "Inês Rosa Prata")
        for term in ("Inês Prata", "Prata, Inês", "Inês Prata|Ines Prata", "Inês Clara Prata|Inês Prata"):
            with self.subTest(term=term):
                found, message = self.selected(term, *names)
                self.assertIsNone(found)
                self.assertIn("fits 2 people of person-register.csv who are or may be living", message)
                self.assertIn("full", message)
                for word in ("Clara", "Rosa", "P-0002", "P-0003", "Inês"):
                    self.assertNotIn(word, message)
        self.people("Jan Nowak", *({"preferred_label": label, "living_status": "living"} for label in names))
        for terms in (("Inês Clara Prata", "Inês Prata"), ("Inês Prata", "Inês Clara Prata")):
            code, out, err = self.search("--term", terms[0], "--term", terms[1])
            self.assertEqual((code, out), (2, ""))
            self.assertIn(f"--term number {terms.index('Inês Prata') + 1} fits 2 people", err)
        found, out = self.selected("Inês Clara Prata", *names)
        self.assertEqual(found, ["P-0001", "P-0002"])
        self.assertNotIn("Rosa", out)
        self.assertIn("[name withheld]", out)
        self.assertEqual(json.loads(out)["people_not_searched"]["living_or_possibly_living"], 1)

    def test_a_short_name_of_one_living_person_still_selects(self):
        """Q1737"""
        self.write("p.txt", "Inês Clara Prata\nInês Rosa Prata\n")
        self.assertEqual(self.selected("Inês Prata", "Inês Clara Prata")[0], ["P-0002"])
        self.assertEqual(self.selected("Inês Prata", "Inês Clara Prata", "Inês Prata")[0], ["P-0003"])
        dead = {"preferred_label": "Inês Rosa Prata"}
        self.assertEqual(self.selected("Inês Prata", "Inês Clara Prata", dead)[0], ["P-0002", "P-0003"])
        merged = {"preferred_label": "Inês Rosa Prata", "living_status": "living", "candidate_status": "merged into P-0002"}
        self.assertEqual(self.selected("Inês Prata", "Inês Clara Prata", merged)[0], ["P-0002"])
        # A full name that two people share cannot be written more fully.
        self.assertEqual(self.selected("Inês Clara Prata", "Inês Clara Prata", "Inês Clara Prata")[0], ["P-0002", "P-0003"])


class TestSurnames(People):
    def groups(self, *args):
        report = self.report(*args)
        return [(entry["surname"], entry["person_ids"], [match["page"] for match in entry["matches"]]) for entry in report["surname_only"]]

    def test_the_ids_of_a_surname_hold_for_its_page(self):
        """Q1746"""
        self.people("Anna Böhm", "Otto Böhme")
        self.write("41.txt", "Böhm\n")
        for args in ((), ("--max-edits", "0")):
            self.assertEqual(self.groups(*args), [("Böhm", ["P-0001"], ["41"])])
        self.write("40.txt", "Böhme\n")
        for args in ((), ("--max-edits", "0")):
            self.assertEqual(self.groups(*args), [("Böhm", ["P-0001"], ["41"]), ("Böhm", ["P-0001", "P-0002"], ["40"])])
        out = self.search()[1]
        self.assertIn(f"Böhm (P-0001): 1 page\n  {self.pages / '41.txt'} 'Böhm'\nBöhm (P-0001, P-0002): 1 page\n  {self.pages / '40.txt'} 'Böhme'\n", out)

    def test_people_of_one_surname_stay_together(self):
        """Q1746"""
        self.people("Anna Böhm", "Otto Böhm", {"preferred_label": "Ida Böhm", "names_as_written": "Ida Böhme"})
        self.write("41.txt", "Böhm\n")
        self.write("42.txt", "wdowa Böhm\nBöhm\n")
        self.assertEqual(self.groups(), [("Böhm", ["P-0001", "P-0002", "P-0003"], ["41", "42"])])
        self.assertEqual(self.report()["surname_only"][0]["matches"][1]["other_matching_lines"], 1)
        self.write("43.txt", "Böhme\n")  # The same three people.
        self.assertEqual(self.groups(), [("Böhm", ["P-0001", "P-0002", "P-0003"], ["41", "42", "43"])])


class TestKnown(Pages):
    def known(self, *rows, args=()):
        """Check a table of known names. Return the JSON report and the messages."""
        table = self.root / "known.csv"
        table.write_text("file,term\n" + "".join(f'"{name}","{term}"\n' for name, term in rows), encoding="utf-8")
        code, out, err = self.run_main(self.pages, "--known", table, "--json", *args)
        self.assertIn(code, (0, 1), err)
        self.assertEqual(self.run_main(self.pages, "--known", table, *args)[2], err)
        return json.loads(out), err

    def test_notes_on_terms_of_the_table(self):
        """Q1366"""
        self.write("a.txt", "Jan Kulesza\n")
        self.write("b.txt", "Jan Nowak\n")
        self.write("c.txt", "Kowalski, Jan\n")
        for name, term in (("a", "Kulesza/Kulesha"), ("c", "Kowalski, Jan"), ("a", "Kul*esza"), ("a", "Kulesza Jan"), ("a", "Kulesza OR Lis")):
            with self.subTest(term=term):
                _, err = self.known((name, term))
                note = self.run_main(self.pages, "--term", term)[2]
                self.assertTrue(note)
                self.assertEqual(err.replace("known.csv: ", "").replace(f"{term!r} (file {name})", repr(term)), note)
                self.assertIn(f"{term!r} (file {name})", err)
        _, err = self.known(("a", "Kulesza/Kulesha"), ("a", "Kulesza, Jan"), ("b", "Nowak/Novak"), ("b", "Lis/Liss"), ("b", "Kulesza/Kulesha"))
        self.assertEqual(err.count("\n"), 1)  # One note names three terms and counts the others.
        self.assertIn("'Kulesza/Kulesha' (files a, b)", err)
        self.assertIn(" and 1 more", err)

    def test_a_table_term_in_another_script(self):
        """Q1366"""
        self.write("a.txt", "Jan Kulesza\n")
        self.write("b.txt", "Иванъ Новакъ\n")
        report, err = self.known(("a", "Новак"), ("a", "Kulesza"), ("b", "Новак"), ("b", "Kulesza"))
        self.assertIn("'Новак' (file a, mainly Latin letters)", err)
        self.assertIn("'Kulesza' (file b, mainly Cyrillic letters)", err)
        self.assertEqual(report["missed"], [{"file": "a", "term": "Новак"}, {"file": "b", "term": "Kulesza"}])
        self.assertEqual(self.known(("a", "Новак|Nowak"), ("a", "Kulesza"))[1], "")

    def test_ordinary_terms_get_no_note(self):
        """Q1366"""
        self.write("a.txt", "Jan Kulesza\nAnna Lis-Sowa\nО'Коннор Іван\n")
        for term in ("Jan Kulesza", "Kulesza", "Lis-Sowa", "Kulesza|Kulesha", "Kulesha|Kulesza", "Anna Lis-Sowa"):
            with self.subTest(term=term):
                self.assertEqual(self.known(("a", term))[1], "")

    def test_accents_as_separate_marks_in_a_file_name(self):
        """Q965"""
        for form, other in (("NFD", "NFC"), ("NFC", "NFD")):
            with self.subTest(form=form):
                path = self.write(unicodedata.normalize(form, "Książka_2.txt"), "Jan Kulesza\n")
                for name in ("Książka_2.txt", "Książka_2"):
                    report, _ = self.known((unicodedata.normalize(other, name), "Kulesza"))
                    self.assertEqual((report["found_count"], report["unchecked_count"]), (1, 0))
                self.assertEqual(self.known(("Ksiazka_2.txt", "Kulesza"))[0]["unchecked_count"], 1)
                path.unlink()

    def test_paths_and_scans_in_the_table(self):
        """Q580"""
        self.write("p1.txt", "Jan Kulesza\n")
        for name in ("p1.jpg", "pages/p1.txt", "pages\\p1.txt", "p1.JPG", "scans/p1.jpg", "./p1.txt", "pages/p1", "../pages/p1.txt", str(self.pages / "p1.txt")):
            with self.subTest(name=name):
                report, _ = self.known((name, "Kulesza"))
                self.assertEqual([(entry["file"], entry["edits"]) for entry in report["found"]], [(name, 0)])
        report, _ = self.known(("p1.jpg", "Kulesza"), ("pages/p1.txt", "Kulesza"), ("pages\\p1.txt", "Kulesza"))
        self.assertEqual((report["known_total"], report["found_count"], len(report["repeated"])), (1, 1, 2))
        # Another page, folder or kind of file stays unchecked.
        for name in ("p2.jpg", "1850/p1.txt", "pages/p2.txt", "p1.xml", "p1.pdf", "pages/", "/", "1850/p1.jpg", "C:\\1850\\pages\\p1.txt"):
            with self.subTest(name=name):
                report, _ = self.known((name, "Kulesza"))
                self.assertEqual((report["found_count"], report["unchecked_count"]), (0, 1))

    def test_a_path_tells_two_pages_of_one_name_apart(self):
        """Q580"""
        for folder, name in (("1850", "Kulesza"), ("1851", "Nowak")):
            (self.pages / folder).mkdir()
            self.write(f"{folder}/p1.txt", f"Jan {name}\n")
        for name in ("1851/p1.txt", "1851\\p1", "1851/p1.jpg", "pages/1851/p1.txt"):
            with self.subTest(name=name):
                report, _ = self.known((name, "Nowak"), args=("-r",))
                self.assertEqual((report["found_count"], report["unchecked_count"]), (1, 0))
        for name in ("p1.txt", "p1.jpg"):
            report, _ = self.known((name, "Nowak"), args=("-r",))
            self.assertIn("2 input files", report["unchecked"][0]["reason"])
        for folder in ("1850/txt", "1851/txt"):
            (self.pages / folder).mkdir()
            self.write(f"{folder}/p2.jpg.txt", "Jan Lis\n" if folder[3] == "0" else "Jan Sowa\n")
        for name, term in (("1850/scans/p2.jpg", "Lis"), ("1851/scans/p2.jpg", "Sowa"), ("1851/p2.jpg", "Sowa"), ("pages/1851/images/p2.jpg", "Sowa")):
            with self.subTest(name=name):
                report, _ = self.known((name, term), args=("-r",))
                self.assertEqual((report["found_count"], report["unchecked_count"]), (1, 0))

    def test_text_and_scans_in_one_folder_for_scans(self):
        """Q580: A/images/p1.jpg did not find A/images/p1.txt."""
        for folder in ("A/images", "A/page", "B/images", "C/page", "D/scans/page"):
            (self.pages / folder).mkdir(parents=True)
        self.write("A/images/p1.txt", "Jan Nowak")
        for name in ("A/images/p1.jpg", "images/p1.jpg", "p1.jpg", "A/p1.jpg", "A/scans/p1.jpg", "pages\\A\\images\\p1.jpg", "A/page/../images/p1.jpg", str(self.pages / "A/images/p1.jpg")):
            with self.subTest(name=name):
                self.assertEqual(self.known((name, "Nowak"), args=("-r",))[0]["found_count"], 1)
        for name in ("B/images/p1.jpg", "B/p1.jpg", "A/1850/p1.jpg"):
            with self.subTest(name=name):
                self.assertEqual(self.known((name, "Nowak"), args=("-r",))[0]["unchecked_count"], 1)
        # The folder of the scan comes before the other folders of its volume, and no volume before another one.
        self.write("A/page/p1.txt", "Anna Lis")
        self.write("D/scans/page/p2.txt", "Ewa Sowa")
        for name, term, count in (("A/images/p1.jpg", "Nowak", 1), ("images/p1.jpg", "Nowak", 1), ("A/scans/p1.jpg", "Lis", 1), ("D/scans/p2.jpg", "Sowa", 1), ("D/images/p2.jpg", "Sowa", 1)):
            with self.subTest(name=name):
                self.assertEqual(self.known((name, term), args=("-r",))[0]["found_count"], count)
        self.write("C/page/p1.txt", "Jan Nowak")
        for name, count in (("images/p1.jpg", 0), ("A/images/p1.jpg", 1), ("C/images/p1.jpg", 1)):
            with self.subTest(name=name):
                self.assertEqual(self.known((name, "Nowak"), args=("-r",))[0]["found_count"], count)

    def test_a_scan_of_another_page_is_not_tested(self):
        """Q580 with Q1739"""
        self.page("40.xml", "João Roiz", "41.jpg")
        self.write("41.jpg", "x")
        report, _ = self.known(("40.jpg", "Roiz"))
        self.assertIn("41.jpg", report["unchecked"][0]["reason"])
        self.assertEqual(self.known(("40.xml", "Roiz"))[0]["found_count"], 1)
        (self.pages / "41.jpg").unlink()
        self.assertEqual(self.known(("40.jpg", "Roiz"))[0]["found_count"], 1)

    def test_two_dots_in_a_path_lead_to_the_folder_above(self):
        """Q580: a/../b/p.txt counted for the page a/b/p.txt."""
        for folder, text in (("a/b", "Jan Nowak"), ("b", "Anna Lis")):
            (self.pages / folder).mkdir(parents=True)
            self.write(f"{folder}/p.txt", text)
        (self.pages / "b" / "scans").mkdir()
        for name in ("a/../b/p.txt", str(self.pages / "a/../b/p.txt"), "pages\\a\\..\\b\\p.txt", "pages/a/b/../../b/p", "pages/a/b/../../b/./p.jpg", "a/../b/images/p.jpg", str(self.pages / "a/b/../../b/scans/p.jpg"), str(self.pages / "x/../b/p.txt")):
            with self.subTest(name=name):
                report, _ = self.known((name, "Lis"), (name, "Nowak"), args=("-r",))
                self.assertEqual((report["found_count"], report["missed_count"], report["unchecked_count"]), (1, 1, 0))
        report, _ = self.known(("../a/b/p.txt", "Nowak"), ("../../a/b/../b/p.txt", "Jan"), args=("-r",))
        self.assertEqual(report["found_count"], 2)
        (self.pages / "b/p.txt").unlink()
        # The page a/b/p.txt ends with b/p.txt, but these paths lead to other places.
        for name in ("a/../b/p.txt", "a/../p.txt", "b/../p.txt", "x/../b/p.txt", "a/../../b/p.txt", str(self.pages / "a/../b/p.txt"), "a/b/p.txt/..", "a/b/..", "a/b/p/", ".."):
            with self.subTest(name=name):
                self.assertEqual(self.known((name, "Nowak"), args=("-r",))[0]["unchecked_count"], 1)
        self.assertEqual(self.known(("b/p.txt", "Nowak"), args=("-r",))[0]["found_count"], 1)

    def test_a_link_and_two_dots(self):
        """Q580: above a linked folder stands the folder above its target."""
        for folder, text in (("store/a", "x"), ("store/b", "Anna Lis"), ("b", "Jan Nowak")):
            (self.pages / folder).mkdir(parents=True)
            self.write(f"{folder}/p.txt", text)
        try:
            (self.pages / "link").symlink_to(self.pages / "store" / "a", target_is_directory=True)
        except OSError:
            self.skipTest("no links")
        report, _ = self.known((str(self.pages / "link/../b/p.txt"), "Lis"), args=("-r",))
        self.assertEqual(report["found_count"], 1)

    def test_a_rejected_scan_name_does_not_hide_a_good_row(self):
        """Q580: the row for 40.xml counted as a repeat of the rejected row for 40.jpg."""
        self.page("40.xml", "Jan Nowak", "41.jpg")
        self.write("41.jpg", "x")
        rows = [("40.jpg", "Nowak"), ("40.xml", "Nowak"), ("40", "Nowak")]
        for order in (rows, rows[::-1], rows[1:] + rows[:1]):
            with self.subTest(order=order):
                report, _ = self.known(*order)
                self.assertEqual((report["found_count"], report["unchecked_count"], len(report["repeated"])), (1, 1, 1))
                self.assertEqual(report["unchecked"][0]["file"], "40.jpg")

    def test_a_scan_in_another_volume_changes_nothing(self):
        """Q580: the scan B/41.jpg made the search reject A/40.jpg."""
        for folder in ("A/page", "A/scans", "B"):
            (self.pages / folder).mkdir(parents=True)
        self.page("A/40.xml", "Jan Nowak", "41.jpg")
        self.write("A/40.jpg", "x")
        self.write("B/41.jpg", "x")
        self.assertEqual(self.known(("A/40.jpg", "Nowak"), args=("-r",))[0]["found_count"], 1)
        # The scans of one volume can stand in the folder of the page, above it or beside it.
        for page in ("A/40.xml", "A/page/40.xml", "A/scans/page/40.xml"):
            (self.pages / "A/scans/page").mkdir(exist_ok=True)
            self.page(page, "Jan Nowak", "41.jpg")
            for scan in ("A/41.jpg", "A/scans/41.jpg"):
                with self.subTest(page=page, scan=scan):
                    self.write(scan, "x")
                    report, _ = self.known((page.replace("xml", "jpg"), "Nowak"), args=("-r",))
                    self.assertIn("41.jpg", report["unchecked"][0]["reason"])
                    (self.pages / scan).unlink()
            (self.pages / page).unlink()

    def test_the_copy_that_names_the_scan_is_tested(self):
        """Q580: two formats of one page name two scans."""
        for folder in ("page", "alto", "images"):
            (self.pages / folder).mkdir()
        self.write("images/40.jpg", "x")
        self.write("images/41.jpg", "x")
        for first, second in (("40.jpg", "41.jpg"), ("41.jpg", "40.jpg")):
            with self.subTest(page=first):
                self.page("page/40.xml", "Jan Nowak", first)
                self.page("alto/40.xml", "Jan Nowak", second)
                self.assertEqual(self.known(("images/40.jpg", "Nowak"), args=("-r",))[0]["found_count"], 1)
        for first, second in (("", "41.jpg"), ("41.jpg", "")):
            with self.subTest(page=first):
                self.page("page/40.xml", "Jan Nowak", first)
                self.page("alto/40.xml", "Jan Nowak", second)
                self.assertIn("41.jpg", self.known(("images/40.jpg", "Nowak"), args=("-r",))[0]["unchecked"][0]["reason"])

    def test_a_scan_name_with_two_forms_of_a_letter(self):
        """Q580: macOS can store the letter ą as two characters."""
        whole, parts = "ksi\u0105\u017c", "ksia\u0328z\u0307"
        self.page("40.xml", "Jan Nowak", f"{whole}.jpg")
        self.write(f"{parts}.jpg", "x")
        self.assertEqual(self.known(("40.jpg", "Nowak"))[0]["unchecked_count"], 1)
        self.page(f"{parts}.xml", "Jan Nowak", f"{parts}.jpg")
        self.assertEqual(self.known((f"{whole}.jpg", "Nowak"))[0]["found_count"], 1)

    def test_a_long_table_is_read_in_one_pass(self):
        """Q580 with Q965: each row compared its name with each file."""
        files = [self.pages / f"p{number}.txt" for number in range(20000)]
        rows = [(f"x/q{number}.jpg", "Kulesza") for number in range(20000)]
        start = time.process_time()
        self.assertEqual(htr.check_known(rows, files, None, ["text"], "utf-8")["unchecked_count"], 20000)
        # One name in many folders.
        files = [self.pages / str(number) / "pages" / "p1.txt" for number in range(4000)]
        rows = [(f"x{number}/pages/p1.txt", "Kulesza") for number in range(20000)]
        self.assertEqual(htr.check_known(rows, files, None, ["text"], "utf-8")["unchecked_count"], 20000)
        self.assertLess(time.process_time() - start, 10)


class TestPatronymics(Pages):
    def inside(self, text, term):
        self.write("p.txt", text)
        report, _ = self.terms("--term", term)
        return report["matches"][0]["terms"][term].get("inside_longer_word", False) if report["matches"] else None

    def test_short_patronymics_are_other_names(self):
        """Q1576"""
        for word, name in (("Andersd:r", "Anders"), ("Andersdtr", "Anders"), ("Andersdr", "Anders"), ("Andersd.", "Anders"), ("Olofsd:r", "Olof"), ("Olofsdtr", "Olof"), ("Nilsdtr", "Nils"),
                           ("Hansd.", "Hans"), ("Hansdr.", "Hans"), ("Jansdr", "Jan"), ("Jansd.", "Jan"), ("Pietersz.", "Pieter"), ("Pietersd.", "Pieter"), ("ANDERSD:R", "Anders"),
                           ("Larsdat.", "Lars"), ("Olofsdot:", "Olof"), ("Persd:r", "Per"), ("Erichsdr", "Erich")):
            with self.subTest(word=word):
                self.assertIs(self.inside(f"Anna {word}\n", name), True)
                self.assertIs(self.inside(f"Anna {word} Lind\n", name), True)
        (self.pages / "p.txt").unlink()
        for number, text in enumerate(("Anna Andersd:r", "Brita Andersdtr", "Anders Nilsson"), 1):
            self.write(f"{number}.txt", text + "\n")
        report, out = self.terms("--term", "Anders", "--top", "2")
        self.assertEqual([match["page"] for match in report["matches"]], ["3", "1"])
        self.assertIn(htr.INSIDE_NOTE, out)

    def test_case_forms_and_longer_first_names_stay_whole(self):
        """Q1576"""
        for text, name in (("syn Anders", "Ander"), ("Anders dotter", "Anders"), ("Hans d. 3 maja", "Hans"), ("Jans dr. Lis", "Jan"), ("Arnold", "Arnold"), ("Hans", "Hans"),
                           ("Arnolda", "Arnold"), ("Edmunds", "Edmund"), ("Andersa", "Anders"), ("Andersowi", "Anders"), ("Klausem", "Klaus"), ("Mattsd", "Mattsd"), ("Ojad", "Oja")):
            with self.subTest(text=text):
                self.assertIs(self.inside(text + "\n", name), False)

    def test_a_patronymic_is_no_first_name_of_a_register(self):
        """Q1576 with Q1616"""
        self.assertEqual(self.full("Brita Andersdtr\n", "Brita Anders"), [])
        self.assertEqual(self.full("Brita Anders\n", "Brita Anders"), ["P-0001"])
