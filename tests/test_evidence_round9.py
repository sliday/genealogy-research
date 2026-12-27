"""Audit fictional registers, reports and imports for the ninth review."""
import csv
import hashlib
import io
import json
import os
import re
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import evidence_audit as audit, register_search as leads

SLASH = chr(92)


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.case = Path(folder.name).resolve() / "case"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(audit.init_case(self.case), 0)
        self.artifacts = [
            dict(artifact_id=f"A-{n}", independence_group=group, directness="direct", originality="original",
                 provenance_level="verified", archival_reference=f"RGIA f.1 op.2 d.{n}", status="verified")
            for n, group in ((1, "X"), (2, "Y"), (3, "Z"))]
        self.claim = dict(claim_id="C-1", artifact_ids="A-1;A-2", status="Proven", rationale="Both name the child.")
        self.write("person-register.csv", *(dict(person_id=f"P-{n}", living_status="deceased") for n in range(1, 6)))

    def write(self, name, *rows):
        with (self.case / name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=audit.REGISTER_SCHEMAS[name])
            writer.writeheader()
            writer.writerows(rows)

    def rows(self, name):
        with (self.case / name).open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))

    def check(self, *claims):
        self.write("artifact-register.csv", *self.artifacts)
        self.write("claims-register.csv", *(claims or (self.claim,)))
        result = audit.audit_case(self.case)
        return result["errors"], result["warnings"]

    def quiet(self, *claims):
        self.assertEqual(self.check(*claims), ([], []))

    def one(self, pattern, *claims):
        errors, warnings = self.check(*claims)
        self.assertEqual((errors, len(warnings)), ([], 1), warnings)
        self.assertRegex(warnings[0], pattern)
        return warnings[0]

    def report(self, text, name="final-report.md"):
        (self.case / name).write_text(text, encoding="utf-8")

    def summary(self):
        with redirect_stdout(io.StringIO()) as out:
            audit.main(["--case-dir", str(self.case), "--json"])
        return json.loads(out.getvalue())["summary"]


class TestProof(Case):
    def test_claim_that_rests_on_user_trees(self):
        """Q850"""
        probable = dict(self.claim, status="Probable", artifact_ids="A-1")
        first = self.artifacts[0]
        first.update(originality="derivative")
        for kind in ("online family tree", "user-tree", "User tree", "Ancestry Public Member Trees", "family tree (MyHeritage)",
                     "drzewo genealogiczne", "семейное древо", "родинне дерево", "Online-Stammbaum", "tree"):
            with self.subTest(kind=kind):
                first["source_type"] = kind
                self.one(r"^C-1: .*A-1.*family tree.*record", probable)
        first.update(source_type="", provenance_level="user-contributed tree")
        self.one("^C-1: .*A-1.*family tree", probable)
        # A tree beside a register image, a scan attached to a tree, and records that only sound alike.
        first["source_type"] = "online family tree"
        for other in ("register image", "birth register", ""):
            self.artifacts[1].update(source_type=other, originality="image-of-original")
            self.quiet(dict(probable, artifact_ids="A-1;A-2", rationale="Two chains, one of them weak."))
        for change in (dict(source_type="register image", originality="image-of-original", provenance_level="user tree"),
                       dict(source_type="register image", originality="", provenance_level="user tree")):
            with self.subTest(change=change):
                self.artifacts[0] = dict(first, **change)
                self.quiet(probable)
        for kind in ("register image found through a user tree", "census", "księga metrykalna", "деревенская книга", "древние акты",
                     "сільська книга, дерев'яна церква", "Kirchenbuch", "Stammrolle", "tree tax roll", "street directory",
                     "index, checked against a family tree", "unknown", "no tree"):
            with self.subTest(kind=kind):
                self.artifacts[0] = dict(first, source_type=kind, provenance_level="archive-scan")
                self.quiet(probable)
        self.artifacts[0] = dict(first, provenance_level="verified")
        self.quiet(dict(probable, status="Possible"))
        # A lead beside the tree adds no record. Two faults stay visible side by side.
        self.artifacts[1].update(status="lead-only")
        found = self.check(dict(self.claim, rationale="Both name him."))[1]
        self.assertEqual(len([w for w in found if "family tree" in w]), 1, found)
        self.assertEqual(len([w for w in found if "lead-only" in w]), 1, found)

    def test_one_familysearch_ark_behind_two_links(self):
        """Q836"""
        ark = "https://www.familysearch.org/ark:/61903/1:1:QK12-ABC"

        def links(one, two):
            for artifact, url in zip(self.artifacts, (one, two)):
                artifact.update(archival_reference="", source_url_or_path=url)

        image = "https://www.familysearch.org/ark:/61903/3:1:3QS7-L9-X"
        for one, two in ((ark + "?lang=pl", ark), (ark, ark + "?lang=ru#x"), (image + "?i=12&cc=1452426", image + "?i=12"),
                         (ark.replace(".org/", ".org/pl/"), ark), (ark + "/", ark + "?lang=de"),
                         (ark.replace("www.", ""), ark + "?lang=uk")):
            with self.subTest(one=one):
                links(one, two)
                self.one("C-1: A-1, A-2 cite the same source_url_or_path")
        for one, two in ((ark, ark + "D"), (ark + "?lang=pl", ark.replace("1:1:QK12", "1:1:QK13") + "?lang=pl"),
                         (ark, ark.replace("1:1", "3:1")), ("https://www.familysearch.org/ark:/61903/?a=1", "https://www.familysearch.org/ark:/61903/?a=2"),
                         ("https://example.org/view?id=1", "https://example.org/view?id=2"),
                         ("https://szukajwarchiwach.example/a?id=1", "https://szukajwarchiwach.example/a?id=2"),
                         ("https://example.org/view#1", "https://example.org/view#2")):
            with self.subTest(one=one):
                links(one, two)
                self.quiet()
        links(ark + "?lang=pl", ark)
        self.artifacts[0]["archival_reference"], self.artifacts[1]["archival_reference"] = "Act 3", "Act 4"
        self.quiet()  # Two entries of one image.

    def test_unreadable_original_is_no_direct_record(self):
        """Q628"""
        for one, two in (("unreadable", "unreadable"), ("Unreadable", "illegible")):
            self.artifacts[0]["legibility"], self.artifacts[1]["legibility"] = one, two
            self.one("^C-1: status 'Proven' has no direct original.*A-1, A-2.*legibility")
        for value in ("clear", "partial", "poor", "", "partly unreadable", "nieczytelny fragment", "частично", "teilweise unlesbar"):
            with self.subTest(value=value):
                self.artifacts[0]["legibility"] = value
                self.quiet()
        # One row is unreadable, the other still says that nobody saw the original.
        self.artifacts[0]["legibility"] = "unreadable"
        self.artifacts[1].update(legibility="clear", provenance_level="original unverified")
        self.assertRegex(self.one("no direct original"), "A-2: provenance_level.*A-1: legibility")

    def test_originality_with_spaces(self):
        """Q629"""
        for value in ("image of original", "official_extract", "Image-of_original", "Official Extract", "ORIGINAL"):
            with self.subTest(value=value):
                self.artifacts[0]["originality"] = self.artifacts[1]["originality"] = value
                self.quiet()
        for value in ("index", "derivative", "image of index", "not original", "transcription", "unknown", "", "copy of original"):
            with self.subTest(value=value):
                self.artifacts[0]["originality"] = self.artifacts[1]["originality"] = value
                self.one("no direct original")

    def test_all_leads_name_the_open_fields(self):
        """Q756"""
        for artifact in self.artifacts[:2]:
            artifact.update(status="lead-only", directness="lead-only")
        claim = dict(self.claim, status="Probable", rationale="Two leads.")
        self.assertRegex(self.one("^C-1: all supporting artifacts are lead-only", claim),
                         r"status and directness.*A-1 \(status, directness\), A-2 \(status, directness\)")
        self.artifacts[0]["directness"] = "direct"
        self.artifacts[1]["status"] = "verified"
        self.assertRegex(self.one("status and directness", claim), r"A-1 \(status\), A-2 \(directness\)")
        self.artifacts[0]["status"] = "verified"
        self.quiet(claim)


