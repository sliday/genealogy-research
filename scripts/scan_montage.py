#!/usr/bin/env python3
"""Build labeled column-strip contact sheets from uniform archival scans.

Crops the same fractional box (e.g., parents column in a metric book or
head-of-household line in census cards) from each numbered frame, optionally
rotates and boosts contrast, labels each strip with its frame number, and
stacks N frames per JPEG sheet for fast visual triage. If a sheet misses frames,
it prints the labels for scan_log.py without them. Web pages, such as a login page,
and damaged files stay out of the sheets. It names them and ends with exit code 1. If most
frames are web pages, it builds no sheet.

With --tiles, cuts each frame into overlapping tiles for close reading instead,
in color and at full resolution, and prints the box of each tile on the whole page.

Requires Pillow. Without it, the script prints the install steps. Never overwrites
originals or existing output strips. Always inspect candidate frames at full resolution before
transcribing.

Usage:
  python3 scripts/scan_montage.py scans/ --out strips/ --box 0.05,0.10,0.95,0.28 --half auto --contrast 1.3
  python3 scripts/scan_montage.py scans/ --out strips/ --box 0.05,0.10,0.95,0.28 --half both
  python3 scripts/scan_montage.py scans/ --out pairs/ --box 0,0.40,1,0.60 --spread 12 13
  python3 scripts/scan_montage.py scans/ --out tiles/ --tiles 2x2 --first 12 --last 12
  python3 scripts/scan_montage.py scans/ --audit-only --first 1 --last 240
  python3 scripts/scan_montage.py scans/ --audit-only --first 1 --last 240 --number-regex 'f_([0-9]+)_'
"""
from __future__ import annotations

import argparse
import codecs
import hashlib
import json
import math
import os
import re
import shlex
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hash_artifact import CUT_KINDS, HTML_START, detect_kind, missing_end  # noqa: E402

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".jfif", ".png", ".tif", ".tiff", ".webp", ".jp2"}
# Formats that can hold a scan but do not open here. Text and tables beside the scans need no warning.
UNREAD_SUFFIXES = {
    ".heic", ".heif", ".avif", ".jxl", ".gif", ".bmp", ".pdf", ".djvu", ".djv", ".jpx", ".jpf", ".j2k", ".j2c", ".psd",
    ".dng", ".cr2", ".cr3", ".nef", ".arw", ".raf", ".orf", ".rw2",
}
SYSTEM_FILES = {"thumbs.db", "desktop.ini"}
# A browser writes 'f_1 (1)', and Google Photos 'IMG_1234(1)'.
COPY_SUFFIX = re.compile(r"(.*\d.*?)( ?\(\d+\)| copy \d+)")
# FamilySearch image IDs, such as 3QS7-89MR-SVKB-X, hold no vowel. A last group of digits alone may be a frame number.
# In a file named after its link, 'ark__61903_' comes first. 61903 stands for FamilySearch in each link.
IMAGE_ID = re.compile(
    r"(?:(?<![^\W_])[Aa][Rr][Kk][:_-]{0,3}/?61903[/_:-]{1,3})?(?<![^\W_])(?!(?:[A-Z]{1,3}\d{1,3}-){2,3}[A-Z]{1,3}\d{1,3}(?![^\W_]))(?:3[:_-]1[:_-])?(?=\d{0,3}[A-Z])(?=[A-Z]{0,3}\d)[0-9B-DF-HJ-NP-TV-Z]{4}-"
    r"(?:(?!\d{4}-\d{4})(?:[0-9B-DF-HJ-NP-TV-Z]{4}-){2}[0-9B-DF-HJ-NP-TV-Z]"
    r"|(?=\d{0,3}[A-Z])[0-9B-DF-HJ-NP-TV-Z]{4}-(?=\d{0,3}[A-Z])[0-9B-DF-HJ-NP-TV-Z]{2,4})(?![^\W_])", re.A)

# A phone names a photo by its date and time. A time after midnight without the camera's prefix may be a frame number.
PHOTO_STAMP = re.compile(r"(?<!\d)(20\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01]))[_-]"
                         r"((?:(?<=IMG_\d{8}_)|(?<=PXL_\d{8}_)|(?!00))(?:[01]\d|2[0-3])[0-5]\d[0-5]\d(?:\d{3})?)(?!\d)(?!.*\d)")
# Dropbox, Telegram and Android put signs between the parts, and Windows between the parts of the date.
SEPARATED_STAMP = re.compile(r"(?<!\d)(20\d\d)([-._])(0[1-9]|1[0-2])\2(0[1-9]|[12]\d|3[01])[ _-]"
                             r"(?:([01]\d|2[0-3])([-._])([0-5]\d)\6([0-5]\d)|((?:(?<=Screenshot \d{4}-\d\d-\d\d )|(?!00))(?:[01]\d|2[0-3])[0-5]\d[0-5]\d))(?!\d)(?!.*\d)")
# Telegram Desktop numbers the photos of an export, as in 'photo_3@12-05-2024_14-03-22'.
EXPORT_TIME = re.compile(r"(?<=\d)@\d\d-\d\d-\d{4}_\d\d-\d\d-\d\d(?!\d)")
STAMP_TOKEN = re.compile(r"20\d{12}(?:\d{3})?")
# As in 'Screenshot 2026-05-12 at 14.03.22'. The word before the time depends on the language: 'a las', 'a la(s)', 'kl.', 'kello' or '-'.
# A Mac can store the accent of 'à' as a sign of its own.
SCREENSHOT_TIME = re.compile(r"(?<!\d)20\d\d-\d\d-\d\d\s(?:(?:[^\W\d_][\u0300-\u036f]?){1,4}|a\s(?:las?|la\(s\)|les)|kl\.|kello|[-\u2013])"
                             r"\s\d{1,2}[.:]\d\d[.:]\d\d(?!\d)")

NUMBER_REGEX: re.Pattern | None = None  # The --number-regex of this run.


def pillow_advice(script: str) -> str:
    """Give install steps that also work where Python refuses system-wide packages, as on Homebrew and Debian."""
    script = shlex.quote(os.path.abspath(script))
    python = r".venv\Scripts\python" if os.name == "nt" else ".venv/bin/python"
    return ("Error: Pillow is required. Install it in a private environment, then run the script with that Python:\n"
            f"  {'py' if os.name == 'nt' else 'python3'} -m venv .venv\n"
            f"  {python} -m pip install pillow\n"
            f"  {python} {script} ...\n"
            f"Or, if you have uv: uv run --no-project --with pillow python {script} ...")


@lru_cache(maxsize=8)
def _numbered_series(directory: Path, modified: int) -> set[tuple[str, bool]]:
    """Find stems with two or more numbers, as in 'Mill 1850 (1)' and 'Mill 1850 (2)'.

    A batch rename leaves no 'Mill 1850'. A browser does, so then no two files may be equal.
    """
    paths: dict[str, list[Path]] = {}
    for path in directory.iterdir():
        if path.suffix.lower() in IMAGE_SUFFIXES:
            paths.setdefault(path.stem, []).append(path)
    numbered: dict[tuple[str, bool], list[str]] = {}
    for stem in paths:
        if match := COPY_SUFFIX.fullmatch(stem):
            numbered.setdefault((match[1], "copy" in match[2]), []).append(stem)
    return {(stem, finder) for (stem, finder), found in numbered.items()
            if len(found) > 1 and (stem not in paths or _all_differ([p for s in (stem, *found) for p in paths[s]]))}


@lru_cache(maxsize=8)
def _stems(directory: Path, modified: int) -> frozenset[str]:
    return frozenset(path.stem for path in directory.iterdir() if path.suffix.lower() in IMAGE_SUFFIXES | UNREAD_SUFFIXES)


