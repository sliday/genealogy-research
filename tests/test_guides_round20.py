"""Guide changes of the twentieth review."""

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORLD = "worldwide-sources.md"
CATALOG = "gedcom-tools-catalog.md"
FRANCE = "france-benelux-switzerland-sources.md"
UK = "uk-ireland-local-sources.md"
LINK = "[No book online?](worldwide-sources.md#no-book-online)"
ONE_SOURCE = "**Tell the user:** an index entry and the register it comes from are one source, not two."
NEW_FIVE = (UK, "ex-ussr-sources-and-regions.md", "africa-sources.md", "asia-sources.md", "south-america-sources.md")
OLD_EIGHT = ("australia-new-zealand-sources.md", "central-southeast-europe-sources.md", FRANCE, "germany-austria-sources.md",
             "italy-spain-portugal-sources.md", "nordic-baltic-sources.md", "north-america-sources.md", "poland-sources.md")


def guide(name):
    return (ROOT / "references" / name).read_text(encoding="utf-8")


def section(text, heading):
    start = text.index(heading + "\n")
    level = heading.split(" ")[0]
    end = re.search(rf"(?m)^#{{1,{len(level)}}} ", text[start + len(heading):])
    return text[start:start + len(heading) + end.start()] if end else text[start:]


class GuideCase(unittest.TestCase):
    def need(self, text, *parts):
        for part in parts:
            with self.subTest(part=part):
                self.assertIn(part, text)

    def one(self, text, *parts):
        found = [line for line in text.splitlines() if all(part in line for part in parts)]
        self.assertEqual(len(found), 1, f"{parts}: {len(found)} lines")
        return found[0]


class TestRegions(GuideCase):
    def test_each_region_has_both_lines_once(self):
        """Q1919"""
        for name in NEW_FIVE + OLD_EIGHT:
            with self.subTest(guide=name):
                text = guide(name)
                self.assertEqual(text.count(LINK), 1)
                self.assertEqual(text.count(ONE_SOURCE), 1)
                first = text.index("\n## ")
                self.assertLess(text.index(LINK), first)
                self.assertLess(text.index(ONE_SOURCE), first)
        self.assertNotIn("form one source chain", guide("south-america-sources.md"))

    def test_too_recent_is_closed_not_missing(self):
        """Q1904"""
        text = guide(WORLD)
        part = section(text, "### Too recent to be online")
        self.need(part, "closed, not missing", "`blocked`", "`not-found`", "opening year", "registry office", "death")
        old = section(text, "### No book online")
        self.need(old, "(#too-recent-to-be-online)", "offline, closed or lost", "second copy", "ask the archive")
        for name in re.findall(r"\]\(([a-z-]+\.md)\)", part):
            with self.subTest(guide=name):
                self.assertRegex(guide(name), r"\b(?:75|80|100)\b[^\n]*years|100/75/50 years")

    def test_polish_civil_records(self):
        """Q1905"""
        text = guide("poland-sources.md")
        line = self.one(text, "USC", "100 years")
        self.need(line, "80 years", "two years", "state archive", "grandchild", "D20260393L.pdf")
        self.need(text, "Civil registration: 1808 (Duchy of Warsaw)", "Szukaj w Archiwach", "Geneteka")

    def test_french_closure_years(self):
        """Q1906"""
        line = self.one(guide(FRANCE), "75 years", "mairie")
        self.need(line, "births", "marriages", "deaths at once", "100 years", "mixed", "archives.seine-et-marne.fr")
        self.assertIn("Civil registration from 1792 (Revolution). Church records before that", guide(FRANCE))

    def test_dutch_and_belgian_closure_years(self):
        """Q1907"""
        line = self.one(guide(FRANCE), "Netherlands and Belgium", "100 years")
        self.need(line, "marriages after 75", "deaths after 50", "death record first", "not always online",
                  "regionaalarchiefrivierenland.nl/openbaarheid", "www.arch.be")
        self.need(guide(FRANCE), "Netherlands: civil registration began in 1811", "Belgium: [civil registers from about 1796]")

    def test_norwegian_church_books(self):
        """Q1908"""
        text = guide("nordic-baltic-sources.md")
        line = self.one(text, "digitalarkivet.no/en/content/restricted-kb")
        self.need(line, "1929", "end of 2030", "1949", "82 years", "80 years", "New Year")
        for row in ("Arkivalieronline / Rigsarkivet (Denmark)", "Riksarkivet Digitala forskarsalen (Sweden)"):
            self.assertNotIn("closed", self.one(text, row))

    def test_grand_memorial(self):
        """Q1916"""
        row = self.one(guide(FRANCE), "**Grand Mémorial**")
        self.need(row, "https://donnees.culture.gouv.fr/", "1887 to 1921", "Oise", "proves nothing",
                  "open the departmental matricule image and cite it")
        self.assertNotIn("culture.fr/Grand-Memorial", row)

    def test_gro_image_and_index_years(self):
        """Q1911, Q1912"""
        row = self.one(guide(UK), "**GRO England & Wales**")
        self.need(row, "Online View", "£3", "2027-01-01", "1837 to 100 years ago", "1837 to 1957", "marriages", "official certificate",
                  "1837–1934", "1837–1957", "1984 to two years ago", "FreeBMD", "1935–1983", "1958–1983", "living")
        self.assertLess(row.index("Online View"), row.index("PDF"))

    def test_parents_names_on_the_ss5(self):
        """Q1910"""
        part = section(guide("north-america-sources.md"), "### Find an immigrant's birthplace")
        line = self.one(part, "form SS-5")
        self.need(line, "proof of each parent's death", "120 years", "appeal", "archives.gov/files/ogis/")
        self.assertNotIn("$", line)
        self.assertLess(part.index("1. Search the NUMIDENT"), part.index("form SS-5"))

    def test_provincial_yearbooks_link(self):
        """Q1914"""
        row = self.one(guide("ex-ussr-sources-and-regions.md"), "**RSL / RNB / Presidential Library**")
        self.need(row, "https://nlr.ru/elibrarypro/memo/RA5888/spisok-guberniy", "https://search.rsl.ru/", "https://prlib.ru/")
        self.assertNotIn("/memo/ ", row)

    def test_jewish_historical_institute_is_offline(self):
        """Q1913"""
        row = self.one(guide("poland-sources.md"), "**Jewish Historical Institute collections**")
        self.need(row, "Offline", "2027-01-01", "`blocked`", "`not-found`", "reading room", "tymczasowe-wstrzymanie")

    def test_rgada_has_its_own_search(self):
        """Q1915"""
        text = guide("ex-ussr-sources-and-regions.md")
        self.assertNotRegex(text, r"(?i)sovadev")
        self.need(self.one(text, "**RGADA (Moscow)"), "https://rgada.info/", "full-text search", "verify hits on the inventory scan")

    def test_kazakhstan_database_note_stands_once(self):
        """Q1917: the name search works again, so no guide may call it refused."""
        line = self.one(guide("ex-ussr-sources-and-regions.md"), "https://e-memory.kz/")
        self.need(line, "2027-01-01", "each list", "`blocked`", "Karlag Museum", "KazNEB")
        row = self.one(guide("asia-sources.md"), "e-memory.kz")
        self.need(row, "(ex-ussr-sources-and-regions.md#central-asia--1944-deportation--special-settlement-routes)", "Russian Open List")
        self.assertNotIn("access denied", row)


