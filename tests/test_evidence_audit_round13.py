"""Audit fictional registers and reports for the thirteenth review."""
import hashlib
import time
from datetime import date, timedelta

from scripts import evidence_audit as audit
from tests.test_evidence_audit_round12 import Case as BaseCase


class Case(BaseCase):
    def person(self, **fields):
        self.people(dict(dict(person_id="P-1", living_status="deceased"), **fields), dict(person_id="P-2", living_status="deceased"))

    def note(self, pattern):
        """Return the only note of a case without errors or warnings."""
        self.quiet()
        notes = self.notes()
        self.assertEqual(len(notes), 1, notes)
        self.assertRegex(notes[0], pattern)
        return notes[0]

    def silent(self, *claims):
        self.quiet(*claims)
        self.assertEqual(self.notes(), [])


class TestDates(Case):
    def test_rites_in_other_languages(self):
        """Q1249"""
        words = dict.fromkeys(("chrzest", "крещение", "Крещён", "хрещення", "Taufe", "bautismo", "baptized", "christened"), "baptism")
        words |= dict.fromkeys(("pogrzeb", "buried", "похороны", "поховання", "Begräbnis"), "burial")
        words |= dict.fromkeys(("ślub", "брак", "шлюб", "Heirat", "Eheschließung", "matrimonio", "married"), "marriage")
        for word, use in words.items():
            with self.subTest(word=word):
                self.events(("P-1", "birth", "1880", "", "1880"), ("P-1", word, "1870", "", "1870"))
                text = self.note(rf"^E-2: event_type .* keeps this event out of the date checks. Write {use}\.")
                self.assertIn(word, text)
        for word in ("baptism", "burial", "marriage"):
            self.events(("P-1", word, "1870", "", "1870"))
            self.silent()
        # Even in English, a baptism of several people stays out of the date checks.
        self.events(("P-1;P-2", "chrzest", "1870", "", "1870"))
        self.silent()
        self.events(("P-1;P-2", "Heirat", "1870", "", "1870"))
        self.note("Write marriage")
        for word in ("godparent", "świadek", "brak danych", "crossing", "Umzug", "переезд", "свідок", "confirmation", "betrothal"):
            with self.subTest(word=word):
                self.events(("P-1", word, "1870", "", "1870"))
                self.silent()
        self.events(*[("P-1", "chrzest", "1870", "", "1870")] * 9, ("P-1", "ślub", "1890", "", "1890"))
        self.quiet()
        notes = self.notes()
        self.assertEqual(len(notes), 2)
        self.assertRegex(notes[0], "^E-1, E-2, E-3, E-4, E-5 and 4 more: .*these events")

    def test_death_estimate_before_birth_estimate(self):
        """Q1241"""
        for born, died in (("1880", "1850"), ("3 March 1880", "1 May 1850"), ("im Jahre 1880", "1850"), ("1880 г.", "1850 г."), ("1880-1885", "1850"),
                           ("c. 1880", "1850")):
            with self.subTest(born=born, died=died):
                self.person(birth_estimate=born, death_estimate=died)
                self.one("^P-1: death_estimate gives 1850, which comes before 1880 in birth_estimate")
        for born, died in (("before 1880", "1875"), ("1880", "after 1850"), ("przed 1880", "1875"), ("до 1880", "1875"), ("1880", "1880"), ("about 1880", "1879"),
                           ("1870-1880", "1875"), ("1880", "1950"), ("", "1850"), ("1880", ""), ("1850s", "1849"), ("1880", "1850-1890"), ("5640", "1910"),
                           ("1880", "1297 AH"), ("hacia 1880", "1878"), ("1880", "1850?"), ("vor 1880", "1875"), ("1880", "1870-90"), ("<1880", "1875"),
                           ("do 1880", "1875"), ("bis 1880", "1875"), ("ранее 1880", "1875"), ("не позднее 1880", "1875")):
            with self.subTest(born=born, died=died):
                self.person(birth_estimate=born, death_estimate=died)
                self.silent()

    def test_event_after_today(self):
        """Q1243"""
        self.events(("P-1", "birth", "1997", "", "1997"), ("P-1", "death", "2089", "", "2089"))
        self.one("^E-2: date_sorted 2089 lies after today")
        self.events(("P-1", "birth", "1897", "", "1897"), ("P-1", "death", "2089", "", "2089"))
        self.one("^E-2: date_sorted 2089 lies after today")
        today = date.today()
        for day in (today.isoformat(), today.isoformat()[:7], today.isoformat()[:4], "1997"):
            with self.subTest(day=day):
                self.events(("P-1", "census", day, "", day))
                self.silent()
        later = (today + timedelta(days=3)).isoformat()
        self.events(("P-1", "census", later, "", later))
        self.one(f"^E-1: date_sorted {later}")

    def test_more_julian_labels(self):
        """Q1250"""
        for label in ("wg kalendarza juliańskiego", "styl juliański", "nach dem julianischen Kalender", "ст. стиль", "в старом стиле", "jul.",
                      "im julianischen Kalender", "estilo antiguo", "a. St.", "w starym stylu", "Russian Orthodox, Julian", "Julian", "по юлианскому календарю",
                      "за юліанським календарем", "calendario juliano"):
            with self.subTest(label=label):
                self.events(("P-1", "birth", "15 March 1879", label, "1879-03-15"))
                self.one("^E-1: calendar is Julian, but date_sorted 1879-03-15 repeats")
                self.events(("P-1", "birth", "15 March 1879", label, "1879-03-27"))
                self.silent()
        for label in ("Gregorian", "gregoriański", "nach dem gregorianischen Kalender", "Gregorian, converted from Julian", "новый стиль", "w nowym stylu",
                      "not Julian", "Russian Orthodox", "Hebrew", "style unknown", "Julian and new style", "n. St.", "Julia's diary"):
            with self.subTest(label=label):
                self.events(("P-1", "birth", "15 March 1879", label, "1879-03-15"))
                self.silent()

    def test_long_life_and_early_marriage(self):
        """Q1233"""
        self.events(("P-1", "birth", "1800", "", "1800"), ("P-1", "death", "1935", "", "1935"))
        self.one(r"^P-1: .*E-1 \(1800\).*E-2 \(1935\).*over 105 years")
        self.events(("P-1", "birth", "1800", "", "1800"), ("P-1; P-2", "marriage", "1806", "", "1806"))
        self.one(r"^P-1: .*E-2 \(1806\).*E-1 \(1800\).*under 14")
        self.events(("P-1", "birth", "1800", "", "1800"), ("P-1", "marriage", "1806", "", "1806"), ("P-1", "death", "1935", "", "1935"))
        self.assertEqual(len(self.check()[1]), 2)
        for rows in (
                (("birth", "1800", "1800"), ("death", "1905", "1905")), (("birth", "1800", "1800"), ("death", "1906", "1906")),
                (("birth", "about 1800", "1800"), ("death", "1908", "1908")), (("birth", "before 1800", "1800"), ("death", "1850", "1850")),
                (("birth", "1800", "1800"), ("death", "before 1935", "1935")), (("birth", "after 1800", "1800"), ("death", "1935", "1935")),
                (("birth", "po 1800", "1800"), ("marriage", "1806", "1806")), (("birth", "1800", "1800"), ("marriage", "after 1806", "1806")),
                (("birth", "1800", "1800"), ("marriage", "1814", "1814")), (("birth", "3 May 1800", "1800-05-03"), ("marriage", "1814", "1814")),
                (("birth", "1800", "1800"), ("marriage", "около 1812", "1812")), (("birth", "1800", "1800"), ("census", "1806", "1806"))):
            with self.subTest(rows=rows):
                self.events(*(("P-1", kind, written, "", day) for kind, written, day in rows))
                self.silent()
        # A marriage before the birth has its own warning.
        self.events(("P-1", "birth", "1800", "", "1800"), ("P-1", "marriage", "1790", "", "1790"))
        self.one("comes before birth event")

    def test_more_words_for_about(self):
        """Q1239"""
        for written in ("hacia 1880", "alrededor de 1880", "cerca de 1880", "біля 1880", "коло 1880", "gegen 1880", "mniej więcej 1880", "1880 (около)",
                        "urodzony ok. 1880", "born about 1880", "1880 circa", "1880, ok.", "ur. ok. 1880", "geboren um 1880", "родился около 1880",
                        "circa 1880", "ok. 1880 r."):
            with self.subTest(written=written):
                self.assertEqual(audit.about_years(written), 3)
                self.events(("P-1", "birth", written, "", "1880"), ("P-1", "baptism", "14 June 1879", "", "1879-06-14"))
                self.silent()
        for written in ("1880", "born 1880", "1880 (ok)", "1880 (Kraków)", "gegen Mittag, 3. März 1880", "hacia mediodía del 3 marzo 1880", "born in Colo 1880",
                        "1880, circa noon", "urodzony 1880", "1880 (Umzug)"):
            with self.subTest(written=written):
                self.assertEqual(audit.about_years(written), 0)
        self.assertEqual(audit.about_years("gegen 3. März 1880"), 1)

    def test_living_with_a_burial_or_an_old_birth(self):
        """Q1242"""
        self.person(living_status="living")
        self.events(("P-1", "burial", "1990", "", "1990"))
        self.one("^P-1: living_status is living, but E-1 is an established burial event")
        self.events(("P-1", "birth", "1850", "", "1850"))
        self.one("^P-1: living_status is living, but E-1 is an established birth event over 110 years ago")
        self.events(("P-1", "death", "1990", "", "1990"), ("P-1", "burial", "1990", "", "1990"))
        self.one("^P-1: living_status is living, but E-1 is an established death event")
        recent = str(date.today().year - 60)
        for row in (("P-1", "birth", recent, "", recent), ("P-1", "birth", "after 1850", "", "1850"), ("P-1", "baptism", "1850", "", "1850"),
                    ("P-1; P-2", "burial", "1990", "", "1990"), ("P-2", "burial", "1990", "", "1990"), ("P-2", "birth", "1850", "", "1850")):
            with self.subTest(row=row):
                self.events(row)
                self.quiet()
        self.events(("P-1", "burial", "1990", "", "1990", "Possible"), ("P-1", "birth", "1850", "", "1850", "Possible"))
        self.quiet()


