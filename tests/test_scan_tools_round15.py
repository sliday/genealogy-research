"""Check name search, the scan log, contact sheets and crops on fictional files."""
import csv
import hashlib
import json
import re
import time
import unittest
from pathlib import Path

from scripts import evidence_crop, htr_search, scan_log, scan_montage
from tests.test_scan_tools_round12 import Log
from tests.test_scan_tools_round13 import GAP, INSIDE, Folder, Image, Search

NS = 'xmlns="http://schema.primaresearch.org/PAGE/gts/pagecontent/2013-07-15"'


def text_line(text):
    return f"<TextLine><TextEquiv><Unicode>{text}</Unicode></TextEquiv></TextLine>"


class Report(Search):
    def report(self, *args):
        code, out, _ = self.run_tool(htr_search, *args, "--json")
        return code, json.loads(out), self.run_tool(htr_search, *args)[1]

    def page(self, name, body):
        return self.write(name, f"<PcGts {NS}><Page>{body}</Page></PcGts>")


class TestNames(Report):
    def test_gap_with_length_doubt_or_dashes(self):
        """Q1452"""
        for text in ("Kow[illegible: 2 letters]ski", "Kow[illegible?]ski", "Kow[--]ski", "Kow[nečitelné]ski", "Kow[illeggibile]ski", "Kow[—]ski",
                     "Kow[illegible 2 letters]ski", "Kow[unleserlich: 2 Buchstaben]ski", "Kow[nieczytelne: 2 litery]ski", "Kow[ulæselig]ski",
                     "Kow[oläsligt]ski", "Kow[nec\u030citelne\u0301]ski", "Kow[illegible]ski", "Kow(illegible: 2-3 letters?)ski"):
            with self.subTest(text):
                self.assertEqual(self.marks(f"Jan {text} syn", "Kowalski"), (0, GAP))
        self.assertEqual(self.marks("Іванъ Кул[неразб.: 1 буква]ша", "Кулеша"), (0, GAP))
        self.assertEqual(self.marks("Lewand[illegible: 4 letters] Jan", "Lewandowski"), (0, GAP))
        for text in ("Kow[a]ski", "Kow[ale]ski", "Kow - ski", "Kow--ski", "Kow [illegible: 2 letters] ski", "Kow[Jan: 2]ski", "Kow[-]ski", "Kow[1850]ski"):
            with self.subTest(text):
                self.assertNotIn("gap_in_reading", self.hit(text, "Kowalski") or {})
        for text in ("Jan[--]Kowalski", "Jan[illegible: 2 words]Kowalski"):
            self.assertEqual(self.marks(text, "Kowalski"), (0, []))
        self.assertEqual(self.hit("Kow[--]ski\nKow[illegible: 2 letters]ska", "Kowalski")["other_matching_lines"], 1)

    def test_adjectival_surname_is_a_longer_name(self):
        """Q1471"""
        self.assertEqual(self.order("Jan Kowalski", "Jan Kowal", "Jan Kowala", term="Kowal"), ["p2", "p3", "p1"])
        self.assertEqual(self.text.count("[inside a longer word]"), 1)
        for text, term in (("Adamski Karol", "Adam"), ("Stefański", "Stefan"), ("Romańska", "Roman"), ("Kowalskiego", "Kowal"), ("Адамскій", "Адам"),
                           ("Романская", "Роман"), ("Романського", "Роман"), ("Kovalský", "Koval"), ("Kowalską", "Kowal")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, INSIDE))
        for text, term in (("Kowalska", "Kowalski"), ("Kowalskiego", "Kowalski"), ("Kowalskiej", "Kowalski"), ("Buskiego", "Buski"), ("Potockiego", "Potocki"),
                           ("Adama", "Adam"), ("Stefanem", "Stefan"), ("Nowakówna", "Nowak"), ("Ковальского", "Ковальский"), ("Müllersche", "Müller"),
                           ("Kowalską", "Kowalska"), ("Іванові", "Іван"), ("Slavíka", "Slavík")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, []))

    def test_surname_at_the_end_of_another(self):
        """Q1472"""
        self.assertEqual(self.order("Петръ Селивановъ", "Иванъ Ивановъ", "Семенъ Поливановъ", term="Иванов"), ["p2", "p1", "p3"])
        self.assertEqual(self.text.count("[inside a longer word]"), 2)
        for text, term in (("Goldschmidt", "Schmidt"), ("Steinmüller", "Müller"), ("Neubauer", "Bauer"), ("Jan Zagórski", "Górski"), ("СЕЛИВАНОВЪ", "Иванов"),
                           ("Jan Zagór-\nski", "Górski"), ("Zagórskiego", "Górski")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, INSIDE))
        for text, term in (("Ново-Ивановъ", "Иванов"), ("ново-ивановъ", "Иванов"), ("ЯнИванов", "Иванов"), ("Nowokowalski", "Kowalski"), ("(Ивановъ)", "Иванов"),
                           ("„Иванова”", "Иванов"), ("Müller-Schmidt", "Schmidt"), ("НОВО-ИВАНОВЪ", "Иванов"), ("Jan Gór-\nski", "Górski"),
                           ("Maria Anna-Kowalska", "Kowalski"), ("d'Schmidt", "Schmidt"), ("Jan Kowalski", "Jan Kowalski"), ("Müller-\nSchmidt", "Schmidt")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, []))
        hit = self.hit("Петръ Селивановъ\nИванъ Ивановъ", "Иванов")
        self.assertEqual((hit["line"], hit["other_matching_lines"], hit["other_loose_lines"]), ("Иванъ Ивановъ", 1, 1))

    def test_latin_genitive(self):
        """Q1474"""
        for text, term in (("filius Petri Kowalski", "Petrus"), ("Jacobi et Annae", "Jacobus"), ("Pauli Nowak", "Paulus"), ("Petro Lis", "Petrus"),
                           ("per Petrum", "Petrus"), ("Petrus", "Petrus"), ("Nicolai", "Nicolaus"), ("PETRI", "Petrus"), ("Petri", "Petrus|Piotr"),
                           ("Matthaei", "Matthaeus")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, []))
        for text, term in (("Petronella", "Petrus"), ("Petrikowski", "Petrus"), ("Petrina", "Petrus"), ("Petra", "Petrus"), ("Salpetri", "Petrus"),
                           ("Paulina", "Paulus"), ("Krai", "Kraus"), ("Piotr", "Petrus")):
            with self.subTest(text):
                self.assertIsNone(self.hit(text, term))
        found = self.search("filius Petri", terms=["Petrus", "Petri"])[0]["terms"]
        self.assertEqual(list(found), ["Petri"])

    def test_short_russian_adjective(self):
        """Q1174"""
        for text, term in (("Марія Бѣлая, вдова", "Белый"), ("жена Ивана Бѣлаго", "Белый"), ("Анна Малая", "Малый"), ("Иванъ Бѣлый", "Белый"), ("Петру Малому", "Малый"),
                           ("съ Бѣлымъ", "Белый"), ("Бѣлыхъ", "Белый"), ("Іванъ Бѣлой", "Белый"), ("Иванъ Бѣлый", "Белая"), ("Анна Рыжая", "Рыжий")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, []))
        for text, term in (("Белякъ", "Белый"), ("Малахова", "Малый"), ("Бѣлавина", "Белый"), ("Небѣлая", "Белый"), ("Мартинъ", "Мария"), ("Маркъ", "Марии")):
            with self.subTest(text):
                self.assertIsNone(self.hit(text, term))
        self.assertEqual(htr_search.parse_terms(["Мария"])[0].patterns, [("мария", True)])
        self.assertEqual(len(htr_search.parse_terms(["Василий"])[0].patterns), 1)

    def test_other_lines_are_listed(self):
        """Q1061"""
        text = "Anna Ostrowska\nx\nOstrowski\ny\nOstro-\nwska\nz\nOstrowska\nOstrowskiego\n"
        hit = self.hit(text, "Ostrowska", "--locations")
        self.assertEqual((hit["other_matching_lines"], hit["other_transcription_lines"]), (4, [[3], [5, 6], [8], [9]]))
        self.assertIn("(+4 more lines) [other lines=3, 5-6, 8, 9]", self.text)
        self.assertNotIn("other_transcription_lines", self.hit(text, "Ostrowska"))
        self.assertNotIn("other lines", self.text)
        self.assertNotIn("other_transcription_lines", self.hit("Anna Ostrowska", "Ostrowska", "--locations"))
        self.assertNotIn("other lines", self.text)
        hit = self.hit("Jan Nowak\nPiotr Nowakowski\nAnna Nowak", "Nowak", "--locations")
        self.assertEqual(hit["other_transcription_lines"], [[2], [3]])
        self.assertIn("(+1 more line) (+1 looser line) [other lines=2, 3]", self.text)
        hit = self.hit("Marianna Nowa\nkowska\nMarianna Nowa\nkowska", "Nowakowska", "--locations")
        self.assertEqual(hit["other_transcription_lines"], [[3, 4]])


