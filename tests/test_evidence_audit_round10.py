"""Audit fictional registers and reports for the tenth review."""
import csv
import io
import json
import re
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import evidence_audit as audit

ROOT = Path(__file__).resolve().parents[1]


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
        self.people(*(dict(person_id=f"P-{n}", living_status="deceased") for n in range(1, 6)))

    def write(self, name, *rows):
        with (self.case / name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=audit.REGISTER_SCHEMAS[name])
            writer.writeheader()
            writer.writerows(rows)

    def people(self, *rows):
        self.write("person-register.csv", *rows)

    def events(self, *rows):
        """Write rows of person, type, written date, calendar, sorted date and an optional status."""
        self.write("event-register.csv", *(
            dict(event_id=f"E-{n}", person_ids=who, event_type=kind, date_as_written=written, calendar=calendar,
                 date_sorted=day, claim_ids="C-1", status=(*rest, "Proven")[0])
            for n, (who, kind, written, calendar, day, *rest) in enumerate(rows, 1)))

    def ties(self, *rows):
        self.write("relationship-register.csv", *(
            dict(dict(relationship_id=f"R-{n}", person_a_id="P-1", person_b_id="P-2", relationship_type="parent-of",
                      biological_legal_household="biological", supporting_artifact_ids="A-1;A-2", status="Proven",
                      rationale="Both name them."), **row) for n, row in enumerate(rows, 1)))

    def check(self, *claims):
        self.write("artifact-register.csv", *self.artifacts)
        self.write("claims-register.csv", *(claims or (self.claim,)))
        result = audit.audit_case(self.case)
        return result["errors"], result["warnings"]

    def quiet(self, *claims):
        self.assertEqual(self.check(*claims), ([], []))

    def one(self, pattern, *claims):
        errors, warnings = self.check(*claims)
        self.assertEqual((errors, len(warnings)), ([], 1), warnings)
        self.assertRegex(warnings[0], pattern)
        return warnings[0]

    def run_text(self, *args):
        with redirect_stdout(io.StringIO()) as out:
            code = audit.main(["--case-dir", str(self.case), *args])
        return code, out.getvalue()


class TestProof(Case):
    def test_rejected_artifact(self):
        """Q733"""
        for value in ("rejected", "Excluded", "rejected: another family"):
            with self.subTest(value=value):
                self.artifacts[1]["status"] = value
                self.one("^C-1: .*A-2.*rejected or excluded")
        self.quiet(dict(self.claim, status="Possible"))
        for value in ("verified", "", "not rejected", "accepted", "zweryfikowany", "проверено", "перевірено", "geprüft",
                      "nothing excluded", "excluded pages checked"):
            with self.subTest(value=value):
                self.artifacts[1]["status"] = value
                self.quiet()
        for artifact in self.artifacts[:2]:
            artifact["status"] = "rejected"
        self.one("^C-1: .*A-1, A-2")
        self.quiet(dict(self.claim, artifact_ids="A-3", contradicting_artifact_ids="A-1", status="Probable"))

    def test_relationship_types_that_the_audit_cannot_check(self):
        """Q853"""
        for value in ("", "father-of", "Mother of", "wife_of", "parent", "married to"):
            with self.subTest(value=value):
                self.ties(dict(relationship_type=value))
                self.one("^R-1: relationship_type.*parent-of.*spouse-of")
        for value in ("parent-of", "Parent of", "spouse-of", "spouse", "godparent-of", "sibling-of", "witness", "ojciec", "отец",
                      "батько", "Vater von", "grandfather-of", "stepmother-of"):
            with self.subTest(value=value):
                self.ties(dict(relationship_type=value))
                self.quiet()
        self.ties(dict(relationship_type=""), dict(relationship_type="son-of"))
        self.assertEqual([w[:4] for w in self.check()[1]], ["R-1:", "R-2:"])

    def test_spouses_who_are_parent_and_child(self):
        """Q934"""
        spouse = dict(relationship_type="spouse-of", biological_legal_household="legal")
        back = dict(spouse, person_a_id="P-2", person_b_id="P-1")
        for rows in (({}, spouse), ({}, back), (spouse, {})):
            with self.subTest(rows=rows):
                self.ties(*rows)
                self.assertIn("R-2", self.one("R-1.*P-1.*parent.*spouse of P-2"))
        for rows in (({}, dict(spouse, status="Disproven")), (dict(status="Disproven"), spouse), ({}, dict(spouse, status="Possible")),
                     (dict(biological_legal_household="adoptive"), spouse), ({}, dict(spouse, person_b_id="P-3")),
                     ({}, dict(spouse, relationship_type="godparent-of"))):
            with self.subTest(rows=rows):
                self.ties(*rows)
                self.quiet()
        other = dict(person_a_id="P-3", person_b_id="P-4")
        self.ties({}, spouse, other, dict(spouse, **other))
        self.assertEqual(len(self.check()[1]), 2)

    def test_blank_tie_type_beside_a_biological_one(self):
        """Q843"""
        blank, rejected = dict(biological_legal_household=""), dict(status="Disproven")
        for rows in ((blank, rejected), (rejected, blank), ({}, dict(blank, **rejected)), (dict(blank, **rejected), {})):
            with self.subTest(rows=rows):
                self.ties(*rows)
                self.one("R-2 and R-1: conflicting grades")
        for role in ("adoptive", "step", "legal", "przybrany", "приёмный"):
            for rows in ((blank, dict(rejected, biological_legal_household=role)), (dict(biological_legal_household=role), rejected)):
                with self.subTest(rows=rows):
                    self.ties(*rows)
                    self.quiet()
        self.ties(blank, {})
        self.quiet()
        self.ties(blank, dict(rejected, person_b_id="P-3"))
        self.quiet()


