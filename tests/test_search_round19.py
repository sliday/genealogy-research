"""Check that htr_search.py hides whole Portuguese, Spanish, Catalan and Polish names of living people. Fictional data only."""
import json
import time

from scripts import htr_search as htr
from tests.test_search_round17 import People


class TestJoinedSurnames(People):
    def lines(self, text, *living, dead=("Jan Nowak",)):
        """Return the different lines of the JSON report, best first. The plain text shows the same lines."""
        self.people(*dead, *({"preferred_label": label, "living_status": "living"} if isinstance(label, str) else label for label in living))
        self.write("p.txt", text + "\n")
        report, out = self.report(), self.search()[1]
        lines = [match["line"] for entry in report["people"] + report["surname_only"] for match in entry["matches"]]
        for line in lines:
            self.assertIn(repr(line), out)
        return list(dict.fromkeys(lines))

    def forms(self, given, surname):
        """Return the ways to write one name."""
        return (f"{given} {surname}", f"{surname}, {given}", f"{surname} {given}", f"{given} /{surname}/", f"/{surname}/ {given}", f"/{surname}/, {given}",
                f"{given} / {surname} /", f"/ {surname} /, {given}", f"{given}/{surname}/", f"{given} {surname}".upper(), f"{surname}, {given}".upper(), f"{surname.upper()}, {given}", f"{given} {surname.upper()}",
                f"{surname[0].upper()}{surname[1:]}, {given}")

    def test_a_whole_registered_name_goes(self):
        """Q1753. The search left "e Silva" of Inês de Sousa e Silva."""
        for given, surname in (("Inês", "de Sousa e Silva"), ("Inês", "de Sousa e Silva da Costa Prata"), ("Rui", "da Costa e Silva"), ("Rui", "dos Santos"),
                               ("Inês Maria", "de Sousa e Silva"), ("Ana", "Sousa e Silva"), ("María", "García y López"), ("María", "de la Cruz y Vega"),
                               ("Josep", "Puig i Cadafalch"), ("Jan", "Kos i Lis"), ("Maria da Conceição", "Sousa e Silva"), ("Inês", "von der Heide"), ("Otto", "von und zu Stein"), ("Rui", "d'Ávila e Silva"), ("Rui", "de Sousa e Melo e Castro"), ("Rui", "da Costa e Silva-Prata"),
                               ("Ana Rosa", "Puig e Santos Cadafalch y Almeida"), ("Rui Vasco Duarte", "Melo e Almeida y de Lis")):
            for name in self.forms(given, surname):
                for text, shown in ((f"Jan Nowak; {name}", "Jan Nowak; [name withheld]"), (f"{name}; Jan Nowak", "[name withheld]; Jan Nowak"),
                                    (f"{name} e Jan Nowak", "[name withheld] e Jan Nowak"), (f"Jan Nowak e {name}", "Jan Nowak e [name withheld]")):
                    with self.subTest(text=text):
                        self.assertEqual(self.lines(text, f"{given} {surname}"), [shown])

    def test_the_register_can_write_the_name_in_another_way(self):
        """Q1753. The order in the register, a variant and slashes do not matter."""
        for label in ("de Sousa e Silva, Inês", "Inês /de Sousa e Silva/", {"preferred_label": "Inês Sousa", "names_as_written": "Inês Prata; Inês de Sousa e Silva", "living_status": "living"},
                      {"preferred_label": "Inês Sousa", "normalized_name_variants": "Inês Prata|Inês de Sousa e Silva", "living_status": "living"}):
            for name in ("Inês de Sousa e Silva", "de Sousa e Silva, Inês", "Inês /de Sousa e Silva/"):
                with self.subTest(label=label, name=name):
                    self.assertEqual(self.lines(f"Jan Nowak e {name}", label), ["Jan Nowak e [name withheld]"])

    def test_misread_letters_and_line_ends(self):
        for name in ("Ines de Souza e Sylva", "Ines de Sousa e Silwa", "Inês de Sousa c Silva", "Inês de Sousa & Silva", "Inês de Sousa e Sil-\nva", "Inês de Sousa e\nSilva", "Inês de\nSousa e Silva", "Inês de Sousa\ne Silva"):
            with self.subTest(name=name):
                whole = " | ".join(self.lines(f"Jan Nowak; {name}; Jan Nowak", "Inês de Sousa e Silva"))
                for word in ("In", "Sou", "Sil", "Syl", " de", " e "):
                    self.assertNotIn(word, whole)

    def test_a_long_surname_between_slashes(self):
        surname = "de la Cruz y de la Vega i de la Prata e de la Costa dos Santos"
        for name in self.forms("Inês", surname):
            with self.subTest(name=name):
                self.assertEqual(self.lines(f"Jan Nowak; {name}; Jan Nowak", f"Inês {surname}"), ["Jan Nowak; [name withheld]; Jan Nowak"])
        # Many given names do not make a surname.
        name = "Tekla Zofia Anna Maria Helena Jan Pilar Iga Marta Piotr Karol Leokadia Zyta Wrona"
        self.assertEqual(self.lines(f"Jan Nowak, Iga/{name} /", name), ["Jan Nowak, Iga/[name withheld] /"])

    def test_a_sign_behind_the_last_slash(self):
        """Q1753. "João/López/." and "João/López/)" showed the name, because the last slash seemed to open the next surname."""
        for name, living in (("João/López/", "João López"), ("JOÃO/LÓPEZ/", "João López"), ("João/de López/", "João de López"), ("João/López Kos/", "João López Kos"),
                             ("João Rui/López/", "João Rui López"), ("João/Sousa e Silva/", "João Sousa e Silva"),
                             ("João / López /", "João López"), ("João/ de López Kos /", "João de López Kos")):
            for sign in (".", "...", "…", "?", "!", ")", "]", '"', "»", "-", "*", "†", ".)", "(2)", "1", "=", "[sic]", " .", ""):
                for text in (f"Jan Nowak; {name}{sign}", f"{name}{sign} Jan Nowak", f"{name}{sign}; Jan Nowak"):
                    with self.subTest(text=text):
                        line, = self.lines(text, living)
                        self.assertIn("Jan Nowak", line)
                        self.assertNotRegex(line, "(?i)jo[aã]o|l[oó]pez|kos|sousa|silva")
        for text, shown in (("João/López/Jan Nowak", "[name withheld]Jan Nowak"), ("João/López/Jan/Nowak/", "[name withheld]Jan/Nowak/")):
            with self.subTest(text=text):
                self.assertEqual(self.lines(text, "João López"), [shown])

    def test_one_slash_between_given_name_and_surname(self):
        """Q1753. "João/López, Jan Nowak" showed the name, because the slash has no second one."""
        for name, living in (("João/López", "João López"), ("João/de López", "João de López"), ("João/López Kos", "João López Kos"), ("JOÃO/LÓPEZ", "João López")):
            for behind in (", ", "; ", ": ", ",", ";. ", ",. ", " | "):
                with self.subTest(name=name, behind=behind):
                    self.assertEqual(self.lines(f"{name}{behind}Jan Nowak", living), [f"[name withheld]{behind}Jan Nowak"])
        for text, living in (("Jan/Johann; Hans Nowak; Jan Nowak", "Hans Johann"), ("Jan Nowak/López, João", "Rui López"), ("Jan Nowak/Prata, Rui", "Jan Prata"),
                             ("Jan Nowak, João/Ewa, Rui", "João Rui López"), ("Jan/Nowak; Rui", "Rui Nowak")):
            with self.subTest(text=text):
                self.assertEqual(self.lines(text, living), [text])

    def test_a_slash_between_names_or_in_a_date_stays(self):
        """Q1753. A slash can also stand between two people, two forms of a name or the parts of a date."""
        for text, living in (("Jan Nowak 12/Luty/1890", "Jan Luty"), ("Jan/Johann/Hans Nowak; Jan Nowak", "Hans Johann"), ("Ewa/Rui/. Jan Nowak", "Rui Ewa Prata"),
                             ("Rui/Jan Nowak/Ewa", "Rui Ewa"), ("Jan/Nowak/. Rui Prata", "Rui Costa"), ("Jan/Nowak/) Rui", "Rui Nowak")):
            with self.subTest(text=text):
                self.assertEqual(self.lines(text, living), [text])

    def test_a_capital_e_is_no_given_name(self):
        """Q1753. The "E" in "Lima E Ortega Dos Santos" was read as a given name, so the whole line showed."""
        for text, living, dead, shown in (
                ("Lima E Ortega Dos Santos, Pablo e Marta Dos Santos", "Pablo Lima e Ortega dos Santos", "Marta dos Santos", "[name withheld] e Marta Dos Santos"),
                ("Lima Y Ortega De La Cruz, Pablo y Marta De La Cruz", "Pablo Lima y Ortega de la Cruz", "Marta de la Cruz", "[name withheld] y Marta De La Cruz"),
                ("Marta E Pablo Dos Santos", "Pablo dos Santos", "Marta Lima", None), ("Marta Lima E Dos Santos, Pablo", "Pablo dos Santos", "Marta Lima", "Marta Lima E [name withheld]")):
            with self.subTest(text=text):
                self.assertEqual(self.lines(text, living, dead=(dead,)), [shown] if shown else [])

    def test_the_own_name_of_a_dead_person_stays_whole(self):
        """Q1753. "COSTA E SILVA, Ana" lost a part of the name of the dead Ana Costa e Silva, because Ana Silva lives."""
        for text, living, dead, shown in (
                ("COSTA E SILVA, Ana", "Ana Silva", "Ana Costa e Silva", None), ("GARCÍA Y LÓPEZ, José", "José López", "José García y López", None),
                ("GARCÍA Y LÓPEZ José", "José López", "José García y López", None), ("SILVA, Ana; COSTA E SILVA, Ana", "Ana Silva", "Ana Costa e Silva", "[name withheld]; COSTA E SILVA, Ana"),
                ("PRATA E SILVA, Ana; Ana Costa e Silva", "Ana Silva", "Ana Costa e Silva", "PRATA E [name withheld]; Ana Costa e Silva"),
                ("COSTA E SILVA, Rui; Ana Costa e Silva", "Rui Costa e Silva", "Ana Costa e Silva", "[name withheld]; Ana Costa e Silva")):
            with self.subTest(text=text):
                self.assertEqual(self.lines(text, living, dead=(dead,)), [shown or text])

    def test_a_part_of_the_surnames(self):
        for text, shown in (("Inês de Sousa e Costa", "[name withheld]"), ("Inês de Sousa e Silva", "[name withheld]"), ("de Sousa da Costa, Inês", "[name withheld]"), ("Inês da Costa", "[name withheld]")):
            with self.subTest(text=text):
                self.assertEqual(self.lines(text + "; Jan Nowak", "Inês de Sousa e Silva da Costa"), [shown + "; Jan Nowak"])

    def test_the_next_person_stays(self):
        """Q1753. An "e", "y" or "i" also stands between two people."""
        for text, living, dead, shown in (
                ("Inês de Sousa e Jan Nowak", "Inês de Sousa e Silva", "Jan Nowak", "[name withheld] e Jan Nowak"),
                ("Inês de Sousa e Nowak, Jan", "Inês de Sousa e Silva", "Jan Nowak", "[name withheld] e Nowak, Jan"),
                ("Inês de Sousa e Rui da Silva", "Inês de Sousa e Silva", "Rui da Silva", "[name withheld] e Rui da Silva"),
                ("Inês de Sousa e Silva e Rui da Costa", "Inês de Sousa e Silva da Costa", "Rui da Costa", "[name withheld] e Rui da Costa"),
                ("Rui da Costa e de Sousa e Silva, Inês", "Inês de Sousa e Silva", "Rui da Costa", "Rui da Costa e [name withheld]"),
                ("Kos Anna i Maria Nowak", "Anna Maria Kos", "Maria Nowak", "[name withheld] i Maria Nowak"),
                ("Jan Nowak i Kos Anna i Maria Nowak", "Anna Maria Kos i Lis", "Maria Nowak", "Jan Nowak i [name withheld] i Maria Nowak"),
                ("Inês de Sousa e Silva", "Inês de Sousa", "Silva Prata", None),
                ("Inês de Sousa, e Silva; Jan Nowak", "Inês de Sousa e Silva", "Jan Nowak", "[name withheld], e Silva; Jan Nowak"),
                ("filha de Inês Sousa e Jan Nowak", "Inês Sousa e Silva", "Jan Nowak", "filha de [name withheld] e Jan Nowak"),
                ("Jan Nowak e Sousa, Inês", "Inês Kos e Sousa", "Jan Nowak", "Jan Nowak e [name withheld]")):
            with self.subTest(text=text):
                self.assertEqual(self.lines(text, living, dead=(dead,)), [shown] if shown else [])

    def test_a_searched_person_of_the_same_name_stays(self):
        name = "Rui de Sousa e Silva"
        for living in (name, "Rui de Sousa e Silva da Costa", "Ana de Sousa e Silva"):
            with self.subTest(living=living):
                self.assertEqual(self.lines(name, living, dead=(name,)), [name])
        # Both people have one given name and the first surname, and the page holds the whole name of the dead one.
        for given, surname, living in (("Montserrat Diego", "Puig e Prata", "Diego Puig e Costa e Lis"), ("Rui", "de Sousa e Silva", "Rui de Sousa e Costa e Lis"),
                                       ("Rui Vasco", "Puig i Prata", "Vasco Puig i Costa y Lis")):
            for form in self.forms(given, surname):
                with self.subTest(form=form, living=living):
                    self.assertEqual(self.lines(form, living, dead=(f"{given} {surname}",)), [form])
        # The page holds the whole name of the living person, and only a part of it is the name of the dead one.
        self.assertEqual(self.lines(name, name, dead=("Rui de Sousa",)), ["[name withheld]"])

    def test_a_searched_person_with_the_surname_first_stays(self):
        """The search hid "KOS I LIS, Jan", also for a searched Jan Kos i Lis."""
        for given, surname in (("Jan", "Kos i Lis"), ("Inês", "de Sousa e Silva"), ("Rui", "da Silva"), ("Rui", "dos Santos")):
            for form in (f"{surname}, {given}".upper(), f"{surname.upper()}, {given}", f"{surname[0].upper()}{surname[1:]}, {given}"):
                with self.subTest(form=form):
                    self.assertEqual(self.lines(form, f"{given} {surname}", dead=(f"{given} {surname}",)), [form])
        self.assertEqual(self.lines("KOS I LIS, Jan", "Jan Kos i Lis", dead=("Jan Lis",)), ["[name withheld]"])

    def test_the_surname_of_another_person_in_capitals_stays(self):
        """In "RUI KOS I LIS, JAN NOWAK" the surname belongs to Rui."""
        for text, living in (("RUI KOS I LIS, JAN NOWAK", "Jan Lis"), ("RUI KOS I LIS, JAN NOWAK", "Jan Kos i Lis"), ("ANNA DE LIS, JAN NOWAK", "Jan de Lis"), ("Anna Da Silva, Jan Nowak", "Jan da Silva"),
                             ("ANNA KOS I LIS, JAN; Jan Nowak", "Jan Kos i Lis"), ("ANNA DE LIS, JAN; Jan Nowak", "Jan de Lis")):
            with self.subTest(text=text, living=living):
                self.assertEqual(self.lines(text, living), [text])

    def test_a_full_stop_ends_the_name(self):
        """The search hid "E Silva" of the next sentence."""
        for text, shown in (("Rui de Sousa. E Silva morreu.", "[name withheld] E Silva morreu."), ("Rui de Souza. E Silva morreu.", "[name withheld] E Silva morreu."),
                            ("Rui de Sousa! E Silva morreu.", "[name withheld] E Silva morreu."), ("(Rui de Sousa). E Silva morreu.", "[name withheld] E Silva morreu."),
                            ("Rui de Sousa e Silva. Da Costa morreu.", "[name withheld] Da Costa morreu."), ("Rui de Sousa e Silva. Costa morreu.", "[name withheld] Costa morreu."),
                            ("Rui de Sousa e Silva da Costa. E Lis morreu.", "[name withheld] E Lis morreu."), ("RUI DE SOUSA. E SILVA MORREU.", "[name withheld] E SILVA MORREU."),
                            ("Rui de Sousa e Silva da Costa.", "[name withheld]"), ("Rui de Sousa e S. morreu.", "[name withheld] e S. morreu.")):
            with self.subTest(text=text):
                self.assertEqual(self.lines(f"Jan Nowak; {text}", "Rui de Sousa e Silva da Costa e Lis"), [f"Jan Nowak; {shown}"])
        # A short form ends no name.
        self.assertEqual(self.lines("Jan Nowak; Rui Fr. e Silva", "Rui Fr e Silva"), ["Jan Nowak; [name withheld]"])

    def test_a_full_stop_before_a_surname_in_capitals(self):
        """In "Rosa. Da Silva, Rui" the first name belongs to the sentence before."""
        for text, living in (("Jan Nowak. Maria Rosa. Da Silva, Rui", "Rui da Silva"), ("MARIA KOS, ANNA. DE SOUSA E SILVA, RUI; Jan Nowak", "Rui de Sousa e Silva"), ("LIS, ANNA. KOS I LIS, JAN; Jan Nowak", "Jan Kos i Lis")):
            with self.subTest(text=text):
                self.assertEqual(self.lines(text, living), [text.partition(". " + living.split()[1].upper())[0] + ". [name withheld]; Jan Nowak" if text.endswith("Nowak") else "Jan Nowak. Maria Rosa. [name withheld]"])

    def test_the_next_name_holds_the_same_given_name(self):
        """In "DE SOUSA, MARIA. Vasco Maria Nowak" both names hold Maria."""
        for text, living, dead, shown in (("DE SOUSA, MARIA. Vasco Maria Nowak", "Maria de Sousa", "Vasco Maria Nowak", "[name withheld] Vasco Maria Nowak"),
                                          ("KOS I LIS, JAN MARIA, Maria Jan Nowak", "Jan Maria Kos i Lis", "Maria Jan Nowak", "[name withheld], Maria Jan Nowak")):
            with self.subTest(text=text):
                self.assertEqual(self.lines(text, living, dead=(dead,)), [shown])

    def test_a_text_behind_the_name_gives_no_surname(self):
        """The register name "Ana Sousa, recorded by Rui Costa e Silva" hid another Ana Silva."""
        for label in ("Ana Sousa, recorded by Rui Costa e Silva", "Ana Sousa, filha de Rui Costa e Silva", "Ana Sousa, Jr., son of Rui Costa e Silva"):
            for text, shown in (("Ana Silva", "Ana Silva"), ("Ana Costa", "Ana Costa"), ("Ana Sousa", "[name withheld]"), ("Ana Sousa e Silva", "[name withheld] e Silva")):
                with self.subTest(label=label, text=text):
                    self.assertEqual(self.lines(f"Jan Nowak; {text}", label), [f"Jan Nowak; {shown}"])
        for label in ("Ana Sousa wife of Rui Costa e Silva", "Ana Sousa (recorded by Rui Costa e Silva)"):
            with self.subTest(label=label):
                self.assertEqual(self.lines("Jan Nowak; Ana Costa", label), ["Jan Nowak; Ana Costa"])
        for label in ("Ana Sousa e Silva, recorded by Rui Costa", "de Sousa e Silva, Ana", "dr Ana Sousa e Silva", "Ana Kos z domu Sousa e Silva"):
            with self.subTest(label=label):
                self.assertEqual(self.lines("Jan Nowak; Ana Sousa e Silva", label), ["Jan Nowak; [name withheld]"])

    def test_one_joined_name_on_a_whole_page(self):
        self.people("Jan Nowak", {"preferred_label": "Inês de Sousa e Silva da Costa", "living_status": "living"})
        for name in ("Inês de Sousa e Silva da Costa ", "de Sousa e Silva da Costa, Inês ", "Inês /de Sousa e Silva da Costa/ ", "Inês de Sousa e e e e e e e e e "):
            with self.subTest(name=name):
                self.write("p.txt", name * 2000 + "; Jan Nowak\n")
                start = time.process_time()
                line = self.report()["people"][0]["matches"][0]["line"]
                self.assertLess(time.process_time() - start, 20)
                self.assertNotIn("Sousa", line)
                self.assertIn("; Jan Nowak", line)
        for name, dead in (("Vasco Puig ", "Vasco Puig i Prata"), ("Rui Vasco Puig i Prata ", "Rui Vasco Puig i Prata"), ("Vasco Puig i Costa y Lis ", "Vasco Puig i Costa y Lis")):
            with self.subTest(name=name, dead=dead):
                self.people(dead, {"preferred_label": "Vasco Puig i Costa y Lis", "living_status": "living"})
                self.write("p.txt", name * 5000)
                start = time.process_time()
                line = self.report()["people"][0]["matches"][0]["line"]
                self.assertLess(time.process_time() - start, 20)
                if "Lis" not in dead:
                    self.assertEqual(line, (name * 5000).strip())


