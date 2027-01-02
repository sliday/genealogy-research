"""Audit fictional registers and reports for the twenty-third review."""
import contextlib
import csv
import io
import re
import tempfile
import time
import unittest
from pathlib import Path

from scripts import evidence_audit as audit
from tests import test_evidence_audit_round22 as round22


class Case(round22.Case):
    def page(self, name, text="<p>A family page</p>"):
        (self.case / name).write_text(text, encoding="utf-8")

    def without_reports(self):
        for path in (*self.case.glob("*.html"), self.case / "final-report.md"):
            path.unlink(missing_ok=True)

    def check_line(self):
        self.check(*self.claims)
        return next(line for line in self.run_text()[1].splitlines() if line.startswith("Report check"))


class TestReportFiles(Case):
    def test_family_copy_keeps_its_name(self):
        """Q2229"""
        self.without_reports()
        self.write("event-register.csv")
        self.page("report.html")
        self.page("report-family.html")
        line = self.check_line()
        self.assertIn("report.html holds no claim or relationship ID of this case", line)
        self.assertIn("did not check: report-family.html. Check one with --report FILE", line)
        self.assertNotIn("Give the current one that name", line)
        # Only the copy is there.
        for name in ("report-family.html", "Report_Family.html", "final-report-family.md", "report-for-maria.md"):
            with self.subTest(name=name):
                self.without_reports()
                self.page(name)
                line = self.check_line()
                self.assertNotIn("Give the current one that name", line)
                self.assertRegex(line, rf"{re.escape(name)}.*--report FILE")
                (self.case / name).unlink()
        # A main report with another name still gets the advice, and a copy beside it does not.
        self.page("my report.html")
        self.assertRegex(self.check_line(), r"Found my report\.html\. Give the current one that name\.$")
        self.page("report-family.html")
        line = self.check_line()
        self.assertIn("Found my report.html. Give the current one that name.", line)
        self.assertRegex(line, r"report-family\.html.*--report FILE")
        self.assertEqual(audit.audit_case(self.case)["summary"]["other_reports"], ["my report.html", "report-family.html"])
        self.without_reports()
        self.assertTrue(self.check_line().endswith("and report.html if it names claim or relationship IDs."))
        # Bytes that are not UTF-8 say nothing about the IDs.
        (self.case / "report.html").write_bytes(b"<p>Jos\xe9 [C-1: Probable]</p>")
        self.assertNotIn("holds no claim", self.check_line())
        self.assertIn("could not read report.html. See Warnings.", self.check_line())

    def test_partial_search_that_read_pages(self):
        """Q2186"""
        def line(*rows):
            self.write("search-log.csv", *(dict(search_id=f"S-{n}", timestamp=f"2026-11-2{n}", query=f"book {n}", source_or_domain="Parish C, baptisms 1820", result_status=status,
                                                blocker=blocker, next_step=step) for n, (status, blocker, step) in enumerate(rows, 1)))
            self.check(*self.claims)
            return next(text for text in self.run_text()[1].splitlines() if text.startswith("  - Parish C"))

        text = line(("partial", "12 images without text", "Read by eye: images 44-55"))
        self.assertTrue(text.endswith("Next step: Read by eye: images 44-55."), text)
        self.assertTrue(line(("partial", "", "Read images 44-55")).endswith("Next step: Read images 44-55."))
        for step in ("Ask the archive", ""):
            self.assertTrue(line(("blocked", "login wall", step)).endswith("The log shows no search there that worked."))
        self.assertTrue(line(("partial", "", "Read on"), ("blocked", "captcha", "Wait")).endswith("The log shows no search there that worked."))
        self.assertTrue(line(("found", "", ""), ("partial", "", "Read on")).endswith("It last worked on 2026-11-21 (S-1)."))

    def test_names_under_the_template_header(self):
        """Q2214"""
        def report(name, header="Names (as written / variants)"):
            return f"| Person ID | {header} | Dates |\n| --- | --- | --- |\n| P-3 | {name} | x |"

        self.finds(r"^final-report\.md:3: P-3 stands beside the name of P-2\. Check the person ID", report("António Ferreira"), report("**António Ferreira**"), report("António Ferreira", "Name (as written)"), report("António Ferreira", "Name"))
        self.passes(report("Ana Moreira"), report("Ana Moreira / Anna Moreyra"), report("Anna Moreyra (Ana Moreira)"), report("Ana Moreira / António Ferreira"), report("Anna Moreyra"),
                    report("António Ferreira", "Name (of the father)"), report("António Ferreira", "Names (witnesses)"), report("António Ferreira", "Notes (names)"))


