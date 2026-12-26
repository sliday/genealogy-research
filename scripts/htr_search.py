#!/usr/bin/env python3
"""Fuzzy multi-term search across local HTR/OCR page transcriptions.

Stdlib only. Reads line-level transcriptions in PAGE XML, ALTO XML, JSON, or
UTF-8 TXT (one file per page) and ranks candidate pages for manual image review.

Handles:
  - Latin diacritics (e.g., Ł→l, ą→a, ę→e, ü→u, ß→ss, ș→s, ț→t)
  - Pre-reform & modern Cyrillic (ѣ→е, і/ї→и, є→е, ѳ→ф, ё→е, ґ→г, ѵ→и, drops ъ/ь)
  - Mixed Latin/Cyrillic homoglyphs when searching Cyrillic terms
  - Hyphenated end-of-line word wraps
  - Slavic adjectival surname endings (-ski/-ska/-ский/-ская/-ского/...)
  - Configurable edit-distance tolerance

Triage only: always verify matched pages against the original scan image.
Zero hits never proves absence from the underlying document.

Usage:
  python3 scripts/htr_search.py pages_dir/ --term "Kulesza|Кулеша|Кулеш" --term "Иван|Jan" --json
"""
from __future__ import annotations

import argparse
import codecs
import csv
import heapq
import io
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

SUFFIXES = {".xml", ".json", ".txt"}
HYPHENS = ("-", "‐", "—", "–", "¬", "=", "\u00ad", "\u2011", "\u2e17")
IMAGE_SUFFIXES = {
    ".jpg", ".jpeg", ".jfif", ".png", ".tif", ".tiff", ".webp", ".jp2", ".gif", ".bmp", ".heic", ".heif", ".avif", ".djvu",
}
SYSTEM_FILES = {"thumbs.db", "desktop.ini"}
LATIN_TO_CYRILLIC = str.maketrans({
    "a": "а", "e": "е", "o": "о", "p": "р", "c": "с", "x": "х", "y": "у",
    "k": "к", "m": "м", "t": "т", "h": "н", "b": "в", "i": "и", "u": "и", "n": "п",
})
CYRILLIC_FOLD = (
    ("ѣ", "е"), ("і", "и"), ("ї", "и"), ("є", "е"), ("ѳ", "ф"), ("ё", "е"),
    ("й", "и"), ("ґ", "г"), ("ы", "и"), ("ъ", ""), ("ь", ""),
    ("ѵ", "и"), ("ѷ", "и"),
)
LATIN_EXTRA = (
    ("ł", "l"), ("ß", "ss"), ("ø", "o"), ("đ", "d"), ("æ", "ae"),
    ("œ", "oe"), ("ı", "i"), ("þ", "th"), ("ð", "d"),
)
CYRILLIC_RE = re.compile(r"[а-яѣієїѳґёѵѷ]")
CYRILLIC_ADJ = re.compile(r"(ск|цк)(ии|ая|ого|аго|ои|ою|ую|ие|их|ими|ому|ее|еи|а|и|е|о)$")
LATIN_ADJ = re.compile(r"(sk|ck)(iego|iej|ich|imi|im|ie|i|a|e|o)$")


def fold_latin(text: str) -> str:
    text = text.casefold()
    if text.isascii():
        return re.sub(r"[^a-z]", "", text)
    for old, new in LATIN_EXTRA:
        text = text.replace(old, new)
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"[^a-z]", "", stripped)


def fold_cyrillic(text: str) -> str:
    text = text.casefold().translate(LATIN_TO_CYRILLIC)
    for old, new in CYRILLIC_FOLD:
        text = text.replace(old, new)
    return re.sub(r"[^а-я]", "", text)


def is_cyrillic_term(text: str) -> bool:
    return bool(CYRILLIC_RE.search(text.casefold()))


def normalize_for_script(text: str, cyrillic: bool) -> str:
    return fold_cyrillic(text) if cyrillic else fold_latin(text)


