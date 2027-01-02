"""Audit fictional registers and reports for the twenty-first review."""
import hashlib
import io
import itertools
import time
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path

from scripts import evidence_audit as audit
from scripts import register_search
from tests.test_evidence_audit_round20 import Case as BaseCase

YEAR = datetime.now().year


class Case(BaseCase):
    """Anna Reed was born on 3 May 1855 and died on 12 February 1920. Her claims are C-3 and C-4."""
    def setUp(self):
        super().setUp()
        self.family()
        self.dates()
        self.claims = [dict(self.claim, claim_id="C-3", claim_text="Anna Reed was born in Millbrook", subject_person_ids="P-2", status="Probable"),
                       dict(self.claim, claim_id="C-4", claim_text="Anna Reed died in Millbrook", subject_person_ids="P-2", status="Probable")]

    def family(self, *more, **fields):
        self.people(dict(person_id="P-1", living_status="deceased", preferred_label="Jan Mill"),
                    dict(dict(person_id="P-2", living_status="deceased", preferred_label="Anna Reed"), **fields), *more)

    def dates(self, *more, birth="1855-05-03", written="", calendar="", cited="C-3"):
        rows = [dict(event_id="E-3", person_ids="P-2", event_type="birth", date_as_written=written or birth, calendar=calendar, date_sorted=birth, claim_ids=cited, status="Probable"),
                dict(event_id="E-4", person_ids="P-2", event_type="death", date_as_written="1920-02-12", date_sorted="1920-02-12", claim_ids="C-4", status="Probable")]
        self.write("event-register.csv", *rows, *more)

    def lines(self, text, name="final-report.md"):
        for other in ("final-report.md", "report.html"):
            (self.case / other).unlink(missing_ok=True)
        self.report(text + "\n", name)
        errors, warnings = self.check(*self.claims)
        self.assertEqual(errors, [])
        return warnings + self.notes()

    def finds(self, *texts, pattern="E-3 in event-register.csv has 1855-05-03", name="final-report.md"):
        for text in texts:
            with self.subTest(text=text):
                found = self.lines(text, name)
                self.assertEqual(len(found), 1, found)
                self.assertIn(pattern, found[0])

    def passes(self, *texts, name="final-report.md"):
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual(self.lines(text, name), [])


class TestSummary(Case):
    def test_clean_audit_ends_with_the_privacy_review(self):
        """Q2028"""
        def last(*people):
            self.people(*(dict(person_id=pid, living_status=status, preferred_label=label) for pid, status, label in people))
            self.dates()
            self.lines("The family (P-1, P-2, P-12, P-14) kept a mill [C-3: Probable] [C-4: Probable]." if len(people) > 2 else "P-2 kept a mill [C-3: Probable] [C-4: Probable].")
            code, out = self.run_text()
            self.assertEqual(code, 0)
            return out.splitlines()[-1]

        dead = [("P-1", "deceased", "Jan Mill"), ("P-2", "deceased", "Anna Reed")]
        self.assertEqual(last(*dead), "No errors or warnings found.")
        self.assertEqual(last(*dead, ("P-12", "living", "Ewa Krol"), ("P-14", "unknown", "Piotr Krol")), "No errors or warnings found. Before you share the report, review 2 people: P-12, P-14.")
        self.assertEqual(last(*dead, ("P-12", "living", "Ewa Krol"), ("P-14", "deceased", "Piotr Krol")), "No errors or warnings found. Before you share the report, review 1 person: P-12.")

    def test_no_line_about_artifacts_without_a_search(self):
        """Q2023"""
        self.lines("A mill.")
        self.assertNotIn("search-log link", self.run_text()[1])
        self.assertEqual(self.summary()["artifacts_without_search_rows"], ["A-1", "A-2", "A-3"])
        self.rows("search-log.csv", dict(search_id="S-1", timestamp="2026-04-01", query="Mill", source_or_domain="ex.org", result_status="found"))
        self.assertTrue([w for w in self.check(*self.claims)[1] if w.startswith("S-1")])

    def test_help_shows_the_options_first(self):
        """Q2026"""
        with redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit):
            audit.main(["--help"])
        text = out.getvalue()
        lines = text.splitlines()
        self.assertLess(next(i for i, line in enumerate(lines) if line.startswith("option")), 20)
        for words in ("search-log.csv", "scan-log.jsonl", "research-state.md", "final-report.md", "report.html", "Exit code 0", "2: folder or report not found", "--report"):
            self.assertIn(words, text)
        self.assertEqual(text.count("  python3 scripts/evidence_audit.py "), 4)


class TestLeads(Case):
    def note_for(self, **fields):
        self.artifacts[0].update(fields)
        return [line for line in self.lines("A mill.") if "search lead" in line]

    def test_verified_record_with_the_words_of_a_lead(self):
        """Q2036"""
        text = "Unverified lead; inspect original record and assign independence_group."
        found = self.note_for(reliability_notes=text)
        self.assertEqual(found, ["1 record is verified, but its row in artifact-register.csv still holds parts of the search lead: A-1 (reliability_notes). Write there what the original record is and says."])
        self.assertIn("A-1 (source_type, reliability_notes)", self.note_for(source_type="index", originality="image-of-original")[0])
        self.assertEqual(self.summary()["verified_records_with_lead_fields"], {"A-1": ["source_type", "reliability_notes"]})
        for status in ("lead-only", "", "unverified", "not verified", "verified?", "rejected: namesake", "pending"):
            with self.subTest(status=status):
                self.assertEqual(self.note_for(status=status), [])

    def test_finished_record_and_plain_index(self):
        """Q2036"""
        for fields in (dict(source_type="parish register", originality="image-of-original", reliability_notes="clear"), dict(source_type="index", originality="index"),
                       dict(reliability_notes="It was an unverified lead. The scan is clear."), dict(summary="The lead miner Jan; verify nothing")):
            with self.subTest(fields=fields):
                self.assertEqual(self.note_for(**fields), [])

    def test_hash_of_the_search_snapshot(self):
        """Q2036"""
        (self.case / "sources").mkdir(exist_ok=True)
        (self.case / "sources/lead.json").write_bytes(b"{}")
        (self.case / "sources/act.jpg").write_bytes(b"scan")
        digest = hashlib.sha256(b"{}").hexdigest()
        found = self.note_for(sha256=digest, access_notes="search_key=1; snapshot=sources/lead.json")
        self.assertIn("A-1 (sha256)", found[0])
        self.assertIn("scan=PATH", found[0])
        self.assertEqual(self.note_for(sha256=hashlib.sha256(b"scan").hexdigest(), access_notes="search_key=1; snapshot=sources/lead.json; scan=sources/act.jpg"), [])
        for path in ("../lead.json", "sources/lead.json\0", "sources"):
            self.assertEqual(audit.lead_fields(dict(status="verified", sha256=digest, access_notes=f"snapshot={path}"), self.case), [])

    def test_texts_are_those_of_the_import(self):
        """Q2036"""
        source = Path(register_search.__file__).read_text(encoding="utf-8")
        for text in ("Unverified lead; inspect original record", "original unverified", "verify from source", "Search lead; verify ", "index lead; verify ", "card lead; verify "):
            self.assertIn(text, source)


