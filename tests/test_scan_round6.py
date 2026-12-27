"""Check downloads, contact sheets, crops and scan logs on fictional files."""
import csv
import io
import json
import struct
import tempfile
import unittest
import zlib
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import evidence_crop, hash_artifact, scan_log, scan_montage

try:
    from PIL import Image, features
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

    def warning(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        return hash_artifact.inspect_file(path)["warning"]


class TestDownloads(Folder):
    page = b"<!DOCTYPE html><html><body>Login</body></html>"

    def test_html_under_other_extensions(self):
        """Q597"""
        for suffix in ("djvu", "jp2", "ged", "txt", "xls", "odt", "bmp"):
            with self.subTest(suffix=suffix):
                self.assertIn("starts with HTML", self.warning(f"x.{suffix}", self.page))
        self.assertEqual(self.run_tool(hash_artifact, self.root / "x.ged")[0], 1)
        for name in ("x.html", "x.HTM", "x.xhtml", "x.php", "x.hocr", "saved-page"):
            with self.subTest(name=name):
                self.assertIsNone(self.warning(name, self.page))
        self.assertIsNone(self.warning("x.txt", b"The <html> tag starts a page."))
        self.assertIsNone(self.warning("x.ged", b"\xef\xbb\xbf0 HEAD\n"))

    def test_byte_order_mark_before_html(self):
        """Q123"""
        for suffix in ("csv", "tsv", "json", "xml"):
            self.assertIn("starts with HTML", self.warning(f"x.{suffix}", b"\xef\xbb\xbf" + self.page))
        self.assertIn("html/xml", self.warning("x.jpg", b"\xef\xbb\xbf" + self.page))
        self.assertIsNone(self.warning("x.csv", b"\xef\xbb\xbfname,year\n"))
        self.assertIsNone(self.warning("x.xml", b'\xef\xbb\xbf<?xml version="1.0"?><alto/>'))

    def test_comment_before_html(self):
        """Q414"""
        for lead in (b"<!-- page 1 -->", b"\n<!-- a -->\n<!-- b -->\n", b"<!-- " + b"x" * 2000 + b" -->"):
            self.assertIn("starts with HTML", self.warning("x.csv", lead + self.page))
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'
        for lead in (b"<!-- plan -->", b"<!-- <html> -->"):
            for name in ("x.svg", "x.txt"):
                self.assertIsNone(self.warning(name, lead + svg))
        self.assertIsNone(self.warning("x.xml", b"<!-- a --><alto/><!-- b --><html></html>"))

    @staticmethod
    def jpeg(thumb=b""):
        def segment(marker, body):
            return b"\xff" + marker + struct.pack(">H", len(body) + 2) + body
        head = b"\xff\xd8" + segment(b"\xe1", b"Exif\0\0" + thumb) + segment(b"\xc0", b"\x08" + b"\0" * 14)
        return head + segment(b"\xda", b"\0" * 10) + b"\x12\xff\x00\x34" * 400 + b"\xff\xd9"

    def test_truncated_jpeg(self):
        """Q596"""
        whole = self.jpeg()
        for data in (whole, self.jpeg(whole), whole + b"\0" * 200_000, whole + whole):
            self.assertIsNone(self.warning("x.jpg", data))
        thumbed = self.jpeg(whole)
        thumb_end = thumbed.index(b"\xff\xd9") + 2
        for data in (whole[:len(whole) // 2], thumbed[:-300], thumbed[:len(whole) // 2], thumbed[:thumb_end]):
            self.assertIn("may be incomplete", self.warning("x.jpg", data))

    def test_truncated_png(self):
        """Q596"""
        def chunk(kind, body):
            return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        whole = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 9, 9, 8, 0, 0, 0, 0))
                 + chunk(b"IDAT", zlib.compress(b"\0" * 90)) + chunk(b"IEND", b""))
        self.assertIsNone(self.warning("x.png", whole))
        self.assertIsNone(self.warning("x.png", whole + b"\0" * 200_000))
        self.assertIn("may be incomplete", self.warning("x.png", whole[:len(whole) // 2]))
        noted = whole[:33] + chunk(b"tEXt", b"Comment\0IEND") + whole[33:]
        self.assertIsNone(self.warning("x.png", noted))
        for cut in (58, 70, len(noted) - 12):
            self.assertIn("may be incomplete", self.warning("x.png", noted[:cut]))

    def test_truncated_pdf(self):
        """Q596"""
        whole = b"%PDF-1.4\n" + b"1 0 obj\n<<>>\nendobj\n" * 50 + b"startxref\n9\n%%EOF\n"
        self.assertIsNone(self.warning("x.pdf", whole))
        self.assertIsNone(self.warning("x.pdf", whole + b"\0" * 200_000))
        self.assertIn("may be incomplete", self.warning("x.pdf", whole[:len(whole) // 2]))
        self.assertIn("may be incomplete", self.warning("x.pdf", whole[:21]))
        # A PDF saved for the web has an end marker near its start.
        web = b"%PDF-1.4\n1 0 obj\n<</Linearized 1/L 0000600/N 1>>\nendobj\n%%EOF\n"
        web += b"x" * (594 - len(web)) + b"%%EOF\n"
        self.assertEqual(len(web), 600)
        self.assertIsNone(self.warning("x.pdf", web))
        self.assertIsNone(self.warning("x.pdf", web + b"2 0 obj\nendobj\n%%EOF\n"))
        for cut in (300, web.index(b"%%EOF") + 6):
            self.assertIn("may be incomplete", self.warning("x.pdf", web[:cut]))

    def test_truncation_sets_exit_code(self):
        """Q596"""
        path = self.root / "x.jpg"
        path.write_bytes(self.jpeg()[:500])
        code, _, err = self.run_tool(hash_artifact, path)
        self.assertEqual(code, 1)
        self.assertIn("Open the file", err)

    def test_repeated_path_is_read_once(self):
        """Q351"""
        (self.root / "sub").mkdir()
        first, twin = self.root / "a.txt", self.root / "b.txt"
        first.write_text("Anna")
        twin.write_text("Anna")
        other = self.root / "sub" / ".." / "a.txt"
        with patch.object(hash_artifact, "inspect_file", wraps=hash_artifact.inspect_file) as inspect:
            code, out, _ = self.run_tool(hash_artifact, first, other, twin, "--json")
        self.assertEqual((code, inspect.call_count), (0, 2))
        rows = json.loads(out)
        self.assertEqual([r["file"] for r in rows], [str(first), str(other), str(twin)])
        self.assertEqual([r.get("duplicate_of") for r in rows], [None, None, str(first)])

    def test_link_with_another_extension_keeps_its_own_check(self):
        """Q351"""
        first, link = self.root / "a.txt", self.root / "a.pdf"
        first.write_text("Anna")
        try:
            link.symlink_to(first)
        except OSError as exc:
            self.skipTest(str(exc))
        self.assertEqual(self.run_tool(hash_artifact, first, link)[0], 1)


    def test_a_partial_batch_stays_a_list(self):
        """Q350"""
        good = self.root / "act.txt"
        good.write_text("Birth 1880", encoding="utf-8")
        code, out, err = self.run_tool(hash_artifact, good, self.root / "gone.jpg", "--json")
        self.assertEqual((code, [r["file"] for r in json.loads(out)]), (2, [str(good)]))
        self.assertIn("gone.jpg", err)
        self.assertEqual(json.loads(self.run_tool(hash_artifact, good, "--json")[1])["file"], str(good))


class Images(Folder):
    def save(self, name, value=200, mode="L", **options):
        Image.new(mode, (60, 40), value).save(self.root / name, **options)

    def tiff(self, name, *values, reduced=False):
        """Write 60x40 gray pages. With reduced, pages after the first are marked as smaller copies."""
        data = b"II*\0" + struct.pack("<I", 8)
        for n, value in enumerate(values):
            tags = {254: int(reduced and n > 0), 256: 60, 257: 40, 258: 8, 259: 1, 262: 1, 277: 1, 278: 40, 279: 2400}
            end = len(data) + 2 + 12 * (len(tags) + 1) + 4
            tags = dict(sorted({**tags, 273: end}.items()))
            data += struct.pack("<H", len(tags))
            data += b"".join(struct.pack("<HHII", tag, 4, 1, number) for tag, number in tags.items())
            data += struct.pack("<I", end + 2400 if n < len(values) - 1 else 0) + bytes([value]) * 2400
        (self.root / name).write_bytes(data)


@unittest.skipUnless(Image, "Pillow is not installed")
class TestSheets(Images):
    def build(self, *args):
        return self.run_tool(scan_montage, self.root, "--out", self.root / "out", "--box", "0,0,1,1", "--width", 60, *args)

    def strip(self, name):
        return scan_montage.make_strip(self.root / name, (0, 0, 1, 1), "none", 0, 60, 1.0)

    def test_names_missing_frames(self):
        """Q587"""
        for n in (1, 2, 3, 4, 6, 7, 8, 9):
            self.save(f"f{n}.png")
        code, _, err = self.build("--first", 1, "--last", 9)
        self.assertEqual(code, 0)
        self.assertIn("Missing in range: 5.", err)
        self.assertIn("--audit-only --first 1 --last 9", err)
        self.assertIn("Missing in range: 5.", self.build("--prefix", "b-")[2])
        self.assertIn("Missing in range: 5, 10-1000000000000.", self.build("--prefix", "c-", "--last", 10**12)[2])

    def test_complete_or_sampled_frames_stay_quiet(self):
        """Q587"""
        for n in (3, 4, 5):
            self.save(f"f{n}.png")
        self.assertNotIn("Missing", self.build()[2])
        self.assertNotIn("Missing", self.build("--prefix", "b-", "--step", 2)[2])

    def test_missing_list_is_capped(self):
        """Q587"""
        for n in range(1, 60, 2):
            self.save(f"f{n}.png")
        err = self.build()[2]
        self.assertIn("20, ... (19 more gaps).", err)
        self.assertNotIn("22", err)

    def test_other_scan_formats(self):
        """Q589"""
        if not (features.check("webp") and features.check("jpg_2000")):
            self.skipTest("Pillow lacks WebP or JPEG 2000")
        self.save("f1.jpg")
        self.save("f2.webp")
        self.save("f3.jpg")
        self.save("f4.jp2")
        self.save("f5.jfif", format="JPEG")
        (self.root / "f6.gif").write_bytes(b"GIF89a")
        audit = json.loads(self.run_tool(scan_montage, self.root, "--audit-only", "--first", 1, "--last", 6)[1])
        self.assertEqual((audit["present"], audit["missing"]), (5, [[6, 6]]))
        code, out, err = self.build()
        self.assertEqual(code, 0)
        self.assertIn("strip-0001-0005.jpg", out)
        self.assertIn("Frames: 5", err)

    def test_browser_copy_suffix(self):
        """Q584"""
        for name in ("f_0034 (1).png", "f_0035.png"):
            self.save(name)
        self.assertEqual(scan_montage.frame_token(self.root / "f_0034 (1).png"), "0034")
        audit = json.loads(self.run_tool(scan_montage, self.root, "--audit-only", "--first", 34, "--last", 35)[1])
        self.assertEqual(audit["missing"], [])
        self.assertIn("strip-0034-0035.jpg", self.build()[1])
        self.save("f_0034.png")
        self.assertIn("duplicate frame 34", self.build("--prefix", "b-")[2])

    def test_browser_numbers_separate_pages(self):
        """Q584: a portal can give every page one name."""
        for level, name in enumerate(("image1850.png", "image1850 (1).png", "image1850 (2).png")):
            self.save(name, 40 * level)
        frames = scan_montage.select_frames(self.root, None, None)
        self.assertEqual([scan_montage.frame_number(p) for p in frames], [1, 2, 1850])
        (self.root / "image1850 (9).png").symlink_to(self.root / "gone.png")
        self.assertEqual(len(scan_montage.select_frames(self.root, None, None)), 3)
        self.save("image1850.jpg")
        with self.assertRaisesRegex(ValueError, "duplicate frame 1850: image1850.jpg and image1850.png"):
            scan_montage.select_frames(self.root, None, None)
        (self.root / "image1850.jpg").unlink()
        self.save("image1850 (3).png", 40)  # One page downloaded twice.
        with self.assertRaisesRegex(ValueError, "duplicate frame 1850"):
            scan_montage.select_frames(self.root, None, None)

    def test_numbers_in_parentheses_stay_frames(self):
        """Q584: a batch rename in Windows numbers a series this way."""
        for n in (1, 2, 4):
            self.save(f"Mill 1850 ({n}).png")
        self.assertEqual([scan_montage.frame_number(p) for p in scan_montage.select_frames(self.root, None, None)], [1, 2, 4])
        self.assertEqual(scan_montage.frame_token(Path("scan (7).jpg")), "7")
        self.assertEqual(scan_montage.frame_token(Path("f_0034(1).jpg")), "1")

    def test_sixteen_bit_tones(self):
        """Q583"""
        page = Image.new("I;16", (60, 40), 8000)
        page.paste(Image.new("I;16", (30, 40), 32768), (30, 0))
        for name in ("p1.png", "p2.tif"):
            page.save(self.root / name)
            strip = self.strip(name)
            self.assertEqual((strip.getpixel((5, 5)), strip.getpixel((55, 5))), (31, 128))
        self.save("p3.png", 65535, "I;16")
        self.assertEqual(self.strip("p3.png").getpixel((5, 5)), 255)

    def test_eight_bit_tones_stay(self):
        """Q583"""
        self.save("p1.png", 90)
        self.save("p2.tif", 90, "I")
        self.save("p3.png", (90, 90, 90), "RGB")
        for name in ("p1.png", "p2.tif", "p3.png"):
            self.assertEqual(self.strip(name).getpixel((5, 5)), 90)

    def test_reports_unused_tiff_pages(self):
        """Q417"""
        self.tiff("v1.tif", 50, 120, 200)
        code, _, err = self.build()
        self.assertEqual(code, 0)
        self.assertIn("v1.tif holds 3 pages", err)
        self.assertEqual(err.count("holds"), 1)

    def test_a_damaged_later_page_does_not_stop_the_sheet(self):
        """Q417"""
        self.tiff("v1.tif", 50, 120, 200)
        path = self.root / "v1.tif"
        data = path.read_bytes()
        at = struct.unpack("<I", data[4:8])[0]
        for _ in range(2):  # Follow the page chain to page 3 and empty its directory.
            entries = struct.unpack("<H", data[at:at + 2])[0]
            at = struct.unpack("<I", data[at + 2 + entries * 12:][:4])[0]
        path.write_bytes(data[:at] + b"\0" * 6)
        code, _, err = self.build()
        self.assertEqual(code, 0, err)
        self.assertIn("v1.tif holds 2 pages", err)

    def test_single_page_and_pyramid_tiffs_stay_quiet(self):
        """Q417"""
        self.tiff("v1.tif", 50)
        self.tiff("v2.tif", 50, 50, 50, reduced=True)
        with Image.open(self.root / "v2.tif") as image:
            self.assertEqual(image.n_frames, 3)
        self.assertNotIn("holds", self.build()[2])


@unittest.skipUnless(Image, "Pillow is not installed")
class TestCrops(Images):
    def crop(self, name, sha256=""):
        for table, row in (
            ("artifact-register.csv", dict(artifact_id="A-1", sha256=sha256)),
            ("artifact-region.csv", dict(region_id="X-1", artifact_id="A-1", image_path=name, locator="page 3",
                                         box="0,0,1,1", rotation="", transcription="", language="", reading_status="",
                                         notes="")),
        ):
            with (self.root / table).open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, list(row))
                writer.writeheader()
                writer.writerow(row)
        return self.run_tool(evidence_crop, "--case-dir", self.root, "--replace")

    def test_changed_checksum(self):
        """Q599"""
        self.save("p1.png")
        code, out, err = self.crop("p1.png", "0" * 64)
        self.assertEqual(code, 0)
        self.assertIn("X-1.png", out)
        self.assertIn("Warning: X-1: the scan does not match the sha256 of A-1", err)

    def test_matching_or_blank_checksum(self):
        """Q599"""
        self.save("p1.png")
        digest = hash_artifact.inspect_file(self.root / "p1.png")["sha256"]
        for value in (digest, digest.upper(), ""):
            self.assertNotIn("Warning", self.crop("p1.png", value)[2])

    def test_refuses_multipage_tiff(self):
        """Q600"""
        self.tiff("v.tif", 50, 120, 200)
        code, _, err = self.crop("v.tif")
        self.assertEqual(code, 1)
        self.assertIn("3 pages", err)
        self.assertIn("Export the cited page", err)
        self.assertFalse((self.root / "crops").exists())

    def test_accepts_previews_and_single_pages(self):
        """Q600"""
        self.tiff("one.tif", 50)
        self.tiff("pyramid.tif", 50, 50, reduced=True)
        extra = Image.new("RGB", (30, 20))
        Image.new("RGB", (60, 40)).save(self.root / "phone.jpg", format="MPO", save_all=True, append_images=[extra])
        for name in ("one.tif", "pyramid.tif", "phone.jpg"):
            with self.subTest(name=name):
                self.assertEqual(self.crop(name)[0], 0)


class TestLog(Folder):
    def save(self, image, unit="Mill, vol. 4", case="case"):
        return self.run_tool(scan_log, "--case-dir", self.root / case, "--unit", unit, "--image", image,
                             "--status", "read", "--note", "Private", "--next", "x")

    def test_names_a_new_case_folder(self):
        """Q593"""
        (self.root / "case").mkdir()
        self.assertEqual(self.save("1"), (0, "", ""))
        code, out, err = self.save("2", case="csae")
        self.assertEqual((code, out), (0, ""))
        self.assertIn(f"Created case folder {self.root / 'csae'}", err)
        self.assertEqual(self.save("3", case="csae"), (0, "", ""))

    def test_announces_a_new_label(self):
        """Q592"""
        (self.root / "case").mkdir()
        self.save("031")
        code, _, err = self.save("032", "Mill, vol 4")
        self.assertEqual((code, err.count("\n")), (0, 1))
        self.assertIn("'Mill, vol 4'", err)
        self.assertIn("--list-units", err)
        self.assertEqual(self.save("033", "Mill, vol 4"), (0, "", ""))
        self.assertEqual(len((self.root / "case/scan-log.jsonl").read_text().splitlines()), 3)

    def test_known_labels_stay_quiet(self):
        """Q592: escaped spellings count, and a damaged old line does not stop a save."""
        case = self.root / "case"
        case.mkdir()
        log = case / "scan-log.jsonl"
        row = dict(unit='Łódź "B"', image="1", status="read", note="n", next="x", timestamp="t")
        log.write_text("damaged\n" + json.dumps(row) + "\n", encoding="utf-8")
        code, out, err = self.save("2", 'Łódź "B"')
        self.assertEqual((code, out), (0, ""))
        self.assertIn("Line 1", err)
        self.assertNotIn("New unit", err)
        self.assertEqual(self.save("3", "n")[0], 0)

    def test_counts_images_outside_the_range(self):
        """Q594"""
        for image in ("31", "frame 032", "31"):
            self.save(image)
        args = ("--case-dir", self.root / "case", "--unit", "Mill, vol. 4", "--resume", "--range", "030", "034")
        for extra in ((), ("--summary",)):
            code, out, err = self.run_tool(scan_log, *args, *extra)
            self.assertEqual(code, 0)
            self.assertIn("2 logged images", err)
            self.assertIn("31, frame 032", err)
            self.assertNotIn("Private", err)
        self.assertEqual(json.loads(out)["unlogged"], 5)

    def test_images_inside_the_range_stay_quiet(self):
        """Q594"""
        self.save("031")
        self.save("99", "Other")
        args = ("--case-dir", self.root / "case", "--unit", "Mill, vol. 4", "--resume")
        self.assertEqual(self.run_tool(scan_log, *args, "--range", "030", "034", "--summary")[2], "")
        self.assertEqual(self.run_tool(scan_log, *args)[2], "")


if __name__ == "__main__":
    unittest.main()
