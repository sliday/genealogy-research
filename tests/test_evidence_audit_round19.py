"""Audit fictional registers and research notes for the nineteenth review."""
import csv
import io
import json
import re
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

from scripts import evidence_audit as audit
from tests.test_evidence_audit_round17 import Case as BaseCase


class Case(BaseCase):
    def found(self, *claims):
        """Return the warnings and the notes of a case without errors."""
        errors, warnings = self.check(*claims)
        self.assertEqual(errors, [])
        return warnings + self.notes()


class TestState(Case):
    def start(self, question=""):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        case = Path(folder.name) / "new"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(audit.main(["--init", "--case-dir", str(case), *(["--research-question", question] if question else [])]), 0)
        return case

    def test_question_at_the_top_of_the_sheet(self):
        """Q1764"""
        question = "Who were the parents of Jan Roe of Mill?"
        case = self.start(question)
        state = case / "research-state.md"
        self.assertIn(f"# Research State\n\n## Question\n{question}\n\n## Verification Queue\n", state.read_text(encoding="utf-8"))
        self.assertIn(f'research_question: "{question}"', (case / "case-intake.yaml").read_text(encoding="utf-8"))
        self.assertIn("# Research State\n\n## Question\n\n\n## Verification Queue\n", (self.start() / "research-state.md").read_text(encoding="utf-8"))
        self.assertIn("## Question\nКто  родители? # И где?\n\n## Ver".replace("  ", " "),
                      (self.start("Кто\nродители?\n# И где?") / "research-state.md").read_text(encoding="utf-8"))
        state.write_text("# Mine\n", encoding="utf-8")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(audit.init_case(case, "Another question?"), 0)
        self.assertEqual(state.read_text(encoding="utf-8"), "# Mine\n")

    def test_sections_for_answers_and_replies(self):
        """The guide has these two sections, and the setup file follows the guide."""
        text = (self.start() / "research-state.md").read_text(encoding="utf-8")
        self.assertLess(text.index("## Open Questions for User"), text.index("## Answers and Decisions"))
        self.assertLess(text.index("## Answers and Decisions"), text.index("## Waiting For"))
        self.assertLess(text.index("## Waiting For"), text.index("## Resume Point"))

    def state(self, text):
        (self.case / "research-state.md").write_text(text, encoding="utf-8")

    def test_unknown_id_and_chat_mark(self):
        """Q1833"""
        claim = dict(self.claim, claim_id="C-0001")
        self.state("# Research State\n\nNext: check C-0099 for P-1. Ana was born 1879 【1†source】.\n")
        self.quiet(claim)
        found = self.notes()
        self.assertEqual(len(found), 2, found)
        self.assertRegex(found[0], r"^research-state\.md: C-0099 \(line 3\) stands in no register\. ")
        self.assertRegex(found[1], r"^research-state\.md: an AI chat left citation marks .*: line 3 \(kind 【1†source】\)\. ")
        self.assertEqual(self.run_text("--strict")[0], 0)
        self.state("a\nC-0098\n\nC-0099 and C-0098\nciteturn0search1\n")
        self.quiet(claim)
        self.assertIn("C-0098 (line 2), C-0099 (line 4) stand in no register", self.notes()[0])
        self.assertIn("line 5 (kind turn0search1)", self.notes()[1])

    def test_quiet_state(self):
        """Q1833"""
        claim = dict(self.claim, claim_id="C-0001")
        self.silent(claim)  # The file of the setup.
        for text in ("Check C-0001 and P-1, A-2.", "Call number C-1879 in the state archive.", "Microfilm C-9956 is blocked.", "The next claim ID is C-0100.",
                     "Next free ID: C-0100", "```\nC-0099 【1†source】\n```", "<!-- C-0099 -->", "See https://example.org/C-0099", "Zespół 12, sygn. C-1879", "Kirchenbuch 1879", "Это C-0001.",
                     "Turn 3 pages", ""):
            with self.subTest(text=text):
                self.state(text + "\n")
                self.silent(claim)


    def test_next_free_ids(self):
        """Q1833: a line with the next free IDs names IDs that no row holds yet."""
        claim = self.claim = dict(self.claim, claim_id="C-0001")
        for text in ("Next free IDs: C-0012, A-0034", "Next claim: C-0013", "Next available ID: C-0014", "Next free: C-0018", "Следующий ID: C-0016", "Next ID: C-0015, A-0034", "Next claim ID → C-0021",
                     "Use C-0017 for the next claim.", "Następny wolny numer: C-0020", "IDs in use: C-0001; next C-0002", "Next: claim C-0013", "Próximo ID livre: C-0013", "Nächste freie Nummer: C-0013"):
            with self.subTest(text=text):
                self.state(text + "\n")
                self.silent(claim)
        for text, line in (("Check C-0099.", 1), ("Next ID: C-0099\nCheck C-0099.", 2), ("Next: ask about C-0099", 1), ("Next steps: read C-0099", 1), ("Next step is C-0099", 1), ("The text of C-0099", 1)):
            with self.subTest(text=text):
                self.state(text + "\n")
                self.note(rf"^research-state\.md: C-0099 \(line {line}\) stands in no register\.")
        for text in ("## Next free IDs\n- Claim: C-0013\n- Artifact: A-0034", "| Register | Next ID |\n|---|---|\n| claims | C-0013 |", "Next free IDs:\n\n- C-0013\n- A-0034", "Kolejny numer: C-0013",
                     "C-0013 was a duplicate, merged into C-0001 and deleted.", "C-0013 usunięto, scalone z C-0001", "C-0013 удалён", "IDs start again at C-0013."):
            with self.subTest(text=text):
                self.state(text + "\n")
                self.silent(claim)
        for text, line in (("Следующий шаг: проверить C-0099", 1), ("Następny krok: sprawdzić C-0099", 1), ("Próximo passo: ler C-0099", 1), ("Siguiente paso: leer C-0099", 1), ("Nächster Schritt: C-0099 prüfen", 1),
                           ("## Next free IDs\n- C-0100\n## Work\n- C-0099", 4), ("## Next steps\n- C-0099", 2), ("| Next ID |\n|---|\n| C-0100 |\n\nRead C-0099", 5), ("The draft was deleted. Check C-0099", 1), ("The marriage proof was removed from C-0099.", 1), ("Page 4 was skipped in C-0099", 1), ("Next: C-0099 needs a second record.", 1),
                           ("C-0099 lacks proof, the scan was removed", 1), ("C-0013 replaced by C-0099", 1), ("Number of children free text, see C-0099", 1),
                           ("Next free IDs:\n- C-0100\nRead C-0099", 3)):
            with self.subTest(text=text):
                self.state(text + "\n")
                self.note(rf"^research-state\.md: C-0099 \(line {line}\) stands in no register\.")
        self.claim = dict(claim, claim_id="C-1")
        self.state("Print it on A-4 paper. C-14 dating. A P-51 aircraft. A C-130.\n")
        self.silent(self.claim)
        self.claim = dict(claim, claim_id="C-0009")
        self.state("Next free ID: C-0008\n")
        self.note(r"^research-state\.md: C-0008 \(line 1\) stands")


