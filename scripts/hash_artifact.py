#!/usr/bin/env python3
"""Compute SHA-256 checksums and verify basic magic bytes of saved artifacts.

Stdlib only. Helps preserve provenance for downloaded scans, PDFs, exports,
and photos—and catches silent failures where an archive returned an HTML login,
CAPTCHA, or error page saved under another file extension, or where a JPEG, PNG,
PDF, TIFF, WebP, HEIC, AVIF, M4A, MP4, WAV or ZIP file stopped early, or where the image data of a PNG file changed. Points out a text or JSON message
saved as a scan or a recording, a server error saved without an extension or as a tree or table, a file of zero bytes only, and names the right extension for an image, PDF or ZIP file.

Usage:
  python3 scripts/hash_artifact.py sources/birth-1879.jpg
  python3 scripts/hash_artifact.py sources/*.jpg --json
"""
from __future__ import annotations

import argparse
import codecs
import hashlib
import json
import mmap
import os
import re
import shlex
import struct
import sys
import zlib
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
    ".odt": "zip/docx", ".ods": "zip/docx", ".odp": "zip/docx", ".epub": "zip/docx", ".pptx": "zip/docx", ".bmp": "bmp",
}
RECORDING_SUFFIXES = set(".mp3 .m4a .wav .aac .ogg .oga .opus .flac .wma .amr .aif .aiff .caf .mp4 .m4v .mov .avi .mkv .webm .wmv .3gp .mpg .mpeg".split())
HTML_SUFFIXES = {".html", ".htm", ".xhtml", ".xht", ".shtml", ".mhtml", ".mht", ".hocr", ".php", ".asp", ".aspx", ".jsp"}
LEAD = rb"(?:\xef\xbb\xbf)?\s*(?:<!--(?:(?!-->).)*-->\s*)*"  # Byte order mark, then comments.
LEAD_IN = re.compile(LEAD, re.S)
# An XHTML page may start with an XML declaration.
HTML_START = re.compile(LEAD + rb"(?:<\?xml(?:(?!\?>).)*\?>\s*(?:<!--(?:(?!-->).)*-->\s*)*)*<(?:!doctype\s+html|html|head|body)(?=[\s>])", re.I | re.S)
# Object stores answer an expired link with a short XML file.
XML_ERROR = re.compile(LEAD + rb"(?:<\?xml(?:(?!\?>).)*\?>\s*)?<Error(?=[\s>])", re.S)
# A tree, a table or a page file never holds one JSON object with these keys alone.
REPLY_SUFFIXES = {"", ".ged", ".csv", ".tsv", ".json", ".xml"}
REPLY_KEYS = set("error errors message messages status statuscode code errorcode success ok timestamp time path type title detail details description "
                 "errordescription erroruri reason documentationurl help url requestid traceid instance method host hint data result request requesturi requesturl uri resource correlationid hostid server".split())
PAYLOAD_KEYS = {"data", "result"}
TEXT_KEYS = {"text", "transcript", "transcription", "content", "reading", "line", "name", "surname"}
# A page saved on purpose can hold a word such as Login in its menu, but not these requests.
LOGIN_PAGE = re.compile(r"please (?:log|sign) ?in\b|(?:log|sign) in to (?:continue|view|access)|access (?:is |was )?denied|permission denied|403 forbidden|"
                        r"zaloguj się,? (?:aby|żeby|by)\b|(?:odmowa|brak) dostępu|bitte (?:melden sie sich|loggen sie sich)|zugriff verweigert|"
                        r"доступ (?:запрещ[её]н|заборонено)|(?:пожалуйста|будь ласка),? (?:войдите|увійдіть)", re.I)


# The extension that fits each kind of file, for a scan saved under another one.
RIGHT_SUFFIX = {"jpeg": ".jpg", "png": ".png", "pdf": ".pdf", "tiff": ".tif", "gif": ".gif", "webp": ".webp",
                "jpeg2000": ".jp2", "heif": ".heic", "djvu": ".djvu", "bmp": ".bmp"}
