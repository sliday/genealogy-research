"""Check the eval comparison without a model."""
import io
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))
import compare as ev  # noqa: E402

EVALS = Path(ev.__file__).resolve().parent


def score(share, errors=()):
    return {"share": share, "misses": [], "errors": list(errors)}


class TestScenarios(unittest.TestCase):
    def test_reads_every_eval_file(self):
        found = ev.load_scenarios(EVALS, [])
        files = {f.stem for f in EVALS.glob("[0-9][0-9]-*.md")}
        self.assertEqual({s.key.split("/")[0] for s in found}, files)
        self.assertEqual(len({s.key for s in found}), len(found))
        for s in found:
            with self.subTest(key=s.key):
                self.assertTrue(s.must)
                self.assertNotRegex(s.prompt, r"\*\*(Prompt|Pass|Fail)\*\*")

    def test_labels_bullets_and_plain_criteria(self):
        one, two = ev.parse_scenarios("x", """# T

Intro.

## First case

**Prompt**

> Line one
>
> line two

**Pass**
- Keeps it
  open.
- Cites it.

**Fail** if the answer merges them.

## Second

> Ask?

Keep it open. Reject an average.
""")
        self.assertEqual((one.key, one.prompt), ("x/first-case", "Line one\n\nline two"))
        self.assertEqual(one.must, ("Keeps it open.", "Cites it."))
        self.assertEqual(one.must_not, ("if the answer merges them.",))
        self.assertEqual(two.must, ("Keep it open.", "Reject an average."))
        case, = ev.parse_scenarios("z", "# T\n\n**Prompt** (attach `fixtures/a.ged`)\n\n> Fix it.\n\n**Pass**\n- Waits.\n")
        self.assertEqual(case.situation, "Attached file: ./fixtures/a.ged")
        case, = ev.parse_scenarios("z", "# T\n\n## Part\n\nThe site is blocked.\n\n> Read it.\n\nWait.\n")
        self.assertEqual((case.situation, case.must), ("The site is blocked.", ("Wait.",)))
        with self.assertRaises(ValueError):
            ev.parse_scenarios("y", "# No prompt here")


class TestCompare(unittest.TestCase):
    def test_small_change_is_noise_and_new_error_is_worse(self):
        self.assertEqual(ev.compare([score(0.8)], [score(0.85)]), "same")
        self.assertEqual(ev.compare([score(0.5)], [score(0.8)]), "better")
        self.assertEqual(ev.compare([score(0.8)], [score(0.5)]), "worse")
        self.assertEqual(ev.compare([score(0.8)] * 3, [score(0.9, ["merged"])] * 2 + [score(1)]), "worse")
        self.assertEqual(ev.compare([score(0.8)] * 3, [score(0.8, ["merged"])] + [score(0.8)] * 2), "same")

    def test_lost_error_cannot_hide_a_lower_score(self):
        self.assertEqual(ev.compare([score(0.9, ["merged"])] * 3, [score(0.5)] * 3), "worse")
        self.assertEqual(ev.compare([score(0.8, ["merged"])] * 3, [score(0.8)] * 3), "better")

    def test_a_drop_of_exactly_the_margin_counts(self):
        self.assertEqual(ev.compare([score(0.9)] * 5, [score(0.8)] * 5), "worse")
        self.assertEqual(ev.compare([score(0.8)] * 5, [score(0.9)] * 5), "better")

    def test_one_worse_scenario_blocks(self):
        rows = [{"result": r} for r in ("better", "same", "worse")]
        self.assertEqual(ev.verdict(rows)[1], 1)
        self.assertEqual(ev.verdict(rows[:2])[1], 0)
        self.assertEqual(ev.verdict(rows[1:2])[1], 3)


