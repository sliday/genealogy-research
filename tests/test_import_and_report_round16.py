"""Offline checks for family cards, kinship rows, source entries, dates and private numbers in a report."""
from __future__ import annotations

import re
import time
import unittest

from tests.test_files_round8 import TEMPLATE, Folder, build_pdf
from tests.test_import_and_report_round15 import HEAD, TWO, row

LIVING = "no death, so the person may be living"
IDENTITY = "review the identity number or DNA kit number on line"
SAME_PAIR = "they name the same two people with different grades"
WORDED = "names a record in words but not the number of its source"
SOLID = "review the solid tree line"
BEYOND = "the source list ends at 2"
STRANGER = "does not hold the name on the card"
YOUNG = "the parent has a later birth year than the child"
CARD_CSS = "<style>.person-status.ok { color:green; }</style>"


def card(target: str, name: str = "", years: str = "", status: str = "", role: str = "Relative", color: str = "") -> str:
    return (f'\n<a class="person-card" href="#relationship-{target}"><span class="person-role">{role}</span><bdi class="person-name">{name}</bdi>'
            f'<span class="person-years">{years}</span>' + (f'<span class="person-status {color}">{status}</span>' if status else "") + "</a>")


def subject(name: str = "Jan Mill", years: str = "1879–1931") -> str:
    return f'\n<div class="person-card subject"><span class="person-role">Subject</span><bdi class="person-name">{name}</bdi><span class="person-years">{years}</span></div>'


def table(*rows: str) -> str:
    return f"\n<table>{''.join(rows)}</table>"


def sources(*entries: str) -> str:
    cited = " ".join(f"[{n}]" for n in range(1, len(entries) + 1))
    return f'{HEAD}<p>Born {cited}</p><ol class="src">' + "".join(f'\n<li id="source-{n}">{text}</li>' for n, text in enumerate(entries, 1)) + "</ol>"