class TestRelationships(Case):
    def tie(self, number, a="P-1", b="P-2", **extra):
        return dict(dict(relationship_id=f"R-{number}", person_a_id=a, person_b_id=b, relationship_type="parent-of",
                         biological_legal_household="biological", supporting_artifact_ids="A-1;A-2", status="Proven",
                         rationale="Both name them."), **extra)

    def found(self, *ties):
        self.write("relationship-register.csv", *ties)
        errors, warnings = self.check()
        self.assertEqual(errors, [])
        return warnings

    def test_two_grades_for_one_relationship(self):
        """Q730"""
        for one, two in (("Proven", "Unresolved"), ("Proven", "Possible"), ("Possible", "Unresolved"), ("Unresolved", "Probable"),
                         ("Proven", "Probable"), ("Possible", "Disproven")):
            with self.subTest(one=one, two=two):
                found = self.found(self.tie(1, status=one), self.tie(2, status=two))
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], "R-2 and R-1: conflicting grades")
                for change in (dict(biological_legal_household="adoptive"), dict(b="P-3"), dict(biological_legal_household=""),
                               dict(relationship_type="godparent-of")):
                    self.assertEqual(self.found(self.tie(1, status=one), self.tie(2, status=two, **change)), [])
        for one, two in (("Proven", "proven"), ("Possible", "hypothesis"), ("Probable", "single-source"), ("Unresolved", "Unresolved"),
                         ("Proven", "corroborated")):
            with self.subTest(one=one, two=two):
                self.assertEqual(self.found(self.tie(1, status=one), self.tie(2, status=two)), [])
        spouses = dict(relationship_type="spouse-of", biological_legal_household="legal")
        found = self.found(self.tie(1, **spouses), self.tie(2, "P-2", "P-1", **dict(spouses, status="Possible")))
        self.assertEqual(len(found), 1)
        self.assertEqual(self.found(self.tie(1, **spouses), self.tie(
            2, **dict(spouses, status="Possible", biological_legal_household="household"))), [])
        # A blank grade already has its own warning.
        self.assertEqual(self.found(self.tie(1), self.tie(2, status="")), ["R-2: blank status"])
        # Two faults side by side.
        found = self.found(self.tie(1), self.tie(2, status="Possible"), self.tie(3, "P-3", "P-4"),
                           self.tie(4, "P-3", "P-4", status="Unresolved"))
        self.assertEqual([w[:11] for w in found], ["R-2 and R-1", "R-4 and R-3"])

    def test_three_biological_parents(self):
        """Q746"""
        three = [self.tie(n, f"P-{n}", "P-4") for n in (1, 2, 3)]
        found = self.found(*three)
        self.assertEqual(len(found), 1, found)
        self.assertRegex(found[0], r"^R-1, R-2, R-3: .*P-4.*biological")
        self.assertEqual(self.found(*three[:2]), [])
        for change in (dict(biological_legal_household="adoptive"), dict(biological_legal_household="step"),
                       dict(biological_legal_household=""), dict(status="Possible"), dict(status="Unresolved"),
                       dict(status="Disproven"), dict(b="P-5"), dict(relationship_type="godparent-of"), dict(a="P-2")):
            with self.subTest(change=change):
                args = dict(dict(a="P-3", b="P-4"), **change)
                self.assertEqual(self.found(*three[:2], self.tie(3, **args)), [])
        found = self.found(*three, *(self.tie(n + 3, f"P-{n}", "P-5", status="Probable") for n in (1, 2, 3)))
        self.assertEqual([w[:13] for w in found], ["R-1, R-2, R-3", "R-4, R-5, R-6"])


