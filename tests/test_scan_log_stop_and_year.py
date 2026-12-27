"""A user's report: a long page search went on past its odds, and the image-to-year guess slipped."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "scan_log.py"
UNIT = "Fonte Boa, baptisms"


class ScanLogCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.case = Path(folder.name) / "case"

    def run_log(self, *args, unit=UNIT):
        return subprocess.run([sys.executable, str(SCRIPT), "--case-dir", str(self.case), "--unit", unit, *args],
                              capture_output=True, text=True)

    def save(self, image, *extra, status="read", unit=UNIT):
        done = self.run_log("--image", str(image), "--status", status, "--note", "No match on this page.",
                            "--next", "next image", *extra, unit=unit)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stderr

    def resume(self, *extra):
        done = self.run_log("--resume", *extra)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)


class TestStopPoint(ScanLogCase):
    def test_reached_limit_names_the_next_step_after_a_restart(self):
        self.save(1, "--stop-after", "3", "--then", "Send the archive request.")
        self.assertNotIn("Stop point", self.save(2))
        self.assertNotIn("Stop point", self.save(2))
        text = self.save(3, status="partial")
        self.assertIn("Stop point reached", text)
        self.assertIn("Send the archive request.", text)
        self.assertIn("Stop point reached", self.save(4))
        expected = {"after": 3, "logged": 4, "reached": True, "then": "Send the archive request."}
        self.assertEqual(self.resume()["stop_point"], expected)
        self.assertEqual(self.resume("--range", "1", "9", "--summary")["stop_point"], expected)

    def test_a_new_limit_replaces_the_old_one_and_other_units_stay_quiet(self):
        self.save(1, "--stop-after", "1", "--then", "Write to the archive.")
        self.assertNotIn("Stop point", self.save(1, unit="Another book"))
        self.assertNotIn("Stop point", self.save(2, "--stop-after", "5", "--then", "Try the civil copy."))
        self.assertEqual(self.resume()["stop_point"],
                         {"after": 5, "logged": 2, "reached": False, "then": "Try the civil copy."})

    def test_no_stop_point_changes_nothing(self):
        self.save(1)
        self.assertEqual(self.save(2), "")
        self.assertEqual(set(self.resume()), {"last", "pending"})
        self.assertEqual(set(self.resume()["last"]), {"timestamp", "unit", "image", "status", "note", "next"})

    def test_limit_and_next_step_belong_together(self):
        base = ("--image", "1", "--status", "read", "--note", "a", "--next", "b")
        for extra in (("--stop-after", "3"), ("--then", "x"), ("--stop-after", "0", "--then", "x")):
            with self.subTest(extra=extra):
                self.assertEqual(self.run_log(*base, *extra).returncode, 2)
        self.assertFalse(self.case.exists())


class TestFindYear(ScanLogCase):
    def dated(self, *pairs):
        for image, year in pairs:
            self.save(image, "--year", str(year))

    def find(self, year, *extra):
        return self.resume("--find-year", str(year), *extra)["find_year"]

    def test_uses_the_nearest_dated_images(self):
        self.dated((131, 1774), (40, 1758), (100, 1770))
        inside = self.find(1767)
        self.assertEqual((inside["image"], inside["from"]), ("85", {"40": 1758, "100": 1770}))
        self.assertFalse(inside["beyond_dated_images"])
        after = self.find(1780)
        self.assertEqual((after["image"], after["from"]), ("178", {"100": 1770, "131": 1774}))
        self.assertTrue(after["beyond_dated_images"])
        self.assertEqual(self.find(1770)["image"], "100")
        self.assertEqual(self.find(1700)["image"], "1")

    def test_several_images_of_one_year_and_zero_padding(self):
        self.dated(("010", 1801), ("011", 1801), ("019", 1801), ("020", 1803))
        self.assertEqual(self.find(1802)["image"], "020")
        self.assertEqual(self.find(1801)["image"], "010")

    def test_a_corrected_year_replaces_the_first_reading(self):
        self.dated((40, 1758), (100, 1767), (100, 1770))
        self.save(100)
        self.assertEqual(self.find(1764)["image"], "70")

    def test_backward_years_give_no_estimate(self):
        self.dated((40, 1758), (100, 1777), (131, 1774), (200, 1780))
        found = self.find(1770)
        self.assertIsNone(found["image"])
        self.assertEqual(found["out_of_order"], [{"100": 1777, "131": 1774}])
        self.assertEqual(self.find(1776, "--range", "131", "200")["image"], "154")

    def test_first_image_zero_and_impossible_years(self):
        self.dated((0, 1758), (60, 1770))
        self.assertEqual(self.find(1758)["image"], "0")
        for year in ("58", "9" * 30):
            self.assertEqual(self.run_log("--resume", "--find-year", year).returncode, 2)

    def test_too_few_dates_and_wrong_use(self):
        self.dated((40, 1758))
        done = self.run_log("--resume", "--find-year", "1770")
        self.assertEqual(done.returncode, 1)
        self.assertIn("two images", done.stderr)
        self.assertEqual(self.run_log("--find-year", "1770").returncode, 2)
        self.assertEqual(self.run_log("--resume", "--year", "1770").returncode, 2)


if __name__ == "__main__":
    unittest.main()
