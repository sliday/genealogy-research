"""Audit words, grades named as goals, PNG checksums and repeated imports for the eighteenth review. All data is fictional."""
from __future__ import annotations

import io
import json
import re
import struct
import tempfile
import time
import unittest
import zlib
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import evidence_audit as audit, hash_artifact, register_search as leads
from tests.test_evidence_audit_round17 import Case as AuditCase
from tests.test_import_round17 import Import

BURIALS = ("enterro", "Enterrado", "sepultamento", "sepultada", "pochowek", "pochówek", "захоронение", "похорони", "Beisetzung", "inhumé", "enterrada", "sepolto")
BAPTISMS = ("batizado", "batizada", "baptizado", "ochrzczony", "bautizada", "baptisée", "battezzato")
DEATHS = ("falecido", "falecida", "faleceu", "zmarł", "Zmarła", "zmarły", "śmierci", "óbitos", "скончался", "verstorben", "décédée", "fallecido", "deceduta")
BIRTHS = ("nascido", "nascida", "urodzony", "urodziła", "рожден", "nacida")
WEDDINGS = ("matrimónio", "matrimônio", "casado", "ślubu", "повенчаны", "одружилася", "Vermählung", "mariée", "casada", "sposati")


class TestSkippedEvents(AuditCase):
    def said(self, *types: str) -> list[str]:
        """Return the lines about events that the date checks skip, with the birth of P-1 in the first row."""
        self.events(("P-1", "birth", "1880", "", "1880"), *(("P-1", kind, "1870", "", "1870") for kind in types))
        errors, warnings = self.check()
        self.assertEqual(errors, [])
        return [line for line in (*warnings, *self.notes()) if "out of the date checks" in line]

    def test_words_of_other_languages(self) -> None:
        """Q1726"""
        for use, words in (("burial", BURIALS), ("baptism", BAPTISMS), ("death", DEATHS), ("birth", BIRTHS), ("marriage", WEDDINGS)):
            for word in words:
                with self.subTest(word=word):
                    found = self.said(word)
                    self.assertEqual(len(found), 1, found)
                    self.assertEqual(found[0], f"E-2: event_type {word!r} keeps this event out of the date checks. Write {use}. See row 3 of event-register.csv.")
        self.assertRegex(self.said("enterro (igreja)")[0], "^E-2: event_type 'enterro' keeps")
        self.assertEqual(len(self.said("poch\u006f\u0301wek")), 1)  # The accent as a letter of its own.

    def test_other_events_stay_quiet(self) -> None:
        """Q1726"""
        for word in ("romaria", "proces sądowy", "mudança", "przeprowadzka", "переезд", "призов", "Umzug", "déménagement", "marechal", "enterrador", "casa", "zmarłych lista",
                     "morto-vivo", "burial", "baptism", "death", "marriage", "wedding", "census", "falecimento do pai", "śmierć ojca", "enterro of his son"):
            with self.subTest(word=word):
                self.assertEqual(self.said(word), [])

    def test_one_line_for_each_word(self) -> None:
        """Q1726"""
        found = self.said("zmarł", "enterro", "Zmarł", "romaria", "falecido", *["zmarł"] * 5)
        self.assertEqual(found, [
            "E-2, E-4, E-7, E-8, E-9 and 2 more: event_type 'zmarł' keeps these events out of the date checks. Write death. See rows 3, 5, 8, 9, 10 and 2 more of event-register.csv.",
            "E-6: event_type 'falecido' keeps this event out of the date checks. Write death. See row 7 of event-register.csv.",
            "E-3: event_type 'enterro' keeps this event out of the date checks. Write burial. See row 4 of event-register.csv."])

    def test_word_in_a_sentence_names_no_event(self) -> None:
        """Q1726"""
        # "falecido" describes the father here, not the event of the row.
        self.event("13 January 1880", "1880-01-13")
        for words in ("nascimento, filho do falecido João", "birth, syn zmarłego Jana", "ur., córka zmarłej Anny", "birth of a son, pai casado", "naissance, fils de feu Jean, décédé"):
            with self.subTest(words=words):
                self.table("| Date | Normalized Date | Event and status | Place | Person ID | Artifacts |", f"| 13 January 1880 | 1880-01-13 | {words} [C-1: Proven] | Mill | P-1 | A-1 |")
                self.quiet()

    def test_foreign_death_counts_as_a_death(self) -> None:
        """Q1726"""
        self.people(dict(person_id="P-1", living_status="deceased", birth_estimate="1960"))
        self.events(("P-1", "falecido", "2001", "", "2001"))
        self.assertEqual([w for w in (*self.check()[1], *self.notes()) if "no estimate, event or claim gives the death" in w], [])


