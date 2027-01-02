"""Check name search, scan sheets and download checks on fictional files."""
import io
import json
import struct
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout

from scripts import hash_artifact, htr_search, scan_montage
from tests.test_scan_tools_round13 import GAP, INSIDE, PNG, Folder, Image, Search


def box(kind, body=b"", size=None):
    return struct.pack(">I", len(body) + 8 if size is None else size) + kind + body


HEIC = box(b"ftyp", b"heic\0\0\0\0mif1heic") + box(b"meta", b"\0" * 60) + box(b"mdat", b"\x07" * 400)
WAV = b"RIFF" + struct.pack("<I", 36 + 400) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 8000, 1, 8) + b"data" + struct.pack("<I", 400) + b"\x80" * 400


class TestAudit(Folder):
    def audit(self, first, last):
        code, out, err = self.run_tool(scan_montage, self.root, "--audit-only", "--first", first, "--last", last)
        return code, json.loads(out), err

    def test_files_that_hold_no_scan(self):
        """Q1372"""
        self.write("f_0001.jpg", PNG)
        self.write("f_0002.jpg", '{"error":"Too many requests"}')
        self.write("f_0003.jpg", '<?xml version="1.0"?><Error><Code>AccessDenied</Code></Error>')
        self.write("f_0004.jpg", b"\0" * 5000)
        self.write("f_0005.jpg", "<html><body>Log in</body></html>")
        self.write("f_0006.jpg", b"")
        self.write("f_0007.jpg", HEIC)
        code, report, err = self.audit(1, 7)
        self.assertEqual((code, report["unreadable_files"]), (1, ["f_0002.jpg", "f_0003.jpg", "f_0004.jpg", "f_0007.jpg"]))
        self.assertEqual((report["present"], report["web_pages"], report["empty_files"], report["cut_files"]), (7, ["f_0005.jpg"], ["f_0006.jpg"], []))
        self.assertIn("hash_artifact.py", err)
        self.assertNotIn("Too many", err)

    def test_unreadable_alone_fails_the_audit(self):
        """Q1372"""
        self.write("f_0001.jpg", "Too many requests. Try later.")
        self.assertEqual(self.audit(1, 1)[0], 1)
        for short in (b'{"error":"403"}', b"\0" * 16):
            self.write("f_0001.jpg", short)
            self.assertEqual(self.audit(1, 1)[1]["unreadable_files"], ["f_0001.jpg"])
        self.write("f_0001.jpg", HEIC[:200])
        report = self.audit(1, 1)[1]
        self.assertEqual((report["unreadable_files"], report["cut_files"]), (["f_0001.jpg"], []))

    def test_formats_that_open_stay_quiet(self):
        """Q1372"""
        for name, data in (("f_1.jpg", PNG), ("f_2.jpg", b"GIF89a" + b"\1" * 40), ("f_3.jpg", b"BM" + b"\1" * 40), ("f_4.tif", b"II+\0" + b"\1" * 40), ("f_7.jpg", b"P6\n2 2\n255\n" + b"\1" * 40),
                           ("f_5.jp2", b"\xff\x4f\xff\x51" + b"\1" * 40), ("f_6.jpg", b"\xff\xd8\xff\xe0\0\x04\0\0\xff\xda" + b"\1" * 40 + b"\xff\xd9")):
            self.write(name, data)
        code, report, err = self.audit(1, 6)
        self.assertEqual((code, report["unreadable_files"], report["cut_files"], err), (0, [], [], ""))

    def test_google_photos_copy(self):
        """Q1371"""
        self.write("IMG_1234.JPG", PNG)
        self.write("IMG_1234(1).JPG", PNG)
        self.write("IMG_1235.JPG", PNG + b" ")
        self.write("IMG_1236.HEIC", HEIC)
        self.write("IMG_1236(1).jpg", PNG + b"  ")
        code, report, _ = self.audit(1234, 1236)
        self.assertEqual((code, report["duplicates"], report["outside_range"]["count"]),
                         (1, {"1234": ["IMG_1234(1).JPG", "IMG_1234.JPG"]}, 0))
        with self.assertRaisesRegex(ValueError, "duplicate frame 1234"):
            scan_montage.select_frames(self.root, None, None)

    def test_numbers_in_brackets_stay(self):
        """Q1371"""
        for n in range(1, 10):
            self.write(f"Mill({n}).jpg", PNG + bytes([n]))
            self.write(f"b/Mill 1850({n}).jpg", PNG + bytes([n]))
        for folder in (self.root, self.root / "b"):
            self.assertEqual([scan_montage.frame_number(p) for p in scan_montage.select_frames(folder, None, None)], list(range(1, 10)))
        for name, token in (("IMG_1234 (1).JPG", "1234"), ("f_0012 copy 2.jpg", "0012"), ("f_12 (2)(3).jpg", "3"), ("f_0034(1).jpg", "1"), ("f(12)b.jpg", "12")):
            with self.subTest(name):
                self.assertEqual(scan_montage.frame_token(self.write("c/" + name, PNG)), token)


