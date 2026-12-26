"""Offline checks for report export, report notes, the report template and download warnings."""
from __future__ import annotations

import io
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import build_pdf, hash_artifact  # noqa: E402

TEMPLATE = (ROOT / "assets/report.template.html").read_text(encoding="utf-8")
SOURCES = '\n<ol class="src"><li id="source-1">A</li><li>B</li><li>C</li></ol>'
MADE_HERE = b"%PDF-1.4\n<</Creator (Mozilla/5.0 HeadlessChrome/159.0.0.0)\n/Producer (Skia/PDF m159)>>\n%%EOF\n"
BROWSER = f'''#!/bin/sh
exec "{sys.executable}" "$(dirname "$0")/browser.py" "$@"
'''


class Folder(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.html = self.root / "report.html"
        self.html.write_text("<title>Mill</title><p>Ada Mill</p>", encoding="utf-8")

    def run_tool(self, tool, *args) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = tool.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()

    def check(self, body: str) -> tuple[int, str]:
        """Give the exit code and the messages of --check-only."""
        self.html.write_text(body, encoding="utf-8")
        code, out, err = self.run_tool(build_pdf, "--html", self.html, "--check-only")
        self.assertEqual(out.partition("Send these files")[0], "" if code else "HTML validation passed.\n")
        return code, err

    def quiet(self, *bodies: str) -> None:
        for body in bodies:
            with self.subTest(quiet=body):
                self.assertEqual(self.check(body), (0, ""))

    def browser(self, body: str) -> Path:
        """Write a stand-in browser. `out` is the PDF path and `done` a complete PDF."""
        if os.name == "nt":
            self.skipTest("The stand-in browser is a shell script")
        (self.root / "browser.py").write_text(
            "import os, subprocess, sys, time\nfrom pathlib import Path\n"
            "out = Path([a for a in sys.argv if a.startswith('--print-to-pdf=')][0].partition('=')[2])\n"
            f"here, done = Path(__file__).parent, {MADE_HERE!r}\n"
            "(here / 'pids').open('a').write(f'{os.getpid()}\\n')\n" + body, encoding="utf-8")
        path = self.root / "browser"
        path.write_text(BROWSER, encoding="utf-8")
        path.chmod(0o755)
        return path

    def export(self, browser: Path, *flags) -> tuple[int, str, str, float]:
        start = time.monotonic()
        result = self.run_tool(build_pdf, "--html", self.html, "--chrome", browser, *flags)
        return (*result, time.monotonic() - start)

    def assert_ended(self) -> None:
        for pid in (self.root / "pids").read_text().split():
            for _ in range(40):
                state = subprocess.run(["ps", "-o", "stat=", "-p", pid], capture_output=True, text=True).stdout.strip()
                if not state or state.startswith("Z"):
                    break
                time.sleep(0.05)
            else:
                self.fail(f"process {pid} still runs")

    def assert_no_staging(self) -> None:
        self.assertEqual(list(self.root.glob(".genealogy-pdf-*")), [])


class TestExport(Folder):
    def test_browser_that_does_not_close(self) -> None:
        """Q564"""
        child = "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])"
        browser = self.browser(
            f"child = {child}\n(here / 'pids').open('a').write(f'{{child.pid}}\\n')\n"
            "out.write_bytes(done)\ntime.sleep(60)\n")
        bystander = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(bystander.wait)
        self.addCleanup(bystander.kill)
        code, out, err, took = self.export(browser)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Built PDF", out)
        self.assertLess(took, 15)
        self.assertEqual((self.root / "report.pdf").read_bytes(), MADE_HERE)
        self.assert_ended()
        self.assertIsNone(bystander.poll())
        self.assert_no_staging()

    def test_browser_that_ignores_the_first_signal(self) -> None:
        """Q564"""
        browser = self.browser(
            "import signal\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\nout.write_bytes(done)\ntime.sleep(60)\n")
        with patch.object(build_pdf, "STOP_SECONDS", 0.5):
            code, _, err, took = self.export(browser)
        self.assertEqual((code, err), (0, ""))
        self.assertLess(took, 15)
        self.assert_ended()

    def test_browser_that_writes_in_steps(self) -> None:
        """Q564"""
        browser = self.browser(
            "with out.open('wb') as f:\n"
            "    for part in (done[:20], done[20:-6]):\n"
            "        f.write(part); f.flush(); time.sleep(0.6)\n"
            "    f.write(done[-6:])\ntime.sleep(60)\n")
        self.assertEqual(self.export(browser)[0], 0)
        self.assertEqual((self.root / "report.pdf").read_bytes(), MADE_HERE)

    def test_partial_pdf_is_never_saved(self) -> None:
        """Q564"""
        target = self.root / "report.pdf"
        target.write_bytes(MADE_HERE + b"old")
        for body in ("out.write_bytes(done[:40])\ntime.sleep(60)\n", "out.write_bytes(done[:40])\n",
                     "out.write_bytes(done[:40])\nsys.exit(1)\n", "out.write_bytes(done[5:])\n", "time.sleep(60)\n"):
            with self.subTest(body=body), patch.object(build_pdf, "BROWSER_SECONDS", 1.5):
                code, out, err, _ = self.export(self.browser(body))
                self.assertEqual((code, out), (3, ""))
                self.assertIn("failed to render", err)
                self.assertEqual("within 1.5 seconds" in err, "sleep" in body)
                self.assertEqual(target.read_bytes(), MADE_HERE + b"old")
                self.assert_ended()
                self.assert_no_staging()

    def test_browser_that_exits_with_an_error(self) -> None:
        """Q564"""
        browser = self.browser("out.write_bytes(done)\nsys.exit(9)\n")
        self.assertEqual(self.export(browser)[0], 0)
        self.assertEqual((self.root / "report.pdf").read_bytes(), MADE_HERE)
        code, _, err, _ = self.export(self.browser("print('no display', file=sys.stderr)\nsys.exit(9)\n"))
        self.assertEqual(code, 3)
        self.assertIn("no display", err)

    def test_helper_of_a_closed_browser_ends(self) -> None:
        """Q564"""
        child = "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])"
        browser = self.browser(
            f"child = {child}\n(here / 'pids').open('a').write(f'{{child.pid}}\\n')\nout.write_bytes(done)\n")
        self.assertEqual(self.export(browser)[0], 0)
        self.assert_ended()

    def test_early_end_marker_is_no_complete_pdf(self) -> None:
        """Q564"""
        whole = MADE_HERE + b"1 0 obj\n%%EOF\n"
        browser = self.browser(
            f"whole = {whole!r}\nwith out.open('wb') as f:\n"
            "    f.write(whole[:-6]); f.flush(); time.sleep(1.8)\n    f.write(whole[-6:])\n")
        self.assertEqual(self.export(browser)[0], 0)
        self.assertEqual((self.root / "report.pdf").read_bytes(), whole)

    def test_interrupted_export_ends_the_browser(self) -> None:
        """Q564"""
        browser = self.browser("time.sleep(60)\n")
        tool = subprocess.Popen(
            [sys.executable, str(ROOT / "scripts/build_pdf.py"), "--html", str(self.html), "--chrome", str(browser)],
            stderr=subprocess.DEVNULL)
        for _ in range(200):
            if (self.root / "pids").exists() and (self.root / "pids").read_text().strip():
                break
            time.sleep(0.05)
        tool.send_signal(signal.SIGINT)
        self.assertNotEqual(tool.wait(20), 0)
        self.assert_ended()

    def test_console_that_cannot_print_the_file_name(self) -> None:
        """Q767"""
        browser = self.browser("out.write_bytes(done)\n")
        (self.root / "pypdfium2.py").write_text(
            "class Page:\n"
            "    def render(self, scale): return self\n"
            "    def to_pil(self): return self\n"
            "    def save(self, path): path.write_bytes(b'png')\n"
            "class PdfDocument(list):\n"
            "    def __init__(self, path): super().__init__([Page()])\n", encoding="utf-8")
        for name in ("Отчёт", "Łódź", "Müller"):
            for encoding in ("cp1252", "utf-8"):
                with self.subTest(name=name, encoding=encoding):
                    pages = self.root / f"{name} {encoding}"
                    done = subprocess.run(
                        [sys.executable, str(ROOT / "scripts/build_pdf.py"), "--html", str(self.html), "--chrome",
                         str(browser), "--out", str(self.root / f"{name}.pdf"), "--png-dir", str(pages)],
                        env={**os.environ, "PYTHONIOENCODING": encoding, "PYTHONPATH": str(self.root)},
                        capture_output=True)
                    self.assertEqual((done.returncode, done.stderr), (0, b""))
                    self.assertTrue((self.root / f"{name}.pdf").is_file())
                    self.assertTrue((pages / "page1.png").is_file())
                    if encoding == "utf-8" or name == "Müller":
                        self.assertIn(f"{name}.pdf", done.stdout.decode(encoding))

    def test_pdf_from_another_program_stays(self) -> None:
        """Q768"""
        target = self.root / "scan.pdf"
        browser = self.browser("out.write_bytes(done)\n")
        for other in (b"%PDF-1.4\n/Producer (Scanner 7)\n%%EOF", b"other bytes",
                      b"%PDF-1.4\n/Creator (Mozilla/5.0 Chrome/159.0)\n/Producer (Skia/PDF m159)\n%%EOF"):
            with self.subTest(other=other):
                target.write_bytes(other)
                code, out, err, _ = self.export(browser, "--out", target)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(str(target), err)
                self.assertIn("another name", err)
                self.assertEqual(target.read_bytes(), other)
        self.assertFalse((self.root / "pids").exists())
        target.write_bytes(b"")
        for _ in range(2):
            self.assertEqual(self.export(browser, "--out", target)[0], 0)
        self.assertEqual(target.read_bytes(), MADE_HERE)

    def test_closed_section_is_open_in_the_pdf(self) -> None:
        """Q646"""
        browser = self.browser(
            "(here / 'staged.html').write_bytes((out.parent / 'report.html').read_bytes())\nout.write_bytes(done)\n")
        for tag, wanted in (
            ("<details>", "<details open>"), ('<DETAILS class="x">', '<DETAILS open class="x">'),
            ('<details\nid="a" name="x">', '<details open\nid="a" data-name="x">'),
            ("<details open>", "<details open open>"),
        ):
            with self.subTest(tag=tag):
                body = f"<p>Ada</p>{tag}<summary>Doubt</summary>Born 1879 or 1881</details>"
                self.html.write_text(body, encoding="utf-8")
                self.assertEqual(self.export(browser)[0], 0)
                self.assertTrue((self.root / "staged.html").read_text(encoding="utf-8").endswith(body.replace(tag, wanted)))
                self.assertEqual(self.html.read_text(encoding="utf-8"), body)
        body = '<p class="details" title="details name=x">Ada &lt;details&gt; name="x"</p>'
        self.assertEqual(build_pdf.open_details(body), body)
        start = time.process_time()
        for text in ("<details " * 20_000, "<details" + " " * 20_000, "<details" + " name" * 5_000,
                     "<details name" + " " * 20_000):
            build_pdf.open_details(text)
        self.assertLess(time.process_time() - start, 1)


class TestNotes(Folder):
    def test_plain_number_is_a_review_note(self) -> None:
        """Q759"""
        for text, number in (("born in 18[79]", 79), ("aged [42], weaver", 42), ("house [12]", 12), ("born [12] janvier 1880", 12),
                             ("born [12] Feb. 1880", 12), ("January [12], 1880", 12), ("folio 37 [38]", 38),
                             ("Born 1879 [7]", 7), ("Fact [12].", 12), ("wiek: [42]", 42)):
            with self.subTest(text=text):
                code, err = self.check(f"<p>Ada\n{text}</p>{SOURCES}")
                self.assertEqual(code, 0)
                self.assertRegex(err, rf"^Note: review \[{number}\] on line 2: .* ends at 3\b")
                self.assertEqual(len(err.splitlines()), 1)
        code, err = self.check(f"<p>Fact [7]\naged [42]</p>{SOURCES}")
        self.assertEqual(re.findall(r"\[(\d+)\] on line (\d)", err), [("7", "1"), ("42", "2")])
        self.quiet(*(f"<p>{text}</p>{SOURCES}" for text in (
            "Born 1879 [3]", "[7] lat", "[7] лет", "[7] Jahre alt", "л. [12] об.", "[12] stycznia 1880", "[12] січня 1880",
            "1 [13] января 1879", "p. [42]", "Bl. [23]", "Born [1879]", "[sic]")), "<p>Born 1879 [7]</p>")

    def test_note_does_not_stop_the_pdf(self) -> None:
        """Q759"""
        self.html.write_text(f"<p>born in 18[79]</p>{SOURCES}", encoding="utf-8")
        code, out, err, _ = self.export(self.browser("out.write_bytes(done)\n"))
        self.assertEqual(code, 0)
        self.assertIn("Built PDF", out)
        self.assertIn("review [79]", err)

    def test_citation_with_a_locator(self) -> None:
        """Q764"""
        for text, number in (("Fact [9, f. 14v]", 9), ("Mill parish [9, act 42]", 9), ("Факт [9; л. 12 об.]", 9),
                             ("Fakt [9: str. 4]", 9), ("Fakt [9, S. 4]", 9), ("Факт [9, арк. 3]", 9), ("Fact [7, 9, p. 4]", 9)):
            with self.subTest(text=text):
                code, err = self.check(f"<p>Ada\n{text}</p>{SOURCES}")
                self.assertEqual(code, 1)
                self.assertRegex(err, rf"citation \[{number}\] on line 2 has no source, .* ends at 3\b")
        self.assertEqual(self.check(f"<p>[7, p. 1]\n[8, p. 2]</p>{SOURCES}")[1].count("has no source"), 2)
        # A second number can be a page, an age or a year part, so it gets a note.
        for text, numbers in (("Fact [2, 9]", ["9"]), ("Fact [8; 9]", ["8", "9"]), ("aged [42, weaver]", ["42"]),
                              ("at [12, Long Street]", ["12"]), ("Born [12, 1880]", ["12"])):
            with self.subTest(text=text):
                code, err = self.check(f"<p>{text}</p>{SOURCES}")
                self.assertEqual(code, 0)
                self.assertEqual(re.findall(r"review \[(\d+)\] on line 1", err), numbers)
        self.quiet(*(f"<p>{text}</p>{SOURCES}" for text in (
            "Fact [2, f. 14v]", "Fact [2, 3]", "Fact [2: 14]", "at [12:30]", "Act [12, p. 4]", "л. [12, 13]", "k. [12, 13]",
            "[12, 13] stycznia 1880", "[7, 8] лет", "Bl. [12, 13]", "[1879, May]", "[Anna, 9, f. 2]",
            "<a href='https://example.org/'>[9, p. 4]</a>", "<q>[9, p. 4]</q>")))

    def test_long_brackets_stay_fast(self) -> None:
        """Q764"""
        start = time.process_time()
        for text in ("[9" + ", 9" * 20_000, "[9," + " " * 20_000, "[" * 20_000, "[9, " * 20_000, "[9, p" + "." * 20_000,
                     "&lt;" * 20_000, "&lt;A" + " " * 20_000, "www." * 20_000):
            build_pdf.inspect_html(f"<p>{text}</p>{SOURCES}", self.html, notes=[])
        self.assertLess(time.process_time() - start, 3)

    def test_web_link_without_its_scheme(self) -> None:
        """Q766"""
        for href in ("www.example.org/page", "familysearch.org/ark:/61903/1:1:AB", "www.example.org", "архив.рф/ф-1", "WWW.example.org/a"):
            with self.subTest(href=href):
                code, err = self.check(f'<p>\n<a href="{href}">x</a></p>')
                self.assertEqual(code, 1)
                self.assertIn(f"{href} (link on line 2", err)
                self.assertIn("add https://", err)
        (self.root / "mill.files").mkdir()
        for href in ("notes/missing.html", "mill.files/a.jpg", "missing.html", "../a.org/x", "Акты/акт.jpg", "v1.2/a.html",
                     "Księga.pdf", "file:///gone.org/x"):
            with self.subTest(href=href):
                code, err = self.check(f'<a href="{href}">x</a>')
                self.assertEqual(code, 1)
                self.assertIn(f"missing local file(s): {href} (link on line 1)\n", err)
        self.assertEqual(self.check('<a href="www.a.org/x">x</a>\n<a href="gone.html">y</a>')[1].count("(link on line"), 2)
        self.quiet('<a href="https://www.example.org/page">x</a>')

    def test_paths_tied_to_one_computer(self) -> None:
        """Q566"""
        scan = self.root / "Акт 1.png"
        scan.write_bytes(b"\x89PNG\r\n\x1a\n")
        for url in (scan.as_uri(), str(scan)):
            for tag in (f'<img src="{url}" alt="">', f'<a href="{url}">scan</a>'):
                with self.subTest(tag=tag):
                    code, err = self.check(f"<p>\n{tag}</p>")
                    self.assertEqual(code, 0)
                    self.assertRegex(err, r"^Note: .* on line 2 .*relative path")
                    self.assertIn(url, err)
        both = self.check(f'<img src="{scan}" alt="">\n<a href="{scan}">x</a>')[1]
        self.assertEqual(re.findall(r"line (\d)", both), ["1", "2"])
        self.assertIn("on line 1", self.check('<a href="/gone/a.jpg">x</a>')[1].splitlines()[-1])
        self.quiet('<img src="Акт 1.png" alt=""><a href="%D0%90%D0%BA%D1%82%201.png">x</a>', '<img src="./Акт 1.png" alt="">',
                   '<a href="#top">x</a>', '<a href="https://example.org/a.jpg">x</a>', '<a href="mailto:a@example.org">x</a>',
                   '<img src="data:image/png;base64,/9j/" alt="">')

    def test_escaped_angle_brackets(self) -> None:
        """Q647"""
        self.quiet("<p>Aged &lt;5</p>", "<p>Anna &lt;illegible&gt;, weaver</p>", "<td>&lt;1850</td><td>&gt;1870</td>",
                   "<p>&lt;nieczytelne&gt;</p>", "<p>&lt;неразборчиво&gt;</p>", "<p>&lt;unleserlich&gt;</p>", "<p>&#60;нерозбірливо&#x3E;</p>",
                   "<p>a &lt; b and c &gt; d</p>", '<img src="data:image/png;base64," alt="Aged &lt;5 or &gt;70">',
                   "<p>Ada &lt;ada@example.org&gt;</p>")
        for prompt in ("Status", "Subject Full Name", "domain", "1–2 sentence explanation.", "Name"):
            with self.subTest(prompt=prompt):
                code, err = self.check(f"<p>Aged &lt;5</p><p>&lt;{prompt}&gt;</p>")
                self.assertEqual(code, 1)
                self.assertIn(f"<{prompt}>", err)
        self.assertEqual(self.check('<p title="&lt;Status&gt;">Ada</p>')[0], 1)
        self.assertEqual(self.check("<p>&lt;illegible&gt; <1–2 sentence explanation.></p>")[0], 1)
        self.assertEqual(self.check("<p>&lt;illegible&gt; <Status></p>")[0], 1)
        for text in ("Imię i nazwisko", "Краткое описание", "b"):
            with self.subTest(text=text):
                code, err = self.check(f"<p>\nAda &lt;{text}&gt;</p>")
                self.assertEqual(code, 0)
                self.assertRegex(err, rf"^Note: review <{text}> on line 2")

    def test_escaped_prompt_split_by_formatting(self) -> None:
        """Q647"""
        code, err = self.check("<title>Mill</title><p>&lt;Full <b>Name</b>&gt; &lt;Full Name&gt;</p>")
        self.assertEqual(code, 1)
        self.assertEqual(err.count("<Full Name>"), 1)
        code, err = self.check("<title>Mill</title><p>&lt;Full <b>Name</b>&gt;</p>")
        self.assertEqual(code, 1)
        self.assertIn("unfilled placeholder in formatted text: <Full Name>", err)
        self.assertIn("review <Place of birth> in formatted text",
                      self.check("<title>Mill</title><p>&lt;Place <i>of</i> birth&gt;</p>")[1])
        self.quiet("<title>Mill</title><p>Aged &lt;<b>5</b> and &gt;2</p>")

    def test_image_cut_off_during_download(self) -> None:
        """Q650"""
        png = b"\x89PNG\r\n\x1a\n" + b"\0\0\0\x04IDATabcdCRC!" + b"\0\0\0\0IEND\xaeB`\x82"
        jpeg = b"\xff\xd8\xff\xe1\0\x06\xff\xd9ab\xff\xda\0\x02scan data scan data" + b"\xff\xd9"
        for name, data in (("a.png", png), ("акт.jpg", jpeg)):
            path = self.root / name
            tag = f'<img src="{name}" alt="x">'
            path.write_bytes(data)
            self.quiet(tag)
            path.write_bytes(data + b"\0\0trailer")
            self.quiet(tag)
            for cut in (data[:-2], data[:-9]):
                with self.subTest(name=name, cut=cut):
                    path.write_bytes(cut)
                    code, err = self.check(tag)
                    self.assertEqual(code, 1)
                    self.assertRegex(err, f"image {name} .*[Dd]ownload it again")
        (self.root / "a.png").write_bytes(png[:-9])
        (self.root / "акт.jpg").write_bytes(jpeg[:-9])
        self.assertEqual(self.check('<img src="a.png" alt=""><img src="акт.jpg" alt="">')[1].count("ownload it again"), 2)

    def test_comments_that_remain(self) -> None:
        """Q565"""
        code, err = self.check("<p>Ada</p>\n<!-- secret one -->\n<p>B</p><!-- secret\ntwo -->")
        self.assertEqual(code, 0)
        self.assertRegex(err, r"^Note: 2 HTML comments remain, the first on line 2\b")
        self.assertNotIn("secret", err)
        self.assertRegex(self.check("<!--x--><p>Ada</p>")[1], r"^Note: 1 HTML comment remains, on line 1\b")
        self.quiet("<!doctype html><p>Ada</p>", "<style>/* note */ p { margin:0 }</style><p>Ada</p>", "<p>&lt;!-- shown --&gt;</p>",
                   "<p>A -- B</p>", "<p>Księga -> Müller</p>")


class TestTemplate(unittest.TestCase):
    def test_source_links_name_their_source(self) -> None:
        """Q226"""
        links = re.findall(r'<a href="#source-(\d+)"([^>]*)>\[(\d+)\]</a>', TEMPLATE)
        self.assertGreaterEqual(len(links), 2)
        for target, attrs, shown in links:
            self.assertEqual((attrs, shown), (f' aria-label="Source [{target}]"', target))
        body = f'<a href="#source-1" aria-label="Source [1]">[1]</a>{SOURCES}'
        self.assertEqual(build_pdf.inspect_html(body, Path("report.html")), ([], []))


class TestDownloads(Folder):
    def test_more_scan_formats(self) -> None:
        """Q691"""
        jp2, djvu = b"\0\0\0\x0cjP  \r\n\x87\n\0\0\0\x14ftypjp2 ", b"AT&TFORM\0\0\0\x20DJVUINFO"
        for name, data, kind in (("a.jfif", b"\xff\xd8\xff\xe0", "jpeg"), ("a.jp2", jp2, "jpeg2000"), ("b.JP2", jp2, "jpeg2000"),
                                 ("a.j2k", b"\xff\x4f\xff\x51\0", "jpeg2000"), ("a.djvu", djvu, "djvu"), ("a.djv", djvu, "djvu")):
            with self.subTest(name=name):
                path = self.root / name
                path.write_bytes(data)
                code, out, err = self.run_tool(hash_artifact, path)
                self.assertEqual((code, err), (0, ""))
                self.assertIn(f"[{kind}]", out)
                for text in ("404 Not Found", "Страница не найдена", '{"error":"login"}'):
                    path.write_text(text, encoding="utf-8")
                    code, _, err = self.run_tool(hash_artifact, path)
                    self.assertEqual(code, 1)
                    self.assertIn(f"expects {kind}, but bytes look like other", err)
                path.write_bytes(b"<html>Login</html>")
                self.assertIn("starts with HTML", self.run_tool(hash_artifact, path)[2])
        cut = self.root / "cut.jfif"
        cut.write_bytes(b"\xff\xd8\xff\xda\0\x02" + b"scan" * 9)
        self.assertIn("end marker is missing", self.run_tool(hash_artifact, cut)[2])
        for name, data in (("AT&T.txt", b"AT&T letter"), ("notes.txt", b"FORM 7"), ("a.xyz", b"404")):
            path = self.root / name
            path.write_bytes(data)
            code, out, err = self.run_tool(hash_artifact, path)
            self.assertEqual((code, err), (0, ""))
            self.assertIn("[other]", out)


if __name__ == "__main__":
    unittest.main()