def stem(normalized: str, cyrillic: bool) -> str:
    if cyrillic:
        out = CYRILLIC_ADJ.sub(r"\1", normalized)
        if out == normalized and len(normalized) >= 6:
            out = re.sub(r"[аеиоуя]$", "", normalized)
        return out
    out = LATIN_ADJ.sub(r"\1", normalized)
    if out == normalized and len(normalized) >= 6:
        out = re.sub(r"[aeiouy]$", "", normalized)
    return out


def default_edits(pattern: str) -> int:
    return 0 if len(pattern) <= 4 else len(pattern) // 4


@lru_cache(maxsize=32)
def _pattern_masks(pattern: str) -> tuple[dict[str, int], int, int]:
    # Myers' bit vectors encode the changes between adjacent edit distances.
    masks: dict[str, int] = {}
    for i, char in enumerate(pattern):
        masks[char] = masks.get(char, 0) | (1 << i)
    top = 1 << (len(pattern) - 1)
    return masks, top, (top << 1) - 1


def substring_distance(pattern: str, text: str) -> int:
    """Minimum Levenshtein distance from pattern to any substring of text."""
    if not pattern:
        return 0
    if not text:
        return len(pattern)
    masks, top, bits = _pattern_masks(pattern)
    positive, negative = bits, 0
    score = best = len(pattern)
    for char in text:
        equal = masks.get(char, 0)
        vertical = equal | negative
        horizontal = (((equal & positive) + positive) ^ positive) | equal
        plus = negative | ~(horizontal | positive)
        minus = positive & horizontal
        if plus & top:
            score += 1
        elif minus & top:
            score -= 1
            if score < best:
                best = score
                if best == 0:
                    return 0
        # A zero low bit makes the text prefix free. Keep the best endpoint.
        plus <<= 1
        positive = ((minus << 1) | ~(vertical | plus)) & bits
        negative = plus & vertical
    return best


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


class NoDoctypeTreeBuilder(ET.TreeBuilder):
    def doctype(self, name, public_id, system_id):
        raise ET.ParseError("XML DOCTYPE/ENTITY declarations are not permitted")


def _page_readings(element: ET.Element) -> list[str]:
    unicode_text = []
    plain_text = []
    for child in element:
        if _local(child.tag) != "TextEquiv":
            continue
        for value in child:
            if not value.text or not value.text.strip():
                continue
            if _local(value.tag) == "Unicode":
                unicode_text.append(value.text)
            elif _local(value.tag) == "PlainText":
                plain_text.append(value.text)
    return unicode_text or plain_text


def _page_word_runs(line: ET.Element) -> list[str]:
    # Keep one reading per word. A gap must not join text on opposite sides.
    runs = []
    words = []
    for word in line:
        if _local(word.tag) != "Word":
            continue
        readings = _page_readings(word)
        if readings:
            words.append(readings[0].strip())
        elif words:
            runs.append(" ".join(words))
            words = []
    if words:
        runs.append(" ".join(words))
    return runs


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field. Check the original transcription.")
    return fields


class ExportMetadata(ValueError):
    """An XML file that describes a Transkribus or METS export and holds no page text."""


