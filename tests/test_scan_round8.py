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


class TestFrames(Folder):
    def touch(self, *names):
        for name in names:
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_bytes(name.encode())

    def numbers(self, *names):
        self.touch(*names)
        return [scan_montage.frame_number(self.root / name) for name in names]

    def test_finder_copy_number(self):
        """Q678"""
        self.touch("f_0034 copy 2.png", "copy 5.png", "f_0035.png")
        self.assertEqual(scan_montage.frame_token(self.root / "f_0034 copy 2.png"), "0034")
        report = json.loads(self.run_tool(scan_montage, self.root, "--audit-only", "--first", 34, "--last", 35)[1])
        self.assertEqual((report["present"], report["missing"], report["outside_range"]["highest"]), (2, [], 5))

    def test_finder_copies_beside_the_original(self):
        """Q678"""
        for name in ("f_0034.png", "f_0034 copy.png", "f_0034 copy 2.png", "f_0034 copy 3.png"):
            (self.root / name).write_bytes(b"same")
            self.assertEqual(scan_montage.frame_number(self.root / name), 34)
        self.assertEqual(scan_montage.frame_number(self.root / "f_0034 copy 3.png"), 34)

    def test_numbers_after_the_word_copy(self):
        """Q678: a filmed second copy of a book is a series of its own."""
        self.assertEqual(self.numbers("copy 5.png", "copy_12.png", "photocopy 7.png", "1872copy 8.png", "copy 2 page 9.png"), [5, 12, 7, 8, 9])
        self.touch("Births 1872 copy 1.jpg", "Births 1872 copy 2.jpg", "Births 1872 copy 3.jpg")
        self.assertEqual([scan_montage.frame_number(self.root / f"Births 1872 copy {n}.jpg") for n in (1, 2, 3)], [1, 2, 3])


class TestLog(Folder):
    def test_refuses_two_units(self):
        """Q788"""
        details = ("--image", "001", "--status", "read", "--note", "Act 5", "--next", "002")
        code, _, err = self.run_tool(scan_log, "--case-dir", self.root, "--unit", "Vol 1", "--unit", "Vol 2", *details)
        self.assertEqual((code, (self.root / "scan-log.jsonl").exists()), (2, False))
        self.assertIn("one command per unit", err)
        self.assertEqual(self.run_tool(scan_log, "--case-dir", self.root, "--unit", "Vol 1", *details)[0], 0)
        self.assertEqual(self.run_tool(scan_log, "--case-dir", self.root, "--unit", "Vol 1", "--resume")[0], 0)
        self.assertEqual(self.run_tool(scan_log, "--case-dir", self.root, "--unit", "Vol 1", "--list-units")[0], 2)
        self.assertEqual(self.run_tool(scan_log, "--case-dir", self.root, "--list-units")[0], 0)

    def test_two_images_keep_their_message(self):
        """Q788"""
        err = self.run_tool(scan_log, "--case-dir", self.root, "--unit", "V", "--image", "1", "--image", "2")[2]
        self.assertIn("one command per image", err)