class TestDates(Case):
    def test_portuguese_date_in_words(self):
        """Q2213"""
        def found(written, day, calendar=""):
            self.happened(self.event_row("E-9", "P-2", "death", day, written, calendar=calendar))
            return [text for text in self.lines() if "E-9" in text]

        said = "aos dezoito dias do mês de maio de mil novecentos e doze"
        for calendar in ("", "Gregorian"):
            self.assertRegex(found(said, "1921-03-18", calendar)[0], "^E-9: date_sorted 1921-03-18 has another year than date_as_written 'aos dezoito")
            self.assertRegex(found(said, "1912-03-18", calendar)[0], "^E-9: date_sorted 1912-03-18 has another month than date_as_written 'aos dezoito")
        self.assertRegex(found("Aos vinte e tres dias do mez de Março do anno de mil oitocentos e noventa e nove", "1899-03-25", "Gregorian")[0], "another day")
        for written, day in ((said, "1912-05-18"), (said.upper(), "1912-05-18"), ("No dia primeiro de Janeiro de mil novecentos", "1900-01-01"), ("ao primeiro dia do mês de janeiro de mil novecentos e um", "1901-01-01"),
                             ("aos vinte e três dias do mês de março do ano de mil oitocentos e noventa e nove", "1899-03-23"), ("aos 18 dias do mês de maio de mil novecentos e doze", "1912-05-18"),
                             ("aos trinta e um dias do mês de dezembro de mil setecentos e quarenta", "1740-12-31"),
                             # Not read in full.
                             ("a 3 do dito mês", "1921-03-18"), ("aos dezoito dias do dito mês de mil novecentos e doze", "1921-03-18"), (said + ", nasceu a sete", "1921-03-18"), ("aos vinte e dezoito dias do mês de maio de mil novecentos e doze", "1921-03-18"),
                             ("aos dezoito dias do mês de maio de mil novecentos e doze ou treze", "1921-03-18"), ("mil novecentos e doze", "1921-03-18"), ("aos dezoito dias do mês de maio de novecentos e doze", "1921-03-18"),
                             ("dnia osiemnastego maja tysiąc dziewięćset dwunastego roku", "1921-03-18"), ("восемнадцатого мая тысяча девятьсот двенадцатого года", "1921-03-18"), ("вісімнадцятого травня тисяча дев'ятсот дванадцятого року", "1921-03-18"),
                             ("am achtzehnten Mai neunzehnhundertzwölf", "1921-03-18")):
            with self.subTest(written=written):
                self.assertEqual(found(written, day), [])

    def test_date_in_words_of_a_living_person(self):
        """Q2213"""
        self.happened(self.event_row("E-9", "P-5", "death", "1951-03-18", "aos dezoito dias do mês de maio de mil novecentos e cinquenta"))
        found = [text for text in self.lines() if "E-9" in text]
        self.assertTrue(found)
        self.assertNotRegex("".join(found), "195|cinquenta")

    def test_claim_and_event_without_a_link(self):
        """Q2208"""
        def found(claim="Joaquim Ferreira da Silva was born in Cete", text="", people="P-1", artifacts="A-1", *more, **event):
            self.claims[0] = self.claim_row("C-1", claim, people, artifacts=artifacts)
            self.write("event-register.csv", self.event_row("E-1", "P-1", "birth", "1882-03-12", **dict(dict(artifacts="A-1;A-3", claims=""), **event)), self.event_row("E-2", "P-1;P-3", "marriage", "1905-02-11", claims="C-2"),
                       self.event_row("E-5", "P-5", "birth", "1948-05-04", claims="C-5"), *more)
            return self.lines(text)

        sentence = "Joaquim was born on 14 March 1882 [C-1: Probable]."
        claim = "Joaquim Ferreira da Silva was born on 14 March 1882"
        for links in ("C-1", ""):
            with self.subTest(links=links):
                self.assertEqual(found(text=sentence, claims=links), [
                    "final-report.md:1: the sentence for C-1 gives 1882-03-14, but E-1 in event-register.csv has 1882-03-12. Check which date the record gives, and correct the other one."])
                self.assertEqual(found(claim, claims=links), [
                    "C-1: claim_text gives 1882-03-14, but E-1 in event-register.csv has 1882-03-12. Check which date the record gives, and correct the other one."])
        self.assertEqual(found(text=sentence.replace("14", "12")), [])
        self.assertEqual(found(claim.replace("14", "12")), [])
        # Two births, a birth under another claim, a relative, another record, a death and an event that the research rejected.
        second = self.event_row("E-3", "P-1", "birth", "1882-03-12", "12 March 1882", artifacts="A-3")
        for text in (sentence, ""):
            said = "Joaquim Ferreira da Silva was born in Cete" if text else claim
            for case, rows in ((dict(people="P-1"), (second,)), (dict(people="P-3"), ()), (dict(people="P-1;P-3"), ()), (dict(artifacts="A-2"), ()), (dict(claims="C-2"), ()), (dict(status="Disproven"), ())):
                with self.subTest(text=text, case=case, rows=len(rows)):
                    args = dict(dict(people="P-1", artifacts="A-1"), **case)
                    people, artifacts = args.pop("people"), args.pop("artifacts")
                    result = found(said, text, people, artifacts, *rows, **args)
                    self.assertEqual([line for line in result if "1882-03-14" in line], [])
        self.assertEqual([line for line in found("Joaquim Ferreira da Silva died in Cete", "Joaquim was born on 14 March 1882 and died in Cete [C-1: Probable].") if "1882-03-14" in line], [])

    def chronology(self, *cells, header="Date (as written + calendar) | Normalized Date | Event and status | Historical Place & Jurisdiction | Person ID | Artifacts"):
        width = header.count("|") + 1
        return f"## 6. Chronology\n\n| {header} |\n|{'---|' * width}\n" + "\n".join(f"| {row} |" for row in cells)

    def test_template_chronology_without_claims(self):
        """Q2207"""
        row = "{} (Gregorian) | {} | {} | Cete | {} | A-3"
        report = lambda day, what="Birth, Probable", who="P-1", written="14 March 1882", **more: self.chronology(row.format(written, day, what, who), **more)
        self.finds(r"^final-report\.md:5: the row for the birth of P-1 gives 1882-03-14, but E-1 in event-register\.csv has 1882-03-12\. Check which date", report("1882-03-14"), report("1882-03-14", "Birth"), report("1882-03-14", "Nascimento"),
                   report("1882-03-14", "**Birth**, Probable"))
        self.finds(r"marriage of P-1 and P-3 gives 1906-02-11, but E-2 ", report("1906-02-11", "Marriage, Probable", "P-1; P-3", "11 February 1906"))
        self.finds(r"^final-report\.md:5: the row for the birth of P-1 gives the grade Proven, but E-1 in event-register\.csv has Probable\. Check the evidence, and correct the wrong grade\.",
                   report("1882-03-12", "Birth, Proven", written="12 March 1882"), report("1882-03-12", "Birth (Proven)", written="12 March 1882"), report("", "Birth, Proven", written=""))
        good = report("1882-03-12", written="12 March 1882")
        self.passes(good, good.replace("Birth, Probable", "Birth, probable"), good.replace("Birth, Probable", "Birth"), good.replace("Birth, Probable", "Nascimento, Provável"),
                    report("1882-03-14", who="P-2"), report("1882-03-14", "Birth of a son, Probable"), report("1882-03-14", "Baptism, Probable"), report("1882-03-14", "Birth, Disproven"), report("1882-03-14", "Birth registration"),
                    report("1882-03-14", written="about 14 March 1882"), report("1882-03-14").replace("A-3", "A-2"), report("1882-03-14", who="P-1; P-3"), report("1882-03-14").replace("## 6. Chronology", "## Unresolved conflicts"),
                    report("1882-03-12", "Residence, Proven", written="12 March 1882"))
        # The written date agrees, so the slip stands in the second date. Another check questions a wrong day.
        found = self.lines(report("1882-03-14", written="12 March 1882"))
        self.assertEqual(len(found), 1, found)
        self.assertIn("the normalized date 1882-03-14 has another day than the written date", found[0])
        self.assertEqual(len(self.lines(report("1828", written="12 March 1882"))), 1)
        self.assertEqual([line for line in self.check(*self.claims)[1] if "the birth of P-1" in line], [])
        # A person with two events of the kind, and a living person.
        self.happened(self.event_row("E-8", "P-1", "birth", "1882-03-12", "12 March 1882", artifacts="A-3"))
        self.assertEqual([line for line in self.lines(report("1882-03-14")) if line.startswith("final-report")], [])
        self.assertEqual([line for line in self.lines(report("1882-03-12", "Birth, Proven", written="12 March 1882")) if line.startswith("final-report")], [])
        self.happened()
        found = [line for line in self.lines(report("1948-05-06", who="P-5", written="6 May 1948")) if "the row for" in line]
        self.assertEqual(len(found), 1, found)
        self.assertNotIn("1948", found[0])
        self.assertIn("the date in the row for the birth of P-5 is not the date of E-5", found[0])

    def test_dates_that_a_spreadsheet_rewrote(self):
        """Q2218"""
        def errors(*days):
            self.happened(*(self.event_row(f"E-{n}", "P-2", "residence", day, "a day") for n, day in enumerate(days, 11)))
            return [text for text in self.check(*self.claims)[0] if "date_sorted" in text]

        found = errors("08/02/1871", "18/05/1912", "1912-13-40", "03/03/1889", "10/03/1889", "11/03/1889", "12/03/1889")
        self.assertEqual(len(found), 2, found)
        self.assertEqual(found[0], "6 events (E-11, E-12, E-14, E-15, E-16 and 1 more): date_sorted must be a real date as YYYY, YYYY-MM or YYYY-MM-DD. "
                         "A spreadsheet can rewrite dates like this. Format the column as text and restore the date from date_as_written.")
        self.assertEqual(found[1], "E-13: date_sorted '1912-13-40' must be a real date as YYYY, YYYY-MM or YYYY-MM-DD")
        self.assertEqual([text[:5] for text in errors("18/05/1912", "03/03/1889")], ["E-11:", "E-12:"])
        found = errors("18/05/1912")
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("E-11: date_sorted '18/05/1912' must be"), found)


