#!/usr/bin/env python3
"""Build labeled column-strip contact sheets from uniform archival scans.

Crops the same fractional box (e.g., parents column in a metric book or
head-of-household line in census cards) from each numbered frame, optionally
rotates and boosts contrast, labels each strip with its frame number, and
stacks N frames per JPEG sheet for fast visual triage.

Requires Pillow (`pip install pillow`). Never overwrites originals or existing
output strips. Always inspect candidate frames at full resolution before
transcribing.

Usage:
  python3 scripts/scan_montage.py scans/ --out strips/ --box 0.05,0.10,0.95,0.28 --half auto --contrast 1.3
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}


def frame_token(path: Path) -> str | None:
    match = re.search(r"(\d+)(?!.*\d)", path.stem)
    return match[1] if match else None


def frame_number(path: Path) -> int | None:
    token = frame_token(path)
    return int(token) if token is not None else None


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
        if not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES:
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
            raise ValueError(f"duplicate frame {num}: {frames[num].name} and {path.name}")
        frames[num] = path
    return [frames[n] for n in sorted(frames)[::step]]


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


def make_strip(
    path: Path,
    box: tuple[float, float, float, float],
    half: str,
    rotate: int,
    width: int,
    contrast: float,
):
    from PIL import Image, ImageEnhance, ImageOps

    with Image.open(path) as source:
        img = ImageOps.exif_transpose(source).convert("L")
    w, h = img.size
    if half == "auto":
        half = "right" if w > h else "none"
    if half == "right":
        img = img.crop((w // 2, 0, w, h))
    elif half == "left":
        img = img.crop((0, 0, w // 2, h))
    if rotate:
        img = img.rotate(rotate, expand=True)
    w, h = img.size
    x0, y0, x1, y1 = box
    px = (int(w * x0), int(h * y0), int(w * x1), int(h * y1))
    if px[2] <= px[0] or px[3] <= px[1]:
        raise ValueError(f"crop region is empty after rounding: {path.name}")
    strip = img.crop(px)
    if contrast != 1.0:
        strip = ImageEnhance.Contrast(strip).enhance(contrast)
    height = max(1, round(width * strip.size[1] / strip.size[0]))
    result = strip.resize((width, height))
    result.info["frame_side"] = "full" if half == "none" else half
    return result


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
) -> list[Path]:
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
            raise FileExistsError(f"output already exists (overwrite refused): {target}")

    font = ImageFont.load_default()
    tokens = {path: frame_token(path) for path in frames}
    label_width = max(70, max((font.getbbox(t)[2] + 10 for t in tokens.values() if t), default=0))
    written: list[Path] = []
    for chunk, target in zip(chunks, targets):
        current: Path | None = None
        try:
            rows = []
            for current in chunk:
                strip = make_strip(current, box, half, rotate, width, contrast)
                label = f"{tokens[current]}\n{strip.info['frame_side']}"
                row = Image.new("L", (label_width + width, max(36, strip.height + 4)), 255)
                row.paste(strip, (label_width, 0))
                ImageDraw.Draw(row).multiline_text((4, 3), label, font=font, fill=0, spacing=2)
                rows.append(row)
            current = None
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
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise MontageFailure(exc, frame_number(chunk[0]), current) from exc
        written.append(target)
        if on_sheet is not None:
            on_sheet(target)
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("directory", type=Path, help="Folder of scan images (frame number = last integer in stem)")
    ap.add_argument("--out", required=True, type=Path, help="Output directory for contact-strip JPEGs")
    ap.add_argument("--box", required=True, type=parse_box, help="Fractional crop box after rotation: x0,y0,x1,y1")
    ap.add_argument("--first", type=int, help="First frame number to include")
    ap.add_argument("--last", type=int, help="Last frame number to include")
    ap.add_argument("--step", type=int, default=1, help="Sample every Nth frame (default: 1; e.g., 2 for title sweeps)")
    ap.add_argument("--half", choices=["none", "left", "right", "auto"], default="none",
                    help="Half of spread to crop; 'auto' takes right half on landscape images")
    ap.add_argument("--rotate", type=int, choices=[0, 90, -90, 180], default=0, help="Rotation in degrees before crop")
    ap.add_argument("--per-sheet", type=int, default=12, help="Frames stacked per strip sheet (default: 12)")
    ap.add_argument("--width", type=int, default=1000, help="Strip width in pixels (default: 1000)")
    ap.add_argument("--contrast", type=float, default=1.0, help="Contrast multiplier (default: 1.0)")
    ap.add_argument("--prefix", default="strip-", help="Filename prefix for output sheets")
    args = ap.parse_args(argv)

    if not math.isfinite(args.contrast) or args.contrast <= 0:
        print("Error: use a finite --contrast value above zero.", file=sys.stderr)
        return 2
    if args.first is not None and args.last is not None and args.first > args.last:
        print("Error: --first must be less than or equal to --last.", file=sys.stderr)
        return 2

    try:
        import PIL  # noqa: F401
    except ImportError:
        print("Error: Pillow is required (`pip install pillow`)", file=sys.stderr)
        return 2

    directory = args.directory.expanduser()
    if not directory.is_dir():
        print(f"Error: directory not found: {directory}", file=sys.stderr)
        return 2
    if args.per_sheet < 1 or args.width < 50 or args.step < 1:
        print("Error: --per-sheet >= 1, --width >= 50, and --step >= 1 required", file=sys.stderr)
        return 2

    out_dir = args.out.expanduser()
    try:
        if directory.resolve() == out_dir.resolve():
            raise ValueError("Choose an output folder separate from the source scans.")
        skipped: list[Path] = []
        frames = select_frames(directory, args.first, args.last, skipped, step=args.step)
        for p in skipped:
            print(f"Skipped image without frame number: {p}", file=sys.stderr)
        if not frames:
            print("Error: no frames found in the requested range", file=sys.stderr)
            return 1
        out_dir.mkdir(parents=True, exist_ok=True)
        written = build_sheets(
            frames, args.box, args.half, args.rotate, args.width, args.contrast,
            args.per_sheet, out_dir, args.prefix,
            on_sheet=lambda target: print(target, flush=True),
        )
    except MontageFailure as exc:
        src = f" (source: {exc.failed_source})" if exc.failed_source else ""
        print(
            f"Error: {exc}{src}. Fix the issue and resume with --first {exc.next_frame}",
            file=sys.stderr,
        )
        return 2
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print(f"Frames: {len(frames)}; sheets: {len(written)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