def _all_differ(paths: list[Path]) -> bool:
    by_size: dict[int, list[Path]] = {}
    for path in paths:
        if path.is_file():  # Skip a broken link.
            by_size.setdefault(path.stat().st_size, []).append(path)
    for same_size in by_size.values():
        if len(same_size) > 1 and len({hashlib.sha256(p.read_bytes()).digest() for p in same_size}) < len(same_size):
            return False
    return True


def frame_token(path: Path) -> str | None:
    stem = path.stem
    if NUMBER_REGEX:
        match = NUMBER_REGEX.search(stem)
        return match[1] if match and (match[1] or "").isdecimal() else None
    if copy := COPY_SUFFIX.fullmatch(stem):
        try:
            modified = path.parent.stat().st_mtime_ns
            series = _numbered_series(path.parent, modified)
            # Without a space, only the original beside it shows a copy. 'f_0034(1)' alone can be frame 1.
            original = not copy[2].startswith("(") or copy[1] in _stems(path.parent, modified)
        except OSError:
            series, original = set(), not copy[2].startswith("(")
        if original and (copy[1], "copy" in copy[2]) not in series:
            stem = copy[1]
    stem = EXPORT_TIME.sub(" ", SCREENSHOT_TIME.sub(" ", IMAGE_ID.sub(" ", stem)))
    if stamp := PHOTO_STAMP.search(stem):
        return stamp[1] + stamp[2]
    if stamp := SEPARATED_STAMP.search(stem):
        return "".join(part for part in stamp.group(1, 3, 4, 5, 7, 8, 9) if part)
    match = re.search(r"(\d+)(?!.*\d)", stem)
    return match[1] if match else None


def frame_number(path: Path) -> int | None:
    token = frame_token(path)
    return int(token) if token is not None else None


def image_id_advice(names: list[str]) -> str:
    """Explain why a name with an image ID counts as a name without a frame number."""
    found = [name for name in names if IMAGE_ID.search(name)]
    if not found:
        return ""
    more = f" and {len(found) - 3} more" if len(found) > 3 else ""
    return (f"The digits of an image ID are no frame number: {', '.join(found[:3])}{more}. "
            "Add a frame number to each name, such as f_0001_ID.jpg.")


def screenshot_advice(names: list[str]) -> str:
    """Explain why a screenshot counts as a name without a frame number."""
    found = [name for name in names if SCREENSHOT_TIME.search(name)]
    if not found:
        return ""
    more = f" and {len(found) - 3} more" if len(found) > 3 else ""
    return (f"The time in a screenshot name is no frame number: {', '.join(found[:3])}{more}. "
            "Add a frame number to each name, such as f_0001.jpg.")


def name_advice(names: list[str]) -> list[str]:
    """Explain why images count as images without a frame number."""
    if NUMBER_REGEX and names:
        more = f" and {len(names) - 3} more" if len(names) > 3 else ""
        return [f"--number-regex finds no number in: {', '.join(names[:3])}{more}. "
                "It reads each name without its extension. Check the pattern, or rename the files."]
    return [advice for advice in (image_id_advice(names), screenshot_advice(names)) if advice]


def select_frames(
    directory: Path,
    first: int | None,
    last: int | None,
    skipped: list[Path] | None = None,
    step: int = 1,
) -> list[Path]:
    if step < 1:
        raise ValueError("--step must be >= 1")
    frames: dict[int, Path] = {}
    for path in sorted(directory.iterdir()):
        if path.name.startswith(".") or not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        num = frame_number(path)
        if num is None:
            if skipped is not None:
                skipped.append(path)
            continue
        if first is not None and num < first:
            continue
        if last is not None and num > last:
            continue
        if num in frames:
            numbers = [n for p in directory.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES
                       and not p.name.startswith(".") and (n := frame_number(p)) is not None]
            low = min(numbers) if first is None else max(0, first)
            high = max(numbers) if last is None else last
            same = " with the same --number-regex" if NUMBER_REGEX else ""
            place = ""
            if not NUMBER_REGEX and re.search(r"\d+", frames[num].stem)[0] != re.search(r"\d+", path.stem)[0]:
                place = " If the last number in these names is not the frame number, mark its place with --number-regex, such as 'f_([0-9]+)_'."
            raise ValueError(f"duplicate frame {num}: {frames[num].name} and {path.name}. "
                             f"To list all duplicates, run --audit-only --first {low} --last {high}{same}.{place}")
        frames[num] = path
    # A phone time has 14 digits, or 17 with milliseconds.
    return [frames[n] for n in sorted(frames, key=lambda n: int(str(n).ljust(17, "0")) if n >= 10**13 else n)[::step]]


def missing_ranges(numbers, first: int, last: int) -> list[list[int]]:
    """Return inclusive gaps without counting through a large range."""
    missing: list[list[int]] = []
    expected = first
    for num in [*sorted(numbers), last + 1]:
        if num > expected:
            missing.append([expected, num - 1])
        expected = num + 1
    return missing


def list_ranges(numbers) -> str:
    """List numbers as '1-4, 6'."""
    ranges: list[list[int]] = []
    for num in sorted(numbers):
        if ranges and num == ranges[-1][1] + 1:
            ranges[-1][1] = num
        else:
            ranges.append([num, num])
    more = f", ... ({len(ranges) - 10} more ranges)" if len(ranges) > 10 else ""
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in ranges[:10]) + more


LOG_GROUP = 50  # scan_log.py counts a longer group as one image.


def log_labels(tokens: list[str]) -> str:
    """List the frames of a sheet as image labels for scan_log.py, such as '0013-0016, 0018-0025'."""
    runs: list[list[str]] = []
    for token in tokens:
        run = runs[-1] if runs else None
        # A group there needs two plain numbers of one length, at most 18 digits.
        if run and len(token) == len(run[0]) <= 18 and (token + run[0]).isascii() and int(token) == int(run[-1]) + 1 and len(run) < LOG_GROUP:
            run.append(token)
        else:
            runs.append([token])
    return ", ".join(run[0] if len(run) == 1 else f"{run[0]}-{run[-1]}" for run in runs)


def list_kinds(kinds: dict[str, int]) -> str:
    return ", ".join(f"{count} {kind}" for kind, count in sorted(kinds.items())[:10])


def unread_scans(directory: Path, first: int | None, last: int | None, present: set[int]) -> str:
    """Name files in the range that can hold scans but do not open here. Skip a frame that has a readable copy."""
    kinds: Counter = Counter()
    for path in directory.iterdir():
        if path.name.startswith(".") or path.suffix.lower() not in UNREAD_SUFFIXES or not path.is_file():
            continue
        num = frame_number(path)
        if num is None or num not in present and (first is None or num >= first) and (last is None or num <= last):
            kinds[path.suffix.lower()] += 1
    if not kinds:
        return ""
    return f"Files in formats that this script does not read: {list_kinds(kinds)}. If they hold scans, export them as JPEG, PNG or TIFF."


def explain_no_frames(directory: Path) -> str:
    """Say what a folder holds instead of the requested frames."""
    files = [p for p in directory.iterdir() if not p.name.startswith(".") and p.is_file()]
    images = [p for p in files if p.suffix.lower() in IMAGE_SUFFIXES]
    if numbers := {num for p in images if (num := frame_number(p)) is not None}:
        unread = unread_scans(directory, None, None, numbers)
        return f" Frame numbers present: {list_ranges(numbers)}.{f' {unread}' if unread else ''}"
    if images and NUMBER_REGEX:
        return " --number-regex finds no number in any image name here. It reads each name without its extension. Check the pattern."
    if images:
        return " No image name here holds a frame number. Add one to each name, such as f_0001.jpg."
    if folders := scan_folders(directory):
        return folders
    if kinds := Counter(p.suffix.lower() or "without extension" for p in files):
        return f" The folder holds no supported image, only: {list_kinds(kinds)}. Export or save the scans as JPEG, PNG or TIFF."
    return " The folder holds no files."


