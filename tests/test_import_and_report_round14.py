"""Offline checks for private files, interviews, share links, phone words and source numbers in a report, and for totals and merged people in an import."""
from __future__ import annotations

import io
import json
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import register_search as leads
from tests.test_evidence_round8 import Case
from tests.test_files_round8 import TEMPLATE, Folder, build_pdf

HEAD = '<!doctype html><html><head><meta charset="utf-8"><title>Mill</title></head>\n<body>'
THREE = '\n<ol class="src"><li id="source-1">A</li><li id="source-2">B</li><li id="source-3">C</li></ol>'
FOUR = THREE.replace("</ol>", '<li id="source-4">D</li></ol>')
CASE_FILE = "this case file"
CONSENT = "Check that you have the consent to publish"


class TestImportRound14(Case):
    def load(self, *args, **data) -> dict:
        data = {"source": "manual", "source_or_domain": "Mill Archive", "query": "Ada", "items": [], **data}
        self.export = self.case.parent / "export.json"
        self.export.write_text(json.dumps({k: v for k, v in data.items() if v is not None}, ensure_ascii=False), encoding="utf-8")
        return leads.register(self.case, self.export, "Find Ada", *args)

    def refuses(self, call, *parts: str) -> str:
        before = {p: p.read_bytes() for p in self.case.rglob("*") if p.is_file()}
        with self.assertRaises(leads.RegisterError) as stop:
            call()
        for part in parts:
            self.assertIn(part, str(stop.exception))
        self.assertEqual({p: p.read_bytes() for p in self.case.rglob("*") if p.is_file()}, before)
        return str(stop.exception)

    def items(self, count: int) -> list[dict]:
        return [{"id": str(n), "source_title": f"Act {n}"} for n in range(count)]

    def test_complete_search_with_more_results(self) -> None:
        """Q1389"""
        for name in ("total", "total_results", "results_total", "hits_total", "Total results", "totalHits"):
            for value in (340, "340", 340.0):
                with self.subTest(name=name, value=value):
                    self.refuses(lambda: self.load(coverage={"complete": True, name: value}), f"{name} is 340", "holds 0 items", '"results_read": 340')
        for read in (1, "1", [1], [1, 1]):
            for count in (0, 1):
                with self.subTest(read=read, count=count):
                    self.refuses(lambda: self.load(items=self.items(count), coverage={"complete": True, "pages_read": read, "pages_total": 14}), "pages_read is 1 and pages_total is 14")
        self.refuses(lambda: self.load(source="familysearch", source_or_domain=None, items=None, candidates=[], coverage={"complete": True, "total": 7}), "total is 7", "0 items")
        # A search can leave out results that do not fit, so some items give a note only.
        result = self.load(items=self.items(1), coverage={"complete": True, "total_results": 340})
        self.assertEqual((result["result_status"], len(result["notes"])), ("found", 1))
        self.assertIn("total_results is 340 and the file holds 1 item.", result["notes"][0])
        for extra in ({"total_results": 0}, {"total": "0"}, {"total_results": 340, "results_read": 340}, {"pages_read": 14, "pages_total": 14}, {"pages_read": [1, 2], "pages_total": 2},
                      {"pages_read": "1-14", "pages_total": 14}, {"pages_read": 3}, {"pages_total": 14}, {"total": "unknown"}, {"total": True}, {"total": None}, {"year_total": 9},
                      {"note": "340 results"}, {"всего": 340}):
            with self.subTest(extra=extra):
                result = self.load(coverage={"complete": True, **extra})
                self.assertEqual((result["result_status"], result["notes"]), ("not-found", []))
        self.assertEqual(self.load(items=self.items(3), coverage={"complete": True, "total": 3})["notes"], [])
        # A search that already names its gap keeps its status.
        for coverage in ({"complete": False, "total_results": 340}, {"complete": True, "total_results": 340, "unresolved_pages": [2]}):
            result = self.load(coverage=coverage)
            self.assertEqual((result["result_status"], result["notes"]), ("partial", []))
        self.assertEqual(self.load(blocked="login", coverage={"complete": True, "total": 340})["result_status"], "blocked")

    def people(self, *statuses: str) -> None:
        self.write("person-register.csv", *({"person_id": f"P-000{n}", "candidate_status": status} for n, status in enumerate(statuses, 1)))

    def test_person_merged_into_another(self) -> None:
        """Q1390"""
        for status in ("merged into P-0001", "Merged into P-0001: same act", "duplicate of P-0001", "merged with P-0001", "merged into P-0003"):
            with self.subTest(status=status):
                self.people("", status, "merged into P-0001")
                text = self.refuses(lambda: self.load(["P-0002"], items=self.items(1)), "P-0002 was merged into P-0001. Use --person P-0001. Nothing was imported.")
                self.assertNotIn("\n", text)
                self.assertEqual(self.load(["P-0001"])["notes"], [])
        # Each person counts, and the one who stays can name the other.
        self.people("merged with P-0002", "merged into P-0001", "merged into P-0004", "")
        self.refuses(lambda: self.load(["P-0001;P-0002", "P-0003"]), "P-0002 was merged into P-0001, P-0003 was merged into P-0004. Use --person P-0001 --person P-0004.")
        self.assertEqual(self.load(["P-0001"], query="b")["notes"], [])
        # The person who stays names the retired one, and a third row leads there.
        self.people("merged with P-0002", "merged into P-0001", "merged into P-0001")
        self.refuses(lambda: self.load(["P-0003"]), "P-0003 was merged into P-0001. Use --person P-0001.")
        for statuses, part in ((("", "excluded"), "was excluded"), (("", "rejected: other man"), "was excluded"), (("", "wykluczona"), "was excluded"), (("", "merged"), "names no other person"),
                               (("", "merged into P-0009"), "names no other person"), (("", "merged into P-0001?"), "names P-0001"), (("", "połączono z P-0001"), "names P-0001"),
                               (("merged with P-0002", "merged with P-0001"), "names P-0001"), (("merged into P-0002", "merged into P-0001"), "names P-0001")):
            with self.subTest(statuses=statuses):
                self.people(*statuses)
                notes = self.load(["P-0002"], query=str(statuses))["notes"]
                self.assertEqual(len(notes), 1)
                self.assertIn(part, notes[0])
                self.assertTrue(notes[0].startswith("P-0002: "))
        for status in ("", "candidate", "confirmed", "not merged with P-0001", "merged from P-0001", "kandydat", "подтвержден", "підтверджено", "bestätigt", "not excluded", "active; P-0001 is the father"):
            with self.subTest(status=status):
                self.people("", status)
                self.assertEqual(self.load(["P-0002"], query=status or "x")["notes"], [])
        self.people("", "excluded")
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = leads.main(["--case-dir", str(self.case), "--input", str(self.export), "--research-goal", "x", "--person", "P-0002"])
        self.assertEqual((code, err.getvalue().count("Note: P-0002: "), len(json.loads(out.getvalue())["notes"])), (0, 1, 1))


