"""Check name search, downloads, the scan log, frame names and crops on fictional files."""
import csv
import hashlib
import io
import json
import time
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from scripts import evidence_crop, hash_artifact, htr_search, scan_log, scan_montage
from tests.test_scan_tools_round12 import Log
from tests.test_scan_tools_round13 import GAP, INSIDE, Folder, Image, Search

PAGE = "<PcGts><Page><TextLine><TextEquiv><Unicode>Jan Nowak</Unicode></TextEquiv></TextLine></Page></PcGts>"
LOGIN = "<!DOCTYPE html><html><body>Please log in</body></html>"


class TestDownloads(Folder):
    def check(self, name, data):
        path = self.write(name, data)
        code, _, err = self.run_tool(hash_artifact, path)
        self.assertEqual(code, 1 if err else 0)
        return err

    def test_reply_without_extension(self):
        """Q1565"""
        self.assertIn("no extension", self.check("act99", LOGIN))
        self.assertEqual(self.check("saved-page", "<html><body>Login<p>Jan Kowalski, born 1870</p></body></html>"), "")
        for text in ("Please log in", "<h1>Access denied</h1>", "Zaloguj się, aby kontynuować", "Доступ запрещён", "x" * 9000 + "Please <b>sign in</b> to continue"):
            self.assertIn("no extension", self.check("download", f"<!DOCTYPE html><html><body>{text}</body></html>"), text)
        for number, reply in enumerate(('{"error":"access denied","request":"fictional-123"}', '{"error":"denied","request":"GET /image/99","ref":"a1"}',
                                        '{"error":"denied","data":{"code":1},"status":403}', '{"errors":[{"message":"x"}],"data":null}')):
            self.assertIn("error message", self.check(f"re{number}", reply), reply)
        for number, reply in enumerate(('{"error":"access denied"}', '\ufeff{"errors":[{"code":403}]}', '{"message":"Rate limit exceeded","status":429}',
                                        '{"Message":"Authorization has been denied."}', "<?xml version='1.0'?><Error><Code>AccessDenied</Code></Error>")):
            err = self.check(f"act{number}", reply)
            self.assertIn("error message", err, reply)
            self.assertIn("Download it again", err)
            self.assertNotIn("denied", err)
        for number, text in enumerate((b"\xff\xd8\xff\xda" + b"x" * 40 + b"\xff\xd9", "Akt 99, Jan Kowalski", "Error: page 5 is torn", "{Jan} Kowalski",
                                       '{"text":"Jan Kowalski","error":"low contrast"}', '{"error":0.02,"rows":["Jan"]}', '{"errors":[],"persons":[{"name":"Jan"}]}',
                                       '{"message":"Dear Anna","from":"Jan","date":"1912"}', '{"error":null,"page":3}', "<ErrorList/>", '["error"]', "{" * 5000)):
            self.assertEqual(self.check(f"note{number}", text), "", text)

    def test_reply_in_tree_table_or_office_file(self):
        """Q1566"""
        reply = '{"error":"denied"}'
        for name, data in (("x.ged", reply), ("y.csv", reply), ("y.tsv", reply), ("y.json", reply), ("x.xml", "<Error><Code>AccessDenied</Code></Error>"),
                           ("x.csv", "<?xml version='1.0'?>\n<Error><Code>AccessDenied</Code></Error>"),
                           *((f"x.{end}", "Access denied, please log in") for end in ("odt", "ods", "epub", "pptx", "bmp"))):
            with self.subTest(name):
                self.assertIn("ownload it again", self.check(name, data))
        self.assertIn("starts with HTML", self.check("page.odt", LOGIN))
        for name, data in (("a.ged", "0 HEAD\n1 CHAR UTF-8\n0 TRLR\n"), ("a.csv", "error,message\nnone,Jan\n"), ("a.tsv", "id\tname\n1\tJan\n"), ("a.xml", PAGE),
                           ("b.xml", "<alto><Error/></alto>"), ("a.json", '{"lines":["Jan"],"message":"ok"}'), ("b.json", '[{"error":"x"}]'),
                           ("d.json", '{"message":"Export complete","status":200,"data":[{"name":"Jan Nowak"}]}'), ("e.json", '{"message":"Done","success":true}'),
                           ("f.json", '{"errors":[{"message":"x"}],"data":{"person":{"name":"Jan"}}}'), ("g.json", '{"error":"low contrast","name":"Jan"}'),
                           ("h.json", '{"message":"Export complete","results":[{"name":"Jan"}]}'), ("c.json", '{"message":"Dear Anna","sender":"Jan"}'),
                           ("a.bmp", b"BM" + b"\x46\0\0\0" + b"\0" * 4 + b"\x36\0\0\0" + b"\x28\0\0\0" + b"\0" * 52)):
            with self.subTest(name):
                self.assertEqual(self.check(name, data), "")


