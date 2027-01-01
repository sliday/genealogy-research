"""Check search notes, split names, repeated lines, export formats and known-name tables on fictional pages."""
import json
import random
import re
import shlex
import time
import unittest

from scripts import htr_search
from tests.test_scan_tools_round13 import INSIDE, Folder, Search


def page_xml(*lines):
    body = "".join(f"<TextLine><TextEquiv><Unicode>{line}</Unicode></TextEquiv></TextLine>" for line in lines)
    return f'<PcGts><Page imageFilename="s.jpg"><TextRegion>{body}</TextRegion></Page></PcGts>'


def alto_xml(*lines):
    body = "".join(f"<TextLine>{''.join(f'<String CONTENT=%s/>' % json.dumps(word, ensure_ascii=False) for word in line.split())}</TextLine>" for line in lines)
    return f"<alto><Layout><Page><PrintSpace><TextBlock>{body}</TextBlock></PrintSpace></Page></Layout></alto>"


class TestTermNotes(Search):
    def notes(self, *terms):
        return self.run_tool(htr_search, self.write("p1.txt", "Jan Nowak"), *(part for term in terms for part in ("--term", term)))[2]

    def test_question_mark_is_no_wildcard(self):
        """Q1454"""
        for term, sign, read in (("Now?k", "(?)", "Nowk"), ("Now??k", "(?)", "Nowk"), ("Now_k", "(_)", "Nowk"), ("Kul[ae]sza", "([ ])", "Kulaesza"),
                                 ("[KC]owalski", "([ ])", "KCowalski"), ("Кул?ша", "(?)", "Кулша"), ("Now.?ak", "(?)", "Nowak"), ("Kowalsk[ia]", "([ ])", "Kowalskia")):
            with self.subTest(term):
                note = self.notes(term)
                self.assertIn(f"{sign} is no wildcard here and has no effect. The search reads {term!r} as {read!r}.", note)
                self.assertIn("List the spellings with '|'", note)
                self.assertEqual(note.count("\n"), 1)
        note = self.notes("Kow?l*|Now_ak")
        for part in ("An asterisk (*), a question mark (?) and an underscore (_) are no wildcards", "'Kow?l*' as 'Kowl'", "'Now_ak' as 'Nowak'"):
            self.assertIn(part, note)

    def test_other_question_marks_stay_quiet(self):
        """Q1454"""
        for term in ("Kowalski", "Kowalski?", "Müller", "O'Brien", "Нечуй-Левицький", "Щепанскій?", "Strauß", "Kowalski [?]", "Лук'янов", "Kowalski (?)"):
            with self.subTest(term):
                self.assertNotIn("wildcard", self.notes(term))
        self.assertEqual(self.notes("Kowalski"), "")

    def test_suggested_terms_fit_every_terminal(self):
        """Q1273"""
        self.assertIn('--term "Anna|Anny"', self.search("Jan", terms=["Jan"]) and self.text)
        for term, command in (("Jan Kowalski", '--term "Jan" --term "Kowalski"'), ("Kulesza/Kulesha", '--term "Kulesza|Kulesha"'),
                              ("Kowal*", '--term "Kowalski|Kowalewski"'), ("Kowalski OR Nowak", '--term "Kowalski|Nowak"'),
                              ("Kowalski, O'Brien", '--term "Kowalski" --term "O\'Brien"'), ('Kow$al!ski` %Jan% "Lis\\"', '--term "Kow al ski" --term "Jan" --term "Lis"'),
                              ("„Kowalski” Jan", '--term "Kowalski" --term "Jan"')):
            with self.subTest(term):
                note = self.notes(term)
                self.assertIn(command, note)
                self.assertNotIn("--term '", note)
                for found in re.findall(r'(?:--term "[^"]*" ?)+', note):
                    self.assertFalse(re.search(r'[$`\\!%“”„]', found), found)
                    self.assertEqual(shlex.split(found)[0::2], ["--term"] * found.count("--term"))
        with self.assertRaises(SystemExit):
            self.notes("Kowalski|Jo")
        with self.assertRaisesRegex(Exception, 'Try --term "Kowalski"'):
            htr_search.parse_terms(["Kowalski|Jo"])


