"""Offline checks for misspelled grades, Markdown marks, line numbers, the send list, photo positions and the encoding of a report."""
from __future__ import annotations

import base64
import re
import struct
import time
import tracemalloc
import zlib
from urllib.parse import quote_from_bytes

from tests.test_files_round8 import Folder, build_pdf
from tests.test_import_and_report_round15 import HEAD, JPEG, TWO, card, row

GRADE = "it is not one of the five grades"
MARKDOWN = "review the Markdown marks"
PLACE = "holds the GPS position"
PLACE_VALUES = ((52, 1), (13, 1), (3099, 100))  # A fictional place.
NO_FIX = ((0, 0), (0, 0), (0, 0))
ZERO = ((0, 1), (0, 1), (0, 1))


def tiff(order: str = "<", north=PLACE_VALUES, east=PLACE_VALUES, gps: bool = True, kind: int = 5, at: int | None = None) -> bytes:
    """Make an EXIF block with a camera name and, if asked for, a GPS part."""
    def entry(tag: int, kind: int, count: int, value: int) -> bytes:
        return struct.pack(order + "HHII", tag, kind, count, value)

    start = (b"II*\0" if order == "<" else b"MM\0*") + struct.pack(order + "I", 8)
    first = struct.pack(order + "H", 1 + gps) + entry(0x010F, 2, 6, 38) + (entry(0x8825, 4, 1, 44) if gps else b"\0" * 12) + b"\0" * 4
    body = start + first + b"Kodak\0"
    if not gps:
        return body
    data = 44 + 2 + 3 * 12 + 4
    places = [(tag, values) for tag, values in ((2, north), (4, east)) if values]
    table = struct.pack(order + "H", 1 + len(places)) + struct.pack(order + "HHI4B", 0, 1, 4, 2, 3, 0, 0)
    table += b"".join(entry(tag, kind, 3, at or data + 24 * n) for n, (tag, _) in enumerate(places))
    table = table.ljust(2 + 3 * 12 + 4, b"\0")
    return body + table + b"".join(struct.pack(order + "6I", *(n for pair in values for n in pair)) for _, values in places)


def segment(mark: int, data: bytes) -> bytes:
    return bytes((0xFF, mark)) + struct.pack(">H", len(data) + 2) + data


def jpeg(*segments: bytes) -> bytes:
    return b"\xff\xd8" + segment(0xE0, b"JFIF\0" + b"\0" * 9) + b"".join(segments) + b"\xff\xda\0\2" + b"\0" * 20 + b"\xff\xd9"


def exif(block: bytes) -> bytes:
    return segment(0xE1, b"Exif\0\0" + block)


