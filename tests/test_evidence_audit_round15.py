"""Audit fictional registers and reports for the fifteenth review."""
import hashlib
import json
import shlex
import subprocess
import sys
import time
import unittest
from datetime import date

from scripts import evidence_audit as audit
from tests.test_evidence_audit_round14 import Case as BaseCase


class Case(BaseCase):
    def family(self, *more):
        """Register three relatives and a namesake."""
        self.people(dict(person_id="P-1", living_status="deceased", preferred_label="Jan Kowalski"),
                    dict(person_id="P-2", living_status="deceased", preferred_label="Marianna Lis"),
                    dict(person_id="P-3", living_status="deceased", preferred_label="Piotr Kowalski"),
                    dict(person_id="P-4", living_status="deceased", preferred_label="Tomasz Kowalski"), *more)

    def event(self, written, day, calendar="Gregorian", kind="birth", **more):
        self.write("event-register.csv", dict(dict(event_id="E-1", person_ids="P-1", event_type=kind, date_as_written=written, calendar=calendar,
                                                   date_sorted=day, claim_ids="C-1", status="Proven"), **more))


    def listed(self, text, *labels):
        """Return the living people whom the report search finds."""
        self.people(*(dict(person_id=f"P-{n}", living_status="living", preferred_label=label) for n, label in enumerate(labels, 1)))
        self.report(text)
        self.check()
        return [person.split()[0] for person in self.summary()["people_to_review_in_report"]]


class TestDates(Case):
    def differs(self, wrong, right, *texts):
        for text in texts:
            with self.subTest(text=text):
                self.event(text, wrong)
                self.one("^E-1: ")
                self.event(text, right)
                self.quiet()

    def test_december_after_the_day(self):
        """Q1441"""
        self.differs("1879-11-15", "1879-12-15", "15 December 1879", "15 Dec 1879", "15 Dezember 1879", "15th December 1879", "15 dezembro 1879", "15 de dezembro de 1879",
                     "15 of December 1879", "15 grudnia 1879", "15 декабря 1879 г.", "15 грудня 1879")
        self.event("15 d'abril 1879", "1879-04-15")
        self.quiet()

    def test_article_and_more_months(self):
        """Q1445"""
        self.differs("1879-05-15", "1879-03-15", "den 15 mars 1879", "le 15 mars 1879", "am 15. März 1879", "el 15 marzo 1879", "dnia 15 marca 1879", "the 15 March 1879")
        self.differs("1879-11-15", "1879-10-15", "15. října 1879", "15 října 1879")
        self.differs("1879-11-15", "1879-12-15", "15 desember 1879")
        self.differs("1879-08-15", "1879-06-15", "15 lipnja 1879")
        self.differs("1879-03-15", "1879-01-15", "15 siječnja 1879")
        # Listopad is October or November, and an unknown month passes.
        for text, day in (("15 listopada 1879", "1879-10-15"), ("15 listopada 1879", "1879-11-15"), ("den 15 xyzzy 1879", "1879-05-15")):
            with self.subTest(text=text, day=day):
                self.event(text, day)
                self.quiet()

    def test_month_without_a_day(self):
        """Q1447"""
        self.differs("1879-05", "1879-03", "March 1879", "marzec 1879", "w marcu 1879", "март 1879 г.", "березень 1879", "März 1879", "03.1879", "1879-03")
        for text, day, calendar in (("March 1879", "1879", "Gregorian"), ("March 1879", "1879-04", ""), ("about March 1879", "1879-05", "Gregorian"),
                                    ("March or May 1879", "1879-05", "Gregorian"), ("Martinmas 1879", "1879-11", "Gregorian"), ("spring 1879", "1879-05", "Gregorian")):
            with self.subTest(text=text, day=day):
                self.event(text, day, calendar)
                self.quiet()

    def test_julian_day_that_fits_no_shift(self):
        """Q1448: an older test keeps a day within a week of the right one quiet."""
        for written in ("3 March 1879", "3 марта 1879", "3 marca 1879", "03.03.1879"):
            for day in ("1879-03-25", "1879-05-15", "1879-04-15", "1879-02-15"):
                with self.subTest(written=written, day=day):
                    self.event(written, day, "Julian")
                    self.one("^E-1: calendar is Julian.*1879-03-15")
            self.event(written, "1879-03-15", "Julian")
            self.quiet()
        for written, day in (("3/15 March 1879", "1879-03-15"), ("about 3 March 1879", "1879-05-15"), ("3 March 1879", "1879"), ("10 February 1720", "1721-02-21"),
                             ("15 March 1879", "1879-04-02")):
            with self.subTest(written=written, day=day):
                self.event(written, day, "Julian")
                self.quiet()

    def test_birth_without_a_sorted_date(self):
        """Q1443: an older test keeps a row without a calendar quiet."""
        for text in ("15 March 1879", "15 marca 1879", "15 марта 1879", "15.03.1879", "1879-03-15"):
            with self.subTest(text=text):
                self.event(text, "")
                self.assertIn("Copy the date", self.note(r"^E-1 \(1879-03-15\): date_sorted is blank"))
        self.event("15 March 1879", "", kind="death")
        self.note("^E-1 ")
        for text, calendar, kind in (("about 1879", "Gregorian", "birth"), ("1879-1881", "Gregorian", "birth"), ("March 1879", "Gregorian", "birth"),
                                     ("15 March 1879", "Julian", "birth"), ("15 March 1879", "", "birth"), ("15 March 1879", "Gregorian", "census"),
                                     ("31 February 1879", "Gregorian", "birth"), ("05/03/1879", "Gregorian", "birth")):
            with self.subTest(text=text, calendar=calendar, kind=kind):
                self.event(text, "", calendar, kind)
                self.silent()

    def test_birth_after_its_records(self):
        """Q1430"""
        def dated(*days):
            for artifact, day in zip(self.artifacts, days):
                artifact["record_date"] = day

        dated("1879-03-15", "1879-03-15")
        self.event("15 March 1889", "1889-03-15")
        text = self.one("^E-1: birth of 1889-03-15 rests only on records from before it")
        self.assertIn("A-1 (1879-03-15)", text)
        self.event("15 March 1889", "1889-03-15", kind="baptism")
        self.one("^E-1: baptism")
        for days, written, day, kind in ((("1879-03-15", "1905"), "15 March 1889", "1889-03-15", "birth"), (("1879-03-15", ""), "15 March 1889", "1889-03-15", "birth"),
                                         (("1879-03-15", "about 1890"), "15 March 1889", "1889-03-15", "birth"), (("1889", "1889"), "15 March 1889", "1889-03-15", "birth"),
                                         (("1889-03-03", "1889-03-03"), "15 March 1889", "1889-03-15", "birth"), (("1879", "1879"), "before 1889", "1889", "birth"),
                                         (("1879", "1879"), "15 March 1889", "1889-03-15", "census")):
            with self.subTest(days=days, written=written, kind=kind):
                dated(*days)
                self.event(written, day, kind=kind)
                self.quiet()


