"""Audit fictional registers and reports for the eleventh review."""
import hashlib
import io
import json
import time
import unittest
from contextlib import redirect_stderr
from datetime import datetime, timezone

from scripts import evidence_audit as audit
from tests.test_evidence_audit_round10 import Case as BaseCase


class Case(BaseCase):
    def report(self, text, name="final-report.md"):
        (self.case / name).write_text(text, encoding="utf-8")

    def summary(self, *args):
        return json.loads(self.run_text("--json", *args)[1])["summary"]


class TestCropNotes(Case):
    def test_crop_note_that_hides_a_login(self):
        """Q981"""
        scan = self.case / "sources/s.jpg"
        scan.write_bytes(b"scan")
        (self.case / "crops").mkdir()

        def crop(locator, saved):
            self.write("artifact-region.csv", dict(region_id="X-1", artifact_id="A-1", image_path="sources/s.jpg", box="0,0,1,1", locator=locator))
            (self.case / "crops/X-1.json").write_text(json.dumps(dict(
                artifact_id="A-1", image_path="sources/s.jpg", box=[0, 0, 1, 1], rotation=0, locator=saved,
                image_sha256=hashlib.sha256(b"scan").hexdigest())), encoding="utf-8")

        raw, hidden = "https://ex.org/r?id=1&token=abcSECRET", "https://ex.org/r?id=1&token=[hidden]"
        for locator, saved in ((raw, hidden), (raw, raw), (hidden, raw), ("f. 3, act 12", "f. 3, act 12"), ("арк. 5", "арк. 5"),
                               ("strona 7, akt 2", "strona 7, akt 2"), ("Bl. 4", "Bl. 4"), ("https://ada:SECRET@ex.org/3", "https://[hidden]@ex.org/3")):
            with self.subTest(locator=locator, saved=saved):
                crop(locator, saved)
                self.quiet()
        for locator, saved in ((raw.replace("id=1", "id=2"), hidden), ("f. 3, act 12", "f. 3, act 13"), (raw, "f. 3")):
            with self.subTest(locator=locator, saved=saved):
                crop(locator, saved)
                self.assertNotIn("SECRET", self.one("^X-1: the saved crop differs"))


class TestProof(Case):
    def test_child_of_and_other_unchecked_types(self):
        """Q1032"""
        for value in ("child", "children", "spouses", "partner", "partner of", "Child_of", "child-of"):
            with self.subTest(value=value):
                self.ties(dict(relationship_type=value))
                text = self.one("^R-1: relationship_type.*did not check this link.*parent-of.*spouse-of")
                self.assertEqual("swap the two people" in text, value.casefold().startswith("child"))
        for value in ("parent-of", "spouse-of", "spouse", "godchild-of", "stepchild-of", "dziecko", "ребёнок", "дитина", "Kind von", "business-partner"):
            with self.subTest(value=value):
                self.ties(dict(relationship_type=value))
                self.quiet()
        # A child-of row beside its parent-of row hides nothing. Without that row it does.
        self.ties({}, dict(relationship_type="child-of", person_a_id="P-2", person_b_id="P-1"))
        self.quiet()
        self.ties({}, dict(relationship_type="child-of", person_a_id="P-1", person_b_id="P-2"))
        self.one("^R-2: relationship_type")
        # A disproven parent-of row checks nothing.
        self.ties(dict(status="Disproven"), dict(relationship_type="child-of", person_a_id="P-2", person_b_id="P-1"))
        self.assertEqual(len([w for w in self.check()[1] if w.startswith("R-2: relationship_type")]), 1)
        self.ties(dict(relationship_type="child-of"), dict(relationship_type="spouses"))
        self.assertEqual([w[:4] for w in self.check()[1]], ["R-1:", "R-2:"])

    def test_rejected_lead_without_a_group(self):
        """Q1030"""
        def lead(**change):
            self.artifacts[2] = dict(dict(artifact_id="A-3", directness="lead-only", status="lead-only"), **change)

        for value in ("rejected: namesake", "Excluded", "rejected"):
            for directness in ("lead-only", "direct"):
                with self.subTest(value=value):
                    lead(status=value, directness=directness)
                    self.quiet()
                    self.assertEqual(self.summary()["uncited_leads_without_group"], [])
        for value in ("verified", "rejected pages checked", "not rejected", "zweryfikowany", "проверено", "перевірено", "geprüft"):
            with self.subTest(value=value):
                lead(status=value, directness="direct")
                self.one("^A-3: missing independence_group")
        lead(status="rejected: namesake")
        self.one("^A-3: missing", dict(self.claim, contradicting_artifact_ids="A-3", status="Possible"))
        lead()
        self.quiet()
        self.assertEqual(self.summary()["uncited_leads_without_group"], ["A-3"])

    def test_links_that_name_a_merged_person(self):
        """Q1031"""
        def people(status, other=""):
            self.people(dict(person_id="P-1", living_status="deceased"), dict(person_id="P-2", living_status="deceased", candidate_status=status),
                        dict(person_id="P-3", living_status="deceased"), dict(person_id="P-4", living_status="deceased", candidate_status=other))

        tie = dict(person_a_id="P-2", person_b_id="P-3")
        people("merged into P-1")
        self.ties(tie)
        self.one("^R-1: .*P-2.*merged.*P-1")
        self.ties(dict(tie, status="Disproven"))
        self.quiet()
        self.ties()
        self.one("^C-1: .*P-2.*merged.*P-1", dict(self.claim, subject_person_ids="P-2"))
        for change in (dict(status="Disproven"), dict(status="Possible"), dict(subject_person_ids="P-1;P-2"), dict(claim_text="P-2 is the same man as P-1")):
            with self.subTest(change=change):
                self.quiet(dict(dict(self.claim, subject_person_ids="P-2"), **change))
        self.events(("P-2", "baptism", "1880", "", "1880"))
        self.one("^E-1: .*P-2.*merged")
        self.events()
        for status in ("", "merged from P-1", "merged with records of P-1", "accepted", "candidate", "not merged", "scalony", "объединён", "об'єднано",
                       "zusammengeführt", "rejected the merge with P-1", "excluded from the short list"):
            with self.subTest(status=status):
                people(status)
                self.ties(tie)
                self.quiet(dict(self.claim, subject_person_ids="P-2"))
        # An excluded namesake can have facts of his own, but no tie to the family. Two faults stay apart.
        people("merged into P-1", "excluded")
        self.ties(tie, dict(person_a_id="P-4", person_b_id="P-3", biological_legal_household="legal"))
        self.assertEqual([w[:4] for w in self.check(dict(self.claim, subject_person_ids="P-4"))[1]], ["R-1:", "R-2:"])

    def test_chain_behind_a_shortfall(self):
        """Q320"""
        self.artifacts[1]["independence_group"] = "X"
        self.one(r"^C-1: .*fewer than 2 independent chains \(found 1\).*A-1, A-2")
        text = self.one("^C-1: .*A-1, A-2", dict(self.claim, artifact_ids="A-1;A-2;A-1"))
        self.assertNotIn("A-3", text)
        self.write("event-register.csv", dict(event_id="E-1", person_ids="P-1", event_type="birth", artifact_ids="A-1;A-2", status="Proven"))
        self.ties(dict(relationship_type="spouse-of"))
        warnings = self.check(dict(self.claim, artifact_ids="A-1;A-3"))[1]
        self.assertEqual(sorted(w[:4] for w in warnings), ["E-1:", "R-1:"])
        for text in warnings:
            self.assertIn("A-1, A-2", text)
        self.write("event-register.csv")
        self.ties()
        self.quiet(dict(self.claim, artifact_ids="A-1;A-3"))
        self.quiet(dict(self.claim, status="Probable"))


