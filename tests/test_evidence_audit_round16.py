"""Audit fictional registers and reports for the sixteenth review."""
import io
import re
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import evidence_audit as audit
from tests.test_evidence_audit_round15 import Case as BaseCase

CHRONOLOGY = "| Date (as written + calendar) | Normalized Date | Event and status | Place | Person ID | Artifacts |"


class Case(BaseCase):
    def table(self, header, *rows):
        self.report("\n".join(["# Report", "", header, "|" + "---|" * (header.count("|") - 1), *rows, ""]))

    def page(self, header, *rows):
        """Write the same table as report.html, with one row on each line."""
        def cells(line, tag):
            return "".join(f"<{tag}>{cell.strip()}</{tag}>" for cell in line.strip("|").split("|"))

        self.report("\n".join(["<h2>Table</h2>", "<table>", f"<tr>{cells(header, 'th')}</tr>", *(f"<tr>{cells(row, 'td')}</tr>" for row in rows), "</table>"]), "report.html")

    def each_quiet(self, act, *values):
        for value in values:
            with self.subTest(value=value):
                act(value)
                self.quiet()

    def dated(self, *days):
        for artifact, day in zip(self.artifacts, days):
            artifact["record_date"] = day


class TestDates(Case):
    def test_death_or_marriage_after_its_records(self):
        """Q1533"""
        for kind in ("death", "burial", "marriage", "wedding", "cremation"):
            with self.subTest(kind=kind):
                self.dated("1901-06-10", "1901-06-10")
                self.event("10 June 1911", "1911-06-10", kind=kind)
                text = self.one(f"^E-1: {kind} of 1911-06-10 rests only on records from before it")
                self.assertIn("A-1 (1901-06-10)", text)
                for days in (("1901-06-10", "1911-06-12"), ("1901-06-10", ""), ("1911", "1911"), ("1911-05-29", "1911-05-29"), ("1901-06-10", "about 1912")):
                    self.dated(*days)
                    self.quiet()
        self.dated("1901-06-10", "1901-06-10")
        self.event("before 1911", "1911", kind="death")
        self.quiet()
        for words in ("banns", "Marriage licence", "księga zapowiedzi", "брачный обыск", "книга оголошень", "Aufgebot", "engagement notice", "marriage contract"):
            with self.subTest(words=words):
                self.artifacts[0]["source_type"] = words
                self.event("10 June 1911", "1911-06-10", kind="marriage")
                self.quiet()
        # Banns prove no death.
        self.event("10 June 1911", "1911-06-10", kind="death")
        self.one("^E-1: death of")

    def test_record_dates_of_a_spreadsheet(self):
        """Q1537"""
        self.dated("3/27/1869", "27.03.1869")
        text = self.note(r"^artifact-register\.csv: .*A-1 \(3/27/1869\), A-2 \(27\.03\.1869\).*YYYY-MM-DD")
        self.assertIn("record_date", text)
        for day in ("1869", "1869-03", "1869-03-27", "", "27 marca 1869", "27 марта 1869", "27 березня 1869", "27. März 1869", "about 1869", "1869-1871", "unknown"):
            with self.subTest(day=day):
                self.dated(day, day)
                self.silent()

    def test_claim_with_another_date_than_its_event(self):
        """Q1543"""
        self.family()
        self.claim.update(subject_person_ids="P-1")

        def says(text, written="28 May 1911", calendar="Julian", day="1911-06-10", kind="death"):
            self.claim["claim_text"] = text
            self.event(written, day, calendar, kind)

        for text in ("Jan Kowalski died on 10 June 1912", "Jan Kowalski zmarł 10 czerwca 1912", "Jan Kowalski, son of Piotr, died on June 10, 1912", "On 10 June 1912 Jan Kowalski died",
                     "Jan Kowalski died on 10.06.1912", "Jan Kowalski died on 11 June 1911", "Ян Ковальский умер 10 июня 1912 г.", "Ян Ковальський помер 10 червня 1912", "Jan Kowalski starb am 10. Juni 1912"):
            with self.subTest(text=text):
                says(text)
                found = self.one(r"^C-1: claim_text gives 191\d-06-1\d, but E-1 in event-register\.csv has 1911-06-10")
                self.assertNotIn("Kowalski", found)
        for text in ("Jan Kowalski died on 10 June 1911", "Jan Kowalski died on 28 May 1911", "Jan Kowalski died in 1912", "Jan Kowalski died about 10 June 1912", "Jan Kowalski died before 10 June 1912",
                     "Jan Kowalski was born on 3 May 1870 and died in 1911", "Jan Kowalski did not die on 10 June 1912", "The act of 12 June 1911 says that Jan Kowalski died",
                     "Jan Kowalski died; the death was registered on 12 June 1911", "Jan Kowalski died on 10 or 12 June 1912", "The wife of Jan Kowalski died on 10 June 1912", "Akt z 12 czerwca 1911: Jan zmarł",
                     "Запись от 12 июня 1911: Ян умер", "Eintrag vom 12. Juni 1911: Jan ist gestorben", "Запис від 12 червня 1911: Ян помер", "Jan Kowalski lived in Vale on 10 June 1912", "",
                     "An online tree says that Jan Kowalski died on 10 June 1912", "A namesake, Jan Kowalski, died on 10 June 1912", "Według indeksu Jan zmarł 10 czerwca 1912", "По индексу Ян умер 10 июня 1912",
                     "Згідно з індексом Ян помер 10 червня 1912", "Laut Index starb Jan am 10. Juni 1912"):
            with self.subTest(text=text):
                says(text)
                self.quiet()
        # A register with the Julian day in the claim, and one with the Gregorian day.
        says("Jan Kowalski was born on 15 March 1879", "3 March 1879", "Julian", "1879-03-15", "birth")
        self.quiet()
        says("Jan Kowalski was born on 27 March 1889", "27 March 1879", "Gregorian", "1879-03-27", "birth")
        self.one("^C-1: claim_text gives 1889-03-27")
        # Two events of one claim leave open which one the text means.
        self.write("event-register.csv", *(dict(event_id=f"E-{n}", person_ids="P-1", event_type="birth", date_as_written="1879", date_sorted="1879", claim_ids="C-1", status="Probable") for n in (1, 2)))
        self.quiet()

    def test_more_forms_of_a_written_date(self):
        """Q1546"""
        for text in ("die 15 Julii 1879", "Tuesday, 15 July 1879", "15ten Juli 1879", "1879 m. liepos 15 d.", "addì 15 luglio 1879", "1879. gada 15. jūlijs", "Dienstag, den 15. Juli 1879",
                     "wtorek, 15 lipca 1879", "вторник, 15 июля 1879 г.", "вівторок, 15 липня 1879", "mardi 15 juillet 1879", "Tuesday, July 15, 1879", "die 15 mensis Julii anno 1879",
                     "1879 metų liepos 15 dienos", "den 15ten Juli 1879", "Tues. 15 July 1879", "1879. gada 15. jūlijā"):
            with self.subTest(text=text):
                self.event(text, "1879-06-15")
                self.one("^E-1: date_sorted 1879-06-15 has another month")
                self.event(text, "1879-07-15")
                self.quiet()
        for text, day in (("die 15 xyz 1879", "1879-06-15"), ("15 birželio 1879", "1879-06-15"), ("1879 m. gruodžio 15 d.", "1879-12-15"), ("1879 m. kovo 15 d.", "1879-03-15"),
                          ("1879 m. rugsėjo 15 d.", "1879-09-15"), ("market, 15 July 1879 or later", "1879-06-15"), ("Vale 15 of 1879", "1879-06-15")):
            with self.subTest(text=text):
                self.event(text, day)
                self.quiet()

    def test_birth_estimate_against_the_birth_event(self):
        """Q937"""
        def estimate(text):
            self.people(dict(person_id="P-1", living_status="deceased", birth_estimate=text))

        self.event("15 March 1879", "1879-03-15")
        for text in ("1850", "about 1850", "c. 1850", "ok. 1850", "1850-03-02", "1890"):
            with self.subTest(text=text):
                estimate(text)
                self.assertIn("E-1", self.one(r"^P-1: birth_estimate gives 18[59]0, but E-1 .* 1879-03-15"))
        for text in ("about 1880", "1880", "1884", "", "before 1850", "после 1850", "do 1850", "vor 1850", "1850-1880", "1850s", "1850/80", "unknown", "5639", "about 1872"):
            with self.subTest(text=text):
                estimate(text)
                self.quiet()
        estimate("1850")
        self.event("15 March 1879", "1879-03-15", status="Possible")
        self.assertEqual([w for w in self.check()[1] if "birth_estimate" in w], [])
        self.event("15 March 1879", "1879-03-15", person_ids="P-1; P-2")
        self.assertEqual([w for w in self.check()[1] if "birth_estimate" in w], [])


