"""Dates of empty searches and two leads of one web page for the nineteenth review. All data is fictional."""
from __future__ import annotations

import json
import random
import time
from unittest import mock

from scripts import register_search as leads
from tests.test_import_round17 import Import

DONE = {"complete": True}
ARK = "https://www.familysearch.org/ark:/61903/1:1:"
PAGE = "https://archive.example.org/b/12"


class TestDateOfAnEmptySearch(Import):
    def notes(self, **data) -> list[str]:
        return [note for note in self.load(coverage=DONE, **data)["notes"] if "captured_at" in note]

    def test_unreadable_date_gives_a_note(self) -> None:
        """Q1835"""
        for at in ("04.05.2026", "4 maja 2026", "4 мая 2026", "4. Mai 2026", "вчора", "2026-07", "2999-01-10"):
            for data in ({}, {"source": "familysearch", "source_or_domain": None, "items": None, "candidates": []}, {"source": "gwar", "source_or_domain": None, "items": None, "hits": []}):
                with self.subTest(at=at, data=data):
                    found = self.notes(captured_at=at, **data)
                    self.assertEqual(len(found), 1)
                    self.assertIn(f"{self.rows('search-log.csv')[-1]['search_id']} in search-log.csv shows the day of the import", found[0])
                    self.assertIn("such as 2026-05-04", found[0])
                    self.assertNotIn(at, found[0])

    def test_readable_or_missing_date_stays_quiet(self) -> None:
        """Q1835"""
        for at in ("2026-05-04", "2026-05-04T10:30:00Z", " 2026-05-04 ", "2026-05-04T23:30:00+13:00", "", " ", None):
            with self.subTest(at=at):
                self.assertEqual(self.notes(captured_at=at), [])

    def test_corrected_row_stays_quiet(self) -> None:
        """Q1835"""
        self.assertEqual([len(self.notes(captured_at="04.05.2026")) for _ in range(2)], [1, 1])
        rows = self.rows("search-log.csv")
        self.assertEqual(len(rows), 1)
        self.write("search-log.csv", {**rows[0], "timestamp": "2026-05-04"})
        self.assertEqual(self.notes(captured_at="04.05.2026"), [])
        self.assertEqual(self.rows("search-log.csv")[0]["timestamp"], "2026-05-04")