class TestCoverage(Search):
    def report(self, *args):
        return json.loads(self.run_tool(htr_search, *args, "--term", "Nowak", "--json")[1])

    def test_error_reply_saved_as_json(self):
        """Q1559"""
        for data in ('{"error":"Too many requests"}', '{"message":"Rate limit exceeded","status":429}', LOGIN):
            path = self.write("q/p.json", data)
            failed = self.report(path)["pages_failed"]
            self.assertIn(htr_search.ERROR_REPLY, failed[0])
            self.assertNotIn("--json-field", failed[0])
        for data, field in (('{"transcript":"Jan Nowak"}', "transcript"), ('{"transcript":"Jan","message":"A long remark about it"}', "transcript"),
                            ('{"error":"a long remark on contrast","content":"Jan Nowak"}', "content")):
            self.assertIn(f"use --json-field {field}.", self.report(self.write("q/p.json", data))["pages_failed"][0])
        rows = self.report(self.write("q/p.json", '[{"error":"Too many requests"}]'))["pages_failed"][0]
        self.assertNotIn("--json-field", rows)
        path = self.write("q/p.json", '{"message":"Jan Nowak"}')
        self.assertEqual(self.report(path, "--json-field", "message")["pages_matched"], 1)
        for data in ('{"error":"Too many Nowak requests"}', '[{"error":"Too many Nowak requests"}]', '{"text":"","error":"Too many Nowak requests"}'):
            path = self.write("q/p.json", data)
            for fields in (("--json-field", "error"), ("--json-field", "text", "--json-field", "error")):
                found = self.report(path, *fields)
                self.assertEqual((found["pages_with_text"], len(found["pages_failed"])), (0, 1), data)
        self.assertEqual(self.report(self.write("q/p.json", '{"text":"","error":"no text found"}'))["pages_failed"], [])
        self.assertEqual(self.report(self.write("q/p.json", '{"text":"Jan Nowak","error":"low"}'), "--json-field", "text", "--json-field", "error")["pages_matched"], 1)
        self.assertIn("line 1 column", self.report(self.write("q/p.json", "Jan Nowak"))["pages_failed"][0])

    def names(self, *args):
        found = self.report(*args)
        self.assertEqual(found["input_coverage_complete"], not found["scans_without_text"])
        return [str(Path(name).relative_to(self.root)) for name in found["scans_without_text"]]

    def scans(self, folder, *numbers):
        (self.root / folder).mkdir(parents=True, exist_ok=True)
        for number in numbers:
            self.write(f"{folder}/{number:04d}.jpg", b"x")

    def test_scans_beside_the_text_folder(self):
        """Q1570"""
        self.scans("doc", 1, 2)
        self.write("doc/page/0001.xml", PAGE)
        self.assertEqual(self.names(self.root / "doc/page"), ["doc/0002.jpg"])
        self.assertEqual(self.names(self.root / "doc/page", self.root / "doc/page"), ["doc/0002.jpg"])
        self.scans("two/images", 1, 2)
        self.write("two/text/0001.txt", "Jan Nowak")
        for args in ((self.root / "two", "-r"), (self.root / "two/text",)):
            self.assertEqual(self.names(*args), ["two/images/0002.jpg"])
        self.scans("three", 1, 2)
        self.write("three/ocr/0001.txt", "Jan Nowak")
        self.assertEqual(self.names(self.root / "three", "--recursive"), ["three/0002.jpg"])

    def test_unrelated_scans_stay_out(self):
        """Q1570"""
        self.scans("a", 8, 9)  # No name fits.
        self.write("a/page/0001.xml", PAGE)
        self.assertEqual(self.names(self.root / "a/page"), [])
        self.scans("b", 1, 2)  # A folder with another name keeps to itself.
        self.write("b/notes/0001.txt", "Jan Nowak")
        self.assertEqual(self.names(self.root / "b/notes"), [])
        self.scans("c/1870", 1, 2)
        self.write("c/text/0001.txt", "Jan Nowak")
        self.assertEqual(self.names(self.root / "c", "-r"), [])
        self.scans("d/images", 1, 2)
        for number in (1, 2):
            self.write(f"d/text/{number:04d}.txt", "Jan Nowak")
        self.assertEqual(self.names(self.root / "d", "-r"), [])

    def test_volume_in_one_file(self):
        """Q1572"""
        for heading in ("=== Page {} ===", "Seite {}", "[Strona {}]", "--- Страница {} ---", "Лист {}", "## Folio {}", "Page {} of 60", "Folio {}r"):
            text = "\n".join(f"{heading.format(n)}\nJan Nowak\nAnna Lis" for n in range(1, 61))
            path = self.write("v/vol.txt", text)
            self.assertEqual(self.report(path)["multipage_files"], [str(path)], heading)
        self.assertIn("Split them", self.run_tool(htr_search, path, "--term", "Nowak")[1])
        for text in ("=== Page 1 ===\nNowak\n=== Page 3 ===\nNowak\n=== Page 6 ===\nNowak", "[Page 5]\nJan\n[Page 9]\nAnna\n[Page 30]\nLis", "Page 1\nJan\nPage 2\nLis\nPage 4\nLis"):
            self.assertEqual(len(self.report(self.write("v/vol.txt", text))["multipage_files"]), 1, text)
        for text in ("- Page 5\nJan\n- Page 9\nAnna\n- Page 30\nLis", "Jan Nowak, see page 12\non page 13\nand page 14", "Page 12\nJan Nowak", "Page 5\nJan\nPage 9\nAnna\nPage 30\nPiotr", "Page 1\nPage 1\nPage 1\nPage 1",
                     "Page 1 Jan\nPage 2 Anna\nPage 3 Piotr", "1\nJan\n2\nAnna\n3", "Лист\nЛист\nЛист", "Pages 1\nPages 2\nPages 3", "Page 3\nJan\nPage 2\nAnna\nPage 1"):
            self.assertEqual(self.report(self.write("v/vol.txt", text))["multipage_files"], [], text)
        path = self.write("v/vol.json", json.dumps([{"page": 36, "text": "Anna"}, {"page": 37, "text": "Jan Nowak"}]))
        self.assertEqual(self.report(path)["multipage_files"], [str(path)])
        path = self.write("v/vol.json", json.dumps([{"page": 37, "text": "Anna"}, {"page": 37, "text": "Jan Nowak"}, {"text": "Lis"}]))
        self.assertEqual(self.report(path)["multipage_files"], [])

    def test_line_in_the_file(self):
        """Q408"""
        path = self.write("l/p.txt", "Jan Nowak\n\nAnna Nowak\r\n \nLis\x0bNowak")
        hit = self.report(path, "--locations")["matches"][0]["terms"]["Nowak"]
        self.assertEqual(hit["transcription_lines"], [1])
        self.assertNotIn("file_lines", hit)  # Both counts agree on the first line.
        found = json.loads(self.run_tool(htr_search, path, "--term", "Anna", "--locations", "--json")[1])["matches"][0]["terms"]["Anna"]
        self.assertEqual((found["transcription_lines"], found["file_lines"]), ([2], [3]))
        self.assertEqual((hit["other_transcription_lines"], hit["other_file_lines"]), ([[2], [4]], [[3], [5]]))
        self.assertNotIn("file_lines", self.report(path)["matches"][0]["terms"]["Nowak"])
        out = self.run_tool(htr_search, path, "--term", "Anna", "--locations")[1]
        self.assertIn("[lines=2] [file lines=3]", out)
        self.assertIn("[lines=1] ", self.run_tool(htr_search, path, "--term", "Jan Nowak", "--locations")[1])
        path = self.write("l/p.xml", PAGE)
        self.assertNotIn("file_lines", self.report(path, "--locations")["matches"][0]["terms"]["Nowak"])


