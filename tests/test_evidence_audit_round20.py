"""Audit fictional registers and reports for the twentieth review."""
import csv
import json
import re
import tempfile
import time
from datetime import datetime
from pathlib import Path

from scripts import evidence_audit as audit
from scripts import register_search
from tests.test_evidence_audit_round17 import Case as BaseCase

YEAR = datetime.now().year


class Case(BaseCase):
    def found(self, *claims):
        """Return the warnings and the notes of a case without errors."""
        errors, warnings = self.check(*claims)
        self.assertEqual(errors, [])
        return warnings + self.notes()

    def each(self, texts, pattern="", claims=()):
        """Check one report for each text. Expect one finding that fits the pattern, or none without a pattern."""
        for text in texts:
            with self.subTest(text=text):
                self.report(f"# Mill\n\n{text}\n")
                found = self.found(*claims)
                self.assertEqual(len(found), bool(pattern), found)
                if pattern:
                    self.assertRegex(found[0], pattern)


class TestRegisters(Case):
    def test_recent_death_without_a_record(self):
        """Q1921"""
        for age in (92, 101, 107, 110):
            with self.subTest(age=age):
                self.person(birth_estimate=str(YEAR - age))
                self.assertIn(f"P-1 (born {YEAR - age}): living_status is deceased, but no estimate, event or claim gives the death", self.note("^P-1 "))
        self.person(birth_estimate=str(YEAR - 107))
        self.events(("P-1", "death", "1950", "", "1950"))
        self.silent()
        self.person()
        self.events(("P-1", "birth", f"3 May {YEAR - 107}", "", f"{YEAR - 107}-05-03"))
        self.note(rf"^P-1 \(born {YEAR - 107}\)")
        self.events()
        for fields in (dict(birth_estimate=str(YEAR - 111)), dict(birth_estimate=str(YEAR - 122)), dict(birth_estimate=str(YEAR - 107), death_estimate="1950"),
                       dict(birth_estimate=f"before {YEAR - 107}"), dict(birth_estimate=f"przed {YEAR - 107}"), dict(birth_estimate=f"до {YEAR - 107}"), dict(birth_estimate=f"vor {YEAR - 107}")):
            with self.subTest(fields=fields):
                self.person(**fields)
                self.silent()

    def test_burial_settles_an_unknown_status(self):
        """Q1923"""
        def notes(status, *events):
            self.people(dict(person_id="P-1", living_status=status, birth_estimate="1920"), dict(person_id="P-2", living_status=status, birth_estimate="1921"))
            self.events(*events)
            self.quiet()
            return [note for note in self.notes() if "living_status" in note]

        for kind in ("burial", "cremation"):
            for status in ("unknown", ""):
                with self.subTest(kind=kind, status=status):
                    self.assertEqual(notes(status, ("P-1", kind, "1943", "", "1943")), [
                        f"P-1: living_status is unknown or blank, but the register holds an established {kind} event: P-1 (E-1). Write deceased if both rows describe the same person."])
        # The death counts more, in either order.
        for kinds in (("burial", "death"), ("death", "burial")):
            found = notes("unknown", *(("P-1", kind, "1943", "", "1943") for kind in kinds))
            self.assertEqual(len(found), 1, found)
            self.assertIn(f"established death event: P-1 (E-{kinds.index('death') + 1})", found[0])
        found = notes("unknown", ("P-1", "burial", "1943", "", "1943"), ("P-2", "death", "1944", "", "1944"))
        self.assertRegex(found[0], r"^2 people: .*an established death or burial event: P-1 \(E-1\), P-2 \(E-2\)\. ")
        for status, *event in (("unknown", "P-1", "burial", "1943", "", "1943", "Possible"), ("unknown", "P-1;P-2", "burial", "1943", "", "1943"), ("unknown", "P-1", "reburial", "1943", "", "1943"),
                               ("unknown", "P-1", "baptism", "1920", "", "1920"), ("unknown", "P-1", "burial of a son", "1943", "", "1943")):
            with self.subTest(event=event):
                self.assertEqual(notes(status, event), [])
        self.people(dict(person_id="P-1", living_status="deceased", birth_estimate="1920"))
        self.events(("P-1", "burial", "1943", "", "1943"))
        self.assertFalse([note for note in self.notes() if "unknown or blank" in note])

    def test_probable_claim_on_one_index(self):
        """Q1933"""
        claim = dict(self.claim, artifact_ids="A-1", status="Probable")
        for value in ("index", "Index", "derivative"):
            with self.subTest(value=value):
                self.artifacts[0]["originality"] = value
                found = self.found(claim)
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], "^C-1: the grade Probable rests only on an index or another copy.*Read the original, or write Possible")
                self.assertEqual(self.check(claim), ([], []))
        # Two copies of one entry are one source.
        self.artifacts[1].update(originality="index", independence_group="X")
        self.assertEqual(len(self.found(dict(claim, artifact_ids="A-1;A-2"))), 1)
        self.artifacts[1]["independence_group"] = "Y"
        self.silent(dict(claim, artifact_ids="A-1;A-2"))
        self.silent(dict(claim, artifact_ids="A-1;A-3"))
        for status in ("Possible", "Unresolved"):
            self.silent(dict(claim, status=status))
        for value in ("image-of-original", "original", "official-extract", "transcription", ""):
            with self.subTest(value=value):
                self.artifacts[0]["originality"] = value
                self.silent(claim)
        # A lead has its own warning.
        self.artifacts[0].update(originality="index", status="lead-only", directness="lead-only")
        found = self.found(claim)
        self.assertEqual(len(found), 1, found)
        self.assertIn("lead-only", found[0])

    def test_many_claims_on_an_index_share_one_note(self):
        """Q1933"""
        self.artifacts[0]["originality"] = "index"
        claims = [dict(self.claim, claim_id=f"C-{n}", artifact_ids="A-1", status="Probable", claim_text=f"Jan had field {n}") for n in range(1, 9)]
        found = [text for text in self.found(*claims) if "index" in text]
        self.assertEqual(len(found), 1, found)
        self.assertIn("C-5 and 3 more: ", found[0])

    def test_found_without_a_record(self):
        """Q1934"""
        def log(result, artifact=""):
            self.write("search-log.csv", dict(search_id="S-4", timestamp="2026-04-01", query="Mill", source_or_domain="phone call", result_status=result, artifact_ids=artifact))

        log("found")
        text = self.one("^S-4: result_status=found with empty artifact_ids")
        for words in ("List the records", "register your note", "not-found"):
            self.assertIn(words, text)
        log("found", "A-1")
        self.quiet()
        log("not-found")
        self.quiet()


class TestOutput(Case):
    def test_report_without_ids(self):
        """Q1929"""
        self.report("# For Maria\n\nJan Mill was born on 18 March 1850.\n")
        self.check()
        out = self.run_text()[1]
        self.assertIn("names only", out)
        self.assertIn("final-report.md", next(line for line in out.splitlines() if "names only" in line))
        self.assertIs(self.summary()["report_names_only"], True)
        self.assertEqual(self.summary()["report_checked"], "final-report.md")
        for text in ("Born 1850 (C-1).", "Born 1850 [C-1: Proven].", "| Person ID | Names |\n|---|---|\n| P-1 | Jan |", "## Jan Mill (P-1), 1850–1910"):
            with self.subTest(text=text):
                self.report(text + "\n")
                out = self.run_text()[1]
                self.assertIn("Report checked: final-report.md\n", out)
                self.assertNotIn("names only", out)
                self.assertIs(self.summary()["report_names_only"], False)
        (self.case / "final-report.md").unlink()
        self.assertNotIn("names only", self.run_text()[1])
        self.assertIs(self.summary()["report_names_only"], False)

    def test_long_list_of_open_claims(self):
        """Q1935"""
        def line(count):
            self.report("Born 1850 [C-1: Proven].\n")
            self.check(self.claim, *(dict(claim_id=f"C-{n}", status="Unresolved", claim_text=f"Question {n}") for n in range(100, 100 + count)))
            self.assertEqual(len(self.summary()["open_items_not_in_report"]), count)
            return next(line for line in self.run_text()[1].splitlines() if "does not name" in line)

        text = line(40)
        self.assertIn("does not name: 40 (C-100 (Unresolved), ", text)
        self.assertIn("C-104 (Unresolved) and 35 more). --json lists all. Add them", text)
        self.assertNotIn("C-105", text)
        self.assertIn("does not name: C-100 (Unresolved), C-101 (Unresolved), C-102 (Unresolved). Add them, or say", line(3))


