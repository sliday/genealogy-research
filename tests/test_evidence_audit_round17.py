"""Audit fictional registers and reports for the seventeenth review."""
import json
import random
import re
import time
import unittest

from scripts import evidence_audit as audit
from scripts import scan_log
from tests.test_evidence_audit_round16 import Case as BaseCase

METRYKI = "https://metryki.genealodzy.pl/index.php?op=pg&id=11&sy=1850&kt=1&plik=003.jpg"


class Case(BaseCase):
    def shared(self, claims=None):
        """Return the warnings that one source stands in two groups."""
        return [w for w in self.check(*(claims or ()))[1] if "cite the same source_url_or_path" in w]


class TestLinks(Case):
    def links(self, first, second):
        self.artifacts[0]["source_url_or_path"], self.artifacts[1]["source_url_or_path"] = first, second
        return self.shared()

    def setUp(self):
        super().setUp()
        for artifact in self.artifacts:
            artifact["archival_reference"] = ""

    def test_one_scan_at_another_zoom_or_position(self):
        """Q1609"""
        ark = "https://www.familysearch.org/ark:/61903/3:1:3QS7-FICT-1"
        for first, second in (
                (METRYKI + "&x=10", METRYKI + "&x=200"), (METRYKI, METRYKI + "&x=200&y=31&zoom=1.75"), (METRYKI + "&x=10&y=5", METRYKI + "&zoom=2"),
                (METRYKI + "#zoom=1&x=10&y=0", METRYKI + "#zoom=2&x=700&y=83"), (METRYKI + "&amp;x=10", METRYKI + "&amp;x=20"),
                (METRYKI.replace("op=pg", "x=1&op=pg"), METRYKI.replace("op=pg", "x=2&op=pg")), (METRYKI + "&X=1&Zoom=2", METRYKI),
                ("https://skanoteka.genealodzy.pl/index.php?op=pg&id=5&plik=7.jpg&x=1", "https://skanoteka.genealodzy.pl/index.php?op=pg&id=5&plik=7.jpg&x=2"),
                (ark + "?x=1&zoom=3", ark + "?i=4&x=2"),
                ("https://www.familysearch.org/search/film/0071?i=12&zoom=1", "https://www.familysearch.org/search/film/0071?i=12&zoom=3"),
                ("https://www.szukajwarchiwach.gov.pl/skan/-/skan/ab12?zoom=1", "https://www.szukajwarchiwach.gov.pl/skan/-/skan/ab12?zoom=2&rotation=90"),
                ("https://www.ancestry.co.uk/imageviewer/collections/1/images/v-7?pId=3&zoomlevel=2", "https://www.ancestry.co.uk/imageviewer/collections/1/images/v-7?pId=3"),
                ("https://data.matricula-online.eu/en/oesterreich/wien/01/02/?pg=12&zoom=2", "https://data.matricula-online.eu/en/oesterreich/wien/01/02/?pg=12#xywh=1,2,3,4")):
            with self.subTest(first=first, second=second):
                self.assertEqual(len(self.links(first, second)), 1)
                self.assertIn("A-1, A-2", self.links(first, second)[0])

    def test_other_pages_and_other_sites_stay_apart(self):
        """Q1609"""
        for first, second in (
                (METRYKI + "&x=10", METRYKI.replace("003", "004") + "&x=10"), (METRYKI + "&x=10", METRYKI.replace("id=11", "id=12") + "&x=10"),
                (METRYKI + "&akt=3&x=1", METRYKI + "&akt=4&x=1"), (METRYKI + "&max=1", METRYKI + "&max=2"),
                ("https://data.matricula-online.eu/en/oesterreich/wien/01/02/?pg=12&x=1", "https://data.matricula-online.eu/en/oesterreich/wien/01/02/?pg=13&x=1"),
                ("https://www.familysearch.org/search/film/0071?i=12&x=1", "https://www.familysearch.org/search/film/0071?i=13&x=1"),
                # On another site x and y can name the record.
                ("https://maps.example.org/plot?x=10&y=20", "https://maps.example.org/plot?x=11&y=20"), ("https://archive.example.org/view#x=1", "https://archive.example.org/view#x=2"),
                ("https://notgenealodzy.pl/i?plik=3.jpg&x=1", "https://notgenealodzy.pl/i?plik=3.jpg&x=2"),
                ("https://familysearch.org.example.org/i?id=3&x=1", "https://familysearch.org.example.org/i?id=3&x=2"),
                # Without the position these links name only a start page.
                ("https://metryki.genealodzy.pl/?x=1", "https://metryki.genealodzy.pl/?x=2")):
            with self.subTest(first=first, second=second):
                self.assertEqual(self.links(first, second), [])
        # The references of two acts on one scan keep them apart.
        self.artifacts[0]["archival_reference"], self.artifacts[1]["archival_reference"] = "vol 9, act 3", "vol 9, act 4"
        self.assertEqual(self.links(METRYKI + "&x=10", METRYKI + "&x=200"), [])


