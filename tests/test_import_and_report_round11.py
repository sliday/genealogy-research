"""Offline checks for import fields and dates, reviewed leads, private links, hidden text and report notes."""
from __future__ import annotations

import io
import json
import time
from contextlib import redirect_stdout

from scripts import evidence_audit as audit, register_search as leads
from tests.test_evidence_round8 import Case
from tests.test_files_round8 import TEMPLATE, Folder, build_pdf

HEAD = '<!doctype html><html><head><meta charset="utf-8"><title>Mill</title></head>\n<body>'
PNG = b"\x89PNG\r\n\x1a\n"


class TestImportRound11(Case):
    def load(self, **data) -> dict:
        data = {"source": "manual", "source_or_domain": "Mill Archive", "query": "Ada", **data}
        data = {k: v for k, v in data.items() if v is not None}
        path = self.case.parent / "export.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return leads.register(self.case, path, "Find Ada")

    def fs(self, record: dict | None = None, **data) -> dict:
        if record is not None:
            data["candidates"] = [{"rid": "ABCD-124", "record": {"persons": {"p": {"names": ["Ada Mill"]}}, **record}}]
        return self.load(**{"source": "familysearch", "source_or_domain": None, "candidates": [], **data})

    def refuses(self, *parts: str, call=None, **data) -> None:
        before = {p: p.read_bytes() for p in self.case.rglob("*") if p.is_file()}
        with self.assertRaises(leads.RegisterError) as stop:
            (call or self.load)(**data)
        for part in parts:
            self.assertIn(part, str(stop.exception))
        self.assertEqual({p: p.read_bytes() for p in self.case.rglob("*") if p.is_file()}, before)

    def test_unknown_fields_of_other_sources(self) -> None:
        """Q1074"""
        done = {"complete": True}
        accepted = "Accepted fields: blocked, candidates, captured_at, coverage, query, source, source_or_domain"
        for name in ("Blocked", "candidats", "note"):
            with self.subTest(name=name):
                self.refuses(f"familysearch input has unknown fields: {name}. {accepted}", call=self.fs, coverage=done, **{name: "login"})
        self.refuses("unknown fields: Blocked, candidats.", call=self.fs, coverage=done, Blocked="login", candidats=[])
        self.refuses("unknown fields: items.", call=self.fs, coverage=done, items=[{"id": "1", "source_title": "Act 1"}])
        self.refuses("gwar input has unknown fields: Blocked. Accepted fields: blocked, captured_at, coverage, hits, ",
                     source="gwar", source_or_domain=None, hits=[], coverage=done, Blocked="login")
        self.assertEqual(self.fs(coverage=done, blocked="login", captured_at="2026-01-02")["result_status"], "blocked")
        self.assertEqual(self.load(source="gwar", source_or_domain=None, hits=[], coverage=done, blocked="логин")["result_status"], "blocked")

    def test_source_type_of_a_manual_lead(self) -> None:
        """Q1090"""
        item = {"id": "1", "source_title": "Mill-7 on WikiTree"}
        self.load(items=[item | {"source_type": "user-tree"}, {"id": "2", "source_title": "Act 2"}])
        tree, act = self.rows("artifact-register.csv")
        self.assertEqual((tree["source_type"], act["source_type"]), ("user-tree", "unknown"))
        self.assertEqual((tree["status"], tree["originality"]), ("lead-only", "unknown"))
        self.assertEqual((audit.is_user_tree(tree), audit.is_user_tree(act)), (True, False))
        for bad in ("usertree", "User tree", "", 7, ["index"], None):
            with self.subTest(bad=bad):
                self.refuses("manual item #1 field 'source_type'", "index", "user-tree", items=[item | {"source_type": bad}])
        self.fs({}, coverage={"complete": True})
        self.assertEqual(self.rows("artifact-register.csv")[-1]["source_type"], "index")

    def test_misspelled_coverage_fields(self) -> None:
        """Q1083"""
        for name in ("unresolved_page", "Unresolved_Pages", "unresolvedPages", "unresovled_pages", "unresolved", "blocked_page",
                     "blocked-pages", "bloked_pages", "blocked", "pages_blocked", "pages unresolved"):
            with self.subTest(name=name):
                self.refuses(name, "blocked_pages, complete, unresolved_pages", items=[], coverage={"complete": True, name: [7, 8]})
        self.refuses("blocked_page, unresolved_page", call=self.fs, coverage={"complete": True, "unresolved_page": [7], "blocked_page": [2]})
        for number, extra in enumerate((
            {"note": "Księga"}, {"pages": "1-40"}, {"resolved_pages": [7]}, {"unblocked_pages": [3]}, {"pages_checked": 12}, {"страницы": "1-9"},
            {"Seiten": "1-9"}, {"strony": [1]}, {"years": "1870-1880"}, {"completed_at": "2026-01-02"}, {"unresolved_page": []}, {"unresolved_names": ["Ada"]},
        )):
            with self.subTest(extra=extra):
                self.assertEqual(self.load(items=[], query=f"Ada {number}", coverage={"complete": True, **extra})["result_status"], "not-found")
        self.assertEqual(self.load(items=[], coverage={"complete": True, "unresolved_pages": [7]})["result_status"], "partial")
        self.assertEqual(self.load(items=[], coverage={"complete": False, "unresolved_page": [7]})["result_status"], "partial")
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit):
            leads.main(["--help"])
        self.assertIn('"unresolved_pages"', out.getvalue())
        self.assertIn('"blocked_pages"', out.getvalue())
        self.assertIn('"source_type"', out.getvalue())

    def test_date_of_an_empty_search(self) -> None:
        """Q1051"""
        for at in ("2026-01-10T12:00:00Z", "2026-01-10", "2026-01-10T23:30:00+13:00", "2026-01-10 09:05"):
            for call, key in ((self.load, "items"), (self.fs, "candidates")):
                with self.subTest(at=at, key=key):
                    call(**{key: [], "captured_at": at, "coverage": {"complete": True}})
                    row = self.rows("search-log.csv")[-1]
                    self.assertEqual(row["timestamp"], at)
                    self.assertRegex(json.loads(row["filters"])["imported_at"], r"^20\d\d-\d\d-\d\dT")
        # A second import of the file adds no row.
        self.assertFalse(self.fs(captured_at=at, coverage={"complete": True})["added_search_log"])
        today = leads.utc_now()[:4]
        for at in ("10 stycznia 2026", "2026-13-40", "2026-01", "2999-01-10", "2026-01-10T99:00", "2026-01-10T12:00:00+99:99", "вчора"):
            with self.subTest(at=at):
                self.load(items=[], captured_at=at)
                row = self.rows("search-log.csv")[-1]
                self.assertEqual((row["timestamp"][:4], row["timestamp"][-1]), (today, "Z"))
                self.assertNotEqual(row["timestamp"], at)
                self.assertEqual(json.loads(row["filters"])["captured_at"], at)
        self.load(items=[])
        self.assertFalse({"captured_at", "imported_at"} & set(json.loads(self.rows("search-log.csv")[-1]["filters"])))

    def test_date_and_place_of_a_familysearch_lead(self) -> None:
        """Q1091"""
        self.fs({"record_date": "3 Mar 1879", "place_as_written": "Dołubowo, Vale"}, coverage={"complete": True})
        self.fs({}, query="b", coverage={"complete": True})
        self.fs({"record_date": 1879, "place_as_written": {"town": "Vale"}}, query="c", coverage={"complete": True})
        rows = self.rows("artifact-register.csv")
        self.assertEqual([(r["record_date"], r["place_as_written"]) for r in rows], [("3 Mar 1879", "Dołubowo, Vale"), ("", ""), ("1879", "")])
        people = {"p1": {"names": ["Jan Mill"]}, "p2": {"principal": True, "names": [" ", "Ada\n Mill", "Adela"]}}
        def title(persons: dict) -> str:
            return leads.fs_items({"candidates": [{"rid": "7", "record": {"persons": persons}}]})[0]["source_title"]
        self.assertEqual(title(people), "FamilySearch index entry 7: Ada Mill")
        self.assertEqual(title({"p1": {}, "p2": {"name": "Jan"}}), "FamilySearch index entry 7")

    def test_lead_that_was_rejected_before(self) -> None:
        """Q942"""
        items = [{"id": str(n), "source_title": f"Act {n}"} for n in (1, 2, 3)]
        self.assertEqual(self.load(items=items)["already_reviewed"], [])
        rows = self.rows("artifact-register.csv")
        rows[0].update(status="rejected", reliability_notes="Other man: father Karol")
        rows[2].update(status=" Lead-Only ")
        self.write("artifact-register.csv", *rows)
        before = (self.case / "artifact-register.csv").read_bytes()
        done = {"complete": True}
        result = self.load(items=items[:1], query="Ada again", coverage=done)
        self.assertEqual(result["already_reviewed"], [{"artifact_id": "A-0001", "status": "rejected"}])
        self.assertEqual((result["added_artifacts"], result["artifact_ids"]), (0, ["A-0001"]))
        step = self.rows("search-log.csv")[-1]["next_step"]
        self.assertNotIn("Verify originals", step)
        self.assertIn("artifact-register.csv", step)
        # One open lead keeps the usual next step, and a gap in the search keeps its own.
        result = self.load(items=items, query="Ada both", coverage=done)
        self.assertEqual([r["artifact_id"] for r in result["already_reviewed"]], ["A-0001"])
        self.assertIn("Verify originals", self.rows("search-log.csv")[-1]["next_step"])
        self.load(items=items[:1], query="Ada gap")
        self.assertIn("Complete the coverage", self.rows("search-log.csv")[-1]["next_step"])
        self.assertEqual((self.case / "artifact-register.csv").read_bytes(), before)
        for status in ("", "?", "unverified"):
            with self.subTest(status=status):
                rows[0]["status"] = status
                self.write("artifact-register.csv", *rows)
                self.assertEqual(self.load(items=items[:1])["already_reviewed"], [])


