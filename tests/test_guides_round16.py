"""Guide changes of the sixteenth review."""
import unittest
from pathlib import Path

GUIDES = Path(__file__).resolve().parents[1] / "references"


def guide(name):
    return (GUIDES / name).read_text(encoding="utf-8")


class TestGuidesRound16(unittest.TestCase):
    def test_promotion_names_the_lead_wording(self):
        """Q1549"""
        steps = guide("vault-templates.md").split("When a lead becomes a verified record")[1].split("Then grade the claim")[0]
        for field in ("source_type", "repository_or_archive", "summary", "reliability_notes"):
            self.assertIn(f"`{field}`", steps)

    def test_duplicate_and_age_lists(self):
        """Q1520"""
        for name in ("dating-estimation-and-kin-terms.md", "gedcom-enrichment-workflow.md"):
            text = guide(name)
            self.assertIn("differ only in order, accents or old spelling", text)
            self.assertIn("a burial over 60 days after the death", text)

    def test_swedish_death_index_has_its_own_row(self):
        """Q1191"""
        rows = [line for line in guide("nordic-baltic-sources.md").splitlines() if "dödbok" in line or "slaktdata.org" in line]
        self.assertEqual(2, len(rows))
        self.assertIn("Sveriges Släktforskarförbund", rows[0])
        self.assertNotIn("slaktdata.org", rows[0])


if __name__ == "__main__":
    unittest.main()