class TestProof(Case):
    def test_event_that_rests_on_records_about_others(self):
        """Q1534"""
        self.family()
        self.claim.update(subject_person_ids="P-1")
        self.artifacts[2]["person_ids"] = "P-4"

        def row(records="A-3", notes="", **more):
            self.event("10 June 1911", "1911-06-10", kind="death", artifact_ids=records, notes=notes, status="Probable", **more)

        row()
        text = self.one(r"^E-1: status 'Probable' rests only on records about other people: A-3 \(about P-4\)")
        self.assertIn("notes", text)
        self.assertNotIn("rationale", text)
        self.each_quiet(row, "A-1", "A-3; A-1", "")
        row(notes="A-3 names P-1 as the brother who died the same day.")
        self.quiet()
        for people in ("P-4; P-1", "", "P-99"):
            self.artifacts[2]["person_ids"] = people
            row()
            self.assertEqual([w for w in self.check()[1] if "other people" in w], [])
        # The claim gives the message. The event does not repeat it.
        self.artifacts[2]["person_ids"] = "P-4"
        row()
        self.one("^C-1: .*other people", dict(self.claim, artifact_ids="A-3", status="Probable"))

    def test_grandparent_entered_as_a_parent(self):
        """Q1545"""
        def line(role="biological", *more, **change):
            self.ties(dict(person_a_id="P-2", person_b_id="P-1"), dict(person_a_id="P-1", person_b_id="P-5"),
                      dict(person_a_id="P-2", person_b_id="P-5", biological_legal_household=role, **change), *more)

        line()
        text = self.one("^R-3, R-2 and R-1: P-2 is recorded as a biological parent of P-5 and of P-1, who is also a biological parent of P-5")
        self.assertIn("grandparent", text)
        self.each_quiet(line, "adoptive", "step", "foster", "legal")
        line(status="Disproven")
        self.quiet()
        # With the other parent in the register, the count of parents gives the only message.
        line("biological", dict(person_a_id="P-3", person_b_id="P-5"))
        text = self.one("P-5 has 3 established biological parents")
        self.assertIn("P-2 is also a biological parent of P-1", text)
        self.ties(dict(person_a_id="P-2", person_b_id="P-1"), dict(person_a_id="P-1", person_b_id="P-5"), dict(person_a_id="P-3", person_b_id="P-5"))
        self.quiet()

    def test_link_and_event_of_an_unresolved_claim(self):
        """Q1544"""
        fallen = dict(self.claim, artifact_ids="A-1", status="Unresolved", rationale="The act is torn.")

        def rows(link="A-1", event="A-1", rationale="One act.", notes="", status="Probable"):
            self.ties(dict(claim_ids="C-1", supporting_artifact_ids=link, status=status, rationale=rationale))
            self.event("1879", "1879", artifact_ids=event, notes=notes, status="Probable")

        rows()
        self.one(r"^R-1 and E-1: status Probable rests on the same artifacts as C-1 \(Unresolved\)", fallen)
        rows(link="A-2")
        self.one("^E-1: status Probable", fallen)
        rows(event="A-2")
        self.one("^R-1: status Probable", fallen)
        for change in (dict(link="A-2", event="A-2"), dict(link="A-1; A-2", event="A-1; A-2"), dict(rationale="C-1 is about the date only.", notes="C-1 is about the father only.")):
            with self.subTest(change=change):
                rows(**change)
                self.quiet(fallen)
        # Two independent chains can carry the rows without the claim.
        rows(link="A-1; A-2", event="A-1; A-2")
        self.quiet(dict(fallen, artifact_ids="A-1; A-2"))
        rows()
        self.quiet(dict(fallen, status="Probable"))
        self.quiet(dict(fallen, status="Possible"))

    def test_link_that_cites_the_claim_of_another_pair(self):
        """Q1535"""
        self.family()
        own = dict(self.claim, subject_person_ids="P-1; P-3", claim_text="Piotr Kowalski was the father of Jan Kowalski", artifact_ids="A-1", status="Probable")
        other = dict(own, claim_id="C-2", subject_person_ids="P-4; P-1", claim_text="Jan Kowalski was the father of Tomasz Kowalski")

        def link(cids, **more):
            self.ties(dict(dict(person_a_id="P-3", person_b_id="P-1", claim_ids=cids, status="Probable", supporting_artifact_ids="A-1"), **more),
                      dict(person_a_id="P-1", person_b_id="P-4", claim_ids="C-2", status="Probable", supporting_artifact_ids="A-1"))

        link("C-2")
        self.one("^R-1: cites C-2, which is about P-1 and P-4, the people of R-2", own, other)
        for cids in ("C-1", "C-1; C-2", ""):
            with self.subTest(cids=cids):
                link(cids)
                self.quiet(own, other)
        link("C-2")
        for text in ("Jan Kowalski, son of Piotr Kowalski, was the father of Tomasz Kowalski", "Jan (P-1), son of P-3, was the father of P-4"):
            self.quiet(own, dict(other, claim_text=text))
        link("C-2", rationale="C-2 names Piotr as the grandfather.")
        self.quiet(own, other)
        link("C-2", status="Disproven")
        self.quiet(own, other)
        self.ties(dict(person_a_id="P-3", person_b_id="P-1", claim_ids="C-2", status="Probable", supporting_artifact_ids="A-1"))
        self.quiet(own, other)


