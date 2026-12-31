"""Check frame audits, sheets, scan logs and crop notes on fictional files."""
import csv
import hashlib
import io
import json
import sys
import tempfile
import unicodedata
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from scripts import evidence_crop, scan_log, scan_montage

try:
    from PIL import Image, ImageDraw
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
            try:
                code = tool.main([str(a) for a in args])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()


class TestAudit(Folder):
    def audit(self, first, last):
        code, out, err = self.run_tool(scan_montage, self.root, "--audit-only", "--first", first, "--last", last)
        return code, json.loads(out), err

    def write(self, data, *names):
        for name in names:
            (self.root / name).write_bytes(data)

    def test_counts_unsupported_files(self):
        """Q209"""
        self.write(b"x", "f1.jpg", "f2.HEIC", "f3.jpg", "notes.txt", "README", ".DS_Store", "Thumbs.db")
        code, report, _ = self.audit(1, 3)
        self.assertEqual(report["unsupported_files"], {".heic": 1, ".txt": 1, "without extension": 1})
        self.assertEqual((code, report["present"], report["missing"]), (1, 2, [[2, 2]]))

    def test_unsupported_files_alone_do_not_fail_the_audit(self):
        """Q209"""
        self.write(b"x", "f1.jpg", "f1.xml")
        code, report, _ = self.audit(1, 1)
        self.assertEqual((code, report["unsupported_files"]), (0, {".xml": 1}))
        (self.root / "f1.xml").unlink()
        self.assertEqual(self.audit(1, 1)[1]["unsupported_files"], {})

    def test_lists_web_pages_saved_as_scans(self):
        """Q872"""
        self.write(b"\xff\xd8\xff\xe0 scan", "f_1.jpg", "f_3.jpg")
        self.write(b"<!DOCTYPE html><html><body>Please sign in", "f_2.jpg")
        self.write(b"", "f_4.jpg")
        self.write(b"\n<!-- x -->\n<HTML lang='pl'>Zaloguj", "cover.png")
        code, report, _ = self.audit(1, 4)
        self.assertEqual((code, report["web_pages"], report["empty_files"]), (1, ["cover.png", "f_2.jpg"], ["f_4.jpg"]))
        self.assertEqual(report["present"], 4)

    def test_a_web_page_alone_fails_the_audit(self):
        """Q872"""
        self.write(b"\xff\xd8\xff", "f_1.jpg")
        self.write(b"<html>Bitte anmelden", "f_2.jpg", "f_9.jpg")
        code, report, _ = self.audit(1, 2)
        self.assertEqual((code, report["web_pages"], report["missing"]), (1, ["f_2.jpg"], []))

    def test_real_scans_are_no_web_pages(self):
        """Q872"""
        self.write(b"\xff\xd8\xff\xe1\x00\x25 <x:xmpmeta> <html> in the metadata\xff\xda\xff\xd9", "f_1.jpg")
        self.write(b"\x89PNG\r\n\x1a\n<html>", "f_2.png")
        self.write(b"II*\x00", "f_3.tif")
        self.write(b"RIFF0000WEBP", "f_4.webp")
        self.write(b"\0\0\0\x0cjP  \r\n\x87\n", "f_5.jp2")
        self.write(b"x", "f_6.jpg")
        code, report, err = self.audit(1, 6)
        self.assertEqual((code, report["web_pages"], err), (0, [], ""))

    def test_unreadable_file_keeps_the_audit(self):
        """Q872"""
        self.write(b"x", "f_1.jpg", "f_2.jpg")
        opened = Path.open

        def refuse(path, *args, **kwargs):
            if path.name == "f_1.jpg":
                raise PermissionError(13, "Permission denied")
            return opened(path, *args, **kwargs)

        with mock.patch.object(Path, "open", refuse):
            code, report, err = self.audit(1, 2)
        self.assertEqual((code, report["present"], report["web_pages"]), (0, 2, []))
        self.assertIn("f_1.jpg", err)

    def test_box_help_names_the_chosen_half(self):
        """Q871"""
        text = " ".join(self.run_tool(scan_montage, "--help")[1].split())
        self.assertIn("With --half, measure the box on the chosen half", text)
        self.assertIn("0.6,0.1,0.9,0.3 of the whole spread is 0.2,0.1,0.8,0.3 with --half right", text)


