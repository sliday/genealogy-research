"""Guide changes of the nineteenth review."""

import re
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORTUGAL = "portugal-parish-records.md"
SCANS = "unindexed-scans-and-paleography.md"
DATING = "dating-estimation-and-kin-terms.md"
ARCHIVE = "archive-requests-interviews-photos.md"
STRATEGY = "research-strategy-and-citations.md"
AMERICA = "north-america-sources.md"
GERMANY = "germany-austria-sources.md"
FRANCE = "france-benelux-switzerland-sources.md"


def guide(name):
    return (ROOT / "references" / name).read_text(encoding="utf-8")


def lines_with(text, *parts):
    return [line for line in text.splitlines() if all(part in line for part in parts)]


def section(text, heading):
    start = text.index(heading + "\n")
    level = heading.split(" ")[0]
    end = re.search(rf"(?m)^#{{1,{len(level)}}} ", text[start + len(heading):])
    return text[start:start + len(heading) + end.start()] if end else text[start:]


def rows(text):
    return [line for line in text.splitlines() if line.startswith("| ")][1:]


class GuideCase(unittest.TestCase):
    def need(self, text, *parts):
        for part in parts:
            with self.subTest(part=part):
                self.assertIn(part, text)

    def one(self, text, *parts):
        found = lines_with(text, *parts)
        self.assertEqual(len(found), 1, f"{parts}: {len(found)} lines")
        return found[0]


class TestCountryGuides(GuideCase):
    def test_who_a_us_census_names(self):
        """Q1794"""
        line = self.one(guide(AMERICA), "1790 to 1840", "only the head")
        self.need(line, "age group", "free", "1850", "1860", "no evidence", "relationship", "1880",
                  "archives.gov/research/census/about", "(african-american-research.md)")
        old = guide("african-american-research.md")
        self.need(old, "The 1870 census is the first federal census that names most formerly enslaved people",
                  "It does not state relationships. The 1880 census does.")

    def test_name_change_at_ellis_island(self):
        """Q1795"""
        part = section(guide(AMERICA), "### Find an immigrant's birthplace")
        line = self.one(part, "Ellis Island")
        self.need(line, "abroad", "ticket", "lead", "old spelling", "naturalization", "date order", "1906",
                  "immigrant-name-changes")
        self.assertRegex(line, r"(?i)many immigrants (?:did )?change")
        self.assertNotRegex(line, r"(?i)\b(?:never|impossible|myth|false)\b")

    def test_swiss_place_of_citizenship(self):
        """Q1791"""
        tail = guide(FRANCE).split("**Tips for these countries:**")[1]
        line = self.one(tail, "Heimatort")
        self.need(line, "Bürgerort", "lieu d'origine", "citizenship", "parents", "birthplace", "residence", "registry office",
                  "family register", "`geboren in`", "familienforschung.html")
        self.assertIn("civil registers from 1876", tail)
        self.assertIn("Heimatort", lines_with(guide(GERMANY), "For Swiss cantonal archives")[0])

    def test_german_registry_periods(self):
        """Q1799"""
        tips = section(guide(GERMANY), "## Tips")
        line = self.one(tips, "110 years")
        self.need(line, "births", "80", "marriages", "30", "deaths", "Standesamt", "archive", "expected", "municipal",
                  "gesetze-im-internet.de/pstg/__5.html", "death record", "church books")
        self.assertRegex(line, r"not (?:to|for) church books")

    def test_iceland_patronymics_and_book(self):
        """Q1798"""
        text = guide("nordic-baltic-sources.md")
        tip = self.one(section(text, "## Tips"), "Patronymic naming")
        self.need(tip, "Andersson = son of Anders", "Iceland", "still", "different last name", "(naming-conventions.md")
        row = self.one(text, "Íslendingabók", "|")
        self.need(row, "kennitala", "islendingabok.is", "living")
        self.assertIn("### Read a Norwegian name", text)
        self.assertIn("### Read a Swedish household line", text)

    def test_republican_year(self):
        """Q1805"""
        part = section(guide("common-pitfalls.md"), "### French Republican Calendar")
        self.need(part, "1791", "1792", "1 January 1806", "15 Pluviôse an VII", "3 February 1799", "15 Vendémiaire an VII",
                  "6 October 1798", "as written", "senat.fr")
        months = ("Vendémiaire", "Brumaire", "Frimaire", "Nivôse", "Pluviôse", "Ventôse", "Germinal", "Floréal", "Prairial",
                  "Messidor", "Thermidor", "Fructidor")
        order = lines_with(part, *months)
        self.assertEqual(len(order), 1)
        self.assertEqual(sorted(months, key=order[0].index), list(months))
        start = date(1798, 9, 22)
        self.assertEqual(start + timedelta(days=4 * 30 + 14), date(1799, 2, 3))
        self.assertEqual(start + timedelta(days=14), date(1798, 10, 6))
        self.assertIn("common-pitfalls.md#french-republican-calendar", guide(FRANCE))


    def test_no_book_online(self):
        """Q1803"""
        part = section(guide("worldwide-sources.md"), "### No book online")
        self.need(part, "offline", "closed", "lost", "(search-validation-and-continuity.md#check-for-record-gaps)", "second copy")
        openings = 0
        for path in sorted((ROOT / "references").glob("*.md")):
            for line in lines_with(path.read_text(encoding="utf-8"), "Then browse the register."):
                openings += 1
                with self.subTest(guide=path.name):
                    self.assertIn("[No book online?](worldwide-sources.md#no-book-online)", line)
                    self.assertNotIn("second copy", line)
        self.assertEqual(openings, 8)
        self.assertIn("Skip this check for a transcription of a supplied page.", guide("search-validation-and-continuity.md"))

    def test_nova_scotia_gap(self):
        """Q1796"""
        row = self.one(guide(AMERICA), "Nova Scotia Historical Vital Statistics", "|")
        self.need(row, "Births and deaths", "1864 to 1877", "1 October 1908", "Halifax", "delayed", "church books", "census",
                  "no evidence against the birth", "archives.novascotia.ca/vital-statistics")
        self.assertRegex(row, r"Marriages run on from 1864")

    def test_sent_request_is_noted_as_waiting(self):
        """Q1766"""
        line = self.one(guide(ARCHIVE), "Avoid duplicate sends")
        self.need(line, "`Waiting For`", "`research-state.md`", "`PROCESS.md`")
        self.assertIn("## Waiting For", guide("vault-templates.md"))