class TestRecords(Case):
    def test_unreadable_in_other_languages(self):
        """Q1828"""
        first, second = self.artifacts[:2]
        for word in ("illegible", "ilegível", "ilegi\u0301vel", "ilegible", "Nieczytelny", "nieczytelna", "unleserlich", "нечитаемо", "нечитаемый", "нечитабельно", "illisible", "illeggibile", "not readable",
                     "нерозбірливо"):
            with self.subTest(word=word):
                first["legibility"] = second["legibility"] = word
                self.one("^C-1: status 'Proven' has no direct original.*A-1, A-2: legibility says that nobody can read the record")
                second["legibility"] = "clear"
                self.silent()
        for word in ("clear", "partial", "legível", "legible", "czytelny", "leserlich", "читаемо", "partly illegible", "read", "unread", "not read", "not_read", "unread margin", ""):
            with self.subTest(word=word):
                first["legibility"] = second["legibility"] = word
                self.silent()

    def test_path_that_opens_only_in_a_chat(self):
        """Q1831"""
        first, second = self.artifacts[:2]
        for path in ("sandbox:/mnt/data/birth.jpg", "/mnt/data/birth.jpg", "blob:https://www.example.org/abc", "about:blank", "Sandbox:/mnt/data/akt 5.jpg", "file:///mnt/data/birth.jpg"):
            with self.subTest(path=path):
                first["source_url_or_path"] = path
                text = self.one("^A-1: source_url_or_path opens only inside one AI chat or one browser tab, and C-1 rests on it\\. Save the file in sources/ and write its path")
                self.assertNotIn(path, text)
        second["source_url_or_path"] = "blob:https://www.example.org/abd"
        self.one("^A-1, A-2: .* and C-1 rests on them")
        first["archival_reference"] = second["archival_reference"] = ""
        self.assertIn("official-extract record with provenance & locator", str(self.check()))

    def test_quiet_paths(self):
        """Q1831"""
        first = self.artifacts[0]
        for path in ("https://www.example.org/mnt/data/1.jpg", "sources/blob.txt", "album, box 2", "sandbox village register", "mnt/data/1.jpg", "https://example.org/about:blank"):
            with self.subTest(path=path):
                first["source_url_or_path"] = path
                self.quiet()
        first["source_url_or_path"] = "/mnt/data/birth.jpg"
        self.quiet(dict(self.claim, artifact_ids="A-2;A-3"))
        self.quiet(dict(self.claim, status="Possible"))
        first["access_notes"] = "scan=sources/birth.jpg"
        (self.case / "sources/birth.jpg").write_bytes(b"scan")
        self.quiet()


class TestEvents(Case):
    def said(self, word):
        self.events(("P-1", "birth", "1875", "", "1875"), ("P-1", word, "1870", "", "1870"))
        return [line for line in self.found() if "out of the date checks" in line]

    def test_longer_event_types(self):
        """Q1824"""
        for use, words in (
                ("birth", ("birth/baptism", "birth and baptism", "Birth record", "birth certificate", "akt urodzenia", "assento de nascimento", "Geburtsurkunde", "acte de naissance", "свидетельство о рождении")),
                ("death", ("death certificate", "killed in action", "assento de óbito", "akt zgonu", "погиб", "poległ", "Sterbeurkunde", "acta de defunción", "свидетельство о смерти", "death/burial",
                           "свідоцтво про смерть", "gefallen", "zginął", "загинув")),
                ("baptism", ("akt chrztu", "Taufeintrag", "baptism record")), ("marriage", ("akt ślubu", "Heiratsurkunde", "marriage certificate")), ("burial", ("burial record",))):
            for word in words:
                with self.subTest(word=word):
                    found = self.said(word)
                    self.assertEqual(len(found), 1, found)
                    advice = f"If the date is the day of the {use}, write {use}. If it is the day of issue, keep the type. See row 3" if word.casefold() in audit.RECORD_NAMES else f"Write {use}"
                    self.assertTrue(found[0].startswith(f"E-2: event_type {word!r} keeps this event out of the date checks. {advice}"), found[0])
        self.assertIn("Write birth, and give the baptism a row of its own. See row 3", self.said("birth/baptism")[0])

    def test_certificate_is_a_question(self):
        """Q1824: the date of a certificate can be the day of its issue."""
        for word in ("birth certificate", "death certificate", "marriage certificate", "akt zgonu"):
            with self.subTest(word=word):
                self.events(("P-1", "birth", "1850", "", "1850"), ("P-1", word, "1921", "", "1921"))
                self.quiet()
                self.assertEqual(len([line for line in self.notes() if "day of issue, keep the type" in line]), 1)
        self.events(("P-1", "killed", "1914", "", "1914"))
        self.one("^E-1: event_type 'killed' .* Write death\\.")

    def test_quiet_event_types(self):
        """Q1824"""
        for word in ("birth", "birth (civil register)", "stillbirth", "baptism of child", "residence", "military service", "death of wife", "birth and move", "census/residence", "akt notarialny",
                     "marriage and death of wife", "service record", "wounded in action", "Urkunde", "свидетельство", "присяга", "and", "/", "birth/"):
            with self.subTest(word=word):
                self.assertEqual(self.said(word), [])


