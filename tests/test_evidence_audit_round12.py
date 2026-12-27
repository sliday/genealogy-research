"""Audit fictional registers and reports for the twelfth review."""
import csv
import hashlib
import io
import json
import os
import re
import time
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from scripts import evidence_audit as audit
from tests.test_evidence_audit_round11 import Case as BaseCase


class Case(BaseCase):
    def notes(self):
        return self.summary()["notes"]

    def rows(self, name, *rows):
        """Write the rows and check the case with the usual claim."""
        self.write(name, *rows)
        return self.check()


class TestCrops(Case):
    def test_percent_and_pixel_boxes(self):
        """Q875"""
        for box in ("10,10,90,50", "40,30,360,150", "0,0,100,100"):
            with self.subTest(box=box), self.assertRaisesRegex(
                    ValueError, "inside the image.*percent values by 100.*pixel values.*x by the width and y by the height"):
                audit.parse_region_box(box)
        for box in ("0.5,0,0.5,1", "-0.1,0,1,1", "nan,0,1,1", "0,0,1"):
            with self.subTest(box=box), self.assertRaises(ValueError) as found:
                audit.parse_region_box(box)
            self.assertNotIn("Divide", str(found.exception))
        self.assertEqual(audit.parse_region_box("0,0,1,1"), (0, 0, 1, 1))

    def crop(self, image, saved, digest=b"scan", **more):
        self.write("artifact-region.csv", dict(region_id="X-1", artifact_id="A-1", image_path=str(image), box="0,0,1,1", locator="f. 3"))
        (self.case / "crops").mkdir(exist_ok=True)
        (self.case / "crops/X-1.json").write_text(json.dumps(dict(
            artifact_id="A-1", image_path=str(saved), box=[0, 0, 1, 1], rotation=0, locator="f. 3",
            image_sha256=hashlib.sha256(digest).hexdigest(), **more)), encoding="utf-8")

    def test_crop_note_with_a_short_path(self):
        """Q980"""
        inside, outside = self.case / "sources/s.jpg", self.case.parent / "s.jpg"
        for path in (inside, outside, self.case / "sources/t.jpg"):
            path.write_bytes(b"scan")
        for text, short in ((inside, "sources/s.jpg"), ("sources/s.jpg", "sources/s.jpg"), ("./sources/s.jpg", "sources/s.jpg"),
                            ("sources\\s.jpg", "sources/s.jpg"), (outside, "s.jpg"), ("../s.jpg", "s.jpg"), ("C:\\Users\\Anna\\s.jpg", "s.jpg"),
                            ("file:///Users/anna/s.jpg?token=SECRET", "s.jpg"), ("/Users/anna/s.jpg", "s.jpg"), ("sources/скан 1.jpg", "sources/скан 1.jpg")):
            with self.subTest(text=text):
                self.assertEqual(audit.note_image(self.case, str(text)), short)
        for image, saved in ((inside, inside), (inside, "sources/s.jpg"), ("sources/s.jpg", "sources/s.jpg"), (outside, outside), (outside, "s.jpg")):
            with self.subTest(image=image, saved=saved):
                self.crop(image, saved)
                self.quiet()
        for image, saved in ((inside, "sources/t.jpg"), ("sources/s.jpg", "s.jpg"), (outside, "t.jpg"), (inside, self.case / "sources/t.jpg")):
            with self.subTest(image=image, saved=saved):
                self.crop(image, saved)
                self.one("^X-1: the saved crop differs")
        self.crop(outside, "s.jpg", b"another scan")
        self.one("^X-1: the scan changed")

    def test_missing_crop_image(self):
        """Q751"""
        (self.case / "sources/s.jpg").write_bytes(b"scan")
        self.crop("sources/s.jpg", "sources/s.jpg", crop_pixels=[0, 0, 9, 9])
        for name in ("X-1.png", "X-1-page.jpg"):
            (self.case / "crops" / name).write_bytes(b"crop")
        self.quiet()
        (self.case / "crops/X-1.png").unlink()
        text = self.one(r"^X-1: crops/X-1\.png is missing.*crops/X-1\.json.*--region X-1 --replace")
        self.assertNotIn("page.jpg", text)
        (self.case / "crops/X-1-page.jpg").unlink()
        self.one(r"^X-1: crops/X-1\.png and crops/X-1-page\.jpg are missing")
        # An older test keeps a note without the pixel box out of the warnings.
        self.crop("sources/s.jpg", "sources/s.jpg")
        self.quiet()
        self.assertRegex(" ".join(self.notes()), r"crops/X-1\.png")
        (self.case / "crops/X-1.json").unlink()
        self.quiet()
        self.assertEqual(self.notes(), [])


