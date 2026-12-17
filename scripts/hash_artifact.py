#!/usr/bin/env python3
"""Compute SHA-256 checksums and verify basic magic bytes of saved artifacts.

Stdlib only. Helps preserve provenance for downloaded scans, PDFs, exports,
and photos—and catches silent failures where an archive returned an HTML login,
CAPTCHA, or error page saved under an image/PDF filename.

Usage:
  python3 scripts/hash_artifact.py sources/birth-1879.jpg
  python3 scripts/hash_artifact.py sources/*.jpg --json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

SIGNATURES: list[tuple[bytes, str]] = [
    (b"\xff\xd8\xff", "jpeg"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"%PDF-", "pdf"),
    (b"II*\x00", "tiff"),
    (b"MM\x00*", "tiff"),
    (b"GIF87a", "gif"),
    (b"GIF89a", "gif"),
    (b"PK\x03\x04", "zip/docx"),
    (b"PK\x05\x06", "zip/docx"),
    (b"\x1f\x8b", "gzip"),
]
EXT_GROUPS = {
    ".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".pdf": "pdf",
    ".tif": "tiff", ".tiff": "tiff", ".gif": "gif", ".webp": "webp",
    ".zip": "zip/docx", ".docx": "zip/docx", ".xlsx": "zip/docx",
    ".heic": "heif", ".heif": "heif", ".avif": "heif", ".svg": "svg",
}
HTML_START = re.compile(rb"\s*<(?:!doctype\s+html|html|head|body)(?=[\s>])", re.I)


def detect_kind(header: bytes) -> str:
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "webp"
    if len(header) >= 12 and header[4:8] == b"ftyp" and header[8:12] in {
        b"heic", b"heix", b"hevc", b"mif1", b"msf1", b"avif", b"avis",
    }:
        return "heif"
    for sig, label in SIGNATURES:
        if header.startswith(sig):
            return label
    lead = header.lstrip().lower()
    if lead.startswith(b"<svg") or (lead.startswith(b"<?xml") and b"<svg" in lead[:256]):
        return "svg"
    if lead.startswith(b"<?xml") or HTML_START.match(lead):
        return "html/xml"
    return "other"


def inspect_file(path: Path) -> dict:
    h = hashlib.sha256()
    size = 0
    header = b""
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            if not header:
                header = chunk[:512]
            h.update(chunk)
            size += len(chunk)
    detected = detect_kind(header)
    suffix = path.suffix.lower()
    expected = EXT_GROUPS.get(suffix)
    warning = None
    if size == 0:
        warning = "file is empty (0 bytes)"
    elif expected and detected != expected:
        warning = f"extension {suffix} expects {expected}, but bytes look like {detected}"
    elif suffix in {".csv", ".tsv", ".json", ".xml"} and HTML_START.match(header):
        warning = f"The {suffix} file starts with HTML. Check the export for a login or error page."
    return {
        "file": str(path),
        "size_bytes": size,
        "sha256": h.hexdigest(),
        "detected_type": detected,
        "warning": warning,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("files", nargs="+", type=Path, help="Artifact file(s) to hash and check")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args(argv)

    records: list[dict] = []
    first_path: dict[str, str] = {}
    exit_code = 0
    for raw_path in args.files:
        path = raw_path.expanduser()
        try:
            if not path.is_file():
                raise FileNotFoundError("file not found")
            rec = inspect_file(path)
        except OSError as exc:
            print(f"Error: {path}: {exc.strerror or exc}", file=sys.stderr)
            exit_code = 2
            continue
        if rec["size_bytes"]:
            first = first_path.setdefault(rec["sha256"], rec["file"])
            if first != rec["file"]:
                rec["duplicate_of"] = first
        records.append(rec)
        if rec["warning"]:
            exit_code = max(exit_code, 1)

    if args.json:
        print(json.dumps(records[0] if len(records) == 1 else records, indent=2, ensure_ascii=False))
    else:
        for rec in records:
            line = f"{rec['sha256']}  {rec['size_bytes']}B  [{rec['detected_type']}]  {rec['file']}"
            print(line)
            if "duplicate_of" in rec:
                print(f"  Same bytes as {rec['duplicate_of']}")
            if rec["warning"]:
                print(f"  WARNING: {rec['warning']}", file=sys.stderr)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
