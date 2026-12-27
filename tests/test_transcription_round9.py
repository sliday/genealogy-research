"""Check expansions, encodings, crop notes and region text of the page search on fictional pages."""
import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import htr_search as htr


def page_xml(body):
    return ('<PcGts xmlns="http://schema.primaresearch.org/PAGE/gts/pagecontent/2013-07-15">'
            f'<Page imageFilename="p.jpg">{body}</Page></PcGts>')


def equiv(text):
    return f"<TextEquiv><Unicode>{text}</Unicode></TextEquiv>"


def line(text, custom=""):
    return f'<TextLine custom="{custom}">{equiv(text)}</TextLine>'


def region(*parts):
    return f"<TextRegion>{''.join(parts)}</TextRegion>"


ABBREV = "readingOrder {index:0;} abbrev {offset:0; length:4;expansion:Johannes;} unclear {offset:5; length:6;}"


class Pages(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, name, text, encoding="utf-8"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode(encoding))
        return path

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = htr.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()

    def report(self, *args):
        code, out, _ = self.run_main(*args, "--json")
        return code, json.loads(out)


class TestExpansions(Pages):
    def hit(self, term, *lines):
        page = self.write("p1.xml", page_xml(region(*lines)))
        matches = self.report(page, "--term", term, "--locations")[1]["matches"]
        return next(iter(matches[0]["terms"].values())) if matches else None

    def test_expansion_matches_and_shows_the_written_line(self):
        """Q869"""
        hit = self.hit("Johannes", line("Joh. Zimmer", ABBREV))
        self.assertEqual((hit["line"], hit["edits"], hit["from_expansion"]), ("Joh. Zimmer", 0, True))
        out = self.run_main(self.root / "p1.xml", "--term", "Johannes")[1]
        self.assertIn("'Joh. Zimmer'", out)
        self.assertIn("expansion", out)
        known = self.write("known.csv", "file,term\np1.xml,Johannes\n")
        code, report = self.report(self.root / "p1.xml", "--known", known)
        self.assertEqual((code, report["found"][0]["matched_text"], report["found"][0]["from_expansion"]), (0, "Joh. Zimmer", True))
        self.assertIn("expansion", self.run_main(self.root / "p1.xml", "--known", known)[1])

    def test_written_text_wins_over_an_expansion(self):
        """Q869"""
        for term in ("Zimmer", "Joh"):
            hit = self.hit(term, line("Joh. Zimmer", ABBREV))
            self.assertEqual((hit["line"], "from_expansion" in hit), ("Joh. Zimmer", False))
        hit = self.hit("Johannes", line("Joh. Zimmer", ABBREV), line("Johannes Braun"))
        self.assertEqual((hit["line"], hit["other_matching_lines"], "from_expansion" in hit), ("Johannes Braun", 1, False))

    def test_expansion_across_a_hyphen(self):
        """Q869"""
        lines = line("Joh. Zimmer-", ABBREV), line("mann, Schmied in Neudorf")
        hit = self.hit("Johannes Zimmermann", *lines)
        self.assertEqual((hit["line"], hit["from_expansion"], hit["transcription_lines"]),
                         ("Joh. Zimmer- | mann, Schmied in Neudorf", True, [1, 2]))
        self.assertNotIn("from_expansion", self.hit("Zimmermann", *lines))

    def test_escapes_and_several_expansions(self):
        """Q869"""
        custom = (r"abbrev {offset:0; length:4;expansion:Иоаннъ;} abbrev {offset:5; length:3;expansion:Петров\u0020\u003bсын;}")
        for term in ("Иоанн", "Петров"):
            hit = self.hit(term, line("Іо:н Пет К.", custom))
            self.assertEqual((hit["line"], hit["from_expansion"]), ("Іо:н Пет К.", True))
        self.assertEqual([list(v) for v in htr.read_lines(self.root / "p1.xml", ["text"])],
                         [["Іо:н Пет К.", "Иоаннъ Петров ;сын К."]])

    def test_doubtful_expansions_change_nothing(self):
        """Q869"""
        for custom in ("readingOrder {index:0;}", "abbrev {offset:0; length:4;}", "abbrev {offset:0; length:4;expansion:;}",
                       "abbrev {offset:9; length:40;expansion:Johannes;}", "abbrev {offset:-1; length:2;expansion:Johannes;}",
                       "abbrev {offset:x; length:2;expansion:Johannes;}", "sic {offset:0; length:4;correction:Johannes;}",
                       "abbrev {offset:0; length:4;expansion:Joh.;}", "abbrev {offset:0; length:4;expansion:Johannes",
                       r"abbrev {offset:0; length:4;expansion:\ud83d;}"):
            with self.subTest(custom=custom):
                self.assertIsNone(self.hit("Johannes", line("Joh. Zimmer", custom)))
                self.assertEqual(self.hit("Zimmer", line("Joh. Zimmer", custom))["line"], "Joh. Zimmer")

    def test_overlap_keeps_one_expansion(self):
        """Q869"""
        custom = "abbrev {offset:0; length:4;expansion:Johannes;} abbrev {offset:2; length:4;expansion:Hannes;}"
        self.assertEqual(self.hit("Johannes", line("Joh. Zimmer", custom))["line"], "Joh. Zimmer")

    def test_unmarked_join_shows_written_text(self):
        """Q869"""
        custom = "abbrev {offset:0; length:4;expansion:Johannes;}"
        hit = self.hit("Kowalski", line("Joh. Kowal", custom), line("ski z Krakowa"))
        self.assertEqual((hit["line"], hit["joined_without_hyphen"]), ("Joh. Kowal | ski z Krakowa", True))

    def test_long_custom_attribute_is_fast(self):
        """Q869"""
        start = time.process_time()
        for custom in ("abbrev {" * 20000, "abbrev " * 20000, "abbrev" + " " * 20000, "abbrev {offset:0;" + ";" * 20000):
            self.hit("Zimmer", line("Joh. Zimmer", custom))
        self.assertLess(time.process_time() - start, 3)