class TestProof(Case):
    def test_claim_that_rests_on_records_about_others(self):
        """Q1429"""
        self.family()
        self.artifacts[0]["person_ids"] = "P-4"
        claim = dict(self.claim, artifact_ids="A-1", status="Probable", subject_person_ids="P-1; P-2", claim_text="A wedding in 1875", rationale="One act.")
        self.one(r"^C-1: status 'Probable' rests only on records about other people: A-1 \(about P-4\)", claim)
        for change in (dict(rationale="A-1 counts, because P-1 stands there as the godfather."), dict(status="Possible"), dict(status="Disproven"), dict(subject_person_ids=""),
                       dict(claim_text="Jan Kowalski was a brother of Tomasz Kowalski")):
            with self.subTest(change=change):
                self.assertEqual([w for w in self.check(dict(claim, **change))[1] if "other people" in w], [])
        for people in ("P-4; P-2", "", "P-99"):
            with self.subTest(people=people):
                self.artifacts[0]["person_ids"] = people
                self.assertEqual([w for w in self.check(claim)[1] if "other people" in w], [])
        # A link between the two people makes the record one of the family.
        self.artifacts[0]["person_ids"] = "P-4"
        self.ties(dict(person_a_id="P-1", person_b_id="P-4", claim_ids="C-1", supporting_artifact_ids="A-1", status="Possible"))
        self.assertEqual([w for w in self.check(claim)[1] if "other people" in w], [])

    def test_event_conflict_goes_to_the_notes(self):
        """Q1440"""
        self.write("event-register.csv", dict(event_id="E-1", person_ids="P-1", event_type="birth", claim_ids="C-1", status="Probable"))
        claim = dict(self.claim, status="Probable", contradicting_artifact_ids="A-3")
        warnings = self.check(claim)[1]
        self.assertEqual(len([w for w in warnings if w.startswith("E-1: explain contrary evidence in notes")]), 1, warnings)
        warnings = self.check(dict(claim, rationale=""))[1]
        self.assertEqual(len([w for w in warnings if w.startswith("C-1: explain contrary evidence in rationale")]), 1, warnings)

    def test_conflict_that_the_text_settles(self):
        """Q927"""
        def claim(text):
            return dict(self.claim, contradicting_artifact_ids="A-3", rationale=text)

        for text in ("The earlier unresolved conflict with A-3 is settled: the 1902 will names her.", "A-3 errs, because the clerk guessed. No conflict remains unresolved.",
                     "A-3 errs, because the clerk guessed the age.", "A-3 myli się, ponieważ pisarz zgadywał. Nierozstrzygnięty konflikt jest już wyjaśniony.",
                     "A-3 ошибается, потому что писарь угадал. Неразрешенный вопрос решен."):
            with self.subTest(text=text):
                self.quiet(claim(text))
        for text in ("A-3 contradicts this; conflict unresolved", "A-3 errs. The conflict stays unresolved until it is settled.", "A-3: конфликт не разрешён.",
                     "A-3: konflikt nierozstrzygnięty.", "A-3: Der Widerspruch ist ungeklärt."):
            with self.subTest(text=text):
                self.one("^C-1: .*The text in rationale calls the conflict open", claim(text))
        self.assertNotIn("calls the conflict open", self.one("^C-1: .*Name A-3 there", claim("Both name the child.")))


