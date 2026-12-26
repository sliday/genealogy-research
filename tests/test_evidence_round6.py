"""Audit fictional registers and lead imports for the sixth review."""
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import evidence_audit as audit, register_search as leads

SCRIPT = Path(audit.__file__).resolve()


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.case = Path(folder.name).resolve() / "case"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(audit.init_case(self.case), 0)

    def write(self, name, *rows):
        with (self.case / name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=audit.REGISTER_SCHEMAS[name])
            writer.writeheader()
            writer.writerows(rows)

    def append(self, name, text):
        with (self.case / name).open("a", newline="", encoding="utf-8") as stream:
            stream.write(text)


class TestAudit(Case):
    def setUp(self):
        super().setUp()
        self.first, self.second = (
            dict(artifact_id=f"A-{n}", independence_group=group, directness="direct", originality="original",
                 provenance_level="verified", archival_reference=f"RGIA f.1 op.2 d.{n}", status="verified")
            for n, group in ((1, "X"), (2, "Y")))
        self.claim = dict(claim_id="C-1", artifact_ids="A-1;A-2", status="Proven", rationale="Both name the child.")
        self.write("person-register.csv", {"person_id": "P-1"}, {"person_id": "P-2"})

    def check(self, *extra):
        self.write("artifact-register.csv", self.first, self.second, *extra)
        self.write("claims-register.csv", self.claim)
        result = audit.audit_case(self.case)
        return result["errors"], result["warnings"]

    def one(self, pattern, *extra):
        errors, warnings = self.check(*extra)
        self.assertEqual((errors, len(warnings)), ([], 1), warnings)
        self.assertRegex(warnings[0], pattern)

    def test_lead_marker_spellings(self):
        """Q527"""
        for field in ("directness", "status"):
            for value in ("lead-only", "lead only", "Lead_Only"):
                with self.subTest(field=field, value=value):
                    self.second.update(directness="direct", status="verified")
                    self.second[field] = value
                    self.one("C-1.*without lead-only artifacts")
        self.second.update(directness="direct", status="lead resolved")
        self.assertEqual(self.check(), ([], []))

    def test_dash_or_ellipsis_group_is_missing(self):
        """Q530"""
        for value in ("-", "—", "–", "...", "…"):
            with self.subTest(value=value):
                self.second["independence_group"] = value
                errors, warnings = self.check()
                self.assertEqual((errors, len(warnings)), ([], 2))
                self.assertIn("A-2: missing independence_group", warnings)
                self.assertRegex(warnings[1], "C-1.*fewer than 2 independent")
        self.second["independence_group"] = "Y—2"
        self.assertEqual(self.check(), ([], []))

    def test_unknown_group_in_a_claim_names_no_group(self):
        """Q528"""
        self.claim["status"] = "Possible"
        for mark in ("—", "...", "?", "unknown"):
            with self.subTest(mark=mark):
                self.first["independence_group"] = self.second["independence_group"] = mark
                self.claim["supporting_independence_groups"] = mark
                self.write("relationship-register.csv", dict(
                    relationship_id="R-1", person_a_id="P-1", person_b_id="P-2", relationship_type="parent", claim_ids="C-1",
                    supporting_artifact_ids="A-1;A-2", independence_groups=mark, status="Possible"))
                self.assertEqual(self.check()[0], [])
        self.first["independence_group"], self.claim["supporting_independence_groups"] = "X", "X;—"
        self.assertRegex(self.check()[0][0], "'—' is not backed")

    def test_negative_search_spellings(self):
        """Q534"""
        self.check()
        for value in ("not-found", "not found", "Not_Found"):
            with self.subTest(value=value):
                self.write("search-log.csv", dict(search_id="S-1", result_status=value, blocker="CAPTCHA"),
                           dict(search_id="S-2", result_status=value, artifact_ids="A-1"))
                warnings = audit.audit_case(self.case)["warnings"]
                self.assertEqual(len(warnings), 2)
                self.assertRegex(warnings[0], "S-1.*not-found with a blocker")
                self.assertRegex(warnings[1], "S-2.*not-found with artifact_ids")
        self.write("search-log.csv", dict(search_id="S-1", result_status="not found in index 2", blocker="CAPTCHA"),
                   dict(search_id="S-2", result_status="page_missing", artifact_ids="A-1"))
        self.assertEqual(audit.audit_case(self.case)["warnings"], [])

    def test_group_dash_and_space_variants_are_one_chain(self):
        """Q528"""
        for one, two in (("GARF-R1", "GARF–R1"), ("GARF-R1", "garf\u2011r1"), ("AP 1", "AP\u00a01"), ("AP 1", "AP  1")):
            with self.subTest(two=two):
                self.first["independence_group"], self.second["independence_group"] = one, two
                self.claim["supporting_independence_groups"] = f"{one};{two}"
                self.one(r"C-1.*fewer than 2 independent chains \(found 1\)")
        for one, two in (("R1", "R-1"), ("R1", "R 1"), ("R-1", "R 1"), ("d.4-5", "d.45"), ("d.4–5", "d.4–6"),
                         ("GARF-R1", "GARF-R-1")):
            with self.subTest(two=two):
                self.first["independence_group"], self.second["independence_group"] = one, two
                self.claim["supporting_independence_groups"] = f"{one};{two}"
                self.assertEqual(self.check(), ([], []))
        self.claim["supporting_independence_groups"] = "GARF-R2"
        self.assertRegex(self.check()[0][0], "'GARF-R2' is not backed")

    def test_shared_locator_across_groups(self):
        """Q529"""
        question = r"^C-1: A-1, A-2 cite the same .* Review whether"
        self.first["archival_reference"] = "RGIA f.1 op.2 d.3 l.4–5"
        self.second["archival_reference"] = "rgia  f.1 op.2 d.3 l.4-5"
        self.first["repository_or_archive"], self.second["repository_or_archive"] = "RGIA", "FamilySearch"
        self.one(question)
        for ref in ("RGIA f.1 op.2 d.3 l.4", "RGIA f.1 op.2 d.3 l.45", "RGIA f.1 op.2 d.3 l.4–6"):
            with self.subTest(ref=ref):
                self.second["archival_reference"] = ref
                self.assertEqual(self.check(), ([], []))
        # The same act number in two archives, or a bare collection name, is no shared locator.
        self.first["archival_reference"] = self.second["archival_reference"] = "Act 12"
        self.assertEqual(self.check(), ([], []))
        self.second["repository_or_archive"] = "RGIA"
        self.one(question)
        self.first["repository_or_archive"], self.second["repository_or_archive"] = "Mill Archive", "Hill Archive"
        for ref in ("f. 1 op. 2 d. 3", "фонд 1, опись 2, дело 3", "vol. 1 page 2 entry 3", "ф. 1, оп. 2, д. 3, лл. 4",
                    "ф. 1, оп. 2, д. 3, листы 4–5", "f. 1 op. 2 d. 3 ff. 4–5", "Bd. 1, Nr. 2, Blatt 3", "vols. 1 pages 2–3"):
            with self.subTest(ref=ref):  # Each archive has a fonds 1.
                self.first["archival_reference"] = self.second["archival_reference"] = ref
                self.assertEqual(self.check(), ([], []))
        self.first["archival_reference"] = self.second["archival_reference"] = "Parish book"
        self.assertEqual(self.check(), ([], []))

    def test_shared_url_across_groups(self):
        """Q529"""
        question = r"^C-1: A-1, A-2 cite the same .* Review whether"
        url = "https://example.org/ark:/1/AbC"
        for artifact in (self.first, self.second):
            artifact.update(archival_reference="", source_url_or_path=url)
        self.one(question)
        # One shared scan gives one question, not one for each field.
        for artifact in (self.first, self.second):
            artifact.update(archival_reference="RGIA f.1 op.2 d.3")
        self.one(question)
        for artifact in (self.first, self.second):
            artifact.update(sha256="a" * 64)
        self.one("share a SHA-256")
        for artifact in (self.first, self.second):
            artifact.update(sha256="", archival_reference="")
        for other in ("https://example.org/ark:/1/aBc", "https://example.org/ark:/1/AbC?page=2"):
            with self.subTest(other=other):
                self.second["source_url_or_path"] = other
                self.assertEqual(self.check(), ([], []))
        self.first["source_url_or_path"] = self.second["source_url_or_path"] = "https://example.org/"
        self.assertEqual(self.check(), ([], []))
        self.first.update(source_url_or_path=url, archival_reference="Act 1")
        self.second.update(source_url_or_path=url, archival_reference="Act 2")
        self.assertEqual(self.check(), ([], []))
        self.second.update(archival_reference="", independence_group="x")
        self.claim["status"] = "Probable"
        self.assertEqual(self.check(), ([], []))

    def test_import_that_points_to_a_local_file(self):
        """Q531: the stored hash of an import belongs to its snapshot."""
        (self.case / "sources/act.txt").write_text("Birth 1880", encoding="utf-8")
        lead = self.case / "lead.json"
        lead.write_text(json.dumps({"source": "manual", "source_or_domain": "Mill Archive", "query": "Ada", "items": [
            {"id": "1", "source_title": "Act", "source_url_or_path": "sources/act.txt"}]}), encoding="utf-8")
        leads.register(self.case, lead, "Find Ada")
        found = audit.audit_case(self.case)["warnings"]
        self.assertFalse([w for w in found if "SHA-256" in w], found)
        next(self.case.glob("sources/**/*.json")).write_text("{}", encoding="utf-8")
        self.assertTrue([w for w in audit.audit_case(self.case)["warnings"] if "differs from its stored SHA-256" in w])

    def test_linked_artifact_that_the_claim_never_cites(self):
        """Q532"""
        extra = dict(artifact_id="A-3", independence_group="Z", summary="says born 1875", related_claim_ids="C-1;C-1")
        self.first["related_claim_ids"] = "C-1"
        self.one("A-3.*C-1.*does not cite", extra)
        self.assertEqual(self.check(dict(extra, status="lead_only")), ([], []))
        self.claim.update(contradicting_artifact_ids="A-3")
        self.one("C-1.*contradicting_artifact_ids", extra)

    def test_changed_local_file(self):
        """Q531"""
        good = hashlib.sha256(b"x").hexdigest()
        (self.case / "sources/a.jpg").write_bytes(b"x")
        self.first.update(source_url_or_path="sources/a.jpg", sha256="0" * 64)
        self.one(r"A-1: sources/a\.jpg.*differs.*SHA-256")
        self.first["sha256"] = good.upper()
        self.assertEqual(self.check(), ([], []))
        self.second.update(source_url_or_path="sources/gone.jpg", sha256="1" * 64)
        self.one(r"A-2: sources/gone\.jpg.*not found")
        self.second["sha256"] = ""
        self.assertEqual(self.check(), ([], []))
        self.second["sha256"] = "1" * 64
        for path in ("https://example.org/sources/a.jpg", "family album, box 2", "example.org/a.jpg", "", "n/a",
                     "sources", "sources/a.jpg; sources/b.jpg"):
            with self.subTest(path=path):
                self.second["source_url_or_path"] = path
                self.assertEqual(self.check(), ([], []))
        self.second.update(source_url_or_path="sources/a.jpg#page=2", sha256=good, independence_group="x")
        self.claim["status"] = "Probable"
        self.assertEqual(self.check(), ([], []))

    def test_hash_check_stays_inside_the_case(self):
        """Q531"""
        outside = self.case.parent / "private.txt"
        outside.write_bytes(b"x")
        self.second["sha256"] = "1" * 64
        paths = ["../private.txt", "../gone.txt", "sources/../../private.txt", str(outside), "sources/\0a.jpg"]
        try:
            (self.case / "sources/link.txt").symlink_to(outside)
            (self.case / "sources/loop.txt").symlink_to(self.case / "sources/loop.txt")
            paths += ["sources/link.txt", "sources/loop.txt"]
        except OSError:
            pass
        artifacts = {"A-2": self.second}
        for path in paths:
            with self.subTest(path=path[:40]):
                self.second["source_url_or_path"] = path
                found = audit.file_warnings(artifacts, self.case)
                self.assertNotIn("differs", str(found))
                if "loop" not in path:
                    self.assertEqual(found, [])

    def test_console_without_cyrillic(self):
        """Q548"""
        self.check()
        name = "Ж-é-\U0001f600"
        self.write("relationship-register.csv", dict(relationship_id="R-1", person_a_id="P-1", person_b_id=name))
        for encoding in ("cp1252", "ascii", "utf-8"):
            env = {**os.environ, "PYTHONIOENCODING": encoding}
            command = [sys.executable, str(SCRIPT), "--case-dir", str(self.case)]
            text = subprocess.run(command, capture_output=True, env=env)
            self.assertEqual((text.returncode, text.stderr), (1, b""))
            out = text.stdout.decode(encoding)
            self.assertIn("Errors (1):", out)
            self.assertIn(name if encoding == "utf-8" else "\\u0416", out)
            result = subprocess.run([*command, "--json"], capture_output=True, env=env)
            self.assertEqual((result.returncode, result.stderr), (1, b""))
            out = result.stdout.decode(encoding)
            self.assertIn(name, json.loads(out)["errors"][0])
            self.assertEqual(name in out, encoding == "utf-8")

    def test_relationship_graded_above_its_claims(self):
        """Q533"""
        self.claim["status"] = "Possible"
        tie = dict(relationship_id="R-1", person_a_id="P-1", person_b_id="P-2", relationship_type="parent-of",
                   claim_ids="C-1", status="Proven", rationale="See the acts.")
        self.write("relationship-register.csv", tie)
        self.one("R-1.*Proven.*C-1.*Possible.*Review")
        self.write("relationship-register.csv", dict(tie, supporting_artifact_ids="A-1"))
        self.assertEqual(self.check(), ([], []))
        for status in ("Possible", "Probable"):
            self.write("relationship-register.csv", dict(tie, status=status))
            self.assertEqual(self.check(), ([], []))
        self.write("relationship-register.csv", tie)
        self.claim["status"] = "Probable"
        self.assertEqual(self.check(), ([], []))
        self.claim.update(status="Disproven")
        self.one("R-1: review whether C-1")

    def test_report_grade_with_an_odd_id_spelling(self):
        """Q536"""
        self.claim.update(claim_id="C-0001", status="Possible")
        report = self.case / "final-report.md"
        for tag in ("C–0001", "С-0001", "c-0001", "с\u20110001"):
            with self.subTest(tag=tag):
                report.write_text(f"# Report\n\nBorn 1880 [{tag}: Proven]\n", encoding="utf-8")
                errors, warnings = self.check()
                self.assertEqual(len(errors), 1)
                self.assertRegex(errors[0], "final-report.md:3: C-0001 is 'Proven' in report, but 'Possible'")
                self.assertEqual(len(warnings), 1)
                self.assertRegex(warnings[0], f"final-report.md:3: .*{tag}.*C-0001")
                report.write_text(f"[{tag}: Possible]\n[{tag}: Possible]", encoding="utf-8")
                errors, warnings = self.check()
                self.assertEqual((errors, len(warnings)), ([], 1))
        report.write_text("[C-0001: Possible] [С-0002: Proven] [C0001: Proven] [C–1: Proven]\n", encoding="utf-8")
        self.assertEqual(self.check(), ([], []))
        # Two register IDs that look alike cannot be told apart.
        statuses = {"C-1": "Possible", "С-1": "Proven"}
        self.assertEqual(audit.audit_markdown_report("[С-1: Proven] [c-1: Proven]", {}, statuses), ([], {}))

    def test_empty_spreadsheet_rows(self):
        """Q544"""
        self.check()
        self.write("search-log.csv", dict(search_id="S-1", result_status="partial"))
        for name in ("person-register.csv", "artifact-register.csv", "claims-register.csv", "search-log.csv",
                     "event-register.csv"):
            commas = "," * (len(audit.REGISTER_SCHEMAS[name]) - 1)
            self.append(name, f"{commas}\r\n{commas}\r\n{commas},,\r\n")
        result = audit.audit_case(self.case)
        self.assertEqual((result["errors"], result["warnings"]), ([], []))
        self.assertEqual(result["counts"]["artifacts"], 2)
        # A partly filled row keeps its finding and its position in the file.
        self.append("person-register.csv", ",Lina" + "," * 14 + "\r\n")
        self.append("search-log.csv", ",2020" + "," * 10 + "\r\n")
        result = audit.audit_case(self.case)
        self.assertEqual(result["warnings"], ["person_id: blank ID at CSV line 7"])
        self.assertEqual(result["errors"], ["search-log.csv: blank search_id at row 6"])

    def test_report_link_addresses(self):
        """Q538"""
        known = {"C-": {"C-1"}}
        for text in ("[scan](https://example.org/item/C-1234)", "<HTTP://example.org/C-1234>",
                     "See https://example.org/a_(b)/C-1234.", "| https://example.org/C-1234 | C-1 |"):
            with self.subTest(text=text):
                self.assertEqual(audit.audit_markdown_report(text, known, {}), ([], {}))
        for text in ("C-1234", "[C-1234](https://example.org/item/1)", "(https://example.org/a) C-1234",
                     "https://example.org/a|C-1234", "[a](https://example.org/a)C-1234"):
            with self.subTest(text=text):
                errors, _ = audit.audit_markdown_report(text, known, {})
                self.assertEqual(errors, ["final-report.md: cites C-1234, which does not exist in registers"])

    def test_death_before_birth(self):
        """Q539"""
        self.check()

        def warnings(*events):
            self.write("event-register.csv", *(
                dict(event_id=f"E-{n}", person_ids=people, event_type=kind, date_as_written="x", date_sorted=date,
                     status=status) for n, (people, kind, date, status) in enumerate(events, 1)))
            result = audit.audit_case(self.case)
            self.assertEqual(result["errors"], [])
            return result["warnings"]

        birth = ("P-1", "birth", "1880-01-01", "Possible")
        found = warnings(birth, ("P-1", "Death", "1870-01-01", "Possible"))
        self.assertEqual(len(found), 1)
        self.assertRegex(found[0], "P-1.*E-2.*1870-01-01.*E-1.*1880-01-01.*Review")
        found = warnings(("P-1", "death", "1880-03", "Possible"), ("P-1", "death", "1880", "Possible"),
                         ("P-1", "birth", "1880-05", "Possible"), ("P-1", "birth", "1880-06", "Possible"))
        self.assertEqual(len(found), 1)
        for events in (
            (birth, ("P-1", "death", "1880", "Possible")),
            (("P-1", "birth", "1880", "Possible"), ("P-1", "death", "1880-01-01", "Possible")),
            (birth, ("P-1", "death", "1880-01-01", "Possible")),
            (birth, ("P-2", "death", "1870", "Possible")),
            (birth, ("P-1", "death", "1870", "Disproven")),
            (birth, ("P-1", "burial", "1870", "Possible")),
            (birth, ("P-1", "death", "", "Possible")),
            # A birth row can also name the parents, and a father can die first.
            (("P-2;P-1", "birth", "1880", "Possible"), ("P-1", "death", "1879", "Possible")),
        ):
            with self.subTest(events=events):
                self.assertEqual(warnings(*events), [])


