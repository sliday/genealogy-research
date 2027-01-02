"""Guide changes of the eighteenth review."""

import csv
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOUTH = "italy-spain-portugal-sources.md"
PORTUGAL = "portugal-parish-records.md"


def guide(name):
    return (ROOT / "references" / name).read_text(encoding="utf-8")


def lines_with(text, *parts):
    return [line for line in text.splitlines() if all(part in line for part in parts)]


def section(text, heading):
    start = text.index(heading + "\n")
    level = heading.split(" ")[0]
    end = re.search(rf"(?m)^#{{1,{len(level)}}} ", text[start + len(heading):])
    return text[start:start + len(heading) + end.start()] if end else text[start:]


class TestPortugal(unittest.TestCase):
    def need(self, text, *parts):
        for part in parts:
            with self.subTest(part=part):
                self.assertIn(part, text)

    def test_new_guide_is_short_and_linked(self):
        """Portugal guide: under 2,000 words, reachable from the two older guides."""
        text = guide(PORTUGAL)
        self.assertLess(len(text.split()), 2000)
        self.assertIn("Reviewed: 2026-12-29", text)
        self.assertNotIn("\u2014", text)
        for name in (SOUTH, "worldwide-sources.md"):
            self.assertIn(f"({PORTUGAL}", guide(name), name)

    def test_digitarq_is_one_portal(self):
        """Q1669"""
        south, north = guide(SOUTH), guide(PORTUGAL)
        self.assertNotIn("many district archives run Digitarq instances", south)
        row = lines_with(north, "[Digitarq](https://digitarq.arquivos.pt/)", "one national portal")[0]
        self.need(row, "since 2025", "Nacionais/TT")
        self.need(section(north, "## Archive per district"), "Braga | Own site", "Guimarães parishes", "Lamego diocesan archive")
        self.need(north, "pesquisa.adb.uminho.pt", "AMAP", "Lamego", "Torre do Tombo")

    def test_old_digitarq_links(self):
        """Q1670"""
        part = section(guide(PORTUGAL), "## Old Digitarq links")
        self.need(part, "digitarq.advct", ".adbgc", ".adavr", "home page", "no error", "not lost", "reference code",
                  "/legacyDocument/ADVCT/1100084", "undocumented", "one record at a time")
        self.assertRegex(part, r"`digitarq\.arquivos\.pt/documentDetails/[^`]*` links? (?:needs?|still works?)")

    def test_portuguese_spelling(self):
        """Q1671"""
        south = guide(SOUTH)
        words = south[south.index("**Portuguese:**"):].split("\n\n")[0]
        self.need(words, "`registo civil`", "`registo paroquial`", "`baptismo`", "`baptismos`", "`batismo`")
        self.assertRegex(words, r"`registro civil` \(Brazil")
        self.assertIn("with and without accents", guide(PORTUGAL))
        self.assertNotRegex(guide(PORTUGAL), r"10,286")
        self.assertIn("**Portuguese:** `batismo`, `casamento`", guide("south-america-sources.md"))

    def test_name_index_coverage(self):
        """Q1672"""
        row = lines_with(guide(PORTUGAL), "Repositório Genealógico", "|")[0]
        self.need(row, "Guimarães", "Fafe", "Caminha", "Viana do Castelo", "Torre de Moncorvo", "Porto", "Vila Real",
                  "Aveiro", "Viseu", "`%`", "`_`", "`Maria%Silva`", "in full", "2026-12-29")
        self.assertIn("Check the map for local coverage", row)

    def test_surnames_do_not_join_or_split(self):
        """Q1673"""
        part = section(guide(PORTUGAL), "## Names and spelling")
        self.need(part, "given name", "parents", "hamlet", "different surnames", "mother's", "neither joins nor splits", "one parish")
        naming = section(guide("naming-conventions.md"), "### Spanish / Portuguese")
        line = lines_with(naming, "Portuguese")[-1]
        self.need(line, "modern", PORTUGAL)
        self.assertIn("Search both surnames.", guide("south-america-sources.md"))

    def test_second_copies(self):
        """Q1674"""
        part = section(guide(PORTUGAL), "## Missing book or second copy")
        self.need(part, "1860", "two copies", "`duplicados`", "1911", "may not survive", "one source")
        self.assertRegex(part, r"(?i)older books.{0,80}(?:do not|no)")

    def test_tombo_list_can_hide_books(self):
        """Q1675"""
        north = guide(PORTUGAL)
        self.need(north, 'press "+"', "patron saint", "2013", "Trofa", "Santo Tirso")
        self.assertRegex(north, r"(?i)complete.{0,60}no extra step")
        self.assertIn('"+" to see books without images', section(north, "## From Tombo.pt to one image"))

    def test_image_reuse_by_archive(self):
        """Q1676"""
        part = section(guide(PORTUGAL), "## Reuse of images")
        rows = [r for r in part.splitlines() if r.startswith("|")][2:]
        self.assertEqual(len(rows), 3)
        self.need(rows[0], "Digitarq", "CC BY-SA 4.0", "reference code", "changes")
        self.need(rows[1], "Guimarães", "Lamego", "Ask first")
        self.need(rows[2], "Braga", "link", "written permission")
        self.need(part, "viewer", "online tree", "social", "private", "family photo", "consent", "does not hold",
                  "(online-tree-updates.md#upload-a-register-image)", "user's approval does not replace it")
        self.need(guide("online-tree-updates.md"), "We did not check whether the upload terms of Ancestry fit", "Tell the user")

    def test_passport_database(self):
        """Q1677"""
        row = lines_with(guide(PORTUGAL), "CEPESE", "|")[0]
        self.need(row, "remessas.cepese.pt", "birthplace", "father", "mother", "concelho", "not the parish")
        step = lines_with(guide("south-america-sources.md"), "9. For an immigrant")[0]
        self.need(step, PORTUGAL, "Portugal", "Then change to that country's guide.")

    def test_limits_from_the_fact_check(self):
        """Fact check of the Portugal guide: no claim beyond the source."""
        text = guide(PORTUGAL)
        court = section(text, "## Braga church court files")
        self.assertNotIn("The couple were kin", court)
        self.need(court, "affinity", "godparent", "stated reason", "common ancestor")
        copies = section(text, "## Missing book or second copy")
        self.need(copies, "last entry in the book", "computerized", "where the book is now", "livros-paroquiais-e-registo-civil")
        names = section(text, "## Names and spelling")
        self.assertNotIn("A baptism gives the child no surname", names)
        self.need(names, "Many older baptisms give only the given name", "keep it")
        self.assertNotRegex(text, r"<docId>|<fileId>|api/rdigital")
        self.assertIn("legacyDocument/ADVCT/1100084", text)
        line = lines_with(guide("naming-conventions.md"), "- Portuguese: ")[0]
        self.need(line, "often", "does not prove which parent")

    def test_from_living_memory_to_1911(self):
        """Portugal guide: a reader with recent names only learns which record leads back before 1911."""
        text = guide(PORTUGAL)
        part = section(text, "## Get back to before 1911")
        self.assertLess(text.index("## Get back to before 1911"), text.index("## From Tombo.pt to one image"))
        self.assertLessEqual(len(part.split("\n", 1)[1].split()), 190)
        self.need(part, "village", "`cédula`", "`caderneta`", "passports", "grave", "grandparents", "`cópia integral`",
                  "`narrativa`", "Civil Online", "The user orders and pays", "Vagos", "1911-1915", "margin", "(#name-indexes)",
                  "may be living", "Not checked", "death record", "nothing more online")
        self.assertNotRegex(part, r"Vila Real|Bragança")

    def test_order_of_the_guide(self):
        """Portugal guide: each part that the order names is present."""
        self.need(guide(PORTUGAL), "tombo.pt/f/vct01", "image 40 of 238", "PT/ADVCT/PRQ/PVCT01/001/00007", "1698-1870",
                  "1881-82", "1922", "our count of 2026-12-29")


