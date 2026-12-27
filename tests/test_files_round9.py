"""Offline checks for report links, citations and grades, PDF links and cut downloads."""
from __future__ import annotations

import io
import re
import struct
import time
import unittest
import zipfile

from tests.test_files_round8 import SOURCES, Folder, build_pdf, hash_artifact

PNG = b"\x89PNG\r\n\x1a\n\0\0\0\0IEND\xaeB`\x82"


class TestReportChecks(Folder):
    def fails(self, body: str, *parts: str) -> str:
        code, err = self.check(body)
        self.assertEqual(code, 1, body)
        for part in parts:
            self.assertIn(part, err)
        return err

    def notes(self, body: str) -> list[str]:
        code, err = self.check(body)
        self.assertEqual(code, 0, err)
        return err.splitlines()

    def test_problems_name_their_line(self) -> None:
        """Q561"""
        err = self.fails(
            '<title>Mill</title>\n<p>Ada\n <Status></p>\n<script>x</script>\n<img src="gone.jpg" alt="">\n'
            '<p>a &amp; b\nc <1–2 sentence\nexplanation.></p><p title="<Name>">x</p><p><1–2 sentence explanation.></p>',
            "unsupported tag on line 3: <Status>", "forbidden on line 4: <script>", "gone.jpg (image on line 5)",
            "<1–2 sentence explanation.> on lines 7, 8", "attribute title on line 8: <Name>")
        self.assertEqual(err.count("gone.jpg"), 1)
        err = self.fails('<img src="a.jpg" alt="">\n<img src="b.jpg" alt=""><img src="" alt="">\n<img src="a.jpg" alt="">')
        self.assertEqual(re.findall(r"(\S+|<empty src>) \(image on line (\d)\)", err),
                         [("a.jpg", "1"), ("b.jpg", "2"), ("<empty src>", "2"), ("a.jpg", "3")])
        # An escaped bracket elsewhere sends the text through a second reading.
        self.fails("<p>Aged &lt;5</p>\n<p>\n<1 short note></p>", "<1 short note> on line 3")
        self.quiet("<p>Aged &lt;5</p>", "<p>Łucja, 3 > 2</p>")

    def test_number_in_a_superscript_link(self) -> None:
        """Q860"""
        self.fails('<p>\n<sup><a href="#source-2">1</a></sup></p>' + SOURCES.replace("<li>B", '<li id="source-2">B'),
                   "citation [1] links to #source-2 on line 2")
        two = '<ol class="src"><li id="source-1">A</li><li id="source-2">B</li></ol>'
        err = self.fails('<sup><a href="#source-1">9</a>, <a href="#source-2"> 1 </a></sup>' + two)
        self.assertEqual(re.findall(r"citation \[(\d)\] links to #source-(\d)", err), [("9", "1"), ("1", "2")])
        self.fails('<a href="#source-1">[1]</a> Born at the mill.<sup><a href="#source-1">2</a></sup>' + two, "[2] links to #source-1")
        self.fails('<p>Sources:<sup><a href="#source-2">1</a></sup></p>' + two, "[1] links to #source-2")
        self.fails('<p>Born 1879,<sup>[<a href="#source-2">1</a>]</sup></p>' + two, "[1] links to #source-2")
        self.quiet(*(body + two for body in (
            '<sup><a href="#source-1">1</a>, <a href="#source-2">2</a></sup>', '<sup><a href="#source-2">register 1</a></sup>',
            '<sup><a href="#source-2">стр. 1</a></sup>', '<sup><a href="#source-1">14v</a></sup>',
            'In <a href="#source-1">1879</a>', '<sup>s. <a href="#source-1">14</a></sup>', '<sup>[1, <a href="#source-1">14</a>]</sup>',
            '<sup>1:<a href="#source-1">14</a></sup>', 'r. 18<sup>79</sup> <a href="#source-1">12</a>',
            '<sup><a href="https://example.org/#source-2">1</a></sup>',
            '<sup><a href="#source-1">[1]</a>, <a href="#source-1">14</a></sup>', '<sup><a href="#source-1">[1]</a> <a href="#source-1">14</a></sup>',
            '<a href="#source-1">[1]</a><sup><a href="#source-1">14</a></sup>', '<sup>[1], <a href="#source-1">14</a></sup>',
            'p. <sup><a href="#source-1">14</a></sup>', 'стр.<sup><a href="#source-1">14</a></sup>',
            '<sup>[<a href="#source-1">1</a>, <a href="#source-1">14</a>]</sup>', '<sup><i>p.</i> <a href="#source-1">14</a></sup>')))

    def test_grade_without_a_color(self) -> None:
        """Q861"""
        for label, color in (("Unresolved", "no"), ("Proven", "ok"), ("possible", "maybe"), ("<b>Disproven</b>", "no")):
            with self.subTest(label=label):
                notes = self.notes(f'<p>\n<span class="tag">{label}</span></p>')
                self.assertEqual(len(notes), 1)
                self.assertRegex(notes[0], rf"^Note: .*on line 2: .*{color!r}")
        self.assertEqual(len(self.notes('<a class="tag" href="#top">Possible</a> <span class="tag">Proven</span>')), 2)
        # A wrong color inside a plain tag still fails.
        self.fails('<div class="tag">\n<span class="tag ok">Possible</span></div>', "line 2 has the color class 'ok'")
        self.quiet('<span class="tag ok">Proven</span>', '<span class="tag">Potwierdzone</span>', '<span class="tag">Возможно</span>',
                   '<span class="tag">Неможливо довести</span>', '<span class="tag">Wahrscheinlich</span>',
                   '<span class="tag">Not yet proven</span>', '<span class="tag">Possible father</span>', "<span>Proven</span>",
                   '<span class="tag ok"><span class="tag">Proven</span></span>', '<span class="tag" style="color:#285d39">Proven</span>',
                   '<span class="tag proven">Proven</span>')

    def test_spoken_source_number(self) -> None:
        """Q862"""
        link = '<p>\n<a href="#source-1" aria-label="{}">{}</a></p>' + SOURCES
        for label in ("Source [2]", "Источник [2]", "Źródło [2, k. 14]", "Quelle [2]"):
            with self.subTest(label=label):
                self.fails(link.format(label, "[1]"), "line 2", "[1]", label)
        self.fails('<sup><a href="#source-1" aria-label="Source [2]">1</a></sup>' + SOURCES, "Source [2]")
        two = '<a href="#source-1" aria-label="Source [2]">[1]</a>\n<a href="#source-1" aria-label="Source [3]">[1]</a>'
        self.assertEqual(self.fails(two + SOURCES).count("aria-label"), 2)
        # The number may be a folio here.
        for label in ("Folio [12]", "Act 5 [2] of the register"):
            with self.subTest(label=label):
                self.assertRegex(self.notes(link.format(label, "[1]"))[0], r"^Note: review .*line 2")
        self.quiet(*(link.format(label, "[1]") for label in (
            "Source [1]", "Источник [1]", "Джерело [1]", "Quelle [1]", "Źródło", "Source 1", "Birth record [1879]", "[sic]",
            "Source [1], folio [12]", "")), link.format("Source [2]", "register"))

    def test_spoken_list_of_sources(self) -> None:
        """A spoken label that names several sources"""
        body = '<a href="#source-1" aria-label="Sources [%s]">[1]</a>' + SOURCES
        self.quiet(*(body % said for said in ("2, 1", "3; 2, 1", "1, 2", "2 , 1")))
        self.assertEqual(len(self.notes(body % "2, 3")), 1)
        self.fails(body % "2, f. 1", "names another source")

    def test_links_that_lead_nowhere(self) -> None:
        """Q863"""
        for tag in ('<a href="">open the scan</a>', '<a href="#">register</a>', "<a>act 14</a>", '<a href=" ">акт</a>',
                    '<a class="x">akt</a>'):
            with self.subTest(tag=tag):
                notes = self.notes(f"<p>\n{tag}</p>")
                self.assertEqual(len(notes), 1)
                self.assertRegex(notes[0], "^Note: .*link on line 2: ")
        self.assertEqual(len(self.notes('<a href="">a</a><a>b</a>')), 2)
        self.quiet('<a name="act"></a>Act', '<a id="act">Act</a>', '<a href="#top">Up</a>', '<a href="https://example.org/">x</a>',
                   '<a href="mailto:a@example.org">x</a>', '<a aria-current="page">Family</a>', '<a href="#:~:text=Birth">x</a>',
                   '<a href="?q=1">x</a>')

    def test_more_locator_words(self) -> None:
        """Q864"""
        two = '<ol class="src"><li>A</li><li>B</li></ol>'
        for text in ("nr 45", "no. 45", "№ 45", "№45", "item 4", "vol. 3", "poz. 4", "ark. 3", "img 7", "p. 3", "л. 3об.", "no 45"):
            with self.subTest(text=text):
                self.fails(f"<p>\n[12, {text}]</p>{two}", "citation [12] on line 2 has no source")
        self.assertEqual(self.fails(f"<p>[12, nr 45] [13, poz. 4]</p>{two}").count("has no source"), 2)
        for text in ("[12, illegible]", "[42, no children]", "[42, no 2nd wife]", "[12, nr domu]", "[12, volume lost]",
                     "[12, архив]", "[12, Nora 3]", "[12, items]"):
            with self.subTest(text=text):
                self.assertEqual(len(self.notes(f"<p>{text}</p>{two}")), 1)
        self.quiet(*(f"<p>{text}</p>{two}" for text in (
            "[12] years old", "vol. [12]", "poz. [12]", "ark. [12]", "№ [12]", "Nr [12]", "[2, nr 45]", "[2, № 45]")))

    def test_remote_images_in_attributes(self) -> None:
        """Q563"""
        for tag in ('<div style="background:url(https://example.org/a.png)">x</div>', "<p style='background: URL( \"//example.org/a\")'>x</p>",
                    '<body background="https://example.org/a.png">x</body>', '<table background=" //example.org/a"><tr><td>x</table>',
                    '<p style="background:url(&quot;http://example.org/a&quot;)">x</p>'):
            with self.subTest(tag=tag):
                self.fails(f"\n{tag}", "on line 2")
        self.assertEqual(self.fails('<p style="a:url(//e.org/a)">x</p><p background="http://e.org/b">y</p>').count("  - "), 2)
        self.quiet('<p style="background:url(paper.png)">x</p>', '<p style="background:url(data:image/png;base64,/9j/)">x</p>',
                   '<body background="paper.png">x</body>', '<body background="data:image/png;base64,/9j/">x</body>',
                   '<p style="width:45%" title="url(https://example.org/)">x</p>', '<p>url(https://example.org/a.png)</p>')

    def test_scan_names_with_reserved_marks(self) -> None:
        """Q651"""
        for name in ("act #12.png", "what?.png", "Акт №5 #2.png"):
            (self.root / name).write_bytes(PNG)
        for name, code in (("act #12.png", "act%20%2312.png"), ("what?.png", "what%3F.png"), ("act%20#12.png", "act%20%2312.png"),
                           ("Акт №5 #2.png", "Акт%20%E2%84%965%20%232.png")):
            for tag in (f'<a href="{name}">x</a>', f'<img src="{name}" alt="">'):
                with self.subTest(tag=tag):
                    self.fails(f"<p>\n{tag}", name, code, "on line 2")
            self.quiet(f'<a href="{code}">x</a><img src="{code}" alt="">')
        for href in ("gone.png#p1", "gone #1.png", "gone?.png"):
            self.assertNotIn("%", self.fails(f'<a href="{href}">x</a>'))
        self.assertEqual(self.fails('<a href="act #12.png">x</a><img src="what?.png" alt="">').count("%"), 3)
        self.quiet('<a href="act%20%2312.png#p1">x</a>')

    def test_files_that_travel_with_the_report(self) -> None:
        """Q760"""
        for name in ("photos/a.jpg", "scans/b.pdf", "Акт 1.png"):
            (self.root / name).parent.mkdir(exist_ok=True)
            (self.root / name).write_bytes(PNG)
        self.html.write_text('<img src="photos/a.jpg" alt=""><a href="scans/b.pdf">b</a><a href="./scans/b.pdf#page=2">b</a>'
                             '<a href="report.html#x">c</a><a href="report.pdf">d</a><a href="%D0%90%D0%BA%D1%82%201.png">e</a>', encoding="utf-8")
        out = self.run_tool(build_pdf, "--html", self.html, "--check-only")[1]
        self.assertEqual(out.splitlines()[2:], ["  photos/a.jpg", "  scans/b.pdf", "  Акт 1.png"])
        self.html.write_text('<img src="data:image/png;base64,/9j/" alt=""><a href="https://example.org/">x</a>', encoding="utf-8")
        self.assertEqual(self.run_tool(build_pdf, "--html", self.html, "--check-only")[1], "HTML validation passed.\n")

    def test_many_attributes_stay_fast(self) -> None:
        """A tag with many escaped attributes"""
        tag = "<p " + " ".join(f'data-a{n}="&lt;ada&gt;"' for n in range(20_000)) + ">x</p>"
        start = time.process_time()
        self.assertEqual(build_pdf.inspect_html(tag, self.html), ([], []))
        for text in ("<p style='url(" + " " * 20_000 + "'>x</p>", "<p>" + "<1 a>\n" * 20_000 + "</p>",
                     f"<p><a href='#source-1' aria-label='{'[1' * 20_000}'>[1]</a><a href='#source-1' aria-label='{'x' * 20_000}'>[1]</a></p>",
                     "<sup>" + "<a href='#source-1'>1</a>, " * 20_000, "<p>[12, " + "no " * 20_000 + "</p>" + SOURCES,
                     "<p>[12, no" + " " * 20_000 + "</p>" + SOURCES, "<img src='" + "#" * 20_000 + "' alt=''>"):
            build_pdf.inspect_html(text, self.html)
        self.assertLess(time.process_time() - start, 5)


