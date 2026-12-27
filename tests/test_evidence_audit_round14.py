"""Audit fictional registers and reports for the fourteenth review."""
import json
import time
import unittest

from scripts import evidence_audit as audit
from tests.test_evidence_audit_round13 import Case as BaseCase


class Case(BaseCase):
    def warns(self, pattern, *claims):
        """Return the warnings that match the pattern."""
        return [w for w in self.check(*claims)[1] if audit.re.search(pattern, w)]


class TestSources(Case):
    def test_more_names_of_online_trees(self):
        """Q1343"""
        def kind(source_type, **more):
            for artifact in self.artifacts[:2]:
                artifact.update(dict(source_type=source_type, provenance_level="verified", originality="original"), **more)
            return dict(self.claim, artifact_ids="A-1", status="Probable")

        for word in ("user tree", "WikiTree", "Geni profile", "Geneanet", "árbol genealógico", "albero genealogico", "stamboom", "Ancestral File", "Geni.com",
                     "árbol familiar en línea", "Stamboom", "WikiTree page", "FamilySearch Ancestral File"):
            with self.subTest(word=word):
                self.one("^C-1: rests only on A-1, which the register describes as a family tree", kind(word))
        for word in ("parish register", "Geneanet copy", "Geneanet index", "register image on Geneanet", "FamilySearch", "Ancestry", "akt urodzenia", "метрическая книга",
                     "Kirchenbuch", "метрична книга", "profile of the village", "FamilySearch film", "file", "photo from a WikiTree profile", "ancestral home"):
            with self.subTest(word=word):
                self.quiet(kind(word))
        self.quiet(kind("Geneanet", originality="image-of-original"))


class TestProof(Case):
    def test_words_for_an_unknown_group(self):
        """Q1333"""
        words = ("unknown", "inconnu", "onbekend", "неизвестна", "not recorded", "Not-Recorded", "unassigned", "to check", "#N/A", "desconocido", "sconosciuto", "okänd", "TODO",
                 "pending", "NaN", "brak danych", "невідома", "zu prüfen")
        for word in words:
            with self.subTest(word=word):
                self.artifacts[1]["independence_group"] = word
                errors, warnings = self.check()
                self.assertEqual(errors, [])
                self.assertTrue([w for w in warnings if w.startswith("A-2: missing independence_group")])
                self.assertTrue([w for w in warnings if "fewer than 2 independent chains (found 1)" in w])
        for word in ("NA", "Checked register", "Unknown soldier file", "Pending cases of 1880", "Offenbach", "Todorov", "Brak nr 3", "неизвестные солдаты", "Nana", "G#1"):
            with self.subTest(word=word):
                self.artifacts[1]["independence_group"] = word
                self.quiet()

    def test_support_and_conflict_within_each_claim(self):
        """Q1132"""
        birth = dict(self.claim, artifact_ids="A-1;A-2", contradicting_artifact_ids="A-3", rationale="A-3 gives another year, because the informant guessed the age.")
        father = dict(claim_id="C-2", artifact_ids="A-1;A-3", status="Proven", rationale="Both name the father.")
        self.ties(dict(claim_ids="C-2;C-1", supporting_artifact_ids=""))
        self.assertEqual(self.check(birth, father)[0], [])
        self.assertEqual(self.warns("both supporting and contradicting|opposite readings", birth, father), [])
        # The claims stay apart also for two artifacts of one chain.
        self.artifacts.append(dict(self.artifacts[2], artifact_id="A-4", archival_reference="RGIA f.1 op.2 d.4"))
        self.assertEqual(self.warns("both supporting|opposite readings", birth, dict(father, artifact_ids="A-1;A-3;A-4")), [])
        self.events(("P-1", "birth", "1880", "", "1880"))
        self.write("event-register.csv", dict(event_id="E-1", person_ids="P-1", event_type="birth", claim_ids="C-1;C-2", status="Proven"))
        self.assertEqual(self.warns("both supporting", birth, father), [])
        self.events()
        # The row itself, and one claim alone, still count.
        self.ties(dict(claim_ids="C-2", supporting_artifact_ids="A-1;A-3", contradicting_artifact_ids="A-3"))
        self.assertEqual(len(self.warns("^R-1: review artifacts listed as both supporting and contradicting: A-3", birth, father)), 1)
        self.ties(dict(claim_ids="C-1;C-2", supporting_artifact_ids="", contradicting_artifact_ids="A-3"))
        self.assertEqual(len(self.warns("^R-1: review artifacts listed as both supporting and contradicting: A-3", birth, father)), 1)
        self.ties(dict(claim_ids="C-1", supporting_artifact_ids="A-3"))
        self.assertEqual(len(self.warns("^R-1: review artifacts listed as both supporting and contradicting: A-3", birth, father)), 1)
        self.ties(dict(claim_ids="C-1", supporting_artifact_ids=""))
        self.assertEqual(len(self.warns("^R-1: review artifacts listed as both", dict(birth, artifact_ids="A-1;A-3"), father)), 1)

    def test_person_named_in_claim_text(self):
        """Q1254"""
        self.people(dict(person_id="P-1", living_status="deceased", preferred_label="Jan Nowak"),
                    dict(person_id="P-2", living_status="deceased", preferred_label="Anna Nowak"),
                    dict(person_id="P-3", living_status="deceased", preferred_label="Jan Nowak"))
        self.events(("P-2", "birth", "1880", "", "1880"))
        for text in ("P-1 is the father of P-2", "Jan Nowak is the father of Anna Nowak", "Jan Nowak, father of Nowak, Anna", "P\u20112 is a child of P-1"):
            with self.subTest(text=text):
                self.quiet(dict(self.claim, subject_person_ids="P-1", claim_text=text))
        for text in ("P-1 was born in 1850", "Jan Nowak was a miller", "Jan is the father of Anna", "P-1 is the father of P-20", "Jan Nowak and Anna Nowakowska", ""):
            with self.subTest(text=text):
                self.one(r"^E-1: cites C-1 \(about P-1\)", dict(self.claim, subject_person_ids="P-1", claim_text=text))
        # A namesake of the subject proves nothing.
        self.events(("P-3", "birth", "1880", "", "1880"))
        self.one(r"^E-1: cites C-1 \(about P-1\)", dict(self.claim, subject_person_ids="P-1", claim_text="Jan Nowak was a miller"))
        self.events()
        self.ties(dict(person_a_id="P-3", person_b_id="P-2", claim_ids="C-1"))
        self.quiet(dict(self.claim, subject_person_ids="P-1", claim_text="Jan Nowak is an uncle of Anna Nowak"))


