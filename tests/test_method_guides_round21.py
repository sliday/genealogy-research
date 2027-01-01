"""Method guide changes of the twenty-first review."""

import csv
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_guides_round20 import GuideCase, guide, section

ROOT = Path(__file__).resolve().parents[1]
SCANS = "unindexed-scans-and-paleography.md"
CONTINUITY = "search-validation-and-continuity.md"
ONLINE = "online-tree-updates.md"
VAULT = "vault-templates.md"
TREE = "gedcom-enrichment-workflow.md"
CATALOG = "gedcom-tools-catalog.md"
HEAD = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"


def check(folder, *args):
    return subprocess.run([sys.executable, str(ROOT / "scripts/gedcom_check.py"), *args], cwd=folder, capture_output=True, text=True, encoding="utf-8")


class TestHandwriting(GuideCase):
    def setUp(self):
        self.part = section(guide(SCANS), "## 3. Visual Verification Protocol (Anti-Hallucination for Handwriting)")

    def line(self, *parts):
        found = [line for line in self.part.splitlines() if all(part in line for part in parts)]
        self.assertEqual(len(found), 1, parts)
        return found[0]

    def test_numbers_in_words(self):
        """Q2012"""
        line = self.line("`sessenta` (60)")
        self.need(line, "`setenta` (70)", "`dwunastego` (12th)", "`dwudziestego` (20th)", "`dreizehn` (13)", "`dreißig` (30)",
                  "before and after", "mark the date open", "Do not correct a date to fit the order", "late entries")

    def test_shortened_words(self):
        """Q2013"""
        line = self.line("marks missing letters")
        self.need(line, "raised ending", "a dot", "a colon", "a line over the word", "same hand", "`Ant[oni]o`", "two names fit", "leave the word short",
                  "script.byu.edu/portuguese-handwriting/tools/abbreviations")
        self.need(self.line("For a diplomatic transcription"), "abbreviations", "Explain editorial brackets if the source also uses brackets.")

    def test_kurrent(self):
        """Q2014"""
        line = self.line("Kurrent):")
        self.need(line, "`e` looks like a narrow `n`", "bow above", "`ſ` looks like `f` or `h`", "Latin letters", "often", "some clerks", "same period",
                  "script.byu.edu/german-handwriting/alphabet/")

    def test_signatures_of_namesakes(self):
        """Q2015"""
        self.need(self.line("namesakes who both signed"), "side by side", "same scale", "share", "differ", "support, not proof", "clerk can sign",
                  "copied signatures", "change with age", "cross or mark gives no comparison")

    def test_same_hand_rule_stands_once(self):
        """Q2016"""
        rule = self.line("Before you exclude someone")
        self.need(rule, "same hand", "Name the visible stroke", "leave the reading open", "where the hand changes")
        self.assertEqual(len(re.findall(r"(?i)\bcompare (?:each|disputed|letters|the same line)", self.part)), 1)
        self.assertNotIn("to another hand", self.part)
        self.need(self.part, "| Hand | Read | Right | Letter form | Image |", "`--known`", "`IX` and `X`", "`ш` and `щ`")

    def test_one_scan_is_one_source_once(self):
        """Q2017"""
        self.assertEqual(self.part.count("independence_group"), 1)
        self.need(self.line("independence_group"), "crops", "two readers disagree", "one source")
        self.assertNotIn("source group", self.part)
        self.need(self.line("lead with the single shared original"), "both readings", "reader and locator")

    def test_row_for_a_text_search(self):
        """Q2011"""
        text = guide(SCANS).split("- **Record a text search of a whole book**", 1)[1].split("\n## ", 1)[0]
        self.need(text, "living people", "Only images that someone opened go into `scan_log.py`", "one page needs no row")
        headers = re.search(r"`(search_id,[^`]+)`", guide(VAULT)).group(1).split(",")
        values = next(csv.reader([re.search(r"```csv\n\s*(.+)\n", text).group(1)]))
        self.assertEqual(len(values), len(headers))
        row = dict(zip(headers, values))
        self.assertEqual(row["result_status"], "partial")
        self.need(row["filters"], "--max-edits", "388 of 400", "Known names: 8 of 10")
        self.need(row["next_step"], "by eye")
        self.assertNotIn("OCR checks as `triaged`", guide(CONTINUITY))

    def test_pitfalls_link_to_the_protocol(self):
        """Q2018"""
        part = section(guide("common-pitfalls.md"), "### Visual Reading, Gutter Loss, and Folio vs. Frame Confusion")
        self.need(part, f"({SCANS})")
        self.assertEqual(len([line for line in part.splitlines()[1:] if line.strip()]), 1)
        self.need(guide(SCANS), "does not prove folio 2515", "read the leaf number on the page", "check the target frame and the file's title page", "**blank cell**",
                  "`то же`", "within their own column", "full-resolution crops", "Never use AI generative upscaling", "never present text reconstructed from another document")
        self.assertIn("### Missing Pages", guide("common-pitfalls.md"))