class TestPdfLinks(Folder):
    def test_local_links_stay_out_of_the_pdf(self) -> None:
        """Q770"""
        (self.root / "photos").mkdir()
        (self.root / "photos/scan.png").write_bytes(PNG)
        kept = ('<a href="https://example.org/a">web</a><a href="mailto:a@example.org">m</a><a href="#source-1">[1]</a>'
                '<!-- <a href="photos/scan.png"> --><img src="photos/scan.png" alt="a > b">')
        uri = (self.root / "photos/scan.png").as_uri()
        body = (f'<p>Łucja\n<a class="x" title="A &quot;b&quot; href=c"\nhref="photos/scan.png">scan</a> <A HREF=\'{uri}\'>two</A>'
                f'<a href="">three</a></p>{kept}{SOURCES}')
        self.html.write_text(body, encoding="utf-8")
        browser = self.browser(
            "(here / 'staged.html').write_bytes((out.parent / 'report.html').read_bytes())\nout.write_bytes(done)\n")
        code, out, err, _ = self.export(browser)
        self.assertEqual(code, 0)
        self.assertRegex(err, r"(?m)^Note: 2 links to local files were left out of the PDF\b")
        staged = (self.root / "staged.html").read_text(encoding="utf-8")
        self.assertIn('<p>Łucja\n<a class="x" title="A &quot;b&quot; href=c">scan</a> <a>two</A><a>three</a></p>' + kept, staged)
        self.assertEqual(self.html.read_text(encoding="utf-8"), body)
        self.html.write_text(f"<p>Łucja</p>{kept.replace('<!--', '').replace('-->', '</a>')}{SOURCES}", encoding="utf-8")
        self.assertIn("Note: 1 link to a local file was left out", self.export(browser)[2])
        self.html.write_text('<p>Ada &lt;a href="x"&gt;</p><a href="#top">up</a><a name="x"></a>', encoding="utf-8")
        self.assertEqual(self.export(browser)[2], "")
        self.assertTrue((self.root / "staged.html").read_text(encoding="utf-8").endswith(self.html.read_text(encoding="utf-8")))
        start = time.process_time()
        self.assertEqual(build_pdf.drop_local_links('<a href="b.png">x</a>\n' * 20_000)[1], 20_000)
        self.assertLess(time.process_time() - start, 3)