class TestPages(Report):
    def test_lines_without_text(self):
        """Q1458"""
        self.page("0001.xml", text_line("Jan Kowalski") + "<TextLine/>" * 3 + text_line(" "))
        self.page("0002.xml", text_line("Anna Lis") * 3)
        code, report, text = self.report(self.root, "--term", "Kowalski")
        self.assertEqual((code, report["input_coverage_complete"], report["pages_without_text"]), (0, False, []))
        self.assertEqual(report["pages_with_empty_lines"], [{"file": str(self.root / "0001.xml"), "lines_without_text": 4, "lines": 5}])
        self.assertIn("4 of 5 lines have no text on 1 page", text)
        self.assertIn("0001.xml", text)
        self.assertNotIn("0002.xml", text)
        self.page("0003.xml", text_line("Anna Lis") + "<TextLine/>")
        self.assertIn("5 of 7 lines have no text on 2 pages", self.report(self.root, "--term", "Kowalski")[2])

    def test_full_pages_name_no_empty_line(self):
        """Q1458"""
        region = "<TextRegion><TextLine/><TextLine/><TextEquiv><Unicode>Jan Lis\nAnna Lis</Unicode></TextEquiv></TextRegion>"
        words = "<TextLine><Word><TextEquiv><Unicode>Jan</Unicode></TextEquiv></Word></TextLine>"
        for body in (text_line("Jan Lis"), region, words, f"<TextRegion>{text_line('Jan')}</TextRegion>"):
            with self.subTest(body):
                self.page("0001.xml", body)
                _, report, text = self.report(self.root, "--term", "Kowalski")
                self.assertEqual((report["pages_with_empty_lines"], report["input_coverage_complete"]), ([], True))
                self.assertNotIn("have no text", text)
        self.page("0001.xml", "<TextLine/>")
        _, report, _ = self.report(self.root, "--term", "Kowalski")
        self.assertEqual((report["pages_with_empty_lines"], len(report["pages_without_text"])), ([], 1))

    def test_table_cells(self):
        """Q1459"""
        equiv = "<TextEquiv><Unicode>Anna Nowak</Unicode></TextEquiv>"
        self.page("0001.xml", f"<TableRegion><TableCell>{text_line('Jan Lis')}</TableCell><TableCell>{equiv}</TableCell></TableRegion>")
        hit = self.report(self.root, "--term", "Nowak")[1]["matches"][0]["terms"]["Nowak"]
        self.assertEqual(hit, {"edits": 0, "line": "Anna Nowak"})
        path = self.page("0001.xml", f"<TableRegion><TableCell>{text_line('Anna Nowak')}{equiv}</TableCell><TableCell/></TableRegion>")
        self.assertEqual(htr_search.read_lines(path, ["text"]), [["Anna Nowak"]])

    def test_scans_without_text(self):
        """Q1461"""
        for name in ("f_0001.jpg", "f_0002.jpg", "f_0001.txt"):
            self.write(name, "Jan Lis")
        code, report, text = self.report(self.root, "--term", "Kowalski")
        self.assertEqual((code, report["scans_without_text"], report["input_coverage_complete"]), (0, [str(self.root / "f_0002.jpg")], False))
        self.assertIn("Scans without page text (1): ", text)
        self.assertIn("f_0002.jpg", text)
        for name in ("f_0002.txt", "f_0002.jpg.txt", "f_0002_ocr.txt", "F_0002.TXT", "page/f_0002.xml"):
            with self.subTest(name):
                path = self.write(name, f"<PcGts>{text_line('Anna Maria Lis')}</PcGts>".replace("<PcGts>", "<PcGts><Page>").replace("</PcGts>", "</Page></PcGts>")
                                  if name.endswith("xml") else "Anna Maria Lis")
                _, report, text = self.report(self.root, "--term", "Kowalski")
                self.assertEqual(report["scans_without_text"], [])
                self.assertNotIn("Scans without", text)
                path.unlink()

    def test_text_belongs_to_the_longest_scan_name(self):
        """Q1461"""
        for name in ("f_0001.jpg", "f_0001_2.jpg", "f_0001_2_ocr.txt"):
            self.write(name, "Jan Lis")
        report = self.report(self.root, "--term", "Nowak")[1]
        self.assertEqual((report["scans_without_text"], report["input_coverage_complete"]), ([str(self.root / "f_0001.jpg")], False))

    def test_unrelated_images_stay_quiet(self):
        """Q1461"""
        self.write("p1.txt", "Jan Lis")
        for name in ("map.png", "photo.jpg", "img/a_1.jpg"):
            self.write(name, "x")
        self.assertEqual(self.report(self.root, "-r", "--term", "Kowalski")[1]["scans_without_text"], [])
        case = self.root / "case"
        case.mkdir()
        for name in ("crops/X-1.png", "crops/X-1-page.jpg", "crops/X-1.json", "v/f_1.jpg", "v/f_1.txt"):
            (case / name).parent.mkdir(exist_ok=True)
            (case / name).write_text('{"region_id": "X-1", "image_sha256": "0", "box_pixels": []}' if name.endswith("json") else "Jan Lis", encoding="utf-8")
        _, report, _ = self.report(case, "-r", "--term", "Kowalski")
        self.assertEqual((report["scans_without_text"], report["input_coverage_complete"]), ([], True))
        self.write("w/scan 7.jpg", "x")
        self.write("w/scan 8.jpg", "x")
        self.write("w/scan 7.txt", "Jan Lis")
        self.page("w/export.xml", text_line("Anna Lis")).write_text(
            f'<PcGts><Page imageFilename="scan 8.jpg">{text_line("Anna Lis")}</Page></PcGts>', encoding="utf-8")
        self.assertEqual(self.report(self.root / "w", "--term", "Kowalski")[1]["scans_without_text"], [])

    def test_saved_error_replies(self):
        """Q1457"""
        self.write("p1.txt", "Jan Kowalski")
        self.write("p2.txt", "<!DOCTYPE html>\n<html><body>Please log in anna@example.org</body></html>")
        self.write("p3.txt", '{"error":"Too many requests"}')
        self.write("p4.xml", "<html><body>Please log in</body></html>")
        self.write("p5.xml", "<!DOCTYPE html><html><body>Log in<br></body></html>")
        self.write("p6.txt", '\ufeff \n{"message": "Forbidden", "status": 403}')
        code, report, text = self.report(self.root, "--term", "Nowak")
        self.assertEqual((code, report["pages_with_text"], len(report["pages_failed"]), report["input_coverage_complete"]), (1, 1, 5, False))
        self.assertEqual(text.count("web page or an error message. Download the page text again"), 5)
        for private in ("Too many", "example.org", "Forbidden"):
            self.assertNotIn(private, text)

    def test_ordinary_pages_still_count(self):
        """Q1457"""
        pages = ("Jan <br> Nowak", "<br>Jan Nowak", "{Jan} Nowak", '{"text": "Jan Nowak", "error": null}', "<unclear>Jan</unclear> Nowak", "{ \nJan Nowak",
                 "error: Nowak", '{"error": "", "x": "Nowak"}', "<b>Nowak</b> html", "<p>Нowak</p>\nJan Nowak", "«Jan» Nowak")
        for number, text in enumerate(pages, 1):
            self.write(f"p{number}.txt", text)
        code, report, _ = self.report(self.root, "--term", "Nowak")
        self.assertEqual((code, report["pages_failed"], report["pages_matched"]), (0, [], len(pages)))
        self.assertIn("(PcGts)", self.report(self.write("a.xml", "<TEI/>"), "--term", "Nowak")[2])

    def test_same_text_under_several_names(self):
        """Q1456"""
        for number in range(1, 6):
            self.write(f"p{number}.txt", "Jan Kowalski syn Piotra")
        self.write("p6.txt", "Jan Kowalski syn Piotra\nAnna")
        self.write("p7.txt", "Jan Kowalski syn Piotra\nMaria")
        _, report, text = self.report(self.root, "--term", "Nowak")
        names = [str(self.root / f"p{n}.txt") for n in range(1, 6)]
        self.assertEqual(report["same_text_files"], [{"file": names[0], "copies": names[1:]}])
        line, = (line for line in text.splitlines() if "same text" in line)
        for name in names:
            self.assertIn(name, line)
        self.assertNotIn("p6.txt", line)
        self.assertIn("ownload", line)
        for number, name in enumerate(("Jan Pustelnik syn Piotra", "Hans Leermann Sohn des Otto", "Николай Пустов сын Петра")):
            for copy in "ab":
                self.write(f"n{number}{copy}.txt", name)
        self.assertEqual(len(self.report(self.root, "--term", "Nowak")[1]["same_text_files"]), 4)

    def test_blank_pages_and_exports_are_no_copies(self):
        """Q1456"""
        for number, text in enumerate(("[blank]", "Strona pusta", "This page intentionally left blank", "Seite ohne Text", "пустая страница, записей нет",
                                       "Diese Seite wurde absichtlich leer gelassen", "Diese Seite wurde absichtlich leer gelassen und enthält keine Einträge.",
                                       "Эта страница пустая и не содержит никаких записей о рождении", "Ця сторінка порожня і не містить жодних записів"), 1):
            self.write(f"p{number}a.txt", text)
            self.write(f"p{number}b.txt", text)
        self.write("f_1.txt", "Jan Kowalski syn Piotra")
        self.page("page/f_1.xml", text_line("Jan Kowalski syn Piotra"))
        _, report, text = self.report(self.root, "-r", "--term", "Nowak")
        self.assertEqual(report["same_text_files"], [])
        self.assertNotIn("same text", text)
        self.write("w/f_1.txt", "Jan Kowalski syn Piotra")
        self.assertEqual(len(self.report(self.root, "-r", "--term", "Nowak")[1]["same_text_files"][0]["copies"]), 1)


