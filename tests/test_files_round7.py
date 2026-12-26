"""Offline checks for lead imports, report export, the report template and download warnings."""
from __future__ import annotations

import csv
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import build_pdf, evidence_audit, hash_artifact, register_search as leads  # noqa: E402

TEMPLATE = (ROOT / "assets/report.template.html").read_text(encoding="utf-8")


def problems(source: str) -> list[str]:
    return build_pdf.inspect_html(source, Path("report.html"))[0]


class Folder(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def run_tool(self, tool, *args) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = tool.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()


class TestDownloads(Folder):
    def warning(self, name: str, data: bytes) -> str | None:
        path = self.root / name
        path.write_bytes(data)
        return hash_artifact.inspect_file(path)["warning"]

    def test_login_page_after_an_xml_declaration(self) -> None:
        """Q692"""
        doctype = b'<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Strict//EN" "x.dtd">\n<html>Login</html>'
        for lead in (b'<?xml version="1.0"?>', b'\xef\xbb\xbf<?xml version="1.0" encoding="UTF-8"?>\n<!-- x -->\n',
                     b'<?xml version="1.0"?>\n<?xml-stylesheet href="a.css"?>\n'):
            for suffix in ("csv", "ged", "txt", "xml", "jp2"):
                with self.subTest(lead=lead, suffix=suffix):
                    self.assertIn("starts with HTML", self.warning(f"x.{suffix}", lead + doctype))
        head = b'<?xml version="1.0" encoding="UTF-8"?>\n'
        for body in (b'<alto xmlns="http://www.loc.gov/standards/alto/ns-v4#"><html/></alto>',
                     b"<PcGts><Page/></PcGts>", b"<!-- <html> --><TEI/>", b"<html5data/>",
                     "<акт><html/></акт>".encode(), "<Księga/>".encode(), "<Bücher/>".encode()):
            with self.subTest(body=body):
                self.assertIsNone(self.warning("x.xml", head + body))
        self.assertIsNone(self.warning("x.xhtml", head + doctype))
        self.assertIsNone(self.warning("x.svg", head + b"<svg/>"))
        self.assertEqual(hash_artifact.detect_kind(head + b"<alto/>"), "html/xml")

    def test_warning_names_its_file(self) -> None:
        """Q690"""
        bad, page, good = self.root / "акт 1.jpg", self.root / "b.csv", self.root / "good.txt"
        bad.write_bytes(b"")
        page.write_bytes(b"<html>Login</html>")
        good.write_text("Anna", encoding="utf-8")
        code, out, err = self.run_tool(hash_artifact, bad, page, good)
        self.assertEqual(code, 1)
        lines = err.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0], f"  WARNING: {bad}: file is empty (0 bytes)")
        self.assertIn(f"WARNING: {page}: The .csv file", lines[1])
        self.assertEqual(len(out.splitlines()), 3)
        record = json.loads(self.run_tool(hash_artifact, bad, "--json")[1])
        self.assertEqual(record["warning"], "file is empty (0 bytes)")

    def test_names_on_an_older_console(self) -> None:
        """Q675"""
        names = ("стр_1.txt", "księga.txt", "Gebühr.txt", "a\U0001f600.txt")
        for name in names:
            (self.root / name).write_text(name, encoding="utf-8")

        def run(encoding: str, *flags: str) -> bytes:
            done = subprocess.run(
                [sys.executable, str(ROOT / "scripts/hash_artifact.py"), *names, *flags],
                cwd=self.root, env={**os.environ, "PYTHONIOENCODING": encoding}, capture_output=True)
            self.assertEqual((done.returncode, done.stderr), (0, b""))
            return done.stdout
        text = run("cp1252").decode("cp1252")
        self.assertIn(r"\u0441\u0442\u0440_1.txt", text)
        self.assertIn("Gebühr.txt", text)
        for encoding in ("cp1252", "cp866", "utf-8"):
            rows = json.loads(run(encoding, "--json").decode(encoding))
            self.assertEqual([r["file"] for r in rows], list(names))
        self.assertIn("стр_1.txt", run("utf-8", "--json").decode("utf-8"))