class TestEvents(Case):
    def test_event_with_several_people(self):
        """Q1138"""
        for kind in ("birth", "death", "baptism", "burial", "Christening"):
            with self.subTest(kind=kind):
                self.events(("P-1;P-2;P-3", kind, "1879", "", "1879"))
                self.quiet()
                self.assertRegex(" ".join(self.notes()), f"an event names several people.*E-1 \\({kind.casefold()}\\).*Keep only the person who was born")
                self.assertEqual(self.run_text("--strict")[0], 0)
        for people, kind, *rest in (("P-1", "birth"), ("P-1;P-1", "birth"), ("P-1;P-2", "marriage"), ("P-1;P-2", "census"), ("P-1;P-2", "chrzest"),
                                    ("P-1;P-2", "рождение ребёнка"), ("P-1;P-2", "Wohnsitz"), ("P-1;P-2", "birth", "Disproven")):
            with self.subTest(people=people, kind=kind):
                self.events((people, kind, "1879", "", "1879", *rest))
                self.check()
                self.assertEqual(self.notes(), [])
        self.events(*(("P-1;P-2", "birth", "1879", "", "1879"),) * 7)
        self.quiet()
        self.assertRegex(self.notes()[0], "7 events name.*E-5 .*and 2 more")
        self.assertEqual((len(self.notes()), len(self.summary()["events_with_several_people"])), (1, 7))

    def test_about_dates(self):
        """Q932"""
        def births(*dates, kind="birth"):
            self.events(*(("P-1", kind, written, "", day) for written, day in dates))

        for written, day in (("about 1880", "1880"), ("c. 1880", "1880"), ("c1880", "1880"), ("ok. 1880", "1880"), ("około roku 1880", "1880"), ("около 1880 г.", "1880"),
                             ("ок. 1880", "1880"), ("um das Jahr 1880", "1880"), ("близько 1880", "1880"), ("abt. March 1880", "1880-03"), ("~1880", "1880"),
                             ("about 3 March 1880", "1880-03-03")):
            with self.subTest(written=written):
                births(("15 March 1879", "1879-03-15"), (written, day))
                self.quiet()
        for written, day in (("about 1850", "1850"), ("1880", "1880"), ("before 1880", "1880"), ("about noon on 15 March 1880", "1880-03-15"),
                             ("около полудня 15 марта 1880", "1880-03-15"), ("um 3 Uhr am 15. März 1880", "1880-03-15"), ("około południa 15 marca 1880", "1880-03-15"),
                             ("aboard, 1880", "1880")):
            with self.subTest(written=written):
                births(("15 March 1879", "1879-03-15"), (written, day))
                self.one("^P-1: established birth events give different dates.*E-1.*E-2")
        # A loose date hides no fault between two exact ones.
        births(("15 March 1879", "1879-03-15"), ("about March 1880", "1880-03"), ("1884", "1884"))
        self.assertRegex(self.one("different dates"), r"E-1 \(1879-03-15\), E-3 \(1884\)")
        for birth, day, other, quiet in (
            ("about 1851", "1851", ("P-1", "census", "30 March 1850", "", "1850-03-30"), True), ("about 1861", "1861", ("P-1", "census", "1850", "", "1850"), False),
            ("1851", "1851", ("P-1", "census", "30 March 1850", "", "1850-03-30"), False), ("1851", "1851", ("P-1", "census", "about 1850", "", "1850"), True),
            ("about 1851", "1851", ("P-1", "baptism", "1850", "", "1850"), True), ("about 1861", "1861", ("P-1", "baptism", "1850", "", "1850"), False),
            ("about 1851", "1851", ("P-1", "death", "1850", "", "1850"), True), ("1851", "1851", ("P-1", "death", "ok. 1850", "", "1850"), True),
            ("about 1861", "1861", ("P-1", "death", "1850", "", "1850"), False)):
            with self.subTest(birth=birth, other=other):
                self.events(("P-1", "birth", birth, "", day), other)
                self.quiet() if quiet else self.one("before")
        self.ties({})
        for parent, day, child, quiet in (("about 1840", "1840", "1853", True), ("1840", "1840", "1853", False), ("about 1840", "1840", "1846", False), ("ok. 1855", "1855", "1853", False)):
            with self.subTest(parent=parent, child=child):
                self.events(("P-1", "birth", parent, "", day), ("P-2", "birth", child, "", child))
                self.quiet() if quiet else self.one("^R-1: .*was under 14")
        self.events(("P-1", "death", "about 1850", "", "1850"), ("P-2", "birth", "1853", "", "1853"))
        self.quiet()
        self.events(("P-1", "death", "about 1850", "", "1850"), ("P-2", "birth", "1856", "", "1856"))
        self.one("^R-1: .*comes more than one year after death")

    def test_unknown_living_status_after_a_death(self):
        """Q1050: an older test pins silence in the warnings, so this is a note."""
        def person(status, *event, birth="1920"):
            self.people(dict(person_id="P-1", living_status=status, birth_estimate=birth, preferred_label="Jan Nowak"), dict(person_id="P-2", living_status="unknown", birth_estimate="1850"))
            self.events(event)
            self.quiet()
            return self.notes()

        self.report("Jan Nowak was a miller.")
        for status in ("unknown", "", "nieznane", "неизвестно", "brak danych"):
            with self.subTest(status=status):
                found = person(status, "P-1", "death", "1943", "", "1943")
                self.assertEqual(len(found), 1)
                self.assertRegex(found[0], r"^P-1: living_status is unknown or blank.*E-1.*Write deceased if.*same person")
                self.assertRegex(self.run_text()[1], r"not mark deceased: P-1 \(")
        for status, *event in (("deceased", "P-1", "death", "1943", "", "1943"), ("unknown", "P-1", "death", "1943", "", "1943", "Possible"),
                               ("unknown", "P-1", "burial", "1943", "", "1943"), ("unknown", "P-1", "birth", "1920", "", "1920"),
                               ("unknown", "P-2", "death", "1943", "", "1943")):
            with self.subTest(status=status, event=event):
                self.assertEqual(person(status, *event), [])
        self.people(*(dict(person_id=f"P-{n}", living_status="unknown") for n in (1, 2)))
        self.events(*((f"P-{n}", "death", "1943", "", "1943") for n in (1, 2)))
        self.quiet()
        self.assertRegex(self.notes()[0], r"^2 people: .*P-1 \(E-1\), P-2 \(E-2\)")