def read_lines(
    path: Path, json_fields: list[str], text_encoding: str = "utf-8-sig", multipage: list[str] | None = None
) -> list[list[str]]:
    suffix = path.suffix.lower()
    if suffix == ".txt":
        text = path.read_text(encoding=text_encoding)
        if "\x00" in text:
            raise ValueError("Embedded NUL in text. Check the file encoding and specify --encoding.")
        if multipage is not None and sum(bool(part.strip()) for part in text.split("\f")) > 1:
            multipage.append(str(path))
        return [[line] for line in text.splitlines() if line.strip()]
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_fields)
        if isinstance(data, dict):
            if "lines" not in data:
                raise ValueError("JSON page object must contain a 'lines' array")
            data = data["lines"]
        if not isinstance(data, list):
            raise ValueError("JSON lines must be an array")
        lines: list[list[str]] = []
        fields = list(dict.fromkeys(json_fields))
        for row, item in enumerate(data, 1):
            if isinstance(item, str):
                variants = [item] if item.strip() else []
            elif isinstance(item, dict):
                if not any(k in item for k in fields):
                    raise ValueError(f"JSON row {row}: missing requested text fields ({fields})")
                variants = []
                for key in fields:
                    val = item.get(key)
                    if val is None:
                        continue
                    if not isinstance(val, str):
                        raise ValueError(f"JSON row {row}: field {key!r} must be a string")
                    if val.strip():
                        variants.append(val)
            else:
                raise ValueError(f"JSON row {row}: expected a string or object")
            for value in variants:
                if "\x00" in value:
                    raise ValueError(f"JSON row {row}: embedded NUL in text")
                try:
                    value.encode("utf-8")
                except UnicodeEncodeError:
                    raise ValueError(f"JSON row {row}: invalid Unicode in text") from None
            if variants:
                lines.append(variants)
        return lines
    if suffix != ".xml":
        raise ValueError("Unsupported format; expected .xml, .json, or .txt")
    parser = ET.XMLParser(target=NoDoctypeTreeBuilder())
    root = ET.fromstring(path.read_bytes(), parser=parser)
    if _local(root.tag) in {"mets", "trpDocMetadata"}:
        raise ExportMetadata("Export metadata without page text")
    if _local(root.tag) not in {"PcGts", "alto"}:
        raise ValueError("Expected PAGE XML (PcGts) or ALTO XML (alto)")
    pages = [el for el in root.iter() if _local(el.tag) == "Page"]
    if len(pages) != 1:
        raise ValueError("XML file must describe exactly one Page")
    lines = []
    for el in pages[0].iter():
        if _local(el.tag) == "TextLine":
            variants = _page_readings(el)
            if not variants and _local(root.tag) == "PcGts":
                variants = _page_word_runs(el)
            elif not variants:
                words = [s.get("CONTENT", "") for s in el if _local(s.tag) in {"String", "HYP"}]
                text = " ".join(w for w in words if w)
                if text.strip():
                    variants.append(text)
            if variants:
                lines.append(list(dict.fromkeys(variants)))
    return lines


def _located_lines(lines: list[list[str]], cyrillic: bool) -> Iterator[tuple[str, str, tuple[int, ...]]]:
    folded = [[(normalize_for_script(raw, cyrillic), raw) for raw in variants if raw] for variants in lines]
    for number, variants in enumerate(folded, 1):
        for normalized, raw in variants:
            yield normalized, raw, (number,)
    for number, (first_line, second_line) in enumerate(zip(folded, folded[1:]), 1):
        for start, first in first_line:
            if first.rstrip().endswith(HYPHENS):
                for end, second in second_line:
                    yield start + end, f"{first.strip()} | {second.strip()}", (number, number + 1)


def searchable(lines: list[list[str]], cyrillic: bool) -> list[tuple[str, str]]:
    return [(normalized, raw) for normalized, raw, _ in _located_lines(lines, cyrillic)]


@dataclass
class Term:
    label: str
    patterns: list[tuple[str, bool]]  # (stemmed_pattern, is_cyrillic)


@dataclass
class PageResult:
    page: str
    source_file: str = ""
    terms: dict[str, tuple[int, str]] = field(default_factory=dict)
    locations: dict[str, tuple[int, ...]] = field(default_factory=dict, init=False, repr=False, compare=False)
    other_lines: dict[str, int] = field(default_factory=dict, init=False, repr=False, compare=False)

    @property
    def score(self) -> tuple[int, int]:
        return (len(self.terms), -sum(d for d, _ in self.terms.values()))


