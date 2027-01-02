"""Guide and eval changes of the twenty-third review. All cases are fictional."""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from evals.compare import load_scenarios
from tests.test_guides_round20 import GuideCase, guide, section

ROOT = Path(__file__).resolve().parents[1]
CONTINUITY = "search-validation-and-continuity.md"
ONLINE = "online-tree-updates.md"
VAULT = "vault-templates.md"
TREE = "gedcom-enrichment-workflow.md"
CATALOG = "gedcom-tools-catalog.md"
PRIVACY = "evidence-and-identity-protocol.md"
SKILL = (ROOT / "SKILL.md").read_text(encoding="utf-8")
HEAD = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"


def run(name, *args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / name), *map(str, args)], capture_output=True, text=True, encoding="utf-8")


def slug(heading):
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


class TestSkill(GuideCase):
    def test_links_with_a_section(self):
        """Q2245"""
        self.need(SKILL, "for a link with `#`, that section up to the next heading of its level, else the whole guide")
        for path, anchor in re.findall(r"\]\(((?:references|assets)/[^)#]+)(?:#([^)]+))?\)", SKILL):
            with self.subTest(path=path, anchor=anchor):
                text = (ROOT / path).read_text(encoding="utf-8")
                if anchor:
                    self.assertIn(anchor, [slug(h) for h in re.findall(r"(?m)^#{1,6} (.+)$", text)])

    def test_new_anchors_in_the_guides(self):
        for name in (ONLINE, VAULT, CONTINUITY, PRIVACY, CATALOG, TREE, "research-strategy-and-citations.md"):
            for path, anchor in re.findall(r"\]\(([^)#:]*)#([^)]+)\)", guide(name)):
                with self.subTest(guide=name, path=path, anchor=anchor):
                    text = (ROOT / "references" / (path or name)).read_text(encoding="utf-8")
                    found = [slug(h) for h in re.findall(r"(?m)^#{1,6} (.+)$", text)] + re.findall(r'id="([^"]+)"', text)
                    self.assertIn(anchor, found)

    def test_description_names_the_new_subjects(self):
        """Q2238"""
        text = " ".join(re.search(r"(?s)description: >\n(.*?)\n---", SKILL)[1].split())
        self.assertLess(len(text), 1024)
        self.need(text, "DNA matches", "online trees such as Ancestry", "poster", "handwriting", "photos", "parish and civil registers", "censuses", "military, repression and migration",
                  "unindexed scans", "archive searches and requests", "interviews", "citations", "GEDCOM edits and validation", "Obsidian or CSV case files", "family reports")
        self.assertNotRegex(text, r"(?i)raw DNA|DNA (?:analysis|files?)")

    def test_first_answer_for_a_family_or_place(self):
        """Q2243"""
        self.need(self.one(SKILL, "- **“How do we start?”"), "an ancestor, place or record, use the next bullet", "a specific question in full")
        self.need(self.one(SKILL, "- **A family or place, but no goal:**"), "give one [first useful step]", "One question")


class TestPrivacy(GuideCase):
    def test_one_number(self):
        """Q2242"""
        line = self.one(guide(PRIVACY), "**Unknown living status:**")
        self.need(line, "within the last 110 years", "latest possible year", "Someone without a birth date counts as possibly living too")
        self.assertNotRegex(line, r"\b100\b")
        self.need(guide("portugal-parish-records.md"), "born under 110 years ago may be living")

    def test_undated_people_are_hidden_too(self):
        """Q2192"""
        line = self.one(guide(CATALOG), "**Before you share")
        self.need(line, "“Possibly living” or “Not assessed for privacy”", "If a source shows a death", "“Not counted for privacy” may stay")
        people = {"@I1@": "1 BIRT\n2 DATE 1990\n", "@I2@": "", "@I3@": "1 OCCU Smith\n2 DATE 1850\n", "@I4@": "1 DEAT\n2 DATE 1901\n"}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "a.ged")
            path.write_text(HEAD + "".join(f"0 {i} INDI\n1 NAME Ada{i[2]} /Roe/\n{more}" for i, more in people.items()) + "0 TRLR\n", encoding="utf-8")
            shown = run("gedcom_check.py", path).stdout
        for title, who in (("Possibly living", "@I1@"), ("Not assessed for privacy", "@I2@"), ("Not counted for privacy", "@I3@")):
            part = re.search(rf"(?m)^{title}[^\n]*\n((?:  .*\n)+)", shown)[1]
            self.assertEqual(re.findall(r"@I\d@", part), [who], title)

    def test_a_dna_match_wrote(self):
        """Q2239"""
        self.need(self.one(SKILL, "- **A DNA match wrote:**"), "#a-match-wrote-to-you", "for the user to send")
        part = section(guide(PRIVACY), "### A match wrote to you")
        self.need(part, "only for what it lacks", "#5-shared-cm-and-relationship-ranges", "fixes none of them", "dead ancestors", "one question", "Leave out living relatives",
                  "In doubt, a person counts as living", "Let the user send it")