class TestProof(Case):
    def test_probable_link_on_a_weak_claim(self):
        """Q1228"""
        for grade in ("Possible", "Unresolved"):
            weak = dict(self.claim, status=grade)
            self.ties(dict(status="Probable", claim_ids="C-1", supporting_artifact_ids=""))
            if grade == "Unresolved":
                self.one(r"^R-1: status 'Probable' rests only on C-1 \(Unresolved\)", weak)
            else:  # Older tests keep this one out of the warnings.
                self.quiet(weak)
                self.assertRegex(self.notes()[0], r"^R-1: status 'Probable' rests only on C-1 \(Possible\)")
            self.ties(dict(status="Probable", claim_ids="C-1", supporting_artifact_ids="A-3"))
            self.quiet(weak)
            self.ties(dict(status="Probable", claim_ids="C-1;C-2", supporting_artifact_ids=""))
            self.quiet(weak, dict(self.claim, claim_id="C-2", status="Probable"))
            self.ties(dict(status="Possible", claim_ids="C-1", supporting_artifact_ids=""))
            self.quiet(weak)
        self.ties(dict(status="Probable", claim_ids="C-1", supporting_artifact_ids="A-1;A-2"))
        self.quiet(weak)

    def test_unknown_ids_in_claim_text_and_event_notes(self):
        """Q1255"""
        self.people(dict(person_id="P-0001", living_status="deceased"))
        for number, row in enumerate(self.artifacts, 1):
            row["artifact_id"] = f"A-000{number}"
        self.claim["artifact_ids"] = "A-0001;A-0002"

        def event(text):
            self.write("event-register.csv", dict(event_id="E-1", person_ids="P-0001", event_type="census", status="Possible", notes=text))

        event("A-0066 gives 1881, a scribal slip.")
        self.one("^E-1: notes cites A-0066, which the registers do not hold")
        event("")
        text = "P-0001 is the father of P-0044"
        self.one("^C-1: claim_text cites P-0044, which", dict(self.claim, claim_text=text))
        self.one("^C-1: claim_text and rationale cite P-0044", dict(self.claim, claim_text=text, rationale="P-0044 is his son here."))
        self.people(dict(person_id="P-0001", living_status="deceased", notes="See A-0066."))
        self.one("^P-0001: notes cites A-0066")
        for text in ("P-0001 rests on A-0001.", "Microfilm A-0066.", "mikrofilm A-0066", "пленка A-0066", "Motorway A-4 crosses it", "The A-4 cut the village",
                     "fond P-0044, op. 1", "Teczka A-0066", "A-0066/12", "https://ex.org/A-0066", "Akte P-0044", "P-10 is another man", "reel A-9956"):
            with self.subTest(text=text):
                self.people(dict(person_id="P-0001", living_status="deceased", notes=text))
                event(text)
                self.quiet(dict(self.claim, claim_text=text))

    def test_unrecognized_grade_lists_the_accepted_ones(self):
        """Q1235"""
        advice = "Write Proven, Probable, Possible, Unresolved or Disproven. Until then the audit skips the grade checks of this row."
        for word in ("Probably", "Likely", "Prawdopodobne"):
            with self.subTest(word=word):
                self.assertIn(advice, self.one(f"^C-1: unrecognized status '{word}'", dict(self.claim, status=word)))
        self.ties(dict(status="Likely"))
        self.assertIn(advice, self.one("^R-1: unrecognized status 'Likely'"))
        self.ties({})
        self.events(("P-1", "census", "1880", "", "1880", "Likely"))
        self.assertIn(advice, self.one("^E-1: unrecognized status 'Likely'"))
        self.events()
        for word in ("Proven", "probable", "Possible", "Unresolved", "corroborated"):
            self.quiet(dict(self.claim, status=word))

    def test_disproven_on_a_rejected_record(self):
        """Q1230"""
        self.artifacts[0]["status"] = "rejected: another Jan"
        gone = dict(self.claim, status="Disproven", artifact_ids="", contradicting_artifact_ids="A-1")
        self.one(r"^C-1: .*rests only on contrary records that .*A-1 \(rejected\)", gone)
        self.quiet(dict(gone, contradicting_artifact_ids="A-1;A-2"))
        self.quiet(dict(gone, contradicting_artifact_ids="A-2"))
        self.quiet(dict(gone, status="Unresolved"))
        self.artifacts[0]["status"] = "lead-only"
        self.one(r"^C-1: .*A-1 \(lead-only\)", gone)
        self.artifacts[0]["status"] = "rejected: another Jan"
        plain = dict(self.claim, status="Probable", artifact_ids="A-2")
        self.ties(dict(status="Disproven", supporting_artifact_ids="", contradicting_artifact_ids="A-1"))
        self.one("^R-1: .*contrary records", plain)
        # An established claim that refutes the link stands on its own records.
        self.ties(dict(status="Disproven", supporting_artifact_ids="", contradicting_artifact_ids="A-1", claim_ids="C-1", rationale="C-1 names another father."))
        self.quiet(plain)

    def test_blank_claim_and_event_fields(self):
        """Q1236"""
        self.write("event-register.csv", dict(event_id="E-1", person_ids="P-1", claim_ids="C-1", status="Probable"),
                   dict(event_id="E-2", person_ids="P-1", event_type="census", status="Probable", artifact_ids="A-1"))
        full = dict(self.claim, claim_id="C-3", claim_text="Jan was a miller", subject_person_ids="P-1")
        self.one("^E-1: event_type is blank", dict(self.claim, status="Probable", claim_text="", subject_person_ids="P-1"),
                 dict(self.claim, claim_id="C-2", status="Probable", claim_text="He was a miller"), full)
        self.assertEqual(self.summary()["claims_with_blank_fields"], ["C-1 (claim_text)", "C-2 (subject_person_ids)"])
        self.assertRegex(self.run_text()[1], r"(?m)^Claims with a blank field: C-1 \(claim_text\), C-2 \(subject_person_ids\)\. ")
        self.write("event-register.csv", dict(event_id="E-1", person_ids="P-1", status="Possible"))
        self.quiet(full)
        self.assertRegex(self.notes()[0], "^E-1: event_type is blank")
        self.assertNotIn("Claims with a blank field", self.run_text()[1])

    def test_indirect_proof_form(self):
        """Q1253"""
        for row in self.artifacts[:2]:
            row["directness"] = "indirect"
        reason = "two independent lists together name him as the only son."
        self.assertRegex(self.one("^C-1: .*no direct original", dict(self.claim, rationale=reason)), "start rationale with 'Indirect proof:' and give the argument")
        for text in (f"Indirect proof: {reason}", f"Indirect proof. {reason}", f"Indirect proof - {reason}", f"Indirect proof \u2013 {reason}"):
            with self.subTest(text=text):
                self.quiet(dict(self.claim, rationale=text))
        for text in ("Indirect proof. Weak.", "Indirect proof-reading of both lists helped.", "Indirect proof is weak here, as both lists agree."):
            with self.subTest(text=text):
                self.one("no direct original", dict(self.claim, rationale=text))
        self.ties({})
        self.assertIn("start rationale with 'Indirect proof:'", self.one("^R-1", dict(self.claim, status="Probable")))
        self.ties()
        self.events(("P-1", "census", "1880", "", "1880"))
        self.write("event-register.csv", dict(event_id="E-1", person_ids="P-1", event_type="census", artifact_ids="A-1;A-2", status="Proven"))
        self.assertIn("start notes with 'Indirect proof:'", self.one("^E-1", dict(self.claim, status="Probable")))
        self.events()
        self.artifacts[1]["independence_group"] = "X"
        self.assertNotIn("Indirect proof", " ".join(self.check(dict(self.claim, rationale=reason))[1]))

    def test_leads_of_a_person_row(self):
        """Q1144"""
        self.artifacts += [dict(artifact_id=f"A-{n}", directness="lead-only", status="lead-only") for n in range(11, 20)]
        # An older test keeps the warning for a person who is no candidate.
        self.person(source_artifact_ids="A-11")
        self.one("^A-11: missing independence_group")
        self.person(candidate_status="candidate", source_artifact_ids=";".join(f"A-{n}" for n in range(11, 20)))
        self.quiet()
        self.assertEqual(len(self.summary()["uncited_leads_without_group"]), 9)
        self.assertIn("Uncited leads without independence_group: 9", self.run_text()[1])
        self.one("^A-11: missing independence_group", dict(self.claim, contradicting_artifact_ids="A-11", status="Possible"))
        self.artifacts[-1].update(status="verified", directness="direct")
        self.one("^A-19: missing independence_group")