class TestRegions(Pages):
    def lines(self, body):
        return htr.read_lines(self.write("p1.xml", page_xml(body)), ["text"])

    def test_region_text_without_lines(self):
        """Q797"""
        self.assertEqual(self.lines(region(equiv("Jan Kowalski\nkmieć z Woli\n\nlat 40"))),
                         [["Jan Kowalski"], ["kmieć z Woli"], ["lat 40"]])
        code, report = self.report(self.root / "p1.xml", "--term", "Kowalski", "--locations")
        self.assertEqual((code, report["pages_without_text"]), (0, []))
        self.assertEqual(report["matches"][0]["terms"]["Kowalski"]["transcription_lines"], [1])

    def test_region_with_lines_is_read_once(self):
        """Q797"""
        self.assertEqual(self.lines(region(line("Jan Kowalski"), line("Anna"), equiv("Jan Kowalski\nAnna"))),
                         [["Jan Kowalski"], ["Anna"]])
        words = f"<TextLine><Word>{equiv('Jan')}</Word><Word>{equiv('Kowalski')}</Word></TextLine>"
        self.assertEqual(self.lines(region(words, equiv("Jan Kowalski"))), [["Jan Kowalski"]])
        self.assertEqual(self.lines(region(region(line("Jan")), equiv("Jan"))), [["Jan"]])
        self.assertEqual(self.lines(region(region(equiv("Jan")), equiv("Jan"))), [["Jan"]])

    def test_mixed_regions_keep_page_order(self):
        """Q797"""
        self.assertEqual(self.lines(region(line("Анна")) + region("<TextLine/>", equiv("Иван\nПетр")) + region(line("Ольга"))),
                         [["Анна"], ["Иван"], ["Петр"], ["Ольга"]])
        self.assertEqual(self.lines(region() + region(equiv("  "))), [])

    def test_two_readings_of_a_region(self):
        """Q797"""
        self.assertEqual(self.lines(region(equiv("Jan\nAnna"), equiv("Jan\nHanna\nEwa"))), [["Jan"], ["Anna", "Hanna"], ["Ewa"]])


    def test_two_readings_do_not_mix(self):
        """Lines from different readings of a region make no name together"""
        def matched(term, *readings):
            page = self.write("p1.xml", page_xml(region(*map(equiv, readings))))
            return self.report(page, "--term", term, "--max-edits", "0")[1]["pages_matched"]
        for first, second in (("Anna Kowal-\nNowak", "Anna\nski"), ("Jan Kowal\nNowak", "Jan\nski")):
            self.assertEqual(matched("Kowalski", first, second), 0)
        self.assertEqual(matched("Kowalski", "Anna Kowal-\nski", "Anna Kowal-\nska"), 1)
        self.assertEqual(matched("Kowalski", "Anna Kowal-\nNowak", "Anna Kowal-\nski"), 1)
        page = self.write("p1.xml", page_xml(region(equiv("Anna Kowal-"), equiv("Anna")) + region(equiv("ski"), equiv("Nowak"))))
        self.assertEqual(self.report(page, "--term", "Kowalski", "--max-edits", "0")[1]["pages_matched"], 1)


