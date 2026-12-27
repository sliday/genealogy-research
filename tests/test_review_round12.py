"""Pin five faults that a last review of round 12 found. All names are fictional."""
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class TestReview(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)

    def run_it(self, script, *args):
        return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                              env={"PYTHONUTF8": "1", "PATH": "/usr/bin:/bin"})

    def write(self, name, text):
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_replaced_place_hides_a_home_folder(self):
        tree = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n0 @I1@ INDI\n1 NAME Ada /Mill/\n1 BIRT\n2 DATE 1850\n2 PLAC {}\n0 TRLR\n"
        old = self.write("old.ged", tree.format("/Users/ada-fiction/FamilyCases"))
        done = self.run_it("gedcom_check.py", self.write("new.ged", tree.format("Millbrook")), "--baseline", old, "--json")
        self.assertIn("Millbrook", done.stdout)
        self.assertNotIn("ada-fiction", done.stdout + done.stderr)

    def test_repeated_column_hides_an_email_address(self):
        sys.path.insert(0, str(SCRIPTS))
        import register_search
        for name, shown in (("ada.mill@example.org", False), ("notes", True)):
            path = self.write("artifact-register.csv", f"artifact_id,{name},{name}\n")
            with self.assertRaises(register_search.RegisterError) as caught:
                register_search.parse_register(path, "artifact_id")
            self.assertIn("column 3", str(caught.exception))
            self.assertEqual(name in str(caught.exception), shown)

    def test_joined_word_stays_fast(self):
        page = self.write("page.txt", "Boehm" * 20000 + "\n")
        start = time.process_time()
        sys.path.insert(0, str(SCRIPTS))
        import htr_search
        with self.subTest("time"):
            line = page.read_text(encoding="utf-8").strip()
            term = htr_search._for_page(htr_search.parse_terms(["Böhm"]), [[line]])[0]
            self.assertTrue(term.respelled)
            for pattern in term.respelled:
                htr_search._word_fit(term, pattern, line, (0,))
            self.assertLess(time.process_time() - start, 1.5)

    def test_line_break_keeps_the_illness_label(self):
        for text, noted in (("Cause of death:<br>TBC", False), ("Death date:<br>TBC", True), ("Cause of death: fever<br>TBC", True)):
            page = self.write("r.html", f'<!doctype html><html><head><meta charset="utf-8"><title>Ada Mill</title></head><body><p>{text}</p></body></html>')
            with self.subTest(text):
                done = self.run_it("build_pdf.py", "--html", page, "--check-only")
                self.assertEqual("working mark" in done.stdout + done.stderr, noted, done)

    def test_short_name_inside_a_longer_word_counts_as_loose(self):
        page = self.write("p.txt", "Jan\nJanuarii\nJan Kowal\n")
        found = json.loads(self.run_it("htr_search.py", page, "--term", "Jan", "--max-edits", "0", "--json").stdout)
        hit = found["matches"][0]["terms"]["Jan"]
        self.assertEqual((hit["other_matching_lines"], hit.get("other_loose_lines")), (2, 1))


if __name__ == "__main__":
    unittest.main()