class TestTies(Case):
    def test_people_who_left_the_tree(self):
        """Q1829"""
        def state(word):
            self.people(dict(person_id="P-1", living_status="deceased", candidate_status=word), dict(person_id="P-2", living_status="deceased"))
            self.ties({})
        for word in ("excluded", "excluído", "exclui\u0301da", "excluido", "Rejeitado", "descartado", "descartada", "rechazado", "exclu", "rejetée", "écarté", "excluído: outra aldeia"):
            with self.subTest(word=word):
                state(word)
                self.one(r"^R-1: names P-1 \(excluded\)")
        for word in ("não excluído", "not excluded", "candidate", "", "no descartado", "exclusive", "not the same person", "different person", "a different person", "Different person: cousin, keep in the tree", "not a different person", "not the same person as P-2", "nie wykluczony", "différent"):
            with self.subTest(word=word):
                state(word)
                self.assertFalse([line for line in self.found() if "(excluded)" in line])

    def test_record_about_another_person(self):
        """Q1829: the words reject an artifact, but not a person."""
        for word in ("not the same person", "Different person: about the uncle", "excluído"):
            with self.subTest(word=word):
                self.artifacts[0]["status"] = word
                self.assertRegex(str(self.check()[1]), "C-1: rests on A-1, whose status in artifact-register.csv is rejected or excluded")

    def test_biological_in_another_language(self):
        """Q1830"""
        for word in ("biologiczny", "biológico", "biológica", "leiblich", "кровное", "genetic", "Biologisch", "biologique", "біологічний"):
            with self.subTest(word=word):
                self.ties(dict(biological_legal_household=word))
                self.note(rf"^R-1: biological_legal_household says {word.casefold()}, so the parent checks skip this link\. Write biological\. See row 2 of relationship-register\.csv\.$")
        self.ties(dict(biological_legal_household="leiblich"), dict(biological_legal_household="biologiczny", person_b_id="P-3"), dict(person_b_id="P-4"))
        self.note(r"^R-1, R-2: biological_legal_household says leiblich, biologiczny, so the parent checks skip these links\. .* See rows 2, 3 of")
        for word in ("biological", "adoptive", "step", "legal", "household", "", "birth", "adopcyjny", "unknown", "biologist Jan Mill"):
            with self.subTest(word=word):
                self.ties(dict(biological_legal_household=word))
                self.silent()
        self.ties(dict(biological_legal_household="leiblich", status="Possible"))
        self.silent()


class TestActions(Case):
    def open(self, *claims):
        self.assertEqual(self.check(*claims)[0], [])
        return next((line for line in self.run_text()[1].splitlines() if line.startswith("Open next actions")), "")

    def claims(self, *actions, **more):
        return [dict(dict(claim_id=f"C-{n}", claim_text="Ada was born", status="Unresolved", subject_person_ids="P-1", next_action=action), **more) for n, action in enumerate(actions, 1)]

    def test_open_next_actions(self):
        """Q1832"""
        end = ". Read them in the column next_action of claims-register.csv."
        self.assertEqual(self.open(*self.claims("Ask the Braga archive\nfor the 1879 book")), "Open next actions: 1 (C-1)" + end)
        for grade in ("Possible", "Probable", "unresolved"):
            self.assertIn("(C-1)", self.open(*self.claims("Ask", status=grade)))
        self.assertEqual(self.open(*self.claims(*(f"Read book {n}" for n in range(1, 9)))), "Open next actions: 8 (C-1, C-2, C-3, C-4, C-5 and 3 more)" + end)
        self.assertEqual(json.loads(self.run_text("--json")[1])["summary"]["open_next_actions"][7], {"claim_id": "C-8", "status": "Unresolved"})
        for action, more in (("Ask", dict(status="Disproven")), ("Ask", dict(status="Contradicted")), *((action, {}) for action in (
                "", "-", "none", "brak", "нет", "TBD", "done", "none needed", "No further action.", "Nothing to do", "No action required", "nic do zrobienia", "Ничего не нужно", "нічого не потрібно",
                "nichts zu tun", "Keine weiteren Maßnahmen", "nada a fazer", "nada que hacer", "rien à faire", "Aucune action"))):
            with self.subTest(action=action, more=more):
                self.assertEqual(self.open(*self.claims(action, **more)), "")
        for action in ("No further action until the archive answers", "Nothing to do before May, then order the film", "done with book 1, read book 2"):
            self.assertIn("(C-1)", self.open(*self.claims(action)))

    def test_no_text_of_a_next_action(self):
        """Q1832: no filter finds each living name and each password, so no text is shown."""
        self.people(dict(person_id="P-1", living_status="deceased", preferred_label="Ada Mill"), dict(person_id="P-2", living_status="living", preferred_label="Zofia Berth"))
        for action in ("Photo with grandson Tom Reed, born 12.03.1994, Long Street 5", "see P-2 birth 1950", "Спросить Зофию Берт", "Password for Geni: abc123", "hasło do Geneteki: abc123", "Phone Zofia"):
            with self.subTest(action=action):
                self.assertIn("Open next actions: 1 (C-1).", self.open(*self.claims(action)))
                for text in (self.run_text()[1], self.run_text("--json")[1]):
                    for word in action.split():
                        if len(word) > 4:
                            self.assertNotIn(word, text)

    def test_password_with_the_name_of_its_site(self):
        """The site state hides a password also after the name of the site."""
        def hidden(text):
            return audit.PASSWORD_RE.sub(r"\g<word>\g<join>[hidden]", text)
        for text in ("Password for Geni: abc123", "hasło do Geneteki: abc123", "haslo do Geneteki = abc123", "пароль для сайта: abc123", "Passwort für Matricula: abc123", "mot de passe pour Geneanet : abc123",
                     "password (Geni): abc123", "password for https://www.geni.com: abc123", "Password for Geni is abc123", "contraseña de Geni: abc123", "password: abc123"):
            with self.subTest(text=text):
                self.assertNotIn("abc123", hidden(text))
        for text in ("A password is needed for Geni", "password for Geni: needed", "The password for Geni expired. Next: ask the archive", "Password reset for the site"):
            with self.subTest(text=text):
                self.assertEqual(hidden(text), text)


