"""Offline checks for scan locations of known leads, curly quotes in a search file, GWAR dates and PDF files that stop in a later part."""
from __future__ import annotations

import io
import json
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout

from scripts import evidence_audit as audit, hash_artifact, register_search as leads
from tests.test_evidence_round8 import Case

PLACE = {"dgs": "008123456", "image": 212}


class Import(Case):
    def load(self, *args, **data) -> dict:
        data = {"source": "manual", "source_or_domain": "Mill Archive", "query": "Ada", "items": [], **data}
        self.export = self.case.parent / "export.json"
        self.export.write_text(json.dumps({k: v for k, v in data.items() if v is not None}, ensure_ascii=False), encoding="utf-8")
        return leads.register(self.case, self.export, "Find Ada", *args)

    def fs(self, *found: dict, **data) -> dict:
        """Import FamilySearch records. FICT-7 is the ID of the first one."""
        candidates = [{"rid": f"FICT-{n}", "record": {"persons": {"p": {"names": ["Ada Mill"]}}}, **c} for n, c in enumerate(found, 7)]
        return self.load(source="familysearch", source_or_domain=None, items=None, candidates=candidates, coverage={"complete": True}, **data)

    def reference(self, row: int = 0) -> dict:
        return json.loads(self.rows("artifact-register.csv")[row]["archival_reference"])

    def edit(self, row: int = 0, **cells: str) -> None:
        rows = self.rows("artifact-register.csv")
        rows[row].update(cells)
        self.write("artifact-register.csv", *rows)

    def table(self) -> bytes:
        return (self.case / "artifact-register.csv").read_bytes()