class TestPeople(Case):
    def test_claim_that_names_another_person(self):
        """Q1428"""
        self.family()
        born = dict(self.claim, claim_text="Piotr Kowalski was born on 15 March 1879", subject_person_ids="P-4")
        self.one("^C-1: claim_text names P-3, but subject_person_ids holds P-4", born)
        self.one("^C-1: claim_text names P-3", dict(born, claim_text="Kowalski, Piotr, born 1879"))
        for text, subjects in (("Piotr Kowalski was born on 15 March 1879", "P-3"), ("Piotr Kowalski was born in 1879", "P-3; P-4"), ("Piotr Kowalski and Tomasz Kowalski left", "P-4"),
                               ("Piotr Kowalski is the father of the child", "P-4"), ("Piotr was born in 1879", "P-4"), ("The act of 1879 names Piotr Kowalski", "P-4"),
                               ("Ojciec Piotr Kowalski był młynarzem", "P-4"), ("Пётр родился в 1879", "P-4"), ("Die Taufe von 1879", "P-4"), ("Петро народився 1879", "P-4"), ("", "P-4")):
            with self.subTest(text=text, subjects=subjects):
                self.quiet(dict(born, claim_text=text, subject_person_ids=subjects))
        # Two people share the name.
        self.family(dict(person_id="P-5", living_status="deceased", preferred_label="Piotr Kowalski"))
        self.quiet(born)

    def test_rejected_person_in_a_claim(self):
        """Q1431: an older test lets an excluded namesake have facts of his own."""
        self.family(dict(person_id="P-6", living_status="deceased", preferred_label="Jan Kowalski", candidate_status="rejected: other parents"))
        self.artifacts[0]["person_ids"] = "P-1; P-2"
        wedding = dict(self.claim, artifact_ids="A-1", status="Probable", subject_person_ids="P-6; P-2", claim_text="Wedding in 1875")
        self.one(r"^C-1: names P-6 \(excluded\)", wedding)
        self.one(r"^C-1: names P-6 \(excluded\)", dict(wedding, subject_person_ids="P-6"))
        for change in (dict(status="Disproven"), dict(status="Possible"), dict(claim_type="identity"), dict(claim_text="P-6 is not the husband of P-2"), dict(subject_person_ids="P-1; P-2")):
            with self.subTest(change=change):
                self.assertEqual([w for w in self.check(dict(wedding, **change))[1] if "excluded" in w], [])
        self.write("event-register.csv", dict(event_id="E-1", person_ids="P-6; P-2", event_type="marriage", artifact_ids="A-1", status="Probable"))
        self.one(r"^E-1: names P-6 \(excluded\)", dict(wedding, subject_person_ids="P-1; P-2"))

    def test_living_person_without_a_name(self):
        """Q1433"""
        for name in ("", "Ewa", "[Living]"):
            with self.subTest(name=name):
                self.people(dict(person_id="P-1", living_status="living", preferred_label=name))
                self.note("^P-1: living, but without a full name")
        for person in (dict(living_status="living", preferred_label="Ewa Lis"), dict(living_status="living", names_as_written="Ева Лис"), dict(living_status="living", normalized_name_variants="Єва Лис"),
                       dict(living_status="deceased"), dict(living_status="unknown"), dict(living_status="living", preferred_label="Lis, Ewa")):
            with self.subTest(person=person):
                self.people(dict(person_id="P-1", **person))
                self.silent()

    def test_recent_death_without_a_record(self):
        """Q1434"""
        recent, old = str(date.today().year - 60), str(date.today().year - 150)

        def person(born, **more):
            self.people(dict(dict(person_id="P-1", living_status="deceased", birth_estimate=born), **more))

        person(recent)
        self.note(rf"^P-1 \(born {recent}\): living_status is deceased")
        person(recent, death_estimate="unknown")
        self.note("^P-1 ")
        for born, more in ((old, {}), ("", {}), (recent, dict(death_estimate=str(int(recent) + 40))), (recent, dict(living_status="living")), (f"before {recent}", {}), (f"до {recent}", {}),
                           (f"przed {recent}", {}), (f"vor {recent}", {})):
            with self.subTest(born=born, more=more):
                person(born, **dict(dict(preferred_label="Ewa Lis"), **more))
                self.silent()
        person(recent)
        for kind in ("death", "burial", "zgon", "Beerdigung", "смерть", "похорон"):
            with self.subTest(kind=kind):
                self.write("event-register.csv", dict(event_id="E-1", person_ids="P-1", event_type=kind, claim_ids="C-1", status="Proven"))
                self.check()
                self.assertEqual([n for n in self.notes() if "living_status is deceased" in n], [])

    def test_person_entered_twice(self):
        """Q1432"""
        def pair(**second):
            first = dict(person_id="P-1", living_status="deceased", preferred_label="Piotr Kowalski", birth_estimate="1879", death_estimate="1941")
            self.people(first, dict(dict(first, person_id="P-2"), **second))

        for change in ({}, dict(preferred_label="PIOTR KOWALSKI"), dict(death_estimate="")):
            with self.subTest(change=change):
                pair(**change)
                self.note("^person-register.csv: P-1, P-2: these rows give the same name and birth")
        for change in (dict(birth_estimate="1880"), dict(death_estimate="1950"), dict(birth_estimate=""), dict(preferred_label="Piotr Kowal"), dict(candidate_status="merged into P-1"),
                       dict(candidate_status="rejected: other parents"), dict(notes="Another man than P-1.")):
            with self.subTest(change=change):
                pair(**change)
                self.silent()

    def test_maiden_name_in_a_report(self):
        """Q1435: a name that another person bears belongs to that person."""
        for label, text in (("Anna Mill née Reed", "Anna Reed"), ("Anna Schmidt geb. Weber", "Anna Weber"), ("Ewa Nowicka z domu Lisak", "Ewa Lisak"), ("Mill née Reed, Anna", "Reed, Anna"),
                            ("Анна Мельник (урожд. Лисова)", "Анна Лисова"), ("Anna Mill née Reed", "Anna Mill")):
            with self.subTest(label=label, text=text):
                self.assertEqual(self.listed(f"Interview with {text}.", label), ["P-1"])
        for label, text in (("Anna Mill née Reed", "Jan Reed"), ("Anna Mill née Reed", "Anna Reedman"), ("Anna Mill", "Anna Reed"), ("Anna Mill née", "Anna")):
            with self.subTest(label=label, text=text):
                self.assertEqual(self.listed(f"Interview with {text}.", label), [])
        self.assertEqual(self.listed("Anna Reed", "Anna Mill née Reed", "Anna Reed"), ["P-2"])