class TestPortugal(GuideCase):
    def test_family_words_of_an_entry(self):
        """Q1850"""
        part = section(guide(PORTUGAL), "## What entries say")
        for word, meaning in (("filho legítimo", "married"), ("filho natural", "not married"), ("pai incógnito", "father"),
                              ("neto paterno", "father's"), ("materno", "mother's"), ("avós", "grandparents"),
                              ("padrinhos", "godparents"), ("viúva de X", "late husband"), ("já defunto", "dead"),
                              ("natural de", "born")):
            with self.subTest(word=word):
                self.assertTrue([r for r in rows(part) if f"`{word}`" in r and meaning in r])
        self.assertIn("not the father", lines_with(part, "`viúva de X`")[0])
        self.assertIn("not a place", lines_with(part, "`filho natural`")[0])
        self.assertIn("dicionario.priberam.org", part)

    def test_azores_and_the_route_outside_the_north(self):
        """Q1790"""
        text = guide(PORTUGAL)
        part = section(text, "## Centre, south and islands")
        self.need(part, "Azores", "outside Portugal", "23 December", "a block, not a missing book", "blocked", "Coimbra",
                  "FamilySearch", "2026-12-31", "relative in Portugal", "Tombo.pt")
        self.assertRegex(part, r"Do not (?:use|suggest) a VPN")
        self.assertIn("(#centre-south-and-islands)", text)
        self.need(text, "| Viana do Castelo | Digitarq, code ADVCT |", "| Viseu: north |", "/legacyDocument/ADVCT/1100084")
        south = guide("italy-spain-portugal-sources.md")
        self.assertNotIn("23 December", south)
        self.assertIn("portugal-parish-records.md#centre-south-and-islands", south)


class TestReading(GuideCase):
    def test_corrections_of_one_hand(self):
        """Q1757"""
        part = section(guide(SCANS), "### Corrections of one hand")
        self.need(part, "| Hand | Read | Right | Letter form | Image |", "before the next page", "same hand", "again")
        self.assertGreaterEqual(len(rows(part)), 1)

    def test_entry_over_two_pages(self):
        """Q1852"""
        part = section(guide(SCANS), "### Mark and crop evidence")
        step = self.one(part, "1. Add a row")
        self.need(step, "two pages", "one region for each page", "same entry", "`locator`", "in order", "incomplete",
                  "Set the box around the whole entry with its heading, date, parents and witnesses.")
        self.assertRegex(step, r"on one page needs one region")

    def test_change_of_hand(self):
        """Q1849"""
        part = section(guide(SCANS), "## 3. Visual Verification Protocol (Anti-Hallucination for Handwriting)")
        line = self.one(part, "first and last image")
        self.need(line, "hand", "new hand from image 31, signs Fr. Bento", "scan_log.py", "--known", "no new date or place")
        self.assertRegex(line, r"only inside")

    def test_screenshot_of_a_page(self):
        """Q1851"""
        part = section(guide("iiif-views.md"), "## Ask for browser verification")
        self.need(part, "ask for a permitted download or screenshot", "whole page", "image number", "fills the screen",
                  "lines above and below", "overlap", "terms")
        self.assertEqual(len([line for line in part.splitlines() if line.startswith("> ") and "whole page" in line]), 1)

    def test_ages_that_are_not_completed_years(self):
        """Q1793"""
        part = section(guide(DATING), "## 3. Estimating a Birth Year")
        self.assertIn("age 41 on 4 July 1880 means born from 5 July 1838 through 4 July 1839", part)
        year = self.one(part, "41st year")
        self.need(year, "`im 41. Lebensjahr`", "aetatis", "40", "5 July 1839 through 4 July 1840", "both birth years",
                  "bgb/__2.html")
        asia = self.one(part, "East Asian")
        self.need(asia, "1 at birth", "New Year", "1 or 2 years", "korea.kr")
        self.assertIn("(dating-estimation-and-kin-terms.md#3-estimating-a-birth-year)",
                      lines_with(guide("asia-sources.md"), "5. **Check the calendar.**")[0])

    def test_two_ways_to_count_degrees(self):
        """Q1792"""
        part = section(guide(DATING), "### Degrees of kinship in marriage files")
        table = "\n".join(rows(part))
        self.assertRegex(table, r"(?m)^\| Brother and sister \| 1 \| 2 \|$")
        self.assertRegex(table, r"(?m)^\| First cousins \| 2 \| 4 \|$")
        self.assertRegex(table, r"(?m)^\| Second cousins \| 3 \| 6 \|$")
        self.need(part, "which system", "affinity", "godparent", "own wording", "newadvent.org/cathen/04264a.htm", "1983")
        court = section(guide(PORTUGAL), "## Braga church court files")
        self.assertIn("(dating-estimation-and-kin-terms.md#degrees-of-kinship-in-marriage-files)", court)