def scan_folders(directory: Path) -> str:
    """Name the subfolders that hold scans."""
    folders: list[str] = []
    for parent, names, found in os.walk(directory):
        names[:] = sorted(n for n in names if not n.startswith("."))
        if any(not n.startswith(".") and Path(n).suffix.lower() in IMAGE_SUFFIXES for n in found):
            folders.append(parent)
            if len(folders) > 3:
                break
    if folders:
        more = ", ..." if len(folders) > 3 else ""
        return f" Subfolders with scans: {', '.join(folders[:3])}{more}. Run the command on one of them."
    return ""


def step_shifts(numbers: list[int], step: int) -> str:
    """Name the gaps that move a stepped sample to other frame numbers, such as from odd to even."""
    shifts: list[str] = []
    resume = None
    for i in range(0, len(numbers) - step, step):
        now, following = numbers[i], numbers[i + step]
        if (following - now) % step == 0:
            continue
        near = numbers[i:i + step + 1]
        before, after = next((a, b) for a, b in zip(near, near[1:]) if (b - a - 1) % step)
        side = f"from {'odd to even' if now % 2 else 'even to odd'} frames " if step == 2 else ""
        if not shifts:
            resume = next((n for n in numbers[i:] if n >= after and (n - now) % step == 0), None)
        shifts.append(f"{side}after {before}")
    if not shifts:
        return ""
    more = f" and {len(shifts) - 3} more times" if len(shifts) > 3 else ""
    advice = f" To keep the first pattern after the gap, run again with --first {resume}." if resume is not None else ""
    return f"Sampling moves {', '.join(shifts[:3])}{more}, because frame numbers are missing there.{advice}"


def holds_no_image(header: bytes) -> bool:
    """Tell whether a file starts like none of the images that a sheet can show, whatever its extension says."""
    if detect_kind(header) in {"jpeg", "png", "tiff", "webp", "jpeg2000", "gif"} or header.startswith((b"BM", b"II+\0", b"MM\0+")) or re.match(rb"P[1-6]\s", header):
        return False
    return not header.isalnum()  # A message has spaces or signs. One run of letters is a placeholder.


def frame_advice(source: Path, cause: Exception) -> str:
    """Give the next step for a scan that stops a sheet."""
    if not isinstance(cause, OSError) or cause.errno is not None:
        return "Fix the issue"
    try:
        with source.open("rb") as handle:
            header = handle.read(4096)
    except OSError:
        return "Fix the issue"
    if detect_kind(header) == "heif":
        return "Save it as JPEG or PNG"
    if detect_kind(header) == "pdf":
        return "Export its page as JPEG or PNG"
    page = "The file is a web page, such as a login or error page. " if HTML_START.match(header) else ""
    return f"{page}Download or copy that scan again"


def content_fault(path: Path) -> str:
    """Tell what is wrong with the bytes of an image file: 'empty', 'web page', 'other format', 'no image' or 'cut'. Decodes no image."""
    if not path.stat().st_size:
        return "empty"
    with path.open("rb") as handle:
        header = handle.read(4096)
        if HTML_START.match(header):
            return "web page"
        if (len(header) > 16 or header[:1] in b"{[" or not header.strip(b"\0")) and holds_no_image(header):
            return "other format" if detect_kind(header) in {"heif", "pdf"} else "no image"
        if len(header) > 16 and (kind := detect_kind(header)) in CUT_KINDS and missing_end(handle, kind):
            return "cut"
    return ""


FAULTS = {"empty": "an empty file", "web page": "a web page, such as a login or error page", "no image": "no image", "cut": "a file that stopped downloading early",
          "other format": "a PDF or HEIC file. Save it as JPEG or PNG", "broken": "a broken image"}


def opens(path: Path) -> bool:
    """Tell whether Pillow can show the whole file, whatever its first bytes or its end look like."""
    from PIL import Image

    try:
        with Image.open(path) as image:
            image.load()
        return True
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return False


def left_out(damaged: dict[Path, str]) -> str:
    named = ", ".join(f"{frame_token(path)} ({FAULTS[fault]})" for path, fault in damaged.items())
    advice = "" if set(damaged.values()) == {"other format"} else " Download or copy damaged files again, or log them as blocked."
    return f"Left out of the sheets, so not triaged: {named}.{advice}"


def damaged_frames(frames: list[Path], per_sheet: int) -> dict[Path, str]:
    """Return the frames to leave out of the sheets, each with its fault. Return none if no good frame is left, so that the build names the first fault.

    If most frames of the run or of a full sheet are web pages, the site blocks the download, and the run stops.
    """
    damaged = {}
    for path in frames:
        try:
            fault = content_fault(path)
            if not fault or fault not in ("empty", "web page") and opens(path):
                continue
            damaged[path] = fault
        except OSError:  # The build names the cause.
            pass
    if len(damaged) == len(frames):
        return {}
    for start, count in [(0, len(frames)), *((at, per_sheet) for at in range(0, len(frames), per_sheet) if at + per_sheet <= len(frames) and per_sheet > 2)]:
        group = frames[start:start + count]
        pages = [path for path in group if damaged.get(path) == "web page"]
        if len(pages) * 2 > len(group):
            cause = OSError(f"{len(pages)} of {len(group)} frames from {frame_token(group[0])} to {frame_token(group[-1])} are web pages, so the site may block the download")
            raise MontageFailure(cause, frame_number(group[0]), pages[0]) from cause
    return damaged


def audit_frames(directory: Path, first: int, last: int) -> dict:
    """Compare the numbers in image filenames with a planned range. Decodes no image."""
    names: dict[int, list[str]] = {}
    unnumbered: list[str] = []
    empty: list[str] = []
    web_pages: list[str] = []
    cut: list[str] = []
    unreadable: list[str] = []
    unsupported: Counter = Counter()
    outside: list[int] = []
    for path in sorted(directory.iterdir()):
        if path.name.startswith(".") or not path.is_file():
            continue
        if path.suffix.lower() not in IMAGE_SUFFIXES:
            if path.name.lower() not in SYSTEM_FILES:
                unsupported[path.suffix.lower() or "without extension"] += 1
            continue
        num = frame_number(path)
        if num is None:
            unnumbered.append(path.name)
        elif first <= num <= last:
            names.setdefault(num, []).append(path.name)
        else:
            outside.append(num)
            continue
        try:
            if fault := content_fault(path):
                {"empty": empty, "web page": web_pages, "no image": unreadable, "other format": unreadable, "cut": cut}[fault].append(path.name)
        except OSError as exc:
            print(f"Could not check the content of {path.name}: {exc.strerror or exc}. Check file access.", file=sys.stderr)
    return {
        "first": first,
        "last": last,
        "planned": last - first + 1,
        "present": len(names),
        "missing": missing_ranges(names, first, last),
        "duplicates": {str(num): found for num, found in sorted(names.items()) if len(found) > 1},
        "unnumbered": unnumbered,
        "empty_files": empty,
        "web_pages": web_pages,
        "cut_files": cut,
        "unreadable_files": unreadable,
        "unsupported_files": dict(sorted(unsupported.items())),
        "outside_range": {"count": len(outside), "lowest": min(outside, default=None), "highest": max(outside, default=None)},
    }


