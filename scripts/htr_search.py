#!/usr/bin/env python3
"""Fuzzy multi-term search across local HTR/OCR page transcriptions.

Stdlib only. Reads line-level transcriptions in PAGE XML, ALTO XML, JSON, or
UTF-8 TXT (one file per page) and ranks candidate pages for manual image review.

Handles:
  - Latin diacritics (e.g., Ł→l, ą→a, ę→e, ü→u, ß→ss, ș→s, ț→t)
  - Pre-reform & modern Cyrillic (ѣ→е, і/ї→и, є→е, ѳ→ф, ё→е, ґ→г, drops ъ/ь)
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
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

SUFFIXES = {".xml", ".json", ".txt"}
HYPHENS = ("-", "‐", "—", "–", "¬", "=")
LATIN_TO_CYRILLIC = str.maketrans({
    "a": "а", "e": "е", "o": "о", "p": "р", "c": "с", "x": "х", "y": "у",
    "k": "к", "m": "м", "t": "т", "h": "н", "b": "в", "i": "и", "u": "и", "n": "п",
})
CYRILLIC_FOLD = (
    ("ѣ", "е"), ("і", "и"), ("ї", "и"), ("є", "е"), ("ѳ", "ф"), ("ё", "е"),
    ("й", "и"), ("ґ", "г"), ("ы", "и"), ("ъ", ""), ("ь", ""),
)
LATIN_EXTRA = (
    ("ł", "l"), ("ß", "ss"), ("ø", "o"), ("đ", "d"), ("æ", "ae"),
    ("œ", "oe"), ("ı", "i"), ("þ", "th"), ("ð", "d"),
)
CYRILLIC_RE = re.compile(r"[а-яѣієїѳґё]")
CYRILLIC_ADJ = re.compile(r"(ск|цк)(ии|ая|ого|аго|ои|ою|ую|ие|их|ими|ому|ее|еи|а|и|е|о)$")
LATIN_ADJ = re.compile(r"(sk|ck)(iego|iej|ich|imi|im|ie|i|a|e|o)$")


def fold_latin(text: str) -> str:
    text = text.casefold()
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


def substring_distance(pattern: str, text: str) -> int:
    """Minimum Levenshtein distance from pattern to any substring of text."""
    if not pattern:
        return 0
    prev = [0] * (len(text) + 1)
    for i, pc in enumerate(pattern, 1):
        curr = [i] + [0] * len(text)
        for j, tc in enumerate(text, 1):
            curr[j] = min(prev[j - 1] + (pc != tc), prev[j] + 1, curr[j - 1] + 1)
        prev = curr
    return min(prev)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


class NoDoctypeTreeBuilder(ET.TreeBuilder):
    def doctype(self, name, public_id, system_id):
        raise ET.ParseError("XML DOCTYPE/ENTITY declarations are not permitted")


def read_lines(path: Path, json_fields: list[str], text_encoding: str = "utf-8-sig") -> list[list[str]]:
    suffix = path.suffix.lower()
    if suffix == ".txt":
        return [[line] for line in path.read_text(encoding=text_encoding).splitlines() if line.strip()]
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            if "lines" not in data:
                raise ValueError("JSON page object must contain a 'lines' array")
            data = data["lines"]
        if not isinstance(data, list):
            raise ValueError("JSON lines must be an array")
        lines: list[list[str]] = []
        for item in data:
            if isinstance(item, str):
                item.encode("utf-8")
                variants = [item] if item.strip() else []
            elif isinstance(item, dict):
                if not any(k in item for k in json_fields):
                    raise ValueError(f"JSON line object missing requested text fields ({json_fields})")
                variants = []
                for key in dict.fromkeys(json_fields):
                    val = item.get(key)
                    if val is None:
                        continue
                    if not isinstance(val, str):
                        raise ValueError(f"JSON field {key!r} must be a string")
                    val.encode("utf-8")
                    if val.strip():
                        variants.append(val)
            else:
                raise ValueError("JSON line entry must be a string or object")
            if variants:
                lines.append(variants)
        return lines
    if suffix != ".xml":
        raise ValueError("Unsupported format; expected .xml, .json, or .txt")
    parser = ET.XMLParser(target=NoDoctypeTreeBuilder())
    root = ET.fromstring(path.read_bytes(), parser=parser)
    if _local(root.tag) not in {"PcGts", "alto"}:
        raise ValueError("Expected PAGE XML (PcGts) or ALTO XML (alto)")
    pages = [el for el in root.iter() if _local(el.tag) == "Page"]
    if len(pages) != 1:
        raise ValueError("XML file must describe exactly one Page")
    lines = []
    for el in root.iter():
        if _local(el.tag) == "TextLine":
            variants = []
            for child in el:
                if _local(child.tag) == "TextEquiv":
                    for u in child:
                        if _local(u.tag) == "Unicode" and u.text and u.text.strip():
                            variants.append(u.text)
            if not variants:
                words = [s.get("CONTENT", "") for s in el if _local(s.tag) in {"String", "HYP"}]
                text = " ".join(w for w in words if w)
                if text.strip():
                    variants.append(text)
            if variants:
                lines.append(list(dict.fromkeys(variants)))
    return lines


def searchable(lines: list[list[str]], cyrillic: bool) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for variants in lines:
        for raw in variants:
            if raw:
                out.append((normalize_for_script(raw, cyrillic), raw))
    for first_line, second_line in zip(lines, lines[1:]):
        for first in first_line:
            if first.rstrip().endswith(HYPHENS):
                for second in second_line:
                    if second:
                        joined = normalize_for_script(first, cyrillic) + normalize_for_script(second, cyrillic)
                        out.append((joined, f"{first.strip()} | {second.strip()}"))
    return out


@dataclass
class Term:
    label: str
    patterns: list[tuple[str, bool]]  # (stemmed_pattern, is_cyrillic)


@dataclass
class PageResult:
    page: str
    source_file: str = ""
    terms: dict[str, tuple[int, str]] = field(default_factory=dict)

    @property
    def score(self) -> tuple[int, int]:
        return (len(self.terms), -sum(d for d, _ in self.terms.values()))


def parse_terms(values: list[str]) -> list[Term]:
    terms: list[Term] = []
    labels: set[str] = set()
    groups: set[tuple[tuple[str, bool], ...]] = set()
    for value in values:
        variants = [v.strip() for v in value.split("|") if v.strip()]
        patterns_set: set[tuple[str, bool]] = set()
        for v in variants:
            cyr = is_cyrillic_term(v)
            norm = normalize_for_script(v, cyr)
            if len(norm) >= 3:
                patterns_set.add((stem(norm, cyr), cyr))
        patterns = sorted(patterns_set)
        if not patterns:
            raise argparse.ArgumentTypeError(f"Term too short after normalization: {value!r}")
        if variants[0] in labels or tuple(patterns) in groups:
            raise argparse.ArgumentTypeError(f"Duplicate search term: {value!r}")
        labels.add(variants[0])
        groups.add(tuple(patterns))
        terms.append(Term(variants[0], patterns))
    return terms


def search_page(
    page: str, lines: list[list[str]], terms: list[Term], max_edits: int | None
) -> PageResult:
    result = PageResult(page)
    cache: dict[bool, list[tuple[str, str]]] = {}
    for term in terms:
        best: tuple[int, str] | None = None
        for pattern, cyr in term.patterns:
            if cyr not in cache:
                cache[cyr] = searchable(lines, cyr)
            limit = default_edits(pattern) if max_edits is None else max_edits
            for normalized, raw in cache[cyr]:
                if len(pattern) > len(normalized) + limit:
                    continue
                if pattern in normalized:
                    dist = 0
                elif limit == 0:
                    continue
                else:
                    dist = substring_distance(pattern, normalized)
                if dist <= limit and (best is None or dist < best[0]):
                    best = (dist, raw)
                if best is not None and best[0] == 0:
                    break
            if best is not None and best[0] == 0:
                break
        if best is not None:
            result.terms[term.label] = best
    return result


def collect_files(paths: list[Path], recursive: bool = False) -> tuple[list[Path], list[str]]:
    files: list[Path] = []
    errors: list[str] = []
    seen: set[Path] = set()
    for path in paths:
        try:
            if path.is_dir():
                iterator = path.rglob("*") if recursive else path.iterdir()
                cands = [p for p in sorted(iterator) if p.is_file() and p.suffix.lower() in SUFFIXES]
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("paths", nargs="+", type=Path, help="Files or directories with recognized page text")
    ap.add_argument("--term", action="append", required=True,
                    help="Search term; separate variants with '|'. Repeat for multiple co-occurring terms")
    ap.add_argument("--min-terms", type=int, default=1, help="Minimum distinct terms required per page")
    ap.add_argument("--max-edits", type=int, help="Override edit tolerance (default: 0 for <=4 chars, else len//4)")
    ap.add_argument("--json-field", action="append", dest="json_fields",
                    help="JSON line text field(s) to read (default: text)")
    ap.add_argument("-r", "--recursive", action="store_true", help="Recursively scan subdirectories")
    ap.add_argument("--encoding", default="utf-8-sig", help="Encoding for .txt files (default: utf-8-sig; e.g., cp1251)")
    ap.add_argument("--top", type=int, default=50, help="Maximum ranked pages to return (default: 50)")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args(argv)

    try:
        terms = parse_terms(args.term)
    except argparse.ArgumentTypeError as exc:
        ap.error(str(exc))
    if args.min_terms < 1 or args.min_terms > len(terms):
        ap.error("--min-terms must be between 1 and the number of distinct terms")
    if args.max_edits is not None and args.max_edits < 0:
        ap.error("--max-edits must be non-negative")
    if args.top < 0:
        ap.error("--top must be non-negative")

    files, input_errors = collect_files(args.paths, recursive=args.recursive)
    if not files and not input_errors:
        ap.error("No supported transcription files (.xml, .json, .txt) found")

    results: list[PageResult] = []
    empty: list[str] = []
    failed: list[str] = []
    for path in files:
        try:
            lines = read_lines(path, args.json_fields or ["text"], text_encoding=args.encoding)
        except (ET.ParseError, ValueError, UnicodeError, OSError) as exc:
            failed.append(f"{path}: {exc}")
            continue
        if not lines:
            empty.append(str(path))
            continue
        res = search_page(path.stem, lines, terms, args.max_edits)
        res.source_file = str(path)
        results.append(res)

    hits = [r for r in results if len(r.terms) >= args.min_terms]
    hits.sort(key=lambda r: r.score, reverse=True)
    summary = {
        "pages_total": len(files),
        "pages_with_text": len(results),
        "pages_without_text": empty,
        "pages_failed": failed,
        "input_errors": input_errors,
        "pages_matched": len(hits),
        "matches_shown": min(args.top, len(hits)),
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

    if args.json:
        summary["matches"] = [
            {
                "page": r.page,
                "source_file": r.source_file,
                "terms": {k: {"edits": d, "line": raw} for k, (d, raw) in r.terms.items()},
            }
            for r in hits[: args.top]
        ]
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 1 if failed or input_errors else 0

    print(f"Pages: {len(files)}, with text: {len(results)}, matched (>={args.min_terms} terms): {len(hits)}")
    if empty:
        print(f"Pages without text ({len(empty)}): {', '.join(empty[:20])}{' ...' if len(empty) > 20 else ''}")
    for err in input_errors + failed:
        print(f"Read error: {err}")
    for r in hits[: args.top]:
        found = "; ".join(f"{k} [edits={d}] {raw!r}" for k, (d, raw) in r.terms.items())
        print(f"{r.source_file}\t{len(r.terms)}/{len(terms)}\t{found}")
    print("Verify candidate pages on the original scan image. Zero matches never proves absence.")
    return 1 if failed or input_errors else 0


if __name__ == "__main__":
    sys.exit(main())