class TestDates(Case):
    def test_parent_far_above_the_usual_age(self):
        """Q1337"""
        def family(parent, child, kind="biological", *more):
            self.events(("P-1", "birth", parent, "", parent[-4:]), ("P-2", "birth", child, "", child[-4:]), *more)
            self.ties(dict(biological_legal_household=kind))

        family("1800", "1882")
        text = self.one(r"^R-1: birth events give P-1 as born 1800 \(E-1\) and P-2 as born 1882 \(E-2\), so the parent was over 75")
        self.assertIn("namesake", text)
        for parent, child in (("1800", "1860"), ("1800", "1875"), ("1800", "1876"), ("after 1800", "1882"), ("ok. 1800", "1878"), ("po 1800", "1882"), ("1800", "before 1882")):
            with self.subTest(parent=parent, child=child):
                family(parent, child)
                self.quiet()
        family("1800", "1882", "adoptive")
        self.quiet()
        # The death of the parent already explains the fault.
        family("1800", "1882", "biological", ("P-1", "death", "1850", "", "1850"))
        self.one("^R-1: .*after death event E-3")

    def test_event_type_with_a_remark(self):
        """Q1352"""
        def pair(birth, death):
            self.events(("P-1", birth, "1870", "", "1870"), ("P-1", death, "1850", "", "1850"))

        for birth, death in (("birth (civil register)", "death: hospital"), ("Birth, Vale", "death"), ("birth", "death - Vale"), ("birth \u2013 at home", "death [parish]"),
                             ("birth", "death (метрика)")):
            with self.subTest(birth=birth, death=death):
                pair(birth, death)
                self.one(r"^P-1: death event E-2 \(1850\) comes before birth event E-1 \(1870\)")
        for birth, death in (("birthday party", "death"), ("birth (of a son)", "death"), ("birth", "death (wife)"), ("birth", "death: son Jan"), ("birth", "death (matka)"),
                             ("birth", "death (сына)"), ("birth (registration)", "death"), ("birth: witness", "death"), ("birth", "deathbed letter"), ("birth, baptism", "death"),
                             ("birth", "death (Ehefrau)"), ("birth", "death (дружина)"), ("birth of a child", "death")):
            with self.subTest(birth=birth, death=death):
                pair(birth, death)
                self.quiet()
        pair("urodzenie (akt 5)", "death")
        self.assertEqual(len(self.warns("^E-1: event_type 'urodzenie' keeps this event out .* Write birth")), 1)

    def test_burial_as_the_end_of_life(self):
        """Q1335: older tests keep a burial before the birth out of the warnings, so this pair is a note."""
        burial = ("P-1", "burial", "3 May 1850", "", "1850-05-03")
        self.events(burial, ("P-1", "census", "1861", "", "1861"))
        self.one(r"^P-1: event E-2 \(1861\) comes after burial event E-1 \(1850-05-03\)")
        self.events(burial, ("P-1", "birth", "1861", "", "1861"))
        self.note(r"^P-1: burial event E-1 \(1850-05-03\) comes before birth event E-2 \(1861\)")
        self.events(burial, ("P-2", "birth", "1861", "", "1861"))
        self.ties({})
        self.one(r"^R-1: birth event E-2 of P-2 \(1861\) comes more than one year after burial event E-1 of P-1")
        self.ties()
        for kind, day in (("census", "1841"), ("census", "1850"), ("birth", "1800"), ("marriage", "1830")):
            with self.subTest(kind=kind, day=day):
                self.events(burial, ("P-1", kind, day, "", day))
                self.silent()
        # A death row with a date comes first.
        self.events(("P-1", "burial", "1850", "", "1850"), ("P-1", "death", "1870", "", "1870"), ("P-1", "census", "1861", "", "1861"))
        self.one("^P-1: burial event E-1 .*before death event E-2")
        self.events(("P-1", "burial", "1850", "", "1850", "Disproven"), ("P-1", "census", "1861", "", "1861"))
        self.assertEqual(self.warns("comes after"), [])

    def test_written_date_that_a_spreadsheet_shortened(self):
        """Q1339"""
        for written, day in (("15-Mar-05", "1905-03-15"), ("Mar-25", "1925-03"), ("5-Jan-79", "1879-01-05"), ("Mar-25", "")):
            with self.subTest(written=written):
                self.events(("P-1", "birth", written, "", day))
                self.note(f"^E-1 \\({written}\\): date_as_written .*century is lost.*Copy the date from the record")
        for written in ("15 March 1905", "15.03.1905", "15.03.60", "15-Mar-1905", "15 Mar 05", "3-Mai-05", "Mar 1925", "1905-03-15", "Mar-1925"):
            with self.subTest(written=written):
                self.events(("P-1", "birth", written, "", ""))
                self.silent()
        self.events(("P-1", "birth", "15-Mar-05", "", ""), ("P-1", "death", "Mar-25", "", ""))
        self.note(r"^E-1 \(15-Mar-05\), E-2 \(Mar-25\)")

    def test_sorted_day_or_month_that_differs(self):
        """Q1338"""
        for written, day, part in (("15 March 1879", "1879-03-25", "day"), ("4 июня 1930 г.", "1930-06-14", "day"), ("15 March 1902", "1902-05-15", "month"),
                                   ("15.03.1902", "1902-05-15", "month"), ("March 15, 1879", "1879-03-25", "day"), ("15. März 1879", "1879-03-25", "day"),
                                   ("15 marca 1879 r.", "1879-03-25", "day"), ("15 III 1879", "1879-04-15", "month"), ("15 березня 1930", "1930-03-05", "day"),
                                   ("15 de marzo de 1879", "1879-03-05", "day"), ("1er mars 1879", "1879-03-11", "day"), ("15 March 1902", "1902-05", "month"),
                                   ("1879. március 15.", "1879-03-05", "day")):
            with self.subTest(written=written, day=day):
                self.events(("P-1", "census", written, "", day))
                self.one(f"^E-1: date_sorted {day} has another {part} than date_as_written")
        self.events(("P-1", "census", "15 March 1879", "Gregorian", "1879-03-27"))
        self.one("another day")
        for written, calendar, day in (
                ("15 March 1879", "", "1879-03-15"), ("15 March 1879", "", "1879-03"), ("15 March 1879", "", "1879"), ("15 March 1879", "Julian", "1879-03-27"),
                ("15 Nisan 5639", "Hebrew", "1879-04-08"), ("15 нисана 5639", "еврейский", "1879-04-08"), ("15 Adar 1879", "", "1879-03-10"), ("12.03.1905", "", "1905-03-25"),
                ("4 июня 1905 г.", "", "1905-06-17"), ("3/15/1879", "", "1879-03-15"), ("3/4/1879", "", "1879-03-04"), ("3/4/1879", "", "1879-04-03"), ("about 15 March 1879", "", "1879-03-25"),
                ("5/17 May 1879", "", "1879-05-17"), ("before 15 March 1879", "", "1879-03-14"), ("act 15, March 1879", "", "1879-03-25"), ("15 listopada 1879", "", "1879-11-15"),
                ("25 März 1879", "", "1879-04-06"), ("7 lipca 1930", "", "1930-07-07"), ("7 липня 1930", "", "1930-07-07"), ("7 července 1930", "", "1930-07-07"),
                ("7 června 1930", "", "1930-06-07"), ("31 grudnia 1930 r.", "", "1930-12-31"), ("2 Mai 1879", "", "1879-05-02"), ("15 March 1879", "French Republican", "1879-03-25")):
            with self.subTest(written=written, calendar=calendar, day=day):
                self.events(("P-1", "census", written, calendar, day))
                self.quiet()

    def test_more_labels_of_the_julian_calendar(self):
        """Q1344"""
        for label in ("Julian", "stil vechi", "Ιουλιανό", "јулијански", "стар стил", "gamla stilen", "vana kalender", "Julijaus", "calendar iulian", "stari stil", "vecais stils",
                      "senasis stilius", "gammel stil", "julijanski kalendar", "Ιουλιανό ημερολόγιο", "Julijaus kalendorius"):
            with self.subTest(label=label):
                self.events(("P-1", "birth", "12.03.1905", label, "1905-03-12"))
                self.one("^E-1: calendar is Julian, but date_sorted 1905-03-12 repeats the day .* 1905-03-25")
        for label in ("stil nou", "Gregorian", "нов стил", "nya stilen", "Γρηγοριανό", "uus kalender", "parish calendar", "vechi", "gamla boken", "стара књига", "jūlija 1905", ""):
            with self.subTest(label=label):
                self.events(("P-1", "birth", "12.03.1905", label, "1905-03-12"))
                self.quiet()

    def test_more_life_events(self):
        """Q1336"""
        for kind, day, death, pattern in (("baptism", "1880", "1861", "baptism event E-1 .*after death event E-2"), ("cremation", "1930", "1935", "cremation event E-1 .*before death event E-2"),
                                          ("confirmation", "1940", "1935", r"event E-1 \(1940\) comes after death event E-2"), ("education", "1940", "1935", "after death event"),
                                          ("ordination", "1940", "1935", "after death event"), ("christening", "1880", "1861", "after death event")):
            with self.subTest(kind=kind):
                self.events(("P-1", kind, day, "", day), ("P-1", "death", death, "", death))
                self.one(f"^P-1: .*{pattern}")
        for kind, day, death in (("baptism", "1861", "1861"), ("baptism", "1861-05-03", "1861-05-03"), ("cremation", "1935", "1935"), ("cremation", "1936", "1935"),
                                 ("confirmation", "1930", "1935"), ("probate", "1940", "1935"), ("memorial service", "1940", "1935"), ("baptism (LDS)", "1990", "1935")):
            with self.subTest(kind=kind, day=day):
                self.events(("P-1", kind, day, "", day), ("P-1", "death", death, "", death))
                self.quiet()

    def test_more_words_for_about(self):
        """Q1346"""
        def pair(written):
            year = audit.FOUR_DIGITS_RE.search(written)[0]
            self.events(("P-1", "birth", "1879", "", "1879"), ("P-1", "birth", written, "", year))

        words = ("omkring {}", "kolem {}", "περίπου {}", "{} körül", "apie {}", "în jurul anului {}", "cirka {}", "noin {}", "körülbelül {}", "umbes {}", "ongeveer {}",
                 "por volta de {}", "circa il {}", "kring {}", "rond {}", "aptuveni {}", "asi {}", "około {}")
        for word in words:
            with self.subTest(word=word):
                pair(word.format(1880))
                self.quiet()
                pair(word.format(1850))
                self.one("established birth events give different dates")
        for word in ("w kolejce {}", "rondo {}", "noinen {}", "{} körülmények", "Vale {}", "omkring middag 15 mars {}", "kolem poledne 3. března {}"):
            with self.subTest(word=word):
                pair(word.format(1880))
                self.one("established birth events give different dates")

    def test_vital_words_in_more_languages(self):
        """Q1351"""
        for birth, death in (("naștere", "deces"), ("születés", "halál"), ("gimimas", "mirtis"), ("γέννηση", "θάνατος"), ("rođenje", "smrt"), ("Γέννηση", "Θάνατος"),
                             ("dzimšana", "nāve"), ("sünd", "surm"), ("раждане", "смърт"), ("рођење", "смрт")):
            with self.subTest(birth=birth, death=death):
                self.events(("P-1", birth, "1870", "", "1870"), ("P-1", death, "1850", "", "1850"))
                warnings = self.check()[1]
                self.assertEqual(len(warnings), 2)
                self.assertRegex(warnings[0], "^E-1: event_type .*Write birth")
                self.assertRegex(warnings[1], "^E-2: event_type .*Write death")
        for word, use in (("botez", "baptism"), ("krštenje", "baptism"), ("temetés", "burial"), ("ταφή", "burial"), ("laidotuvės", "burial"), ("căsătorie", "marriage"),
                          ("γάμος", "marriage"), ("vjenčanje", "marriage"), ("santuoka", "marriage")):
            with self.subTest(word=word):
                self.events(("P-1", word, "1870", "", "1870"))
                self.note(f"Write {use}")
        for word in ("brak", "nas", "rod", "halászat", "smrtelnost", "krstarica", "Sündenregister", "botezător"):
            with self.subTest(word=word):
                self.events(("P-1", word, "1870", "", "1870"))
                self.silent()

    def test_ages_and_limits_in_more_languages(self):
        """Q1345"""
        for written in ("22-letni w 1901", "före 1880", "antes de 1880", "1880 előtt", "prima del 1880", "voor 1880", "πριν το 1880", "not later than 1880", "22 år 1901", "bef 1880",
                        "22-летняя в 1901", "22 jaar in 1901", "před 1880", "22-річний у 1901", "22jährig 1901", "22 let v roce 1901", "înainte de 1880"):
            with self.subTest(written=written):
                self.events(("P-1", "birth", written, "", "1879"))
                self.quiet()
        for written in ("15 March 1901", "15 marca 1901", "år 1901", "15 марта 1901 г.", "Letná 1901", "15. März 1901", "15 de marzo de 1901", "15 mars 1901", "im Jahre 1901"):
            with self.subTest(written=written):
                self.events(("P-1", "birth", written, "", "1879"))
                self.one("^E-1: date_sorted 1879 has another year")