def chunk(name: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + name + data + b"\0" * 4


class TestReportRound17(Folder):
    def notes(self, body: str, count: int = 1) -> str:
        code, err = self.check(body)
        self.assertEqual((code, err.count("Note: ")), (0, count), err)
        return err

    def put(self, name: str, data: bytes) -> str:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return name

    def test_misspelled_grade_in_a_colored_tag(self) -> None:
        """Q1599"""
        def tag(label: str, color: str = "ok") -> str:
            return f'\n<p><span class="tag {color}">{label}</span></p>'

        for label, color, grade in (("Provn", "ok", "Proven"), ("Prooven", "ok", "Proven"), ("Unresolvd", "ok", "Unresolved"), ("PORVEN", "ok", "Proven"), ("Probabel (one act)", "no", ""),
                                    ("(Provn)", "ok", "Proven"), ("Posssible.", "maybe", "Possible"), ("Probble?", "ok", "Probable"), ("Dispoven", "no", "Disproven"), ("<b>Pro</b>vn", "ok", "Proven")):
            with self.subTest(label=label):
                if not grade:
                    self.quiet(tag(label, color))
                    continue
                err = self.notes(tag(label, color))
                self.assertIn(f"on line 2: {GRADE}. The nearest is {grade!r}, with the class {build_pdf.GRADE_CLASSES[grade.lower()]!r}", err)
        # Two faults stand side by side, and one fault stands on two lines.
        err = self.notes(tag("Provn") + tag("Unresolvd", "no") + tag("Provn") + tag("Proven", "ok"), 2)
        self.assertIn(f"review the grade on lines 2, 4: {GRADE}. The nearest is 'Proven'", err)
        self.assertIn(f"review the grade on line 3: {GRADE}. The nearest is 'Unresolved'", err)
        # The word can be the surname of a living person, so no message repeats it.
        err = self.notes('<p><span class="tag ok">Provens</span> (living)</p>' + tag("Prooven"))
        self.assertIn(f"review the grade on lines 1, 2: {GRADE}. The nearest is 'Proven', with the class 'ok'", err)
        self.assertNotRegex(err, "Provens|Prooven")
        self.quiet(*(tag(label, color) for label, color in (
            ("Married", "ok"), ("Prouvé", "ok"), ("Prouve", "ok"), ("Proven", "ok"), ("Probate", "ok"), ("Problem", "no"), ("Provable", "ok"), ("Provence", "ok"), ("Proben", "ok"), ("Proeven", "ok"), ("Probabil", "ok"),
            ("Posibil", "maybe"), ("Probables", "ok"), ("Improbable", "no"), ("Impossible", "no"), ("Unproven", "no"), ("Resolved", "ok"), ("Udowodnione", "ok"), ("Доказано", "ok"),
            ("Доведено", "ok"), ("Bewiesen", "ok"), ("Provn father", "ok"), ("Provn (one act)", "ok"), ("Provens (living)", "no"), ("Provens, Ada", "ok"), ("Provens: born 1950", "maybe"), ("Ada Provens", "ok"), ("Provens-Mill", "ok"), ("Provens 2", "ok"), ("Probate act 12", "ok"), ("Baptism", "maybe"), ("Private", "no"), ("Udowodnione (Proven)", "ok"), ("1879", "ok"))),
            '<span class="tag">Provn</span>')

    def test_markdown_marks_in_the_text(self) -> None:
        """Q985"""
        self.put("photos/scan.png", b"\x89PNG\r\n\x1a\n")
        for text, kind in (("**Bold**", "**"), ("**Father:** Jan", "**"), ("***Bold***", "**"), ("(**Łódź, akt 12**)", "**"), ("<i>**Семья</i> Мельник**", "**"), ("**Two\nlines**", "**"),
                           ("[the scan](photos/scan.png)", "[text](address)"), ("[Status](#summary)", "[text](address)"), ("![Akt](photos/Akt 12.jpg)", "[text](address)"),
                           ("[archive](https://example.org/a)", "[text](address)"), ("[x](photos/scan(1).png)", "[text](address)"), ("[скан](сканы/акт.pdf#page=2)", "[text](address)")):
            with self.subTest(text=text):
                err = self.notes(f"{HEAD}\n<p>Ada {text} Mill</p>")
                self.assertIn(f"{MARKDOWN} {kind} on line 3: ", err)
                self.assertNotRegex(err, "Bold|scan|Akt|example")
        err = self.notes("<p>**Bold** and [the scan](photos/scan.png)\nand **more**</p>\n<p>**x**</p>")
        self.assertIn(f"{MARKDOWN} ** on lines 1, 2, 3 and [text](address) on line 1: ", err)
        # A prompt of the template still stops the export.
        code, err = self.check("<p>Ada\n[Status]</p>")
        self.assertEqual((code, "[Status] on line 2" in err), (1, True), err)
        self.quiet(*(f"<p>{text}</p>" for text in (
            "[illegible]", "[1]", "* 1879 † 1931", "Jan* and Ola*", "Jan Mill*, Ola Mill**, Ewa Mill***", "born 1879** and died 1901**", "** Index only. ** Copy", "**/**/1879", "**.**.1879", "J** M**",
            "**** ****", "1879 **, 1901**", "** 12.03.1879 Kraków ** 1881", "[sic](1879/80)", "[1](p. 4)", "[Jan](ur. 1879)", "[Mill](and/or)", "[Nagy](/Nagy/)", "[1](#12)", "[?](zm.1901)",
            "[Ян](ум. 1901)", "[Jan](geb.1879)", "<code>**Bold**</code>", "<q>[x](a.png)</q>")),
            "<table><tr><td>**Jan</td><td>Ola**</td></tr></table>", "<p>**Index only</p><p>Vale**</p>")

    def test_line_of_each_problem(self) -> None:
        """Q993"""
        self.put("photos/bad.png", b"<!doctype html><html>Log in</html>")
        lines = ('<meta http-equiv="refresh" content="1">', '<a class="person-card" href="#relationship-1">', '<span class="person-status">Proven</span></a>',
                 '<a class="tag ok" href="#relationship-2">Proven</a>', '<table><tr id="relationship-1"><td>x [1]</td>', '<td><span class="tag maybe">Possible</span></td></tr>',
                 '<tr id="relationship-2"><td>y</td></tr></table>', '<p onclick="x">t</p>', '<a href="javascript:x">j</a>', '<a href="http://[bad">j</a>', '<img src="photos/bad.png" alt="">',
                 '<a href="//host/x">j</a>', '<img src="https://example.org/a.png" alt="">', '<img src="http://[bad" alt="">', '<a class="tag ok" href="#relationship-1">Proven</a>',
                 '<a class="tag ok" href="#relationship-3">Proven</a>', '<p id="relationship-3">z</p>', '<a class="tag ok" href="#relationship-4">Proven</a>',
                 '<table><tr id="relationship-4"><td>x [1]</td><td><span class="tag ok">Proven</span><span class="tag ok">Proven</span></td></tr></table>')
        code, err = self.check(HEAD.replace("\n", "") + "\n" + "\n".join(lines))
        self.assertEqual(code, 1)
        found = [line[4:] for line in err.splitlines() if line.startswith("  - ")]
        for part in ("meta refresh redirect is forbidden on line 2", "status mismatch for #relationship-1: family card says 'Proven', evidence row says 'Possible' (family card on line 3, evidence row on line 6)",
                     "missing evidence grade for summary target #relationship-2 (link on line 5, evidence row on line 8)", "active or unsupported attribute is forbidden on line 9: onclick",
                     "unsafe link scheme on line 10: javascript:x", "malformed href on line 11: http://[bad", "image photos/bad.png on line 12 is a web page. Download the scan again",
                     "network file link is forbidden on line 13: //host/x", "image on line 14 must be a local file or data:image URI: https://example.org/a.png", "malformed image path on line 15: http://[bad",
                     "status mismatch for #relationship-1: summary says 'Proven', evidence row says 'Possible' (summary on line 16, evidence row on line 6)",
                     "summary target #relationship-3 is not an evidence row (link on line 17)", "multiple evidence grades for #relationship-4 (evidence row on line 20)"):
            self.assertIn(part, found)
        self.assertEqual([line for line in found if "on line" not in line], [])
        # A message about a link shows no private value.
        for href in ("tel:+48601234567", "javascript:a@example.com", "http://ada:pass12@[bad"):
            err = self.check(f'<a href="{href}">x</a>')[1]
            self.assertIn("on line 1: ", err)
            self.assertNotRegex(err, "601234567|a@example|pass12")

    def send_list(self, body: str, *flags) -> list[str]:
        self.html.write_text(body, encoding="utf-8")
        code, out, err = self.run_tool(build_pdf, "--html", self.html, "--check-only", *flags)
        self.assertEqual(code, 0, err)
        return out.splitlines()[1:]

    def test_own_pdf_among_the_files_to_send(self) -> None:
        """Q1283"""
        body = '<a href="report.pdf">Print version</a> <a href="./report.pdf#page=2">page 2</a>'
        self.assertEqual(self.send_list(body), [])
        self.put("report.pdf", b"%PDF-1.4")
        self.assertEqual(self.send_list(body)[1:], ["  report.pdf"])
        self.assertEqual(self.send_list("<p>Ada</p>"), [])
        self.put("family.pdf", b"%PDF-1.4")
        self.assertEqual(self.send_list('<a href="family.pdf">x</a>', "--out", self.root / "family.pdf")[1:], ["  family.pdf"])
        self.html = self.root / "vault/report.html"
        self.put("vault/report.pdf", b"%PDF-1.4")
        self.assertEqual(self.send_list(body)[1:], ["  report.pdf"])

    def test_size_of_the_files_to_send(self) -> None:
        """Q1082"""
        def big(name: str, size: int) -> None:
            path = self.root / self.put(name, b"\x89PNG\r\n\x1a\n" + struct.pack(">I", size - 32) + b"IDAT")
            with path.open("r+b") as handle:  # A file with a hole takes no room.
                handle.seek(size - 12)
                handle.write(chunk(b"IEND", b""))

        big("photos/big.png", 60 << 20)
        big("photos/small.png", 3 << 20)
        one, two = '<img src="photos/big.png" alt="">', '<a href="photos/small.png">x</a>'
        last = self.send_list(one + two + two + '<a href="./photos/big.png">y</a>')
        self.assertEqual(last[1:3], ["  photos/big.png", "  photos/small.png"])
        self.assertEqual(len(last), 4)
        self.assertRegex(last[3], r"^Total with the report: 63\.0 MB\. The largest file is photos/big\.png \(60\.0 MB\)\.")
        self.assertEqual(self.send_list(two)[2:], ["Total with the report: 3.0 MB."])
        self.put("tiny.png", b"\x89PNG\r\n\x1a\n")
        self.assertEqual(self.send_list('<img src="tiny.png" alt="">')[1:], ["  tiny.png"])
        self.assertRegex(self.send_list(two + "<p>" + "Ada Mill " * 2_400_000 + "</p>")[2], r"^Total with the report: 23\.6 MB\. The largest file is report\.html \(20\.6 MB\)\.")

    def test_size_of_a_report_without_other_files(self) -> None:
        """Q1082"""
        self.assertEqual(self.send_list("<p>Ada</p>"), [])
        self.assertEqual(self.send_list("<p>" + "Ada Mill " * 233_100 + "</p>"), ["Size of the report: 2.0 MB."])
        self.assertRegex("\n".join(self.send_list("<p>" + "Ada Mill " * 2_400_000 + "</p>")), r"\ASize of the report: 20\.6 MB\. Some mail services refuse so much\. [^\n]+\Z")

    def test_photo_with_a_gps_position(self) -> None:
        """Q858"""
        xmp = b"http://ns.adobe.com/xap/1.0/\0<rdf:Description exif:GPSLatitude=%s/>"
        found = {
            "a.jpg": jpeg(exif(tiff())), "b.jpg": jpeg(exif(tiff(">"))), "c.JPG": jpeg(segment(0xE2, b"ICC"), b"\xff" + exif(tiff())), "north.jpg": jpeg(exif(tiff(north=ZERO))),
            "x.jpg": jpeg(segment(0xE1, xmp % b'"52,13.5N"')), "p.png": b"\x89PNG\r\n\x1a\n" + chunk(b"IDAT", b"\0" * 9) + chunk(b"eXIf", tiff(">")) + chunk(b"IEND", b""),
            "w.webp": b"RIFF" + struct.pack("<I", 12 + len(tiff())) + b"WEBPEXIF" + struct.pack("<I", len(tiff())) + tiff(),
        }
        for name, data in found.items():
            self.put(f"photos/{name}", data)
            with self.subTest(name=name):
                err = self.notes(f'<p>Ada\n<img src="photos/{name}" alt=""></p>')
                self.assertIn(f"review the photo photos/{name} on line 2: ", err)
                self.assertIn(PLACE, err)
                self.assertNotRegex(err, r"\b(?:52|13|30[.,]?99|3099)\b")
        # One note names all photos, also a linked one, a phone photo and an embedded one.
        self.put("photos/d.heic", b"\0\0\0\x18ftypheic" + b"\0" * 12 + b"infeExif\0\0\0\0\x15" + b"\0\0\0\6Exif\0\0" + tiff(">"))
        self.put("photos/e.tif", tiff())
        inline = "data:image/jpeg;base64," + base64.b64encode(jpeg(exif(tiff()))).decode()
        err = self.notes(f'<img src="photos/a.jpg" alt="">\n<a href="./photos/a.jpg">a</a><a href="photos/d.heic">d</a>\n<a href="photos/e.tif">e</a><img src="{inline}" alt="">')
        self.assertIn("review the photos photos/a.jpg on lines 1, 2, photos/d.heic on line 2, photos/e.tif on line 3, the embedded image on line 3: ", err)
        quiet = {
            "plain.jpg": JPEG, "camera.jpg": jpeg(exif(tiff(gps=False))), "nofix.jpg": jpeg(exif(tiff(north=NO_FIX, east=NO_FIX))), "zero.jpg": jpeg(exif(tiff(north=ZERO, east=ZERO))),
            "version.jpg": jpeg(exif(tiff(north=None, east=None))), "xmp.jpg": jpeg(segment(0xE1, xmp % b'"0,0.0N"')), "text.jpg": jpeg(segment(0xFE, b"GPSLatitude 52,13.5N")),
            "after.jpg": jpeg() + exif(tiff()), "plain.png": b"\x89PNG\r\n\x1a\n" + chunk(b"IEND", b""),
        }
        for name, data in quiet.items():
            self.put(f"photos/{name}", data)
        self.quiet(*(f'<img src="photos/{name}" alt="">' for name in quiet), '<img src="data:image/jpeg;base64,/9j/" alt="">', '<img src="data:image/jpeg;base64,%%%" alt="">')
        # The metadata can stand after the picture, also in an embedded photo, whose text can have line breaks and no end signs.
        late = b"\x89PNG\r\n\x1a\n" + chunk(b"IDAT", b"\0" * 400_000) + chunk(b"eXIf", tiff()) + chunk(b"IEND", b"")
        text = base64.b64encode(late).decode()
        for data in (text, text.rstrip("="), "\n".join(text[n:n + 76] for n in range(0, len(text), 76)), text.replace("+", "%2B").replace("=", "%3D"), text[:-7]):
            with self.subTest(data=data[-9:], size=len(data)):
                self.assertIn("the embedded image on line 1: ", self.notes(f'<img src="data:image/png;base64,{data}" alt="">'))
        # A file name can hold an address too.
        self.assertNotIn("anna@", self.notes(f'<img src="{self.put("anna@example.com.jpg", found["a.jpg"])}" alt="">'))

    def test_a_phone_photo_whose_exif_block_starts_at_once_names_its_place(self) -> None:
        """The first four bytes of a HEIC or AVIF block give the offset of the data, and zero leaves out the word Exif."""
        for brand in (b"heic", b"avif"):
            start = b"\0\0\0\x18ftyp" + brand + b"\0" * 12 + b"infeExif\0\x01\x15"
            for order in "<>":
                with self.subTest(brand=brand, order=order):
                    self.assertTrue(build_pdf.photo_place(self.root / self.put("phone.heic", start + b"\0" * 4 + tiff(order))))
                    self.assertFalse(build_pdf.photo_place(self.root / self.put("phone.heic", start + b"\0" * 4 + tiff(order, gps=False))))

    def test_gps_position_in_a_percent_encoded_photo(self) -> None:
        """Q858"""
        png = b"\x89PNG\r\n\x1a\n" + chunk(b"IDAT", b"\0%#+ \xff" * 9) + chunk(b"eXIf", tiff()) + chunk(b"IEND", b"")
        full = quote_from_bytes(png, safe="")
        for start, text in (("data:image/png,", full), ("data:image/png;charset=x,", re.sub("%..", lambda m: m[0].lower(), full)), ("DATA:image/png,", full.replace("%00", "%00\n")), ("data:image/png,", quote_from_bytes(png, safe="+/=,;: "))):
            with self.subTest(start=start, text=text[:20]):
                self.assertIn("the embedded image on line 1: ", self.notes(f'<img src="{start}{text}" alt="">'))
        self.quiet(*(f'<img src="data:image/{text}" alt="">' for text in (
            "png," + quote_from_bytes(png.replace(tiff(), tiff(north=ZERO, east=ZERO))), "svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg'%3E%3Ctext%3EЖук GPSLatitude=&quot;52%3C/text%3E%3C/svg%3E", "png,", "png,%89PNG%", "png,%zz")))
        start = time.process_time()
        self.assertFalse(build_pdf.photo_place(build_pdf.embedded_photo("data:image/png," + "%89" * 3_000_000)))
        self.assertLess(time.process_time() - start, 10)

    def test_gps_position_in_the_xmp_of_a_tiff(self) -> None:
        """Q858"""
        def scan(xmp: bytes, order: str = "<", kind: int = 1, tag: int = 700, size: int | None = None, more: int = 0) -> bytes:
            entries = [struct.pack(order + "HHII", 256, 4, 1, 1)] * more + [struct.pack(order + "HHII", tag, kind, len(xmp) if size is None else size, 26 + 12 * more)]
            return (b"II*\0" if order == "<" else b"MM\0*") + struct.pack(order + "IH", 8, 1 + more) + b"".join(entries) + b"\0" * 4 + xmp

        xmp = b'<rdf:Description exif:GPSLatitude="33,27N" exif:GPSLongitude="70,39.6E"/>'
        for name, data in (("a.tif", scan(xmp)), ("b.tiff", scan(xmp, ">", 7, more=9)), ("c.tif", scan(b"<exif:GPSLatitude>33,27N</exif:GPSLatitude>")), ("d.tif", scan(xmp, size=0xFFFFFFFF)), ("e.jpg", jpeg(exif(scan(xmp))))):
            with self.subTest(name=name):
                err = self.notes(f'<a href="{self.put(name, data)}">Scan</a>')
                self.assertIn(f"review the photo {name} on line 1: ", err)
                self.assertNotRegex(err, "33|39")
        for data in (scan(xmp.replace(b"33,27N", b"0,0.0N").replace(b"70,39.6E", b"0,0.0E")), scan(b"<x/>"), scan(xmp, tag=701), scan(xmp, size=0), scan(b""), scan(xmp)[:30], tiff(gps=False)):
            self.assertFalse(build_pdf.photo_place(self.root / self.put("quiet.tif", data)))
        self.assertTrue(build_pdf.photo_place(self.root / self.put("both.tif", tiff())))

    def test_gps_position_in_older_png_text(self) -> None:
        """Q858"""
        def png(name: bytes, data: bytes, *more: bytes) -> bytes:
            return b"\x89PNG\r\n\x1a\n" + b"".join(more) + chunk(b"IDAT", b"\0" * 9) + chunk(name, data) + chunk(b"IEND", b"")

        def profile(data: bytes, kind: bytes = b"exif") -> bytes:
            text = data.hex().encode()
            return b"\n" + kind + b"\n%8d\n" % len(data) + b"\n".join(text[n:n + 72] for n in range(0, len(text), 72)) + b"\n"

        xmp = b'<rdf:Description exif:GPSLatitude="52,13.5N"/>'
        place = b"Exif\0\0" + tiff()
        note = chunk(b"zTXt", b"Comment\0\0" + zlib.compress(b"Mill"))
        broken = chunk(b"zTXt", b"Raw profile type exif\0\0" + zlib.compress(b"\nexif\n 3\nabc"))
        for name, data in ((b"zTXt", b"Raw profile type exif\0\0" + zlib.compress(profile(place))), (b"zTXt", b"Raw profile type APP1\0\0" + zlib.compress(profile(place, b"generic profile"))),
                           (b"zTXt", b"Raw profile type xmp\0\0" + zlib.compress(profile(xmp, b"xmp"))), (b"zTXt", b"XML:com.adobe.xmp\0\0" + zlib.compress(xmp)),
                           (b"tEXt", b"Raw profile type exif\0" + profile(place)), (b"tEXt", b"XML:com.adobe.xmp\0" + xmp)):
            with self.subTest(name=name, data=data[:24]):
                self.assertIn("review the photo scan.png on line 1: ", self.notes(f'<img src="{self.put("scan.png", png(name, data, *[note] * 20, broken))}" alt="">'))
        zero = b"Exif\0\0" + tiff(north=ZERO, east=ZERO)
        for name, data in ((b"zTXt", b"Raw profile type exif\0\0" + zlib.compress(profile(zero))), (b"zTXt", b"Raw profile type exif\0\0broken"), (b"zTXt", b"Raw profile type exif\0"), (b"zTXt", b""),
                           (b"zTXt", b"Raw profile type icc\0\0" + zlib.compress(profile(b"icc", b"icc"))), (b"tEXt", b"Comment\0Act 12"), (b"tEXt", b"Raw profile type exif\0\nexif\n 9\nxyz"), (b"tEXt", b"Title\0exif 12 abc")):
            with self.subTest(name=name, data=data[:24]):
                self.assertFalse(build_pdf.photo_place(self.root / self.put("scan.png", png(name, data))))
        bomb = chunk(b"zTXt", b"Raw profile type exif\0\0" + zlib.compress(b"\nexif\n 9\n" + b"4 " * 25_000_000, 9))
        start = time.process_time()
        self.assertFalse(build_pdf.photo_place(self.root / self.put("scan.png", png(b"tEXt", b"", *[bomb] * 100))))
        self.assertLess(time.process_time() - start, 10)

    def test_linked_pdf_that_stops_in_a_later_part(self) -> None:
        """Q887"""
        first = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\nstartxref\n9\n%%EOF\n"
        text = "the file has no end marker after its last part, so it looks incomplete. Download it again"
        for data in (first + b"2 0 obj\n<<", first[:30]):
            self.assertIn(f"review the link to act.pdf on line 1: {text}", self.notes(f'<a href="{self.put("act.pdf", data)}">Act</a>'))
        self.put("act.pdf", first + b"2 0 obj\n<<>>\nendobj\n%%EOF\n")
        self.quiet('<a href="act.pdf">Act</a>')

    def test_gps_position_in_packed_png_text(self) -> None:
        """Q858"""
        def png(text: bytes, start: bytes = b"XML:com.adobe.xmp\0\1\0en\0XMP\0", *more: bytes) -> bytes:
            return b"\x89PNG\r\n\x1a\n" + b"".join(more) + chunk(b"IDAT", b"\0" * 9) + chunk(b"iTXt", start + text) + chunk(b"IEND", b"")

        def shown(data: bytes) -> bool:
            return build_pdf.photo_place(self.root / self.put("scan.png", data))

        xmp = b'<rdf:Description exif:GPSLatitude="52,13.5N"/>'
        packed = zlib.compress(xmp)
        self.assertIn("review the photo scan.png on line 1: ", self.notes(f'<img src="{self.put("scan.png", png(packed))}" alt="">'))
        self.assertTrue(shown(png(packed, b"XML:com.adobe.xmp\0\1\0\0\0")))
        self.assertTrue(shown(png(xmp, b"XML:com.adobe.xmp\0\0\0\0\0")))
        self.assertTrue(shown(png(packed, b"XML:com.adobe.xmp\0\1\0\0\0", chunk(b"iTXt", b"Comment\0\1\0\0\0" + zlib.compress(b"Mill")), chunk(b"iTXt", b"Comment\0\1\0\0\0broken"))))
        for data in (png(zlib.compress(b"<x/>")), png(zlib.compress(xmp.replace(b"52,13.5N", b"0,0.0N"))), png(b"broken"), png(b""), png(b"", b"XML"), png(b"", b"XML\0\1"), png(packed[:9])):
            self.assertFalse(shown(data))
        # A small file can unpack to gigabytes.
        bomb = chunk(b"iTXt", b"XML:com.adobe.xmp\0\1\0\0\0" + zlib.compress(b"GPSLatitude=" * 5_000_000, 9))
        start = time.process_time()
        tracemalloc.start()
        try:
            self.assertFalse(shown(png(b"", b"", *[bomb] * 100)))
            self.assertLess(tracemalloc.get_traced_memory()[1], 60 << 20)
        finally:
            tracemalloc.stop()
        self.assertLess(time.process_time() - start, 10)

    def test_broken_or_hostile_photo_data(self) -> None:
        """Q858"""
        whole = jpeg(exif(tiff()))
        start = time.process_time()
        for name, data in (("far", jpeg(exif(tiff(at=0xFFFFFFF0)))), ("cut", whole[:60]), ("size", b"\xff\xd8\xff\xe1\xff\xffExif\0\0" + tiff()[:30]), ("zero", b"\xff\xd8" + b"\xff\xe1\0\0" * 50_000),
                           ("fill", b"\xff\xd8" + b"\xff" * 500_000), ("many", b"\xff\xd8" + exif(b"MM\0*\0\0\0\x08\xff\xff" + b"\x88\x25\0\4\0\0\0\1\0\0\0\x08" * 5_000) * 400),
                           ("loop", jpeg(exif(b"II*\0\x08\0\0\0\1\0\x25\x88\4\0\1\0\0\0\x08\0\0\0"))), ("chunks", b"\x89PNG\r\n\x1a\n" + chunk(b"eXIf", b"MM") * 50_000), ("size4", b"\x89PNG\r\n\x1a\n\xff\xff\xff\xffeXIf"),
                           ("phone", b"\0\0\0\x18ftypheic" + b"Exif\0\0MM\0*" * 500_000),
                           ("riff", b"RIFF\xff\xff\xff\xffWEBP" + b"EXIF\0\0\0\0" * 50_000)):
            with self.subTest(name=name):
                self.assertFalse(build_pdf.photo_place(self.root / self.put(name, data)))
        self.assertFalse(build_pdf.photo_place(self.root / "gone.jpg"))
        self.assertLess(time.process_time() - start, 10)

    def test_report_in_another_encoding(self) -> None:
        """Q567"""
        text = "<title>Mill</title>\n<p>Жук Łódź</p>"
        for encoding, body, byte in (("cp1251", text.replace("Łódź", ""), 24), ("cp1250", text.replace("Жук", ""), 25), ("utf-16", text, 1), ("utf-16-le", text, 2), ("utf-16-be", text, 1)):
            with self.subTest(encoding=encoding):
                self.html.write_bytes(body.encode(encoding))
                for flags in (("--check-only",), ()):
                    code, out, err = self.run_tool(build_pdf, "--html", self.html, *flags)
                    self.assertEqual((code, out, err.count("\n")), (2, "", 1))
                    self.assertRegex(err, rf"^Error: report\.html is not UTF-8 text at byte {byte}\b")
                    self.assertIn("save it as UTF-8", err)
                    self.assertEqual("UTF-16" in err, encoding.startswith("utf-16"))
        self.html.write_bytes(f'<meta charset="windows-1251">{text}'.replace("Łódź", "").encode("cp1251"))
        self.assertIn("declares the encoding windows-1251", self.run_tool(build_pdf, "--html", self.html, "--check-only")[2])
        for encoding in ("utf-8", "utf-8-sig"):
            self.html.write_bytes(text.encode(encoding))
            self.assertEqual(self.run_tool(build_pdf, "--html", self.html, "--check-only")[0], 0)

    def test_new_checks_are_fast(self) -> None:
        start = time.process_time()
        for part in ("**", "**a ", " **a", "**a*", "](", "](a", "](a.", "](a/", "](a/ .png", "[a](#", "***a", "](photos/a", "a", "**a\n"):
            build_pdf.inspect_html(f"{HEAD}<p>{part * (100_000 // len(part))} **a** [x](a.png)</p>{TWO}", self.html)
        build_pdf.inspect_html(HEAD + '<span class="tag ok">Provn</span>\n' * 10_000 + "<p>**a** [x](a.png)</p>\n" * 10_000, self.html)
        build_pdf.inspect_html(HEAD + f'<span class="tag ok">{"prov" * 25_000}</span>', self.html)
        build_pdf.inspect_html(HEAD + "<table>" + "".join(card(str(n), status="Proven") + row(str(n), "[1]", "Possible", "maybe") for n in range(3_000)) + "</table>", self.html, places=[])
        self.assertLess(time.process_time() - start, 30)

    def test_help_names_the_new_checks(self) -> None:
        for part in ("misspelled", "Markdown", "GPS", "UTF-8"):
            self.assertIn(part, build_pdf.__doc__)
        self.assertNotRegex(re.sub(r"\s+", " ", build_pdf.__doc__), "—")
