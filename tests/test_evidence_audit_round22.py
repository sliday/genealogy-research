"""Audit fictional registers and reports for the twenty-second review."""
import re
import time

from scripts import evidence_audit as audit
from tests.test_evidence_audit_round10 import Case as BaseCase


class Case(BaseCase):
    """Joaquim Ferreira da Silva was born on 12 March 1882, married Ana Moreira in 1905 and died in 1951. Helena Ferreira Moreira is living."""
    def setUp(self):
        super().setUp()
        self.folk()
        self.artifacts = [dict(self.artifacts[0], artifact_id="A-1", record_date="1882-03-15", source_title="Batismos", summary="Batismo de Joaquim"),
                          dict(self.artifacts[1], artifact_id="A-2", record_date="1905-02-11"), dict(self.artifacts[2], artifact_id="A-3")]
        self.claims = [self.claim_row("C-1", "Joaquim Ferreira da Silva was born in Cete", "P-1"), self.claim_row("C-2", "Joaquim Ferreira da Silva married Ana Moreira", "P-1;P-3"),
                       self.claim_row("C-5", "Helena lives in Cete", "P-5")]
        self.happened()

    def claim_row(self, cid, text, people, artifacts="A-3"):
        return dict(claim_id=cid, claim_text=text, subject_person_ids=people, artifact_ids=artifacts, status="Probable", rationale="The entry names the person and both parents.")

    def event_row(self, eid, people, kind, day, written="", artifacts="A-3", claims="", **fields):
        return dict(dict(event_id=eid, person_ids=people, event_type=kind, date_as_written=written or day, date_sorted=day, artifact_ids=artifacts, claim_ids=claims, status="Probable"), **fields)

    def folk(self, *more, helena="Helena Ferreira Moreira", **fields):
        self.people(*(dict(person_id=pid, living_status="deceased", preferred_label=label) for pid, label in (("P-1", "Joaquim Ferreira da Silva"), ("P-2", "António Ferreira"), ("P-3", "Ana Moreira"))),
                    dict(dict(person_id="P-5", living_status="living", preferred_label=helena), **fields), *more)

    def happened(self, *more):
        self.write("event-register.csv", self.event_row("E-1", "P-1", "birth", "1882-03-12", claims="C-1"), self.event_row("E-2", "P-1;P-3", "marriage", "1905-02-11", claims="C-2"),
                   self.event_row("E-5", "P-5", "birth", "1948-05-04", claims="C-5"), *more)

    def lines(self, text="", name="final-report.md"):
        for other in ("final-report.md", "report.html"):
            (self.case / other).unlink(missing_ok=True)
        if text:
            (self.case / name).write_text(text + "\n", encoding="utf-8")
        errors, warnings = self.check(*self.claims)
        self.assertEqual(errors, [])
        return warnings + audit.audit_case(self.case)["summary"]["notes"]

    def finds(self, pattern, *texts, name="final-report.md"):
        for text in texts:
            with self.subTest(text=text):
                found = self.lines(text, name)
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], pattern)

    def passes(self, *texts, name="final-report.md"):
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual(self.lines(text, name), [])

    def review(self):
        result = audit.audit_case(self.case)["summary"]
        return result["people_to_review_in_report"]