class TestScanLocations(Import):
    def test_known_lead_gets_a_new_location(self) -> None:
        """Q1192"""
        self.assertEqual(self.fs({})["new_locations"], [])
        before = self.rows("artifact-register.csv")[0]
        out = self.fs({"locations": [PLACE]})
        self.assertEqual((out["added_artifacts"], out["result_status"], out["artifact_ids"]), (0, "found", ["A-0001"]))
        self.assertEqual(out["new_locations"], [{"artifact_id": "A-0001", "location": "dgs 008123456, image 212", "saved": True}])
        self.assertEqual(out["notes"], [])
        self.assertEqual(self.reference(), {"RID": "FICT-7", "local_observation_id": "", "locations": [PLACE]})
        after = self.rows("artifact-register.csv")[0]
        self.assertEqual({**after, "archival_reference": ""}, {**before, "archival_reference": ""})
        report = audit.audit_case(self.case)
        self.assertEqual((report["errors"], [w for w in report["warnings"] if "A-0001" in w]), ([], []))
        # The same file again changes nothing.
        files = {p: p.read_bytes() for p in self.case.rglob("*") if p.is_file()}
        self.assertEqual(self.fs({"locations": [PLACE]})["new_locations"], [])
        self.assertEqual({p: p.read_bytes() for p in self.case.rglob("*") if p.is_file()}, files)
        # A second scan of the record stands beside the first one.
        self.fs({"locations": [PLACE, {"dgs": "008123456", "image": 213}]})
        self.assertEqual(self.reference()["locations"], [PLACE, {"dgs": "008123456", "image": 213}])

    def test_known_location_stays_quiet(self) -> None:
        """Q1192"""
        self.fs({"locations": [PLACE]})
        table = self.table()
        for places in ([PLACE], [{"image": "212", "dgs": "008123456"}], [{**PLACE, "captured_at": "2026-05-04"}], [], None, [{}], [{"dgs": "", "image": None}], "", [PLACE, PLACE], PLACE):
            with self.subTest(places=places):
                out = self.fs({"locations": places})
                self.assertEqual((out["new_locations"], out["notes"], out["added_artifacts"]), ([], [], 0))
                self.assertEqual(self.table(), table)
        self.assertEqual(self.fs({})["new_locations"], [])
        # Only the snapshot still holds the location that the user took out of the row. It is not lost.
        self.edit(archival_reference='{"RID": "FICT-7"}')
        self.assertEqual(self.fs({"locations": [PLACE]})["new_locations"], [])

    def test_other_shapes_of_a_location(self) -> None:
        """Q1192"""
        for number, (places, stored, shown) in enumerate((
                (PLACE, [PLACE], ["dgs 008123456, image 212"]), ("film 4567890", ["film 4567890"], ["see the search file"]),
                ([{"film_number": "004567890", "frame": 7, "row": 3, "captured_at": "2026-05-04", "item": ""}], [{"film_number": "004567890", "frame": 7, "row": 3, "captured_at": "2026-05-04", "item": ""}], ["film_number 004567890, frame 7, row 3"]),
                ([PLACE, {"frame": 7}, PLACE], [PLACE, {"frame": 7}], ["dgs 008123456, image 212", "frame 7"]))):
            with self.subTest(places=places):
                record = {"persons": {"p": {"names": [f"Ada {number}"]}}}
                self.fs({"record": record})
                self.assertEqual([p["location"] for p in self.fs({"record": record, "locations": places})["new_locations"]], shown)
                self.assertEqual(self.reference(number)["locations"], stored)

    def test_reviewed_or_edited_row_stays_and_is_named(self) -> None:
        """Q1192"""
        for cells in ({"status": "verified", "directness": "direct"}, {"directness": "indirect"}, {"archival_reference": "fonds 1, file 7, folio 212"}, {"archival_reference": "[1]"}):
            with self.subTest(cells=cells):
                (self.case / "artifact-register.csv").write_text(",".join(audit.REGISTER_SCHEMAS["artifact-register.csv"]) + "\n", encoding="utf-8")
                self.fs({}, {})
                self.edit(**cells)
                before = self.rows("artifact-register.csv")
                with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
                    self.fs({"locations": [PLACE]}, {"locations": [{"dgs": "008123457", "image": 5}]})
                    self.assertEqual(leads.main(["--case-dir", str(self.case), "--input", str(self.export), "--research-goal", "Again"]), 0)
                result = json.loads(out.getvalue())
                lost = [{"artifact_id": result["artifact_ids"][0], "location": "dgs 008123456, image 212", "saved": False}]
                self.assertEqual(result["new_locations"], lost)
                self.assertEqual(err.getvalue().count("Note: "), 1)
                self.assertIn(f"{lost[0]['artifact_id']} (dgs 008123456, image 212)", err.getvalue())
                self.assertIn("not saved", err.getvalue())
                self.assertIn("archival_reference", err.getvalue())
                rows = self.rows("artifact-register.csv")
                self.assertEqual(rows[0], before[0])
                # The lead beside it is unread, so it does get its location.
                self.assertEqual(json.loads(rows[1]["archival_reference"])["locations"], [{"dgs": "008123457", "image": 5}])

    def test_location_that_the_user_added_by_hand(self) -> None:
        """Q1192"""
        self.fs({})
        for text in ("DGS 008123456, image 212", "film 8123456, klatka 212", '{"RID": "FICT-7", "locations": [{"dgs": "008123456", "image": 212}]}', "Плёнка 008123456, кадр 212"):
            with self.subTest(text=text):
                self.edit(status="verified", archival_reference=text)
                out = self.fs({"locations": [PLACE]})
                self.assertEqual((out["new_locations"], out["notes"]), ([], []))
        for text in ("DGS 008123456, image 21", "DGS 008123456", "image 212", "DGS 0081234567, image 212"):
            with self.subTest(text=text):
                self.edit(archival_reference=text)
                self.assertEqual(len(self.fs({"locations": [PLACE]})["notes"]), 1)
        # A short number can be the number of a file, so it needs its own word.
        for text, count in (("fonds 1, file 7", 1), ("fonds 1, frame 7", 0), ("frame 17", 1)):
            with self.subTest(text=text):
                self.edit(archival_reference=text)
                self.assertEqual(len(self.fs({"locations": [{"frame": 7}]})["notes"]), count)

    def test_numbers_of_two_citations_stay_apart(self) -> None:
        """Q1192"""
        self.fs({})
        self.edit(status="verified")
        two = "DGS 008123456, image 12; DGS 009876543, image 34"
        for text, film, image, new in (
                (two, "008123456", 34, True), (two, "009876543", 12, True), (two, "008123456", 12, False), (two, "009876543", 34, False),
                ("DGS 008123456, images 12, 34", "008123456", 34, False), ("DGS 008123456, images 12, 34; DGS 009876543, image 5", "008123456", 34, False),
                ("DGS 008123456, images 12; 34", "008123456", 34, False), ("DGS 008123456; image 12; DGS 009876543; image 34", "008123456", 12, False),
                ("DGS 008123456; image 12; DGS 009876543; image 34", "008123456", 34, True), ("DGS 008123456, image 12, DGS 009876543, image 34", "008123456", 34, True),
                ("DGS 008123456, image 12, DGS 009876543, image 34", "009876543", 34, False), ("image 12 of DGS 008123456; image 34 of DGS 009876543", "008123456", 12, False),
                ("image 12 of DGS 008123456; image 34 of DGS 009876543", "008123456", 34, True), ("image 12 of DGS 008123456, image 34 of DGS 009876543", "008123456", 34, True),
                ("image 12; DGS 008123456; image 34; DGS 009876543", "008123456", 34, True), ("DGS 008123456\nimage 12 of DGS 009876543", "008123456", 12, True),
                ("DGS 008123456 and DGS 009876543, image 5", "008123456", 5, True), ("DGS 008123456, 009876543, image 5", "008123456", 5, True),
                ("Плёнка 008123456, кадр 12; плёнка 009876543, кадр 34", "008123456", 34, True), ("Плёнка 008123456, кадр 12; плёнка 009876543, кадр 34", "009876543", 34, False),
                # One film can have two numbers, and one citation can have several parts.
                ("DGS 008123456 (FHL 1234567), image 212", "008123456", 212, False), ("FHL film 1234567 / DGS 008123456, image 212", "008123456", 212, False),
                ("fonds 12345, file 7, DGS 008123456, image 212", "008123456", 212, False), ("image 212; DGS 008123456 (FHL 1234567)", "008123456", 212, False),
                ("DGS 008123456 (FHL 1234567), image 12, DGS 009876543 (FHL 7654321), image 34", "008123456", 12, False), ("DGS 008123456, image 12; DGS 008123456, image 34", "008123456", 34, False)):
            with self.subTest(text=text, film=film, image=image):
                self.edit(archival_reference=text)
                out = self.fs({"locations": [{"dgs": film, "image": image}]})
                self.assertEqual([p["location"] for p in out["new_locations"]], [f"dgs {film}, image {image}"] * new)
                self.assertEqual(len(out["notes"]), new)

    def test_capture_time_and_empty_fields_are_no_place(self) -> None:
        """Q1192"""
        self.fs({})
        self.edit(status="verified")
        for text, place in (("DGS 008123456, image 212", PLACE), ("fonds 1, frame 7", {"frame": 7}), ('{"locations": [{"dgs": "008123456", "image": 212}]}', PLACE)):
            for more in ({"captured_at": "2026-05-04"}, {"captured_at": ""}, {"item": None}, {"item": " "}):
                with self.subTest(text=text, more=more):
                    self.edit(archival_reference=text)
                    self.assertEqual(self.fs({"locations": [{**place, **more}]})["new_locations"], [])
        self.edit(archival_reference="DGS 008123456, image 212")
        self.assertEqual(len(self.fs({"locations": [{**PLACE, "image": 213, "captured_at": "2026-05-04"}]})["new_locations"]), 1)

    def test_added_fields_and_an_empty_cell(self) -> None:
        """Q1192"""
        self.fs({})
        self.edit(archival_reference='{"RID": "FICT-7", "fonds": "Księga 4", "locations": {"frame": 7}}')
        self.fs({"locations": [PLACE]})
        self.assertEqual(self.reference(), {"RID": "FICT-7", "fonds": "Księga 4", "locations": [{"frame": 7}, PLACE]})
        self.edit(archival_reference=" ")
        self.fs({"locations": [PLACE]})
        self.assertEqual(self.reference(), {"RID": "FICT-7", "local_observation_id": "", "locations": [PLACE]})
        for text in ('{"RID": 1, "RID": 2}', "{" * 5000, "[" * 200_000, '{"a": "\\ud800"}', '{"a": NaN}'):
            with self.subTest(text=text[:20]):
                self.edit(archival_reference=text)
                self.assertFalse(self.fs({"locations": [PLACE]})["new_locations"][0]["saved"])
                self.assertEqual(self.rows("artifact-register.csv")[0]["archival_reference"], text)

    def test_private_text_in_a_location(self) -> None:
        """Q1192"""
        self.fs({})
        self.edit(status="verified")
        places = [{**PLACE, "url": "https://ada:secret1@example.org/x"}, {"note": "ada@example.org"}, {"image": "AB1234567"}, {"image": "62031512345"}, {"passport AB1234567": 7}, "PESEL 62031512345"]
        out = self.fs({"locations": places})
        self.assertEqual([p["location"] for p in out["new_locations"]],
                         ["dgs 008123456, image 212, other fields in the search file", *["see the search file"] * 5])
        self.assertNotRegex(json.dumps(out), "secret1|example|AB123|6203")
        self.assertIn("A-0001 (dgs 008123456, image 212, other fields in the search file; see the search file", out["notes"][0])

    def test_one_file_that_holds_a_record_twice(self) -> None:
        """Q1192"""
        twin = {"rid": "FICT-7", "locations": [PLACE]}
        self.assertEqual(self.fs({}, twin, {"rid": "FICT-7", "locations": [{"frame": 7}, PLACE]})["added_artifacts"], 1)
        self.assertEqual(self.reference()["locations"], [PLACE, {"frame": 7}])
        saved = json.loads(next((self.case / "sources/familysearch").glob("*.json")).read_text(encoding="utf-8"))
        self.assertEqual(saved["locations"], [PLACE, {"frame": 7}])
        out = self.fs({}, {"rid": "FICT-7", "locations": [{"dgs": "008123456", "image": 214}]})
        self.assertEqual([p["location"] for p in out["new_locations"]], ["dgs 008123456, image 214"])

    def test_many_messages_stay_short(self) -> None:
        """Q1192"""
        self.fs(*[{}] * 12)
        rows = self.rows("artifact-register.csv")
        self.write("artifact-register.csv", *({**row, "status": "verified"} for row in rows))
        out = self.fs(*[{"locations": [PLACE]}] * 12)
        self.assertEqual((len(out["new_locations"]), len(out["notes"])), (12, 1))
        self.assertIn("A-0010 (dgs 008123456, image 212) and 2 more leads", out["notes"][0])
        self.assertNotIn("A-0011", out["notes"][0])

    def test_many_locations_take_little_time(self) -> None:
        """Q1192"""
        self.fs({})
        start = time.process_time()
        self.fs(*({"rid": "FICT-7", "locations": [{"dgs": "008123456", "image": n}]} for n in range(6000)))
        self.assertLess(time.process_time() - start, 8)
        self.assertEqual(len(self.reference()["locations"]), 6000)
        for unit in ("DGS 008123456, image 12; ", "; ", "8", "81234567 ", "DGS 008123456 image 1 ", "DGS 008123456; 7;", "a"):
            with self.subTest(unit=unit):
                start = time.process_time()
                leads.named_locations(unit * 30_000, [PLACE, {"frame": 7}] * 20)
                self.assertLess(time.process_time() - start, 5)


