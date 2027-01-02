"""Check search ranking and spellings, scan log advice, sheets and crop notes on fictional files."""
import io
import json
import re
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import evidence_audit, evidence_crop, htr_search, scan_log, scan_montage

try:
    from PIL import Image
except ImportError:
    Image = None

EXPORT_GUIDE = 'See "Export one page of a PDF or TIFF" in references/unindexed-scans-and-paleography.md.'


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


class Search(Folder):
    def pages(self, *texts):
        for old in self.root.glob("*.txt"):
            old.unlink()
        for number, text in enumerate(texts, 1):
            (self.root / f"p{number}.txt").write_text(text, encoding="utf-8")

    def search(self, *args):
        terms = [part for arg in args for part in (("--term", arg) if not str(arg).startswith("--") else (arg,))]
        _, self.text, self.err = self.run_tool(htr_search, self.root, *terms)
        self.report = json.loads(self.run_tool(htr_search, self.root, *terms, "--json")[1])
        return self.report["matches"]

    def order(self, *args):
        return [match["page"] for match in self.search(*args)]

    def hit(self, text, term):
        self.pages(text)
        found = self.search(term)
        return next(iter(found[0]["terms"].values())) if found else None


class TestRank(Search):
    def test_terms_on_one_line_come_first(self):
        """Q1060"""
        apart = "Jan Mazur\na\nb\nc\nTomasz Kowalczyk"
        self.pages(apart, "Franciszka Mazur\nJan Lis i Jan Kowalczyk", apart, "Jan Mazur\nx\nTomasz Kowalczyk\nJan\nKowalczyk")
        self.assertEqual(self.order("Jan", "Kowalczyk", "--min-terms=2"), ["p2", "p4", "p1", "p3"])
        self.assertEqual(self.order("Jan", "Kowalczyk", "--top=1"), ["p2"])
        self.assertEqual(self.report["pages_matched"], 4)

    def test_span_reads_wraps_and_ignores_longer_words(self):
        """Q1060"""
        self.pages("Jan Mazur\nx\nDie Januarii Tomasz Kowalczyk", "x\nJan Kowal-\nczyk", "Jan Mazur-\nTomasz Kowalczyk")
        self.assertEqual(self.order("Jan", "Kowalczyk"), ["p2", "p3", "p1"])

    def test_exact_hits_still_beat_near_lines(self):
        """Q1060"""
        self.pages("Jan Kowalczik", "Jan\nx\ny\nKowalczyk", "Kowalczyk", "Jan Kowalczyk")
        self.assertEqual(self.order("Jan", "Kowalczyk"), ["p4", "p2", "p1", "p3"])

    def test_longer_surname_ranks_below_the_name(self):
        """Q1171"""
        self.pages("Jan Nowakowski, młynarz", "Piotr Nowakowski", "Józef Nowak, rolnik", "świadek Nowaka Tomasz", "Karol Nowák")
        self.assertEqual(self.order("Nowak"), ["p3", "p4", "p5", "p1", "p2"])
        self.assertEqual(self.order("Nowak", "--top=2"), ["p3", "p4"])
        self.assertEqual(self.report["pages_matched"], 5)
        self.assertTrue(self.hit("Jan Nowakowski", "Nowak")["inside_longer_word"])
        self.assertEqual(self.hit("Jan Nowakowski\nAdam Nowak", "Nowak")["line"], "Adam Nowak")
        self.assertTrue(self.hit("Marianna Lis", "Maria")["inside_longer_word"])
        self.assertTrue(self.hit("Петровскій", "Петров")["inside_longer_word"])

    def test_case_forms_and_relatives_stay_unmarked(self):
        """Q1171"""
        for term, words in (("Nowak", "Nowakowi Nowakiem Nowaków Nowakowie Nowakami Nowakowa Nowakowej Nowakówna Nowakówny Nowakównie"),
                            ("Kowalski", "Kowalskiego Kowalskiemu Kowalskich Kowalskimi Nowokowalski Kowalskiemi"),
                            ("Zaremba", "Zarembina Zarembianka Zarembinej"), ("Schneider", "Schneiders Schneiderin Schneidersche"),
                            ("Ковальчук", "Ковальчука Ковальчукові Ковальчуками Ковальчуковой"), ("Иванов", "Ивановымъ Ивановыхъ Ивановой"),
                            ("Ковальский", "Ковальского Ковальскому Ковальскаго"), ("Maria", "Mariae Marias")):
            for word in words.split():
                with self.subTest(word=word):
                    hit = self.hit(f"x {word} y", term)
                    self.assertEqual((hit["edits"], hit.get("inside_longer_word")), (0, None))

    def test_looser_lines_are_counted_apart(self):
        """Q1157"""
        self.pages("Jan Szczepański\nKs. Wincenty Szczepanik", "Jan Szczepański\nAnna Szczepańska",
                   "Szczepański\nSzczepańska\nSzczepanik\nSzczepanik", "Szczepanik\nx\nSzczepanik")
        found = {m["page"]: m["terms"]["Szczepański"] for m in self.search("Szczepański")}
        self.assertEqual([(found[p].get("other_matching_lines"), found[p].get("other_loose_lines")) for p in ("p1", "p2", "p3", "p4")],
                         [(1, 1), (1, None), (3, 2), (1, 1)])
        rows = {re.search(r"(p\d)\.txt", line)[1]: re.findall(r"\(\+.*?\)", line) for line in self.text.splitlines() if "\t" in line}
        self.assertEqual(rows, {"p1": ["(+1 looser line)"], "p2": ["(+1 more line)"], "p3": ["(+1 more line)", "(+2 looser lines)"],
                                "p4": ["(+1 more line)"]})

    def test_longer_surname_beside_the_name_is_looser(self):
        """Q1157: review fault 3"""
        for text, counts, note in (("Jan Nowak\nPiotr Nowakowski", (1, 1), "(+1 looser line)"), ("Jan Nowak\nAnna Nowakowa", (1, None), "(+1 more line)"),
                                   ("Jan Nowak\nPiotr Nowakowski, Adam Nowak", (1, None), "(+1 more line)"),
                                   ("Piotr Nowakowski\nJan Nowakowski", (1, 1), "(+1 more line)")):
            with self.subTest(text=text):
                self.pages(text)
                hit = self.search("Nowak", "--max-edits=0")[0]["terms"]["Nowak"]
                self.assertEqual((hit.get("other_matching_lines"), hit.get("other_loose_lines")), counts)
                self.assertIn(note, self.text)

    def test_known_names_count_loose_finds_apart(self):
        """Q1175"""
        self.pages("Jan Szczepański", "Ks. Wincenty Szczepanik", "Ks. Szczepanik", "Adam Lis", "Nowakowski")
        table = self.root / "known.csv"
        rows = "file,term\n" + "".join(f"p{n},Szczepański\n" for n in range(1, 5))
        table.write_text(rows, encoding="utf-8")
        _, out, _ = self.run_tool(htr_search, self.root, "--known", table)
        self.assertIn("found: 3 of 4 (1 exact, 2 loose: compare the text)\n", out)
        self.assertEqual(re.findall(r"  found   (p\d)", out), ["p2", "p3", "p1"])
        report = json.loads(self.run_tool(htr_search, self.root, "--known", table, "--json")[1])
        self.assertEqual((report["found_count"], report["exact_count"], report["loose_count"]), (3, 1, 2))
        self.assertEqual([(e["file"], e.get("loose")) for e in report["found"]], [("p1", None), ("p2", True), ("p3", True)])
        table.write_text("file,term\np1,Szczepański\n", encoding="utf-8")
        self.assertIn("found: 1 of 1\n", self.run_tool(htr_search, self.root, "--known", table)[1])
        table.write_text("file,term\np5,Nowak\n", encoding="utf-8")
        self.assertIn("(0 exact, 1 loose:", self.run_tool(htr_search, self.root, "--known", table)[1])


