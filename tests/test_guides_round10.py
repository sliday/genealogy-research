"""Guide lines that round 10 corrected."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def guide(name):
    return (ROOT / "references" / name).read_text(encoding="utf-8")


class TestDates(unittest.TestCase):
    text = guide("dating-estimation-and-kin-terms.md")

    def test_computed_birth_years_use_cal(self):
        """Q900"""
        self.assertRegex(self.text, r"`CAL` only for a birth year that you compute from a stated age")

    def test_western_trinity_is_a_week_after_pentecost(self):
        """Q989"""
        self.assertIn("| +49 | Pentecost, which Orthodox books call Trinity", self.text)
        self.assertIn("Trinity Sunday +56", self.text)
        self.assertEqual(date(2025, 4, 20) + timedelta(56), date(2025, 6, 15))

    def test_protestant_easter_before_the_calendar_change(self):
        """Q990"""
        self.assertRegex(self.text, r"England and its colonies through 1752, the German Protestant states through 1699")


class TestPlacesAndTies(unittest.TestCase):
    def test_place_note_asks_for_precision_and_source(self):
        """Q755"""
        note = guide("vault-templates.md").split("## Place File Template", 1)[1].split("## Families Connected", 1)[0]
        for word in ("coordinate_precision:", "coordinate_source:", "building", "settlement", "parish", "district", "region"):
            self.assertIn(word, note)

    def test_value_list_names_the_tie_words(self):
        """Q992"""
        line = next(x for x in guide("vault-templates.md").splitlines() if x.startswith("- `biological_legal_household`"))
        for word in ("biological", "adoptive", "step", "legal", "household"):
            self.assertIn(f"`{word}`", line)

    def test_gaelic_names(self):
        """Q991"""
        text = guide("uk-ireland-local-sources.md")
        self.assertIn("`Margaret/Mairead`, `Mary/Màiri`", text)
        self.assertNotIn("Margaret/Màiri", text)


class TestScanAdvice(unittest.TestCase):
    def test_iiif_region_matches_the_local_box(self):
        """Q969"""
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed")
        self.assertIn("`pct:0,0,100,20` with `/90/` shows the same strip as `--rotate -90 --box 0.8,0,1,1`",
                      guide("iiif-views.md"))
        page = Image.new("RGB", (400, 300), "white")
        page.paste("red", (0, 0, 400, 60))
        page.paste("blue", (0, 0, 40, 60))
        iiif = page.crop((0, 0, 400, 60)).rotate(-90, expand=True)
        turned = page.rotate(-90, expand=True)
        w, h = turned.size
        local = turned.crop((round(0.8 * w), 0, w, h))
        self.assertEqual((iiif.size, iiif.tobytes()), (local.size, local.tobytes()))

    def test_stop_point_example_runs(self):
        section = guide("search-validation-and-continuity.md").split("### Set a stop point and find a year", 1)[1]
        first, second = re.findall(r"```sh\n(.*?)```", section, re.S)[:2]
        with tempfile.TemporaryDirectory() as case:
            run = lambda text: subprocess.run(["bash", "-c", text], cwd=ROOT, capture_output=True, text=True,
                                              env={"CASE": case, "PATH": f"{Path(sys.executable).parent}:/usr/bin:/bin"})
            self.assertEqual(run(first).returncode, 0)
            later = first.replace("--image 40", "--image 100").replace("--year 1758", "--year 1770")
            self.assertEqual(run(later).returncode, 0)
            found = json.loads(run(second).stdout)
        self.assertEqual(found["find_year"]["image"], "85")
        self.assertEqual(found["stop_point"]["after"], 60)


class TestSources(unittest.TestCase):
    def test_catalog_lists_each_service_that_refuses_bots(self):
        """Q898"""
        catalog = guide("source-access-catalog.md").lower()
        ban = re.compile(r"asks bots to stay out|terms ban|ban(s)? (bots|automated|scripts)|refuses? bots", re.I)
        found = 0
        for path in sorted((ROOT / "references").glob("*-sources.md")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.startswith("|") or not ban.search(line):
                    continue
                name = "Matricula" if "Matricula's terms" in line else re.sub(r"[*\[\]|]|\(.*", "", line.split("|")[1]).strip().split(" — ")[0]
                with self.subTest(guide=path.name, service=name):
                    self.assertIn(name.lower(), catalog)
                    found += 1
        self.assertGreaterEqual(found, 3)

    def test_local_label_example_leaves_the_record_id_blank(self):
        """Q944"""
        text = guide("familysearch-and-mcp.md")
        self.assertIn('"identifier_kind": "local-browser-observation"', text)
        example = json.loads(re.search(r"```json\n(.*?)```", text, re.S).group(1))
        example["candidates"][0]["rid"] = "004123456:0031:4"
        example["candidates"][0]["record"]["identifier_kind"] = "local-browser-observation"
        from register_search import fs_items
        item = fs_items(example)[0]
        self.assertNotIn("004123456:0031:4", json.loads(item["archival_reference"])["RID"])
        self.assertNotIn("index entry", item["source_title"])


if __name__ == "__main__":
    unittest.main()
