"""Check that a long case goes on after a break and that saved notes stay readable. All cases are fictional."""
import re
import time
import unittest

from tests.test_flow_round18 import CONTINUITY, ROOT, Log, section

VAULT = "vault-templates.md"
ONLINE = "online-tree-updates.md"


def flat(text):
    return " ".join(text.split())


class TestSave(Log):
    def test_step_when_the_book_ends_early(self):
        """Q1758"""
        self.save(1, 2, "--stop-after", 8, "--then", "Draft the request to the Vale archive")
        for next in ("7", "f. 7v", "001-012", "folio 5", "x", "read the index", "Weekend list", "otwórz okno", "Endingen, births"):
            self.assertEqual(self.save(2, next)[1].count("Draft the request"), 0, next)
        for next in ("end of book", "koniec księgi", "конец книги", "кінець книги", "Ende des Buches"):
            out, err = self.save(2, next)
            self.assertEqual(out, "6 images left before the stop point. Next: next step in words, see --resume\n")
            self.assertIn("If the search ends here, take the agreed step: Draft the request to the Vale archive\n", err)
            self.assertIn("approval before you send, pay or upload", err)

    def test_early_step_that_needs_approval_or_is_done(self):
        """Q1758"""
        self.save(1, 2, "--stop-after", 8, "--then", "Send the request")
        self.assertIn("If the search ends here, ask the user to approve the agreed step: Send the request\n", self.save(2, "end of book")[1])
        self.save(2, "end of book", "--then", "done")
        self.assertNotIn("Send the request", self.save(2, "end of book")[1])
        self.assertEqual(self.save(1, "end of book", unit="No limit, 1")[0], "")
        self.assertNotIn("agreed step", self.save(2, "end of book", unit="No limit, 1")[1])

    def test_read_page_that_names_itself_next(self):
        """Q1761"""
        for image, next in ((3, 3), ("003", "3"), ("14v", "f. 14V"), ("001-012", "001-012"), ("cover", "cover")):
            err = self.save(image, next, unit=f"Book {image}")[1]
            self.assertEqual(err.count("--next names the same image"), 1, err)

    def test_other_next_images_stay_quiet(self):
        """Q1761"""
        for status, image, next in (("partial", 4, 4), ("blocked", 4, 4), ("read", 3, 4), ("read", 4, 3), ("read", "14r", "14v"), ("read", 14, "f. 14"),
                                    ("read", 7, "see image 7 again"), ("read", 12, "end of book")):
            self.assertNotIn("same image", self.save(image, next, status=status, unit=f"Book {image} {next} {status}")[1])


    def test_words_that_name_no_end(self):
        """Fix list 1, 2"""
        self.save(1, 2, "--stop-after", 90, "--then", "Draft the request")
        for next in ("42, read to the end of the page", "43, finish act 12 that ends there", "image 44, complete the births 1872 list", "45, not finished: left margin",
                     "46 (Fine Mill entries)", "book not finished", "read to the end of the page", "Fine Mill entries", "fin de l'année 1871, image 48",
                     "complete the list", "księga nie skończona", "книга не конец", "Endingen", "ask Ada Fin"):
            self.assertNotIn("search ends here", self.save(2, next)[1], next)
        for next in ("end of book", "End of vol. 4", "stop: end of the register", "book finished", "book ends here", "no more pages", "last page", "letzte Seite", "final del libro",
                     "fin", "fin du registre", "fine del libro", "fim do livro", "Ende", "koniec", "ostatnia strona", "конец", "последняя страница", "остання сторінка"):
            self.assertIn("search ends here", self.save(2, next)[1], next)