class TestSearches(Case):
    def test_unknown_search_result(self):
        """Q1137: older tests keep other labels out of the warnings, so those are one note."""
        for value in ("parital", "blocked (login)", "nothing found", "Partial.", "bloked", "0 results", "zero", "not-found: 1850-1860", "notfound"):
            with self.subTest(value=value):
                self.rows("search-log.csv", dict(search_id="S-1", query="Mill", result_status=value))
                self.one("^S-1: result_status.*found, not-found, partial or blocked")
        for value in ("found", "Not found", "not_found", "negative", "partial", "blocked"):
            with self.subTest(value=value):
                self.rows("search-log.csv", dict(search_id="S-1", query="Mill", result_status=value, blocker="login" if value == "blocked" else "",
                                                 artifact_ids="A-1" if value == "found" else ""))
                self.quiet()
                self.assertEqual(self.notes(), [])
        self.rows("search-log.csv", *(dict(search_id=f"S-{n}", query="Mill", result_status=value) for n, value in enumerate(
            ("in progress", "brak wyników", "не найдено", "nichts gefunden", "нічого не знайдено", "awaiting ada@ex.org"), 1)))
        self.quiet()
        self.assertEqual(len(self.notes()), 1)
        self.assertRegex(self.notes()[0], "6 rows: S-1.*S-5 and 1 more")
        self.assertNotIn("ada@", self.run_text()[1])
        self.assertEqual(len(self.summary()["unread_search_results"]), 6)
        self.rows("search-log.csv", dict(search_id="S-1", result_status="blocked (login at https://ada:SECRET@ex.org)"), dict(search_id="S-2", result_status="nothing found"),
                  dict(search_id="S-3", result_status="nothing found"))
        warnings = self.check()[1]
        self.assertEqual([w.split(":")[0] for w in warnings], ["S-1", "S-2, S-3"])
        self.assertNotIn("SECRET", str(warnings))
        self.assertEqual(self.summary()["unfinished_searches"]["blocked"], ["S-1"])

    def test_long_list_without_a_search_row(self):
        """Q1143"""
        self.artifacts = [dict(self.artifacts[0], artifact_id=f"A-{n:02}", archival_reference=f"RGIA f.1 op.2 d.{n}", independence_group=f"G{n}") for n in range(1, 73)]
        self.artifacts[71]["status"] = "rejected: namesake"
        self.check(dict(self.claim, artifact_ids="A-01;A-02"))
        self.assertRegex(self.run_text()[1], r"(?m)^Artifacts without search-log link .*: 71 \(A-01, A-02, A-03, A-04, A-05 and 66 more\)$")
        found = self.summary()
        self.assertEqual((len(found["artifacts_without_search_rows"]), found["rejected_artifacts_without_search_rows"]), (72, ["A-72"]))
        self.artifacts = self.artifacts[:2]
        self.check(dict(self.claim, artifact_ids="A-01;A-02"))
        self.assertRegex(self.run_text()[1], r": 2 \(A-01, A-02\)\n")


