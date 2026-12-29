"""Guide changes of the seventeenth review."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def guide(name):
    return (ROOT / "references" / name).read_text(encoding="utf-8")


class TestGuidesRound17(unittest.TestCase):
    def test_example_goals_come_after_the_first_step(self):
        """Q1620"""
        start = (ROOT / "SKILL.md").read_text(encoding="utf-8").split("## Give the answer first")[1].split("\n## ")[0]
        line, = [row for row in start.splitlines() if "no goal" in row]
        self.assertLess(line.index("first useful step"), line.index("three or four goals"))
        self.assertIn("One question, no form", line)

    def test_checkpoint_has_four_parts(self):
        """Q1621"""
        text = guide("search-validation-and-continuity.md").split("### Resuming cleanly after a break")[1].split("\n### ")[0]
        for part in ("new", "confirmed", "corrected", "open"):
            self.assertIn(f"**{part}**", text)
        self.assertIn("the old value, the new value and the reason", text)

    def test_leads_are_ordered_by_what_they_settle(self):
        """Q1622"""
        plan = guide("research-strategy-and-citations.md").split("## 1. Research Plan")[1].split("\n## ")[0]
        self.assertIn("name for each one the question that it can settle and what it costs", plan)

    def test_familysearch_server_needs_an_approved_app(self):
        """Q1626"""
        first = guide("familysearch-and-mcp.md").split("## 1.")[1].split("\n## ")[0]
        self.assertIn("developers.familysearch.org/main/docs/compatibility-review-process", first)
        self.assertIn("asks for the FamilySearch password", first)
        self.assertIn("into an AI system", first)

    def test_egypt_names_the_montefiore_censuses(self):
        """Q999"""
        row, = [line for line in guide("africa-sources.md").splitlines() if "Montefiore" in line]
        self.assertIn("Egypt", row)
        self.assertIn("](asia-sources.md#", row)

    def test_scenario_for_an_ancestor_from_online_trees(self):
        """Q1630"""
        import sys
        sys.path.insert(0, str(ROOT))
        from evals.compare import load_scenarios
        case, = load_scenarios(ROOT / "evals", ["34"])
        self.assertIn("three trees do not count as three sources", " ".join(case.must))


if __name__ == "__main__":
    unittest.main()