class TestDates(Case):
    def setUp(self):
        super().setUp()
        self.claims = [dict(self.claim, claim_id=f"C-{n}", status="Probable", subject_person_ids=f"P-{1 if n < 3 else 2}") for n in (1, 2, 3)]
        self.people(dict(person_id="P-1", living_status="deceased", preferred_label="Jan Mill"), dict(person_id="P-2", living_status="deceased", preferred_label="Ewa Krol"),
                    dict(person_id="P-5", living_status="deceased", preferred_label="Adam Mill"))
        self.vital()

    def vital(self, born=("8 March 1850", "", "1850-03-08"), died=("1 February 1910", "", "1910-02-01"), *more):
        rows = [dict(event_id=f"E-{n}", person_ids=who, event_type=kind, date_as_written=written, calendar=calendar, date_sorted=day, claim_ids=claim, status="Probable")
                for n, who, kind, (written, calendar, day), claim in ((1, "P-1", "birth", born, "C-1"), (2, "P-1", "death", died, "C-2"))]
        self.write("event-register.csv", *rows, *more)

    def same(self, *texts):
        self.each(texts, claims=self.claims)

    def differs(self, pattern, *texts):
        self.each(texts, pattern, self.claims)

    def test_month_in_a_sentence(self):
        """Q1925"""
        self.differs(r"^final-report\.md:3: the sentence for C-1 gives 1851-03, but E-1 in event-register\.csv has 1850-03-08\. Check which date",
                     "Jan was born in March 1851 [C-1: Probable].", "Jan Mill (P-1) was born in March 1851 [C-1: Probable].", "Jan was born in Millbrook in March 1851 [C-1: Probable].",
                     "The census names him. Jan was born in March 1851 [C-1: Probable].", "Jan urodził się w marcu 1851 [C-1: Probable].", "Ян родился в марте 1851 года [C-1: Probable].",
                     "Ян народився в березні 1851 року [C-1: Probable].", "Jan, geboren im März 1851 [C-1: Probable].")
        self.differs("gives 1912-05, but E-2", "Jan died in May 1912 [C-2: Probable].", "Jan zmarł w maju 1912 roku [C-2: Probable].")
        # Two faults side by side.
        self.report("Jan was born in March 1851 [C-1: Probable]. He died in May 1912 [C-2: Probable].\n")
        self.assertEqual(len(self.found(*self.claims)), 2)

    def test_month_that_fits_or_belongs_elsewhere(self):
        """Q1925"""
        self.same(*(f"{text} [C-1: Probable]." for text in (
            "Jan was born in 1850", "Jan was born in March 1850", "Jan was born about 1851", "Jan was born about March 1851", "Jan was born in about March 1851", "Jan was born in early March 1851",
            "Jan was born in February 1850", "Jan was born before March 1851", "Jan was not born in March 1851", "Jan's father was born in March 1821", "Jan was the son of Piotr, who was born in March 1821",
            "Jan was born in Millbrook, which burned in March 1851", "Jan was born in the house that stood in March 1851", "Jan was born in March 1851 or 1850", "Jan was born in March 1851?",
            "Jan was born in the spring of 1851", "Jan was born in March 1851 and died in 1910", "Jan was born and Ewa died in March 1851", "Jan, aged 11 in March 1861, was born here",
            "Family stories say that Jan was born in March 1851", "Ada recalled that Jan was born in March 1851", "Jan may have been born in March 1851", "Jan was born in March 1851 according to his grave",
            "The index has March 1851, and Jan was born in March 1850", "The act of March 1851 names the birth", "Jan was born in March, and the act dates from 1851", "Jan was baptized in March 1851",
            "Jan was born in May 1850s", "Jan was born in March 1851 census", "Ojciec Jana urodził się w marcu 1821", "Jan urodził się około marca 1851", "Отец Яна родился в марте 1821 года",
            "Ян родился до марта 1851 года", "Батько Яна народився в березні 1821 року", "Jans Vater, geboren im März 1821", "Jan urodził się przed marcem 1851", "Jan, geboren um März 1851")))
        # A Julian day can fall in the next month or year, and the English year began in March.
        for born, month in ((("25 March 1850", "Julian", "1850-04-06"), "March 1850"), (("25 March 1850", "Julian", "1850-04-06"), "April 1850"), (("25 December 1850", "Julian", "1851-01-06"), "December 1850"),
                            (("25 December 1850", "Julian", "1851-01-06"), "January 1851"), (("10 February 1720", "", "1721-02-10"), "February 1720"), (("10 February 1720/21", "", "1721-02-10"), "February 1720"),
                            (("about 1850", "", "1850"), "March 1852"), (("before 1880", "", "1880"), "March 1870"), (("1850", "", "1850"), "March 1850"), (("aged 30", "", "1850"), "March 1852")):
            with self.subTest(born=born, month=month):
                self.vital(born)
                self.report(f"Jan was born in {month} [C-1: Probable].\n")
                self.assertFalse([text for text in self.found(*self.claims) if "the sentence for" in text])

    def test_year_in_a_sentence(self):
        """Q1925"""
        self.differs(r"^final-report\.md:3: the sentence for C-1 gives 1861, but E-1 in event-register\.csv has 1850-03-08\. Check which date",
                     "Jan was born in 1861 [C-1: Probable].", "He was born in 1861 [C-1: Probable].", "Jan Mill (P-1) was born in 1861 [C-1: Probable].", "Jan Mill, a miller from Vale, was born in 1861 [C-1: Probable].",
                     "Jan was born in Millbrook in 1861 [C-1: Probable].", "- born in 1861 [C-1: Probable]", "Jan urodził się w 1861 roku [C-1: Probable].", "Он родился в 1861 году [C-1: Probable].",
                     "Він народився у 1861 році [C-1: Probable].", "Jan, geboren im Jahr 1861 [C-1: Probable].")
        for when in ("March 1851", "1861"):
            self.same(f"Ewa Krol (P-2) was born in {when} [C-1: Probable].", f"Ewa was born in {when} [C-1: Probable].")
        self.report("Jan was born in 1861 [C-1: Probable]. He died in 1921 [C-2: Probable].\n")
        self.assertEqual(len(self.found(*self.claims)), 2)
        self.vital(("1850", "", "1850"))
        self.differs("gives 1861, but E-1", "Jan was born in 1861 [C-1: Probable].")

    def test_year_that_fits_or_belongs_elsewhere(self):
        """Q1925"""
        self.same("Jan was born in 1850 [C-1: Probable].", "Jan was born in 1849 [C-1: Probable].", "Jan was born in 1851 [C-1: Probable].", "Jan was born about 1861 [C-1: Probable].",
                  "Jan was born in about 1861 [C-1: Probable].", "Jan was born before 1861 [C-1: Probable].", "Jan was born after 1841 [C-1: Probable].", "Jan was born by 1861 [C-1: Probable].",
                  "Jan was born between 1861 and 1863 [C-1: Probable].", "Jan was born in 1861 or 1862 [C-1: Probable].", "Jan was born in 1861 or so [C-1: Probable].", "Jan was born in 1861/62 [C-1: Probable].",
                  "Jan was born in 1861-62 [C-1: Probable].", "Jan was born in the 1860s [C-1: Probable].", "Jan was born in 1861? [C-1: Probable]", "Jan was born in 1861 at the latest [C-1: Probable].",
                  "Jan was probably born in 1861 [C-1: Probable].", "Jan was not born in 1861 [C-1: Probable].", "The census says Jan was born in 1861 [C-1: Probable].", "Jan's brother was born in 1861 [C-1: Probable].",
                  "Piotr was born in 1861 [C-1: Probable].", "Jan's friend Piotr was born in 1861 [C-1: Probable].", "Jan and Piotr were born in 1861 [C-1: Probable].", "Jan, whose wife was born in 1861, farmed [C-1: Probable].",
                  "Jan moved in 1861 [C-1: Probable].", "Jan was born in 1850 and moved in 1861 [C-1: Probable].", "Jan was born in Vale, and the mill burned in 1861 [C-1: Probable].",
                  "Jan urodził się około 1861 roku [C-1: Probable].", "Jan urodził się przed 1861 [C-1: Probable].", "Ян родился около 1861 года [C-1: Probable].", "Ян родился до 1861 года [C-1: Probable].",
                  "Ян народився близько 1861 року [C-1: Probable].", "Jan wurde um 1861 geboren [C-1: Probable].", "Jan, geboren vor 1861 [C-1: Probable].", "Jan died in 1909 [C-2: Probable].")
        for event in (("about 1850", "", "1850"), ("before 1850", "", "1850"), ("1850?", "", "1850"), ("1850-1860", "", "1850"), ("ok. 1850", "", "1850"), ("po 1850", "", "1850")):
            with self.subTest(event=event):
                self.vital(event)
                self.same("Jan was born in 1861 [C-1: Probable].")
        # An older act can write 1749 for a day in January 1750.
        self.vital(("10 January 1749", "", "1750-01-10"), ("1800", "", "1800"))
        self.same("Jan was born in 1749 [C-1: Probable].")

    def test_date_after_a_label(self):
        """Q1926"""
        self.differs(r"^final-report\.md:3: the sentence for C-1 gives 1851-03-18, but E-1 in event-register\.csv has 1850-03-08",
                     "- Born: 18 March 1851 [C-1: Probable]", "- **Born:** 18 March 1851 [C-1: Probable]", "**Born**: 18 March 1851 (C-1: Probable)", "* Birth: 18 March 1851 in Millbrook [C-1: Probable]",
                     "Born: 18 March 1851 [C-1: Probable].", "- Date of birth: 18 March 1851 [C-1: Probable]", "- Urodzony: 18 marca 1851 [C-1: Probable]", "- Родился: 18 марта 1851 г. [C-1: Probable]",
                     "- Geboren: 18. März 1851 [C-1: Probable]")
        self.differs("gives 1851, but E-1", "- Born: 1851 [C-1: Probable]", "- **Birth:** 1851, Millbrook [C-1: Probable]")
        self.differs("gives 1851-03, but E-1", "- Born: March 1851 [C-1: Probable]")
        self.differs("gives 1912-05-05, but E-2", "- Died: 5 May 1912 [C-2: Probable]", "- **Death:** 5 May 1912 [C-2: Probable]")
        self.report("Born: 18 March 1851 [C-1: Probable]\nDied: 5 May 1912 [C-2: Probable]\n")
        self.assertEqual([text.split(": the")[0] for text in self.found(*self.claims)], ["final-report.md:1", "final-report.md:2"])
        self.same(*(f"- {text} [C-1: Probable]" for text in (
            "Born: 8 March 1850", "**Born:** 8 March 1850", "Born: March 1850", "Born: 1850", "Born: 1850, Millbrook", "Born: about 1851", "Born: c. 1851", "Born: 1851?", "Born: 1851 or 1852", "Born: 1850/51",
            "Born: 1851–1853", "Born: before 1852", "Born: between 1851 and 1853", "Born: 20 March 1850", "Baptized: 10 March 1850", "Baptized: 10 March 1851", "Birth registered: 18 March 1851",
            "Birth record: 18 March 1851", "Birth: registered on 18 March 1851", "Born: 1851 in the index, 1850 in the act", "Father born: 18 March 1821", "Born: Millbrook, house 1851", "Urodzony: około 1851",
            "Родился: до 1851", "Народився: близько 1851", "Geboren: um 1851", "Born: 1851 (age in the census)", "Census: 18 March 1851", "Born: act 1851")))

    def test_birth_and_death_in_a_people_table(self):
        """Q1924"""
        def table(row, header="Person | Born | Died"):
            return f"| {header} |\n|{'---|' * (header.count('|') + 1)}\n| {row} |"

        self.report(table("Jan Mill (P-1) | 18 March 1851 | 1912") + "\n")
        found = self.found(*self.claims)
        self.assertEqual(len(found), 2, found)
        self.assertRegex(found[0], r"^final-report\.md:3: the birth of P-1 is 1851-03-18 in this row, but E-1 in event-register\.csv has 1850-03-08\. Check which date")
        self.assertRegex(found[1], r"^final-report\.md:3: the death of P-1 is 1912 in this row, but E-2 in event-register\.csv has 1910-02-01")
        self.differs("^final-report.md:5: the birth of P-1", table("Jan Mill (P-1) | 1851 | 1910"), table("P-1 | Jan Mill | March 1851 |", "ID | Name | Birth | Death"), table("Jan (P-1) | **1851** | 1910 | Ewa", "Person | Born | Died | Spouse"),
                     table("Jan (P-1) | 1851, Millbrook | 1910"), table("Jan (P-1) | 1851 [C-1: Probable] | 1910"), table("Jan (P-1) | 18 marca 1851 | 1910", "Osoba | Data urodzenia | Zgon"))
        self.same(*(table(row) for row in (
            "Jan Mill (P-1) | 8 March 1850 | 1910", "Jan Mill (P-1) | about 1851 | 1910", "Jan Mill (P-1) | | ", "Ewa Krol (P-2) | 1853 | 1920", "Jan Mill (P-1) | March 1850 | 1 Feb 1910", "Jan Mill (P-1) | 1850? | –",
            "Jan Mill (P-1) | c. 1851 | after 1911", "Jan Mill (P-1) | 1851–1853 | 1910", "Jan Mill (P-1) | 20 March 1850 | 1910", "Jan Mill (P-1) | Millbrook | 1910", "Jan Mill (P-1) and Ewa (P-2) | 1853 | 1920",
            "Jan Mill | 1851 | 1912", "Father of Jan (P-1) | 1821 | 1890", "Jan Mill (P-1) | 1851 (census) | 1910", "Jan Mill (P-1) | ok. 1851 | до 1912", "Jan Mill (P-1) | um 1851 | przed 1912", "Jan Mill (P-1) | act 1851 | 1910")),
            table("Jan Mill (P-1) | Adam | 1880", "Person | Child | Born"), table("Adam | 1880 | P-1", "Child | Born | Father"), table("Jan (P-1) | Ewa | 1853", "Person | Spouse | Born"),
            table("Jan (P-1) | 1851", "Person | Birth record"), table("Jan (P-1) | 1851", "Mother | Born"), table("Jan (P-1) | 1897", "Person | Census"),
            "## Old versions\n\n" + table("Jan Mill (P-1) | 1851 | 1912"))

    def test_table_and_heading_with_an_event_that_is_open(self):
        """Q1924 and Q1927"""
        text = "| Person | Born |\n|---|---|\n| Jan Mill (P-1) | 1861 |\n\n## Jan Mill (P-1), 1861–1912\n"
        extra = dict(event_id="E-3", person_ids="P-1", event_type="birth", date_as_written="1861", date_sorted="1861", status="Probable")
        for born, more in ((("about 1850", "", "1850"), ()), (("before 1880", "", "1880"), ()), (("1850", "", ""), ()), (("8 March 1850", "", "1850-03-08"), (dict(extra, status="Possible"),))):
            with self.subTest(born=born, more=more):
                self.vital(born, ("about 1910", "", "1910"), *more)
                self.report(text)
                self.assertFalse([item for item in self.found(*self.claims) if item.startswith("final-report.md")])
        # Parents in the row of a birth are not the child.
        self.write("event-register.csv", dict(event_id="E-4", person_ids="P-5;P-1", event_type="birth", date_as_written="1880", date_sorted="1880", status="Probable"))
        self.report(text)
        self.assertFalse([item for item in self.found(*self.claims) if item.startswith("final-report.md")])

    def test_table_keeps_the_birth_of_the_living(self):
        """Q1924: the warning names the cell, and gives no date of a living person."""
        self.people(dict(person_id="P-1", living_status="living", preferred_label="Jan Mill"))
        self.write("event-register.csv", dict(event_id="E-1", person_ids="P-1", event_type="birth", date_as_written="8 March 1980", date_sorted="1980-03-08", status="Probable"))
        self.report("| Person | Born |\n|---|---|\n| Jan Mill (P-1) | 9 March 1981 |\n")
        claims = [dict(self.claim, subject_person_ids="P-1")]
        errors, warnings = self.check(*claims)
        text = [item for item in warnings if item.startswith("final-report.md:3")]
        self.assertEqual(len(text), 1, warnings)
        self.assertNotRegex(text[0], "198")

    def test_life_years_in_a_heading(self):
        """Q1927"""
        self.differs(r"^final-report\.md:3: the heading gives P-1 the life years 1861–1912, but E-1 and E-2 in event-register\.csv give 1850 and 1910\. ",
                     "## Jan Mill (P-1), 1861–1912", "## Jan Mill (P-1, 1861-1912)", "### P-1 Jan Mill (1861–1912)", "## Jan Mill, 1861 – 1912 (P-1)", "## 1. **Jan Mill** (P-1), 1861–1912", "## Jan Mill (P-1), *1861–†1912")
        self.differs("life years 1850–1912, but", "## Jan Mill (P-1), 1850–1912")
        self.same("## Jan Mill (P-1), 1850–1910", "## Jan Mill (P-1), about 1850–1910", "## Jan Mill (P-1), about 1861–1912", "## Jan Mill (P-1), c. 1861–1912", "## Jan Mill, 1861–1912", "## Ewa Krol (P-2), 1853–1920",
                  "## Jan Mill (P-1) in America, 1890–1895", "## Jan Mill (P-1), 1890–1895", "## Letters of Jan Mill (P-1), 1861–1912", "## Military Service (P-1), 1870–1874", "## Jan Mill (P-1), 1861–1912?",
                  "## Parents of Jan Mill (P-1), 1822–1890", "## Jan Mill (P-1) and Ewa Krol (P-2), 1875–1912", "## Ewa, wife of Jan Mill (P-1), 1853–1920", "## Dzieci (P-1), 1875–1890", "## Дети (P-1), 1875–1890",
                  "## Kinder (P-1), 1875–1890", "## Mill family, 1700–1912", "Jan Mill (P-1) worked in the mill, 1861–1912.", "## Jan Mill (P-1), 1850–1880\n\n## Jan Mill (P-1), 1880–1910")

    def test_turned_parent_and_child(self):
        """Q1928"""
        self.ties(dict(relationship_id="R-4", person_a_id="P-1", person_b_id="P-5", status="Probable"))
        self.differs(r"^final-report\.md:3: R-4 is 'P-5 father of P-1' in report, but 'P-1 parent-of P-5' in register\. Check which person is the parent",
                     "Adam Mill (P-5) was the father of Jan Mill (P-1) [R-4: Probable].", "The act names both. Adam Mill (P-5) was the father of Jan Mill (P-1) (R-4).", "- Adam (P-5) is the father\nof Jan (P-1) [R-4: Probable]")
        self.differs("P-1 son of P-5", "Jan Mill (P-1) was the son of Adam Mill (P-5) [R-4: Probable].")
        self.same(*(f"{text} [R-4: Probable]." for text in (
            "Jan Mill (P-1) was the father of Adam Mill (P-5)", "Adam Mill (P-5) was the son of Jan Mill (P-1)", "Adam Mill was the father of Jan Mill", "Adam Mill (P-5) was the father of Jan Mill",
            "Adam Mill (P-5) was not the father of Jan Mill (P-1)", "It is not true that Adam (P-5) was the father of Jan (P-1)", "One tree says Adam (P-5) was the father of Jan (P-1)", "The widow of Adam (P-5) was the mother of Jan (P-1)",
            "Adam (P-5) was the grandfather of Jan (P-1)", "Adam (P-5) was the godfather of Jan (P-1)", "Adam (P-5) was the father of Jan's wife (P-1)", "Adam (P-5) was the father of (P-1)'s wife", "Was Adam (P-5) the father of Jan (P-1)?",
            "Adam (P-5), Ewa (P-2) and the father of Jan (P-1) signed", "If Adam (P-5) was the father of Jan (P-1), the ages fail", "The father of Adam (P-5) was Jan (P-1)")))
        self.same("Adam (P-5) was the father of Jan (P-1).", "Adam (P-5) was the father of Jan (P-1). Another link follows [R-4: Probable].", "Ewa (P-2) was the daughter of Jan (P-1) [R-4: Probable].")


    def test_date_of_a_namesake(self):
        """Q1925"""
        self.same("Another Jan Mill was born in 1861 in Vale [C-1: Probable].", "A second Jan Mill, born in 1861, lived in Vale [C-1: Probable].", "The other Jan was born in Vale in March 1861 [C-1: Probable].",
                  "A younger Jan Mill was born in 1861 [C-1: Probable].", "Jan Mill the younger was born in 1861 [C-1: Probable].", "Another Jan Mill was born on 5 March 1861 in Vale [C-1: Probable].",
                  "Drugi Jan Mill urodził się w 1861 roku [C-1: Probable].", "Inny Jan Mill urodził się w 1861 roku [C-1: Probable].", "Młodszy Jan urodził się w 1861 roku [C-1: Probable].", "Другой Ян родился в 1861 году [C-1: Probable].",
                  "Ein anderer Jan Mill, geboren im Jahr 1861, lebte hier [C-1: Probable].", "Der jüngere Jan Mill, geboren im Jahr 1861 [C-1: Probable].", "Outro Jan Mill nasceu em 5 de março de 1861 [C-1: Probable].", "Inny Jan Mill urodził się 5 marca 1861 [C-1: Probable].")
        self.differs("the sentence for C-1 gives 1861", "Jan Mill, the younger son of Adam, was born in 1861 [C-1: Probable].", "On the other farm Jan was born in 1861 [C-1: Probable].")

    def test_full_date_keeps_its_old_check(self):
        """The quiet words are for a month, a year, a label and a table."""
        for name in ("Jan Mill", "Anders Nilsson", "Anderson Reed", "Johann Buchner", "Johann Buch", "Segundo Vilar", "Andere Pass"):
            self.people(dict(person_id="P-1", living_status="deceased", preferred_label=name), dict(person_id="P-2", living_status="deceased", preferred_label="Ewa Krol"))
            self.differs("the sentence for C-1 gives 1850-03-09", f"{name} was born on 9 March 1850 [C-1: Probable].")
            self.differs("the sentence for C-1 gives 1861", f"{name} was born in 1861 [C-1: Probable].")
            self.differs("the birth of P-1 is 1861", f"| Person | Born | Note |\n|---|---|---|\n| {name} (P-1) | 1861 | no children |")
            self.same(f"Another {name} was born on 9 March 1850 [C-1: Probable].")
        self.people(dict(person_id="P-1", living_status="deceased", preferred_label="Jan Mill"), dict(person_id="P-2", living_status="deceased", preferred_label="Ewa Krol"))
        self.differs("the sentence for C-1 gives 1850-03-09", *(f"{text} [C-1: Probable]." for text in (
            "The birth certificate states that Jan was born on 9 March 1850", "The parish book shows that Jan was born on 9 March 1850", "Jan Mill senior was born on 9 March 1850", "Jan Mill, the first Mill in Vale, was born on 9 March 1850",
            "Jan Mill, geboren in Buchholz am 9. März 1850", "Jan Mill urodził się w Książu 9 marca 1850", "A younger Jan Mill was born on 9 March 1850", "On another Monday Jan was born on 9 March 1850")))
        self.differs("the sentence for C-1 gives 1861", "Jan Mill urodził się w Książu w 1861 roku [C-1: Probable].", "- Born: 1861, Buchholz [C-1: Probable]")
        self.same("W księdze Jan Mill, urodzony w 1861 roku [C-1: Probable].", "Im Buch steht Jan Mill, geboren im Jahr 1861 [C-1: Probable].")

    def test_date_that_a_source_or_the_person_reports(self):
        """Q1925 and Q1926"""
        self.same("W paszporcie Jan Mill, urodzony w 1852 roku [C-1: Probable].", "Jan twierdził, że urodził się w 1853 roku [C-1: Probable].", "The passport has Jan Mill, born in 1852 [C-1: Probable].",
                  "Jan wrote that he was born in 1852 [C-1: Probable].", "His naturalization states he was born in March 1852 [C-1: Probable].", "Im Pass steht Jan Mill, geboren im Jahr 1852 [C-1: Probable].",
                  "В паспорте Ян, родился в 1852 году [C-1: Probable].", "- Born: 1852, Passport [C-1: Probable]", "- Born: 1852 in Passport [C-1: Probable]", "- Died: 3 February 1910, Burial Book [C-2: Probable]",
                  "- Died: 1912, Obituary [C-2: Probable]")
        self.differs("the sentence for C-1 gives 1861", "- Born: 1861, Bookham [C-1: Probable]", "- Born: 1861, Vale [C-1: Probable]")

    def test_wedding_with_another_spouse(self):
        """Q1926"""
        self.vital(("8 March 1850", "", "1850-03-08"), ("1 February 1910", "", "1910-02-01"),
                   dict(event_id="E-3", person_ids="P-1;P-2", event_type="marriage", date_as_written="5 May 1875", date_sorted="1875-05-05", claim_ids="C-3", status="Probable"))
        self.same("- Married: 1899, Anna Reed [C-3: Probable]", "- Married: 1899, Anna [C-3: Probable]", "- Married: 5 May 1899, Anna Reed [C-3: Probable]", "Jan married Anna Reed in 1899 [C-3: Probable].",
                  "Jan married Anna in 1899 [C-3: Probable].", "Jan married in Vale in 1899 for the second time [C-3: Probable].", "They were born in 1878 [C-1: Probable].", "They died in 1912 [C-2: Probable].", "They married in 1875 [C-3: Probable].",
                  "Jan's parents met in Vale, and they married in 1848 [C-3: Probable].", "They married about 1878 [C-3: Probable].", "Another couple came; they married in 1878? [C-3: Probable]")
        self.differs("the sentence for C-3 gives 1878", "- Married: 1878, Ewa Krol [C-3: Probable]", "- Married: 1878, Vale [C-3: Probable]", "- Married: 1878 [C-3: Probable]", "Jan married Ewa Krol in 1878 [C-3: Probable].",
                     "Jan married in Vale in 1878 [C-3: Probable].", "They married in 1878 [C-3: Probable].", "They married in Vale in 1878 [C-3: Probable].")

    def test_table_that_gives_what_each_source_says(self):
        """Q1924"""
        def table(row, header):
            return f"| {header} |\n|{'---|' * (header.count('|') + 1)}\n| {row} |"

        self.same(table("Jan Mill (P-1) | Census 1881 | 1852", "Person | Source | Born"), table("Census 1881 | Jan Mill (P-1) | 1852", "Source | Person | Born"), table("Jan (P-1) | Spis 1881 | 1852", "Osoba | Źródło | Urodzenie"),
                  table("Jan Mill (P-1) | 1852 | Vale", "Person | Born | Document"), table("Jan Mill (P-1) | 1852 | the census; the act has 1850", "Person | Born | Note"), table("Jan Mill of Vale, not P-1 | 1861 | no", "Person | Born | Fits"),
                  table("Jan Mill of Vale (P-1) | 1861 | yes", "Candidate | Born | Fits"), table("Jan Mill (P-1) | 1852 | his passport", "Person | Born | Note"), table("Another Jan Mill (P-1) | 1861", "Person | Born"))
        self.differs("the birth of P-1 is 1852", table("Jan Mill (P-1) | 1852 | a miller", "Person | Born | Note"), table("Jan Mill (P-1) | 1852 | Vale", "Person | Born | Place"))

    def test_relative_clause_and_years_of_a_part(self):
        """Q1927 and Q1928"""
        self.ties(dict(relationship_id="R-4", person_a_id="P-1", person_b_id="P-5", status="Probable"))
        self.same("Adam (P-5), the father of whom was Jan (P-1) [R-4: Probable].", "Adam (P-5): father of record Jan (P-1) [R-4: Probable].", "Adam (P-5), the son of whose neighbour was Jan (P-1) [R-4: Probable].", "## Jan Mill (P-1), 1850–1882", "## Jan Mill (P-1), 1861–1910")
        self.differs("R-4 is 'P-5 father of P-1'", "Adam (P-5) was the father of Jan (P-1), whom the act names [R-4: Probable].")
        self.differs("the heading gives P-1 the life years", "## Jan Mill (P-1), 1850–1912", "## Jan Mill (P-1), 1848–1910")