class TestSkippedLinks(AuditCase):
    def links(self, *types: str) -> list[str]:
        """Return the notes about links that the audit skips. Words of other languages give no warning."""
        self.ties(*(dict(relationship_type=kind, person_b_id=f"P-{n}") for n, kind in enumerate(types, 2)))
        self.quiet()
        return [note for note in self.notes() if "relationship_type" in note]

    def test_words_of_other_languages(self) -> None:
        """Q1725"""
        parents = ("ojciec", "Matka", "rodzic", "отец", "мать", "батько", "мати", "pai", "pai de", "Mãe_de", "mãe", "padre de", "madre", "Vater", "Mutter von", "père", "mère de", "padre di", "genitore")
        children = ("syn", "córka", "сын", "дочь", "син", "донька", "filho de", "filha", "hijo de", "Sohn", "Tochter von", "fils de", "fille", "figlio di", "enfant", "dziecko", "ребёнок", "дитина", "Kind von")
        spouses = ("żona", "mąż", "małżonek", "муж", "жена", "супруга", "чоловік", "дружина", "cônjuge", "marido", "esposa de", "casado com", "Ehefrau", "verheiratet mit", "époux", "épouse de", "moglie", "marito di")
        for word in (*parents, *children, *spouses):
            with self.subTest(word=word):
                found = self.links(word)
                self.assertEqual(len(found), 1, found)
                shown = re.sub("[ _]", "-", word).casefold()
                self.assertTrue(found[0].startswith(f"R-1: relationship_type is {shown}, so the audit did not check this link. It checks parent-of (the parent stands first) and spouse-of."), found)
                self.assertEqual("swap the two people" in found[0], word in children)
                self.assertTrue(found[0].endswith(" See row 2 of relationship-register.csv."), found)
        self.assertEqual(len(self.links("z\u0307ona")), 1)

    def test_other_ties_stay_quiet(self) -> None:
        """Q1725"""
        for word in ("sibling-of", "godparent-of", "witness", "chrzestny", "ojciec chrzestny", "крёстный отец", "padrinho", "Pate", "brat", "сестра", "сусід", "irmão de", "stepchild-of",
                     "Stiefvater", "teść", "testemunha", "parent-of", "spouse-of", "konkubina", "opiekun"):
            with self.subTest(word=word):
                self.assertEqual(self.links(word), [])

    def test_one_line_for_each_word(self) -> None:
        """Q1725"""
        found = self.links("ojciec", "żona", "Ojciec", "witness")
        self.assertEqual(len(found), 2)
        self.assertRegex(found[0], r"^R-1, R-3: relationship_type is ojciec, so the audit did not check these links\. .* See rows 2, 4 of relationship-register\.csv\.$")
        self.assertRegex(found[1], r"^R-2: relationship_type is żona, .* See row 3 of")
        self.ties(*(dict(relationship_type=kind, person_b_id=f"P-{n}") for n, kind in enumerate(("father", "", "Father", "mother"), 2)))
        self.assertEqual([w[:w.index(",", 12)] for w in self.check()[1]], ["R-1, R-3: relationship_type is father", "R-2: relationship_type is blank", "R-4: relationship_type is mother"])

    def test_link_that_another_row_checks(self) -> None:
        """Q1725"""
        for word in ("enfant", "dziecko"):
            self.ties({}, dict(relationship_type=word, person_a_id="P-2", person_b_id="P-1"))
            self.silent()


class TestUnknownWords(AuditCase):
    def unknown(self, field: str) -> list[str]:
        """Return the notes about words in a field that the audit does not know. They are never warnings."""
        errors, warnings = self.check()
        self.assertEqual([line for line in (*errors, *warnings) if "does not know" in line], [])
        return [note for note in self.notes() if note.startswith(field) and "does not know" in note]

    def ties_of(self, *types: str) -> list[str]:
        self.ties(*(dict(relationship_type=kind, person_b_id=f"P-{n}") for n, kind in enumerate(types, 2)))
        return self.unknown("relationship_type")

    def events_of(self, *types: str) -> list[str]:
        self.events(*(("P-1", kind, "1870", "", "1870") for kind in types))
        return self.unknown("event_type")

    def test_unknown_relationship_types(self) -> None:
        """Q1725"""
        self.assertEqual(self.ties_of("zzparent"), [
            "relationship_type zzparent: the audit does not know this word and did not check this link (row 2 of relationship-register.csv). "
            "Write parent-of or spouse-of if one of them fits. Any other tie can stay as it is."])
        self.assertEqual(self.ties_of("parnet-of", "parent-of", "ojciec", "Zzparent", "zzparent", "witness")[0].partition(" Write")[0],
                         "relationship_type parnet-of, Zzparent: the audit does not know these words and did not check these links (rows 2, 5, 6 of relationship-register.csv).")
        self.assertIn("relationship_type zza, zzb, zzc, zzd, zze and 2 more: the audit does not know these words and did not check these links (rows 2, 3, 4, 5, 6 and 2 more of",
                      self.ties_of(*(f"zz{letter}" for letter in "abcdefg"))[0])

    def test_unknown_event_types(self) -> None:
        """Q1726"""
        self.assertEqual(self.events_of("zzburial"), [
            "event_type zzburial: the audit does not know this word and did not compare the date of this event (row 2 of event-register.csv). "
            "Write birth, death, baptism, burial, marriage or another type of the guide if one of them fits. Any other event can stay as it is."])
        for word in ("berth", "Deth", "marrige", "burrial", "baptizm", "cristening", "censuss", "residance", "imigration", "weding", "berth (civil register)"):
            with self.subTest(word=word):
                self.assertTrue(self.events_of(word)[0].startswith(f"event_type {word.partition(' ')[0]}: the audit does not know this word"))
        self.assertIn("event_type berth, Deth: the audit does not know these words and did not compare the dates of these events (rows 3, 4, 7 of", self.events_of("birth", "berth", "Deth", "romaria", "pogrzeb", "BERTH")[0])

    def test_a_cell_can_hold_a_name(self) -> None:
        """Q1725 Q1726"""
        self.people(dict(person_id="P-1", living_status="living", preferred_label="Zofia Berth Millbrook"))
        for value in ("Zofia Lis of Vale", "Millbrook", "zofia", "zofia.lis@example.org", "https://example.org/a", "+48600700800", "a" * 21, "parent of Zofia Lis"):
            with self.subTest(value=value):
                found = self.ties_of(value, "zzparent")
                self.assertEqual(len(found), 1, found)
                self.assertNotIn(value, found[0])
                self.assertRegex(found[0], r"_type zzparent: .* these links \(rows 2, 3 of .*\)\. .* The audit does not print the text of row 2, because it can hold a name\.$")
                self.assertEqual(self.events_of(value), [])
        self.assertRegex(self.events_of("Berth", "burrial")[0], r"^event_type burrial: .*\(rows 2, 3 of .* the text of row 2, because")
        found = self.ties_of("Zofia Lis of Vale")
        self.assertRegex(found[0], r"^relationship_type: the audit does not know this text and did not check this link \(row 2 of")
        self.ties()

    def test_known_types_stay_quiet(self) -> None:
        """Q1725 Q1726"""
        for word in ("parent-of", "Parent of", "spouse_of", "spouse", "partner-of", "father-of", "child-of", "", " ", "unknown", "?", "brak danych", "godparent", "godparent-of", "Godfather", "witness", "witness-to",
                     "neighbor", "neighbour of", "sibling-of", "half-sister-of", "grandfather-of", "step-parent-of", "adoptive_parent_of", "mother-in-law", "uncle", "cousin-of", "guardian-of", "employer",
                     "ojciec", "żona", "chrzestny", "świadek", "sąsiad", "brat", "крёстный отец", "свидетель", "сестра", "сусід", "хрещена мати", "Pate", "Zeuge", "Nachbar", "Stiefvater", "padrinho", "testigo", "témoin"):
            with self.subTest(word=word):
                self.assertEqual(self.ties_of(word), [])
        self.ties()
        for word in ("birth", "Death", "wedding", "census", "residence", "first communion", "naturalisation", "", " ", "unknown", "brak danych", "urodziny", "zmarł", "enterro", "birth of a child", "death (wife)",
                     "śmierć ojca", "birth, baptism", "baptism: godparent", "adoption", "military service", "will", "probate", "land deed", "name change", "photograph", "godparent", "witness", "engagement", "move",
                     "przeprowadzka", "переезд", "Umzug", "mudança", "déménagement", "świadek", "свідок", "romaria", "proces sądowy", "reburial", "migration", "health", "Zofia Lis of Vale"):
            with self.subTest(word=word):
                self.assertEqual(self.events_of(word), [])