class TestTrees(GuideCase):
    def test_json_goes_to_a_file(self):
        """Q1980"""
        for name in (TREE, CATALOG):
            self.assertRegex(guide(name), r"--baseline ORIGINAL\.ged .*--json(?:\n\})? > check\.json\n", name)
            self.need(guide(name), "only `summary` and `diff`", "top-level lists", "one by one")
        show = re.search(r'python3 -c "(import json;[^"]+)"', guide(TREE)).group(1)
        with tempfile.TemporaryDirectory() as folder:
            old = HEAD + "0 @I1@ INDI\n1 NAME Ada /Roe/\n1 DEAT Y\n"
            Path(folder, "ORIGINAL.ged").write_text(old + "0 TRLR\n", encoding="utf-8")
            Path(folder, "NEW.ged").write_text(old + "0 @I2@ INDI\n1 NAME Ola /Mill/\n1 BIRT\n2 DATE 1700\n0 TRLR\n", encoding="utf-8")
            args = ("NEW.ged", "--baseline", "ORIGINAL.ged", "--privacy-years", "110")
            Path(folder, "check.json").write_text(check(folder, *args, "--json").stdout, encoding="utf-8")
            done = subprocess.run([sys.executable, "-X", "utf8", "-c", show], cwd=folder, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.need(done.stdout, "exit_code", "@I2@")
            self.assertIn("Diff vs baseline", check(folder, *args).stdout)

    def test_form_of_a_hidden_person(self):
        """Q1986"""
        line = next(line for line in guide(CATALOG).splitlines() if "Before you share or upload" in line)
        self.need(line, "`1 NAME Living //`", "Keep the ID and the family links", "other lines", "events of the couple's family", "surname", "Run the check on the copy again")
        tree = HEAD + "0 @I1@ INDI\n1 NAME Living //\n1 FAMS @F1@\n{}0 @I2@ INDI\n1 NAME Living //\n1 FAMS @F1@\n0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n{}0 TRLR\n"
        with tempfile.TemporaryDirectory() as folder:
            for name, more, field in (("clean", ("", ""), None), ("note", ("1 OCCU Baker\n", ""), "hidden_records_with_details"),
                                      ("event", ("", "1 MARR\n2 DATE 1999\n"), "living_couple_events")):
                Path(folder, name + ".ged").write_text(tree.format(*more), encoding="utf-8")
                found = json.loads(check(folder, name + ".ged", "--json").stdout)
                held = [key for key in ("hidden_records_with_details", "living_couple_events") if found[key]]
                self.assertEqual(held, [field] if field else [], name)

    def test_private_center_keeps_the_name_out(self):
        """Q2002"""
        part = section(guide("family-tree-pictures.md"), "## Put a picture in a report")
        self.need(part, 'alt="Ancestors of Ada Roe, four generations"', 'alt="Ancestors, four generations"', "“Private”", "caption", "file name")

    def test_image_of_the_round_poster(self):
        """Q2003"""
        text = guide("family-tree-pictures.md")
        self.need(text, "sips -s format png -Z 3000 family-tree.pdf")
        part = section(text, "## Draw the ancestors of one person")
        self.need(part, "--hide-scrollbars", "--screenshot=", "1800 × 2546", "Windows", "Linux", "--paper A2 -o fan.svg")
        window = [int(n) for n in re.search(r"--window-size=(\d+),(\d+)", part).groups()]
        scale = float(re.search(r"--force-device-scale-factor=([\d.]+)", part).group(1))
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "family.ged").write_text(HEAD + "0 @I1@ INDI\n1 NAME Ada /Roe/\n1 DEAT Y\n1 FAMC @F1@\n0 @I2@ INDI\n1 NAME Jan /Roe/\n1 DEAT Y\n"
                                                  "1 FAMS @F1@\n0 @F1@ FAM\n1 HUSB @I2@\n1 CHIL @I1@\n0 TRLR\n", encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "scripts/ancestor_fan.py"), "family.ged", "--person", "@I1@", "--paper", "A2", "-o", "fan.svg"],
                                  cwd=folder, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stderr)
            sheet = re.search(r'width="(\d+)mm" height="(\d+)mm"', Path(folder, "fan.svg").read_text(encoding="utf-8")).groups()
        for side, pixels, millimetres in zip(window, (1800, 2546), sheet):
            self.assertAlmostEqual(side, int(millimetres) / 25.4 * 96, delta=1)
            self.assertAlmostEqual(side * scale, pixels, delta=1)

    def test_online_table_and_new_people(self):
        """Q1962, Q1963"""
        batch = section(guide(ONLINE), "## Get approval for each batch")
        self.assertRegex(batch, r"\| 29 Dec 2026, 14:05 \| \(link")
        self.assertNotRegex(batch, r"(?m)^\| \d\d:\d\d \|")
        self.assertRegex(batch, r"(?m)^\| \| .*\| planned \|$")
        self.need(batch, "when you save the change", "empty in a planned row")
        after = section(guide(ONLINE), "## After the last change")
        self.need(after, "--baseline BEFORE.ged\n", "“Diff vs baseline”", "`comparison_limits`", "does not cover pictures, stories and comments")
        self.assertEqual(re.findall(r"`[a-z]+(?:_[a-z]+)+`", after), ["`comparison_limits`"])
        labels = ("Added records", "New people for privacy review", "New reciprocity issues", "People no longer under privacy review", "Limits of this comparison")
        self.need(after, *(f"“{label}”" for label in labels))
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a.ged").write_text(HEAD + "0 @I1@ INDI\n1 NAME Ada /Roe/\n1 DEAT Y\n0 TRLR\n", encoding="utf-8")
            shown = check(folder, "a.ged", "--baseline", "a.ged").stdout
        self.need(shown, "== Diff vs baseline ==")
        self.need((ROOT / "scripts/gedcom_check.py").read_text(encoding="utf-8"), *(f'section("{label}"' for label in labels))


