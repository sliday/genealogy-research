"""Round 22: living people in the family copy, its check after a correction, and everyday private numbers. All data is fictional."""
from __future__ import annotations

import os
import re
import time

from scripts import build_pdf
from tests.test_reports_round20 import Copies, page

NOW = time.localtime().tm_year
OLD, NEW = NOW - 107, NOW - 77  # Both years of birth stay in the last 110 years.
LAST = NOW - 2


def table(*rows: str) -> str:
    """Give a table on one line. The first row holds the headings."""
    return "<table>" + "".join("<tr>" + "".join(f"<{'td' if n else 'th'}>{cell}</{'td' if n else 'th'}>" for cell in row.split("|")) + "</tr>" for n, row in enumerate(rows)) + "</table>"


class Living(Copies):
    def notes(self, *lines: str) -> list[str]:
        return [line for line in self.copy(*lines)[2].splitlines() if "may be living" in line]

    def noted(self, *texts: str) -> None:
        for text in texts:
            with self.subTest(noted=text):
                found = self.notes(text if text.startswith("<") else f"<p>{text}</p>")
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], r" on line 2: ")

    def silent(self, *texts: str) -> None:
        for text in texts:
            with self.subTest(quiet=text):
                self.assertEqual(self.notes(text if text.startswith("<") else f"<p>{text}</p>"), [])

    def checked(self, *lines: str, name: str = "report.html") -> str:
        (self.root / name).write_text(page(*lines), encoding="utf-8")
        code, _, err = self.run_tool(build_pdf, "--html", self.root / name, "--check-only")
        self.assertEqual(code, 0, err)
        return err


class TestTheCopyAfterwards(Living):
    def test_check_of_the_copy_keeps_the_note(self) -> None:
        """Q2123"""
        line = f"<p>Eva was born in {NEW}.</p>"
        err = self.copy(line)[2]
        self.assertIn("on line 2: no death", err)
        for name in ("report-family.html", "Report-FAMILY.html"):
            self.assertEqual(self.checked(line, name=name), err)
        self.assertEqual(self.checked(line), "")
        self.assertEqual(self.checked(f"<p>Eva was born in {OLD} and died in 1990.</p>", name="report-family.html"), "")

    def test_a_copy_that_is_older_than_the_report(self) -> None:
        """Q2132"""
        self.copy("<p>Ada</p>")
        made = self.root / "report-family.html"
        self.assertEqual(self.checked("<p>Ada</p>"), "")
        os.utime(made, (1_000_000_000, 1_000_000_000))
        err = self.checked("<p>Ada Roe</p>")
        self.assertRegex(err, r"^Note: report-family\.html \(2001-09-.*\) is older than report\.html \(.*\), so it may lack your last correction\. .*--family-copy`\.\n\Z")
        made.unlink()
        self.assertEqual(self.checked("<p>Ada</p>"), "")

    def test_each_line_is_named(self) -> None:
        """Q2129"""
        found = self.notes(*(f"<p>Eva was born in {NEW}.</p>" for _ in range(14)))
        self.assertIn("on lines " + ", ".join(map(str, range(2, 16))) + ":", found[0])

    def test_one_note_for_all_years(self) -> None:
        """Q2130"""
        lines = ("<p>a</p>", f'<div class="person-card"><span class="person-name">Eva Roe</span><span class="person-years">{NEW}–</span></div>',
                 f"<p>Eva Roe was born on 4 May {NEW}</p>", f"<p>Tom was born in {NEW + 2}</p>")
        out, err = self.copy(*lines)[1:]
        self.assertEqual(len(err.splitlines()), 1, err)
        self.assertIn("on lines 3, 4, 5: ", err)
        self.assertIn("Still to review: 1 note.", out)
        self.assertNotIn(str(NEW), err)
        plain = self.checked(*lines)
        self.assertRegex(plain, r"(?s)review the life years on line 3: .*\nNote: review the full birth date on line 4: ")
        self.assertEqual(len(plain.splitlines()), 2)