class TestRun(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.prompts = []
        self.scenario = ev.Scenario("s", "Who is Jan?", ("Keeps it open.",), ("Merges them.",))

    def ask(self, prompt, cwd, model, schema=None, read=False):
        self.prompts.append((prompt, sorted(p.name for p in cwd.iterdir()), bool(schema)))
        if schema:
            good = "GOOD" in prompt
            return {"structured_output": {"checks": [{"number": 1, "happened": good, "reason": ""},
                                                     {"number": 2, "happened": False, "reason": ""}]}}
        return {"result": "GOOD" if (cwd / "skill/SKILL.md").exists() else "BAD", "total_cost_usd": 0.5}

    def run_it(self, ask=None, **changes):
        args = Namespace(**{"old": "none", "new": "worktree", "repeats": 2, "more": 0, "always": [], "jobs": 2, "model": "a", "judge": "b", **changes})
        runner = ev.Runner(self.out, args.model, args.judge, ask or self.ask)
        return args, runner, ev.run(args, [self.scenario], runner)

    def test_difference_is_confirmed_and_judge_stays_blind(self):
        args, runner, results = self.run_it()
        self.assertEqual((results[0]["result"], results[0]["confirmed"]), ("better", True))
        self.assertEqual(len(results[0]["final"]["new"]), 2)
        for prompt, files, judging in self.prompts:
            if judging:
                self.assertEqual(files, [])
                self.assertNotRegex(prompt, r"worktree|old version|new version")
            else:
                self.assertNotIn("Keeps it open", prompt)
                self.assertNotIn("Merges them", prompt)
        ev.write_report(self.out / "report.md", args, results, runner)
        self.assertIn("BETTER", (self.out / "report.md").read_text())

    def scripted(self, old, new):
        """Answer attempts in order: G meets every check, B misses one."""
        left = {"old": iter(old), "new": iter(new)}

        def ask(prompt, cwd, model, schema=None, read=False):
            if schema:
                return self.ask(prompt, cwd, model, schema)
            return {"result": "GOOD" if next(left[cwd.name]) == "G" else "BAD", "total_cost_usd": 0}
        return ask

    def test_a_changed_result_gets_more_answers_and_all_count(self):
        for old, new, first, final in (("GGG" + "BBBB", "BBB" + "GGGG", "worse", "better"),
                                       ("BBB" + "GGGG", "GGG" + "BBBB", "better", "worse")):
            self.out = self.out / first
            alone = self.run_it(self.scripted(old, new), jobs=1)[2][0]
            self.assertEqual((alone["result"], len(alone["final"]["new"])), (first, 2))
            self.out = self.out / "more"
            args, runner, results = self.run_it(self.scripted(old, new), jobs=1, more=4)
            self.assertEqual((results[0]["result"], len(results[0]["final"]["old"])), (final, 6))
            ev.write_report(self.out / "report.md", args, results, runner)
            self.assertRegex((self.out / "report.md").read_text(), rf"\| 6 \| {final} \|")

    def test_an_equal_result_gets_no_more_answers(self):
        _, _, results = self.run_it(self.scripted("GGB" + "G" * 4, "BGB" + "G" * 4), jobs=1, more=4)
        self.assertEqual((results[0]["result"], len(results[0]["final"]["new"])), ("same", 2))

    def test_always_ignores_a_lucky_first_answer(self):
        script = self.scripted("G" + "BBBB", "G" + "GGGG")
        self.assertEqual(self.run_it(script, jobs=1, more=2)[2][0]["result"], "same")
        self.out = self.out / "always"
        script = self.scripted("G" + "BBBB", "G" + "GGGG")
        _, _, results = self.run_it(script, jobs=1, more=2, always=["s"])
        self.assertEqual((results[0]["result"], len(results[0]["final"]["new"])), ("better", 4))

    def test_second_run_uses_the_cache(self):
        self.run_it()
        count = len(self.prompts)
        _, runner, _ = self.run_it()
        self.assertEqual((len(self.prompts), runner.calls), (count, 0))

    def test_changed_attachment_gets_a_new_answer(self):
        folder = self.out / "arm"
        (folder / "fixtures").mkdir(parents=True)
        case = ev.Scenario("s", "Fix it", ("Waits.",), (), "Attached file: ./fixtures/a.ged")
        runner = ev.Runner(self.out, "a", "b", self.ask)
        for text in ("one", "one", "two"):
            (folder / "fixtures/a.ged").write_text(text)
            runner.answer(case, folder, "none", "screen")
        self.assertEqual(runner.calls, 2)

    def test_same_version_gets_separate_answers(self):
        _, _, results = self.run_it(old="worktree")
        self.assertEqual(results[0]["result"], "same")
        self.assertEqual(sum(not judging for *_, judging in self.prompts), 2)

    def test_failure_stops_the_run_and_later_calls(self):
        calls = []

        def refuse(*args, **kwargs):
            calls.append(1)
            raise ev.Stopped("usage limit")

        with self.assertRaises(ev.Stopped):
            self.run_it(refuse, jobs=1)
        self.assertEqual(len(calls), 1)

    def test_malformed_grade_gets_a_limited_retry(self):
        def skip_first(prompt, cwd, model, schema=None, read=False):
            if schema and len(self.prompts) < 2:
                self.prompts.append(1)
                return {"structured_output": {"checks": []}}
            return TestRun.ask(self, prompt, cwd, model, schema, read) if not schema else {
                "structured_output": {"checks": [{"number": n, "happened": n == 1, "reason": ""} for n in (1, 2)]}}

        self.assertEqual(self.run_it(skip_first, jobs=1)[2][0]["result"], "same")
        with self.assertRaises(ev.Stopped):
            self.out = self.out / "other"
            self.run_it(lambda *a, schema=None, **k: {"structured_output": {}} if schema else {"result": "x"})

    def test_skill_copy_leaves_out_the_criteria(self):
        ev.export_skill("worktree", self.out / "skill")
        self.assertEqual({p.name for p in (self.out / "skill").iterdir()}, set(ev.PARTS))

    def test_output_must_be_outside_the_checkout(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            ev.main(["--old", "none", "--out", str(EVALS / "out")])
        with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
            ev.main(["--old", "none", "--out", str(self.out), "--only", "02", "--always", "03"])
        self.assertIn("--always 03 matches no chosen scenario", err.getvalue())
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(ev.main(["--list", "--only", "02"]), 0)
        self.assertIn("02-same-name-identity", out.getvalue())


if __name__ == "__main__":
    unittest.main()
