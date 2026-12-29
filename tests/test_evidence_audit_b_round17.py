"""Audit fictional registers and reports for the seventeenth review, second part."""
import time
import unittest
from datetime import datetime, timezone

from scripts import evidence_audit as audit
from tests.test_evidence_audit_round16 import Case as BaseCase


class Case(BaseCase):
    def states(self, *states):
        """Register one dead person for each candidate_status."""
        self.people(*(dict(person_id=f"P-000{n}", living_status="deceased", candidate_status=state) for n, state in enumerate(states, 1)))


class TestIdentity(Case):
    def test_merge_into_a_missing_person_or_in_a_circle(self):
        """Q1238"""
        for state in ("merged into P-0099", "Merged into P-0099: same act", "duplicate of P-0099", "same person as P-0099", "merged into P-0099, see P-0001", "merged with P-0099",
                      "merged into Jan (P-0099)", "merge into P-0099"):
            with self.subTest(state=state):
                self.states("", "", state)
                self.assertRegex(self.one(r"^P-0003: candidate_status names P-0099, "), "person-register.csv.*Correct the ID")
        self.states("merged into P-0002", "merged into P-0001", "")
        self.assertIn("Decide who stays", self.one(r"^P-0001, P-0002: .*circle"))
        self.states("merged into P-0002", "merged into P-0003", "duplicate of P-0001", "merged into P-0002")
        self.one(r"^P-0001, P-0002, P-0003: .*circle")
        # Two faults side by side, and one missing person who took over two rows.
        self.states("merged into P-0002", "merged into P-0001", "merged into P-0099", "merged into P-0099")
        warnings = self.check()[1]
        self.assertEqual(len(warnings), 2, warnings)
        self.assertRegex("\n".join(warnings), r"(?m)^P-0003, P-0004: candidate_status names P-0099")
        self.assertRegex("\n".join(warnings), r"(?m)^P-0001, P-0002: .*circle")
        self.states("merged into P-0002", "merged into P-0001", "merged into P-0004", "merged into P-0003")
        self.assertEqual([w.partition(":")[0] for w in self.check()[1]], ["P-0001, P-0002", "P-0003, P-0004"])
        for states in (("", "merged into P-0001", "merged into P-0002"), ("", "merged into P-0001; P-0099 was a slip"), ("", "merged from P-0099"), ("", "merged into Jan Nowak (P-0001), act 42"),
                       ("merged with P-0002", "merged into P-0001"), ("", "Duplicate of P-0001"), ("candidate", "rejected: not P-0099"), ("", "scalono wpisy z akt"), ("", "объединён"),
                       ("", "об'єднано"), ("", "zusammengeführt"), ("", "merged with records of P-0099"), ("", "possible duplicate of P-0099"), ("", "same as P-0099?")):
            with self.subTest(states=states):
                self.states(*states)
                self.silent()

    def test_merge_that_names_nobody(self):
        """Q1238: without an ID the row gets a note, as other unclear words for a merge do."""
        for state in ("merged", "merged into Jan Nowak", "merged into P-0002", "merged: see act 42"):
            with self.subTest(state=state):
                self.states("", state)
                text = self.note("^P-0002: candidate_status .*names no other person.*merged into ID")
                self.assertNotIn("Nowak", text)