class TestAllTerms(People):
    def test_pages_with_all_terms(self):
        """Q1838. The head named only the pages with one of the terms."""
        for number in range(1, 61):
            self.write(f"{number:03}.txt", f"Act {number}. Jan syn Piotra\n" + ("Act 134. Jan Kowal\n" if number == 44 else ""))
        def run(*args):
            code, out, err = self.run_main(self.pages, *args)
            self.assertEqual(code, 0, err)
            return out
        def count(*args):
            return json.loads(run(*args, "--json")).get("pages_with_all_terms")
        both = ("--term", "Kowal", "--term", "Jan")
        for extra in ((), ("--top", "3"), ("--top", "0")):
            with self.subTest(extra=extra):
                self.assertEqual(run(*both, *extra).splitlines()[0], "Pages: 60, with text: 60, matched (>=1 terms): 60, with all 2 terms: 1")
                self.assertEqual(count(*both, *extra), 1)
        self.assertIn("matched (>=2 terms): 1, with all 3 terms: 0\n", run(*both, "--term", "Zielny", "--min-terms", "2"))
        for args, head in ((("--term", "Jan"), "matched (>=1 terms): 60\n"), (("--term", "Jan|Kowal"), "matched (>=1 terms): 60\n")):
            with self.subTest(args=args):
                self.assertIn(head, run(*args))
                self.assertIsNone(count(*args))
        self.assertIn("matched (>=2 terms): 1\n", run(*both, "--min-terms", "2"))
        self.assertEqual(count(*both, "--min-terms", "2"), 1)
        self.people("Jan Kowal", "Piotr Nowak")
        self.assertNotIn("all", self.search()[1].splitlines()[0])
        self.assertNotIn("pages_with_all_terms", self.report())


