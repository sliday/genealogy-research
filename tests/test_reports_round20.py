"""Offline checks for the family copy of a report and for the chronology on a phone. All data is fictional."""
from __future__ import annotations

import re
import time

from scripts import build_pdf
from tests.test_files_round8 import TEMPLATE, Folder

PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000" "1f15c4890000000a49444154789c63000100000500010d0a2db4" "0000000049454e44ae426082")
NOW = time.localtime().tm_year
YOUNG, OLDER, LATE = NOW - 39, NOW - 66, NOW - 97  # Years of birth that stay in the last 110 years.
SEND = "Send these files with the copy, in the same folders:\n"


def page(*lines: str) -> str:
    """Give a report whose first line of text stands on line 2."""
    return "<!doctype html><html><head><meta charset='utf-8'><title>M</title></head><body>\n" + "\n".join(lines) + "\n</body></html>"


class Copies(Folder):
    def copy(self, *lines: str, name: str = "report") -> tuple[str, str, str]:
        """Make a family copy. Give its text, the output and the notes."""
        source, made = self.root / f"{name}.html", self.root / f"{name}-family.html"
        made.unlink(missing_ok=True)
        source.write_text(page(*lines), encoding="utf-8")
        code, out, err = self.run_tool(build_pdf, "--html", source, "--family-copy")
        self.assertEqual(code, 0, err)
        return made.read_text(encoding="utf-8"), out, err

    def file(self, name: str, data: bytes = b"text") -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


class TestFilesToSend(Copies):
    def test_files_that_travel_with_the_copy(self) -> None:
        """Q1888"""
        self.file("scans/act7.png", PNG)
        out = self.copy('<p><img src="scans/act7.png" alt="Act 7"> <a href="./scans/act7.png">Act 7</a></p>')[1]
        self.assertTrue(out.endswith(SEND + "  scans/act7.png\n"), out)
        for body in ("<p>Jan Mill, 1871</p>", '<p><a href="https://archive.example.org/7">Act 7</a> <a href="#a" id="a">a</a></p>'):
            with self.subTest(body=body):
                self.assertNotIn("Send these files", self.copy(body)[1])

    def test_size_of_the_copy_with_its_files(self) -> None:
        """Q1888"""
        self.file("scans/act7.pdf", b"%PDF-1.4\n" + b"0" * (2 << 20) + b"\n%%EOF\n")
        self.assertIn("  scans/act7.pdf\nTotal with the report: 2.0 MB.", self.copy('<p><a href="scans/act7.pdf">Act</a></p>')[1])

    def test_an_interview_is_not_on_the_list(self) -> None:
        """Q1888: a note says to check the consent first, so the list must not say "send it"."""
        self.file("interviews/talk.txt")
        out, err = self.copy('<p><a href="interviews/talk.txt">Talk</a></p>')[1:]
        self.assertIn("interviews/talk.txt on line 2: it may hold an interview", err)
        self.assertNotIn("Send these files", out)