class TestUntagged(Case):
    OTHER = "\n\nJan kept a mill [C-4: Probable]."

    def test_sentence_without_a_tag_beside_tags(self):
        """Q2033"""
        text = "Anna Reed was born on 3 May 1852."
        self.finds(text + self.OTHER, "Anna Reed urodziła się 3 maja 1852." + self.OTHER, "- Anna Reed was born on 3 June 1855." + self.OTHER, "Anna Reed wurde am 3. Mai 1852 geboren." + self.OTHER,
                   "Anna Reed was born on 3 May 1852 and died on 12 February 1920." + self.OTHER)
        self.assertEqual(self.check(*self.claims)[1], [])
        (self.case / "final-report.md").unlink()
        self.finds(f"<p>{text}</p><p>Jan kept a mill [C-4: Probable].</p>", f"<p>Jan kept a mill [C-4: Probable].</p>\n<p>{text}</p>", name="report.html")

    def test_tagged_or_quoted_sentence(self):
        """Q2033"""
        self.finds("Anna Reed was born on 3 May 1852 [C-3: Probable]." + self.OTHER)
        self.passes(*(text + self.OTHER for text in (
            "Anna Reed was born on 3 May 1855.", "Anna Reed was born on 3 May 1852. She kept a mill [C-4: Probable].", "An online tree says Anna Reed was born on 3 May 1852.",
            "Anna Reed was born on 3 May 1852. The act of 1855 shows another day.", "In one of two versions Anna Reed was born on 3 May 1852.", "## Unresolved conflicts\n\nAnna Reed was born on 3 May 1852.",
            "## Sprzeczności\n\nAnna Reed urodziła się 3 maja 1852.", "Another Anna Reed was born on 3 May 1852.", "Anna Reed was born about 3 May 1852.", "Anna Reed was born before 3 May 1852.",
            "Anna Reed was baptized on 3 May 1852.", "Anna Reed was born on 15 May 1855.", "Anna Reed was born on 3/15 May 1855.")))

    def test_date_that_the_registers_discuss(self):
        """Q2033"""
        text = "Anna Reed was born on 3 May 1852." + self.OTHER
        self.claims.append(dict(self.claim, claim_id="C-9", claim_text="Anna Reed was born in May 1852", subject_person_ids="P-2", status="Disproven"))
        self.passes(text + " It is not so [C-9: Disproven].")
        self.claims.pop()
        self.dates(dict(event_id="E-9", person_ids="P-2", event_type="birth", date_as_written="3 May 1852", date_sorted="1852-05-03", claim_ids="C-3", status="Disproven"))
        self.passes(text)
        self.family(dict(person_id="P-3", living_status="deceased", preferred_label="Anna Reed"))
        self.dates()
        self.passes(text)


class TestTags(Case):
    def test_each_form_of_a_tag(self):
        """Q2035"""
        for start in ("Anna Reed was born on 3 May 1852", "Anna Reed urodziła się 3 maja 1852", "Born: 3 May 1852"):
            self.finds(*(f"{start}{tag}." for tag in (
                " [C-3: Probable]", " (C-3, Probable)", " [C-3, Probable]", " (Probable, C-3)", " [Probable: C-3]", ", C-3 (Probable)", " Probable (C-3)", " – C-3 (Probable)", " (**C-3**, Probable)",
                " [C-3: Probable], in Millbrook", " [C-3: Probable] (act 3)", " (C-3, Probable), in Millbrook")))
        (self.case / "final-report.md").unlink()
        self.finds('<p>Anna Reed was born on 3 May 1852 <span class="status">Probable</span> (C-3).</p>', name="report.html")

    def test_words_after_a_tag_can_change_the_date(self):
        """Q2035"""
        start = "Anna Reed was born on 3 May 1852 "
        self.passes(*(start + text for text in (
            "[C-3: Probable] and died on 12 February 1920.", "[C-3: Probable], baptized a day later.", "[C-3: Probable], not in Otterford.", "[C-3: Probable], and Jan kept a mill (C-4, Probable).",
            "(C-3, Probable), and Jan kept a mill (C-4, Probable).", "[C-3: Probable], but the act differs.", "[C-3: Probable] according to her stone.", "[C-3: Probable] in the census.", "[C-3: Probable], a date that the act refutes.",
            "[C-3: Probable], podobno w Vale.", "[C-3: Probable], а по другой версии позже.")),
            "Anna Reed was born on 3 May 1855 (C-3, Probable).", "Anna Reed [C-3: Probable] married Jan on 3 May 1879.", "Anna Reed was born about 3 May 1852 (C-3, Probable).", "As C-4 shows, Anna Reed was born on 3 May 1852 (C-3, Probable).",
            "Anna Reed kept a mill (C-3, Probable), bought on 3 May 1852.")

    def test_two_calendars_and_years(self):
        """Q2035"""
        self.dates(birth="1855-05-15", written="3 May 1855", calendar="Julian")
        self.passes("Anna Reed was born on 3 May 1855 (C-3, Probable).", "Anna Reed was born on 3/15 May 1855 (C-3, Probable).", "Anna Reed was born on 15 May 1855 (C-3, Probable), in Vale.")
        self.dates(birth="1741-02-03", written="3 February 1740/41")
        for day in ("1740", "1740/41", "1741"):
            self.assertEqual([line for line in self.lines(f"Anna Reed was born on 3 February {day} (C-3, Probable).") if "sentence" in line], [])

    def test_disproven_claim_quotes_its_date(self):
        """Q2035"""
        self.claims.append(dict(self.claim, claim_id="C-9", claim_text="Anna Reed was born in Otterford", subject_person_ids="P-2", status="Disproven"))
        self.dates(cited="C-3;C-9")
        for tag in ("(C-9, Disproven)", "[C-9: Disproven]"):
            self.assertEqual([line for line in self.lines(f"Anna Reed was born on 3 May 1852 {tag}.") if "sentence" in line], [])
        self.report("Anna Reed was born on 3 May 1852 (C-3, Disproven).\n")
        self.assertEqual([line for line in self.check(*self.claims)[1] if "sentence" in line], [])

    def test_living_person_keeps_the_date(self):
        """Q2035"""
        self.family(living_status="living")
        self.dates(birth=f"{YEAR - 40}-05-03")
        found = [line for line in self.lines(f"Anna Reed was born on 3 May {YEAR - 43} (C-3, Probable).") if "sentence" in line]
        self.assertEqual(len(found), 1, found)
        self.assertNotRegex(found[0], f"{YEAR - 40}|{YEAR - 43}")