@unittest.skipIf(Image is None, "Pillow is not installed")
class TestStoppedSheet(Folder):
    def build(self, *extra):
        return self.run_tool(scan_montage, self.root, "--out", self.root / "out", "--box", "0,0,1,1", *extra)

    def scan(self, name):
        Image.effect_noise((200, 150), 90).save(self.root / name)
        return self.root / name

    def test_advice_for_a_frame_that_cannot_open(self):
        """Q876"""
        self.scan("f_1.jpg")
        self.scan("f_3.jpg")
        whole = self.scan("f_2.jpg").read_bytes()
        for data in (b"<!DOCTYPE html><html><body>Log in</body></html>", whole[:len(whole) // 2], b"\0" * 900):
            self.write("f_2.jpg", data)
            code, out, err = self.build("--prefix", f"{len(data)}-")
            self.assertEqual((code, len(out.splitlines())), (1, 1))
            self.assertIn("so not triaged: 2 (", err)
            self.assertIn("Frames: 2; sheets: 1", err)
            code, _, err = self.build("--spread", 1, 2)
            self.assertEqual(code, 2)
            self.assertIn("f_2.jpg", err)
            self.assertIn("Download or copy that scan again", err)
            self.assertNotIn("--first", err)
        for name in ("f_2.jpg", "f_3.jpg"):
            self.write(name, b"<!DOCTYPE html><html><body>Log in</body></html>")
        code, out, err = self.build("--prefix", "most-")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("f_2.jpg", err)
        self.assertIn("Download or copy that scan again", err)
        self.assertIn("resume with --first 1", err)

    def test_other_causes_get_other_advice(self):
        """Q876"""
        self.scan("f_1.jpg")
        self.write("f_2.jpg", HEIC)
        err = self.build()[2]
        self.assertIn("Save it as JPEG or PNG", err)
        self.assertNotIn("again", err)
        Image.new("L", (3, 300)).save(self.root / "f_2.jpg")
        err = self.run_tool(scan_montage, self.root, "--out", self.root / "out", "--box", "0,0,0.1,0.1")[2]
        self.assertIn("Fix the issue and resume with --first 1", err)
        self.assertNotIn("again", err)


class TestCutFiles(Folder):
    def check(self, name, data):
        code, _, err = self.run_tool(hash_artifact, self.write(name, data))
        return code, err

    def test_photos_and_recordings_that_stopped_early(self):
        """Q979"""
        avif = HEIC.replace(b"ftypheic", b"ftypavif")
        m4a = box(b"ftyp", b"M4A \0\0\0\0M4A isom") + box(b"mdat", b"\x07" * 400) + box(b"moov", b"\0" * 60)
        large = box(b"ftyp", b"M4A \0\0\0\0") + box(b"mdat", struct.pack(">Q", 416) + b"\x07" * 400, 1)
        for name, data in (("a.heic", HEIC), ("b.avif", avif), ("i.m4a", m4a), ("i.wav", WAV), ("j.m4a", large)):
            with self.subTest(name):
                self.assertEqual(self.check(name, data), (0, ""))
                code, err = self.check(name, data[:len(data) * 6 // 10])
                self.assertEqual(code, 1)
                self.assertIn("may be incomplete", err)
                self.assertNotIn("other", err)

    def test_whole_files_stay_quiet(self):
        """Q979"""
        odd = WAV[:4] + struct.pack("<I", 36 + 400) + WAV[8:40] + struct.pack("<I", 399) + b"\x80" * 399
        for name, data in (("open.m4a", box(b"ftyp", b"M4A \0\0\0\0") + box(b"mdat", b"\x07" * 90, 0)), ("odd.wav", odd),
                           ("stream.wav", WAV[:4] + b"\xff" * 4 + WAV[8:40] + b"\xff" * 4 + WAV[44:]),
                           ("size.wav", WAV[:4] + struct.pack("<I", len(WAV)) + WAV[8:]), ("tail.wav", WAV + b"LIST"),
                           ("tail.heic", HEIC + b"\xff\xfe\xfd\xfc\1\2\3\4\5\6"), ("zeros.heic", HEIC + b"\0" * 30)):
            with self.subTest(name):
                self.assertEqual(self.check(name, data), (0, ""))
        record = json.loads(self.run_tool(hash_artifact, self.write("i.wav", WAV), "--json")[1])
        self.assertEqual(record["detected_type"], "other")


class TestNames(Search):
    def test_gap_words(self):
        """Q1379"""
        for text in ("Kow[?]ski", "Kow[??]ski", "Kow[nieczytelne]ski", "Kow[nieczyt.]ski", "Kow[unleserlich]ski", "Kow[gap]ski", "Kow(...)ski", "Kow(?)ski",
                     "Kow[illisible]ski", "Kow[ilegible]ski", "KOW[NIECZYTELNE]SKI", "Kow[illegible]ski"):
            with self.subTest(text):
                self.assertEqual(self.marks(f"Jan {text} syn", "Kowalski"), (0, GAP))
        for text in ("Кул[неразб.]ша", "Кул[нрзб]ша", "Кул(неразборчиво)ша", "Кул[нерозбірливо]ша", "Кул[НРЗБ.]ша"):
            with self.subTest(text):
                self.assertEqual(self.marks(f"Іванъ {text} сынъ", "Кулеша"), (0, GAP))
        for text in ("Kow[ale]ski", "Kow(ale)ski"):
            self.assertEqual(self.marks(text, "Kowalski"), (1, []))
        for text, term in (("Kowa[?]lski", "Kowalski"), ("Kow[al]ski", "Kowalski"), ("Nowak[?]", "Nowak"), ("Kow[?]ski", "Kowski")):
            self.assertEqual(self.marks(text, term), (0, []))
        for text in ("Kow (?) ski", "Kow [nieczytelne] ski", "Kow[Jan]ski", "Kow? ski", "Kow(syn)ski"):
            with self.subTest(text):
                self.assertNotIn("gap_in_reading", self.hit(text, "Kowalski") or {})

    def test_name_cut_at_the_edge(self):
        """Q1380"""
        for text, term in (("Jan Lewand[illegible]", "Lewandowski"), ("[illegible]akowski Jan", "Nowakowski"), ("Kowal[illegible], rolnik", "Kowalski"),
                           ("[...]walski", "Kowalski"), ("syna [...]walskiego", "Kowalski"), ("Леванд[неразб.]", "Левандовский"), ("([...]akowska)", "Nowakowski"),
                           ("Lewand[nieczytelne] Jan", "Lewandowski")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, GAP))
        for text, term in (("Jan [illegible]", "Kowalski"), ("Kow[illegible]", "Kowalski"), ("[...]lski", "Kowalski"), ("Jan [illegible]", "Jankowski"),
                           ("Nowak[?] Jan", "Nowakowski"), ("syn Lewand...", "Lewandowski"), ("Lewand…", "Lewandowski"), ("Nowak [...]", "Nowakowski"),
                           ("[...]owskiego", "Nowakowski"), ("Lewandow[...]", "Lewandomirska"), ("[illegible]Lewand", "Lewandowski"), ("Kowal(ski)", "Kowalewski")):
            with self.subTest(text):
                self.assertNotIn("gap_in_reading", self.hit(text, term) or {})
        self.assertEqual(self.order("Lewand[illegible]", "Lewandowsky", "Lewandowski", term="Lewandowski")[-1], "p1")
        self.assertEqual(self.marks("Nowak[illegible]", "Nowak"), (0, INSIDE))

    def test_editorial_notes(self):
        """Q1381"""
        for text in ("Jan Kowalski[sic] syn", "Jan Kowalski[sic!] syn", "Jan Kowalski(sic) syn", "Kow[tentative: a]lski", "[tentative: Kowalski]", "Kowalski[tentative]",
                     "Kowal[sic]ski", "Kow[Tentative:a]lski", "Jan Kowal[sic]-\nski"):
            with self.subTest(text):
                self.assertEqual(self.marks(text, "Kowalski"), (0, []))
        self.assertEqual(self.hit("Jan Kow[tentative: a]lski", "Kowalski")["line"], "Jan Kow[tentative: a]lski")
        self.assertEqual(self.marks("Кул[предположительно: е]ша", "Кулеша"), (0, []))
        self.assertEqual(self.marks("Jan (sic) Kowalski", "Jan Kowalski"), (0, []))
        self.assertEqual(self.marks("Kow[...]ski[sic]", "Kowalski"), (0, GAP))
        self.assertEqual(self.marks("Jan Sicinski", "Sicinski"), (0, []))
        self.assertIsNone(self.hit("Kow[sic] Nowak", "Kowalski"))

    def test_surname_in_ov(self):
        """Q1359"""
        pages = ("Сидоръ Ивановъ", "Ѳеодоръ Ивановъ", "Иванъ Сидоровъ")
        self.assertEqual([m["page"] for m in self.search(*pages, terms=["Иван"], extra=("--top", "2"))], ["p3", "p1"])
        self.assertEqual(self.order(*pages, term="Иван"), ["p3", "p1", "p2"])
        self.assertEqual(self.text.count("[inside a longer word]"), 2)
        for text, term in (("Анна Иванова", "Иван"), ("Петровымъ", "Петр"), ("Михайловъ", "Михаил"), ("Адамовыхъ", "Адам"), ("Petr Ivanov", "Ivan"),
                           ("Сергѣевъ", "Сергей"), ("Peter Ivanoff", "Ivan"), ("Матвѣевой", "Матвей"), ("Ivanovym", "Ivan")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, INSIDE))
        for text, term in (("Ивана", "Иван"), ("Иваномъ", "Иван"), ("Ивановымъ", "Иванов"), ("Ивановъ", "Иванов"), ("Іванові", "Іван"), ("Андрієві", "Андрій"),
                           ("Janowi Lis", "Jan"), ("Nowaków", "Nowak"), ("Nowakowa", "Nowak"), ("Nováková", "Novák"), ("Novákovi", "Novák"),
                           ("Иванъ Ивановъ", "Иван"), ("Adamovi", "Adam"), ("Львова", "Львов")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, []))

    def test_danish_surname(self):
        """Q1369"""
        self.assertEqual(self.order("Peder Hansen", "Niels Hansen", "Hans Pedersen", term="Hans"), ["p3", "p1", "p2"])
        self.assertEqual(self.text.count("[inside a longer word]"), 2)
        for text, term in (("Jensen", "Jens"), ("Larsens", "Lars"), ("Nielsen", "Niels"), ("Andersen", "Anders")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, INSIDE))
        for text, term in (("Hansens", "Hansen"), ("Hansa", "Hans"), ("Jansem", "Jans"), ("Nielsens", "Nielsen"), ("Annen", "Anne"), ("Hans Hansen", "Hans")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, []))

    def test_danish_vowels(self):
        """Q1361"""
        for text, term in (("Niels Boegh", "Bøgh"), ("Hoest", "Høst"), ("Moeller", "Møller"), ("Soeren", "Søren"), ("Boeghs", "BØGH"), ("Kjaer", "Kjær"),
                           ("Bøgh", "Bøgh"), ("Bogh", "Bøgh"), ("Boegh", "Bögh")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, []))
        self.assertIsNone(self.hit("Boeghmann", "Bøgh"))
        self.assertIsNone(self.hit("Hoest", "Host"))