@unittest.skipIf(Image is None, "Pillow is not installed")
class TestSheets(Folder):
    def save(self, *names, size=(60, 40), color=90, mode="L"):
        (self.root / "scans").mkdir(exist_ok=True)
        for name in names:
            path = self.root / "scans" / name
            path.parent.mkdir(exist_ok=True)
            Image.new(mode, size, color).save(path)

    def build(self, *extra):
        (self.root / "scans").mkdir(exist_ok=True)
        return self.run_tool(scan_montage, self.root / "scans", "--out", self.root / "out", "--box", "0,0,1,1", *extra)

    def test_auto_half_names_the_left_pages(self):
        """Q787"""
        self.save("f1.png", "f2.png", size=(900, 600))
        code, _, err = self.build("--half", "auto")
        self.assertEqual(code, 0)
        self.assertIn("2 left pages", err)
        self.assertIn("--half left", err)
        self.assertNotIn("portrait", err)
        self.assertEqual(err.splitlines()[-1], "Frames: 2; sheets: 1")
        self.save("f3.png", size=(600, 900))
        err = self.build("--half", "auto", "--prefix", "b-")[2]
        self.assertIn("2 left pages", err)
        self.assertIn("portrait", err)

    def test_portrait_and_chosen_halves_stay_quiet(self):
        """Q787"""
        self.save("f1.png", size=(600, 900))
        self.assertEqual(self.build("--half", "auto")[2], "Frames: 1; sheets: 1\n")
        self.save("f1.png", size=(1800, 1200))
        for half in ("left", "right", "none"):
            self.assertEqual(self.build("--half", half, "--prefix", half)[2], "Frames: 1; sheets: 1\n")

    def test_step_moves_after_a_gap(self):
        """Q588"""
        self.save(*(f"f{n}.png" for n in (1, 2, 3, 4, 6, 7, 8, 9)))
        code, _, err = self.build("--step", 2)
        self.assertEqual(code, 0)
        self.assertIn("from odd to even frames after 4", err)
        self.assertIn("--first 7", err)
        self.assertEqual(err.splitlines()[-1], "Frames: 4; sheets: 1")
        err = self.build("--step", 3, "--prefix", "c-")[2]
        self.assertIn("after 4", err)
        self.assertNotIn("odd", err)

    def test_every_shift_is_named(self):
        """Q588: a second gap moves the sample back."""
        self.save(*(f"f{n}.png" for n in (1, 2, 4, 5, 6, 8, 9, 10, 11)))
        err = self.build("--step", 2)[2]
        self.assertIn("from odd to even frames after 2", err)
        self.assertIn("from even to odd frames after 6", err)

    def test_the_gap_that_moves_the_sample_is_named(self):
        """Q588"""
        self.assertIn("after 4,", scan_montage.step_shifts([1, 4, 6, 7, 8], 2))
        self.assertIn("--first 7.", scan_montage.step_shifts([1, 4, 6, 7, 8], 2))

    def test_even_steps_stay_quiet(self):
        """Q588"""
        for n, numbers in enumerate(([1, 2, 3, 4, 5], [1, 2, 5, 6, 7], [2, 4, 6, 8, 10], [5, 10, 15, 20, 25], [1, 2, 3, 5], [7])):
            with self.subTest(numbers=numbers):
                folder = self.root / f"s{n}"
                folder.mkdir()
                for number in numbers:
                    Image.new("L", (1200, 800)).save(folder / f"f{number}.png")
                err = self.run_tool(scan_montage, folder, "--out", folder / "o", "--box", "0,0,1,1", "--step", 2)[2]
                self.assertEqual((err.count("\n"), "Sampling" in err), (1, False))

    def test_spread_uses_the_prefix(self):
        """Q591"""
        self.save("f12.png", "f13.png")
        for prefix in ("act1-", "act2-"):
            code, out, _ = self.build("--spread", 12, 13, "--prefix", prefix)
            self.assertEqual((code, Path(out.strip()).name), (0, f"{prefix}0012-0013.jpg"))
        self.assertEqual(Path(self.build("--spread", 12, 13)[1].strip()).name, "spread-0012-0013.jpg")
        self.assertEqual(Path(self.build()[1].strip()).name, "strip-0012-0013.jpg")
        self.assertEqual(self.build("--spread", 12, 13, "--prefix", "../x-")[0], 2)
        self.assertEqual(self.build("--spread", 12, 13, "--prefix", "act1-")[0], 2)

    def test_empty_folder_names_the_subfolder(self):
        """Q682"""
        self.save("vol1/f1.png")
        code, _, err = self.build()
        self.assertEqual(code, 1)
        self.assertIn("no frames found", err)
        self.assertIn(str(self.root / "scans" / "vol1"), err)

    def test_request_beyond_the_last_file(self):
        """Q682"""
        self.save("f1.png", "f2.png", "f4.png", "vol1/f1.png")
        code, _, err = self.build("--first", 10, "--last", 12)
        self.assertEqual(code, 1)
        self.assertIn("1-2, 4", err)
        self.assertNotIn("vol1", err)
        self.assertIn("1-2, 4", self.build("--spread", 1, 14)[2])

    def test_folder_without_usable_files(self):
        """Q682"""
        (self.root / "scans").mkdir()
        err = self.build()[2]
        self.assertIn("no frames found", err)
        self.assertNotIn("Subfolders", err)
        for name in ("a1.pdf", "b2.HEIC", ".hidden"):
            (self.root / "scans" / name).write_bytes(b"x")
        err = self.build()[2]
        self.assertIn("1 .heic, 1 .pdf", err)
        self.save("cover.png")
        self.assertIn("Skipped image without frame number", self.build()[2])

    def test_twelve_bit_tones(self):
        """Q684"""
        path = self.root / "p1.png"
        page = Image.new("I;16", (60, 40), 4000)
        page.paste(Image.new("I;16", (10, 10), 4095))
        page.save(path)

        def tone(at):
            return scan_montage.make_strip(path, (0, 0, 1, 1), "none", 0, 60, 1.0).getpixel(at)

        self.assertEqual((tone((40, 30)), tone((2, 2))), (250, 255))
        for levels, tones in (((8000, 32768), (31, 128)), ((4000, 65535), (15, 255)), ((90, 200), (90, 200)), ((4000, 4096), (15, 16))):
            with self.subTest(levels=levels):
                page = Image.new("I;16", (60, 40), levels[0])
                page.paste(Image.new("I;16", (30, 40), levels[1]), (30, 0))
                page.save(path)
                self.assertEqual((tone((5, 5)), tone((55, 5))), tones)