class TestNames(Search):
    def check(self, *cases, marks=()):
        for text, term in cases:
            with self.subTest(text=text, term=term):
                self.assertEqual(self.marks(text, term), (0, list(marks)))

    def missed(self, *cases):
        for text, term in cases:
            with self.subTest(text=text, term=term):
                self.assertNotEqual((self.marks(text, term) or (9,))[0], 0)

    def test_olaus(self):
        """Q1560"""
        self.check(("Ericus Olai", "Olaus"), ("Olaus", "Olaus"), ("OLAI", "Olaus"))
        self.missed(("Ola", "Olaus"), ("Olaisen", "Olaus"), ("Klai", "Klaus"), ("Krai", "Kraus"))
        self.assertEqual([len(term.patterns) for term in htr_search.parse_terms(["Klaus", "Kraus"])], [1, 1])

    def test_gap_labels(self):
        """Q1561"""
        self.check(*((f"Jan {text} syn", "Kowalski") for text in (
            "Kow[unclear]ski", "Kow[nicht lesbar]ski", "Kow[nečitko]ski", "Kow[olvashatatlan]ski", "Kow[xxx]ski", "Kow___ski", "Kow[xx]ski", "Kow[Unclear: 2 letters]ski")),
            ("Кул[не читается]ша", "Кулеша"), ("Кул__ша", "Кулеша"), marks=GAP)
        self.check(("Kow[al?]ski", "Kowalski"), ("Jan___Kowalski", "Kowalski"), ("Jan Kowalski [unclear]", "Kowalski"))
        self.missed(*((text, "Kowalski") for text in ("Kow_ski", "Kow[XX]ski", "Kow[x]ski", "Kow ___ ski", "Kow[clear]ski", "Nazwisko: Kow______")))

    def test_ukrainian_feminine(self):
        """Q1575"""
        self.check(("Марія Біла", "Білий"), ("Біла Марія", "Білий"), ("Сіра Анна", "Сірий"), ("Білу Марію", "Білий"), ("Білого", "Білий"),
                   ("БІЛА", "Білий"))
        self.missed(("Марія Била", "Белый"), ("Иванъ Била", "Белый"), ("Она Была вдова", "Білий"), ("била", "Білий"), ("Білан", "Білий"), ("біла хата", "Білий"),
                    ("Анна Мала", "Малый"))

    def test_czech_and_polish_short_adjective(self):
        """Q1574"""
        self.check(("Marie Malá", "Malý"), ("Jana Malého", "Malý"), ("Nová", "Nový"), ("Bílá", "Bílý"), ("Mała", "Mały"), ("Łysej", "Łysy"), ("MALÁ", "Malý"),
                   ("Anna Nowa", "Nowy"), ("Malý", "Malý"), ("Ma-\nlá", "Malý"))
        self.missed(("Malina", "Malý"), ("Malinowski", "Mały"), ("sex: male", "Malý"), ("terra nova", "Nový"), ("Mara Smith", "Mary"), ("Tona", "Tony"),
                    ("Löwe", "Löwy"), ("Jíra", "Jiří"), ("Malec", "Mały"))
        self.assertEqual(self.search("Anna Mała", terms=["Malý|Nový|Mały"])[0]["page"], "p1")

    def test_polish_fleeting_vowel(self):
        """Q1573"""
        self.check(("syn Krawca", "Krawiec"), ("żona Stępnia", "Stępień"), ("Jana Marca", "Marzec"), ("Kupca", "Kupiec"), ("Kozła", "Kozioł"), ("Orła", "Orzeł"),
                   ("Kotła", "Kocioł"), ("Kwietnia", "Kwiecień"), ("Krawcowi", "Krawiec"), ("Jana Krawca", "Jan Krawiec|Jana Krawca"), ("Krawiec", "Krawiec"))
        self.missed(("Krawczyk", "Krawiec"), ("dnia 5 marca 1870", "Marzec"), ("Marcin", "Marzec"), ("Kozłowski", "Kozioł"), ("Orłowski", "Orzeł"),
                    ("Kupczyk", "Kupiec"), ("Krawców", "Krawiec"), ("Danla", "Daniel"), ("dnia 3 kwietnia", "Kwiecień"))

    def test_feminine_names_of_a_man(self):
        """Q1578"""
        self.assertEqual(self.order("Karolina Nowak", "Karolina Kos", "Karol Kos", term="Karol"), ["p3", "p1", "p2"])
        self.check(("Karolina", "Karol"), ("Karoliny", "Karol"), ("Karolinę", "Karol"), ("Wilhelmine", "Wilhelm"), ("Georgina", "Georg"), ("Pauline", "Paul"),
                   ("Antonina", "Anton"), ("Hansine", "Hans"), ("Антонина", "Антон"), marks=INSIDE)
        self.check(("Karola", "Karol"), ("Karolem", "Karol"), ("Karolowi", "Karol"), ("Karolina", "Karolina"), ("Karoliny", "Karolina"), ("Zarembina", "Zaremba"),
                   ("Müllerin", "Müller"), ("Paulina", "Paulina"), ("Антона", "Антон"), ("Zarębina", "Zaręba"), ("Zarembinej", "Zaremba"))

    def test_surnames_from_a_given_name(self):
        """Q1577"""
        self.assertEqual(self.order("Jan Adamiec", "Jan Adamek", "Adam Kos", term="Adam"), ["p3", "p1", "p2"])
        self.check(("Pawelec", "Paweł"), ("Szczepaniec", "Szczepan"), ("Романець", "Роман"), ("Романця", "Роман"), ("Марія Романів", "Роман"), ("Федорів", "Федор"),
                   ("Istvánfi", "István"), ("Kis Péterfi", "Péter"), ("Péterffy", "Péter"), ("Jakubiec", "Jakub"), marks=INSIDE)
        self.check(("Adama", "Adam"), ("Adamowi", "Adam"), ("Adamem", "Adam"), ("Романа", "Роман"), ("Романові", "Роман"), ("Adamek", "Adamek"), ("Романів", "Романів"),
                   ("Istváné", "István"), ("Романыв", "Роман"), ("Pawelec", "Pawelec"))