class TestSplitNames(Search):
    def test_split_name_beside_a_loose_match(self):
        """Q880"""
        hit = self.hit("Piotr Kowalik\nsyn Kowal\nski Jan", "Kowalski", "--locations")
        self.assertEqual((hit["edits"], hit["line"]), (1, "Piotr Kowalik"))
        self.assertEqual(hit["split_name"], {"line": "syn Kowal | ski Jan", "transcription_lines": [2, 3]})
        self.assertIn("[also joined without a hyphen, check the image: 'syn Kowal | ski Jan', lines=2-3]", self.text)
        self.assertNotIn("transcription_lines", self.hit("Piotr Kowalik\nsyn Kowal\nski Jan", "Kowalski")["split_name"])
        self.assertIn("split_name", self.hit("Anna Kowalskiewicz\nsyn Kowal\nski Jan", "Kowalski"))

    def test_no_split_name_beside_a_good_match(self):
        """Q880"""
        for text in ("Piotr Kowalski\nsyn Kowal\nski Jan", "Piotr Kowalik\nsyn Kowal\nJan Lis", "Piotr Kowalik\nsyn Kowal, \nski Jan", "Piotr Kowalik\nkowal\nski Jan",
                     "Piotr Kowalik\nsyn Kowal\nSki Jan", "Anna Kowalskiewicz\nsyn Jan", "Anna Kowalskiewicz\ni Jan"):
            with self.subTest(text):
                self.assertNotIn("split_name", self.hit(text, "Kowalski"))
                self.assertNotIn("also joined", self.text)
        self.assertNotIn("split_name", self.hit("Piotr Kowalski\nsyn Kowal\nski Jan", "Kowalski", "--max-edits", "0"))
        self.assertEqual(self.order("Piotr Kowalik\nsyn Kowal\nski", "Kowalik", term="Kowalski"), ["p1", "p2"])

    def test_blank_row_ends_a_word(self):
        """Q409"""
        for text in ("An-\n\nne", "An-\n  \nne Lis", "Jan\nAn-\n\nne", "Jan\n\nAn-\n\n\nne\n\nLis", "An\n\n-ne", "An-\r\n\r\nne\r\n"):
            with self.subTest(text):
                self.assertIsNone(self.hit(text, "Anne"))
        for text in ("An-\nne", "\n\nAn-\nne\n\n", "Jan\n\nAn-\nne", "Jan Lis\r\nAn-\r\nne\r\n", "Jan\n\nAn-\n\nne\n\nLis\n", "Jan\r\r\nAn-\r\r\nne\r\r\nLis"):
            with self.subTest(text):
                self.assertEqual(self.marks(text, "Anne"), (0, []))
        # A long name that a blank row splits stays a guess.
        self.assertEqual(self.marks("Jan Kowal-\n\nski", "Kowalski"), (0, ["joined_without_hyphen"]))

    def test_blank_row_in_other_text_fields(self):
        """Q409"""
        for name, data in (("p1.json", json.dumps({"text": "An-\n\nne"})), ("p1.xml", "<PcGts><Page><TextRegion><TextEquiv><Unicode>An-\n\nne</Unicode></TextEquiv></TextRegion></Page></PcGts>")):
            for text, count in ((data, 0), (data.replace("\n\n", "\n").replace("\\n\\n", "\\n"), 1)):
                with self.subTest(name=name, count=count):
                    path = self.write(name, text)
                    self.assertEqual(json.loads(self.run_tool(htr_search, path, "--term", "Anne", "--json")[1])["pages_matched"], count)


