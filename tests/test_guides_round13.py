"""Check the guide and package changes of the thirteenth review."""
import csv
import re
import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def guide(name: str) -> str:
    return (ROOT / "references" / name).read_text(encoding="utf-8")


def line_with(text: str, *words: str) -> str:
    return next((line for line in text.splitlines() if all(word in line for word in words)), "")


class TestGuides(unittest.TestCase):
    def test_prussian_partition_languages(self):
        """Q1265"""
        for text in (guide("poland-sources.md"), guide("common-pitfalls.md")):
            line = line_with(text, "Prussian partition", "Latin", "German")
            self.assertRegex(line, r"Catholic books (?:mostly )?in Latin")
            self.assertRegex(line, r"Protestant books .*German")
            self.assertIn("October 1874", line)
        self.assertNotIn("Prussian partition: German.", guide("poland-sources.md"))

    def test_kingdom_dates_stay_in_the_kingdom(self):
        """Q1264"""
        for text in (guide("poland-sources.md"), guide("common-pitfalls.md")):
            self.assertIn("1868", line_with(text, "Kingdom of Poland", "1808"))
            self.assertNotRegex(text, r"(?:Russian partition of Poland: civil acts|continued in Russian partition)")
        line = line_with(guide("poland-sources.md"), "Grodno", "1827")
        self.assertIn("1848", line)
        self.assertIn("https://www.researchgate.net/publication/316003539", line)

    def test_blocked_reason_columns_exist(self):
        """Q1251"""
        text = guide("vault-templates.md")
        header = next(csv.reader([line_with(text, "search_id,", "result_status", "blocker").strip(" `")]))
        named = re.findall(r"`(\w+)`", line_with(text, "Write the reason in").split(" and keep ")[0])
        self.assertGreaterEqual(len(named), 2)
        self.assertLessEqual(set(named), set(header))

    def test_each_archive_has_its_link(self):
        """Q1266"""
        links = line_with(guide("ex-ussr-sources-and-regions.md"), "RGVIA / RGAVMF / GARF").split("|")[2]
        for name, url in (("RGVIA", "https://xn--80adcv1b.xn--p1ai/"), ("RGAVMF", "https://rgavmf.ru/"), ("GARF", "https://statearchive.ru/")):
            self.assertRegex(links, rf"\b{name}: {re.escape(url)}")

    def test_named_manual_fields_pass_an_import(self):
        """Q1292"""
        line = line_with(guide("familysearch-and-mcp.md"), '"source": "manual"', "You can add")
        fields = re.findall(r"`(\w+)`", line.split("You can add")[1].split(".")[0])
        self.assertIn("index_state", fields)
        sys.path.insert(0, str(ROOT / "scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "scripts"))
        import register_search

        self.assertLessEqual(set(fields), set(register_search.MANUAL_KEYS))

    def test_catalog_names_a_free_way_that_redacts_first(self):
        """Q1220"""
        line = line_with(guide("gedcom-tools-catalog.md"), "Privatiser** is Pro") or line_with(guide("gedcom-tools-catalog.md"), "Privatiser is Pro")
        self.assertIn("gedcom_check.py --privacy-years 110", line)
        self.assertRegex(line, r"Subtree Extractor[^.]*free")
        # The branch comes last in both ways. A branch of an unredacted file still holds living people.
        self.assertRegex(line, r"redact first \(\*\*Living Person Privatiser\*\*\), then cut")
        self.assertLess(line.index("--privacy-years 110"), line.rindex("cut the branch"))

    def test_readme_names_the_install_steps(self):
        """Q1294"""
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Node.js", line_with(text, "# Skills CLI"))
        self.assertIn("print the install steps", line_with(text, "scan_montage.py", "Pillow"))


class TestPackage(unittest.TestCase):
    def test_package_holds_one_folder(self):
        """Q1293"""
        with zipfile.ZipFile(ROOT / "genealogy-research.skill") as src:
            names = src.namelist()
        self.assertIn("genealogy-research/SKILL.md", names)
        self.assertIn("genealogy-research/scripts/gedcom_check.py", names)
        self.assertEqual({name.split("/")[0] for name in names}, {"genealogy-research"})


if __name__ == "__main__":
    unittest.main()
