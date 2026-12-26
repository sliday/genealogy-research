"""Check contact sheets, scan logs and crops on fictional files."""
import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import evidence_crop, scan_log, scan_montage

try:
    from PIL import Image
except ImportError:
    Image = None

SCRIPTS = Path(scan_log.__file__).resolve().parent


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

    def console(self, encoding, script, *args):
        run = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True,
                             env={**os.environ, "PYTHONIOENCODING": encoding})
        return run.returncode, run.stdout.decode(encoding), run.stderr.decode(encoding)


class TestAudit(Folder):
    def touch(self, *names, data=b"x"):
        for name in names:
            (self.root / name).write_bytes(data)

    def audit(self, first, last):
        code, out, _ = self.run_tool(scan_montage, self.root, "--audit-only", "--first", first, "--last", last)
        return code, json.loads(out)

    def test_lists_empty_files(self):
        """Q681"""
        self.touch("f1.jpg", "f3.jpg")
        self.touch("f2.jpg", "f9.jpg", "notes.txt", data=b"")
        code, report = self.audit(1, 3)
        self.assertEqual((code, report["present"], report["missing"]), (1, 3, []))
        self.assertEqual(report["empty_files"], ["f2.jpg"])
        self.touch("cover.jpg", data=b"")
        self.assertEqual(self.audit(1, 3)[1]["empty_files"], ["cover.jpg", "f2.jpg"])

    def test_files_with_content_are_not_empty(self):
        """Q681"""
        self.touch("strona 1.jpg", "лист 2.png", "Blatt 3.tif")
        self.assertEqual(self.audit(1, 3)[1]["empty_files"], [])

    def test_reports_numbers_outside_the_range(self):
        """Q680"""
        self.touch(*(f"f{n:03}.png" for n in range(10)))
        code, report = self.audit(1, 10)
        self.assertEqual((code, report["missing"]), (1, [[10, 10]]))
        self.assertEqual(report["outside_range"], {"count": 1, "lowest": 0, "highest": 0})
        code, report = self.audit(3, 6)
        self.assertEqual((code, report["present"]), (0, 4))
        self.assertEqual(report["outside_range"], {"count": 6, "lowest": 0, "highest": 9})

    def test_a_complete_plan_has_nothing_outside(self):
        """Q680"""
        self.touch("strona 1.jpg", "лист 2.png", "Blatt 3.tif", "notes 9.txt", ".f8.jpg")
        code, report = self.audit(1, 3)
        self.assertEqual((code, report["outside_range"]), (0, {"count": 0, "lowest": None, "highest": None}))


@unittest.skipIf(Image is None, "Pillow is not installed")
class TestSheets(Folder):
    def build(self, *names, extra=()):
        for name in names:
            Image.new("L", (60, 40), 90).save(self.root / name)
        return self.run_tool(scan_montage, self.root, "--out", self.root / "out", "--box", "0,0,1,1", *extra)

    def test_refusal_says_how_to_keep_both_sheets(self):
        """Q683"""
        self.assertEqual(self.build("f1.png", "f2.png")[0], 0)
        sheet = self.root / "out/strip-0001-0002.jpg"
        before = sheet.read_bytes()
        code, _, err = self.build()
        self.assertEqual((code, sheet.read_bytes()), (2, before))
        self.assertIn(f"output already exists (overwrite refused): {sheet}", err)
        self.assertIn("--prefix", err)
        self.assertIn("--out", err)
        self.assertEqual(self.build(extra=("--prefix", "test-"))[0], 0)

    def test_spread_refusal_names_only_what_works(self):
        """Q683: --prefix has no effect on a spread."""
        self.build("f1.png", "f2.png", extra=("--spread", "1", "2"))
        code, _, err = self.build(extra=("--spread", "1", "2"))
        self.assertEqual(code, 2)
        self.assertIn("--out", err)
        self.assertNotIn("--prefix", err)

    def test_duplicate_stop_names_the_audit(self):
        """Q679"""
        code, _, err = self.build(*(f"{k}{n}.png" for k in "fg" for n in range(1, 5)))
        self.assertEqual(code, 2)
        self.assertIn("duplicate frame 1: f1.png and g1.png", err)
        self.assertIn("--audit-only --first 1 --last 4", err)
        _, out, _ = self.run_tool(scan_montage, self.root, "--audit-only", "--first", 1, "--last", 4)
        self.assertEqual(list(json.loads(out)["duplicates"]), ["1", "2", "3", "4"])

    def test_duplicate_stop_keeps_the_requested_range(self):
        """Q679"""
        names = [f"{k}{n}.png" for k in "fg" for n in range(1, 5)]
        err = self.build(*names, extra=("--first", "2", "--last", "3"))[2]
        self.assertIn("--audit-only --first 2 --last 3", err)
        err = self.build(extra=("--first", "-5"))[2]
        self.assertIn("--audit-only --first 0 --last 4", err)

    def test_unique_frames_build_quietly(self):
        """Q679"""
        code, _, err = self.build("strona 1.png", "лист 2.png", "Blatt 3.png")
        self.assertEqual(code, 0)
        self.assertNotIn("--audit-only", err)

    def test_prints_cyrillic_paths_on_a_legacy_console(self):
        """Q675"""
        folder = self.root / "лист"
        folder.mkdir()
        Image.new("L", (60, 40), 90).save(self.root / "f1.png")
        for encoding in ("cp1252", "utf-8"):
            code, out, err = self.console(encoding, "scan_montage.py", self.root, "--out", folder, "--box", "0,0,1,1",
                                          "--prefix", encoding)
            self.assertEqual(code, 0, err)
            self.assertIn("лист" if encoding == "utf-8" else "\\u043b\\u0438\\u0441\\u0442", out)