class TestWords(Search):
    def matched(self, text, *terms):
        found = self.search(text, terms=terms, extra=("--min-terms", str(len(terms))))
        return sorted(found[0]["terms"]) if found else []

    def test_one_word_is_one_term(self):
        """Q1473"""
        for text, terms in (("Januszewski Piotr", ("Jan", "Januszewski")), ("Петръ Ивановъ", ("Иван", "Иванов")), ("Anna Januszewska\nPiotr Januszewskiego", ("Jan", "Januszewski")),
                            ("Janiszewski Piotr", ("Jan", "Januszewski")), ("Januszewski", ("Jan|Johann", "Januszewski|Янушевский")), ("Piotr Janu-\nszewski", ("Jan", "Januszewski")),
                            ("Stefanowicz", ("Stefanowicz", "Stefan"))):
            with self.subTest(text):
                self.assertEqual(self.matched(text, *terms), [])
        self.search("Januszewski Piotr", terms=["Jan", "Januszewski"])
        self.assertIn("\t1/2\tJanuszewski [edits=0]", self.text)
        self.assertIn("Terms without a match on the searched pages: Jan.", self.text)

    def test_two_words_are_two_terms(self):
        """Q1473"""
        for text, terms in (("Jan Januszewski", ("Jan", "Januszewski")), ("Januszewski\nJan", ("Jan", "Januszewski")), ("Januszewski\nsyn Jana", ("Jan", "Januszewski")),
                            ("Januszewski\nJanowski", ("Jan", "Januszewski")), ("Januszewski Janowski", ("Jan", "Januszewski")), ("Januszewski Piotr", ("Januszewski", "Piotr")),
                            ("Januarii Nowak", ("Jan", "Nowak")), ("Stefen Stefanowicz", ("Stefan", "Stefanowicz")), ("Stefanowicz\nStefen", ("Stefan", "Stefanowicz")),
                            ("Januszewski-Janowski", ("Jan", "Januszewski"))):
            with self.subTest(text):
                self.assertEqual(self.matched(text, *terms), sorted(terms))
        found = self.search("x Januszewski\nJanowski", terms=["Jan", "Januszewski"])[0]["terms"]["Jan"]
        self.assertEqual((found["line"], found["inside_longer_word"]), ("Janowski", True))
        found = self.search("Stefen Stefanowicz", terms=["Stefan", "Stefanowicz"])[0]["terms"]["Stefan"]
        self.assertEqual((found["line"], found["edits"], found.get("inside_longer_word")), ("Stefen Stefanowicz", 1, None))

    def test_armenian_croatian_and_dutch_surnames(self):
        """Q1377"""
        for text, term in (("Petrosyan Aram", "Petros"), ("Karapetian Garabed", "Karapet"), ("Карапетянъ", "Карапет"), ("Карапетяна", "Карапет"), ("Karapetean", "Karapet"),
                           ("Marković", "Marko"), ("Маркович", "Марко"), ("Марковић", "Марко"), ("Horvatić", "Horvat"), ("Pieter Jansz", "Jan"), ("Trijn Jansdr", "Jan"),
                           ("Pieter Jansz.", "Jan"), ("Janz", "Jan"), ("Petrosyants", "Petros"), ("Петросянцъ", "Петрос"), ("Horvatich", "Horvat"), ("Novakić", "Novak")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, INSIDE))
        for text, term in (("Jana", "Jan"), ("Petrosa", "Petros"), ("Karapeta", "Karapet"), ("Карапетомъ", "Карапет"), ("z Kowalskich", "Kowalski"), ("Wielkich", "Wielki"),
                           ("Tomasz", "Tomas"), ("Ferencz", "Ferenc"), ("Lőrincz", "Lőrinc"), ("Kowalskich", "Kowalsk"), ("Łukasz", "Lukas"), ("Zarembianka", "Zaremba"), ("Zarembianki", "Zaremba"), ("Nowakowa", "Nowak"), ("Marković", "Marković"),
                           ("Petrosyan", "Petrosyan"), ("Wysockich", "Wysocki"), ("Jansa", "Jans"), ("Иванами", "Иван")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, []))
        self.assertNotIn("inside_longer_word", self.hit("Marku", "Marko") or {})

    def test_part_of_a_hyphenated_name(self):
        """Q1172"""
        for text, term in (("Anna Kowalska-Wilk", "Wilk"), ("Jan Wilk-Kowalski", "Wilk"), ("Jean-Paul Roux", "Jean"), ("Hans-Karl Otto", "Karl"), ("Jan(Johann) Nowak", "Jan"),
                           ("Jan[Johann] Nowak", "Jan"), ("syn Wilka-Kowalskiego", "Wilk"), ("Kowalska–Wilk", "Wilk"), ("Nowak-Kowalski", "Nowak"), ("Анна Лисъ-Волкъ", "Лис"),
                           ("KOWALSKA-WILK", "Wilk"), ("Jan Wilk-Lis", "Jan Wilk"), ("Anna Kowalska-Wilk\nx", "Wilk")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, []))
        for text, term in (("Wilkowski", "Wilk"), ("Anna Kowalska-Wilkowska", "Wilk"), ("Kowal(ski)", "Kowal"), ("Wilk[illegible]", "Wilk"), ("Wilk[Illegible]", "Wilk"),
                           ("Jan-uszewski", "Jan"), ("Nowak[owski]", "Nowak"), ("Dezydery-Januszewski", "Jan"), ("Nowa-Kowski", "Nowak")):
            with self.subTest(text):
                self.assertEqual(self.marks(text, term), (0, INSIDE))
        self.assertEqual(self.order("Piotr Wilkowski", "Anna Kowalska-Wilk", term="Wilk"), ["p2", "p1"])

    def order(self, *texts, term):
        return [match["page"] for match in self.search(*texts, terms=[term])]

    def test_belarusian_and_serbian_letters(self):
        """Q888"""
        self.assertIsNone(self.hit("вокругъ села", "Воўк"))
        self.assertIsNone(self.hit("море", "Ђорђе"))
        for text, term in (("Янка Воўк", "Воўк"), ("Янка Воу\u0306к", "Воўк"), ("Янка Воўк", "Воу\u0306к"), ("Ђорђе", "Ђорђе"), ("ЂОРЂЕ", "Ђорђе"), ("Јован", "Јован"), ("Иованъ", "Јован"),
                           ("Петровић", "Петровић"), ("Петровичъ", "Петровић"), ("Љубица Његош", "Љубица"), ("Његош", "Његош"), ("Џорџ", "Џорџ"), ("Ќосев", "Ќосев"), ("Ѓорѓи", "Ѓорѓи")):
            with self.subTest(text=text, term=term):
                self.assertEqual(self.marks(text, term), (0, []))
                self.assertEqual(self.run_tool(htr_search, self.root, "--term", term)[2], "")
        for text, term in (("Волкъ", "Волк"), ("Ильинъ", "Ильин"), ("Ґудзь", "Гудзь"), ("Їжакевич", "Їжакевич"), ("Андрей", "Андреи\u0306"), ("Іванъ", "Иван")):
            with self.subTest(text=text, term=term):
                self.assertEqual(self.marks(text, term), (0, []))