class TestReport(Case):
    def setUp(self):
        super().setUp()
        self.family()
        self.claim.update(status="Probable", subject_person_ids="P-1")
        self.event("15 March 1879", "1879-03-15", status="Probable")

    def search(self, *results):
        self.write("search-log.csv", *(dict(search_id=f"S-{n}", result_status=result, artifact_ids="A-1" if result == "found" else "", query="Kowalski", blocker="login" if result == "blocked" else "")
                                       for n, result in enumerate(results, 1)))

    def test_search_results(self):
        """Q1591"""
        header = "| Search Scope | Result | Coverage / Blocker | Next Step |"

        def row(result, scope="S-1 Dalewo births 1879"):
            self.table(header, f"| {scope} | {result} | index | none |")

        self.search("found", "not-found", "partial")
        for result in ("not-found", "Not found", "**not-found**", "negative", "blocked: login", "nothing found"):
            with self.subTest(result=result):
                row(result)
                self.one(r"^final-report\.md:5: S-1 is .* in report, but 'found' in search-log\.csv")
        self.each_quiet(row, "found", "Found (index)", "**found**", "nie znaleziono", "не найдено", "не знайдено", "nicht gefunden", "", "not found in the index; found in the scans", "see S-2", "two acts")
        row("not-found", "S-2 Dalewo")
        self.quiet()
        row("negative", "S-2 Dalewo")
        self.quiet()
        for scope in ("Dalewo births", "S-1, S-2", "microfilm S-9999"):
            row("not-found", scope)
            self.assertEqual(self.check()[1], [])
        self.table("| Search Scope | Coverage | Next Step |", "| S-1 | not-found | x |")
        self.quiet()
        # Two wrong rows give two messages.
        self.table(header, "| S-1 | not-found | x | y |", "| S-2 | found | x | y |", "| S-3 | partial | x | y |")
        self.assertEqual([w[:22] for w in self.check()[1]], ["final-report.md:5: S-1", "final-report.md:6: S-2"])

    def test_heading_with_a_grade_after_its_bracket(self):
        """Q1554"""
        for heading in ("### Birth of Jan (C-1): {}", "### Birth of Jan [C-1]: {}", "### Birth of Jan (C-1) — {}", "### Birth of Jan (C-1): **{}**", "### Birth of Jan (**C-1**): {}"):
            with self.subTest(heading=heading):
                self.report(heading.format("Possible") + "\n")
                errors = self.check()[0]
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("C-1 is 'Possible' in report, but 'Probable' in register", errors[0])
                self.report(heading.format("Probable") + "\n")
                self.quiet()
        for heading in ("### C-1 birth: is it possible", "### Birth of Jan (C-1): is it possible", "### Narodziny Jana (C-1): akt", "### Рождение (C-1): запись", "### Народження (C-1): запис",
                        "### Geburt (C-1): Eintrag", "### Birth (C-1): old status: Possible"):
            with self.subTest(heading=heading):
                self.report(heading + "\n")
                self.quiet()

    def kin(self, cell, evidence="Act", item="R-1", **link):
        self.ties(dict(dict(person_a_id="P-3", person_b_id="P-1", supporting_artifact_ids="A-1", status="Probable"), **link))
        self.report(f"<h2>Kinship</h2>\n<table>\n<tr><th>Relationship</th><th>Evidence</th><th>Status</th></tr>\n<tr><td>{cell}</td><td>{evidence}</td>"
                    f'<td>{item} <span class="tag">Probable</span></td></tr>\n</table>\n', "report.html")

    def test_kinship_rows_of_a_page(self):
        """Q1589"""
        self.kin("Jan Kowalski → Piotr Kowalski")
        self.one(r"^report\.html:4: R-1 .*other direction.*P-3 parent-of P-1")
        self.kin("Pawel Kos → Jan Kowalski")
        text = self.one(r"^report\.html:4: R-1 .*P-3")
        self.assertNotIn("Kos", text)
        self.kin("Tomasz Kowalski → Jan Kowalski")
        self.one(r"^report\.html:4: R-1 .*P-3")
        self.kin("Piotr Kowalski → Pawel Kos")
        self.one(r"^report\.html:4: R-1 .*P-1")
        self.kin("P-1 -&gt; P-3")
        self.one(r"^report\.html:4: R-1 .*other direction")
        for cell in ("Piotr Kowalski → Jan Kowalski", "Piotr Kowalski (b. 1850) → Jan Kowalski, 1879", "Пётр Ковальский → Ян Ковальский", "Петро Ковальський → Ян", "Peter Kowalski → Johann Kowalski",
                     "Piotr → Jan", "Father → Subject", "Kowalski, Piotr → Kowalski, Jan", "P-3 → P-1", "PIOTR KOWALSKI → JAN KOWALSKI", "Jan Kowalski (son) → Piotr Kowalski (father)",
                     "Piotr Kowalski → Jan Kowalski → Tomasz Kowalski", "Jan Kowalski", "Piotra Kowalskiego → Jana Kowalskiego"):
            with self.subTest(cell=cell):
                self.kin(cell)
                self.quiet()
        for cell in ("Piotr Kowalski → Jan Kowalski", "Jan Kowalski → Piotr Kowalski"):
            self.kin(cell, relationship_type="spouse-of", biological_legal_household="legal")
            self.quiet()
        self.kin("Jan Kowalski → Piotr Kowalski", relationship_type="child-of")
        self.assertEqual([w for w in self.check()[1] if w.startswith("report.html")], [])

    def test_name_of_another_person_beside_an_id(self):
        """Q1556"""
        header = "| Person ID | Names | Dates |"

        def row(name, pid="P-1", head=header):
            self.table(head, f"| {pid} | {name} | 1850-1911 |")

        for name in ("Piotr Kowalski", "**Piotr Kowalski**", "PIOTR KOWALSKI", "Kowalski, Piotr", "Piotr Kowalski / Peter"):
            with self.subTest(name=name):
                row(name)
                self.assertNotIn("piotr", self.one(r"^final-report\.md:5: P-1 stands beside the name of P-3").casefold())
        self.each_quiet(row, "Jan Kowalski", "Jan KOWALSKI", "Johann Kowalski", "Ян Ковальский", "Ян Ковальський", "Kowalski, Jan", "Jan Kowalski / Piotr Kowalski", "Jan Kowalski (son of Piotr Kowalski)",
                        "Son of Piotr Kowalski", "Jana Kowalskiego", "", "Jan")
        for head in ("| Person ID | Father | Dates |", "| Person ID | Ojciec | Dates |", "| Person ID | Отец | Dates |", "| Person ID | Vater | Dates |", "| Person ID | Name of the father | Dates |",
                     "| Person ID | Same person as | Dates |"):
            with self.subTest(head=head):
                row("Piotr Kowalski", head=head)
                self.quiet()
        row("Piotr Kowalski", "P-1, P-3")
        self.quiet()
        # A namesake, and a second name of the same person.
        self.people(dict(person_id="P-1", living_status="deceased", preferred_label="Jan Kowalski", names_as_written="Piotr Kowalski"), dict(person_id="P-3", living_status="deceased", preferred_label="Piotr Kowalski"))
        row("Piotr Kowalski")
        self.quiet()

    def dates(self, day="1879-03-15", written="15 March 1879", what="Birth [C-1: Probable]", person="P-1", records="A-1", write=None):
        (write or self.table)(CHRONOLOGY, f"| {written} | {day} | {what} | Vale | {person} | {records} |")

    def test_chronology_of_a_page(self):
        """Q1532"""
        self.dates("1897-03-15", "", write=self.page)
        text = self.one(r"^report\.html:4: the row for C-1 gives 1897-03-15, but E-1 in event-register\.csv has 1879-03-15")
        self.dates("1897-03-15", "")
        (self.case / "report.html").unlink()
        self.assertEqual(self.one("^final").replace("final-report.md:5", "report.html:4"), text)
        (self.case / "final-report.md").unlink()
        self.dates(write=self.page)
        self.silent()
        self.assertNotIn("only the grades", self.run_text()[1])
        self.page("| Claim ID | Claim | Status | Supporting Artifacts |", "| C-1 | x | Probable | A-3 |")
        self.one(r"^report\.html:4: C-1 stands beside A-3")
        self.page("| Claim ID | Claim | Status | Supporting Artifacts |", "| C-1 | x | Probable | A-1 |", "| | | | |")
        self.silent()
        # A section about earlier versions, and a subsection of it, stay out.
        self.dates("1897-03-15", "", write=self.page)
        page = (self.case / "report.html").read_text(encoding="utf-8")
        for title, found in (("<h2>Old versions</h2>\n<h3>Table</h3>", 0), ("<h1>Family history</h1><h2>Table</h2>", 1), ("<h1>The history of a family</h1><h2>Table</h2>", 1)):
            with self.subTest(title=title):
                self.report(page.replace("<h2>Table</h2>", title), "report.html")
                self.assertEqual(len(self.check()[1]), found)

    def test_written_date_against_the_normalized_date(self):
        """Q1551"""
        self.write("event-register.csv")
        for written, day in (("28 мая 1911 (Gregorian)", "1911-06-10"), ("15 марта 1897 (Julian)", "1879-03-27"), ("27 March 1897 (Gregorian)", "1879-03-27"), ("27 March 1897", "1879-03-27"),
                             ("27 marca 1879 [gregoriański]", "1879-04-27"), ("28 мая 1911 (Julian)", "1911-05-28"), ("27 березня 1897, Gregorian", "1879-03-27"), ("27. März 1897 (gregorianisch)", "1879-03-27")):
            with self.subTest(written=written):
                self.dates(day, written)
                self.one(r"^final-report\.md:5: .*normalized date")
        for written, day in (("28 мая 1911 (Julian)", "1911-06-10"), ("28 мая 1911 (юлианский)", "1911-06-10"), ("27 March 1879 (Gregorian)", "1879-03-27"), ("15 March 1879 (Julian)", "1879-03-27"),
                             ("about 1897", "1879"), ("before 1897", "1879"), ("28 maja 1911", "1911-06-10"), ("1 Nisan 5640 (Hebrew)", "1880-03-13"), ("5/17 May 1879", "1879-05-17"), ("", "1879-03-27"),
                             ("27 March 1897 (Gregorian)", "1879-02-31"), ("27 March 1897", "unknown"), ("27 marca 1879 (według aktu)", "1879-03-27"), ("1879", "1879-03-27")):
            with self.subTest(written=written, day=day):
                self.dates(day, written)
                self.quiet()
        # A date that differs from the event too gives one message, and so does a fault that the event register shares.
        self.event("15 March 1879", "1879-03-15", status="Probable")
        self.dates("1897-03-15", "15 March 1879 (Gregorian)")
        self.one("the row for C-1 gives 1897-03-15")
        self.event("15 March 1897", "1879-03-15", status="Probable")
        self.dates("1879-03-15", "15 March 1897 (Gregorian)")
        self.one("^E-1: ")
        self.table("| Normalized Date | Date checked | Event |", "| 1879-03-15 | 2 May 2025 | Birth |")
        self.event("15 March 1879", "1879-03-15", status="Probable")
        self.quiet()

    def test_event_type_of_a_chronology_row(self):
        """Q1552"""
        self.event("10 June 1911", "1911-06-10", kind="death", status="Probable")
        for what in ("Birth [C-1: Probable]", "Urodzenie [C-1: Probable]", "Рождение [C-1: Probable]", "Geburt [C-1: Probable]", "Народження [C-1: Probable]", "Marriage [C-1: Probable]"):
            with self.subTest(what=what):
                self.dates("1911-06-10", "10 June 1911", what)
                self.one(r"^final-report\.md:5: the row for C-1 names a (?:birth|marriage), but E-1 in event-register\.csv is a death")
        for what in ("Death [C-1: Probable]", "Zgon [C-1: Probable]", "Смерть [C-1: Probable]", "Tod [C-1: Probable]", "Burial [C-1: Probable]", "Census [C-1: Probable]", "Xyz [C-1: Probable]", "[C-1: Probable]",
                     "Birth registration [C-1: Probable]", "Birth of a son [C-1: Probable]"):
            with self.subTest(what=what):
                self.dates("1911-06-10", "10 June 1911", what)
                self.quiet()
        # With another day, the row can be about another event.
        self.dates("1879-03-15")
        self.quiet()
        self.dates("1911-06-10", "10 June 1911")
        self.quiet(dict(self.claim, claim_text="Jan Kowalski was born about 1879 and died in 1911"))

    def test_date_in_a_tagged_sentence(self):
        """Q1550"""
        for text in ("Jan Kowalski was born on 15 March 1889 [C-1: Probable].", "Jan was born on 15 March\n1889 [C-1: Probable].", "- Jan Kowalski, born 15.03.1889 (C-1: Probable)", "Jan urodził się 15 marca 1889 [C-1: Probable].",
                     "The census of 1880 names him. Jan was born on 15 March 1889 [C-1: Probable].", "Ян родился 15 марта 1889 г. [C-1: Probable].", "Ян народився 15 березня 1889 [C-1: Probable].",
                     "Jan wurde am 15. März 1889 geboren [C-1: Probable].", "Jan was born on 15 March 1889. [C-1: Probable]"):
            with self.subTest(text=text):
                self.report(f"# Report\n\n{text}\n")
                self.one(r"^final-report\.md:[34]: the sentence for C-1 gives 1889-03-15, but E-1 in event-register\.csv has 1879-03-15")
        for text in ("Jan was born on 15 March 1879 [C-1: Probable].", "Jan was born on 3 March 1879 [C-1: Probable].", "Jan was born on 15 March 1889 and died on 10 June 1911 [C-1: Probable].",
                     "Jan was born on 15 March 1889 [C-1: Probable] in Vale [C-1: Probable].", "Jan was born on 15 March 1889 and died\non 10 June 1911 [C-1: Probable].", "Jan was born in 1889 [C-1: Probable].",
                     "Jan was born about 15 March 1889 [C-1: Probable].", "Jan was not born on 15 March 1889 [C-1: Probable].", "The act of 15 March 1889 names the birth [C-1: Probable].",
                     "Jan married on 15 March 1889 [C-1: Probable].", "Jan's father was born on 15 March 1889 [C-1: Probable].", "[C-1: Probable] Jan was born on 15 March 1889.", "Jan was born on 15 March 1889.",
                     "Jan ochrzczony 15 marca 1889 [C-1: Probable].", "The index says he was born on 15 March 1889, but the act differs [C-1: Probable].", "Was Jan born on 15 March 1889? [C-1: Probable]", "```\nJan was born on 15 March 1889 [C-1: Probable].\n```", "## Old versions\n\nJan was born on 15 March 1889 [C-1: Probable]."):
            with self.subTest(text=text):
                self.report(f"# Report\n\n{text}\n")
                self.quiet()
        self.report("<p>Jan Kowalski was born on 15 March 1889 [C-1: Probable].</p>\n", "report.html")
        (self.case / "final-report.md").unlink()
        self.one(r"^report\.html:1: the sentence for C-1")

    def test_range_of_claims_in_a_tag(self):
        """Q1553"""
        claims = [dict(self.claim, claim_id=f"C-{n}", status=status) for n, status in ((1, "Probable"), (2, "Possible"), (3, "Proven"))]
        for tag in ("[C-1–C-3: Possible]", "[C-1 to C-3: Possible]", "[C-1..C-3: Possible]", "C-1–C-3: Possible", "[C-1 — C-3: Possible]", "(C-1-C-3: Possible)", "[C-1–C-3: **Possible**]", "C-1–C-3 (Possible)", "[C-1…C-3: Possible]"):
            with self.subTest(tag=tag):
                self.report(f"The family {tag}.\n" if tag[0] in "[(" else tag + "\n")
                text = self.one(r"^final-report\.md:1: .*range", *claims)
                self.assertIn("C-1 (Probable), C-3 (Proven)", text)
                self.assertNotIn("C-2 (", text)
        for text in ("[C-2–C-2: Possible]", "See C-1–C-3: possible readings differ.", "C-1–C-3 are open.", "```\n[C-1–C-3: Possible]\n```", "# Old grades\n\n[C-1–C-3: Possible]", "Akta C-1–C-3: kopie", "Дела C-1–C-3: копии",
                     "Справи C-1–C-3: копії", "Akten C-1–C-3: Kopien"):
            with self.subTest(text=text):
                self.report(text + "\n")
                self.quiet(*claims)
        # An end that no register holds has its own error.
        self.report("[C-1–C-9: Possible]\n")
        self.assertEqual([len(found) for found in self.check(*claims)], [1, 0])
        self.report("[C-1, C-3: Possible]\n")
        self.assertEqual(len(self.check(*claims)[0]), 2)
        self.report("[C-1–C-3: Probable]\n")
        self.quiet(*(dict(claim, status="Probable") for claim in claims))

    def test_artifact_table(self):
        """Q1592"""
        header = "| Artifact ID | Source | Type / Originality | Archive Reference / URL | Independence Group | Evaluation |"
        self.artifacts[0].update(independence_group="G1", archival_reference="AP Vale f.5 act 28", originality="image-of-original", source_url_or_path="https://ex.org/scan/7", source_title="Births 1879")
        self.claim["supporting_independence_groups"] = ""

        def row(kind="birth act / image-of-original", place="f.5 act 28", group="G1", item="A-1"):
            self.table(header, f"| {item} | Births | {kind} | {place} | {group} | good |")

        for change, words in ((dict(group="G2"), "independence group"), (dict(place="f.5 act 82"), "archive reference"), (dict(place="act 82"), "archive reference"), (dict(kind="original"), "originality"),
                              (dict(kind="birth act / original"), "originality"), (dict(group="Y"), "independence group"), (dict(group="G2", place="act 82"), "archive reference and independence group")):
            with self.subTest(change=change):
                row(**change)
                self.one(rf"^final-report\.md:5: A-1 has another {words} than its row in artifact-register\.csv", )
        for change in ({}, dict(group="g1"), dict(group="G1 (parish)"), dict(group="Parish book"), dict(group="księga"), dict(group="книга"), dict(group=""), dict(place="act 28"), dict(place="AP Vale, f. 5, act 28, p. 3"),
                       dict(place="https://ex.org/scan/9"), dict(place=""), dict(place="akt nr 28"), dict(place="дело 28"), dict(place="1879, act 28"), dict(kind="image of original"), dict(kind="original (image)"),
                       dict(kind="scan of the original"), dict(kind="birth act"), dict(kind="metryka"), dict(kind="запись"), dict(kind="Geburtseintrag"), dict(item="A-1, A-2", group="G2"), dict(item="Births", group="G2")):
            with self.subTest(change=change):
                row(**change)
                self.quiet()


