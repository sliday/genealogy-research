"""Check the guide changes of the fourteenth review."""
import re

from scripts import gedcom_check
from tests.test_evidence_audit_round12 import Case
from tests.test_guides_round13 import guide, line_with


class TestGuides(Case):
    def test_guides_name_the_age_lists(self):
        """Q1391"""
        line = line_with(guide("dating-estimation-and-kin-terms.md"), "possible_duplicates", "chronology_warnings")
        self.assertIn("`age_review` lists a spouse under 15 and a life over 105 years", line)
        self.assertNotRegex(line, "Check near birth dates, very young")
        tree = self.case / "tree.ged"
        tree.write_text("0 HEAD\n1 GEDC\n2 VERS 5.5.1\n0 TRLR\n", encoding="utf-8")
        report = gedcom_check.analyze(tree, 110)
        top = guide("gedcom-enrichment-workflow.md").split("Read these lists at the top level too:")[1]
        for name in ("age_review", "parent_age_review", "children_to_find"):
            self.assertIn(f"`{name}`", top)
            self.assertIn(name, report)

    def test_galician_calendar_gap(self):
        """Q1392"""
        line = line_with(guide("ex-ussr-sources-and-regions.md"), "Habsburg sovereignty")
        self.assertRegex(line, r"11 days \(until February 1800\), 12 days \(until February 1900\) or 13 days")
        self.assertIn("(common-pitfalls.md)", line)

    def test_pedigree_values_of_both_versions(self):
        """Q829"""
        line = line_with(guide("gedcom-enrichment-workflow.md"), "keep the link type")
        self.assertRegex(line, r"`2 PEDI adopted` or `2 PEDI foster`.*in 7\.0, `2 PEDI ADOPTED` or `2 PEDI FOSTER`")

    def test_search_of_a_lost_register(self):
        """Q890"""
        line = line_with(guide("vault-templates.md"), "- `blocked`:")
        self.assertRegex(line, "register that the archive reports lost")
        named = set(re.findall(r"`(blocker|next_step|filters)`", line))
        self.assertEqual(named, {"blocker", "next_step"})
        self.write("search-log.csv", dict(
            search_id="S-1", query="baptisms", source_or_domain="Archive", filters="parish Lipy, 1801-1830", result_status="blocked",
            blocker="register 1801-1830 lost in 1944, letter A-7", next_step="ask for the bishop's copy"))
        self.quiet()


del Case
