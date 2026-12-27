"""Audit fictional registers, reports and imports for the eighth review."""
import csv
import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import evidence_audit as audit, register_search as leads


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.case = Path(folder.name).resolve() / "case"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(audit.init_case(self.case), 0)
        self.artifacts = [
            dict(artifact_id=f"A-{n}", independence_group=group, directness="direct", originality="original",
                 provenance_level="verified", archival_reference=f"RGIA f.1 op.2 d.{n}", status="verified")
            for n, group in ((1, "X"), (2, "Y"), (3, "Z"))]
        self.claim = dict(claim_id="C-1", artifact_ids="A-1;A-2", status="Proven", rationale="Both name the child.")
        self.write("person-register.csv", {"person_id": "P-1"}, {"person_id": "P-2"}, {"person_id": "P-3"})

    def write(self, name, *rows):
        with (self.case / name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=audit.REGISTER_SCHEMAS[name])
            writer.writeheader()
            writer.writerows(rows)

    def rows(self, name):
        with (self.case / name).open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))

    def check(self, *claims):
        self.write("artifact-register.csv", *self.artifacts)
        self.write("claims-register.csv", *(claims or (self.claim,)))
        result = audit.audit_case(self.case)
        return result["errors"], result["warnings"]

    def run_text(self, *args):
        with redirect_stdout(io.StringIO()) as out:
            code = audit.main(["--case-dir", str(self.case), *args])
        return code, out.getvalue()

    def summary(self):
        return json.loads(self.run_text("--json")[1])["summary"]