class TestDates(Case):
    def test_old_style_in_other_words(self):
        """Q1034"""
        for calendar in ("ст. ст.", "ст.ст.", "юл.", "по старому стилю", "за старим стилем", "по юлианскому календарю", "kalendarz juliański", "st. st.",
                         "według starego stylu", "juliaans", "giuliano", "calendario giuliano", "calendario juliano", "juliánský", "Julian"):
            with self.subTest(calendar=calendar):
                self.events(("P-1", "baptism", "2 June 1879", calendar, "1879-06-02"))
                self.one("^E-1: calendar is Julian.*1879-06-14")
                self.events(("P-1", "baptism", "2 June 1879", calendar, "1879-06-14"))
                self.quiet()
        for calendar in ("kalendarz gregoriański", "н. ст.", "по новому стилю", "nowy styl", "neuer Stil", "нов. ст.", "ст. ст. / н. ст.", "stary styl i nowy styl",
                         "unknown", "St. Stephen", "июль", "lipiec", "not Julian", "Hebrew", "calendario gregoriano"):
            with self.subTest(calendar=calendar):
                self.events(("P-1", "baptism", "2 June 1879", calendar, "1879-06-02"))
                self.quiet()
        self.events(("P-1", "baptism", "2 June 1879", "ст. ст.", "1897-06-14"))
        self.one("^E-1: .*another year")

    def test_words_for_birth_and_death_in_more_languages(self):
        """Q1035"""
        for use, words in (("birth", "nascita nacimiento nascimento Födelse fødsel geboorte narození narodziny"),
                           ("death", "morte muerte defunción óbito död død overlijden úmrtí")):
            for kind in words.split():
                with self.subTest(kind=kind):
                    self.events(("P-1", kind, "1880", "", "1880"))
                    self.one(f"^E-1: .*event_type.*Write {use}")
        for kind in ("battesimo", "bautismo", "dop", "dåp", "doop", "křest", "chrzest", "sepoltura", "nacimiento de un hijo", "matrimonio", "Totenschein"):
            with self.subTest(kind=kind):
                self.events(("P-1", kind, "1880", "", "1880"))
                self.quiet()
        self.events(("P-1", "nascita", "1880", "", "1880"), ("P-1", "morte", "1870", "", "1870"))
        self.assertEqual([w[:4] for w in self.check()[1]], ["E-1:", "E-2:"])

    def test_spreadsheet_dates(self):
        """Q840"""
        def errors(*days):
            self.events(*(("P-1", "baptism", "4 December 1905", "", day) for day in days))
            return self.check()[0]

        for day in ("Apr-05", "4/12/1905", "04.12.1905", "4-Dec-05", "12-1905"):
            with self.subTest(day=day):
                found = errors(day)
                self.assertEqual(len(found), 1)
                self.assertRegex(found[0], f"^E-1: date_sorted '{day}'.*YYYY-MM-DD.*column as text.*date_as_written")
        found = errors("1905-02-30")
        self.assertEqual(len(found), 1)
        self.assertRegex(found[0], "^E-1: date_sorted '1905-02-30' .*YYYY-MM-DD")
        self.assertNotIn("spreadsheet", found[0])
        for day in ("1905", "1905-12", "1905-12-04", ""):
            self.assertEqual(errors(day), [])
        self.assertEqual([e[:4] for e in errors("Apr-05", "4/12/1905")], ["E-1:", "E-2:"])
        self.assertLess(len(errors("x" * 5_000)[0]), 300)

    def test_baptism_before_birth_and_burial_before_death(self):
        """Q951"""
        def pair(kind, day, base, base_day, *status):
            self.events(("P-1", kind, "x", "", day, *status), ("P-1", base, "x", "", base_day))

        for kind, day, base, base_day in (("baptism", "1879-03-10", "birth", "1879-03-15"), ("Christening", "1878", "birth", "1879-03-15"),
                                          ("burial", "1940-01-01", "death", "1940-02-01"), ("burial", "1939-12", "death", "1940")):
            with self.subTest(kind=kind, day=day):
                pair(kind, day, base, base_day)
                self.one(f"^P-1: {kind.casefold()} event E-1.*before {base} event E-2.*Review")
        for kind, day, base, base_day in (
            ("baptism", "1879-03-15", "birth", "1879-03-15"), ("baptism", "1879-03-20", "birth", "1879-03-15"), ("baptism", "1879", "birth", "1879-03-15"),
            ("baptism", "1879-03", "birth", "1879-03-15"), ("burial", "1940-02-03", "death", "1940-02-01"), ("burial", "1940", "death", "1940-02-01"),
            ("burial", "1870", "birth", "1879"), ("baptism", "", "birth", "1879"), ("chrzest", "1870", "birth", "1879"), ("baptism of a child", "1870", "birth", "1879")):
            with self.subTest(kind=kind, day=day):
                pair(kind, day, base, base_day)
                self.quiet()
        pair("baptism", "1870", "birth", "1879", "Disproven")
        self.assertFalse([w for w in self.check()[1] if "before" in w])
        self.events(("P-1;P-2", "baptism", "x", "", "1850"), ("P-1", "birth", "x", "", "1879"))
        self.quiet()
        self.events(("P-1", "baptism", "x", "", "1870"), ("P-1", "birth", "x", "", "1879"), ("P-1", "burial", "x", "", "1930"), ("P-1", "death", "x", "", "1940"))
        self.assertEqual(len(self.check()[1]), 2)

    def test_double_dates(self):
        """Q1033"""
        for written, right, julian in (
            ("5/17 May 1879", "1879-05-17", "1879-05-05"), ("2/14 June 1879", "1879-06-14", "1879-06-02"), ("2 (14) June 1879", "1879-06-14", "1879-06-02"),
            ("24 апреля (6 мая) 1879 г.", "1879-05-06", "1879-04-24"), ("24 kwietnia/6 maja 1879", "1879-05-06", "1879-04-24"),
            ("24.04/06.05.1879", "1879-05-06", "1879-04-24"), ("20 января (2 февраля) 1905", "1905-02-02", "1905-01-20"), ("17/5 May 1879", "1879-05-17", "1879-05-05"),
            ("20. Februar/4. März 1879", "1879-03-04", "1879-02-20"), ("2 [14] червня 1879", "1879-06-14", "1879-06-02")):
            with self.subTest(written=written):
                self.events(("P-1", "baptism", written, "Julian", right))
                self.quiet()
                self.events(("P-1", "baptism", written, "Julian", julian))
                self.one(f"^E-1: .*Julian.*{julian}.*{right}")
        self.events(("P-1", "baptism", "5/3/1879", "Julian", "1879-03-05"))
        self.one("1879-03-17")
        self.events(("P-1", "baptism", "5/17/1879", "Julian", "1879-05-17"))
        self.one("1879-05-29")

    def test_wrong_calendar_shift(self):
        """Q931"""
        for written, day, right in (("15 March 1879", "1879-03-28", "1879-03-27"), ("15 March 1879", "1879-03-03", "1879-03-27"), ("15.03.1879", "1879-03-28", "1879-03-27"),
                                    ("15 марта 1879 г.", "1879-03-26", "1879-03-27"), ("15 marca 1905", "1905-03-27", "1905-03-28"),
                                    ("25 December 1879", "1880-01-07", "1880-01-06"), ("15. März 1779", "1779-03-27", "1779-03-26")):
            with self.subTest(written=written, day=day):
                self.events(("P-1", "baptism", written, "Julian", day))
                self.one(f"^E-1: .*Julian.*{day}.*{right}")
        for written, day in (
            ("15 March 1879", "1879-03-27"), ("15 марта 1879", "1879-03-27"), ("15 marca 1905", "1905-03-28"), ("15/27 March 1879", "1879-03-28"),
            ("15 March 1879", "1879-04-02"), ("after 15 March 1879", "1879-03-28"), ("1 March 1900", "1900-03-14"), ("28 February 1900", "1900-03-12"),
            ("29 February 1900", "1900-03-13"), ("lat 15, akt z 1879", "1879-03-28"), ("15 March 1879, act 7", "1879-03-28"), ("10 February 1720", "1721-02-21")):
            with self.subTest(written=written, day=day):
                self.events(("P-1", "baptism", written, "Julian", day))
                self.quiet()
        self.events(("P-1", "baptism", "15 March 1879", "", "1879-03-28"))
        self.quiet()


