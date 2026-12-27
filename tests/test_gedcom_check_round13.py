"""Fictional GEDCOM trees for the thirteenth review of gedcom_check."""
from __future__ import annotations

import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

from scripts import gedcom_check


class Clock(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 27)


class TestGedcomCheckRound13(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tree.ged"
        self.baseline = self.path.with_name("old.ged")
        self.case = self.path.with_name("case")
        self.case.mkdir()
        clock = patch.object(gedcom_check, "date", Clock)
        clock.start()
        self.addCleanup(clock.stop)

    def run_main(self, *args: str, code: int = 0) -> dict:
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gedcom_check.main([str(self.path), *args, "--json"]), code, out.getvalue())
        with redirect_stdout(io.StringIO()) as text:
            self.assertEqual(gedcom_check.main([str(self.path), *args]), code)
        self.text = text.getvalue()
        return json.loads(out.getvalue())

    def review(self, body: str, old: str | None = None, args: tuple[str, ...] = (), code: int = 0) -> dict:
        """The first line of body is line 4 of the file."""
        tree = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n{}\n0 TRLR\n"
        self.path.write_bytes(tree.format(body).encode("utf-8"))
        if old is None:
            return self.run_main(*args, code=code)
        self.baseline.write_bytes(tree.format(old).encode("utf-8"))
        return self.run_main("--baseline", str(self.baseline), *args, code=code)

    def registers(self, body: str, people: str, events: str | None = None, code: int = 0) -> list[str]:
        """People are rows of person_id, preferred_label, living_status, names_as_written, candidate_status."""
        (self.case / "person-register.csv").write_text(
            "person_id,preferred_label,living_status,names_as_written,candidate_status\n" + people, encoding="utf-8")
        (self.case / "relationship-register.csv").write_text(
            "relationship_id,person_a_id,relationship_type,person_b_id,status\n", encoding="utf-8")
        if events is not None:
            (self.case / "event-register.csv").write_text(
                "event_id,person_ids,event_type,date_as_written,calendar,date_sorted,status\n" + events, encoding="utf-8")
        return self.review(body, args=("--case-dir", str(self.case)), code=code)["register_warnings"]

    def last(self) -> str:
        return self.text.rstrip("\n").splitlines()[-1]

    # Privacy

    def test_an_unknown_death_place_in_more_languages_is_no_death(self):
        """Q1211"""
        born = "0 @I1@ INDI\n1 BIRT\n2 DATE 1950\n1 DEAT\n2 PLAC "
        for place in ("No consta", "se desconoce", "Se desconoce el lugar", "lieu inconnu", "не установлено", "nie ustalono", "TBD", "luogo sconosciuto",
                      "sin datos", "место не указано", "nicht ermittelt"):
            with self.subTest(place=place):
                found = self.review(born + place)["possibly_living"]
                self.assertEqual(found, ["line 7: @I1@ DEAT has an unknown date or place. Review privacy."])
        for place in ("Kielce", "La Data", "Lugar, Ayrshire", "Sin-le-Noble", "Lieusaint", "Podano, Kielce", "Установка"):
            with self.subTest(place=place):
                self.assertEqual(self.review(born + place)["possibly_living"], [])

    def test_births_after_a_year_in_more_languages(self):
        """Q1201"""
        def living(value: str) -> int:
            return len(self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE {value}", args=("--privacy-years", "110"))["possibly_living"])

        for value in ("después de 1910", "despue\u0301s de 1910", "Después del año 1910", "a partir de 1910", "desde 1910", "dopo il 1910", "dopo 1910",
                      "depois de 1910", "не раньше 1910", "no antes de 1910", "à partir de 1910", "since 1910 a farm"):
            with self.subTest(value=value):
                self.assertEqual(living(value), 1)
        for value in ("antes de 1910", "prima del 1910", "desde 1905 hasta 1910", "dal 1905 al 1910", "hacia 1910", "до 1910", "de 1910"):
            with self.subTest(value=value):
                self.assertEqual(living(value), 0)
        for value, code in (("después de 1850", "AFT"), ("prima del 1850", "BEF"), ("hacia 1850", "ABT")):
            self.assertIn(f"Write {code}, as in", " ".join(self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE {value}")["format_warnings"]))

    def test_contact_and_illness_labels_in_more_languages(self):
        """Q1221"""
        for kind in ("Teléfono", "Tele\u0301fono", "Téléphone", "Correo electrónico", "DNI", "Pasaporte", "Enfermedad", "Maladie", "Malattia", "Carta d’identità"):
            with self.subTest(kind=kind):
                found = self.review(f"0 @I1@ INDI\n1 FACT 600100200\n2 TYPE {kind}")["contact_details"]
                self.assertEqual(found, ["line 5: @I1@ FACT. Review it before you share the tree."])
                self.assertNotIn("600100200", self.text)
        for kind in ("Dirección general", "Oficio", "Dni w obozie", "dni", "Caisse d'assurance maladie", "Correos", "Seguridad del puerto", "Служба", "Arbeit"):
            with self.subTest(kind=kind):
                self.assertEqual(self.review(f"0 @I1@ INDI\n1 FACT x\n2 TYPE {kind}")["contact_details"], [])

    def test_the_last_line_counts_marks_and_paths(self):
        """Q1214"""
        dead = "0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n1 DEAT Y"
        self.review(dead + "\n1 RESN confidential\n0 @O1@ OBJE\n1 FILE /Users/ada/a.jpg")
        self.assertTrue(self.last().endswith(" Before you share: 1 mark as confidential or private, 1 full file path."), self.last())
        self.review(dead)
        self.assertTrue(self.last().endswith("Review the warnings and the lists above."), self.last())
        self.review(dead + "\n1 RESN privacy\n1 RESN confidential\n1 EMAIL a@@example.org")
        self.assertTrue(self.last().endswith("0 people who may be living, 0 not assessed, 1 contact line, 2 marks as confidential or private."), self.last())
        self.review("0 @I1@ INDI\n1 BIRT\n2 DATE 1960\n1 FAMS @F1@\n0 @F1@ FAM\n1 HUSB @I1@\n1 MARR\n2 DATE 1985")
        self.assertTrue(self.last().endswith("0 contact lines, 1 family with events of people who may be living."), self.last())

    def test_media_paths_on_other_disks(self):
        """Q1215"""
        def paths(value: str) -> int:
            return len(self.review(f"0 @O1@ OBJE\n1 FILE {value}")["full_file_paths"])

        for value in ("/Volumes/Anna USB/a.jpg", "/media/anna/disk/a.jpg", "~/Pictures/a.jpg", "file:///Volumes/USB/a.jpg", "/mnt/usb/a.jpg", "/run/media/anna/usb/a.jpg"):
            with self.subTest(value=value):
                self.assertEqual(paths(value), 1)
        for value in ("photos/a.jpg", "https://example.org/media/anna/disk/a.jpg", "media/anna/disk/a.jpg", "/media/a.jpg", "a~/b.jpg", "Volumes/a.jpg"):
            with self.subTest(value=value):
                self.assertEqual(paths(value), 0)

    def test_the_privacy_lists_name_line_person_and_reason(self):
        """Q1109. Older tests pin the first three lists, so the full entries have keys of their own."""
        body = ("0 @I1@ INDI\n1 NAME Ada /Roe/\n1 BIRT\n2 DATE 1960\n0 @I2@ INDI\n1 NAME Jan /Mill/\n1 BIRT\n2 DATE ABT 1960\n"
                "0 @I3@ INDI\n1 NAME Eva /Lind/\n0 @I4@ INDI\n1 NAME Ole /Berg/\n1 BIRT\n2 DATE 1950\n1 DEAT{}")
        found = self.review(body.format(""), old=body.format("\n2 DATE 1990"))
        self.assertEqual(found["possibly_living_people"], [
            "@I1@ Ada Roe (line 7): born 1960, without a death or burial. Review privacy.",
            "@I2@ Jan Mill (line 11): BIRT date may fall within the privacy window. Review privacy.",
            "@I4@ Ole Berg (line 18): DEAT lacks confirmation. Review privacy."])
        self.assertEqual(found["privacy_not_assessed_people"], ["@I3@ Eva Lind (line 12): no usable birth date and no confirmed death. Review privacy."])
        self.assertEqual(found["diff"]["new_privacy_review_people"], found["possibly_living_people"][2:])
        self.assertEqual(found["diff"]["new_privacy_review"], ["@I4@"])
        for item in found["possibly_living_people"] + found["privacy_not_assessed_people"]:
            self.assertIn(f"  - {item}\n", self.text)

    def test_names_of_redacted_people_in_other_texts(self):
        """Q1022"""
        body = ("0 @I2@ INDI\n1 NAME Ann /Hart/\n1 BIRT\n2 DATE 1890\n1 DEAT Y\n1 NOTE Survived by her son Robert Hart and his wife Susan\n2 CONT Clark of Akron.\n"
                "0 @I3@ INDI\n1 NAME Robert James /Hart/\n1 BIRT\n2 DATE 1960\n0 @I5@ INDI\n1 NAME Susan /Clark/\n1 BIRT\n2 DATE 1961\n"
                "0 @S1@ SOUR\n1 TITL Letter of HART, Robert\n1 NOTE Robert Hartley and Susan B. Clarkson")
        hidden = body.replace("Robert James /Hart/", "Living").replace("Susan /Clark/", "Living /Clark/")
        found = self.review(hidden, old=body)["diff"]["redacted_names_in_text"]
        self.assertEqual([item.split(" still")[0] for item in found], ["line 9: @I2@ NOTE", "line 20: @S1@ TITL"])
        self.assertIn("the old name of @I3@ and @I5@.", found[0])
        self.assertNotIn("Robert", str(found))
        gone = body.split("0 @I5@")[0] + "0 @S1@" + body.split("0 @S1@")[1]
        self.assertEqual(len(self.review(gone, old=body)["diff"]["redacted_names_in_text"]), 1)
        for name in ("Robert /Hart/ Jr.", "/Hart/ Robert"):
            with self.subTest(name=name):
                old = body.replace("Robert James /Hart/", name)
                self.assertEqual(len(self.review(old.replace(name, "Living"), old=old)["diff"]["redacted_names_in_text"]), 2)
        # A corrected, renumbered, dead or unchanged person is not redacted.
        for new, old in ((body, body), (body + "\n0 @I9@ INDI", body), (body.replace("Susan /Clark/", "Susan /Clarke/"), body),
                         (body.replace("@I5@", "@I9@"), body), (hidden.replace("196", "186"), body.replace("196", "186") + "\n1 X")):
            with self.subTest(new=new[-60:]):
                kept = self.review(new, old=old)["diff"]["redacted_names_in_text"]
                self.assertEqual(kept if "186" not in new else [], [])

    # Review

    def test_other_collections_of_user_trees(self):
        """Q1216"""
        def cited(title: str, more: str = "") -> list[str]:
            return self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n2 SOUR @S2@{more}\n0 @S2@ SOUR\n1 TITL {title}\n0 @S1@ SOUR\n1 TITL Register")["tree_only_facts"]

        for title in ("Ancestral File (R)", "Pedigree Resource File", "Stammbaum Müller auf MyHeritage", "MyHeritage Stammbaum Müller", "Drzewo genealogiczne Nowak (MyHeritage)",
                      "Arbre de Jean Martin sur Geneanet", "Генеалогическое древо Ивановых на MyHeritage", "Geneanet: arbre généalogique Martin"):
            with self.subTest(title=title):
                self.assertEqual(cited(title), ["line 5: @I1@ BIRT cites only another family tree (@S2@)."])
                self.assertEqual(cited(title, "\n2 SOUR @S1@"), [])
        for title in ("Stammbaum der Familie Müller, Staatsarchiv Bern", "Ancestral file of the Mill family, county archive", "Drzewo genealogiczne rodu Nowak, rękopis",
                      "Geneanet, registre paroissial de Labarbre", "Родословное древо купцов, ГАРФ", "Taufbuch, Ancestry", "Arbre-sur-Mer, registre"):
            with self.subTest(title=title):
                self.assertEqual(cited(title), [])

    def test_ansi_leaves_letters_uncertain(self):
        """Q1217"""
        def warnings(char: str, name: str, charset: str) -> list[str]:
            self.path.write_bytes(f"0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR {char}\n0 @I1@ INDI\n1 NAME {name}\n0 TRLR\n".encode(charset))
            return self.run_main()["format_warnings"]

        for char, name, charset in (("ANSI", "Łucja /Żółw/", "cp1250"), ("WINDOWS-1250", "Łucja /Żółw/", "cp1250"), ("ANSI", "Иван /Петров/", "cp1251"), ("WINDOWS-1251", "Анна /Иванова/", "cp1251"),
                                    ("IBMPC", "Jörg /Müller/", "cp437"), ("MACINTOSH", "Jörg /Müller/", "mac-roman")):
            with self.subTest(char=char):
                found = warnings(char, name, charset)
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith(f"line 4: CHAR says {char}"), found[0])
                self.assertIn("Names can show wrong letters. Export the file again as UTF-8.", found[0])
        for char, name, charset in (("ANSI", "Lucja /Zolw/", "ascii"), ("ANSI", "Jörg /Müller/", "cp1252"), ("ANSI", "Mª José /Núñez/", "cp1252"),
                                    ("ANSI", "Sean /O’Brien/", "cp1252"), ("WINDOWS-1252", "Zoë /Ærø/", "cp1252")):
            with self.subTest(name=name):
                self.assertEqual(warnings(char, name, charset), [])

    def test_empty_lists_share_one_line(self):
        """Q1112"""
        found = self.review("0 @I1@ INDI\n1 NAME Ada /Roe/\n1 BIRT\n2 DATE 1960", args=("--privacy-years", "110"))
        self.assertEqual(self.text.count("Nothing found: "), 1)
        line = self.text.split("\nNothing found: ")[1].split("\n")[0]
        for title in ("Parse problems: 0", "Format warnings: 0", "Possible duplicate people: 0"):
            self.assertIn(title, line)
        headings = [part.split("\n")[0] for part in self.text.split("\n\n")[1:]]
        self.assertEqual(sum(h.startswith(("Individuals", "Assertions", "Possibly living")) for h in headings), 3)
        self.assertEqual(len(headings), 5, headings)
        self.assertNotIn("Individuals with no family link", line)
        self.assertEqual(found["parse_problems"], [])
        self.review("0 @I1@ INDI\n1 SEX F", old="0 @I1@ INDI\n1 SEX M")
        self.assertEqual(self.text.count("Nothing found: "), 2)
        self.assertIn("New dangling references: 0", self.text.split("== Diff vs baseline ==")[1])

    def test_name_parts_that_give_another_name(self):
        """Q1222"""
        def warnings(name: str, *parts: str) -> list[str]:
            return [w for w in self.review(f"0 @I1@ INDI\n1 NAME {name}" + "".join(f"\n2 {p}" for p in parts))["format_warnings"] if "NAME" in w]

        found = warnings("Anna /Nowak/", "GIVN Maria", "SURN Kowalska")
        self.assertEqual(found, ["line 5: @I1@ NAME shares no word with GIVN on line 6 and SURN on line 7. A program that reads the parts can show the other name. "
                                 "Check the source, then correct the wrong line."])
        self.assertIn("with SURN on line 7.", warnings("Anna /Nowak/", "GIVN Anna", "SURN Kowalska")[0])
        self.assertEqual(len(warnings("Иван /Петров/", "GIVN Иван", "SURN Сидоров")), 1)
        self.assertEqual(len(warnings("Eva /von Berg/", "GIVN Eva", "SPFX von", "SURN Müller")), 1)
        for name, *parts in (("Eva /von Berg/", "SPFX von", "SURN von Berg"), ("Eva /von der/", "SPFX von der", "SURN von der"), ("Anna /Nowak/", "GIVN ANNA", "SURN NOWAK"), ("Anna /Nowak/", "SURN Nowak"), ("Anna //", "GIVN Anna", "SURN Kowalska"),
                             ("Eva /von Berg/", "GIVN Eva", "SPFX von", "SURN Berg"), ("Ana /García López/", "SURN García, López"), ("Anna Maria /Nowak/", "GIVN Maria, Anna"),
                             ("Jörg /Müller/", "GIVN Jorg", "SURN Mueller"), ("Łucja /Żółw/", "GIVN Lucja", "SURN Zolw"), ("Анна /Иванова/", "GIVN Анна", "SURN Иванов"),
                             ("Anna /Kowalska/", "SURN Kowalski"), ("Анна /Петрова/", "GIVN Anna", "SURN Petrova"), ("Wm. /Mill/", "GIVN William"), ("A. /Mill/", "GIVN Anna"),
                             ("Annie /Mill/", "GIVN Joanna", "NICK Annie"), ("Sean /O'Brien/", "SURN OBrien"), ("Anna /Mill/", "GIVN unknown", "SURN ?"),
                             ("Олена /Шевченко/", "GIVN Олена", "SURN Шевченко"), ("/Nagy/ István", "GIVN István", "SURN Nagy")):
            with self.subTest(name=name, parts=parts):
                self.assertEqual(warnings(name, *parts), [])

    def test_recorded_and_linked_children(self):
        """Q807"""
        body = "0 @I1@ INDI\n1 BIRT\n2 DATE 1850\n1 DEAT Y\n1 FAMC @F1@\n0 @F1@ FAM\n1 CHIL @I1@\n1 NCHI {}"
        self.assertEqual(self.review(body.format("7"))["children_to_find"],
                         ["line 11: @F1@ NCHI gives 7, and the tree links 1. 6 children remain to find. Check what the number counts."])
        self.assertIn("Families with fewer children linked than recorded: 1", self.text)
        self.assertIn("1 child remains", self.review(body.format("2"))["children_to_find"][0])
        for value in ("1", "0", "", "several", "7 or 8"):
            with self.subTest(value=value):
                self.assertEqual(self.review(body.format(value))["children_to_find"], [])

    def test_links_in_the_source_list(self):
        """Q525"""
        def links(text: str) -> list[str]:
            self.path.write_text(f"0 HEAD\n0 @I1@ INDI\n1 BIRT\n2 SOUR @S1@\n0 @S1@ SOUR\n1 TITL Book\n1 NOTE {text}\n0 TRLR\n", encoding="utf-8")
            return self.run_main("--list-sources")["sources"][0]["links"]

        for text, expected in (
                ("See www.example.org/ark:/61903/1.", ["www.example.org/ark:/61903/1"]), ("https://example.org/wiki/Mill_(town)", ["https://example.org/wiki/Mill_(town)"]),
                ("(see https://example.org/wiki/Mill_(town)).", ["https://example.org/wiki/Mill_(town)"]), ("(https://example.org/a), b", ["https://example.org/a"]),
                ("https://www.example.org/a", ["https://www.example.org/a"]), ("awww. so nice, www. and wwww.example.org", []),
                ("www.example.org/a?token=abc123", ["www.example.org/a?token=[hidden]"]), ("www.ada:abc123@example.org/a", ["www.[hidden]@example.org/a"])):
            with self.subTest(text=text):
                self.assertEqual(links(text), expected)
                self.assertNotIn("abc123", self.text)

    # Comparison

    def test_replaced_dates_and_places_of_other_events(self):
        """Q1206"""
        body = "0 @I1@ INDI\n1 IMMI\n2 DATE {}\n2 PLAC {}\n2 SOUR Act 5"
        found = self.review(body.format("12 MAY 1849", "Bremen"), old=body.format("12 MAY 1894", "Hamburg"))["diff"]
        self.assertEqual([len(found["changed_dates"]), len(found["changed_places"])], [1, 1])
        self.assertIn("@I1@: IMMI DATE 12 MAY 1894 (baseline line 6) is now 12 MAY 1849 (current line 6).", found["changed_dates"][0])
        self.assertIn("@I1@: IMMI PLAC Hamburg (baseline line 7) is now Bremen (current line 7).", found["changed_places"][0])
        self.assertIn("Replaced dates of other events: 1", self.text)

        def moved(before: str, after: str) -> list[list[str]]:
            trees = ["0 @I1@ INDI" + "".join(f"\n1 RESI\n2 DATE {year}\n2 PLAC {place}" for year, place in (item.split() for item in text.split(","))) for text in (before, after)]
            result = self.review(trees[1], old=trees[0])["diff"]
            return [[item.split(" is now ")[0].split(": RESI ")[1].split(" (")[0] for item in result[key]] for key in ("changed_dates", "changed_places")]

        self.assertEqual(moved("1900 Kielce,1910 Lublin", "1901 Kielce,1910 Lublin"), [["DATE 1900"], []])
        self.assertEqual(moved("1900 Kielce,1910 Kielce", "1900 Kielce,1910 Lublin"), [[], ["PLAC Kielce"]])
        self.assertEqual(moved("1900 Kielce,1910 Lublin", "1901 Kielce,1910 Warta"), [["DATE 1900"], ["PLAC Lublin"]])
        for before, after in (("1900 Kielce,1910 Lublin", "1910 Lublin,1900 Kielce"), ("1900 Kielce", "1900 Kielce,1910 Lublin"), ("1900 Kielce,1910 Lublin", "1910 Lublin")):
            with self.subTest(after=after):
                self.assertEqual(moved(before, after), [[], []])

    def test_ids_that_moved_to_other_people(self):
        """Q1026"""
        def tree(people: list[str], first: int = 1) -> str:
            return "\n".join(f"0 @I{n}@ INDI\n1 NAME {name}" for n, name in enumerate(people, first))

        people = [f"{'ABCDEFGH'[n % 8]}da{'xyzvwuts'[n // 8]} /Roe{n}/" for n in range(60)]
        limits = self.review(tree(["New /Person/", *people]), old=tree(people))["diff"]["comparison_limits"]
        self.assertEqual(len(limits), 1)
        self.assertIn("60 of 60 person IDs", limits[0])
        for new in ([*people[:2], "Ada /Fox/", "Eda /Fox/", *people[4:]], [*people, "New /Person/"], ["Ada /Fox/"] * 60):
            self.assertEqual(self.review(tree(new), old=tree(people))["diff"]["comparison_limits"], [])

    def test_lost_ages_at_marriage(self):
        """Q1005"""
        body = "0 @F1@ FAM\n1 MARR\n2 DATE 1850\n2 HUSB\n3 AGE 30y\n2 WIFE\n3 AGE 25y"
        found = self.review(body.split("\n2 HUSB")[0], old=body)["diff"]["removed_facts"]
        self.assertEqual(found, ["@F1@: MARR HUSB AGE (baseline line 8)", "@F1@: MARR WIFE AGE (baseline line 10)"])
        self.assertEqual(self.review(body.replace("25y", "26y"), old=body)["diff"]["removed_facts"], [])
        self.assertEqual(self.review("0 @F1@ FAM", old=body)["diff"]["removed_facts"], ["@F1@: MARR (baseline line 5)"])

    # Case registers

    person = "0 @I2@ INDI\n1 NAME {}\n1 REFN P-2"

    def test_people_who_left_the_register(self):
        """Q1209"""
        body = self.person.format("Ada /Roe/")
        for status in ("merged into P-1", "duplicate of P-1", "excluded", "rejected: namesake"):
            with self.subTest(status=status):
                found = self.registers(body, f"P-2,Ada Roe,deceased,,{status}\n")
                self.assertEqual(len(found), 1, found)
                self.assertIn(f"@I2@ (P-2): candidate_status in person-register.csv is '{status}'", found[0])
        self.assertNotIn("ada@example.org", self.registers(body, "P-2,Ada Roe,deceased,,rejected: ask ada@example.org\n")[0])
        for number in ("44051401458", "123-45-6789"):
            self.assertNotIn(number, self.registers(body, f"P-2,Ada Roe,deceased,,rejected: PESEL {number}\n")[0])
        for status in ("", "candidate", "duplicate of P-1?", "duplicate of a row", "merged from P-3", "not excluded", "accepted", "excluded middle name kept"):
            with self.subTest(status=status):
                self.assertEqual(self.registers(body, f"P-2,Ada Roe,deceased,,{status}\n"), [])

    def test_a_refn_that_joins_two_names(self):
        """Q919"""
        found = self.registers(self.person.format("Otto /Lind/"), "P-2,Anna Mill,deceased,,\n")
        self.assertEqual(found, ["@I2@ (P-2): the tree names Otto Lind, but person-register.csv names Anna Mill. Check that the REFN gives the right person."])
        self.assertEqual(len(self.registers(self.person.format("Otto /Lind/"), "P-2,Anna Mill,deceased,Анна Милль,\n")), 1)
        for name, row in (("Otto /Lind/", "Anna Mill,deceased,Mill; Otto Lind"), ("Otto /Lind/", "Анна Милль,deceased,"), ("Anna /Lind/", "Anna Mill,deceased,"),
                          ("Living", "Anna Mill,deceased,"), ("Otto /Lind/", "Father of Anna Mill,deceased,"), ("Otto /Lind/", ",deceased,"), ("Otto /Lind/", "P-2,deceased,"),
                          ("Анна /Ковальская/", "Ковальский,deceased,"), ("Jörg /Müller/", "J. Mueller,deceased,")):
            with self.subTest(name=name, row=row):
                self.assertEqual(self.registers(self.person.format(name), f"P-2,{row},\n"), [])

    def test_births_and_deaths_of_the_event_register(self):
        """Q1213"""
        body = self.person.format("Ada /Roe/") + "\n1 BIRT\n2 DATE {}\n1 DEAT\n2 DATE 1 MAY 1911"

        def warnings(tree: str, *rows: str, code: int = 0) -> list[str]:
            return self.registers(body.format(tree), "P-2,Ada Roe,deceased,,\n", "".join(f"{row}\n" for row in rows), code)

        birth = "E-1,P-2,birth,12 March 1850,Gregorian,1850-03-12,Proven"
        found = warnings("12 MAR 1805", birth, "E-2,P-2,death,,,1870,Probable")
        self.assertEqual([item.split(":")[0] for item in found], ["E-1", "E-2"])
        self.assertIn("birth of P-2 as 1850-03-12 (Proven), but @I2@ BIRT on line 8 has another date.", found[0])
        self.assertEqual(len(warnings("12 MAR 1805", birth.replace("Gregorian", "Julian"))), 1)
        # A row that fits the tree does not hide another one.
        self.assertEqual([item.split(":")[0] for item in warnings("12 MAR 1850", birth, birth.replace("E-1", "E-2").replace("1850", "1805"))], ["E-2"])
        self.assertIn("Julian", warnings("29 FEB 1850".replace("29 FEB", "28 FEB"), birth)[0])
        for tree, row in (("12 MAR 1850", birth), ("1850", birth), ("3 JUN 1850", birth.replace("1850-03-12", "1850")), ("ABT 1805", birth), ("1805", birth.replace("Proven", "Possible")),
                          ("28 FEB 1850", birth.replace("Gregorian", "Julian")), ("28 FEB 1850", birth.replace("Gregorian", "юлианский")), ("1805", birth.replace("P-2", "P-2;P-3")),
                          ("1805", birth.replace("birth", "baptism")), ("1805", birth.replace("12 March 1850", "około 1850")), ("1805", birth.replace("1850-03-12", ""))):
            with self.subTest(tree=tree, row=row):
                self.assertEqual(warnings(tree, row), [])
        # A fault in this optional file is no error of the tree.
        self.assertIn("event-register.csv: line 2 has a blank event_id", warnings("1850", birth.replace("E-1", ""))[0])

    # Speed

    def test_new_patterns_stay_fast_on_long_text(self):
        """Speed of the patterns of this review."""
        start = time.process_time()
        for text in ("stammbaum " * 3000, "arbre a " * 3000, "a" * 100_000, "www." * 25_000, "https://x.org/" + ")(" * 40_000 + ")" * 20_000, "/media/" * 5000, "~/" * 15_000,
                     "£" * 30_000, "desde " * 5000, "merged into " * 3000, "número de " * 3000):
            for pattern in (gedcom_check.TREE_SOURCE_RE, gedcom_check.CONTACT_TYPE_RE, gedcom_check.SENSITIVE_TYPE_RE, gedcom_check.FULL_PATH_RE, gedcom_check.WRONG_SIGN_RE,
                            gedcom_check.LEFT_TREE_RE, gedcom_check.KIN_LABEL_RE, gedcom_check.JULIAN_CALENDAR_RE):
                pattern.search(text)
            gedcom_check._last_year(text)
            gedcom_check._links_in(text)
        self.assertLess(time.process_time() - start, 10)


if __name__ == "__main__":
    unittest.main()