class TestReportGrades(unittest.TestCase):
    statuses = {"C-1": "Probable", "C-2": "Unresolved", "R-1": "Proven"}

    def errors(self, text):
        return audit.audit_markdown_report(text, {}, self.statuses)[0]

    def fails(self, text, *expected):
        """Expect one error for each (line, ID, grade)."""
        with self.subTest(text=text):
            self.assertEqual(self.errors(text), [
                f"final-report.md:{line}: {item} is {grade!r} in report, but {self.statuses[item]!r} in register"
                for line, item, grade in expected])

    def passes(self, *texts):
        for text in texts:
            self.fails(text)

    def test_section_status_spellings(self):
        """Q727"""
        for line in ("**Status**: Proven", "- **Status:** Proven", "> **Status:** Proven", "**Status: Proven**",
                     "* Status: Proven", "+ Status: Proven", "__Status:__ Proven", "- **Current status**: **Proven**",
                     "> - __Status__: `Proven`", "**Status** : Proven, one act", "*Status:* Proven", "**GPS status**: Proven"):
            self.fails(f"### C-1 birth\n\n{line}", (3, "C-1", "Proven"))
            self.passes(f"### C-1 birth\n\n{line.replace('Proven', 'Probable')}", line)
        for line in ("**Previous status**: Proven", "- **Old status:** Proven", "**Status before 2020**: Proven",
                     "- **Death:** Proven", "**Basis**: Proven acts", "- Status: request sent", "- Status: not proven",
                     "**Status**: Proven?", "**Status**: Proven → Probable", "- Статус: доказано", "- Stan: udowodnione",
                     "- **Status**: bewiesen", "**Status**: доведено", "- Status quo: Proven", "* * *", "> Proven by two acts",
                     "- C-2 death\n- Status: Unresolved", "- **R-1**: parents\n- Status: Proven", "- R-1\n  - Status: Proven",
                     "- Act 4\n  - Status: Proven"):
            self.passes(f"### C-1 birth\n\n{line}")
        self.fails("### C-1\n- **Status**: Proven\n\n### C-2\n> Status: Proven", (2, "C-1", "Proven"), (5, "C-2", "Proven"))

    def test_table_status_headers(self):
        """Q741"""
        for head in ("Grade", "Current status", "Evidence status", "GPS status", "**Grade**", "Current_status"):
            self.fails(f"| Claim ID | {head} |\n|---|---|\n| C-1 | Proven, one act |\n| C-2 | Proven |",
                       (3, "C-1", "Proven"), (4, "C-2", "Proven"))
            self.passes(f"| Claim ID | {head} |\n|---|---|\n| C-1 | Probable, one act |\n| C-2 | Unresolved |")
        for head in ("Old status", "Previous grade", "Candidate status", "Prior status", "Former status"):
            self.passes(f"| Claim ID | {head} |\n|---|---|\n| C-1 | Proven, one act |\n| C-1 | Proven |")
        both = "| Claim ID | Old status | Current status |\n|---|---|---|\n"
        self.passes(both + "| C-1 | Proven, one act | Probable |")
        self.fails(both + "| C-1 | Probable | Proven, one act |", (3, "C-1", "Proven"))
        # The exact header wins over a looser one.
        self.passes("| Claim ID | Evidence status | Status |\n|---|---|---|\n| C-1 | Proven, one act | Probable |")
        # A looser column can hold other words. Only a GPS grade is compared.
        head = "| Claim ID | Evidence status |\n|---|---|\n"
        self.passes(*(head + f"| C-1 | {cell} |" for cell in (
            "two originals", "", "нет данных", "brak danych", "нема даних", "zwei Akten", "Private", "Proven?")))
        self.passes("| Name | Grade |\n|---|---|\n| Jan | Proven, one act |")
        # A bare grade in another column stays checked.
        self.fails("| Claim ID | Grade | Verdict |\n|---|---|---|\n| C-1 | A | Proven |", (3, "C-1", "Proven"))

    def test_grade_in_round_brackets_after_an_id(self):
        """Q738"""
        for text in ("C-1 (Proven)", "**C-1** (Proven)", "`C-1` (**Proven**)", "_C-1_ (Proven)", "[C-1](#c1) (Proven)",
                     "[[C-1]] (Proven)", "Born 1880, C-1 (Proven), at Mill."):
            self.fails(text, (1, "C-1", "Proven"))
            self.passes(text.replace("Proven", "Probable"))
        self.passes("C-1 (one act) is not Proven", "C-1 (Proven earlier)", "C-1 (Proven?)", "C-1 (Proven)?",
                    "C-1 (Proven) → C-1 (Probable)", "From C-1 (Possible) to C-1 (Probable)",
                    "C-1 (Possible), now Probable", "C-1 (udowodnione)", "C-1 (доказано)", "C-1 (доведено)", "C-1 (bewiesen)",
                    "C-1 (corroborated)", "XC-1 (Proven)", "Lee (Proven)", "C-1–C-2 (Proven)", "C-1 birth (Proven)")
        self.fails("C-1 (Proven) and C-2 (Possible)", (1, "C-1", "Proven"), (1, "C-2", "Possible"))
        self.fails("| Claim ID | Status |\n|---|---|\n| C-1 (Proven) | Proven |", (3, "C-1", "Proven"))

    def test_grade_in_a_heading(self):
        """Q740"""
        for text in ("### C-1 — Proven", "### C-1 birth (Proven)", "## C-1: Proven", "### C-1 birth - **Proven**",
                     "### C-1 birth [Proven]", "### C-1 рождение – Proven ###", "### Geburt C-1 (`Proven`)"):
            self.fails(text, (1, "C-1", "Proven"))
            self.passes(text.replace("Proven", "Probable"))
        self.passes("### C-1 birth, not proven", "### C-1 — Proven?", "### C-1 birth (Proven?)", "### C-1 — not proven",
                    "### C-1 and C-2 — Proven", "### Birth — Proven", "### C-1 narodziny — udowodnione",
                    "### C-1 — доказано", "### C-1 — доведено", "### C-1 (bewiesen)", "### C-1 old status — Proven",
                    "### C-1: how the birth was proven", "### C-1 well-proven", "### C-1 (Proven earlier)")
        self.fails("### C-1 — Proven\n\nStatus: Proven", (1, "C-1", "Proven"), (3, "C-1", "Proven"))

    def test_inline_grade_with_a_formatted_id(self):
        """Q754"""
        for text in ("[**C-1**: Proven]", "[`C-1`: Proven]", "[C-1 Proven]", "(C-1 Proven)", "[**C-1** Proven]",
                     "(`C-1`, Proven)", "[__C-1__ — **Proven**]", "[**C-1: Proven**]"):
            self.fails(f"Born 1880 {text}.", (1, "C-1", "Proven"))
            self.passes(f"Born 1880 {text.replace('Proven', 'Probable')}.")
        self.fails("[**C-1**, `C-2`: Proven]", (1, "C-1", "Proven"), (1, "C-2", "Proven"))
        self.passes("[**C-1**: two acts]", "[C-1 proven by two acts]", "[`C-1`: dwa akty]", "[**C-1**: два акта]",
                    "[C-1 zwei Akten]", "[C-1 дві справи]", "(C-1 corroborated)", "[**Lee**: Proven]", "[1880 Proven]")

    def test_earlier_grade_in_other_languages(self):
        """A second reviewer found these false alarms."""
        self.passes("C-1 (Possible), obecnie Probable.", "C-1 (Possible), теперь Probable.", "C-1 (Possible), jetzt Probable.",
                    "Ancien statut : C-1 (Possible) ; statut actuel : Probable.", "Previously C-1 (Possible).",
                    "Poprzednio C-1 (Possible).", "Раньше C-1 (Possible).")
        self.fails("We hold C-1 (Possible), jetztzeit.", (1, "C-1", "Possible"))

    def test_new_patterns_are_fast(self):
        long = 20_000
        texts = [c * long for c in ("a", "-", "*", "_", "`", "(", "[", " ", "> ", "- ", "C-1 ", "(C-1", "a,", "—", "|", "[a ")]
        texts += [f"[C-1{' ' * long}x]", f"C-1{' ' * long}x", f"C-1 ({' ' * long}x", f"fond{' ' * long}x",
                  f"C-1{'*' * long} (Proven", f"[{'a-' * long}: Proven", f"C-9{' ' * long}op"]
        for text in texts:
            for line in (text, f"### C-1 {text}", f"### C-1\n**Status**: {text}", f"### C-1\n{text}"):
                start = time.process_time()
                audit.audit_markdown_report(line, {"C-": {"C-1"}}, self.statuses)
                self.assertLess(time.process_time() - start, 1, line[:40])