SIGNATURE = "Akt ten po przeczytaniu podpisaliśmy. Ks. Wincenty Szczepanik"


class TestRepeatedLine(Search):
    VARIANTS = ("Józef Sczepański", "Anna Szczepansky", "Jan Szczepanska", "Piotr Szczepaniski", "Józef Sczepanski")

    def test_signature_comes_last(self):
        """Q1156"""
        signed = [f"Akt {n}\nJan Lis\n{SIGNATURE}" for n in range(30)]
        texts = signed[:12] + [f"Akt\n{name}\nx" for name in self.VARIANTS] + signed[12:] + ["Szczepański"]
        found = self.search(*texts, terms=["Szczepański"], extra=("--top", "6"))
        self.assertEqual({m["terms"]["Szczepański"]["line"] for m in found}, {*self.VARIANTS, "Szczepański"})
        self.assertEqual(self.text.count(SIGNATURE), 1)
        self.assertRegex(self.text, f"30 pages.*{re.escape(SIGNATURE)}")
        found = self.search(*texts, terms=["Szczepański"], extra=("--top", "40"))
        self.assertEqual([m["terms"]["Szczepański"]["line"] == SIGNATURE for m in found], [False] * 6 + [True] * 30)
        self.assertEqual([m["page"] for m in found[6:9]], ["p1", "p2", "p3"])
        self.assertEqual(self.text.count(SIGNATURE), 1)
        self.assertEqual(len(re.findall(r"\.txt\t", self.text)), 36)
        report = json.loads(self.run_tool(htr_search, self.root, "--term", "Szczepański", "--json")[1])
        self.assertEqual(report["repeated_lines"], [{"term": "Szczepański", "line": SIGNATURE, "edits": 1, "pages": 30}])
        self.assertEqual((report["pages_matched"], report["matches_shown"]), (36, 36))

    def test_page_with_a_signature_and_a_variant(self):
        """Q1156: the variant must not hide behind the signature of the act above it."""
        texts = [f"{SIGNATURE}\nAkt {n}\n{'Józef Sczepański' if n in (2, 25) else 'Jan Lis'}" for n in range(30)]
        found = self.search(*texts, terms=["Szczepański"], extra=("--top", "2", "--locations"))
        self.assertEqual([(m["page"], m["terms"]["Szczepański"]["line"], m["terms"]["Szczepański"]["transcription_lines"]) for m in found],
                         [("p3", "Józef Sczepański", [3]), ("p26", "Józef Sczepański", [3])])
        self.assertEqual(found[0]["terms"]["Szczepański"]["other_matching_lines"], 1)

    def test_two_terms_with_a_signature(self):
        """Q1156"""
        texts = [f"Jan Lis\n{SIGNATURE}"] * 12 + ["Jan Sczepański", "Jan Lis"]
        found = self.search(*texts, terms=["Szczepański", "Jan"], extra=("--top", "2"))
        self.assertEqual([m["page"] for m in found], ["p13", "p14"])
        found = self.search(*texts, terms=["Szczepański", "Jan"], extra=("--min-terms", "2"))
        self.assertEqual(len(found), 13)
        self.assertEqual(found[0]["page"], "p13")

    def test_ordinary_lists_keep_their_order(self):
        """Q1156"""
        for texts in ([SIGNATURE] * 9 + ["Szczepanska Anna", "Anna Sczepanski"], ["Ks. Szczepański"] * 12 + ["Sczepański"], [f"{n} Szczepanik" for n in range(12)] + ["Sczepański"]):
            with self.subTest(texts[0]):
                found = self.search(*texts, terms=["Szczepański"])
                self.assertNotIn("same line", self.text)
                self.assertEqual(self.report()["repeated_lines"], [])
                exact = [m["page"] for m in found if m["terms"]["Szczepański"]["edits"] == 0]
                self.assertEqual([m["page"] for m in found], exact + [f"p{n}" for n in range(1, len(texts) + 1) if f"p{n}" not in exact])
        self.assertEqual(len(self.search(*[SIGNATURE] * 12, terms=["Szczepański"], extra=("--top", "0"))), 0)

    def report(self):
        return json.loads(self.run_tool(htr_search, self.root, "--term", "Szczepański", "--json")[1])


    def test_quick_check_loses_no_line(self):
        """Q1156: the second look must cost little, so a cheap test skips lines beyond the limit."""
        letters = random.Random(17)
        for _ in range(4000):
            pattern = "".join(letters.choices("kowals", k=letters.randint(5, 16)))
            text = list("".join(letters.choices("kowals", k=letters.randint(0, 9))) + pattern + "".join(letters.choices("kowals", k=letters.randint(0, 9))))
            for _ in range(letters.randint(0, 5)):
                text[letters.randrange(len(text))] = letters.choice(("", "k", "x", "ow"))
            text = "".join(text) or "x"
            for limit in (1, 2, 3, 4):
                if htr_search.substring_distance(pattern, text) <= limit:
                    self.assertTrue(any(piece in text for piece in htr_search._pieces(pattern, limit)), (pattern, text, limit))


