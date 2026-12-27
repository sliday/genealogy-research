"""Offline checks for artifact IDs in notes, the import help, private links of a report and the tree link."""
from __future__ import annotations

import io
import json
import re
import time
from contextlib import redirect_stdout
from html.parser import HTMLParser

from scripts import evidence_audit as audit, register_search as leads
from tests.test_evidence_round8 import Case
from tests.test_files_round8 import SOURCES, TEMPLATE, Folder, build_pdf


class TestImportRound10(Case):
    def load(self, *ids: str) -> list[str]:
        path = self.case.parent / "export.json"
        path.write_text(json.dumps(dict(source="manual", source_or_domain="Mill Archive", query="Ada", items=[
            dict(id=i, source_title="Act") for i in ids])), encoding="utf-8")
        return leads.register(self.case, path, "Find Ada")["artifact_ids"]

    def forget(self, *ids: str) -> None:
        """Delete artifacts and the search log that names them."""
        self.write("artifact-register.csv", *(r for r in self.rows("artifact-register.csv") if r["artifact_id"] not in ids))
        self.write("search-log.csv")

    def test_note_keeps_a_deleted_id(self) -> None:
        """Q940"""
        self.assertEqual(self.load("1", "2"), ["A-0001", "A-0002"])
        for name, text in (
            ("vault/People/Jan.md", "Rejected: A-0002 other man"), ("photos/README.md", "| 01.jpg | Jan | A-0002 |"),
            ("vault/index.md", "Отклонено: А-0002"), ("vault/Research/Kraków/młyn.md", "Odrzucono [[A–0002]]"),
        ):
            with self.subTest(name=name):
                self.forget("A-0002", "A-0003")
                path = self.case / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
                self.assertEqual(self.load("3"), ["A-0003"])
                path.unlink()
        # A note keeps one ID and another file keeps the next.
        self.forget("A-0002", "A-0003")
        (self.case / "vault/People/Jan.md").parent.mkdir(exist_ok=True)
        (self.case / "vault/People/Jan.md").write_text("A-0002", encoding="utf-8")
        (self.case / "photos/README.md").write_text("A-0003", encoding="utf-8")
        self.assertEqual(self.load("4"), ["A-0004"])

    def test_other_note_numbers_keep_no_id(self) -> None:
        """Q940"""
        self.load("1")
        folder = self.case / "vault/People"
        folder.mkdir(parents=True)
        for text in ("GARF, fond A-353, op. 2", "Акт 2, справа 2", "Akte 2, Blatt 2", "akt 2, sygn. AA-2", "DNA-2, C-0002, reel A 2"):
            with self.subTest(text=text):
                (folder / "Jan.md").write_text(text, encoding="utf-8")
                self.assertEqual(self.load("2"), ["A-0002"])
                self.forget("A-0002")

    def test_help_example_imports(self) -> None:
        """Q956"""
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit) as stop:
            leads.main(["--help"])
        self.assertEqual(stop.exception.code, 0)
        text = out.getvalue()
        self.assertTrue(text.isascii())
        example = text[text.index("\n{") + 1:text.index("\n}") + 2]
        data = json.loads(example)
        self.assertEqual(set(data), leads.MANUAL_KEYS - {"blocked"})
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(set(data["items"][0]), leads.MANUAL_ITEM_KEYS - {"snapshot"})
        path = self.case.parent / "search.json"
        path.write_text(example, encoding="utf-8")
        result = leads.register(self.case, path, "Find Ada")
        self.assertEqual((result["added_artifacts"], result["result_status"]), (1, "found"))
        row = self.rows("artifact-register.csv")[0]
        for field in ("source_title", *leads.MANUAL_TEXT_FIELDS):
            self.assertEqual(row.get(field, data["items"][0][field]), data["items"][0][field])
        self.assertEqual((row["status"], row["captured_at"]), ("lead-only", data["captured_at"]))


