"""Check search coverage notes, spelling folds and match counts on fictional pages."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import htr_search as htr


class Pages(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = htr.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()

    def report(self, *args):
        code, out, _ = self.run_main(*args, "--json")
        return code, json.loads(out)

    def first_hit(self, text, term, *args):
        page = self.write("one/p1.txt", text)
        return self.report(page, "--term", term, *args)[1]["matches"]


class TestCoverage(Pages):
    def test_names_unsearched_subfolders(self):
        """Q571"""
        self.write("p1.txt", "Nowak")
        self.write("vol2/deep/p2.txt", "Kowalski")
        self.write("scans/notes.pdf", "x")
        self.write(".cache/p3.txt", "Kowalski")
        code, report = self.report(self.root, "--term", "Kowalski")
        self.assertEqual((code, report["pages_total"]), (0, 1))
        self.assertEqual(report["unsearched_folders"], [str(self.root / "vol2")])
        self.assertFalse(report["input_coverage_complete"])
        out = self.run_main(self.root, "--term", "Kowalski")[1]
        self.assertIn("vol2", out)
        self.assertIn("--recursive", out)

    def test_searched_subfolders_stay_quiet(self):
        """Q571"""
        self.write("p1.txt", "Nowak")
        self.write("vol2/p2.txt", "Kowalski")
        for args in ((self.root, "-r"), (self.root, self.root / "vol2")):
            with self.subTest(args=args):
                report = self.report(*args, "--term", "Kowalski")[1]
                self.assertEqual((report["pages_total"], report["unsearched_folders"]), (2, []))
                self.assertTrue(report["input_coverage_complete"])

    def test_lists_unsupported_files(self):
        """Q572"""
        self.write("p1.txt", "Nowak")
        for name in ("p3.hocr", "p4.md", "p5.jpg", "p5.TIF", ".DS_Store", "Thumbs.db"):
            self.write(name, "Kowalski")
        code, report = self.report(self.root, "--term", "Kowalski")
        self.assertEqual((code, report["skipped_files"]), (0, [str(self.root / n) for n in ("p3.hocr", "p4.md")]))
        self.assertFalse(report["input_coverage_complete"])
        self.assertIn("(1 .hocr, 1 .md)", self.run_main(self.root, "--term", "Kowalski")[1])

    def test_scans_beside_pages_keep_coverage_and_output(self):
        """Q572"""
        self.write("p1.txt", "Jan Nowak")
        for name in ("p1.jpg", "p1.jp2", "p1.webp"):
            self.write(name, "x")
        self.assertTrue(self.report(self.root, "--term", "Nowak")[1]["input_coverage_complete"])
        self.assertEqual(self.run_main(self.root, "--term", "Nowak")[1].splitlines(), [
            "Pages: 1, with text: 1, matched (>=1 terms): 1",
            f"{self.root / 'p1.txt'}\t1/1\tNowak [edits=0] 'Jan Nowak'",
            "Verify candidate pages on the original scan image. Zero matches never proves absence.",
        ])

    def test_ignores_hidden_sidecars(self):
        """Q573"""
        self.write("p1.xml", "<PcGts><Page><TextLine><TextEquiv><Unicode>Anna</Unicode></TextEquiv></TextLine></Page></PcGts>")
        sidecar = self.root / "._p1.xml"
        sidecar.write_bytes(b"\x00\x05\x16\x07\x00\x02\x00\x00Mac OS X")
        for args in ((), ("-r",)):
            code, report = self.report(self.root, "--term", "Anna", *args)
            self.assertEqual((code, report["pages_total"], report["pages_failed"]), (0, 1, []))
            self.assertTrue(report["input_coverage_complete"])
        self.assertEqual(self.report(sidecar, "--term", "Anna")[0], 1)

    def test_known_names_refuse_extra_fields(self):
        """Q581"""
        page = self.write("p1.txt", "Jan Kowalski")
        table = self.write("known.csv", "file,term\np1,Kowalski,Jan\n")
        code, _, err = self.run_main(page, "--known", table)
        self.assertEqual(code, 2)
        self.assertIn("line 2", err)
        self.assertIn("Quote", err)
        for rows in ("p1,Kowalski,\n", 'p1,"Kowalski, Jan"\n'):
            table.write_text("file,term\n" + rows, encoding="utf-8")
            self.assertEqual(self.run_main(page, "--known", table)[0], 0)


class TestSpelling(Pages):
    def test_double_oblique_hyphen_joins_lines(self):
        """Q574"""
        hit = self.first_hit("Johann Schnei\u2e17\nder, Bauer", "Schneider", "--locations")[0]["terms"]["Schneider"]
        self.assertEqual((hit["edits"], hit["transcription_lines"]), (0, [1, 2]))
        self.assertEqual(self.first_hit("Johann Schnei\nder, Bauer", "Schneider", "--max-edits", 0), [])

    def test_izhitsa_reads_as_i(self):
        """Q582"""
        for text in ("Сѵла", "СѴЛА", "Сѷла"):
            for args in ((), ("--max-edits", 0)):
                with self.subTest(text=text, args=args):
                    self.assertEqual(self.first_hit(text, "Сила", *args)[0]["terms"]["Сила"]["edits"], 0)
        self.assertEqual(self.first_hit("Сила", "Сѵла")[0]["terms"]["Сѵла"]["edits"], 0)
        self.assertEqual(self.first_hit("Села", "Сила"), [])


class TestMatchCounts(Pages):
    def test_counts_other_matching_lines(self):
        """Q577"""
        text = "act 3 Jan Kowalski\nact 4 Adam Lis\nact 7 Piotr Kowalski\nact 12 Anna Kowalska"
        hit = self.first_hit(text, "Kowalski")[0]["terms"]["Kowalski"]
        self.assertEqual((hit["line"], hit["other_matching_lines"]), ("act 3 Jan Kowalski", 2))
        out = self.run_main(self.root / "one/p1.txt", "--term", "Kowalski")[1]
        self.assertIn("'act 3 Jan Kowalski' (+2 more lines)", out)

    def test_repeated_text_counts_each_line(self):
        """Q577"""
        self.assertEqual(self.first_hit("Kowalski\n" * 3, "Kowalski")[0]["terms"]["Kowalski"]["other_matching_lines"], 2)

    def test_one_occurrence_has_no_count(self):
        """Q577: a wrap or a second reading of the same line is no extra line."""
        for text in ("Jan Kowalski", "Jan Kowalski-\nsyn Adama", "syn Adama-\nJan Kowalski", "Jan Kowal-\nski"):
            with self.subTest(text=text):
                self.assertNotIn("other_matching_lines", self.first_hit(text, "Kowalski")[0]["terms"]["Kowalski"])
        page = self.write("v.json", json.dumps([{"text": "Kowalski", "alt": "Kowalsky"}]))
        hit = self.report(page, "--term", "Kowalski", "--json-field", "text", "--json-field", "alt")[1]["matches"][0]
        self.assertEqual(hit["terms"]["Kowalski"], {"edits": 0, "line": "Kowalski"})

    def test_two_wraps_that_share_a_line_both_count(self):
        """Q577"""
        hit = self.first_hit("Jan Kowal-\nski, Anna Kowal-\nska", "Kowalski")[0]["terms"]["Kowalski"]
        self.assertEqual(hit["other_matching_lines"], 1)

    def test_a_wrap_before_a_complete_name_counts(self):
        """Q577"""
        hit = self.first_hit("Jan Kowal-\nski, Anna Kowalski", "Kowalski")[0]["terms"]["Kowalski"]
        self.assertEqual((hit["line"], hit["other_matching_lines"]), ("ski, Anna Kowalski", 1))

    def test_each_variant_is_normalized_once(self):
        """Q405"""
        lines = [["Kol-", "Kal-"], ["ner", "", "nar-"], ["Kol-"], ["ner"]]
        with patch.object(htr, "normalize_for_script", wraps=htr.normalize_for_script) as normalize:
            rows = htr.searchable(lines, False)
        self.assertEqual(normalize.call_count, 6)
        self.assertEqual(rows, [
            ("kol", "Kol-"), ("kal", "Kal-"), ("ner", "ner"), ("nar", "nar-"), ("kol", "Kol-"), ("ner", "ner"),
            ("kolner", "Kol- | ner"), ("kolnar", "Kol- | nar-"), ("kalner", "Kal- | ner"), ("kalnar", "Kal- | nar-"),
            ("narkol", "nar- | Kol-"), ("kolner", "Kol- | ner"),
        ])
        hit = htr.search_page("p", lines, htr.parse_terms(["Kolner"]), 0)
        self.assertEqual(hit.locations["Kolner"], (1, 2))


if __name__ == "__main__":
    unittest.main()