class TestInput(Folder):
    def report(self, *args):
        code, out, _ = self.run_tool(htr_search, *args, "--json")
        return code, json.loads(out), self.run_tool(htr_search, *args)[1]

    def export(self, name, *lines):
        self.write(f"{name}.txt", "\n".join(lines))
        (self.root / "e").mkdir(exist_ok=True)
        stem = name.rsplit("/", 1)[-1]
        self.write(f"e/page/{stem}.xml", page_xml(*lines))
        self.write(f"e/alto/{stem}.xml", alto_xml(*lines))

    def test_page_in_several_formats(self):
        """Q1455"""
        (self.root / "e").mkdir()
        for number in range(1, 4):
            self.export(f"e/txt/000{number}", f"Jan Kowalski syn {'xyz'[number - 1]}", "Anna Kowal-", "ska")
        code, report, text = self.report(self.root / "e", "-r", "--term", "Kowalski")
        self.assertEqual((code, report["pages_total"], report["pages_with_text"], report["pages_matched"]), (0, 3, 3, 3))
        self.assertEqual([m["source_file"] for m in report["matches"]], [str(self.root / f"e/page/000{n}.xml") for n in (1, 2, 3)])
        self.assertEqual(report["other_formats"][0], {"file": str(self.root / "e/page/0001.xml"), "others": [str(self.root / "e/alto/0001.xml"), str(self.root / "e/txt/0001.txt")]})
        self.assertEqual((len(report["other_formats"]), report["same_text_files"], report["input_coverage_complete"]), (3, [], True))
        self.assertIn("6 files repeat the text of 3 pages in other formats", text)
        known = self.write("known.csv", "file,term\n0001,Kowalski\n0002.xml,Kowalski\n")
        report = self.report(self.root / "e", "-r", "--known", known)[1]
        self.assertEqual((report["found_count"], report["unchecked"]), (2, []))

    def test_formats_in_one_folder(self):
        """Q1455"""
        self.write("f/a.xml", page_xml("Jan Kowalski"))
        self.write("f/a.txt", "Jan Kowalski\n")
        self.write("f/a.json", json.dumps([{"text": "Jan Kowalski"}]))
        self.write("f/b.txt", "Jan Kowalski")
        _, report, text = self.report(self.root / "f", "--term", "Kowalski")
        self.assertEqual((report["pages_total"], [m["page"] for m in report["matches"]]), (2, ["a", "b"]))
        self.assertIn("2 files repeat the text of 1 page in other formats", text)

    def test_other_pages_with_equal_names_stay_apart(self):
        """Q1455"""
        self.write("v/1.txt", "Jan Kowalski syn Piotra")
        for place, text in (("x", "Jan Kowalski syn Piotra"), ("y", "Anna Kowalska")):
            (self.root / place).mkdir()
            self.write(f"{place}/1.txt", text)
        self.write("page/1.xml", page_xml("Jan Kowalski syn Piotra"))
        self.write("txt/1.txt", "Jan Kowalski syn Pawła")
        self.write("txt/2.txt", "Zofia Kowalska")
        _, report, text = self.report(self.root, "-r", "--term", "Kowalski")
        self.assertEqual((report["pages_total"], report["pages_matched"], report["other_formats"]), (6, 6, []))
        self.assertNotIn("other formats", text)
        known = self.write("known.csv", "file,term\n1,Kowalski\n")
        self.assertEqual(self.report(self.root / "page", self.root / "txt", "--known", known)[1]["unchecked_count"], 1)

    def test_formats_that_split_a_word_in_another_way_are_both_searched(self):
        """Q1455: a space inside a line changes what a search finds. A line that ends elsewhere does not."""
        self.write("page/1.xml", page_xml("Jan Ko walski", "syn Piotra"))
        self.write("txt/1.txt", "Jan Kowalski\nsyn Piotra")
        self.write("page/2.xml", page_xml("Zofia Kowalski", "z domu Nowak"))
        self.write("txt/2.txt", "Zofia\nKowalski z domu Nowak")
        _, report, _ = self.report(self.root, "-r", "--term", "Kowalski", "--max-edits", "0")
        self.assertEqual([m["source_file"] for m in report["matches"]], [str(self.root / name) for name in ("txt/1.txt", "page/2.xml", "page/1.xml")])
        self.assertEqual([entry["file"] for entry in report["other_formats"]], [str(self.root / "page/2.xml")])

    def test_empty_page_in_several_formats(self):
        """Q1455"""
        self.write("page/1.xml", "<PcGts><Page><TextLine/></Page></PcGts>")
        self.write("txt/1.txt", "\n")
        self.write("page/2.xml", "<PcGts><Page><TextLine/></Page></PcGts>")
        self.write("txt/2.txt", "Jan Kowalski")
        report = self.report(self.root, "-r", "--term", "Kowalski")[1]
        self.assertEqual((report["pages_total"], report["pages_matched"]), (3, 1))
        self.assertEqual(report["pages_without_text"], [str(self.root / "page/1.xml"), str(self.root / "page/2.xml")])

    def test_folder_of_crop_notes(self):
        """Q966"""
        note = json.dumps({"region_id": "R1", "image_sha256": "0" * 64, "box_pixels": [0, 0, 9, 9], "crop_pixels": [0, 0, 9, 9]})
        self.write("cs/a.txt", "Jan Kowalski")
        self.write("cs/crops/R1.json", note)
        self.write("cs/crops/R1.jpg", "x")
        self.write("cs/crops/R2.json", note)
        _, report, text = self.report(self.root / "cs", "--term", "Kowalski")
        self.assertEqual((report["unsearched_folders"], report["input_coverage_complete"]), ([], True))
        self.assertNotIn("Subfolders not searched", text)
        for name, data in (("b.txt", "Jan"), ("b.json", '{"text": "Jan"}'), ("c.json", "{"), ("d.json", '{"lines": [], "region_id": 1, "image_sha256": 1, "box_pixels": 1}'), ("e.json", '["region_id", "image_sha256", "box_pixels"]')):
            with self.subTest(name):
                path = self.write(f"cs/crops/{name}", data)
                self.assertEqual(self.report(self.root / "cs", "--term", "Kowalski")[1]["unsearched_folders"], [str(self.root / "cs/crops")])
                path.unlink()