class TestReportRound10(Folder):
    def put(self, *names: str) -> None:
        for name in names:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x", encoding="utf-8")

    def test_links_to_private_case_files(self) -> None:
        """Q995"""
        self.assertEqual(build_pdf.CASE_FILES, {*audit.REGISTER_SCHEMAS, "research-state.md", "case-intake.yaml", "scan-log.jsonl"})
        names = ("person-register.csv", "research-state.md", "scan-log.jsonl", "tree.ged", "Tree.GEDCOM", "drzewo młyn.ged")
        self.put(*names, "scan.png", "old/person-register.csv")
        for name in names:
            with self.subTest(name=name):
                code, err = self.check(f'<p>Ada\n<a href="{name}">file</a></p>')
                self.assertEqual((code, err.count("Note: ")), (0, 1))
                self.assertIn(f"review the link to {name} on line 2: ", err)
        code, err = self.check('<a href="person-register.csv#P-1">a</a><a href="tree.ged">b</a>\n<a href="old/person%2Dregister.csv">c</a>\n'
                               '<a href="person-register.csv">d</a><a href="scan.png">e</a>')
        self.assertEqual((code, err.count("Note: ")), (0, 3))
        for part in ("person-register.csv on lines 1, 3:", "tree.ged on line 1:", "old/person-register.csv on line 2:"):
            self.assertIn(f"review the link to {part}", err)
        # A list of files to send must not name a private file.
        out = self.run_tool(build_pdf, "--html", self.html, "--check-only")[1]
        self.assertEqual(out.splitlines()[2:], ["  scan.png"])

    def test_ordinary_file_links_stay_quiet(self) -> None:
        """Q995"""
        names = ("scan.png", "photos/README.md", "final-report.md", "akt-urodzenia.csv", "метрика.pdf", "ged.jpg", "Stammbaum.ged.png", "лист.jsonl")
        self.put(*names)
        self.quiet(*(f'<a href="{name}">x</a>' for name in names), '<a href="https://example.org/tree.ged">x</a>',
                   '<a href="https://example.org/person-register.csv">x</a>', "<p>person-register.csv and tree.ged</p>")

    def test_login_in_a_source_link(self) -> None:
        """Q997"""
        for url, secret in (
            ("https://example.org/scan?id=4&token=abc123secret", "abc123secret"),
            ("https://example.org/scan?id=4&amp;token=abc123secret", "abc123secret"),
            ("https://bob:pw7secret@example.org/x", "pw7secret"), ("HTTPS://bob:pw7secret@example.org/x", "pw7secret"),
            ("https://example.org/x;jsessionid=9F3Csecret", "9F3Csecret"),
            ("https://example.org/scan?note=" + "a" * 20_000 + "&amp;token=abc123secret", "abc123secret"),
            ("https://example.org/open?url=https%3A%2F%2Fexample.com%2Fa%3Fapi_key%3D77secret", "77secret"),
        ):
            with self.subTest(url=url):
                code, err = self.check(f'<p>Ada\n<a href="{url}">scan</a></p>')
                self.assertEqual((code, err.count("Note: ")), (0, 1))
                self.assertIn("review the link on line 2: ", err)
                self.assertNotIn(secret, err)
                self.assertNotIn("bob", err)
        link = '<a href="https://example.org/?token=abc123secret">x</a>'
        code, err = self.check(f'{link}<a href="https://b:abc123secret@example.org">y</a>\n<a href="">z</a>{link}')
        self.assertEqual((code, err.count("Note: ")), (0, 3))
        self.assertIn("review the 2 links on line 1: ", err)
        self.assertIn("review the link on line 2: its address", err)
        self.assertNotIn("abc123secret", err)

    def test_ordinary_source_links_stay_quiet(self) -> None:
        """Q997"""
        self.quiet(*(f'<a href="{url}">x</a>' for url in (
            "https://example.org/?record_key=5", "https://www.familysearch.org/ark:/61903/3:1:S3HT-XYZ?i=4&amp;cc=1&amp;wc=M9",
            "https://example.org/jednostka?sygn=353/1/2&amp;strona=14", "https://example.org/дело?фонд=1&amp;опись=2",
            "https://example.org/справа?арк=5", "https://example.org/akte?signatur=K-12&amp;blatt=3", "https://example.org/maps/@50.06,19.94,12z",
            "https://example.org:8080/a@b", "https://example.org/?token=", "https://example.org/?token=[hidden]", "https://example.org/?token=%5Bhidden%5D", "mailto:ada@example.org",
            "https://example.org/?code=AB12", "#top")))

    def test_link_checks_are_fast(self) -> None:
        self.put("tree.ged")
        start = time.process_time()
        for url in ("https://e.org/" + part * (20_000 // len(part)) for part in ("?a=", "?", "&a", ";a", "http://", "@", ":", "-", "?a=%3F")):
            self.assertEqual(self.check(f'<a href="{url}">x</a>')[0], 0)
        self.assertLess(time.process_time() - start, 5)

    def test_source_list_links_to_the_tree(self) -> None:
        """Q115"""
        sources = TEMPLATE[TEMPLATE.index('<h2 id="sources">'):TEMPLATE.index("</main>")]
        link = re.search(r'<p class="([^"]+)"><a href="#(tree-title)">[^<]+</a></p>', sources)
        self.assertIsNotNone(link)
        self.assertLess(link.start(), sources.index('<ol class="src">'))
        ids = []
        parser = HTMLParser()
        parser.handle_starttag = lambda tag, attrs: ids.append(dict(attrs).get("id"))
        parser.feed(TEMPLATE)
        self.assertEqual(ids.count("tree-title"), 1)
        # A finished report with a tree passes. A report without one learns which link to remove.
        self.quiet(f'<h2 id="tree-title">Tree</h2>{link[0]}{SOURCES}')
        code, err = self.check(link[0] + SOURCES)
        self.assertEqual(code, 1)
        self.assertIn("broken internal link #tree-title on line 1", err)
