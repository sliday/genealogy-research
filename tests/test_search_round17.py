"""Check the search for all people of a register, and the labels of images in a scan log, on fictional data."""
import csv
import io
import json
import shlex
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from scripts import htr_search as htr
from scripts import scan_log

FIELDS = ("person_id", "preferred_label", "living_status", "names_as_written", "normalized_name_variants", "birth_estimate",
          "death_estimate", "candidate_status", "notes")
PAGE = ('<PcGts xmlns="http://schema.primaresearch.org/PAGE/gts/pagecontent/2013-07-15"><Page imageFilename="scan7.jpg"><TextRegion>{}'
        "</TextRegion></Page></PcGts>")
LINE = '<TextLine custom="{}"><TextEquiv><Unicode>{}</Unicode></TextEquiv></TextLine>'


class People(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.pages = self.root / "pages"
        self.pages.mkdir()
        self.register = self.root / "person-register.csv"

    def write(self, name, text):
        path = self.pages / name
        path.write_text(text, encoding="utf-8")
        return path

    def people(self, *rows):
        """Write one row per person: a label of a dead person, or a dict of fields."""
        with self.register.open("w", encoding="utf-8", newline="") as handle:
            table = csv.DictWriter(handle, FIELDS)
            table.writeheader()
            for number, row in enumerate(rows, 1):
                row = {"preferred_label": row} if isinstance(row, str) else row
                table.writerow({"person_id": f"P-{number:04}", "living_status": "deceased", **row})

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = htr.main([str(a) for a in args])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def search(self, *args):
        return self.run_main(self.pages, "--people", self.register, *args)

    def report(self, *args):
        code, out, err = self.search(*args, "--json")
        self.assertIn(code, (0, 1), err)
        return json.loads(out)

    def full(self, text, *people):
        """Return the IDs of the people whose full name the search finds in one page."""
        self.people(*people)
        self.write("p.txt", text)
        return [entry["person_id"] for entry in self.report()["people"]]

    def alone(self, text, *people):
        """Return the surnames that the search finds alone in one page."""
        self.people(*people)
        self.write("p.txt", text)
        return [entry["surname"] for entry in self.report()["surname_only"]]


class TestGroups(People):
    def test_pages_are_grouped_by_person_with_the_text(self):
        """Q1616"""
        self.people("Jan Kowalski", "Rozalia Zimmer", "Tekla Banasik")
        self.write("p1.txt", "Chrzest 12\nświadkowie Jan Kowalski i Rozalia Zimmer\n")
        self.write("p2.txt", "ojciec chrzestny Jan Kowalski\n")
        self.write("p3.txt", "bez nazwisk\n")
        code, out, _ = self.search()
        self.assertEqual(code, 0)
        self.assertIn("People searched: 3 of 3", out)
        first, second = out.index("P-0001  Jan Kowalski: 2 pages"), out.index("P-0002  Rozalia Zimmer: 1 page")
        self.assertLess(first, second)
        self.assertEqual(out[first:second].count("Jan Kowalski"), 3)
        self.assertIn("p2.txt [edits=0] 'ojciec chrzestny Jan Kowalski'", out[first:second])
        self.assertIn("No full name found for 1 person: P-0003.", out)
        self.assertRegex(out, "lead to read on the scan image, never an identification")
        report = self.report()
        self.assertEqual([(p["person_id"], p["name"], p["pages_matched"]) for p in report["people"]],
                         [("P-0001", "Jan Kowalski", 2), ("P-0002", "Rozalia Zimmer", 1)])
        self.assertEqual(report["people"][1]["matches"][0]["line"], "świadkowie Jan Kowalski i Rozalia Zimmer")
        self.assertEqual((report["people_without_match"], report["pages_total"], report["pages_matched"]), (["P-0003"], 3, 2))
        self.assertIn("never an identification", report["note"])

    def test_given_name_alone_gives_no_hit(self):
        """Q1616"""
        self.assertEqual(self.full("Anna, Maria, Jan i Anna wdowa", "Anna Nowak", "Maria Zimmer"), [])
        self.assertEqual(self.report()["surname_only"], [])

    def test_surname_alone_is_a_weaker_hit(self):
        """Q1616"""
        self.people("Anna Nowak", "Piotr Nowak", "Jan Zimmer")
        self.write("p1.txt", "wdowa Nowakowa\nTomasz Nowak gospodarz\n")
        self.write("p2.txt", "Anna Nowak\n")
        report = self.report()
        self.assertEqual([p["person_id"] for p in report["people"]], ["P-0001"])
        weak = report["surname_only"]
        self.assertEqual([(w["surname"], w["person_ids"], w["pages_matched"]) for w in weak], [("Nowak", ["P-0001", "P-0002"], 1)])
        self.assertEqual(weak[0]["matches"][0]["page"], "p1")
        _, out, _ = self.search()
        self.assertLess(out.index("P-0001  Anna Nowak"), out.index("Surname alone (weaker"))
        self.assertIn("Nowak (P-0001, P-0002): 1 page", out)

    def test_a_surname_that_is_also_a_given_name_or_a_word_stays_quiet(self):
        """Q1616"""
        self.assertEqual(self.alone("Adam i Ewa\nAdam Zimmer\n", "Jan Adam", "Ewa Paul"), [])
        self.assertEqual(self.full("syn Jan Adam\n", "Jan Adam"), ["P-0001"])
        # Labels can start with the surname.
        self.assertEqual(self.alone("Иванъ и Анна\nIstván\nMaria\n", "Мельник Иван", "Коваль Анна", "Nagy István", "Zimmer Maria", "NN Banasik"), [])
        self.assertEqual(self.alone("Мельникъ Семенъ\nNagy Pál\nBanasik\n", "Мельник Иван", "Nagy István", "NN Banasik"), ["Мельник", "Nagy", "Banasik"])
        # A small letter, a near spelling and a longer name are no surname alone.
        for text in ("nowa wieś i nowak", "Nowik gospodarz", "Tomasz Nowakowski", "we wsi Nowakowo"):
            with self.subTest(text=text):
                self.assertEqual(self.alone(text, "Anna Nowak"), [])

    def test_long_lists_are_cut_with_a_count(self):
        """Q1616"""
        self.people("Jan Kowalski")
        for number in range(9):
            self.write(f"a{number}.txt", f"Jan Kowalski {number}\n")
            self.write(f"b{number}.txt", f"Zenon Kowalski {number}\n")
        _, out, _ = self.search("--top", "3")
        self.assertIn("P-0001  Jan Kowalski: 9 pages, 3 shown. Raise --top to see more", out)
        self.assertEqual(out.count("[edits=0]"), 3)
        self.assertIn("and 6 more pages. See them with --term \"Kowalski\"", out)
        _, out, _ = self.search()
        self.assertIn("and 4 more pages", out)
        self.assertEqual(len(self.report()["surname_only"][0]["matches"]), 9)
        report = self.report("--top", "0")
        self.assertEqual((report["people"][0]["pages_matched"], report["people"][0]["matches"]), (9, []))

    def test_a_line_on_many_pages_comes_last(self):
        """Q1616 with Q1156: the signature of a priest fills the list of a person with a like name."""
        self.people("Wincenty Szczepański", "Jan Kowalski")
        for number in range(12):
            self.write(f"a{number:02}.txt", f"Jan Kowalski {number}\nKs. Wincenty Szczepanik\n")
        self.write("b.txt", "Ks. Wincenty Szczepanik\nWincenty Szczepańsky z Lipna\n")
        self.write("c.txt", "Wincenty Szczepańska\nKs. Wincenty Szczepanik\n")
        self.write("d.txt", "Ks. Wincenty Szczepanik\nWincenty Szczepanjk\n")
        report = self.report("--top", "4")
        found = report["people"][0]
        self.assertEqual([match["page"] for match in found["matches"]], ["b", "c", "d", "a00"])
        self.assertEqual([match.get("on_repeated_line") for match in found["matches"]], [None, None, None, True])
        self.assertEqual((found["pages_matched"], found["matches"][3]["edits"]), (15, 1))
        self.assertEqual(report["repeated_lines"], [{"person_id": "P-0001", "line": "Ks. Wincenty Szczepanik", "edits": 1, "pages": 13}])
        self.assertNotIn("on_repeated_line", json.dumps(report["people"][1]))
        out = self.search("--top", "4")[1]
        self.assertIn("  The same line is the nearest match on 13 pages (edits=1): 'Ks. Wincenty Szczepanik'. It can be a signature or printed text. "
                      "Pages without another match come last.\n", out)
        self.assertEqual(out.count("Szczepanik'"), 1)
        self.assertIn("a00.txt [edits=1] [same line as on 13 pages]", out)
        self.assertNotIn("The same line", self.search("--top", "0")[1])

    def test_an_exact_name_on_many_pages_keeps_its_place(self):
        """Q1616 with Q1156"""
        self.people("Wincenty Szczepanik", "Jan Lis")
        for number in range(12):
            self.write(f"a{number:02}.txt", "Ks. Wincenty Szczepanik\n")
        for number in range(9):
            self.write(f"b{number:02}.txt", "Jan Lisz\nJan Liss\n")
        report = self.report()
        self.assertEqual(report["repeated_lines"], [])
        self.assertNotIn("on_repeated_line", json.dumps(report))

    def test_a_repeated_line_hides_a_living_person(self):
        """Q1616 with Q1156"""
        self.people("Wincenty Szczepański", {"preferred_label": "Zenobia Wrona", "living_status": "living"})
        for number in range(12):
            self.write(f"a{number:02}.txt", "Ks. Wincenty Szczepanik i Zenobia Wrona\n")
        text = self.search()[1] + json.dumps(self.report())
        self.assertNotIn("Wrona", text)
        self.assertIn("Szczepanik i [name withheld]'", text)

    def test_a_short_start_of_a_wrapped_surname(self):
        """Q1616: the index of surnames had no entry for the two letters before the line end."""
        self.people("Jan Kowalski")
        self.write("p.txt", "Jan Ko\nwalski\n")
        match = self.report()["people"][0]["matches"][0]
        self.assertEqual((match["line"], match["edits"], match["joined_without_hyphen"]), ("Jan Ko | walski", 0, True))
        self.assertEqual(self.full("Янъ Ко\nвальскій\n", "Ян Ковальский"), ["P-0001"])
        # Another person can have the first part as a surname.
        self.assertEqual(self.full("Jan Kowal\nski\n", "Jan Kowalski", "Piotr Kowal"), ["P-0001"])
        self.assertEqual(self.full("Jan Kowal\nski\n", "Jan Kowalski", "Jan Kowal"), ["P-0001", "P-0002"])
        for text in ("Jan K\nowalski", "Jan Ko\nNowak", "Jan Ko\nwal", "Jan ko\nwalski", "Jan Ko, \nwalski", "Jan Ko walski"):
            with self.subTest(text=text):
                self.assertEqual(self.full(text + "\n", "Jan Kowalski"), [])
        self.write("p.txt", "Jan Ko\nwalski\n")
        self.assertEqual(self.report("--max-edits", "0")["people"], [])

    def test_a_blank_row_inside_a_hyphenated_name(self):
        """Q1616 with Q409: the page text lost no part of the name, so the search shows it as a guess, as --term does."""
        self.people("Jan Kowalski")
        self.write("p.txt", "Lis\nJan Kowal-\n\nski\n")
        match = self.report("--locations")["people"][0]["matches"][0]
        self.assertEqual(match, {"page": "p", "source_file": str(self.pages / "p.txt"), "edits": 0, "line": "Jan Kowal- | ski", "joined_without_hyphen": True,
                                 "transcription_lines": [2, 3], "file_lines": [2, 4]})
        for text in ("Jan Kowal-\n\nSki\n", "Jan Kowal-\n\nNowak\n", "Jan Kowal- ski\n"):
            with self.subTest(text=text):
                self.assertEqual(self.full(text, "Jan Kowalski"), [])


class TestFormats(People):
    """Q1455: one page in several formats counts once, but no reading of it may go lost."""

    def count(self, files, term, *args):
        for old in self.pages.iterdir():
            old.unlink()
        for name, text in files.items():
            self.write(name, text)
        report = json.loads(self.run_main(self.pages, "--term", term, "--json-field", "text", "--json-field", "alternative", "--json", *args)[1])
        return report["pages_total"], report["pages_matched"], len(report["other_formats"])

    def test_another_reading_in_another_format(self):
        page = PAGE.format(LINE.format("", "John Smith"))
        both = PAGE.format('<TextLine><TextEquiv index="0"><Unicode>John Smith</Unicode></TextEquiv><TextEquiv index="1"><Unicode>Jane Smith</Unicode></TextEquiv></TextLine>')
        rows = [json.dumps({"lines": [{"text": "John Smith", "alternative": other}]}) for other in ("Jane Smith", "John  Smith", "")]
        self.assertEqual(self.count({"1.xml": page, "1.json": rows[0]}, "Jane", "--max-edits", "0"), (2, 1, 0))
        self.assertEqual(self.count({"1.xml": page, "1.json": rows[0], "1.txt": "John Smith\n"}, "Jane", "--max-edits", "0"), (2, 1, 1))
        # The page that comes first holds each reading of the others.
        for files in ({"1.xml": both, "1.txt": "John Smith\n"}, {"1.xml": both, "1.json": rows[0]}, {"1.json": rows[0], "1.txt": "John Smith\n"}):
            with self.subTest(files=files):
                self.assertEqual(self.count(files, "Jane", "--max-edits", "0"), (1, 1, 1))
        for row in rows[1:]:
            self.assertEqual(self.count({"1.xml": page, "1.json": row}, "John"), (1, 1, 1))

    def test_known_name_in_another_reading(self):
        self.write("1.xml", PAGE.format(LINE.format("", "John Smith")))
        self.write("1.json", json.dumps({"lines": [{"text": "John Smith", "alternative": "Jane Smith"}]}))
        self.register.write_text("file,term\n1,Jane\n1,John\n", encoding="utf-8")
        report = json.loads(self.run_main(self.pages, "--known", self.register, "--max-edits", "0", "--json-field", "text", "--json-field", "alternative", "--json")[1])
        self.assertEqual([entry["term"] for entry in report["found"]], ["Jane", "John"])


class TestSuggestedCommands(People):
    def test_names_of_text_fields(self):
        """Q1273: a field name must reach the search unchanged, so signs that a shell expands stand in single quotes."""
        for field, shown in (("transcript", "transcript"), ("page text", '"page text"'), ("l'acte", '"l\'acte"'), ("текст", '"текст"')):
            with self.subTest(field=field):
                self.assertIn(f"use --json-field {shown}.", self.failure([{field: "Jan Lis"}]))
        for field in ('a "b" c', "a $HOME", "a `id`", "a\\", "a\\ b", 'l\'a "b"', "a!b"):
            with self.subTest(field=field):
                command = self.failure([{field: "Jan Lis"}]).split("text, use ")[1][:-1]
                self.assertEqual(shlex.split(command), ["--json-field", field])
                self.assertIn("'", command)

    def failure(self, data):
        path = self.write("p.json", json.dumps(data))
        return json.loads(self.run_main(path, "--term", "Kowalski", "--json")[1])["pages_failed"][0]

    def test_surname_with_an_apostrophe(self):
        """Q1273"""
        self.people("Jan O'Brien")
        for number in range(6):
            self.write(f"p{number}.txt", f"Piotr O'Brien {number}\n")
        self.assertIn("See them with --term \"O'Brien\"\n", self.search()[1])


class TestWhoIsSearched(People):
    def test_living_people_are_counted_without_their_names(self):
        """Q1616"""
        self.people("Jan Kowalski", {"preferred_label": "Zenobia Wrona", "living_status": "living"},
                    {"preferred_label": "Bogumił Czapla", "living_status": "unknown"}, {"preferred_label": "Iga Sowa", "living_status": ""},
                    {"preferred_label": "Tekla Dudek", "living_status": "unknown", "birth_estimate": "1850"},
                    {"preferred_label": "Olga Szpak", "living_status": "Living", "birth_estimate": "1850"},
                    {"preferred_label": "Igor Gil", "living_status": "unknown", "birth_estimate": "after 1850"})
        self.write("p.txt", "Zenobia Wrona\nBogumił Czapla\nIga Sowa\nTekla Dudek\nOlga Szpak\nIgor Gil\n")
        for args in ((), ("--json",)):
            _, out, err = self.search(*args)
            self.assertRegex(out, "5")
            for word in ("Wrona", "Czapla", "Sowa", "Szpak", "Gil", "P-0002", "P-0003", "P-0004", "P-0006", "P-0007"):
                self.assertNotIn(word, out + err)
        report = self.report()
        self.assertEqual([p["person_id"] for p in report["people"]], ["P-0005"])
        self.assertEqual((report["people_total"], report["people_searched"]), (7, 2))
        self.assertEqual(report["people_not_searched"], {"living_or_possibly_living": 5, "merged_or_excluded": 0, "without_full_name": []})
        self.assertIn("5 people who are or may be living", self.search()[1])

    def test_a_living_person_named_with_term_is_searched(self):
        """Q1616"""
        self.people("Jan Kowalski", {"preferred_label": "Zenobia Wrona", "living_status": "living"},
                    {"preferred_label": "Iga Wrona", "living_status": "living"})
        self.write("p.txt", "Zenobia Wrona i Iga Wrona\n")
        for term in ("Zenobia Wrona", "Wrona, Zenobia", "Zenobja Wrona|Zenobia Wrona"):
            with self.subTest(term=term):
                report = self.report("--term", term)
                self.assertEqual([p["person_id"] for p in report["people"]], ["P-0002"])
                self.assertEqual(report["people_not_searched"]["living_or_possibly_living"], 1)

    def test_a_term_opens_the_search_for_the_whole_name_only(self):
        """Q1616: another living person can share one part of the name."""
        def searched(term, *labels):
            self.people("Jan Kowalski", *({"preferred_label": label, "living_status": "living"} for label in labels))
            self.write("p.txt", "\n".join(labels) + "\n")
            code, out, err = self.search("--term", term, "--json")
            for label in labels:
                self.assertNotIn(label, err)
            return [p["person_id"] for p in json.loads(out)["people"]] if code != 2 else None

        self.assertEqual(searched("Anna-Maria Nowak", "Anna-Maria Nowak", "Anna-Zofia Nowak"), ["P-0002"])
        self.assertEqual(searched("Anna Maria Nowak", "Anna-Maria Nowak", "Anna Zofia Nowak"), ["P-0002"])
        self.assertEqual(searched("Jan Piotr Lis", "Jan Piotr Lis", "Jan Paweł Lis"), ["P-0002"])
        self.assertEqual(searched("Jan Lis", "Jan Piotr Lis", "Jan Lis"), ["P-0003"])
        self.assertEqual(searched("Anna Nowak-Lis", "Anna Nowak-Lis", "Anna Nowak-Sowa", "Anna Lis"), ["P-0002"])
        self.assertEqual(searched("Иван Петрович Мельник", "Мельник Иван Петрович", "Мельник Иван Семенович"), ["P-0002"])
        self.assertIsNone(searched("Anna Nowak", "Anna-Zofia Nowak"))
        self.assertIsNone(searched("Maria Nowak", "Anna Maria Nowak"))
        for term, label in (("Jan Lis", "Jan Piotr Lis"), ("Lis Jan", "Jan Lis"), ("Anna Lis", "dr Anna Lis née Sowa"), ("Anna Sowa", "Anna Lis née Sowa"),
                            ("Мельник Иван", "Мельник Иван Петрович"), ("Jan Lis, młynarz", "Jan Lis"), ("María García", "María García López")):
            with self.subTest(term=term, label=label):
                self.assertEqual(searched(term, label), ["P-0002"])

    def test_names_of_living_people_are_hidden_in_the_lines(self):
        """Q1616"""
        def lines(text, *living, dead="Jan Kowalski", args=()):
            self.people(dead, *({"preferred_label": label, "living_status": "living"} for label in living))
            self.write("p.txt", text)
            report = self.report(*args)
            out = self.search(*args)[1]
            for label in living:
                self.assertNotIn(label, out + json.dumps(report, ensure_ascii=False))
            found = [match["line"] for entry in report["people"] + report["surname_only"] for match in entry["matches"]]
            for line in found:
                self.assertIn(repr(line), out)
            return found

        self.assertEqual(lines("Jan Kowalski i Zenobia Wrona\n", "Zenobia Wrona"), ["Jan Kowalski i [name withheld]"])
        self.assertEqual(lines("Zenobia Wrona, Jan Kowalski, Iga Sowa\n", "Zenobia Wrona", "Iga Sowa"), ["[name withheld], Jan Kowalski, [name withheld]"])
        self.assertEqual(lines("Zenobia Wrona i Kowalski\n", "Zenobia Wrona"), ["[name withheld] i Kowalski"])
        self.assertEqual(lines("Jan Kowalski i Wrona, Zenobia\n", "Zenobia Wrona"), ["Jan Kowalski i [name withheld]"])
        self.assertEqual(lines("syn Jana Kowalskiego i Zenobii Maryi Wrony [sic] wdowy\n", "Zenobia Wrona"), ["syn Jana Kowalskiego i [name withheld]  wdowy"])
        self.assertEqual(lines("Jan Kowalski i Zenobja Wrona\n", "Zenobia Wrona", args=("--max-edits", "0")), ["Jan Kowalski i [name withheld]"])
        self.assertEqual(lines("Jan Kowalski i Zenobia\nWrona\n", "Zenobia Wrona"), ["Jan Kowalski i [name withheld]"])
        self.assertEqual(lines("Jan Kowalski i Zenobia Wro-\nna\n", "Zenobia Wrona"), ["Jan Kowalski i [name withheld]"])
        self.assertEqual(lines("Jan\nKowalski i Zenobia Wrona\n", "Zenobia Wrona"), ["Jan | Kowalski i [name withheld]"])
        self.assertEqual(lines("Иванъ Мельникъ и Анна Кулешъ\n", "Анна Кулеш", dead="Иван Мельник"), ["Иванъ Мельникъ и [name withheld]"])
        self.assertEqual(lines("Zenobia Elwira Wrona, Jan Kowalski\n", "Zenobia Wrona"), ["[name withheld], Jan Kowalski"])
        # Anna fits a part of Anna-Zofia only, so the line holds the name of the living person.
        self.assertEqual(lines("Anna-Zofia Lis\n", "Anna-Zofia Lis", dead="Anna Lis"), ["[name withheld]"])
        self.assertEqual(lines("Anna Lis-Sowa\n", "Anna Lis-Sowa", dead="Anna Lis"), ["[name withheld]"])
        self.assertEqual(lines("Anna Sowa\n", "Anna Sowa", dead="Anna Lis-Sowa"), ["[name withheld]"])
        self.assertEqual(lines("Iga Lis i Jan oraz Anna Lis\n", "Anna Lis", dead="Jan Lis"), ["Iga Lis i Jan oraz [name withheld]"] * 2)
        # The surname alone of a dead person, beside the given name of a living one.
        self.assertEqual(lines("Adam Kowalski\n", "Adam Kowalski"), ["[name withheld]"])

    def hidden(self, text, living, dead="Jan Kowalski"):
        """Return the lines of the hits for one dead person beside one living person."""
        self.people(dead, {"preferred_label": living, "living_status": "living"})
        self.write("p.txt", text)
        report = self.report()
        return [match["line"] for entry in report["people"] + report["surname_only"] for match in entry["matches"]]

    def test_long_names_of_living_people_are_hidden(self):
        """Q1616: the search for names to hide looked at three words before the surname only."""
        long = "Anna Maria Zofia Helena Nowak"
        self.people("Jan Nowak", {"preferred_label": long, "living_status": "living"})
        self.write("p.txt", long + "\n")
        self.assertEqual(self.report("--max-edits", "0")["surname_only"][0]["matches"][0]["line"], "[name withheld]")
        for text, living in (
                (long, long), ("Nowak Anna Maria Zofia Helena", long), ("Nowak, Anna Maria Zofia Helena", long), (long.upper(), long),
                ("Anny Marii Zofii Heleny Nowak", long), (long, "Anna Nowak"), ("Anna Kunegunda Xaviera Zyta Nowak", "Anna Kunegunda Xaviera Zyta Nowak"),
                ("Anna Maria Zofia von der Heide", "Anna Maria Zofia von der Heide"), ("ANNA MARIA VON DER HEIDE", "Anna Maria von der Heide"),
                ("María José Pilar García López", "María José Pilar García López"),
                ("García López, María José", "María José García López"), ("Anna Maria Zofia Nowak-Lis", "Anna-Maria Zofia Nowak-Lis")):
            with self.subTest(text=text, living=living):
                self.assertEqual(self.hidden(f"Jan Kowalski i {text}\n", living), ["Jan Kowalski i [name withheld]"])
                self.assertEqual(self.hidden(f"{text}, Jan Kowalski\n", living), ["[name withheld], Jan Kowalski"])

    def test_wrapped_names_of_living_people_are_hidden(self):
        """Q1616: the end of a line can cut a name between two words or inside one, also without a hyphen."""
        long = "Anna Maria Zofia Helena Nowak"
        for text, living in (
                ("Anna Maria\nZofia Helena Nowak", long), ("Anna\nMaria Zofia\nHelena Nowak", long), ("Anna Maria Zofia Hele\nna Nowak", long),
                ("Anna Maria Zofia Hele-\nna Nowak", long), ("Anna Maria Zofia Helena No\nwak", long), ("Anna Maria Zofia Helena N\nowak", long), ("An\nna Nowak", "Anna Nowak"),
                ("An\nna Maria Nowak", "Anna Nowak"), ("Anna Li\ns", "Anna Lis"), ("Anna Lis-\n\nowska", "Anna Lisowska"), ("ANNA NO\nWAK", "Anna Nowak"),
                ("Анна Ме\nльникъ", "Анна Мельник")):
            with self.subTest(text=text):
                for line in self.hidden(f"Jan Kowalski i {text}\n", living):
                    self.assertEqual(line, "Jan Kowalski i [name withheld]")
        # A word with a capital before the surname is no given name.
        for text, dead, line in (("Świadek Nowak, Anna", "Piotr Nowak", "Świadek [name withheld]"), ("Jan Nowak, Anna Lis", "Jan Nowak", "Jan Nowak, Anna Lis"),
                                 ("Xaver Nowak, Anna Lis", "Xaver Nowak", "Xaver Nowak, Anna Lis"), ("Jan i Nowak, Anna", "Jan Nowak", "Jan i [name withheld]"),
                                 ("Lis, Jan\nNowak, Anna", "Jan Nowak", "Lis, Jan | [name withheld]")):
            with self.subTest(text=text):
                self.assertEqual(self.hidden(text + "\n", "Anna Nowak", dead), [line])
        # The part of the name on the next line, and a word that fits a name by itself.
        self.assertEqual(self.hidden("Anna Maria Zofia Hele\nna Nowak i Jan Kowalski\n", long), ["[name withheld] i Jan Kowalski"])
        self.people("Jan Kowalski", {"preferred_label": "Anna Kowalska", "living_status": "living"}, {"preferred_label": "Piotr Kowal", "living_status": "living"})
        self.write("p.txt", "Jan Kowalski i Anna Kowal\nska\n")
        self.assertEqual(self.report()["people"][0]["matches"][0]["line"], "Jan Kowalski i [name withheld]")

    def test_the_longer_name_decides(self):
        """Q1616: with a dead and a living person of like names, the line belongs to the one whose register name holds more of its words."""
        for text, dead, living, line in (
                ("Anna Maria Zofia Nowak", "Anna Nowak", "Anna Maria Zofia Nowak", "[name withheld]"), ("Nowak Anna Maria", "Anna Nowak", "Anna Maria Nowak", "[name withheld]"),
                ("Anna Maria Zofia Nowak", "Anna Maria Zofia Nowak", "Anna Nowak", None), ("Nowak Anna Maria", "Anna Maria Nowak", "Anna Nowak", None),
                ("Nowak Anna Maria", "Anna Maria Nowak", "Anna Maria Nowak", None), ("Anna Maria Nowak", "Anna Nowak", "Anna Nowak", None),
                ("Zenobia Maria Lis", "Marta Lis", "Zenobia Lis", "[name withheld]"), ("Anna Nowak", "Anna Maria Nowak", "Anna Nowak", "[name withheld]"),
                ("Zofia Maria Nowak", "Zofia Anna Maria Nowak", "Zofia Maria Nowak", "[name withheld]"), ("Anna Nowak", "Anna Nowak", "Anna Maria Nowak", None),
                # Two people without a comma, and two rows of a list.
                ("Jan Kowalski Anna Nowak", "Jan Kowalski", "Jan Nowak", None), ("Anna Zimmer Jan Nowak", "Jan Nowak", "Anna Nowak", None),
                ("Anna\nNowak Jan", "Jan Nowak", "Anna Nowak", "Nowak Jan"),
                # On one line a name can be longer than its surname and first name. The next line can hold another person.
                ("Zofia Maria\nLópez, Zenobia", "Zenobia Maria López García", "Zenobia López", "[name withheld]"),
                ("Zofia Maria López, Zenobia", "Zenobia Maria López García", "Zenobia López", None),
                ("Zofia García\nLópez, Zenobia", "Zenobia López García", "Zenobia López", "[name withheld]"),
                ("García López, Zenobia", "Zenobia García López", "Zenobia López", None),
                ("Anna López\nPardo Jan", "Anna López Pardo", "Anna López", "[name withheld]"), ("Anna López Pardo", "Anna López Pardo", "Anna López", None),
                ("Nowak Anna\nMaria Kos", "Anna Maria Nowak", "Anna Nowak", "[name withheld]"),
                ("Anna\nMaria Zofia Nowak", "Anna Maria Zofia Nowak", "Anna Nowak", "Anna | Maria Zofia Nowak"),
                # The dead Maria can bear each word: Marta is one letter away.
                ("Marta Maria Lis", "Maria Lis", "Marta Maria Lis", "[name withheld]"), ("Marta Maria Lis", "Marta Maria Lis", "Maria Lis", None)):
            with self.subTest(text=text, dead=dead):
                self.assertEqual(self.hidden(text + "\n", living, dead)[0], line or text)

    def test_a_searched_name_stays_in_the_line(self):
        """Q1616: a grandson can have the name of his grandfather."""
        living = {"preferred_label": "Jan Kowalski", "living_status": "living"}
        self.assertEqual(self.hidden("Zofia Sawika\nle no\n", "Zofia Sawika", "Zofia Sawika"), ["Zofia Sawika"])
        for text, dead, other in (("Jan Kowalski i Anna Lis", "Jan Kowalski", living), ("Anna Maria Lis", "Anna Lis", {**living, "preferred_label": "Maria Lis"}),
                                  ("Jan Kowalski, Anna Wrona", "Jan Kowalski", {**living, "preferred_label": "Anna Lis"}),
                                  ("Jan Kowalski i Zenobia", "Jan Kowalski", {**living, "preferred_label": "Zenobia Wrona"})):
            with self.subTest(text=text):
                self.people(dead, other)
                self.write("p.txt", text + "\n")
                self.assertEqual(self.report()["people"][0]["matches"][0]["line"], text)

    def test_a_large_register_is_filtered_in_one_pass(self):
        """Q1616: the sets of people to leave out were built again for each row."""
        self.people("Anna Zimmer", *({"preferred_label": "Jan Lis", "living_status": "living"} for _ in range(20000)))
        self.write("p.txt", "Anna Zimmer\n")
        start = time.process_time()
        report = self.report()
        self.assertLess(time.process_time() - start, 7)
        self.assertEqual((report["people_searched"], report["people_not_searched"]["living_or_possibly_living"]), (1, 20000))

    def test_a_term_that_names_nobody_stops(self):
        """Q1616: a surname alone could open the search for a whole living family."""
        self.people("Jan Kowalski", {"preferred_label": "Zenobia Wrona", "living_status": "living"})
        self.write("p.txt", "Zenobia Wrona\n")
        for term in ("Piotr Zimmer", "Wrona", "Zenobia"):
            with self.subTest(term=term):
                code, out, err = self.search("--term", term)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("without --people", err)

    def test_merged_and_excluded_people_are_left_out(self):
        """Q1616"""
        self.people("Jan Kowalski", {"preferred_label": "Johann Zimmer", "candidate_status": "merged into P-0001"},
                    {"preferred_label": "Rozalia Lis", "candidate_status": "excluded"}, {"preferred_label": "Tekla Sum", "candidate_status": "rejected: other parish"},
                    {"preferred_label": "Marta Kos", "candidate_status": "duplicate of P-0006"}, {"preferred_label": "Zofia Bąk", "candidate_status": "merged with P-0005"},
                    {"preferred_label": "Ewa Karp", "candidate_status": "candidate"})
        self.write("p.txt", "Jan Kowalski\nJohann Zimmer\nRozalia Lis\nTekla Sum\nMarta Kos\nZofia Bąk\nEwa Karp\n")
        report = self.report()
        # As in the audit, two rows that name each other both stay.
        self.assertEqual([p["person_id"] for p in report["people"]], ["P-0001", "P-0005", "P-0006", "P-0007"])
        self.assertEqual(report["people_not_searched"]["merged_or_excluded"], 3)
        self.assertEqual(report["surname_only"], [])
        self.assertIn("3 people whom candidate_status calls merged or excluded", self.search()[1])

    def test_a_person_without_a_full_name_is_named(self):
        """Q1616"""
        self.people("Jan Kowalski", "Nowak", "Anna", {"preferred_label": "?", "names_as_written": "Ewa Lis"})
        self.write("p.txt", "Anna\nNowak\nEwa Lis\n")
        report = self.report()
        self.assertEqual(report["people_not_searched"]["without_full_name"], ["P-0002", "P-0003"])
        self.assertEqual([p["person_id"] for p in report["people"]], ["P-0004"])
        self.assertIn("P-0002, P-0003", self.search()[1])

    def test_register_faults_stop_the_search(self):
        """Q1616: with shifted columns the living status is not sure."""
        self.write("p.txt", "Jan Kowalski\n")
        head = "person_id,preferred_label,living_status,candidate_status\n"
        for text, words in (("person_id;preferred_label;living_status;candidate_status\nP-1;Jan Lis;living;\n", "semicolons"),
                            ("person_id,preferred_label\nP-1,Jan Lis\n", "living_status"), (head + "P-1,Lis, Jan,living,\n", "more fields"),
                            (head + "P-1,Jan Lis,living,\nP-1,Jan Lis,deceased,\n", "P-1"), (head, "no people"),
                            (head + "P-1,Jan Lis,living,\n", "1 person who is or may be living")):
            with self.subTest(words=words):
                self.register.write_text(text, encoding="utf-8")
                code, out, err = self.search()
                self.assertEqual((code, out), (2, ""))
                self.assertIn(words, err)
                self.assertNotIn("Jan Lis", err)
        self.register.unlink()
        self.assertEqual(self.search()[0], 2)

    def test_options_that_do_not_fit(self):
        """Q1616"""
        self.people("Jan Kowalski")
        self.write("p.txt", "Jan Kowalski\n")
        self.assertEqual(self.search("--known", self.register)[0], 2)
        self.assertEqual(self.search("--min-terms", "2")[0], 2)
        self.assertEqual(self.run_main(self.pages)[0], 2)


class TestNearNames(People):
    def test_forms_of_a_full_name(self):
        """Q1616"""
        for text, person in (("syna Jana Kowalskiego", "Jan Kowalski"), ("Anny Nowakowej", "Anna Nowak"), ("Nowak, Anna", "Anna Nowak"),
                             ("| Nowak | Anna |", "Anna Nowak"), ("świadek Nowak Anna, lat 40", "Anna Nowak"), ("Anna Maria Nowak", "Anna Nowak"),
                             ("Anna z Zimmerów Nowak", "Anna Nowak"), ("JAN KOWALSKI", "Jan Kowalski"), ("Anna Nowak", "Nowak, Anna"),
                             ("Анны Петровны Мельникъ", "Анна Мельник"), ("Иванъ Петровъ Кулешъ", "Иван Кулеш"), ("Мельник Анна Петровна", "Анна Петровна Мельник"), ("Мельник Иван", "Иван Мельник"), ("István Nagy", "Nagy István"), ("Anders Nielsen Bjerre", "Anders Bjerre"),
                             ("Крестьянка Мельник Анна Петровна", "Мельник Анна Петровна"), ("свідок Іван Білий", "Іван Білий"),
                             ("Zeuge Johann von der Heide", "Johann von der Heide"), ("Wittwe Anna Müllerin", "Anna Müller"),
                             ("Reed, Ada", "Ada Mill née Reed"), ("syn Ян Ус", "Ян Ус"), ("Anna\nNowak", "Anna Nowak"), ("Anna Kowal-\nska żona", "Anna Kowalska"),
                             ("Joh. Zimmer i Johann Zimmer", "Johann Zimmer")):
            with self.subTest(text=text):
                self.assertEqual(self.full(text, person), ["P-0001"])

    def test_names_of_two_people_make_no_full_name(self):
        """Q1616"""
        for text, person in (("Anna Nowak, Jan Kowalski", "Anna Kowalska"), ("Anna Nowak Jan Kowalski", "Anna Kowalska"), ("Jan Nowak, Anna Kowalska", "Anna Nowak"),
                             ("Jan Nowak Anna Kowalska", "Anna Nowak"), ("Nowak Anna\nKowalski Zenon", "Anna Kowalska"), ("żona Anna; Kowalski", "Anna Kowalska"),
                             ("Anna wdowa po zmarłym gospodarzu Kowalski", "Anna Kowalska"), ("Анна Мельник, Иван Кулеш", "Анна Кулеш"),
                             ("Анна Ковалева Иван Мельник", "Анна Мельник"), ("Иван Мельник Анна Петрова", "Анна Мельник"), ("Mary Johnson John Mill", "Mary Mill"),
                             ("Jan Nowak\u00a0Anna Kowalska", "Anna Nowak"),
                             ("Ганна Коваль. Іван Мельник", "Ганна Мельник"), ("Zeugen: Anna Bauer, Karl Zimmer", "Anna Zimmer")):
            with self.subTest(text=text):
                self.assertEqual(self.full(text, person), [])

    def test_name_forms_in_the_register_belong_together(self):
        """Q1616"""
        person = {"preferred_label": "Jan Kowalski", "names_as_written": "Joannes Kowalsky; Иванъ Ковальскій", "normalized_name_variants": "Иван Ковальский|Johann Kowalski"}
        for text in ("Joannes Kowalski", "Johann Kowalsky", "Ивана Ковальскаго"):
            with self.subTest(text=text):
                self.assertEqual(self.full(text, person), ["P-0001"])

    def test_labels_that_hold_more_than_a_name(self):
        """Q1616"""
        for label in ("Jan Kowalski, młynarz", "Kowalski, Jan, młynarz", "Jan Kowalski, Jr.", "Jan Kowalski (1850-1920)", "dr Jan Kowalski", "Jan Kowalski, Miller",
                      "Jan Kowalski vel Nowak", "Jan Nowak vel Kowalski", "Jan-Piotr Kowalski", "Kowalski Jan", "KOWALSKI Jan", "Jan /Kowalski/"):
            with self.subTest(label=label):
                self.assertEqual(self.full("świadek Jan Kowalski\n", label), ["P-0001"])
        self.assertEqual(self.full("Anna Reed\n", "Anna Mill, née Reed"), ["P-0001"])
        self.assertEqual(self.full("Maria Lopez\n", "García López, María"), ["P-0001"])
        self.assertEqual(self.full("Anna Maria Zimmer\n", "Anna Maria Nowak"), [])

    def test_two_surnames_after_the_given_name(self):
        """Q1616"""
        for label in ("María García López", "García López, María", "Juan María García López", "María García López-Vega", "María García y López"):
            with self.subTest(label=label):
                given = "Juan" if label.startswith("Juan") else "María"
                self.assertEqual(self.full(f"{given} García\n", label), ["P-0001"])
                self.assertEqual(self.full(f"{given} López\n", label), ["P-0001"])
                self.assertEqual(self.alone("Pedro García\n", label), ["García"])
        self.assertEqual(self.full("Mary Reed\n", "Mary Reed Mill"), ["P-0001"])

    def test_two_surnames_before_the_given_name(self):
        """Q1616: in "García López, María" the word before the second surname is no given name."""
        self.assertEqual(self.full("García López, María José\n", "María José García López"), ["P-0001"])
        for text, people in (("Anna García López, María Sowa\n", ("María López", "Anna García")), ("Jan López, María Sowa\n", ("María José García López",))):
            with self.subTest(text=text):
                self.assertNotIn("P-0001", self.full(text, *people))

    def test_a_second_given_name_is_no_surname(self):
        """Q1616"""
        for label, text in (("Jan Wilhelm Zimmer", "Jan Wilhelm\nWilhelm Kos"), ("Karl August Zimmer", "Karl August\nAugust Kos"), ("Jan Władysław Zimmer", "Jan Władysław\nWładysław"),
                            ("Anna Maria Zimmer", "Anna Maria"), ("Иван Петров Кулеш", "Иванъ Петровъ\nПетровъ"), ("Анна Петровна Кулеш", "Анна Петровна"),
                            ("Anders Nielsen Bjerre", "Anders Nielsen"), ("Jan Wilh. Zimmer", "Jan Wilh."), ("Jan syn Piotra Zimmer", "Jan syn Piotra"), ("John Q. Zimmer", "John Q.")):
            with self.subTest(label=label):
                self.assertEqual(self.full(text + "\n", label), [])
                self.assertEqual(self.report()["surname_only"], [])

    def test_a_gap_in_a_word_with_all_letters_is_marked(self):
        """Q1616"""
        self.people("Anna Kowalski", "Anna Kowalska")
        self.write("a.txt", "Anna Kowal[...]ska\n")
        self.write("b.txt", "Anna Kowalska\n")
        for person in self.report()["people"]:
            self.assertEqual([(match["page"], match.get("gap_in_reading")) for match in person["matches"]], [("b", None), ("a", True)])
        self.assertEqual(self.search()[1].count(htr.GAP_NOTE), 2)
        for text, gap in (("An[illegible]na Kowalska", True), ("Anna Kowal…ska", True), ("Anna Kowalska[?]", None), ("Anna Kowalska [illegible]", None),
                          ("Anna [illegible] Kowalska", None), ("Anna Kowalsk[tentative: a]", None), ("Anna... Kowalska", None)):
            with self.subTest(text=text):
                self.people("Anna Kowalska")
                self.write("a.txt", text + "\n")
                (self.pages / "b.txt").unlink(missing_ok=True)
                self.assertEqual(self.report()["people"][0]["matches"][0].get("gap_in_reading"), gap)

    def test_json_text_with_several_lines(self):
        """Q1616: each reading of a JSON page names its row, and a row is no key of a dict."""
        self.people("Jan Nowak")
        for data, line in (({"text": "Jan Nowak\nAnna Kowalska"}, "Jan Nowak"), ([{"text": "Anna\nJan Nowak"}, {"text": "Jan\nLis"}], "Jan Nowak"),
                           ({"text": "Anna Lis\nJan", "alternative": "Anna Lis\nJan Nowak"}, "Jan Nowak"), ({"text": "Jan\nLis", "alternative": "Jan\nNowak"}, "Jan | Nowak")):
            with self.subTest(data=data):
                self.write("p.json", json.dumps(data))
                self.assertEqual(self.report("--json-field", "text", "--json-field", "alternative")["people"][0]["matches"][0]["line"], line)
        self.write("p.json", json.dumps({"text": "Jan\nLis", "alternative": "Anna\nNowak"}))
        self.assertEqual(self.report("--json-field", "text", "--json-field", "alternative")["people"], [])

    def test_words_of_two_readings_make_no_name(self):
        """Q1616"""
        region = "<TextRegion>{}</TextRegion>"
        reading = "<TextEquiv><Unicode>{}</Unicode></TextEquiv>"

        def found(*readings, more=""):
            self.people("Anna Nowak")
            self.write("p.xml", "<PcGts><Page>" + region.format("".join(map(reading.format, readings))) + more + "</Page></PcGts>")
            return [match["line"] for person in self.report()["people"] for match in person["matches"]]

        self.assertEqual(found("Anna\n\nother", "\nNowak\nother"), [])
        self.assertEqual(found("Anna\nBanasik", "Hanka\nNowak"), [])
        self.assertEqual(found("Anna\nNowak", "Hanka\nNowik"), ["Anna | Nowak"])
        self.assertEqual(found("Hanka\nNowik", "Anna\nNowak"), ["Anna | Nowak"])
        self.assertEqual(found("wdowa\nNowak", "Hanka\nNowak", "Anna\nNowak"), ["Anna | Nowak"])
        # Another region with fewer readings stays complete beside the third reading.
        more = region.format(reading.format("Anna\nNowak"))
        self.assertEqual(found("a\nb", "c\nd", "e\nf", more=more), ["Anna | Nowak"])
        self.assertEqual(found("Anna\n\nNowak", "\nx\n"), ["Anna | Nowak"])

    def test_forms_of_one_surname_are_listed_once(self):
        """Q1616"""
        self.people({"preferred_label": "Anna Nowak", "names_as_written": "Anna Nowakowa; Anna Nowakówna"}, "Rozalia Nowakowa")
        self.write("p.txt", "wdowa Nowakowa\n")
        weak = self.report()["surname_only"]
        self.assertEqual([(w["surname"], w["person_ids"], w["pages_matched"]) for w in weak], [("Nowak", ["P-0001", "P-0002"], 1)])

    def test_near_spelling_needs_both_names(self):
        """Q1616"""
        self.people("Katarzyna Zimmerman", "Katarzyna Zimmermajer")
        self.write("p.txt", "Katarzyna Zimmerwan\n")
        hit = self.report()["people"][0]["matches"][0]
        self.assertEqual(hit["edits"], 1)
        self.assertEqual(self.report("--max-edits", "0")["people"], [])
        # The exact name of one person is no misreading of another one.
        self.assertEqual(self.full("Katarzyna Zimmerwan", "Katarzyna Zimmerman", "Katarzyna Zimmerwan"), ["P-0002"])
        self.assertEqual(self.full("Josef Zimmer", "Józef Zimmer", "Josef Banasik"), ["P-0001"])

    def test_marks_for_doubtful_hits(self):
        """Q1616"""
        self.people("Johannes Zimmermann", "Anna Nowakowska", "Tekla Lewandowska")
        self.write("p7.xml", PAGE.format(
            LINE.format("abbrev {offset:0; length:4;expansion:Johannes;}", "Joh. Zimmermann") + LINE.format("", "wdowa Anna Nowa")
            + LINE.format("", "kowska lat 30") + LINE.format("", "Tekla Lewand[illegible]ska")))
        hits = {p["person_id"]: p["matches"][0] for p in self.report()["people"]}
        self.assertEqual((hits["P-0001"]["line"], hits["P-0001"]["from_expansion"], hits["P-0001"]["image_file"]), ("Joh. Zimmermann", True, "scan7.jpg"))
        self.assertEqual((hits["P-0002"]["line"], hits["P-0002"]["joined_without_hyphen"]), ("wdowa Anna Nowa | kowska lat 30", True))
        self.assertTrue(hits["P-0003"]["gap_in_reading"])
        _, out, _ = self.search()
        for note in (htr.EXPANSION_NOTE, htr.UNMARKED_NOTE, htr.GAP_NOTE, "image: scan7.jpg"):
            self.assertIn(note, out)

    def test_locations_and_more_lines(self):
        """Q1616"""
        self.people("Anna Nowak")
        self.write("p.txt", "akt\n\nAnna Nowak\nAnna Nowak wdowa\n")
        hit = self.report("--locations")["people"][0]["matches"][0]
        self.assertEqual((hit["transcription_lines"], hit["file_lines"], hit["other_matching_lines"]), ([2], [3], 1))
        self.assertIn("(+1 more line) [lines=2] [file lines=3]", self.search("--locations")[1])
        self.assertNotIn("transcription_lines", self.report()["people"][0]["matches"][0])

    def test_each_full_name_is_also_found_by_term(self):
        """Q1616: the search uses the patterns of --term."""
        self.people("Jan Krawiec", "Мария Белый", "Jürgen Böhm")
        self.write("a.txt", "Jana Krawca\n")
        self.write("b.txt", "Марья Бѣлая\n")
        self.write("c.txt", "Juergen Boehm\n")
        self.assertEqual([p["person_id"] for p in self.report()["people"]], ["P-0001", "P-0002", "P-0003"])
        for term in ("Krawiec", "Белый", "Böhm"):
            self.assertEqual(json.loads(self.run_main(self.pages, "--term", term, "--json")[1])["pages_matched"], 1)

    def test_pages_in_a_script_without_a_spelling(self):
        """Q1616"""
        self.people("Jan Kowalski", {"preferred_label": "Anna Nowak", "names_as_written": "Анна Новакъ"})
        self.write("p.txt", "Анна Новакъ и Иванъ Ковальскій\n")
        _, out, _ = self.search()
        self.assertIn("Pages mainly in Cyrillic letters: 1 of 1", out)
        self.assertIn("P-0001", out.split("Pages mainly in Cyrillic")[1].splitlines()[0])
        self.assertNotIn("P-0002", out.split("Pages mainly in Cyrillic")[1].splitlines()[0])


class TestSpeed(People):
    def test_each_distinct_word_is_compared_once(self):
        """Q1616: the time must not grow with the number of people times the number of pages."""
        given = ("Jan", "Anna", "Piotr", "Tekla", "Zofia")
        self.people(*(f"{given[n % 5]} Zimmer{chr(97 + n % 20)}{chr(97 + n // 20)}ski" for n in range(100)))
        text = "\n".join(f"świadek {given[n % 5]} Zimmeraaski z żoną" for n in range(30))
        for number in range(20):
            self.write(f"p{number:02}.txt", text + "\n")
        words, compare = [], htr.NameWords._compare

        def counted(names, word):
            words.append((id(names), word))
            return compare(names, word)

        with mock.patch.object(htr.NameWords, "_compare", counted):
            self.report()
        self.assertEqual(len(words), len(set(words)))
        self.assertLess(len(words), 40)

    def test_long_words_and_lines_are_fast(self):
        """Q1616"""
        self.people("Jan Kowalski", "Anna Nowak-Zimmer", "Иван Мельник")
        for number, text in enumerate(("Kowalski" * 12500, "Kowalski " * 12500, "Jan " * 25000, "Nowak-" * 17000, "Kow[...]" * 12500, "Мельник, " * 11000,
                                       "[" * 100000, "Anna-\n" * 17000)):
            self.write(f"p{number}.txt", text)
        start = time.process_time()
        self.report()
        self.assertLess(time.process_time() - start, 20)


class Log(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / "scan-log.jsonl"

    def run_log(self, *args, unit="Mill, baptisms"):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = scan_log.main(["--case-dir", str(self.log.parent), *(["--unit", unit] if unit else []), *map(str, args)])
        return code, out.getvalue(), err.getvalue()

    def save(self, image, *extra, status="read", next="x", unit="Mill, baptisms"):
        code, _, err = self.run_log("--image", image, "--status", status, "--note", "Private text", "--next", next, *extra, unit=unit)
        self.assertEqual(code, 0, err)
        return err

    def resume(self, *extra):
        code, out, err = self.run_log("--resume", *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out), err


class TestYearOnWordyLabels(Log):
    def test_error_and_save_name_the_labels(self):
        """Q1067"""
        note = "no plain number, so --find-year cannot use its year: img 012."
        self.assertIn(note, self.save("img 012", "--year", 1758))
        self.assertIn("so --find-year cannot use its year: img 040.", self.save("img 040", "--year", 1764))
        code, out, err = self.run_log("--resume", "--find-year", 1761)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("Error: Log --year on at least two images with different years first.", err)
        self.assertIn("These labels are no plain numbers, so --find-year cannot use their years: img 012, img 040.", err)
        self.assertNotIn("Private", err)

    def test_only_two_saves_carry_the_note(self):
        """Q1067: a user who logs folios with years needs no note on each page."""
        said = [bool(self.save(f"f. {n}v", "--year", 1758)) for n in range(12, 17)]
        self.assertEqual(said, [True, True, False, False, False])
        code, _, err = self.run_log("--resume", "--find-year", 1761)
        self.assertEqual(code, 1)
        self.assertIn("f. 12v, f. 13v, f. 14v, ...", err)
        self.assertNotIn("f. 15v", err)

    def test_an_answer_tells_which_years_it_left_out(self):
        """Q1067"""
        self.save("10", "--year", 1750)
        self.save("f. 40r", "--year", 1764, status="partial")
        self.save("30", "--year", 1760)
        found, err = self.resume("--find-year", 1755)
        self.assertEqual(found["find_year"]["image"], "20")
        self.assertIn("This label is no plain number, so --find-year cannot use its year: f. 40r.", err)
        self.assertEqual(self.resume()[1], "")

    def test_withdrawn_years_and_plain_numbers_stay_quiet(self):
        """Q1067"""
        self.save("f. 12v", "--year", 1758)
        self.assertEqual(self.save("f. 12v", "--year", "unknown"), "")
        self.assertIn("f. 12v", self.save("f. 12v", "--year", 1758))
        self.save("f. 12v", "--year", "unknown")
        for image, extra in (("010", ("--year", 1758)), ("011", ("--year", 1759)), ("0", ("--year", 1750)), ("f. 13r", ()), ("лист 14", ()), ("strona 15", ())):
            with self.subTest(image=image):
                self.assertEqual(self.save(image, *extra), "")
        self.assertEqual(self.resume("--find-year", 1759)[1], "")
        self.run_log("--image", "f. 12v", "--status", "read", "--note", "n", "--next", "x", unit="Hill")
        code, _, err = self.run_log("--resume", "--find-year", 1759, unit="Hill")
        self.assertEqual((code, err), (1, "Error: Log --year on at least two images with different years first.\n"))


class TestGroupsOfImages(Log):
    def test_contact_sheets_count_each_image(self):
        """Q1161"""
        self.save("001-012", "--stop-after", 24, "--then", "Write.", status="triaged", next="013-020")
        self.assertEqual(self.save("013-020", status="triaged", next="021"), "")
        found, err = self.resume("--range", "001", "020", "--summary")
        self.assertEqual(err, "")
        self.assertEqual((found["planned"], found["read"], found["pending"], found["unlogged"]), (20, 0, 20, 0))
        self.assertEqual((found["first_unlogged"], found["first_incomplete"]), (None, "001"))
        self.assertEqual((found["stop_point"]["logged"], found["stop_point_images"]), (20, {"read": 0, "pending": 20}))
        self.assertEqual(self.save("021"), "")
        unit = json.loads(self.run_log("--list-units", unit=None)[1])["units"][0]
        self.assertEqual((unit["read"], unit["pending"], unit["stop_point"]["logged"]), (1, 20, 21))
        self.assertIn("Stop point reached: 25 images logged, limit 24. Of these, 5 are read and 20 pending.", self.save("022-025"))

    def test_later_single_image_closes_one_of_the_group(self):
        """Q1161"""
        self.save("001-003", status="triaged", next="004")
        self.assertEqual(self.resume()[0]["pending"], {"001-003": "triaged"})
        self.save("002")
        self.assertEqual(self.resume()[0]["pending"], {"001": "triaged", "003": "triaged"})
        found = self.resume("--range", "001", "004", "--summary")[0]
        self.assertEqual((found["read"], found["pending"], found["unlogged"], found["first_unlogged"]), (1, 2, 1, "004"))
        self.assertIn("Image 002 was logged as read. It is now triaged.", self.save("001-003", status="triaged"))
        self.assertEqual(self.resume()[0]["pending"], {"001-003": "triaged"})
        self.assertEqual(self.resume()[0]["last"]["image"], "001-003")
        self.save("001-003")
        self.assertEqual(self.resume()[0]["pending"], {})

    def test_double_pages(self):
        """Q1161: 9-10 is a double page too, although the numbers differ in length."""
        self.assertIn("Image 7-8 counts as 2 images, 7 to 8.", self.save("7-8", next="9-10"))
        self.assertEqual(self.save("9-10", next="11"), "")
        self.assertEqual(self.save("11–12", next="13"), "")
        found = self.resume("--range", 7, 13)[0]
        self.assertEqual((found["pending"], found["unlogged"]), ({}, [["13", "13"]]))
        found = json.loads(self.run_log("--resume", "--find-image", "10")[1])
        self.assertEqual((found["last"]["image"], found["entries"]), ("9-10", 1))

    def test_gaps_around_groups(self):
        """Q1161"""
        self.save("001-012", status="triaged", next="013-024")
        err = self.save("025-030", status="triaged", next="031")
        self.assertIn("No entry yet for images 013 to 024. The last entry named 013-024 as the next image.", err)
        self.assertEqual(self.resume()[0]["skipped"], [["013", "024"]])
        self.assertEqual(self.save("013-024", status="triaged", next="031"), "")
        self.assertNotIn("skipped", self.resume()[0])
        self.assertEqual(self.save("031-042", next="043"), "")
        self.assertIn("would leave out images 056 to 069", self.save("043-055", next="070"))

    def test_groups_from_last_to_first_stay_quiet(self):
        """Q1161"""
        self.save("16-17", next="15")
        for image, following in (("14-15", "13"), ("12-13", "10-11"), ("10-11", "8-9"), ("8-9", "x")):
            self.assertEqual(self.save(image, next=following), "")
        self.assertNotIn("skipped", self.resume()[0])

    def test_single_images_after_a_group_from_last_to_first(self):
        """Q1161: 011-020 starts at image 20 for a reader who comes from 021-030."""
        self.save("021-030", next="011-020")
        for number in range(20, 10, -1):
            self.assertEqual(self.save(f"{number:03}", next=f"{number - 1:03}"), "")
            self.assertNotIn("skipped", self.resume()[0])
        self.assertEqual(self.save("001-010", next="x"), "")

    def test_a_gap_beside_a_group_from_last_to_first(self):
        """Q1161"""
        self.save("021-030", next="011-020")
        self.assertIn("No entry yet for images 018 to 020. The last entry named 011-020 as the next image.", self.save("017", next="016"))
        self.assertEqual(self.resume()[0]["skipped"], [["018", "020"]])
        self.assertIn("No entry yet for images 009 to 016.", self.save("008", next="007"))

    def test_a_reader_goes_back_to_a_group(self):
        """Q1161"""
        for start in ("013", "024"):
            with self.subTest(start=start):
                self.log.unlink(missing_ok=True)
                self.save("001-012", next="013-024")
                self.assertEqual(self.save("025-036", next="013-024"), "")
                self.assertEqual(self.save(start, next="014" if start == "013" else "023"), "")
        self.log.unlink()
        self.save("001-012", next="013-024")
        self.assertIn("No entry yet for images 013 to 014.", self.save("015", next="016"))

    def test_label_outside_the_range_is_named_once(self):
        """Q1161"""
        self.save("01-12", status="triaged")
        self.save("005-006", status="triaged")
        found, err = self.resume("--range", "001", "004", "--summary")
        self.assertEqual(found["unlogged"], 4)
        self.assertEqual(err, "14 logged images fall outside --range. Check the label and zero padding of: 01-12.\n")

    def test_other_pairs_count_as_one_image(self):
        """Q1161: 3-12 may be image 12 of volume 3."""
        note = "counts as one image"
        for unit, image in enumerate(("3-12", "001-100", "1870-1950")):
            with self.subTest(image=image):
                self.assertIn(note, self.save(image, unit=f"Mill {unit}"))
                self.assertEqual(self.save("4-15", unit=f"Mill {unit}"), "")
        for image in ("12-3", "12-12", "012", "14v", "14v-15r", "f. 12-13", "karta 5", "лист 12", "Bl. 7", "арк. 3зв", "0001-0012.jpg", "2024-05-11", "7-", "9" * 30 + "-" + "9" * 31):
            with self.subTest(image=image):
                self.assertNotIn("counts as", self.save(image, unit="Hill"))
        with self.log.open(encoding="utf-8") as log:
            images = sum('"Hill"' in line for line in log)
        units = json.loads(self.run_log("--list-units", unit=None)[1])["units"]
        self.assertEqual({unit["unit"]: unit["read"] for unit in units}, {"Mill 0": 2, "Mill 1": 2, "Mill 2": 2, "Hill": images})

    def test_year_on_a_group_dates_no_image(self):
        """Q1161, Q1067: nobody can tell which image of the sheet has the year."""
        self.save("001", "--year", 1758)
        err = self.save("002-013", "--year", 1701, next="014")
        self.assertIn("so --find-year cannot use its year: 002-013.", err)
        self.assertNotIn("backward", err)
        self.save("020", "--year", 1760, status="triaged")
        self.assertEqual(self.resume("--find-year", 1759)[0]["find_year"]["from"], {"001": 1758, "020": 1760})


class TestSpellingsOfOnePage(Log):
    def test_new_spelling_names_the_open_page(self):
        """Q1162"""
        self.save("14v", status="partial")
        for image in ("14V", "f. 14v", "fol.14v", "л. 14 v", "14 V", "Folio 14v", "k. 14v"):
            with self.subTest(image=image):
                self.log.write_text(self.log.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")
                err = self.save(image)
                self.assertIn(f"Image {image} is a new label. 14v is already logged as partial.", err)
                self.assertIn("log it again as 14v", err)
                self.assertNotIn("Private", err)
        self.assertEqual(self.resume()[0]["pending"], {"14v": "partial"})
        self.assertEqual(self.save("14v"), "")
        self.assertEqual(self.resume()[0]["pending"], {})

    def test_letters_of_other_languages(self):
        """Q1162"""
        self.save("л. 14об", status="blocked")
        self.assertIn("л. 14об is already logged as blocked", self.save("14 об."))
        self.save("арк. 7зв.")
        self.assertIn("арк. 7зв. is already logged as read. If it is the same page, use that label", self.save("Арк. 7 зв"))

    def test_the_open_spelling_comes_first(self):
        """Q1162"""
        self.save("14v", status="partial")
        self.save("f. 14v")
        self.assertIn("14v is already logged as partial", self.save("fol. 14v"))
        self.assertEqual(self.save("f. 14v"), "")

    def test_other_pages_stay_quiet(self):
        """Q1162: a folio is no viewer image, and a page is no folio."""
        for image in ("14v", "14r", "15v", "114v", "14", "f. 14", "014", "p. 14", "s. 14", "стр. 14", "S. 15", "Bl. 16", "IMG_14.jpg", "f.", "v", "title page", "karta tytułowa"):
            with self.subTest(image=image):
                self.assertEqual(self.save(image, status="partial"), "")
        self.assertEqual(self.save("14V", unit="Hill"), "New unit label in this log: 'Hill'. Use --list-units to compare it with earlier labels.\n")


class TestPendingByStatus(Log):
    def test_summary_counts_the_latest_status(self):
        """Q126"""
        for image, status in (("1", "triaged"), ("2", "blocked"), ("3", "partial"), ("4", "triaged"), ("2", "read"), ("3", "blocked"),
                              ("5-7", "triaged"), ("6", "read"), ("99", "skipped")):
            self.save(image, status=status)
        found = self.resume("--range", 1, 10, "--summary")[0]
        self.assertEqual((found["pending"], found["pending_by_status"]), (5, {"blocked": 1, "triaged": 4}))
        self.assertNotIn("Private", json.dumps(found))

    def test_only_the_summary_has_the_key(self):
        """Q126"""
        self.save("1", status="blocked")
        self.assertNotIn("pending_by_status", self.resume()[0])
        self.assertNotIn("pending_by_status", self.resume("--range", 1, 2)[0])
        self.save("1")
        self.assertEqual(self.resume("--range", 1, 2, "--summary")[0]["pending_by_status"], {})


class TestLogSpeed(Log):
    def test_long_log_is_fast(self):
        """Q1067, Q1161, Q1162"""
        labels = [f"f. {n}v" if n % 3 else f"{n}-{n + 1}" for n in range(10000, 20000)]
        self.log.write_text("".join(json.dumps(dict(timestamp="t", unit="Mill, baptisms", image=label, status="partial", note="n", next="x", year=1750)) + "\n"
                                    for label in labels), encoding="utf-8")
        start = time.process_time()
        self.save("F.19999V", "--year", 1750)
        self.save("9" * 5000 + "-" + "9" * 5000)
        self.resume()
        self.run_log("--resume", "--find-year", 1751)
        self.assertLess(time.process_time() - start, 20)


if __name__ == "__main__":
    unittest.main()
