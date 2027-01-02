"""Check the person search, its weaker leads and the search log row of htr_search.py, and the notes of register_search.py. Fictional data only."""
import csv
import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import evidence_audit, htr_search, register_search

PERSON = ("person_id,preferred_label,living_status,names_as_written,normalized_name_variants,birth_estimate,death_estimate,candidate_status").split(",")
KIN = "relationship_id,person_a_id,relationship_type,person_b_id,biological_legal_household,status".split(",")
EVENT = "event_id,person_ids,event_type,date_as_written,date_sorted,status".split(",")
ARTIFACT = "artifact_id,source_title,source_url_or_path,access_notes,status".split(",")


class Pages(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.pages = self.root / "pages"
        self.pages.mkdir()
        self.csv = self.root / "person-register.csv"

    def write(self, texts):
        for old in self.pages.iterdir():
            old.unlink()
        for name, text in texts.items():
            (self.pages / f"{name}.txt").write_text(text + "\n", encoding="utf-8")

    def table(self, name, columns, rows, mark=","):
        with (self.root / name).open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, columns, delimiter=mark, restval="")
            writer.writeheader()
            writer.writerows(rows)

    def register(self, *people, mark=","):
        """Write people as names, or as dicts of columns with the key "name"."""
        rows = []
        for number, person in enumerate(people, 1):
            person = {"name": person} if isinstance(person, str) else dict(person)
            rows.append({"person_id": f"P-{number:04d}", "preferred_label": person.pop("name"), "living_status": person.pop("living", "deceased"), **person})
        self.table("person-register.csv", PERSON, rows, mark)

    def kin(self, *rows):
        self.table("relationship-register.csv", KIN, [
            dict(zip(KIN, (f"R-{number:04d}", a, "parent-of", b, "biological", *(rest or ["Proven"])))) for number, (a, b, *rest) in enumerate(rows, 1)])

    def births(self, *rows):
        self.table("event-register.csv", EVENT, [
            dict(zip(EVENT, (f"E-{number:04d}", person, kind, date, date[-4:], *(status or ["Proven"])))) for number, (person, kind, date, *status) in enumerate(rows, 1)])

    def run_main(self, *args, code=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                found = htr_search.main([str(self.pages), *args])
            except SystemExit as stop:
                found = stop.code
        self.err = err.getvalue()
        self.assertEqual(found, code, out.getvalue() + self.err)
        return out.getvalue()

    def people(self, *args, **more):
        return self.run_main("--people", str(self.csv), *args, **more)

    def report(self, *args):
        return json.loads(self.people("--json", *args))

    def full(self, name, *texts):
        """Return the texts that hold the full name of one person."""
        self.register(name)
        self.write({f"p{number}": text for number, text in enumerate(texts)})
        return sorted({match["line"] for person in self.report()["people"] for match in person["matches"]}, key=texts.index)


class TestOneName(Pages):
    def test_old_spelling_in_the_middle(self):
        """Q2175"""
        for name, text in (("Maria Rosa Pinto", "Maria Roza Pinto"), ("Manuel José Teixeira", "Manuel Joze Teixeira"),
                           ("Maria Inês Pinto", "Maria Ignez Pinto"), ("Maria Isabel Pinto", "Maria Izabel Pinto")):
            with self.subTest(text=text):
                self.assertEqual(self.full(name, name, text), [name, text])
        self.assertEqual(self.full("Maria Rosa Pinto", "Maria Roza. O dito José Pinto", "Maria Roza e José Pinto"), [])

    def test_shortened_word_in_the_middle(self):
        """Q2176"""
        self.assertEqual(self.full("Manuel José Teixeira", "Manuel J. Teixeira", "Manoel J.e Teixeira"), ["Manuel J. Teixeira", "Manoel J.e Teixeira"])
        self.assertEqual(self.full("António Ferreira da Silva", "Antonio Ferr.ª da Silva"), ["Antonio Ferr.ª da Silva"])
        self.assertEqual(self.full("Manuel José Teixeira", "Manuel J.e Lopes", "Manoel, f.º de José Teixeira"), [])
        self.assertEqual(self.full("António Lopes", "António Teix.ra\nMaria Lopes", "António Teix.ra Maria Lopes"), [])

    def test_small_letters(self):
        """Q2177"""
        self.assertEqual(self.full("Manuel Teixeira", "foi padrinho manoel teixeira"), ["foi padrinho manoel teixeira"])
        self.assertEqual(self.full("Ana Teixeira", "foi madrinha anna teixeira"), ["foi madrinha anna teixeira"])
        for name, text in (("José Pinto", "tinha um pinto e galinhas"), ("John Mill", "he went to the mill by the road"), ("Jan Młyn", "stary młyn nad rzeką"),
                           ("Иван Мельник", "старый мельник пришел"), ("Karl Müller", "der alte müller im dorf")):
            with self.subTest(text=text):
                self.register(name)
                self.write({"p": text})
                report = self.report()
                self.assertEqual((report["people"], report["surname_only"]), ([], []))

    def test_whole_name_first(self):
        """Q2172"""
        self.register("Manuel José Teixeira")
        self.write({"a": "Manuel Teixeira", "b": "Manuel António Teixeira", "c": "Manuel José Teixeira"})
        first = self.report()["people"][0]["matches"][0]
        self.assertEqual((first["page"], first.get("whole_name"), "words_between" in first), ("c", True, False))
        top = self.people("--top", "1")
        self.assertRegex(top, r"\[whole name\] 'Manuel José Teixeira'")
        self.assertNotIn("words between", top)
        self.register("Manuel Teixeira")
        self.write({"c": "Manuel José Teixeira"})
        self.assertIn("words between: 1", self.people())

    def test_word_before_the_first_name(self):
        """Q2185"""
        for name, text in (("Padre José Alves", "José Alves"), ("Dona Clara Dias", "Clara Dias"), ("Avô José Alves", "José Alves"), ("Grandma Anna Mill", "Anna Mill"),
                           ("Frei Bento Vaz", "Frei Bento Vaz")):
            with self.subTest(name=name):
                self.assertEqual(self.full(name, text), [text])
        self.register("Padre José Alves")
        self.write({"p": "José Alves", "q": "Padre José Alves"})
        self.assertRegex(self.people(), r"q\.txt \[edits=0\] \[whole name\].*\n.*p\.txt \[edits=0\] \[without the first word of the register name\]")
        self.register("Maria José Alves", "José Alves")
        self.write({"p": "Maria José Alves"})
        self.assertTrue(self.report()["people"][0]["matches"][0]["whole_name"])
        self.assertEqual(self.full("Maria José Alves", "José Alves"), [])


class TestShortSurname(Pages):
    def test_shortened_surname(self):
        """Q2170"""
        self.register("Manuel Pereira", "António Pereira", "Rosa Teixeira")
        self.write({"p1": "Manuel Per.ª", "p2": "Manoel Per.ª", "p3": "Antonio Per.ª", "p4": "M.el Per.ª", "p5": "Rosa Per.ª"})
        report = self.report()
        self.assertEqual({row["person_id"]: sorted(match["page"] for match in row["matches"]) for row in report["possible_short_forms"]},
                         {"P-0001": ["p1", "p2", "p4"], "P-0002": ["p3"]})
        self.assertEqual(report["people"], [])
        text = self.people()
        self.assertRegex(text, r"Possible short form of the surname \(weaker")
        self.assertRegex(text, r"weaker lead.*P-0001.*P-0002")

    def test_full_name_is_no_short_form(self):
        """Q2170"""
        self.register("Manuel Pereira", "Anna Kowalska", "Иван Петров", "Johann Schmidt")
        self.write({"p": "Manuel Pereira\nAnna Kowalska\nИван Петров\nJohann Schmidt", "q": "Manuel P. da Costa\nAnna. Kowal przyszedł\nИван. Петр пришел\nJohann. Schm"})
        report = self.report()
        self.assertEqual(len(report["people"]), 4)
        self.assertFalse(report.get("possible_short_forms"))

    def test_shortened_surname_of_a_living_person(self):
        """Q2170"""
        self.register("Manuel Teixeira", {"name": "Rita Teixeira", "living": "living"})
        self.write({"p": "Manuel Teix.ra e Rita Teix.ra", "q": "Rita Teix.ra", "r": "rita teix.ra e Manuel Teix.ra"})
        for args in ((), ("--json",)):
            with self.subTest(args=args):
                text = self.people(*args)
                self.assertIn("Manuel Teix.ra", text)
                self.assertNotIn("rita", text.casefold())

    def test_term(self):
        """Q2171"""
        self.write({"p1": "Manoel Per.ª", "p2": "M.el Per.ª", "p3": "Antonio Per.ª"})
        text = self.run_main("--term", "Manuel Pereira")
        self.assertIn("Manoel Per.ª", text)
        self.assertIn("M.el Per.ª", text)
        self.assertNotIn("Antonio", text)

    def test_long_page_stays_fast(self):
        """Q2170, Q2171, Q2177"""
        self.register("Manuel Pereira", "Ana Teixeira")
        for text in ("Manoel Per.ª " * 2500, "a" * 100_000, "P.ª" * 9000, "m.e" * 9000):
            with self.subTest(text=text[:9]):
                self.write({"p": text})
                start = time.process_time()
                self.people("--json")
                self.run_main("--term", "Manuel Pereira", "--json", code=0)
                self.assertLess(time.process_time() - start, 30)


class TestFamily(Pages):
    def test_several_people_on_a_page(self):
        """Q2173"""
        self.register("Manuel Teixeira", "Rosa Pinto", "Ana Gomes")
        self.write({"img 007": "Manuel Teixeira\nRosa Pinto", "img 008": "Ana Gomes", "img 019": "Manuel Teixeira, Rosa Pinto e Ana Gomes"})
        line = next(line for line in self.people().splitlines() if "several of these people" in line)
        self.assertLess(line.index("img 019"), line.index("img 007"))
        self.assertNotIn("img 008", line)
        self.assertEqual([(row["page"], row["person_ids"]) for row in self.report()["pages_with_several_people"]],
                         [("img 019", ["P-0001", "P-0002", "P-0003"]), ("img 007", ["P-0001", "P-0002"])])

    def test_namesakes_count_once(self):
        """Q2173"""
        self.register("Manuel Teixeira", "Manuel Teixeira")
        self.write({"p": "Manuel Teixeira"})
        self.assertNotIn("several of these people", self.people())
        self.assertFalse(self.report().get("pages_with_several_people"))

    def test_child_beside_a_parent(self):
        """Q2174"""
        self.register("Manuel Teixeira", "Rosa Pinto", "Ana Teixeira")
        self.write({"img 019": "Anna\nfilha de Manuel Teixeira\ne de Rosa Pinto"})
        self.assertNotIn("perhaps the baptism", self.people())
        self.kin(("P-0001", "P-0003"), ("P-0002", "P-0003"))
        text = self.people()
        self.assertIn("perhaps the baptism", text)
        self.assertIn("img 019", text[text.index("perhaps the baptism"):])
        row, = self.report()["first_names_beside_parents"]
        self.assertEqual((row["person_id"], row["matches"][0]["page"], row["matches"][0]["parent_ids"]), ("P-0003", "img 019", ["P-0001", "P-0002"]))

    def test_child_without_a_lead(self):
        """Q2174"""
        for texts, child in (({"p": "Anna de Jesus\nManuel Teixeira"}, {}), ({"p": "Anna", "q": "Manuel Teixeira"}, {}), ({"p": "Anna\nManuel Teixeira"}, {"living": "living"}),
                             ({"p": "Anna\nManuel Teixeira"}, {"living": "unknown"})):
            with self.subTest(texts=texts, child=child):
                self.register("Manuel Teixeira", {"name": "Ana Teixeira", **child})
                self.kin(("P-0001", "P-0002"))
                self.write(texts)
                self.assertNotIn("perhaps the baptism", self.people())
                self.assertFalse(self.report().get("first_names_beside_parents"))


class TestUndatedParent(Pages):
    def case(self, *births, parent=None, kin=("P-0001", "P-0002")):
        self.register({"name": "Rosa Pinto", "living": "unknown", **(parent or {})}, "Manuel Teixeira")
        self.write({"p": "Rosa Pinto"})
        self.kin(kin)
        self.births(*(births or [("P-0002", "birth", "3 MAR 1889")]))
        return self.people()

    def test_parent_of_a_historic_child(self):
        """Q2220"""
        text = self.case()
        self.assertIn("Rosa Pinto", text)
        self.assertRegex(text, r"as the parent of a person born over 110 years ago: P-0001")
        self.assertEqual(self.report()["people_searched_as_parents"], ["P-0001"])

    def test_every_doubt_keeps_the_name_back(self):
        """Q2220"""
        for births, parent, kin in (
            ([("P-0002", "birth", "AFT 1889")], None, None), ([("P-0002", "birth", "FROM 1889")], None, None), ([("P-0002", "birth", "(about 1889)")], None, None),
            ([("P-0002", "birth", "INT 1889 (a guess)")], None, None), ([("P-0002", "birth", "1989")], None, None), ([("P-0002", "death", "1889")], None, None),
            ([("P-0002", "birth", "1889"), ("P-0002", "birth", "1989")], None, None), ([("P-0002", "birth", "1889"), ("P-0001", "residence", "1999")], None, None),
            ([("P-0002", "birth", "1889"), ("P-0001", "residence", "1991")], None, None), ([("P-0002", "birth", "1889"), ("P-0002", "marriage", "1990")], None, None),
            (None, {"living": "living"}, None), (None, {"birth_estimate": "1950"}, None), (None, None, ("P-0001", "P-0002", "disproven")), (None, None, ("P-0001", "P-0002", "hypothesis")),
            (None, None, ("P-0002", "P-0001")), (None, None, ("P-0001", "P-0009")),
        ):
            with self.subTest(births=births, parent=parent, kin=kin):
                text = self.case(*(births or []), parent=parent, kin=kin or ("P-0001", "P-0002"))
                self.assertNotIn("Rosa", text)
                self.assertNotIn("Rosa", self.people("--json"))

    def test_a_disputed_birth_of_the_child_is_no_proof(self):
        """Critic 5"""
        for births in ([("P-0002", "birth", "1889", "disputed")], [("P-0002", "birth", "1889", "hypothesis")], [("P-0002", "birth", "1889"), ("P-0002", "birth", "1888", "disputed")]):
            with self.subTest(births=births):
                self.assertNotIn("Rosa", self.case(*births) + self.people("--json"))
        for status in ("Proven", "Probable"):
            self.assertIn("Rosa Pinto", self.case(("P-0002", "birth", "1889", status)))

    def test_an_own_event_of_the_parent_after_the_limit(self):
        """Critic 6"""
        for kind, date in (("birth", "1950"), ("residence", "1950"), ("marriage", "AFT 1888"), ("baptism", "unknown")):
            with self.subTest(kind=kind, date=date):
                self.assertNotIn("Rosa", self.case(("P-0002", "birth", "1889"), ("P-0001", kind, date)) + self.people("--json"))
        self.assertIn("Rosa Pinto", self.case(("P-0002", "birth", "1889"), ("P-0001", "marriage", "1888"), ("P-0001", "residence", "")))

    def test_advice_for_people_without_a_year(self):
        """Q2184"""
        self.write({"p": "Manuel Teixeira"})
        self.register("Manuel Teixeira", {"name": "Rita Lopes", "living": "living", "birth_estimate": "1950"})
        self.people()
        self.assertNotIn("birth_estimate", self.err)
        self.register("Manuel Teixeira", {"name": "Rita Lopes", "living": "living", "birth_estimate": "1950"}, {"name": "Jack Lopes", "living": "unknown"})
        text = self.people() + self.err
        self.assertRegex(text, r"no year \(line 4 in the register\).*birth_estimate, such as 'before 1871'")
        self.assertNotRegex(text, "Rita|Jack")
        self.assertEqual(self.report()["register_lines_without_year"], [4])
        self.register("Manuel Teixeira", {"name": "Jack Lopes", "living": "unknown", "birth_estimate": "before 1871"})
        self.people()
        self.assertEqual(self.report()["people_searched"], 2)


class TestLivingNames(Pages):
    def shown(self, *args):
        """Return the text and the JSON of one search."""
        return self.people(*args) + self.people("--json", "--locations", *args)

    def living(self, name):
        return {"name": name, "living": "living"}

    def test_a_term_with_a_part_of_the_name_opens_nothing(self):
        """Critic 1"""
        self.write({"p": "Emily Jane Smith"})
        self.register(self.living("Emily Jane Smith"))
        self.people("--term", "Jane Smith", code=2)
        self.assertNotIn("Emily", self.err)
        self.assertIn("Emily Jane Smith", self.people("--term", "Emily Jane Smith"))

    def test_a_longer_first_name_is_another_person(self):
        """Critic 3"""
        self.register("Jan Kowalski", self.living("Janusz Kowalski"))
        self.write({"a": "Janusz Kow.i", "b": "Janusz Kowalski", "c": "Jan Kow.i", "d": "Jan Kowalski"})
        text = self.shown()
        self.assertNotIn("Janusz", text)
        self.assertIn("Jan Kow.i", text)
        self.assertIn("Jan Kowalski", text)
        self.assertEqual([match["page"] for match in self.report()["people"][0]["matches"]], ["d"])

    def test_the_second_name_tells_whose_short_surname_it_is(self):
        """Critic 4"""
        self.register("Maria Pereira", self.living("Maria Rosa Pereira"))
        self.write({"a": "Maria Rosa Per.ª", "b": "Maria Per.ª", "c": "Maria Pereira"})
        text = self.shown()
        self.assertNotRegex(text, "Rosa|Per\\.ª")
        self.assertIn("'Maria Pereira'", text)
        self.register("Maria Pereira", self.living("Rosa Pereira"))
        self.assertIn("Maria Per.ª", self.shown())

    def test_a_withheld_name_takes_no_place(self):
        """Critic 7"""
        self.register("Maria Rosa Pinto", self.living("Maria Roza Pinto"))
        self.write({"a": "Maria Roza Pinto", "b": "Maria Rosa Pinto"})
        text = self.people("--top", "1")
        self.assertIn("'Maria Rosa Pinto'", text)
        self.assertNotRegex(text, r"Roza|'\[name withheld\]'")
        self.assertIn("Maria Rosa Pinto: 1 page\n", text)
        self.assertIn("Not listed: 1 page where the name can belong to a person who is or may be living.", text)
        report = self.report("--top", "1")
        self.assertEqual((report["pages_withheld"], report["pages_matched"], report["people"][0]["pages_matched"]), (1, 1, 1))
        self.register("Maria Rosa Pinto")
        self.assertEqual(self.report()["people"][0]["pages_matched"], 2)
        self.assertNotIn("Not listed", self.people())
        self.assertNotIn("pages_withheld", self.report())

    def test_a_sentence_ends_a_name(self):
        """Critic 8"""
        self.register("Maria Rosa Pinto")
        self.write({"a": "Maria Roza. Pinto casou", "b": "Maria Rosa Pinto", "c": "Maria Rz.ª Pinto"})
        found = {match["page"]: match.get("whole_name", False) for person in self.report()["people"] for match in person["matches"]}
        self.assertFalse(found.get("a"))
        self.assertTrue(found["b"])

    def test_the_name_of_the_parent_is_no_child(self):
        """Critic 9"""
        self.register("Jan Kowalski", "Jan Nowak")
        self.kin(("P-0001", "P-0002"))
        for text in ("Kowalski, Jan", "Jan Kowalski", "Jan Kowalski, 1 Jan 1900"):
            with self.subTest(text=text):
                self.write({"p": text})
                self.assertNotIn("first_names_beside_parents", self.report())
        self.write({"p": "Jan\nsyn Jan Kowalski"})
        self.assertEqual(self.report()["first_names_beside_parents"][0]["person_id"], "P-0002")

    def test_swapped_first_names_are_another_person(self):
        """Look 2, fault 1"""
        self.register("Emily Jane Smith", self.living("Jane Emily Smith"))
        self.write({"a": "Jane Emily Smith"})
        self.assertNotIn("Jane Emily", self.shown("--term", "Emily Jane Smith") + self.shown())
        self.write({"a": "Emily Jane Smith", "b": "Jane Emily Smith"})
        text = self.shown("--term", "Emily Jane Smith")
        self.assertIn("'Emily Jane Smith'", text)
        self.assertNotIn("Jane Emily", text)
        self.register("Jan Nowak", self.living("Emily Jane Smith"), self.living("Emily Rosa Smith"))
        self.write({"a": "Emily Jane Smith\nEmily Rosa Smith"})
        self.assertNotRegex(self.report("--term", "Emily Jane Smith")["people"][0]["matches"][0]["line"], "Rosa")

    def test_a_maiden_name_is_the_name_of_the_person(self):
        """Look 2, fault 3"""
        for name in ("Zofia z domu Lis", "Zofia née Lis", "Zofia geb. Lis", "Zofia z d. Lis", "Софія уроджена Лис"):
            self.register("Manuel Pereira", self.living(name))
            for page in (name, "Zofia z domu Lis" if name[0] == "Z" else "Софія Лис"):
                with self.subTest(name=name, page=page):
                    self.write({"a": f"Manuel Per.ª; {page}", "b": f"Manuel Pereira; {page}"})
                    text = self.shown()
                    self.assertNotRegex(text, "Zofia|Lis\\b|Софія|Лис")
                    self.assertIn("Manuel Per.ª", text)
                    self.assertEqual(self.report()["people"][0]["pages_matched"], 1)
        self.register("Manuel Pereira", self.living("Jan Lis"))
        self.write({"a": "Manuel Per.ª; Jan L.", "b": "Manuel Per.ª; Jan K.", "c": "Manuel Per.ª; Jan L. Nowak"})
        text = self.shown()
        self.assertNotIn("Jan L.'", text)
        self.assertIn("Jan K.'", text)
        self.assertIn("Jan L. Nowak'", text)
        self.write({"a": "Manuel Pereira; Софія Лис"})
        self.register("Manuel Pereira", "Zofia z domu Lis")
        self.assertIn("Manuel Pereira; Софія Лис", self.shown())

    def test_a_living_name_first_on_the_line_takes_no_page(self):
        """Look 2, fault 5"""
        self.register("Ann O’Neil", self.living("Ann née O’Neil"))
        self.write({"a": "Ann née O’Neil; Ann O’Neil"})
        self.assertEqual([match["line"] for match in self.report()["people"][0]["matches"]], ["[name withheld]; Ann O’Neil"])
        self.register("Jan Nowak", self.living("Janusz Nowak"))
        self.write({"a": "Janusz Nowak; Jan Nowak", "b": "Jan Nowak; Janusz Nowak", "c": "Janusz Nowak"})
        self.assertEqual([match["line"] for match in self.report()["people"][0]["matches"]], ["[name withheld]; Jan Nowak", "Jan Nowak; [name withheld]"])

    def test_a_living_form_with_other_letters_stays_back(self):
        """Last look, case 1"""
        for dead, living in (("Eva Weiss", "Eva Weiß"), ("Eva Muller", "Eva Müller")):
            with self.subTest(living=living):
                self.register(dead, self.living(living))
                self.write({"a": f"{living}\n{dead}", "b": dead.upper()})
                text = self.shown()
                self.assertNotIn(living, text)
                self.assertIn(f"'{dead}'", text)
                self.assertIn(f"'{dead.upper()}'", text)

    def test_each_name_of_a_living_person_is_hidden_as_it_stands(self):
        """Last look, case 2"""
        for column in ("names_as_written", "normalized_name_variants"):
            for name in ("Rose née Barnes", "Rose geb. Barnes", "Rose z domu Barnes", "R. Barnes", "Rose (Barnes)"):
                self.register("Manuel Pereira", {**self.living("Rose Hill"), column: name})
                self.write({"a": f"Manuel Per.ª; {name}", "b": f"Manuel Pereira; {name}"})
                with self.subTest(column=column, name=name):
                    text = self.shown()
                    self.assertNotIn("Barnes", text)
                    self.assertIn("Manuel Per.ª; [name withheld]", text)
        for name in ("J. Smith", "Maria (Lima)"):
            self.register("Manuel Pereira", self.living(name))
            self.write({"a": f"Manuel Pereira; {name}", "b": "Manuel Pereira; K. Smith; Rosa Lima"})
            with self.subTest(name=name):
                text = self.shown()
                self.assertNotIn(name, text)
                self.assertIn("K. Smith; Rosa Lima", text)

    def test_each_spelling_of_a_short_surname(self):
        """Look 2, rule for 1 to 4"""
        self.register("Евдокія Анна Коваль", self.living("Евдокія Анна Ковалъ"), self.living("Мария Анна Коваль"))
        self.write({"a": "Мария Анна Ков.ь"})
        self.assertNotIn("Мария", self.shown())
        self.register("Евдокія Анна Коваль", self.living("Мария Кулеша"))
        self.assertIn("Мария Анна Ков.ь", self.shown())

    def test_a_short_second_name_of_a_living_person(self):
        """Look 2, fault 4"""
        self.register("Eva Miller", self.living("Eva Mary Miller"))
        self.write({"a": "Eva M.y Miller"})
        self.assertNotIn("M.y", self.shown())
        self.assertFalse(any(person["pages_matched"] for person in self.report()["people"]))
        self.write({"a": "E. Mary Miller"})
        self.assertNotIn("E. Mary", self.shown())
        self.register("Eva Miller", self.living("Rosa Mary Miller"))
        self.assertIn("E. ", self.shown())
        self.write({"a": "Eva M.y Miller"})
        self.register("Eva Miller", self.living("Rosa Miller"))
        self.assertIn("Eva M.y Miller", self.shown())

    def test_a_living_name_takes_no_page_from_another(self):
        """Look 2, fault 5"""
        self.register("Ana Silva", self.living("Anna Silva"))
        self.write({"a": "Ana Silva", "b": "Ana Silva\nAnna Silva"})
        self.assertEqual(self.report()["people"][0]["pages_matched"], 2)
        self.assertNotIn("Anna", self.shown())

    def test_a_dead_name_in_a_sentence_keeps_its_page(self):
        """Look 2, fault 5"""
        self.register("Jane Hill", self.living("Jane née Hill"), self.living("Jane Hill Roe"))
        self.write({"a": "son of Jane Hill", "b": "J. née Hill and Jane Hill died", "c": "son of Jane née Hill", "d": "son of Jane Hill Roe"})
        self.assertEqual([(match["page"], match["line"]) for match in self.report()["people"][0]["matches"]],
                         [("a", "son of Jane Hill"), ("b", "[name withheld] and Jane Hill died")])

    def test_a_withheld_name_beside_a_found_one_is_not_counted(self):
        """Look 2, fault 6"""
        self.register("Maria Rosa Pinto", self.living("Maria Roza Pinto"), "Jan Lis")
        self.write({"a": "Maria Roza Pinto; Jan Lis"})
        self.assertEqual([person["person_id"] for person in self.report()["people"] if person["pages_matched"]], ["P-0003"])
        self.assertNotIn("Roza", self.shown())
        self.write({"a": "Maria Rosa Pinto; Jan Lis"})
        self.assertEqual(len([person for person in self.report()["people"] if person["pages_matched"]]), 2)


class TestInput(Pages):
    def test_two_text_fields(self):
        """Look 2, fault 7"""
        self.register("Jan Lis", {"name": "Mary Hill", "living": "living"})
        rows = self.root / "rows.json"
        for text, pages in (([("Jan Lis", "x"), ("x", "Jan Lis")], 1), ([("Jan", "Lis"), ("x", "Mary Hill")], 0)):
            rows.write_text(json.dumps([dict(zip("ab", row)) for row in text]), encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with self.subTest(text=text), redirect_stdout(out), redirect_stderr(err):
                self.assertIn(htr_search.main([str(rows), "--json-field", "a", "--json-field", "b", "--people", str(self.csv), "--json"]), (0, 1))
                self.assertEqual(sum(person["pages_matched"] for person in json.loads(out.getvalue())["people"]), pages)
                self.assertNotIn("Mary", out.getvalue() + err.getvalue())

    def test_semicolons(self):
        """Q2181"""
        self.write({"p": "Manuel Teixeira"})
        found = []
        for mark in ",;\t":
            self.register({"name": "Manuel Teixeira", "names_as_written": "Manoel; Manuel, o velho"}, mark=mark)
            report = self.report()
            found.append((report["people"], report["people_total"]))
        self.assertEqual(found, [found[0]] * 3)
        self.assertEqual(len(found[0][0]), 1)
        self.csv.write_text("name;born\nManuel Teixeira;1850\n", encoding="utf-8")
        self.people(code=2)
        self.assertIn("separated by semicolons", self.err)

    def test_register_is_no_page_table(self):
        """Q2187"""
        self.write({"p": "Manuel Teixeira"})
        self.register("Manuel Teixeira")
        self.csv = self.csv.rename(self.pages / "person-register.csv")
        self.assertNotIn("Tables not searched", self.people() + self.err)
        self.assertEqual(self.report()["table_files"], [])
        (self.pages / "names.csv").write_text("a,b\n", encoding="utf-8")
        self.assertIn("Tables not searched: 1 .csv", self.people() + self.err)

    def test_saved_pages(self):
        """Q2178"""
        self.register("Manuel Teixeira")
        self.write({"img 007": "Manuel Teixeira", "img 019": "Manuel Teixeira", "img 031": "Manuel Teixeira"})
        self.assertNotIn("saved as", self.people())
        self.table("artifact-register.csv", ARTIFACT, [
            {"artifact_id": "A-0001", "source_title": "Baptism", "source_url_or_path": "pages/img 007.txt", "status": "Probable"},
            {"artifact_id": "A-0002", "source_title": "Burial", "source_url_or_path": "pages/img 019.txt", "status": "rejected"},
            {"artifact_id": "A-0003", "source_title": "Other", "source_url_or_path": "https://archive.example.org/1", "status": "Probable"}])
        text = self.people()
        self.assertRegex(text, r"saved as A-0001\]")
        self.assertRegex(text, r"saved as A-0002, rejected\]")
        self.assertLess(text.index("img 031"), min(text.index("img 007"), text.index("img 019")))
        self.assertEqual([match.get("saved_as") for match in self.report()["people"][0]["matches"]],
                         [None, [{"artifact_id": "A-0001"}], [{"artifact_id": "A-0002", "rejected": True}]])


class TestShorterLists(Pages):
    def test_repeated_line(self):
        """Q2182"""
        own = {f"own{number}": f"filho de José Lopes {word}" for number, word in enumerate(("lavrador", "moleiro", "ferreiro"))}
        self.write({**own, **{f"p{number:02d}": f"texto {number}\nO Vigario José Dias" for number in range(20)}})
        text = self.run_main("--term", "José")
        self.assertIn("20 more pages hold only the repeated line", text)
        self.assertNotIn("p07", text)
        self.assertEqual(len(json.loads(self.run_main("--term", "José", "--json"))["matches"]), 23)
        self.write({**own, **{f"p{number:02d}": f"texto {number}\nO Vigario José Dias" for number in range(9)}})
        text = self.run_main("--term", "José")
        self.assertNotIn("hold only the repeated line", text)
        self.assertIn("p07", text)

    def test_inside_a_longer_word(self):
        """Q2183"""
        inside = {f"j{number:02d}": f"Joanna Gomes {number}" for number in range(23)}
        self.write({"a1": "Anna Lopes", "a2": "Anna Dias", "a3": "Anna Pinto", **inside})
        text = self.run_main("--term", "Anna")
        self.assertRegex(text, r"23 more pages hold it only inside a longer word: Joanna\b")
        self.assertNotIn("j07", text)
        self.assertEqual(len(json.loads(self.run_main("--term", "Anna", "--json"))["matches"]), 26)
        self.write(inside)
        text = self.run_main("--term", "Anna")
        self.assertNotIn("only inside a longer word:", text)
        self.assertIn("j07", text)


class TestSearchLog(Pages):
    def setUp(self):
        super().setUp()
        with redirect_stdout(io.StringIO()):
            evidence_audit.main(["--init", "--case-dir", str(self.root)])

    def add(self, *people):
        with self.csv.open(encoding="utf-8", newline="") as file:
            columns = csv.DictReader(file).fieldnames
        self.table("person-register.csv", columns, [
            {"person_id": f"P-{number:04d}", "preferred_label": name, "living_status": living} for number, (name, living) in enumerate(people, 1)])

    def save(self, text, name="found.json"):
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return register_search.register(self.root, path, "Family in book 5")

    def rows(self, name="search-log.csv"):
        with (self.root / name).open(encoding="utf-8", newline="") as file:
            return list(csv.DictReader(file))

    def test_one_row(self):
        """Q2179"""
        self.add(("Manuel Teixeira", "deceased"), ("Rosa Pinto", "deceased"), ("Rita Lopes", "living"))
        self.write({"a": "Manuel Teixeira e Rita Lopes", "b": ""})
        found = self.run_any("--people", str(self.csv), "--json", "--max-edits", "1")
        first = self.save(found)
        self.assertEqual((first["added_search_log"], first["added_artifacts"], first["result_status"]), (True, 0, "partial"))
        again = self.save(found)
        self.assertEqual((again["added_search_log"], again["search_id"]), (False, first["search_id"]))
        row, = self.rows()
        self.assertEqual(self.rows("artifact-register.csv"), [])
        self.assertEqual((row["timestamp"], row["target_person_ids"], row["source_or_domain"], row["result_status"]),
                         (json.loads(found)["searched_on"], "P-0001;P-0002", "pages", "partial"))
        filters = json.loads(row["filters"])["coverage"]
        self.assertEqual((filters["complete"], filters["pages_total"], filters["pages_with_text"], filters["max_edits"]), (False, 2, 1, 1))
        self.assertIn("1 page without text", row["blocker"])
        self.assertNotRegex(json.dumps(row), "Rita|Lopes|Teixeira")

    def run_any(self, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            htr_search.main([str(self.pages), *args])
        return out.getvalue()

    def test_terms(self):
        """Q2179"""
        self.add(("Rita Lopes", "living"), ("Manuel Teixeira", "deceased"))
        self.write({"a": "Manuel Teixeira e Rita Lopes"})
        out = self.save(self.run_any("--term", "Rita Lopes", "--term", "Teixeira", "--json"), "rita-lopes.json")
        row, = self.rows()
        self.assertEqual(json.loads(row["query"])["terms"], ["[name withheld]", "Teixeira"])
        self.assertNotRegex(json.dumps(row), "(?i)rita|lopes")
        self.assertIn("living", " ".join(out["notes"]))
        self.save(self.run_any("--term", "Rita", "--term", "Lopes", "--json"), "b.json")
        self.assertNotRegex(json.dumps(self.rows()), "(?i)rita|lopes")
        self.save(self.run_any("--term", "Lopes|Lopez", "--json"), "c.json")
        self.assertEqual(json.loads(self.rows()[2]["query"])["terms"], ["Lopes"])

    def log_terms(self, *terms):
        """Return the terms that the search log keeps."""
        self.save(json.dumps({"pages_total": 1, "pages_with_text": 1, "pages_matched": 1, "terms": [{"label": term} for term in terms]}))
        return json.loads(self.rows()[-1]["query"])["terms"]

    def test_maiden_names(self):
        """Look 2, fault 2"""
        self.add(("Zofia z domu Lis", "living"), ("Anna z domu Nowak", "deceased"))
        self.write({"a": "x"})
        self.save(self.run_any("--term", "Zofia z domu Lis", "--json"))
        self.assertNotRegex(json.dumps(self.rows()), "Zofia|Lis")
        for term in ("zofia z domu lis", "Zofia Lis", "Zofia (z d. Lis)", "Zofia née Lis", "Lis, Zofia"):
            with self.subTest(term=term):
                self.assertEqual(self.log_terms(term), ["[name withheld]"])
        self.assertEqual(self.log_terms("Anna z domu Nowak"), ["Anna z domu Nowak"])
        self.assertEqual(self.log_terms("z domu Lis"), ["z domu Lis"])

    def test_names_that_are_no_full_name(self):
        """Last look, case 3"""
        self.add(("Maria (Lima)", "living"), ("J. Smith", "living"), ("Eva Weiß", "living"), ("Eva Weiss", "deceased"), ("Rosa Pinto", "deceased"))
        self.write({"a": "x"})
        for term in ("Maria (Lima)", "J. Smith", "maria lima", "Eva Weiß"):
            with self.subTest(term=term):
                self.save(self.run_any("--term", term, "--json"))
                self.assertEqual(json.loads(self.rows()[-1]["query"])["terms"], ["[name withheld]"])
        for term in ("Rosa Pinto", "Smith", "K. Smith"):
            with self.subTest(term=term):
                self.assertEqual(self.log_terms(term), [term])

    def test_names_with_apostrophes_and_old_spellings(self):
        """Critic 2"""
        self.add(("Rita O’Neil", "living"), ("Rosa Teixeira", "living"), ("Anna-Zofia Lis", "living"), ("Rosa Pinto", "deceased"))
        for term in ("Rita O’Neil", "Rita O'Neil", "O’Neil, Rita", "rita oneil", "Roza Teixeyra", "Rosa Teix.ra", "R. Teixeira", "Anna Lis", "Rita O’N.", "R. O'N."):
            with self.subTest(term=term):
                self.assertEqual(self.log_terms(term), ["[name withheld]"])
        self.assertEqual(self.log_terms("Rita", "O’Neil", "Pinto"), ["[name withheld]", "Pinto"])
        self.assertEqual(self.log_terms("Rosa Pinto"), ["Rosa Pinto"])
        self.assertEqual(self.log_terms("O’Neil"), ["O’Neil"])
        self.assertNotRegex(json.dumps(self.save(self.run_any("--term", "Pinto", "--json"), "rita-o’neil.json"), ensure_ascii=False), "(?i)rita")

    def test_impossible_counts_stop(self):
        """Critic 10"""
        good = {"pages_total": 3, "pages_with_text": 2, "pages_matched": 1, "terms": []}
        for wrong in ({"pages_total": 0}, {"pages_matched": 3}, {"pages_matched": None}, {"terms": "Lis"}, {"pages_without_text": 1}, {"pages_matched": True}):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(register_search.RegisterError, "must declare 'source' as 'manual'"):
                self.save(json.dumps({**good, **wrong}))
        self.assertEqual(self.rows(), [])
        self.assertTrue(self.save(json.dumps(good))["added_search_log"])

    def test_other_json_stops(self):
        """Q2179"""
        for data in ({}, {"pages_total": 3}, {"pages_total": True, "pages_with_text": 1}, {"pages_total": "3", "pages_with_text": 1}, {"source": "other", "pages_total": 3, "pages_with_text": 3}):
            with self.subTest(data=data), self.assertRaisesRegex(register_search.RegisterError, "must declare 'source' as 'manual'"):
                self.save(json.dumps(data))
        self.assertEqual(self.rows(), [])

    def lead(self, number, title, page="pages/Livro 5 - img 007.txt"):
        return {"source": "manual", "source_or_domain": "Livro 5", "query": f"act {number}", "coverage": {"complete": True},
                "items": [{"id": f"act-{number}", "source_title": title, "source_url_or_path": page}]}

    def test_same_title_and_page(self):
        """Q2180"""
        self.assertEqual(self.save(json.dumps(self.lead(1, "Baptism of Joaquim, 1868")))["notes"], [])
        note, = self.save(json.dumps(self.lead(2, "baptism of  Joaquim, 1868")))["notes"]
        self.assertRegex(note, "A-0002 has the title and the page of A-0001")
        self.assertNotIn("Joaquim", note)
        for number, lead in enumerate((("Baptism of Anna, 1868",), ("Baptism of Joaquim, 1868", "pages/Livro 5 - img 008.txt"), ("Baptism of Joaquim, 1868", "")), 3):
            with self.subTest(lead=lead):
                self.assertEqual(self.save(json.dumps(self.lead(number, *lead)))["notes"], [])
        self.assertEqual(len(self.rows("artifact-register.csv")), 5)


if __name__ == "__main__":
    unittest.main()