def parse_box(value: str) -> tuple[float, float, float, float]:
    try:
        parts = [float(x) for x in value.split(",")]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected four comma-separated floats: x0,y0,x1,y1") from exc
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("expected four comma-separated floats: x0,y0,x1,y1")
    x0, y0, x1, y1 = parts
    if not (0.0 <= x0 < x1 <= 1.0 and 0.0 <= y0 < y1 <= 1.0):
        raise argparse.ArgumentTypeError("coordinates must satisfy 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1")
    return x0, y0, x1, y1


def parse_tiles(value: str) -> tuple[int, int]:
    match = re.fullmatch(r"([1-9][0-9]?)[xX\u00d7]([1-9][0-9]?)", value)
    if not match or max(grid := (int(match[1]), int(match[2]))) > TILE_LIMIT:
        raise argparse.ArgumentTypeError(f"expected COLUMNSxROWS, such as 2x2, with 1 to {TILE_LIMIT} columns and rows")
    return grid


def parse_number_regex(value: str) -> re.Pattern:
    try:
        pattern = re.compile(value)
    except (re.error, OverflowError, RecursionError) as exc:
        raise argparse.ArgumentTypeError(f"not a regular expression: {exc}") from exc
    if pattern.groups != 1:
        raise argparse.ArgumentTypeError(f"the pattern needs exactly one group around the frame number, such as 'f_([0-9]+)_', and it has {pattern.groups}")
    return pattern


def whole_page_box(box: tuple[float, float, float, float], half: str) -> str:
    """Convert a box measured on half a page to the whole page."""
    shift = 0.5 if half == "right" else 0
    return ",".join(f"{round(v, 6):g}" for v in (shift + box[0] / 2, box[1], shift + box[2] / 2, box[3]))


def tiff_pages(path: Path) -> int:
    """Count the pages of a TIFF. Smaller copies and masks of a page do not count."""
    from PIL import Image

    pages = previews = 0
    with Image.open(path) as image:
        if image.format != "TIFF":
            return 1
        try:
            while True:
                image.seek(image.tell() + 1 if pages or previews else 0)
                preview = bool(image.tag_v2.get(254, 0) & 0b101)
                previews += preview
                pages += not preview
        except (OSError, EOFError, SyntaxError, ValueError, TypeError, KeyError):
            pass  # A damaged later page must not hide the first one.
    return max(1, pages)


def to_gray(image):
    """Convert to 8-bit gray. A plain conversion clips 16-bit scans to white."""
    if image.mode.startswith("I"):
        image = image.convert("I")
        if (highest := image.getextrema()[1]) > 255:
            # Cameras store 12-bit scans in 16-bit files, with values up to 4095.
            scale = 16 if highest <= 4095 else 256
            image = image.point(lambda value: value / scale)
    return image.convert("L")


def on_white(image):
    """Put a transparent scan on white paper. A plain conversion shows clear areas in their hidden color, often black."""
    from PIL import Image

    if image.mode not in {"RGBA", "LA", "PA"} and not (
            "transparency" in image.info and image.mode in {"1", "L", "P", "RGB"}):
        return image
    colors = image.convert("RGBA")
    alpha = colors.getchannel("A")
    lowest, highest = alpha.getextrema()
    # An export that marks the whole page as clear still holds the scan.
    if lowest == 255 or highest == 0:
        return image
    paper = Image.new("RGB", image.size, "white")
    paper.paste(colors, mask=alpha)
    return paper


def cut_box(path: Path, box: tuple[float, float, float, float], half: str, rotate: int, tiles: bool = False, quiet: bool = False):
    """Cut the box out of the upright page, in gray, or for tiles in color.

    Also return its pixel box on the whole page, the page size, the side, and whether --half cut an upright page.
    """
    from PIL import Image, ImageOps

    try:
        with Image.open(path) as source:
            img = on_white(ImageOps.exif_transpose(source))
            if tiles and img.mode not in {"1", "L", "LA"} and not img.mode.startswith("I"):
                img = img.convert("RGB")
            else:
                img = to_gray(img)
    except SyntaxError as exc:  # Pillow raises it for a broken part of a PNG.
        raise OSError(str(exc)) from exc
    if not quiet and (pages := tiff_pages(path)) > 1:
        print(f"{path.name} holds {pages} pages. {'The tiles show' if tiles else 'The sheet shows'} page 1. Export the other pages to their own files.",
              file=sys.stderr)
    if rotate:
        img = img.rotate(rotate, expand=True)
    page = w, h = img.size
    upright = half in {"left", "right"} and w <= h
    if half == "auto":
        half = "right" if w > h else "none"
    left = w // 2 if half == "right" else 0
    if half == "right":
        w -= left
    elif half == "left":
        w //= 2
    x0, y0, x1, y1 = box
    px = (left + int(w * x0), int(h * y0), left + int(w * x1), int(h * y1))
    if px[2] <= px[0] or px[3] <= px[1]:
        raise ValueError(f"crop region is empty after rounding: {path.name}")
    return img.crop(px), px, page, "full" if half == "none" else half, upright


def make_strip(
    path: Path,
    box: tuple[float, float, float, float],
    half: str,
    rotate: int,
    width: int,
    contrast: float,
    quiet: bool = False,
):
    from PIL import ImageEnhance

    strip, _, page, side, upright = cut_box(path, box, half, rotate, quiet=quiet)
    if contrast != 1.0:
        strip = ImageEnhance.Contrast(strip).enhance(contrast)
    height = max(1, round(width * strip.size[1] / strip.size[0]))
    result = strip.resize((width, height))
    result.info["frame_side"] = side
    result.info["upright"] = upright
    result.info["shrink"] = strip.width / width
    result.info["small"] = max(page) <= THUMBNAIL_SIDE and strip.width < width / 2
    return result


THUMBNAIL_SIDE = 1000  # A register page with a shorter long side is often a preview.
SHRINK_LIMIT = 3  # Small script can get lost in a strip that shrinks the scan more than this.


def shrink_note(shrinks: dict[int, float], width: int) -> str:
    """Say how much smaller the writing is than on the scans, by frame number, and which --width keeps more of it."""
    high = {number: shrink for number, shrink in shrinks.items() if shrink > SHRINK_LIMIT}
    if not high:
        return ""
    where = f" in frames {list_ranges(high)}" if len(high) < len(shrinks) else ""
    up_to = "up to " if len(set(high.values())) > 1 else ""
    wider = math.ceil(max(high.values()) * width / SHRINK_LIMIT / 100 - 1e-9) * 100
    return (f"Letters are {up_to}{round(max(high.values()), 1):g} times smaller than on the scans{where}, so small script can get lost. "
            f"To see more, run again with --width {wider} or a narrower --box, and another --prefix.")


def small_note(small: list[int]) -> str:
    """Name the frames that look like thumbnails."""
    if not small:
        return ""
    return (f"Small scans, at most {THUMBNAIL_SIDE} pixels on the long side: frame{'s' if len(small) > 1 else ''} {list_ranges(small)}. "
            "The sheet enlarges them and shows no more detail. If they are thumbnails, download the full size before you search them for names.")