class TestFiles(Case):
    def put(self, *names):
        for name in names:
            path = self.case / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"scan")

    def left(self):
        self.check()
        return self.summary()["files_without_register_row"]

    def test_call_numbers_of_a_spreadsheet(self):
        """Q1538"""
        for value in ("12-Mar", "4.56789E+11", "4,56789E+11", "Mar-12", "1E+05", "12-mar", "12.mar", "12-Mrz", "12-мар"):
            with self.subTest(value=value):
                self.artifacts[2]["archival_reference"] = value
                self.assertIn(value, self.note(r"^artifact-register\.csv: archival_reference of A-3 \("))
        for value in ("12/3", "III-12", "fonds 12, file 3", "12-III", "1E5", "MAR-12", "12", "A-12", "zespół 12, sygn. 3", "фонд 12, дело 3", "фонд 12, справа 3", "Bestand 12, Akte 3", "", "12-3", "Vale-12"):
            with self.subTest(value=value):
                self.artifacts[2]["archival_reference"] = value
                self.silent()

    def test_snapshots_without_a_row(self):
        """Q1548"""
        self.put("sources/manual/a1.json", "sources/manual/b2.json", "sources/gwar/c3.json", "sources/manual/readme.txt")
        for artifact, name in zip(self.artifacts, ("manual/a1", "manual/b2", "gwar/c3")):
            artifact["access_notes"] = f"search_key=x; snapshot=sources/{name}.json"
        self.silent()
        for artifact in self.artifacts[:2]:
            artifact["access_notes"] = ""
        text = self.note(r"^Saved search results without a register row: 2 \(sources/manual/a1\.json, sources/manual/b2\.json\)")
        self.assertIn("register_search.py", text)
        self.assertIn("artifact-register.csv", text)
        self.artifacts[0]["access_notes"] = "snapshot=sources\\manual\\a1.json"
        self.artifacts[1]["access_notes"] = "The saved file sources/manual/b2.json holds the lead."
        self.silent()

    def test_photo_register(self):
        """Q1147"""
        self.put("photos/01_portrait.jpg", "photos/02_group_1912.jpg", "photos/03 group 1912.jpg", "photos/more/04.jpg", "sources/01_portrait.jpg")
        rows = "| 01_portrait.jpg | Jan |\n| 03 group 1912.jpg | Anna |\n| more/04.jpg | Ewa |\n"
        (self.case / "photos/README.md").write_text("# Photographs\n\n| File | Subject |\n|---|---|\n" + rows, encoding="utf-8")
        self.assertEqual(self.left(), ["sources/01_portrait.jpg", "photos/02_group_1912.jpg"])
        (self.case / "sources/01_portrait.jpg").unlink()
        (self.case / "photos/02_group_1912.jpg").unlink()
        self.assertEqual(self.left(), [])
        self.assertNotIn("no register row names", self.run_text()[1])
        # The name of a longer file does not cover the shorter one.
        self.put("photos/group 1912.jpg")
        self.assertEqual(self.left(), ["photos/group 1912.jpg"])
        (self.case / "photos/README.md").unlink()
        self.assertEqual(len(self.left()), 4)

    def test_files_that_a_note_names(self):
        """Q1149"""
        names = ["photos/02_group_1912.jpg", "photos/03 group 1912.jpg", "sources/act 5.jpg", "sources/sheet-1.png"]
        self.put(*names)
        self.assertEqual(self.left(), [*names[2:], *names[:2]])
        state = self.case / "research-state.md"
        state.write_text("# Research State\n\nphotos/02_group_1912.jpg is an unidentified group photo.\n", encoding="utf-8")
        self.people(dict(person_id="P-1", living_status="deceased", notes="Compare photos/03 group 1912.jpg, a gift."))
        self.write("search-log.csv", dict(search_id="S-1", result_status="partial", query="x", next_step="Crop sources/sheet-1.png"))
        self.assertEqual(self.left(), ["sources/act 5.jpg"])
        self.artifacts[0]["reliability_notes"] = "See sources/act 5.jpg."
        self.assertEqual(self.left(), [])
        # A longer name, another folder and an address name another file.
        for text in ("photos/old 02_group_1912.jpg", "sources/02_group_1912.jpg", "https://ex.org/photos/2/02_group_1912.jpg", "photos/02_group_1912.jpg.txt"):
            with self.subTest(text=text):
                self.put("photos/old 02_group_1912.jpg")
                state.write_text(text + "\n", encoding="utf-8")
                self.assertIn("photos/02_group_1912.jpg", self.left())
        # A file that the scan log leaves open stays on its list.
        self.put("sources/mill/7.jpg")
        state.write_text("Read sources/mill/7.jpg\n", encoding="utf-8")
        (self.case / "scan-log.jsonl").write_text('{"unit": "Mill", "image": "7", "status": "blocked"}\n', encoding="utf-8")
        self.check()
        self.assertEqual(self.summary()["files_logged_but_not_read"], ["sources/mill/7.jpg"])

    def test_folder_without_registers(self):
        """Q957"""
        def run(folder):
            with redirect_stdout(io.StringIO()) as out:
                code = audit.main(["--case-dir", str(folder)])
            return code, out.getvalue()

        code, out = run(self.case.parent)
        self.assertEqual((code, out.count("Missing required register")), (1, 1))
        self.assertIn("Errors (1)", out)
        self.check()
        code, out = run(self.case.parent)
        self.assertRegex(out, r"registers stand in case\b")
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder).resolve()
            code, out = run(place)
            self.assertEqual((code, out.count("Missing required register")), (1, 1))
            self.assertIn(audit.tool_command("evidence_audit.py", place, "--init"), out)
            self.assertNotIn("registers stand in", out)
            for n in range(5):
                (place / f"case {n}").mkdir()
                (place / f"case {n}/claims-register.csv").write_text("x\n", encoding="utf-8")
            (place / "photos").mkdir()
            self.assertRegex(run(place)[1], "registers stand in case 0, case 1, case 2 and 2 more")
        # One missing register keeps its message.
        (self.case / "claims-register.csv").unlink()
        self.assertIn("Missing required register: claims-register.csv", audit.audit_case(self.case)["errors"])


