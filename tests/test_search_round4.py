"""Verify partial search results, saved observations and download checks."""
import gc
import hashlib
import io
import json
import tempfile
import unittest
import weakref
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import hash_artifact, htr_search as htr, scan_log


class TestPageSelection(unittest.TestCase):
    def search(self, *args, code=0):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(htr.main([*map(str, args)]), code)
        return out.getvalue()

    def test_bad_variants_fail_before_file_discovery(self):
        for value, reason in (("ski|Anne", "stem"), ("Anne|", "Empty"), ("|Anne", "Empty"), ("Ava| |Anne", "Empty")):
            with self.subTest(value=value), patch.object(htr, "collect_files") as collect:
                with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exc:
                    htr.main(["pages", "--term", value])
                self.assertEqual(exc.exception.code, 2)
                self.assertIn(reason, err.getvalue())
                collect.assert_not_called()

    def test_mixed_files_keep_usable_hits_and_identify_gaps(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "1.json").write_text('{"lines": ["Private"], "lines": ["Anne"]}', encoding="utf-8")
            (root / "2.json").write_text('[{"text": "Anne", "text": "Private"}]', encoding="utf-8")
            (root / "3.xml").write_text('<?xml version="1.0" encoding="unknown-abc"?><alto/>', encoding="utf-8")
            txt = root / "4.txt"
            txt.write_bytes("Anne".encode("utf-16-le"))
            good = root / "5.txt"
            good.write_text("Anne", encoding="utf-8")
            blank = root / "6.txt"
            blank.write_text(" ", encoding="utf-8")
            args = ["--term", "Anne", "--json"]
            result = json.loads(self.search(root, *args, code=1))
            self.assertFalse(result["input_coverage_complete"])
            self.assertEqual([m["page"] for m in result["matches"]], ["5"])
            self.assertEqual(result["pages_without_text"], [str(blank)])
            self.assertEqual(len(result["pages_failed"]), 4)
            self.assertEqual(str(result["pages_failed"]).count("Duplicate JSON"), 2)
            self.assertIn("--encoding", result["pages_failed"][-1])
            self.assertNotIn("Private", str(result))
            self.assertFalse(json.loads(self.search(blank, *args))["input_coverage_complete"])
            self.assertFalse(json.loads(self.search(good, root / "missing", *args, code=1))["input_coverage_complete"])
            fixed = json.loads(self.search(txt, "--encoding", "utf-16-le", *args))
            self.assertTrue(fixed["input_coverage_complete"])
            self.assertEqual(fixed["pages_matched"], 1)

    def test_top_retains_first_ties_and_counts_all_matches(self):
        with tempfile.TemporaryDirectory() as work:
            for n, line in enumerate(("Annx", "Anne", "Anna Bob", "Annx Bob", "Anne Bob", "Anne Bob", "Cyd")):
                (Path(work) / f"{n}.txt").write_text(line, encoding="utf-8")
            args = [work, "--term", "Anne", "--term", "Bob", "--max-edits", "1", "--top"]
            for limit in (0, 1, 3, 10):
                result = json.loads(self.search(*args, limit, "--json"))
                self.assertEqual(result["pages_with_text"], 7)
                self.assertEqual(result["pages_matched"], 6)
                self.assertEqual(result["matches_shown"], min(limit, 6))
                self.assertTrue(result["input_coverage_complete"])
                self.assertEqual([m["page"] for m in result["matches"]], ["4", "5", "2", "3", "1", "0"][:limit])
            self.assertIn("shown: 0, omitted: 6", self.search(*args, 0))
            self.assertIn("shown: 3, omitted: 1", self.search(*args, 3, "--min-terms", 2))
            self.assertNotIn("omitted", self.search(*args, 10))

    def test_discarded_hits_do_not_accumulate(self):
        live = weakref.WeakValueDictionary()
        original = htr.search_page
        files = [Path(f"{i}.txt") for i in range(50)]

        def capture(page, *args):
            if page == "49":
                gc.collect()
                self.assertLessEqual(len(live), 5)
            live[page] = result = original(page, *args)
            return result

        with patch.object(htr, "collect_files", return_value=(files, [])), \
                patch.object(htr, "read_lines", return_value=[["Anna"]]), patch.object(htr, "search_page", capture):
            result = json.loads(self.search("pages", "--term", "Anna", "--top", 3, "--json"))
            self.assertEqual(result["pages_matched"], 50)


class TestSavedFiles(unittest.TestCase):
    def test_scan_log_does_not_silently_overwrite_or_disclose_notes(self):
        with tempfile.TemporaryDirectory() as work:
            log = Path(work) / "scan-log.jsonl"
            row = dict(unit="A", image="3", status="blocked", timestamp="now", note="Private", next="4")
            first = json.dumps(row) + "\n"
            for second in (
                first.rstrip()[:-1] + ', "status":"read"}',
                json.dumps(dict(row, note="Private\ud800")),
                json.dumps(dict(row, metadata=["\ud800"])),
            ):
                log.write_text(first + second + "\n", encoding="utf-8")
                before = log.read_bytes()
                for args in (["--unit", "A", "--resume"], ["--list-units"]):
                    with redirect_stderr(io.StringIO()) as err, redirect_stdout(io.StringIO()) as out:
                        self.assertEqual(scan_log.main(["--case-dir", work, *args]), 1)
                    self.assertIn("line 2", err.getvalue())
                    self.assertNotIn("Private", err.getvalue())
                    self.assertEqual(out.getvalue(), "")
                    self.assertEqual(log.read_bytes(), before)
            valid = dict(row, note="Łódź 𐐀")
            log.write_text(json.dumps(valid) + "\n", encoding="utf-8")
            self.assertEqual(scan_log.resume(log, "A")["last"], valid)

    def test_zip_header_and_partial_batch_error(self):
        with tempfile.TemporaryDirectory() as work:
            bundle = Path(work) / "records.zip"
            for empty in (True, False):
                with zipfile.ZipFile(bundle, "w") as archive:
                    if not empty:
                        archive.writestr("page.txt", "Example")
                self.assertIsNone(hash_artifact.inspect_file(bundle)["warning"])
            bundle.write_bytes(b"<html>Login</html>")
            self.assertIn("zip/docx", hash_artifact.inspect_file(bundle)["warning"])
            other = bundle.with_name("page.pdf")
            other.write_bytes(b"%PDF-1.4")
            inspect = hash_artifact.inspect_file

            def read(path):
                if path == bundle:
                    raise PermissionError("Unreadable file")
                return inspect(path)

            with patch.object(hash_artifact, "inspect_file", read), \
                    redirect_stderr(io.StringIO()) as err, redirect_stdout(io.StringIO()) as out:
                self.assertEqual(hash_artifact.main([str(bundle), str(other), "--json"]), 2)
            self.assertIn(bundle.name, err.getvalue())
            self.assertEqual(json.loads(out.getvalue())[0]["sha256"], hashlib.sha256(other.read_bytes()).hexdigest())
