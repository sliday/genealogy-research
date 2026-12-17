"""Exercise local search coverage, scan checks and file signatures."""
import io
import json
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import hash_artifact, htr_search as htr, scan_log, scan_montage


class TestPageSearch(unittest.TestCase):
    def test_bad_options_stop_before_discovery(self):
        for flag, value in (("--json-field", " "), ("--encoding", "unknown-abc"), ("--encoding", "hex")):
            with self.subTest(value=value), patch.object(htr, "collect_files") as collect:
                with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exc:
                    htr.main(["pages", "--term", "Anne", flag, value])
                self.assertEqual(exc.exception.code, 2)
                self.assertIn(flag, err.getvalue().splitlines()[-1])
                self.assertNotIn("Traceback", err.getvalue())
                collect.assert_not_called()

    def test_json_errors_identify_original_row_without_text(self):
        with tempfile.TemporaryDirectory() as work:
            page = Path(work) / "1.json"
            for bad, reason in (
                (42, "string or object"), ({"other": "Private"}, "missing"), ({"text": []}, "string"),
                ("Private\ud800", "Unicode"), ("An\x00ne", "NUL"), ({"text": "Anne", "alt": "An\x00ne"}, "NUL"),
            ):
                with self.subTest(bad=bad):
                    page.write_text(json.dumps({"lines": ["Private", "", bad]}), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, f"JSON row 3: .*{reason}") as exc:
                        htr.read_lines(page, ["text", "alt"])
                    self.assertNotIn("Private", str(exc.exception))

    def test_empty_folder_and_unsupported_page_keep_other_hits(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            empty = root / "empty"
            empty.mkdir()
            for name, value in (("hit", "Anne"), ("other", "Πέτρος"), ("mixed", "Πέτρος\nИван"), ("latin", "ŁÓ")):
                (root / f"{name}.txt").write_text(value, encoding="utf-8")
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(htr.main([str(root), str(empty), "--term", "Anne", "--json"]), 1)
            result = json.loads(out.getvalue())
            self.assertFalse(result["input_coverage_complete"])
            self.assertEqual(result["pages_with_text"], 3)
            self.assertEqual([m["page"] for m in result["matches"]], ["hit"])
            self.assertEqual(len(result["pages_failed"]), 1)
            self.assertIn("other.txt", result["pages_failed"][0])
            self.assertIn("Latin or Cyrillic", result["pages_failed"][0])
            self.assertIn(str(empty), result["input_errors"][0])

    def test_ascii_avoids_decomposition(self):
        with patch.object(htr.unicodedata, "normalize", wraps=htr.unicodedata.normalize) as normalize:
            self.assertEqual(htr.fold_latin("Mc'Don-AlD! 23"), "mcdonald")
            self.assertEqual(htr.fold_latin("1821"), "")
            normalize.assert_not_called()
            self.assertEqual(htr.fold_latin("ŁÓDŹ Æ ß ö И"), "lodzaesso")
            normalize.assert_called_once()

    def test_distance_masks_preserve_first_tie(self):
        lines = [[chr(97 + i // 26) + chr(97 + i % 26) + "zzzzzzz"] for i in range(100)]
        lines[19], lines[79] = ["Kowxlyk"], ["Kowylxk"]
        htr._pattern_masks.cache_clear()
        result = htr.search_page("3", lines, htr.parse_terms(["Kowalski"]), 2)
        info = htr._pattern_masks.cache_info()
        self.assertEqual((info.misses, info.hits), (1, 99))
        self.assertEqual(result.terms, {"Kowalski": (2, "Kowxlyk")})
        self.assertEqual(result.locations["Kowalski"], (20,))


class TestLocalFiles(unittest.TestCase):
    def test_padded_log_ids_stop_resume_and_list(self):
        row = dict(unit="A B", image="007", status="read", timestamp="now", note=" Private ", next="008")
        with tempfile.TemporaryDirectory() as work:
            log = Path(work) / "scan-log.jsonl"
            for key, value in (("unit", "A B "), ("image", " 007")):
                log.write_text(json.dumps(row) + "\n" + json.dumps({**row, key: value}) + "\n", encoding="utf-8")
                for func, args in ((scan_log.list_units, ()), (scan_log.resume, ("A B",))):
                    with self.assertRaisesRegex(ValueError, f"{key} on line 2") as exc:
                        func(log, *args)
                    self.assertNotIn("Private", str(exc.exception))

    def test_invalid_montage_options_stop_before_selection(self):
        args = ["scans", "--out", "strips", "--box", "0,0,1,1"]
        invalid = [["--contrast", val] for val in ("0", "-1", "nan", "inf")]
        for options in [*invalid, ["--first", "5", "--last", "4"]]:
            with self.subTest(options=options), patch.object(scan_montage, "select_frames") as select:
                with redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(scan_montage.main(args + options), 2)
                self.assertIn(options[0], err.getvalue())
                select.assert_not_called()

    def test_html_in_exports_and_office_archives(self):
        with tempfile.TemporaryDirectory() as work:
            for suffix, valid in (("csv", b"name,year"), ("TSV", b"name\tyear"), ("json", b"[]"),
                                  ("xml", b'<?xml version="1.0"?><alto/>'), ("xml", b"<header/>"),
                                  ("docx", None), ("xlsx", None)):
                with self.subTest(suffix=suffix):
                    path = Path(work) / f"export.{suffix}"
                    for prefix in (b" <HTML lang='en'>", b"\n<!DOCTYPE html>", b"<body>"):
                        path.write_bytes(prefix + b"Login")
                        self.assertIn("html", hash_artifact.inspect_file(path)["warning"].lower())
                    if valid is None:
                        with zipfile.ZipFile(path, "w") as archive:
                            archive.writestr("[Content_Types].xml", "<Types/>")
                    else:
                        path.write_bytes(valid)
                    self.assertIsNone(hash_artifact.inspect_file(path)["warning"])