class TestParents(Case):
    def pair(self, *rows):
        self.ties({})
        self.events(*rows)
        return [line for line in self.found() if line.startswith("R-1:")]

    def test_baptism_for_a_birth(self):
        """Q1822"""
        young = self.pair(("P-1", "baptism", "1870", "", "1870"), ("P-2", "baptism", "1875", "", "1875"))
        self.assertEqual(len(young), 1, young)
        self.assertRegex(young[0], r"^R-1: baptism event E-1 of P-1 \(1870\) and baptism event E-2 of P-2 \(1875\) would make the parent under 14\. A baptism can come years after the birth\.")
        for first, second in (("birth", "baptism"), ("christening", "birth"), ("baptism", "christening")):
            with self.subTest(first=first, second=second):
                self.assertEqual(len(self.pair(("P-1", first, "1870", "", "1870"), ("P-2", second, "1875", "", "1875"))), 1)
        self.assertRegex(self.pair(("P-1", "baptism", "1880", "", "1880"), ("P-2", "baptism", "1875", "", "1875"))[0], "would put the birth of the parent after the child")
        self.assertRegex(self.pair(("P-1", "birth", "1870", "", "1870"), ("P-2", "birth", "1875", "", "1875"))[0], "^R-1: birth events give P-1 as born")

    def test_burial_for_a_death(self):
        """Q1822"""
        dead = self.pair(("P-1", "burial", "1870", "", "1870"), ("P-2", "baptism", "1875", "", "1875"))
        self.assertEqual(len(dead), 1, dead)
        self.assertRegex(dead[0], r"^R-1: baptism event E-2 of P-2 \(1875\) comes more than one year after burial event E-1 of P-1 \(1870\)\. A baptism can come years after the birth\.")
        self.assertEqual(len(self.pair(("P-1", "death", "1870", "", "1870"), ("P-2", "baptism", "1875", "", "1875"))), 1)
        # Two faults side by side: a parent too young and dead for years.
        self.assertEqual(len(self.pair(("P-1", "baptism", "1868", "", "1868"), ("P-1", "burial", "1870", "", "1870"), ("P-2", "baptism", "1875", "", "1875"))), 2)

    def test_advice_only_where_a_late_baptism_explains_the_gap(self):
        """Q1822: a late baptism of the child makes the child older."""
        def noted(notes_of, note, *rows):
            self.ties({})
            self.events(*rows)
            path = self.case / "event-register.csv"
            found = [dict(zip(audit.REGISTER_SCHEMAS[path.name], line)) for line in list(csv.reader(io.StringIO(path.read_text(encoding="utf-8"))))[1:]]
            found[notes_of]["notes"] = note
            self.write(path.name, *found)
            return [line for line in self.found() if line.startswith("R-1:")]
        born, parent, child, dead = (("P-1", "birth", "1870", "", "1870"), ("P-1", "baptism", "1870", "", "1870"), ("P-2", "baptism", "1875", "", "1875"), ("P-1", "burial", "1870", "", "1870"))
        self.assertNotIn("adult baptism", noted(0, "", born, child)[0])
        self.assertIn("write adult baptism in notes of E-1.", noted(0, "", parent, child)[0])
        self.assertIn("write adult baptism in notes of E-2.", noted(0, "", dead, child)[0])
        for rows, at, count in (((born, child), 1, 1), ((parent, child), 1, 1), ((parent, child), 0, 0), ((dead, child), 1, 0), ((dead, child), 0, 1)):
            with self.subTest(rows=rows, at=at):
                self.assertEqual(len(noted(at, "adult baptism", *rows)), count)
        for note in ("Father Piotr, lat 30, farmer", "Father Peter, aged 30", "ojciec lat 30", "отцу 30 лет", "Mother Eva, 30 years", "pai de 30 anos", "Vater 30 Jahre", "Not an adult baptism", "nie dorosły", "não adulto",
                     "adulterine child"):
            with self.subTest(note=note):
                self.assertEqual(len(noted(0, note, parent, child)), 1)
        for note in ("getauft im Alter von 24 Jahren", "batismo tardio", "baptême tardif", "bautismo tardío", "chrzest z opóźnieniem", "поздно крещён", "baptised at the age of twenty", "Aged 24",
                     "Father aged 50. Adult baptism", "com 24 anos", "Jan, son of Peter, aged 24", "not in the index; adult baptism"):
            with self.subTest(note=note):
                self.assertEqual(noted(0, note, parent, child), [])

    def test_no_dates_of_the_living(self):
        """Q1822, Q1823"""
        for status, shown in (("living", False), ("", False), ("deceased", True)):
            with self.subTest(status=status):
                self.people(*(dict(person_id=pid, living_status=status) for pid in ("P-1", "P-2", "P-3")))
                found = self.pair(("P-1", "baptism", "1985-03-07", "", "1985-03-07"), ("P-2", "baptism", "1995-04-09", "", "1995-04-09"), ("P-1;P-3", "marriage", "1996-04-09", "", "1996-04-09"))
                found += [line for line in self.found() if "marriage event E-3" in line and "adult baptism" in line]
                self.assertEqual(len(found), 2, found)
                for line in found:
                    self.assertEqual(bool(re.search(r"\d{4}", line)), shown, line)

    def test_quiet_rites(self):
        """Q1822"""
        for rows in (
                [("P-1", "baptism", "1850", "", "1850"), ("P-2", "baptism", "1875", "", "1875")],
                [("P-1", "baptism", "1861-03", "", "1861-03"), ("P-2", "baptism", "1875-04", "", "1875-04")],
                [("P-1", "burial", "1 May 1874", "", "1874-05-01"), ("P-2", "baptism", "1 March 1875", "", "1875-03-01")],
                [("P-1", "burial", "1874", "", "1874"), ("P-2", "baptism", "1875", "", "1875")],
                [("P-1", "burial", "1930", "", "1930"), ("P-2", "baptism", "1875", "", "1875")],
                [("P-1", "baptism", "1870", "", "1870", "Possible"), ("P-2", "baptism", "1875", "", "1875")],
                [("P-1", "baptism", "1870", "", "1870"), ("P-2", "baptism", "1875", "", "1875", "Possible")],
                [("P-1", "burial", "1870", "", "1870", "Possible"), ("P-2", "baptism", "1875", "", "1875")],
                [("P-1", "birth", "1850", "", "1850"), ("P-1", "baptism", "1870", "", "1870"), ("P-2", "baptism", "1875", "", "1875")],
                [("P-1", "death", "1930", "", "1930"), ("P-1", "burial", "1870", "", "1870"), ("P-2", "baptism", "1875", "", "1875")],
                [("P-1", "death", "1930", "", "1930", "Possible"), ("P-1", "burial", "1870", "", "1870"), ("P-2", "baptism", "1875", "", "1875")],
                [("P-1", "baptism", "before 1870", "", "1870"), ("P-2", "baptism", "1875", "", "1875")],
                [("P-1", "burial", "after 1870", "", "1870"), ("P-2", "baptism", "1875", "", "1875")],
                [("P-1;P-3", "baptism", "1870", "", "1870"), ("P-2", "baptism", "1875", "", "1875")],
                [("P-1", "baptism", "1800", "", "1800"), ("P-2", "baptism", "1875", "", "1875")]):
            with self.subTest(rows=rows):
                self.assertEqual(self.pair(*rows), [])
        self.ties(dict(biological_legal_household="adoptive"))
        self.assertEqual([line for line in self.found() if line.startswith("R-1:")], [])