class TestFiles(Case):
    def test_images_that_are_not_read(self):
        """Q1375"""
        folder = self.case / "sources/vol1"
        folder.mkdir()
        for n in range(31, 36):
            (folder / f"00{n}.jpg").write_bytes(b"scan")

        def log(*rows):
            (self.case / "scan-log.jsonl").write_text("".join(json.dumps(dict(dict(unit="Vol 1", note=""), **row)) + "\n" for row in rows), encoding="utf-8")
            self.quiet()
            found = self.summary()
            return [[name[-7:-4] for name in found[key]] for key in ("files_in_scan_log", "files_logged_but_not_read", "files_without_register_row")]

        rows = [dict(image=image, status=status) for image, status in (("0031", "read"), ("0032", "blocked"), ("0033", "skipped"), ("0034", "unreadable"))]
        self.assertEqual(log(*rows), [["031"], ["032", "033", "034"], ["035"]])
        out = self.run_text()[1]
        self.assertRegex(out, r"seems to cover: 1 \(sources/vol1/0031\.jpg\)")
        self.assertRegex(out, r"names, but not as read: 3 \(sources/vol1/0032\.jpg, sources/vol1/0033\.jpg, sources/vol1/0034\.jpg\)")
        # The last entry counts, and an entry for the image counts more than a note about the folder.
        self.assertEqual(log(*rows, dict(image="0032", status="read"))[:2], [["031", "032"], ["033", "034"]])
        self.assertEqual(log(*rows, dict(image="0031", status="partial"))[1], ["031", "032", "033", "034"])
        self.assertEqual(log(dict(image="0031", status="read", note="All in sources/vol1/"), *rows[1:]), [["031", "035"], ["032", "033", "034"], []])
        self.assertEqual(log(dict(image="0031", status="blocked", note="sources/vol1/0031.jpg")), [[], ["031"], ["032", "033", "034", "035"]])
        # A name with and without its ending is one image, and the last entry for a path counts.
        self.assertEqual(log(*rows, dict(image="0031.jpg", status="blocked"))[1], ["031", "032", "033", "034"])
        self.assertEqual(log(*rows, dict(image="0032.jpg", status="read"))[0], ["031", "032"])
        path = dict(image="", note="sources/vol1/0035.jpg")
        self.assertEqual(log(dict(path, status="read"), dict(path, status="blocked"))[1], ["035"])
        self.assertEqual(log(dict(path, status="blocked"), dict(path, status="read"))[0], ["035"])
        folder = dict(image="", note="sources/vol1/")
        self.assertEqual(log(dict(folder, status="read"), dict(folder, status="blocked"))[1:], [[], []])
        self.assertEqual(log(dict(image="0031")), [["031"], [], ["032", "033", "034", "035"]])
        self.assertNotIn("not as read", self.run_text()[1])

    def test_exports_with_a_name_before_the_register(self):
        """Q1350: an older test keeps claims-register-old.csv quiet."""
        for name in ("Nowak case - claims-register.csv", "Copia de claims-register.csv", "claims-register_v2.csv", "Copie de claims-register.csv", "Kopia av claims-register.csv",
                     "claims-register_backup.csv", "claims-register_old.csv", "claims-register-final.csv", "claims-register (1).csv", "Nowak - Copy of claims-register.csv"):
            with self.subTest(name=name):
                (self.case / name).write_text("claim_id\n", encoding="utf-8")
                self.assertIn(name, self.note("looks like a copy of a register.*reads only claims-register.csv"))
                (self.case / name).unlink()
        for name in ("claims-register-newspapers.csv", "my-claims-register.csv", "claims-register-notes.csv", "Nowak claims.csv", "guide to claims-registers.csv", "claims-register_oldest.csv",
                     "Nowak - claims.csv"):
            with self.subTest(name=name):
                (self.case / name).write_text("claim_id\n", encoding="utf-8")
                self.silent()
                (self.case / name).unlink()

    def test_spreadsheet_errors(self):
        """Q1340"""
        warnings = self.check(dict(self.claim, claim_text="#NAME?", rationale="#NAME?"))[1]
        self.assertEqual(len(warnings), 2)
        self.assertRegex(warnings[0], r"^claims-register\.csv: a spreadsheet put an error value.*C-1 \(claim_text, rationale\)")
        self.assertRegex(warnings[1], "^C-1: .*missing rationale")
        self.artifacts[1]["independence_group"] = "#REF!"
        warnings = self.check()[1]
        self.assertRegex(warnings[0], r"^artifact-register\.csv: .*A-2 \(independence_group\)")
        self.assertTrue([w for w in warnings if "found 1" in w])
        self.artifacts[1]["independence_group"] = "Y"
        for value in ("#VALUE!", "#DIV/0!", "#N/A", "#NUM!", "#NULL!", "#NAZWA?", "#BEZUG!", "#ИМЯ?"):
            with self.subTest(value=value):
                self.one(r"^claims-register\.csv: .*C-1 \(next_action\)", dict(self.claim, next_action=value))
        for value in ("house #12", "#12", "#", "# 5?", "#nowak", "see #NAME? in the sheet", "№ 5", "#A", "Why?"):
            with self.subTest(value=value):
                self.quiet(dict(self.claim, next_action=value))
        # A header can hold a private name or address.
        (self.case / "place-register.csv").write_text("place_id,ada.reed@example.invalid\nL-1,#NAME?\n", encoding="utf-8")
        found = [w for w in self.check()[1] if "spreadsheet put" in w]
        self.assertRegex(found[0], r"L-1 \(column 2\)")
        self.assertNotIn("@", found[0])
        self.write("place-register.csv")
        claims = [dict(self.claim, claim_id=f"C-{n}", claim_text=f"fact {n}", next_action="#REF!") for n in range(1, 9)]
        self.one("C-5 .* and 3 more", *claims)

    def test_names_damaged_by_a_conversion(self):
        """Q1341"""
        for name in ("JÃ³zef KoÅ›ciaÅ‚kowski", "J?zef Ko?cia?kowski", "?ukasz Mill", "J\ufffdzef Mill", "KO?CIA?KOWSKI JAN"):
            with self.subTest(name=name):
                self.person(preferred_label=name)
                self.assertNotIn(name, self.one(r"^person-register\.csv: .*P-1 \(preferred_label\)\. Repair the encoding first"))
        for name in ("São João", "Jörg Müller", "Anna Mill?", "Jan Mill ?", "?? ??", "Józef Kościałkowski", "Анна Мельник", "Ганна Їжак", "Mill?Berg", "Anna (Hanna?) Mill", "? Mill", "Řehoř Žák",
                     "Ádám Őry", "Anna ?Mill", "Гі Мельник"):
            with self.subTest(name=name):
                self.person(preferred_label=name)
                self.quiet()
        # The first column can hold the name itself.
        (self.case / "person-register.csv").write_text("preferred_label,person_id\nJÃ³zef Mill,P-1\n", encoding="utf-8")
        self.assertNotIn("Mill", self.one(r"^person-register\.csv: .*P-1 \(preferred_label\)"))
        (self.case / "person-register.csv").write_text("preferred_label,person_id\nJÃ³zef Mill,\n", encoding="utf-8")
        found = [w for w in self.check()[1] if "conversion" in w]
        self.assertRegex(found[0], r"line 2 \(preferred_label\)")
        self.assertNotIn("Mill", found[0])
        self.person()
        self.write("place-register.csv", dict(place_id="L-1", name_as_written="DoÅ‚uboÅ‚owo"), dict(place_id="L-2", name_as_written="Dołubowo?"))
        self.one(r"^place-register\.csv: .*L-1 \(name_as_written\)\.")