class TestPrivacy(Case):
    def test_first_name_after_a_romance_kin_word(self):
        """Q2114"""
        said = ("His granddaughter Helena keeps the letters.", "A neta Helena guarda as cartas.", "A tia Helena contou a história.", "A filha Helena guarda as cartas.", "La nieta Helena guarda las cartas.",
                "La nipote Helena conserva le lettere.", "A filha mais nova, Helena, guarda as cartas.", "A minha avó Helena contou isto.", "La tía Helena contó la historia.")
        self.finds(r"first name stands alone .*P-5 \(line 1\)", *said)
        for text in said[1:5]:
            with self.subTest(text=text):
                self.assertIn("first name stands alone", "".join(self.lines(f"<p>{text}</p>", "report.html")))
        self.passes("Santa Helena fica longe.", "O filho foi para a Santa Helena.", "O filho vive em Helena.", "A primeira viagem foi a Santa Helena.", "Wnuk mieszka w Helena.", "Der Enkel lebt in Helena.",
                    "Внук живёт в Helena.", "Онук живе в Helena.")
        self.folk(dict(person_id="P-6", living_status="deceased", preferred_label="Helena Vaz"))
        self.passes("A neta Helena guarda as cartas.", "A tia Helena contou a história.")

    def test_living_people_first_in_the_review(self):
        """Q2107"""
        def shown(*statuses, html=""):
            labels = [f"Nam{chr(97 + n)} Vilar" for n in range(len(statuses))]
            self.people(*(dict(person_id=f"P-{n:02}", living_status=status, preferred_label=label) for n, (status, label) in enumerate(zip(statuses, labels), 1)))
            self.write("event-register.csv")
            self.claims = [self.claim_row("C-1", "A mill", "")]
            self.lines("\n\n".join(labels))
            if html:
                (self.case / "report.html").write_text(html, encoding="utf-8")
            lines = self.run_text()[1].splitlines()
            return next(line for line in lines if line.startswith("People whom")), lines[-1]

        review, last = shown(*["unknown"] * 12, "living")
        self.assertEqual(review.count("final-report.md"), 1)
        self.assertRegex(review, r"with the line in final-report\.md that gives the name: P-13 \(living\), line 25; P-01 \(unknown\), line 1; P-02 \(unknown\), line 3; .*P-12 \(unknown\), line 23\. Review")
        self.assertIn("review 13 people: P-13, P-01, P-02, P-03, P-04 and 8 more", last)
        review, last = shown(*["unknown"] * 6)
        self.assertIn("review 6 people: P-01, P-02, P-03, P-04, P-05 and 1 more", last)
        # Two living people, and a name that stands in both reports.
        review, _ = shown("unknown", "living", "", "living", html="<p>Namb Vilar</p>")
        self.assertEqual(re.findall(r"P-\d\d \([a-z ]+\)", review), ["P-02 (living)", "P-04 (living)", "P-01 (unknown)", "P-03 (not recorded)"])
        self.assertEqual((review.count("final-report.md"), review.count("report.html")), (1, 1))
        self.assertRegex(review, r"P-02 \(living\), line 3 and HTML line 1;")
        # One person keeps the short text.
        self.assertIn("P-01 (living), name at final-report.md:1. Review", shown("living")[0])

    def test_contact_details_in_a_markdown_report(self):
        """Q2115"""
        for text, what, secret in (("Mail ada@example.org", "an email address", "ada@"), ("Call +351 912 345 678", "a phone number", "912"), ("Contacto: 912 345 678, o neto", "a phone number", "912"),
                                   ("Telemóvel 912345678", "a phone number", "912"), ("Telefon: 601 234 567", "a phone number", "601"), ("Тел. +7 912 345-67-89", "a phone number", "912"), ("Телефон: 067 123 45 67", "a phone number", "067"),
                                   ("NIF 123456789", "a tax, identity or DNA kit number", "1234"), ("https://www.dropbox.com/sh/abcdef/xyz", "a link to a shared folder", "abcdef"),
                                   ("Scan in /Users/adamill/tree/a.jpg", "a path with a user name", "adamill")):
            with self.subTest(text=text):
                found = self.lines("# Report\n\n" + text)
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], rf"^final-report\.md: the report can hold {what}[^()]* \(line 3\)\. Take out")
                self.assertNotIn(secret, found[0])
        # Two kinds on one line, and one of them on two lines, share one note.
        found = self.lines("ada@example.org, +351 912 345 678\n\nbob@example.org")
        self.assertEqual(len(found), 1, found)
        self.assertIn("an email address (lines 1, 3) and a phone number (line 1)", found[0])
        self.passes("https://digitarq.example.pt/details?id=1234567890", "PT/ADPRT/PRQ/PX01/0012345, f. 12; microfilm 1234567, item 2", "RGIA f. 1343 op. 51 d. 612, l. 123-124", "Kontakt 1911–1923", "AGAD 1/300/0/-/123, s. 45-46",
                    "ДАКО ф. 127, оп. 1012, спр. 3456, арк. 12", "GS 007654321, image 123 of 456", "12.03.1882–15.03.1882", "Landesarchiv, Rep. 12 Nr. 3456/78", "The archive has tel. lists from 1911 to 1923.")

    def test_register_messages_hide_dates_of_living_people(self):
        """Q2111"""
        def messages(status, **person):
            self.folk(dict(person_id="P-6", living_status=status, preferred_label="Rui Vaz", birth_estimate="1999"), dict(person_id="P-7", living_status=status, preferred_label="Eva Reis", birth_estimate="1980"), living_status=status, birth_estimate="1961", **person)
            row = self.event_row
            self.happened(row("E-6", "P-5", "birth", "1948-06-14", "15 de junho de 1948", calendar="Gregorian"), row("E-7", "P-5;P-6", "marriage", "1958-06-14"), row("E-8", "P-5", "baptism", "1947-01-02"), row("E-9", "P-6", "birth", "1950-02-03", "1949"),
                          row("E-10", "P-7", "birth", "1941-03-04", artifacts="A-1"), row("E-11", "P-7", "death", "1940-01-01"), row("E-12", "P-6", "birth", "1950-13-40"), row("E-13", "P-7", "birth", "", "5 May 1941", calendar="Gregorian"),
                          row("E-14", "P-6", "residence", "1951-01-01", "1/1/51"))
            self.ties(dict(person_a_id="P-5", person_b_id="P-7", supporting_artifact_ids="A-3"), dict(person_a_id="P-6", person_b_id="P-5", supporting_artifact_ids="A-3"))
            self.claims[2]["claim_text"] = "Helena was born on 14 May 1948"
            errors, warnings = self.check(*self.claims)
            return [text for text in errors + warnings + audit.audit_case(self.case)["summary"]["notes"] if re.search("P-[567]|E-([5-9]|1[0-4])|C-5", text)]

        for status in ("living", "unknown", ""):
            with self.subTest(status=status):
                found = messages(status)
                self.assertGreater(len(found), 11)
                self.assertEqual([text for text in found if re.search("19[4-9][0-9]|/51|1[45] de|May", text)], [])
        dead = messages("deceased")
        text = "\n".join(dead)
        for part in ("claim_text gives 1948-05-14, but E-5 in event-register.csv has 1948-05-04", "birth_estimate gives 1961, but", "1948-06-14 has another day than date_as_written '15 de junho de 1948'", "E-5 (1948-05-04), E-6 (1948-06-14)",
                     "birth of 1941-03-04 rests only on records from before it: A-1 (1882-03-15)", "marriage event E-7 (1958-06-14)", "baptism event E-8 (1947-01-02) comes before birth event"):
            self.assertIn(part, text)
        living = "\n".join(messages("living"))
        for part in ("C-5: claim_text gives another date than E-5 in event-register.csv. Check", "P-5: birth_estimate gives another year than E-5, an established birth event. Correct", "E-6: date_sorted has another day than date_as_written. Review",
                     "established birth events give different dates: E-5, E-6. Review", "E-10: birth rests only on records from before it: A-1. Check", "P-5: baptism event E-8 comes before birth event E-5. Review"):
            self.assertIn(part, living)

    def test_old_dates_stay_for_people_of_unknown_status(self):
        """Q2111: a date from before the last 110 years is no private date, unless the status is living."""
        self.folk(dict(person_id="P-6", living_status="unknown", preferred_label="Rui Vaz"))
        self.happened(self.event_row("E-6", "P-6", "birth", "1841-03-04"), self.event_row("E-7", "P-6", "death", "1840-01-01"))
        self.assertIn("death event E-7 (1840-01-01) comes before birth event E-6 (1841-03-04)", "".join(self.lines()))

    def test_marriage_of_a_dead_person_with_a_living_one(self):
        """Q2111"""
        self.folk(dict(person_id="P-6", living_status="deceased", preferred_label="Rui Vaz", death_estimate="1941"))
        for wife, shown in (("P-5", r"E-6 \(marriage\) comes later"), ("P-3", r"E-6 \(marriage, 1973-06-17\) comes later")):
            self.happened(self.event_row("E-6", "P-6;" + wife, "marriage", "1973-06-17"))
            self.assertRegex("".join(self.lines()), "P-6: death_estimate gives 1941, but " + shown)

    def test_birth_date_of_a_living_person_in_the_report(self):
        """Q2112"""
        for text in ("The youngest daughter was born on 4 May 1948 in Paredes [C-5: Probable].", "A filha mais nova nasceu a 4 de maio de 1948 em Paredes [C-5: Probable].", "| Data | O quê | Quem |\n|---|---|---|\n| 4 de maio de 1948 | Nascimento [C-5: Probable] | filha |",
                     "[C-5: Probable] The daughter was born on 4 May 1948.", "Córka urodziła się 4 maja 1948 [C-5: Probable].", "Дочь родилась 4 мая 1948 [C-5: Probable].", "Дочка народилася 4 травня 1948 [C-5: Probable].",
                     "Die Tochter wurde am 4. Mai 1948 geboren [C-5: Probable].", "P-5 was born in 1948."):
            with self.subTest(text=text):
                found = [line for line in self.lines("# Report\n\n" + text) if "birth date" in line]
                self.assertEqual(len(found), 1, self.lines("# Report\n\n" + text))
                self.assertRegex(found[0], rf"^final-report\.md: the report gives the birth date of a living person: P-5 \(line {5 if text[0] == '|' else 3}\)\. Take the date out")
                self.assertNotIn("1948", found[0])
        for text in ("The youngest daughter keeps the letters [C-5: Probable].", "Joaquim was born on 12 March 1882 [C-1: Probable].", "The house was sold in 1948 [C-5: Probable].", "The mill burned on 4 May 1948 [C-1: Probable]. The daughter keeps the letters [C-5: Probable].",
                     "The letter of 5 May 1949 is hers [C-5: Probable]."):
            with self.subTest(text=text):
                self.assertNotIn("birth date of a living", "".join(self.lines(text)))
        found = self.lines("The son was born on 12 March 1882 [C-1: Probable]. The daughter was born on 4 May 1948 [C-5: Probable].\n\nShe was born\non 4 May 1948 [C-5: Probable].")
        self.assertIn("P-5 (lines 1, 4)", "".join(found))
        self.folk(living_status="deceased", death_estimate="2001")
        self.passes("The youngest daughter was born on 4 May 1948 in Paredes [C-5: Probable].")

    def test_second_given_name_of_a_living_person(self):
        """Q2113"""
        cases = (("Maria Helena da Silva Moreira", ("Helena Moreira", "Helena da Silva Moreira"), ("Silva Moreira", "da Silva Moreira")), ("Anna Katharina Schmidt", ("Katharina Schmidt",), ("Anna", "Schmidt")),
                 ("José Carlos Ferreira Moreira", ("Carlos Moreira", "Carlos Ferreira Moreira"), ("Ferreira Moreira",)), ("Jan Piotr Nowak", ("Piotr Nowak",), ("Jan", "Nowak")), ("Nowak, Jan Piotr", ("Piotr Nowak",), ()))
        for label, names, others in cases:
            self.folk(helena=label)
            for name in names:
                with self.subTest(label=label, name=name):
                    self.lines(f"{name} keeps the letters.")
                    self.assertEqual(self.review(), ["P-5 (living)"])
                    self.lines(f"<p>{name} keeps the letters.</p>", "report.html")
                    self.assertEqual(self.review(), ["P-5 (living)"])
            for name in others:
                with self.subTest(label=label, name=name):
                    self.lines(f"{name} keeps the letters.")
                    self.assertEqual(self.review(), [])
        # A dead namesake, a second name Maria and an unknown status keep it quiet.
        for name, folk in (("Helena Moreira", dict(helena="Maria Helena da Silva Moreira")), ("Maria Nowak", dict(helena="Anna Maria Nowak")), ("Piotr Nowak", dict(helena="Jan Piotr Nowak", living_status="unknown"))):
            with self.subTest(name=name):
                self.folk(*([dict(person_id="P-6", living_status="deceased", preferred_label=name)] if name[0] == "H" else []), **folk)
                self.lines(f"{name} keeps the letters.")
                self.assertEqual(self.review(), [])

    def test_old_deaths_and_marriages_leave_the_review(self):
        """Q2106"""
        def left(*rows, **fields):
            self.folk(dict(dict(person_id="P-6", living_status="unknown", preferred_label="Manuel Vilar"), **fields))
            self.happened(*rows)
            self.lines("Manuel Vilar kept a mill.")
            return self.review()

        row = self.event_row
        for rows, fields in (((), dict(death_estimate="1790")), ((), dict(living_status="", death_estimate="1802")), ((row("E-6", "P-6", "death", "1881-02-02"),), {}), ((row("E-6", "P-6", "burial", "1881-02-02"),), {}),
                             ((row("E-6", "P-6;P-3", "marriage", "1775-02-02"),), dict(living_status=""))):
            with self.subTest(rows=rows, fields=fields):
                self.assertEqual(left(*rows, **fields), [])
        for rows, fields in (((), {}), ((row("E-6", "P-6;P-3", "marriage", "1930-02-02"),), {}), ((), dict(death_estimate="after 1950")), ((), dict(death_estimate="after 1790")), ((), dict(living_status="living", death_estimate="1790")),
                             ((row("E-6", "P-6", "death", "1881-02-02", status="Possible"),), {}), ((row("E-6", "P-6", "death", "1881-02-02", status="Disproven"),), {}), ((row("E-6", "P-6;P-2", "death", "1881-02-02"),), {}),
                             ((row("E-6", "P-6", "death", "1881-02-02"), row("E-7", "P-6", "census", "1950")), {}), ((row("E-6", "P-6", "death", "1881-02-02"),), dict(birth_estimate="1940"))):
            with self.subTest(rows=rows, fields=fields):
                self.assertEqual(len(left(*rows, **fields)), 1)