class TestRivalDates(AuditCase):
    def rivals(self, *rows: tuple[str, str, str]) -> list[str]:
        self.events(*(("P-1", kind, day, "", day, status) for kind, day, status in rows))
        errors, warnings = self.check(dict(self.claim, status="Unresolved"))
        self.assertEqual(errors, [])
        return [w for w in warnings if "comes before birth event" in w]

    def test_unresolved_rival(self) -> None:
        """Q950"""
        for rows in ((("birth", "1840", "Probable"), ("birth", "1880", "Unresolved"), ("death", "1870", "Probable")),
                     (("birth", "1880", "Possible"), ("birth", "1840", "Proven"), ("death", "1870", "Possible")),
                     (("birth", "1840", "Possible"), ("birth", "1880", "Unresolved"), ("death", "1870", "Unresolved")),
                     (("birth", "1840", "Probable"), ("death", "1830", "Unresolved"), ("death", "1870", "Probable")),
                     (("birth", "1840", "Probable"), ("birth", "1880", "Unresolved"), ("death", "1830", "Possible"), ("death", "1870", "Probable"))):
            with self.subTest(rows=rows):
                self.assertEqual(self.rivals(*rows), [])

    def test_a_real_conflict_stays(self) -> None:
        """Q950"""
        for rows, named in (((("birth", "1880", "Unresolved"), ("death", "1870", "Probable")), "E-2 (1870) comes before birth event E-1 (1880)"),
                            ((("birth", "1840", "Unresolved"), ("birth", "1880", "Probable"), ("death", "1870", "Probable")), "E-3 (1870) comes before birth event E-2 (1880)"),
                            ((("birth", "1840", "Possible"), ("birth", "1880", "Possible"), ("death", "1870", "Probable")), "E-3 (1870) comes before birth event E-2 (1880)"),
                            ((("birth", "1840", "Probable"), ("birth", "1880", "Proven"), ("death", "1870", "Probable")), "E-3 (1870) comes before birth event E-2 (1880)"),
                            ((("birth", "1840", "Probable"), ("death", "1830", "Unresolved")), "E-2 (1830) comes before birth event E-1 (1840)"),
                            ((("birth", "1840", "Probable"), ("death", "1830", "Probable"), ("death", "1870", "Unresolved")), "E-2 (1830) comes before birth event E-1 (1840)")):
            with self.subTest(rows=rows):
                found = self.rivals(*rows)
                self.assertEqual(len(found), 1, found)
                self.assertIn(named, found[0])


LABEL = "**What would raise or lower the status:**"


# Each of these sentences gives the grade as a fact, also beside the words of a goal.
STATED = (
    f"{LABEL} Currently Proven (C-1), but a conflicting record would lower it.", f"{LABEL} C-1 (Proven) rests on two acts.", f"{LABEL} It is now Proven (C-1).", f"{LABEL} C-1 (Proven) needs review.",
    f"{LABEL} C-1 (Proven) needs no second record.", f"{LABEL}\n\n- Proven (C-1): two acts agree.",
    "Proven (C-1) needs review because new contrary evidence has appeared.", "Proven (C-1) needs a second source.", "Proven (C-1) would need review.", "Proven (C-1) will be read again.",
    "We have enough evidence to reach Proven (C-1).", "To reach Proven (C-1), we used two acts.", "The two acts combine to make it Proven (C-1).", "The will allowed us to reach Proven (C-1).",
    "We need no other act to reach Proven (C-1).", "We hope that two acts are enough to make it Proven (C-1).", "It is nothing less than Proven (C-1).", "None can doubt that it is Proven (C-1).",
    "Um Proven (C-1) zu erreichen, haben zwei Akten genügt.", "Aby osiągnąć Proven (C-1), wystarczyły dwa akty.", "Чтобы получить Proven (C-1), хватило двух актов.")


