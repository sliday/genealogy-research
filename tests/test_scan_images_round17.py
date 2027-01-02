"""Check tiles, spreads, frame numbers, broken scans and the region register on fictional scans."""
import io
import json
import re
import time
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

from scripts import evidence_audit, evidence_crop, scan_montage
from tests.test_scan_tools_round13 import Folder, Image


@unittest.skipUnless(Image, "Pillow is not installed")
class TestTiles(Folder):
    def scan(self, name, size, **options):
        """Save a scan whose red grows to the right and whose green grows downward, so that a color tells a place."""
        down = Image.linear_gradient("L")
        page = Image.merge("RGB", [down.rotate(90).resize(size), down.resize(size), Image.new("L", size, 90)])
        path = self.root / "s" / name
        path.parent.mkdir(exist_ok=True)
        page.save(path, **options)
        return page

    def tiles(self, *args, out="t"):
        """Run --tiles and return the exit code, the box of each new file by name, and the notes."""
        code, text, err = self.run_tool(scan_montage, self.root / "s", "--out", self.root / out, *args)
        rows = [line.split("\t") for line in text.splitlines()]
        return code, {Path(name).name: tuple(float(v) for v in box.split(",")) for name, box in rows}, err

    def assert_shows(self, name, page, box, out="t"):
        """Compare a tile with its box on the upright page."""
        with Image.open(self.root / out / name) as tile:
            region = [round(v * side) for v, side in zip(box, page.size * 2)]
            self.assertEqual(tile.size, (region[2] - region[0], region[3] - region[1]), name)
            colors = tile.convert("RGB")
            for x, y in ((5, 5), (tile.width - 6, 5), (5, tile.height - 6), (tile.width - 6, tile.height - 6)):
                expected = page.getpixel((region[0] + x, region[1] + y))
                for found, wanted in zip(colors.getpixel((x, y)), expected):
                    self.assertAlmostEqual(found, wanted, delta=4, msg=f"{name} at {x},{y}")

    def test_wide_spread_gives_four_overlapping_tiles(self):
        """Q1614"""
        page = self.scan("f_0012.jpg", (6000, 4000))
        code, boxes, err = self.tiles("--tiles", "2x2")
        self.assertEqual(code, 0, err)
        self.assertEqual(list(boxes), ["tile-0012-r1c1.jpg", "tile-0012-r1c2.jpg", "tile-0012-r2c1.jpg", "tile-0012-r2c2.jpg"])
        self.assertEqual(sorted(p.name for p in (self.root / "t").iterdir()), sorted(boxes))
        for name, box in boxes.items():
            self.assert_shows(name, page, box)
        first, right, below, last = boxes.values()
        self.assertEqual((first[:2], last[2:]), ((0, 0), (1, 1)))
        for low, high, side in ((first[2], right[0], first[2]), (first[3], below[1], first[3])):
            self.assertAlmostEqual((low - high) / side, 0.08, places=3)
        # A tile of 3125 pixels still shrinks. The named grid must fit.
        self.assertIn("3125 x 2083 pixels", err)
        self.assertIn("--tiles 4x3", err)
        self.assertIn("Frames: 1; tiles: 4", err)
        code, boxes, err = self.tiles("--tiles", "4x3", "--prefix", "close-")
        self.assertEqual((code, len(boxes)), (0, 12))
        self.assertNotIn("run again", err)
        for name in boxes:
            with Image.open(self.root / "t" / name) as tile:
                self.assertLessEqual(max(tile.size), 1600)

    def test_small_scan_needs_no_tiles(self):
        """Q1614"""
        for number, size in ((1, (1200, 900)), (2, (900, 1600)), (3, (1601, 900)), (4, (3000, 2000))):
            self.scan(f"f_{number:04d}.jpg", size)
        code, boxes, err = self.tiles("--tiles", "2x2")
        self.assertEqual((code, len(boxes)), (0, 16))
        self.assertEqual(err.count("Open the whole image"), 1)
        self.assertIn("frames 1-2", err)
        self.assertNotIn("run again", err)
        with Image.open(self.root / "t" / "tile-0001-r1c1.jpg") as tile:
            self.assertEqual(tile.size, (625, 469))
        # A small part of a large scan fits in one piece, but the whole image does not.
        code, boxes, err = self.tiles("--tiles", "2x1", "--box", "0,0,0.4,0.4", "--first", "4", out="part")
        self.assertEqual((code, len(boxes)), (0, 2))
        self.assertIn("--tiles 1x1", err)
        self.assertNotIn("Open the whole image", err)
        code, boxes, err = self.tiles("--tiles", "1x1", "--box", "0,0,0.4,0.4", "--first", "4", out="one")
        self.assertEqual(boxes, {"tile-0004-r1c1.jpg": (0, 0, 0.4, 0.4)})
        self.assertNotIn("pixels", err)

    def test_advised_commands_work(self):
        """Q1614: a very long scan needs more columns than one run accepts."""
        cases = (((80000, 20), "2x1", (), 1), ((20, 80000), "1x2", (), 1), ((80000, 20), "1x1", ("--half", "left"), 1), ((80000, 20), "1x2", (), 0),
                 ((160000, 20), "4x1", ("--box", "0.1,0.5,1,1"), 1), ((160000, 20), "50x1", ("--half", "right"), 1), ((400000, 20), "50x1", (), 1),
                 ((73600, 20), "2x1", (), 1), ((6000, 4000), "2x2", ("--rotate", "90"), 1), ((3000, 900), "2x1", ("--half", "right"), 1))
        for number, (size, grid, extra, made) in enumerate(cases):
            with self.subTest(size=size, grid=grid, extra=extra):
                scan = self.root / f"s{number}" / "f_0001.png"
                scan.parent.mkdir()
                Image.new("L", size, 200).save(scan)

                def run(out, grid, options):
                    code, text, err = self.run_tool(scan_montage, scan.parent, "--out", self.root / out, "--tiles", grid, *options)
                    return code, [tuple(map(float, line.split("\t")[1].split(","))) for line in text.splitlines()], err

                code, planned, err = run(f"a{number}", grid, extra)
                self.assertEqual(code, 0 if made else 2)
                advice = next(line for line in err.splitlines() if "--tiles" in line)
                grids = re.findall(r"--tiles (\S+?)[.,:]?(?:\s|$)", advice)
                self.assertEqual(len(grids), 1, advice)
                boxes = re.findall(r"--box ([0-9.e,-]+[0-9])", advice)
                self.assertEqual(bool(boxes), max(size) > 73664 and "--half" not in extra or max(size) > 150000, advice)
                keep = [part for part in extra if not boxes or part not in ("--box", "0.1,0.5,1,1")]
                shown = []
                for part, box in enumerate(boxes or [None]):
                    code, places, err = run(f"b{number}-{part}", grids[0], [*keep, *(("--box", box) if box else ())])
                    self.assertEqual(code, 0, err)
                    self.assertNotIn("Large tiles", err)
                    shown += places
                for name in (p for p in self.root.glob(f"b{number}-*/*.jpg")):
                    with Image.open(name) as tile:
                        self.assertLessEqual(max(tile.size), 1600)
                # The parts overlap and leave nothing out.
                along = 0 if size[0] > size[1] and "--rotate" not in extra else 1
                spans = sorted((box[along], box[along + 2]) for box in shown)
                for (_, end), (start, _) in zip(spans, spans[1:]):
                    self.assertLessEqual(start, end)
                if planned:
                    self.assertAlmostEqual(spans[0][0], min(box[along] for box in planned), places=4)
                    self.assertAlmostEqual(spans[-1][1], max(box[along + 2] for box in planned), places=4)

    def test_box_fits_the_whole_upright_page(self):
        """Q1614"""
        stored = self.scan("f_0007.png", (1201, 1700))
        for rotate in (0, 90, -90, 180):
            page = stored.rotate(rotate, expand=True)
            for half in ("none", "left", "right", "auto"):
                with self.subTest(rotate=rotate, half=half):
                    out = f"o{rotate}{half}"
                    code, boxes, err = self.tiles("--tiles", "2x3", "--rotate", rotate, "--half", half, "--box", "0.1,0.2,0.9,1", out=out)
                    self.assertEqual((code, len(boxes)), (0, 6), err)
                    for name, box in boxes.items():
                        self.assert_shows(name, page, box, out)
                    side = {"left": (0.05, 0.45), "right": (0.55, 0.95)}.get("right" if half == "auto" and rotate % 180 else half, (0.1, 0.9))
                    self.assertAlmostEqual(min(b[0] for b in boxes.values()), side[0], places=2)
                    self.assertAlmostEqual(max(b[2] for b in boxes.values()), side[1], places=2)
                    self.assertEqual(f"Enter {rotate} as rotation" in err, rotate != 0)
                    self.assertNotIn("Box on the whole page for artifact-region.csv, for the", err)

    def test_printed_box_cuts_the_same_region(self):
        """Q1614"""
        exif = Image.Exif()
        exif[0x0112] = 6
        self.scan("f_0001.jpg", (1500, 1000), exif=exif, quality=95, comment=b"fictional remark")
        _, boxes, _ = self.tiles("--tiles", "2x2", "--rotate", "90")
        name, box = list(boxes.items())[3]
        self.write("artifact-register.csv", "artifact_id\nA-0001\n")
        self.write("artifact-region.csv", "region_id,artifact_id,image_path,box,rotation\n"
                   f'X-0001,A-0001,s/f_0001.jpg,"{",".join(map(str, box))}",90\n')
        code, _, err = self.run_tool(evidence_crop, "--case-dir", self.root, "--margin", "0")
        self.assertEqual(code, 0, err)
        with Image.open(self.root / "crops" / "X-0001.png") as crop, Image.open(self.root / "t" / name) as tile:
            for one, other in zip(crop.size, tile.size):
                self.assertAlmostEqual(one, other, delta=2)
            self.assertNotIn("comment", tile.info)
            self.assertFalse(tile.getexif())
            for place in ((9, 9), (tile.width - 9, tile.height - 9)):
                for found, wanted in zip(tile.getpixel(place), crop.getpixel(place)):
                    self.assertAlmostEqual(found, wanted, delta=4)

    def test_first_last_and_step(self):
        """Q1614"""
        for number in range(1, 8):
            self.scan(f"f_{number:04d}.jpg", (200, 100))
        code, boxes, err = self.tiles("--tiles", "3x1", "--first", "2", "--last", "6", "--step", "2")
        self.assertEqual(code, 0)
        self.assertEqual(list(boxes), [f"tile-{n:04d}-r1c{c}.jpg" for n in (2, 4, 6) for c in (1, 2, 3)])
        self.assertIn("Frames: 3; tiles: 9", err)

    def test_modes_of_a_scan(self):
        """Q1614"""
        for number, (mode, shade, ending) in enumerate((("1", 1, "png"), ("L", 200, "png"), ("P", 3, "png"), ("RGBA", (200, 10, 10, 255), "png"),
                                                        ("LA", (200, 255), "png"), ("CMYK", (0, 200, 200, 0), "jpg"), ("I;16", 40000, "tif")), 1):
            path = self.root / "s" / f"f_{number:04d}.{ending}"
            path.parent.mkdir(exist_ok=True)
            Image.new(mode, (80, 60), shade).save(path)
        code, boxes, err = self.tiles("--tiles", "2x1")
        self.assertEqual((code, len(boxes)), (0, 14), err)
        with Image.open(self.root / "t" / "tile-0004-r1c1.jpg") as tile:
            red, green, _ = tile.getpixel((5, 5))
            self.assertGreater(red - green, 150)
        with Image.open(self.root / "t" / "tile-0007-r1c1.jpg") as tile:
            self.assertAlmostEqual(tile.getpixel((5, 5)), 156, delta=2)

    def test_senseless_requests_stop(self):
        """Q1614"""
        self.scan("f_0001.jpg", (200, 100))
        self.scan("f_0002.jpg", (200, 100))
        for args, word in ((("--spread", "1", "2", "--box", "0,0,1,1"), "--spread"), (("--right-box", "0,0,1,1"), "--right-box"),
                           (("--width", "1000"), "--width"), (("--per-sheet", "12"), "--per-sheet"), (("--audit-only", "--first", "1", "--last", "2"), "--audit-only"),
                           (("--prefix", "a/b"), "--prefix"), (("--step", "0"), "--step")):
            with self.subTest(args):
                code, boxes, err = self.tiles("--tiles", "2x2", *args)
                self.assertEqual((code, boxes), (2, {}))
                self.assertIn(word, err)
                self.assertEqual(err.count("\n"), 1)
        code, _, err = self.tiles("--tiles", "1x1")
        self.assertEqual(code, 2)
        self.assertIn("whole page", err)
        code, _, err = self.run_tool(scan_montage, self.root / "s", "--tiles", "2x2")
        self.assertEqual((code, err.count("\n")), (2, 1))
        self.assertIn("--out", err)
        self.assertFalse(list((self.root / "t").glob("*")) if (self.root / "t").exists() else [])
        for value in ("2", "0x2", "2x0", "51x1", "2x2x2", "2,2", "-1x2", "axb", "", "9" * 5000 + "x1"):
            with self.subTest(value[:9]), self.assertRaises(SystemExit):
                self.tiles(f"--tiles={value}")
        for value in ("2X1", "2\u00d71"):
            self.assertEqual(len(self.tiles("--tiles", value, out=f"o{ord(value[1])}")[1]), 4)

    def test_failure_keeps_whole_frames_only(self):
        """Q1614"""
        self.scan("f_0001.jpg", (200, 100))
        self.scan("f_0002.jpg", (200, 100))
        self.write("s/f_0003.jpg", (self.root / "s" / "f_0002.jpg").read_bytes()[:700])
        code, boxes, err = self.tiles("--tiles", "2x1")
        self.assertEqual((code, len(boxes)), (2, 4))
        self.assertIn("resume with --first 3", err)
        self.assertEqual(sorted(p.name for p in (self.root / "t").iterdir()), sorted(boxes))
        code, boxes, err = self.tiles("--tiles", "2x1", "--last", "2")
        self.assertEqual((code, boxes), (2, {}))
        self.assertIn("overwrite refused", err)
        self.assertIn("--prefix", err)
        # A full disk halfway through a frame must not block the next run.
        save, calls = Image.Image.save, []

        def full_disk(image, *args, **options):
            calls.append(1)
            if len(calls) == 4:
                raise OSError(28, "No space left on device")
            return save(image, *args, **options)

        with mock.patch.object(Image.Image, "save", full_disk):
            code, boxes, err = self.tiles("--tiles", "2x1", "--last", "2", out="full")
        self.assertEqual((code, len(boxes)), (2, 2))
        self.assertIn("resume with --first 2", err)
        self.assertEqual(self.tiles("--tiles", "2x1", "--first", "2", "--last", "2", out="full")[0], 0)

    def test_sheets_stay(self):
        """Q1614"""
        self.scan("f_0001.jpg", (400, 200))
        code, out, err = self.run_tool(scan_montage, self.root / "s", "--out", self.root / "t", "--box", "0,0,0.5,0.5", "--half", "right")
        self.assertEqual((code, out), (0, f"{self.root / 't' / 'strip-0001-0001.jpg'}\n"))
        self.assertIn("for the right half: 0.5,0,0.75,0.5.", err)
        self.assertIn("Frames: 1; sheets: 1", err)
        self.assertNotIn("tile", err)
        with Image.open(self.root / "t" / "strip-0001-0001.jpg") as sheet:
            self.assertEqual((sheet.mode, sheet.size), ("L", (1070, 1004)))
        code, _, err = self.run_tool(scan_montage, self.root / "s", "--out", self.root / "t")
        self.assertEqual((code, err), (2, "Error: --out and --box are required to build images.\n"))
        code, _, err = self.run_tool(scan_montage, self.root / "s", "--out", self.root / "t", "--box", "0,0,1,1", "--width", "49")
        self.assertEqual((code, err), (2, "Error: --per-sheet >= 1, --width >= 50, and --step >= 1 required\n"))


