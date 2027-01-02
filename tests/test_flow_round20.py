"""Check that a case survives a break without more questions to the user. All cases are fictional."""
import re
import unittest

from tests.test_flow_round18 import CONTINUITY, ROOT, section
from tests.test_flow_round19 import ONLINE, VAULT, flat

PAPERS = "archive-requests-interviews-photos.md"
SHEET = "### `research-state.md` (Compact Session Continuity Sheet)"


class TestGuides(unittest.TestCase):
    def need(self, text, *parts):
        for part in parts:
            self.assertIn(part, text)

    def back(self):
        return flat(section(CONTINUITY, "### Resuming cleanly after a break"))

    def test_chat_without_a_lasting_folder(self):
        """Q1865"""
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        line = next(line for line in skill.splitlines() if line.startswith("Keep private files outside the skill."))
        self.need(line, "full path of the case folder", "Go on with the Roe case in FOLDER")
        self.assertRegex(line, r"may vanish with the chat, give no path\. Give `research-state\.md`, any `scan-log\.jsonl` .*as downloads.*ttach these next time")
        self.assertLessEqual(len(skill.encode("utf-8")), 15629)

    def test_recap_without_a_sure_finding(self):
        """Q1860"""
        text = self.back()
        self.assertNotIn("last sure finding", text)
        self.need(text, "the last finding with its grade", "possible and not sure", "no record names the person yet", "(Probable, from his baptism in 1872)")

    def test_own_question_before_the_recap(self):
        """Q1859"""
        text = self.back()
        self.assertRegex(text, r"question, a paper or a reply[^.]*, deal with that first\. Then name the next step in one sentence")
        self.need(text, "at most three sentences")

    def test_torn_page_is_not_read(self):
        """Q1864"""
        example = re.search(r"> Images 40 to 60[^>]*?61\.", self.back())[0]
        self.assertNotIn("40 to 60 read", example)
        self.need(example, "on the pages I could read", "Image 52 is torn and stays open", "39 images left")

    def test_photos_as_files(self):
        """Q1868"""
        text = flat(section(PAPERS, "### A box of papers"))
        self.need(text, "“as a file”", "can shrink", "too small to read, ask once for the original", "All four edges must show")

    def test_open_tree_changes_on_return(self):
        """Q1862"""
        text = self.back()
        self.assertRegex(text, r"`online-changes\.md` has rows marked `approved` or `saved`, name them and \[read those profiles\]\(online-tree-updates\.md#change-one-person-at-a-time\) before")
        self.need(text, "“go on”", "Otherwise do not mention the file")
        self.assertIn("## Change one person at a time\n", (ROOT / "references" / ONLINE).read_text(encoding="utf-8"))

    def test_sheet_for_small_cases(self):
        """Q1861"""
        text = flat(section(VAULT, SHEET).split("```", 1)[0])
        self.need(text, "first stop", "more than one session", "`Question`", "`Answers and Decisions`", "`Waiting For`", "`Resume Point`", "no CSV register",
                  "light mode", "no file", "last finding with its grade")
        guide = (ROOT / "references" / VAULT).read_text(encoding="utf-8")
        self.assertLess(guide.index(SHEET), guide.index("## PROCESS.md Template"))
        self.assertLess(guide.index(SHEET), guide.index("## Optional Structured Registers"))
        self.assertEqual(guide.count("# Research State:"), 1)
        self.assertIn("Optional", section(VAULT, "## PROCESS.md Template").split("```", 1)[0])

    def test_approved_rows(self):
        """Q1863"""
        text = flat(section(ONLINE, "## Get approval for each batch"))
        self.need(text, "`planned`, `approved DATE`, `refused`, `saved` and `read back`", "do not propose it again", "without a second question", "back to `planned`", "A yes covers these rows only",
                  "Each fact, image upload, merge, deletion and message has its own row", "A change that the user did not see in a row needs a new yes")
        self.assertRegex(text, r"\| approved \d+ \w+ \d{4} \|")
        self.assertIn("| planned |", text)

    def test_file_that_was_not_handed_out(self):
        """Q1866"""
        sheet = flat((ROOT / "references" / VAULT).read_text(encoding="utf-8").split("visit on [date]", 1)[1].split("```", 1)[0])
        self.need(sheet, "did not get the file, leave the box empty and write why: lost, on loan, in repair, closed, or not ordered.")
        back = flat(section(CONTINUITY, "### Bring back the results of an archive visit"))
        self.assertRegex(back, r"did not get the file[^.]*`blocked`, with the reason")
        self.assertIn("A row without a tick or text stays unread", back)

    def test_sent_letter_is_asked_about_once(self):
        """Q1869"""
        self.need(self.back(), "nobody has asked about yet, add one question after the three sentences", "`last asked`", "about a month", "reply date that the archive gave",
                  "without the recap and without a question about `Waiting For`")
        template = (ROOT / "references" / VAULT).read_text(encoding="utf-8").split("## Waiting For", 1)[1].split("-->", 1)[0]
        self.need(template, "sent on", "reference number", "reply date", "last asked")

    def test_photo_of_the_filled_list(self):
        """Q1867"""
        text = flat(section(CONTINUITY, "### Bring back the results of an archive visit"))
        self.need(text, "one photo of each filled sheet", "photos of the records", "short table", "ask only about words that you cannot read",
                  "already typed the results, ask for no photo of the list. Still ask for a photo of each record with a find")


if __name__ == "__main__":
    unittest.main()