class TestGoalGrades(AuditCase):
    def graded(self, text: str, name: str = "final-report.md") -> list[str]:
        """Return the errors of a report on R-1, C-1 and C-2, which are Probable."""
        for old in ("final-report.md", "report.html"):
            (self.case / old).unlink(missing_ok=True)
        self.ties(dict(status="Probable"))
        self.report(text, name)
        return [e for e in self.check(dict(self.claim, status="Probable"), dict(claim_id="C-2", artifact_ids="A-1", status="Probable"))[0] if "in report" in e]

    def test_grade_that_a_sentence_names_as_a_goal(self) -> None:
        """Q1040"""
        for line in ("To make it Proven (C-1), order the will.", "The evidence is less than Proven (C-1).", "Proven (C-1) would need a second source.", "One record is short of Proven (C-1).",
                     "We hope to reach Proven (C-1) with the will.", "Um Proven (C-1) zu erreichen, fehlt das Testament.", "To reach **Proven** (C-1), read the will.", "To reach Proven (C-1) we need the will.",
                     "We need the will of Ada to reach Proven (C-1).", "To make the birth Proven (C-1),\norder the will.", "The birth needs to be Proven (C-1) before the next step.", "It would become Proven (C-1) if the will names Jan.",
                     "Aby osiągnąć Proven (C-1), potrzebny jest testament.", "Чтобы получить Proven (C-1), нужно завещание.", "Щоб досягти Proven (C-1), потрібен заповіт.",
                     "Pour atteindre Proven (C-1), il faut le testament.", "Para alcanzar Proven (C-1), falta el testamento.", "Para chegar a Proven (C-1), falta o testamento.",
                     "Jan was born in 1879. Proven (C-1) would need a second source."):
            with self.subTest(line=line):
                self.assertEqual(self.graded(f"# R\n\n{line}\n"), [])

    def test_field_of_the_template(self) -> None:
        """Q1040"""
        for text in (f"{LABEL} R-1 (Proven) needs a second independent record.", f"- {LABEL} A will would make R-1 (Proven).", f"{LABEL}\n\nR-1 (Proven) needs a second record.",
                     f"{LABEL}\n\n- R-1 (Proven) needs a second record.\n- Proven (C-1) needs the will.\n\n- C-2 (Proven) requires a grave.", f"{LABEL}\nR-1 (Proven) needs a second record.",
                     f"### What would raise or lower the status\n\nR-1 (Proven) needs a second record.\n\nC-1 (Proven) needs a will."):
            with self.subTest(text=text):
                self.assertEqual(self.graded(f"# R\n\n{text}\n"), [])
        self.assertEqual(self.graded("<h2>R</h2>\n<p><b>What would raise or lower the status:</b> R-1 (Proven) needs a second record.</p>\n", "report.html"), [])

    def test_a_wrong_grade_still_fails(self) -> None:
        """Q1040"""
        for line in ("It is Proven (C-1).", "The birth is Proven (C-1).", "Two records make it Proven (C-1).", "We reached Proven (C-1) with the will.", "The birth in Lublin, Proven (C-1), needs no more work.",
                     "The birth is Proven (C-1). The will would need a reading.", "Jan needs a second record, but the birth is Proven (C-1).", "C-1 (Proven) needs a second source.", "Two acts are enough to make it Proven (C-1).",
                     "The tree reaches far, and the birth is Proven (C-1).", "There is no doubt that the birth is Proven (C-1).", "See para 3 Proven (C-1).", "Urodzenie jest Proven (C-1).", "Рождение: Proven (C-1).",
                     f"{LABEL} A will.\n\nThe birth is Proven (C-1).", f"{LABEL} A will.\n\n**Conclusion:** C-1 (Proven) stands.", f"{LABEL} A will.\n\n## Births\n\nC-1 (Proven) stands.",
                     f"{LABEL}\n\n**Conclusion:** C-1 (Proven) stands.", f"{LABEL} A will.\n- A grave.\n\nC-1 (Proven) stands.", f"{LABEL} [C-1: Proven]", *STATED):
            with self.subTest(line=line):
                found = self.graded(f"# R\n\n{line}\n")
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], "C-1 is 'Proven' in report, but 'Probable' in register")
        page = "<h2>R</h2>\n<p><b>What would raise or lower the status:</b> A will.</p>\n<p>C-1 (Proven) stands.</p>\n"
        self.assertEqual(len(self.graded(page, "report.html")), 1)
        # Two faults side by side: only the second one is a grade of the report.
        found = self.graded(f"# R\n\nTo make it Proven (C-1), order the will. The birth is Proven (C-2).\n")
        self.assertEqual([e.split()[1] for e in found], ["C-2"])


class TestChatMarks(AuditCase):
    def test_marks_of_an_ai_chat_in_a_register(self) -> None:
        """Q1728"""
        def marks(*claims: dict[str, str]) -> list[str]:
            errors, _ = self.check(*claims)
            self.assertEqual(errors, [])
            return [note for note in self.notes() if "AI chat" in note]

        for text, kind in (("Jan 【12†source】", "【1†source】"), ("【4:2†act 12.pdf】", "【1†source】"), ("Jan citeturn3search14.", "turn0search1"), ("\ue200cite\ue202turn2view7\ue201", "turn0search1"),
                           ("Jan :contentReference[oaicite:3]{index=3}", "contentReference[oaicite:0]"), ("[cite: 7, 9]", "[cite: 1]"), ("[cite_start]Jan", "[cite: 1]"),
                           ("Jan 【12†source】 [cite: 7]", "【1†source】 and [cite: 1]")):
            with self.subTest(text=text):
                self.assertEqual(marks(dict(self.claim, rationale=text)), [
                    f"claims-register.csv: an AI chat left citation marks that nobody can open outside that chat: C-1 (rationale, kind {kind}). "
                    "Put the source that you saw there, or remove the statement. See row 2 of claims-register.csv."])
        for text in ("See [1] and [2, 3].", "[R-0002: Possible]", "[C-1: Probable]", "【注】大正十二年", "【12】戸籍", "【昭和†】", "Jan † 1941", "* 1870 † 1941 【墓】", "At the turn 2 people died", "Return2file1",
                     "He returned in 1920.", "Он вернулся в 1920 году [3].", "Wrócił w 1920 r. [zob. 2]", "Ґміна [2]: повернувся", "Kehrte 1920 zurück [siehe 1]", "[cite this act]", "content reference 3"):
            with self.subTest(text=text):
                self.assertEqual(marks(dict(self.claim, rationale=text)), [])
        # Two cells of one row, a damaged ID, a column that the audit does not know, and a second register.
        with (self.case / "place-register.csv").open("w", encoding="utf-8") as handle:
            handle.write("place_id,name_as_written,modern_name,notes,Aunt Zofia Lis\nL-1,Vale,Vale,,\nL-2,Vale【1†secret】,Vale,,turn0news5 secret\nturn8search8,Vale,Vale,,\n")
        self.check(dict(self.claim, claim_text="Jan was born [cite: 1]", rationale="turn1fetch2 secret"))
        found = [note for note in self.notes() if "AI chat" in note]
        self.assertEqual(len(found), 2, found)
        self.assertIn("C-1 (claim_text, kind [cite: 1]), C-1 (rationale, kind turn0search1). Put", found[0])
        self.assertTrue(found[0].endswith("See row 2 of claims-register.csv."), found)
        self.assertIn("L-2 (name_as_written, kind 【1†source】), L-2 (column 5, kind turn0search1), line 4 (place_id, kind turn0search1). Put", found[1])
        self.assertTrue(found[1].endswith("See rows 3, 4 of place-register.csv."), found)
        for private in ("secret", "Zofia", "turn8", "Vale"):
            self.assertNotIn(private, "".join(found))