class TestPeopleTable(Case):
    HEAD = "## 5. Identified Individuals & Namesake Candidates\n\n| Person ID | Names (as written / variants) | Dates | Places | Candidate Status | Basis / Disambiguation |\n|---|---|---|---|---|---|\n"

    def row(self, dates, pid="P-2", names="Anna Reed", status="accepted", basis="acts"):
        return f"{self.HEAD}| {pid} | {names} | {dates} | Millbrook | {status} | {basis} |"

    def test_years_in_a_dates_column(self):
        """Q2030"""
        self.finds(*map(self.row, ("1852–1920", "b. 1852, d. 1920", "1852-1920", "b. 1852", "(1852–1920)", "born 3 May 1852; died 1920", "3 May 1852 – 12 February 1920", "*1852 †1920", "ur. 1852, zm. 1920", "geb. 1852, gest. 1920", "род. 1852, ум. 1920")))
        found = self.lines(self.row("1852–1923"))
        self.assertEqual(len(found), 1, found)
        self.assertRegex(found[0], "birth of P-2 is 1852.*E-3.*; the death of P-2 is 1923.*E-4")
        self.finds("| Relation | Name (as recorded / normalized) | Dates | Basis |\n|---|---|---|---|\n| Mother | Anna Reed (P-2) | 1852–1920 | act |")

    def test_dates_that_fit_or_stay_open(self):
        """Q2030"""
        self.passes(*map(self.row, ("1855–1920", "about 1852", "c. 1852–1920", "before 1852", "1852?–1920", "1852/55–1920", "1852", "1858–1910", "b. 1855, d. 1920", "b. 1855, bap. 1856", "1852, 1861, 1870", "", "3 May 1855 – 12 February 1920",
                                       "census 1852–1920", "b. 1850–1852")))
        self.passes(self.row("1852–1920", names="Anna Reed and Jan Mill"), self.row("1852–1920", pid="P-2; P-1"), self.row("1852–1920", basis="mother of P-1"),
                    *(self.row("1852–1920", status=status) for status in ("candidate", "excluded", "merged into P-1", "rejected: namesake", "kandydat", "кандидат", "ausgeschlossen", "possible", "open")),
                    self.row("1852–1920", basis="the tree gives 1852"), self.row("1852–1920", basis="rejected date of the stone"),
                    "| Artifact ID | Person | Dates |\n|---|---|---|\n| A-1 | P-2 | 1852–1920 |", "| Person | Residence | Dates |\n|---|---|---|\n| P-2 | Millbrook | 1852–1920 |",
                    "| Person | Event | Dates |\n|---|---|---|\n| P-2 | census | 1852–1920 |", "| Person | Dates | Source |\n|---|---|---|\n| P-2 | 1852–1920 | act |")
        self.family(candidate_status="candidate")
        self.passes(self.row("1852–1920"))

    def test_range_needs_both_events(self):
        """Q2030"""
        self.write("event-register.csv", dict(event_id="E-3", person_ids="P-2", event_type="birth", date_as_written="1855", date_sorted="1855", claim_ids="C-3", status="Probable"))
        self.passes(self.row("1852–1920"))
        self.finds(self.row("b. 1852, d. 1920"), pattern="birth of P-2 is 1852 in this row, but E-3 in event-register.csv has 1855")

    def test_life_that_begins_with_the_baptism(self):
        """Q2030"""
        self.dates(dict(event_id="E-5", person_ids="P-2", event_type="baptism", date_as_written="1854-12-30", date_sorted="1854-12-30", claim_ids="C-4", status="Probable"), birth="1855")
        self.assertEqual([line for line in self.lines(self.row("1854–1920")) if "in this row" in line], [])


class TestClaimsTable(Case):
    HEAD = "## 8. Claims Matrix\n\n| Claim ID | Claim | Status | Supporting Artifacts / Groups | Contradictions | Rationale |\n|---|---|---|---|---|---|\n"

    def row(self, text, status="Probable", against="none", why="Two acts, no conflict"):
        return f"{self.HEAD}| C-3 | {text} | {status} | A-1, A-2 | {against} | {why} |"

    def test_date_in_a_claims_table(self):
        """Q2034"""
        self.finds(self.row("Anna Reed was born on 3 May 1852 in Millbrook"), "| Claim ID | Claim | Status |\n|---|---|---|\n| C-3 | Anna Reed was born on 3 May 1852 in Millbrook | Probable |",
                   "| Status | Claim ID | Claim |\n|---|---|---|\n| Probable | C-3 | Anna Reed was born on 3 May 1852 |", self.row("Anna Reed was born on 3 May 1852", why="Act 3 of 1855"))

    def test_row_that_fits_or_quotes(self):
        """Q2034"""
        self.passes(self.row("Anna Reed was born on 3 May 1855 in Millbrook"), self.row("Anna Reed was born about 1852"), self.row("Anna Reed was born on 3 May 1852, not 1855"),
                    self.row("Anna Reed was born on 3 May 1852", why="The act refutes this date"), self.row("Anna Reed was born on 3 May 1852", against="Rejected: 3 May 1852"),
                    self.row("An online tree says Anna Reed was born on 3 May 1852"), self.row("Anna Reed kept a mill in 1852"), self.row("Her son was born on 3 May 1882"))
        self.dates(dict(event_id="E-5", person_ids="P-2", event_type="residence", date_as_written="1870", date_sorted="1870", claim_ids="C-3", status="Probable"))
        self.passes(self.row("Anna Reed was born on 3 May 1852 in Millbrook"))

    def test_claim_with_the_same_fault_in_the_register(self):
        """Q2034"""
        self.claims[0]["claim_text"] = "Anna Reed was born on 3 May 1852"
        self.assertEqual(len(self.lines(self.row("Anna Reed was born on 3 May 1852"))), 1)


