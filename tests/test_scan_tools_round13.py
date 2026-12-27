"""Check name search, scan sheets and download checks on fictional files."""
import io
import json
import struct
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from scripts import evidence_crop, hash_artifact, htr_search, scan_montage

try:
    from PIL import Image
except ImportError:
    Image = None

WEBP = b"RIFF" + struct.pack("<I", 40) + b"WEBPVP8 " + b"\x01" * 32
PNG = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 4) + b"tEXt" + b"a" * 8 + struct.pack(">I", 0) + b"IEND" + b"\0" * 4


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path

    def run_tool(self, tool, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = tool.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()


class Search(Folder):
    def search(self, *texts, terms, extra=()):
        for old in self.root.glob("p*.txt"):
            old.unlink()
        for number, text in enumerate(texts, 1):
            self.write(f"p{number}.txt", text)
        args = [self.root, *(part for term in terms for part in ("--term", term)), *extra]
        self.text = self.run_tool(htr_search, *args)[1]
        return json.loads(self.run_tool(htr_search, *args, "--json")[1])["matches"]

    def hit(self, text, term, *extra):
        found = self.search(text, terms=[term], extra=extra)
        return next(iter(found[0]["terms"].values())) if found else None

    def marks(self, text, term):
        hit = self.hit(text, term)
        return hit and (hit["edits"], sorted(k for k, v in hit.items() if v is True))

    def order(self, *texts, term):
        return [match["page"] for match in self.search(*texts, terms=[term])]


class TestJsonPage(Search):
    def read(self, data, fields=("text",)):
        return htr_search.read_lines(self.write("page.json", json.dumps(data, ensure_ascii=False)), list(fields))

    def test_text_in_one_field(self):
        """Q1270"""
        self.assertEqual(self.read({"text": "Dnia 3 maja\nochrzczony Jan Kowalski"}), [["Dnia 3 maja"], ["ochrzczony Jan Kowalski"]])
        page = self.root / "page.json"
        code, out, _ = self.run_tool(htr_search, page, "--term", "Kowalski", "--locations")
        self.assertEqual(code, 0)
        self.assertIn("[lines=2] 'ochrzczony Jan Kowalski'", out)
        self.assertEqual(self.read({"text": "a\r\n\n b", "page": 4}), [["a"], [" b"]])
        self.assertEqual(self.read({"ocr": "Jan Lis", "text": 5}, ["ocr"]), [["Jan Lis"]])
        self.assertEqual(self.read({"a": "Jan\nLis", "b": "Jan\nLiss"}, ["a", "b"]), [["Jan"], ["Lis", "Liss"]])
        self.assertEqual(self.read({"text": " "}), [])
        # Two readings of a wrapped name must not be mixed.
        self.write("page.json", json.dumps({"a": "Nowa-\nlski", "b": "Kowa-\ncki"}))
        self.assertIn("matched (>=1 terms): 0", self.run_tool(
            htr_search, page, "--term", "Kowalski", "--json-field", "a", "--json-field", "b", "--max-edits", "0")[1])

    def test_unknown_object_names_its_keys(self):
        """Q1270"""
        with self.assertRaises(ValueError) as caught:
            self.read({"page": 1, "transcription": "Jan Kowalski syn Piotra", "anna@example.org": "x"})
        message = str(caught.exception)
        for part in ("'lines'", "'page'", "'transcription'", "--json-field transcription", "1 other"):
            self.assertIn(part, message)
        self.assertNotIn("example.org", message)
        self.assertNotIn("Piotra", message)
        for data, part in (({}, "no keys"), ({"text": ["a"]}, "'text'")):
            with self.assertRaisesRegex(ValueError, part):
                self.read(data)

    def test_other_shapes_stay(self):
        """Q1270"""
        self.assertEqual(self.read({"lines": ["a\nb"], "text": "c"}), [["a\nb"]])
        self.assertEqual(self.read([{"text": "a"}]), [["a"]])
        with self.assertRaises(htr_search.CropNote):
            self.read({"region_id": "X-1", "image_sha256": "0", "box_pixels": [], "text": "a"})
        with self.assertRaisesRegex(ValueError, "NUL"):
            self.read({"text": "a\0b"})


class TestDownloads(Folder):
    def check(self, name, data):
        path = self.write(name, data)
        code, out, err = self.run_tool(hash_artifact, path, "--json")
        record = json.loads(out)
        self.assertIn(record.get("advice", ""), err + record.get("advice", ""))
        _, _, err = self.run_tool(hash_artifact, path)
        return code, record, err

    def test_text_saved_as_a_scan(self):
        """Q1248"""
        for name, data in (("akt.pdf", "Access denied. Please log in. token=abc"), ("scan.jpeg", '{"error": "token=abc"}'),
                           ("a.png", "Доступ запрещён"), ("a.jp2", "x" * 4095 + "ą" * 9),
                           ("b.jpg", "<?xml version='1.0'?><Error>token=abc</Error>")):
            with self.subTest(name):
                code, record, err = self.check(name, data)
                self.assertEqual(code, 1)
                self.assertIn("holds text", err)
                self.assertIn("ownload it again", err)
                self.assertNotIn("abc", err + json.dumps(record))
        for size in (500, 200_000):
            self.assertIn("only zero bytes", self.check("z.jpg", b"\0" * size)[2])

    def test_other_bytes_keep_the_old_words(self):
        """Q1248"""
        for name, data in (("a.jpg", b"\x01\x02\xff\xfescan" * 50), ("a.pdf", "\n%PDF-1.4\n1 0 obj"), ("a.jpg", b"\0" * 5000 + b"x"),
                           ("a.svg", "<!DOCTYPE svg><svg/>"), ("a.jpg", b"\0" * 400 + b"text")):
            with self.subTest(name=name, data=data[:9]):
                code, record, err = self.check(name, data)
                self.assertEqual(code, 1)
                self.assertNotIn("advice", record)
                self.assertNotIn("ownload", err)
        for name, data in (("a.txt", "Access denied"), ("a.json", "{}"), ("a.csv", "a,b"), ("a.webp", WEBP)):
            self.assertEqual(self.check(name, data)[0], 0)

    def test_wrong_extension_gets_a_name(self):
        """Q1247"""
        code, record, err = self.check("scan.jpg", WEBP)
        self.assertEqual(code, 1)
        self.assertEqual(record["warning"], "extension .jpg expects jpeg, but bytes look like webp")
        self.assertIn("scan.webp", err)
        self.assertIn("register", err)
        self.assertNotIn("incomplete", err)
        err = self.check("scan.jpg", WEBP[:30])[2]
        self.assertIn("scan.webp", err)
        self.assertIn("incomplete", err)
        self.assertIn("scan.png", self.check("scan.jpg", PNG)[2])
        self.assertIn("a.b.avif", self.check("a.b.jpg", b"\0\0\0\x20ftypavif" + b"\0" * 20)[2])
        err = self.check("scan.pdf", b"PK\x05\x06" + b"\0" * 18)[2]
        self.assertIn(".docx", err)
        self.assertNotIn("incomplete", err)
        self.assertNotIn("ename", self.check("scan.jpg", b"\x1f\x8b" + b"\1" * 30)[2])

    def test_folder(self):
        """Q795"""
        (self.root / "my scans").mkdir()
        code, out, err = self.run_tool(hash_artifact, self.root / "my scans")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("folder", err)
        self.assertIn("my scans'/*", err)
        self.assertIn("file not found", self.run_tool(hash_artifact, self.root / "none")[2])
        good = self.write("a.webp", WEBP)
        code, out, _ = self.run_tool(hash_artifact, self.root / "my scans", good)
        self.assertEqual(code, 2)
        self.assertIn("a.webp", out)


class TestPillowAdvice(Folder):
    def test_steps_work_on_a_managed_python(self):
        """Q1260"""
        for tool, args in ((scan_montage, (self.root, "--out", self.root / "o", "--box", "0,0,1,1")),
                           (evidence_crop, ("--case-dir", self.root))):
            with self.subTest(tool.__name__), mock.patch.dict(sys.modules, {"PIL": None}):
                code, _, err = self.run_tool(tool, *args)
                self.assertEqual(code, 2)
                name = tool.__name__.rsplit(".", 1)[-1] + ".py"
                self.assertIn("Pillow is required", err)
                self.assertNotIn("`pip install", err)
                self.assertIn("-m venv .venv", err)
                self.assertIn("-m pip install pillow", err)
                self.assertIn("uv run --no-project --with pillow", err)
                self.assertGreaterEqual(err.count(name), 2)
                self.assertNotIn("(`pip install pillow`)", tool.__doc__)


@unittest.skipUnless(Image, "Pillow is not installed")
class TestSheets(Folder):
    def frames(self, *names, size=(40, 60)):
        for name in names:
            path = self.root / "scans" / name
            path.parent.mkdir(exist_ok=True)
            Image.new("L", size, 200).save(path)

    def sheet(self, *args):
        self.run_count = getattr(self, "run_count", 0) + 1
        return self.run_tool(scan_montage, self.root / "scans", "--out", self.root / f"out{self.run_count}",
                             "--box", "0.1,0.1,0.9,0.9", *args)

    def test_half_of_an_upright_page(self):
        """Q1259"""
        self.frames(*(f"f_{n:04d}.png" for n in range(1, 7)))
        for half in ("right", "left"):
            code, _, err = self.sheet("--half", half)
            self.assertEqual(code, 0)
            self.assertIn("1-6", err)
            self.assertIn("--half none", err)
            self.assertIn("auto", err)
        self.frames("f_0009.png", size=(90, 60))
        self.assertIn("1-6", self.sheet("--half", "right")[2])
        for args in (("--half", "auto"), ("--half", "none"), ("--half", "right", "--first", "9"), ("--half", "right", "--rotate", "90", "--last", "6")):
            with self.subTest(args):
                self.assertNotIn("not wider than", self.sheet(*args)[2])

    def test_photos_follow_date_and_time(self):
        """Q977"""
        self.frames("IMG_20240512_143022.jpg", "IMG_20240512_143105.jpg", "IMG_20240513_091500.jpg")
        frames = scan_montage.select_frames(self.root / "scans", None, None)
        self.assertEqual([p.stem[-6:] for p in frames], ["143022", "143105", "091500"])
        code, out, err = self.sheet()
        self.assertEqual(code, 0)
        self.assertIn("strip-20240512143022-20240513091500.jpg", out)
        self.assertNotIn("Missing", err)
        self.assertNotIn("Sampling moves", self.sheet("--step", "2")[2])
        self.frames("f_0001.jpg", "f_0003.jpg")
        self.assertIn("Missing in range: 2", self.sheet("--last", "3")[2])
        # Two phones can write the time with and without milliseconds.
        self.frames("IMG_20240513_143022.jpg", "PXL_20240512_143022123.jpg", "IMG_20240512_143021.jpg")
        names = [p.stem[4:19] for p in scan_montage.select_frames(self.root / "scans", 20240000000000, None)]
        self.assertEqual((names, len(names)), (sorted(names), 6))

    def test_upright_note_with_two_faults(self):
        """Q1259, Q874"""
        self.frames("f_0001.png", "f_0004.png", "Screenshot 2026-05-12 at 14.03.22.png")
        err = self.sheet("--half", "right")[2]
        for part in ("Missing in range: 2-3", "1, 4", "screenshot"):
            self.assertIn(part, err)


class TestFrameNames(Folder):
    def token(self, name):
        return scan_montage.frame_token(Path(name))

    def test_photo_stamps(self):
        """Q977"""
        for name, token in (("20240512-143022.jpg", "20240512143022"), ("PXL_20240512_143022123.jpg", "20240512143022123"),
                            ("IMG_20240512_001500.jpg", "20240512001500"), ("IMG_20240512_143022 (1).jpg", "20240512143022"),
                            # Ordinary numbers keep their reading.
                            ("20240512_000123.jpg", "000123"), ("20240512_0012.jpg", "0012"), ("18790512_143022.jpg", "143022"),
                            ("20240512_143022_0007.jpg", "0007"), ("20249912_143022.jpg", "143022"), ("20240512_999999.jpg", "999999"),
                            ("IMG-20240512-WA0003.jpg", "0003"), ("120240512_143022.jpg", "143022"), ("f_0034.jpg", "0034")):
            with self.subTest(name):
                self.assertEqual(self.token(name), token)

    def test_screenshot_time(self):
        """Q874"""
        for name in ("Screenshot 2026-05-12 at 14.03.22.png", "Screenshot 2026-05-12 at 2.03.22\u202fPM.png",
                     "Zrzut ekranu 2026-05-12 o 14.03.22.png", "Снимок экрана 2026-05-12 в 14.03.22.png",
                     "Bildschirmfoto 2026-05-12 um 14.03.22.png", "Screenshot 2026-05-12 at 14.03.22 (2).png"):
            with self.subTest(name):
                self.assertIsNone(self.token(name))
        for name, token in (("0007 Screenshot 2026-05-12 at 14.03.22.png", "0007"), ("Screenshot 2026-05-12 at 14.03.22 f_0012.png", "0012"),
                            ("act 1879-05-12 no 14.03.22.png", "22"), ("Screenshot 12.png", "12")):
            with self.subTest(name):
                self.assertEqual(self.token(name), token)
        self.write("Screenshot 2026-05-12 at 14.03.22.png", PNG)
        code, out, err = self.run_tool(scan_montage, self.root, "--audit-only", "--first", 22, "--last", 22)
        self.assertEqual((code, json.loads(out)["unnumbered"]), (1, ["Screenshot 2026-05-12 at 14.03.22.png"]))
        self.assertIn("Add a frame number", err)

    def test_audit_names_the_subfolder(self):
        """Q877"""
        self.write("vol1/f_0001.png", PNG)
        self.write("notes.txt", "x")
        code, out, err = self.run_tool(scan_montage, self.root, "--audit-only", "--first", 1, "--last", 2)
        self.assertEqual((code, json.loads(out)["missing"], json.loads(out)["unsupported_files"]), (1, [[1, 2]], {".txt": 1}))
        self.assertIn("vol1", err)
        self.write("f_0009.png", PNG)
        self.assertEqual(self.run_tool(scan_montage, self.root, "--audit-only", "--first", 1, "--last", 2)[2], "")
        (self.root / "empty").mkdir()
        self.assertEqual(self.run_tool(scan_montage, self.root / "empty", "--audit-only", "--first", 1, "--last", 2)[2], "")

    def test_names_stay_fast(self):
        start = time.process_time()
        for text in ("20240512_", "2026-05-12 a", "2026-05-12", "1.", "20"):
            self.token((text * 250)[:250] + ".jpg")
        self.assertLess(time.process_time() - start, 5)


INSIDE = ["inside_longer_word"]
GAP = ["gap_in_reading"]
CROSSES = ["crosses_words"]


class TestNames(Search):
    def test_patronymic(self):
        """Q1267"""
        for text, term in (("Петръ Ивановичъ Сидоровъ", "Иванов"), ("Petr Ivanovich Sidorov", "Ivanov"), ("Анна Ивановна", "Иванов"),
                           ("дочь Анны Ивановны", "Иванов"), ("Аннѣ Ивановнѣ", "Иванов"), ("у Петра Ивановича", "Иванов"),
                           ("Сергѣй Сергѣевичъ", "Сергеев"), ("Anna Ivanovna", "Ivanov"), ("Jan Iwanowicz", "Iwanow")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, INSIDE))
        for text, term in (("Петръ Ивановъ", "Иванов"), ("Анна Иванова", "Иванов"), ("Петромъ Ивановымъ", "Иванов"), ("Ивановыхъ", "Иванов"),
                           ("Petr Ivanov", "Ivanov"), ("Petrom Ivanovym", "Ivanov"), ("Петръ Ивановичъ", "Иванович"),
                           ("Петръ Ивановичъ", "Иванов|Иванович"), ("Anna Nowakówna", "Nowak"), ("Zofia Kowalówna", "Kowal")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, []))
        self.assertEqual(self.order("Петръ Ивановичъ", "Петръ Ивановъ", "Анна Иванова", "Ивановымъ", term="Иванов"), ["p2", "p3", "p4", "p1"])
        self.assertIn("[inside a longer word]", self.search("Петръ Ивановичъ", terms=["Иванов"]) and self.text)

    def test_derived_surname(self):
        """Q1256"""
        for text, term in (("Juan Fernández, labrador", "Fernando"), ("Hans Pedersen og Anna", "Peder"), ("John Williamson", "William"),
                           ("Stefaniak Jan", "Stefan"), ("Piotr Janik", "Jan"), ("syn Janika", "Jan"), ("Петро Іванюк", "Іван"),
                           ("Ana Domínguez", "Domingo"), ("Jan Stefaniuk", "Stefan")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, INSIDE))
        for text, term in (("Fernanda Ruiz", "Fernando"), ("syn Pedera", "Peder"), ("Jana Kowalskiego", "Kowalski"), ("Juan Fernández", "Fernando|Fernández"),
                           ("Jan Stefaniak", "Stefaniak"), ("Jana Stefaniaka", "Stefaniak"), ("Janowi Lis", "Jan"), ("Hans Pedersen", "Pedersen"),
                           ("Іванові", "Іван"), ("Stefanem", "Stefan"), ("Kovácsnak", "Kovács")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, []))
        self.assertEqual(self.order("Juan Fernández", "Fernando Ruiz", term="Fernando"), ["p2", "p1"])
        known = self.write("known.csv", "file,term\np1,Fernando\n")
        self.search("Juan Fernández", terms=["Fernando"])
        report = json.loads(self.run_tool(htr_search, self.root, "--known", known, "--json")[1])
        self.assertEqual((report["exact_count"], report["loose_count"]), (0, 1))

    def test_church_slavonic_letters(self):
        """Q883"""
        for text, term in (("Лꙋка", "Лука"), ("Лѹка", "Лука"), ("Ѹстинъ", "Устин"), ("Марїꙗ", "Мария"), ("Алеѯандръ", "Александр"), ("Лука", "Лꙋка")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, []))
        self.assertIsNone(self.hit("Лока", "Лука"))

    def test_illegible_part(self):
        """Q1268"""
        for text, term in (("Jan Kow[illegible]ski syn", "Kowalski"), ("Jan Kow[...]ski", "Kowalski"), ("Ko...ski", "Kowalski"), ("Kow…ska", "Kowalski"),
                           ("Jana Kow[...]skiego", "Kowalski"), ("Kowa[...]ski", "Kowalski"), ("Kowal[...]ski", "Kowalski"), ("KOW[...]SKI", "Kowalski"),
                           ("Ков[...]скій", "Ковальский"), ("K[...]wal[...]ski", "Kowalski"), ("Fer[...]do Ruiz", "Fernando")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, GAP))
        for text, term in (("Jan Kow[illegible]ski", "Nowak"), ("Jan Kow[...]ski", "Nowak"), ("Jan [illegible] ski", "Kowalski"), ("K[...]i", "Kowalski"),
                           ("Kow ... ski", "Kowalski"), ("Kow[...]ski", "Kowalewska Anna"), ("syn Jana...ojciec Piotr", "Janowiec"), ("[illegible]", "Kowalski"),
                           ("Kowals[...]rowski", "Kowalski")):
            with self.subTest(text):
                self.assertNotIn("gap_in_reading", self.hit(text, term) or {})
        for text in ("Jan Kowalski [illegible]", "Kowalski[...]", "Kowalskiego... Zofia", "Zofia...Kowalski", "Jan[...]Kowalski", "Jan…Kowalski"):
            with self.subTest(text):
                self.assertEqual(self.marks(text, "Kowalski"), (0, []))
        self.assertEqual(self.order("Kow[...]ski", "Kowalsky", "Kowalski", "Kowalzki", term="Kowalski")[-1], "p1")
        self.assertIn("[gap in the reading", self.text)
        hit = self.hit("Jan Kow[...]ski\nKow[illegible]ska", "Kowalski")
        self.assertEqual(hit["other_matching_lines"], 1)
        hit = self.hit("Jan Kow[...]ski\nPiotr Kowalski", "Kowalski")
        self.assertEqual((hit["line"], hit["other_matching_lines"], hit["other_loose_lines"]), ("Piotr Kowalski", 1, 1))
        known = self.write("known.csv", "file,term\np1,Kowalski\n")
        self.search("Kow[...]ski", terms=["Kowalski"])
        self.assertIn("gap in the reading", self.run_tool(htr_search, self.root, "--known", known)[1])

    def test_near_match_across_words(self):
        """Q1058"""
        for text, term in (("w obecności Jana Sikory", "Banasik"), ("Jan syn Stanisława Dąbrowskiego", "Zawada"), ("Anna Tala matka", "Natalia")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (1, CROSSES))
        for text, term in (("Piotr Banasek", "Banasik"), ("Piotr Bana-\nsek", "Banasik"), ("Jana Kowalskej", "Jan Kowalski"), ("Іванъ Кулѧша", "Кулеша"),
                           ("Jan z Kowalskich", "Jan Kowalski"), ("Банасек Петро", "Банасик"), ("Zawodа Jan", "Zawada"), ("Hanns Müler", "Müller")):
            with self.subTest(text):
                hit = self.hit(text, term)
                self.assertTrue(hit and hit["edits"], hit)
                self.assertNotIn("crosses_words", hit)
        self.assertEqual(self.order("w obecności Jana Sikory", "Piotr Banasek", term="Banasik"), ["p2", "p1"])
        self.assertEqual(self.hit("w obecności Jana Sikory\nPiotr Banasek", "Banasik")["line"], "Piotr Banasek")
        known = self.write("known.csv", "file,term\np1,Zawada\n")
        self.search("syn Stanisława Dąbrowskiego", terms=["Zawada"])
        self.assertIn("crosses words", self.run_tool(htr_search, self.root, "--known", known)[1])

    def test_blank_table_rows(self):
        """Q963"""
        self.search("Jan Kulesza", terms=["Kulesza"])
        results = []
        for text in ("file,term\np1,Kulesza\n", "file,term\np1,Kulesza\n,\n , \n,,,\n"):
            results.append(self.run_tool(htr_search, self.root, "--known", self.write("known.csv", text)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0][0], 0)
        for text in ("file,term\np1,\n", "file,term\n,Kulesza\n", "file,term,note\np1,Kulesza,\n,,check\n", "file,term\n,\n"):
            with self.subTest(text):
                self.assertEqual(self.run_tool(htr_search, self.root, "--known", self.write("known.csv", text))[0], 2)

    def test_long_lines_stay_fast(self):
        lines = [["Ivanov" * 16000], ["a..." * 25000], ["Kow[...]" * 12000 + "ski"], ["Kow[...]ski " * 8000], ["Jana Sikory " * 8000], ["…" * 90000]]
        start = time.process_time()
        for value in ("Ivanov", "Kowalski", "Banasik", "Jan"):
            terms = htr_search.parse_terms([value])
            for line in lines:
                result = htr_search.search_page("p", [line], terms, None)
                htr_search.count_other_lines(terms[0], [line], None, result.locations.get(value, (9,)))
        self.assertLess(time.process_time() - start, 20)


if __name__ == "__main__":
    unittest.main()