class TestFiles(Case):
    def test_missing_file_with_a_blank_hash(self):
        """Q1036: an older test pins silence in the warnings, so this is a note."""
        def noted():
            self.quiet()
            code, out = self.run_text("--strict")
            self.assertEqual(code, 0)
            found = self.summary()["notes"]
            for text in found:
                self.assertIn(f"  - {text}\n", out)
            return found

        for path in ("sources/act99.jpg", "photos/ada.png", "sources/book.pdf#page=3", "sources/Act 99.jpg"):
            with self.subTest(path=path):
                self.artifacts[0]["source_url_or_path"] = path
                self.assertEqual([n.split(". Check")[0] for n in noted()], [f"A-1: {path} not found in the case folder"])
        for path in ("album, box 2", "sources/album, box 2", "https://ex.org/act99.jpg", "", "?", "teczka 4", "ф. 1, оп. 2", "sources/a.jpg, sources/b.jpg",
                     "sources", "Karton 3/Akte 4", "books/a.pdf", "papers.pdf", "sources/scans*.jpg", "../elsewhere/a.jpg"):
            with self.subTest(path=path):
                self.artifacts[0]["source_url_or_path"] = path
                self.assertEqual(noted(), [])
        (self.case / "sources/act99.jpg").write_bytes(b"scan")
        self.artifacts[0]["source_url_or_path"] = "sources/act99.jpg"
        self.assertEqual(noted(), [])
        (self.case / "sources").rename(self.case / "lost")
        self.assertRegex(" ".join(noted()), "A-1: sources/act99.jpg not found")
        (self.case / "lost").rename(self.case / "sources")
        for artifact in self.artifacts[:2]:
            artifact["source_url_or_path"] = f"sources/{artifact['artifact_id']}.jpg"
        self.artifacts[1]["sha256"] = "a" * 64
        self.one("^A-2: .*not found")
        self.assertRegex(" ".join(self.summary()["notes"]), "^A-1: sources/A-1.jpg not found")

    def test_path_with_a_home_folder(self):
        """Q1038: an older test pins silence in the warnings for a Windows path, so that one is a note."""
        for path in ("/Users/anna.nowak/case/sources/a.jpg", "C:\\Users\\Anna Nowak\\a.jpg", "file:///Users/anna/a.jpg", "/home/anna/a.jpg",
                     "file:///C:/Users/Anna%20Nowak/a.jpg", "c:/users/anna/a.jpg"):
            with self.subTest(path=path):
                self.artifacts[0].update(source_url_or_path=path, sha256="a" * 64)
                errors, warnings = self.check()
                found = warnings + self.summary()["notes"]
                self.assertEqual((errors, len(found), len(warnings)), ([], 1, 0 if path[1] == ":" else 1))
                self.assertRegex(found[0], "^A-1: source_url_or_path.*home folder.*sources/a.jpg")
                self.assertNotRegex(found[0], "(?i)anna")
        self.artifacts[0]["source_url_or_path"] = "file:///Users/anna/a.jpg?token=SECRET#SECRET"
        self.assertNotIn("SECRET", self.one("^A-1: source_url_or_path.*sources/a.jpg"))
        for path in ("https://ex.org/Users/anna/a.jpg", "https://ex.org/home/anna/a.jpg", "/Users/Shared/a.jpg", "C:\\Users\\Public\\a.jpg", "/Volumes/Archive/a.jpg",
                     "D:\\Skany\\a.jpg", "home/anna/a.jpg", "Users guide, page 3", "dom rodzinny", "домашний архив"):
            with self.subTest(path=path):
                self.artifacts[0].update(source_url_or_path=path, sha256="")
                self.quiet()
        self.artifacts[0]["source_url_or_path"] = self.artifacts[1]["source_url_or_path"] = "/Users/anna/a.jpg"
        self.assertEqual([w[:4] for w in self.check()[1]], ["A-1:", "A-2:"])
        self.artifacts[0]["source_url_or_path"] = self.artifacts[1]["source_url_or_path"] = ""
        self.write("artifact-region.csv", dict(region_id="X-1", artifact_id="A-1", image_path="/Users/anna/a.jpg", box="0,0,1,1", locator="f. 3"))
        self.assertEqual(len([w for w in self.check()[1] if w.startswith("X-1: image_path") and "home folder" in w]), 1)

    def test_files_that_no_row_names(self):
        """Q1037"""
        def left():
            self.quiet()
            code, out = self.run_text("--strict")
            self.assertEqual(code, 0)
            found = self.summary()["files_without_register_row"]
            self.assertEqual("no register row names" in out, bool(found))
            return found, out

        for name in ("sources/act75.jpg", "sources/act77.jpg", "photos/Żak 1.jpg", "sources/.DS_Store", "sources/manual/1.json", "sources/gwar/1.json",
                     "sources/book/p1.jpg", "sources/act75.txt", "sources/act80.jpg", "sources/act81.jpg", "photos/Thumbs.db"):
            path = self.case / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"scan")
        self.artifacts[0].update(source_url_or_path="sources/act75.jpg#x", access_notes="snapshot=sources/act80.jpg")
        self.artifacts[1].update(source_url_or_path="sources\\book", reliability_notes="Second copy: act81.jpg.")
        self.artifacts[2].update(source_url_or_path="photos/Żak 1.jpg")
        found, out = left()
        self.assertEqual(found, ["sources/act77.jpg"])
        (self.case / "sources/act75.pdf").write_bytes(b"another scan")
        self.assertEqual(left()[0], ["sources/act75.pdf", "sources/act77.jpg"])
        (self.case / "sources/act75.pdf").unlink()
        self.assertRegex(out, r"no register row names: 1 \(sources/act77\.jpg\)\.")
        self.write("artifact-region.csv", dict(region_id="X-1", artifact_id="A-1", image_path="sources/act77.jpg", box="0,0,1,1", locator="f. 3"))
        self.assertEqual(left()[0], [])
        for n in range(7):
            (self.case / f"sources/new{n}.jpg").write_bytes(b"scan")
        found, out = left()
        self.assertEqual(len(found), 7)
        self.assertRegex(out, r"names: 7 \(sources/new0\.jpg, .*new4\.jpg and 2 more\)")


