#!/usr/bin/env python3
"""Fuzzy multi-term search across local HTR/OCR page transcriptions.

Stdlib only. Reads line-level transcriptions in PAGE XML, ALTO XML, JSON, or
UTF-8 TXT (one file per page) and ranks candidate pages for manual image review.
Reads a Markdown note (.md) if you name it or add --include-notes.

Handles:
  - Latin diacritics (e.g., Ł→l, ą→a, ę→e, ü→u, ß→ss, ș→s, ț→t)
  - Pre-reform & modern Cyrillic (ѣ→е, і/ї→и, є→е, ѳ→ф, ё→е, ґ→г, ѵ→и, ѡ→о, ѧ/ꙗ→я, ꙋ/ѹ→у, ѯ→кс, drops ъ/ь)
  - Mixed Latin/Cyrillic homoglyphs when searching Cyrillic terms, on pages with a Cyrillic letter
  - Cyrillic lookalike letters inside Latin words when searching Latin terms
  - Hyphenated word wraps, with the hyphen at the line end or the next line start
  - Word wraps without a hyphen (marked, exact spelling only, ranked below other hits)
  - Word wraps in transcriptions that number their lines, as "[1] ... Nowa" and "[2] kowska"
  - German umlauts and Danish ø written as two letters (Böhm finds Boehm, Bøgh finds Boegh), and Марья or Илья written Марія or Илія (exact spelling only)
  - Expansions that Transkribus stores for abbreviated words (marked, shown as written)
  - Slavic adjectival surname endings (-ski/-ska/-ский/-ская/-ского/...), also of short names, as Бѣлая and Бѣлаго for Белый
  - Latin case forms of names in -us, as Petri for Petrus and Olai for Olaus (exact spelling only)
  - Forms of short adjectival names, as Malá for Malý or Біла for Білий, and Polish forms that lose a vowel, as Krawca for Krawiec (exact spelling with a capital only)
  - Matches that run across a word boundary, as Anna in "Jan Nakonieczny" (marked, ranked below other hits)
  - Terms inside a longer word, as Jan in "Januarii", Nowak in "Nowakowski" or Иванов in "Селивановъ" (marked, shown and ranked after whole words)
  - Patronymics and derived surnames, as Иванов in "Ивановичъ", Иван in "Ивановъ", Peder in "Pedersen" or Adam in "Adamiec", and Karol in "Karolina" (marked the same way)
  - A name with an illegible part, as "Kow[illegible]ski", "Kow[...]ski", "Kow[?]ski", "Kow[--]ski", "Kow[illegible: 2 letters]ski", "Kow[unclear]ski", "Kow___ski", "Кул[неразб.]ша" or "Lewand[illegible]" (marked, ranked below full readings)
  - Editorial notes inside a name, as "Kowalski[sic]" or "Kow[tentative: a]lski"
  - Several terms on one page (among equal hits, pages with the terms on the same or near lines come first)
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
import hashlib
import heapq
import io
import json
import re
import shlex
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from functools import lru_cache
from itertools import zip_longest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

SUFFIXES = {".xml", ".json", ".txt"}
NOTE_SUFFIXES = {".md"}
HYPHENS = ("-", "‐", "—", "–", "¬", "=", "\u00ad", "\u2011", "\u2e17")
LINE_NUMBER = re.compile(r"\s*(?:\[([0-9]{1,4})\]\s*|([0-9]{1,4})[.):]\s+)(?=\S)")
LEADING_HYPHEN = re.compile(rf"\s*[{re.escape(''.join(HYPHENS))}]([^\W\d_])")
IMAGE_SUFFIXES = {
    ".jpg", ".jpeg", ".jfif", ".png", ".tif", ".tiff", ".webp", ".jp2", ".gif", ".bmp", ".heic", ".heif", ".avif", ".djvu",
}
TABLE_SUFFIXES = {".csv", ".tsv"}
SYSTEM_FILES = {"thumbs.db", "desktop.ini"}
# Hyphens and brackets can stand inside a word. A hyphen beside the line break joins the parts of one word.
CAPITALS = "".join(filter(str.isupper, map(chr, range(0x530))))
WORD_GAP = re.compile(rf"[\s,;:/|]+|(?<=[^\W\d_{CAPITALS}])[.!?…]+(?=[{CAPITALS}])")
WRAP_GAP = re.compile(rf"\s?[{re.escape(''.join(HYPHENS))}] \| | \| (?=[{re.escape(''.join(HYPHENS))}])")
LATIN_TO_CYRILLIC = str.maketrans({
    "a": "а", "e": "е", "o": "о", "p": "р", "c": "с", "x": "х", "y": "у",
    "k": "к", "m": "м", "t": "т", "h": "н", "b": "в", "i": "и", "u": "и", "n": "п",
})
# Letters that look the same in both scripts. Text recognition mixes them within one word.
CYRILLIC_TO_LATIN = str.maketrans("АВЕКМНОРСТУХІЈЅаекморстухіјѕ", "ABEKMHOPCTYXIJSaekmopctyxijs")
MIXED_SCRIPT = re.compile(r"[a-zß-ɏ][а-яѐ-ӿ]|[а-яѐ-ӿ][a-zß-ɏ]", re.I)
ABBREVIATION = re.compile(r"(?<![\w-])abbrev\s*\{([^{}]*)\}")
MIXED_WORD = re.compile(r"[^\W\d_]+")
CYRILLIC_ONLY_SHAPE = re.compile(r"[\u0400-\u04ff]")
LATIN_LETTER = re.compile(r"[A-Za-zÀ-ÖØ-öø-ɏ]")
# Scripts that the folds drop, from Greek and Hebrew to Georgian and Chinese.
OTHER_SCRIPT = re.compile("[\u0370-\u03ff\u0530-\u1c7f\u1f00-\u1fff\u2e80-\ua63f\ua800-\uab2f\uab70-\ufaff\ufb07-\ufdff\ufe70-\ufefc]")
OLD_VOWELS = re.compile("[ѡѧ]", re.I)
LATIN_ONLY_SHAPE = re.compile(r"[dfgilnqrvwzß-ɏ]", re.I)
CYRILLIC_FOLD = (
    ("ѣ", "е"), ("і", "и"), ("ї", "и"), ("є", "е"), ("ѳ", "ф"), ("ё", "е"),
    ("й", "и"), ("ґ", "г"), ("ы", "и"), ("ъ", ""), ("ь", ""),
    ("ѵ", "и"), ("ѷ", "и"), ("ѡ", "о"), ("ѧ", "я"),
    ("ꙗ", "я"), ("ꙋ", "у"), ("ѹ", "у"), ("ѯ", "кс"),
)
LATIN_EXTRA = (
    ("ł", "l"), ("ß", "ss"), ("ø", "o"), ("đ", "d"), ("æ", "ae"),
    ("œ", "oe"), ("ı", "i"), ("þ", "th"), ("ð", "d"),
)
CYRILLIC_RE = re.compile(r"[а-яѣієїѳґёѵѷѡѧ]")
CYRILLIC_ADJ = re.compile(r"(ск|цк)(ии|ая|ого|аго|ои|ою|ую|ие|их|ими|ому|ее|еи|а|и|е|о)$")
# Longer case endings and forms for a wife or daughter: Nowakowej, Nowakówna, Kowalskiemu, Müllersche.
LONG_ENDINGS = re.compile(r"ow(?:n[aey]|nie|nej|ej|ie)|iem[iu]|inej|i?an(?:ka|ki|ke|ce)|sche[mnrs]?|ово[ию]")
# After a name in -ov or -ev these letters make a patronymic. A surname takes others: Ивановымъ, Ивановыхъ.
PATRONYMIC = re.compile(r"(?:ич[а-я]{0,3}|н(?:а|и|е|у|ои|ою))|(?:i(?:t?ch|cz|tsch|c)[a-z]{0,3}|(?<=v)n(?:a|y|i|e|u|o[ijy]|o[ijy]?u))")
# A given name with one of these endings is a surname, such as Fernández, Williamson, Janik or Іванюк.
DERIVED = re.compile(r"u?ez|sen|s?son|ia?k[aiu]?|i?uk[aiu]?|(?:[ияюу]|[чщ]у)к[аиу]?"
                     # Dative Іванові, Polish Janowi, Czech wife Nováková and Polish wife Ковальчуковой are forms of the same name.
                     r"|[sc]k(?:i|a|y|e|u|iego|iej|iemu|im|ich|imi|ie|ego|eho|ou)|[сц]к(?:ии|ая|ого|аго|ому|ои|ою|ую|им|их|ими|ие|а|у|е|и)"
                     r"|ов(?:[ауе]|[ио]м|их|ими)?|ев(?:[ауе]|[ио]м|их|ими|о[ию])?|[oe]v(?:[iy]mi?|[iy]k?h|o[ijy])?|ev[aeu]|[oe]ff"
                     # Adamek, Adamiec, Романець and Péterfi.
                     r"|i?e[ck](?:a|owi|iem)?|ff?(?:i|y|ia)|ец|ц(?:я|ю|а|у|ем|еви)")
# These letters turn the name of a man into that of a woman, as in Karolina and Wilhelmine.
FEMININE_NAME = re.compile(r"in(?:a|y|e|ie|o|en|ens|es)|ин(?:а|ы|и|е|у|ои|ою)")
# These words before a surname name a branch of the same family or village, as in Nowokowalski.
PLACE_PREFIXES = frozenset(("nowo", "staro", "ново", "старо"))
# After a given name in s these letters make a surname, as in Hansen and Nielsen.
AFTER_S = frozenset(("en", "ens", "ene"))
GAP_MARK = (r"[\[(](?:illegible|gap|\.{2,}|…|nieczyt(?:eln[aey]|\.)?|unles(?:erlich|bar|\.)|нрзб\.?|неразб(?:орчиво|\.)?|нерозб(?:ірливо|\.)?"
            r"|illis(?:ible|\.)|ileg(?:ible|\.)|illeggibil[ei]|ne[cč]\u030c?iteln[eé]\u0301?|nečitateľné|ul(?:æ|ae|e)seligt?|ol[aä]\u0308?sligt?"
            r"|unclear|nicht lesbar|не ?читается|ne[cč]\u030c?itko|olvashatatlan|(?-i:x{2,})|-{2,}|[–—]+)"
            # A length or a sign of doubt can follow, as in [illegible: 2 letters] and [illegible?].
            r"(?: ?: ?[^\[\]()\n]{1,30}|,? \d{1,2}(?:-\d{1,2})?(?: [^\W\d_]{1,15}\.?)?)?(?: ?\?)?[\])]")
# An illegible part inside a word. Three dots before a capital end a sentence.
GAP = re.compile(rf"(?<=[^\W\d_])(?:{GAP_MARK}|…|\.{{3,}}|_{{2,}})(?=[^\W\d_])", re.I)
# A name can also lose its first or last letters. There, dots end a sentence and [?] marks a doubtful reading.
NAME_GAP = re.compile(rf"(?<=[^\W\d_])(?:{GAP_MARK}|(?:[\[(]\?{{1,3}}[\])]|…|\.{{3,}}|_{{2,}})(?=[^\W\d_]))|{GAP_MARK}(?=[^\W\d_])", re.I)
GAP_LABEL = re.compile(GAP_MARK, re.I)
GAP_SIGN = re.compile(rf"{GAP_MARK}|[\[(]\?{{1,3}}[\])]", re.I)
BLANK_PAGE = re.compile(r"\b(?:blank|empty|vacat|leere?[nrs]?|pust(?:[aeyoą]|ej)|prázdn[áéýouě]{1,2}|пуст(?:ая|ой|ые|а|о|і|ий)|порожн(?:я|ій|є|і|ьо)|без записей)\b", re.I)
WORD_END = re.compile(r"[ \t\n/]|\Z")
# Notes of the person who transcribed the page. The letters of a tentative reading stay.
EDITOR_NOTE = re.compile(r"[\[(]sic ?!?[\])]|\[(?:tentative|предположительно)(?: ?:([^\[\]]*))?\]", re.I)
WILDCARD = re.compile(r"(?<=[^\W\d_])\.?\*+|(?<!\*)\*+(?=[^\W\d_])")
UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ø": "oe"})
# An added spelling takes these case endings only. Boehmann, Boehme and Илияна are other names.
RESPELLED_ENDINGS = (frozenset(("", "s", "es", "a", "u", "i", "em", "om", "owi", "ie", "ami", "ach")),
                     frozenset(("", "а", "у", "е", "и", "ом", "им", "ем", "ои", "ою", "их", "ам", "ами", "ах", "ими", "ови")))
LATIN_ENDINGS = frozenset(("us", "i", "o", "um"))
# Kraus and Klaus are no Latin forms, but Paulus, Matthaeus and Nicolaus are.
LATIN_NAME = re.compile(r"[a-z]{3,}(?<!a)us|[a-z]{5,}aus|olaus")
# The stem of Белый or Малый is too short to match without its ending. These endings make a whole word of it.
SHORT_ADJ = re.compile(r"(?:ый|ий|ой|ая)$", re.I)
SHORT_ADJ_ENDINGS = frozenset(("ии", "ои", "ая", "ое", "ие", "ия", "аго", "ого", "его", "ую", "ою", "ому", "ему", "им", "их", "ими"))
# A Ukrainian name such as Білий has short endings too: Біла, Білу. Russian "была" would look the same without its ы.
UKRAINIAN_LETTER = re.compile("[іїєґ]", re.I)
UKRAINIAN_ENDINGS = frozenset(("а", "у", "и"))
# Malý, Mały, Łysy and Nowy. Mary, Tony and Löwy are no adjectives.
SHORT_LATIN_ADJ = re.compile(r"[^\W\d_]{3}ý|(?=.{0,2}[łśżźćńąę])[^\W\d_]{3}y|[^\W\d_äöüß]{2}wy", re.I)
SHORT_LATIN_ENDINGS = frozenset("a e i y ej ou ym ych ymi eho emu ego".split())
# Polish names that lose a vowel in their case forms: Krawiec, Krawca. The change of rz, ci and dzi comes with it.
FLEETING = ((re.compile("(.{2,})rzec"), r"\1rc"), (re.compile("(.{3,})iec"), r"\1c"), (re.compile("(.{2,}z)ec"), r"\1c"),
            (re.compile("(.{2,})cie[nń]"), r"\1tni"), (re.compile("(.{2,})dzie[nń]"), r"\1dni"), (re.compile("(.{3,})ie[nń]"), r"\1ni"),
            (re.compile("(.{2,}cz)eń"), r"\1ni"),
            (re.compile("(.{2,})cioł"), r"\1tl"), (re.compile("(.{2,})ioł"), r"\1l"), (re.compile("(.{1,})rzeł"), r"\1rl"), (re.compile("(.{2,}z)eł"), r"\1l"))
FLEETING_ENDINGS = frozenset("a owi em u e y i om ami ach owie owa owej owna owny ownie".split())
FEMININE_ENDINGS = frozenset(("я", "и", "ю", "е", "еи", "ею"))
SOFT_VOWEL = re.compile("ь(?=[аеиоуюяєії])")
LATIN_ADJ = re.compile(r"(sk|ck)(iego|iej|ich|imi|im|ie|i|a|e|o)$")


def _read_as_latin(match: re.Match[str]) -> str:
    """Replace Cyrillic lookalikes in a word that only Latin can spell. Leave a doubtful word as it is."""
    word = match[0].translate(CYRILLIC_TO_LATIN)
    return word if LATIN_ONLY_SHAPE.search(match[0]) and not CYRILLIC_ONLY_SHAPE.search(word) else match[0]


def fold_latin(text: str) -> str:
    if text.isascii():
        return re.sub(r"[^a-z]", "", text.casefold())
    if MIXED_SCRIPT.search(text):
        text = MIXED_WORD.sub(_read_as_latin, text)
    return _fold_one_script(text)


def _fold_one_script(text: str) -> str:
    text = text.casefold()
    for old, new in LATIN_EXTRA:
        text = text.replace(old, new)
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", text))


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


def _aligned(readings: list[str], region: object) -> list[list[str]]:
    """Pair the lines of alternative readings by number. Note which readings hold each line."""
    rows = []
    for row in zip_longest(*(text.splitlines() for text in readings), fillvalue=""):
        variants: dict[str, RegionLine] = {}
        for number, text in enumerate(row):
            if not text.strip():
                continue
            if text not in variants:
                line = variants[text] = RegionLine(text)
                line.region, line.readings = region, set()
            variants[text].readings.add(number)
        if variants:
            rows.append(list(variants.values()))
    return rows


class Expanded(str):
    """A line with its abbreviations expanded. Hits show the written line."""

    written: str


class RegionLine(str):
    """A line from one or more alternative readings of a region."""

    region: object
    readings: set[int]


def _same_reading(first: str, second: str) -> bool:
    """Reject two lines of one region that no single reading holds together."""
    return not (isinstance(first, RegionLine) and isinstance(second, RegionLine) and first.region is second.region
                and not first.readings & second.readings)


def _written(text: str) -> str:
    return text.written if isinstance(text, Expanded) else text


def _expanded(text: str, custom: str) -> list[Expanded]:
    """Apply the expansions in a PAGE 'custom' attribute, such as 'abbrev {offset:0; length:4;expansion:Johannes;}'."""
    found = []
    for match in ABBREVIATION.finditer(custom):
        values = {key.strip(): value for key, _, value in (part.partition(":") for part in match[1].split(";"))}
        # Transkribus writes a space or semicolon inside a value as \u0020 or \u003b.
        expansion = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), values.get("expansion", "")).strip()
        try:
            start, length = int(values.get("offset", "")), int(values.get("length", ""))
            expansion.encode("utf-8")
        except ValueError:
            continue
        if expansion and start >= 0 and length > 0 and start + length <= len(text):
            found.append((start, start + length, expansion))
    parts, end = [], 0
    for start, stop, expansion in sorted(found):
        if start >= end:
            parts += [text[end:start], expansion]
            end = stop
    line = Expanded("".join(parts) + text[end:])
    line.written = text
    return [line] if line != text else []


def _region_lines(region: ET.Element) -> list[list[str]]:
    """Split the text of a region into lines, unless its lines or inner regions hold text of their own."""
    readings = _page_readings(region)
    if not readings or any(
            _page_readings(el) or _page_word_runs(el)
            for el in region.iter() if el is not region and _local(el.tag) in {"TextLine", "TextRegion", "TableCell"}):
        return []
    return _aligned(readings, region)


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


class CropNote(ValueError):
    """A JSON note that evidence_crop.py saved beside a crop. It holds no page text."""


def _encoding_advice(data: bytes, exc: UnicodeDecodeError) -> str:
    """Name the likely encoding of a text file that is not valid UTF-8."""
    message = f"Not valid UTF-8 (byte 0x{exc.object[exc.start]:02x} at position {exc.start})."
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return f"{message} The file starts like UTF-16. Try --encoding utf-16."
    text = data.decode("utf-8", "replace")
    broken = text.count("\ufffd")
    if sum(ch > "\x7f" for ch in text) - broken > broken:
        return f"{message} Most of it reads as UTF-8, so the file may be damaged. Export or copy the page again."
    high = [byte for byte in data if byte > 0x7f]
    # Older Cyrillic encodings write nearly each letter as a high byte. Latin ones do so for accents alone.
    if len(high) > 2 * sum(chr(byte).isalpha() for byte in data if byte <= 0x7f) and len(high) >= 5:
        # Lowercase letters fill the top 32 bytes of cp1251, and capitals the 32 below. KOI8-R has them reversed.
        letters, small = (sum(byte >= start for byte in high) for start in (0xc0, 0xe0))
        others = "" if letters > 0.85 * len(high) and (small * 2 >= len(high) or not small) else ", koi8-r or cp866"
        return (f"{message} Its letters fit an older Cyrillic encoding. Try --encoding cp1251{others}. "
                "Then check that the text looks right.")
    return (f"{message} The file may use an older Windows encoding. Try --encoding cp1250 for Polish or Czech, "
            "cp1252 for German or French, or cp1251 for Russian. Then check that the text looks right.")


def _utf16_advice(data: bytes) -> str:
    """Name the byte order of UTF-16 text without a mark. There, one byte of each space or Latin letter is zero."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return " The file starts like UTF-16. Try --encoding utf-16."
    first, second = data[::2].count(0), data[1::2].count(0)
    if max(first, second) * 40 < len(data) or min(first, second) * 10 > max(first, second):
        return ""
    return f" It may be UTF-16. Try --encoding utf-16-{'le' if second > first else 'be'}."