class TestReport(Case):
    def fails(self, text, pattern="C-1 is '.*in report"):
        self.report(text)
        errors = self.check()[0]
        self.assertEqual(len(errors), 1, (text, errors))
        self.assertRegex(errors[0], pattern)

    def passes(self, *texts):
        for text in texts:
            with self.subTest(text=text):
                self.report(text)
                self.quiet()

    def setUp(self):
        super().setUp()
        self.claim.update(status="Probable", subject_person_ids="P-1")

    def test_list_line_that_ends_with_its_id(self):
        """Q1450"""
        for end in ("(C-1)", "[C-1]", "(C-1).", "[[C-1]]", "[C-1](claims/C-1.md)", "**(C-1)**"):
            with self.subTest(end=end):
                self.fails(f"## Proven\n\n- Jan married Marianna in 1875 {end}\n")
                self.passes(f"## Probable\n\n- Jan married Marianna in 1875 {end}\n")
        self.passes("## Proven\n\n- Jan married, see C-1\n", "## Proven\n\n- Jan married (see C-1)\n", "## Proven\n\n- This contradicts the older reading (C-1)\n", "## Proven\n\nJan married (C-1)\n",
                    "## Old grades\n\n### Proven\n\n- Jan married (C-1)\n", "```\n## Proven\n- Jan married (C-1)\n```\n", "## Proven\n\n- Jan married; now Probable (C-1)\n")

    def test_grade_word_in_passing(self):
        """Q1423"""
        for line in ("the witnesses are unresolved.", "Jan married Marianna; the second record is unresolved.", "a possible godfather", "świadkowie are unresolved", "Zeugen remain unresolved"):
            with self.subTest(line=line):
                self.fails(f"## Proven\n\n- C-1: {line}\n")
        self.passes(*(f"## Proven\n\n- C-1: {line}\n" for line in ("now Probable", "was possible", "Probable", "Jan married (probable)", "Jan married → probable", "Jan married, **probable**",
                                                                  "teraz probable", "теперь probable", "jetzt probable")))

    def test_translated_status_with_the_english_grade(self):
        """Q1043"""
        table = "| Claim ID | Claim | Status |\n|---|---|---|\n| C-1 | x | {} |\n"
        for word in ("Prawdopodobne (Probable)", "Вероятно (Probable)", "Ймовірно (probable)", "Wahrscheinlich (Probable)", "**Prawdopodobne** (Probable)"):
            self.passes(f"### C-1\n\n**Status:** {word}\n", table.format(word))
        for text in ("### C-1\n\n**Status:** {}\n", table):
            self.fails(text.format("Prawdopodobne"), "Proven, Probable, Possible, Unresolved and Disproven")
            self.fails(text.format("Udowodnione (Proven)"))
            self.fails(text.format("Prawdopodobne (akt 5)"), "Proven, Probable, Possible, Unresolved and Disproven")

    def chronology(self, day="1879-03-15", person="P-1", what="Birth, Probable (C-1)", written="15 March 1879"):
        self.report("## Chronology\n\n| Date (as written + calendar) | Normalized Date | Event and status | Place | Person ID | Artifacts |\n|---|---|---|---|---|---|\n"
                    f"| {written} | {day} | {what} | Vale | {person} | A-1 |\n")

    def test_dates_in_the_chronology(self):
        """Q1424"""
        self.family()
        self.event("15 March 1879", "1879-03-15", status="Probable")
        self.chronology("1897-03-15")
        self.one(r"^final-report\.md:5: the row for C-1 gives 1897-03-15, but E-1 in event-register\.csv has 1879-03-15")
        self.chronology("1879-04", what="Urodzenie, Probable (C-1)")
        self.one(r"^final-report\.md:5: ")
        for change in ({}, dict(day="1879"), dict(day="1879-03"), dict(day="15 March 1897"), dict(day=""), dict(day="1897", written="about 1897"), dict(day="1897", what="Census, Probable (C-1)"),
                       dict(day="1897", what="Birth registration, Probable (C-1)"), dict(day="1897", what="Birth of a son, Probable (C-1)"), dict(day="1897", what="Birth"),
                       dict(day="1897", person="Jan"), dict(day="1897", what="Смерть, Probable (C-1)"), dict(day="1897", what="Heirat, Probable (C-1)"), dict(day="1897", what="Хрещення, Probable (C-1)")):
            with self.subTest(change=change):
                self.chronology(**change)
                self.quiet()
        self.event("15 March 1879", "1879-03-15", status="Probable", event_type="marriage")
        self.chronology("1897-03-15", what="Marriage, Probable (C-1)")
        self.one("the row for C-1 gives 1897-03-15")
        self.chronology("1897-03-15", what="Marriage of a son, Probable (C-1)")
        self.quiet()
        # Two events can stand behind one claim.
        self.write("event-register.csv", *(dict(event_id=f"E-{n}", person_ids="P-1", event_type="birth", date_sorted=day, claim_ids="C-1", status="Probable")
                                           for n, day in enumerate(("1879-03-15", "1879-03-16"), 1)))
        self.chronology("1897")
        self.assertEqual([w for w in self.check()[1] if w.startswith("final-report")], [])

    def test_person_in_the_chronology(self):
        """Q1426"""
        self.family()
        self.event("15 March 1879", "1879-03-15", status="Probable")
        self.claim["claim_text"] = "Jan Kowalski was born in 1879"
        self.chronology(person="P-4")
        self.one(r"^final-report\.md:5: this row names P-4, but C-1 is about P-1")
        # A wrong person and a wrong date in one row give one message.
        self.chronology("1897", "P-4")
        self.one("this row names P-4")
        for change in (dict(person="P-1"), dict(person="P-4; P-1"), dict(person="Tomasz"), dict(person=""), dict(person="P-4", what="Birth of a brother (C-1)"),
                       dict(person="P-4", what="Narodziny brata (C-1)"), dict(person="P-4", what="Рождение сына (C-1)"), dict(person="P-4", what="Народження сина (C-1)"),
                       dict(person="P-4", what="Geburt der Tochter (C-1)"), dict(person="P-4", what="Birth")):
            with self.subTest(change=change):
                self.chronology(**change)
                self.quiet()
        self.chronology(person="P-4")
        self.quiet(dict(self.claim, claim_text="Jan Kowalski was born before Tomasz Kowalski"))
        self.quiet(dict(self.claim, subject_person_ids=""))

    def test_artifacts_beside_a_claim(self):
        """Q1425"""
        def matrix(support="A-1, A-2", against="none", why="two acts"):
            self.report("| Claim ID | Claim | Status | Supporting Artifacts / Groups | Contradictions | Rationale |\n|---|---|---|---|---|---|\n"
                        f"| C-1 | x | Probable | {support} | {against} | {why} |\n")

        self.artifacts.append(dict(self.artifacts[2], artifact_id="A-4"))
        claim = dict(self.claim, contradicting_artifact_ids="A-3", rationale="A-3 errs, because the clerk guessed.")
        for change in (dict(support="A-4"), dict(support="A-1; A-4"), dict(against="A-4"), dict(support="A-4", against="A-4")):
            with self.subTest(change=change):
                matrix(**change)
                self.one(r"^final-report\.md:3: C-1 stands beside A-4, but its register row does not cite it", claim)
        for change in ({}, dict(against="A-3"), dict(support="A-3"), dict(support="A-1 / Chain X"), dict(why="A-4 is about a namesake"), dict(against="not A-4"), dict(against="nie A-4"),
                       dict(against="не A-4"), dict(against="nicht A-4"), dict(against="without A-4"), dict(support="")):
            with self.subTest(change=change):
                matrix(**change)
                self.quiet(claim)
        matrix("A-4")
        self.quiet(dict(claim, rationale="A-3 errs, because the clerk guessed. A-4 is a second copy of A-1."))
        self.ties(dict(claim_ids="C-1", supporting_artifact_ids="A-1", status="Probable"))
        lines = "### R-1: P-1 parent-of P-2\n\n**Status:** Probable\n\n**Supporting independent chains:** X ({})\n"
        self.report(lines.format("A-1; A-2"))
        self.quiet(claim)
        self.report(lines.format("A-4"))
        self.one(r"^final-report\.md:5: R-1 stands beside A-4", claim)
        self.report(lines.format("A-1") + "\n**Contradictions:** A-4 names another man.\n")
        self.quiet(claim)
        chain = lines.format("A-4")
        for hidden in ("```\n" + chain + "```\n", "````markdown\n" + chain + "```\n" + chain + "````\n", "<!--\n" + chain + "-->\n",
                       lines.format("[A-1](https://archive.example.org/A-4)"), lines.format("[A-1](sources/A-4.jpg)"), "# Change history\n\n#" + chain):
            with self.subTest(hidden=hidden):
                self.report(hidden)
                self.quiet(claim)
        for shown in ("<!-- draft\n" + chain, "<!--\nx\n-->\n" + chain, "# Family history\n\n#" + chain,
                      "### C-1\n\n**Supporting independent chains:**\n\n- X (A-1)\n\n- Z (A-4)\n"):
            with self.subTest(shown=shown):
                self.report(shown)
                self.one("stands beside A-4", claim)

    def test_empty_template_parts(self):
        """Q867"""
        self.report("## Input\n\n| Material | Checksum | Limits |\n|---|---|---|\n| | | |\n\n**Contradictions:**\n\n**Conclusion:** One act.\n\n- **Question:**\n- **Period:** 1879\n\n## Next\n\n**Notes**:\n")
        self.note(r"^final-report\.md: 4 empty template parts: line 5, line 7, line 11, line 16\.")
        for text in ("**Contradictions:**\n\n- A-3 gives another year\n", "**Contradictions:**\nnone\n", "**Contradictions:** none\n", "**Sprzeczności:**\n\n1. akt 5\n", "**Противоречия:**\n\nнет\n",
                     "**Widersprüche:**\n\n| a | b |\n|---|---|\n| 1 | 2 |\n", "| | |\n|---|---|\n| a | b |\n", "| a | |\n|---|---|\n| | b |\n", "```\n| | | |\n**Contradictions:**\n```\n",
                     "**Протиріччя:**\n\n> немає\n", "**Jan Kowalski**\n", "## A\n\n**Photos:**\n\n### Photo\n\nx\n", "**Records:**\n\n**Act 5:** birth\n"):
            with self.subTest(text=text):
                self.report(text)
                self.silent()