class TestDates(Case):
    def test_sorted_year_differs(self):
        """Q930"""
        for written, calendar, day in (("15 March 1879", "Gregorian", "1897-03-15"), ("15 March 1879", "", "2879"),
                                       ("15.03.1879", "Julian", "1897-03-27"), ("15 marca 1879 r.", "gregoriański", "1789-03-15"),
                                       ("1879-03-15", "", "1978-03-15"), ("15 марта 1879 г.", "юлианский", "1881-03-27"), ("15 марта 1879 года", "", "1897-03-15"),
                                       ("15 März 1879", "Julian", "1878"), ("1879-03", "", "1897-03"), ("15. März im Jahre 1879", "", "1897-03-15"),
                                       ("15 March in the year 1879", "", "1897-03-15"), ("15. März im Jahr 1879", "", "1897-03-15"), ("15. März des Jahres 1879", "Gregorian", "1897-03-15"),
                                       ("15 March, year 1879", "", "1897-03-15")):
            with self.subTest(written=written, day=day):
                self.events(("P-1", "birth", written, calendar, day))
                text = self.one("^E-1: ")
                self.assertIn("1879", text)
                self.assertIn(day, text)
        for written, calendar, day in (
            ("15 March 1879", "Gregorian", "1879-03-15"), ("25 December 1879", "Julian", "1880-01-06"), ("25 grudnia 1879", "", "1880-01-06"),
            ("20 Nisan 5639", "Hebrew", "1879-04-13"), ("20 Nisan 5639", "", "1879-04-13"), ("Ramadan 1296", "", "1879-08"),
            ("Ramadan 1296", "Islamic", "1879-08"), ("10 February 1720", "Old Style", "1721-02-21"), ("10 February 1720/21", "", "1721-02-21"),
            ("5 ventôse an VII", "Republican", "1799-02-23"), ("aged 34 in 1879", "", "1845"), ("lat 34, akt z 1879", "", "1845"),
            ("34 лет в 1879 году", "", "1845"), ("34 роки у 1879 році", "", "1845"), ("34 года в 1879 году", "", "1845"), ("34 years in 1879", "", "1845"), ("in his 30th year, 1879", "", "1849"),
            ("34 Jahre alt, 1879", "", "1845"), ("im 45. Jahre, 1879", "", "1834"), ("im 45. Jahre 1879", "", "1834"),
            ("im dreißigsten Jahre 1879", "", "1849"), ("im 45. Jahr 1879", "", "1834"), ("aged 45 years, 1879", "", "1834"), ("in his 45th year 1879", "", "1834"),
            ("vor dem Jahre 1879", "", "1870"), ("aged 45 in the year 1879", "", "1834"),
            ("1850s", "", "1855"), ("1850-е годы", "", "1855"), ("before 1850", "", "1849"), ("до 1850", "", "1849"), ("1879-80", "", "1880"),
            ("born 1845, act of 1879", "", "1845"), ("15 March 79, act 1234", "", "1879-03-15"), ("wiosna", "", "1879"),
            ("Meiji 12", "", "1879"), ("15/27 марта 1879", "Julian", "1879-03-27"), ("15 March 1879", "unknown", "1897-03-15")):
            with self.subTest(written=written, calendar=calendar):
                self.events(("P-1", "baptism", written, calendar, day))
                self.quiet()
        self.events(("P-1", "baptism", "1 May 1879", "", "1897-05-01"), ("P-2", "baptism", "1 May 1880", "", "1808-05-01"))
        self.assertEqual([w[:4] for w in self.check()[1]], ["E-1:", "E-2:"])

    def test_child_born_after_the_death_of_a_parent(self):
        """Q933"""
        def life(died, born, **tie):
            self.events(("P-1", "death", "x", "", died), ("P-2", "birth", "x", "", born))
            self.ties(tie)

        for died, born in (("1850", "1860"), ("1850", "1852"), ("1850-03-01", "1851-03-02"), ("1850-03", "1851-04")):
            with self.subTest(died=died, born=born):
                life(died, born)
                self.one("^R-1: .*E-2 of P-2.*E-1 of P-1")
        for died, born in (("1850", "1850"), ("1850", "1851"), ("1850-03-01", "1850-11-20"), ("1850-03-01", "1851"), ("1850-12", "1851-12"),
                           ("1850", "1830"), ("", "1860")):
            with self.subTest(died=died, born=born):
                life(died, born)
                self.quiet()
        for change in (dict(biological_legal_household="adoptive"), dict(biological_legal_household=""), dict(status="Disproven"),
                       dict(status="Possible"), dict(relationship_type="spouse-of"), dict(relationship_type="godparent-of")):
            with self.subTest(change=change):
                life("1850", "1860", **change)
                self.quiet()
        # A parent who was a child at the birth and died before it: two faults.
        self.events(("P-1", "death", "x", "", "1850"), ("P-2", "birth", "x", "", "1860"), ("P-1", "birth", "x", "", "1848"))
        self.ties({})
        self.assertEqual([w[:4] for w in self.check()[1]], ["R-1:", "R-1:"])

    def test_words_for_birth_and_death(self):
        """Q935"""
        for kind, use in (("born", "birth"), ("Died", "death"), ("Geburt", "birth"), ("Tod", "death"), ("urodzenie", "birth"), ("zgon", "death"),
                          ("рождение", "birth"), ("смерть", "death"), ("народження", "birth"), ("naissance", "birth"), ("décès", "death")):
            with self.subTest(kind=kind):
                self.events(("P-1", kind, "1880", "", "1880"))
                self.one(f"^E-1: .*event_type.*{use}")
        for kind in ("birth", "death", "marriage", "baptism", "burial", "born abroad, moved to Vale", "chrzest", "крещение", "хрещення", "Taufe",
                     "stillbirth", "pogrzeb"):
            with self.subTest(kind=kind):
                self.events(("P-1", kind, "1880", "", "1880"))
                self.quiet()
        self.events(("P-1", "born", "1880", "", "1880"), ("P-1", "died", "1870", "", "1870"))
        self.assertEqual([w[:4] for w in self.check()[1]], ["E-1:", "E-2:"])


