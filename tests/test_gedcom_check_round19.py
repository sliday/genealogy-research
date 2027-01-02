"""Fictional GEDCOM trees for the nineteenth review of gedcom_check: no list may give the name, date or place of a private person."""
from __future__ import annotations

import io
import json
import re
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

from scripts import gedcom_check

HEAD = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"
SECRETS = ("Ada", "Test", "1877", "1899", "1977", "Milltown", "Oldville")
MARK = "1 RESN confidential\n"
# Each body gives a person whom the lists must hide. The date 3 MAY 1877 has a death, so only the mark makes it private.
OLD = "1 BIRT\n2 DATE 3 MAY 1877\n2 PLAC Milltown\n1 DEAT\n2 DATE 4 JUN 1899\n2 PLAC Oldville\n"
HIDDEN = {
    "marked confidential": MARK + OLD,
    "marked private": "1 RESN privacy\n" + OLD,
    "may be living": "1 BIRT\n2 DATE 3 MAY 1977\n2 PLAC Milltown\n",
    "recent event, no birth": "1 RESI\n2 DATE 1977\n2 PLAC Milltown\n",
}


class TestGedcomCheckRound19(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def run_check(self, text: str, *args: str, baseline: str | None = None) -> str:
        path = self.folder / "tree.ged"
        path.write_text(f"{HEAD}{text}0 TRLR\n", encoding="utf-8")
        if baseline is not None:
            (self.folder / "old.ged").write_text(f"{HEAD}{baseline}0 TRLR\n", encoding="utf-8")
            args = ("--baseline", str(self.folder / "old.ged"), *args)
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            gedcom_check.main([str(path), *args])
        return out.getvalue()

    def report(self, text: str, *args: str, **kwargs) -> dict:
        return json.loads(self.run_check(text, "--json", *args, **kwargs))

    def assert_hidden(self, found: object, secrets: tuple[str, ...] = SECRETS) -> None:
        text = json.dumps(found, ensure_ascii=False)
        self.assertEqual([word for word in secrets if word in text], [], text)

    @staticmethod
    def person(body: str, xref: str = "@I1@", name: str = "Ada /Test/") -> str:
        return f"0 {xref} INDI\n1 NAME {name}\n{body}"

    # The lists of one tree

    def test_facts_without_a_source(self):
        """Q1754"""
        for name, body in HIDDEN.items():
            with self.subTest(name=name):
                found = self.report(self.person(body))
                self.assert_hidden(found["uncited_assertions"])
                tag = "RESI" if name.startswith("recent") else "BIRT"
                self.assertIn(f"@I1@: {tag} hidden for privacy", found["uncited_assertions"])
                text = self.run_check(self.person(body))
                self.assertRegex(text, rf"  - line \d+: @I1@: {tag} hidden for privacy\n")
                self.assertNotIn("3 MAY", text)
        found = self.report(self.person(OLD.replace("2 PLAC Milltown", "2 PLAC Milltown\n2 RESN privacy")))["uncited_assertions"]
        self.assertEqual(found, ["@I1@ Ada Test: NAME Ada /Test/", "@I1@: BIRT hidden for privacy", "@I1@ Ada Test: DEAT 4 JUN 1899"])
        self.assertIn("@I1@ Ada Test: BIRT 3 MAY 1877", self.report(self.person(OLD))["uncited_assertions"])

    def test_facts_of_a_couple(self):
        for name, body in HIDDEN.items():
            with self.subTest(name=name):
                found = self.report(self.person(body + "1 FAMS @F1@\n") + "0 @F1@ FAM\n1 HUSB @I1@\n1 MARR\n2 DATE 1899\n")["uncited_assertions"]
                self.assert_hidden(found)
                self.assertIn("@F1@: MARR hidden for privacy", found)

    def test_people_without_links_and_separate_groups(self):
        big = "".join(self.person(OLD + "1 FAMS @F2@\n", f"@I{n}@", f"Bo{n} /Roe/") for n in (7, 8, 9)) + "0 @F2@ FAM\n1 HUSB @I7@\n1 WIFE @I8@\n1 CHIL @I9@\n"
        for name, body in HIDDEN.items():
            with self.subTest(name=name):
                self.assertEqual(self.report(self.person(body))["unlinked_individuals"], ["@I1@ (name hidden for privacy)"])
                found = self.report(self.person(body) + self.person(OLD + "1 ASSO @I1@\n2 RELA friend\n", "@I2@", "Bo /Roe/"))
                self.assertEqual(found["associates_only"][0], "@I1@ (name hidden for privacy)")
                small = self.person(body + "1 FAMS @F1@\n") + "0 @F1@ FAM\n1 HUSB @I1@\n"
                found = self.report(small + big)["separate_family_groups"]
                self.assertEqual(len(found), 1)
                self.assertIn("@I1@ (name hidden for privacy) is the first", found[0])
        self.assertEqual(self.report(self.person(OLD))["unlinked_individuals"], ["@I1@ Ada Test"])

    def test_format_warnings_do_not_repeat_the_date(self):
        for value in ("3 V 1877", "1877?", "1877-1879", "JAN-MAR 1877"):
            for name, before, after in (("record", MARK, ""), ("event", "", "2 RESN privacy\n")):
                with self.subTest(value=value, name=name):
                    body = f"{before}1 BIRT\n2 DATE {value}\n{after}1 DEAT\n2 DATE 1899\n"
                    found = self.report(self.person(body))["format_warnings"]
                    self.assertEqual(len(found), 1)
                    self.assertIn("cannot read this DATE", found[0])
                    self.assert_hidden(found)
            self.assertIn("1877", self.report(self.person(f"1 BIRT\n2 DATE {value}\n1 DEAT\n2 DATE 1899\n"))["format_warnings"][0])
        found = self.report(self.person(f"{MARK}1 BIRT\n2 DATE 31 APR 1877\n1 DEAT\n2 DATE 1899\n"))["format_warnings"]
        self.assertEqual(len(found), 1)
        self.assertNotIn("31", found[0])

    # The other answers

    def test_the_list_of_sources(self):
        source = "2 SOUR @S1@\n3 PAGE p. 4\n"
        for name, body in HIDDEN.items():
            for selected in ((), ("I1",)):
                with self.subTest(name=name, selected=selected):
                    text = self.person(body + source) + "0 @S1@ SOUR\n1 TITL Parish book\n"
                    found = self.report(text, "--list-sources", *selected)["sources"]
                    self.assert_hidden(found)
                    self.assertIn("@I1@ (name hidden for privacy): ", found[0]["cited_by"][0])
                    self.assertNotIn("Ada", self.run_check(text, "--list-sources", *selected))
        event = self.person("1 BIRT\n2 RESN privacy\n2 SOUR @S1@\n1 DEAT\n2 DATE 1899\n2 SOUR @S1@\n") + "0 @S1@ SOUR\n1 TITL Parish book\n"
        self.assertEqual(self.report(event, "--list-sources")["sources"][0]["cited_by"], ["@I1@ (name hidden for privacy): BIRT", "@I1@ Ada Test: DEAT"])

    def test_a_page_text_with_a_private_name(self):
        def pages(body: str, page: str, name: str = "Zoë Li /Żółw/", more: str = "") -> list[str]:
            text = f"{self.person(body, name=name)}1 OCCU x\n2 SOUR @S1@\n3 PAGE {page}\n{more}0 @S1@ SOUR\n1 TITL Parish book\n"
            found = [item["page"] for item in self.report(text, "--list-sources")["sources"]]
            shown = self.run_check(text, "--list-sources")
            self.assertTrue(all(f"page: {item}" in shown for item in found))
            return found
        for name, body in HIDDEN.items():
            line = HEAD.count("\n") + 2 + body.count("\n") + 3
            for page in ("Birth of Zoe, p. 4", "ZOLW family", "p. 4,\n4 CONC  Żółw", "zółw-4"):
                with self.subTest(name=name, page=page):
                    self.assertEqual(pages(body, page), [f"page text hidden for privacy (line {line})"])
            for page in ("p. 4", "Li, p. 4", "Zoeller, f. 3", "entry 77/1877"):
                with self.subTest(name=name, page=page):
                    self.assertEqual(pages(body, page), [page])
            with self.subTest(name=name, case="married name"):
                self.assertIn("hidden", pages("2 _MARNM Zoe Lind\n" + body, "Lind, p. 4")[0])
            with self.subTest(name=name, case="family"):
                for role in ("HUSB", "CHIL"):
                    family = f"0 @F1@ FAM\n1 {role} @I1@\n1 MARR\n2 SOUR @S1@\n3 PAGE Zoe, p. 5\n"
                    self.assertIn("hidden", pages(body, "p. 4", more=family)[1])
        self.assertEqual(pages(OLD, "Zoe, p. 4"), ["Zoe, p. 4"])
        self.assertIn("hidden", pages(OLD, "p. 4", more="1 BURI\n2 RESN privacy\n2 SOUR @S1@\n3 PAGE Zoe, p. 5\n")[1])

    def test_kinship(self):
        for name, body in HIDDEN.items():
            with self.subTest(name=name):
                text = (self.person(body + "1 FAMC @F1@\n") + self.person("1 SEX M\n" + OLD + "1 FAMS @F1@\n", "@I2@", "Bo /Roe/")
                        + "0 @F1@ FAM\n1 HUSB @I2@\n1 CHIL @I1@\n")
                found = self.report(text, "--kinship", "I1", "I2")["kinship"]
                self.assert_hidden(found, ("Ada", "Test"))
                self.assertIn("Bo Roe", found["relations"][0]["sentence"])
                self.assertIn("father", found["relations"][0]["sentence"])
                self.assertNotIn("Ada", self.run_check(text, "--kinship", "I1", "I2"))

    def test_the_ends_of_the_lines(self):
        # The last body has no birth year, and the old child here proves that the person is not living.
        for name, body in list(HIDDEN.items())[:3]:
            for start in ("I1", "I2"):
                with self.subTest(name=name, start=start):
                    text = (self.person("1 SEX M\n" + body + "1 FAMS @F1@\n") + self.person("1 BIRT\n2 DATE 1801\n1 DEAT\n2 DATE 1890\n1 FAMC @F1@\n", "@I2@", "Bo /Roe/")
                            + "0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n1 MARR\n2 DATE 1899\n2 PLAC Milltown\n")
                    self.assert_hidden(self.report(text, "--list-gaps", start)["gaps"])
                    self.assertNotIn("Ada", self.run_check(text, "--list-gaps", start))

    # The comparison

    def test_the_comparison(self):
        for name, body in HIDDEN.items():
            here = self.person(body)
            moved = here.replace("Ada /Test/", "Eva /Lind/").replace("1877", "1866").replace("1977", "1966").replace("Milltown", "Newtown")
            other = self.person(OLD, "@I9@", "Bo /Roe/")
            secrets = (*SECRETS, "Eva", "Lind", "1866", "1966", "Newtown")
            for case, before, after in (("added", other, here + other), ("removed", here + other, other), ("changed", here, here + "1 OCCU smith\n"),
                                        ("replaced", here, moved), ("restamped", here, here + "1 CHAN\n2 DATE 1 JAN 2020\n"),
                                        ("mark is new", self.person(OLD), self.person(MARK + OLD).replace("1877", "1866").replace("Milltown", "Newtown")),
                                        ("mark is gone", self.person(MARK + OLD), self.person(OLD).replace("1877", "1866").replace("Milltown", "Newtown"))):
                with self.subTest(name=name, case=case):
                    found = self.report(after, baseline=before)["diff"]
                    # These people lists exist to name whom to review. A mark that is gone makes the new facts open.
                    left_out = {"new_privacy_review_people"} | ({"new_uncited"} if case == "mark is gone" else set())
                    self.assert_hidden({key: value for key, value in found.items() if key not in left_out},
                                       tuple(word for word in secrets if case not in {"added", "removed"} or word not in {"Oldville"}))
                    if case == "replaced":
                        self.assertTrue(found["changed_names"] or found["id_reused"])
                        self.assertTrue(found["changed_dates"] and found["changed_places"])
                        self.assertIn("hidden for privacy (baseline line", found["changed_dates"][0])
        found = self.report(self.person(OLD.replace("1877", "1866")), baseline=self.person(OLD))["diff"]
        self.assertIn("3 MAY 1877 (baseline line 8) is now 3 MAY 1866", found["changed_dates"][0])
        event = OLD.replace("2 PLAC Milltown", "2 PLAC Milltown\n2 RESN privacy")
        found = self.report(self.person(event.replace("1877", "1866")), baseline=self.person(event))["diff"]
        self.assertEqual(len(found["changed_dates"]), 1)
        self.assert_hidden([found["changed_dates"], found["new_uncited"]], ("1877", "1866"))

    def test_a_new_private_fact_still_counts_as_new(self):
        old = self.person(MARK + OLD)
        found = self.report(old.replace("1 DEAT", "1 RESI\n2 DATE 1890\n1 DEAT"), baseline=old)["diff"]["new_uncited"]
        self.assertEqual(found, ["@I1@: RESI hidden for privacy"])
        self.assertEqual(self.report(old + "1 OCCU smith\n2 SOUR x\n", baseline=old)["diff"]["new_uncited"], [])

    # The registers

    def test_the_registers(self):
        (self.folder / "person-register.csv").write_text("person_id,preferred_label,living_status\nP-1,Eva Lind,\n", encoding="utf-8")
        (self.folder / "relationship-register.csv").write_text("relationship_id,person_a_id,relationship_type,person_b_id,status\n", encoding="utf-8")
        (self.folder / "event-register.csv").write_text(
            "event_id,person_ids,event_type,date_sorted,status\nE-1,P-1,birth,1866-05-03,Proven\nE-2,P-1,death,1888-05-03,Proven\n", encoding="utf-8")
        secrets = (*SECRETS, "Eva", "Lind", "1866", "1888")
        for name, body in HIDDEN.items():
            with self.subTest(name=name):
                found = self.report(self.person("1 REFN P-1\n" + body), "--case-dir", str(self.folder))["register_warnings"]
                self.assert_hidden(found, secrets)
                self.assertTrue(any("shares no word" in item for item in found))
                self.assertTrue(name.startswith("recent") or any("E-1" in item for item in found))
        text = " ".join(self.report(self.person("1 REFN P-1\n" + OLD), "--case-dir", str(self.folder))["register_warnings"])
        for word in ("Ada Test", "Eva Lind", "1866-05-03", "4 JUN 1899"):
            self.assertIn(word, text)

    def test_many_events_take_little_time(self):
        started = time.process_time()
        self.report(self.person(MARK + OLD + "1 CENS\n2 DATE 3 V 1880\n" * 10000))
        self.assertLess(time.process_time() - started, 8)

    def test_one_person_with_many_early_events_takes_little_time(self):
        """The check judges the privacy of a person once, not once for each event."""
        def seconds(count: int) -> float:
            body = "1 EVEN x\n2 TYPE Military\n2 DATE 1890\n" * count + "1 BIRT\n2 DATE 1900\n1 DEAT\n2 DATE 1960\n"
            started = time.process_time()
            self.found = self.report(self.person(body))
            return time.process_time() - started

        self.assertLess(seconds(20000), 12)
        self.assertEqual(self.found["age_review"][0].count("EVEN (Military) line"), 20000)
        for value in ("1877/79", "3 V 1877"):
            started = time.process_time()
            self.report(self.person(OLD + "1 CENS\n" + f"2 DATE {value}\n" * 10000))
            self.assertLess(time.process_time() - started, 12)

    def test_a_new_mark_gives_no_new_warning(self):
        """The comparison reads the facts, also those that the message hides."""
        dead = "1 DEAT\n2 DATE 1899\n"
        trees = {f"date {value}": (self.person("{}1 BIRT\n2 DATE " + value + "\n" + dead), "format") for value in ("1877?", "3 V 1877", "31 APR 1877", "1877/79")}
        trees["kind"] = self.person("{}1 BIRT\n2 DATE 1877\n1 EVEN x\n2 TYPE Military\n2 DATE 1860\n" + dead), "age"
        trees["census age"] = self.person("{}1 BIRT\n2 DATE 1877\n1 CENS\n2 DATE 1890\n2 AGE 40y\n" + dead), "age"
        trees["age at death"] = self.person("{}1 BIRT\n2 DATE 1877\n" + dead + "2 AGE 50y\n"), "chronology"
        partner = self.person("1 BIRT\n2 DATE 1820\n" + dead, "@I2@", "Bo /Roe/")
        trees["couple"] = self.person("{}1 BIRT\n2 DATE 1877\n" + dead) + partner + "0 @F1@ FAM\n1 HUSB @I2@\n1 WIFE @I1@\n", "age"
        trees["age at marriage"] = (self.person("{}1 BIRT\n2 DATE 1870\n" + dead) + "0 @F1@ FAM\n1 HUSB @I1@\n1 MARR\n2 DATE 1895\n2 HUSB\n3 AGE 60y\n", "age")
        trees["siblings"] = (self.person("{}1 BIRT\n2 DATE 3 MAY 1877\n" + dead) + self.person("1 BIRT\n2 DATE 3 AUG 1877\n" + dead, "@I2@", "Bo /Roe/")
                             + self.person("1 BIRT\n2 DATE 1850\n" + dead, "@I3@", "Eva /Roe/") + "0 @F1@ FAM\n1 WIFE @I3@\n1 CHIL @I1@\n1 CHIL @I2@\n", "chronology")
        lists = ("format_warnings", "chronology_warnings", "age_review", "parent_age_review", "conflicting_dates", "uncited")
        for name, (tree, kind) in trees.items():
            open_, marked = tree.replace("{}", ""), tree.replace("{}", "1 RESN privacy\n")
            for before, after in ((open_, marked), (marked, open_)):
                with self.subTest(name=name, marked=after == marked):
                    found = self.report(after, baseline=before)
                    self.assertEqual({key: found["diff"][f"new_{key}"] for key in lists}, {key: [] for key in lists})
                    self.assertTrue(found[{"format": "format_warnings", "age": "age_review", "chronology": "chronology_warnings"}[kind]])
            # A warning that is new still shows, without the hidden value.
            found = self.report(marked, baseline=self.person("1 RESN privacy\n" + dead))["diff"]
            fresh = found["new_format_warnings"] + found["new_chronology_warnings"] + found["new_age_review"]
            with self.subTest(name=name, case="new"):
                self.assertTrue(fresh)
                self.assert_hidden(fresh, ("1877", "Military", "means a birth", "57 years", "92 days", "day 31"))
        found = self.report(self.person(MARK + "1 BIRT\n2 DATE 1878?\n" + dead), baseline=self.person(MARK + "1 BIRT\n2 DATE 1877?\n" + dead))["diff"]["new_format_warnings"]
        self.assertEqual(len(found), 1)
        self.assert_hidden(found, ("1877", "1878"))

    def test_a_source_text_with_the_name_of_another_hidden_person(self):
        """A given name and a surname of one hidden person hide a page and a title on each record."""
        def sources(page: str, title: str = "Letters", living: str = "Alice /Kalns/", more: str = "", body: str = "1 BIRT\n2 DATE 1977\n") -> dict:
            text = (self.person(f"{OLD}1 OCCU x\n2 SOUR @S1@\n3 PAGE {page}\n", name="Ivo /Kalns/") + self.person(body, "@I2@", living)
                    + self.person("1 BIRT\n2 DATE 1988\n", "@I3@", "Mary /Roe/") + f"0 @S1@ SOUR\n1 TITL {title}\n{more}")
            found, = self.report(text, "--list-sources")["sources"]
            shown = self.run_check(text, "--list-sources")
            for value in (found["page"], found["title"]):
                self.assertIn(value, shown)
            return found

        for page in ("page 9, letter to Alice Kalns", "KALNS, Alice, p. 9", "p. 9 Kalns/Alice", "Álice Kalns", "letter to Alice\n4 CONC  Kalns"):
            with self.subTest(page=page):
                self.assertEqual(sources(page)["page"], "page text hidden for privacy (line 15)")
        for page in ("Kalns family, p. 4", "Alice, p. 4", "Mary Kalns, p. 4", "Alice Roe, p. 4", "akt 12, k. 4", "л. 12 об.", "арк. 7", "Bl. 3, Nr. 12", "act 7, f. 12"):
            with self.subTest(page=page):
                self.assertEqual(sources(page)["page"], page)
        self.assertEqual(sources("p. 4", "Letters of Alice Kalns")["title"], "title hidden for privacy (line 25)")
        self.assertEqual(sources("p. 4", "The Kalns family")["title"], "The Kalns family")
        found = sources("p. 4", more="1 AUTH Alice Kalns\n1 REPO @R1@\n2 CALN Alice Kalns 7\n0 @R1@ REPO\n1 NAME Alice Kalns collection\n")
        self.assertNotIn("Alice", json.dumps(found))
        self.assertIn("hidden", sources("letter to Alice Berg", living="Alice /Kalns/\n2 _MARNM Alice Berg")["page"])
        self.assertIn("hidden", sources("letter to Alice Berg", living="Alice Berg")["page"])
        self.assertIn("hidden", sources("Bo Roe, p. 4", living="Bo /Roe/")["page"])
        self.assertEqual(sources("Martin, p. 4", living="Martin /Martin/")["page"], "Martin, p. 4")
        self.assertEqual(sources("letter to Alice Kalns", body=OLD)["page"], "letter to Alice Kalns")
        plain = self.person(OLD + "1 OCCU x\n2 SOUR Letters of Alice Kalns\n", name="Ivo /Kalns/") + self.person("1 BIRT\n2 DATE 1977\n", "@I2@", "Alice /Kalns/")
        self.assertNotIn("Alice", self.run_check(plain, "--list-sources"))
        self.assertIn("title hidden for privacy (line 14)", self.run_check(plain, "--list-sources"))

    def test_the_source_list_of_many_namesakes_takes_little_time(self):
        people = "".join(self.person(f"1 BIRT\n2 DATE 1977\n2 SOUR @S1@\n3 PAGE Alice Roe, letter {n}\n", f"@I{n}@", "Alice /Kalns/") for n in range(8000))
        text = people + "0 @S1@ SOUR\n1 TITL Letters\n"
        started = time.process_time()
        self.report(text, "--list-sources")
        self.assertLess(time.process_time() - started, 12)

    def test_a_register_text_with_the_name_of_another_hidden_person(self):
        (self.folder / "relationship-register.csv").write_text("relationship_id,person_a_id,relationship_type,person_b_id,status\n", encoding="utf-8")
        (self.folder / "person-register.csv").write_text(
            "person_id,preferred_label,living_status,candidate_status\nP-1,Alice Kalns,deceased,merged into Alice Kalns\nP-2,Bo Roe,deceased,merged into P-0007\n", encoding="utf-8")
        text = (self.person("1 REFN P-1\n" + OLD) + self.person("1 REFN P-2\n" + OLD, "@I3@", "Eva /Lind/"))
        found = " ".join(self.report(text, "--case-dir", str(self.folder))["register_warnings"])
        self.assertIn("names Alice Kalns", found)
        found = " ".join(self.report(text + self.person("1 BIRT\n2 DATE 1977\n", "@I2@", "Alice /Kalns/"), "--case-dir", str(self.folder))["register_warnings"])
        self.assertNotIn("Alice", found)
        for part in ("Ada Test", "Bo Roe", "'merged into P-0007'", "'merged'"):
            self.assertIn(part, found)

    # The new items

    def test_births_marriages_and_deaths_stand_first_in_a_long_list(self):
        """Q1782"""
        def people(count: int, body: str = "") -> str:
            return "".join(self.person(f"1 OCCU smith\n1 RESI\n2 DATE 1830\n1 BIRT\n2 DATE 1810\n1 DEAT\n2 DATE 1901\n{body}", f"@I{n}@", "Bo /Roe/") for n in range(count))

        def listed(text: str, title: str = "Assertions without SOUR citation", baseline: str | None = None) -> list[str]:
            return [line.split(": ")[-1].split()[0] for line in self.run_check(text, baseline=baseline).split(f"\n{title}: ")[1].split("\n\n")[0].splitlines() if line.startswith("  - line")]

        tags = listed(people(60))
        self.assertEqual((len(tags), set(tags)), (40, {"BIRT", "DEAT"}))
        self.assertEqual(listed(people(60), "New uncited assertions", ""), tags)
        # A list that is not cut keeps the order of the file, and so does JSON.
        self.assertEqual(listed(people(8)), ["NAME", "OCCU", "RESI", "BIRT", "DEAT"] * 8)
        self.assertEqual([item.split(": ")[-1].split()[0] for item in self.report(people(60))["uncited_assertions"]], ["NAME", "OCCU", "RESI", "BIRT", "DEAT"] * 60)
        # A hidden person and a couple stand first too, and other facts fill the rest of the list.
        text = people(9).replace("1 BIRT\n2 DATE 1810\n1 DEAT\n2 DATE 1901\n", "1 IDNO 7\n") + self.person(MARK + OLD, "@H@") + "0 @F1@ FAM\n1 HUSB @I1@\n1 MARR\n2 DATE 1850\n"
        tags = listed(text + people(1, "1 BURI\n2 DATE 1901\n").replace("@I0@", "@I99@"))
        self.assertEqual(sorted(tags[:5]), ["BIRT", "BIRT", "DEAT", "DEAT", "MARR"])
        self.assertEqual(tags[5], "BURI")

    def test_a_gap_above_a_link_without_a_citation(self):
        """Q1783"""
        def tree(first: str = "", second: str = "", more: str = "", start: str = "") -> str:
            return (self.person(OLD.replace("1877", "1890") + f"1 FAMC @F2@\n{first}{start}", "@I1@", "Mia /Oak/") + self.person(f"1 SEX F\n{OLD}1 FAMC @F1@\n{second}1 FAMS @F2@\n", "@I2@", "Rosa /Mill/")
                    + self.person("1 SEX M\n1 BIRT\n2 DATE 1840\n1 FAMS @F1@\n", "@I3@", "Karl /Mill/") + self.person("1 SEX F\n1 BIRT\n2 DATE 1845\n1 FAMS @F1@\n", "@I4@", "Ada /Roe/")
                    + "0 @F1@ FAM\n1 HUSB @I3@\n1 WIFE @I4@\n1 CHIL @I2@\n0 @F2@ FAM\n1 WIFE @I2@\n1 CHIL @I1@\n" + more)

        def gaps(text: str) -> dict:
            found = self.report(text, "--list-gaps", "I1")["gaps"]["ancestors"]
            self.text = self.run_check(text, "--list-gaps", "I1")
            return {item["id"]: item["uncited_links_below"] for item in found}

        cite = "2 SOUR x\n"
        self.assertEqual(gaps(tree(cite, "")), {"@I1@": [], "@I3@": [24], "@I4@": [24]})
        self.assertIn("    above an uncited parent link: line 24\n", self.text)
        self.assertEqual(self.text.count("above an uncited"), 2)
        self.assertEqual(self.text.count("may be no ancestor"), 1)
        # The nearest link stands first.
        self.assertEqual(gaps(tree())["@I3@"], [13, 23])
        self.assertIn("    above 2 uncited parent links: lines 13 and 23\n", self.text)
        for name, text in (("links", tree(cite, cite)), ("birth", tree(cite, "").replace("1 SEX F\n1 BIRT\n2 DATE 3 MAY 1877\n", "1 SEX F\n1 BIRT\n2 DATE 3 MAY 1877\n2 SOUR x\n")),
                           ("family", tree(cite, "").replace("0 @F1@ FAM\n", "0 @F1@ FAM\n1 SOUR x\n")), ("CHIL", tree(cite, "").replace("1 CHIL @I2@\n", "1 CHIL @I2@\n2 SOUR x\n"))):
            with self.subTest(name=name):
                self.assertEqual(gaps(text), {"@I1@": [], "@I3@": [], "@I4@": []})
                self.assertNotIn("uncited", self.text)
        # A second way up with a citation on each link is enough.
        second = self.person("1 SEX M\n1 BIRT\n2 DATE 1868\n1 FAMC @F1@\n2 SOUR x\n1 FAMS @F2@\n", "@I5@", "Jan /Mill/")
        found = gaps(tree(cite, "", second).replace("0 @F2@ FAM\n", "0 @F2@ FAM\n1 HUSB @I5@\n").replace("1 WIFE @I4@\n1 CHIL @I2@\n", "1 WIFE @I4@\n1 CHIL @I2@\n1 CHIL @I5@\n"))
        self.assertEqual(found, {"@I3@": [], "@I4@": []})
        # The same lines as in the answer of --kinship.
        lines = [int(item.split(":")[0].split()[1]) for item in self.report(tree(), "--kinship", "I1", "I3")["kinship"]["uncited_links"]]
        self.assertEqual(lines, [13, 23])

    def test_a_place_with_added_parts(self):
        """Q1786"""
        def places(before: str, after: str, mark: str = "") -> list[str]:
            body = f"{mark}1 BIRT\n2 DATE 1850\n2 PLAC {{}}\n1 DEAT\n2 DATE 1899\n"
            found = self.report(self.person(body.replace("{}", after)), baseline=self.person(body.replace("{}", before)))["diff"]
            self.assertFalse(found["extended_places"] and found["changed_places"])
            return found["extended_places"]

        found, = places("Brest", "Brest, Finistère, France")
        self.assertTrue(found.startswith("@I1@: BIRT PLAC Brest (baseline line 9) is now Brest, Finistère, France (current line 9)."), found)
        self.assertIn("Check that the source gives the added parts", found)
        self.assertIn("\nPlaces with added parts: 1\n", self.run_check(self.person("1 BIRT\n2 PLAC Brest, France\n"), baseline=self.person("1 BIRT\n2 PLAC Brest\n")))
        for before, after in (("Łomża", "Łomża, Polska"), ("Лида", "Лида, Гродненская губерния"), ("Neudorf", "Neudorf (Kreis Lyck)"), ("Kent, England", "Testford, Kent, England")):
            with self.subTest(after=after):
                self.assertEqual(len(places(before, after)), 1)
        for before, after in (("Brest, France", "Brest ,  France"), ("Brest", "BREST"), ("Brest", "Brest"), ("Łomża, Polska", "łomża , polska"), ("Львів, Україна", "Україна, Львів"),
                              ("Гродно", "гродно"), ("Köln, Preußen", "KÖLN, Preußen"), ("Brest, France", "Brest"), ("Brest", "Bremen, Germany"), ("unknown", "Brest, France"), ("Brest", "Brest, , ")):
            with self.subTest(before=before, after=after):
                self.assertEqual(places(before, after), [])
        for mark in (MARK, "1 RESN privacy\n"):
            self.assert_hidden(places("Milltown", "Milltown, Oldville", mark))
            self.assertEqual(len(places("Milltown", "Milltown, Oldville", mark)), 1)
        # Two events: one place grew and one has another name.
        body = "1 BIRT\n2 PLAC {}\n1 DEAT\n2 DATE 1899\n2 PLAC {}\n"
        found = self.report(self.person(body.format("Brest, France", "Kiel")), baseline=self.person(body.format("Brest", "Lida")))["diff"]
        self.assertEqual((len(found["extended_places"]), len(found["changed_places"])), (1, 1))

    def test_people_whom_an_edit_newly_linked(self):
        """Q1777"""
        def tree(otto: str = "", family: str = "", more: str = "", jan: str = "", husband: str = "1 HUSB @I3@\n", wife: str = "1 WIFE @I2@\n") -> str:
            return (self.person(OLD + otto, "@I1@", "Otto /Oak/") + self.person(OLD + "1 FAMS @F2@\n" * bool(wife), "@I2@", "Rosa /Mill/")
                    + self.person(OLD + jan + "1 FAMS @F2@\n" * bool(husband), "@I3@", "Jan /Oak/") + self.person(OLD + "1 FAMC @F2@\n", "@I4@", "Mia /Oak/")
                    + f"0 @F2@ FAM\n{husband}{wife}1 CHIL @I4@\n{family}{more}")

        def links(after: str, before: str = tree()) -> list[str]:
            found = self.report(after, baseline=before)["diff"]["new_family_links"]
            self.text = self.run_check(after, baseline=before)
            self.assertEqual(f"\nNew family links: {len(found)}\n" in self.text, bool(found))
            return found

        famc, chil = "1 FAMC @F2@\n2 SOUR x\n", "1 CHIL @I1@\n"
        for name, after in (("both sides", tree(famc, chil)), ("FAMC", tree(famc)), ("CHIL", tree("", chil))):
            with self.subTest(name=name):
                found, = links(after)
                self.assertIn(": Otto Oak is now a child of Jan Oak and Rosa Mill. ", found)
                self.assertTrue(found.startswith("@I1@ in @F2@ (current line "))
        # Another order, the second side of a link, a citation and a new date are no new link.
        whole = tree(famc, chil)
        for name, before, after in (("order", whole, whole.replace("1 CHIL @I4@\n1 CHIL @I1@\n", "1 CHIL @I1@\n1 CHIL @I4@\n")), ("spouses", whole, whole.replace("1 HUSB @I3@\n1 WIFE @I2@\n", "1 WIFE @I2@\n1 HUSB @I3@\n")),
                                    ("second side", tree(famc), whole), ("citation", tree("1 FAMC @F2@\n", chil), whole), ("date", whole, whole.replace("1877", "1878")),
                                    ("family ID", whole, whole.replace("@F2@", "@F7@")), ("lost link", whole, tree()), ("same", whole, whole),
                                    ("disproven", tree(), tree("1 FAMC @F2@\n2 STAT disproven\n", chil)), ("missing family", tree(), tree("1 FAMC @F9@\n"))):
            with self.subTest(name=name):
                self.assertEqual(links(after, before), [])
        self.assertIn("Otto Oak is now an adopted child of Jan Oak and Rosa Mill. ", links(tree("1 FAMC @F2@\n2 PEDI adopted\n", chil))[0])
        self.assertIn("Otto Oak is now a child of Jan Oak and a stepchild of Rosa Mill. ", links(tree("1 FAMC @F2@\n", chil + "2 _FREL Natural\n2 _MREL Step\n"))[0])
        self.assertIn("Otto Oak is now a child of", links(whole, tree("1 FAMC @F2@\n2 STAT disproven\n", chil))[0])
        # A new partner gives one line, with the children that the family had.
        found, = links(tree(), tree(wife=""))
        self.assertIn(": Rosa Mill is now a partner of Jan Oak and a parent of Mia Oak. ", found)
        found, = links(tree(more="0 @F3@ FAM\n1 HUSB @I1@\n1 WIFE @I4@\n"))
        self.assertIn(": Otto Oak is now a partner of Mia Oak. ", found)
        # Two new links side by side, one of them to a new person. A family of new people only is no new link.
        more = self.person(OLD + "1 FAMC @F2@\n", "@I8@", "Zoe /Oak/") + self.person(OLD + "1 FAMS @F8@\n", "@I9@", "Una /Fox/") + "0 @F8@ FAM\n1 WIFE @I9@\n"
        found = links(tree(famc, chil + "1 CHIL @I8@\n", more))
        self.assertEqual([item.split(": ", 1)[1].split(" is now")[0] for item in found], ["Otto Oak", "Zoe Oak"])
        self.assertEqual(links(tree(more=more.replace("1 FAMC @F2@\n", "") + "1 CHIL @I8@\n")), [])
        # Hidden people stay without a name, also if only one file marks them.
        for before, after in ((tree(), tree(MARK + famc, chil)), (tree(MARK), whole), (tree(), whole.replace("0 @F2@ FAM\n", "0 @F2@ FAM\n1 RESN privacy\n")), (tree(), tree("1 FAMC @F2@\n2 RESN privacy\n", chil))):
            found, = links(after, before)
            self.assertIn("@I1@ (name hidden for privacy) is now a child of", found)
            self.assertNotIn("Otto", self.text.split("New family links")[1].split("\n\n")[0])
        found, = links(whole.replace("0 @I3@ INDI\n", f"0 @I3@ INDI\n{MARK}"))
        self.assertIn("Otto Oak is now a child of @I3@ (name hidden for privacy) and Rosa Mill. ", found)

    def test_many_new_links_take_little_time(self):
        """Q1777"""
        people = [self.person(OLD, f"@I{n}@", "Bo /Roe/") for n in range(6000)]
        parents = self.person("1 SEX M\n" + OLD, "@A@", "Jan /Oak/")
        before = "".join(people) + parents + "0 @F1@ FAM\n1 HUSB @A@\n"
        started = time.process_time()
        found = self.report(before + "".join(f"1 CHIL @I{n}@\n" for n in range(6000)), baseline=before)["diff"]["new_family_links"]
        self.assertLess(time.process_time() - started, 25)
        self.assertEqual(len(found), 6000)

    # The second list of this review

    @staticmethod
    def part(text: str, title: str) -> str:
        """Return one printed list without its heading."""
        return next((block.split("\n", 1)[1] for block in text.split("\n\n") if re.match(re.escape(title) + r": \d+\n", block)), "")

    def test_the_comparison_comes_before_the_lists_of_the_tree(self):
        """Q1778"""
        old = self.person(OLD)
        new = old + "1 FAMC @F9@\n"
        text = self.run_check(new, baseline=old)
        order = ["File: ", "\nDangling references: 1", "\n== Diff vs baseline ==", "\nNew dangling references: 1", "\n== Whole tree ==",
                 "Assertions without SOUR citation", "\nResult: "]
        places = [text.find(word) for word in order]
        self.assertNotIn(-1, places)
        self.assertEqual(places, sorted(places))
        plain = self.run_check(new)
        self.assertNotIn("== ", plain)
        self.assertLess(plain.index("Dangling references: 1"), plain.index("Assertions without SOUR citation"))
        self.assertFalse([key for key in self.report(new, baseline=old)["diff"] if key.startswith("_")])

    def test_added_facts_of_one_person(self):
        """Q1776"""
        source = "0 @S1@ SOUR\n1 TITL Register\n"
        base = "1 BIRT\n2 DATE 1850\n1 DEAT\n2 DATE 1901\n"
        for name in ("Ada /Roe/", "Zofia /Żółkiewska/", "Анна /Мельник/", "Оксана /Їжак/", "Jürgen /Groß/"):
            with self.subTest(name=name):
                new = "1 BIRT\n2 DATE 1850\n1 OCCU Miller\n2 SOUR @S1@\n1 DEAT\n2 DATE 1901\n2 PLAC Milltown\n"
                text = self.run_check(self.person(new, name=name) + source, baseline=self.person(base, name=name) + source)
                shown = f"@I1@ {name.replace('/', '')}"
                self.assertEqual(self.part(text, "Added facts of records that the baseline holds").splitlines(), [
                    "  Check each against its source.", f"  - {shown}: OCCU Miller; cites a source without a page (current line 9)", f"  - {shown}: DEAT PLAC Milltown; no source (current line 13)"])

        def added(new: str, old: str = base) -> list[str]:
            return self.report(self.person(new) + source, baseline=self.person(old) + source)["diff"]["added_facts"]
        for new in (base, base.replace("1901", "1902"), base.replace("1 DEAT", "1 DEAT Y"), base + "1 NOTE A mill\n", base.replace("2 DATE 1901", "2 DATE 1901\n2 SOUR @S1@"),
                    "1 DEAT\n2 DATE 1901\n1 BIRT\n2 DATE 1850\n"):
            with self.subTest(new=new):
                self.assertEqual(added(new), [])
        # A new census before the old one is the added one.
        self.assertEqual(added(base + "1 CENS\n2 DATE 1861\n1 CENS\n2 DATE 1871\n", base + "1 CENS\n2 DATE 1871\n"), ["@I1@: CENS added (current line 11). Check it against its source."])
        found = self.report(self.person(base.replace("1850", "1851") + "1 BURI\n2 DATE 1901\n"), baseline=self.person(base))["diff"]
        self.assertEqual((len(found["changed_dates"]), len(found["added_facts"])), (1, 1))

    def test_added_facts_of_a_private_person(self):
        """Q1776: the line gives the kind of fact, not the name or the value."""
        for name, body in HIDDEN.items():
            for old, new in ((body, body + "1 OCCU Milltown baker\n"), (body.replace(MARK, ""), body + "1 OCCU Milltown baker\n"), (body, body.replace(MARK, "") + "1 OCCU Milltown baker\n")):
                with self.subTest(name=name):
                    found = self.report(self.person(new), baseline=self.person(old))["diff"]
                    self.assertEqual(len(found["added_facts"]), 1)
                    self.assert_hidden(found["added_facts"])
                    self.assert_hidden(self.part(self.run_check(self.person(new), baseline=self.person(old)), "Added facts of records that the baseline holds"))

    def twins(self, first: str, second: str, one: str = "Mia /Oak/", two: str = "Mia /Oak/") -> list[str]:
        found = self.report(self.person("1 FAMC @F1@\n" + first, "@I1@", one) + self.person("1 FAMC @F1@\n" + second, "@I2@", two)
                            + "0 @F1@ FAM\n1 CHIL @I1@\n1 CHIL @I2@\n")
        return [item for item in found["possible_duplicates"] if "same parents" in item]

    def test_children_with_one_name_and_birth_year(self):
        """Q1785"""
        end = "1 DEAT\n2 DATE 1980\n"
        for name in ("Mia /Oak/", "Łucja /Żak/", "Анна /Мельник/", "Оксана /Їжак/", "Käthe /Groß/"):
            with self.subTest(name=name):
                self.assertEqual(self.twins("1 BIRT\n2 DATE 1899\n" + end, "1 BIRT\n2 DATE ABT 1899\n" + end, name, name), [
                    "@I1@ (line 5) and @I2@ (line 12): same parents, name and birth year. One child can have two records. Compare them before you merge or add people."])
        birth = "1 BIRT\n2 DATE 1899\n"
        for name, first, second, one, two in (
                ("other years", birth, "1 BIRT\n2 DATE 1901\n", "Mia /Oak/", "Mia /Oak/"),
                ("no given names", birth, birth, "/Oak/", "/Oak/"),
                ("unknown names", birth, birth, "Unknown /Oak/", "Unknown /Oak/"),
                ("other names", birth, birth, "Mia /Oak/", "Jan /Oak/"),
                ("no birth", "", "", "Mia /Oak/", "Mia /Oak/"),
                ("the first died", birth + "1 DEAT\n2 DATE 1899\n", birth + end, "Mia /Oak/", "Mia /Oak/"),
                ("a brother and a sister", birth + "1 SEX M\n", birth + "1 SEX F\n", "Sasha /Oak/", "Sasha /Oak/")):
            with self.subTest(name=name):
                self.assertEqual(self.twins(first + ("" if "DEAT" in first else end), second + ("" if "DEAT" in second else end), one, two), [])
        # One full birth date is in the older list already.
        full = "1 BIRT\n2 DATE 3 MAY 1899\n" + end
        self.assertEqual(self.twins(full, full), [])
        self.assert_hidden(self.twins(MARK + birth + end, birth + end, "Ada /Test/", "Ada /Test/"))

    def test_many_children_of_one_family_take_little_time(self):
        """Q1785"""
        people = "".join(self.person("1 FAMC @F1@\n1 BIRT\n2 DATE 1899\n1 DEAT\n2 DATE 1980\n", f"@I{n}@", f"Mia{'abcdefghij'[n % 10]} /Oak/") for n in range(4000))
        started = time.process_time()
        found = self.report(people + "0 @F1@ FAM\n" + "".join(f"1 CHIL @I{n}@\n" for n in range(4000)))
        self.assertLess(time.process_time() - started, 20)
        self.assertEqual(sum("same parents" in item for item in found["possible_duplicates"]), 10)

    def left(self, new: str, old: str) -> list[str]:
        self.text = self.run_check(self.person(new), baseline=self.person(old))
        return self.report(self.person(new), baseline=self.person(old))["diff"]["left_privacy_review"]

    def test_a_person_who_left_the_privacy_review(self):
        """Q1775"""
        year = date.today().year
        living, dead = f"1 BIRT\n2 DATE {year - 70}\n", "1 DEAT Y\n2 SOUR Letter\n"
        self.assertEqual(self.left(living + dead, living), ["@I1@ Ada Test (current line 9): no longer under privacy review, because DEAT now tells of a death. Check that a record gives the death."])
        self.assertIn("\nPeople no longer under privacy review: 1\n", self.text)
        self.assertIn("1 person no longer under privacy review", self.text.splitlines()[-1])
        self.assertIn("because BIRT has another date", self.left("1 BIRT\n2 DATE 1850\n", living)[0])
        for name, new, old in (("born 1850", "1 BIRT\n2 DATE 1850\n" + dead, "1 BIRT\n2 DATE 1850\n"), ("unchanged", living, living), ("other edit", living + "1 OCCU Miller\n", living),
                               ("still no birth", "1 OCCU Miller\n", ""), ("denied death", living + "1 DEAT N\n", living), ("old census", "1 CENS\n2 DATE 1841\n", "")):
            with self.subTest(name=name):
                self.assertEqual(self.left(new, old), [])
                self.assertEqual(self.part(self.text, "People no longer under privacy review"), "")
                self.assertNotIn("no longer under", self.text.splitlines()[-1])
        # A mark in one of the two files keeps the name out.
        for new, old in ((MARK + living + dead, MARK + living), (living + dead, MARK + living), (MARK + living + dead, living)):
            with self.subTest(new=new, old=old):
                found = self.left(new, old)
                self.assertEqual(len(found), 1)
                self.assertTrue(found[0].startswith("@I1@ (current line "), found)
                self.assert_hidden(self.part(self.text, "People no longer under privacy review"), (*SECRETS, str(year - 70)))

    def test_the_names_of_a_couple(self):
        """Q1780"""
        people = self.person(OLD, "@I1@", "Jan /Oak/") + self.person(OLD, "@I2@", "Rosa /Mill/")
        pair, date_line = "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n", "1 MARR\n2 DATE 1895\n"
        found = self.report(people + pair + date_line, baseline=people + pair)
        self.assertEqual(found["diff"]["changed"], ["@F1@ FAM Jan Oak and Rosa Mill"])
        self.assertIn("@F1@ Jan Oak and Rosa Mill: MARR 1895", found["uncited_assertions"])
        self.assertEqual(self.report(people + pair, baseline=people)["diff"]["added"], ["@F1@ FAM Jan Oak and Rosa Mill"])
        self.assertEqual(self.report(people, baseline=people + pair)["diff"]["removed"], ["@F1@ FAM Jan Oak and Rosa Mill"])
        for family, shown in (("0 @F1@ FAM\n1 WIFE @I2@\n", "@F1@ FAM Rosa Mill"), ("0 @F1@ FAM\n1 CHIL @I2@\n", "@F1@ FAM"), ("0 @F1@ FAM\n1 HUSB @I9@\n", "@F1@ FAM"),
                              (pair + MARK, "@F1@ FAM")):
            with self.subTest(family=family):
                self.assertEqual(self.report(people + family, baseline=people)["diff"]["added"], [shown])
        # Another name of a partner makes no new uncited marriage.
        renamed = people.replace("Rosa", "Roza")
        self.assertEqual([item for item in self.report(renamed + pair + date_line, baseline=people + pair + date_line)["diff"]["new_uncited"] if "MARR" in item], [])
        for name, body in HIDDEN.items():
            with self.subTest(name=name):
                mixed = self.person(body) + self.person(OLD, "@I2@", "Rosa /Mill/")
                found = self.report(mixed + pair + date_line, baseline=mixed + pair)
                self.assert_hidden([found["diff"]["changed"], [item for item in found["uncited_assertions"] if "@F1@" in item]], ("Ada", "Test"))
                clear = self.person(body.replace(MARK, "").replace("1 RESN privacy\n", ""))
                if clear != self.person(body):
                    self.assert_hidden(self.report(clear + pair + date_line, baseline=self.person(body) + pair)["diff"]["changed"], ("Ada", "Test"))

    def test_names_beside_the_ids(self):
        """Q1779"""
        def tree(birth: str, name: str = "Rosa /Mill/", more: str = "1 _TAG x\n", mark: str = "") -> str:
            return self.person(f"{mark}1 BIRT\n2 DATE {birth}\n1 DEAT\n2 DATE 1860\n{more}", "@I100@", name)
        for name in ("Rosa /Mill/", "Zofia /Żółkiewska/", "Анна /Мельник/", "Оксана /Їжак/", "Jürgen /Groß/"):
            with self.subTest(name=name):
                text = self.run_check(tree("1872", name, ""), baseline=tree("1840", name))
                shown = f"@I100@ {name.replace('/', '')}"
                self.assertIn(f"  - {shown}: BIRT DATE 1840 (baseline line 8) is now 1872", self.part(text, "Replaced birth, baptism, marriage, death and burial dates"))
                for title in ("Facts or citations removed", "New chronology warnings", "Chronology warnings"):
                    shown_in = self.run_check(tree("1872", name, "")) if title == "Chronology warnings" else text
                    self.assertTrue(self.part(shown_in, title).endswith(f"\n  Names: {shown}"), title)
        # The JSON keeps the bare ID, and an edited name makes no old warning new.
        found = self.report(tree("1872", "Roza /Mill/"), baseline=tree("1872"))
        self.assertTrue(found["chronology_warnings"][0].startswith("@I100@: "))
        self.assertEqual(found["diff"]["new_chronology_warnings"], [])
        for name, mark, old_mark in (("Ada /Test/", MARK, MARK), ("Ada /Test/", MARK, ""), ("Ada /Test/", "", MARK), ("", "", "")):
            with self.subTest(name=name, mark=mark, old_mark=old_mark):
                text = self.run_check(tree("1872", name, "", mark), baseline=tree("1840", name, mark=old_mark)).split("== Whole tree ==")[0]
                self.assert_hidden([self.part(text, title) for title in (
                    "Changed records", "Replaced birth, baptism, marriage, death and burial dates", "New chronology warnings", "Facts or citations removed")], ("Ada", "Test"))
                self.assertNotIn("  Names:", text)
                self.assertRegex(self.part(text, "Facts or citations removed"), r"^  - @I100@: ")
        # A private person beside another one: one name only.
        text = self.run_check(tree("1872") + self.person(MARK + "1 BIRT\n2 DATE 1872\n1 DEAT\n2 DATE 1860\n"))
        self.assertIn("\n  Names: @I100@ Rosa Mill\n", text)
        self.assertEqual(self.part(text, "Chronology warnings").count("  - "), 2)

    def test_an_old_event_of_a_person_without_a_birth_date(self):
        """Q835"""
        found = self.report(self.person("1 CENS\n2 DATE 1841\n") + self.person("", "@I2@", "Bo /Roe/"))
        self.assertEqual(found["historic_by_own_event"], [
            "line 5: @I1@ Ada Test has no usable birth date and no confirmed death, but CENS on line 7 is older than the privacy window."])
        self.assertEqual(len(found["privacy_not_assessed_people"]), 1)
        self.assertIn("@I2@", found["privacy_not_assessed_people"][0])
        year = date.today().year
        for name, body in (("name only", ""), ("recent census", f"1 CENS\n2 DATE {year - 60}\n"), ("an old and a recent event", f"1 CENS\n2 DATE 1841\n1 RESI\n2 DATE {year - 20}\n"),
                           ("no date", "1 CENS\n2 PLAC Milltown\n"), ("open end", "1 RESI\n2 DATE FROM 1841\n"), ("after", "1 RESI\n2 DATE AFT 1841\n"),
                           ("short year", "1 CENS\n2 DATE 41\n"), ("denied event", "1 CENS N\n2 DATE 1841\n")):
            with self.subTest(name=name):
                found = self.report(self.person(body))
                self.assertEqual((found["historic_by_own_event"], len(found["privacy_not_assessed_people"])), ([], 1))
        self.assert_hidden(self.report(self.person(MARK + "1 CENS\n2 DATE 1841\n"))["historic_by_own_event"])

    # Ranges and open dates

    def test_ranges_and_open_dates_in_the_wrong_order(self):
        """Q1028: only dates that no reading can put in order give a warning."""
        def order(birth: str, event: str, tag: str = "DEAT", name: str = "Ada /Test/") -> list[str]:
            return self.report(self.person(f"1 BIRT\n2 DATE {birth}\n1 {tag}\n2 DATE {event}\n", name=name))["chronology_warnings"]

        for name in ("Ada /Test/", "Łucja /Żak/", "Анна /Мельник/", "Оксана /Їжак/", "Jürgen /Groß/"):
            for birth, death in (("1860", "BET 1840 AND 1845"), ("BET 1860 AND 1865", "BEF 1850"), ("AFT 1860", "BEF 1860"), ("AFT 1860", "1850"), ("3 MAY 1850", "BEF 1849")):
                with self.subTest(name=name, birth=birth, death=death):
                    found = order(birth, death, name=name)
                    self.assertEqual(found, ["@I1@: death before birth (DEAT line 10, BIRT line 8)"] if (birth, death) != ("AFT 1860", "BEF 1860") else [])
        for birth, death in (("1850", "BEF 1850"), ("3 MAY 1850", "BEF 1850"), ("1850", "AFT 1840"), ("BEF 1880", "1850"), ("BEF 1880", "BEF 1850"), ("AFT 1850", "AFT 1840"), ("AFT 1850", "1850"),
                             ("BET 1860 AND 1865", "BET 1863 AND 1870"), ("BET 1860 AND 1865", "BET 1850 AND 1860"), ("ABT 1860", "BEF 1850"), ("1860", "ABT 1855"), ("EST 1860", "BET 1840 AND 1850"),
                             ("1860", "BET ABT 1840 AND 1845"), ("1860", "BET 1845 AND 1840"), ("1860", "BEF 1849/50"), ("1860", "BEF 1850\n3 PHRASE perhaps"), ("1860", "FROM 1840 TO 1845"), ("1860", "BEF"), ("1860", "BEF spring 1850")):
            with self.subTest(birth=birth, death=death):
                self.assertEqual(order(birth, death), [])
        for tag, word in (("CENS", "census"), ("BURI", "burial")):
            with self.subTest(tag=tag):
                self.assertEqual(order("1860", "BET 1840 AND 1845", tag), [f"@I1@: {word} before birth ({tag} line 10, BIRT line 8)"])
                self.assertEqual(order("1860", "BEF 1860", tag), [])
                self.assertEqual(order("1860", "AFT 1840", tag), [])
        self.assertEqual(order("1860", "BEF 1870", "CHR"), [])
        # A census in a range after an open death, and one that can stand before it.
        late = "1 DEAT\n2 DATE BEF 1850\n1 CENS\n2 DATE {}\n"
        self.assertEqual(self.report(self.person(late.format("AFT 1860")))["chronology_warnings"], ["@I1@: census after death (CENS line 10, DEAT line 8)"])
        self.assertEqual(self.report(self.person(late.format("AFT 1840")))["chronology_warnings"], [])
        # A denied or doubtful death gives no order.
        for value in ("DEAT N", "DEAT perhaps"):
            self.assertEqual(self.report(self.person(f"1 BIRT\n2 DATE 1860\n1 {value}\n2 DATE BEF 1850\n"))["chronology_warnings"], [])

    def test_ranges_of_parents_and_children(self):
        """Q1028"""
        def family(child: str, parent: str, link: str = "") -> list[str]:
            return self.report(self.person(f"1 BIRT\n2 DATE {parent}\n1 FAMS @F1@\n") + self.person(f"1 BIRT\n2 DATE {child}\n1 FAMC @F1@\n{link}", "@I2@", "Bo /Roe/")
                               + "0 @F1@ FAM\n1 WIFE @I1@\n1 CHIL @I2@\n")["chronology_warnings"]
        for child, parent in (("BEF 1840", "BET 1850 AND 1860"), ("BET 1830 AND 1835", "AFT 1850"), ("1840", "AFT 1850")):
            with self.subTest(child=child, parent=parent):
                self.assertEqual(family(child, parent), ["@I2@: born before parent @I1@ (BIRT line 13, @I1@ BIRT line 8)"])
                for link in ("2 PEDI adopted\n", "2 PEDI foster\n"):
                    self.assertEqual(family(child, parent, link), [])
        for child, parent in (("BEF 1880", "1850"), ("AFT 1840", "1850"), ("BET 1840 AND 1880", "BET 1845 AND 1850"), ("ABT 1840", "AFT 1850")):
            with self.subTest(child=child, parent=parent):
                self.assertEqual(family(child, parent), [])

    def test_the_order_of_open_dates_of_a_hidden_person(self):
        """Q1028: the warning names the lines, not the person or the dates."""
        for name, body in (("record", MARK + "1 BIRT\n2 DATE BET 1877 AND 1878\n1 DEAT\n2 DATE BEF 1866\n"), ("birth", "1 BIRT\n2 RESN privacy\n2 DATE BET 1877 AND 1878\n1 DEAT\n2 DATE BEF 1866\n")):
            with self.subTest(name=name):
                self.assertEqual(len(self.report(self.person(body))["chronology_warnings"]), 1)
                self.assert_hidden(self.report(self.person(body))["chronology_warnings"], (*SECRETS, "1866", "1878"))
                shown = self.part(self.run_check(self.person(body)), "Chronology warnings").splitlines()
                self.assertIn("hidden for privacy", shown[0])
                self.assert_hidden(shown[0], ("Ada", "Test", "1877", "1878"))
                self.assertEqual(len(shown), 1)

    # Marks that an edit removed

    def test_a_removed_privacy_mark_still_hides_in_the_comparison(self):
        """The comparison follows the mark of either file. The lists for the whole tree follow the new file."""
        rest = ("0 @I2@ INDI\n1 NAME Bo /Roe/\n1 BIRT\n2 DATE 1700\n1 DEAT\n2 DATE 1702\n1 FAMS @F1@\n0 @I3@ INDI\n1 NAME Cy /Roe/\n1 BIRT\n2 DATE 1800\n1 DEAT\n2 DATE 1890\n"
                "1 FAMC @F1@\n0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n1 CHIL @I3@\n")
        old = "1 SEX F\n1 BIRT\n2 DATE 3 MAY 1811\n2 PLAC Milltown\n1 DEAT\n2 DATE 1813\n1 OCCU smith\n1 FAMS @F1@\n"
        new = ("1 SEX M\n1 BIRT\n2 DATE 4 JUN 1831\n2 PLAC Oldville\n1 DEAT\n2 DATE 1823\n1 DEAT\n2 DATE 1829\n1 OCCU baker\n1 CENS\n2 DATE 1845\n1 RESI\n2 DATE 31 FEB 1846\n1 FAMS @F1@\n")
        secrets = ("Ada", "Test", "Eva", "Yow", "1811", "1813", "1831", "1823", "1829", "1845", "1846", "1847", "MAY", "JUN", "Milltown", "Oldville", "smith", "baker")
        for name in ("Ada /Test/", "Eva /Yow/"):
            for before, after in ((MARK, ""), ("", MARK), (MARK, MARK), ("1 _PRIV Y\n", "")):
                with self.subTest(name=name, before=before, after=after):
                    trees = self.person(after + new, name=name) + rest + "1 MARR\n2 DATE 1847\n", self.person(before + old) + rest
                    found = self.report(trees[0], baseline=trees[1])
                    self.assert_hidden(found["diff"], secrets)
                    self.assertIn("@I1@: DEAT hidden for privacy", found["diff"]["new_uncited"])
                    self.assertTrue(all(found["diff"][key] for key in ("new_format_warnings", "new_chronology_warnings", "new_age_review", "new_parent_age_review")))
                    text = self.run_check(trees[0], baseline=trees[1]).split("== Diff vs baseline ==")[1].split("== Whole tree ==")
                    self.assert_hidden(text[0], secrets)
                    self.assertEqual("DEAT 1823" in self.run_check(trees[0]), not after)
        # The mark of one event hides that event only.
        trees = self.person(new) + rest, self.person(old.replace("2 DATE 3 MAY", "2 RESN privacy\n2 DATE 3 MAY")) + rest
        self.assert_hidden(self.report(trees[0], baseline=trees[1])["diff"], ("MAY", "JUN", "1811", "1831", "Milltown", "Oldville"))
        text = self.run_check(trees[0], baseline=trees[1]).split("== Whole tree ==")[0]
        self.assert_hidden(text, ("MAY", "JUN", "1811", "1831", "Milltown", "Oldville"))
        self.assertIn("@I1@ Ada Test: DEAT 1823", text)
        # Without a removed mark the values stay.
        self.assertIn("@I1@ Ada Test: OCCU baker", self.report(self.person(new) + rest, baseline=self.person(old) + rest)["diff"]["new_uncited"])

    # The second look at this review

    def test_gaps_above_a_child_with_one_marked_family(self):
        """One of two parent families has a mark. The other line goes on, and the marked parent stays out."""
        tree = (self.person("1 SEX F\n1 BIRT\n2 DATE 1850\n1 FAMC @F1@\n1 FAMC @F2@\n", "@I1@", "Mia /Oak/") + self.person("1 SEX M\n1 BIRT\n2 DATE 1820\n1 DEAT Y\n1 FAMS @F1@\n", "@I2@")
                + self.person("1 SEX F\n1 BIRT\n2 DATE 1822\n1 DEAT Y\n1 FAMS @F2@\n", "@I3@", "Eve /Roe/") + "0 @F1@ FAM\n1 HUSB @I2@\n1 CHIL @I1@\n1 RESN confidential\n0 @F2@ FAM\n1 WIFE @I3@\n1 CHIL @I1@\n")
        found = self.report(tree, "--list-gaps", "@I1@")["gaps"]
        self.assertEqual([(item["id"], item["uncited_links_below"]) for item in found["ancestors"]], [("@I3@", [11])])
        self.assert_hidden(found, ("Ada", "Test", "@I2@", "@F1@"))
        self.assert_hidden(self.run_check(tree, "--list-gaps", "@I1@"), ("Ada", "Test", "@I2@", "@F1@", "line 10"))

    def test_an_old_event_beside_a_recent_family(self):
        """Q835: an event of the person or of the family inside the window keeps the person on the review list."""
        year = date.today().year
        def historic(own: str = "", family: str = "", child: str = "", more: str = "") -> int:
            found = self.report(self.person(f"1 CENS\n2 DATE 1910\n{own}1 FAMS @F1@\n") + self.person(f"1 FAMC @F1@\n{child}", "@I2@", "Bo /Roe/") + f"0 @F1@ FAM\n1 WIFE @I1@\n1 CHIL @I2@\n{family}" + more)
            listed = any("@I1@" in item for item in found["privacy_not_assessed_people"])
            self.assertNotEqual(listed, any("@I1@" in item for item in found["historic_by_own_event"]))
            return not listed
        old = "1 BIRT\n2 DATE 1901\n1 DEAT\n2 DATE 1905\n"
        for quiet in ({}, {"family": "1 MARR\n2 DATE 1900\n"}, {"family": "1 MARR\n2 PLAC Milltown\n"}, {"child": old}, {"child": f"1 BIRT\n2 DATE 1840\n1 DEAT\n2 DATE {year - 40}\n"}, {"child": f"1 BAPM\n2 DATE 1840\n1 RESI\n2 DATE {year - 40}\n"}, {"own": f"1 CHAN\n2 DATE {year}\n"}, {"family": f"1 CHAN\n2 DATE {year}\n"}):
            with self.subTest(quiet=quiet):
                self.assertTrue(historic(**quiet))
        grandchild = "1 FAMS @F2@\n"
        for recent in ({"family": f"1 MARR\n2 DATE {year - 30}\n"}, {"family": "1 MARR\n2 DATE AFT 1900\n"}, {"child": f"1 BIRT\n2 DATE {year - 30}\n"}, {"child": f"1 RESI\n2 DATE {year - 30}\n"}, {"child": f"1 BIRT\n2 DATE AFT 1840\n1 RESI\n2 DATE {year - 40}\n"},
                       {"own": f"1 _MILT Army\n2 DATE {year - 60}\n"}, {"own": "1 RESI\n2 DATE FROM 1910\n"},
                       {"child": grandchild, "more": f"0 @F2@ FAM\n1 HUSB @I2@\n1 MARR\n2 DATE {year - 30}\n"},
                       {"child": grandchild, "more": self.person(f"1 BIRT\n2 DATE {year - 30}\n", "@I3@", "Cy /Roe/") + "0 @F2@ FAM\n1 HUSB @I2@\n1 CHIL @I3@\n"}):
            with self.subTest(recent=recent):
                self.assertFalse(historic(**recent))
        text = self.run_check(self.person("1 CENS\n2 DATE 1910\n1 FAMS @F1@\n") + f"0 @F1@ FAM\n1 WIFE @I1@\n1 MARR\n2 DATE {year - 30}\n")
        self.assertIn("@I1@ may be living", text)

    def test_the_names_of_a_couple_who_may_be_living(self):
        """Q1780: no birth and no death, but a recent marriage or child."""
        year = date.today().year
        people = self.person("1 FAMS @F1@\n") + self.person("1 FAMS @F1@\n", "@I2@", "Eve /Yow/")
        child = self.person(f"1 BIRT\n2 DATE {year - 40}\n1 FAMC @F1@\n", "@I3@", "Cy /Roe/")
        for family in (f"1 MARR\n2 DATE {year - 42}\n", "1 CHIL @I3@\n1 MARR\n2 DATE 1870\n", "1 MARR\n2 PLAC Milltown\n"):
            with self.subTest(family=family):
                old = self.person("1 FAMS @F1@\n") + self.person("", "@I2@", "Eve /Yow/") + child + "0 @F1@ FAM\n1 HUSB @I1@\n"
                new = people.replace("1 FAMS", "1 OCCU smith\n1 FAMS", 1) + child + "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n" + family
                found = self.report(new, baseline=old)["diff"]
                self.assertIn("@F1@ FAM", found["changed"])
                self.assertTrue(found["new_family_links"] and found["added_facts"])
                self.assert_hidden([found["changed"], found["added_facts"], found["new_family_links"], [item for item in found["new_uncited"] if "MARR" in item]], ("Ada", "Test", "Eve", "Yow"))
                text = self.run_check(new, baseline=old)
                self.assertRegex(self.part(text, "Added facts of records that the baseline holds"), r"  - @I1@: OCCU")
                self.assertRegex(text, r"line \d+: @F1@: MARR")
        # A couple with old dates keeps the names, and so does an undated couple with an old marriage only.
        self.assertIn("@F1@ Ada Test and Eve Yow: MARR 1870", self.report(people + "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n1 MARR\n2 DATE 1870\n")["uncited_assertions"])
        # The baseline can hold the recent date.
        both = [people + f"0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n1 MARR\n2 DATE {when}\n" for when in (1870, year - 40)]
        self.assertIn("@F1@: MARR 1870", self.report(both[0], baseline=both[1])["diff"]["new_uncited"])

    def test_a_relation_with_a_marked_event(self):
        """Q1777, Q1780: a mark on the marriage, the adoption or a link hides who belongs to whom."""
        tom, zed, eve = (self.person("1 BIRT\n2 DATE 1801\n1 DEAT\n2 DATE 1890\n{}", x, name) for x, name in (("@I1@", "Tom /Mill/"), ("@I5@", "Zed /Fox/"), ("@I2@", "Eve /Roe/")))
        old = tom.format("1 FAMS @F1@\n") + zed.format("") + eve.format("1 FAMS @F1@\n") + "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n"
        for name, husb, fams, marr in (("event", "", "", "2 RESN confidential\n"), ("HUSB", "2 RESN privacy\n", "", ""), ("FAMS", "", "2 RESN privacy\n", ""), ("no mark", "", "", "")):
            with self.subTest(name=name):
                new = (tom.format(f"1 FAMS @F1@\n1 FAMS @F2@\n{fams}") + zed.format("1 FAMS @F2@\n") + eve.format("1 FAMS @F1@\n") + "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n"
                       + f"0 @F2@ FAM\n1 HUSB @I1@\n{husb}1 WIFE @I5@\n1 MARR\n2 DATE 1795\n{marr}")
                text = self.run_check(new, baseline=old)
                told = [line for line in text.splitlines() if "@F2@" in line]
                self.assertTrue(any("is now a partner of" in line for line in told))
                self.assertIn("@F2@ FAM" + " Tom Mill and Zed Fox" * (name == "no mark"), self.report(new, baseline=old)["diff"]["added"])
                self.assertEqual(any(word in line for line in told for word in ("Tom", "Zed")), name == "no mark")
        for name, event in (("no family", "1 ADOP Y\n2 RESN confidential\n"), ("family", "1 ADOP Y\n2 RESN confidential\n2 FAMC @F1@\n"), ("no mark", "1 ADOP Y\n2 FAMC @F1@\n")):
            with self.subTest(name=name):
                new = tom.format("1 FAMS @F1@\n") + zed.format("1 FAMC @F1@\n" + event) + eve.format("1 FAMS @F1@\n") + "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n1 CHIL @I5@\n"
                found = self.report(new, baseline=old)["diff"]
                self.assertEqual("Zed Fox" in found["new_family_links"][0], name == "no mark")
                self.assertEqual("Tom Mill" in found["new_family_links"][0], name == "no mark")
                self.assertEqual("@I5@ Zed Fox: ADOP added" in self.run_check(new, baseline=old), name == "no mark")

    def test_a_child_named_after_a_dead_sibling(self):
        """Q1785: the second child was born after the first died or was buried."""
        first = "1 BIRT\n2 DATE 3 JAN 1850\n1 {}\n2 DATE 5 JAN 1850\n"
        for name in ("Al /Mill/", "Łucja /Żak/", "Анна /Мельник/", "Оксана /Їжак/", "Käthe /Groß/"):
            for tag in ("DEAT", "BURI"):
                with self.subTest(name=name, tag=tag):
                    self.assertEqual(self.twins(first.format(tag), "1 BIRT\n2 DATE 20 DEC 1850\n", name, name), [])
                    self.assertEqual(self.twins("1 BIRT\n2 DATE 20 DEC 1850\n", first.format(tag), name, name), [])
        for second in ("1 BIRT\n2 DATE 4 JAN 1850\n", "1 BIRT\n2 DATE 1850\n", "1 BIRT\n2 DATE JAN 1850\n"):
            with self.subTest(second=second):
                self.assertEqual(len(self.twins(first.format("DEAT"), second)), 1)
        # Each of the two children has two records.
        people = [self.person("1 FAMC @F1@\n" + body, f"@I{n}@", "Mia /Oak/") for n, body in enumerate([first.format("DEAT"), "1 BIRT\n2 DATE 20 DEC 1850\n", "1 BIRT\n2 DATE JAN 1850\n1 DEAT\n2 DATE JAN 1850\n", "1 BIRT\n2 DATE DEC 1850\n"])]
        found = [item for item in self.report("".join(people) + "0 @F1@ FAM\n")["possible_duplicates"] if "same parents" in item]
        self.assertEqual([re.findall("@[^@]+@", item) for item in found], [["@I0@", "@I2@"], ["@I1@", "@I3@"]])

    def test_an_added_event_with_a_source_only(self):
        """Q1776"""
        base, book = "1 BIRT\n2 DATE 1850\n", "0 @S1@ SOUR\n1 TITL Register\n"
        for event in ("1 BAPM\n2 SOUR @S1@\n3 PAGE 4\n", "1 BAPM\n2 SOUR @S1@\n"):
            self.assertEqual(self.report(self.person(base + event) + book, baseline=self.person(base) + book)["diff"]["added_facts"], ["@I1@: BAPM added (current line 9). Check it against its source."])
        self.assertEqual(self.report(self.person(base + "1 BAPM\n") + book, baseline=self.person(base) + book)["diff"]["added_facts"], [])

    def test_one_family_with_many_children_takes_little_time(self):
        """The time grows with the number of children, also if each has the same name, the same birth year and another year of death."""
        def tree(count: int, more: str = "") -> str:
            return ("".join(self.person(f"1 BIRT\n2 DATE 1850\n{f'1 DEAT{chr(10)}2 DATE {1851 + n % 90}{chr(10)}' if n % 2 else ''}{more}1 FAMC @F1@\n", f"@K{n}@", "Al /Mill/") for n in range(count))
                    + self.person("1 FAMS @F1@\n") + "0 @F1@ FAM\n1 HUSB @I1@\n" + "".join(f"1 CHIL @K{n}@\n" for n in range(count)))
        started = time.process_time()
        self.report(tree(9000, "1 OCCU smith\n"), baseline=tree(8500))
        self.assertLess(time.process_time() - started, 25)


if __name__ == "__main__":
    unittest.main()