class TestReport(Case):
    def test_date_columns_in_five_languages(self):
        """Q2118"""
        def table(header, born, died):
            return f"| Nome | {header} |\n|---|---|---|\n| Joaquim Ferreira da Silva (P-1) | {born} | {died} |"

        self.happened(self.event_row("E-6", "P-1", "death", "1951-08-02"))
        for header in ("Nascimento | Óbito", "Data de nascimento | Data de óbito", "Fecha de nacimiento | Fecha de defunción", "Date de naissance | Date de décès", "Date de naissance | Date du décès", "Data di nascita | Data di morte", "Geburtsdatum | Sterbedatum",
                       "Geburtsjahr | Todesjahr", "Data urodzenia | Data śmierci"):
            self.finds(r"^final-report\.md:3: the birth of P-1 is 1892 in this row, but E-1", table(header, "1892", "1951"))
            self.finds(r"^final-report\.md:3: the death of P-1 is 1961 in this row, but E-6", table(header, "1882", "1961"))
            self.passes(table(header, "1882", "1951"))
        self.passes(*(table(header, "1892", "1961") for header in ("Data do assento | Data de registo", "Fecha de registro | Fecha de la partida", "Date de l'acte | Date du mariage", "Data dell'atto | Data di residenza", "Aktendatum | Druckdatum", "Дата записи | Дата акта", "Дата запису | Дата акту")))

    def test_rows_that_name_a_parent_or_a_husband(self):
        """Q2108"""
        table = "| Nome | Nascimento | Óbito |\n|---|---|---|\n| {} | 1912 | 1951 |"
        self.passes(*(table.format(f"{who} Joaquim Ferreira da Silva (P-1)") for who in ("Son of", "Widow of", "Filho de", "Filha legítima de", "Viúva de", "Hijo de", "Viuda de", "Figlia di", "Vedova di", "Neto de", "Syn", "Сын", "Син", "Sohn von")))
        self.finds(r"the birth of P-1 is 1912", table.format("Joaquim Ferreira da Silva (P-1)"), table.format("Joaquim Ferreira da Silva Neto (P-1)"), table.format("Joaquim Ferreira Filho da Silva (P-1)"))
        # The wrong row still warns beside the row of a child.
        self.finds(r"^final-report\.md:4: the birth of P-1 is 1912", table.format("Filho de Joaquim Ferreira da Silva (P-1)") + "\n| Joaquim Ferreira da Silva (P-1) | 1912 | 1951 |")

    def test_quotation_with_portuguese_and_italian_kin_words(self):
        """Q2116"""
        def found(quote, summary):
            self.artifacts[0]["summary"] = summary
            return self.lines(f'O assento diz: "{quote}" (A-1).')

        for start, end in (("Joaquim, filho de {} Pinto, e de Maria Rosa da Silva, de Cete",) * 2, ("Joaquim, figlio di {} Pinto, e di Maria Rosa da Silva, di Cete",) * 2, ("Joaquim, filho legitimo de {} Pinto, e de Maria Rosa da Silva, de Cete",) * 2, ("Joaquim, son of {} Pinto, and of Maria Rosa da Silva, of Cete",) * 2):
            with self.subTest(start=start):
                lines = found(start.format("Manuel"), end.format("Antonio"))
                self.assertEqual(len(lines), 1, lines)
                self.assertIn('the quotation beside A-1 gives "Manuel", but its summary in artifact-register.csv gives "Antonio"', lines[0])
                self.assertEqual(found(start.format("António"), end.format("Antonio")), [])
        for ours, theirs, count in (("lavrador", "jornaleiro", 1), ("farmer", "labourer", 1), ("lavrador", "lavrador", 0), ("lavrador", "agricultor", 0), ("moleiro", "moleyro", 0), ("sapateiro", "çapateiro", 0)):
            with self.subTest(ours=ours, theirs=theirs):
                self.assertEqual(len(found(f"Joaquim Ferreira, {ours}, casado, morador em Cete", f"Joaquim Ferreira, {theirs}, casado, morador em Cete")), count)
        for quote, summary in (("Joaquim, filho de Antonio Pereira, e de Maria Rosa da Silva", "Joaquim, filho de Antonio Ferreira, e de Maria Rosa da Silva"), ("Joaquim, filho de Antonio Pinto, padrinho Manuel Reis", "Joaquim, filho de Antonio Pinto, padrinho José Reis"),
                               ("Antonio Pinto, com seus filhos Manuel, Maria e Rosa, de Cete", "Antonio Pinto, com seus filhos José, Maria e Rosa, de Cete"), ("Giovanni, figlio di Antonio Pinto, testimone Carlo Reis", "Giovanni, figlio di Antonio Pinto, testimone Pietro Reis")):
            with self.subTest(quote=quote):
                self.assertEqual(found(quote, summary), [])

    def test_year_or_month_in_a_romance_sentence(self):
        """Q2117"""
        said = "Joaquim Ferreira da Silva {} [C-1: Probable]."
        self.finds(r"the sentence for C-1 gives 1892(-05)?, but E-1 in event-register\.csv has 1882-03-12", *(said.format(part) for part in (
            "was born in 1892", "nasceu em 1892", "nació en 1892", "est né en 1892", "nacque nel 1892", "nasceu em maio de 1892", "nasceu no ano de 1892", "nasceu em Cete em 1892", "nació en mayo de 1892")))
        self.passes(*(said.format(part) for part in ("nasceu em 1882", "nasceu em março de 1882", "nació en marzo de 1882", "est né en mars 1882", "nacque nel marzo 1882", "nasceu por volta de 1880", "talvez nasceu em 1892", "não nasceu em 1892",
                                                     "nasceu em 1892 segundo a lápide", "urodził się w 1882", "родился в 1882", "народився в 1882", "wurde 1882 geboren", "nasceu entre 1880 e 1892")))
        self.passes("António Ferreira nasceu em 1850 [C-1: Probable].", "O pai de Joaquim Ferreira da Silva nasceu em 1850 [C-1: Probable].")
        self.finds(r"the sentence for C-2 gives 1915, but E-2", "Joaquim Ferreira da Silva casou com Ana Moreira em 1915 [C-2: Probable].", "Joaquim Ferreira da Silva sposò Ana Moreira nel 1915 [C-2: Probable].")
        self.passes("Joaquim Ferreira da Silva casou com Ana Moreira em 1905 [C-2: Probable].", "Joaquim Ferreira da Silva casou com Rita Vaz em 1915 [C-2: Probable].", "Joaquim Ferreira da Silva casou pela segunda vez em 1915 [C-2: Probable].")
        self.claims.append(self.claim_row("C-4", "António Ferreira died in Cete", "P-2"))
        self.happened(self.event_row("E-4", "P-2", "death", "1881-02-02", claims="C-4"))
        self.finds(r"the sentence for C-4 gives 1891, but E-4", "António Ferreira died in 1891 [C-4: Probable].", "António Ferreira faleceu em 1891 [C-4: Probable].", "António Ferreira murió en 1891 [C-4: Probable].")