class TestReportRound14(Folder):
    def put(self, *names: str, data: bytes = b"xx") -> None:
        for name in names:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def notes(self, body: str, count: int = 1) -> str:
        code, err = self.check(body)
        self.assertEqual((code, err.count("Note: ")), (0, count), err)
        return err

    def sent(self) -> list[str]:
        out = self.run_tool(build_pdf, "--html", self.html, "--check-only")[1]
        return [line.strip() for line in out.splitlines()[2:]]

    def private(self, *names: str) -> None:
        self.put(*names)
        for name in names:
            with self.subTest(private=name):
                self.assertIn(f"review the link to {name} on line 2: {CASE_FILE}", self.notes(f'<p>Ada\n<a href="{name}">x</a></p>'))
                self.assertEqual(self.sent(), [])

    def ordinary(self, *names: str) -> None:
        self.put(*names)
        for name in names:
            with self.subTest(ordinary=name):
                self.assertEqual(self.check(f'<p>Ada\n<a href="{name}">x</a></p>'), (0, ""))
                self.assertEqual(self.sent(), [name])

    def test_report_inside_the_vault(self) -> None:
        """Q1386"""
        jpeg = b"\xff\xd8\xff\xe0" + b"\0" * 40 + b"\xff\xd9"
        for vault in ("case/vault", "case/Vault", "other/requests"):
            with self.subTest(vault=vault):
                folder = self.root / vault
                self.put(f"{vault}/People/Jan.md", f"{vault}/Research/Q.md", f"{vault}/Documents/letter.docx", f"{vault}/Reports/plan.md", f"{vault}/Reports/scan.pdf", f"{vault}/../tree.txt")
                self.put(f"{vault}/Documents/akt.jpg", f"{vault}/Reports/deep/x.jpg", data=jpeg)
                for name in ("Reports/r.html", "Reports/deep/r.html"):
                    self.html = folder / name
                    up = "../" * name.count("/")
                    for target in ("People/Jan.md", "Research/Q.md", "Documents/letter.docx", "Reports/plan.md", "People/"):
                        self.assertIn(f"review the link to {up}{target} on line 2: {CASE_FILE}", self.notes(f'<p>Ada\n<a href="{up}{target}">x</a></p>'))
                        self.assertEqual(self.sent(), [])
                    self.assertNotIn(CASE_FILE, self.check(f'<a href="{up}Documents/akt.jpg">x</a><a href="{up}../tree.txt">y</a>')[1])
                    self.assertEqual(self.sent(), [f"{up}Documents/akt.jpg", f"{up}../tree.txt"])
                self.html = folder / "Reports/r.html"
                self.put(f"{vault}/Documents/census.pdf")
                self.assertNotIn(CASE_FILE, self.check('<a href="../Documents/census.pdf">x</a>')[1])
                self.assertEqual(self.sent(), ["../Documents/census.pdf"])
                self.quiet('<a href="r.html#top">x</a><a href="r.pdf">y</a><a href="scan.pdf">z</a><a href=".">a</a><a href="..">b</a>')
        # A whole case can lie in a folder with the name Vault.
        self.put("Vault/mill/person-register.csv", "Vault/mill/scans/act.docx", "Vault/plain/scans/act.pdf")
        self.html = self.root / "Vault/mill/reports/r.html"
        self.html.parent.mkdir()
        self.assertNotIn(CASE_FILE, self.check('<a href="../scans/act.docx">x</a>')[1])
        self.html = self.root / "Vault/plain/r.html"
        self.quiet('<a href="scans/act.pdf">x</a>')

    def test_consent_for_an_interview(self) -> None:
        """Q1396"""
        names = ("interviews/aunt.md", "sources/interview-aunt.mp3", "aunt.m4a", "ciocia.MP4", "Interview_Oma.docx", "интервью/тётя.txt", "entrevista-tia.md", "wywiad z ciocią.md")
        self.put(*names)
        for name in names:
            with self.subTest(name=name):
                err = self.notes(f'<p>Ada\n<a href="{name}">x</a>\n<a href="{name}">y</a></p>')
                self.assertIn(f"review the link to {name} on lines 2, 3: ", err)
                self.assertIn(CONSENT, err)
                # A relative can agree to share it.
                self.assertEqual(self.sent(), [name])
        err = self.notes('<a href="interviews/aunt.md">x</a><a href="sources/interview-aunt.mp3">y</a>', 2)
        self.assertEqual(err.count(CONSENT), 2)
        self.ordinary("census-1897.pdf", "scans/act.pdf", "akta-wywiadu-1920.pdf", "перепись.txt", "Volkszählung.pdf", "inter-view.txt", "перегляд.txt")
        self.put("vault/interviews/a.md")
        self.assertNotIn(CONSENT, self.notes('<a href="vault/interviews/a.md">x</a>'))
        self.quiet('<a href="https://example.org/interview.mp3">x</a>')

    def test_tree_files_of_more_programs(self) -> None:
        """Q1394"""
        self.private("tree.fdb", "tree.fh_data", "tree.ahn", "tree.familyfile", "tree.mftsql", "tree.heredis", "tree.ftw", "tree.uged", "tree.ged.txt", "tree.tar.gz",
                     "tree.gramps.gz", "tree.tgz", "tree.ged.bak", "tree.ged~", "Drzewo Młyn.FTW", "древо.uged")
        self.ordinary("tree.txt", "notes.gz", "Stammbaum.ged.pdf", "дерево.txt", "aged.txt", "ftw.txt", "target.txt", "родословие.pdf")

    def test_raw_dna_and_match_lists(self) -> None:
        """Q1395"""
        self.private("AncestryDNA.txt", "MyHeritage_raw_dna_data.csv", "genome_Jan_Full.txt", "MyHeritage DNA matches.csv", "shared_matches.csv", "dna-matches.csv",
                     "DNA_match_list.xlsx", "MyHeritage_raw_dna_data.csv.gz", "7_Family_Finder_Matches.csv", "Shared Matches Ada.xlsx")
        self.ordinary("dna-method.html", "adna.csv", "genome-research.html", "dna-method.txt", "matches.csv", "Landnahme.txt", "ДНК-метод.pdf", "shared_places.csv", "draw-dna.txt")

    def test_register_copies_in_other_languages(self) -> None:
        """Q1393"""
        self.private("Copy of person-register.csv", "person-register - Kopie.csv", "person-register — копия.csv", "Smith case - person-register.csv", "person-register-backup.csv",
                     "person-register - kopia.csv", "person-register - copie.csv", "person-register_old.csv", "person-register-2026-05-04.csv", "person-register.csv~",
                     "research-state copy.md", "scan-log-2.jsonl", "Копия claims-register.xlsx", "case-intake (1).yaml", "research-state.md.bak", "Smith v. Mill - person-register.bak",
                     "Kopie von research-state.md")
        self.ordinary("parish-register.csv", "person-registered.csv", "research-state-archives.md", "Research State Archives.md", "person-register.pdf", "research-log.csv",
                      "księga-osób.csv", "Personenregister.csv", "реестр.csv", "my-person-register.docx", "scan-log.txt.html")

    def test_phone_words_in_more_languages(self) -> None:
        """Q1398"""
        for text in ("Teléfono: 11 4567 8901", "Móvil: 612 345 678", "Cellulare: 333 1234567", "Puhelin: 040 123 4567", "Τηλ. 210 1234567", "טלפון: 03-1234567", "WhatsApp: 601 234 567",
                     "Celular: 11 4567 8901", "Telefone: 21 2345 6789", "Portable : 06 12 34 56 78", "Gsm: 0475 12 34 56", "Mobil: 0151 23456789", "Tlf. 22 33 44 55", "Telefoon: 020 123 4567",
                     "Τηλέφωνο: 210 1234567", "هاتف: 02 1234567", "Contact: (212) 555-0142", "Teléfono de la prima Eva: 612 345 678", "MÓVIL 612345678", "Mo\u0301vil: 612 345 678",
                     "מספר הטלפון: 03-1234567", "<b>Teléfono</b>: 11 4567 8901", "<table><tr><td>Móvil</td><td>612 345 678</td></tr></table>"):
            with self.subTest(text=text):
                err = self.notes(f"{HEAD}Ada\n<p>{text}</p>")
                self.assertIn("phone number or phone link on line 3: each reader", err)
                self.assertNotRegex(err, r"\d{3} \d|1234567")
        self.assertIn("on line 2:", self.notes(HEAD + '<p title="Móvil: 612 345 678">Ada</p>'))
        self.quiet(*(f"{HEAD}<p>{text}</p>" for text in (
            "film 1 234 567", "Portable 1879, 1901 y 1910", "Mobil 1912, 34", "Contact sheet 12, 1879 1901", "Teléfonos 1912-1915", "contact print 004567890", "Telefone 12, Porto",
            "Celular 123 456", "Contact: film 004567890", "GSM 1999", "мобилизация 1914 1915 1916", "Τηλεγράφημα 210 1234567", "Automobil 1234567890", "Teléfono: 12.03.1890", "k. 14, sygn. 353/1/2")))

    def test_share_links(self) -> None:
        """Q1397"""
        for url in ("https://drive.google.com/drive/folders/1AbCdEfGh?usp=sharing", "https://docs.google.com/spreadsheets/d/1AbCdEfGh/edit?usp=sharing", "https://photos.app.goo.gl/AbCdEfGh",
                    "https://1drv.ms/f/s!AbCdEfGh", "https://www.icloud.com/iclouddrive/0AbCdEfGh#Mill", "https://we.tl/t-AbCdEfGh", "https://mega.nz/folder/AbCdEfGh#key", "https://mega.nz/#F!AbCdEfGh!key",
                    "https://drive.google.com/file/d/1AbCdEfGh/view?pli=1&amp;usp=share_link", "HTTPS://Drive.Google.com/drive/u/0/folders/1AbCdEfGh", "https://www.icloud.com/sharedalbum/#AbCdEfGh",
                    "https://example.org/open?url=https%3A%2F%2Fphotos.app.goo.gl%2FAbCdEfGh", "https://mill-my.sharepoint.com/:f:/g/AbCdEfGh"):
            with self.subTest(url=url):
                err = self.notes(f'<p>Ada\n<a href="{url}">x</a></p>')
                self.assertIn("review the link on line 2: its address may hold a login or key", err)
                self.assertIn("each person who has the address", err)
                self.assertNotIn("AbCdEfGh", err)
        # An ordinary login on another line keeps its own advice.
        err = self.notes('<p>Ada\n<a href="https://we.tl/t-AbCdEfGh">x</a>\n<a href="https://example.org/?token=abc123secret">y</a></p>', 2)
        self.assertEqual((err.count("A share link"), err.count("Use a permanent link")), (1, 1))
        self.quiet(*(f'<a href="{url}">x</a>' for url in (
            "https://docs.google.com/document/d/1AbC/edit", "https://docs.google.com/document/d/e/2PACX/pub", "https://drive.google.com/", "https://mega.nz/", "https://mega.nz/folder/AbC",
            "https://www.icloud.com/", "https://onedrive.live.com/about", "https://example.org/drive/folders/1?usp=sharing", "https://szukajwarchiwach.gov.pl/jednostka/12", "https://yandex.example.org/дело/12",
            "https://photos.google.com/", "https://example.org/we.tl/t-1", "https://support.google.com/drive/folders/1", "https://learn.sharepoint.example.org/:f:/a")))

    def test_last_number_of_a_source_list(self) -> None:
        """Q1198"""
        self.quiet(*(f"{HEAD}<p>Ada ({text}).</p>{THREE}" for text in (
            "Sources 1, 2 and 3", "źródła 1, 2 i 3", "Quellen 1, 2 und 3", "источники 1, 2 и 3", "sources 1, 2, and 3", "sources 1, 2 &amp; 3", "sources 1&amp;2&amp;3", "джерела 1, 2 та 3",
            "źródła 1, 2 oraz 3", "Quellen 1, 2 u. 3", "джерела 1, 2 і 3", "Fuentes 1, 2 y 3", "sources 1, 2 <i>and</i> 3", "sources 1 and 2 and 3", "[sources 1, 2 and 3]", "sources 1–2 and 3")))
        for text in ("Source 1 and 2 children", "Źródło 1 i 2 dzieci", "Quelle 1 und 2 Kinder", "источник 1 и 2 детей", "source 1 and 2nd wife", "source 1 and 2 years later", "source 1 and 2 May 1879",
                     "source 1, p. 2", "source 1 Anna and 2 men"):
            with self.subTest(text=text):
                self.assertIn("review sources [2] on line 3, [3] on line 3:", self.notes(f"{HEAD}<p>Ada: {text}</p>{THREE}"))

    def test_number_sign_after_the_word_source(self) -> None:
        """Q1285"""
        for sign in ("source no. {}", "źródło nr {}", "Quelle Nr. {}", "источник № {}", "Fuente n.º {}", "source n° {}", "source #{}", "Quelle Nr.{}", "source No {}", "джерело №{}", "źr. nr {}",
                     "source no.&nbsp;{}", "Fuente n.<sup>o</sup> {}", "[źródło nr {}, s. 9]"):
            with self.subTest(sign=sign):
                self.quiet(f"{HEAD}<p>{', '.join(map(sign.format, (1, 2, 3)))}</p>{THREE}")
                self.assertIn("review source [2] on line 3:", self.notes(f"{HEAD}<p>{sign.format(1)}, {sign.format(3)}</p>{THREE}"))
        self.quiet(*(f"{HEAD}<p>{text}</p>{THREE}" for text in ("sources nos. 1, 2 and 3", "źródła nr 1, nr 2 i nr 3", "источники №№ 1, 2 и 3")))
        for text in ("act no. 1", "source no 1st wife", "akt nr 1", "дело № 1", "house #1", "Urkunde Nr. 1", "the source says no. 1", "[1879, nr 1]"):
            with self.subTest(text=text):
                self.assertIn("review sources [1] on line 3, [2]", self.notes(f"{HEAD}<p>{text}</p>{THREE}"))

    def test_raised_digits(self) -> None:
        """Q1287"""
        text = "<p>Born 1879¹, wed 1901², died 1930³.</p>"
        self.quiet(HEAD + text + THREE)
        self.assertIn("review source [4] on line 3:", self.notes(HEAD + text + FOUR))
        self.quiet(*(f"{HEAD}<p>{text}</p>{THREE}" for text in ("Ada¹⁻³", "Ada¹,²,³", "Ada¹ ² ³", "Żółć¹–³", "Ада¹, Їжак², Jäger³", "<b>Ada</b>¹ <i>Jan</i>²·³", "am¹ Adam² im³")))
        for text in ("12 km² and 5 m³", "Ada¹², 40 m²", "30 км², 2 м³", "7 ha²", "1200m²"):
            with self.subTest(text=text):
                self.assertIn("review sources [1] on line 3, [2] on line 3, [3]", self.notes(f"{HEAD}<p>{text}</p>{THREE}"))

    def test_linked_document_that_is_no_document(self) -> None:
        """Q1282"""
        page = b"<!doctype html><title>Log in</title>"
        for name, data, part in (("scan0.pdf", b"", "is empty"), ("act.pdf", b"%PDF-1.4 cut", "has no end marker"), ("p.docx", page, "is a web page"), ("a.pdf", page, "is a web page"),
                                 ("t.XLSX", b"\n<html>", "is a web page"), ("b.odt", b"", "is empty"), ("Księga 1.pdf", b"%PDF-1.4\n" + b"\0" * 90_000, "has no end marker")):
            with self.subTest(name=name):
                self.put(name, data=data)
                self.assertIn(f"review the link to {name} on lines 2, 3: the file {part}", self.notes(f'<p>Ada\n<a href="{name}">x</a>\n<a href="{name}">y</a></p>'))
        whole = {"whole.pdf": b"%PDF-1.4\n1 0 obj\n%%EOF\n", "tail.pdf": b"%PDF-1.4\n1 0 obj\n%%EOF\n" + b"\0" * 3_000, "x.docx": b"PK\3\4 <html>", "page.html": page, "empty.txt": b"", "Опись.odt": b"PK\3\4"}
        for name, data in whole.items():
            self.put(name, data=data)
        self.quiet(*(f'<a href="{name}">x</a>' for name in whole), '<a href="report.pdf">x</a>')

    def test_link_with_a_nul_character(self) -> None:
        self.html = self.root / "vault/Reports/r.html"
        self.html.parent.mkdir(parents=True)
        self.assertEqual(self.check('<a href="../People/a%00.md">x</a>')[0], 1)

    def test_new_checks_are_fast(self) -> None:
        start = time.process_time()
        for part in ("source 1 and ", "sources 1, ", "1 and ", "source no. ", "¹", "¹⁻", "m² ", "Teléfono ", "Móvil 1 ", "Contact 612 345 ", "τηλ. 1", "source 1 nr ", "[1 source 1", "a", "1", "n.º ", "source 1 &"):
            text = part * (30_000 // len(part))
            build_pdf.inspect_html(f"{HEAD}<p>{text} 612 345 678</p>{THREE}", self.html)
        for part in ("person-register ", "person-register", "dnamatch", "raw dna", ".ged", ".ged.txt", "genome_", "research-state", "interview", ".tar.gz", "~", ".bak"):
            for ending in ("", ".csv", ".x"):
                path = self.root / (part * (100_000 // len(part)) + ending)
                build_pdf.private_file(path, self.html)
                build_pdf.interview_file(path, self.html)
        for part in ("//drive.google.com/", "//docs.google.com/?", "&usp=", "//mega.nz/folder/", "//a.sharepoint.com", "//icloud.com/photos/"):
            build_pdf.SHARE_LINK_RE.search(part * (4_000 // len(part)))
        # About 1 s on a quiet Mac. The wide limit leaves room for a busy one.
        self.assertLess(time.process_time() - start, 15)

    def test_template_gives_no_new_note(self) -> None:
        """The new checks leave the report template as it was."""
        err = self.check(TEMPLATE)[1]
        for part in ("phone", CONSENT, "share link", CASE_FILE):
            self.assertNotIn(part, err)


if __name__ == "__main__":
    unittest.main()
