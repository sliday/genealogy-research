"""Region guide changes of the twenty-second review."""

import unittest

from tests.test_guides_round20 import GuideCase, WORLD, guide, section

PORTUGAL = "portugal-parish-records.md"
CENTRAL = "central-southeast-europe-sources.md"
PACIFIC = "australia-new-zealand-sources.md"


class TestClosureYears(GuideCase):
    def test_list_names_each_guide_with_years(self):
        """Q2151"""
        part = section(guide(WORLD), "### Too recent to be online")
        self.need(part, "[Germany](germany-austria-sources.md)", "Ireland and Northern Ireland", f"[Czechia and Hungary]({CENTRAL})", f"]({PACIFIC})")
        for name in ("africa-sources.md", "asia-sources.md", "south-america-sources.md"):
            self.assertNotIn(name, part)

    def test_czech_and_hungarian_years(self):
        """Q2148"""
        text = guide(CENTRAL)
        self.need(self.one(text, "- **Czechia:** open"), "100 years after the entry", "75 for marriages", "30 for deaths", "301/2000")
        self.need(self.one(text, "- **Hungary:** open"), "110 years after the book was closed", "86 for marriages", "30 for deaths", "§ 93/A")
        self.assertEqual(text.count(":** open "), 2)

    def test_pacific_years(self):
        """Q2149"""
        text = guide(PACIFIC)
        self.need(self.one(text, "| **New Zealand BDM"), "births 100 years", "marriages 75", "deaths 50", "80 years")
        self.need(self.one(text, "| **Victoria BDM"), "births over 100 years", "marriages over 60", "deaths over 30", "registration")
        self.need(self.one(text, "| **Queensland family-history"), "open to 1925", "1950", "1995")
        self.assertNotRegex(self.one(text, "| **NSW Registry"), r"\b\d+ years|\b1\d{3}\b")
        self.assertNotIn("cutoffs", text)


class TestServices(GuideCase):
    def test_myheritage_needs_its_own_kit(self):
        """Q2146"""
        part = section(guide(WORLD), "## DNA")
        self.need(self.one(part, "| MyHeritage DNA |"), "own test", "no longer takes DNA files", "12852724")
        self.need(self.one(part, "- Start with"), "own kit")
        self.need(self.one(part, "- GEDmatch compares"), "only after the tested person agrees")

    def test_ontario(self):
        """Q2150"""
        row = self.one(section(guide("north-america-sources.md"), "## Canada"), "| **Archives of Ontario")
        self.need(row, "https://www.archives.gov.on.ca/topic/birth-marriage-and-death/", "since 1869", "births to 1920", "marriages to 1945", "deaths to 1955", "Registrar General",
                  "FamilySearch", "1912")
        self.assertNotIn("complete", row)


class TestPortugal(GuideCase):
    def test_change_from_parish_to_state(self):
        """Q2143"""
        line = self.one(guide(PORTUGAL), "State registration covers")
        self.need(line, "from 1 April 1911", "31 March 1911", "January to March", "tombo.pt/noticia/registos-paroquiais")

    def test_registry_office_of_a_parish(self):
        """Q2144"""
        line = self.one(section(guide(PORTUGAL), "## Get back to before 1911"), "**Order one record:**")
        self.need(line, "Porto, Gaia, Lisbon: by parish and date", "mapa-de-freguesias-conservatorias-do-registo-civil")

    def test_letter_is_drafted(self):
        """Q2145"""
        line = self.one(guide(PORTUGAL), "Still nothing?")
        self.need(line, "Draft [the request](archive-requests-interviews-photos.md#", "in Portuguese", "reference code", "for the user to send", '"Pedir"')
        self.assertNotIn("Ask the user to write", guide(PORTUGAL))


if __name__ == "__main__":
    unittest.main()