class TestNotes(Search):
    def test_operators(self):
        """Q1453"""
        def note(term):
            return self.run_tool(htr_search, self.write("p1.txt", "Jan Nowak"), "--term", term)[2]
        text = note("Kowalski OR Nowak")
        self.assertIn('--term "Kowalski|Nowak"', text)
        self.assertIn("Only '|' separates spellings", text)
        self.assertNotIn("Word order", text)
        self.assertEqual(len(text.splitlines()), 1)
        self.assertEqual(self.marks("Jan Nowak", "Kowalski|Nowak"), (0, []))
        self.assertIn('--term "Kowalski" --term "Jan"', note("Kowalski AND Jan"))
        self.assertNotIn('--term "AND"', note("Kowalski AND Jan"))
        self.assertIn('--term "Кулеша|Новак"', note("Кулеша ИЛИ Новак"))
        self.assertIn('--term "Кулеша" --term "Иван"', note("Кулеша И Иван"))
        self.assertIn('--term "Jan" --term "Kowalski|Nowak"', note("Jan AND (Kowalski OR Nowak)"))
        self.assertIn('--term "Kowalski"', note("Kowalski NOT Jan"))
        self.assertNotIn('--term "Jan"', note("Kowalski NOT Jan"))
        self.assertIn('--term "NOTBURGA" --term "JAN"', note("NOTBURGA AND JAN"))
        for term in ("Kowalski|Nowak", "Orlowski", "Not", "Иванов И", "И Кулеша", "Kowalski or"):
            self.assertNotIn("do not work", note(term), term)
        self.assertIn("Word order counts", note("Jan Kowalski"))