class TestProof(Case):
    def subjects(self, **change):
        return dict(self.claim, **change)

    def test_claim_about_other_people(self):
        """Q1134"""
        self.ties(dict(claim_ids="C-1"))
        self.one(r"^R-1: cites C-1 \(about P-5\).*other people.*rationale", self.subjects(subject_person_ids="P-5"))
        for subject in ("", "P-1", "P-2;P-5", "P-5, P-1"):
            with self.subTest(subject=subject):
                self.quiet(self.subjects(subject_person_ids=subject))
        for text in ("C-1 shows the same household.", "Zgodnie z C-1 to ta sama rodzina.", "Семья та же, см. C-1.", "Родина та сама за C-1.", "Laut C-1 dieselbe Familie."):
            with self.subTest(text=text):
                self.ties(dict(claim_ids="C-1", rationale=text))
                self.quiet(self.subjects(subject_person_ids="P-5"))
        self.ties(dict(claim_ids="C-1", rationale="Both name them. See C-1"))
        self.one("^R-1: cites C-1", self.subjects(subject_person_ids="P-5"))
        self.ties()
        self.events(("P-1", "immigration", "1900", "", "1900"), ("P-5;P-1", "marriage", "1875", "", "1875"))
        self.one("^E-1: cites C-1 .*notes", self.subjects(subject_person_ids="P-5"))
        # A merged person counts as the one who stays.
        self.events()
        self.people(*(dict(person_id=f"P-{n}", living_status="deceased", candidate_status="merged into P-1" if n == 5 else "") for n in range(1, 6)))
        self.ties(dict(claim_ids="C-1"))
        self.quiet(self.subjects(subject_person_ids="P-5", claim_text="P-5 is P-1"))

    def test_unknown_id_in_a_rationale(self):
        """Q1135"""
        padded = [dict(row, artifact_id=f"A-000{n}") for n, row in enumerate(self.artifacts, 1)]
        self.artifacts = padded
        claim = dict(self.claim, claim_id="C-0001", artifact_ids="A-0001;A-0002")
        text = self.one("^C-0001: rationale cites .*A-0033.*C-0099", dict(claim, rationale="A-0033 and P-0077 confirm the day; see C-0099"))
        self.assertIn("registers do not hold", text)
        self.one("^C-0001: rationale and next_action cite A-0033, A-0034", dict(claim, rationale="A-0033 is clear.", next_action="Read A-0033 and A-0034."))
        for text in ("fond R-9401, op. 1 names them", "Microfilm C-9956 shows both", "LAC reel C-9956", "Rolka C-9956 obejmuje lata 1870-1880", "Плёнка C-9956, кадр 4",
                     "box A-0412 holds the list", "The A-4 motorway cut the village", "C-14 dating is no help", "https://ex.org/A-0033 shows it",
                     "A-0001 and A-0002 agree", "Дело A-0412 подтверждает", "Karton A-0412 nennt beide", "Справа A-0412 це підтверджує", "UA-0033 is a shelfmark"):
            with self.subTest(text=text):
                self.quiet(dict(claim, rationale=text))
        self.ties(dict(supporting_artifact_ids="A-0001;A-0002", rationale="C-0099 names them."))
        self.one("^R-1: rationale cites C-0099", claim)
        self.ties(dict(supporting_artifact_ids="A-0001;A-0002"))
        self.people(dict(person_id="P-1", living_status="deceased", merge_or_split_rationale="A-0077 shows one man."), dict(person_id="P-2", living_status="deceased"))
        self.one("^P-1: merge_or_split_rationale cites A-0077", claim)
        self.people(*(dict(person_id=f"P-{n}", living_status="deceased") for n in (1, 2)))
        # One cause gives one message.
        self.one("^C-0001: .*Name A-0003 there.*cites A-0030", dict(claim, contradicting_artifact_ids="A-0003", rationale="A-0030 gives the baptism."))

    def test_link_graded_above_its_claim(self):
        """Q1133"""
        weak = dict(self.claim, status="Unresolved")
        self.ties(dict(claim_ids="C-1"))
        self.one(r"^R-1: status 'Proven' .*C-1 \(Unresolved\).*Review", weak)
        self.one(r"^R-1: status 'Proven' .*C-1 \(Possible\)", dict(weak, status="Possible"))
        for change in (dict(status="Proven"), dict(status="Probable"), dict(artifact_ids="A-3"), dict(artifact_ids="A-1")):
            with self.subTest(change=change):
                self.quiet(dict(weak, **change))
        self.ties(dict(claim_ids="C-1", rationale="C-1 asks about the day, and the tie is clear in both acts."))
        self.quiet(weak)
        self.ties(dict(claim_ids="C-1", rationale="Both name them. C-1"))
        self.one("^R-1: status 'Proven'", weak)
        self.ties(dict(claim_ids="C-1", status="Disproven", supporting_artifact_ids=""))
        self.one(r"^R-1: status 'Disproven'.*C-1 \(Proven\).*Review", self.claim)
        self.one("^R-1: status 'Disproven'", dict(self.claim, subject_person_ids="P-1;P-2"))
        # A claim about another father refutes the link.
        self.quiet(dict(self.claim, subject_person_ids="P-2;P-3"))
        self.ties(dict(claim_ids="C-1", status="Disproven", supporting_artifact_ids="", contradicting_artifact_ids="A-1;A-2"))
        self.assertFalse([w for w in self.check()[1] if "status 'Disproven'" in w])
        self.ties(dict(claim_ids="C-1", status="Disproven", supporting_artifact_ids="", rationale="C-1 names another father."))
        self.quiet(self.claim)

    def test_field_that_hides_a_direct_record(self):
        """Q849"""
        self.artifacts[0]["directness"], self.artifacts[1]["originality"] = "primary", "scan"
        text = self.one("^C-1: .*no direct original.*A-1 directness 'primary', A-2 originality 'scan'")
        for word in ("accepts direct ", "image-of-original", "official-extract"):
            self.assertIn(word, text)
        self.quiet(dict(self.claim, status="Probable"))
        self.quiet(dict(self.claim, artifact_ids="A-1;A-2;A-3"))
        self.ties({})
        self.write("event-register.csv", dict(event_id="E-1", person_ids="P-1", event_type="birth", artifact_ids="A-1;A-2", status="Proven"))
        warnings = self.check(dict(self.claim, status="Probable"))[1]
        self.assertEqual(sorted(w[:4] for w in warnings), ["E-1:", "R-1:"])
        self.assertTrue(all("'primary'" in w and "'scan'" in w for w in warnings))
        self.ties()
        self.write("event-register.csv")
        for directness, originality in (("indirect", "original"), ("Indirect", "index"), ("direct", "derivative"), ("direct", "transcription"), ("", ""), ("unknown", "?")):
            with self.subTest(directness=directness, originality=originality):
                for row in self.artifacts[:2]:
                    row.update(directness=directness, originality=originality)
                self.assertNotIn("does not know", self.one("no direct original"))

    def test_partners_without_a_marriage(self):
        """Q1146: an older test keeps the warning for a partner row marked biological."""
        for role in ("household", "", "legal"):
            for kind in ("partner-of", "Partner of", "partner"):
                with self.subTest(role=role, kind=kind):
                    self.ties(dict(relationship_type=kind, biological_legal_household=role))
                    self.quiet()
        for kind in ("", "husband-of", "wife", "married to"):
            with self.subTest(kind=kind):
                self.ties(dict(relationship_type=kind, biological_legal_household="household"))
                self.one("^R-1: relationship_type")
        self.ties(dict(relationship_type="partner-of", biological_legal_household="biological"))
        self.one("^R-1: relationship_type is partner-of.*write household")

    def test_one_claim_with_two_grades(self):
        """Q1136"""
        first = dict(self.claim, claim_text="Helen Novicki was a daughter of Jan and Anna.", subject_person_ids="P-1;P-2")
        second = dict(first, claim_id="C-2", claim_text="helen novicki was a daughter of Jan and Anna", status="Unresolved", subject_person_ids="P-2;P-1", rationale="")
        self.one(r"^C-1 \(Proven\), C-2 \(Unresolved\): one claim.*Keep one row", first, second)
        for change in (dict(status="proven", rationale="Same."), dict(claim_text="Helen was a daughter of Jan."), dict(subject_person_ids="P-3"),
                       dict(claim_text=""), dict(rationale="C-1 replaces this first reading."), dict(claim_text="Helena była córką Jana i Anny.")):
            with self.subTest(change=change):
                self.quiet(first, dict(second, **change))
        self.one("^C-1 .*C-2", first, dict(second, rationale="C-1"))
        self.one("^C-1 .*C-2 .*C-3", first, second, dict(second, claim_id="C-3"))
        for text in ("Ян был сыном Петра.", "Ян був сином Петра!", "Jan był synem Piotra", "Jan war der Sohn von Peter"):
            with self.subTest(text=text):
                self.one("one claim", dict(first, claim_text=text), dict(second, claim_text=text.upper()))

    def test_rationale_settles_links_and_events(self):
        """Q848"""
        self.ties(dict(contradicting_artifact_ids="A-3"))
        self.one("^R-1: .*verify conflict resolution.*Name A-3 in rationale")
        for text in ("A-3 gives the age only.", "Wiek w A-3 jest zaokrąglony.", "Возраст в A-3 округлён.", "Вік у A-3 округлено.", "Das Alter in A-3 ist gerundet.",
                     "The age is rounded, ks. A-3", "A-3: the clerk copied the wrong line."):
            with self.subTest(text=text):
                self.ties(dict(contradicting_artifact_ids="A-3", rationale=text))
                self.quiet()
                self.quiet(dict(self.claim, contradicting_artifact_ids="A-3", rationale=text))
        for text in ("A-3", "Both name them. A-3", "Both name them; see A-3.", "Both name them.\nA-3", "A-3 contradicts this; conflict unresolved.", "A-30 is late.", "Both name them."):
            with self.subTest(text=text):
                self.ties(dict(contradicting_artifact_ids="A-3", rationale=text))
                self.assertTrue([w for w in self.check()[1] if re.match("R-1: .*verify conflict resolution", w)])
        self.ties()

        def event(notes, claim_text):
            self.write("event-register.csv", dict(event_id="E-1", person_ids="P-1", event_type="birth", claim_ids="C-1", status="Proven", notes=notes))
            return [w for w in self.check(dict(self.claim, contradicting_artifact_ids="A-3", rationale=claim_text))[1] if w.startswith("E-1")]

        self.assertEqual(event("", "A-3 gives the baptism."), [])
        self.assertEqual(event("A-3 gives the baptism.", "Both name the child."), [])
        for notes, text in (("", "Both name the child."), ("A-3", "Both name the child."), ("", "A-3"), ("Conflict with A-3 unresolved.", "A-3 gives the baptism.")):
            with self.subTest(notes=notes, text=text):
                self.assertRegex(" ".join(event(notes, text)), "^E-1: .*verify conflict resolution.*Name A-3 in notes")

    def test_rationale_settles_one_scan(self):
        """Q1131"""
        for row in self.artifacts[:2]:
            row["sha256"] = "a" * 64
        self.one("^C-1: A-1, A-2 share a SHA-256.*name each artifact in rationale")
        reason = "A-1 and A-2 are acts 51 and 52 on one page, so the two entries are distinct."
        self.quiet(dict(self.claim, rationale=reason))
        self.quiet(dict(self.claim, rationale="A-1 i A-2 to akty 51 i 52 na jednej stronie."))
        for text in ("A-1; A-2", "Both name the child. A-1, A-2", "A-1 is act 51.", "A-1 and A-2: unresolved whether one act."):
            with self.subTest(text=text):
                self.one("share a SHA-256", dict(self.claim, rationale=text))
        self.ties(dict(claim_ids="C-1"))
        self.quiet(dict(self.claim, rationale=reason))
        self.ties()
        for row in self.artifacts[:2]:
            row.update(sha256="", archival_reference="RGIA f.1 op.2 d.3")
        self.one("^C-1: A-1, A-2 cite the same archival_reference")
        self.quiet(dict(self.claim, rationale=reason))

    def test_ids_joined_without_a_semicolon(self):
        """Q839"""
        for cell in ("A-1 A-2", "A-1/A-2", "A-1\nA-2", "A-1 / A-2", "A-1 A-9"):
            with self.subTest(cell=cell):
                errors = self.check(dict(self.claim, status="Possible", artifact_ids=cell))[0]
                self.assertEqual(len(errors), 1)
                self.assertRegex(errors[0], r"^C-1: unknown artifact_id A-1.*Separate the IDs with a semicolon: A-1; A-\d$")
                self.assertNotIn("\n", errors[0])
        for cell in ("A-9", "A-1 (page 3)", "act 12/13", "A-1 page 2"):
            with self.subTest(cell=cell):
                errors = self.check(dict(self.claim, status="Possible", artifact_ids=cell))[0]
                self.assertEqual((len(errors), "semicolon" in errors[0]), (1, False))
        self.events(("P-1 P-2", "marriage", "1875", "", "1875"))
        self.assertRegex(self.check()[0][0], "^E-1: unknown person_id P-1 P-2. Separate")
        self.events(("P-1; P-2,P-3", "marriage", "1875", "", "1875"))
        self.quiet()

    def test_indirect_proof(self):
        """Q958"""
        for row in self.artifacts[:2]:
            row["directness"] = "indirect"
        reason = "both lists name the same parents, and no other family fits."
        for text in (f"Indirect proof: {reason}", f"Indirect proof argument: {reason}", f"**Indirect proof:** {reason}"):
            with self.subTest(text=text):
                self.quiet(dict(self.claim, rationale=text))
        for text in ("Both name the child.", "Indirect proof:", "Indirect proof: yes", f"No indirect proof: {reason}", f"The indirect proof is weak: {reason}"):
            with self.subTest(text=text):
                self.one("no direct original", dict(self.claim, rationale=text))
        self.ties(dict(rationale=f"Indirect proof: {reason}"))
        self.quiet(dict(self.claim, status="Probable"))
        self.ties()
        argued = dict(self.claim, rationale=f"Indirect proof: {reason}")
        self.artifacts[1]["provenance_level"] = "index; original unverified"
        self.one("no direct original.*A-2: provenance_level", argued)
        self.artifacts[1].update(provenance_level="verified", independence_group="X")
        self.assertEqual(len(self.check(argued)[1]), 2)