class TestChronology(Case):
    HEAD = "| Date (Calendar) | Event & Historical Place | Status |\n|---|---|---|\n"
    PAGE = '<h2>Chronology</h2><table class="chronology"><thead><tr><th>Date (Calendar)</th><th>Event &amp; Historical Place</th><th>Status</th></tr></thead><tbody>{}</tbody></table>'

    def page(self, day, event="Birth of Anna Reed, Millbrook (C-3)", status="Probable"):
        return self.PAGE.format(f'<tr><td class="d">{day}</td><td>{event}</td><td class="t"><span class="tag">{status}</span></td></tr>')

    def test_row_of_the_page_template(self):
        """Q2031"""
        for day in ("3 May 1852", "1852-05-03", "3 May 1852 (Gregorian)", "3 May 1852 (Julian)", "1852", "3 June 1855"):
            self.finds(self.page(day), name="report.html")
        self.finds("| Date | Event | Evidence |\n|---|---|---|\n| 3 May 1852 | Birth of Anna Reed | C-3 |", "| Data | Zdarzenie | Status |\n|---|---|---|\n| 3 maja 1852 | Urodzenie Anny Reed (C-3) | Probable |",
                   "| Дата | Событие | Status |\n|---|---|---|\n| 3 мая 1852 | Рождение (C-3) | Probable |", "| Дата | Подія | Status |\n|---|---|---|\n| 3 травня 1852 | Народження (C-3) | Probable |",
                   "| Datum | Ereignis | Status |\n|---|---|---|\n| 3. Mai 1852 | Geburt (C-3) | Probable |")
        found = self.lines(self.HEAD + "| 3 May 1852 | Birth of Anna Reed, act no. 12 (C-3) | Probable |\n| 1 May 1921 | Death of Anna Reed (C-4) | Probable |")
        self.assertEqual(len(found), 2, found)

    def test_row_that_fits_or_stays_open(self):
        """Q2031"""
        for day in ("3 May 1855", "1855-05-03", "1855", "May 1855", "21 April 1855 (Julian)", "21 April 1855", "21 April / 3 May 1855", "1854", "about 1852", "c. 1852", "before 1852", "1850s", "1852?", "", "3 May 1852 (in the index)"):
            self.passes(self.page(day), name="report.html")
        for event in ("Birth of Anna Reed (C-3, C-4)", "Birth of a son (C-3)", "Birth and baptism of Anna Reed (C-3)", "Baptism of Anna Reed (C-3)", "Birth of Anna Reed", "The family moved to Millbrook (C-3)", "Registration of the birth of Anna Reed (C-3)",
                      "Birth of Anna Reed, as her headstone says (C-3)", "Birth of Anna Reed; the act gives 1855 (C-3)", "Birth of P-1 (C-3)"):
            self.passes(self.page("3 May 1852", event), name="report.html")
        self.passes(self.page("3 May 1852", status="Disproven"), "<h2>Unresolved conflicts</h2>" + self.page("3 May 1852").replace("h2>", "h3>"), name="report.html")
        self.passes("| Date checked | Event | Claim |\n|---|---|---|\n| 3 May 2026 | Birth of Anna Reed | C-3 |", "| Date | Candidate event | Claim |\n|---|---|---|\n| 3 May 1852 | Birth of Anna Reed | C-3 |")

    def test_julian_event_and_living_person(self):
        """Q2031"""
        self.dates(birth="1855-05-15", written="3 May 1855", calendar="Julian")
        for day in ("3 May 1855", "3 May 1855 (Julian)", "15 May 1855", "15 May 1855 (Gregorian)"):
            self.passes(self.page(day), name="report.html")
        self.family(living_status="living")
        found = self.lines(self.page("3 May 1852"), "report.html")
        self.assertTrue([line for line in found if "is not the date of E-3" in line], found)
        self.assertNotIn("1852", " ".join(found))


class TestLifeYears(Case):
    TAG = "\n\nJan kept a mill [C-4: Probable]."

    def test_years_after_a_full_name(self):
        """Q2032"""
        for text in ("Anna Reed (1852–1920) was a miller.", "**Anna Reed** (b. 1852) was a miller.", "The miller was Anna Reed (born 1852).", "## Anna Reed, 1852–1920", "## Anna Reed (1852-1920)\n\nAnna Reed (1852–1920) was a miller.",
                     "Jan Mill (1850–1911) and Anna Reed (1852–1920) kept a mill.", "| Name | Work |\n|---|---|\n| Anna Reed (1852–1920) | miller |", "- Anna Reed (P-2, 1852–1920), miller", "Anna Reed (ur. 1852, zm. 1920) prowadziła młyn.",
                     "Anna Reed (geb. 1852, gest. 1920) war Müllerin.", "Anna Reed (*1852 †1920)", "Anna Reed (род. 1852) держала мельницу.", "Anna Reed (нар. 1852) тримала млин."):
            self.finds(text, text + self.TAG)
        self.finds("Anna Reed (1852–1920) was a miller [C-3: Probable].")
        self.finds("<h1>Anna Reed (1852–1920)</h1><p><b>Anna Reed</b> (1852–1920) was a miller.</p>", "<p>Anna Reed (1852–1920) was a miller [C-3: Probable].</p>", name="report.html")
        self.finds("## Anna Reed, 1855–1922", "Anna Reed (1855–1922).", pattern="E-4 in event-register.csv has 1920-02-12")

    def test_years_that_fit_or_stay_open(self):
        """Q2032"""
        for text in ("Anna Reed (1855–1920) was a miller.", "Anna Reed (about 1852) was a miller.", "Anna Reed (c. 1852–1920)", "Anna Reed (1870–1890) kept the mill.", "Anna Reed (1852)", "Anna Reed (3 May 1852)", "Anna Reed (1820–1890) was a miller.",
                     "The mill of Anna Reed (1852–1920) burned.", "Jan and Anna Reed (1852–1920)", "Her mother Anna Reed (1852–1920) came first.", "The tree gives Anna Reed (1852–1920).", "Anna Reed (1852–1920) is wrong; she was born in 1855.",
                     "We rejected Anna Reed (1852–1920).", "## Anna Reed, 1850–1870\n\nA mill.\n\n## Anna Reed, 1870–1920", "## Unresolved conflicts\n\nAnna Reed (1852–1920)", "Ewa Reed (1852–1920)", "Anna Reed Mill (1852–1920)",
                     "| Candidate | Result |\n|---|---|\n| Anna Reed (1852–1920) | another |", "| Relation | Name |\n|---|---|\n| Grandmother | Anna Reed (1852–1920) |"):
            self.passes(text, text + self.TAG)

    def test_two_people_and_a_living_person(self):
        """Q2032"""
        self.family(dict(person_id="P-3", living_status="deceased", preferred_label="Anna Reed"))
        self.passes("Anna Reed (1852–1920) was a miller.")
        self.family(dict(person_id="P-3", living_status="deceased", preferred_label="Anna Maria Reed"))
        self.passes("Anna Reed (1852–1920) was a miller.")
        self.family(living_status="living")
        found = self.lines("Anna Reed (b. 1852) was a miller.")
        self.assertTrue([line for line in found if "the birth of P-2 after the name is not the date of E-3" in line], found)
        self.assertNotIn("1852", " ".join(found))

    def test_years_with_one_event_or_a_baptism(self):
        """Q2032"""
        self.write("event-register.csv", dict(event_id="E-3", person_ids="P-2", event_type="birth", date_as_written="1855-05-03", date_sorted="1855-05-03", claim_ids="C-3", status="Probable"))
        self.passes("Anna Reed (1852–1920)")
        self.finds("Anna Reed (b. 1852, d. 1920)")
        self.dates(dict(event_id="E-5", person_ids="P-2", event_type="baptism", date_as_written="1856-01-02", date_sorted="1856-01-02", claim_ids="C-3", status="Probable"))
        self.passes("Anna Reed (1856–1920)")


