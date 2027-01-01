"""Round 21: print rules of the template, birthdays, pictures inside the family copy, and the PDF of a tree page. All data is fictional."""
from __future__ import annotations

import base64
import contextlib
import io
import re
import time
import unittest
import zlib

from scripts import ancestor_fan, build_pdf, family_tree
from tests.test_family_tree_round17 import fam, indi
from tests.test_files_round8 import TEMPLATE
from tests.test_reports_round20 import PNG, SEND, Copies

try:
    from PIL import Image
except ImportError:
    Image = None

NOW = time.localtime().tm_year
PRINT = TEMPLATE[TEMPLATE.index("@media print"):TEMPLATE.index("</style>")]
OLD = ("1 BIRT", "2 DATE 1850", "1 DEAT", "2 DATE 1900")
GPS = b"GPSLatitude=\"54,10.5N\""


def chunk(name: bytes, data: bytes) -> bytes:
    return len(data).to_bytes(4, "big") + name + data + zlib.crc32(name + data).to_bytes(4, "big")


def segment(mark: int, data: bytes) -> bytes:
    return bytes([255, mark]) + (len(data) + 2).to_bytes(2, "big") + data


JPEG = (b"\xff\xd8", segment(0xE0, b"JFIF\0\1\1\0\0\1\0\1\0\0"), segment(0xDB, b"\0" * 65) + segment(0xC0, b"\x08\0\1\0\1\1\1\x11\0"), segment(0xDA, b"\1\1\0\0\x3f\0") + b"scan\xff\0\xff\xd0more", b"\xff\xd9")
TURN = b"Exif\0\0MM\0*\0\0\0\x08\0\2\1\x0e\0\2\0\0\0\4Eva\0\1\x12\0\3\0\0\0\1\0\6\0\0\0\0\0\0"


class TestTemplate(unittest.TestCase):
    def test_key_findings_stay_together(self) -> None:
        """Q1995"""
        self.assertRegex(PRINT, r"\.lead \{ break-inside:avoid; \}")

    def test_picture_height_in_print_only(self) -> None:
        """Q1994"""
        self.assertIn(".docfig:not(.full) img { max-height:120mm; }", PRINT)
        self.assertEqual(TEMPLATE.count("120mm"), 1)
        self.assertIn(".docfig img { max-height:none; }", TEMPLATE)

    def test_comments_for_grades_and_presents(self) -> None:
        """Q1998, Q2001"""
        self.assertIn("<!-- Keep only the grades that this report uses. -->\n<aside class=\"evidence-guide\"", TEMPLATE)
        self.assertRegex(TEMPLATE.partition("-->")[0], r"For a present to the family, keep the summary, tree, story, pictures, grades and sources\.")