class TestReportIds(Case):
    def report(self, text, name="final-report.md"):
        (self.case / name).write_text(text, encoding="utf-8")

    def test_first_line_of_an_unknown_id(self):
        """Q438"""
        self.report("# Report\n" + "Text.\n" * 500 + "See C-9 and C-8.\n\nC-1, C-9, A-77\n")
        self.assertEqual(self.check()[0], [
            "final-report.md:504: cites A-77, which does not exist in registers",
            "final-report.md:502: cites C-8, which does not exist in registers",
            "final-report.md:502: cites C-9, which does not exist in registers"])

    def test_archival_fond_numbers(self):
        """Q537"""
        for text in ("GARF, fond R-9401, op. 1", "ГАРФ, фонд R-9401", "ГАРФ. Ф. R-9401. Оп. 1. Д. 57", "GARF R-9401/1/57",
                     "в фонде R-9401", "у фонді R-9401", "f. R-9401, inv. 2", "Bestand R-9401", "zespół R-9401, sygn. 3",
                     "GARF, R-9401, opis 1", "fonds **R-9401**", "фонд № R-9401"):
            with self.subTest(text=text):
                self.report(f"# R\n\n{text}\n")
                self.assertEqual(self.check()[0], [])
        for text in ("R-9401", "See R-9401, fond 3", "R-9401 (parent-of)", "He was fond of R-9401", "R-9401, 1880",
                     "Jan (f. R-9401, d. 1880)", "fond 1, R-9401", "R-9401 opened the case", "R-9401 op 1880-01-02 geboren"):
            with self.subTest(text=text):
                self.report(f"# R\n\n{text}\n")
                self.assertRegex("|".join(self.check()[0]), r"^final-report\.md:3: cites R-9401, [^|]*$")
        self.report("GARF, fond R-9401, op. 1. See C-9.\n\nR-9401\n")
        self.assertEqual([e.split(",")[0] for e in self.check()[0]],
                         ["final-report.md:1: cites C-9", "final-report.md:3: cites R-9401"])

    def test_html_grades(self):
        """Q663"""
        probable = dict(self.claim, status="Probable")
        page = "<!doctype html>\n<html><head><title>C-1 (Proven)</title>\n<style>a { b: 'C-1 (Proven)' }</style></head>\n<body>\n"

        def errors(body, name="report.html"):
            self.report(page + body, name)
            found, warnings = self.check(probable, dict(claim_id="C-2", status="Unresolved"))
            self.assertEqual(warnings, [])
            return found

        def message(line, grade="Proven", item="C-1", stored="Probable"):
            return f"report.html:{line}: {item} is {grade!r} in report, but {stored!r} in register"

        for body, line in (
            ("<p>Born 1880\n [C-1: Proven]</p>", 5), ("<p>x</p>\n\n<p><b>C-1</b>: birth</p><p>[<b>C-1</b>: Proven]</p>", 7),
            ('<li>Born 1880, C-1 <span class="tag ok">Proven</span></li>', 5),
            ('<p><a href="#c">[C-1: <em>Proven</em>]</a></p>', 5),
            ("<h2>C-1 birth</h2>\n<p><b>Status:</b> Proven</p>", 6), ('<h3>C-1 <span class="tag">Proven</span></h3>', 5),
            ('<table><thead><tr><th>Claim ID<th>Fact<th>Status</thead>\n<tr><td>C-1<td>a | b<td><span class="tag">Proven</span></table>', 6),
            ('<table><tr><th>Claim ID</th><th>Status</th></tr>\n<tr><td><a href="#c">C-1</a></td>\n<td>Proven,<br>one act</td></tr></table>', 6),
        ):
            with self.subTest(body=body):
                self.assertEqual(errors(body), [message(line)])
                self.assertEqual(errors(body.replace("Proven", "Probable")), [])
        self.assertEqual(errors("<p>[C-1: Proven]</p>\n<p>[C-2: Possible]</p>"),
                         [message(5), message(6, "Possible", "C-2", "Unresolved")])
        head = "<table><tr><th>Claim ID</th><th>Fact</th><th>Status</th></tr>"
        for body in (
            "<!-- [C-1: Proven] --><script>'[C-1: Proven]'</script><p>C-1 [C-1: Probable]</p>",
            "<p>C-1</p><p>(Proven)</p>", '<p>C-1 says she was born. <span class="tag">Proven</span></p>',
            '<p><a href="#a">[C-1: two acts]</a> [C-9: births] C-9 R-9401</p>', "<p>C-1 (доказано) C-1 (udowodnione)</p>",
            "<p>C-1 (bewiesen), C-1 (доведено)</p>",
            head + '<tr><td>C-1</td><td>a</td><td rowspan="2">Probable</td></tr><tr><td>C-1</td><td>b</td></tr></table>',
            head + '<tr><td rowspan=2>C-1</td><td>a</td><td>Probable</td></tr><tr><td>b</td><td>Probable</td></tr></table>',
            head + '<tr><td>C-1</td><td colspan="2">Probable</td></tr></table>',
        ):
            with self.subTest(body=body):
                self.assertEqual(errors(body), [])
        self.assertEqual(self.summary()["html_report_checked"], "report.html")
        self.assertIn("Report checked: report.html", self.run_text()[1])
        # Other pages, and a page without register IDs, change nothing.
        self.assertEqual(errors('<p>Born 1880 <span class="tag">Proven</span> GARF R-9401</p>'), [])
        self.assertIsNone(self.summary()["html_report_checked"])
        self.assertNotIn("report.html (", self.run_text()[1])
        template = (Path(audit.__file__).resolve().parent.parent / "assets/report.template.html").read_text(encoding="utf-8")
        self.report(template, "report.html")
        self.assertEqual(self.check(probable), ([], []))
        self.assertEqual(errors("<p>[C-1: Proven]</p>", "draft.html"), [])

    def test_html_badge_with_an_icon_and_a_huge_span(self):
        """A second reviewer found a hidden grade and a crash."""
        self.check(dict(self.claim, status="Probable"))
        for body in ('<p>C-1 <span class="tag"><span class="icon"></span>Proven</span></p>',
                     '<table><tr><td colspan="' + "9" * 4301 + '">C-1</td></tr></table><p>[C-1: Proven]</p>'):
            (self.case / "report.html").write_text(body, encoding="utf-8")
            errors = json.loads(self.run_text("--json")[1])["errors"]
            self.assertEqual(len([e for e in errors if "'Proven' in report" in e]), 1, body[:60])

    def test_html_is_fast_and_survives_bad_input(self):
        for text in ("<" * 20_000, "<td>" * 20_000, "<p>" * 20_000, "<table><tr>" * 5_000, '<td colspan="999999999">C-1' * 50,
                     '<table><tr><td rowspan="99999">C-1</td></tr>' + "<tr><td>a</td></tr>" * 5_000, "</td></tr></table></a>",
                     "[C-1: Proven" * 2_000, '<td colspan="x" rowspan="-1">C-1</td>'):
            with self.subTest(text=text[:30]):
                self.report(text, "report.html")
                start = time.process_time()
                self.check()
                self.assertLess(time.process_time() - start, 2)
        (self.case / "report.html").write_bytes("<p>Акт C-1</p>".encode("cp1251"))
        errors, warnings = self.check()
        self.assertEqual((errors, len(warnings)), ([], 1))
        self.assertRegex(warnings[0], "report.html.*UTF-8")

    def test_people_to_review(self):
        """Q550"""
        people = [dict(person_id="P-1", living_status="living", preferred_label="Private"),
                  dict(person_id="P-2", living_status="deceased"), dict(person_id="P-3", living_status="unknown"),
                  dict(person_id="P-4", birth_estimate="1801"), dict(person_id="P-5", birth_estimate="after 1801"),
                  dict(person_id="P-6", living_status="brak danych"), dict(person_id="P-7", living_status="living"),
                  dict(person_id="P-8", living_status="unknown", birth_estimate="ok. 1875-1882"),
                  dict(person_id="P-9", living_status="Deceased"), dict(person_id="P-10", living_status="Living")]
        self.write("person-register.csv", *people)

        def found(text):
            self.report(text)
            self.assertEqual(self.check(), ([], []))
            code, out = self.run_text("--strict")
            self.assertEqual(code, 0)
            self.assertNotIn("Private", out)
            lines = [line for line in out.splitlines() if "deceased" in line]
            listed = self.summary()["people_to_review_in_report"]
            self.assertEqual(len(lines), bool(listed))
            for person in listed:
                self.assertIn(person, lines[0])
            return listed

        self.assertEqual(found("P-1 and P-2"), ["P-1 (living)"])
        self.assertEqual(found("**P-1**, P-3, P-4, P-5, P-6, P-8, P-9"),
                         ["P-1 (living)", "P-3 (unknown)", "P-5 (not recorded)", "P-6 (unknown)"])
        self.assertEqual(found("P-2–P-7"), ["P-7 (living)"])
        for text in ("P-2, P-4, P-8, P-9", "XP-1 https://example.org/P-1", "P-20", "Акт P-2", "Ur. 1880", "geb. 1880"):
            with self.subTest(text=text):
                self.report(text)
                self.write("person-register.csv", *people, dict(person_id="P-20", living_status="deceased"))
                self.check()
                self.assertEqual(self.summary()["people_to_review_in_report"], [])
        self.report("P-2")
        self.report("<p>P-10</p>", "report.html")
        self.assertEqual(self.summary()["people_to_review_in_report"], ["P-10 (living)"])


