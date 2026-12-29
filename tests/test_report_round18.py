"""Offline checks for shared AI chats, recent births, chat marks, life years, Obsidian links, tax numbers and photo names in a report."""
from __future__ import annotations

import base64
import contextlib
import io
import re
import subprocess
import sys
import time

from tests.test_files_round8 import ROOT, TEMPLATE, Folder, build_pdf
from tests.test_import_and_report_round15 import HEAD
from tests.test_report_round17 import chunk, exif, jpeg, segment, tiff

NOW = time.localtime().tm_year
RECENT = NOW - 35
BIRTH = "review the full birth date"
LIVES = "review the life years in brackets"
MARK = "review the citation mark"
NAMES = "holds names of people in the picture"
IDENTITY = "review the identity number"
XMP = b"http://ns.adobe.com/xap/1.0/\0<x:xmpmeta><rdf:RDF><rdf:Description %s>%s</rdf:Description></rdf:RDF></x:xmpmeta>"
REPORTS = {
    "en": "<h1>The Mill family</h1><p>Jan Mill (1879–1941) was born on 13 January 1879 in Millbrook. His son Adam was born on 3 May 1920 in Millbrook and died on 4 June 1980 [1].</p>"
          "<p>Olga Mill was born on 5 June 1921. She died in 1999. The register covers 1879–80 (fonds 5, pp. 14–12).</p>"
          "<ol><li id=\"source-1\">Birth act 12, 1920, State Archive, accessed 3 May 2026.</li></ol>",
    "pl": "<h1>Rodzina Młyńskich</h1><p>Jan Młyński (ur. 1879, zm. 1941) urodził się 13 stycznia 1879 r. w Testowie. Syn Adam ur. 3 maja 1920 r. w Testowie, zm. 4 czerwca 1980 r. w Łodzi.</p>"
          "<p>Olga urodziła się 5 czerwca 1921 roku. Zmarła w 1999 roku. Akt odczytano 3 maja 2026 r. [[nieczytelne]]</p>",
    "pt": "<h1>Família Moinho</h1><p>João Moinho (1879–1941) nasceu em 13 de janeiro de 1879. O filho Adão nasceu em 3 de maio de 1920 em Testes e faleceu em 1980.</p>"
          "<p>NIF: não consta. Cota PT/TT/CPF/123456789. Página consultada em 3 de maio de 2026.</p>",
    "ru": "<h1>Семья Мельник</h1><p>Иван Мельник (1879–1941) родился 13 января 1879 года. Сын Адам родился 3 мая 1920 года в Тестове и погиб в 1943 году.</p>"
          "<p>Ольга родилась 5 июня 1921 г. Она умерла в 1999 г. Дата обращения: 3 мая 2026 г.</p>",
    "de": "<h1>Familie Müller</h1><p>Jan Müller (* 1879, † 1941) wurde am 13. Januar 1879 geboren. Der Sohn Adam wurde am 3. Mai 1920 in Testdorf geboren und starb 1980 in Köln.</p>"
          "<p>Olga, geb. am 5. Juni 1921, gest. am 6. Juli 1999. Abgerufen am 3. Mai 2026.</p>",
}


def xmp(attributes: bytes = b"", body: bytes = b"") -> bytes:
    return segment(0xE1, XMP % (attributes, body))