class TestFiles(Case):
    def test_scan_of_a_verified_lead(self):
        """Q1128"""
        (self.case / "sources/manual").mkdir()
        (self.case / "sources/manual/1.json").write_bytes(b"{}")
        (self.case / "sources/nati-1.jpg").write_bytes(b"scan")
        right = hashlib.sha256(b"scan").hexdigest()
        base = dict(source_url_or_path="https://ex.org/1", access_notes="source_key=1; snapshot=sources/manual/1.json")
        self.artifacts[0].update(base, sha256=right)
        self.one(r"^A-1: the import snapshot sources/manual/1\.json differs.*scan=PATH to access_notes")
        for notes in ("; scan=sources/nati-1.jpg", "; scan=sources/other.jpg; scan=sources/nati-1.jpg"):
            with self.subTest(notes=notes):
                self.artifacts[0]["access_notes"] = base["access_notes"] + notes
                self.quiet()
                self.assertEqual(self.summary()["files_without_register_row"], [])
                self.assertEqual(self.run_text("--strict")[0], 0)
        self.artifacts[0].update(access_notes=base["access_notes"] + "; scan=sources/nati-1.jpg", sha256="0" * 64)
        self.one(r"^A-1: sources/nati-1\.jpg differs from its stored SHA-256")
        self.artifacts[0]["sha256"] = hashlib.sha256(b"{}").hexdigest()
        self.quiet()
        self.artifacts[0].update(access_notes=base["access_notes"])
        self.quiet()

    def test_frames_in_the_scan_log(self):
        """Q1148"""
        folder = self.case / "sources/dolubowo 1875"
        folder.mkdir()
        for n in range(1, 121):
            (folder / f"{n:03}.jpg").write_bytes(b"scan")
        (self.case / "sources/zgon.jpg").write_bytes(b"scan")

        def log(*rows):
            (self.case / "scan-log.jsonl").write_text("not json\n[1]\n" + "".join(json.dumps(dict(unit="Dolubowo", status="read", **row)) + "\n" for row in rows), encoding="utf-8")
            self.quiet()
            found, out = self.summary(), self.run_text()[1]
            return len(found["files_without_register_row"]), len(found["files_in_scan_log"]), [line for line in out.splitlines() if line.startswith("Files ")]

        left, covered, lines = log(dict(image="x", note=""))
        self.assertEqual((left, covered, len(lines)), (121, 0, 1))
        self.assertIn("names: 121 (sources/zgon.jpg, sources/dolubowo 1875/ (120 files)).", lines[0])
        for rows in ([dict(image=f"{n:03}", note="") for n in range(1, 121)], [dict(image="7", note="Saved in sources/Dolubowo 1875/. No match.")],
                     [dict(image="7", note="Saved: Sources\\dolubowo 1875")]):
            left, covered, lines = log(*rows)
            self.assertEqual((left, covered, len(lines)), (1, 120, 2))
            self.assertIn("names: 1 (sources/zgon.jpg)", lines[0])
            self.assertIn("cover: 120 (sources/dolubowo 1875/ (120 files))", lines[1])
        # One frame covers itself. A single file outside a folder needs its path.
        self.assertEqual(log(dict(image="zgon", note="see sources/dolubowo 1875/001.jpg, act 7"))[:2], (120, 1))
        self.assertEqual(log(dict(image="x", note="Copy in sources/zgon.jpg."))[:2], (120, 1))
        for note in ("sources/dolubowo", "resources/dolubowo 1875/", "sources/", "zapis w sources/dolubowo 18", "источник: sources"):
            with self.subTest(note=note):
                self.assertEqual(log(dict(image="x", note=note))[1], 0)

    def test_wrong_encoding(self):
        """Q857"""
        self.check()
        (self.case / "search-log.csv").write_bytes("search_id,result_status,artifact_ids,query\nS-1,partial,,Ковальский\n".encode("cp1251"))
        errors = self.check()[0]
        self.assertEqual(len(errors), 1)
        self.assertRegex(errors[0], "^search-log.csv: read error: .*UTF-8.*Windows-1251.*save it as CSV UTF-8")
        for encoding in ("utf-8", "utf-8-sig"):
            (self.case / "search-log.csv").write_bytes("search_id,result_status,artifact_ids,query\nS-1,partial,,Ковальский Żółć\n".encode(encoding))
            self.quiet()

    def test_newer_spreadsheet(self):
        """Q845"""
        self.quiet()
        register = self.case / "claims-register.csv"
        for name in ("claims-register.xlsx", "claims-register.ods", "Claims-Register.numbers"):
            copy = self.case / name
            copy.write_bytes(b"x")
            with self.subTest(name=name):
                for shift, count in ((60, 1), (0, 0), (-60, 0)):
                    os.utime(register, (1_700_000_000, 1_700_000_000))
                    os.utime(copy, (1_700_000_000 + shift,) * 2)
                    result = audit.audit_case(self.case)
                    self.assertEqual((result["errors"], result["warnings"], len(result["summary"]["notes"])), ([], [], count))
                    if count:
                        self.assertRegex(result["summary"]["notes"][0], f"^{name} is newer than claims-register.csv")
                        self.assertEqual(self.run_text("--strict")[0], 0)
            copy.unlink()
        for name in ("my-notes.xlsx", "claims-register-old.xlsx", "claims-register.txt"):
            (self.case / name).write_bytes(b"x")
            os.utime(self.case / name, (4_000_000_000,) * 2)
        self.assertEqual(audit.audit_case(self.case)["summary"]["notes"], [])

    def test_report_beside_the_registers(self):
        """Q1140"""
        self.check()
        self.report("Born 1880 [C-1: Proven]", "report-for-maria.md")
        away = self.case.parent / "away"
        away.mkdir()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(away)
        self.assertIn("Report checked: report-for-maria.md", self.run_text("--report", "report-for-maria.md")[1])
        Path("report-for-maria.md").write_text("Born 1880 [C-1: Probable]", encoding="utf-8")
        self.assertIn("is 'Probable' in report", self.run_text("--report", "report-for-maria.md")[1])
        with redirect_stderr(io.StringIO()) as err:
            self.assertEqual(audit.main(["--case-dir", str(self.case), "--report", "none.md"]), 2)
        self.assertIn(f"{away.resolve() / 'none.md'} or {self.case / 'none.md'}", err.getvalue())