@lru_cache(maxsize=8)
def _single_byte(encoding: str) -> bool:
    if codecs.lookup(encoding).name.startswith("utf"):
        return False
    return len(bytes(range(256)).decode(encoding, "replace")) == 256


def _utf8_text(data: bytes) -> str | None:
    """Decode a page that holds UTF-8 although the user named an older encoding."""
    if data.isascii():
        return None
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    # 'ß»' and 'Ü»' in cp1252 also form valid UTF-8, but of scripts that this search does not read.
    return None if re.search(r"[\u0590-\u07ff]", text) else text


def _missing_fields(row: int, item: dict, data: list, fields: list[str]) -> str:
    message = f"JSON row {row}: missing requested text fields ({fields})."
    if not item:
        return f"{message} The row holds no fields."
    message += f" Fields found: {', '.join(map(repr, list(item)[:10]))}{', ...' if len(item) > 10 else ''}."
    texts = [k for k, v in item.items() if isinstance(v, str) and v.strip() and k.lower() not in ("error", "errors")]
    if texts:
        # The longest text is the likeliest reading. Other rows may still need the fields asked for.
        used = [k for k in fields if any(isinstance(other, dict) and k in other for other in data)]
        likely = max(texts, key=lambda k: len(item[k]))
        options = " ".join(f"--json-field {shlex.quote(k)}" for k in [*used, likely])
        message += f" If {likely!r} holds the text, use {options}."
    return message


def _missing_text(data: dict, fields: list[str]) -> str:
    """Name the keys of a JSON page without text. A long or unusual key can hold private text."""
    message = f"JSON page object has neither a 'lines' array nor text in the requested fields ({fields})."
    plain = [key for key in data if re.fullmatch(r"[^\W\d][\w-]{0,29}", key)]
    named = plain[:10]
    others = len(data) - len(named)
    found = ", ".join([*map(repr, named), *([f"{others} other{'s' if others > 1 else ''}"] if others else [])])
    message += f" Keys found: {found}." if data else " It has no keys."
    texts = [key for key in plain if isinstance(data[key], str) and data[key].strip() and key.lower() not in ("error", "errors", "message")]
    if texts:
        likely = max(texts, key=lambda key: len(data[key]))
        message += f" If {likely!r} holds the text, use --json-field {shlex.quote(likely)}."
    return message


ERROR_REPLY = "The file is a web page or an error message. Download the page text again"


def _is_error_reply(text: str) -> bool:
    """Tell whether a text file holds a login page or the JSON error of a server instead of a transcription."""
    opening = text[:200].lstrip("\ufeff \t\r\n")[:1]
    if opening == "<":
        from hash_artifact import HTML_START
        return HTML_START.match(text[:4096].lstrip("\ufeff").encode("utf-8", "replace")) is not None
    if opening != "{" or len(text) > 100_000:
        return False
    try:
        data = json.loads(text.lstrip("\ufeff"))
    except (ValueError, RecursionError):
        return False
    return isinstance(data, dict) and any(data.get(key) for key in ("error", "errors", "message")) and not data.keys() & {"text", "lines"}