class TestReplaceTheCopy(Living):
    def setUp(self) -> None:
        super().setUp()
        self.source, self.made = self.root / "report.html", self.root / "report-family.html"

    def again(self, *lines: str) -> tuple[int, str, str]:
        self.source.write_text(page(*lines), encoding="utf-8")
        return self.run_tool(build_pdf, "--html", self.source, "--family-copy")

    def test_an_untouched_copy_gives_way(self) -> None:
        """Q2131"""
        self.assertNotIn("Replaced", self.copy("<p>Ada Roe, 1871</p>")[1])
        os.chmod(self.made, 0o640)
        for text in ("<p>Ada Roe, 1872</p>", "<p>Zoë Ågren, 1873, tel. 600 700 800</p>"):
            code, out, err = self.again(text)
            self.assertEqual((code, err), (0, ""))
            self.assertIn("Replaced the earlier copy", out)
            self.assertIn(text[:12], self.made.read_text(encoding="utf-8"))
        self.assertEqual(self.made.stat().st_mode & 0o777, 0o640)
        self.assertEqual(sorted(f.name for f in self.root.iterdir()), ["report-family.html", "report.html"])

    def test_each_doubt_keeps_the_copy(self) -> None:
        """Q2131"""
        self.copy("<p>Ada Roe, 1871</p>\n<p>b</p>")
        good = self.made.read_bytes()
        mark = build_pdf.COPY_MARK_RE.search(good.decode())[0].encode()
        cases = {"letter": good.replace(b"Ada", b"Ida"), "space": good + b"\n", "no mark": good.replace(mark, b""), "two marks": good.replace(mark, mark * 2), "line ends": good.replace(b"\n", b"\r\n"),
                 "mark changed": good.replace(mark, mark.replace(b"build_pdf.py ", b"build_pdf.py a")), "foreign": b"<p>my own notes</p>", "empty": b"", "no text": b"\xff\xfe\0", "start mark": b"\xef\xbb\xbf" + good}
        for name, data in cases.items():
            with self.subTest(case=name):
                self.made.write_bytes(data)
                code, out, err = self.again("<p>Ada Roe, 1872</p>")
                self.assertEqual((code, out, self.made.read_bytes()), (2, "", data))
                self.assertIn("exists already", err)
                self.assertIn("Rename or delete it first.", err)
        self.made.unlink()
        other = self.root / "other.html"
        other.write_bytes(good)
        for link in (os.symlink, os.link):
            link(other, self.made)
            self.assertEqual((self.again("<p>Ada Roe, 1872</p>")[0], other.read_bytes()), (2, good))
            self.made.unlink()
        self.made.write_bytes(good)
        os.chmod(self.made, 0o444)
        if not os.access(self.made, os.W_OK):
            self.assertEqual((self.again("<p>Ada Roe, 1872</p>")[0], self.made.read_bytes()), (2, good))

    def test_a_copy_that_still_fits(self) -> None:
        """Q2131, Q2132: a report that only got a new date gives no endless advice."""
        self.copy("<p>Ada</p>")
        os.utime(self.made, (1_000_000_000, 1_000_000_000))
        self.assertIn("is older than", self.checked("<p>Ada</p>"))
        code, _, err = self.again("<p>Ada</p>")
        self.assertEqual(code, 2)
        self.assertIn("exists already", err)
        self.assertIn("still fits the report", err)
        self.assertEqual(self.checked("<p>Ada</p>"), "")

    def test_the_mark_tells_nothing(self) -> None:
        """Q2131"""
        self.source.write_text(page("<p>Ada</p>").replace("</head>", '<meta name="generator" content="Mill Editor 4"></head>'), encoding="utf-8")
        self.assertEqual(self.run_tool(build_pdf, "--html", self.source, "--family-copy")[0], 0)
        text = self.made.read_text(encoding="utf-8")
        self.assertIn('<meta name="generator" content="Mill Editor 4">', text)
        self.assertRegex(text, r'<meta name="family-copy" content="build_pdf\.py [a-p]{64}"></head>')
        self.assertEqual(build_pdf.COPY_MARK_RE.sub("", text), self.source.read_text(encoding="utf-8"))
        # A copy of a copy has one mark, and a copy under another name is still a copy.
        self.assertEqual(self.run_tool(build_pdf, "--html", self.made, "--family-copy")[0], 0)
        self.assertEqual(len(build_pdf.COPY_MARK_RE.findall((self.root / "report-family-family.html").read_text(encoding="utf-8"))), 1)
        self.copy(f"<p>Eva was born in {NEW}.</p>")
        renamed = self.made.rename(self.root / "for-aunt.html")
        self.assertIn("may be living", self.run_tool(build_pdf, "--html", renamed, "--check-only")[2])


    def test_the_copy_of_another_report_stays(self) -> None:
        """Q2131: report.html and report.htm share the name of the copy."""
        self.copy("<p>Ada Roe, 1871</p>")
        good, other = self.made.read_bytes(), self.root / "report.htm"
        other.write_text(page("<p>Eva Roe</p>"), encoding="utf-8")
        code, out, err = self.run_tool(build_pdf, "--html", other, "--family-copy")
        self.assertEqual((code, out, self.made.read_bytes()), (2, "", good))
        self.assertIn("Rename or delete it first.", err)
        # The same copy beside another report of the same name, and another report in the same place.
        folder = self.root / "b"
        folder.mkdir()
        (folder / "report.html").write_text(page("<p>Eva Roe</p>"), encoding="utf-8")
        (folder / "report-family.html").write_bytes(good)
        self.assertEqual(self.run_tool(build_pdf, "--html", folder / "report.html", "--family-copy")[0], 2)
        self.assertEqual((folder / "report-family.html").read_bytes(), good)
        self.source.write_text(re.sub("<title>.*?</title>", "<title>Another family</title>", page("<p>Eva Roe</p>")), encoding="utf-8")
        self.assertEqual((self.run_tool(build_pdf, "--html", self.source, "--family-copy")[0], self.made.read_bytes()), (2, good))
        self.assertEqual(self.again("<p>Ada Roe, 1872</p>")[0], 0)
        self.assertNotIn("report.html", self.made.read_text(encoding="utf-8"))


