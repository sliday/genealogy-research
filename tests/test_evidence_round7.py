"""Audit fictional registers and reports for the seventh review."""
import csv
import hashlib
import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import evidence_audit as audit, register_search as leads


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.case = Path(folder.name).resolve() / "case"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(audit.init_case(self.case), 0)
        self.first, self.second = (
            dict(artifact_id=f"A-{n}", independence_group=group, directness="direct", originality="original",
                 provenance_level="verified", archival_reference=f"RGIA f.1 op.2 d.{n}", status="verified")
            for n, group in ((1, "X"), (2, "Y")))
        self.claim = dict(claim_id="C-1", artifact_ids="A-1;A-2", status="Proven", rationale="Both name the child.")
        self.write("person-register.csv", {"person_id": "P-1"}, {"person_id": "P-2"}, {"person_id": "P-3"})

    def write(self, name, *rows):
        with (self.case / name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=audit.REGISTER_SCHEMAS[name])
            writer.writeheader()
            writer.writerows(rows)

    def check(self, *extra):
        self.write("artifact-register.csv", self.first, self.second, *extra)
        self.write("claims-register.csv", self.claim)
        result = audit.audit_case(self.case)
        return result["errors"], result["warnings"]

    def one(self, pattern):
        errors, warnings = self.check()
        self.assertEqual((errors, len(warnings)), ([], 1), warnings)
        self.assertRegex(warnings[0], pattern)

    def run_text(self, *args):
        with redirect_stdout(io.StringIO()) as out:
            code = audit.main(["--case-dir", str(self.case), *args])
        return code, out.getvalue()


