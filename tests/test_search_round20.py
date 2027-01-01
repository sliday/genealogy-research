"""Check the note on hidden names and the list of surnames alone in htr_search.py --people. Fictional data only."""
from tests.test_search_round17 import People


class TestHiddenNames(People):
    def alone(self, *args):
        """Return the pages and lines of the surnames alone. The plain text shows the same lines."""
        report, out = self.report(*args), self.search(*args)[1]
        found = [(entry["surname"], entry["pages_matched"], [(match["page"], match["line"]) for match in entry["matches"]]) for entry in report["surname_only"]]
        for _, _, matches in found:
            for _, line in matches:
                self.assertIn(repr(line), out)
        self.assertEqual(bool(found), "Surname alone" in out)
        return found

    def living(self, name):
        return {"preferred_label": name, "living_status": "living"}

    def test_the_note_says_that_a_first_name_can_remain(self):
        """Q1943"""
        self.people("Jose Silva", self.living("Marta Silva"))
        self.write("p.txt", "Marta, filha de Jose Silva\n")
        out = self.search()[1]
        self.assertIn("'Marta, filha de Jose Silva'", out)
        self.assertIn("[name withheld] stands for their full names. A first name alone can remain, so check the lines before you share them.", out)
        self.people("Jose Silva", "Marta Silva", {"preferred_label": "Rui Silva", "candidate_status": "merged into P-0001"})
        self.assertNotIn("first name alone", self.search()[1])

    def test_a_readable_surname_goes_before_a_hidden_one(self):
        """Q1944, in part: the hidden name of a living person is no lead while the page holds the surname of somebody else."""
        self.people("Rui Castro", self.living("Pilar Castro"))
        self.write("p1.txt", "Pilar Castro, solteira\nfilha de Manuel Castro\n")
        self.write("p2.txt", "Pilar Castro e Manuel Castro\n")
        self.write("p3.txt", "Manuel Castro\n")
        self.assertEqual(self.alone(), [("Castro", 3, [("p1", "filha de Manuel Castro"), ("p2", "[name withheld] e Manuel Castro"), ("p3", "Manuel Castro")])])
        self.assertNotIn("more line", self.search()[1])

    def test_a_line_under_the_full_name_is_not_listed_again(self):
        """Q1945"""
        self.people("Rui Castro", self.living("Vasco Prata"))
        self.write("p1.txt", "Rui Castro, filho de Manuel Castro\n")
        self.assertEqual(self.alone(), [])
        self.assertEqual(self.report()["people"][0]["pages_matched"], 1)
        self.write("p2.txt", "Rui Castro, filho de Manuel Castro\nTestemunha Ana Castro\n")
        self.write("p3.txt", "Manuel Castro\n")
        self.write("p4.txt", "Rui\nCastro, filho de Manuel Castro\n")
        self.assertEqual(self.alone(), [("Castro", 2, [("p2", "Testemunha Ana Castro"), ("p3", "Manuel Castro")])])

    def test_a_line_under_another_or_a_doubtful_name_stays(self):
        """Q1945: the line of another family, and a line in which the full name is a guess, are still a lead."""
        self.people("Rui Castro", "Ana Lis")
        for text in ("Ana Lis, filha de Manuel Castro", "Rui e Ana Castro, filhos de Manuel Castro", "Ruy Kastro, filho de Manuel Castro"):
            with self.subTest(text=text):
                self.write("p.txt", text + "\n")
                self.assertEqual([entry[1:] for entry in self.alone() if entry[0] == "Castro"], [(1, [("p", text)])])

    def test_a_line_with_a_living_person_does_not_take_the_place(self):
        """Q1945: a part of an unusual name could remain in the other line, which the report did not show before."""
        self.people("Rui Castro", self.living("Vasco Prata"))
        first = "Rui Castro, filho de Manuel Castro"
        self.write("p.txt", first + "\nVasco Prata e Ana Castro\n")
        self.assertEqual(self.alone(), [("Castro", 1, [("p", first)])])
        self.assertNotIn("Prata", self.search()[1])
        self.people("Marcin Wilk", self.living("Zofia Wrona z Wilk"))
        for text, word in (("/Wrona z/ Wilk, Zofia.", "Wrona"), ("Z. Wrona z Wilk", "Wrona"), ("Wilk: Zofia", "Zofia")):
            with self.subTest(text=text):
                self.write("p.txt", "Marcin Wilk, syn Jana Wilka\n" + text + "\n")
                self.assertNotIn(word, self.search()[1] + self.search("--json")[1])
        # The given name of a living person of another family is no such part.
        self.people("Rui Castro", self.living("Ana Prata"))
        self.write("p.txt", first + "\nTestemunha Ana Castro\n")
        self.assertEqual(self.alone(), [("Castro", 1, [("p", "Testemunha Ana Castro")])])

    def test_a_hidden_row_keeps_the_page(self):
        """Q1944 and Q1945: in a list, the row of a dead namesake below a living person is hidden too, so the page must not drop out."""
        self.people("Rui Castro", self.living("Pilar Castro"))
        for text in ("Pilar Castro\nManuel Castro\n", "Rui Castro, lavrador\nPilar Castro\nManuel Castro\n"):
            with self.subTest(text=text):
                self.write("p.txt", text)
                self.assertEqual([entry[:2] for entry in self.alone()], [("Castro", 1)])

    def first(self, text, living, dead="Rui Sequeira"):
        """Return the best line of one page for one or more dead and living people."""
        names = lambda value: value if isinstance(value, tuple) else (value,)
        self.people(*names(dead), *map(self.living, names(living)))
        self.write("p.txt", text + "\n")
        report = self.report()
        lines = [match["line"] for entry in report["people"] + report["surname_only"] for match in entry["matches"]]
        return lines[0]

    def check(self, living, dead, *rows):
        for text, shown in rows:
            with self.subTest(text=text):
                self.assertEqual(self.first(text, living, dead), shown or text)

    def test_an_added_surname_before_a_small_word(self):
        """Q1942"""
        self.check("Pilar Castro", "Rui Castro",
                   ("Pilar Lopes dos Castro, Rui Castro", "[name withheld], Rui Castro"), ("PILAR LOPES DOS CASTRO, RUI CASTRO", "[name withheld], RUI CASTRO"),
                   ("Pilar Lopes de la Castro, Rui Castro", "[name withheld], Rui Castro"),
                   ("Pilar Lopes, Rui Castro", None), ("Pilar Lopes e Rui dos Castro", None), ("Pilar com Rui dos Castro", None),
                   ("Pilar Lima\nRui dos Castro", "Rui dos Castro"))
        self.check("Pilar Castro", "Pilar Castro Tavares", ("Pilar Lopes dos Castro Tavares; Pilar Castro Tavares", None))
        # The next line names another person with the same surname.
        self.check("Pilar Lima de la Castro", "Rui Castro y Tavares", ("Pilar Lopes dos Lima de la Castro\nCastro y Tavares, Rui", "Castro y Tavares, Rui"))

    def test_initials_of_a_living_person(self):
        """Q1939"""
        self.check("Bento Noronha e Sequeira", "Rui Sequeira",
                   ("B. Noronha e Sequeira e Rui Sequeira", "[name withheld] e Rui Sequeira"), ("B. N. Sequeira, Rui Sequeira", "[name withheld], Rui Sequeira"),
                   ("Sequeira, B. Rui Sequeira", "[name withheld] Rui Sequeira"), ("B. NORONHA E SEQUEIRA; Rui Sequeira", "[name withheld]; Rui Sequeira"),
                   ("Noronha e Sequeira, B. N.; Rui Sequeira", "[name withheld]; Rui Sequeira"), ("B. Noronha e\nSequeira, solteiro", "[name withheld], solteiro"),
                   ("B. Sequeira, solteiro", "[name withheld], solteiro"),
                   ("R. Sequeira e Rui Sequeira", None), ("M. Sequeira e Rui Sequeira", None), ("Sequeira, M. e Rui Sequeira", None),
                   ("Rui Sequeira, B. Costa", None), ("Ana Sequeira, B. Costa", None), ("Sequeira, B. Costa", None), ("casa B. Rui Sequeira", None))
        self.check("Klaas van Bosch", "Klaas van den Molen Bosch", ("van den Molen Bosch, K.", None))
        # The initial fits the searched person too, but a further surname tells the living one.
        self.check("Bento Noronha e Sequeira", "Bruno Sequeira", ("B. Sequeira", None), ("B. Noronha e Sequeira", "[name withheld]"))
        self.check("Lucia Noronha e Sequeira", "Rui Sequeira e Costa", ("de Noronha e Sequeira, L. e da Sequeira e Costa, Rui", "[name withheld] e da Sequeira e Costa, Rui"))
        self.check("Ana Costa Sequeira", "Ana Sequeira", ("A. Costa Sequeira e Sequeira, A.", "[name withheld] e Sequeira, A."))

    def test_short_first_names_of_living_people(self):
        """Q1940"""
        self.check(("Francisco Prata", "Maria Prata", "Antonio Prata"), "Rui Prata",
                   *((f"{name} Prata, Rui Prata", "[name withheld], Rui Prata") for name in (
                       "Fran.co", "Fr.co", "Fco.", "M.a", "Ma.", "Mª", "Ant.o", "Antº", "Ant.", "ANT.O", "An.to")),
                   *((f"{name} Prata, Rui Prata", None) for name in ("Fr.", "Dr.", "Man.el", "R.", "Luis.", "N.o")),
                   ("Prata, Ant.o; Rui Prata", "[name withheld]; Rui Prata"), ("M.a Rosa da Prata; Rui Prata", "[name withheld]; Rui Prata"))
        self.check("Antonio Prata", "Antonio Prata", ("Ant.o Prata", None), ("Prata, Ant.o", None))
        self.check("Maria Prata", "Manuel Prata", ("Man.el Prata", None), ("M.a Prata", "[name withheld]"))

    def test_names_split_by_form_labels(self):
        """Q1941"""
        hidden = "[name withheld]"
        self.check("Bento Sequeira", "Rui Sequeira",
                   ("Apelido: Sequeira Nome: Bento Pai: Rui Sequeira", f"Apelido: {hidden} Nome: {hidden} Pai: Rui Sequeira"),
                   ("Surname: Sequeira, Given name: Bento, Father: Rui Sequeira", f"Surname: {hidden}, Given name: {hidden}, Father: Rui Sequeira"),
                   ("Surname: Sequeira Given name: Bento Father: Rui Sequeira", f"Surname: {hidden} Given name: {hidden} Father: Rui Sequeira"),
                   ("Imię: Bento Nazwisko: Sequeira; ojciec Rui Sequeira", f"Imię: {hidden} Nazwisko: {hidden}; ojciec Rui Sequeira"),
                   ("Vorname: B. Nachname: SEQUEIRA; Rui Sequeira", f"Vorname: {hidden} Nachname: {hidden}; Rui Sequeira"),
                   ("Apelido:\nSequeira\nNome:\nBento", hidden),
                   ("Bento: Rui Sequeira", None), ("Apelido: Sequeira Nome: Rui Padrinho: Bento", None), ("Nome: Bento Pai: Rui Sequeira", None),
                   ("Apelido: Costa Nome: Bento Apelido: Sequeira Nome: Rui", None), ("Apelido: Sequeira Local: Bento", None),
                   ("Nome: Bento Apelido: Sequeira e Sequeira, Rui", f"Nome: {hidden} Apelido: {hidden} e Sequeira, Rui"))
        self.check("Bento Sequeira", "Bento Sequeira", ("Apelido: Sequeira Nome: Bento", None))

    def test_two_short_forms_do_not_join_over_a_line_end(self):
        """Q1946, review fault 1"""
        for first in ("Apelido: Lis Nome: H.", "Ana Lis, filha de H."):
            with self.subTest(first=first):
                self.people("Helena Lis", self.living("Lucia Lis"))
                self.write("p.txt", first + "\nL. Lis\n")
                self.assertEqual([entry[2] for entry in self.alone()], [[("p", first)]])
                self.assertNotIn("L. Lis", self.search()[1])
        self.people("Helena Lis", self.living("Vasco Lima"))
        for text, short in (("H. L. Lis", True), ("H.\nLis", True), ("H.\nL. Lis", False)):
            with self.subTest(text=text):
                self.write("p.txt", text + "\n")
                self.assertEqual("possible_short_form" in self.report()["surname_only"][0]["matches"][0], short)

    def test_no_initial_after_a_surname(self):
        """Q1939, review fault 6"""
        self.check("Antonio Prata", "Peter Prata",
                   ("A. Prata e P. Prata", "[name withheld] e P. Prata"), ("A. Prata e P. Lima e Prata", "[name withheld] e P. Lima e Prata"),
                   ("Nome: A. Apelido: Prata e P. Prata", "Nome: [name withheld] Apelido: [name withheld] e P. Prata"),
                   ("A. P. Prata e P. Prata", "[name withheld] e P. Prata"))

    def test_a_longer_short_name_of_a_searched_person_stays(self):
        """Q1939 to Q1941"""
        self.check("Vasco Prata e Lima", "Vasco Prata e Barreto e Noronha", ("Vas. Lopes Prata e Barreto e Noronha", None), ("Vas. Prata e Barreto e Noronha", None),
                   ("Nome: Vasco Apelido: Prata e Barreto e Noronha", None), ("Nome: Vasco Apelido: Prata e Lima; Ana Noronha", "Nome: [name withheld] Apelido: [name withheld]; Ana Noronha"))

    def test_a_dutch_name_that_goes_on(self):
        """Q1939 to Q1941"""
        self.check("Hendrik Berg", "Hendrik Berg en Bakker", ("H.k Berg en Bakker", None), ("H.k Berg en Visser; Jan Bakker", "[name withheld] en Visser; Jan Bakker"), ("H.k Berg; Bakker", "[name withheld]; Bakker"),
                   ("Hendrik Lopes dos Berg en Bakker", None), ("Voornaam: Hendrik. Achternaam: Berg en Bakker", None))
        self.check("Willem de Bosch y Dijk", "Willem van der Bakker van den Dijk", ("Wil.m VAN DER BAKKER VAN DEN DIJK", None), ("Wil.m Visser Dijk", None))
        self.check("Hendrik Berg", "Willem Berg en Bakker", ("H.k Berg en Bakker", "[name withheld] en Bakker"))

    def test_a_line_that_can_name_a_living_person_is_not_put_first(self):
        """Q1946: the short form fits the living person as well, or looks like a title."""
        self.people("Lucia Costa", self.living("Luciana Costa"))
        self.write("p.txt", "Manuel Costa\nLuc. Costa\n")
        self.assertEqual(self.alone()[0][2], [("p", "Manuel Costa")])
        self.people("Willem Bakker", self.living("Klaas Bakker"))
        self.write("p.txt", "Kl. N. Bakker\nKs. N. Bakker\n")
        self.assertNotIn("Ks.", self.search()[1])

    def test_the_first_name_in_full_goes_before_a_short_one(self):
        """Q1946"""
        self.people("Duarte Costa", self.living("Vasco Lima"))
        for first, best in (("Nome: Duarte, Apelido: Costa", 0), ("Duarte Lopes dos Costa", 0), ("Manuel Costa", 1)):
            with self.subTest(first=first):
                lines = first, "Dua. Costa"
                self.write("p.txt", "\n".join(lines) + "\n")
                self.assertEqual(self.alone()[0][2], [("p", lines[best])])

    def test_a_living_name_inside_a_longer_one_of_a_searched_person(self):
        """Q1942"""
        self.check("Rui Lima", "Rui Lima do Prata", ("Rui Lopes dos Lima do Prata", None), ("Rui Lopes dos Lima e Ana Prata", "[name withheld] e Ana Prata"))

    def test_an_added_surname_keeps_to_its_line(self):
        """Q1942, review fault 7"""
        self.check("Klaas Lis", "Maria Lis", ("Maria Lis\nKlaas Lopes dos Lis", "Maria Lis"), ("Maria Lis, Klaas Lopes dos Lis", "Maria Lis, [name withheld]"),
                   ("Klaas Lopes dos Lis\nLis, Maria", "Lis, Maria"))
        self.check("Klaas Lis Tavares", "Rui Tavares", ("Klaas Lopes dos Lis Tavares, Rui Tavares", "[name withheld], Rui Tavares"),
                   ("Klaas Lopes dos Lis\nTavares, Rui", "Tavares, Rui"))

    def test_an_added_surname_behind_a_short_first_name(self):
        """Q1942 and Q1939, review fault 2"""
        self.check("Pilar Castro", "Rui Castro",
                   *((f"{name}, Rui Castro", "[name withheld], Rui Castro") for name in ("P. Lopes dos Castro", "P. Lopes Castro", "P. LOPES DOS CASTRO")),
                   ("P. Lopes, Rui Castro", None), ("P. Lopes Rui Castro", None), ("P. Lopes e Rui Castro", None), ("M. Lopes Castro, Rui Castro", None),
                   ("P. Lopes M. Castro, Rui Castro", None))
        self.check("Pilar Castro", "Pedro Castro", ("P. Lopes Castro", None))

    def test_the_next_row_does_not_keep_a_short_name(self):
        """Q1939, review fault 3"""
        self.check("Lucia Wrona de Berg", "Helena Berg", ("L. Wrona de Berg\nHelena Berg", "[name withheld] | Helena Berg"),
                   ("L. Wrona de Berg,\nHelena Berg", "[name withheld], | Helena Berg"), ("L. Lima e Helena Berg", None), ("L. Lima e Helena\nBerg", "L. Lima e Helena | Berg"))

    def test_a_short_name_does_not_take_the_surname_above(self):
        """Q1939"""
        self.check("Marcin Wrona", "Pawel Lis Wrona", ("Lis Wrona, Pawel Lis Wrona\nMar. Lima", "Lis Wrona, Pawel Lis Wrona"))
        self.check("Marcin Wrona", "Pawel Wrona", ("Pas. Wrona\nMar. Lima", "Pas. Wrona"), ("Wrona, Mar.", "[name withheld]"))

    def test_a_short_form_before_a_full_name_with_a_small_word(self):
        """Q1939"""
        self.check("Ewa Mazur e Wilk", "Marcin de Mazur", ("E. Marcin de Mazur", None), ("E.\nMarcin de Mazur", "Marcin de Mazur"), ("E. de Mazur, Marcin de Mazur", "[name withheld], Marcin de Mazur"))

    def test_a_short_name_over_a_line_end(self):
        """Q1939: the parts join only if one person bears each word and initial."""
        self.check("Antonio José Prata", "Rui Prata",
                   *((f"{name}, Rui Prata", "[name withheld], Rui Prata") for name in ("Ant.o\nJosé Prata", "A.\nJ. Prata", "A. José Prata")),
                   *((f"A.\n{name}, Rui Prata", f"{name}, Rui Prata") for name in ("Manuel Prata", "M. Prata")))
        self.check("Bento Noronha Prata", "Rui Prata",
                   ("B.\nN. Prata, Rui Prata", "[name withheld], Rui Prata"), ("B.\nB. Prata, Rui Prata", "[name withheld], Rui Prata"),
                   ("Noronha Prata\nB., filho de Rui Prata", "[name withheld], filho de Rui Prata"),
                   ("Lima Prata\nB., filho de Rui Prata", "B., filho de Rui Prata"), ("Noronha Prata\nB. Lima, filho de Rui Prata", "B. Lima, filho de Rui Prata"))

    def test_a_searched_name_with_and_keeps_its_surname(self):
        """Q1939"""
        self.check("Marcin Kowalski", "Piotr Wilk e Kowalski", ("PIOTR WILK E KOWALSKI, M.n\nKowalski.", "PIOTR WILK E KOWALSKI, [name withheld]"),
                   ("Piotr e M. Kowalski", "Piotr e [name withheld]"), ("Kowalski, M.; Piotr Wilk e Kowalski", "[name withheld]; Piotr Wilk e Kowalski"))

    def test_a_line_with_a_part_of_a_living_name_is_not_put_first(self):
        """Q1944 and Q1946: names that a line end or a dash parts."""
        self.people("Piotr Lis i Mazur", self.living("Jan Mazur"))
        self.write("p.txt", "Testemunha Jan\nMazur, lavrador\nfilha de Jan -\nMazur e Piotr Lis\n")
        self.assertNotIn("Jan", self.search()[1])
        self.people("Jan de Lis e Wrona", self.living("Tomasz Zaremba i Mazur"))
        for text, line in (("Wrona:\nPascoal\nZaremba i\nMazur;\nTomasz, J. N. Wrona.", "Wrona:"), ("Wrona:\nPascoal\nTomasz, J. N. Wrona.", "Tomasz, J. N. Wrona.")):
            with self.subTest(text=text):
                self.write("p.txt", text + "\n")
                self.assertEqual(self.alone()[0][2], [("p", line)])
        self.check("Pablo Noronha y Fontes", "Pablo Brandão Kosta", ("N. Brandão; P.o Noronha y\nFontes.", "N. Brandão; [name withheld]"))
        self.check("Klaas Molen", "Grietje Molen", ("Grietje Molen, Grietje Molen\nK.\nLima", "Grietje Molen, Grietje Molen"))

    def test_a_longer_searched_name_below_a_living_person(self):
        """Q1942"""
        self.check("Maria Berg", "Antonio Berg e Kowalski", ("Berg, Maria\nA. Lopes dos Berg e Kowalski", "A. Lopes dos Berg e Kowalski"),
                   ("Berg, Maria\nAntonio Lopes dos Berg e Kowalski", "Antonio Lopes dos Berg e Kowalski"),
                   ("Maria A. Lopes dos Berg e Kowalski", "[name withheld] e Kowalski"), ("Berg, Maria\nM. Lopes dos Berg e Kowalski", "[name withheld] e Kowalski"))

    def test_more_labels(self):
        """Q1941, review fault 4"""
        hidden = "[name withheld]"
        self.check("Mary Hart", "John Hart",
                   ("Name: Mary Surname: Hart Father: John Hart", f"Name: {hidden} Surname: {hidden} Father: John Hart"),
                   ("Name: Hart Vorname: Mary Vater: John Hart", f"Name: {hidden} Vorname: {hidden} Vater: John Hart"),
                   *((f"{given}: Mary {surname}: Hart; John Hart", f"{given}: {hidden} {surname}: {hidden}; John Hart") for given, surname in (
                       ("Forename", "Surname"), ("Forenames", "Surname"), ("Förnamn", "Efternamn"), ("Fornavn", "Etternavn"), ("Fornavn", "Efternavn"))),
                   ("Name: John Surname: Hart Mother: Mary", None), ("Name: John Hart Name: Mary", None))

    def test_short_first_names_of_two_letters(self):
        """Q1940, review fault 5"""
        self.check("Иван Петров", "Пётр Петров", ("Ив. Петров, Пётр Петров", "[name withheld], Пётр Петров"), ("Ил. Петров, Пётр Петров", None))
        self.check(("Thomas Hart", "Stefan Hart", "Francis Hart", "Pedro Hart", "Norbert Hart"), "John Hart", ("Th. Hart, John Hart", "[name withheld], John Hart"),
                   *((f"{title} Hart, John Hart", None) for title in ("St.", "Fr.", "Pe.", "No.", "Dr.", "To.")))
        self.check("Theodor Hart", "Thomas Hart", ("Th. Hart", None))

    def test_a_short_first_name_of_a_searched_person_comes_first(self):
        """Q1946"""
        self.people("Antonio Prata", self.living("Vasco Lima"))
        for number, text in enumerate(("Manuel Prata", "Manuel Prata, lavrador", "Manuel Prata, moleiro", "Rosa Prata", "Luis Prata", "M. Prata", "Ant.o Prata, filho de Rui", "Prata, A."), 1):
            self.write(f"p00{number}.txt", text + "\n")
        matches = self.report()["surname_only"][0]["matches"]
        self.assertEqual([match["page"] for match in matches], [f"p00{n}" for n in (7, 8, 1, 2, 3, 4, 5, 6)])
        self.assertEqual([match.get("possible_short_form") for match in matches], [True, True] + [None] * 6)
        self.assertNotIn("words_between", matches[0])
        out = self.search()[1]
        self.assertIn("p007.txt [possible short form of the first name] 'Ant.o Prata, filho de Rui'\n", out)
        self.assertEqual(out.count("possible short form"), 2)

    def test_a_title_with_raised_letters_is_no_first_name(self):
        """Q1946"""
        self.people("Sara Prata", "Pedro Lima", self.living("Vasco Lopes"))
        self.write("p001.txt", "Sr.a Prata\nP.e Lima\n")
        self.write("p002.txt", "S.a Prata\nP.o Lima\n")
        out = self.search()[1]
        self.assertNotIn("possible short form of the first name] 'Sr.a", out)
        self.assertNotIn("possible short form of the first name] 'P.e", out)
        self.assertIn("possible short form of the first name] 'S.a Prata'", out)
        self.assertIn("possible short form of the first name] 'P.o Lima'", out)

    def test_a_short_form_brings_in_no_line_with_a_living_person(self):
        """Q1946: the report did not show this line before."""
        self.people("Antonio Prata", self.living("Vasco Lima e Prata"))
        self.write("p.txt", "Manuel Prata\nAnt.o Prata e Vasco Maria Lima e Prata\n")
        match = self.report()["surname_only"][0]["matches"][0]
        self.assertEqual((match["line"], "possible_short_form" in match), ("Manuel Prata", False))

    def test_many_short_names_are_read_fast(self):
        """Q1939, Q1940 and Q1941: long lines of initials, of labels and of surnames."""
        import time
        self.people("Rui Sequeira", self.living("Bento Noronha e Sequeira"))
        for unit in ("B. ", "B. N. Sequeira ", "Sequeira, ", "Nome: ", "Apelido: Sequeira Nome: Bento ", "a.b", "Noronha e ", "B" * 9 + "."):
            with self.subTest(unit=unit):
                self.write("p.txt", "Rui Sequeira\n" + unit * 8000 + "\n")
                start = time.process_time()
                self.report()
                self.assertLess(time.process_time() - start, 15)