@unittest.skipUnless(Image, "Pillow is not installed")
class TestSpread(Folder):
    def spread(self, left, right, *args, pages=(12, 13), **options):
        for number, size in zip(pages, (left, right)):
            path = self.root / "s" / f"f_{number:04d}.jpg"
            path.parent.mkdir(exist_ok=True)
            Image.new("L", size, 200).save(path, **options)
        self.runs = getattr(self, "runs", 0) + 1
        code, out, err = self.run_tool(scan_montage, self.root / "s", "--out", self.root / f"o{self.runs}", "--box", "0,0.4,1,0.6", "--spread", *pages, *args)
        self.assertEqual((code, out.count("\n")), (0, 1), err)
        return err

    def test_two_open_books(self):
        """Q1064"""
        err = self.spread((900, 600), (900, 600))
        self.assertEqual(err.count("\n"), 1)
        for part in ("f_0012.jpg", "f_0013.jpg", "may already show two facing pages", "--first 12 --last 12"):
            self.assertIn(part, err)
        for left, right in (((600, 900), (600, 900)), ((900, 600), (600, 900)), ((600, 900), (900, 600)), ((700, 700), (700, 700)), ((700, 600), (700, 600))):
            with self.subTest(left=left, right=right):
                self.assertEqual(self.spread(left, right), "")
        self.assertEqual(self.spread((900, 600), (900, 600), "--rotate", "90"), "")
        self.assertIn("two facing pages", self.spread((600, 900), (600, 900), "--rotate", "-90"))
        # A camera can store an upright page on its side.
        exif = Image.Exif()
        exif[0x0112] = 6
        self.assertEqual(self.spread((900, 600), (900, 600), exif=exif), "")