class TestRegisters(Case):
    def test_negative_search_is_reviewed_like_not_found(self):
        """Q638"""
        self.check()
        for value in ("negative", "Negative"):
            with self.subTest(value=value):
                self.write("search-log.csv", dict(search_id="S-1", query="surname Mill", result_status=value, blocker="login"),
                           dict(search_id="S-2", query="surname Mill", result_status=value, artifact_ids="A-1"))
                warnings = audit.audit_case(self.case)["warnings"]
                self.assertEqual(warnings, [
                    "S-1: result_status=negative with a blocker. Review coverage.",
                    "S-2: result_status=negative with artifact_ids. Review coverage."])
        self.write("search-log.csv", *(
            dict(search_id=f"S-{n}", query="surname Mill", result_status=status, blocker=blocker) for n, (status, blocker) in enumerate((
                ("negative", ""), ("negative", "none"), ("negative", "brak"), ("negative", "нет"), ("negative", "keine"),
                ("partial", "login"), ("blocked", "login"), ("negative control passed", "login")))))
        self.assertEqual(audit.audit_case(self.case)["warnings"], [])

    def test_lookalike_group_labels_are_one_chain(self):
        """Q625"""
        self.first["independence_group"], self.second["independence_group"] = "AP-1879", "АР-1879"
        self.one(r"C-1.*fewer than 2 independent chains \(found 1\)")
        self.claim["supporting_independence_groups"] = "АР-1879"
        self.first["independence_group"] = self.second["independence_group"] = "AP-1879"
        self.assertEqual(self.check()[0], [])
        self.claim["supporting_independence_groups"] = ""
        for one, two in (("AP-1879", "АР-1880"), ("ГАРФ-1", "РГИА-1"), ("Łódź-1", "Lodz-1"), ("Köln-1", "Koln-1"),
                         ("метрика", "исповедь")):
            with self.subTest(two=two):
                self.first["independence_group"], self.second["independence_group"] = one, two
                self.assertEqual(self.check(), ([], []))
        # A Cyrillic reference keeps its level words: each archive has a fonds 1.
        self.first.update(archival_reference="фонд 1, опись 2, дело 3", repository_or_archive="Mill Archive")
        self.second.update(archival_reference="фонд 1, опись 2, дело 3", repository_or_archive="Hill Archive")
        self.assertEqual(self.check(), ([], []))

    def test_unknown_group_in_other_spellings(self):
        """Q626"""
        for value in ("??", "n.a.", "tbc", "неизвестно", "Unbekannt", "nieznane", "(?)", "___"):
            with self.subTest(value=value):
                self.second["independence_group"] = value
                errors, warnings = self.check()
                self.assertEqual((errors, len(warnings)), ([], 2), warnings)
                self.assertIn("A-2: missing independence_group", warnings)
                self.assertRegex(warnings[1], "C-1.*fewer than 2 independent")
        for value in ("NA-1", "7", "неизвестный автор", "Brakel", "Ж", "Unbekannter Pfarrer"):
            with self.subTest(value=value):
                self.second["independence_group"] = value
                self.assertEqual(self.check(), ([], []))
        self.second["independence_group"] = ";"  # Still a malformed label.
        self.assertRegex(self.check()[0][0], "A-2: independence_group must hold a single token")
        self.second["independence_group"], self.claim["supporting_independence_groups"] = "Y", "X;??"
        self.assertRegex(self.check()[0][0], r"'\?\?' is not backed")

    def test_verified_lead_uses_its_own_scan(self):
        """Q624"""
        lead = self.case / "lead.json"
        lead.write_text(json.dumps({"source": "manual", "source_or_domain": "Mill Archive", "query": "Ada", "items": [
            {"id": "1", "source_title": "Act", "source_url_or_path": "https://example.org/1"}]}), encoding="utf-8")
        leads.register(self.case, lead, "Find Ada")
        with (self.case / "artifact-register.csv").open(encoding="utf-8", newline="") as stream:
            row = next(csv.DictReader(stream))
        snapshot_hash = row["sha256"]

        def found(**fields):
            self.write("artifact-register.csv", dict(row, independence_group="X", **fields))
            return [w for w in audit.audit_case(self.case)["warnings"] if w.startswith("A-0001")]

        scan = self.case / "sources/scan.jpg"
        scan.write_bytes(b"scan")
        good = hashlib.sha256(b"scan").hexdigest()
        verified = dict(source_url_or_path="sources/scan.jpg", sha256=good, status="verified", directness="direct")
        self.assertEqual(found(**verified), [])
        self.assertEqual(found(**dict(verified, directness="lead-only")), [])
        # The import hash can stay after the user adds the scan path.
        self.assertEqual(found(**dict(verified, sha256=snapshot_hash)), [])
        for text in ("https://example.org/1", "album, box 2", ""):
            self.assertEqual(found(source_url_or_path=text, status="verified", directness="direct"), [])
        scan.write_bytes(b"changed")
        warnings = found(**verified)
        self.assertEqual(len(warnings), 1)
        self.assertRegex(warnings[0], r"sources/scan\.jpg differs from its stored SHA-256")
        scan.unlink()
        self.assertRegex(found(**verified)[0], r"sources/scan\.jpg not found")
        next(self.case.glob("sources/manual/*.json")).write_text("{}", encoding="utf-8")
        for text in ("https://example.org/1", "album, box 2"):
            warnings = found(source_url_or_path=text, status="verified", directness="direct")
            self.assertEqual(len(warnings), 1)
            self.assertRegex(warnings[0], r"sources/manual/.*differs")

    def test_parent_of_spellings(self):
        """Q634"""
        self.check()

        def warnings(one, two, status="Probable"):
            self.write("relationship-register.csv", *(
                dict(relationship_id=f"R-{n}", person_a_id=a, person_b_id=b, relationship_type=kind,
                     supporting_artifact_ids="A-1;A-2", status=status, rationale="See the acts.")
                for n, (a, b, kind) in enumerate((("P-1", "P-2", one), ("P-2", "P-1", two)), 1)))
            return audit.audit_case(self.case)["warnings"]

        for one, two in (("parent of", "parent of"), ("Parent_of", "parent-of")):
            with self.subTest(one=one):
                found = warnings(one, two, "Proven")
                self.assertEqual(len(found), 1)
                self.assertRegex(found[0], "R-2 and R-1: each person is the other's parent")
        for one, two in (("parent of", "child of"), ("spouse of", "spouse of"), ("godparent of", "godparent of"),
                         ("ojciec", "syn"), ("отец", "сын"), ("Vater von", "Sohn von")):
            with self.subTest(one=one):
                self.assertEqual(warnings(one, two), [])

    def test_provenance_that_still_says_original_unverified(self):
        """Q627"""
        for text in ("manual-lead; original unverified", "index-located; Original  unverified"):
            with self.subTest(text=text):
                self.first["provenance_level"] = self.second["provenance_level"] = text
                self.one("C-1.*A-1, A-2.*provenance_level.*original unverified")
        self.write("relationship-register.csv", dict(
            relationship_id="R-1", person_a_id="P-1", person_b_id="P-2", relationship_type="parent-of",
            supporting_artifact_ids="A-1;A-2", status="Proven", rationale="See the acts."))
        self.assertEqual(len([w for w in self.check()[1] if "provenance_level" in w]), 2)
        self.write("relationship-register.csv")
        self.second["provenance_level"] = "original seen in the archive"
        self.assertEqual(self.check(), ([], []))
        for text in ("manual-lead; original verified 2026-01-02", "oryginał sprawdzony", "подлинник просмотрен",
                     "Original geprüft"):
            with self.subTest(text=text):
                self.first["provenance_level"] = self.second["provenance_level"] = text
                self.assertEqual(self.check(), ([], []))
        self.first["provenance_level"] = self.second["provenance_level"] = "manual-lead; original unverified"
        self.claim["status"] = "Possible"
        self.assertEqual(self.check(), ([], []))
        # Another missing field gives the general warning without a claim about provenance.
        self.claim["status"] = "Proven"
        for row in (self.first, self.second):
            row.update(provenance_level="")
        self.assertNotIn("original unverified", self.check()[1][0])

    def test_long_transcription(self):
        """Q542"""
        self.first["summary"] = "Акт " * 35_000
        self.assertEqual(self.check(), ([], []))
        self.assertEqual(audit.audit_case(self.case)["counts"]["artifacts"], 2)
        with (self.case / "person-register.csv").open("a", encoding="utf-8") as stream:
            stream.write('P-4,"open quote')
        self.assertRegex(self.check()[0][0], "person-register.csv: read error")

    def test_source_links_without_scheme_www_or_slash(self):
        """Q631"""
        for artifact in (self.first, self.second):
            artifact["archival_reference"] = ""
        self.first["source_url_or_path"] = "http://ex.org/r/1"
        for other in ("https://ex.org/r/1", "https://www.ex.org/r/1/", "HTTPS://EX.org/r/1"):
            with self.subTest(other=other):
                self.second["source_url_or_path"] = other
                self.one("^C-1: A-1, A-2 cite the same source_url_or_path")
        for other in ("https://ex.org/R/1", "https://ex.org/r/1?page=2", "https://ex.org/r/1#p2", "https://m.ex.org/r/1",
                      "https://ex.org/r/11", "ftp://ex.org/r/1", "sources/r/1", "https://ex.org:8080/r/1"):
            with self.subTest(other=other):
                self.second["source_url_or_path"] = other
                self.assertEqual(self.check(), ([], []))
        for one, two in (("https://ex.org", "http://www.ex.org/"), ("http://[bad/1", "https://[bad/1"),
                         ("https://ex.org/метрика/1", "https://ex.org/метрика/2")):
            with self.subTest(one=one):
                self.first["source_url_or_path"], self.second["source_url_or_path"] = one, two
                self.assertEqual(self.check(), ([], []))