class TestPrivacy(Case):
    def listed(self, text, *people, name="final-report.md"):
        self.people(*people)
        for old in ("final-report.md", "report.html"):
            (self.case / old).unlink(missing_ok=True)
        (self.case / name).write_text(text, encoding="utf-8")
        self.quiet()
        out = self.run_text()[1]
        for person in people:
            for field in ("preferred_label", "names_as_written", "normalized_name_variants"):
                for label in filter(None, person.get(field, "").split("; ")):
                    self.assertNotIn(label, out)
        return json.loads(self.run_text("--json")[1])["summary"]["people_to_review_in_report"]

    def test_link_with_a_key(self):
        """Q943"""
        for link in ("https://ex.org/r?id=1&token=abcSECRET", "https://ex.org/r?id=1&session=SECRET", "https://ada:SECRET@ex.org/r",
                     "Scan: https://ex.org/r;jsessionid=SECRET?x=1", "https://ex.org/r?session=SECRET&token=abc",
                     "https://ex.org/r?session=SECRET&token=%5Bhidden%5D"):
            with self.subTest(link=link):
                self.artifacts[0]["source_url_or_path"] = link
                self.assertNotIn("SECRET", self.one("^A-1: source_url_or_path.*login or .*key"))
        for link in ("https://ex.org/r?id=1", "https://ex.org/r?token=&id=1", "https://ex.org/?token=%5Bhidden%5D", "https://ex.org/?token=%5bhidden%5d&id=1",
                     "https://ex.org/?token=[hidden]", "https://www.familysearch.org/ark:/61903/3:1:3QS7-L9?i=12&cc=14",
                     "https://szukajwarchiwach.example/jednostka/12?_Jednostka_id=9", "sources/ada token=1.jpg", "https://ex.org/поиск?стр=4",
                     "https://ex.org/r?record_key=12", "?", ""):
            with self.subTest(link=link):
                self.artifacts[0]["source_url_or_path"] = link
                self.quiet()
        for artifact in self.artifacts[:2]:
            artifact["source_url_or_path"] = f"https://ex.org/{artifact['artifact_id']}?token=abc"
        self.assertEqual([w[:4] for w in self.check()[1]], ["A-1:", "A-2:"])

    def test_unknown_living_status(self):
        """Q929"""
        for value in ("alive", "жив", "dead", "żyje", "deceased 1950", "alive, Anna Mill"):
            with self.subTest(value=value):
                self.people(dict(person_id="P-1", living_status=value, preferred_label="Anna Mill"))
                text = self.one("^P-1: living_status.*living, deceased or unknown")
                self.assertNotIn("Anna", text)
        for value in ("living", "Living", "deceased", "Deceased", "unknown", "", "living (redacted)", "?", "brak", "brak danych", "нет данных",
                      "немає даних", "неизвестно", "невідомо", "unbekannt", "keine Angaben", "not known"):
            with self.subTest(value=value):
                self.people(dict(person_id="P-1", living_status=value))
                self.quiet()
        self.people(dict(person_id="P-1", living_status="alive"), dict(person_id="P-2", living_status="dead"))
        self.assertEqual([w[:4] for w in self.check()[1]], ["P-1:", "P-2:"])

    def test_living_person_with_a_death_event(self):
        """Q748"""
        def person(status, *event):
            self.people(dict(person_id="P-1", living_status=status), dict(person_id="P-2", living_status="deceased"))
            self.events(event)

        for day in ("1990", ""):
            person("living", "P-1", "death", "1990", "", day)
            self.one("^P-1: .*living.*E-1")
        for status, *event in (("deceased", "P-1", "death", "1990", "", "1990"), ("unknown", "P-1", "death", "1990", "", "1990"),
                               ("living", "P-2", "death", "1990", "", "1990"), ("living", "P-1", "death", "1990", "", "1990", "Possible"),
                               ("living", "P-1", "birth", "1990", "", "1990"), ("living", "P-1;P-2", "death", "1990", "", "1990"),
                               ("living", "P-1", "death of a parent", "1990", "", "1990")):
            with self.subTest(status=status, event=event):
                person(status, *event)
                self.quiet()

    def test_maiden_names_and_variants(self):
        """Q948"""
        anna = dict(person_id="P-1", living_status="living", preferred_label="Anna Mill", names_as_written="Anna Stein; Anna Mill",
                    normalized_name_variants="Анна Милль; Stein, Hanna; Anna")
        for text in ("Anna Stein married.", "Анна Милль was born.", "Hanna Stein", "Stein, Hanna", "Anna Mill"):
            with self.subTest(text=text):
                self.assertEqual(self.listed(text, anna), ["P-1 (living)"])
        for text in ("Anna Steiner", "Anna", "Stein", "Анна Мельник", "Johanna Stein", "Jan Stein"):
            with self.subTest(text=text):
                self.assertEqual(self.listed(text, anna), [])
        self.assertEqual(self.listed("Anna Stein", dict(anna, living_status="deceased")), [])
        self.assertEqual(self.listed("a living person", dict(anna, names_as_written="living person")), [])

    def test_surname_first_and_html_labels(self):
        """Q959"""
        anna = dict(person_id="P-0003", living_status="living", preferred_label="Anna Mill")
        for text in ("Mill, Anna", "MILL Anna", "- Mill, Anna, 1980", "| Mill, Anna |", "Photo of Mill, Anna", "Familie MILL Anna", "Rodzina MILL Anna", "Familie MILL, Anna", "Mill, Jan; Mill, Anna"):
            with self.subTest(text=text):
                self.assertEqual(self.listed(text, anna), ["P-0003 (living)"])
        for text in ("Mill, Annabel", "Jan Mill, Anna Berg and Eva", "Mill", "Anna, Mill owner", "Mill. Anna", "Eva Mill, Anna", "Jan Mill, Anna and Eva", "JAN MILL, ANNA AND EVA", "Jan Mill (Anna)",
                     "Mill\n\nAnna"):
            with self.subTest(text=text):
                self.assertEqual(self.listed(text, anna), [])
        maria = dict(anna, preferred_label="Анна Мария Мельник")
        self.assertEqual(self.listed("Мельник, Анна Мария", maria), ["P-0003 (living)"])
        self.assertEqual(self.listed("Мельник, Анна Петровна", maria), [])
        self.assertEqual(self.listed("Семья МИЛЛЬ Анна", dict(anna, preferred_label="Анна Милль")), ["P-0003 (living)"])
        self.assertEqual(self.listed("Том I Анна", dict(anna, preferred_label="Анна I")), [])
        for page in ("<title>Anna Mill and family</title>", '<img alt="Anna Mill at home">', "<p>Mill, Anna</p>", '<img src="a.jpg" alt="x" title="Anna Mill"/>',
                     '<a aria-label="Anna Mill">x</a>', "<title>Family of Anna&nbsp;Mill</title><p>x</p>", '<table><tr><td><img alt="Anna Mill"></td></tr></table>'):
            with self.subTest(page=page):
                self.assertEqual(self.listed(page, anna, name="report.html"), ["P-0003 (living)"])
        for page in ("<title>Anna Miller</title>", '<title>Anna</title><img alt="Mill">', "<script>Anna Mill</script>", '<img alt>',
                     '<img alt="Anna"><img alt="Mill">', '<img data-x="Anna Mill">'):
            with self.subTest(page=page):
                self.assertEqual(self.listed(page, anna, name="report.html"), [])
        # Hidden labels hold no grades to compare.
        page = '<title>C-1 (Possible)</title><p>Text.</p><img alt="C-1 (Possible)"><p>C-1 (Proven)</p>'
        self.assertEqual(self.listed(page, anna, name="report.html"), [])


    def test_unknown_status_and_full_name(self):
        """Q949"""
        jan = dict(person_id="P-1", living_status="unknown", preferred_label="Jan Mill", birth_estimate="1950")
        for change, shown in (({}, "unknown"), (dict(living_status=""), "not recorded"), (dict(birth_estimate=""), "unknown"),
                              (dict(living_status="brak danych", birth_estimate="1990"), "unknown"), (dict(living_status="living"), "living")):
            for text, name in (("Jan Mill lives here.", "final-report.md"), ("<p>Jan Mill</p>", "report.html")):
                with self.subTest(change=change, name=name):
                    self.assertEqual(self.listed(text, dict(jan, **change), name=name), [f"P-1 ({shown})"])
        for change in (dict(birth_estimate="1850"), dict(birth_estimate="ok. 1850"), dict(birth_estimate="около 1850"), dict(living_status="deceased"),
                       dict(living_status="", birth_estimate="1850-1855"), dict(preferred_label="Jan"), dict(preferred_label="Unknown Mill")):
            with self.subTest(change=change):
                self.assertEqual(self.listed("Jan Mill and an unknown Mill", dict(jan, **change)), [])