class TestSharedLine(People):
    def shown(self, text, *terms, name="p.txt"):
        """Return {term: (lines, text)} of the JSON report. The plain text must show the same."""
        self.write(name, text)
        args = [word for term in terms for word in ("--term", term)]
        code, out, err = self.run_main(self.pages, *args, "--json", "--locations")
        self.assertEqual(code, 0, err)
        found = {label: (tuple(hit["transcription_lines"]), hit["line"]) for label, hit in json.loads(out)["matches"][0]["terms"].items()}
        plain, located = (self.run_main(self.pages, *args, *extra)[1] for extra in ((), ("--locations",)))
        for lines, line in found.values():
            self.assertIn(repr(line), plain)
            self.assertIn(f"[lines={'-'.join(map(str, lines))}] {line!r}", located)
        return found

    def test_the_line_with_both_names(self):
        """Q1837. Jan showed act 132, although act 134 holds Jan Kowal."""
        text = "Act 132. Jan syn Piotra Zielny\nAct 133. Piotr Mak\nAct 134. Jan Kowal i Barbara Lis\n"
        both = ((3,), "Act 134. Jan Kowal i Barbara Lis")
        self.assertEqual(self.shown(text, "Kowal", "Jan"), {"Kowal": both, "Jan": both})
        out = self.run_main(self.pages, "--term", "Kowal", "--term", "Jan", "--locations")[1]
        self.assertIn("Jan [edits=0] [lines=3] 'Act 134. Jan Kowal i Barbara Lis' (+1 more line) [other lines=1]", out)
        self.assertEqual(self.shown(text, "Kowal", "Jan", "Mak"), {"Kowal": both, "Jan": both, "Mak": ((2,), "Act 133. Piotr Mak")})
        for text, terms, lines in (("Jan Mak\nsyn Jana Kowala\n", ("Kowal", "Jan"), (2, 2)),  # The usual form in a register.
                                   ("Иван Мак\nсынъ Ивана Коваля\n", ("Коваль", "Иван"), (2, 2)),
                                   ("Jan Mak\nsyn Jana Kowala\nJan Kowal\n", ("Kowal", "Jan"), (3, 3)),
                                   ("Jan Mak\nEwa Lis\nJan Kowal\nEwa Mróz\n", ("Kowal", "Jan", "Mróz", "Ewa"), (3, 3, 4, 4)),
                                   ("Maria Lis\nMarian Kowal\nMarian Lis i Maria Kowal\n", ("Maria", "Marian"), (3, 3))):
            with self.subTest(text=text):
                self.assertEqual([places for places, _ in self.shown(text, *terms).values()], [(line,) for line in lines])
        found = self.shown("Jan Mak\nAct 9. Jan Ko-\nwal\n", "Kowal", "Jan")
        self.assertEqual([places for places, _ in found.values()], [(2, 3), (2,)])

    def test_each_term_keeps_its_first_best_line(self):
        """Q1837. No line holds both names, or only a weaker reading of one."""
        for text, terms, lines in (("Jan Mak\nPiotr Kowal\nJan Lis\nEwa Kowal\n", ("Kowal", "Jan"), (2, 1)),
                                   ("Jan Kowal\nJan Mak\nJan Kowal\n", ("Kowal", "Jan"), (1, 1)),
                                   ("Jan Mak\nPiotr Kowal z Janowa\n", ("Kowal", "Jan"), (2, 1)),  # A village.
                                   ("Jan Mak\nJanusz Kowal\n", ("Kowal", "Jan"), (2, 1)),
                                   ("Jan Mak\nJan Kowol\n", ("Kowal", "Jan"), (2, 1)),  # One edit.
                                   ("Maria Lis\nMarian Kowal\n", ("Maria", "Marian"), (1, 2)),  # One word cannot stand for both.
                                   ("Jan Mak\nJanus Lis\n", ("Janus", "Jan"), (2, 1))):
            with self.subTest(text=text):
                self.assertEqual([places for places, _ in self.shown(text, *terms).values()], [(line,) for line in lines])

    def test_many_lines_with_two_names(self):
        """Q1837. The time must not grow with the square of the lines."""
        lines = [["Marian Lis"]] * 6000 + [["Maria Kos"]]
        terms = htr.parse_terms(["Maria", "Marian"])
        start = time.process_time()
        result = htr.search_page("p", lines, terms, None)
        self.assertLess(time.process_time() - start, 10)
        self.assertEqual(result.terms["Marian"], (0, "Marian Lis"))