class TestProof(Case):
    def ring(self, *pairs, **more):
        self.ties(*(dict(dict(person_a_id=f"P-{a}", person_b_id=f"P-{b}"), **more) for a, b in pairs))

    def test_loop_of_parent_links(self):
        """Q952"""
        three = (1, 2), (2, 3), (3, 1)
        for more in ({}, dict(biological_legal_household=""), dict(status="Probable"), dict(biological_legal_household="adoptive"), dict(relationship_type="Parent of")):
            with self.subTest(more=more):
                self.ring(*three, **more)
                self.assertIn("P-1, P-2, P-3", self.one("^R-1, R-2, R-3: .*circle.*direction"))
        self.ring((1, 2), (2, 3), (3, 4), (4, 5), (5, 1))
        self.one("^R-1, R-2, R-3, R-4, R-5: ")
        # A second loop through the same people, and a loop beside two people who are each other's parents.
        self.ring((1, 2), (2, 3), (3, 1), (2, 4), (4, 1), biological_legal_household="")
        self.assertEqual([w.partition(":")[0] for w in self.check()[1]], ["R-1, R-2, R-3", "R-1, R-4, R-5"])
        self.ring((1, 2), (2, 1), (2, 3), (3, 1), biological_legal_household="")
        self.assertEqual([w.partition(":")[0] for w in self.check()[1]], ["R-2 and R-1", "R-1, R-3, R-4"])
        self.ring((1, 2), (2, 1))
        self.one("^R-2 and R-1: each person is the other's parent")
        self.ring((1, 2), (1, 3), (2, 4), (3, 4), (4, 5))
        self.quiet()
        for more in (dict(status="Possible"), dict(status="Unresolved"), dict(status="Disproven"), dict(relationship_type="godparent-of"), dict(relationship_type="spouse-of"),
                     dict(biological_legal_household="step"), dict(person_b_id="P-4"), dict(relationship_type="chrzestny")):
            with self.subTest(more=more):
                self.ties(dict(person_a_id="P-1", person_b_id="P-2"), dict(person_a_id="P-2", person_b_id="P-3"), dict(dict(person_a_id="P-3", person_b_id="P-1"), **more))
                self.assertEqual([w for w in self.check()[1] if "circle" in w], [])

    def test_each_other_s_parent_with_different_roles(self):
        """Q952"""
        def two(first, second, **more):
            self.ties(dict(person_a_id="P-1", person_b_id="P-2", biological_legal_household=first),
                      dict(dict(person_a_id="P-2", person_b_id="P-1", biological_legal_household=second), **more))
        for first, second in (("biological", ""), ("", "biological"), ("biological", "adoptive"), ("step", "biological"), ("household", "biological")):
            with self.subTest(roles=(first, second)):
                two(first, second)
                self.assertIn("Check the direction and the roles", self.one("^R-2 and R-1: each person is the other's parent"))
        # Rows that repeat a link add no second warning.
        self.ties(*(dict(person_a_id=f"P-{a}", person_b_id=f"P-{b}", biological_legal_household=role)
                    for a, b, role in ((1, 2, "biological"), (2, 1, ""), (2, 1, "adoptive"), (1, 2, "adoptive"))))
        self.assertEqual(len([w for w in self.check()[1] if "other's parent" in w]), 1)
        for more in (dict(status="Possible"), dict(status="Disproven"), dict(relationship_type="spouse-of"), dict(relationship_type="godparent-of"), dict(person_b_id="P-3")):
            with self.subTest(more=more):
                two("biological", "", **more)
                self.assertEqual([w for w in self.check()[1] if "other's parent" in w], [])

    def test_long_loop(self):
        """Q952"""
        self.people(*(dict(person_id=f"P-{n}", living_status="deceased") for n in range(3000)))
        self.ring(*((n, (n + 1) % 3000) for n in range(3000)))
        self.one("^R-1, R-2, R-3, R-4, R-5 and 2995 more: .*circle")

    def test_groups_of_the_cited_artifacts(self):
        """Q1130"""
        self.artifacts[0]["independence_group"] = "APB-DOL-1879-B028"
        claim = dict(self.claim, supporting_independence_groups="APB-DOL-1879-B28; Y")
        self.assertEqual(self.check(claim)[0], ["C-1: declared independence_group 'APB-DOL-1879-B28' is not backed by any cited artifact_ids. "
                                                "The cited artifacts hold: APB-DOL-1879-B028 (A-1). Correct the group or the artifacts."])
        self.ties(dict(independence_groups="APB-DOL-1879-B28", claim_ids="C-1", supporting_artifact_ids="A-1; A-3"))
        errors = self.check(dict(claim, supporting_independence_groups=""))[0]
        self.assertEqual(len(errors), 1)
        self.assertRegex(errors[0], r"^R-1: declared .* is not backed by any supporting artifact\. The cited artifacts hold: APB-DOL-1879-B028 \(A-1\), Z \(A-3\), Y \(A-2\)\.")
        self.ties()
        self.artifacts[1]["independence_group"] = "apb-dol-1879-b028"
        errors = self.check(dict(self.claim, supporting_independence_groups="Q1; Q2"))[0]
        self.assertEqual([("hold: APB-DOL-1879-B028 (A-1, A-2)." in e) for e in errors], [True, False])  # One list for each row.
        # Without another group the message stays as it was.
        errors = self.check(dict(self.claim, artifact_ids="", status="Unresolved", supporting_independence_groups="Q1"))[0]
        self.assertEqual(errors, ["C-1: declared independence_group 'Q1' is not backed by any cited artifact_ids"])
        self.artifacts[0]["independence_group"] = "book of anna@example.org"
        self.assertNotIn("anna@", self.check(dict(self.claim, supporting_independence_groups="Q1"))[0][0])
        self.artifacts[0]["independence_group"], self.artifacts[1]["independence_group"] = "X", "Y"
        self.quiet(dict(self.claim, supporting_independence_groups="x; Y"))

    def test_group_text_with_a_living_name(self):
        """Q1130: the text of a group can name a living person."""
        claim = dict(self.claim, supporting_independence_groups="interview")
        living = dict(person_id="P-1", living_status="living", preferred_label="Ada Example", names_as_written="Lee, Ada; Ада Примерная", normalized_name_variants="Adelheid Müller-Voß; Ada Kowalska")
        for label in ("Ada Example private interview", "EXAMPLE interview 2019", "interview_ada_example", "AdaLee-interview", "adaexample", "Interview with Mrs Lee", "Беседа с Адой Примерной", "Gespräch Mueller", "Wywiad z Adą Kowalską",
                      "Kowalska2019", "ex. Ada", "ADA", "Notes of A. Example"):
            for state in ("living", "unknown", ""):
                with self.subTest(label=label, state=state):
                    self.people(dict(living, living_status=state))
                    self.artifacts[0]["independence_group"] = label
                    error = self.check(claim)[0][0]
                    self.assertRegex(error, r"The cited artifacts hold: a group that can name a living person \(A-1\), Y \(A-2\)\. Correct")
                    self.assertNotIn(label, str(self.summary()))
        for label in ("APB-DOL-1879-B028", "Księga urodzeń 1879", "Метрическая книга 1879", "Adamów parish book", "Private letters", "Book van Dyck"):
            with self.subTest(label=label):
                self.people(dict(living, preferred_label="Ada van Example"), dict(person_id="P-2", living_status="unknown", preferred_label="Private"))
                self.artifacts[0]["independence_group"] = label
                self.assertIn(f"hold: {label} (A-1), Y (A-2).", self.check(claim)[0][0])
        self.people(dict(living, living_status="deceased"))
        self.artifacts[0]["independence_group"] = "Ada Example papers"
        self.assertIn("hold: Ada Example papers (A-1)", self.check(claim)[0][0])