class TestOnePageTwice(Import):
    def lead(self, ident: str, link: str, title: str = "Birth act 12, Ada Mill", **data) -> list[list[str]]:
        fields = {key: data.pop(key) for key in ("names_as_written", "record_date", "archival_reference", "summary") if key in data}
        return self.found(self.load(items=[{"id": ident, "source_title": title, "source_url_or_path": link, **fields}], coverage=DONE, **data))

    def found(self, out: dict) -> list[list[str]]:
        return [entry["repeats"] for entry in out["possible_repeats"]]

    def mill(self, ident: str = "FICT-123", link: str = f"{ARK}FICT-123") -> list[list[str]]:
        return self.found(self.fs({"rid": ident, "record": {"persons": {"p": {"names": ["Ada Mill"], "ark": "ark:/61903/1:1:" + ident}}, "browser_url": link}}))

    def test_two_tools_find_one_record(self) -> None:
        """Q1834"""
        for link in (f"{ARK}FICT-123", "http://familysearch.org/en/ark:/61903/1:1:fict-123?lang=pl&cid=fs_copy", "ark:/61903/1:1:FICT-123"):
            with self.subTest(link=link):
                self.setUp()
                self.assertEqual(self.lead("ada", link, "Ada Mill", source_or_domain="familysearch.org"), [])
                self.assertEqual(self.mill(), [["A-0001"]])
                self.assertEqual(len(self.rows("artifact-register.csv")), 2)
                self.assertEqual(self.found(leads.register(self.case, self.export, "Find Ada")), [])
        self.assertEqual(self.lead("ada-b", f"{ARK}FICT-123", "Another title"), [["A-0001", "A-0002"]])

    def test_two_spellings_of_one_link(self) -> None:
        """Q1834"""
        self.assertEqual(self.lead("ada-1", f"{PAGE}?utm_source=chatgpt.com"), [])
        self.assertEqual(self.lead("mill-a", "http://www.archive.example.org/b/12/"), [["A-0001"]])
        self.assertEqual(self.lead("mill-b", "HTTPS://Archive.Example.org:443/b/12?gclid=7#:~:text=Mill", "birth act 12,  Ada MILL", source_or_domain="Another tool"), [["A-0001", "A-0002"]])
        # A corrected reading of a known lead names each earlier row once.
        self.assertEqual(self.lead("mill-b", PAGE, summary="read again"), [["A-0001", "A-0002", "A-0003"]])

    def test_row_that_a_person_added(self) -> None:
        """Q1834"""
        self.write("artifact-register.csv", dict(artifact_id="A-0004", source_title="Birth act 12, Ada Mill", source_url_or_path=PAGE, status="verified"),
                   dict(artifact_id="A-0005", source_title="A scan", source_url_or_path="photos/scan.jpg"), dict(artifact_id="A-0006", source_url_or_path="http://[broken"))
        self.assertEqual(self.lead("ada", PAGE + "/"), [["A-0004"]])

    def test_other_records_stay_quiet(self) -> None:
        """Q1834"""
        self.lead("ada", f"{ARK}FICT-123", "Ada Mill", source_or_domain="familysearch.org")
        self.assertEqual(self.mill("FICT-124", f"{ARK}FICT-124"), [])
        self.assertEqual(self.mill("FICT-125", ""), [])
        self.assertEqual(self.mill("FICT-126", "https://www.familysearch.org/ark:/61903/3:1:FICT-123"), [])
        for number, (first, second) in enumerate(((f"{PAGE}?id=12", f"{PAGE}?id=13"), (f"{PAGE}?cid=12", f"{PAGE}?cid=13"), (f"{PAGE}#/act/12", f"{PAGE}#/act/13"), (f"{PAGE}/A", f"{PAGE}/a"),
                                                  ("https://archive.example.org/", "https://archive.example.org"), ("scans/12.jpg", "scans/12.jpg"), ("", ""),
                                                  ("https://archive.example.org:8080/b", "https://archive.example.org/b"), ("http://[broken", "http://[broken"))):
            with self.subTest(first=first):
                self.assertEqual((self.lead("ada-a", first, f"Act {number}"), self.lead("mill-b", second, f"Act {number}")), ([], []))

    def test_several_records_on_one_page(self) -> None:
        """Q1834"""
        page = [{"id": str(n), "source_title": "Birth register 1879", "source_url_or_path": PAGE} for n in range(1, 30)]
        self.assertEqual(self.found(self.load(items=page, coverage=DONE)), [])
        named = [{"id": f"mill-{name}", "source_title": "Birth register 1880", "source_url_or_path": PAGE, field: value} for name, field, value in
                 (("a", "names_as_written", "Ada Mill"), ("b", "names_as_written", "Jan Mill"), ("c", "archival_reference", "act 12"))]
        named.append({**named[2], "id": "mill-d", "archival_reference": "act 13", "names_as_written": "Ewa Mill"})
        self.assertEqual(self.found(self.load(items=named, coverage=DONE)), [["A-0030", "A-0031"]])  # Row c gives no name, so it can be a or b.
        self.assertEqual(self.lead("mill-e", PAGE, "Birth act 13"), [])

    def test_number_and_damaged_snapshot(self) -> None:
        """Q1834"""
        self.assertEqual(self.lead("7", PAGE), [])
        self.assertEqual(self.lead("row 7", f"{PAGE}/"), [["A-0001"]])
        self.assertEqual(self.lead("8", f"{PAGE}/"), [])
        for path in self.case.glob("sources/manual/*.json"):
            path.write_text("[1]", encoding="utf-8")
        self.assertEqual(self.lead("9", PAGE), [["A-0001", "A-0002", "A-0003"]])

    def test_many_leads_on_one_page_stay_fast(self) -> None:
        """Q1834"""
        start = time.process_time()
        out = self.load(items=[{"id": f"x-{n}-y", "source_title": "Birth register", "source_url_or_path": PAGE} for n in range(1500)], coverage=DONE)
        self.assertLess(time.process_time() - start, 8)
        self.assertEqual((len(out["possible_repeats"][-1]["repeats"]), out["possible_repeats"][-1]["more_repeats"]), (20, True))
        for unit in ("a", "?", "&", "utm_a=1&", "/", "#", ":~:", "ark:/61903/1:1:", "%25", "."):
            start = time.process_time()
            for text in (unit * 30_000, "https://familysearch.org/" + unit * 30_000, "www.a.example/" + unit * 30_000):
                leads.page_link(text)
            self.assertLess(time.process_time() - start, 2, unit)

    def test_long_ids_that_end_in_other_numbers(self) -> None:
        """Q1834"""
        def acts(*ids: str) -> list[list[str]]:
            self.setUp()
            return self.found(self.load(items=[{"id": ident, "source_title": "Births 1879", "source_url_or_path": PAGE, "summary": f"Child {n}"} for n, ident in enumerate(ids)], coverage=DONE))

        for ids in (("births-1879-act-12", "births-1879-act-13"), ("1872-16", "1872-17"), ("births-1879-act-12", "act 13"), ("urodzenia_1879_akt_12.", "urodzenia_1879_akt_13."),
                    ("\u0430\u043a\u0442-1879-12", "\u0430\u043a\u0442-1879-13")):
            with self.subTest(ids=ids):
                self.assertEqual(acts(*ids), [])
        for ids in (("births-1879-act-12", "12"), ("births-1879-act-012", "act 12"), ("births-1879-act-12", "mill-birth"), ("roe-birth", "lee-birth")):
            with self.subTest(ids=ids):
                self.assertEqual(acts(*ids), [["A-0001"]])

    def test_groups_give_the_same_pairs_as_each_comparison(self) -> None:
        """Q1834"""
        fields = ("names_as_written", "record_date", "archival_reference")
        values = [(name, date, act, ident, source) for name in ("Ada Mill", "MILL, Ada", "Jan Roe", "") for date in ("1872", "") for act in ("act 1", "act 2", "") for ident in ("a", "x-1", "x-2")
                  for source in ("", "manual", "gwar")]
        pages, seen = leads.Pages(self.case), []
        for n, (*details, ident, source) in enumerate(values * 2):
            row = {"artifact_id": f"A-{n}", "source_title": "Births", "source_url_or_path": PAGE, "access_notes": f"snapshot=sources/{source}/{n:016x}.json" if source else "", **dict(zip(fields, details))}
            now = ([sorted(detail.lower().replace(",", "").split()) for detail in details], ident[2:] if source == "manual" else "", source)
            wanted = [old for old, (words, number, other) in seen if (source != other or source == "manual") and not (number and now[1] and number != now[1] and not (all(words) and words == now[0]))
                      and not any(a and b and a != b for a, b in zip(words, now[0]))]
            self.assertEqual(pages.repeats(pages.add(row, ident)), wanted[:21], (n, now))
            seen.append((f"A-{n}", now))

    def test_random_imports_give_the_same_pairs_as_each_comparison(self) -> None:
        """Q1834"""
        chance = random.Random(19)
        fields = {"names_as_written": ("", "", "Ada Mill", "Jan Roe"), "record_date": ("", "", "1872", "1873"), "archival_reference": ("", "", "file 3", "file 4")}
        repeats = 0
        for turn in range(2_000):
            pages, seen = leads.Pages(self.case), []
            for n in range(chance.randint(2, 8)):
                number, year = chance.choice(("", "3", "12", "13")), chance.choice(("", "1879", "1880"))
                ident = f"act {number}/{year}" if number and year else f"act {number}" if number else "mill"
                details = [chance.choice(values) for values in fields.values()]
                row = {"artifact_id": f"A-{n}", "source_title": "Births", "source_url_or_path": PAGE, "access_notes": f"snapshot=sources/manual/{n:016x}.json", **dict(zip(fields, details))}
                wanted = [old for old, words, act, when in seen if not any(a and b and a != b for a, b in zip(words, details))
                          and (all(details) and words == details or not (act and number) or act == number and not (when and year and number and when != year))]
                self.assertEqual(pages.repeats(pages.add(row, ident)), wanted, (turn, n, ident, details, seen))
                repeats += len(wanted)
                seen.append((f"A-{n}", details, number, year if number else ""))
        self.assertGreater(repeats, 1_000)

    def test_page_with_a_named_and_a_bare_lead(self) -> None:
        """Q1834, this import stopped with an error"""
        for one, two in (({"names_as_written": "Ada Mill"}, {}), ({}, {"names_as_written": "Ada Mill"})):
            second = {"names_as_written": "", **two}
            self.assertFalse(self.pair("act 12", "act 13", second, **one))
            self.assertTrue(self.pair("act 12", "no 12", second, **one))

    def test_time_grows_with_the_rows(self) -> None:
        """Q1834"""
        for shape in ({"names_as_written": "Jan N{}", "id": "x-{}-y"}, {"id": "act {}"}, {"names_as_written": "Jan N{}", "record_date": "{}", "id": "births-1879-act-{}"}):
            pages, start = leads.Pages(self.case), time.process_time()
            for n in range(20_000):
                row = {key: value.format(n) for key, value in shape.items()}
                row.update(artifact_id=f"A-{n}", source_title="Births 1879", source_url_or_path=PAGE, access_notes=f"snapshot=sources/manual/{n:016x}.json")
                self.assertEqual(pages.repeats(pages.add(row, row["id"])), [])
            self.assertLess(time.process_time() - start, 10)

    def pair(self, one: str, two: str, more: dict = {}, **details) -> bool:
        self.setUp()
        items = [{"id": ident, "source_title": "Births 1879", "source_url_or_path": PAGE, **details, **extra} for ident, extra in ((one, {}), (two, more))]
        return bool(self.found(self.load(items=items, coverage=DONE)))

    def test_number_before_a_year(self) -> None:
        """Q1834"""
        for one, two in (("12/1879", "13/1879"), ("act-12-1879", "act-13-1879"), ("12/1879", "12/1880"), ("vol-3-act-1612", "vol-3-act-1613"), ("vol-3-act-1612", "act 3"), ("births-1879-act-1612", "1879")):
            with self.subTest(one=one, two=two):
                self.assertFalse(self.pair(one, two))
        for one, two in (("12/1879", "act 12"), ("act-12-1879", "births-1879-act-12"), ("births-1879-act-1612", "act 1612")):
            with self.subTest(one=one, two=two):
                self.assertTrue(self.pair(one, two))

    def test_equal_details_count_more_than_the_id(self) -> None:
        """Q1834"""
        full = {"names_as_written": "Ada Mill", "record_date": "1879-01-13", "archival_reference": "file 3, act 12"}
        self.assertTrue(self.pair("births-1879-act-12", "ada-mill-1879", **full))
        # Namesakes of one day: other act numbers, or no call number that shows one record.
        self.assertFalse(self.pair("births-1879-act-12", "births-1879-act-13", {"archival_reference": "file 3, act 13"}, **full))
        self.assertFalse(self.pair("births-1879-act-12", "births-1879-act-13", **{**full, "archival_reference": ""}))

    def test_saved_rows_of_other_pages_are_not_read(self) -> None:
        """Q1834"""
        self.load(items=[{"id": f"act {n}", "source_title": "Births 1879", "source_url_or_path": PAGE} for n in range(5)], coverage=DONE)
        with mock.patch.object(leads.Pages, "place", side_effect=AssertionError):
            self.assertEqual(self.lead("ada", "https://archive.example.org/b/99"), [])