class TestReportRound18(Folder):
    def note(self, body: str, wanted: str, lines: str, *hidden: str) -> str:
        code, err = self.check(HEAD + body.lstrip("\n"))
        found = [line for line in err.splitlines() if wanted in line]
        self.assertEqual((code, len(found)), (0, 1), f"{body}\n{err}")
        self.assertIn(lines, found[0])
        for text in hidden:
            self.assertNotIn(text, err)
        return found[0]

    def silent(self, wanted: str, *bodies: str) -> None:
        for body in bodies:
            with self.subTest(silent=body):
                code, err = self.check(HEAD + body)
                self.assertEqual(code, 0, err)
                self.assertNotIn(wanted, err)

    def test_ordinary_reports_in_five_languages_stay_quiet(self) -> None:
        for language, body in REPORTS.items():
            with self.subTest(language=language):
                self.assertEqual(self.check(HEAD + body), (0, ""))
        _, err = self.check(TEMPLATE)
        for wanted in (BIRTH, LIVES, MARK, IDENTITY, "Markdown marks", "AI chat"):
            self.assertNotIn(wanted, err)

    def test_shared_ai_chat(self) -> None:
        """Q1729"""
        for address in ("https://chatgpt.com/share/67a1b2c3-1234", "https://claude.ai/share/67a1b2c3", "https://gemini.google.com/share/0123abcd",
                        "https://notebooklm.google.com/notebook/67a1", "https://g.co/gemini/share/01ab", "https://chat.openai.com/share/67a1"):
            with self.subTest(address=address):
                self.note(f'\n<a href="{address}">notes</a>', "may hold a login or key", "A shared AI chat or notebook", "67a1", "0123abcd")
        self.silent("AI chat", *(f'<a href="{address}">x</a>' for address in (
            "https://chatgpt.com", "https://chatgpt.com/", "https://claude.ai/", "https://claude.ai/share", "https://gemini.google.com/app", "https://archive.example.org/share/12")))

    def test_recent_full_birth_date(self) -> None:
        """Q1734"""
        for text in (f"My cousin Ewa was born on 3 May {RECENT} and lives in Kraków.", f"Maria nasceu em 3 de maio de {RECENT} e mora no Porto.",
                     f"Анна родилась 3 мая {RECENT} года и живёт в Самаре.", f"Ewa wurde am 3. Mai {RECENT} in Köln geboren.", f"Ewa ur. 3.05.{RECENT} r.",
                     f"Ewa (born May 3, {RECENT}).", f"Ewa, b. {RECENT}-05-03", f"On 3 May {RECENT} Ewa Mill was born.", f"Ewa urodziła się w Łodzi 3 V {RECENT} r.",
                     f"Ewa was <b>born</b> on<br>3 May {RECENT}.", f"Анна народилася 3 травня {RECENT} року.",
                     # The death of another person, or a doubtful one, ends no review.
                     f"Ewa was born on 3 May {RECENT}, her mother died in 2001.", f"Ewa was born on 3 May {RECENT}. Jan died in 2001.",
                     f"Ewa was born on 3 May {RECENT}, the daughter of Jan, who died in 2001.", f"Ewa was born on 3 May {RECENT}. Jan left in 1999 and died there.",
                     f"Ewa was born on 3 May {RECENT}, death unknown, not dead.", f"When Jan died in 2001, Ewa, born on 3 May {RECENT}, left.",
                     f"Ewa ur. 3 maja {RECENT} r., jej ojciec zmarł w 2001 r."):
            with self.subTest(text=text):
                self.note(f"\n<p>{text}</p>", BIRTH, "on line 2", str(RECENT), "Ewa", "Maria")
        self.note(f'\n<p>x</p>\n<img alt="Ewa, born 3 May {RECENT}" src="data:image/gif;base64,R0lGODlhAQABAAAAACw=">', BIRTH, "on line 3", str(RECENT))
        self.note(f"\n<p>Adam was born on 3 May 1930 and died in 1980.</p>\n<p>Ewa was born on 3 May {RECENT}.</p>", BIRTH, "date on line 3")
        self.silent(BIRTH, *(f"<p>{text}</p>" for text in (
            f"Jan was born on 3 May {NOW - 111}.", f"Jan was born on 3 May {RECENT} and died in 2010.", f"Jan was born on 3 May {RECENT} in Kraków, where he died in 2010.",
            f"Jan, who died in 2010, was born on 3 May {RECENT}.", f"Jan (3 May {RECENT} – 4 June 2010)", f"Jan, born 3 May {RECENT} – 4 June 2010", f"Births {RECENT}, State Archive.",
            f"Jan, born in 1879 in Millbrook, married on 3 May {RECENT}.", f"Jan was born in Millbrook and married Olga on 3 May {RECENT}.",
            f"Birth act of Jan, born in Millbrook, accessed 3 May {RECENT}.", f"Letter of 3 May {RECENT}. Jan was born in 1879.", f"Jan nasceu em 1879; registo de 3 de maio de {RECENT}.",
            f"Ян родился 3 мая {RECENT} года в Самаре и умер в 2010 году.", f"Jan ur. 3 maja {RECENT} r. w Łodzi, zm. w 2010 r.", f"Jan wurde am 3. Mai {RECENT} geboren und starb 2010.")))

    def test_marks_of_an_ai_chat(self) -> None:
        """Q1728"""
        self.note("\n<p>Jan was born in 1879 【12†source】.</p>\n<p>He died in 1941 :contentReference[oaicite:3]{index=3}.</p>\n<p>Olga citeturn0search1</p>", MARK, "on lines 2, 3, 4")
        for mark in ("【4:2†act 12.pdf】", "\ue200cite\ue202turn0search1\ue201", "turn2view0", "[cite: 1, 2]", "[cite_start]Jan", "【12†<b>source</b>】"):
            with self.subTest(mark=mark):
                self.note(f"\n<p>Jan {mark}</p>", MARK, "on line 2")
        self.silent(MARK, *(f"<p>{text}</p>" for text in (
            "【注】大正十二年", "【12】戸籍", "【昭和†】", "Jan † 1941", "At the turn 2 people died", "He cites [1].", "<code>turn0search1</code>", "Return2file1")))

    def test_life_years_that_run_backwards(self) -> None:
        """Q1733"""
        for text in ("Jan (1941–1879) was a miller.", "Jan (b. 1879 – d. 1841)", "Jan (ur. 1941, zm. 1879)", "Ян (1941-1879)", "<b>Jan Mill</b> (* 3. Mai 1941, † 1879)", "Jan (born 1941; died 1879)"):
            with self.subTest(text=text):
                self.note(f"\n<p>{text}</p>", LIVES, "on line 2", "1941", "1841")
        self.note("\n<p>Jan (1879–1941), Adam (1941–1879)</p>\n<p>Ola (1950–1900)</p>", LIVES, "on lines 2, 3")
        self.silent(LIVES, *(f"<p>{text}</p>" for text in (
            "Jan (1879–1941)", "Jan (1879–80)", "Register, pp. (1941–1879)", "see page 12 (1941–1879)", "Rome (1200–1100 BC)", "Rome (1200–1100) BC", "Rzym (1200–1100 p.n.e.)",
            "Jan (1941–1879) [sic]", "the years (1941–1879)", "Jan (1941–1879, two copies)", "<blockquote>Jan (1941–1879)</blockquote>", "Jan (5641–1880)", "Jan (+48 1941-1879)")))

    def test_obsidian_links(self) -> None:
        """Q1731"""
        self.note("\n<p>Jan [[P-0001 Jan Mill|Jan]] was a miller.</p>\n<p>![[act12.jpg]]</p>", "review the Markdown marks", "[[...]] on lines 2, 3", "P-0001", "act12")
        for text in ("[[P-0001 Jan]]", "[[Jan Mill]]", "[[Ян Мельник]]", "[[notes/jan]]", "[[jan.md]]"):
            self.note(f"\n<p>{text}</p>", "review the Markdown marks", "[[...]] on line 2")
        self.silent("Markdown marks", *(f"<p>{text}</p>" for text in (
            "<code>[[P-0001 Jan]]</code>", "Jan [1]", "[[1]]", "[[illegible]]", "[[two words]]", "[[неразборчиво стёрто]]", "[[?]]", "a [[b", "[Jan [Mill]]")))

    def test_tax_and_citizen_numbers(self) -> None:
        """Q1735"""
        for text in ("NIF 212345678", "NIF da Maria: 212 345 678", "CPF 123.456.789-09", "NIP 123-456-32-18", "NISS 12345678901", "Cartão de Cidadão n.º 12345678 9 ZZ4",
                     "Bilhete de identidade 12345678", "CURP ZIEE910503MDFLWN09", "CC 12345678 9 ZZ4", "<b>NIF</b> 212345678"):
            with self.subTest(text=text):
                self.note(f"\n<p>{text}</p>", IDENTITY, "on line 2", "2345678", "ZIEE")
        self.note('\n<p title="NIF 212345678">x</p>', IDENTITY, "on line 2", "2123")
        self.note("\n<table><tr><td>NIF</td><td>212345678</td></tr></table>", IDENTITY, "on line 2", "2123")
        self.assertEqual(build_pdf.without_private("act CPF 123.456.789-09"), "act [number]")
        self.silent(IDENTITY, *(f"<p>{text}</p>" for text in (
            "NIF", "NIF: não consta", "CC 12", "CPF 1879", "PT/TT/NIF/123456789", "NIF 12.03.1912", "sygn. 12345678", "a nip of 123456789 drops", "NIP 1879-1941", "RG 29.12.1879",
            "https://archive.example.org/NIF/212345678")))

    def test_names_in_a_photo(self) -> None:
        """Q1732"""
        bag = b"<Iptc4xmpExt:PersonInImage><rdf:Bag>%s</rdf:Bag></Iptc4xmpExt:PersonInImage>"
        plain = {"a": xmp(b'mwg-rs:Name="Ewa Mill" mwg-rs:Type="Face"'), "b": xmp(body=b"<mwg-rs:Name>Ewa Mill</mwg-rs:Name>"), "c": xmp(body=bag % b"<rdf:li></rdf:li><rdf:li>Ewa Mill</rdf:li>"),
                 "d": xmp(b'MPReg:PersonDisplayName="Ewa Mill"'),
                 "e": xmp(body=b"<Iptc4xmpExt:PersonName>Ewa Mill</Iptc4xmpExt:PersonName>"), "f": xmp(body=b'<Iptc4xmpExt:PersonName><rdf:Alt><rdf:li xml:lang="x-default">Ewa Mill</rdf:li></rdf:Alt></Iptc4xmpExt:PersonName>')}
        for name, block in plain.items():
            with self.subTest(name=name):
                (self.root / "a.jpg").write_bytes(jpeg(block))
                self.note('\n<img src="a.jpg" alt="Wedding">', NAMES, "a.jpg on line 2", "Ewa")
        data = base64.b64encode(jpeg(plain["a"])).decode()
        self.note(f'\n<img src="data:image/jpeg;base64,{data}" alt="Wedding">', NAMES, "the embedded image on line 2", "Ewa")
        for name, block in {"empty": xmp(b'mwg-rs:Name="" mwg-rs:Type="Face"'), "bag": xmp(body=bag % b"<rdf:li></rdf:li>") + xmp(body=b"<dc:title>Mill</dc:title>"),
                            "none": xmp(body=b"<Iptc4xmpExt:PersonInImage/>"), "camera": exif(tiff(gps=False)), "tool": xmp(b'xmp:CreatorTool="Camera Name"')}.items():
            with self.subTest(quiet=name):
                (self.root / "a.jpg").write_bytes(jpeg(block))
                self.silent(NAMES, '<img src="a.jpg" alt="Wedding">')
        png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", b"\0" * 13)
        (self.root / "a.png").write_bytes(png + chunk(b"tEXt", b'Title\0How to read mwg-rs:Name="Ewa"') + chunk(b"IEND", b""))
        self.silent(NAMES, '<img src="a.png" alt="Scan">')

    def test_missing_generation_in_the_templates(self) -> None:
        """Q494"""
        self.assertIn("If no record names a parent between two people, draw no line across the gap", TEMPLATE)
        markdown = (ROOT / "assets/final-report.template.md").read_text(encoding="utf-8")
        self.assertRegex(markdown, r"\[List the relationship IDs[^\[\]]*If no record names a parent between two people, write that this link is unknown[^\[\]]*\.\]")

    def test_way_back_to_the_opening_answer(self) -> None:
        """Q365"""
        self.assertEqual(len(re.findall(r'id="answer"', TEMPLATE)), 1)
        self.assertLess(TEMPLATE.index('id="answer"'), TEMPLATE.index("Answer the family"))
        back = TEMPLATE.index('href="#answer"')
        self.assertTrue(TEMPLATE.index('id="relationship-child"') < back < TEMPLATE.index('id="chronology"'))

    def test_new_checks_stay_fast(self) -> None:
        units = (f"born on 3 May {RECENT}, ", f"3 May {RECENT} Ewa ", "born ", "Jan (1941–", "[[", "【1†", "NIF 1 ", "died and ", "(", "A", "1 ", "Ewa ", "[[a|", "cite", f"born on 3 May {RECENT}, Adam was a, ", f"Jan was born on 3 May {RECENT}. Jan Jan Jan ", f"born and he was ed on 3 May {RECENT} ")
        start = time.process_time()
        for unit in units:
            text = unit * 10_000
            build_pdf.birth_places(text)
            build_pdf.backward_lives(text)
            for pattern in (build_pdf.AI_MARK_RE, build_pdf.MARK_WIKI_RE, build_pdf.MORE_IDENTITY_RE):
                pattern.findall(text)
        self.assertLess(time.process_time() - start, 60)

    def tree_pages(self) -> dict[str, str]:
        """Let both helpers draw a small fictional tree."""
        tree = self.root / "tree.ged"
        tree.write_text("0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n0 @I1@ INDI\n1 NAME Jan /Mill/\n1 SEX M\n1 BIRT\n2 DATE 1879\n1 DEAT\n2 DATE 1941\n1 FAMC @F1@\n"
                        "0 @I2@ INDI\n1 NAME Adam /Mill/\n1 SEX M\n1 BIRT\n2 DATE 1850\n1 DEAT\n2 DATE 1901\n1 FAMS @F1@\n0 @F1@ FAM\n1 HUSB @I2@\n1 CHIL @I1@\n0 TRLR\n", encoding="utf-8")
        pages = {}
        for helper, person in (("family_tree.py", []), ("ancestor_fan.py", ["--person", "@I1@"])):
            page = self.root / f"{helper}.html"
            subprocess.run([sys.executable, str(ROOT / "scripts" / helper), str(tree), "-o", str(page), *person], check=True, capture_output=True, timeout=120)
            pages[helper] = page.read_text(encoding="utf-8")
        return pages

    def check(self, page: str) -> tuple[int, str]:
        path = self.root / "page.html"
        path.write_text(page, encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = build_pdf.main(["--html", str(path), "--check-only"])
        return code, err.getvalue()

    def test_page_of_a_tree_helper_stops_with_one_line(self):
        """Q1689: a family tree picture is no report."""
        for helper, page in self.tree_pages().items():
            with self.subTest(helper=helper):
                code, err = self.check(page)
                self.assertEqual(code, 2)
                self.assertEqual(len(err.splitlines()), 1, err)
                self.assertIn(helper, err)
                self.assertIn("references/family-tree-pictures.md", err)

    def test_report_with_a_tree_inside_is_still_checked(self):
        """Q1689: a report that shows a tree or names a helper is no family tree picture."""
        report = "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><!-- <meta name=\"generator\" content=\"family_tree.py\"> --><title>Mill</title></head><body><h1>Mill</h1>%s<p>family_tree.py drew the tree.</p></body></html>"
        plain = self.check(report % "")
        self.assertEqual(plain[0], 0)
        for helper, page in self.tree_pages().items():
            with self.subTest(helper=helper):
                drawing = re.search(r"<svg xmlns=.*?</svg>", page, re.DOTALL)[0]
                self.assertNotIn("build_pdf.py is for reports only", self.check(report % drawing)[1])
                self.assertEqual(self.check(report % f"<div>&lt;meta name=\"generator\" content=\"{helper}\"&gt;</div>"), plain)

    def birth_notes(self, noted: tuple[str, ...], quiet: tuple[str, ...]) -> None:
        for text in noted:
            with self.subTest(noted=text):
                self.note("\n<p>" + text.replace("1991", str(RECENT)) + "</p>", BIRTH, "on line 2", str(RECENT), "Ewa")
        self.silent(BIRTH, *(f"<p>{text}</p>" for text in quiet))

    def test_death_of_another_person_ends_no_review(self) -> None:
        self.birth_notes((
            'Ewa was born on 3 May 1991; her father was ill and died in 2001.',
            'Ewa was born on 3 May 1991. Her father was ill and died in 2001.',
            'Ewa was born on 3 May 1991 and her mother Olga moved to Kraków and died in 2001.',
            'Ewa was born on 3 May 1991, Adam was ill and died in 2001.',
            'Ewa was born on 3 May 1991; in 1999 a friend was ill and died in 2001.',
            'Ewa was born on 3 May 1991. In 1999 Adam was ill and died in 2001.',
            'Ewa was born on 3 May 1991. She married Adam. He died in 2001.',
            'Ewa was born on 3 May 1991. She had a brother. He died in 2001.',
            'Ewa was born on 3 May 1991, the daughter of Jan. Jan died in 2001.',
            'Jan Mill was born on 3 May 1991. Jan Nowak died in 2001.',
            'Ewa ur. 3 maja 1991 r., ojciec był chory i zmarł w 2001 r.',
            'Ewa wurde am 3. Mai 1991 geboren; ihr Vater war krank und starb 2001.',
            'Ewa nasceu em 3 de maio de 1991; o pai estava doente e morreu em 2001.',
            'Ева родилась 3 мая 1991 года; её отец болел и умер в 2001 году.',
            "Jan was born on 3 May 1991. Jan's father died in 2001.",
            'Ewa was born on 3 May 1991. Ewa and Adam moved. He died in 2001.',
        ), (
            'Jan was born on 3 May 1920, the son of Adam, and died in 1980.',
            'Jan was born on 3 May 1920, the son of Adam and Olga Mill, and died in 1980.',
            'Jan was born on 3 May 1920, the son of Adam. He died in 1980.',
            'Jan ur. 3 maja 1920 r., syn Adama i Olgi, zm. w 1980 r.',
            'Olga ur. 3 maja 1920 r. w Łodzi, wyszła za mąż w 1945 r. i zmarła w 1980 r.',
            'Jan was born on 3 May 1920 in Millbrook, Testland, moved to Kraków in 1945 and died in 1980.',
            'Jan was born on 3 May 1920. He married Olga in 1945 and died in 1980.',
            'Jan was born on 3 May 1920. He was a miller in Millbrook and died in 1980.',
            'Jan was born on 3 May 1920 and died in 1980. His wife perhaps lived on.',
            'Jan was born on 3 May 1920 [1], and died in 1980 [2].',
            'Jan, born 3 May 1920 – 4 June 1980)',
        ))

    def test_doubtful_death_ends_no_review(self) -> None:
        self.birth_notes((
            'Ewa was born on 3 May 1991 and died in 2020?',
            'Ewa was born on 3 May 1991 and died in 2020 (?).',
            'Ewa was born on 3 May 1991 and died in 2020, perhaps.',
            'Ewa was born on 3 May 1991 and died in 2020 probably.',
            'Ewa ur. 3 maja 1991 r., zm. w 2020 r. (prawdopodobnie).',
            'Ева родилась 3 мая 1991 года и умерла в 2020 году, возможно.',
            'Ewa wurde am 3. Mai 1991 geboren und starb 2020 vermutlich in Köln.',
            'Ewa, born 3 May 1991 – 4 June 2020?)',
            'Ewa, born 3 May 1991 – 2020?)',
        ), ("Jan was born on 3 May 1920 and died in 1980. Where?",))

    def test_repeated_name_of_the_same_person(self) -> None:
        self.birth_notes((), (
            'Jan was born on 3 May 1920. Jan died in 1980.',
            'Jan Mill was born on 3 May 1920. Jan died in 1980.',
            'Jan Mill was born on 3 May 1920 in Millbrook. Jan Mill died in 1980.',
            'On 3 May 1920 Jan was born. Jan died in 1980.',
            'Jan wurde am 3. Mai 1920 geboren. Jan starb 1980.',
            'Jan urodził się 3 maja 1920 r. w Łodzi. Jan zmarł w 1980 r.',
            'Иван родился 3 мая 1920 года. Иван умер в 1980 году.',
            'João nasceu em 3 de maio de 1920. João faleceu em 1980.',
        ))

    def test_later_event_is_no_birth(self) -> None:
        self.birth_notes((
            'Ewa was born in Millbrook, occupied Poland, on 3 May 1991.',
            'Ewa was born in Millbrook, located in Kent, on 3 May 1991.',
            'Ewa was born and raised in Kraków on 3 May 1991.',
            'Ewa was born to an enlisted soldier on 3 May 1991.',
            'Ewa was born in Mobile, Alabama, on 3 May 1991.',
            'Ewa was born in the house of Jan and Olga on 3 May 1991.',
        ), (
            'Jan was born in Millbrook and enlisted on 3 May 1920.',
            'Jan was born in Millbrook, joined the army on 3 May 1940.',
            'Jan was born in Millbrook and was drafted into the army on 3 May 1940.',
            'Jan urodził się w Łodzi i wstąpił do wojska 3 maja 1920 r.',
            'Иван родился в Самаре и был призван 3 мая 1940 года.',
            'Jan wurde in Köln geboren und trat am 3. Mai 1920 in die Armee ein.',
            'Jan nasceu em Testes e alistou-se em 3 de maio de 1920.',
        ))

    def test_photo_names_with_a_language(self) -> None:
        bag = b"<Iptc4xmpExt:PersonInImage><rdf:Bag>%s</rdf:Bag></Iptc4xmpExt:PersonInImage>"
        for body in (bag % b'<rdf:li xml:lang="en">Ewa Mill</rdf:li>', bag % b'<rdf:li xml:lang="en"/><rdf:li xml:lang="en"></rdf:li><rdf:li xml:lang="en">Ewa Mill</rdf:li>'):
            (self.root / "a.jpg").write_bytes(jpeg(xmp(body=body)))
            self.note('\n<img src="a.jpg" alt="Wedding">', NAMES, "a.jpg on line 2", "Ewa")
        for body in (bag % b'<rdf:li xml:lang="en"/>', bag % b'<rdf:li xml:lang="en"> </rdf:li>'):
            (self.root / "a.jpg").write_bytes(jpeg(xmp(body=body)))
            self.silent(NAMES, '<img src="a.jpg" alt="Wedding">')

    def test_repeated_name_parts_stay_fast(self) -> None:
        shapes = [("Thomas",) * 4, ("Tom", "Tomtom"), ("Tomtom", "Tom", "Tom", "Tomtom"), ("Jan", "Jana", "Janas"), ("Ян", "Яна", "Ян"), ("Aa", "Aaa", "Aaaa", "Aa")]
        start = time.process_time()
        for names in shapes:
            for tail in ("1", "died", "\n", "Zed", "-", ""):
                text = " ".join(names) + f" was born on 3 May {RECENT}. " + " ".join(names * 60) + " " + tail
                build_pdf.birth_places(text)
                build_pdf.same_name(" ".join(names), ". " + " ".join(names * 5000) + " " + tail)
            build_pdf.birth_places(f"Jan was born on 3 May {RECENT}, the son of " + "A" * 200 + " and died in 2010.")
        self.assertLess(time.process_time() - start, 10)
        self.birth_notes((), ("Thomas Thomas was born on 3 May 1920. Thomas Thomas died in 1980.", "Tom Tomtom was born on 3 May 1920. Tom Tomtom died in 1980."))

    def test_death_in_the_sentence_before_a_pronoun(self) -> None:
        self.birth_notes((
            "Ewa Mill and Jan Mill moved. Jan Mill died in 2001. She was born on 3 May 1991.",
            "Ewa lives in Kraków. Adam died in 2001. She was born on 3 May 1991.",
            "Jan Mill married Ewa and died in 2001. She was born on 3 May 1991.",
            "Jan Mill died in 2001. Ewa stayed. She was born on 3 May 1991.",
            "Jan Mill died in 2001. Ewa was born on 3 May 1991.",
            "Jan Mill died in 2001. His daughter was ill. She was born on 3 May 1991.",
            "Ewa's father died in 2001. She was born on 3 May 1991.",
            "Jan Mill left and she died in 2001. He was born on 3 May 1991.",
            "Jan Mill died in 2001? He was born on 3 May 1991.",
            "Jan Mill probably died in 2001. He was born on 3 May 1991.",
            "Jan Mill died in 2001, survived by Ewa. She was born on 3 May 1991.",
            "Her father Jan died in 2001. She was born on 3 May 1991.",
            "In 1999 Ewa moved. Jan died in 2001. She was born on 3 May 1991.",
            "She lives in Kraków. Jan died in 2001. She was born on 3 May 1991.",
        ), (
            "Jan Mill died in 1980. He was born on 3 May 1920.", "Olga Mill died in Kraków on 4 June 1980 [1]. She was born on 3 May 1920.", "Jan Mill died in 1980. They were born on 3 May 1920.",
            "Jan Mill was a miller in Millbrook and died in 1980. He was born on 3 May 1920.", "Jan Mill zmarł w 1980 r. On urodził się 3 maja 1920 r.",
            "Иван Мельник умер в 1980 году. Он родился 3 мая 1920 года.", "Jan Mill starb 1980. Er wurde am 3. Mai 1920 geboren.",
        ))

    def test_but_before_a_death(self) -> None:
        self.birth_notes(("Ewa was born on 3 May 1991 but Jan died in 2001.", "Ewa was born on 3 May 1991 and Maja died in 2001.", "Ewa was born on 3 May 1991; in 1999 Jan died.", "Ewa was born on 3 May 1991 but her father died in 2001.", "Ewa was born on 3 May 1991, her father was ill but died in 2001."), (
            "Jan was born on 3 May 1920 but died in 1980.", "Jan was born on 3 May 1920 and on 4 June 1980 died.", "Jan was born on 3 May 1920 in Millbrook, but he died in 1980.", "Jan wurde am 3. Mai 1920 geboren, aber starb 1980.", "Jan ur. 3 maja 1920 r., ale zm. w 1980 r.",
            "Иван родился 3 мая 1920 года, но умер в 1980 году."))