class TestFiles(Case):
    def test_complete_commands(self):
        """Q1439"""
        self.write("artifact-region.csv", dict(region_id="X-1", artifact_id="A-1", image_path="sources/s.jpg", box="0,0,1,1", locator="f. 3"))
        (self.case / "sources/s.jpg").write_bytes(b"scan")
        (self.case / "sources/mill").mkdir()
        (self.case / "sources/mill/7.jpg").write_bytes(b"scan")
        (self.case / "crops").mkdir()
        (self.case / "crops/X-1.json").write_text(json.dumps(dict(
            artifact_id="A-1", image_path="sources/s.jpg", box=[0, 0, 1, 1], rotation=0, locator="f. 3", crop_pixels=[0, 0, 1, 1],
            image_sha256=hashlib.sha256(b"scan").hexdigest())), encoding="utf-8")
        text = " ".join(self.check()[1])
        self.assertIn(f"--case-dir {shlex.quote(str(self.case))} --region X-1 --replace to cut it again", text)
        row = dict(timestamp="2026-05-01T00:00:00+00:00", unit="Mill", image="7", status="blocked", note="n", next="n")
        (self.case / "scan-log.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
        out = self.run_text()[1]
        commands = ["python3 " + part.split(" to ")[0] for part in out.split("python3 ") if part.partition(" --")[0].strip("'").endswith("scan_log.py")]
        self.assertEqual(len(commands), 2, out)
        for command in commands:
            words = [("Mill" if word == "UNIT" else word) for word in shlex.split(command.splitlines()[0])]
            done = subprocess.run([sys.executable, *words[1:]], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, (words, done.stderr))

    def test_command_quotes_each_value(self):
        for value in ("--x$(touch y)", "--x;y", "a b", "`y`", "--x\ny"):
            command = audit.tool_command("evidence_crop.py", self.case, "--region", value)
            self.assertEqual(shlex.split(command)[-2:], ["--region", value])
            self.assertIn(shlex.quote(value), command)

    def test_crop_without_its_note(self):
        """Q1469"""
        self.write("artifact-region.csv", dict(region_id="X-1", artifact_id="A-1", image_path="sources/s.jpg", box="0,0,1,1", locator="f. 3"))
        (self.case / "sources/s.jpg").write_bytes(b"scan")
        self.quiet()
        (self.case / "crops").mkdir()
        self.quiet()
        (self.case / "crops/X-1.png").write_bytes(b"x")
        text = self.one(r"^X-1: crops/X-1\.png has no source note crops/X-1\.json")
        self.assertIn("--region X-1 --replace", text)
        (self.case / "crops/X-1-page.jpg").write_bytes(b"x")
        self.one(r"^X-1: crops/X-1\.png and crops/X-1-page\.jpg have no source note")

    def test_hashes_without_a_file(self):
        """Q855"""
        digest = hashlib.sha256(b"scan").hexdigest()
        self.artifacts[0].update(source_url_or_path="https://ex.org/1.jpg", sha256=digest)
        self.artifacts[1].update(source_url_or_path="/old/place/2.jpg", sha256=hashlib.sha256(b"other").hexdigest())
        self.artifacts[2].update(source_url_or_path="https://ex.org/3.jpg")
        self.quiet()
        code, out = self.run_text("--strict")
        self.assertEqual(code, 0)
        self.assertIn("did not compare: 2 (A-1, A-2)", out)
        self.assertEqual(self.summary()["hashes_not_compared"], ["A-1", "A-2"])
        for artifact, content in zip(self.artifacts, (b"scan", b"other")):
            artifact.update(source_url_or_path=f"sources/{artifact['artifact_id']}.jpg")
            (self.case / artifact["source_url_or_path"]).write_bytes(content)
        self.check()
        self.assertEqual(self.summary()["hashes_not_compared"], [])
        self.assertNotIn("did not compare", self.run_text()[1])

    def test_one_grade_in_two_spellings(self):
        """Q1442"""
        self.ties(dict(status="Probable"), dict(status="probable"))
        self.check(dict(self.claim, status="Probable"), dict(self.claim, claim_id="C-2", status="probable"), dict(self.claim, claim_id="C-3", status=""), dict(self.claim, claim_id="C-4", status="lead"))
        summary = self.summary()
        self.assertEqual(summary["claims_by_status"], {"Probable": 2, "(blank)": 1, "lead": 1})
        self.assertEqual(summary["relationships_by_status"], {"Probable": 2})
        self.assertIn("Probable=2", self.run_text()[1])

    def separated(self, name, mark):
        self.people(*(dict(person_id=f"P-{n}", living_status="deceased") for n in range(1, 6)))
        self.check()
        path = self.case / name
        # The fixtures join IDs with a semicolon, which a spreadsheet would put in quotes.
        text = path.read_text(encoding="utf-8").replace("A-1;A-2", '"A-1;A-2"' if mark == ";" else "A-1;A-2").replace(",", mark)
        path.write_text(text, encoding="utf-8")
        result = audit.audit_case(self.case)
        self.assertEqual(len(result["errors"]), 1, result["errors"])
        self.assertRegex(result["errors"][0], rf"^{name}: the columns are separated by {'semicolons' if mark == ';' else 'tabs'}\. Save the file as CSV with commas\.")
        self.assertEqual((result["warnings"], result["summary"]["notes"]), ([], []))

    def test_semicolons_in_a_claims_register(self):
        """Q1436"""
        for mark in ";\t":
            for name in ("claims-register.csv", "artifact-register.csv"):
                with self.subTest(name=name, mark=mark):
                    self.separated(name, mark)

    def test_semicolons_in_a_person_register(self):
        """Q541"""
        self.separated("person-register.csv", ";")
        self.separated("person-register.csv", "\t")
        # A column that is truly missing keeps its message.
        (self.case / "person-register.csv").write_text("person_id,preferred_label\nP-1,Jan\n", encoding="utf-8")
        self.assertRegex(" ".join(audit.audit_case(self.case)["errors"] + self.notes()), "missing|column")

    def test_second_scan_log(self):
        """Q1466"""
        self.check()
        (self.case / "scan-log.jsonl").write_text("", encoding="utf-8")
        (self.case / "search-notes.jsonl").write_text("", encoding="utf-8")
        self.silent()
        for name in ("scan-log 2.jsonl", "scan-log (conflicted copy).jsonl", "scan-log (a@example.org).jsonl"):
            (self.case / name).write_text("", encoding="utf-8")
        text = self.note(r"^Other scan logs beside scan-log\.jsonl: .*Images logged there do not count here")
        self.assertIn("scan-log 2.jsonl", text)
        self.assertIn("scan-log (conflicted copy).jsonl", text)
        self.assertNotIn("example.org", text)
        (self.case / "claims-register (1).csv").write_text("x\n", encoding="utf-8")
        self.quiet()
        self.assertEqual(len(self.notes()), 2)


class TestSpeed(Case):
    def test_long_texts_stay_fast(self):
        words = "a" * 100000, "No conflict " * 8000 + "unresolved", "unresolved " * 8000, "**" * 30000, "| " * 30000, "(" * 60000, "Prawdopodobne (" * 6000, "**a:" * 20000, "- " * 30000, "mar " * 20000
        self.people(dict(person_id="P-1", living_status="living", preferred_label="Anna Mill née " + "Reed " * 5000))
        start = time.process_time()
        for text in words:
            audit.left_open(text)
            audit.full_dates(text)
            audit.month_only(text)
            audit.english_grade(text)
            for pattern in (audit.OWN_GRADE_RE, audit.LAST_ID_RE, audit.LAST_LINK_RE, audit.LAST_WORD_RE, audit.KIN_WORD_RE, audit.CONTRARY_RE):
                pattern.search(text[-400:] if pattern in (audit.LAST_ID_RE, audit.LAST_LINK_RE, audit.LAST_WORD_RE) else text)
            self.report(f"## Proven\n\n- {text}\n{text}\n| Claim ID | Artifacts |\n|---|---|\n| C-1 | {text} |\n")
            self.check(dict(self.claim, claim_text=text, rationale=text, subject_person_ids="P-1"))
        self.assertLess(time.process_time() - start, 60)


if __name__ == "__main__":
    unittest.main()