class TestLog(Log):
    def test_year_outside_the_label(self):
        """Q1571"""
        def dated(unit, *years):
            self.clear()
            return [self.save(str(n), str(n + 1), "--year", str(year), unit=unit) for n, year in enumerate(years, 10)]
        unit = "Parish Mill, births 1870-1875"
        for err, year in zip(dated(unit, 1780, 1857), (1780, 1857)):
            self.assertEqual(err.count("is dated"), 1, err)
            self.assertIn(f"is dated {year}, but the unit label names 1870 to 1875", err)
        self.assertEqual(len((self.root / "scan-log.jsonl").read_text(encoding="utf-8").splitlines()), 2)
        self.assertNotIn("label names", "".join(dated(unit, 1868, 1869, 1870, 1876, 1877)))
        self.assertLessEqual("".join(dated("Mill, vol. 1872", 1780, 1781, 1782)).count("label names"), 1)
        self.assertEqual("".join(dated("Mill births 1872", 1780, 1781, 1782)).count("label names"), 1)
        self.assertIn("names 1870 to 1875", dated("Mill 1870-75", 1890)[0])
        for unit, year in (("Mill, from 1870", 1890), ("Mill, od 1870", 1890), ("Mill 1870-", 1890), ("Mill until 1870", 1840), ("Mill, до 1870", 1840),
                           ("Mill, ca. 1870", 1880), ("Mill 1870s", 1879), ("AP 53/1872/0/5", 1790), ("Fond 1720 op. 2", 1850), ("Mill births, filmed 1995", 1850),
                           ("Mill", 1850), ("DGS 18701875", 1790), ("Mill 1870-1875, deaths from 1880", 1899), ("Mill 1870–1875, 1880–1890", 1888)):
            self.assertNotIn("label names", dated(unit, year)[0], unit)

    def test_missing_options(self):
        """Q1165"""
        def run(*args):
            with self.assertRaises(SystemExit) as stop:
                err = io.StringIO()
                with redirect_stderr(err):
                    scan_log.main(["--case-dir", str(self.root), *args])
            self.assertEqual(stop.exception.code, 2)
            return err.getvalue()
        given = ("--unit", "Vol G", "--image", "cover", "--status", "read", "--note", "no match")
        err = run(*given)
        self.assertEqual(len(err.splitlines()), 1)
        self.assertIn("This save lacks --next", err)
        self.assertNotIn("--note", err)
        self.assertNotIn("usage", err)
        err = run(*given[:4])
        for option in ("--status", "--note", "--next"):
            self.assertIn(option, err)
        err = run("--unit", "Vol G", "--status", "red")
        self.assertIn("invalid choice", err)
        self.assertNotIn("usage", err)
        self.assertFalse((self.root / "scan-log.jsonl").exists())

    def test_last_observation_of_an_image(self):
        """Q055"""
        self.save("007", "008", status="partial")
        self.save("007", "008")
        self.save("007", "008", status="blocked", unit="Other")
        self.save("008", "009")
        found = self.resume("--find-image", "007")
        self.assertEqual((found["last"]["image"], found["last"]["status"], found["last"]["unit"], found["entries"]), ("007", "read", "Mill", 2))
        self.assertEqual(self.resume()["last"]["image"], "008")
        self.assertEqual(self.resume("--find-image", "7"), found)
        self.save("0007", "0008")
        for image, hint in (("7", "007, 0007"), ("99", "")):
            code, out, err = self.run_tool(scan_log, "--case-dir", self.root, "--unit", "Mill", "--resume", "--find-image", image)
            self.assertEqual((code, out), (1, ""))
            self.assertIn(f"No entry for image {image}", err)
            self.assertIn(hint, err)
        for extra in (("--note", "n"), ("--range", "1", "9"), ("--find-year", "1870"), ("--image", "7")):
            with self.assertRaises(SystemExit):
                self.run_tool(scan_log, "--case-dir", self.root, "--unit", "Mill", "--resume", "--find-image", "007", *extra)