class TestGrades(Case):
    def setUp(self):
        super().setUp()
        # Ana and Joaquim: C-2 is open, C-1 and C-5 are Probable.
        self.claims[1] = self.claim_row("C-2", "Ana Moreira was the mother of Joaquim Ferreira da Silva", "P-1;P-3") | dict(status="Unresolved", contradicting_artifact_ids="A-2")
        self.claims[0]["contradicting_artifact_ids"] = "A-2;A-1"
        self.claims[0]["rationale"] = "A-3 names the parents. A-2 and A-1 give another day, because both are late copies."
        self.link()
        self.write("event-register.csv", self.event_row("E-1", "P-1", "birth", "1882-03-12", claims="C-1"))

    def link(self, **fields):
        self.ties(dict(dict(person_a_id="P-3", person_b_id="P-1", supporting_artifact_ids="A-3", contradicting_artifact_ids="A-2", claim_ids="C-2", status="Unresolved", rationale="A-3 names Ana, and A-2 another mother."), **fields))

    def audit(self, text=""):
        """Return the errors, and the warnings and notes about the report and the state sheet."""
        if text:
            self.page("final-report.md", text + "\n")
        errors, warnings = self.check(*self.claims)
        return errors, [line for line in warnings + audit.audit_case(self.case)["summary"]["notes"] if line.startswith(("final-report", "research-state", "report.html"))]

    def test_translated_status_label(self):
        """Q2215"""
        def found(line, heading="### R-1: P-3 mãe de P-1"):
            return self.audit(f"{heading}\n\n{line}")[0]

        expected = found("**Status:** Provável")
        self.assertEqual(len(expected), 1, expected)
        self.assertIn("R-1 has an unrecognized section status 'Provável'", expected[0])
        for line in ("**Estado:** Provável", "**ESTADO:** provável", "**Situação:** Provável", "**Estado atual:** Provável"):
            with self.subTest(line=line):
                self.assertEqual([text.replace("provável", "Provável") for text in found(line)], expected)
        for line in ("**Статус:** Вероятно", "**Статус:** Вероятный", "**Ocena:** prawdopodobne", "**Einstufung:** wahrscheinlich", "**Estado:** Comprovado", "**Estado:** não provado"):
            with self.subTest(line=line):
                self.assertRegex("".join(found(line)), "^final-report.md:3: R-1 has an unrecognized section status")
        for line in ("**Estado:** Não resolvido (Unresolved)", "**Estado:** Unresolved", "**Estado:** Minas Gerais", "**Estado civil:** solteira", "**Estado anterior:** Provável", "**Stan:** wolny", "**Notas:** Provável",
                     "**Status:** Unresolved\n\n**Estado:** Não resolvido"):
            with self.subTest(line=line):
                self.assertEqual(found(line), [])
        self.assertEqual(found("**Estado:** Minas Gerais", "## Lugares"), [])
        self.assertEqual(found("**Estado:** Provável", "## Lugares"), [])
        self.assertEqual(found("**Estado:** Provável", "### Registos sobre R-1"), [])
        self.assertIn("is 'Probable' in report, but 'Unresolved' in register", found("**Estado:** Provável (Probable)")[0])

    def test_grades_in_the_state_sheet(self):
        """Q2211"""
        def found(text):
            self.page("research-state.md", "# Research State\n\n" + text)
            return self.audit()[1]

        for text in ("## Resume Point\n- [C-2: Proven]. Next: write the report", "## Resume Point\n2026-11-09 UTC: [C-2: Proven]. Next: the 1905 book", "## Resume Point\n- C-2 (Proven)", "## Resume Point\n- [C-2: Proven] from two records. The 1905 book was not read.", "## Resume Point\n- 2026-11-02: [C-2: Unresolved]\n- 2026-11-09: [C-2: Proven]"):
            with self.subTest(text=text):
                line = text.count("\n") + 3
                self.assertEqual(found(text), [f"research-state.md: C-2 is Proven on line {line}, but Unresolved in the register. Correct the grade in the sheet, before a new session starts from this file."])
        self.assertEqual(found("## Resume Point\n- [C-2: Proven] [R-1: Proven]. Next: write the report"), [
            "research-state.md: C-2 is Proven on line 4, but Unresolved in the register, and R-1 is Proven on line 4, but Unresolved in the register. Correct the grades in the sheet, before a new session starts from this file."])
        for text in ("## Resume Point\n- [C-2: Unresolved] [C-1: Probable]", "## Resume Point\n- C-2 was Proven, [C-2: Unresolved] since the second record", "## Answers and Decisions\n- 2026-05-02 | mother | accepted [C-2: Proven]",
                     "## Resume Point\n- It was [C-2: Proven] before the visit", "## History\n- [C-2: Proven]", "## 2026-05-02\n- [C-2: Proven]", "## Resume Point\n- 2026-05-02: [C-2: Proven]\n- 2026-11-09: [C-2: Unresolved]",
                     "## Resume Point\n- [C-2: Proven] → [C-2: Unresolved]", "## Resume Point\n<!-- [C-2: Proven] -->", "```\n[C-2: Proven]\n```", "## Verification Queue\n- [ ] the 1905 book could raise it to [C-2: Proven]", "## Open\n- poprzednio [C-2: Proven]", "## Open\n- раньше [C-2: Proven]",
                     "## Open\n- раніше [C-2: Proven]", "## Open\n- früher [C-2: Proven]", "## Open\n- antes [C-2: Proven]"):
            with self.subTest(text=text):
                self.assertEqual(found(text), [])

    def test_register_grade_in_another_language(self):
        """Q2216"""
        report = "# R\n\nAna [C-2: Unresolved]. Joaquim [C-1: Probable]. C-2 (Unresolved)\n\n| Claim ID | Claim | Status |\n|---|---|---|\n| C-2 | x | Unresolved |\n\n### C-1: birth\n\n**Status:** Probable\n\n[C-1–C-2: Possible]"
        self.claims[1]["status"], self.claims[0]["status"] = "Por resolver", "Provável"
        self.claims[0]["contradicting_artifact_ids"] = ""
        self.link(claim_ids="")
        self.page("final-report.md", report.replace("\n\n[C-1–C-2: Possible]", ""))
        errors, warnings = self.check(*self.claims)
        self.assertEqual(errors, [])
        self.assertEqual([line[:30] for line in warnings], ["C-1: unrecognized status 'Prov", "C-2: unrecognized status 'Por "])
        self.assertEqual(self.audit(report), ([], []))
        # A grade that the audit can read, and a blank one, still count.
        self.claims[1]["status"], self.claims[0]["status"] = "Possible", ""
        self.assertEqual(len(self.audit(report.replace("\n\n[C-1–C-2: Possible]", ""))[0]), 4)

    def test_no_contradictions_in_the_report(self):
        """Q2209"""
        table = "## Claims\n\n| Claim ID | Claim | Status | Supporting Artifacts / Groups | Contradictions | Rationale |\n|---|---|---|---|---|---|\n| {} | x | {} | A-3 | {} | y |"
        section = "### R-1: P-3 parent-of P-1\n\n**Status:** Unresolved\n\n**Contradictions:** {}"
        for none in ("none", "None.", "None found.", "**none**", "-", "—", "No", "Nenhuma", "brak", "нет", "немає", "keine", "No contradictions found"):
            with self.subTest(none=none):
                self.assertEqual(self.audit(table.format("C-1", "Probable", none)), ([], [
                    "final-report.md:5: the report gives no contradictions for C-1, but its row in claims-register.csv lists A-2, A-1. Name these records in the report, or correct the register row."]))
                self.assertEqual(self.audit(section.format(none)), ([], [
                    "final-report.md:5: the report gives no contradictions for R-1, but its row in relationship-register.csv lists A-2. Name this record in the report, or correct the register row."]))
        self.assertEqual(len(self.audit(section.format("\nNone."))[1]), 1)
        # A table cell warns only if the rationale leaves the record open.
        settled = self.claims[0]["rationale"]
        for rationale, count in ((settled, 0), ("A-3 names the parents.", 1)):
            self.claims[0]["rationale"] = rationale
            self.audit(table.format("C-1", "Probable", "none"))
            self.assertEqual(sum("no contradictions" in line for line in self.check(*self.claims)[1]), count)
        self.claims[0]["rationale"] = settled
        for text in (table.format("C-5", "Probable", "none"), table.format("C-1", "Probable", "A-2; A-1"), table.format("C-1", "Probable", "none open, A-1 and A-2 are copies"), table.format("C-1", "Probable", ""),
                     table.format("C-1", "Probable", "none").replace("Contradictions", "Open contradictions"), table.format("C-1", "Probable", "none").replace("Contradictions", "Notes"), section.format("A-2 names another mother."), section.format("None of them is open."),
                     section.format("None.").replace("**Contradictions:**", "**Unresolved contradictions:**"), section.format("None.").replace("**Contradictions:**", "**Missing evidence:**"), section.format("None.").replace("### R-1: P-3 parent-of P-1", "## Method").replace("**Status:** Unresolved", "x"),
                     table.format("C-1", "Probable", "none").replace("## Claims", "## Earlier grades")):
            with self.subTest(text=text):
                self.assertEqual([line for line in self.audit(text)[1] if "no contradictions" in line], [])

    def test_open_claim_stated_as_a_fact(self):
        """Q2206"""
        said = "Ana Moreira was the mother of Joaquim Ferreira da Silva."
        for grade in ("Unresolved", "Possible"):
            self.claims[1]["status"] = grade
            for text, line in ((said, 3), (f"The family lived in Cete. {said} They had a mill.", 3), (f"- {said}", 3), (said.upper(), 3), ("The mill stands.\nAna Moreira was the mother\nof **Joaquim Ferreira da Silva**.", 4), (f"{said}\n\n{said}", 3)):
                with self.subTest(grade=grade, text=text):
                    self.assertEqual(self.audit("# Report\n\n" + text)[1], [
                        f"final-report.md:{line}: this sentence states C-2 as a fact, but its grade in the register is {grade}. Put the tag [C-2: {grade}] beside it, or say in the sentence that the question is open."])
        self.claims[1]["status"] = "Unresolved"
        body = said[:-1]
        for text in (f"{body} [C-2: Unresolved].", f"{said} This is unresolved.", f"Possibly {body}.", f"{said} This is not proven.", f"{said} Talvez seja outra pessoa.", f"{said} To jest możliwe.", f"{said} Это вероятно.", f"{said} Це ймовірно.", f"{said} Das ist vielleicht falsch.",
                     f"{body}?", f"| Claim | Status |\n|---|---|\n| {said} | open |", f"> {said}", f"“{body}”, says the family tree.", f"The tree says that {body}.", f"## Open questions\n\n{said}", f"## Unresolved\n\n- {said}", f"We could not confirm two points:\n\n- The mill.\n- {said}",
                     f"### C-2: the mother\n\n{said}", f"### {body}\n\nThe books are lost.", f"{said}\n\n**Status:** Unresolved", f"```\n{said}\n```", f"The hypothesis is this. {said}", f"{body}, and the mill burned.", f"1. {body} (C-2)"):
            with self.subTest(text=text):
                self.assertEqual([line for line in self.audit("# Report\n\n" + text)[1] if "as a fact" in line], [])
        self.claims[1]["status"] = "Proven"
        self.assertEqual([line for line in self.audit("# Report\n\n" + said)[1] if "as a fact" in line], [])
        # Another claim with the same words is established, and a text of a claim that is no sentence.
        self.claims[1]["status"] = "Unresolved"
        self.claims.append(dict(self.claims[1], claim_id="C-7", status="Probable"))
        self.assertEqual([line for line in self.audit("# Report\n\n" + said)[1] if "as a fact" in line], [])
        self.claims.pop()
        self.claims[1]["claim_text"] = "Mother of Joaquim"
        self.assertEqual(self.audit("# Report\n\nMother of Joaquim.")[1], [])