class TestEvents(Case):
    def born(self, *dates, role="biological", status="Probable", kind="parent-of", **extra):
        self.write("event-register.csv", *(
            dict(dict(event_id=f"E-{n}", person_ids=f"P-{n}", event_type="birth", date_as_written="x", date_sorted=date,
                      claim_ids="C-1", status="Probable"), **extra) for n, date in enumerate(dates, 1)))
        self.write("relationship-register.csv", *(
            dict(relationship_id=f"R-{n}", person_a_id=f"P-{n}", person_b_id=f"P-{n + 1}", relationship_type=kind,
                 biological_legal_household=role, supporting_artifact_ids="A-1", status=status, rationale="Act 1.")
            for n in range(1, len(dates))))
        errors, warnings = self.check()
        self.assertEqual(errors, [])
        return warnings

    def test_parent_under_14(self):
        """Q851"""
        for parent, child in (("1800", "1808"), ("1800", "1813"), ("1800-06", "1814-05"), ("1800-06-10", "1814-06-09"),
                              ("1800-06", "1813"), ("1800", "1800")):
            with self.subTest(parent=parent, child=child):
                found = self.born(parent, child)
                self.assertEqual(len(found), 1, found)
                self.assertRegex(found[0], r"^R-1: .*P-1.*E-1.*P-2.*E-2.*under 14")
        found = self.born("1808", "1800")
        self.assertEqual(len(found), 1)
        self.assertRegex(found[0], "R-1: .*E-1.*E-2.*born after the child")
        for parent, child in (("1800", "1814"), ("1800-06", "1814-06"), ("1800-06-10", "1814-06-10"), ("1800-06", "1814"),
                              ("1800", "1830"), ("", "1808"), ("1800", "")):
            with self.subTest(parent=parent, child=child):
                self.assertEqual(self.born(parent, child), [])
        for change in (dict(role="adoptive"), dict(role="step"), dict(role=""), dict(status="Possible"), dict(kind="godparent-of"),
                       dict(kind="spouse-of"), dict(event_type="baptism"), dict(person_ids="P-1;P-2")):
            with self.subTest(change=change):
                self.assertEqual(self.born("1800", "1808", **change), [])
        # A child of 8 who is a parent at 7, too: two faults.
        found = self.born("1800", "1808", "1815")
        self.assertEqual([w[:4] for w in found], ["R-1:", "R-2:"])
        # An established date outweighs a rejected or a tentative one.
        self.born("1800", "1830")
        rows = self.rows("event-register.csv")
        for status in ("Possible", "Disproven"):
            self.write("event-register.csv", *rows, dict(rows[0], event_id="E-3", date_sorted="1820", status=status, claim_ids=""))
            self.assertEqual(self.check(), ([], []))

    def test_event_outside_a_life(self):
        """Q731"""
        def life(kind, date, people="P-1;P-2", status="Proven", born="1870", died="1940", vital="Proven"):
            self.write("event-register.csv", *(
                dict(event_id=f"E-{n}", person_ids=who, event_type=what, date_as_written="x", date_sorted=when,
                     claim_ids="C-1", status=grade) for n, (what, when, who, grade) in enumerate(
                         (("birth", born, "P-1", vital), ("death", died, "P-1", vital), (kind, date, people, status)), 1)))

        for kind, date, other in (("marriage", "1950", "E-2"), ("Census", "1941", "E-2"), ("residence", "1860", "E-1"),
                                  ("naturalisation", "1950-03", "E-2"), ("divorce", "1869-12-31", "E-1")):
            with self.subTest(kind=kind, date=date):
                life(kind, date)
                self.one(rf"^P-1: .*E-3.*{date}.*{other}.*namesake")
        life("marriage", "1940-07-02", died="1940-07-01")
        self.one("E-3")
        for kind, date in (("burial", "1941"), ("probate", "1941"), ("marriage of a child", "1950"), ("marriage", "1940"),
                           ("marriage", "1940-12"), ("residence", "1870"), ("census", "1900"), ("census", "")):
            with self.subTest(kind=kind, date=date):
                life(kind, date)
                self.quiet()
        life("marriage", "1950", status="Disproven")
        self.assertFalse([w for w in self.check()[1] if "namesake" in w])
        life("marriage", "1950", people="P-2")
        self.quiet()
        life("marriage", "1950", vital="Disproven")
        self.assertFalse([w for w in self.check()[1] if "namesake" in w])

    def test_unconverted_julian_date(self):
        """Q540"""
        def event(calendar, written, date):
            self.write("event-register.csv", dict(event_id="E-1", person_ids="P-1", event_type="birth", date_as_written=written,
                                                  calendar=calendar, date_sorted=date, claim_ids="C-1", status="Probable"))

        for calendar, written in (("Julian", "1879-03-15"), ("julian", "15 March 1879"), ("Juliański", "15 marca 1879"),
                                  ("юлианский", "15 марта 1879 г."), ("юліанський", "15.03.1879"), ("Julianisch", "15. März 1879"),
                                  ("Julian (Old Style)", "March 15, 1879"), ("Old Style", "15/3/1879")):
            with self.subTest(written=written):
                event(calendar, written, "1879-03-15")
                self.one("^E-1: .*Julian.*1879-03-15.*1879-03-27")
                event(calendar, written, "1879-03-27")
                self.quiet()
        for calendar, written, date in (
            ("Gregorian", "1879-03-15", "1879-03-15"), ("", "1879-03-15", "1879-03-15"), ("unknown", "1879-03-15", "1879-03-15"),
            ("Julian", "1879", "1879"), ("Julian", "March 1879", "1879-03"), ("Julian", "15/27 March 1879", "1879-03-27"),
            ("Julian and Gregorian", "15.03.1879", "1879-03-15"), ("Julian", "15 (27) March 1879", "1879-03-27"),
            ("Julian", "25 декабря 1879", "1880-01-06"), ("григорианский", "15 марта 1879", "1879-03-15"),
            ("Julian", "Ides of March 1879", "1879-03-27"), ("not Julian", "1879-03-15", "1879-03-15"),
        ):
            with self.subTest(calendar=calendar, written=written):
                event(calendar, written, date)
                self.quiet()
        for written, expected in (("1900-01-20", "1900-02-01"), ("1700-02-20", "1700-03-02"), ("1918-02-01", "1918-02-14")):
            event("Julian", written, written)
            self.one(expected)
        event("Julian", "9999-12-31", "9999-12-31")
        self.check()