class TestReview(TestReport):
    """The points of the second review. The tests of TestReport do not run again."""

    def test_private_file_name(self):
        """Q1548: a message hides the identity number, the address and the phone in a file name."""
        for name in ("PESEL-44051401458.json", "anna@example.org.json", "tel. 600 700 800.json"):
            path = self.case / "sources/manual" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"{}")
        text = self.note("^Saved search results without a register row: 3")
        for value in ("44051401458", "anna@", "600 700"):
            self.assertNotIn(value, text)
        self.assertIn("[hidden]", text)

    def test_folder_name_of_other_registers_is_clean(self):
        """Q957"""
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder) / "PESEL 44051401458"
            place.mkdir()
            (place / "claims-register.csv").write_text("x\n", encoding="utf-8")
            text = audit.audit_case(Path(folder))["errors"][0]
            self.assertIn("registers stand in PESEL [hidden]", text.replace("in [hidden]", "in PESEL [hidden]"))
            self.assertNotIn("44051401458", text)

    def test_date_of_a_relative(self):
        """Q1543"""
        self.event("28 May 1911", "1911-06-10", "Julian", "death", status="Probable")
        for text in ("Jan Kowalski was the son of Piotr Kowalski, who died on 10 June 1912", "Jan Kowalski, son of Piotr Kowalski (died on 10 June 1912)", "Jan Kowalski was the son of Piotr Kowalski, died on 10 June 1912",
                     "Jan Kowalski, syn Piotra, który zmarł 10 czerwca 1912", "Ян, сын Петра, который умер 10 июня 1912", "Ян, син Петра, який помер 10 червня 1912", "Jan, Sohn von Piotr, der am 10. Juni 1912 starb",
                     "Jan worked for Piotr Kos, who died on 10 June 1912"):
            with self.subTest(text=text):
                self.claim["claim_text"] = text
                self.quiet()
        self.claim["claim_text"] = "Jan Kowalski, son of Piotr Kowalski, died on 10 June 1912"
        self.one("^C-1: claim_text gives 1912-06-10")

    def test_date_with_a_gregorian_label(self):
        """Q1543"""
        self.event("28 May 1911", "1911-06-10", "Julian", "death", status="Probable")
        for text in ("Jan Kowalski died on 28 May 1911 (Gregorian)", "Jan zmarł 28 maja 1911 (gregoriański)", "Ян умер 28 мая 1911 г. (н. ст.)", "Jan Kowalski died on 28 May 1911, new style"):
            with self.subTest(text=text):
                self.claim["claim_text"] = text
                self.one("^C-1: claim_text gives 1911-05-28, but E-1 in event-register.csv has 1911-06-10")
        for text in ("Jan Kowalski died on 10 June 1911 (Gregorian)", "Jan Kowalski died on 28 May 1911 (Julian)", "Gregor Kowalski died on 28 May 1911", "Григорий Ковальский умер 28 мая 1911"):
            with self.subTest(text=text):
                self.claim["claim_text"] = text
                self.quiet()

    def test_event_date_without_such_a_month(self):
        """Q1543"""
        self.claim["claim_text"] = "Jan Kowalski died on 10 June 1911"
        for day in ("1911-13-10", "1911-00-10"):
            with self.subTest(day=day):
                self.event("10 June 1911", day, "Gregorian", "death", status="Probable")
                self.assertFalse([text for text in self.check()[1] if text.startswith("C-1:")])

    def test_calendar_that_differs_from_the_event(self):
        """Q1551"""
        self.event("15 March 1879", "1879-03-15", "Gregorian", status="Probable")
        self.dates("1879-03-15", "15 March 1879 (Julian)")
        self.assertIn("1879-03-27", self.one(r"^final-report\.md:5: .*normalized date"))
        for written in ("15 March 1879 (Gregorian)", "15 March 1879", "15 March 1879 (act)"):
            self.dates("1879-03-15", written)
            self.quiet()

    def test_archive_number_in_an_address(self):
        """Q1592"""
        def row(place):
            self.table("| Artifact ID | Archive Reference / URL |", f"| A-1 | {place} |")

        self.artifacts[0].update(archival_reference="act 28, p. 3", source_url_or_path="https://example.org/scan/82", record_date="1882-01-01")
        for place in ("act 82", "act 28, act 82"):
            row(place)
            self.one("^final-report.md:5: A-1 has another archive reference")
        self.each_quiet(row, "act 28", "act 28, p. 3, p. 4", "act 28, https://example.org/scan/82")
        self.artifacts[0]["source_title"] = "Copy of act 82"
        row("act 82")
        self.quiet()
        self.artifacts[0]["archival_reference"] = "12/1/40"
        row("12/1/41")
        self.one("^final-report.md:5: A-1 has another archive reference")

    def test_pair_claim_beside_a_claim_about_one_person(self):
        """Q1535"""
        self.write("event-register.csv")
        other = dict(self.claim, claim_id="C-2", subject_person_ids="P-1; P-4", claim_text="Jan Kowalski was the father of Tomasz Kowalski", artifact_ids="A-1")
        single = dict(other, claim_id="C-3", subject_person_ids="P-1", claim_text="Jan was a miller")
        self.ties(dict(person_a_id="P-3", person_b_id="P-1", claim_ids="C-2; C-3", status="Probable", supporting_artifact_ids="A-1"),
                  dict(person_a_id="P-1", person_b_id="P-4", claim_ids="C-2", status="Probable", supporting_artifact_ids="A-1"))
        self.one("^R-1: cites C-2, which is about P-1 and P-4, the people of R-2", other, single)
        self.quiet(other, dict(single, claim_text="Jan was the son of P-3"))
        self.quiet(other, dict(single, subject_person_ids="", claim_text="A family of millers"))

    def test_range_in_a_heading(self):
        """Q1553"""
        claims = [dict(self.claim, claim_id=f"C-{n}") for n in (1, 2, 3)]
        self.report("### Claims [C-1–C-3: Possible]\n")
        self.assertIn("C-1 (Probable), C-2 (Probable), C-3 (Probable)", self.one(r"^final-report\.md:1: the range", *claims))
        self.report("### Old grades [C-1–C-3: Possible]\n")
        self.quiet(*claims)

    def test_page_without_a_claim(self):
        """Q1532"""
        self.search("found")
        for header, row, words in (("| Search Scope | Result |", "| S-1 | not-found |", "S-1 is 'not-found' in report"), ("| Person ID | Names |", "| P-1 | Piotr Kowalski |", "P-1 stands beside the name of P-3"),
                                   ("| Artifact ID | Independence Group |", "| A-1 | G2 |", "A-1 has another independence group")):
            with self.subTest(header=header):
                self.artifacts[0]["independence_group"] = "G1"
                self.page(header, row)
                self.one(rf"^report\.html:4: {words}")
                self.assertNotIn("no report was checked", self.run_text()[1])
                self.assertEqual(self.summary()["open_items_not_in_report"], [])

    def test_file_name_inside_a_longer_name(self):
        """Q1567"""
        artifact = dict(sha256="a" * 64, access_notes="")
        for note, found in (("See aa.png", True), ("See x-a.png", True), ("See a.pngx", True), ("See a.png", False), ("sources/a.png", False), ("a.png, page 2", False)):
            with self.subTest(note=note):
                self.assertEqual(audit.names_other_file(artifact, dict(image_path="sources/a.png", notes=note), "b" * 64, self.case), found)

    def test_time_grows_with_the_length(self):
        """Twice the text costs about twice the time. The limits leave much room for a busy computer."""
        (self.case / "sources").mkdir(exist_ok=True)
        (self.case / "sources/x.jpg").write_bytes(b"x")
        start = time.process_time()
        self.assertEqual(audit.noted_files(["sources/x.jpg"], self.case, [("", "x.jpg " * 80_000 + "y.jpg " * 80_000)]), {"sources/x.jpg"})
        self.assertEqual(audit.noted_files(["sources/x.jpg", "sources/z.jpg"], self.case, [("", "x.jpg " * 40_000)]), {"sources/x.jpg"})
        self.assertLess(time.process_time() - start, 4)
        event = dict(event_id="E-1", person_ids="P-1", event_type="birth", date_sorted="1879-03-15", claim_ids="C-1", status="Probable")
        text = "Jan was born on 15 March 1889 [C-1: Probable].\n" * 16_000
        start = time.process_time()
        found, _ = audit.report_rows("r", text, {"C-1": dict(subject_person_ids="P-1")}, {}, [event], {}, {}, {}, lambda pid: pid)
        self.assertLess(time.process_time() - start, 6)
        self.assertEqual([len(found), *(line.split(":")[1] for line in (found[0], found[-1]))], [16_000, "1", "16000"])