class TestLives(Case):
    def life(self, *rows, **more):
        self.events(*rows)
        if more:
            path = self.case / "event-register.csv"
            rows = [dict(zip(audit.REGISTER_SCHEMAS[path.name], line)) for line in list(csv.reader(io.StringIO(path.read_text(encoding="utf-8"))))[1:]]
            rows[0].update(more)
            self.write(path.name, *rows)
        return [line for line in self.found() if line.startswith("P-1:")]

    def test_life_from_the_baptism(self):
        """Q1823"""
        for start, end in (("baptism", "burial"), ("christening", "death"), ("baptism", "cremation")):
            with self.subTest(start=start, end=end):
                found = self.life(("P-1", start, "1700", "", "1700"), ("P-1", end, "1870", "", "1870"))
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], rf"^P-1: {start} event E-1 \(1700\) and {end} event E-2 \(1870\) give a life of over 105 years\.")
        for year, said in (("1870", "comes before"), ("1880", "comes less than 14 years after")):
            with self.subTest(year=year):
                found = self.life(("P-1", "baptism", "1875", "", "1875"), ("P-1;P-2", "marriage", year, "", year))
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], rf"^P-1: marriage event E-2 \({year}\) {said} baptism event E-1 \(1875\)\. .*adult baptism in notes of E-1")
        # Two faults side by side.
        self.assertEqual(len(self.life(("P-1", "baptism", "1700", "", "1700"), ("P-1", "marriage", "1705", "", "1705"), ("P-1", "burial", "1870", "", "1870"))), 2)

    def test_quiet_lives(self):
        """Q1823"""
        for rows in (
                [("P-1", "baptism", "1800", "", "1800"), ("P-1", "burial", "1870", "", "1870")],
                [("P-1", "baptism", "1800", "", "1800"), ("P-1", "burial", "1905", "", "1905")],
                [("P-1", "baptism", "1850", "", "1850"), ("P-1", "marriage", "1875", "", "1875")],
                [("P-1", "birth", "1850", "", "1850"), ("P-1", "baptism", "1875", "", "1875"), ("P-1", "marriage", "1880", "", "1880")],
                [("P-1", "baptism", "1875", "", "1875", "Possible"), ("P-1", "marriage", "1880", "", "1880")],
                [("P-1", "baptism", "1875", "", "1875"), ("P-1", "marriage", "1880", "", "1880", "Possible")],
                [("P-1", "baptism", "before 1875", "", "1875"), ("P-1", "marriage", "1880", "", "1880")],
                [("P-1", "adult baptism", "1875", "", "1875"), ("P-1", "marriage", "1880", "", "1880")],
                [("P-1", "baptism (adult)", "1875", "", "1875"), ("P-1", "marriage", "1880", "", "1880")],
                [("P-1", "baptism", "1875", "", "1875"), ("P-2", "marriage", "1880", "", "1880")]):
            with self.subTest(rows=rows):
                self.assertEqual(self.life(*rows), [])
        rows = ("P-1", "baptism", "1875", "", "1875"), ("P-1", "marriage", "1880", "", "1880")
        for notes in ("Adult baptism.", "Aged 24.", "chrzest osoby dorosłej", "крещение взрослого", "хрещення дорослого", "Erwachsenentaufe", "batismo de adulto", "Late baptism", "lat 22", "Convert"):
            with self.subTest(notes=notes):
                self.assertEqual(self.life(*rows, notes=notes), [])
        self.assertEqual(len(self.life(*rows, notes="Folio 12, act 24")), 1)
        self.ties({})
        self.life(("P-1", "baptism", "1870", "", "1870"), ("P-2", "baptism", "1875", "", "1875"), notes="adult baptism")
        self.assertEqual([line for line in self.found() if line.startswith("R-1")], [])