@unittest.skipUnless(Image, "Pillow is not installed")
class TestFrames(Folder):
    def test_ark_in_a_file_name(self):
        """Q1569"""
        names = ["ark__61903_3_1_3QS7-89MR-SVKB-X.jpg", "ark__61903_3_1_3QS7-89MR-SVKB-Y.jpg"]
        for name in names:
            Image.new("L", (8, 8)).save(self.write(f"s/{name}", b""))
        code, out, err = self.run_tool(scan_montage, self.root / "s", "--audit-only", "--first", "1", "--last", "2")
        self.assertIn("digits of an image ID are no frame number", out + err)
        for name, token in ((names[0], None), ("f_0012_" + names[0], "0012"), ("ark-61903-3-1-3QS7-89MR-SVKB-X_0005.jpg", "0005"),
                            ("ark_61903_3_1_3QS7-89MR-SVKB-X.jpg", None), ("f_61903.jpg", "61903"), ("61903_3QS7-89MR-SVKB-X.jpg", "61903"),
                            ("ark_61903.jpg", "61903"), ("mark_61903_0004.jpg", "0004")):
            self.assertEqual(scan_montage.frame_token(Path(name)), token, name)


@unittest.skipUnless(Image, "Pillow is not installed")
class TestCrops(Folder):
    def crop(self, regions, artifacts):
        """Give each artifact as (source, sha256) and each region as (artifact, image, notes)."""
        for name, columns, rows in (
                ("artifact-register.csv", ("artifact_id", "source_url_or_path", "sha256", "access_notes"),
                 [(f"A-{n:04d}", *(*row, "")[:3]) for n, row in enumerate(artifacts, 1)]),
                ("artifact-region.csv", ("region_id", "artifact_id", "image_path", "notes", "locator", "box", "rotation"),
                 [(f"X-{n:04d}", *row, "k. 1", "0,0,1,1", "") for n, row in enumerate(regions, 1)])):
            with (self.root / name).open("w", encoding="utf-8", newline="") as handle:
                csv.writer(handle).writerows([columns, *rows])
        code, _, err = self.run_tool(evidence_crop, "--case-dir", self.root, "--replace")
        self.assertEqual(code, 0, err)
        return [line for line in err.splitlines() if line.startswith("Warning")]

    def test_swapped_artifacts(self):
        """Q1567"""
        (self.root / "scans").mkdir()
        for shade, name in enumerate("abc"):
            Image.new("L", (40, 30), 50 * shade).save(self.root / f"scans/{name}.jpg")
        (self.root / "scans/copy.jpg").write_bytes((self.root / "scans/a.jpg").read_bytes())
        a, b = (hashlib.sha256((self.root / f"scans/{n}.jpg").read_bytes()).hexdigest() for n in "ab")
        blank = [("scans/a.jpg", ""), ("scans/b.jpg", "")]
        found = self.crop([("A-0002", "scans/a.jpg", ""), ("A-0001", "scans/b.jpg", "")], blank)
        self.assertEqual(len(found), 2)
        self.assertIn("X-0001", found[0])
        self.assertIn("A-0001", found[0])
        self.assertIn("A-0002", found[1])
        found = self.crop([("A-0002", "scans/a.jpg", "")], [("scans/a.jpg", a), ("scans/b.jpg", b)])
        self.assertEqual(len(found), 1)
        self.assertIn("does not match the sha256 of A-0002", found[0])
        self.assertIn("It matches A-0001", found[0])
        for hashes in (("", ""), (a, b)):
            found = self.crop([("A-0002", "scans/a.jpg", "Compare aa.jpg with the index.")], [("scans/a.jpg", hashes[0]), ("scans/b.jpg", hashes[1])])
            self.assertEqual((len(found), "A-0001" in found[0]), (1, True))
        self.assertEqual(self.crop([("A-0002", "scans/a.jpg", "Cut from scans/a.jpg.")], blank), [])
        self.assertNotIn("It matches", self.crop([("A-0002", "scans/c.jpg", "")], [("scans/a.jpg", a), ("scans/b.jpg", b)])[0])
        for image, notes, artifacts in (
                ("scans/a.jpg", "", [("scans/x.jpg", ""), ("scans/a.jpg", "")]), ("./scans/a.jpg", "", [("scans/x.jpg", ""), ("scans/a.jpg", "")]),
                ("scans/a.jpg", "", [("scans/a.jpg", ""), ("vol.pdf", "")]), ("scans/a.jpg", "exported from the volume", blank),
                ("scans/a.jpg", "", [("scans/a.jpg", ""), ("https://example.org/a", "")]), ("scans/a.jpg", "", [("scans/a.jpg", ""), ("", "")]),
                ("scans/a.jpg", "", [("scans/a.jpg", ""), ("scans/copy.jpg", "")]), ("scans/c.jpg", "", blank),
                ("scans/a.jpg", "", [("scans/a.jpg", ""), ("record.json", "", "scan=scans/a.jpg")]),
                ("scans/c.jpg", "", [("scans/c.jpg", ""), ("scans/b.jpg", ""), ("scans/c.jpg", "")])):
            cited = "A-0001" if len(artifacts) == 1 else "A-0002"
            self.assertEqual(self.crop([(cited, image, notes)], artifacts), [], (image, notes, artifacts))