class TestOutput(Case):
    COPY = "names, and full birth and death dates after a full name"

    def test_text_says_what_the_audit_read(self):
        """Q2029"""
        self.report("# For Maria\n\nAnna Reed was born on 3 May 1852.\n", "for-maria.md")
        self.check(*self.claims)
        out = self.run_text("--report", "for-maria.md")[1]
        self.assertIn(f"Report checked: for-maria.md ({self.COPY}", out)
        self.assertIn("for-maria.md:3: the sentence gives 1852-05-03", out)
        self.lines("<p>Anna Reed was born on 3 May 1852.</p>", "report.html")
        out = self.run_text()[1]
        self.assertIn(f"Report checked: report.html ({self.COPY}", out)
        self.assertNotIn("no report was checked", out)
        self.assertIs(self.summary()["html_names_only"], True)
        self.assertIsNone(self.summary()["html_report_checked"])
        self.lines("<p>Anna Reed was born on 3 May 1855 [C-3: Probable].</p>", "report.html")
        self.assertNotIn(self.COPY, self.run_text()[1])
        self.assertIs(self.summary()["html_names_only"], False)
        self.lines("Anna Reed kept a mill.")
        self.assertIn(f"The audit checked {self.COPY}", self.run_text()[1])

    def test_no_report_and_no_events(self):
        """Q2029"""
        self.check(*self.claims)
        self.assertIn("no report was checked", self.run_text()[1])
        self.lines(" ", "report.html")
        self.assertIn("no report was checked", self.run_text()[1])
        self.write("event-register.csv")
        self.lines("Anna Reed kept a mill.")
        self.assertIn("checked names only", self.run_text()[1])

    def test_unfinished_search_stands_once(self):
        """Q2024"""
        def out(*rows):
            self.write("search-log.csv", *(dict(search_id=f"S-{n}", timestamp=day, query=f"Mill {n}", source_or_domain=site, result_status=status, blocker="" if status == "found" else "login", next_step="ask") for n, (day, site, status) in enumerate(rows, 1)))
            self.check(*self.claims)
            return self.run_text()[1]

        text = out(("2026-04-01", "a.example.org", "blocked"))
        self.assertEqual(text.count("S-1"), 1, text)
        self.assertNotRegex(text, "(?m)^Unfinished searches: ")
        self.assertRegex(text, "(?m)^Sites whose newest search .*do not show that a record is missing")
        self.assertEqual(self.summary()["unfinished_searches"], {"blocked": ["S-1"], "partial": []})
        text = out(("2026-04-01", "a.example.org", "partial"), ("2026-04-02", "a.example.org", "found"))
        self.assertIn("Unfinished searches: partial: S-1. They do not show that a record is missing.\n", text)
        text = out(("2026-04-01", "a.example.org", "partial"), ("2026-04-02", "a.example.org", "found"), ("2026-04-02", "b.example.org", "blocked"))
        self.assertIn("Unfinished searches: partial: S-1.\n", text)
        self.assertEqual(text.count("do not show that a record is missing"), 1)


class TestProof(Case):
    def test_one_chain_and_no_rationale(self):
        """Q2021"""
        bare = dict(self.claim, status="Proven", artifact_ids="A-1", supporting_independence_groups="", rationale="")
        found = [w for w in self.check(bare)[1] if "chains" in w or "rationale" in w]
        self.assertEqual(found, ["C-1: status 'Proven' has fewer than 2 independent chains (found 1) and no rationale. One chain: A-1. Add a second chain and a rationale, or write Probable."])
        found = [w for w in self.check(dict(bare, artifact_ids="A-1;A-2"))[1] if "chains" in w or "rationale" in w]
        self.assertEqual(found, ["C-1: status 'Proven' missing rationale"])
        found = [w for w in self.check(dict(bare, rationale="One act is clear."))[1] if "chains" in w]
        self.assertEqual(found, ["C-1: status 'Proven' has fewer than 2 independent chains (found 1). One chain: A-1"])
        found = [w for w in self.check(dict(bare, artifact_ids=""))[1] if "chains" in w]
        self.assertIn("(found 0) and no rationale. Add two chains and a rationale, or lower the status.", found[0])
        self.link(status="Proven", supporting_artifact_ids="A-1", rationale="")
        found = [w for w in self.check()[1] if w.startswith("R-1") and ("chains" in w or "rationale" in w)]
        self.assertEqual(len(found), 1, found)
        self.assertIn("and no rationale. One chain: A-1.", found[0])

    def setUp(self):
        super().setUp()
        self.write("event-register.csv")

    def link(self, **fields):
        self.write("relationship-register.csv", dict(dict(relationship_id="R-1", person_a_id="P-1", relationship_type="spouse-of", person_b_id="P-2", status="Probable", confidence="moderate", rationale="An act."), **fields))

    def test_record_without_a_group(self):
        """Q2020"""
        self.artifacts[0]["independence_group"] = ""
        claims = [dict(self.claim, claim_id=f"C-{n}", status="Probable", artifact_ids="A-1", supporting_independence_groups="ACT-7") for n in (1, 2, 3)]
        self.link(supporting_artifact_ids="A-1", independence_groups="ACT-7")
        errors, warnings = self.check(*claims)
        self.assertEqual(errors, ["A-1: independence_group is blank, but C-1, C-2, C-3, R-1 declare 'ACT-7'. Write this group there, or correct the rows."])
        self.assertEqual([w for w in warnings if "A-1: missing" in w], [])
        self.assertEqual(self.summary()["rows_that_wait_for_a_group"], {"A-1": ["C-1", "C-2", "C-3", "R-1"]})
        # A row with two blank records is clear as soon as other rows show which is which.
        self.artifacts[1]["independence_group"] = ""
        both = dict(claims[2], artifact_ids="A-1;A-2", supporting_independence_groups="ACT-7;ACT-8")
        self.assertEqual(len(self.check(claims[0], both)[0]), 2)
        errors = self.check(claims[0], dict(claims[1], artifact_ids="A-2", supporting_independence_groups="ACT-8"), both)[0]
        self.assertEqual(errors, ["A-1: independence_group is blank, but C-1, C-3, R-1 declare 'ACT-7'. Write this group there, or correct the rows.",
                                  "A-2: independence_group is blank, but C-2, C-3 declare 'ACT-8'. Write this group there, or correct the rows."])
        self.assertIn("C-1, R-1 declare 'ACT-7' and C-2 declares 'ACT-9'. Write the right group there", self.check(claims[0], dict(claims[1], supporting_independence_groups="ACT-9"))[0][0])

    def test_group_that_differs_keeps_its_error(self):
        """Q2020"""
        claim = dict(self.claim, status="Probable", artifact_ids="A-1", supporting_independence_groups="ACT-7")
        self.assertRegex(self.check(claim)[0][0], "^C-1: declared independence_group 'ACT-7' is not backed by any cited")
        self.artifacts[0]["independence_group"] = ""
        for fields in (dict(artifact_ids="A-1;A-2"), dict(supporting_independence_groups="ACT-7;ACT-8"), dict(artifact_ids="A-1;A-99"), dict(supporting_independence_groups="A;unknown")):
            with self.subTest(fields=fields):
                errors, warnings = self.check(dict(claim, **fields))
                self.assertTrue([e for e in errors if e.startswith("C-1: declared")])
                self.assertIn("A-1: missing independence_group", warnings)
        self.artifacts[0]["status"] = "lead-only"
        self.assertRegex(self.check(claim)[0][0], "^C-1: declared")

    def test_group_with_the_name_of_a_living_person(self):
        """Q2020"""
        self.people(dict(person_id="P-1", living_status="living", preferred_label="Jan Mill"))
        self.artifacts[0]["independence_group"] = ""
        errors = self.check(dict(self.claim, status="Probable", artifact_ids="A-1", supporting_independence_groups="Jan Mill letters"))[0]
        self.assertNotIn("Mill", " ".join(errors))
        self.assertTrue([e for e in errors if e.startswith("A-1: independence_group is blank, but C-1 declares a group that can name a living person.")], errors)