class TestLog(Log):
    def test_next_that_jumps_ahead(self):
        """Q1468"""
        err = self.save(6, 77)
        self.assertIn("images 7 to 76", err)
        self.assertIn("--next", err)
        self.assertEqual(err.count("\n"), 1)
        self.clear()
        self.save(5, 6)
        self.assertIn("7 to 76", self.save(6, 77))
        self.assertEqual(self.resume()["skipped"], [["7", "76"]])
        self.assertEqual(self.save(77, 78), "")
        self.assertEqual(self.resume()["skipped"], [["7", "76"]])
        self.clear()
        self.save("0005", "0006")
        self.assertIn("0007 to 0076", self.save("0006", "0077"))

    def test_usual_next_stays_quiet(self):
        """Q1468"""
        for image, following, extra in ((6, 7, ()), (6, 8, ()), (6, 16, ()), (6, 5, ()), (6, "folio 77", ()), ("f6", 77, ()), (6, "x", ())):
            with self.subTest(following=following):
                self.clear()
                self.assertEqual(self.save(image, following, *extra), "")
        self.clear()
        self.assertEqual(self.save(6, 77, "--year", 1758, status="triaged"), "")
        self.assertEqual(self.save(6, 77, status="triaged"), "")

    def test_year_that_leaps_ahead(self):
        """Q1467"""
        self.save(10, 11, "--year", 1758)
        err = self.save(11, 12, "--year", 1859)
        self.assertEqual(err.count("\n"), 1)
        for part in ("image 11", "1859", "image 10", "1758"):
            self.assertIn(part, err)
        self.assertEqual(self.save(11, 12, "--year", 1759), "")
        found = self.resume("--find-year", 1770)["find_year"]
        self.assertNotIn("both dates", found["check"])
        self.save(11, 12, "--year", 1859)
        self.assertIn("read both dates again", self.resume("--find-year", 1770)["find_year"]["check"])
        self.assertEqual(self.save(300, 301, "--year", 1860, status="triaged"), "")

    def test_future_year_is_refused(self):
        """Q1467"""
        for args in (("--image", 12, "--status", "read", "--note", "n", "--next", "x", "--year", 7591), ("--resume", "--find-year", 7591)):
            with self.assertRaises(SystemExit) as caught:
                self.run_tool(scan_log, "--case-dir", self.root, "--unit", "Mill", *args)
            self.assertEqual(caught.exception.code, 2)
        self.assertFalse((self.root / "scan-log.jsonl").exists())

    def test_close_unit_label(self):
        """Q1160"""
        self.save(104, 105, unit="Parish C, baptisms, no index")
        self.save(105, 106, unit="Parish C, baptisms, no index")
        err = self.save(106, 107, unit="Parish C, baptism, no index")
        for part in ("'Parish C, baptisms, no index'", "105", "log this image again under that label"):
            self.assertIn(part, err)
        self.assertEqual(err.count("\n"), 1)
        err = self.save(1, 2, unit="Mill")
        self.assertIn("New unit label in this log: 'Mill'. Use --list-units", err)
        self.assertNotIn("again under", err)
        self.assertEqual(self.save(2, 3, unit="Mill"), "")
        self.save(1, 2, unit="Fonte Boa, vol. 1, 1850-1860")
        for unit in ("Fonte Boa, vol. 2, 1850-1860", "Fonte Boa, vol. 1, 1850-1861"):
            self.assertNotIn("again under", self.save(1, 2, unit=unit))

    def test_backward_review(self):
        """Q1274"""
        self.save(100, 99)
        err = self.save(95, 94)
        self.assertIn("No entry yet for images 96 to 99.", err)
        self.assertEqual(err.count("\n"), 1)
        self.assertEqual(self.resume()["skipped"], [["96", "99"]])
        self.assertEqual(self.save(99, 98), "")
        self.assertNotIn("skipped", self.resume())
        self.save(94, 93)
        self.assertEqual(self.resume()["skipped"], [["96", "98"]])
        self.clear()
        self.save("100", "099")
        self.assertEqual(self.save("099", "098"), "")
        self.assertIn("096 to 098", self.save("095", "094"))
        self.assertEqual(self.resume()["skipped"], [["096", "098"]])

    def test_way_back_is_no_backward_review(self):
        """Q1274"""
        self.save(40, 41)
        self.save(112, 41, status="triaged")
        self.assertEqual(self.save(30, 31), "")
        self.clear()
        self.save(100, 99)
        self.assertEqual(self.save(96, 99), "")
        self.clear()
        self.save("010", "011")
        self.save("014", "011")
        self.assertNotIn("skipped", self.resume())
        self.clear()
        self.save(48, 47)
        self.assertIn("No entry yet for images 47, 49 to 59.", self.save(60, 61))
        # An image above all earlier ones fills no gap.
        self.clear()
        self.save(48, 47)
        self.save(46, 45)
        self.assertIn("49 to 59", self.save(60, 61))
        self.assertIn(["49", "59"], self.resume()["skipped"])

    def test_second_copy_of_the_log(self):
        """Q1466"""
        self.save(1, 2)
        base = ("--case-dir", self.root)
        for args in (("--unit", "Mill", "--resume"), ("--list-units",)):
            self.assertEqual(self.run_tool(scan_log, *base, *args)[2], "")
        for name in ("scan-log 2.jsonl", "scan-log (conflicted copy).jsonl", "scan-log (a@example.org).jsonl"):
            (self.root / name).write_text("{}", encoding="utf-8")
        (self.root / "scan-log.txt").write_text("x", encoding="utf-8")
        for args in (("--unit", "Mill", "--resume"), ("--list-units",)):
            code, out, err = self.run_tool(scan_log, *base, *args)
            self.assertEqual((code, err.count("\n")), (0, 1))
            json.loads(out)
            for part in ("scan-log 2.jsonl", "scan-log (conflicted copy).jsonl"):
                self.assertIn(part, err)
            self.assertNotIn("example.org", err)
            self.assertNotIn("scan-log.txt", err)

    def test_long_log_stays_fast(self):
        with (self.root / "scan-log.jsonl").open("w", encoding="utf-8") as log:
            for n in range(60000, 0, -2):
                log.write(json.dumps(dict(timestamp="t", unit="Mill", image=str(n), status="read", note="n", next=str(n - 1))) + "\n")
        start = time.process_time()
        self.assertEqual(self.resume()["skipped_ranges"], 29999)
        self.assertLess(time.process_time() - start, 5)


