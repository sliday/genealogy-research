#!/usr/bin/env python3
"""Save one observation per image or resume a scan review from a private case."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
STATUSES = ("read", "partial", "unreadable", "blocked", "triaged", "skipped")


def nonblank(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError("Supply a nonblank value.")
    return value.strip()


def append_image(path: Path, entry: dict[str, str]) -> None:
    data = (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(path, "a+b", opener=lambda name, flags: os.open(name, flags, 0o600)) as log:
        if log.tell():
            log.seek(-1, os.SEEK_END)
            if log.read(1) != b"\n":
                raise ValueError("Incomplete last line. Check the log before you append more images.")
        log.write(data)
        log.flush()
        os.fsync(log.fileno())


def resume(path: Path, unit: str) -> dict:
    last = None
    pending = {}
    with path.open("rb") as log:
        for number, line in enumerate(log, 1):
            try:
                row = json.loads(line)
                if not line.endswith(b"\n") or not isinstance(row, dict):
                    raise ValueError
                for key in ("unit", "image", "status", "note", "next", "timestamp"):
                    if not isinstance(row.get(key), str) or not row[key].strip():
                        raise ValueError
                if row["status"] not in STATUSES:
                    raise ValueError
            except ValueError:
                raise ValueError(f"Check incomplete or invalid line {number} in {path}.") from None
            if row["unit"] != unit:
                continue
            last = row
            if row["status"] == "read":
                pending.pop(row["image"], None)
            else:
                pending[row["image"]] = row["status"]
    if last is None:
        raise ValueError(f"No entries for {unit} in {path}.")
    return {"last": last, "pending": pending}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-dir", type=Path, required=True)
    parser.add_argument("--unit", type=nonblank, required=True, help="Stable source, volume and search scope")
    parser.add_argument("--resume", action="store_true", help="Show the last entry and images still open")
    parser.add_argument("--image", type=nonblank, help="Viewer frame or stable image ID")
    parser.add_argument("--status", choices=STATUSES)
    parser.add_argument("--note", type=nonblank, help="Locator, finding or reason for a gap")
    parser.add_argument("--next", type=nonblank, help="Next frame or action")
    args = parser.parse_args(argv)
    fields = (args.image, args.status, args.note, args.next)
    if args.resume and any(fields):
        parser.error("Use --resume without image details.")
    if not args.resume and not all(fields):
        parser.error("Supply --image, --status, --note and --next for each observation.")

    try:
        case = args.case_dir.expanduser().resolve()
        path = case / "scan-log.jsonl"
        if SKILL_ROOT in path.parents or path.is_symlink():
            raise ValueError("Use a private case outside the skill and a log file without a symlink.")
        if args.resume:
            print(json.dumps(resume(path, args.unit), ensure_ascii=False))
        else:
            append_image(path, {
                "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "unit": args.unit, "image": args.image, "status": args.status,
                "note": args.note, "next": args.next,
            })
        return 0
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