class TestRegisters(Case):
    def events(self, *events):
        self.write("event-register.csv", *(
            dict(dict(event_id=f"E-{n}", person_ids="P-1", event_type="birth", date_as_written="x"), **event)
            for n, event in enumerate(events, 1)))
        errors, warnings = self.check(self.claim, *(
            dict(claim_id=f"C-{n}", artifact_ids="A-1;A-2", status=status, rationale="One act is late.")
            for n, status in enumerate(("Possible", "Probable", "Unresolved", "", "Disproven"), 2)))
        self.assertEqual(errors, [])
        return [w for w in warnings if not w.startswith("C-")]

    def test_event_above_its_claims(self):
        """Q632"""
        for status, claim, named in (("Proven", "C-2", r"C-2 \(Possible\)"), ("Proven", "C-2;C-4", r"C-2.*C-4 \(Unresolved\)"),
                                     ("Proven", "C-3", r"C-3 \(Probable\)"), ("Probable", "C-2", "C-2"),
                                     ("corroborated", "C-5", r"C-5 \(blank status\)")):
            with self.subTest(status=status, claim=claim):
                found = self.events(dict(status=status, claim_ids=claim))
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], f"^E-1: status '{status}' rests only on {named}")
        for event in (dict(status="Proven", claim_ids="C-2", artifact_ids="A-1;A-2"), dict(status="Proven", claim_ids="C-1"),
                      dict(status="Proven", claim_ids="C-1;C-2"), dict(status="Probable", claim_ids="C-3"),
                      dict(status="Possible", claim_ids="C-2"), dict(status="Unresolved", claim_ids="C-4")):
            with self.subTest(event=event):
                self.assertEqual(self.events(event), [])
        found = self.events(dict(status="Proven", claim_ids="C-6"))
        self.assertEqual(len(found), 1)
        self.assertIn("disproven", found[0])
        # A second fault stays visible beside the first one.
        found = self.events(dict(status="Proven", claim_ids="C-2;C-6"))
        self.assertEqual(len(found), 2)

    def test_repeated_claim_counts_once(self):
        found = self.events(dict(status="Proven", claim_ids="C-3;C-3"))
        self.assertIn("rests only on C-3 (Probable). ", " ".join(found))

    def test_event_that_rests_on_a_disputed_weak_claim(self):
        """Q632: one warning names both faults."""
        self.write("event-register.csv", dict(event_id="E-1", person_ids="P-1", event_type="birth",
                                              claim_ids="C-1", status="Proven"))
        errors, warnings = self.check(dict(self.claim, status="Possible", contradicting_artifact_ids="A-3"))
        self.assertEqual((errors, len(warnings)), ([], 1))
        self.assertRegex(warnings[0], r"contradicting artifacts.*rests only on C-1 \(Possible\)")

    def test_two_dates_for_one_birth(self):
        """Q633"""
        def dates(*pairs, **extra):
            return self.events(*(dict(dict(date_sorted=date, status=status, claim_ids="C-1"), **extra) for date, status in pairs))

        found = dates(("1879-03-15", "Proven"), ("1884-06-01", "Proven"))
        self.assertEqual(len(found), 1)
        self.assertRegex(found[0], r"^P-1: .*birth.*E-1 \(1879-03-15\).*E-2 \(1884-06-01\)")
        found = dates(("1879-03", "Probable"), ("1879", "Proven"), ("1879-05", "Proven"), event_type="Death")
        self.assertEqual(len(found), 1)
        self.assertRegex(found[0], r"death.*E-1 \(1879-03\).*E-3 \(1879-05\)")
        self.assertNotIn("E-2", found[0])
        for pairs in ((("1879", "Proven"), ("1879-03", "Proven")), (("1879-03-15", "Proven"), ("1879-03-15", "Proven")),
                      (("1879", "Proven"), ("1884", "Possible")), (("1879", "Proven"), ("1884", "Disproven")),
                      (("1879", "Proven"), ("", "Proven")), (("1879", "Proven"), ("1884", "Unresolved"))):
            with self.subTest(pairs=pairs):
                self.assertEqual(dates(*pairs), [])
        for extra in (dict(event_type="baptism"), dict(person_ids="P-1;P-2")):
            with self.subTest(extra=extra):
                self.assertEqual(dates(("1879", "Proven"), ("1884", "Proven"), **extra), [])
        self.assertEqual(self.events(
            dict(date_sorted="1879", status="Proven", claim_ids="C-1"),
            dict(date_sorted="1884", status="Proven", claim_ids="C-1", person_ids="P-2")), [])
        # Two dates and a death before a birth are separate faults.
        found = self.events(*(dict(date_sorted=d, status="Proven", claim_ids="C-1", event_type=k)
                              for d, k in (("1879", "birth"), ("1884", "birth"), ("1870", "death"))))
        self.assertEqual(len(found), 2)

    def test_rationale_names_the_contrary_artifact(self):
        """Q630"""
        self.claim["contradicting_artifact_ids"] = "A-3"
        for text in ("A-3 gives the baptism, not the birth.", "The age in a-3 is rounded.", "Wiek w A-3 jest zaokrąglony.",
                     "Возраст в A-3 округлён.", "Вік у (A-3) округлено.", "Das Alter in **A–3** ist gerundet."):
            with self.subTest(text=text):
                self.claim["rationale"] = text
                self.assertEqual(self.check(), ([], []))
                self.assertEqual(self.run_text("--strict")[0], 0)
        for text in ("Both name the child.", "A-30 is late.", "XA-3 is late.", "A-3", "A-3?", "(A-3; A-1)"):
            with self.subTest(text=text):
                self.claim["rationale"] = text
                errors, warnings = self.check()
                self.assertEqual((errors, len(warnings)), ([], 1), warnings)
                self.assertRegex(warnings[0], "C-1: status 'Proven' lists contradicting_artifact_ids; verify conflict "
                                              "resolution in rationale.*A-3")
        self.artifacts.append(dict(self.artifacts[2], artifact_id="A-4", independence_group="W", archival_reference="d. 9"))
        self.claim.update(contradicting_artifact_ids="A-3;A-4", rationale="A-3 gives the baptism.")
        warnings = self.check()[1]
        self.assertEqual(len(warnings), 1)
        self.assertIn("Name A-4", warnings[0])

    def test_open_conflict_keeps_its_warning(self):
        for text in ("A-3 contradicts this conclusion; conflict unresolved.", "A-3 nie zgadza się, konflikt nierozstrzygnięty.",
                     "Противоречие с A-3 не разрешено."):
            warnings = self.check(dict(self.claim, contradicting_artifact_ids="A-3", rationale=text))[1]
            self.assertIn("verify conflict resolution", " ".join(warnings), text)

    def test_uncited_leads_without_a_group(self):
        """Q547"""
        lead = dict(status="lead-only", directness="lead-only", originality="unknown")
        self.artifacts += [dict(lead, artifact_id=f"A-{n}") for n in range(10, 15)]
        self.assertEqual(self.check(), ([], []))
        code, out = self.run_text("--strict")
        self.assertEqual(code, 0)
        lines = [line for line in out.splitlines() if "independence_group" in line]
        self.assertEqual(len(lines), 1)
        self.assertRegex(lines[0], r"\b5\b.*A-10")
        self.assertEqual(self.summary()["uncited_leads_without_group"], [f"A-{n}" for n in range(10, 15)])
        missing = ["A-10: missing independence_group"]
        for name, row in (
            ("claims-register.csv", dict(claim_id="C-9", artifact_ids="A-10", status="Possible")),
            ("claims-register.csv", dict(claim_id="C-9", contradicting_artifact_ids="A-1,A-10", status="Possible")),
            ("person-register.csv", dict(person_id="P-9", source_artifact_ids="A-10")),
            ("event-register.csv", dict(event_id="E-1", person_ids="P-1", artifact_ids="A-10", status="Possible")),
            ("relationship-register.csv", dict(relationship_id="R-1", relationship_type="parent-of", person_a_id="P-1", person_b_id="P-2",
                                               supporting_artifact_ids="A-10", status="Possible")),
        ):
            with self.subTest(name=name):
                before = (self.case / name).read_bytes()
                rows = self.rows(name)
                self.write(name, *rows, row)
                result = audit.audit_case(self.case)
                self.assertEqual((result["errors"], result["warnings"]), ([], missing))
                self.assertEqual(len(result["summary"]["uncited_leads_without_group"]), 4)
                (self.case / name).write_bytes(before)
        # An artifact that someone checked is no fresh lead.
        self.artifacts[-1].update(status="verified")
        self.assertEqual(self.check(), ([], ["A-14: missing independence_group"]))
        self.artifacts = self.artifacts[:3]
        self.check()
        self.assertNotIn("independence_group", self.run_text()[1])

    def test_case_without_a_search_log(self):
        """Q549"""
        self.check()
        self.assertNotIn("search-log.csv", self.run_text()[1])
        self.assertEqual(self.summary()["search_log_checked"], "search-log.csv")
        (self.case / "search-log.csv").unlink()
        code, out = self.run_text("--strict")
        self.assertEqual(code, 0)
        self.assertRegex(out, "no search-log.csv.*search checks did not run.*--init")
        self.assertIsNone(self.summary()["search_log_checked"])
        self.assertIn("No errors or warnings found.", out)