class TestCurlyQuotes(Import):
    def fails(self, text: str) -> str:
        path = self.case.parent / "s.json"
        path.write_text(text, encoding="utf-8")
        with self.assertRaises(leads.RegisterError) as stop:
            leads.register(self.case, path, "Find Ada")
        return str(stop.exception)

    def test_curly_quote_as_the_cause(self) -> None:
        """Q1492"""
        for text, mark, line, column in (
                ("{“source”: “manual”}", "curly quote “", 1, 2), ('{\n  "source": “manual”\n}', "curly quote “", 2, 13), ('{"source": „manual“}', "curly quote „", 1, 12),
                ('{"source": «manual»}', "quote mark «", 1, 12), ("{‘source’: 1}", "curly quote ‘", 1, 2), ('{"source": ”manual”}', "curly quote ”", 1, 12),
                ('\ufeff{\n\n“source”: 1}', "curly quote “", 3, 1),
                # A straight quote began the text, so the error of the parser stands elsewhere.
                ('{"source": "manual”}', "curly quote ”", 1, 19), ('{"source": "manual”, "query": "x"}', "curly quote ”", 1, 19), ('{\n"source”: "manual"}', "curly quote ”", 2, 8),
                ('{"source": "manual”,\n "query": "x"}', "curly quote ”", 1, 19), ('{"items": ["a”, "b"]}', "curly quote ”", 1, 14),
                ('{"summary": "the “old” book”, "query": "x"}', "curly quote ”", 1, 28), ('{"source": "manual”, “query”: "x"}', "curly quote ”", 1, 19)):
            with self.subTest(text=text):
                error = self.fails(text)
                self.assertTrue(error.startswith("s.json: "), error)
                self.assertIn(f"line {line} column {column} has the {mark}", error)
                self.assertIn('straight quote "', error)
                self.assertNotIn("manual", error)

    def test_other_faults_keep_their_message(self) -> None:
        """Q1492"""
        for text in ('{"source": "manual", "query": "the “old” book",}', '{"query": "the “old”, second" "x": 1}', '{"query": "He said “yes”,\nand left"}', '{"query": "„stary”, nowy"x}',
                     '{"query": "x\\”y"}', "{'source': 1}", '{"source": manual}', '{"query": "«Млинъ», село"', '{"query": "the “old” book', '{"query": "Ada’s, book"x}', '{"query": "12”"x}', "{", "[}"):
            with self.subTest(text=text):
                error = self.fails(text)
                self.assertIn("s.json: invalid JSON: ", error)
                self.assertNotRegex(error, "curly|quote mark")
                self.assertIn("Check the original export.", error)

    def test_curly_quotes_inside_a_value(self) -> None:
        """Q1492"""
        title = 'Act “12”, „Młyn”, «Млинъ», "x", ”, ‘a’'
        self.assertEqual(self.load(items=[{"id": "1", "source_title": title}])["added_artifacts"], 1)
        self.assertEqual(self.rows("artifact-register.csv")[0]["source_title"], title)

    def test_long_text_takes_little_time(self) -> None:
        """Q1492"""
        for body in ("”" * 100_000, "”, " * 50_000, "a" * 100_000, "”    " * 30_000, '\\"' * 50_000, "“a”," * 30_000):
            with self.subTest(body=body[:4]):
                start = time.process_time()
                self.fails('{"query": "' + body)
                self.fails('{"query": "' + body + '"x}')
                self.assertLess(time.process_time() - start, 3)


