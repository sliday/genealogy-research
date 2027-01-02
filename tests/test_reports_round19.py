"""Offline checks for the report templates: print words, grades in plain words, and photos on a phone. All data is fictional."""
from __future__ import annotations

import re
import time
from html.parser import HTMLParser
from unittest import mock

from scripts import build_pdf, evidence_audit
from tests.test_evidence_round8 import Case
from tests.test_files_round8 import ROOT, SOURCES, TEMPLATE, Folder

MARKDOWN = (ROOT / "assets/final-report.template.md").read_text(encoding="utf-8")
GRADES = {"Proven": "ok", "Probable": "ok", "Possible": "maybe", "Unresolved": "no", "Disproven": "no"}
AUTHOR_WORDS = ("GPS", "correlated", "independent chains", "discriminator", "hypothesis", "Cite ", "grade each")


class Words(HTMLParser):
    """Collect the visible text, once for the screen and once without the parts that print hides."""

    def __init__(self) -> None:
        super().__init__()
        self.stack, self.screen, self.paper = [], "", ""

    def handle_starttag(self, tag, attrs) -> None:
        if tag not in ("meta", "br", "img"):
            self.stack.append({"screen-only", "tree-link", "report-nav", "skip-link"} & set((dict(attrs).get("class") or "").split()) != set())

    def handle_endtag(self, tag) -> None:
        self.stack.pop()

    def handle_data(self, data) -> None:
        self.screen += data
        self.paper += "" if any(self.stack) else data


def page() -> str:
    """Give the body of the template with its prompts filled in."""
    body = re.sub(r"<!--.*?-->", "", TEMPLATE[TEMPLATE.index("<body>"):], flags=re.S)
    return re.sub(r"<(?=[A-Z0-9])[^<>]+>", "Ada Mill", body)


def style(media: str) -> str:
    start = TEMPLATE.index(f"@media{media}")
    return TEMPLATE[start:TEMPLATE.index("\n}", start)]


class TestHtmlReport(Folder):
    def test_screen_words_are_not_printed(self) -> None:
        """Q1814"""
        words = Words()
        words.feed(page())
        for text in ("Back to top", "Select a relative to check the evidence"):
            self.assertIn(text, words.screen)
            self.assertNotIn(text, words.paper)
        self.assertIn("A double line marks a marriage.", words.paper)
        self.assertRegex(words.paper.strip(), r"Ada Mill\Z")  # The case title in the footer.
        self.assertRegex(style(" print"), r"\.screen-only[^{}]*\{ display:none; \}")
        self.assertIn(".tree-caption span:not(.screen-only) { display:block;", TEMPLATE)

    def test_grades_in_plain_words(self) -> None:
        """Q1815"""
        guide = re.search(r'<aside class="evidence-guide".*?</aside>', TEMPLATE, re.S)[0]
        for word in AUTHOR_WORDS:
            self.assertNotIn(word, guide)
        self.assertEqual(dict((grade, color) for color, grade in re.findall(r'<span class="tag (\w+)">(\w+)</span> [A-Z]', guide)), GRADES)
        self.assertIn("Family testimony", guide)
        self.assertIn("grade each claim separately", TEMPLATE.split("-->")[0])
        self.assertEqual(self.check('<!doctype html><html><head><meta charset="utf-8"><title>Mill</title></head>\n<body>' + guide), (0, ""))

    def test_photos_fill_a_phone(self) -> None:
        """Q1819"""
        self.assertIn(".photos figure { width:100% !important; }", style("(max-width:600px)"))
        self.assertEqual(TEMPLATE.count(".photos figure { width"), 1)
        self.assertIn('<figure style="width:45%">', TEMPLATE)