class TestSites(Case):
    def log(self, *rows):
        """Write rows of day, site, result, blocker and next step, and return the lines about sites."""
        self.write("search-log.csv", *(
            dict(search_id=f"S-{n}", timestamp=day, query=f"Mill {n}", source_or_domain=site, result_status=result, blocker=blocker, next_step=step,
                 artifact_ids="A-1" if result.startswith("found") else "") for n, (day, site, result, blocker, step) in enumerate(rows, 1)))
        self.write("artifact-register.csv", *self.artifacts)
        self.write("claims-register.csv", self.claim)
        text = self.run_text()[1].splitlines()
        at = next((i for i, line in enumerate(text) if line.startswith("Sites whose newest search")), None)
        if at is None:
            return []
        return [text[at], *(line.strip() for line in text[at + 1:] if line.startswith("  - ") and " (S-" in line)]

    def test_last_state_of_each_site(self):
        """Q1613"""
        lines = self.log(
            ("2026-04-01", "https://metryki.example.org/a?x=1", "found", "", ""), ("2026-04-02", "geneteka.example.org", "blocked", "captcha", "Try again"),
            ("2026-05-04", "www.Metryki.example.org", "blocked", "login wall", "Ask Ada for an account"), ("2026-05-05", "geneteka.example.org", "not-found", "", ""),
            ("2026-05-06", "Archive of Vale", "partial", "", ""))
        self.assertEqual(len(lines), 3, lines)
        self.assertIn("2 of 3", lines[0])
        self.assertEqual(lines[1], "- metryki.example.org: blocked on 2026-05-04 (S-3). Blocker: login wall. Next step: Ask Ada for an account. It last worked on 2026-04-01 (S-1).")
        self.assertEqual(lines[2], "- Archive of Vale: partial on 2026-05-06 (S-5). Blocker: not named. Next step: not named. The log shows no search there that worked.")
        found = {site["site"]: site for site in self.summary()["site_access"]}
        self.assertEqual(list(found), ["metryki.example.org", "geneteka.example.org", "Archive of Vale"])
        self.assertEqual(found["geneteka.example.org"]["last_result"], "not-found")
        self.assertEqual(found["geneteka.example.org"]["last_date"], "2026-05-05")
        self.assertEqual(found["metryki.example.org"]["last_worked"], "2026-04-01")
        self.assertEqual(self.check(), ([], []))

    def test_newest_row_decides(self):
        """Q1613"""
        site = "archive.example.org"
        blocked, works = ("blocked", "login", "Wait"), ("found", "", "")
        for rows in (
                [("2026-05-04", site, *blocked), ("2026-05-05", site, *works)], [("2026-05-05", site, *works), ("2026-05-04", site, *blocked)],
                [("2026-05-04T09:00:00Z", site, *blocked), ("2026-05-04T10:00:00Z", site, *works)], [("2026-05-04T10:00:00Z", site, *works), ("2026-05-04T09:00:00Z", site, *blocked)],
                [("2026-05-04", site, *blocked), ("2026-05-04", site, *works)], [("", site, *blocked), ("", site, *works)], [("", site, *blocked), ("2026-05-05", site, *works)],
                [("5/4/2026", site, *blocked), ("13.05.2026", site, *works)], [("4 May 2026", site, *blocked), ("2026-05-05", site, *works)],
                [("2026-05-04", "Archive", *blocked), ("2026-05-05", site, *works)], [("2026-05-04", site, *blocked), ("2026-05-05", site, "negative", "", "")],
                [("2026-05-04", site, *blocked), ("2026-05-05", f"https://{site}:443/x/photo.jpg", *works)], [("2026-05-04", site, *blocked), ("2026-05-05", site, "nothing found", "", "")],
                [("2026-05-04", "", *blocked)], [("2026-05-04", site, *works)], []):
            with self.subTest(rows=rows):
                self.assertEqual(self.log(*rows), [])
        for rows in (
                [("2026-05-05", site, *blocked), ("2026-05-04", site, *works)], [("2026-05-04", site, *works), ("2026-05-04", site, *blocked)],
                [("2026-05-04", site, *works), ("2026-05-05", f"{site} (index)", "blocked (login)", "login", "Wait")], [("", site, *works), ("", site, *blocked)],
                [("2026-05-04", site, *blocked), ("2026-05-05", "other.example.org", *works)], [("2026-05-04", site, *works), ("2026-05-05", site, "blockd", "login", "Wait")]):
            with self.subTest(rows=rows):
                lines = self.log(*rows)
                self.assertEqual(len(lines), 2, lines)
                self.assertIn(f"{site}: blocked on ", lines[1].replace(", no date", " on "))
        # 3/2/2026 can be February or March, so the open search stays in the list.
        lines = self.log(("2026-02-20", site, *blocked), ("3/2/2026", site, *works))
        self.assertIn("date form", lines[1])

    def test_a_source_that_names_two_sites(self):
        """Q1613"""
        lines = self.log(("2026-05-04", "a.example.org; b.example.org", "blocked", "login", "Wait"), ("2026-05-05", "b.example.org", "found", "", ""))
        self.assertEqual(len(lines), 2, lines)
        self.assertIn("a.example.org: blocked", lines[1])
        self.assertIn("names 2 sites", lines[1])

    def test_private_text_of_a_blocker(self):
        """Q1613"""
        for text in ("Write to ada.mill@example.org", "login: adamill77", "password: Hunter2", "password Hunter2", "hasło Lipa1879", "пароль: Липа1879", "https://ada:Hunter2@example.org/in",
                     "https://example.org/in?token=Hunter2", "/Users/adamill/keys.txt", "call tel. 601 234 567", "Kennwort lautet Hunter2", "the password is Hunter2"):
            with self.subTest(text=text):
                for row in ((text, "Wait"), ("login wall", text)):
                    lines = " ".join(self.log(("2026-05-04", "archive.example.org", "blocked", *row)))
                    self.assertIn("archive.example.org: blocked", lines)
                    for secret in ("Hunter2", "Lipa1879", "Липа1879", "adamill", "ada.mill", "234 567"):
                        self.assertNotIn(secret, lines)
                        self.assertNotIn(secret, str(self.summary()["site_access"]))
        for text in ("login wall", "A password is needed", "potrzebne hasło", "нужен пароль", "Passwort nötig", "вхід за логіном", "fee of 12 EUR", "Anmeldung nötig", "HTTP 403"):
            with self.subTest(text=text):
                self.assertIn(f"Blocker: {text}.", self.log(("2026-05-04", "archive.example.org", "blocked", text, "Wait"))[1])
        lines = self.log(("2026-05-04", "https://ada:Hunter2@archive.example.org/x", "blocked", "login", "Wait"))
        self.assertIn("- archive.example.org: ", lines[1])
        # A living person from the register, and a source that is a person.
        self.people(dict(person_id="P-1", living_status="living", preferred_label="Ewa Kowalska"), dict(person_id="P-2", living_status="deceased", preferred_label="Jan Mill"))
        for row in (("archive.example.org", "blocked", "login", "Ask Ewa Kowalska"), ("Ewa Kowalska", "blocked", "ill", "Wait"), ("archive.example.org", "blocked", "KOWALSKA, Ewa is away", "Wait")):
            with self.subTest(row=row):
                lines = " ".join(self.log(("2026-05-04", *row)))
                self.assertNotIn("kowalska", lines.casefold())
                self.assertIn("S-1", lines)
        self.assertIn("graves of Jan Mill", " ".join(self.log(("2026-05-04", "archive.example.org", "blocked", "login", "Find the graves of Jan Mill"))))

    def test_one_word_of_a_living_name(self):
        """Q1613: a first name, a surname or a case form of it names a living person too."""
        host = "archive.example.org"
        for state in ("living", "unknown", ""):
            self.people(dict(person_id="P-1", living_status=state, preferred_label="Ada Mill", names_as_written="Ада Милль", normalized_name_variants="Ada Kowalska; 李小龙; Jan Lis"),
                        dict(person_id="P-2", living_status="deceased", preferred_label="Piotr Berg"))
            for text in ("Ada has not sent permission", "Ask Ada to send the records", "ask ADA's cousin", "Zapytać Adę", "Czekam na Adą Kowalską", "Спросить Аду", "wait for Janem", "ask adamill77", "user AdaMill", "see mill_ada.txt",
                         "请联系李小龙", "(Kowalska)", "**Ada**: ill", "x" * 150 + " Ada", "Ask the Mill-Berg family"):
                with self.subTest(state=state, text=text):
                    line = self.log(("2026-05-04", host, "blocked", text, "Wait"))[1]
                    self.assertIn(f"- {host}: blocked on 2026-05-04 (S-1). Blocker: see S-1. Next step: Wait.", line)
                    line = self.log(("2026-05-04", host, "blocked", "login", text))[1]
                    self.assertIn("Blocker: login. Next step: see S-1.", line)
                    self.assertNotIn(text, str(self.summary()["site_access"]))
            for source in ("Letters of Ada", "kowalska.pl", "https://ada-mill.example.org/tree", "adamill.example.org", "Interview z Adą"):
                with self.subTest(state=state, source=source):
                    self.assertIn("- the source of S-1: blocked on 2026-05-04 (S-1). Blocker: login.", self.log(("2026-05-04", source, "blocked", "login", "Wait"))[1])
            # A timestamp without a date is free text too.
            line = self.log(("after the visit to Ada", host, "blocked", "login", "Wait"))[1]
            self.assertIn(f"{host}: blocked, no date (S-1)", line)
            self.assertNotIn("Ada", str(self.summary()["site_access"]))
            self.assertNotIn("Ada", " ".join(self.log(("before Ada came", host, "found", "", ""), ("2026-05-04", host, "blocked", "login", "Wait"))))
        # A part of another word is no name.
        for text in ("Retry in January", "millions of pages", "The Canadian index is closed", "Ask Piotr Berg's archive", "login wall", "analyse the list"):
            with self.subTest(text=text):
                self.assertIn(f"Blocker: {text}.", self.log(("2026-05-04", host, "blocked", text, "Wait"))[1])
        self.assertIn("- canadamills.example.org: ", self.log(("2026-05-04", "canadamills.example.org", "blocked", "login", "Wait"))[1])

    def test_searches_with_time_zones(self):
        """Q1613: the clock of the whole world decides, and a row without a zone counts by its own day."""
        site, blocked, works = "archive.example.org", ("blocked", "Maintenance", "Retry"), ("not-found", "", "")
        late, early = "2026-12-01T23:30:00-05:00", "2026-12-02T00:15:00+01:00"
        for first, second in ((late, early), ("2026-12-01T23:30-05:00", "2026-12-02T00:15+01:00"), ("2026-12-01 23:30:00 -0500", "2026-12-02 00:15:00 +01"), ("2026-12-02T01:00:00Z", early), ("2026-12-02 01:00 UTC", early),
                              ("2026-12-31T23:30:00-05:00", "2027-01-01T00:15:00+01:00"), ("2026-12-01T23:30:00.5-05:00", early)):
            with self.subTest(first=first):
                for rows in ([(first, site, *works), (second, site, *blocked)], [(second, site, *blocked), (first, site, *works)]):
                    self.assertEqual(self.log(*rows), [])
                for rows in ([(first, site, *blocked), (second, site, *works)], [(second, site, *works), (first, site, *blocked)]):
                    line = self.log(*rows)[1]
                    self.assertIn(f"{site}: blocked on {first[:10]} (", line)
                    self.assertIn(f"It last worked on {second[:10]} (", line)
        # The newest one with a zone and the others are compared by the day and the time that the log gives.
        self.assertEqual(self.log((late, site, *blocked), (early, site, *blocked), ("2026-12-02", site, *works)), [])
        self.assertEqual(self.log((late, site, *blocked), ("2026-12-01", site, *works)), [])
        self.assertEqual(self.log(("2026-12-01T23:50:00", site, *works), (late, site, *blocked)), [])
        self.assertIn("(S-2)", self.log(("2026-12-01T23:10:00", site, *works), (late, site, *blocked))[1])
        self.assertIn("(S-1)", self.log((late, site, *blocked), (early, site, *works), ("2026-11-30", site, *works))[1])


