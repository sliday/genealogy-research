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
    (b"RIFF", "riff/webp"),
    (b"PK\x03\x04", "zip/docx"),
]
EXT_GROUPS = {
    ".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".pdf": "pdf",
    ".tif": "tiff", ".tiff": "tiff", ".gif": "gif", ".webp": "riff/webp",
}


def detect_kind(header: bytes) -> str:
    for sig, label in SIGNATURES:
        if header.startswith(sig):
            return label
    lead = header.lstrip().lower()
    if lead.startswith((b"<!doctype html", b"<html", b"<head", b"<body", b"<?xml")):
        return "html/xml"
    return "other"


def inspect_file(path: Path) -> dict:
    h = hashlib.sha256()
    size = 0
    header = b""
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            if not header:
                header = chunk[:64]
            h.update(chunk)
            size += len(chunk)
    detected = detect_kind(header)
    expected = EXT_GROUPS.get(path.suffix.lower())
    warning = None
    if size == 0:
        warning = "file is empty (0 bytes)"
    elif expected and detected != expected:
        warning = f"extension {path.suffix.lower()} expects {expected}, but bytes look like {detected}"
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
    exit_code = 0
    for raw_path in args.files:
        path = raw_path.expanduser()
        if not path.is_file():
            print(f"Error: file not found: {path}", file=sys.stderr)
            exit_code = 2
            continue
        rec = inspect_file(path)
        records.append(rec)
        if rec["warning"]:
            exit_code = max(exit_code, 1)

    if args.json:
        print(json.dumps(records[0] if len(records) == 1 else records, indent=2, ensure_ascii=False))
    else:
        for rec in records:
            line = f"{rec['sha256']}  {rec['size_bytes']}B  [{rec['detected_type']}]  {rec['file']}"
            print(line)
            if rec["warning"]:
                print(f"  WARNING: {rec['warning']}", file=sys.stderr)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
