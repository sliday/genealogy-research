"""Region and naming guide changes of the twenty-first review."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLAND = "poland-sources.md"
IBERIA = "italy-spain-portugal-sources.md"
BALTIC = "nordic-baltic-sources.md"
USSR = "ex-ussr-sources-and-regions.md"
SOUTH_AMERICA = "south-america-sources.md"
GENETEKA = "https://geneteka.genealodzy.pl/"
STEPS = "iiif-views.md#lithuanian-parish-books"


def guide(name):
    return (ROOT / "references" / name).read_text(encoding="utf-8")


def section(text, heading):
    """Text from the heading that starts with these words up to the next heading."""
    start = text.index("\n" + heading) + 1
    return re.split(r"(?m)^#{1,4} ", text[start:].split("\n", 1)[1], maxsplit=1)[0]


class GuideCase(unittest.TestCase):
    def need(self, text, *parts):
        for part in parts:
            with self.subTest(part=part):
                self.assertIn(part, text)

    def gone(self, text, *parts):
        for part in parts:
            with self.subTest(gone=part):
                self.assertNotIn(part, text)

    def one(self, text, *parts):
        found = [line for line in text.splitlines() if all(part in line for part in parts)]
        self.assertEqual(len(found), 1, f"{parts}: {len(found)} lines")
        return found[0]


class TestPoland(GuideCase):
    def test_any_descendant_can_get_a_copy(self):
        """Q2040"""
        line = self.one(guide(POLAND), "art. 45")
        self.need(line, "spouse", "brother", "sister", "ancestor", "descendant", "great-grandchild", "legal interest", "D20260393L.pdf",
                  "100 years for births and 80 years for marriages and deaths")
        self.assertRegex(line, r"[Cc]ousins, nieces and nephews are not")

    def test_three_icons_lead_somewhere(self):
        """Q2052"""
        text = section(guide(POLAND), "## Geneteka `Uwagi`")
        for icon in "iZS":
            self.one(text, f"- **`{icon}`")
        self.one(text, "`A`", "`P`", "indexers")
        self.gone(text, "- **`A`", "- **`P`", "images/", "Zgłoś")
        self.need(text, "Always read this tooltip", "index.php?op=pg&id=<SET>&sy=<SY>&kt=<KT>&plik=<FILE>.jpg",
                  "Do not load a series of pages by script")


class TestBlockedSites(GuideCase):
    def test_sites_that_refuse_a_script_have_the_mark(self):
        """Q2048"""
        marked = {
            IBERIA: ("antenati.cultura.gov.it", "beweb.chiesacattolica.it", "pares.cultura.gob.es", "hemerotecadigital.bne.es",
                     "hemerotecadigital.cm-lisboa.pt"),
            POLAND: ("skanoteka.genealodzy.pl", "metryki.genealodzy.pl", "metryki.genbaza.pl", "regestry.lubgens.eu", "repcyfr.pl"),
        }
        for name, hosts in marked.items():
            text = guide(name)
            legend = self.one(text, "Links marked †", "403", "2027-01-01")
            self.need(legend, "not dead", "by script")
            self.assertLess(text.index("Links marked †"), text.index("\n## "))
            rows = [line for line in text.splitlines() if line.startswith("|") and "†" in line]
            self.assertEqual(len(rows), len(hosts))
            for host in hosts:
                with self.subTest(host=host):
                    self.assertEqual(sum(host in row for row in rows), 1)

    def test_sites_that_answer_have_no_mark(self):
        """Q2048"""
        for host in ("geneteka.genealodzy.pl", "www.basia.famula.pl", "www.szukajwarchiwach.gov.pl"):
            self.assertNotIn("†", self.one(section(guide(POLAND), "## Services"), "https://" + host))
        self.assertNotIn("†", self.one(guide(IBERIA), "**[Dokuklik"))


class TestUkraineAndLithuania(GuideCase):
    def test_geneteka_sections_are_named(self):
        """Q2037"""
        ussr = guide("ex-ussr-sources-and-regions.md")
        for line in (self.one(section(ussr, "### Ukraine"), GENETEKA, "`Ukraina`"), self.one(guide(BALTIC), GENETEKA, "`Litwa`", "Lithuania")):
            self.need(line, "index", "parish", "coverage")
        self.one(section(ussr, "### Belarus"), "**Geneteka** `Białoruś` section")

    def test_only_the_lithuanian_archive_links_the_steps(self):
        """Q2038"""
        text = guide(BALTIC)
        self.assertEqual(text.count(STEPS), 1)
        self.assertIn("lvia.archyvai.lrv.lt", self.one(text, STEPS))
        self.assertIn("\n## Lithuanian parish books\n", guide("iiif-views.md"))


class TestPortugal(GuideCase):
    def test_church_kept_its_own_books_after_1911(self):
        """Q2042"""
        line = self.one(section(guide("portugal-parish-records.md"), "## Get back to before 1911"), "after 1911")
        self.need(line, "parish", "diocesan archive", "baptism", "marriage", "dead relative", "https://tombo.pt/conteudo/livros-paroquiais-e-registo-civil",
                  "https://www.vatican.va/", "seen 2027-01-01")
        self.assertNotIn("online", line)


class TestShorterGuides(GuideCase):
    def test_worldwide_index_section_has_definitions_only(self):
        """Q2051"""
        text = " ".join(section(guide("worldwide-sources.md"), "### European name indexes").split())
        self.need(text, "**name index**", "**register browser**", "**archive catalog**")
        self.gone(text, "missed name", "Record what", "independent", "fraction")

    def test_naming_rules_stand_once(self):
        """Q2019"""
        text = guide("naming-conventions.md")
        self.need(self.one(text, "Sobisów"), "Żobinca", "both")
        self.need(self.one(text, "née Dembska,"), "z Dembskich", "genitive", "mother")
        self.one(text, '| "z" + genitive | z Dembskich |')
        traps = re.findall(r"(?m)^(\d+)\. ", section(text, "## Common Traps"))
        self.assertEqual(traps, [str(n) for n in range(1, 7)])


class TestPartB(GuideCase):
    def test_spanish_certificates_are_free(self):
        """Q2043"""
        text = guide(IBERIA)
        self.need(self.one(text, "**Registro Civil (Spain)**"), "Certificates are free", "mjusticia.gob.es", "not the registry")
        self.one(text, "Certificates are free")
        self.gone(guide(POLAND) + guide("portugal-parish-records.md"), "ertificates are free")

    def test_portuguese_rows_live_in_the_portugal_guide(self):
        """Q2050"""
        south, north = guide(IBERIA), guide("portugal-parish-records.md")
        self.gone(south, "https://digitarq.arquivos.pt/", "https://tombo.pt/", "porgener")
        self.one(south, "| **Portuguese parish books", "(portugal-parish-records.md)")
        self.one(south, "| **Portal Português de Arquivos**")
        self.one(south, "| **Hemeroteca Digital de Lisboa**")
        self.need(self.one(north, "| [Repositório Genealógico]"), "University of Minho/Casa de Sarmento", "baptisms, marriages, deaths",
                  "parish, municipality or district", "Confirm in the parish book")

    def test_sao_paulo_register_gaps(self):
        """Q2046"""
        text = guide(SOUTH_AMERICA)
        self.need(self.one(text, "museudaimigracao"), "1881–1958", "1931–1935", "1944–1946", "gap", "2027-01-01")
        for place in ("Espírito Santo", "Santa Catarina"):
            self.assertNotIn("gap", self.one(text, "| **Brazil, " + place))

    def test_section_8_has_search_words_and_calendar_only(self):
        """Q2049"""
        text = guide(USSR)
        part = section(text, "## 8. ")
        self.assertNotIn("|", part)
        self.need(part, "query pack", "Calendars differ")
        early = text[:text.index("\n## 8. ")]
        for host in ("https://niab.by/", "https://forum.vgd.ru/", "https://tsdial.archives.gov.ua/", "https://agad.gov.pl/", "https://inv.velikie.org/",
                     "https://cdiak.archives.gov.ua/"):
            with self.subTest(host=host):
                self.assertIn(host, early)
        self.need(early, "National Historical Archive of Belarus", "Right-Bank", "pre-1795", "research forum", "by mail")

    def test_ukrainian_civil_records_move_after_75_years(self):
        """Q2039"""
        text = guide(USSR)
        self.need(self.one(text, "(DRATS):**"), "75 years", "state archive", "minjust.gov.ua", "both", "2027-01-01")
        self.assertIn("Russia legally uses 100 years", text)
        closed = section(guide("worldwide-sources.md"), "### Too recent to be online")
        self.one(closed, "[Ukraine](ex-ussr-sources-and-regions.md)", "[Poland](poland-sources.md)")

    def test_start_of_civil_registration_per_country(self):
        """Q2045"""
        text = guide(SOUTH_AMERICA)
        part = section(text, "### When civil registration began")
        for country, year in (("Argentina", "1886"), ("Bolivia", "1 January 1940"), ("Brazil", "1 January 1889"), ("Chile", "1 January 1885"),
                              ("Colombia", "1938"), ("Ecuador", "1 January 1901‡"), ("Paraguay", "first registers on 1 January 1881"),
                              ("Peru", "most towns start births and marriages in [1886]"), ("Uruguay", "law of [February 1879]"),
                              ("French Guiana", "start year not confirmed"), ("Guyana", "1869‡"), ("Suriname", "1828"), ("Venezuela", "1873‡")):
            self.need(self.one(part, f"**{country}:**"), year)
        self.need(part, "A law date is no proof of a book", "decreto-10044", "2027-01-01")
        self.need(self.one(part, "**Paraguay:**"), "interior", "1914")
        self.assertIn("(#when-civil-registration-began)", section(text, "## Search well"))
        self.one(text, "Civil births and deaths start in 1869")

    def test_italian_town_office(self):
        """Q2044: the closure years stay out until an official page confirms them."""
        self.need(self.one(section(guide(IBERIA), "## Tips for Italy"), "`ufficio di stato civile`"), "comune", "70 years",
                  "ended in 2018", "refuse", "family history", "Oristano")
        self.assertNotIn("Vigone", guide(IBERIA))


if __name__ == "__main__":
    unittest.main()