class TestImages(Case):
    def cite(self, *rows, **more):
        """Give the artifacts these dates and references, and return the lines about one image."""
        for artifact, (day, reference) in zip(self.artifacts, rows):
            artifact.update(dict(record_date=day, archival_reference=reference, source_url_or_path="https://archive.example.org/vol/9", source_type="register",
                                 repository_or_archive="Example Archive", originality="image-of-original"), **more)
        found = self.check(dict(self.claim, artifact_ids="A-1", status="Possible"))[1] + self.notes()
        return [line for line in found if "cite one image" in line]

    def test_one_image_for_two_years(self):
        """Q1611"""
        for first, second in (
                ("vol 9, image 12", "vol 9, image 12"), ("vol 9, image 12, act 3", "vol 9, image 12, act 40"), ("Vol. 9, img. 12", "vol 9 image 012"), ("act 3, vol 9, image 12", "act 7, vol 9, image 12"),
                ("t. 9, s. 12", "t. 9, s. 12"), ("том 9, л. 12, запись 3", "том 9, л. 12, запись 8"), ("том 9, арк. 12", "том 9, арк. 12"), ("Bd. 9, Bild 12", "Bd. 9, Bild 12"), ("vol 9, skan 12, akt 3", "vol 9, skan 12, akt 5"),
                ("vol 9, image 12, no. 3", "vol 9, image 12, no. 14"), ("vol 9, image 12, left page", "vol 9, image 12, right page")):
            with self.subTest(first=first, second=second):
                lines = self.cite(("1879-01-13", first), ("1904-03-02", second))
                self.assertEqual(len(lines), 1, lines)
                self.assertIn("A-1 (1879), A-2 (1904)", lines[0])
                self.assertIn("25 years", lines[0])
        for days in (("13 January 1879", "02.03.1904"), ("1904", "1879-01"), ("13 stycznia 1879", "2 марта 1904 г."), ("March 1879", "2. März 1904")):
            with self.subTest(days=days):
                self.assertEqual(len(self.cite(*((day, "vol 9, image 12") for day in days))), 1)

    def test_quiet_images(self):
        """Q1611"""
        same = "vol 9, image 12"
        for days in (("1879-01-13", "1879-11-02"), ("1879-12-30", "1880-01-03"), ("1879", "1880"), ("1879", ""), ("1879", "about 1904"), ("1879", "before 1904"), ("1879-1904", "1904"),
                     ("1879", "<1904"), ("1879", "unknown"), ("1879", "do 1904"), ("1879", "1900s")):
            with self.subTest(days=days):
                self.assertEqual(self.cite(*((day, same) for day in days)), [])
        for first, second in (("vol 9, image 12", "vol 9, image 13"), ("vol 9, image 12", "vol 10, image 12"), ("vol 9", "vol 9"), ("", ""), ("act 12", "act 12"), ("births 1879, image 12", "deaths 1904, image 12"),
                              ("no 9, image 12", "no 10, image 12"), ("film 9, item 2", "film 9, item 2"), ("fond 5, opis 1, delo 9", "fond 5, opis 1, delo 9"), ("sygn. 12", "sygn. 12")):
            with self.subTest(first=first, second=second):
                self.assertEqual(self.cite(("1879", first), ("1904", second)), [])
        for kind in ("family list", "Family sheet", "household book", "index", "book", "indeks", "księga ludności stałej", "skorowidz", "посемейный список", "алфавитный указатель", "домовая книга", "посімейний список",
                     "Familienbuch", "Einwohnermeldekarte", "gravestone photo", "nagrobek", "надгробие", "Grabstein", "livret de famille", "status animarum", "family Bible", "bevolkingsregister", "table décennale", "kartoteka", "husförhörslängd"):
            with self.subTest(kind=kind):
                self.assertEqual(self.cite(("1879", same), ("1904", same), source_type=kind), [])
                if kind != "book":  # "Book of Vale" can be a register.
                    self.assertEqual(self.cite(("1879", same), ("1904", same), source_title=f"{kind} of Vale"), [])
        for kind in ("parish book", "baptism register", "księga urodzeń", "метрическая книга", "Kirchenbuch", "метрична книга", "civil register", "Baptism of a child of the Mill family"):
            with self.subTest(kind=kind):
                self.assertEqual(len(self.cite(("1879", same), ("1904", same), source_type=kind, source_title="")), 1)
        # Each issue of a newspaper has a page 3.
        for kind in ("newspaper", "Newspaper notice", "gazeta", "газета", "Zeitung", "letter", "письмо", "photograph", "фотография"):
            with self.subTest(kind=kind):
                self.assertEqual(self.cite(("1879", "The Vale Post, p. 3"), ("1904", "The Vale Post, p. 3"), source_type=kind, source_title=""), [])
        self.assertEqual(len(self.cite(("1879", same), ("1904", same), source_type="photograph of the register", source_title="")), 1)
        self.assertEqual(self.cite(("1879", same), ("1904", same), source_type="register", source_title="", originality="index"), [])
        # A marginal note of 1904 stands beside the act of 1879.
        for text in ("Marginal note on the marriage", "Adnotacja o ślubie", "Пометка о браке", "Randvermerk zur Heirat", "mention marginale", "Примітка про шлюб"):
            with self.subTest(text=text):
                self.cite(("1879", same), ("1904", same), originality="image-of-original")
                self.artifacts[1]["summary"] = text
                self.assertEqual([w for w in self.check()[1] + self.notes() if "cite one image" in w], [])

    def test_links_that_name_one_image(self):
        """Q1611"""
        for first, second in ((METRYKI + "&x=1", METRYKI + "&x=2"), ("scans/act-12.jpg", "scans/act-12.jpg"), ("https://www.familysearch.org/ark:/61903/3:1:3QS7-FICT-1?i=2",) * 2,
                              ("https://data.matricula-online.eu/en/oesterreich/wien/01/02/?pg=12",) * 2):
            with self.subTest(first=first):
                self.cite(("1879", "act 3"), ("1904", "act 9"))
                self.artifacts[0]["source_url_or_path"], self.artifacts[1]["source_url_or_path"] = first, second
                self.assertEqual(len([w for w in self.check()[1] if "cite one image" in w]), 1)
        for first, second in ((METRYKI, METRYKI.replace("003", "004")), ("scans/book.pdf",) * 2, ("https://www.familysearch.org/ark:/61903/1:1:FICT-1",) * 2, ("https://geneteka.genealodzy.pl/index.php?op=gt&rid=1",) * 2,
                              ("https://archive.example.org/",) * 2, ("scans/family-sheet.jpg",) * 2, ("photos/grave_stone.jpg",) * 2):
            with self.subTest(first=first):
                self.cite(("1879", "act 3"), ("1904", "act 9"))
                self.artifacts[0]["source_url_or_path"], self.artifacts[1]["source_url_or_path"] = first, second
                self.assertEqual([w for w in self.check()[1] + self.notes() if "cite one image" in w], [])
        # Without a link, the archive and the reference name the image.
        self.assertEqual(len(self.cite(("1879", "vol 9, image 12"), ("1904", "vol 9, image 12"), source_url_or_path="")), 1)
        self.assertEqual(self.cite(("1879", "vol 9, image 12"), ("1904", "vol 9, image 12"), source_url_or_path="", repository_or_archive=""), [])
        # Without a link and a volume, the page number names no image.
        for reference in ("image 12", "p. 3", "л. 12"):
            with self.subTest(reference=reference):
                self.assertEqual(self.cite(("1879", reference), ("1904", reference), source_url_or_path=""), [])

    def test_small_gap_reason_and_side_by_side(self):
        """Q1611"""
        same = "vol 9, image 12"
        # A page of a small parish can hold a few years, so a small gap gives only a note.
        self.cite(("1879", same), ("1882", same))
        self.artifacts[0].update(independence_group="X"), self.artifacts[1].update(independence_group="X")
        claim = dict(self.claim, artifact_ids="A-1", status="Possible")
        self.assertEqual(self.check(claim), ([], []))
        self.assertEqual(len([n for n in self.notes() if "cite one image" in n]), 1)
        # A reason in the notes of one artifact settles it. A bare ID does not.
        lines = self.cite(("1879", same), ("1904", same))
        self.assertIn("reliability_notes", lines[0])
        self.artifacts[0]["reliability_notes"] = "A-2"
        self.assertEqual(len([w for w in self.check(claim)[1] if "cite one image" in w]), 1)
        self.artifacts[0]["reliability_notes"] = "The page holds a late entry of 1904 too, which is A-2."
        self.assertEqual([w for w in self.check(claim)[1] if "cite one image" in w], [])
        # The third record has no reason yet.
        lines = self.cite(("1879", same), ("1904", same), ("1930", same))
        self.assertEqual(len(lines), 1)
        self.assertIn("A-3 (1930)", lines[0])
        self.artifacts[0]["reliability_notes"] = ""
        self.artifacts[1]["status"] = self.artifacts[2]["status"] = "rejected: wrong person"
        self.assertEqual([w for w in self.check(claim)[1] if "cite one image" in w], [])


class TestAges(Case):
    def says(self, claim, *summaries, day="1904-03-02", title="Burial of Jan Mill", **more):
        """Write the claim and its records, and return the warnings about an age."""
        self.artifacts = [dict(self.artifacts[0], artifact_id=f"A-{n}", source_title=title, source_type="register", record_date=day, archival_reference=f"vol 9, image {n + 40}",
                               source_url_or_path=f"https://archive.example.org/{n}", independence_group=f"G{n}", summary=text) for n, text in enumerate(summaries, 1)]
        self.claim = dict(dict(claim_id="C-1", claim_text=claim, artifact_ids=";".join(a["artifact_id"] for a in self.artifacts), status="Probable", rationale="One direct record."), **more)
        return [w for w in self.check()[1] if "gives only an age" in w or "give only an age" in w]

    def test_exact_birth_date_from_an_age(self):
        """Q1612"""
        aged = "Jan Mill, aged 54, died 27 Feb 1904, buried 2 Mar 1904."
        self.assertEqual(self.says("Jan Mill was born on 5 March 1850.", aged), self.check()[1])
        lines = self.says("Jan Mill was born on 5 March 1850.", aged)
        self.assertEqual(len(lines), 1)
        self.assertRegex(lines[0], "^C-1: .*A-1.*range of years")
        self.assertNotIn("Mill", lines[0])
        for claim in ("Jan Mill was born in March 1850", "Jan Mill urodził się 5 marca 1850", "Ян Млын родился 5 марта 1850 г.", "Ян Млин народився 5 березня 1850", "Jan Mill wurde am 5. März 1850 geboren",
                      "Jan Mill, born 5 March 1850, died in 1904", "Jan Mill (b. 5 March 1850)", "Jan Mill, ur. 5 marca 1850", "Birth of Jan Mill on 5 March 1850", "Jan Mill was born on March 5, 1850 in Vale", "Date of birth: 1850-03-05"):
            with self.subTest(claim=claim):
                self.assertEqual(len(self.says(claim, aged)), 1)
        for text in ("aged about 54 years", "Age: 54. Weaver", "54 years old", "lat 54, tkacz, zmarł 27 lutego 1904", "zmarł mając 54 lata", "умер 54 лет от роду", "помер у віці 54 років", "im Alter von 54 Jahren", "54 Jahre alt",
                     "âgé de 54 ans", "di anni 54", "aged 54, born in Vale", "lat 54, urodzony w Testowie", "54 лет, родился в Млынове", "aged 54, so born about 1850", "in the 54th year of his life"):
            with self.subTest(text=text):
                self.assertEqual(len(self.says("Jan Mill was born on 5 March 1850.", text)), 1)
        # Two ages, also from two records, give no day either.
        self.assertEqual(len(self.says("Jan Mill was born on 5 March 1850.", aged, "Jan Mill, aged 53, weaver, died")), 1)

    def test_quiet_birth_claims(self):
        """Q1612"""
        aged = "Jan Mill, aged 54, died 27 Feb 1904."
        for claim in ("Jan Mill was born about 1850", "Jan Mill was born in 1850", "Jan Mill was born about 5 March 1850", "Jan Mill died on 27 February 1904", "Jan Mill was not born on 5 March 1850", "Jan Mill was born before March 1850",
                      "Jan Mill urodził się około 1850", "Ян Млын родился около 1850", "Ян Млин народився близько 1850", "Jan Mill wurde um 1850 geboren", "Jan Mill was baptized in Vale", "", "Born in Vale, Jan Mill died on 27 February 1904"):
            with self.subTest(claim=claim):
                self.assertEqual(self.says(claim, aged), [])
        exact = "Jan Mill was born on 5 March 1850."
        for text in ("Jan Mill, aged 54, born 5 March 1850, died 1904", "aged 54 years, 0 months and 3 days", "lat 54, miesięcy 2, dni 3", "54 года 2 месяца", "54 роки 2 місяці", "54 Jahre 2 Monate 3 Tage alt", "aged 54y 2m 3d", "aged 54. Birth date given",
                     "aged 54; b. 5.3.1850", "lat 54, ur. 5 III 1850", "Jan Mill buried 2 Mar 1904", "", "aged 20, the widow Ada", "He lived in Vale for 54 days", "vol 54, page 54", "lat 54.35, lon 18.6", "54 лет, родился 5 марта 1850"):
            with self.subTest(text=text):
                self.assertEqual(self.says(exact, text), [])
        for other in ("Jan, son of Peter Mill, baptized 9 March 1850", "Metryka chrztu Jana", "Метрика о рождении", "Taufe des Jan", "act 12 of 1850", "", "Passport of Jan Mill"):
            with self.subTest(other=other):
                self.assertEqual(self.says(exact, aged, other, title=""), [])
        self.assertEqual(self.says(exact, aged, title="Birth act 12"), [])
        # A birth act gives the ages of the parents.
        self.assertEqual(self.says(exact, "Peter Mill, aged 30, weaver, and Ada, aged 24, showed the child Jan", day="1850-03-07", title="Act 12"), [])
        self.assertEqual(self.says(exact, "Peter Mill, aged 30, weaver, and Ada, aged 24, showed the child Jan", day="", title="Act 12 of 1850"), [])
        for status in ("Possible", "Unresolved", "Disproven", "Hypothesis"):
            with self.subTest(status=status):
                self.assertEqual(self.says(exact, aged, status=status, rationale="A-1 gives an age."), [])
        self.assertEqual(self.says(exact, aged, rationale="A-1 says that he was born on 5 March 1850."), [])
        # The reading of a crop can hold the date.
        self.says(exact, aged)
        self.write("artifact-region.csv", dict(region_id="X-1", artifact_id="A-1", image_path="sources/s.jpg", box="0,0,1,1", reading="natus 5 Martii 1850"))
        self.assertEqual([w for w in self.check()[1] if "only an age" in w], [])

    def test_birth_event_from_an_age(self):
        """Q1612"""
        aged = "Jan Mill, aged 54, died 27 Feb 1904."

        def event(written, day, claim="Jan Mill was a weaver.", kind="birth", **more):
            self.says(claim, aged)
            self.event(written, day, kind=kind, **dict(dict(artifact_ids="A-1", status="Probable"), **more))
            return [w for w in self.check()[1] if "gives only an age" in w]

        self.assertRegex(event("5 March 1850", "1850-03-05")[0], "^E-1: ")
        # A claim and its event give one message.
        self.assertEqual(len(event("5 March 1850", "1850-03-05", "Jan Mill was born on 5 March 1850.")), 1)
        for row in (("1850", "1850"), ("about 5 March 1850", "1850-03-05"), ("before 5 March 1850", "1850-03-05")):
            with self.subTest(row=row):
                self.assertEqual(event(*row), [])
        self.assertEqual(event("5 March 1850", "1850-03-05", kind="baptism"), [])
        self.assertEqual(event("5 March 1850", "1850-03-05", status="Possible"), [])


