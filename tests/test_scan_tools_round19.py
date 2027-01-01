"""Check the size notes for contact sheets and proof images on fictional scans."""
import unittest

from scripts import evidence_crop, scan_montage
from tests.test_scan_tools_round13 import Folder, Image

ARTIFACTS = "artifact_id,artifact_type,title,source_url_or_path,sha256\n"
REGIONS = "region_id,artifact_id,claim_ids,image_path,locator,box,rotation,label,reading,translation,reader,notes\n"


class Scans(Folder):
    def scan(self, name, size):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("L", size, 200).save(path)


@unittest.skipUnless(Image, "Pillow is not installed")
class TestSmallCrop(Scans):
    def crop(self, *regions, options=()):
        """Cut (region, scan, box) rows. Return the exit code and the messages."""
        self.write("case/artifact-register.csv", ARTIFACTS + "A-0001,image,Baptisms,,\n")
        self.write("case/artifact-region.csv", REGIONS + "".join(
            f'{region},A-0001,,{scan},act 3,"{box}",0,,,,,\n' for region, scan, box in regions))
        code, _, err = self.run_tool(evidence_crop, "--case-dir", self.root / "case", *options)
        return code, err

    def size(self, region):
        with Image.open(self.root / "case/crops" / f"{region}.png") as crop:
            return crop.size

    def test_crop_of_a_thumbnail_warns(self):
        """Q1847"""
        self.scan("case/t.png", (300, 200))
        self.scan("case/full.png", (6000, 4000))
        code, err = self.crop(("X-0001", "t.png", "0.1,0.1,0.3,0.14"), ("X-0002", "full.png", "0.1,0.1,0.3,0.14"))
        self.assertEqual((code, self.size("X-0001")), (0, (78, 21)))
        self.assertIn("X-0001 (78 x 21 pixels)", err)
        self.assertIn("300 x 200 pixels", err)
        self.assertIn("save the full-size scan", err)
        self.assertNotIn("X-0002", err)
        self.assertTrue(self.size("X-0002")[0] > 1000)

    def test_regions_of_one_thumbnail_share_one_warning(self):
        """Q1847"""
        self.scan("case/t.png", (300, 200))
        self.scan("case/u.png", (200, 300))
        code, err = self.crop(*((f"X-{n:04d}", "t.png", "0.1,0.1,0.3,0.14") for n in range(1, 26)), ("X-0099", "u.png", "0,0,0.5,0.1"))
        self.assertEqual((code, err.count("Warning:"), err.count("(78 x 21 pixels)")), (0, 2, 25), err)
        self.assertIn("200 x 300 pixels", err)

    def test_readable_crops_stay_quiet(self):
        """Q1847: a full-size page, a saved snippet of one entry or line, and a small card shown whole need no warning."""
        for name, size in (("page", (1700, 2400)), ("phone", (1200, 1600)), ("snippet", (900, 220)), ("card", (800, 500)), ("line", (900, 35))):
            self.scan(f"case/{name}.png", size)
        code, err = self.crop(("X-0001", "page.png", "0.1,0.1,0.9,0.12"), ("X-0002", "phone.png", "0.1,0.1,0.9,0.2"),
                              ("X-0003", "snippet.png", "0.05,0.05,0.95,0.95"), ("X-0004", "card.png", "0,0,1,1"), ("X-0005", "line.png", "0,0,1,1"))
        self.assertEqual((code, err.count("Warning")), (0, 0), err)

    def test_low_crop_of_a_large_scan_asks_for_a_wider_box(self):
        """Q1847: a full-size scan is no thumbnail."""
        self.scan("case/page.png", (3000, 4000))
        code, err = self.crop(("X-0001", "page.png", "0.1,0.1,0.9,0.105"), options=("--margin", "0"))
        self.assertEqual(code, 0)
        self.assertIn("X-0001 (2400 x 20 pixels)", err)
        self.assertIn("Widen the box", err)
        self.assertNotIn("full-size", err)


    def test_whole_page_marks_no_entry(self):
        """Q1848"""
        self.scan("case/page.png", (1200, 1600))
        code, err = self.crop(("X-0001", "page.png", "0,0,1,1"), ("X-0002", "page.png", "0,0,1,0.2"), ("X-0003", "page.png", "0.01,0.01,0.99,0.99"),
                              ("X-0004", "page.png", "0,0,0.5,1"), ("X-0005", "page.png", "0,0,1,0.9"))
        self.assertEqual((code, self.size("X-0001")), (0, (1200, 1600)))
        self.assertIn("Warning: X-0001, X-0003: the box covers the whole page", err)
        self.assertIn("other families", err)
        self.assertEqual(err.count("Warning"), 1, err)

    def test_whole_page_beside_a_thumbnail(self):
        """Q1848: each fault keeps its own warning. A small scan shown whole can be a saved entry."""
        self.scan("case/page.png", (1200, 1600))
        self.scan("case/t.png", (300, 200))
        code, err = self.crop(("X-0001", "page.png", "0,0,1,1"), ("X-0002", "t.png", "0.1,0.1,0.3,0.14"), ("X-0003", "t.png", "0,0,1,1"))
        self.assertEqual((code, err.count("Warning")), (0, 2), err)
        self.assertNotIn("X-0003", err)


