"""Check search notes, multipage text and Transkribus exports on fictional pages."""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import htr_search as htr

PAGE = ('<PcGts xmlns="http://schema.primaresearch.org/PAGE/gts/pagecontent/2013-07-15"><Page><TextRegion><TextLine>'
        '<TextEquiv><Unicode>{}</Unicode></TextEquiv></TextLine></TextRegion></Page></PcGts>')
METS = '<ns3:mets xmlns:ns3="http://www.loc.gov/METS/"><ns3:fileSec/></ns3:mets>'
META = '<?xml version="1.0"?><trpDocMetadata><docId>1</docId></trpDocMetadata>'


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


class TestNotes(Pages):
    def setUp(self):
        super().setUp()
        self.write("p1.txt", "corka Jana i Anny")

    def notes(self, *terms, extra=()):
        """Return the text output and the notes for these terms."""
        args = [arg for term in terms for arg in ("--term", term)]
        code, out, err = self.run_main(self.root, *args, *extra)
        self.assertEqual(code, 0)
        return out, err

    def test_marks_short_names(self):
        """Q695"""
        out, err = self.notes("Anna", "Zofia", "Ewa")
        lines = [line for line in out.splitlines() if line.startswith("Exact spelling only")]
        self.assertEqual(len(lines), 1)
        self.assertIn("Anna, Ewa", lines[0])
        self.assertNotIn("Zofia", lines[0])
        self.assertIn("Anny", lines[0])
        self.assertEqual(err, "")

    def test_no_mark_for_tolerant_or_grouped_terms(self):
        """Q695"""
        for term in ("Zofia", "Kowalski", "Петров", "Müller", "Anna|Anny", "Анна|Анны", "Jan|Kowalski"):
            with self.subTest(term=term):
                self.assertNotIn("Exact spelling", self.notes(term)[0])
        for edits in ("0", "1"):
            self.assertNotIn("Exact spelling", self.notes("Anna", extra=("--max-edits", edits))[0])
        self.assertIn("Exact spelling", self.notes("Иван|Jan")[0])

    def test_json_keeps_its_keys(self):
        """Q695, Q700 and Q297"""
        for term in ("Anna", "Jan Kowalski", "Kowalski 1872"):
            _, out, _ = self.run_main(self.root, "--term", term, "--json")
            self.assertLessEqual({"pages_total", "terms", "matches", "input_coverage_complete"}, set(json.loads(out)))

    def test_word_order_note(self):
        """Q700"""
        self.write("p1.txt", "Kowalski Jan")
        for extra in ((), ("--json",)):
            out, err = self.notes("Jan Kowalski", extra=extra)
            self.assertIn("Word order counts in 'Jan Kowalski'", err)
            self.assertIn("--term 'Jan' --term 'Kowalski'", err)
            self.assertNotIn("Word order", out)
        err = self.notes("Jan Kowalski", "Anna Nowak")[1]
        self.assertEqual(err.count("\n"), 1)
        self.assertIn("'Anna Nowak'", err)

    def test_word_order_note_stays_quiet(self):
        """Q700: single words, both orders, and words too short for a term of their own."""
        for term in ("Kowalski", "Kowalska-Nowak", "Jan Kowalski|Kowalski Jan", "J. Kowalski", "de la Cruz",
                     "г. Самара", "zu Hohenfeld", "z Kowalskich"):
            with self.subTest(term=term):
                self.assertEqual(self.notes(term)[1], "")

    def test_names_characters_left_out(self):
        """Q297"""
        self.write("p1.txt", "Kowalski")
        for term, dropped in (("Kowalski שלום", "'שלום'"), ("Kowalski 1872", "'1872'"), ("Иvанов", "'v'")):
            with self.subTest(term=term):
                err = self.notes(term)[1]
                self.assertEqual(err.count("\n"), 1)
                self.assertIn(f"{dropped} in {term!r}", err)
        err = self.notes("Kowalski 1872", "Nowak|Nowak 9")[1]
        self.assertEqual(err.count("\n"), 1)
        self.assertIn("'9' in 'Nowak 9'", err)

    def test_supported_letters_give_no_note(self):
        """Q297"""
        for term in ("Łukaszewicz", "Żółć-Gęś", "Straßner", "Müller", "Подъячевъ", "Ильинъ", "Ѳедоровъ", "Їжакевич",
                     "Лук'янов", "Лукʼянов", "O'Brien", "J. Kowalski", "Кузнeцов", "Ðorđević", "Țepeș", "ВАСИЛЬЕВЪ"):
            with self.subTest(term=term):
                self.assertEqual(self.notes(term)[1], "")

    def test_prints_hits_on_a_legacy_console(self):
        """Q674: the JSON must stay valid, also for é and characters beyond four hex digits."""
        line = "Петров é \U0001f600"
        self.write("p1.txt", line)
        for encoding in ("cp1252", "cp1251", "ascii", "utf-8"):
            for extra in ([], ["--json"]):
                with self.subTest(encoding=encoding, extra=extra):
                    run = subprocess.run([sys.executable, htr.__file__, str(self.root), "--term", "Петров", *extra],
                                         capture_output=True, env={**os.environ, "PYTHONIOENCODING": encoding})
                    self.assertEqual((run.returncode, run.stderr), (0, b""))
                    out = run.stdout.decode(encoding)
                    if extra:
                        self.assertEqual(json.loads(out)["matches"][0]["terms"]["Петров"]["line"], line)
                    else:
                        self.assertIn("\\u041f\\u0435\\u0442" if encoding in ("cp1252", "ascii") else "Петров", out)


