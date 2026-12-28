"""Offline checks for share links, kinship rows, family cards, grades and private paths in a report, and for downloads and imports."""
from __future__ import annotations

import io
import json
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout

from scripts import register_search as leads
from tests.test_evidence_round8 import Case
from tests.test_files_round8 import Folder, build_pdf, hash_artifact

HEAD = '<!doctype html><html><head><meta charset="utf-8"><title>Mill</title></head>\n<body>'
TWO = '\n<ol class="src"><li id="source-1">Act 1</li><li id="source-2">Act 2</li></ol>'
SHARE = "A share link opens the folder or file"
CONTACT = "each reader of the report can see and use it"
JPEG = b"\xff\xd8\xff\xe0" + b"\0" * 40 + b"\xff\xd9"


def row(name: str, text: str, grade: str = "Proven", color: str = "ok") -> str:
    return f'\n<tr id="relationship-{name}"><td>{text}</td><td><span class="tag {color}">{grade}</span></td></tr>'


def card(target: str, name: str = "", years: str = "", status: str = "") -> str:
    return (f'\n<a class="person-card" href="#relationship-{target}"><span class="person-role">Relative</span><bdi class="person-name">{name}</bdi>'
            f'<span class="person-years">{years}</span>' + (f'<span class="person-status">{status}</span>' if status else "") + "</a>")