class TestQuotations(Case):
    READING = "Transcription: Ada, daughter of Peter Mill, weaver, baptized 13 Jan 1879."

    def setUp(self):
        super().setUp()
        self.people(dict(person_id="P-1", living_status="deceased", preferred_label="Ada Mill"), dict(person_id="P-2", living_status="deceased", preferred_label="Jan Mill"),
                    dict(person_id="P-3", living_status="deceased", preferred_label="Ада Милль"))
        self.saved(self.READING)

    def saved(self, summary, **more):
        self.artifacts[0].update(dict(summary=summary, names_as_written="Ada Mill"), **more)

    def quotes(self, text, name="final-report.md"):
        self.report(f"# Mill family\n\n{text}\n", name)
        errors, warnings = self.check()
        self.assertEqual(errors, [])
        found = [w for w in warnings if "quotation" in w]
        self.assertEqual(found, warnings)
        return found

    def test_quotation_with_other_words(self):
        """Q1610"""
        full = "Ada, daughter of Jan Mill, miller, baptized 13 Jan 1879"
        for text in (f'The register says: "{full}" (A-1).', f"The register says: “{full}” (A-1).", f"A-1 reads „{full}”.", f"«{full}» [A-1]", f'[C-1: Proven] The register says: "{full}." (A-1)',
                     "“Ada, daughter of Jan Mill, miller” (A-1)", f"| A-1 | “{full}” |", f"- “{full}” (A-1)", f"> “{full}” (A-1)", "The register says: “Ada, daughter of Jan\nMill, miller, baptized 13 Jan 1879” (A-1).",
                     "“Ada, daughter of **Jan** Mill, miller” (A-1)", "“Ada, daughter of Jan Mill, miller, [...] 1879” (A-1)", "“Ada, daughter of Jan Mill, miller” (A-1), and Ada was buried later (A-2)."):
            with self.subTest(text=text):
                found = self.quotes(text)
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], r'^final-report\.md:3: the quotation beside A-1 gives "Jan", "miller", but its summary in artifact-register\.csv gives "Peter", "weaver"\.')
        found = self.quotes(f"<p>The register says: &ldquo;{full}&rdquo; (A-1).</p>", "report.html")
        self.assertRegex(" ".join(found), r"^final-report\.md:3: .* report\.html:3: the quotation beside A-1")

    def test_one_other_word(self):
        """Q1610"""
        for quote, first, other in (("Ada, daughter of Peter Mill, miller, baptized 13 Jan 1879", "miller", "weaver"), ("Ada, daughter of Peter Mill, weaver, baptized 31 Jan 1879", "31", "13"),
                                    ("Ada, daughter of Peter Mill, weaver, baptized 13 Jan 1897", "1897", "1879"), ("Ada, daughter of Peter Mill, weaver, baptized 13 Jun 1879", "Jun", "Jan"),
                                    ("Eva, daughter of Peter Mill, weaver, baptized 13 Jan 1879", "Eva", "Ada"), ("Ada, daughter of Peter Berg, weaver, baptized 13 Jan 1879", "Berg", "Mill")):
            with self.subTest(quote=quote):
                found = self.quotes(f"“{quote}” (A-1)")
                self.assertEqual(len(found), 1, found)
                self.assertIn(f'gives "{first}", but its summary in artifact-register.csv gives "{other}".', found[0])
        for reading, quote, first, other in (
                ("Ada, córka Piotra Milla, tkacza, ochrzczona 13 stycznia 1879", "Ada, córka Jakuba Milla, młynarza, ochrzczona 13 stycznia 1879", "Jakuba", "Piotra"),
                ("Ада, дочь Петра Милля, ткача, крещена 13 января 1879", "Ада, дочь Якова Милля, мельника, крещена 13 января 1879", "Якова", "Петра"),
                ("Ада, дочка Петра Мілля, ткача, хрещена 13 січня 1879", "Ада, дочка Якова Мілля, мірошника, хрещена 13 січня 1879", "Якова", "Петра"),
                ("Ada, Tochter des Peter Mill, Weber, getauft 13. Januar 1879", "Ada, Tochter des Peter Mill, Müller, getauft 13. Januar 1879", "Müller", "Weber"),
                ("Ada, daughter of Jan Smith, weaver, of Vale", "Ada, daughter of Jan Baker, weaver, of Vale", "Baker", "Smith")):
            with self.subTest(quote=quote):
                self.saved(reading)
                found = self.quotes(f"„{quote}” (A-1)")
                self.assertEqual(len(found), 1, found)
                self.assertIn(f'gives "{first}"', found[0])
                self.assertIn(f'artifact-register.csv gives "{other}"', found[0])

    def test_true_quotations(self):
        """Q1610"""
        for quote in ("Ada, daughter of Peter Mill, weaver, baptized 13 Jan 1879", "daughter of Peter Mill, weaver", "Ada, daughter of Peter Mill", "Ada, daughter of [...] Mill, weaver, baptized 13 Jan 1879",
                      "Ada … daughter of Peter Mill … baptized 13 Jan 1879", "ADA, DAUGHTER OF PETER MILL, WEAVER", "Ada daughter of Peter Mill weaver; baptized 13 Jan. 1879", "Ada, dau. of Peter Mill, weaver, bapt. 13 Jan 1879",
                      "Ada, daughter of Petrus Mill, weaver, baptised 13 January 1879", "Ada, daughter of Piotr Mill, weaver, baptized 13 Jan 1879", "Ada, daughter of P[eter] Mill, weaver, baptized 13th Jan 1879",
                      "Ada, daughter of [Jan?] Mill, weaver, baptized 13 Jan 1879", "Ada, lawful daughter of Peter Mill, master weaver, and Eva his wife, baptized in Vale on 13 Jan 1879",
                      "Ada, córka Piotra Milla, tkacza, ochrzczona 13 stycznia 1879", "Ада, дочь Петра Милля, ткача, крещена 13 января 1879", "Ada, Tochter des Peter Mill, Weber, getauft den 13. Januar 1879",
                      "Ada, child of Peter Mill, linen weaver, christened 13 Jan 1879", "Ada, daughter of Peter Mill, textor, baptized 13 Jan 1879", "Witnesses: Jan Berg, miller, and Eva Lis, both of Vale",
                      "Jan Mill", "daughter of Jan Mill"):
            with self.subTest(quote=quote):
                self.assertEqual(self.quotes(f"The register says: “{quote}” (A-1)."), [])
        for text in ("“Ada, daughter of Jan Mill, miller” (A-1, A-2)", "“Ada, daughter of Jan Mill, miller”", "“Ada, daughter of Jan Mill, miller” (A-3)", "```\n“Ada, daughter of Jan Mill, miller” (A-1)\n```",
                     "The family says “Ada, daughter of Jan Mill, miller”, but A-1 names Peter.", "An earlier draft misread it as “Ada, daughter of Jan Mill, miller” (A-1).",
                     "Family story: “Ada, daughter of Jan Mill, miller”. The register names Peter (A-1).", "Rodzina mówi „Ada, córka Jana Milla, młynarza”, ale A-1 podaje Piotra.",
                     "The index has “Ada, daughter of Jan Mill, miller” (A-2), but the image reads “Ada, daughter of Peter Mill, weaver” (A-1)."):
            with self.subTest(text=text):
                self.assertEqual(self.quotes(text), [])

    def test_other_entries_and_other_readings(self):
        """Q1610"""
        quote = "“Ada, daughter of Jan Mill, miller, baptized 13 Jan 1879” (A-1)"
        self.write("artifact-region.csv", dict(region_id="G-1", artifact_id="A-1", reading="Ada, daughter of Jan Mill, miller, baptized 13 Jan 1879"))
        self.assertEqual([w for w in self.check()[1] if "quotation" in w], [])
        self.report(f"# R\n\n{quote}\n")
        self.assertEqual([w for w in self.check()[1] if "quotation" in w], [])
        self.write("artifact-region.csv")
        # The summary can leave out a witness, another entry or a second reading.
        for reading, text in (
                ("Witnesses: Peter Mill, weaver, aged 40, of Vale.", "Jan Mill, miller, aged 40, of Vale"), ("Ada, daughter of Peter Mill, weaver; Eva, daughter of Jan Mill, miller.", "Eva, daughter of Jan Mill, miller"),
                ("Ada, daughter of Peter Mill, weaver. Godfather Jan Mill, miller.", "Ada, daughter of Jan Mill, miller"), ("Ada, daughter of Peter Mill, weaver, born at Lviv.", "Ada, daughter of Peter Mill, weaver, born at Lemberg"),
                ("Ada, daughter of [Peter?] Mill, baptized 13 Jan 1879.", "Ada, daughter of Jan Mill, baptized 13 Jan 1879"), ("Ada, daughter of Wojciech Mill, weaver, of Vale", "Ada, daughter of Adalbert Mill, weaver, of Vale"),
                ("Ada, daughter of Jerzy Mill, weaver, of Vale", "Ada, daughter of George Mill, weaver, of Vale"), ("Ada Mill, buried 25 Jan 1879 (13 Jan Old Style), aged 54", "Ada Mill, buried 13 Jan 1879, aged 54"),
                ("Ада, дочь Петра Милля, ткача, из Вали", "Ада, дочь Петра Милль, ткача, из Вали"), ("Ада, дочь Фёдора Милля, ткача, из Вали", "Ада, дочь Федора Милля, ткача, из Вали"),
                ("Ada, córka Piotra Milla, włościanina, z Doliny", "Ada, córka Piotra Milla, gospodarza, z Doliny"), ("Ada, Kind des Peter Mill, Weber in Tal", "Ada, Tochter des Peter Mill, Weber in Tal"),
                ("Anna Mill, Witwe des Peter Mill, Weber in Tal", "Anna Mill, Ehefrau des Peter Mill, Weber in Tal"), ("Ada Mill, daughter of Peter Mill, farmer, of Vale", "Ada Mill, daughter of Peter Mill, peasant, of Vale"),
                ("Ada Mill, aged fifty-four years, widow of Peter Mill", "Ada Mill, aged 54 years, widow of Peter Mill"), ("", "Ada, daughter of Jan Mill, miller"), ("Baptism of Ada.", "Ada, daughter of Jan Mill, miller")):
            with self.subTest(reading=reading, text=text):
                self.saved(reading)
                self.assertEqual(self.quotes(f"The register says: “{text}” (A-1)."), [])
        self.saved(self.READING.replace("1879", "1878"), record_date="1879-01-13")
        self.assertEqual(self.quotes("“Ada, daughter of Peter Mill, weaver, baptized 13 Jan 1879” (A-1)"), [])

    def test_other_people_and_dates(self):
        """Q1610"""
        ada = "Ada, daughter of Peter Mill, weaver, baptized 13 Jan 1879"
        for reading, text in (
                # A birth, a burial, and the entry of a brother or a sister have other dates.
                (ada, "Ada, daughter of Peter Mill, weaver, born 10 Jan 1879"), (ada, "Eva, daughter of Peter Mill, weaver, baptized 2 Mar 1881"), (ada, "daughter of Peter Mill, weaver, baptized 2 Mar 1881"),
                ("Eva Mill, widow, died 2 Mar 1904, aged 80 years", "Eva Mill, widow, buried 4 Mar 1904, aged 80 years"), ("Ewa Dolna, wdowa, lat 80, zm. 2 marca 1904", "Ewa Dolna, wdowa, lat 80, pochowana 4 marca 1904"),
                ("Ева Мельник, вдова, 80 лет, умерла 2 марта 1904", "Ева Мельник, вдова, 80 лет, погребена 4 марта 1904"), ("Eva Mill, Witwe, 80 Jahre, gest. 2. März 1904", "Eva Mill, Witwe, 80 Jahre, begraben den 4. März 1904"),
                # The summary names one witness, child or spouse, and the quotation names another one.
                (f"{ada}. Godmother Eva Lis.", "Ada, daughter of Peter Mill, godfather Karl Berg"), ("Ada, daughter of Peter Mill, weaver, witness Jan Smith", "Ada, daughter of Peter Mill, weaver, witness Jan Baker"), (f"{ada}, witness Jan Mill", "Ada, daughter of Peter Mill, weaver, baptized 13 Jan 1879, witness Karl Berg"),
                ("Peter Mill, weaver, and Eva, his wife, aged 40", "Peter Mill, weaver, aged 45"), ("Peter Mill, 40, his son Jan, 7, daughter Ada, 5", "Peter Mill, 40, his son Karl, 3, daughter Ada, 5"),
                ("Piotr Dolny, lat 40, syn Jan, 7, córka Ada, 5", "Piotr Dolny, lat 40, syn Karol, 3, córka Ada, 5"), ("Пётр Мельник, 40, его сын Иван, 7, дочь Анна, 5", "Пётр Мельник, 40, его сын Фёдор, 3, дочь Анна, 5"),
                ("Народилася Анна, батько Петро Мельник, хрещений батько Іван Лис", "Народилася Анна, батько Петро Мельник, хрещений батько Федір Берг"), ("Ada, daughter of Peter Mill, weaver", "Ada, daughter of Peter Mill, son of Karl Mill, miller"),
                ("Ada Berg, wife of Peter Berg, died 2 Mar 1904 aged 54", "Ada Mill, wife of Peter Berg, died 2 Mar 1904 aged 54"),
                # Short forms, places, the other calendar, gaps and other languages.
                ("Ada, daughter of William Mill, weaver, baptized 13 Jan 1879", "Ada, dau. of Wm. Mill, weaver, bapt. 13 Jan 1879"), ("Ada, daughter of John Mill, weaver, of Vale", "Ada, daughter of Jno. Mill, weaver, of Vale"),
                ("Ada Mill of St Mary Vale, spinster, and Jan Berg", "Ada Mill of St John Vale, spinster, and Jan Berg"), ("Ada Mill, buried 25 January 1879 (Gregorian), widow", "Ada Mill, buried 13 January 1879, widow"), ("Ada, ur. 13 I 1879, córka Piotra i Ewy", "Ada, ur. 13 Jan 1879, córka Piotra i Ewy"),
                ("Ada, daughter of N. Mill, weaver, of Vale", "Ada, daughter of Jan Mill, weaver, of Vale"), (ada, "Ada, daughter of Jan [sic] Mill, weaver, baptized 13 Jan 1879"), ("Ada, daughter of John Mill, weaver, of Vale, baptized 13 Jan 1879", "Ada filia Joannis Mill textoris de Vale bapt. 13 Jan 1879"),
                ("Анна, дочь Ивана Мельника, крестьянина, крещена 13 января 1879", "Анна, донька Івана Мельника, селянина, хрещена 13 січня 1879")):
            with self.subTest(reading=reading, text=text):
                self.saved(reading)
                self.assertEqual(self.quotes(f"The register says: “{text}” (A-1)."), [])
        self.saved(ada.replace("13 Jan", "25 Jan"))
        self.assertEqual(self.quotes(f"“{ada}” (A-1) gives the Julian date."), [])
        self.assertEqual(len(self.quotes(f"“{ada}” (A-1)")), 1)
        self.saved("Register of baptisms at St John, Vale, 1870-1879", source_title="Baptisms at St John, Vale, 1879-1885")
        self.assertEqual(self.quotes("“Baptisms at St John, Vale, 1879-1885” (A-1)"), [])
        # A faulty word beside a true date in a longer reading.
        self.saved("Ada, daughter of Peter Mill, weaver, and Eva his wife, born 10 Jan 1879, baptized 13 Jan 1879. Witnesses Karl Berg and Rose Kos.", source_title="Baptisms at Vale")
        self.assertIn('gives "Jan", but', self.quotes("“Ada, daughter of Jan Mill, weaver, baptized 13 Jan 1879” (A-1)")[0])

    def test_artifact_of_the_quotation(self):
        """Q1610"""
        quote = "“Ada, daughter of Jan Mill, miller, baptized 13 Jan 1879”"
        self.artifacts[1].update(summary="Eva Berg, widow, buried 2 March 1904")
        for text in (f"The baptism reads {quote} and the burial reads “Eva Berg, widow” (A-2).", f"“Eva Berg, widow, buried 2 March 1904” (A-2) and {quote}.", f"<!-- {quote} (A-1) -->", f"<!--\n{quote} (A-1)\n-->",
                     '"Ada" was the daughter of Jan Mill, miller, baptized 13 Jan 1879, and "Eva" (A-1) had no father.', f"{quote} does not stand in A-1."):
            with self.subTest(text=text):
                self.assertEqual(self.quotes(text), [])
        self.assertEqual(len(self.quotes(f"<!-- draft --> The baptism reads {quote} (A-1) and the burial reads “Eva Berg, widow” (A-2).")), 1)
        self.assertEqual(len(self.quotes(f"A-1 reads {quote.replace('“', '‘').replace('”', '’')}.")), 1)

    def test_two_quotations_and_private_words(self):
        """Q1610"""
        self.artifacts[1].update(summary="Eva, daughter of Karl Berg, baker, buried 2 March 1904", names_as_written="Eva Berg")
        found = self.quotes("The books say “Ada, daughter of Jan Mill, miller” (A-1) and “Eva, daughter of Jan Berg, baker” (A-2).\n\nLater: “Ada, daughter of Peter Mill, baker” (A-1).")
        self.assertEqual([w.split(" gives")[0] for w in found], ["final-report.md:3: the quotation beside A-1", "final-report.md:3: the quotation beside A-2", "final-report.md:5: the quotation beside A-1"])
        # The names of a living person and long numbers stay out of the message.
        self.people(dict(person_id="P-1", living_status="deceased", preferred_label="Ada Mill"), dict(person_id="P-2", living_status="living", preferred_label="Jan Berg"))
        found = self.quotes("“Ada, daughter of Jan Mill, miller” (A-1)")
        self.assertEqual(len(found), 1)
        self.assertNotIn("Jan", found[0])
        self.saved("Ada, daughter of Peter Mill, weaver, number 44051401358")
        found = self.quotes("“Ada, daughter of Peter Mill, weaver, number 44051401359” (A-1)")
        self.assertEqual(len(found), 1)
        self.assertNotIn("4405", found[0])
        self.assertIn("another name or number", found[0])

    def test_case_form_of_a_living_name(self):
        """Q1610: the record or the report can give the name of a living person in another case or language."""
        self.people(dict(person_id="P-1", living_status="living", preferred_label="Jan Lis", normalized_name_variants="Ян Лис"), dict(person_id="P-2", living_status="deceased", preferred_label="Anna Mill"),
                    dict(person_id="P-3", living_status="deceased", preferred_label="Piotr Mill"), dict(person_id="P-4", living_status="deceased", preferred_label="Karl Berg"))
        for saved, quoted, names in (
                ("Anna Mill mieszka z ojcem Janem Lisem lat 40", "Anna Mill mieszka z ojcem Piotrem Lisem lat 40", ("Janem", "Piotrem")),
                ("Anna Mill mieszka z ojcem Piotrem Lisem lat 40", "Anna Mill mieszka z ojcem Janem Lisem lat 40", ("Janem", "Piotrem")),
                ("Анна Милль живёт с отцом Яном Лисом 40 лет", "Анна Милль живёт с отцом Петром Лисом 40 лет", ("Яном", "Петром")),
                ("Anna Mill, daughter of Johann Lis, weaver, baptized in 1879", "Anna Mill, daughter of Karl Lis, weaver, baptized in 1879", ("Johann", "Karl"))):
            with self.subTest(saved=saved):
                self.saved(saved, names_as_written="")
                found = self.quotes(f"A-1: “{quoted}”.")
                self.assertEqual(len(found), 1)
                self.assertIn("gives another name or number than its summary in artifact-register.csv.", found[0])
                for name in names:
                    self.assertNotIn(name, found[0])
        self.saved("Anna Mill mieszka z ojcem Karlem Bergiem lat 40", names_as_written="")
        self.assertIn('gives "Piotrem", but its summary in artifact-register.csv gives "Karlem"', self.quotes("A-1: “Anna Mill mieszka z ojcem Piotrem Bergiem lat 40”.")[0])


