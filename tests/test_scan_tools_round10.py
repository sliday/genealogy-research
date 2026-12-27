"""Check frame audits, saved downloads, page search, scan logs and page views on fictional files."""
import csv
import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import evidence_crop, hash_artifact, htr_search, scan_log, scan_montage

try:
    from PIL import Image
except ImportError:
    Image = None

LOGIN = b"<!DOCTYPE html><html><body>Log in</body></html>"
JPEG = b"\xff\xd8\xff\xe0\x00\x04ab\xff\xda\x00\x02" + b"scan data " * 20 + b"\xff\xd9"
PNG = b"\x89PNG\r\n\x1a\n" + b"\0\0\0\x04IDATdatacrc!" + b"\0\0\0\0IENDcrc!"


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode() if isinstance(data, str) else data)
        return path

    def run_tool(self, tool, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = tool.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()


class TestAudit(Folder):
    def audit(self, first, last):
        code, out, err = self.run_tool(scan_montage, self.root, "--audit-only", "--first", first, "--last", last)
        return code, json.loads(out), err

    def test_names_cut_files(self):
        """Q970"""
        self.write("f_001.jpg", JPEG)
        self.write("f_002.jpg", JPEG[:len(JPEG) // 2])
        self.write("f_003.png", PNG)
        self.write("f_004.png", PNG[:-14])
        self.write("cover.jpg", JPEG[:-2])
        self.write("f_009.jpg", JPEG[:-2])
        code, report, _ = self.audit(1, 4)
        self.assertEqual((code, report["cut_files"]), (1, ["cover.jpg", "f_002.jpg", "f_004.png"]))
        self.assertEqual((report["present"], report["empty_files"], report["web_pages"]), (4, [], []))

    def test_one_cut_file_alone_fails_the_audit(self):
        """Q970"""
        self.write("f_1.jpg", JPEG[:-2])
        self.assertEqual(self.audit(1, 1)[0], 1)

    def test_whole_and_other_files_are_not_cut(self):
        """Q970"""
        for number, data in enumerate((JPEG, PNG, JPEG + b"\0" * 40, b"\0\0\0\x0cjP  \r\n\x87\nrest of the data", b"x" * 99), 1):
            self.write(f"f_{number}.jpg", data)
        code, report, _ = self.audit(1, 5)
        self.assertEqual((code, report["cut_files"]), (0, []))
        self.write("f_6.jpg", b"")
        self.write("f_7.jpg", LOGIN)
        code, report, _ = self.audit(1, 7)
        self.assertEqual((report["cut_files"], report["empty_files"], report["web_pages"]), ([], ["f_6.jpg"], ["f_7.jpg"]))


class TestImageIds(Folder):
    def number(self, name):
        return scan_montage.frame_number(self.root / name)

    def test_an_image_id_is_no_frame_number(self):
        """Q961"""
        for name in ("record-image_3QHV-G3GM-6Q4X-C.jpg", "record-image_3QS7-89MR-SVKB-X.jpg", "3QHV-53GM-7Q9X-8.jpg",
                     "record-image_3QS7-L9MR-SVKT-Z (1).jpg", "33S7-9BVC-9F5D.jpg", "3_1_3QS7-89MR-SVKB-X.png"):
            with self.subTest(name=name):
                self.assertIsNone(self.number(name))

    def test_other_names_keep_their_number(self):
        """Q961"""
        for name, number in (
                ("f_0012.jpg", 12), ("BK12-PG34-FR56.jpg", 56), ("BK12-PG34.jpg", 34), ("f_0012_3QS7-89MR-SVKB-X.jpg", 12), ("3QS7-89MR-SVKB-X_0013.jpg", 13),
                ("VOL3-1850-0012.jpg", 12), ("BK12-1850-0034.jpg", 34), ("BK12-PG34-0056.jpg", 56), ("1850-1851-0007.jpg", 7),
                ("REG1-BIRTH-0012.jpg", 12), ("Księga-1872-0034.jpg", 34), ("метрика1-1850-0007.jpg", 7),
                ("Kirchenbuch-1801-05.jpg", 5), ("DGS-004567890_00123.jpg", 123), ("C-9956-0044.jpg", 44), ("7.jpg", 7)):
            with self.subTest(name=name):
                self.assertEqual(self.number(name), number)

    def test_audit_lists_ids_as_unnumbered_with_advice(self):
        """Q961"""
        for name in ("record-image_3QHV-G3GM-6Q4X-C.jpg", "f_0012.jpg"):
            self.write(name, JPEG)
        code, out, err = self.run_tool(scan_montage, self.root, "--audit-only", "--first", 12, "--last", 12)
        report = json.loads(out)
        self.assertEqual((code, report["present"], report["unnumbered"]), (1, 1, ["record-image_3QHV-G3GM-6Q4X-C.jpg"]))
        self.assertIn("record-image_3QHV-G3GM-6Q4X-C.jpg", err)
        self.assertIn("Add a frame number", err)

    def test_plain_unnumbered_name_gets_no_id_advice(self):
        """Q961"""
        self.write("cover.jpg", JPEG)
        self.assertEqual(self.run_tool(scan_montage, self.root, "--audit-only", "--first", 1, "--last", 1)[2], "")

    @unittest.skipUnless(Image, "Pillow not installed")
    def test_sheet_skips_ids_with_advice(self):
        """Q961"""
        for letter in "XZ":
            Image.new("L", (100, 100)).save(self.root / f"record-image_3QS7-89MR-SV4T-{letter}.jpg")
        args = (self.root, "--out", self.root / "out", "--box", "0,0,1,1")
        code, _, err = self.run_tool(scan_montage, *args)
        self.assertEqual(code, 1)
        self.assertNotIn("duplicate", err)
        self.assertIn("f_0001.jpg", err)
        Image.new("L", (100, 100)).save(self.root / "f_0012.jpg")
        code, _, err = self.run_tool(scan_montage, *args)
        self.assertEqual((code, (self.root / "out/strip-0012-0012.jpg").exists()), (0, True))
        self.assertIn("Add a frame number", err)

    def test_long_names_stay_fast(self):
        """Q961"""
        start = time.process_time()
        for text in ("3", "3QS7-", "A1", "3_1_", "-", "A1-"):
            scan_montage.IMAGE_ID.sub(" ", text * 20000)
            scan_montage.frame_token(Path((text * 250)[:250]))
        self.assertLess(time.process_time() - start, 1)


class TestDownloads(Folder):
    def warning(self, name, data):
        return hash_artifact.inspect_file(self.write(name, data))["warning"]

    def test_login_page_under_any_scan_name(self):
        """Q971"""
        for name, kind in (("act.jpg", "jpeg"), ("act.pdf", "pdf"), ("act.png", "png"), ("act.docx", "zip/docx")):
            with self.subTest(name=name):
                warning = self.warning(name, LOGIN)
                self.assertIn(f"expects {kind}, but bytes look like html/xml", warning)
                self.assertIn("login or error page", warning)
                self.assertIn("download it again", warning)
        self.assertIn("login or error page", self.warning("act.jp2", LOGIN))

    def test_other_mismatches_keep_their_text(self):
        """Q971"""
        for data, kind in ((PNG, "png"), (b"<?xml version='1.0'?><alto/>", "html/xml"), (b"404 Not Found", "other"),
                           ("Страница".encode(), "other"), ("Księga <html>".encode(), "other")):
            with self.subTest(kind=kind, data=data[:12]):
                self.assertEqual(self.warning("act.jpg", data), f"extension .jpg expects jpeg, but bytes look like {kind}")
        self.assertIsNone(self.warning("act.html", LOGIN))
        self.assertIsNone(self.warning("act.jpg", JPEG))


class Search(Folder):
    def search(self, *args):
        code, out, _ = self.run_tool(htr_search, *args, "--json")
        return code, json.loads(out)

    def text(self, *args):
        return self.run_tool(htr_search, *args)[1]

    def pages(self, *args):
        return [m["page"] for m in self.search(self.root, *args)[1]["matches"]]


class TestScripts(Search):
    POLISH = "Akt ten stawiającemu i świadkom przeczytany\npatrini fuerunt Thomas et Agnes\n"

    def test_cyrillic_pattern_skips_a_latin_page(self):
        """Q975"""
        self.write("p1.txt", self.POLISH)
        for term in ("Тарас|Taras", "Тарас", "Марта", "Марта|Marta"):
            with self.subTest(term=term):
                self.assertEqual(self.pages("--term", term), [])

    def test_latin_spelling_still_hits_and_counts_alone(self):
        """Q975"""
        self.write("p1.txt", self.POLISH + "Taras Zub\n")
        hit = self.search(self.root, "--term", "Тарас|Taras")[1]["matches"][0]["terms"]["Тарас"]
        self.assertEqual((hit["edits"], hit["line"]), (0, "Taras Zub"))
        self.assertNotIn("other_matching_lines", hit)

    def test_cyrillic_pages_keep_their_hits(self):
        """Q975"""
        for number, line in enumerate(("Tapaсa Зуба", "сын Тараса", "Тарасъ Зубъ", "Taras alias Тарас"), 1):
            self.write(f"p{number}.txt", line)
        self.assertEqual(self.pages("--term", "Тарас|Taras"), ["p1", "p2", "p3", "p4"])
        self.write("p1.txt", "Tapac Зуб")
        self.assertIn("p1", self.pages("--term", "Тарас"))


class TestMissingTerms(Search):
    def test_lists_terms_without_a_match(self):
        """Q059"""
        self.write("p1.txt", "Anna Zub")
        self.write("p2.json", "{")
        code, report = self.search(self.root, "--term", "Anna", "--term", "Kowalski|Ковальский")
        self.assertEqual((code, report["terms_without_match"], report["terms_only_on_pages_not_shown"]), (1, ["Kowalski"], []))
        self.assertEqual(len(report["pages_failed"]), 1)
        out = self.text(self.root, "--term", "Anna", "--term", "Kowalski")
        self.assertIn("Terms without a match on the searched pages: Kowalski.", out)

    def test_tells_omitted_pages_apart(self):
        """Q059"""
        self.write("p1.txt", "Anna Zub")
        self.write("p2.txt", "Nowak")
        args = (self.root, "--term", "Anna", "--term", "Nowak", "--term", "Kowalski")
        report = self.search(*args, "--top", 1)[1]
        self.assertEqual((report["terms_without_match"], report["terms_only_on_pages_not_shown"]), (["Kowalski"], ["Nowak"]))
        self.assertIn("Terms found only on pages not shown: Nowak.", self.text(*args, "--top", 1))
        report = self.search(*args, "--min-terms", 2)[1]
        self.assertEqual(report["terms_only_on_pages_not_shown"], ["Anna", "Nowak"])

    def test_found_terms_and_single_terms_stay_quiet(self):
        """Q059"""
        self.write("p1.txt", "Anna Zub")
        self.write("p2.txt", "Nowak")
        report = self.search(self.root, "--term", "Anna", "--term", "Nowak")[1]
        self.assertEqual((report["terms_without_match"], report["terms_only_on_pages_not_shown"]), ([], []))
        self.assertNotIn("Terms ", self.text(self.root, "--term", "Anna", "--term", "Nowak"))
        self.assertNotIn("Terms ", self.text(self.root, "--term", "Kowalski"))
        self.assertNotIn("Terms ", self.text(self.root, "--term", "Anna", "--term", "Nowak", "--top", 0))


class TestPageOrder(Search):
    def test_ties_follow_page_numbers(self):
        """Q778"""
        paths = {n: self.write(f"p{n}.txt", "Anna Zub") for n in (1, 10, 2)}
        self.assertEqual(self.pages("--term", "Anna"), ["p1", "p2", "p10"])
        self.assertEqual(self.pages("--term", "Anna", "--top", 2), ["p1", "p2"])
        # A shell lists pages/*.txt in letter order.
        report = self.search(*paths.values(), "--term", "Anna")[1]
        self.assertEqual([m["page"] for m in report["matches"]], ["p1", "p2", "p10"])

    def test_better_hits_and_folder_order_stay(self):
        """Q778"""
        for name, text in (("b/p1.txt", "Kowalski"), ("a/p10.txt", "Kowalski"), ("a/p2.txt", "Kowalsky"), ("a/p3.txt", "Kowalski")):
            self.write(name, text)
        def order(*args):
            matches = self.search(*args, "--term", "Kowalski", "--term", "Kowal")[1]["matches"]
            return [Path(m["source_file"]).relative_to(self.root).as_posix() for m in matches]
        self.assertEqual(order(self.root / "b", self.root / "a"), ["b/p1.txt", "a/p2.txt", "a/p3.txt", "a/p10.txt"])
        self.assertEqual(order(self.root / "b/p1.txt", self.root / "a/p3.txt"), ["b/p1.txt", "a/p3.txt"])
        self.write("a/p2.txt", "Kowaxski")
        self.assertEqual(self.pages("-r", "--term", "Kowalski"), ["p3", "p10", "p1", "p2"])

    def test_folders_and_odd_names(self):
        """Q778"""
        for name in ("vol10/1.txt", "vol2/10.txt", "vol2/9.txt", "vol2/акт 3.txt", "vol2/Księga.txt"):
            self.write(name, "Anna")
        self.assertEqual(self.pages("-r", "--term", "Anna"), ["9", "10", "Księga", "акт 3", "1"])


class TestOtherFiles(Search):
    def test_table_beside_pages_keeps_coverage(self):
        """Q799"""
        self.write("p1.txt", "Anna")
        table = self.write("known.csv", "file,term\np1,Anna\n")
        report = self.search(self.root, "--term", "Anna")[1]
        self.assertEqual((report["input_coverage_complete"], report["skipped_files"]), (True, []))
        self.assertEqual(report["table_files"], [str(table)])
        out = self.text(self.root, "--term", "Anna")
        self.assertNotIn("Convert", out)
        self.assertIn("Tables not searched: 1 .csv.", out)

    def test_pdf_advice_names_its_pages(self):
        """Q799"""
        self.write("p1.txt", "Anna")
        self.write("book.PDF", b"%PDF-")
        self.write("known.csv", "file,term\n")
        report = self.search(self.root, "--term", "Anna")[1]
        self.assertFalse(report["input_coverage_complete"])
        out = self.text(self.root, "--term", "Anna")
        self.assertIn("not searched: 1 (1 .pdf). Extract the pages of each PDF", out)
        self.assertNotIn("Convert", out)
        self.write("p3.hocr", "Anna")
        out = self.text(self.root, "--term", "Anna")
        self.assertIn("Extract the pages of each PDF", out)
        self.assertIn("Convert the other files to .txt", out)

    def test_other_formats_keep_their_advice(self):
        """Q799"""
        self.write("p1.txt", "Anna")
        self.write("p3.hocr", "Anna")
        self.assertIn("Files in other formats not searched: 1 (1 .hocr). Convert them to .txt, or list them with --json.",
                      self.text(self.root, "--term", "Anna"))
        self.assertFalse(self.search(self.root, "--term", "Anna")[1]["input_coverage_complete"])


class TestCrossedWords(Search):
    def hit(self, term, *lines):
        self.write("p1.txt", "\n".join(lines))
        matches = self.search(self.root, "--term", term)[1]["matches"]
        return next(iter(matches[0]["terms"].values()))

    def test_marks_a_match_across_words(self):
        """Q576"""
        for term, line in (("Anna", "Jan Nakonieczny"), ("Anna", "Ann Adamska"), ("Anna", "Jan, Nakonieczny"),
                           ("Anna", "Jan Nakonieczny, Jan Nawrot"), ("Anna", "Jan.Nakonieczny"), ("Anna", "Jan!Nakonieczny"), ("Анна", "Иван.Наумов"), ("Анна", "Иван Наумов"), ("Kowalski", "Kowal ski"),
                           ("Anna Zub", "Jan Na Zub"), ("Анна", "Иванъ Наумовъ")):
            with self.subTest(term=term, line=line):
                hit = self.hit(term, line)
                self.assertEqual((hit["edits"], hit["line"], hit.get("crosses_words")), (0, line, True))
        self.assertIn("[crosses words, check the image]", self.text(self.root, "--term", "Анна"))

    def test_ordinary_matches_carry_no_marker(self):
        """Q576"""
        for term, line in (("Anna", "Anna Zub"), ("Anna", "Jan Nakonieczny i Anna Zub"), ("Anna", "Marianna Zub"),
                           ("Jan Kowalski", "syn Jana, Jan Kowalska"), ("Jan Kowalski", "Jan, Kowalski"),
                           ("Zub Anna|Anna Zub", "Anna Zub"), ("Anna|Nakonieczny", "Jan Nakonieczny"), ("Nowak-Zub", "Nowak Zub"), ("NowakZub", "Nowak-Zub"),
                           ("Анна Зубъ", "Анна Зубъ"), ("Müller", "Johann Müller"), ("Łukasz", "Św. Łukasz"),
                           ("Kowalski", "Kow[al]ski"), ("Kowalski", "KOW.ALSKI"), ("Kowalski", "Kow.alski"), ("Ковальський", "Іван Ковальський"), ("Kowalski", "Kowxlski Jan")):
            with self.subTest(term=term, line=line):
                self.assertNotIn("crosses_words", self.hit(term, line))

    def test_wrapped_name_carries_no_marker(self):
        """Q576"""
        for lines in (("Jan Kowal-", "ski"), ("Jan Kowal", "-ski"), ("Jan Kowal -", "ski Jan"), ("Jan Kowal ¬", "ski")):
            with self.subTest(lines=lines):
                self.assertNotIn("crosses_words", self.hit("Kowalski", *lines))
        self.assertTrue(self.hit("Anna", "Jan Na-", "wrot")["crosses_words"])

    def test_a_clean_line_is_shown_first(self):
        """Q576"""
        for lines, shown in ((("Jan Nakonieczny", "Anna Zub"), "Anna Zub"), (("An na Zub", "Anna Zub"), "Anna Zub")):
            with self.subTest(lines=lines):
                hit = self.hit("Anna", *lines)
                self.assertEqual((hit["line"], hit.get("crosses_words"), hit["other_matching_lines"]), (shown, None, 1))

    def test_known_names_carry_the_marker(self):
        """Q576"""
        page = self.write("p1.txt", "Jan Nakonieczny")
        known = self.write("known.csv", "file,term\np1,Anna\np1,Nakonieczny\n")
        found = self.search(page, "--known", known)[1]["found"]
        self.assertEqual([e.get("crosses_words") for e in found], [True, None])
        self.assertIn("crosses words", self.text(page, "--known", known))

    def test_long_lines_stay_fast(self):
        """Q576"""
        start = time.process_time()
        for line in ("a " * 20000, "an na " * 5000, "- | " * 9000 + "an na", " " * 20000 + "an na", "aaa," * 9000):
            self.write("p1.txt", line)
            self.search(self.root, "--term", "Anna", "--term", "Aaa")
        self.assertLess(time.process_time() - start, 2)


class TestScanLog(Folder):
    def test_missing_log_is_explained(self):
        """Q800"""
        case = self.root / "case"
        for made in (False, True):
            if made:
                case.mkdir()
            for args in (("--list-units",), ("--unit", "Księga", "--resume")):
                with self.subTest(made=made, args=args):
                    code, out, err = self.run_tool(scan_log, "--case-dir", case, *args)
                    self.assertEqual((code, out), (1, ""))
                    self.assertIn(str(case), err)
                    self.assertIn("No scan log exists yet" if made else "does not exist", err)
                    self.assertNotIn("Errno", err)
        self.assertEqual(list(case.iterdir()), [])

    def test_present_log_still_reads(self):
        """Q800"""
        args = ("--case-dir", self.root, "--unit", "Księga")
        self.assertEqual(self.run_tool(scan_log, *args, "--image", 1, "--status", "read", "--note", "x", "--next", 2)[0], 0)
        self.assertEqual(self.run_tool(scan_log, *args, "--resume")[::2], (0, ""))
        self.assertEqual(self.run_tool(scan_log, "--case-dir", self.root, "--list-units")[::2], (0, ""))


@unittest.skipUnless(Image, "Pillow not installed")
class TestPageView(Folder):
    def cut(self, name, comment):
        source = Image.linear_gradient("L").convert("RGB")
        case = self.root / name
        case.mkdir()
        source.save(case / "p.jpg", quality=90, **({"comment": comment} if comment else {}))
        for register, row in (("artifact-register.csv", {"artifact_id": "A-1", "sha256": ""}),
                              ("artifact-region.csv", {"region_id": "X-1", "artifact_id": "A-1", "image_path": "p.jpg",
                                                       "box": "0.2,0.2,0.6,0.6", "locator": "", "rotation": "",
                                                       "transcription": "", "reader": "", "confidence": "", "notes": ""})):
            with (case / register).open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, row)
                writer.writeheader()
                writer.writerow(row)
        code, _, err = self.run_tool(evidence_crop, "--case-dir", case)
        self.assertEqual(code, 0, err)
        return case

    def test_page_view_drops_the_comment(self):
        """Q962"""
        case, plain = self.cut("a", b"Call Anna 555-0100"), self.cut("b", None)
        with Image.open(case / "p.jpg") as source:
            self.assertEqual(source.info["comment"], b"Call Anna 555-0100")
        for name in ("X-1-page.jpg", "X-1.png"):
            self.assertNotIn(b"555-0100", (case / "crops" / name).read_bytes())
            with Image.open(case / "crops" / name) as saved, Image.open(plain / "crops" / name) as expected:
                self.assertNotIn("comment", saved.info)
                self.assertEqual((saved.size, saved.tobytes()), (expected.size, expected.tobytes()))


if __name__ == "__main__":
    unittest.main()