for _name in [name for name in dir(TestReport) if name.startswith("test_")]:
    setattr(TestReview, _name, None)


class TestSpeed(Case):
    def test_long_lines_stay_fast(self):
        """A busy computer can take five times as long."""
        self.family()
        self.event("15 March 1879", "1879-03-15", status="Probable")
        self.claim.update(status="Probable", subject_person_ids="P-1")
        for unit in ("a", "1", "1 ", "15 March ", "C-1–", "C-1–C-1: ", "[C-1: Probable] ", "→", "Jan Kowalski → ", "15 March 1889 [C-1: Probable] ", "born 1889. ", "(", "a.jpg ", "die 15 ", "act 5 ", "syn ", "— "):
            with self.subTest(unit=unit):
                text = unit * (30_000 // len(unit))
                self.report(f"{text}\n\n### {text}\n\n| Artifact ID | Archive Reference / URL | Result | Name |\n|---|---|---|---|\n| A-1 | {text} | {text} | {text} |\n")
                self.report(f"<p>R-1 C-1 {text}</p>", "report.html")
                (self.case / "research-state.md").write_text(text, encoding="utf-8")
                (self.case / "sources/x.jpg").write_bytes(b"x")
                start = time.process_time()
                self.check(dict(self.claim, claim_text="born " + text))
                self.assertLess(time.process_time() - start, 6)
                start = time.process_time()
                for pattern in (audit.FIND_DATE_RE, audit.RANGE_GRADE_RE, audit.SENTENCE_END_RE, audit.NOTED_FILE_RE):
                    list(pattern.finditer(text))
                audit.dated_event("born " + text)
                self.assertLess(time.process_time() - start, 2)


if __name__ == "__main__":
    unittest.main()
