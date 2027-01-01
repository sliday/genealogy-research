"""Check the labels of contact sheets and the messages of the scan log on fictional images."""
import json
import os
import random
import time
import unittest
from unittest import mock

from scripts import scan_log, scan_montage
from tests.test_flow_round18 import Log
from tests.test_scan_tools_round13 import Folder, Image


@unittest.skipUnless(Image, "Pillow is not installed")
class TestSheetLabels(Folder):
    def sheets(self, names, *options, out="o"):
        for name in names:
            path = self.root / "s" / name
            path.parent.mkdir(exist_ok=True)
            Image.new("L", (400, 200), 255).save(path)
        code, out, err = self.run_tool(scan_montage, self.root / "s", "--out", self.root / out, "--box", "0,0,1,0.2", *options)
        self.assertEqual(code, 0, err)
        return out.splitlines(), [line.split(": ", 1)[1] for line in err.splitlines() if "for scan_log.py" in line]

    def ink(self, sheet, box):
        return sheet.crop(box).point(lambda v: 255 if v < 128 else 0).getbbox()

    def test_digits_are_large(self):
        """Q1949"""
        for token in ("0013", "00013", "20240512143022123"):
            (path,), _ = self.sheets([f"{token}.png"], out=token)
            with Image.open(path) as sheet:
                column = sheet.width - 1000
                left, top, right, bottom = self.ink(sheet, (0, 0, column, 23))
                self.assertGreaterEqual(bottom - top, 19, token)
                self.assertLess(right, column, token)
                self.assertIsNotNone(self.ink(sheet, (0, 24, column, 36)), token)
            (self.root / "s" / f"{token}.png").unlink()
        box = scan_montage.label_font(1000).getbbox("0123456789")
        self.assertGreaterEqual(box[3] - box[1], 20)

    def test_old_pillow_without_font_sizes(self):
        """Q1949"""
        from PIL import ImageFont
        plain = ImageFont.load_default()
        with mock.patch.object(ImageFont, "load_default", lambda: plain):
            (path,), _ = self.sheets(["f_0013.png"])
        with Image.open(path) as sheet:
            self.assertEqual(sheet.width, 1070)
            self.assertIsNotNone(self.ink(sheet, (0, 0, 70, 20)))

    def test_label_leaves_out_missing_frames(self):
        """Q1947"""
        names = [f"f_{n:04d}.png" for n in range(13, 26) if n != 17]
        paths, labels = self.sheets(names)
        self.assertEqual((len(paths), labels), (1, ["0013-0016, 0018-0025"]))

    def test_sheets_without_a_gap_stay_quiet(self):
        """Q1947: older tests allow no line for a full sheet or with --step. The label itself is right in both cases."""
        names = [f"f_{n:04d}.png" for n in range(1, 17)]
        self.assertEqual(self.sheets(names)[1], [])
        self.assertEqual(self.sheets(names, "--step", "2", out="two")[1], [])
        self.assertEqual(scan_montage.log_labels([f"{n:04d}" for n in range(13, 26)]), "0013-0025")
        self.assertEqual(scan_montage.log_labels(["0001", "0003", "0005"]), "0001, 0003, 0005")

    def test_scan_log_counts_the_labels_as_printed(self):
        """Q1947: a group of more than 50 images, or with ends of unequal length, would count as one image."""
        for tokens in ([str(n) for n in range(7, 120)], [f"{n:03d}" for n in range(1, 121)], ["009", "10", "11"],
                       ["99", "100"], ["1" * 19, "1" * 18 + "2"], ["٣", "٤"]):
            labels = scan_montage.log_labels(tokens).split(", ")
            self.assertEqual([image for label in labels for image in scan_log.frames(label)], tokens)

    def both(self, *options, out="b", sizes=((400, 200), (200, 400), (400, 200))):
        for number, size in enumerate(sizes, 1):
            (self.root / "s").mkdir(exist_ok=True)
            page = Image.new("L", size, 200)
            page.paste(90, (0, 0, size[0] // 2, size[1]))  # The left half is darker.
            page.save(self.root / "s" / f"f_{number:03d}.png")
        return self.run_tool(scan_montage, self.root / "s", "--out", self.root / out, "--box", "0.1,0.1,0.9,0.3", "--half", "both", *options)

    def test_both_halves_in_one_run(self):
        """Q1948"""
        code, out, err = self.both()
        self.assertEqual(code, 0, err)
        self.assertIn("for the left half: 0.05,0.1,0.45,0.3; for the right half: 0.55,0.1,0.95,0.3. Full frames keep the --box values.", err)
        self.assertNotIn("leaves out", err)
        self.assertNotIn("not wider than high", err)
        half, full = round(1000 * 40 / 160) + 4, round(1000 * 80 / 160) + 4
        with Image.open(out.strip()) as sheet:
            self.assertEqual(sheet.size, (1070, 4 * half + full))
            shades = [sheet.getpixel((600, y + 20)) for y in (0, half, 2 * half + full, 3 * half + full)]
        for shade, wanted in zip(shades, (90, 200, 90, 200)):
            self.assertAlmostEqual(shade, wanted, delta=3)

    def test_both_keeps_a_frame_on_one_sheet(self):
        """Q1948"""
        sizes = ((400, 200),) * 7
        code, out, _ = self.both(sizes=sizes)
        self.assertEqual((code, [line[-13:] for line in out.splitlines()]), (0, ["0001-0006.jpg", "0007-0007.jpg"]))
        self.assertIn("Use --per-sheet", self.both("--per-sheet", "7", "--width", "60000", out="tall", sizes=sizes)[2])
        self.assertEqual(self.both("--tiles", "2x2", out="t")[0], 2)


class TestOpenImages(Log):
    def test_stop_names_the_open_image(self):
        """Q1856"""
        self.save(50, 51, "--stop-after", 4, "--then", "Report the range")
        self.save(51, 52)
        self.save(52, 53, status="partial")
        self.assertIn("Of these, 3 are read and 1 pending: 52 (partial). Do this now", self.save(53, 54)[1])

    def test_stop_names_at_most_five(self):
        """Q1856"""
        self.save(1, 2, "--stop-after", 7, "--then", "Report")
        for image in range(2, 7):
            self.save(image, image + 1, status="blocked")
        self.assertIn("5 pending: 2 (blocked), 3 (blocked), 4 (blocked), 5 (blocked), 6 (blocked). ", self.save(7, 8)[1])
        err = self.save(8, 9, status="partial")[1]
        self.assertIn("6 (blocked), ... Do this now", err)
        self.assertNotIn("8 (partial)", err)

    def test_stop_with_all_read_has_no_list(self):
        """Q1856"""
        self.save(1, 2, "--stop-after", 2, "--then", "Report", status="partial")
        self.save(1, 2)
        err = self.save(2, 3)[1]
        self.assertNotIn("pending", err)
        self.assertNotIn("(", err)

    def test_end_of_book_names_what_is_open(self):
        """Q1951"""
        for image, status in ((1, "read"), (2, "read"), (5, "partial"), (6, "read")):
            self.save(image, image + 1, status=status)
        self.assertEqual(self.save(7, 8), ("", ""))
        self.assertEqual(self.save(7, "end of book")[1], "Images still open in this unit: not fully read: 5 (partial); no entry: 3 to 4\n")

    def test_end_of_complete_book_is_quiet(self):
        """Q1951"""
        self.fill(1, 4)
        for step in ("end of book", "koniec księgi", "Ende des Buches", "конец книги", "кінець книги"):
            self.assertEqual(self.save(5, step), ("", ""))

    def test_end_at_the_stop_point_names_each_image_once(self):
        """Q1951, Q1856"""
        self.save(1, 2, "--stop-after", 3, "--then", "Report", status="partial")
        self.save(5, 6)
        err = self.save(6, "end of book")[1]
        self.assertEqual(err.count("1 (partial)"), 1)
        self.assertIn("no entry: 2 to 4", err)

    def test_unit_list_counts_passed_over_images(self):
        """Q1950"""
        for image in (1, 2, 5, 6):
            self.save(image, image + 1)
        self.fill(1, 3, unit="Book B")
        first, second = self.units()[0]
        self.assertEqual(first["skipped"], 2)
        self.assertNotIn("skipped", second)

    def test_unit_list_agrees_with_resume(self):
        """Q1950: the short way for a plain run of numbers must miss no gap."""
        for runs, count in (((("1", "2"), ("2", "3"), ("3", "15"), ("15", "16")), 11), ((("1", "2"), ("2", "3"), ("3", "13"), ("13", "14")), 0),
                            ((("9", "8"), ("8", "7"), ("5", "4")), 2), ((("001-012", "013-024"), ("025-036", "037")), 12), ((("1", "2"), ("2", "folio 5"), ("9", "10")), 0),
                            ((("1", "2"), ("02", "3")), 0), ((("1", "²"), ("²", "3")), 0), ((("14r", "14v"), ("7", "8"), ("10", "11")), 2)):
            self.log.unlink(missing_ok=True)
            for image, following in runs:
                self.save(image, following)
            listed = sum(int(last) - int(first) + 1 for first, last in self.resume().get("skipped", []))
            self.assertEqual((self.units()[0][0].get("skipped", 0), listed), (count, count), runs)

    def test_unit_list_speed(self):
        """Q1950"""
        row = '{"timestamp": "2026-05-02T10:00:00+00:00", "unit": "Book A", "image": "%d", "status": "read", "note": "n", "next": "%d"}\n'
        self.log.write_text("".join(row % (n, n + 1) for n in range(1, 60001, 3)), encoding="utf-8")
        start = time.process_time()
        self.assertEqual(self.units()[0][0]["skipped"], 39998)
        self.assertLess(time.process_time() - start, 10)


class TestNextImage(Log):
    def put(self, image, *extra, status="read", unit="Book A"):
        return self.run_log("--unit", unit, "--image", image, "--status", status, "--note", "No match.", *extra)

    def nexts(self):
        return [json.loads(line)["next"] for line in self.log.read_text(encoding="utf-8").splitlines()]

    def test_following_image(self):
        """Q1952"""
        self.assertEqual(self.put("009")[:2], (0, "Next image filled in: 010\n"))
        self.assertEqual(self.nexts()[0], "010")
        for image in ("031", "030"):
            self.put(image, unit="Back")
        self.assertEqual(self.nexts()[-1], "029")
        self.put("031", "--next", "030", unit="Down")
        self.put("030", unit="Down")
        self.assertEqual(self.nexts()[-1], "029")
        self.put("5", "--next", "9")
        self.assertEqual(self.nexts()[-1], "9")

    def test_width_and_gaps(self):
        """Q1952"""
        for before, image, wanted in (((("100", "099"),), "099", "098"), ((("098", "099"), ("099", "100")), "100", "101"), ((), "999", "1000"), ((), "0999", "1000"),
                                      ((("9", "10"),), "10", "11"), ((("5", "6"), ("6", "7", "partial")), "7", "8"), ((("3", "2"),), "2", "1")):
            self.log.unlink(missing_ok=True)
            for one, following, *status in before:
                self.put(one, "--next", following, status=(status or ["read"])[0])
            code, out, err = self.put(image)
            self.assertEqual((code, self.nexts()[-1]), (0, wanted), (before, image, err))
            self.assertEqual(out, f"Next image filled in: {wanted}\n")

    def test_turns_and_year_searches_ask(self):
        """Q1952: the critic's cases. Each row is image, next, status."""
        for before, image, lowest in (
                ((("10", "200", "triaged"), ("200", "100", "triaged"), ("100", "10", "triaged")), "10", "100"),
                ((("41", "40", "triaged"), ("40", "41", "triaged")), "41", "40"), ((("41", "40", "triaged"),), "40", "41"),
                ((("60", "41", "triaged"), ("41", "39", "triaged"), ("39", "40", "triaged")), "40", "39"),
                ((("8", "9"), ("9", "10"), ("10", "9")), "9", ""), ((("1", "2"), ("2", "5"), ("5", "6"), ("6", "3")), "3", ""),
                ((("1", "2"), ("2", "3"), ("5", "6"), ("6", "3"), ("3", "4")), "4", ""), ((("1", "2"), ("2", "3"), ("5", "6"), ("6", "3")), "3", "4"),
                (tuple((str(n), str(n + 1)) for n in range(1, 8)), "3", ""), ((("8", "9"), ("9", "8"), ("8", "30")), "30", ""),
                ((("001-012", "013", "triaged"), ("013-024", "025", "triaged")), "005", "001"), ((("011-020", "010"),), "010", ""),
                ((("0013-0016", "0018", "triaged"), ("0018-0025", "0026", "triaged")), "0016", "0013"), ((("5", "3"),), "6", "3"),
                ((("54", "end of book"),), "55", ""), ((("101", "100"),), "100", ""), ((("9", "10"),), "010", ""), ((("2", "1"),), "1", ""), ((("9", "10"), ("10", "9")), "9", ""), ((("11", "12"), ("17", "16"), ("16", "15")), "17", "12")):
            self.log.unlink(missing_ok=True)
            for one, following, *status in before:
                self.put(one, "--next", following, status=(status or ["read"])[0])
            code, out, err = self.put(image)
            self.assertEqual((code, out), (2, ""), (before, image))
            self.assertIn("This save lacks --next: the next frame or action" + (f". The lowest image still open is {lowest}." if lowest else ". Run"), err, before)

    def test_random_logs(self):
        """Q1952: a filled-in image has no entry yet and leaves out none that the log did not name before."""
        random_ = random.Random(20)
        filled = 0
        for _ in range(1000):
            rows, at = [], random_.randint(1, 20)
            for _ in range(random_.randint(1, 9)):
                image = str(at)
                row = {"image": image, "status": random_.choice(("read", "read", "read", "partial", "blocked", "triaged"))}
                then = scan_log.following_image(rows, image)
                if then:
                    filled += 1
                    self.assertNotIn(then, [old["image"] for old in rows] + [image])
                    self.assertEqual(abs(int(then) - at), 1)
                    before = {n for a, b in (scan_log.skipped_ranges(rows) if rows else []) for n in range(int(a), int(b) + 1)}
                    after = {n for a, b in scan_log.skipped_ranges([*rows, {**row, "next": then}]) for n in range(int(a), int(b) + 1)}
                    self.assertLessEqual(after, before, (rows, image, then))
                    at = int(then) if random_.random() < 0.7 else max(1, at + random_.choice((-1, 1, 5, -4)))
                else:
                    at = max(1, at + random_.choice((1, 1, -1, 7, -6)))
                rows.append({**row, "next": then or str(at)})
        self.assertGreater(filled, 800)

    def test_unsure_cases_still_ask(self):
        """Q1952"""
        self.put("2", "--next", "1")
        self.put("54", "--next", "end of book", unit="Ended")
        self.put("1", "--next", "2", "--stop-after", 2, "--then", "Report", unit="Limit")
        before = self.log.read_bytes()
        for image, unit, extra in (("1", "Book A", ()), ("54", "Ended", ()), ("9", "Limit", ()), ("14v", "X", ()), ("cover", "X", ()), ("001-012", "X", ()),
                                   ("20240512143022", "X", ())):
            code, out, err = self.put(image, *extra, unit=unit)
            self.assertEqual((code, out), (2, ""), image)
            self.assertIn("This save lacks --next: the next frame or action", err)
        self.assertEqual(self.put("7", "--year", 1870, status="triaged", unit="X")[0], 2)
        code, _, err = self.run_log("--unit", "X", "--image", "7", "--status", "read")
        self.assertEqual(code, 2)
        self.assertIn("lacks --note", err)
        self.assertEqual(self.log.read_bytes(), before)
        for image, unit, extra, following in (("2", "Limit", (), 3), ("7", "X", ("--stop-after", 1, "--then", "Report"), 8)):  # Q2058: the image that reaches the stop point is kept.
            code, out, err = self.put(image, *extra, unit=unit)
            self.assertEqual((code, out), (0, f"Next image filled in: {following}\n"))
            self.assertIn("Report", err)

    def test_line_of_the_stop_point_names_the_image_once(self):
        """Q1952"""
        self.put("007", "--next", "008", "--stop-after", 9, "--then", "Report")
        self.assertEqual(self.put("008")[1], "7 images left before the stop point. Next: 009\n")


class TestLocalTime(Log):
    def last(self, stamp, zone):
        line = {"timestamp": stamp, "unit": "Book A", "image": "1", "status": "read", "note": "n", "next": "2"}
        self.log.write_text(json.dumps(line) + "\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"TZ": zone}):
            time.tzset()
            try:
                return self.units()[0][0]["last_entry"]
            finally:
                os.environ.pop("TZ")
                time.tzset()

    def tearDown(self):
        if hasattr(time, "tzset"):
            time.tzset()

    @unittest.skipUnless(hasattr(time, "tzset"), "No time zone setting")
    def test_time_of_the_last_entry_is_local(self):
        """Q1858"""
        stamp = "2026-12-31T23:24:37+00:00"
        self.assertEqual(self.last(stamp, "Pacific/Auckland"), "2027-01-01T12:24:37+13:00")
        self.assertIn(stamp, self.log.read_text(encoding="utf-8"))
        self.assertEqual(self.last(stamp, "UTC"), stamp)
        for odd in ("yesterday", "2026-05-02", "2026-05-02T10:00:00", "2026-13-02T10:00:00+00:00", "0001-01-01T00:00:00+14:00"):
            self.assertEqual(self.last(odd, "Pacific/Auckland"), odd)


class TestNotes(Log):
    def notes(self, *extra):
        return self.run_log("--unit", "Book A", "--resume", "--list-notes", *extra)[1].splitlines()

    def test_finished_step_corrects_nothing(self):
        """Q1854"""
        self.save(53, 54)
        self.save(53, 54, "--stop-after", 1, "--then", "Report")
        self.save(53, 54, "--then", "done", note="Range reported.")
        self.assertEqual(self.notes(), ["53 | read | No match.", "53 | read | No match.", "53 | read | Range reported."])
        self.save(54, 55)
        self.save(54, 55, "--then", "done")
        self.assertEqual(self.notes()[3:], ["54 | read | No match."])

    def test_real_correction_keeps_its_hint(self):
        """Q1854"""
        hint = "53 | read | No match. (see also the later entry)"
        self.save(53, 54, "--stop-after", 1, "--then", "Report")
        self.save(53, 54, note="Jan Roe, act 9.")
        self.save(53, 54, "--then", "done", note="Range reported.")
        self.assertEqual(self.notes()[0], hint)
        self.log.unlink()
        self.save(53, 54, "--stop-after", 1, "--then", "Report")
        self.save(53, 54, "--then", "done", status="partial")
        self.assertEqual(self.notes()[0], hint)

    def write(self, *rows):
        self.log.write_text("".join(json.dumps({"timestamp": stamp, "unit": unit, "image": image, "status": "read", "note": note, "next": "x"}) + "\n"
                                    for stamp, unit, image, note in rows), encoding="utf-8")

    def test_new_notes_of_all_units(self):
        """Q1857"""
        self.write(("2026-11-01T10:00:00+00:00", "Mill", "1", "Old."), ("2026-12-05T10:00:00+00:00", "Vale", "4", "Ada Roe, act 2."),
                   ("2026-12-06T10:00:00+00:00", "Hill", "7", "No match."), ("2026-12-06T11:00:00+00:00", "Mill", "2", "No match."),
                   ("2026-12-06T12:00:00+00:00", "Mill", "3", "No match."), ("2026-10-06T12:00:00+00:00", "Dale", "3", "Older."))
        code, out, err = self.run_log("--list-units", "--list-notes", "--since", "2026-12-01")
        self.assertEqual((code, out), (0, "Mill:\n2 to 3 | read | No match. (2 images)\n\nVale:\n4 | read | Ada Roe, act 2.\n\nHill:\n7 | read | No match.\n"))
        self.assertIn("Notes can hold private details", err)
        self.assertEqual(self.run_log("--list-units", "--list-notes", "--since", "2026-12-30")[1], "No entries since then.\n")
        self.assertNotIn("act 2", "".join(self.run_log("--list-units")[1:]))
        self.assertEqual(self.run_log("--list-units", "--list-notes", "--since", "2026-12-01", "--resume")[0], 2)
        self.assertEqual(self.run_log("--list-units", "--since", "2026-12-01")[0], 2)


class TestEndOfBook(Log):
    def test_ended_book_has_no_images_left(self):
        """Q1853"""
        self.save(1, 2, "--stop-after", 40, "--then", "Draft the request")
        self.save(1, 2, status="partial")
        out, err = self.save(2, "end of book")
        self.assertEqual(out, "")
        self.assertIn("The book ended before the stop point, after 2 images. If the search ends here, take the agreed step: Draft the request\n", err)
        self.assertIn("Images still open in this unit: not fully read: 1 (partial)\n", err)
        code, out, err = self.run_log("--unit", "Book A", "--resume")
        found = json.loads(out)
        self.assertEqual(found["stop_point"], {"after": 40, "logged": 2, "reached": False, "then": "Draft the request", "ended": True})
        self.assertNotIn("stop_point_left", found)
        self.assertEqual(err, "The book ended after 2 images. Do this now: Draft the request\nGet the user's approval before you send, pay or upload.\n")
        self.save(1, 2, unit="Book B")
        units, err = self.units()
        self.assertEqual((units[0]["stop_point"]["ended"], units[0]["stop_point"]["then"]), (True, "see --resume"))
        self.assertIn("'Book A', image 2. Next: the book ended after 2 images, see --resume", err)

    def test_only_the_whole_step_names_an_end(self):
        """Q1853"""
        for step in ("end of 1871, go on with 1872", "last image again in better light", "end of book 3, then book 4", "end of the page", "koniec strony 4", "конец страницы",
                     "кінець сторінки", "Ende der Seite", "fin de la page", "last image of act 9", "book ends with act 90, read it", "image 9 is the last image", "ended at act 4"):
            self.assertFalse(scan_log.names_end(step), step)
        for step in ("end of book", "End of book.", "book ends", "end of the register", "end of the volume", "end of film", "last image", "koniec księgi.", "ostatnie zdjęcie",
                     "конец книги", "последний кадр", "кінець книги", "останній кадр", "Ende des Bandes", "letztes Bild", "fin du registre", "fine del libro", "fim do livro"):
            self.assertTrue(scan_log.names_end(step), step)
        start = time.process_time()
        for text in ("end of " * 20000, "stop " * 20000, "a" * 100000, "book is " * 20000):
            scan_log.names_end(text)
        self.assertLess(time.process_time() - start, 2)

    def test_words_behind_the_end(self):
        """Q1853"""
        for step in ("end of book, back cover", "end of book (back cover)", "last image, blank", "koniec księgi, okładka", "конец книги, обложка", "Ende des Buches (leer)", "end of film, 95 images"):
            self.assertTrue(scan_log.names_end(step), step)
        for step in ("end of book, then book 4", "end of book, go on with 1872", "end of book (next: book 4)", "koniec księgi, dalej tom 4", "конец книги, затем том 4",
                     "кінець книги, далі том 4", "Ende des Buches, weiter mit Band 4", "fin du registre, puis 1872", "end of book, back to image 12", "end of book and index"):
            self.assertFalse(scan_log.names_end(step), step)

    def test_done_after_the_end(self):
        """Q1853"""
        self.save(1, 2, unit="Book B")
        self.save(1, "end of book", "--stop-after", 40, "--then", "Send the request")
        for step in ("end of book", "wait for the reply"):
            self.assertEqual(self.save(1, step, "--then", "done"), ("The book ended after 1 image, and the agreed step is done.\n", ""))
        self.assertIn("the agreed step is done", self.run_log("--unit", "Book A", "--resume")[2])
        self.assertTrue(self.units()[1].splitlines()[-1].startswith("'Book A', image 1. Next: step of the stop point is done"))

    def test_search_that_goes_on(self):
        """Q1853"""
        self.save(1, "end of book", "--stop-after", 40, "--then", "Report")
        for step in (3, "not the end of the book"):
            self.assertTrue(self.save(2, step)[0].startswith("38 images left"), step)
            self.assertEqual(self.resume()["stop_point_left"], 38)
            self.assertNotIn("ended", self.units()[0][0]["stop_point"])


class TestApproval(unittest.TestCase):
    def test_steps_that_reach_other_people(self):
        """Q1855"""
        for step in ("Write to the Mill parish office", "Request the marriage record from the registry office", "Call the registry office", "Phone cousin Eva",
                     "Apply for the certificate", "Apply to the archive for access", "Write to the register office", "Write to Eva Roe, note the date",
                     "Call St. Mary's parish", "please call the archive", "Request copies of acts 4 and 9", "Telephone the parish"):
            self.assertTrue(scan_log.needs_approval(step), step)

    def test_steps_on_this_computer(self):
        """Q1855"""
        for step in ("Draft the request and ask the user to send it", "Write the summary", "Request list: check it", "Write to the log", "Write to research-state.md",
                     "Write to the person register", "Write to the user what you found", "Call number 929.3: search it", "Call list: check it", "Call scan_log.py --resume",
                     "Phone book 1935: search Roe", "Phone photos: sort them", "Apply the new spelling rules", "Apply to all images the same box", "Request letters: read them",
                     "Request the next page in the viewer", "Read the index", "Search the civil copy", "Note the gap", "Przeczytaj indeks", "Прочитать опись", "Прочитати опис", "Index lesen"):
            self.assertFalse(scan_log.needs_approval(step), step)

    def test_outside_word_cancels_the_local_reading(self):
        """Q1855"""
        for step in ("Call up the registry office", "Request the next scan from the archive", "Write to the register of deeds", "Apply for the next certificate",
                     "Request marriage record 12 from the registry office", "Call up cousin Eva", "Apply for all certificates", "Request act 9 from the parish",
                     "Write to the file clerk", "Call the record office", "Request letters from the parish", "Request files from the archive", "Request forms from the registry office", "Write to the Archiwum Państwowe"):
            self.assertTrue(scan_log.needs_approval(step), step)
        for step in ("Write to the log: the archive replied", "Write to the log that the archive replied", "Call number 929.3: search the library list", "Request list: ask for the archive",
                     "Request letters for the parish: read them", "Read the archive index", "Apply to the remaining images the same box", "Call up the 1821 index"):
            self.assertFalse(scan_log.needs_approval(step), step)

    def test_more_steps_on_this_computer(self):
        """Q1855"""
        for step in ("Write to the GEDCOM file", "Write to the GEDCOM", "Write to the timeline", "Write to the spreadsheet", "Write to the Obsidian vault", "Write to tree.ged",
                     "Call the match Possible"):
            self.assertFalse(scan_log.needs_approval(step), step)

    def test_changes_in_an_online_tree_ask(self):
        """Q1855"""
        for step in ("Update Ancestry with the baptism", "update my Ancestry tree", "Correct the name on WikiTree", "Add the baptism of Eva Roe to Ancestry", "Merge the two profiles on FamilySearch",
                     "Attach the scan to the online tree", "Remove the wrong father from Geni", "Delete the double profile from Ancestry", "Add a note on Ancestry", "Attach the file to my Ancestry tree",
                     "Correct the note on Ancestry", "Put the report on the online tree", "Attach the scan on the local disk to Ancestry", "Add the baptism in my notes to the online tree",
                     "Update the birth place of Eva Roe on FamilySearch"):
            self.assertTrue(scan_log.needs_approval(step), step)
        for step in ("Search Ancestry for Eva Roe", "Update the log with the hit on Ancestry", "Add the Ancestry link to the notes", "Read the FamilySearch film", "Update the GEDCOM from Ancestry",
                     "Compare the tree with Ancestry", "Save the image from FamilySearch", "Add the find to the log on Ancestry", "Save the hits in my notes on Ancestry", "Save the hits on my notes on Ancestry", "Add the hit to the scan log on Ancestry",
                     "Put the find in this research log on Ancestry", "Update the log with the link to Ancestry", "Correct the year in image 14"):
            self.assertFalse(scan_log.needs_approval(step), step)

    def test_questions_to_people_ask(self):
        """Q1855"""
        for step in ("Ask the cousin for the photo", "Ring the parish priest", "Ask aunt Eva about the house", "Visit the registry office"):
            self.assertTrue(scan_log.needs_approval(step), step)
        for step in ("Ask the user which village", "Tell the user what the archive holds", "Ask the user about the cousin", "Ask the user for the parish", "Ask which book comes next"):
            self.assertFalse(scan_log.needs_approval(step), step)

    def test_long_step_is_fast(self):
        """Q1855"""
        start = time.process_time()
        for text in ("a" * 100000, "scan " * 30000, "./" * 50000, "the " * 30000):
            for lead in ("write to ", "call ", "request the ", "apply to the ", "ask ", "add ", "update the "):
                scan_log.needs_approval(lead + text)
        self.assertLess(time.process_time() - start, 3)


if __name__ == "__main__":
    unittest.main()