def _is_refusal(data: object, fields: list[str]) -> bool:
    """Tell whether a JSON object is an error message, and no field that the user asked for holds page text."""
    from hash_artifact import is_error_object
    if not is_error_object(data):
        return False
    asked = [key for key in fields if key in data and key.lower() not in ("error", "errors")]
    # Without a request for the error itself, an empty text field stands for a page without text.
    return not asked or len(asked) < sum(key in data for key in fields) and not any(isinstance(data[key], str) and data[key].strip() for key in asked)


HEADING_RULE = re.compile(r"[=*#_~–—-]{2}|[\[<|#]")
PAGE_HEADING = re.compile(
    r"^[ \t=*#_~|<>\[(+–—-]{0,80}(?:page|seite|strona|страница|сторінка|лист|folio|fol\.)[ \t]{0,3}[.:#№]?[ \t]{0,3}(\d{1,5})(?:([rv])|[ \t]{0,2}(?:of|/|z|von|из)[ \t]{0,2}\d{1,5})?"
    r"[ \t=*#_~|<>\])+.:–—-]{0,80}\r?$", re.I | re.M)


def _has_page_headings(text: str) -> bool:
    """Tell whether three headings such as '=== Page 7 ===' follow each other with rising numbers.

    Without rule signs, the numbers must rise in small steps, because an index names pages at random.
    """
    before = rising = 0
    for match in PAGE_HEADING.finditer(text):
        number = 2 * int(match[1]) + (match[2] in ("v", "V"))
        rising = rising + 1 if before and 0 < number - before <= (6 if not HEADING_RULE.search(match[0]) else number) else 0
        if rising == 2:
            return True
        before = number
    return False


def read_lines(
    path: Path, json_fields: list[str], text_encoding: str = "utf-8-sig", multipage: list[str] | None = None,
    utf8_files: list[str] | None = None, image_names: dict[Path, str] | None = None,
    empty_lines: dict[Path, tuple[int, int]] | None = None, file_lines: dict[Path, list[int]] | None = None,
) -> list[list[str]]:
    suffix = path.suffix.lower()
    if suffix == ".txt" or suffix in NOTE_SUFFIXES:
        text = _utf8_text(path.read_bytes()) if _single_byte(text_encoding) else None
        if text is None:
            try:
                text = path.read_text(encoding=text_encoding)
            except UnicodeDecodeError as exc:
                if not codecs.lookup(text_encoding).name.startswith("utf-8"):
                    raise
                raise ValueError(_encoding_advice(path.read_bytes(), exc)) from None
        elif utf8_files is not None:
            utf8_files.append(str(path))
        if "\x00" in text:
            raise ValueError("Embedded NUL in text. Check the file encoding and specify --encoding."
                             + _utf16_advice(path.read_bytes()))
        if suffix == ".txt" and _is_error_reply(text):
            raise ValueError(ERROR_REPLY)
        if multipage is not None and (sum(bool(part.strip()) for part in text.split("\f")) > 1 or _has_page_headings(text)):
            multipage.append(str(path))
        if file_lines is not None:
            file_lines[path] = numbers = []
            number = 1
            for line in text.splitlines(keepends=True):
                if line.strip():
                    numbers.append(number)
                number += line[-1] in "\r\n"  # Editors start no line at the other signs that Python splits at.
        return [[line] for line in text.splitlines() if line.strip()]
    if suffix == ".json":
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            raise ValueError("Not valid UTF-8. Save it as UTF-8. The --encoding option applies to .txt files.") from None
        try:
            data = json.loads(text, object_pairs_hook=_unique_fields)
        except ValueError:
            if _is_error_reply(text):
                raise ValueError(ERROR_REPLY) from None
            raise
        page = None
        # The strings of a 'lines' array are lines already.
        split_strings = not isinstance(data, dict)
        if isinstance(data, dict):
            if "lines" not in data:
                if {"region_id", "image_sha256", "box_pixels"} <= data.keys():
                    raise CropNote("This is a crop note without page text")
                if not any(data.get(key) is None or isinstance(data[key], str) for key in json_fields if key in data):
                    raise ValueError(ERROR_REPLY if _is_refusal(data, json_fields) else _missing_text(data, json_fields))
                if _is_refusal(data, json_fields):
                    raise ValueError(ERROR_REPLY)
                page, data = data, [data]
            else:
                data = data["lines"]
        if not isinstance(data, list):
            raise ValueError("JSON lines must be an array")
        if data and page is None and {"error", "errors"} & set(json_fields) and all(_is_refusal(item, json_fields) for item in data):
            raise ValueError(ERROR_REPLY)
        if multipage is not None and len({str(row["page"]) for row in data if isinstance(row, dict) and isinstance(row.get("page"), (int, str)) and row["page"] != ""}) > 1:
            multipage.append(str(path))
        lines: list[list[str]] = []
        fields = list(dict.fromkeys(json_fields))
        for row, item in enumerate(data, 1):
            if isinstance(item, str):
                variants = [item] if item.strip() else []
            elif isinstance(item, dict):
                if not any(k in item for k in fields):
                    raise ValueError(_missing_fields(row, item, data, fields))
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
            if page is not None or (split_strings or isinstance(item, dict)) and any(len(value.splitlines()) > 1 for value in variants):
                lines.extend(_aligned(variants, item))
            elif variants:
                lines.append(variants)
        return lines
    if suffix != ".xml":
        raise ValueError("Unsupported format; expected .xml, .json, or .txt")
    parser = ET.XMLParser(target=NoDoctypeTreeBuilder())
    data = path.read_bytes()
    try:
        root = ET.fromstring(data, parser=parser)
        page_root = _local(root.tag).lower() != "html"
    except ET.ParseError:
        from hash_artifact import HTML_START
        if not HTML_START.match(data[:4096]):
            raise
        page_root = False
    if not page_root:
        raise ValueError(ERROR_REPLY)
    if _local(root.tag) in {"mets", "trpDocMetadata"}:
        raise ExportMetadata("Export metadata without page text")
    if _local(root.tag) not in {"PcGts", "alto"}:
        raise ValueError("Expected PAGE XML (PcGts) or ALTO XML (alto)")
    pages = [el for el in root.iter() if _local(el.tag) == "Page"]
    if len(pages) != 1:
        raise ValueError("XML file must describe exactly one Page")
    image_name = pages[0].get("imageFilename", "").strip()
    if image_names is not None and image_name and _local(root.tag) == "PcGts":
        image_names[path] = image_name
    if image_names is not None and _local(root.tag) == "alto" and (image_name := _alto_image(root)):
        image_names[path] = image_name
    lines = []
    total = blank = 0
    covered: set[ET.Element] = set()  # The text of a region stands for its empty lines.
    for el in pages[0].iter():
        if _local(el.tag) in {"TextRegion", "TableCell"} and _local(root.tag) == "PcGts":
            if found := _region_lines(el):
                lines.extend(found)
                covered.update(line for line in el.iter() if _local(line.tag) == "TextLine")
        elif _local(el.tag) == "TextLine":
            total += 1
            variants = _page_readings(el)
            if variants and "abbrev" in (custom := el.get("custom", "")):
                variants += _expanded(variants[0], custom)
            if not variants and _local(root.tag) == "PcGts":
                variants = _page_word_runs(el)
            elif not variants:
                words = [s.get("CONTENT", "") for s in el if _local(s.tag) in {"String", "HYP"}]
                text = " ".join(w for w in words if w)
                if text.strip():
                    variants.append(text)
            if variants:
                lines.append(list(dict.fromkeys(variants)))
            elif el not in covered:
                blank += 1
    if empty_lines is not None and lines and blank:
        empty_lines[path] = (blank, total)
    return lines


def _alto_image(root: ET.Element) -> str:
    """Return the scan's file name from an ALTO header, without its folder."""
    for source in root.iter():
        if _local(source.tag) == "sourceImageInformation":
            for el in source:
                value = (el.text or "").strip()
                if _local(el.tag) == "fileName" and value:
                    if "://" not in value:
                        if value.lower().startswith("file:"):
                            value = re.split("[?#]", value)[0]
                        return re.split(r"[/\\]", value)[-1]
                    # An image server gives each scan the same last name.
                    scheme, _, rest = re.split("[?#]", value)[0].partition("://")
                    name = rest.partition("/")[2].rsplit("/", 1)[-1]  # The host part can hold a login.
                    return "" if scheme.lower() != "file" and re.match(r"(default|native)\.", name) else name
    return ""


def _unnumbered(first: str, second: str) -> tuple[str, str]:
    """Drop the line numbers of two lines if the second number follows the first."""
    if (one := LINE_NUMBER.match(first)) and (two := LINE_NUMBER.match(second)) and int(two[1] or two[2]) == int(one[1] or one[2]) + 1:
        return first[one.end():], second[two.end():]
    return first, second


def _hyphen_wrap(first: str, second: str) -> bool:
    """Tell whether a hyphen joins two lines. List items with a hyphen before each capital stay apart."""
    if first.rstrip().endswith(HYPHENS):
        return True
    first, second = _unnumbered(first, second)
    if not (opening := LEADING_HYPHEN.match(second)):
        return False
    item = LEADING_HYPHEN.match(first)
    return not (item and item[1].isupper() and opening[1].isupper())


def _without_notes(raw: str) -> str:
    """Drop [sic] and the label of [tentative: a] from a line."""
    if "[" not in raw and "(" not in raw:
        return raw
    return EDITOR_NOTE.sub(lambda match: (match[1] or "").strip(), raw)


def _folds(raw: str, cyrillic: bool) -> Iterator[tuple[str, str]]:
    """Fold a line. Where a doubtful letter was replaced, add the fold without it, so no match depends on the guess."""
    text = _without_notes(raw)
    if not cyrillic and not text.isascii() and not MIXED_SCRIPT.search(text):  # Most lines. One slow search is enough.
        yield _fold_one_script(text), raw
        return
    folded = normalize_for_script(text, cyrillic)
    yield folded, raw
    if text.isascii() or not (OLD_VOWELS if cyrillic else MIXED_SCRIPT).search(text):
        return
    without = normalize_for_script((OLD_VOWELS if cyrillic else CYRILLIC_ONLY_SHAPE).sub("", text), cyrillic)
    if without != folded:
        yield without, raw


def _joined(first: str, second: str) -> str:
    written = f"{_written(first).strip()} | {_written(second).strip()}"
    if not isinstance(first, Expanded) and not isinstance(second, Expanded):
        return written
    line = Expanded(f"{first.strip()} | {second.strip()}")
    line.written = written
    return line


def _located_lines(lines: list[list[str]], cyrillic: bool) -> Iterator[tuple[str, str, tuple[int, ...]]]:
    folded = [[fold for raw in variants if raw for fold in _folds(raw, cyrillic)] for variants in lines]
    for number, variants in enumerate(folded, 1):
        for normalized, raw in variants:
            yield normalized, raw, (number,)
    for number, (first_line, second_line) in enumerate(zip(folded, folded[1:]), 1):
        opened = [entry for entry in second_line if LEADING_HYPHEN.match(entry[1]) or LINE_NUMBER.match(entry[1])]
        for start, first in first_line:
            for end, second in second_line if first.rstrip().endswith(HYPHENS) else opened:
                if _hyphen_wrap(first, second) and _same_reading(first, second):
                    yield start + end, _joined(first, second), (number, number + 1)


def _written_text(text: str) -> bool:
    return bool(text.strip()) and not isinstance(text, Expanded)


def _opens_with_capital(word: str) -> bool:
    return next((ch.isupper() for ch in word if ch.isalpha()), False)