CONTROL = re.compile(r"[\x00-\x08\x0b\x0e-\x1f\x7f]")


def detect_kind(header: bytes) -> str:
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "webp"
    if len(header) >= 12 and header[4:8] == b"ftyp" and header[8:12] in {
        b"heic", b"heix", b"hevc", b"mif1", b"msf1", b"avif", b"avis",
    }:
        return "heif"
    # Two letters are a weak sign, so also read the length of the second header.
    if header[:2] == b"BM" and int.from_bytes(header[14:18], "little") in {12, 16, 40, 52, 56, 64, 108, 124}:
        return "bmp"
    for sig, label in SIGNATURES:
        if header.startswith(sig):
            return label
    lead = header[LEAD_IN.match(header).end():].lower()
    if lead.startswith(b"<svg") or (lead.startswith(b"<?xml") and b"<svg" in lead[:256]):
        return "svg"
    if lead.startswith(b"<?xml") or HTML_START.match(lead):
        return "html/xml"
    return "other"


CUT_KINDS = {"jpeg", "png", "pdf", "tiff", "webp", "zip/docx", "heif"}
END_MARKERS = {"jpeg": b"\xff\xd9", "pdf": b"%%EOF"}
CUT_REASONS = {"tiff": "The tiff image data goes past the end of the file", "webp": "The webp file is shorter than its header says",
               "heif": "The photo file is shorter than its header says", "other": "The recording is shorter than its header says",
               "pdf part": "The pdf stops in a part after its first end marker"}
# A comment, or the start of an object, which a later part of a PDF begins with. The file can stop inside the word.
PDF_OBJECT = re.compile(rb"%[^\r\n]*|[0-9]{1,10}\s{1,9}[0-9]{1,5}\s{1,9}o(?:bj\b|b?\Z)")


def end_kind(header: bytes, detected: str) -> str:
    """Name the check for the end of a file. Recordings have one, although their type counts as other."""
    if detected == "other":
        return "heif" if header[4:8] == b"ftyp" else "wav" if header[:4] == b"RIFF" and header[8:12] == b"WAVE" else ""
    return detected if detected in CUT_KINDS else ""


def box_passes_end(data) -> bool:
    """Report a top-level box of an HEIC, AVIF, M4A or MP4 file that goes past the end of the file."""
    at = 0
    while at + 8 <= len(data):
        length = int.from_bytes(data[at:at + 4], "big")
        if not re.fullmatch(rb"[\w \xa9-]{4}", data[at + 4:at + 8]):  # Other bytes can follow the last box.
            return False
        if length == 1:
            if at + 16 > len(data):
                return True
            length = int.from_bytes(data[at + 8:at + 16], "big")
        if length < 8:  # Size 0 means to the end of the file. Other small sizes are damage of another kind.
            return False
        at += length
    return at > len(data)


def tiff_passes_end(data) -> bool:
    """Report a TIFF directory, strip or tile that goes past the end of the file."""
    size, order = len(data), "<" if data[:2] == b"II" else ">"
    todo, seen, budget = [struct.unpack_from(order + "I", data, 4)[0]], set(), size
    while todo:
        at = todo.pop()
        if not at or at in seen:
            continue
        seen.add(at)
        if at + 2 > size:
            return True
        count = struct.unpack_from(order + "H", data, at)[0]
        end = at + 2 + 12 * count
        if end > size:
            return True
        lists = {}
        budget -= 12 * count
        for entry in range(at + 2, end, 12):
            if budget < 0:  # Directories that overlap are damaged in another way. Claim nothing then.
                return False
            tag, kind, length = struct.unpack_from(order + "HHI", data, entry)
            # Strip offsets and lengths, tile offsets and lengths, and further directories.
            if tag not in {273, 279, 324, 325, 330} or kind not in {3, 4, 13}:
                continue
            width = 2 if kind == 3 else 4
            start = entry + 8 if width * length <= 4 else struct.unpack_from(order + "I", data, entry + 8)[0]
            if start + width * length > size:
                return True
            budget -= width * length
            lists[tag] = struct.unpack_from(f"{order}{length}{'H' if kind == 3 else 'I'}", data, start)
        for offsets, lengths in ((273, 279), (324, 325)):
            if any(a + b > size for a, b in zip(lists.get(offsets, ()), lists.get(lengths, ()))):
                return True
        todo += lists.get(330, ())
        if end + 4 <= size:
            todo.append(struct.unpack_from(order + "I", data, end)[0])
    return False


