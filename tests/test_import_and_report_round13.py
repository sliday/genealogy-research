"""Offline checks for open pages, capture dates, film labels and repeat searches, and for private links, old PDFs, source numbers and damaged letters."""
from __future__ import annotations

import csv
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import evidence_audit as audit, register_search as leads
from tests.test_evidence_round8 import Case
from tests.test_files_round8 import ROOT, TEMPLATE, Folder, build_pdf

HEAD = '<!doctype html><html><head><meta charset="utf-8"><title>Mill</title></head>\n<body>'
LOCAL = {"identifier_kind": "local-browser-observation"}
DONE = {"complete": True}


class TestImportRound13(Case):
    def load(self, goal: str = "Find Ada", **data) -> dict:
        data = {"source": "manual", "source_or_domain": "Mill Archive", "query": "Ada", "items": [], **data}
        self.export = self.case.parent / "export.json"
        self.export.write_text(json.dumps({k: v for k, v in data.items() if v is not None}, ensure_ascii=False), encoding="utf-8")
        return leads.register(self.case, self.export, goal)

    def fs(self, *candidates: dict, **data) -> dict:
        found = [{"rid": f"FICT-{n}", **c, "record": {"persons": {"p": {"names": ["Ada Mill"]}}, **c.get("record", {})}}
                 for n, c in enumerate(candidates, 1)]
        return self.load(**{"source": "familysearch", "source_or_domain": None, "items": None, "candidates": found, "coverage": DONE, **data})

    def refuses(self, call, *parts: str) -> str:
        before = {p: p.read_bytes() for p in self.case.rglob("*") if p.is_file()}
        with self.assertRaises(leads.RegisterError) as stop:
            call()
        for part in parts:
            self.assertIn(part, str(stop.exception))
        self.assertEqual({p: p.read_bytes() for p in self.case.rglob("*") if p.is_file()}, before)
        return str(stop.exception)

    def items(self, *numbers: int) -> list[dict]:
        return [{"id": str(n), "source_title": f"Act {n}"} for n in numbers]

    def last(self, name: str) -> dict:
        return self.rows(name)[-1]

    def test_unread_pages_under_another_name(self) -> None:
        """Q1275"""
        for name in ("missing_pages", "skipped_pages", "unread_pages", "pages_left", "not_loaded", "unseen", "Pages missing", "unread_images", "skippedPage", "pages-unread"):
            for value in ([7, 8], "7-8", True):
                with self.subTest(name=name, value=value):
                    self.refuses(lambda: self.load(coverage={"complete": True, name: value}), f"also has {name},", "Accepted names: blocked_pages, complete, unresolved_pages")
        # Two faults side by side stand in one message.
        self.refuses(lambda: self.load(coverage={"complete": True, "missing_pages": [7], "unresolved_page": [8]}), "missing_pages, unresolved_page,")
        for extra in ({"pages_read": [1, 2]}, {"missing_pages": []}, {"skipped_pages": 0}, {"unread_pages": "none"}, {"missing_pages": "brak"}, {"pages_left": " 0 "},
                      {"left_pages": [1, 3]}, {"loaded": True}, {"pages_seen": "1-9"}, {"missing_surname_variants": ["Mlyn"]}, {"note": "missing pages: 7"}, {"przeczytane": [1]},
                      {"прочитано": [1]}, {"gelesen": [1]}):
            with self.subTest(extra=extra):
                self.assertEqual(self.load(coverage={"complete": True, **extra})["result_status"], "not-found")
        self.assertEqual(self.load(coverage={"complete": False, "missing_pages": [7]})["result_status"], "partial")

    def test_next_step_without_coverage(self) -> None:
        """Q1278"""
        self.assertEqual(self.load()["result_status"], "partial")
        step = self.last("search-log.csv")["next_step"]
        self.assertIn('add "coverage": {"complete": true}', step)
        self.assertIn("saw every result", step)
        self.assertNotIn("at the gap", step)
        self.load(items=self.items(1))
        step = self.last("search-log.csv")["next_step"]
        self.assertTrue(step.startswith("Verify originals"))
        self.assertIn('"complete": true', step)
        for data in ({"coverage": {"complete": True, "unresolved_pages": [7]}}, {"coverage": {"complete": False}}, {"query": {"surname": ""}}):
            with self.subTest(data=data):
                self.load(**data)
                self.assertEqual(self.last("search-log.csv")["next_step"], leads.NEXT_STEPS["partial"])
        self.load(blocked="login")
        self.assertEqual(self.last("search-log.csv")["next_step"], leads.NEXT_STEPS["blocked"])

    def test_setup_command_from_the_case_folder(self) -> None:
        """Q1276"""
        with tempfile.TemporaryDirectory() as folder:
            for name in ("my case", "Ada's $case", "plain"):
                with self.subTest(name=name):
                    self.case = Path(folder).resolve() / name
                    self.case.mkdir()
                    command = self.refuses(self.load, "Missing person-register.csv").split("`")[1].replace("python3", f"'{sys.executable}'", 1)
                    if os.name != "nt":
                        subprocess.run(command, shell=True, check=True, cwd=self.case, capture_output=True)
                        self.assertEqual(self.load()["search_id"], "S-0001")
        with patch.object(leads.os, "name", "nt"):
            self.assertEqual(leads.shell_quote(r"C:\my case\a.py"), r'"C:\my case\a.py"')

    def test_image_observation_is_no_index_entry(self) -> None:
        """Q1286"""
        self.fs({"rid": "004567890:45:3", "record": {**LOCAL, "browser_url": "https://www.familysearch.org/ark:/61903/3:1:FICT-6"}}, {})
        image, index = self.rows("artifact-register.csv")
        self.assertEqual((image["source_type"], image["originality"], image["provenance_level"]), ("image-of-original", "unknown", "image-located; original unverified"))
        self.assertNotIn("index", " ".join(image[f] for f in ("source_title", "summary", "source_type", "originality", "provenance_level")))
        self.assertEqual((image["status"], image["directness"], image["independence_group"]), ("lead-only", "lead-only", ""))
        self.assertEqual((index["source_type"], index["originality"], index["provenance_level"], index["summary"]),
                         ("index", "index", "index-located; original unverified", "FamilySearch index lead; verify scan image, identity, and kinship."))
        self.load(items=[{"id": "1", "source_title": "Act 1", "source_type": "image-of-original"}])
        manual = self.last("artifact-register.csv")
        self.assertEqual((manual["originality"], manual["provenance_level"]), ("unknown", "manual-lead; original unverified"))
        self.load(source="gwar", source_or_domain=None, items=None, coverage=DONE, hits=[{"_id": 7, "_type": "chelovek_plen", "_source": {"last_name": "Млын"}}])
        card = self.last("artifact-register.csv")
        self.assertEqual((card["source_type"], card["originality"], card["provenance_level"]), ("index", "index", "index-located; original unverified"))
        self.assertEqual(audit.audit_case(self.case)["errors"], [])

    def test_saved_import_on_a_console_without_cyrillic(self) -> None:
        """Q1296"""
        self.load(items=self.items(1))
        rows = self.rows("artifact-register.csv")
        self.write("artifact-register.csv", {**rows[0], "status": "проверено"})
        for encoding, goal in (("cp1252", "Another goal"), ("utf-8", "A third goal")):
            with self.subTest(encoding=encoding):
                run = subprocess.run([sys.executable, str(ROOT / "scripts/register_search.py"), "--case-dir", str(self.case), "--input", str(self.export), "--research-goal", goal],
                                     capture_output=True, env={**os.environ, "PYTHONIOENCODING": encoding, "PYTHONUTF8": "0"})
                self.assertEqual((run.returncode, run.stderr), (0, b""))
                text = run.stdout.decode(encoding)
                self.assertIn("проверено" if encoding == "utf-8" else r"\u043f\u0440", text)
                self.assertEqual(json.loads(text)["already_reviewed"][0]["status"], "проверено")
        self.assertEqual(len(self.rows("search-log.csv")), 3)

    def test_film_label_is_no_record_id(self) -> None:
        """Q1295"""
        label = "004567890:45:3"
        person = {"persons": {"p": {"names": ["Ada Mill"], "ark": label}}}
        for candidate in ({"rid": label}, {"rid": label, "record": person}, {"rid": " 1234567:0045:12 "}, {"rid": label, "record": {"identifier_kind": "film"}}):
            with self.subTest(candidate=candidate):
                self.refuses(lambda: self.fs({}, candidate), "FamilySearch candidate #2", "identifier_kind", "local-browser-observation")
        self.fs({"rid": label, "record": {**LOCAL, **person}}, {"record": person},
                *({"record": {"persons": {"p": {"names": ["Ada"], "ark": prefix + label}}}} for prefix in ("ark:/61903/", "https://www.familysearch.org/ark:/61903/", "familysearch.org/ark:/61903/")))
        for row in self.rows("artifact-register.csv"):
            self.assertRegex(row["source_url_or_path"], r"^sources/familysearch/\w+\.json$")
        for rid in ("ABCD-124", "1:1:ABCD-124", "3:1:S3HY-6", 1234567, "004567890", "r_4567890"):
            with self.subTest(rid=rid):
                ark = f"1:1:{'AB' + str(rid)[-3:]}"
                self.fs({"rid": rid, "record": {"persons": {"p": {"names": ["Ada"], "ark": ark}}}})
                self.assertEqual(self.last("artifact-register.csv")["source_url_or_path"], "https://www.familysearch.org/ark:/61903/" + ark)

    def test_capture_date_that_is_no_date(self) -> None:
        """Q1092"""
        def gwar(at):
            return self.load(source="gwar", source_or_domain=None, items=None, coverage=DONE, captured_at=at, hits=[{"_id": 7, "_source": {}}])
        for at, part in (("yesterday", "no full date"), ("2062-12-20", "in the future"), ("2062-12-20T10:00:00Z", "in the future"), ("12.03.2026", "no full date"), ("2026-02-30", "no full date"),
                         ("вчора", "no full date"), ("2026-13-01", "no full date"), ("2026-1-2", "no full date"), ("ask ada@example.com", "no full date")):
            for call in (lambda: self.load(items=self.items(1), captured_at=at), lambda: self.fs({}, captured_at=at), lambda: gwar(at)):
                with self.subTest(at=at):
                    self.assertNotIn(at, self.refuses(call, "'captured_at'", part, "such as 2026-05-04 or 2026-05-04T10:30:00Z"))
            self.refuses(lambda: self.fs({}, {"record": {"captured_at": at}}, captured_at="2026-01-02"), "FamilySearch candidate #2", part)
        for n, at in enumerate(("2026-12-26", "2026-12-26T10:00:00Z", "2026-01-02 09:05", "2026-01-02T10:00:00.123456+02:00", "2026-01-02T10:00:00+02", " 2026-01-02 ", " ", "", None)):
            with self.subTest(at=at):
                self.load(items=self.items(n), captured_at=at)
                stored = self.last("artifact-register.csv")
                self.assertEqual("Capture date not supplied" in stored["reliability_notes"], not (at or "").strip())
                if (at or "").strip():
                    self.assertEqual(stored["captured_at"], at)

    def test_search_key_in_a_note(self) -> None:
        """Q435"""
        self.load()
        row = self.rows("search-log.csv")[0]
        key = json.loads(row["filters"])["key"]
        for filters, new in (
                (row["filters"], False), (key, False), (f"checked; {key}", False),
                (json.dumps({"key": "search_key=0000000000000000", "note": f"same as {key}"}), True), (f"note: not the same as {key}", True),
                (json.dumps({"key": "search_key=0000000000000000", "coverage": {"note": key}}), True), (json.dumps([key]), True), ("", True),
                (json.dumps({"key": 7, "note": key}), True), (f"{key}0", True)):
            with self.subTest(filters=filters):
                self.write("search-log.csv", {**row, "filters": filters})
                self.assertEqual(self.load()["added_search_log"], new)