class TestSpelling(Search):
    def test_asterisk_is_no_wildcard(self):
        """Q1170"""
        self.pages("Jan Szczepanowski")
        for term, read in (("Szcz*ski", "Szczski"), ("Szczep.*ski", "Szczepski"), ("Kowal*", "Kowal"), ("*kowski", "kowski"),
                           ("Щеп**скій", "Щепскій")):
            with self.subTest(term=term):
                self.search(term)
                self.assertIn(f"{term!r} as {read!r}", self.err)
                self.assertEqual(self.err.count("\n"), 1)
        self.search("Kowal*|Lis*ki", "Now*ak")
        self.assertEqual((self.err.count("no wildcard"), self.err.count(" as '")), (1, 3))

    def test_other_signs_print_no_wildcard_note(self):
        """Q1170"""
        self.pages("Jan Szczepanowski")
        for term in ("Szczepański?", "'Szczepański'", '"Kowalski"', "Müller", "Щепанскій", "Нечуй-Левицький", "O'Brien", "Nowak *1850",
                     "Kowalski.", "Ковальчук?"):
            with self.subTest(term=term):
                self.search(term)
                self.assertNotIn("wildcard", self.err)

    def test_pages_in_a_script_without_a_term(self):
        """Q1167"""
        self.pages("Jan Szczepański", "Иванъ Щепанскій, Jan", "крестьянинъ Петръ", "Anna", "Jan К. Nowak")
        self.search("Szczepański", "--top=0")
        self.assertIn("Pages mainly in Cyrillic letters: 2 of 5. No term has a Cyrillic spelling", self.text)
        self.assertEqual(self.report["pages_in_script_without_term"], 2)
        self.search("Щепанский", "--top=0")
        self.assertIn("Pages mainly in Latin letters: 3 of 5.", self.text)
        for terms in (("Szczepański|Щепанский",), ("Szczepański", "Иванъ")):
            self.search(*terms, "--top=0")
            self.assertNotIn("Pages mainly", self.text)
            self.assertEqual(self.report["pages_in_script_without_term"], 0)
        self.pages("Jan Szczepański", "Józef Müller, świadek")
        self.search("Szczepański")
        self.assertNotIn("Pages mainly", self.text)

    def test_soft_sign_and_i_forms(self):
        """Q881"""
        for term, text in (("Марья", "Марія Петрова"), ("Марья", "Марья"), ("Илья", "пророка Илія"), ("Марья", "МАРІЯ"), ("Прокофьев", "Прокофіевъ")):
            with self.subTest(term=term, text=text):
                self.assertEqual(self.hit(text, term)["edits"], 0)
        for term, text in (("Марья", "Дарія"), ("Илья", "Василія Лиліи"), ("Илья", "Лилія"), ("Марья", "Марфа")):
            with self.subTest(term=term, text=text):
                self.assertIsNone(self.hit(text, term))
        self.pages("Марія")
        self.assertEqual([list(m["terms"]) for m in self.search("Марья", "Мария")], [["Мария"]])

    def test_umlaut_written_with_two_letters(self):
        """Q984"""
        self.pages("Johann Boehm", "Johann Böhm", "Johann Bohm", "Hans Boehms", "Joh. Behm", "Böhm\nBoehm")
        found = {m["page"]: m["terms"]["Böhm"] for m in self.search("Böhm")}
        self.assertEqual({page: hit["edits"] for page, hit in found.items()}, dict.fromkeys(("p1", "p2", "p3", "p4", "p6"), 0))
        self.assertEqual((found["p6"]["line"], found["p6"]["other_matching_lines"]), ("Böhm", 1))
        self.assertIn("Exact spelling only, because the search stem is short: Böhm.", self.text)
        self.assertEqual(self.hit("Anna Mueller", "Müller")["edits"], 0)
        self.assertEqual(self.hit("Samuel", "Samuel")["edits"], 0)
        self.assertEqual(self.report["terms"][0]["patterns"], ["samuel"])
        self.assertIsNone(self.hit("Jan Bohem", "Böhm"))

    def test_added_spellings_take_only_case_endings(self):
        """Q881, Q984: review fault 1"""
        for term, words in (("Böhm", "Boehm Boehms Boehma Boehmowi"), ("Илья", "Илія Илии Илію Иліею"), ("Марья", "Марии Марію Маріей"),
                            ("Марьи", "Марія"), ("Прокофьев", "Прокофіевъ Прокофіева Прокофіеву"), ("Ильинский", "Иліинскаго")):
            for word in words.split():
                with self.subTest(term=term, word=word):
                    self.pages(f"x {word} y")
                    self.assertEqual([m["terms"][term]["edits"] for m in self.search(term, "--max-edits=0")], [0])
        for term, words in (("Böhm", "Boehmann Boehmer Boehme Boehmen Boehmke Zboehm"), ("Böhme", "Boehm Boehmer"),
                            ("Илья", "Илияна Или Илиевъ Лилія Иліинъ"), ("Марья", "Маріанна Маринъ Маріямъ Маріевка"),
                            ("Третьяк", "Третіяковъ")):
            for word in words.split():
                with self.subTest(term=term, word=word):
                    self.pages(f"x {word} y")
                    self.assertEqual(self.search(term, "--max-edits=0"), [])
        self.pages("Johann Boehmann")
        table = self.root / "known.csv"
        table.write_text("file,term\np1,Böhm\n", encoding="utf-8")
        self.assertIn("found: 0 of 1", self.run_tool(htr_search, self.root, "--known", table)[1])

    def test_names_split_in_numbered_lines(self):
        """Q879"""
        for text in ("[1] Marianna Nowa\n[2] kowska", "1. Marianna Nowa\n2. kowska", "[1] Marianna Nowa\n[2] -kowska",
                     "9) Marianna Nowa-\n10) kowska", "[09] Marianna Nowa\n[10] kowska"):
            with self.subTest(text=text):
                hit = self.hit(text, "Nowakowska")
                self.assertEqual((hit["edits"], hit["line"], hit.get("crosses_words")), (0, text.replace("\n", " | "), None))
                self.assertEqual("joined_without_hyphen" in hit, "-" not in text)

    def test_other_numbers_join_nothing(self):
        """Q879"""
        for text in ("[1] Marianna Nowa\n[3] kowska", "1. Marianna Nowa\n2. Kowska", "Marianna Nowa\n2. kowska",
                     "1. -Nowa\n2. -Kowska", "1. Nowa.\n2. kowska", "[1] Nowa\n[2]\n[3] kowska"):
            with self.subTest(text=text):
                self.assertIsNone(self.hit(text, "Nowakowska"))

    def test_long_lines_stay_fast(self):
        """Q1171, Q1060, Q1170, Q879"""
        start = time.process_time()
        for text in ("nowakowski" * 3000, "jan nowak " * 3000, " " * 30000 + "x", "[1] a | " * 4000 + "\n[2] b", "1" * 30000 + "\n-a"):
            self.pages(text)
            self.search("Nowak", "Jan")
        self.assertLess(time.process_time() - start, 4)
        start = time.process_time()
        htr_search.term_notes(["*" * 30000, "a*" * 15000, ".*" * 15000])
        self.assertLess(time.process_time() - start, 1)


