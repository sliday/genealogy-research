#!/usr/bin/env python3
"""Register structured search leads into an existing case's CSV registers.

Stdlib only. Supports JSON inputs with:
  - "source": "manual"       (any website, archive, book, or database search)
  - "source": "familysearch" (saved lawful FamilySearch fragment candidates)
  - "source": "gwar"         (saved GWAR WWI search hits)
  - the --json output of htr_search.py (one row in search-log.csv, always "partial", without leads)

Saves raw JSON snapshots with SHA-256 checksums under <case-dir>/sources/<source>/,
appends deduplicated rows to artifact-register.csv and search-log.csv atomically,
and strictly marks imported items as `lead-only` with blank `independence_group`
(never creating persons, claims, or relationships automatically). A new lead never
takes the ID of a deleted one that a register, report, request, crop, vault note or photo list still names.
The same holds for the ID of a deleted search. The output lists the IDs of new leads under "new_artifact_ids", and known
leads whose status is no longer `lead-only` under "already_reviewed". --person and --language fill target_person_ids and
language_locale in the search log. A person who was merged into another one stops the import. A search that is marked complete
stops if it holds no items but states results, or if it read fewer pages than there are. A name instead of an ID in --person stops
the import too, and the message names the ID. A FamilySearch record whose link holds another ID gives a note. Points to review
stand under "notes" and on the error output. The printed JSON leaves out other empty lists, and "artifact_ids" if all of its IDs are new. A known FamilySearch lead that arrives with new "locations" gets them in its
archival_reference. If the row is no longer lead-only, or someone edited that cell by hand, the row stays as it is and a note
names the location. The output lists both cases under "new_locations". "possible_repeats" names each new lead that has the
record ID of an earlier one with other content. Compare both snapshots before you count them as two records. It gives up to 20
earlier leads, and "more_repeats" says that there are others. It also names an earlier lead of any search tool, or a row added by
hand, whose link opens the same page: http or https, www, a last slash and advertising marks such as utm_source do not count.
Other numbers, titles, names, dates or call numbers on one page stay separate records. Two links name two records if the ID is a plain number. "same_input_as"
names the earlier searches of the same input file, which another research goal can log twice. A new lead with the title and the
page file of an earlier one gives a note, because a find can count twice after a break. A repeated import with one more
--person adds that person to the search. More than ten artifact IDs are printed as ranges, such as "A-0001 to A-0150". The
search log holds each ID.

The row of a page text search holds the person IDs or the terms, the folder, the pages with text, the edit limit and the gaps. It
names no person who may be living. Hits are no leads. Read them on the image first, and save those with a manual search file.

Usage:
  python3 scripts/register_search.py --case-dir ~/family-cases/my-case --input search.json --research-goal "Check parish births 1875-1882"
  python3 scripts/register_search.py --case-dir ~/family-cases/my-case --input search.json --research-goal "Find the parents" --person P-0001 --language pl
"""
from __future__ import annotations

import argparse
import codecs
import csv
import difflib
import hashlib
import io
import json
import math
import os
import re
import shlex
import sys
import tempfile
import unicodedata
import urllib.parse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
GWAR_CARD_PAGES = ("chelovek_donesenie", "chelovek_gospital", "chelovek_plen")
MANUAL_TEXT_FIELDS = (
    "source_url_or_path", "repository_or_archive", "archival_reference",
    "record_date", "place_as_written", "names_as_written", "language_script", "summary",
)
MANUAL_KEYS = {"source", "source_or_domain", "query", "captured_at", "coverage", "blocked", "index_state", "items"}
MANUAL_ITEM_KEYS = {"id", "source_title", "source_type", "snapshot", *MANUAL_TEXT_FIELDS}
FS_KEYS = {"source", "source_or_domain", "query", "captured_at", "coverage", "blocked", "candidates"}
FS_CANDIDATE_KEYS = {"rid", "record", "locations"}
GWAR_KEYS = {"source", "source_or_domain", "query", "captured_at", "coverage", "blocked", "hits", "index_state", "notes"}
SOURCE_TYPES = ("derivative", "image-of-original", "index", "transcription", "unknown", "user-tree")
COVERAGE_KEYS = ("blocked_pages", "complete", "unresolved_pages")
# Other spellings of the two page lists. Words such as resolved_pages say the opposite.
PAGE_GAP_NAMES = ("unresolvedpages", "pagesunresolved", "unresolved", "blockedpages", "pagesblocked", "blocked")
# Plain words for pages that nobody read. They count only as the whole name.
UNREAD_PAGES_RE = re.compile(r"(?:pages?|images?|frames?)?(?:missing|skipped|unread|unseen|not(?:loaded|read|seen))(?:pages?|images?|frames?)?|(?:pages?|images?|frames?)left")
NO_PAGES = {"", "0", "no", "none", "nothing", "brak", "nie", "нет", "немає", "keine"}
PAGES_DONE = {"resolvedpages", "pagesresolved", "resolved", "unblockedpages", "pagesunblocked", "unblocked"}
TOTAL_NAMES = {
    "results": {"total", "totalresults", "resultstotal", "hitstotal", "totalhits"}, "results read": {"resultsread", "readresults"},
    "pages": {"pagestotal", "totalpages"}, "pages read": {"pagesread", "readpages"},
}
FS_ARK = re.compile(
    r"(?:(?:(?:https?://)?(?:www\.)?familysearch\.org)?/?ark:/?61903/)?([0-9]:[0-9]:[A-Za-z0-9-]+(?:[?#/]\S*)?)",
    re.IGNORECASE,
)
# The ID of a record as FamilySearch writes it. A plain number can be a label of the collector.
FS_ID = re.compile(r"[a-z0-9]{2,8}-[a-z0-9]{2,8}")
# A number with grouped thousands or a word such as results after it.
WRITTEN_NUMBER = re.compile(
    r"\s*([0-9]{1,12}|[0-9]{1,3}(?:([,.'’\s])[0-9]{3})(?:\2[0-9]{3}){0,2})\s{0,3}(?:(?:results?|hits?|matches|records?|entries|items|pages?|images?"
    r"|wynik(?:i|ów)?|rekord(?:y|ów)?|stron[ay]?|treffer|ergebnisse?|seiten?|résultats?|результат(?:а|ов|и|ів)?|запис(?:ь|и|ей|ів)|страниц[аы]?|сторін(?:ка|ки|ок))\s*)?", re.I)
READ_RANGE = re.compile(r"\s*(?:pages?\s{1,3})?0*1\s{0,3}[-\u2010-\u2015]\s{0,3}([0-9]{1,12})\s*", re.I)
# A film number, a frame and a row, such as 004567890:45:3. FamilySearch has no page for it.
FILM_LABEL = re.compile(r"[0-9]{6,9}:[0-9]+(?::[0-9]+)?")
# Locations can also hold an address or a remark. Messages show only these fields, with a plain number.
LOCATION_FIELD = re.compile(r"(?:dgs|film|image|image_group|frame|folder|item|page|row|line|entry)(?:_?(?:number|no|id))?", re.I)
FILM_NUMBER = re.compile(r"[1-9][0-9]{4}")
# "1", "item-3" and "row 1200" are such labels. "births-1879-act-12" names a record.
NUMBER_LABEL = re.compile(r"\s{0,3}(?:[^\W\d_]{1,8}[\s_.#-]{0,3})?([0-9]{1,30})\s{0,3}")
# These keys of a FamilySearch link name a campaign or the language. In the link of a record, cc= names only the collection that the reader came from.
IDLE_KEY = re.compile(r"(?:utm_\w{1,30}|gclid|fbclid|msclkid|cid|icid|lang|language|locale)=", re.I)
# Advertising marks in a link of any site. Other keys, such as cid=, can choose the record there.
TRACKING_KEY = re.compile(r"(?:utm_\w{1,30}|gclid|fbclid|msclkid)=", re.I)
SNAPSHOT_PLACE = re.compile(r"(?:^|;)\s{0,3}snapshot=sources/(manual|familysearch|gwar)/([0-9a-f]{16})\.json")
# These addresses open one record. A page of another address can list many.
RECORD_LINK = re.compile(r"familysearch\.org/(?:[^?#]{0,20}/)?ark:/61903/1:1:([a-z0-9-]{4,20})(?![a-z0-9-])", re.I)
# Most links need no cleaning. This quick test spares them the slow way.
PLAIN_LINK = re.compile(r"https?://(?:www\.)?([a-z0-9-][a-z0-9.-]*/[\w.~/-]*)(?:\?([\w.=&-]+))?")
GWAR_LINK = re.compile(rf"gwar\.mil\.ru/heroes/(?:{'|'.join(GWAR_CARD_PAGES)})[0-9]{{1,20}}")
# "act 12" and "births-1879-act-12" end in the number of the record on its page.
LAST_NUMBER = re.compile(r"(?<![0-9])([0-9]{1,30})\W{0,3}\Z")
# "12/1879" is act 12 of a year. In "act-1612" the number is no year, as a word stands before it.
YEAR_AFTER_NUMBER = re.compile(r"(?<![0-9])([0-9]{1,30})[\s/._-]{1,3}((?:1[5-9]|20)[0-9]{2})\W{0,3}\Z")
SAVED_ID = re.compile(rb'"source_record_id": {0,3}("(?:[^"\\]|\\.){1,2000}")')
CURLY_QUOTES = "“”„‟«»"
# What can follow a text in JSON: marks, numbers, plain words and further texts in curly quotes.
JSON_REST = re.compile(rf"(?:[\s,:{{}}\[\]0-9.eE+-]|true|false|null|[{CURLY_QUOTES}][^{CURLY_QUOTES}]*[{CURLY_QUOTES}])*")
# The GWAR export writes midnight after a date. The cards give no time.
MIDNIGHT = re.compile(r"(?<=[0-9])[T ]00:00(?::00(?:\.0{1,9})?)?(?:Z|[+-][0-9]{2}:?[0-9]{2})?\Z")
NEXT_STEPS = {
    "not-found": "Check the coverage and the name variants, then try another source. No result is not proof of absence.",
    "partial": "Complete the coverage at the gap, or add a missing query, then import the search again.",
    "blocked": "Resolve the blocker and repeat the search, or try another source.",
}
PAGE_SEARCH_STEP = "Read by eye: each hit, and the pages without text. A text search does not show that a record is missing."
# The gaps that the --json output of htr_search.py lists, with the words for one and for several.
PAGE_GAPS = {
    "pages_without_text": ("page without text", "pages without text"), "scans_without_text": ("scan without page text", "scans without page text"),
    "pages_with_empty_lines": ("page with empty lines", "pages with empty lines"), "pages_in_other_script": ("page in another script", "pages in another script"),
    "garbled_files": ("garbled file", "garbled files"), "pages_failed": ("page that failed", "pages that failed"), "input_errors": ("input error", "input errors"),
    "unsearched_folders": ("folder not searched", "folders not searched"), "skipped_files": ("file in another format", "files in other formats"),
}
NO_COVERAGE_STEP = ('Complete the coverage. The search file has no "coverage", so the import counts the search as unfinished. If you saw every result, add '
                    '"coverage": {"complete": true} and import the file again. If not, list the open pages there as "unresolved_pages".')
