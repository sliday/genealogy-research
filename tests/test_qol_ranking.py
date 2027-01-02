"""Reproduce the scores and preserve the original review links."""
import csv
import re
import unittest

from maintenance.rank_qol import BACKLOG, FACTORS, RATINGS, TESTED, chances, combine, rerank, shortlist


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
        for number, total, count in ((2, 180, 36), (3, 244, 49), (4, 295, 59), (5, 336, 68), (6, 365, 73), (7, 387, 78), (8, 409, 82), (9, 427, 86), (10, 294, 59), (11, 335, 67), (12, 368, 74), (13, 394, 79), (14, 415, 83), (15, 432, 87), (16, 445, 89), (17, 398, 80)):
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
        self.assertEqual(len([r for r in rows if r["round_9_score"]]), 900)
        self.assertEqual(len([r for r in rows if r["round_10_score"]]), 1000)
        self.assertEqual(len([r for r in rows if r["round_11_score"]]), 1100)
        self.assertEqual(len([r for r in rows if r["round_12_score"]]), 1200)
        self.assertEqual(len([r for r in rows if r["round_13_score"]]), 1300)
        self.assertEqual(len([r for r in rows if r["round_14_score"]]), 1400)
        self.assertEqual(len([r for r in rows if r["round_15_score"]]), 1500)
        self.assertEqual(len([r for r in rows if r["round_16_score"]]), 1600)
        self.assertEqual(shortlist([]), [])

    def test_reviews_account_for_each_selected_idea_once(self):
        with BACKLOG.open(encoding="utf-8", newline="") as src:
            rows = list(csv.DictReader(src))
        ids = {row["id"] for row in rows}
        self.assertEqual({f"Q{i:03}" for i in range(1, 2253)}, ids)
        for number in ("3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "20", "21", "22", "23"):
            review = BACKLOG.with_name(f"qol-round-{number}.md").read_text(encoding="utf-8")
            changes = review.split("## Changes and checks", 1)[1].split("\n## ", 1)[0]
            self.assertCountEqual(
                re.findall(r"\bQ\d{3,4}\b", changes),
                [row["id"] for row in rows if row["completed_round"] == number],
            )
            if int(number) > 11:
                self.assertTrue(any(row[f"round_{number}_rank"] for row in rows if row["completed_round"] == number), number)

    def test_sort_before_rounding_and_preserve_decisions(self):
        idea = dict(id="Q001", reach="10", impact="1", confidence_pct="80",
                    effort_hours="2", status="implemented")
        rows = [dict(idea, id="Q002"), dict(idea, id="Q003", effort_hours="1.999", status="deferred"), idea]
        ranked = rerank(rows)
        self.assertEqual([row["id"] for row in ranked], ["Q003", "Q001", "Q002"])
        self.assertEqual([row["score"] for row in ranked], ["4.00"] * 3)
        self.assertEqual(ranked[0]["status"], "deferred")
        tie = dict(idea, id="Q009", reach="5", impact="2")
        self.assertEqual([row["id"] for row in rerank([idea, tie])], ["Q009", "Q001"])
        for change in ({"id": "Q001"}, {"effort_hours": "0"}, {"confidence_pct": "101"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                rerank([idea, dict(rows[1], **change)])

    def test_open_estimates_come_from_independent_ratings(self):
        with BACKLOG.open(encoding="utf-8", newline="") as src:
            rows = {row["id"]: row for row in csv.DictReader(src)}
        with RATINGS.open(encoding="utf-8", newline="") as src:
            ratings = list(csv.DictReader(src))
        combined = combine(ratings)
        for key, row in rows.items():
            if row["status"] == "deferred":
                self.assertGreaterEqual(sum(r["id"] == key for r in ratings), 2, key)
                expected = dict(combined[key])
                expected["confidence_pct"] = TESTED.get(row["evidence"], expected["confidence_pct"])
                self.assertEqual({field: row[field] for field in FACTORS}, expected, key)
                self.assertIn(row["evidence"], {"rated", *TESTED}, key)

    def test_combine_and_chances(self):
        rating = dict(id="Q001", rater="a", reach="2", impact="1", confidence_pct="50", effort_hours="1")
        pair = [rating, dict(rating, rater="b", reach="8", confidence_pct="100")]
        self.assertEqual(combine(pair)["Q001"], dict(reach="4", impact="1", confidence_pct="70.71", effort_hours="1"))
        for bad in (dict(rating), dict(rating, rater="b", effort_hours="0"), dict(rating, rater="b", reach="nan")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                combine([rating, bad])
        ratings = [dict(rating, id=f"Q{i:03}", rater=rater, reach=str(reach * factor))
                   for i, reach in enumerate((90, 10, 9, 1, 1), 1) for rater, factor in (("a", 1), ("b", 1.1))]
        rows = rerank([dict(values, id=key, status="deferred") for key, values in combine(ratings).items()])
        likely = chances(rows, ratings)
        self.assertEqual(likely, chances(rows, ratings))
        self.assertEqual((likely["Q001"], likely["Q005"]), (1, 0))
        close = chances([dict(row, status="implemented") if row["id"] == "Q001" else row for row in rows], ratings)
        self.assertNotIn("Q001", close)
        self.assertTrue(0 < close["Q003"] < 0.5 < close["Q002"] < 1)
        self.assertEqual(chances(rows, ratings[::2]), {})

    def test_chances_follow_the_ranking_rules(self):
        base = dict(status="deferred", evidence="rated", effort_hours="1")
        same = [dict(base, id="Q001", reach="4", impact="1", confidence_pct="80"),
                dict(base, id="Q002", reach="2", impact="2", confidence_pct="80")]
        ratings = [dict(row, rater=rater) for row in same for rater in ("a", "b")]
        self.assertEqual(chances(rerank(same), ratings), {"Q002": 1, "Q001": 0})
        ratings[1]["confidence_pct"] = "40"
        unsure = chances(rerank(same), ratings)
        self.assertTrue(0 < unsure["Q001"] < 1)
        tested = [dict(row, evidence="reproduced", confidence_pct="100") for row in same]
        self.assertEqual(chances(rerank(tested), ratings), {"Q002": 1, "Q001": 0})