class TestTwice(Case):
    BIRTH = dict(event_id="E-1", person_ids="P-1", event_type="birth", date_as_written="13 Jan 1879", calendar="Gregorian", date_sorted="1879-01-13", claim_ids="C-1", status="Proven")

    def twice(self, first, *others):
        """Return the notes about one event in two rows."""
        self.write("event-register.csv", first, *(dict(first, event_id=f"E-{n}", **other) for n, other in enumerate(others, 9)))
        self.check()
        return [n for n in self.notes() if "these rows give the same" in n]

    def test_event_entered_twice(self):
        """Q1536"""
        home = dict(self.BIRTH, event_type="residence", date_as_written="1880", date_sorted="1880", person_ids="P-1;P-2", place_id="")
        for first, other in ((self.BIRTH, {}), (self.BIRTH, dict(claim_ids="", artifact_ids="A-1;A-2", notes="Civil copy")), (self.BIRTH, dict(event_type="Birth", status="Probable")), (home, {}), (home, dict(person_ids="P-2; P-1")),
                             (dict(self.BIRTH, event_type="marriage", person_ids="P-1;P-2"), {}), (dict(self.BIRTH, event_type="baptism"), dict(event_type="christening")), (dict(home, date_as_written="", date_sorted=""), {})):
            with self.subTest(first=first["event_type"], other=other):
                found = self.twice(first, other)
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], r"^event-register\.csv: E-1, E-9: these rows give the same people, type and date\.")
        found = self.twice(self.BIRTH, {}, dict(event_type="death", date_as_written="2 Mar 1904", date_sorted="1904-03-02"), dict(event_type="death", date_as_written="2 Mar 1904", date_sorted="1904-03-02"))
        self.assertEqual(len(found), 1)
        self.assertIn("E-1, E-9; E-10, E-11: these rows", found[0])

    def test_two_events(self):
        """Q1536"""
        home = dict(self.BIRTH, event_type="residence", date_as_written="1880", date_sorted="1880", notes="Lodger")
        wedding = dict(self.BIRTH, event_type="marriage", person_ids="P-1;P-2", notes="Civil act")
        for first, other in ((home, dict(date_as_written="1881", date_sorted="1881")), (home, dict(notes="Owner")), (home, dict(artifact_ids="A-2")), (home, dict(person_ids="P-2")), (home, dict(event_type="census")),
                             (wedding, dict(notes="Church act")), (wedding, dict(person_ids="P-1;P-3")), (self.BIRTH, dict(status="Disproven")), (self.BIRTH, dict(person_ids="P-2")),
                             (self.BIRTH, dict(notes="E-1 is the civil copy, kept apart on purpose.")), (self.BIRTH, dict(date_as_written="14 Jan 1879", date_sorted="1879-01-14")),
                             (dict(self.BIRTH, date_as_written="about 1879", date_sorted="1879"), dict(date_as_written="aged 21 in 1900")), (dict(home, date_as_written="", date_sorted=""), dict(notes="Other house"))):
            with self.subTest(first=first["event_type"], other=other):
                self.assertEqual(self.twice(first, other), [])

    def test_relationship_entered_twice(self):
        """Q1536"""
        def twice(*rows):
            self.ties(*rows)
            self.check()
            return [n for n in self.notes() if "these rows give the same" in n]

        wed = dict(relationship_type="spouse-of", biological_legal_household="legal")
        for rows in (({}, {}), (wed, wed), (wed, dict(wed, person_a_id="P-2", person_b_id="P-1")), (wed, dict(wed, relationship_type="spouse")), (dict(relationship_type="godparent-of"),) * 2, ({}, dict(rationale="The civil copy names them."))):
            with self.subTest(rows=rows):
                found = twice(*rows)
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], r"^relationship-register\.csv: R-1, R-2: these rows give the same people and relationship_type")
        for rows in (({}, dict(biological_legal_household="legal")), ({}, dict(person_b_id="P-3")), ({}, dict(person_a_id="P-3")), (dict(relationship_type="godparent-of"), dict(relationship_type="godparent-of", person_a_id="P-2", person_b_id="P-1")),
                     ({}, dict(relationship_type="child-of", person_a_id="P-2", person_b_id="P-1")), (wed, dict(wed, rationale="R-1 is their first marriage. They divorced and married again."))):
            with self.subTest(rows=rows):
                self.assertEqual(twice(*rows), [])
        # Two grades have their own warning.
        self.assertEqual(twice({}, dict(status="Possible")), [])