class TestScreenshotNames(Folder):
    def token(self, name):
        return scan_montage.frame_token(self.root / name)

    def test_spanish_nordic_and_hungarian_names(self):
        """Q1368"""
        for name in ("Captura de pantalla 2026-07-12 a las 10.17.50.png", "Captura de Pantalla 2026-07-12 a la(s) 2.17.50\u202fp.\u00a0m..png",
                     "Captura de pantalla 2026-07-12 a la 1.17.50.png", "Captura de pantalla 2026-07-12 a les 10.17.50.png",
                     "Skärmavbild 2026-07-12 kl. 10.15.42.png", "Skærmbillede 2026-07-12 kl. 10.15.42.png", "Skjermbilde 2026-07-12 kl. 10.15.42 (2).png",
                     "Näyttökuva 2026-07-12 kello 10.15.42.png", "Näyttökuva 2026-07-12 klo 10.15.42.png", "Képernyőfotó 2026-07-12 - 10.15.42.png",
                     "Capture d’écran 2026-07-12 a\u0300 10.15.42.png", "Captura de Tela 2026-07-12 a\u0300s 10.15.42.png", "Captura de Tela 2026-07-12 às 10.15.42.png"):
            with self.subTest(name):
                self.assertIsNone(self.token(name))
                self.assertIn("Add a frame number", scan_montage.screenshot_advice([name]))
        self.write("Skärmavbild 2026-07-12 kl. 10.15.42.png", b"\x89PNG\r\n\x1a\n" + b"\0" * 20)
        code, out, err = self.run_tool(scan_montage, self.root, "--audit-only", "--first", 42, "--last", 42)
        self.assertEqual((code, len(json.loads(out)["unnumbered"])), (1, 1))
        self.assertIn("The time in a screenshot name is no frame number", err)

    def test_other_names_keep_their_number(self):
        """Q1368"""
        for name, token in (("0007 Captura de pantalla 2026-07-12 a las 10.17.50.png", "0007"), ("Skärmavbild 2026-07-12 kl. 10.15.42 f_0012.png", "0012"),
                            ("2026-07-12 akt nr 14.03.22.jpg", "22"), ("2026-07-12 a las 31.jpg", "31"), ("księga 1879-07-12 kl. 10.15.42.jpg", "42"),
                            ("Mølle 2026-07-12 - 0031.jpg", "0031"), ("metryki 2026-07-12 fol. 10.15.jpg", "15"), ("Метрика 2026-07-12 л. 31.jpg", "31"),
                            ("Taufbuch 2026-07-12 - 3.png", "3"), ("f_0031.jpg", "0031"),
                            # These sort by date and time, as a photo does.
                            ("Screenshot from 2026-07-12 10-18-33.png", "20260712101833"), ("Zrzut ekranu z 2026-07-12 10-18-33.png", "20260712101833"),
                            ("Screenshot 2026-07-12 101530.png", "20260712101530"), ("2026-07-12 10.15.30.jpg", "20260712101530")):
            with self.subTest(name):
                self.assertEqual(self.token(name), token)
                if token not in {"0007", "0012"}:
                    self.assertEqual(scan_montage.screenshot_advice([name]), "")
        start = time.process_time()
        for unit in ("2026-07-12 a las 10.17.5 ", "2026-07-12 " + "a\u0300" * 9, "2026-07-12 - ", "a"):
            scan_montage.SCREENSHOT_TIME.sub(" ", (unit * 30000)[:300000])
        self.assertLess(time.process_time() - start, 5)