class TestStartAndPapers(GuideCase):
    def test_which_record_first(self):
        """Q1801"""
        part = section(guide(STRATEGY), "### Which record to get first")
        table = rows(part)
        self.assertEqual(len(table), 4)
        for row, words in zip(table, (("name", "home"), ("death", "death record"), ("marriage", "marriage", "parents"),
                                      ("birth", "baptism", "parents"))):
            self.need(row, *words)
        self.need(part, "country and year", "already", "(worldwide-sources.md", "portugal-parish-records.md#get-back-to-before-1911")
        self.assertLess(len(part.split()), 230)

    def test_ten_archive_words(self):
        """Q1802"""
        text = guide(ARCHIVE)
        part = section(text, "### Ten archive words")
        self.assertLess(text.index("### Ten archive words"), text.index("### Choosing the custodian and channel"))
        table = rows(part)
        self.assertEqual(len(table), 10)
        for row, word in zip(table, ("Fonds", "Inventory", "File", "Folio", "Act number", "Image number", "Index", "Extract",
                                     "Certified copy", "Duplicate")):
            self.assertTrue(row.startswith(f"| {word}"), row)
        self.need(table[3], "recto", "verso", "16v")
        self.need(part, "image 19", "different numbers")
        self.assertIn("(archive-requests-interviews-photos.md#ten-archive-words)", section(guide(STRATEGY), "## 5. Citations"))

    def test_box_of_papers(self):
        """Q1772"""
        part = section(guide(ARCHIVE), "### A box of papers")
        self.need(part, "ten papers", "names, dates or stamps", "whole sheet", "back", "order of the box", "envelope",
                  "Do not ask for a typed list", "already scanned", "living people")

    def test_old_notebooks(self):
        """Q1756"""
        part = section(guide(ARCHIVE), "### Old notebooks from an archive")
        self.need(part, "seen in the original", "book and folio", "confirmed", "corrected", "not found", "Keep the old note",
                  "`Proven`")
        self.assertGreaterEqual(len(rows(part)), 3)

    def test_picture_in_a_report(self):
        """Q1816"""
        part = section(guide("family-tree-pictures.md"), "## Put a picture in a report")
        self.need(part, "ancestor_fan.py", "-o fan.svg", "family_tree.py", "PNG", "evidence table", "--check-only")
        figure = re.search(r'<figure class="docfig">.*?</figure>', part, re.S).group(0)
        self.assertIn(".docfig", (ROOT / "assets/report.template.html").read_text(encoding="utf-8"))
        ged = ("0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n0 @I1@ INDI\n1 NAME Ada /Roe/\n1 SEX F\n1 BIRT\n2 DATE 1801\n"
               "1 DEAT\n2 DATE 1870\n1 FAMC @F1@\n0 @I2@ INDI\n1 NAME Tom /Roe/\n1 SEX M\n1 BIRT\n2 DATE 1770\n1 DEAT\n"
               "2 DATE 1830\n1 FAMS @F1@\n0 @F1@ FAM\n1 HUSB @I2@\n1 CHIL @I1@\n0 TRLR\n")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "family.ged").write_text(ged, encoding="utf-8")
            page = folder / "report.html"
            page.write_text(f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Roe</title></head>'
                            f"<body><main><h1>Roe</h1>{figure}</main></body></html>", encoding="utf-8")

            def run(script, *args):
                return subprocess.run([sys.executable, str(ROOT / "scripts" / script), *args], cwd=tmp, capture_output=True,
                                      text=True, encoding="utf-8")

            check = ("build_pdf.py", "--html", str(page), "--check-only")
            self.assertNotEqual(run(*check).returncode, 0)  # The picture is not there yet.
            drawn = run("ancestor_fan.py", "family.ged", "--person", "@I1@", "-o", "fan.svg")
            self.assertEqual(drawn.returncode, 0, drawn.stderr)
            checked = run(*check)
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)


if __name__ == "__main__":
    unittest.main()