class TestReportRound16(Folder):
    def notes(self, body: str, count: int = 1) -> str:
        code, err = self.check(body)
        self.assertEqual((code, err.count("Note: ")), (0, count), err)
        return err

    def test_color_of_a_family_card_grade(self) -> None:
        """Q1582"""
        for color in ("ok", "maybe", "no"):
            self.assertRegex(TEMPLATE, rf"\.person-status\.{color} \{{ color:var\(--{color}\);")
        self.assertNotRegex(TEMPLATE, r"\.person-status \{ color:var\(--(?:accent|no)\)")
        self.assertEqual(len(re.findall(r'<span class="person-status <Tag class>"><Status></span>', TEMPLATE)), 4)
        self.assertEqual(len(re.findall('class="person-status', TEMPLATE)), 4)
        rows = table(row("a", "Jan [1]", "{0}", "{1}"))
        for label, right, wrong in (("Proven", "ok", "no"), ("Probable", "ok", "maybe"), ("Possible", "maybe", "ok"), ("Unresolved", "no", "ok"), ("Disproven", "no", "maybe")):
            with self.subTest(label=label):
                page = rows.format(label, right)
                self.quiet(CARD_CSS + card("a", status=label, color=right) + page, card("a", status=label) + page)
                code, err = self.check(CARD_CSS + card("a", status=label, color=wrong) + page)
                self.assertEqual(code, 1)
                self.assertIn(f"grade {label!r} on line 2 has the color class {wrong!r}; use {right!r}", err)
                self.assertIn(f"Add the class {right!r}", self.notes(CARD_CSS + card("a", status=label) + page))
        # The class prompt of the template may not stay.
        self.assertIn("unfilled placeholder in attribute class", self.check(card("a", status="Proven", color="<Tag class>") + rows.format("Proven", "ok"))[1])

    def test_card_with_a_recent_year_and_no_death(self) -> None:
        """Q1590"""
        rows = table(row("a", "[1]"), row("b", "[1]"))
        err = self.notes(card("a", "Ola Mill", "1995–") + card("b", "Jan Mill", "b. 1962") + card("a", "Ola Mill", "1850–") + rows)
        self.assertIn("review the life years on lines 2, 3: ", err)
        self.assertIn(LIVING, err)
        self.assertNotRegex(err, "Ola|1995|1962")
        for years in ("* 1962", "1962 – ?", "12.03.1962", "12-03-1962", "1962-03-12", "ur. 1962", "род. 1962", "1962 (1963 in one index)", "born 1962, married 1985", "1995–living", "c. 1962", "1962-03",
                      "1962, death unknown", "<b>19</b>62"):
            with self.subTest(years=years):
                self.assertIn(LIVING, self.notes(card("a", years=years) + rows))
        self.assertIn(LIVING, self.notes(subject(years="1962–")))
        self.quiet(*(card("a", years=years) + rows for years in (
            "1962–2019", "1850–", "", "living", "b. 1850", "–1962", "? – 1962", "d. 1962", "† 1962", "zm. 1962", "ум. 1962", "gest. 1962", "* 1962 † 2019", "1962–97", "1962 – after 2010", "stillborn 1962",
            "1962, died young", "b. 1962, d. 2019", "1962-03-12 – 2019-01-02", "5639–", "12.03.1962 – 1.4.2019")), f"{HEAD}<p>Built 1962–</p>")

    def test_identity_and_kit_numbers(self) -> None:
        """Q1579"""
        for text in ("PESEL 62031512345", "SSN 123-45-6789", "GEDmatch Kit A123456", "Passport no. AB1234567", "DNI 12345678Z", "<b>PESEL</b>: 62031512345", "ПАСПОРТ 1234 567890", "PESEL\n62031512345",
                     "<table><tr><td>PESEL</td>\n   <td>62031512345</td></tr></table>", '<span title="PESEL 62031512345">x</span>'):
            with self.subTest(text=text):
                err = self.notes(f"{HEAD}<p>\nNiece, {text}.</p>")
                self.assertIn(f"{IDENTITY} {3 + text.count(chr(10))}: ", err)
                self.assertNotRegex(err, "6203|6789|1234")
        self.assertIn("on lines 1, 3:", self.notes("<p>PESEL 62031512345</p>\n\n<p>SSN 123-45-6789</p>"))
        self.quiet(*(f"<p>{text}</p>" for text in (
            "PESEL introduced in 1979", "The passport of 1912", "Paszport z 12.03.1912", "DNA test, 2019", "Паспорт от 12.03.1912", "Passport of 1912-1914", "GEDmatch, checked on 2024-03-01", "Reisepass 1938-1941", "Social Security Death Index, 1962–2014",
            "dni 12, 13 i 14 marca 1879", "Паспорт 1912 года", "Act 62031512345", '<a href="https://example.org/dna/1234567">match list</a>')),
            "<table><tr><td>DNA</td><td>Act</td><td>1234567</td></tr></table>")

    def test_source_entry_without_text(self) -> None:
        """Q1581"""
        err = self.notes(sources("Act 1", "Act 2", "", "Act 4"))
        self.assertIn("review the source [3] on line 5: the entry holds no text", err)
        self.assertIn("[2] on line 4, [3] on line 5: ", self.notes(sources("Act 1", "&nbsp;", " <b></b>\n")))
        self.assertIn("review the sources [1] on line 3, [2] on line 4: ", self.notes(sources("", "")))
        self.quiet(sources("Act 1", '<a href="https://example.org/act">act</a>'), sources("Act 1", '<img src="data:image/png;base64," alt="Act 2">'), sources("Act 1", "—"),
                   "<p>Ada</p><ul><li></li></ul><ol><li></li></ol>")

    def test_one_pair_with_two_grades(self) -> None:
        """Q1596"""
        pair = "Piotr Mill → Jan Mill"
        err = self.notes(table(row("a", pair + " [1]"), row("b", pair + " [2]", "Disproven", "no"), row("c", "Ada Roe → Jan Mill [1]")))
        self.assertIn("review the kinship rows Proven on line 3 and Disproven on line 4: ", err)
        self.assertIn(SAME_PAIR, err)
        self.assertNotIn("Piotr", err)
        for first, second in ((pair, "piotr  mill -> Jan Mill"), (pair, "Jan Mill ← Piotr Mill"), ("Jan Mill ↔ Ola Reed", "Ola Reed ↔ Jan Mill"), (pair, pair + "¹")):
            with self.subTest(second=second):
                self.assertIn(SAME_PAIR, self.notes(table(row("a", first + " [1]"), row("b", second + " [1]", "Possible", "maybe"))))
        self.quiet(*(table(row("a", first + " [1]"), row("b", second + " [1]", grade, color)) for first, second, grade, color in (
            (pair, pair, "Proven", "ok"), (pair, "Piotr Mill → Ada Mill", "Disproven", "no"), (pair, "Jan Mill → Piotr Mill", "Disproven", "no"), ("Father", "Father", "Possible", "maybe"),
            (pair, "Piotr Mill (1850) → Jan Mill", "Possible", "maybe"), (pair, pair, "Proven (one act)", "ok"), (pair, pair, "Under review", "no"), (pair, "Piotr Mill ↔ Jan Mill", "Possible", "maybe"))))

    def test_repeated_ibid(self) -> None:
        """Q1585"""
        for word in ("Ibid.", "Ibidem", "Id.", "Tamże", "Там же.", "Ebd.", "Ebenda", "<i>Ibid.</i>", "Ibid., act 5"):
            with self.subTest(word=word):
                err = self.notes(sources("Dalewo baptisms 1879, act 28", word, "Bork marriages 1902", word))
                self.assertIn("review the sources [2] on line 4, [4] on line 6: ", err)
                self.assertIn("Write out the full source", err)
                self.assertNotIn("keep one entry", err)
        err = self.notes(sources("Mill, act 1", "Ibid.", "Mill, act 1", "Ibid."), 2)
        self.assertIn("review the sources [1] on line 3 and [3] on line 5: their entries have the same text", err)
        self.assertIn("keep one entry", self.notes(sources("ID 12345", "ID 12345")))
        self.quiet(sources("Act 1", "Ibid."), sources("Act 1", "Ibid., act 5", "Ibid., act 6"))

    def test_denied_grade_in_more_languages(self) -> None:
        """Q1600"""
        for label in ("Nicht nachgewiesen", "Niepotwierdzone", "Не подтверждено", "Niet bewezen", "Não comprovado", "Neprokázáno", "Ej bevisad", "Non confirmé", "No confirmado", "Non confermato",
                      "Unbestätigt", "Не підтверджено", "Non confirme\u0301e", "Inte bevisad", "Nicht nachgewiesen (ein Index)"):
            with self.subTest(label=label):
                err = self.notes(f'<p>\n<span class="tag ok">{label}</span></p>')
                self.assertIn("on line 2: it denies or doubts the claim", err)
                self.assertIn("Use 'no'", err)
        self.quiet(*(f'<span class="tag {color}">{label}</span>' for label, color in (
            ("Nachgewiesen", "ok"), ("Potwierdzone", "ok"), ("Подтверждено", "ok"), ("Bewezen", "ok"), ("Comprovado", "ok"), ("Prokázáno", "ok"), ("Bevisad", "ok"), ("Confirmé", "ok"), ("Obevakad", "ok"),
            ("Nicht verheiratet", "ok"), ("Nie żyje", "ok"), ("Não casado", "ok"), ("Neprokázáno", "no"), ("Non confirmé", "maybe"))))

    def test_card_that_opens_the_row_of_another_name(self) -> None:
        """Q1597"""
        head = row("a", "Piotr Mill → Jan Mill [1]")
        err = self.notes(card("a", "Pawel Reed") + table(head))
        self.assertIn("review the family card on line 2: ", err)
        self.assertIn(STRANGER, err)
        self.assertNotIn("Reed", err)
        self.assertIn("cards on lines 2, 3: ", self.notes(card("a", "Pawel Reed") + card("b", "Ola Roe") + table(head, row("b", "Eva Bork ↔ Jan Mill [1]"))))
        self.quiet(*(card("a", name, role=role) + table(row("a", text + " [1]")) for name, text, role in (
            ("Piotr Mill", "Piotr Mill → Jan Mill", "Father"), ("Piotr", "Piotr Mill → Jan Mill", "Father"), ("Pawel Reed", "Birth of Jan Mill", "Father"), ("Pawel Reed", "Father → Jan Mill", "Father"),
            ("Pawel Reed", "Parent 1 → Subject", "Father"), ("Piotr Mill", "Пётр Милль → Ян Милль", "Father"), ("Paweł Kowalski", "Pawel K. → Jan", "Father"), ("Anna Kowalska", "Kowalski, Piotr → Jan", "Wife"),
            ("Living person", "Jan Mill → Ola Mill", "Child"), ("", "Piotr Mill → Jan Mill", "Father"), ("N.N.", "Eva → Jan", "Mother"))))
        # Two cards that share a row have their own note.
        self.assertNotIn(STRANGER, self.notes(card("a", "Pawel Reed") + card("a", "Piotr Mill") + table(head)))

    def test_row_that_names_a_record_in_words(self) -> None:
        """Q1586"""
        record = row("a", "Baptism act 28, State Archive Dalewo, fonds 5")
        err = self.notes(table(record))
        self.assertIn("review the kinship row on line 3: ", err)
        self.assertIn(WORDED, err)
        self.assertNotIn("lower the grade", err)
        for text in ("Akt 28, Dalewo", "Метрика, фонд 5", "Taufbuch, Bl. 12", "Census, image 4", "Birth № 12", "Fonds no. 5"):
            with self.subTest(text=text):
                self.assertIn(WORDED, self.notes(table(row("a", text))))
        for text in ("Letter of an aunt", "Birth act, group G1", "Born 12 March 1879", "Aged 12 in 1891", "no 2nd wife", "Facts of 1879"):
            with self.subTest(text=text):
                self.assertIn("lower the grade", self.notes(table(row("a", text))))
        self.notes(table(record, row("b", "Letter")), 2)
        self.quiet(table(row("a", "Baptism act 28 [1]")), table(row("a", "Baptism act 28", "Possible", "maybe")))

    def test_two_cards_of_a_couple(self) -> None:
        """Q1584"""
        couple = card("a", "Jan Mill") + card("a", "Ola Reed")
        self.quiet(*(couple + table(row("a", f"Jan Mill {sign} Ola Reed [1]")) for sign in ("↔", "&lt;-&gt;", "&amp;")), couple + table(row("a", "Jan Mill ↔ Ola Reed → Ada Mill [1]")))
        parents = card("a", "Piotr Mill") + card("a", "Eva Mill")
        for text in ("Piotr Mill → Jan Mill", "Piotr Mill ↔ Ola Reed"):
            with self.subTest(text=text):
                self.assertIn("they open the same evidence row", self.notes(parents + table(row("a", text + " [1]"))))

    def test_solid_line_to_a_possible_relative(self) -> None:
        """Q1583"""
        def tree(father: str = "Proven", mother: str = "Proven", spouse: str = "Proven", child: str = "Proven", lines: tuple[str, str, str, str] = ("", "", "", "")) -> str:
            return (f'<div class="tree-row">{card("a", status=father)}{card("b", status=mother)}</div>\n<div class="tree-connectors {lines[0]}">\n<span class="mother-branch {lines[1]}"></span></div>'
                    f'\n<div class="tree-row spouse-group {lines[2]}">{subject()}{card("c", status=spouse)}</div>\n<div class="tree-connectors {lines[3]}"></div>'
                    f'\n<div class="tree-row child-row">{card("d", status=child)}</div>'
                    + table(*(row(name, "[1]", grade, "x").replace("tag x", 'tag" style="color:#111') for name, grade in zip("abcd", (father, mother, spouse, child)))))

        for grades, at, line in (({"mother": "Possible"}, 1, 5), ({"father": "Possible (one index)"}, 0, 4), ({"spouse": "Unresolved"}, 2, 6), ({"child": "Możliwe"}, 3, 9), ({"mother": "Disproven"}, 1, 5)):
            with self.subTest(grades=grades):
                err = self.notes(tree(**grades))
                self.assertIn(f"{SOLID} on line {line}: ", err)
                self.assertIn("'uncertain'", err)
                lines = ["", "", "", ""]
                lines[at] = "uncertain"
                self.quiet(tree(**grades, lines=tuple(lines)))
        self.assertIn(f"{SOLID}s on lines 4, 5: ", self.notes(tree("Possible", "Possible")))
        self.quiet(tree(), tree(mother="Probable"), tree(mother="Under review"), tree(lines=("uncertain",) * 4))
        self.assertIn(SOLID, self.notes(card("b", status="Possible") + '<span class="mother-branch"></span>' + table(row("b", "[1]", "Possible", "maybe"))))

    def test_source_number_after_the_end_of_the_list(self) -> None:
        """Q1594"""
        def page(text: str) -> str:
            return f"{HEAD}<p>Born [1] [2].\nJan was a smith {text}.</p>{TWO}"

        for text in ("(source 7)", "<sup>7</sup>", "[ 7 ]", "[Source 7]", "\u2077", "(źródło 7)", "Quelle 7", "источник 7", "Sources 1, 7", "(source <b>7</b>)", "<sup>1, 7</sup>", "in 1879<sup>7</sup>", "Source no. 7"):
            with self.subTest(text=text):
                err = self.notes(page(text))
                self.assertIn("review the source number 7 on line 3: ", err)
                self.assertIn(BEYOND, err)
        self.assertIn("numbers 7 on line 3, 9 on line 3: ", self.notes(page("(source 7)\u2079")))
        self.assertIn("review [7] on line 3: ", self.notes(page("[7]")))
        self.quiet(*map(page, (
            "source 2", "40 m²", "40 m³", "40 m<sup>3</sup>", "10<sup>6</sup>", "aged 7", "Source 2, 14 March 1879", "Source 1879", "Source: 12 letters", "source 2, p. 14", "source 7 years later", "Source 2, 14",
            "7<sup>th</sup>", "<sup>7</sup>/19 March", "18<sup>79</sup>", "resource 7", "<q>source 7</q>", "p. <sup>7</sup>", "[ 7 ] years", "\u00b9\u00b2", "source 7/1879")))
        self.quiet(f"{HEAD}<p>(source 7) <sup>7</sup></p>")

    def test_parent_born_after_the_child(self) -> None:
        """Q1598"""
        def page(father: str, child: str = "1879–1931", text: str = "Piotr Mill → Jan Mill", name: str = "a") -> str:
            return card(name, "Piotr Mill", father) + subject(years=child) + table(row(name, text + " [1]"))

        err = self.notes(page("1890–1901"))
        self.assertIn("review the life years on lines 2 and 3: ", err)
        self.assertIn(YOUNG, err)
        self.assertNotIn("Piotr", err)
        self.assertIn(YOUNG, self.notes(page("c. 1890", "27 March 1879", "Jan Mill ← Piotr Mill")))
        self.quiet(*(page(father) for father in ("1850–1901", "", "?", "?–1901", "d. 1901", "before 1890", "after 1880", "do 1890", "&lt;1890", "m. 1901", "c. 1850")),
                   page("1890–1901", ""), page("1890–1901", "before 1889"), page("1890–1901", text="Piotr Mill ↔ Jan Mill"), page("1890–1901", name="spouse"),
                   # A second card with this name can be another person.
                   card("a", "Piotr Mill", "1850–1901") + page("1890–1950"))
        self.assertIn("1750–1901 on line 1: the life is longer than 110 years", self.notes('<span class="person-years">1750–1901</span>'))
        self.quiet(*(f'<span class="person-years">{years}</span>' for years in ("1801–1911", "after 1750 – 1901", "5600–5799")))

    def test_square_prompts_of_the_markdown_template(self) -> None:
        """Q1587"""
        code, err = self.check("<h1>[Subject / Research Question]</h1>\n<p>Status: [Status]</p>\n<p><b>[Explain any\ndoubts about the link in family language.]</b> [Status]</p>")
        self.assertEqual((code, err.count("  - ")), (1, 1), err)
        for part in ("[Subject / Research Question] on line 1", "[Status] on lines 2, 4", "[Explain any doubts about the link in family language.] on line 3"):
            self.assertIn(part, err)
        self.assertIn("on line 1", self.check("<p>Prepared: [YYYY-MM-DD]</p>")[1])
        self.assertIn("independence_group", self.check("<p>[List each <code>independence_group</code> and its artifacts.]</p>")[1])
        code, err = self.check("<p>&lt;Status&gt;</p><p>[Status]</p>")
        self.assertEqual((code, "[Status] on line 1" in err), (1, True), err)
        self.quiet(*(f"<p>{text}</p>" for text in ("[illegible]", "[sic]", "[1]", "The column reads [Status] [sic]", "[Unclear name]", "[C-0001: Possible]", "[Jan Mill, aged 12]", "[status]")))

    def test_days_that_no_calendar_has(self) -> None:
        """Q1593"""
        def page(*days: str) -> str:
            return "<table>" + "".join(f'\n<tr><td class="d">{day}</td><td>Birth</td></tr>' for day in days) + "</table>"

        for day in ("31 February 1879", "9 December 2902", "31 Apr 1879", "45 March 1879", "29 February 1879", "30 February 1713", "31&nbsp;<b>February</b> 1879", "0 May 1879"):
            with self.subTest(day=day):
                err = self.notes(page("1 May 1879", day))
                self.assertIn("on line 3: the calendar has no such day, or the day lies in the future", err)
        self.assertIn("31 June 1879 on line 2, 31 June 1880 on line 3: ", self.notes(page("31 June 1879", "31 June 1880").replace("</td>", "").replace("</tr>", "")))
        self.quiet(page("29 February 1880", "30 February 1712", "29 February 1900", "27 March 1879", "31 [sic] February 1879", "9 December 1902", "1879", "c. 1879", "28 February [12 March] 1879", "31 lutego 1879",
                        "act 31 of February 1879", "31 December 1879/80"), "<table><tr><td>31 February 1879</td></tr></table><p>31 February 1879</p>")

    def test_messages_hide_private_text(self) -> None:
        """Q1579 Q1582 Q1587"""
        for private in ("SSN 123-45-6789", "eva@example.test", "tel. 0171 1234567", "/Users/anna/scan.jpg", "https://eva:geheim@example.test/x",
                        "codice fiscale RSSMRA85T10A562S"):
            rows = table(row("a", "Jan [1]", f"Possible ({private})", "no"))
            for body in (f'<span class="person-status no">Possible ({private})</span>', f'<span class="tag no">Possible ({private})</span>', card("a", status=f"Proven ({private})") + rows,
                         f"<p>[Name the next record for {private}.]</p>", f"<p>&lt;Name the next record for {private}&gt;</p>", f'<p>[1] <a href="#source-1" aria-label="Source [2] {private}">[1]</a></p>{TWO}'):
                with self.subTest(body=body):
                    err = self.check(body)[1]
                    self.assertRegex(err, "on line|status mismatch|HTML validation failed")
                    self.assertNotRegex(err, "6789|eva@|1234567|anna|geheim|RSSMRA")
        code, err = self.check("<p>[Name the next record for reader@example.test.]</p>")
        self.assertEqual((code, "[Name the next record for [address].] on line 1" in err), (1, True), err)
        self.assertIn("'Possible (one act)' on line 1: its color class is 'no'", self.check('<span class="person-status no">Possible (one act)</span>')[1])

    def test_unknown_death_keeps_the_privacy_note(self) -> None:
        """Q1590"""
        for years in ("1995–, zm. brak danych", "1995, zm. ?", "1995, nie zmarł", "1995, zmarł: nie wiadomo", "1995, ум. нет данных", "1995, не умер", "1995, умер: неизвестно", "1995, помер: невідомо", "1995, не помер",
                      "1995, пом. немає даних", "1995, gest. unbekannt", "1995, nicht verstorben", "1995, gest. keine Angaben", "1995, d. unknown", "1995, not dead", "1995, d. no data", "1995, died: not known",
                      "1995, not known to have died", "1995, † ?", "1995, unbekannt ob verstorben", "1995, died, date unknown", "1995, not dead in 2010"):
            with self.subTest(years=years):
                self.assertIn(LIVING, self.notes(f'<span class="person-years">{years}</span>'))
        self.quiet(*(f'<span class="person-years">{years}</span>' for years in (
            "1995, zm. w Dalewie, miejsce nieznane", "1995, d. 2019, place unknown", "1995, zm. 2019 (brak danych o miejscu)", "1995, died young", "1995, ум. в детстве", "1995, gest. 2019", "1995, not married, d. 2019")))

    def test_quoted_heading_is_no_prompt(self) -> None:
        """Q1587"""
        heading = "[Subject / Research Question]"
        self.quiet(f"<blockquote>The register column is headed {heading}.</blockquote>", f"<p>The column is headed {heading}.</p>", "<p>The column reads “[Status]”.</p>")
        for body in (f"<blockquote>{heading}</blockquote>", "<p>He wrote “[Status]” there.</p>", "<q>[Status]</q>"):
            with self.subTest(body=body):
                self.assertIn("on line 1: it looks like a prompt of the template", self.notes(body))
        for body in (f"<h1>{heading}</h1>", "<p>Status: [Status]</p>", f"<blockquote>{heading}</blockquote><p>[Status]</p>"):
            with self.subTest(body=body):
                self.assertEqual(self.check(body)[0], 1)

    def test_id_with_a_page(self) -> None:
        """Q1585"""
        for word in ("Id., p. 3", "Id. p. 3", "Ib., s. 3", "Idem, 3"):
            with self.subTest(word=word):
                err = self.notes(sources("Record A", word, "Record B", word))
                self.assertIn("review the sources [2] on line 4, [4] on line 6: ", err)
                self.assertNotIn("keep one entry", err)
        for word in ("ID 12345", "Id. 12345", "ID: 12345", "Id. no. 12", "Idaho census, p. 3"):
            with self.subTest(word=word):
                self.assertIn("keep one entry", self.notes(sources(word, word)))

    def test_sic_settles_its_own_date(self) -> None:
        """Q1593"""
        def cell(text: str) -> str:
            return f'<table><tr><td class="d">{text}</td></tr></table>'

        for text in ("31 February 1879 [sic]; 9 December 2902", "9 December 2902; 31 February 1879 [sic]", "31 February 1879 [sic] / 9 December 2902"):
            with self.subTest(text=text):
                err = self.notes(cell(text))
                self.assertIn("9 December 2902 on line 1", err)
                self.assertNotIn("1879", err)
        self.assertIn("31 June 1879 on line 1, 9 December 2902 on line 1", self.notes(cell("31 June 1879 or 9 December 2902")))
        self.quiet(cell("31 February 1879 [sic]"), cell("31 February 1879 (sic!)"), cell("31 February 1879 in the book [sic]; 1 March 1879"))

    def test_names_with_one_beginning(self) -> None:
        """Q1597"""
        for name, text in (("Piotrowski Reed", "Piotr Mill → Jan Mill"), ("Janowska Reed", "Piotr Mill → Jan Mill")):
            with self.subTest(name=name):
                self.assertIn(STRANGER, self.notes(card("a", name) + table(row("a", text + " [1]"))))
        self.quiet(*(card("a", name) + table(row("a", text + " [1]")) for name, text in (
            ("Anna Kowalska", "Kowalski → Jan"), ("Piotr Reed", "ojciec Piotra Milla → Jan"), ("Jan Reed", "Ola → syn Jana"), ("Иван Петров", "Петрова → Ольга"))))

    def test_template_gives_no_new_note(self) -> None:
        """The new checks leave the report template as it was."""
        err = self.check(TEMPLATE)[1]
        for part in (LIVING, IDENTITY, SAME_PAIR, WORDED, SOLID, STRANGER, YOUNG, "holds no text", "no such day", "ends at", "color class"):
            self.assertNotIn(part, err)

    def test_speed_of_the_new_patterns(self) -> None:
        """Q1579 Q1586 Q1587 Q1590 Q1593 Q1594 Q1598"""
        start = time.process_time()
        for part in ("a", "[Status] ", "[Explain any doubts ", "PESEL ", "dna kit ", "PESEL 62031512345 ", "31 February ", "source 7 ", "[ 7 ] ", "[ 7, ", "\u2077 ", "act no ", "b. ", "12.", "→", "ibid ", "1995 ", "Mill -> "):
            text = part * (60_000 // len(part))
            self.check(f'{HEAD}<p>{text}</p><sup>{text}</sup><span class="tag ok">{text}</span>' + card("a", text, text, text)
                       + f'<table><tr><td class="d">{text}</td></tr><tr id="relationship-a"><td>{text}</td><td><span class="tag ok">Proven</span></td></tr></table><ol class="src"><li>{text}</li></ol>')
        self.assertLess(time.process_time() - start, 120)
        self.assertTrue(build_pdf.wrong_days("31 February 1879"))


if __name__ == "__main__":
    unittest.main()