class TestSameBook(Log):
    def test_new_question_names_the_earlier_read(self):
        """Q1762"""
        book = "Mill, baptisms 1860-1870"
        for old, new in ((book, book + ", search Lee"), (book, book + " (search Lee)"), (book + ", search Lee", book), (book, book.upper() + "; search Lee")):
            self.log.unlink(missing_ok=True)
            self.save(1, 2, unit="Vale, marriages")
            self.save(1, 2, unit=old)
            err = self.save(1, 2, unit=new)[1]
            self.assertIn(f"--unit '{old}' --resume --list-notes", err)
            self.assertIn("do not count as read for the new question", err)
            self.assertNotIn("log this image again", err)
            self.assertEqual(self.save(2, 3, unit=new)[1], "")

    def test_other_books_get_the_present_message(self):
        """Q1762"""
        for old in ("Mill, baptisms 1860-1870", "Mill", "Mill, baptisms", "Hill, vol. 1", "Hill, vol. 4"):
            self.save(1, 2, unit=old)
        for new in ("Mill, baptisms 1870-1880", "Vale, marriages", "Mill, marriages", "Mill, baptisms 1860", "Hill, vol. 12", "Hill, vol. 4, births 1872", "Mill, baptisms 1860-1870s"):
            err = self.save(1, 2, unit=new)[1]
            self.assertTrue(err.startswith("New unit label in this log"), err)
            self.assertNotIn("--list-notes", err)

    def new_label(self, *labels):
        self.log.unlink(missing_ok=True)
        for label in labels[:-1]:
            self.save(1, 2, unit=label)
        return self.save(1, 2, unit=labels[-1])[1]

    def test_another_volume_series_or_place_is_no_same_book(self):
        """Fix list 1, 1"""
        for old, new in (("Archive B, vol. 4", "Archive B, vol. 4 bis"), ("Mill parish, marriages 1860", "Mill parish, marriages 1860 duplicates"),
                         ("Archive B, fond 9", "Archive B, fond 9, Vale births"), ("Archive D, vol. 4, part I", "Archive D, vol. 4, part I, II"),
                         ("Archive E 1860", "Archive E 1860 (Vale parish)"), ("Akta 4", "Akta 4, zgony"), ("Дело 4", "Дело 4, метрики, смерти"), ("Band 4", "Band 4, Duplikat"),
                         ("Book 4 A", "Book 4 A, B"), ("Mill", "Mill, Lee")):
            self.assertNotIn("same book", self.new_label(old, new), new)
        for old, new in (("Archive E 1860", "Archive E 1860 (Mill)"), ("Book 9", "Book 9, Lee")):
            err = self.new_label(old, new)
            for part in ("may be the same book", "same question", "log this image again under the earlier label", "another volume", "ignore this"):
                self.assertIn(part, err)

    def test_third_question_on_one_book(self):
        """Fix list 1, 5"""
        book = "Archive B, vol. 4, births 1872"
        for old, new in ((book + ", search Roe", book + ", search Lee"), ("Book 8", "Book 8 - search Lee b. 1850"), ("Mill, baptisms", "Mill, baptisms, search Lee"),
                         ("Tom 4, szukam Roe", "Tom 4, szukam Lee"), ("Vol. 4 (search Roe 1850)", "Vol. 4 (search Lee 1860)")):
            err = self.new_label(old, new)
            self.assertIn("seems to be the same book", err, new)
            self.assertNotIn("log this image again", err)
        err = self.new_label(book, book + ", search Roe", book + ", search Lee")
        self.assertIn(f"--unit '{book}' --resume", err)
        self.assertIn("--list-units", err)
        for new in ("Archive B, vol. 5, births 1872, search Lee", "Archive B, vol. 4, births 1873, search Roe"):
            self.assertNotIn("same book", self.new_label(book + ", search Roe", new))
        self.assertIn("may be the same book", self.new_label(book + ", search Kowalski", book + ", search Kowalsky"))
        self.assertIn("It is close to", self.new_label("Archive B, vol. 4, births 1872", "Archve B, vol. 4, births 1872"))
        self.assertNotIn("log this image again", self.new_label(book + ", search Roe", book.replace("Archive", "Archve") + ", search Lee"))

    def test_label_is_quoted_for_the_shell(self):
        """Q1762"""
        self.save(1, 2, unit="Book 1 $(touch x)")
        self.assertIn("--unit 'Book 1 $(touch x)' --resume", self.save(1, 2, unit="Book 1 $(touch x), Lee")[1])