def _unmarked_wraps(lines: list[list[str]], cyrillic: bool) -> Iterator[tuple[str, str, tuple[int, ...]]]:
    """Join the last word of a line to the first word of the next one where both can be parts of one word."""
    for number, (first_line, second_line) in enumerate(zip(lines, lines[1:]), 1):
        for first in filter(_written_text, first_line):
            tail = first.rsplit(None, 1)[-1]
            if tail.casefold().endswith((",", ";", ".", "!", "?", "ъ")):  # The hard sign closes an old Russian word.
                continue
            start = normalize_for_script(tail, cyrillic)
            # A name starts with a capital. A lowercase word such as 'na' or 'деревни' stands alone.
            if len(start) < 2 or not _opens_with_capital(tail):
                continue
            for second in filter(_written_text, second_line):
                if not _same_reading(first, second):
                    continue
                head = _unnumbered(first, second)[1].split(None, 1)[0]
                if (_opens_with_capital(head) and not (head.isupper() and tail.isupper())) or _hyphen_wrap(first, second) \
                        or is_cyrillic_term(tail) != is_cyrillic_term(head):
                    continue
                yield start + normalize_for_script(head, cyrillic), f"{first.strip()} | {second.strip()}", (number, number + 1)


def searchable(lines: list[list[str]], cyrillic: bool) -> list[tuple[str, str]]:
    return [(normalized, raw) for normalized, raw, _ in _located_lines(lines, cyrillic)]


@dataclass
class Term:
    label: str
    patterns: list[tuple[str, bool]]  # (stemmed_pattern, is_cyrillic)
    gaps: dict[tuple[str, bool], set[int]] = field(default_factory=dict)  # Word boundaries inside each pattern.
    # Added spellings and their case endings. None stands for the endings of an adjective. They match without edits.
    respelled: dict[tuple[str, bool], frozenset[str] | None] = field(default_factory=dict)
    # Endings that count only in a word with a capital, because Malá and Marca are also ordinary words.
    capital: dict[tuple[str, bool], frozenset[str]] = field(default_factory=dict)
    complete: set[tuple[str, bool]] = field(default_factory=set)  # Patterns that kept the last vowel of the name.

    def limit(self, pattern: tuple[str, bool], max_edits: int | None) -> int:
        if pattern in self.respelled:
            return 0
        return default_edits(pattern[0]) if max_edits is None else max_edits


@dataclass
class PageResult:
    page: str
    source_file: str = ""
    terms: dict[str, tuple[int, str]] = field(default_factory=dict)
    locations: dict[str, tuple[int, ...]] = field(default_factory=dict, init=False, repr=False, compare=False)
    other_lines: dict[str, list[tuple[int, ...]]] = field(default_factory=dict, init=False, repr=False, compare=False)
    loose_lines: dict[str, int] = field(default_factory=dict, init=False, repr=False, compare=False)
    line_span: int = field(default=0, init=False, repr=False, compare=False)
    unmarked: set[str] = field(default_factory=set, init=False, repr=False, compare=False)
    expanded: set[str] = field(default_factory=set, init=False, repr=False, compare=False)
    crossing: set[str] = field(default_factory=set, init=False, repr=False, compare=False)
    inside: set[str] = field(default_factory=set, init=False, repr=False, compare=False)
    gapped: set[str] = field(default_factory=set, init=False, repr=False, compare=False)
    image_file: str = field(default="", init=False, repr=False, compare=False)

    @property
    def score(self) -> tuple[int, float]:
        # A join without a hyphen or across words, or a name with a gap, is a guess, so it ranks below a hit at any edit distance.
        # A hit inside a longer word only breaks a tie.
        return (len(self.terms), -sum(d for d, _ in self.terms.values())
                - 1000 * (len(self.unmarked) + len(self.crossing) + len(self.gapped)) - len(self.inside) / 1000)

    @property
    def rank(self) -> tuple[int, float, int]:
        """Order pages by terms found, then by how exact the hits are, then by how near the terms stand."""
        return (*self.score, -self.line_span)

    def is_loose(self, label: str) -> bool:
        """Tell whether a hit may show another name."""
        return self.terms[label][0] > 0 or any(label in marked for marked in (self.unmarked, self.crossing, self.inside, self.gapped))


def _respelled(variant: str, cyrillic: bool) -> str:
    """Write Марья as Мария, and Böhm as Boehm."""
    text = unicodedata.normalize("NFC", variant).casefold()
    return SOFT_VOWEL.sub("и", text) if cyrillic else text.translate(UMLAUTS)


def parse_terms(values: list[str]) -> list[Term]:
    terms: list[Term] = []
    groups: dict[tuple[str, bool], str] = {}
    spellings: list[list[str]] = []
    for value in values:
        variants = [v.strip() for v in value.split("|")]
        if "" in variants:
            raise argparse.ArgumentTypeError("Empty spelling variant. Supply a spelling on each side of '|'.")
        patterns_set: set[tuple[str, bool]] = set()
        gaps: dict[tuple[str, bool], set[int]] = {}
        short = []
        complete = set()
        for v in variants:
            cyr = is_cyrillic_term(v)
            pattern = stem(normalize_for_script(v, cyr), cyr)
            if pattern == normalize_for_script(v, cyr):
                complete.add((pattern, cyr))
            if len(pattern) >= 3:
                patterns_set.add((pattern, cyr))
                gaps.setdefault((pattern, cyr), set()).update(
                    _gap_offsets(re.split(r"[\W\d_]+", unicodedata.normalize("NFC", v)), cyr)[1])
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
        terms.append(Term(variants[0], patterns, gaps, complete=complete))
        spellings.append(variants)
    for term, variants in zip(terms, spellings):
        for v in variants:
            cyr = is_cyrillic_term(v)
            text = _respelled(v, cyr)
            whole = normalize_for_script(text, cyr)
            base = (CYRILLIC_ADJ if cyr else LATIN_ADJ).sub(r"\1", whole)
            endings = RESPELLED_ENDINGS[cyr] if base == whole else None
            if cyr and endings and (feminine := re.fullmatch("(.*и)(?:[яюеи]|е[ию])", whole)):  # Марія, Маріи, Марію
                base, endings = feminine[1], FEMININE_ENDINGS
            pattern = (base, cyr)
            # A spelling that the user gave keeps its own rules, also in another term.
            if whole != normalize_for_script(v, cyr) and groups.keys().isdisjoint((pattern, (stem(whole, cyr), cyr))):
                term.respelled[pattern] = endings
                term.gaps.setdefault(pattern, set()).update(_gap_offsets(re.split(r"[\W\d_]+", text), cyr)[1])
            whole = normalize_for_script(v, cyr)
            written = unicodedata.normalize("NFC", v)
            capital = frozenset()
            if cyr and len(whole) == 5 and SHORT_ADJ.search(written):
                pattern, endings = (whole[:3], cyr), SHORT_ADJ_ENDINGS
                if UKRAINIAN_LETTER.search(written):
                    capital = UKRAINIAN_ENDINGS
                    endings |= capital
            elif not cyr and len(whole) == 4 and SHORT_LATIN_ADJ.fullmatch(written):
                pattern, endings = (whole[:3], cyr), SHORT_LATIN_ENDINGS
                capital = endings
            elif not cyr and (base := next((fold_latin(rule.sub(new, written.casefold())) for rule, new in FLEETING if rule.fullmatch(written.casefold())), "")):
                pattern, endings = (base, cyr), FLEETING_ENDINGS
                capital = endings
            elif not cyr and LATIN_NAME.fullmatch(whole):
                pattern, endings = (whole[:-2], cyr), LATIN_ENDINGS
            else:
                continue
            if pattern not in groups and pattern not in term.respelled:
                own = groups[stem(whole, cyr), cyr]
                term.respelled[pattern] = frozenset(e for e in endings if groups.get((stem(pattern[0] + e, cyr), cyr), own) == own)
                term.capital[pattern] = capital
                term.gaps.setdefault(pattern, set()).update(_gap_offsets(re.split(r"[\W\d_]+", written), cyr)[1])
        term.patterns += sorted(term.respelled)
    return terms


def _stemmed(text: str) -> str:
    cyr = is_cyrillic_term(text)
    return stem(normalize_for_script(text, cyr), cyr)