REVIEWED_STEP = "These leads are not new, and their status is no longer lead-only. Read their status and notes in artifact-register.csv before you repeat the work."


CASE_TEXTS = ("*.csv", "*.md", "*.html", "requests/*.md", "crops/*.json", "vault/**/*.md", "photos/*.md")
# Reports can show an ID with a typographic dash or a Cyrillic letter.
ARTIFACT_MENTION = re.compile(r"(?<!\w)([AaАаSsЅѕ])[\u2010-\u2015\u2212\ufe58\ufe63\uff0d-](\d+)(?!\d)")

MANUAL_HELP = """Example of a manual search file, with fictional data:

{
  "source": "manual",
  "source_or_domain": "archive.example.org",
  "query": {"surname": "Mill", "years": "1875-1882"},
  "captured_at": "2026-05-04T10:30:00Z",
  "coverage": {"complete": true},
  "index_state": "indexed",
  "items": [
    {
      "id": "births-1879-act-12",
      "source_title": "Birth act 12, Ada Mill",
      "source_type": "index",
      "source_url_or_path": "https://archive.example.org/births/1879/12",
      "repository_or_archive": "Example State Archive",
      "archival_reference": "fonds 1, series 2, file 3, folio 14",
      "record_date": "1879-01-13",
      "place_as_written": "Millbrook",
      "names_as_written": "Ada Mill; Jan Mill",
      "language_script": "English, Latin script",
      "summary": "Index entry. The scan is not read yet."
    }
  ]
}

An item needs "id" and "source_title". Leave out the other item fields that you do not know.
"source_type" is derivative, image-of-original, index, transcription, unknown or user-tree. Use user-tree for a page
from an online family tree.
Set "complete" to true only after you saw every result. For a search without results, use "items": [].
If the site gives a number of results, write it in "coverage" as "total_results". If you read them all and saved only some
or none, add "results_read" with the same number.
If pages are left, list them in "coverage" as "unresolved_pages" or "blocked_pages", such as "unresolved_pages": [7, 8].
"captured_at" is the date of the search. The search log shows it as the date of the check. A file with items stops if
the date is no full date or lies in the future. A file without items gives a note, and the log then shows the day of the import.
If the site stopped you, add "blocked" with the reason beside "query".
"index_state" can say how far the site has indexed the records, such as "unresolved". The search log keeps it in "filters".
"""


