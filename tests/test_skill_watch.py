import csv
import io
import json
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from maintenance import skill_watch as watch


def page(body):
    return f'<span>SKILL.md</span><div class="prose test">{body}</div>'


def search(*names):
    rows = []
    for name in names:
        source = "example.org" if name == "domain" else "org/repo"
        rows.append({"id": f"{source}/{name}", "name": name, "source": source, "skillId": name, "installs": 4})
    return {"query": "genealogy", "count": len(rows), "skills": rows}


class SkillWatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "output"
        self.snapshot = self.out / "snapshot.json"
        self.report = self.out / "changes.md"
        (self.root / "pages").mkdir()

    def run_watch(self, data, *bodies, baseline=None, expect=0):
        (self.root / "search.json").write_text(json.dumps(data), encoding="utf-8")
        for index, body in enumerate(bodies, 1):
            (self.root / f"pages/{index:02}.html").write_text(page(body), encoding="utf-8")
        args = ["--fixture-dir", str(self.root), "--output", str(self.out)]
        if baseline:
            args.extend(["--baseline", str(baseline)])
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(watch.main(args), expect, errors.getvalue())

    def test_full_unicode_body_across_script_chunks(self):
        def expanded(rest):
            stream = f'3a:T{len(rest.encode()):x},' + rest
            stream += json.dumps({"previewHtml": "<p>Paris &amp;</p>", "restHtml": "$3a"}, separators=(",", ":"))
            chunks = (stream[:11], stream[11:])
            return page("Paris") + "Show more" + "".join(
                f"<script>self.__next_f.push([1,{json.dumps(chunk)}])</script>" for chunk in chunks
            )

        full = watch.body_text(expanded("<p>Łódź</p>"))
        self.assertEqual(full, "Paris & Łódź")
        self.assertEqual(full, watch.body_text("7 installs" + page("Paris &amp;    Łódź") + "related"))
        self.assertNotEqual(full, watch.body_text(expanded("<p>Kraków</p>")))
        with self.assertRaises(ValueError):
            watch.body_text(page("Paris") + "Show more")

    def test_comparison_preserves_history_and_never_saves_body(self):
        self.run_watch(search("first", "second", "third", "fourth"), "A", "B", "DNA", "D")
        baseline = self.root / "baseline.json"
        self.snapshot.rename(baseline)
        previous = json.loads(baseline.read_text())["skills"]
        rows = search("first", "second", "third", "domain")
        rows["skills"][0]["installs"] = 9
        self.run_watch(rows, "A", "confidential archive evidence", "", "GEDCOM", baseline=baseline)
        state = json.loads(self.snapshot.read_text())
        self.assertEqual(state["count"], 4)
        self.assertEqual([row["status"] for row in state["skills"]], ["ok", "ok", "unreachable", "ok", "missing"])
        self.assertEqual(state["skills"][2]["sha256"], previous[2]["sha256"])
        self.assertEqual(state["skills"][2]["topics"], ["dna"])
        self.assertEqual(state["skills"][3]["url"], "https://www.skills.sh/site/example.org/domain")
        self.assertEqual(state["skills"][4]["sha256"], previous[3]["sha256"])
        report = self.report.read_text()
        for label in ("Added", "Content changed", "Unreachable", "Missing from results", "Metadata only"):
            self.assertIn(f"## {label} (1)", report)
        self.assertNotIn("confidential", report + self.snapshot.read_text())

        self.run_watch(rows, "A", "confidential archive evidence", "change", "GEDCOM", baseline=baseline)
        report = self.report.read_text()
        self.assertIn("## Available again (1)", report)
        self.assertIn("## Added (0)", report)
        self.assertIn("## Metadata only (0)", report)
        self.assertIn("## Content changed (1)", report)

    def test_bad_inventory_or_repeated_failure_keeps_snapshot_and_report(self):
        self.run_watch(search("a", "b", "c"), "A", "B", "C")
        prior = (self.snapshot.read_bytes(), self.report.read_bytes())
        for data in ({}, search(), search("a", "a"), {**search("a"), "count": 2}, search("a", "b", "c")):
            with self.subTest(data=data):
                self.run_watch(data, "", "", "", expect=1)
                self.assertEqual(prior, (self.snapshot.read_bytes(), self.report.read_bytes()))
        with self.assertRaises(ValueError):
            watch.inventory(search("only"), previous_count=78)

    def test_rate_limit_stops_without_retry(self):
        data = search("a", "b")
        self.run_watch(data, "A", "B")
        prior = self.snapshot.read_bytes()
        error = HTTPError(watch.SEARCH, 429, "Too many requests", {}, None)
        with patch.object(watch, "read_page", side_effect=[json.dumps(data), error]) as fetch:
            with redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(watch.main(["--output", str(self.out), "--fixture-dir", str(self.root)]), 1)
            self.assertEqual(fetch.call_count, 2)
            self.assertIn("429", errors.getvalue())
        self.assertEqual(self.snapshot.read_bytes(), prior)

    def test_listing_links_stay_on_skills_sh(self):
        for key in ("//other.example", "a/../b", "a/b?c", "a/b#c", "https://example.org/a", "a/b](url)"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                watch.listing_url(key)
        self.assertIsNone(watch.NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.org/"))

    def test_weekly_review_keeps_unassessed_changes_open(self):
        self.run_watch(search("first", "second"), "old", "archive")
        self.snapshot.rename(self.root / "skills-snapshot.json")
        (self.root / "skills-rice.csv").write_text(
            "id,rank,position,decision,score,observation,opportunity\n"
            "org/repo/first,1,1,implemented,5,Text,Test proof\n"
            "org/repo/second,2,2,defer,1,Detail,Test access\n")
        (self.root / "search.json").write_text(json.dumps(search("first", "second", "third")))
        (self.root / "pages/01.html").write_text(page("new genealogy DNA"))
        (self.root / "pages/03.html").write_text(page("archive"))
        for _ in range(2):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(watch.main(["--fixture-dir", str(self.root), "--review-dir", str(self.root),
                                             "--output", str(self.out)]), 0)
            report = (self.out / "review.md").read_text()
            self.assertIn("New or changed instructions (2)", report)
            self.assertIn("changed, +dna", report)
            self.assertIn("eval 14", report)
            self.assertIn("Compare with `org/repo/second`", report)
            self.assertIn("Test access", report)
            self.assertNotIn("new genealogy DNA", report)
        self.assertIn("Content changed (0)", self.report.read_text())
        self.assertTrue(list((self.out / "history").glob("*.md")))
        self.assertTrue(list((self.out / "history").glob("*.json")))

    def test_reviewed_ranking_and_thirteen_week_rotation(self):
        folder = Path(__file__).resolve().parents[1] / "reports"
        baseline = json.loads((folder / "skills-snapshot.json").read_text(encoding="utf-8"))
        with (folder / "skills-rice.csv").open(newline="", encoding="utf-8") as file:
            ranking = list(csv.DictReader(file))
        with (folder / "qol-rice.csv").open(newline="", encoding="utf-8") as file:
            ideas = {row["id"]: row for row in csv.DictReader(file)}
        items = baseline["skills"]
        self.assertEqual(len(items), len(ranking))
        self.assertEqual(sorted(int(r["position"]) for r in ranking), list(range(1, len(items) + 1)))
        self.assertEqual(sorted(int(r["first_rank"]) for r in ranking if r["first_rank"]), list(range(1, 79)))
        seen, order = set(), []
        for rank, row in enumerate(ranking, 1):
            position = int(row["position"])
            item = items[int(row["directory_position"]) - 1]
            self.assertEqual((row["id"], row["url"]), (item["id"], item["url"]))
            self.assertEqual(int(row["rank"]), rank)
            original = bool(row["first_rank"]) and int(row["first_rank"]) <= (78 + 4) // 5
            if row["idea_id"]:
                idea = ideas[row["idea_id"]]
                self.assertEqual(row["position"], idea["previous_position"])
                self.assertEqual(row["decision"], "implemented" if idea["completed_round"] else "defer")
                if not row["first_rank"]:
                    self.assertEqual(row["score"], idea["score"])
            else:
                self.assertTrue(row["first_rank"])
                self.assertEqual(row["decision"] == "implemented", original)
            score = Fraction(0)
            if int(row["reach"]):
                score = Fraction(row["impact"]) * int(row["reach"]) * int(row["confidence_pct"]) / (100 * Fraction(row["effort_hours"]))
                self.assertNotIn(item["sha256"], seen)
                seen.add(item["sha256"])
            self.assertEqual(row["score"], f"{float(score):.2f}")
            order.append((-score, position))
        self.assertEqual(order, sorted(order))
        start = datetime.fromisoformat(baseline["checked_at"])
        rotation = Counter()
        for offset in range(13):
            current = dict(baseline, checked_at=(start + timedelta(weeks=offset)).isoformat())
            output = watch.review(current, baseline, ranking)
            group = output.split("## This week’s rotation")[1].split("## All tracked listings")[0]
            rotation.update(row["id"] for row in ranking if f"[`{row['id']}`]" in group)
        self.assertEqual(rotation, Counter(row["id"] for row in ranking))
        with self.assertRaises(ValueError):
            watch.review(baseline, baseline, ranking[1:])