class TestSpeed(Search):
    def test_long_input_stays_fast(self):
        """Q1561, Q1571, Q1572, Q1569, Q1453"""
        start = time.process_time()
        for text in ("a__" * 30000, "_" * 100000, "a" + "_" * 100000, "[x" * 30000, "Kow[unclear" * 9000, "[xx" * 30000, "Малый" * 20000, "Kraw" * 25000):
            self.hit(text, "Kowalski")
        for text in ("=" * 100000, "Page " * 20000, "\n" * 100000, " \n" * 50000, "Page 1" + " " * 100000 + "x", "Page 1\n" * 15000):
            htr_search._has_page_headings(text)
        for text in ("1870-" * 20000, "1870 " * 20000, "from " * 20000, "a" * 100000):
            scan_log.label_years(text)
        for text in ("ark_" * 25000, "ark" + "_" * 100000, "ark__61903_" * 9000):
            scan_montage.IMAGE_ID.sub(" ", text)
        for text in ("OR " * 30000, "Jan OR " * 10000, "(" * 50000, "Nowak " * 120000 + "OR Kowalski"):
            htr_search._operators(text)
        self.assertLess(time.process_time() - start, 20)


class TestReplies(unittest.TestCase):
    def warning(self, name: str, data: bytes):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, name)
            path.write_bytes(data)
            return hash_artifact.inspect_file(path)["warning"]

    def test_reply_that_denies_an_error(self):
        """Q1559"""
        for data in (b'{"error": false, "message": "Jan Mill was born 12 May 1880."}', b'{"error": null, "message": "Jan Mill"}'):
            self.assertIsNone(self.warning("transcript.json", data))
        for data in (b'{"error": true, "message": "Denied"}', b'{"error": null, "status": 404, "message": "Not found"}', b'{"message": "Denied"}'):
            self.assertIn("server", self.warning("transcript.json", data))

    def test_page_that_starts_with_a_vertical_tab(self):
        """Q1565"""
        for start in (b"\x0b", b"\x0c", b"\xef\xbb\xbf\x0b"):
            self.assertIn("HTML", self.warning("download", start + b"<html>Please log in to continue</html>"))


if __name__ == "__main__":
    unittest.main()
