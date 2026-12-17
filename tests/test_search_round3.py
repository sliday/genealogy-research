"""Synthetic cases for page boundaries, transcription fallbacks and repeated text."""
import argparse
import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from scripts import htr_search as htr


class TestTermGroups(unittest.TestCase):
    def test_partial_overlap_fails_before_reading_input(self) -> None:
        with patch.object(htr, "collect_files") as collect, redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as exc:
                htr.main(["pages", "--term", "Berta", "--term", "Anna|Berta", "--min-terms", "2"])
            self.assertEqual(exc.exception.code, 2)
            self.assertIn("shares pattern 'berta'", err.getvalue())
            collect.assert_not_called()

    def test_shared_stems_and_diacritics_stay_in_one_group(self) -> None:
        for pair in (["Kowalski|Jan", "Ewa|Kowalska"], ["Łukasz", "Luke|Lukasz"], ["Иван", "Ivan|Іван"]):
            with self.subTest(pair=pair), self.assertRaises(argparse.ArgumentTypeError):
                htr.parse_terms(pair)
        terms = htr.parse_terms(["Kowalski|Kowalska", "Jan"])
        hit = htr.search_page("A", [["Jan Kowalska"]], terms, None)
        self.assertEqual(hit.score, (2, 0))


class TestPageText(unittest.TestCase):
    def read(self, body: str, root: str = "PcGts") -> list[list[str]]:
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "page.xml"
            page.write_text(f'<{root} xmlns="urn:example">{body}</{root}>', encoding="utf-8")
            return htr.read_lines(page, ["text"])

    def test_exclude_lines_outside_the_page(self) -> None:
        for root, content in (
            ("PcGts", "<TextEquiv><Unicode>Anna</Unicode></TextEquiv>"),
            ("alto", '<String CONTENT="Anna"/>'),
        ):
            line = f"<TextLine>{content}</TextLine>"
            with self.subTest(root=root):
                self.assertEqual(self.read(f"<Metadata>{line}</Metadata><Page/>", root), [])
                self.assertEqual(self.read(f"<Page>{line}</Page>", root), [["Anna"]])

    def test_use_line_unicode_before_plain_text_or_words(self) -> None:
        lines = self.read("""
            <Page>
              <TextLine>
                <TextEquiv><PlainText>Discard</PlainText></TextEquiv>
                <TextEquiv><Unicode>João</Unicode></TextEquiv>
                <TextEquiv><Unicode>Juan</Unicode></TextEquiv>
                <Word><TextEquiv><Unicode>Other</Unicode></TextEquiv></Word>
              </TextLine>
              <TextLine>
                <TextEquiv><Unicode> </Unicode><PlainText>Jane</PlainText></TextEquiv>
                <TextEquiv><PlainText>Jane</PlainText></TextEquiv>
                <Word><TextEquiv><Unicode>Other</Unicode></TextEquiv></Word>
              </TextLine>
            </Page>
        """)
        self.assertEqual(lines, [["João", "Juan"], ["Jane"]])

    def test_recover_one_reading_per_word_in_document_order(self) -> None:
        lines = self.read("""
            <Page><TextLine/><TextLine>
              <TextEquiv><Unicode/></TextEquiv>
              <Word>
                <TextEquiv><PlainText>Other</PlainText><Unicode>Łukasz</Unicode></TextEquiv>
                <TextEquiv><Unicode>Lucas</Unicode></TextEquiv>
              </Word>
              <Word><TextEquiv><PlainText>Nowak</PlainText></TextEquiv></Word>
            </TextLine></Page>
        """)
        self.assertEqual(lines, [["Łukasz Nowak"]])
        hit = htr.search_page("A", lines, htr.parse_terms(["Nowak"]), None)
        self.assertEqual(hit.locations, {"Nowak": (1,)})

    def test_do_not_join_fragments_across_a_missing_word(self) -> None:
        lines = self.read("""
            <Page><TextLine>
              <Word><TextEquiv><Unicode>An</Unicode></TextEquiv></Word>
              <Word/>
              <Word><TextEquiv><Unicode>na</Unicode></TextEquiv></Word>
            </TextLine></Page>
        """)
        self.assertEqual(lines, [["An", "na"]])
        self.assertEqual(htr.search_page("A", lines, htr.parse_terms(["Anna"]), 0).terms, {})


class TestRepeatedText(unittest.TestCase):
    def test_measure_each_normalized_line_once_and_keep_first_spelling(self) -> None:
        lines = [["unrelated"], ["Kówelzky"], ["kowelzky"], ["Unrelated!"]] * 20
        terms = htr.parse_terms(["Kowalski"])
        with patch.object(htr, "substring_distance", wraps=htr.substring_distance) as distance:
            hit = htr.search_page("A", lines, terms, 2)
            self.assertEqual(distance.call_count, 2)
        self.assertEqual(hit.terms, {"Kowalski": (2, "Kówelzky")})
        self.assertEqual(hit.locations, {"Kowalski": (2,)})

    def test_repeated_prefixes_can_wrap_to_different_words(self) -> None:
        lines = [["Fran-"], ["ces"], ["Fran-"], ["cis"]]
        hit = htr.search_page("A", lines, htr.parse_terms(["Francis"]), 0)
        self.assertEqual(hit.locations, {"Francis": (3, 4)})