class TestFiles(Pages):
    def test_names_a_file_with_several_pages(self):
        """Q694"""
        path = self.write("vol.txt", "Kowalski\n\f\n\fZielinska\n\f")
        args = (self.root, "--term", "Kowalski", "--term", "Zielinska", "--min-terms", "2")
        code, report = self.report(*args)
        self.assertEqual((code, report["pages_matched"], report["multipage_files"]), (0, 1, [str(path)]))
        out = self.run_main(*args)[1]
        self.assertIn("Text files with several pages (1)", out)
        self.assertIn("vol.txt", out)
        self.assertIn("form feed", out)

    def test_single_pages_stay_quiet(self):
        """Q694"""
        for n, text in enumerate(("Kowalski\nNowak\n\f", "\fПетров\n", "Müller\n\n\nSchmidt\f\n \n", "Kowalski")):
            self.write(f"p{n}.txt", text)
        self.assertEqual(self.report(self.root, "--term", "Kowalski")[1]["multipage_files"], [])
        self.assertNotIn("several pages", self.run_main(self.root, "--term", "Kowalski")[1])

    def export(self, name="123/Mill"):
        self.write(f"{name}/mets.xml", METS)
        self.write(f"{name}/metadata.xml", META)
        self.write(f"{name}/page/0001.xml", PAGE.format("Kowalski"))

    def test_skips_export_metadata(self):
        """Q693"""
        self.export()
        code, report = self.report(self.root, "-r", "--term", "Kowalski")
        self.assertEqual((code, report["pages_total"], report["pages_with_text"], report["pages_matched"]), (0, 1, 1, 1))
        self.assertEqual((report["pages_failed"], report["input_coverage_complete"]), ([], True))
        self.assertEqual([Path(p).name for p in report["metadata_files"]], ["metadata.xml", "mets.xml"])
        code, out, _ = self.run_main(self.root, "-r", "--term", "Kowalski")
        self.assertEqual(code, 0)
        self.assertIn("Pages: 1, with text: 1", out)
        self.assertNotIn("Read error", out)

    def test_metadata_without_pages_is_an_error(self):
        """Q693: an export that lost its pages must not look searched."""
        self.export("a")
        self.write("b/mets.xml", METS)
        a, b = self.root / "a", self.root / "b"
        for paths in ((b,), (a / "page", b), (a,), (b / "mets.xml",)):
            with self.subTest(paths=paths):
                code, report = self.report(*paths, "--term", "Kowalski")
                self.assertEqual((code, len(report["input_errors"]), report["input_coverage_complete"]), (1, 1, False))
                self.assertIn("metadata", report["input_errors"][0])
        text = self.write("c/page.txt", "Jan Kowalski")
        for paths in ((b / "mets.xml", text), (b, text)):
            with self.subTest(paths=paths):
                self.assertEqual(self.report(*paths, "--term", "Kowalski")[0], 1)
        code, report = self.report(self.root, "-r", "--term", "Kowalski")
        self.assertEqual((code, report["input_coverage_complete"]), (1, False))
        self.assertEqual([e.partition(": Only")[0] for e in report["input_errors"]], [str(b)])
        for paths in ((a, a / "page"), (a / "mets.xml", a / "page/0001.xml")):
            self.assertEqual(self.report(*paths, "--term", "Kowalski")[1]["input_errors"], [])

    def test_nested_export_does_not_supply_the_outer_pages(self):
        """Q693"""
        self.write("a/mets.xml", METS)
        self.export("a/b")
        code, report = self.report(self.root, "-r", "--term", "Kowalski")
        self.assertEqual((code, len(report["input_errors"])), (1, 1))
        self.assertTrue(report["input_errors"][0].startswith(f"{self.root / 'a'}: Only"))
        self.write("a/page/0001.xml", PAGE.format("Nowak"))
        code, report = self.report(self.root, "-r", "--term", "Kowalski")
        self.assertEqual((code, report["input_errors"]), (0, []))

    def test_other_xml_stays_an_error(self):
        """Q693"""
        self.export()
        self.write("123/Mill/page/0002.xml", "<TEI/>")
        self.write("123/Mill/page/0003.xml", "<!DOCTYPE mets><mets/>")
        code, report = self.report(self.root, "-r", "--term", "Kowalski")
        self.assertEqual((code, report["pages_total"], len(report["pages_failed"])), (1, 3, 2))
        self.assertIn("Expected PAGE XML (PcGts) or ALTO XML (alto)", report["pages_failed"][0])

    def test_known_names_ignore_the_metadata(self):
        """Q693"""
        self.export()
        known = self.write("known.csv", "file,term\n0001,Kowalski\n")
        code, report = self.report(self.root / "123", "-r", "--known", known)
        self.assertEqual((code, report["found_count"]), (0, 1))


if __name__ == "__main__":
    unittest.main()