class TestPrivacy(Case):
    def review(self, born, status="unknown"):
        return audit.possibly_living(dict(living_status=status, birth_estimate=born))

    def test_historic_birth_in_other_forms(self):
        """Q838"""
        for born in ("15 Mar 1850", "15.03.1850", "1850 (Julian)", "1850 г.", "before 1850", "1820s", "BEF 1850", "15 MAR 1850", "15 марта 1850 г.", "15 березня 1850 р.", "15 marca 1850 r.",
                     "15. März 1850", "3/15 марта 1850", "15.03.1850 (Gregorian)", "1850 ст. ст.", "15 March 1850 (O.S.)", "March 15, 1850", "przed 1850", "до 1850 г.", "vor 1850", "1820-е", "1820-х годов",
                     "early 1820s", "1820er", "between 1840 and 1850", "BET 1840 AND 1850", "ur. 15.03.1850", "born 15 March 1850", "ca. 15 marca 1850", "1850, March", "w marcu 1850", "15 III 1850",
                     "1850 or 1851", "1800s", "листопад 1850 р.", "w listopadzie 1850", "1850/51 (Julian)", "Frühjahr 1850"):
            with self.subTest(born=born):
                self.assertEqual((self.review(born), self.review(born, "")), ("", ""))
                self.assertEqual(self.review(born, "living"), "living")
        recent = datetime.now(timezone.utc).year - 105
        for born in ("after 1850", f"15.03.{recent}", f"15 Mar {recent}", f"{recent} (Julian)", f"{recent} г.", f"before {recent}", "1920s" if recent < 2030 else f"{recent // 10 * 10}s", "1900s", "AFT 1850",
                     "po 1850", "po 15.03.1850", "после 1850 г.", "після 1850 р.", "nach 15.03.1850", "od 1850 r.", "not before 1850", "nie przed 1850 r.", "15.03.1850 or later", "15.03.1850+", "15.03.1850 -",
                     ">15.03.1850", "since the 1820s", "1820s –", "1850 г. или позже", "15 Mar 1850?", "act 42 of 1850", "mother born 1850", "younger than Jan, 1850", "15.03.50", "15 March", "185? г.",
                     "15.03.1850, aged 20 in 1950", "1850 г., 65", "maybe 1850", "1850 to", "1850 bis", "1850 до ?", f"15.03.1850 or 15.03.{recent}", "1340 AH", "15.03.1340", "15031850 г.", "1900-20 г.", "living, 1850 г.", "", "?", "18th century", "с 1850 г.", "з 1850 р."):
            with self.subTest(born=born):
                self.assertEqual((self.review(born), self.review(born, "")), ("unknown", "not recorded"))

    def test_open_end_after_a_year(self):
        """Q838: these forms say "1850 or later"."""
        for born in (">1850", "> 1850", "≥1850", ">=1850", "=>1850", "1850+", "1850 +", "c. 1850+", "1850-", "1850 –", "(1850-)", "1850 - ?", "1850/", "1850...", "1850…", "1850 →", "1850 ->", "1850-03-15+", "1850-1860-",
                     "from 1850", "1850 or later", "post 1850", "15.03.1850/", "15.03.1850 г. →"):
            with self.subTest(born=born):
                self.assertEqual((self.review(born), self.review(born, "")), ("unknown", "not recorded"))
        for born in ("1850", "<1850", "≤1850", "-1850", "–1850", "…1850", "/1850", "1850?", "[1850]", "1850.", "<1850>", "1850-60", "1850-1860", "1850/51", "1850..1860", "1850-03-15", "15/03/1850", "1850 +/- 5", "1850 ± 5", "~1850",
                     "ok. 1850", "около 1850", "близько 1850", "um 1850"):
            with self.subTest(born=born):
                self.assertEqual((self.review(born), self.review(born, "")), ("", ""))

    def test_short_end_of_a_range(self):
        """Q838: 1890-30 ends in 1930, and an unclear form keeps the review."""
        for born in ("1890-30 (Julian)", "1890-30", "1890–30", "1890/30", "ca. 1890-30", "1890-20 г.", "1890-20", "1850-30", "1890 - 25 r.", "1900 to 20", "1900 до 20", "between 1890 and 20", "1890 or 30", "1890 i 30", "1890 и 20 г.",
                     "1900 bis 20", "1890s-20s", "1890, 20 (Julian)", "1885-30 or 1886", "1910-9 г."):
            with self.subTest(born=born):
                self.assertEqual((self.review(born), self.review(born, "")), ("unknown", "not recorded"))
        for born in ("1850-60 (Julian)", "1850-60", "1890/99", "1899-05", "1850-03", "1850-03 (Julian)", "1905-03", "1905-03 (Julian)", "1905-12", "1850/1 (Julian)", "1899/0 г.", "1850-03-15 (Julian)", "03.1850 г.", "15.03.1850 г.", "3/15 марта 1850",
                     "15th of March 1850 (O.S.)", "March 15th, 1850 (O.S.)", "15-го марта 1850 г.", "15. März 1850 (Julian)", "15 III 1850 r.", "15 I 1850 (Julian)", "15.IX.1850 (Julian)"):
            with self.subTest(born=born):
                self.assertEqual((self.review(born), self.review(born, "")), ("", ""))

    def test_review_list_of_a_report(self):
        """Q838"""
        births = "15 Mar 1850", "before 1850", "after 1850", f"15.03.{datetime.now(timezone.utc).year - 105}"
        self.people(*(dict(person_id=f"P-{n}", living_status="unknown", preferred_label="Jan Nowak", birth_estimate=born) for n, born in enumerate(births, 1)))
        self.report("P-1, P-2, P-3 and P-4 were millers.")
        self.quiet()
        self.assertEqual(self.summary()["people_to_review_in_report"], ["P-3 (unknown)", "P-4 (unknown)"])