class TestFirstNames(Case):
    def setUp(self):
        super().setUp()
        self.register()

    def register(self, *more, label="Zofia Karolina Mill", **fields):
        self.people(dict(dict(person_id="P-1", living_status="deceased", preferred_label="Jan Mill"), **fields), dict(person_id="P-7", living_status="living", preferred_label=label), *more)

    def test_first_name_of_a_living_person(self):
        """Q1922"""
        self.each(("His great-granddaughter Zofia, a teacher in Leeds, keeps the photo.", "Zofia told us this.", "Zofia's photo shows the house.", "| Photo | Zofia |\n|---|---|", "**Zofia** keeps the photo.", "ZOFIA keeps it.", "a letter to Zofia", "The photo came from Zofia.", "List od Zofia, z Zofia."),
                  r"^final-report\.md: a first name stands alone that in the register only living people have: P-7 \(line [35]\)\. ")
        self.report("Zofia keeps it.\n")
        text = self.found()[0]
        self.assertNotIn("Zofia", text)
        self.assertEqual(self.check(), ([], []))
        self.each(("A living great-granddaughter keeps the photo.", "His wife Zofia Nowak died in 1870.", "Anna Zofia signed the act.", "She went to St. Zofia Street.", "Zofia, born in 1850, was his aunt.", "Zofia (1850–1910) was his aunt.",
                   "See https://example.org/Zofia for it.", "![The house](photos/Zofia.jpg)", "zofia", "Zofiówka is a village.", "They lived in Zofia.", "Zofia-Maria signed."))
        # The full name has the line about people to review.
        self.report("His great-granddaughter Zofia Mill keeps the photo. Zofia teaches.\n")
        self.assertEqual(self.found(), [])
        self.assertEqual(self.summary()["people_to_review_in_report"], ["P-7 (living)"])

    def test_first_name_that_others_share(self):
        """Q1922"""
        text = "His great-granddaughter Zofia keeps the photo."
        for more in (dict(preferred_label="Zofia Mill"), dict(preferred_label="Anna Zofia Mill"), dict(preferred_label="Anna Mill", names_as_written="Anna Mill; Zofia Mill")):
            with self.subTest(more=more):
                self.register(dict(person_id="P-9", living_status="deceased", **more))
                self.each((text,))
        # Two living people with one first name both need the review.
        self.register(dict(person_id="P-9", living_status="living", preferred_label="Zofia Reed"))
        self.each((text,), r"P-7 \(line 3\), P-9 \(line 3\)")

    def test_first_name_that_is_also_a_word(self):
        """Q1922"""
        for name, quiet, named in (("May", "May 1850 was cold. In May the priest died.", "His granddaughter May keeps it."), ("Will", "Will the archive answer? The Will of Jan names two fields.", "His grandson Will keeps it."),
                                   ("Rose", "Rose and lily stand on the arms.", "His daughter Rose keeps it."), ("Jan", "Born on 12 Jan 1850. Jan 1851 was cold. Jan. 5 is a Sunday.", "His grandson Jan keeps it."), ("Jean-Pierre", "Jean Pierre signed.", "His son Jean-Pierre keeps it."), ("Mark", "Mark the page.", "His nephew Mark keeps it."), ("Victoria", "Victoria, Australia, holds the list.", "His niece Victoria keeps it.")):
            with self.subTest(name=name):
                self.register(label=f"{name} Mill", preferred_label="Piotr Mill")
                self.each((quiet,))
                self.each((named,), "P-7")
        for label in ("Living Mill", "Private", "Dr Mill", "Z. Mill", "?"):
            with self.subTest(label=label):
                self.register(label=label)
                self.report("Living people stay out. Private notes too. Dr Nowak and Z. signed?\n")
                self.assertFalse([text for text in self.found() if "first name" in text])

    def test_first_name_in_an_old_act_or_a_longer_name(self):
        """Q1922"""
        self.each(("The act of 1882 names the godmother Zofia.", "Zofia de Sousa, a widow, held the child.", "Zofia van der Berg signed.", "Kościół św. Zofia stands here.", "The church of saint Zofia burned.", "Церковь св. Zofia.", "The act of 1882 names the witness Zofia.", "Zofia signed the act of 1882."))
        self.each(("The act of 1882 is lost. Zofia keeps the photo.", "In 2019 his granddaughter Zofia found it.", "Zofia de Mill keeps the photo.", "Zofia and de Sousa met.", "The photo of 1905 belongs to his great-granddaughter Zofia.",
                   "Jan was born in 1850, and his great-granddaughter Zofia teaches in Leeds.", "Born in 1850, he is the great-grandfather of Zofia, a teacher in Leeds.", "Zofia keeps the act of 1882."), r"P-7 \(line 3\)")

    def test_first_name_in_a_page(self):
        """Q1922"""
        self.report("<h1>Mill</h1>\n<p>His great-granddaughter <b>Zofia</b> keeps the photo.</p>\n", "report.html")
        found = [text for text in self.found() if "first name" in text]
        self.assertEqual(len(found), 1, found)
        self.assertRegex(found[0], r"^report\.html: .*P-7 \(line 2\)")