class TestCaseFiles(Case):
    def test_windows_paths(self):
        """Q749"""
        (self.case / "sources/s.jpg").write_bytes(b"scan")
        right = hashlib.sha256(b"scan").hexdigest()
        for path in ("sources/s.jpg", f"sources{SLASH}s.jpg", f".{SLASH}sources{SLASH}s.jpg"):
            with self.subTest(path=path):
                self.artifacts[0].update(source_url_or_path=path, sha256="0" * 64)
                self.one(r"^A-1: .*s\.jpg differs from its stored SHA-256")
                self.artifacts[0]["sha256"] = right
                self.quiet()
                self.write("artifact-region.csv", dict(region_id="X-1", artifact_id="A-1", image_path=path, locator="p. 1", box="0,0,1,1"))
                self.quiet()
                self.write("artifact-region.csv")
        self.artifacts[0].update(source_url_or_path="https://example.org/1", sha256="0" * 64,
                                 access_notes=f"source_key=1; snapshot=sources{SLASH}s.jpg")
        self.one("A-1: .*differs")
        self.artifacts[0]["access_notes"] = ""
        for path in (f"C:{SLASH}Users{SLASH}Ada{SLASH}s.jpg", f"{SLASH}{SLASH}server{SLASH}share{SLASH}s.jpg", f"..{SLASH}s.jpg",
                     f"album {SLASH} box 2", SLASH, "https://example.org/a"):
            with self.subTest(path=path):
                self.artifacts[0]["source_url_or_path"] = path
                self.quiet()
        self.write("artifact-region.csv", dict(region_id="X-1", artifact_id="A-1", image_path=f"sources{SLASH}none.jpg",
                                               locator="p. 1", box="0,0,1,1"))
        self.one("X-1: image_path does not point to a local scan")

    def test_crop_of_another_file(self):
        """Q750"""
        (self.case / "sources/s.jpg").write_bytes(b"scan")
        (self.case / "crops").mkdir()
        digest = hashlib.sha256(b"scan").hexdigest()
        region = dict(region_id="X-1", artifact_id="A-1", image_path="sources/s.jpg", locator="p. 1", box="0,0,1,1")
        self.write("artifact-region.csv", region)
        note = dict(artifact_id="A-1", image_path="sources/s.jpg", box=[0, 0, 1, 1], rotation=0, locator="p. 1",
                    image_sha256=digest, matches_artifact_sha256=False)
        (self.case / "crops/X-1.json").write_text(json.dumps(note), encoding="utf-8")
        first = self.artifacts[0]
        first["sha256"] = "0" * 64
        self.one("^X-1: .*sha256 of A-1")
        for source in ("https://example.org/book.pdf?page=3", "sources.PDF, p. 4", "https://example.org/a.djvu", "book.tiff"):
            with self.subTest(source=source):
                first["source_url_or_path"] = source
                self.quiet()
        for source in ("https://example.org/pdf/3", "https://example.org/a.jpg", "PDF viewer"):
            first["source_url_or_path"] = source
            self.one("^X-1")
        first["source_url_or_path"] = ""
        for text in ("Page 3 exported from the book file.", "s.jpg is page 3 of the book.", "Strona wyeksportowana z pliku.",
                     "Страница экспортирована из файла.", "Сторінку експортовано з файлу.", "Seite 3, exportiert."):
            with self.subTest(text=text):
                self.write("artifact-region.csv", dict(region, notes=text))
                self.quiet()
        self.write("artifact-region.csv", dict(region, notes="The clerk wrote the name twice."))
        self.one("^X-1")
        for value in (digest, digest.upper(), ""):  # A corrected register clears it.
            first["sha256"] = value
            self.quiet()
        # An imported lead stores the hash of its snapshot, which names no scan.
        (self.case / "sources/lead.json").write_bytes(b"{}")
        first.update(sha256=hashlib.sha256(b"{}").hexdigest(), access_notes="source_key=1; snapshot=sources/lead.json")
        self.quiet()

    def test_blocked_search_names_its_blocker(self):
        """Q735"""
        for blocker in ("", "?", "none", "brak", "нет"):
            with self.subTest(blocker=blocker):
                self.write("search-log.csv", dict(search_id="S-1", result_status="Blocked", blocker=blocker))
                self.one("^S-1: result_status=blocked.*blocker")
        for status, blocker in (("blocked", "login"), ("blocked", "wymagane logowanie"), ("blocked", "нужен вход"),
                                ("blocked", "потрібен вхід"), ("blocked", "Anmeldung nötig"), ("partial", ""), ("not-found", "")):
            with self.subTest(blocker=blocker):
                self.write("search-log.csv", dict(search_id="S-1", query="surname Mill", result_status=status, blocker=blocker))
                self.quiet()
        self.write("search-log.csv", *(dict(search_id=f"S-{n}", result_status="blocked") for n in (1, 2)))
        self.assertEqual([w[:3] for w in self.check()[1]], ["S-1", "S-2"])

    def test_blank_case_folder(self):
        """Q776"""
        path = self.case.parent / "export.json"
        path.write_text('{"source": "manual", "source_or_domain": "Mill", "query": "Ada", "items": []}', encoding="utf-8")
        extra = {audit: (), leads: ("--input", str(path), "--research-goal", "Find Ada")}
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.case)
        before = sorted(p.read_bytes() for p in self.case.iterdir() if p.is_file())
        for tool, args in (*extra.items(), (audit, ("--init",))):
            for blank in ("", "  "):
                with self.subTest(tool=tool.__name__, args=args, blank=blank), redirect_stderr(io.StringIO()) as err:
                    with self.assertRaises(SystemExit) as caught:
                        tool.main(["--case-dir", blank, *args])
                    self.assertEqual(caught.exception.code, 2)
                    self.assertRegex(err.getvalue(), "case folder is blank. Set the path")
        self.assertEqual(sorted(p.read_bytes() for p in self.case.iterdir() if p.is_file()), before)
        for tool, args in extra.items():
            with redirect_stdout(io.StringIO()):
                self.assertEqual(tool.main(["--case-dir", ".", *args]), 0)
        self.assertEqual(len(self.rows("search-log.csv")), 1)

    def test_init_reports_an_ignored_question(self):
        """Q554"""
        def init(folder, *args):
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(audit.main(["--init", "--case-dir", str(folder), *args]), 0)
            return out.getvalue()

        intake = self.case / "case-intake.yaml"
        before = intake.read_bytes()
        text = init(self.case, "--research-question", "Who was Ada?")
        self.assertRegex(text, r"case-intake\.yaml was kept.*question was not saved.*research_question")
        self.assertNotRegex(text, "subject")
        text = init(self.case, "--research-question", "Who was Ada?", "--subject-label", "Ada")
        self.assertRegex(text, "question and .*subject label were not saved")
        self.assertRegex(init(self.case, "--subject-label", "Ada"), "subject label was not saved")
        self.assertEqual(intake.read_bytes(), before)
        for args in ((), ("--research-question", ""), ("--research-question", " ")):
            self.assertNotIn("not saved", init(self.case, *args))
        new = self.case.parent / "new"
        for question in ("Kim była Ada \"Mill\"?", "Kim była Ada \"Mill\"?"):  # The second run finds the same question saved.
            self.assertNotIn("not saved", init(new, "--research-question", question, "--subject-label", "Ада"))