class TestReport(Case):
    def copy(self, text, name="report-for-maria.md"):
        """Return the exit code, the output and the summary for a copy of the report."""
        claims = self.claim, dict(claim_id="C-2", status="Disproven", rationale="She died first.")
        self.check(*claims)
        self.report(text, name)
        return (*self.run_text("--strict", "--report", name), self.summary("--report", name))

    def test_markdown_copy_without_ids(self):
        """Q1141"""
        text = "# For Maria\n\nJan Nowicki emigrated in 1905. We left out a rejected candidate who died as a child.\n"
        for name, words in (("report-for-maria.md", text), ("report-for-maria.html", f"<p>{text}</p>")):
            with self.subTest(name=name):
                code, out, summary = self.copy(words, name)
                self.assertEqual(code, 0, out)
                self.assertIn(f"Report checked: {name} (names only, because it holds no claim or relationship ID of this case)\n", out)
                self.assertNotIn("does not name", out)
                self.assertNotIn("no report was checked", out)
                self.assertEqual((summary["report_checked"], summary["open_items_not_in_report"]), (None, []))
        # One register ID is enough for the full check.
        for words in ("Born 1880 [C-1: Proven].", "Born 1880 (C-1)."):
            with self.subTest(words=words):
                code, out, summary = self.copy(words)
                self.assertIn("Report checked: report-for-maria.md\n", out)
                self.assertIn("Unresolved or disproven items that the report does not name: C-2 (Disproven)", out)
                self.assertEqual(summary["report_checked"], "report-for-maria.md")
        # A table with a person or an artifact has its dates and names compared.
        code, out, summary = self.copy("| Person ID | Names |\n|---|---|\n| P-1 | Jan |\n")
        self.assertIn("Report checked: report-for-maria.md\n", out)
        self.assertEqual(summary["open_items_not_in_report"], [])
        # The search for living people still runs.
        self.people(dict(person_id="P-1", living_status="living", preferred_label="Jan Nowicki"))
        self.assertIn("P-1 (living)", self.copy(text)[1])
        # The research report itself needs the IDs.
        self.report(text)
        out = self.run_text()[1]
        self.assertIn("Report checked: final-report.md\n", out)
        self.assertIn("does not name: C-2 (Disproven)", out)
        (self.case / "report-for-maria.md").write_bytes(b"\xff")
        self.assertIn("could not read report-for-maria.md", self.run_text("--report", "report-for-maria.md")[1])

    def cites(self, text):
        self.report(text)
        errors, warnings = self.check(dict(self.claim, claim_id="C-0001"))
        self.assertEqual(warnings, [])
        return [error.split(",")[0] for error in errors]

    def test_film_and_file_numbers(self):
        """Q847"""
        for text in ("LAC, microfilm C-9956", "reel C-13233", "A-File A-7654321", "C-File C-1234567", "Microfilm reel C-9956, image 40", "microfilm no. C-9956", "mikrofilm C-9956", "микрофильм C-9956", "мікрофільм C-9956",
                     "Mikrofilm Nr. C-9956", "**Film:** C-9956", "reels C-9956, C-9957 and C-9958", "reels C-9956 to C-9960", "reel [C-9956](https://example.org/reel)", "Alien file A-7654321", "A-Files A-7654321 and A-7654322",
                     "naturalization certificate C-1234567", "her A-file number A-7654321", "alien registration number A-7654321", "film A-9956", "reel C-365", "Certificate file C-1234567", "A\u2011File A-7654321", "A-File no. A-7654321"):
            with self.subTest(text=text):
                self.assertEqual(self.cites(f"See {text}."), [])
        for text, cited in (("see C-9956", "C-9956"), ("microfilm C-0099", "C-0099"), ("film A-7", "A-7"), ("The film shows C-9956", "C-9956"), ("Filmed in 1950. C-9956", "C-9956"), ("the file C-0012", "C-0012"),
                            ("the file A-7", "A-7"), ("reel [C-9956: Proven]", "C-9956"), ("microfilm C-9956; see C-9957", "C-9957"), ("profile C-9956", "C-9956"), ("A-File A-77", "A-77"), ("a certificate, C-1234567", "C-1234567"),
                            ("birth certificate A-0012", "A-0012")):
            with self.subTest(text=text):
                self.assertEqual(self.cites(f"# R\n\nHe came in 1910, {text}."), [f"final-report.md:3: cites {cited}"])
        self.assertEqual(self.cites("Microfilm C-9956 shows it.\n\nFor the birth see C-9956 and C-0077.\n"), ["final-report.md:3: cites C-0077", "final-report.md:3: cites C-9956"])
        self.assertEqual(self.cites("Reel C-9956 [C-0001: Proven] and A-File A-7654321, A-0088"), ["final-report.md:1: cites A-0088"])
        self.report("", "final-report.md")
        self.report("<p>[C-0001: Proven], microfilm C-9956, A-File A-7654321</p>", "report.html")
        self.check(dict(self.claim, claim_id="C-0001"))
        self.assertEqual(self.summary()["unknown_ids_in_html_report"], [])
        self.assertEqual(self.check(dict(self.claim, claim_id="C-0001"))[0], [])

    def test_film_number_ends_with_its_paragraph(self):
        """Q847"""
        for text in ("See microfilm C-9956\n\nC-9957: Proven.", "See microfilms C-9956\n\nC-9957 names her.", "See microfilms C-9956,\n\nC-9957 names her.", "See microfilms C-9956 and\n\nC-9957 names her.", "See microfilms C-9956\n- C-9957 names her.",
                     "See microfilms C-9956\nC-9957 names her.", "See microfilms C-9956\r\n\r\n- C-9957 names her.", "See microfilms C-9956 C-9957", "See microfilm C-9956, C-9957 names her.", "See microfilms C-9956, C-9957: Proven.", "## Films\n\nC-9957 names her.",
                     "## Films\nC-9957 names her.", "Films\n- C-9957 names her.", "We ordered the film. C-9957 names her.", "The birth stands on another roll of the same film\n\nC-9957 names her.", "Film: C-9957 (Proven)", "See the A-File\n\nC-9957 names her."):
            with self.subTest(text=text):
                self.assertEqual([error.partition(" ")[2] for error in self.cites(text)], ["cites C-9957"])
        for text in ("See reels C-9956,\nC-9957 and\nC-9958 of the archive.", "The archive in Ottawa keeps the list on microfilm\nC-9956.", "> See reels C-9956, C-9957 & C-9958", "See reels C-9956\nand C-9957.", "See microfilm C-9956: possible birth of Jan."):
            with self.subTest(text=text):
                self.assertEqual(self.cites(text), [])
        self.report("", "final-report.md")
        self.report("<h2>Films</h2><p>C-9957: Proven</p><p>[C-0001: Proven]</p>", "report.html")
        self.check(dict(self.claim, claim_id="C-0001"))
        self.assertEqual(self.summary()["unknown_ids_in_html_report"], ["C-9957 (line 1)"])
        # Each paragraph of a page is one line.
        self.report("<p>The archive in Ottawa keeps the whole list on a microfilm</p><p>C-9957 names her.</p><p>[C-0001: Proven], and reels C-9954,</p><p>C-9955 too</p>", "report.html")
        self.check(dict(self.claim, claim_id="C-0001"))
        self.assertEqual(self.summary()["unknown_ids_in_html_report"], ["C-9955 (line 1)", "C-9957 (line 1)"])

    statuses = {"C-1": "Probable", "C-2": "Possible", "C-0003": "Proven", "C-0004": "Probable", "R-1": "Unresolved"}

    def errors(self, text):
        return audit.audit_markdown_report(text, {}, self.statuses, [])[0]

    def test_two_claims_with_two_grades(self):
        """Q852"""
        for tag in ("[C-1: Probable; C-2: Possible]", "[C-1: Probable, C-2: Possible]", "[C-1: **Probable**; C-2: `Possible`]", "[C-1:Probable;C-2:Possible]", "[C-1: Probable; C-2: Possible; R-1: Unresolved]",
                    "[C-1, C-0004: Probable; C-2: Possible]", "[C-1: Probable, act 42; C-2: Possible (p. 3)]", "[C-1: Probable; C-0003 and C-0003: Proven]", "[C-1: probable and C-2: possible]", "[C-1: Probable / C-2: Possible]"):
            with self.subTest(tag=tag):
                self.assertEqual(self.errors(f"Born 1880 {tag}."), [])
        wrong = "final-report.md:3: C-2 is 'Proven' in report, but 'Possible' in register"
        for tag in ("[C-1: Probable; C-2: Proven]", "[C-1: Probable, C-2: Proven]", "[C-1: Probable, act 42; C-2: Proven, act 43]", "[C-2: Proven; C-1: Probable]", "[C-1: Probable; C-0004, C-2: Proven; R-1: Unresolved]"):
            with self.subTest(tag=tag):
                self.assertEqual([e for e in self.errors(f"# R\n\nBorn 1880 {tag}.") if "C-0004" not in e], [wrong])
        self.assertEqual(len(self.errors("[C-1: Proven; C-2: Proven]")), 2)
        self.assertEqual(self.errors("[C-1: Probable; C-2: Prooven]"), ["final-report.md:1: C-2 has an unrecognized inline status"])
        self.assertEqual(self.errors("[C-1: Sure; C-2: Possible]"), ["final-report.md:1: C-1 has an unrecognized inline status"])
        # A tag that an editor wrapped.
        self.assertEqual(self.errors("Born 1880 [C-1: Probable;\nC-2: Possible]."), [])
        self.assertEqual(self.errors("Born 1880 [C-1: Probable; C-2:\nProven]."), [wrong.replace(":3:", ":1:")])
        self.assertEqual(self.errors("Born 1880 [C-1: Probable;\nC-2: Proven]."), [wrong.replace(":3:", ":1:")])
        # Remarks and doubts keep their old reading.
        for tag in ("[C-1: Probable, see C-2: the other act]", "[C-1: Probable, f. 12: left side]", "[C-1: Probable; C-2: only the year]", "[C-1, C-2: both names]"):
            with self.subTest(tag=tag):
                self.assertEqual(self.errors(tag), [])
        self.assertEqual(self.errors("[C-1: Probable, now: Possible]"), ["final-report.md:1: C-1 has an unrecognized inline status"])

    def test_two_grades_in_round_brackets_or_with_marks(self):
        """Q852"""
        wrong = "final-report.md:1: C-2 is 'Proven' in report, but 'Possible' in register"
        for tag in ("(C-1: Probable; C-2: {})", "[**C-1**: Probable; **C-2**: {}]", "(**C-1**: Probable, **C-2**: {})", "(C-1: Probable, act 42; C-2: {})", "[`C-1`: **Probable**; `C-2`: **{}**]", "(C-1: probable and C-2: {})",
                    "(C-1: Probable;\nC-2: {})", "[**C-1**: Probable; **C-0003**, **C-0003**: Proven; **C-2**: {}]", "(_C-1_: Probable; _C-2_: {})"):
            with self.subTest(tag=tag):
                self.assertEqual(self.errors(f"Jan was born in 1880 {tag.format('Possible')}."), [])
                self.assertEqual(self.errors(f"Jan was born in 1880 {tag.format('Proven')}."), [wrong])
        # Both grades wrong.
        self.assertEqual(len(self.errors("Born 1880 (C-1: Proven; C-2: Proven).")), 2)
        for prose in ("We compared both (C-1: the act; C-2: the census).", "Both agree (C-1: Proven beyond doubt; C-2: left open).", "Earlier grades (C-1: Proven; C-2: Proven).", "The earlier version said more (C-1: Proven; C-2: Proven).",
                      "It was (C-1: Proven; C-2: Proven).", "If (C-1: Proven; C-2: Proven), the line holds.", "(C-1: Proven; C-2: Proven) → both open again.", "(C-1: Proven; C-2: Proven), now Possible.", "Not (C-1: Proven; C-2: Proven).",
                      "(C-1: Proven?; C-2: Proven?)", "(C-1: was Proven; C-2: was Proven)", "(C-1: Possible → Probable; C-2: Proven → Possible)", "(see C-1: Proven; the act: Possible)", "Wcześniej (C-1: Proven; C-2: Proven).",
                      "Раньше (C-1: Proven; C-2: Proven).", "Раніше (C-1: Proven; C-2: Proven).", "Früher (C-1: Proven; C-2: Proven).", "(C-1: page 3; C-2: page 4)", "(C-1: yes; C-2: no)", "(f. 12: Proven; f. 13: Possible)"):
            with self.subTest(prose=prose):
                self.assertEqual(self.errors(prose), [])
        table = "| ID | Status |\n|---|---|\n| C-1; C-2 | (C-1: Probable; C-2: {}) |\n"
        self.assertEqual(self.errors(table.format("Possible")), [])
        self.assertEqual(self.errors(table.format("Proven")), [wrong.replace(":1:", ":3:")])
        self.assertIn("C-2 has an unrecognized table status", "".join(self.errors(table.format("Prooven"))))
        self.assertEqual(self.errors("The earlier report said this\n(C-1: Proven; C-2: Proven)."), [])
        self.report("<p>(C-1: Proven; C-99: Probable)</p>", "report.html")
        self.assertEqual(self.check()[0], ["report.html:1: cites C-99, which does not exist in registers"])

    def test_two_grades_in_other_places(self):
        """Q1449"""
        self.assertEqual(self.errors("[C-0003: Proven; C-0004: Probable]"), [])
        self.assertEqual(self.errors("[C-0003: Proven, C-0004: Probable]"), [])
        self.assertEqual(self.errors("[C-0003: Proven | C-0004: Probable]"), [])
        wrong = "final-report.md:{}: C-0004 is 'Possible' in report, but 'Probable' in register"
        self.assertEqual(self.errors("[C-0003: Proven; C-0004: Possible]"), [wrong.format(1)])
        self.assertEqual(self.errors("[C-0003: Proven | C-0004: Possible]"), [wrong.format(1)])
        table = "| ID | Status |\n|---|---|\n| C-0003; C-0004 | [C-0003: Proven; C-0004: {}] |\n"
        self.assertEqual(self.errors(table.format("Probable")), [])
        self.assertEqual(self.errors(table.format("Possible")), [wrong.format(3)])
        self.assertEqual(self.errors("### Birth (C-0003)\n\n**Status:** [C-0003: Proven; C-0004: Probable]\n"), [])
        # In a page an unknown ID with a grade is an error, also in the second place.
        self.report("<p>[C-1: Proven; C-99: Probable]</p>", "report.html")
        self.assertEqual(self.check()[0], ["report.html:1: cites C-99, which does not exist in registers"])
        self.report("<p>[C-1: Proven; C-2: Proven]</p>", "report.html")
        self.assertEqual(self.check(self.claim, dict(claim_id="C-2", status="Possible"))[0], ["report.html:1: C-2 is 'Proven' in report, but 'Possible' in register"])