class TestDates(Case):
    def test_long_day_and_short_month(self):
        """Q1825"""
        for written, wrong, right in (
                ("aos 3 dias do mês de março de 1879", "1879-05-03", "1879-03-03"), ("3rd day of March 1879", "1879-05-03", "1879-03-03"),
                ("the 3rd day of the month of March 1879", "1879-05-03", "1879-03-03"), ("Aos 3 dias de março de 1879", "1879-05-03", "1879-03-03"),
                ("a los 3 días del mes de marzo de 1879", "1879-05-03", "1879-03-03"),
                ("3 7bre 1779", "1779-07-03", "1779-09-03"), ("3 8bre 1779", "1779-08-03", "1779-10-03"), ("3 de 9bro de 1779", "1779-09-03", "1779-11-03"),
                ("3 Xbre 1779", "1779-10-03", "1779-12-03"), ("3. 10ber 1779", "1779-10-03", "1779-12-03"), ("3 7bris 1779", "1779-07-03", "1779-09-03"), ("7bre 1779", "1779-07", "1779-09")):
            for calendar in ("", "Gregorian"):
                with self.subTest(written=written, calendar=calendar):
                    self.event(written, wrong, calendar)
                    self.one("^E-1: date_sorted .* has another month than date_as_written")
                    self.event(written, right, calendar)
                    self.quiet()
        self.event("aos 25 dias do mês de março de 1879", "1879-04-06", "Julian")
        self.quiet()
        for written in ("3 days before March 1879", "17bre 1779", "aos 3 dias de vida, 1879", "day 3 of 1879"):
            with self.subTest(written=written):
                self.assertEqual(audit.full_dates(written), [])

    def test_until_in_portuguese_and_spanish(self):
        """Q1826"""
        for written in ("até 1879", "hasta 1879", "Até 1879", "hasta mayo de 1879", "by 1879", "antes de 1879"):
            with self.subTest(written=written):
                self.event(written, "1875")
                self.quiet()
        for written in ("3 de maio de 1879", "mayo de 1879", "1879"):
            with self.subTest(written=written):
                self.event(written, "1875")
                self.one("^E-1: date_sorted 1875 has another year")

    def claimed(self, text, kind, day="1879-05-03", label=None):
        name = " ".join(re.findall(r"(?:João|Ana|Jean|Anne|Juan|Gianni) (?:da Silva|Vilar)", text)[:1]) if label is None else label
        self.people(dict(person_id="P-1", living_status="deceased", preferred_label=name))
        self.event(day, day, kind=kind)
        self.report(f"# Report\n\n{text} [C-1: Proven].\n")
        return [w for w in self.check(dict(self.claim, claim_text=text, subject_person_ids="P-1"))[1] if "gives 1879-06-04" in w]

    def test_sentence_in_portuguese_and_french(self):
        """Q1827"""
        for text, kind in (("Ana Vilar nasceu em 4 de junho de 1879", "birth"), ("Ana Vilar nasceu a 4 de junho de 1879", "birth"), ("João Vilar faleceu em 4 de junho de 1879", "death"),
                           ("João Vilar morreu no dia 4 de junho de 1879", "death"), ("João Vilar casou em 4 de junho de 1879", "marriage"), ("João Vilar casou-se em 4 de junho de 1879", "marriage"),
                           ("João da Silva (P-1) faleceu em 4 de junho de 1879", "death"), ("Juan Vilar murió el 4 de junio de 1879", "death"), ("Jean Vilar naquit le 4 juin 1879", "birth"),
                           ("Jean Vilar est décédé le 4 juin 1879", "death"), ("Anne Vilar est décédée le 4 juin 1879", "death")):
            with self.subTest(text=text):
                self.assertEqual(len(self.claimed(text, kind)), 2)  # The claim and the report.
                self.assertEqual(self.claimed(text, kind, "1879-06-04"), [])
        for text in ("O pai de João Vilar faleceu em 4 de junho de 1879", "João Vilar não faleceu em 4 de junho de 1879", "O índice diz que João Vilar faleceu em 4 de junho de 1879",
                     "A mulher de João Vilar morreu em 4 de junho de 1879", "Jean Vilar n'est pas décédé le 4 juin 1879", "Le père de Jean Vilar est décédé le 4 juin 1879",
                     "João Vilar, cuja irmã faleceu em 4 de junho de 1879", "Segundo a lápide João Vilar faleceu em 4 de junho de 1879", "João Vilar faleceu cerca de 4 de junho de 1879",
                     "O assento de 4 de junho de 1879 faleceu", "feu Jean décédé le 4 juin 1879"):
            with self.subTest(text=text):
                self.assertEqual(self.claimed(text, "death"), [])

    def test_other_forms_of_the_name(self):
        """Q1827: a true fault stays named with a title, a middle name, the verb first or no accent."""
        spanish, french, italian = "el 4 de junio de 1879", "le 4 juin 1879", "il 4 giugno 1879"
        for label, kind, text in (
                ("Juan Pérez", "death", f"Juan José Pérez murió {spanish}"), ("Juan Pérez", "death", f"Don Juan Pérez murió {spanish}"), ("Juan Pérez", "death", f"D. Juan Pérez murió {spanish}"),
                ("Juan Pérez", "birth", f"Nació Juan Pérez {spanish}"), ("Juan Pérez", "death", f"Juan Pérez, labrador, murió {spanish}"), ("Juan Pérez", "death", f"Juan Perez murió {spanish}"),
                ("Juan Pérez", "birth", f"Él nació {spanish}"), ("Juan Pérez", "death", f"Murió en Sevilla {spanish}"), ("Juan Pérez", "death", f"Murió {spanish} Juan Pérez"),
                ("Pérez, Juan", "death", f"Juan Pérez García murió {spanish}"), ("", "death", f"Juan Pérez murió {spanish}"),
                ("Jean Roux", "death", f"Jean Baptiste Roux mourut {french}"), ("Jean Roux", "death", f"M. Jean Roux mourut {french}"), ("Jean Roux", "birth", f"Il naquit {french}"),
                ("Marie Roux", "marriage", f"Jean Blanc épousa Marie Roux {french}"), ("Jean Roux", "death", f"Décès de Jean Roux {french}"), ("Jean Roux", "birth", f"Jean Roux, né {french}"),
                ("Mario Rossi", "death", f"Il signor Mario Rossi morì {italian}"), ("Mario Rossi", "birth", f"Nacque Mario Rossi {italian}")):
            with self.subTest(text=text, label=label):
                self.assertEqual(len(self.claimed(text, kind, label=label)), 2)
        for label, kind, text in (
                ("Juan Pérez", "death", f"Murió el padre de Juan Pérez {spanish}"), ("Juan Pérez", "death", f"Murió {spanish} el abuelo de Juan Pérez"), ("Juan Pérez", "death", f"{spanish} murió Pedro, padre de Juan Pérez"),
                ("Juan Pérez", "death", f"El padre de Don Juan Pérez murió {spanish}"), ("Juan Pérez", "death", f"María, esposa de Juan Pérez, murió {spanish}"), ("Juan Pérez", "death", f"Juan Pérez y Ana Gil murió {spanish}"),
                ("Juan Pérez", "death", f"Juan Gómez murió {spanish}"), ("Juan Pérez", "death", f"El Abuelo Paterno de Juan Pérez murió {spanish}"), ("", "death", f"Abuelo de Juan Pérez murió {spanish}"),
                ("Marie Roux", "marriage", f"Jean Blanc épousa la fille de Marie Roux {french}"), ("Jean Roux", "death", f"Décès du père de Jean Roux {french}"),
                ("Mario Rossi", "death", f"Morì il nonno di Mario Rossi {italian}")):
            with self.subTest(text=text, label=label):
                self.assertEqual(self.claimed(text, kind, label=label), [])

    def test_sentence_about_a_relative_or_in_doubt(self):
        """Q1827: only the name of the person as the subject counts, so no list of relatives has to be complete."""
        for relative in "bisavô padrasto genro sobrinho noivo companheiro gémeo afilhado proprietário primogénito".split():
            for text in (f"O {relative} de João Vilar faleceu em 4 de junho de 1879", f"{relative.capitalize()} de João Vilar faleceu em 4 de junho de 1879"):
                with self.subTest(text=text):
                    self.assertEqual(self.claimed(text, "death"), [])
        for text in ("A madrasta do João Vilar faleceu em 4 de junho de 1879", "Le gendre de Jean Vilar est décédé le 4 juin 1879", "Le jumeau de Jean Vilar est décédé le 4 juin 1879",
                     "El bisabuelo de Juan Vilar murió el 4 de junio de 1879", "Padrastro de Juan Vilar murió el 4 de junio de 1879", "João Vilar morreu possivelmente em 4 de junho de 1879",
                     "Quando João Vilar faleceu em 4 de junho de 1879", "Se João Vilar faleceu em 4 de junho de 1879", "Talvez João Vilar faleceu em 4 de junho de 1879", "Quem faleceu em 4 de junho de 1879",
                     "João Vilar faleceu em 4 de junho de 1879, talvez", "João Vilar faleceu em 4 de junho de 1879, se o índice está certo", "João Vilar terá falecido, faleceu em 4 de junho de 1879",
                     "Juan Vilar murió quizás el 4 de junio de 1879", "Si Juan Vilar murió el 4 de junio de 1879", "Jean Vilar est probablement décédé le 4 juin 1879", "Si Jean Vilar est décédé le 4 juin 1879",
                     "Juan Vilar murió probablemente el 4 de junio de 1879", "João Pinto faleceu em 4 de junho de 1879"):
            with self.subTest(text=text):
                self.assertEqual(self.claimed(text, "death", label="João Juan Jean Vilar"), [])
        for text in ("A bebé de Ana Vilar nasceu em 4 de junho de 1879", "A primeira criança de Ana Vilar nasceu em 4 de junho de 1879", "Naissance du neveu de Ana Vilar le 4 juin 1879",
                     "Nascimento do sobrinho de Ana Vilar em 4 de junho de 1879", "Le bébé de Ana Vilar, né le 4 juin 1879"):
            with self.subTest(text=text):
                self.assertEqual(self.claimed(text, "birth"), [])
        self.assertEqual(self.claimed("João Vilar casou a filha em 4 de junho de 1879", "marriage"), [])
        self.assertEqual(self.claimed("João Vilar faleceu em 4 de junho de 1879", "death", label=""), [])


