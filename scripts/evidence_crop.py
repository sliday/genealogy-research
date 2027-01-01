#!/usr/bin/env python3
"""Cut marked regions out of local scans and keep each crop tied to its source.

Reads artifact-region.csv in a case folder. For each region, saves:
  crops/REGION.png       the box plus a margin, at full resolution
  crops/REGION-page.jpg  the whole page with the box outlined
  crops/REGION.json      artifact, locator, scan path from the case folder, SHA-256 and pixel box.
                         For a scan outside the case folder, the file name alone.
                         Login values in the locator and source link become [hidden].

Boxes hold fractions of the upright image (after EXIF rotation, then `rotation`):
x0,y0,x1,y1 from the upper left. Originals stay unchanged. Existing crops stay
unless you pass --replace. A TIFF with several pages needs one file per cited page.
A crop that may be too small to read, such as one from a thumbnail, is saved with a warning.
So is a crop of a whole page, because it marks no entry.
Requires Pillow. Without it, the script prints the install steps.

Usage:
  python3 scripts/evidence_crop.py --case-dir ~/family-cases/my-case
  python3 scripts/evidence_crop.py --case-dir ~/family-cases/my-case --region X-0001 --replace
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_audit import EXPORTED_RE, MULTIPAGE_RE, OPTIONAL_COLUMNS, REQUIRED_COLUMNS, ROTATIONS, SHA256_RE, case_path, duplicate_ids, names_other_file, no_registers, note_image, parse_region_box, read_csv, tool_command  # noqa: E402
from gedcom_check import _clean_url  # noqa: E402
from scan_montage import THUMBNAIL_SIDE, on_white, pillow_advice, tiff_pages, to_gray  # noqa: E402

REGISTER = "artifact-region.csv"
PAGE_SIZE = 1600
WHOLE_PAGE = 0.9  # The part of a page above which a box marks no entry.
LOW_CROP = 40  # Pixels. A line of script needs about this height.
EXPORT_GUIDE = 'See "Export one page of a PDF or TIFF" in references/unindexed-scans-and-paleography.md.'


def load_rows(case_dir: Path) -> tuple[list[dict[str, str]], dict[str, dict[str, str]]]:
    rows, errors = read_csv(case_dir / REGISTER, OPTIONAL_COLUMNS[REGISTER])
    if not (case_dir / REGISTER).exists():
        if not any((case_dir / name).exists() for name in REQUIRED_COLUMNS):
            raise ValueError(no_registers(case_dir))
        errors = [f"{REGISTER} is missing. To add an empty one, run {tool_command('evidence_audit.py', case_dir, '--init')}. "
                  "It keeps your other files. Then add one row for each region"]
    artifacts, artifact_errors = read_csv(case_dir / "artifact-register.csv", {"artifact_id"})
    errors += artifact_errors
    for name, table, field in ((REGISTER, rows, "region_id"), ("artifact-register.csv", artifacts, "artifact_id")):
        if duplicates := duplicate_ids(table, field):
            errors.append(f"{name}: duplicate IDs: {', '.join(duplicates)}")
    by_name: dict[str, set[str]] = {}
    for row in rows:
        by_name.setdefault(row.get("region_id", "").casefold(), set()).add(row.get("region_id", ""))
    for same in by_name.values():
        if len(same) > 1:
            errors.append(f"{REGISTER}: region IDs differ only in letter case: {', '.join(sorted(same))}. "
                          "Their crops share one file name on Mac and Windows disks. Rename all but one")
    if errors:
        raise ValueError("; ".join(errors))
    return rows, {row["artifact_id"]: row for row in artifacts}


def open_advice(source: Path, exc: Exception) -> str:
    """Give one next step for a file that Pillow cannot open or read."""
    with source.open("rb") as handle:
        head = handle.read(12)
    suffix = source.suffix.lower()
    if suffix in {".pdf", ".djvu"} or head.startswith(b"%PDF"):
        advice = "Export the cited page to its own PNG or JPEG file and set image_path to it."
        return advice if suffix == ".djvu" else f"{advice} {EXPORT_GUIDE}"
    if suffix in {".heic", ".heif", ".avif"} or head[4:8] == b"ftyp":
        return "Save it as JPEG or PNG and set image_path to the new file."
    if "cannot identify" in str(exc):
        return "It may be damaged or no image. Download or copy the scan again."
    return f"It may be cut or damaged ({exc}). Download or copy the scan again."


def matches_artifact(case_dir: Path, artifact: dict[str, str], digest: str) -> bool | None:
    """Compare a scan with the stored SHA-256. Return None if that is no hash or describes the imported search record."""
    recorded = artifact.get("sha256", "").lower()
    if digest == recorded:
        return True
    if not SHA256_RE.fullmatch(recorded):
        return None
    if snapshot := re.search(r"(?:^|;)\s*snapshot=([^;]+)", artifact.get("access_notes", "")):
        try:
            if hashlib.sha256(case_path(case_dir, snapshot[1].strip()).read_bytes()).hexdigest() == recorded:
                return None
        except (OSError, ValueError):
            pass  # Without the record, the hash may describe the scan.
    return False


def is_changed_scan(case_dir: Path, artifact: dict[str, str], row: dict[str, str], digest: str) -> bool:
    """Tell whether a scan that differs from the stored SHA-256 needs a check. A page exported from a PDF or TIFF has its own hash."""
    source = re.split(r"[/\\]", re.split(r"[?#]", artifact.get("source_url_or_path", ""))[0])[-1]
    same_file = source == re.split(r"[/\\]", row["image_path"])[-1]
    # The notes 'scan=PATH' and 'snapshot=PATH' name the file that the hash describes, not an export.
    artifact = {**artifact, "access_notes": re.sub(r"(?:^|;)\s*(?:scan|snapshot)=[^;]*", "", artifact.get("access_notes", ""))}
    return names_other_file(artifact, row, digest, case_dir) or same_file and not EXPORTED_RE.search(row.get("notes", ""))


def shown_artifact(case_dir: Path, artifacts: dict[str, dict[str, str]], row: dict[str, str], digest: str) -> str:
    """Name the only other artifact that a cropped scan fits, if the cited one does not fit. Return '' in doubt."""
    def place(text: str) -> str:
        return os.path.normpath(case_path(case_dir, text)) if text and "://" not in text else ""

    def fits(artifact: dict[str, str]) -> bool:
        recorded = artifact.get("sha256", "").lower()
        if SHA256_RE.fullmatch(recorded):
            return recorded == digest
        source = artifact.get("source_url_or_path", "")
        return source.endswith(name) and place(source) == image

    image = place(row["image_path"])
    name = re.split(r"[/\\]", row["image_path"])[-1]
    cited = artifacts[row["artifact_id"]]
    source = cited.get("source_url_or_path", "")
    notes = " ".join((row.get("notes", ""), cited.get("access_notes", ""), cited.get("reliability_notes", "")))
    if not image or fits(cited) or MULTIPAGE_RE.search(source) or EXPORTED_RE.search(notes) or re.search(rf"(?<![\w.-]){re.escape(name)}(?!\w)", notes):
        return ""
    if not SHA256_RE.fullmatch(cited.get("sha256", "").lower()):
        # Without a hash, only another local path speaks against the cited artifact. A second copy of the scan does not.
        if not place(source):
            return ""
        try:
            if hashlib.sha256(Path(place(source)).read_bytes()).hexdigest() == digest:
                return ""
        except OSError:
            pass
    found = [key for key, artifact in artifacts.items() if key != row["artifact_id"] and fits(artifact)]
    return found[0] if len(found) == 1 and re.fullmatch(r"\w[\w.-]{0,39}", found[0]) else ""


def is_small(page: tuple[int, int], crop: tuple[int, int]) -> bool:
    """Tell whether a crop may be too small to read. A small scan of one entry or card, shown nearly whole, is no thumbnail of a page."""
    return (crop[1] < LOW_CROP or max(page) <= THUMBNAIL_SIDE) and 2 * crop[0] * crop[1] < page[0] * page[1]


def small_warnings(small: dict[tuple[str, tuple[int, int]], list[str]]) -> list[str]:
    """Give one warning for all small crops of one scan."""
    return [f"Warning: {', '.join(crops)}: " + (
        f"the scan has only {width} x {height} pixels, so the writing may be too small to read. "
        "If this is a thumbnail, save the full-size scan, set image_path to it and run again with --replace."
        if max(width, height) <= THUMBNAIL_SIDE else
        "the crop is very low, so it may cut the writing. Widen the box in artifact-region.csv and run again with --replace.")
        for (_, (width, height)), crops in small.items()]


def crop_region(
    case_dir: Path, row: dict[str, str], artifacts: dict[str, dict[str, str]],
    margin: float = 0.03, replace: bool = False, small: dict[tuple[str, tuple[int, int]], list[str]] | None = None,
    whole: list[str] | None = None,
) -> Path:
    from PIL import Image, ImageDraw, ImageOps

    region, artifact_id = row["region_id"], row["artifact_id"]
    if not re.fullmatch(r"\w[\w.-]*", region):
        raise ValueError("region_id must use letters, digits, dots, hyphens or underscores")
    if artifact_id not in artifacts:
        raise ValueError(f"unknown artifact_id {artifact_id or '(blank)'}")
    x0, y0, x1, y1 = box = parse_region_box(row["box"])
    if row.get("rotation", "") not in ROTATIONS:
        raise ValueError("rotation must be 0, 90, -90 or 180")
    rotation = int(row.get("rotation") or 0)
    source = case_path(case_dir, row["image_path"])
    if not row["image_path"]:
        raise ValueError("image_path is blank. Enter the path of the scan from the case folder")
    if not source.is_file():
        raise ValueError(f"image_path does not point to a local scan: {row['image_path']}. Folder searched: {source.parent}")

    out = case_dir / "crops"
    crop_path, page_path, note_path = (out / f"{region}{end}" for end in (".png", "-page.jpg", ".json"))
    for target in (crop_path, page_path, note_path):
        if target.is_symlink() or (target.exists() and (not replace or target.samefile(source))):
            raise ValueError(f"{target.name} already exists. Use --replace for a changed region.")

    try:
        if (pages := tiff_pages(source)) > 1:
            raise ValueError(f"{source.name} holds {pages} pages. Export the cited page to its own file and set image_path to it. "
                             f"{EXPORT_GUIDE}")
        with Image.open(source) as opened:
            page = ImageOps.exif_transpose(opened)
            if page.mode.startswith("I"):
                page = to_gray(page)
            page = on_white(page).convert("RGB")
    except (OSError, SyntaxError) as exc:  # Pillow raises SyntaxError for some broken PNG files.
        if getattr(exc, "errno", None):
            raise
        raise ValueError(f"cannot open {row['image_path']}. {open_advice(source, exc)}") from exc
    if rotation:
        page = page.rotate(rotation, expand=True)
    width, height = page.size
    marked = (math.floor(x0 * width), math.floor(y0 * height), math.ceil(x1 * width), math.ceil(y1 * height))
    pad_x, pad_y = round(margin * width), round(margin * height)
    cut = (max(0, marked[0] - pad_x), max(0, marked[1] - pad_y),
           min(width, marked[2] + pad_x), min(height, marked[3] + pad_y))
    crop = page.crop(cut)

    scale = min(1.0, PAGE_SIZE / max(page.size))
    overview = page.resize((max(1, round(width * scale)), max(1, round(height * scale))))
    ImageDraw.Draw(overview).rectangle([round(v * scale) for v in marked], outline=(200, 30, 30), width=4)

    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    note = {
        "region_id": region, "artifact_id": artifact_id, "locator": _clean_url(row.get("locator", "")),
        "archival_reference": _clean_url(artifacts[artifact_id].get("archival_reference", "")),
        "source_url_or_path": _clean_url(artifacts[artifact_id].get("source_url_or_path", "")),
        "image_path": note_image(case_dir, row["image_path"]), "image_sha256": digest,
        "matches_artifact_sha256": matches_artifact(case_dir, artifacts[artifact_id], digest),
        "image_size": [width, height], "rotation": rotation, "box": list(box),
        "box_pixels": list(marked), "crop_pixels": list(cut),
    }
    out.mkdir(exist_ok=True)
    crop.save(crop_path)
    overview.info.clear()  # Pillow copies the comment of the source into a new JPEG.
    overview.save(page_path, quality=85)
    note_path.write_text(json.dumps(note, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if small is not None and is_small(page.size, crop.size):
        small.setdefault((digest, page.size), []).append(f"{region} ({crop.width} x {crop.height} pixels)")
    # A small scan can be one entry that someone cut out already.
    if whole is not None and max(page.size) > THUMBNAIL_SIDE and (x1 - x0) * (y1 - y0) > WHOLE_PAGE:
        whole.append(region)
    kept = case_dir / note["image_path"]
    if not (kept.exists() and kept.samefile(source)):
        print(f"Warning: {region}: the scan lies outside the case folder, so the crop note holds its file name alone. "
              "Copy the scan into the case and set image_path to the copy.", file=sys.stderr)
    shown = "" if note["matches_artifact_sha256"] else shown_artifact(case_dir, artifacts, row, digest)
    if note["matches_artifact_sha256"] is False and is_changed_scan(case_dir, artifacts[artifact_id], row, digest):
        print(f"Warning: {region}: the scan does not match the sha256 of {artifact_id}. "
              f"{f'It matches {shown}. ' if shown else ''}"
              "Check that image_path is that artifact or a page exported from it.", file=sys.stderr)
    elif shown:
        print(f"Warning: {region}: image_path is the scan of {shown}, but the region cites {artifact_id}. "
              "Check artifact_id and image_path in artifact-region.csv.", file=sys.stderr)
    return crop_path


def case_folder(value: str) -> Path:
    # Path("") is the current folder, so an unset $CASE would write crops there.
    if not value.strip():
        raise argparse.ArgumentTypeError("The case folder is blank. Set the path, such as ~/family-cases/my-case. "
                                         "Use . for the current folder.")
    return Path(value)


def main(argv: list[str] | None = None) -> int:
    # Escape letters that a legacy console cannot print.
    if hasattr(sys.stdout, "reconfigure") and sys.stdout.errors == "strict":
        sys.stdout.reconfigure(errors="backslashreplace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--case-dir", required=True, type=case_folder, help="Case folder with artifact-region.csv")
    ap.add_argument("--region", action="append", help="Region ID to cut (repeatable; default: all)")
    ap.add_argument("--margin", type=float, default=0.03, help="Margin as a fraction of the page (default: 0.03)")
    ap.add_argument("--replace", action="store_true", help="Replace saved crops after you change a region")
    args = ap.parse_args(argv)
    if not 0 <= args.margin <= 0.5:
        print("Error: --margin must be between 0 and 0.5.", file=sys.stderr)
        return 2
    try:
        from PIL import Image
    except ImportError:
        print(pillow_advice(__file__), file=sys.stderr)
        return 2

    case_dir = args.case_dir.expanduser().resolve()
    if not case_dir.is_dir():
        print(f"Error: case directory not found: {case_dir}", file=sys.stderr)
        return 2
    try:
        rows, artifacts = load_rows(case_dir)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if args.region:
        missing = sorted(set(args.region) - {row["region_id"] for row in rows})
        if missing:
            print(f"Error: unknown region: {', '.join(missing)}{'' if rows else f'. {REGISTER} has no regions'}", file=sys.stderr)
            return 2
        rows = [row for row in rows if row["region_id"] in args.region]

    if not rows:
        print(f"Crops: 0; failed: 0. {REGISTER} has no regions. Add one row for each region that you want to cut.", file=sys.stderr)
        return 0
    failed = 0
    small: dict[tuple[str, tuple[int, int]], list[str]] = {}
    whole: list[str] = []
    for row in rows:
        try:
            saved = crop_region(case_dir, row, artifacts, args.margin, args.replace, small, whole)
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            failed += 1
            print(f"Error: {row['region_id'] or '<no ID>'}: {exc}", file=sys.stderr)
        else:
            print(saved)
    for warning in small_warnings(small):
        print(warning, file=sys.stderr)
    if whole:
        print(f"Warning: {', '.join(whole)}: the box covers the whole page, so it marks no entry, and the page can show other families too. "
              "Set the box around the entry in artifact-region.csv and run again with --replace. Keep it if the sheet or card holds this entry alone.",
              file=sys.stderr)
    print(f"Crops: {len(rows) - failed}; failed: {failed}. Open each crop and its page view before use.", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