class TestReport(Case):
    ties_of = {f"R-{n}": dict(person_a_id=f"P-{n}", person_b_id=f"P-{n + 1}", relationship_type="parent-of") for n in range(1, 5)}

    def errors(self, text, **statuses):
        known = {"C-1": "Proven", "C-2": "Probable", "R-1": "Proven", "R-2": "Probable", "R-3": "Proven", "R-4": "Disproven"}
        return audit.audit_markdown_report(text, {}, known, [], self.ties_of, set())[0]

    def test_note_after_a_grade(self):
        """Q846"""
        for rest in (", act 42", " (p. 3)", "; f. 12v", ", akt 42", ", дело 5, л. 3", ", спр. 4", ", Bl. 7", ", d. 13.05.1879"):
            with self.subTest(rest=rest):
                self.assertEqual(self.errors(f"Born 1880 [C-1: Proven{rest}]"), [])
                self.assertEqual(self.errors(f"Born 1880 [C-1: **Proven**{rest}] and [C-2: Proven{rest}]"),
                                 ["final-report.md:1: C-2 is 'Proven' in report, but 'Probable' in register"])
        for tag in ("Proven?", "Proven (?)", "Proven, now Probable", "Proven, not yet", "Proven act 42", "Sure, act 42", "Proven, was Possible", "Proven (if A-2 fits)", "Proven ()"):
            with self.subTest(tag=tag):
                self.assertEqual(self.errors(f"[C-1: {tag}]"), ["final-report.md:1: C-1 has an unrecognized inline status"])

    def test_path_takes_its_weakest_link(self):
        """Q1139"""
        for heading in ("### Path: R-1, R-2", "### Path P-1 to P-3: R-1, R-2", "### R-1 → R-2", "### `R-1` and `R-2`", "### Path: R-2, R-1", "### Ścieżka: R-1 (ojciec), R-2 (matka)",
                        "### Путь: R-1 — R-2", "### Pfad: R-1; R-2"):
            for label in ("**Status:** {}", "**Status:** `{}`", "- **Status:** {}", "Status: {}"):
                with self.subTest(heading=heading, label=label):
                    for grade in ("Probable", "Possible", "Unresolved"):
                        self.assertEqual(self.errors(f"{heading}\n\n{label.format(grade)}"), [])
                    for grade in ("Proven", "Disproven"):
                        found = self.errors(f"{heading}\n\n{label.format(grade)}")
                        self.assertEqual(len(found), 1, found)
                        self.assertRegex(found[0], f"^final-report.md:3: .*'{grade}' in report, but its weakest link R-2 is 'Probable'")
        self.assertEqual(self.errors("### Path: R-1, R-3\n**Status:** Proven"), [])
        self.assertEqual(self.errors("### Path: R-1, R-4\n**Status:** Disproven"), [])
        self.assertEqual(len(self.errors("### Path: R-1, R-4\n**Status:** Unresolved")), 1)
        # These sections are about one item.
        for heading in ("### R-1", "### R-1: father (see R-2)", "### R-1: father, unlike R-2", "### C-1: birth, R-1, R-2"):
            with self.subTest(heading=heading):
                self.assertEqual(self.errors(f"{heading}\n**Status:** Proven"), [])
                self.assertEqual(len(self.errors(f"{heading}\n**Status:** Probable")), 1)

    def test_path_in_an_html_report(self):
        """Q1139"""
        self.ties({}, dict(person_a_id="P-2", person_b_id="P-3", status="Probable"))
        self.report("<h3>Path: R-1, R-2</h3>\n<p>Status: Proven</p>", "report.html")
        self.assertRegex(" ".join(self.check()[0]), "^report.html:2: .*weakest link R-2 is 'Probable'")