class TestEncodings(Pages):
    RUSSIAN = "Иван Петров, крестьянин деревни Ольховка\n"

    def error(self, name, text, encoding, *extra):
        page = self.write(name, text, encoding)
        code, report = self.report(page, "--term", "Петров", *extra)
        self.assertEqual(code, 1)
        return report["pages_failed"][0]

    def test_names_the_likely_encoding(self):
        """Q578"""
        for text in (self.RUSSIAN, "ИВАНЪ ПЕТРОВЪ", "Иван Петров, Jan"):
            self.assertIn("--encoding cp1251", self.error("p.txt", text, "cp1251"))
        self.assertIn("--encoding utf-16.", self.error("p.txt", self.RUSSIAN, "utf-16"))
        self.assertIn("--encoding utf-16-le", self.error("p.txt", self.RUSSIAN, "utf-16-le"))
        self.assertIn("--encoding utf-16-be", self.error("p.txt", "Jan Kowalski", "utf-16-be"))
        for encoding in ("cp1251", "utf-16", "utf-16-le"):
            page = self.write("p.txt", self.RUSSIAN, encoding)
            self.assertEqual(self.report(page, "--term", "Петров", "--encoding", encoding)[1]["pages_matched"], 1)

    def test_unsure_text_gets_a_choice(self):
        """Q578"""
        for text, encoding in (("Józef Kowalski, chłop ze wsi Wólka", "cp1250"), ("Müller aus Köln, Bäcker", "cp1252"),
                               ("Żółć", "cp1250")):
            error = self.error("p.txt", text, encoding)
            self.assertIn("cp1250", error)
            self.assertNotIn("Cyrillic encoding", error)
        self.assertIn("koi8-r", self.error("p.txt", self.RUSSIAN, "koi8-r"))
        self.assertIn("cp866", self.error("p.txt", self.RUSSIAN, "cp866"))

    def test_damaged_utf8_gets_no_other_encoding(self):
        """Q578"""
        page = self.root / "p.txt"
        page.write_bytes((self.RUSSIAN * 3).encode()[:-10] + b"\xd0")
        error = self.report(page, "--term", "Петров")[1]["pages_failed"][0]
        self.assertIn("damaged", error)
        self.assertNotIn("--encoding", error)

    def test_json_page_gets_no_encoding_option(self):
        """Q578"""
        error = self.error("p.json", '["Иван Петров"]', "cp1251")
        self.assertIn("Save it as UTF-8", error)
        self.assertNotIn("Try --encoding", error)

    def test_known_table_in_an_older_encoding(self):
        """Q697"""
        page = self.write("p1.txt", self.RUSSIAN)
        for encoding in ("cp1251", "utf-16"):
            known = self.write("known.csv", "file,term\np1.txt,Петров\n", encoding)
            code, out, err = self.run_main(page, "--known", known)
            self.assertEqual((code, out), (2, ""))
            self.assertIn("known.csv", err)
            self.assertIn("CSV UTF-8", err)
            self.assertNotIn("codec", err)
        for encoding in ("utf-8", "utf-8-sig"):
            self.write("known.csv", "file,term\np1.txt,Петров\n", encoding)
            self.assertEqual(self.run_main(page, "--known", known)[0], 0)


