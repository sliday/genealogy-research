"""Offline checks for report citations, grades, prompts, local files and images."""
from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_pdf  # noqa: E402

TEMPLATE = (ROOT / "assets/report.template.html").read_text(encoding="utf-8")


def problems(source: str) -> list[str]:
    return build_pdf.inspect_html(source, Path("report.html"))[0]


class TestCitations(unittest.TestCase):
    def test_locator_after_the_source_number(self) -> None:
        """Q557"""
        items = '<p id="source-1"></p><p id="source-2"></p>\n'
        self.assertEqual(problems(items + '<a href="#source-1">[2, f. 14v]</a>'),
                         ["citation [2] links to #source-1 on line 2"])
        for label in ("[1, p. 4]", "[1; л. 12 об.]", "[1]", "Act [2]", "[2, 1]", "[2, note"):
            with self.subTest(label=label):
                self.assertEqual(problems(items + f'<a href="#source-1">{label}</a>'), [])

    def test_printed_number_in_the_source_list(self) -> None:
        """Q556"""
        link = '<a href="#source-2">[2]</a>\n'
        wrong = '<ol class="src"><li id="source-1">A<li id="source-3">C<li id="source-2">B</ol>'
        self.assertEqual(problems(link + wrong), [
            "citation [2] on line 1 opens #source-2, printed as number 3. "
            "Put the source list in number order"])
        inside = '<ol class="src"><li><span id="source-2">B</span></li><li>C</li></ol>'
        self.assertIn("printed as number 1", problems(link + inside)[0])
        for good in (
            '<ol class="src"><li id="source-1">A<ul><li>note<li>note</ul><li id="source-2">B</ol>',
            '<ol class="src" start="2"><li id="source-2">B</ol>',
            '<ol class="src"><li id="source-1">A<li value="2" id="source-2">B</ol>',
            '<ol class="src" reversed><li>A<li id="source-2">B<li>C</ol>',
            '<ul class="src"><li id="source-2">B</ul>',
        ):
            with self.subTest(good=good):
                self.assertEqual(problems(link + good), [])


class TestPromptsAndGrades(unittest.TestCase):
    def test_every_template_prompt_fails_alone(self) -> None:
        """Q555"""
        body = re.sub(r"<!--.*?-->|<style>.*?</style>", "", TEMPLATE, flags=re.S)
        prompts = {p for p in re.findall(r"<[^<>\n]+>", body) if re.match(r"<[A-Z0-9]", p)}
        self.assertGreater(len(prompts), 40)
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                self.assertTrue(problems(f"<p>{prompt}</p>"))
        self.assertIn("on line 2", problems("<p>\n<Caption provenance, and dating.></p>")[0])
        self.assertEqual(problems('<details open><summary>A</summary></details><ol reversed></ol>'
                                  '<p hidden data-act></p><img src="data:image/png;base64," alt>'), [])

    def test_grade_color(self) -> None:
        """Q558"""
        for label, color, right in (("Possible", "ok", "maybe"), ("Disproven", "ok", "no"),
                                    ("Proven", "maybe", "ok"), ("Unresolved", "maybe", "no")):
            with self.subTest(label=label):
                self.assertEqual(
                    problems(f'<p>\n<span class="tag {color}"><b>{label}</b></span></p>'),
                    [f"grade {label!r} on line 2 has the color class {color!r}; use {right!r}"])
        self.assertEqual(problems(
            '<span class="tag ok">Возможно</span><span class="tag">Possible</span>'
            '<span class="tag ok">Probable</span><span class="tag maybe">possible</span>'
            '<span class="ok">Possible</span><span class="tag no">Not yet possible</span>'), [])


class TestLocalFiles(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def check(self, source: str) -> tuple[list[str], list[str]]:
        return build_pdf.inspect_html(source, self.root / "report.html")

    def test_links_to_missing_scans(self) -> None:
        """Q560"""
        self.assertEqual(self.check('<p>\n<a href="scans/act-12.jpg#p1">scan</a></p>'),
                         ([], ["scans/act-12.jpg#p1 (link on line 2)"]))
        (self.root / "Акт 12.jpg").write_bytes(b"\xff\xd8\xff")
        uri = (self.root / "Акт 12.jpg").as_uri()
        self.assertEqual(self.check(
            f'<a href="Акт%2012.jpg#p">a</a><a href="{uri}">b</a><a href="https://example.org/x">c</a>'
            '<a href="mailto:a@example.org">d</a><a href="?q=1">e</a><a href=".">f</a>'
            '<a href="report.pdf">this report as PDF</a>'), ([], []))

        self.assertEqual(self.check('<a href="FILE:gone.jpg">x</a>')[1], ["FILE:gone.jpg (link on line 1)"])
        source = '<a href="family.pdf">PDF</a>'
        self.assertEqual(len(self.check(source)[1]), 1)
        self.assertEqual(build_pdf.inspect_html(source, self.root / "report.html", self.root / "family.pdf"), ([], []))

    def test_missing_alt_text(self) -> None:
        """Q227"""
        (self.root / "a.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        self.assertEqual(self.check('<p>\n<img src="a.png"></p>')[0], [
            'image without alt text on line 2: a.png. Describe it, or use alt="" for decoration'])
        for attr in ('alt=""', 'alt="Act 12"', 'aria-label="Act 12"'):
            with self.subTest(attr=attr):
                self.assertEqual(self.check(f'<img src="a.png" {attr}>'), ([], []))

    def test_images_that_browsers_cannot_show(self) -> None:
        """Q559"""
        bad = {"a.tif": b"II*\0rest", "b.tif": b"MM\0*rest", "c.jp2": b"\0\0\0\x0cjP  \r\n\x87\n",
               "d.jpg": b"", "e.jpg": b"\xef\xbb\xbf\n<!-- x -->\n<!DOCTYPE HTML><html>",
               "f.jpg": b"%PDF-1.4", "g.jpg": b"\0\0\0\x18ftypheic",
               "h.jpg": b"\0\0\0\x18ftypmif1\0\0\0\0mif1heic", "i.jpg": b"<body>Login</body>"}
        for name, data in bad.items():
            with self.subTest(name=name):
                (self.root / name).write_bytes(data)
                errors, missing = self.check(f'<img src="{name}" alt="x">')
                self.assertEqual((len(errors), missing), (1, []))
                self.assertIn(name, errors[0])
        self.assertIn("Convert a copy to JPEG or PNG", self.check('<img src="a.tif" alt="x">')[0][0])
        good = {"a.jpg": b"\xff\xd8\xff\xe0", "b.png": b"\x89PNG\r\n\x1a\n",
                "c.svg": b'<?xml version="1.0"?><!-- <html> --><svg>', "d.webp": b"RIFF\0\0\0\0WEBP",
                "e.avif": b"\0\0\0\x18ftypmif1\0\0\0\0mif1avif"}
        for name, data in good.items():
            with self.subTest(name=name):
                (self.root / name).write_bytes(data)
                self.assertEqual(self.check(f'<img src="{name}" alt="x">'), ([], []))

    def test_photo_caption_stays_with_its_figure(self) -> None:
        """Q364"""
        rule = re.search(r"^\.photos figure \{([^}]*)\}", TEMPLATE, re.M)
        self.assertIn("break-inside:avoid", rule[1])


if __name__ == "__main__":
    unittest.main()