def tiff(pages: int = 1, late: bool = False, tiles: bool = False, order: str = "<", strips: int = 4, sparse: bool = False) -> bytes:
    """Make a small TIFF. `late` puts each directory after its image data."""
    data = bytearray((b"II" if order == "<" else b"MM") + struct.pack(order + "HI", 42, 0))
    link, tags = 4, (324, 325) if tiles else (273, 279)
    for _ in range(pages):
        size = 6 + 12 * 3
        arrays = 8 * strips if strips > 1 else 0
        directory = len(data) + (500 * strips if late else 0)
        scan = len(data) if late else directory + size + arrays
        places = [scan + 500 * n for n in range(strips)]
        sizes = [500] * strips
        if sparse:
            places[1] = sizes[1] = 0
        lists = [struct.pack(order + f"{strips}I", *values) for values in (places, sizes)]
        at = [directory + size, directory + size + 4 * strips]
        values = [struct.pack(order + "I", a) if arrays else inline for a, inline in zip(at, lists)]
        head = struct.pack(order + "HHHI", 3, 256, 3, 1) + struct.pack(order + "HH", 90, 0)
        for tag, value in zip(tags, values):
            head += struct.pack(order + "HHI", tag, 4, strips) + value
        head += bytes(4) + (b"".join(lists) if arrays else b"")
        struct.pack_into(order + "I", data, link, directory)
        link = directory + size - 4
        body = bytes(500 * strips)
        data += body + head if late else head + body
    return bytes(data)