def missing_end(handle, kind: str) -> bool:
    """Report a file that stops before its end. Bytes after the end are fine."""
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
        if kind == "tiff":
            return tiff_passes_end(data)
        if kind == "webp":
            short = 8 + int.from_bytes(data[4:8], "little") - len(data)
            if short != 1:
                return short > 0
            # Some writers count a last padding byte that they leave out. It follows a chunk of odd length.
            at = 12
            while at < len(data):
                length = int.from_bytes(data[at + 4:at + 8], "little")
                at += 8 + length + length % 2
            return at != len(data) + 1 or not length % 2
        if kind == "wav":
            # A recorder that streams writes a size near the limit. Some programs count the 8 bytes of the header too.
            size = int.from_bytes(data[4:8], "little")
            if size >= 0x7FFFF000 or size + 8 <= len(data):
                return False
            at = 12
            while at < len(data):
                length = int.from_bytes(data[at + 4:at + 8], "little")
                at += 8 + length
                if at < len(data):
                    at += length % 2
            return at > len(data)
        if kind == "heif":
            return box_passes_end(data)
        if kind == "zip/docx":  # A comment of up to 65535 bytes can follow the 22 bytes of the end record.
            at = data.rfind(b"PK\x05\x06", max(0, len(data) - 65557))
            return at < 0 or at + 22 + int.from_bytes(data[at + 20:at + 22], "little") > len(data)
        if kind == "pdf":
            # A PDF saved for the web has an early end marker, but records its full length.
            web = re.search(rb"/Linearized\b[^>]*?/L\s+(\d+)", data[:1024])
            last = data.rfind(END_MARKERS[kind])
            if last < 0 or web and len(data) < int(web[1]):
                return True
            # Saved changes stand after the first end marker and end with their own.
            start = last + 5
            if data.find(b"obj", start) < 0:  # Faster than the pattern on a long tail of zeros.
                start = max(start, data.rfind(b"\n", start) + 1, data.rfind(b"\r", start) + 1)
                if len(data) - start > 40:
                    return False
            return any(match[0][:1] != b"%" for match in PDF_OBJECT.finditer(data, start))
        # Skip the header segments, because a thumbnail there has its own end marker.
        start = 2
        while data[start:start + 1] == b"\xff" and data[start + 1:start + 2] != b"\xda":
            if data[start + 1:start + 2] == b"\xff":
                start += 1
            else:
                start += 2 + max(2, int.from_bytes(data[start + 2:start + 4], "big"))
        return data.rfind(END_MARKERS[kind], start) < 0


def damaged_block(handle) -> int:
    """Return the number of the first PNG block of image data that does not fit its own checksum, or 0."""
    try:
        data = mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ)
    except (OSError, ValueError):
        return 0
    with data, memoryview(data) as view:
        at, number = 8, 0
        while (kind := data[at + 4:at + 8]) not in (b"IEND", b""):
            end = at + 8 + int.from_bytes(data[at:at + 4], "big")
            if kind == b"IDAT":
                number += 1
                total = 0
                for start in range(at + 4, end, 1 << 20):
                    total = zlib.crc32(view[start:min(start + (1 << 20), end)], total)
                if total != int.from_bytes(data[end:end + 4], "big"):
                    return number
            at = end + 4
    return 0