class TestReportRound15(Folder):
    def notes(self, body: str, count: int = 1) -> str:
        code, err = self.check(body)
        self.assertEqual((code, err.count("Note: ")), (0, count), err)
        return err

    def test_share_links_of_more_clouds(self) -> None:
        """Q1478"""
        for url in ("https://www.dropbox.com/s/AbCdEf123/tree.pdf?dl=0", "https://dropbox.com/sh/AbCdEf123/x", "https://disk.yandex.ru/d/AbCdEf123", "https://disk.yandex.com/i/AbCdEf123",
                    "https://yadi.sh/d/AbCdEf123", "https://yadi.sk/i/AbCdEf123", "https://cloud.mail.ru/public/AbCd/AbCdEf123", "https://drive.google.com/file/d/AbCdEf123/view",
                    "https://drive.google.com/file/d/AbCdEf123", "https://drive.google.com/open?id=AbCdEf123"):
            with self.subTest(url=url):
                err = self.notes(f'{HEAD}<p>\n<a href="{url}">x</a></p>')
                self.assertIn(SHARE, err)
                self.assertIn("on line 3", err)
                self.assertNotIn("AbCdEf123", err)
        self.quiet(*(f'<a href="{url}">x</a>' for url in (
            "https://www.dropbox.com/help", "https://www.dropbox.com/support/s", "https://disk.yandex.ru/", "https://cloud.mail.ru/", "https://yandex.ru/archive/d/12", "https://mail.ru/public/12",
            "https://drive.google.com/file/", "https://www.familysearch.org/ark:/61903/3:1:ABCD-1", "https://szukajwarchiwach.gov.pl/s/12", "https://archive.example.org/s/12/public/3")))

    def test_strong_kinship_row_without_a_source(self) -> None:
        """Q1496"""
        def page(*rows: str) -> str:
            return f"{HEAD}<table>{''.join(rows)}</table><p>[1] [2]</p>{TWO}"

        err = self.notes(page(row("a", "Birth act, group G1"), row("b", "Birth act [1]"), row("c", "Marriage act", "Probable (one record)"), row("d", "Letter", "Unresolved", "no")))
        self.assertIn("review the kinship rows on lines 3, 5: ", err)
        self.assertIn("review the kinship row on line 3: ", self.notes(page(row("a", "Akt urodzenia", "Udowodnione"))))
        # A link to another section names no source.
        self.assertIn("review the kinship row on line 3: ", self.notes(page(row("a", '<a href="#method">Method</a>')) + '<h2 id="method">Method</h2>'))
        self.quiet(*(page(row("a", text)) for text in (
            "Birth act [1]", 'Birth act <a href="#source-1">[1]</a>', 'Birth act <a href="#source-1">see</a>', "Birth act<sup>1</sup>", "Birth act¹", "Birth act, source 2", "Birth act [1, f. 14v]",
            "Źródła: 1, 2", "Источник 2", "Quelle 1", '<a href="https://archive.example.org/act/12">Birth act 12</a>', "Birth act, A-0012")),
            *(page(row("a", "Letter", grade, color)) for grade, color in (("Possible", "maybe"), ("Disproven", "no"), ("Not proven", "no"), ("Proven?", "maybe"), ("Możliwe", "maybe"))),
            f"{HEAD}<table><tr><td>Miller</td><td><span class=\"tag ok\">Proven</span></td></tr></table>",
            # One cell cites for two rows.
            page('<tr id="relationship-a"><td rowspan="2">Act [1]</td><td><span class="tag ok">Proven</span></td></tr>'
                 '<tr id="relationship-b"><td><span class="tag ok">Proven</span></td></tr>'))
        spans = '<tr id="relationship-a"><td rowspan="2">Act [1]</td><td><span class="tag ok">Proven</span></td></tr>' + row("b", "x") + row("c", "x")
        self.assertIn("row on line 4:", self.notes(page(spans)))
        self.assertIn("row on line 4:", self.notes(page(spans.replace('"2"', '" 2 "'))))
        self.notes(page(spans.replace('"2"', f'"{"9" * 4301}"')), 0)
        # A name that spans rows cites nothing for them.
        name = '<tr id="relationship-a"><td rowspan="2">Jan Mill</td><td>{}</td><td><span class="tag ok">Proven</span></td></tr>' + row("b", "x")
        for source in ("Act [1]", '<a href="#source-1">act 12</a>'):
            self.assertIn("row on line 3:", self.notes(page(name.format(source))))
        linked = '<tr id="relationship-a"><td rowspan="2"><a href="#source-1">act 12</a></td><td><span class="tag ok">Proven</span></td></tr>' + row("b", "x")
        self.notes(page(linked), 0)
        # A span ends with its table and its group of rows.
        cited = row("a", "x").replace("<td>", '<td rowspan="3">Act [1]</td><td>', 1)
        for between in ("</table><table>", "</tbody><tbody>", "<tbody>"):
            self.assertIn("kinship row on line", self.notes(page(cited + between + row("b", "x"))))
        caption = '<caption><a href="https://example.org">Catalogue</a></caption>'
        self.assertIn("kinship row on line", self.notes(page(caption + row("a", "x"))))
        # A table in a cell belongs to that cell. Its sources count for the row around it.
        for inner in ("<caption>Act [1]</caption>", "<tr><td>Act [1]</td></tr>", '<tr><td><a href="#source-1">act 12</a></td></tr>'):
            nested = '<td rowspan="2"><table>' + inner + "</table></td><td>"
            first = row("a", "x").replace("<td>", nested, 1)
            self.notes(page(first + row("b", "x")), 0)
            self.assertIn("kinship row on line", self.notes(page(first + row("b", "x") + row("c", "x"))))
        # A link to another row is no source, and rows without end tags count too.
        self.assertIn("on line 3", self.notes(page(row("a", 'See <a href="#relationship-a">the row</a>'))))
        self.assertIn("rows on lines 3, 4:", self.notes(page(row("a", "Act"), row("b", "Act")).replace("</tr>", "")))

    def test_dna_files_of_more_companies(self) -> None:
        """Q1479"""
        def link(name: str) -> str:
            (self.root / name).write_bytes(b"xx")
            return f'<p>Ada\n<a href="{name}">x</a></p>'

        for name in ("123456-autosomal-o37-results-20191010.csv.gz", "37_B12345_Chrom_Autosomal_20230101.csv", "one-to-many.csv", "123456-x-chromosome-o37-results.csv", "37_B12345_Chrom_X_20230101.csv",
                     "GEDmatch One-to-Many.xlsx"):
            with self.subTest(name=name):
                self.assertIn(f"review the link to {name} on line 2: this case file", self.notes(link(name)))
        self.quiet(*map(link, ("autosomal-method.csv", "autosomal-method.txt", "one-to-many.html", "chromosome-map.csv", "stone-to-many.csv", "Chrom.csv")))

    def test_source_numbers_after_a_colon(self) -> None:
        """Q1498"""
        self.quiet(*(f"{HEAD}<p>Born ({text}).</p>{TWO}" for text in (
            "Sources: 1, 2", "Quellen: 1, 2", "Źródła: 1, 2", "Источники: 1, 2", "Zdroje č. 1, 2", "Zdroje: č. 1, č. 2", "Sources : 1 and 2", "Źr.: 1, 2", "Джерела: 1–2", "Źródła: 1 oraz 2",
            "<b>Sources:</b> 1, 2", "Sources 1, 2")))
        for text in ("Sources: 1", "Sources: 1 and 2 children", "Sources: 1, a letter of 1879"):
            with self.subTest(text=text):
                self.assertIn("review source [2]", self.notes(f"{HEAD}<p>Born ({text}).</p>{TWO}"))
        for text in ("Sources: 2 birth acts", "Sources: 2 pages", "Sources: 2 January 1879", "Quellen: 2 Briefe"):
            with self.subTest(text=text):
                self.assertIn("review source [2]", self.notes(f"{HEAD}<p>Born [1] ({text}).</p>{TWO}"))

    def test_two_cards_open_one_row(self) -> None:
        """Q1487"""
        rows = "<table>" + row("parent-1", "Jan Mill → Ada Mill [1]") + row("parent-2", "Eva Mill → Ada Mill [1]") + row("both", "Jan Mill &amp; Eva Mill → Ada Mill [1]") + row("parents", "Family [1]") + "</table>"
        err = self.notes(card("parent-1", "Jan Mill") + card("parent-1", "Eva Mill") + rows)
        self.assertIn("review the family cards on lines 2, 3: they open the same evidence row #relationship-parent-1", err)
        self.assertNotIn("Eva", err)
        self.notes(card("parent-1") + card("%70arent-1") + rows)
        parsons = "<table>" + row("parsons", "Jan Parsons → Ada Mill [1]") + "</table>"
        self.assertIn("lines 2, 3", self.notes(card("parsons", "Jan Parsons") + card("parsons", "Eva Mill") + parsons))
        # The child in the row does not explain two cards. Two faults stand side by side.
        self.notes(card("parent-1", "Jan Mill") + card("parent-1", "Ada Mill") + card("parent-2", "Eva Mill") + card("parent-2", "Tom") + rows, 2)
        self.quiet(*(cards + rows for cards in (
            card("parent-1", "Jan Mill") + card("parent-2", "Eva Mill"), card("parent-1", "Jan Mill") + card("parent-1", "JAN Mill"), card("both", "Jan Mill") + card("both", "Eva Mill"),
            card("parents", "Jan") + card("parents", "Eva"), card("parent-1", "Jan Mill") + '<a href="#relationship-parent-1">evidence</a>')))

    def test_denied_grade_in_green(self) -> None:
        """Q1500"""
        for label, use in (("Not proven", "no"), ("Unproven", "no"), ("Refuted", "no"), ("Unlikely", "no"), ("Hypothesis", "maybe"), ("Not proven (one act)", "no"), ("Not yet proven", "no"), ("Не доказано", "no"),
                           ("<b>Not</b> proven", "no"), ("Nicht bewiesen", "no")):
            with self.subTest(label=label):
                err = self.notes(f'<p>\n<span class="tag ok">{label}</span></p>')
                self.assertIn("on line 2: it denies or doubts the claim", err)
                self.assertIn(f"Use '{use}'", err)
        err = self.notes('<span class="tag ok">Not proven (/Users/anna/scan.jpg; tel. 0171 1234567)</span>', 2)
        self.assertNotRegex(err, "anna|0171")
        self.quiet(*(f'<span class="tag {color}">{label}</span>' for label, color in (
            ("Proven", "ok"), ("Not proven", "no"), ("Unproven", "maybe"), ("Undisputed", "ok"), ("Uncle", "ok"), ("Unanimous", "ok"), ("Notary act", "ok"), ("Not disproven", "ok"),
            ("Not proven in 2020, now Proven", "ok"), ("Nie żyje", "ok"), ("Не женат", "ok"))))

    def test_life_years_run_backwards(self) -> None:
        """Q1494"""
        err = self.notes(card("a", years="1850–1912") + card("b", years="1950–1912") + card("c", years="1879 – 2942") + "<table>" + row("a", "[1]") + row("b", "[1]") + row("c", "[1]") + "</table>")
        self.assertIn("1950–1912 on line 3, 1879–2942 on line 4", err)
        for years in ("12.03.1950 – 1.4.1912", "* 1950 † 1912", "1950-03-12 – 1912-04-01", "c. 1950-1912", "b. 1950, d. 1912"):
            with self.subTest(years=years):
                self.assertIn("1950–1912 on line 1", self.notes(f'<span class="person-years">{years}</span>'))
        self.quiet(*(f'<span class="person-years">{years}</span>' for years in (
            "1850–1912", "c. 1850–?", "1850–", "–1912", "1850", "1850–1850", "1879 (1878 in the census)", "1879-03-01 / 1878", "1850–1912 (1910 in one index)", "5639–5701", "2422–2480", "до 1850 – после 1912",
            "um 1850–1912", "ok. 1850–1912", "living")), "<p>1950–1912</p>")

    def test_two_entries_with_the_same_text(self) -> None:
        """Q1497"""
        def page(*entries: str) -> str:
            return f'{HEAD}<p>Born {" ".join(f"[{n}]" for n in range(1, len(entries) + 1))}</p><ol class="src">' + "".join(f'\n<li id="s{n}">{text}</li>' for n, text in enumerate(entries, 1)) + "</ol>"

        err = self.notes(page("Mill parish, births, act 1.", "Vale", "<b>Mill</b> parish,\nbirths, act 1", "Vale"))
        self.assertIn("review the sources [1] on line 3 and [3] on line 5; [2] on line 4 and [4] on line 7: ", err)
        self.quiet(page("Mill parish, births, act 1.", "Mill parish, births, act 2."), page("Akt 1", "Akt 1a"), page("", ""),
                   page("Mill, act 1") + '<ol class="src"><li value="2">Mill, act 1</li></ol><p>[2]</p>', "<ol><li>Mill</li><li>Mill</li></ol>")
        self.notes(page("Mill", "Mill").replace("</li>", ""))

    def test_phone_signs_and_messengers(self) -> None:
        """Q1480"""
        for text in ("☎ 601 234 567", "Viber 0671234567", "Signal: 0171 1234567", "tālr. 29123456", "📞 +48 601 234 567", "✆ 601234567", "☎️ 601 234 567", "Tālrunis: 29123456", "Viber: 067 123 45 67"):
            with self.subTest(text=text):
                err = self.notes(f"{HEAD}<p>\nAsk Eva Roe, {text}.</p>")
                self.assertIn(CONTACT, err)
                self.assertIn("on line 3", err)
        self.quiet(*(f"{HEAD}<p>{text}.</p>" for text in (
            "signal 1234", "☎ 12", "☎ 2-34-56", "Signal Corps, 1917–1918, 1920", "Signal 1916-1918", "signal station 12, act 1234567", "Viber 12", "☎ 12.03.1879", "Signal 353/1879")))

    def test_linked_grade_with_a_remark(self) -> None:
        """Q765"""
        def page(status: str, grade: str) -> str:
            return f'{card("a", status=status)}<a class="tag" style="color:#111" href="#relationship-a">{status}</a><table>' + row("a", "[1]", grade, "x") .replace("tag x", 'tag" style="color:#111') + "</table>"

        self.quiet(*(page(*pair) for pair in (("Probable", "Probable (one record)"), ("Probable", "Probable."), ("Probable (one record)", "probable"), ("Probable", "Probable: one record"),
                                              ("Probable (one act)", "Probable, one index"), ("Prawdopodobne", "prawdopodobne"))))
        for status, grade in (("Probable", "Proven (one record)"), ("Probable", "Probable?"), ("Proven", "Proven, now Possible"), ("Probable", "Probable father"), ("Proven", "Not proven"), ("Probable", "Possible.")):
            with self.subTest(status=status, grade=grade):
                code, err = self.check(page(status, grade))
                self.assertEqual((code, err.count("status mismatch for #relationship-a")), (1, 2), err)

    def test_home_folder_in_the_text(self) -> None:
        """Q1188"""
        (self.root / "scan.jpg").write_bytes(JPEG)
        for body in ("Scan: /Users/anna/Documents/case/scan.jpg", '<img src="scan.jpg" alt="C:\\Users\\anna\\scan.jpg">', "(/home/anna/case/scan.jpg)", "file:///Users/anna/scan.jpg", "/Users/<b>anna</b>/scan.jpg",
                     "/home/anna roe/scan.jpg", '<span title="c:/users/anna/x">x</span>', "<code>/Users/anna</code>"):
            with self.subTest(body=body):
                err = self.notes(f"{HEAD}<p>Ada\n{body}</p>")
                self.assertIn("review the text on line 3: it holds the path of a home folder", err)
                self.assertNotIn("anna", err)
        self.assertIn("on lines 1, 3:", self.notes('<p title="/Users/anna/a">x\n\n/home/eva/b and /Users/eva/c</p>'))
        self.quiet(*(f"{HEAD}<p>{text}</p>" for text in (
            "https://example.org/home/anna/x", "www.example.org/Users/anna/x", "example.org/home/page/2", "/Users/Shared/scan.jpg", "Users/anna", "at home/abroad/away", "C:\\Users\\Public\\scan.jpg",
            "scans/home/anna/x.jpg", "the /users/anna page", "/home/", "born at home / in hospital")))

    def test_color_of_a_translated_grade(self) -> None:
        """Q1477"""
        for label, color, right in (("Możliwe", "ok", "maybe"), ("Возможно", "ok", "maybe"), ("Udowodnione", "no", "ok"), ("Доказано", "no", "ok"), ("Prouvé", "no", "ok"), ("Prouve\u0301", "no", "ok"),
                                    ("Bewiesen", "no", "ok"), ("Wahrscheinlich", "no", "ok"), ("Можливо", "ok", "maybe"), ("Widerlegt", "ok", "no")):
            with self.subTest(label=label):
                self.assertIn(f"which has {right!r}", self.notes(f'<p>\n<span class="tag {color}">{label}</span></p>'))
        self.quiet(*(f'<span class="tag {color}">{label}</span>' for label, color in (
            ("Możliwe", "maybe"), ("Возможно", "maybe"), ("Udowodnione", "ok"), ("Доказано", "ok"), ("Prouvé", "ok"), ("Prouvé faux", "no"), ("Не доказано", "no"), ("Prawdopodobne", "ok"), ("Obalone", "no"),
            ("Potwierdzone", "ok"), ("Возможно, брат", "ok"), ("Доказано?", "maybe"), ("Możliwe", "tag"))))

    def test_speed_of_the_new_patterns(self) -> None:
        """Q1188 Q1477 Q1480 Q1494 Q1498 Q1500"""
        start = time.process_time()
        for part in ("/Users/", "/home/a ", "Sources: 1, ", "Sources:  ", "not yet ", "☎ 1", "C:\\Users\\", "Signal ", "1950-", "a"):
            text = part * (60_000 // len(part))
            self.check(f'{HEAD}<p>{text}</p><span class="tag ok">{text}</span><span class="person-years">{text}</span><table><tr id="relationship-a"><td>{text}</td></tr></table>')
        self.assertLess(time.process_time() - start, 60)
        for part in ("//dropbox.com/", "//drive.google.com/open?", "//disk.yandex.", "//drive.google.com/a/"):
            build_pdf.SHARE_LINK_RE.search(part * 1000)


class TestDownloadsRound15(Folder):
    def inspect(self, name: str, data: bytes) -> dict:
        path = self.root / name
        path.write_bytes(data)
        return hash_artifact.inspect_file(path)

    def test_rename_onto_an_existing_file(self) -> None:
        """Q1483"""
        plain = "The content can be fine. Rename the file to act 12.jpg and update its path in the register."
        self.assertEqual(self.inspect("act 12.png", JPEG)["advice"], plain)
        self.inspect("act 12.jpg", JPEG + b"x")
        advice = self.inspect("act 12.png", JPEG)["advice"]
        self.assertIn("act 12.jpg exists already", advice)
        self.assertIn("act 12-2.jpg", advice)
        self.assertNotIn("Rename the file to act 12.jpg", advice)
        self.inspect("act 12-2.jpg", JPEG)
        self.assertIn("act 12-3.jpg", self.inspect("act 12.png", JPEG)["advice"])
        cut = self.inspect("act 12.png", JPEG[:-2])["advice"]
        self.assertIn("act 12.jpg exists already", cut)
        self.assertIn("download it again", cut)

    def test_recordings_and_tables_without_content(self) -> None:
        """Q1484"""
        for name in ("a.mp3", "a.mp4", "a.csv", "a.ged", "a.wav", "a.txt", "a"):
            with self.subTest(name=name):
                result = self.inspect(name, bytes(500))
                self.assertTrue(result["warning"])
                self.assertIn("The file holds only zero bytes", result["advice"])
        for name, data in (("b.mp3", b'{"error":"access denied"}'), ("b.mp4", b"Not found"), ("b.m4a", b'<?xml version="1.0"?><Error>x</Error>')):
            with self.subTest(name=name):
                result = self.inspect(name, data)
                self.assertTrue(result["warning"])
                self.assertIn("The file holds text or JSON", result["advice"])
                self.assertNotIn("denied", str(result))
        for name, data in (("c.mp3", b"ID3\x04\0\0\0\0\0\x0a" + bytes(500)), ("d.mp3", b"\xff\xfb\x90\x64" + bytes(500)), ("c.csv", b"name\nAda\n"), ("c.ged", b"0 HEAD\n0 TRLR\n"), ("c.csv", "имя".encode("utf-16")),
                           ("c.json", b"{}"), ("c.ogg", b"OggS\0\x02" + bytes(50)), ("c.amr", b"#!AMR\n\x3c\x91"), ("d.amr", b"#!AMR\n" + (b"$" + b" " * 19) * 10), ("c.mp4", b"\0\0\0\x10ftypisom\0\0\0\0")):
            with self.subTest(name=name):
                self.assertIsNone(self.inspect(name, data)["warning"])
        self.assertEqual(self.inspect("e.csv", b"")["warning"], "file is empty (0 bytes)")


class TestImportRound15(Case):
    def load(self, *args, **data) -> dict:
        data = {"source": "manual", "source_or_domain": "Mill Archive", "query": "Ada", "items": [], **data}
        self.export = self.case.parent / "export.json"
        self.export.write_text(json.dumps({k: v for k, v in data.items() if v is not None}, ensure_ascii=False), encoding="utf-8")
        return leads.register(self.case, self.export, "Find Ada", *args)

    def refuses(self, call, *parts: str) -> str:
        with self.assertRaises(leads.RegisterError) as stop:
            call()
        for part in parts:
            self.assertIn(part, str(stop.exception))
        return str(stop.exception)

    def test_written_totals(self) -> None:
        """Q1486"""
        one = [{"id": "1", "source_title": "Act 1"}]
        for value, number in (("1,234", 1234), ("1 234", 1234), ("1.234", 1234), ("1\u202f234", 1234), ("312 results", 312), ("1,234 hits", 1234), ("12 345 678", 12345678), ("312 wyników", 312), ("312 Treffer", 312)):
            with self.subTest(value=value):
                notes = self.load(items=one, coverage={"complete": True, "total_results": value})["notes"]
                self.assertEqual(notes, self.load(items=one, coverage={"complete": True, "total_results": number})["notes"])
                self.assertIn(f"total_results is {number} and the file holds 1 item.", notes[0])
        for value in ("1-3", "1–3", "pages 1-3", "3 pages", "3", "3    ", " 3 "):
            with self.subTest(value=value):
                self.refuses(lambda: self.load(items=one, coverage={"complete": True, "pages_read": value, "pages_total": 10}), "pages_read is 3 and pages_total is 10")
        for extra in ({"total_results": "about 300"}, {"total_results": "300+"}, {"total_results": "1-3"}, {"total_results": "10 of 300"}, {"total_results": "1,23"}, {"total_results": "1879-1882"},
                      {"total_results": "1 result"}, {"pages_read": "4-6", "pages_total": 10}, {"pages_read": "1-10", "pages_total": "10 pages"}, {"pages_read": "1-3, 5-10", "pages_total": 10},
                      {"pages_read": "1,234", "pages_total": 2000}, {"total_results": "1,234", "results_read": "1,234"}, {"total_results": 340, "results_read": "1-340"}):
            with self.subTest(extra=extra):
                self.assertEqual(self.load(items=one, coverage={"complete": True, **extra})["notes"], [])

    def test_name_instead_of_a_person_id(self) -> None:
        """Q1488"""
        self.write("person-register.csv", {"person_id": "P-0001", "preferred_label": "Ada Mill", "names_as_written": "Ada Młyn; Адa Mill"}, {"person_id": "P-0002", "names_as_written": "Jan Mill"},
                   {"person_id": "P-0003", "preferred_label": "Jan Mill"}, {"person_id": "P-0010"})
        for value in ("Ada Mill", "ada  mill", "Mill, Ada", "Mill Ada", "Ada Młyn"):
            with self.subTest(value=value):
                self.refuses(lambda: self.load([value]), f"P-0001 is {value}", "Nothing was imported.")
        for value in ("p-0001", "P0001", "P-1"):
            with self.subTest(value=value):
                self.assertNotIn("Mill", self.refuses(lambda: self.load([value]), f"{value} looks like P-0001"))
        self.refuses(lambda: self.load(["Jan Mill"]), "P-0002 is Jan Mill. P-0003 is Jan Mill.")
        self.refuses(lambda: self.load(["P-0002, Ada Mill"]), "P-0001 is Ada Mill")
        for value in ("Eva Mill", "Ada", "P-0009", "P-00010x", "Mill"):
            with self.subTest(value=value):
                self.assertEqual(self.refuses(lambda: self.load([value])), f"person-register.csv has no person {value}. Correct the ID, or add the person first. Nothing was imported.")
        self.assertEqual(self.load(["P-0001"])["notes"], [])
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            self.assertEqual(leads.main(["--case-dir", str(self.case), "--input", str(self.export), "--research-goal", "x", "--person", "Ada Mill"]), 1)
        self.assertIn("P-0001 is Ada Mill", err.getvalue())

    def test_familysearch_id_and_link(self) -> None:
        """Q1491"""
        site = "https://www.familysearch.org/ark:/61903/"

        def find(rid, url: str = "", ark: str = "", pid: str = "p1", **more) -> list[str]:
            person = {"principal": True, "names": ["Ada Mill"], **({"ark": ark} if ark else {})}
            record = {**({"browser_url": url} if url else {}), "persons": {pid: person}, **more}
            return self.load(source="familysearch", source_or_domain=None, items=None, coverage={"complete": True}, candidates=[{"rid": rid, "record": record}])["notes"]

        notes = find("FICT-0002", site + "1:1:FICT-0001")
        self.assertEqual(len(notes), 1)
        self.assertIn("FICT-0002 has a link to FICT-0001", notes[0])
        self.assertEqual(len(find("FICT-0002", site + "1%3A1%3AFICT-0001?lang=en", ark="1:1:FICT-0003")), 1)
        for args in (("FICT-0001", site + "1:1:FICT-0001"), ("FICT-0001", site + "1:1:FICT-0001?lang=en"), ("fict-0001", site + "1:1:FICT-0001/"), ("FICT-0002", site + "3:1:FICT-0001"), ("FICT-0002",),
                     ("FICT-0002", site + "1:1:FICT-0001", "FICT-0001"), ("FICT-0002", site + "1:1:FICT-0001", site + "1:1:FICT-0001?x=1"), ("FICT-0002", site + "1:1:FICT-0001", "", "FICT-0001"),
                     ("1:1:FICT-0001", site + "1:1:FICT-0001"), (12, site + "1:1:FICT-0001"), ("FICT-0002", "https://www.familysearch.org/search/record/results?q=1")):
            with self.subTest(args=args):
                self.assertEqual(find(*args), [])
        self.assertEqual(find("FICT-0002", site + "1:1:FICT-0001", identifier_kind="local-browser-observation"), [])


if __name__ == "__main__":
    unittest.main()