class TestSpeed(Case):
    def test_long_lines_stay_fast(self):
        self.people(dict(person_id="P-1", living_status="deceased", preferred_label="Jan Mill"), dict(person_id="P-7", living_status="living", preferred_label="Zofia Mill"))
        self.events(("P-1", "birth", "1850", "", "1850"), ("P-1", "death", "1910", "", "1910"))
        self.ties(dict(relationship_id="R-4"))
        for unit in ("Jan ", "born in ", "- Born: ", "a", "Zofia Nowak ", "P-1 ", "1850–1910 ", "(", "father of ", "Mill in ", "*", "March 1851 "):
            for start, end in (("", ""), ("## Jan (P-1) ", " 1861–1912"), ("Jan was born in ", " [C-1: Proven]."), ("P-1 was the father of ", " P-2 [R-4: Proven]"), ("| Person | Born |\n|---|---|\n| P-1 | ", " |")):
                with self.subTest(unit=unit, start=start):
                    self.report(start + unit * (20000 // len(unit)) + end + "\n")
                    begin = time.process_time()
                    audit.audit_case(self.case)
                    self.assertLess(time.process_time() - begin, 3)


class TestFamilyCopy(Case):
    """A report without the IDs of claims."""
    def setUp(self):
        super().setUp()
        self.family()

    def family(self, *more, status="deceased", days=("1850-03-08", "1910-02-01"), grade="Probable"):
        self.people(dict(person_id="P-1", living_status=status, preferred_label="Jan Mill", birth_estimate="1850" if status == "deceased" else ""),
                    dict(person_id="P-2", living_status="deceased", preferred_label="Ewa Krol"), *more)
        self.write("event-register.csv", *(
            dict(event_id=f"E-{n}", person_ids="P-1", event_type=kind, date_as_written=day, calendar="", date_sorted=day, claim_ids="C-1", status=grade)
            for n, kind, day in ((1, "birth", days[0]), (2, "death", days[1]))))

    def copied(self, text):
        self.report(f"# For Maria\n\n{text}\n")
        errors, warnings = self.check()
        self.assertEqual((errors, warnings), ([], []))
        return self.notes()

    def test_wrong_day_beside_a_full_name(self):
        """Q1930"""
        for text in ("Jan Mill was born on 18 March 1850.", "Jan Mill was born on 18 March 1850 and died in 1912.", "Jan Mill was born on 18 March 1850 and died on 1 February 1910.", "Jan Mill (P-1) was born on 18 March 1850.",
                     "The family kept a mill. Jan Mill was born\non 18 March 1850.", "Jan Mill urodził się 18 marca 1850.", "Jan Mill wurde am 18. März 1850 geboren.", "Jan Mill, born 18 March 1850, kept a mill."):
            with self.subTest(text=text):
                found = self.copied(text)
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], r"^final-report\.md:[34]: the sentence gives 1850-03-18 as the birth of P-1, but E-1 in event-register\.csv has 1850-03-08\. Check which date the record gives")
                self.assertNotIn("Mill", found[0])
        found = self.copied("Jan Mill was born on 18 March 1850 and died on 3 February 1910.")
        self.assertEqual([re.findall("E-[12]", line) for line in found], [["E-1"], ["E-2"]])

    def test_copy_that_fits_or_stays_open(self):
        """Q1930"""
        for text in ("Jan Mill was born on 8 March 1850.", "Jan Mill was born on 8 March 1850 and died on 1 February 1910.", "He was born on 18 March 1850.", "Jan was born on 18 March 1850.", "Jan Mill was born in 1861.",
                     "Jan Mill was born about 18 March 1850.", "Jan Mill was not born on 18 March 1850.", "Jan Mill's son was born on 18 March 1880.", "The wife of Jan Mill died on 18 March 1880.",
                     "Piotr Jan Mill was born on 18 March 1850.", "Jan Mill Jr. was born on 18 March 1880.", "Jan Miller was born on 18 March 1850.", "Jan Mill was baptized on 18 March 1850.",
                     "Jan Mill married on 18 March 1870.", "Jan Mill was born on 20 March 1850.", "The act says Jan Mill was born on 18 March 1850.", "His son Jan Mill was born on 18 March 1880.",
                     "```\nJan Mill was born on 18 March 1850.\n```", "Jan Mill urodził się 8 marca 1850.", "Ewa Krol was born on 18 March 1850.", "Šimon Jan Mill was born on 18 March 1850."):
            with self.subTest(text=text):
                self.assertEqual(self.copied(text), [])
        text = "Jan Mill was born on 18 March 1850."
        for other in ("Jan Mill", "Mill, Jan", "Jan Adam Mill"):
            with self.subTest(other=other):
                self.family(dict(person_id="P-3", living_status="deceased", birth_estimate="1700", preferred_label=other))
                self.assertEqual(self.copied(text), [])
        self.family(grade="Possible")
        self.assertEqual(self.copied(text), [])

    def test_copy_with_a_namesake_or_a_marked_name(self):
        """Q1930"""
        for text in ("Another Jan Mill was born on 3 April 1861.", "A younger Jan Mill was born on 3 April 1911.", "Inny Jan Mill urodził się 3 kwietnia 1861 roku.", "Jan Mill the younger was born on 3 April 1911.", "Ein anderer Jan Mill wurde am 3. April 1861 geboren.",
                     "The passport of Jan Mill, born on 9 March 1852, lies in Vale.", "In the passport Jan Mill was born on 9 March 1852.", "**Jan Mill** was born on 8 March 1850.", "Piotr **Jan Mill** was born on 9 March 1850.", "His son **Jan Mill** was born on 9 March 1880."):
            with self.subTest(text=text):
                self.assertEqual(self.copied(text), [])
        for text in ("**Jan Mill** was born on 9 March 1850.", "*Jan Mill* was born on 9 March 1850.", "**Jan Mill** (P-1) was born on 9 March 1850.", "On the other farm Jan Mill was born on 9 March 1850."):
            with self.subTest(text=text):
                self.assertEqual(len(self.copied(text)), 1)
        self.people(dict(person_id="P-1", living_status="deceased", preferred_label="João Mill", birth_estimate="1850"))
        for text, count in (("João Mill nasceu em 9 de março de 1850.", 1), ("João Mill morreu em 2 de fevereiro de 1911.", 1), ("João Mill nasceu em 8 de março de 1850.", 0), ("Outro João Mill nasceu em 3 de abril de 1861.", 0),
                            ("João Mill casou em 3 de abril de 1871.", 0), ("O filho de João Mill nasceu em 3 de abril de 1880.", 0)):
            with self.subTest(text=text):
                self.assertEqual(len(self.copied(text)), count)

    def test_copy_keeps_the_dates_of_the_living(self):
        """Q1930"""
        self.family(status="living")
        self.events(("P-1", "birth", f"8 March {YEAR - 40}", "", f"{YEAR - 40}-03-08"))
        found = [line for line in self.copied(f"Jan Mill was born on 18 March {YEAR - 40}.") if "birth" in line]
        self.assertEqual(len(found), 1, found)
        self.assertRegex(found[0], "^final-report.md:3: the birth of P-1 in this sentence is not the date of E-1")
        self.assertNotIn(str(YEAR - 40), found[0])

    def test_copy_as_a_page(self):
        """Q1930"""
        self.check()
        self.report("<h1>For Maria</h1>\n<p>Jan Mill was born on 18 March 1850.</p>\n", "report.html")
        self.assertRegex("\n".join(self.notes()), r"(?m)^report\.html:2: the sentence gives 1850-03-18 as the birth of P-1")

    def test_report_with_claims_keeps_its_own_check(self):
        """Q1930"""
        self.assertEqual(self.copied("Jan Mill was born on 18 March 1850. He kept a mill [C-1: Proven]."), [])

    def test_long_copy_stays_fast(self):
        """Q1930"""
        self.check()
        for text in ("Jan Mill was born on 18 March 1850 and " * 3_000, "Jan " * 30_000 + "born 1850", "Jan Mill born " * 9_000 + "1850", "A" * 100_000 + " 1850", "Jan Mill was born on 18 March 1850. " * 3_000):
            with self.subTest(text=text[:40]):
                self.report(text)
                start = time.process_time()
                audit.audit_case(self.case)
                self.assertLess(time.process_time() - start, 15)