class TestOtherGuides(unittest.TestCase):
    def need(self, text, *parts):
        for part in parts:
            with self.subTest(part=part):
                self.assertIn(part, text)

    def test_italian_di_before_a_given_name(self):
        """Q1678"""
        part = section(guide("naming-conventions.md"), "### Italian")
        self.need(part, "`Mario Rossi di Giuseppe`", "`fu`", "dead", "`Di Napoli`", "names the father")
        self.assertNotIn('"della": locative prefixes, sometimes dropped', part)
        self.assertIn("`fu` before a father's name means he was dead. `di` most often means he was alive", guide(SOUTH))

    def test_born_in_germany_or_austria(self):
        """Q1679"""
        tips = section(guide("germany-austria-sources.md"), "## Tips")
        line = lines_with(tips, "born in Germany", "born in Austria")[0]
        self.need(line, "Posen", "Pomerania", "Silesia", "East Prussia", "(poland-sources.md)", "Bohemia", "Moravia",
                  "(central-southeast-europe-sources.md)", "Galicia", "(ex-ussr-sources-and-regions.md")
        self.assertRegex(line, r"inside today's Germany or Austria.{0,40}no second guide")

    def test_turkey_and_cyprus_lists(self):
        """Q1680"""
        last = guide("central-southeast-europe-sources.md").strip().splitlines()[-1]
        self.need(last, "(asia-sources.md#west-asia)", "Istanbul", "İzmir", "Nicosia")
        self.assertTrue(lines_with(guide("worldwide-sources.md"), "Turkey", "central-southeast-europe-sources.md"))

    def test_english_year_began_in_march(self):
        """Q1681"""
        part = section(guide("common-pitfalls.md"), "## Calendar and Dating Issues")
        self.need(part, "25 March", "1751", "24 March", "10 February 1720/21", "Scotland", "England", "Wales", "Ireland",
                  "from 1752", "no note", "legislation.gov.uk/apgb/Geo2/24/23")
        self.assertIn("common-pitfalls.md#", guide("uk-ireland-local-sources.md").split("**Tips:**")[1].split("\n## ")[0])

    def test_months_written_with_numbers(self):
        """Q1682"""
        part = section(guide("common-pitfalls.md"), "## Calendar and Dating Issues")
        line = lines_with(part, "`7ber`")[0]
        self.need(line, "`8ber`", "`9ber`", "`10ber`", "`Xber`", "`7bris`", "`7bro`", "September", "October", "November",
                  "December", "not July to October", "`5/7`")
        self.assertIn("common-pitfalls.md#", guide(PORTUGAL))

    def test_catholic_closed_seasons(self):
        """Q1683"""
        part = section(guide("dating-estimation-and-kin-terms.md"), "### Fasts and marriage seasons")
        line = lines_with(part, "Catholic", "Trent")[0]
        self.need(line, "Advent", "Epiphany", "Ash Wednesday", "Easter", "ispensation", "not an error")
        self.assertIn("Orthodox weddings therefore cluster in January and February", part)
        self.assertIn("Orthodox parishes did not marry during the four long fasts", part)

    def test_low_countries_and_switzerland_start_years(self):
        """Q1684"""
        text = guide("france-benelux-switzerland-sources.md")
        tail = text[text.index("## Belgium, Luxembourg, Netherlands and Switzerland"):]
        self.need(tail[tail.index("Tips"):], "1811", "Zeeuws-Vlaanderen", "1796", "Limburg", "1876", "cantonal archive")
        self.assertIn("1792", text[:text.index("## Belgium, Luxembourg")])

    def test_spain_before_1871(self):
        """Q1685"""
        part = section(guide(SOUTH), "## Tips for Spain")
        self.need(part, "1871", "some towns", "1841", "municipal archive", "arish books")
        self.assertNotRegex(part, r"(?i)\b(?:every|each|all) towns?\b")

    def test_swedish_easter_and_calendar(self):
        """Q1087"""
        feasts = section(guide("dating-estimation-and-kin-terms.md"), "### Movable feasts (days from Easter of that year)")
        easter = lines_with(feasts, "Sweden")[0]
        self.need(easter, "Finland", "1740", "1844", "1744", "1802", "1805", "1818", "1825", "1829", "through 1739",
                  "a week before the Julian date in 1705, 1709 and 1711", "part of Sweden until 1809",
                  "easter_text3c.htm", "England and its colonies through 1752", "the German Protestant states through 1699")
        part = section(guide("common-pitfalls.md"), "### Julian vs. Gregorian Calendar")
        rule = lines_with(part, "Sweden")[0]
        self.need(rule, "Finland", "+10", "1 March 1700", "30 February 1712", "one day ahead", "+11", "1753", "easter_text3c.htm")
        self.assertIn("- Days to add to a Julian date: +10 until February 1700, +11 from 1 March 1700, +12 from 1 March 1800,", part)

    def search(self, text, *args, people=None):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "page.txt"
            page.write_text(text + "\n", encoding="utf-8")
            if people is not None:
                register = Path(tmp) / "people.csv"
                with register.open("w", encoding="utf-8", newline="") as handle:
                    csv.writer(handle).writerows([
                        ["person_id", "preferred_label", "living_status", "candidate_status", "normalized_name_variants"],
                        ["P1", "João Lopes Rodrigues", "deceased", "confirmed", people]])
                args = (*args, "--people", str(register))
            return subprocess.run([sys.executable, str(ROOT / "scripts/htr_search.py"), str(page), *args],
                                  capture_output=True, text=True, encoding="utf-8").stdout

    def test_short_surname_in_a_people_search(self):
        """Q1747"""
        line = lines_with(guide("unindexed-scans-and-paleography.md"), "Search for all people of a case at once")[0]
        self.assertNotIn("put the short form in `normalized_name_variants`.", line)
        self.need(line, "`João Lopes Rodrigues`", "`João Roiz`", "`Roiz` alone", "same hand", '--term "Rodrigues|Roiz"',
                  "as written")
        self.assertIn("with a full name: 1", self.search("João Roiz", people="João Roiz"))
        self.assertIn("with a full name: 0", self.search("João Roiz", people="Roiz"))

    def test_latin_initial_i(self):
        """Q1748"""
        line = lines_with(guide("naming-conventions.md"), "After `filius` or `filia`")[0]
        term = re.search(r'--term "([^"]+)"', line)
        self.assertIsNotNone(term)
        self.need(line, "index", "`Filius Ioannis et Mariæ`", "quotation", "`Joannis` to Joannes")
        self.assertIn("page.txt\t'Filius Ioannis et Mariæ'", self.search("Filius Ioannis et Mariæ", "--term", term.group(1)))  # No edits.


if __name__ == "__main__":
    unittest.main()