class TestExport(Folder):
    def setUp(self) -> None:
        super().setUp()
        self.html = self.root / "report.html"
        self.html.write_text("<title>Mill</title><p>Ada Mill</p>", encoding="utf-8")

    def test_output_path_must_be_a_pdf_file(self) -> None:
        """Q645"""
        for name in ("scan.png", "draft.html", "report", "Акт.jpg"):
            (self.root / name).write_bytes(b"keep")
        (self.root / "outdir").mkdir()
        (self.root / "dir.pdf").mkdir()
        with patch.object(build_pdf, "find_chrome", return_value="chrome"), \
                patch.object(build_pdf, "print_pdf", return_value=3) as render:
            for name, hint in (("scan.png", "scan.pdf"), ("draft.html", "draft.pdf"), ("report", "report.pdf"),
                               ("Акт.jpg", "Акт.pdf"), ("tree.2026-12-26", "tree.2026-12-26.pdf"),
                               ("outdir", "outdir"), ("dir.pdf", "folder")):
                with self.subTest(name=name):
                    code, _, err = self.run_tool(build_pdf, "--html", self.html, "--out", self.root / name)
                    self.assertEqual(code, 2)
                    self.assertIn(name, err)
                    self.assertIn(hint, err)
            render.assert_not_called()
            for name in ("scan.png", "draft.html", "report", "Акт.jpg"):
                self.assertEqual((self.root / name).read_bytes(), b"keep")
            for name in ("report.pdf", "Raport.PDF", "new/Семья.pdf", "Stammbaum v1.2.pdf"):
                with self.subTest(name=name):
                    self.assertEqual(self.run_tool(build_pdf, "--html", self.html, "--out", self.root / name)[0], 3)
            self.assertEqual(self.run_tool(build_pdf, "--html", self.html)[0], 3)
            self.assertEqual(render.call_count, 5)
        self.assertEqual(self.run_tool(build_pdf, "--html", self.html, "--check-only")[0], 0)

    def test_link_to_a_scan_is_not_an_output_path(self) -> None:
        """Q645"""
        scan, link = self.root / "scan.png", self.root / "report.pdf"
        scan.write_bytes(b"keep")
        try:
            link.symlink_to(scan)
        except OSError as exc:
            self.skipTest(str(exc))
        with patch.object(build_pdf, "find_chrome", return_value="chrome"), \
                patch.object(build_pdf, "print_pdf", return_value=3) as render:
            for flags in ([], ["--out", link]):
                self.assertEqual(self.run_tool(build_pdf, "--html", self.html, *flags)[0], 2)
            render.assert_not_called()

    def test_file_without_html_content(self) -> None:
        """Q648"""
        for text in ("", " \n", "# hi [Status]", "# Mill\n\nBorn 1879<br>Vale", "<!-- draft -->",
                     "<title>Mill</title>", "<html><body>\n</body></html>", "Род Мельник", "Księga"):
            with self.subTest(text=text):
                self.html.write_text(text, encoding="utf-8")
                code, out, err = self.run_tool(build_pdf, "--html", self.html, "--check-only")
                self.assertEqual((code, out), (1, ""))
                self.assertIn("no HTML content", err)
        for text in ("<p>Ada</p>", "Ada <b>Mill</b>", "<h1>Род Мельник</h1>", "<li>Księga", "<td>Bücher",
                     '<img src="data:image/png;base64," alt="">'):
            with self.subTest(text=text):
                self.assertEqual(problems(text), [])

    def test_blank_title(self) -> None:
        """Q228"""
        for title in ("", " \n ", "&nbsp;"):
            with self.subTest(title=title):
                errors = problems(f"<html>\n<title>{title}</title><p>Ada</p>")
                self.assertEqual(len(errors), 1)
                self.assertIn("empty <title> on line 2", errors[0])
        prompt = problems("<title><Full Name></title><p>Ada</p>")
        self.assertIn("placeholder", " ".join(prompt))
        self.assertNotIn("empty", " ".join(prompt))
        for good in ("<p>Ada</p>", "<title>Род Мельник</title><p>A</p>", "<title>Młyn</title><p>A</p>",
                     "<title>Müller &amp; Co</title><p>A</p>"):
            with self.subTest(good=good):
                self.assertEqual(problems(good), [])

    def test_error_message_saved_as_an_image(self) -> None:
        """Q649"""
        def check(name: str, data: bytes) -> list[str]:
            (self.root / name).write_bytes(data)
            return build_pdf.inspect_html(f'<img src="{name}" alt="x">', self.html)[0]
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"/>'
        for data in (b"404 Not Found", b'{"error":"login"}', "Страница не найдена".encode(), b"\0\0\0\0",
                     b"<Error><Code>AccessDenied</Code></Error>", b"See <svg> here", b"\x1f\x8b\x08\0"):
            with self.subTest(data=data):
                errors = check("err.jpg", data)
                self.assertEqual(len(errors), 1)
                self.assertRegex(errors[0], "err.jpg .*no image")
        self.assertIn("web page", check("e.jpg", b'<?xml version="1.0"?>\n<!DOCTYPE html><html>' + svg)[0])
        for name, data in {
            "a.jpg": b"\xff\xd8\xff\xe1", "b.png": b"\x89PNG\r\n\x1a\n", "c.gif": b"GIF89a", "d.gif": b"GIF87a",
            "e.webp": b"RIFF\0\0\0\0WEBPVP8 ", "f.bmp": b"BM\x3a\0\0\0\0\0", "g.ico": b"\0\0\1\0\1\0",
            "h.avif": b"\0\0\0\x1cftypavif", "i.svg": svg, "j.svg": b"\xef\xbb\xbf\n<!-- " + b"x" * 5000 + b" -->" + svg,
            "k.svg": '<?xml version="1.0" encoding="UTF-16"?><svg/>'.encode("utf-16"),
            "l.svg": b'<!DOCTYPE svg PUBLIC "x" "y"><svg:svg xmlns:svg="http://www.w3.org/2000/svg"/>',
        }.items():
            with self.subTest(name=name):
                self.assertEqual(check(name, data), [])

    def test_plain_citation_beyond_the_source_list(self) -> None:
        """Q654. Such a number can also be supplied text, so it gives a note (Q759)."""
        def problems(source: str) -> list[str]:
            notes: list[str] = []
            self.assertEqual(build_pdf.inspect_html(source, Path("report.html"), notes=notes), ([], []))
            return notes
        sources = '\n<ol class="src"><li id="source-1">Act 1, [12] leaves</ol>'
        errors = problems("<p>Ada\nBorn 1879 [7]</p>" + sources)
        self.assertEqual(len(errors), 1)
        self.assertRegex(errors[0], r"\[7\] on line 2\b.* ends at 1\b")
        for bad in ("Born <b>1879</b><sup>[2]</sup>", "Ur. 1879 [7] we wsi", "Родился в 1879 г. [7].",
                    "Geboren 1879 [1][7]", "Жил [7] с женой", "Aged 22 [7] at the time",
                    "The text [7] may name Ada", "Запись [7] - отец"):
            with self.subTest(bad=bad):
                self.assertEqual(len(problems(f"<p>{bad}</p>" + sources)), 1)
        for good in ("Born 1879 [1]", "Born [1879]", "Act [112]", "Died [18]79", "Fol. [7]", "л. [12] об.",
                     "k. [14]", "Bl. [23]", "1 [13] января 1879", "1 [13] stycznia 1879", "14 [2] Januar 1879",
                     "January 1 [13], 1879", "w wieku [7] lat", "[7] лет", "[7] Jahre alt", "[12] л.", "[24] s.",
                     "[7] January 1879", "[7]. Januar 1879", "[7] May 1879", "[7] stycznia", "[7] мая", "[7]-летняя дочь",
                     "[7] maii 1779", "1 [13] <i>stycznia</i> 1879", "Aged [7] <span>years</span>", "[sic]",
                     '<a href="https://example.org/">[7]</a>', "<blockquote>Line [7]</blockquote>"):
            with self.subTest(good=good):
                self.assertEqual(problems(f"<p>{good}</p>" + sources), [])
        for listing in ("", '<ul class="src"><li>A</ul>', '<ol><li>A</ol>', '<ol class="src" start="7"><li>A</ol>',
                        '<ol class="src" reversed><li>A</ol>', '<ol class="src"><li>A<li value="7">B</ol>'):
            with self.subTest(listing=listing):
                self.assertEqual(problems("<p>Born 1879 [7]</p>" + listing), [])