class TestReview(Case):
    """Faults that a reviewer found in this round."""

    def test_wrong_value_stays_private(self):
        """Q849"""
        for value in ("https://ada:SECRET@example.org/scan", "ada@SECRET.org", "SECRET2", "token=SECRET", "x " * 30 + "SECRET"):
            with self.subTest(value=value):
                self.artifacts[0]["directness"] = self.artifacts[1]["originality"] = value
                text = self.one("^C-1: .*does not know A-1 directness, A-2 originality[.]")
                self.assertNotIn("SECRET", text)
        for value in ("primary", "Primary source", "pierwotne", "прямое", "пряме", "erste Hand", "first-hand"):
            with self.subTest(value=value):
                self.artifacts[0]["directness"] = self.artifacts[1]["originality"] = value
                self.one(f"A-1 directness '{value}', A-2 originality '{value}'")

    def test_shared_scan_needs_a_reason_beside_the_ids(self):
        """Q1131"""
        for row in self.artifacts[:2]:
            row["sha256"] = "a" * 64
        for text in ("A-1; A-2\nBoth name the child.", "A-1, A-2. Both name the child.", "Both name the child. A-1, A-2. Eva is the mother.", "See A-1 and A-2. Both name the child.",
                     "A-1. A-2. Both name the child.", "A-1 and A-2 are copies of one entry.", "A-2 is a copy of A-1.", "The two, A-1 and A-2, show the same act.",
                     "A-1 i A-2 to ten sam akt.", "A-1 и A-2 — одна и та же запись.", "A-1 і A-2 — той самий запис.", "A-1 und A-2 zeigen denselben Eintrag."):
            with self.subTest(text=text):
                self.one("share a SHA-256", dict(self.claim, rationale=text))
        for text in ("A-1 and A-2 are acts 51 and 52 on one page.", "A-1; A-2 are acts 51 and 52.", "Both name the child. A-1 is act 51. A-2 is act 52.", "A-1 is act 51; A-2 is act 52",
                     "A-1 and A-2 are not copies of one entry.", "A-1 and A-2 are copies of two distinct acts.", "A-1 i A-2 to akty 51 i 52.", "A-1 и A-2 — две записи на листе.",
                     "A-1 і A-2 — два записи на аркуші.", "A-1 und A-2 sind zwei Einträge.", "A-1 and A-2 have the same act number in two books."):
            with self.subTest(text=text):
                self.quiet(dict(self.claim, rationale=text))

    def test_claim_text_names_the_other_person(self):
        """Q1133"""
        self.ties(dict(claim_ids="C-1", status="Disproven", supporting_artifact_ids=""))
        for text, subject in (("P-1 is the father of P-2.", "P-2"), ("P\u20111 jest ojcem P-2", "P-2"), ("P-1 — отец P-2", "P-1"), ("P-1 is the father of P-2.", "P-1;P-2")):
            with self.subTest(text=text):
                self.one(r"^R-1: status 'Disproven'.*C-1 \(Proven\)", dict(self.claim, subject_person_ids=subject, claim_text=text))
        for text, subject in (("P-3 is the father of P-2.", "P-2"), ("P-2 was born in 1880.", "P-2"), ("P-1 is not the father of P-2.", "P-2"), ("P-1 is not the father of P-2.", "P-1;P-2"),
                              ("P-3 and not P-1 is the father", "P-2"), ("P-3, once confused with P-1, is the father", "P-2"), ("P-1 nie jest ojcem P-2", "P-2"), ("P-1 не отец P-2", "P-2"),
                              ("P-1 ist nicht der Vater von P-2", "P-2"), ("P-10 is the father of P-2", "P-2")):
            with self.subTest(text=text):
                self.quiet(dict(self.claim, subject_person_ids=subject, claim_text=text))

    def test_rationale_beside_an_empty_register(self):
        """Q1135"""
        claim = dict(self.claim, claim_id="C-0001", artifact_ids="", status="Possible")
        self.artifacts = []
        self.people(dict(person_id="P-0001", living_status="deceased"))
        self.one("^C-0001: rationale cites A-0033", dict(claim, rationale="A-0033 confirms the day"))
        self.one("^C-0001: rationale cites R-0004", dict(claim, rationale="R-0004 gives the tie"))
        for text in ("The A-4 motorway cut the village", "microfilm A-0033 shows it", "fond R-9401, op. 1", "Rolka R-0033", "Плёнка A-0033", "R-9401 is no link"):
            with self.subTest(text=text):
                self.quiet(dict(claim, rationale=text))
        # Another numbering leaves C- to other things. An unreadable register gives one error.
        self.quiet(dict(claim, claim_id="CL-0001", rationale="C-0099 is a shelfmark"))
        self.check(dict(claim, rationale="A-0033 confirms the day"))
        (self.case / "artifact-register.csv").write_bytes("artifact_id\nЖ".encode("cp1251"))
        result = audit.audit_case(self.case)
        self.assertEqual((len(result["errors"]), result["warnings"]), (1, []))

    def test_same_image_name_in_two_folders(self):
        """Q1148"""
        for name in ("book-a/001.jpg", "book-a/002.jpg", "book-b/001.jpg", "book-b/002.jpg", "book-b/003.jpg"):
            path = self.case / "sources" / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"scan")

        def covered(*rows):
            (self.case / "scan-log.jsonl").write_text("".join(json.dumps(dict(unit=unit, image=image, note=note)) + "\n" for unit, image, note in rows), encoding="utf-8")
            self.quiet()
            return [name[8:] for name in self.summary()["files_in_scan_log"]]

        self.assertEqual(covered(("Book A", "001", "sources/book-a/001.jpg")), ["book-a/001.jpg"])
        self.assertEqual(covered(("Book A", "001", "")), [])
        self.assertEqual(covered(("Book A", "003", "")), ["book-b/003.jpg"])
        self.assertEqual(covered(("Book A", "001", "sources/book-a/001.jpg"), ("Book A", "002", ""), ("Book A", "003", "")), ["book-a/001.jpg", "book-a/002.jpg"])
        self.assertEqual(covered(("Book A", "001", ""), ("Book B", "002", "sources/book-b/001.jpg")), ["book-b/001.jpg", "book-b/002.jpg"])
        self.assertEqual(covered(("Book A", "9", "all in sources/book-a/")), ["book-a/001.jpg", "book-a/002.jpg"])
        # A registered file with the same name counts as another folder.
        self.artifacts[0]["source_url_or_path"] = "sources/book-a/001.jpg"
        self.assertEqual(covered(("Book A", "001", "")), [])
        self.assertEqual(covered(("Book A", "001", "sources/book-a/001.jpg")), [])

    def test_not_inside_a_locator(self):
        """Q846"""
        def errors(tag):
            return audit.audit_markdown_report(f"[C-1: {tag}]", {}, {"C-1": "Proven"}, [])[0]

        for tag in ("Proven, act 42 (not 43)", "Proven (act 42, not 43)", "Proven, p. 3, not p. 4", "Proven, akt 42 (nie 43)", "Proven, акт 42 (не 43)", "Proven, Akt 42 (nicht 43)",
                    "Proven, f. 5 (formerly f. 7)", "Proven, act 42, now no. 43"):
            with self.subTest(tag=tag):
                self.assertEqual(errors(tag), [])
                self.assertEqual(errors(tag.replace("Proven", "Probable")), ["final-report.md:1: C-1 is 'Probable' in report, but 'Proven' in register"])
        for tag in ("Proven, not yet", "Proven (not 43)", "Proven, act 42, but not certain", "Proven, act 42 (not proven)", "Proven, act 42, not in 1879", "Proven, act 42, now Probable",
                    "Proven, act 42 (if 43 fits)", "Proven, act 42?", "Proven, акт 42, не точно"):
            with self.subTest(tag=tag):
                self.assertEqual(errors(tag), ["final-report.md:1: C-1 has an unrecognized inline status"])