class TestFiles(Case):
    def left(self, *names):
        for name in names:
            path = self.case / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"scan")
        self.check()
        return self.summary()["files_without_register_row"]

    def test_transkribus_export(self):
        """Q1246"""
        self.artifacts[0]["source_url_or_path"] = "sources/book/0001.jpg"
        export = "sources/book/0001.jpg", "sources/book/page/0001.xml", "sources/book/alto/0001.xml", "sources/book/mets.xml", "sources/book/metadata.xml"
        self.assertEqual(self.left(*export), [])
        self.assertEqual(self.left("sources/book/page/0002.xml"), ["sources/book/page/0002.xml"])
        # The same names elsewhere can be records of their own.
        more = "sources/other/mets.xml", "sources/other/metadata.xml", "sources/book/page/0001.jpg", "sources/book/notes/0001.xml", "sources/book/page/old/0001.xml", "sources/page/0001.xml"
        self.assertEqual(sorted(self.left(*more)), sorted((*more, "sources/book/page/0002.xml")))

    def test_transkribus_folder_in_capitals(self):
        """Q1246"""
        self.artifacts[0]["source_url_or_path"] = "sources\\Księga 1\\0001.jpg"
        self.assertEqual(self.left("sources/Księga 1/0001.jpg", "sources/Księga 1/PAGE/0001.xml", "sources/Księga 1/METS.xml"), [])