class TestNotes(Log):
    def notes(self, *extra):
        code, out, err = self.run_log("--unit", "Book A", "--resume", "--list-notes", *extra)
        self.assertEqual(code, 0, err)
        return out.splitlines()

    def test_equal_notes_share_a_line(self):
        """Q1759"""
        for image in range(1, 13):
            self.save(image, image + 1, note="No match on this page.")
        self.save(13, 14, note="Act 4: Jan, son of Ewa Roe")
        before = self.log.read_bytes()
        self.assertEqual(self.notes(), ["1 to 12 | read | No match on this page. (12 images)", "13 | read | Act 4: Jan, son of Ewa Roe"])
        self.assertEqual(self.log.read_bytes(), before)

    def test_different_entries_stay_apart(self):
        """Q1759"""
        for image, status, note in (("008", "read", "No"), ("009", "read", "No"), ("010", "read", "No"), ("011", "partial", "No"), ("013", "partial", "No"),
                                    ("014", "partial", "Fold"), ("15", "partial", "Fold"), ("14v", "read", "No"), ("15v", "read", "No"),
                                    ("20-21", "read", "No"), ("22", "read", "No"), ("9" * 30, "read", "No")):
            self.save(image, "x", status=status, note=note)
        self.assertEqual([line.split(" | ")[0] for line in self.notes()],
                         ["008 to 010", "011", "013", "014", "15", "14v", "15v", "20-21", "22", "9" * 30])

    def test_backward_read_shares_a_line(self):
        """Q1759"""
        for image in (12, 11, 10, 11):
            self.save(image, image - 1)
        self.assertEqual(self.notes(), ["12 to 10 | read | No match. (3 images)", "11 | read | No match."])

    def test_note_with_a_later_entry(self):
        """Q1760"""
        self.save(2, 3, note="act 9: Jan, son of Ewa Roe")
        self.save(3, 4)
        self.save(2, 3, note="Corrected: act 9 reads Jakub, not Jan")
        self.assertEqual(self.notes(), ["2 | read | act 9: Jan, son of Ewa Roe (see also the later entry)", "3 | read | No match.",
                                        "2 | read | Corrected: act 9 reads Jakub, not Jan"])
        self.assertNotIn("later entry", self.notes("--since", "2020-01-01")[-1])

    def test_later_entry_and_equal_notes_together(self):
        """Q1760"""
        for image in (1, 2, 3):
            self.save(image, image + 1)
        self.save(2, 3, note="Act 5: Ewa")
        self.assertEqual(self.notes(), ["1 | read | No match.", "2 | read | No match. (see also the later entry)", "3 | read | No match.", "2 | read | Act 5: Ewa"])

    def test_repeated_and_grouped_entries(self):
        """Q1760"""
        self.save("001-004", "005", status="triaged", note="Sheet")
        self.save("002", "003", note="Act 1")
        self.save("002", "003", note="Act 1")
        self.assertFalse([line for line in self.notes() if "later" in line])
        self.save("001-004", "005", note="All read")
        self.assertEqual(["later" in line for line in self.notes()], [True, True, True, False])

    def test_correction_beside_a_second_reading(self):
        """Fix list 1, 3"""
        for later in (("corrected after a second reading: groom is Jan Rowe",), ("correction: groom is Jan Rowe", "second reading: Jan Rowe"),
                      ("second reading: Jan Rowe", "correction: groom is Jan Rowe")):
            self.log.unlink(missing_ok=True)
            for note in ("groom Jan Roe", *later):
                self.save(5, 6, note=note)
            self.assertEqual(self.notes()[0], "5 | read | groom Jan Roe (see also the later entry)", later)
            self.assertNotIn("later entry", self.notes()[-1])
        self.log.unlink()
        for note in ("groom Jan Roe", "Second reading, blind: Jan Rowe"):
            self.save(5, 6, note=note)
        self.assertFalse([line for line in self.notes() if "later" in line])

    def test_long_log_is_quick(self):
        """Q1759, Q1760"""
        line = '{"timestamp": "2026-05-02T10:00:00+00:00", "unit": "Book A", "image": "%d", "status": "read", "note": "No match.", "next": "2"}\n'
        self.log.write_text("".join(line % (i % 15000) for i in range(30000)), encoding="utf-8")
        start = time.process_time()
        self.assertEqual(self.notes(), ["0 to 14999 | read | No match. (15000 images)"] * 2)
        self.assertLess(time.process_time() - start, 10)


class TestUnits(Log):
    def finish(self, unit):
        self.save(1, 2, "--stop-after", 1, "--then", "Draft the request", unit=unit)
        self.save(1, 2, "--then", "done", unit=unit)

    def test_open_unit_before_a_finished_one(self):
        """Q1763"""
        self.save(1, 2, unit="Vale")
        self.finish("Mill")
        units, err = self.units()
        self.assertEqual(err, "Newest entries first, finished units last:\n'Vale', image 1. Next: 2\n"
                              "'Mill', image 1. Next: step of the stop point is done, see --resume\n")
        self.assertEqual([unit["unit"] for unit in units], ["Mill", "Vale"])

    def test_old_open_unit_is_not_cut_by_the_limit(self):
        """Q1763"""
        self.save(1, 2, unit="Vale")
        for name in ("A", "B", "C", "D", "E", "F"):
            self.finish(name)
        self.assertEqual(self.units()[1].splitlines()[1], "'Vale', image 1. Next: 2")

    def test_work_after_the_finished_step(self):
        """Fix list 1, 4"""
        self.save(1, 2, unit="Vale")
        self.finish("Hill")
        self.finish("Mill")
        self.save(2, 3, unit="Mill")
        units, err = self.units()
        self.assertEqual(err, "Newest entries first, finished units last:\n'Mill', image 2. Next: 3\n'Vale', image 1. Next: 2\n"
                              "'Hill', image 1. Next: step of the stop point is done, see --resume\n")
        self.assertTrue(units[1]["stop_point"]["done"])

    def test_only_finished_or_only_open_units(self):
        """Q1763"""
        self.finish("Mill")
        self.finish("Vale")
        self.assertTrue(self.units()[1].startswith("Newest entries first:\n'Vale'"))
        self.save(1, 2, "--stop-after", 1, "--then", "Read on", unit="Hill")  # Reached, but its step is open.
        self.assertIn("last:\n'Hill', image 1. Next: stop point reached", self.units()[1])