class TestNamePrefix(People):
    def mark(self, text, term):
        """Return the edits and marks that stand before the line."""
        self.write("p.txt", text + "\n")
        code, out, err = self.run_main(self.pages, "--term", term)
        self.assertEqual(code, 0, err)
        line = next((line for line in out.splitlines() if "p.txt\t" in line), "")
        marks = line.partition("\t")[2].partition(f"{text!r}")[0].strip()
        return marks if not line or "[edits=" in marks else f"[edits=0] {marks}".strip()  # The line of a single term shows edits only above 0.

    def test_a_prefix_written_apart(self):
        """Q1173. Mc Donald needed two edits, and Le Blanc had the mark of a hit across words."""
        for text, term in (("Patrick Mc Donald, labourer", "McDonald"), ("Le Blanc", "Leblanc"), ("Joh. Le Blanc", "Leblanc"), ("LE BLANC, JOHANN", "Leblanc"),
                           ("Pietro Di Stefano", "Distefano"), ("Jan van Dyk", "Vandyk"), ("Jan van den Berg", "Vandenberg"), ("Van den Berg, Jan", "Vandenberg"),
                           ("Marie de la Croix", "Delacroix"), ("Mac Donald", "MacDonald"), ("Mary O Brien", "OBrien"), ("Mary O' Brien", "OBrien"), ("Jean St Pierre", "Stpierre"),
                           ("Patrick Mc Donald", "Patrick McDonald"), ("syn Mc Donalda", "McDonald")):
            with self.subTest(text=text, term=term):
                self.assertEqual(self.mark(text, term), "[edits=0] [written apart]")
        for text, term in (("Patrick McDonald", "Mc Donald"), ("Patrick Mc Donald", "Mc Donald"), ("Jan van den Berg", "van den Berg")):
            with self.subTest(text=text, term=term):
                self.assertEqual(self.mark(text, term), "[edits=0]")
        self.write("p.txt", "Patrick Mc Donald\n")
        for extra in ((), ("--no-text",)):
            out = self.run_main(self.pages, "--term", "McDonald", "--max-edits", "0", "--json", *extra)[1]
            hit, = json.loads(out)["matches"][0]["terms"].values()
            self.assertEqual((hit["edits"], hit["written_apart"]), (0, True))
            self.assertNotIn("crosses_words", out)

    def test_a_name_in_one_word_comes_first(self):
        """Q1173. "La Cour de Paris" stood before Jean Lacour, on the page and in the order of the pages."""
        for apart, whole, term in (("jugement de La Cour de Paris", "né Jean Lacour, laboureur", "Lacour"), ("Village du Bois", "Pierre Dubois", "Dubois"), ("Le Roi de France", "Jean Leroi", "Leroi"),
                                   ("Mc Donald, John", "syn McDonalda", "McDonald")):
            with self.subTest(apart=apart):
                self.write("p.txt", f"{apart}\n{whole}\n")
                hit, = json.loads(self.run_main(self.pages, "--term", term, "--json")[1])["matches"][0]["terms"].values()
                self.assertEqual((hit["line"], "written_apart" in hit, hit["other_matching_lines"]), (whole, False, 1))
        for number in range(1, 9):
            self.write(f"a{number}.txt", f"Acte {number}. Vu par La Cour de Paris\n")
        self.write("p.txt", "né Jean Lacour, laboureur\n")
        self.write("q.txt", "Jean Delacourt\n")
        pages = [entry["page"] for entry in json.loads(self.run_main(self.pages, "--term", "Lacour", "--json")[1])["matches"]]
        self.assertEqual((pages[0], pages[1], len(pages)), ("p", "a1", 10))
        self.write("p.txt", "Lacour Pierre\nJean Petit\nLa Cour, Jean valet\n")
        terms = json.loads(self.run_main(self.pages, "--term", "Lacour", "--term", "Jean", "--json")[1])["matches"][0]["terms"]
        self.assertEqual([hit["line"] for hit in terms.values()], ["Lacour Pierre", "Jean Petit"])
        self.write("p.txt", "Le Roi\nJean Petit\nJean Le Roi valet\n")
        terms = json.loads(self.run_main(self.pages, "--term", "Leroi", "--term", "Jean", "--json")[1])["matches"][0]["terms"]
        self.assertEqual([(hit["line"], hit.get("written_apart")) for hit in terms.values()], [("Jean Le Roi valet", True), ("Jean Le Roi valet", None)])

    def test_a_long_line_of_names_written_apart(self):
        """Q1173. The time must not grow with the square of the names on a line."""
        self.write("p.txt", "Pierre Le Blanc et Jan van den Berg " * 6000 + "\n")
        start = time.process_time()
        self.assertIn("[written apart]", self.run_main(self.pages, "--term", "Leblanc", "--term", "Vandenberg")[1])
        self.assertLess(time.process_time() - start, 10)

    def test_known_names_written_apart(self):
        """Q1173. The test of known names asks the user to compare such a name."""
        self.write("p.txt", "Patrick Mc Donald\n")
        known = self.root / "known.csv"
        known.write_text("file,term\np.txt,McDonald\n", encoding="utf-8")
        self.assertIn("(0 edits, written apart)", self.run_main(self.pages, "--known", known)[1])
        entry, = json.loads(self.run_main(self.pages, "--known", known, "--json")[1])["found"]
        self.assertEqual((entry["loose"], entry["written_apart"]), (True, True))

    def test_ordinary_words_keep_the_mark(self):
        """Q1173. An article, a place or an initial is no part of the surname."""
        crossing = "[edits=0] [crosses words, check the image]"
        for text, term in (("nous, Le Maire de la commune", "Lemaire"), ("par Monsieur le Maire", "Lemaire"), ("un cheval le blanc", "Leblanc"), ("Pierre le Jeune", "Lejeune"),
                           ("natif de Paris", "Deparis"), ("hameau du Bois", "Dubois"), ("Jan Nakonieczny", "Anna"), ("O. Brien", "OBrien"),
                           ("Und der Mann", "Dermann"), ("Jan van Ek", "Vanek"), ("Emc Donald", "McDonald"), ("Mc 2 Donald", "McDonald"),
                           ("signed Mac, Donald Smith", "Macdonald"), ("Mary Fitz; Gerald Brown", "Fitzgerald"), ("Mc / Donald", "McDonald"), ("Mc. Donald, Ann", "McDonald"), ("Main St. John Smith", "Stjohn"),
                           ("12 Main St., John Smith", "Stjohn"), ("Van den, Berg", "Vandenberg"), ("Maria di Pietro Rossi", "Dipietro")):
            with self.subTest(text=text, term=term):
                self.assertIn(self.mark(text, term), (crossing, "[edits=1]", "[edits=2]"))