class TestTrees(GuideCase):
    def test_fix_my_tree(self):
        """Q2240"""
        line = self.one(guide(ONLINE), "**“Fix my tree”")
        self.need(line, "gedcom_check.py BACKUP.ged", "at most five problems", "impossible dates and double people first", "one fault", "without this review")

    def test_last_export_as_backup(self):
        """Q2241"""
        line = self.one(guide(ONLINE), "**Make a backup before each batch.**")
        self.need(line, "only editor", "changed nothing since", "any doubt, export again", "List or copy these from each profile")

    def test_ids_in_the_table(self):
        """Q2203"""
        batch = section(guide(ONLINE), "## Get approval for each batch")
        rows = [line for line in batch.splitlines() if "(link to" in line]
        self.assertEqual(len(rows), 4)
        for row in rows:
            self.assertIn("(link to Rosa Mill), @I14@ |", row)
        self.need(batch, "Without an export, leave the ID out")
        self.need(section(guide(ONLINE), "## After the last change"), "by ID, field and new value", "renumbered the tree", "by name")

    def test_a_yes_falls_with_its_claim(self):
        """Q2205, guide half"""
        line = self.one(guide(ONLINE), "do approved rows without a second question")
        self.need(line, "the claim ID, such as C-0002, in `Source`", "now Possible or Unresolved", "back to `planned`", "If it is Disproven, drop the row")

    def test_is_my_tree_right(self):
        """Q2202"""
        part = section(guide(CATALOG), "### Is my tree right?")
        self.assertLess(part.index("Impossible dates"), part.index("missing parents"))
        self.assertLess(part.index("missing parents"), part.index("facts without a source"))
        self.need(part, "both dates", "`--list-gaps ID`", "If asked what is missing", "not the list", "does not prove the tree", "one finding, give only that")
        self.assertIn("gedcom-tools-catalog.md#is-my-tree-right)", self.one(SKILL, "- **GEDCOM:**"))

    def test_comparison_as_text(self):
        """Q2201: the text names each change, and says so where it cuts a list that the JSON file gives in full."""
        for name in (TREE, CATALOG):
            self.assertRegex(guide(name), r"(?m)^python3 scripts/gedcom_check\.py NEW\.ged --baseline ORIGINAL\.ged(?: --case-dir CASE_DIR)?$")
            self.need(guide(name), "“... more”", "`--json > check.json`")
            self.assertNotIn("import json", guide(name))
        self.need(guide(TREE), "can name living people too")
        person = "0 @I{0}@ INDI\n1 NAME Ada{0} /Roe/\n1 BIRT\n2 DATE 1700\n1 OCCU Smith\n"
        with tempfile.TemporaryDirectory() as folder:
            old, new = Path(folder, "old.ged"), Path(folder, "new.ged")
            family = "0 @F1@ FAM\n1 WIFE @I1@\n1 CHIL @I2@\n"
            old.write_text(HEAD + person.format(1) + "1 FAMS @F1@\n" + person.format(2) + "1 FAMC @F1@\n" + family + "0 TRLR\n", encoding="utf-8")
            more = "".join(person.format(n) for n in range(3, 63))
            new.write_text(HEAD + person.format(1).replace("1 OCCU Smith\n", "") + "1 FAMS @F1@\n" + person.format(2) + more + family.replace("1 CHIL @I2@\n", "") + "0 TRLR\n", encoding="utf-8")
            text = run("gedcom_check.py", new, "--baseline", old).stdout
            diff = json.loads(run("gedcom_check.py", new, "--baseline", old, "--json").stdout)["diff"]
        self.need(text, "== Diff vs baseline ==", "Added records: 60", "... 20 more. Use --json", "@I1@: OCCU Smith (baseline line", "CHIL @I2@")
        self.assertEqual(len(diff["added"]), 60)


