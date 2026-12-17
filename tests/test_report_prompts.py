"""Check the real Markdown template and fictional reports."""
import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import evidence_audit

ROOT = Path(__file__).resolve().parents[1]


class TestReportPrompts(unittest.TestCase):
    def test_find_each_prompt_in_the_distributed_template(self):
        template = (ROOT / "assets/final-report.template.md").read_text(encoding="utf-8")
        errors, _ = evidence_audit.audit_markdown_report(template, {}, {})
        self.assertTrue(any("remove the template instructions" in e for e in errors))
        visible = re.sub(r"<!--.*?-->", lambda m: "\n" * m[0].count("\n"), template, flags=re.S)
        expected = [
            f"final-report.md:{n}: unfilled template prompt {prompt}"
            for n, line in enumerate(visible.splitlines(), 1)
            for prompt in re.findall(r"\[[^\]]+\]", line)
        ]
        self.assertGreater(len(expected), 10)
        self.assertCountEqual([e for e in errors if "unfilled" in e], expected)

    def test_preserve_archival_marks_labels_and_links(self):
        text = (
            "The column reads [Status] [sic].\n"
            "> [illegible] [tentative: May] [неразборчиво]\n"
            "[C-0001: Possible] [Status](#summary) [Explain any doubts.](#notes)\n"
            "**Status:** `Unresolved`"
        )
        errors, markers = evidence_audit.audit_markdown_report(
            text, {"C-": {"C-0001"}}, {"C-0001": "Possible"}
        )
        self.assertEqual(errors, [])
        self.assertEqual(markers, {"illegible": 1, "tentative": 1, "неразборчиво": 1})

    def test_strict_audit_identifies_line_and_accepts_repair(self):
        with tempfile.TemporaryDirectory() as case, redirect_stdout(io.StringIO()):
            args = ["--case-dir", case]
            self.assertEqual(evidence_audit.main([*args, "--init"]), 0)
            report = Path(case) / "final-report.md"
            for value, code in (("[Status]", 1), ("Possible", 0)):
                report.write_text(f"# Report\n\n**A birth in May.** {value}\n", encoding="utf-8")
                with redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(evidence_audit.main([*args, "--strict", "--json"]), code)
                self.assertEqual(json.loads(output.getvalue())["errors"], [
                    "final-report.md:3: unfilled template prompt [Status]"
                ] if code else [])