class TestReports(Copies):
    def note_lines(self, *lines: str) -> list[int]:
        found = re.findall(r"^Note: review the birth years?(?: or age)? on lines? ([\d, ]+):", self.copy(*lines)[2], re.M)
        return [int(n) for part in found for n in part.split(", ")]

    def test_a_short_legend_is_quiet(self) -> None:
        """Q1998"""
        legend = re.search(r'<aside class="evidence-guide".*?</aside>', TEMPLATE, re.S)[0]
        short = "".join(row for row in legend.splitlines(True) if not re.search("Proven|Unresolved|Disproven", row))
        self.assertEqual(len(re.findall('class="tag', short)), 2)
        self.quiet(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>M</title></head><body>{short}</body></html>')

    def test_birthdays_and_present_ages(self) -> None:
        """Q1987"""
        now, last = NOW, NOW - 1
        noted = (f"For Anna on her 85th birthday, 14 March {now}", f"Anna turns 85 on 14 March {now}", f"Anna, now 84, told this story in {last}.", f"Anna (now 84) told it in {last}.",
                 f"She is now 84 years old ({now}).", f"For Anna’s 85th birthday</p><p>14 March {now}", f"Her husband Jan died on her 85th birthday in {now - 5}.", f"Jan died on Anna’s 85th birthday in {now - 5}.",
                 f"Anna turns 85 on 14 March {now}. Her husband Jan died in 1990.", f"Zum 85. Geburtstag, {now}", f"Na 85. urodziny Anny, {now}", f"К 85-му дню рождения Анны, {now}", f"До 85-го дня народження Анни, {now}",
                 f"Für Anna zum 85sten Geburtstag, {now}", f"Anna, jetzt 84, erzählte es {last}.", f"Anna wird {now} 85 Jahre alt.", f"Z okazji 85-tych urodzin Anny, {now}", f"Anna kończy 85 lat 14 marca {now}.",
                 f"К 85-летию Анны, {now}", f"К 85-летию бабушки, {now}", f"Анне исполняется 85 лет 14 марта {now}.", f"До 85-річчя Анни, {now}", f"Анні виповнюється 85 років 14 березня {now}.",
                 f"Pour le 85e anniversaire d’Anna, {now}", f"85e anniversaire de notre mère, {now}", f"Anna fête ses 85 ans en {now}.", f"85.º aniversário da Ana, {now}", f"85.º aniversário da avó, {now}", f"Ana faz 85 anos em {now}.", f"Ana completou 85 anos em {last}.",
                 "Anna turns 85.", "Anna, now 84, told this story.", "Anna kończy 85 lat.", "For Anna on her 85th birthday",
                 # The death, the years or the thing belong to somebody else.
                 f"Tom Mill (1880–1950) was her grandfather. Anna turns 85 in {now}.", f"Jan Mill died in 1990. Anna turned 85 in {last}.", f"Jan died in 1990, and Anna turned 85 in {last}.", f"Ewa, whose father died in 1990, turned 60 in {last}.",
                 f"Jan died in 1990. She turned 85 in {last}.", f"Anna Mill</p><p>Jan Mill died in 1990. Anna turned 85 in {last}.", f"Anna Mill turned 85 in {last}. Jan Mill died in 1990.", f"Anna fell in May {now}, two days before her 85th birthday.", f"The head of the school turned 85 in {last}.", f"Anna Mill turned 85 in {last}.", f"Mrs Church turned 85 in {last}.", f"Anna’s 85th birthday in {last} fell on the day Jan died in 1942.",
                 f"Anna turned 85 in {last}; the book on the mill covers the years to {now + 4}.")
        for text in noted:
            with self.subTest(noted=text):
                self.assertEqual(self.note_lines(f"<p>{text}</p>"), [2])
        quiet = ("He died on his 85th birthday in 1979", "Jan Mill died on his 85th birthday in 1979.", "aged 84 at her death in 1962", f"85th anniversary of the parish in {now}", "On his 21st birthday in 1890 he married.",
                 "Jan had his 85th birthday in 1978 and died in 1979.", "Jan Mill (1894–1979) had his 85th birthday in 1979.", f"Mill Street, now 12, was sold in {now - 9}.", f"The road turns 20 degrees on the map of {now - 9}.",
                 f"Akt 5, now 12, copied in {now - 9}.", f"The mill is now 12 flats ({now - 9}).", "Jan, now 84, told it in 1906. We read the book in 2024.",
                 "Jan Mill (1920–1990) turned 60 in 1980.", "Anna Mill (1920–1990) on her 60th birthday, 1980", "Ян Мельник (1920–1990) отметил 60-й день рождения в 1980 году.", "Jan Mill died in 1990. He celebrated his 60th birthday in 1980.",
                 "Jan fell at Monte Cassino in May 1944, two days before his 21st birthday.", "Jan Mill was shot in 1942 on his 20th birthday.", "Jan turned 21 in 1940. He was killed in 1943.", "Jan Mill turned 60 in 1980. Jan Mill died in 1985.",
                 "The library turned 50 in 1990.", "The parish turns 100 in 2025.", "In 1990 the firm turned 75.", "The library in Radom turned 50 in 1990.", "The 100th birthday of the school was in 1990.", "Zum 100. Geburtstag des Vereins 2001", "W 100. urodziny szkoły, 2001",
                 "The house is now 80 years old (2020).", f"Długa 5, now 12, seen in {last}.")
        for text in quiet:
            with self.subTest(quiet=text):
                self.assertEqual(self.note_lines(f"<p>{text}</p>"), [])
        # A death beside one person ends no review of the next one.
        self.assertEqual(self.note_lines("<p>He died on his 85th birthday in 1979.</p>", f"<p>Anna turns 85 in {now}.</p>"), [3])

    def test_dead_people_get_no_age_note(self) -> None:
        """Q1987"""
        for text in ("Louis Martin est mort en 1944, la veille de son 22e anniversaire.", "Marie Martin est décédée en 2004, peu après son 80e anniversaire.", "Karl Groß fiel 1943 bei Orel, zwei Tage vor seinem 21. Geburtstag.",
                     "Karl Groß fiel im Juli 1943 bei Orel, zwei Tage vor seinem 21. Geburtstag.", "Photo of Jan Mill’s 60th birthday, 1980. Jan Mill died in 1985.", "Foto zum 80. Geburtstag von Grete Groß, 1999. Grete Groß starb 2004.",
                     "Zdjęcie z 75. urodzin Jana Nowaka, 1995. Jan Nowak zmarł w 1999 r.", "Photo du 75e anniversaire de Marie Martin (1921–2000), 1996", "75th birthday of Mary Martin (1921–2000), 1996", "75. Geburtstag von Marie Martin (1921–2000), 1996",
                     "75. urodziny Marii Nowak (1921–2000), 1996", "75-летие Марии Орловой (1921–2000), 1996", "For his 75th birthday in 1995 the family met in Leeds; Jan died in 1999.", "Photo of Jan Mill (1920–1990) on his 60th birthday, 1980",
                     "Her brother Jan Mill (1920–1990) turned 60 in 1980.", "Jan Nowak zginął w 1944 r., miesiąc przed 23. urodzinami.", "Іван Коваль загинув у 1944 році, за місяць до свого 21-річчя.", "Иван Орлов погиб в 1943 году, за день до своего 20-летия."):
            with self.subTest(quiet=text):
                self.assertEqual(self.note_lines(f"<p>{text}</p>"), [])
        now, last = NOW, NOW - 1
        for text in (f"Photo of Anna Mill’s 85th birthday, {last}. Jan Mill died in 1985.", f"Photo of Anna’s 85th birthday with Jan Mill, {last}. Jan Mill died in {last}.", f"Foto zum 80. Geburtstag von Grete Groß, {last}. Karl Groß starb 2004.",
                     f"Zdjęcie z 85. urodzin Janiny Nowak, {last}. Jan Nowak zmarł w 1999 r.", f"For her 85th birthday in {last} the family met in Leeds; Jan died in {last}.", f"For his 85th birthday in {last} the family met in Leeds; Jan died in 1999.",
                     f"Jan died in 1990; his son turned 60 in {last}.", f"Anna, wife of Jan Mill (1940–1998), turned 85 in {last}.", f"Anna married Jan Mill (1940–1998) and turned 85 in {last}.", f"Jan Mill (1940–1998) married Anna, who turned 85 in {last}.",
                     f"85th birthday of Anna, widow of Jan Mill (1940–1998), {last}", f"Jan Mill died in 1990. The 85th birthday in {last}."):
            with self.subTest(noted=text):
                self.assertEqual(self.note_lines(f"<p>{text}</p>"), [2])

    def test_more_words_for_a_present_age(self) -> None:
        """Q1987"""
        now, last = NOW, NOW - 1
        for text in (f"Anna is now 84 ({last}).", f"Anna, now 84 ({last})", f"Anna ist jetzt 84 ({last}).", f"Anna wird 85 ({now}).", f"Anna, dziś 84-letnia, opowiadała w {last} roku.", f"Anna, obecnie 84 lata, mieszka w Radomiu ({last}).", f"Anna ma teraz 84 lata ({now}).",
                     f"Анна, сейчас 84 года, рассказала в {last}.", f"Анна, нині 84 роки, розповіла {last}.", f"Les 85 ans d’Anna, {last}"):
            with self.subTest(noted=text):
                self.assertEqual(self.note_lines(f"<p>{text}</p>"), [2])
        for text in ("The total is now 84 (2026).", "The mill is now 84 (2026).", "The index is now 84 (2026).", "Die Auflage ist jetzt 84 (2026).", "Das Blatt wird 85 (2020).", "Karl wird 21 (1890).", "Karl wird 85 (1999). Karl starb 2004.", "Dom, dziś 84-letni, stoi w Radomiu (2020).",
                     "Dziś 84-letni budynek stoi pusty (2020).", "Минуло, сейчас 50 лет спустя, 2020", "Завод, сейчас 84 года, 2020", "Школа, нині 84 роки, 2020", "Les 80 ans de la Libération, 2024", "Les 50 ans de mariage, 1990", "Anna, obecnie 50 lat po wojnie, 1995"):
            with self.subTest(quiet=text):
                self.assertEqual(self.note_lines(f"<p>{text}</p>"), [])

    def test_pictures_that_only_a_style_names(self) -> None:
        """Q1993"""
        for name in ("j.jpg", "my k.png", "l.svg", "interviews/eva.png"):
            self.file(name, PNG)
        body = ("<style>/* url(c.jpg) */ .y { background:url(j.jpg) }\n.z { background:url( 'my%20k.png' ) } .q { background:url(#a) url(none.jpg) url(data:image/png;base64,AA) url(interviews/eva.png) }</style>", '<p style="background:url(&quot;l.svg&quot;)">a</p>')
        text, out, err = self.copy(*body)
        self.assertIn("url(data:image/png;base64,AA) url(interviews/eva.png)", text)
        self.assertEqual(text.count(f"url(data:image/png;base64,{base64.b64encode(PNG).decode()})"), 3)
        self.assertIn("Inside the copy: 1 picture, without its metadata.", out)
        self.assertNotIn("Send these files", out)
        self.assertIn("interviews/eva.png on line 3: it may hold an interview", err)
        self.assertIn("j.jpg\n", self.run_tool(build_pdf, "--html", self.html, "--check-only")[1])

    def test_pictures_of_a_style_lose_their_metadata(self) -> None:
        """Q1993: the copy told the reader to send the original file, with the private text that a camera or a program adds."""
        self.file("a.png", PNG[:33] + chunk(b"tEXt", b"Comment\0Eva Mill") + PNG[33:])
        self.file("drawing.svg", b"<svg/>")
        for body in ('<style>\n.y { background:url("a.png") }</style><p>a</p>', "<div style='background-image:URL( \"a.png\" )'>a</div>", '<table background="a.png"><tr><td>a</td></tr></table>'):
            with self.subTest(body=body):
                text, out, err = self.copy(body)
                self.assertIn(base64.b64encode(PNG).decode(), text)
                self.assertNotIn("a.png", text + out)
                self.assertEqual(err, "")
        for body in ('<style>.y { background:url("drawing.svg") }</style><p>a</p>', '<table background="drawing.svg"><tr><td>a</td></tr></table>', '<table background=" drawing.svg "><tr><td>a</td></tr></table>'):
            text, out, _ = self.copy(body)
            self.assertIn(body, text)
            self.assertTrue(out.endswith(SEND + "  drawing.svg\n"), out)
        # The letters of a picture can look like a phone number or an identity number.
        number = PNG[:33] + chunk(b"IDAT", bytes(1) + base64.b64decode("/48/601/234/567/+48/601234567/85010112345/AA")) + PNG[33:]
        self.file("b.png", number)
        text, out, err = self.copy('<table background="b.png"><tr><td>a</td></tr></table>')
        self.assertIn(base64.b64encode(number).decode(), text)
        self.assertIn("Hidden: 0 private details", out)
        self.assertEqual(err, "")
        self.file("a.png", PNG[:40])
        self.assertIn("review the picture on line 3: this script cannot remove its metadata", self.copy('<style>\n.y { background:url("a.png") }</style><p>a</p>')[2])

    def test_words_that_also_tell_of_things(self) -> None:
        """Q1987: one ordinary sentence for each word."""
        for text in ("Le 50e anniversaire de mariage en 1990", "80e anniversaire de la Libération, 2024", "50.º aniversário da paróquia, 1990", "50.º aniversário de casamento, 1990", "85-летие завода, 2020", "К 75-летию Победы, 2020", "Завод отметил 85-летие в 2020 году.",
                     "До 85-річчя школи, 2020", "Заводу исполняется 85 лет в 2020 году.", "Школі виповнюється 85 років у 2020 році.", "Parafia kończy 85 lat w 2020 roku.", "Das Haus wird 2020 85 Jahre alt.", "Haus Nr. 5, jetzt 84, steht seit 1930.", "Es sind jetzt 84 Akten (2020).",
                     "La paroisse fête ses 85 ans en 2020.", "A paróquia faz 85 anos em 2020.", "Faz 85 anos que a casa foi vendida (2020).", "A escola completou 85 anos em 2020.", "Dom kończy 85 lat w 2020 r.", "Der 50. Jahrestag war 1990.", "Obchodził 50. rocznicę ślubu w 1990 r."):
            with self.subTest(text=text):
                self.assertEqual(self.note_lines(f"<p>{text}</p>"), [])

    def test_birthday_search_is_fast(self) -> None:
        """Q1987: one line of 200 KB"""
        for unit in ("now 84, ", "85th birthday ", "1" * 20, "turns 85 1999 ", ", ", "a", "turned 60 in 1980 ", "Jan (1920–1990) turned 60 in 1980. ", "Jan died in 1990, 60th birthday 1980 ", "85-летие ", "85e anniversaire de ", "the parish of ", "İ 85 "):
            with self.subTest(unit=unit):
                start = time.process_time()
                build_pdf.age_places(unit * (200_000 // len(unit)))
                self.assertLess(time.process_time() - start, 6)

    def inside(self, text: str) -> list[bytes]:
        return [base64.b64decode(part) for part in re.findall(r'src="data:image/[\w+]+;base64,([^"]*)"', text)]

    def test_the_picture_goes_inside_the_copy(self) -> None:
        """Q1993"""
        self.file("scans/act7.png", PNG)
        self.file("scans/act8.png", PNG)
        body = '<figure><a href="scans/act7.png"><img src="scans/act7.png" alt="Act 7"></a></figure>'
        text, out, err = self.copy(body, body)
        self.assertEqual(self.inside(text), [PNG] * 2)
        self.assertNotIn("act7.png", text)
        self.assertNotIn("Send these files", out)
        self.assertIn("Hidden: 0 private details", out)
        self.assertIn("Inside the copy: 1 picture, without its metadata.\n", out)
        self.assertEqual(err, "")
        self.assertIn(body, self.html.read_text(encoding="utf-8"))
        text, out, _ = self.copy(body, '<p><a href="scans/act8.png">Act 8</a></p>')
        self.assertTrue(out.endswith(SEND + "  scans/act8.png\n"), out)
        self.assertIn('<a href="scans/act8.png">Act 8</a>', text)

    def test_a_drawing_stays_a_file(self) -> None:
        """Q1993: nobody can be sure of all hidden text of an SVG."""
        self.file("fan.svg", b'<svg xmlns="http://www.w3.org/2000/svg"><text>Ada Roe</text></svg>')
        self.file("c.gif", b"GIF89a\1\0\1\0\0\0\0;")
        body = '<p><a href="fan.svg"><img src="fan.svg" alt="fan"></a><img src="c.gif" alt="c"></p>'
        text, out, err = self.copy(body)
        self.assertIn(body, text)
        self.assertTrue(out.endswith(SEND + "  fan.svg\n  c.gif\n"), out)
        self.assertNotIn("Inside the copy", out)
        self.assertEqual(err, "")

    def test_pictures_that_the_report_holds_already(self) -> None:
        """Q1993"""
        photo = PNG[:33] + chunk(b"tEXt", b"Comment\0Eva Mill") + PNG[33:]
        address = "data:image/png;base64," + base64.b64encode(photo).decode()
        text, out, err = self.copy(f'<style>p {{ background:url({address}) }}</style>', f'<p style="background:url(\'{address}\')"><img src="{address[:60]}\n{address[60:]}" alt="a"></p>', "<p>eva@example.org</p>")
        self.assertEqual(text.count(base64.b64encode(PNG).decode()), 3)
        self.assertNotIn(address[-60:], text)
        self.assertIn("Inside the copy: 1 picture, without its metadata.", out)
        self.assertEqual(err, "")
        self.assertIn("line 5", out)  # The lines keep their numbers.
        for bad in ("data:image/gif;base64,R0lGODlhAQABAAAAADs=", "data:image/svg+xml,%3Csvg/%3E"):
            with self.subTest(bad=bad[:30]):
                text, out, err = self.copy(f'<p><img src="{bad}" alt="a"></p>')
                self.assertIn(bad, text)
                self.assertIn("review the picture on line 2: this script cannot remove its metadata", err)
                self.assertNotIn("Inside the copy", out)

    def test_damaged_pictures_stay_files(self) -> None:
        """Q1993"""
        text = chunk(b"tEXt", b"Comment\0Eva Mill")
        webp = b"WEBPVP8L\6\0\0\0\x2fabcdeEXIF\4\0\0\0Eva "
        bad = {"swallowed.jpg": JPEG[0] + JPEG[1] + segment(0xDB, b"Eva Mill") + b"".join(JPEG[2:]), "unknown.jpg": JPEG[0] + segment(0xF0, b"Eva") + b"".join(JPEG[1:]),
               "name.png": PNG[:33] + text.replace(b"tEXt", b"TEXt") + PNG[33:], "known.png": PNG[:33] + text.replace(b"tEXt", b"gAMA") + PNG[33:],
               "name.webp": b"RIFF" + len(webp).to_bytes(4, "little") + webp.replace(b"EXIF", b"EXIG"), "size.webp": b"RIFF" + (len(webp) + 9).to_bytes(4, "little") + webp}
        for name, data in bad.items():
            with self.subTest(name=name):
                self.file(name, data)
                made, out, err = self.copy(f'<p><img src="{name}" alt="a"></p>')
                self.assertEqual(self.inside(made), [])
                self.assertIn("review the picture on line 2: this script cannot remove its metadata", err)
                self.assertTrue(out.endswith(SEND + f"  {name}\n"), out)
        self.assertEqual(build_pdf.clean_raster(b"RIFF" + len(webp).to_bytes(4, "little") + webp)[1], b"RIFF\x12\0\0\0" + webp[:18])
        for cut in (b"".join(JPEG[:-1]), b"".join(JPEG[:-1])[:-9], PNG[:-12], PNG[:-1]):
            self.assertEqual(build_pdf.clean_raster(cut)[1], b"")
        frames = b""
        for _ in range(2000):  # A frame inside a frame is no picture.
            frames = b"ANMF" + (len(frames) + 16).to_bytes(4, "little") + b"\0" * 16 + frames
        self.assertEqual(build_pdf.clean_raster(b"RIFF" + (len(frames) + 4).to_bytes(4, "little") + b"WEBP" + frames)[1], b"")
        start = time.process_time()
        for data in (b"\xff\xd8" + b"\xff" * 200_000, b"\xff\xd8" + b"\xff\xfe\0\2" * 50_000, PNG[:33] + chunk(b"tEXt", b"") * 16_000, b"".join(JPEG[:-1]) + b"\xff\0" * 100_000):
            build_pdf.clean_raster(data)
        self.assertLess(time.process_time() - start, 6)

    def test_metadata_stays_out(self) -> None:
        """Q1993"""
        private = (segment(0xE1, TURN), segment(0xE1, b"http://ns.adobe.com/xap/1.0/\0" + GPS), segment(0xED, b"Eva Mill"), segment(0xFE, b"Eva Mill"), segment(0xE2, b"MPF\0Eva"))
        self.file("a.jpg", JPEG[0] + JPEG[1] + b"".join(private) + b"".join(JPEG[2:]) + b"\xff\xd8 Eva " + GPS + b"\xff\xd9")
        self.file("b.png", PNG[:33] + chunk(b"tEXt", b"Comment\0Eva Mill") + chunk(b"iTXt", b"XML:com.adobe.xmp\0\0\0\0\0" + GPS) + chunk(b"eXIf", TURN[6:]) + PNG[33:] + b"Eva")
        riff = b"WEBP" + b"VP8X" + (10).to_bytes(4, "little") + b"\x0c" + b"\0" * 9 + b"VP8L\2\0\0\0\x2fb" + b"EXIF" + len(TURN).to_bytes(4, "little") + TURN + b"\0" * (len(TURN) % 2) + b"XMP \4\0\0\0Eva "
        self.file("c.webp", b"RIFF" + len(riff).to_bytes(4, "little") + riff)
        text, out, err = self.copy('<p><img src="a.jpg" alt="a"><img src="b.png" alt="b"><img src="c.webp" alt="c"></p>')
        photos = self.inside(text)
        self.assertEqual(len(photos), 3)
        for photo in photos:
            self.assertNotIn(b"Eva", photo)
            self.assertNotIn(b"GPS", photo)
            self.assertIn(b"\x12\x01\x03\0\x01\0\0\0\x06", photo)  # The photo still stands upright.
        self.assertTrue(photos[0].endswith(b"".join(JPEG[1:])))
        self.assertEqual(int.from_bytes(photos[2][4:8], "little"), len(photos[2]) - 8)
        self.assertNotIn("GPS", err)
        self.assertNotIn("Send these files", out)

    @unittest.skipUnless(Image, "needs Pillow")
    def test_cleaned_photos_show_the_same_picture(self) -> None:
        """Q1993"""
        photo = Image.effect_noise((60, 40), 90).convert("RGB")
        for kind, options in (("JPEG", {"progressive": True}), ("JPEG", {}), ("PNG", {}), ("WEBP", {"lossless": True})):
            with self.subTest(kind=kind, **options):
                exif, data = Image.Exif(), io.BytesIO()
                exif[0x112], exif[0x10E] = 6, "Eva Mill"
                photo.save(data, kind, exif=exif, **options)
                clean = build_pdf.clean_raster(data.getvalue())[1]
                self.assertNotIn(b"Eva", clean)
                with Image.open(io.BytesIO(data.getvalue())) as old, Image.open(io.BytesIO(clean)) as new:
                    self.assertEqual(old.convert("RGB").tobytes(), new.convert("RGB").tobytes())
                    self.assertEqual(new.getexif().get(0x112), 6)
                    self.assertEqual(len(new.getexif()), 1)

    def test_pictures_that_stay_out(self) -> None:
        """Q1993: the copy must not embed a picture from an interview."""
        self.file("interviews/eva.png", PNG)
        with contextlib.suppress(OSError, NotImplementedError):
            (self.root / "eva.png").symlink_to("interviews/eva.png")
            self.assertEqual(self.inside(self.copy('<p><img src="eva.png" alt="a"></p>')[0]), [])
        text, out, err = self.copy('<p><img src="interviews/eva.png" alt="a"></p>')
        self.assertEqual(self.inside(text), [])
        self.assertIn("Note: review the picture on line 2: it may show a living person or a private detail, so the copy does not hold it.", err)
        self.assertNotIn("Send these files", out)

    def test_a_link_around_its_own_picture_is_no_loss(self) -> None:
        """Q1996"""
        for body, count in (('<a href="fan.svg"><img src="fan.svg"></a>', 0), ('<a href="./fan.svg">\n <img src="fan.svg"/> </a>', 0), ('<a href="fan.svg"><span><img src="fan.svg"></span></a>', 0),
                            ('<a href="big.svg"><img src="fan.svg"></a>', 1), ('<a href="fan.svg">Open the picture</a><img src="fan.svg">', 1), ('<a href="fan.svg"><img src="fan.svg"> Act 7</a>', 1),
                            ('<a href="fan.svg"><img src="fan.svg"></a><a href="b.svg">b</a>', 1), ('<a href="fan.svg"><img src="fan.svg"><img src="b.svg"></a>', 1)):
            with self.subTest(body=body):
                text, found = build_pdf.drop_local_links(body)
                self.assertEqual(found, count)
                self.assertNotIn("href", text)

    def test_a_tree_page_becomes_a_pdf(self) -> None:
        """Q1997"""
        ged = self.root / "in.ged"
        ged.write_text("\n".join(["0 HEAD", "1 CHAR UTF-8", indi("I1", "Ada /Roe/", *OLD), "0 TRLR", ""]), encoding="utf-8")
        browser = self.browser("(here / 'staged.html').write_bytes((out.parent / 'report.html').read_bytes())\nout.write_bytes(done)\n")
        for tool, flags in ((family_tree, ()), (ancestor_fan, ("--person", "@I1@"))):
            with self.subTest(tool=tool.__name__):
                self.html.unlink()
                self.assertEqual(self.run_tool(tool, ged, "-o", self.html, "--paper", "A3", *flags)[0], 0)
                code, out, err, _ = self.export(browser)
                self.assertEqual((code, err), (0, ""))
                self.assertIn("Built PDF: ", out)
                staged = (self.root / "staged.html").read_text(encoding="utf-8")
                self.assertTrue(staged.endswith(self.html.read_text(encoding="utf-8")))
                self.assertIn("script-src &#x27;none&#x27;", staged)
                for option in ("--check-only", "--family-copy"):
                    code, out, err = self.run_tool(build_pdf, "--html", self.html, option)
                    self.assertEqual((code, out), (2, ""))
                    self.assertIn(f"Leave out {option}", err)
        self.html.write_text("<title>M</title><p>x</p><script>1</script>", encoding="utf-8")
        self.assertEqual(self.export(browser)[0], 1)