class TestImports(Import):
    def command(self, goal: str = "Find Ada", *options: str) -> tuple[int, str, str]:
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = leads.main(["--case-dir", str(self.case), "--input", str(self.export), "--research-goal", goal, *options])
        return code, out.getvalue(), err.getvalue()

    def lead(self, number: int = 1, **fields: str) -> dict:
        return {"id": str(number), "source_title": f"Birth act {number}", "summary": "baptized", **fields}

    def last_log(self) -> dict[str, str]:
        return self.rows("search-log.csv")[-1]

    def test_words_for_no_gap(self) -> None:
        """Q1485"""
        for name in ("unresolved_pages", "blocked_pages", "blocked"):
            for word in ("none", "No", "nothing", "0", "brak", "нет", "немає", " Keine ", [""], ["none"]):
                with self.subTest(name=name, word=word):
                    gap = {"blocked": word} if name == "blocked" else {}
                    coverage = {"complete": True, **({} if gap else {name: word})}
                    out = self.load(items=[self.lead()], coverage=coverage, **gap)
                    self.assertEqual(out["result_status"], "found")
                    self.assertEqual(len(out["notes"]), 1)
                    self.assertIn(f'"{name}": {json.dumps(word, ensure_ascii=False)}', out["notes"][0])
                    row = self.last_log()
                    self.assertEqual((row["result_status"], row["blocker"]), ("found", ""))
                    self.assertNotIn("Complete the coverage", row["next_step"])
                    self.assertFalse(json.loads(row["filters"])["coverage"].get(name))
                    self.assertEqual(self.load(items=[self.lead()], coverage=coverage, **gap)["added_search_log"], False)
        out = self.load(coverage={"complete": True, "unresolved_pages": "none", "blocked_pages": "no"}, blocked="none")
        self.assertEqual((out["result_status"], len(out["notes"])), ("not-found", 1))
        self.assertIn('"unresolved_pages": "none", "blocked_pages": "no", "blocked": "none"', out["notes"][0])

    def test_real_gap_stays(self) -> None:
        """Q1485"""
        for coverage, blocked, status in (({"unresolved_pages": "3-5"}, "", "partial"), ({"blocked_pages": [7]}, "", "partial"), ({"unresolved_pages": "none of the pages after 3"}, "", "partial"),
                                          ({"unresolved_pages": ["none", "7"]}, "", "partial"), ({}, "No access without a login", "blocked"), ({}, "no login", "blocked"), ({}, True, "blocked"),
                                          ({"unresolved_pages": "3-5", "blocked_pages": "no"}, "", "partial"), ({"unresolved_pages": "нет скана 5"}, "", "partial")):
            with self.subTest(coverage=coverage, blocked=blocked):
                out = self.load(items=[self.lead()], coverage={"complete": True, **coverage}, blocked=blocked)
                self.assertEqual(out["result_status"], status)
                self.assertEqual(len(out["notes"]), int("no" in coverage.values()))
        for coverage in ({"unresolved_pages": []}, {"unresolved_pages": ""}, {"unresolved_pages": None}, {}):
            with self.subTest(coverage=coverage):
                self.assertEqual(self.load(items=[self.lead()], coverage={"complete": True, **coverage})["notes"], [])
        # A search with an open page stays unfinished, whatever the lists say.
        self.assertEqual(self.load(items=[self.lead()], coverage={"complete": False, "unresolved_pages": "none"})["result_status"], "partial")

    def test_row_of_an_older_import_with_such_a_word(self) -> None:
        """Q1485"""
        self.load(items=[self.lead()], coverage={"complete": True}, blocked="none")
        row = dict(self.last_log(), result_status="blocked", blocker='"none"')
        old_key = leads.fingerprint({"source": "manual", "query": "Ada", "coverage": {"complete": True}, "artifacts": ["A-0001"], "goal": "Find Ada", "input": leads.fingerprint(json.loads(self.export.read_text()))})
        row["filters"] = json.dumps({**json.loads(row["filters"]), "key": f"search_key={old_key}"})
        self.write("search-log.csv", row)
        self.assertEqual(self.load(items=[self.lead()], coverage={"complete": True}, blocked="none")["added_search_log"], True)
        self.assertEqual([r["result_status"] for r in self.rows("search-log.csv")], ["blocked", "found"])

    def test_changed_record_names_the_earlier_lead(self) -> None:
        """Q953"""
        self.assertEqual(self.load(items=[self.lead()], coverage={"complete": True})["possible_repeats"], [])
        out = self.load(items=[self.lead(summary="baptised 3 May"), self.lead(2)], coverage={"complete": True})
        self.assertEqual((out["new_artifact_ids"], out["possible_repeats"]), (["A-0002", "A-0003"], [{"artifact_id": "A-0002", "repeats": ["A-0001"]}]))
        self.assertEqual(len(list(self.case.glob("sources/manual/*.json"))), 3)
        self.assertEqual(len(self.rows("artifact-register.csv")), 3)
        # The same file again adds nothing and says nothing.
        again = leads.register(self.case, self.export, "Find Ada")
        self.assertEqual((again["possible_repeats"], again["notes"]), ([], []))
        out = self.load(items=[self.lead(summary="baptised 4 May")], coverage={"complete": True})
        self.assertEqual(out["possible_repeats"], [{"artifact_id": "A-0004", "repeats": ["A-0001", "A-0002"]}])

    def test_changed_link_of_a_familysearch_record(self) -> None:
        """Q953"""
        def record(tail: str, name: str = "Ada Mill", **fields: str) -> dict:
            return {"persons": {"p": {"names": [name]}}, "browser_url": f"https://www.familysearch.org/ark:/61903/1:1:FICT-7{tail}", **fields}

        for rid in ("FICT-7", "F1", 1):
            with self.subTest(rid=rid):
                first = self.fs({"rid": rid, "record": record("?lang=pl&cc=1")})
                out = self.fs({"rid": rid, "record": record("?lang=en")})
                self.assertEqual(out["possible_repeats"], [{"artifact_id": out["artifact_ids"][0], "repeats": first["artifact_ids"]}])
        # A number or a label of the collector can stand for another record in each file.
        self.assertEqual(self.fs({"rid": 1, "record": record("", "Jan Lis")})["possible_repeats"], [])

    def test_names_as_text_or_as_a_list(self) -> None:
        """Q953"""
        self.fs({"rid": 1, "record": {"persons": {"p": {"names": "Ada Mill"}}}})
        for number, person in enumerate(({"names": ["Ada Mill"]}, {"name": "Ada  Mill"}, {"names": [], "name": ["ADA MILL"]}), 2):
            with self.subTest(person=person):
                out = self.fs({"rid": 1, "record": {"persons": {"q": person}}})
                self.assertEqual(out["possible_repeats"], [{"artifact_id": f"A-000{number}", "repeats": [f"A-000{n}" for n in range(1, number)]}])
        self.assertEqual(self.fs({"rid": 1, "record": {"persons": {"p": {"names": ["Ada Mill", "Ada Lis"]}}}})["possible_repeats"], [])

    def test_two_images_of_one_film(self) -> None:
        """Q953"""
        def image(tail: str) -> list[dict]:
            return self.fs({"rid": 1, "record": {"identifier_kind": "local-browser-observation", "persons": {"p": {"name": "Ada Mill"}},
                                                 "browser_url": f"https://www.familysearch.org/ark:/61903/3:1:FICT-MILL-TEST{tail}"}})["possible_repeats"]

        self.assertEqual(image("?i=0"), [])
        self.assertEqual(image("?i=1"), [])
        self.assertEqual(image("?i=2&wc=A-1"), [])
        self.assertEqual(image("?lang=en&i=1&utm_source=mail&cid=fs_copy"), [{"artifact_id": "A-0004", "repeats": ["A-0002"]}])

    def test_row_number_with_two_links(self) -> None:
        """Q953"""
        for number in ("7", "1000", "row 12345", "20261229"):
            with self.subTest(number=number):
                def lead(year: str, **fields: str) -> list[dict]:
                    return self.load(items=[{"id": number, "source_title": "Birth register", "source_url_or_path": f"https://mill.example.org/{year}/{number}" if year else "", **fields}],
                                     coverage={"complete": True})["possible_repeats"]

                self.assertEqual(lead("1879"), [])
                self.assertEqual(lead("1900"), [])
                self.assertEqual(len(lead("1900", summary="baptised")[0]["repeats"]), 1)
                self.assertEqual(len(lead("", summary="No link")[0]["repeats"]), 3)
        # A number of an archive with one link is one record, also under a corrected title.
        self.assertEqual(len(self.load(items=[{"id": "1000", "source_title": "Births", "source_url_or_path": "https://mill.example.org/1879/1000"}], coverage={"complete": True})["possible_repeats"]), 1)

    def test_repeat_after_many_other_records(self) -> None:
        """Q953"""
        items = [{"id": "1", "source_title": f"Register {n}"} for n in range(1, 41)]
        out = self.load(items=[*items, {"id": "1", "source_title": "Register 40", "summary": "Corrected reading"}], coverage={"complete": True})
        self.assertEqual(out["possible_repeats"], [{"artifact_id": "A-0041", "repeats": ["A-0040"]}])
        out = self.load(items=[{"id": "2", "source_title": "Register", "summary": f"form {n}"} for n in range(23)], coverage={"complete": True})
        self.assertEqual([len(entry["repeats"]) for entry in out["possible_repeats"]], [*range(1, 21), 20, 20])
        self.assertEqual([entry.get("more_repeats") for entry in out["possible_repeats"]], [None] * 20 + [True] * 2)
        self.assertEqual(out["possible_repeats"][-1]["repeats"][:2], ["A-0042", "A-0043"])

    def test_other_records_with_a_common_id(self) -> None:
        """Q953"""
        self.load(items=[self.lead(source_url_or_path="https://mill.example.org/r?id=7")], coverage={"complete": True})
        for fields, data in (({"source_title": "Death act 1"}, {}), ({"source_url_or_path": "https://mill.example.org/r?id=8"}, {}), ({}, {"source_or_domain": "Lake Archive"}),
                             ({"id": "2", "source_url_or_path": "https://mill.example.org/r?id=7"}, {})):
            with self.subTest(fields=fields):
                out = self.load(items=[self.lead(**fields)], coverage={"complete": True}, query=str(fields), **data)
                self.assertEqual((out["added_artifacts"], out["possible_repeats"], out["notes"]), (1, [], []))
        # A person can delete an old snapshot, or keep another file beside it.
        for path in self.case.glob("sources/manual/*.json"):
            path.write_text("[1]", encoding="utf-8")
        self.assertEqual(self.load(items=[self.lead(summary="x")], coverage={"complete": True})["possible_repeats"], [])

    def test_two_forms_of_a_record_in_one_file(self) -> None:
        """Q953"""
        out = self.load(items=[self.lead(), self.lead(2), self.lead(summary="baptised")], coverage={"complete": True})
        self.assertEqual(out["possible_repeats"], [{"artifact_id": "A-0003", "repeats": ["A-0001"]}])
        # Many records with one ID stay fast, and each names only some of the earlier ones.
        start = time.process_time()
        out = self.load(items=[self.lead(summary=f"form {n}") for n in range(1500)], coverage={"complete": True})
        self.assertLess(time.process_time() - start, 5)
        self.assertLessEqual(max(len(entry["repeats"]) for entry in out["possible_repeats"]), 20)

    def test_same_file_under_another_goal(self) -> None:
        """Q1300"""
        self.assertEqual(self.load(items=[self.lead()], coverage={"complete": True})["same_input_as"], [])
        out = leads.register(self.case, self.export, "Find the parent of Ada")
        self.assertEqual((out["search_id"], out["added_search_log"], out["same_input_as"]), ("S-0002", True, ["S-0001"]))
        self.assertEqual(len(self.rows("search-log.csv")), 2)
        self.assertEqual(leads.register(self.case, self.export, "Find the parent of Ada")["same_input_as"], [])
        self.assertIn('"same_input_as": ["S-0001", "S-0002"]', self.command("Find the mother")[1])
        self.assertEqual(self.load(items=[self.lead()], coverage={"complete": True}, query="Ada Mill")["same_input_as"], [])
        # Notes in filters are no import.
        sha = leads.hashlib.sha256(self.export.read_bytes()).hexdigest()
        self.write("search-log.csv", dict(search_id="S-0001", filters=f"file {sha}"), dict(search_id="S-0002", filters=json.dumps([sha])), dict(search_id="S-0003", filters=json.dumps({"note": sha})))
        self.assertEqual(leads.register(self.case, self.export, "Find Ada")["same_input_as"], [])

    def test_another_person_joins_a_known_search(self) -> None:
        """Q1299"""
        self.write("person-register.csv", *(dict(person_id=f"P-000{n}", living_status="deceased") for n in (1, 2, 3)))
        self.load(["P-0001"], items=[self.lead()], coverage={"complete": True})
        code, out, err = self.command("Find Ada", "--person", "P-0001", "--person", "P-0002")
        self.assertEqual((code, err, json.loads(out)["updated_search_log"], json.loads(out)["added_search_log"]), (0, "", True, False))
        self.assertEqual([r["target_person_ids"] for r in self.rows("search-log.csv")], ["P-0001;P-0002"])
        for people in (["P-0001"], ["P-0002"], ["P-0002", "P-0001"], []):
            self.assertEqual(leads.register(self.case, self.export, "Find Ada", people)["updated_search_log"], False)
        self.assertEqual(self.last_log()["target_person_ids"], "P-0001;P-0002")
        table = (self.case / "search-log.csv").read_bytes()
        for people in (("P-0003",), ("P-0001", "P-0003")):
            code, _, err = self.command("Find Ada", *(word for pid in people for word in ("--person", pid)))
            self.assertEqual(code, 1)
            self.assertIn("S-0001 in search-log.csv already records this search with another value in target_person_ids", err)
        self.assertEqual((self.case / "search-log.csv").read_bytes(), table)
        # A language is one value, so another one still stops the import, and the people stay as they were.
        leads.register(self.case, self.export, "Find Ada", None, "pl")
        code, _, err = self.command("Find Ada", "--person", "P-0001", "--person", "P-0002", "--person", "P-0003", "--language", "de")
        self.assertEqual((code, "language_locale" in err, "target_person_ids" in err), (1, True, False))
        self.assertEqual(self.last_log()["target_person_ids"], "P-0001;P-0002")

    def test_short_output_for_many_leads(self) -> None:
        """Q1076"""
        found = [self.lead(n) for n in range(1, 151)]
        self.load(items=[self.lead(200)], coverage={"complete": True})
        self.export.write_text(json.dumps({**json.loads(self.export.read_text()), "items": found}), encoding="utf-8")
        code, out, _ = self.command()
        self.assertEqual(code, 0)
        self.assertLess(len(out.splitlines()), 15)
        self.assertLess(max(map(len, out.splitlines())), 200)
        result = json.loads(out)
        self.assertEqual((result["added_artifacts"], result.get("artifact_ids"), result["new_artifact_ids"]), (150, None, ["A-0002 to A-0151"]))  # All IDs are new, so they stand once.
        self.assertEqual(self.last_log()["artifact_ids"].split(";"), [f"A-{n:04d}" for n in range(2, 152)])
        # One corrected lead in the middle.
        found[69] = self.lead(70, summary="corrected")
        self.export.write_text(json.dumps({**json.loads(self.export.read_text()), "items": found}), encoding="utf-8")
        result = json.loads(self.command()[1])
        self.assertEqual((result["artifact_ids"], result["new_artifact_ids"]), (["A-0002 to A-0070", "A-0152", "A-0072 to A-0151"], ["A-0152"]))
        self.assertEqual(result["possible_repeats"], [{"artifact_id": "A-0152", "repeats": ["A-0071"]}])

    def test_short_lists_name_each_lead(self) -> None:
        """Q1076"""
        self.load(items=[self.lead(n) for n in range(1, 11)], coverage={"complete": True})
        self.assertEqual(json.loads(self.command("Again")[1])["artifact_ids"], [f"A-{n:04d}" for n in range(1, 11)])
        out = leads.register(self.case, self.export, "Find Ada")
        code, text, _ = self.command()
        self.assertEqual((code, json.loads(text)), (0, {name: value for name, value in out.items() if value or name in ("notes", "added_artifacts", "added_search_log")}))
        self.assertEqual(leads.id_ranges(["A-0001", "x", "A-0002", "A-0004", "A-0005", *[f"A-{n}" for n in range(9995, 10004)], "A-10003", "A-1"]),
                         ["A-0001", "x", "A-0002", "A-0004", "A-0005", "A-9995 to A-10003", "A-10003", "A-1"])

    def test_file_of_another_kind(self) -> None:
        """Q1277"""
        table = "id,title\n1,Ada Mill\n"
        for payload, kind in ((table.encode(), "a table"), (table.replace(",", ";").encode("cp1250"), "a table"), (b"\xef\xbb\xbf" + table.replace(",", "\t").encode(), "a table"),
                              ("Nazwisko;Imi\u0119\nM\u0142yn;Ada\n".encode("cp1250"), "a table"), (table.encode("utf-16"), "a table"), (b'"id","title"\n"1","Ada"\n', "a table"),
                              (b"<!DOCTYPE html>\n<html><p>Ada</p>", "a web page"), (b"\n <html lang='pl'>", "a web page"), (b"<?xml version='1.0'?><gramps/>", "an XML or HTML file"),
                              (b"0 HEAD\n1 CHAR UTF-8\n0 TRLR\n", "a GEDCOM family tree"), (b"\xef\xbb\xbf0 HEAD\r\n", "a GEDCOM family tree"), ("0 HEAD\n1 CHAR UNICODE".encode("utf-16"), "a GEDCOM family tree"),
                              (b"PK\x03\x04 [Content_Types].xml xl/workbook.xml", "an Excel table"), (b"PK\x03\x04 word/document.xml", "a ZIP or office file"), (b"\xd0\xcf\x11\xe0\xa1\xb1", "an old Excel or Word file"),
                              (b"%PDF-1.4", "a PDF file"), (b'[{"id": 1}]', "a JSON list"), (b"[]", "a JSON list")):
            with self.subTest(payload=payload[:30]):
                self.export = self.case.parent / "found.bin"
                self.export.write_bytes(payload)
                code, out, err = self.command()
                self.assertEqual((code, out, err.count("\n")), (1, "", 1))
                self.assertTrue(err.startswith(f"Error: found.bin: this looks like {kind}. The import needs a JSON object that describes one search"), err)
                self.assertIn("example in --help", err)

    def test_faults_inside_a_search_file_keep_their_message(self) -> None:
        """Q1277"""
        for payload, words in ((b"", "the file is empty"), (b'{"source": "manual",}', "invalid JSON"), (b'"source": "manual", "items": []', "invalid JSON"), ("\u201csource\u201d: 1, 2".encode(), "curly quote"),
                               (b'{"source": "M\xb3yn"}', "not UTF-8 text at byte 14"), (b"plain words", "invalid JSON"), (b"Dear Ada, I found Jan; he was a miller", "invalid JSON"), (b"12", "Expected a JSON object"), (b"{}\n{}", "invalid JSON"), (b"```json\n{}\n```", "invalid JSON"),
                               (b"[}", "invalid JSON"), (b'// Ada, 1880\n{"source": "manual"}', "invalid JSON")):
            with self.subTest(payload=payload):
                self.export = self.case.parent / "found.json"
                self.export.write_bytes(payload)
                self.assertIn(words, self.command()[2])



