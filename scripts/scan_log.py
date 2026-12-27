#!/usr/bin/env python3
"""Save one observation per image or resume a scan review from a private case.

A stop point (--stop-after with --then) stays in the log and speaks up when the search reaches it.
Years read on images (--year) let --find-year estimate where another year starts."""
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


def whole_number(value: str) -> int:
    if not (value.isascii() and value.isdigit() and int(value)):
        raise argparse.ArgumentTypeError("Use a whole number above zero.")
    return int(value)


def full_year(value: str) -> int:
    if not (value.isascii() and value.isdigit() and len(value) == 4 and value > "0999"):
        raise argparse.ArgumentTypeError("Give the year with four digits, such as 1770.")
    return int(value)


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


def stop_point(path: Path, unit: str) -> dict | None:
    """Count the unit's images against its latest limit. Leaves line checks to the readers."""
    unit = composed(unit)
    log = path.read_bytes() if path.is_file() else b""
    if b'"stop_after"' not in log:
        return None
    images, limit = set(), None
    for line in log.splitlines():
        try:
            row = json.loads(line.decode("utf-8-sig"))
        except ValueError:
            continue
        if not isinstance(row, dict) or composed(str(row.get("unit"))) != unit:
            continue
        images.add(composed(str(row.get("image"))))
        if type(row.get("stop_after")) is int:
            limit = row
    if limit is None:
        return None
    return {"after": limit["stop_after"], "logged": len(images), "reached": len(images) >= limit["stop_after"],
            "then": limit.get("then")}


def find_year(years: dict[str, int], target: int) -> dict:
    """Estimate where a year starts from the nearest dated images."""
    dated = sorted((int(image), image, year) for image, year in years.items())
    backward = [{a[1]: a[2], b[1]: b[2]} for a, b in zip(dated, dated[1:]) if b[2] < a[2]]
    if backward:
        return {"year": target, "image": None, "out_of_order": backward,
                "check": "Read these dates again. If a new section starts there, set --range to one section."}
    first, last = {}, {}
    for number, image, year in dated:
        first.setdefault(year, (number, image))
        last[year] = number
    if len(first) < 2:
        raise ValueError("Log --year on at least two images with different years first.")
    known = sorted(first)
    after = next((i for i, year in enumerate(known) if year >= target), len(known) - 1)
    low, high = known[max(after, 1) - 1], known[max(after, 1)]
    start, end = first[low][0], first[high][0]
    guess = round(start + (target - low) * (end - start) / (high - low))
    if target in first:
        guess = first[target][0]
    elif target > low:
        guess = max(guess, last[high if target > high else low] + 1)
    width = max(len(image) if image.startswith("0") else 0 for _, image, _ in dated)
    return {"year": target, "image": str(max(guess, min(1, dated[0][0]))).zfill(width),
            "from": {first[low][1]: low, first[high][1]: high},
            "beyond_dated_images": not known[0] <= target <= known[-1],
            "check": "This is an estimate. Read the date on that image and log it with --year."}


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


def resume(path: Path, unit: str, bounds: tuple[int, int, int] | None = None, *, summary: bool = False,
           year: int | None = None) -> dict:
    if summary and not bounds:
        raise ValueError("Use --summary with --resume and --range.")
    last = None
    pending = {}
    seen = set()
    outside = {}  # True marks a label that may be wrong.
    units: dict[str, str] = {}
    images: dict[str, str] = {}
    years: dict[str, int] = {}
    for row in observations(path):
        label = composed(row["unit"])
        if label != composed(unit):
            units.setdefault(label, row["unit"])
            continue
        last = row
        image = images.setdefault(composed(row["image"]), row["image"])
        if type(row.get("year")) is int and image.isascii() and image.isdigit() and (
                not bounds or bounds[0] <= int(image) <= bounds[1]):
            years[image] = row["year"]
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
    extra = {}
    if limit := stop_point(path, unit):
        extra["stop_point"] = limit
    if year:
        extra["find_year"] = find_year(years, year)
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
            **extra,
        }
    result = {"last": last, "pending": pending, **extra}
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
    parser.add_argument("--year", type=full_year, action=Once, help="With --image, the year you read on that image")
    parser.add_argument("--find-year", type=full_year, action=Once,
                        help="With --resume, estimate the image where a year starts from the logged --year values")
    parser.add_argument("--stop-after", type=whole_number, action=Once, metavar="N",
                        help="With --image and --then, set the number of images after which this search stops")
    parser.add_argument("--then", type=nonblank, action=Once, help="Step to take at the stop point")
    args = parser.parse_args(argv)
    fields = (args.image, args.status, args.note, args.next)
    optional = {"year": args.year, "stop_after": args.stop_after, "then": args.then}
    if args.list_units and (args.resume or any(fields) or any(optional.values())):
        parser.error("Use --list-units with --case-dir alone.")
    if args.resume and (any(fields) or any(optional.values())):
        parser.error("Use --resume without image details.")
    if args.range and not args.resume:
        parser.error("Use --range with --resume.")
    if args.find_year and not args.resume:
        parser.error("Use --find-year with --resume.")
    if bool(args.stop_after) != bool(args.then):
        parser.error("Use --stop-after and --then together.")
    if args.summary and not args.range:
        parser.error("Use --summary with --resume and --range.")
    if not (args.resume or args.list_units) and not all(fields):
        parser.error("Supply --image, --status, --note and --next for each observation.")

    try:
        case = args.case_dir.expanduser().resolve()
        path = case / "scan-log.jsonl"
        if SKILL_ROOT in path.parents or path.is_symlink():
            raise ValueError("Use a private case outside the skill and a log file without a symlink.")
        if args.list_units or args.resume:
            try:
                path.stat()
            except FileNotFoundError:
                if not case.exists():
                    raise ValueError(f"No scan log exists yet, because the folder {case} does not exist. "
                                     "Check --case-dir.") from None
                raise ValueError(f"No scan log exists yet in {case}. Check --case-dir, or log a first image with "
                                 "--unit, --image, --status, --note and --next.") from None
        if args.list_units:
            print(json.dumps(list_units(path), ensure_ascii=False))
        elif args.resume:
            bounds = frame_bounds(*args.range) if args.range else None
            print(json.dumps(resume(path, args.unit, bounds, summary=args.summary,
                                    year=args.find_year), ensure_ascii=False))
        else:
            new_unit = starts_new_unit(path, args.unit)
            append_image(path, {
                "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "unit": args.unit, "image": args.image, "status": args.status,
                "note": args.note, "next": args.next,
                **{key: value for key, value in optional.items() if value},
            })
            if new_unit:
                print(f"New unit label in this log: {args.unit!r}. Use --list-units to compare it with earlier labels.",
                      file=sys.stderr)
            if (limit := stop_point(path, args.unit)) and limit["reached"]:
                print(f"Stop point reached: {limit['logged']} images logged, limit {limit['after']}. "
                      f"Do this now: {limit['then']} Set a new --stop-after only if a finding gives a reason to go on.",
                      file=sys.stderr)
        return 0
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