class TestMarkdownReport(Case):
    def test_list_of_the_grades(self) -> None:
        """Q1820"""
        summary = MARKDOWN[MARKDOWN.index("## 1."):MARKDOWN.index("## 2.")]
        self.assertEqual(re.findall(r"(?m)^- \*\*(\w+):\*\* [A-Z]", summary), list(GRADES))
        for word in AUTHOR_WORDS:
            self.assertNotIn(word, summary)
        guide = re.search(r"### How sure.*?(?=\n## )", MARKDOWN, re.S)[0]
        self.assertNotRegex(guide, r"[\[\]]")

        def audit(text: str) -> tuple:
            return evidence_audit.audit_markdown_report(text, {"C-": {"C-1", "C-2"}}, {"C-1": "Possible", "C-2": "Disproven"})

        for text in ("## Summary\n\nAda was born in 1879 [C-1: Possible].\n\n{}\n\n## Question\n\nJan was her father [C-2: Disproven].\n",
                     "## Summary\n\n**Status:** Possible\n\n{}\n\n## C-1 birth\n\n**Status:** Possible\n",
                     "## C-1 birth\n\n{}\n\n**Status:** Possible\n", "## Summary\n\nAda was born in 1879 [C-1: Proven].\n\n{}\n"):
            with self.subTest(text=text):
                self.assertEqual(audit(text.format(guide)), audit(text.format("\n" * guide.count("\n"))))

    def test_both_templates_say_the_same(self) -> None:
        """Q1815, Q1820"""
        html = dict(re.findall(r'<span class="tag \w+">(\w+)</span> ([A-Z][^<]+)</div>', TEMPLATE))
        self.assertEqual(html, dict(re.findall(r"(?m)^- \*\*(\w+):\*\* (.+)$", MARKDOWN)))
        self.assertEqual(list(html), list(GRADES))


class TestRanges(Folder):
    def test_range_of_citations(self) -> None:
        """Q988"""
        for text in ("See acts [5\u20137]", "See acts [5-7]", "Born 1879 [1, 5 \u2013 7].", "\u0420\u043e\u0434\u0438\u043b\u0441\u044f [2\u20137]", "Fact [2\u20137, f. 3]"):
            with self.subTest(text=text):
                code, err = self.check(f"<p>Ada\n{text}</p>{SOURCES}")
                self.assertEqual((code, len(err.splitlines())), (0, 1))
                self.assertEqual(err, self.check(f"<p>Ada\nFact [7]</p>{SOURCES}")[1])
        self.quiet(*(f"<p>{text}</p>{SOURCES}" for text in (
            "lines [4-6]", "leaves [12-14]", "strony [5-7]", "column [4-5]", "children [4-5]", "House [10-12]", "1879 [10-12]", "1879, [10-12]", "Taufen 1870-1875 [70-75]", "k. 12 [13-14]",
            "\u0441\u0442\u0440\u043e\u043a\u0438 [4-6]", "Kinder [4-5]", "about [20\u201330] people")))
        self.assertEqual(re.findall(r"review \[(\d+)\]", self.check(f"<p>Fact [5\u20137] and [2, 8\u20139]</p>{SOURCES}")[1]), ["7", "9"])
        self.quiet(*(f"<p>{text}</p>{SOURCES}" for text in (
            "Born 1879 [1\u20132]", "[1890\u20131895]", "[1\u20133]", "wiek [20\u201330] lat", "pp. [5\u20137]", "\u043b. [12\u201314]", "S. [12-14]", "[5\u20137] Jahre alt",
            "\u0432\u043e\u0437\u0440\u0430\u0441\u0442 [20-30] \u043b\u0435\u0442", "[12-05]", "[05-12]", "1879-[05-12]", "[5\u20137\u20139]", "[5\u2013]")))
        start = time.process_time()
        for unit in ("[5\u20137, ", "5 \u2013 ", "[5" + " " * 50, "[1,2-3"):
            build_pdf.PLAIN_CITATION_RE.findall(unit * 20_000)
        self.assertLess(time.process_time() - start, 3)

    def test_letter_paper_is_named(self) -> None:
        """Q1818"""
        self.assertRegex(TEMPLATE, r"/\*[^*]*United States or Canada[^*]*size:Letter[^*]*\*/\n@page \{ size:A4;")