class TestReview(Case):
    TAG = "\n\nJan kept a mill [C-4: Probable]."

    def shown(self, text):
        self.report(text + "\n")
        self.check(*self.claims)
        return [line for line in self.check(*self.claims)[1] + self.notes() if "final-report.md:" in line and "event-register.csv" in line]

    def test_no_date_of_a_person_who_can_be_alive(self):
        """Q2030, Q2031, Q2032, Q2033, Q2034, Q2035"""
        texts = ("Anna Reed was born on 3 May 1852." + self.TAG, "Anna Reed was born on 3 May 1852 (C-3, Probable).", "Anna Reed (1852–1920)", "## Anna Reed, 1852–1920", "## Anna Reed (P-2), 1852–1920", TestPeopleTable.HEAD + "| P-2 | Anna Reed | 1852–1920 | | | |",
                 TestClaimsTable.HEAD + "| C-3 | Anna Reed was born on 3 May 1852 | Probable | | | |", TestChronology.HEAD + "| 3 May 1852 | Birth of Anna Reed (C-3) | Probable |")
        # A living person took over the row, or an old row of a living person is marked deceased.
        setups = {"merged into a living person": (dict(candidate_status="merged into P-3"), dict(person_id="P-3", living_status="living", preferred_label="Anna Reed"), None),
                  "old row not known as dead": ({}, dict(person_id="P-3", living_status="living", preferred_label="Anna Reed", candidate_status="merged into P-2"), None),
                  "unknown person": ({}, None, "P-77"), "no person": ({}, None, ""), "one unknown person": ({}, None, "P-2;P-77")}
        count = 0
        for title, (fields, other, people) in setups.items():
            self.family(*([other] if other else []), **fields)
            rows = [dict(event_id=f"E-{n}", person_ids="P-2" if people is None else people, event_type=kind, date_as_written=day, date_sorted=day, claim_ids=f"C-{n}", status="Probable") for n, kind, day in ((3, "birth", "1855-05-03"), (4, "death", "1920-02-12"))]
            self.write("event-register.csv", *rows)
            for text in texts:
                with self.subTest(title=title, text=text):
                    found = self.shown(text)
                    count += len(found)
                    self.assertNotRegex(" ".join(found), "1852|1855|1920")
        self.assertGreater(count, 15)
        self.family()
        self.dates()
        for text in texts:
            self.assertRegex(" ".join(self.shown(text)), "1855")

    def test_older_date_checks_give_no_date_of_a_person_who_can_be_alive(self):
        """Q2030, Q2031"""
        vital = "| Person | Born | Died |\n|---|---|---|\n| Anna Reed (P-2) | 1852 | 1923 |"
        chronology = ("| Date (as written + calendar) | Normalized Date | Event and status | Place | Person ID | Artifacts |\n|---|---|---|---|---|---|\n"
                      "| 3 May 1852 | 1852-05-03 | Birth, Probable (C-3) | Vale | P-2 | A-1 |")
        merged = dict(person_id="P-3", living_status="living", preferred_label="Anna Reed", candidate_status="merged into P-2")
        for title, fields, more, people in (("living", dict(living_status="living"), (), "P-2"), ("unknown", dict(living_status="unknown"), (), "P-2"), ("no status", dict(living_status=""), (), "P-2"),
                                            ("old row not known as dead", {}, (merged,), "P-2"), ("one unknown person", {}, (), "P-2;P-77")):
            self.family(*more, **fields)
            self.write("event-register.csv", *(dict(event_id=f"E-{n}", person_ids=people, event_type=kind, date_as_written=day, date_sorted=day, claim_ids=f"C-{n}", status="Probable")
                                               for n, kind, day in ((3, "birth", "1855-05-03"), (4, "death", "1920-02-12"))))
            for text, said in ((vital, ("final-report.md:3: the birth of P-2 in this row is not the date of E-3", "final-report.md:3: the death of P-2 in this row is not the date of E-4")),
                               (chronology, ("final-report.md:3: the date in the row for C-3 is not the date of E-3",))):
                if text is vital and ";" in people:
                    continue  # This check reads only events of one person.
                with self.subTest(title=title, text=text):
                    found = self.shown(text)
                    self.assertEqual(len(found), len(said), found)
                    for line, start in zip(found, said):
                        self.assertTrue(line.startswith(start + " in event-register.csv. Check which date"), line)
                    self.assertNotRegex(" ".join(found), "1852|1855|1920|1923")
        self.family()
        self.dates()
        self.assertRegex(" ".join(self.shown(vital)), "is 1852 in this row, but E-3 .* has 1855-05-03.*is 1923 in this row, but E-4 .* has 1920-02-12")
        self.assertRegex(" ".join(self.shown(chronology)), "the row for C-3 gives 1852-05-03, but E-3 .* has 1855-05-03")

    def test_normalized_date_of_a_person_who_can_be_alive(self):
        """Q2030"""
        head = "| Claim ID | Person | Event | Normalized Date | Date as written |\n|---|---|---|---|---|\n"
        rows = ("| C-3 | P-2 | birth | 1951-07-04 | 5 July 1951 |", "| C-3 | P-2 | birth | 1951-07-04 | 4 July 1951 (Julian) |", "| C-3 | Anna | birth | 1951-07-04 | 5 July 1951 |", "| | Anna | birth | 1951-07-04 | 5 July 1951 |", "| | P-1, Anna Reed | birth | 1951-07-04 | 5 July 1951 |")
        self.write("event-register.csv")
        for status in ("living", "unknown", ""):
            self.family(living_status=status)
            for row in rows:
                with self.subTest(status=status, row=row):
                    self.report(head + row + "\n")
                    found = [line for line in self.check(*self.claims)[1] if "normalized date" in line]
                    self.assertEqual(found, ["final-report.md:3: the normalized date in this row does not fit the written date. Review both, or name the calendar beside the written date."])
        self.family()
        self.report(head + rows[0] + "\n")
        self.assertIn("the normalized date 1951-07-04 has another day", " ".join(self.check(*self.claims)[1]))

    def test_cell_with_a_second_matter(self):
        """Q2031"""
        for event in ("Anna Reed, born in Lipa, listed in the census (C-3)", "Birth, as given by Anna Reed in the census (C-3)", "Birth of Anna Reed; the family moved (C-3)", "Birth of Anna Reed, Census Return (C-3)", "Birth, School List (C-3)", "Birth, First Reading (C-3)",
                      "Anna Reed was born; will proved (C-3)", "Anna Reed was born and baptized in Lipa (C-3)", "Urodzenie Anny Reed, wpis w spisie (C-3)", "Рождение Анны, ревизия (C-3)", "Geburt, Volkszählung (C-3)", "Geburt der Anna Reed, Nachlass (C-3)",
                      "Birth of Anna Reed entered by the priest (C-3)", "Birth of Anna Reed / Census (C-3)", "Birth of Anna Reed: list of pupils (C-3)", "Birth of Anna Reed (school list) (C-3)", "Birth of Anna Reed in Census 1900 (C-3)"):
            self.passes(TestChronology.HEAD + f"| 3 May 1852 | {event} | Probable |")
        for event in ("Birth (C-3)", "Birth, Millbrook (C-3)", "Birth in Lipa (C-3)", "Birth of Anna Reed in Lipa Nowa (C-3)", "Anna Reed was born in Lipa (C-3)", "**Birth** of Anna Reed (P-2), Millbrook (C-3)", "Birth, Anna Reed (C-3)", "Urodzenie Anny Reed w Lipie (C-3)", "Geburt der Anna Reed in Lipa (C-3)",
                      "Birth of Anna Reed, 3 May 1852 (C-3)", "Birth of Anna Reed, act no. 12 (C-3)", "Birth of Anna Reed, Probable (C-3)"):
            self.finds(TestChronology.HEAD + f"| 3 May 1852 | {event} | Probable |")
        head = "| Date (as written) | Normalized Date | Event and status | Place | Person ID |\n|---|---|---|---|---|\n"
        for event in ("Birth, listed in the census (C-3)", "Birth of Anna Reed; the family moved (C-3)", "Birth, Census Return (C-3)"):
            self.passes(head + f"| 3 May 1852 | 1852-05-03 | {event} | Vale | P-2 |")
        for event in ("Birth, Probable (C-3)", "Birth of Anna Reed (C-3)", "Birth of Anna Reed, Millbrook [C-3: Probable]"):
            self.finds(head + f"| 3 May 1852 | 1852-05-03 | {event} | Vale | P-2 |")
        # The place of the event is known from its register.
        self.write("place-register.csv", dict(place_id="L-1", name_as_written="Vale", modern_name="Upper Vale"))
        self.write("event-register.csv", dict(event_id="E-3", person_ids="P-2", event_type="birth", date_as_written="1855-05-03", date_sorted="1855-05-03", claim_ids="C-3", place_id="L-1", status="Probable"))
        self.finds(TestChronology.HEAD + "| 3 May 1852 | Birth of Anna Reed, Upper Vale (C-3) | Probable |")
        self.passes(TestChronology.HEAD + "| 3 May 1852 | Birth of Anna Reed, Otterford (C-3) | Probable |")

    def test_doubt_in_the_sentence_before(self):
        """Q2033"""
        text = "Anna Reed was born on 3 May 1852."
        right = "Anna Reed was born on 3 May 1855."
        for before in ("There are two versions. ", "There are two versions. In the first, ", "Conflict: two dates exist. ", "Two dates exist. ", "The sources differ. ", "The acts disagree. ", "Są dwie wersje. ", "Есть две даты. ", "Es gibt zwei Daten. ", f"There are two versions. {right} "):
            self.passes(before + text + self.TAG, before + text + f" {right} We accept the second." + self.TAG)
        for before in ("The mill stood open. ", "Jan built the mill. ", "Her two sisters kept the mill. "):
            self.finds(before + text + self.TAG)
        self.finds("There are two versions of the song.\n\n" + text + self.TAG)

    def test_years_of_work_inside_the_life(self):
        """Q2032"""
        for years in ("1879–1920", "1855–1879", "1879–1900"):
            self.passes(f"Anna Reed ({years}) kept the mill.", f"Anna Reed ({years}) kept the mill." + self.TAG, f"## Anna Reed, {years}")
        for years in ("1855–1910", "1860–1920", "1852–1920", "1855–1922"):
            self.finds(f"Anna Reed ({years}) kept the mill.", pattern="in event-register.csv")
        # A column with the years of the life has no years of work.
        for years in ("1879–1920", "1855–1879"):
            self.finds(TestPeopleTable.HEAD + f"| P-2 | Anna Reed | {years} | | | |", pattern="in event-register.csv")

    def test_row_starts_with_the_event(self):
        """Q2031"""
        head = TestChronology.HEAD
        for event in ("Will proved after the death of Anna Reed (C-4)", "Death record of Anna Reed (C-4)", "Death certificate of Anna Reed (C-4)", "Sale of the mill after the death of Anna Reed (C-4)", "Gravestone, 2 years after her death (C-4)", "Obituary: death of Anna Reed (C-4)",
                      "Dział spadku, zgon Anny Reed (C-4)", "Раздел имущества, смерть Анны (C-4)", "Nachlass nach dem Tod (C-4)", "Death duties paid (C-4)", "Jan Mill sold the mill when Anna died (C-4)"):
            self.passes(head + f"| 5 May 1923 | {event} | Probable |")
        for event in ("Death of Anna Reed (C-4)", "Anna Reed died (C-4)", "**Death**, Millbrook (C-4)", "Anna Reed (P-2) died in Millbrook (C-4)", "Zgon Anny Reed (C-4)", "Anna Reed zmarła (C-4)", "Анна Рид умерла (C-4)", "Tod in Mühldorf (C-4)", "[Death of Anna Reed](#e4) (C-4)"):
            self.finds(head + f"| 5 May 1923 | {event} | Probable |", pattern="E-4 in event-register.csv has 1920-02-12")

    def test_day_of_a_second_birth_in_the_register(self):
        """Q2031, Q2034"""
        self.dates(dict(event_id="E-9", person_ids="P-2", event_type="birth", date_as_written="1852-05-03", date_sorted="1852-05-03", status="Probable"))
        for text in (TestChronology.HEAD + "| 3 May 1852 | Birth of Anna Reed (C-3) | Probable |", TestClaimsTable.HEAD + "| C-3 | Anna Reed was born on 3 May 1852 | Probable | | | |", "Anna Reed was born on 3 May 1852 (C-3, Probable)."):
            self.assertEqual(self.shown(text), [])

    def test_range_with_one_end_that_fits(self):
        """Q2030, Q2032"""
        people = TestPeopleTable.HEAD
        for years in ("1855–1910", "1860–1920"):
            self.finds(people + f"| P-2 | Anna Reed | {years} | | | |", f"Anna Reed ({years}) was a miller.", f"## Anna Reed, {years}", pattern="in event-register.csv")
        # With the ID, a heading can name a part of the life (Q1928).
        self.passes("## Anna Reed (P-2), 1855–1910", "## Anna Reed (P-2), 1860–1920")
        self.assertEqual(len(self.lines("## Anna Reed (P-2), 1852–1920")), 1)
        for years in ("1870–1890", "1855–1920"):
            self.passes(people + f"| P-2 | Anna Reed | {years} | | | |", f"Anna Reed ({years}) was a miller.", f"## Anna Reed, {years}", f"## Anna Reed (P-2), {years}")

    def test_next_sentence_hides_no_fault(self):
        """Q2033"""
        text = "Anna Reed was born on 3 May 1852."
        for rest in (" The mill opened in 1855.", " She is an open book.", " The mill stands open.", " Her version of the cake won.", " Jan possibly built the mill.", "\nThe mill opened in 1855."):
            self.finds(text + rest + self.TAG)
        for other in ("It is an open question whether Anna Reed was born on 3 May 1852.", "Still open: Anna Reed was born on 3 May 1852.", text + " That date is wrong, the act gives 1855.", text + " We rejected this date.", "Anna Reed was born on 3 May 1852, or in 1855."):
            self.passes(other + self.TAG)

    def test_all_waiting_rows_stand_in_the_text(self):
        """Q2020"""
        self.write("event-register.csv")
        self.artifacts[0]["independence_group"] = ""
        ids = [f"C-{n}" for n in range(1, 13)]
        errors = self.check(*(dict(self.claim, claim_id=cid, status="Probable", artifact_ids="A-1", supporting_independence_groups="ACT-7") for cid in ids))[0]
        self.assertIn(f"but {', '.join(ids)} declare 'ACT-7'", errors[0])

    def test_long_paragraph_with_many_faults(self):
        """Q2032, Q2033"""
        names = [f"{a}{b}ek Reed" for a in ("Ka", "Lo", "Mi", "Ne", "Pu", "Ra", "Si", "To", "Vu", "Za") for b in ("".join(p) for p in itertools.product("bdfgklmnpr", "aeiouy"[:4], "lr"))][:800]
        self.people(*(dict(person_id=f"P-{n}", living_status="deceased", preferred_label=label) for n, label in enumerate(names, 1)))
        self.write("event-register.csv", *(dict(event_id=f"E-{n}", person_ids=f"P-{n}", event_type="birth", date_as_written="1850-05-01", date_sorted="1850-05-01", status="Probable") for n in range(1, 801)))
        self.claims = [dict(self.claim, claim_id="C-4", subject_person_ids="P-1", status="Probable")]
        spent = []
        for year in (1850, 1847):
            self.report(" ".join(f"{label} ({'b. ' + str(year)}) was born on 1 May {year}." for label in names) + "\n\nJan kept a mill [C-4: Probable].\n")
            self.check(*self.claims)
            begin = time.process_time()
            found = audit.audit_case(self.case)["summary"]["notes"]
            spent.append(time.process_time() - begin)
        self.assertEqual(len([line for line in found if "final-report.md:1:" in line]), 1600)
        self.assertLess(spent[1], spent[0] + 1)


