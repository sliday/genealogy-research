"""Check marked regions, events and places with synthetic scans and names."""
import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import evidence_audit as audit, evidence_crop as crops

try:
    from PIL import Image
except ImportError:
    Image = None


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.case = Path(folder.name) / "case"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(audit.init_case(self.case), 0)
        self.write("person-register.csv", dict(person_id="P-1"))
        self.write("artifact-register.csv",
                   dict(artifact_id="A-1", independence_group="book", directness="direct", originality="original",
                        provenance_level="verified", archival_reference="Book 1", status="verified"),
                   dict(artifact_id="A-2", independence_group="book", status="verified"))
        self.write("claims-register.csv", dict(claim_id="C-1", artifact_ids="A-1", status="Possible"))
        self.region = dict(region_id="X-1", artifact_id="A-1", claim_ids="C-1", image_path="sources/page.png",
                           locator="p. 4, act 2", box="0.5,0.5,0.75,1", reading="Lina", reader="AB")
        (self.case / "sources/page.png").write_bytes(b"scan")

    def write(self, name, *rows):
        with (self.case / name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=audit.REGISTER_SCHEMAS[name])
            writer.writeheader()
            writer.writerows(rows)

    def check(self):
        result = audit.audit_case(self.case)
        return result["errors"], result["warnings"]


class TestAudit(Case):
    def test_older_case_without_new_registers_still_passes(self):
        for name in audit.OPTIONAL_COLUMNS:
            (self.case / name).unlink()
        self.assertEqual(self.check(), ([], []))

    def test_valid_rows_pass_and_count(self):
        self.write("artifact-region.csv", self.region)
        self.write("place-register.csv", dict(place_id="L-1", name_as_written="Mill", latitude="51.5",
                                              longitude="-0.1", precision="parish", source="Gazetteer p. 3"))
        self.write("event-register.csv", dict(event_id="E-1", person_ids="P-1", event_type="baptism",
                                              date_as_written="May 1850", date_sorted="1850-05", place_id="L-1",
                                              claim_ids="C-1", artifact_ids="A-1", status="Probable"))
        self.assertEqual(self.check(), ([], []))
        counts = audit.audit_case(self.case)["counts"]
        self.assertEqual([counts[k] for k in ("regions", "events", "places")], [1, 1, 1])

    def test_region_errors(self):
        for change, message in (
            (dict(box="0.5,0,1.1,1"), "inside the image"), (dict(box="0.5,0,0.5,1"), "inside the image"),
            (dict(box="nan,0,1,1"), "inside the image"), (dict(box="0,0,1"), "four numbers"),
            (dict(box=""), "four numbers"), (dict(artifact_id="A-9", claim_ids=""), "unknown artifact_id A-9"),
            (dict(claim_ids="C-9"), "unknown claim_id C-9"), (dict(rotation="45"), "rotation"),
        ):
            with self.subTest(change=change):
                self.write("artifact-region.csv", {**self.region, **change})
                errors, _ = self.check()
                self.assertEqual(len(errors), 1)
                self.assertRegex(errors[0], f"X-1.*{message}")

    def test_region_warnings(self):
        for change, message in (
            (dict(reader=""), "name the reader"), (dict(reading="", translation="Lina"), "without a reading"),
            (dict(locator=""), "locator"), (dict(image_path="sources/none.png"), "local scan"),
            (dict(artifact_id="A-2"), "C-1 does not cite A-2"),
        ):
            with self.subTest(change=change):
                self.write("artifact-region.csv", {**self.region, **change})
                errors, warnings = self.check()
                self.assertEqual((errors, len(warnings)), ([], 1))
                self.assertRegex(warnings[0], message)

    def test_event_errors_and_grade_limits(self):
        event = dict(event_id="E-1", person_ids="P-1", event_type="birth", status="Possible")
        for change, message in ((dict(person_ids="P-9"), "P-9"), (dict(place_id="L-9"), "L-9"),
                                (dict(artifact_ids="A-9"), "A-9"), (dict(claim_ids="C-9"), "C-9"),
                                (dict(date_as_written="x", date_sorted="1850-02-30"), "real date"),
                                (dict(date_as_written="x", date_sorted="c. 1850"), "real date")):
            with self.subTest(change=change):
                self.write("event-register.csv", {**event, **change})
                errors, _ = self.check()
                self.assertEqual(len(errors), 1)
                self.assertIn(message, errors[0])
        for change, message in ((dict(status="Probable"), "no supporting artifacts"),
                                (dict(status="Proven", artifact_ids="A-1;A-2"), "fewer than 2 independent"),
                                (dict(date_sorted="1850"), "without date_as_written"), (dict(status="sure"), "unrecognized")):
            with self.subTest(change=change):
                self.write("event-register.csv", {**event, **change})
                errors, warnings = self.check()
                self.assertEqual((errors, len(warnings)), ([], 1))
                self.assertIn(message, warnings[0])

    def test_event_keeps_contrary_evidence_from_its_claim(self):
        self.write("artifact-register.csv",
                   *(dict(artifact_id=f"A-{n}", independence_group=f"g{n}", directness="direct", originality="original",
                          provenance_level="verified", archival_reference="Book", status="verified") for n in (1, 2, 3)))
        self.write("claims-register.csv", dict(claim_id="C-1", artifact_ids="A-1;A-2",
                                               contradicting_artifact_ids="A-3", status="Possible"))
        self.write("event-register.csv", dict(event_id="E-1", person_ids="P-1", event_type="birth",
                                              claim_ids="C-1", status="Proven"))
        errors, warnings = self.check()
        self.assertEqual((errors, len(warnings)), ([], 1))
        self.assertIn("contradicting", warnings[0])

    def test_place_coordinates(self):
        place = dict(place_id="L-1", name_as_written="Mill", precision="parish", source="Map")
        for latitude, longitude in (("91", "0"), ("0", "181"), ("5", ""), ("", "5"), ("nan", "0"), ("5,1", "2")):
            with self.subTest(latitude=latitude, longitude=longitude):
                self.write("place-register.csv", {**place, "latitude": latitude, "longitude": longitude})
                errors, _ = self.check()
                self.assertEqual(len(errors), 1)
        self.write("place-register.csv", dict(place_id="L-1", name_as_written="Mill", latitude="0", longitude="0"))
        errors, warnings = self.check()
        self.assertEqual((errors, len(warnings)), ([], 2))

    def test_duplicate_and_blank_ids(self):
        self.write("artifact-region.csv", self.region, self.region)
        self.write("place-register.csv", dict(name_as_written="Mill"))
        errors, _ = self.check()
        self.assertEqual(errors, ["Duplicate region IDs: X-1", "place-register.csv: blank place_id"])