class TestLinksToTheFullReport(Copies):
    def setUp(self) -> None:
        super().setUp()
        for name in ("report.html", "report.pdf", "REPORT.PDF", "report.md", "final-report.md", "scans/act7.pdf", "scans/report.pdf", "reporter.pdf", "report-2.pdf", "my file.pdf", "my file.html"):
            self.file(name, b"%PDF-1.4\n%%EOF\n" if name.endswith("pdf") else b"text")

    def test_the_copy_drops_them(self) -> None:
        """Q1887"""
        for address in ("report.pdf", "report.md", "./report.html#sources", "report.html", "REPORT.PDF", "report%2Epdf", "report.pdf?x=1", "scans/../report.pdf", "final-report.md", " report.pdf ", (self.root / "report.pdf").as_uri()):
            with self.subTest(address=address):
                text, out, err = self.copy(f'<p>See the <a class="x" href="{address}">notes</a>.</p>')
                self.assertIn('<p>See the <span class="x">notes</span>.</p>', text)
                self.assertIn("Hidden: 1 private detail and 0 comments.", out)
                self.assertNotIn("Send these files", out)
                self.assertEqual(err, "")
        self.assertIn("<span>a</span>", self.copy('<p><a href="my file.pdf">a</a></p>', name="my file")[0])

    def test_other_formats_of_the_report(self) -> None:
        """Q1887"""
        for ending in ("docx", "doc", "odt", "rtf", "txt"):
            self.file(f"report.{ending}", b"text")
            with self.subTest(ending=ending):
                text, out, _ = self.copy(f'<p><a href="report.{ending}">notes</a></p>')
                self.assertIn("<p><span>notes</span></p>", text)
                self.assertNotIn("Send these files", out)
                out, err = self.check_page("report-family.html", f'<p><a href="report.{ending}">a</a></p>')
                self.assertIn(f"report.{ending} on line 2", err)
                self.assertNotIn(f"report.{ending}", out)

    def test_other_links_stay(self) -> None:
        """Q1887"""
        self.file("reporter.docx", b"text")
        for address in ("scans/act7.pdf", "scans/report.pdf", "reporter.pdf", "reporter.docx", "report-2.pdf", "#top", "https://archive.example.org/report.pdf", "https://archive.example.org/report.html"):
            with self.subTest(address=address):
                text, out, err = self.copy(f'<p><a href="{address}">Act</a></p>')
                self.assertIn(f'<a href="{address}">Act</a>', text)
                self.assertEqual((err, "Hidden: 0 private details" in out), ("", True))

    def test_a_copy_of_a_copy(self) -> None:
        """Q1887"""
        self.file("report-family.pdf", b"%PDF-1.4\n%%EOF\n")
        text = self.copy('<p><a href="report.pdf">a</a> <a href="report-family.pdf">b</a></p>', name="report-family")[0]
        self.assertIn("<p><span>a</span> <span>b</span></p>", text)

    def check_page(self, name: str, *lines: str) -> tuple[str, str]:
        (self.root / name).write_text(page(*lines), encoding="utf-8")
        code, out, err = self.run_tool(build_pdf, "--html", self.root / name, "--check-only")
        self.assertEqual(code, 0, err)
        return out, err

    def test_check_of_a_copy_with_such_links(self) -> None:
        """Q1887"""
        out, err = self.check_page("report-family.html", '<p><a href="report.html">a</a></p>', '<p><a href="report.pdf">b</a>', '<a href="report.md">c</a> <a href="scans/act7.pdf">d</a></p>')
        self.assertEqual(len(err.splitlines()), 1, err)
        self.assertIn("report.html on line 2, report.pdf on line 3, report.md on line 4", err)
        self.assertEqual(out.partition("folders:\n")[2], "  scans/act7.pdf\n")

    def test_pages_that_stay_quiet(self) -> None:
        """Q1887"""
        for name, address in (("report.html", "report.pdf"), ("report.html", "report.md"), ("report-family.html", "scans/act7.pdf"), ("report-family.html", "report-family.html"), ("report-2.html", "report.pdf"), ("family.html", "report.pdf")):
            with self.subTest(name=name, address=address):
                self.assertEqual(self.check_page(name, f'<p><a href="{address}">a</a></p>')[1], "")


class TestLinesOfHiddenDetails(Copies):
    def lines(self, *body: str) -> str:
        out = self.copy(*body)[1]
        return re.search(r"Hidden: .*", out)[0].partition(" comment")[2].partition(". The report itself")[0].lstrip("s")

    def test_lines_of_what_the_copy_hid(self) -> None:
        """Q1891"""
        for body, found in (
                (("<p>Tel. 601 234 567</p>", "<p>a</p>", "<p>eva@example.org</p>"), "2, 4"),
                (("<p>Jan", "was a miller,", "passport no. AB1234567", "and /Users/eva/a.ged</p>"), "4, 5"),
                (('<p><a href="mailto:eva@example.org">a</a></p>', '<p data-phone="tel. 601 234 567">a</p>', '<p title="tel. 601 234 567">a</p>'), "2, 3, 4"),
                (("<p>Tel. 601", "234", "567</p>", "<p>[number] 7</p>", "<p>tel. 602 345 678, 603 456 789</p>"), "2, 6")):
            with self.subTest(body=body):
                self.assertEqual(self.lines(*body), f". The details were on lines {found}")
        self.assertEqual(self.lines("<p>a</p>", "<p>Tel. 601 234 567, eva@example.org</p>"), ". The details were on line 3")

    def test_each_line_is_named(self) -> None:
        """Q1891: a limit would hide the one line that the user needs."""
        self.assertEqual(self.lines(*["<p>eva@example.org</p>"] * 30), ". The details were on lines " + ", ".join(map(str, range(2, 32))))

    def test_nothing_hidden(self) -> None:
        """Q1891"""
        for body in ("<p>Film 004123456, [number] 7</p>", "<!-- a --><p>a</p>", '<p id="eva@example.org">c</p>'):
            with self.subTest(body=body):
                self.assertEqual(self.lines(body), "")