def _has_pdf_marker(handle) -> bool:
    with mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
        return data.find(END_MARKERS["pdf"]) >= 0


def _is_text(header: bytes, size: int) -> bool:
    """Tell whether a file starts like plain text. A letter can continue after the header."""
    try:
        text = codecs.getincrementaldecoder("utf-8-sig")().decode(header, final=size <= len(header))
    except UnicodeDecodeError:
        return False
    return bool(text.strip()) and not CONTROL.search(text) and "%PDF-" not in text[:1024]


def _mismatch_advice(path: Path, detected: str, header: bytes, size: int, cut: str, zeros: bool) -> str:
    """Give the next step for a file whose bytes do not fit its extension. Never repeat its text, which can hold a token."""
    if zeros:
        return "The file holds only zero bytes, as after an unfinished download or sync. Download it again."
    if detected in {"other", "html/xml"}:
        if path.suffix.lower() == ".svg" or not _is_text(header, size):
            return ""
        kind = "recording" if path.suffix.lower() in RECORDING_SUFFIXES else "scan"
        return f"The file holds text or JSON, such as an error message, and no {kind}. Download it again."
    if detected == "zip/docx":
        rename = "Rename the file with the extension that fits its content (.zip, .docx or .xlsx)"
    elif detected in RIGHT_SUFFIX:
        suffix = RIGHT_SUFFIX[detected]
        if header[8:12] in {b"avif", b"avis"}:
            suffix = ".avif"
        elif header.startswith(b"\xff\x4f"):
            suffix = ".j2k"
        target = path.with_suffix(suffix)
        rename = f"Rename the file to {target.name}"
        if os.path.lexists(target):
            number = 2
            while os.path.lexists(free := target.with_name(f"{path.stem}-{number}{suffix}")):
                number += 1
            rename = f"{target.name} exists already, so do not replace it. Rename the file to a new name, such as {free.name},"
    else:
        return ""
    if cut:
        return f"{_cut_warning(cut)} {rename} or download it again, and update its path in the register."
    return f"The content can be fine. {rename} and update its path in the register."


def _cut_warning(detected: str) -> str:
    if detected.startswith("png block"):
        return (f"The png image data is damaged: {detected[4:]} of the image data does not fit its checksum. The end of the file is there, so its size can look right. "
                "Get a fresh copy from the source and check that one.")
    reason = CUT_REASONS.get(detected, f"The {detected} end marker is missing")
    # A viewer then shows the older version without a warning.
    return f"{reason}, so the download may be incomplete. Open the file to check." + (
        " It can open and still lack later pages or changes, so compare its size with the source." if detected == "pdf part" else "")


def is_error_object(data: object) -> bool:
    """Tell whether JSON data is the error message of a server. A page or an export has fields of its own."""
    if not isinstance(data, dict):
        return False
    fields = {re.sub(r"[\W_]", "", key).lower(): value for key, value in data.items()}
    codes = [str(fields.get(key)) for key in ("status", "statuscode", "code")]
    failed = any(re.fullmatch("[45][0-9]{2}", code) for code in codes)
    explicit = any(isinstance(value, (str, list, dict)) and bool(value) or value is True or type(value) is int and value >= 400
                   for value in map(fields.get, ("error", "errors")))
    for key, value in fields.items():
        if isinstance(value, (list, dict)) and value and (key not in REPLY_KEYS or key in PAYLOAD_KEYS and not failed):
            return False
        # Beside an error, one unknown word is an ID of the request. Longer text can be a page.
        if isinstance(value, str) and value.strip() and key not in REPLY_KEYS and (not explicit or key in TEXT_KEYS or re.search(r"\s", value.strip())):
            return False
    if explicit:
        return True
    # "error": false or null says that the request worked, unless a status says otherwise.
    success = not failed and bool({"error", "errors"} & fields.keys()) or fields.get("success") is True or fields.get("ok") is True or any(re.fullmatch("2[0-9]{2}|ok|success", code, re.I) for code in codes)
    return isinstance(fields.get("message"), str) and bool(fields["message"].strip()) and not success