class TestReportRound11(Folder):
    def put(self, *names: str) -> None:
        for name in names:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(PNG)

    def notes(self, body: str, count: int = 1) -> str:
        code, err = self.check(body)
        self.assertEqual((code, err.count("Note: ")), (0, count), err)
        return err

    def fails(self, body: str, *parts: str) -> None:
        code, err = self.check(body)
        self.assertEqual(code, 1, err)
        for part in parts:
            self.assertIn(part, err)

    def test_links_to_other_private_files(self) -> None:
        """Q1077"""
        names = ("PROCESS.md", "vault/People/Anna Zagorska.md", "Vault/Research/młyn.md", "requests/usc.md", "requests/list.docx",
                 "sources/familysearch/2.json", "sources/manual/a.json", "tree.gramps", "tree.FTM", "tree.gpkg", "backup.zip", "dna-matches.csv",
                 "DNA_match_list.xlsx")
        self.put(*names, "scan.png")
        for name in names:
            with self.subTest(name=name):
                self.assertIn(f"review the link to {name} on line 2: ", self.notes(f'<p>Ada\n<a href="{name}">x</a></p>'))
        self.html.write_text('<a href="PROCESS.md">x</a><a href="scan.png">y</a>', encoding="utf-8")
        out = self.run_tool(build_pdf, "--html", self.html, "--check-only")[1]
        self.assertEqual(out.splitlines()[2:], ["  scan.png"])
        link = (self.root / "vault/People/Anna Zagorska.md").as_uri()
        self.assertIn("this case file", self.notes(f'<a href="{link}">x</a>', 2))

    def test_ordinary_scans_in_case_folders_stay_quiet(self) -> None:
        """Q1077"""
        names = ("vault/Documents/akt.jpg", "requests/odpowiedź.png", "sources/manual/scan.png", "sources/akt.json", "photos/README.md",
                 "vaults.html", "requests-list/a.pdf", "process.html", "adna.csv", "дерево.png", "sources/photos/2.json", "Bericht.pdf")
        self.put(*names)
        self.quiet(*(f'<a href="{name}">x</a>' for name in names), '<a href="https://example.org/vault/People/a.md">x</a>',
                   '<a href="https://example.org/tree.zip">x</a>', "<p>PROCESS.md and tree.gramps</p>")

    def test_grade_color_with_extra_words(self) -> None:
        """Q1078"""
        for label in ("Possible (one index)", "Possible.", "Possible?", "possible: one index", "<b>Possible</b> (one index)", "Possible - one index",
                      "Possible, one index"):
            with self.subTest(label=label):
                self.fails(f'<p>\n<span class="tag ok">{label}</span></p>', "on line 2 has the color class 'ok'; use 'maybe'")
        self.fails('<span class="tag ok">Unresolved (two men)</span><span class="tag maybe">Disproven.</span>', "use 'no'", "class 'maybe'")
        for label, color in (("Possible father", "ok"), ("Proven (two registers)", "maybe"), ("Proven false", "no")):
            with self.subTest(label=label):
                self.assertIn(f"review the grade '{label}' on line 1", self.notes(f'<span class="tag {color}">{label}</span>'))

    def test_grade_message_hides_an_address(self) -> None:
        """Q996"""
        for label in ("Possible (anna.mill@example.com)", "Possible father anna.mill@example.com"):
            with self.subTest(label=label):
                (self.root / "address.html").write_text(HEAD + f'<span class="tag ok">{label}</span>', encoding="utf-8")
                parser = build_pdf.ReportInspector()
                parser.feed((self.root / "address.html").read_text(encoding="utf-8"))
                parser.close()
                self.assertIn("Possible", str(parser.problems + parser.notes))
                self.assertNotIn("anna.mill", str(parser.problems + parser.notes))

    def test_ordinary_grades_stay_quiet(self) -> None:
        """Q1078"""
        self.quiet(*(f'<span class="tag {color}">{label}</span>' for label, color in (
            ("Possible", "maybe"), ("Possible (one index)", "maybe"), ("Possible or Probable", "ok"), ("Possible → Proven", "ok"), ("Proven?", "maybe"),
            ("Возможно (один индекс)", "ok"), ("Możliwe (jeden indeks)", "ok"), ("Möglich (ein Register)", "ok"), ("Можливо.", "ok"),
            ("Not possible", "no"), ("Impossible", "no"), ("Disproven?", "maybe"), ("[1]", "ok"))),
            '<span class="tag">Possible (one index)</span>')

    def test_share_key_in_a_link(self) -> None:
        """Q1085"""
        for url in ("https://www.dropbox.com/scl/fi/abc/scan.jpg?rlkey=k3j4h5k6&amp;dl=0", "https://www.dropbox.com/a?dl=0&amp;RLKEY=k3j4h5k6",
                    "https://example.org/a?ticket=k3j4h5k6def", "https://drive.google.com/file/d/1/view?resourcekey=0-k3j4h5k6",
                    "https://example.org/open?url=https%3A%2F%2Fwww.dropbox.com%2Fa%3Frlkey%3Dk3j4h5k6", "https://www.dropbox.com/a?%72lkey=k3j4h5k6"):
            with self.subTest(url=url):
                err = self.notes(f'<p>\n<a href="{url}">scan</a></p>')
                self.assertIn("review the link on line 2: its address may hold a login or key", err)
                self.assertNotIn("k3j4h5k6", err)
        self.quiet(*(f'<a href="{url}">x</a>' for url in (
            "https://www.dropbox.com/scl/fi/abc/scan.jpg?dl=0", "https://example.org/a?rlkey=&amp;dl=0", "https://example.org/a?rlkey=[hidden]",
            "https://example.org/a?rlkey=%5Bhidden%5D", "https://example.org/a?ticket=1879", "https://example.org/ticket/abc123def",
            "https://example.org/?resource=abc123def", "https://example.org/jednostka?sygn=353/1/2", "https://example.org/дело?фонд=1&amp;лист=2",
            "https://example.org/akte?blatt=3")))

    def test_email_address_in_a_report(self) -> None:
        """Q996"""
        for body in ("<p>Ada\nAsk: anna.mill@example.com</p>", "<p>\n<b>anna.mill</b>@example.com</p>", "<p>\nanna.mill&#64;example.com.</p>",
                     '<p>\n<a href="mailto:anna.mill@example.com">Write</a></p>', '<p>\n<a href="MAILTO:anna.mill%40example.com">Write</a></p>',
                     '<p>\n<a href="mailto:anna.mill@example.com">anna.mill@example.com</a></p>',
                     "<table><tr>\n<td>Адрес</td><td>anna.mill@example.com</td><td>x7</td></tr></table>", "<p>\nпошта.анна@приклад.укр</p>"):
            with self.subTest(body=body):
                err = self.notes(HEAD + "<p>Ada</p>" + body)
                self.assertIn("line 3", err)
                for part in ("anna", "анна", "example.com"):
                    self.assertNotIn(part, err)
        err = self.notes("<title>Mill</title><p>a@example.com\nb@example.com</p>\n<p>c@example.com d@example.com</p>")
        self.assertIn("lines 1, 2, 3", err)
        code, err = self.check('<title>Mill</title><a href="tel:+48600100200">x</a>')
        self.assertEqual((code, err.count("Note: review the email address or phone link on line 1")), (1, 1))

    def test_ordinary_text_without_a_contact(self) -> None:
        """Q996"""
        self.quiet(*(HEAD + body for body in (
            '<a href="https://example.org/maps/@50.06,19.94,12z">map</a>', "<p>https://example.org/a@b.com/scan</p>", "<p>Folio 12 @ 3 zł</p>",
            '<a href="mailto:?subject=Mill">Share</a>', "<p>@anna_mill</p>", "<p>act@12, арк.@5</p>", "<style>p::after{content:'a@example.com'}</style>Ada",
            "<p>Tel. 12, Kraków</p>", "<p>Phone book of 1912</p>", "<p>sygn. 353/1@2, Bl. 4</p>")))

    def test_hidden_text(self) -> None:
        """Q866"""
        for body in ("<p hidden>Secret Ada</p>", '<p style="display:none">Secret Ada</p>', '<p style="color:red; DISPLAY : NONE !important">Secret Ada</p>',
                     '<div hidden="until-found"><p>Secret <b>Ada</b></p></div>', '<p style="visibility:hidden">Secret Ada</p>',
                     "<div hidden><div></div>Secret Ada</div>", "<p hidden>Secret Ada", '<img hidden src="data:image/png;base64,AA" alt="">',
                     '<div hidden><img src="data:image/png;base64,AA" alt="Secret Ada"></div>'):
            with self.subTest(body=body):
                err = self.notes("<p>Mill</p>\n" + body)
                self.assertIn("line 2", err)
                self.assertNotIn("Secret", err)
        self.assertIn("line 1", self.notes('<p style="display:none!important;display:block">Secret</p>'))
        self.quiet('<p style="display:block !important;display:none">Ada</p>')
        self.assertIn("lines 1, 3", self.notes("<p hidden>a</p>\n<p>b</p>\n<div style='display:none'>c<p hidden>d</p></div>"))

    def test_visible_text_stays_quiet(self) -> None:
        """Q866"""
        self.quiet("<p hidden></p><p>Ada</p>", "<p hidden> \n</p>Ada", '<p style="display:block">Ada</p>', '<p hidden style="display:block">Ada</p>',
                   '<span aria-hidden="true">→</span>', "<p>display:none</p>", '<p style="overflow:hidden">Ada</p>', '<p style="display:none;display:block">Ada</p>',
                   "<details><summary>Ada</summary>Akt</details>", "<style>@media print{.nav{display:none}}</style><p class='nav'>Ada</p>",
                   '<p title="hidden">Ukryty wpis, скрытый текст, verborgen</p>', "<p hidden><p>Ada</p>", "<p hidden><div>Ada</div>", "<p hidden><ul><li>Ada</li></ul>")

    def test_character_encoding(self) -> None:
        """Q1080"""
        page = "<html><head>{}<title>Mill</title></head><body><p>Anna Zagórska</p></body></html>"
        self.assertIn('Add <meta charset="utf-8">', self.notes(page.format("")))
        for meta in ('<meta charset="windows-1251">', '<meta http-equiv="Content-Type" content="text/html; charset=windows-1251">',
                     '<meta charset="windows-1251"><meta charset="utf-8">'):
            with self.subTest(meta=meta):
                self.assertIn("line 2 declares the encoding 'windows-1251'", self.notes(page.format("\n" + meta)))
        for meta in ('<meta charset="utf-8">', '<META CHARSET=" UTF-8 ">', '<meta charset="utf8">',
                     "<meta http-equiv='content-type' content='text/html;charset=\"UTF-8\"'>", '<meta name="author" content="charset=x"><meta charset="utf-8">'):
            self.quiet(page.format(meta))
        plain = page.replace("ó", "&oacute;")
        self.quiet("\ufeff" + page.format(""), plain.format(""), plain.format('<meta charset="windows-1251">'))
        self.assertNotIn("encoding", self.notes(plain.format("<!-- Zagórska -->")))
        self.assertIn('<meta charset="utf-8">', TEMPLATE)

    def test_files_outside_the_report_folder(self) -> None:
        """Q998"""
        self.html = self.root / "case/report.html"
        self.put("outside.png", "akt.png", "case/photos/scan.png", "case/..skan.png")
        err = self.notes('<p>\n<img src="../outside.png" alt="a"></p><img src="photos/scan.png" alt="">')
        self.assertRegex(err, r"\.\./outside\.png on line 2 .*outside the report folder.*Copy the file beside the report")
        err = self.notes('<img src="photos/../../outside.png" alt="a">\n<a href="%2E%2E/outside.png">x</a><a href="../akt.png">y</a>', 2)
        self.assertIn("../outside.png on lines 1, 2 ", err)
        self.assertIn("../akt.png on line 2 ", err)
        self.quiet('<img src="photos/scan.png" alt="a">', '<img src="./photos/../photos/scan.png" alt="a">', '<img src="..skan.png" alt="a">',
                   '<a href="https://example.org/../a.png">x</a>', '<a href="..">x</a>', "<p>../outside.png</p>")

    def test_source_that_no_text_cites(self) -> None:
        """Q1084"""
        two = '\n<ol class="src"><li id="source-1">A</li>\n<li id="source-2">B</li></ol>'
        one = '<a href="#source-1">[1]</a>'
        err = self.notes(HEAD + one + two)
        self.assertRegex(err, r"review source \[2\] on line 4: ")
        three = two.replace("</ol>", '\n<li id="source-3">see [2] C</li></ol>')
        self.assertIn("review sources [2] on line 4, [3] on line 5: ", self.notes(HEAD + one + three))
        self.assertIn("review source [2] on line 4: ", self.notes(HEAD + "Born 1902, aged 2, source 1, p. 2" + two))
        for place in ("p. 2", "s. 2", "л. 2", "арк. 2", "S. 2", "f. 2v", "No. 2", "col. 1-2"):
            with self.subTest(place=place):
                self.assertIn("review source [2] on line 4: ", self.notes(HEAD + f"Born 1879 [1, {place}]." + two))
        self.quiet(HEAD + "<p>Source 1</p><p>Source 2</p>" + two, HEAD + "<td>Ada</td><td>Source 1, 2</td>" + two)
        self.quiet(*(HEAD + body + two for body in (
            one + '<a href="#source-2">[2]</a>', '<a href="#source-1">register</a><a href="#source%2D2">akt</a>', "Ada [1] and Jan [2, f. 14v]",
            "Ada [1, 2]", "Ada [1–2]", "Ada [1-2]", "Ada (sources 1–2)", "Ada<sup>1, 2</sup>", "Ada<sup>1</sup> Jan<sup>2</sup>", "Źródło 1, źródło 2", "Источники 1, 2",
            "Quelle 1 und Quelle 2", "<blockquote>[1] [2]</blockquote>", "[<b>2</b>] [1]")))
        self.quiet(HEAD + one + two.replace(' id="source-2"', ""), HEAD + one + two.replace('B</li>', '<b id="b">B</b></li>') + '<a href="#b">x</a>',
                   HEAD + "<p>Ada</p><ol><li id='source-1'>A</ol>")

    def test_new_checks_are_fast(self) -> None:
        start = time.process_time()
        for part in ("a@", "@", "a.", "-a@a.", "[1", "[1, ", "Source ", "Possible ", "https://", "а@б.", "1-", ";display", "&#64;"):
            text = part * (30_000 // len(part))
            build_pdf.inspect_html(f'{HEAD}<p style="{text}">{text}</p><span class="tag ok">{text}</span>', self.html)
        for part in ("?ticket=", "&rlkey", "?ticket=a", "%3Fticket%3D", ";ticket=a1"):
            build_pdf.holds_login("https://e.org/" + part * (3_900 // len(part)))
        build_pdf.inspect_html(HEAD + "a@example.com\n" * 30_000, self.html)
        build_pdf.inspect_html(HEAD + "<p hidden>" * 3_000 + "<div hidden>a" * 3_000, self.html)
        self.assertLess(time.process_time() - start, 5)

    def test_wide_image_fits_the_page(self) -> None:
        """Q1079"""
        style = TEMPLATE[TEMPLATE.index("<style>"):TEMPLATE.index("</style>")]
        screen, printed = style.split("@media print {")
        self.assertRegex(screen, r"(?m)^img \{ max-width:100%; height:auto; \}$")
        self.assertRegex(screen, r"(?m)^figure img \{ display:block; ")
        self.assertRegex(printed, r"(?m)^ pre \{ white-space:pre-wrap; \}$")