class TestRecentBirthYears(Copies):
    def noted(self, *lines: str) -> str:
        """Give the lines of the note about birth years."""
        found = re.findall(r"^Note: review the birth years? on lines? ([\d, ]+):", self.copy(*lines)[2], re.M)
        self.assertLessEqual(len(found), 1)
        return "".join(found)

    def test_birth_year_without_a_death(self) -> None:
        """Q1889"""
        self.assertEqual(self.noted("<p>a</p>", f"<p>Ola Borek, born {YOUNG}; her son Tim, born {NOW - 12}</p>", "<p>b</p>", f"<p>Photo from Eva (b. {OLDER}).</p>"), "3, 5")
        for text in (f"Eva (b. {OLDER})", f"Eva, b. <b>{OLDER}</b>", f"Eva was born in {OLDER}.", f"Eva, born about {OLDER}", f"Eva, born c. {OLDER}", f"Eva was born in Lipowa in {OLDER}.", f"Eva, born in New Mill, {OLDER}", f"Eva, ur. {OLDER}", f"Eva, ur. w {OLDER} r.",
                     f"Eva urodziła się w {OLDER} roku", f"Eva, geb. {OLDER}", f"Eva, geboren im Jahr {OLDER}", f"Ева, род. {OLDER}", f"Ева родилась в {OLDER} году", f"Ева, нар. {OLDER}", f"Ева, {OLDER} г.р.", f"Ева {OLDER} года рождения", f"Ева, {OLDER} р. н.", f"Eva, née en {OLDER}", f"Eva * {OLDER}", f"Eva (b. {OLDER}–)", f"Eva, born 05/{OLDER}",
                     f"Eva, born {OLDER}, her mother died {NOW - 30}", f"Jan, b. {LATE}–{NOW - 20}, and Eva, b. {OLDER}", f"Eva, born {OLDER}, died ?", f"Year of birth: {OLDER}", f"Eva. Birth year {OLDER}", f"Rok urodzenia: {OLDER}", f"Geburtsjahr: {OLDER}", f"Год рождения: {OLDER}", f"Рік народження: {OLDER}", f"Année de naissance : {OLDER}", f"Año de nacimiento: {OLDER}", f"Dzimšanas gads: {OLDER}",
                     f"Eva Mill ({OLDER}– )", f"Eva Mill ({OLDER}-)", f"Eva Mill ({OLDER}\u2014?)", f"Eva was born in Lipowa ({OLDER})", f"* {OLDER}", f"Eva Mill, * {OLDER} in Lipowa", f"Eva, born {OLDER}, in the census", f'<img src="data:image/png;base64,iVBORw0KGgo=" alt="Eva, b. {OLDER}">'):
            with self.subTest(text=text):
                self.assertEqual(self.noted(f"<p>{text}</p>"), "2")

    def test_years_that_stay_quiet(self) -> None:
        """Q1889"""
        for text in (f"{YOUNG} edition", f"born {YOUNG}, died {NOW - 30}", f"b. {LATE}–{NOW - 20}", "born 1861", f"Jan (b. {LATE}, d. {NOW - 20})", f"Jan (ur. {LATE}, zm. {NOW - 20})", f"Jan, ur. {LATE} r. w Lipowej, zm. {NOW - 20} r.", f"Jan, geb. {LATE}, gest. {NOW - 20}",
                     f"Ян, род. {LATE}, ум. {NOW - 20}", f"Ян, нар. {LATE}, пом. {NOW - 20}", f"* {LATE} † {NOW - 20}", f"Ян, {LATE} г.р., умер в {NOW - 20} году", "Ян, 1861 г.р.", f"Jan was born in {LATE} and died in {NOW - 20}.", f"Born to read, {YOUNG} edition", f"He was born in the mill; see the {YOUNG} book",
                     f"born in house {LATE}", f"Anna geb. Wilk, {YOUNG}", f"ur. akt {LATE}", f"the book was born, no. {LATE}", f"stillborn {OLDER}", f"Births {YOUNG}", f"Urodzenia {YOUNG}", f"Geburten {YOUNG}", f"Рождения {YOUNG}", f"born {NOW + 3}", f"Born in Lipowa, {OLDER} census", f"born in Lipowa ({OLDER} U.S. Census)", f"Year of birth: {LATE}, year of death: {NOW - 20}", f"Year of birth: {LATE}, died {NOW - 20}", f"Rok urodzenia: {LATE}, rok śmierci: {NOW - 20}", "Year of birth: 1861", "Jan Mill (1861– )",
                     f"Jan Mill ({LATE}–{NOW - 20})", f"the series ({OLDER}– )", f"see ({OLDER})", f"Year of birth: {OLDER}5", f"born {OLDER}5"):
            with self.subTest(text=text):
                self.assertEqual(self.noted(f"<p>{text}</p>"), "")

    def test_a_death_in_other_words_or_beside_the_birth(self) -> None:
        """Q1889: a death in the same sentence, row or heading ends the note. The second text of each pair has no death of this person."""
        dead, head = NOW - 30, "<tr><th>Name</th><th>Born</th><th>Died</th></tr>"
        for text, living in (
                (f"<p>Jan Borek, born {LATE}, executed {dead}</p>", f"<p>Jan Borek, born {LATE}, executed the will of his aunt</p>"),
                (f"<p>Jan Borek, born {LATE}, missing in action {dead}</p>", f"<p>Jan Borek, born {LATE}, missing in the census</p>"),
                (f"<p>Jan Borek, ur. {LATE}, rozstrzelany w {dead}</p>", f"<p>Jan Borek, ur. {LATE}, jego ojciec rozstrzelany w {dead}</p>"),
                (f"<p>Jan Borek (d. {dead}) was born in {LATE}</p>", f"<p>Jan Borek (d. ?) was born in {LATE}</p>"),
                (f"<p>Jan Borek died in {dead}; he was born in {LATE}</p>", f"<p>Jan Borek died in {dead}; Ewa Borek was born in {LATE}</p>"),
                (f"<p>Jan Borek ({LATE}–{dead}) was born in {LATE}</p>", f"<p>Jan Borek ({LATE}–{dead}), his sister born in {OLDER}</p>"),
                (f"<table><tr><td>Jan Borek</td><td>born {LATE}</td><td>died {dead}</td></tr></table>", f"<table><tr><td>Jan Borek</td><td>born {LATE}</td><td>died ?</td></tr></table>"),
                (f"<table><tr><td>Jan Borek</td><td>born {LATE}</td><td>Lipowa</td><td>died {dead}</td></tr></table>", f"<table><tr><td>Jan Borek</td><td>born {LATE}</td></tr><tr><td>Ewa Borek</td><td>died {dead}</td></tr></table>"),
                (f"<h3>Jan Borek ({LATE}–{dead})</h3><p>A miller.</p><p>Born in {LATE} in Lipowa.</p>", f"<h3>Jan Borek ({LATE}–{dead})</h3><p>A miller.</p><h3>Ewa Borek</h3><p>Born in {LATE} in Lipowa.</p>"),
                (f"<h2>Jan Borek ({LATE}–{dead})</h2><h3>Youth</h3><p>A miller.</p><p>Born in {LATE} in Lipowa.</p>", f"<h2>Jan Borek ({LATE}–{dead})</h2><p>A miller.</p><p>His son was born in {OLDER}.</p>"),
                (f"<table>{head}<tr><td>Jan Borek</td><td>{LATE}</td><td>{dead}</td></tr></table>", f"<table>{head}<tr><td>Jan Borek</td><td>{LATE}</td><td></td></tr></table>")):
            with self.subTest(text=text):
                self.assertEqual((self.noted(text), self.noted(living)), ("", "2"))

    def test_a_death_of_somebody_else(self) -> None:
        """Q1889: in doubt the note stays. The second text of each pair has the death of the same person, or no person."""
        dead, head = NOW - 30, "<tr><th>Name</th><th>Born</th><th>Died</th></tr>"

        def row(*cells: str, head: str = "") -> str:
            return f"<table>{head}<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr></table>"

        for text, quiet in (
                (row("Ewa Borek", f"born {OLDER}, act 5"), row("act 5", f"born {OLDER}, act 5")), (row("Ewa", f"ur. {OLDER}, akt 5"), row("", f"ur. {OLDER}, akt 5")),
                (f"<h3>Ewa Borek</h3><p>ur. {OLDER}, akt 5</p>", f"<h3>Births</h3><p>ur. {OLDER}, akt 5</p>"), (f"<p>Ewa Borek: ur. {OLDER}, akt 5</p>", f"<p>parish: ur. {OLDER}, akt 5</p>"),
                (row("Ewa Borek", f"born {LATE}", "Jan Borek", f"died {dead}"), row("Ewa Borek", f"born {LATE}", "Ewa Borek", f"died {dead}")),
                (row("Ewa", f"born {LATE}", "Jan", f"died {dead}"), row("Ewa", f"born {LATE}", "a miller", f"died {dead}")),
                (row("Ewa Borek", f"born {LATE}", "her husband", f"died {dead}"), row("Ewa Borek", f"born {LATE}", "Lipowa", f"died {dead}")),
                (row("Ewa Borek", f"born {LATE}, wife of Jan", f"died {dead}"), row("Ewa Borek", f"born {LATE} in Lipowa", f"died {dead}")),
                (row(f"Jan Borek ({LATE}–{dead})", "Ewa Borek", f"born {LATE}"), row(f"Jan Borek ({LATE}–{dead})", "a miller", f"born {LATE}")),
                (f"<h2>Jan Borek ({LATE}–{dead})</h2><h3>Ewa Nowak, wife</h3><p>Born in {LATE} in Radom.</p>", f"<h2>Jan Borek ({LATE}–{dead})</h2><h3>Early life</h3><p>Born in {LATE} in Radom.</p>"),
                (f"<h2>Jan Borek ({LATE}–{dead})</h2><h3>Ewa</h3><p>Born in {LATE} in Radom.</p>", f"<h2>Jan Borek ({LATE}–{dead})</h2><h3>Jan in Radom</h3><p>Born in {LATE} in Radom.</p>"),
                (f"<h2>Jan Borek ({LATE}–{dead})</h2><p>Ewa Nowak lived here.</p><p>Born in {LATE} in Radom.</p>", f"<h2>Jan Borek ({LATE}–{dead})</h2><p>He lived here.</p><p>Born in {LATE} in Radom.</p>"),
                (f"<p>Ewa Borek, born {LATE}, granddaughter of Jan, executed in {dead}</p>", f"<p>Ewa Borek, born {LATE} in the town of Lipowa, executed in {dead}</p>"),
                (f"<p>Ewa Borek, ur. {LATE}, wnuczka Jana, zm. {dead}</p>", f"<p>Ewa Borek, ur. {LATE}, zm. {dead}</p>"),
                (f"<p>Ewa Borek, granddaughter of Jan (d. {dead}), was born in {LATE}</p>", f"<p>Ewa Borek (d. {dead}) was born in {LATE}</p>"),
                (f"<p>Jan died in {dead}; she was born in {LATE}</p>", f"<p>Ewa died in {dead}; she was born in {LATE}</p>"),
                *((row("Ewa", str(LATE), f"{word} 2020", head=head), row("Ewa", str(LATE), cell, head=head)) for word, cell in
                  (("living in", str(dead)), ("alive", f"{dead} in Radom"), ("żyje", f"3 May {dead}"), ("lebt", f"c. {dead}"), ("жив в", f"{dead} г."), ("vive", f"{dead}, Radom"), ("not before", f"died {dead}"))),
                (row("Ewa", f"born {LATE}", "living in 2020", head=head), row("Ewa", f"born {LATE}", str(dead), head=head)),
                (row("Ewa Borek", str(LATE), "Jan Borek", str(dead), head="<tr><th>Name</th><th>Born</th><th>Husband</th><th>Died</th></tr>"), row("Ewa Borek", str(LATE), "Nowa Wola", str(dead), head="<tr><th>Name</th><th>Born</th><th>Place</th><th>Died</th></tr>")),
                (f"<p>Ewa Borek ({LATE} – living 2020), born {LATE}</p>", f"<p>Ewa Borek ({LATE} – {dead}), born {LATE}</p>")):
            with self.subTest(text=text):
                self.assertEqual((self.noted(text), self.noted(quiet)), ("2", ""))

    def test_years_of_no_single_person(self) -> None:
        """Q1889"""
        for text, person in ((f"Records of people born after {LATE} are closed", f"Ola Borek, born after {LATE}"), (f"ur. {OLDER}, akt 5", f"Jan Borek, ur. {OLDER}, akt 5"), (f"Radom Gazette ({OLDER}– )", f"She led the museum. Ola Borek ({OLDER}– )"),
                             (f"The club was born in {OLDER}", f"The girl was born in {OLDER}"), (f"Those born in {OLDER} were called up", f"Her three children, born {OLDER}")):
            with self.subTest(text=text):
                self.assertEqual((self.noted(f"<p>{text}</p>"), self.noted(f"<p>{person}</p>")), ("", "2"))

    def test_more_forms_of_a_birth_year(self) -> None:
        """Q1889: the second text of each pair tells of a dead person or of no person."""
        row = "<table><tr><th>Name</th><th>{}</th></tr><tr><td></td><td>{}</td></tr></table>"
        for text, quiet in ((f"<p>Ewa Borek urodziła się w Radomiu w {OLDER} roku</p>", f"<p>Ewa Borek urodziła się w Radomiu w {OLDER} roku, zm. {NOW - 20}</p>"), (f"<p>Ewa Borek, born May {OLDER}</p>", f"<p>Ewa Borek, born May 1861</p>"),
                            (f"<p>Ewa Borek ({OLDER}–living)</p>", f"<p>Ewa Borek ({OLDER}–{NOW - 20})</p>"), (f"<p>Eva Borek, nata nel {OLDER}</p>", f"<p>Eva Borek, nata nel {LATE}, morta nel {NOW - 20}</p>"),
                            (row.format("Born", OLDER), row.format("Year", OLDER)), (row.format("Rok urodzenia", f"ok. {OLDER}"), row.format("Born", 1861))):
            with self.subTest(text=text):
                self.assertEqual((self.noted(text), self.noted(quiet)), ("2", ""))

    def test_one_cause_gives_one_note(self) -> None:
        """Q1889: the older notes name a full date and the years of a family card."""
        err = self.copy(f"<p>Eva was born on 3 May {OLDER}.</p>", f'<a class="person-card" href="#a" id="a"><bdi class="person-name">Ola</bdi><span class="person-years">b. {YOUNG}</span></a>')[2]
        self.assertEqual(len(re.findall("^Note: ", err, re.M)), 1, err)
        self.assertIn(" on lines 2, 3: ", err)
        self.assertEqual(self.noted(f"<p>Eva was born on 3 May {OLDER}. Her brother Olaf (b. {YOUNG})</p>"), "2")

    def test_the_full_report_gives_no_such_note(self) -> None:
        """Q1889"""
        self.quiet(page(f"<p>Ola Borek, born {YOUNG}</p>", f'<p title="Eva (b. {OLDER})">Eva (b. {OLDER})</p>'))

    def test_long_texts_stay_fast(self) -> None:
        """Q1889, Q1891"""
        for unit in (f"born {YOUNG} ", f"{YOUNG} ", "born in ", f"born in Lipowa Nowa Wola {YOUNG}, ", "b. ", "born " + "A" * 50, "born in " + " " * 50, "eva@example.org\n", "* ", "b", "Year of birth: ", f"Eva ({YOUNG}-", "Eva (" + " " * 50, f"born in Lipowa ({YOUNG} ", f"born {YOUNG}\0", f"Eva ({LATE}–{NOW - 20})\0born {LATE}\0", f"born {YOUNG}, akt ", f"born {YOUNG}, akt 5\0", f"<h2>Jan ({LATE}–{NOW - 20})</h2><p>born {LATE}", f"<table><tr><td>Ewa<td>born {YOUNG}<td>a", f"<td>born {YOUNG}", "Ewa " * 9 + f"({YOUNG}– )"):
            text, start = unit * (100_000 // len(unit)), time.process_time()
            build_pdf.birth_year_places(text)
            build_pdf.FamilyCopy(f"<p>{text}</p>")
            self.assertLess(time.process_time() - start, 5, unit)


class TestChronologyOnAPhone(Folder):
    def test_the_grade_needs_no_scrolling(self) -> None:
        """Q1900"""
        phone = TEMPLATE[TEMPLATE.index("@media(max-width:600px)"):]
        phone = phone[:phone.index("\n}")]
        rest = TEMPLATE.replace(phone, "")
        table = re.search(r'aria-label="Chronology table"><table class="([\w ]+)">', TEMPLATE)
        self.assertEqual(table and table[1], "chronology")
        self.assertRegex(phone, r"(?m)^ [^\n{]*\.chronology \{ min-width:0; table-layout:fixed; \}")
        self.assertLess(phone.index("table { min-width:560px; }"), phone.index(".chronology"))
        self.assertNotIn(".chronology", rest)  # The desktop and print keep their look.
        for name in ("Family members", "Documents", "Negative searches", "Places"):
            self.assertIn(f'aria-label="{name} table"><table>', TEMPLATE)

    def test_the_word_before_a_hidden_number(self) -> None:
        """Q1890"""
        for text, clean in (("Paszport nr 123456 z 1913", "Paszport nr [number] z 1913"), ("WhatsApp +48 601 234 567", "WhatsApp [number]"), ("Social Security number 123-45-6789 of Leon", "Social Security number [number] of Leon"),
                            ("Paszport AB 1234567", "Paszport [number]"), ("passport no. AB1234567", "passport no. [number]"), ("PESEL (85010112345)", "PESEL ([number])"), ("Telefon (601) 234 567", "Telefon [number]"),
                            ("23andMe kit 1234567", "23andMe kit [number]"), ("GEDmatch kit A123456", "GEDmatch kit [number]"), ("Codice fiscale: RSSMRA80A01H501U", "Codice fiscale: [number]"),
                            ("telefon 601 234 567, 602 345 678 or 603 456 789", "telefon [number], [number] or [number]"), ("WhatsApp 601 234 567 602 345 678", "WhatsApp [number]"), ("PESEL 601 234 567 602 345 678 603", "PESEL [number]"), ("phone of my aunt: 601 234 567 602 345 678 603", "phone of my aunt: [number]"), ("Telefon +49 171 123456789 1913", "Telefon [number] 1913"),
                            ("Telefon mojej mamy: 601 234 567", "Telefon mojej mamy: [number]"), ("+48 601 234 567", "[number]"), ("call 555-123-4567", "call [number]"),
                            # A short word goes with its number, as before.
                            ("Tel. 601 234 567", "[number]"), ("act CPF 123.456.789-09", "act [number]"),
                            # Letters that touch the digits belong to the number.
                            ("Passport: N0123456", "Passport: [number]"), ("Passport no. N1234567", "Passport no. [number]"), ("Passport: M0123456", "Passport: [number]"), ("Passport: AB1234567", "Passport: [number]"), ("Passport ID: X-123456", "Passport ID: [number]"),
                            ("Passport No. 1234567", "Passport No. [number]"), ("Book No. 12, page 4", "Book No. 12, page 4"), ("Viber +48 601 234 567 602 345 678", "Viber [number]"), ("Viber +48 601 234 567", "Viber [number]"),
                            ("Paszport z 12.03.1912", "Paszport z 12.03.1912"), ("Film 004123456", "Film 004123456"), ("Telefon\n601 234 567\nb", "Telefon [number]\n\nb")):
            with self.subTest(text=text):
                self.assertEqual(build_pdf.without_private(text), clean)

    def test_no_internal_sign_stays(self) -> None:
        """Q1890"""
        for word in ("", "Viber", "WhatsApp", "Telefon", "Tel.", "PESEL", "passport no.", "Signal:", "call"):
            for number in ("+48 601 234 567", "601 234 567", "1234567", "85010112345", "555-123-4567", "+49 171 123456789"):
                for rest in ("", " 602 345 678", " 602 345 678 603 456 789", ", 602 345 678", "\n602 345 678", " or 555-123-4567", " 1913"):
                    text = build_pdf.without_private(f"{word} {number}{rest}")
                    self.assertNotRegex(text, "[\ufdd0-\ufdef\U000f0000-\U0010ffff]", (word, number, rest))