class Log(Folder):
    def save(self, image, next="x", *extra, status="read", unit="Mill"):
        code, _, err = self.run_tool(scan_log, "--case-dir", self.root, "--unit", unit, "--image", image,
                                     "--status", status, "--note", "n", "--next", next, *extra)
        self.assertEqual(code, 0, err)
        return err

    def resume(self, *extra):
        code, out, err = self.run_tool(scan_log, "--case-dir", self.root, "--unit", "Mill", "--resume", *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def clear(self):
        (self.root / "scan-log.jsonl").unlink(missing_ok=True)


class TestLog(Log):
    def test_resume_lists_skipped_images(self):
        """Q1164"""
        self.save("010", "011")
        self.assertNotIn("skipped", self.resume())
        self.save("012", "013")
        self.assertEqual(self.resume()["skipped"], [["011", "011"]])
        self.save("016", "017")
        self.save("014", "015")
        self.assertEqual(self.resume()["skipped"], [["011", "011"], ["013", "013"]])
        self.assertNotIn("skipped", self.resume("--range", "010", "016"))
        self.save("011", "013", status="blocked")
        self.assertNotIn("skipped", self.resume())

    def test_one_filled_image_keeps_the_rest(self):
        """Q1164: review fault 2"""
        for steps, skipped in (((("010", "011"), ("014", "015"), ("011", "015")), [["012", "013"]]),
                               ((("010", "011"), ("014", "011"), ("011", "015")), [["012", "013"]]),
                               ((("010", "011"), ("016", "017"), ("013", "017")), [["011", "012"], ["014", "015"]]),
                               ((("010", "011"), ("014", "015"), ("011", "012")), None)):
            with self.subTest(steps=steps):
                self.clear()
                for image, following in steps:
                    self.save(image, following)
                self.assertEqual(self.resume().get("skipped"), skipped)

    def test_normal_orders_list_nothing(self):
        """Q1164"""
        for steps in (((1, 2), (2, 3), (3, "folio 9"), (9, 10)), ((1, 200), (200, 201)), ((40, 41), (112, 41), (41, 42)),
                      ((40, 41), (112, 90), (90, 41)), ((5, 4), (4, 3), (3, 2)), ((1, 2), ("cover", 2), (2, 3)), ((1, "Book 2"), (7, 8))):
            with self.subTest(steps=steps):
                self.clear()
                for image, following in steps:
                    self.save(image, following)
                self.assertNotIn("skipped", self.resume())

    def test_many_gaps_are_cut_and_counted(self):
        """Q1164"""
        with (self.root / "scan-log.jsonl").open("w", encoding="utf-8") as log:
            for n in range(0, 60000, 2):
                log.write(json.dumps(dict(timestamp="t", unit="Mill", image=str(n), status="read", note="n", next=str(n + 1))) + "\n")
        start = time.process_time()
        found = self.resume()
        self.assertLess(time.process_time() - start, 3)
        self.assertEqual((len(found["skipped"]), found["skipped"][0], found["skipped_ranges"]), (10, ["1", "1"], 29999))

    def test_year_search_is_no_skip(self):
        """Q1159"""
        self.save(40, 41, "--year", 1758)
        self.save(48, 41, "--year", 1759)
        self.assertEqual(self.save(112, 41, "--year", 1768, status="triaged"), "")
        self.assertEqual(self.save(90, 100, "--year", 1767, status="triaged"), "")
        self.assertEqual(self.save(95, 41), "")
        self.assertIn("No entry yet for images 41 to 42.", self.save(43, 44))

    def test_skips_with_a_year_or_triage_alone_still_speak(self):
        """Q1159"""
        self.save(40, 41)
        self.assertIn("41 to 42", self.save(43, 41 + 3, "--year", 1758))
        self.assertIn("44 to 45", self.save(46, 47, status="triaged"))

    def test_wrong_year_can_be_withdrawn(self):
        """Q1070"""
        for image, year in ((10, 1750), (30, 1755), (50, 1785), (60, 1760), (70, 1762)):
            self.save(image, "x", "--year", year)
        self.assertIsNone(self.resume("--find-year", 1751)["find_year"]["image"])
        self.save(50, "x", "--year", "unknown", status="partial")
        found = self.resume("--find-year", 1751)
        self.assertEqual(found["find_year"]["image"], "14")
        self.assertIsNone(found["last"]["year"])
        self.assertEqual(self.save(55, "x", "--year", 1758), "")
        self.save(50, "x", "--year", 1757)
        self.assertEqual(self.resume("--find-year", 1757)["find_year"]["image"], "50")
        self.save(50)
        self.assertEqual(self.resume("--find-year", 1757)["find_year"]["image"], "50")
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            scan_log.main(["--case-dir", str(self.root), "--unit", "Mill", "--resume", "--find-year", "unknown"])

    def test_estimate_outside_the_range(self):
        """Q1066"""
        for image, year in ((40, 1758), (61, 1761), (75, 1763)):
            self.save(image, "x", "--year", year)
        found = self.resume("--range", 40, 120, "--find-year", 1799)["find_year"]
        self.assertEqual((found["image"], found["outside_range"]), ("327", "120"))
        self.assertIn("Image 327 lies past the range end 120. The year may lie in another section or book.", found["check"])
        found = self.resume("--range", 40, 120, "--find-year", 1740)["find_year"]
        self.assertEqual(found["outside_range"], "40")
        self.assertIn("before the range start 40", found["check"])
        for extra in (("--range", 40, 120, "--find-year", 1765), ("--find-year", 1799), ("--range", 40, 120, "--find-year", 1761)):
            found = self.resume(*extra)["find_year"]
            self.assertNotIn("outside_range", found)
            self.assertNotIn("another section", found["check"])

    def test_blocked_guess_stays_in_the_range(self):
        """Q1066"""
        self.save(10, "x", "--year", 1758)
        self.save(20, "x", "--year", 1760)
        self.save(25, status="blocked")
        found = self.resume("--range", 10, 25, "--find-year", 1761)["find_year"]
        self.assertIn("Read the date on image 24 ", found["check"])


@unittest.skipUnless(Image, "Pillow not installed")
class TestSheets(Folder):
    def build(self, count, *args, size=(1200, 720)):
        out = Path(tempfile.mkdtemp(dir=self.root))
        scans = Path(tempfile.mkdtemp(dir=self.root))
        for n in range(1, count + 1):
            Image.new("L", size, 200).save(scans / f"f{n}.png")
        code, text, err = self.run_tool(scan_montage, scans, "--out", out, *args)
        self.assertEqual(code, 0, err)
        self.assertNotIn("Box", text)
        return err

    def test_partial_last_group_is_named(self):
        """Q208"""
        err = self.build(6, "--box", "0,0,1,1", "--step", 4)
        self.assertIn("The last sampled frame is 5, and the last frame is 6.", err)
        for count, step in ((5, 4), (8, 4), (6, 2), (3, 1), (7, 2)):
            with self.subTest(count=count, step=step):
                self.assertEqual(self.build(count, "--box", "0,0,1,1", "--step", step).count("\n"), 1)

    def test_half_box_is_given_for_the_whole_page(self):
        """Q1168"""
        box = "0.05,0.10,0.95,0.28"
        for half, whole in (("right", "0.525,0.1,0.975,0.28"), ("left", "0.025,0.1,0.475,0.28"), ("auto", "0.525,0.1,0.975,0.28")):
            err = self.build(3, "--half", half, "--box", box, "--per-sheet", 1)
            self.assertEqual(err.count(whole), 1)
            self.assertIn("artifact-region.csv", err)
        self.assertNotIn("artifact-region", self.build(1, "--box", box))
        self.assertNotIn("artifact-region", self.build(1, "--box", box, "--half", "auto", size=(120, 200)))


@unittest.skipUnless(Image, "Pillow not installed")
class TestCrops(Folder):
    def setUp(self):
        super().setUp()
        self.case = self.root / "case3"
        (self.case / "scans").mkdir(parents=True)
        Image.new("L", (400, 300), 200).save(self.case / "scans/p.png")
        (self.case / "artifact-register.csv").write_text("artifact_id\nA-1\n")

    def crop(self, image="scans/p.png", box="0,0,1,1"):
        self.regions = self.case / "artifact-region.csv"
        self.regions.write_text("region_id,artifact_id,claim_ids,image_path,box,rotation,locator,reading,translation,reader,notes\n"
                                f'X-4,A-1,,{image},"{box}",,k. 5,,,,\n', encoding="utf-8")
        return self.run_tool(evidence_crop, "--case-dir", self.case, "--replace")

    def test_percent_and_pixel_boxes_get_the_conversion(self):
        """Q875"""
        for box in ("10,10,90,50", "40,30,360,150"):
            code, _, err = self.crop(box=box)
            self.assertEqual(code, 1)
            for part in ("by 100", "width", "height"):
                self.assertIn(part, err)
        self.assertNotIn("by 100", self.crop(box="0.9,0.1,0.2,0.5")[2])
        self.assertEqual(self.crop(box="0.1,0.1,0.9,0.5")[0], 0)

    def test_crop_note_keeps_no_home_folder(self):
        """Q980"""
        outside = self.root / "Users/anna"
        outside.mkdir(parents=True)
        Image.new("L", (40, 30), 200).save(outside / "q.png")
        for image, saved, warned in ((self.case / "scans/p.png", "scans/p.png", 0), ("scans/p.png", "scans/p.png", 0),
                                     (outside / "q.png", "q.png", 1)):
            with self.subTest(image=image):
                code, _, err = self.crop(image)
                note = (self.case / "crops/X-4.json").read_text(encoding="utf-8")
                self.assertEqual((code, json.loads(note)["image_path"], err.count("outside the case folder")), (0, saved, warned))
                self.assertNotIn("Users", note + err)
                rows, _ = evidence_audit.read_csv(self.regions, set())
                warnings = evidence_audit.audit_regions(rows, self.case, {"A-1": {}}, {})[1]
                self.assertFalse([w for w in warnings if "differs from the register" in w])

    def test_pdf_and_tiff_refusals_name_the_guide(self):
        """Q790"""
        (self.case / "scans/a.pdf").write_bytes(b"%PDF-1.4\n")
        page = Image.new("L", (40, 30), 200)
        page.save(self.case / "scans/b.tif", save_all=True, append_images=[page])
        for name in ("a.pdf", "b.tif"):
            self.assertIn(f"{EXPORT_GUIDE}\n", self.crop(f"scans/{name}")[2])
        (self.case / "scans/c.png").write_bytes(b"no image")
        self.assertNotIn("Export one page", self.crop("scans/c.png")[2])


if __name__ == "__main__":
    unittest.main()