class TestEstimates(Case):
    def years(self, events, **person):
        self.people(dict(dict(person_id="P-1", living_status="deceased"), **person), *(dict(person_id=f"P-{n}", living_status="deceased") for n in (2, 3)))
        self.events(*events)
        errors, warnings = self.check()
        self.assertEqual(errors, [])
        return warnings

    def test_estimate_instead_of_a_missing_event(self):
        """Q1444"""
        wedding = ("P-1;P-2", "marriage", "1875", "", "1875")
        for person, event, field in ((dict(death_estimate="1870"), wedding, "death_estimate gives 1870, but E-1 (marriage, 1875) comes later"), (dict(birth_estimate="1880"), wedding, "birth_estimate gives 1880, but E-1 (marriage, 1875) comes earlier"),
                                     (dict(birth_estimate="1869"), wedding, "birth_estimate gives 1869, but E-1 (marriage, 1875) gives an age under 14"), (dict(death_estimate=" 1870 "), ("P-1", "census", "1880", "", "1880"), "death_estimate gives 1870, but E-1 (census, 1880)"),
                                     (dict(birth_estimate="1880"), ("P-1", "death", "1875", "", "1875-02-03"), "birth_estimate gives 1880, but E-1 (death, 1875-02-03)"), (dict(death_estimate="1870"), ("P-1", "birth", "1875", "", "1875"), "death_estimate gives 1870, but E-1 (birth, 1875)"),
                                     (dict(birth_estimate="1880"), ("P-1", "baptism", "1875", "", "1875"), "birth_estimate gives 1880, but E-1 (baptism, 1875)"), (dict(death_estimate="1870-05-02"), wedding, "death_estimate gives 1870")):
            with self.subTest(person=person, event=event):
                found = self.years([event], **person)
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith("P-1: "), found)
                self.assertIn(field, found[0])
                self.assertIn("person-register.csv", found[0])
        found = self.years([wedding, ("P-1", "census", "1880", "", "1880")], death_estimate="1870")
        self.assertEqual(len(found), 1)
        self.assertIn("E-1 (marriage, 1875), E-2 (census, 1880) come later", found[0])

    def test_quiet_estimates(self):
        """Q1444"""
        wedding = ("P-1;P-2", "marriage", "1875", "", "1875")
        for text in ("about 1874", "1873", "1874", "1875", "1880", "", "unknown", "after 1870", "po 1870", "после 1870", "nach 1870", "після 1870", "1870s", "1870-1880", "1870?", "187?", "ok. 1870", "około 1870", "18700", "0870"):
            with self.subTest(death=text):
                self.assertEqual(self.years([wedding], death_estimate=text), [])
        for text in ("about 1876", "1861", "1863", "before 1880", "przed 1880", "до 1880", "vor 1880", "1850", "1880s"):
            with self.subTest(birth=text):
                self.assertEqual(self.years([wedding], birth_estimate=text), [])
        for event in (("P-1;P-2", "marriage", "1875", "", "1875", "Disproven"), ("P-1", "burial", "1875", "", "1875"), ("P-1;P-2", "marriage", "about 1874", "", "1874"), ("P-1;P-2", "marriage", "after 1875", "", "1875"), ("P-2", "marriage", "1875", "", "1875"),
                      ("P-1", "probate", "1875", "", "1875"), ("P-1", "reburial", "1875", "", "1875")):
            with self.subTest(event=event):
                self.assertEqual([w for w in self.years([event], death_estimate="1870") if "estimate" in w], [])
        # A dated event counts more than the estimate, and it has its own checks.
        self.assertEqual(self.years([wedding, ("P-1", "death", "1890", "", "1890")], death_estimate="1870"), [])
        self.assertEqual(len(self.years([wedding, ("P-1", "death", "1860", "", "1860")], death_estimate="1870")), 1)

    def test_estimates_of_parents_and_children(self):
        """Q1444"""
        birth = ("P-2", "birth", "1908", "", "1908")
        self.ties({})
        for person, words in ((dict(birth_estimate="1905"), "P-1 was born in 1905 (birth_estimate) and P-2 in 1908 (E-1), so the parent was under 14"), (dict(birth_estimate="1912"), "so the parent was born after the child"),
                              (dict(death_estimate="1903"), "P-1 died in 1903 (death_estimate), more than one year before the birth of P-2 in 1908 (E-1)"), (dict(birth_estimate="1820"), "so the parent was over 75")):
            with self.subTest(person=person):
                found = self.years([birth], **person)
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith("R-1: "), found)
                self.assertIn(words, found[0])
        for person in (dict(birth_estimate="1896"), dict(birth_estimate="1885"), dict(birth_estimate="about 1905"), dict(death_estimate="1905"), dict(death_estimate="1907"), dict(birth_estimate="1831"), dict(birth_estimate="after 1905")):
            with self.subTest(person=person):
                self.assertEqual(self.years([birth], **person), [])
        # One wrong estimate of a parent gives one message for all children.
        self.ties({}, dict(person_b_id="P-3"))
        found = self.years([birth, ("P-3", "birth", "1910", "", "1910")], birth_estimate="1905")
        self.assertEqual(len(found), 1, found)
        self.assertIn("The same year does not fit R-2.", found[0])
        self.ties(dict(biological_legal_household="adoptive"))
        self.assertEqual(self.years([birth], birth_estimate="1905"), [])