class TestReportFile(Case):
    def report(self, text, name="final-report.md"):
        (self.case / name).write_text(text, encoding="utf-8")

    def test_name_the_checked_report(self):
        """Q661"""
        self.check()

        def lines():
            code, out = self.run_text("--strict")
            self.assertEqual(code, 0, out)
            return [line for line in out.splitlines() if line.startswith("Report check")]

        def field():
            return json.loads(self.run_text("--json")[1])["summary"]["report_checked"]

        self.assertEqual(len(lines()), 1)
        self.assertRegex(lines()[0], "no report was checked.*final-report.md")
        self.assertIsNone(field())
        self.report("# Report\n", "Final-Report-v2.md")
        self.assertRegex(lines()[0], "no report was checked.*Final-Report-v2.md")
        self.report("# Report\n")
        self.assertEqual(lines(), ["Report checked: final-report.md"])
        self.assertEqual(field(), "final-report.md")
        (self.case / "final-report.md").write_bytes(b"\xff")
        code, out = self.run_text()
        self.assertEqual(code, 1)
        self.assertRegex(out, "Report check: no report was checked.*final-report.md.*Errors")
        self.assertIsNone(field())

    def test_open_items_that_the_report_leaves_out(self):
        """Q662"""
        self.check()
        self.write("claims-register.csv", self.claim, dict(claim_id="C-2", status="Unresolved"),
                   dict(claim_id="C-3", status="Disproven", rationale="She died first."),
                   dict(claim_id="C-4", status="Possible"), dict(claim_id="C-22", status="Unresolved"))
        self.write("relationship-register.csv", dict(
            relationship_id="R-1", person_a_id="P-1", person_b_id="P-2", relationship_type="parent-of", status="Unresolved"))

        def note():
            code, out = self.run_text("--strict")
            self.assertEqual(code, 0, out)
            found = json.loads(self.run_text("--json")[1])["summary"]
            lines = [line for line in out.splitlines() if "does not name" in line]
            self.assertEqual(bool(lines), bool(found.get("open_items_not_in_report")))
            return "".join(lines)

        self.assertEqual(note(), "")  # No report, no note.
        self.report("# Report\n\nBorn 1880 [C-1: Proven]. See C-22 and [[R-1]].\n")
        self.assertRegex(note(), r"does not name.*: C-2 \(Unresolved\), C-3 \(Disproven\)\. ")
        self.assertNotRegex(note(), r"C-1\b|C-4|C-22|R-1")
        for text in ("C-2, C-3, C-22, R-1", "C-2–C-3; C–22 / _R-1_", "Спор С-2, C-3 (C-22) R-1", "[C-2](#a)|C-3|C-22|r-1"):
            with self.subTest(text=text):
                self.report(text)
                self.assertEqual(note(), "")

    def test_kinship_heading(self):
        """Q660"""
        self.check()

        def errors(heading, kind="parent-of"):
            self.write("relationship-register.csv", dict(
                relationship_id="R-1", person_a_id="P-1", person_b_id="P-2", relationship_type=kind, status="Possible"))
            self.report(f"# Report\n\n### {heading}\n\n**Status:** Possible\n")
            return audit.audit_case(self.case)["errors"]

        self.assertEqual(errors("R-1: P-2 parent-of P-1"), [
            "final-report.md:3: R-1 is 'P-2 parent-of P-1' in report, but 'P-1 parent-of P-2' in register"])
        for heading, kind in (
            ("R-1: P-3 parent-of P-2", "parent-of"), ("R-1: P-1 `spouse-of` P-2", "parent-of"),
            ("R-1: P-1 child of P-2", "parent-of"), ("P-2 parent-of P-1 (R-1)", "parent-of"),
            ("R-1: P-2 parent-of P-1 [R-1: Possible]", "parent-of"), ("R-1: Anna (P-2) parent of Jan (P-1)", "Parent of"),
            ("R-1: P-1 parent-of P-2", "spouse"),
        ):
            with self.subTest(heading=heading):
                self.assertEqual(len(errors(heading, kind)), 1)
        for heading, kind in (
            ("R-1: P-1 parent-of P-2", "parent-of"), ("R-1: P-1 (Anna) **parent_of** P-2 (Jan)", "parent of"),
            ("R-1: P-2 child-of P-1", "parent-of"), ("R-1: P-2 spouse-of P-1", "spouse"),
            ("R-1: P-1 parent-of P-2", "father-of"), ("R-1: P-2 → P-1", "parent-of"),
            ("R-1: P-2 and P-1", "parent-of"), ("R-1: Is P-2 parent-of P-1?", "parent-of"),
            ("R-1: P-2 is not a parent of P-1", "parent-of"),
            ("R-1: P-2 is not the biological parent of P-1", "parent-of"), ("R-1: P-2 was never parent of P-1", "parent-of"), ("R-1: P-2 córka P-1", "parent-of"),
            ("R-1: P-2 дочь P-1", "parent-of"), ("R-1: P-2 Tochter von P-1", "parent-of"),
            ("R-1: P-1 parent-of P-2 and P-3", "parent-of"),
        ):
            with self.subTest(heading=heading):
                self.assertEqual(errors(heading, kind), [])