@unittest.skipIf(Image is None, "Pillow is not installed")
class TestCrops(Folder):
    def case(self, *images, folder="case"):
        case = self.root / folder
        (case / "scans").mkdir(parents=True, exist_ok=True)
        for name, fields, rows in (
            ("artifact-register.csv", ["artifact_id"], [["A-0001"]]),
            ("artifact-region.csv", ["region_id", "artifact_id", "image_path", "box"],
             [[f"X-{n:04d}", "A-0001", image, "0.1,0.1,0.9,0.5"] for n, image in enumerate(images, 1)]),
        ):
            with (case / name).open("w", newline="", encoding="utf-8") as handle:
                csv.writer(handle).writerows([fields, *rows])
        return case

    def crop(self, case):
        return self.run_tool(evidence_crop, "--case-dir", case)

    def test_reports_saved_crops_on_a_legacy_console(self):
        """Q774"""
        case = self.case("scans/p1.png", "scans/p2.png", folder="Сямья")
        Image.new("L", (100, 80), 90).save(case / "scans/p1.png")
        for encoding, code, summary in (("cp1252", 1, "Crops: 1; failed: 1"),):
            run = subprocess.run([sys.executable, str(SCRIPTS / "evidence_crop.py"), "--case-dir", str(case)],
                                 capture_output=True, env={**os.environ, "PYTHONIOENCODING": encoding})
            self.assertEqual(run.returncode, code)
            self.assertIn(summary, run.stderr.decode(encoding))
            self.assertIn("\\u0421\\u044f", run.stdout.decode(encoding))
            self.assertNotIn("charmap", run.stderr.decode(encoding))
        run = subprocess.run([sys.executable, str(SCRIPTS / "evidence_crop.py"), "--case-dir", str(case), "--region", "X-0001",
                              "--replace"], capture_output=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assertEqual((run.returncode, run.stdout.decode("utf-8").strip()), (0, str(case / "crops/X-0001.png")))

    def test_one_crop_on_a_legacy_console_exits_zero(self):
        """Q774"""
        case = self.case("scans/p1.png", folder="Сямья")
        Image.new("L", (100, 80), 90).save(case / "scans/p1.png")
        run = subprocess.run([sys.executable, str(SCRIPTS / "evidence_crop.py"), "--case-dir", str(case)],
                             capture_output=True, env={**os.environ, "PYTHONIOENCODING": "cp1252"})
        self.assertEqual(run.returncode, 0)
        self.assertIn(b"Crops: 1; failed: 0", run.stderr)

    def test_names_a_missing_scan(self):
        """Q688"""
        case = self.case("scans/p4.png", "", "scans")
        code, _, err = self.crop(case)
        self.assertEqual(code, 1)
        lines = err.splitlines()
        self.assertIn("scans/p4.png", lines[0])
        self.assertIn(f"Folder searched: {case / 'scans'}", lines[0])
        self.assertIn("X-0002: image_path is blank", lines[1])
        self.assertIn("X-0003", lines[2])

    def test_explains_files_that_do_not_open(self):
        """Q782"""
        case = self.case("scans/p2.pdf", "scans/h3.heic", "scans/cut.jpg", "scans/web.png", "scans/ok.jpg", "scans/renamed.jpg")
        scans = case / "scans"
        (scans / "p2.pdf").write_bytes(b"%PDF-1.4 fictional")
        (scans / "h3.heic").write_bytes(b"\0\0\0\x18ftypheic fictional")
        Image.effect_noise((200, 200), 50).save(scans / "ok.jpg")
        data = (scans / "ok.jpg").read_bytes()
        (scans / "cut.jpg").write_bytes(data[:len(data) // 2])
        (scans / "web.png").write_text("<html>Sign in</html>")
        (scans / "renamed.jpg").write_bytes(b"%PDF-1.4 fictional")
        code, out, err = self.crop(case)
        self.assertEqual((code, len(out.splitlines())), (1, 1))
        for line, name, advice in zip(err.splitlines(), ("p2.pdf", "h3.heic", "cut.jpg", "web.png", "renamed.jpg"),
                                      ("Export the cited page", "Save it as", "Download", "Download", "Export the cited page")):
            with self.subTest(name=name):
                self.assertIn(f"scans/{name}", line)
                self.assertIn(advice, line)

    def test_twelve_bit_crop(self):
        """Q684"""
        case = self.case("scans/p1.png")
        Image.new("I;16", (100, 80), 4000).save(case / "scans/p1.png")
        self.assertEqual(self.crop(case)[0], 0)
        with Image.open(case / "crops/X-0001.png") as crop:
            self.assertEqual(crop.getpixel((5, 5)), (250, 250, 250))


if __name__ == "__main__":
    unittest.main()