class TestSearches(Case):
    def test_not_found_without_a_scope(self):
        """Q936"""
        for status in ("not-found", "Not found", "negative"):
            for blank in ("", "?", "-"):
                with self.subTest(status=status, blank=blank):
                    self.write("search-log.csv", dict(search_id="S-1", result_status=status, query=blank, filters=blank))
                    self.one("^S-1: result_status=.*query or filters")
        for change in (dict(query="surname Mill"), dict(filters="1850-1860"), dict(query="Ковальский"), dict(query="Мельник", filters="Київ"),
                       dict(query="nazwisko Młyn"), dict(result_status="partial"), dict(result_status="not found in index 2")):
            with self.subTest(change=change):
                self.write("search-log.csv", dict(dict(search_id="S-1", result_status="not-found"), **change))
                self.quiet()
        self.write("search-log.csv", dict(search_id="S-1", result_status="not-found", blocker="login"),
                   dict(search_id="S-2", result_status="not-found"))
        warnings = self.check()[1]
        self.assertEqual([w[:4] for w in warnings], ["S-1:", "S-2:"])
        self.assertRegex(warnings[0], "with a blocker.*query or filters")
        (self.case / "search-log.csv").write_text("search_id,result_status,artifact_ids\nS-1,not-found,\n", encoding="utf-8")
        self.quiet()

    def test_search_without_an_outcome(self):
        """Q318"""
        self.write("search-log.csv", dict(search_id="S-1", query="Private query"), dict(search_id="S-2", query="x"))
        warnings = self.check()[1]
        self.assertEqual([w[:4] for w in warnings], ["S-1:", "S-2:"])
        self.assertRegex(warnings[0], "result_status is blank.*not-found")
        self.assertNotIn("Private", warnings[0])
        for status in ("found elsewhere", "brak w indeksie", "не найдено", "не знайдено", "nichts gefunden", "partial", "page_missing", "awaiting reply"):
            with self.subTest(status=status):
                self.write("search-log.csv", dict(search_id="S-1", query="x", result_status=status))
                self.quiet()

    def test_unfinished_searches(self):
        """Q436"""
        self.write("search-log.csv", *(
            dict(search_id=f"S-{n}", result_status=status, query="Private query", blocker="login" if "lock" in status else "")
            for n, status in enumerate(("blocked", "partial", "found elsewhere", "Partial", "not-found", "partial index read"), 1)))
        self.quiet()
        code, out = self.run_text("--strict")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"(?m)^Unfinished searches: blocked: S-1; partial: S-2, S-4\.")
        self.assertNotIn("Private", out)
        found = json.loads(self.run_text("--json")[1])["summary"]["unfinished_searches"]
        self.assertEqual(found, {"blocked": ["S-1"], "partial": ["S-2", "S-4"]})
        self.write("search-log.csv", dict(search_id="S-1", result_status="not-found", query="Ada"))
        self.assertNotIn("Unfinished", self.run_text()[1])


