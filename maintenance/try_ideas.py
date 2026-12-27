#!/usr/bin/env python3
"""Ask whether the current skill already does what an idea about a guide wants.

Each case holds a prompt that never names the wanted behavior, and checks for the reply. An agent answers with the
current skill and a judge reads the reply. Two good answers of up to three mean that nobody needs the idea.

  python3 maintenance/try_ideas.py --out ~/skill-evals/ideas --only Q270 --only Q900
"""
import argparse
import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evals.compare import Runner, Scenario, Stopped, export_skill  # noqa: E402

CASES = ROOT / "reports" / "qol-cases.json"


def try_case(case: dict, score) -> dict:
    """Stop as soon as two answers agree."""
    scenario = Scenario(case["id"], case["prompt"], tuple(case["must"]), tuple(case["must_not"]))
    good, missed = [], []
    for attempt in ("1", "2", "3"):
        result = score(scenario, attempt)
        good.append(not result["misses"] and not result["errors"])
        missed += [text for text in result["misses"] + result["errors"] if text not in missed]
        if good.count(good[-1]) == 2:
            break
    return {"id": case["id"], "result": "passes" if good.count(True) == 2 else "reproduced",
            "good": sum(good), "answers": len(good), "missed": missed}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--cases", type=Path, default=CASES)
    parser.add_argument("--out", type=Path, required=True, help="Folder outside this checkout for answers")
    parser.add_argument("--only", action="append", default=[], metavar="ID")
    parser.add_argument("--jobs", type=int, default=6)
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    if unknown := set(args.only) - {case["id"] for case in cases}:
        parser.error(f"no case for {', '.join(sorted(unknown))}")
    out = args.out.expanduser().resolve()
    if out.is_relative_to(ROOT):
        parser.error("choose --out outside this checkout")
    runner = Runner(out, "sonnet", "opus")
    chosen = [case for case in cases if not args.only or case["id"] in args.only]
    try:
        with tempfile.TemporaryDirectory(prefix="skill-ideas-") as temp, ThreadPoolExecutor(args.jobs) as pool:
            folder, judge = Path(temp) / "current", Path(temp) / "judge"
            judge.mkdir()
            digest = export_skill("worktree", folder / "skill")
            for row in pool.map(lambda case: try_case(
                    case, lambda s, attempt: runner.score(s, folder, digest, attempt, judge)), chosen):
                print(json.dumps(row, ensure_ascii=False))
    except Stopped as exc:
        print(f"Stopped: {exc}. Run the same command to continue.", file=sys.stderr)
        return 2
    print(f"{runner.calls} new calls, about ${runner.cost:.2f}.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
