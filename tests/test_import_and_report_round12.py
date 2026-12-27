"""Offline checks for import dates, IDs and registers, private links and contacts, linked scans, marks and open comments."""
from __future__ import annotations

import csv
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import evidence_audit as audit, register_search as leads
from tests.test_evidence_round8 import Case
from tests.test_files_round8 import ROOT, TEMPLATE, Folder, build_pdf

HEAD = '<!doctype html><html><head><meta charset="utf-8"><title>Mill</title></head>\n<body>'
JPEG = b"\xff\xd8\xff\xe0" + b"\0" * 40 + b"\xff\xd9"
CONTACT = "each reader of the report can see and use it"


class TestImportRound12(Case):
    def load(self, *args, **data) -> dict:
        data = {"source": "manual", "source_or_domain": "Mill Archive", "query": "Ada", "items": [], **data}
        path = self.case.parent / "export.json"
        path.write_text(json.dumps({k: v for k, v in data.items() if v is not None}), encoding="utf-8")
        return leads.register(self.case, path, "Find Ada", *args)

    def fs(self, *candidates: dict, **data) -> dict:
        found = [{"rid": f"FICT-{n}", **c, "record": {"persons": {"p": {"names": ["Ada Mill"]}}, **c.get("record", {})}}
                 for n, c in enumerate(candidates, 1)]
        return self.load(**{"source": "familysearch", "source_or_domain": None, "items": None, "candidates": found, "coverage": {"complete": True}, **data})

    def refuses(self, call, *parts: str) -> str:
        before = {p: p.read_bytes() for p in self.case.rglob("*") if p.is_file()}
        with self.assertRaises(leads.RegisterError) as stop:
            call()
        for part in parts:
            self.assertIn(part, str(stop.exception))
        self.assertEqual({p: p.read_bytes() for p in self.case.rglob("*") if p.is_file()}, before)
        return str(stop.exception)

    def items(self, *numbers: int) -> list[dict]:
        return [{"id": str(n), "source_title": f"Act {n}"} for n in numbers]

    def lines(self, name: str, change) -> None:
        path = self.case / name
        with path.open(encoding="utf-8", newline="") as stream:
            rows = change(list(csv.reader(stream)))
        with path.open("w", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerows(rows)

    def test_search_date_reaches_a_familysearch_lead(self) -> None:
        """Q1182"""
        self.fs({}, {"record": {"captured_at": "2026-02-01"}}, {"record": {"captured_at": " "}}, captured_at="2026-03-02T10:00:00Z")
        rows = self.rows("artifact-register.csv")
        self.assertEqual([r["captured_at"] for r in rows], ["2026-03-02T10:00:00Z", "2026-02-01", "2026-03-02T10:00:00Z"])
        self.assertNotIn("Capture date", "".join(r["reliability_notes"] for r in rows))
        self.fs({"rid": "FICT-9"}, query="b")
        self.assertIn("Capture date not supplied", self.rows("artifact-register.csv")[-1]["reliability_notes"])

    def test_new_artifact_ids(self) -> None:
        """Q1197"""
        self.assertEqual(len(self.load(items=self.items(*range(40)))["new_artifact_ids"]), 40)
        result = self.load(items=self.items(*range(75)))
        self.assertEqual(result["new_artifact_ids"], [f"A-{n:04d}" for n in range(41, 76)])
        self.assertEqual((result["added_artifacts"], len(result["artifact_ids"])), (35, 75))
        self.assertEqual(self.load(items=self.items(*range(75)))["new_artifact_ids"], [])

    def test_register_with_another_separator(self) -> None:
        """Q1196"""
        path = self.case / "artifact-register.csv"
        header = path.read_text(encoding="utf-8").strip()
        for text, name in ((header.replace(",", ";"), "semicolons"), (header.replace(",", "\t"), "tabs"), ("sep=;\n" + header.replace(",", ";"), "semicolons"),
                           ('"' + header.replace(",", '";"') + '"\n"A-1";"x, y"', "semicolons")):
            for mark in ("", "\ufeff"):
                with self.subTest(text=text[:20], mark=mark):
                    path.write_text(mark + text + "\n", encoding="utf-8")
                    self.refuses(self.load, "artifact-register.csv", name, "with commas")
        path.write_text("id,title\n1,x;y\n", encoding="utf-8")
        self.assertNotIn("semicolons", self.refuses(self.load, "artifact-register.csv has no column artifact_id"))
        path.write_text("\ufeff" + header + "\n", encoding="utf-8")
        self.load(items=[{"id": "1", "source_title": "Akt; Młyn"}])
        self.assertEqual(self.rows("artifact-register.csv")[0]["source_title"], "Akt; Młyn")

    def test_unknown_field_of_a_candidate(self) -> None:
        """Q1194"""
        text = self.refuses(lambda: self.fs({}, {"film": "1234567", "match_note": "father named Piotr"}), "FamilySearch candidate #2", "film, match_note",
                            "locations, record, rid", 'inside "record"')
        self.assertNotIn("Piotr", text)
        self.assertEqual(self.fs({"locations": [{"frame": 7}], "record": {"film": "1", "match_note": "ojciec Piotr"}})["added_artifacts"], 1)

    def test_setup_command_with_a_space(self) -> None:
        """Q841"""
        with tempfile.TemporaryDirectory() as folder:
            for name in ("Mill case", "Ada's $case", "plain"):
                with self.subTest(name=name):
                    self.case = Path(folder).resolve() / name
                    self.case.mkdir()
                    text = self.refuses(self.load, "Missing person-register.csv")
                    command = text.split("`")[1].replace("python3", f"'{sys.executable}'", 1)
                    subprocess.run(command, shell=True, check=True, cwd=ROOT, capture_output=True)
                    self.assertTrue((self.case / "person-register.csv").is_file())
                    self.load()

    def test_target_people_and_language(self) -> None:
        """Q752"""
        self.write("person-register.csv", {"person_id": "P-0001"}, {"person_id": "P-0002"})
        self.assertFalse(self.load(["P-0001"], "pl")["updated_search_log"])
        row = self.rows("search-log.csv")[0]
        self.assertEqual((row["target_person_ids"], row["language_locale"]), ("P-0001", "pl"))
        self.refuses(lambda: self.load(["P-0001", "P-0009"], "pl", items=self.items(1)), "person-register.csv has no person P-0009.")
        self.refuses(lambda: self.load([" "]), "person ID is blank")
        self.refuses(lambda: self.load([], " "), "language is blank")
        self.load(["P-0002; P-0001", "P-0002"], query="b")
        self.load(query="c")
        self.assertEqual([(r["target_person_ids"], r["language_locale"]) for r in self.rows("search-log.csv")[1:]], [("P-0002;P-0001", ""), ("", "")])
        # A repeat fills an empty field, and never replaces another value.
        result = self.load(["P-0001"], "pl", query="c")
        self.assertEqual((result["added_search_log"], result["updated_search_log"], self.rows("search-log.csv")[2]["target_person_ids"]), (False, True, "P-0001"))
        self.assertFalse(self.load(["P-0001"], query="b")["updated_search_log"])
        self.refuses(lambda: self.load(["P-0002"], query="c"), "S-0003", "target_person_ids")
        self.assertEqual(audit.audit_case(self.case)["errors"], [])
        export = self.case.parent / "export.json"
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            code = [leads.main(["--case-dir", str(self.case), "--input", str(export), "--research-goal", "x", "--language", "pl", *person])
                    for person in (["--person", "P-0001", "--person", "P-0002"], ["--person", "P-7"])]
        self.assertEqual((code, self.rows("search-log.csv")[-1]["target_person_ids"]), ([0, 1], "P-0001;P-0002"))
        self.assertIn("P-7", err.getvalue())

    def test_two_principal_people(self) -> None:
        """Q215"""
        people = {"p1": {"principal": True, "names": ["Jan Mill"], "ark": "1:1:FICT-1"}, "p2": {"principal": True, "names": ["Ada Kowal"], "ark": "1:1:FICT-2"},
                  "p3": {"names": ["Piotr Mill"]}}
        self.fs({"record": {"persons": people}}, {"record": {"persons": people, "browser_url": "https://www.familysearch.org/x"}},
                {"record": {"persons": {**people, "p2": {"names": ["Ada Kowal"]}}}}, captured_at="2026-03-02")
        two, page, one = self.rows("artifact-register.csv")
        self.assertTrue(two["source_title"].endswith(": Jan Mill; Ada Kowal"))
        self.assertIn("2 people as principal (Jan Mill; Ada Kowal). The link opens the page of the first one only.", two["reliability_notes"])
        self.assertTrue(two["source_url_or_path"].endswith("1:1:FICT-1"))
        self.assertNotIn("The link", page["reliability_notes"])
        self.assertIn("2 people as principal", page["reliability_notes"])
        self.assertTrue(one["source_title"].endswith(": Jan Mill"))
        self.assertNotIn("principal", one["reliability_notes"])
        self.fs({"rid": "7", "record": {"persons": people}}, query="b")
        self.assertIn("is the import time. The record marks", self.rows("artifact-register.csv")[-1]["reliability_notes"])

    def test_empty_columns_of_a_spreadsheet(self) -> None:
        """Q1094"""
        self.load(items=self.items(1, 2))
        name = "artifact-register.csv"
        width = len(self.rows(name)[0])
        plain = (self.case / name).read_bytes()
        self.lines(name, lambda rows: [row + ["", " "] for row in rows] + [[""] * (width + 2)])
        self.assertEqual(self.load(items=self.items(1, 2, 3), query="b")["new_artifact_ids"], ["A-0003"])
        self.assertTrue((self.case / name).read_bytes().startswith(plain))
        (self.case / name).write_bytes(plain)
        self.lines(name, lambda rows: [rows[0] + ["", ""], rows[1] + ["", ""], rows[2] + ["", "secret"]])
        self.assertNotIn("secret", self.refuses(self.load, name, f"column {width + 2} has no name", "line 3"))
        self.lines(name, lambda rows: [rows[0][:2] + [""] + rows[0][3:width]] + [r[:width] for r in rows[1:]])
        self.refuses(self.load, "Blank or duplicate CSV column in artifact-register.csv: column 3 has no name")
        (self.case / name).write_bytes(plain)
        self.lines(name, lambda rows: [row + [row[0]] for row in rows])
        self.refuses(self.load, f"column {width + 1} repeats 'artifact_id' of column 1")
        (self.case / name).write_bytes(plain)
        self.lines(name, lambda rows: [rows[0] + [""], rows[1] + ["", "", "x"], rows[2]])
        self.refuses(self.load, "Malformed CSV row", "line 2")

    def test_deleted_search_id(self) -> None:
        """Q938"""
        self.load(query="a")
        self.load(query="b")
        state = self.case / "research-state.md"
        for text, wanted in (("S‑0002: no Mill in births 1870", "S-0003"), ("A-0002, GS-0002, page 0002, С-0002", "S-0002")):
            with self.subTest(text=text):
                self.write("search-log.csv", self.rows("search-log.csv")[0])
                state.write_text(text, encoding="utf-8")
                self.assertEqual(self.load(query="c")["search_id"], wanted)
        # A search number does not move an artifact number.
        state.write_text("S-0001 S-0004", encoding="utf-8")
        result = self.load(items=self.items(1), query="d")
        self.assertEqual((result["search_id"], result["artifact_ids"]), ("S-0003", ["A-0001"]))
        self.assertEqual(self.load(query="e")["search_id"], "S-0005")

    def test_index_state(self) -> None:
        """Q666"""
        self.load(index_state="unresolved")
        self.fs({}, index_state="częściowo")
        self.load(source="gwar", source_or_domain=None, items=None, hits=[], coverage={"complete": True}, index_state="partial")
        self.load(query="b")
        self.load(query="c", index_state=" ")
        self.assertEqual([json.loads(r["filters"]).get("index_state") for r in self.rows("search-log.csv")], ["unresolved", "częściowo", "partial", None, None])
        self.refuses(lambda: self.load(index_state=["x"]), "'index_state' must be a string")

    def test_register_in_an_old_encoding(self) -> None:
        """Q857"""
        path = self.case / "search-log.csv"
        self.load(query="Млын")
        good = path.read_text(encoding="utf-8")
        for encoding in ("windows-1251", "utf-16"):
            for text in (good.replace("Find Ada", "Найти Аду"), good + "x" * 20_000 + "ż" * (encoding == "utf-16") + "ы"):
                with self.subTest(encoding=encoding):
                    path.write_bytes(text.encode(encoding))
                    self.assertNotIn("codec", self.refuses(self.load, "search-log.csv: not UTF-8 text", "CSV UTF-8"))
        path.write_text(good, encoding="utf-8")
        self.load(query="Łódź")


class TestReportRound12(Folder):
    def put(self, **files: bytes) -> None:
        for name, data in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def notes(self, body: str, count: int = 1) -> str:
        code, err = self.check(body)
        self.assertEqual((code, err.count("Note: ")), (0, count), err)
        return err

    def test_more_private_files(self) -> None:
        """Q1186"""
        names = ("tree.rmtree", "tree.gdz", "tree.ftmb", "tree.paf", "contacts.vcf", "case.7z", "person-register.xlsx", "Tree.RMGC", "tree.rmbackup", "дерево.gw",
                 "scans.rar", "Person-Register.ods", "claims-register.numbers", "person-register.bak", "person-register.csv.bak", "person-register (1).csv",
                 "person-register copy.xlsx", "search-log.xls")
        self.put(**{name: b"xx" for name in names})
        for name in names:
            with self.subTest(name=name):
                self.assertIn(f"review the link to {name} on line 2: this case file", self.notes(f'<p>Ada\n<a href="{name}">x</a></p>'))
                self.assertNotIn("Send these", self.run_tool(build_pdf, "--html", self.html, "--check-only")[1])
        quiet = ("parish-register.xlsx", "person-register.html", "person-register-Mill.pdf", "tree.pdf", "księga.ods", "Kirchenbuch.xls", "опись.xlsx", "arrow.txt", "person-register",
                 "my-person-register.docx")
        self.put(**{name: b"xx" for name in quiet})
        self.quiet(*(f'<a href="{name}">x</a>' for name in quiet))

    def test_contact_in_an_attribute(self) -> None:
        """Q1189"""
        for tag in ('<p title="anna.mill@example.com">Ada</p>', '<img src="data:image/png;base64,AA" alt="Ask anna.mill@example.com">',
                    '<meta name="author" content="anna.mill@example.com">', '<p aria-label="anna.mill&#64;example.com">Ada</p>', '<p title="tel. 601 234 567">Ada</p>'):
            with self.subTest(tag=tag):
                err = self.notes(HEAD + "Ada\n" + tag)
                self.assertRegex(err, "on line 3: " + CONTACT)
                self.assertNotIn("anna", err)
                self.assertNotIn("601", err)
        self.quiet(*(HEAD + "Ada" + tag for tag in (
            '<meta name="author" content="Anna Mill">', '<meta property="og:url" content="https://example.org/a@example.com">', '<p title="akt 12 @ Vale">A</p>',
            '<meta name="format-detection" content="telephone=no">', '<p title="Запись 601/1890">A</p>', '<p data-note="a@example.com">A</p>')))

    def test_phone_number_in_the_text(self) -> None:
        """Q1187"""
        for text in ("tel. 601 234 567", "+48 601 234 567", "Telefon do kuzynki Ewy: 601 234 567.", "tel. <b>601 234 567</b>", "Тел.: +7 (495) 123-45-67",
                     "Telefonnummer 030 1234567", "<table><tr><td>Telefon</td><td>601 234 567</td></tr></table>", "Телефон двоюрідної сестри: 067 123 45 67"):
            with self.subTest(text=text):
                err = self.notes(HEAD + f"Ada\n<p>Mill</p>\n<p>{text}</p>\n<p>B</p>")
                self.assertRegex(err, "phone number or phone link on line 4: " + CONTACT)
                self.assertNotRegex(err, "601|495|030|067")
        self.quiet(*(HEAD + f"<p>{text}</p>" for text in (
            "film 1 234 567", "act 601/1890", "Film 004567890, image 12", "sygn. 353/1/2, k. 14", "Ada Mill (*1879 +1901)", "+ 12.03.1890", "ф. 577, оп. 1, д. 1234",
            "Phone book of 1912, p. 34", "Telefonbuch 1912", "Tel. 12, Kraków", "Telefon: 1890-1895", "Bl. 14, Nr. 601 234", "DGS 100 234 567")),
            HEAD + "<table><tr><td>+1879</td><td>1901</td><td>1910</td></tr><tr><td>Handy</td><td>1879</td><td>19011910</td></tr></table>",
            HEAD + '<a href="https://example.org/?tel=601234567">x</a> https://example.org/tel/601234567')
        # Two contacts on neighbouring lines give one note.
        self.assertIn("on lines 2, 3:", self.notes(HEAD + "tel. 601 234 567\n<p>a@example.com</p>"))

    def test_linked_scan_that_is_no_image(self) -> None:
        """Q1185"""
        self.put(**{"photos/page.jpg": b"<!doctype html><html>Log in</html>", "photos/none.png": b"", "photos/cut.jpg": JPEG[:-2], "photos/text.jpg": b"Not found",
                    "photos/good.jpg": JPEG, "photos/a.tif": b"II*\0" + b"x" * 30, "photos/b.jp2": b"\0\0\0\x0cjP  \r\n\x87\n", "photos/c.heic": b"\0\0\0\x18ftypheic",
                    "photos/page.html": b"<html>x</html>", "photos/a.pdf": b"%PDF-1.4"})
        for name, part in (("page.jpg", "is a web page"), ("none.png", "is empty"), ("cut.jpg", "has no end marker"), ("text.jpg", "holds no image")):
            with self.subTest(name=name):
                self.assertIn(f"review the link to photos/{name} on lines 2, 3: the file {part}",
                              self.notes(f'<p>Ada\n<a href="photos/{name}">x</a>\n<a href="photos/{name}">y</a></p>'))
        self.quiet(*(f'<a href="photos/{name}">x</a>' for name in ("good.jpg", "a.tif", "b.jp2", "c.heic", "page.html", "a.pdf")))
        code, err = self.check('<img src="photos/page.jpg" alt="a"><a href="photos/page.jpg">x</a>')
        self.assertEqual((code, err.count("is a web page"), err.count("Note: ")), (1, 1, 0))

    def test_working_marks(self) -> None:
        """Q1190"""
        for text, name in (("TODO check the year 1879", "TODO"), ("Father: TBD", "TBD"), ("FIXME ???", "FIXME"), ("XXX: ask Ewa", "XXX"), ("Marriage date TBC", "TBC"),
                           ("<b>TODO</b>: akt", "TODO"), ("TODO: ZAGÓRSKA", "TODO"), ("ZAGÓRSKA TODO CHECK", "TODO"), ("“Vale” TODO", "TODO")):
            with self.subTest(text=text):
                err = self.notes(f"<p>Ada\n{text}</p>")
                self.assertIn(f"review the working mark {name} on line 2: ", err)
                self.assertNotRegex(err, "1879|Ewa|ZAG")
        self.assertIn("review the working marks TBD, TODO on lines 1, 2: ", self.notes("<p>Father: TBD, mother: TBD\nTODO</p>"))
        self.quiet(*(f"<p>{text}</p>" for text in (
            "todo el pueblo", "Todo", "TODO EL PUEBLO", "SOBRE TODO", "<q>TODO</q>", "<blockquote>TBD</blockquote>", "The note says “TODO check”.", '"TBD"', "«TODO»",
            "tom XXX, s. 4", "Louis XXX", "XXX wiek", "Band XXX: Geburten", "XXX Addison", "tom XXX?", "LXXX", "zmarł na TBC", "died of TBC", "Todesursache: TBC", "умер от TBC", "przyczyna śmierci: <b>TBC</b>",
            "MÉTODO", "https://example.org/TODO", "TODO_list.txt", "ТБД")))

    def test_tbc_that_is_no_illness(self) -> None:
        """Q1190"""
        for body in ("<p>x\nDeath date: TBC</p>", "<p>Ada zmarł na gruźlicę.</p>\n<p>Father: TBC</p>", "<p>Ada died of tuberculosis.\nHer father was TBC.</p>",
                     "<p>x\n<b>Date of death</b>: TBC</p>", "<p>x\nDied 1890, place TBC</p>", "<table><tr><td>Zmarł na gruźlicę</td>\n<td>Ojciec: TBC</td></tr></table>",
                     "<table><tr><td>Cause</td><td>flu</td></tr>\n<tr><td>Death date</td><td>TBC</td></tr></table>", "<p>Chorował<br>\nMiejsce: TBC</p>",
                     "<p>x\nДата смерти: TBC</p>", "<p>x\nSterbeort: TBC</p>", "<p>x\nChorzów, akt TBC</p>"):
            with self.subTest(body=body):
                self.assertIn("review the working mark TBC on line 2: ", self.notes(body))
        self.quiet("<p>Cause: TBC</p>", "<p>Death date 1890. Cause of death: TBC</p>", "<p><b>Przyczyna zgonu</b>: <i>TBC</i></p>", "<p>Причина смерти: TBC</p>",
                   "<p>Todesursache: TBC</p>", "<p>zm. na TBC</p>", "<p>Ada died in 1890, aged 4, TBC.</p>", "<p>Хвороба: TBC</p>", "<p>TBC was the cause</p>",
                   "<table><tr><td>Cause of death</td>\n<td>TBC</td></tr></table>", "<dl><dt>Todesursache</dt><dd>TBC</dd></dl>")

    def test_quoted_marks_split_by_tags(self) -> None:
        """Q1190"""
        self.quiet(*(f"<p>{text}</p>" for text in (
            "„<em>TODO</em> sprawdzić rok”", "„<em>TODO</em> prüfen“", "“see <b>TODO</b>\nlist”", "«<i>TODO</i> год»", "»<i>TBD</i> Jahr«", "‘<i>TODO</i> don’t ask’",
            '"<b>TBD</b> <i>x</i>"', "„<b>TODO</b> перевірити“", "'<b>TODO</b> check'", "‚<b>TBD</b>‘", "“a<br><b>TODO</b>”")))
        for body in ("<p>„Vale”\n<b>TODO</b> „Mill”</p>", "<p>“Vale</p>\n<p>TODO</p><p>Mill”</p>", "<p>«Vale»\nTODO «Mill»</p>", "<p>Ada's\nTODO the Mills' act</p>"):
            with self.subTest(body=body):
                self.assertIn("working mark TODO on line 2: ", self.notes(body))

    def test_link_to_a_folder(self) -> None:
        """Q987"""
        self.put(**{"photos/a.jpg": JPEG, "vault/a.md": b"x"})
        self.assertIn("the link to photos/ on lines 2, 3 opens a folder, which is not in the list of files to send",
                      self.notes('<p>Ada\n<a href="photos/">all scans</a>\n<a href="photos/">x</a></p>'))
        self.assertIn("the link to photos on line 1 opens a folder", self.notes('<a href="photos">x</a><a href="photos/a.jpg">y</a>'))
        self.assertIn("this case file", self.notes('<a href="vault/">x</a>'))
        self.quiet('<a href="photos/a.jpg">x</a>', '<a href=".">x</a>', '<a href="..">x</a>', '<a href="photos/..">x</a>', '<a href="https://example.org/photos/">x</a>',
                   '<a href="#top">x</a>')

    def test_comment_or_style_without_an_end(self) -> None:
        """Q562"""
        for body, part in (("<p>Ada</p>\n<!-- draft\n<p>Mill</p>", "the comment on line 2 has no end"), ("<p>Ada</p>\n\n<style>p { margin:0 }\n<p>Mill</p>", "the <style> on line 3 has no end"),
                           ("<p>Ada</p><!-- a -->\n<!-- <p>Mill</p> -- >", "the comment on line 2 has no end"), ("<p>Ada</p>\n<!--", "the comment on line 2 has no end"),
                           ("<p>Ada</p>\n<!--!> x", "the comment on line 2 has no end"), ("<style><!-- </style><p>Ada</p>\n<!-- x", "the comment on line 2 has no end"),
                           ("<p title='<!--'>Ada</p>\n<!-- x", "the comment on line 2 has no end")):
            with self.subTest(body=body):
                code, err = self.check(body)
                self.assertEqual(code, 1)
                self.assertIn(f"HTML validation failed:\n  - {part}", err)
        self.quiet("<style>p { margin:0 }</style><p>Ada</p>", "<style>/* <!-- */</style><p>Ada</p>", "<STYLE>p{}</STYLE ><p>Ada</p>", "<p>&lt;!-- Ada</p>", "<p>Ada 5 < 6</p>", '<p data-a="<!--">Ada</p>',
                   "<style>p::after { content:'<!--' }</style><p>Ada</p>")
        for body in ("<p>Ada</p><!-- a -->", "<!-- a --><style>p{}</style><p>Ada</p>", "<p>Ada</p><!-- <!-- x -->", "<p>Ada</p><!-- <style> -->", "<p>Ada</p><!-- a --!>", "<!--><p>Ada</p>", "<!---><p>Ada</p>",
                     "<!-- a -- > b --><p>Ada</p>", "<!-- <p>x</p> --!><p>Ada</p>"):
            with self.subTest(body=body):
                self.assertEqual(self.check(body)[0], 0)

    def test_more_words_for_source(self) -> None:
        """Q1183"""
        three = '\n<ol class="src"><li id="source-1">A</li><li id="source-2">B</li><li id="source-3">C</li></ol>'
        self.quiet(*(HEAD + f"<p>Ada ({text})</p>" + three for text in ("źr. 1, 2, 3", "źr. 1; źr. 2, 3", "ист. 1-3", "[źr. 1] [src. 2] [1; ист. 2] src 3")))
        for text in ("src. 1", "ист. 1", "Fuentes 1", "Fonti 1", "Kilder 1", "Prameny 1", "מקורות 1", "Źr.1", "Fontes 1", "fonte 1", "Källa 1", "bronnen 1", "források 1", "джер. 1", "במקור 1"):
            with self.subTest(text=text):
                self.assertIn("review sources [2] on line 3, [3] on line 3:", self.notes(HEAD + f"<p>Ada ({text})</p>" + three))
        for text in ("strona 1", "resource. 1", "л. 1", "fontanna 1", "S. 1", "Mill 1"):
            with self.subTest(text=text):
                self.assertIn("review sources [1] on line 3, [2]", self.notes(HEAD + f"<p>Ada ({text})</p>" + three))

    def test_new_checks_are_fast(self) -> None:
        start = time.process_time()
        for part in ("TODO ", "XXX ", "TBC ", "A TODO", '"a', "“a", "«", "tel. ", "tel 1 ", "+1 ", "Telefon a", "telefon: ", "1 ", "źr. ", "ист.", "мать", "на ", "A ", "TBC\n"):
            text = part * (30_000 // len(part))
            build_pdf.inspect_html(f'{HEAD}<p title="{html_safe(text)}">{text}</p>', self.html)
            for name in ("person-register" + part * 80, "person-register" + "copy" * 60):
                build_pdf.private_file(self.root / name.replace("/", ""), self.html)
        build_pdf.inspect_html(HEAD + "<td>tel. 601 234 567\n" * 10_000 + "TODO\n" * 20_000, self.html)
        for part in ("<!--", "<!-- a -->", "<style>", "<!-- a -- >", "<!", "‘a", "'a ", "„a", "TBC, ", "<td>TBC", "died ", "a. "):
            build_pdf.inspect_html(HEAD + part * (30_000 // len(part)), self.html)
        # The HTML parser of old Python versions is slow on open tags, so only our own search counts.
        for part in ('<p a="', "<p ", "<p a='x' ", "<p a= ", "</"):
            build_pdf.close_comments(HEAD + part * (30_000 // len(part)))
        # Under 5 s on a quiet Mac. The wide limit leaves room for a busy one.
        self.assertLess(time.process_time() - start, 15)

    def test_template_gives_no_new_note(self) -> None:
        """The new checks leave the report template as it was."""
        err = self.check(TEMPLATE)[1]
        for part in ("working mark", "opens a folder", "phone", "has no end"):
            self.assertNotIn(part, err)


def html_safe(text: str) -> str:
    return text.replace('"', "&quot;")


if __name__ == "__main__":
    unittest.main()