class TestReportNames(Case):
    def named(self, text, *people, name="final-report.md"):
        self.write("person-register.csv", *people)
        for old in ("final-report.md", "report.html"):
            (self.case / old).unlink(missing_ok=True)
        self.report(text, name)
        self.quiet()
        with redirect_stdout(io.StringIO()) as out:
            audit.main(["--case-dir", str(self.case)])
        for person in people:
            self.assertNotIn(person["preferred_label"], out.getvalue())
        listed = self.summary()["people_to_review_in_report"]
        self.assertEqual("Review their privacy" in out.getvalue(), bool(listed))
        return listed

    def test_living_person_named_without_an_id(self):
        """Q837"""
        anna = dict(person_id="P-1", living_status="living", preferred_label="Anna Mill", birth_estimate="1980")
        for text in ("Anna Mill, born 1980, lives in Vale.", "**Anna Mill**", "_Anna Mill_'s house", "ANNA MILL", "Anna\nMill",
                     "Anna\u00a0Mill", "[[Anna Mill]]", "| Anna Mill | 1980 |", "**Anna** Mill"):
            with self.subTest(text=text):
                self.assertEqual(self.named(f"# Family\n\n{text}\n", anna), ["P-1 (living)"])
        for text in ("Anna Miller", "Joanna Mill", "Anna Mill-Berg", "Anna, Mill owner", "Mill", "Anna", "Anna\n\nMill", "Anna Maria Mill",
                     "https://example.org/Anna Mills", "Anna z domu Mill", "Анна Мілль", "Anna. Mill Street"):
            with self.subTest(text=text):
                self.assertEqual(self.named(f"# Family\n\n{text}\n", anna), [])
        for page in ("<p>Anna Mill, born 1980, lives in Vale.</p>", "<h2><b>Anna</b> Mill</h2>", "<td>Anna&nbsp;Mill</td>"):
            with self.subTest(page=page):
                self.assertEqual(self.named(page, anna, name="report.html"), ["P-1 (living)"])
        self.assertEqual(self.named("<p>Anna Miller</p><p>Anna</p><p>Mill</p>", anna, name="report.html"), [])
        for label, text in (("Zoe\u0301 Łąka", "Zoé łąka"), ("Анна Мельник", "Анна Мельник, 1980"), ("Ганна Мельник", "Ганна Мельник"),
                            ("Jörg Groß", "JÖRG GROSS"), ("Anna Mill (née Berg)", "Anna Mill"), ("Eva Mill–Berg", "Eva Mill-Berg")):
            with self.subTest(label=label):
                self.assertEqual(self.named(text, dict(anna, preferred_label=label)), ["P-1 (living)"])
        # One word, a redacted label, and people who are not marked living.
        for label, text in (("Anna", "Anna"), ("Living Person", "One living person asked."), ("Private person", "a private person"),
                            ("osoba żyjąca", "osoba żyjąca"), ("?? ??", "?? ??")):
            with self.subTest(label=label):
                self.assertEqual(self.named(text, dict(anna, preferred_label=label)), [])
        for status, listed in (("deceased", []), ("unknown", ["P-1 (unknown)"]), ("", ["P-1 (not recorded)"])):
            self.assertEqual(self.named("Anna Mill", dict(anna, living_status=status)), listed)
        self.assertEqual(self.named("Anna Mill and Jan Berg", anna, dict(anna, person_id="P-2", preferred_label="Jan Berg")),
                         ["P-1 (living)", "P-2 (living)"])

    def test_names_are_fast(self):
        """Q837"""
        people = [dict(person_id=f"P-{n}", preferred_label=f"Anna Mill{n}") for n in range(5_000)]
        text = "Anna Mill was here. " * 40_000
        start = time.process_time()
        self.assertEqual(audit.named_labels(text + "Anna Mill77", people), {"P-77"})
        for char in ("a", " ", "\n", "Anna ", "(", "-", "\n "):
            audit.named_labels(char * 20_000, people + [dict(person_id="P-X", preferred_label="(" * 20_000 + " a b")])
        self.assertLess(time.process_time() - start, 4)

    def test_unknown_search_id(self):
        """Q641"""
        self.write("search-log.csv", dict(search_id="S-0001", result_status="partial"))
        self.report("# R\n\nSee S-0099 and C-9.\n")
        self.assertEqual(self.check(), ([
            "final-report.md:3: cites C-9, which does not exist in registers",
            "final-report.md:3: cites S-0099, which does not exist in registers"], []))
        for text in ("See S-0001.", "[S-0001]", "S-0001–S-0001", "Microfilm S-1234", "reel S-12", "rolka S-12", "плёнка S-12", "мікрофільм S-12",
                     "Film Nr. S-12", "GARF, fond S-12, op. 1", "sygn. S-12", "Signatur S-12", "S-12/34", "S-12-34", "US-12", "S-Bahn", "S. 12",
                     "https://example.org/S-99", "droga S19", "call number S-12"):
            with self.subTest(text=text):
                self.report(f"# R\n\n{text}\n")
                self.quiet()
        self.report("S-0099")
        (self.case / "search-log.csv").unlink()
        self.quiet()  # Without a log the audit cannot know the ID.
        self.write("search-log.csv")
        self.assertEqual(len(self.check()[0]), 1)
        self.write("search-log.csv", dict(search_id="Q-7", result_status="partial"))
        self.quiet()  # This log numbers its searches another way.
        self.write("search-log.csv", dict(search_id="S-0001"))
        with (self.case / "search-log.csv").open("a", encoding="utf-8") as log:
            log.write("S-0099,2020\n")
        errors = self.check()[0]
        self.assertEqual(len(errors), 1)
        self.assertIn("fewer fields", errors[0])