class TestTemplate(unittest.TestCase):
    def test_page_numbers(self) -> None:
        """Q652"""
        page = re.search(r"@page \{(.*?)\n\}", TEMPLATE, re.S)
        self.assertRegex(page[1], r'@bottom-right \{[^}]*content:"Page " counter\(page\) " of " counter\(pages\)')
        self.assertIn("size:A4; margin:16mm 17mm", page[1])

    def test_source_addresses_print(self) -> None:
        """Q653"""
        screen, printed = TEMPLATE.split("@media print {")
        self.assertIn('.src a[href^="http" i]::after { content:" (" attr(href) ")"', printed)
        self.assertNotIn("attr(href)", screen)


class TestImports(Folder):
    def setUp(self) -> None:
        super().setUp()
        self.case = self.root / "case"
        self.input = self.root / "export.json"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(evidence_audit.init_case(self.case), 0)

    def load(self, path: Path | None = None, **data) -> dict[str, str]:
        path = path or self.input
        path.write_text(json.dumps(
            {"source": "manual", "source_or_domain": "Mill Archive", "query": "Ada", "items": [], **data}),
            encoding="utf-8")
        leads.register(self.case, path, "Check the index")
        return self.rows("search-log.csv")[-1]

    def rows(self, name: str) -> list[dict[str, str]]:
        with (self.case / name).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    def test_unknown_top_level_fields(self) -> None:
        """Q636"""
        before = {p: p.read_bytes() for p in self.case.rglob("*") if p.is_file()}
        with self.assertRaises(leads.RegisterError) as ctx:
            self.load(language_locale="pl", next_step="Read 1873", notes="hey")
        self.assertIn("unknown fields: language_locale, next_step, notes. Accepted fields: blocked, ",
                      str(ctx.exception))
        self.assertEqual({p: p.read_bytes() for p in self.case.rglob("*") if p.is_file()}, before)
        row = self.load(coverage={"complete": True, "note": "Księga"}, blocked="логин", captured_at="2026-01-02",
                        query={"Ort": "Mühle"})
        self.assertEqual(row["result_status"], "blocked")
        self.load(source="gwar", hits=[], notes="kept in other exports", coverage={"complete": True})

    def test_ark_forms(self) -> None:
        """Q639"""
        def url(ark: str) -> str:
            return leads.fs_items({"candidates": [{"rid": "7", "record": {
                "persons": {"p": {"name": "Ada", "ark": ark}}}}]})[0]["source_url_or_path"]
        link = "https://www.familysearch.org/ark:/61903/1:1:ABCD-124"
        for ark in ("ark:/61903/1:1:ABCD-124", "/ark:/61903/1:1:ABCD-124", "ark:61903/1:1:ABCD-124",
                    "1:1:ABCD-124", " 1:1:ABCD-124 ", "ABCD-124", link,
                    *(p + "familysearch.org/ark:/61903/1:1:ABCD-124"
                      for p in ("", "www.", "http://", "http://www.", "https://", "HTTPS://WWW."))):
            with self.subTest(ark=ark):
                self.assertEqual(url(ark), link)
        self.assertEqual(url("http://familysearch.org/ark:/61903/3:1:S3HY-6?i=5&cc=1"),
                         "https://www.familysearch.org/ark:/61903/3:1:S3HY-6?i=5&cc=1")
        self.assertEqual(url(link + "?lang=pl"), link + "?lang=pl")
        for other in ("https://example.org/ark:/61903/1:1:ABCD-124", "ark:/12148/btv1b8449691v", ""):
            with self.subTest(other=other):
                self.assertEqual(url(other), "")

    def test_next_step_fits_the_result(self) -> None:
        """Q637, Q734"""
        item = [{"id": "1", "source_title": "Act 1"}]
        present = "Verify originals, disambiguate candidates, and assign independence_group."
        for extra, status, words in (
            ({"coverage": {"complete": True}}, "not-found", "coverage.*another source"),
            ({}, "partial", "coverage"),
            ({"blocked": "login"}, "blocked", "blocker"),
        ):
            with self.subTest(status=status):
                row = self.load(**extra)
                self.assertEqual(row["result_status"], status)
                self.assertRegex(row["next_step"], words)
                self.assertNotIn("candidates", row["next_step"])
                # A lead from an incomplete search needs both steps (Q734).
                both = self.load(items=item, **extra)
                missing = both["result_status"] in {"partial", "blocked"}
                self.assertEqual(both["next_step"], f"{present} {row['next_step']}" if missing else present)

    def test_second_import_after_a_long_transcription(self) -> None:
        """Q542"""
        self.addCleanup(csv.field_size_limit, csv.field_size_limit(131_072))
        self.load(items=[{"id": "1", "source_title": "Act 1", "summary": "Акт " * 35_000}])
        csv.field_size_limit(131_072)
        self.load(query="Jan", items=[{"id": "2", "source_title": "Act 2"}])
        self.assertEqual(len(self.rows("artifact-register.csv")), 2)

    def test_input_path_stays_private(self) -> None:
        """Q640"""
        filters = json.loads(self.load()["filters"])
        self.assertEqual(filters["input"], "export.json")
        self.assertRegex(filters["sha256"], "^[0-9a-f]{64}$")
        self.assertNotIn(str(self.root), json.dumps(filters))
        inside = self.case / "sources" / "Акт 1.json"
        self.assertEqual(json.loads(self.load(inside, query="Jan")["filters"])["input"], "sources/Акт 1.json")
        self.load(inside, query="Jan")
        self.assertEqual(len(self.rows("search-log.csv")), 2)


if __name__ == "__main__":
    unittest.main()