class RegisterError(ValueError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def shell_quote(path: Path | str) -> str:
    """Quote a path for the command line of this system."""
    return f'"{path}"' if os.name == "nt" else shlex.quote(str(path))


def ensure_outside_skill(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if resolved.is_relative_to(SKILL_ROOT):
        raise RegisterError(f"Refusing to write case data inside skill repository ({SKILL_ROOT}).")
    return resolved


def canonical_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def unique_fields(pairs: list[tuple[str, object]]) -> dict:
    record = dict(pairs)
    if len(record) != len(pairs):
        raise RegisterError("Duplicate JSON field. Check the original export before importing.")
    return record


def finite_number(token: str) -> float:
    value = float(token)
    if not math.isfinite(value):
        raise RegisterError("Nonfinite JSON number. Check the original export before importing.")
    return value


def load_json(payload: bytes, name: str) -> dict:
    """Parse an export or snapshot. Each error starts with the file name."""
    try:
        return parse_json(payload)
    except UnicodeDecodeError as exc:
        raise RegisterError(f"{name}: not UTF-8 text at byte {exc.start + 1}. Save the file as UTF-8 and repeat the import.") from None
    except RegisterError as exc:
        raise RegisterError(f"{name}: {exc}") from None
    except ValueError as exc:
        if isinstance(exc, json.JSONDecodeError) and (at := curly_quote(exc)) >= 0:
            mark, line = exc.doc[at], exc.doc.count("\n", 0, at) + 1
            raise RegisterError(f"{name}: invalid JSON: line {line} column {at - exc.doc.rfind(chr(10), 0, at)} has the {'quote mark' if mark in '«»' else 'curly quote'} {mark} "
                                'where JSON needs the straight quote ". Use straight quotes around each name and value, and repeat the import. '
                                "Curly quotes inside a text can stay.") from None
        reason = f"invalid JSON: {exc}" if payload.strip() else "the file is empty"
        raise RegisterError(f"{name}: {reason}. Check the original export.") from None


def refuse_other_file(payload: bytes, name: str) -> None:
    """Stop for a table, a web page, a family tree or another file that is no search file."""
    head = payload[:4096]
    text = head.decode("utf-16" if head[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE) else "utf-8-sig", errors="replace").lstrip()
    kind = ""
    if head.startswith(b"PK\x03\x04"):
        kind = "an Excel table" if b"xl/" in payload else "a ZIP or office file"
    elif head.startswith(b"\xd0\xcf\x11\xe0"):
        kind = "an old Excel or Word file"
    elif head.startswith(b"%PDF"):
        kind = "a PDF file"
    elif text.startswith("<"):
        kind = "a web page" if re.match(r"<(?:!doctype\s{1,3}html|html)\b", text, re.I) else "an XML or HTML file"
    elif re.match(r"0\s{1,3}HEAD\b", text):
        kind = "a GEDCOM family tree"
    elif text.startswith("["):
        try:
            kind = "a JSON list" if isinstance(json.loads(payload), list) else ""
        except (ValueError, RecursionError):  # The parser names the fault.
            pass
    # A comma in a sentence has a space after it.
    elif not text.startswith(("{", "//", "/*", *CURLY_QUOTES)) and re.search(r"\t|[,;]\S", text.partition("\n")[0]) and not re.match(r'"[^"\n]{0,200}"\s{0,9}:', text):
        kind = "a table"
    if kind:
        where = ', with the list under "items"' if kind == "a JSON list" else ""
        raise RegisterError(f"{name}: this looks like {kind}. The import needs a JSON object that describes one search{where}. See the example in --help.")


def curly_quote(exc: json.JSONDecodeError) -> int:
    """Find the curly quote that stands in place of a straight one, or give -1."""
    text, at = exc.doc, exc.pos
    if exc.msg.startswith("Invalid \\"):  # A backslash before a curly quote is another fault.
        return -1
    if text[at:at + 1] and text[at] in CURLY_QUOTES + "‘’‚‛":
        return at
    # A curly quote does not end a text that a straight one began, so the parser stops later.
    if exc.msg.startswith(("Unterminated string", "Invalid control character")):
        start = at + 1 if text[at] == '"' else text.rfind('"', 0, at) + 1
        end = text.find('"', at + 1)
        end = len(text) if end < 0 else end
    elif text[at - 1:at] == '"':
        start, end = text.rfind('"', 0, at - 1) + 1, at - 1
    else:
        return -1
    for number, mark in enumerate(re.finditer(f"[{CURLY_QUOTES}]", text[start:end]), 1):
        # Quotes inside a text come in pairs.
        if number % 2 and re.compile(r"\s*[,:}\]]").match(text, start + mark.end(), end):
            return start + mark.start() if JSON_REST.fullmatch(text, start + mark.end(), end) else -1
    return -1


def parse_json(payload: bytes) -> dict:
    record = json.loads(payload.decode("utf-8-sig"), object_pairs_hook=unique_fields,
                        parse_float=finite_number, parse_constant=finite_number)
    if not isinstance(record, dict):
        raise RegisterError("Expected a JSON object in the search export or snapshot.")
    if re.search(rb"\\u[dD][89a-fA-F]", payload):
        try:
            json.dumps(record, ensure_ascii=False).encode("utf-8")
        except UnicodeEncodeError:
            raise RegisterError("Invalid Unicode in the export or snapshot. Check for an unpaired surrogate.") from None
    return record


def fingerprint(obj) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()[:16]


@contextmanager
def case_lock(lock_path: Path):
    """Exclusive lockfile guard preventing concurrent read-modify-write races."""
    try:
        fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise RegisterError(
            f"Case register is currently locked ({lock_path}). Wait for the other process or remove a stale lock."
        ) from exc
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(f"pid={os.getpid()} started={utc_now()}\n")
        yield
    finally:
        lock_path.unlink(missing_ok=True)


def atomic_write_bytes(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_name, target)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def read_register(path: Path, id_field: str) -> tuple[list[str], list[dict[str, str]]]:
    try:
        return parse_register(path, id_field)
    except UnicodeDecodeError:
        raise RegisterError(f"{path.name}: not UTF-8 text. Open a copy with its old encoding, check that the letters are correct, "
                            "save it as CSV UTF-8 with commas, and repeat the import.") from None


def parse_register(path: Path, id_field: str) -> tuple[list[str], list[dict[str, str]]]:
    csv.field_size_limit(2**31 - 1)  # A long transcription passes the csv default.
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        header = handle.readline()
        if "," not in header and (separator := "semicolons" if ";" in header else "tabs" if "\t" in header else ""):
            raise RegisterError(f"Invalid CSV register: {path.name} has {separator} between its columns. "
                                "Save the file as CSV UTF-8 with commas, and repeat the import.")
        handle.seek(0)
        reader = csv.DictReader(handle, strict=True)
        try:
            fields = list(reader.fieldnames or [])
            width = len(fields)
            # A spreadsheet can add empty columns after the last one. Their cells go to the key None.
            while fields and not fields[-1].strip():
                fields.pop()
            reader.fieldnames = fields
            # Spreadsheets leave rows of bare commas after the data.
            numbered = [(number, reader.line_num, row) for number, row in enumerate(reader, 2)
                        if any(any(v) if isinstance(v, list) else v for v in row.values())]
            rows = [row for _, _, row in numbered]
        except csv.Error as exc:
            raise RegisterError(f"Malformed CSV in {path.name}: {exc}") from exc
        if not fields or id_field not in fields:
            raise RegisterError(f"Invalid CSV register: {path.name} has no column {id_field}. Restore the header line, and repeat the import.")
        headers = [field.strip() for field in fields]
        if "" in headers or len(headers) != len(set(headers)):
            faults = [f"column {n} has no name" if not name else f"column {n} repeats {repr(name) if re.fullmatch(r'[a-z][a-z _-]{0,39}', name, re.I) else 'the name'} of column {headers.index(name) + 1}"
                      for n, name in enumerate(headers, 1) if not name or headers.index(name) < n - 1]
            raise RegisterError(f"Blank or duplicate CSV column in {path.name}: {'; '.join(faults[:5])}. Give each column its own name.")
    if width > len(fields):
        for _, line, row in numbered:
            extra = row.get(None, ())
            if len(fields) + len(extra) > width:
                continue
            if at := next((n for n, cell in enumerate(extra, len(fields) + 1) if cell.strip()), 0):
                raise RegisterError(f"Blank or duplicate CSV column in {path.name}: column {at} has no name, but line {line} holds text there. "
                                    "Name the column, or move the text.")
            row.pop(None, None)
    damaged = [f"line {line} has {sum(v is not None for k, v in r.items() if k is not None) + len(r.get(None, ()))} of {len(fields)} fields"
               for _, line, r in numbered if None in r or any(v is None for v in r.values())]
    if damaged:
        raise RegisterError(f"Malformed CSV row in {path.name}: {'; '.join(damaged[:5])}. "
                            + (f"{len(damaged) - 5} more rows have the same fault. " if len(damaged) > 5 else "")
                            + "Check for a missing or an unquoted comma.")
    ids = [r[id_field] for r in rows]
    if any(not v for v in ids) or len(set(ids)) != len(ids):
        lines: dict[str, list[str]] = {}
        for (_, line, _), value in zip(numbered, ids):
            lines.setdefault(value, []).append(str(line))
        named = [f"{value or 'blank'} (line{'s' if len(at) > 1 else ''} {', '.join(at)})"
                 for value, at in lines.items() if not value or len(at) > 1]
        raise RegisterError(f"Blank or duplicate {id_field} in {path.name}: {'; '.join(named[:5])}"
                            + (f"; {len(named) - 5} more" if len(named) > 5 else "") + ". Give each row its own ID.")
    for (number, _, _), value in zip(numbered, ids):
        if value != value.strip():
            raise RegisterError(f"{path.name}: row {number} has outer whitespace in {id_field}")
        if "," in value or ";" in value:
            raise RegisterError(f"{path.name}: row {number} has a list separator in {id_field}")
    return fields, rows


def save_register(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    marked = False
    if path.is_file():
        with path.open("rb") as handle:
            marked = handle.read(3) == codecs.BOM_UTF8  # Some spreadsheets need it to read UTF-8.
    atomic_write_bytes(path, buf.getvalue().encode("utf-8-sig" if marked else "utf-8"))


def next_number(rows: list[dict[str, str]], field: str, prefix: str) -> int:
    pattern = re.compile(re.escape(prefix) + r"(\d+)")
    return max((int(m[1]) for row in rows if (m := pattern.fullmatch(row[field]))), default=0) + 1


def mentioned_numbers(case: Path) -> dict[str, set[int]]:
    """Return the artifact numbers ("A") and search numbers ("S") that any text of the case still names."""
    found: dict[str, set[int]] = {"A": set(), "S": set()}
    for pattern in CASE_TEXTS:
        for path in case.glob(pattern):
            if path.is_file():
                for letter, number in ARTIFACT_MENTION.findall(path.read_text(encoding="utf-8", errors="replace")):
                    if len(number) < 19:
                        found["S" if letter in "SsЅѕ" else "A"].add(int(number))
    return found


def strip_capture_ts(value):
    if isinstance(value, dict):
        return {k: strip_capture_ts(v) for k, v in value.items() if k != "captured_at"}
    if isinstance(value, list):
        return [strip_capture_ts(v) for v in value]
    return value


def snapshot_key(source: str, identity: str, snapshot) -> str:
    cleaned = strip_capture_ts(snapshot)
    if source == "gwar" and isinstance(cleaned, dict):
        cleaned = {k: v for k, v in cleaned.items() if k not in ("_score", "sort", "_explanation")}
    return fingerprint({"source": source, "id": identity, "snapshot": cleaned})


def holds_record(payload: bytes, name: str, source: str, key: str) -> bool:
    """Say whether a saved snapshot still holds the record that its key names."""
    try:
        saved = load_json(payload, name)
    except RegisterError:
        return False
    return saved.get("source") == source and snapshot_key(source, saved.get("source_record_id"), saved.get("record")) == key


def location_list(value: object) -> list:
    return value if isinstance(value, list) else [value] if value else []


def place_fields(place: object) -> object:
    """Leave out the capture time and empty fields, which say nothing about the place."""
    place = strip_capture_ts(place)
    return {name: value for name, value in place.items() if has_query_value(value)} if isinstance(place, dict) else place


def other_locations(found: object, known: object) -> list:
    """Give the scan locations that the known ones do not hold. Image 212 and "212" are the same, at any capture time."""
    def key(place: object) -> str:
        return canonical_json(json.loads(canonical_json(place_fields(place)), parse_int=str))

    seen = {key(place) for place in location_list(known)}
    fresh: dict[str, object] = {}
    for place in location_list(found):
        if has_query_value(place_fields(place)) and (text := key(place)) not in seen:
            fresh.setdefault(text, place)
    return list(fresh.values())


def location_text(place: object) -> str:
    """Write a scan location for a message, without text that can be private, such as an address with a login."""
    fields = place_fields(place if isinstance(place, dict) else {"": place})
    plain = [f"{name} {str(value).strip()}" for name, value in fields.items() if LOCATION_FIELD.fullmatch(name) and re.fullmatch(r"\s*[0-9]{1,9}\s*", str(value))]
    return ", ".join(plain + ["other fields in the search file" if plain else "see the search file"] * (len(plain) < len(fields)))


def plain_words(text: str) -> list[str]:
    return [word.lstrip("0") for word in re.findall(r"\w+", text.casefold())]


def film_citations(text: str) -> list[set[str]]:
    """Give the words of each citation in a reference, so that an image of one film does not count for another film."""
    first, *others = re.split(r"[;|\n]", text)
    parts, film_first = [[first]], FILM_NUMBER.search(first)
    for part in others:
        # "DGS 8123456; image 12" is one citation. After "image 12; DGS 8123456" the next image can belong to either film.
        if FILM_NUMBER.search(part) or not film_first:
            parts.append([part])
        else:
            parts[-1].append(part)
    found = []
    for part in [text, *map(" ".join, parts)] if others else [text]:
        words, films, labels, numbers_first, counted = plain_words(part), [], set(), False, False
        for at, word in enumerate(words):
            if FILM_NUMBER.search(word) and not (films and word in films[-1]):
                label = words[at - 1] if at else ""
                # Two kinds of number side by side, such as DGS 8123456 (FHL 1234567), name one film.
                if not films or counted or label in labels or label.isdigit():
                    films.append(set())
                    labels = set()
                labels.add(label)
                counted = False
            elif word.isdigit():
                numbers_first |= not films
                counted = True
            if films:
                films[-1].add(word)
        if len(films) == 1:
            found.append(set(words))
        elif not numbers_first and (part is not text or not others):
            found.extend(films)
    return found


def named_locations(text: str, places: list) -> list:
    """Give the locations that a reference written by hand names already."""
    citations, line = film_citations(text), f" {' '.join(plain_words(text))} "
    named = []
    for place in places:
        fields = place_fields(place)
        values = plain_words(canonical_json(list(fields.values()) if isinstance(fields, dict) else fields))
        # A short number alone can be the number of a file, so it needs its field name.
        if (any(citation.issuperset(values) for citation in citations) if FILM_NUMBER.search(" ".join(values))
                else f" {' '.join(plain_words(canonical_json(fields)))} " in line):
            named.append(place)
    return named


def add_locations(artifact: dict[str, str], item: dict, snapshot: bytes, lead: bool) -> list[dict]:
    """List the new scan locations of a known lead, and add them to its row unless someone reviewed or edited it."""
    def fields(text: bytes) -> dict:
        try:
            return parse_json(text)
        except (ValueError, RecursionError):
            return {}

    cell = artifact["archival_reference"]
    reference = fields(cell.encode("utf-8")) if cell.strip() else {**json.loads(item["archival_reference"]), "locations": []}
    if fresh := other_locations(item["locations"], reference.get("locations")):
        fresh = other_locations(fresh, fields(snapshot).get("locations"))
    saved = lead and bool(reference)
    if fresh and saved:
        reference["locations"] = location_list(reference.get("locations")) + fresh
        artifact["archival_reference"] = json.dumps(reference, ensure_ascii=False, sort_keys=True)
    elif fresh:
        fresh = other_locations(fresh, named_locations(cell, fresh))
    return [{"artifact_id": artifact["artifact_id"], "location": location_text(place), "saved": saved} for place in fresh]


def unsaved_note(placed: list[dict]) -> list[str]:
    """Name the leads whose new scan locations the import did not save."""
    unsaved: dict[str, dict[str, None]] = {}
    for entry in placed:
        if not entry["saved"]:
            unsaved.setdefault(entry["artifact_id"], {})[entry["location"]] = None
    if not unsaved:
        return []
    shown = [f"{aid} ({'; '.join(list(texts)[:5])}{f'; {len(texts) - 5} more' if len(texts) > 5 else ''})" for aid, texts in list(unsaved.items())[:10]]
    left = len(unsaved) - len(shown)
    return [f"New scan locations were not saved for {', '.join(shown)}{f' and {left} more leads' if left > 1 else ' and 1 more lead' if left else ''}. "
            "The import does not change a row that is no longer lead-only, or whose archival_reference was edited by hand. "
            "If the location is right, add it to archival_reference in artifact-register.csv"]


def plain_link(address: object) -> str:
    """Return a FamilySearch link without the parts that choose no record. In "?i=1" the number chooses an image."""
    base, _, query = str(address or "").strip().partition("?")
    parts = [part for part in re.split("&(?:amp;)?", query) if part and not IDLE_KEY.match(part) and not ("/ark:/" in base and part.startswith("cc="))]
    return "?".join(filter(None, (base, "&".join(sorted(parts)))))


def repeat_keys(source: str, ident: str, record: object) -> tuple[list[tuple[str, ...]], list[tuple[str, ...]]]:
    """Give the keys of a snapshot, and the keys that mark an earlier snapshot with the same ID as the same record.

    A number can be a label that the collector uses in each file, so there the title and the link decide too.
    Two different links name two records. A missing link leaves that open.
    """
    if not isinstance(record, dict):
        return [], []
    if source == "gwar":
        return [("id",)], [("id",)]
    keys, wanted = [], []
    if source == "familysearch":
        people = record["persons"].values() if isinstance(record.get("persons"), dict) else ()
        names = [person.get("names") if person.get("names") not in (None, "", []) else person.get("name") for person in people if isinstance(person, dict)]
        group = ("names", canonical_json(sorted({canonical_json(sorted(" ".join(str(n).split()).casefold() for n in (name if isinstance(name, list) else [name]))) for name in names})))
        link = plain_link(record.get("browser_url"))
        if FS_ID.fullmatch(last_id(ident)) and record.get("identifier_kind") != "local-browser-observation":
            keys, wanted = [("id",)], [("id",)]
    else:
        group = ("title", canonical_json([record.get("source_or_domain"), record.get("source_title")]))
        link = str(record.get("source_url_or_path") or "").strip()
        number = NUMBER_LABEL.fullmatch(ident)
        if link and not (number and len(number[1]) < 4):  # A page can hold several records with a small number.
            keys, wanted = [("link", canonical_json(record.get("source_or_domain")), link)], [("link", canonical_json(record.get("source_or_domain")), link)]
        if not number:
            return [group, *keys], [group, *wanted]
    return [group, (*group, link), *keys], [*([(*group, link), (*group, "")] if link else [group]), *wanted]


def page_link(address: object) -> str:
    """Return a web address in one spelling, or an empty string if it is none or opens only the home page of a site."""
    text = str(address or "").strip()
    if (plain := PLAIN_LINK.fullmatch(text)) and not (plain[2] and TRACKING_KEY.search(plain[2])):
        link, query = plain[1].rstrip("/"), "&".join(sorted(filter(None, (plain[2] or "").split("&"))))
        return f"{link}?{query}" if query else link if "/" in link else ""
    text = f"https://www.familysearch.org/{text}" if text[:11].casefold() == "ark:/61903/" else f"https://{text}" if text[:4].casefold() == "www." else text
    try:
        parts = urllib.parse.urlsplit(text)
        host, port = re.sub(r"\Awww\.", "", parts.hostname or ""), parts.port
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not host:
        return ""
    query = "&".join(sorted(part for part in re.split("&(?:amp;)?", parts.query) if part and not TRACKING_KEY.match(part)))
    fragment = parts.fragment.partition(":~:")[0]  # A chat adds ":~:text=" to mark words on the page.
    path = parts.path.rstrip("/")
    if not (path or query or fragment):
        return ""
    link = host + (f":{port}" if port not in (None, 80, 443) else "") + path + (f"?{query}" if query else "") + (f"#{fragment}" if fragment else "")
    record = RECORD_LINK.match(urllib.parse.unquote(link))
    return f"familysearch.org/ark:/61903/1:1:{record[1].casefold()}" if record else link


class Pages:
    """The rows of the artifact register by the web page that they open."""

    DETAILS = ("names_as_written", "record_date", "archival_reference")

    def __init__(self, case: Path):
        self.case, self.waiting, self.shared = case, {}, {}

    def keep(self, row: dict[str, str], ident: str | None = None) -> str:
        """Note a row under its link. Only a new row with the same link gives it more work."""
        if link := page_link(row.get("source_url_or_path")):
            self.waiting.setdefault(link, []).append((row, ident))
        return link

    def add(self, row: dict[str, str], ident: str | None = None) -> dict:
        """Add a new row and return the rows of its page and title."""
        if not (link := self.keep(row, ident)):
            return {}
        rows, beside = self.waiting[link], {}
        if len(rows) > 1 or link in self.shared:
            one = bool(RECORD_LINK.match(link) or GWAR_LINK.fullmatch(link))
            for known in self.waiting.pop(link):
                beside = self.place(self.shared.setdefault(link, {}), one, *known)
        return beside

    def place(self, titles: dict[str, dict], one: bool, row: dict[str, str], ident: str | None) -> dict:
        """Put the row beside the rows with its title, if the page can list several records.

        Rows with the same source and the same filled details stand in one group, so that a page with thousands of acts stays fast."""
        title = "" if one else " ".join(row.get("source_title", "").split()).casefold()
        beside = titles.setdefault(title, {"groups": {}, "count": 0})
        place = SNAPSHOT_PLACE.search(row.get("access_notes", ""))
        details = [tuple(sorted(re.findall(r"\w+", value.casefold()))) if title and (value := row.get(field)) else () for field in self.DETAILS]
        entry = {"id": row["artifact_id"], "ident": ident, "source": place[1] if place else "", "key": place[2] if place else "", "place": beside["count"],
                 "details": details, "filled": tuple(n for n, value in enumerate(details) if value)}
        beside["groups"].setdefault((entry["source"], entry["filled"]), {"rows": [], "by": {}})["rows"].append(entry)
        beside.update(last=entry, count=beside["count"] + 1)
        return beside

    def number(self, entry: dict) -> tuple[str, str]:
        """Return the number that the collector gave this record on its page, and the year after it. Both can be empty."""
        if "number" not in entry:
            if entry["ident"] is None:
                entry["ident"], path = "", self.case / "sources" / entry["source"] / f"{entry['key']}.json"
                if entry["source"] and not path.is_symlink() and path.is_file():
                    with path.open("rb") as handle:
                        match = SAVED_ID.search(handle.read(4096))
                    try:
                        entry["ident"] = str(json.loads(match[1])) if match else ""
                    except ValueError:  # Another check names a damaged snapshot.
                        pass
            found = LAST_NUMBER.search(entry["ident"])
            year = YEAR_AFTER_NUMBER.search(entry["ident"]) if found else None
            entry["number"] = ((year or found)[1].lstrip("0") or "0", year[2] if year else "") if found else ("", "")
        return entry["number"]

    def repeats(self, beside: dict) -> list[str]:
        """Give up to 21 earlier rows that open the page of the last row and can be the same record. A detail that one row leaves empty tells nothing."""
        if not beside:
            return []
        new, found = beside["last"], []
        for (source, filled), group in beside["groups"].items():
            if source == new["source"] != "manual":  # The record IDs of one site tell its records apart.
                continue
            both = tuple(n for n in filled if n in new["filled"])
            state = group["by"].setdefault(both, [0, {}])
            for old in group["rows"][state[0]:]:
                state[1].setdefault(tuple(old["details"][n] for n in both), {"rows": [], "read": 0, "numbers": {}})["rows"].append(old)
            state[0] = len(group["rows"])
            if not (same := state[1].get(tuple(new["details"][n] for n in both))):
                continue
            # With equal names, date and call number, the number in an ID tells nothing more.
            if source == "manual" == new["source"] and len(both) < len(self.DETAILS) and self.number(new)[0]:
                for old in same["rows"][same["read"]:]:
                    same["numbers"].setdefault(self.number(old)[0], []).append(old)
                same["read"] = len(same["rows"])
                number, year = self.number(new)
                found += same["numbers"].get("", ())[:22]
                found += [old for old in same["numbers"].get(number, ()) if not (year and self.number(old)[1] not in ("", year))][:22]
            else:
                found += same["rows"][:22]
        return [old["id"] for old in sorted(found, key=lambda old: old["place"]) if old is not new][:21]


def saved_records(folder: Path, known: dict[str, str], wanted: set[str]) -> dict[str, list[tuple[str, object]]]:
    """Find the saved snapshots with one of the wanted record IDs. `known` gives the artifact ID of each source key."""
    found: dict[str, list[tuple[str, object]]] = {}
    names = set(os.listdir(folder)) if known and wanted and folder.is_dir() else set()
    for key, aid in known.items():
        path = folder / f"{key}.json"
        if path.name not in names or path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as handle:  # The ID stands near the start, so most files need no full reading.
            match = SAVED_ID.search(handle.read(4096))
        try:
            if match and (ident := json.loads(match[1])) in wanted:
                found.setdefault(ident, []).append((aid, load_json(path.read_bytes(), path.name).get("record")))
        except ValueError:  # Another check names a damaged snapshot.
            continue
    return found


def refuse_unknown(record: dict, accepted: set[str], label: str) -> None:
    unknown = sorted(set(record) - accepted)
    if unknown:
        raise RegisterError(f"{label} has unknown fields: {', '.join(unknown)}. "
                            f"Accepted fields: {', '.join(sorted(accepted))}")


def without_empty_items(data: dict) -> dict:
    """Leave out an empty "items" list. In a file of another source it loses no lead."""
    return {name: value for name, value in data.items() if name != "items" or value}


def refuse_misspelled_gaps(coverage: dict) -> None:
    """Stop a complete search whose list of open pages has a wrong name, because the import would not see it."""
    wrong = []
    for name, value in coverage.items():
        plain = re.sub(r"[\W_]+", "", name).casefold()
        if value and name not in COVERAGE_KEYS and plain not in PAGES_DONE and len(plain) < 40 and (
                difflib.get_close_matches(plain, PAGE_GAP_NAMES, 1, 0.9)
                or UNREAD_PAGES_RE.fullmatch(plain) and not (isinstance(value, str) and value.strip().casefold() in NO_PAGES)):
            wrong.append(name)
    if wrong:
        raise RegisterError(f"coverage says complete, but it also has {', '.join(sorted(wrong))}, which the import does not read. "
                            f"Accepted names: {', '.join(COVERAGE_KEYS)}. Correct the name, or remove the field")


def says_no_gap(value: object) -> bool:
    """Say whether a gap field holds only a word such as none, or an empty text in a list."""
    return bool(value) and all(isinstance(part, str) and part.strip().casefold() in NO_PAGES for part in (value if isinstance(value, list) else [value]))


def whole_number(value: object, kind: str = "") -> int | None:
    if isinstance(value, list):
        return len({canonical_json(v) for v in value})
    if isinstance(value, str):
        value = value.strip()
        if kind.endswith("read") and (span := READ_RANGE.fullmatch(value)):
            return int(span[1])
        # Pages "1,234" can be two pages.
        if (match := WRITTEN_NUMBER.fullmatch(value)) and not (kind == "pages read" and match[2]):
            return int(re.sub(r"[^0-9]", "", match[1]))
    return int(value) if type(value) in (int, float) and value == int(value) else None


def check_totals(coverage: dict, held: int) -> list[str]:
    """Stop a complete search whose own numbers show a gap. If it holds some items, give a note, because the others may not fit."""
    numbers: dict[str, tuple[str, int]] = {}
    for name, value in coverage.items():
        plain = re.sub(r"[\W_]+", "", name).casefold()
        for kind, names in TOTAL_NAMES.items():
            if plain in names and (number := whole_number(value, kind)) is not None and (kind in ("pages read", "results read") or not isinstance(value, list)):
                if kind not in numbers or number > numbers[kind][1]:
                    numbers[kind] = (name, number)
    if {"pages read", "pages"} <= numbers.keys() and numbers["pages read"][1] < numbers["pages"][1]:
        raise RegisterError(f"coverage says complete, but {numbers['pages read'][0]} is {numbers['pages read'][1]} and {numbers['pages'][0]} is "
                            f"{numbers['pages'][1]}. Read the other pages, or set \"complete\" to false and list them as \"unresolved_pages\"")
    name, total = numbers.get("results", ("", 0))
    if total <= max(held, numbers.get("results read", ("", 0))[1]):
        return []
    text = f"coverage says complete, but {name} is {total} and the file holds {held} item{'' if held == 1 else 's'}. "
    advice = f"If you read all {total} results, add \"results_read\": {total} to coverage. If not, set \"complete\" to false"
    if not held:
        raise RegisterError(text + advice)
    return [text + advice]


def check_date(value: object) -> str:
    """Return a full ISO date or time that is not in the future, or an empty string."""
    match = re.fullmatch(r"([0-9]{4}-[0-9]{2}-[0-9]{2})(?:[T ](?:[01][0-9]|2[0-3]):[0-5][0-9](?::[0-5][0-9](?:\.[0-9]{1,9})?)?"
                         r"(?:Z|[+-](?:0[0-9]|1[0-4])(?::?[0-5][0-9])?)?)?", value.strip()) if isinstance(value, str) else None
    try:
        # A time zone can be a day ahead of UTC.
        latest = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1)
        return match[0] if match and datetime.strptime(match[1], "%Y-%m-%d") <= latest else ""
    except ValueError:
        return ""


def refuse_capture_date(value: object, label: str) -> None:
    """Stop a lead whose capture date is no date or lies ahead. A blank value counts as not supplied."""
    if value is None or isinstance(value, str) and not value.strip() or check_date(value):
        return
    try:
        ahead = datetime.strptime(str(value).strip()[:10], "%Y-%m-%d") > datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1)
    except ValueError:
        ahead = False
    raise RegisterError(f"{label}: 'captured_at' {'is in the future' if ahead else 'is no full date'}. "
                        "Write the date of the search, such as 2026-05-04 or 2026-05-04T10:30:00Z. Leave the field out if you do not know it.")


def manual_items(data: dict) -> list[dict]:
    refuse_unknown(data, MANUAL_KEYS, "manual input")
    domain, query = data.get("source_or_domain"), data.get("query")
    if not isinstance(domain, str) or not domain.strip():
        raise RegisterError("manual input requires non-empty string 'source_or_domain'")
    if not (isinstance(query, dict) and query) and not (isinstance(query, str) and query.strip()):
        raise RegisterError("manual input requires non-empty string or object 'query'")
    if "captured_at" in data and not isinstance(data["captured_at"], str):
        raise RegisterError("'captured_at' must be a string")
    if not isinstance(data.get("items"), list):
        raise RegisterError("manual input requires 'items' list (empty list if 0 hits)")
    out: list[dict] = []
    for idx, item in enumerate(data["items"], 1):
        if not isinstance(item, dict):
            raise RegisterError(f"manual item #{idx} must be a JSON object")
        refuse_unknown(item, MANUAL_ITEM_KEYS, f"manual item #{idx}")
        for req in ("id", "source_title"):
            if not isinstance(item.get(req), str) or not item[req].strip():
                raise RegisterError(f"manual item #{idx} requires non-empty string '{req}'")
        for tf in MANUAL_TEXT_FIELDS:
            if tf in item and not isinstance(item[tf], str):
                raise RegisterError(f"manual item #{idx} field '{tf}' must be a string")
        if "source_type" in item and item["source_type"] not in SOURCE_TYPES:
            raise RegisterError(f"manual item #{idx} field 'source_type' has the unknown value {item['source_type']!r}. "
                                f"Accepted values: {', '.join(SOURCE_TYPES)}")
        if "snapshot" in item and not isinstance(item["snapshot"], dict):
            raise RegisterError(f"manual item #{idx} field 'snapshot' must be an object")
        out.append({
            "id": item["id"],
            "snapshot": {"source_or_domain": domain.strip(), **item},
            "captured_at": data.get("captured_at", ""),
            "source_title": item["source_title"],
            "source_type": item.get("source_type", "unknown"),
            **{f: item.get(f, "") for f in MANUAL_TEXT_FIELDS if f not in ("repository_or_archive", "summary")},
            "repository_or_archive": item.get("repository_or_archive") or "verify from source",
            "summary": item.get("summary") or "Search lead; verify original record and identity.",
        })
    return out


def valid_collector_id(value: object) -> bool:
    return (isinstance(value, str) and bool(value.strip())) or (type(value) is int and value > 0)


def last_id(address: object) -> str:
    """Give the ID at the end of a FamilySearch address or ARK."""
    return re.split("[?#]", urllib.parse.unquote(str(address)))[0].rstrip("/ ").rpartition("/")[2].rpartition(":")[2].strip().casefold()


def link_mismatch(rid: object, record: dict) -> str:
    """Name the record ID and the ID in its link if they differ. The link can also name a person of the record."""
    if (record.get("browser_url") or ":").endswith((":", f":{rid}")):  # Most links need no closer look.
        return ""
    link = re.split("[?#]", urllib.parse.unquote(record["browser_url"]))[0].rstrip("/ ")
    page = re.search(r"/1:1:([a-z0-9-]{4,20})\Z", link, re.I)
    if not page or record.get("identifier_kind") == "local-browser-observation" or not FS_ID.fullmatch(last_id(rid)):
        return ""
    if page[1].casefold() in {last_id(rid), *map(last_id, record["persons"]), *(last_id(p.get("ark", "")) for p in record["persons"].values())}:
        return ""
    return f"{last_id(rid).upper()} has a link to {page[1].upper()}"


def fs_items(data: dict) -> list[dict]:
    refuse_unknown({k: v for k, v in without_empty_items(data).items() if k != "index_state"}, FS_KEYS, "familysearch input")
    searched_at = data["captured_at"] if isinstance(data.get("captured_at"), str) else ""
    candidates = data.get("candidates")
    if not isinstance(candidates, list):
        raise RegisterError("familysearch input requires a 'candidates' list")
    out: list[dict] = []
    for index, cand in enumerate(candidates, 1):
        label = f"FamilySearch candidate #{index}"
        if not isinstance(cand, dict):
            raise RegisterError(f"{label} must be a JSON object")
        try:
            refuse_unknown(cand, FS_CANDIDATE_KEYS, label)
        except RegisterError as exc:
            raise RegisterError(f'{exc}. Put notes and other values inside "record", which the snapshot keeps.') from None
        record, rid = cand.get("record"), cand.get("rid")
        if not valid_collector_id(rid):
            raise RegisterError(f"{label} requires a nonblank string or positive integer 'rid'")
        if not isinstance(record, dict):
            raise RegisterError(f"{label} requires a 'record' object")
        observed = record.get("identifier_kind") == "local-browser-observation"
        if not observed and FILM_LABEL.fullmatch(str(rid).strip()):
            raise RegisterError(f"{label}: 'rid' looks like your own label of a film, a frame and a row, not like a FamilySearch record ID. "
                                'Add "identifier_kind": "local-browser-observation" to "record", or write the record ID from the page address')
        if not isinstance(record.get("persons"), dict) or not record["persons"]:
            raise RegisterError(f"{label} requires a nonempty 'record.persons' object")
        for field in ("browser_url", "captured_at"):
            if field in record and not isinstance(record[field], str):
                raise RegisterError(f"{label} field 'record.{field}' must be text")
        people = record["persons"]
        names, first_names = [], {}
        for number, (pid, person) in enumerate(people.items(), 1):
            person_label = f"{label} record.persons entry #{number}"
            if not isinstance(person, dict):
                raise RegisterError(f"{person_label} must be an object")
            if "ark" in person and not isinstance(person["ark"], str):
                raise RegisterError(f"{person_label} field 'ark' must be text")
            variants = person.get("names")
            if variants in (None, "", []):
                variants = person.get("name", [])
            if isinstance(variants, str):
                variants = [variants]
            if not isinstance(variants, list) or not all(isinstance(n, str) for n in variants):
                raise RegisterError(f"{person_label} requires 'names' or 'name' as text or a list of strings")
            names.extend(n for n in variants if n.strip())
            first_names[pid] = next((" ".join(n.split()) for n in variants if n.strip()), "")
        principals = [pid for pid, p in people.items() if p.get("principal")] or [next(iter(people))]
        principal = principals[0]
        ark = people[principal].get("ark", "")
        if record.get("browser_url"):
            url = record["browser_url"]
        elif ark.startswith("https://www.familysearch.org/"):
            url = ark
        elif locator := FS_ARK.fullmatch(ark.strip()):
            url = "https://www.familysearch.org/ark:/61903/" + locator[1]
        else:
            try:
                scheme = urllib.parse.urlsplit(ark).scheme
            except ValueError:
                raise RegisterError(f"{label} has an invalid 'ark' locator") from None
            url = ("https://www.familysearch.org/ark:/61903/1:1:" + urllib.parse.quote(ark, safe="")
                   if ark and not scheme and ":" not in ark else "")
        if FILM_LABEL.fullmatch(re.split("[?#]", urllib.parse.unquote(url))[0].rstrip("/ ").rpartition("/")[2]):
            url = ""
        titles = list(dict.fromkeys(first_names[pid] for pid in principals if first_names[pid]))
        doubt = ""
        if len(principals) > 1:
            doubt = (f" The record marks {len(principals)} people as principal"
                     + (f" ({'; '.join(titles)})" if titles else "") + ". "
                     + ("The link opens the page of the first one only. " if url and not record.get("browser_url") else "")
                     + "Review which person this lead is about.")
        locations = cand.get("locations", [])
        ref = {
            "RID": "" if observed else rid,
            "local_observation_id": rid if observed else "",
            "locations": locations,
        }
        out.append({
            "id": str(rid),
            "snapshot": record,
            "locations": locations,
            "captured_at": record["captured_at"] if record.get("captured_at", "").strip() else searched_at,
            "source_title": f"FamilySearch {'image observation' if observed else 'index entry'} {rid}"
            + (f": {'; '.join(titles)}" if titles else ""),
            "principal_doubt": doubt,
            "link_mismatch": link_mismatch(rid, record),
            "source_url_or_path": url,
            "repository_or_archive": "FamilySearch; verify holding archive",
            "archival_reference": json.dumps(ref, ensure_ascii=False, sort_keys=True),
            **{f: str(record[f]) for f in ("record_date", "place_as_written") if type(record.get(f)) in (str, int)},
            "names_as_written": "; ".join(dict.fromkeys(names)),
            "summary": "FamilySearch index lead; verify scan image, identity, and kinship.",
            **({"source_type": "image-of-original", "originality": "unknown", "provenance_level": "image-located; original unverified",
                "summary": "FamilySearch image lead, noted in the browser; verify the reading on the scan, identity, and kinship."} if observed else {}),
        })
    return out


def gwar_items(data: dict) -> list[dict]:
    refuse_unknown(without_empty_items(data), GWAR_KEYS, "gwar input")
    if not isinstance(data.get("hits"), list):
        raise RegisterError("gwar input requires a 'hits' list")
    out: list[dict] = []
    for index, hit in enumerate(data["hits"], 1):
        if not isinstance(hit, dict) or not isinstance(hit.get("_source"), dict):
            raise RegisterError(f"GWAR hit #{index} requires a '_source' object")
        if not valid_collector_id(hit.get("_id")):
            raise RegisterError(f"GWAR hit #{index} requires a nonblank string or positive integer '_id'")
        src = hit["_source"]
        ident = "|".join(str(hit.get(f, "")) for f in ("_index", "_type", "_id"))
        name = " ".join(str(src.get(f) or "") for f in ("last_name", "first_name", "middle_name")).strip()
        url = "https://gwar.mil.ru/heroes/"
        if hit.get("_type") in GWAR_CARD_PAGES and re.fullmatch(r"[0-9]+", str(hit["_id"])):
            url += f"{hit['_type']}{hit['_id']}/"
        place = ", ".join(
            str(src[f]) for f in ("birth_place", "birth_place_volost", "birth_place_uezd", "birth_place_gubernia")
            if src.get(f)
        )
        out.append({
            "id": ident,
            "snapshot": hit,
            "captured_at": data.get("captured_at", ""),
            "source_title": f"GWAR — {name or hit['_id']}",
            "source_url_or_path": url,
            "repository_or_archive": "GWAR (RGVIA); verify original card image",
            "archival_reference": json.dumps({
                "card": ident,
                "documents_pages": src.get("documents_pages", {}),
                "military_unit_name": src.get("military_unit_name", ""),
            }, ensure_ascii=False, sort_keys=True),
            "record_date": MIDNIGHT.sub("", str(src.get("event_date_from") or "")),
            "place_as_written": place,
            "names_as_written": name,
            "summary": "WWI GWAR card lead; verify place meaning and identity on the scan.",
        })
    return out


def holds_search_key(filters: str, marker: str) -> bool:
    """Say whether a search row has this key itself. A note can name the key of another row."""
    if marker not in filters:
        return False
    try:
        saved = json.loads(filters)
    except ValueError:
        saved = {"key": filters}
    key = saved.get("key") if isinstance(saved, dict) else None
    return isinstance(key, str) and marker in (part.strip() for part in key.split(";"))


def read_from(filters: str, digest: str) -> bool:
    """Say whether an import wrote this search row from the input file with this hash."""
    if digest not in filters:
        return False
    try:
        saved = json.loads(filters)
    except (ValueError, RecursionError):
        return False
    return isinstance(saved, dict) and saved.get("sha256") == digest


def has_query_value(value: object) -> bool:
    if isinstance(value, dict):
        return any(has_query_value(v) for v in value.values())
    if isinstance(value, list):
        return any(has_query_value(v) for v in value)
    if isinstance(value, str):
        return bool(value.strip())
    return type(value) in (int, float)


def refuse_merged(rows: dict[str, dict[str, str]], wanted: list[str], notes: list[str]) -> None:
    """Stop for a person who was merged into another one. Note an excluded person and an unclear merge."""
    if not any((rows[pid].get("candidate_status") or "").strip() for pid in wanted):
        return
    if (scripts := str(Path(__file__).resolve().parent)) not in sys.path:
        sys.path.insert(0, scripts)
    from evidence_audit import DENIAL_RE, MERGE_WORD_RE, MERGED_RE, REJECTED_RE  # Slow to load, and most imports do not need it.

    def status(pid: str) -> str:
        return (rows[pid].get("candidate_status") or "").strip()

    def merge(pid: str) -> tuple[str, bool]:
        """Give the person whom a merged row names, and whether the words fit the row of either person."""
        match = MERGED_RE.match(status(pid))
        named = next((word for word in re.findall(r"[\w-]+", status(pid)) if word in rows and word != pid), "") if match else ""
        return named, bool(match and match["mutual"])

    moved: dict[str, str] = {}
    for pid in wanted:
        text = status(pid)
        other, mutual = merge(pid)
        back, back_mutual = merge(other) if other else ("", False)
        # "Merged with P-0002" can also stand in the row of the person who stays.
        if mutual and back == pid and not back_mutual:
            continue
        unclear = "?" in text or back == pid and mutual == back_mutual
        if other and not unclear:
            seen = {pid, other}
            while back and back not in seen and not (back_mutual and merge(back) == (other, False)):
                other = back
                seen.add(other)
                back, back_mutual = merge(other)
            moved[pid] = other
        elif MERGED_RE.match(text) or MERGE_WORD_RE.match(text) and not DENIAL_RE.search(text):
            named = other or next((word for word in re.findall(r"[\w-]+", text) if word in rows and word != pid), "")
            notes.append(f"{pid}: candidate_status in person-register.csv speaks of a merge{f' and names {named}' if named else ', but names no other person of the register'}. "
                         "Check which person the search is about")
        elif REJECTED_RE.match(text):
            notes.append(f"{pid}: candidate_status in person-register.csv says that this person was excluded. Check that the search is about this person")
    if moved:
        raise RegisterError(f"candidate_status in person-register.csv says that {', '.join(f'{pid} was merged into {other}' for pid, other in moved.items())}. "
                            f"Use --person {' --person '.join(dict.fromkeys(moved.values()))}. Nothing was imported.")


def known_people(asked: list[str], rows: dict[str, dict[str, str]]) -> list[str]:
    """Say which ID each unknown value may mean: an ID in another spelling, or a name in any word order."""
    def plain_id(text: str) -> str:
        return re.sub(r"(?<![0-9])0+(?=[0-9])", "", re.sub(r"[\W_]+", "", text.casefold()))

    def plain_name(text: str) -> tuple[str, ...]:
        return tuple(sorted(re.findall(r"\w+", unicodedata.normalize("NFC", text).casefold())))

    found = []
    for pid, row in rows.items():
        names = {plain_name(name) for field in ("preferred_label", "names_as_written") for name in re.split("[;|]", row.get(field) or "")}
        for value in asked:
            if plain_id(value) and plain_id(value) == plain_id(pid):
                found.append(f"{value} looks like {pid}")
            elif plain_name(value) in names - {()}:
                found.append(f"{pid} is {value}")
    return found


def title_and_page(row: dict[str, str]) -> tuple[str, str]:
    return tuple(" ".join(unicodedata.normalize("NFC", row.get(field) or "").casefold().split()) for field in ("source_title", "source_url_or_path"))


def is_page_search(data: dict) -> bool:
    """Tell whether a file is the --json output of htr_search.py. It has no "source"."""
    counts = [data.get(name) for name in ("pages_matched", "pages_with_text", "pages_total")]
    return ("source" not in data and all(type(count) is int for count in counts) and 0 <= counts[0] <= counts[1] <= counts[2]
            and any(isinstance(data.get(name), list) for name in ("terms", "people")) and all(isinstance(data.get(name, []), list) for name in PAGE_GAPS))


def living_names(case: Path) -> tuple[set[str], list[tuple[set[str], set[str]]]]:
    """Return the IDs of the people who are or may be living, and the folded first names and surnames of each."""
    if (scripts := str(Path(__file__).resolve().parent)) not in sys.path:
        sys.path.insert(0, scripts)
    from evidence_audit import HIDDEN_NAME_WORDS, _fold, possibly_living, written_names
    from htr_search import _maiden_parts, _name_parts, _spelling
    ids, names = set(), []
    register = case / "person-register.csv"
    for row in read_register(register, "person_id")[1] if register.exists() else []:
        if possibly_living(row):
            ids.add(row["person_id"])
            given, surnames = set(), set()
            for name in (part for text in written_names(row) for part in text.split("|")):
                first, last, words = _name_parts(name, True)
                if not words:
                    first, last, words = _maiden_parts(name)
                if not words:  # As "J. Smith" or "Maria (Lima)".
                    first, *last = [_fold(word) for word in re.findall(r"[^\W\d_]+", name)] or [""]
                    first, last = ([first], last) if last and HIDDEN_NAME_WORDS.isdisjoint([first, *last]) else ([], [])
                given.update(map(_spelling, first))
                surnames.update(map(_spelling, last))
            if given and surnames:
                names.append((given, surnames))
    return ids, names


def page_search(data: dict, case: Path, file_name: str, notes: list[str]) -> tuple[dict, list[str], str, str]:
    """Turn the --json output of htr_search.py into a manual search without leads. Return it with the person IDs, gaps and file name.

    Only IDs, terms, folders and counts go to the log. A text with a first name and a surname of one living person is left out.
    """
    living, names = living_names(case)
    from evidence_audit import _fold
    from htr_search import PeopleSearch, _may_hold_name, _spelling, read_people
    try:
        people, _, _, withheld, _ = read_people(case / "person-register.csv", [])
    except ValueError:  # Without a complete register, only the exact names are found.
        withheld = []
    check = PeopleSearch(people, None, withheld) if withheld else None

    def texts(value: object, field: str = "") -> list[str]:
        found = [part.get(field) if field and isinstance(part, dict) else part for part in value] if isinstance(value, list) else []
        return [" ".join(part.split())[:300] for part in found if isinstance(part, str) and part.strip()]

    def held(text: str, parts: set[str]) -> bool:
        words = [_spelling(_fold(word)) for word in re.findall(r"[^\W\d_]+", re.sub(r"(?<=[a-zà-ÿ])(?=[A-ZÀ-Þ])", " ", text))]
        return any(part in words or len(part) > 3 and any(part in word for word in words) for part in parts)

    def shown(found: list[str]) -> list[str]:
        """Leave out each text that holds a first name or a surname of a person whose whole name stands in these texts."""
        named = [(given, surnames) for given, surnames in names if any(held(text, given) for text in found) and any(held(text, surnames) for text in found)]
        private = check.hides(found) if check and found else [False] * len(found)
        safe = [text if not hides and not any(held(text, given | surnames) for given, surnames in named) else "[name withheld]" for text, hides in zip(found, private)]
        if safe != found:
            hidden.append(True)
        return list(dict.fromkeys(safe))

    hidden: list[bool] = []
    people = [*texts(data.get("people"), "person_id"), *texts(data.get("people_without_match"))]
    persons = [pid for pid in dict.fromkeys(people) if not re.fullmatch(r"line [0-9]+", pid) and not (pid in living and _may_hold_name(pid))]
    terms = shown(texts(data.get("terms"), "label"))
    folders: dict[str, int] = {}
    for text in texts(data.get("searched_paths")):
        path = Path(text)
        file = path.suffix.lower() in (".xml", ".json", ".txt", ".md")
        folder = path.parent if file else path
        if folder.is_absolute():
            # A full path would show the user's name and folders in a shared case.
            folder = folder.resolve()
            home = Path.home().resolve()
            if folder.is_relative_to(case):
                folder = folder.relative_to(case)
            elif folder == home or folder in home.parents:
                folder = Path("a folder outside the case")
            else:
                folder = Path(folder.name if folder.parent == home or folder.parent in home.parents else f"{folder.parent.name}/{folder.name}")
        name = folder.as_posix() if folder.name else path.name if file else "."
        folders[name] = folders.get(name, 0) + file
    places = [" ".join(shown([name])) + (f" ({count} {'file' if count == 1 else 'files'})" if count else "") for name, count in folders.items()]
    file_name = shown([file_name])[0]
    gaps = [f"{count} {words[count != 1]}" for name, words in PAGE_GAPS.items() if (count := len(data[name]) if isinstance(data.get(name), list) else 0)]
    limit = data.get("max_edits")
    numbers = {name: data[name] for name in ("pages_total", "pages_with_text", "pages_matched", "people_searched") if type(data.get(name)) is int}
    if hidden:
        notes.append("The search names a person who is or may be living, so the row shows [name withheld] there")
    return {
        "source": "manual",
        "captured_at": data["searched_on"] if isinstance(data.get("searched_on"), str) else "",
        "source_or_domain": "; ".join(places[:5]) + (f"; and {len(places) - 5} more" if len(places) > 5 else "") or "page files",
        "query": {"tool": "htr_search.py", **({"terms": terms} if terms else {"people": "person-register.csv"})},
        "coverage": {"complete": False, **numbers, "max_edits": limit if type(limit) is int else "default", **({"unresolved_pages": "; ".join(gaps)} if gaps else {})},
        "items": [],
    }, persons, "; ".join(gaps), file_name


def target_people(case: Path, persons: list[str], notes: list[str]) -> list[str]:
    """Check that the person register holds each ID and still uses it. Commas and semicolons separate IDs too."""
    wanted = list(dict.fromkeys(part.strip() for value in persons for part in re.split("[,;]", value) if part.strip()))
    if persons and not wanted:
        raise RegisterError("The person ID is blank. Supply an ID from person-register.csv, or leave out --person.")
    known = {row["person_id"]: row for row in read_register(case / "person-register.csv", "person_id")[1]} if wanted else {}
    if unknown := [pid for pid in wanted if pid not in known]:
        # "Mill, Ada" is one name, although a comma separates IDs.
        whole = [value.strip() for value in persons if "," in value and any(part.strip() in unknown for part in re.split("[,;]", value))]
        if people := known_people(list(dict.fromkeys(whole + unknown)), known):
            raise RegisterError(f"person-register.csv has no person ID {', '.join(unknown)}. {'. '.join(people[:10])}. "
                                "Check that this is the person you mean, and use the ID with --person. Nothing was imported.")
        raise RegisterError(f"person-register.csv has no person {', '.join(unknown)}. Correct the ID, or add the person first. Nothing was imported.")
    refuse_merged(known, wanted, notes)
    return wanted


def register(case_dir: Path, input_path: Path, research_goal: str, persons: list[str] | None = None, language: str | None = None) -> dict:
    if not research_goal.strip():
        raise RegisterError("Supply a nonblank research goal.")
    if language is not None and not language.strip():
        raise RegisterError("The language is blank. Supply one such as pl, or leave out --language.")
    case = ensure_outside_skill(case_dir)
    raw_bytes = input_path.expanduser().read_bytes()
    refuse_other_file(raw_bytes, input_path.name)
    data = load_json(raw_bytes, input_path.name)
    notes: list[str] = []
    search_data, pages_read, page_gaps = data, is_page_search(data), ""
    if pages_read:
        data, found_people, page_gaps, file_name = page_search(data, case, input_path.name, notes)
        persons = [*(persons or []), *found_people]
    source = data.get("source")
    if source not in ("manual", "familysearch", "gwar"):
        raise RegisterError("Input JSON must declare 'source' as 'manual', 'familysearch', or 'gwar'")

    items = {"manual": manual_items, "familysearch": fs_items, "gwar": gwar_items}[source](data)
    if not isinstance(data.get("index_state", ""), str):
        raise RegisterError("'index_state' must be a string")
    if items:  # A search without results keeps an odd date in "filters" only.
        refuse_capture_date(data.get("captured_at"), input_path.name)
    for index, item in enumerate(items if source == "familysearch" else [], 1):
        refuse_capture_date(item["captured_at"], f"FamilySearch candidate #{index}")
    coverage = data.get("coverage")
    no_coverage = source == "manual" and coverage is None
    if source == "manual" and coverage is None:
        coverage = {"complete": False}
    if not isinstance(coverage, dict) or type(coverage.get("complete")) is not bool:
        raise RegisterError("Input JSON must include coverage object with boolean 'complete'")
    if coverage["complete"]:
        refuse_misspelled_gaps(coverage)
    query = data.get("query")
    has_query = isinstance(query, (str, dict, list)) and has_query_value(query)
    written, blocked = coverage, data.get("blocked")
    no_gaps = {name: coverage[name] for name in ("unresolved_pages", "blocked_pages") if says_no_gap(coverage.get(name))}
    coverage = {**coverage, **dict.fromkeys(no_gaps, "")}
    if says_no_gap(blocked):
        no_gaps["blocked"], blocked = blocked, ""
    if coverage.get("unresolved_pages") or coverage.get("blocked_pages") or (not items and not has_query):
        coverage = {**coverage, "complete": False}
    notes += check_totals(coverage, len(items)) if coverage["complete"] and not blocked else []
    if no_gaps:
        notes.append(f"The search file has {', '.join(f'{json.dumps(name)}: {json.dumps(value, ensure_ascii=False)}' for name, value in no_gaps.items())}. "
                     "The import reads that as an empty field, so it logs no gap there. If pages are left or the site stopped you, write which pages or why, and import the file again")
    if differing := list(dict.fromkeys(item["link_mismatch"] for item in items if item.get("link_mismatch"))):
        more = f" and {len(differing) - 10} more" if len(differing) > 10 else ""
        notes.append(f"FamilySearch record {', '.join(differing[:10])}{more}, so the citation may lead to another record. "
                     "Compare \"rid\" with \"browser_url\" in the search file. Leave it if the link opens a person of the same record")

    for req_file in ("person-register.csv", "artifact-register.csv", "claims-register.csv",
                     "relationship-register.csv", "search-log.csv"):
        if not ensure_outside_skill(case / req_file).is_file():
            raise RegisterError(
                f"Missing {req_file} in {case}. Run `python3 {shell_quote(SKILL_ROOT / 'scripts' / 'evidence_audit.py')} --init --case-dir {shell_quote(case)}` first."
            )

    with case_lock(case / ".register-search.lock"):
        artifact_path, log_path = case / "artifact-register.csv", case / "search-log.csv"
        artifact_fields, artifacts = read_register(artifact_path, "artifact_id")
        log_fields, logs = read_register(log_path, "search_id")
        required_log = {"timestamp", "research_goal", "query", "source_or_domain", "filters",
                        "result_status", "artifact_ids", "blocker", "next_step"}
        required_artifact = {"captured_at", "source_title", "source_url_or_path", "source_type",
                             "originality", "directness", "status", "provenance_level", "access_notes",
                             "sha256", "reliability_notes", "independence_group"}
        required_artifact.update(k for k in MANUAL_TEXT_FIELDS if any(item.get(k) for item in items))
        for path, missing in ((log_path, required_log.difference(log_fields)),
                              (artifact_path, required_artifact.difference(artifact_fields) if items else set())):
            if missing:
                raise RegisterError(f"{path.name}: missing columns: {', '.join(sorted(missing))}")
        targets = {"target_person_ids": ";".join(target_people(case, persons or [], notes)), "language_locale": (language or "").strip()}
        targets = {field: value for field, value in targets.items() if value}
        if missing := targets.keys() - set(log_fields):
            raise RegisterError(f"{log_path.name}: missing columns: {', '.join(sorted(missing))}")

        keyed_items = {}
        twin_places: dict[str, list] = {}
        for item in items:
            key = snapshot_key(source, item["id"], item["snapshot"])
            if keyed_items.setdefault(key, item) is not item and item.get("locations"):
                twin_places.setdefault(key, []).extend(location_list(item["locations"]))
        for key, places in twin_places.items():
            item = keyed_items[key]
            if fresh := other_locations(places, item["locations"]):
                item["locations"] = location_list(item["locations"]) + fresh
                item["archival_reference"] = json.dumps({**json.loads(item["archival_reference"]), "locations": item["locations"]}, ensure_ascii=False, sort_keys=True)
        prior: dict[str, dict[str, str]] = {}
        known_keys: dict[str, str] = {}
        for artifact in artifacts:
            for note in artifact.get("access_notes", "").split(";"):
                if key_match := re.fullmatch(r"source_key=([0-9a-f]{16})", note.strip()):
                    key = key_match[1]
                    known_keys.setdefault(key, artifact["artifact_id"])
                    if key not in keyed_items:
                        continue
                    if key in prior and prior[key] is not artifact:
                        raise RegisterError(
                            f"{prior[key]['artifact_id']} and {artifact['artifact_id']} share a source_key. "
                            "Review the artifact register before reuse."
                        )
                    prior[key] = artifact

        # Check each reused snapshot once, before writing any new files.
        source_dir = ensure_outside_skill(case / "sources" / source)
        if not source_dir.is_relative_to(case):
            raise RegisterError("Keep the snapshot inside the private case directory.")
        placed: list[dict] = []
        for key, artifact in prior.items():
            path = source_dir / f"{key}.json"
            if path.is_symlink() or not path.is_file():
                raise RegisterError(f"{artifact['artifact_id']}: missing or linked snapshot {path.name}. Check the original.")
            saved = path.read_bytes()
            # After a check, sha256 can hold the hash of the scan. The key still proves the record.
            lead = all(artifact[field].strip().casefold() == "lead-only" for field in ("status", "directness"))
            if (hashlib.sha256(saved).hexdigest() != artifact["sha256"].strip().lower()
                    and (lead or not holds_record(saved, path.name, source, key))):
                raise RegisterError(f"{artifact['artifact_id']}: snapshot {path.name} differs from its stored SHA-256.")
            if keyed_items[key].get("locations"):
                placed += add_locations(artifact, keyed_items[key], saved, lead)
        notes += unsaved_note(placed)
        number = next_number(artifacts, "artifact_id", "A-")
        taken = mentioned_numbers(case) if len(prior) < len(keyed_items) else None
        artifact_ids: list[str] = []
        new_ids: list[str] = []
        repeats: list[dict] = []
        twins: dict[tuple[str, tuple[str, ...]], list[tuple[int, str]]] = {}  # The place and the artifact ID of each snapshot, for each ID and key.
        for ident, found in saved_records(source_dir, known_keys, {item["id"] for key, item in keyed_items.items() if key not in prior}).items():
            for place, (aid, record) in enumerate(found):
                for repeat_key in repeat_keys(source, ident, record)[0]:
                    twins.setdefault((ident, repeat_key), []).append((place, aid))
        pages, positions = Pages(case), {}
        if len(prior) < len(keyed_items):
            positions = {artifact["artifact_id"]: place for place, artifact in enumerate(artifacts)}
            for artifact in artifacts:
                pages.keep(artifact)
        added = 0
        titled: dict[tuple[str, str], str] = {}  # The first lead with each title and page.
        for artifact in artifacts:
            titled.setdefault(title_and_page(artifact), artifact["artifact_id"])
        doubled: list[str] = []

        for key, item in keyed_items.items():
            marker = f"source_key={key}"
            if key in prior:
                artifact_ids.append(prior[key]["artifact_id"])
                continue

            snap_path = ensure_outside_skill(source_dir / f"{key}.json")
            if not snap_path.is_relative_to(case):
                raise RegisterError("Keep the snapshot inside the private case directory.")
            payload = {
                "source": source,
                "source_record_id": item["id"],
                "record": item["snapshot"],
                "locations": item.get("locations", []),
                "registered_at": utc_now(),
            }
            snap_bytes = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            if snap_path.exists():
                snap_bytes = snap_path.read_bytes()
                existing_snap = load_json(snap_bytes, snap_path.name)
                if (
                    existing_snap.get("source_record_id") != item["id"]
                    or strip_capture_ts(existing_snap.get("record")) != strip_capture_ts(item["snapshot"])
                ):
                    raise RegisterError(f"Existing snapshot {snap_path.name} does not match incoming record {item['id']}")
            else:
                atomic_write_bytes(snap_path, snap_bytes)

            while number in taken["A"]:
                number += 1
            aid = f"A-{number:04d}"
            number += 1
            captured_at = item["captured_at"] if str(item["captured_at"] or "").strip() else ""
            row = {f: "" for f in artifact_fields}
            row.update({k: v for k, v in item.items() if k in row})
            row.update({
                "artifact_id": aid,
                "captured_at": captured_at or utc_now(),
                "source_url_or_path": item["source_url_or_path"] or snap_path.relative_to(case).as_posix(),
                "source_type": item.get("source_type", "index"),
                "originality": item.get("originality", "unknown" if source == "manual" else "index"),
                "directness": "lead-only",
                "status": "lead-only",
                "provenance_level": item.get(
                    "provenance_level", "manual-lead; original unverified" if source == "manual" else "index-located; original unverified"
                ),
                "access_notes": f"{marker}; snapshot={snap_path.relative_to(case).as_posix()}",
                "sha256": hashlib.sha256(snap_bytes).hexdigest(),
                "reliability_notes": "Unverified lead; inspect original record and assign independence_group."
                + ("" if captured_at else " Capture date not supplied; captured_at is the import time")
                + ("." if item.get("principal_doubt") and not captured_at else "") + item.get("principal_doubt", ""),
            })
            # A record site gives its own IDs, so only a page that somebody typed can come back under another one.
            if (page := item["source_url_or_path"]) and "://" not in page and all(title_and_page(row)) and (twin := titled.get(title_and_page(row))):
                doubled.append(f"{aid} has the title and the page of {twin}")
            artifacts.append(row)
            artifact_ids.append(aid)
            new_ids.append(aid)
            repeat_as, wanted = repeat_keys(source, item["id"], item["snapshot"])
            positions[aid] = len(artifacts)
            beside = pages.add(row, str(item["id"]))
            same = {twin for repeat_key in wanted for _, twin in twins.get((item["id"], repeat_key), ())[:21]}
            if same := sorted(same.union(pages.repeats(beside)), key=positions.__getitem__):
                repeats.append({"artifact_id": aid, "repeats": same[:20], **({"more_repeats": True} if len(same) > 20 else {})})
            for repeat_key in repeat_as:
                twins.setdefault((item["id"], repeat_key), []).append((len(artifacts), aid))
            added += 1

        if doubled:
            notes.append(f"{'. '.join(doubled[:10])}{f'. {len(doubled) - 10} more leads repeat one in this way' if len(doubled) > 10 else ''}. "
                         "Check whether this is the same find. If it is, count it once and name the other ID in reliability_notes")
        artifact_ids = list(dict.fromkeys(artifact_ids))
        reviewed = {
            prior[key]["artifact_id"]: prior[key]["status"].strip() for key in keyed_items if key in prior
            and re.sub(r"[\W_]+", "-", prior[key]["status"].casefold()).strip("-") not in ("", "lead-only", "unverified", "unknown")
        }
        complete = coverage["complete"] and not blocked
        if complete:
            result_status = "found" if artifact_ids else "not-found"
        else:
            result_status = "blocked" if blocked else "partial"

        log_key = fingerprint({
            "source": source, "query": data.get("query"), "coverage": {**written, "complete": coverage["complete"]},
            "artifacts": artifact_ids, "goal": research_goal, "input": fingerprint(search_data),
            **({"blocked": ""} if "blocked" in no_gaps else {}),  # An older import logged this word as a blocker.
        })
        log_marker = f"search_key={log_key}"
        input_file = input_path.expanduser().resolve()
        known_log = next((r for r in logs if holds_search_key(r.get("filters", ""), log_marker)), None)
        new_log = known_log is None
        digest = hashlib.sha256(raw_bytes).hexdigest()
        same_input = [r["search_id"] for r in logs if read_from(r.get("filters", ""), digest)] if new_log else []
        filled = {}
        if known_log:
            search_id = known_log["search_id"]
            stored = {f: [part.strip() for part in re.split("[,;]", known_log[f]) if part.strip()] for f in targets}
            if stored.get("target_person_ids") and {*stored["target_person_ids"]} < {*targets["target_person_ids"].split(";")}:
                people = ";".join(dict.fromkeys(stored["target_person_ids"] + targets["target_person_ids"].split(";")))
            else:
                people = ""
            if differing := [f for f, value in targets.items() if stored[f] and not {*value.split(";")} <= {*stored[f]} and not (people and f == "target_person_ids")]:
                raise RegisterError(f"{search_id} in {log_path.name} already records this search with another value in {', '.join(differing)}. "
                                    "Correct that row by hand, or repeat the import without the option.")
            filled = {f: value for f, value in targets.items() if not known_log[f].strip()} | ({"target_person_ids": people} if people else {})
            known_log.update(filled)
        else:
            search_number = next_number(logs, "search_id", "S-")
            while search_number in (taken := taken or mentioned_numbers(case))["S"]:
                search_number += 1
            search_id = f"S-{search_number:04d}"
            lrow = {f: "" for f in log_fields}
            imported_at, checked_at = utc_now(), check_date(data.get("captured_at"))
            lrow.update({
                "search_id": search_id,
                "timestamp": checked_at or imported_at,
                "research_goal": research_goal,
                **targets,
                "query": json.dumps(data.get("query"), ensure_ascii=False, sort_keys=True),
                "source_or_domain": {"familysearch": "familysearch.org", "gwar": "gwar.mil.ru"}.get(source)
                or data["source_or_domain"],
                "filters": json.dumps({
                    "key": log_marker,
                    "coverage": coverage,
                    # A full path would show the user's name and folders in a shared case.
                    "input": file_name if pages_read else input_file.relative_to(case).as_posix() if input_file.is_relative_to(case) else input_file.name,
                    "sha256": digest,
                    **({"captured_at": data["captured_at"], "imported_at": imported_at} if data.get("captured_at") else {}),
                    **({"index_state": data["index_state"]} if data.get("index_state", "").strip() else {}),
                }, ensure_ascii=False, sort_keys=True),
                "result_status": result_status,
                "artifact_ids": ";".join(artifact_ids),
                "blocker": page_gaps if pages_read else blocked if isinstance(blocked, str) else json.dumps(blocked, ensure_ascii=False) if blocked else "",
                "next_step": PAGE_SEARCH_STEP if pages_read else " ".join(filter(None, (
                    REVIEWED_STEP if artifact_ids and len(reviewed) == len(artifact_ids) else
                    "Verify originals, disambiguate candidates, and assign independence_group." if artifact_ids else "",
                    NO_COVERAGE_STEP if no_coverage and result_status == "partial" and (items or has_query) else NEXT_STEPS.get(result_status)))),
            })
            logs.append(lrow)
        written_at = str(data.get("captured_at") or "").strip()
        # A person can correct the day in the log. Then the day of the import stands in "filters" only.
        if not items and written_at and not check_date(data["captured_at"]) and (new_log or known_log["timestamp"] in known_log["filters"]):
            notes.append(f"'captured_at' in the search file is no full date or lies in the future, so {search_id} in {log_path.name} shows the day of the import. "
                         "Write the date of the search, such as 2026-05-04, in the timestamp of that row")

        if added or any(entry["saved"] for entry in placed):
            save_register(artifact_path, artifact_fields, artifacts)
        if new_log or filled:
            save_register(log_path, log_fields, logs)
        return {
            "added_artifacts": added,
            "artifact_ids": artifact_ids,
            "new_artifact_ids": new_ids,
            "already_reviewed": [{"artifact_id": aid, "status": status} for aid, status in reviewed.items()],
            "new_locations": placed,
            "possible_repeats": repeats,
            "added_search_log": new_log,
            "updated_search_log": bool(filled),
            "search_id": search_id,
            "same_input_as": same_input,
            "result_status": result_status,
            "claims_created": 0,
            "persons_created": 0,
            "relationships_created": 0,
            "notes": notes,
        }


def id_ranges(ids: list[str]) -> list[str]:
    """Join IDs that follow each other, such as "A-0001 to A-0150". Up to ten IDs, and a pair, stay as they are."""
    if len(ids) <= 10:
        return ids
    runs: list[list[str]] = []
    last = ("", -1)
    for aid in ids:
        match = re.fullmatch(r"(\D{1,10})([0-9]{1,18})", aid)
        now = (match[1], int(match[2])) if match else ("", -1)
        if match and now == (last[0], last[1] + 1):
            runs[-1].append(aid)
        else:
            runs.append([aid])
        last = now
    return [text for run in runs for text in ([f"{run[0]} to {run[-1]}"] if len(run) > 2 else run)]


def short_json(out: dict) -> str:
    """Write the result as JSON with one line for each topic. Leave out empty lists, except for the notes, and counts of files that were not created."""
    out = {name: value for name, value in out.items() if (name == "notes" or value not in ([], {}, "", None)) and not (name.endswith("_created") and not value)
           and not (name == "updated_search_log" and not value) and not (name == "artifact_ids" and value == out["new_artifact_ids"])}
    out.update({name: id_ranges(out[name]) for name in ("artifact_ids", "new_artifact_ids") if name in out})
    lines: dict[str, list[str]] = {}
    for name, value in out.items():
        topic = "search" if name in ("added_search_log", "updated_search_log", "search_id", "same_input_as", "result_status") else "created" if name.endswith("_created") else name
        lines.setdefault(topic, []).append(f"{json.dumps(name)}: {json.dumps(value, ensure_ascii=False)}")
    return "{\n  " + ",\n  ".join(", ".join(line) for line in lines.values()) + "\n}"


def case_folder(value: str) -> Path:
    # Path("") is the current folder, so an unset $CASE would write there.
    if not value.strip():
        raise argparse.ArgumentTypeError("The case folder is blank. Set the path, such as ~/family-cases/my-case. "
                                         "Use . for the current folder.")
    return Path(value)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], epilog=MANUAL_HELP,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--case-dir", required=True, type=case_folder, help="Existing initialized case directory")
    ap.add_argument("--input", required=True, type=Path, help="Search JSON (source: manual | familysearch | gwar), or the --json output of htr_search.py. See the manual example below")
    ap.add_argument("--research-goal", required=True, help="Research question addressed by this search")
    ap.add_argument("--person", action="append", metavar="ID", help="Person ID from person-register.csv that this search is about. Repeat it for more people")
    ap.add_argument("--language", help="Language or locale of the search, such as pl")
    args = ap.parse_args(argv)
    # Escape letters that a legacy console cannot print.
    if hasattr(sys.stdout, "reconfigure") and sys.stdout.errors == "strict":
        sys.stdout.reconfigure(errors="backslashreplace")
    try:
        out = register(args.case_dir, args.input, args.research_goal, args.person, args.language)
        print(short_json(out))
        for note in out["notes"]:
            print(f"Note: {note}.", file=sys.stderr)
        return 0
    except (RegisterError, OSError, ValueError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