def _split_term(parts: list[str]) -> list[list[str]]:
    """Group the names in one term. Near spellings of a script share a group. One group per script holds one name."""
    groups: dict[bool, list[list[str]]] = {}
    for part in parts:
        cyr, base = is_cyrillic_term(part), _stemmed(part)
        near, others = [], []
        for group in groups.get(cyr, []):
            fits = any(substring_distance(*sorted((base, _stemmed(p)), key=len, reverse=True)) <= max(1, len(base) // 3) for p in group)
            (near if fits else others).append(group)
        groups[cyr] = [*others, [*(p for group in near for p in group), part]]
    if all(len(found) == 1 for found in groups.values()):
        return [parts]
    return sorted((sorted(group, key=parts.index) for found in groups.values() for group in found), key=lambda group: parts.index(group[0]))


OPERATOR = re.compile(r"(?<!\S)(?:OR|AND|NOT|ИЛИ|И)(?!\S)")


def _operators(text: str) -> str:
    """Return a command in place of a query with OR, AND or NOT between two names, or ''."""
    if not OPERATOR.search(text):
        return ""
    groups, left_out, before = [[[]]], set(), ""
    for word in re.sub("[()\"“”„]", " ", text).split():
        if not OPERATOR.fullmatch(word):
            groups[-1][-1].append(word)
            continue
        # At the start or end, or beside an initial, such a word belongs to the name.
        if len(_stemmed(" ".join(groups[-1][-1]))) < 3 and before != "AND":
            return ""
        if word in ("OR", "ИЛИ"):
            groups[-1].append([])
        else:
            groups.append([[]])
            if word == "NOT":
                left_out.add(len(groups) - 1)
        before = word
    if not before or len(_stemmed(" ".join(groups[-1][-1]))) < 3:
        return ""
    kept = [[name for name in map(" ".join, group) if len(_stemmed(name)) >= 3] for number, group in enumerate(groups) if number not in left_out]
    return " ".join(f"--term {'|'.join(group)!r}" for group in kept if group)


def term_notes(values: list[str]) -> list[str]:
    """Explain characters that a query drops, and word order that it requires."""
    dropped: dict[str, None] = {}
    ordered: list[str] = []
    joined: list[str] = []
    different = False
    starred: dict[str, None] = {}
    split = ""
    operators: dict[str, str] = {}
    for value in values:
        variants = [v.strip() for v in value.split("|")]
        operators.update((v, command) for v in variants if (command := _operators(v)))
        parts = {v: [p.strip() for p in re.split("[/,;]", v) if len(_stemmed(p)) >= 3] for v in variants}
        listed = [v for v in variants if len(parts[v]) > 1]
        if listed:
            names = _split_term(list(dict.fromkeys(p for v in variants for p in (parts[v] if v in listed else [v]))))
            different = different or len(names) > 1
            joined.append(f"{_first([repr(v) for v in listed])} (use {' '.join('--term ' + repr('|'.join(name)) for name in names)})")
        orders = Counter(tuple(sorted(v.casefold().split())) for v in dict.fromkeys(variants))
        for v in variants:
            if WILDCARD.search(v):
                starred[f"{v!r} as {WILDCARD.sub('', v)!r}"] = None
            cyr = is_cyrillic_term(v)
            # The folds drop hard and soft signs and apostrophe letters on purpose.
            lost = "".join(
                ch if ch.isalnum() and unicodedata.category(ch) != "Lm" and ch not in "ъьЪЬ"
                and not normalize_for_script(ch, cyr) else " " for ch in v)
            for part in lost.split():
                dropped[f"{part!r} in {v!r}"] = None
            words = [w for w in v.split() if len(stem(normalize_for_script(w, cyr), cyr)) >= 3]
            if v not in listed and v not in operators and len(words) > 1 and orders[tuple(sorted(v.casefold().split()))] == 1:
                ordered.append(repr(v))
                split = split or " ".join(f"--term {w.strip(',;')!r}" for w in dict.fromkeys(words))
    notes = []
    if operators:
        text, command = next(iter(operators.items()))
        notes.append(f"OR, AND and NOT do not work inside a term, so the search reads each of these as one name: {_first(list(map(repr, operators)))}. "
                     f"Only '|' separates spellings or names. For {text!r}, use {command}."
                     + (" Give each name that must stand on the page its own --term, with --min-terms." if " --term " in command else "")
                     + (" The search cannot leave a name out." if " NOT " in text else ""))
    if joined:
        notes.append(f"Only '|' separates spellings, so the search reads each of these as one name: {_first(joined)}. "
                     "For different names, use one --term each."
                     + (" For spellings of one name, put '|' between them." if different else ""))
    if starred:
        notes.append(f"An asterisk (*) is no wildcard here and has no effect. The search reads {_first(list(starred))}. "
                     "List the spellings with '|' instead, such as --term 'Kowalski|Kowalewski'.")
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
        for pattern, cyr in term.patterns:
            if max_edits >= len(pattern) and (pattern, cyr) not in term.respelled:
                raise ValueError(
                    f"--max-edits must be below {len(pattern)} for pattern {pattern!r} to avoid matching empty text"
                )


def _for_page(terms: list[Term], lines: list[list[str]]) -> list[Term]:
    """Drop Cyrillic patterns on a page without a Cyrillic letter. There, the lookalike fold invents matches."""
    if not any(cyr for term in terms for _, cyr in term.patterns) or any(
            CYRILLIC_ONLY_SHAPE.search(raw) for variants in lines for raw in variants):
        return terms
    return [replace(term, patterns=[p for p in term.patterns if not p[1]]) for term in terms]


@lru_cache(maxsize=65536)
def _word_fold(word: str, cyrillic: bool, reading: int) -> str:
    return [fold for fold, _ in _folds(word, cyrillic)][reading]


def _gap_offsets(parts: list[str], cyrillic: bool, reading: int = 0) -> tuple[str, list[int]]:
    """Fold text part by part. Return the whole fold and the offset after each part."""
    text, offsets, size = [], [], 0
    for part in parts:
        text.append(_word_fold(part, cyrillic, reading))
        size += len(text[-1])
        offsets.append(size)
    return "".join(text), offsets


@lru_cache(maxsize=4096)
def _inner_starts(word: str, cyrillic: bool, reading: int) -> frozenset[int]:
    """Return the folded offsets where a name starts inside a word: behind a hyphen, or at a capital as in 'ЯнИванов'."""
    cuts = [n for n in range(1, len(word)) if word[n - 1] in HYPHENS or word[n].isupper() and not word[n - 1].isupper()]
    return frozenset(_gap_offsets([word[a:b] for a, b in zip([0, *cuts], cuts)], cyrillic, reading)[1])


WHOLE, ENDING, INSIDE, CROSSING, GAPPED = range(5)


def _word_parts(raw: str, location: tuple[int, ...]) -> list[str]:
    if len(location) == 2 and (number := LINE_NUMBER.match(raw)):
        following = int(number[1] or number[2]) + 1
        raw = re.sub(rf" \| (?:\[0*{following}\]\s*|0*{following}[.):]\s+)(?=\S)", " | ", raw, count=1)
    if len(location) == 2:
        raw = WRAP_GAP.sub("", raw)
    raw = _without_notes(raw)
    return WORD_GAP.split(GAP.sub(" ", raw) if _may_have_gap(raw) else raw)


def _may_have_gap(raw: str) -> bool:
    return "…" in raw or "..." in raw or "__" in raw or ("[" in raw or "(" in raw) and GAP_SIGN.search(raw) is not None


def _gap_hits(term: Term, lines: list[list[str]]) -> Iterator[tuple[str, tuple[int, ...]]]:
    """Find words with an illegible part whose readable parts fit a search term."""
    for number, variants in enumerate(lines, 1):
        for raw in variants:
            if _may_have_gap(raw) and any(
                    _fits_gap(NAME_GAP.split(word), pattern) for word in WORD_GAP.split(GAP_LABEL.sub("[...]", _without_notes(raw))) if _may_have_gap(word) for pattern in term.patterns):
                yield raw, (number,)


def _fits_gap(parts: list[str], pattern: tuple[str, bool]) -> bool:
    text, cyr = pattern
    if len(parts) < 2 or not text.startswith(normalize_for_script(parts[0][:8], cyr)[:1]):
        return False
    head, *middle, tail = (normalize_for_script(part, cyr) for part in parts)
    known = len(head) + sum(map(len, middle))
    if not text.startswith(head) or known + len(tail) < 5:
        return False
    # Without its start or its end, a name needs five letters and half of the pattern.
    needed = 0 if head and tail else max(5, (len(text) + 1) // 2) - known
    at = len(head)
    for part in middle:
        if (at := text.find(part, at)) < 0:
            return False
        at += len(part)
    if not tail:
        return needed <= 0
    # The stem has lost the ending of the name, but the page shows it.
    return any(size >= needed and text.endswith(tail[:size]) and at + size <= len(text)
               and (size == len(tail) or stem(tail, cyr) == tail[:size] or tail[size:] in RESPELLED_ENDINGS[cyr] or tail[size:] in tuple("aeiouyаеиоуя"))
               for size in range(1, min(len(tail), len(text)) + 1))


@lru_cache(maxsize=65536)
def _is_form(token: str, pattern: str, cyrillic: bool, endings: frozenset[str]) -> bool:
    """Tell whether a token without a space holds the pattern with one of its endings as a word."""
    return any(fold.startswith(pattern) and fold[len(pattern):] in endings
               for word in WORD_GAP.split(token) for fold, _ in _folds(word, cyrillic))


def _may_fit(term: Term, pattern: tuple[str, bool], raw: str, location: tuple[int, ...]) -> bool:
    """Rule out most lines for an added spelling at little cost. A wrap, a note, a gap or a full name needs the full check."""
    endings = term.respelled.get(pattern)
    if endings is None or len(location) > 1 or "[" in raw or "(" in raw or "__" in raw or "..." in raw or "…" in raw \
            or any(offset < len(pattern[0]) for offset in term.gaps.get(pattern, ())):
        return True
    return any(_is_form(token, *pattern, endings) for token in raw.split())


def _word_fit(term: Term, pattern: tuple[str, bool], raw: str, location: tuple[int, ...]) -> int:
    """Tell how the best exact match in a line fits its words. A short pattern must also start its word."""
    parts = _word_parts(raw, location)
    allowed = term.gaps.get(pattern, set())
    long = len(pattern[0]) > 4
    best = CROSSING
    # Most lines hold no doubtful letter, so both readings are equal.
    single = raw.isascii() or not (OLD_VOWELS if pattern[1] else MIXED_SCRIPT).search(" ".join(parts))
    for reading in (0,) if single else (0, -1):
        text, offsets = _gap_offsets(parts, pattern[1], reading)
        start = text.find(pattern[0])
        while start >= 0:
            end = start + len(pattern[0])
            first = at = bisect_right(offsets, start)
            while at < len(offsets) and offsets[at] < end and offsets[at] - start in allowed:
                at += 1
            if at == len(offsets) or offsets[at] >= end:
                rest = offsets[at] - end if at < len(offsets) else 0
                if pattern in term.respelled:
                    if start != (offsets[first - 1] if first else 0):
                        start = text.find(pattern[0], start + 1)
                        continue
                    word = text[start:offsets[at]] if at < len(offsets) else text[start:]
                    endings = term.respelled[pattern]
                    fits = (CYRILLIC_ADJ if pattern[1] else LATIN_ADJ).sub(r"\1", word) == pattern[0] if endings is None \
                        else word[len(pattern[0]):] in endings
                    if fits and word[len(pattern[0]):] in term.capital.get(pattern, ()):
                        fits = _opens_with_capital(parts[first]) and "ы" not in parts[first].casefold()
                    if fits:
                        return ENDING if rest else WHOLE
                    start = text.find(pattern[0], start + 1)
                    continue
                begin = offsets[first - 1] if first else 0
                opens = start == begin or long and (
                    start - begin in _inner_starts(parts[first], pattern[1], reading)
                    or start - begin <= 5 and text[begin:start] in PLACE_PREFIXES)
                if rest == 0 and opens:
                    return WHOLE
                # A case ending is short. The longest adjectival one, as in 'Buskiego', has four letters.
                # No ending starts with a double n, as the rest of Marianna does after Maria.
                # A patronymic or a derived surname is another name.
                derived = rest and rest <= 6 and (
                    DERIVED.fullmatch(text, end, offsets[at])
                    or pattern in term.complete and pattern[0][-1] not in "aeiouyаеиоуя" and FEMININE_NAME.fullmatch(text, end, offsets[at])
                    or text[end:offsets[at]] == "ив" and re.search("[іi]в", parts[at], re.I)  # Романів, a surname from Роман.
                    or pattern[0][-1] == "s" and text[end:offsets[at]] in AFTER_S
                    or pattern[0].endswith(("ов", "ев", "ov", "ev", "ow", "ew")) and PATRONYMIC.fullmatch(text, end, offsets[at]))
                ending = opens and not derived and (
                    rest <= 3 and (not long or text[end:end + 2] not in ("nn", "нн"))
                    or rest == 4 and stem(text[start:offsets[at]], pattern[1]) == pattern[0]
                    or long and rest <= 5 and LONG_ENDINGS.fullmatch(text, end, offsets[at]) is not None)
                if ending and long:
                    return WHOLE
                best = min(best, ENDING if ending else INSIDE)
            start = text.find(pattern[0], start + 1)
    return best


# Pages repeat their words.
_word_distance = lru_cache(maxsize=65536)(substring_distance)


def _near_word(
    term: Term, max_edits: int | None, cache: dict[bool, list[tuple[str, str, tuple[int, ...]]]], between: int = 0,
) -> tuple[int, str, tuple[int, ...], int] | None:
    """Find the nearest spelling that stays within as many words as the search term has. A full name can have words between."""
    best = None
    for pattern, cyr in term.patterns:
        limit = term.limit((pattern, cyr), max_edits)
        if not limit:
            continue
        measured = set()
        shortest = len(pattern) - limit
        for _, raw, location in cache[cyr]:
            parts = _word_parts(raw, location)
            spans = len(term.gaps.get((pattern, cyr), ()))
            for reading in (0,) if raw.isascii() else (0, -1):  # Also read the line without its doubtful letters.
                words = [word for part in parts if (word := _word_fold(part, cyr, reading))]
                for size in range(1, (spans + between if spans > 1 else 1) + 1):
                    for text in words if size == 1 else map("".join, zip(*(words[n:] for n in range(size)))):
                        if len(text) < shortest or text in measured:
                            continue
                        measured.add(text)
                        dist = _word_distance(pattern, text)
                        if dist <= limit and (best is None or dist < best[0]):
                            best = (dist, raw, location, WHOLE)
    return best


def _best_hit(
    term: Term, lines: list[list[str]], max_edits: int | None,
    cache: dict[bool, list[tuple[str, str, tuple[int, ...]]]], page_text: dict[bool, str | None],
    every: dict[bool, list[tuple[str, str, tuple[int, ...]]]],
) -> tuple[int, str, tuple[int, ...], int] | None:
    doubtful = None
    # Keep the original pattern and line order for ties in both passes.
    for pattern, cyr in term.patterns:
        if cyr not in cache:
            unique = {}
            in_order = []
            entries = list(_located_lines(lines, cyr))
            if any(isinstance(entry[1], Expanded) for entry in entries):
                entries.sort(key=lambda entry: isinstance(entry[1], Expanded))  # Show written text first.
            for entry in entries:
                unique.setdefault(entry[:2], entry)  # 'An na' and 'Anna' have one fold, but other word boundaries.
                if len(entry[2]) == 1 and not isinstance(entry[1], Expanded):
                    in_order.append(entry[0])
            # With several readings per line, no single text holds all neighbors.
            page_text[cyr] = "".join(in_order) if len(in_order) == len(lines) else None
            cache[cyr] = list(unique.values())
            every[cyr] = entries
        ending = None
        for normalized, raw, location in cache[cyr]:
            if pattern in normalized and _may_fit(term, (pattern, cyr), raw, location):
                fit = _word_fit(term, (pattern, cyr), raw, location)
                if fit == WHOLE:
                    return 0, raw, location, fit
                if fit == ENDING:
                    ending = ending or (0, raw, location, fit)
                elif (pattern, cyr) not in term.respelled and (doubtful is None or fit < doubtful[3]):
                    doubtful = (0, raw, location, fit)
        if ending:
            return ending
    if doubtful:
        return doubtful[3] == CROSSING and (_near_word(term, max_edits, cache) or _gap_hit(term, lines)) or doubtful

    best = _nearest(term, max_edits, cache)
    if best is None:
        return _gap_hit(term, lines)
    # A near spelling can also run across two words, as Banasik in 'Jana Sikory'.
    if sum(map(bool, _word_parts(*best[1:3]))) == 1:
        return best
    if (near := _near_word(term, max_edits, {cyr: [best[:3]] for cyr in cache}, between=1)) and near[0] == best[0]:
        return best
    return _near_word(term, max_edits, cache) or _gap_hit(term, lines) or (*best[:3], CROSSING)


def _gap_hit(term: Term, lines: list[list[str]]) -> tuple[int, str, tuple[int, ...], int] | None:
    return next(((0, raw, location, GAPPED) for raw, location in _gap_hits(term, lines)), None)


def _nearest(
    term: Term, max_edits: int | None, cache: dict[bool, list[tuple[str, str, tuple[int, ...]]]],
) -> tuple[int, str, tuple[int, ...], int] | None:
    best = None
    for pattern, cyr in term.patterns:
        measured = set()
        limit = term.limit((pattern, cyr), max_edits)
        if not limit:
            continue
        min_length = len(pattern) - limit
        for normalized, raw, location in cache[cyr]:
            if len(normalized) < min_length or normalized in measured:
                continue
            measured.add(normalized)
            dist = substring_distance(pattern, normalized)
            if dist == 1:
                return dist, raw, location, WHOLE
            if dist <= limit and (best is None or dist < best[0]):
                best = (dist, raw, location, WHOLE)
    return best


def _unmarked_hits(term: Term, lines: list[list[str]]) -> Iterator[tuple[str, tuple[int, ...]]]:
    for cyr in dict.fromkeys(cyr for _, cyr in term.patterns):
        patterns = [p for p, script in term.patterns if script == cyr and len(p) >= 6]
        if patterns:
            for normalized, raw, location in _unmarked_wraps(lines, cyr):
                # A case ending is short. A longer rest, as in 'Kowal' and 'skarżył', is another word.
                if any(p in normalized and len(normalized.partition(p)[2]) <= 4 for p in patterns):
                    yield raw, location


def _line_span(terms: list[Term], result: PageResult, every: dict[bool, list[tuple[str, str, tuple[int, ...]]]]) -> int:
    """Return the smallest distance in lines that holds one hit for each term found."""
    points = []
    for term in (t for t in terms if t.label in result.terms):
        label = term.label
        lines = set(result.locations[label])
        if result.terms[label][0] == 0 and all(label not in marked for marked in (result.unmarked, result.crossing, result.gapped)):
            worst = INSIDE if label in result.inside else ENDING
            single = set(lines) if len(lines) == 1 else set()
            for pattern in term.patterns:
                for normalized, raw, location in every.get(pattern[1], ()):
                    # A wrap repeats the hits of its two lines.
                    if pattern[0] in normalized and single.isdisjoint(location) and _word_fit(term, pattern, raw, location) <= worst:
                        lines.update(location)
                        if len(location) == 1:
                            single.update(location)
        points += [(line, label) for line in lines]
    points.sort()
    held: Counter[str] = Counter()
    best, start = points[-1][0] - points[0][0], 0
    for line, label in points:
        held[label] += 1
        while held[points[start][1]] > 1:
            held[points[start][1]] -= 1
            start += 1
        if len(held) == len(result.terms):
            best = min(best, line - points[start][0])
    return best


def count_other_lines(term: Term, lines: list[list[str]], max_edits: int | None, shown: tuple[int, ...]) -> tuple[list[tuple[int, ...]], int]:
    """List matching lines besides the one shown, and count those of them that need edits or show a longer name. A wrapped name counts once."""
    term = _for_page([term], lines)[0]
    checked: dict[tuple[str, bool], bool] = {}
    found: set[tuple[int, ...]] = set()
    exact: Counter[tuple[int, ...]] = Counter()
    named: set[tuple[int, ...]] = set()
    for cyr in dict.fromkeys(cyr for _, cyr in term.patterns):
        patterns = [p for p, script in term.patterns if script == cyr and (p, script) not in term.respelled]
        respelled = [p for p in term.respelled if p[1] == cyr]
        for normalized, raw, location in _located_lines(lines, cyr):
            key = (normalized, cyr)
            if key not in checked:
                checked[key] = any(p in normalized for p in patterns) or any(
                    limit and len(normalized) >= len(p) - limit and substring_distance(p, normalized) <= limit
                    for p in patterns for limit in [term.limit((p, cyr), max_edits)]
                )
            added = sum(p[0] in normalized and _word_fit(term, p, raw, location) <= ENDING for p in respelled)
            if checked[key] or added:
                found.add(location)
                exact[location] = max(exact[location], added + sum(normalized.count(p) for p in patterns))
                if added or any(p in normalized and _word_fit(term, (p, cyr), raw, location) != INSIDE for p in patterns):
                    named.add(location)
    found.update(location for _, location in _gap_hits(term, lines))
    if shown not in found:  # No line matches in full, so the hit shown is a join without a hyphen.
        return sorted({location for _, location in _unmarked_hits(term, lines)} - {shown}), 0
    single = {place for place in found | {shown} if len(place) == 1}
    others = [
        place for place in found if place != shown and (place[0] not in shown if len(place) == 1 else (
            # A complete name beside the wrap must not hide the wrapped one.
            not any((n,) in single for n in place) or exact[place] > sum(exact[(n,)] for n in place)))
    ]
    return sorted(others), sum(place not in named for place in others)


def search_page(
    page: str, lines: list[list[str]], terms: list[Term], max_edits: int | None
) -> PageResult:
    _check_edit_limit(terms, max_edits)
    result = PageResult(page)
    cache: dict[bool, list[tuple[str, str, tuple[int, ...]]]] = {}
    page_text: dict[bool, str | None] = {}
    every: dict[bool, list[tuple[str, str, tuple[int, ...]]]] = {}
    page_terms = _for_page(terms, lines)
    for term in page_terms:
        hit = _best_hit(term, lines, max_edits, cache, page_text, every)
        # The whole page as one string rules out nearly all pages at little cost.
        if hit is None and max_edits != 0 and any(
                len(p) >= 6 and (page_text[cyr] is None or p in page_text[cyr])
                for p, cyr in term.patterns):
            if (wrap := next(_unmarked_hits(term, lines), None)) is not None:
                hit = (0, *wrap, WHOLE)
                result.unmarked.add(term.label)
        if hit is not None:
            dist, raw, location, fit = hit
            if fit == CROSSING:
                result.crossing.add(term.label)
            if fit == INSIDE:
                result.inside.add(term.label)
            if fit == GAPPED:
                result.gapped.add(term.label)
            if isinstance(raw, Expanded):
                result.expanded.add(term.label)
            result.terms[term.label] = (dist, _written(raw))
            result.locations[term.label] = location
    if len(result.terms) > 1:
        result.line_span = _line_span(page_terms, result, every)
    return result


def _missing_script(lines: list[list[str]], terms: list[Term]) -> str:
    """Name the script that most letters of a page use if no search term has a spelling in it."""
    scripts = {cyr for term in terms for _, cyr in term.patterns}
    if len(scripts) != 1:
        return ""
    name, letter = ("Latin", LATIN_LETTER) if True in scripts else ("Cyrillic", CYRILLIC_ONLY_SHAPE)
    text = " ".join(raw for variants in lines for raw in variants)
    count = len(letter.findall(text))
    return name if count and count * 2 > sum(map(str.isalpha, text)) else ""


def _in_other_script(text: str) -> bool:
    """Tell whether most letters of a page are neither Latin nor Cyrillic."""
    if text.isascii() or not OTHER_SCRIPT.search(text):
        return False
    return 2 * sum(map(str.isalpha, OTHER_SCRIPT.findall(text))) > sum(map(str.isalpha, text))


@lru_cache(maxsize=1)
def _garbled_pair() -> re.Pattern[str]:
    """Match the bytes of one UTF-8 letter as an older encoding shows them."""
    def letters(first: int, last: int) -> str:
        found = {bytes([n]).decode(charset, "ignore") or chr(n) for n in range(first, last + 1) for charset in ("cp1252", "cp1250", "cp1251", "latin-1")}
        return re.escape("".join(sorted(found)))

    two, three, tail = letters(0xC2, 0xDF), letters(0xE1, 0xE2), letters(0x80, 0xBF)
    # A small Cyrillic letter behind the pair, as in Піотръ, is no such byte. The second byte is rarer in correct text, so look for it first.
    return re.compile(f"[{tail}](?:(?<=[{two}].)|(?<=[{three}].)[{tail}])(?![аг-я])")


def _is_garbled(text: str) -> bool:
    """Tell whether a page holds a word from a wrong conversion."""
    if text.isascii():
        return False
    end = 0
    for match in _garbled_pair().finditer(text):
        if match.start() < end:
            continue
        # Correct text has a few such pairs too. A no-break space can be half of a letter, so it ends no word.
        start = max(text.rfind(space, end, match.start()) for space in " \t\n/") + 1 or end
        end = WORD_END.search(text, match.end()).start()
        from gedcom_check import _is_damaged_word
        if _is_damaged_word(text[start:end]):
            return True
    return False


def _is_page_content(text: str) -> bool:
    """Tell whether a text is long enough to belong to one page only. Blank pages repeat their short label."""
    letters = sum(map(str.isalpha, text))
    return letters >= 80 or letters >= 20 and not BLANK_PAGE.search(text)


def _supported(path: Path, notes: bool = False) -> bool:
    # macOS writes hidden "._" files beside the real ones on external drives.
    return not path.name.startswith(".") and path.suffix.lower() in (SUFFIXES | NOTE_SUFFIXES if notes else SUFFIXES) and path.is_file()


def find_unsearched(paths: list[Path], recursive: bool, files: list[Path], notes: bool = False) -> tuple[list[str], list[str], list[Path]]:
    """Name subfolders with pages left out of the search, visible files in other formats, and images."""
    searched = {p.resolve() for p in files}
    folders: dict[str, None] = {}
    skipped: dict[str, None] = {}
    images: dict[Path, None] = {}
    known = SUFFIXES | IMAGE_SUFFIXES
    for path in paths:
        try:
            # An export keeps the scans beside or above its folder of page texts.
            whole = path if path.name not in ("", "..") else path.resolve()
            if whole.name.casefold() in TEXT_FOLDERS and path.is_dir():
                beside = [item for item in whole.parent.iterdir() if item.name.casefold() in IMAGE_FOLDERS and item.is_dir()]
                for folder in (whole.parent, *sorted(beside)):
                    images.update((item, None) for item in sorted(folder.iterdir())
                                  if item.suffix.lower() in IMAGE_SUFFIXES and not item.name.startswith("."))
        except OSError:
            pass  # The folder above can be closed to the user.
        try:
            if not path.is_dir():
                continue
            for item in sorted(path.rglob("*") if recursive else path.iterdir()):
                if any(part.startswith(".") for part in item.relative_to(path).parts):
                    continue
                if item.is_dir():
                    if not recursive and not item.is_symlink() and any(
                        _supported(p, notes) and p.resolve() not in searched for p in item.rglob("*")
                    ):
                        folders[str(item)] = None
                elif (suffix := item.suffix.lower()) in IMAGE_SUFFIXES:
                    images[item] = None
                elif suffix not in known and item.name.lower() not in SYSTEM_FILES and not (
                        suffix in NOTE_SUFFIXES and item.resolve() in searched):
                    skipped[str(item)] = None
        except OSError:
            continue  # collect_files reports a folder that it cannot read.
    return list(folders), list(skipped), list(images)


TEXT_FOLDERS = ("page", "txt", "text", "alto", "ocr")
IMAGE_FOLDERS = ("images", "image", "img", "scans", "scan", "jpg", "jpeg", "tif", "tiff", "png")


def scans_without_text(images: list[Path], pages: list[Path], image_names: dict[Path, str]) -> list[str]:
    """Name the scans that have no page file, in folders where other scans have one of the same name."""
    texts: dict[Path, set[str]] = {}
    full = lru_cache(maxsize=None)(Path.resolve)  # One folder can have two spellings, such as '.' and its name.
    for page in pages:
        texts.setdefault(full(page.parent), set()).add(page.stem.casefold())
    beside: dict[Path, list[Path]] = {}
    for folder in texts:
        if folder.name.casefold() in TEXT_FOLDERS:
            beside.setdefault(folder.parent, []).append(folder)
    named = {(full(page.parent), re.split(r"[/\\]", name)[-1].casefold()) for page, name in image_names.items()}
    scans: dict[Path, list[Path]] = {}
    for image in images:
        scans.setdefault(full(image.parent), []).append(image)
    missing: list[str] = []
    for folder, found in scans.items():
        places = [folder, *(folder / name for name in TEXT_FOLDERS)]
        for place in places[1:]:
            try:
                if place not in texts and place.is_dir():  # Without --recursive, the search leaves this folder out.
                    texts[place] = {p.stem.casefold() for p in place.iterdir() if _supported(p)}
            except OSError:
                continue
        if folder.name.casefold() in IMAGE_FOLDERS:
            places += beside.get(folder.parent, ())
        stems = set().union(*(texts.get(place, ()) for place in places))
        # A text can carry more than the name of its scan, as f_0002.jpg.txt or f_0002_ocr.txt.
        own = {image.stem.casefold() for image in found}
        for text in stems - own:  # The longest name counts: f_0001_2_ocr.txt belongs to f_0001_2.jpg.
            stems.update([text[:cut.start()] for cut in re.finditer(r"[\W_]", text) if text[:cut.start()] in own][-1:])
        without = [image for image in found if image.stem.casefold() not in stems
                   and not any((place, image.name.casefold()) in named for place in places)]
        if len(without) < len(found):
            missing += map(str, without)
    return missing


def _page_order(name: str) -> list[str | int]:
    """Compare the numbers in a name by value, so p2 comes before p10."""
    return [int(part) if number % 2 else part for number, part in enumerate(re.split(r"([0-9]+)", name))]


def collect_files(paths: list[Path], recursive: bool = False, notes: bool = False) -> tuple[list[Path], list[str]]:
    files: list[Path] = []
    errors: list[str] = []
    seen: set[Path] = set()
    groups: dict[Path, int] = {}
    order: dict[Path, tuple] = {}
    for path in paths:
        try:
            folder = path if path.is_dir() else path.parent
            if path.is_dir():
                iterator = path.rglob("*") if recursive else path.iterdir()
                cands = [p for p in sorted(iterator) if _supported(p, notes)]
                if not cands:
                    errors.append(f"{path}: No supported transcription files (.xml, .json, .txt) found")
            elif not path.is_file():
                errors.append(f"{path}: file not found")
                continue
            elif path.suffix.lower() in SUFFIXES | NOTE_SUFFIXES:
                cands = [path]
            else:
                errors.append(f"{path}: unsupported extension. Supply the page text as .xml, .json, .txt or .md")
                continue
            for cand in cands:
                ident = cand.resolve()
                if ident not in seen:
                    files.append(cand)
                    seen.add(ident)
                    # Folders keep the given order. Files in one folder follow their numbers.
                    order[cand] = (groups.setdefault(folder, len(groups)),
                                   [_page_order(part) for part in cand.relative_to(folder).parts])
        except OSError as exc:
            errors.append(f"{path}: {exc}")
    return sorted(files, key=order.__getitem__), errors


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
            if not any(value.strip() for value in row.values() if isinstance(value, str)):
                continue  # Excel leaves such rows after cleared cells.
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
    utf8_files: list[str] = []
    repeated: list[dict] = []
    seen: dict[tuple, str] = {}
    for name, value in rows:
        entry = {"file": name, "term": value}
        matches = [p for p in files if p.name == name] or [p for p in files if p.stem == name]
        try:
            if len(matches) != 1:
                raise ValueError(f"{len(matches)} input files match this name")
            terms = parse_terms([value])
            key = (matches[0].resolve(), tuple(terms[0].patterns))
            if key in seen:
                repeated.append({**entry, "same_as": seen[key]})
                continue
            seen[key] = value
            lines = read_lines(matches[0], json_fields, text_encoding=encoding, utf8_files=utf8_files)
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
            found.append({**entry, "edits": hit[0], "matched_text": hit[1],
                          **({"loose": True} if result.is_loose(terms[0].label) else {}),
                          **({"joined_without_hyphen": True} if result.unmarked else {}),
                          **({"from_expansion": True} if result.expanded else {}),
                          **({"crosses_words": True} if result.crossing else {}),
                          **({"inside_longer_word": True} if result.inside else {}),
                          **({"gap_in_reading": True} if result.gapped else {})})
    loose = sum("loose" in entry for entry in found)
    return {"known_total": len(found) + len(missed) + len(unchecked), "found_count": len(found),
            "exact_count": len(found) - loose, "loose_count": loose, "missed_count": len(missed),
            "unchecked_count": len(unchecked), "found": found, "missed": missed, "unchecked": unchecked, "repeated": repeated,
            "read_as_utf8": list(dict.fromkeys(utf8_files))}


def _utf8_note(names: list[str], encoding: str) -> str:
    return (f"Text files read as UTF-8 instead of {encoding} ({len(names)}): {', '.join(names[:20])}"
            f"{' ...' if len(names) > 20 else ''}. Check that their text looks right.")


def _unsearched_note(folders: list[str]) -> str:
    return (f"Subfolders not searched ({len(folders)}): {', '.join(folders[:20])}"
            f"{' ...' if len(folders) > 20 else ''}. Add --recursive to search them.")


UNMARKED_NOTE = "joined without a hyphen, check the image"
EXPANSION_NOTE = "match from an expansion, line shown as written"
CROSSING_NOTE = "crosses words, check the image"
INSIDE_NOTE = "inside a longer word"
GAP_NOTE = "gap in the reading, check the image"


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
    ap.add_argument("--max-edits", type=int, help="Set tolerance below each pattern length (default: 0 for <=4 chars, else len//4). "
                    "An explicit 0 also turns off joins of a name split across lines without a hyphen.")
    ap.add_argument("--json-field", action="append", dest="json_fields",
                    help="JSON line text field(s) to read (default: text)")
    ap.add_argument("-r", "--recursive", action="store_true", help="Recursively scan subdirectories")
    ap.add_argument("--include-notes", action="store_true",
                    help="Also search the Markdown notes (.md) in folders. A note that you name is always searched.")
    ap.add_argument("--encoding", default="utf-8-sig", help="Encoding for .txt and .md files (default: utf-8-sig; e.g., cp1251). "
                    "With a single-byte encoding, files that hold valid UTF-8 are read as UTF-8 and named.")
    ap.add_argument("--top", type=int, default=50, help="Maximum ranked pages to return (default: 50)")
    ap.add_argument("--locations", action="store_true", help="Count nonempty transcription lines from 1 for each hit, and list the other matching lines")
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

    files, input_errors = collect_files(args.paths, recursive=args.recursive, notes=args.include_notes)
    unsearched, skipped, images = find_unsearched(args.paths, args.recursive, files, notes=args.include_notes)
    tables = [name for name in skipped if Path(name).suffix.lower() in TABLE_SUFFIXES]
    skipped = [name for name in skipped if Path(name).suffix.lower() not in TABLE_SUFFIXES]

    if args.known:
        try:
            known = read_known(args.known)
        except UnicodeDecodeError:
            print(f"Error: {args.known}: the table is not in UTF-8. In Excel, save it again as "
                  "'CSV UTF-8 (Comma delimited)'.", file=sys.stderr)
            return 2
        except (OSError, ValueError, csv.Error) as exc:
            print(f"Error: {args.known}: {exc}", file=sys.stderr)
            return 2
        report = check_known(known, files, args.max_edits, args.json_fields or ["text"], args.encoding)
        report["input_errors"] = input_errors
        report["unsearched_folders"] = unsearched
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            exact, loose = report["exact_count"], report["loose_count"]
            print(f"Known names found: {report['found_count']} of {report['known_total']}"
                  f"{f' ({exact} exact, {loose} loose: compare the text)' if loose else ''}")
            for entry in sorted(report["found"], key=lambda entry: "loose" not in entry):
                print(f"  found   {entry['file']}: {entry['term']} -> {entry['matched_text']} ({entry['edits']} edits"
                      f"{f', {UNMARKED_NOTE}' if entry.get('joined_without_hyphen') else ''}"
                      f"{f', {EXPANSION_NOTE}' if entry.get('from_expansion') else ''}"
                      f"{f', {CROSSING_NOTE}' if entry.get('crosses_words') else ''}"
                      f"{f', {INSIDE_NOTE}' if entry.get('inside_longer_word') else ''}"
                      f"{f', {GAP_NOTE}' if entry.get('gap_in_reading') else ''})")
            for entry in report["missed"]:
                print(f"  missed  {entry['file']}: {entry['term']}")
            for entry in report["unchecked"]:
                print(f"  unchecked  {entry['file']}: {entry['term']} ({entry['reason']})")
            if repeated := report["repeated"]:
                names = _first([f"{e['file']}: {e['term']} (same test as {e['same_as']})" for e in repeated])
                print(f"{len(repeated)} row{'s repeat' if len(repeated) > 1 else ' repeats'} a search pattern "
                      f"and {'do' if len(repeated) > 1 else 'does'} not count: {names}.")
            if unsearched and any(entry["reason"].startswith("0 input files") for entry in report["unchecked"]):
                print(_unsearched_note(unsearched))
            if report["read_as_utf8"]:
                print(_utf8_note(report["read_as_utf8"], args.encoding))
            for error in input_errors:
                print(f"  input error  {error}")
        return 1 if report["unchecked"] or input_errors else 0

    ranked: list[tuple[tuple[int, float, int], int, PageResult]] = []
    with_text = matched = 0
    other_script: Counter[str] = Counter()
    in_other_script: list[str] = []
    garbled: list[str] = []
    found_terms: set[str] = set()
    matched_terms: set[str] = set()
    empty: list[str] = []
    failed: list[str] = []
    multipage: list[str] = []
    utf8_files: list[str] = []
    image_names: dict[Path, str] = {}
    empty_lines: dict[Path, tuple[int, int]] = {}
    file_lines: dict[Path, list[int]] = {}
    texts: dict[bytes, list[Path]] = {}
    metadata: list[Path] = []
    crop_notes: list[Path] = []
    for path in files:
        try:
            lines = read_lines(path, args.json_fields or ["text"], text_encoding=args.encoding, multipage=multipage,
                               utf8_files=utf8_files, image_names=image_names, empty_lines=empty_lines, file_lines=file_lines if args.locations else None)
        except ExportMetadata:
            metadata.append(path)
            continue
        except CropNote:
            crop_notes.append(path)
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
        if script := _missing_script(lines, terms):
            other_script[script] += 1
        page_text = "\n".join(raw for variants in lines for raw in variants)
        if _in_other_script(page_text):
            in_other_script.append(str(path))
        if _is_garbled(page_text):
            garbled.append(str(path))
        same = texts.setdefault(hashlib.sha1(page_text.encode("utf-8", "replace")).digest(), [])
        # Two exports of one page, as f_1.txt and f_1.xml, are no copies.
        if not same or _is_page_content(page_text) and (same[0].stem, same[0].suffix == path.suffix) != (path.stem, False):
            same.append(path)
        res = search_page(path.stem, lines, terms, args.max_edits)
        found_terms.update(res.terms)
        if len(res.terms) < args.min_terms:
            continue
        matched += 1
        matched_terms.update(res.terms)
        if args.top:
            res.source_file = str(path)
            res.image_file = image_names.get(path, "")
            if len(ranked) < args.top or res.rank > ranked[0][0]:
                for term in terms:
                    if term.label in res.terms:
                        res.other_lines[term.label], res.loose_lines[term.label] = count_other_lines(
                            term, lines, args.max_edits, res.locations[term.label])
            # Earlier files win ties, even at the cutoff.
            entry = (res.rank, -matched, res)
            if len(ranked) < args.top:
                heapq.heappush(ranked, entry)
            else:
                heapq.heappushpop(ranked, entry)

    if metadata:
        # An export folder without its pages must not count as searched.
        skipped_paths = set(metadata)
        exports = {p.parent for p in metadata}
        # Each page belongs to the nearest export above it.
        with_pages = {next((parent for parent in folder.parents if parent in exports), None) if folder not in exports else folder
                      for folder in {p.parent for p in files if p not in skipped_paths}}
        for path in sorted(exports - with_pages):
            input_errors.append(f"{path}: Only export metadata found. Supply the folder with the page files.")

    if crop_notes:
        # A folder that holds crop notes alone must not count as searched.
        notes = set(crop_notes)
        folders = {p for p in args.paths if p.is_dir()}
        noted, paged = ({parent for p in found for parent in p.parents if parent in folders}
                        for found in (crop_notes, [p for p in files if p not in notes]))
        for path in sorted(noted - paged):
            input_errors.append(f"{path}: Only crop notes found. Supply the folder with the page files.")
        if not input_errors and len(files) == len(crop_notes):
            input_errors.append("Only crop notes found. Supply the page files.")

    no_pages = {*metadata, *crop_notes}
    no_text = scans_without_text(images, [p for p in files if p not in no_pages], image_names) if images else []
    copies = [{"file": str(same[0]), "copies": [str(p) for p in same[1:]]} for same in texts.values() if len(same) > 1]
    page_count = len(files) - len(metadata) - len(crop_notes)
    hits = [entry[2] for entry in sorted(ranked, reverse=True)]
    without_match = [t.label for t in terms if t.label not in found_terms]
    not_shown = [t.label for t in terms if t.label in found_terms and not any(t.label in r.terms for r in hits)]
    summary = {
        "pages_total": page_count,
        "pages_with_text": with_text,
        "pages_in_script_without_term": sum(other_script.values()),
        "pages_in_other_script": in_other_script,
        "garbled_files": garbled,
        "pages_without_text": empty,
        "pages_with_empty_lines": [{"file": str(p), "lines_without_text": blank, "lines": total} for p, (blank, total) in empty_lines.items()],
        "scans_without_text": no_text,
        "same_text_files": copies,
        "pages_failed": failed,
        "input_errors": input_errors,
        "unsearched_folders": unsearched,
        "skipped_files": skipped,
        "table_files": tables,
        "metadata_files": [str(p) for p in metadata],
        "crop_notes": [str(p) for p in crop_notes],
        "multipage_files": multipage,
        "read_as_utf8": utf8_files,
        "input_coverage_complete": not (input_errors or failed or empty or unsearched or skipped or in_other_script or garbled
                                            or empty_lines or no_text),
        "pages_matched": matched,
        "matches_shown": len(hits),
        "terms_without_match": without_match,
        "terms_only_on_pages_not_shown": not_shown,
        "min_terms": args.min_terms,
        "terms": [
            {
                "label": t.label,
                "patterns": [p for p, _ in t.patterns],
                "edit_limits": {
                    p: t.limit((p, cyr), args.max_edits)
                    for p, cyr in t.patterns
                },
            }
            for t in terms
        ],
    }

    location_note = (
        "Count nonempty transcription lines from 1 on each page. "
        "Check the original scan for source locators."
    )
    if any(numbers[-1:] != [len(numbers)] for numbers in file_lines.values()):
        location_note += " Where blank lines shift a hit in a text file, the file lines count them too, as an editor does."

    def in_file(result: PageResult, places: tuple[int, ...]) -> list[int]:
        return [file_lines[Path(result.source_file)][number - 1] for number in places]

    if args.json:
        if args.locations:
            summary["location_note"] = location_note
        matches = []
        for r in hits:
            details = {}
            for label, (edits, raw) in r.terms.items():
                details[label] = {"edits": edits, "line": raw}
                if label in r.unmarked:
                    details[label]["joined_without_hyphen"] = True
                if label in r.expanded:
                    details[label]["from_expansion"] = True
                if label in r.crossing:
                    details[label]["crosses_words"] = True
                if label in r.inside:
                    details[label]["inside_longer_word"] = True
                if label in r.gapped:
                    details[label]["gap_in_reading"] = True
                if r.other_lines[label]:
                    details[label]["other_matching_lines"] = len(r.other_lines[label])
                if r.loose_lines[label]:
                    details[label]["other_loose_lines"] = r.loose_lines[label]
                if args.locations:
                    details[label]["transcription_lines"] = r.locations[label]
                    if r.other_lines[label]:
                        details[label]["other_transcription_lines"] = r.other_lines[label]
                    if Path(r.source_file) in file_lines:
                        own, others = in_file(r, r.locations[label]), [in_file(r, place) for place in r.other_lines[label]]
                        if own != list(r.locations[label]):
                            details[label]["file_lines"] = own
                        if others != list(map(list, r.other_lines[label])):
                            details[label]["other_file_lines"] = others
            matches.append({"page": r.page, "source_file": r.source_file,
                            **({"image_file": r.image_file} if r.image_file else {}), "terms": details})
        summary["matches"] = matches
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 1 if failed or input_errors else 0

    print(f"Pages: {page_count}, with text: {with_text}, matched (>={args.min_terms} terms): {matched}")
    if matched > len(hits):
        print(f"Matches shown: {len(hits)}, omitted: {matched - len(hits)}."
              f"{f' Increase --top to show more, or use --top {matched} to show all.' if args.top else ''}")
    if len(terms) > 1 and with_text:
        if without_match:
            print(f"Terms without a match on the searched pages: {', '.join(without_match)}.")
        if not_shown and args.top:
            ways = [way for way, below in (("raise --top", False), ("lower --min-terms", True))
                    if any((label not in matched_terms) == below for label in not_shown)]
            print(f"Terms found only on pages not shown: {', '.join(not_shown)}. {' or '.join(ways).capitalize()} to see them.")
    if empty:
        print(f"Pages without text ({len(empty)}): {', '.join(empty[:20])}{' ...' if len(empty) > 20 else ''}")
    if empty_lines:
        blank, total = map(sum, zip(*empty_lines.values()))
        names = list(map(str, empty_lines))
        print(f"{blank} of {total} lines have no text on {len(names)} page{'s' if len(names) > 1 else ''}: {', '.join(names[:20])}"
              f"{' ...' if len(names) > 20 else ''}. The search cannot find names there. Read those lines on the image, or run the recognition again.")
    if no_text:
        print(f"Scans without page text ({len(no_text)}): {', '.join(no_text[:20])}{' ...' if len(no_text) > 20 else ''}. "
              "The search did not read them. Transcribe them, or read them yourself.")
    if copies:
        shown = "; ".join(f"{', '.join(entry['copies'][:20])}{' ...' if len(entry['copies']) > 20 else ''} as {entry['file']}"
                          for entry in copies[:5])
        print(f"Page files with the same text as another page ({sum(len(entry['copies']) for entry in copies)}): {shown}"
              f"{f'; and {len(copies) - 5} more groups' if len(copies) > 5 else ''}. "
              "Compare them with their scans. If the download gave one page under several names, download those pages again.")
    if unsearched:
        print(_unsearched_note(unsearched))
    if skipped:
        kinds = Counter(Path(name).suffix.lower() or "without extension" for name in skipped)
        pdfs = kinds[".pdf"]
        advice = "Extract the pages of each PDF, and save their text as one .txt file per page. " if pdfs else ""
        if kinds[".md"]:
            advice += "Add --include-notes to search the .md notes. "
        if len(skipped) > pdfs + kinds[".md"]:
            advice += f"Convert {'the other files' if pdfs or kinds['.md'] else 'them'} to .txt, or list them with --json."
        print(f"Files in other formats not searched: {len(skipped)} "
              f"({', '.join(f'{count} {kind}' for kind, count in sorted(kinds.items()))}). {advice}".rstrip())
    if tables:
        kinds = Counter(Path(name).suffix.lower() for name in tables)
        print(f"Tables not searched: {', '.join(f'{count} {kind}' for kind, count in sorted(kinds.items()))}.")
    if metadata:
        print(f"Export metadata files skipped: {len(metadata)}.")
    if crop_notes:
        print(f"Crop notes skipped: {len(crop_notes)}.")
    if multipage:
        print(f"Text files with several pages ({len(multipage)}): {', '.join(multipage[:20])}"
              f"{' ...' if len(multipage) > 20 else ''}. Each counts as one page here. "
              "Split them at the form feeds, page headings or 'page' values into one file per page.")
    if utf8_files:
        print(_utf8_note(utf8_files, args.encoding))
    if garbled:
        print(f"Files with letters garbled by a wrong conversion ({len(garbled)}): {', '.join(garbled[:20])}"
              f"{' ...' if len(garbled) > 20 else ''}. The search can miss names there. Get a new export in UTF-8 and search again.")
    if in_other_script:
        print(f"Pages mainly in letters that are neither Latin nor Cyrillic: {len(in_other_script)} of {with_text} "
              f"({', '.join(in_other_script[:20])}{' ...' if len(in_other_script) > 20 else ''}). "
              "The search cannot read them. Check these pages yourself.")
    for script, count in other_script.items():
        print(f"Pages mainly in {script} letters: {count} of {with_text}. No term has a {script} spelling, so the search can "
              "miss names there. Add that spelling to each term after '|'.")
    if args.max_edits is None:
        # A second form in the same script shows that the user has added spellings.
        exact = [t.label for t in terms if len({cyr for _, cyr in t.patterns}) == len(t.patterns) - len(t.respelled)
                 and not any(t.limit(p, None) for p in t.patterns)]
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
                places = "-".join(map(str, r.locations[label]))
                physical = "-".join(map(str, in_file(r, r.locations[label]))) if Path(r.source_file) in file_lines else places
                lines_note = f" [lines={places}]" if physical == places else f" [lines={places}] [file lines={physical}]"
            # Beside a loose hit, the other loose lines are no looser.
            looser = 0 if edits or label in r.inside or label in r.gapped else r.loose_lines[label]
            more = "".join(f" (+{count} {word} line{'s' if count > 1 else ''})"
                           for count, word in ((len(r.other_lines[label]) - looser, "more"), (looser, "looser")) if count)
            if args.locations and r.other_lines[label]:
                more += f" [other lines={', '.join('-'.join(map(str, place)) for place in r.other_lines[label])}]"
            guess = f" [{UNMARKED_NOTE}]" if label in r.unmarked else f" [{EXPANSION_NOTE}]" if label in r.expanded else ""
            guess += f" [{CROSSING_NOTE}]" if label in r.crossing else f" [{INSIDE_NOTE}]" if label in r.inside else ""
            guess += f" [{GAP_NOTE}]" if label in r.gapped else ""
            entries.append(f"{label} [edits={edits}]{guess}{lines_note} {raw!r}{more}")
        found = "; ".join(entries)
        print(f"{r.source_file}\t{len(r.terms)}/{len(terms)}\t{found}"
              f"{f'{chr(9)}image: {r.image_file}' if r.image_file else ''}")
    print("Verify candidate pages on the original scan image. Zero matches never proves absence.")
    return 1 if failed or input_errors else 0


if __name__ == "__main__":
    sys.exit(main())