class TestPrivacy(Case):
    def listed(self, text, *people, name="final-report.md"):
        self.people(*(dict(person_id=f"P-{n}", living_status="living", preferred_label=label) if isinstance(label, str) else label
                      for n, label in enumerate(people, 1)))
        for old in ("final-report.md", "report.html"):
            (self.case / old).unlink(missing_ok=True)
        self.report(text, name)
        self.quiet()
        return [entry.split()[0] for entry in self.summary()["people_to_review_in_report"]]

    def test_names_without_diacritics(self):
        """Q1046"""
        people = "Пётр Семёнов", "Józef Wójcik", "Łucja Żak", "Jürgen Müller", "Søren Đurić"
        self.assertEqual(self.listed("Петр Семенов. Jozef Wojcik. Lucja Zak. Jurgen Muller. Soren Duric.", *people), ["P-1", "P-2", "P-3", "P-4", "P-5"])
        self.assertEqual(self.listed("ПЕТР СЕМЕНОВ, WOJCIK Jozef", *people), ["P-1", "P-2"])
        self.assertEqual(self.listed("Józef Wójcik", "Jozef Wojcik"), ["P-1"])
        for text in ("Петров Семен", "Jozefa Wojcik", "Lucja Zakowska", "Jurgen Mullerin", "Петра Семенова", "Łucja"):
            with self.subTest(text=text):
                self.assertEqual(self.listed(text, *people), [])
        self.assertEqual(self.listed("Osoba żyjąca. Живой человек.", "osoba żyjąca", "живой человек"), [])

    def test_short_forms_of_names(self):
        """Q1029"""
        people = "Anna Maria Nowak", "Мельник Иван Петрович", "Anna Kowalska née Nowak", "Dr. Piotr Mazur"
        for text, listed in (("Interview with Anna Nowak, 2026.", "P-1"), ("Иван Мельник", "P-2"), ("Иван Петрович Мельник", "P-2"), ("Мельник Иван", "P-2"),
                             ("Interview with Anna Kowalska", "P-3"), ("Piotr Mazur", "P-4"), ("NOWAK Anna", "P-1"), ("Mazur, Piotr", "P-4"),
                             ("ANNA NOWAK", "P-1")):
            with self.subTest(text=text):
                self.assertEqual(self.listed(text, *people), [listed])
        for text in ("Jan Nowak", "Anna Maria", "Maria Nowak", "Иван Петрович", "Мельник Иван Сидорович", "Мельник, Иван Сидорович", "Anna", "Mazur", "Dr. Mazur",
                     "Anna Nowakowska", "Иван Сидорович Мельник"):
            with self.subTest(text=text):
                self.assertEqual(self.listed(text, *people), [])
        for label, text in (("Nowak, Anna Maria", "Anna Nowak"), ("Anna Kowalska z d. Nowak", "Anna Kowalska"), ("Anna Kowalska z domu Nowak", "Kowalska Anna"),
                            ("Анна Ковальская (урожд. Мельник) вдова", "Анна Ковальская"), ("Анна Ковальская урожд. Мельник", "Анна Ковальская"),
                            ("Ганна Іванівна Мельник", "Ганна Мельник"), ("Мельник Ганна Іванівна", "Ганна Мельник"), ("Prof. Dr. Eva Maria Stein geb. Berg", "Eva Stein"),
                            ("Jan Maria van der Berg", "Jan van der Berg"), ("Anna M. Nowak", "Anna Nowak"), ("mgr inż. Jan Żak", "Jan Zak")):
            with self.subTest(label=label):
                self.assertEqual(self.listed(text, label), ["P-1"])
        for label, text in (("Jan van der Berg", "Jan Berg"), ("Living Anna Nowak", "Anna Nowak"), ("Анна І", "Том І Анна"), ("Dr. Mazur", "Mazur"), ("Anna née Nowak", "Anna")):
            with self.subTest(label=label):
                self.assertEqual(self.listed(text, label), [])

    def test_names_in_links(self):
        """Q1047"""
        for text in ("![x](photos/Anna_Nowak_2020.jpg)", "[audio](sources/Interview%20Anna%20Nowak.mp3)", "[x](<photos/Anna Nowak.jpg>)", "![[photos/anna-nowak.jpg]]",
                     "[x](Nowak_Anna.pdf)", "[x]: photos/Anna_Nowak.jpg", '<img src="photos/Anna_Nowak.jpg">'):
            with self.subTest(text=text):
                self.assertEqual(self.listed(text, "Anna Nowak"), ["P-1"])
        for text in ('<img src="photos/Anna_Nowak_2020.jpg" alt="portrait">', '<a href="sources/Interview%20Anna%20Nowak.mp3">x</a>',
                     '<meta name="description" content="Family of Anna Nowak"><p>x</p>', '<meta property="og:title" content="Anna Nowak">'):
            with self.subTest(text=text):
                self.assertEqual(self.listed(text, "Anna Nowak", name="report.html"), ["P-1"])
        for text in ("[x](https://ex.org/Anna_Nowak.jpg)", "![x](photos/Joanna_Nowak.jpg)", "![x](photos/Anna_Nowakowska.jpg)", "![Anna](photos/Nowak.jpg)", "[x](a.jpg) Nowak"):
            with self.subTest(text=text):
                self.assertEqual(self.listed(text, "Anna Nowak"), [])
        for text in ('<img src="https://ex.org/Anna_Nowak.jpg">', '<img src="data:image/png;base64,Anna_Nowak">', '<meta name="viewport" content="Anna Nowak">',
                     '<img src="Anna.jpg"><img src="Nowak.jpg">', "<img src>"):
            with self.subTest(text=text):
                self.assertEqual(self.listed(text, "Anna Nowak", name="report.html"), [])
        self.assertEqual(self.listed("![x](photos/Eva_Mill-Berg.jpg)", "Eva Mill-Berg"), ["P-1"])

    def test_living_person_with_an_old_birth_or_a_death(self):
        """Q1049"""
        year = datetime.now(timezone.utc).year

        def person(**fields):
            self.people(dict(dict(person_id="P-1", living_status="living", preferred_label="Jan Nowak"), **fields))

        for fields, pattern in ((dict(birth_estimate="1850", death_estimate="1912"), "living_status.*death_estimate.* gives a year"), (dict(death_estimate="12 May 1912"), "death_estimate"),
                                (dict(death_estimate="zm. ok. 1912"), "death_estimate"), (dict(birth_estimate="1850"), "living_status.*birth_estimate.* over 110 years ago"),
                                (dict(birth_estimate="ok. 1850-1855"), "birth_estimate"), (dict(birth_estimate="5 мая 1850"), "birth_estimate")):
            with self.subTest(fields=fields):
                person(**fields)
                self.assertNotRegex(self.one(f"^P-1: .*{pattern}"), "Nowak|1850|1912")
        for fields in (dict(death_estimate=""), dict(death_estimate="?"), dict(death_estimate="after 2020"), dict(death_estimate="po 2020"), dict(death_estimate="после 2020"),
                       dict(death_estimate="після 2020"), dict(death_estimate="nach 2020"), dict(death_estimate="alive in 2020"), dict(death_estimate="nie żyje? brak danych"),
                       dict(birth_estimate=str(year - 105)), dict(birth_estimate="after 1850"), dict(birth_estimate="1900-20"), dict(birth_estimate="1850-1950"),
                       dict(living_status="deceased", death_estimate="1912"), dict(living_status="unknown", birth_estimate="1850"), dict(birth_estimate="1850s-1950s")):
            with self.subTest(fields=fields):
                person(**fields)
                self.quiet()
        self.people(dict(person_id="P-1", living_status="living", death_estimate="1912"), dict(person_id="P-2", living_status="living", birth_estimate="1850"))
        self.assertEqual([w[:4] for w in self.check()[1]], ["P-1:", "P-2:"])