class TestPeopleAndCouples(Case):
    def test_old_birth_event_settles_privacy(self):
        """Q1920"""
        def listed(status="unknown", estimate="", grade="Probable", written="2 January 1853", day="1853-01-02", who="P-1", *more):
            self.people(dict(person_id="P-1", living_status=status, birth_estimate=estimate, preferred_label="Ewa Mill"), dict(person_id="P-2", living_status="deceased", preferred_label="Jan Reed"))
            self.events((who, "birth", written, "", day, grade), *more)
            self.report("Ewa Mill kept a farm [C-1: Proven].\n")
            self.check()
            summary = self.summary()
            self.assertEqual(bool(summary["people_to_review_in_report"]), bool(summary["living_names_in_report"]))
            return summary["people_to_review_in_report"]

        for status in ("unknown", ""):
            self.assertEqual(listed(status), [])
        self.assertEqual(listed(grade="Proven"), [])
        self.assertEqual(listed(written="1853", day="1853"), [])
        for change in (dict(grade="Possible"), dict(grade="Disproven"), dict(written="2 January 1930", day="1930-01-02"), dict(status="living"), dict(estimate="1930"), dict(written="after 1853", day="1853"),
                       dict(written="about 1853", day="1853"), dict(written="1853?", day="1853"), dict(written="Jan-53", day="1853-01"), dict(written="2 January 1953"), dict(who="P-1;P-2"), dict(written="", day="1853"),
                       dict(written=str(YEAR - 110), day=str(YEAR - 110))):
            with self.subTest(change=change):
                self.assertEqual(len(listed(**change)), 1)
        # A second birth event leaves it open.
        self.assertEqual(len(listed("unknown", "", "Probable", "2 January 1853", "1853-01-02", "P-1", ("P-1", "birth", "1950", "", "1950", "Possible"))), 1)

    def test_doubt_keeps_a_person_on_the_privacy_list(self):
        """Q1920: a missed living person costs more than one name too many."""
        birth = dict(event_id="E-1", person_ids="P-4", event_type="birth", date_as_written="2 January 1853", date_sorted="1853-01-02", artifact_ids="A-1", status="Probable")
        later = dict(birth, event_id="E-2", event_type="marriage", date_as_written="3 May 1985", date_sorted="1985-05-03")

        def listed(*rows, status="unknown", grade="", text="Ewa Mill kept a farm", other=None, tie="", subject="P-4", merged=False, **fields):
            self.people(dict(person_id="P-4", living_status=status, preferred_label="Ewa Mill", **fields), dict(dict(person_id="P-5", living_status="deceased", preferred_label="Ola Reed"), **other or {}),
                        *([dict(person_id="P-9", living_status="unknown", birth_estimate="1700", preferred_label="Ewa Mill", candidate_status="merged into P-4")] if merged else []))
            self.ties(*([dict(relationship_id="R-1", person_a_id="P-4", person_b_id="P-5", relationship_type=tie)] if tie else []))
            self.write("event-register.csv", *rows)
            self.report("Ewa Mill kept a farm.\n")
            self.check(self.claim, dict(self.claim, claim_id="C-2", claim_text=text, subject_person_ids=subject, status=grade or "Probable"))
            return [item for item in self.summary()["people_to_review_in_report"] if item.startswith("P-4")]

        # A plain old birth takes the person off, also beside other old events.
        old = dict(later, date_as_written="3 May 1875", date_sorted="1875-05-03")
        for rows, more in (((birth,), {}), ((birth,), dict(status="")), ((birth,), dict(status="nieznane")), ((birth, old), {}), ((dict(birth, claim_ids="C-2"),), {}), ((birth, dict(later, person_ids="P-5")), {}),
                           ((dict(birth, date_as_written="1853", date_sorted="1853"),), {}), ((dict(birth, date_as_written="2 stycznia 1853"),), {}), ((dict(birth, date_as_written="1853-01-02"),), {})):
            with self.subTest(rows=rows, more=more):
                self.assertEqual(listed(*rows, **more), [])
        for status in ("alive", "żyje", "живёт", "lebt", "private", "possibly living", "not deceased", "yes"):
            with self.subTest(status=status):
                self.assertEqual(len(listed(birth, status=status)), 1)
        for change in (*(dict(event_type=kind) for kind in ("marriage", "baptism", "birth certificate", "census", "urodzenie", "letter")), dict(status="Disproven"), dict(event_type="birth", status="Disproven"), dict(person_ids="P-4;P-1"), dict(person_ids="p-4"),
                       dict(person_ids="P–4"), dict(date_sorted=""), dict(date_as_written=""), dict(date_as_written="3 May 85", date_sorted=""), dict(event_type="birth", date_as_written="", date_sorted="")):
            with self.subTest(change=change):
                self.assertEqual(len(listed(birth, dict(later, **change))), 1)
        for written in ("2 January 53", "02/01/53", "1853 or 1953", "2 January 1853 or 1953", "maybe 2 January 1853", "maybe 1853", "1853 uncertain", "[1853]", "18[5]3", "1853/1953", "illegible", "not 1853", "2 stycznia 1853 lub 1953"):
            with self.subTest(written=written):
                self.assertEqual(len(listed(dict(birth, date_as_written=written))), 1)
        for grade in ("Disproven", "Contradicted", "Unresolved", "Possible"):
            with self.subTest(grade=grade):
                self.assertEqual(len(listed(dict(birth, claim_ids="C-2"), grade=grade)), 1)
        self.assertEqual(len(listed(dict(birth, claim_ids="C-77"))), 1)
        self.assertEqual(len(listed(birth, text="Ewa Mill was born on 2 January 1953")), 1)
        self.assertEqual(len(listed(birth, notes="Ask before sharing: may be living")), 1)
        self.assertEqual(len(listed(birth, merged=True)), 1)
        # Each of these can hold a sign of life that no list of words covers.
        for fields in (dict(notes="She lives in Leeds"), dict(notes="Mieszka w Leeds"), dict(notes="A miller"), dict(death_estimate="2015"), dict(death_estimate="1910"), dict(candidate_status="candidate"), dict(occupation_or_status="teacher, 1985"),
                       dict(grade="Disproven", text="Ewa Mill was born on 2 January 1853"), dict(grade="Unresolved", text="The child of the 1853 act is our Ewa Mill"), dict(grade="Disproven", text="P-4 is the child of 1853", subject="")):
            with self.subTest(fields=fields):
                self.assertEqual(len(listed(birth, **fields)), 1)
        later = dict(later, event_id="E-5", person_ids="P-5", event_type="birth")
        for tie in ("spouse-of", "sibling-of", "parent-of", "friend"):
            for rows, other in (((), dict(living_status="living")), ((), dict(living_status="unknown")), ((), dict(birth_estimate="1960")), ((later,), {}), ((dict(later, event_type="baptism"),), {})):
                with self.subTest(tie=tie, rows=rows, other=other):
                    self.assertEqual(len(listed(birth, *rows, other=other, tie=tie)), 1)
            for rows, other in (((), {}), ((), dict(birth_estimate="1850")), ((dict(birth, event_id="E-5", person_ids="P-5"),), dict(living_status="unknown"))):
                with self.subTest(tie=tie, rows=rows, other=other):
                    self.assertEqual(listed(birth, *rows, other=other, tie=tie), [])
        self.assertEqual(listed(birth, other=dict(living_status="living")), [])

    def test_calendar_words_in_a_birth_estimate(self):
        """One name for two patterns let only "julian" and "gregorian" pass here."""
        for text in ("1850 (Julian)", "1850 (juliański)", "1850 (gregoriański)", "1850 (юлианский)", "1850 (юліанський)", "1850 (григорианский)", "1850 (julianisch)"):
            with self.subTest(text=text):
                self.assertEqual(audit.latest_birth_year(text), 1850)
                self.assertEqual(audit.possibly_living(dict(living_status="unknown", birth_estimate=text)), "")
        for text in ("1850 (family story)", "1850 or later"):
            self.assertEqual(audit.latest_birth_year(text), 0)
        # The reader of quotations has its own, wider pattern.
        for text in ("5 May 1850 old style", "5 мая 1850 ст. ст.", "5 maja 1850 starego stylu", "5 May 1850 O.S."):
            self.assertTrue(audit.CALENDAR_WORD_RE.search(text), text)

    def test_death_estimate_beside_the_event(self):
        """Q1931"""
        def found(estimate, grade="Probable", written="1 February 1910"):
            self.person(birth_estimate="1850", death_estimate=estimate)
            self.events(("P-1", "death", written, "", "1910-02-01" if written[0] == "1" else "1910", grade))
            return self.found()

        for estimate in ("1915", "1905", "1915-03-01", "died 1915"):
            with self.subTest(estimate=estimate):
                text = found(estimate)
                self.assertEqual(len(text), 1, text)
                self.assertRegex(text[0], r"^P-1: death_estimate gives 19[01]5, but E-1 is an established death event of 1910-02-01\. Correct the estimate")
        for estimate in ("about 1911", "1910", "1911", "", "before 1915", "after 1905", "1905-1915", "około 1911", "до 1915", "nach 1905", "1910-02-01", "unknown"):
            with self.subTest(estimate=estimate):
                self.assertEqual(found(estimate), [])
        self.assertEqual(found("1915", "Possible"), [])
        self.assertEqual(found("1915", written="before 1910"), [])

    def test_two_weddings_of_one_couple(self):
        """Q1932"""
        self.people(*(dict(person_id=f"P-{n}", living_status="deceased", birth_estimate="1850") for n in (1, 2, 4)))

        def found(*rows):
            self.write("event-register.csv", *(
                dict(dict(event_id=f"E-{n}", person_ids="P-1;P-4", event_type="marriage", date_as_written=day, date_sorted=day, claim_ids="C-1", status="Probable"), **more)
                for n, (day, more) in enumerate(rows, 3)))
            errors, warnings = self.check()
            self.assertEqual((errors, warnings), ([], []))
            return self.notes()

        text = found(("1875-05-05", {}), ("1877-05-05", {}))
        self.assertEqual(len(text), 1, text)
        self.assertRegex(text[0], r"^P-1 and P-4: marriage events lie more than a year apart: E-3 \(1875-05-05\), E-4 \(1877-05-05\)\. Review")
        self.assertEqual(len(found(("1875-05-05", {}), ("1877-05-05", dict(person_ids="P-4;P-1", event_type="wedding")))), 1)
        self.assertRegex(found(("1875", {}), ("1877", dict(notes="E-3 is the civil act.")), ("1890", {}))[0], "E-5")
        for rows in ((("1875-05-05", {}), ("1875-05-09", {})), (("1875-12-30", {}), ("1876-01-05", {})), (("1875-05-05", {}), ("1877-05-05", dict(person_ids="P-1;P-2"))),
                     (("1875-05-05", {}), ("1877-05-05", dict(notes="They married again after E-3."))), (("1875-05-05", dict(notes="E-4 is the church act.")), ("1877-05-05", {})),
                     (("1875-05-05", {}), ("1877-05-05", dict(status="Possible"))), (("1875-05-05", {}), ("1877", dict(date_as_written="about 1877"))), (("1875-05-05", {}), ("1877", dict(date_as_written="before 1877"))),
                     (("1875-05-05", {}), ("1877-05-05", {}), ("1876-01-01", dict(event_type="divorce"))), (("1875-05-05", dict(person_ids="P-1")), ("1877-05-05", dict(person_ids="P-1")))):
            with self.subTest(rows=rows):
                self.assertEqual(found(*rows), [])

    def test_wedding_dates_of_the_living_stay_out(self):
        """Q1932"""
        self.people(dict(person_id="P-1", living_status="living", preferred_label="Jan Mill"), dict(person_id="P-4", living_status="deceased", birth_estimate="1950"))
        self.events(("P-1;P-4", "marriage", "5 May 1975", "", "1975-05-05"), ("P-1;P-4", "marriage", "5 May 1979", "", "1979-05-05"))
        self.assertRegex("\n".join(self.notes_of_check()), r"(?m)^P-1 and P-4: marriage events lie more than a year apart: E-1, E-2\. ")

    def notes_of_check(self):
        self.check()
        return self.notes()