class TestPhotoNames(Folder):
    def test_separated_date_and_time(self):
        """Q1367"""
        for name, token in (("2026-07-12 10.15.30.jpg", "20260712101530"), ("photo_2026-07-12_10-15-30.jpg", "20260712101530"),
                            ("Screenshot 2026-07-12 101530.png", "20260712101530"), ("Screenshot 2026-07-12 001530.png", "20260712001530"),
                            ("2026-07-12 00.15.30.jpg", "20260712001530"), ("Screenshot_2026-07-12-10-15-30.png", "20260712101530"),
                            ("2026_07_12_10_15_30.jpg", "20260712101530"), ("2026-07-12 10.15.30 (1).jpg", "20260712101530"), ("photo_3@12-07-2026_10-15-30.jpg", "3"),
                            # Ordinary numbers keep their reading.
                            ("f_0031.jpg", "0031"), ("2026-07-12_0031.jpg", "0031"), ("2026-07-12 000031.jpg", "000031"), ("2026-07-12_10-15-30_0007.jpg", "0007"),
                            ("1879-05-12 10.15.30.jpg", "30"), ("2026-07-12.jpg", "12"), ("2026-13-12 10.15.30.jpg", "30"), ("2026-07-12 10.75.30.jpg", "30"),
                            ("act 12-05-2024_31.jpg", "31"), ("2026-07-12 10-15.jpg", "15")):
            with self.subTest(name):
                self.assertEqual(scan_montage.frame_token(Path(name)), token)
        start = time.process_time()
        for text in ("2026-07-12 10.15.30", "2026-07-12 ", "photo_3@12-07-2026_"):
            scan_montage.frame_token(Path((text * 250)[:250] + ".jpg"))
        self.assertLess(time.process_time() - start, 5)