@unittest.skipUnless(Image, "Pillow is not installed")
class TestRegionRegister(Folder):
    HEADER = "region_id,artifact_id,image_path,box\n"

    def crop(self, *args, folder="case"):
        return self.run_tool(evidence_crop, "--case-dir", self.root / folder, *args)

    def test_missing_register_names_the_command(self):
        """Q983"""
        self.write("case/artifact-register.csv", "artifact_id\nA-0001\n")
        code, _, err = self.crop()
        self.assertEqual((code, err.count("\n")), (2, 1))
        for part in ("artifact-region.csv", "evidence_audit.py", "--init", "keeps your other files", str(self.root / "case")):
            self.assertIn(part, err)
        self.assertNotIn("Errno", err)
        self.assertEqual(self.run_tool(evidence_audit, "--case-dir", self.root / "case", "--init")[0], 0)
        self.assertEqual((self.root / "case/artifact-register.csv").read_text(), "artifact_id\nA-0001\n")
        self.assertEqual(self.crop()[0], 0)
        # A fault in the other register stays visible beside it.
        self.write("two/artifact-register.csv", "artifact_id\nA-0001\nA-0001\n")
        err = self.crop(folder="two")[2]
        self.assertIn("duplicate IDs: A-0001", err)
        self.assertIn("--init", err)

    def test_wrong_folder_is_no_new_case(self):
        """Q983"""
        code, _, err = self.crop(folder="caes")
        self.assertEqual((code, err), (2, f"Error: case directory not found: {self.root / 'caes'}\n"))
        self.write("mill/claims-register.csv", "claim_id\n")
        code, _, err = self.crop(folder=".")
        self.assertEqual(code, 2)
        self.assertIn("The registers stand in mill.", err)

    def test_register_without_regions(self):
        """Q983"""
        self.write("case/artifact-register.csv", "artifact_id\nA-0001\n")
        for text in (self.HEADER, self.HEADER + ",,,\n"):
            self.write("case/artifact-region.csv", text)
            code, out, err = self.crop()
            self.assertEqual((code, out, err.count("\n")), (0, "", 1))
            self.assertIn("Crops: 0; failed: 0. artifact-region.csv has no regions", err)
            self.assertNotIn("Open each crop", err)
            code, _, err = self.crop("--region", "X-0001")
            self.assertEqual(code, 2)
            self.assertIn("unknown region: X-0001. artifact-region.csv has no regions", err)
        self.write("case/artifact-region.csv", self.HEADER + 'X-0001,A-0001,p.png,"0,0,1,1"\n')
        Image.new("L", (40, 30), 200).save(self.root / "case" / "p.png")
        self.assertEqual(self.crop("--region", "X-9")[2], "Error: unknown region: X-9\n")
        code, _, err = self.crop()
        self.assertEqual((code, err), (0, "Crops: 1; failed: 0. Open each crop and its page view before use.\n"))