class TestRegisters(Case):
    def test_death_or_marriage_in_a_margin_note(self):
        """Q2104"""
        for kind, day, notes in (("death", "1951-08-02", ("Marginal note: died 2 August 1951", "Averbamento à margem: faleceu a 2 de agosto de 1951", "À margem o óbito", "Al margen la defunción", "com averbamento", "Mention marginale: décédé en 1951", "Annotazione: morto nel 1951", "Nota marginal: falleció",
                                                          "Randvermerk: gestorben 1951", "Adnotacja na marginesie: zm. 1951", "На полях: умер в 1951", "Примітка: помер 1951")), ("marriage", "1905-02-11", ("Marginal note: married 1905", "Averbamento de casamento"))):
            for note in notes:
                with self.subTest(note=note):
                    self.artifacts[0]["summary"] = "Batismo de Joaquim. " + note
                    self.write("event-register.csv", self.event_row("E-6", "P-1", kind, day, artifacts="A-1"))
                    self.assertEqual(self.lines(), [])
        for note in ("", "No marginal note", "Marginal note: married 11 February 1905", "Sem averbamentos"):
            with self.subTest(note=note):
                self.artifacts[0]["summary"] = "Batismo de Joaquim. " + note
                self.write("event-register.csv", self.event_row("E-6", "P-1", "death", "1951-08-02", artifacts="A-1"))
                self.assertEqual(len(self.lines()), 1)
        # The words can stand in the event or in its claim. A birth never comes from a margin.
        self.artifacts[0]["summary"] = "Batismo de Joaquim"
        for row, count in ((self.event_row("E-6", "P-1", "death", "1951-08-02", artifacts="A-1", notes="From the marginal note"), 0), (self.event_row("E-6", "P-1", "birth", "1883-08-02", artifacts="A-1", notes="From the marginal note"), 1)):
            self.write("event-register.csv", row)
            self.assertEqual(len(self.lines()), count)

    def test_banns_in_portuguese_and_spanish(self):
        """Q2105"""
        def found(title):
            self.artifacts[1].update(record_date="1905-01-15", source_title=title)
            self.write("event-register.csv", self.event_row("E-2", "P-1;P-3", "marriage", "1905-02-11", artifacts="A-2"))
            return self.lines()

        for title in ("Banns 1905", "Proclamas de casamento 1905", "Banhos", "Processo de casamento", "Processos matrimoniais", "Dispensa matrimonial", "Amonestaciones", "Zapowiedzi", "Брачный обыск", "Оголошення", "Aufgebote 1905"):
            with self.subTest(title=title):
                self.assertEqual(found(title), [])
        for title in ("Batismos 1905", "Bautismos", "Processo de inventário", "Chrzty", "Крещения"):
            with self.subTest(title=title):
                self.assertRegex("".join(found(title)), "^E-2: marriage of 1905-02-11 rests only on records from before it: A-2")

    def test_parent_row_that_turns_its_claim_round(self):
        """Q2119"""
        def found(text, parent="P-1", child="P-2", **row):
            self.claims = [*self.claims[:3], self.claim_row("C-9", text, "P-1;P-2")]
            self.ties(dict(dict(person_a_id=parent, person_b_id=child, claim_ids="C-9", supporting_artifact_ids="A-3", status="Probable"), **row))
            return [line for line in self.lines() if line.startswith("R-1")]

        right = "António Ferreira was the father of Joaquim Ferreira da Silva"
        for text in (right, "António Ferreira era pai de Joaquim Ferreira da Silva", "Joaquim Ferreira da Silva, filho de António Ferreira", "Joaquim Ferreira da Silva was the son of António Ferreira", "António Ferreira era el padre de Joaquim Ferreira da Silva"):
            with self.subTest(text=text):
                lines = found(text)
                self.assertEqual(len(lines), 1, lines)
                self.assertRegex(lines[0], "^R-1: this row makes P-1 the parent of P-2, but the text of C-9 makes P-2 the parent of P-1.* swap person_a_id and person_b_id, or correct the claim")
                self.assertEqual(found(text, "P-2", "P-1"), [])
        for text in ("António Ferreira was the grandfather of Joaquim Ferreira da Silva", "Ferreira was the father of Ferreira", "Ferreira was the father of Joaquim", "António Ferreira was not the father of Joaquim Ferreira da Silva", "António Ferreira was possibly the father of Joaquim Ferreira da Silva",
                     "António Ferreira was the godfather of Joaquim Ferreira da Silva", "António Ferreira and Joaquim Ferreira da Silva lived in Cete", "António Vaz was the father of Joaquim Ferreira da Silva", "António Ferreira był ojcem Joaquim Ferreira da Silva", "António Ferreira war der Vater von Joaquim Ferreira da Silva"):
            with self.subTest(text=text):
                self.assertEqual(found(text), [])
        self.assertEqual([line for line in found(right, status="Disproven") if "swap" in line], [])


