"""Reproduce the scores and preserve the original review links."""
import csv
import re
import unittest

from maintenance.rank_qol import BACKLOG, rerank, shortlist


class TestRanking(unittest.TestCase):
    def test_published_ranking_and_origin(self):
        with BACKLOG.open(encoding="utf-8", newline="") as src:
            rows = list(csv.DictReader(src))
        self.assertEqual(rerank(list(reversed(rows))), rows)
        self.assertTrue(all(row["acceptance"] and row["improvement"] for row in rows))
        self.assertEqual(len({row["improvement"] for row in rows}), len(rows))

    def test_round_history_and_shortlist(self):
        with BACKLOG.open(encoding="utf-8", newline="") as src:
            rows = list(csv.DictReader(src))
        first = [row for row in rows if row["first_rank"]]
        self.assertEqual(sorted(int(row["first_rank"]) for row in first), list(range(1, 101)))
        self.assertTrue(all(row["first_score"] for row in first))
        self.assertEqual(sum(row["completed_round"] == "1" for row in first), 20)
        for number, total, count in ((2, 180, 36), (3, 244, 49), (4, 295, 59), (5, 336, 68), (6, 365, 73), (7, 387, 78), (8, 409, 82), (9, 427, 86)):
            field = f"round_{number}_rank"
            eligible = sorted((r for r in rows if r[field]), key=lambda r: int(r[field]))
            self.assertEqual([int(r[field]) for r in eligible], list(range(1, total + 1)))
            scores = [float(r.get(f"round_{number}_score", r["score"])) for r in eligible]
            self.assertEqual(scores, sorted(scores, reverse=True))
            self.assertTrue(all(not r["completed_round"] or int(r["completed_round"]) >= number for r in eligible))
            selected = [r for r in eligible if r["completed_round"] == str(number)]
            self.assertEqual(selected, eligible[:count])
            before = [dict(r, status="deferred") for r in eligible]
            self.assertEqual([r["id"] for r in shortlist(before)], [r["id"] for r in selected])
            if f"round_{number}_score" not in rows[0]:
                self.assertEqual([r["id"] for r in shortlist(rerank(before))], [r["id"] for r in selected])
        self.assertEqual(len([r for r in rows if r["round_2_score"]]), 200)
        self.assertEqual(len([r for r in rows if r["round_3_score"]]), 300)
        self.assertEqual(len([r for r in rows if r["round_4_score"]]), 400)
        self.assertEqual(len([r for r in rows if r["round_5_score"]]), 500)
        self.assertEqual(len([r for r in rows if r["round_6_score"]]), 600)
        self.assertEqual(len([r for r in rows if r["round_7_score"]]), 700)
        self.assertEqual(len([r for r in rows if r["round_8_score"]]), 800)
        self.assertEqual(shortlist([]), [])

    def test_reviews_account_for_each_selected_idea_once(self):
        with BACKLOG.open(encoding="utf-8", newline="") as src:
            rows = list(csv.DictReader(src))
        ids = {row["id"] for row in rows}
        self.assertEqual({f"Q{i:03}" for i in range(1, 901)}, ids)
        for number in ("3", "4", "5", "6", "7", "8", "9"):
            review = BACKLOG.with_name(f"qol-round-{number}.md").read_text(encoding="utf-8")
            changes = review.split("## Changes and checks", 1)[1].split("\n## ", 1)[0]
            self.assertCountEqual(
                re.findall(r"\bQ\d{3}\b", changes),
                [row["id"] for row in rows if row["completed_round"] == number],
            )

    def test_sort_before_rounding_and_preserve_decisions(self):
        idea = dict(id="Q001", reach="10", impact="1", confidence_pct="80",
                    effort_hours="2", status="implemented")
        rows = [dict(idea, id="Q002"), dict(idea, id="Q003", effort_hours="1.999", status="deferred"), idea]
        ranked = rerank(rows)
        self.assertEqual([row["id"] for row in ranked], ["Q003", "Q001", "Q002"])
        self.assertEqual([row["score"] for row in ranked], ["4.00"] * 3)
        self.assertEqual(ranked[0]["status"], "deferred")
        for change in ({"id": "Q001"}, {"effort_hours": "0"}, {"confidence_pct": "101"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                rerank([idea, dict(rows[1], **change)])
