"""Check that a long read goes on to its agreed end, and that the log and guides support it. All cases are fictional."""
import io
import json
import re
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from evals import compare
from scripts import scan_log

ROOT = Path(__file__).resolve().parents[1]
CONTINUITY = "search-validation-and-continuity.md"


def section(name, heading):
    text = (ROOT / "references" / name).read_text(encoding="utf-8").split(f"{heading}\n", 1)[1]
    return re.split(r"^#{2,3} ", re.sub(r"```.*?```", lambda m: m[0].replace("#", "~"), text, flags=re.S), maxsplit=1, flags=re.M)[0]


class Log(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.log = self.root / "scan-log.jsonl"

    def run_log(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = scan_log.main(["--case-dir", str(self.root), *map(str, args)])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def save(self, image, next, *extra, status="read", unit="Book A", note="No match."):
        code, out, err = self.run_log("--unit", unit, "--image", image, "--status", status, "--note", note, "--next", next, *extra)
        self.assertEqual(code, 0, err)
        return out, err

    def resume(self, *extra, unit="Book A"):
        code, out, err = self.run_log("--unit", unit, "--resume", *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def units(self):
        code, out, err = self.run_log("--list-units")
        self.assertEqual(code, 0, err)
        return json.loads(out)["units"], err

    def fill(self, first, last, unit="Book A"):
        for image in range(first, last + 1):
            self.save(image, image + 1, unit=unit)


class TestStopPoint(Log):
    def test_images_left(self):
        """Q1656"""
        self.assertEqual(self.save(40, 41, "--stop-after", 4, "--then", "Read the 1821 index."), ("3 images left before the stop point. Next: 41\n", ""))
        self.save(41, 42)
        self.assertEqual(self.resume()["stop_point_left"], 2)
        self.assertEqual(self.resume("--range", 40, 50, "--summary")["stop_point_left"], 2)
        self.assertEqual(self.save(42, 43)[0], "1 image left before the stop point. Next: 43\n")
        out, err = self.save(43, 44)
        self.assertEqual(out, "")
        self.assertIn("Stop point reached: 4 images logged, limit 4. Do this now: Read the 1821 index.\n", err)
        self.assertNotIn("stop_point_left", self.resume())

    def test_no_stop_point_stays_quiet(self):
        """Q1656"""
        self.save(40, 41)
        self.assertEqual(self.save(41, 42), ("", ""))
        self.assertEqual(set(self.resume()), {"last", "pending"})

    def test_finished_step_is_not_repeated(self):
        """Q1657"""
        self.save(1, 2, "--stop-after", 2, "--then", "Send the request.")
        self.assertIn("approve this step now: Send the request.", self.save(2, 3)[1])
        self.assertEqual(self.units()[0][0]["stop_point"], {"after": 2, "logged": 2, "reached": True, "then": "see --resume"})
        self.assertEqual(self.resume()["stop_point"]["then"], "Send the request.")
        err = self.save(2, "Wait for the reply", "--then", "Done")[1]
        self.assertIn("This step is done: Send the request.", err)
        self.assertNotIn(" now", err)
        self.assertNotIn("Send the request.", self.save(3, 4)[1])
        self.assertTrue(self.resume()["stop_point"]["done"])
        self.assertTrue(self.units()[0][0]["stop_point"]["done"])
        self.save(4, 5, "--stop-after", 5, "--then", "Read the civil copy.")
        self.assertNotIn("done", self.resume()["stop_point"])
        self.assertNotIn("done", self.units()[0][0]["stop_point"])
        self.assertIn("Do this now: Read the civil copy.", self.save(5, 6)[1])

    def test_done_needs_a_stop_point(self):
        """Q1657"""
        self.save(1, 2)
        before = self.log.read_bytes()
        code, out, err = self.run_log("--unit", "Book A", "--image", 2, "--status", "read", "--note", "x", "--next", 3, "--then", "done")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("Not saved. This unit has no stop point", err)
        self.assertEqual(self.log.read_bytes(), before)
        self.assertEqual(self.run_log("--unit", "Book A", "--image", 2, "--status", "read", "--note", "x", "--next", 3, "--then", "Write.")[0], 2)

    def test_step_that_needs_approval_is_no_order(self):
        """Q1658"""
        for step in ("Send the archive request.", "Email the parish", "please pay the fee", "Upload the scan"):
            err = self.save(1, 2, "--stop-after", 1, "--then", step)[1]
            self.assertIn(f"ask the user to approve this step now: {step}\n", err)
            self.assertNotIn("do this now", err.lower())
        for step in ("Wyślij list do archiwum", "Написать в архив"):  # Q2159
            self.assertIn(f"ask the user to approve this step now: {step}\n", self.save(1, 2, "--stop-after", 1, "--then", step)[1])
        for step in ("Read the 1821 index", "Sender list: read it", "Postal books: read 1821", "Draft the request"):
            self.save(1, 2, "--stop-after", 1, "--then", step)
            err = self.save(1, 2)[1]
            self.assertIn(f"Do this now: {step}\n", err)
            self.assertEqual("Get the user's approval before you send, pay or upload." in err, step != "Read the 1821 index")  # Q2158


class TestResume(Log):
    def test_next_unlogged_after_a_second_look(self):
        """Q1659"""
        self.fill(10, 20)
        self.assertNotIn("next_unlogged", self.resume())
        self.save(12, 13)
        self.assertEqual(self.resume()["next_unlogged"], "21")
        self.save(12, "folio 5")
        self.assertNotIn("next_unlogged", self.resume())

    def test_next_unlogged_keeps_padding_and_reads_groups(self):
        """Q1659"""
        self.save("001-012", "013")
        self.save("013", "014")
        self.save("003", "004")
        self.assertEqual(self.resume()["next_unlogged"], "014")

    def test_return_to_an_open_page_or_backward_read_stays_quiet(self):
        """Q1659"""
        self.save(10, 11)
        self.save(11, 12, status="partial")
        self.save(12, 13)
        self.save(10, 11)
        self.assertNotIn("next_unlogged", self.resume())
        for image in range(30, 20, -1):
            self.save(image, image - 1, unit="Book B")
        self.save(28, 27, unit="Book B")
        self.assertNotIn("next_unlogged", self.resume(unit="Book B"))

    def test_newest_unit_first_with_its_next_step(self):
        """Q1661"""
        self.save(1, 2, unit="Alfa", note="Private one")
        self.save(7, "031", unit="Zeta", status="blocked", note="Private two")
        units, err = self.units()
        self.assertEqual([unit["unit"] for unit in units], ["Alfa", "Zeta"])
        self.assertEqual(err, "Newest entries first:\n'Zeta', image 7. Next: 031\n'Alfa', image 1. Next: 2\n")
        self.save(2, 3, unit="Alfa")
        units, err = self.units()
        self.assertTrue(err.startswith("Newest entries first:\n'Alfa', image 2. Next: 3\n'Zeta'"), err)
        self.assertNotIn("Private", json.dumps(units) + err)

    def test_one_unit_list_stays_as_it_was(self):
        """Q1661"""
        self.save(1, 2)
        units, err = self.units()
        self.assertEqual((set(units[0]), err), ({"unit", "read", "pending", "last_entry"}, ""))


class TestReview(Log):
    """Faults that a second model proved."""

    def write(self, *rows, unit="Book A"):
        with self.log.open("a", encoding="utf-8") as log:
            for image, next, *more in rows:
                extra = more[0] if more else {}
                log.write(json.dumps({"timestamp": "2026-05-02T10:00:00+00:00", "unit": unit, "image": image, "status": "read", "note": "n", "next": next, **extra}) + "\n")

    def order(self):
        return re.findall(r"^'(.*?)'", self.units()[1], re.M)

    def test_unit_list_hides_a_next_step_in_words(self):
        self.write(("1", "2"), unit="Other")
        for text in ("Ask Mira Example about her adoption", "Mira 14v", "0612345678", "14v, ask Mira"):
            self.write(("1", text))
            err = self.units()[1]
            self.assertIn("Next: next step in words, see --resume", err)
            self.assertNotIn(text, err)
        self.write(("mira-example.jpg", "2"))
        self.assertNotIn("mira", self.units()[1])
        for label in ("031", "14v", "f. 14", "л. 14 об.", "013-024", "14 recto"):
            self.write(("1", label))
            self.assertIn(f"Next: {label}\n", self.units()[1])

    def test_unit_list_respects_a_reached_stop_point(self):
        self.write(("1", "2"), unit="Other")
        self.write(("1", "2", {"stop_after": 2, "then": "Draft the request"}))
        self.assertIn("'Book A', image 1. Next: 2\n", self.units()[1])
        self.write(("2", "3"))
        self.assertIn("'Book A', image 2. Next: stop point reached, see --resume\n", self.units()[1])
        self.write(("2", "3", {"then": "done"}))
        self.assertIn("'Book A', image 2. Next: step of the stop point is done, see --resume\n", self.units()[1])

    def test_saved_action_after_the_last_page_stays_visible(self):
        self.write(("1", "2"), ("2", "3"), ("3", "Draft the archive request"), ("1", "2"))
        found = self.resume()
        self.assertNotIn("next_unlogged", found)
        self.assertEqual(found["next_step"], "Draft the archive request")
        self.write(("3", "4"), ("1", "2"))
        found = self.resume()
        self.assertEqual(found["next_unlogged"], "4")
        self.assertNotIn("next_step", found)

    def test_backward_read_with_groups_gets_no_forward_hint(self):
        self.write(("010-012", "009"), ("007-009", "006"), ("010-012", "009"))
        self.assertEqual(set(self.resume()), {"last", "pending"})
        self.write(("008", "009"))
        self.assertNotIn("next_unlogged", self.resume())
        self.write(("001-012", "013"), ("013-024", "025"), ("001-012", "013-024"), unit="Forward")
        self.assertEqual(self.resume(unit="Forward")["next_unlogged"], "025")

    def test_newest_first_compares_instants(self):
        self.write(("1", "2", {"timestamp": "2026-05-02T10:00:00+02:00"}))
        self.write(("1", "2", {"timestamp": "2026-05-02T09:30:00+00:00"}), unit="Book B")
        self.write(("1", "2", {"timestamp": "yesterday"}), unit="Book C")
        self.write(("1", "2", {"timestamp": "0001-01-01T00:00:00+14:00"}), unit="Book D")
        self.assertEqual(self.order()[:2], ["Book B", "Book A"])
        self.assertEqual(set(self.order()[2:]), {"Book C", "Book D"})

    def test_sorting_needs_no_approval(self):
        for step in ("Order the local scans by image number", "order all pages by date.", "Contact sheet of images 61 to 90"):
            self.assertIn(f"do this now: {step}\n", self.save(1, 2, "--stop-after", 1, "--then", step)[1])
        for step in ("Order a copy of act 9", "Order the scans", "Order the scans by mail", "Order the copies by date",
                     "Order the scans by image number and send them", "Order the scans by image number from the archive", "Contact the archive"):
            self.assertIn(f"approve this step now: {step}\n", self.save(1, 2, "--stop-after", 1, "--then", step)[1])

    def test_save_line_hides_a_next_step_in_words(self):
        self.save(1, 2, "--stop-after", 9, "--then", "Write.")
        self.assertEqual(self.save(2, "Ask Nora Example for her address")[0], "7 images left before the stop point. Next: next step in words, see --resume\n")
        self.assertEqual(self.save(3, "014v")[0], "6 images left before the stop point. Next: 014v\n")

    def test_next_unlogged_keeps_the_saved_number(self):
        self.write(("1", "2"), ("2", "020"), ("1", "2"))
        self.assertEqual(self.resume()["next_unlogged"], "020")
        self.write(("020", "021"), ("021", "022"), ("1", "2"))
        self.assertEqual(self.resume()["next_unlogged"], "022")
        self.write(*((str(n), str(n + 2)) for n in range(1, 20001, 2)), ("1", "3"), unit="Every other page")
        start = time.process_time()
        self.assertEqual(self.resume(unit="Every other page")["next_unlogged"], "20001")
        self.assertLess(time.process_time() - start, 10)

    def test_word_with_a_hyphen_needs_no_approval(self):
        for step in ("Post-process the local scans", "Order-check the pages"):
            self.assertIn(f"do this now: {step}\n", self.save(1, 2, "--stop-after", 1, "--then", step)[1])
        for step in ("post the letter", "E-mail the archive", "Post"):
            self.assertIn(f"approve this step now: {step}\n", self.save(1, 2, "--stop-after", 1, "--then", step)[1])

    def test_label_with_a_slash_gets_no_range_that_just_ran(self):
        self.write(("1", "2"), ("2", "3/4"), ("3/4", "5"))
        err = self.run_log("--unit", "Book A", "--resume", "--range", 1, 4)[2]
        self.assertEqual(err, "1 logged image falls outside --range. --range counts plain image numbers only, so it leaves out 3/4. Check by hand.\n")
        self.write(("3-12", "5"))
        self.assertNotIn("Use --range", self.run_log("--unit", "Book A", "--resume", "--range", 1, 4)[2])


class TestFolios(Log):
    def test_skipped_page_and_backward_year(self):
        """Q1158"""
        self.save("12v", "13r", "--year", 1761)
        self.save("13r", "13v")
        err = self.save("14r", "14v", "--year", 1760)[1]
        self.assertIn("No entry yet for page 13v. The last entry named 13v as the next page.", err)
        self.assertIn("Years run backward: image 14r is dated 1760, but image 12v is dated 1761.", err)
        self.assertIn("No entry yet for pages 14v to 16r.", self.save("f. 16 V", "17r")[1])

    def test_ordinary_folio_work_stays_quiet(self):
        """Q1158"""
        for number, (first, *later) in enumerate((
                [("13r", "13v"), ("13v", "14r"), ("14r", "14v"), ("13r", "13v"), ("14v", "15r")],
                [("f. 13 recto", "f. 13 verso"), ("f. 13 verso", "f. 14 recto"), ("f. 14 recto", "f. 14 verso")],
                [("л. 13", "л. 13 об."), ("л. 13 об.", "л. 14"), ("л. 14", "л. 14 об.")], [("k. 13", "k. 14"), ("k. 14", "k. 15"), ("k. 16", "k. 17")],
                [("Bl. 14v", "Bl. 14r"), ("Bl. 13v", "Bl. 13r")], [("13r", "index at the end"), ("20r", "20v")], [("13r", "13v"), ("15r", "13v")],
                [("13a", "13b"), ("15a", "15b")], [("act 5", "act 6"), ("act 9", "act 10")], [("13r", "13v"), ("cover", "15r"), ("15r", "15v")])):
            self.save(*first, unit=f"Book {number}")
            for step in later:
                with self.subTest(step=step):
                    self.assertEqual(self.save(*step, unit=f"Book {number}")[1], "")
        self.save("13r", "13v", "--year", 1761, unit="Years")
        for image, next, year in (("13v", "14r", 1761), ("14r", "14v", 1762), ("13r", "13v", 1760)):
            self.assertNotIn("Years run", self.save(image, next, "--year", year, unit="Years")[1])
        self.save("30r", "14v", "--year", 1790, unit="Years", status="triaged")
        self.save("14v", "15r", "--year", "unknown", unit="Years")
        self.assertNotIn("No entry", self.save("40r", "15r", "--year", 1799, unit="Years", status="triaged")[1])


class TestRange(Log):
    def outside(self, *bounds):
        code, _, err = self.run_log("--unit", "Book A", "--resume", "--range", *bounds, "--summary")
        self.assertEqual(code, 0)
        return err

    def test_range_in_the_padding_of_the_log(self):
        """Q1163"""
        for image in (1, 2, 3, 4, 6):
            self.save(image, image + 1)
        self.assertEqual(self.outside("0001", "0007"), "5 logged images fall outside --range. The log writes these numbers without leading zeros. Use --range 1 7.\n")
        self.assertEqual(self.outside(1, 7), "")
        self.assertEqual(self.outside(20, 30), "5 logged images fall outside --range.\n")
        self.save("0005", "0006")
        self.assertIn("Check the label and zero padding of: 0005.", self.outside(1, 7))
        self.assertIn("Check the labels and zero padding of", self.outside("001", "007"))

    def test_padded_log(self):
        """Q1163"""
        self.save("098", "099")
        self.save("100", "101")
        self.assertIn("with 3 digits. Use --range 090 120.", self.outside(90, 120))
        self.assertIn("with 3 digits. Use --range 090 120.", self.outside("0090", "0120"))
        self.save("cover", "098")
        self.assertIn("leaves out cover.", self.outside("090", "120"))
        self.save("99", "100")
        self.assertIn("Check the labels and zero padding of: cover, 99.", self.outside("090", "120"))

    def test_folio_labels(self):
        """Q1163"""
        for image, next in (("12v", "13r"), ("13r", "13v")):
            self.save(image, next)
        err = self.outside(12, 20)
        self.assertIn("--range counts plain image numbers only, so it leaves out 12v, 13r.", err)
        self.assertNotIn("padding", err)


class TestNotes(Log):
    def test_second_reading_counts_once(self):
        """Issue 31"""
        self.save(11, 12, "--stop-after", 5, "--then", "Write.", note="First reading: Nowak")
        self.save(11, 12, note="Second reading, blind: Nowik")
        self.assertEqual(self.resume()["stop_point"]["logged"], 1)
        out = self.run_log("--unit", "Book A", "--resume", "--list-notes")[1]
        self.assertEqual(out, "11 | read | First reading: Nowak\n11 | read | Second reading, blind: Nowik\n")

    def row(self, image, when, note, unit="Book A"):
        with self.log.open("a", encoding="utf-8") as log:
            log.write(json.dumps(dict(timestamp=when, unit=unit, image=image, status="read", note=note, next="x")) + "\n")

    def test_list_notes(self):
        """Q1662"""
        self.row("031", "2026-05-02T10:00:00+00:00", "Act 42,\nJan \x1b[31mNowak")
        self.row("1", "2026-05-03T10:00:00+00:00", "Other book", unit="Book B")
        self.row("032", "2026-05-06T10:00:00+00:00", "Żadnego wpisu")
        code, out, err = self.run_log("--unit", "Book A", "--resume", "--list-notes")
        self.assertEqual((code, out), (0, "031 | read | Act 42, Jan [31mNowak\n032 | read | Żadnego wpisu\n"))
        self.assertIn("private", err)
        for since in ("2026-05-04", "2026-05-06T10:00:00+00:00", "2026-05-06T10:00:00Z"):
            self.assertEqual(self.run_log("--unit", "Book A", "--resume", "--list-notes", "--since", since)[1], "032 | read | Żadnego wpisu\n")
        self.assertEqual(self.run_log("--unit", "Book A", "--resume", "--list-notes", "--since", "2026-06-01")[:2], (0, "No entries since then.\n"))
        self.row("033", "yesterday", "No clear time")
        self.assertIn("033", self.run_log("--unit", "Book A", "--resume", "--list-notes", "--since", "2026-06-01")[1])
        self.assertNotIn("Act 42", self.run_log("--unit", "Book A", "--resume")[1] + self.run_log("--list-units")[1])

    def test_wrong_use(self):
        """Q1662"""
        self.save(1, 2)
        for args in (("--list-notes",), ("--resume", "--since", "2026-05-02"), ("--resume", "--list-notes", "--since", "May"),
                     ("--resume", "--list-notes", "--range", 1, 2)):
            self.assertEqual(self.run_log("--unit", "Book A", *args)[0], 2, args)
        self.assertEqual(self.run_log("--list-units", "--list-notes")[0], 2)
        code, out, err = self.run_log("--unit", "Book AA", "--resume", "--list-notes")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("The closest logged label is 'Book A'", err)

    def test_large_log(self):
        with self.log.open("w", encoding="utf-8") as log:
            for image in range(1, 20001):
                log.write(json.dumps(dict(timestamp="2026-05-02T10:00:00+00:00", unit="Book A", image=str(image), status="read",
                                          note="n", next=str(image + 1))) + "\n")
        self.save(2, 3)
        start = time.process_time()
        self.assertEqual(self.resume()["next_unlogged"], "20001")
        self.assertLess(time.process_time() - start, 10)


class TestGuides(unittest.TestCase):
    def assert_has(self, text, *parts):
        for part in parts:
            self.assertIn(part, text)

    def test_read_on_to_the_agreed_end(self):
        """Q1653, Q1654, Q1655, Q1658, Q1663"""
        text = section(CONTINUITY, "### Set a stop point and find a year")
        scans = next(line for line in (ROOT / "SKILL.md").read_text(encoding="utf-8").splitlines() if line.startswith("- **Scans:**"))
        self.assert_has(scans, "a login or CAPTCHA", "a cost", "a real fork", "a failed save",
                        "Put a wanted upload, message or relationship change into `online-changes.md` as `planned`", "ask once at the stop point")
        self.assert_has(text, "without a question", "(../SKILL.md)", "If the user named an end", "choose the limit from the odds", "End early if",
                        '--then "Draft the archive request', "ask the user to send it", "--then done")
        self.assert_has(section(CONTINUITY, "### Resuming cleanly after a break"), "End it without a question", "in the same turn", "can end the turn")
        self.assertNotIn('--then "Send', text)
        self.assertIn("**ask the user immediately**", (ROOT / "SKILL.md").read_text(encoding="utf-8"))

    def test_second_reading_and_value_of_a_pass(self):
        """Issue 31"""
        self.assert_has(section(CONTINUITY, "### Multi-agent / parallel research hygiene"), "without sight of the first reading",
                        "count the image once", "Neither is a second source")
        self.assert_has(section(CONTINUITY, "### Resuming cleanly after a break"), "a direct ancestor or a side line")

    def test_eval_counts_questions(self):
        """Q1653"""
        cases = {case.key.split("/")[-1]: case for case in compare.load_scenarios(ROOT / "evals", ["30"])}
        self.assertGreaterEqual(len(cases), 4)
        self.assertTrue(any("Asks" in check for check in cases["an-agreed-end"].must_not))
        self.assertTrue(any("log in" in check for check in cases["a-login-before-the-agreed-end"].must))

    def test_archive_visit(self):
        """Q1664, Q1665, Q1666"""
        self.assert_has(section("vault-templates.md", "### `archive-visit.md` (Printable List for an Archive Visit)"),
                        "Call number", "Folio or act", "Person, question", "Result", "☐", "viewer image number", "living people", "--range", "search-log.csv")
        self.assert_has(section("archive-requests-interviews-photos.md", "### Before a visit"),
                        "Opening days", "Reader card", "Advance order", "Original or film", "Own photos", "Fees", "Closed years", "ask the archive")
        self.assert_has(section(CONTINUITY, "### Bring back the results of an archive visit"), "read by the user, no match", "stays unread", "who read it")


if __name__ == "__main__":
    unittest.main()
