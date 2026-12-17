"""Preserve frame identifiers, source names and existing registers."""
import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import evidence_audit, register_search as leads, scan_montage as montage

try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = None


class TestMontage(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_check_duplicates_before_sampling(self):
        for name in ("img001.jpg", "img01.png", "img02.jpg"):
            (self.root / name).touch()
        with self.assertRaisesRegex(ValueError, "img001.jpg and img01.png"):
            montage.select_frames(self.root, 1, 2, step=2)
        self.assertEqual(montage.select_frames(self.root, 2, 2), [self.root / "img02.jpg"])

    @unittest.skipUnless(Image, "Install optional Pillow to test the rendered sheets")
    def test_padding_actual_side_and_label_fit(self):
        src = self.root / "scans"
        src.mkdir()
        long_id = "00000000000000002"
        a, b = src / "vol2-001.png", src / f"vol2-{long_id}.png"
        Image.new("L", (200, 1), 255).save(a)
        Image.new("L", (40, 100), 255).save(b)
        rendered = []
        draw = ImageDraw.ImageDraw.multiline_text

        def capture(canvas, xy, text, **kwargs):
            bounds = canvas.multiline_textbbox(xy, text, font=kwargs["font"], spacing=kwargs["spacing"])
            rendered.append((text, bounds))
            return draw(canvas, xy, text, **kwargs)

        with patch.object(ImageDraw.ImageDraw, "multiline_text", capture):
            paths = montage.build_sheets([a, b], (0, 0, 1, 1), "auto", 0, 50, 1, 2, self.root, "strip-")
        self.assertEqual([text for text, _ in rendered], ["001\nright", f"{long_id}\nfull"])
        with Image.open(paths[0]) as sheet:
            for _, (_, _, right, bottom) in rendered:
                self.assertLess(right, sheet.width - 50)
                self.assertLess(bottom, 36)
            self.assertLess(sheet.crop((0, 0, sheet.width - 50, 36)).getextrema()[0], 50)
        self.assertEqual(montage.make_strip(a, (0, 0, 1, 1), "left", 0, 50, 1).info["frame_side"], "left")

    @unittest.skipUnless(Image, "Install optional Pillow for montage CLI")
    def test_reject_same_source_and_output(self):
        with redirect_stderr(io.StringIO()) as err:
            self.assertEqual(montage.main([str(self.root), "--out", str(self.root / "."),
                                           "--box", "0,0,1,1"]), 2)
        self.assertIn("separate", err.getvalue())
        self.assertEqual(list(self.root.iterdir()), [])


class TestLeadInput(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.case = self.root / "case"
        self.path = self.root / "input.json"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(evidence_audit.init_case(self.case), 0)
        self.path.write_text(json.dumps(dict(source="manual", source_or_domain="Test", query="Trial",
                                           items=[dict(id="7", source_title="Record")])), encoding="utf-8")

    def reject_without_write(self, error):
        def contents():
            return {p: p.read_bytes() for p in self.case.rglob("*") if p.is_file()}
        before = contents()
        with self.assertRaisesRegex(leads.RegisterError, error):
            leads.register(self.case, self.path, "Trial")
        self.assertEqual(contents(), before)

    def test_keep_familysearch_names_whole(self):
        data = {"candidates": [{"rid": "17", "record": {"persons": {
            "p1": {"names": "Anne"}, "p2": {"names": ["Anne", "李青"]}, "p3": {"name": "Béla"},
        }}}]}
        item = leads.fs_items(data)[0]
        self.assertEqual(item["names_as_written"], "Anne; 李青; Béla")
        self.assertEqual(item["snapshot"]["persons"]["p1"]["names"], "Anne")
        data["candidates"][0]["record"]["persons"]["p1"]["names"] = [42]
        with self.assertRaises(leads.RegisterError):
            leads.fs_items(data)

    def test_duplicate_json_field_at_any_level(self):
        for text in ('{"source":"manual","source":"gwar"}',
                     '{"coverage":{"complete":false,"complete":true}}',
                     '{"items":[{"id":"a","id":"b"}]}'):
            self.path.write_text(text, encoding="utf-8")
            self.reject_without_write("Duplicate JSON field")

    def test_incomplete_quotes_and_missing_columns(self):
        for register, field in (("artifact-register.csv", "sha256"), ("search-log.csv", "filters")):
            path = self.case / register
            original = path.read_bytes()
            path.write_bytes(original + b'"cut off')
            self.reject_without_write(f"Malformed CSV in {register}")
            with path.open("w", encoding="utf-8", newline="") as out:
                csv.writer(out).writerow(f for f in evidence_audit.REGISTER_SCHEMAS[register] if f != field)
            self.reject_without_write(f"{register}: missing columns: {field}")
            path.write_bytes(original)
