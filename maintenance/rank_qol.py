"""Recalculate the quality of life ranking without changing delivery decisions."""
import argparse
import csv
import sys
from fractions import Fraction
from pathlib import Path

BACKLOG = Path(__file__).resolve().parents[1] / "reports" / "qol-rice.csv"


def rerank(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    scores = {}
    for row in rows:
        key = row["id"]
        if not key.strip() or key != key.strip() or key in scores:
            raise ValueError(f"Missing or duplicate idea ID: {key!r}")
        reach, impact, confidence, effort = (
            Fraction(row[field]) for field in ("reach", "impact", "confidence_pct", "effort_hours")
        )
        if not (0 <= reach <= 100 and impact > 0 and 0 <= confidence <= 100 and effort > 0):
            raise ValueError(f"Invalid RICE inputs for {key}")
        scores[key] = reach * impact * confidence / (100 * effort)

    ranked = sorted(rows, key=lambda row: (-scores[row["id"]], row["id"]))
    return [
        dict(row, rank=str(rank), score=f'{float(scores[row["id"]]):.2f}')
        for rank, row in enumerate(ranked, 1)
    ]


def shortlist(ranked: list[dict[str, str]]) -> list[dict[str, str]]:
    """Take the top fifth of deferred ideas, rounding up and keeping the global rank."""
    pending = [row for row in ranked if row["status"] == "deferred"]
    return pending[:(len(pending) + 4) // 5]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--next", action="store_true", help="Preview the top fifth of deferred ideas")
    args = parser.parse_args()
    with BACKLOG.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        ranking = rerank(list(reader))
        writer = csv.DictWriter(sys.stdout, fieldnames=reader.fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(shortlist(ranking) if args.next else ranking)
