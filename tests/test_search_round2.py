"""Synthetic cases for search limits, line wraps and ranking."""
import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from scripts import htr_search as htr


class TestTermLimits(unittest.TestCase):
    def usage_error(self, *args: str) -> str:
        with patch.object(htr, "collect_files") as collect:
            with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit) as exc:
                    htr.main(["pages", *args, "--json"])
            self.assertEqual(exc.exception.code, 2)
            self.assertEqual(out.getvalue(), "")
            collect.assert_not_called()
        return err.getvalue()

    def test_short_variants_suggest_only_usable_spellings(self) -> None:
        for value in ("Li|Lee", "Lee|Li", "Lee|Li|L."):
            message = self.usage_error("--term", value)
            self.assertIn("'Li'", message)
            self.assertIn("--term 'Lee'", message)
        message = self.usage_error("--term", "J.-K.")
        self.assertIn("'J.-K.'", message)
        self.assertIn("three letters", message)
        self.assertNotIn("Try --term", message)

    def test_limit_applies_to_each_stem_before_opening_pages(self) -> None:
        for limit in ("4", "5"):
            error = self.usage_error("--term", "Kowalski|Adam", "--max-edits", limit)
            self.assertIn("below 4", error)
            self.assertIn("adam", error)
        error = self.usage_error("--term", "Kowalski", "--max-edits", "7")
        self.assertIn("kowalsk", error)
        self.assertIn("below 7", error)

    def test_empty_normalized_line_never_matches(self) -> None:
        terms = htr.parse_terms(["Adam"])
        for limit in (-1, 4, 5):
            with self.assertRaises(ValueError):
                htr.search_page("A", [["油"]], terms, limit)
        hit = htr.search_page("A", [["油"], ["A"]], terms, 3)
        self.assertEqual(hit.terms, {"Adam": (3, "A")})


class TestSearchPasses(unittest.TestCase):
    def test_wraps_keep_the_source_character_and_span(self) -> None:
        for hyphen in ("\u00ad", "\u2011"):
            raw = f"Kowal{hyphen}"
            hit = htr.search_page("A", [[raw], ["ski"]], htr.parse_terms(["Kowalski"]), 0)
            self.assertEqual(hit.terms, {"Kowalski": (0, f"{raw} | ski")})
            self.assertEqual(hit.locations, {"Kowalski": (1, 2)})

    def test_late_exact_match_skips_distance_for_all_variants(self) -> None:
        terms = htr.parse_terms(["Robert|Thomas|Томас"])
        lines = [["Robart"], ["Томас"], ["Thomas"], ["Thomas Jones"]]
        with patch.object(htr, "substring_distance") as distance:
            hit = htr.search_page("A", lines, terms, None)
            distance.assert_not_called()
        self.assertEqual(hit.terms, {"Robert": (0, "Thomas")})
        self.assertEqual(hit.locations, {"Robert": (3,)})

    def test_closest_fuzzy_hit_preserves_pattern_then_line_order(self) -> None:
        terms = htr.parse_terms(["Robert|Thomas"])
        lines = [["Thamas"], ["Rubart"], ["Robart"], ["Robirt"]]
        hit = htr.search_page("A", lines, terms, 2)
        self.assertEqual(hit.terms, {"Robert": (1, "Robart")})
        self.assertEqual(hit.locations, {"Robert": (3,)})
        self.assertEqual(htr.search_page("A", lines, terms, 0).terms, {})