def build_spread(
    left: Path,
    right: Path,
    box: tuple[float, float, float, float],
    right_box: tuple[float, float, float, float],
    rotate: int,
    width: int,
    contrast: float,
    out_dir: Path,
    prefix: str = "spread-",
) -> Path:
    """Place the same band of two facing pages side by side at one height."""
    from PIL import Image, ImageDraw, ImageFont

    if "/" in prefix or "\\" in prefix:
        raise ValueError("--prefix must be a filename prefix, not a path")
    target = out_dir / f"{prefix}{frame_number(left):04d}-{frame_number(right):04d}.jpg"
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"output already exists (overwrite refused): {target}. "
                              "To keep both sheets, use another --out folder.")
    bands = []
    for path, page_box in ((left, box), (right, right_box)):
        try:
            bands.append(make_strip(path, page_box, "none", rotate, width, contrast))
        except OSError as exc:
            raise ValueError(f"{exc} (source: {path}). {frame_advice(path, exc)}, then run the command again.") from exc
    height = bands[0].height
    small = [frame_number(path) for path, band in zip((left, right), bands) if band.info["small"]]
    shrinks = {frame_number(path): band.info["shrink"] for path, band in zip((left, right), bands)}
    if bands[1].height != height:
        shrinks[frame_number(right)] *= bands[1].height / height
        bands[1] = bands[1].resize((max(1, round(bands[1].width * height / bands[1].height)), height))
    gutter, top = 40, 18
    sheet = Image.new("L", (bands[0].width + gutter + bands[1].width, top + height), 255)
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    x = 0
    for path, band in zip((left, right), bands):
        draw.text((x + 4, 3), path.name.encode("ascii", "replace").decode(), font=font, fill=0)
        sheet.paste(band, (x, top))
        x += band.width + gutter
    # Ticks stay in the gutter so they never cover handwriting.
    for step in range(11):
        y = top + round((height - 1) * step / 10)
        draw.line((bands[0].width + 8, y, bands[0].width + gutter - 9, y), fill=0)
    with target.open("xb") as handle:
        try:
            sheet.save(handle, format="JPEG", quality=88)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
    if all(across >= 1.2 * down for across, down in (strip_size(path, (0, 0, 1, 1), "none", rotate) for path in (left, right))):
        number = frame_number(left)
        print(f"Both frames are wider than high, so each may already show two facing pages: {left.name}, {right.name}. If they do, this sheet sets "
              f"the rows of two openings side by side. To cut the band from one frame, use --first {number} --last {number} in place of --spread.",
              file=sys.stderr)
    for note in (shrink_note(shrinks, width), small_note(small)):
        if note:
            print(note, file=sys.stderr)
    return target


JPEG_LIMIT = 65500  # Pixels on one side.


def strip_size(path: Path, box: tuple[float, float, float, float], half: str, rotate: int) -> tuple[int, int]:
    """Return the size of a crop from the image header alone. An unreadable scan stops the build later."""
    from PIL import Image

    try:
        with Image.open(path) as image:
            w, h = image.size
            if (image.getexif().get(0x0112, 1) in {5, 6, 7, 8}) != (rotate in {90, -90}):
                w, h = h, w
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return 1, 0
    if half in {"left", "right"} or half == "auto" and w > h:
        w = w // 2 if half == "left" else w - w // 2
    across, down = int(w * box[2]) - int(w * box[0]), int(h * box[3]) - int(h * box[1])
    return (across, down) if across > 0 else (1, 0)


def page_halves(path: Path, half: str, rotate: int) -> list[str]:
    """Return the value of --half for each row of a frame. 'both' gives two rows if the frame is wider than high."""
    if half != "both":
        return [half]
    across, down = strip_size(path, (0, 0, 1, 1), "none", rotate)
    return ["left", "right"] if across > down else ["none"]