class TestKnown(Folder):
    def known(self, table, *args):
        path = self.write("known.csv", table)
        code, out, err = self.run_tool(htr_search, self.root / "k", "--known", path, *args)
        report = self.run_tool(htr_search, self.root / "k", "--known", path, *args, "--json")
        return code, out + err, json.loads(report[1]) if report[1] else {}

    def setUp(self):
        super().setUp()
        self.write("k/1.txt", "Anna Lis\nJan Kuhlitza\nPiotr Nowak")
        self.write("k/2.txt", "Jan Kulesza")

    def test_missed_name_shows_the_closest_line(self):
        """Q967"""
        code, text, report = self.known("file,term\n1,Kulesza\n2,Kulesza\n1,Иван\n")
        self.assertEqual((code, report["found_count"], report["missed_count"]), (0, 1, 2))
        self.assertEqual(report["missed"][0], {"file": "1", "term": "Kulesza", "closest_line": "Jan Kuhlitza", "closest_edits": 3, "edit_limit": 1})
        self.assertIn("  missed  1: Kulesza (closest line: 'Jan Kuhlitza', 3 edits, limit 1)\n", text)
        self.assertEqual(report["missed"][1], {"file": "1", "term": "Иван"})
        self.assertIn("  missed  1: Иван\n", text)
        self.assertEqual(self.known("file,term\n1,Kulesza\n", "--max-edits", "3")[2]["found_count"], 1)
        self.assertIn("1 edit, limit 0)", self.known("file,term\n2,Kulisza\n", "--max-edits", "0")[1])
        self.assertNotIn("closest", self.known("file,term\n2,Kulesza\n")[1])
        self.write("k/3.txt", "Bob Ott")
        self.assertEqual(self.known("file,term\n3,Kulesza\n")[2]["missed"], [{"file": "3", "term": "Kulesza"}])

    def test_table_from_excel(self):
        """Q579"""
        plain = self.known("file,term\n1,Nowak\n2,Kulesza\n1,Kulesza\n")
        for table in ("file;term\n1;Nowak\n2;Kulesza\n1;Kulesza\n", "File, Term\n1, Nowak\n2, Kulesza\n1, Kulesza\n", "\ufeffFile;Term\r\n1;Nowak\r\n2;Kulesza\r\n1;Kulesza\r\n;\r\n",
                      '"File";" TERM "\n1;"Nowak"\n2;Kulesza\n1;Kulesza\n', "file\tterm\n1\tNowak\n2\tKulesza\n1\tKulesza\n", "File;Term;Note, page\n1;Nowak;\n2;Kulesza;a, b\n1;Kulesza;\n", 'Term, File, Note\nNowak, 1, "a, b"\nKulesza, 2,\nKulesza, 1,\n'):
            with self.subTest(table):
                self.assertEqual(self.known(table), plain)
        self.assertEqual(self.known("file;term\n1;Nowak, Piotr\n")[2]["known_total"], 1)
        self.assertEqual(self.known("File,file,term\nx,1,Nowak\n")[2]["found_count"], 1)
        for table, part in (("File,FILE,term\n1,1,Nowak\n", "one 'file' column"), ("name;term\n1;Nowak\n", "one 'file' column"), ("file;term\n1;Nowak;Jan\n", "Quote a name that contains a semicolon"),
                            ("file,term\n1,Nowak,Jan\n", "Quote a name that contains a comma"), ("", "one 'file' column")):
            with self.subTest(table):
                code, text, _ = self.known(table)
                self.assertEqual(code, 2)
                self.assertIn(part, text)


class TestSpeed(Search):
    def test_long_input_stays_fast(self):
        start = time.process_time()
        for unit in ("a?", "[a", "a[b]", "_", "a_", "?", "-A", "$", "a(", "a.?"):
            htr_search.term_notes([(unit * 20000)[:20000]])
        lines = [["Jan-" * 8000], ["Jan" * 12000], ["Januszewski " * 4000], ["Januszewski-" * 4000], ["Jan(" * 8000], ["Petrosyan" * 4000]]
        terms = htr_search.parse_terms(["Jan", "Januszewski", "Petros"])
        for line in lines:
            htr_search.search_page("p", [line], terms, None)
        htr_search.search_page("p", [[f"Januszewski {n}"] for n in range(3000)], terms, None)
        self.assertLess(time.process_time() - start, 30)


if __name__ == "__main__":
    unittest.main()