class TestSearches(Case):
    def test_spreadsheet_dates_in_the_log(self):
        """Q1342"""
        def left(partial, found):
            rows = [dict(search_id=f"S-000{n}", timestamp=day, query="Nowak", source_or_domain="Archive", result_status=status, artifact_ids=aids)
                    for n, day, status, aids in ((1, partial, "partial", ""), (2, found, "found", "A-1"))]
            self.write("search-log.csv", *rows)
            self.quiet()
            return self.summary()["unfinished_searches"]["partial"], self.notes()

        for partial, found in (("2026-03-22", "2026-02-01"), ("3/22/2026 10:00", "2/1/2026 9:00"), ("22.03.2026", "01.02.2026"), ("22/03/2026", "01/02/2026")):
            with self.subTest(partial=partial, found=found):
                self.assertEqual(left(partial, found), (["S-0001"], []))
                self.assertEqual(left(found, partial), ([], []))
        for partial, found in (("2/1/2026", "1/2/2026"), ("22 March 2026", "1 Feb 2026"), ("3/22/26", "2/1/26")):
            with self.subTest(partial=partial, found=found):
                unfinished, notes = left(partial, found)
                self.assertEqual((unfinished, len(notes)), (["S-0001"], 1))
                self.assertRegex(notes[0], r"^search-log\.csv: the date form in timestamp.*S-0001, S-0002.*YYYY-MM-DD")
        # Two forms on clear days: an earlier result keeps the search open, a later one finishes it.
        for early, late in (("2026-02-01", "3/22/2026 10:00"), ("1/31/2026", "2026-03-22")):
            with self.subTest(early=early, late=late):
                self.assertEqual(left(late, early)[0], ["S-0001"])
                self.assertEqual(left(early, late)[0], [])
        for partial, found in (("", "2/1/2026"), ("3/22/2026", ""), ("3/22/2026", "3/22/2026"), ("2026-02-01T10:00Z", "2026-02-01")):
            with self.subTest(partial=partial, found=found):
                self.assertEqual(left(partial, found), ([], []))