class TestResearch(GuideCase):
    def test_only_the_country_is_known(self):
        """Q2047"""
        part = section(guide("research-strategy-and-citations.md"), "### Which record to get first")
        row = next(line for line in part.splitlines() if "Only the country they left" in line)
        self.need(row, "marriage", "death", "church", "naturalization", "where they settled", "home village", "north-america-sources.md#find-an-immigrants-birthplace")
        self.need(part, "| Only a name and rough years |", "| A death |", "| A marriage |", "| A birth |")

    def test_range_example_stands_once(self):
        """Q1967"""
        text = guide(CONTINUITY)
        for part in ("Match the exact zero padding", "With 031 partial", '"unlogged": [["030","030"],["032","034"]]'):
            self.assertEqual(text.count(part), 1, part)
        self.assertEqual(len(re.findall(r"031 (?:as )?partial", text)), 1)
        self.need(text, "Count the last status per exact image ID", "Compare nonnumeric or irregular IDs")
        with tempfile.TemporaryDirectory() as case:
            run = lambda *args: subprocess.run([sys.executable, str(ROOT / "scripts/scan_log.py"), "--case-dir", case, "--unit", "Book B", *args],
                                               capture_output=True, text=True, encoding="utf-8").stdout
            run("--image", "031", "--status", "partial", "--note", "Act 42. Surname illegible.", "--next", "032")
            plan = ("--resume", "--range", "030", "034")
            self.assertEqual(json.loads(run(*plan))["unlogged"], [["030", "030"], ["032", "034"]])
            short = json.loads(run(*plan, "--summary"))
            self.assertEqual((short["planned"], short["read"], short["pending"], short["unlogged"]), (5, 0, 1, 4))

    def test_user_can_raise_the_limit(self):
        """Q1969"""
        self.need(section(guide(CONTINUITY), "### Set a stop point and find a year"), "a finding gives a reason or the user asks for it", "`--stop-after 100`",
                  "Give the user your recommendation there")

    def test_sent_request_stands_in_one_file(self):
        """Q1966"""
        line = next(line for line in guide("archive-requests-interviews-photos.md").splitlines() if "Avoid duplicate sends" in line)
        self.need(line, 'check "Sent"', "before retrying", "one file per request in `requests/`", "recipient", "channel", "exact text sent", "attachments",
                  "one line under `Waiting For`", "`PROCESS.md` needs no copy")

    def test_early_stops_stand_in_one_file(self):
        """Q1968"""
        reasons = "a login or CAPTCHA, a cost, a real fork or a failed save"
        self.assertNotIn(reasons, guide(CONTINUITY))
        self.assertIn(reasons, (ROOT / "SKILL.md").read_text(encoding="utf-8"))
        self.need(section(guide(CONTINUITY), "### Set a stop point and find a year"), "“Scans” in [SKILL.md](../SKILL.md)", "go on with the images that you can open")

    def test_planned_visit_waits(self):
        """Q1965"""
        text = guide(VAULT)
        self.need(text.split("### `archive-visit.md`", 1)[1].split("\n### ", 1)[0], "`Waiting For`", "visit results", "the visit date", "`archive-visit.md`", "when the results are entered")
        self.need(section(guide(CONTINUITY), "### Resuming cleanly after a break"), "once, after the visit date", "ask nothing")