class TestReport(unittest.TestCase):
    statuses = {"C-1": "Probable", "C-2": "Unresolved", "R-1": "Proven", "BIRTH": "Proven"}

    def errors(self, text):
        return audit.audit_markdown_report(text, {}, self.statuses, [])[0]

    def fails(self, text, *expected):
        with self.subTest(text=text):
            self.assertEqual(self.errors(text), [
                f"final-report.md:{line}: {item} is {grade!r} in report, but {self.statuses[item]!r} in register"
                for line, item, grade in expected])

    def passes(self, *texts):
        for text in texts:
            self.fails(text)

    def test_grade_in_a_list_line(self):
        """Q842"""
        for text in ("- C-1: Proven", "- **C-1:** Proven", "- C-1 – Proven, act 42", "* C-1 - **Proven**.", "1. C-1: Proven", "- **C-1**: Proven (A-1)",
                     "- C-1: Proven; C-2: Unresolved", "- C–1: Proven"):
            self.fails(text, (1, "C-1", "Proven"))
            self.passes(text.replace("Proven", "Probable"))
        self.fails("### Current findings\nHistory was checked.\n\n- C-1: Proven", (4, "C-1", "Proven"))
        self.fails("The earlier note is gone.\n- C-1: Proven", (2, "C-1", "Proven"))
        for text in ("- C-1: Proven, not Probable", "- C-1: Proven, not only Probable", "- C-1: Proven, nie Possible", "- C-1: Proven (not Probable)"):
            self.fails(text, (1, "C-1", "Proven"))
        self.passes("- C-1: Proven, not Probable, now Possible", "**Earlier grades:**\n\n- C-1: Proven", "## History\n\nText.\n\n- C-1: Proven")
        self.fails("- C-1, C-2: Proven", (1, "C-1", "Proven"), (1, "C-2", "Proven"))
        self.fails("- C-1: Proven\n- C-2: Possible", (1, "C-1", "Proven"), (2, "C-2", "Possible"))
        self.passes("- C-1: proven by two acts", "- C-1: Proven by two acts?", "- C-1: Proven → Probable", "- C-1: Proven, now Probable", "- C-1: Proven?",
                    "- C-1: Possible address in Mill", "- C-1: udowodnione", "- C-1: Доказано", "- C-1: доведено", "- C-1: bewiesen",
                    "- Birth: Possible", "- A-1: Proven", "C-1: act 42", "- C-1: Proven (old grade)",
                    "## Previous grades\n\n- C-1: Proven", "Earlier grades:\n- C-1: Proven\n- C-2: Proven", "- C-1: Probable, not Proven",
                    "- [ ] C-1: Proven or not", "- C-1–C-2: Proven")

    def test_grade_before_the_claim(self):
        """Q928"""
        for text in ("Jan was born in 1879 (Proven, C-1).", "(Proven: C-1)", "[Proven, C-1]", "[Proven: C-1]", "Proven (C-1)", "Born 1879, **Proven** (C-1).",
                     "(**Proven**, C-1)", "Ur. 1879 (Proven, C-1).", "Род. 1879 (Proven – C-1)."):
            self.fails(text, (1, "C-1", "Proven"))
            self.passes(text.replace("Proven", "Probable"))
        self.fails("Born (Proven, C-1), died (Possible, C-2).", (1, "C-1", "Proven"), (1, "C-2", "Possible"))
        self.fails("Proven (C-1), Possible (C-2)", (1, "C-1", "Proven"), (1, "C-2", "Possible"))
        self.fails("(Proven, C-1, C-2)", (1, "C-1", "Proven"), (1, "C-2", "Proven"))
        self.passes("(proven by two acts, see C-1)", "(Proven by two acts, C-1)", "(Proven, see C-1)", "(proven, C-1)", "not Proven (C-1)",
                    "previously Proven (C-1)", "R-1 is Proven (C-1).", "The link R-1 is\nProven (C-1).", "### R-1\n**Status:** Proven (C-1)",
                    "[R-1: Proven] (C-1)", "### R-1\n**Conclusion:** Proven (C-1)", "The tie is Proven (R-1; C-1).", "R-1 – Proven (C-1)", "Proven (C-1) → Probable", "It becomes Proven (C-1) with the act.",
                    "| Name | Notes |\n|---|---|\n| Ada | born, Proven (C-1) |", "udowodnione (C-1)", "доказано (C-1)", "доведено (C-1)", "bewiesen (C-1)",
                    "(Proven, A-1)", "(Proven, act 42)", "P-1 parent-of P-2: Proven (C-1)", "Possible places (C-1)")

    def test_father_mother_son_and_daughter_in_headings(self):
        """Q844"""
        ties = {"R-1": dict(person_a_id="P-1", relationship_type="parent-of", person_b_id="P-2")}

        def errors(heading, kind="parent-of"):
            ties["R-1"]["relationship_type"] = kind
            return audit.audit_markdown_report(f"### {heading}", {}, self.statuses, [], ties, {"P-1", "P-2", "P-3"})[0]

        for heading in ("R-1: P-2 is the father of P-1", "R-1: P-1 son of P-2", "R-1: P-2 mother of P-1", "R-1: P-1, daughter of Jan (P-2)",
                        "R-1: Jan (P-2) **father of** Anna (P-1)", "R-1: P-3 is the father of P-2"):
            with self.subTest(heading=heading):
                found = errors(heading)
                self.assertEqual(len(found), 1)
                self.assertRegex(found[0], r"^final-report\.md:1: R-1 is .*but 'P-1 parent-of P-2' in register")
        self.assertEqual(len(errors("R-1: P-1 father of P-2", "spouse-of")), 1)
        for heading in ("R-1: P-1 is the father of P-2", "R-1: P-2 son of P-1", "R-1: P-2, daughter of Jan (P-1)", "R-1: P-1 mother of P-2",
                        "R-1: P-2 is not the father of P-1", "R-1: Is P-2 the father of P-1?", "R-1: P-2 grandfather of P-1", "R-1: P-2 step-father of P-1",
                        "R-1: P-2 step father of P-1", "R-1: P-2 (son of Eva) and P-1", "R-1: P-2, father of the wife of P-1",
                        "R-1: P-2 and the father of P-1", "R-1: P-2 ojciec P-1", "R-1: P-2 отец P-1", "R-1: P-2 батько P-1", "R-1: P-2 Vater von P-1",
                        "R-1: P-2's father of record, P-1"):
            with self.subTest(heading=heading):
                self.assertEqual(errors(heading), [])

    def test_prepared_date(self):
        """Q737"""
        template = (ROOT / "assets/final-report.template.md").read_text(encoding="utf-8")
        self.assertRegex(template, r"(?m)^Prepared: \[YYYY-MM-DD\]$")
        self.assertEqual(self.errors("# Report\n\nPrepared: [YYYY-MM-DD]"), ["final-report.md:3: unfilled template prompt [YYYY-MM-DD]"])
        self.passes("Prepared: 2026-12-27", "Dates use the form [YYYY-MM-DD].", "Prepared: 27 grudnia 2026", "Prepared: [2026-12-27]",
                    "Prepared: [YYYY-MM-DD](#dates)")

    def test_new_patterns_are_fast(self):
        ties = {"R-1": dict(person_a_id="P-1", relationship_type="parent-of", person_b_id="P-2")}
        for char in ("a", "-", "–", "*", "_", "(", "[", " ", "C-1, ", "(Proven, C-1", "Proven (C-1", "Proven ", "is the ", "father of ", "- ", "1", ":", "not ", "(old "):
            text = char * (20_000 // len(char))
            for page in (text, f"- C-1{text}: Proven", f"(Proven, C-1{text}", f"Proven (C-1{text}", f"### R-1: P-2 {text} father of {text} P-1",
                         f"- C-1: Proven{text}x"):
                start = time.process_time()
                audit.audit_markdown_report(page, {}, self.statuses, [], ties, {"P-1", "P-2"})
                self.assertLess(time.process_time() - start, 1, page[:40])
            start = time.process_time()
            audit.written_year_differs("", f"1879 {text}", "1897-01-01")
            audit.link_holds_key(f"https://ex.org/?{text}")
            audit.link_holds_key("https://ex.org/?u=" * 1_200)
            audit.link_holds_key("https://ex.org/?token=%5Bhidden%5D" * 600)
            audit.named_labels(text, [dict(person_id="P-1", preferred_label=f"Anna {text}", names_as_written=text)])
            self.assertLess(time.process_time() - start, 1, char)


class TestState(Case):
    def test_state_headings_match_the_guide(self):
        """Q868"""
        guide = (ROOT / "references/vault-templates.md").read_text(encoding="utf-8")
        block = guide.split("### `research-state.md`")[1].split("```")[1]
        wanted = re.findall(r"(?m)^## .+$", block)
        self.assertGreater(len(wanted), 4)
        state = self.case / "research-state.md"
        self.assertEqual(re.findall(r"(?m)^## .+$", state.read_text(encoding="utf-8")), wanted)
        old = "# Research State\n\n## Open Questions\n- Who was Ada?\n"
        state.write_text(old, encoding="utf-8")
        self.quiet()
        with redirect_stdout(io.StringIO()):
            self.assertEqual(audit.init_case(self.case), 0)
        self.assertEqual(state.read_text(encoding="utf-8"), old)

    def test_complete_case_gives_no_warning(self):
        """The new checks leave a full, clean case alone."""
        self.artifacts[0]["source_url_or_path"] = "https://ex.org/r?id=1"
        self.people(dict(person_id="P-1", living_status="deceased", preferred_label="Jan Mill"),
                    dict(person_id="P-2", living_status="deceased", preferred_label="Eva Mill"),
                    dict(person_id="P-3", living_status="unknown", birth_estimate="1840"), dict(person_id="P-4", living_status="living"))
        self.ties({}, dict(person_a_id="P-3", person_b_id="P-1", relationship_type="spouse-of", biological_legal_household="legal"))
        self.events(("P-1", "birth", "3 May 1850", "Gregorian", "1850-05-03"), ("P-2", "birth", "25 December 1879", "Julian", "1880-01-06"),
                    ("P-1", "death", "1900", "", "1900"), ("P-1;P-3", "marriage", "1875", "", "1875"))
        self.write("search-log.csv", dict(search_id="S-1", result_status="found", artifact_ids="A-1", query="Mill"),
                   dict(search_id="S-2", result_status="not-found", query="Mill", filters="1850-1860"))
        (self.case / "final-report.md").write_text(
            "# Report\n\nPrepared: 2026-12-27\n\nEva was born in 1880 (Proven, C-1).\n\n- C-1: Proven\n\n"
            "### R-1: P-1 is the father of P-2\n\n**Status:** Proven (C-1)\n\nR-2 is Proven (C-1).\n", encoding="utf-8")
        self.quiet()
        self.assertEqual(self.run_text("--strict")[0], 0)


if __name__ == "__main__":
    unittest.main()