@unittest.skipUnless(Image, "Pillow is not installed")
class TestShrunkStrips(Scans):
    def sheet(self, *options, box="0,0,1,0.1", out="o"):
        code, _, err = self.run_tool(scan_montage, self.root / "s", "--out", self.root / out, "--box", box, *options)
        self.assertEqual(code, 0, err)
        return err

    def test_wide_scans_name_the_shrinkage_and_a_width(self):
        """Q1846"""
        for number in (1, 2):
            self.scan(f"s/f_{number:03d}.png", (6000, 4000))
        err = self.sheet()
        self.assertIn("6 times smaller", err)
        self.assertIn("--width 2000 or a narrower --box", err)
        self.assertEqual(err.count("times smaller"), 1)
        self.assertNotIn("times smaller", self.sheet("--width", "2000", "--prefix", "wide-"))
        self.assertNotIn("times smaller", self.sheet("--prefix", "narrow-", box="0.2,0,0.7,0.1"))
        self.assertNotIn("times smaller", self.sheet("--prefix", "half-", "--half", "right"))
        self.assertNotIn("times smaller", self.sheet("--prefix", "tile-", "--tiles", "2x2"))

    def test_only_the_shrunk_frames_are_named(self):
        """Q1846"""
        for number, wide in ((1, 1200), (2, 3000), (3, 4500), (4, 4000)):
            self.scan(f"s/f_{number:03d}.png", (wide, 900))
        err = self.sheet()
        self.assertIn("up to 4.5 times smaller", err)
        self.assertIn("frames 3-4", err)
        self.assertIn("--width 1500", err)

    def test_named_width_silences_the_note(self):
        """Q1846"""
        self.scan("s/f_001.png", (3010, 900))
        err = self.sheet()
        self.assertIn("--width 1100", err)
        self.assertNotIn("times smaller", self.sheet("--width", "1100", "--prefix", "b-"))

    def test_facing_pages_get_the_same_note(self):
        """Q1846"""
        for number, wide in ((1, 5000), (2, 5000)):
            self.scan(f"s/f_{number:03d}.png", (wide, 6000))
        self.assertIn("5 times smaller", self.sheet("--spread", "1", "2"))
        self.assertNotIn("times smaller", self.sheet("--spread", "1", "2", "--width", "1700", out="p"))

    def test_thumbnails_are_named(self):
        """Q1845"""
        for number in range(1, 5):
            self.scan(f"s/f_{number:03d}.png", (300, 200))
        err = self.sheet(box="0,0,1,0.25")
        self.assertIn("Small scans, at most 1000 pixels on the long side: frames 1-4.", err)
        self.assertIn("download the full size", err)
        self.assertEqual(err.count("Small scans"), 1)
        self.assertEqual(self.sheet("--spread", "1", "2", out="p").count("Small scans"), 1)

    def test_only_the_thumbnails_are_named(self):
        """Q1845: a narrow column of a full-size page is enlarged too, and that is no thumbnail."""
        for number, size in ((1, (6000, 4000)), (2, (300, 200)), (3, (2400, 3200))):
            self.scan(f"s/f_{number:03d}.png", size)
        err = self.sheet()
        self.assertIn("frame 2.", err)
        self.assertIn("on the scans in frames 1, so", err)
        self.assertNotIn("Small scans", self.sheet("--first", "3", "--prefix", "b-", box="0.1,0,0.2,0.5"))
        self.scan("s/f_004.png", (800, 500))  # A card at a readable size.
        self.assertNotIn("Small scans", self.sheet("--first", "4", "--prefix", "c-"))

    def test_half_of_a_small_spread_is_named(self):
        """Q1845: each half of a preview is enlarged more than twice. A large spread and a column of it are not."""
        self.scan("s/f_001.png", (900, 600))
        self.scan("s/f_002.png", (6000, 4000))
        for half in ("auto", "left", "right"):
            self.assertIn("long side: frame 1.", self.sheet("--half", half, "--prefix", half))
            self.assertNotIn("Small scans", self.sheet("--first", "2", "--half", half, "--prefix", half + "-b-", box="0.1,0,0.2,0.5"))
        self.assertNotIn("Small scans", self.sheet("--prefix", "whole-"))


if __name__ == "__main__":
    unittest.main()