class TestIdentity(Case):
    def test_more_words_for_merged_and_rejected(self):
        """Q1229"""
        self.ties(dict(status="Probable"))
        for value in ("merged into P-1", "merged with P-1", "duplicate of P-1", "same as P-1", "merge into P-1", "Duplicate of P-1: same act"):
            with self.subTest(value=value):
                self.people(dict(person_id="P-1", living_status="deceased"), dict(person_id="P-2", living_status="deceased", candidate_status=value))
                self.one(r"^R-1: names P-2 \(merged into P-1\)")
        for value in ("rejected - namesake", "rejected namesake", "rejected \u2013 namesake", "wykluczony", "wykluczona: imienniczka", "rejected: namesake"):
            with self.subTest(value=value):
                self.people(dict(person_id="P-1", living_status="deceased"), dict(person_id="P-2", living_status="deceased", candidate_status=value))
                self.one(r"^R-1: names P-2 \(excluded\)")
        for value in ("merged from P-1", "not a duplicate of P-1", "same as P-1?", "possible duplicate of P-1", "rejected pages checked", "accepted", "split from P-1",
                      "merged with records of P-1", "scalony", "same age as P-1", "wykluczony wpis sprawdzono", "duplicate of P-1? unclear", "same as before"):
            with self.subTest(value=value):
                self.people(dict(person_id="P-1", living_status="deceased"), dict(person_id="P-2", living_status="deceased", candidate_status=value))
                self.silent()
        self.people(dict(person_id="P-1", living_status="deceased"), dict(person_id="P-2", living_status="deceased", candidate_status="scalony z P-1"))
        self.note("^P-2: candidate_status names P-1.*merged into P-1")
        # The person who stays can name the other one too.
        self.people(dict(person_id="P-1", living_status="deceased", candidate_status="merged with P-3"), dict(person_id="P-2", living_status="deceased"),
                    dict(person_id="P-3", living_status="deceased", candidate_status="merged into P-1"))
        self.silent()
        self.people(dict(person_id="P-1", living_status="deceased", candidate_status="merged with P-3"), dict(person_id="P-2", living_status="deceased"),
                    dict(person_id="P-3", living_status="deceased", candidate_status="merged with P-1"))
        self.note("^P-1 and P-3: .*each other")

    def test_merged_person_in_report(self):
        """Q1240"""
        self.people(dict(person_id="P-1", living_status="deceased"), dict(person_id="P-2", living_status="deceased", candidate_status="merged into P-1"),
                    dict(person_id="P-3", living_status="deceased", candidate_status="merged into P-2"))
        self.report("# Report\n\nP-2, Jan Nowak the younger, was a miller (A-1).\n")
        self.note(r"^final-report\.md names P-2 \(line 3, now P-1\)")
        self.report("# Report\n\nP-3 was a miller.\n\n\nP-2 was a miller.\n\nP-2 lived here.\n")
        self.note(r"P-2 \(lines 6, 8, now P-1\), P-3 \(line 3, now P-1\)")
        for text in ("P-2 is the same man as P-1.", "P-1 was a miller.", "P-20 is no person here", "The row P-2 was merged\ninto P-1 in May.", "| P-2 | merged into P-1 |"):
            with self.subTest(text=text):
                self.report(f"# Report\n\n{text}\n")
                self.check()
                self.assertEqual(self.notes(), [])
        self.report("", "final-report.md")
        self.report("<h1>Report</h1>\n<p>P-1 lived.</p>\n<p>P-2 was a miller.</p>", "report.html")
        self.note(r"^report\.html names P-2 \(line 3, now P-1\)")


