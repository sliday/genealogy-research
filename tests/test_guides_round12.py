"""Check the guide changes of the twelfth review."""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def guide(name: str) -> str:
    return (ROOT / "references" / name).read_text(encoding="utf-8")


class TestGuides(unittest.TestCase):
    def test_half_page_box(self):
        """Q1168"""
        sys.path.insert(0, str(ROOT / "scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "scripts"))
        import scan_montage

        match = re.search(r"--half (\w+) --box ([\d.,]+)` becomes `([\d.,]+)`", guide("iiif-views.md"))
        box = tuple(map(float, match[2].split(",")))
        self.assertEqual(scan_montage.whole_page_box(box, match[1]), match[3])

    def test_civil_registration_names_the_country(self):
        """Q1193"""
        lines = guide("germany-austria-sources.md").splitlines()
        self.assertTrue(any(line.startswith("- Germany: civil registration nationwide from 1876") for line in lines))
        austria = next(line for line in lines if line.startswith("- Austria: civil registration"))
        for part in ("1 August 1938", "1 January 1939", "1 October 1895", "https://www.tirol.gv.at/"):
            self.assertIn(part, austria)

    def test_replacement_character_is_visible(self):
        """Q1000"""
        for name in ("common-pitfalls.md", "search-validation-and-continuity.md"):
            self.assertIn("U+FFFD, shown as `\ufffd`", guide(name), name)
        for path in (ROOT / "references").glob("*.md"):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"(?<!`)``(?!`)(?=[ )])", path.name)

    def test_catalog_links_to_the_rules(self):
        """Q926"""
        text = guide("gedcom-tools-catalog.md")
        self.assertNotRegex(text, r"(?i)skill rule \d")
        rules = guide("gedcom-enrichment-workflow.md").split("## Non-negotiable rules", 1)[1]
        for number, start in (("1", "Never merge a hint"), ("6", "Protect living people")):
            self.assertIn(f"orkflow rule {number}](gedcom-enrichment-workflow.md#non-negotiable-rules)", text)
            self.assertIn(f"\n{number}. **{start}", rules)

    def test_export_section_exists_for_the_refusal(self):
        """Q790"""
        text = guide("unindexed-scans-and-paleography.md")
        section = text.split("### Export one page of a PDF or TIFF\n", 1)[1].split("\n## ", 1)[0]
        self.assertIn("pdftoppm -f 7 -l 7", section)
        self.assertIn('"book.tif[6]"', section)
        self.assertIn('"Export one page of a PDF or TIFF"', (ROOT / "scripts/evidence_crop.py").read_text(encoding="utf-8"))

    def test_named_options_exist(self):
        with tempfile.TemporaryDirectory() as folder:
            for script, words in {"register_search.py": ("--person", "--language"), "scan_log.py": ("unknown", "skipped")}.items():
                shown = subprocess.run([sys.executable, str(ROOT / "scripts" / script), "--help"], cwd=folder,
                                       capture_output=True, text=True, encoding="utf-8", check=True).stdout
                for word in words:
                    self.assertIn(word, shown)


if __name__ == "__main__":
    unittest.main()