class TestReportGrades(unittest.TestCase):
    statuses = {"C-0001": "Probable", "C-0002": "Unresolved", "R-0001": "Proven"}
    head = "| Claim ID | Claim | Status |\n|---|---|---|\n"

    def errors(self, text):
        return audit.audit_markdown_report(text, {}, self.statuses)[0]

    def mismatches(self, text, *expected):
        self.assertEqual(self.errors(text), [
            f"final-report.md:{line}: {item} is {grade!r} in report, but {self.statuses[item]!r} in register"
            for line, item, grade in expected])

    def test_long_table_cell_is_fast(self):
        start = time.process_time()
        self.assertEqual(len(self.errors(self.head + "| C-0001 | x | Probable" + "_" * 8000 + "? |")), 1)
        self.assertLess(time.process_time() - start, 1)

    def test_table_error_names_both_grades(self):
        """Q656"""
        self.mismatches(self.head + "| C-0001 | t | Proven |", (3, "C-0001", "Proven"))
        self.mismatches(self.head + "| C-0001 | t | |", (3, "C-0001", "(blank)"))
        self.mismatches(self.head + "| C-0001 | t | **probable** |")
        # A word that is no grade can be private text. Do not repeat it.
        errors = self.errors(self.head + "| C-0001 | t | Private |")
        self.assertEqual(len(errors), 1)
        self.assertRegex(errors[0], "md:3: C-0001.*unrecognized.*'Probable' in register")
        self.assertNotIn("Private", errors[0])

    def test_table_grade_with_a_note(self):
        """Q655"""
        for cell in ("Probable (one record)", "**Probable**, two ages", "Probable; see note", "Probable — jeden zapis",
                     "Probable: одна запись", "Probable, ein Eintrag", "Probable (was Proven)", "Probable<br>one act",
                     "Probable [^1]", "`Probable` until 1880", "Probable - one act"):
            with self.subTest(cell=cell):
                self.mismatches(self.head + f"| C-0001 | t | {cell} |")
        self.mismatches(self.head + "| C-0002 | t | **Unresolved**, two ages |")
        self.mismatches(self.head + "| C-0001 | t | Proven (one record) |", (3, "C-0001", "Proven"))
        for cell in ("Probable?", "Probable (?)", "**Probable**?", "Probably", "Not probable", "Probable or Proven",
                     "Probable / Proven", "Probable → Proven"):
            with self.subTest(cell=cell):
                self.assertEqual(len(self.errors(self.head + f"| C-0001 | t | {cell} |")), 1)

    def test_table_id_as_a_link_or_list(self):
        """Q657"""
        for cell in ("[C-0001](#c1)", "[[C-0001]]", "**[C-0001](claims.md#C-0002)**", "[[claims#C-0001\\|C-0001]]",
                     "[[C-0001\\|Birth]]", "[`C-0001`](#c1)", "C-0001 (birth)"):
            for head in (self.head, "| Claim | Text | Status |\n|---|---|---|\n"):
                with self.subTest(cell=cell, head=head):
                    self.mismatches(f"{head}| {cell} | t | Proven |", (3, "C-0001", "Proven"))
                    self.mismatches(f"{head}| {cell} | t | Probable |")
        for cell in ("C-0001, C-0002", "[[C-0001]]; [[C-0002]]", "C-0001<br>C-0002", "C-0001 / C-0002", "**C-0001**, **C-0002**"):
            with self.subTest(cell=cell):
                self.mismatches(self.head + f"| {cell} | t | Proven |", (3, "C-0001", "Proven"), (3, "C-0002", "Proven"))
        for grade in ("Proven (was Probable, not Unresolved)", "Proven, was Probable and Unresolved"):
            with self.subTest(grade=grade):
                self.mismatches(self.head + f"| C-0001, C-0002 | t | {grade} |", (3, "C-0001", "Proven"), (3, "C-0002", "Proven"))
        for row in ("| C-0001, C-0002 | t | Probable, Unresolved |", "| C-0001, C-0002 | t | Probable (one act) / Unresolved |",
                    "| C-0001<br>C-0002 | t | Probable<br>Unresolved |", "| C-0001, C-0002 | t | Probable<br />Unresolved |",
                    "| C-0001, C-0002 | t | C-0001 Probable; C-0002 Unresolved |", "| C-0001 vs C-0002 | ages | Proven |",
                    "| [birth](#C-0001) | t | Proven |", "| C-0001 and later acts | t | Proven |",
                    "| P-0001, A-0001 | t | Proven |"):
            with self.subTest(row=row):
                self.assertEqual(self.errors(self.head + row), [])
        # The grade belongs to the relationship in the next cell.
        self.assertEqual(self.errors("| Claims | Link | Status |\n|---|---|---|\n| C-0001, C-0002 | R-0001 | Proven |"), [])

    def test_tag_that_names_two_claims(self):
        """Q658"""
        for tag in ("[C-0001, C-0002: Proven]", "[C-0001; C-0002: **Proven**]", "[C-0001,C-0002 : Proven]"):
            with self.subTest(tag=tag):
                self.mismatches(f"# R\n\nBorn 1880 {tag}.", (3, "C-0001", "Proven"), (3, "C-0002", "Proven"))
        self.mismatches("[C-0001, C-0002: Probable]", (1, "C-0002", "Probable"))
        self.mismatches("[A-0001, C-0001: Proven]", (1, "C-0001", "Proven"))
        for text in ("[C-0001, C-0001: Probable]", "[C-0001, C-0002: see both acts]", "[C-0001, C-0002: births]",
                     "[C-0001, C-0002: dwa akty]", "[C-0001; C-0002: два акта](#acts)", "[Lee, 1880: Proven]"):
            with self.subTest(text=text):
                self.assertEqual(self.errors(text), [])

    def test_bracketed_grade_forms(self):
        """Q659"""
        for tag in ("(C-0001: Proven)", "[C-0001, Proven]", "[C-0001 — Proven]", "(C-0001, Proven)", "(C-0001 - proven)",
                    "[C-0001—**Proven**]", "[C-0001; Proven]"):
            with self.subTest(tag=tag):
                self.mismatches(f"Born 1880 {tag}.", (1, "C-0001", "proven" if "proven" in tag else "Proven"))
                self.assertEqual(self.errors(f"Born 1880 {tag.replace('roven', 'robable')}."), [])
        self.mismatches("(C-0001, C-0002: Proven)", (1, "C-0001", "Proven"), (1, "C-0002", "Proven"))
        self.mismatches("[C-0001: Proven]", (1, "C-0001", "Proven"))
        for text in ("(C-0001, proven by two acts)", "(see C-0001, Proven earlier)", "C-0001, Proven wrong.", "(C-0001: births)",
                     "(C-0001, corroborated)", "(C-0001 — udowodnione)", "(C-0001, доказано)", "(C-0001: bewiesen)",
                     "(C-0001 → Proven)", "(C-0001, C-0002)", "(C-0009: Proven)", "The claim C-0001 (one act) is not Proven."):
            with self.subTest(text=text):
                self.assertEqual(self.errors(text), [])

    def test_odd_id_spelling_in_new_tag_forms(self):
        """Q658, Q659: warn once about a lookalike ID, as the plain tag does."""
        warnings = []
        errors, _ = audit.audit_markdown_report("(С-0001: Proven) [C–0002, C-0001: Probable]", {}, self.statuses, warnings)
        self.assertEqual(len(errors), 2)
        self.assertEqual(len(warnings), 2)
        warnings = []
        audit.audit_markdown_report("(c-0001, two acts) [c-0001, C-0002: two acts]", {}, self.statuses, warnings)
        self.assertEqual(warnings, [])


if __name__ == "__main__":
    unittest.main()