@unittest.skipUnless(Image, "Pillow is not installed")
class TestNumberPlace(Folder):
    PLACE = ("--number-regex", "f_([0-9]+)_")

    def frames(self, *names):
        for name in names:
            path = self.root / "s" / name
            path.parent.mkdir(exist_ok=True)
            Image.new("L", (200, 100), 200).save(path)

    def montage(self, *args, out="o"):
        code, text, err = self.run_tool(scan_montage, self.root / "s", "--out", self.root / out, *args)
        return code, [Path(line.split("\t")[0]).name for line in text.splitlines()], err

    def audit(self, *args):
        code, out, err = self.run_tool(scan_montage, self.root / "s", "--audit-only", *args)
        return code, json.loads(out), err

    def test_number_before_the_resolution(self):
        """Q585"""
        self.frames("f_0036_300dpi.jpg", "f_0037_300dpi.jpg", "f_0039_300dpi.jpg")
        box = ("--box", "0,0,1,1")
        code, names, err = self.montage(*box, *self.PLACE)
        self.assertEqual((code, names), (0, ["strip-0036-0039.jpg"]), err)
        self.assertIn("Missing in range: 38. For the full list, run --audit-only --first 36 --last 39 with the same --number-regex.", err)
        self.assertEqual(self.montage("--tiles", "2x1", "--first", "37", "--last", "37", *self.PLACE)[1], ["tile-0037-r1c1.jpg", "tile-0037-r1c2.jpg"])
        self.assertEqual(self.montage("--spread", "36", "37", *box, *self.PLACE)[1], ["spread-0036-0037.jpg"])
        code, report, err = self.audit("--first", "36", "--last", "39", *self.PLACE)
        self.assertEqual((code, report["present"], report["missing"], report["unnumbered"], err), (1, 3, [[38, 38]], [], ""))
        # The pattern counts for one run only, also after an error.
        self.assertEqual(self.montage(*box, *self.PLACE)[0], 2)
        self.assertEqual(scan_montage.frame_token(Path("f_0036_300dpi.jpg")), "300")
        code, _, err = self.montage(*box, out="n")
        self.assertEqual(code, 2)
        self.assertIn("duplicate frame 300", err)
        self.assertIn("--number-regex", err)

    def test_name_without_a_number_there_is_unnumbered(self):
        """Q585"""
        others = ["0040.jpg", "Screenshot 2026-07-12 at 10.15.42.jpg", "f_12a_300dpi.jpg", "f__300dpi.jpg", "x_0041_300dpi.jpg"]
        self.frames("f_0036_300dpi.jpg", *others)
        for pattern in ("^f_([^_]*)_", "^f_([0-9]+)?_"):
            with self.subTest(pattern):
                code, report, err = self.audit("--first", "36", "--last", "41", "--number-regex", pattern)
                self.assertEqual((code, report["present"]), (1, 1))
                self.assertEqual(sorted(report["unnumbered"]), sorted(others))
                self.assertEqual(err.count("\n"), 1)
                self.assertIn("--number-regex finds no number in", err)
                self.assertIn("and 2 more", err)
        code, names, err = self.montage("--box", "0,0,1,1", *self.PLACE)
        self.assertEqual((code, names), (0, ["strip-0036-0036.jpg"]))
        self.assertEqual(err.count("Skipped image without frame number"), 5)
        code, names, err = self.montage("--box", "0,0,1,1", "--number-regex", "page([0-9]+)", out="n")
        self.assertEqual((code, names), (1, []))
        self.assertIn("--number-regex finds no number in any image name here", err)
        self.assertNotIn("Add one to each name", err)

    def test_pattern_needs_one_group(self):
        """Q585"""
        self.frames("f_0036_300dpi.jpg", "f_0036_600dpi.jpg")
        for pattern, reason in (("f_[0-9]+", "one group"), ("(f)_([0-9]+)", "one group"), ("", "one group"), ("(?:f)_[0-9]+", "one group"),
                                ("f_([0-9]+", "not a regular expression"), ("f_([0-9]{99999999999})", "not a regular expression")):
            err = io.StringIO()
            with self.subTest(pattern), redirect_stderr(err), self.assertRaises(SystemExit) as stop:
                scan_montage.main([str(self.root / "s"), "--audit-only", "--first", "1", "--last", "2", "--number-regex", pattern])
            self.assertEqual(stop.exception.code, 2)
            self.assertIn(reason, err.getvalue())
        for pattern in ("(?:f|g)_([0-9]+)_", "f_(?P<frame>[0-9]+)_", r"_(\d+)_\d+dpi$"):
            code, report, _ = self.audit("--first", "36", "--last", "36", "--number-regex", pattern)
            self.assertEqual((code, list(report["duplicates"])), (1, ["36"]))
        err = self.montage("--box", "0,0,1,1", *self.PLACE)[2]
        self.assertIn("duplicate frame 36", err)
        self.assertIn("--audit-only --first 36 --last 36 with the same --number-regex.", err)

    def test_copies_get_no_advice_on_the_place(self):
        """Q585"""
        for number, names in enumerate((("f_0034.jpg", "f_0034.png"), ("f_0034.jpg", "g_0034.jpg"), ("f_0034.jpg", "f_0034 copy.jpg"), ("akt_36_300.jpg", "akt_37_300.jpg"))):
            with self.subTest(names):
                for old in (self.root / "s").glob("*"):
                    old.unlink()
                self.frames(*names)
                err = self.montage("--box", "0,0,1,1", out=f"c{number}")[2]
                self.assertIn("duplicate frame", err)
                self.assertEqual("--number-regex" in err, number == 3)