def parse_terms(values: list[str]) -> list[Term]:
    terms: list[Term] = []
    groups: dict[tuple[str, bool], str] = {}
    for value in values:
        variants = [v.strip() for v in value.split("|")]
        if "" in variants:
            raise argparse.ArgumentTypeError("Empty spelling variant. Supply a spelling on each side of '|'.")
        patterns_set: set[tuple[str, bool]] = set()
        short = []
        for v in variants:
            cyr = is_cyrillic_term(v)
            pattern = stem(normalize_for_script(v, cyr), cyr)
            if len(pattern) >= 3:
                patterns_set.add((pattern, cyr))
            else:
                short.append(v)
        if short:
            rejected = ", ".join(map(repr, short))
            usable = "|".join(v for v in variants if v not in short)
            suggestion = f" Try --term {usable!r}." if usable else ""
            raise argparse.ArgumentTypeError(
                f"Term too short after stemming: {rejected}. Use at least three letters per stem.{suggestion}"
            )
        patterns = sorted(patterns_set)
        for pattern in patterns:
            if pattern in groups:
                raise argparse.ArgumentTypeError(
                    f"Duplicate search term: {value!r} shares pattern {pattern[0]!r} with {groups[pattern]!r}. "
                    "Keep spelling variants in one --term."
                )
            groups[pattern] = value
        terms.append(Term(variants[0], patterns))
    return terms


def term_notes(values: list[str]) -> list[str]:
    """Explain characters that a query drops, and word order that it requires."""
    dropped: dict[str, None] = {}
    ordered: list[str] = []
    split = ""
    for value in values:
        variants = [v.strip() for v in value.split("|")]
        orders = Counter(tuple(sorted(v.casefold().split())) for v in dict.fromkeys(variants))
        for v in variants:
            cyr = is_cyrillic_term(v)
            # The folds drop hard and soft signs and apostrophe letters on purpose.
            lost = "".join(
                ch if ch.isalnum() and unicodedata.category(ch) != "Lm" and ch not in "ъьЪЬ"
                and not normalize_for_script(ch, cyr) else " " for ch in v)
            for part in lost.split():
                dropped[f"{part!r} in {v!r}"] = None
            words = [w for w in v.split() if len(stem(normalize_for_script(w, cyr), cyr)) >= 3]
            if len(words) > 1 and orders[tuple(sorted(v.casefold().split()))] == 1:
                ordered.append(repr(v))
                split = split or " ".join(f"--term {w.strip(',;')!r}" for w in dict.fromkeys(words))
    notes = []
    if dropped:
        notes.append(f"Characters left out of the search: {_first(list(dropped))}. "
                     "The search compares basic letters of one script, Latin or Cyrillic.")
    if ordered:
        notes.append(f"Word order counts in {_first(ordered)}. "
                     f"If the words can stand in another order, use {split}.")
    return notes


def _first(names: list[str]) -> str:
    return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")


def _check_edit_limit(terms: list[Term], max_edits: int | None) -> None:
    if max_edits is None:
        return
    if max_edits < 0:
        raise ValueError("--max-edits must be non-negative")
    for term in terms:
        for pattern, _ in term.patterns:
            if max_edits >= len(pattern):
                raise ValueError(
                    f"--max-edits must be below {len(pattern)} for pattern {pattern!r} to avoid matching empty text"
                )


def _best_hit(
    term: Term, lines: list[list[str]], max_edits: int | None,
    cache: dict[bool, list[tuple[str, str, tuple[int, ...]]]],
) -> tuple[int, str, tuple[int, ...]] | None:
    # Keep the original pattern and line order for ties in both passes.
    for pattern, cyr in term.patterns:
        if cyr not in cache:
            unique = {}
            for entry in _located_lines(lines, cyr):
                unique.setdefault(entry[0], entry)
            cache[cyr] = list(unique.values())
        for normalized, raw, location in cache[cyr]:
            if pattern in normalized:
                return 0, raw, location

    best = None
    for pattern, cyr in term.patterns:
        limit = default_edits(pattern) if max_edits is None else max_edits
        if not limit:
            continue
        min_length = len(pattern) - limit
        for normalized, raw, location in cache[cyr]:
            if len(normalized) < min_length:
                continue
            dist = substring_distance(pattern, normalized)
            if dist == 1:
                return dist, raw, location
            if dist <= limit and (best is None or dist < best[0]):
                best = (dist, raw, location)
    return best


