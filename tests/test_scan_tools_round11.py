"""Check scan log advice, name search order and crop notes on fictional files."""
import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import evidence_audit, evidence_crop, htr_search, scan_log

try:
    from PIL import Image
except ImportError:
    Image = None


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def run_tool(self, tool, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = tool.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()


class Log(Folder):
    def save(self, image, *extra, status="read", unit="Mill", next="next page"):
        code, _, err = self.run_tool(scan_log, "--case-dir", self.root, "--unit", unit, "--image", image,
                                     "--status", status, "--note", "n", "--next", next, *extra)
        self.assertEqual(code, 0, err)
        return err

    def fill(self, first, last, unit="Mill", status="read"):
        with (self.root / "scan-log.jsonl").open("a", encoding="utf-8") as log:
            for n in range(first, last + 1):
                log.write(json.dumps(dict(timestamp="t", unit=unit, image=str(n), status=status, note="n", next="x")) + "\n")

    def resume(self, *extra):
        code, out, err = self.run_tool(scan_log, "--case-dir", self.root, "--unit", "Mill", "--resume", *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def units(self):
        units = json.loads(self.run_tool(scan_log, "--case-dir", self.root, "--list-units")[1])["units"]
        return [{key: value for key, value in unit.items() if key != "last_entry"} for unit in units]


class TestStopPoint(Log):
    def test_new_limit_counts_all_images(self):
        """FIX-2"""
        self.fill(1, 61)
        err = self.save(62, "--stop-after", 40, "--then", "Read 40 more pages.")
        self.assertIn("62 images logged, limit 40", err)
        self.assertIn("For 40 more, use --stop-after 102.", err)
        self.assertNotIn("Do this now", err)
        self.assertEqual(self.save(63, "--stop-after", 103, "--then", "Write."), "")
        self.save(64, "--stop-after", 64, "--then", "Write.")
        self.assertNotIn("more, use", self.save(65))

    def test_notice_separates_read_and_pending(self):
        """Q1055"""
        self.save(1, "--stop-after", 60, "--then", "Write.")
        self.fill(2, 42)
        self.fill(43, 59, status="blocked")
        self.fill(43, 43, status="blocked")
        err = self.save(60, status="unreadable")
        self.assertIn("60 images logged, limit 60. Of these, 42 are read and 18 pending.", err)
        found = self.resume()
        self.assertEqual(found["stop_point"]["logged"], 60)
        self.assertEqual(found["stop_point_images"], {"read": 42, "pending": 18})

    def test_all_read_names_no_pending(self):
        """Q1055"""
        self.assertNotIn("pending", self.save(1, "--stop-after", 1, "--then", "Write."))

    def test_step_stands_apart_from_advice(self):
        """Q1069"""
        for step in ("Write to the archive", "Write to the archive.", "Написать в архив!"):
            err = self.save(1, "--stop-after", 1, "--then", step) + self.save(2)
            self.assertEqual(err.count(f"now: {step}\nSet a new --stop-after"), 2)

    def test_unit_list_shows_reached_limits(self):
        """Q1056"""
        self.save(1, "--stop-after", 5, "--then", "Write to the archive")
        self.save(1, unit="Other")
        self.assertEqual(self.units()[0]["stop_point"], {"after": 5, "logged": 1, "reached": False})
        self.fill(2, 6)
        self.assertEqual(self.units(), [
            {"unit": "Mill", "read": 6, "pending": 0,
             "stop_point": {"after": 5, "logged": 6, "reached": True, "then": "Write to the archive"}},
            {"unit": "Other", "read": 1, "pending": 0}])


class TestFindYear(Log):
    def find(self, year, *pairs):
        (self.root / "scan-log.jsonl").unlink(missing_ok=True)
        for image, value in pairs:
            self.save(image, "--year", value) if isinstance(value, int) else self.save(image, status=value)
        return self.resume("--find-year", year)["find_year"]

    def test_dated_image_gives_the_start_interval(self):
        """FIX-1"""
        found = self.find(1763, (40, 1758), (61, 1761), (75, 1763), (80, 1763))
        self.assertEqual((found["image"], found["starts_in"]), ("75", ["62", "75"]))
        self.assertIn("Image 75 is already dated 1763. The year starts in images 62 to 75.", found["check"])
        self.assertIn("such as 68", found["check"])
        self.assertNotIn("estimate", found["check"])

    def test_dated_image_beside_an_earlier_year(self):
        """FIX-1"""
        found = self.find(1761, ("010", 1758), ("011", 1761))
        self.assertIn("starts on image 011", found["check"])
        self.assertIn("or before it", self.find(1758, ("010", 1758), ("011", 1761))["check"])

    def test_no_image_between_two_years(self):
        """FIX-1"""
        found = self.find(1759, (10, 1758), (11, 1761))
        self.assertIn("no image lies between it and image 10, dated 1758", found["check"])
        self.assertNotIn("estimate", found["check"])

    def test_estimate_never_names_a_dated_image(self):
        """FIX-1"""
        self.assertEqual(self.find(1767, (10, 1758), (12, 1768))["image"], "11")
        self.assertEqual(self.find(1757, (40, 1758), (41, 1768))["image"], "39")
        self.assertIn("seems to be the first image", self.find(1750, (1, 1758), (9, 1768))["check"])

    def test_blocked_guess_gets_a_neighbor(self):
        """FIX-1"""
        ends = (10, 1758), (50, 1762)
        found = self.find(1759, *ends, (20, "blocked"), (21, "unreadable"))
        self.assertEqual(found["image"], "20")
        self.assertIn("Image 20 is logged as blocked. Read the date on image 19 ", found["check"])
        found = self.find(1759, (10, 1758), (12, 1760), (11, "blocked"))
        self.assertIn("Image 11 is logged as blocked or unreadable", found["check"])
        found = self.find(1760, (10, 1758), (13, 1760), (11, "blocked"), (12, "blocked"))
        self.assertIn("Images 11 to 12 are logged as blocked", found["check"])

    def test_open_guess_keeps_the_advice(self):
        """FIX-1"""
        plain = "This is an estimate. Read the date on that image and log it with --year."
        for other in ((20, "triaged"), (20, "read"), (30, "blocked")):
            found = self.find(1759, (10, 1758), (50, 1762), other)
            self.assertEqual((found["image"], found["check"]), ("20", plain))


class TestSaveNotes(Log):
    def test_names_a_damaged_line_at_each_save(self):
        """Q775"""
        self.assertEqual(self.save(1), "")
        log = self.root / "scan-log.jsonl"
        row = log.read_text(encoding="utf-8")
        for damaged in ('{"unit": "Mill", "image": "2', '{"unit": "Other", "image": "2', '{"unit": "Other", broken}',
                        row.strip() + row.strip(), row.strip().replace('"status": "read"', '"status": "read", "status": "read"'), ""):
            with self.subTest(damaged=damaged):
                log.write_text("\ufeff" + row + damaged + "\n\n", encoding="utf-8")
                err = self.save(3)
                self.assertIn("Line 2", err)
                self.assertNotIn('"image"', err)
                self.assertIn('"image": "3"', log.read_text(encoding="utf-8").splitlines()[-1])
        log.write_text("\ufeff" + row + row, encoding="utf-8")
        self.assertEqual(self.save(1), "")

    def test_unit_list_shows_the_time_of_the_last_entry(self):
        """Q128"""
        self.save(1)
        self.save(2)
        rows = [json.loads(line) for line in (self.root / "scan-log.jsonl").read_text(encoding="utf-8").splitlines()]
        code, out, _ = self.run_tool(scan_log, "--case-dir", self.root, "--list-units")
        unit, = json.loads(out)["units"]
        self.assertEqual((code, unit["unit"], scan_log.moment(unit["last_entry"])), (0, "Mill", scan_log.moment(rows[-1]["timestamp"])))

    def test_names_skipped_images(self):
        """Q1057"""
        self.save(46, next="47")
        err = self.save(49, next="50")
        self.assertIn("No entry yet for images 47 to 48.", err)
        self.assertEqual(err.count("\n"), 1)
        self.assertEqual(self.save(47, next="48"), "")
        self.assertIn("for image 48.", self.save(50, next="51"))

    def test_padded_gap_with_an_entry_inside(self):
        """Q1057"""
        self.save("009")
        self.save("006", next="007")
        self.assertIn("images 007 to 008, 010.", self.save("011"))

    def test_expected_images_stay_quiet(self):
        """Q1057"""
        self.save(46, next="47")
        self.save(9, unit="Other")
        self.assertEqual(self.save(47, next="folio 5"), "")
        self.assertEqual(self.save(60, next="200"), "")
        self.assertEqual(self.save(200, next="201"), "")
        self.assertEqual(self.save(100, next="101"), "")
        self.assertEqual(self.save("лист 9", next="300"), "")
        self.assertEqual(self.save("титул"), "")

    def test_backward_year_is_named(self):
        """Q1071"""
        self.assertEqual(self.save(45, "--year", 1758), "")
        self.assertEqual(self.save(50, "--year", 1785), "")
        err = self.save(60, "--year", 1759)
        self.assertEqual(err.count("\n"), 1)
        for part in ("image 60 is dated 1759", "image 50 is dated 1785", "new section"):
            self.assertIn(part, err)
        self.assertIn("but image 45 is dated 1758. ", self.save(48, "--year", 1700))

    def test_both_neighbors_can_disagree(self):
        """Q1071"""
        self.save(10, "--year", 1758)
        self.save(30, "--year", 1700)
        err = self.save(20, "--year", 1730)
        self.assertIn("image 10 is dated 1758 and image 30 is dated 1700", err)

    def test_years_in_order_stay_quiet(self):
        """Q1071"""
        for image, year in ((10, 1758), (30, 1760), (20, 1758), (25, 1760), (30, 1761), ("folio 2", 1700), (40, 1761)):
            self.assertEqual(self.save(image, "--year", year), "")
        self.assertEqual(self.save(5, "--year", 1900, unit="Mill")[:19], "Years run backward:")
        self.assertEqual(self.save(5, "--year", 1757), "")

    def test_changed_result_is_named(self):
        """Q978"""
        self.assertEqual(self.save("031", status="partial"), "")
        self.assertEqual(self.save("031"), "")
        self.assertEqual(self.save("031"), "")
        self.assertEqual(self.save("032", status="triaged"), "")
        self.assertEqual(self.save("031", status="triaged"),
                         "Image 031 was logged as read. It is now triaged. Check the image number.\n")
        self.assertEqual(self.save("031", status="blocked"), "")

    def test_very_long_number_is_saved(self):
        """Q1057"""
        self.save("1".zfill(19), next="2".zfill(19))
        self.assertIn(f"images {'2'.zfill(19)} to {'3'.zfill(19)}", self.save("4".zfill(19)))
        self.assertEqual(self.save("5".zfill(5000), next="6"), "")
        (self.root / "scan-log.jsonl").unlink()
        self.save(1, next="2")
        self.assertEqual(self.save("1" * 5000, next="9" * 5000), "")
        self.assertEqual(self.save(2), "")

    def test_long_log_stays_fast(self):
        """FIX-1, FIX-2"""
        self.save(1, "--stop-after", 90000, "--then", "Write.", "--year", 1700)
        self.fill(2, 20000, status="blocked")
        start = time.process_time()
        self.save(20001, "--year", 1800)
        self.resume("--find-year", 1750)
        self.assertLess(time.process_time() - start, 2)


class Search(Folder):
    def search(self, pages, *terms):
        for name, text in pages.items():
            (self.root / name).write_text(text, encoding="utf-8")
        args = [self.root, *(part for term in terms for part in ("--term", term))]
        self.text = self.run_tool(htr_search, *args)[1]
        return json.loads(self.run_tool(htr_search, *args, "--json")[1])["matches"]

    def test_near_spelling_beats_crossed_words(self):
        """Q1059"""
        found = self.search({"p1.txt": "Jana Sikory", "p2.txt": "w obecności Jana Sikory\nPiotr Janasek"}, "Janasik")
        self.assertEqual([m["page"] for m in found], ["p2", "p1"])
        self.assertEqual(found[0]["terms"]["Janasik"], {"edits": 1, "line": "Piotr Janasek", "other_matching_lines": 1})
        self.assertTrue(found[1]["terms"]["Janasik"]["crosses_words"])

    def test_near_spelling_must_stay_in_one_word(self):
        """Q1059"""
        for term, text, line in (("Janasik", "Jana Sikory\nJana Sekory", "Jana Sikory"),
                                 ("Ковальчук", "Коваль Чукъ\nПетръ Ковальчикъ", "Петръ Ковальчикъ"),
                                 ("Jan Kowalczyk", "Jan Kowal Czyk\nJan Kowalczik", "Jan Kowalczik"),
                                 ("Schneider", "Schnei der\nHans Schnei-\nder", "Hans Schnei- | der")):
            with self.subTest(term=term):
                self.assertEqual(self.search({"p.txt": text}, term)[0]["terms"][term]["line"], line)

    def test_whole_words_beat_longer_words(self):
        """Q976"""
        found = self.search({"p1.txt": "Die 4 Januarii 1791", "p2.txt": "Die 3 Januarii 1791\nfiliam Jan Kulesza"}, "Jan")
        self.assertEqual([m["page"] for m in found], ["p2", "p1"])
        self.assertEqual(found[0]["terms"]["Jan"], {"edits": 0, "line": "filiam Jan Kulesza", "other_matching_lines": 1, "other_loose_lines": 1})
        self.assertTrue(found[1]["terms"]["Jan"]["inside_longer_word"])
        self.assertIn("[inside a longer word]", self.text)

    def test_ordinary_forms_are_not_marked(self):
        """Q976"""
        for term, text, line in (("Jan", "Januar\nJan Kulesza", "Jan Kulesza"), ("Jan", "3 Januarii\nz Janem", "z Janem"),
                                 ("Anna", "Susanna\nHannas\nAnnas", "Annas"), ("Анна", "Марианна\nАннами", "Аннами"),
                                 ("Иван", "Иванович\nИвана", "Ивана"), ("Buski", "Buskiego", "Buskiego"),
                                 ("An Na", "An Na", "An Na"), ("Jan|Johannes", "Januarii\nJohannes", "Johannes"),
                                 ("Karl", "Karlowitz\nKarls", "Karls"), ("Kowalski", "Nowokowalski", "Nowokowalski")):
            with self.subTest(term=term, text=text):
                hit = next(iter(self.search({"p.txt": text}, term)[0]["terms"].values()))
                self.assertEqual((hit["line"], hit.get("inside_longer_word")), (line, None))

    def test_alto_names_its_scan(self):
        """Q1062"""
        def page(header):
            return (f'<alto xmlns="http://www.loc.gov/standards/alto/ns-v4#"><Description>{header}</Description><Layout><Page>'
                    '<TextLine><String CONTENT="Kulesza"/></TextLine></Page></Layout></alto>')
        source = "<sourceImageInformation><fileName>{}</fileName></sourceImageInformation>"
        for name, shown in (("Taufen_1872_f016v.jpg", "Taufen_1872_f016v.jpg"), ("C:\\scans\\Księga 1.tif", "Księga 1.tif"),
                            ("/data/a.jpg", "a.jpg"), ("https://example.org/a.jpg?token=S", "a.jpg"),
                            ("https://example.org/9/full/max/0/default.jpg", None), (" ", None)):
            with self.subTest(name=name):
                match = self.search({"export_0007.xml": page(source.format(name))}, "Kulesza")[0]
                self.assertEqual(match.get("image_file"), shown)
                self.assertEqual("image: " in self.text, bool(shown))
        self.assertNotIn("image_file", self.search({"export_0007.xml": page("<fileName>x.jpg</fileName>")}, "Kulesza")[0])

    def test_alto_address_shows_no_login(self):
        """Q1062"""
        xml = ('<alto><Description><sourceImageInformation><fileName>{}</fileName></sourceImageInformation></Description>'
               '<Layout><Page><TextLine><String CONTENT="Kulesza"/></TextLine></Page></Layout></alto>')
        for address, name in (("https://reader:SECRET@example.org?image=7", None), ("https://reader:SECRET@example.org", None),
                              ("https://reader:SECRET@example.org/a/0007.jpg?key=SECRET", "0007.jpg"),
                              ("https://example.org/iiif/7/full/default.jpg", None), ("file:///Scans/default.jpg", "default.jpg"),
                              ("file:/Scans/a.jpg?token=SECRET", "a.jpg"), ("/scans/Akt #3.jpg", "Akt #3.jpg")):
            with self.subTest(address=address):
                hit = self.search({"export_0007.xml": xml.format(address)}, "Kulesza")[0]
                self.assertEqual(hit.get("image_file"), name)

    def test_long_lines_stay_fast(self):
        """Q976, Q1059"""
        start = time.process_time()
        for text in ("a" * 30000, "xjan" * 7500, "jana sikory " * 2500, "janasi k " * 3300):
            self.search({"p.txt": text}, "Jan", "Janasik", "aaa")
        self.assertLess(time.process_time() - start, 4)


@unittest.skipUnless(Image, "Pillow not installed")
class TestCropNote(Folder):
    def test_hides_login_values_in_the_locator(self):
        """Q981"""
        link = "https://example.org/view?image=3&access_token={}, act 4"
        Image.new("L", (40, 40), 200).save(self.root / "s.png")
        (self.root / "artifact-register.csv").write_text("artifact_id\nA-1\n")
        regions = self.root / "artifact-region.csv"
        for locator, saved in ((link.format("SECRET123"), link.format("[hidden]").replace("],", "]")), ("k. 5, акт 12; s. 3", "k. 5, акт 12; s. 3")):
            regions.write_text("region_id,artifact_id,claim_ids,image_path,box,rotation,locator,reading,translation,reader,notes\n"
                               f'X-6,A-1,,s.png,"0,0,1,1",,"{locator}",,,,\n', encoding="utf-8")
            self.assertEqual(self.run_tool(evidence_crop, "--case-dir", self.root, "--replace")[0], 0)
            self.assertEqual(json.loads((self.root / "crops/X-6.json").read_text(encoding="utf-8"))["locator"], saved)
            rows, _ = evidence_audit.read_csv(regions, set())
            warnings = evidence_audit.audit_regions(rows, self.root, {"A-1": {}}, {})[1]
            self.assertFalse([w for w in warnings if "differs from the register" in w])


if __name__ == "__main__":
    unittest.main()