class TestReportGrades(unittest.TestCase):
    statuses = {"C-1": "Probable", "C-2": "Unresolved", "R-1": "Proven", "BIRTH": "Proven"}

    def run_text(self, text):
        warnings = []
        return audit.audit_markdown_report(text, {}, self.statuses, warnings)[0], warnings

    def fails(self, text, *expected, odd=0):
        with self.subTest(text=text):
            errors, warnings = self.run_text(text)
            self.assertEqual(errors, [
                f"final-report.md:{line}: {item} is {grade!r} in report, but {self.statuses[item]!r} in register"
                for line, item, grade in expected])
            self.assertEqual(len(warnings), odd, warnings)

    def passes(self, *texts):
        for text in texts:
            self.fails(text)

    def test_wrapped_grade_tag(self):
        """Q742"""
        for text in ("Ada was born in 1880 [C-1:\nProven] in Mill.", "> Born [C-1:\n> Proven].", "- Born [C-1:\n  Proven].",
                     "Born [C-1: \n**Proven**].", "Born (C-1:\nProven).", "Born [**C-1**:\nProven].", "Born [C-1,\nProven]."):
            self.fails(text, (1, "C-1", "Proven"))
            self.passes(text.replace("Proven", "Probable"))
        self.fails("Text.\n\nBoth [C-1, C-2:\nProven].", (3, "C-1", "Proven"), (3, "C-2", "Proven"))
        self.fails("Born [C-1:\nProven], died [C-2:\nPossible].", (1, "C-1", "Proven"), (2, "C-2", "Possible"))
        self.fails("Born [C-1: Proven] [C-2:\nPossible].", (1, "C-1", "Proven"), (1, "C-2", "Possible"))
        self.passes("[C-1:\n\nProven]", "[C-1:\n   \nProven]", "[C-1:\n## Proven]", "[C-1:\n| Proven] |", "[C-1:\ntwo acts, one is\nProven]",
                    "[C-1: two\nacts]", "(Mill:\nProven)", "[C-1:", "C-1:\nProven", "[dwa akty:\nProven]", "[дело 4:\nProven]",
                    "[C-1:\nProven?", "(see C-1:\nProven acts)", "Akt [C-1: Probable]\nProven]")

    def test_wide_dash_in_tables_and_headings(self):
        """Q743"""
        head = "| Claim ID | Status |\n|---|---|\n"
        for dash in "–—−‑":
            self.fails(f"{head}| C{dash}1 | Proven |", (3, "C-1", "Proven"), odd=1)
            self.fails(f"### C{dash}1\n**Status:** Proven", (2, "C-1", "Proven"), odd=1)
            self.fails(f"{head}| C{dash}1 | Probable |\n\n### C{dash}1 birth\n**Status:** Probable", odd=1)
        self.fails("| C–1 | Proven |", (1, "C-1", "Proven"), odd=1)
        self.fails(f"{head}| [C–1](#c) | Proven |\n| C–2, C-1 | Proven |", (3, "C-1", "Proven"), (4, "C-2", "Proven"),
                   (4, "C-1", "Proven"), odd=2)
        self.fails("### C–1 — Proven", (1, "C-1", "Proven"), odd=1)
        self.fails("### C-1—birth\n**Status:** Proven", (2, "C-1", "Proven"))
        self.passes("### C-1–C-2 — Proven", "### 1880–1890\n**Status:** Proven", "### Birth — Proven", "### Birth\n**Status:** Possible",
                    f"{head}| 1880–1890 | Proven |", f"{head}| C-1–C-2 | Proven |", f"{head}| Birth | Possible |",
                    "### Kowalscy 1880—1890\nStatus: Proven", "### Фонд С–1\nStatus: Proven", "### Родина 1880–90\nStatus: Proven",
                    "### Familie Groß–Berg 1\nStatus: Proven", "| Mill–1 | Proven |")

    def test_chronology_grades(self):
        """Q758"""
        head = ("| Date (as written + calendar) | Normalized Date | Event and status | Historical Place & Jurisdiction | Person ID | Artifacts |\n"
                "|---|---|---|---|---|---|\n")

        def row(event, artifacts="A-1"):
            return f"{head}| 1880 | 1880 | {event} | Mill | P-1 | {artifacts} |"

        for event in ("born, Proven (C-1)", "born, **Proven** (C-1)", "born: proven [C-1]", "born (Proven), C-1", "born — Proven, C-1",
                      "born Proven (C-1)", "born, Proven C-1", "Proven (C-1)", "ur., Proven (C-1)", "род., Proven (C-1)", "нар., Proven (C-1)",
                      "geb., Proven (C-1)", "born<br>Proven (C-1)", "born; `Proven`; `C-1`"):
            with self.subTest(event=event):
                errors = self.run_text(row(event))[0]
                self.assertEqual(len(errors), 1, errors)
                self.assertRegex(errors[0], r"^final-report\.md:3: C-1 is '[Pp]roven' in report, but 'Probable' in register$")
                self.passes(re.sub("[Pp]roven", "Probable", row(event)))
        self.fails(row("born, Proven", "A-1; C-1"), (3, "C-1", "Proven"))
        self.fails(row("born, Proven (C-1)") + "\n| 1890 | 1890 | died, Possible (C-2) | Mill | P-1 | A-2 |",
                   (3, "C-1", "Proven"), (4, "C-2", "Possible"))
        self.passes(*map(row, (
            "born, not proven (C-1)", "born, Proven? (C-1)", "born, Proven → Probable (C-1)", "born at a possible address (C-1)",
            "born, proven by two acts (C-1)", "born, Proven (C-1, C-2)", "born, previously Proven (C-1)", "born, Proven", "born (C-1)",
            "born, not Proven (C-1)", "born, not yet Proven (C-1)", "born, has not yet been Proven (C-1)", "udowodnione (C-1)", "доказано (C-1)", "доведено (C-1)", "bewiesen (C-1)",
            "born, Proven (C-1); died, Possible (C-2)", "born, unresolved surname (C-1)", "born; possible, see C-1", "born, Proven (A-1)")))
        for label in ("Candidate Status", "Living status", "Marital status", "Search status", "Previous status"):
            self.passes(f"| Name | {label} |\n|---|---|\n| Ada | son, Possible (C-1) |")
        self.passes("| Name | Notes |\n|---|---|\n| Ada, status unclear | born, Proven (C-1) |")
        template = (Path(audit.__file__).resolve().parent.parent / "assets/final-report.template.md").read_text(encoding="utf-8")
        blank = "|---|---|---|---|---|---|\n| | | | | | |"
        self.assertIn("Event and status", template)
        filled = template.replace(blank, blank.replace("| | | | | | |", "| 1880 | 1880 | born, Proven (C-1) | Mill | P-1 | A-1 |"))
        self.assertEqual(len([e for e in self.run_text(filled)[0] if "C-1 is 'Proven'" in e]), 1)

    def test_new_patterns_are_fast(self):
        long = 20_000
        texts = [c * long for c in ("a", "-", "–", "*", "_", "(", "[", " ", "C–1 ", "(C-1", "[C-1:", "a,", "[a,", "C–", "Proven ", ", Proven", "1–")]
        texts += [f"[C-1{' ' * long}x", f"[{'a-' * long}:", f"born,{' ' * long}Proven{' ' * long}x"]
        for text in texts:
            for page in (text, f"{text}\nProven]", f"### {text}", f"| Event and status |\n| {text} C-1 |", f"| ID | Status |\n| {text} | Proven |"):
                start = time.process_time()
                self.run_text(page)
                self.assertLess(time.process_time() - start, 1, page[:40])


