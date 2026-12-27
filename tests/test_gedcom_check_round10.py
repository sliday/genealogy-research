"""Fictional GEDCOM trees for the tenth review of gedcom_check."""
import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

from scripts import gedcom_check


class Clock(date):
    @classmethod
    def today(cls):
        return cls(2026, 6, 15)


class TestGedcomCheckRound10(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tree.ged"
        self.baseline = self.path.with_name("old.ged")

    def run_main(self, *args: str) -> dict:
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gedcom_check.main([str(self.path), *args, "--json"]), 0, out.getvalue())
        with redirect_stdout(io.StringIO()) as text:
            self.assertEqual(gedcom_check.main([str(self.path), *args]), 0)
        self.text = text.getvalue()
        return json.loads(out.getvalue())

    def review(self, body: str, old: str | None = None) -> dict:
        """The first line of body is line 4 of the file."""
        tree = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n{}\n0 TRLR\n"
        self.path.write_text(tree.format(body), encoding="utf-8", newline="")
        if old is None:
            return self.run_main()
        self.baseline.write_text(tree.format(old), encoding="utf-8", newline="")
        return self.run_main("--baseline", str(self.baseline))

    def contacts(self, body: str) -> list[str]:
        return [item.split(".")[0] for item in self.review(body)["contact_details"]]

    def test_the_later_year_of_a_short_range_counts(self):
        """Q817"""
        with patch.object(gedcom_check, "date", Clock):
            for value in ("1924-30", "1924/35", "1924–30", "1924 - 30", "ABT 1924-30", "1925/26", "1899-30", "1895-30", "1924-7", "1924-30 r.",
                          "ок. 1924-30 гг.", "um 1924-30", "(1924-30)"):
                with self.subTest(value=value):
                    found = self.review(f"0 @I1@ INDI\n1 NAME Private\n1 BIRT\n2 DATE {value}")["possibly_living"]
                    self.assertEqual(found, ["line 7: @I1@ BIRT date may fall within the privacy window. Review privacy."])
            for value in ("1850-60", "1850/51", "1899/00", "1924/25", "1924-05", "1924-05-30", "1924-12-30", "1924/12/30", "1850-1860", "1924",
                          "30-05-1924", "1890-05", "BET 1850 AND 1860", "1850-60 r.", "1850-60 гг.", "um 1850-60", "1920-1"):
                with self.subTest(value=value):
                    self.assertEqual(self.review(f"0 @I1@ INDI\n1 BIRT\n2 DATE {value}")["possibly_living"], [])
            both = self.review("0 @I1@ INDI\n1 BIRT\n2 DATE 1850-60\n1 CHR\n2 DATE 1924-30\n0 @I2@ INDI\n1 BIRT\n2 DATE 1924/35")
            self.assertEqual(len(both["possibly_living"]), 2)
            dead = self.review("0 @I1@ INDI\n1 BIRT\n2 DATE 1924-30\n1 DEAT Y")
            self.assertEqual((dead["possibly_living"], dead["privacy_not_assessed"]), ([], []))

    def test_an_unknown_death_date_or_place_keeps_the_review(self):
        """Q902"""
        born = "0 @I1@ INDI\n1 NAME Private\n1 BIRT\n2 DATE 1990\n"
        bare = self.review(born + "1 DEAT")["possibly_living"]
        self.assertEqual(bare, ["line 8: @I1@ DEAT lacks confirmation. Review privacy."])
        for tag, part in [("DEAT", "PLAC , , ,"), ("BURI", "PLAC ?"), ("CREM", "DATE Unknown"), ("DEAT", "DATE Unknown\n2 PLAC ?")] + [
                ("DEAT", f"DATE {text}") for text in (
                    "Unknown", "????", "(unknown)", "UNKNOWN.", "unk", "N/A", "n.n.", "not known", "Date unknown", "date of death not recorded", "no data",
                    "0000", "00 00 0000", "nieznany", "Data nieznana", "brak danych", "nie wiadomo", "unbekannt", "nicht bekannt", "keine Angaben",
                    "неизвестно", "дата неизвестна", "нет данных", "невідомо", "немає даних", "inconnue")]:
            with self.subTest(tag=tag, part=part):
                found = self.review(f"{born}1 {tag}\n2 {part}")
                self.assertEqual(found["possibly_living"], [f"line 8: @I1@ {tag} has an unknown date or place. Review privacy."])
                self.assertEqual(len(self.review(f"0 @I1@ INDI\n1 {tag}\n2 {part}")["privacy_not_assessed"]), 1)
        for part in ("AGE unknown", "CAUS unknown"):
            self.assertEqual(self.review(f"{born}1 DEAT\n2 {part}")["possibly_living"], bare)
        split = self.review(f"{born}1 DEAT\n2 PLAC Unk\n3 CONC nown")["possibly_living"]
        self.assertEqual(split, ["line 8: @I1@ DEAT has an unknown date or place. Review privacy."])
        for death in ("1 DEAT\n2 DATE Deceased", "1 DEAT\n2 DATE Deceased, date unknown", "1 DEAT\n2 DATE zmarł, data nieznana", "1 DEAT\n2 DATE умер",
                      "1 DEAT\n2 PLAC Testford", "1 DEAT\n2 DATE Unknown\n2 PLAC Kraków, Polska", "1 DEAT\n2 PLAC , , Kent", "1 DEAT\n2 PLAC Unknown, Poland",
                      "1 DEAT Y\n2 DATE Unknown", "1 DEAT\n2 DATE Unknown\n1 BURI\n2 PLAC Київ", "1 DEAT\n2 PLAC München", "1 DEAT\n2 DATE 1999?",
                      "1 DEAT\n2 AGE 0", "1 DEAT\n2 DATE 19??", "1 DEAT\n2 PLAC Nieznanowice", "1 DEAT\n2 PLAC Å", "1 DEAT\n2 CAUS unknown illness",
                      "1 DEAT\n2 PLAC Datteln", "1 DEAT\n2 PLAC No\n3 CONC wogród", "1 DEAT\n2 PLAC\n3 CONT Kraków"):
            with self.subTest(death=death):
                found = self.review(born + death)
                self.assertEqual((found["possibly_living"], found["privacy_not_assessed"]), ([], []))

    def test_the_address_of_the_submitter_is_listed(self):
        """Q914"""
        body = "0 @U1@ SUBM\n1 NAME Dora Roe\n1 ADDR 12 Mill Road\n2 CITY Testford\n0 @U2@ SUBM\n1 NAME Ben Roe\n1 ADDR\n2 ADR1 5 Oak Lane"
        self.assertEqual(self.contacts(body), ["line 6: @U1@ ADDR", "line 10: @U2@ ADDR"])
        listed = self.text.split("Contact details")[1].split("\n\n")[0]
        for secret in ("Mill", "Testford", "Oak"):
            self.assertNotIn(secret, listed)
        self.assertEqual(self.contacts("0 @U1@ SUBM\n1 NAME Dora Roe\n1 ADDR 12 Mill Road\n2 CONT dora@@example.org\n1 PHON 555-0100"),
                         ["line 6: @U1@ ADDR", "line 8: @U1@ PHON"])
        for quiet in ("0 @U1@ SUBM\n1 NAME Dora Roe", "0 @U1@ SUBM\n1 NAME Дора\n1 ADDR", "0 @U1@ SUBM\n1 NAME Dora\n1 ADDR\n2 CITY",
                      "0 @R1@ REPO\n1 NAME Archiwum\n1 ADDR ul. Długa 5", "0 @R1@ REPO\n1 NAME Архів\n1 ADDR вул. Лісова 5\n2 CITY Київ",
                      "0 @I1@ INDI\n1 RESI\n2 ADDR Mühlweg 3"):
            with self.subTest(quiet=quiet):
                self.assertEqual(self.contacts(quiet), [])

    def test_replaced_baptism_and_burial_dates_are_listed(self):
        """Q923"""
        old = "0 @I1@ INDI\n1 CHR\n2 DATE 5 MAY 1850\n1 BURI\n2 DATE 7 MAY 1900"
        found = self.review(old.replace("5 MAY 1850", "9 JUN 1852"), old)["diff"]["changed_dates"]
        self.assertEqual(len(found), 1, found)
        for part in ("@I1@: CHR DATE 5 MAY 1850 (baseline line 6)", "9 JUN 1852 (current line 6)"):
            self.assertIn(part, found[0])
        self.assertIn("baptism", self.text.split("\nReplaced ")[1].split(":")[0])
        both = self.review(old.replace("1850", "1851").replace("1900", "1901"), old)["diff"]["changed_dates"]
        self.assertEqual([item.split(" DATE")[0] for item in both], ["@I1@: CHR", "@I1@: BURI"])
        for tag in ("BAPM", "CREM"):
            self.assertEqual(len(self.review(f"0 @I1@ INDI\n1 {tag}\n2 DATE 1851", f"0 @I1@ INDI\n1 {tag}\n2 DATE 1850")["diff"]["changed_dates"]), 1)
        for before, after in (("5 MAY 1850", "05 may 1850"), ("5 MAY 1850", "@#DGREGORIAN@ 5 MAY 1850"), ("około 1850", "ABT 1850"),
                              ("um 1850", "ABT 1850"), ("до 1850", "BEF 1850"), ("5 MAY 1850", "5 MAY 1850\n2 PLAC Mill")):
            with self.subTest(after=after):
                start = old.replace("5 MAY 1850", before)
                self.assertEqual(self.review(old.replace("5 MAY 1850", after), start)["diff"]["changed_dates"], [])
        self.assertEqual(self.review(old + "\n1 CHR\n2 DATE 1852", old)["diff"]["changed_dates"], [])

    def test_email_addresses_in_citations_titles_and_custom_notes(self):
        """Q912"""
        body = ("0 @I1@ INDI\n1 BIRT\n2 SOUR @S1@\n3 PAGE Email from anna.roe@@example.org, 3 May 2020\n1 _NOTE cy@@example.org\n1 _EMAIL eva@@example.org"
                "\n1 RESI\n2 ADDR Mill Lane\n3 CONT jan@@example.org\n0 @S1@ SOUR\n1 TITL Letters from ben@@example.org\n1 AUTH dan@exam\n2 CONC ple.org"
                "\n1 PUBL fay@@example.org")
        self.assertEqual(self.contacts(body), [
            "line 7: @I1@ PAGE", "line 8: @I1@ _NOTE", "line 9: @I1@ _EMAIL", "line 12: @I1@ ADDR", "line 14: @S1@ TITL", "line 15: @S1@ AUTH",
            "line 17: @S1@ PUBL"])
        listed = self.text.split("Contact details")[1].split("\n\n")[0]
        for secret in ("anna", "example", "ben"):
            self.assertNotIn(secret, listed)
        for page in ("p. 5, no. 12", "akt 12@@1880", "арк. 3, № 5", "ф. 5@@оп. 2", "S. 14, Nr. 3", "https://example.com/@anna.roe", "Entry @@ 5"):
            with self.subTest(page=page):
                self.assertEqual(self.contacts(f"0 @I1@ INDI\n1 BIRT\n2 SOUR @S1@\n3 PAGE {page}\n1 _NOTE {page}\n0 @S1@ SOUR\n1 TITL {page}"), [])
        self.assertEqual(self.contacts("0 @R1@ REPO\n1 NAME Archive\n1 ADDR desk@@example.org\n1 _NOTE desk@@example.org"), [])
        self.path.write_text("0 HEAD\n1 SOUR Program\n2 _MAIL help@@example.org\n1 _NOTE help@@example.org\n1 GEDC\n2 VERS 5.5.1\n0 TRLR\n", encoding="utf-8")
        self.assertEqual(self.run_main()["contact_details"], [])

    def test_dna_and_medical_facts_are_listed(self):
        """Q915"""
        body = "0 @I1@ INDI\n1 _DNA kit A123456\n1 _MDCL epilepsy\n1 FACT A123456\n2 TYPE GEDmatch kit\n1 FACT epilepsy\n2 TYPE Medical condition"
        self.assertEqual(self.contacts(body), ["line 5: @I1@ _DNA", "line 6: @I1@ _MDCL", "line 7: @I1@ FACT", "line 9: @I1@ FACT"])
        listed = self.text.split("Contact details")[1].split("\n\n")[0]
        self.assertIn("DNA and medical facts", listed)
        for secret in ("A123456", "epilepsy", "GEDmatch"):
            self.assertNotIn(secret, listed)
        for kind in ("Y-DNA haplogroup", "mtDNA", "DNA", "AncestryDNA", "Haplogruppe", "haplogrupa", "Гаплогруппа", "тест ДНК", "Medical", "Medical history",
                     "Health condition", "Choroba", "Krankheit", "Диагноз", "Хвороба", "Illness", "GED\n3 CONC match kit",
                     "Medical\n3 CONT condition", "Pass\n3 CONC port"):
            with self.subTest(kind=kind):
                self.assertEqual(self.contacts(f"0 @I1@ INDI\n1 EVEN secret\n2 TYPE {kind}"), ["line 5: @I1@ EVEN"])
        for kind in ("Military", "Medical school", "Medical Corps service", "Medical officer", "Health visitor", "Służba wojskowa", "Jedna z córek",
                     "Krankenschwester", "Krankenhaus", "Военная служба", "Медицинская сестра", "Військова служба", "Studia medyczne", "Medal", "Medical\n3 CONT school"):
            with self.subTest(kind=kind):
                self.assertEqual(self.contacts(f"0 @I1@ INDI\n1 FACT text\n2 TYPE {kind}"), [])
        self.assertEqual(self.contacts("0 @I1@ INDI\n1 _DNA\n1 OCCU Doctor\n2 TYPE Medical"), [])

    def test_two_different_birth_or_death_dates(self):
        """Q907"""
        def dates(*events: str) -> list[str]:
            return self.review("0 @I1@ INDI\n" + "\n".join("1 {}\n2 DATE {}".format(*e.split(" ", 1)) for e in events))["conflicting_dates"]

        found = dates("BIRT 12 MAR 1850", "BIRT 3 APR 1861", "DEAT 1900", "DEAT 1911")
        self.assertEqual(len(found), 2, found)
        for item, lines in zip(found, ("BIRT line 6 and 8", "DEAT line 10 and 12")):
            self.assertIn(lines, item)
            self.assertIn("keep both", item)
        self.assertIn("2 warnings", self.text)
        self.assertEqual(len(dates("BIRT 3 APR 1861", "BIRT 1850", "BIRT 12 MAR 1850")), 1)
        self.assertEqual(len(dates("BIRT 1850", "BIRT 12 MAR 1850", "BIRT 3 APR 1850")), 1)
        self.assertEqual(len(dates("BIRT 1850", "BIRT 1861", "BIRT 1872")), 2)
        self.assertIn("calendar", dates("BIRT 1 MAR 1850", "BIRT 13 MAR 1850")[0])
        self.assertNotIn("calendar", dates("BIRT 1 MAR 1850", "BIRT 13 MAR 1861")[0])
        for events in (("BIRT 1850", "BIRT 12 MAR 1850"), ("BIRT 12 MAR 1850", "BIRT 12 MAR 1850"), ("BIRT MAR 1850", "BIRT 1850"),
                       ("BIRT ABT 1850", "BIRT 1861"), ("BIRT około 1850", "BIRT 1861"), ("BIRT около 1850", "BIRT 1861"), ("BIRT um 1850", "BIRT 1861"),
                       ("BIRT 1 MAR 1850", "BIRT @#DJULIAN@ 17 FEB 1850"), ("BIRT 1850", "CHR 1861"), ("BIRT 1850",), ("RESI 1850", "RESI 1861")):
            with self.subTest(events=events):
                self.assertEqual(dates(*events), [])
        for events in ("1 BIRT\n2 DATE 1850\n1 BIRT N\n2 DATE 1861", "1 DEAT\n2 DATE 1900\n1 DEAT Living\n2 DATE 1911", "1 DEAT Y\n1 DEAT\n2 DATE 1911"):
            with self.subTest(events=events):
                self.assertEqual(self.review("0 @I1@ INDI\n" + events)["conflicting_dates"], [])
        phrase = "\n3 PHRASE as the register says"
        self.assertEqual(len(dates("BIRT 12 MAR 1850" + phrase, "BIRT 3 APR 1861" + phrase)), 1)
        self.assertEqual(dates("BIRT 1850" + phrase, "BIRT 12 MAR 1850" + phrase), [])
        self.assertEqual(dates("BIRT 12 MAR 1850", "BIRT " + phrase), [])
        self.assertEqual(dates("DEAT 1900", "DEAT 1911\n3 PHRASE still living"), [])
        old = "0 @I1@ INDI\n1 BIRT\n2 DATE 1850"
        self.assertEqual(len(self.review(old + "\n1 BIRT\n2 DATE 1861", old)["diff"]["new_conflicting_dates"]), 1)
        self.assertIn("New birth or death dates that disagree: 1", self.text)
        old += "\n1 BIRT\n2 DATE 1861"
        self.assertEqual(self.review("0 @N1@ NOTE Shared\n" + old, old)["diff"]["new_conflicting_dates"], [])

    def test_uncited_events_name_their_line(self):
        """Q460"""
        body = ("0 @I1@ INDI\n1 NAME Jan /Mill/\n2 SOUR Book\n1 RESI\n2 DATE 1880\n1 RESI\n2 DATE 1880\n1 BIRT\n2 SOUR Book\n1 BIRT\n1 EDUC School"
                "\n0 @F1@ FAM\n1 MARR")
        found = self.review(body)
        self.assertEqual(found["uncited_assertions"], ["@I1@ Jan Mill: RESI 1880", "@I1@ Jan Mill: RESI 1880", "@I1@ Jan Mill: BIRT",
                                                       "line 14: @I1@ EDUC without a SOUR", "@F1@: MARR"])
        self.assertEqual(found["uncited_assertion_lines"], [7, 9, 13, 14, 16])
        for line in ("line 7: @I1@ Jan Mill: RESI 1880", "line 9: @I1@ Jan Mill: RESI 1880", "line 13: @I1@ Jan Mill: BIRT",
                     "line 14: @I1@ EDUC without", "line 16: @F1@: MARR"):
            self.assertIn(f"\n  - {line}", self.text)
        self.assertNotIn("line 14: line 14", self.text)
        self.assertEqual(self.review("0 @I1@ INDI\n1 BIRT\n2 SOUR Book")["uncited_assertion_lines"], [])

    def test_deeply_nested_links_do_not_stop_the_check(self):
        """A link inside a link inside a link raised RecursionError."""
        for part in ("?a=", ";a=?b=", "?a=1;b=", "?a=%3Fb%3D", "#a=&b="):
            with self.subTest(part=part):
                link = "https://example.org/" + part * 1000 + "1"
                start = time.process_time()
                gedcom_check._clean_url(link)
                self.assertEqual(self.review(f"0 @I1@ INDI\n1 NOTE {link}")["parse_problems"], [])
                self.assertLess(time.process_time() - start, 5)
        self.assertEqual(gedcom_check._clean_url("https://example.org/" + "?a=" * 1000 + "1"), "https://example.org/?a=[hidden]")
        for link in ("https://example.org/?a=1&b=2", "https://example.org/?url=https://example.com/?id=5", "https://example.org/" + "?a=" * 10 + "1"):
            self.assertEqual(gedcom_check._clean_url(link), link)
        self.assertEqual(gedcom_check._clean_url("https://example.org/" + "?a=" * 10 + "?token=abc"), "https://example.org/?a=[hidden]")

    def test_new_patterns_stay_fast(self):
        """Q817 and Q915"""
        for unit in ("1", "19", "1924-", "1924 - ", " ", "-", "a", "dna", "y-", "medical ", "health ", "haplo", "genetic "):
            text = (unit * 20000)[:20000]
            for name in ("SHORT_RANGE_RE", "SENSITIVE_TYPE_RE"):
                with self.subTest(unit=unit, name=name):
                    start = time.process_time()
                    getattr(gedcom_check, name).findall(text)
                    self.assertLess(time.process_time() - start, 0.5)


if __name__ == "__main__":
    unittest.main()