class TestCropNotes(Pages):
    NOTE = json.dumps({"region_id": "X-0001", "image_sha256": "a" * 64, "box_pixels": [1, 2, 3, 4], "locator": "Kowalski"})

    def test_crop_notes_are_no_read_errors(self):
        """Q699"""
        self.write("case/crops/X-0001.json", self.NOTE)
        self.write("case/p1.txt", "Jan Kowalski")
        code, report = self.report(self.root / "case", "-r", "--term", "Kowalski")
        self.assertEqual((code, report["pages_failed"], report["pages_total"], report["pages_matched"]), (0, [], 1, 1))
        self.assertTrue(report["input_coverage_complete"])
        self.assertEqual([Path(p).name for p in report["crop_notes"]], ["X-0001.json"])
        self.assertIn("Crop notes skipped: 1.", self.run_main(self.root / "case", "-r", "--term", "Kowalski")[1])

    def test_a_folder_with_crop_notes_alone_was_not_searched(self):
        """Q699"""
        self.write("case/crops/X-0001.json", self.NOTE)
        self.write("pages/p1.txt", "Jan Kowalski")
        for paths in ((self.root / "case/crops",), (self.root / "pages", self.root / "case/crops")):
            code, report = self.report(*paths, "--term", "Kowalski")
            self.assertEqual((code, report["input_coverage_complete"]), (1, False))
            self.assertIn("crops: Only crop notes", report["input_errors"][0])

    def test_other_json_objects_still_fail(self):
        """Q699"""
        self.write("a.json", '{"region_id": "X-1"}')
        self.write("b.json", json.dumps({**json.loads(self.NOTE), "lines": ["Jan Kowalski"]}))
        code, report = self.report(self.root, "--term", "Kowalski")
        self.assertEqual((code, len(report["pages_failed"]), report["pages_matched"], report["crop_notes"]), (1, 1, 1, []))


class TestKnown(Pages):
    def known(self, rows, *paths):
        table = self.write("known.csv", "file,term\n" + rows)
        paths = paths or (self.root / "ks",)
        code, report = self.report(*paths, "--known", table)
        return code, report, self.run_main(*paths, "--known", table)[1]

    def test_rows_that_share_a_test(self):
        """Q779"""
        self.write("ks/p1.txt", "Jan Kowalski")
        code, report, out = self.known("p1.txt,Kowalski\np1.txt,Kowalska\n")
        self.assertEqual((code, report["known_total"], report["repeated"]),
                         (0, 1, [{"file": "p1.txt", "term": "Kowalska", "same_as": "Kowalski"}]))
        self.assertIn("Known names found: 1 of 1", out)
        self.assertIn("1 row repeats a search pattern", out)
        self.assertIn("Kowalska", out)

    def test_separate_tests_get_no_note(self):
        """Q779"""
        self.write("ks/p1.txt", "Jan Kowalski, Anna Nowak, Müller")
        self.write("ks/p2.txt", "Jan Kowalski")
        code, report, out = self.known("p1.txt,Kowalski\np2.txt,Kowalska\np1.txt,Nowak\np1.txt,Müller\n")
        self.assertEqual((code, report["known_total"], report["repeated"]), (0, 4, []))
        self.assertNotIn("repeat", out)

    def test_page_in_a_subfolder(self):
        """Q780"""
        self.write("ks/vol1/p1.txt", "Jan Kowalski")
        self.write("ks/p2.txt", "Anna Nowak")
        code, report, out = self.known("p1.txt,Kowalski\n")
        self.assertEqual((code, report["unchecked_count"]), (1, 1))
        self.assertEqual([Path(p).name for p in report["unsearched_folders"]], ["vol1"])
        self.assertIn("vol1", out)
        self.assertIn("Add --recursive", out)

    def test_found_pages_need_no_subfolder_advice(self):
        """Q780"""
        self.write("ks/p2.txt", "Anna Nowak")
        self.write("ks/scans/p2.jpg", "x")
        _, report, out = self.known("p2.txt,Nowak\np9.txt,Nowak\n")
        self.assertEqual(report["unsearched_folders"], [])
        self.assertNotIn("--recursive", out)
        self.write("ks/vol1/p1.txt", "Jan")
        self.assertNotIn("--recursive", self.known("p2.txt,Nowak\n")[2])