@unittest.skipUnless(Image, "Pillow is not installed")
class TestSheets(Folder):
    def scan(self, name, size=(40, 60)):
        (self.root / "scans").mkdir(exist_ok=True)
        Image.new("L", size, 200).save(self.root / "scans" / name)

    def build(self, box, *args, out="out"):
        return self.run_tool(scan_montage, self.root / "scans", "--out", self.root / out, "--box", box, *args)

    def test_dropbox_names_keep_their_order(self):
        """Q1367"""
        names = ("2026-07-12 10.15.30.jpg", "2026-07-12 10.15.42.jpg", "2026-07-12 10.16.05.jpg")
        for name in names:
            self.scan(name)
        self.assertEqual(tuple(p.name for p in scan_montage.select_frames(self.root / "scans", None, None)), names)
        code, out, err = self.build("0,0,1,1")
        self.assertEqual(code, 0)
        self.assertIn("strip-20260712101530-20260712101605.jpg", out)
        self.assertNotIn("Missing", err)

    def test_tall_column(self):
        """Q1451"""
        for number in range(1, 13):
            self.scan(f"f_{number:04d}.png", (240, 320))
        box = "0.10,0.05,0.25,0.95"
        code, out, err = self.build(box)
        self.assertEqual((code, out), (2, ""))
        self.assertNotIn("Fix the issue", err)
        self.assertNotIn("--first", err)
        per_sheet, width = re.search(r"--per-sheet (\d+)", err)[1], re.search(r"--width (\d+)", err)[1]
        self.assertEqual(self.build(box, "--per-sheet", per_sheet, out="a")[0], 0)
        self.assertEqual(self.build(box, "--per-sheet", int(per_sheet) + 1, out="b")[0], 2)
        self.assertEqual(self.build(box, "--width", width, out="c")[0], 0)
        self.assertEqual(self.build(box, "--width", int(width) + 5, out="d")[0], 2)
        self.assertEqual(self.build("0,0,1,1", out="e")[0], 0)

    def test_height_follows_rotation_and_half(self):
        """Q1451"""
        for number in range(1, 4):
            self.scan(f"f_{number}.png", (601, 40))
        self.assertEqual(self.build("0,0,1,1", out="a")[0], 0)
        err = self.build("0,0,1,1", "--rotate", "90", "--per-sheet", "12", "--width", "2000")[2]
        self.assertIn("--per-sheet 2", err)
        self.scan("f_4.png", (4, 600))
        err = self.build("0,0,1,1", "--first", "4")[2]
        self.assertNotIn("--per-sheet", err)
        self.assertEqual(self.build("0,0,1,1", "--first", "4", "--width", re.search(r"--width (\d+)", err)[1], out="b")[0], 0)


