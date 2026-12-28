"""Check the guide changes of the fifteenth review."""
import re
import unittest

from scripts import htr_search
from tests.test_guides_round13 import guide, line_with


class TestGuides(unittest.TestCase):
    def test_names_without_spelling_tolerance(self):
        """Q1464"""
        line = line_with(guide("unindexed-scans-and-paleography.md"), "no spelling tolerance")
        self.assertRegex(line, r"four letters or fewer gets no spelling tolerance")
        named = re.search(r"so `([^`]+)` and `([^`]+)` count as short", line).groups()
        self.assertEqual(named, ("Łucki", "Луцкий"))
        for name in named:
            cyrillic = name == "Луцкий"
            short = htr_search.stem(htr_search.normalize_for_script(name, cyrillic), cyrillic)
            self.assertGreater(len(name), 4)
            self.assertEqual(htr_search.default_edits(short), 0)


if __name__ == "__main__":
    unittest.main()