class TestLivingNames(Case):
    def line(self, text, name="final-report.md"):
        for old in ("final-report.md", "report.html"):
            (self.case / old).unlink(missing_ok=True)
        self.report(text, name)
        self.check()
        found = [line for line in self.run_text()[1].splitlines() if line.startswith("People whom")]
        return found[0].partition("deceased: ")[2].partition(". Review")[0] if found else ""

    def test_place_of_a_living_name(self):
        """Q1048"""
        self.people(dict(person_id="P-1", living_status="living", preferred_label="Anna Nowak"), dict(person_id="P-2", living_status="deceased", preferred_label="Jan Nowak"), dict(person_id="P-3", living_status="living", preferred_label="Eva Berg"),
                    dict(person_id="P-4", living_status="unknown"), dict(person_id="P-5", living_status="living", preferred_label="Анна Мельник"))
        text = "# Family\n\nJan Nowak was born.\n\nP-3 asked.\n\n"
        self.assertEqual(self.line(text), "P-3 (living), ID only")
        self.assertEqual(self.line(text + "Anna Nowak lives."), "P-1 (living), name at final-report.md:7; P-3 (living), ID only")
        self.assertEqual(self.line(text + "P-1 is\nANNA\nNowak. Anna Nowak again."), "P-1 (living), name at final-report.md:8; P-3 (living), ID only")
        for shown in ("Nowak, Anna", "**Anna** Nowak", "Anna Nowak", "| 1 | Anna | Nowak |", "| Nowak | Anna |", "[photo](photos/Anna_Nowak.jpg)", "Mr. X — Anna Nowak", "https://example.org/a_b_c Anna Nowak", "<b>Anna</b> Nowak", "Nowak Anna"):
            with self.subTest(shown=shown):
                self.assertEqual(self.line(f"# Anna\n\nNowak and Anna, then https://example.org/x\n\n| a | b |\n|---|---|\n\n{shown}\n"), "P-1 (living), name at final-report.md:8")
        self.assertEqual(self.line("# Дом\n\nАнна жила здесь.\n\nПисьмо Анны Мельник.\n"), "P-5 (living), name at final-report.md:5")
        self.assertEqual(self.line("P-4"), "P-4 (unknown), ID found, no full name in the register to search for")

    def test_places_in_html(self):
        """Q1048"""
        self.people(dict(person_id="P-1", living_status="living", preferred_label="Anna Nowak"), dict(person_id="P-3", living_status="living", preferred_label="Eva Berg"))
        self.assertEqual(self.line("<h1>Family</h1>\n<p>P-3</p>\n<ul>\n<li>One</li>\n<li>Anna\nNowak</li></ul>", "report.html"), "P-1 (living), name at report.html:5; P-3 (living), ID only")
        self.assertEqual(self.line("<title>Anna Nowak</title>\n<p>P-3</p>", "report.html"), "P-1 (living), name in the title, a tooltip or a file name of report.html; P-3 (living), ID only")
        self.report("# R\n\nAnna Nowak\n")
        self.report("<p>x</p>\n<p>Anna Nowak</p>", "report.html")
        self.assertIn("P-1 (living), name at final-report.md:3 and report.html:2", self.run_text()[1])
        summary = self.summary()
        self.assertEqual(summary["people_to_review_in_report"], ["P-1 (living)"])
        self.assertEqual(summary["living_names_in_report"], {"P-1": ["final-report.md:3", "report.html:2"]})
        self.assertNotIn("Anna", self.run_text()[1])


class TestGroupsOfScans(Case):
    """The labels are those of TestGroupsOfImages in test_search_round17.py, so scan_log.py and the audit agree."""

    def scans(self, *names):
        folder = self.case / "sources/vol1"
        folder.mkdir(exist_ok=True)
        for old in folder.iterdir():
            old.unlink()
        for name in names:
            (folder / f"{name}.jpg").write_bytes(b"scan")

    def log(self, *rows):
        """Return the scans that count as read, as open and as not logged. A row is a label, and can add a status and a unit."""
        entries = [dict(zip(("image", "status", "unit"), (*row, *("read", "Vol 1")[len(row) - 1:]))) for row in rows]
        (self.case / "scan-log.jsonl").write_text("".join(
            json.dumps(dict(entry, note="n", next="x", timestamp="2026-05-04T10:00:00+00:00")) + "\n" for entry in entries), encoding="utf-8")
        self.quiet()
        found = self.summary()
        return [[name[13:-4] for name in found[key]] for key in ("files_in_scan_log", "files_logged_but_not_read", "files_without_register_row")]

    def test_group_covers_each_image(self):
        """Q1161"""
        for label, inside, outside in (("008-009", ("008", "009"), ("007", "010")), ("001-012", ("001", "006", "012"), ("013",)), ("9-10", ("10", "9"), ("11", "8")), ("11–12", ("11", "12"), ("13",)), ("99-100", ("100", "99"), ("98",))):
            with self.subTest(label=label):
                self.scans(*inside, *outside)
                self.assertEqual(self.log((label,)), [sorted(inside), [], sorted(outside)])
                self.assertEqual(self.log((label, "triaged")), [[], sorted(inside), sorted(outside)])

    def test_last_status_of_each_image(self):
        """Q1161"""
        self.scans("001", "002", "003", "004")
        self.assertEqual(self.log(("001-003", "triaged"), ("002",)), [["002"], ["001", "003"], ["004"]])
        self.assertEqual(self.log(("002",), ("001-003", "triaged")), [[], ["001", "002", "003"], ["004"]])
        self.assertEqual(self.log(("001-003", "triaged"), ("001-003",)), [["001", "002", "003"], [], ["004"]])
        self.assertEqual(self.log(("001-003", "triaged"), ("001-002", "read", "Vol 2")), [["001", "002"], ["003"], ["004"]])

    def test_scan_file_that_holds_a_group(self):
        """Q1161"""
        self.scans("008-009", "3-12")
        self.assertEqual(self.log(("008-009",), ("3-12", "partial")), [["008-009"], ["3-12"], []])
        # Each page can have its own entry.
        self.assertEqual(self.log(("008-009", "triaged"), ("008",)), [[], ["008-009"], ["3-12"]])
        self.assertEqual(self.log(("008-009", "triaged"), ("008",), ("009",))[0], ["008-009"])
        self.assertEqual(self.log(("008",)), [[], [], ["008-009", "3-12"]])
        self.assertEqual(self.log(("008",), ("009", "read", "Vol 2"))[0], [])
        for label in ("008-009.jpg", "vol1/008-009", "sources/vol1/008-009.jpg"):
            self.assertEqual(self.log(("008-009", "triaged"), (label,))[0], ["008-009"])

    def test_other_pairs_name_one_image(self):
        """Q1161: 3-12 may be image 12 of volume 3."""
        for label in ("3-12", "001-100", "1870-1950", "12-3", "12-12", "012", "14v", "14v-15r", "f. 12-13", "karta 5", "лист 12", "Bl. 7", "арк. 3зв", "2024-05-11", "7-", "09-10-11", "9" * 30 + "-" + "9" * 31):
            with self.subTest(label=label):
                self.scans(label, "3", "4", "002", "13", "1871", "10")
                self.assertEqual(self.log((label,))[0], [label])

    def test_scan_log_agrees(self):
        """Q1161"""
        rows = [("001-012", "triaged"), ("002",), ("008-009",), ("013-020", "partial"), ("3-12",), ("9-10", "skipped"), ("021",), ("001-100",), ("022-025",), ("011-012", "blocked")]
        self.scans(*(f"{n:03}" for n in range(1, 30)), "3", "4", "9", "10")
        read, unread, _ = self.log(*rows)
        pending = {image for label in scan_log.resume(self.case / "scan-log.jsonl", "Vol 1")["pending"] for image in scan_log.frames(label)}
        self.assertEqual(set(unread), pending)
        self.assertEqual(read, ["002", "008", "009", "021", "022", "023", "024", "025"])