class TestAdvice(Search):
    def notes(self, *terms):
        return " ".join(htr_search.term_notes(list(terms)))

    def test_two_names_in_one_term(self):
        """Q1364"""
        for value in ("Kowalski, Jan", "Jan /Kowalski/", "Kowalski;Jan"):
            with self.subTest(value):
                note = self.notes(value)
                self.assertIn('--term "Kowalski"', note)
                self.assertIn('--term "Jan"', note)
                self.assertNotIn("Jan|", note)
                self.assertNotIn("|Jan", note)
        self.assertIn('--term "Kowalski" --term "Jan"', self.notes("Kowalski, Jan"))
        self.assertIn('--term "Kowalski|Kowalska" --term "Jan"', self.notes("Kowalski, Jan, Kowalska"))
        for value, advice in (("Kulesza,Kulesha", "Kulesza|Kulesha"), ("Kowalski/Kowalewski", "Kowalski|Kowalewski"), ("Кулеша, Kulesza", "Кулеша|Kulesza"),
                              ("Anna,Hanna", "Anna|Hanna"), ("Nowak,Novak,Nowack", "Nowak|Novak|Nowack")):
            with self.subTest(value):
                self.assertIn(f'--term "{advice}"', self.notes(value))

    def test_more_pages_advice(self):
        """Q1176"""
        texts = ["Anna Kowalska", "Tomasz Nowak", "Anna", "Anna", "Anna"]
        self.search(*texts, terms=["Kowalska", "Tomasz"], extra=("--min-terms", "2", "--top", "500"))
        self.assertIn("only on pages not shown: Kowalska, Tomasz. Lower --min-terms to see them.", self.text)
        self.assertNotIn("--top", self.text)
        self.search(*texts, terms=["Anna"], extra=("--top", "0"))
        self.assertIn("omitted: 4", self.text)
        self.assertNotIn("--top", self.text)
        self.search(*texts, terms=["Anna"], extra=("--top", "2"))
        self.assertIn("Matches shown: 2, omitted: 2. Increase --top to show more, or use --top 4 to show all.", self.text)
        self.search(*texts, terms=["Anna", "Tomasz"], extra=("--top", "1"))
        self.assertIn("only on pages not shown: Tomasz. Raise --top to see them.", self.text)
        self.search("Anna Kowalska Lis", "Anna Kowalska", "Tomasz", terms=["Anna", "Kowalska", "Tomasz", "Lisowa|Lis"], extra=("--top", "1", "--min-terms", "2"))
        self.assertIn("only on pages not shown: Tomasz. Lower --min-terms to see them.", self.text)