class TestGuides(unittest.TestCase):
    def skill(self, start):
        return next(line for line in (ROOT / "SKILL.md").read_text(encoding="utf-8").splitlines() if start in line)

    def test_case_folder_and_return_sentence(self):
        """Q1767"""
        line = self.skill("Keep private files outside the skill.")
        for part in ("first save", "handoff", "full path of the case folder", "Go on with the Roe case in"):
            self.assertIn(part, line)

    def test_villages_with_one_name(self):
        """Q1773"""
        line = self.skill("**A family or place, but no goal:**")
        for part in ("two or more", "district", "parish", "nearest town", "instead of the goal question", "One question"):
            self.assertIn(part, line)

    def test_return_after_a_break(self):
        """Q1768, Q1765, Q1766"""
        text = flat(section(CONTINUITY, "### Resuming cleanly after a break"))
        for part in ("three sentences", "one question after the three sentences", "grade", "without asking", "same session", "`Waiting For`", "once", "empty", "`Answers and Decisions`"):
            self.assertIn(part, text)
        example = re.search(r"> We are looking[^>]*", text)[0]
        self.assertNotRegex(example, r"\b[PACRS]-\d{4}|\?")

    def test_go_on(self):
        """Q1763, Q1758"""
        text = flat(section(CONTINUITY, "### Save each image result"))
        for part in ("“go on”", "`Resume Point`", "`last_entry`", "first open unit", "start the added part with “search”"):
            self.assertIn(part, text)
        self.assertIn("end of book", section(CONTINUITY, "### Set a stop point and find a year"))

    def test_session_sheet(self):
        """Q1765, Q1766"""
        text = section(VAULT, "### `research-state.md` (Compact Session Continuity Sheet)")
        template = (ROOT / "references" / VAULT).read_text(encoding="utf-8").split("# Research State:", 1)[1].split("```", 1)[0]
        for part in ("## Open Questions for User", "## Answers and Decisions", "does not know", "## Waiting For", "sent on", "reference number", "## Resume Point"):
            self.assertIn(part, template)
        self.assertIn("```markdown", text)

    def test_visit_list(self):
        """Q1769, Q1770"""
        sheet = flat((ROOT / "references" / VAULT).read_text(encoding="utf-8").split("visit on [date]", 1)[1].split("```", 1)[0])
        rule = flat(section(VAULT, "### `archive-visit.md` (Printable List for an Archive Visit)"))
        for part in ("all checks of one file together", "most useful", "End of day 1", "files a day"):  # Q1771
            self.assertIn(part, rule)
        for part in ("whole range", "read to folio", "no match", "cover or label", "whole page with its folio", "close up", "allows"):
            self.assertIn(part, sheet)
        back = flat(section(CONTINUITY, "### Bring back the results of an archive visit"))
        for part in ("`partial`", "rest unread", "original file name", "call number and folio", "whole range"):
            self.assertIn(part, back)

    def test_online_tree(self):
        """Q1788, Q1789"""
        after = flat(section(ONLINE, "## After the last change"))
        for part in ("`removed`", "`removed_facts`", "`lost_sources`", "`changed_dates`", "`lost_facts_of_removed_records`", "`changed_names`", "`changed_places`",
                     "`new_reciprocity_issues`", "old value", "new value", "gedcom-enrichment-workflow.md#phase-8-validate-and-reconcile",
                     "gedcom_check.py AFTER.ged --baseline BEFORE.ged --json"):
            self.assertIn(part, after)
        batch, change = flat(section(ONLINE, "## Get approval for each batch")), flat(section(ONLINE, "## Change one person at a time"))
        for part in ("`online-changes.md`", "case folder", "after each row", "Reading alone needs no"):
            self.assertIn(part, batch)
        self.assertRegex(change, r"new session, open `online-changes\.md` first")


if __name__ == "__main__":
    unittest.main()