class TestImports(Case):
    def load(self, *ids, **extra):
        path = self.case.parent / "export.json"
        path.write_text(json.dumps(dict(source="manual", source_or_domain="Mill Archive", query="Ada", items=[
            dict(id=i, source_title="Act") for i in ids], **extra)), encoding="utf-8")
        return leads.register(self.case, path, "Find Ada")["artifact_ids"]

    def drop(self, *ids):
        self.write("artifact-register.csv", *(r for r in self.rows("artifact-register.csv") if r["artifact_id"] not in ids))

    def test_deleted_id_is_not_reused(self):
        """Q728"""
        self.assertEqual(self.load("1", "2", "3", "4"), ["A-0001", "A-0002", "A-0003", "A-0004"])
        self.drop("A-0004")
        self.assertEqual(self.load("5"), ["A-0005"])
        self.drop("A-0005")
        self.write("search-log.csv")
        self.assertEqual(self.load("6"), ["A-0004"])  # Nothing names A-0004 or A-0005 now.
        self.drop("A-0004")
        self.write("search-log.csv")
        for name, row in (
            ("claims-register.csv", dict(claim_id="C-1", contradicting_artifact_ids="A-0004")),
            ("relationship-register.csv", dict(relationship_id="R-1", supporting_artifact_ids="A-0004")),
            ("artifact-region.csv", dict(region_id="X-1", artifact_id="A-0004")),
            ("event-register.csv", dict(event_id="E-1", artifact_ids="A-0001;A-0004")),
            ("person-register.csv", dict(person_id="P-1", source_artifact_ids="A-0004")),
            ("final-report.md", "Lee 1881 (A–0004)"), ("report.html", "<p>А-0004</p>"), ("research-state.md", "- [ ] A-0004"),
            ("requests/letter.md", "A-0004"), ("crops/X-1.json", '{"artifact_id": "A-0004"}'),
        ):
            with self.subTest(name=name):
                path = self.case / name
                path.parent.mkdir(exist_ok=True)
                before = path.read_bytes() if path.exists() else None
                if isinstance(row, dict):
                    self.write(name, row)
                else:
                    path.write_text(row, encoding="utf-8")
                self.assertEqual(self.load("7", "8"), ["A-0005", "A-0006"])
                self.drop("A-0005", "A-0006")
                self.write("search-log.csv")
                path.write_bytes(before) if before is not None else path.unlink()

    def test_id_with_a_wide_dash_is_not_reused(self):
        for dash in audit.DASHES:
            self.assertTrue(leads.ARTIFACT_MENTION.search(f"A{dash}0001"), ascii(dash))

    def test_other_numbers_do_not_move_the_next_id(self):
        """Q728"""
        self.load("1")
        (self.case / "final-report.md").write_text(
            "GARF, fond A-353, op. 1. DNA-2. A 2. A-20200101. AA-2. Акт 2, sygn. 2, Akte 2, справа 2.", encoding="utf-8")
        self.assertEqual(self.load("2", "3"), ["A-0002", "A-0003"])
        self.assertEqual(self.load("2", "4"), ["A-0002", "A-0004"])

    def test_register_marker(self):
        """Q546"""
        marker = b"\xef\xbb\xbf"
        names = ("artifact-register.csv", "search-log.csv")
        for name in names:
            path = self.case / name
            path.write_bytes(marker + path.read_bytes())
        self.load("1")
        self.load("2")
        for name in names:
            data = (self.case / name).read_bytes()
            self.assertTrue(data.startswith(marker))
            self.assertEqual(data.count(marker), 1)
            self.assertEqual(len(self.rows(name)), 2)
        self.write(names[0])
        self.load("3")
        self.assertFalse((self.case / names[0]).read_bytes().startswith(marker))
        self.assertTrue((self.case / names[1]).read_bytes().startswith(marker))



class TestLiving(unittest.TestCase):
    def test_short_birth_range_keeps_the_review(self):
        for value, expected in (("1900–99", "unknown"), ("1890/99", ""), ("1850-03", ""), ("1850-03-15", ""), ("1910/20", "unknown")):
            self.assertEqual(audit.possibly_living({"living_status": "unknown", "birth_estimate": value}), expected, value)


class TestRegions(unittest.TestCase):
    def test_missing_scan_names_its_path_and_folder(self):
        """Q688"""
        with tempfile.TemporaryDirectory() as folder:
            case = Path(folder)
            row = dict(region_id="X-1", artifact_id="A-1", box="0,0,1,1", locator="f. 3")
            for image, words in (("scans/p4.png", ("scans/p4.png", str(case / "scans"))), ("", ("image_path is blank",))):
                warnings = " ".join(audit.audit_regions([dict(row, image_path=image)], case, {"A-1": {}}, {})[1])
                for word in words:
                    self.assertIn(word, warnings)


if __name__ == "__main__":
    unittest.main()