class TestDownloads(Folder):
    def scan(self, name: str, data: bytes) -> tuple[int, str]:
        path = self.root / name
        path.write_bytes(data)
        code, _, err = self.run_tool(hash_artifact, path)
        return code, err

    def test_cut_tiff(self) -> None:
        """Q793"""
        for options in ({}, {"late": True}, {"pages": 3}, {"pages": 3, "late": True}, {"tiles": True}, {"order": ">"}, {"strips": 1},
                        {"strips": 1, "late": True, "order": ">"}, {"sparse": True}):
            data = tiff(**options)
            with self.subTest(options=options):
                self.assertEqual(self.scan("акт.tif", data), (0, ""))
                self.assertEqual(self.scan("акт.tif", data + b"\0trailer"), (0, ""))
                for cut in (len(data) // 2, len(data) - 40, 40):
                    code, err = self.scan("акт.tif", data[:cut])
                    self.assertEqual(code, 1)
                    self.assertRegex(err, "tiff .*may be incomplete")
        self.assertEqual(self.scan("a.tif", b"II*\0"), (0, ""))
        # A directory that points to itself ends the search.
        data = bytearray(tiff())
        struct.pack_into("<I", data, 8 + 2 + 36, 8)
        self.assertEqual(self.scan("a.tif", bytes(data)), (0, ""))
        start = time.process_time()
        self.scan("a.tif", b"II*\0" + struct.pack("<I", 8) + b"\xff\xff" * 500_000)
        self.scan("a.tif", tiff(pages=2000, strips=40))
        self.assertLess(time.process_time() - start, 5)

    def test_cut_zip_and_webp(self) -> None:
        """Q794"""
        for comment in (b"", "Księga metrykalna".encode(), b"x" * 65_535):
            memory = io.BytesIO()
            with zipfile.ZipFile(memory, "w") as archive:
                for n in range(9):
                    archive.writestr(f"акт {n}.txt", b"scan" * 250)
                archive.comment = comment
            data = memory.getvalue()
            for name in ("scans.zip", "letter.docx"):
                with self.subTest(name=name, comment=len(comment)):
                    self.assertEqual(self.scan(name, data), (0, ""))
                    for cut in (4000, len(data) - 10, len(data) - 1):
                        self.assertRegex(self.scan(name, data[:cut])[1], "zip/docx .*may be incomplete")
        self.assertEqual(self.scan("empty.zip", b"PK\5\6" + bytes(18)), (0, ""))
        webp = b"RIFF" + struct.pack("<I", 4 + 8 + 900) + b"WEBPVP8 " + struct.pack("<I", 899) + bytes(900)
        for data in (webp, webp + b"\0trailer", webp[:-1]):  # Some writers leave out the last padding byte.
            self.assertEqual(self.scan("a.webp", data), (0, ""))
        even = webp[:16] + struct.pack("<I", 900) + webp[20:]
        self.assertEqual(self.scan("a.webp", even), (0, ""))
        self.assertRegex(self.scan("a.webp", even[:-1])[1], "webp .*may be incomplete")
        code, err = self.scan("a.webp", webp[:len(webp) // 2])
        self.assertEqual(code, 1)
        self.assertRegex(err, "webp .*may be incomplete")
        (self.root / "b.zip").write_bytes(b"PK\3\4" + bytes(90))
        self.assertEqual(self.run_tool(hash_artifact, self.root / "a.webp", self.root / "b.zip")[2].count("incomplete"), 2)


if __name__ == "__main__":
    unittest.main()