@unittest.skipUnless(Image, "Pillow is not installed")
class TestBrokenPng(Folder):
    def test_broken_chunk_stops_with_advice(self):
        """A chunk with a wrong name makes Pillow raise SyntaxError."""
        good = self.write("s/f_0001.png", b"")
        Image.effect_noise((900, 700), 50).save(good)
        data = bytearray(good.read_bytes())
        at = data.index(b"IDAT", data.index(b"IDAT") + 4)
        data[at:at + 4] = b"\0\1\2\3"
        self.write("s/f_0002.png", bytes(data))
        self.write("s/f_0003.png", bytes(data[:9000]))
        box = ("--box", "0,0,1,1")
        for args in ((*box, "--per-sheet", "1"), (*box, "--last", "2")):  # Q2162: the good scan gets its sheet
            with self.subTest(args):
                code, _, err = self.run_tool(scan_montage, self.root / "s", "--out", self.root / f"good{args[-1]}{args[-2]}", *args)
                self.assertEqual(code, 1)
                self.assertIn("0002 (a broken image)", err)
        for number, args, first in ((2, ("--tiles", "2x1"), 2), (3, (*box, "--first", "3"), 3)):
            with self.subTest(args):
                code, _, err = self.run_tool(scan_montage, self.root / "s", "--out", self.root / f"o{len(args)}{first}{args[0]}", *args)
                self.assertEqual(code, 2)
                self.assertIn(f"f_000{number}.png). Download or copy that scan again and resume with --first {first}\n", err)
        for number in (2, 3):
            code, _, err = self.run_tool(scan_montage, self.root / "s", "--out", self.root / "sp", *box, "--spread", 1, number)
            self.assertEqual(code, 2)
            self.assertIn(f"f_000{number}.png). Download or copy that scan again, then run the command again.", err)
        self.assertFalse(list((self.root / "sp").iterdir()))


if __name__ == "__main__":
    unittest.main()