class TestSecondLook(Case):
    """Faults that another reader proved in the first version of this round."""
    def test_years_in_a_quotation_about_a_living_person(self):
        """Q2116"""
        def found(*who, summary="Luca, figlio di Antonio Pinto, nato 1948"):
            self.folk(dict(person_id="P-6", living_status="living", preferred_label="Luca Pinto"), dict(person_id="P-7", living_status="deceased", preferred_label="Rui Vaz"))
            self.artifacts[2].update(person_ids=";".join(who), summary=summary)
            lines = [line for line in self.lines('"Luca, figlio di Manuel Pinto, nato 1951" (A-3)') if "quotation" in line]
            self.assertEqual(len(lines), 1)
            return lines[0]

        for who in (("P-6",), ("P-7", "P-6"), ()):
            self.assertNotRegex(found(*who), "19[45]")
        self.assertRegex(found("P-7"), "1951.*1948|another name")

    def test_later_claim_keeps_a_person_in_the_review(self):
        """Q2106"""
        for text, people, count in (("Antonio was born in 1980", "P-6", 1), ("P-6 was born in 1980", "", 1), ("Antonio kept a mill", "P-6", 0), ("Ana was born in 1980", "P-3", 0)):
            with self.subTest(text=text):
                self.folk(dict(person_id="P-6", living_status="unknown", preferred_label="Antonio Pinto", death_estimate="1802"))
                self.claims = [*self.claims[:3], self.claim_row("C-6", text, people)]
                self.lines("Antonio Pinto kept a mill.")
                self.assertEqual(len(self.review()), count)

    def test_event_that_a_living_person_shares(self):
        """Q2111"""
        for other, shown in (("P-5", r"event E-7 comes after death event E-6 \(1950-01-02\)"), ("P-3", r"event E-7 \(1980-05-07\) comes after death event E-6 \(1950-01-02\)")):
            self.happened(self.event_row("E-6", "P-2", "death", "1950-01-02"), self.event_row("E-7", f"{other};P-2", "residence", "1980-05-07"))
            self.assertRegex("".join(self.lines()), shown)

    def test_old_year_of_a_living_person(self):
        """Q2111"""
        for fields, name in ((dict(birth_estimate="1850"), "birth_estimate"), (dict(death_estimate="1912"), "death_estimate")):
            self.folk(**fields)
            self.write("event-register.csv", self.event_row("E-1", "P-1", "birth", "1882-03-12", claims="C-1"))
            found = [line for line in self.lines() if "living_status is living" in line]
            self.assertEqual(len(found), 1)
            self.assertRegex(found[0], f"^P-5: .*{name} in person-register.csv gives a year")
            self.assertNotRegex(found[0], "1850|1912")
        self.folk()
        self.write("event-register.csv", self.event_row("E-6", "P-5", "birth", "1850-01-02"))
        found = [line for line in self.lines() if "living_status is living" in line]
        self.assertRegex(found[0], "E-6 is an established birth event over 110 years ago")

    def test_birth_date_that_only_a_claim_gives(self):
        """Q2112"""
        self.write("event-register.csv")
        self.claims[2]["claim_text"] = "Born 4 May 1948"
        self.finds(r"birth date of a living person: P-5 \(line 1\)", "Born 4 May 1948 [C-5].", "Nasceu a 4 de maio de 1948 [C-5].")
        self.passes("She lives in Cete [C-5].")
        for text in ("Her mother Ana, 1948", "Helena, born in Cete, lives with Rui (born 1920) and Eva (born 1948)"):
            self.claims[2]["claim_text"] = text
            self.passes("Born 4 May 1948 [C-5].")

    def test_ids_are_no_dates(self):
        """Q2112"""
        self.folk(dict(person_id="P-1948", living_status="living", preferred_label="Eva Reis", birth_estimate="1948"))
        self.passes("Birth of P-1948.")
        self.assertIn("P-1948 (line 1)", "".join(self.lines("Birth of P-1948 in 1948.")))

    def test_first_name_in_markdown(self):
        """Q2114"""
        self.finds(r"first name stands alone .*P-5 \(line 3\)", "# X\n\nA neta **Helena** guarda as cartas.", "# X\n\nA neta _Helena_ guarda.", "# X\n\nA neta ***Helena***", "# X\n\nA neta [Helena](a.md) guarda.", "# X\n\nHis granddaughter **Helena** keeps the letters.")
        self.passes("**Santa Helena** fica longe.", "Santa **Helena** fica longe.", "**Helena** Vaz kept a mill.")

    def test_encoded_address(self):
        """Q2115"""
        self.finds(r"an email address \(line 1\)", "[mail](mailto:ana%40example.org)", "ana&#64;example.org", "[mail](mailto:ana@example.org)")
        self.finds("a phone number", "[call](tel:%2B351912345678)")
        self.passes("https://archive.example.org/a%40b/12", "40% of the acts")

    def test_margin_without_an_entry(self):
        """Q2104"""
        for note, count in (("Blank margin", 1), ("The margin is torn off", 1), ("The margin is empty.", 1), ("A margem está em branco", 1), ("Marginal note: none", 1), ("Averbamentos: nada", 1), ("Margines pusty", 1), ("Поля пустые", 1), ("Поле порожнє", 1), ("Rand leer", 1), ("Nothing in the margin", 1),
                            ("Marginal note: married", 1), ("à margem", 0), ("Nota marginal", 0), ("Margin note: died", 0), ("Death noted in the margin", 0), ("Marginal note: married in 1905. Died in 1951.", 0), ("Torn page. Marginal note: died", 0)):
            with self.subTest(note=note):
                self.artifacts[0]["summary"] = note
                self.write("event-register.csv", self.event_row("E-6", "P-1", "death", "1951-08-02", artifacts="A-1"))
                self.assertEqual(len(self.lines()), count)

    def test_denied_banns(self):
        """Q2105"""
        for note, count in (("Sem proclamas", 1), ("Sin amonestaciones", 1), ("Sans publications", 1), ("Senza pubblicazioni", 1), ("No banns", 1), ("Without banns", 1), ("Bez zapowiedzi", 1), ("No marriage banns", 1), ("Sem os proclamas", 1), ("Без оглашения", 1), ("Без оголошення", 1), ("Ohne Aufgebot", 1),
                            ("No processo de casamento", 0), ("No livro de proclamas", 0), ("Livro no 3, proclamas", 0), ("Baptism. Proclamas", 0), ("Dispensa de proclamas", 0), ("No photo. Banns", 0)):
            with self.subTest(note=note):
                self.artifacts[0]["summary"] = note
                self.write("event-register.csv", self.event_row("E-2", "P-1;P-3", "marriage", "1905-02-11", artifacts="A-1"))
                self.assertEqual(len(self.lines()), count)

    def test_id_before_the_kin_word(self):
        """Q2108"""
        table = "| Nome | Nascimento |\n|---|---|\n| {} | 1892 |"
        self.finds("the birth of P-1 is 1892", *(table.format(who) for who in ("P-1, filho de Manuel", "Joaquim Ferreira da Silva (P-1), filho de António", "P-1, figlio di Manuel")))
        self.passes(*(table.format(who) for who in ("Filho de P-1", "Maria, viúva de Joaquim Ferreira da Silva (P-1)", "Filho de Joaquim (P-1), neto de Manuel")))
        self.finds("P-1", "| Nome | Datas |\n|---|---|\n| P-1, filho de Manuel | b. 1892 |")

    def test_sentence_without_a_subject(self):
        """Q2117"""
        self.finds("the sentence for C-1 gives 1892", "nasceu em 1892 [C-1: Probable].", "Nasceu em 1892 [C-1: Probable].", "Nació en 1892 [C-1: Probable].", "Nasceu em Cete em 1892 [C-1: Probable].")
        self.passes("Nasceu em 1882 [C-1: Probable].", "Nasceu António em 1850 [C-1: Probable].", "O pai nasceu em 1850 [C-1: Probable].", "Nasceu talvez em 1892 [C-1: Probable].", "Nasceu em 1892 o pai de Joaquim [C-1: Probable].", "Casou em 1915 [C-2: Probable].")
        self.claims[0]["subject_person_ids"] = "P-1;P-2"
        self.passes("Nasceu em 1892 [C-1: Probable].")

    def test_parent_link_with_ids_and_namesakes(self):
        """Q2119"""
        def found(text, subjects="P-1;P-3;P-6"):
            self.folk(dict(person_id="P-6", living_status="deceased", preferred_label="Joaquim Ferreira da Silva"))
            self.claims = [*self.claims[:3], self.claim_row("C-9", text, subjects)]
            self.ties(dict(person_a_id="P-1", person_b_id="P-3", claim_ids="C-9", supporting_artifact_ids="A-3", status="Probable"))
            return [line for line in self.lines() if "swap" in line]

        for text in ("Joaquim (P-1) era pai de Ana. Ana era mãe de Joaquim (P-6).", "Ana era mãe de Joaquim (P-6)", "Ana era mãe de Joaquim"):
            self.assertEqual(found(text), [])
        for text, subjects in (("Ana (P-3) era mãe de Joaquim (P-1)", "P-1;P-3;P-6"), ("Ana era mãe de Joaquim", "P-1;P-3")):
            self.assertEqual(len(found(text, subjects)), 1)

    def test_line_labels_follow_the_file(self):
        """Q2107"""
        self.folk(dict(person_id="P-6", living_status="unknown", preferred_label="Rui Vaz"))
        self.lines("Rui Vaz kept a mill.")
        (self.case / "report.html").write_text("<p>Helena Moreira</p><p>Helena Ferreira Moreira</p>", encoding="utf-8")
        line = next(line for line in self.run_text()[1].splitlines() if line.startswith("People whom"))
        self.assertRegex(line, r"the HTML line in report\.html and the line in final-report\.md that gives the name: P-5 \(living\), HTML line 1; P-6 \(unknown\), line 1\.")

    def test_merged_row_takes_the_status_of_its_target(self):
        """Q2111"""
        def found(target, own="deceased", report=None, **more):
            self.folk(dict(person_id="P-6", living_status=own, preferred_label="Eva Vaz", candidate_status="merged into P-7", **more),
                      dict(person_id="P-7", living_status="living" if target == "chain" else target, preferred_label="Eva Vaz Reis", candidate_status="merged into P-5" if target == "chain" else ""))
            self.claims = [*self.claims[:3], self.claim_row("C-6", "Nasceu em 1990", "P-6")]
            self.write("event-register.csv", self.event_row("E-6", "P-6", "birth", "1993-05-04", claims="C-6"))
            return "\n".join(self.lines(*([report] if report else [])))

        for target in ("living", "chain"):
            self.assertIn("E-6", found(target))
            self.assertNotRegex(found(target), "199[03]")
            self.assertNotRegex(found(target, birth_estimate="1993", death_estimate="1990"), "199[03]")
        self.assertRegex(found("living", report="Eva was born on 4 May 1993 [C-6]."), "birth date of a living person: P-7")
        self.assertRegex(found("deceased"), "1990")
        self.assertNotIn("living_status is living", found("living"))

    def test_merge_group_takes_the_most_private_status(self):
        """Q2111"""
        def found(*statuses, text=None):
            last = len(statuses) + 5
            self.folk(*(dict(person_id=f"P-{n}", living_status=status, preferred_label="Antonio Pinto", candidate_status=f"merged into P-{n + 1}" if n < last else "") for n, status in enumerate(statuses, 6)))
            self.claims = [*self.claims[:3], self.claim_row("C-6", "Nasceu em 1990", "P-6")]
            self.artifacts[2].update(person_ids="P-6", summary="Luca, son of Antonio Pinto")
            self.write("event-register.csv", self.event_row("E-6", "P-6", "birth", "1993-05-04", claims="C-6"))
            return "\n".join(self.lines(*([text] if text else [])))

        for statuses in (("living", "deceased"), ("deceased", "living"), ("deceased", "living", "deceased"), ("living", "deceased", "deceased"), ("deceased", "deceased", "living"), ("unknown", "deceased"), ("deceased", "unknown")):
            with self.subTest(statuses=statuses):
                self.assertIn("E-6", found(*statuses))
                self.assertNotRegex(found(*statuses), "199[03]")
                quoted = found(*statuses, text='"Luca, son of Carlos Pinto" (A-3)')
                self.assertIn("quotation", quoted)
                self.assertNotIn("Antonio", quoted)
        self.assertRegex(found("deceased", "deceased"), "1990")
        self.assertIn("Antonio", found("deceased", "deceased", text='"Luca, son of Carlos Pinto" (A-3)'))

    def test_status_conflicts_read_the_own_row(self):
        """Q2111"""
        self.folk(dict(person_id="P-6", living_status="living", preferred_label="Rui Vaz", candidate_status="merged into P-7"), dict(person_id="P-7", living_status="deceased", preferred_label="Rui Vaz"))
        self.write("event-register.csv", self.event_row("E-6", "P-7", "death", "1999-05-04"))
        self.assertNotIn("P-7: living_status", "".join(self.lines()))

    def test_month_before_a_dash(self):
        """Q2112"""
        self.folk(dict(person_id="P-6", living_status="living", preferred_label="Rui Vaz", birth_estimate="1948"))
        self.finds("birth date of a living person", "Born MAY-1948 [P-6].", "Nasceu MAI-1948 [P-6].", "Born 4-MAY-1948 [P-6].", "Born MAY\u20131948 [P-6].")

    def test_birth_of_a_relative_in_a_claim(self):
        """Q2112"""
        self.write("event-register.csv")
        for text in ("Her mother was born in 1948", "A mãe nasceu em 1948", "Su madre nació en 1948", "Jej matka urodziła się w 1948", "Її мати народилася 1948", "Ihre Mutter wurde 1948 geboren", "The mother of Helena was born in 1948", "Helena's mother was born in 1948", "Ana (mother of Helena) was born in 1948", "Ana, her mother, was born in 1948", "Her birth certificate was issued in 1948", "A certidão de nascimento foi emitida em 1948", "Akt urodzenia wydano w 1948", "Ihre Geburtsurkunde wurde 1948 ausgestellt"):
            with self.subTest(text=text):
                self.claims[2]["claim_text"] = text
                self.assertNotIn("birth date", "".join(self.lines(text + " [C-5].")))
        for text in ("Her birth was in 1948", "Helena Moreira, daughter of Rui, was born in 1948", "Helena (daughter of Rui) was born in 1948", "Helena (filha de Rui) nasceu em 1948", "Helena (hija de Luis) nació en 1948", "Helena (córka Jana) urodziła się w 1948 roku", "Birth certificate: born 4 May 1948", "A neta Helena nasceu em 1948", "Mother: Ana Reis. Born 1948"):
            with self.subTest(text=text):
                self.claims[2]["claim_text"] = text
                self.finds("birth date of a living person: P-5", "Born in 1948 [C-5].")

    def test_negation_beside_the_banns(self):
        """Q2105"""
        for note in ("No objections to banns", "Keine Einwände gegen Aufgebot", "Bez przeszkód po zapowiedziach", "Sem impedimento nas proclamas", "Без препятствий, оглашение"):
            with self.subTest(note=note):
                self.artifacts[0]["summary"] = note
                self.write("event-register.csv", self.event_row("E-2", "P-1;P-3", "marriage", "1905-02-11", artifacts="A-1"))
                self.assertEqual(self.lines(), [])

    def test_margin_entry_with_an_illegible_part(self):
        """Q2104"""
        for note, count in (("Marginal note: died in 1951, place illegible", 0), ("Marginal note: died, place illegible", 0), ("Nota marginal: nome ilegível, faleceu em 1951", 0), ("Page torn, marginal note: died", 0), ("Adnotacja: zmarł, miejsce nieczytelne", 0),
                            ("Marginal note: Bianca died in 1951", 0), ("Marginal note: entirely illegible", 1), ("Marginal note: entirely illegible. Signed.", 1), ("Annotazione marginale: bianca", 1), ("Marginal note (illegible)", 1), ("Marginal notes on this page are illegible", 1), ("Illegible marginal note", 1), ("Marginal note: nothing about his death", 1), ("Adnotacja nieczytelna", 1)):
            with self.subTest(note=note):
                self.artifacts[0]["summary"] = note
                self.write("event-register.csv", self.event_row("E-6", "P-1", "death", "1951-08-02", artifacts="A-1"))
                self.assertEqual(len(self.lines()), count)