def is_error_reply(data: bytes) -> bool:
    """Tell whether a whole file is a short error message in JSON or XML."""
    if XML_ERROR.match(data[:4096]):
        return True
    try:
        text = data.decode("utf-8-sig")
        return text.lstrip()[:1] == "{" and is_error_object(json.loads(text))
    except (ValueError, RecursionError):
        return False


def inspect_file(path: Path) -> dict:
    h = hashlib.sha256()
    size = 0
    header = b""
    zeros = True
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            if not header:
                header = chunk[:4096]
            h.update(chunk)
            size += len(chunk)
            zeros = zeros and not chunk.strip(b"\0")
        detected = detect_kind(header)
        # A few bytes hold a signature alone, and their size already shows the problem.
        kind = end_kind(header, detected)
        cut = detected if kind and size > 16 and missing_end(handle, kind) else ""
        if cut == "pdf" and _has_pdf_marker(handle):
            cut = "pdf part"
        if kind == "png" and not cut and size > 16 and (number := damaged_block(handle)):
            cut = f"png block {number}"
        suffix = path.suffix.lower()
        reply = False
        content = b""
        if suffix in REPLY_SUFFIXES and size <= 100_000 and header.lstrip(b"\xef\xbb\xbf \t\r\n\v\f")[:1] in (b"{", b"<"):
            handle.seek(0)
            content = handle.read()
            reply = is_error_reply(content)
    expected = EXT_GROUPS.get(suffix) or SCAN_GROUPS.get(suffix)
    page = suffix not in HTML_SUFFIXES and HTML_START.match(header)
    if page and not suffix and not re.search(r"\d", path.name):
        # A number in the name points to a record or an image. Words alone can name a page saved on purpose.
        page = size <= 100_000 and LOGIN_PAGE.search(re.sub(r"<[^<>]{0,500}>|\s+", " ", content.decode("utf-8", "replace")).replace("  ", " "))
    warning = None
    advice = ""
    if size == 0:
        warning = "file is empty (0 bytes)"
    elif expected and detected != expected and not (page and suffix in SCAN_GROUPS):
        warning = f"extension {suffix} expects {expected}, but bytes look like {detected}"
        if page:
            warning += ". It starts like a web page. Check for a login or error page and download it again."
        else:
            advice = _mismatch_advice(path, detected, header, size, cut, zeros)
    elif page:
        warning = (f"The {suffix} file starts with HTML. Check the export for a login or error page." if suffix else
                   "The file starts with HTML and has no extension. Check it for a login or error page.")
    elif reply:
        warning = (f"The {f'{suffix} file' if suffix else 'file has no extension and'} looks like the error message of a server. "
                   "Open it to check. Download it again")
    elif zeros:
        warning = "no content was found"
        advice = _mismatch_advice(path, detected, header, size, cut, zeros)
    elif suffix in RECORDING_SUFFIXES and detected in {"other", "html/xml"} and not header.startswith(b"#!AMR") and _is_text(header, size):
        warning = f"extension {suffix} expects a recording, but bytes look like text"
        advice = _mismatch_advice(path, detected, header, size, cut, zeros)
    elif cut:
        warning = _cut_warning(cut)
    return {
        "file": str(path),
        "size_bytes": size,
        "sha256": h.hexdigest(),
        "detected_type": detected,
        "warning": warning,
        **({"advice": advice} if advice else {}),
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
            if path.is_dir():
                raise IsADirectoryError(f"this is a folder. Pass the files in it, such as {shlex.quote(str(path))}/*")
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
                print(f"  WARNING: {rec['file']}: {rec['warning']}{'. ' + rec['advice'] if 'advice' in rec else ''}", file=sys.stderr)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