class TestRegisters(Case):
    def test_proven_claim_beside_an_open_link(self):
        """Q2212"""
        def found(claim=None, link=None, *more):
            self.claims[1] = self.claim_row("C-2", "Ana Moreira was the mother of Joaquim Ferreira da Silva", "P-1;P-3", artifacts="A-1;A-3") | dict(status="Proven") | (claim or {})
            self.ties(dict(dict(person_a_id="P-3", person_b_id="P-1", supporting_artifact_ids="A-3", contradicting_artifact_ids="A-2", claim_ids="C-2", status="Unresolved", rationale="A-3 names Ana, and A-2 another mother."), **link or {}), *more)
            return [line for line in self.check(*self.claims)[1] if "R-1" in line or "R-2" in line]

        expected = ["R-1: status 'Unresolved', but it cites C-2 (Proven) about the same two people. Review both grades, or name the claim in rationale and say why the link stays open."]
        self.assertEqual(found(), expected)
        self.assertEqual(found(link=dict(supporting_artifact_ids="")), expected)
        self.assertEqual(found(claim=dict(claim_text="Ana Moreira era a mãe de Joaquim Ferreira da Silva")), expected)
        for claim, link in ((dict(status="Unresolved"), {}), ({}, dict(status="Probable")), ({}, dict(status="Possible")), (dict(status="Probable"), {}), ({}, dict(rationale="C-2 rests on A-1, and A-2 names another mother.")), (dict(rationale="A-1 and A-3 name Ana. R-1 stays open until the will is read."), {}),
                            (dict(subject_person_ids="P-1"), {}), (dict(claim_text="Ana Moreira was not the mother of Joaquim Ferreira da Silva"), {}), (dict(claim_text="Ana Moreira and Joaquim Ferreira da Silva lived in Cete"), {}), ({}, dict(supporting_artifact_ids="A-2", contradicting_artifact_ids=""))):
            with self.subTest(claim=claim, link=link):
                self.assertEqual([line for line in found(claim, link) if "about the same two people" in line], [])
        # Another link that cites the claim is established.
        self.assertEqual([line for line in found(None, None, dict(person_a_id="P-3", person_b_id="P-1", supporting_artifact_ids="A-3", claim_ids="C-2", status="Probable", biological_legal_household="legal")) if "about the same two people" in line], [])

    def spoil(self, name, old, new):
        path = self.case / name
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def test_row_with_an_unquoted_comma(self):
        """Q2217"""
        self.claims[0] = self.claim_row("C-1", "Joaquim was born", "P-1", artifacts="A-1")
        self.claims.append(self.claim_row("C-9", "Ana lived in Cete", "P-77"))
        self.ties(dict(person_a_id="P-3", person_b_id="P-1", supporting_artifact_ids="", claim_ids="C-1", status="Probable", rationale="The entry names Ana."))
        self.page("final-report.md", "Joaquim was born [C-1: Probable].\n\n| Claim ID | Claim | Status | Supporting Artifacts |\n|---|---|---|---|\n| C-1 | x | Probable | A-1 |\n\nHelena [C-5: Proven].\n")
        self.page("research-state.md", "## Resume Point\n- C-1 is next\n")
        before = self.check(*self.claims)
        self.assertEqual([line[:4] for line in before[0]], ["C-9:", "fina"])
        self.spoil("claims-register.csv", "Joaquim was born", "Joaquim, was born, in Cete")
        result = audit.audit_case(self.case)
        self.assertEqual(result["errors"][0], "claims-register.csv: line 2 has more fields than header (unquoted comma?) in the row of C-1. Put the cell that holds the comma in quotation marks. "
                         "Until then the audit does not check this row, and leaves out the warnings that need it.")
        self.assertEqual(result["errors"][1:], before[0])
        self.assertEqual([line for line in result["warnings"] if "C-1" in line or line.startswith("R-1")], [])
        self.assertNotIn("C-1", "".join(result["summary"]["notes"]))
        self.assertEqual(result["counts"]["claims"], 4)
        # An artifact that other rows cite, and a link.
        self.claims.pop()
        self.check(*self.claims)
        self.spoil("artifact-register.csv", "A-3", "A-3,x,y")
        result = audit.audit_case(self.case)
        self.assertEqual([line for line in result["errors"] if "A-3" in line], [result["errors"][0]])
        self.assertEqual([line for line in result["warnings"] if line.startswith("C-")], [])
        self.check(*self.claims)
        self.spoil("relationship-register.csv", "The entry names Ana.", "The entry, late, names Ana.")
        found = [line for line in audit.audit_case(self.case)["errors"] if "R-1" in line]
        self.assertEqual(len(found), 1, found)
        # A person can be living, so this row stays in the review.
        self.folk()
        self.spoil("person-register.csv", "Helena Ferreira Moreira", "Helena Ferreira Moreira,x,y")
        result = audit.audit_case(self.case)
        self.assertIn("person-register.csv: line 5 has more fields than header (unquoted comma?) in the row of P-5. Put the cell that holds the comma in quotation marks.", result["errors"])

    def test_living_relative_who_remembers_an_old_year(self):
        """Q2204"""
        self.folk(helena="Helena Ferreira")
        self.finds(r"first name stands alone .*P-5 \(line 1\)", "The headstone and aunt Helena say 1890.", "According to aunt Helena, 1890.", "A tia Helena disse 1890.", "Aunt Helena remembers 1890.", "Your aunt Helena gave the year 1890 in a talk.",
                   "Aunt Helena says Rosa was born in 1890.", "Ciocia i siostra Helena podaje 1890.", "Сестра Helena называет 1890 год.", "Сестра Helena каже 1890.", "Die Schwester Helena nennt 1890.", "ACCORDING TO AUNT HELENA, 1890.", "| aunt Helena says 1890 | x |",
                   "Aunt **Helena** says\n1890.", "Aunt Helena (she says 1890) keeps the act.")
        self.assertIn("first name stands alone", "".join(self.lines("<p>According to aunt <b>Helena</b>, 1890.</p>", "report.html")))
        self.passes("Helena (1850-1920)", "aunt Helena (1850-1920)", "aunt Helena, born 1850", "Helena died in 1890", "aunt Helena died in 1890", "aunt Helena, 1850–1920, had a mill.", "aunt Helena (b. 1850)", "aunt Helena (*1850)", "siostra Helena, ur. 1850", "siostra Helena urodziła się w 1850",
                    "сестра Helena, нар. 1850", "сестра Helena родилась в 1850", "Die Schwester Helena, geb. 1850", "a tia Helena nasceu em 1850", "aunt Helena was buried in 1890", "aunt Helena Ferreira (1850)", "witness Helena, 1890", "Helena says 1890.")

    def test_planned_change_whose_claim_fell(self):
        """Q2205"""
        table = "- Tree: Mill (link)\n\n| Time | Profile link | Field | Old value | New value | Source | State |\n|---|---|---|---|---|---|---|\n"
        row = "| {} | (link), @I14@ | Mother | none | Ana Roe | {} | {} |\n"

        def found(*rows, grade="Unresolved", head=table):
            self.claims[1]["status"] = grade
            self.page("online-changes.md", head + "".join(row.format(*cells) for cells in rows))
            errors, warnings = self.check(*self.claims)
            self.assertEqual(errors, [])
            return [line for line in warnings + audit.audit_case(self.case)["summary"]["notes"] if "online-changes" in line]

        for grade in ("Unresolved", "Possible", "Disproven"):
            for state in ("approved 9 Nov 2026", "planned", "Approved", "**approved** 9 Nov 2026", "aprovado 9 Nov 2026", "zatwierdzone", "одобрено", "схвалено", "genehmigt", "refused, then approved", "not saved", "approved, not yet saved", "ready", ""):
                with self.subTest(grade=grade, state=state):
                    self.assertEqual(found(("", "C-2, baptism 1889 no. 14", state), grade=grade), [
                        f"online-changes.md: line 5 waits for a change in the online tree, but the grade of C-2 in the register is {grade}. Do not make this change. Set the row back to planned and ask the user again, or drop it."])
        several = found(("", "same act, C-2", "approved 9 Nov 2026"), ("", "C-1", "planned"), ("", "[C-2]", "planned"))
        self.assertEqual(len(several), 1)
        self.assertIn("lines 5 and 7 wait for changes in the online tree, but the grade of C-2 in the register is Unresolved. Do not make these changes. Set the rows back", several[0])
        for cells in (("", "C-1", "approved 9 Nov 2026"), ("", "C-2", "refused"), ("9 Nov 2026", "C-2", "read back"), ("9 Nov 2026", "C-2", "saved"), ("", "same act", "planned"), ("", "A-2", "planned"), ("9 Nov 2026", "C-2", "relido"), ("", "C-2", "recusado"), ("", "C-2", "dropped"), ("10 Nov 2026", "C-2", "approved 9 Nov, saved 10 Nov"), ("10 Nov 2026", "C-2", "saved (approved 9 Nov)"), ("10 Nov 2026", "C-2", "gotowe")):
            with self.subTest(cells=cells):
                self.assertEqual(found(cells), [])
        self.assertEqual(found(("", "C-2", "approved"), grade="Proven"), [])
        (self.case / "online-changes.md").unlink()
        self.assertEqual([line for line in self.check(*self.claims)[1] if "online" in line], [])
        # A link of two people counts too.
        self.ties(dict(person_a_id="P-3", person_b_id="P-1", supporting_artifact_ids="A-3", status="Unresolved", rationale="A-3 names Ana."))
        self.assertIn("grade of R-1", "".join(found(("", "R‑1", "approved 9 Nov 2026"), grade="Probable")))

    def test_two_leads_to_one_page(self):
        """Q2180"""
        def found(*rows):
            self.artifacts = [dict(dict(artifact_id=f"A-{n}", source_title="Baptism of Joaquim, 1868", source_url_or_path="pages/Livro 5 - img 007.txt", provenance_level="manual-lead; original unverified",
                                        directness="lead-only", status="lead-only"), **row) for n, row in enumerate(rows, 1)]
            self.write("event-register.csv")
            return [line for line in self.lines() if "source_title" in line]

        self.claims = [self.claim_row("C-1", "A mill", "P-1", artifacts="A-1")]
        self.assertEqual(found({}, dict(source_title="Baptism of Anna, 1868"), dict(source_title="BAPTISM of Joaquim,  1868", person_ids="P-1")), [
            "artifact-register.csv: A-1, A-3: these rows give the same source_title and source_url_or_path. If they record one entry, count it once: keep one row and move the other IDs to it. If not, name the other ID in reliability_notes and say how they differ."])
        for rows in (({}, dict(source_title="Baptism of Rita, 1868")), ({}, dict(source_url_or_path="pages/Livro 5 - img 008.txt")), (dict(source_title=""), dict(source_title="")), (dict(source_url_or_path=""), dict(source_url_or_path="")),
                     (dict(person_ids="P-1"), dict(person_ids="P-3")), (dict(record_date="1868-03-12"), dict(record_date="1868-03-14")), (dict(archival_reference="entry 4"), dict(archival_reference="entry 5")),
                     ({}, dict(reliability_notes="A-1 is another entry of this page.")), ({}, dict(status="rejected: the same as A-1")), ({}, dict(status="rejected"))):
            with self.subTest(rows=rows):
                self.assertEqual(found(*rows), [])

    def test_long_lines_stay_fast(self):
        """Speed of the new patterns"""
        table = "| Time | State |\n|---|---|\n"
        start = time.process_time()
        for text in ("a" * 100_000, *(part * (20_000 // len(part)) for part in (" ", "1", "(", "a ", "not ", "vinte e ", "mil ", "was who ", "C-1 is ", "approved ", "| ")), table + "| x | approved C-1 |\n" * 2_000):
            audit.online_change_warnings(text, {"C-1": "Unresolved"})
            audit.online_change_warnings(table + f"| | {text} C-1 |", {"C-1": "Unresolved"})
            audit.state_grades(text, {"C-1": "Unresolved"})
            audit.date_in_figures(text)
            audit.own_life(text)
            audit.CONTRARY_LABEL_RE.match(text)
            audit.NONE_WORD_RE.fullmatch(text)
            audit.OPEN_WORD_RE.search(text)
        self.assertLess(time.process_time() - start, 10)


def person(pid="P-0001", name="Helena Vilar", life="living", **fields):
    return dict(person_id=pid, preferred_label=name, living_status=life, **fields)


def claim(text="Iva was the mother of Lia.", status="Unresolved", cid="C-0001", people="P-0001", **fields):
    return dict(claim_id=cid, claim_text=text, status=status, subject_person_ids=people, **fields)


def event(day="1889-03-03", status="Probable", eid="E-0001", people="P-0001", written="", **fields):
    return dict(dict(event_id=eid, person_ids=people, status=status, event_type="birth", date_as_written=written, date_sorted=day), **fields)


def link(status="Unresolved", rid="R-0001", one="P-0001", two="P-0002", **fields):
    return dict(dict(relationship_id=rid, status=status, person_a_id=one, person_b_id=two, relationship_type="parent-of"), **fields)


def table(header, *rows, outer="|"):
    return "\n".join(outer + "|".join(row) + outer for row in (header, ["---"] * len(header), *rows)) + "\n"


DEAD = [person(name="Iva Lume", life="deceased"), person("P-0002", "Lia Canto", "deceased")]
TEXT = "Iva was the mother of Lia."


class TestReview(unittest.TestCase):
    """A second reader found these faults. Each test names the number of the finding, and shows a neighbor that stays as it is."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.case = Path(folder.name)

    def said(self, match="", report="", state="", online="", p=DEAD, a=(), c=(), r=(), e=(), search=(), files=None):
        """Return the messages with a word. ~ in a cell stands for a comma without quotation marks."""
        contents = {"final-report.md": report, "research-state.md": state, "online-changes.md": online}
        for name, rows in (("person-register.csv", p), ("artifact-register.csv", a), ("claims-register.csv", c), ("relationship-register.csv", r), ("event-register.csv", e), ("search-log.csv", search)):
            out = io.StringIO()
            writer = csv.DictWriter(out, fieldnames=audit.REGISTER_SCHEMAS[name], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
            contents[name] = out.getvalue().replace("~", ",")
        for path in self.case.iterdir():
            path.unlink()
        for name, text in {**contents, **(files or {})}.items():
            if text:
                (self.case / name).write_text(text, encoding="utf-8")
        result = audit.audit_case(self.case)
        return [line for line in (*result["errors"], *result["warnings"], *result["summary"]["notes"]) if match in line]

    def yes(self, match, **case):
        found = self.said(match, **case)
        self.assertEqual(len(found), 1, self.said(**case))
        return found[0]

    def no(self, match, **case):
        self.assertEqual(self.said(match, **case), [])

    def moved(self, value, people=(person(),)):
        """A claims register whose ID is the last column, so the extra cell pushes a value into it."""
        return dict(p=people, files={"claims-register.csv": "subject_person_ids,artifact_ids,supporting_independence_groups,contradicting_artifact_ids,status,rationale,claim_text,claim_id\n"
                                     f"P-0001,,,,Unresolved,,Born,{value},C-0001\n"})

    def test_value_in_the_id_column_stays_private(self):
        """Critic 1, Q2217"""
        for value in ("2001-02-03", "Helena Vilar", "3 February 2001", "Porto"):
            with self.subTest(value=value):
                line = self.yes("more fields than header", **self.moved(value))
                self.assertIn("claims-register.csv: line 2 ", line)
                self.assertNotIn("in the row of", line)
                self.assertEqual(self.said(value, **self.moved(value)), [])
        self.assertIn("in the row of C-0001.", self.yes("more fields than header", c=[claim("One~two")]))

    def test_place_in_the_id_column(self):
        """Critic 21, Q2217"""
        for value in ("Porto", "C-x", "C-", "C-²", "C-0001-0009", "-", ""):
            with self.subTest(value=value):
                self.yes("more fields than header", **self.moved(value), report="Born [C-0001: Proven]. Born [C-0009: Proven].")
                # An ID in another cell can be of another row, so its warning stays.
                self.yes("C-0001", **self.moved(value), report="Born [C-0001: Proven].")
        self.yes("C-0009", **self.moved("Porto"), report="Born [C-0009: Proven].")

    def test_timeline_row_about_a_living_relative(self):
        """Critic 2, Q2207"""
        cols = ["Normalized date", "Person", "Event"]
        a = [dict(artifact_id="A-0001", independence_group="g1")]
        p = [person(name="Iva Lume", life="deceased", death_estimate="2010"), person("P-0002")]
        e = [event(written="3 March 1889", artifact_ids="A-0001"), event("2001-02-03", "Possible", "E-0002", "P-0002", written="3 February 2001")]
        for what in ("Birth of Helena Vilar", "Birth of Helena", "HELENA VILAR, birth", "Birth of daughter Zosia", "Narodziny córki Zosi", "Рождение Зоси"):
            with self.subTest(what=what):
                self.assertNotIn("2001", "".join(self.said(p=p, a=a, e=e, report=table(cols, ["2001-02-03", "P-0001", what]))))
        self.no("row for the birth", p=p, a=a, e=e, report=table(cols, ["2001-02-03", "P-0001", "Birth of Helena Vilar"]))
        for what in ("Birth", "Birth of Iva Lume"):
            with self.subTest(what=what):
                self.assertIn("1889-03-04", self.yes("the birth", p=p, a=a, e=e, report=table(cols, ["1889-03-04", "P-0001", what])))

    def test_year_in_words_stays_private(self):
        """Critic 3, Q2213"""
        written = "dezoito de maio de mil novecentos e noventa"
        line = self.yes("another year", p=[person(life="unknown")], e=[event("1890-05-18", "Possible", written=written)])
        self.assertNotRegex(line, "1890|1990|noventa")
        self.assertIn("1890", self.yes("another year", p=DEAD[:1], e=[event("1890-05-18", "Possible", written="dezoito de maio de mil oitocentos e oitenta")]))

    def test_year_in_another_sentence(self):
        """Critic 4, Q2204"""
        for text in ("Aunt Helena married in June. She says 1890.", "Aunt Helena married young and remembers 1890.", "Aunt Helena (1890 is her guess) told us.", "Aunt Helena was sure about 1890.",
                     "Ciocia Helena wyszła za mąż. Mówi, że 1890.", "Тётя Helena вышла замуж. Говорит, 1890.", "Тітка Helena каже, 1890.", "Tante Helena heiratete. Sie sagt 1890.", "AUNT HELENA MARRIED. SHE SAYS 1890."):
            with self.subTest(text=text):
                self.yes("first name stands", p=[person()], report=text)
        for text in ("Aunt Helena married in June 1890.", "Aunt Helena (1850-1920) kept a diary.", "Aunt Helena, born 1850, kept a diary.", "Ciocia Helena zm. 1910.", "Тётя Helena умерла в 1910 году.", "Tante Helena, gest. 3. Mai 1910."):
            with self.subTest(text=text):
                self.no("first name stands", p=[person()], report=text)

    def test_birth_date_beside_a_skipped_row(self):
        """Critic 5, Q2217"""
        report = "Born on 3 February 2001 [C-0001: Unresolved]."
        for row in (claim("Born 3 February 2001", next_action="review~verify"), claim("Born~3 February 2001")):
            with self.subTest(row=row):
                line = self.yes("birth date of a living person", p=[person()], c=[row], report=report)
                self.assertNotIn("2001", line)
                self.no("birth date of a living person", p=DEAD, c=[row], report=report)
        self.yes("birth date of a living person", p=[person()], e=[event("2001-02-03", written="3 February 2001", notes="a~b")], report="P-0001 was born on 3 February 2001.")
        self.no("birth date of a living person", p=[person()], c=[claim("Lives in Qora", next_action="review~verify")], report="Helena lives in Qora [C-0001: Unresolved].")

    def test_living_relative_in_capitals(self):
        """Critic 6, Q2204"""
        for text in ("AUNT HELENA SAYS 1890.", "CIOCIA HELENA MÓWI 1890.", "ТЁТЯ HELENA ГОВОРИТ 1890.", "TANTE HELENA SAGT 1890.", "TIA HELENA CONTOU 1890."):
            with self.subTest(text=text):
                self.yes("first name stands", p=[person()], report=text)
        # A surname of the case makes her another person.
        self.no("first name stands", p=[person(), DEAD[0]], report="AUNT HELENA LUME KEPT A DIARY.")
        self.no("first name stands", p=[person()], report="Aunt Helena Rocha kept a diary.")

    def test_path_with_one_translated_grade(self):
        """Critic 7, Q2216"""
        p = [*DEAD, person("P-0003", "Sora Lume", "deceased")]
        path = "## Path: R-0001, R-0002\n**Status:** "
        links = lambda one: [link(one, rationale="Wrong household."), link("Provável", "R-0002", "P-0002", "P-0003")]
        self.yes("weakest link", p=p, r=links("Disproven"), report=path + "Proven")
        self.yes("weakest link", p=p, r=links("Possible"), report=path + "Probable")
        self.no("weakest link", p=p, r=links("Possible"), report=path + "Possible")
        self.no("weakest link", p=p, r=links("Possible"), report=path + "Disproven")

    def waiting(self, *rows, header=("Date", "Source", "State"), outer="|", **case):
        return self.said("online-changes.md:", **{"c": [claim()], **case}, online=table(list(header), *map(list, rows), outer=outer))

    def test_last_state_of_an_online_change(self):
        """Critic 8, Q2205"""
        for state in ("refused, then approved", "planned, approved", "failed; approved again", "APPROVED", "odrzucone, potem approved"):
            with self.subTest(state=state):
                self.assertEqual(len(self.waiting(["2026-11-09", "C-0001", state])), 1)
        for state in ("approved, then saved", "approved, refused", "saved (approved 9 Nov)", "approved, then dropped", "done (approved before)"):
            with self.subTest(state=state):
                self.assertEqual(self.waiting(["2026-11-09", "C-0001", state]), [])

    def test_online_changes_without_outer_pipes(self):
        """Critic 9, Q2205"""
        self.assertEqual(len(self.waiting(["C-0001", "approved"], header=["Source", "State"], outer="")), 1)
        self.assertEqual(self.waiting(["C-0001", "saved"], header=["Source", "State"], outer=""), [])
        self.assertEqual(self.waiting(["C-0001", "approved"], header=["Source", "State"], outer="", c=[claim(status="Probable")]), [])

    def test_approved_change_with_an_unreadable_grade(self):
        """Critic 7 to 9, Q2205"""
        row = ["2026-11-09", "C-0001", "approved"]
        for grade in ("Provável", "", "Possible", "Disproven"):
            with self.subTest(grade=grade):
                found = self.waiting(row, c=[claim(status=grade)])
                self.assertEqual(len(found), 1)
                self.assertNotIn("Provável", found[0])
                self.assertIn(f"in the register is {grade}." if grade in ("Possible", "Disproven") else "the registers give no grade for C-0001 that the audit can read.", found[0])
        self.assertEqual(len(self.waiting(row, c=[claim("One~two", "Probable")])), 1)
        self.assertEqual(len(self.waiting(["", "R-0001", "approved"], r=[link("Proven", claim_ids="C-0001")])), 1)
        self.assertEqual(self.waiting(["", "R-0001", "approved"], r=[link("Proven", claim_ids="C-0001")], c=[claim(status="Proven")]), [])
        self.assertEqual(self.waiting(["", "A-7 and UTF-8", "approved"]), [])

    def test_date_warning_beside_a_broken_artifact(self):
        """Critic 10, Q2217"""
        birth = event(written="4 March 1889", artifact_ids="A-0001")
        for title in ("One~two", "One two"):
            with self.subTest(title=title):
                self.yes("another day", p=DEAD[:1], a=[dict(artifact_id="A-0001", source_title=title)], e=[birth])
        proven = claim(status="Proven", artifact_ids="A-0001;A-0002", rationale="Two records.")
        good = dict(artifact_id="A-0002", independence_group="g2")
        self.yes("fewer than 2 independent chains", p=DEAD[:1], a=[dict(artifact_id="A-0001", independence_group="g2"), good], c=[proven])
        self.no("C-0001: status 'Proven'", p=DEAD[:1], a=[dict(artifact_id="A-0001", source_title="One~two"), good], c=[proven])
        # One repaired record gives one chain, which is too few for Proven.
        self.yes("fewer than 2 independent chains (found 0)", p=DEAD[:1], a=[dict(artifact_id="A-0001", source_title="One~two")], c=[dict(proven, artifact_ids="A-0001")])

    def test_claim_number_that_looks_like_a_year(self):
        """Critic 11, Q2211"""
        self.yes("research-state.md:", c=[claim(cid="C-2001")], state="[C-2001: Proven]")
        self.no("research-state.md:", c=[claim(cid="C-2001")], state="2026-11-02: [C-2001: Proven]")

    def test_birth_in_the_past_tense(self):
        """Critic 12, Q2211"""
        for text in ("Iva was born in 1870 [C-0001: Proven]", "Iva urodziła się i była z Cete [C-0001: Proven]", "Iva war aus Cete [C-0001: Proven]"):
            with self.subTest(text=text):
                self.yes("research-state.md:", c=[claim()], state=text)
        for text in ("C-0001 was Proven", "The grade was [C-0001: Proven]", "Before the letter, Iva was born in 1870 [C-0001: Proven]", "Earlier: [C-0001: Proven]", "C-0001 była Proven"):
            with self.subTest(text=text):
                self.no("research-state.md:", c=[claim()], state=text)

    def test_grade_of_another_claim_in_the_next_paragraph(self):
        """Critic 13 and 16, Q2206"""
        two = [claim(), claim("Lia lived in Qora.", "Possible", "C-0002")]
        other = "Lia lived in Qora [C-0002: Possible]."
        for report in (f"{TEXT}\n\n{other}", f"{other}\n\n{TEXT}"):
            with self.subTest(report=report):
                self.yes("as a fact", c=two, report=report)
        for report in (f"[C-0001: Unresolved]\n\n{TEXT}", f"{TEXT}\n\n[C-0001: Unresolved]", f"{TEXT}\n\nThis is uncertain.", f"We doubt the next line.\n\n{TEXT}"):
            with self.subTest(report=report):
                self.no("as a fact", c=two, report=report)

    def test_person_in_the_first_column(self):
        """Critic 14, Q2207"""
        case = dict(p=DEAD[:1], a=[dict(artifact_id="A-0001", independence_group="g1")], e=[event(written="3 March 1889", artifact_ids="A-0001")])
        header = ["Person", "Event", "Normalized date"]
        self.yes("the row for the birth", **case, report=table(header, ["P-0001", "Birth", "1889-03-04"]))
        self.no("the row for the birth", **case, report=table(header, ["P-0001", "Birth", "1889-03-03"]))
        self.no("the row for the birth", **case, report=table(header, ["P-0001", "Birth?", "1889-03-04"]))

    def test_heading_with_doubt(self):
        """Critic 15, Q2206"""
        for head in ("Possibly", "POSSIBLY", "Perhaps", "Past theories", "Former theory", "Is this right?", "Hypotheses", "Rejected", "Podobno", "Возможно", "Можливо", "Vermutlich", "Questions"):
            with self.subTest(head=head):
                self.no("as a fact", c=[claim()], report=f"## {head}\n{TEXT}")
        for head in ("Family history", "Parents", "The family of Iva", "3 May 1870"):
            with self.subTest(head=head):
                self.yes("as a fact", c=[claim()], report=f"## {head}\n{TEXT}")

    def test_question_about_contradictions(self):
        """Critic 17, Q2209"""
        case = dict(a=[dict(artifact_id="A-0001")], c=[claim(contradicting_artifact_ids="A-0001")])
        for head in ("Contradictions resolved?", "Contradictions settled", "Contradictions?", "Conflict of laws"):
            with self.subTest(head=head):
                self.no("gives no contradictions", **case, report=table(["ID", head, "Evidence"], ["C-0001", "No", "A-0001"]))
        for head in ("Contradictions", "Contradictions found", "Contradicting evidence", "Known contradictions"):
            with self.subTest(head=head):
                self.yes("gives no contradictions", **case, report=table(["ID", head, "Evidence"], ["C-0001", "None", "A-0002"]))

    def test_name_of_the_spouse(self):
        """Critic 18, Q2214"""
        r = [link("Possible", relationship_type="spouse-of")]
        for head in ("Name (spouse)", "Name (mother)", "Name (imię żony)", "Name (of the informant)"):
            with self.subTest(head=head):
                self.no("stands beside", r=r, report=table(["ID", head], ["P-0001", "Lia Canto"]))
        for head in ("Name", "Name (as written / variants)", "Name (preferred)"):
            with self.subTest(head=head):
                self.yes("stands beside", r=r, report=table(["ID", head], ["P-0001", "Lia Canto"]))

    def test_grades_under_a_label_of_the_past(self):
        """Critic 19, Q2211"""
        for head in ("## Past grades", "## Superseded", "Former grades:", "**Open questions:**", "## Proven?", "## Dawne oceny", "## Прежние оценки", "## Frühere Stufen", "## ARCHIVED", "## Session log"):
            with self.subTest(head=head):
                self.no("research-state.md:", c=[claim()], state=f"{head}\n[C-0001: Proven]")
                self.no("research-state.md:", c=[claim()], state=f"{head}\n\n- [C-0001: Proven]\n- Iva")
        for head in ("## Family history", "## Current grades", "Claims:", "## Past grades\nNone\n\n## Claims"):
            with self.subTest(head=head):
                self.yes("research-state.md:", c=[claim()], state=f"{head}\n[C-0001: Proven]")

    def test_unfinished_year_in_words(self):
        """Critic 20, Q2213"""
        for written in ("dezoito de maio de mil novecentos e", "dezoito de maio de mil novecentos e e doze", "dezoito de maio de mil", "dezoito de maio de cem"):
            with self.subTest(written=written):
                self.no("another year", p=DEAD[:1], e=[event("1912-05-18", "Possible", written=written)])
        self.yes("another year", p=DEAD[:1], e=[event("1912-05-18", "Possible", written="dezoito de maio de mil novecentos e treze")])

    def test_many_rows_stay_fast(self):
        """Critic, speed"""
        rows = [dict(artifact_id=f"A-{n}", source_title="Book", source_url_or_path="book.pdf", reliability_notes="Page of the book") for n in range(20000)]
        start = time.process_time()
        self.assertEqual(len(audit.leads_entered_twice(rows)), 1)
        self.assertLess(time.process_time() - start, 3)

    def test_date_in_a_text_that_names_a_living_person(self):
        """Regression 1, Q2208"""
        a, e = [dict(artifact_id="A-0001", independence_group="g1")], event("1950-03-03", written="3 March 1950", artifact_ids="A-0001")
        p = [person(name="Iva Lume", life="deceased", death_estimate="2010"), person("P-0002")]
        for text in ("Helena Vilar was born on 3 February 2001.", "HELENA VILAR WAS BORN ON 3 FEBRUARY 2001.", "Iva's daughter was born on 3 February 2001.", "Zosia Kot was born on 3 February 2001.", "Iva was born on 3 February 2001 in the house of Helena.",
                     "Helena urodziła się 3 lutego 2001.", "Хелена родилась 3 февраля 2001."):
            # An event that cites the claim keeps its old message, unless the text names a living person of the register.
            for links in ("", "C-0001") if "elena" in text.casefold() else ("",):
                case = dict(p=p, a=a, e=[dict(e, claim_ids=links)])
                with self.subTest(text=text, links=links):
                    self.assertNotRegex("".join(self.said(c=[claim(text, "Probable", artifact_ids="A-0001")], **case)), "2001|1950")
                    said = self.said(c=[claim("Iva was born in Cete", "Probable", artifact_ids="A-0001")], report=text.rstrip(".") + " [C-0001: Probable].", **case)
                    self.assertNotRegex("".join(said), "2001|1950")
        for text in ("Iva Lume was born on 3 March 1951.", "Iva was born on 3 March 1951 in Cete."):
            with self.subTest(text=text):
                old = dict(p=DEAD[:1], a=a, e=[event(written="3 March 1889", artifact_ids="A-0001")], c=[claim(text.replace("1951", "1890").replace("Iva Lume", "Iva"), "Probable", artifact_ids="A-0001")])
                self.assertIn("1889-03-03", self.yes("gives 1890-03-03", **old))
                self.yes("gives another date", p=p, a=a, e=[e], c=[claim(text, "Probable", artifact_ids="A-0001")])
        self.yes("gives another date than E-0001", p=p, a=a, e=[e], c=[claim("Helena Vilar was born on 3 February 2001.", "Probable", artifact_ids="A-0001")])

    def test_living_person_whose_name_is_part_of_a_longer_one(self):
        """Last look 1, Q2208"""
        a = [dict(artifact_id="A-0001", independence_group="g1")]
        p = [person(name="Iva Helena Vilar", life="deceased", death_estimate="2010"), person("P-0002")]
        for text, day, e in (("Helena Vilar was born on 3 February 2001.", "2001-02-03", event("1950-03-03", written="3 March 1950", artifact_ids="A-0001")),
                             ("Iva was born on 3 March 1951.", "1951-03-03", event("1950-03-03", written="3 March 1950", artifact_ids="A-0001")),
                             ("Helena was born on 3 March 1890.", "1890-03-03", event(written="3 March 1889", artifact_ids="A-0001"))):
            hidden = f"{day[:4]}|{e['date_sorted'][:4]}"
            with self.subTest(text=text):
                self.assertNotRegex(self.yes("claim_text gives another date", p=p, a=a, e=[e], c=[claim(text, "Probable", artifact_ids="A-0001")]), hidden)
                said = self.said(p=p, a=a, e=[e], c=[claim("Iva was born in Cete", "Probable", artifact_ids="A-0001")], report=text.rstrip(".") + " [C-0001: Probable].")
                self.assertNotRegex("".join(said), hidden)
                row = table(["Person", "Name", "Normalized date", "Event"], ["P-0001", text.split(" was")[0], day, "Birth"])
                self.assertNotRegex(self.yes("the date in the row for the birth", p=p, a=a, e=[e], report=row), hidden)
        self.assertIn("1889-03-03", self.yes("gives 1890-03-03", p=p, a=a, e=[event(written="3 March 1889", artifact_ids="A-0001")], c=[claim("Iva Vilar was born on 3 March 1890.", "Probable", artifact_ids="A-0001")]))

    def test_written_date_beside_another_registered_date(self):
        """Last look 2, Q2207"""
        case = dict(p=DEAD[:1], a=[dict(artifact_id="A-0001", independence_group="g1")], e=[event("1950-03-03", written="3 March 1950", artifact_ids="A-0001")])
        for written, day, faults, differs in (("4 March 1889", "1950-03-05", 1, 1), ("4 March 1889", "1950-03-03", 1, 0), ("5 March 1950", "1950-03-05", 0, 1), ("3 March 1950", "1950-03-03", 0, 0), ("3 March 1950", "1950-03-05", 1, 0)):
            with self.subTest(written=written, day=day):
                report = table(["Date as written", "Normalized date", "Event", "Person"], [written, day, "Birth", "P-0001"])
                self.assertEqual(len(self.said("than the written date", **case, report=report)), faults)
                self.assertEqual(len(self.said("the row for the birth", **case, report=report)), differs)

    def test_row_that_names_a_living_person_in_another_column(self):
        """Regression 2, Q2207"""
        a, e = [dict(artifact_id="A-0001", independence_group="g1")], event("1950-03-03", written="3 March 1950", artifact_ids="A-0001")
        p = [person(name="Iva Lume", life="deceased", death_estimate="2010"), person("P-0002")]
        for head, cell in (("Name", "Helena Vilar"), ("Notes", "see Helena"), ("Place", "Home of Helena Vilar"), ("Name", "HELENA VILAR"), ("Name", "Zosia Kot"), ("Notes", "Helena, 12"), ("Artifacts", "Letter of Helena Vilar")):
            for links in ("", "C-0001") if "elena" in cell.casefold() else ("",):
                header, row = ["Claim", "Person", "Normalized date", "Event", head], [links, "P-0001", "2001-02-03", "Birth", cell]
                with self.subTest(cell=cell, links=links):
                    said = self.said(p=p, a=a, e=[dict(e, claim_ids=links)], c=[claim("Iva was born in Cete", "Probable", artifact_ids="A-0001")], report=table(header, row))
                    self.assertNotRegex("".join(said), "2001|1950")
        for head, cell in (("Name", "Iva Lume"), ("Place", "Cete, Porto"), ("Notes", "")):
            with self.subTest(cell=cell):
                old = dict(p=p, a=a, e=[event(written="3 March 1889", artifact_ids="A-0001")])
                self.assertIn("1890-02-03", self.yes("the row for the birth", **old, report=table(["Person", "Normalized date", "Event", head], ["P-0001", "1890-02-03", "Birth", cell])))

    def test_privacy_beside_an_id_without_a_dash(self):
        """Regression 3, Q2217"""
        for cid in ("C0001", "C-0001", "claim one"):
            with self.subTest(cid=cid):
                self.yes("birth date of a living person", p=[person()], c=[claim("Born 3 February 2001", cid=cid, next_action="review~verify")], report=f"Born on 3 February 2001 [{cid}: Unresolved]. P-0001 was born on 3 February 2001." if " " in cid else f"Born on 3 February 2001 [{cid}: Unresolved].",
                         **(dict(e=[event("2001-02-03", "Possible", written="3 February 2001")]) if " " in cid else {}))
        self.no("birth date of a living person", p=DEAD, c=[claim("Born 3 February 2001", cid="C0001", next_action="review~verify")], report="Born on 3 February 2001 [C0001: Unresolved].")

    def test_stray_id_in_a_note(self):
        """Regression 4, Q2217"""
        broken = [claim(next_action="see~C-0002")]
        self.yes("C-0002, which does not exist", c=broken, report="[C-0002: Proven]")
        self.no("which does not exist", c=broken, report="[C-0001: Unresolved]")

    def test_broken_contrary_record(self):
        """Regression 5, Q2217"""
        broken = [dict(artifact_id="A-0001", independence_group="g1", related_claim_ids="see~page two")]
        case = dict(c=[claim(status="Proven", contradicting_artifact_ids="A-0001")])
        self.yes("fewer than 2 independent chains (found 0)", a=broken, **case)
        self.yes("no direct original", a=broken, **case)
        self.no("has no supporting", a=broken, c=[claim(status="Probable", artifact_ids="A-0001")])

    def test_date_warning_beside_a_grade_warning(self):
        """Regression 6, Q2207"""
        case = dict(p=DEAD[:1], a=[dict(artifact_id="A-0001", independence_group="g1")], e=[event(written="3 March 1889", artifact_ids="A-0001")])
        header = ["Date as written", "Normalized date", "Event", "Person"]
        for written, count in (("4 March 1889", 1), ("3 March 1889", 0)):
            with self.subTest(written=written):
                report = table(header, [written, "1889-03-03", "Birth, Proven", "P-0001"])
                self.yes("gives the grade Proven", **case, report=report)
                self.assertEqual(len(self.said("has another day than the written date", **case, report=report)), count)

    def test_heading_of_unchecked_statements(self):
        """Regression 7, Q2206"""
        for head in ("Unverified", "UNCONFIRMED", "To check", "Unverified leads", "Rumours", "Draft", "Niezweryfikowane", "Непроверенное", "Неперевірене", "Ungeprüft", "Por confirmar"):
            with self.subTest(head=head):
                self.no("as a fact", c=[claim()], report=f"## {head}\n{TEXT}")
        for head in ("Verified", "Results", "United family"):
            with self.subTest(head=head):
                self.yes("as a fact", c=[claim()], report=f"## {head}\n{TEXT}")

    def test_change_saved_as_planned(self):
        """Regression 8, Q2205"""
        for state in ("saved as planned", "saved as approved", "saved, as planned", "done as the user approved", "zapisane jak zaplanowano", "сохранено как запланировано", "gespeichert wie geplant", "saved (as planned)", "guardado como planeado", "saved per the approved plan"):
            with self.subTest(state=state):
                self.assertEqual(self.waiting(["", "C-0001", state]), [])
        for state in ("refused, then approved", "approved as planned", "planned", "not saved", "refused; now approved"):
            with self.subTest(state=state):
                self.assertEqual(len(self.waiting(["", "C-0001", state])), 1)

    def test_death_in_capitals(self):
        """Regression 9, Q2204"""
        for text in ("AUNT HELENA DIED IN 1845.", "AUNT HELENA WAS BORN IN 1845.", "AUNT HELENA (1845-1900) HAD A MILL.", "AUNT HELENA, BORN 1845, HAD A MILL.", "CIOCIA HELENA ZMARŁA W 1845 ROKU.", "ТЁТЯ HELENA УМЕРЛА В 1845 ГОДУ.", "TANTE HELENA STARB 1845.", "AUNT HELENA VILAR DIED IN 1845."):
            with self.subTest(text=text):
                self.no("first name stands", p=[person()], report=text)
        for text in ("AUNT HELENA SAYS 1845.", "AUNT HELENA MARRIED. SHE SAYS 1845.", "AUNT HELENA KNOWS WHO DIED IN 1845."):
            with self.subTest(text=text):
                self.yes("first name stands", p=[person()], report=text)

    def test_past_grades_in_other_languages(self):
        """Regression 10, Q2211"""
        for head in ("Valutazioni precedenti", "Évaluations précédentes", "Avaliações anteriores", "Avaliações prévias", "Evaluaciones previas", "Evaluaciones pasadas", "Poprzednie oceny", "Wcześniejsze oceny", "Stare oceny", "Предыдущие оценки",
                     "Прошлые оценки", "Попередні оцінки", "Минулі оцінки", "Frühere Bewertungen", "Alte Bewertungen", "Vorige beoordelingen", "VALUTAZIONI PRECEDENTI"):
            with self.subTest(head=head):
                self.no("research-state.md:", c=[claim()], state=f"## {head}\n[C-0001: Proven]")
        for head in ("Valutazioni attuali", "Aktuelle Bewertungen", "Oceny"):
            with self.subTest(head=head):
                self.yes("research-state.md:", c=[claim()], state=f"## {head}\n[C-0001: Proven]")

    def test_partial_search_with_a_blocker(self):
        """Critic 22, Q2186"""
        def line(**fields):
            self.said(search=[dict(dict(search_id="S-0001", timestamp="2025-01-01", result_status="partial", query="book", source_or_domain="Fictional Vault"), **fields)])
            result = audit.audit_case(self.case)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                audit.main(["--case-dir", str(self.case)])
            self.assertTrue(result)
            return next(text for text in out.getvalue().splitlines() if text.startswith("  - Fictional Vault"))

        self.assertNotIn("no search there that worked", line(blocker="Pages 1 to 6 read. Last page missing."))
        self.assertIn("no search there that worked", line(result_status="blocked", blocker="Login wall"))

    def test_after_in_spanish_and_french_is_no_month(self):
        """"Des" and "apr" start a month name, but "después" and "après" set no latest year."""
        for born in ("después de 1900", "1900 o después", "desde 1900", "après 1900"):
            self.assertEqual("not recorded", audit.possibly_living({"birth_estimate": born}), born)
        for born in ("antes de 1900", "apr. 1900", "avant 1900", "des. 1900"):
            self.assertEqual("", audit.possibly_living({"birth_estimate": born}), born)


if __name__ == "__main__":
    unittest.main()
