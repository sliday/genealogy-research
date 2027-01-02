"""Check what the scan log says at and after a stop point. All cases are fictional."""
import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import scan_log

APPROVAL = "Get the user's approval before you send, pay or upload."


class Log(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def run_log(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = scan_log.main(["--case-dir", str(self.root), *map(str, args)])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def save(self, image, next, *extra, unit="Vale, births 1880", note="none"):
        args = ["--unit", unit, "--image", image, "--status", "read", "--note", note, *(["--next", next] if next else []), *extra]
        code, out, err = self.run_log(*args)
        self.assertEqual(code, 0, err)
        return out, err

    def resume(self, *extra, unit="Vale, births 1880"):
        code, out, err = self.run_log("--unit", unit, "--resume", *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out), err


class TestUnitList(Log):
    def test_list_keeps_the_words_of_the_step_out(self):
        """Q1954"""
        step = "Ask cousin Anna Roe, +48 600 000 000, for the photo"
        for image, next in ((1, 2), (1, "end of book")):
            unit = f"Book {next}"
            self.save(image, next, "--stop-after", 1 if next == 2 else 9, "--then", step, unit=unit)
            code, out, err = self.run_log("--list-units")
            self.assertEqual(code, 0)
            point = next_point = {u["unit"]: u for u in json.loads(out)["units"]}[unit]["stop_point"]
            self.assertEqual(point["then"], "see --resume")
            self.assertTrue(next_point.get("reached") or next_point.get("ended"))
            for word in ("Anna", "Roe", "600", "photo"):
                self.assertNotIn(word, out + err)
            self.assertEqual(self.resume(unit=unit)[0]["stop_point"]["then"], step)
            self.save(image, next, "--then", "done", unit=unit)
            out = self.run_log("--list-units")[1]
            self.assertNotIn("Anna", out)
            self.assertTrue({u["unit"]: u for u in json.loads(out)["units"]}[unit]["stop_point"]["done"])

    def test_open_limit_names_no_step(self):
        """Q1954"""
        self.save(1, 2, "--stop-after", 5, "--then", "Report")
        self.assertEqual(json.loads(self.run_log("--list-units")[1])["units"][0]["stop_point"], {"after": 5, "logged": 1, "reached": False})


class TestResumeApproval(Log):
    def test_resume_at_the_stop_point(self):
        """Q1953"""
        self.save(1, 2, "--stop-after", 1, "--then", "Upload the baptism image to Ancestry")
        found, err = self.resume()
        self.assertEqual(err, "Stop point reached after 1 image. Ask the user to approve this step now: Upload the baptism image to Ancestry\n")
        self.assertEqual(found["stop_point"]["then"], "Upload the baptism image to Ancestry")
        self.assertEqual(self.resume("--range", 1, 9, "--summary")[1], err)
        self.save(1, 2, "--then", "done")
        self.assertEqual(self.resume()[1], "")

    def test_steps_that_the_rule_does_not_know(self):
        """Q1953"""
        for step in ("Finish the notes, then upload the image", "Read image 9 and send it to Eva", "Read image 9\nUpload it"):  # Q2159: a later act asks too
            self.save(1, 2, "--stop-after", 1, "--then", step)
            self.assertEqual(self.resume()[1], f"Stop point reached after 1 image. Ask the user to approve this step now: {step}\n")
        for step in ("Finish the notes", "Show everyone the page"):
            self.save(1, "end of book", "--stop-after", 9, "--then", step)
            self.assertEqual(self.resume()[1], f"The book ended after 1 image. Do this now: {step}\n{APPROVAL}\n")
            self.save(1, 2, "--stop-after", 1, "--then", step)
            self.assertEqual(self.resume()[1], f"Stop point reached after 1 image. Do this now: {step}\n{APPROVAL}\n")

    def test_local_reading_asks_nothing(self):
        """Q1953"""
        for step in ("9", "f. 14v", "013-024", "Read image 9", "Go on with images 9 to 12.", "Continue at page 14v", "read the next page", "Write to the log",
                     "Read the marriages 1880-1885", "Read the births and deaths of 1880.", "Check the burials"):
            self.assertNotIn(APPROVAL, self.save(1, 2, "--stop-after", 1, "--then", step)[1], step)
            self.assertEqual(self.resume()[1], f"Stop point reached after 1 image. Do this now: {step}\n")
            self.assertNotIn(APPROVAL, self.resume()[1])

    def test_save_and_resume_give_the_same_advice(self):
        """Q1953: reading is local, but a step with a further act keeps the word about approval, on each of the three ways."""
        for step, advice in (("Read the marriages 1880-1885", False), ("Read image 9", False), ("Draft the request", True), ("Read the marriages 1880, then mail them to Eva", True),
                             ("Read the marriages with Anna Roe", True), ("Check the births on Ancestry", True), ("Przeczytaj śluby i wyślij je", True), ("Прочитать браки и написать тёте", True)):
            (self.root / "scan-log.jsonl").unlink(missing_ok=True)
            texts = [self.save(1, "end of book", "--stop-after", 9, "--then", step)[1], self.resume()[1], self.save(1, 2, "--stop-after", 1, "--then", step)[1], self.resume()[1]]
            self.assertEqual(["approv" in text for text in texts], [advice] * 4, step)

    def test_steps_on_a_tree_site_ask(self):
        """Q1953: a step that names an online tree asks in each place, unless its verb only reads."""
        for step in ("Create a profile for Jan Roe on WikiTree", "Sync the GEDCOM with MyHeritage", "Invite Anna", "please invite Ewa Roe to the tree", "Renew the subscription to Findmypast", "Dodaj metrykę do MyHeritage", "Załóż profil na Geni",
                     "Добавить запись на FamilySearch", "Foto bei Ancestry hochladen", "Log in to Ancestry"):
            (self.root / "scan-log.jsonl").unlink(missing_ok=True)
            self.assertIn(f"ask the user to approve the agreed step: {step}\n", self.save(1, "end of book", "--stop-after", 9, "--then", step)[1])
            self.assertIn(f"Ask the user to approve this step now: {step}\n", self.resume()[1])
            self.assertIn(f"approve this step now: {step}\n", self.save(1, 2, "--stop-after", 1, "--then", step)[1])
            self.assertIn(f"Ask the user to approve this step now: {step}\n", self.resume()[1])
            self.save(1, 2, unit="Mill")
            _, out, err = self.run_log("--list-units")
            self.assertIn("Next: stop point reached, its step needs approval, see --resume\n", err)
            self.assertNotIn(step, out + err)
        self.save(1, 2, "--then", "done")
        self.assertNotIn("approval", "".join(self.run_log("--list-units")[1:]))

    def test_later_part_of_a_step_on_a_tree_site_asks(self):
        """Q1953: 'open' comes first, but the step ends with a change in the online tree."""
        for step in ("Open image 9 in Ancestry and attach it", "Open Ancestry and upload image 9", "Open Ancestry and upload the file", "Open Ancestry and attach the scan file to Rosa Mill", "Find Rosa Mill on FamilySearch and add her parents",
                     "Check the tree on MyHeritage, then merge the two Rosas", "Look up Jan Roe on WikiTree and correct his birth date", "Search Ancestry. Then add a note to Rosa Mill"):
            self.assertTrue(scan_log.needs_approval(step), step)
        for step in ("Read the baptisms on FamilySearch and log them", "Compare image 9 with the record on Ancestry and note the date", "Search FamilySearch and save the image", "Read film 9 on FamilySearch and link it to the case",
                     "Search Ancestry and attach the record in the log", "Search Ancestry, then update the scan log", "Look at Geni and add the dates to the person register", "Read the FamilySearch film and create a list", "Open the 1821 book and add the act to the log"):
            self.assertFalse(scan_log.needs_approval(step), step)
        start = time.process_time()
        for text in ("Open Ancestry " + "and add " * 20000, "Open " + "ancestry and add it " * 20000, "Open Ancestry" + ", then " * 20000):
            scan_log.needs_approval(text)
        self.assertLess(time.process_time() - start, 3)

    def test_plain_steps_on_a_tree_site_do_not_ask(self):
        """Q1953"""
        for step in ("Search Ancestry for Eva Roe", "Read the FamilySearch film", "Look at the tree on Geni", "Open the FamilySearch film 9", "Check Ancestry", "Find Roe on WikiTree", "Compare the tree with MyHeritage", "View the tree on Geni",
                     "Browse the FamilySearch images", "please go on with the FamilySearch film", "FamilySearch film 9, image 4", "Film 9 on FamilySearch", "Szukaj Roe na Ancestry", "Sprawdź indeks FamilySearch", "Искать на FamilySearch", "Перевірити FamilySearch",
                     "Suche bei Ancestry", "Ask the user about the Ancestry tree", "Write to the log that Ancestry has no image", "Draft the WikiTree profile", "Download the image from FamilySearch", "Invite list: check it", "Draft the letter", "9"):
            self.assertFalse(scan_log.needs_approval(step), step)
        start = time.process_time()
        for text in ("invite " * 20000, "create " + "my " * 50000, "create find a " * 20000, " " * 100000, "\t" * 100000 + "x"):
            scan_log.needs_approval(text)
        self.assertLess(time.process_time() - start, 3)

    def test_the_wish_of_the_user_is_a_reason_to_go_on(self):
        """Q1969"""
        err = self.save(1, 2, "--stop-after", 1, "--then", "Report")[1]
        self.assertIn("Set a new --stop-after only if a finding gives a reason to go on or the user asks for it.", err)

    def test_open_limit_stays_quiet(self):
        """Q1953"""
        self.save(1, 2, "--stop-after", 5, "--then", "Upload the baptism image to Ancestry")
        self.assertEqual(self.resume()[1], "")
        self.save(1, "end of book")
        self.save(1, "end of book", "--then", "done")
        self.assertEqual(self.resume()[1], "The book ended after 1 image, and the agreed step is done.\n")


class TestLabelYears(Log):
    def year(self, unit, year):
        return self.save(5, 6, "--year", year, unit=unit, note="no Roe")[1]

    def test_years_of_the_question_are_no_years_of_the_book(self):
        """Q1959"""
        for unit, year in (("Mill marriages, search Jan Roe born 1874", 1850), ("Mill marriages, search Jan Roe born 1874, search Ann Poe", 1850),
                           ("Mill, śluby, szukam Jan Roe ur. 1874", 1850), ("Mill (search Roe 1874)", 1850), ("Mill, births 1870-1875, search Roe", 1872)):
            self.assertNotIn("the unit label names", self.year(unit, year), unit)

    def test_years_of_the_book_still_count(self):
        """Q1959"""
        for unit, year in (("Mill, births 1870-1875, search Roe", 1890), ("Mill marriages 1840-1850, search Jan Roe born 1874", 1860),
                           ("Mill, births 1870-1875", 1890), ("Family Search film, births 1870-1875", 1890), ("Family Search, births 1870-1875, search Roe", 1890),
                           ("FamilySearch, births 1870-1875", 1890), ("Ancestry, MILL 1870ER", 1890)):
            self.assertIn(f"Image 5 is dated {year}, but the unit label names 18", self.year(unit, year), unit)

    def test_long_label_is_fast(self):
        """Q1959"""
        start = time.process_time()
        for text in ("family search " * 20000, ", search" * 20000, " " * 100000, "a" * 100000):
            scan_log.label_note([], {"unit": text, "image": "1", "year": 1850})
        self.assertLess(time.process_time() - start, 3)


class TestFinishedStep(Log):
    def reach(self, done_next=4):
        self.save(1, 2, "--stop-after", 3, "--then", "Draft the letter.")
        self.save(2, 3)
        self.save(3, 4)
        return self.save(3, done_next, "--then", "done")

    def test_later_saves_say_nothing_more(self):
        """Q1955"""
        for done_next in (4, "Wait for the reply"):
            (self.root / "scan-log.jsonl").unlink(missing_ok=True)
            self.assertEqual(self.reach(done_next)[1].count("This step is done: Draft the letter."), 1)
            self.assertEqual(self.save(4, None), ("Next image filled in: 5\n", ""))
            self.assertEqual(self.save(5, None), ("Next image filled in: 6\n", ""))
            self.assertEqual(self.save(6, 7), ("", ""))

    def test_step_that_waits_still_speaks(self):
        """Q1955"""
        self.save(1, 2, "--stop-after", 2, "--then", "Draft the letter.")
        self.assertIn("Do this now: Draft the letter.", self.save(2, 3)[1])
        code, _, err = self.run_log("--unit", "Vale, births 1880", "--image", 3, "--status", "read", "--note", "none")  # Q2058: a save past the stop point is kept.
        self.assertEqual(code, 0)
        self.assertIn("Do this now: Draft the letter.", err)

    def test_new_limit_after_the_finished_step(self):
        """Q1955"""
        self.reach()
        self.save(4, 5, "--stop-after", 6, "--then", "Read the civil copy.")
        self.assertEqual(self.save(5, None)[0], "1 image left before the stop point. Next: 6\n")
        self.assertIn("Do this now: Read the civil copy.", self.save(6, 7)[1])

    def test_finished_early(self):
        """Q1955"""
        self.save(1, 2, "--stop-after", 9, "--then", "Draft the letter.")
        self.save(2, 3, "--then", "done")
        self.assertEqual(self.save(3, None), ("Next image filled in: 4\n", ""))

    def test_early_mark_keeps_the_stop_point(self):
        """Q1955: a mark before the limit must not hide the limit. It speaks once."""
        self.save(1, 2, "--stop-after", 3, "--then", "Email the archive")
        self.save(2, 3, "--then", "done")
        out, err = self.save(3, None)
        self.assertEqual(out, "Next image filled in: 4\n")
        self.assertEqual(err, "Stop point reached: 3 images logged, limit 3. This step is done: Email the archive\n"
                              "Set a new --stop-after only if a finding gives a reason to go on or the user asks for it.\n")
        self.assertEqual(self.save(3, 4), ("", ""))
        self.assertEqual(self.save(4, None), ("Next image filled in: 5\n", ""))

    def test_early_mark_and_the_end_of_the_book(self):
        """Q1955"""
        self.save(1, 2, "--stop-after", 9, "--then", "Email the archive")
        self.save(2, 3, "--then", "done")
        self.assertEqual(self.save(3, "end of book"), ("The book ended after 3 images, and the agreed step is done.\n", ""))

    def test_early_mark_then_an_end_that_was_none(self):
        """Q1955: the limit speaks once, also if an end came between."""
        self.save(1, 2, "--stop-after", 4, "--then", "Email the archive")
        self.save(2, 3, "--then", "done")
        self.save(3, "end of book")
        self.assertIn("Stop point reached: 4 images logged, limit 4. This step is done: Email the archive\n", self.save(4, 5)[1])
        self.assertEqual(self.save(5, 6), ("", ""))

    def test_mark_at_the_limit_by_a_double_page(self):
        """Q1955"""
        self.save("001", "002", "--stop-after", 2, "--then", "Draft the letter.")
        self.assertIn("This step is done: Draft the letter.", self.save("002-003", "004-005", "--then", "done")[1])
        self.assertEqual(self.save("004-005", "006"), ("", ""))

    def test_end_and_jump_still_need_next(self):
        """Q1955"""
        for done_next, image in (("end of book", 4), (4, 40), ("Wait for the reply", 40)):
            (self.root / "scan-log.jsonl").unlink(missing_ok=True)
            self.reach(done_next)
            code, _, err = self.run_log("--unit", "Vale, births 1880", "--image", image, "--status", "read", "--note", "none")
            self.assertEqual(code, 2, (done_next, image))

    def test_open_images_at_the_end_are_named(self):
        """Q1955"""
        self.save(1, 2, "--stop-after", 1, "--then", "Draft the letter.")
        self.save(1, 2, "--then", "done")
        self.run_log("--unit", "Vale, births 1880", "--image", 2, "--status", "partial", "--note", "dark", "--next", 3)
        self.assertEqual(self.save(3, "end of book")[1], "Images still open in this unit: not fully read: 2 (partial)\n")


class TestEndOfPages(Log):
    def test_end_of_one_kind_of_record(self):
        """Q1958"""
        births, marriages = "Vale, births 1880", "Mill (śluby 1870-1875), search Lee 1874"
        for unit, step in ((births, "end of births"), (births, "End of births."), (births, "last page of the book"), (births, "last image of this film"), (births, "no more pages in the book"), (births, "end of book (rest blank)"),
                           (marriages, "koniec ślubów"), (marriages, "end of the marriages"), ("Vale Burials 1880", "End of burials."), ("Mill, urodzenia 1871", "koniec urodzeń"), ("Neudorf, Taufen 1850", "Ende der Taufen"),
                           ("Село, рождения 1880", "конец рождений"), ("Село, шлюби 1880", "кінець шлюбів"), ("Mill, mariages", "fin des mariages"), ("FamilySearch film 9, births 1871", "end of births")):
            (self.root / "scan-log.jsonl").unlink(missing_ok=True)
            self.run_log("--unit", unit, "--image", 1, "--status", "partial", "--note", "torn", "--next", 2, "--stop-after", 9, "--then", "Report")
            out, err = self.save(2, step, unit=unit)
            self.assertEqual(out, "", step)
            self.assertIn("take the agreed step: Report\n", err, step)
            self.assertIn("not fully read: 1 (partial)", err, step)
            self.assertTrue(self.resume(unit=unit)[0]["stop_point"]["ended"], step)

    def test_further_steps_stay(self):
        """Q1958"""
        for step in ("end of marriages, then deaths", "end of film, continue on film 2", "end of births, marriages from image 40", "end of births, deaths", "end of births 1871", "end of births, 1871",
                     "last page of act 9", "last page of the book again in better light", "no more pages in the folder, ask Ada", "koniec ślubów, dalej zgony", "koniec ślubów, zgony",
                     "Ende der Taufen, weiter mit Trauungen", "конец рождений, затем браки", "кінець шлюбів, далі померлі", "end of the birthday list", "end of births index page",
                     "end of births, index", "end of births (rest blank)", "koniec ślubów, skorowidz", "Ende der Taufen (Register folgt)"):
            for unit in ("Vale, births 1880", "Mill, śluby 1880", "Neudorf, Taufen 1850", ""):
                self.assertFalse(scan_log.names_end(step, unit), step)

    def test_other_records_in_the_book(self):
        """Q1958: the births end, but the book goes on, or the label leaves that open."""
        for unit in ("Mill, births and marriages 1870", "Mill, marriages and births 1870", "Mill, births, index", "Mill, index, births", "Mill, births & divorces", "Mill, divorces and births", "Mill, births 1870, vol. 2",
                     "Mill 1870", "Mill, marriages 1870", "Mill, births, baptisms", "Mill, births 1870, search Lee"):
            self.assertEqual(scan_log.names_end("end of births", unit), unit == "Mill, births 1870, search Lee", unit)
            self.assertTrue(scan_log.names_end("end of book", unit))
        self.save(8, 9, "--stop-after", 20, "--then", "Draft the letter", unit="Mill, births and marriages 1870")
        self.assertNotIn("ended", "".join(self.save(9, "end of births", unit="Mill, births and marriages 1870")))
        self.assertNotIn("ended", self.resume(unit="Mill, births and marriages 1870")[0]["stop_point"])

    def test_long_step_is_fast(self):
        """Q1958"""
        start = time.process_time()
        for text in ("end of births " * 20000, "last page of the " * 20000, "end of births, " + "a" * 100000, "end of births, " * 20000, "koniec " * 20000):
            scan_log.names_end(text, "Mill, births 1880")
            scan_log.names_end("end of births", text)
            scan_log.names_end("end of births", "births" + " " * 50000 + "1880, " * 10000 + "x")
        self.assertLess(time.process_time() - start, 3)


class TestDoneAlone(Log):
    def rows(self):
        return [json.loads(line) for line in (self.root / "scan-log.jsonl").read_text(encoding="utf-8").splitlines()]

    def done(self, *extra, unit="Vale, births 1880"):
        return self.run_log("--unit", unit, "--then", "done", *extra)

    def test_mark_copies_the_last_entry(self):
        """Q1957"""
        for status, next in (("read", "007"), ("partial", "marriages"), ("read", "end of book")):
            (self.root / "scan-log.jsonl").unlink(missing_ok=True)
            self.save("005", "006", "--stop-after", 2, "--then", "Draft the request.", note="No match.")
            self.run_log("--unit", "Vale, births 1880", "--image", "006", "--status", status, "--note", "Act 42, Jan Roe.", "--next", next)
            self.save("1", "2", unit="Other")
            before = self.run_log("--unit", "Vale, births 1880", "--resume", "--list-notes")[1]
            code, out, err = self.done()
            self.assertEqual((code, out), (0, ""), err)
            self.assertIn("This step is done: Draft the request.", err)
            row = {key: value for key, value in self.rows()[-1].items() if key != "timestamp"}
            self.assertEqual(row, {"unit": "Vale, births 1880", "image": "006", "status": status, "note": "Act 42, Jan Roe.", "next": next, "then": "done"})
            self.assertEqual(self.run_log("--unit", "Vale, births 1880", "--resume", "--list-notes")[1], before)
            self.assertTrue(self.resume()[0]["stop_point"]["done"])

    def test_old_note_is_not_new(self):
        """Q1957"""
        self.save(1, 2, "--stop-after", 1, "--then", "Report", note="Act 42.")
        row = self.rows()[0]
        (self.root / "scan-log.jsonl").write_text(json.dumps({**row, "timestamp": "2026-11-01T10:00:00+00:00"}) + "\n", encoding="utf-8")
        self.assertEqual(self.done()[0], 0)
        self.assertEqual(self.run_log("--unit", "Vale, births 1880", "--resume", "--list-notes", "--since", "2026-12-01")[1], "No entries since then.\n")

    def test_refusals_and_the_long_form(self):
        """Q1957"""
        self.assertEqual(self.done()[0], 1)
        self.assertFalse((self.root / "scan-log.jsonl").exists())
        self.save(1, 2)
        self.save(1, 2, "--stop-after", 1, "--then", "Report", unit="Mill")
        before = self.rows()
        for unit in ("Vale, births 1880", "Mil"):
            code, out, err = self.done(unit=unit)
            self.assertEqual((code, out), (1, ""))
            self.assertIn("Not saved. This unit has no stop point", err)
        for extra in (("--note", "Sent."), ("--image", 1), ("--image", 1, "--status", "read"), ("--year", 1870)):
            code, _, err = self.done(*extra, unit="Mill")
            self.assertEqual(code, 2, extra)
            self.assertIn("This save lacks --", err)
        self.assertEqual(self.rows(), before)
        self.assertIn("This step is done: Report", self.save(1, 2, "--then", "done", unit="Mill", note="Reported.")[1])


class TestLastEntryOfAnImage(Log):
    def find(self, image):
        code, out, err = self.run_log("--unit", "Vale, births 1880", "--resume", "--find-image", image)
        return (json.loads(out)["last"]["image"], json.loads(out)["entries"]) if code == 0 else err

    def test_group_that_covers_the_number(self):
        """Q1961: 12 finds the last entry for 012, alone or in a group."""
        self.save("012", "013")
        self.save("011-012", "013")
        for image in ("12", "012"):
            self.assertEqual(self.find(image), ("011-012", 2))
        self.save("012", "013")
        self.assertEqual(self.find("12"), ("012", 3))
        self.assertEqual(self.find("11"), ("011-012", 1))

    def test_other_labels_stay_apart(self):
        """Q1961"""
        self.save("011-012", "013")
        self.assertIn("No entry for image 13", self.find("13"))
        self.save("012", "013")
        self.save("0012", "013")
        self.assertIn("The log has it as 012, 0012.", self.find("12"))
        self.save("12", "13")
        self.assertEqual(self.find("12"), ("12", 2))
        self.assertEqual(self.find("0012"), ("0012", 2))
        self.assertEqual(self.find("012"), ("012", 2))

    def test_last_group_wins_over_an_older_label(self):
        """Q1961"""
        for first, last in (("12", "011-012"), ("012", "011-012"), ("012", "12-13"), ("011-012", "012-013"), ("011-012", "12")):
            (self.root / "scan-log.jsonl").unlink(missing_ok=True)
            self.save(first, "14")
            self.save(last, "14")
            self.assertEqual(self.find("12"), (last, 2))


class TestNextOfDoublePage(Log):
    def nexts(self, rows, image):
        rows = [{"image": one, "next": then, "status": (status or ["read"])[0]} for one, then, *status in rows]
        return scan_log.following_image(rows, image)

    def test_double_pages_go_on(self):
        """Q1956"""
        self.save("001", "002")
        self.save("002", "003")
        for image, next in (("003-004", "005-006"), ("005-006", "007-008"), ("007", "008"), ("008", "009")):
            self.assertEqual(self.save(image, None)[0], f"Next image filled in: {next}\n")
        for rows, image, next in (((("7-8", "9-10"),), "9-10", "11-12"), ((("97-98", "99-100"),), "99-100", "101-102"), ((("001-012", "013-024"),), "013-024", "025-036"),
                                  ((("003–004", "005"),), "005–006", "007–008"), ((("003-004", "005-006"),), "005", "006")):
            self.assertEqual(self.nexts(rows, image), next, image)

    def test_image_that_the_last_entry_named(self):
        """Q1956"""
        self.save(1, 2)
        self.run_log("--unit", "Vale, births 1880", "--image", 2, "--status", "blocked", "--note", "dark", "--next", 3)
        self.save(3, 4)
        self.save(2, 4)
        self.assertEqual(self.save(4, None)[0], "Next image filled in: 5\n")
        self.assertEqual(self.nexts((("9", "8"), ("8", "7", "blocked"), ("7", "6"), ("8", "6")), "6"), "5")

    def test_unsure_cases_still_ask(self):
        """Q1956"""
        for rows, image in (((), "003-004"), ((("003-004", "005-006"),), "009-010"), ((("003-004", "009-010"),), "009-010"), ((("1", "2"), ("2", "40")), "40"),
                            ((("003-004", "005-006"), ("007", "008"), ("004", "005-006")), "005-006"), ((("001-012", "013-024", "triaged"),), "013-024"),
                            ((("011-012", "009-010"),), "009-010"), ((("3", "4"),), "004-005"), ((("005-006", "007-008"),), "006-007"), ((("3", "4"),), "3-12"),
                            ((("003-004", "end of book"),), "005-006"), ((("1", "3"), ("5", "6"), ("2", "3")), "4")):
            self.assertIsNone(self.nexts(rows, image), (rows, image))
        self.save("003-004", "005-006")
        code, out, err = self.run_log("--unit", "Vale, births 1880", "--image", "007-008", "--status", "partial", "--note", "none")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("The lowest image still open is 005.", err)


if __name__ == "__main__":
    unittest.main()