class TestInput(Search):
    def report(self, *args):
        code, out, _ = self.run_tool(htr_search, *args, "--json")
        return code, json.loads(out), self.run_tool(htr_search, *args)[1]

    def test_markdown_notes(self):
        """Q1376"""
        note = self.write("v/act.md", "## Transcription\n\n- Jan **Kulesza**\n")
        code, report, _ = self.report(note, "--term", "Kulesza")
        self.assertEqual((code, report["pages_matched"], report["input_coverage_complete"]), (0, 1, True))
        self.write("v/p1.txt", "Anna Kulesza")
        code, report, text = self.report(self.root / "v", "--term", "Kulesza")
        self.assertEqual((report["pages_total"], report["skipped_files"], report["input_coverage_complete"]), (1, [str(note)], False))
        self.assertIn("--include-notes", text)
        for args in (("--include-notes",), (note,)):
            code, report, _ = self.report(self.root / "v", *args, "--term", "Kulesza")
            self.assertEqual((code, report["pages_total"], report["skipped_files"], report["input_coverage_complete"]), (0, 2, [], True))
        self.assertEqual(self.report(self.root, "--include-notes", "--term", "Kulesza")[1]["unsearched_folders"], [str(self.root / "v")])
        self.write("w/x.md", "Jan Kulesza")
        self.assertEqual(self.report(self.root, "--term", "Kulesza")[1]["unsearched_folders"], [str(self.root / "v")])
        self.assertIn("file not found", self.report(self.root / "none.md", "--term", "Kulesza")[2])
        text = self.report(self.write("a.docx", "x"), "--term", "Kulesza")[2]
        self.assertIn("unsupported extension", text)
        self.assertNotIn("not found", text)

    def test_other_scripts(self):
        """Q1363"""
        pages = ("Fol. 12\nאברהם בן יצחק לוי מן העיר", "No. 7\nΟ Γεώργιος Παπαδόπουλος του Ιωάννου", "N 5 str\nგიორგი ბერიძე და ნინო", "Jan Kulesza")
        for number, text in enumerate(pages, 1):
            self.write(f"p{number}.txt", text)
        for terms in (("--term", "Kulesza"), ("--term", "Kulesza|Кулеша")):
            code, report, text = self.report(self.root, *terms)
            self.assertEqual((code, len(report["pages_in_other_script"]), report["pages_with_text"], report["pages_in_script_without_term"],
                              report["input_coverage_complete"]), (0, 3, 4, 0, False))
            self.assertEqual(text.count("neither Latin nor Cyrillic"), 1)
            self.assertIn("3 of 4", text)
        self.search("Jan Kulesza, syn Abrahama, podpisany אברהם, rolnik", "Іванъ Кулеша, сынъ Ѳомы", "Đorđe Ćirić ḧ ſ ẞ", "Fol. 3 α", terms=["Kulesza"])
        report = self.report(self.root, "--term", "Kulesza")[1]
        self.assertEqual((report["pages_in_other_script"], report["input_coverage_complete"], report["pages_in_script_without_term"]), ([], True, 1))

    def test_garbled_text(self):
        """Q1362"""
        good = ("Dnia 3 maja Józef Żółkiewski, Łęcka „Zofia” – świadek", "Мѣсяца марта Піотръ Кулеша, ГРИГОРІЙ, Её “Сёла” №3 — Гі Рі", "São João, avó Conceição, SÃO PAULO, CONCEIÇÃO «Pão»",
                "Ђорђе Његош, Ћирић, Џон", "Müller, Größe, Straße „Åse” Ærø", "Їжак і Ґудзь, Євген’я, Ві­ра", "Šťastný Příliš žluťoučký Ő Ű", "Île Noël Â» Ångström ÎLE")
        for number, text in enumerate(good, 1):
            self.write(f"p{number}.txt", text)
        _, report, text = self.report(self.root, "--term", "Nikt")
        self.assertEqual((report["garbled_files"], report["input_coverage_complete"]), ([], True))
        self.assertNotIn("garbled", text)
        for text, charset in (("Петра Кулеши", "cp1251"), ("Józef z Młyna", "cp1250"), ("Józef z Mlyna", "cp1252"), ("Józef", "latin-1"), ("Петра Кулеша", "latin-1")):
            with self.subTest(charset):
                wrong = "".join(bytes([b]).decode(charset, "ignore") or chr(b) for b in text.encode("utf-8"))
                bad = self.write("q.txt", wrong)
                code, report, shown = self.report(self.root, "--term", "Nikt")
                self.assertEqual((code, report["garbled_files"], report["input_coverage_complete"]), (0, [str(bad)], False))
                self.assertIn("new export", shown)
                self.assertIn("q.txt", shown)

    def test_json_line_breaks(self):
        """Q1269"""
        text = "Dnia 3 maja ochrzczony Jan Kowal-\nski syn Piotra Nowaka\nz Mlawy"
        for data in ([{"text": text}], [text], {"text": text}, {"lines": [{"text": text}]}):
            with self.subTest(data=data):
                page = self.write("page.json", json.dumps(data))
                hits = self.report(page, "--term", "Kowalski", "--term", "Nowak", "--locations")[1]["matches"][0]["terms"]
                self.assertEqual(hits["Kowalski"], {"edits": 0, "line": "Dnia 3 maja ochrzczony Jan Kowal- | ski syn Piotra Nowaka", "transcription_lines": [1, 2]})
                self.assertEqual(hits["Nowak"], {"edits": 0, "line": "ski syn Piotra Nowaka", "transcription_lines": [2]})
        rows = [{"a": "Jan\n\nLis", "b": "Jon\nx\nLys"}, {"a": "one line", "b": "other"}]
        lines = htr_search.read_lines(self.write("page.json", json.dumps(rows)), ["a", "b"])
        self.assertEqual(lines, [["Jan", "Jon"], ["x"], ["Lis", "Lys"], ["one line", "other"]])
        lines = htr_search.read_lines(self.write("page.json", json.dumps({"lines": ["a\nb"]})), ["text"])
        self.assertEqual(lines, [["a\nb"]])
        # Two readings of one item must not join with each other.
        rows = [{"a": "Jan Kowal-\nx", "b": "y\nski"}]
        page = self.write("page.json", json.dumps(rows))
        self.assertEqual(self.report(page, "--term", "Kowalski", "--json-field", "a", "--json-field", "b")[1]["matches"], [])


class TestSpeed(Folder):
    def test_long_input_stays_fast(self):
        lines = ["[tentative:" + " " * 30000, "[tentative: a" * 9000, "Kow[?]" * 15000 + "ski", "Lewand[illegible]" * 6000, "[...]walski" * 9000, "(" * 100000,
                 "Kowal(sic)" * 9000, "Иванов" * 16000, "Hansen" * 16000, "[" + "a" * 100000, "Рі" * 50000, "Ã³" * 50000]
        out = io.StringIO()
        start = time.process_time()
        for line in lines:
            page = self.write("p.txt", line)
            with redirect_stdout(out), redirect_stderr(out):
                htr_search.main([str(page), *(p for t in ("Kowalski", "Lewandowski", "Hans", "Иван") for p in ("--term", t))])
        self.assertLess(time.process_time() - start, 30)


if __name__ == "__main__":
    unittest.main()