def count_other_lines(term: Term, lines: list[list[str]], max_edits: int | None, shown: tuple[int, ...]) -> int:
    """Count matching lines besides the one shown. A name wrapped over two lines counts once."""
    checked: dict[tuple[str, bool], bool] = {}
    found: set[tuple[int, ...]] = set()
    exact: Counter[tuple[int, ...]] = Counter()
    for cyr in dict.fromkeys(cyr for _, cyr in term.patterns):
        patterns = [p for p, script in term.patterns if script == cyr]
        for normalized, _, location in _located_lines(lines, cyr):
            key = (normalized, cyr)
            if key not in checked:
                checked[key] = any(p in normalized for p in patterns) or any(
                    limit and len(normalized) >= len(p) - limit and substring_distance(p, normalized) <= limit
                    for p in patterns for limit in [default_edits(p) if max_edits is None else max_edits]
                )
            if checked[key]:
                found.add(location)
                exact[location] = max(exact[location], sum(normalized.count(p) for p in patterns))
    single = {place for place in found | {shown} if len(place) == 1}
    return sum(
        place != shown and (place[0] not in shown if len(place) == 1 else (
            # A complete name beside the wrap must not hide the wrapped one.
            not any((n,) in single for n in place) or exact[place] > sum(exact[(n,)] for n in place)))
        for place in found
    )


def search_page(
    page: str, lines: list[list[str]], terms: list[Term], max_edits: int | None
) -> PageResult:
    _check_edit_limit(terms, max_edits)
    result = PageResult(page)
    cache: dict[bool, list[tuple[str, str, tuple[int, ...]]]] = {}
    for term in terms:
        hit = _best_hit(term, lines, max_edits, cache)
        if hit is not None:
            dist, raw, location = hit
            result.terms[term.label] = (dist, raw)
            result.locations[term.label] = location
    return result


def _supported(path: Path) -> bool:
    # macOS writes hidden "._" files beside the real ones on external drives.
    return not path.name.startswith(".") and path.suffix.lower() in SUFFIXES and path.is_file()


def find_unsearched(paths: list[Path], recursive: bool, files: list[Path]) -> tuple[list[str], list[str]]:
    """Name subfolders with pages left out of the search, and visible files in other formats."""
    searched = {p.resolve() for p in files}
    folders: dict[str, None] = {}
    skipped: dict[str, None] = {}
    for path in paths:
        try:
            if not path.is_dir():
                continue
            for item in sorted(path.rglob("*") if recursive else path.iterdir()):
                if any(part.startswith(".") for part in item.relative_to(path).parts):
                    continue
                if item.is_dir():
                    if not recursive and not item.is_symlink() and any(
                        _supported(p) and p.resolve() not in searched for p in item.rglob("*")
                    ):
                        folders[str(item)] = None
                elif item.suffix.lower() not in SUFFIXES | IMAGE_SUFFIXES and item.name.lower() not in SYSTEM_FILES:
                    skipped[str(item)] = None
        except OSError:
            continue  # collect_files reports a folder that it cannot read.
    return list(folders), list(skipped)


def collect_files(paths: list[Path], recursive: bool = False) -> tuple[list[Path], list[str]]:
    files: list[Path] = []
    errors: list[str] = []
    seen: set[Path] = set()
    for path in paths:
        try:
            if path.is_dir():
                iterator = path.rglob("*") if recursive else path.iterdir()
                cands = [p for p in sorted(iterator) if _supported(p)]
                if not cands:
                    errors.append(f"{path}: No supported transcription files (.xml, .json, .txt) found")
            elif path.is_file() and path.suffix.lower() in SUFFIXES:
                cands = [path]
            else:
                errors.append(f"{path}: file not found or unsupported extension")
                continue
            for cand in cands:
                ident = cand.resolve()
                if ident not in seen:
                    files.append(cand)
                    seen.add(ident)
        except OSError as exc:
            errors.append(f"{path}: {exc}")
    return files, errors


