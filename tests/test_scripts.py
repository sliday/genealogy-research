"""Unit tests for genealogy-research helper scripts."""
from __future__ import annotations

import csv
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import build_pdf  # noqa: E402
import evidence_audit  # noqa: E402
import gedcom_check  # noqa: E402
import hash_artifact  # noqa: E402
import htr_search  # noqa: E402
import register_search  # noqa: E402
import scan_log  # noqa: E402
import scan_montage  # noqa: E402


class TestGedcomCheck(unittest.TestCase):
    def test_sample_fixture_dangling_and_reciprocity(self) -> None:
        sample = REPO_ROOT / "evals" / "fixtures" / "sample.ged"
        rep = gedcom_check.analyze(sample, privacy_years=100)
        self.assertEqual(rep["gedcom_version"], "5.5.1")
        self.assertEqual(len(rep["dangling_references"]), 1)
        self.assertIn("@S9@", rep["dangling_references"][0])
        self.assertEqual(rep["duplicate_xrefs"], [])
        self.assertEqual(rep["reciprocity_issues"], [])
        self.assertEqual(rep["pointer_type_mismatches"], [])
        self.assertEqual(len(rep["possibly_living"]), 1)

    def test_reciprocity_duplicate_xref_and_format_warnings(self) -> None:
        content = (
            "0 HEAD\n"
            "1 GEDC\n"
            "2 VERS 5.5.1\n"
            "1 CHAR UTF-8\n"
            "0 @I1@ INDI\n"
            "1 NAME Jan /Kowalski/\n"
            "1 BIRT\n"
            "2 DATE @#DJULIAN@ 15 MAR 1879\n"
            "1 FAMS @F1@\n"
            "0 @I1@ INDI\n"
            "1 NAME Duplicate /Id/\n"
            "0 @F1@ FAM\n"
            "1 HUSB @S1@\n"
            "0 @S1@ SOUR\n"
            "1 TITL Parish Book\n"
            "1 SNOTE invalid in 5.5.1\n"
            "0 TRLR\n"
        )
        with tempfile.TemporaryDirectory() as td:
            ged = Path(td) / "bad.ged"
            ged.write_text(content, encoding="utf-8")
            rep = gedcom_check.analyze(ged, privacy_years=100)
            self.assertEqual(len(rep["duplicate_xrefs"]), 1)
            self.assertEqual(len(rep["pointer_type_mismatches"]), 1)
            self.assertEqual(len(rep["reciprocity_issues"]), 1)
            self.assertTrue(any("SNOTE" in w for w in rep["format_warnings"]))
            self.assertTrue(any("@#DJULIAN@" in w for w in rep["format_warnings"]))

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = gedcom_check.main([str(ged), "--json"])
            self.assertEqual(rc, 1)
            parsed = json.loads(buf.getvalue())
            self.assertEqual(len(parsed["reciprocity_issues"]), 1)

    def test_conc_utf8_split_detection_and_recovery(self) -> None:
        # Split 2-byte UTF-8 'Ł' (0xC5 0x81) across a CONC boundary
        raw = (
            b"0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"
            b"0 @I1@ INDI\n1 NAME Jan /\xc5\x81ukasiuk/\n"
            b"1 NOTE Start \xc5\n2 CONC \x81ukasiuk\n0 TRLR\n"
        )
        self.assertEqual(gedcom_check.detect_conc_utf8_splits(raw), [8])
        with tempfile.TemporaryDirectory() as td:
            ged = Path(td) / "split.ged"
            ged.write_bytes(raw)
            rep = gedcom_check.analyze(ged, privacy_years=100)
            self.assertIn("CONC-split recovered", rep["encoding_detected"])
            self.assertTrue(any("CONC splits a multibyte UTF-8" in w for w in rep["format_warnings"]))
            # Non-ASCII surname survived recovery instead of latin-1 mojibake
            self.assertTrue(any("Jan Łukasiuk" in u for u in rep["uncited_assertions"]))

    def test_leading_whitespace_and_trailer_checks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ged = Path(td) / "indent.ged"
            ged.write_text("0 HEAD\n  1 GEDC\n  2 VERS 5.5.1\n0 @I1@ INDI\n1 NAME A //\n0 TRLR", encoding="utf-8")
            rep = gedcom_check.analyze(ged, privacy_years=100)
            self.assertEqual(rep["parse_problems"], [])
            self.assertTrue(any("leading whitespace" in w for w in rep["format_warnings"]))
            self.assertTrue(any("trailing newline" in w for w in rep["format_warnings"]))