@unittest.skipUnless(Image, "Pillow is not installed")
class TestCrops(Folder):
    def crop(self, source, image, notes="", stored=b"other"):
        Image.new("L", (40, 60), 200).save(self.root / image)
        tables = {"artifact-register.csv": dict(artifact_id="A-1", source_url_or_path=source, sha256=hashlib.sha256(stored).hexdigest(), access_notes=""),
                  "artifact-region.csv": dict(region_id="X-1", artifact_id="A-1", image_path=image, locator="page 3", box="0,0,1,1", rotation="",
                                              transcription="", language="", reading_status="", notes=notes)}
        for table, row in tables.items():
            with (self.root / table).open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, list(row))
                writer.writeheader()
                writer.writerow(row)
        code, _, err = self.run_tool(evidence_crop, "--case-dir", self.root, "--replace")
        self.assertEqual(code, 0, err)
        self.assertIs(json.loads((self.root / "crops/X-1.json").read_text(encoding="utf-8"))["matches_artifact_sha256"], False)
        return "Warning" in err

    def test_exported_pages(self):
        """Q982"""
        for source, image, notes, warns in (("sources/vol.pdf", "p3.png", "", False), ("sources/vol.pdf", "p3.png", "exported from vol.pdf", False),
                                            ("scan.png", "p3.png", "exported from scan.png", False), ("scan.png", "scan.png", "", True),
                                            ("scan.png", "p3.png", "", True), ("a/scan.tif", "scan.tif", "", True), ("vol.tif", "p3.png", "", False),
                                            ("https://example.org/scan.tif?x=1", "scan.tif", "", True)):
            with self.subTest(source=source, image=image, notes=notes):
                self.assertEqual(self.crop(source, image, notes), warns)


class TestSpeed(Search):
    def test_long_input_stays_fast(self):
        lines = ["Kow[illegible: " * 7000, "Kow[illegible: 2 letters]" * 4000 + "ski", "Kow[--]" * 14000, "[" + "-" * 100000, "Ivanov" * 16000, "ivanov" * 16000,
                 "ЯнИванов" * 12000, "петри" * 20000, "petri" * 20000, "белая" * 20000, "kowalski" * 12000, "a-" * 50000 + "Ivanov", "[illegible " + "1" * 100000]
        start = time.process_time()
        for value in ("Kowalski", "Kowal", "Ivanov", "Иванов", "Petrus", "Белый"):
            terms = htr_search.parse_terms([value])
            for line in lines:
                result = htr_search.search_page("p", [[line]], terms, None)
                htr_search.count_other_lines(terms[0], [[line]], None, result.locations.get(value, (9,)))
        self.assertLess(time.process_time() - start, 30)


if __name__ == "__main__":
    unittest.main()