@unittest.skipIf(Image is None, "Pillow is not installed")
class TestSheets(Folder):
    def setUp(self):
        super().setUp()
        (self.root / "scans").mkdir()

    def build(self, *extra):
        return self.run_tool(scan_montage, self.root / "scans", "--out", self.root / "out", "--box", "0,0,1,1", *extra)

    def strip(self, image, half, rotate, box=(0, 0, 1, 1)):
        path = self.root / "f1.png"
        image.save(path)
        return scan_montage.make_strip(path, box, half, rotate, image.width, 1.0)

    def test_sheet_names_unread_scans(self):
        """Q209"""
        for name in ("f1.png", "f3.png"):
            Image.new("L", (60, 40), 200).save(self.root / "scans" / name)
        (self.root / "scans/f2.HEIC").write_bytes(b"x")
        code, _, err = self.build()
        self.assertEqual(code, 0)
        self.assertIn("Missing in range: 2.", err)
        self.assertIn("1 .heic", err)
        self.assertEqual(err.splitlines()[-1], "Frames: 2; sheets: 1")
        err = self.run_tool(scan_montage, self.root / "scans", "--out", self.root / "pair", "--box", "0,0,1,1",
                            "--spread", 1, 2)[2]
        self.assertIn("Frame numbers present: 1, 3.", err)
        self.assertIn("1 .heic", err)

    def test_sheet_ignores_converted_and_other_files(self):
        """Q209"""
        for name in ("f1.png", "f2.png"):
            Image.new("L", (1200, 800), 200).save(self.root / "scans" / name)
        for name in ("f2.HEIC", "f1.xml", "f3.txt", "notes.md", "scan-log.jsonl", "f7.heic", ".f3.heic"):
            (self.root / "scans" / name).write_bytes(b"x")
        self.assertEqual(self.build("--first", 1, "--last", 2)[2], "Frames: 2; sheets: 1\n")

    def test_transparent_scan_gets_white_paper(self):
        """Q781"""
        clear = Image.new("RGBA", (300, 200), (0, 0, 0, 0))
        ImageDraw.Draw(clear).rectangle((100, 80, 200, 120), fill=(0, 0, 0, 255))
        palette = Image.new("P", (300, 200), 0)
        palette.putpalette([0, 0, 0, 0, 0, 0])
        palette.paste(1, (100, 80, 201, 121))
        palette.info["transparency"] = 0
        for image in (clear, clear.convert("LA"), palette):
            with self.subTest(mode=image.mode):
                strip = self.strip(image, "none", 0)
                self.assertEqual((strip.getpixel((5, 5)), strip.getpixel((150, 100))), (255, 0))

    def test_opaque_scans_keep_their_pixels(self):
        """Q781"""
        plain = Image.effect_noise((90, 60), 80).convert("RGB")
        plain.putpixel((3, 3), (0, 0, 0))
        alpha = plain.convert("RGBA")
        for image in (plain, alpha, plain.convert("L"), plain.convert("LA"), plain.convert("P")):
            with self.subTest(mode=image.mode):
                self.assertEqual(self.strip(image, "none", 0).tobytes(), image.convert("L").tobytes())
        # An export that marks each pixel as clear still holds the scan.
        alpha.putalpha(0)
        self.assertEqual(self.strip(alpha, "none", 0).tobytes(), plain.convert("L").tobytes())

    def bands(self):
        image = Image.new("L", (800, 400))
        for i, gray in enumerate((40, 90, 140, 190)):
            image.paste(gray, (200 * i, 0, 200 * i + 200, 400))
        return image

    def test_sideways_portrait_page_stays_whole(self):
        """Q789"""
        page = Image.new("L", (400, 600), 40)
        page.paste(190, (0, 300, 400, 600))
        for rotate in (90, -90):
            strip = self.strip(page.rotate(-rotate, expand=True), "auto", rotate)
            self.assertEqual(strip.info["frame_side"], "full")
            self.assertEqual((strip.getpixel((300, 10)), strip.getpixel((300, strip.height - 10))), (40, 190))

    def test_half_of_a_turned_spread(self):
        """Q789"""
        spread = self.bands()
        for rotate in (90, -90, 180):
            for half, shown, label in (("left", (40, 90), "left"), ("right", (140, 190), "right"), ("auto", (140, 190), "right")):
                with self.subTest(rotate=rotate, half=half):
                    strip = self.strip(spread.rotate(-rotate, expand=True), half, rotate)
                    self.assertEqual((strip.getpixel((5, 5)), strip.getpixel((strip.width - 5, 5))), shown)
                    self.assertEqual(strip.info["frame_side"], label)

    def test_upright_halves_stay_the_same(self):
        """Q789, Q871"""
        strip = self.strip(self.bands(), "auto", 0)
        self.assertEqual((strip.getpixel((5, 5)), strip.getpixel((795, 5)), strip.info["frame_side"]), (140, 190, "right"))
        strip = self.strip(self.bands(), "right", 0, (0.5, 0, 1, 1))
        self.assertEqual(strip.getextrema(), (190, 190))
        self.assertEqual(self.strip(self.bands(), "none", 90).info["frame_side"], "full")