class TestSearchAndProof(Case):
    def test_search_in_the_future(self):
        """Q1727: the test gives the date, so it stays right in another year."""
        def found(*stamps, today="2026-05-04"):
            return audit.future_searches([dict(search_id=f"S-{n}", timestamp=stamp) for n, stamp in enumerate(stamps, 1)], date.fromisoformat(today))
        self.assertRegex(found("2062-05-04")[0], "^S-1: timestamp in search-log.csv lies in the future\\. ")
        self.assertRegex(found("2026-05-04", "2026-05-06", "2026-05-06T01:00:00Z", "6.5.2026")[0], "^S-2, S-3, S-4: ")
        for stamp in ("2026-05-04", "2026-05-04T23:59:00-11:00", "2026-05-05T09:00:00+14:00", "2/7/2026", "", "soon", "2025-12-31", "May 2062"):
            with self.subTest(stamp=stamp):
                self.assertEqual(found(stamp), [])
        self.assertEqual(found("2027-01-01", today="2026-12-31"), [])
        self.write("search-log.csv", dict(search_id="S-1", timestamp="9998-05-04", result_status="not-found", query="x"))
        self.one("^S-1: timestamp in search-log.csv lies in the future")

    def test_one_line_for_a_grade_on_leads(self):
        """Q1244"""
        self.artifacts[0].update(status="lead-only", directness="lead-only", provenance_level="original unverified")
        text = self.one("^C-1: all supporting artifacts are lead-only", dict(self.claim, artifact_ids="A-1"))
        for part in ("A-1 (status, directness)", "status 'Proven' also needs 2 independent chains (found 1. One chain: A-1) and a direct original record", "provenance_level still says 'original unverified'"):
            self.assertIn(part, text)
        text = self.one("^C-1: all supporting", dict(self.claim, artifact_ids="A-1", status="Corroborated"))
        self.assertIn("needs 2 independent chains", text)
        self.assertNotIn("direct original record", text)
        self.assertNotIn("also needs", self.one("^C-1: all supporting", dict(self.claim, artifact_ids="A-1", status="Probable")))
        checked = dict(self.claim, artifact_ids="A-2;A-3")
        self.ties(dict(supporting_artifact_ids="A-1"))
        self.one("^R-1: all supporting", checked)
        self.ties()
        self.event("1879", "1879", artifact_ids="A-1", claim_ids="")
        self.one("^E-1: all supporting", checked)
        # A checked record beside the lead keeps the older lines.
        self.event("1879", "1879")
        found = self.check(dict(self.claim, artifact_ids="A-1;A-2"))[1]
        self.assertTrue(any("fewer than 2 independent chains without lead-only artifacts" in line for line in found), found)

    def test_report_as_pdf_or_word(self):
        """Q1252"""
        def run(name, data):
            (self.case / name).write_bytes(data)
            with redirect_stderr(io.StringIO()) as err, redirect_stdout(io.StringIO()):
                code = audit.main(["--case-dir", str(self.case), "--report", name])
            return code, err.getvalue()
        self.check()
        for name, data in (("r.pdf", b"%PDF-1.4\n\xff"), ("r.docx", b"PK\x03\x04\xff"), ("r.md", b"%PDF-1.4\n\xff"), ("r.odt", b"x")):
            with self.subTest(name=name):
                code, text = run(name, data)
                self.assertEqual(code, 2)
                self.assertRegex(text, rf"^Error: {name} is a PDF or Word file\. The audit reads \.md and \.html\. ")
        self.report("# Report\n")
        self.assertIn("Give --report final-report.md instead.", run("r.pdf", b"%PDF-1.4")[1])
        self.assertIn("Give --report r2.html instead.", (run("r2.html", b"<p>x</p>"), run("r2.pdf", b"%PDF-1.4"))[1][1])
        self.assertEqual(run("r3.md", b"# Report on PK and PDF\n"), (0, ""))
        (self.case / "final-report.md").write_bytes("Zażółć".encode("cp1250"))
        self.assertTrue(any("invalid UTF-8" in line and line.endswith("Save it as UTF-8.") for line in self.check()[0]))