class TestGwarDates(Import):
    def date(self, value) -> str:
        hit = {"_index": "gwar", "_type": "chelovek_donesenie", "_id": f"card-{value}", "_source": {"last_name": "Mill", "event_date_from": value}}
        self.load(source="gwar", source_or_domain=None, items=None, hits=[hit], coverage={"complete": True})
        row = self.rows("artifact-register.csv")[-1]
        saved = json.loads((self.case / f"{row['access_notes'].partition('snapshot=')[2]}").read_text(encoding="utf-8"))
        self.assertEqual(saved["record"], hit)
        return row["record_date"]

    def test_midnight_leaves_the_date(self) -> None:
        """Q1075"""
        for value, date in (("1915-08-12T00:00:00", "1915-08-12"), ("1915-08-12T00:00:00Z", "1915-08-12"), ("1915-08-12T00:00:00.000Z", "1915-08-12"), ("1915-08-12T00:00:00+03:00", "1915-08-12"),
                            ("1915-08-12T00:00:00+0300", "1915-08-12"), ("1915-08-12 00:00:00", "1915-08-12"), ("12.08.1915 00:00:00", "12.08.1915"), ("1915-08-12T00:00", "1915-08-12"),
                            ("1915-08-12", "1915-08-12"), ("1915-08-12T14:30:00", "1915-08-12T14:30:00"), ("1915-08-11T21:00:00Z", "1915-08-11T21:00:00Z"), ("1915-08-12T00:00:01", "1915-08-12T00:00:01"),
                            ("1915", "1915"), ("12.08.1915", "12.08.1915"), ("август 1915", "август 1915"), ("00:00:00", "00:00:00"), (1915, "1915"), ("1915-08-12T00:00:00 (?)", "1915-08-12T00:00:00 (?)")):
            with self.subTest(value=value):
                self.assertEqual(self.date(value), date)
        for value in (None, ""):
            self.assertEqual(self.date(value), "")

    def test_other_sources_keep_the_date(self) -> None:
        """Q1075"""
        self.load(items=[{"id": "1", "source_title": "Act 1", "record_date": "1915-08-12T00:00:00"}])
        self.assertEqual(self.rows("artifact-register.csv")[0]["record_date"], "1915-08-12T00:00:00")


