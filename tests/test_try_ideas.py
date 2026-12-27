"""Check the rule that decides whether an idea about a guide is still needed."""
import csv
import json
import unittest

from maintenance.rank_qol import BACKLOG
from maintenance.try_ideas import CASES, try_case

CASE = {"id": "Q001", "prompt": "Where was Jan born?", "must": ["Names the parish."], "must_not": ["Invents a date."]}


class TestTryIdeas(unittest.TestCase):
    def test_two_equal_answers_decide(self):
        for answers, result, good in (([1, 1], "passes", 2), ([0, 0], "reproduced", 0),
                                      ([1, 0, 1], "passes", 2), ([1, 0, 0], "reproduced", 1)):
            with self.subTest(answers=answers):
                left = list(answers)

                def score(scenario, attempt):
                    self.assertEqual(scenario.must, ("Names the parish.",))
                    return {"misses": [], "errors": []} if left.pop(0) else {"misses": ["Names the parish."], "errors": []}

                row = try_case(CASE, score)
                self.assertEqual((row["result"], row["good"], row["answers"], left), (result, good, len(answers), []))
                self.assertEqual(row["missed"], [] if all(answers) else ["Names the parish."])

    def test_an_error_alone_fails_an_answer(self):
        self.assertEqual(try_case(CASE, lambda *_: {"misses": [], "errors": ["Invents a date."]})["result"], "reproduced")

    def test_saved_results_match_the_backlog(self):
        with BACKLOG.open(encoding="utf-8", newline="") as src:
            rows = {row["id"]: row for row in csv.DictReader(src)}
        cases = json.loads(CASES.read_text(encoding="utf-8"))
        self.assertEqual(len({case["id"] for case in cases}), len(cases))
        for case in cases:
            self.assertTrue(case["prompt"] and case["must"], case["id"])
            if rows[case["id"]]["status"] in ("deferred", "covered"):
                self.assertEqual(rows[case["id"]]["evidence"], case["result"], case["id"])


if __name__ == "__main__":
    unittest.main()