class TestCatalog(GuideCase):
    def test_lost_site_is_no_step(self):
        """Q1903"""
        text = guide(CATALOG)
        self.assertLess(len(text.encode("utf-8")), 5000)
        self.need(text.split("\n## ")[0], "gedcom.tools is gone", "a lead, never a merge")
        self.assertEqual(text.count("gedcom.tools"), 1)
        self.assertNotRegex(text, r"https?://(?:www\.)?(?:gedcom\.tools|yourroots\.com)|\(/|`/|\bPro\b|\bStudio\b")
        order = section(text, "## Order")
        self.assertLess(order.index("ncoding"), order.index("uplicate"))
        share = self.one(order, "**Before you share")
        self.assertLess(share.index("Hide"), share.index("cut the branch"))

    def test_named_options_exist(self):
        """Q1903: every option that the guide gives to the checker is one that the checker has."""
        shown = subprocess.run([sys.executable, str(ROOT / "scripts/gedcom_check.py"), "--help"],
                               capture_output=True, text=True, encoding="utf-8", check=True).stdout
        options = set(re.findall(r"--[a-z][a-z-]+", guide(CATALOG)))
        self.assertIn("--baseline", options)
        for option in options:
            self.assertIn(option, shown)

    def test_eval_sends_nobody_there(self):
        """Q1903"""
        text = (ROOT / "evals/06-gedcom-tools-order.md").read_text(encoding="utf-8")
        passed = text.split("**Pass**")[1].split("**Fail**")[0]
        self.need(passed, "gedcom_check.py", "encoding", "Hides living people before")

    def test_wrong_letters_are_repaired(self):
        """Q1903: an inherited file has no program left to export it again."""
        code = re.search(r"<<'END'\n(.*?)\nEND\n", (ROOT / "references/gedcom-tools-catalog.md").read_text(encoding="utf-8"), re.S)[1]
        with tempfile.TemporaryDirectory() as folder:
            old, new = Path(folder, "old.ged"), Path(folder, "new.ged")
            old.write_bytes("\ufeff0 HEAD\r\n1 CHAR UTF-8\r\n0 @I1@ INDI\r\n1 NAME Anna /MÃ¼ller/\r\n1 NAME Jan /Å‚Ã³dÅº/\r\n1 NAME Eva /Müller/\r\n1 NAME Иван /Рев/\r\n0 TRLR\r\n".encode())
            run = lambda: subprocess.run([sys.executable, "-", str(old), str(new)], input=code.encode(), capture_output=True)
            self.assertEqual(run().returncode, 0)
            self.assertEqual(new.read_bytes().decode().split("\r\n")[3:7], ["1 NAME Anna /Müller/", "1 NAME Jan /łódź/", "1 NAME Eva /Müller/", "1 NAME Иван /Рев/"])
            self.assertNotEqual(run().returncode, 0)  # It never writes over a file.


if __name__ == "__main__":
    unittest.main()