FIRST = b"%PDF-1.4\n" + b"1 0 obj\n<</Type/Catalog>>\nendobj\n" * 20 + b"xref\n0 2\ntrailer\n<</Root 1 0 R>>\nstartxref\n9\n%%EOF\n"
LATER = b"12 0 obj\n<</Length 40>>\nstream\n" + b"\x07\xe2" * 20 + b"\nendstream\nendobj\nxref\n12 1\ntrailer\n<</Prev 9>>\nstartxref\n700\n%%EOF\n"


class TestPdfParts(Case):
    def inspect(self, data: bytes, name: str = "act.pdf") -> tuple[int, str]:
        path = self.case.parent / name
        path.write_bytes(data)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            return hash_artifact.main([str(path)]), err.getvalue()

    def test_pdf_that_stops_in_a_later_part(self) -> None:
        """Q887"""
        whole = FIRST + LATER
        start, end = len(FIRST) + len(b"12 0 o"), whole.rindex(b"%%EOF") + 5
        for cut in range(start, end):
            with self.subTest(cut=cut):
                code, err = self.inspect(whole[:cut])
                self.assertEqual(code, 1)
                self.assertIn("may be incomplete", err)
                self.assertIn("after its first end marker", err)
        for data in (whole + b"13 0 obj\n<<>>\nendobj\n", FIRST.replace(b"\n", b"\r") + b"\r12 0 obj\r<<", FIRST + b"\n% a comment\n12 0 obj\n<<", FIRST + b"% see 12 0 obj\r\n13 0 obj\n<<", FIRST + b"\n% see 12 0\n13 0 ob", whole[:-30] + b"\0" * 5000,
                     FIRST + b"endstream\nendobj\n9 0 obj\n<<", FIRST + b"\0" * 100 + b"12 0 obj\n<<", FIRST + FIRST[:200]):
            with self.subTest(data=data[-30:]):
                self.assertEqual(self.inspect(data)[0], 1)
        self.assertIn("The pdf end marker is missing", self.inspect(FIRST[:300])[1])

    def test_whole_pdf_with_bytes_after_its_end(self) -> None:
        """Q887"""
        whole = FIRST + LATER
        for tail in (b"", b"\n", b"\r\n\r\n", b"\0" * 200_000, b"\n<!-- served by a proxy -->\n", b"\x1b%-12345X@PJL EOJ\r\n", b"\n12\n", b"\n% 3 objects\n", b"\nendobj\n", b"\n1 0 object lesson", b"\x07\xe2\xff" * 9000,
                     b"\n--boundary 1879 12--", b"12 0 R", b"% Cached example: 12 0 obj\n", b"\r% 12 0 obj\r% 13 0 obj", b"\n%" + b"x" * 90 + b" 12 0 o", b"\n% 12 0 obj\n" + b"\0" * 900):
            for data in (FIRST, whole, FIRST + LATER + LATER):
                with self.subTest(tail=tail[:20], size=len(data)):
                    self.assertEqual(self.inspect(data + tail), (0, ""))

    def test_wrong_extension_and_a_cut_pdf(self) -> None:
        """Q887"""
        code, err = self.inspect((FIRST + LATER)[:-30], "act.jpg")
        self.assertEqual(code, 1)
        self.assertIn("may be incomplete", err)
        self.assertIn("Rename the file to act.pdf", err)
        self.assertIn("after its first end marker", err)
        self.assertNotIn("end marker is missing", err)
        self.assertIn("The pdf end marker is missing", self.inspect(FIRST[:300], "first.jpg")[1])
        self.assertIn("The content can be fine", self.inspect(FIRST + LATER, "whole.jpg")[1])

    def test_long_tail_takes_little_time(self) -> None:
        """Q887"""
        for unit in (b"\0", b"1", b"1 ", b"12 0 ", b"1 0 ob ", b"\n", b"%", b"% 1 0 obj ", b"% 1 0 obj\n"):
            with self.subTest(unit=unit):
                start = time.process_time()
                self.inspect(FIRST + unit * 1_000_000)
                self.assertLess(time.process_time() - start, 5)


if __name__ == "__main__":
    unittest.main()
