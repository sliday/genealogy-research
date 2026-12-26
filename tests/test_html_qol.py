"""Offline checks for report links and relationship labels."""
from __future__ import annotations

import io
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_pdf  # noqa: E402


def problems(source: str) -> list[str]:
    return build_pdf.inspect_html(source, Path("report.html"))[0]


class TestReportLinks(unittest.TestCase):
    def test_title_and_accessible_references(self) -> None:
        self.assertTrue(problems("<title><Full Name> · <Short Research Summary></title>"))
        self.assertEqual(problems('<title>Rodzina Łucji</title><p aria-labelledby="a b" '
                                  'aria-describedby="b"></p><b id="a">One</b><i id="b">Two</i>'), [])
        self.assertEqual(problems('<a name="a"></a>\n<section aria-labelledby="a b" '
                                  'aria-describedby="c"><h3 id="b">Birth</h3></section>'), [
            "missing aria-labelledby target #a on line 2",
            "missing aria-describedby target #c on line 2",
        ])

    def test_fragment_targets(self) -> None:
        self.assertEqual(problems("""
            <a href="#%C5%81%C3%B3d%C5%BA">Place</a><section id="Łódź"></section>
            <a name="legacy"></a><area href="#legacy">
            <a href="#"></a><a href="#TOP"></a><a href="#:~:text=Birth"></a>
            <a href="#act&amp;folio"></a><p id="act&amp;folio"></p>
            <a href="other.html#notes"></a><a href="https://example.org/#source"></a>
        """), [])

    def test_missing_and_duplicate_targets(self) -> None:
        errors = problems(
            '<p id="source"></p>\n<a href="#Source">[1]</a>\n'
            '<p id="source"></p><area href="#lost">'
        )
        self.assertIn("duplicate id #source on lines 1 and 3", errors)
        self.assertIn("broken internal link #Source on line 2", errors)
        self.assertIn("broken internal link #lost on line 3", errors)

    def test_broken_link_stops_check_and_export_before_browser(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.html"
            path.write_text('<a href="#source-7">[7]</a>', encoding="utf-8")
            with patch.object(build_pdf, "find_chrome") as chrome:
                for flags in (["--check-only"], []):
                    with redirect_stderr(io.StringIO()) as stderr:
                        self.assertEqual(build_pdf.main(["--html", str(path), *flags]), 1)
                    self.assertIn("#source-7", stderr.getvalue())
                chrome.assert_not_called()


class TestReportStatus(unittest.TestCase):
    def test_summary_needs_an_evidence_row_with_one_grade(self) -> None:
        summary = '<a class="tag" href="#relationship-1">Possible</a>'
        card = '<a class="person-card" href="#relationship-1"><span class="person-status">Possible</span></a>'
        row = '<table><tr id="relationship-1"><td>{}</td></tr></table>'
        tag = '<span class="tag">Possible</span>'
        self.assertEqual(problems(summary + card + row.format(tag)), [])
        self.assertEqual(problems(card + row.format("Letter")), [])
        self.assertEqual(problems(summary + row.format("Letter")), [
            "missing evidence grade for summary target #relationship-1",
        ])
        self.assertEqual(problems(summary + '<p id="relationship-1">Possible</p>'), [
            "summary target #relationship-1 is not an evidence row",
        ])
        self.assertEqual(problems(summary + card + row.format(tag + tag)), [
            "multiple evidence grades for #relationship-1",
        ])

    def test_empty_status_inside_nested_formatting(self) -> None:
        link = '<a class="tag" href="#relationship-a">Probable</a>'
        row = '<table><tr id="relationship-a"><td><span class="tag">Probable</span></td></tr></table>'
        card = '<a class="person-card" href="#relationship-a"><span class="person-status">Probable</span></a>'
        for item in (link, row, card):
            with self.subTest(item=item):
                source = (link + card + row).replace(item, item.replace("Probable", "<em>&nbsp;</em>"))
                self.assertEqual(problems(source), ["empty grade for #relationship-a on line 1"])

    def test_citation_numbers_follow_the_target_even_when_encoded(self) -> None:
        entry = '<li id="source-1">Act 2</li>'
        ref = '<a href="#source-%31"><sup>[2]</sup></a>'
        self.assertEqual(problems(ref + entry), ["citation [2] links to #source-1 on line 1"])
        for label in ("[1]", "Act [2]", "2"):
            self.assertEqual(problems(entry + ref.replace("[2]", label)), [])
        self.assertEqual(problems('<a href="other.html#source-1">[2]</a>'), [])

    def test_explicit_summary_grade_references_only_its_own_relationship(self) -> None:
        source = """
            <p class="subtitle">An aunt? <a class="tag maybe" href="#relationship-2"><em>Possible</em></a></p>
            <a class="person-card" href="#relationship-2"><span class="person-status">Possible</span></a>
            <a href="#relationship-1">More evidence</a>
            <table>
              <tr id="relationship-1"><td><span class="tag">Unresolved</span></td></tr>
              <tr id="relationship-2"><td><span class="tag">Possible</span></td></tr>
            </table>
        """
        self.assertEqual(problems(source), [])
        self.assertEqual(problems(source.replace("<em>Possible", "<em>Proven").replace("tag maybe", "tag ok")), [
            "status mismatch for #relationship-2: summary says 'Proven', evidence row says 'Possible'"
        ])

    def test_parent_scenarios_from_e2e_report(self) -> None:
        template = (ROOT / "assets/report.template.html").read_text(encoding="utf-8")
        cards = re.findall(r'<a class="person-card" href="#relationship-parent-[12]">.*?</a>', template, re.S)
        rows = re.findall(r'<tr id="relationship-parent-[12]">.*?</tr>', template, re.S)
        self.assertEqual((len(cards), len(rows)), (2, 2))
        for father, mother in (("Possible", "Possible"), ("Proven", "Possible"), ("Possible", "Unresolved")):
            with self.subTest(father=father, mother=mother):
                source = (
                    cards[0].replace("<Status>", father) + cards[1].replace("<Status>", mother)
                    + "<table>" + rows[0].replace("<Status>", "Possible")
                    + rows[1].replace("<Status>", mother) + '</table><p id="source-1">Letter</p>'
                )
                errors = problems(re.sub(r"<[A-Z][^<>]*>", "Example", source))
                if father == "Proven":
                    self.assertEqual(len(errors), 1)
                    self.assertRegex(errors[0], "#relationship-parent-1.*Proven.*Possible")
                else:
                    self.assertEqual(errors, [])

    def test_translated_labels_and_nested_markup(self) -> None:
        source = """
            <table><tr id="relationship-é"><td>
              <span class="tag maybe">Témoignage familial</span>
            </td></tr></table>
            <a class="person-card extra" href="#relationship-%C3%A9">
              <span class="person-status"><span>TE&#x301;MOIGNAGE</span>&nbsp; familial</span>
            </a>
        """
        self.assertEqual(problems(source), [])
        errors = problems(source.replace("Témoignage familial", "Possible"))
        self.assertRegex(errors[0], "TÉMOIGNAGE familial.*Possible")

    def test_optional_labels_and_unrelated_tags(self) -> None:
        self.assertEqual(problems("""
            <a class="person-card" href="#relationship-1"><span class="person-status">Possible</span></a>
            <a class="person-card" href="#relationship-2">Mother</a>
            <table>
              <tr id="relationship-1"><td>Letter</td></tr>
              <tr id="relationship-2"><td><span class="tag">Proven</span></td></tr>
            </table>
            <div class="person-card subject">Subject</div>
            <span class="tag">Unresolved</span>
        """), [])