def check_sheet_height(frames: list[Path], box: tuple[float, float, float, float], half: str, rotate: int, width: int, per_sheet: int) -> None:
    """Stop before any work if a sheet would be higher than a JPEG can be. Name settings that fit."""
    sizes = [[strip_size(path, box, side, rotate) for side in page_halves(path, half, rotate)] for path in frames]

    def tallest(count: int, wide: int) -> int:
        rows = [sum(max(36, round(wide * down / across) + 4) for across, down in size) for size in sizes]
        return max(sum(rows[i:i + count]) for i in range(0, len(rows), count))

    if (height := tallest(per_sheet, width)) <= JPEG_LIMIT:
        return
    ways = []
    if fits := next((n for n in range(min(per_sheet, len(frames), JPEG_LIMIT // 36 + 1) - 1, 0, -1) if tallest(n, width) <= JPEG_LIMIT), None):
        ways.append(f"--per-sheet {fits}")
    low, high = 49, width  # The width 49 stands for none.
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if tallest(per_sheet, middle) <= JPEG_LIMIT else (low, middle)
    if low >= 50:
        ways.append(f"--width {low}")
    advice = f"Use {' or '.join(ways)}" if ways else "Use a smaller --per-sheet with a smaller --width, or a wider or lower --box"
    raise ValueError(f"a sheet would be {height} pixels high, and a JPEG holds at most {JPEG_LIMIT}. {advice}.")


def label_font(width: int):
    """Return a font with digits 20 pixels high. A narrow strip and an old Pillow have one small font."""
    from PIL import ImageFont

    try:
        return ImageFont.load_default(30) if width >= 500 else ImageFont.load_default()
    except (TypeError, ImportError, OSError):  # Before Pillow 10.1, or built without FreeType.
        return ImageFont.load_default()


class MontageFailure(Exception):
    def __init__(self, cause: Exception, next_frame: int, failed_source: Path | None):
        super().__init__(str(cause))
        self.next_frame = next_frame
        self.failed_source = failed_source


def build_sheets(
    frames: list[Path],
    box: tuple[float, float, float, float],
    half: str,
    rotate: int,
    width: int,
    contrast: float,
    per_sheet: int,
    out_dir: Path,
    prefix: str,
    on_sheet=None,
    sides: Counter | None = None,
    upright: list[int] | None = None,
    shrinks: dict[int, float] | None = None,
    small: list[int] | None = None,
    broken: dict[Path, str] | None = None,
) -> list[Path]:
    """Build the sheets. With `broken`, leave out each frame that no decoder can read, name it there, and fill the sheet with the next one."""
    from PIL import Image, ImageDraw, ImageFont

    if "/" in prefix or "\\" in prefix:
        raise ValueError("--prefix must be a filename prefix, not a path")
    numbers = [frame_number(p) for p in frames]
    if len(numbers) != len(set(numbers)):
        raise ValueError("duplicate frame numbers detected; select a series with unique frame numbers")
    chunks = [frames[i : i + per_sheet] for i in range(0, len(frames), per_sheet)]
    targets = [
        out_dir / f"{prefix}{frame_number(chunk[0]):04d}-{frame_number(chunk[-1]):04d}.jpg"
        for chunk in chunks
    ]
    for target in targets:
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"output already exists (overwrite refused): {target}. "
                                  "To keep both sheets, use another --prefix, such as test-, or another --out folder.")

    check_sheet_height(frames, box, half, rotate, width, per_sheet)
    font, side_font = label_font(width), ImageFont.load_default()
    tokens = {path: frame_token(path) for path in frames}
    boxes = {path: font.getbbox(token) for path, token in tokens.items()}
    widest = max((box[2] for box in boxes.values()), default=0)
    label_width = 70 if widest <= 68 else widest + 10
    written: list[Path] = []
    rows: list = []
    chunk: list[Path] = []
    failed: tuple[Exception, Path] | None = None

    def write_sheet() -> None:
        target = out_dir / f"{prefix}{frame_number(chunk[0]):04d}-{frame_number(chunk[-1]):04d}.jpg"
        sheet = Image.new("L", (label_width + width, sum(r.size[1] for r in rows)), 255)
        y = 0
        for row in rows:
            sheet.paste(row, (0, y))
            y += row.size[1]
        with target.open("xb") as handle:
            try:
                sheet.save(handle, format="JPEG", quality=82)
            except BaseException:
                target.unlink(missing_ok=True)
                raise
        written.append(target)
        if on_sheet is not None:
            on_sheet(target, chunk[:])
        rows.clear()
        chunk.clear()

    for path in frames:
        current: Path | None = path
        try:
            try:
                strips = [(side, make_strip(path, box, side, rotate, width, contrast, quiet=half == "both" and side == "right"))  # The notes on a frame came with its left page.
                          for side in page_halves(path, half, rotate)]
            except OSError as exc:
                if broken is None or exc.errno is not None or opens(path):
                    raise
                broken[path] = "broken"
                failed = failed or (exc, path)
                continue
            new = []
            for half_page, strip in strips:
                if sides is not None:
                    sides[strip.info["frame_side"]] += 1
                if upright is not None and strip.info["upright"]:
                    upright.append(frame_number(path))
                if shrinks is not None:
                    shrinks[frame_number(path)] = strip.info["shrink"]
                if small is not None and strip.info["small"] and not (half == "both" and half_page == "right"):
                    small.append(frame_number(path))
                row = Image.new("L", (label_width + width, max(36, strip.height + 4)), 255)
                row.paste(strip, (label_width, 0))
                draw, (_, top, right, bottom) = ImageDraw.Draw(row), boxes[path]
                if width < 500:
                    draw.multiline_text((4, 3), f"{tokens[path]}\n{strip.info['frame_side']}", font=font, fill=0, spacing=2)
                else:
                    draw.text((min(4, (label_width - right) // 2), 2 - top), tokens[path], font=font, fill=0)
                    draw.text((4, bottom - top + 3), strip.info["frame_side"], font=side_font, fill=0)
                new.append(row)
            current = None
            # Without a broken frame, check_sheet_height() made sure of this.
            if broken and rows and sum(r.size[1] for r in rows + new) > JPEG_LIMIT:
                write_sheet()
            rows += new
            chunk.append(path)
            if len(chunk) == per_sheet:
                write_sheet()
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise MontageFailure(exc, frame_number((chunk or [path])[0]), current) from exc
    try:
        if chunk:
            write_sheet()
    except (OSError, ValueError) as exc:
        raise MontageFailure(exc, frame_number(chunk[0]), None) from exc
    if failed and not written:
        raise MontageFailure(failed[0], frame_number(frames[0]), failed[1]) from failed[0]
    return written


TILE_OVERLAP = 0.08  # The part of a tile that the next tile shows again, so that no word is cut in both.
TILE_SIDE = 1600  # Many readers shrink an image with a longer side.
TILE_LIMIT = 50  # Columns or rows in one run.


def tile_edges(length: int, count: int) -> list[tuple[int, int]]:
    """Cut a length into equal parts that overlap."""
    size = length / (count - (count - 1) * TILE_OVERLAP)
    starts = [i * size * (1 - TILE_OVERLAP) for i in range(count)]
    return [(round(start), round(start + size)) for start in starts]


def tile_grid(size: tuple[int, int]) -> tuple[int, int]:
    """Return the smallest grid with tiles that no reader has to shrink."""
    columns, rows = (max(1, math.ceil((side / TILE_SIDE - TILE_OVERLAP) / (1 - TILE_OVERLAP) - 1e-9)) for side in size)
    return columns, rows


def tile_options(size: tuple[int, int], box: tuple[float, float, float, float]) -> str:
    """Give options for tiles that no reader has to shrink. If one run cannot make so many, cut the box into parts."""
    parts = []
    for side in size:
        count = 1
        # A box can move an edge by a pixel, because its values are rounded.
        while max(tile_grid((max(b - a for a, b in tile_edges(side, count)) + 2, 1))) > TILE_LIMIT:
            count += 1
        parts.append(tile_edges(side, count))
    if len(parts[0]) == len(parts[1]) == 1:
        return "--tiles {}x{}".format(*tile_grid(size))
    columns, rows = tile_grid(tuple(max(b - a for a, b in edges) + 2 for edges in parts))
    boxes = []
    for y0, y1 in parts[1]:
        for x0, x1 in parts[0]:
            edges = (box[start] + (box[start + 2] - box[start]) * at / size[start] for start, at in ((0, x0), (1, y0), (0, x1), (1, y1)))
            boxes.append("--box " + ",".join(f"{round(v, 6):g}" for v in edges))
    more = f", ... ({len(boxes) - 10} more parts)" if len(boxes) > 10 else ""
    return f"--tiles {columns}x{rows} once for each part, with its own --prefix: {', '.join(boxes[:10])}{more}"


def build_tiles(
    frames: list[Path],
    box: tuple[float, float, float, float],
    half: str,
    rotate: int,
    contrast: float,
    grid: tuple[int, int],
    out_dir: Path,
    prefix: str,
    sides: Counter,
    upright: list[int],
) -> dict[int, tuple[tuple[int, int], tuple[int, int]]]:
    """Save each frame as overlapping tiles and print the box of each one on the whole upright page.

    Return the size of the page and of the part under the tiles for each frame number.
    """
    from PIL import Image, ImageEnhance

    if "/" in prefix or "\\" in prefix:
        raise ValueError("--prefix must be a filename prefix, not a path")
    columns, rows = grid
    targets = {path: [out_dir / f"{prefix}{frame_number(path):04d}-r{row + 1}c{column + 1}.jpg" for row in range(rows) for column in range(columns)]
               for path in frames}
    for target in (target for files in targets.values() for target in files):
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"output already exists (overwrite refused): {target}. "
                                  "To keep both sets, use another --prefix, such as close-, or another --out folder.")
    sizes = {}
    for path, files in targets.items():
        number, current, saved = frame_number(path), path, []
        try:
            part, area, page, side, high = cut_box(path, box, half, rotate, tiles=True)
            across, down = tile_edges(part.width, columns), tile_edges(part.height, rows)
            places = [(x0, y0, x1, y1) for y0, y1 in down for x0, x1 in across]
            if any(x1 <= x0 or y1 <= y0 for x0, y0, x1, y1 in places):
                raise ValueError(f"the scan is too small for {columns}x{rows} tiles")
            if max(max(x1 - x0, y1 - y0) for x0, y0, x1, y1 in places) > JPEG_LIMIT:
                raise ValueError(f"a tile would be longer than {JPEG_LIMIT} pixels, the limit of a JPEG. Use {tile_options(part.size, box)}")
            if contrast != 1.0:
                part = ImageEnhance.Contrast(part).enhance(contrast)
            part.info.clear()  # Pillow copies the comment of the source into a new JPEG.
            current = None
            for place, target in zip(places, files):
                with target.open("xb") as handle:
                    saved.append(target)
                    part.crop(place).save(handle, format="JPEG", quality=92)
        except BaseException as exc:
            for target in saved:  # A frame without all its tiles would stop the next run.
                target.unlink(missing_ok=True)
            if isinstance(exc, (OSError, ValueError, Image.DecompressionBombError)):
                raise MontageFailure(exc, number, current) from exc
            raise
        for (x0, y0, x1, y1), target in zip(places, files):
            edges = ((area[0] + x0) / page[0], (area[1] + y0) / page[1], (area[0] + x1) / page[0], (area[1] + y1) / page[1])
            print(target, ",".join(f"{round(v, 6):g}" for v in edges), sep="\t", flush=True)
        sizes[number] = page, part.size
        sides[side] += 1
        if high:
            upright.append(number)
    return sizes


def tile_advice(sizes: dict[int, tuple[tuple[int, int], tuple[int, int]]], grid: tuple[int, int], box: tuple[float, float, float, float]) -> list[str]:
    """Name the scans that need no tiles, and a grid for tiles that are still too large."""
    def named(numbers: list[int]) -> str:
        return f"frame{'s' if len(numbers) > 1 else ''} {list_ranges(numbers)}"

    notes = []
    if grid != (1, 1):
        if small := [n for n, (page, _) in sizes.items() if max(page) <= TILE_SIDE]:
            notes.append(f"Small scans, at most {TILE_SIDE} pixels on the long side: {named(small)}. "
                         "Open the whole image instead. Tiles show no more detail.")
        if small := [n for n, (page, part) in sizes.items() if max(part) <= TILE_SIDE < max(page)]:
            notes.append(f"The chosen part is at most {TILE_SIDE} pixels on its long side in {named(small)}. "
                         "Use --tiles 1x1 to read it in one piece.")
    largest = {n: tuple(max(b - a for a, b in tile_edges(side, count)) for side, count in zip(part, grid)) for n, (_, part) in sizes.items()}
    if large := [n for n in sizes if max(largest[n]) > TILE_SIDE]:
        width, height = max((largest[n] for n in large), key=max)
        options = tile_options(tuple(map(max, zip(*(sizes[n][1] for n in large)))), box)
        notes.append(f"Large tiles, up to {width} x {height} pixels, in {named(large)}. A reader that shrinks images above {TILE_SIDE} pixels can lose "
                     f"small script. For tiles that fit, run again with {options}{'' if '--box' in options else ' and another --prefix, such as close-'}.")
    return notes


def missing_note(present: list[Path], frames: list[Path], args: argparse.Namespace) -> str:
    """Name the frames that the series lacks between the first and the last one. The time between two photos is no gap."""
    if args.step != 1 or all(STAMP_TOKEN.fullmatch(frame_token(p) or "") for p in frames):
        return ""
    numbers = [frame_number(p) for p in present]
    first = numbers[0] if args.first is None else max(0, args.first)
    last = numbers[-1] if args.last is None else args.last
    gaps = missing_ranges(numbers, first, last)
    if not gaps:
        return ""
    listed = ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in gaps[:10])
    more = f", ... ({len(gaps) - 10} more gaps)" if len(gaps) > 10 else ""
    same = " with the same --number-regex" if NUMBER_REGEX else ""
    return f"Missing in range: {listed}{more}. For the full list, run --audit-only --first {first} --last {last}{same}."


def main(argv: list[str] | None = None) -> int:
    global NUMBER_REGEX
    try:
        return run(argv)
    finally:
        NUMBER_REGEX = None


def run(argv: list[str] | None = None) -> int:
    global NUMBER_REGEX
    # Escape letters that a legacy console cannot print. This form is also valid in JSON.
    if hasattr(sys.stdout, "reconfigure") and sys.stdout.errors == "strict":
        codecs.register_error("jsonescape", lambda exc: (json.dumps(exc.object[exc.start:exc.end])[1:-1], exc.end))
        sys.stdout.reconfigure(errors="jsonescape")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("directory", type=Path, help="Folder of scan images (frame number = last integer in stem, without a copy suffix such as ' (1)' or ' copy 2', or '(1)' beside the original, or a FamilySearch image ID. A photo name such as IMG_20240512_143022 or '2024-05-12 14.30.22' counts by date and time, and a screenshot time does not count)")
    ap.add_argument("--out", type=Path, help="Output directory for contact-strip JPEGs")
    ap.add_argument("--box", type=parse_box, help="Fractional crop box after rotation: x0,y0,x1,y1. With --half, measure the box on the chosen half: "
                         "0.6,0.1,0.9,0.3 of the whole spread is 0.2,0.1,0.8,0.3 with --half right. With --tiles, cut this part alone (default: the whole page)")
    ap.add_argument("--tiles", type=parse_tiles, metavar="COLUMNSxROWS",
                    help="Cut each frame into overlapping tiles for close reading, such as 2x2, in color and at full resolution. "
                         "Prints each file and its box on the whole upright page, for artifact-region.csv")
    ap.add_argument("--spread", nargs=2, type=int, metavar=("LEFT", "RIGHT"),
                    help="Place --box of two facing pages side by side, by frame number")
    ap.add_argument("--right-box", type=parse_box, help="Crop box of the same height for the right page of --spread (default: --box)")
    ap.add_argument("--audit-only", action="store_true",
                    help="List missing, duplicate, unnumbered and empty image files, web pages saved as images, "
                         "files that hold no image or one in another format, such as an error message or HEIC, and files that stopped downloading early, "
                         "from --first to --last. Count numbered files outside that range and files in other formats. "
                         "Writes nothing.")
    ap.add_argument("--first", type=int, help="First frame number to include")
    ap.add_argument("--last", type=int, help="Last frame number to include")
    ap.add_argument("--step", type=int, default=1, help="Sample every Nth frame (default: 1; e.g., 2 for title sweeps)")
    ap.add_argument("--number-regex", type=parse_number_regex, metavar="PATTERN",
                    help="Regular expression with one group around the frame number, for names that end in another number: 'f_([0-9]+)_' reads 36 from "
                         "f_0036_300dpi.jpg. It reads the name without its extension, and the first match counts. "
                         "A name without a number there counts as unnumbered (default: the last number)")
    ap.add_argument("--half", choices=["none", "left", "right", "auto", "both"], default="none",
                    help="Half of spread to crop after rotation; 'auto' takes right half on landscape images, and 'both' stacks the left and the right half")
    ap.add_argument("--rotate", type=int, choices=[0, 90, -90, 180], default=0, help="Rotation in degrees before crop. A positive value turns the scan counterclockwise")
    ap.add_argument("--per-sheet", type=int, help="Frames stacked per strip sheet (default: 12, or 6 with --half both)")
    ap.add_argument("--width", type=int, help="Strip width in pixels (default: 1000). A note names a wider one if the letters get more than 3 times smaller")
    ap.add_argument("--contrast", type=float, default=1.0, help="Contrast multiplier (default: 1.0)")
    ap.add_argument("--prefix", help="Filename prefix for output sheets (default: strip-, spread- with --spread, or tile- with --tiles)")
    args = ap.parse_args(argv)
    NUMBER_REGEX = args.number_regex

    if not math.isfinite(args.contrast) or args.contrast <= 0:
        print("Error: use a finite --contrast value above zero.", file=sys.stderr)
        return 2
    if args.first is not None and args.last is not None and args.first > args.last:
        print("Error: --first must be less than or equal to --last.", file=sys.stderr)
        return 2

    directory = args.directory.expanduser()
    if not directory.is_dir():
        print(f"Error: directory not found: {directory}", file=sys.stderr)
        return 2
    if args.audit_only:
        if args.out or args.box or args.spread or args.right_box or args.tiles or args.step != 1:
            print("Error: use --audit-only with --first and --last alone.", file=sys.stderr)
            return 2
        if args.first is None or args.last is None or args.first < 0:
            print("Error: --audit-only needs --first and --last, zero or above.", file=sys.stderr)
            return 2
        try:
            report = audit_frames(directory, args.first, args.last)
        except OSError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(report, ensure_ascii=False, indent=2))
        for advice in name_advice(report["unnumbered"]):
            print(advice, file=sys.stderr)
        if report["unreadable_files"]:
            print("Files under unreadable_files hold no JPEG, PNG, TIFF, WebP, JPEG 2000, GIF or BMP image. For the reason, run hash_artifact.py on them.", file=sys.stderr)
        if not (report["present"] or report["unnumbered"] or report["outside_range"]["count"]) and (folders := scan_folders(directory)):
            print(f"The folder itself holds no image to audit.{folders}", file=sys.stderr)
        return 1 if any(report[key] for key in ("missing", "duplicates", "unnumbered", "empty_files", "web_pages", "cut_files", "unreadable_files")) else 0
    if args.tiles:
        if args.spread or args.right_box:
            print("Error: --tiles cuts single frames. Leave out --spread and --right-box.", file=sys.stderr)
            return 2
        if args.per_sheet is not None or args.width is not None:
            print("Error: --tiles keeps the full resolution and stacks nothing. Leave out --width and --per-sheet.", file=sys.stderr)
            return 2
        if args.out is None:
            print("Error: --tiles needs --out, a folder for the tiles.", file=sys.stderr)
            return 2
        if args.half == "both":
            print("Error: --tiles takes no --half both. Without --half, the tiles show both pages.", file=sys.stderr)
            return 2
        args.box = args.box or (0.0, 0.0, 1.0, 1.0)
        if args.tiles == (1, 1) and args.box == (0, 0, 1, 1) and args.half == "none":
            print("Error: --tiles 1x1 is the whole page. Open the scan itself, or ask for more tiles, such as 2x2.", file=sys.stderr)
            return 2
    args.per_sheet = (6 if args.half == "both" else 12) if args.per_sheet is None else args.per_sheet
    args.width = 1000 if args.width is None else args.width
    if args.out is None or args.box is None:
        print("Error: --out and --box are required to build images.", file=sys.stderr)
        return 2
    if args.right_box and not args.spread:
        print("Error: --right-box needs --spread.", file=sys.stderr)
        return 2
    if args.spread and (args.half != "none" or args.step != 1 or args.first is not None or args.last is not None):
        print("Error: --spread takes whole frames. Leave out --half, --step, --first and --last.", file=sys.stderr)
        return 2
    if args.spread and args.spread[0] == args.spread[1]:
        print("Error: --spread needs two different frames.", file=sys.stderr)
        return 2

    if args.right_box and abs((args.right_box[3] - args.right_box[1]) - (args.box[3] - args.box[1])) > 1e-6:
        print("Error: give --box and --right-box the same height, or the rows will not line up.", file=sys.stderr)
        return 2

    try:
        import PIL  # noqa: F401
    except ImportError:
        print(pillow_advice(__file__), file=sys.stderr)
        return 2

    if args.per_sheet < 1 or args.width < 50 or args.step < 1:
        print("Error: --per-sheet >= 1, --width >= 50, and --step >= 1 required", file=sys.stderr)
        return 2

    out_dir = args.out.expanduser()
    try:
        if directory.resolve() == out_dir.resolve():
            raise ValueError("Choose an output folder separate from the source scans.")
        if args.spread:
            from PIL import Image

            pair = [select_frames(directory, num, num) for num in args.spread]
            for num, found in zip(args.spread, pair):
                if not found:
                    raise ValueError(f"no image for frame {num}.{explain_no_frames(directory)}")
            out_dir.mkdir(parents=True, exist_ok=True)
            try:
                print(build_spread(pair[0][0], pair[1][0], args.box, args.right_box or args.box,
                                   args.rotate, args.width, args.contrast, out_dir,
                                   "spread-" if args.prefix is None else args.prefix))
            except Image.DecompressionBombError as exc:
                raise ValueError(exc) from exc
            return 0
        skipped: list[Path] = []
        present = select_frames(directory, args.first, args.last, skipped)
        frames = sampled = present[::args.step]
        for p in skipped:
            print(f"Skipped image without frame number: {p}", file=sys.stderr)
        if not frames:
            print(f"Error: no frames found in the requested range.{explain_no_frames(directory)}", file=sys.stderr)
            return 1
        for advice in name_advice([p.name for p in skipped]):
            print(advice, file=sys.stderr)
        damaged = {} if args.tiles else damaged_frames(frames, args.per_sheet)
        frames = [p for p in frames if p not in damaged]
        if damaged:
            print(left_out(damaged), file=sys.stderr)
        out_dir.mkdir(parents=True, exist_ok=True)
        sides: Counter = Counter()
        upright: list[int] = []
        shrinks: dict[int, float] = {}
        small: list[int] = []
        if args.tiles:
            sizes = build_tiles(frames, args.box, args.half, args.rotate, args.contrast, args.tiles, out_dir,
                                "tile-" if args.prefix is None else args.prefix, sides, upright)
        else:
            broken: dict[Path, str] = {}

            def show_sheet(target: Path, shown: list[Path]) -> None:
                print(target, flush=True)
                labels = log_labels([frame_token(p) for p in shown])
                if args.step == 1 and "," in labels:
                    print(f"Labels for scan_log.py --image, one save each: {labels}", file=sys.stderr)

            try:
                written = build_sheets(
                    frames, args.box, args.half, args.rotate, args.width, args.contrast,
                    args.per_sheet, out_dir, "strip-" if args.prefix is None else args.prefix,
                    on_sheet=show_sheet, sides=sides, upright=upright, shrinks=shrinks, small=small, broken=broken,
                )
            finally:  # Name them also when a later frame stops the run.
                if broken and len(frames) > 1:
                    print(left_out(broken), file=sys.stderr)
            damaged.update(broken)
            frames = [p for p in frames if p not in broken]
    except MontageFailure as exc:
        if gaps := missing_note(present, frames, args):
            print(gaps, file=sys.stderr)
        src = f" (source: {exc.failed_source})" if exc.failed_source else ""
        advice = frame_advice(exc.failed_source, exc.__cause__) if exc.failed_source else "Fix the issue"
        print(
            f"Error: {exc}{src}. {advice} and resume with --first {exc.next_frame}",
            file=sys.stderr,
        )
        return 2
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if gaps := missing_note(present, frames, args):
        print(gaps, file=sys.stderr)
    stamped = all(STAMP_TOKEN.fullmatch(frame_token(p) or "") for p in frames)
    if args.step != 1 and not stamped and (shifts := step_shifts([frame_number(p) for p in present], args.step)):
        print(shifts, file=sys.stderr)
    if len(present) % args.step and present[-1] != sampled[-1]:
        print(f"The last group is shorter than --step {args.step}. The last sampled frame is {frame_number(sampled[-1])}, "
              f"and the last frame is {frame_number(present[-1])}. Open the frames after {frame_number(sampled[-1])}, "
              "or sample them in another run.", file=sys.stderr)
    if unread := unread_scans(directory, args.first, args.last, {frame_number(p) for p in present}):
        print(unread, file=sys.stderr)
    if upright:
        print(f"--half {args.half} cut frames that are not wider than high: {list_ranges(upright)}. If they show single pages, "
              "run them again with --half none or auto, a box measured on the whole page, and another --prefix.", file=sys.stderr)
    if args.half == "auto" and (left := sides["right"]):
        portrait = " Leave portrait frames out of that run, because it cuts them too." if sides["full"] else ""
        print(f"--half auto leaves out {left} left page{'s' if left > 1 else ''}. "
              f"To see {'them' if left > 1 else 'it'}, run again with --half left and another --prefix, such as left-.{portrait}",
              file=sys.stderr)
    if args.tiles:
        for note in tile_advice(sizes, args.tiles, args.box):
            print(note, file=sys.stderr)
        print("Each printed line gives a tile and its box on the whole upright page, for artifact-region.csv."
              f"{f' Enter {args.rotate} as rotation.' if args.rotate else ''}", file=sys.stderr)
        print(f"Frames: {len(frames)}; tiles: {len(frames) * args.tiles[0] * args.tiles[1]}", file=sys.stderr)
        return 0
    halves = [f"for the {side} half: {whole_page_box(args.box, side)}" for side in ("left", "right") if sides[side]]
    if halves and args.box != (0, 0, 1, 1):  # A strip of the whole half marks no entry.
        print(f"Box on the whole page for artifact-region.csv, {'; '.join(halves)}."
              f"{' Full frames keep the --box values.' if sides['full'] else ''}", file=sys.stderr)
    for note in (shrink_note(shrinks, args.width), small_note(small)):
        if note:
            print(note, file=sys.stderr)
    print(f"Frames: {len(frames)}; sheets: {len(written)}", file=sys.stderr)
    return 1 if damaged else 0


if __name__ == "__main__":
    sys.exit(main())