class TestFiles(Case):
    def test_files_outside_the_case(self):
        """Q1245"""
        outside = ("D:\\Skany\\akt12.jpg", "/Volumes/USB/akt13.jpg", "~/Scans/a.jpg", "../scans/b.jpg")
        (self.case / "sources/in.jpg").write_bytes(b"scan")

        def files(*paths):
            self.artifacts = [dict(self.artifacts[0], artifact_id=f"A-{n}", archival_reference=f"RGIA f.1 op.2 d.{n}", source_url_or_path=path)
                              for n, path in enumerate(paths, 1)]
            return dict(self.claim, artifact_ids="", status="Unresolved")

        self.quiet(files(*outside))
        self.assertEqual(self.summary()["files_outside_case"], ["A-1", "A-2", "A-3", "A-4"])
        self.assertRegex(self.run_text("--strict")[1], r"outside the case folder: 4 \(A-1, A-2, A-3, A-4\)\. Copy these files into sources before you hand over the case")
        for path in ("https://ex.org/a.jpg", "sources/in.jpg", str(self.case / "sources/in.jpg"), "../case/sources/in.jpg", "sources/../sources/in.jpg",
                     "album, box 2", "n/a", "~1880 album", "familysearch.org/ark:/61903/1:1:AAAA", "/ark:/61903/1:1:AAAA", "//ex.org/a.jpg", "a: letter", ""):
            with self.subTest(path=path):
                self.quiet(files(path))
                self.assertEqual(self.summary()["files_outside_case"], [])

    def test_register_copies(self):
        """Q1232"""
        for name in ("claims-register (1).csv", "claims-register 2.csv", "claims-register - Copy.csv", "Copy of claims-register.csv", "claims-register copy.xlsx",
                     "claims-register (conflicted copy 2026-12-20).csv"):
            with self.subTest(name=name):
                (self.case / name).write_text("claim_id\n", encoding="utf-8")
                text = self.note("reads only claims-register.csv")
                self.assertIn(name, text)
                (self.case / name).unlink()
        for name in ("claims-registers.csv", "names.csv", "report (1).csv", "claims-register (1).txt", "~$claims-register.xlsx", "claims.csv", "claims-register-old.csv"):
            with self.subTest(name=name):
                (self.case / name).write_text("claim_id\n", encoding="utf-8")
                self.silent()
        (self.case / "claims-register (1).csv").write_text("claim_id\n", encoding="utf-8")
        (self.case / "person-register (conflicted copy).csv").write_text("person_id\n", encoding="utf-8")
        self.note("claims-register.csv.*person-register.csv")

    def test_empty_trailing_columns(self):
        """Q1234"""
        self.claim["subject_person_ids"] = "P-1"
        self.quiet()
        path = self.case / "person-register.csv"
        plain = path.read_text(encoding="utf-8").splitlines()

        def padded(tail, *rest):
            path.write_text("\n".join([plain[0] + tail, *(line + tail for line in plain[1:]), *rest]) + "\n", encoding="utf-8")
            return audit.audit_case(self.case)["errors"]

        for tail in (",", ",,,", ", "):
            with self.subTest(tail=tail):
                self.assertEqual(padded(tail), [])
        width = len(audit.REGISTER_SCHEMAS[path.name])
        errors = padded(",", "P-9" + "," * width + "lost text")
        self.assertRegex(errors[0], rf"^person-register\.csv: blank or duplicate CSV column: column {width + 1} has no name, but line {len(plain) + 1} holds text")
        self.assertNotIn("lost", errors[0])
        path.write_text("person_id,,notes\nP-1,,x\n", encoding="utf-8")
        self.assertRegex(audit.audit_case(self.case)["errors"][0], "column 2 has no name")
        path.write_text("person_id,notes,notes\nP-1,,x\n", encoding="utf-8")
        self.assertRegex(audit.audit_case(self.case)["errors"][0], "column 3 repeats 'notes' of column 2")
        path.write_text("person_id,notes,\n", encoding="utf-8")  # An older test keeps the error for a register without rows.
        self.assertRegex(audit.audit_case(self.case)["errors"][0], "column 3 has no name")
        path.write_text("person_id,notes,\nP-1,a,,b\n", encoding="utf-8")
        self.assertRegex(audit.audit_case(self.case)["errors"][0], "line 2 has more fields than header")

    def test_missing_column_notice(self):
        """Q729"""
        self.ties({})
        self.quiet()
        path = self.case / "relationship-register.csv"
        before = self.run_text()[0]
        path.write_text(path.read_text(encoding="utf-8").replace("relationship_type", "type", 1), encoding="utf-8")
        code, text = self.run_text()
        self.assertEqual(code, before)
        lines = [line for line in text.splitlines() if "relationship_type" in line]
        self.assertEqual(len(lines), 1, lines)
        self.assertRegex(lines[0], r"relationship-register\.csv: .*relationship_type .*parents and spouses")
        rows = "event_id,person_ids,event_type,status,artifact_ids\nE-1,P-1,birth,Possible,A-1\n"
        self.ties({})
        (self.case / "event-register.csv").write_text(rows, encoding="utf-8")
        self.quiet()
        self.assertRegex(self.notes()[0], r"^event-register\.csv: .*date_sorted \(")
        (self.case / "event-register.csv").write_text(rows.splitlines()[0] + "\n", encoding="utf-8")
        self.silent()

    def test_page_note_after_a_file_name(self):
        """Q854"""
        scan = self.case / "sources/book.pdf"
        scan.write_bytes(b"book")
        digest = hashlib.sha256(b"book").hexdigest()
        for text in ("sources/book.pdf, p. 12", "sources/book.pdf (p. 12)", "sources/book.pdf, s. 12-14", "sources/book.pdf, стр. 12", "sources/book.pdf (S. 12)",
                     "sources/book.pdf, арк. 5 зв.", "sources/book.pdf, pages 3 and 4"):
            with self.subTest(text=text):
                self.artifacts[0].update(source_url_or_path=text, sha256=digest)
                scan.write_bytes(b"book")
                self.quiet()
                self.assertEqual(self.summary()["files_without_register_row"], [])
                scan.write_bytes(b"changed")
                self.one("^A-1: .*differs from its stored SHA-256")
        self.artifacts[0].update(source_url_or_path="sources/lost.pdf, p. 12")
        self.one("^A-1: .*not found in the case folder")


