"""Synthetic checks for transcription locations and fuzzy search equivalence."""
from __future__ import annotations

import io
import itertools
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import htr_search as htr


def reference_distance(pattern: str, text: str) -> int:
    """Original dynamic program with a free text prefix and suffix."""
    prev = [0] * (len(text) + 1)
    for i, pc in enumerate(pattern, 1):
        curr = [i] + [0] * len(text)
        for j, tc in enumerate(text, 1):
            curr[j] = min(prev[j - 1] + (pc != tc), prev[j] + 1, curr[j - 1] + 1)
        prev = curr
    return min(prev)


class TestSubstringDistance(unittest.TestCase):
    def test_short_strings_and_empty_inputs(self) -> None:
        words = ["".join(w) for n in range(7) for w in itertools.product("ab", repeat=n)]
        for pattern in words:
            for text in words:
                self.assertEqual(htr.substring_distance(pattern, text), reference_distance(pattern, text), (pattern, text))

    def test_long_patterns_and_mixed_scripts(self) -> None:
        for length in (30, 31, 63, 64, 65, 130):
            pattern = "łѣ" * (length // 2) + "ъ" * (length % 2)
            for middle in ("", "я", "łѣ"):
                text = "prefix" + pattern[:25] + middle + pattern[26:] + "suffix"
                self.assertEqual(htr.substring_distance(pattern, text), reference_distance(pattern, text))


class TestTranscriptionLocations(unittest.TestCase):
    def run_search(self, path: Path, *args: str) -> str:
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(htr.main([str(path), *args]), 0)
        return out.getvalue()

    def test_best_score_then_first_tie(self) -> None:
        lines = [["Kolter"], ["Kilter"], ["Kol-", "other"], ["ner"]]
        self.assertEqual(htr.searchable(lines, False), [
            ("kolter", "Kolter"), ("kilter", "Kilter"), ("kol", "Kol-"),
            ("other", "other"), ("ner", "ner"), ("kolner", "Kol- | ner"),
        ])
        terms = htr.parse_terms(["Kalter", "Kolner"])
        hit = htr.search_page("page", lines, terms, 1)
        self.assertEqual(hit.terms, {"Kalter": (1, "Kolter"), "Kolner": (0, "Kol- | ner")})
        self.assertEqual(hit.locations, {"Kalter": (1,), "Kolner": (3, 4)})
        self.assertEqual(hit.score, (2, -1))

    def test_json_variants_and_wrapped_lines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.json"
            path.write_text(json.dumps(["", {"text": "Other", "alt": "Ada"},
                                        {"text": "Hidden", "alt": "Łu-"}, " ", "kasz"]), encoding="utf-8")
            args = ("--term", "Ada", "--term", "Luke|Lukasz", "--json-field", "text", "--json-field", "alt")
            plain = json.loads(self.run_search(path, *args, "--json"))
            located = json.loads(self.run_search(path, *args, "--json", "--locations"))
            self.assertNotIn("Hidden", str(located))
            self.assertIn("nonempty transcription lines", located.pop("location_note"))
            terms = located["matches"][0]["terms"]
            self.assertEqual(terms["Ada"].pop("transcription_lines"), [1])
            self.assertEqual(terms["Luke"].pop("transcription_lines"), [2, 3])
            self.assertEqual(terms["Luke"], {"edits": 0, "line": "Łu- | kasz"})
            self.assertEqual(plain, located)

    def test_page_and_alto_skip_empty_lines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for root, content in (
                ("PcGts", "<TextEquiv><Unicode>Other</Unicode></TextEquiv>"
                          "<TextEquiv><Unicode>Anna</Unicode></TextEquiv>"),
                ("alto", '<String CONTENT="Anna"/>'),
            ):
                path = Path(tmp) / f"{root}.xml"
                path.write_text(f"<{root}><Page><TextLine/><TextLine>{content}</TextLine></Page></{root}>", encoding="utf-8")
            result = json.loads(self.run_search(Path(tmp), "--term", "Anna", "--locations", "--json"))
            self.assertEqual(result["pages_matched"], 2)
            for match in result["matches"]:
                self.assertEqual(match["terms"]["Anna"]["transcription_lines"], [1])

    def test_text_default_locations_and_zero_hits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.txt"
            path.write_text("   \nHidden\n\nИван Пет-\nровъ\n", encoding="utf-8")
            args = ("--term", "Иван", "--term", "Петров")
            plain = self.run_search(path, *args)
            self.assertIn("Иван [edits=0] 'Иван Пет-'", plain)
            self.assertNotIn("[lines=", plain)
            located = self.run_search(path, *args, "--locations")
            self.assertIn("nonempty transcription lines", located)
            self.assertIn("Иван [edits=0] [lines=2]", located)
            self.assertIn("Петров [edits=0] [lines=2-3]", located)
            empty = self.run_search(path, "--term", "Anna", "--locations")
            self.assertIn("Zero matches never proves absence.", empty)
            self.assertNotIn("[lines=", empty)
            self.assertNotIn("Hidden", empty)
