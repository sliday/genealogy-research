"""Synthetic cases for facing pages, missing frames, known-name checks and cited sources."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import gedcom_check  # noqa: E402
import htr_search  # noqa: E402
import scan_montage  # noqa: E402

try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = None


class CaseFolder(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def run_tool(self, tool, *args: object) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = tool.main([str(a) for a in args])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()


class TestFrameAudit(CaseFolder):
    def audit(self, *args: object) -> tuple[int, dict]:
        code, out, _ = self.run_tool(scan_montage, self.root, "--audit-only", *args)
        return code, json.loads(out)

    def test_lists_gaps_duplicates_and_unnumbered_files(self) -> None:
        for name in ("f002.jpg", "f003.jpg", "g003.png", "f006.jpg", "f099.jpg", "cover.jpg", "004.txt"):
            (self.root / name).write_bytes(b"not an image")
        code, report = self.audit("--first", 1, "--last", 8)
        self.assertEqual(code, 1)
        self.assertEqual(report["missing"], [[1, 1], [4, 5], [7, 8]])
        self.assertEqual(report["duplicates"], {"3": ["f003.jpg", "g003.png"]})
        self.assertEqual(report["unnumbered"], ["cover.jpg"])
        self.assertEqual((report["planned"], report["present"]), (8, 3))

    def test_ignores_hidden_sidecar_files(self) -> None:
        for name in ("f1.jpg", "._f1.jpg", "._f2.jpg", "f3.jpg"):
            (self.root / name).write_bytes(b"")
        report = self.audit("--first", 1, "--last", 3)[1]
        self.assertEqual((report["missing"], report["duplicates"]), ([[2, 2]], {}))

    def test_full_range_passes_and_wide_range_stays_small(self) -> None:
        (self.root / "5.jpg").write_bytes(b"x")
        self.assertEqual(self.audit("--first", 5, "--last", 5)[0], 0)
        self.assertEqual(self.audit("--first", 1, "--last", 10**12)[1]["missing"], [[1, 4], [6, 10**12]])

    def test_needs_a_range_and_no_output(self) -> None:
        self.assertEqual(self.run_tool(scan_montage, self.root, "--audit-only", "--first", 1)[0], 2)
        self.assertEqual(self.run_tool(scan_montage, self.root, "--audit-only", "--first", 1, "--last", 2,
                                       "--out", self.root / "x")[0], 2)
        self.assertEqual(self.run_tool(scan_montage, self.root)[0], 2)


@unittest.skipIf(Image is None, "Pillow is not installed")
class TestSpread(CaseFolder):
    def setUp(self) -> None:
        super().setUp()
        self.scans = self.root / "scans"
        self.scans.mkdir()
        # The rule sits at 50% of the height on both pages, at two sizes.
        for number, size in ((12, (400, 600)), (13, (800, 1200))):
            page = Image.new("L", size, 255)
            ImageDraw.Draw(page).rectangle((0, size[1] // 2 - 3, size[0], size[1] // 2 + 3), fill=0)
            page.save(self.scans / f"p{number}.png")

    def spread(self, *args: object) -> tuple[int, str, str]:
        return self.run_tool(scan_montage, self.scans, "--out", self.root / "out", "--box", "0,0.4,1,0.6",
                             "--width", 400, *args)

    @staticmethod
    def dark_row(image, x: int) -> int:
        rows = [y for y in range(18, image.height) if image.getpixel((x, y)) < 100]
        return sum(rows) // len(rows)

    def test_rows_line_up_across_the_gutter(self) -> None:
        code, out, _ = self.spread("--spread", 12, 13)
        self.assertEqual(code, 0)
        with Image.open(out.strip()) as image:
            self.assertEqual(Path(out.strip()).name, "spread-0012-0013.jpg")
            self.assertLessEqual(abs(self.dark_row(image, 200) - self.dark_row(image, 640)), 1)

    def test_right_box_moves_only_the_right_page(self) -> None:
        code, out, _ = self.spread("--spread", 12, 13, "--right-box", "0,0.45,1,0.65")
        self.assertEqual(code, 0)
        with Image.open(out.strip()) as image:
            self.assertGreater(self.dark_row(image, 200) - self.dark_row(image, 640), 10)

    def test_refuses_overwrite_missing_frame_and_mixed_options(self) -> None:
        self.assertEqual(self.spread("--spread", 12, 13)[0], 0)
        self.assertIn("overwrite refused", self.spread("--spread", 12, 13)[2])
        self.assertIn("no image for frame 14", self.spread("--spread", 13, 14)[2])
        for extra in (("--spread", 12, 12), ("--spread", 12, 13, "--half", "left"), ("--right-box", "0,0,1,1"),
                      ("--spread", 12, 13, "--right-box", "0,0.4,1,0.7")):
            self.assertEqual(self.spread(*extra)[0], 2)


class TestKnownNames(CaseFolder):
    def known(self, rows: str, *args: object) -> tuple[int, dict]:
        pages = self.root / "pages"
        pages.mkdir(exist_ok=True)
        (pages / "p1.txt").write_text("Jan Kowalski\nMaria", encoding="utf-8")
        (pages / "p2.txt").write_text("Xqzvv Bbrt", encoding="utf-8")
        table = self.root / "known.csv"
        table.write_text(rows, encoding="utf-8")
        code, out, _ = self.run_tool(htr_search, pages, "--known", table, "--json", *args)
        return code, json.loads(out) if out else {}

    def test_counts_found_and_missed_on_the_named_page(self) -> None:
        code, report = self.known("file,term\np1,Kowalski\np2.txt,Kowalski\np2,Nowak\np1,Kowalski\n")
        self.assertEqual(code, 0)
        self.assertEqual((report["known_total"], report["found_count"], report["missed_count"]), (3, 1, 2))
        self.assertEqual(report["found"][0]["matched_text"], "Jan Kowalski")

    def test_missing_page_is_unchecked_not_missed(self) -> None:
        code, report = self.known("file,term\np9,Kowalski\np1,Li\n")
        self.assertEqual(code, 1)
        self.assertEqual((report["missed_count"], report["unchecked_count"]), (0, 2))

    def test_same_name_counts_once_and_empty_pages_stay_unchecked(self) -> None:
        pages = self.root / "pages"
        pages.mkdir()
        (pages / "p3.txt").write_text("", encoding="utf-8")
        (pages / "p4.txt").write_text("שלום", encoding="utf-8")
        code, report = self.known("file,term\np1,Kowalski\np1.txt,Kowalski\np1,kowalski\np3,Nowak\np4,Nowak\n")
        self.assertEqual(code, 1)
        self.assertEqual((report["known_total"], report["found_count"], report["missed_count"],
                          report["unchecked_count"]), (3, 1, 0, 2))

    def test_uses_the_same_edit_limit(self) -> None:
        self.assertEqual(self.known("file,term\np1,Kowalsky\n")[1]["found_count"], 1)
        self.assertEqual(self.known("file,term\np1,Kawalski\n", "--max-edits", 0)[1]["found_count"], 0)

    def test_rejects_bad_tables_and_mixed_modes(self) -> None:
        for rows in ("page,term\np1,Jan\n", "file,term\n", "file,term\np1,\n"):
            self.assertEqual(self.known(rows)[0], 2)
        self.assertEqual(self.known("file,term\np1,Maria\n", "--term", "Maria")[0], 2)
        self.assertEqual(self.run_tool(htr_search, self.root)[0], 2)


TREE = """0 HEAD
1 SOUR SomeProgram
0 @I1@ INDI
1 NAME Ada /Roe/
1 FAMC @F1@
1 BIRT
2 SOUR @S1@
3 PAGE act 42
2 SOUR @S9@
1 DEAT
2 SOUR @S1@
3 PAGE act 42
0 @I2@ INDI
1 NAME Jo /Lee/
1 SOUR Family Bible, see https://example.org/b?id=7&token=abc123
0 @F1@ FAM
1 CHIL @I1@
1 MARR
2 SOUR @S1@
3 PAGE act 3
0 @S1@ SOUR
1 TITL Mill parish,
2 CONT baptisms
1 NOTE Scan: https://example.org/mill.
0 TRLR
"""


class TestSourceList(CaseFolder):
    def sources(self, *args: object, tree: str = TREE) -> tuple[int, dict]:
        path = self.root / "tree.ged"
        path.write_text(tree, encoding="utf-8")
        before = path.read_bytes()
        code, out, _ = self.run_tool(gedcom_check, path, "--json", "--list-sources", *args)
        self.assertEqual(path.read_bytes(), before)
        return code, json.loads(out) if out else {}

    def test_groups_by_source_and_page(self) -> None:
        code, report = self.sources()
        self.assertEqual(code, 0)
        first, missing, bible, marriage = report["sources"]
        self.assertEqual(first["title"], "Mill parish, baptisms")
        self.assertEqual(first["page"], "act 42")
        self.assertEqual(first["links"], ["https://example.org/mill"])
        self.assertEqual(first["cited_by"], ["@I1@ Ada Roe: BIRT", "@I1@ Ada Roe: DEAT"])
        self.assertIs(missing["record_found"], False)
        self.assertEqual(bible["cited_by"], ["@I2@ Jo Lee: whole record"])
        self.assertEqual(marriage["page"], "act 3")

    def test_hides_login_values_in_links(self) -> None:
        text = json.dumps(self.sources()[1])
        self.assertNotIn("abc123", text)
        self.assertIn("id=7&token=[hidden]", text)
        for url, clean in (
            ("https://jo:pw9@example.org/a?id=1", "https://[hidden]@example.org/a?id=1"),
            ("https://jo:p/w9@example.org/a", "https://[hidden]@example.org/a"),
            ("https://example.org:8080/a@b?id=1", "https://example.org:8080/a@b?id=1"),
            ("https://example.org/a;jsessionid=pw9?id=1", "https://example.org/a;jsessionid=[hidden]?id=1"),
            ("https://example.org/a?token[]=pw9&jwt=pw9&authkey=pw9&passcode=p;w9",
             "https://example.org/a?token[]=[hidden]&jwt=[hidden]&authkey=[hidden]&passcode=[hidden]"),
            ("https://example.org/a?u=https%3A%2F%2Fx%3Ftoken%3Dpw9&id=1", "https://example.org/a?u=[hidden]&id=1"),
            ("https://example.org/a?code=F12&ark=3%3A1%3A3QS7", "https://example.org/a?code=F12&ark=3%3A1%3A3QS7"),
            ("https://example.org/a?accessToken=pw9&page=4", "https://example.org/a?accessToken=[hidden]&page=4"),
            ("https://example.org/a?monkey=4&page=x@y", "https://example.org/a?monkey=4&page=x@y"),
        ):
            with self.subTest(url=url):
                self.assertEqual(gedcom_check._clean_url(url), clean)

    def test_follows_shared_notes_and_media(self) -> None:
        tree = """0 HEAD