class TestReportRound13(Folder):
    def put(self, name: str, data: bytes = b"xx") -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def notes(self, body: str, count: int = 1) -> str:
        code, err = self.check(body)
        self.assertEqual((code, err.count("Note: ")), (0, count), err)
        return err

    def test_working_notes_stay_off_the_send_list(self) -> None:
        """Q1281"""
        scan = b"\xff\xd8\xff\xe0" + b"\0" * 40 + b"\xff\xd9"
        self.put("photos/ada.jpg", scan)
        for name in ("SOURCES.md", "sources.md", "notes/SOURCES.md", "photos/README.md", "case/Photos/readme.md"):
            with self.subTest(name=name):
                self.put(name)
                self.assertIn(f"review the link to {name} on line 2: this case file", self.notes(f'<p>Ada\n<a href="{name}">x</a> <a href="photos/ada.jpg">y</a></p>'))
                out = self.run_tool(build_pdf, "--html", self.html, "--check-only")[1]
                self.assertEqual(out.split("folders:\n")[1], "  photos/ada.jpg\n")
        quiet = ("README.md", "sources.html", "my-sources.md", "Quellen.md", "источники.md", "źródła.md", "final-report.pdf", "scans/README.md")
        for name in quiet:
            self.put(name)
        self.quiet(*(f'<a href="{name}">x</a>' for name in quiet), '<a href="https://example.org/SOURCES.md">x</a>')

    def test_register_id_in_the_template(self) -> None:
        """Q1291"""
        self.assertEqual(len(re.findall(r'<tr id="relationship-[^\n]*<Relationship ID> <span class="tag"><Status></span></td></tr>', TEMPLATE)), 4)
        self.assertIn("R-0001", TEMPLATE.split("-->")[0])
        # A prompt that nobody filled stops the export.
        self.assertIn("<Relationship ID>", self.check('<p>Ada\n<Relationship ID></p>')[1])
        body = re.sub(r"<!--.*?-->", "", TEMPLATE, flags=re.S)
        body = re.sub(r'<tr id="relationship-(?!parent-1").*?</tr>', "", body)
        body = body.replace("<Relationship ID>", "R-0001").replace("<Status>", "Possible")
        body = re.sub(r"<(?:[A-Z]|photos/)[^<>\n]*>", "Example", body)
        with tempfile.TemporaryDirectory() as folder:
            case = Path(folder) / "case"
            with redirect_stdout(io.StringIO()):
                audit.init_case(case)
            for name, rows in (("person-register.csv", ({"person_id": "P-0001"}, {"person_id": "P-0002"})), ("relationship-register.csv", ({
                    "relationship_id": "R-0001", "person_a_id": "P-0001", "person_b_id": "P-0002", "relationship_type": "parent-of", "status": "Unresolved"},))):
                with (case / name).open("w", newline="", encoding="utf-8") as stream:
                    writer = csv.DictWriter(stream, fieldnames=audit.REGISTER_SCHEMAS[name])
                    writer.writeheader()
                    writer.writerows(rows)
            for grade, mark, wrong in (("Possible", "maybe", True), ("Unresolved", "no", False)):
                with self.subTest(grade=grade):
                    page = body.replace("Possible", grade).replace('class="tag"', f'class="tag {mark}"')
                    self.assertIn("R-0001 <span", page)
                    (case / "report.html").write_text(page, encoding="utf-8")
                    result = audit.audit_case(case)
                    self.assertEqual(result["summary"]["html_report_checked"], "report.html")
                    found = [e for e in result["errors"] if "R-0001 is 'Possible' in report, but 'Unresolved' in register" in e]
                    self.assertEqual(len(found), int(wrong), result["errors"])
                    self.assertNotRegex(self.check(page)[1], "status mismatch|multiple evidence|empty grade")

    def test_pdf_older_than_the_report(self) -> None:
        """Q1284"""
        pdf = self.html.with_suffix(".pdf")
        body = '<title>Mill</title><p>Ada <a href="report.pdf">PDF</a></p>'
        self.quiet(body)
        self.html.write_text(body, encoding="utf-8")
        pdf.write_bytes(b"%PDF-1.4")

        def run(gap: float, *flags) -> str:
            os.utime(self.html, (1_700_000_000,) * 2)
            os.utime(pdf, (1_700_000_000 + gap,) * 2)
            code, _, err = self.run_tool(build_pdf, "--html", self.html, *(flags or ("--check-only",)))
            self.assertEqual(code, 0)
            return err
        err = run(-86_400)
        self.assertEqual(err.count("Note: "), 1)
        self.assertRegex(err, r"report\.pdf \(2023-11-1\d [0-9:]{8}\) is older than report\.html \(2023-11-1\d [0-9:]{8}\)")
        command = err.split("`")[1]
        self.assertIn(f"--html {leads.shlex.quote(str(self.html))}", command)
        self.assertIn(str(ROOT / "scripts/build_pdf.py"), command)
        self.assertNotIn("--check-only", command)
        # Files that one copy or one export wrote have almost the same time.
        for gap in (0, -1, 60, 86_400):
            with self.subTest(gap=gap):
                self.assertEqual(run(gap), "")
        with patch.object(build_pdf, "find_chrome", return_value="x"), patch.object(build_pdf, "print_pdf", return_value=0), patch.object(build_pdf, "made_here", return_value=True):
            self.assertNotIn("older", run(-86_400, "--chrome", "x"))
        other = self.root / "copy.pdf"
        other.write_bytes(b"%PDF-1.4")
        os.utime(other, (1_600_000_000,) * 2)
        self.assertIn("copy.pdf (2020-", run(60, "--check-only", "--out", other))

    def test_repeated_source_number(self) -> None:
        """Q229"""
        two = '<p>Ada\n<ol class="src"><li value="1" id="source-a">A</li>\n<li value="1" id="source-b">B</li>{}</ol>'
        code, err = self.check(two.format(""))
        self.assertEqual(code, 1)
        self.assertIn("2 sources have the number 1 on lines 2, 3,", err)
        self.assertIn("3 sources have the number 1 on lines 2, 3, 4,", self.check(two.format('\n<li value="1">C</li>'))[1])
        err = self.check(two.format('\n<li>C</li><li value="2">D</li>'))[1]
        self.assertEqual((err.count("the number 1 "), err.count("the number 2 "), err.count("1 more number repeats.")), (1, 0, 1))
        # Two lists can belong to two parts of the report, so a repeat there is a note.
        one = '<ol class="src"><li id="{}">A</li></ol>\n'
        self.assertIn("review the source lists: 2 sources have the number 1 on lines 1, 2,", self.notes(one.format("source-1") + one.format("other-1")))
        self.quiet('<ol class="src"><li>A</li><li>B</li></ol>', '<ol class="src"><li>A</li></ol><ol class="src" start="2"><li>B</li></ol>',
                   '<ol class="src"><li>A<ol><li>x</li><li>y</li></ol></li><li>B</li></ol>', '<ol><li value="1">A</li><li value="1">B</li></ol>',
                   '<ol class="src"><li value="3">A</li><li value="1">B</li><li>C</li></ol>', '<ol class="src" reversed><li>A</li><li>B</li></ol>')

    def test_damaged_letters(self) -> None:
        """Q1081"""
        def damaged(text: str) -> str:
            # A browser reads the five bytes that cp1252 lacks as control characters.
            return "".join(bytes([b]).decode("cp1252") if b not in (0x81, 0x8D, 0x8F, 0x90, 0x9D) else chr(b) for b in text.encode())
        for text in ("ZagÃ³rski", "Кулеш\ufffd", "Å‚", "ZAGÃ“RSKI", *map(damaged, (
                "Łódź", "Józef", "Мельник", "Їжакевич", "Müller", "Größe", "Žižka", "Díez", "García", "Ñuñoa", "Ada’s", "№ 12", "12° east", "Übel", "Özdemir", "מיל", "Κώστας", "Żółć", "a – b", "§ 4", "voilà"))):
            with self.subTest(text=text):
                err = self.notes(f"<p>Ada\n{text}</p>")
                self.assertIn("review the letters on line 2: ", err)
                self.assertNotIn(text, err)
        self.assertIn("on lines 1, 3:", self.notes("<p>ZagÃ³rski\nAda\nKule\ufffd</p>"))
        self.quiet(*(f"<p>{text}</p>" for text in (
            "Zagórski", "pâté", "Żółć, Łódź, Józef Młyński", "Größe, „Spaß“, »Maß«, STRAẞE", "Мельник и Їжакевич", "« CAFÉ », “CAFÉ”, CAFÉ…", "“IRMÃ”, IRMÃ…, «IRMÃ», IRMÃ&nbsp;Ada, MANHÃ–TARDE",
            "Åsa Åberg, “Å”, Å–Ä–Ö, »Ä«, Å’s farm", "Ærø, Ðuro, Ñuñoa, “Ñ”, NACIÓ…, MURIÓ²", "« né… », mamá», à “Vale”", "ÎLE, Ïle, Âge, Â", "2×2, 3 × 4", "ĐORĐE, ÞÓR", "naïve façade", "ÉCOLE–MAIRIE",
            "PERÒ’, È”, À “X”", "IRMÃ&shy;ZINHA, SÃO, MANHÃ&shy;", "LEÕES…", "HÄ“")))

    def test_new_checks_are_fast(self) -> None:
        start = time.process_time()
        for part in ("Ã³", "Ã", "Å‚ ", "×", "\ufffd", "â€", "a", "Ã”", "ä", "Ã\xa0"):
            build_pdf.inspect_html(f"{HEAD}<p>{part * (100_000 // len(part))}</p>", self.html)
        build_pdf.inspect_html(HEAD + "<p>Ã³\n</p>" * 10_000, self.html)
        build_pdf.inspect_html('<ol class="src">' + '<li value="1">A' * 10_000 + "</ol>", self.html)
        # Under 1.5 s on a quiet Mac. The wide limit leaves room for a busy one.
        self.assertLess(time.process_time() - start, 15)

    def test_template_gives_no_new_note(self) -> None:
        """The new checks leave the report template as it was."""
        err = self.check(TEMPLATE)[1]
        for part in ("review the letters", "have the number", "is older"):
            self.assertNotIn(part, err)


if __name__ == "__main__":
    unittest.main()