class TestReports(Case):
    def setUp(self):
        super().setUp()
        self.claims = dict(self.claim, status="Probable"), dict(claim_id="C-2", status="Probable", artifact_ids="A-1")

    def errors(self, text, name="final-report.md", *args):
        self.report(text, name)
        self.assertEqual(self.check(*self.claims)[1], [])
        return json.loads(self.run_text("--json", *args)[1])["errors"]

    def test_unknown_ids_in_html(self):
        """Q1044"""
        found = self.errors("<p>x</p>\n<p>Jan [C-1: Probable] and [C-9: Proven], A-77, P-5, P-9.</p>", "report.html")
        self.assertEqual(found, [f"report.html:2: cites {i}, which does not exist in registers" for i in ("A-77", "C-9", "P-9")])
        self.assertEqual(self.errors("<p>[C-9: Proven] R-3</p>", "report.html"), ["report.html:1: cites C-9, which does not exist in registers"])
        # A bare C- or R- number in a family page can be a shelfmark, so it gets a line without an error.
        self.assertEqual(self.errors("<p>[C-1: Probable]</p>\n<p>R-3 and C-9</p>", "report.html"), [])
        self.assertEqual(self.summary()["unknown_ids_in_html_report"], ["C-9 (line 2)", "R-3 (line 2)"])
        self.assertRegex(self.run_text("--strict")[1], r"report\.html names .*registers do not hold: C-9 \(line 2\), R-3 \(line 2\)")
        for text in ("[C-1: Probable] P-1 A-3", "[C-1: Probable] fond R-9401, op. 1", "[C-1: Probable] https://ex.org/A-77", "[C-1: Probable] US-12 A4 C.9",
                     "[C-1: Probable] ГАРФ, фонд R-9401", "[C-1: Probable] zespół R-9401", "[C-1: Probable] Bestand R-9401", "[C-1: Probable] у фонді R-9401"):
            with self.subTest(text=text):
                self.assertEqual(self.errors(f"<p>{text}</p>", "report.html"), [])
                self.assertEqual(self.summary()["unknown_ids_in_html_report"], [])

    def test_other_reports_are_named(self):
        """Q947"""
        self.assertEqual(self.errors("[C-1: Probable] C-2"), [])
        self.assertNotIn("did not check", self.run_text()[1])
        self.assertEqual(self.summary()["other_reports"], [])
        for name in ("final-report-pl.md", "report-cousin.html", "notes.md"):
            self.report("[C-1: Proven]", name)
        code, out = self.run_text("--strict")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"(?m)^Other report files that the audit did not check: final-report-pl\.md, report-cousin\.html\.")
        self.assertEqual(self.summary()["other_reports"], ["final-report-pl.md", "report-cousin.html"])
        self.report("<p>Family page</p>", "report.html")
        self.assertNotIn("report.html,", self.run_text()[1])

    def test_joined_claims_in_one_tag(self):
        """Q945"""
        for text in ("[C-1 and C-2: Proven]", "[C-1 & C-2: Proven]", "[C-1/C-2: Proven]", "[C-1 / C-2, Proven]", "(C-1 and C-2: Proven)", "[**C-1** and **C-2**: Proven]",
                     "[C-1; C-2: Proven]", "[C-1 and\nC-2: Proven]"):
            with self.subTest(text=text):
                self.assertEqual([e.split(": ")[1].split()[0] for e in self.errors(text)], ["C-1", "C-2"])
                self.assertEqual(self.errors(text.replace("Proven", "Probable")), [])
        for text in ("[C-1 and C-2: two acts]", "[C-1/C-2: akta]", "[C-1 and the act: Proven]", "[C-1 and C-2]", "[C-1 & C-2: два акта]", "[C-1/C-2: дві книги]",
                     "[C-1 and C-2: zwei Akten]", "[act 1/2: Proven]"):
            with self.subTest(text=text):
                self.assertEqual(self.errors(text), [])

    def test_table_with_the_claim_in_a_later_column(self):
        """Q939"""
        head = "| Event | Status | Claim |\n|---|---|---|\n"
        for text in (head + "| born | Proven | C-1 |", head.replace("Status", "Grade") + "| born | **Proven** | `C-1` |", head + "| ur. 1880 | Proven | [C-1](#c) |",
                     "| Event | Claim | Status |\n|---|---|---|\n| born | C-1 | Proven |"):
            with self.subTest(text=text):
                self.assertEqual(self.errors(text), ["final-report.md:3: C-1 is 'Proven' in report, but 'Probable' in register"])
                self.assertEqual(self.errors(text.replace("Proven", "Probable")), [])
        self.assertEqual(len(self.errors(head + "| born | Proven | C-1 |\n| died | Possible | C-2 |")), 2)
        for text in (head + "| born | Proven | C-1, C-2 |", head + "| born, C-2 | Proven | C-1 |", head + "| born | Proven? | C-1 |", head + "| born | Proven → Probable | C-1 |",
                     head + "| born | udowodnione | C-1 |", head + "| род. | доказано | C-1 |", head + "| нар. | доведено | C-1 |", head + "| geb. | bewiesen | C-1 |",
                     head + "| born | Proven | see C-1 |", head.replace("Claim", "Basis") + "| born | Proven | C-1 |",
                     head.replace("Event", "Relationship") + "| Jan and Eva | Proven | C-1 |", head.replace("Status", "Living status") + "| x | Possible | C-1 |",
                     head.replace("Status", "Old status") + "| born | Proven | C-1 |"):
            with self.subTest(text=text):
                self.assertEqual(self.errors(text), [])
        (self.case / "final-report.md").unlink()
        page = "<table><tr><th>Event<th>Status<th>Claim</tr>\n<tr><td>born<td>Proven<td>C-1</tr></table>"
        self.assertEqual(self.errors(page, "report.html"), ["report.html:2: C-1 is 'Proven' in report, but 'Probable' in register"])

    def test_open_items_of_an_html_report(self):
        """Q946"""
        self.claims = self.claims[0], dict(claim_id="C-2", status="Unresolved")
        self.assertEqual(self.errors("<p>[C-1: Probable]</p>", "report.html"), [])
        code, out = self.run_text("--strict")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"Unresolved or disproven items that report\.html does not name: C-2 \(Unresolved\)")
        self.assertEqual(self.summary()["open_items_not_in_report"], ["C-2 (Unresolved)"])
        for text in ("<p>[C-1: Probable] C-2 is open.</p>", "<p>A family page without IDs.</p>"):
            self.assertEqual(self.errors(text, "report.html"), [])
            self.assertEqual(self.summary()["open_items_not_in_report"], [])
        # The research report decides when both exist.
        self.errors("<p>[C-1: Probable]</p>", "report.html")
        self.assertEqual(self.errors("[C-1: Probable] C-2"), [])
        self.assertEqual(self.summary()["open_items_not_in_report"], [])

    def test_another_report_file(self):
        """Q1045"""
        self.people(dict(person_id="P-1", living_status="living", preferred_label="Anna Nowak"))
        self.assertEqual(self.errors("[C-1: Probable] C-2"), [])
        text = "Anna Nowak, b. 1990.\n\n[C-1: Proven] A-77 [C–2: Probable]"
        for path in (self.case / "report-for-maria.md", self.case.parent / "copy \\1.md"):
            path.write_text(text, encoding="utf-8")
            code, out = self.run_text("--report", str(path))
            self.assertEqual(code, 1)
            self.assertIn(f"Report checked: {path.name}\n", out)
            self.assertIn(f"{path.name}:3: C-1 is 'Proven' in report", out)
            self.assertIn(f"{path.name}:3: cites A-77", out)
            self.assertIn(f"{path.name}:3: C–2 looks like C-2", out)
            self.assertNotIn("final-report.md", out)
            self.assertIn("P-1 (living)", out)
        page = self.case / "cousin.html"
        page.write_text("<p>Anna Nowak</p>\n<p>[C-1: Proven] A-77</p>", encoding="utf-8")
        code, out = self.run_text("--report", str(page))
        self.assertEqual(code, 1)
        self.assertIn("cousin.html:2: C-1 is 'Proven'", out)
        self.assertIn("cousin.html:2: cites A-77", out)
        self.assertIn("Report checked: cousin.html", out)
        self.assertNotIn("no report was checked", out)
        self.assertNotRegex(out, r"(?<!\w)report\.html")
        page.write_text("<p>Anna Nowak</p>", encoding="utf-8")
        code, out = self.run_text("--report", str(page))
        self.assertEqual(code, 0)
        self.assertIn("P-1 (living)", out)
        with redirect_stderr(io.StringIO()) as err:
            self.assertEqual(audit.main(["--case-dir", str(self.case), "--report", str(self.case / "none.md")]), 2)
        self.assertRegex(err.getvalue(), "none.md")
        self.assertEqual(self.run_text("--strict")[0], 0)
        self.assertIn("Report checked: final-report.md", self.run_text()[1])