class TestLog(Folder):
    def save(self, image, unit, status="read"):
        return self.run_tool(scan_log, "--case-dir", self.root, "--unit", unit, "--image", image,
                             "--status", status, "--note", "private note", "--next", "x")

    def resume(self, unit, *extra):
        return self.run_tool(scan_log, "--case-dir", self.root, "--unit", unit, "--resume", *extra)

    def units(self):
        units = json.loads(self.run_tool(scan_log, "--case-dir", self.root, "--list-units")[1])["units"]
        return [{key: value for key, value in unit.items() if key != "last_entry"} for unit in units]

    def test_mistyped_unit_gets_the_closest_label(self):
        """Q419"""
        self.save("1", "Kraków, vol. 1")
        self.save("1", "Lwów, vol. 7")
        code, out, err = self.resume("Krakow 1")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("No entries for Krakow 1 in", err)
        self.assertIn("'Kraków, vol. 1'", err)
        self.assertIn("--list-units", err)
        self.assertNotIn("Lwów", err)
        self.assertNotIn("private note", err)

    def test_unlike_unit_gets_no_label(self):
        """Q419"""
        self.save("1", "Kraków, vol. 1")
        code, _, err = self.resume("Одесса, метрика")
        self.assertEqual(code, 1)
        self.assertIn("--list-units", err)
        self.assertNotIn("Kraków", err)
        self.assertEqual(self.resume("Kraków, vol. 1")[::2], (0, ""))
        (self.root / "scan-log.jsonl").write_bytes(b"")
        self.assertNotIn("--list-units", self.resume("Kraków, vol. 1")[2])

    def test_blank_case_folder(self):
        """Q776"""
        with mock.patch.object(scan_log, "append_image") as append:
            for blank in ("", "  "):
                code, _, err = self.run_tool(scan_log, "--case-dir", blank, "--unit", "Mill", "--image", "1",
                                             "--status", "read", "--note", "x", "--next", "2")
                self.assertEqual(code, 2)
                self.assertIn("blank", err)
                self.assertIn("path", err)
            append.assert_not_called()

    def test_dot_case_folder(self):
        """Q776"""
        with mock.patch.object(scan_log, "SKILL_ROOT", self.root / "skill"), \
                mock.patch.object(scan_log, "append_image") as append:
            code = self.run_tool(scan_log, "--case-dir", ".", "--unit", "Mill", "--image", "1",
                                 "--status", "read", "--note", "x", "--next", "2")[0]
        self.assertEqual((code, append.call_args[0][0]), (0, Path.cwd().resolve() / "scan-log.jsonl"))

    def test_blank_case_folder_for_crops(self):
        """Q776"""
        for blank in ("", "  "):
            code, _, err = self.run_tool(evidence_crop, "--case-dir", blank)
            self.assertEqual(code, 2)
            self.assertIn("blank", err)
            self.assertIn("path", err)

    def test_composed_and_decomposed_unit_is_one(self):
        """Q798"""
        nfc = "Kraków, vol. 1"
        nfd = unicodedata.normalize("NFD", nfc)
        self.assertNotEqual(nfc, nfd)
        self.save("strona ó1", nfc, "partial")
        self.assertNotIn("New unit", self.save("2", nfd)[2])
        self.save(unicodedata.normalize("NFD", "strona ó1"), nfd)
        self.assertEqual(self.units(), [{"unit": nfc, "read": 2, "pending": 0}])
        for label in (nfc, nfd):
            code, out, _ = self.resume(label)
            self.assertEqual((code, json.loads(out)["pending"]), (0, {}))
        self.assertEqual(json.loads(out)["last"]["unit"], nfd)
        self.assertIn(json.dumps(nfd, ensure_ascii=False), (self.root / "scan-log.jsonl").read_text(encoding="utf-8"))

    def test_different_spellings_stay_apart(self):
        """Q798"""
        for unit in ("Kraków", "Krakow", "Йорк", "Иорк", "Köln"):
            self.save("1", unit)
        self.assertEqual(len(self.units()), 5)
        self.assertIn("New unit", self.save("1", "Koln")[2])