class TestPictureScripts(GuideCase):
    def test_build_pdf_makes_the_file_to_send(self):
        text = guide("family-tree-pictures.md")
        self.need(text, "python3 scripts/build_pdf.py --html family-tree.html", "`google-chrome` or `chromium` on Linux", "`chrome.exe` or `msedge.exe` on Windows", "names or years are too small",
                  "counts these groups and gives lines of the file", "misses other name forms", 'class="docfig full"', "holds JPEG, PNG and WebP pictures itself")
        self.assertNotIn("--print-to-pdf", text)
        self.assertNotIn("refuses these pages", text)
        self.assertIn(".docfig:not(.full) img", (ROOT / "assets/report.template.html").read_text(encoding="utf-8"))

    def test_grades_dates_and_search_notes(self):
        self.assertIn("### How sure is each statement?\n\n<!-- Keep only the grades that this report uses. -->", (ROOT / "assets/final-report.template.md").read_text(encoding="utf-8"))
        self.need(guide(VAULT), "the `Dates` column of a people table and the dates in the claims table")
        script = (ROOT / "scripts/htr_search.py").read_text(encoding="utf-8")
        for name in ("lines_apart", "pages_with_name_between", "possible short form"):
            self.assertIn(name, guide(SCANS))
            self.assertIn(name, script)

    def test_critic_notes(self):
        self.need(guide(ONLINE), "“Replaced sex, register IDs, privacy marks and associates”", "a changed privacy mark")
        self.need(guide(CATALOG), "stay under “Not assessed for privacy” as `Living`", "No other living person may remain")
        self.need(guide(CONTINUITY), "a text search of a whole book goes into the search log")
        self.assertNotIn("thumbnails, or OCR", guide(CONTINUITY))
        self.need(guide(TREE), "`diff` can name living people too (`new_privacy_review_people`)")
        script = (ROOT / "scripts/gedcom_check.py").read_text(encoding="utf-8")
        for name in ("Replaced sex, register IDs, privacy marks and associates", "Not assessed for privacy", "new_privacy_review_people"):
            self.assertIn(name, script)

    def test_comparison_and_source_list(self):
        self.need(guide(TREE), "the first five facts for each page of a source", "`further_cited`", "“has a further citation”", "leaves it out of “New uncited assertions”", "`uncited_counts`")
        with tempfile.TemporaryDirectory() as folder:
            old = HEAD + "0 @A@ INDI\n1 NAME Rosa /Mill/\n2 SOUR @S@\n1 BIRT\n2 DATE 1801\n2 SOUR @S@\n1 OCCU Miller\n"
            new = old.replace("Miller", "Master miller").replace("2 DATE 1801\n2 SOUR @S@\n", "2 DATE 1801\n2 SOUR @S@\n2 SOUR @T@\n") + "1 RELI Lutheran\n"
            for name, text in (("old.ged", old), ("new.ged", new)):
                (Path(folder) / name).write_text(text + "0 @S@ SOUR\n1 TITL Book one\n0 @T@ SOUR\n1 TITL Book two\n0 TRLR\n", encoding="utf-8")
            text = check(folder, "new.ged", "--baseline", "old.ged").stdout
            diff = json.loads(check(folder, "new.ged", "--baseline", "old.ged", "--json").stdout)["diff"]
        self.assertIn("BIRT has a further citation", text)
        self.assertIn("New uncited assertions: 2", text)
        self.assertIn("Facts without a citation: 1 before, 2 now", text)
        self.assertEqual((len(diff["new_uncited"]), len(diff["further_cited"]), diff["uncited_counts"]["facts"]), (2, 1, [1, 2]))


if __name__ == "__main__":
    unittest.main()
