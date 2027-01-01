"""Method guide changes of the twenty-second review. All cases are fictional."""

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_guides_round20 import GuideCase, guide, section

ROOT = Path(__file__).resolve().parents[1]
CONTINUITY = "search-validation-and-continuity.md"
ONLINE = "online-tree-updates.md"
VAULT = "vault-templates.md"
TREE = "gedcom-enrichment-workflow.md"
CATALOG = "gedcom-tools-catalog.md"
PRIVACY = "evidence-and-identity-protocol.md"
PICTURES = "family-tree-pictures.md"
SKILL = (ROOT / "SKILL.md").read_text(encoding="utf-8")


def run(name, *args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / name), *args], capture_output=True, text=True, encoding="utf-8")


class TestTreeChanges(GuideCase):
    """The flow: save the answers once, collect rows, read on, ask once, do all rows of the yes."""

    def setUp(self):
        self.batch = section(guide(ONLINE), "## Get approval for each batch")
        self.stop = section(guide(CONTINUITY), "### Set a stop point and find a year")

    def test_a_find_waits_as_a_planned_row(self):
        """Q2064"""
        scans = self.one(SKILL, "- **Scans:**")
        reasons = re.search(r"stop earlier only for ([^.]*)\.", scans).group(1)
        self.need(reasons, "a login or CAPTCHA", "a cost", "a real fork", "a failed save")
        self.assertNotRegex(reasons, "upload|message|relationship")
        self.need(scans, "upload, message or relationship change", "`online-changes.md` as `planned`", "ask once at the stop point")
        self.need(self.stop, "upload, message or relationship change", "(online-tree-updates.md#get-approval-for-each-batch) as `planned`", "needs a yes before you make it",
                  "does not stop the read")
        self.need(SKILL, "Get explicit approval before uploads, private disclosures or correspondence.",
                  "Get approval for relationship changes, merges, deletions and conflict resolutions.")

    def test_one_yes_covers_the_rows_that_the_user_saw(self):
        """Q2065"""
        row = self.one(self.batch, "| Image |")
        self.assertRegex(row, r"archive, code \S+, .*CC BY-SA 4\.0 \| planned \|$")
        self.need(self.batch, "one question", "Each fact, image upload, merge, deletion and message has its own row", "A yes covers these rows only, uploads included",
                  "did not see in a row needs a new yes", "uploads yourself", "the rule of the archive")
        self.assertNotIn("needs its own yes", guide(ONLINE))
        self.assertNotIn("needs its own approval", guide(ONLINE))
        self.assertEqual({line.count("|") for line in self.batch.splitlines() if line.startswith("|")}, {8})

    def test_first_profile_makes_no_second_stop(self):
        """Q2066"""
        line = self.one(section(guide(ONLINE), "## Change one person at a time"), "first batch of a tree")
        self.need(line, "read it back", "one line", "without a question", "stop the batch", "Later batches")

    def test_answers_about_the_tree_are_saved_once(self):
        """Q2067"""
        first = section(guide(ONLINE), "## Before the first change")
        self.need(first, "at the top of `online-changes.md`", "do not ask for them again", "three months", "A second tree gets its own lines", "backup before each batch")
        head = self.batch[:self.batch.index("| Time |")]
        self.need(head, "- Tree: ", "- Role of the user: ", "- Who can see it: ", "- Terms read: ")

    def test_living_people_stay_out_of_a_public_tree(self):
        part = section(guide(ONLINE), "## Living people")
        self.need(part, "may be living, into a public tree", "without that person's consent", "The user's request is not that consent")

    def test_portuguese_rules_stand_in_one_guide(self):
        """Q2139, Q2140"""
        upload, reuse = section(guide(ONLINE), "## Upload a register image"), section(guide("portugal-parish-records.md"), "## Reuse of images")
        self.need(self.one(upload, "| Portugal |"), "(portugal-parish-records.md#reuse-of-images)")
        self.assertNotRegex(upload, "Braga|Digitarq|creativecommons")
        self.need(self.one(upload, "| Any other archive, or no rule found |"), "Ask the archive first")
        self.need(upload, "Ancestry", "share-alike")
        self.assertNotIn("Ancestry", reuse)
        self.assertNotIn("user decides and uploads", reuse)
        self.need(reuse, "The user's approval does not replace it", "Upload only with written permission", "(online-tree-updates.md#upload-a-register-image)",
                  "creativecommons.org/licenses/by-sa/4.0/", "dglab.gov.pt/area-arquivos", "Guimarães, Lamego")


