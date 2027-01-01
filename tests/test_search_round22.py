"""Check first-name forms, names across a line end and shorter output in htr_search.py, and the output of register_search.py. Fictional data only."""
import io
import json
import re
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import htr_search, register_search
from tests.test_evidence_round8 import Case

HEADER = "person_id,preferred_label,living_status,names_as_written,normalized_name_variants,candidate_status\n"


class Pages(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.pages = self.root / "pages"
        self.pages.mkdir()

    def write(self, **texts):
        for old in self.pages.iterdir():
            old.unlink()
        for name, text in texts.items():
            (self.pages / f"{name}.txt").write_text(text + "\n", encoding="utf-8")

    def search(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = htr_search.main([str(self.pages), *args])
        self.assertEqual(code, 0, out.getvalue() + err.getvalue())
        self.err = err.getvalue()
        return out.getvalue()

    def terms(self, *names, args=()):
        return self.search(*(part for name in names for part in ("--term", name)), *args)

    def report(self, *names, args=()):
        return json.loads(self.terms(*names, args=("--json", *args)))

    def hits(self, term, text, *args):
        """Return the marks of the hit on one page, or None."""
        self.write(p=text)
        report = self.report(term, args=args)
        return {key for key in report["matches"][0]["terms"][term.split("|")[0]] if key not in ("edits", "line")} if report["matches"] else None

    def register(self, *people):
        rows = [(person if isinstance(person, tuple) else (person, "deceased")) for person in people]
        self.csv = self.root / "person-register.csv"
        self.csv.write_text(HEADER + "".join(f'P-{n:04d},"{name}",{living},,,\n' for n, (name, living) in enumerate(rows, 1)), encoding="utf-8")

    def people(self, *args):
        return self.search("--people", str(self.csv), *args)

    def full(self, name, text, *args):
        """Return the lines that hold the full name of one person."""
        self.register(name)
        self.write(p=text)
        return [match["line"] for person in json.loads(self.people("--json", *args))["people"] for match in person["matches"]]


class TestFirstNames(Pages):
    def test_other_sex(self):
        """Q2074"""
        for name, text in (("Francisca Lopes", "filho de Francisco Lopes"), ("Joaquim Fernandes", "e de Joaquina Fernandes"), ("Luís Prata", "Luísa Prata"),
                           ("Antonio Gomes", "Antonia Gomes"), ("José Lopes", "Josefa Lopes"), ("Manuel Gomes", "Manuela Gomes")):
            with self.subTest(name=name):
                self.assertEqual(self.full(name, text), [])
                self.assertEqual(len(self.full(name, name)), 1)

    def test_case_forms_and_misread_letters_stay(self):
        """Q2074"""
        for name, text in (("Jan Kowalski", "syn Jana Kowalskiego"), ("Joannes Nowak", "filius Joannis Nowak"), ("Francisca Lopes", "Francisea Lopes"),
                           ("Petr Novák", "syn Petra Nováka"), ("Daniel Kowalski", "syn Daniela Kowalskiego"), ("Daniel Schmidt", "syna Daniela Schmidt"),
                           ("Anna Nowak", "córka Anny Nowak"), ("Иван Мельник", "сынъ Ивана Мельника"), ("Олександр Шевченко", "син Олександра Шевченка")):
            with self.subTest(name=name):
                self.assertEqual(self.full(name, text), [text])

    def test_old_and_modern_spelling(self):
        """Q2076"""
        for name, text in (("Ana Martins", "filha de Anna Martins, solteira"), ("Anna Nowak", "Ana Nowak"), ("Luís Prata", "Luiz Prata"), ("Rosa Lopes", "Roza Lopes")):
            with self.subTest(name=name):
                self.assertEqual(self.full(name, text), [text])
                self.assertEqual(self.full(name, text, "--max-edits", "0"), [])
        for other in ("Ava", "Ines", "Annes", "Eva", "Ada"):
            self.assertEqual(self.full("Ana Martins", f"{other} Martins"), [], other)

    def test_living_people_in_another_spelling(self):
        """Q2077"""
        self.register("Bento Prata", ("Ana Prata", "living"), ("Luís Prata", "living"), ("Rosa Maria Prata", "living"), ("Teresa Prata", "living"))
        self.write(a="Bento Prata e sua filha Anna Prata, solteira", b="Bento Prata e Luiz Prata, solteiro", c="Bento Prata e Roza Maria Prata",
                   d="Bento Prata e Thereza Prata", e="Bento Prata e Eva Prata")
        for args in ((), ("--json",)):
            out = self.people(*args)
            self.assertFalse(re.search("Anna|Luiz|Roza|Thereza", out), out)
            self.assertEqual(out.count(f"e {htr_search.WITHHELD}") + out.count(f"filha {htr_search.WITHHELD}"), 4)
            self.assertIn("Bento Prata e Eva Prata", out)

    def test_a_living_namesake_of_the_other_sex(self):
        """Q2077: a name that no longer counts as a hit must still be hidden."""
        self.register("Bento Lopes", ("Francisco Lopes", "living"))
        self.write(a="Bento Lopes e Francisca Lopes", b="Bento Lopes e Francisco Lopes")
        out = self.people()
        self.assertNotIn("Francisc", out)

    def test_second_first_names(self):
        """Q2072"""
        self.register("Maria Joaquina Quintão", "Maria das Dores Prata", "Manuel Custódio Prata", "Ana Emília Lopes")
        self.write(a="filha de Maria Joaquina da Silva e neta de Maria das Dores Lima", b="padrinho Manoel Custodio Lima", c="Ana Emilia Gomes")
        report = json.loads(self.people("--json"))
        self.assertEqual((report["people"], report["surname_only"]), ([], []))
        for name, text in (("Maria Joaquina Quintão", "filha de Maria Joaquina Quintão"), ("Maria da Conceição", "filha de Maria da Conceição"),
                           ("João da Graça", "João da Graça"), ("María García López", "María García"), ("Maria da Conceição Prata", "Maria Prata")):
            self.assertEqual(self.full(name, text), [text], name)
        self.assertNotIn("words between", self.people() if self.full("Maria da Conceição Prata", "Maria da Conceição Prata") else "words between")

    def test_marked_in_a_term(self):
        """Q2075"""
        self.write(a="filho de Francisco Lopes", b="filha de Francisca Lopes", c="Francisco Lis, Francisca Gomes")
        report = self.report("Francisca", "Lopes")
        self.assertEqual(report["pages_with_all_terms"], 1)
        self.assertEqual(report["matches"][0]["page"], "b")
        rows = [line for line in self.terms("Francisca").splitlines() if "\t" in line]
        self.assertEqual([Path(row.split("\t")[0]).stem for row in rows], ["b", "c", "a"])
        self.assertEqual(["[another first name]" in row for row in rows], [False, False, True])
        self.assertEqual(self.hits("Francisca", "Francisco Lopes"), {"another_first_name"})
        self.assertEqual(self.hits("Francisca Lopes", "Francisco Lopes"), {"another_first_name"})
        for term, text in (("Kowalski", "Anna Kowalska"), ("Jan", "syn Jana"), ("Francisca|Francisco", "Francisco Lopes"), ("Moreira", "Moreiro"),
                           ("Franciszek", "syn Franciszka"), ("Иван", "сынъ Ивана"), ("Johann", "Johanna Weber"), ("Costa", "Costo")):
            self.assertNotIn("another_first_name", self.hits(term, text) or (), term)


class TestTerms(Pages):
    def test_one_word_is_another_name(self):
        """Q2071"""
        for term, text in (("Anna Zimmermann", "Tochter des Karl Zimmermann"), ("Jan Wiśniewski", "syn Józefa Wiśniewskiego i Anny"), ("Иван Кузнецов", "сынъ Петра Кузнецова")):
            with self.subTest(term=term):
                self.assertIsNone(self.hits(term, text))
                out = self.terms(term)
                self.assertIn("No match. Nearest: ", out)
                self.assertIn(f"{text!r} on ", out)
                self.assertNotIn("with another name between", out)
                self.assertNotIn(text, self.terms(term, args=("--json", "--no-text")))
        known = self.root / "known.csv"
        self.write(a="Tochter des Karl Zimmermann", b="Anna Zimmerman")
        known.write_text("file,term\na,Anna Zimmermann\nb,Anna Zimmermann\n", encoding="utf-8")
        report = json.loads(self.search("--known", str(known), "--json"))
        self.assertEqual((report["found_count"], report["missed_count"]), (1, 1))
        self.assertTrue(report["missed"][0]["another_name"])

    def test_one_name_in_two_languages(self):
        """Q2071. The same first name in another spelling or language is no other person."""
        for term, text in (("Joaquim Quintella", "Joachim Quintella"), ("Anders Pedersen", "Andreas Pedersen"), ("Mary O'Brien", "Maria O'Brien"), ("Petrus Novák", "Petri Novak"),
                           ("Karl Zimmermann", "Carl Zimmermann"), ("Luís Lopes", "Louis Lopes"), ("Estevão Gomes", "Estevam Gomes"), ("Zofia Mazur", "Sofia Mazur"),
                           ("Jan Kowalski", "Jan Kowalewski"), ("Zdenko Kowalski", "Zdenek Kowalski")):  # No table knows the last one.
            for one, other in ((term, text), (text, term)):
                with self.subTest(term=one):
                    self.assertEqual(self.hits(one, other), set())
        for term, text in (("Luísa Prata", "Lucia Prata"), ("Manuel Gomes", "Miguel Gomes"), ("Анна Кузнецова", "Ивана Кузнецова")):
            with self.subTest(term=term):
                self.assertIsNone(self.hits(term, text))

    def test_near_names_stay_hits(self):
        """Q2071"""
        for term, text in (("Jan Kowalski", "syn Jana Kowalskiego"), ("Rosa Gomes", "Roza Gomes"), ("Joaquim de Araujo", "Joaquim d'Araujo"), ("Anna Zimmermann", "Hanna Zimerman"),
                           ("Marek Wiśniewski", "syn Marka Wiśniewskiego"), ("Johann Schroeter", "Johan Schröter"), ("Anna Lis-Sowa", "Anny Lis-Sowy"), ("Иван Кузнецов", "сынъ Ивана Кузнецова"),
                           ("Олена Шевченко", "Олени Шевченкової"), ("Maria Quintella", "Maria Roza Quintella"), ("Jan Zieliński", "Jan Zielinsky"), ("Petrus Novák", "filius Petri Novak")):
            with self.subTest(term=term):
                self.assertIsNotNone(self.hits(term, text))

    def test_across_a_line_end(self):
        """Q2069"""
        self.write(a="filho de Joaquim\nQuintella, lavrador", b="Joaquim Quintela, lavrador")
        out = self.terms("Joaquim Quintella", args=("--locations",))
        rows = [line for line in out.splitlines() if "\t" in line]
        self.assertEqual([Path(row.split("\t")[0]).stem for row in rows], ["b", "a"])
        self.assertIn("[read across a line end, check the image] [lines=1-2] 'filho de Joaquim | Quintella, lavrador'", rows[1])
        for term, text in (("Jan Nowak", "syn Jana\nNowaka i Anny"), ("Anna Weber", "Tochter der Anna\nWeber aus Halle"), ("Иван Мельник", "сынъ Ивана\nМельника"),
                           ("Joaquim de Araujo", "Joaquim de\nAraujo"), ("Ana Maria Prata", "Ana\nMaria Prata")):
            self.assertEqual(self.hits(term, text), {"read_across_line_end"}, term)
        for text in ("filho de Joaquim\n\nQuintella, lavrador", "filho de Joaquim,\nQuintella, lavrador", "filho de Joaquim.\nQuintella", "filho de Joaquim\nLopes",
                     "Lopes Joaquim\nQuintella Bento", "filho de Joaquim\n(Quintella", "filho de Joaquim\n- Quintella Bento"):
            self.assertIsNone(self.hits("Joaquim Quintella", text), text)
        self.assertIsNone(self.hits("Joaquim Quintella", "filho de Joaquim\nQuintella", "--max-edits", "0"))

    def test_another_word_order(self):
        """Q2084"""
        self.write(p="Nowak, Jan, rolnik")
        path = self.pages / "p.txt"
        self.assertIn(f"1 more page holds the words in another order: {path}.\n", self.terms("Jan Nowak"))
        self.assertIn("Word order counts in 'Jan Nowak'", self.err)
        self.assertIn(f"1 more page holds the words of 'Jan Nowak' in another order: {path}.\n", self.terms("Jan Nowak", "Zimmer"))
        self.assertEqual(self.report("Jan Nowak")["pages_with_other_order"], [{"term": "Jan Nowak", "files": [str(path)]}])
        self.assertNotIn("Nowak", self.terms("Jan Nowak", args=("--json", "--no-text")))
        for term, text in (("Jan Nowak", "Nowak; Jan Lis"), ("Jan Nowak", "Piotr Nowak, Jan Lis"), ("Jan Nowak", "Nowak i Jan"), ("Anna Martins", "filha de Anna Martins"),
                           ("Luís Lopes", "Lopes, Luísa"), ("Jan Nowak|Nowak Jan", "Nowak Jan"), ("Anna Weber", "Weber. Anna")):
            self.write(p=text)
            self.assertNotIn("another order", self.terms(term), text)
            self.assertEqual("Word order" in self.err, "No match" in self.terms(term) and "|" not in term, text)  # A search that finds the name needs no advice.
        self.write(p="Мельникъ, Иванъ")
        self.assertIn("another order", self.terms("Иван Мельник"))

    def test_lines_of_one_term(self):
        """Q2083"""
        self.write(a="x\nRoza Quintella", b="Roza Quintela")
        rows = [line.replace("\t", " ") for line in self.terms("Quintella", args=("--locations",)).splitlines() if "\t" in line]
        self.assertEqual(rows, [f"{self.pages / 'a.txt'} [lines=2] 'Roza Quintella'", f"{self.pages / 'b.txt'} [edits=1] [lines=1] 'Roza Quintela'"])
        self.assertIn("\t2/2\tRoza [edits=0], Quintella [edits=0] 'Roza Quintella'", self.terms("Roza", "Quintella"))
        self.write(a="Jan Nakonieczny")
        self.assertIn("\t[crosses words, check the image] 'Jan Nakonieczny'", self.terms("Anna"))
        self.assertEqual(self.report("Anna")["matches"][0]["terms"]["Anna"]["edits"], 0)


class TestPeople(Pages):
    def test_the_name_of_the_register(self):
        """Q2081"""
        self.register("José García Pérez", "Maria da Conceição Prata", "Jan Mill, miller", "Ana Lima (mother of Rui Lima)", "Rui Lima", ("Eva Lima", "living"), "Lis, Ewa")
        self.write(a="José García\nMaria da Conceição Prata\nJan Mill\nAna Lima\nEwa Lis")
        out = self.people()
        for head in ("P-0001  José García Pérez:", "P-0002  Maria da Conceição Prata:", "P-0003  Jan Mill:", "P-0004  Ana Lima:", "P-0007  Lis, Ewa:"):
            self.assertIn(head, out)
        self.assertNotIn("Eva", out)
        self.assertFalse(re.search("José|Conceição|Mill|Lima", self.people("--json", "--no-text")))

    def test_whole_name_first(self):
        """Q2078"""
        self.register("Joaquim Fernandes Quintela")
        self.write(a="Joaquim Fernandes Lopes", b="Joaquim Quintella Martins", c="Joaquim Fernandes Dias", d="Joaquim Fernandes Gomes", e="Joaquim Fernandes Lima",
                   f="Joaquim Fernandes Prata", z="Joaquim Fernandes Quintella")
        for args in ((), ("--top", "5")):
            rows = [line for line in self.people(*args).splitlines() if line.startswith("  ")]
            self.assertIn("z.txt [edits=0] [whole name] 'Joaquim Fernandes Quintella'", rows[0])
            self.assertEqual(sum("[whole name]" in row for row in rows), 1)
        self.register("Joaquim Fernandes")
        out = self.people()
        self.assertNotIn("whole name", out)
        self.assertEqual(re.findall(r"(\w)\.txt", out), list("acdefz"))

    def test_a_common_surname(self):
        """Q2079"""
        self.register("Bento Lopes", "Rui Prata", "Antonio Lopes")
        self.write(**{f"p{n:03d}": "Manoel Lopes" if n < 103 else "Ant.o Lopes" if n == 110 else "Roza Prata" if n > 114 else "texto do livro" for n in range(121)})
        out = self.people()
        self.assertIn("Lopes (P-0001, P-0003): 104 of 121 pages, too common to help alone\n", out)
        self.assertEqual(out.count("Lopes'"), 1)
        self.assertIn("[possible short form of the first name] 'Ant.o Lopes'", out)
        self.assertIn("Prata (P-0002): 6 pages\n", out)
        self.assertEqual(out.count("'Roza Prata'"), 5)
        family = json.loads(self.people("--json", "--top", "200"))["surname_only"][0]
        self.assertEqual((family["pages_matched"], len(family["matches"])), (104, 104))
        self.write(**{f"p{n}": "Manoel Lopes" for n in range(9)})
        self.assertNotIn("too common", self.people())

    def test_two_surnames_across_a_line_end(self):
        """Q2070"""
        name = "Joaquim Fernandes Quintella"
        self.assertEqual(self.full(name, "filho de Joaquim\nFernandes Quintella, lavrador"), ["filho de Joaquim | Fernandes Quintella, lavrador"])
        for text in ("Joaquim Lopes\nFernandes Bento", "Lopes Joaquim\nFernandes Bento", "Joaquim Lopes\nFernandes Quintella", "filho de Joaquim\nBento Fernandes", "filho de Joaquim\n\nBento Fernandes"):
            self.assertEqual(self.full(name, text), [], text)

    def test_one_line_for_several_people(self):
        """Q2073"""
        self.register("Joaquim Quintella", "Joaquim Quintella", "Anna Lis")
        self.write(a="filho de Joaquim Quintella", b="neto de Joaquim Quintella e de Anna Lis")
        out = self.people()
        self.assertIn("P-0001, P-0002  Joaquim Quintella: 2 pages, fits 2 people\n", out)
        self.assertIn("P-0003  Anna Lis: 1 page\n", out)
        self.assertEqual(out.count("'filho de Joaquim Quintella'"), 1)
        self.assertEqual(out.count("'neto de Joaquim Quintella e de Anna Lis'"), 2)
        report = json.loads(self.people("--json"))
        self.assertEqual([(person["person_id"], person["pages_matched"], len(person["matches"])) for person in report["people"]], [("P-0001", 2, 2), ("P-0002", 2, 2), ("P-0003", 1, 1)])
        self.register("Jan Nowak", "Ewa Nowak")
        self.write(a="Jan Nowak i Ewa Nowak")
        self.assertNotIn("fits", self.people())


class TestReview(Pages):
    """Faults that a review of this round found."""

    def test_heading_hides_living_people(self):
        self.register("JAN LIS FATHER OF ANA LIS", ("Ana Lis", "living"))
        self.write(p="Jan Lis, rolnik")
        text, report = self.people(), self.people("--json")
        self.assertIn("JAN LIS: 1 page", text)
        for shown in (text, report):
            self.assertNotIn("ana lis", shown.lower())
        self.register("JAN LIS FATHER OF EWA LIS", ("Ana Lis", "living"))
        self.assertIn("JAN LIS FATHER OF EWA LIS: 1 page", self.people())

    def test_hidden_names_in_any_capitals(self):
        for living, written in (("Ana Lis", "anna Lis"), ("Ana Lis", "ana lis"), ("Ana Lis", "ANNA LIS"), ("Ana Lis", "aNNA LIS"), ("Ana Lis", "lis anna"),
                                ("Ana Lis", "a. lis"), ("Ana Maria Lis", "ana-maria lis"), ("Ana Maria Lis", "Ana-maria Lis"), ("Luís Prata", "luiz prata")):
            for args in ((), ("--json",)):
                with self.subTest(living=living, written=written, args=args):
                    self.register("Jan Lis", (living, "living"))
                    self.write(p=f"Jan Lis, {written}")
                    self.assertIn("Jan Lis, [name withheld]", shown := self.people(*args))
                    self.assertNotIn(written, shown)

    def test_a_name_in_two_groups(self):
        for term, text in (("Ioanna Lis", "Joana Lis"), ("Joana Lis", "Ioanna Lis"), ("Агафья Лис", "Гафия Лис"), ("Гафия Лис", "Агафья Лис")):
            with self.subTest(term=term, text=text):
                self.assertIsNotNone(self.hits(term, text))
        names = [name for group in htr_search._first_name_groups()[1].values() for name in group]
        self.assertEqual(len(names), len(set(names)))  # A name that stands in two groups joins them.

    def test_surnames_on_both_sides_of_e(self):
        for name, text in (("João Bento e Silva", "João Bento"), ("João Bento e Silva", "João Silva"), ("João Domingos e Silva", "João Domingos"), ("João Bento e Silva", "João Bento e Silva")):
            with self.subTest(name=name, text=text):
                self.assertEqual(self.full(name, text), [text])

    def test_a_small_word_between(self):
        for text in ("Ana dos Reis", "Ana Rosa dos Reis"):
            self.write(p=text)
            self.assertEqual(self.report("Ana Reis")["pages_with_name_between"], [{"term": "Ana Reis", "files": [str(self.pages / "p.txt")]}])
            self.assertIn("with another name between the words", self.terms("Ana Reis"))
        self.write(p="Ana Reis")
        self.assertNotIn("pages_with_name_between", self.report("Ana Reis"))

    def test_another_person_on_the_next_line(self):
        self.assertEqual(self.full("Ana Lima Lopes", "Ana\nEva Lima Lopes"), [])
        self.assertNotIn("[whole name]", self.people())
        self.assertEqual(self.full("Ana Lima Lopes", "Ana\nLima Lopes"), ["Ana | Lima Lopes"])
        self.assertEqual(self.full("Ana Maria Lopes", "Ana\nMaria Lopes"), ["Ana | Maria Lopes"])

    def test_another_surname_on_the_next_line(self):
        self.write(p="João\nSilveira")
        found = self.report("João Silva")["matches"]
        self.assertFalse(found and found[0]["terms"]["João Silva"]["edits"] == 0)
        for term, text in (("João Silva", "João\nSilva"), ("Jan Nowak", "Jana\nNowaka"), ("Jan Kowalski", "Jana\nKowalskiego")):
            with self.subTest(term=term):
                self.write(p=text)
                self.assertEqual(self.report(term)["matches"][0]["terms"][term]["edits"], 0)

    def test_page_under_the_threshold(self):
        both = ("Francisca", "Lopes")
        self.write(p="Francisco Lopes")
        text, report = self.terms(*both, args=("--min-terms", "2")), self.report(*both, args=("--min-terms", "2"))
        self.assertIn("matched (>=2 terms): 0", text)
        self.assertIn("Nearest to 'Francisca': 'Francisco Lopes' on ", text)
        self.assertEqual(report["matches"], [])
        self.assertEqual([(near["term"], near["line"], near["another_first_name"]) for near in report["nearest_spellings"]], [("Francisca", "Francisco Lopes", True)])
        hidden = json.dumps(self.report(*both, args=("--min-terms", "2", "--no-text")))
        self.assertNotIn("Francisc", hidden)
        self.assertEqual(len(self.report("Francisca")["matches"]), 1)  # Alone, the marked page stays.
        self.write(p="Francisco Lopes\nFrancisca")
        self.assertEqual(len(self.report(*both, args=("--min-terms", "2"))["matches"]), 1)

    def test_pages_full_of_the_other_sex(self):
        """A short look at a page full of Francisco finds the same pages as a full one."""
        line = "filho de Francisco Lopes e de Maria Prata"
        pages = {"none": [line] * 25, "first": ["Francisca Lopes", *[line] * 24], "last": [*[line] * 24, "Francisca Lopes"], "inside": [*[line] * 9, line + ", Francisca", *[line] * 9],
                 "misread": [*[line] * 24, "Franciscn Lopes"]}
        self.write(**{name: "\n".join(lines) for name, lines in pages.items()})
        marked = {match["page"]: match["terms"]["Francisca"] for match in self.report("Francisca")["matches"]}
        self.assertEqual(set(marked), set(pages))
        for name in ("first", "last", "inside"):
            self.assertEqual(marked[name], {**marked[name], "edits": 0})
            self.assertIn("Francisca", marked[name]["line"])
        self.assertIn("Franciscn", marked["misread"]["line"])
        self.assertIn("Francisco", marked["none"]["line"])

    def test_second_first_name_misspelled(self):
        for name, text in (("Maria Josefa Quintella", "Maria Josepha Quintella"), ("Maria Josefa Quintella", "Maria Jcsefa Quintella"), ("Lúcia Filipe Silva", "Lúcia Filips Silva"),
                           ("Tomás Josefa de Bento", "Tomás Anna Josefa de Bento")):
            with self.subTest(text=text):
                self.assertEqual(self.full(name, text), [text])
        self.assertEqual(self.full("Maria Quintella", "Maria Xavera Quintella"), [])

    def test_a_first_name_more_or_less(self):
        for term, text in (("Ewa Wiśniewska", "Ewa Antonina Wiśśniewska"), ("Estêvão Luzia Domingos", "Estêvão Domingos")):
            with self.subTest(term=term):
                self.assertIsNotNone(self.hits(term, text))

    def test_living_name_behind_a_first_name(self):
        for dead, living, text, shown in (("Ana Lis", "Bento Lis", "Ana. Bento Lis", "Ana. [name withheld]"), ("Ana Lis", "Bento Lis", "Ana; Bento Lis", "Ana; [name withheld]"),
                                          ("Ana Lis", "Bento Lis", "Ana Bento Lis", "Ana [name withheld]"), ("Ana da Luz Silva", "Bento Silva", "Ana da Luz. Bento Silva", "Ana da Luz. [name withheld]"), ("Karl Weber", "Carl Weber", "Karl Carl Weber", "Karl [name withheld]")):
            with self.subTest(text=text):
                self.register(dead, (living, "living"))
                self.write(p=text)
                self.assertIn(shown, self.people())
                self.assertNotIn(living, self.people() + self.people("--json"))
        self.assertEqual(self.full("Ana Lis", "Ana. Bento Lis"), [])

    def test_names_in_small_letters_and_capital_e(self):
        for name, text in (("Ana da Luz da Silva", "ana da luz da silva"), ("João Bento E Silva", "João Bento"), ("João Bento E Silva", "João Bento E Silva")):
            with self.subTest(name=name, text=text):
                self.assertEqual(self.full(name, text), [text])
        self.assertIn("[whole name]", self.people())

    def test_surname_above_another_first_name(self):
        self.assertEqual(self.full("Ana Lima Lopes", "Ana\nLima Lopes, Eva"), [])
        self.assertIn("'Lima Lopes, Eva'", self.people())
        self.assertEqual(self.full("Ana Lima Lopes", "Ana\nLima Lopes, lavradora"), ["Ana | Lima Lopes, lavradora"])

    def test_case_forms_stay_near(self):
        for term, text in (("Jan Lis", "Janem Lisem"), ("Jan Kowalski", "Janowi Kowalskiemu"), ("Jan Novák", "Janem Novákem"), ("Иван Мельник", "Иваном Мельником"),
                           ("Joannes Novak", "Joannem Novakum")):
            with self.subTest(term=term):
                self.write(p=text)
                self.assertIn(repr(text), self.terms(term))
                report = self.report(term)
                self.assertTrue(report["matches"] or report["nearest_spellings"][0]["line"] == text)
                self.assertNotIn("pages_with_name_between", report)

    def test_small_letters_and_the_threshold(self):
        self.write(p="francisco lopes")
        self.assertEqual(self.report("Francisca", "Lopes", args=("--min-terms", "2"))["matches"], [])
        self.assertIn("Nearest to 'Francisca': 'francisco lopes' on ", self.terms("Francisca", "Lopes", args=("--min-terms", "2")))

    def test_every_near_page_is_named(self):
        """A page that comes near a name stands in the output, also if another page holds the name."""
        for name, text in (("Luzia Joana da Costa", "filho de Luzia Joana da"), ("Josefa Gomes", "filho de Josefo Gtmes"), ("José Gomes", "filho de Josefa Gtmes"),
                           ("Ana Neves Costa", "Ana Neves"), ("Luís Bento", "filha de Luísa Bento"), ("António da Domingos Souza", "António da Domigos Costa")):
            with self.subTest(name=name):
                self.register(name)
                self.write(p=text, q=name)
                report = json.loads(self.people("--json"))
                self.assertEqual([match["page"] for match in report["people"][0]["matches"]], ["q"])
                self.assertIn(text, [match["line"] for kept in ("nearest_spellings", "surname_only") for entry in report.get(kept, ()) for match in entry["matches"]])
                self.assertIn(repr(text), self.people())
                self.assertNotIn(name.split()[0], self.people("--json", "--no-text"))
        self.write(a="Anna Zimmermann", **{f"p{n}": f"Karl Zimmermann {n}" for n in range(5)})
        report = self.report("Anna Zimmermann")
        self.assertEqual(len(report["matches"]), 1)
        self.assertEqual(len({near["source_file"] for near in report["nearest_spellings"]}), 5)
        self.assertIn("; and 2 more pages.", self.terms("Anna Zimmermann"))

    def test_near_lines_hide_living_people(self):
        self.register("Ana Neves Costa", ("Rui Prata", "living"))
        self.write(p="Ana Neves, mãe de Rui Prata")
        self.assertIn("'Ana Neves, mãe de [name withheld]'", self.people())
        self.assertNotIn("Rui Prata", self.people("--json"))


class TestLongInput(Pages):
    def test_long_input(self):
        """Q2069, Q2071 and Q2084: the time grows with the text."""
        self.register("Joaquim Fernandes Quintella", ("Ana Prata", "living"))
        for text in ("Joaquim " * 20000, "a" * 100000, "Joaquim\n" * 20000, "Nowak Jan " * 10000, "9" * 20000 + " Joaquim"):
            self.write(p=text + "\nJoaquim Quintello Nowak Jan")
            start = time.process_time()
            self.terms("Joaquim Quintella", "Jan Nowak", "Francisca Lopes")
            self.people()
            self.assertLess(time.process_time() - start, 20, text[:20])


class TestImports(Case):
    def test_short_output(self):
        """Q2082"""
        source = self.case.parent / "search.json"

        def run(goal, *items, **fields):
            source.write_text(json.dumps({"source": "manual", "source_or_domain": "mill.example.org", "query": "Lis", "captured_at": "2026-05-04",
                                          "coverage": {"complete": True}, "items": items, **fields}), encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = register_search.main(["--case-dir", str(self.case), "--input", str(source), "--research-goal", goal])
            self.assertEqual(code, 0, err.getvalue())
            return out.getvalue(), err.getvalue()

        one = {"id": "1", "source_title": "Birth act 1", "summary": "baptized"}
        out = run("Find Ada", one)[0]
        result = json.loads(out)
        self.assertEqual(result, {"added_artifacts": 1, "new_artifact_ids": result["new_artifact_ids"], "added_search_log": True, "search_id": result["search_id"], "result_status": "found", "notes": []})
        self.assertEqual(out.count(result["new_artifact_ids"][0]), 1)
        again = json.loads(run("Find Ada", one)[0])
        self.assertEqual((again["added_artifacts"], again["added_search_log"], again["artifact_ids"]), (0, False, result["new_artifact_ids"]))
        self.assertIn("same_input_as", json.loads(run("Find Bo", one)[0]))
        self.assertIn("possible_repeats", json.loads(run("Find Ada", {**one, "summary": "born"})[0]))
        out, err = run("Find Cy", captured_at="2999-01-01")
        self.assertEqual([part.count("is no full date or lies in the future") for part in (json.loads(out)["notes"][0], out, err)], [1, 1, 1])
        kept = register_search.register(self.case, source, "Find Cy")
        self.assertLessEqual({"artifact_ids", "new_artifact_ids", "notes", "claims_created", "persons_created", "relationships_created", "updated_search_log", "already_reviewed"}, set(kept))


if __name__ == "__main__":
    unittest.main()