class TestDeclaredGroups(Case):
    """The group text of a claim or a link can name a living person, as the group of an artifact can."""
    PLACE = r"declared independence_group number 2 \(it can name a living person\) is not backed by any "

    def declared(self, group):
        """Return the errors for a group that no record holds, declared after a true one in a claim and in a link."""
        self.write("relationship-register.csv", dict(
            relationship_id="R-1", person_a_id="P-1", person_b_id="P-2", relationship_type="parent-of", status="Possible",
            claim_ids="C-1", supporting_artifact_ids="A-1; A-2", independence_groups=f"X; {group}"))
        errors = [e for e in self.check(dict(self.claim, supporting_independence_groups=f"X; {group}"))[0] if "declared" in e]
        self.assertEqual([e[:4] for e in errors], ["C-1:", "R-1:"])
        return errors

    def test_group_with_a_living_name(self):
        living = dict(person_id="P-1", preferred_label="Ada Example", names_as_written="Ада Примерная", normalized_name_variants="Ada Kowalska")
        for group in ("Ada Example private interview", "interview_ada_example", "AdaExample2019", "Беседа с Адой Примерной", "Wywiad z Adą Kowalską", "Notes of A. Example"):
            for state in ("living", "unknown", ""):
                with self.subTest(group=group, state=state):
                    self.people(dict(living, living_status=state), dict(person_id="P-2", living_status="deceased"))
                    claim, link = self.declared(group)
                    self.assertRegex(claim, f"{self.PLACE}cited artifact_ids\\. The cited artifacts hold: Y \\(A-2\\)")
                    self.assertRegex(link, f"{self.PLACE}supporting artifact")
                    self.assertNotIn(group, str(self.summary()))
                    self.assertNotIn(group, "\n".join(self.run_text()[1:]))

    def test_other_groups_stay_in_the_message(self):
        self.people(dict(person_id="P-1", living_status="living", preferred_label="Ada Example"), dict(person_id="P-2", living_status="deceased", preferred_label="Jan Mill"))
        for group in ("APB-DOL-1879-B28", "GARF-R2", "Q1", "Księga urodzeń 1879", "Jan Mill papers", "Private letters"):
            with self.subTest(group=group):
                for error in self.declared(group):
                    self.assertIn(f"declared independence_group {group!r} is not backed by any ", error)
        for error in self.declared("letters to office@archive.org"):
            self.assertIn("declared independence_group 'letters to [hidden]' is not backed", error)


class TestBrackets(Case):
    PATTERNS = dict(BRACKET_STATUS_RE="MARKED_LIST", OPEN_TAG_RE="MARKED_LIST", LIST_GRADE_RE="MARKED_IDS", LIST_ITEM_RE="MARKED_IDS", GRADE_FIRST_RE="MARKED_IDS", GRADE_THEN_ID_RE="MARKED_IDS")

    def test_many_names_in_italics(self):
        """An underscore is a mark and a letter of an ID, so each name had several readings."""
        for mark in ("_", "__", "*_", "_*", "*_*_*", "`_"):
            names = ", ".join(f"{mark}Ada{n}{mark[::-1]}" for n in range(200))
            for text in (f"The children ({names} and others) left.", f"[{names}: many", f"({names} and _others_, all)", f"- {names} left.", f"{names}: they left.", f"- **C-1** ({names}", f"(Proven: {names} left)",
                         f"Proven ({names} left)", f"| {names} left | x |", f"## Proven\n\n- {names} left.\n| {names} left | x |", f"({names},\n{names} left)", f"({', '.join([mark] * 200)} left)", f"- {', '.join([mark] * 200)} left"):
                with self.subTest(mark=mark, text=text[:20]):
                    self.report(f"# R\n\n{text}\n")
                    start = time.process_time()
                    self.check()
                    self.assertLess(time.process_time() - start, 1)

    def test_same_matches_as_one_plain_list(self):
        """The fast pattern of a list matches the same text as "ID, join, ID, join"."""
        plain = dict(MARKED_LIST=rf"{audit.MARKED_ID}(?:{audit.TAG_JOIN}{audit.MARKED_ID})*", MARKED_IDS=rf"{audit.MARKED_ID}(?:\s*[,;]\s*{audit.MARKED_ID})*")
        chance = random.Random(17)
        ids = ("C-0001", "**C-0001**", "_C-1_", "__C_1__", "`C-1`", "*_C-1_*", "***C-1", "****C-1**", "C–2", "Jan", "and", "_", "*_*", "*_*_*", "**", "-", "C-1-", "_a*b_")
        joins = (", ", ";", " / ", "&", " and ", " and", ",", "  ,  ", " ", ", and ", "_, _", "—")
        ends = (": Proven", ", Proven", " — Proven", "—Proven", "-Proven", " Proven", ": **Proven**", ": _Possible_", "", " **:** Proven", " - Proven", ": Proven.", " others", ": Proven; C-2: Possible", "_:_ Proven", "**:** Proven")
        found = dict.fromkeys(self.PATTERNS, 0)
        for _ in range(20_000):
            body = "".join(chance.choice(ids) + chance.choice(joins) for _ in range(chance.randrange(4))) + chance.choice(ids)
            text = chance.choice(("(", "[", "( ", "- ", "", "> - [ ] ", "(Proven: ", "[**Possible**, ", "Proven (")) + body + chance.choice(ends) + chance.choice((")", "]", "", " )", ") x"))
            for name, part in self.PATTERNS.items():
                pattern = getattr(audit, name)
                old = re.compile(pattern.pattern.replace(getattr(audit, part), plain[part]), pattern.flags)
                self.assertNotEqual(old.pattern, pattern.pattern)
                for way in ("match", "fullmatch", "search"):
                    first, second = getattr(old, way)(text), getattr(pattern, way)(text)
                    self.assertEqual(first and (first.span(), first.groups()), second and (second.span(), second.groups()), (name, way, text))
                    found[name] += bool(first)
        self.assertGreater(min(found.values()), 200, found)


class TestSpeed(Case):
    def test_long_texts_stay_fast(self):
        """Q1609, Q1611, Q1612, Q1613"""
        for unit in ("a", "54 ", "aged 54 ", "born ", "born in March ", "image 12, ", "act 3 ", "a.b.", "x=1&", "password ", "5 March 1850 ", "https://a.example.org/ ", "lat 5", "-", "ż", "year "):
            text = (unit * 30_000)[:60_000]
            with self.subTest(unit=unit):
                self.artifacts[0].update(summary=text, archival_reference=text, record_date="1904", source_url_or_path=f"{METRYKI}&{text}", repository_or_archive="V", source_title="Burial")
                self.artifacts[1].update(summary=text + " aged 54", archival_reference=text, record_date="1879", source_url_or_path=f"{METRYKI}&{text}", repository_or_archive="V", source_title="Burial")
                claim = dict(self.claim, claim_text=f"Born on 5 March 1850 {text[:20_000]}")
                self.write("search-log.csv", dict(search_id="S-1", timestamp="2026-05-04", source_or_domain=text, query="Mill", result_status="blocked", blocker=text, next_step=text))
                start = time.process_time()
                self.check(claim)
                self.assertLess(time.process_time() - start, 8)

    def test_large_scan_log_stays_fast(self):
        """Q1161"""
        folder = self.case / "sources/vol1"
        folder.mkdir()
        for n in range(1000):
            (folder / f"{n:06}.jpg").write_bytes(b"scan")
        labels = [f"{n:06}-{n + 49:06}" for n in range(0, 200_000, 50)] + [f"{n:06}" for n in range(40_000)] + ["1-" * 10_000, "9" * 20_000 + "-" + "9" * 20_000, "1" + " " * 20_000 + "-2"]
        (self.case / "scan-log.jsonl").write_text("".join(json.dumps(dict(unit="Vol 1", image=label, status="triaged", note="n")) + "\n" for label in labels), encoding="utf-8")
        start = time.process_time()
        self.check()
        self.assertLess(time.process_time() - start, 8)
        self.assertEqual(len(self.summary()["files_logged_but_not_read"]), 1000)

    def test_long_quotations_stay_fast(self):
        """Q1610, Q1536, Q1444, Q1048"""
        reading = "Ada, daughter of Peter Mill, weaver, baptized 13 Jan 1879"
        for unit in ("a ", "Ada Jan ", "13 Jan ", "1 2 ", "a b a ", "“", "„a", '"a" ', "‘a’ ", "“a” (A-1) ", "A-1 ", "[...", "a[", "[?]", "<!--", "--><!--", ". “", "son of Peter Mill, weaver, "):
            text = (unit * 30_000)[:60_000]
            with self.subTest(unit=unit):
                self.artifacts[0].update(summary=text)
                self.artifacts[1].update(summary=reading)
                self.report(f"# R\n\n“{text[:3900]}” (A-1). “{text[7:3900]}” (A-1).\n\n“{reading}” (A-1) {text} (A-2)\n")
                start = time.process_time()
                self.check()
                self.assertLess(time.process_time() - start, 8)
        self.artifacts[0].update(summary=". ".join([reading] * 100))
        self.people(*(dict(person_id=f"P-{n}", living_status="unknown", preferred_label=f"Ada Mill{n}", death_estimate="1870") for n in range(1, 1500)))
        self.write("event-register.csv", *(dict(event_id=f"E-{n}", person_ids=f"P-{n % 1499 + 1}", event_type="marriage", date_as_written="1875", date_sorted="1875", calendar="Gregorian", status="Proven") for n in range(1, 3000)))
        self.write("relationship-register.csv", *(dict(relationship_id=f"R-{n}", person_a_id="P-1", person_b_id=f"P-{n % 1499 + 1}", relationship_type="spouse_of", status="Proven") for n in range(1, 3000)))
        self.report("# R\n\n" + "\n".join(f"“Ada, daughter of Jan Mill, miller, baptized {n % 28 + 1} Jan 1879” (A-1). P-{n} is Ada Mill{n}." for n in range(1, 1500)))
        start = time.process_time()
        self.check()
        self.assertLess(time.process_time() - start, 20)


if __name__ == "__main__":
    unittest.main()
