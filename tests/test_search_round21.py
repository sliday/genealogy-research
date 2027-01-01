"""Check far terms, middle names, short forms, shared lines and repeated rows in htr_search.py. Fictional data only."""
import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import htr_search


class Pages(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.pages = self.root / "pages"
        self.pages.mkdir()

    def write(self, name, text):
        (self.pages / name).write_text(text + "\n", encoding="utf-8")

    def search(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = htr_search.main([str(self.pages), *args])
        self.assertEqual(code, 0, out.getvalue() + err.getvalue())
        return out.getvalue(), err.getvalue()

    def terms(self, *names, args=()):
        return self.search(*(part for name in names for part in ("--term", name)), *args)

    def report(self, *names, args=()):
        return json.loads(self.terms(*names, args=("--json", *args))[0])


class TestFarTerms(Pages):
    def far(self, lines, first="Baptismo de Roza filha de Manoel Cerqueira", last="Baptismo de Bento filho de Joaquina Quintella"):
        self.write("p.txt", "\n".join([first, *["texto do livro"] * (lines - 1), last]))

    def test_terms_far_apart(self):
        """Q2006"""
        self.far(31)
        self.write("q.txt", "Manoel Cerqueira\nJoaquina Quintella")
        out = self.terms("Cerqueira", "Quintella")[0]
        self.assertEqual(out.count("31 lines apart: perhaps two entries"), 1)
        self.assertEqual(out.count("lines apart"), 1)
        matches = {match["page"]: match.get("lines_apart") for match in self.report("Cerqueira", "Quintella")["matches"]}
        self.assertEqual(matches, {"p": 31, "q": None})
        self.assertEqual(self.report("Cerqueira", "Quintella", args=("--no-text",))["matches"][1]["lines_apart"], 31)

    def test_near_terms_and_one_term_stay_quiet(self):
        """Q2006"""
        for lines in (1, 4, 10):
            self.far(lines)
            self.assertNotIn("lines apart", self.terms("Cerqueira", "Quintella")[0])
        self.far(11)
        self.assertIn("11 lines apart", self.terms("Cerqueira", "Quintella")[0])
        self.assertNotIn("lines apart", self.terms("Cerqueira")[0])
        self.assertNotIn("lines apart", self.terms("Cerqueira", "Nowak")[0])
        self.far(31, last="Bento Quintella e Maria Cerqueira")
        self.assertNotIn("lines apart", self.terms("Cerqueira", "Quintella")[0])

    def test_a_nearer_loose_line_counts(self):
        """Q2006: the line shown for a loose hit is only the first of several."""
        self.write("p.txt", "\n".join(["Roza Cerqueyra", *["texto"] * 30, "Bento Quintella", "Anna Cerqueyra"]))
        self.assertNotIn("lines apart", self.terms("Cerqueira", "Quintella")[0])


class TestNameBetween(Pages):
    def test_middle_name(self):
        """Q2009"""
        self.write("a.txt", "filha de Maria Roza Quintella solteira")
        self.write("b.txt", "Maria Quintella")
        self.write("c.txt", "Maria da Conceição Quintella")
        out, err = self.terms("Maria Quintella")
        self.assertIn('If the words can stand in another order, or have another name between them, use --term "Maria" --term "Quintella".', err)
        line = f"1 more page holds 'Maria Quintella' with another name between the words: {self.pages / 'c.txt'}.\n"
        self.assertIn(line, out)
        self.assertEqual(self.report("Maria Quintella")["pages_with_name_between"], [{"term": "Maria Quintella", "files": [str(self.pages / "c.txt")]}])
        self.assertEqual(self.report("Maria Quintella", args=("--no-text",))["pages_with_name_between"], [{"term": "term 1", "files": [str(self.pages / "c.txt")]}])
        self.assertIn(line, self.terms("Maria Quintella|Quintella Maria")[0])

    def test_other_scripts(self):
        """Q2009"""
        for term, text in (("Иван Мельник", "Иванъ Петровичъ Сидоровъ Мельникъ"), ("Jan Kowalski", "syn Jana Marii Zofii Kowalskiego"), ("Johann Schroeter", "Johann Gottlieb Bartholomäus Schroeter")):
            self.write("p.txt", text)
            out = self.terms(term)[0]
            self.assertTrue("another name between" in out or f"{term} [edits=" in out, (term, out))

    def test_quiet(self):
        """Q2009"""
        self.write("c.txt", "Maria da Conceição Quintella")
        self.assertEqual(self.terms("Quintella")[1], "")
        for names in (("Quintella",), ("Maria", "Quintella")):
            self.assertNotIn("between", "".join(self.terms(*names)))
        for text in ("Maria filha de Antonio Quintella", "Maria, Joana Conceição Quintella", "Maria Roza. Bento Joaquim Quintella", "Quintella da Conceição Maria", "Maria da Conceição\nBento Joaquim Quintella",
                     "Maria e Joana Conceição Quintella"):
            self.write("c.txt", text)
            self.assertNotIn("between the words", self.terms("Maria Quintella")[0], text)


class TestShortForms(Pages):
    def short(self, term, text, *args):
        self.write("p.txt", text)
        return [line.split("\t")[1] for line in self.terms(term, args=args)[0].splitlines() if "possible short form" in line]

    def test_short_forms_stand_after_the_hits(self):
        """Q2007"""
        self.write("p1.txt", "Antonio Cerqueira e Maria Pereira")
        self.write("p0.txt", "Ant.o Cerq.ra e M.a Per.a")
        for term, form in (("Antonio", "Ant.o"), ("Cerqueira", "Cerq.ra"), ("Pereira", "Per.a"), ("Maria", "M.a"), ("Antonio Cerqueira", "Ant.o Cerq.ra")):
            out = self.terms(term)[0]
            self.assertIn("matched (>=1 terms): 1\n", out)
            self.assertEqual(out.splitlines()[-2], f"{self.pages / 'p0.txt'}\tpossible short form: {form} 'Ant.o Cerq.ra e M.a Per.a'")
            self.assertEqual(out.splitlines()[-3], f"{self.pages / 'p1.txt'}\t'Antonio Cerqueira e Maria Pereira'")
        found = self.report("Antonio")
        self.assertEqual((found["pages_matched"], found["pages_with_possible_short_forms"]), (1, 1))
        self.assertEqual(found["possible_short_forms"], [{"source_file": str(self.pages / "p0.txt"), "term": "Antonio", "short_form": "Ant.o", "line": "Ant.o Cerq.ra e M.a Per.a"}])
        out = self.terms("Antonio", "Cerqueira")[0]
        self.assertIn("possible short form: Ant.o for Antonio, Cerq.ra for Cerqueira 'Ant.o", out)

    def test_other_languages(self):
        """Q2007"""
        for term, text, form in (("Johann", "Joh. Gottl. Schroeter Sohn des", "Joh."), ("Gottlieb|Theophil", "filius Gottl. Schroeter", "Gottl."), ("Bartholomäus", "filius Barth. Schulz", "Barth."),
                                 ("Francisco", "filho de Fco. Lopes", "Fco."), ("Иван", "сынъ Ив. Мельника", "Ив."), ("Cerqueira", "Rui Cerq. e Maria", "Cerq."), ("Antonio", "filho de Antº Lopes", "Antº")):
            self.assertEqual(self.short(term, text), [f"possible short form: {form} {text!r}"], term)

    def test_ordinary_words_stay_quiet(self):
        """Q2007"""
        for term, text in (("Andreas", "Ant. Lopes"), ("Mariana", "filha de Maria. Testemunhas"), ("Joanna", "syn Jana. Świadek"), ("Lisowski", "Anna Lis. Świadek Jan"), ("Kowalski", "Jan Kowal. Świadek"),
                           ("Kowalski", "byl kowal. Jan"), ("Johann", "J. Lopes"), ("Novak", "5 Nov. 1850"), ("Decker", "den 5 Dec. anno"), ("August", "Aug. 1850"), ("Andreas", "And. 12"),
                           ("Antonio", "antigo. Maria"), ("Cerqueira", "C.a Lopes"), ("Мельник", "Иванъ Мел. Свидѣтель"), ("Seniora", "Sr.a Lopes"), ("Johann", "Johannes. Zeuge")):
            self.assertEqual(self.short(term, text), [], (term, text))

    def test_months_and_offices_stay_quiet(self):
        """Q2007: months, words of an office and the county are no names."""
        for term, text in (("Januário", "Aos 5 de Jan.ro de 1850"), ("Julio", "Aos tres de Jul.o de mil"), ("Novaes", "seis de Nov.o de mil"), ("Martinus", "Die 5. Mart. baptizatus est Petrus"), ("Martin", "den 5. Mart. ist getauft"),
                           ("Julio", "Aos 5 de Jul. baptizei"), ("Марина", "5-го Мар. крещена"), ("Katharina", "Kath. Pfarramt Neudorf"), ("Katarzyna", "wyzn. Rz. Kat. Parafia"), ("Wojciech", "Woj. Kieleckie"), ("Dominik", "Anno Dom. Petrus"), ("Julian", "mense Jul. baptizatus est"), ("Julian", "Die 5 mensis Jul. baptizatus"), ("Januário", "no mez de Jan.ro de mil"), ("Johann", "zur St. Joh. Kirche"),
                           ("Conceição", "natural do Conc.o de Braga"), ("Степан", "Ст. ст. крещена")):
            self.assertEqual(self.short(term, text), [], (term, text))
        for term, text, form in (("Martin", "filius Mart. Schulz", "Mart."), ("Martinha", "Mart.a Lopes", "Mart.a"), ("Conceição", "Maria da Conc.ão", "Conc.ão"), ("Katharina", "Tochter Kath. Schulz", "Kath."), ("Wojciech", "syn Woj. Lisa", "Woj."),
                                 ("Johann", "12. Joh. Schulz", "Joh."), ("Katharina", "Kath. Meyer, Ehefrau", "Kath."), ("Januário", "filho de Jan.ro Lopes", "Jan.ro"), ("Wojciech", "Woj. Nowak", "Woj."), ("Степан", "Степ. Мельникъ", "Степ."), ("Иван", "сынъ Ив. Мельника", "Ив.")):
            self.assertEqual(self.short(term, text), [f"possible short form: {form} {text!r}"], term)

    def test_short_surname_forms_need_four_letters(self):
        """Q2007"""
        for term, text in (("Lisowski", "Lis. e Maria"), ("Lisowski", "syn Lis. Jana"), ("Cerqueira", "Rui Cer. e Maria"), ("Мельник", "сынъ Мел. и Марія"), ("Schroeter", "filius Sch. et Anna")):
            self.assertEqual(self.short(term, text), [], (term, text))
        for term, text, form in (("Lisowski", "Lisow. e Maria", "Lisow."), ("Pereira", "Per.a e Maria", "Per.a"), ("Pereira", "Perª e Maria", "Perª"), ("Johann", "Joh. et Anna", "Joh."), ("Иван", "Ив. и Марія", "Ив.")):
            self.assertEqual(self.short(term, text), [f"possible short form: {form} {text!r}"], term)

    def test_private_report_shows_no_name(self):
        """Q2007"""
        self.write("p.txt", "Ant.o Cerq.ra")
        out = self.terms("Antonio", args=("--json", "--no-text"))[0]
        self.assertNotIn("Ant.o", out)
        self.assertNotIn("Cerq", out)
        self.assertEqual(json.loads(out)["possible_short_forms"][0]["term"], "term 1")

    def test_many_pages_give_a_few_lines(self):
        """Q2007"""
        for number in range(30):
            self.write(f"p{number:02}.txt", "M.a Lopes")
        out = self.terms("Maria")[0]
        self.assertEqual(out.count("possible short form: "), 5)
        self.assertIn("25 more pages have a possible short form.", out)
        self.assertEqual(self.report("Maria")["pages_with_possible_short_forms"], 30)

    def test_long_lines_are_fast(self):
        """Q2007 and Q2009"""
        start = time.process_time()
        for text in ("A" * 100000 + ".o", "Ant. " * 20000, "Maria Roza " * 10000, "A." * 30000):
            self.write("p.txt", text)
            self.terms("Antonio")
            self.terms("Maria Quintella")
        self.assertLess(time.process_time() - start, 20)


class TestSharedLine(Pages):
    def test_one_line_is_printed_once(self):
        """Q2005"""
        line = "Lourenço Cerqueira e de Maria Quintella do lugar"
        self.write("p.txt", f"texto\n{line}\nAnna Quintella")
        out = self.terms("Cerqueira", "Quintella")[0]
        self.assertIn(f"\t2/2\tCerqueira [edits=0], Quintella [edits=0] {line!r} (+1 more line)\n", out)
        out = self.terms("Cerqueira", "Quintella", args=("--locations",))[0]
        self.assertIn(f"Cerqueira [edits=0], Quintella [edits=0] [lines=2] {line!r} (+1 more line) [other lines=3]\n", out)
        terms = self.report("Cerqueira", "Quintella")["matches"][0]["terms"]
        self.assertEqual([terms[name]["line"] for name in ("Cerqueira", "Quintella")], [line, line])

    def test_other_lines_keep_their_text(self):
        """Q2005"""
        for text in ("Cerqueira pai\nQuintella mãe", "Cerqueira pai\nlivro\nQuintella mãe"):
            self.write("p.txt", text)
            self.assertIn("Cerqueira [edits=0] 'Cerqueira pai'; Quintella [edits=0] 'Quintella mãe'\n", self.terms("Cerqueira", "Quintella")[0])


class TestKnownRows(Pages):
    def known(self, *rows):
        table = self.root / "known.csv"
        table.write_text("file,term\n" + "\n".join(rows) + "\n", encoding="utf-8")
        args = [str(self.pages), "--known", str(table)]
        out = []
        for more in ([], ["--json"]):
            with redirect_stdout(io.StringIO()) as text, redirect_stderr(io.StringIO()):
                htr_search.main([*args, *more])
            out.append(text.getvalue())
        return out[0], json.loads(out[1])

    def test_equal_rows(self):
        """Q974"""
        self.write("0001.txt", "Jan Kulesza")
        out, found = self.known("0001,Kulesza", "0001,Kulesza")
        self.assertIn("Known names found: 1 of 1", out)
        self.assertIn("1 row repeats a search pattern and does not count: 0001: Kulesza", out)
        self.assertEqual((found["known_total"], found["repeated"]), (1, [{"file": "0001", "term": "Kulesza", "same_as": "Kulesza"}]))
        out, found = self.known("0009,Kulesza", "0009,Kulesza", "0001,Kulesza")
        self.assertEqual((found["known_total"], found["unchecked_count"], len(found["repeated"])), (2, 1, 1))
        self.assertEqual(self.known("0001,Kulesza", "0001,Jan")[1]["repeated"], [])


class TestNearestSpelling(Pages):
    def test_word_outside_the_limit_is_named(self):
        """Q2008"""
        self.write("p1.txt", "Lourenço Cerq.ra e de Maria Qtella do lugar")
        self.write("p2.txt", "Manoel Lopes")
        out = self.terms("Quintella")[0]
        self.assertIn(f"No match. Nearest: 'Qtella' on {self.pages / 'p1.txt'}, 3 edits, limit 2.", out)
        self.assertNotIn("Verify candidate pages", out)
        self.assertIn("Zero matches never proves absence.", out)
        self.assertIn("--known", out)
        self.assertEqual(self.report("Quintella")["nearest_spellings"],
                         [{"term": "Quintella", "word": "Qtella", "source_file": str(self.pages / "p1.txt"), "edits": 3, "edit_limit": 2}])
        hidden = self.terms("Quintella", args=("--json", "--no-text"))[0]
        self.assertNotIn("Qtella", hidden)
        self.assertEqual(json.loads(hidden)["nearest_spellings"][0]["word"], None)
        out = self.terms("Quintella", "Lopes")[0]
        self.assertIn(f"Nearest to 'Quintella': 'Qtella' on {self.pages / 'p1.txt'}, 3 edits, limit 2.\n", out)
        self.assertIn("Verify candidate pages", out)

    def test_at_most_three_pages(self):
        """Q2008"""
        for n in range(1, 7):
            self.write(f"p{n}.txt", "Maria Qtella Qtella")
        out = self.terms("Quintella")[0]
        self.assertEqual([out.count(f"p{n}.txt") for n in range(1, 7)], [1, 1, 1, 0, 0, 0])
        self.assertEqual(len(self.report("Quintella")["nearest_spellings"]), 3)

    def test_quiet_cases(self):
        """Q2008: a term with a hit, and words too far away or without a capital."""
        self.write("p1.txt", "Maria Qtella do lugar\nAnna Quintella")
        out = self.terms("Quintella")[0]
        self.assertNotIn("earest", out)
        self.assertIn("Verify candidate pages", out)
        self.write("p1.txt", "Maria Qila do lugar\nqtella")
        for name in ("Quintella", "Wiśniewski", "Кузнецов", "Шевченко", "Hoffmann", "Lopes"):
            out = self.terms(name)[0]
            self.assertIn("No match. Zero matches never proves absence.", out, name)
            self.assertNotIn("earest", out)
            self.assertNotIn("nearest_spellings", self.report(name))
        self.write("p1.txt", "Anno Roze Łucek Jen Иона Шевчук")
        for name in ("Anna", "Roza", "Jan", "Иван", "Lima"):
            self.assertNotIn("earest", self.terms(name)[0], name)

    def test_names_of_five_letters_and_common_words(self):
        """Q2008"""
        self.write("p1.txt", "O Padre Joaquim")
        for name in ("Pedro", "Lopes", "Иванъ"):
            self.assertNotIn("earest", self.terms(name)[0], name)
        for count in (9, 10):
            for n in range(count):
                self.write(f"q{n}.txt", f"Act {n}, Qtella")
            self.assertEqual("Nearest: 'Qtella'" in self.terms("Quintella")[0], count == 9)
        self.write("p1.txt", "Reg. Bez. Posen, Сер. Покровское")
        for name in ("Regina", "Сергей"):
            self.assertNotIn("earest", self.terms(name)[0], name)

    def test_other_letters(self):
        """Q2008"""
        for name, word in (("Łukasiewicz", "Łukszewycz"), ("Шевченко", "Шивчинко"), ("Müller", "Möler")):
            self.write("p1.txt", f"syn {word} tamże")
            self.assertIn(f"Nearest: '{word}' on ", self.terms(name)[0], name)

    def test_short_form_keeps_the_line_about_pages(self):
        """Q2008: a page with a possible short form is a candidate."""
        self.write("p1.txt", "filho de Ant.o Lopes")
        self.assertIn("Verify candidate pages", self.terms("Antonio")[0])

    def test_short_form_is_named_once(self):
        """Q2008: a word is a short form or a near spelling, not both."""
        self.write("p1.txt", "Jan Kirch. zu Neudorf")
        self.write("p2.txt", "Anna Kirch")
        out = self.terms("Kirchner")[0]
        self.assertIn("possible short form: Kirch.", out)
        self.assertNotIn("earest", out)
        self.assertNotIn("nearest_spellings", self.report("Kirchner"))
        self.write("p3.txt", "Anna Kirchxyz")
        self.assertEqual([near["word"] for near in self.report("Kirchner").get("nearest_spellings", ())], ["Kirchxyz"])

    def test_joined_word_is_fast(self):
        """Q2008"""
        self.write("p1.txt", "Q" * 50000 + "\n" + "Qt" * 25000 + "\n" + "Qa." * 20000)
        start = time.process_time()
        self.terms("Quintella")
        self.assertLess(time.process_time() - start, 15)


class TestInitialIAndJ(Pages):
    def hits(self, name, *lines):
        self.write("p.txt", "\n".join(lines))
        found = self.report(name)["matches"]
        return [(hit["edits"], hit["line"]) for match in found for hit in match["terms"].values()]

    def test_one_letter_at_the_start(self):
        """Q2010"""
        for name, line in (("Joannes", "filius Ioannis"), ("Ioannes", "filius Joannis"), ("Jan", "Ian Wilk"), ("Ian", "Jan Wilk"), ("Jacobus", "Iacobi Wilk"), ("Joanna", "Ioannae Wilk"),
                           ("Jankowski", "Iankowskiego"), ("Ignacy", "Jgnacego Wilka"), ("Johann", "Iohann Roth"), ("Jan Kowalski", "Ian Kowalski"), ("Maria Joanna", "Maria Ioanna"), ("Jakub|Якуб", "Iakuba Wilka")):
            self.assertEqual(self.hits(name, line), [(0, line)], name)

    def test_other_words_stay_apart(self):
        """Q2010"""
        for name, line in (("Jan", "Ianuarii 1790"), ("Jan", "Marianna Ianowska"), ("Iwan", "Ajwan"), ("Jan", "Dian Roth"), ("Jura", "de iure"), ("Иван", "Jwan"), ("Яков", "Iakow"), ("Анна", "Ianna"),
                           ("Julia", "die 5 Iulii 1790"), ("Junia", "die 5 Iunii"), ("Julia", "mense Iulii"), ("Julius", "die 5 Iulii"), ("Julius", "die 5. Iulii"), ("Junius", "die 5ta Iunii")):
            self.assertEqual(self.hits(name, line), [], name)
        self.assertEqual(self.hits("Jan", "Ianuarii 1790 baptizatus Ian Wilk filius Casimiri", "Ian"), [(0, "Ianuarii 1790 baptizatus Ian Wilk filius Casimiri")])

    def test_names_beside_numbers_and_months(self):
        """Q2010"""
        for name, line in (("Julia", "Iuliae Roth"), ("Julia", "5 Iulii baptizata Iulia Roth"), ("Julius", "filius Iulii Roth"), ("Joannes", "Act 1790, Ioannes Roth"), ("Jan", "Nr 5: Ian Wilk")):
            self.assertEqual(self.hits(name, line), [(0, line)], name)

    def test_given_spelling_keeps_its_rules(self):
        """Q2010"""
        for values in (["Joannes|Ioannes"], ["Joannes", "Ioannes"], ["Jan", "Ian"]):
            self.assertFalse(any(term.respelled for term in htr_search.parse_terms(values)), values)
        for name in ("Иван", "Йосиф", "Kowalski", "Müller", "Łucja", "Maria"):
            self.assertEqual([p for p in htr_search.parse_terms([name])[0].respelled if p[0][0] in "ij"], [], name)


class TestRepeatedExactLine(Pages):
    SIGNED = "Akt ten podpisał Ksiądz Piotr Lipski proboszcz"

    def book(self, signed, pages=30, other=(17, 25)):
        for n in range(1, pages + 1):
            self.write(f"s_{n:02}.txt", f"Act {n}\n" + (f"{self.SIGNED}\n" if n <= signed else "") + ("i Andrzej Lipski gospodarz tamże" if n in other else "stawił się"))

    def test_other_line_comes_before_the_signature(self):
        """Q2004"""
        self.book(30)
        out = self.terms("Lipski", args=("--top", "5"))[0]
        rows = [line for line in out.splitlines() if "\t" in line]
        self.assertEqual([Path(row.split("\t")[0]).stem for row in rows], ["s_17", "s_25", "s_01", "s_02", "s_03"])
        self.assertIn("'i Andrzej Lipski gospodarz tamże' (+1 more line)", rows[0])
        self.assertEqual(out.count(self.SIGNED), 1)
        self.assertIn("on 30 pages (edits=0)", out)
        self.assertIn("can also be the person you look for", out)
        self.assertIn("matched (>=1 terms): 30", out)
        report = self.report("Lipski")
        self.assertEqual(report["pages_matched"], 30)
        self.assertEqual(report["repeated_lines"], [{"term": "Lipski", "line": self.SIGNED, "edits": 0, "pages": 30}])
        self.assertTrue(report["matches"][-1]["terms"]["Lipski"]["on_repeated_line"])

    def test_exact_lines_stay_above_loose_ones(self):
        """Q2004: a repeated exact line gives way only to other exact hits."""
        for n in range(12):
            self.write(f"s{n:02}.txt", f"ojciec Andrzej Lipski gospodarz z Woli\nakt {n}" + ("\nAnna Libska służąca" if n == 3 else ""))
        for n in range(60):
            self.write(f"z{n:02}.txt", f"matka Anna Libska zona {n}")
        self.write("zz.txt", "Jan Lipski")
        for top in ("13", "50"):
            found = self.report("Lipski", args=("--top", top))["matches"]
            self.assertEqual([match["page"] for match in found[:13]], ["zz", *(f"s{n:02}" for n in range(12))])
            self.assertEqual({match["terms"]["Lipski"]["edits"] for match in found[:13]}, {0})
        found = self.report("Lipski", "Andrzej", args=("--min-terms", "2"))["matches"]
        self.assertEqual([match["page"] for match in found[:12]], [f"s{n:02}" for n in range(12)])

    def test_quiet_cases(self):
        """Q2004"""
        self.book(9, pages=9, other=())
        self.assertNotIn("The same line", self.terms("Lipski")[0])
        for n in range(1, 31):
            self.write(f"s_{n:02}.txt", f"Act {n} Andrzej Lipski syn {'abcdefghijklmnopqrstuvwxyzabcdefgh'[n]}")
        self.assertNotIn("The same line", self.terms("Lipski")[0])
        for name in ("Lipski", "Andrzej Lipski", "Müller", "Кулеша"):
            for n in range(1, 31):
                self.write(f"s_{n:02}.txt", f"{n}\n{name}\nrolnik")
            out = self.terms(name)[0]  # A table with one cell per line holds the same name on many pages.
            self.assertNotIn("The same line", out)
            self.assertIn(f".txt\t'{name}'", out)


if __name__ == "__main__":
    unittest.main()