class TestReports(Case):
    def test_grades_in_more_list_forms(self):
        """Q1347"""
        probable = dict(self.claim, status="Probable"), dict(claim_id="C-2", artifact_ids="A-1", status="Probable")

        def errors(text):
            self.report(text)
            return self.check(*probable)[0]

        for line in ("- C-1: Proven", "- [x] C-1: Proven", "- [ ] C-1: Proven", "[[C-1]]: Proven", "> [!note] C-1: Proven", "C-1 \u2014 Proven", "［C-1：Proven］", "- [[C-1]]: Proven", "C-1：Proven",
                     "- [[C-1|birth of Jan]]: Proven", "[C-1](#c-1): Proven", "> - C-1: Proven", "> C-1: Proven", "C-1（Proven）", "C-1: Proven", "[C-1：Proven]", "- [x] **C-1**: Proven"):
            with self.subTest(line=line):
                self.assertEqual(errors(f"# R\n\n{line}\n"), ["final-report.md:3: C-1 is 'Proven' in report, but 'Probable' in register"])
                self.assertEqual(errors(f"# R\n\n{line.replace('Proven', 'Probable')}\n"), [])
        self.assertEqual(len(errors("# R\n\nC-1: Proven\nC-2: Proven\n")), 2)
        for text in ("We once took the claim\nC-1: Proven, as the family says", "Earlier grades:\n\nC-1: Proven", "> [!note] Earlier grades\n> C-1: Proven", "C-1: Proven, now Probable",
                     "［C-1：父亲的出生］", "C-1：父亲的出生", "- [x] C-1: Proven facts first", "- [ ] C-1: is it Proven?", "［注：Proven］", "- [x] C-1 checked", "## Old grades\n\n[[C-1]]: Proven",
                     "C-1 \u2014 Proven by nobody"):
            with self.subTest(text=text):
                self.assertEqual(errors(f"# R\n\n{text}\n"), [])

    def test_claims_under_a_grade_heading(self):
        """Q1348"""
        probable = dict(self.claim, status="Probable"), dict(claim_id="C-2", artifact_ids="A-1", status="Possible")

        def errors(text):
            self.report(text)
            return self.check(*probable)[0]

        line = "- C-1: Jan was born in 1879"
        for text in (f"## Proven\n\n{line}", f"## Proven\n\n  {line}", f"## Proven\n\n- P-1 was a miller\n  - Basis\n{line}", f"## Proven\n\n```\ntext\n```\n{line}", f"## Proven\n\n```text\n{line}", "```\ntext\n```\n\n- C-1: Proven", f"### **Proven**\n\n{line}", f"# Proven\n\n{line}", "## Proven\n\n| C-1 | Jan was born in 1879 |", f"## Proven\n\nWe hold:\n\n{line}",
                     f"## Proven\n\n### Births\n\n{line}", "## Proven\n\n1. [[C-1]] Jan was born"):
            with self.subTest(text=text):
                found = errors(text)
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], "C-1 is 'Proven' in report, but 'Probable' in register")
        for text in (f"## Probable\n\n{line}", f"## Proven\n\n## Births\n\n{line}", f"## Proven\n\n# Other\n\n{line}", f"## Proven claims are rare\n\n{line}", f"## Old grades\n\n### Proven\n\n{line}",
                     "## Proven\n\nC-1 needs one more record.", "## Proven\n\n- See C-1 for doubts", "## Proven\n\n- P-1 was a miller\n  - C-1: basis", "## Proven\n\n- C-1 is not proven yet",
                     f"## Unresolved\n\n{line}", f"## Proven\n\n### Old grades\n\n{line}", f"## Proven\n\n```text\n{line}\n```", f"## Proven\n\n~~~\n```\n{line}\n~~~",
                     f"```\n## Proven\n```\n\n{line}", "Example:\n\n```text\n\nC-1: Proven\n```", "```\n- C-1: Proven\n```", "## Proven\n\n  - P-1 was a miller\n    - C-1: basis", f"## Proven\n\n    {line}", "## Proven\n\n- C-1 (Probable): moved below"):
            with self.subTest(text=text):
                self.assertEqual(errors(text), [])
        self.assertEqual(len(errors(f"## Proven\n\n{line}\n- C-2: Anna was born in 1880")), 2)

    def test_translated_grade(self):
        """Q1145: older tests forbid to quote a word that is no grade."""
        def errors(text):
            self.report(text)
            return self.check(dict(self.claim, status="Probable"))[0]

        table = "| Claim ID | Status |\n|---|---|\n| C-1 | {} |\n"
        section = "## C-1: Jan\n\n**Status:** {}\n"
        for word in ("Prawdopodobne", "Probabile", "Wahrscheinlich", "вероятно", "Ймовірно"):
            for form in (table, section):
                with self.subTest(word=word, form=form):
                    found = errors(form.format(word))
                    self.assertEqual(len(found), 1)
                    self.assertRegex(found[0], f"C-1 has an unrecognized (table|section) status '{word}'.*Write the English grade here, such as Probable, "
                                               r"or put a tag such as \[C-1: Probable\] beside the translation\.$")
        for form in (table, section):
            self.assertNotIn("anna@", errors(form.format("anna@example.org"))[0])
            self.assertEqual(errors(form.format("Probable")), [])