class TestReports(Case):
    def graded(self, text, name="final-report.md", status="Unresolved"):
        """Return the errors for a report on R-1, and on the Probable claim C-1."""
        for old in ("final-report.md", "report.html"):
            (self.case / old).unlink(missing_ok=True)
        self.people(*(dict(person_id=f"P-{n}", living_status="deceased") for n in range(1, 4)))
        self.ties(dict(status=status))
        self.report(text, name)
        return self.check(dict(self.claim, status="Probable"))[0]

    def test_tag_that_holds_the_id(self):
        """Q1289"""
        for tag in ("R-1: Possible", "R-1 Possible", "Possible \u00b7 R-1", "Possible (R-1)", "<b>R-1</b> \u2013 Possible", "[R-1: Possible]"):
            for page in ('<p>Jan was the father. <span class="tag maybe">{}</span></p>', '<table><tr><th>ID</th><th>Status</th></tr><tr><td>R-1</td>'
                         '<td><span class="tag maybe">{}</span></td></tr></table>', '<p>Jan was the father <span class="tag maybe">{}</span></p>'):
                with self.subTest(tag=tag, page=page):
                    errors = self.graded(page.format(tag), "report.html")
                    self.assertEqual(len(errors), 1, errors)
                    self.assertRegex(errors[0], "^report.html:1: R-1 is 'Possible' in report, but 'Unresolved' in register")
                    self.assertEqual(self.graded(page.format(tag.replace("Possible", "Unresolved")), "report.html"), [])
        for tag in ("Possible", "P-1: living", "R-1", "R-1: Possible?", "act 12: Possible", "R-1 was Possible", "R-1: wahrscheinlich", "Possible, 1880"):
            with self.subTest(tag=tag):
                self.assertEqual(self.graded(f'<p>R-1 stands here. Jan was the father. <span class="tag">{tag}</span></p>', "report.html"), [])

        for page in ("Previously {}; now {}.", "Now {1}, formerly {0}."):
            page = "<p>" + (page.format if "{1}" in page else page.replace("{}", "{0}", 1).replace("{}", "{1}").format)(
                '<span class="tag maybe">Possible (R-1)</span>', '<span class="tag no">Unresolved (R-1)</span>') + "</p>"
            self.assertEqual(self.graded(page, "report.html"), [])

    def test_register_copy_with_an_address_in_its_name(self):
        (self.case / "claims-register (ada@example.org).csv").write_text("claim_id\n", encoding="utf-8")
        self.assertNotIn("ada@example.org", str(audit.audit_case(self.case)))

    def test_repeated_columns_stay_fast(self):
        path = self.case / "names.csv"
        path.write_text(",".join([f"c{n}" for n in range(60_000)] + ["c0"]) + "\n", encoding="utf-8")
        start = time.process_time()
        errors = audit.read_csv(path, set())[1]
        self.assertLess(time.process_time() - start, 5)
        self.assertIn("column 60001 repeats the name of column 1.", errors[0])

    def test_null_character_in_a_path(self):
        self.assertFalse(audit.outside_case({"source_url_or_path": "/Volumes/USB/scan\0.jpg"}, self.case))

    def test_row_that_names_people(self):
        """Q1290"""
        head = "| Relationship | Evidence | Status |\n| --- | --- | --- |\n"
        for cell in ("R-1: Jan \u2192 Ada", "Jan \u2192 Ada (R-1)", "R-1: P-1 \u2192 P-2", "**R-1** Jan \u2192 Ada", "Jan, father of Ada (R-1)", "R-1"):
            with self.subTest(cell=cell):
                errors = self.graded(f"{head}| {cell} | x | Possible |\n")
                self.assertEqual(len(errors), 1, errors)
                self.assertRegex(errors[0], "^final-report.md:3: R-1 is 'Possible' in report, but 'Unresolved' in register")
                self.assertEqual(self.graded(f"{head}| {cell} | x | Unresolved |\n"), [])
        page = "<table><tr><th>Relationship</th><th>Evidence</th><th>Status</th></tr><tr><td>{}</td><td>x</td><td>Possible</td></tr></table>"
        for cell in ("R-1: Jan \u2192 Ada", "Jan \u2192 Ada <br><small>R-1</small>"):
            self.assertRegex(self.graded(page.format(cell), "report.html")[0], "R-1 is 'Possible' in report")
        for row in ("R-1: Jan \u2192 Ada | C-1 | Possible", "Jan \u2192 Ada (C-1) | x | Possible", "Jan \u2192 Ada | R-1 | Possible", "Jan \u2192 Ada (see R-1) | x | Possible",
                    "Jan \u2192 Ada (R-1) | x | Possible?", "Jan \u2192 Ada (R-1) | x | in work", "Jan \u2192 Ada \u2192 Eva (R-1) | x | Possible"):
            with self.subTest(row=row):
                self.assertEqual(self.graded(f"{head}| {row} |\n"), [])
        self.assertEqual(self.graded("| Relationship | Old status | Note |\n| --- | --- | --- |\n| R-1: Jan \u2192 Ada | Possible | x |\n"), [])

    def test_bracketed_grades(self):
        """Q744"""
        table = "| ID | Status |\n| --- | --- |\n| C-1 | {} |\n"
        forms = [f"## C-1: Jan\n\n{line}\n" for line in ("**Status:** `[{}]`", "**Status:** [{}]", "- Status: [{}]", "**Status:** `[C-1: {}]`")]
        forms += [table.format(cell) for cell in ("[{}]", "`[{}]`", "[C-1: {}]", "`[C-1: {}]`")]
        for form in forms:
            with self.subTest(form=form):
                self.assertEqual(self.graded(form.replace("{}", "Probable")), [])
                errors = self.graded(form.replace("{}", "Proven"))
                self.assertEqual(len(errors), 1, errors)
                self.assertRegex(errors[0], "C-1 is 'Proven' in report, but 'Probable' in register")
        self.assertRegex(self.graded(table.format("[C-9: Probable]"))[-1], "C-9|unrecognized table status")
        self.assertRegex(" ".join(self.graded("## C-1: Jan\n\n**Status:** `[Status]`\n")), "unfilled template prompt")
        self.assertRegex(" ".join(self.graded("## C-1: Jan\n\n**Status:** [open]\n")), "unrecognized section status")


class TestSpeed(Case):
    def test_long_words(self):
        """Each new pattern reads 100,000 letters or marks in linear time."""
        texts = [unit * (100_000 // len(unit)) for unit in ("a", "1", "-", "R-1 ", ".pdf", "ok. ", "wg ", " ", "(", "\x01R-1 ", "../", "Possible ", ", p. 1", "1880 ")]
        started = time.process_time()
        for text in texts:
            for pattern in (audit.JULIAN_RE, audit.MERGED_RE, audit.REJECTED_RE, audit.INDIRECT_PROOF_RE, audit.PAGE_NOTE_RE, audit.OUTSIDE_PATH_RE):
                pattern.match(text)
            audit.about_years(text)
            audit.unbracketed(text)
            audit.TAG_ID_FIRST_RE.sub("", text)
            audit.TAG_ID_LAST_RE.sub("", text)
        self.assertLess(time.process_time() - started, 10)