class TestSpeed(Case):
    def test_long_cells(self):
        """The new patterns stay fast on a long cell."""
        start = time.process_time()
        for text in ("a" * 100_000, "excluído " * 3_000, "(" * 30_000, "sandbox" * 4_000, "/" * 30_000, " and " * 6_000, "birth/" * 5_000, "next " * 6_000, "`" * 30_000, "<!--" * 7_000, "3 dias " * 5_000, "adult" * 6_000):
            audit.REJECTED_RE.match(text)
            audit.PASSWORD_RE.sub("", "password for " + text)
            audit.next_actions([dict(claim_id="C-1", status="Possible", next_action=text)])
            audit.event_use(text)
            audit.full_dates(text)
            audit.plain_date(text)
            audit.is_late_baptism(dict(notes=text))
            audit.lines_of_next_ids([text] * 2)
            audit.lines_of_next_ids(["next C-1 " + text])
            audit.GONE_AFTER_RE.match(" was " + text)
            audit.dated_event("João Vilar faleceu em 4 de junho de 1879 " + text, names="João Vilar")
            audit.dated_event("João faleceu em 4 de junho de 1879 " + text)
            audit.chat_only(dict(source_url_or_path=text))
            audit.state_notes(text, {"C-": {"C-0001"}}, "")
        audit.PASSWORD_RE.sub("", "password for " * 5_000)
        audit.GONE_AFTER_RE.match(" was" * 5_000)
        for words in ("a" * 100_000, "(" * 30_000, "João Vilar " * 3_000, "D. " * 9_000, "de " * 9_000 + "X", "A de de de " * 3_000):
            audit.dated_event(f"{words} faleceu em 4 de junho de 1879", names="João Vilar")
            audit.dated_event(f"Faleceu {words} em 4 de junho de 1879", names="João Vilar")
            audit.CAPITAL_PHRASE_RE.match(words)
        self.assertLess(time.process_time() - start, 5)

    def test_many_events_of_one_parent(self):
        """The time grows with the number of rows, not with children times events."""
        def work(size):
            people = [dict(person_id=f"P-{n}", living_status="deceased") for n in range(1, size + 2)]
            events = [dict(event_id=f"E-{kind}{n}", person_ids="P-1", event_type=kind, date_as_written=str(year + n % 9), date_sorted=str(year + n % 9), artifact_ids="A-1", status="Probable")
                      for kind, year in (("burial", 1880), ("baptism", 1800)) for n in range(size)]
            events += [dict(event_id=f"E-{n}", person_ids=f"P-{n}", event_type="baptism", date_as_written="1805", date_sorted="1805", artifact_ids="A-1", status="Probable") for n in range(2, size + 2)]
            ties = [dict(relationship_id=f"R-{n}", person_a_id="P-1", person_b_id=f"P-{n}", relationship_type="parent-of", biological_legal_household="biological", status="Probable") for n in range(2, size + 2)]
            self.write("person-register.csv", *people)
            self.write("event-register.csv", *events)
            self.write("relationship-register.csv", *ties)
            self.write("artifact-register.csv", *self.artifacts)
            self.assertTrue(any("baptism event" in note for note in audit.audit_case(self.case)["summary"]["notes"]))
            calls = 0

            def count(frame, event, arg):
                nonlocal calls
                calls += event == "call"
            sys.setprofile(count)
            try:
                audit.audit_case(self.case)
            finally:
                sys.setprofile(None)
            return calls
        self.assertLess(work(400), 3 * work(200))