class TestLog(Folder):
    def save(self, image, unit="Mill"):
        return self.run_tool(scan_log, "--case-dir", self.root, "--unit", unit, "--image", image,
                             "--status", "triaged", "--note", "n", "--next", "x")

    def resume(self, *args):
        return self.run_tool(scan_log, "--case-dir", self.root, "--unit", "Mill", "--resume", "--range", *args)

    def test_refuses_a_repeated_option(self):
        """Q676"""
        base = ["--case-dir", self.root, "--unit", "U", "--image", "011", "--status", "triaged", "--note", "a", "--next", "b"]
        for option, value in (("--image", "012"), ("--status", "read"), ("--note", "second"), ("--next", "c"), ("--image", "011")):
            with self.subTest(option=option):
                code, out, err = self.run_tool(scan_log, *base, option, value)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(f"argument {option}:", err)
                self.assertIn("one command per image", err)
                self.assertEqual(list(self.root.iterdir()), [])

    def test_single_options_still_save(self):
        """Q676"""
        for image in ("011", "лист 12", "strona 13"):
            self.assertEqual(self.save(image)[0], 0)
        rows = [json.loads(line) for line in (self.root / "scan-log.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(r["image"], r["status"], r["note"], r["next"]) for r in rows],
                         [(i, "triaged", "n", "x") for i in ("011", "лист 12", "strona 13")])

    def test_frames_before_the_range_get_no_padding_advice(self):
        """Q677"""
        for n in range(1, 9):
            self.save(f"{n:03}")
        for extra in ((), ("--summary",)):
            code, _, err = self.resume("005", "010", *extra)
            self.assertEqual(code, 0)
            self.assertIn("4 logged images fall outside --range.", err)
            self.assertNotIn("padding", err)
            self.assertNotIn("001", err)

    def test_padding_advice_names_only_the_wrong_labels(self):
        """Q677"""
        for image in ("001", "7", "title page", "4"):
            self.save(image)
        err = self.resume("005", "010")[2]
        self.assertIn("4 logged images fall outside --range. Check the labels and zero padding of: 7, title page.", err)
        self.assertEqual(err.count("\n"), 1)

    def test_one_wrong_label(self):
        """Q677"""
        self.save("7")
        self.assertIn("1 logged image falls outside --range. Check the label and zero padding of: 7.",
                      self.resume("005", "010")[2])

    def test_prints_units_on_a_legacy_console(self):
        """Q675: the JSON must stay valid, also for é and characters beyond four hex digits."""
        unit = "ЦДІАК ф. 127, é \U0001f600"
        self.save("1", unit)
        for encoding in ("cp1252", "cp1251", "ascii", "utf-8"):
            with self.subTest(encoding=encoding):
                code, out, err = self.console(encoding, "scan_log.py", "--case-dir", self.root, "--list-units")
                self.assertEqual((code, err), (0, ""))
                self.assertEqual(json.loads(out)["units"][0]["unit"], unit)
                self.assertEqual(unit in out, encoding == "utf-8")
                code, out, err = self.console(encoding, "scan_log.py", "--case-dir", self.root, "--unit",
                                              unit, "--resume")
                self.assertEqual((code, err), (0, ""))
                self.assertEqual(json.loads(out)["last"]["unit"], unit)


@unittest.skipIf(Image is None, "Pillow is not installed")
class TestCrops(Folder):
    def crop(self, *regions, extra=()):
        Image.new("L", (60, 40), 90).save(self.root / "p1.png")
        for table, rows in (
            ("artifact-register.csv", [dict(artifact_id="A-1", sha256="")]),
            ("artifact-region.csv", [dict(region_id=r, artifact_id="A-1", image_path="p1.png", locator="", box="0,0,1,1",
                                          rotation="", transcription="", language="", reading_status="", notes="")
                                     for r in regions]),
        ):
            with (self.root / table).open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
        return self.run_tool(evidence_crop, "--case-dir", self.root, *extra)

    def test_refuses_ids_that_differ_in_case(self):
        """Q689"""
        for extra in ((), ("--replace",), ("--region", "X-0001")):
            code, _, err = self.crop("X-0001", "X-0002", "x-0001", extra=extra)
            self.assertEqual(code, 2)
            self.assertIn("X-0001, x-0001", err)
            self.assertNotIn("X-0002", err)
            self.assertFalse((self.root / "crops").exists())

    def test_equal_ids_keep_one_message(self):
        """Q689"""
        code, _, err = self.crop("X-0001", "X-0001")
        self.assertEqual(code, 2)
        self.assertIn("duplicate IDs: X-0001", err)
        self.assertNotIn("letter case", err)

    def test_different_ids_are_cut(self):
        """Q689"""
        code, out, _ = self.crop("X-0001", "x-0002", "Лист-1", "Łódź-1", "Straße-1", "Strasse-2")
        self.assertEqual((code, out.count(".png")), (0, 6))


if __name__ == "__main__":
    unittest.main()