def read_known(path: Path) -> list[tuple[str, str]]:
    """Read pages and names that a person has verified on the image."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames or []
        if fields.count("file") != 1 or fields.count("term") != 1:
            raise ValueError("the CSV needs one 'file' column and one 'term' column")
        rows = []
        for row in reader:
            if any(row.get(None, ())):
                raise ValueError(f"line {reader.line_num}: more fields than the header. Quote a name that contains a comma")
            name, term = (row["file"] or "").strip(), (row["term"] or "").strip()
            if not name or not term:
                raise ValueError(f"line {reader.line_num}: fill in both file and term")
            if (name, term) not in rows:
                rows.append((name, term))
    if not rows:
        raise ValueError("the CSV has no rows")
    return rows


def check_known(
    rows: list[tuple[str, str]], files: list[Path], max_edits: int | None, json_fields: list[str], encoding: str
) -> dict:
    """Test how many verified names the same search settings recover."""
    found: list[dict] = []
    missed: list[dict] = []
    unchecked: list[dict] = []
    seen: set[tuple] = set()
    for name, value in rows:
        entry = {"file": name, "term": value}
        matches = [p for p in files if p.name == name] or [p for p in files if p.stem == name]
        try:
            if len(matches) != 1:
                raise ValueError(f"{len(matches)} input files match this name")
            terms = parse_terms([value])
            key = (matches[0].resolve(), tuple(terms[0].patterns))
            if key in seen:
                continue
            seen.add(key)
            lines = read_lines(matches[0], json_fields, text_encoding=encoding)
            if not any(fold_latin(raw) or fold_cyrillic(raw) for variants in lines for raw in variants):
                raise ValueError("no searchable Latin or Cyrillic text on this page")
            result = search_page(matches[0].stem, lines, terms, max_edits)
        except (argparse.ArgumentTypeError, ET.ParseError, ValueError, LookupError, OSError) as exc:
            unchecked.append({**entry, "reason": str(exc)})
            continue
        hit = result.terms.get(terms[0].label)
        if hit is None:
            missed.append(entry)
        else:
            found.append({**entry, "edits": hit[0], "matched_text": hit[1]})
    return {"known_total": len(found) + len(missed) + len(unchecked), "found_count": len(found), "missed_count": len(missed),
            "unchecked_count": len(unchecked), "found": found, "missed": missed, "unchecked": unchecked}


def main(argv: list[str] | None = None) -> int:
    # Escape letters that a legacy console cannot print. This form is also valid in JSON.
    if hasattr(sys.stdout, "reconfigure") and sys.stdout.errors == "strict":
        codecs.register_error("jsonescape", lambda exc: (json.dumps(exc.object[exc.start:exc.end])[1:-1], exc.end))
        sys.stdout.reconfigure(errors="jsonescape")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("paths", nargs="+", type=Path, help="Files or directories with recognized page text")
    ap.add_argument("--term", action="append",
                    help="Use at least three letters per stem. Separate variants with '|'. Repeat for multiple terms.")
    ap.add_argument("--known", type=Path, metavar="CSV",
                    help="Test the search on names you verified on the image. Columns: file, term. Use without --term.")
    ap.add_argument("--min-terms", type=int, default=1, help="Minimum distinct terms required per page")
    ap.add_argument("--max-edits", type=int, help="Set tolerance below each pattern length (default: 0 for <=4 chars, else len//4)")
    ap.add_argument("--json-field", action="append", dest="json_fields",
                    help="JSON line text field(s) to read (default: text)")
    ap.add_argument("-r", "--recursive", action="store_true", help="Recursively scan subdirectories")
    ap.add_argument("--encoding", default="utf-8-sig", help="Encoding for .txt files (default: utf-8-sig; e.g., cp1251)")
    ap.add_argument("--top", type=int, default=50, help="Maximum ranked pages to return (default: 50)")
    ap.add_argument("--locations", action="store_true", help="Count nonempty transcription lines from 1 for each hit")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args(argv)

    if bool(args.term) == bool(args.known):
        ap.error("Supply --term to search, or --known to test the search.")
    try:
        terms = parse_terms(args.term or [])
        _check_edit_limit(terms, args.max_edits)
    except (argparse.ArgumentTypeError, ValueError) as exc:
        ap.error(str(exc))
    if args.term and (args.min_terms < 1 or args.min_terms > len(terms)):
        ap.error("--min-terms must be between 1 and the number of distinct terms")
    if args.top < 0:
        ap.error("--top must be non-negative")
    if any(not field.strip() for field in args.json_fields or ()):
        ap.error("Supply a nonblank field name for --json-field.")
    try:
        io.TextIOWrapper(io.BytesIO(), encoding=args.encoding).close()
    except (LookupError, ValueError) as exc:
        ap.error(f"--encoding: {exc}")

    for note in term_notes(args.term or []):
        print(note, file=sys.stderr)

    files, input_errors = collect_files(args.paths, recursive=args.recursive)

    if args.known:
        try:
            known = read_known(args.known)
        except (OSError, ValueError, csv.Error) as exc:
            print(f"Error: {args.known}: {exc}", file=sys.stderr)
            return 2
        report = check_known(known, files, args.max_edits, args.json_fields or ["text"], args.encoding)
        report["input_errors"] = input_errors
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(f"Known names found: {report['found_count']} of {report['known_total']}")
            for entry in report["found"]:
                print(f"  found   {entry['file']}: {entry['term']} -> {entry['matched_text']} ({entry['edits']} edits)")
            for entry in report["missed"]:
                print(f"  missed  {entry['file']}: {entry['term']}")
            for entry in report["unchecked"]:
                print(f"  unchecked  {entry['file']}: {entry['term']} ({entry['reason']})")
            for error in input_errors:
                print(f"  input error  {error}")
        return 1 if report["unchecked"] or input_errors else 0

    unsearched, skipped = find_unsearched(args.paths, args.recursive, files)
    ranked: list[tuple[tuple[int, int], int, PageResult]] = []
    with_text = matched = 0
    empty: list[str] = []
    failed: list[str] = []
    multipage: list[str] = []
    metadata: list[Path] = []
    for path in files:
        try:
            lines = read_lines(path, args.json_fields or ["text"], text_encoding=args.encoding, multipage=multipage)
        except ExportMetadata:
            metadata.append(path)
            continue
        except (ET.ParseError, ValueError, LookupError, OSError) as exc:
            failed.append(f"{path}: {exc}")
            continue
        if not lines:
            empty.append(str(path))
            continue
        if not any(fold_latin(raw) or fold_cyrillic(raw) for variants in lines for raw in variants):
            failed.append(f"{path}: No searchable Latin or Cyrillic letters. Check the original scan.")
            continue
        with_text += 1
        res = search_page(path.stem, lines, terms, args.max_edits)
        if len(res.terms) < args.min_terms:
            continue
        matched += 1
        if args.top:
            res.source_file = str(path)
            if len(ranked) < args.top or res.score > ranked[0][0]:
                for term in terms:
                    if term.label in res.terms:
                        res.other_lines[term.label] = count_other_lines(
                            term, lines, args.max_edits, res.locations[term.label])
            # Earlier files win ties, even at the cutoff.
            entry = (res.score, -matched, res)
            if len(ranked) < args.top:
                heapq.heappush(ranked, entry)
            else:
                heapq.heappushpop(ranked, entry)

    if metadata:
        # An export folder without its pages must not count as searched.
        skipped_paths = set(metadata)
        with_pages = {parent for p in files if p not in skipped_paths for parent in p.parents}
        with_metadata = {parent for p in metadata for parent in p.parents}
        bare = [p for p in args.paths if p in with_metadata and p not in with_pages
                or p in skipped_paths and p.parent not in with_pages]
        for path in bare or (args.paths if len(metadata) == len(files) else []):
            input_errors.append(f"{path}: Only export metadata found. Supply the folder with the page files.")

    hits = [entry[2] for entry in sorted(ranked, reverse=True)]
    summary = {
        "pages_total": len(files) - len(metadata),
        "pages_with_text": with_text,
        "pages_without_text": empty,
        "pages_failed": failed,
        "input_errors": input_errors,
        "unsearched_folders": unsearched,
        "skipped_files": skipped,
        "metadata_files": [str(p) for p in metadata],
        "multipage_files": multipage,
        "input_coverage_complete": not (input_errors or failed or empty or unsearched or skipped),
        "pages_matched": matched,
        "matches_shown": len(hits),
        "min_terms": args.min_terms,
        "terms": [
            {
                "label": t.label,
                "patterns": [p for p, _ in t.patterns],
                "edit_limits": {
                    p: (default_edits(p) if args.max_edits is None else args.max_edits)
                    for p, _ in t.patterns
                },
            }
            for t in terms
        ],
    }

    location_note = (
        "Count nonempty transcription lines from 1 on each page. "
        "Check the original scan for source locators."
    )
    if args.json:
        if args.locations:
            summary["location_note"] = location_note
        matches = []
        for r in hits:
            details = {}
            for label, (edits, raw) in r.terms.items():
                details[label] = {"edits": edits, "line": raw}
                if r.other_lines[label]:
                    details[label]["other_matching_lines"] = r.other_lines[label]
                if args.locations:
                    details[label]["transcription_lines"] = r.locations[label]
            matches.append({"page": r.page, "source_file": r.source_file, "terms": details})
        summary["matches"] = matches
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 1 if failed or input_errors else 0

    print(f"Pages: {len(files) - len(metadata)}, with text: {with_text}, matched (>={args.min_terms} terms): {matched}")
    if matched > len(hits):
        print(f"Matches shown: {len(hits)}, omitted: {matched - len(hits)}. Increase --top to show more.")
    if empty:
        print(f"Pages without text ({len(empty)}): {', '.join(empty[:20])}{' ...' if len(empty) > 20 else ''}")
    if unsearched:
        print(f"Subfolders not searched ({len(unsearched)}): {', '.join(unsearched[:20])}"
              f"{' ...' if len(unsearched) > 20 else ''}. Add --recursive to search them.")
    if skipped:
        kinds = Counter(Path(name).suffix.lower() or "without extension" for name in skipped)
        print(f"Files in other formats not searched: {len(skipped)} "
              f"({', '.join(f'{count} {kind}' for kind, count in sorted(kinds.items()))}). "
              "Convert them to .txt, or list them with --json.")
    if metadata:
        print(f"Export metadata files skipped: {len(metadata)}.")
    if multipage:
        print(f"Text files with several pages ({len(multipage)}): {', '.join(multipage[:20])}"
              f"{' ...' if len(multipage) > 20 else ''}. Each counts as one page here. "
              "Split them at the form feeds into one file per page.")
    if args.max_edits is None:
        # A second form in the same script shows that the user has added spellings.
        exact = [t.label for t in terms if len({cyr for _, cyr in t.patterns}) == len(t.patterns)
                 and not any(default_edits(p) for p, _ in t.patterns)]
        if exact:
            print(f"Exact spelling only, because the search stem is short: {_first(exact)}. "
                  "Add other forms of the name, such as --term 'Anna|Anny'.")
    for err in input_errors + failed:
        print(f"Read error: {err}")
    if args.locations:
        print(location_note)
    for r in hits:
        entries = []
        for label, (edits, raw) in r.terms.items():
            lines_note = ""
            if args.locations:
                lines_note = f" [lines={'-'.join(map(str, r.locations[label]))}]"
            others = r.other_lines[label]
            more = f" (+{others} more line{'s' if others > 1 else ''})" if others else ""
            entries.append(f"{label} [edits={edits}]{lines_note} {raw!r}{more}")
        found = "; ".join(entries)
        print(f"{r.source_file}\t{len(r.terms)}/{len(terms)}\t{found}")
    print("Verify candidate pages on the original scan image. Zero matches never proves absence.")
    return 1 if failed or input_errors else 0


if __name__ == "__main__":
    sys.exit(main())