def block(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(*parts: bytes, side: int = 16, before: bytes = b"") -> bytes:
    """Build a grey PNG scan. Each part is a block of image data."""
    if not parts:
        parts = (zlib.compress(b"".join(b"\0" + bytes((x * y) % 251 for x in range(side)) for y in range(side))),)
    return b"\x89PNG\r\n\x1a\n" + block(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 0, 0, 0, 0)) + before + b"".join(block(b"IDAT", part) for part in parts) + block(b"IEND", b"")


def flip(data: bytes, at: int) -> bytes:
    return data[:at] + bytes([data[at] ^ 1]) + data[at + 1:]


class TestDamagedPng(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def check(self, **files: bytes) -> tuple[int, list[dict]]:
        """Write the files, and return the exit code and the records of the script."""
        paths = [self.folder / name.replace("_", ".") for name in files]
        for path, data in zip(paths, files.values()):
            path.write_bytes(data)
        with redirect_stdout(io.StringIO()) as out:
            code = hash_artifact.main([*map(str, paths), "--json"])
        records = json.loads(out.getvalue())
        return code, records if isinstance(records, list) else [records]

    def test_changed_image_data(self) -> None:
        """Q1752"""
        good = png()
        code, records = self.check(a_png=good, b_png=flip(good, good.index(b"IDAT") + 20))
        self.assertEqual((code, records[0]["warning"]), (1, None))
        self.assertNotEqual(records[0]["sha256"], records[1]["sha256"])
        self.assertRegex(records[1]["warning"], "png image data is damaged.*block 1.*fresh copy")
        self.assertNotIn("incomplete", records[1]["warning"])
        three = png(b"a" * 3_000_000, b"b" * 40, b"")
        for at, number in ((three.index(b"IDAT") + 2_500_000, 1), (three.index(b"b" * 40), 2), (three.rindex(b"IDAT") + 5, 3), (three.index(b"b" * 40) + 41, 2)):
            with self.subTest(at=at):
                self.assertIn(f"block {number} ", self.check(c_png=flip(three, at))[1][0]["warning"])

    def test_sound_files_stay_quiet(self) -> None:
        """Q1752"""
        for data in (png(), png(b"a" * 3_000_000, b"b", b""), png(before=block(b"tEXt", b"Title\0Ada") + block(b"IDAX", b"x")), png() + b"\0" * 9, png(before=flip(block(b"tEXt", b"Title\0Ada"), 9)),
                     png(before=block(b"iTXt", b"IDAT" * 9))):
            with self.subTest(size=len(data)):
                self.assertEqual(self.check(a_png=data), (0, [{**self.check(a_png=data)[1][0], "warning": None}]))

    def test_short_file_keeps_its_own_advice(self) -> None:
        """Q1752"""
        good = png()
        for data in (good[:-12], good[:-5], good[:good.index(b"IDAT") + 30], flip(good, good.index(b"IDAT") + 20)[:-12]):
            with self.subTest(size=len(data)):
                code, [record] = self.check(a_png=data)
                self.assertEqual((code, record["warning"]), (1, "The png end marker is missing, so the download may be incomplete. Open the file to check."))

    def test_damaged_file_with_another_extension(self) -> None:
        """Q1752"""
        good = png()
        _, [record] = self.check(a_jpg=flip(good, good.index(b"IDAT") + 20))
        self.assertIn("expects jpeg, but bytes look like png", record["warning"])
        self.assertRegex(record["advice"], "png image data is damaged.*Rename the file to a.png or download it again")
        self.assertIn("The content can be fine", self.check(b_jpg=good)[1][0]["advice"])

    def test_large_scan_is_fast(self) -> None:
        """Q1752"""
        path = self.folder / "large.png"
        path.write_bytes(png(*[b"\x5a" * 8192] * 6000))
        start = time.process_time()
        self.assertIsNone(hash_artifact.inspect_file(path)["warning"])
        self.assertLess(time.process_time() - start, 5)


if __name__ == "__main__":
    unittest.main()