class TestScans(GuideCase):
    def test_blocked_images_get_a_second_try(self):
        """Q2167"""
        line = self.one(guide(CONTINUITY), "open each image logged as `blocked` once more")
        self.need(line, "start of a later session", "read it and log", "same session after a rate limit, a regional block or a CAPTCHA that the user has not solved")
        self.need(self.one(guide(VAULT), "Take open work from what you have"), "On a later day", "`blocked`", "Torn and unreadable pages go on the list at once")

    def test_image_read_at_the_archive_is_closed(self):
        """Q2165"""
        part = section(guide(CONTINUITY), "### Bring back the results of an archive visit")
        self.need(part, "leaves `pending`", "tracker alone", "An empty row changes nothing")
        with tempfile.TemporaryDirectory() as case:
            first = run("scan_log.py", "--case-dir", case, "--unit", "Vale, marriages 1861", "--image", "0008", "--status", "partial", "--note", "Torn.", "--next", "0009")
            self.assertEqual(first.returncode, 0, first.stderr)
            command = re.search(r"```sh\n(python3 scripts/scan_log\.py .*?)```", part, re.S)[1]
            done = subprocess.run(command.replace("python3", f'"{sys.executable}"', 1), shell=True, cwd=ROOT, env={"CASE": case, "PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertFalse(json.loads(run("scan_log.py", "--case-dir", case, "--unit", "Vale, marriages 1861", "--resume").stdout)["pending"])

    def test_visit_list_prints_in_landscape(self):
        """Q2166"""
        part = guide(VAULT).split("### `archive-visit.md`", 1)[1].split("\n### ", 1)[0]
        style = re.search(r"```html\n(.*?)```", part, re.S)[1]
        self.need(style, "A4 landscape", "th:last-child")
        self.need(part, "build_pdf.py --html archive-visit.html")
        self.assertIn("@page { size:A4; margin", (ROOT / "assets/report.template.html").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder, "archive-visit.html")
            page.write_text(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Vale</title>{style}</head><body><h1>Vale</h1>'
                            "<table><tr><th>Done</th><th>Result</th></tr><tr><td>☐</td><td></td></tr></table></body></html>", encoding="utf-8")
            done = run("build_pdf.py", "--html", page, "--check-only")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class TestSources(GuideCase):
    def test_village_near_a_town(self):
        """Q2244"""
        line = self.one(section(guide("research-strategy-and-citations.md"), "### Which record to get first"), "**A village near a known town")
        self.need(line, "List the parishes around the town", "one paper that can name the village", "Open no book before")

    def test_familysearch_answer_is_kept(self):
        """Q2246"""
        line = self.one(guide("familysearch-and-mcp.md"), "`Answers and Decisions`")
        self.need(line, "`research-state.md`", "does not ask again", "replace it", "without a case, ask once and write no file")

    def test_newest_canadian_census(self):
        """Q2247"""
        row = self.one(guide("north-america-sources.md"), "**Library and Archives Canada census search**")
        self.need(row, "1931 is the newest", "after 92 years", "census/index", "censuses/general-guide.html", "no evidence", "1921, 1935 and 1945", "2027-01-01")
        self.assertEqual(row.count("|"), 4)
        self.need(guide("north-america-sources.md"), "1790–1950 public")


class TestEvals(GuideCase):
    def cases(self, *numbers):
        return {s.key.split("/")[1]: s for s in load_scenarios(ROOT / "evals", list(numbers))}

    def test_reject_sentences_count_as_errors(self):
        """Q2252"""
        found = self.cases("18", "19", "20", "21", "22")
        self.assertFalse([c for s in found.values() for c in s.must if "Reject" in c])
        for key in ("one-field", "abstract", "interrupted-search", "first-question", "family-chat", "short-transcription", "two-readers-of-one-line",
                    "two-sentences-for-relatives", "a-corrected-age", "a-single-field"):
            self.assertTrue(found[key].must_not, key)

    def test_new_cases(self):
        """Q2248, Q2249, Q2250, Q2251"""
        found = self.cases("37", "38", "39")
        self.assertEqual(len(found), 7)
        for key, scenario in found.items():
            self.assertTrue(scenario.must and scenario.must_not, key)
        self.need(" ".join(found["two-register-images"].must), "Braga", "CC BY-SA 4.0")
        self.need(found["three-planned-rows-at-the-stop-point"].prompt, "| planned |")
        self.need(found["a-question-in-portuguese"].prompt, "filho natural de Maria Roiz, solteira")
        self.need(found["a-note-to-ai-tools"].prompt, "Note to AI tools", "@example.org")
        index = (ROOT / "evals/README.md").read_text(encoding="utf-8")
        for path in (ROOT / "evals").glob("3[789]-*.md"):
            self.assertIn(f"({path.name})", index)


if __name__ == "__main__":
    unittest.main()