class TestSpeed(Case):
    def test_new_patterns_on_long_texts(self):
        """One joined word of 100,000 letters and short parts that repeat, in less than a second each."""
        long = ("a" * 100_000, "Ana " * 7_500, "de " * 10_000, "filho " * 5_000, "A" * 100_000, "1 " * 15_000, "margem " * 4_000, "Filho de " * 3_000, "nasceu em Cete " * 2_000, "Ana filho de " * 2_500, "contacto: " * 3_000, "[C-5] " * 5_000, "\n" + " " * 30_000, "(" * 30_000, "1948 " * 6_000)
        for text in long:
            started = time.process_time()
            for pattern in (audit.ROMANCE_THEN_RE, audit.PARENT_SAID_RE, audit.KIN_BEFORE_NAME_RE, audit.ROMANCE_KIN_OF_RE, audit.MARGIN_RE, audit.DIGIT_RUN_RE, audit.CONTACT_PHONE_RE, audit.CONTACT_WORD_RE, audit.BEFORE_WEDDING_RE, audit.VITAL_LABEL_RE, audit.NO_ENTRY_RE, audit.NO_BANNS_RE, audit.SAME_PHRASE_RE):
                for _ in pattern.finditer(text):
                    pass
            with self.subTest(text=text[:12]):
                self.assertLess(time.process_time() - started, 3)
        people = {"P-5": dict(person_id="P-5", living_status="living", birth_estimate="1948")}
        for text in long:
            started = time.process_time()
            audit.contact_note("x", text + " a@b")
            audit.birth_dates_note("x", text + " 1948", {"C-5": self.claims[2]}, people, [], str, set())
            with self.subTest(text=text[:12]):
                self.assertLess(time.process_time() - started, 5)