class TestSpeed(Case):
    def test_new_patterns_are_fast(self):
        for unit in ("a", " ", "1", "-", ".", ";", ",", "(", "*", "A-1 ", "A-1; ", "about ", "sources/", "scan=", "; scan=", "A-9 ", "a. ", "R-1, ", "box ", "\n", "ё", "indirect proof: "):
            text = unit * (30_000 // len(unit))
            start = time.process_time()
            audit.unnamed_contrary(text, ["A-1", "A-2"])
            audit.about_years(text)
            audit.about_years("about " + text)
            audit.one_line(text, {"A-1"})
            audit.audit_markdown_report(f"[C-1: Proven, 4 {text}]\n[C-1: {text}]", {}, {"C-1": "Proven"}, [])
            audit.shows_distinct_entries("A-1 " + text, ["A-1", "A-2"])
            audit.path_links("### R-1 " + text, "R-1", {"R-1": {}, "R-2": {}})
            audit.INDIRECT_PROOF_RE.match(text)
            audit.SCAN_PATH_RE.findall(text)
            audit.unknown_ids(text, {"A-": {"A-1"}}, in_register=True)
            audit.RESULT_REMARK_RE.match(text)
            (self.case / "scan-log.jsonl").write_text(json.dumps(dict(image="1", note=text)), encoding="utf-8")
            audit.in_scan_log(["sources/a/1.jpg"], self.case)
            self.assertLess(time.process_time() - start, 1.5, unit)

if __name__ == "__main__":
    unittest.main()