class TestEvidenceAudit(unittest.TestCase):
    def test_init_refuses_inside_skill_repo(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            rc = evidence_audit.init_case(REPO_ROOT / "unsafe-case")
        self.assertEqual(rc, 2)
        self.assertIn("refusing", err.getvalue().lower())

    def test_audit_valid_and_copy_chain_warnings(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            case_dir = Path(td) / "case1"
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(evidence_audit.init_case(case_dir), 0)

            # Write persons
            with (case_dir / "person-register.csv").open("a", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(["P-0001", "Ivan Petrov", "deceased"] + [""] * 13)
                w.writerow(["P-0002", "Petr Petrov", "deceased"] + [""] * 13)

            # Write two artifacts sharing ONE independence_group (mirrors!)
            with (case_dir / "artifact-register.csv").open("a", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow([
                    "A-0001", "2026-11-26", "Open List", "https://ru.openlist.wiki/1",
                    "index", "MVD", "case 1", "1993", "", "ru", "P-0001", "Иван Петров",
                    "card", "published", "direct", "index", "MVD-1993-CARD1", "clear",
                    "", "", "C-0001", "", "reviewed",
                ])
                w.writerow([
                    "A-0002", "2026-11-26", "Memorial Mirror", "https://example.org/mirror",
                    "index", "MVD", "case 1", "1993", "", "ru", "P-0001", "Иван Петров",
                    "mirror", "published", "direct", "index", "MVD-1993-CARD1", "clear",
                    "", "", "C-0001", "", "reviewed",
                ])

            # Claim over-promoted to Proven with only 1 group and an unbacked fake group
            with (case_dir / "claims-register.csv").open("a", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow([
                    "C-0001", "Born 1898", "P-0001", "birth", "A-0001;A-0002",
                    "MVD-1993-CARD1;FAKE-GROUP", "", "Proven", "high", "mirrors", "",
                ])

            # Relationship with dangling claim
            with (case_dir / "relationship-register.csv").open("a", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow([
                    "R-0001", "P-0002", "parent-of", "P-0001", "biological",
                    "C-9999", "A-0001", "", "MVD-1993-CARD1", "Probable", "moderate", "single",
                ])

            # Search log with found but no artifact_ids
            with (case_dir / "search-log.csv").open("a", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow([
                    "S-0001", "2026-11-26", "P-0001", "check", "Petrov", "ru",
                    "openlist", "", "found", "", "", "",
                ])

            res = evidence_audit.audit_case(case_dir)
            self.assertTrue(any("FAKE-GROUP" in e for e in res["errors"]))
            self.assertTrue(any("C-9999" in e for e in res["errors"]))
            self.assertTrue(any("fewer than 2 independent chains" in w for w in res["warnings"]))
            self.assertTrue(any("no direct original" in w for w in res["warnings"]))
            self.assertTrue(any("empty artifact_ids" in w for w in res["warnings"]))


class TestHtrSearch(unittest.TestCase):
    def test_cyrillic_prereform_latin_diacritics_and_hyphen_join(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Pre-reform Cyrillic + hyphenated wrap + Latin homoglyph 'c'/'o'
            (root / "page_001.txt").write_text(
                "Крестьянинъ Ѳеодоръ Куле-\nшoвъ изъ деревни\n",
                encoding="utf-8",
            )
            # Polish diacritics in PAGE XML
            (root / "page_002.xml").write_text(
                '<?xml version="1.0" encoding="UTF-8"?>'
                "<PcGts><Page><TextRegion><TextLine>"
                "<TextEquiv><Unicode>Jan Łukasiuk i Marianna Dąbrowska</Unicode></TextEquiv>"
                "</TextLine></TextRegion></Page></PcGts>",
                encoding="utf-8",
            )
            # JSON page
            (root / "page_003.json").write_text(
                json.dumps({"lines": [{"text": "Nothing relevant here"}]}),
                encoding="utf-8",
            )

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = htr_search.main([
                    str(root), "--term", "Кулешов|Kulesza", "--term", "Федор", "--min-terms", "2", "--json",
                ])
            self.assertEqual(rc, 0)
            out = json.loads(buf.getvalue())
            self.assertEqual(out["pages_matched"], 1)
            self.assertEqual(out["matches"][0]["page"], "page_001")

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = htr_search.main([str(root), "--term", "Lukasiuk", "--term", "Dabrowski", "--min-terms", "2", "--json"])
            self.assertEqual(rc2, 0)
            out2 = json.loads(buf2.getvalue())
            self.assertEqual(out2["pages_matched"], 1)
            self.assertEqual(out2["matches"][0]["page"], "page_002")

            # Recursive directory + legacy windows-1251 encoding
            sub = root / "vol2"
            sub.mkdir()
            (sub / "page_cp1251.txt").write_bytes("Иван Петрович Сидоренко\n".encode("cp1251"))
            buf3 = io.StringIO()
            with redirect_stdout(buf3):
                rc3 = htr_search.main([
                    str(sub), "-r", "--encoding", "cp1251", "--term", "Сидоренко", "--json",
                ])
            self.assertEqual(rc3, 0)
            self.assertEqual(json.loads(buf3.getvalue())["pages_matched"], 1)


class TestHashArtifact(unittest.TestCase):
    def test_detects_html_disguised_as_jpg_and_formats(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fake_jpg = Path(td) / "scan_001.jpg"
            fake_jpg.write_bytes(b"<!DOCTYPE html><html><body>403 Forbidden</body></html>")
            rec = hash_artifact.inspect_file(fake_jpg)
            self.assertEqual(rec["detected_type"], "html/xml")
            self.assertIsNotNone(rec["warning"])

            real_jpg = Path(td) / "scan_002.jpg"
            real_jpg.write_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF")
            rec2 = hash_artifact.inspect_file(real_jpg)
            self.assertEqual(rec2["detected_type"], "jpeg")
            self.assertIsNone(rec2["warning"])

            fake_webp = Path(td) / "audio.webp"
            fake_webp.write_bytes(b"RIFF\x00\x00\x00\x00WAVEfmt ")
            rec3 = hash_artifact.inspect_file(fake_webp)
            self.assertNotEqual(rec3["detected_type"], "webp")
            self.assertIsNotNone(rec3["warning"])

            svg = Path(td) / "tree.svg"
            svg.write_bytes(b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"></svg>')
            rec4 = hash_artifact.inspect_file(svg)
            self.assertEqual(rec4["detected_type"], "svg")
            self.assertIsNone(rec4["warning"])


class TestScanLog(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.case = Path(temp.name) / "case"
        self.log = self.case / "scan-log.jsonl"
        self.args = ["--case-dir", str(self.case), "--unit", "Volume A"]
        self.entry = ["--image", "003", "--status", "partial", "--note", "Łódź, л. 2", "--next", "004"]

    def test_save_one_image_and_resume_without_registers(self) -> None:
        self.assertEqual(scan_log.main(self.args + self.entry), 0)
        self.assertEqual(list(self.case.iterdir()), [self.log])
        if sys.platform != "win32":
            self.assertEqual(self.case.stat().st_mode & 0o077, 0)
            self.assertEqual(self.log.stat().st_mode & 0o077, 0)
        saved = json.loads(self.log.read_bytes())
        self.assertEqual(saved["note"], "Łódź, л. 2")
        self.assertEqual(saved["next"], "004")
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(scan_log.main(self.args + ["--resume"]), 0)
        self.assertEqual(json.loads(buf.getvalue()), {"last": saved, "pending": {"003": "partial"}})

    def test_resume_by_unit_after_revisiting_earlier_images(self) -> None:
        observations = [
            ("2", "triaged"), ("3", "blocked"), ("4", "unreadable"), ("7", "skipped"),
            ("8", "triaged"), ("9", "blocked"), ("2", "read"), ("3", "partial"),
        ]
        for image, status in observations:
            args = ["--image", image, "--status", status, "--note", "folio 1", "--next", "check 4"]
            self.assertEqual(scan_log.main(self.args + args), 0)
        other = ["--case-dir", str(self.case), "--unit", "Volume B"]
        details = ["--image", "4", "--status", "read", "--note", "folio 2", "--next", "5"]
        self.assertEqual(scan_log.main(other + details), 0)
        state = scan_log.resume(self.log, "Volume A")
        self.assertEqual(state["last"]["image"], "3")
        self.assertEqual(state["pending"], {
            "3": "partial", "4": "unreadable", "7": "skipped", "8": "triaged", "9": "blocked",
        })
        self.assertEqual(len(self.log.read_bytes().splitlines()), len(observations) + 1)

    def test_truncated_last_line_prevents_resume_and_append(self) -> None:
        self.assertEqual(scan_log.main(self.args + self.entry), 0)
        interrupted = self.log.read_bytes() + b'{"image":'
        self.log.write_bytes(interrupted)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(scan_log.main(self.args + ["--resume"]), 1)
            self.assertEqual(scan_log.main(self.args + self.entry), 1)
        self.assertEqual(self.log.read_bytes(), interrupted)

    def test_invalid_args_leave_no_files(self) -> None:
        invalid = [
            ["--image", "cover", *self.entry[2:-2]], ["--resume", "--image", "2"],
            [*self.entry[:-1], " "], [*self.entry[:3], "negative", *self.entry[4:]],
        ]
        for fields in invalid:
            with self.subTest(fields=fields), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as exc:
                    scan_log.main(self.args + fields)
                self.assertEqual(exc.exception.code, 2)
        self.assertFalse(self.case.exists())

    def test_refuse_case_inside_skill(self) -> None:
        with redirect_stderr(io.StringIO()):
            args = ["--case-dir", str(REPO_ROOT / "unsafe-case"), "--unit", "Volume A"]
            self.assertEqual(scan_log.main(args + self.entry), 1)

    def test_refuse_symlinked_log(self) -> None:
        self.case.mkdir()
        target = self.case / "other-file"
        try:
            self.log.symlink_to(target)
        except OSError as exc:
            self.skipTest(str(exc))
        with redirect_stderr(io.StringIO()):
            self.assertEqual(scan_log.main(self.args + self.entry), 1)
        self.assertFalse(target.exists())


class TestScanMontageHelpers(unittest.TestCase):
    def test_frame_selection_step_and_box_validation(self) -> None:
        self.assertEqual(scan_montage.parse_box("0.1,0.2,0.9,0.8"), (0.1, 0.2, 0.9, 0.8))
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            for name in ("img_002.jpg", "img_004.jpg", "img_010.jpg", "img_001.jpg", "cover.jpg"):
                (d / name).write_bytes(b"\xff\xd8\xff")
            skipped: list[Path] = []
            frames = scan_montage.select_frames(d, first=2, last=10, skipped=skipped, step=2)
            self.assertEqual([p.name for p in frames], ["img_002.jpg", "img_010.jpg"])
            self.assertEqual([p.name for p in skipped], ["cover.jpg"])


class TestBuildPdfValidation(unittest.TestCase):
    def test_rejects_script_placeholder_remote_css_and_remote_image(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            html_path = Path(td) / "report.html"
            html_path.write_text(
                '<!doctype html><html lang="en"><head>'
                '<style>@import url("https://evil.example/a.css");</style></head><body>'
                '<h1><Notes on calendar style></h1>'
                '<script>alert(1)</script>'
                '<img src="https://example.com/photo.jpg" alt="">'
                '<img src="missing.jpg" alt="">'
                '</body></html>',
                encoding="utf-8",
            )
            problems, missing = build_pdf.check_html(html_path)
            self.assertTrue(any("script" in p for p in problems))
            self.assertTrue(any("placeholder" in p for p in problems))
            self.assertTrue(any("@import" in p for p in problems))
            self.assertTrue(any("local file" in p for p in problems))
            # Placeholder English words like 'on' must NOT trigger false event-handler errors
            self.assertFalse(any("forbidden: on" in p for p in problems))
            self.assertIn("missing.jpg", missing)

    def test_accepts_clean_static_html(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "photo.jpg").write_bytes(b"\xff\xd8\xff")
            html_path = root / "report.html"
            html_path.write_text(
                '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Report</title></head>'
                '<body><h1>Jan Kulesza</h1><p>Born 1879.</p><img src="photo.jpg" alt="Portrait"></body></html>',
                encoding="utf-8",
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = build_pdf.main(["--html", str(html_path), "--check-only"])
            self.assertEqual(rc, 0)
            self.assertIn("passed", buf.getvalue().lower())


class TestRegisterSearchAndReportAudit(unittest.TestCase):
    def test_register_manual_idempotent_and_gedcom_case_crosscheck(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            case_dir = root / "case2"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(evidence_audit.init_case(case_dir), 0)
            self.assertTrue((case_dir / "case-intake.yaml").is_file())

            manual_json = root / "search.json"
            manual_json.write_text(json.dumps({
                "source": "manual",
                "source_or_domain": "szukajwarchiwach.gov.pl",
                "query": "Dołubowo 1879 births",
                "coverage": {"complete": True},
                "items": [{
                    "id": "act-28",
                    "source_title": "Dołubowo Births 1879, Act 28",
                    "names_as_written": "Jan Kulesza",
                    "snapshot": {"act": 28},
                }],
            }), encoding="utf-8")

            out1 = register_search.register(case_dir, manual_json, "Find birth of Jan Kulesza")
            self.assertEqual(out1["added_artifacts"], 1)
            self.assertTrue(out1["added_search_log"])
            self.assertEqual(out1["claims_created"], 0)
            # Re-running is idempotent
            out2 = register_search.register(case_dir, manual_json, "Find birth of Jan Kulesza")
            self.assertEqual(out2["added_artifacts"], 0)
            self.assertFalse(out2["added_search_log"])

            # Add persons, relationships, and a report with a status mismatch + unknown ID
            with (case_dir / "person-register.csv").open("a", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(["P-0001", "Father", "deceased"] + [""] * 13)
                w.writerow(["P-0002", "Child", "deceased"] + [""] * 13)
            with (case_dir / "relationship-register.csv").open("a", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(["R-0001", "P-0001", "parent-of", "P-0002", "biological", "", "A-0001", "", "", "Possible", "low", "lead"])
            (case_dir / "final-report.md").write_text(
                "### R-0001: P-0001 -> P-0002\n**Status:** **Proven**\n"
                "| R-0001 | link | **Proven** |\n"
                "See [A-9999] [illegible].\n",
                encoding="utf-8",
            )

            audit = evidence_audit.audit_case(case_dir)
            self.assertTrue(any("A-9999" in e for e in audit["errors"]))
            # Both section status and bolded table status drift caught
            r1_errors = [e for e in audit["errors"] if "R-0001" in e and "Proven" in e]
            self.assertEqual(len(r1_errors), 2)
            self.assertEqual(audit["summary"]["report_markers"].get("illegible"), 1)
            out_buf = io.StringIO()
            with redirect_stdout(out_buf):
                evidence_audit.main(["--case-dir", str(case_dir)])
            self.assertIn("[illegible]=1", out_buf.getvalue())

            # GEDCOM cross-check catches exporting a Possible relationship
            ged = root / "tree.ged"
            ged.write_text(
                "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"
                "0 @I1@ INDI\n1 NAME Father //\n1 REFN P-0001\n1 FAMS @F1@\n"
                "0 @I2@ INDI\n1 NAME Child //\n1 REFN P-0002\n1 FAMC @F1@\n"
                "0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n0 TRLR\n",
                encoding="utf-8",
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = gedcom_check.main([str(ged), "--case-dir", str(case_dir), "--json"])
            self.assertEqual(rc, 1)
            rep = json.loads(buf.getvalue())
            self.assertTrue(any("unestablished status" in e for e in rep["register_errors"]))


if __name__ == "__main__":
    unittest.main()