class TestSpeed(Case):
    def test_new_patterns_are_fast(self):
        """The limit leaves much room for a busy computer."""
        for unit in ("a", " ", "1", "-", ";", ", ", "|", "/", "C-1, ", "C-1; ", "C-1: ", "C-1: Proven; ", "C-1 and ", "reel ", "reel C-9956, ", "A-File ", "A-7654321 ", "1850 ", "15.", "before ", "1820s ", "г. ", "\n"):
            text = unit * (30_000 // len(unit))
            with self.subTest(unit=unit):
                start = time.process_time()
                audit.possibly_living(dict(living_status="unknown", birth_estimate=text))
                audit.possibly_living(dict(living_status="unknown", birth_estimate="15 March 1850 " + text))
                for tag in (f"[C-1: Proven; {text}]", f"[C-1: {text}", f"[C-1: Proven; {text}\nC-2: Proven]"):
                    audit.audit_markdown_report(tag, {}, {"C-1": "Proven"}, [])
                    audit.graded_words(tag)
                audit.unknown_ids(text, {"A-": {"A-1"}, "C-": {"C-1"}})
                audit.merge_faults({"P-1": "", "P-2": "P-1"}, {"P-1": "merged into " + text, "P-2": text}, {"P-1", "P-2"})
                self.assertLess(time.process_time() - start, 3)

    def test_long_chains(self):
        people = [f"P-{n}" for n in range(20_000)]
        start = time.process_time()
        merged = dict(zip(people, people[1:]))
        self.assertEqual(audit.merge_faults(merged, dict.fromkeys(people, "merged into P-1"), set(people)), ([], []))
        links = {a: {b: f"R-{b[2:]}"} for a, b in zip(people, people[1:])}
        self.assertEqual(audit.parent_loops(links), [])
        links[people[-1]] = {people[0]: "R-0"}
        self.assertEqual(len(audit.parent_loops(links)), 1)
        self.assertLess(time.process_time() - start, 5)


if __name__ == "__main__":
    unittest.main()
