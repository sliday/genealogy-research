#!/usr/bin/env python3
"""Save one observation per image or resume a scan review from a private case."""
from __future__ import annotations

import argparse
import codecs
import difflib
import json
import os
import sys
import unicodedata
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
STATUSES = ("read", "partial", "unreadable", "blocked", "triaged", "skipped")


def nonblank(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError("Supply a nonblank value.")
    return value.strip()


def case_folder(value: str) -> Path:
    # Path("") is the current folder, so an unset $CASE would log there.
    if not value.strip():
        raise argparse.ArgumentTypeError("The case folder is blank. Set the path, such as ~/family-cases/my-case. "
                                         "Use . for the current folder.")
    return Path(value)


def composed(label: str) -> str:
    """Give one form to a label that a Mac file name spells with separate accents."""
    return unicodedata.normalize("NFC", label)


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            raise argparse.ArgumentError(self, f"Use this option once. Run one command per {'unit' if self.dest == 'unit' else 'image'}.")
        setattr(namespace, self.dest, values)


def append_image(path: Path, entry: dict[str, str]) -> None:
    data = (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8")
    if not path.parent.is_dir():
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        print(f"Created case folder {path.parent}. Check the path if the case already exists.", file=sys.stderr)
    with open(path, "a+b", opener=lambda name, flags: os.open(name, flags, 0o600)) as log:
        if log.tell():
            log.seek(-1, os.SEEK_END)
            if log.read(1) != b"\n":
                raise ValueError("Incomplete last line. Check the log before you append more images.")
        log.write(data)
        log.flush()
        os.fsync(log.fileno())


def frame_bounds(first: str, last: str) -> tuple[int, int, int]:
    if not all(s.isascii() and s.isdigit() for s in (first, last)):
        raise ValueError("Use nonnegative frame numbers for --range.")
    start, end = int(first), int(last)
    if start > end:
        raise ValueError("The first frame must precede or equal the last frame.")
    width = len(first) if first != str(start) else 0
    if str(end).zfill(width) != last:
        raise ValueError("Use consistent zero padding for --range.")
    return start, end, width


def unlogged_ranges(bounds: tuple[int, int, int], seen: set[int]) -> list[list[str]]:
    """Return inclusive gaps without enumerating a potentially large range."""
    cursor, end, width = bounds
    gaps = []
    for frame in sorted(seen) + [end + 1]:
        if cursor < frame:
            gaps.append([str(cursor).zfill(width), str(frame - 1).zfill(width)])
        cursor = frame + 1
    return gaps


def _observation_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate observation field")
    return fields


def observations(path: Path) -> Iterator[dict[str, str]]:
    with path.open("rb") as log:
        for number, line in enumerate(log, 1):
            try:
                row = json.loads(line.decode("utf-8-sig"), object_pairs_hook=_observation_fields)
                if not line.endswith(b"\n") or not isinstance(row, dict):
                    raise ValueError
                if b"\\u" in line:
                    # Check escaped surrogates, including those in optional fields.
                    json.dumps(row, ensure_ascii=False).encode("utf-8")
                for key in ("unit", "image", "status", "note", "next", "timestamp"):
                    if not isinstance(row.get(key), str) or not row[key].strip():
                        raise ValueError
                if row["status"] not in STATUSES:
                    raise ValueError
            except ValueError:
                raise ValueError(f"Check incomplete or invalid line {number} in {path}.") from None
            for key in ("unit", "image"):
                if row[key] != row[key].strip():
                    raise ValueError(f"Check whitespace around {key} on line {number} in {path}.")
            yield row


def starts_new_unit(path: Path, unit: str) -> bool:
    """Tell whether a log has entries, but none for this unit. Leaves line checks to the readers."""
    if not path.is_file():
        return False
    unit = composed(unit)
    label = json.dumps(unit, ensure_ascii=False)
    entries = False
    with path.open("rb") as log:
        for line in log:
            entries = entries or bool(line.strip())
            if b"\\" in line or label in composed(line.decode("utf-8", "replace")):
                try:
                    row = json.loads(line.decode("utf-8-sig"))
                except ValueError:
                    continue
                if isinstance(row, dict) and isinstance(row.get("unit"), str) and composed(row["unit"]) == unit:
                    return False
    return entries


def list_units(path: Path) -> dict:
    latest: dict[str, dict[str, bool]] = {}
    labels: dict[str, str] = {}  # Show the spelling that came first.
    for row in observations(path):
        unit = labels.setdefault(composed(row["unit"]), row["unit"])
        latest.setdefault(unit, {})[composed(row["image"])] = row["status"] == "read"
    units = []
    for unit, images in sorted(latest.items()):
        read = sum(images.values())
        units.append({"unit": unit, "read": read, "pending": len(images) - read})
    return {"units": units}


def resume(path: Path, unit: str, bounds: tuple[int, int, int] | None = None, *, summary: bool = False) -> dict:
    if summary and not bounds:
        raise ValueError("Use --summary with --resume and --range.")
    last = None
    pending = {}
    seen = set()
    outside = {}  # True marks a label that may be wrong.
    units: dict[str, str] = {}
    images: dict[str, str] = {}
    for row in observations(path):
        label = composed(row["unit"])
        if label != composed(unit):
            units.setdefault(label, row["unit"])
            continue
        last = row
        image = images.setdefault(composed(row["image"]), row["image"])
        if bounds:
            start, end, width = bounds
            frame = int(image) if image.isascii() and image.isdigit() else None
            if frame is not None and start <= frame <= end and str(frame).zfill(width) == image:
                seen.add(frame)
            else:
                outside[image] = frame is None or start <= frame <= end
                if summary:
                    continue
        if row["status"] == "read":
            pending.pop(image, None)
        else:
            pending[image] = row["status"]
    if last is None:
        advice = ""
        if units:
            folded = {label.casefold(): saved for label, saved in units.items()}
            if close := difflib.get_close_matches(composed(unit).casefold(), folded, 1):
                advice = f" The closest logged label is {folded[close[0]]!r}. Check that it names the same source."
            advice += " Use --list-units to see all labels."
        raise ValueError(f"No entries for {unit} in {path}.{advice}")
    if outside:
        doubtful = [image for image, wrong in outside.items() if wrong]
        advice = ""
        if doubtful:
            names = ", ".join(doubtful[:3]) + (", ..." if len(doubtful) > 3 else "")
            advice = f" Check the label{'s' if len(doubtful) > 1 else ''} and zero padding of: {names}."
        noun = "image falls" if len(outside) == 1 else "images fall"
        print(f"{len(outside)} logged {noun} outside --range.{advice}", file=sys.stderr)
    if summary and bounds:
        start, end, width = bounds
        planned = end - start + 1
        cursor = start
        while cursor in seen:
            cursor += 1
        return {
            "planned": planned, "read": len(seen) - len(pending),
            "pending": len(pending), "unlogged": planned - len(seen),
            "first_unlogged": str(cursor).zfill(width) if cursor <= end else None,
            "first_incomplete": min(pending, key=int, default=None),
        }
    result = {"last": last, "pending": pending}
    if bounds:
        result["unlogged"] = unlogged_ranges(bounds, seen)
    return result


def main(argv: list[str] | None = None) -> int:
    # Escape letters that a legacy console cannot print. This form is also valid in JSON.
    if hasattr(sys.stdout, "reconfigure") and sys.stdout.errors == "strict":
        codecs.register_error("jsonescape", lambda exc: (json.dumps(exc.object[exc.start:exc.end])[1:-1], exc.end))
        sys.stdout.reconfigure(errors="jsonescape")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-dir", type=case_folder, required=True)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--unit", type=nonblank, action=Once, help="Stable source, volume and search scope")
    scope.add_argument("--list-units", action="store_true", help="List unit labels and counts without notes")
    parser.add_argument("--resume", action="store_true", help="Show the last entry and images still open")
    parser.add_argument("--range", nargs=2, metavar=("FIRST", "LAST"),
                        help="With --resume, list inclusive gaps in a numeric frame plan. Match the log's zero padding.")
    parser.add_argument("--summary", action="store_true",
                        help="With --resume and --range, show counts and the first missing and pending frames")
    parser.add_argument("--image", type=nonblank, action=Once, help="Viewer frame or stable image ID")
    parser.add_argument("--status", choices=STATUSES, action=Once)
    parser.add_argument("--note", type=nonblank, action=Once, help="Locator, finding or reason for a gap")
    parser.add_argument("--next", type=nonblank, action=Once, help="Next frame or action")
    args = parser.parse_args(argv)
    fields = (args.image, args.status, args.note, args.next)
    if args.list_units and (args.resume or any(fields)):
        parser.error("Use --list-units with --case-dir alone.")
    if args.resume and any(fields):
        parser.error("Use --resume without image details.")
    if args.range and not args.resume:
        parser.error("Use --range with --resume.")
    if args.summary and not args.range:
        parser.error("Use --summary with --resume and --range.")
    if not (args.resume or args.list_units) and not all(fields):
        parser.error("Supply --image, --status, --note and --next for each observation.")

    try:
        case = args.case_dir.expanduser().resolve()
        path = case / "scan-log.jsonl"
        if SKILL_ROOT in path.parents or path.is_symlink():
            raise ValueError("Use a private case outside the skill and a log file without a symlink.")
        if args.list_units:
            print(json.dumps(list_units(path), ensure_ascii=False))
        elif args.resume:
            bounds = frame_bounds(*args.range) if args.range else None
            print(json.dumps(resume(path, args.unit, bounds, summary=args.summary), ensure_ascii=False))
        else:
            new_unit = starts_new_unit(path, args.unit)
            append_image(path, {
                "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "unit": args.unit, "image": args.image, "status": args.status,
                "note": args.note, "next": args.next,
            })
            if new_unit:
                print(f"New unit label in this log: {args.unit!r}. Use --list-units to compare it with earlier labels.",
                      file=sys.stderr)
        return 0
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