class TestImports(Case):
    def setUp(self):
        super().setUp()
        self.input = self.case.parent / "export.json"

    def load(self, data, goal="Check the index"):
        self.input.write_text(json.dumps(data), encoding="utf-8")
        return leads.register(self.case, self.input, goal)

    def manual(self, goal="Check the index", captured_at=None, **item):
        data = dict(source="manual", source_or_domain="Test", query="Trial",
                    items=[dict({"id": "1", "source_title": "Record"}, **item)])
        if captured_at is not None:
            data["captured_at"] = captured_at
        return self.load(data, goal)

    def rows(self, name="artifact-register.csv"):
        with (self.case / name).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    def test_unknown_capture_date(self):
        """Q552"""
        note = "Capture date not supplied; captured_at is the import time"
        self.manual()
        self.manual(captured_at=" ", id="2")
        self.manual(captured_at="2020-02-03", id="3")
        self.load(dict(source="familysearch", coverage={"complete": True}, query="Trial",
                       candidates=[dict(rid="ABC", record={"persons": {"p": {"name": "Lina"}}})]))
        rows = self.rows()
        for row in (rows[0], rows[1], rows[3]):
            self.assertRegex(row["captured_at"], r"^\d{4}-\d\d-\d\dT")
            self.assertIn(note, row["reliability_notes"])
            self.assertIn("Unverified lead", row["reliability_notes"])
        self.assertEqual(rows[2]["captured_at"], "2020-02-03")
        self.assertNotIn(note, rows[2]["reliability_notes"])

    def test_empty_rows_do_not_stop_an_import(self):
        """Q544"""
        for name in ("artifact-register.csv", "search-log.csv"):
            self.append(name, "," * (len(audit.REGISTER_SCHEMAS[name]) - 1) + "\r\n")
        self.assertEqual(self.manual()["artifact_ids"], ["A-0001"])
        self.assertEqual(len(self.rows()), 1)
        self.append("artifact-register.csv", "," * 22 + "\r\n,2020" + "," * 21 + "\r\n")
        with self.assertRaisesRegex(leads.RegisterError, "Blank or duplicate artifact_id"):
            self.manual(id="2")

    def test_relative_snapshot_path(self):
        """Q551"""
        self.manual()
        self.manual(id="2", source_url_or_path="https://example.org/2")
        first, second = self.rows()
        self.assertRegex(first["source_url_or_path"], r"^sources/manual/[0-9a-f]{16}\.json$")
        self.assertEqual(second["source_url_or_path"], "https://example.org/2")
        moved = self.case.rename(self.case.parent / "moved")
        data = (moved / first["source_url_or_path"]).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), first["sha256"])
        self.assertNotIn("sources/manual", str(audit.audit_case(moved)["warnings"]))

    def test_unknown_field_lists_the_accepted_ones(self):
        """Q553"""
        with self.assertRaises(leads.RegisterError) as caught:
            self.manual(url="https://example.org")
        message = str(caught.exception)
        self.assertRegex(message, r"^manual item #1 has unknown fields: url\. ")
        for field in leads.MANUAL_ITEM_KEYS:
            self.assertTrue(re.search(rf"\b{field}\b", message.split(". ", 1)[1]))

    def test_repeat_import_returns_the_search_id(self):
        """Q216"""
        first = self.manual()
        other = self.manual(goal="Check the scan")
        again = self.manual()
        self.assertEqual([r["search_id"] for r in (first, other, again)], ["S-0001", "S-0002", "S-0001"])
        self.assertEqual([r["added_search_log"] for r in (first, other, again)], [True, True, False])
        self.assertEqual(len(self.rows("search-log.csv")), 2)


if __name__ == "__main__":
    unittest.main()