class TestNames(Case):
    def listed(self, text, *people, name="final-report.md"):
        self.people(*(dict(person_id=f"P-{n}", living_status="living", preferred_label=label) for n, label in enumerate(people, 1)))
        for old in ("final-report.md", "report.html"):
            (self.case / old).unlink(missing_ok=True)
        self.report(text, name)
        return [entry.split()[0] for entry in self.summary()["people_to_review_in_report"]]

    def pairs(self, hits, misses):
        for label, text in hits:
            with self.subTest(label=label, text=text):
                self.assertEqual(self.listed(f"{text}\n", label), ["P-1"])
        for label, text in misses:
            with self.subTest(label=label, text=text):
                self.assertEqual(self.listed(f"{text}\n", label), [])

    def test_apostrophes_and_hyphens(self):
        """Q1353"""
        self.pairs((
            ("Mary O'Brien", "Mary O\u2019Brien told us."), ("Mary O\u2019Brien", "Mary O'Brien told us."), ("Mary O'Brien", "Mary O`Brien"), ("Mary O'Brien", "O\u2019Brien, Mary"),
            ("Anna Smith-Jones", "Anna Smith Jones"), ("Anna Smith Jones", "Anna Smith-Jones"), ("Anna Smith-Jones", "SMITH JONES Anna"), ("Іван Дем'яненко", "Іван Дем\u02bcяненко"),
            ("Anna-Maria Nowak", "Anna Maria Nowak"), ("Mary O'Brien", "Mary O'Brien's house"), ("Anna Mill", "Anna Mill\u2019s house"), ("Mary O'Brien", "Mary OBrien"),
            ("Mary Kate O'Brien", "Mary O\u2019Brien"), ("Anna Nowak", "Anna No\u00adwak")), (
            ("Anna Mill", "Anna Mill-Berg"), ("Anna Mill", "Joanna-Anna Mill"), ("Mary O'Brien", "Mary O'Brian"), ("Anna Smith-Jones", "Anna Smithjones"), ("Anna Smith-Jones", "Eva Smith Jones"),
            ("Mary O'Brien", "Mary asked O. Brien"), ("Mary Kate O'Brien", "Mary O. told us")))

    def test_umlauts_with_two_letters(self):
        """Q1334"""
        self.pairs((
            ("Jörg Müller", "Joerg Mueller told us."), ("Søren Åse", "Soeren Aase"), ("Joerg Mueller", "Jörg Müller"), ("Jörg Müller", "Joerg Müller"), ("Jörg Müller", "MUELLER, Joerg"),
            ("Jürgen Kjær", "Juergen Kjaer"), ("Käthe Groß", "Kaethe Gross"), ("Jörg Müller", "Jorg Muller")), (
            ("Michał Nowak", "Michael Nowak"), ("Jörg Müller", "Joerg Muellerin"), ("Jan Baur", "Jan Bauer"), ("Manul Berg", "Manuel Berg"), ("Jörg Müller", "Joerg Moeller"),
            ("Samul Berg", "Samuel Berg")))

    def test_two_surnames(self):
        """Q1355"""
        self.pairs((
            ("María García López", "María García told us."), ("João da Silva Santos", "João Santos"), ("João da Silva Santos", "João da Silva"), ("María García López", "María López"),
            ("García López, María", "María García"), ("María García y López", "María López"), ("Anna Nowak-Kowalska", "Anna Kowalska"), ("María José García López", "María García"),
            ("María García López", "García, María")), (
            ("Anna Maria Nowak", "Anna Maria told us."), ("Jan van der Berg", "Jan Berg"), ("Иван Петрович Мельник", "Иван Петрович"), ("María García López", "Ana García"),
            ("María García López", "García López"), ("Anna Nowak", "Anna"), ("João da Silva Santos", "João da Costa"), ("Dr. Eva Stein", "Dr. Stein")))

    def test_names_in_cells(self):
        """Q1357"""
        table = "| Name | Surname |\n|---|---|\n"
        self.pairs((
            ("Anna Nowak", table + "| Anna | Nowak |"), ("Anna Nowak", "Anna&nbsp;Nowak told us."), ("Anna Nowak", table + "| Nowak | Anna |"), ("Anna Nowak", "| 1 | **Anna** | Nowak | 1980 |"),
            ("Anna Nowak", "Anna | Nowak"), ("Anna Maria Nowak", "| Anna | Maria | Nowak |"), ("Jan van der Berg", "| Jan | van der Berg |"), ("Anna Nowak", "| Anna | | Nowak |"),
            ("Anna Nowak", "Anna <b>Nowak</b>"), ("Anna Nowak", 'Anna <span style="color:red">Nowak</span>'), ("Jörg Müller", "| Joerg | M&uuml;ller |")), (
            ("Anna Nowak", "| Jan Berg, Anna | Nowak |"), ("Anna Nowak", "| Anna | 1980 | Nowak |"), ("Anna Nowak", "| Anna (5) | Nowak |"), ("Anna Nowak", "| Anna |\n| Nowak |"),
            ("Anna Nowak", "| Joanna | Nowak |"), ("Anna Nowak", "| Eva Anna | Nowak |"), ("Anna Nowak", "| Anna | Nowak and sons |"), ("Mill Jan", "| Eva Mill | Jan Berg |"),
            ("Anna Nowak", "| Anna | Maria | Nowak |"), ("Anna Nowak", "| Anna \u2014 Nowak |")))
        self.assertEqual(self.listed("<table><tr><td>Anna</td><td>Nowak</td></tr></table>", "Anna Nowak", name="report.html"), ["P-1"])
        self.assertEqual(self.listed("<table><tr><td>Anna</td></tr><tr><td>Nowak</td></tr></table>", "Anna Nowak", name="report.html"), [])

    def test_names_in_other_cases(self):
        """Q1039: an older test keeps "Петра Семенова" out, because a woman can have this name."""
        self.pairs((
            ("Анна Мельник", "Рассказ Анны Мельник, 2026."), ("Joanna Zielińska (Wójcik)", "Informacja od Joanny Zielińskiej"), ("Jānis Bērziņš", "Jāņa Bērziņa stāsts"),
            ("Иван Мельник", "Рассказ Ивана Мельника"), ("Jan Kowalski", "Rozmowa z Janem Kowalskim"), ("Marek Nowak", "Relacja Marka Nowaka"), ("Paweł Mazur", "od Pawła Mazura"),
            ("Марія Шевченко", "Розповідь Марії Шевченко"), ("Сергій Коваленко", "Розповідь Сергія Коваленка"), ("Anna Nowak", "Wywiad z Anny Nowak"), ("Maria Nowak", "Widziałem Marię Nowak"),
            ("Jana Novotná", "Vyprávění Jany Novotné"), ("Анна Ивановна Мельник", "Рассказ Анны Ивановны Мельник"), ("Анна Мельник", "Это рассказ Мельник Анны"), ("Мельник Анна", "Рассказ Анны Мельник"),
            ("Ольга Іваненко", "Подаровано Ользі Іваненко"), ("Jonas Kazlauskas", "Jono Kazlausko pasakojimas"), ("Anna Nowak-Kowalska", "od Anny Nowak-Kowalskiej"),
            ("Андрей Семёнов", "Письмо Андрея Семёнова"), ("Пётр Семёнов", "Письмо Петру Семёнову")), (
            ("Анна Мельник", "Антон Мельник"), ("Анна Мельник", "Антона Мельника"), ("Józef Wójcik", "Józefa Wójcik"), ("Пётр Семёнов", "Петра Семенова"), ("Maria Stein", "Marie Stein"),
            ("Anna Stein", "Anne Stein"), ("Mario Rossi", "Maria Rossi"), ("Анна Мельник", "Анны и Мельник"), ("Jan Nowak", "Jana Nowak"), ("Eva Stein", "Eve Stein"), ("Анна Мельник", "Анны Мельниченко"),
            ("Joanna Zielińska", "Joanny Zielonej"), ("Александр Шевченко", "Александра Шевченко"), ("Rosa Klein", "rosy klein"), ("Анна Мельник", "Анны. Мельник стоит")))

    def test_names_stay_fast(self):
        """A large report with many living people, and long joined words."""
        first = "Anna Maria Joanna Jörg Søren Анна Иван Mary Jan Jānis".split()
        last = "Nowak O'Brien Müller Zielińska Smith-Jones Мельник Семёнов Bērziņš García Kowalski".split()
        people = [dict(person_id=f"P-{n}", preferred_label=f"{first[n % 10]} {chr(97 + n % 26)}{chr(97 + n // 26 % 26)}{chr(97 + n // 676)}{last[n // 10 % 10]}") for n in range(5_000)]
        text = "".join(f"Anny Nowak, Anna Mill and Ивана Мельника were here. | Anna | {people[n % 5_000]['preferred_label'].split()[1]} |\n" for n in range(20_000))
        start = time.process_time()
        self.assertGreater(len(audit.named_labels(text, people)), 400)
        for unit in ("a", "-", "'", "a-", "a'", "|", "| a ", "<", "<b ", "&", "&nbsp;", "ae", "\n", "Anny ", "Anna-", "Анны ", "\u2019", "`"):
            audit.named_labels(unit * (100_000 // len(unit)), people[:50])
        # Measured at about 2 seconds. The limit leaves room for a busy computer.
        self.assertLess(time.process_time() - start, 20)

    def test_new_patterns_are_fast(self):
        """Each new pattern reads 100,000 letters or marks in linear time."""
        start = time.process_time()
        for unit in ("a", " ", "1", "-", "[", "[[", "［", "：", "（", "(", ">", "> ", "- ", "#", "?", "a?", "C-1 ", "C-1, ", "C-1；", "[!", "1 ", "15 ", "Ã", "of ", "birth ", " - "):
            text = unit * (100_000 // len(unit))
            audit.audit_markdown_report(f"## Proven\n\n{text}\n- C-1 {text}\n> [!note] C-1: {text}\n［C-1：{text}\n", {}, {"C-1": "Proven"}, [])
            audit.event_kind(text)
            audit.event_kind(f"birth ({text}")
            audit.written_year_differs("", text, "1879")
            audit.written_day_differs("", text, "1879-03-15")
            audit.julian_date_fault(text, text, "1879-03-15")
            audit.names_no_group(text)
            audit.damaged_names("person-register.csv", [dict(person_id="P-1", b=text)], ["b"])
            audit.sheet_errors("x.csv", [dict(a="P-1", b="#" + text)])
            audit.COPY_NAME_RE.fullmatch(text[:255])
            audit.is_earlier(text, "2026-01-01")
        self.assertLess(time.process_time() - start, 30)


if __name__ == "__main__":
    unittest.main()