@unittest.skipIf(Image is None, "Pillow is not installed")
class TestCrops(Folder):
    def crop(self, *, link="album", digest="", notes="", image=None, path="act7.png"):
        target = self.root / path.replace("\\", "/")
        target.parent.mkdir(exist_ok=True)
        (image or Image.new("RGB", (100, 80), "white")).save(target)
        for name, row in (
            ("artifact-register.csv", {"artifact_id": "A-0001", "source_url_or_path": link, "archival_reference": link,
                                       "sha256": digest, "access_notes": notes}),
            ("artifact-region.csv", {**dict.fromkeys(evidence_crop.OPTIONAL_COLUMNS["artifact-region.csv"], ""),
                                     "region_id": "X-0001", "artifact_id": "A-0001", "image_path": path,
                                     "box": "0.1,0.1,0.9,0.9"}),
        ):
            with (self.root / name).open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, row)
                writer.writeheader()
                writer.writerow(row)
        code, _, err = self.run_tool(evidence_crop, "--case-dir", self.root, "--replace")
        self.assertEqual(code, 0, err)
        return json.loads((self.root / "crops/X-0001.json").read_text(encoding="utf-8")), err

    def test_hash_of_an_imported_lead(self):
        """Q773"""
        lead = self.root / "sources/manual/47.json"
        lead.parent.mkdir(parents=True)
        lead.write_bytes(b"{}")
        digest = hashlib.sha256(b"{}").hexdigest()
        for notes in ("import=1; snapshot=sources/manual/47.json", "snapshot=sources/manual/47.json; seen 2020"):
            note, err = self.crop(digest=digest, notes=notes)
            self.assertIsNone(note["matches_artifact_sha256"])
            self.assertNotIn("Warning", err)

    def test_windows_paths(self):
        """A register written on Windows names the scan and the search record with backslashes"""
        (self.root / "sources").mkdir()
        (self.root / "sources/47.json").write_bytes(b"{}")
        note, err = self.crop(path="scans\\act7.png", digest=hashlib.sha256(b"{}").hexdigest(), notes="snapshot=sources\\47.json")
        self.assertIsNone(note["matches_artifact_sha256"])
        self.assertNotIn("Warning", err)

    def test_placeholder_hash(self):
        """Q773"""
        for text in ("unknown", "n/a", "see note", "нет", ""):
            note, err = self.crop(digest=text)
            self.assertIsNone(note["matches_artifact_sha256"])
            self.assertNotIn("Warning", err)

    def test_changed_scan_still_warns(self):
        """Q773"""
        lead = self.root / "lead.json"
        lead.write_bytes(b"{}")
        # Python before 3.11 refuses a register with a NUL sign.
        nul = ("snapshot=act7.png\0",) if sys.version_info >= (3, 11) else ()
        for notes in ("", "snapshot=lead.json", "snapshot=gone.json", *nul):
            note, err = self.crop(digest="a" * 64, notes=notes)
            self.assertIs(note["matches_artifact_sha256"], False)
            self.assertIn("does not match", err)
        digest = hashlib.sha256((self.root / "act7.png").read_bytes()).hexdigest()
        self.assertIs(self.crop(digest=digest.upper(), notes="snapshot=lead.json")[0]["matches_artifact_sha256"], True)

    def test_transparent_crop(self):
        """Q781"""
        scan = Image.new("RGBA", (300, 200), (0, 0, 0, 0))
        ImageDraw.Draw(scan).rectangle((100, 80, 200, 120), fill=(0, 0, 0, 255))
        self.crop(image=scan)
        with Image.open(self.root / "crops/X-0001.png") as crop:
            self.assertEqual((crop.mode, crop.getpixel((5, 5))), ("RGB", (255, 255, 255)))
            self.assertEqual(crop.getpixel((crop.width // 2, crop.height // 2)), (0, 0, 0))
        self.crop(image=Image.new("RGBA", (300, 200), (10, 20, 30, 255)))
        with Image.open(self.root / "crops/X-0001.png") as crop:
            self.assertEqual(crop.getextrema(), ((10, 10), (20, 20), (30, 30)))

    def test_hides_login_values(self):
        """Q791"""
        link = "https://ex.org/s?id=4&token=abc123"
        note = self.crop(link=link)[0]
        self.assertEqual(note["source_url_or_path"], "https://ex.org/s?id=4&token=[hidden]")
        self.assertNotIn("abc123", json.dumps(note))
        self.assertIn(link, (self.root / "artifact-register.csv").read_text(encoding="utf-8"))

    def test_keeps_ordinary_sources(self):
        """Q791"""
        for link in ("https://ex.org/view?id=4&page=12", "https://ex.org/unit/123?image=7#s=2", "scans/Kraków 1850.png",
                     "ДАОО, ф. 37, оп. 3, д. 12", "Kirchenbuch Köln; Band 2", "AP Kraków 29/331, s. 7", ""):
            self.assertEqual(self.crop(link=link)[0]["source_url_or_path"], link)