class TestImports(Case):
    def setUp(self):
        super().setUp()
        self.input = self.case.parent / "ada export.json"

    def load(self, *ids, **extra):
        self.input.write_text(json.dumps(dict(source="manual", source_or_domain="Mill Archive", query="Ada", items=[
            dict(id=i, source_title="Act") for i in ids], **extra)), encoding="utf-8")
        return leads.register(self.case, self.input, "Find Ada")["artifact_ids"]

    def refused(self, *ids):
        with self.assertRaises(leads.RegisterError) as caught:
            self.load(*ids)
        return str(caught.exception)

    def snapshots(self):
        return sorted((self.case / "sources/manual").glob("*.json"))

    def test_broken_rows_and_repeated_ids(self):
        """Q545"""
        self.load("1", "2")
        path = self.case / "artifact-register.csv"
        good = path.read_bytes()
        path.write_bytes(good + b"A-0003,2020,Act\r\n")
        self.assertRegex(self.refused("3"), r"^Malformed CSV row in artifact-register\.csv: line 4 has 3 of 23 fields\.")
        path.write_bytes(good + b"A-0003,2020,Act\r\n" + b"A-0004" + b"," * 23 + b"x\r\n")
        self.assertRegex(self.refused("3"), "line 4 has 3 of 23 fields.*line 5 has 24 or more|line 4 has 3 of 23 fields.*line 5 has 24 of 23")
        path.write_bytes(good + b"A-0002" + b"," * 22 + b"\r\n")
        self.assertRegex(self.refused("3"), r"Blank or duplicate artifact_id in artifact-register\.csv: A-0002 \(lines 3, 4\)")
        path.write_bytes(good + b",2020" + b"," * 21 + b"\r\n" + b"A-0001" + b"," * 22 + b"\r\n")
        self.assertRegex(self.refused("3"), r"blank \(line 4\).*A-0001 \(lines 2, 5\)|A-0001 \(lines 2, 5\).*blank \(line 4\)")
        path.write_bytes(good)
        log = self.case / "search-log.csv"
        log.write_bytes(log.read_bytes() + b"S-0009,x\r\n")
        self.assertRegex(self.refused("3"), r"search-log\.csv: line 3 has 2 of 12 fields")

    def test_unreadable_json_names_its_file(self):
        """Q635"""
        for data, reason in ((b'{"source": "manual",\n "query": }', "line 2"), (b"", "empty"), (b" \n", "empty"),
                             ('{"source": "manual", "query": "Łąka"}'.encode("cp1250"), "UTF-8"), (b"[1]", "object"),
                             (b'{"a": 1, "a": 2}', "Duplicate JSON field"), (b'{"a": NaN}', "Nonfinite")):
            with self.subTest(data=data):
                self.input.write_bytes(data)
                with redirect_stderr(io.StringIO()) as err:
                    code = leads.main(["--case-dir", str(self.case), "--input", str(self.input), "--research-goal", "Find Ada"])
                self.assertEqual(code, 1)
                self.assertRegex(err.getvalue(), rf"^Error: ada export\.json: .*{reason}")
        self.load("1")
        old, = self.snapshots()
        self.write("artifact-register.csv")
        old.write_bytes(b'{"record": ')
        self.assertRegex(self.refused("1"), rf"^{old.name}: ")

    def test_repeat_import_after_the_scan_hash(self):
        """Q745"""
        self.load("1", "2")
        rows = self.rows("artifact-register.csv")
        rows[0].update(sha256=hashlib.sha256(b"scan").hexdigest(), status="verified", directness="direct")
        self.write("artifact-register.csv", *rows)
        self.assertEqual(self.load("1", "2"), ["A-0001", "A-0002"])
        self.assertEqual(self.load("1", "3"), ["A-0001", "A-0003"])
        self.assertEqual(self.rows("artifact-register.csv")[0]["sha256"], rows[0]["sha256"])
        path = next(p for p in self.snapshots() if json.loads(p.read_bytes())["source_record_id"] == "1")
        good = json.loads(path.read_bytes())
        for change in (dict(record=dict(good["record"], source_title="Act 9")), dict(source_record_id="9"), dict(source="gwar"),
                       dict(record=None), dict(record=[])):
            with self.subTest(change=change):
                path.write_text(json.dumps(dict(good, **change)), encoding="utf-8")
                self.assertRegex(self.refused("1"), "A-0001: snapshot .* differs from its stored SHA-256")
        for data in (b"Private", b"", b"[]", b"{}"):
            path.write_bytes(data)
            self.assertRegex(self.refused("1"), "A-0001: snapshot .* differs from its stored SHA-256")

    def test_unchecked_lead_keeps_its_snapshot_hash(self):
        """A changed capture time stops the import while the row is still a lead"""
        self.load("1")
        path = self.snapshots()[0]
        good = json.loads(path.read_bytes())
        path.write_text(json.dumps(dict(good, registered_at="1999-01-01T00:00:00Z")), encoding="utf-8")
        self.assertRegex(self.refused("1"), "A-0001: snapshot .* differs from its stored SHA-256")

    def test_snapshot_path_has_forward_slashes(self):
        """Q749"""
        self.load("1")
        self.assertRegex(self.rows("artifact-register.csv")[0]["access_notes"], r"snapshot=sources/manual/[0-9a-f]{16}\.json$")
        self.assertIn("snapshot={snap_path.relative_to(case).as_posix()}", Path(leads.__file__).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