class TestBirths(Living):
    def test_short_words_in_portuguese_and_spanish(self) -> None:
        """Q2124"""
        self.noted(f"Rosa Lopes (n. {NEW}) mora em Braga.", f"Rosa Lopes, n. {NEW}", f"Rosa Lopes (nasc. {NEW})", f"A filha Rosa, nasc. {NEW}", f"Rosa Lopes, n. 4 de maio de {NEW}",
                   f'<span class="person-years">n. {NEW}</span>', f'<span class="person-years">f. {NEW}</span>', f"Rosa Lopes, n. {NEW}; o pai, f. 1990")
        self.silent(f'<span class="person-years">n. {OLD}, f. 1990</span>', f'<span class="person-years">n. {OLD} f. 1990</span>', f'<span class="person-years">n. {OLD}, fal. 1990</span>',
                    f"Manuel Lopes (n. {OLD}, f. 1990) era lavrador.", f"Manuel Lopes, n. {OLD}, f. 1990", f"Livro 3, f. {NEW}", f"Maço 4, f. {NEW} v.", f"Assento n. {NEW}", f"Livro Lopes, n. {NEW}", f"Maço n. {NEW}", f"Registo de Vilarinho, n. {NEW}",
                    f"Diário de Notícias, n. {NEW}", f"Rua Augusta, n. {NEW}", f"Atto n. {NEW}", f"Lei n. {NEW}", "Rosa Lopes, n. 1872")

    def test_names_that_start_like_a_record_word(self) -> None:
        """Q2124, Q2137: "lei", "schul" and "court" are no part of Leila, Schulz and Courtney."""
        self.noted(f"Leila Roe, n. {NEW}", f"Maria Schulz, {NEW}–", f"Rosa Casals, n. {NEW}", "Courtney Roe lives in Leeds.", f"Rosa Lopes, nasc. 4/5/{NEW}")
        self.silent(f"Casa da Rosa, n. {NEW}", f"Rosa Lopes, n. {OLD}, f. em 1990", f"Sources for the children: Smith ({NEW}), Jones ({NEW + 2}).")

    def test_more_rows_of_a_chronology(self) -> None:
        """Q2122: the death of a relative ends no review, and other words for one death do."""
        for birth in ("Birth of a son of Tom Roe", "Birth of a son to Tom Roe", "Birth of Tom Roe’s son", "Tom Roe’s son born", "Birth of Eva Roe, daughter of Tom, who died in 1990"):
            self.noted(table("Date|Event", f"{NEW}|{birth}", "1990|Death of Tom Roe"))
        self.noted(table("Event|Person|Date", f"Birth|Tom Roe|{OLD}", f"Birth|Eva Roe|{NEW}", "Death|Tom Roe|1990"), table("Born|" + str(NEW), "Place|Leeds"), table(f"4 May {NEW}|Birth of Eva Roe"))
        self.silent(table("Date|Event", f"3/16 May {OLD}|Birth of Tom Roe", "1990|Tom Roe dies in Leeds"), table("Date|Event", f"{OLD}|Birth of Tom Roe", f"{OLD + 1}|Baptism of Tom Roe", "1990|Burial of Tom Roe"),
                    table("Data|Wydarzenie", f"{OLD}|Urodził się Jan Nowak", "1990|Zmarł Jan Nowak"), table("Event|Date|Place", f"Birth|{OLD}|Mill", "Death|1990|Leeds"), table("Date|Event", f"{NEW}|Birth of Tom Roe, who died in {NEW + 2}"))
        events = [(1920 + n % 100, n, True, [f"n{n}", f"roe{n % 5}"], n % 3 == 0, False) for n in range(20_000)]
        start = time.process_time()
        build_pdf.open_births(events)
        self.assertLess(time.process_time() - start, 5)

    def test_rows_of_a_chronology(self) -> None:
        """Q2122"""
        head = "Date (Calendar)|Event &amp; Historical Place|Status"
        self.noted(*(table(head, f"{row}|Proven") for row in (
            f"4 May {NEW}|Birth of Eva Roe", f"{NEW}|Birth of Eva Roe", f"4 May {NEW}|Eva Roe is born in Mill", f"4 de maio de {NEW}|Nascimento de Eva Lopes", f"4 May {NEW} (Gregorian)|Birth of Eva Roe, Mill", f"{NEW}-05-04 [3]|Birth: Eva Roe",
            f"Birth of Eva Roe|{NEW}", f"{NEW}|Nacimiento de Eva Lopes", f"{NEW}|Naissance d’Eva Roe", f"{NEW}|Geburt von Eva Roe", f"{NEW}|Urodzenie Ewy Nowak", f"{NEW}|Рождение Евы Орловой", f"{NEW}|Народження Єви Коваль", f"{NEW}|Baptism of Eva Roe")))
        # The death belongs to another person, or came before the birth.
        for other in ("1990|Death of Tom Roe", "1990|Death of Tom Roe, father of Eva Roe", f"{NEW - 1}|Death of Eva Roe"):
            self.noted(table(head, f"{NEW}|Birth of Eva Roe|Proven", f"{other}|Proven"))
        self.silent(*(table(head, *(f"{row}|Proven" for row in rows)) for rows in (
            ("3 April 1872|Birth of Ada Roe",), (f"4 May {NEW}|Marriage of Tom Roe",), (f"4 May {NEW}|Marriage of Tom Roe, born in Mill",), (f"{OLD}|Birth of Tom Roe", "1990|Death of Tom Roe"), (f"{OLD}|Birth of Tom Roe", "4 May 1990|Tom Roe died in Leeds"),
            (f"{OLD}|Nascimento de Manuel Lopes", "1990|Óbito de Manuel Lopes"), (f"{OLD}|Birth of Tom Roe ({OLD}–1990)",), (f"{NEW}|The births register of Mill ends",), (f"{NEW}|Stillbirth of a son",), (f"{NEW}|Birth of a stillborn child",), ("Births 1950|Mill",))))
        self.assertIn("review the full birth date on line 2", self.checked(table(head, f"4 May {NEW}|Birth of Eva Roe|Proven")))
        self.assertEqual(self.checked(table(head, f"{NEW}|Birth of Eva Roe|Proven")), "")

    def test_two_people_of_one_name_in_a_chronology(self) -> None:
        """Q2122: one death ends the review of one birth only."""
        self.noted(table("Date|Event", "1890|Birth of Tom Roe", f"{NEW}|Birth of Tom Roe", "1990|Death of Tom Roe"))

    def test_burial_ends_a_life(self) -> None:
        """Q2125"""
        self.silent(f"Manuel Lopes nasceu em {OLD} e foi sepultado em 1990.", f"Manuel Lopes nasceu a 3 de maio de {OLD} e foi sepultado a 4 de junho de 1990.", f"Manuel Lopes nasceu em {OLD} e foi enterrado em 1990 em Vilarinho.",
                    f"Manuel Lopes nació en {OLD} y fue enterrado en 1990.", f"Manuel Lopes nació en {OLD} y fue sepultado en 1990.", f"Jean est né en {OLD} et fut inhumé en 1990.", f"Jean est né en {OLD} et a été enterré en 1990.",
                    f"Hans wurde {OLD} geboren und 1990 beigesetzt.", f"Manuel Lopes nasceu em {OLD}, óbito em 1990.")
        self.noted(f"Ana Lopes nasceu em {NEW}. O pai foi sepultado em 1990.", f"Ana Lopes nasceu em {NEW}. Óbito do pai em 1990.", f"Ana Lopes nasceu em {NEW}, filha de Manuel, sepultado em 1990.", f"Anna wurde {NEW} geboren, ihr Vater 1990 beigesetzt.")
        self.assertEqual(self.checked(f"<p>Manuel nasceu a 3 de maio de {OLD} e foi sepultado em 1990.</p>"), "")

    def test_full_date_under_a_heading(self) -> None:
        """Q2121"""
        rows = [table(f"Name|{head}", f"Eva Roe|{cell}") for head, cell in (("Born", f"4 May {NEW}"), ("Born", f"4.5.{NEW}"), ("Born", f"{NEW}-05-04"), ("Nascimento", f"4 de maio de {NEW}"), ("Born", f"4 May {NEW}, Leeds"), ("Born", f"c. 4 May {NEW} [2]"))]
        rows += [table("Name|Born|Died", f"Eva Roe|4 May {NEW}|{died}") for died in ("", "?", "living")]
        self.noted(*rows)
        for row in rows:
            self.assertIn("review the full birth date on line 2: ", self.checked(row))
        quiet = (table("Name|Born|Died", f"Eva Roe|4 May {NEW}|2001"), table("Name|Born", "Eva Roe|4 May 1872"), table("Name|Married", f"Eva Roe|4 May {NEW}"))
        self.silent(*quiet)
        for row in quiet:
            self.assertEqual(self.checked(row), "")

    def test_children_and_open_lives(self) -> None:
        """Q2137"""
        self.noted(f"Children: Eva ({NEW}), Tom ({NEW + 2})", f"Filhos: Eva ({NEW}), Tomás ({NEW + 2}) e Ana ({NEW + 5}).", f"Rosa Lopes, {NEW}–", f"<table><tr><td>Child</td><td>Rosa Lopes</td><td>{NEW}–</td></tr></table>", f"<table><tr><td>{NEW}–</td></tr></table>",
                   f"Children of Tom and Ada: Ada (1872), Eva ({NEW})", f"Children: Tom ({OLD}–1990), Eva ({NEW})", f"<p>Children:</p><ul><li>Eva ({NEW})</li></ul>", f"<h3>Kinder</h3><ul><li>Eva ({NEW})</li></ul>", f"Дети: Ева ({NEW}), Иван ({OLD})", f"Dzieci: Ewa ({NEW})")
        self.silent(f"A casa ({NEW}) ainda existe.", "Children: Ada (1872), Tom (1875)", f"Children: Eva ({OLD}–1990)", f"{NEW}–{NEW + 2}", f"Radom Gazette, {NEW}–", f"Registers of Mill, {NEW}–", f"Rosa Lopes, {OLD}–1990", f"<table><tr><td>Parish registers</td><td>{NEW}–</td></tr></table>",
                    f"<table><tr><td>{NEW}–{NEW + 2}</td></tr></table>", f"The children moved. The mill ({NEW}) stands.", f"Children: Eva ({OLD}), died 1990")
        self.assertIn("on lines 3, 4:", self.notes("<p>Children:</p><ul>", f"<li>Eva ({NEW})</li>", f"<li>Tom ({NEW + 2})</li></ul>")[0])

    def test_late_before_the_birth(self) -> None:
        """Q2126"""
        self.silent(f"The late Tom Roe was born in {OLD}.", f"Tom Roe, deceased, was born in {OLD}.", f"O falecido Manuel Lopes nasceu em {OLD}.", f"Manuel Lopes, falecido, nasceu em {OLD}.", f"He had a mill. The late Tom Roe was born in {OLD}.", f"El difunto Manuel Lopes nació en {OLD}.")
        self.noted(f"The daughter of the late Tom Roe was born in {NEW}.", f"Eva, widow of the late Tom Roe, was born in {NEW}.", f"The late Tom Roe’s daughter Eva was born in {NEW}.", f"A filha do falecido Manuel Lopes nasceu em {NEW}.", f"Eva, daughter of Tom Roe, deceased, was born in {NEW}.",
                   f"Tom Roe, presumed deceased, was born in {NEW}.", f"Eva Roe was born in {NEW}. The late Tom Roe was a miller.")


    def test_a_death_counts_for_its_own_person(self) -> None:
        """Q2121"""
        self.noted(table("Father|Child|Born", f"Tom, deceased|Eva|{NEW}"), table("Child|Father|Born", f"Eva|Tom, deceased|{NEW}"), table("Father|Child|Born", f"Tom, deceased|李明|{NEW}"), table("Father|Born", f"Tom, deceased|{NEW}"), table("Name|Father’s name|Born", f"Eva Roe|Tom Roe, deceased|{NEW}"), table("Husband|Born|Wife|Born", f"Tom, deceased|1872|Eva|{NEW}"),
                   table("Ojciec|Dziecko|Urodzony", f"Jan, zmarł 1990|Ewa|{NEW}"))
        self.silent(table("Name|Born", f"Tom Roe, deceased|{OLD}"), table("Name|Father|Born", f"Tom Roe, deceased|Jan Roe|{OLD}"), table("No.|Name|Place|Born", f"1|Tom Roe (d. 1990)|Mill|{OLD}"), table("Father|Child|Born", f"Jan|Tom, died 1990|{OLD}"))

    def test_an_unknown_death_ends_no_review(self) -> None:
        """Q2125"""
        self.noted(f"Ana nasceu em {NEW}. Óbito desconhecido.", f"Ana nasceu em {NEW}. Óbito não encontrado.", f"Ana nasceu em {NEW}. Óbito: ?", f"Ana nasceu em {NEW}. Não faleceu em Braga.", f"Ana nació en {NEW}. Nunca fue enterrada.", f"Eva was born in {NEW}, buried: unknown.", f"Anna wurde {NEW} geboren. Begraben: unbekannt.",
                   f"Ana nasceu em {NEW}. Óbito por localizar.")
        self.silent(f"Ana nasceu em {OLD} no Porto e faleceu em 1990.", f"Ana nasceu em {OLD} e foi sepultada em 1990 no Porto.", f"Ana nació en {OLD} y no se casó. Falleció en 1990.", f"Eva was born in {OLD}. She was buried in 1990.")

    def test_the_death_of_a_relative_after_the_verb(self) -> None:
        """Q2125"""
        self.noted(f"Ana nasceu em {NEW}. Foi sepultado o pai.", f"Ana nasceu em {NEW}. Foi sepultado em 1990 o pai.", f"Ana nasceu em {NEW}. Faleceu o seu marido em 1990.", f"Ana nació en {NEW}. Falleció su padre en 1990.", f"Ewa urodziła się w {NEW} r. Zmarł jej ojciec.", f"Eva was born in {NEW}. She buried her husband in 1990.",
                   f"Ева родилась в {NEW} году. Умер её отец.", f"Ana nasceu em {NEW}. Faleceu o Manuel em 1990.", f"Ana nasceu em {NEW}. Faleceu Manuel Lopes em 1990.", "Rosa lives in Leeds. She buried her father in 1990.")
        self.silent(f"Ana nasceu em {OLD} e foi sepultada a 4 de junho de 1990.", f"Ana nasceu em {OLD}. Faleceu em 1990, mãe de três filhos.", f"Eva was born in {OLD}. She died in 1990, mother of three.", f"Eva was born in {OLD} and was buried beside her husband in 1990.", f"Tom Roe, born {OLD}, died Leeds 1990.", f"Ana nasceu em {OLD}. Faleceu Ana em 1990.")

    def test_a_burial_in_doubt(self) -> None:
        """Q2125: a burial counts in the sentence of the birth only, with a year and without another person."""
        lines = [f"Ana nasceu em 4.5.{NEW}{rest}" for rest in (". Óbito: viva.", ". Foi sepultado em Lisboa o pai.", ", filha de João (sepultado em 1990).", ". Óbito em 1990.", " e foi sepultado em Lisboa o pai em 1990.", " e foi sepultada.", " e não foi sepultada em 1990.", f" e foi sepultada em {NOW + 9}.", ", óbito do pai em 1990.")]
        self.noted(*lines)
        for line in lines:
            self.assertIn("full birth date", self.checked(f"<p>{line}</p>"))
        self.silent(f"Ana nasceu em 4.5.{OLD} e foi sepultada em 4.6.1990 no Porto.", f"Ana nasceu em {OLD}, óbito em 1990.")

    def test_a_death_before_the_birth(self) -> None:
        """Q2124"""
        self.noted(f'<span class="person-years">n. {NEW}, f. 1890</span>', f"Rosa Lopes (n. {NEW}, f. 1890)", f'<span class="person-years">n. {NEW}, f. {NOW + 9}</span>', f"Rosa Lopes (n. {NEW}, f. {NOW + 9})")
        self.silent(f'<span class="person-years">n. {OLD}, f. {OLD}</span>')

    def test_the_next_child_ends_the_search(self) -> None:
        """Q2137"""
        self.noted(f"Children: Eva ({NEW}), Tom (d. 2000).", f"Children: Eva ({NEW}) and Tom (died 2000).", f"Filhos: Eva ({NEW}); Tomás, falecido em 2000.")
        self.silent(f"Children: Eva ({OLD}), died 1990, Tom (d. 2000).", f"Children: Eva ({OLD}) died in 1990.", f"Children: Eva ({OLD}), Died 1990")

    def test_the_place_and_the_paper_of_a_birth(self) -> None:
        """Q2122"""
        self.noted(table(f"{NEW}|Birth of Eva in hospital"), table(f"{NEW}|Birth of Eva Roe at the Mill Hospital"), table(f"{NEW}|Nascimento de Eva no hospital"), table(f"{NEW}|Birth record of Eva Roe"), table(f"{NEW}|Birth of Eva Roe registered"))
        self.silent(*(table(f"{NEW}|{event}") for event in ("Birth certificate issued", "Birth Certificate Issued", "Birth certificate of Tom Roe found", "Birth certificate, Leeds", "Birth index searched", "Birth of the school in Mill", "Birth registers in Mill", "Birth in the parish register")))


