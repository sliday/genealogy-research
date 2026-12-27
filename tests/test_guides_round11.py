import unittest
from pathlib import Path

REFERENCES = Path(__file__).resolve().parents[1] / "references"


def lines(name: str, word: str) -> list[str]:
    return [line for line in (REFERENCES / name).read_text(encoding="utf-8").splitlines() if word in line]


class TestGuidesRound11(unittest.TestCase):
    def test_a_swedish_household_roll_covers_several_years(self):
        """Q1086"""
        tip, = lines("nordic-baltic-sources.md", "(husförhörslängder)")
        self.assertNotIn("annually", tip)
        self.assertIn("several years", tip)
        self.assertIn("next book", tip)

    def test_italian_civil_registration_dates(self):
        """Q994"""
        tip, = lines("italy-spain-portugal-sources.md", "- Civil registration:")
        for part in ("1809", "Sicily 1820", "1815", "Veneto on 1 September 1871", "Rome 1870 or 1871", "1866"):
            self.assertIn(part, tip)

    def test_the_tree_check_lists_exact_duplicates(self):
        """Q1088"""
        text = "\n".join(lines("dating-estimation-and-kin-terms.md", "`possible_duplicates`"))
        self.assertIn("one name and one full birth date", text)


if __name__ == "__main__":
    unittest.main()