PRIVATE = ("+48 600 700 800", "eva.mill@example.org", "AB123456", "/Users/eva", "SECRETKEY")
REPORT = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Mill</title><style>p > b { color:red }</style></head><body>
<!-- ask Eva at eva.mill@example.org -->
<p title="tel. +48 600 700 800">Jan Mill &amp; son (1871&ndash;1934), act 210.<br/>Told by Eva, tel. +48 600 700 800, eva.mill&#64;example.org, passport no. AB123456.</p>
<p><a href="mailto:eva.mill@example.org">Write</a> <a href="https://archive.example.org/r?token=SECRETKEY1234567890">Act</a>
<a href="https://archive.example.org/act/210?a=1&amp;b=2">Act 210</a> File /Users/eva/scan.jpg</p></body></html>
"""


class TestFamilyCopy(Folder):
    def copy(self, body: str = REPORT, *more: str) -> tuple[int, str, str]:
        self.html.write_text(body, encoding="utf-8")
        result = self.run_tool(build_pdf, "--html", self.html, "--family-copy", *more)
        self.assertEqual(self.html.read_text(encoding="utf-8"), body)
        return result

    def test_masked_copy_beside_the_original(self) -> None:
        """Q024"""
        code, out, err = self.copy()
        self.assertEqual(code, 0, err)
        made = self.root / "report-family.html"
        text = made.read_text(encoding="utf-8")
        for value in PRIVATE:
            self.assertNotIn(value, text + out + err)
        for kept in ("Jan Mill &amp; son (1871\u20131934), act 210.<br/>", "p > b { color:red }", '<a href="https://archive.example.org/act/210?a=1&amp;b=2">Act 210</a>', "<!doctype html>"):
            self.assertIn(kept, text)
        self.assertNotIn("</br>", text)
        self.assertIn(str(made), out)
        self.assertIn("Hidden: 7 private details and 1 comment", out)
        self.assertIn("Still to review: 0 notes", out)
        self.assertIn("names", out)
        before = made.read_bytes()
        code, _, err = self.copy()
        self.assertEqual((code, made.read_bytes()), (2, before))
        self.assertIn("exists", err)

    def test_what_is_left_is_counted(self) -> None:
        """Q024"""
        code, out, err = self.copy(REPORT.replace("Told by", "Eva Mill, born 3 May 1990. Tel. <b>600 700 800</b>. Told by"))
        self.assertEqual(code, 0)
        self.assertEqual(len(re.findall("^Note: ", err, re.M)), 3, err)
        self.assertIn("Still to review: 3 notes", out)

    def test_bad_report_gives_no_copy(self) -> None:
        """Q024"""
        self.assertEqual(self.copy("<p>Ada <Full Name></p>")[0], 1)
        self.assertEqual(self.copy(REPORT + "<!-- open")[0], 1)
        with self.assertRaises(SystemExit):
            self.copy(REPORT, "--out", str(self.root / "r.pdf"))
        self.assertEqual([f.name for f in self.root.iterdir()], ["report.html"])
        self.assertEqual(self.check(REPORT)[0], 0)
        self.assertFalse((self.root / "report-family.html").exists())

    def test_american_phone_numbers(self) -> None:
        """Q024"""
        page = REPORT.partition("<p title")[0] + "<p>Eva NUMBER</p></body></html>"
        for number in ("(555) 123-4567", "(555)123-4567", "(555) 123 4567", "555-123-4567", "555.123.4567", "1-555-123-4567", "+1 (555) 123-4567", "IL 555-123-4567", "S. 555-123-4567.", "cell:555-123-4567", "Call (555) 123-4567", "act 7</p><p>555-123-4567"):
            with self.subTest(number=number):
                body = page.replace("NUMBER", number)
                self.assertRegex(self.check(body)[1], r"phone number or phone link on line \d")
                self.assertEqual(self.copy(body)[0], 0)
                text = (self.root / "report-family.html").read_text(encoding="utf-8")
                self.assertNotRegex(text, r"555|4567")
                self.assertIn("Eva ", text)
                (self.root / "report-family.html").unlink()
        for body in ("+48 600 <span>100 200</span>", "t<b>om</b>@example.com", "(555) <b>123-4567</b>"):
            with self.subTest(split=body):
                code, out, err = self.copy(page.replace("NUMBER", body))
                self.assertRegex(err, r"(?m)^Note: review the email address.* phone link on line \d")
                self.assertIn("Still to review: 1 note.", out)
                (self.root / "report-family.html").unlink()

    def test_record_numbers_stay(self) -> None:
        """Q024"""
        lines = ("film 555-123-4567", "<b>Film</b> 555.123.4567", "microfilm no. 555-123-4567 and 555-123-4568", "RG 555-123-4567", "call no. 555-123-4567", "act 210-123-4567", "sygn. 555-123-4567", "\u0434\u0435\u043b\u043e 555-123-4567",
                 "<table><tr><th>Film</th>\n<td>555-123-4567</td></tr></table>", "film 004123456", "film 1,234,567", "1871-1934", "pp. 555-567", "(1871) 123-4567", "act 210 (1871), 123-456", "555-123-4567-8", "555-123-4567.jpg", "A555-123-4567", "ISBN 978-3-16-148410-0", "1871.12.03",
                 "https://example.org/555-123-4567", "https://example.org/a?id=555-123-4567", "ark:/61903/1:1:555-123-4567", "123-456-7890")
        body = REPORT.partition("<!-- ask")[0] + "".join(f"<div>{line}</div>" for line in lines) + "</body></html>"
        code, out, err = self.copy(body)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Hidden: 0 private details", out)
        self.assertEqual(re.sub(r'<meta name="family-copy"[^>]*>', "", (self.root / "report-family.html").read_text(encoding="utf-8")).strip(), body)

    def family(self, *lines: str, head: str = "") -> tuple[list[str], str]:
        """Give the lines of the copy, and the notes."""
        (self.root / "report-family.html").unlink(missing_ok=True)
        code, _, err = self.copy(f"<!doctype html><html><head><meta charset='utf-8'><title>M</title>{head}</head><body>\n" + "\n".join(lines) + "\n</body></html>")
        self.assertEqual(code, 0, err)
        return (self.root / "report-family.html").read_text(encoding="utf-8").split("\n")[1:-1], err

    def test_a_kept_style_does_not_count_as_hidden(self) -> None:
        """Q024: two details in a style that stays left one in the count of hidden ones."""
        css = "<style>.a::after{content:'eva.mill@example.org or eva.two@example.org'}</style>"
        code, out, err = self.copy(f"<!doctype html><html><head><meta charset='utf-8'><title>M</title>{css}</head><body>\n<p>Tel. 601 234 567</p>\n</body></html>")
        self.assertEqual(code, 0, err)
        self.assertRegex(out, r"(?<!\d)1 (?:private )?detail")

    def test_lists_of_numbers_go_whole(self) -> None:
        """Q024, a mask must not silence the note about the next number"""
        for text in ("Tel. 601 234 567, 602 345 678", "Phone: 555 123 4567, 555 987 6543", "PESEL 85010112345, 86010112345", "Passport AB1234567 and AB7654321", "Phone: 601 234 567 / 602 345 678",
                     "Tel. 601 234 567 (home), 602 345 678 or 603 456 789", "\u0442\u0435\u043b. 601 234 567 \u0438 602 345 678"):
            with self.subTest(text=text):
                lines, err = self.family(f"<p>{text}</p>")
                self.assertNotRegex(re.sub("<.*?>", "", lines[0]), "[0-9]")
                self.assertEqual(err, "")

    def test_what_stays_beside_a_mask_gets_a_note(self) -> None:
        """Q024"""
        for text in ("Tel. 601 234 567, work <b>602 345 678</b>", "Tel. 601 234 567 bei Eva 602345678", "<b>602 345 678</b>, tel. 601 234 567", "/Users/eva/a b c d e f g/tree/x"):
            with self.subTest(text=text):
                self.assertRegex(self.family("<p>a</p>", f"<p>{text}</p>")[1], r"review the copy on line 3: ")
        for text in ("Tel. 601 234 567, act 210, 1871-1934, 12.03.1912", "Tel. 601 234 567, film 004123456", "eva@example.org, https://example.org/film/004123456"):
            with self.subTest(quiet=text):
                self.assertEqual(self.family(f"<p>{text}</p>")[1], "")

    def test_detail_cut_by_a_tag_or_a_line_end(self) -> None:
        """Q024"""
        for text in ("PESEL 855448<b>53944</b>", "Tel. 020 273<b>7 5825</b>", "/Users/eva/My tree/<b>eva1 list.pdf</b>", "eva6972<b>3@example.org</b>", "eva@exa.mill<b>town.example.org</b>", "/Users/eva/My<br>tree/list.pdf",
                     "C:\\Users\\Eva\nMill\\list.pdf", "Tel. 601 234 5<br>67", "Eva [number]:/home/eva/a.ged", '<b title="Tel. 601 234 567">a</b>:/home/eva/a.ged', '<b title="eva [at] example.org">a</b>', '<b title="020 7946 0018">a</b>'):
            with self.subTest(text=text):
                self.assertRegex(self.family("<p>a</p>", f"<p>{text}</p>")[1], r"on line [34]: ")
        for text in ("Tel. <b>601 234 567</b>, 1879", "Tel. 601 234 567<br>1879 census", "<b>eva@example.org</b> wrote", "/Users/eva/a.ged</p>\n<p>Then", "<td>Tel. 601 234 567</td><td>12</td>"):
            with self.subTest(quiet=text):
                self.assertNotIn("review the copy", self.family(f"<p>{text}</p>")[1])

    def test_masked_number_keeps_its_line_ends(self) -> None:
        """Q024"""
        lines, err = self.family("<p>Tel. 601", "234", "567,", "602 345 678</p>", "<p>Tel. <b>601 234 567</b></p>")
        self.assertNotRegex("".join(lines[:4]), "[0-9]")
        self.assertEqual(lines[4], "<p>Tel. <b>601 234 567</b></p>")
        self.assertRegex(err, "phone link on line 6: ")

    def test_counts_and_record_numbers_beside_a_phone(self) -> None:
        """Q024"""
        self.assertEqual(self.family("<p>Tel. 601 234 567 and 1234567 acts</p>")[0], ["<p>[number] and 1234567 acts</p>"])
        self.assertEqual(self.family("<p>Tel. 601 234 567 and 6023456 or 6034567</p>")[0], ["<p>[number] and [number] or [number]</p>"])
        lines = [f"<p>{word}</p>" for word in ("Bundle 555 234 5678", "Teka 234 567 8901", "section 234-567-8901", "MS 234-567-8901", "karta 234-567-8901", "draft card 234-567-8901")]
        self.assertEqual(self.family(*lines), (lines, ""))
        self.assertEqual(self.family("<p>Ms 234-567-8901</p>", "<p>Card 234-567-8901</p>")[0], ["<p>Ms [number]</p>", "<p>Card [number]</p>"])
        self.assertEqual(self.family("<p>Contact: eva@example.org</p>", "<p>OCLC 123456789</p>")[1], "")

    def test_paths_with_spaces(self) -> None:
        """Q024"""
        lines, err = self.family("<p>C:\\Users\\Eva Mill\\Documents\\a.txt and /Users/eva/My Tree/Eva Mill tel.txt.</p>")
        self.assertEqual((lines, err), (["<p>[path] and [path].</p>"], ""))

    def test_links_attributes_and_styles(self) -> None:
        """Q024"""
        for address in ("https://wa.me/48601234567", "https://example.org/?email=eva@example.org", "https://example.org/12?tel=601234567", "https://example.org/?q=eva%40example.org"):
            with self.subTest(address=address):
                self.assertEqual(self.family(f'<p id="eva"><a href="{address}">Act</a></p>')[0], ['<p id="eva"><span>Act</span></p>'])
        lines, err = self.family('<p data-phone="601234567" style="color:red/* eva@example.org */">a</p>', "<!-- one", "two --><p>b</p>", '<p id="eva@example.org">c</p>', '<p class="tel-601234567">d</p>',
                                 head="<style>/* tel. 601 234 567 */ p { color:red }</style>")
        self.assertEqual((lines[0], lines[3:5]), ('<p style="color:red">a</p>', ['<p id="eva@example.org">c</p>', '<p class="tel-601234567">d</p>']))
        self.assertNotIn("601 234", (self.root / "report-family.html").read_text(encoding="utf-8"))
        self.assertRegex(err, r"review the copy on lines 5, 6: ")
        self.assertRegex(self.family("<p>a</p>", head='<style>p::after { content:"eva@example.org" }</style>')[1], r"review the copy on line 1: ")
        self.assertEqual(self.family("<p data-n='1'>a</p>", head="<style>p::after { content:attr(data-n) }</style>")[0], ["<p data-n='1'>a</p>"])

    def test_usual_forms_give_a_note(self) -> None:
        """Q024"""
        for text in ("8 (916) 123-45-67", "8-916-123-45-67", "07700 900123", "020 7946 0018", "06 12 34 56 78", "(22) 123 45 67", "555 123-4567", "555/123-4567", "555 123 4567", "Call me at 555 234 4567.", "eva[at]example.org", "eva (at) example.org"):
            with self.subTest(text=text):
                for err in (self.check(f"<html><p>{text}</p></html>")[1], self.family(f"<p>{text}</p>")[1]):
                    self.assertRegex(err, r"review the email address.* on line \d")
        self.quiet(*(f"<html><p>{text}</p></html>" for text in (
            "film 555 234 4567", "Film no. 555 234 4567", "population 250 234 1890", "film 004 567 890", "4 555 234 4567", "1234 567 890", "call number 929 234 4567", "1 234 567", "12 34 56", "at (at the mill) example.org", "met @ the mill")))

    def test_more_record_words_and_web_addresses(self) -> None:
        """Q024"""
        lines = [f"<p>{text}</p>" for text in (*(f"{word} 555-123-4567" for word in (
            "Accession no.", "Box", "Barcode", "Petition", "Digital folder", "Lot", "Mikrofilm", "Dossier", "Catalogue number", "Serial number", "Declaration", "Ship manifest line")),
            "https://archive.example.org/mobile/123456789", "See https://example.org/tel/601234567 and")]
        self.assertEqual(self.family(*lines), (lines, ""))
        self.assertIn("[number]", self.family("<p>He read the book. 555-123-4567</p>")[0][0])

    def test_refusals_and_last_message(self) -> None:
        """Q024"""
        with self.assertRaises(SystemExit):
            self.copy(REPORT, "--check-only")
        self.assertFalse((self.root / "report-family.html").exists())
        with mock.patch.object(build_pdf.Path, "open", side_effect=PermissionError(13, "Permission denied")):
            with mock.patch.object(build_pdf.Path, "read_text", return_value="<p>a</p>"):
                code, out, err = self.run_tool_quietly()
        self.assertEqual((code, out), (2, ""))
        self.assertRegex(err, r"^Error: cannot write the family copy .*Permission denied")
        self.assertRegex(self.copy()[1], "read all of it for phone numbers, home addresses")

    def run_tool_quietly(self) -> tuple[int, str, str]:
        class Tool:
            main = staticmethod(lambda argv: build_pdf.family_copy(self.html))
        return self.run_tool(Tool)

    def test_long_texts_stay_fast(self) -> None:
        """Q024"""
        for unit in ("555-123-4567 ", "(555) ", "film ", "1 ", "/Users/a b c d/", "C:\\Users\\a ", " a", "tel 601 234 567, ", "[path] ", "eva [at] ", "x ( ", "601 234 567<b>8</b> ", "eva<b>", "/Users/eva/a<br>", "tel. 601 234 567\n"):
            text, start = unit * (60_000 // len(unit)), time.process_time()
            build_pdf.FamilyCopy(f"<p>{text}</p>")
            build_pdf.find_phones(text)
            self.assertLess(time.process_time() - start, 4, unit)
