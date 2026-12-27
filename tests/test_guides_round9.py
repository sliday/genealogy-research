"""Keep the guide rules of the ninth review in step with each other."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def guide(name: str) -> str:
    return (ROOT / "references" / name).read_text(encoding="utf-8")


class TestGuides(unittest.TestCase):
    def test_british_census_gaps(self):
        """Q895"""
        text = guide("uk-ireland-local-sources.md")
        census = text[text.index("- Census: every 10 years"):].split("\n- Many Irish")[0]
        for fact in ("1931", "1941", "1921", "1939 Register", "Scotland"):
            self.assertIn(fact, census)

    def test_children_counts_in_censuses(self):
        """Q892"""
        text = guide("research-strategy-and-citations.md")
        for fact in ("1900", "1910", "1911", "all her marriages", "present marriage"):
            self.assertIn(fact, text)
        for name in ("north-america-sources.md", "uk-ireland-local-sources.md"):
            self.assertIn("research-strategy-and-citations.md#children-counted-in-a-census", guide(name))

    def test_one_rule_for_proven(self):
        """Q896"""
        rule = re.compile(r"two\s+independent (?:chains|`independence_group`s).{0,120}indirect proof", re.S)
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        for text in (skill, guide("evidence-and-identity-protocol.md"), guide("common-pitfalls.md")):
            self.assertRegex(text, rule)
        self.assertNotIn("no mechanical source-count minimum", guide("common-pitfalls.md"))

    def test_smart_search_readings(self):
        """Q891"""
        line = next(row for row in guide("unindexed-scans-and-paleography.md").splitlines() if "Smart Search" in row)
        for fact in ("before recognition", "export", "edit"):
            self.assertIn(fact, line)

    def test_box_uses_the_chosen_half(self):
        """Q871"""
        self.assertRegex(guide("unindexed-scans-and-paleography.md"), r"With `--half`, the box .{0,80}half")

    def test_no_automation_advice_for_manual_services(self):
        """Q897"""
        self.assertRegex(guide("source-access-catalog.md"), r"(?s)Skanoteka.{0,300}Manual")
        self.assertNotIn("automated browsers", guide("poland-sources.md"))

    def test_shared_tree_history(self):
        """Q893"""
        self.assertIn("Latest Changes", guide("familysearch-and-mcp.md"))

    def test_machine_transcript_of_an_interview(self):
        """Q894"""
        line = next(row for row in guide("archive-requests-interviews-photos.md").splitlines() if "**Check a machine transcript**" in row)
        for fact in ("length of the recording", "repeated", "time mark"):
            self.assertIn(fact, line)

    def test_polish_and_latin_names(self):
        """Q725, Q726"""
        text = guide("naming-conventions.md")
        for form in ("| Adalbertus | Wojciech", "Adalberti", "Joannis", "Zarębina", "Zarębianka"):
            self.assertIn(form, text)

    def test_approximate_death_year(self):
        """Q739"""
        text = guide("vault-templates.md")
        self.assertIn("~1945", text)
        self.assertNotRegex(text, r"(?m)^death_year: 1945\s*$")

    def test_fields_of_a_verified_lead(self):
        """Q756"""
        text = guide("vault-templates.md")
        part = text[text.index("When a lead becomes a verified record"):][:1500]
        for field in ("status", "directness", "originality", "provenance_level", "independence_group", "sha256"):
            self.assertIn(f"`{field}`", part)

    def test_age_example_follows_the_table(self):
        """Q763"""
        text = guide("common-pitfalls.md")
        self.assertIn("1846", text[text.index('"Age 60"'):][:250])
        self.assertIn("1851", text[text.index('"Age 60"'):][:250])


if __name__ == "__main__":
    unittest.main()