class TestNewCaseAndImport(Case):
    def test_first_session_sheet_matches_the_guide(self):
        with tempfile.TemporaryDirectory() as folder:
            case = Path(folder).resolve() / "case"
            audit.main(["--init", "--case-dir", str(case)])
            sheet = (case / "research-state.md").read_text(encoding="utf-8")
        guide = (Path(audit.__file__).resolve().parents[1] / "references/vault-templates.md").read_text(encoding="utf-8").split("# Research State:", 1)[1].split("```", 1)[0]
        comments = re.findall("<!--.*?-->", sheet)
        self.assertEqual(len(comments), 4)
        for comment in comments:
            self.assertIn(comment, guide)

    def test_reason_that_stopped_a_search(self):
        """Q1936"""
        def log(blocked):
            path = self.case / "search.json"
            path.write_text(json.dumps(dict(source="manual", source_or_domain="archive.example.org", query="Mill 1850", captured_at="2026-12-07", blocked=blocked, coverage=dict(complete=False), items=[])), encoding="utf-8")
            result = register_search.register(self.case, path, "Find the birth")
            with (self.case / "search-log.csv").open(encoding="utf-8", newline="") as handle:
                return result, list(csv.DictReader(handle))

        self.check()
        result, rows = log("login needed")
        self.assertEqual((rows[-1]["blocker"], rows[-1]["result_status"]), ("login needed", "blocked"))
        self.assertIn("Blocker: login needed. ", self.run_text()[1])
        again, same = log("login needed")
        self.assertEqual((again["added_search_log"], len(same)), (False, len(rows)))
        # A row of an older import keeps its quotation marks and stays the same search.
        path = self.case / "search-log.csv"
        path.write_text(path.read_text(encoding="utf-8").replace("login needed", '"""login needed"""'), encoding="utf-8")
        again, same = log("login needed")
        self.assertEqual((again["added_search_log"], len(same), same[-1]["blocker"]), (False, len(rows), '"login needed"'))
        self.assertEqual(log(["login", "CAPTCHA"])[1][-1]["blocker"], '["login", "CAPTCHA"]')
        self.assertEqual(log({"reason": "żądanie logowania"})[1][-1]["blocker"], '{"reason": "żądanie logowania"}')
        self.assertEqual(log("żądanie \"logowania\"")[1][-1]["blocker"], 'żądanie "logowania"')
