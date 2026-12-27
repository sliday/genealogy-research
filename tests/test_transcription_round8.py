"""Check wrapped names, old letters, encodings and notes of the page search on fictional pages."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import htr_search as htr

PAGE = ('<PcGts xmlns="http://schema.primaresearch.org/PAGE/gts/pagecontent/2013-07-15"><Page{}><TextRegion><TextLine>'
        '<TextEquiv><Unicode>{}</Unicode></TextEquiv></TextLine></TextRegion></Page></PcGts>')


class Pages(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, name, text, encoding="utf-8"):
        path = self.root / name
        path.write_bytes(text.encode(encoding))
        return path

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = htr.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()

    def report(self, *args):
        code, out, _ = self.run_main(*args, "--json")
        return code, json.loads(out)

    def hit(self, text, term, *extra):
        """Return the details of one term on one page, or None."""
        page = self.write("page.txt", text)
        matches = self.report(page, "--term", term, "--locations", *extra)[1]["matches"]
        return next(iter(matches[0]["terms"].values())) if matches else None


class TestTermNotes(Pages):
    def notes(self, *terms):
        page = self.write("p.txt", "corka Jana")
        return self.run_main(page, *(arg for term in terms for arg in ("--term", term)))[2]

    def test_slash_and_comma_between_spellings(self):
        """Q786"""
        for term in ("Kulesza/Kulesha", "Kulesza,Kulesha", "Kulesza, Kulesha", "Kulesza ; Kulesha"):
            with self.subTest(term=term):
                err = self.notes(term)
                self.assertIn("--term 'Kulesza|Kulesha'", err)
                self.assertIn(repr(term), err)
                self.assertNotIn("Word order", err)
                self.assertEqual(err.count("\n"), 1)
        self.assertIn("--term 'Кулеша|Кулеш|Kulesza'", self.notes("Кулеша/Кулеш|Kulesza"))

    def test_joined_spellings_beside_another_note(self):
        """Q786: one note must not hide the next."""
        err = self.notes("Kulesza/Kulesha", "Jan Kowalski", "Nowak 1872")
        for part in ("Kulesza|Kulesha", "Word order counts in 'Jan Kowalski'", "'1872' in 'Nowak 1872'"):
            self.assertIn(part, err)
        err = self.notes("Kulesza/Kulesha", "Nowak,Novak")
        self.assertIn("'Kulesza|Kulesha'", err)
        self.assertIn("'Nowak|Novak'", err)

    def test_ordinary_terms_stay_quiet(self):
        """Q786"""
        for term in ("Kowalska-Nowak", "Kulesza|Kulesha", "O'Brien", "Kowalski, J.", "г. Самара", "Лук'янов", "Kulesza/",
                     "Müller", "Подъячевъ", "zu Hohenfeld"):
            with self.subTest(term=term):
                self.assertEqual(self.notes(term), "")


class TestWraps(Pages):
    def test_hyphen_at_the_start_of_the_next_line(self):
        """Q784"""
        self.assertEqual(self.hit("Jan Kowal\n-ski syn Adama", "Kowalski"),
                         {"edits": 0, "line": "Jan Kowal | -ski syn Adama", "transcription_lines": [1, 2]})
        for text, term in (("Иванъ Петро\n—вскій", "Петровский"), ("Anna Kowalska\n-Nowak", "Kowalska-Nowak"),
                           ("Hans Hohen\n¬felder", "Hohenfelder"), ("Kowal\n-ski, Piotr Nowa\n-kowski", "Nowakowski")):
            with self.subTest(text=text):
                self.assertEqual(self.hit(text, term)["edits"], 0)

    def test_list_items_do_not_join(self):
        """Q784"""
        for text, term in (("Jan Kowal\n- ski", "Kowalski"), ("- Maria\n- Anna", "Marianna"), ("-Maria\n-Anna", "Marianna"),
                           ("— Іванъ\n— Овчаръ", "Івановчар"), ("Kowal\n-1850 ski", "Kowalski"), ("Hans\n– felder", "Hansfelder")):
            with self.subTest(text=text):
                self.assertIsNone(self.hit(text, term))

    def test_wrap_without_a_hyphen(self):
        """Q783"""
        page = self.write("p1.txt", "Dnia 3 maja Jan Kowal\nski syn Adama")
        details = self.report(page, "--term", "Kowalski", "--locations")[1]["matches"][0]["terms"]["Kowalski"]
        self.assertEqual(details, {"edits": 0, "line": "Dnia 3 maja Jan Kowal | ski syn Adama",
                                   "joined_without_hyphen": True, "transcription_lines": [1, 2]})
        out = self.run_main(page, "--term", "Kowalski", "--locations")[1]
        self.assertIn("joined without a hyphen", out)
        self.assertIn("check the image", out)
        self.assertIn("[lines=1-2]", out)
        for text, term in (("Jan Kowal:\nski", "Kowalski"), ("Иванъ Куле\nшовъ", "Кулешов"), ("JAN KOWAL\nSKI", "Kowalski"),
                           ("Оле\nксієнко", "Олексієнко"), ("Jana Kowal\nskiego", "Kowalski"), ("Hans Schnei\nderhan", "Schneiderhan")):
            with self.subTest(text=text):
                self.assertIs(self.hit(text, term)["joined_without_hyphen"], True)

    def test_separate_words_do_not_join(self):
        """Q783"""
        for text, term in (("Anna\nMaria", "Annamaria"), ("syn Jan\nKowska Anna", "Jankowska"), ("mieszka na\ndolskim", "Nadolski"),
                           ("Kowal,\nski", "Kowalski"), ("w lipo\nwskich lasach", "Lipowski"), ("Кузнецовъ\nского", "Кузнецовский"),
                           ("Кузнецов\ncórka", "Кузнецовский"), ("Kowal.\nski", "Kowalski"), ("Karl\nHeinz", "Karlheinz"),
                           ("Иванъ\nОвчаренко", "Ивановчаренко"), ("жила за\nлеским", "Залеский"), ("Kowal\nsyn\nski", "Kowalski"),
                           ("Now\nak", "Nowak"), ("Петро\nВський", "Петровський"), ("Jan Kowal\nskarżył się", "Kowalski"),
                           ("Иван\nовладел ремеслом", "Иванов"), ("Herr Schneider\nhandelte", "Schneiderhan")):
            with self.subTest(text=text):
                self.assertIsNone(self.hit(text, term, "--max-edits", 1))

    def test_explicit_zero_edits_turns_joins_off(self):
        """Q783"""
        text = "Jan Kowal\nski syn Adama"
        self.assertIsNone(self.hit(text, "Kowalski", "--max-edits", 0))
        for extra in ((), ("--max-edits", 1)):
            self.assertIs(self.hit(text, "Kowalski", *extra)["joined_without_hyphen"], True)
        self.assertEqual(self.hit("Jan Kowal-\nski", "Kowalski", "--max-edits", 0)["edits"], 0)
        terms = htr.parse_terms(["Kowalski"])
        guess = htr.search_page("a", [["Jan Kowal"], ["ski"]], terms, 1)
        self.assertLess(guess.score, htr.search_page("b", [["Kowolski"]], terms, 1).score)

    def test_unmarked_wrap_never_replaces_a_normal_hit(self):
        """Q783"""
        for text, line in (("Jan Kowal\nski\nAdam Kowalski", "Adam Kowalski"), ("Jan Kowal\nski\nAdam Kowolski", "Adam Kowolski"),
                           ("Jan Kowal\nski\nAdam Kowal-\nski", "Adam Kowal- | ski")):
            with self.subTest(text=text):
                hit = self.hit(text, "Kowalski")
                self.assertEqual(hit["line"], line)
                self.assertNotIn("joined_without_hyphen", hit)

    def test_unmarked_wrap_ranks_last_and_counts_others(self):
        """Q783"""
        self.write("a.txt", "Jan Kowal\nski\nAnna Kowal\nska")
        self.write("b.txt", "Jan Kowolski")
        matches = self.report(self.root, "--term", "Kowalski")[1]["matches"]
        self.assertEqual([m["page"] for m in matches], ["b", "a"])
        self.assertEqual(matches[1]["terms"]["Kowalski"]["other_matching_lines"], 1)
        self.assertEqual(self.report(self.root, "--term", "Kowalski", "--top", "1")[1]["matches"][0]["page"], "b")

    def test_unmarked_wrap_in_alternative_readings(self):
        """Q783"""
        page = self.write("p.json", json.dumps([{"text": "Jan Lis", "alt": "Jan Kowal"}, {"text": "sty", "alt": "ski"}]))
        hit = self.report(page, "--term", "Kowalski", "--json-field", "text", "--json-field", "alt")[1]["matches"][0]
        self.assertEqual(hit["terms"]["Kowalski"]["line"], "Jan Kowal | ski")

    def test_known_names_mark_the_unmarked_wrap(self):
        """Q783"""
        self.write("p1.txt", "Jan Kowal\nski")
        self.write("p2.txt", "Jan Kowalski")
        table = self.write("known.csv", "file,term\np1.txt,Kowalski\np2.txt,Kowalski\n")
        args = (self.root / "p1.txt", self.root / "p2.txt", "--known", table)
        found = self.report(*args)[1]["found"]
        self.assertEqual([entry.get("joined_without_hyphen") for entry in found], [True, None])
        self.assertEqual(self.run_main(*args)[1].count("joined without a hyphen"), 1)


class TestLetters(Pages):
    def test_omega_and_small_yus(self):
        """Q696"""
        for text, term in (("Ѡсипъ", "Осип"), ("Ѧковъ", "Яков"), ("Петрѡвъ", "Петров"), ("Ѡсипъ", "Ѡсипъ"), ("Осипъ", "Ѡсипъ")):
            with self.subTest(text=text):
                self.assertEqual(self.hit(text, term)["edits"], 0)
        self.assertEqual(self.run_main(self.root, "--term", "Ѡсипъ", "--term", "Ѧковъ")[2], "")

    def test_other_old_letters_stay(self):
        """Q696"""
        for text, term in (("Ѳедоръ", "Федор"), ("Сѵмеонъ", "Симеон"), ("Мѣщанинъ", "Мещанин"), ("Їжакевич", "Ижакевич"),
                           ("Kузнeцов", "Кузнецов")):
            with self.subTest(text=text):
                self.assertEqual(self.hit(text, term)["edits"], 0)
        self.assertIsNone(self.hit("Есипъ", "Осип"))
        self.assertIsNone(self.hit("Юковъ", "Яков"))

    def test_cyrillic_lookalikes_in_latin_names(self):
        """Q575"""
        for text in ("Jan K\u043ew\u0430lski", "Jan \u041aow\u0430lski", "\u041a\u041eW\u0410LSKI", "syn K\u043ew\u0430l-\nski"):
            with self.subTest(text=text):
                self.assertEqual(self.hit(text, "Kowalski")["edits"], 0)
        self.assertEqual(self.hit("Adam N\u043ewak, Иванъ Петровъ", "Nowak")["edits"], 0)

    def test_earlier_matches_stay(self):
        """Q575 and Q696: a match that ignored the doubtful letters keeps its edits."""
        for text, term, edits in (("Karl d\u0435n Heinz", "Karlheinz", 2), ("Bar\u0430tosz", "Bartosz", 0), ("Сидѡрчукъ", "Сидрчук", 0)):
            with self.subTest(text=text):
                self.assertEqual(self.hit(text, term)["edits"], edits)

    def test_cyrillic_words_stay_unmatched_by_latin_terms(self):
        """Q575: also with one Latin letter in a Cyrillic word."""
        for text, term in (("Сора", "Copa"), ("Тамара", "Tamara"), ("\u041a\u043e\u0432\u0430\u043b\u044c\u0441\u043a\u0438\u0439", "Kowalski"),
                           ("Мaтеуш", "Mateusz"), ("Кoсма", "Kosma"), ("Марта", "Marta"), ("Соса", "Coca")):
            with self.subTest(text=text):
                self.assertIsNone(self.hit(text, term))

    def test_mixed_lines_fold_as_before(self):
        """Q575"""
        for text, folded in (("Иванъ Kowalski", "kowalski"), ("Kowalskiй", "kowalski"), ("Straßner Łódź", "strassnerlodz"),
                             ("Müller (Мюллеръ)", "muller"), ("Анна Anna", "anna")):
            self.assertEqual(htr.fold_latin(text), folded)


class TestFiles(Pages):
    def test_utf8_page_beside_a_legacy_page(self):
        """Q785"""
        self.write("a.txt", "Петръ Кулешъ", "cp1251")
        utf8 = self.write("b.txt", "Петръ Кулешъ\nИванъ")
        args = (self.root, "--term", "Кулеш", "--encoding", "cp1251")
        code, report = self.report(*args)
        self.assertEqual((code, report["pages_matched"], report["read_as_utf8"]), (0, 2, [str(utf8)]))
        out = self.run_main(*args)[1]
        self.assertIn("read as UTF-8", out)
        self.assertIn("b.txt", out)
        self.assertNotIn("a.txt'", out)
        table = self.write("known.csv", "file,term\nb.txt,Кулеш\n")
        report = self.report(utf8, "--known", table, "--encoding", "cp1251")[1]
        self.assertEqual((report["found_count"], report["read_as_utf8"]), (1, [str(utf8)]))

    def test_legacy_pages_stay_legacy(self):
        """Q785"""
        for encoding, text in (("cp1251", "Гёте и Кулешъ №5"), ("cp1250", "Józef Wójcik, Łódź"), ("cp1252", "Straß« Kulesz"),
                               ("cp1252", "Müller und Groß"), ("koi8-r", "Пётръ Кулешъ"), ("cp866", "Кулешъ"), ("cp1251", "Kulesza"),
                               ("utf-16", "Józef Кулешъ"), ("cp1252", "MENÜ» Kulesz")):
            with self.subTest(encoding=encoding, text=text):
                page = self.write("p.txt", text, encoding)
                found: list[str] = []
                self.assertEqual(htr.read_lines(page, ["text"], encoding, utf8_files=found), [[text]])
                self.assertEqual(found, [])
        self.assertEqual(self.report(self.write("p.txt", "Józef"), "--term", "Jozef")[1]["read_as_utf8"], [])

    def test_names_the_json_fields(self):
        """Q698"""
        page = self.write("p.json", json.dumps([{"id": "r1", "transcription": "Jan Kowalski", "score": 0.9}]))
        code, report = self.report(page, "--term", "Kowalski")
        self.assertEqual(code, 1)
        message = report["pages_failed"][0]
        for part in ("JSON row 1", "'id'", "'transcription'", "'score'", "--json-field transcription"):
            self.assertIn(part, message)
        self.assertEqual(self.report(page, "--term", "Kowalski", "--json-field", "transcription")[0], 0)

    def test_json_field_advice_works_for_mixed_rows(self):
        """Q698"""
        page = self.write("p.json", json.dumps([{"text": "Jan"}, {"transcription": "Kowalski"}]))
        message = self.report(page, "--term", "Kowalski")[1]["pages_failed"][0]
        self.assertIn("--json-field text --json-field transcription", message)
        for row in ({}, {"id": 5}):
            page = self.write("q.json", json.dumps([row]))
            message = self.report(page, "--term", "Kowalski")[1]["pages_failed"][0]
            self.assertIn("JSON row 1", message)
            self.assertNotIn("--json-field", message)

    def test_names_the_scan_image(self):
        """Q777"""
        page = self.write("0001_p001.xml", PAGE.format(' imageFilename="GDA_1872_f016v.jpg"', "Kowalski"))
        self.assertEqual(self.report(page, "--term", "Kowalski")[1]["matches"][0]["image_file"], "GDA_1872_f016v.jpg")
        self.assertIn("GDA_1872_f016v.jpg", self.run_main(page, "--term", "Kowalski")[1])

    def test_no_image_field_without_a_name(self):
        """Q777"""
        self.write("a.xml", PAGE.format("", "Kowalski"))
        self.write("b.txt", "Kowalski")
        self.write("c.json", '["Kowalski"]')
        self.write("d.xml", '<alto><Page imageFilename="x.jpg"><TextLine><String CONTENT="Kowalski"/></TextLine></Page></alto>')
        self.write("e.xml", PAGE.format(' imageFilename=" "', "Kowalski"))
        matches = self.report(self.root, "--term", "Kowalski")[1]["matches"]
        self.assertEqual([set(m) for m in matches], [{"page", "source_file", "terms"}] * 5)
        self.assertNotIn("image:", self.run_main(self.root, "--term", "Kowalski")[1])


if __name__ == "__main__":
    unittest.main()
