#!/usr/bin/env python3
"""Compute SHA-256 checksums and verify basic magic bytes of saved artifacts.

Stdlib only. Helps preserve provenance for downloaded scans, PDFs, exports,
and photos—and catches silent failures where an archive returned an HTML login,
CAPTCHA, or error page saved under another file extension, or where a JPEG, PNG
or PDF download stopped early.

Usage:
  python3 scripts/hash_artifact.py sources/birth-1879.jpg
  python3 scripts/hash_artifact.py sources/*.jpg --json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import mmap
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
    (b"\0\0\0\x0cjP  \r\n\x87\n", "jpeg2000"),
    (b"\xff\x4f\xff\x51", "jpeg2000"),
    (b"AT&TFORM", "djvu"),
]
EXT_GROUPS = {
    ".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".pdf": "pdf",
    ".tif": "tiff", ".tiff": "tiff", ".gif": "gif", ".webp": "webp",
    ".zip": "zip/docx", ".docx": "zip/docx", ".xlsx": "zip/docx",
    ".heic": "heif", ".heif": "heif", ".avif": "heif", ".svg": "svg",
}
# These extensions keep the more specific warning about a saved web page.
SCAN_GROUPS = {
    ".jfif": "jpeg", ".jp2": "jpeg2000", ".jpx": "jpeg2000", ".jpf": "jpeg2000", ".j2k": "jpeg2000",
    ".j2c": "jpeg2000", ".djvu": "djvu", ".djv": "djvu",
}
HTML_SUFFIXES = {".html", ".htm", ".xhtml", ".xht", ".shtml", ".mhtml", ".mht", ".hocr", ".php", ".asp", ".aspx", ".jsp"}
LEAD = rb"(?:\xef\xbb\xbf)?\s*(?:<!--(?:(?!-->).)*-->\s*)*"  # Byte order mark, then comments.
LEAD_IN = re.compile(LEAD, re.S)
# An XHTML page may start with an XML declaration.
HTML_START = re.compile(LEAD + rb"(?:<\?xml(?:(?!\?>).)*\?>\s*(?:<!--(?:(?!-->).)*-->\s*)*)*<(?:!doctype\s+html|html|head|body)(?=[\s>])", re.I | re.S)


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
    lead = header[LEAD_IN.match(header).end():].lower()
    if lead.startswith(b"<svg") or (lead.startswith(b"<?xml") and b"<svg" in lead[:256]):
        return "svg"
    if lead.startswith(b"<?xml") or HTML_START.match(lead):
        return "html/xml"
    return "other"


END_MARKERS = {"jpeg": b"\xff\xd9", "pdf": b"%%EOF"}


def missing_end(handle, kind: str) -> bool:
    """Report a JPEG, PNG or PDF without its end marker. Bytes after the marker are fine."""
    try:
        data = mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ)
    except (OSError, ValueError):  # Some network drives refuse this. Claim nothing then.
        return False
    with data:
        if kind == "png":
            at = 8
            while data[at + 4:at + 8] not in (b"IEND", b""):
                at += 12 + int.from_bytes(data[at:at + 4], "big")
            return at + 12 > len(data)
        if kind == "pdf":
            # A PDF saved for the web has an early end marker, but records its full length.
            web = re.search(rb"/Linearized\b[^>]*?/L\s+(\d+)", data[:1024])
            return data.rfind(END_MARKERS[kind]) < 0 or bool(web and len(data) < int(web[1]))
        # Skip the header segments, because a thumbnail there has its own end marker.
        start = 2
        while data[start:start + 1] == b"\xff" and data[start + 1:start + 2] != b"\xda":
            if data[start + 1:start + 2] == b"\xff":
                start += 1
            else:
                start += 2 + max(2, int.from_bytes(data[start + 2:start + 4], "big"))
        return data.rfind(END_MARKERS[kind], start) < 0


def inspect_file(path: Path) -> dict:
    h = hashlib.sha256()
    size = 0
    header = b""
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            if not header:
                header = chunk[:4096]
            h.update(chunk)
            size += len(chunk)
        detected = detect_kind(header)
        # A few bytes hold a signature alone, and their size already shows the problem.
        cut = detected in {"jpeg", "png", "pdf"} and size > 16 and missing_end(handle, detected)
    suffix = path.suffix.lower()
    expected = EXT_GROUPS.get(suffix) or SCAN_GROUPS.get(suffix)
    page = suffix and suffix not in HTML_SUFFIXES and HTML_START.match(header)
    warning = None
    if size == 0:
        warning = "file is empty (0 bytes)"
    elif expected and detected != expected and not (page and suffix in SCAN_GROUPS):
        warning = f"extension {suffix} expects {expected}, but bytes look like {detected}"
    elif page:
        warning = f"The {suffix} file starts with HTML. Check the export for a login or error page."
    elif cut:
        warning = f"The {detected} end marker is missing, so the download may be incomplete. Open the file to check."
    return {
        "file": str(path),
        "size_bytes": size,
        "sha256": h.hexdigest(),
        "detected_type": detected,
        "warning": warning,
    }


def main(argv: list[str] | None = None) -> int:
    # Escape letters that a legacy console cannot print.
    if hasattr(sys.stdout, "reconfigure") and sys.stdout.errors == "strict":
        sys.stdout.reconfigure(errors="backslashreplace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("files", nargs="+", type=Path, help="Artifact file(s) to hash and check")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args(argv)

    records: list[dict] = []
    first_path: dict[str, str] = {}
    inspected: dict[tuple[Path, str], dict] = {}
    exit_code = 0
    for raw_path in args.files:
        path = raw_path.expanduser()
        try:
            if not path.is_file():
                raise FileNotFoundError("file not found")
            key = (path.resolve(), path.suffix.lower())
            if key in inspected:
                records.append({**inspected[key], "file": str(path)})
                continue
            rec = inspected[key] = inspect_file(path)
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
        shown = records[0] if records and len(args.files) == 1 else records
        text = json.dumps(shown, indent=2, ensure_ascii=False)
        try:
            text.encode(getattr(sys.stdout, "encoding", None) or "utf-8")
        except UnicodeEncodeError:  # Console escapes such as \U0001f600 are not valid JSON.
            text = json.dumps(shown, indent=2)
        print(text)
    else:
        for rec in records:
            line = f"{rec['sha256']}  {rec['size_bytes']}B  [{rec['detected_type']}]  {rec['file']}"
            print(line)
            if "duplicate_of" in rec:
                print(f"  Same bytes as {rec['duplicate_of']}")
            if rec["warning"]:
                print(f"  WARNING: {rec['file']}: {rec['warning']}", file=sys.stderr)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