class TestPresentLives(Living):
    def test_plain_present_age(self) -> None:
        """Q2127"""
        self.noted("Anna is 84.", "Rosa is 76 years old.", "Rosa, 76, lives in Porto.", "Ana Silva tem 76 anos.", "Ana tiene 84 años.", "Anna a 84 ans.", "Anna ha 84 anni.", "Anna ma 84 lata.", "Анне 84 года.", "Анні 84 роки.", "Anna ROE is 84.", "Anna Roe (née Mill) is 84.", "Anna, who is 84, sings.",
                   "Anna is 84, and her father was born in 1872.", "Tom Roe died in 1990. Anna is 84.", "A Rosa tem 76 anos de idade.")
        self.silent("A aldeia tem 76 anos de registos.", "O assento tem 42 linhas.", "Ana tem 76 anos no censo de 1910.", "In the census of 1911 Anna is 84.", "João faleceu em 1950 com 84 anos.", "The mill is 84.", "The Mill School is 84 years old.", "Mill is 84 km from Leeds.", "Total is 84.",
                    "Ana Lopes (1827–1911) tem 84 anos.", "Прошло 84 года.", "Более 84 лет.", "Завод 84 года.", "The 1911 census lists the family. Anna is 84, Tom is 12.", "Dom ma 84 lata.", "L’église a 84 ans.", "Act 12 is 84.", "Anna is 84 in this photo of 1911.")

    def test_lives_somewhere_now(self) -> None:
        """Q2128"""
        self.noted("Our cousin Maria Roe lives in Leeds today.", "Her daughter Rosa is still alive.", "A filha Rosa vive hoje no Porto.", "Ewa mieszka dziś w Gdańsku.", "Eva lebt heute in Berlin.", "Heute lebt Eva Roe in Berlin.", "Eva habite aujourd’hui à Lyon.", "Внучка Ева сейчас живёт в Риге.", "Онука Єва зараз мешкає у Львові.",
                   "Tom lives at 14 Mill Lane, Leeds.", "In 1901 her grandfather Tom built the mill where Rosa lives today.", "Rosa, widow of Tom Roe (d. 1990), lives in Leeds.", "Tom died in 1990. Rosa still lives in Leeds.", "Rosa lives in Leeds. Her father died in 1990.", "The 1911 census lists Ada. Her great-granddaughter Rosa lives in Leeds.",
                   "Ada Roe (1872–1949) had a granddaughter, and Maria Roe lives in Mill.", "Maria <b>ROE</b> now lives in Leeds.")
        self.silent("In 1901, Ada lives in Mill with two children.", "Manuel vive em Vilarinho em 1898.", "The house stands in Mill today.", "Ana é viva em 1920.", "Em 1898 Manuel vive em Vilarinho com a mulher.", "W 1898 roku Jan mieszka w Radomiu.", "1898 lebt Hans in Köln.", "The tradition lives on today.",
                    "The Mill School lives on today.", "The 1901 census lists the family in Mill. Ada lives with two children.", "Ada Roe (1872–1949) lives in Mill.", "Jan Roe lives in Leeds. He died in 1990.", "Jean vit sa mère en 1901.", "He wrote Parallel Lives in Leeds.")

    def test_the_time_of_a_present_life(self) -> None:
        """Q2128"""
        self.noted("Since 1950 Rosa lives in Leeds.", "Seit 1950 lebt Anna in Köln.", "Rosa, widow of Tom (1872), lives in Mill.", "Maria lives in the same house that her father built in 1901.")
        self.silent("Tom (b. 1872) lives in Mill.", "Ada Roe, aged 84 in 1911, lives in Mill.", "Jan Roe, who died in 1990, lives in our memory.", "The name Roe lives on in Leeds.", "Die Familie lebt heute in Köln.", "Ada is 24 and single in 1881.")

    def test_a_house_number_is_no_year(self) -> None:
        """Q2128"""
        self.noted("Eva lives at 1901 Mill Lane today.", "Eva lives at 1901 Mill Lane.", "Eva vive hoje na Rua Augusta 1901.", "The 1901 census lists the family. Eva lives at 1901 Mill Lane today.")
        self.silent("Eva lives at Mill in 1901.", "Eva lives at Mill Lane, 1901.", "In 1901 Eva lives at 1905 Mill Lane.")

    def test_an_age_with_today(self) -> None:
        """Q2127"""
        self.noted("Eva is 84 today.", "Eva is 84 now.", "Eva ist 84 heute.", "Eva is 84 years old today.", "Анне 84 года сегодня.")
        self.silent("The mill is 84 today.", "The Mill School is 84 today.", "In the census of 1911 Eva is 84 already.")

    def test_the_year_before_the_speaker(self) -> None:
        """Q2138"""
        self.noted(f"{LAST}: Interview with Eva Roe.", f"On 3 May {LAST}, Eva Roe told us that her father sang.", f"<table><tr><td>3 May {LAST}</td><td>Interview with Eva Roe</td></tr></table>")
        self.silent("1975: Interview with Eva Roe.", f"The book of {LAST} quotes an interview with Eva Roe of 1975.", f"Accessed {LAST}: interview with Eva Roe.", f"The mill closed in {LAST}. Interview with Eva Roe, 1975.", f"{LAST}: Email from the District Archive.", table(f"{LAST}|Meeting", "1975|Interview with Eva Roe"))

    def test_people_who_told_or_sent_something(self) -> None:
        """Q2138"""
        self.noted(f"Informant: Maria Roe, telephone interview, 3 May {LAST}.", f"Told by Ana Silva (niece), by email on 4 May {LAST}.", f"Entrevista a Rosa Lopes, 12 de março de {LAST}.", f"Eva Roe sent the scan in {LAST}.", f"Interview with Rosa Lopes, Porto, 12 March {LAST}.", f"Interview with Aunt Maria Ivanova {LAST}",
                   f"Maria Roe told us in {LAST} that her father sang.", f"Email from Rosa Lopes, 3 May {LAST}.", f"Wywiad z Ewą Nowak, {LAST}", f"Gespräch mit Eva Roe, 3. Mai {LAST}", f"Интервью с Евой Орловой, {LAST}", f"Maria Roe, telephone interview, {LAST}", f"<table><tr><td>Interview with Rosa Lopes</td><td>{LAST}</td></tr></table>",
                   f"Interview with Mrs. Maria ROE, {LAST}", f"Told by Ana Silva that Manuel died in 1949, {LAST}", f"Interview with Rosa Lopes, {LAST}. Her mother died in 1990.")
        found = self.notes(f"<p>Entrevista a Rosa Lopes, {LAST}.</p>")[0]
        self.assertIn("write Informant 1 or the kinship, or ask for consent", found)
        self.assertNotIn("Rosa", found)
        self.silent(f"Family interview (Informant 1, {LAST})", "Interview with Rosa Lopes, 12 March 1975.", f"Email from the District Archive, 3 May {LAST}.", f"Email from Mill Parish Office, {LAST}", f"E-mail do Arquivo Distrital do Porto, {LAST}", f"Interview with my aunt, {LAST}", f"Letter from Tom Roe, 1901, accessed 3 May {LAST}.",
                    f"Informant: Maria Roe, death act 1920, accessed {LAST}", f"Interview with Rosa Lopes (1920–2015), {NOW - 20}", f"Interview with Rosa Lopes, {NOW - 20}. She died in {NOW - 10}.", f"Письмо из архива, {LAST}", f"The Mill Museum sent the scan in {LAST}.", f"List z Archiwum Państwowego, {LAST}")
        self.assertEqual(self.checked(f"<p>Eva Roe sent the scan in {LAST}.</p>"), "")

    def test_one_dead_person_ends_no_review_of_the_next(self) -> None:
        self.assertIn("on line 3:", self.notes("<p>Tom Roe (1920–1990) is 60.</p>", "<p>Anna is 84. Maria lives in Leeds.</p>")[0])

    def test_long_lines_stay_fast(self) -> None:
        for unit in ("Anna is 84, ", "Ana tem 76 anos ", "Rosa lives in Leeds ", "Rosa, ", "Aa ", "A", "a(", "interview with ", "told by Ana Silva ", "sent ", "Children: ", "Eva (1950) ", "Rosa, 1950– ", "n. 1950 ", "Rosa n. 1950, f. 1990 ", "the late Tom ", "84 ", "1901 ", "Анне 84 года "):
            text = unit * (100_000 // len(unit))
            with self.subTest(unit=unit):
                start = time.process_time()
                build_pdf.present_places(text)
                build_pdf.birth_year_places(build_pdf.short_births(text))
                build_pdf.speaker_places(text)
                self.assertLess(time.process_time() - start, 8)


class TestPrivateNumbers(Copies):
    def test_portuguese_numbers(self) -> None:
        """Q2134"""
        for line in ("Tlm. 912345678", "Rosa, tlm. 912 345 678", "Contacto: 912345678", "BI 12345678", "Bilhete de identidade n.º 12345678", "N.º de utente 123456789", "Cartão BI n.º 12345678", "B.I. 12 345 678", "NIF n.º 123456789", "Telem. 912345678", "TLM: 912345678"):
            with self.subTest(hidden=line):
                text, out, _ = self.copy(f"<p>{line}</p>")
                self.assertIn("[number]</p>", text)
                self.assertNotRegex(text, "345")
                self.assertIn("Hidden: 1 private detail ", out)
        for line in ("Processo 912345678", "Filme 912345678", "Herança de 912 345 678 réis", "Registo n.º 12345678 do arquivo", "Bilhete de identidade de Manuel Lopes, 1932, n.º 123456", "ABI 12345678", "BI 1950", "Contacto em 1950", "O utente 12 de 1932", "BI 1234567890"):
            with self.subTest(shown=line):
                text, out, _ = self.copy(f"<p>{line}</p>")
                self.assertIn(f"<p>{line}</p>", text)

    def hidden(self, line: str) -> str:
        return re.search(r"<body>\s*<p>(.*?)</p>", self.copy(f"<p>{line}</p>")[0], re.DOTALL)[1]

    def test_the_text_round_a_number(self) -> None:
        """Q2134"""
        for line, left in (("BI N.º 12345678", "[number]"), ("NIF N.º 123456789", "[number]"), ("Contacto de Eva: 912345678", "Contacto de Eva: [number]"), ("Contact for Eva Roe: 912 345 678", "Contact for Eva Roe: [number]"),
                           ("Tlm. 912345678 - 923456789", "[number] - [number]"), ("Tel. 912345678 – 923456789", "[number] – [number]"), ("Tlm. 912345678. 2 filhos", "[number]. 2 filhos"), ("Tel. 912 345 678. 2 filhos", "[number]. 2 filhos"),
                           ("Tlm. 912345678 (2 filhos)", "[number] (2 filhos)"), ("Telem. 𠮷: 912345678", "Telem. 𠮷: [number]"), ("Telefone \U000F0001: 912345678", "Telefone \U000F0001: [number]"),
                           ("Tel. 044 123 45 67", "[number]"), ("Tlm. 912. 345. 678", "[number]"), ("Contacto do arquivo, filme: 912345678", "Contacto do arquivo, filme: 912345678"), ("Phone for Eva: 1800-2020-55", "Phone for Eva: [number]"), ("+55 11 98765 - 1985", "[number]"),
                           ("Tlm. 912345678. 4.5.1872 morreu Ana.", "[number]. 4.5.1872 morreu Ana."), ("Tel. 912345678 (4.5.1872)", "[number] (4.5.1872)"), ("Contact sheet ID: 123456789", "Contact sheet ID: 123456789"), ("Contact sheet: 123456789", "Contact sheet: 123456789"), ("Folha de contacto: 123456789", "Folha de contacto: 123456789")):
            with self.subTest(line=line):
                self.assertEqual(self.hidden(line), left)

    def test_a_phone_label_is_stronger_than_years(self) -> None:
        """Q2134"""
        self.assertIn("phone number", self.copy("<p><b>Phone for Eva:</b> 1800-2020-55</p>")[2])