class TestLessAsking(GuideCase):
    def test_the_agreed_step_follows_in_the_same_turn(self):
        """Q2068"""
        stop = section(guide(CONTINUITY), "### Set a stop point and find a year")
        self.need(stop, "in the same turn if it is reading or drafting", "End the turn only for a yes, a login or money", "such as an upload", "The next book gets its own limit",
                  "the pages read, the finds, the odds", "`--next \"search finished\"`")
        self.need(section(guide(CONTINUITY), "### Resuming cleanly after a break"), "can end the turn only for a yes, a login or money")

    def test_a_given_file_may_be_read(self):
        """Q2103"""
        gate = section(guide(CATALOG), "## Privacy gate")
        self.need(gate, "Read a file that the user gave or named for this task at once", "Ask before you open another", "Upload the file nowhere without their approval.")
        self.assertNotIn("Ask the person first", gate)

    def test_long_report_goes_on_after_the_sample(self):
        """Q2136"""
        self.need(self.one(SKILL, "- **Reports:**"), "for a long one", "one sample page in chat", "and go on", "unless asked to wait")

    def test_init_writes_the_intake_file(self):
        """Q2141"""
        text = guide(VAULT)
        self.need(section(text, "### `case-intake.yaml` (Scope, Privacy & Authorization)"), "`evidence_audit.py --init --case-dir CASE_DIR` writes this file", "Ask nothing for it")
        self.assertNotIn("paid_sources_allowed", text)
        self.need(text, "# Research State: [Family / Case]", "## Resume Point")
        with tempfile.TemporaryDirectory() as folder:
            case = Path(folder, "case")
            self.assertEqual(run("evidence_audit.py", "--init", "--case-dir", str(case)).returncode, 0)
            self.need((case / "case-intake.yaml").read_text(encoding="utf-8"), "research_question:", "paid_sources_allowed: false", "redact_living_people_in_shared_report: true")

    def test_plan_stands_in_the_session_sheet(self):
        """Q2142"""
        line = self.one(guide("research-strategy-and-citations.md"), "record the plan")
        self.need(line, "`Verification Queue`", "`research-state.md`", "already has a `PROCESS.md`")
        self.need(self.one(guide(CONTINUITY), "**Read current files"), "(`research-state.md`, or an older `PROCESS.md`)")
        self.need(section(guide(VAULT), "## PROCESS.md Template"), "Optional")


class TestFacts(GuideCase):
    def test_two_records_alone_are_not_proof(self):
        """Q2120"""
        text = guide(VAULT)
        self.need(self.one(text, "An index and its register image are one source."), "needed for Proven, not enough", "(../SKILL.md#apply-the-genealogical-proof-standard)")
        self.need(self.one(text, "| X is son of Y |"), "no open conflict", "written conclusion")
        self.assertIn("\n## Apply the Genealogical Proof Standard\n", SKILL)

    def test_image_of_the_poster_on_a_mac(self):
        """Q2135"""
        part = section(guide(PICTURES), "## Draw the ancestors of one person")
        self.need(part, "build_pdf.py --html fan.html\nsips -s format png -Z 2546 fan.pdf --out fan.png", "--window-size=", "Linux or Windows")
        self.assertNotIn("/Applications/", guide(PICTURES))

    def test_new_behaviour_of_the_scripts(self):
        for name in (TREE, CATALOG, PRIVACY):
            self.assertNotRegex(guide(name), r"--privacy-years|default (?:is|of) 100", name)
            self.assertIn("gedcom_check.py", guide(name))
        self.need(" ".join(run("gedcom_check.py", "--help").stdout.split()), "default 110 years")
        self.need(self.one(guide(PICTURES), "`--family-copy`"), "if nobody changed", "`--check-only`", "older", "privacy notes")
        self.need(self.one(guide(VAULT), "Cite artifact and claim IDs there"), "contact details", "private links", "birth date of a living person")

    def test_skill_does_not_grow(self):
        self.assertLessEqual(len(SKILL.encode("utf-8")), 15629)


if __name__ == "__main__":
    unittest.main()