0 @I1@ INDI
1 NAME Ada /Roe/
1 NOTE @N1@
1 OBJE @O1@
1 SOUR @S1@
2 NOTE Copied from
3 SOUR Old list
0 @N1@ NOTE Loop
1 NOTE @N1@
1 SOUR Letter
0 @O1@ OBJE
1 SOUR Album
0 @S1@ SOUR
1 TITL Mill
1 NOTE @N2@
0 @N2@ NOTE See https://example.org/mill
0 TRLR
"""
        code, report = self.sources(tree=tree)
        self.assertEqual(code, 0)
        found = {s["title"]: s for s in report["sources"]}
        self.assertEqual(set(found), {"Letter", "Album", "Mill", "Old list"})
        self.assertEqual(found["Mill"]["links"], ["https://example.org/mill"])
        self.assertEqual(found["Old list"]["cited_by"], ["@I1@ Ada Roe: SOUR.NOTE"])

    def test_person_selection_includes_their_family(self) -> None:
        cited = [c for s in self.sources("I1")[1]["sources"] for c in s["cited_by"]]
        self.assertIn("@F1@: MARR", cited)
        self.assertFalse([c for c in cited if "Jo Lee" in c])
        self.assertEqual(self.sources("@I77@")[0], 2)

    def test_broken_tree_reports_an_incomplete_list(self) -> None:
        code, report = self.sources(tree=TREE.replace("1 DEAT", "bad line"))
        self.assertEqual(code, 1)
        self.assertTrue(report["parse_problems"])


if __name__ == "__main__":
    unittest.main()