class TestSearches(Case):
    def test_blocked_search_that_succeeded_later(self):
        """Q1052"""
        def left(*rows):
            self.write("search-log.csv", *(dict(dict(search_id=f"S-{n}", query='{"unit": "35/1"}', source_or_domain="Archive"), **row)
                                           for n, row in enumerate(rows, 1)))
            self.assertEqual(self.check()[0], [])
            return self.summary()["unfinished_searches"]

        blocked = dict(result_status="blocked", blocker="viewer fault", filters='{"key": "search_key=1"}')
        found = dict(result_status="found", artifact_ids="A-1", filters='{"key": "search_key=2"}')
        none = {"blocked": [], "partial": []}
        self.assertEqual(left(blocked, found), none)
        self.assertNotIn("Unfinished", self.run_text()[1])
        self.assertEqual(left(blocked, dict(result_status="not-found")), none)
        self.assertEqual(left(dict(result_status="partial"), blocked, found), none)
        for rows in ((found, blocked), (blocked, dict(found, query="other")), (blocked, dict(found, source_or_domain="Other")),
                     (blocked, dict(result_status="partial")), (dict(blocked, filters="1850-1860"), dict(found, filters="1870")),
                     (dict(blocked, query=""), dict(found, query="")), (blocked, dict(result_status="found elsewhere"))):
            with self.subTest(rows=rows):
                self.assertTrue(any("blocked" in r["result_status"] for r in rows))
                self.assertEqual(len(left(*rows)["blocked"]), 1)
        self.assertEqual(left(blocked, dict(blocked, query="x"), found)["blocked"], ["S-2"])
        def imported(coverage):
            return json.dumps(dict(captured_at="2026-01-02", coverage=coverage, key="search_key=1", sha256="a"), sort_keys=True)

        years = {"complete": False, "years": "1870-1880", "unresolved_pages": [7]}
        for later, count in (({"complete": True, "years": "1870-1880"}, 0), ({"complete": True, "years": "1890-1900"}, 1), ({"complete": True}, 1),
                             ({"complete": True, "years": "1870-1880", "pages": 9, "total_results": 4}, 0)):
            with self.subTest(later=later):
                self.assertEqual(len(left(dict(blocked, filters=imported(years)), dict(found, filters=imported(later)))["blocked"]), count)
        for first, second, count in (("2026-12-20", "2026-12-01T10:00:00Z", 1), ("2026-12-01T09:00:00Z", "2026-12-20", 0),
                                     ("2026-12-20T09:00:00Z", "2026-12-20", 0), ("", "2026-12-01", 0), ("20.12.2026", "2026-12-01", 1)):
            with self.subTest(first=first, second=second):
                self.assertEqual(len(left(dict(blocked, timestamp=first), dict(found, timestamp=second))["blocked"]), count)


class TestSpeed(Case):
    def test_new_patterns_are_fast(self):
        for unit in ("a", " ", "1", "/", "(", "[", "](", "[[", "C-1 and ", "C-1/", "5/1", "5 (", "по ", "st. ", "_", "%20", "a.jpg ", "\\", "C:\\Users\\", "née ", "van ", "ё", "|", " &"):
            text = unit * (30_000 // len(unit))
            start = time.process_time()
            audit.audit_markdown_report(f"[C-1{text}: Proven]\n[{text}\n| a | Status | Claim |\n| {text} | Proven | C-1 |", {}, {"C-1": "Probable"}, [])
            audit.julian_date_fault("Julian" + text, text, "1879-03-28")
            audit.julian_date_fault(text, text + " 1879", "1879-03-28")
            audit.named_labels(text + audit.link_names(text), [dict(person_id="P-1", preferred_label=f"Anna {text}", names_as_written=text)])
            audit.home_folder_file(text)
            audit.home_folder_file("/Users/" + text)
            audit.unregistered_files(self.case, [dict(reliability_notes=text)], [])
            self.assertLess(time.process_time() - start, 1.5, unit)


if __name__ == "__main__":
    unittest.main()