class TestSpeed(Case):
    def test_long_lines_stay_fast(self):
        for unit in ("Jan ", "a", "_", "*", "(", "C-3 ", "(Probable, ", "C-3 (", "b. 1852, ", "1852–1920 ", "Anna Reed (1852–1920) ", "Anna Reed (P-2, ", "(1852", "ACT ", "reject", "no x ", "- ", "†"):
            for start, end in (("", " 1852 [C-4: Probable]."), ("Anna Reed was born on 3 May 1852 (C-3, Probable) ", ""), ("Anna Reed was born on 3 May 1852 ", ""),
                               (TestPeopleTable.HEAD + "| P-2 | Anna Reed | ", " | | | |"), (TestClaimsTable.HEAD + "| C-3 | ", " 1852 | | | | |"),
                               (TestChronology.HEAD + "| 1852 | Birth (C-3) ", " | |"), (TestChronology.HEAD + "| 1852 ", " | Birth (C-3) | |"), ("## Anna Reed ", " 1852–1920")):
                with self.subTest(unit=unit, start=start[:20]):
                    self.report(start + unit * (30000 // len(unit)) + end + "\n\nx [C-4: Probable]\n")
                    self.check(*self.claims)
                    begin = time.process_time()
                    audit.audit_case(self.case)
                    self.assertLess(time.process_time() - begin, 5)