@unittest.skipUnless(Image, "Pillow is not installed")
class TestCrop(Case):
    def setUp(self):
        super().setUp()
        page = Image.new("RGB", (200, 100), "white")
        page.paste((0, 0, 255), (100, 50, 150, 100))
        page.save(self.case / "sources/page.png")
        self.write("artifact-region.csv", self.region)

    def run_crop(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = crops.main(["--case-dir", str(self.case), *args])
        return code, out.getvalue(), err.getvalue()

    def test_crop_margin_page_view_and_source_link(self):
        before = (self.case / "sources/page.png").read_bytes()
        self.assertEqual(self.run_crop("--margin", "0.1")[0], 0)
        with Image.open(self.case / "crops/X-1.png") as crop:
            self.assertEqual(crop.size, (90, 60))  # The lower margin stops at the page edge.
            self.assertEqual([crop.getpixel(p) for p in ((19, 30), (20, 10), (69, 59), (70, 30))],
                             [(255, 255, 255), (0, 0, 255), (0, 0, 255), (255, 255, 255)])
        with Image.open(self.case / "crops/X-1-page.jpg") as page:
            self.assertEqual(page.size, (200, 100))
        note = json.loads((self.case / "crops/X-1.json").read_text(encoding="utf-8"))
        self.assertEqual((note["artifact_id"], note["locator"], note["image_path"], note["archival_reference"]),
                         ("A-1", "p. 4, act 2", "sources/page.png", "Book 1"))
        self.assertEqual(note["box_pixels"], [100, 50, 150, 100])
        self.assertEqual((self.case / "sources/page.png").read_bytes(), before)
        self.assertEqual(self.check(), ([], []))

    def test_keep_old_crop_and_flag_a_changed_box(self):
        self.assertEqual(self.run_crop()[0], 0)
        saved = (self.case / "crops/X-1.png").read_bytes()
        self.write("artifact-region.csv", {**self.region, "box": "0,0,0.5,0.5"})
        self.assertIn("Make a new crop", self.check()[1][0])
        code, _, err = self.run_crop()
        self.assertEqual(code, 1)
        self.assertIn("already exists", err)
        self.assertEqual((self.case / "crops/X-1.png").read_bytes(), saved)
        self.assertEqual(self.run_crop("--replace")[0], 0)
        self.assertEqual(self.check(), ([], []))

    def test_flag_a_changed_locator_or_scan(self):
        self.assertEqual(self.run_crop()[0], 0)
        self.write("artifact-region.csv", {**self.region, "locator": "p. 5"})
        self.assertIn("Make a new crop", self.check()[1][0])
        self.write("artifact-region.csv", self.region)
        Image.new("RGB", (200, 100), "black").save(self.case / "sources/page.png")
        self.assertIn("scan changed", self.check()[1][0])

    def test_rotation_comes_before_the_box(self):
        self.write("artifact-region.csv", {**self.region, "rotation": "180", "box": "0.25,0,0.5,0.5"})
        self.assertEqual(self.run_crop("--margin", "0")[0], 0)
        with Image.open(self.case / "crops/X-1.png") as crop:
            self.assertEqual((crop.size, crop.getcolors()), ((50, 50), [(2500, (0, 0, 255))]))

    def test_sixteen_bit_scan_keeps_its_gray_tones(self):
        Image.new("I;16", (200, 100), 32768).save(self.case / "sources/page.png")
        self.assertEqual(self.run_crop()[0], 0)
        with Image.open(self.case / "crops/X-1.png") as crop:
            self.assertEqual(crop.getpixel((5, 5)), (128, 128, 128))

    def test_integer_scan_with_eight_bit_values_stays_white(self):
        Image.new("I", (200, 100), 255).save(self.case / "sources/page.tif")
        self.write("artifact-region.csv", {**self.region, "image_path": "sources/page.tif"})
        self.assertEqual(self.run_crop()[0], 0)
        with Image.open(self.case / "crops/X-1.png") as crop:
            self.assertEqual(crop.getpixel((5, 5)), (255, 255, 255))

    def test_bad_rows_write_nothing(self):
        for change in (dict(box="0,0,2,1"), dict(artifact_id="A-9"), dict(region_id="../X-1"),
                       dict(image_path=""), dict(image_path="sources/none.png"), dict(rotation="45")):
            with self.subTest(change=change):
                self.write("artifact-region.csv", {**self.region, **change})
                self.assertEqual(self.run_crop()[0], 1)
                self.assertFalse((self.case / "crops").exists())
        self.write("artifact-region.csv", self.region)
        self.assertEqual(self.run_crop("--region", "X-9")[0], 2)
        self.assertEqual(self.run_crop("--margin", "nan")[0], 2)

    def test_oversized_scan_reports_an_error(self):
        with patch.object(Image, "MAX_IMAGE_PIXELS", 100):
            code, _, err = self.run_crop()
        self.assertEqual(code, 1)
        self.assertIn("X-1", err)

    def test_one_bad_row_does_not_stop_the_rest(self):
        self.write("artifact-region.csv", {**self.region, "region_id": "X-0", "box": "0,0,2,1"}, self.region)
        code, out, err = self.run_crop()
        self.assertEqual(code, 1)
        self.assertIn("X-1.png", out)
        self.assertIn("X-0", err)


if __name__ == "__main__":
    unittest.main()
