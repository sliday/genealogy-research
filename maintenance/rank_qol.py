"""Recalculate the quality of life ranking without changing delivery decisions."""
import argparse
import csv
import math
import random
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

BACKLOG = Path(__file__).resolve().parents[1] / "reports" / "qol-rice.csv"
RATINGS = BACKLOG.with_name("qol-ratings.csv")
FACTORS = ("reach", "impact", "confidence_pct", "effort_hours")
# A test decides the confidence. "reproduced": the case fails today. "passes": answers are right without the change.
TESTED = {"reproduced": "100", "passes": "50"}


def rerank(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    scores = {}
    for row in rows:
        key = row["id"]
        if not key.strip() or key != key.strip() or key in scores:
            raise ValueError(f"Missing or duplicate idea ID: {key!r}")
        reach, impact, confidence, effort = (
            Fraction(row[field]) for field in FACTORS
        )
        if not (0 <= reach <= 100 and impact > 0 and 0 <= confidence <= 100 and effort > 0):
            raise ValueError(f"Invalid RICE inputs for {key}")
        scores[key] = reach * impact * confidence / (100 * effort)

    ranked = sorted(rows, key=lambda row: (-scores[row["id"]], -Fraction(row["impact"]), row["id"]))
    return [
        dict(row, rank=str(rank), score=f'{float(scores[row["id"]]):.2f}')
        for rank, row in enumerate(ranked, 1)
    ]


def shortlist(ranked: list[dict[str, str]]) -> list[dict[str, str]]:
    """Take the top fifth of deferred ideas, rounding up and keeping the global rank."""
    pending = [row for row in ranked if row["status"] == "deferred"]
    return pending[:(len(pending) + 4) // 5]


def combine(ratings: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    """Give the geometric mean of each factor, so no single rater decides a score."""
    groups = defaultdict(list)
    for rating in ratings:
        if any(rating["rater"] == other["rater"] for other in groups[rating["id"]]):
            raise ValueError(f'Two ratings of {rating["id"]} by {rating["rater"]}')
        if any(not 0 < float(rating[field]) < math.inf for field in FACTORS):
            raise ValueError(f'Invalid rating of {rating["id"]} by {rating["rater"]}')
        groups[rating["id"]].append(rating)
    return {
        key: {field: f"{math.prod(float(r[field]) for r in group) ** (1 / len(group)):.4g}" for field in FACTORS}
        for key, group in groups.items()
    }


def chances(ranked: list[dict[str, str]], ratings: list[dict[str, str]], runs: int = 2000) -> dict[str, float]:
    """Estimate how often each open idea would reach the top fifth if we asked similar raters again."""
    pending = {row["id"]: TESTED.get(row.get("evidence")) for row in ranked if row["status"] == "deferred"}
    logs = defaultdict(list)
    for r in ratings:
        if r["id"] in pending:
            confidence = float(pending[r["id"]] or r["confidence_pct"])
            logs[r["id"]].append(math.log(
                float(r["reach"]) * float(r["impact"]) * confidence / float(r["effort_hours"])))
    # The ranked order decides equal draws, because sorting keeps it.
    logs = {key: logs[key] for key in pending if key in logs}
    # Two raters say little about one idea, so all ideas share one spread.
    freedom = sum(len(v) - 1 for v in logs.values())
    if not freedom:
        return {}
    means = {key: sum(v) / len(v) for key, v in logs.items()}
    spread = math.sqrt(sum((x - means[key]) ** 2 for key, v in logs.items() for x in v) / freedom)
    size = len(shortlist(ranked))
    chance = random.Random(0)
    wins = Counter()
    for _ in range(runs):
        draw = {key: chance.gauss(means[key], spread / math.sqrt(len(v))) for key, v in logs.items()}
        wins.update(sorted(draw, key=draw.get, reverse=True)[:size])
    return {key: wins[key] / runs for key in logs}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--next", action="store_true", help="Preview the top fifth of deferred ideas")
    parser.add_argument("--close", action="store_true",
                        help="List open ideas that could fall on either side of the cut and need another check")
    args = parser.parse_args()
    with BACKLOG.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        ranking = rerank(list(reader))
        if args.close:
            with RATINGS.open(encoding="utf-8", newline="") as source:
                likely = chances(ranking, list(csv.DictReader(source)))
            for row in ranking:
                if 0.2 <= likely.get(row["id"], 0) <= 0.8:
                    print(f'{row["id"]}  {row["score"]:>6}  {likely[row["id"]]:4.0%}  {row["improvement"]}')
            sys.exit()
        writer = csv.DictWriter(sys.stdout, fieldnames=reader.fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(shortlist(ranking) if args.next else ranking)