class TestNoText(People):
    SECRET = ("jan", "kowal", "piotr", "mak", "lis", "barbara", "ewa", "syn", "act", "pilar", "zielny")

    def quiet(self, *args, code=0):
        """Return the JSON report of --no-text. Neither it nor the messages may hold a word of a page, a name or a term."""
        got, out, err = self.run_main(self.pages, *args, "--json", "--no-text")
        self.assertEqual(got, code, err)
        text = (out + err).replace(str(self.pages), "").casefold()
        for word in self.SECRET:
            self.assertNotRegex(text, rf"(?<![^\W\d_]){word}")
        return json.loads(out)

    def test_a_search_with_terms(self):
        """Q358. JSON showed the page lines, the terms and their patterns."""
        for number in range(1, 13):
            self.write(f"{number:03}.txt", f"Act {number}. Piotr Mak\nEwa Kowol\n")
        self.write("044.txt", "Act 132. Jan syn Piotra\n\nAct 134. Jan Kowal i Barbara Lis\n")
        self.write("045.txt", "Ewa Januszew\nska\n")
        self.write("bad.json", '[{"Jan Kowal": "Ewa Lis"}]')
        args = ("--term", "Kowal|Kowalczyk", "--term", "Jan", "--term", "Januszewska", "--term", "Zielnyk")
        report, full = self.quiet(*args, code=1), json.loads(self.run_main(self.pages, *args, "--json", "--locations")[1])
        best = report["matches"][0]
        self.assertEqual(best["source_file"], str(self.pages / "044.txt"))
        self.assertEqual(best["terms"], {name: {"edits": 0, "line": None, **extra, "transcription_lines": [2], **more, "file_lines": [3], **last} for name, extra, more, last in (
            ("term 1", {}, {}, {}), ("term 2", {"other_matching_lines": 1}, {"other_transcription_lines": [[1]]}, {}))})
        self.assertEqual(report["terms"][0], {"label": "term 1", "patterns": ["pattern 1", "pattern 2"], "edit_limits": {"pattern 1": 1, "pattern 2": 2}})
        self.assertEqual(report["repeated_lines"], [{"term": "term 1", "line": None, "edits": 1, "pages": 12}])
        self.assertEqual(report["terms_without_match"], ["term 4"])
        self.assertIn("term 1", report["text_note"])
        self.assertEqual(report.keys() - full.keys(), {"text_note"})
        self.assertEqual(full.keys() - report.keys(), set())
        for key in full.keys() - {"matches", "terms", "repeated_lines", "terms_without_match", "terms_only_on_pages_not_shown", "pages_failed"}:
            self.assertEqual(report[key], full[key])
        self.assertTrue(report["pages_failed"][0].startswith(f"{self.pages / 'bad.json'}: "))

    def test_a_search_for_a_register(self):
        """Q358. An ID can hold a name too."""
        self.people({"person_id": "P-1", "preferred_label": "Jan Kowal"}, {"person_id": "mak-ewa-7", "preferred_label": "Ewa Mak"},
                    {"person_id": "I12", "preferred_label": "Piotr Zielny"}, {"person_id": "Lis", "preferred_label": "Lis"},
                    {"person_id": "P-5", "preferred_label": "Pilar Lis", "living_status": "living"})
        self.write("1.txt", "Act 1. Jan Kowal i Ewa Mak, Pilar Lis\nEwa Mak\nZielny\n")
        report = self.quiet("--people", self.register)
        self.assertEqual([(entry["person_id"], entry["name"], entry["matches"][0]["line"], entry["matches"][0]["edits"], entry["matches"][0]["transcription_lines"]) for entry in report["people"]],
                         [("P-1", None, None, 0, [1]), ("line 3", None, None, 0, [1])])
        self.assertEqual([(entry["surname"], entry["person_ids"]) for entry in report["surname_only"]], [(None, ["I12"])])
        self.assertEqual(report["people_not_searched"]["without_full_name"], ["line 5"])
        self.assertEqual(report["people_without_match"], ["I12"])

    def test_known_names(self):
        """Q358. The test of known names showed the terms and the closest line."""
        self.write("1.txt", "Act 1. Jan Kowal\n")
        known = self.root / "known.csv"
        known.write_text("file,term\n1.txt,Kowal\n1.txt,Zielny\n1.txt,Ja\n1.txt,Kowal OR Lis\n1.txt,KOWAL\n", encoding="utf-8")
        report = self.quiet("--known", known, code=1)
        self.assertEqual(report["found"], [{"file": "1.txt", "term": "term 1", "edits": 0, "matched_text": None}])
        self.assertEqual([(entry["term"], entry.get("closest_line", "")) for entry in report["missed"]], [("term 2", None), ("term 4", None)])
        self.assertEqual([entry["term"] for entry in report["unchecked"]], ["term 3"])
        self.assertEqual(report["repeated"], [{"file": "1.txt", "term": "term 5", "same_as": "term 1"}])
        self.assertEqual(self.run_main(self.pages, "--term", "Kowal|Mak|Li", "--json", "--no-text")[0], 2)
        self.assertNotIn("Li", self.run_main(self.pages, "--term", "Kowal|Mak|Li", "--json", "--no-text")[2].replace("Lines", ""))

    def test_the_option_needs_json(self):
        """Q358. The plain text always shows the lines."""
        self.write("1.txt", "Jan Kowal\n")
        code, out, err = self.run_main(self.pages, "--term", "Kowal", "--no-text")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("Use --no-text with --json.", err)
        self.assertIn('"line": "Jan Kowal"', self.run_main(self.pages, "--term", "Kowal", "--json")[1])
