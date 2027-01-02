#!/usr/bin/env python3
"""Fuzzy multi-term search across local HTR/OCR page transcriptions.

Stdlib only. Reads line-level transcriptions in PAGE XML, ALTO XML, JSON, or
UTF-8 TXT (one file per page) and ranks candidate pages for manual image review.
Reads a Markdown note (.md) if you name it or add --include-notes.

Handles:
  - Latin diacritics (e.g., Ł→l, ą→a, ę→e, ü→u, ß→ss, ș→s, ț→t)
  - Pre-reform & modern Cyrillic (ѣ→е, і/ї→и, є→е, ѳ→ф, ё→е, ґ→г, ѵ→и, ѡ→о, ѧ/ꙗ→я, ꙋ/ѹ→у, ѯ→кс, drops ъ/ь)
  - Belarusian, Serbian and Macedonian Cyrillic (ў→у, ј→и, ђ/џ→дж, љ→л, њ→н, ћ→ч, ѓ→г, ќ→к, ѕ→з)
  - Mixed Latin/Cyrillic homoglyphs when searching Cyrillic terms, on pages with a Cyrillic letter
  - Cyrillic lookalike letters inside Latin words when searching Latin terms
  - Hyphenated word wraps, with the hyphen at the line end or the next line start, and no blank row between the lines
  - Word wraps without a hyphen (marked, exact spelling only, ranked below other hits, also named beside a loose hit)
  - Word wraps in transcriptions that number their lines, as "[1] ... Nowa" and "[2] kowska"
  - German umlauts and Danish ø written as two letters (Böhm finds Boehm, Bøgh finds Boegh), and Марья or Илья written Марія or Илія (exact spelling only)
  - Expansions that Transkribus stores for abbreviated words (marked, shown as written)
  - Slavic adjectival surname endings (-ski/-ska/-ский/-ская/-ского/...), also of short names, as Бѣлая and Бѣлаго for Белый
  - Latin case forms of names in -us, as Petri for Petrus and Olai for Olaus (exact spelling only)
  - I and J at the start of a Latin name as one letter, as Ioannis for Joannes or Ian for Jan (exact spelling with a capital only, shown as written)
  - Forms of short adjectival names, as Malá for Malý or Біла for Білий, and Polish forms that lose a vowel, as Krawca for Krawiec (exact spelling with a capital only)
  - Surnames with their start written apart, as "Mc Donald" for McDonald, "Le Blanc" for Leblanc or "van den Berg" for Vandenberg (exact spelling with a capital only, marked, shown and ranked after a name in one word)
  - Matches that run across a word boundary, as Anna in "Jan Nakonieczny" (marked, ranked below other hits)
  - Terms inside a longer word, as Jan in "Januarii", Nowak in "Nowakowski" or Иванов in "Селивановъ" (marked, shown and ranked after whole words, unless another term stands for that word)
  - One part of a hyphenated name, as Wilk in "Kowalska-Wilk" (a whole word)
  - Patronymics and derived surnames, as Иванов in "Ивановичъ", Иван in "Ивановъ", Peder in "Pedersen", Anders in "Andersd:r", Petros in "Petrosyan" or Adam in "Adamiec", and Karol in "Karolina" (marked the same way)
  - A name with an illegible part, as "Kow[illegible]ski", "Kow[...]ski", "Kow[?]ski", "Kow[--]ski", "Kow[illegible: 2 letters]ski", "Kow[unclear]ski", "Kow___ski", "Кул[неразб.]ша" or "Lewand[illegible]" (marked, ranked below full readings)
  - Editorial notes inside a name, as "Kowalski[sic]" or "Kow[tentative: a]lski"
  - All people of a register at once (--people): full names grouped by person, whole names first, and surnames alone as a weaker lead. A line that fits several people stands once, under all their IDs. A hit never identifies a person
  - With --people also: names written with small letters, a middle name in another place, and pages that hold several of these people (named first)
  - With --people, weaker leads under their own headings: a full first name beside a shortened surname, as "Joaquim Teix.ra" for Teixeira, and a first name alone on a page with the full name of a parent from relationship-register.csv. Neither counts as a full name
  - With --people, pages that artifact-register.csv already holds (marked with the artifact ID, listed after new pages), and a parent without any year whose child was born over 110 years ago (searched, and named as such)
  - Several terms on one page (among equal hits, pages with the terms on the same or near lines come first). A line that holds several of them exactly is shown for each. With two or more terms the first line also counts the pages that hold all of them, and a page says so if they stand more than ten lines apart
  - Possible short forms, as "Ant.o" for Antonio, "Joh." for Johann or "Cerq.ra" for Cerqueira (listed after the hits, not counted as matches)
  - Full names with another name between their words, as "Maria da Conceição Quintella" for --term "Maria Quintella", or with their words in another order, as "Nowak, Jan" for --term "Jan Nowak" (named, not counted as matches)
  - Full names cut by a line end, as "Joaquim" above "Quintella, lavrador" (exact spelling only, marked, ranked below hits on one line)
  - Loose hits of a full name, but not with the first name of somebody else. Karl Zimmermann is no hit for Anna Zimmermann, and Joachim Lopes is one for Joaquim Lopes. Without a hit, such a line is named as the nearest one
  - The first name of the other sex, as Francisco for --term Francisca (marked, ranked last, not counted as the term). Old spellings of one first name, as Anna and Ana or Luiz and Luís, are one name with --people
  - One hit on the same line of ten or more pages, such as a signature (named once, those pages ranked last)
  - One page in several formats, as page/1.xml, alto/1.xml and txt/1.txt with the same text (counted once)
  - Configurable edit-distance tolerance
  - A JSON report without page lines, names and terms (--json --no-text), with files, line numbers and edits

Triage only: always verify matched pages against the original scan image.
Zero hits never proves absence from the underlying document.

Usage:
  python3 scripts/htr_search.py pages_dir/ --term "Kulesza|Кулеша|Кулеш" --term "Иван|Jan" --json
  python3 scripts/htr_search.py pages_dir/ --people person-register.csv

register_search.py --input saves the --json output as one row in search-log.csv.
"""
from __future__ import annotations

import argparse
import codecs
import csv
import hashlib
import heapq
import io
import json
import os
import re
import shlex
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Collection, Container, Iterable, Iterator
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from functools import lru_cache
from itertools import chain, combinations, zip_longest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

SUFFIXES = {".xml", ".json", ".txt"}
NOTE_SUFFIXES = {".md"}
HYPHENS = ("-", "‐", "—", "–", "¬", "=", "\u00ad", "\u2011", "\u2e17")
LINE_NUMBER = re.compile(r"\s*(?:\[([0-9]{1,4})\]\s*|([0-9]{1,4})[.):]\s+)(?=\S)")
LINE_OPENERS = "[0123456789" + "".join(HYPHENS)  # Most lines begin with none of these, and need no closer look.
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
SMALL_WORD = re.compile(r"[^\W\d_]{3,}")
CAPITAL_WORD = re.compile(rf"[{CAPITALS}][^\W\d_]{{2,}}")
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
# Belarusian, Serbian and Macedonian letters, as a Russian clerk would write them.
CYRILLIC_LETTERS = {**LATIN_TO_CYRILLIC, **str.maketrans({
    **dict(CYRILLIC_FOLD),
    "ў": "у", "ј": "и", "ђ": "дж", "џ": "дж", "љ": "л", "њ": "н", "ћ": "ч", "ѓ": "г", "ќ": "к", "ѕ": "з", "ѐ": "е", "ѝ": "и",
})}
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
                     r"|i?e[ck](?:a|owi|iem)?|ff?(?:i|y|ia)|ец|ц(?:я|ю|а|у|ем|еви)"
                     # Short forms of Andersdotter: Andersd:r, Andersdtr, Olofsd. A colon ends the word.
                     r"|(?:s|(?<=s))d(?:t?r|t|ot|at)?")
# After a full given name these letters make an Armenian, Croatian or Dutch surname.
# Tomasz and Ferencz are the Polish and the old Hungarian form of Tomas and Ferenc.
SURNAME_END = re.compile(r"[iey]an(?:ts)?|ян[цауе]?|v?ic[aeu]?|(?<![gk])v?ich|в?ич[аеу]?|(?<![cs])s?z|s?dr")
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
WILDCARD = re.compile(r"(?<=[^\W\d_])\.?[?_*]+(?=[^\W\d_])|(?<=[^\W\d_])\.?\*+|(?<!\*)\*+(?=[^\W\d_])")
LETTER_SET = re.compile(r"(?<=[^\W\d_])\[([\w^-]{1,20})\]|\[([\w^-]{1,20})\](?=[^\W\d_])")
WILDCARD_NAMES = {"*": "an asterisk (*)", "?": "a question mark (?)", "_": "an underscore (_)", "[": "a pair of brackets ([ ])"}
UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ø": "oe"})
# An added spelling takes these case endings only. Boehmann, Boehme and Илияна are other names.
RESPELLED_ENDINGS = (frozenset(("", "s", "es", "a", "u", "i", "em", "om", "owi", "ie", "ami", "ach")),
                     frozenset(("", "а", "у", "е", "и", "ом", "им", "ем", "ои", "ою", "их", "ам", "ами", "ах", "ими", "ови")))
LATIN_ENDINGS = frozenset(("us", "i", "o", "um"))
# Old hands write one letter for I and J at the start of a name. By the end of the name: how much of it to cut, and the case endings.
INITIAL_I_J = re.compile(r"(?<![^\W\d_])[IJij](?=[^\W\d_])")
I_J_ENDINGS = ((re.compile(r"(.{4,})es"), frozenset("es is em e i".split())), (re.compile(r"(.{3,})us"), LATIN_ENDINGS | {"e"}),
               (re.compile(r"(.{2,}(?:sk|ck))[ieao]"), frozenset("iego iej iemu ich imi im ie i a e o".split())),
               (re.compile(r"(.{3,})a"), frozenset("a ae am as e ie y o u".split())), (re.compile(r"(.{3,})y"), frozenset("y ego emu ym e i".split())))
DAY_NUMBER = re.compile(r"[0-9]{1,2}(?:\W?[^\W\d_]{1,3})?\.?")  # As in "die 5 Iulii", "5." and "5-го".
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
    text = text.casefold().translate(CYRILLIC_LETTERS)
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
    filled = []
    for row in zip_longest(*(text.splitlines() for text in readings), fillvalue=""):
        variants: dict[str, RegionLine] = {}
        for number, text in enumerate(row):
            if not text.strip():
                continue
            if text not in variants:
                line = variants[text] = RegionLine(text)
                line.region, line.readings = region, set()
            variants[text].readings.add(number)
        filled.append(bool(variants))
        if variants:
            rows.append(list(variants.values()))
    for number in _below_blank(filled) if len(rows) < len(filled) else ():
        for line in rows[number]:
            line.below_blank = True
    return rows


class Expanded(str):
    """A line with its abbreviations expanded. Hits show the written line."""

    written: str


class RegionLine(str):
    """A line from one or more alternative readings of a region."""

    region: object
    readings: set[int]
    below_blank = False


class BelowBlank(str):
    """A line of a text file that stands below a blank row."""

    below_blank = True


def _below_blank(filled: list[bool]) -> list[int]:
    """Number the filled rows that stand below a true blank row. Where a blank row follows each line, it is only spacing."""
    rows = [number for number, full in enumerate(filled) if full]
    gaps = [second - first for first, second in zip(rows, rows[1:])]
    spacing = min(gaps) if len(gaps) > 2 else 1
    return [number for number, gap in enumerate(gaps, 1) if gap > spacing]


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


CROP_KEYS = {"region_id", "image_sha256", "box_pixels"}


def _is_crop_note(path: Path) -> bool:
    if path.suffix.lower() != ".json":
        return False
    try:
        data = json.loads(path.read_bytes())
    except (OSError, ValueError, RecursionError):
        return False
    return isinstance(data, dict) and "lines" not in data and CROP_KEYS <= data.keys()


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
        options = " ".join(f"--json-field {_quoted_field(k)}" for k in [*used, likely])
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
        message += f" If {likely!r} holds the text, use --json-field {_quoted_field(likely)}."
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
        rows = text.splitlines()
        lines = [[line] for line in rows if line.strip()]
        for number in _below_blank([bool(line.strip()) for line in rows]) if len(lines) < len(rows) else ():
            lines[number] = [BelowBlank(lines[number][0])]
        return lines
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
                if CROP_KEYS <= data.keys():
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
    if getattr(second, "below_blank", False):
        return False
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
        opened = [entry for entry in second_line if (entry[1][:1] in LINE_OPENERS or entry[1][:1].isspace()) and LEADING_HYPHEN.match(entry[1][found.end():] if (found := LINE_NUMBER.match(entry[1])) else entry[1])]
        for start, first in first_line:
            for end, second in second_line if first.rstrip().endswith(HYPHENS) else opened:
                if _hyphen_wrap(first, second) and _same_reading(first, second):
                    yield start + end, _joined(first, second), (number, number + 1)


def _written_text(text: str) -> bool:
    return bool(text.strip()) and not isinstance(text, Expanded)


def _opens_with_capital(word: str) -> bool:
    if word[:1].isalpha():
        return word[0].isupper()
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
    spelled: list[str] = field(default_factory=list)  # The spellings that the user gave.
    parts: dict[tuple[str, bool], tuple[str, ...]] = field(default_factory=dict, repr=False, compare=False)  # The words of each pattern.
    plain: set[str] = field(default_factory=set, repr=False, compare=False)  # Words of the pages that cannot be the name of the other sex.
    paired: dict[str, set[str]] = field(default_factory=dict, repr=False, compare=False)  # Those that can, with the names in them.
    beside: dict[str | tuple[str, str], list[str] | None] = field(default_factory=dict, repr=False, compare=False)  # Such a word with the words behind it, and the names of the other sex in it.
    other: str = field(default="", repr=False, compare=False)  # The latest of these names.
    far: dict[int | None, set[str]] = field(default_factory=dict, repr=False, compare=False)  # Words of the pages that are no near spelling of a single word, by edit limit.
    apart: dict[str, dict[str, int]] = field(default_factory=dict, repr=False, compare=False)  # Some far words by a part of the term that they hold, as Santa by "ant".
    passed: list[tuple[int, str, int]] = field(default_factory=list, repr=False, compare=False)  # Lines of a page near a full name, where one word is another name.

    def words(self, pattern: tuple[str, bool]) -> tuple[str, ...]:
        """Return the words of a pattern."""
        if pattern not in self.parts:
            cuts = sorted(offset for offset in self.gaps.get(pattern, ()) if 0 < offset < len(pattern[0]))
            self.parts[pattern] = tuple(pattern[0][a:b] for a, b in zip([0, *cuts], [*cuts, None]))
        return self.parts[pattern]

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
    standing: list[tuple[int, str]] = field(default_factory=list, init=False, repr=False, compare=False)  # The lines of each term, sorted.
    unmarked: set[str] = field(default_factory=set, init=False, repr=False, compare=False)
    expanded: set[str] = field(default_factory=set, init=False, repr=False, compare=False)
    crossing: set[str] = field(default_factory=set, init=False, repr=False, compare=False)
    apart: set[str] = field(default_factory=set, init=False, repr=False, compare=False)
    inside: set[str] = field(default_factory=set, init=False, repr=False, compare=False)
    gapped: set[str] = field(default_factory=set, init=False, repr=False, compare=False)
    across: set[str] = field(default_factory=set, init=False, repr=False, compare=False)
    other_name: set[str] = field(default_factory=set, init=False, repr=False, compare=False)  # Francisco for Francisca.
    passed: dict[str, tuple[int, str, int]] = field(default_factory=dict, init=False, repr=False, compare=False)  # The nearest line that is no hit, as Karl Lis for Anna Lis.
    split: dict[str, tuple[str, tuple[int, ...]]] = field(default_factory=dict, init=False, repr=False, compare=False)
    folded: dict[bool, list[tuple[str, str, tuple[int, ...]]]] = field(default_factory=dict, init=False, repr=False, compare=False)  # The lines as searched.
    joined: dict[bool, str | None] = field(default_factory=dict, init=False, repr=False, compare=False)  # The same lines as one text, if it can hold them all.
    common: dict[str, str] = field(default_factory=dict, init=False, repr=False, compare=False)  # Best lines that many pages share.
    repeated: set[str] = field(default_factory=set, init=False, repr=False, compare=False)  # Terms that match on such a line alone.
    image_file: str = field(default="", init=False, repr=False, compare=False)

    @property
    def score(self) -> tuple[int, float]:
        # A join without a hyphen or across words, or a name with a gap, is a guess, so it ranks below a hit at any edit distance.
        # A name written apart or a hit inside a longer word only breaks a tie. Another first name counts as no term.
        return (len(self.terms) - len(self.other_name), -sum(d for d, _ in self.terms.values())
                - 1000 * (len(self.unmarked) + len(self.crossing) + len(self.gapped) + len(self.across)) - (len(self.apart) / 2 + len(self.inside)) / 1000)

    @property
    def rank(self) -> tuple[int, float, int, int]:
        """Order pages by terms found, then by how exact the hits are, then by how near the terms stand.

        A loose hit on a line of many pages does not count. An exact one only stands below other exact hits."""
        found, exact = self.score
        loose = sum(self.terms[label][0] > 0 for label in self.repeated)
        return found - loose, exact, loose - len(self.repeated), -self.line_span

    def is_loose(self, label: str) -> bool:
        """Tell whether a hit may show another name."""
        return self.terms[label][0] > 0 or any(label in marked for marked in (self.unmarked, self.crossing, self.apart, self.inside, self.gapped, self.across, self.other_name))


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
            suggestion = f" Try --term {_quoted(usable)}." if usable else ""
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
        terms.append(Term(variants[0], patterns, gaps, complete=complete, spelled=variants))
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
        for v in variants:
            written = unicodedata.normalize("NFC", v)
            if not INITIAL_I_J.search(written) or is_cyrillic_term(v):
                continue
            given = fold_latin(v)
            own = groups[stem(given, False), False]
            for letter in "IJ":
                text = INITIAL_I_J.sub(letter, written)
                if text == written or (whole := fold_latin(text)) == given or (stem(whole, False), False) in groups:
                    continue
                base, endings = next(((found[1], ends) for rule, ends in I_J_ENDINGS if (found := rule.fullmatch(whole))), (whole, RESPELLED_ENDINGS[False]))
                pattern = (base, False)
                if pattern not in groups and pattern not in term.respelled:
                    term.respelled[pattern] = term.capital[pattern] = frozenset(e for e in endings if groups.get((stem(base + e, False), False), own) == own)
                    term.gaps.setdefault(pattern, set()).update(_gap_offsets(re.split(r"[\W\d_]+", text), False)[1])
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


SHELL_SIGNS = re.compile(r'[\x00-\x1f\x7f"$`\\!%“”„]+')


def _quoted(value: str) -> str:
    """Quote a suggested term for cmd.exe, PowerShell, bash and zsh. The search ignores the signs that they would expand."""
    return '"' + " ".join(SHELL_SIGNS.sub(" ", value).split()) + '"'


def _quoted_field(name: str) -> str:
    """Quote a suggested field name. It must stay exact, so one with signs that a shell expands stands in the single quotes of bash."""
    return shlex.quote(name) if SHELL_SIGNS.search(name) or shlex.quote(name) == name else f'"{name}"'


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
    return " ".join(f"--term {_quoted('|'.join(group))}" for group in kept if group)


def term_notes(values: list[str], places: dict[str, str] | None = None, turned: Container[str] = ()) -> list[str]:
    """Explain characters that a query drops, and word order that it requires.

    For a table, `places` holds the place of each spelling. `turned` holds the terms whose words stand on a page in another order, or with a name between them.
    """
    def name(variant: str) -> str:
        return repr(variant) + (places or {}).get(variant, "")

    dropped: dict[str, None] = {}
    ordered: list[str] = []
    joined: list[str] = []
    different = False
    starred: dict[str, None] = {}
    signs: set[str] = set()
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
            joined.append(f"{_first([name(v) for v in listed])} (use {' '.join('--term ' + _quoted('|'.join(spellings)) for spellings in names)})")
        orders = Counter(tuple(sorted(v.casefold().split())) for v in dict.fromkeys(variants))
        for v in variants:
            plain = LETTER_SET.sub(r"\1\2", v)
            if plain != v or WILDCARD.search(v):
                signs.update("[" if plain != v else "", *WILDCARD.findall(plain))
                starred[f"{name(v)} as {WILDCARD.sub('', plain)!r}"] = None
            cyr = is_cyrillic_term(v)
            # The folds drop hard and soft signs and apostrophe letters on purpose.
            lost = "".join(
                ch if ch.isalnum() and unicodedata.category(ch) != "Lm" and ch not in "ъьЪЬ"
                and not normalize_for_script(ch, cyr) else " " for ch in v)
            for part in lost.split():
                dropped[f"{part!r} in {name(v)}"] = None
            words = [w for w in v.split() if len(stem(normalize_for_script(w, cyr), cyr)) >= 3]
            if v not in listed and v not in operators and len(words) > 1 and orders[tuple(sorted(v.casefold().split()))] == 1 and value in turned:
                ordered.append(name(v))
                split = split or " ".join(f"--term {_quoted(w.strip(',;'))}" for w in dict.fromkeys(words))
    notes = []
    if operators:
        text, command = next(iter(operators.items()))
        notes.append(f"OR, AND and NOT do not work inside a term, so the search reads each of these as one name: {_first(list(map(name, operators)))}. "
                     f"Only '|' separates spellings or names. For {text!r}, use {command}."
                     + (" Give each name that must stand on the page its own --term, with --min-terms." if " --term " in command else "")
                     + (" The search cannot leave a name out." if " NOT " in text else ""))
    if joined:
        notes.append(f"Only '|' separates spellings, so the search reads each of these as one name: {_first(joined)}. "
                     "For different names, use one --term each."
                     + (" For spellings of one name, put '|' between them." if different else ""))
    if starred:
        *others, last = (name for sign, name in WILDCARD_NAMES.items() if sign in signs)
        named = f"{', '.join(others)} and {last} are no wildcards here and have" if others else f"{last} is no wildcard here and has"
        notes.append(f"{named[0].upper()}{named[1:]} no effect. The search reads {_first(list(starred))}. "
                     f"List the spellings with '|' instead, such as --term {_quoted('Kowalski|Kowalewski')}.")
    if dropped:
        notes.append(f"Characters left out of the search: {_first(list(dropped))}. "
                     "The search compares basic letters of one script, Latin or Cyrillic.")
    if ordered:
        notes.append(f"Word order counts in {_first(ordered)}. "
                     f"If the words can stand in another order, or have another name between them, use {split}.")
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


@lru_cache(maxsize=65536)  # Pages repeat their words.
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


@lru_cache(maxsize=4096)
def _name_edges(word: str, cyrillic: bool, reading: int) -> list[int]:
    """Return the folded offsets of a hyphen or bracket before a capital, as in 'Kowalska-Wilk' or 'Jan(Johann)'."""
    if GAP_LABEL.search(word):
        return []
    cuts = [n for n in range(1, len(word) - 1) if word[n] in (*HYPHENS, *"()[]") and word[n - 1].isalpha() and word[n + 1].isupper()]
    return _gap_offsets([word[a:b] for a, b in zip([0, *cuts], cuts)], cyrillic, reading)[1]


WHOLE, ENDING, APART, INSIDE, CROSSING, GAPPED = range(6)

# A surname can have such a start written apart, as Mc Donald, Di Stefano and van den Berg.
NAME_PREFIXES = frozenset("mc mac fitz o st le la de di du da del della dos das van von der den ter ten".split())
PARTS_OF_SURNAMES = NAME_PREFIXES | {"e", "y", "das"}
# In lower case, "le" and "la" are articles, and "der" and "den" too without a "van" before them. "Maria di Pietro" is the child of Pietro.
SMALL_PREFIXES = NAME_PREFIXES - {"o", "st", "le", "la", "der", "den", "di"}


def _is_prefix(parts: list[str], at: int, inside: bool) -> bool:
    """Tell whether a word is the start of a surname written apart. `inside` says that another part of the name stands before it."""
    word, following = "".join(filter(str.isalpha, parts[at])).casefold(), parts[at + 1]
    if word not in NAME_PREFIXES or parts[at] == "O." or word == "le" and _word_fold(following, False, 0) == "maire":  # The mayor in French acts.
        return False
    return (_opens_with_capital(following) or following in NAME_PREFIXES) and (
        inside or _opens_with_capital(parts[at]) or word in SMALL_PREFIXES and at > 0 and _opens_with_capital(parts[at - 1]))


def _word_parts(raw: str, location: tuple[int, ...], words: re.Pattern[str] = WORD_GAP) -> list[str]:
    if len(location) == 2 and (number := LINE_NUMBER.match(raw)):
        following = int(number[1] or number[2]) + 1
        raw = re.sub(rf" \| (?:\[0*{following}\]\s*|0*{following}[.):]\s+)(?=\S)", " | ", raw, count=1)
    if len(location) == 2:
        raw = WRAP_GAP.sub("", raw)
    raw = _without_notes(raw)
    return words.split(GAP.sub(" ", raw) if _may_have_gap(raw) else raw)


def _may_have_gap(raw: str) -> bool:
    return "…" in raw or "..." in raw or "_" in raw and "__" in raw or ("[" in raw or "(" in raw) and GAP_SIGN.search(raw) is not None


def _may_have_note(raw: str) -> bool:
    """Tell at little cost whether a text can hold a note or a gap."""
    return "[" in raw or "(" in raw or "…" in raw or "..." in raw or "__" in raw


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
    marks: list[str] = []

    def joined(at: int) -> bool:
        """Tell whether only a space or the end of a line parts the start of a surname from the rest. "Mac, Donald" is no Macdonald."""
        if not marks:  # Most lines need none.
            marks.extend(_word_parts(raw, location, MARKS_AND_WORDS)[1::2])
        return parts[at][-1:] not in tuple(".!?…") and not marks[at].strip(" \t|")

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
            while at < len(offsets) and offsets[at] < end and (offsets[at] - start in allowed or not pattern[1] and end - offsets[at] > 2
                                                               and (at > first or start == (offsets[at - 1] if at else 0)) and _is_prefix(parts, at, at > first)
                                                               and joined(at)):
                at += 1
            if at == len(offsets) or offsets[at] >= end:
                rest = offsets[at] - end if at < len(offsets) else 0
                apart = any(offset - start not in allowed for offset in offsets[first:at])
                if pattern in term.respelled:
                    if start != (offsets[first - 1] if first else 0):
                        start = text.find(pattern[0], start + 1)
                        continue
                    word = text[start:offsets[at]] if at < len(offsets) else text[start:]
                    endings = term.respelled[pattern]
                    fits = (CYRILLIC_ADJ if pattern[1] else LATIN_ADJ).sub(r"\1", word) == pattern[0] if endings is None \
                        else word[len(pattern[0]):] in endings
                    if fits and word[len(pattern[0]):] in term.capital.get(pattern, ()):
                        fits = _opens_with_capital(parts[first]) and "ы" not in parts[first].casefold() and not (  # "5 Iulii" is a date.
                            pattern[0].startswith(("iul", "iun", "jul", "jun")) and first and DAY_NUMBER.fullmatch(parts[first - 1]))
                    if fits and not apart:
                        return ENDING if rest else WHOLE
                    best = min(best, APART) if fits else best
                    start = text.find(pattern[0], start + 1)
                    continue
                begin = offsets[first - 1] if first else 0
                stop = end + rest
                if rest and (edges := _name_edges(parts[at], pattern[1], reading)):
                    last = offsets[at - 1] if at else 0
                    stop = last + next(iter(edges[bisect_left(edges, end - last):]), stop - last)
                    rest = stop - end
                opens = start == begin or start - begin in _name_edges(parts[first], pattern[1], reading) or long and (
                    start - begin in _inner_starts(parts[first], pattern[1], reading)
                    or start - begin <= 5 and text[begin:start] in PLACE_PREFIXES)
                if rest == 0 and opens and not apart:
                    return WHOLE
                # A case ending is short. The longest adjectival one, as in 'Buskiego', has four letters.
                # No ending starts with a double n, as the rest of Marianna does after Maria.
                # A patronymic or a derived surname is another name.
                derived = rest and rest <= 6 and (
                    DERIVED.fullmatch(text, end, stop)
                    or pattern in term.complete and SURNAME_END.fullmatch(text, end, stop)
                    or pattern in term.complete and pattern[0][-1] not in "aeiouyаеиоуя" and FEMININE_NAME.fullmatch(text, end, stop)
                    or text[end:stop] == "ив" and re.search("[іi]в", parts[at], re.I)  # Романів, a surname from Роман.
                    or pattern[0][-1] == "s" and text[end:stop] in AFTER_S
                    or pattern[0].endswith(("ов", "ев", "ov", "ev", "ow", "ew")) and PATRONYMIC.fullmatch(text, end, stop))
                ending = opens and not derived and (
                    not rest or rest <= 3 and (not long or text[end:end + 2] not in ("nn", "нн"))
                    or rest == 4 and stem(text[start:stop], pattern[1]) == pattern[0]
                    or long and rest <= 5 and LONG_ENDINGS.fullmatch(text, end, stop) is not None)
                if ending and long and not apart:
                    return WHOLE
                best = min(best, INSIDE if not ending else APART if apart else ENDING)
            start = text.find(pattern[0], start + 1)
    return best


@lru_cache(maxsize=65536)
def _start_edits(name: str, word: str) -> tuple[int, int]:
    """Return the edits between a name and a whole word, and between the name and the nearest start of the word."""
    row = list(range(len(word) + 1))
    for at, letter in enumerate(name, 1):
        left, row[0] = row[0], at
        for n, other in enumerate(word, 1):
            left, row[n] = row[n], min(row[n] + 1, row[n - 1] + 1, left + (letter != other))
    return row[-1], min(row)


@lru_cache(maxsize=4096)
def _name_forms(name: str) -> frozenset[str]:
    from evidence_audit import _case_forms
    return frozenset(map(_spelling, (name, *_case_forms(name))))


@lru_cache(maxsize=65536)
def _same_name(name: str, word: str, cyrillic: bool, last: bool, allowed: int = 0) -> bool:
    """Tell whether one word of a full name fits one word of a page. Anna fits Ana, Hanna and Anny, and not Karl."""
    if name == word:
        return True
    if len(word) > 2 * len(name) + 12:
        return last and name in word[:200]
    allowed = allowed or max(1, len(name) // 4 + (len(name) > 8))
    whole, start = _start_edits(name, word)
    if last:
        return start <= allowed or name in word
    return (whole <= allowed or name.startswith(word)  # J. for Jan.
            or word.startswith(name) and (len(word) - len(name) < 3 or word[len(name):] in RESPELLED_ENDINGS[cyrillic])
            or len(name) > 3 and word.endswith(name)
            or len(name) > 4 and any(ending and word.endswith(ending) and _start_edits(name, word[:-len(ending)])[0] <= allowed for ending in RESPELLED_ENDINGS[cyrillic])
            or len(name) > 4 and name.endswith("us") and word in (name[:-2] + "i", name[:-2] + "o", name[:-2] + "um")  # Petri for Petrus.
            or _spelling(word) in _name_forms(name))


def _all_words_fit(term: Term, pattern: tuple[str, bool], raw: str, location: tuple[int, ...], limit: int | None) -> bool:
    """Tell whether a near spelling of a full name can be that name. Karl Zimmermann is as near to Anna Zimmermann as a misread name, but is another person.

    Without `limit`, each word must fit its own word of the name.
    """
    names, cyr = term.words(pattern), pattern[1]
    if len(names) < 2:
        return True
    small = NAME_PREFIXES | {"e", "y", "i", "d", "do", "das", "zu", "af", "av"}
    parts = _word_parts(raw, location)
    for reading in (0,) if raw.isascii() else (0, -1):
        words = [word for part in parts if (word := _word_fold(part, cyr, reading))]
        due: list[set[int]] = [{0} for _ in range(len(words) + 3)]  # The words of the name that can stand next, by place.
        for at, word in enumerate([*words, ""]):
            for n in range(len(names) + 1):
                if n not in due[at]:
                    continue
                if n == len(names):
                    return True
                if len(names[n]) < 3 or names[n] in small:
                    due[at].add(n + 1)
                if not word:
                    continue
                last = n + 1 == len(names)
                if n and (word in small or at + 1 < len(words) and (words[at + 1].startswith(names[n]) or _same_name(names[n], words[at + 1], cyr, last))):  # Maria Rosa Lis for Maria Lis.
                    due[at + 1].add(n)
                if _same_name(names[n], word, cyr, last):
                    due[at + 1].add(n + 1)
                if n and not last and limit is not None and _same_name(names[n + 1], word, cyr, n + 2 == len(names)):  # Ana Lopes for Ana Eva Lopes.
                    due[at + 1].add(n + 2)
                if not last and len(word) > len(names[n + 1]) + len(names[n]) // 2 and _same_name(  # Lis-Sowa and d'Araujo are one word.
                        names[n] + names[n + 1], word, cyr, n + 2 == len(names), max(1, min(len(names[n]), len(names[n + 1])) // 4)):
                    due[at + 1].add(n + 2)
                if at + 1 < len(words) and len(word) + len(words[at + 1]) <= len(names[n]) + 4 and _same_name(names[n], word + words[at + 1], cyr, last):
                    due[at + 2].add(n + 1)
        if limit is None:
            continue
        # Drop the line only if each near place shows a known first name of somebody else.
        places = [at for at, word in enumerate(words) if word not in small]
        wanted = [name for name in names if name not in small]
        near = [places[n:n + len(wanted)] for n in range(len(places) - len(wanted) + 1)]
        near = [place for place in near if _word_distance(pattern[0], "".join(words[place[0]:place[-1] + 1])) <= limit
                and any(_same_name(name, words[at], cyr, name is names[-1]) for name, at in zip(wanted, place))]
        if not near or any(not any(_another_first_name(name, words[at], cyr) for name, at in zip(wanted, place)) for place in near):
            return True
    return False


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
                        if dist <= limit and (best is None or dist < best[0]) and _all_words_fit(term, (pattern, cyr), raw, location, limit):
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
        # Without wraps and second readings, one look at the whole page rules the pattern out.
        whole = page_text.get(cyr) if len(every[cyr]) == len(lines) else None
        for normalized, raw, location in cache[cyr] if whole is None or pattern in whole else ():
            if pattern in normalized and _may_fit(term, (pattern, cyr), raw, location):
                fit = _word_fit(term, (pattern, cyr), raw, location)
                if fit == WHOLE:
                    return 0, raw, location, fit
                if fit == ENDING:
                    ending = ending or (0, raw, location, fit)
                    if "" not in (term.respelled.get((pattern, cyr)) or ("",)):
                        break  # No line can fit better: this pattern needs an ending.
                elif (fit == APART or (pattern, cyr) not in term.respelled) and (doubtful is None or fit < doubtful[3]):
                    doubtful = (0, raw, location, fit)
        if ending:
            return ending
    if doubtful:
        return doubtful[3] == CROSSING and (_near_word(term, max_edits, cache) or _gap_hit(term, lines)) or doubtful

    best = _nearest(term, max_edits, cache, {cyr: text for cyr, text in page_text.items() if text is not None and len(every[cyr]) == len(lines)})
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


@lru_cache(maxsize=1024)
def _pieces(pattern: str, limit: int) -> tuple[str, ...]:
    """Cut a pattern into one piece more than it may have edits. A line within the limit holds one of them unchanged."""
    size = len(pattern) // (limit + 1)
    if size < 3:  # Such short pieces stand in most lines.
        return ("",)
    return (*(pattern[n * size:(n + 1) * size] for n in range(limit)), pattern[limit * size:])


def _around(pattern: str, limit: int, pieces: tuple[str, ...], text: str) -> str:
    """Return the part of a line that holds all places within the limit. They lie around a piece that stands unchanged."""
    if pieces == ("",):
        return text
    held = [piece for piece in pieces if piece in text]
    start = min(text.find(piece) - pattern.rfind(piece) for piece in held) - limit
    return text[max(0, start):max(text.rfind(piece) - pattern.find(piece) for piece in held) + len(pattern) + limit]


def _nearest(
    term: Term, max_edits: int | None, cache: dict[bool, list[tuple[str, str, tuple[int, ...]]]], whole: dict[bool, str],
) -> tuple[int, str, tuple[int, ...], int] | None:
    """Find the nearest spelling in any line. `whole` holds the text of a page that is the sum of its lines."""
    best = None
    for pattern, cyr in term.patterns:
        measured = set()
        limit = term.limit((pattern, cyr), max_edits)
        if not limit:
            continue
        min_length = len(pattern) - limit
        several = len(term.words((pattern, cyr))) > 1
        pieces = _pieces(pattern, limit)
        if cyr in whole:
            pieces = tuple(piece for piece in pieces if piece in whole[cyr])
        for normalized, raw, location in cache[cyr]:
            if len(normalized) < min_length or normalized in measured:
                continue
            for piece in pieces:
                if piece in normalized:
                    break
            else:
                continue
            measured.add(normalized)
            dist = substring_distance(pattern, _around(pattern, limit, pieces, normalized))
            if dist > limit or best is not None and dist >= best[0]:
                continue
            if several and not _all_words_fit(term, (pattern, cyr), raw, location, limit):
                term.passed.append((dist, raw, limit))
                continue
            if dist == 1:
                return dist, raw, location, WHOLE
            best = (dist, raw, location, WHOLE)
    return best


def _unmarked_hits(term: Term, lines: list[list[str]]) -> Iterator[tuple[str, tuple[int, ...]]]:
    for cyr in dict.fromkeys(cyr for _, cyr in term.patterns):
        patterns = [p for p, script in term.patterns if script == cyr and len(p) >= 6]
        if patterns:
            for normalized, raw, location in _unmarked_wraps(lines, cyr):
                # A case ending is short. A longer rest, as in 'Kowal' and 'skarżył', is another word.
                if any(p in normalized and len(normalized.partition(p)[2]) <= 4
                       and not any(p in normalize_for_script(part, cyr) for part in raw.split(" | ")) for p in patterns):
                    yield raw, location


def _outside_longer_names(
    term: Term, terms: list[Term], hit: tuple[int, str, tuple[int, ...], int], lines: list[list[str]], max_edits: int | None,
    cache: dict[bool, list[tuple[str, str, tuple[int, ...]]]], page_text: dict[bool, str | None],
    every: dict[bool, list[tuple[str, str, tuple[int, ...]]]],
) -> tuple[int, str, tuple[int, ...], int] | None:
    """Search again if the hit lies in a word that stands for a longer term, as Jan in 'Januszewski'."""
    longer = [(other, pattern, p) for other in terms if other is not term for pattern in other.patterns
              for p, cyr in term.patterns if cyr == pattern[1] and len(p) < len(pattern[0]) and p in pattern[0]]
    if not longer or hit[3] != INSIDE and not any(
            len(location) == 2 and location[0] == hit[2][0] for entries in cache.values() for _, _, location in entries):
        return hit

    def is_other(word: str, cyr: bool) -> bool:
        text = _word_fold(word, cyr, 0)
        for other, pattern, p in longer:
            if pattern[1] != cyr or p not in text:
                continue
            if pattern[0] in text:
                if p not in text.replace(pattern[0], " ") and (pattern not in other.respelled or _word_fit(other, pattern, word, (1,)) <= ENDING):
                    return True
            elif text.count(p) == 1 and _word_distance(pattern[0], text) <= other.limit(pattern, max_edits):
                return True
        return False

    written: dict[str, str] = {}
    left = {}
    for cyr, entries in cache.items():
        # The start of a wrapped name, as 'Иван-' before 'овъ', is no name of its own.
        wrapped = {location[0] for _, raw, location in entries if len(location) == 2
                   and any(word not in raw and is_other(word, cyr) for word in _word_parts(raw, location))}
        left[cyr] = []
        for normalized, raw, location in entries:
            text = raw
            for word in _word_parts(raw, location) if any(p in normalized for _, _, p in longer) else ():
                if is_other(word, cyr):
                    text = text.replace(word, " ") if word in raw else ""
            if len(location) == 1 and location[0] in wrapped:
                text = " ".join(text.split()[:-1])
            if text != raw:
                written[text] = raw
                normalized = normalize_for_script(text, cyr)
            left[cyr].append((normalized, text, location))
    if hit[1] not in written.values():
        return hit
    found = _best_hit(term, lines, max_edits, left, dict.fromkeys(page_text), every)  # Text without the longer names.
    return found and (found[0], written.get(found[1], found[1]), *found[2:])


def _without_other_names(
    term: Term, hit: tuple[int, str, tuple[int, ...], int], lines: list[list[str]], max_edits: int | None,
    cache: dict[bool, list[tuple[str, str, tuple[int, ...]]]], page_text: dict[bool, str | None],
    every: dict[bool, list[tuple[str, str, tuple[int, ...]]]],
) -> tuple[tuple[int, str, tuple[int, ...], int], bool]:
    """Search again if the hit holds the name of the other sex, as Francisco for Francisca. Return the best hit, and whether it still shows only that name."""
    if term.other and _only_other_names(term, term.other, max_edits, page_text, every, len(lines)):  # Pages repeat their names.
        return hit, True
    first = _other_names(term, hit[1], hit[2])
    if not first:
        return hit, False
    single = not any(len(cuts) > 1 for cuts in term.gaps.values())
    if single and (found := CAPITAL_WORD.search(first[0]) or SMALL_WORD.search(first[0])) and found[0] != term.other:
        term.other = found[0]
        if _only_other_names(term, term.other, max_edits, page_text, every, len(lines)):
            return hit, True
    written: dict[str, str] = {}
    page = "\n".join([raw for entries in cache.values() for _, raw, _ in entries])
    words = set(page.split())
    paired = _paired_words(term, words)
    near = _near_words(term, max_edits, words) if single else set()

    def without(cyr: bool, entries: list[tuple[str, str, tuple[int, ...]]], only: str = "", near: Collection[str] = ()) -> Iterator[tuple[str, str, tuple[int, ...]]]:
        for normalized, raw, location in entries:
            text = raw
            names = first if raw == hit[1] and location == hit[2] else _other_names(term, raw, location, paired)
            if only and names and normalized.count(only) <= sum(only in _word_fold(word, cyr, 0) for word in names):
                continue  # Nothing else on the line fits.
            for word in names:
                text = text.replace(word, " ") if word in raw else ""
            if text != raw:
                if near and not any(word in text for word in near):
                    continue
                written[text] = raw
                fold = _word_fold(names[0], cyr, 0)
                normalized = normalized.replace(fold, "") if not cyr and len(names) == raw.count(names[0]) == normalized.count(fold) == 1 and text else normalize_for_script(text, cyr)
            yield normalized, text, location

    found = None
    whole = dict.fromkeys(page_text)
    if not single:
        found = _best_hit(term, lines, max_edits, {cyr: list(without(cyr, entries)) for cyr, entries in cache.items()}, whole, every)
    else:  # For a single word, look at the few lines that hold it, and then at each word of the page. Pages repeat their words.
        for pattern, cyr in term.patterns:
            left = [entry for entry in without(cyr, [entry for entry in cache.get(cyr, ()) if pattern in entry[0]], pattern) if pattern in entry[0]]
            if left and (hit_here := _best_hit(term if len(term.patterns) == 1 else replace(term, patterns=[(pattern, cyr)]), lines, max_edits, {cyr: left}, whole, every)) and hit_here[0] == 0 and hit_here[3] != CROSSING and (
                    found is None or hit_here[3] < found[3]):
                found = hit_here
        if found is None and near:
            found = _near_word(term, max_edits, {cyr: list(without(cyr, [entry for entry in entries if any(word in entry[1] for word in near)], "", near)) for cyr, entries in cache.items()})
        found = found or (_gap_hit(term, lines) if _may_have_gap(page) else None)
    return ((found[0], written.get(found[1], found[1]), *found[2:]), False) if found and found[3] != CROSSING else (hit, True)


@lru_cache(maxsize=1024)
def _parts(pattern: str, limit: int) -> tuple[str, ...]:
    """Cut a pattern into one part more than it may have edits, the longest first. No part may be shorter than two letters, so a short pattern gives ("",)."""
    size, more = divmod(len(pattern), limit + 1)
    cuts = [n * size + min(n, more) for n in range(limit + 2)]
    return ("",) if size < 2 else tuple(pattern[a:b] for a, b in zip(cuts, cuts[1:]))


def _only_other_names(
    term: Term, other: str, max_edits: int | None, page_text: dict[bool, str | None], every: dict[bool, list[tuple[str, str, tuple[int, ...]]]], lines: int,
) -> bool:
    """Tell with one look at a page whether nothing but this name of the other sex comes near a single search word. A page that needs a closer look gives False."""
    whole = page_text.get(False)
    if whole is None or len(every) > 1 or len(every[False]) != lines:
        return False
    fold = _word_fold(other, False, 0)
    if not (count := whole.count(fold)) or any(cyr for _, cyr in term.patterns):
        return False
    # A near spelling holds one of these parts unchanged. If they stand in other words too, compare each word.
    page = "\n".join([raw for _, raw, _ in every[False]])
    loose = [part for pattern, cyr in term.patterns for part in _parts(pattern, term.limit((pattern, cyr), max_edits))
             if (held := whole.count(part) - count * fold.count(part)) and (not part or held != sum([page.count(f" {word} ") * times for word, times in term.apart.get(part, {}).items()]))]
    places = page.split(other)
    words = set(page.split()) if loose else set()
    if len(places) != count + 1 or _may_have_gap(page) or loose and any(word.strip(".,;:") != other for word in _near_words(term, max_edits, words)):
        return False
    for part in filter(None, loose):  # Pages repeat these words too.
        known = term.apart.setdefault(part, {})
        for word in words if len(known) < 9 else ():
            if word.isalpha() and word != other and (times := _word_fold(word, False, 0).count(part)):
                known[word] = times
    for text in {part[:60] for part in places[1:]}:
        if term.beside.get((other, text)):  # Books repeat their formulas.
            continue
        behind = text.partition("\n")[0]
        if len(text) == 60 and behind == text:
            if len(words := text.split()) < 6:  # The last word can be cut.
                return False
            behind = text[:text.rfind(words[-1])]
        if text[:1].isalnum() or text[:1] == "-" or _may_have_note(behind) or not (names := _other_names(term, other + behind, (1,), (other,))):
            return False
        term.beside[other, text] = names
    return True


def _near_words(term: Term, max_edits: int | None, page: set[str]) -> set[str]:
    """Return the words of a page that can be a near spelling of a single word, or hold one."""
    far = term.far.setdefault(max_edits, set())
    words = page - far
    if len(far) > 200000:
        far.clear()
    limits = [(pattern, cyr, limit) for pattern, cyr in term.patterns if (limit := term.limit((pattern, cyr), max_edits))]
    far.update([word for word in words if word == "|" or (bare := word.strip(".,;:()")).isdigit() or bare.isalnum() and all(
        _word_distance(pattern, fold) > limit for pattern, cyr, limit in limits for fold, _ in _folds(bare, cyr))])
    return words - far


def _across_line_end(term: Term, lines: list[list[str]], page_text: dict[bool, str | None], cache: dict[bool, list[tuple[str, str, tuple[int, ...]]]]) -> tuple[str, tuple[int, ...]] | None:
    """Find a full name in its exact spelling that a line end cuts between two words, as "Joaquim" above "Quintella, lavrador"."""
    small = NAME_PREFIXES | {"e", "y", "i", "das"}
    for pattern in term.patterns:
        cyr = pattern[1]
        if len(term.gaps.get(pattern, ())) < 2:
            continue
        names = [name for name in term.words(pattern) if name not in small]
        whole = page_text.get(cyr)
        if len(names) < 2 or whole is not None and not all(name in whole for name in names):
            continue

        def fits(words: list[str], wanted: list[str], last: bool) -> bool:
            return len(words) == len(wanted) and all(
                _opens_with_capital(word) and (fold := _word_fold(word, cyr, 0)).startswith(name)
                and (fold in surnames or stem(fold, cyr) == name if last and name is wanted[-1] else fold[len(name):] in RESPELLED_ENDINGS[cyr]) for word, name in zip(words, wanted))

        from evidence_audit import _case_forms
        # Silveira is another surname than Silva, so the next line must begin with the whole surname or a case form of it.
        whole_names = {normalize_for_script(spelling.split()[-1], cyr) for spelling in term.spelled if is_cyrillic_term(spelling) == cyr}
        surnames = {names[-1], *whole_names}.union(*map(_case_forms, whole_names))
        first_name, size = names[0], -len(pattern[0]) - 12
        ends = {location[0] for normalized, _, location in cache.get(cyr, ()) if first_name in normalized[size:]}
        for number in sorted(n for n in ends if n < len(lines)) if whole is not None else range(1, len(lines)):
            first_line, second_line = lines[number - 1:number + 1]
            for first in filter(_written_text, first_line):
                if not first.rstrip()[-1].isalpha():
                    continue
                for second in filter(_written_text, second_line):
                    if getattr(second, "below_blank", False) or not _same_reading(first, second):
                        continue
                    upper, lower = _unnumbered(first, second)
                    above = [word for word in upper[-200:].split() if word.casefold() not in small]
                    cuts = [cut for cut in range(1, len(names)) if fits(above[-cut:], names[:cut], False)]
                    if not cuts:
                        continue
                    below, marks, joins = [], [""], [False]
                    for piece in re.finditer(r"([^\W\d_][^\s,;:/|]*)([\s,;:/|]*)", lower[:200]) if lower.lstrip()[:1].isalpha() else ():
                        if piece[1].casefold() in small:
                            joins[-1] = True
                        else:
                            below.append(piece[1])
                            marks.append(piece[2])
                            joins.append(False)
                    for cut in cuts:
                        rest = len(names) - cut
                        # A second capital word below is the next row of a list, as in "Nowak Jan" above "Lis Piotr".
                        if fits(below[:rest], names[cut:], True) and all(map(_plain, marks[1:rest])) and not any(
                                map(_full_stop, (*above[-cut:], *below[:rest - 1]))) and not (
                                below[rest:] and _plain(marks[rest]) and not joins[rest] and not _full_stop(below[rest - 1]) and _opens_with_capital(below[rest])):
                            return f"{first.strip()} | {second.strip()}", (number, number + 1)
    return None


Places = dict[str, dict[int, "tuple[int, str, tuple[int, ...], str, tuple[str, bool]] | None"]]  # {label: {line: hit}}. None is the hit shown.


def _line_span(terms: list[Term], result: PageResult, every: dict[bool, list[tuple[str, str, tuple[int, ...]]]]) -> tuple[int, Places]:
    """Return the smallest distance in lines that holds one hit for each term found, and the lines where each term with an exact hit stands. Hits on one line need no search."""
    if len(set(result.locations.values())) == 1:
        return 0, {}
    points = []
    exact: Places = {}
    for term in (t for t in terms if t.label in result.terms):
        label = term.label
        lines = set(result.locations[label])
        if result.terms[label][0] == 0 and all(label not in marked for marked in (result.unmarked, result.crossing, result.gapped, result.across, result.other_name)):
            worst = INSIDE if label in result.inside else APART if label in result.apart else ENDING
            single = set(lines) if len(lines) == 1 else set()
            places = None
            if worst != INSIDE and label not in result.expanded:
                places = exact[label] = dict.fromkeys(lines)
            for pattern in term.patterns:
                for normalized, raw, location in every.get(pattern[1], ()):
                    # A wrap repeats the hits of its two lines.
                    if pattern[0] in normalized and single.isdisjoint(location) and (fit := _word_fit(term, pattern, raw, location)) <= worst:
                        lines.update(location)
                        if places is not None:
                            for line in location:
                                places.setdefault(line, (fit, raw, location, normalized, pattern))
                        if len(location) == 1:
                            single.update(location)
        points += [(line, label) for line in lines]
    points.sort()
    result.standing = points
    return _nearest_lines(points, len(result.terms)), exact


def _nearest_lines(points: list[tuple[int, str]], count: int) -> int:
    """Return the smallest distance in lines that holds each of `count` terms. The points hold a line and a term, in the order of the lines."""
    held: Counter[str] = Counter()
    best, start = points[-1][0] - points[0][0], 0
    for line, label in points:
        held[label] += 1
        while held[points[start][1]] > 1:
            held[points[start][1]] -= 1
            start += 1
        if len(held) == count:
            best = min(best, line - points[start][0])
    return best


def _lines_apart(result: PageResult) -> int:
    """Return how many lines lie between the terms of a page, if so many that two entries can hold them, or 0."""
    if result.line_span <= FAR_LINES:
        return 0
    # Beside a loose hit, any other line that fits the term as loosely can stand nearer.
    points = result.standing + [(line, label) for label, places in result.other_lines.items() if result.is_loose(label) for place in places for line in place]
    apart = _nearest_lines(sorted(points), len(result.terms))
    return apart if apart > FAR_LINES else 0


def _show_together(terms: list[Term], result: PageResult, exact: Places) -> None:
    """Show terms on the line that holds most of them, as Jan and Kowal on the line of Jan Kowal. Others keep their first best line."""
    left = [term for term in terms if term.label in exact]

    def stands(term: Term, line: int) -> bool:
        """Tell whether the line has a word for this term alone. In "Marian Kowal" the word Marian does not stand for Maria too."""
        if not (hit := exact[term.label][line]):
            return True
        fit, raw, _, text, pattern = hit
        # Beside a whole Jan, the case form Jana counts, but not the village Janowa.
        if isinstance(raw, Expanded) or fit not in (WHOLE, APART) and pattern not in term.respelled and not any(
                _is_form(token, *pattern, RESPELLED_ENDINGS[pattern[1]]) for token in raw.split()):
            return False
        for other in terms:
            for longer, cyr in other.patterns if other is not term and line in exact.get(other.label, ()) else ():
                if cyr == pattern[1] and pattern[0] in longer:
                    text = text.replace(longer, " ")
        return pattern[0] in text

    while len(left) > 1:
        counts = Counter(chain.from_iterable(exact[term.label] for term in left))
        best, group = (1, 0, 0), []
        for count, line in sorted((-count, line) for line, count in counts.items() if count > 1):
            if best[:2] >= (-count, -count):  # A later line cannot be better.
                break
            held = [term for term in left if line in exact[term.label] and stands(term, line)]
            whole = sum(not (hit := exact[term.label][line]) or hit[0] == WHOLE for term in held)
            if (len(held), whole, -line) > best and len(held) > 1:
                best, group = (len(held), whole, -line), held
        if not group:
            return
        for term in group:
            if hit := exact[term.label][-best[2]]:
                result.terms[term.label], result.locations[term.label] = (0, _written(hit[1])), hit[2]
        left = [term for term in left if term not in group]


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
                    limit and len(normalized) >= len(p) - limit and substring_distance(p, normalized) <= limit and _all_words_fit(term, (p, cyr), raw, location, limit)
                    for p in patterns for limit in [term.limit((p, cyr), max_edits)]
                )
            added = sum(p[0] in normalized and _word_fit(term, p, raw, location) <= APART for p in respelled)
            if checked[key] or added:
                found.add(location)
                exact[location] = max(exact[location], added + sum(normalized.count(p) for p in patterns))
                if (added or any(p in normalized and _word_fit(term, (p, cyr), raw, location) != INSIDE for p in patterns)) and not _other_names(term, raw, location):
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


def _word_count(text: str) -> int:
    return len(MIXED_WORD.findall(text))


def search_page(
    page: str, lines: list[list[str]], terms: list[Term], max_edits: int | None, common: Container[tuple[str, str]] = (),
) -> PageResult:
    """Search one page. A hit on a line in 'common', such as a signature, gives way to any other hit, but an exact one only to an exact one."""
    _check_edit_limit(terms, max_edits)
    result = PageResult(page)
    cache, page_text = result.folded, result.joined
    every: dict[bool, list[tuple[str, str, tuple[int, ...]]]] = {}
    page_terms = _for_page(terms, lines)
    for term in page_terms:
        term.passed.clear()
        hit = _best_hit(term, lines, max_edits, cache, page_text, every)
        if hit is not None and hit[0] == 0 and hit[3] <= INSIDE and len(page_terms) > 1:
            hit = _outside_longer_names(term, page_terms, hit, lines, max_edits, cache, page_text, every)
        shared = None
        if hit is not None and (term.label, _written(hit[1])) in common:
            shared = hit
            limits = [(p, cyr, term.limit((p, cyr), max_edits)) for p, cyr in term.patterns]
            others = {script: [entry for entry in entries if any(cyr == script and (_word_distance(p, entry[0]) <= limit if hit[0] else p in entry[0]) for p, cyr, limit in limits)
                               and (term.label, _written(entry[1])) not in common] for script, entries in cache.items()}
            hit = _best_hit(term, lines, max_edits, others, page_text, every)
            if hit is not None and (hit[3] == CROSSING or (term.label, _written(hit[1])) in common):
                hit = None
            if not shared[0] and (hit is None or hit[0] or hit[3] > max(ENDING, shared[3])):
                hit = shared
                result.repeated.add(term.label)
        other_name = False
        if hit is not None:
            hit, other_name = _without_other_names(term, hit, lines, max_edits, cache, page_text, every)
        if (hit is None or other_name or hit[3] == CROSSING or hit[0] and not any(_all_words_fit(term, pattern, hit[1], hit[2], None) for pattern in term.patterns)) and max_edits != 0 and (cut := _across_line_end(term, lines, page_text, cache)) is not None:
            hit, other_name = (0, *cut, WHOLE), False
            result.across.add(term.label)
        if other_name:
            result.other_name.add(term.label)
        if hit is None and term.passed:
            result.passed[term.label] = min(term.passed, key=lambda line: line[0])
        # The whole page as one string rules out nearly all pages at little cost.
        if (hit is None or hit[0] or hit[3] > ENDING) and max_edits != 0 and not other_name and any(
                len(p) >= 6 and (page_text[cyr] is None or p in page_text[cyr])
                for p, cyr in term.patterns):
            if (wrap := next(_unmarked_hits(term, lines), None)) is not None:
                if hit is None:
                    hit = (0, *wrap, WHOLE)
                    result.unmarked.add(term.label)
                else:
                    result.split[term.label] = wrap
        if shared is not None:
            result.common[term.label] = _written(shared[1])
            if hit is None:
                hit = shared
                result.repeated.add(term.label)
        if hit is not None:
            dist, raw, location, fit = hit
            if fit == CROSSING:
                result.crossing.add(term.label)
            if fit == APART:
                result.apart.add(term.label)
            if fit == INSIDE:
                result.inside.add(term.label)
            if fit == GAPPED:
                result.gapped.add(term.label)
            if isinstance(raw, Expanded):
                result.expanded.add(term.label)
            result.terms[term.label] = (dist, _written(raw))
            result.locations[term.label] = location
    if len(result.terms) > 1:
        result.line_span, exact = _line_span(page_terms, result, every)
        if len(exact) > 1:
            _show_together(page_terms, result, exact)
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


def _is_unread(lines: list[list[str]]) -> bool:
    """Tell whether a page holds only notes such as [illegible]."""
    return not any(map(str.isalnum, (ch for variants in lines for raw in variants for ch in GAP_LABEL.sub("", raw))))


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
                        _supported(p, notes) and p.resolve() not in searched and not _is_crop_note(p) for p in item.rglob("*")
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


def _file_name(path: str) -> str:
    """Return the last part of a path from any system."""
    return re.split(r"[/\\]", path)[-1]


def _volume(folders: tuple[str, ...]) -> tuple[str, ...]:
    """Return the folder of a volume. Its scans and page texts can stand in folders of their own."""
    while folders and folders[-1].casefold() in TEXT_FOLDERS + IMAGE_FOLDERS:
        folders = folders[:-1]
    return folders


class NearestSpellings:
    """Words one edit outside the limit of a term that no page matches. Each distinct word is measured once. A word on many pages is no misread name."""

    def __init__(self, values: list[str], terms: list[Term], max_edits: int | None) -> None:
        long = {(stem(normalize_for_script(v, cyr), cyr), cyr) for value in values for v in value.split("|") if len(v.split()) == 1 and sum(map(str.isalpha, v)) > 5 for cyr in [is_cyrillic_term(v)]}
        # With half of the letters changed, any word is near, and a short name has too many neighbors.
        self.patterns = {term.label: [(*key, limit) for key in term.patterns if key in long and len(key[0]) > 4
                                      and 2 * (limit := term.limit(key, max_edits)) + 2 < len(key[0])] for term in terms}
        self.letters = {label: "".join(c for c in CAPITALS if any(normalize_for_script(c, cyr)[:1] == pattern[0] for pattern, cyr, _ in patterns))
                        for label, patterns in self.patterns.items()}
        self.measured: dict[tuple[str, str], tuple[int, int] | None] = {}
        self.short: set[tuple[str, str]] = set()  # Words that the report names as possible short forms.
        self.pages: dict[str, dict[str, list[tuple[int, Path]]]] = {}
        self.count = 0

    def page(self, label: str, words: set[str], path: Path) -> None:
        self.count += 1
        letters = self.letters[label]
        for word in {word.rstrip(".°") for word in words if len(word) > 4 and word[0] in letters}:
            if (label, word) not in self.measured:
                self.measured[label, word] = next(((limit + 1, limit) for pattern, cyr, limit in self.patterns[label]
                                                   if abs(len(word) - len(pattern)) <= limit + 4
                                                   and _word_distance(pattern, _word_fold(word, cyr, 0)) == limit + 1), None)
            if self.measured[label, word]:
                self.pages.setdefault(label, {}).setdefault(word, []).append((self.count, path))

    def found(self, label: str) -> list[tuple[str, Path, int, int]]:
        """Return the first three places of near words, without the words that are common in the pages."""
        places = sorted((*place, word) for word, pages in self.pages.get(label, {}).items() if len(pages) < COMMON_PAGES and (label, word) not in self.short for place in pages)
        return [(word, path, *self.measured[label, word]) for _, path, word in places[:3]]

    def told(self, label: str) -> str:
        """Name the words and their pages, each word once."""
        places: dict[tuple[str, int, int], list[str]] = {}
        for word, path, edits, limit in self.found(label):
            places.setdefault((word, edits, limit), []).append(str(path))
        return "; ".join(f"{word!r} on {', '.join(paths)}, {edits} edit{'s' if edits > 1 else ''}, limit {limit}" for (word, edits, limit), paths in places.items())


def scans_without_text(images: list[Path], pages: list[Path], image_names: dict[Path, str]) -> list[str]:
    """Name the scans that have no page file, in folders where other scans have one of the same name.

    A page belongs to the scan that its XML names. If that scan is not there, the name of the page file decides.
    """
    texts: dict[Path, set[str]] = {}
    links: dict[Path, list[tuple[str, str]]] = {}
    full = lru_cache(maxsize=None)(Path.resolve)  # One folder can have two spellings, such as '.' and its name.
    for page in pages:
        stems = texts.setdefault(full(page.parent), set())
        if page in image_names:
            links.setdefault(full(page.parent), []).append((page.stem.casefold(), _file_name(image_names[page]).casefold()))
        else:
            stems.add(page.stem.casefold())
    beside: dict[Path, list[Path]] = {}
    for folder in texts:
        if folder.name.casefold() in TEXT_FOLDERS:
            beside.setdefault(folder.parent, []).append(folder)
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
        here = {image.name.casefold() for image in found}
        stems.update(name.rpartition(".")[0] if name in here else stem for place in places for stem, name in links.get(place, ()))
        # A text can carry more than the name of its scan, as f_0002.jpg.txt or f_0002_ocr.txt.
        own = {image.stem.casefold() for image in found}
        for text in stems - own:  # The longest name counts: f_0001_2_ocr.txt belongs to f_0001_2.jpg.
            stems.update([text[:cut.start()] for cut in re.finditer(r"[\W_]", text) if text[:cut.start()] in own][-1:])
        without = [image for image in found if image.stem.casefold() not in stems]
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


def page_formats(files: list[Path]) -> dict[Path, list[Path]]:
    """Group the files of one name in one folder, or in its folders 'page', 'alto' and 'txt'. The PAGE file comes first."""
    stems = Counter(path.stem for path in files)
    if len(stems) == len(files):
        return {}
    groups: dict[tuple[Path, str], list[Path]] = {}
    for path in files:
        if stems[path.stem] > 1:
            folder = path.parent
            groups.setdefault((folder.parent if folder.name.casefold() in TEXT_FOLDERS else folder, path.stem), []).append(path)
    kinds = (".xml", ".json", ".txt", ".md")
    return {path: group for found in groups.values() if len(found) > 1
            for group in [sorted(found, key=lambda p: (p.parent.name.casefold() != "page", kinds.index(p.suffix.lower())))] for path in group}


Breaks = tuple[frozenset[int], frozenset[int]]


def _page_letters(lines: list[list[str]]) -> tuple[bytes, frozenset[str], Breaks]:
    """Return a digest of the letters and digits of a page, those of its other readings, and the places of its word and line ends."""
    def letters(text: str) -> str:
        return re.sub(r"[\W_]+", "", unicodedata.normalize("NFC", text).casefold())

    others = {letters(raw) for variants in lines for raw in variants[1:] if letters(raw) != letters(variants[0])}
    at, words, ends = 0, set(), set()
    for variants in lines:
        for part in re.split(r"[\W_]+", unicodedata.normalize("NFC", variants[0]).casefold()):
            at += len(part)
            words.add(at)
        ends.add(at)
    return hashlib.sha1(letters("".join(variants[0] for variants in lines)).encode("utf-8", "replace")).digest(), frozenset(others), (frozenset(words), frozenset(ends))


def _same_words(one: Breaks, other: Breaks) -> bool:
    """Tell whether two readings with the same letters split them into the same words. Formats can end a line at another place."""
    return not (one[0] ^ other[0]) - one[1] - other[1] - {0}


def _one_page(files: list[Path], json_fields: list[str], encoding: str) -> list[Path]:
    """Return the file with every reading if all of them hold the same page in several formats."""
    group = page_formats(files).get(files[0], [])
    try:
        texts = [_page_letters(read_lines(path, json_fields, text_encoding=encoding)) for path in group] if len(group) == len(files) else []
    except (ET.ParseError, ValueError, LookupError, OSError):
        return files
    return next(([path] for path, (page, held, words) in zip(group, texts)
                 if all(text == page and others <= held and _same_words(words, split) for text, others, split in texts)), files)


def read_known(path: Path) -> list[tuple[str, str]]:
    """Read pages and names that a person has verified on the image."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        # Excel writes semicolons where the comma is the decimal sign.
        for mark, sign in ((";", "semicolon"), ("\t", "tab"), (",", "comma")):
            header = {name.strip().casefold() for name in next(csv.reader(handle, delimiter=mark), [])}
            handle.seek(0)
            if {"file", "term"} <= header:
                break
        reader = csv.DictReader(handle, delimiter=mark, skipinitialspace=mark != "\t")
        fields = list(reader.fieldnames or [])
        for name in ("file", "term"):
            if fields.count(name) != 1:
                fields = [name if field.strip().casefold() == name else field for field in fields]
        if fields.count("file") != 1 or fields.count("term") != 1:
            raise ValueError("the CSV needs one 'file' column and one 'term' column")
        reader.fieldnames = fields
        rows = []
        for row in reader:
            if any(row.get(None, ())):
                raise ValueError(f"line {reader.line_num}: more fields than the header. Quote a name that contains a {sign}")
            if not any(value.strip() for value in row.values() if isinstance(value, str)):
                continue  # Excel leaves such rows after cleared cells.
            name, term = (row["file"] or "").strip(), (row["term"] or "").strip()
            if not name or not term:
                raise ValueError(f"line {reader.line_num}: fill in both file and term")
            rows.append((name, term))
    if not rows:
        raise ValueError("the CSV has no rows")
    return rows


def _closest_line(term: Term, lines: list[list[str]], max_edits: int | None) -> dict:
    """Name the line that comes nearest to a missed name. It is a hint for the reader, and no match."""
    best = None
    for pattern in _for_page([term], lines)[0].patterns:
        if pattern in term.respelled:
            continue
        limit = term.limit(pattern, max_edits)
        for normalized, raw, _ in _located_lines(lines, pattern[1]):
            distance = substring_distance(pattern[0], normalized)
            if distance < len(pattern[0]) and (best is None or (distance - limit, distance) < best[0]):
                best = ((distance - limit, distance), raw, limit)
    return {"closest_line": _written(best[1]), "closest_edits": best[0][1], "edit_limit": best[2]} if best else {}


class KnownPages:
    """Page files by the names that a table can give them: the file name, a path that ends with it, or the scan of the same name."""

    def __init__(self, files: list[Path]) -> None:
        self.names: dict[str, list[Path]] = {}
        self.stems: dict[str, list[Path]] = {}
        self.below: dict[str, dict[tuple[bool, tuple[str, ...]], dict[Path, list[tuple[str, ...]]]]] = {}
        self.volume = lru_cache(maxsize=None)(lambda folder: _volume(folder.resolve().parts))
        self.volume_of = lru_cache(maxsize=None)(lambda page: self.volume(page.parent))
        for path in files:  # macOS can store ą as two characters.
            self.names.setdefault(unicodedata.normalize("NFC", path.name), []).append(path)
            self.stems.setdefault(unicodedata.normalize("NFC", path.stem), []).append(path)

    def find(self, name: str) -> tuple[list[Path], str]:
        """Return the pages for a name. If it names a scan, return the name of the scan without its suffix too."""
        name = unicodedata.normalize("NFC", name)
        if found := self.names.get(name) or self.stems.get(name):
            return found, ""
        *steps, last = re.split(r"[/\\]", name)
        if last in ("", ".", ".."):
            return [], ""
        if ".." in steps and os.path.isabs("/".join(steps)):
            steps = [unicodedata.normalize("NFC", part.strip("/\\")) for part in Path(os.path.realpath("/".join(steps))).parts]
        steps = [part for part in steps if part not in ("", ".")]
        up = next((at for at, part in enumerate(steps) if part != ".."), len(steps))  # The table can stand in another folder.
        steps, folders, kept, left = steps[up:], [], 0, 0
        for at, part in enumerate(steps, 1):
            if part != "..":
                folders.append(part)
            elif folders:
                folders.pop()
                kept, left = len(folders), at
            else:
                return [], ""  # The path leaves a folder without its name.
        way = [steps[:left], folders[:kept]]
        scan = last.rpartition(".")[0] if Path(last).suffix.lower() in IMAGE_SUFFIXES else ""
        found = self.names.get(last) or self.stems.get(last) or self.stems.get(scan, [])
        if not folders and not left:
            return found, scan
        if last not in self.below:
            self.below[last] = self._by_folder(found, bool(scan))
        keys = [(False, tuple(folders))]
        if scan:
            keys += [(False, tuple(folders[:-1]))] if folders and folders[-1].casefold() in IMAGE_FOLDERS else []
            keys.append((True, _volume(tuple(folders))))
        pages: list[Path] = []
        held: set[tuple[str, ...]] = set()
        for key in keys:  # In each volume, a page in the folder of the scan comes first.
            new = [page for page, bases in self.below[last].get(key, {}).items() if self.volume_of(page) not in held
                   and (not left or any(self._same_folder(*(Path(*base, *part) for part in way)) for base in bases))]
            pages += new
            held.update(map(self.volume_of, new))
        return pages, scan

    @staticmethod
    def _same_folder(one: Path, other: Path) -> bool:
        """Test a path with '..' on the disk: the page a/b/p.txt also ends with b/p.txt, but a/../b/p.txt is another page."""
        return os.path.isdir(one) and os.path.realpath(one) == os.path.realpath(other)

    @staticmethod
    def _by_folder(found: list[Path], beside: bool) -> dict[tuple[bool, tuple[str, ...]], dict[Path, list[tuple[str, ...]]]]:
        """Index pages by each ending of the path of their folder (False) and of their volume (True), with the start of that path.

        A scan can stand beside the folder of page texts.
        """
        ends: dict[tuple[bool, tuple[str, ...]], dict[Path, list[tuple[str, ...]]]] = {}
        for path in found:
            for place in {path.absolute(), path.resolve()}:
                own = tuple(unicodedata.normalize("NFC", part.strip("/\\")) for part in place.parent.parts)
                folders = [(False, own)]
                if beside:
                    folders += [(False, own[:-1])] if own[-1].casefold() in TEXT_FOLDERS else []
                    folders.append((True, _volume(own)))
                for whole, folder in folders:
                    for at in range(len(folder) + 1):
                        ends.setdefault((whole, folder[at:]), {}).setdefault(path, []).append(place.parts[:at])
        return ends


def check_known(
    rows: list[tuple[str, str]], files: list[Path], max_edits: int | None, json_fields: list[str], encoding: str, scans: Iterable[Path] = ()
) -> dict:
    """Test how many verified names the same search settings recover. `scans` are the images near the pages."""
    found: list[dict] = []
    missed: list[dict] = []
    unchecked: list[dict] = []
    utf8_files: list[str] = []
    repeated: list[dict] = []
    other_script: list[dict] = []
    seen: dict[tuple, str] = {}
    pages = KnownPages(files)
    near = {(pages.volume(image.parent), unicodedata.normalize("NFC", image.name).casefold()) for image in scans}

    @lru_cache(maxsize=None)
    def linked(page: Path) -> str:
        """Return the name of the scan that the XML of a page names, if that scan is in the same volume."""
        links: dict[Path, str] = {}
        try:
            if page.suffix.lower() == ".xml":
                read_lines(page, json_fields, text_encoding=encoding, image_names=links)
        except (ET.ParseError, ValueError, LookupError, OSError):
            return ""  # The test of the page reports the fault.
        link = unicodedata.normalize("NFC", _file_name(links.get(page, "")))
        return link if (pages.volume_of(page), link.casefold()) in near else ""

    tested: set[tuple[str, str]] = set()
    for name, value in rows:
        entry = {"file": name, "term": value}
        if (name, value) in tested:
            repeated.append({**entry, "same_as": value})
            continue
        tested.add((name, value))
        try:
            matches, scan = pages.find(name)
            if scan and near and len(set(map(pages.volume_of, matches))) == 1:
                other = [page for page in matches if linked(page) and linked(page).rpartition(".")[0].casefold() != scan.casefold()]
                matches = [page for page in matches if page not in other]
                if other and not any(map(linked, matches)):
                    raise ValueError(f"{other[0].name} holds the text of {linked(other[0])}. To test that page, write its own name in the table")
            if len(matches) > 1:
                matches = _one_page(matches, json_fields, encoding)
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
            missed.append({**entry, **_closest_line(terms[0], lines, max_edits),
                           **({"another_name": True} if result.passed else {}),
                           **({"other_word_order": True} if WrittenOtherwise([value], terms).has_other_order(terms[0].label, result.folded, result.joined) else {})})
            if script := _missing_script(lines, terms):
                other_script.append({**entry, "page_script": script})
        else:
            found.append({**entry, "edits": hit[0], "matched_text": hit[1],
                          **({"loose": True} if result.is_loose(terms[0].label) else {}),
                          **({"joined_without_hyphen": True} if result.unmarked else {}),
                          **({"from_expansion": True} if result.expanded else {}),
                          **({"crosses_words": True} if result.crossing else {}),
                          **({"written_apart": True} if result.apart else {}),
                          **({"inside_longer_word": True} if result.inside else {}),
                          **({"gap_in_reading": True} if result.gapped else {}),
                          **({"read_across_line_end": True} if result.across else {}),
                          **({"another_first_name": True} if result.other_name else {})})
    loose = sum("loose" in entry for entry in found)
    return {"known_total": len(found) + len(missed) + len(unchecked), "found_count": len(found),
            "exact_count": len(found) - loose, "loose_count": loose, "missed_count": len(missed),
            "unchecked_count": len(unchecked), "found": found, "missed": missed, "unchecked": unchecked, "repeated": repeated,
            "missed_in_other_script": other_script, "read_as_utf8": list(dict.fromkeys(utf8_files))}


def known_notes(rows: list[tuple[str, str]], report: dict) -> list[str]:
    """Explain faults in the terms of a known-names table, with the files of each term."""
    files: dict[str, dict[str, None]] = {}
    for name, term in rows:
        for variant in term.split("|"):
            files.setdefault(variant.strip(), {})[name] = None
    places = {variant: f" (file{'s' if len(names) > 1 else ''} {_first(list(names))})" for variant, names in files.items()}
    terms = dict.fromkeys(term for _, term in rows)
    notes = term_notes(list(terms), places, {entry["term"] for entry in report["missed"] if "other_word_order" in entry})
    if other := report["missed_in_other_script"]:
        named = [f"{entry['term']!r} (file {entry['file']}, mainly {entry['page_script']} letters)" for entry in other]
        notes.append(f"These terms have no spelling in the script of their page: {_first(named)}. Add that spelling to the term after '|'.")
    return notes


def _utf8_note(names: list[str], encoding: str) -> str:
    return (f"Text files read as UTF-8 instead of {encoding} ({len(names)}): {', '.join(names[:20])}"
            f"{' ...' if len(names) > 20 else ''}. Check that their text looks right.")


def _unsearched_note(folders: list[str]) -> str:
    return (f"Subfolders not searched ({len(folders)}): {', '.join(folders[:20])}"
            f"{' ...' if len(folders) > 20 else ''}. Add --recursive to search them.")


FAR_LINES = 10  # Terms further apart than this can stand in two entries. One long act can fill more lines too.
COMMON_PAGES = 10  # A hit on the same line of so many pages is a signature or printed text.


UNMARKED_NOTE = "joined without a hyphen, check the image"
EXPANSION_NOTE = "match from an expansion, line shown as written"
CROSSING_NOTE = "crosses words, check the image"
APART_NOTE = "written apart"
INSIDE_NOTE = "inside a longer word"
GAP_NOTE = "gap in the reading, check the image"
ACROSS_NOTE = "read across a line end, check the image"
OTHER_NAME_NOTE = "another first name"

MARKS_AND_WORDS = re.compile(f"({WORD_GAP.pattern})")
# A second word of a name, as Петровна. Петровъ and Hansen can also be a surname, so they count only right before one.
MIDDLE_NAME = re.compile(r"[^\W\d_]{2,30}(?:ич|[оеії]вн|ичн|[oe]v[iy]ch|[oei]vn|[oe]wicz|ówn|dotter|datter)[^\W\d_]{0,3}", re.I)
SHORT_PATRONYMIC = re.compile(r"[^\W\d_]{2,30}(?:[ое]в|ин|sen|son)[^\W\d_]{0,3}", re.I)
# The audit knows few given names. A label with the surname first, as "Мельник Иван" or "Nagy István", needs more of them.
MORE_GIVEN_NAMES = """
иван петр павел николай михаил алексей василий григорий степан федор семен яков андрей дмитрий илья никита максим александр анна мария марья евдокия екатерина елена ольга
татьяна наталья ирина прасковья пелагея акулина марфа дарья ксения агафья анастасия софья іван петро павло микола михайло василь григорій семен яків андрій олександр марія
ганна катерина олена оксана параскевія
istván jános józsef ferenc mihály györgy sándor lajos károly andrás pál péter gábor imre antal márton mátyás lászló erzsébet katalin julianna ilona zsuzsanna borbála teréz
rozália ágnes éva sára zsófia eszter judit
joannes josephus petrus paulus franciscus jacobus martinus catharina marianna rozalia franciszka józefa antonina wiktoria szymon mikołaj mateusz marcin walenty wincenty stefan
tekla apolonia marta františek václav jiří jaroslav božena anežka hans hermann gottfried christian christina dorothea gertrud martin jens niels peder søren lars ole anders
kirsten karen maren mette
"""
# More second names, so that "Jan Władysław Zimmer" has one surname. Some of them are first of all surnames.
SECOND_NAMES = frozenset("""adalbert adolf albert alfons alfred alojzy anton arnold august berthold bolesław bruno carlos eduard edmund edward emil erich erik ernst felix ferdinand
florian gustav hugo ignacy ignatz jean julius konrad konstanty leon leopold louis ludwig ludwik luis max oskar otto rafael roman rudolf siegfried stanislaus tadeusz theodor torsten
viktor władysław wolfgang zygmunt amalie aniela bertha bronisława emilie emma ewelina frieda hedwig henriette ida janina kunegunda louise luise pilar rosa rosalie salomea stefania
sophie wanda владимир константин борис лев сергей леонид владислав""".split())
# Portuguese and Spanish first names that count as a second first name before a surname only. Domingos and Bento are also surnames.
IBERIAN_NAMES = """adelaide adelina agostinho agostinha agustín alfredo álvaro amália amélia ángela angélica antónia antónio armando arminda augusta augusto aurora bárbara beatriz benedita benedito
benito benta bento bernarda bernardina bernardino bernardo caetana caetano cândida cândido carlota carolina catalina catarina cecília clara constantino cristina cristóvão custódia
custódio delfina delfim diogo domingas domingo domingos eduarda emília emílio ernesto esperança estevão eugénia eugénio eulália faustino felicidade felipe felisberto felisberta félix
fernanda filipa filipe filomena firmino florinda francelina francisca genoveva gertrudes gonçalo gregório guilherme guilhermina helena henrique henriqueta hermínia inácia inácio
inês isabel isidoro jacinta jacinto jaime jerónima jerónimo joana joaquim joaquin joaquina jorge josefa josefina júlia juliana julião júlio justina laura leonor leopoldina
lourenço lúcia luciana luciano ludovina luísa luiza luzia manoel manuela marcelino margarida marcos mariano mateus matilde miguelina narciso nicolau olinda patrício perpétua
petronila policarpo quitéria rafaela raimundo ramón ramona raquel ricardo rita rodrigo rogério rufina sebastiana sebastião serafim serafina simão susana teodora teodoro teotónio
tereza theresa thereza tomás tomásia umbelina vicencia vicente vicência victoria victorino vitória vitorino xavier zeferino""".split()
# Devotional names stand in the name of a woman, as in "Maria das Dores". "João da Graça" has a surname there.
DEVOTIONAL_NAMES = """conceição concepción dores rosário rosario carmo piedade piedad glória gloria graça gracia luz encarnação encarnación assunção asunción ascensão ascensión anunciação
purificação purificación natividade natividad nascimento nazaré nazareth ajuda guadalupe soledad soledade remédios remedios angustias consuelo consolação socorro amparo trinidad trindade
livramento patrocínio saúde prazeres neves nieves mercês céu anjos ángeles""".split()
# These words join two surnames of one person.
ALIAS_WORDS = frozenset(("vel", "alias", "recte", "aka", "или", "або"))
# Labels of a form before one part of a name, as in "Apelido: Sequeira Nome: Bento".
GIVEN_LABELS = frozenset(("nome", "nome próprio", "primeiro nome", "given name", "given names", "first name", "first names", "forename", "forenames", "christian name", "nombre", "nombres",
                          "imię", "imiona", "vorname", "vornamen", "voornaam", "voornamen", "prénom", "prénoms", "förnamn", "fornavn", "имя", "ім'я"))
SURNAME_LABELS = frozenset(("apelido", "apelidos", "sobrenome", "surname", "last name", "family name", "apellido", "apellidos", "nazwisko", "nachname", "familienname", "zuname",
                            "achternaam", "familienaam", "nom", "nom de famille", "cognome", "efternamn", "etternavn", "efternavn", "фамилия", "прізвище"))
SHORT_TITLES = frozenset("fr pe st sw sv sn br ir da no nr".split())  # As in "Fr. Hart". Dr and others stand in TITLE_WORDS.
RAISED_LETTERS = str.maketrans({"ª": ".a", "º": ".o", "°": ".o"})
# Titles with raised last letters in Portuguese and Spanish books, as in "Sr.a" for Senhora, "P.e" for Padre and "D.na" for Dona.
RAISED_TITLES = frozenset("sra snra snr sor sora srta snrta da dna pe rdo revdo rda revda exmo exma illmo illma".split())
SHORT_FORM = -1  # Ranks a surname beside a first name such as "Ant.o" before the other surnames alone.
SHORT_FORM_NOTE = "possible short form of the first name"
WITHHELD = "[name withheld]"
# The words of MAIDEN_WORDS and MAIDEN_PAIRS as pages write them, for a fast look at a page.
MAIDEN_MARKS = frozenset(form for word in ("née né nee geb geborene geborne born урожд урожденная урождённая урожденна рожд уроджена roz rozená rozena født född z з в").split()
                         for text in (word, word.capitalize(), word.upper()) for form in (text, text + "."))
APOSTROPHES = str.maketrans("’ʼ‘`´", "'" * 5)  # The register names have a straight one.
PEOPLE_NOTE = ("Each hit is a lead to read on the scan image, never an identification: another person can have the same name. "
               "Zero matches never proves absence.")


@lru_cache(maxsize=1)
def _given_names() -> frozenset[str]:
    from evidence_audit import GIVEN_NAMES, _fold
    return frozenset(GIVEN_NAMES).union(map(_fold, MORE_GIVEN_NAMES.split()))


@lru_cache(maxsize=1)
def _second_names() -> tuple[frozenset[str], frozenset[str]]:
    return frozenset(map(fold_latin, IBERIAN_NAMES)), frozenset(map(fold_latin, DEVOTIONAL_NAMES))


def _is_second_name(word: str, given: str) -> bool:
    """Tell whether a folded word between a first name and a surname is a Portuguese or Spanish second first name."""
    names, devotional = _second_names()
    return word in names or word in devotional and given.endswith("a")


# One rule for the forms of a first name. Anna and Ana are one name in two spellings. Francisco and Francisca are two people.
# More forms of one first name, in addition to SAME_NAMES of evidence_audit.py. The first word of a group can name a group there. A name that stands in two groups joins them.
SAME_FIRST_NAMES = """joaquim joaquin joachim jachym ioachim achim|andrew anders andres andras ondrej andrej andrea andris|john johan jens jon joan janos jovan ian jannes|joanna joana johanna juana jane jana joan jeanne giovanna janina johanne hanne ioanna jean|thomas tomasz tomas tomaz tome tomaso tommaso tomass thome фома хома томаш|anthony antoni antonius antonio anton antoine antal antonin antonina antonie tony антон антонии антоніи антонина
martin marcin martinus martinho marton martino мартин мартын|mark marek marcus markus marco marcos marc марк|luke lukasz lucas lukas luca лука|bartholomew bartlomiej bartholomaeus bartholomaus bartolomeu bartolome bartosz bartolomeo варфоломеи
sebastian sebastiao sebastianus sebastiano sebastien себастьян|valentine walenty valentin valentinus valentim valentino валентин|vincent wincenty vicente vincentius vincenz vinzenz vincenzo викентии|casimir kazimierz kasimir casimirus casimiro казимир
dominic dominik domingos domingo dominicus domenico dominique доминик|benedict benedykt bento benito benedito benedictus benedikt benedetto|bernard bernardo bernhard bernardus bernardino|edward eduard eduardo edvard edouard эдуард
emanuel manuel manoel emmanuel manuela immanuel|ferdinand fernando ferdynand fernand hernando ferdinandus fernan|rodrigo ruy rui roderick roderich|gonzalo goncalo gonzales|teresa theresa tereza therese terezia teresia terez тереза
rosalia rozalia rosalie розалия|rosa roza rose ruza|julia julie julius juliusz julio giulia gyula юлия юлия юлия|juliana julianna juliane julian juliao julianus julienne gillian ульяна юлиан|magdalena madalena magdalene madeleine magda магдалина
lucy lucja lucia luzia lucie lucian люция|cecilia cecylia cecile cacilia|apollonia apolonia apolinario аполлония|christine krystyna christina cristina kristina kirsten kristine kristyna христина кристина|christian krystian cristiano kristian christianus cristian
victoria wiktoria viktoria vitoria victor wiktor viktor vitor виктор виктория|mary marianna mariana marianne maryanna marjanna miriam maren mariya marija марианна маріанна марья|ann marianna mariana ana annie anni anka annette
dorothy dorota dorothea dorotea doroteia dorothee dorte дорофея|gertrude gertrud gertrudes gertruda gertrudis|ursula urszula orsola|veronica weronika veronika вероника
francis francisco francois frantisek ferenc francisca francesca franziska franciszka frances francoise franz franca|henry henrique enrique hendrik hynek heinz henri enrico henrikas henrik|frederick frederico federico frederik fridericus fridrich frederic friederike
godfrey gottfried godofredo gotfryd|hermann herman germano hermano герман|gustav gustavo gustaw gustaf|august augustus augusto auguste|augustine augustyn agostinho agustin augustin augustinus agostino августин|leopold leopoldo|leon leo leao lew leone лев
ladislaus wladyslaw laszlo ladislav ladislao vladislav владислав|wenceslaus waclaw vaclav wenzel venceslau wenceslao вацлав|stanislaw estanislau estanislao stanislav станислав|sigismund zygmunt sigmund siegmund segismundo zikmund
conrad konrad conrado|rafael raphael rafal raffaele|jerome hieronymus hieronim jeronimo geronimo girolamo|clement klemens clemente clemens kliment климент клим|leonard leonardo leonhard леонард|roman romao romano romanus
sylvester sylwester silvestre silvester сильвестр|severin seweryn severino severinus soren|xavier ksawery javier|hugo hugh ugo|alphonse alfons afonso alfonso alphonsus affonso|james diogo tiago santiago jacobo jacome jakob iacob thiago jamie
louis luis luiz lajos lodovico luisa luise louise luiza ludwika loys луиза|charles carlos karel karoly karoline karolina carolina caroline|charlotte carlota szarlotta karlotta carlotta|joseph josephus jozsef josepha josephine jozefina josefina jozefa joze giuseppa jusepe
stephen estevao estevan stephanus estevo istvan stepan|lawrence lourenco lorenzo laurent lars laurits lorentz|nicholas nicolau nicolas niels nicola miklos nils nicolaj niklas nicolo|matthew mateus mateo matteo mathias matias matyas matej mathew matyas матфеи
peter peder petter pero pere petras piet|paul paulo pal pavel paula paulina pauline|george gyorgy georgi jordi yurij|philip filip philipp filipe felipe philippus filippo philippe филипп пилип|hedwig edwiges eduvigis hedvig|bridget brygida birgitta brigida brigitte birgit brigita
barbara borbala barbora|agnes ines agnese anezka agnete ynes ignez|catherine catarina catalina caterina katerina katarina catharina katalin karen trine cathrine kathrin katrin catherina
elizabeth izabela izabella elisa elise elsbeth lisbeth ilse alzbeta elisabete else isabela ysabel izabel isabelle elisabet eliza|margaret margarida margarita margaretha margherita marguerite margareta grete merete mette margit margarethe маргарита
helen helene ellen|susan suzana susana zsuzsanna zuzana susanne suzanne сусанна|sophia sofia zsofia|clara klara claire clare|emily emilia emilie emil emilio emile|constance konstancja constanza constanca konstanze constanze
constantine konstanty constantino konstantin constantin константин костянтин|regina regine reine|salomea salome|monica monika|natalia natalie natalja|martha marta marthe|adam adao adamo adamus|abraham abram avraham авраам абрам|david dawid davide давид
samuel samuele самуил|benjamin beniamin вениамин|adalbert alberto albertus albrecht|robert roberto rupert ruprecht robertus|roger rogerio|richard ricardo riccardo|alexander alexandre alejandro sandor alessandro aleksandr alexandra aleksandra|alexius aleixo alejo alexei
ignatius inacio ignacio ignaz ignac|eugene eugenio eugeniusz eugen eugenia|theodore teodoro theodorus|gottlieb teofilo teofilus theophilus|simon simao simeon simone szymon|gabriel gabor gabriele|gregory gregorio gregor gergely grigory|christopher cristovao cristobal christophorus krystof cristoforo
blaise blas bras biagio balazs|basil basilio|giles gil egidio|hippolyte hipolit hipolito hippolyt|denis dinis dionisio|maurice mauricio moric|edmund edmundo edmond|arnold arnaldo|rudolf rodolfo rudolph|adolf adolfo|oscar oskar|felix feliks|maximilian max maksymilian maximiliano
genevieve genowefa genoveva|thaddeus tadeusz tadeu tadeo thaddaus|stephanie stefania estefania|angela aniela angelica anjela|angel angelo angelus|olaf ole olav|emerich imre emeryk americo|grace gracia graca|beatrice beatriz beatrix beata|jaroslaw jaroslav ярослав
otto|olga ольга|wanda ванда|halina|danuta|boleslaw|boguslaw|miroslaw miroslav|bronislaw|czeslaw|zdzislaw|carmen|pilar|dolores dores|mercedes merces|gaspar kaspar kasper caspar jasper kacper|balthasar baltazar baltasar|melchior melchor
пелагея пелагия палажка|акулина акилина|анастасия анастасія настасья anastasia anastazja|антон антоніи|владимир володимир wladimir wlodzimierz|кузьма|захарии захар|трофим трохим|тарас|прокофии прокоп|емельян омелян|артемии артем|кондрат кіндрат|сергеи сергіи|борис|agatha агафья"""
OLD_SPELLINGS = (("ph", "f"), ("th", "t"), ("ign", "in"), ("agd", "ad"))
SPELLING_LETTERS = str.maketrans("yzwk", "isvc")
# After such a surname a first name can stand in a case form: Petra Kowalskiego, Marka Nowaka.
SLAVIC_SURNAME = re.compile(r".{2,}(?:[scz]k[aeiouy]\w{0,3}|cz\w{0,4}|[oe][wv](?:a|i|y|u|e|em|ie|iem|ej|oi|oj|ym|ych|ykh|ymi|na|ny)?|ic|ich\w{0,4}|[aeiuy]k(?:a|u|owi|iem|em)?|ko)")
ROMANCE_ENDING = re.compile(r".*(?:[aeo]|[aeo][sz])")
# Men's names that take an -a for a woman. Isabel and Susan are women's names already.
MEN_WITHOUT_ENDING = frozenset("anton bernard daniel eduard emanuel emil fernand gabriel joaquin josef juan julian luis manuel martin micael michael miguel paul rafael samuel serafin valentin victor".split())


@lru_cache(maxsize=65536)
def _spelling(name: str) -> str:
    """Return the key that the old and the modern spellings of a folded name share, as Anna and Ana, Luiz and Luís, Roza and Rosa."""
    for old, new in OLD_SPELLINGS:
        name = name.replace(old, new)
    return re.sub(r"(\w)\1", r"\1", name.translate(SPELLING_LETTERS))


@lru_cache(maxsize=1)
def _name_keys() -> frozenset[str]:
    from evidence_audit import _fold
    return frozenset(map(_spelling, chain(_given_names(), map(_fold, SECOND_NAMES), _second_names()[0])))


def _is_first_name(name: str) -> bool:
    """Tell whether a folded word is a known first name, in any old spelling."""
    return name in _second_names()[0] or _spelling(name) in _name_keys()


@lru_cache(maxsize=1)
def _first_name_groups() -> tuple[dict[str, frozenset[int]], dict[int, frozenset[str]]]:
    """Return the groups of each spelling and case form of a known first name, and the names of each group."""
    from evidence_audit import SAME_NAMES, _case_forms
    groups: dict[int, set[str]] = {}
    for name, n in SAME_NAMES.items():
        groups.setdefault(n, set()).add(name)
    for line in re.split(r"[|\n]", SAME_FIRST_NAMES):
        names = line.split()
        groups.setdefault(SAME_NAMES.get(names[0], -len(groups) - 1), set()).update(names)
    held: dict[str, int] = {}  # Joana is a form of Joanna and of John, so no one of the three is another name than the others.
    for n in list(groups):
        for other in {held[name] for name in groups[n] if name in held}:
            groups[n] |= groups.pop(other)
        held.update(dict.fromkeys(groups[n], n))
    forms: dict[str, set[int]] = {}
    named = {n: frozenset(normalize_for_script(name, is_cyrillic_term(name)) for name in names) for n, names in groups.items()}
    for n, names in named.items():
        for name in names:
            latin = [name[:-2] + end for end in ("i", "o", "um", "a")] if name.endswith("us") else [name[:-2] + "is"] if name.endswith("es") else [name[:-1] + "a"] if name.endswith("o") else [name + "e"]
            for form in (name, *_case_forms(name), *latin):
                forms.setdefault(_spelling(form), set()).add(n)
    return {form: frozenset(found) for form, found in forms.items()}, named


@lru_cache(maxsize=65536)
def _another_first_name(name: str, word: str, cyrillic: bool) -> bool:
    """Tell whether a folded word of a page is a known form of another first name. Joachim is the same name as Joaquim. An unknown name is no other one."""
    forms, named = _first_name_groups()
    own, other = forms.get(_spelling(name)), forms.get(_spelling(word))
    return bool(own and other) and not own & other and not any(_same_name(form, word, cyrillic, False) for n in own for form in named[n])


def _sexed(name: str) -> tuple[str, str]:
    """Split a folded first name into its base and "m", "f" or "". "n" stands for a man's name without an ending, such as Luís."""
    text = _spelling(name)
    if not text.isascii() or len(text) < 3 or name in _second_names()[1]:
        return text, ""
    if text == "jose":
        return "josef", "n"
    if text.endswith("im"):
        return text[:-1] + "n", "m"
    if text.endswith(("os", "us")):
        return text[:-2], "m"
    if text.endswith("as"):  # Domingas. Lucas stays, because it has no Lucos beside it.
        return text[:-2] + "os", "f"
    return (text[:-1], "f" if text[-1] == "a" else "m") if text[-1] in "oa" else (text, "n" if text in MEN_WITHOUT_ENDING else "")


@lru_cache(maxsize=65536)
def _name_pair(wanted: str, word: str) -> str:
    """Return "m" or "n" if two folded first names are those of a man and a woman, as Francisco and Francisca or Luís and Luísa, or ""."""
    (base, sex), (second, kind) = _sexed(wanted), _sexed(word)
    man = wanted
    if sex == "f":
        base, sex, second, kind, man = second, kind, base, sex, word
    if sex not in ("m", "n") or kind != "f" or second not in (base, base + "i" * (sex == "n")) and second != _spelling(man):
        return ""
    # A short word that is no first name, as Anno for Anna, can be a misread letter.
    return sex if len(word) > 5 or _is_first_name(word) else ""


@lru_cache(maxsize=65536)
def _other_sex(wanted: str, word: str, beside: str, surname: str = "") -> bool:
    """Tell whether a word of a page is the first name of the other sex. `beside` is the surname on the page, and `surname` the one searched for.

    In a Slavic text, Petra and Daniela can be case forms of Petr and Daniel. A surname in its first form, as in "Daniela Lopes", rules that out.
    """
    fold = fold_latin(word)
    if not (kind := _name_pair(fold_latin(wanted), fold)):
        return False
    beside = fold_latin(beside)
    if SLAVIC_SURNAME.fullmatch(beside):
        return False
    if surname:
        shown, first = _spelling(beside), _spelling(fold_latin(surname))
        if shown != first and shown.startswith(first.rstrip("aeiouy") or first):
            return False
    # A clerk can leave a surname as it is: "syna Daniela Schmidt", "syna Jana Sobota".
    if kind == "m" or not ROMANCE_ENDING.fullmatch(beside):
        return kind == "m"
    from evidence_audit import WOMEN_NAMES
    return not (beside[-1] == "a" and (not surname or fold in WOMEN_NAMES))


@lru_cache(maxsize=1024)
def _first_name(spelling: str) -> tuple[str, str] | None:
    """Return the first name in a term that has a partner of the other sex, with the surname beside it or ""."""
    names = list(filter(None, map(fold_latin, re.split(r"[\W\d_]+", spelling))))
    at = next((at for at, name in enumerate(names) if _sexed(name)[1] and _is_first_name(name)), None)
    return None if at is None else (names[at], "" if len(names) == 1 else names[-1] if at < len(names) - 1 else names[0])


@lru_cache(maxsize=65536)  # Pages repeat their words.
def _may_pair(name: str, word: str) -> bool:
    """Tell at little cost whether two words begin alike and differ, as the names of a man and a woman do."""
    first, second = _spelling(fold_latin(name)), _spelling(fold_latin(word))
    size = min(len(first), len(second)) - 2
    return first != second and abs(len(first) - len(second)) < 3 and size > 0 and first[:max(3, size)] == second[:max(3, size)]


@lru_cache(maxsize=65536)  # Pages repeat their words.
def _partner(name: str, word: str) -> bool:
    """Tell whether a word of a page is the name of the other sex beside a folded first name."""
    return bool(_name_pair(name, _word_fold(word, False, 0)))


@lru_cache(maxsize=1024)
def _wanted_names(spelled: tuple[str, ...]) -> tuple[list[tuple[str, str]], set[str]]:
    """Return the first names of a term that have a partner of the other sex, each with its surname, and the keys of all words of the term."""
    return ([found for spelling in spelled if (found := _first_name(spelling)) and (found[1] or _sexed(found[0])[1] == "f")],
            {_spelling(fold_latin(word)) for spelling in spelled for word in spelling.split()})


def _paired_words(term: Term, words: set[str]) -> set[str]:
    """Return the names of the other sex among some words, without a look at the words beside them. Pages repeat their words, so look at each one once."""
    words = words - term.plain
    if not words:
        return words
    names = [name for spelling in term.spelled for name in spelling.split()]
    found = set()
    for word in words:
        if word not in term.paired:
            alike = [part for part in CAPITAL_WORD.findall(word) or SMALL_WORD.findall(word) if any(_may_pair(name, part) for name in names)]
            # The names come from another script, so ask for them only if a word needs them.
            others = {part for part in alike if any(_partner(name, part) for name, _ in _wanted_names(tuple(term.spelled))[0])} if alike else ()
            if not others:
                term.plain.add(word)
                continue
            term.paired[word] = others
        found |= term.paired[word]
    if len(term.plain) > 200000:
        term.plain.clear()
    return found


def _other_names(term: Term, raw: str, location: tuple[int, ...], page: Collection[str] | None = None) -> list[str]:
    """Return the words of a line that are the first name of the term in the form of the other sex. A spelling that the user gave is none.

    Without a surname in the term, Fernanda can be a case form of Fernand or Fernando, so only the name of a woman counts.
    `page` can hold the result of _paired_words() for the whole page.
    """
    others = _paired_words(term, set(raw.split())) if page is None else [other for other in page if other in raw]
    if not others:  # Most lines. A full look costs more.
        return []
    # The answer depends on the name and the four words behind it, and books repeat them. A note or a gap needs the whole line.
    if len(others) == 1 and len(location) == 1 and raw.count(other := next(iter(others))) == 1 and not _may_have_note(raw):
        near = " ".join(raw[raw.rfind(" ", 0, raw.find(other)) + 1:].split(None, 5)[:5])
        if near not in term.beside:
            if len(term.beside) > 100000:
                term.beside.clear()
            # A dash between two words is no word, so look at the whole line then.
            term.beside[near] = _named_otherwise(term, near, location, others) if all(any(map(str.isalnum, word)) for word in near.split()) else None
        if (known := term.beside[near]) is not None:
            return known
    return _named_otherwise(term, raw, location, others)


def _named_otherwise(term: Term, raw: str, location: tuple[int, ...], others: Collection[str]) -> list[str]:
    """Compare the words that hold one of `others` with the term. The surname beside a name can tell its sex."""
    wanted, given = _wanted_names(tuple(term.spelled))
    words = [word for word in _word_parts(raw, location) if word]
    found = []
    for at in sorted({at for other in others for at, word in enumerate(words) if other in word}):
        word = words[at]
        if _spelling(_word_fold(word, False, 0)) not in given:
            beside = next((other for other in words[at + 1:at + 5] if other.casefold() not in PARTS_OF_SURNAMES), "")
            if any(_other_sex(name, word, beside if _opens_with_capital(beside) or word.islower() else "", surname) for name, surname in wanted):
                found.append(word)
    return found


def _full_stop(word: str) -> bool:
    """Tell whether a full stop stands behind a whole word. "J." and "Fr." are short forms."""
    return not word[-1].isalnum() and re.search(r"[.!?…]\W{0,4}$", word) is not None and sum(map(str.isalpha, word)) > 2


def _plain(mark: str) -> bool:
    """Tell whether only a space stands between two words."""
    return mark == " " or "\n" not in mark and not mark.strip()


@lru_cache(maxsize=65536)
def _short_form(word: str) -> tuple[str, ...]:
    """Return the letters between the full stops of a shortened first name, as in "B.", "Fco." and "Ant.o", or nothing. "Dr." is a title."""
    from evidence_audit import NAME_SUFFIXES, TITLE_WORDS, _fold
    text = word.strip("()[]\"'„“”«»").translate(RAISED_LETTERS)
    if "." not in text or len(text) > 30:
        return ()
    parts = tuple(filter(None, text.split(".")))
    if not parts or not all(map(str.isalpha, parts)) or not parts[0][0].isupper() or len(parts) == 1 and not text.endswith("."):
        return ()
    folded = tuple(map(_fold, parts))
    if len(parts) == 1 and folded[0] in TITLE_WORDS | NAME_SUFFIXES or len(parts) > 1 and "".join(folded) in RAISED_TITLES:
        return ()
    return ("",) + folded if len(parts) > 1 and all(len(part) == 1 and part.isupper() for part in parts) else folded


def _may_shorten(words: list[str]) -> bool:
    """Tell without a look at each word whether a page can hold a short form."""
    text = " ".join(words)
    return any(mark in text for mark in ".ªº°")


@lru_cache(maxsize=65536)
def _shortens(parts: tuple[str, ...], name: str) -> bool:
    """Tell whether the letters of a short form fit a first name: its start, or some of its letters with the first and the last one. "Fr." is a title."""
    from evidence_audit import _fold
    name, letters = _fold(name), "".join(parts)
    if not letters or not name.startswith(letters[0]) or len(letters) >= len(name):
        return False
    if not parts[0] or len(letters) == 1:  # Initials, with an empty first part, may hold a second name.
        return True
    rest = iter(name)
    return len(parts) == 1 and letters not in SHORT_TITLES and name.startswith(letters) or name[-1] == letters[-1] and all(letter in rest for letter in letters)


@lru_cache(maxsize=65536)
def _can_shorten(word: str, name: str) -> bool:
    """Tell whether the letters of a word stand in this order in a first name and begin it, without a look at titles."""
    from evidence_audit import _fold
    letters, name = [letter for letter in _fold(word.translate(RAISED_LETTERS)) if letter.isalpha()], _fold(name)
    rest = iter(name)
    return bool(letters) and name.startswith(letters[0]) and all(letter in rest for letter in letters)


def _name_words(variant: str) -> list[str]:
    """Return the words of a search term that are long enough to search for."""
    return [word for word in variant.split() if len(_stemmed(word)) >= 3]


# Directly before such a word, a short form belongs to an office or a unit, as in "Kath. Pfarramt" and "Woj. Kieleckie".
OFFICE_WORD = re.compile(r"(?:pfarr|parafi|parochi|pleban|церковн|приход|губерн|уезд|волост|повіт|gmin|powiat)\w*|\w*amt|kirchen?|kirche?nbuch|gemeinde|bez|bezirk|kreis|dekanat|\w+[sc]kie|ecclesi\w*|church|parish|"
                         r"district|county|freguesia|freguezia|igreja|concelho|церк(?:о?в\w*)?|ст", re.I)
# Beside such a word, a short form is a month or a year, as in "mense Jul." and "Anno Dom.".
DATE_WORD = re.compile(r"mens(?:e|is)|m[eê][sz]|monats?|miesiąc\w*|месяц\w*|місяц\w*|anno|ann[oi]|mil", re.I)


def _shortens_word(word: str, name: str, before: str, behind: str, dated: bool) -> bool:
    """Tell whether a word of a line can be a short form of a name in a search term, as "Ant.o" for Antonio. `before` and `behind` are the words beside it.
    `dated` tells that a day, a month or a year stands beside it, also across a particle, as in "5 de Jul.".

    A full stop can also end a sentence, so a form without raised letters needs more signs.
    """
    from evidence_audit import _fold, month_number
    parts = _short_form(word)
    if not parts:
        return False
    letters, fold = "".join(parts), _fold(name)
    if len(letters) < 2 or not parts[0] or not _shortens(parts, name):
        return False
    given = fold in _given_names() or fold in SECOND_NAMES
    if not given and (len(parts[0]) < 3 or not fold.startswith(letters[:3])):
        return False
    if OFFICE_WORD.fullmatch(behind.strip("()[].\"'„“”«»")) or dated and month_number(parts[0]) or DATE_WORD.fullmatch(before):
        return False
    if len(parts) > 1:  # "Conc.o" is no form of Conceição.
        return not (len(fold) > 4 and fold.endswith("ao") and not letters.endswith("ao"))
    if not given and len(letters) < 4:  # "Lis." for Lisowski can be the surname Lis at the end of a sentence.
        return False
    if before[-1:].isdigit() or behind[:1].isdigit() or letters in _given_names() or letters in SECOND_NAMES:  # "5 Dec." is a date.
        return False
    vowels = sum(letter in "aeiouyаеиоуыэюяіїє" for letter in letters)
    if letters[-1] in "aeiouyаеиоуыэюяіїє" and vowels > 1 or not fold.startswith(letters) and vowels > 1:  # "Jana." ends a sentence, and "Fco." does not.
        return False
    # "Anna Kowal. Jan" ends a sentence, but "Cerq. e Maria" and "syn Barth. Schulz" do not.
    return given or behind[:1].islower() or bool(behind) and not _opens_with_capital(before or "a")


class WrittenOtherwise:
    """Find names of the search terms that a page writes in a short form, or with another name between their words."""

    def __init__(self, values: list[str], terms: list[Term], max_edits: int | None = None) -> None:
        self.max_edits = max_edits
        self.first: dict[str, NameWords] = {}
        self.names = {term.label: names for term, value in zip(terms, values) if (names := [words for v in value.split("|") if (words := _name_words(v))])}
        self.parts = {label: [[parse_terms([word])[0] for word in words] for words in names if len(words) > 1] for label, names in self.names.items()}
        self.stems = {label: [[(word, _stemmed(word), is_cyrillic_term(word)) for word in words] for words in names] for label, names in self.names.items()}
        first = {unicodedata.normalize("NFD", word)[0].casefold() for names in self.names.values() for words in names for word in words}
        letters = "".join(c for c in CAPITALS if unicodedata.normalize("NFD", c)[0].casefold() in first)
        self.may_shorten = re.compile(rf"[{letters}](?<![^\W\d_].)[^\W\d_]{{0,25}}[.ªº°]") if letters else None
        self.starts: dict[str, list[str]] = {}
        # Only words with the first letter of a term. With the letter in front, the search for it is several times faster. Cerq.ra is one word.
        self.words = re.compile(rf"[{letters}](?<![^\W\d_].)[^\W\d_]*(?:[.:][^\W\d_]+)*[.°]?") if letters else None

    def page_words(self, text: str) -> tuple[set[str], set[str]]:
        """Return the words of a page that begin as a term does, and the starts of those that can be short forms."""
        words = set(self.words.findall(text)) if self.words else set()
        marked = set()
        for word in words:
            if "." in word or word[-1] in "ªº°":
                if word not in self.starts:  # Pages repeat their words.
                    self.starts[word] = self.may_shorten.findall(word)
                marked.update(self.starts[word])
        return words, marked

    def _first_name(self, name: str, word: str) -> bool:
        """Tell whether a whole word is the first name in its usual tolerance, as Manoel for Manuel. Mariana is another name than Maria."""
        if name not in self.first:
            self.first[name] = NameWords(self.max_edits, "short")
            self.first[name].add(name)
        fold, other = fold_latin(name), fold_latin(word)
        return not _short_form(word) and bool(self.first[name].fits(word)) and not _another_first_name(fold, other, is_cyrillic_term(name)) and not _name_pair(fold, other)

    def short_form(self, label: str, lines: list[list[str]], marked: set[str], joined: dict[bool, str | None]) -> tuple[str, str, int] | None:
        """Return the first possible short form of a term with its line and the number of that line. `marked` holds the starts of the short forms on the page, and `joined` its folded text."""
        names, starts = [], set()
        for words in self.stems.get(label, ()) if marked else ():
            fitting = [{start for start in marked if _can_shorten(start, word)} for word, _, _ in words]
            # Each word of a full name must stand on the page, short or whole. Beside a short surname, the first name can have another spelling.
            if any(fitting) and all(fits or (text := joined.get(cyr)) is None or stemmed in text or n == 0 and any(fitting[1:]) for n, (fits, (_, stemmed, cyr)) in enumerate(zip(fitting, words))):
                names.append(words)
                starts.update(*fitting)
        if not names:
            return None
        from evidence_audit import SURNAME_JOINS
        particles = SURNAME_JOINS - {"i", "e", "y"}  # These three also stand for "and".
        for number, variants in enumerate(lines, 1):
            for raw in variants:
                if not any(start in raw for start in starts):
                    continue
                written = ["", *(word for word in WORD_GAP.split(raw) if word), ""]
                kept = [0, *(at for at, word in enumerate(written) if word and word.casefold() not in particles), 0]
                marks = [any(start in written[at] for start in starts) for at in kept]

                def fits(k: int, word: str) -> bool:
                    at = kept[k]
                    left, right = written[kept[k - 1]], written[kept[k + 1]]
                    dated = DAY_NUMBER.fullmatch(left) or left[-4:].isdigit() or right[:1].isdigit() or DATE_WORD.fullmatch(left) or DATE_WORD.fullmatch(right)
                    return marks[k] and _shortens_word(written[at], word, written[at - 1], written[at + 1], bool(dated))

                for words in names:
                    for first in range(1, len(kept) - len(words)):
                        if any(marks[first:first + len(words)]):
                            short = [fits(first + n, word) for n, (word, _, _) in enumerate(words)]
                            group = [written[at] for at in kept[first:first + len(words)]]
                            if any(short) and all(fit or _stemmed(token) == stemmed or n == 0 and len(words) > 1 and self._first_name(word, token)
                                                  for n, (fit, token, (word, stemmed, _)) in enumerate(zip(short, group, words))):
                                return " ".join(token.strip("()[],;:\"'„“”«»") for token in group), _written(raw).strip(), number
        return None

    def has_name_between(self, label: str, folded: dict[bool, list[tuple[str, str, tuple[int, ...]]]], joined: dict[bool, str | None]) -> tuple[bool, str]:
        """Tell whether a line holds all words of a full name in their order, with at least one more name between them. Also return a line that holds them side by side."""
        names = [name for name in self.parts.get(label, ()) if all(any((text := joined.get(cyr)) is None or pattern in text for pattern, cyr in term.patterns) for term in name)]
        if not names:
            return False, ""
        beside = ""
        from evidence_audit import SURNAME_JOINS
        particles = SURNAME_JOINS - {"i", "e", "y"}

        def fits(term: Term, word: str) -> bool:
            return any(pattern[0] in _word_fold(word, pattern[1], 0) and _word_fit(term, pattern, word, (1,)) <= ENDING for pattern in term.patterns)

        for name in names:
            spelled = {script: [[pattern for pattern, cyr in term.patterns if cyr == script] for term in name] for script in folded}
            for raw in (raw for script, entries in folded.items() for last in spelled[script][-1] for normalized, raw, location in entries
                        if last in normalized and len(location) == 1 and all(any(pattern in normalized for pattern in patterns) for patterns in spelled[script])):
                pieces = MARKS_AND_WORDS.split(raw)
                words, marks = pieces[::2], ["", *pieces[1::2]]
                for start in (at for at, word in enumerate(words) if word and fits(name[0], word)):
                    found, between, other, before = 1, 0, False, start
                    for at in range(start + 1, len(words)):
                        if not words[at] or not _plain(marks[at]) or _full_stop(words[at - 1]):
                            break
                        if fits(name[found], words[at]):
                            found, between, other, before = found + 1, 0, other or at > before + 1, at
                            if found == len(name):
                                if other:
                                    return True, ""
                                beside = beside or raw
                                break
                        elif words[at].casefold() not in particles and (between := between + 1) > 3 or not (
                                _opens_with_capital(words[at]) or words[at].casefold() in particles):
                            break
        return False, beside

    def has_other_order(self, label: str, folded: dict[bool, list[tuple[str, str, tuple[int, ...]]]], joined: dict[bool, str | None]) -> bool:
        """Tell whether a line holds all words of a full name side by side in another order, as in "Nowak, Jan, rolnik"."""
        names = [name for name in self.parts.get(label, ()) if all(any((text := joined.get(cyr)) is None or pattern in text for pattern, cyr in term.patterns) for term in name)]
        if not names:
            return False
        from evidence_audit import SURNAME_JOINS
        particles = SURNAME_JOINS - {"i", "e", "y"}
        for name in names:
            for script, entries in folded.items():
                spelled = [[pattern for pattern, cyr in term.patterns if cyr == script] for term in name]
                for raw in (raw for last in spelled[-1] for normalized, raw, _ in entries
                            if last in normalized and all(any(pattern in normalized for pattern in patterns) for patterns in spelled)):
                    pieces = MARKS_AND_WORDS.split(raw)
                    words, marks = [], []
                    gap = ""
                    for word, mark in zip(pieces[::2], ["", *pieces[1::2]]):
                        gap += mark
                        if word and word.casefold() not in particles:
                            words.append(word)
                            marks.append(gap)
                            gap = ""
                    fits = [[n for n, term in enumerate(name) if any(pattern[0] in _word_fold(word, pattern[1], 0) and _word_fit(term, pattern, word, (1,)) <= ENDING for pattern in term.patterns)]
                            if _opens_with_capital(word) else [] for word in words]
                    size = len(name)
                    for at in range(len(words) - size + 1):
                        run = [found[0] if found else -1 for found in fits[at:at + size]]
                        if sorted(run) != list(range(size)) or run == sorted(run) or any(mark.strip() not in ("", ",") for mark in marks[at + 1:at + size]) or any(map(_full_stop, words[at:at + size - 1])):
                            continue
                        end = at + size
                        # In "Piotr Nowak, Jan Lis" the words belong to two people.
                        if end < len(words) and not marks[end].strip() and not _full_stop(words[end - 1]) and _opens_with_capital(words[end]) and not _known_name(words[end], _given_names()) \
                                or at and not marks[at].strip() and not _full_stop(words[at - 1]) and _opens_with_capital(words[at - 1]):
                            continue
                        first = min(range(size), key=run.__getitem__)
                        if not _other_sex(name[0].label, words[at + first], words[at + run.index(size - 1)]):
                            return True
        return False


class Match(dict):
    """A page of the report. `spot` tells which word of it is the first name, for lines that fit several people."""

    spot: tuple = ()


@dataclass
class Person:
    """A person of the register with the first given names and the surnames of all name forms, as {folded: written}."""

    key: str
    given: dict[str, str] = field(default_factory=dict)
    surnames: dict[str, str] = field(default_factory=dict)
    forms: list[frozenset[str]] = field(default_factory=list)  # All words of each name form.
    written: list[str] = field(default_factory=list)  # The name forms as the register writes them.
    longest: int = 0  # The words of the longest form, with words such as "de".
    second: dict[str, str] = field(default_factory=dict)  # Second first names that a page can use as a surname, as Conceição.
    behind: set[str] = field(default_factory=set)  # First names behind a word that can be a title, as José in "Padre José Alves".
    private: bool = False  # Is or may be living, and searched only because a term names this person.
    unread: list[str] = field(default_factory=list)  # The names of a living person that are no full name, as "J. Smith" and "Rose née Barnes".

    def orders(self) -> list[tuple[str, ...]]:
        """Return the folded words of each name form in their order."""
        return [*map(_folded_words, self.written)]

    @property
    def name(self) -> str:
        return next(filter(None, map(_label, self.written[:1])), "") or self.short_name

    @property
    def short_name(self) -> str:
        return " ".join([*self.given.values()][:1] + [*self.surnames.values()][:1])


def _same_letters(words: Iterable[str]) -> tuple[str, ...]:
    """Return words with their accents but in small letters. Weiß stays apart from Weiss."""
    return tuple(filter(None, (unicodedata.normalize("NFC", word).translate(APOSTROPHES).lower().strip(".,;:()[]") for word in words)))


@lru_cache(maxsize=None)
def _folded_words(name: str) -> tuple[str, ...]:
    """Return the words of a name from the register without accents and capitals, in their order."""
    from evidence_audit import _fold
    return tuple(map(_fold, _register_words(name)))


def _label(name: str) -> str:
    """Return a name as the register writes it, without what stands behind it, as in "Ana Lima (mother of Rui Lima)". It can name a living person."""
    import evidence_audit as audit
    kept: list[str] = []
    words = [word for word in _register_words(name) if word.strip("\"'„“”«»")]
    for at, word in enumerate(words):
        names = sum(map(_opens_with_capital, kept))
        low = word.casefold()
        if not (word.replace("-", "").replace("'", "").replace("’", "").isalpha() or word in (",", ".")):
            break
        if names > 1 and (word.islower() and low not in audit.SURNAME_JOINS | ALIAS_WORDS and audit._fold(word) not in audit.MAIDEN_WORDS.union(*audit.MAIDEN_PAIRS)
                          or low in ("e", "y", "i") and _known_name("".join(words[at + 1:at + 2]), _given_names())):
            break
        kept.append(word)
    text = re.sub(r" (?=[,.])", "", " ".join(kept)).rstrip(",")
    return text if sum(map(_opens_with_capital, kept)) > 1 else ""


def _middle_surname(folded: list[str], shown: dict[str, str], forms: list[tuple[str, ...]], surname: list[str], doubtful: bool) -> list[str]:
    """Return García for "María García López". A second given name, a patronymic or a word such as "syn" is no surname.

    With `doubtful`, Joaquina in "Maria Joaquina López" counts as one too.
    """
    import evidence_audit as audit
    known = {part for word in surname for part in (word, *word.split("-"))} | audit.SURNAME_JOINS
    rest = [word for form in forms[1:] for word in form[1:] if word not in known]
    if not rest or not all(_opens_with_capital(shown.get(word, "")) for word in rest):
        return []
    word = rest[-1]
    second = (len(word) < 3 or word in _given_names() or word in set(map(audit._fold, SECOND_NAMES)) or MIDDLE_NAME.fullmatch(shown[word])
              or SHORT_PATRONYMIC.fullmatch(shown[word]) or word in folded and folded[folded.index(word) + 1] == "."
              or not doubtful and _is_second_name(word, forms[0][0]))
    return [] if second else [word]


def _register_words(name: str) -> list[str]:
    """Return the words and marks of a name from the register, without the text behind it."""
    import evidence_audit as audit
    written = audit._name_words(audit.shown_text(name), fold=False, whole=True)
    # Leave out what follows a full name, as in "Jan Mill, miller", "Jan Mill, Jr." and "Mill, Jan, miller".
    for at in [at for at, word in enumerate(written) if word == ","][::-1]:
        following = [audit._fold(word) for word in written[at + 1:at + 3]]
        if not following or _opens_with_capital(written[0]) and not (following[0] in audit.MAIDEN_WORDS or tuple(following) in audit.MAIDEN_PAIRS) and (
                not _opens_with_capital(written[at + 1]) or following[0] in audit.NAME_SUFFIXES
                or at > 1 and "," not in written[:at] and audit._fold(written[0]) in _given_names()):
            del written[at:]
    return written


def _name_parts(name: str, doubtful: bool = False) -> tuple[dict[str, str], dict[str, str], frozenset[str]]:
    """Split a name from the register into its first given name and its surnames, each as {folded: written}, and all its words.

    With `doubtful`, a second first name such as Conceição counts as a surname. A search for names to hide needs it.
    """
    import evidence_audit as audit
    if not audit.full_name(name):
        return {}, {}, frozenset()
    written = _register_words(name)
    folded = [audit._fold(word) for word in written]
    shown = {part: text for word, whole in zip(folded, written) for part, text in zip([word, *word.split("-")], [whole, *whole.split("-")])}
    forms, maiden = audit._short_names(folded)
    if not forms:
        return {}, {}, frozenset()
    # In "Мельник Анна Петровна" the surname stands first, and the last form says so.
    given, *surname = forms[-1] if len(forms) > 1 and audit.PATRONYMIC_RE.fullmatch(forms[0][-1]) else forms[0]
    if "," not in folded and not doubtful:
        surname = [word for word in surname[:-1] if not _is_second_name(word, given)] + surname[-1:]
    if len(surname) == 1 and "," not in folded and given not in _given_names() and (
            surname[0] in _given_names() or len(given) > 2 and shown[given].isupper() and not shown[surname[0]].isupper()):
        given, surname = surname[0], [given]
    elif "," not in folded and not (len(forms) > 1 and audit.PATRONYMIC_RE.fullmatch(forms[0][-1])):
        surname += _middle_surname(folded, shown, forms, surname, doubtful)
    if not doubtful:  # In "João Bento e Silva" Bento is a surname.
        surname += [word for word in _joined_surnames(name) if word not in surname and _is_second_name(word, given)]
    surname += [folded[at + step] for at in range(1, len(folded) - 1) if folded[at] in ALIAS_WORDS for step in (-1, 1)]
    first = [given, given.split("-")[0]]
    if given not in _given_names() and not _is_first_name(given) and "," not in folded:
        # "Padre José Alves" and "Sgt. John Roe" are José Alves and John Roe too.
        first += [word for word in [word for word in folded[folded.index(given) + 1:-1] if word != "."][:1] if _is_first_name(word) and word not in surname]
    return {part: shown[part] for part in dict.fromkeys(first)}, {
        part: shown[part] for word in (*surname, *maiden[1:]) for part in dict.fromkeys([word, *word.split("-")])
        if len(part) > 1 and part not in audit.SURNAME_JOINS and re.sub("[-']", "", part).isalpha()}, frozenset(
            word for word in folded if len(word) > 1 and re.sub("[-']", "", word).isalpha() and word not in {
                *audit.TITLE_WORDS, *audit.NAME_SUFFIXES, *audit.MAIDEN_WORDS, *audit.SURNAME_JOINS, *ALIAS_WORDS, *(pair[1] for pair in audit.MAIDEN_PAIRS)})


def _maiden_parts(name: str) -> tuple[dict[str, str], dict[str, str], frozenset[str]]:
    """Split a name that has only a maiden name, as "Zofia z domu Lis", in the way of _name_parts(). Only for names to hide."""
    words = _register_words(name)
    inner = _maiden_words(words)
    return _name_parts(" ".join(word for at, word in enumerate(words) if at not in inner and word not in (".", ",")), True) if inner else ({}, {}, frozenset())


def _maiden_words(words: list[str]) -> set[int]:
    """Return the places of words such as "z domu", "geb." and "née"."""
    from evidence_audit import MAIDEN_PAIRS, MAIDEN_WORDS, _fold
    folds = [_fold(word.strip(".()[],")) for word in words]
    pairs = [at for at, pair in enumerate(zip(folds, folds[1:])) if pair in MAIDEN_PAIRS]
    return {at for at, fold in enumerate(folds) if fold in MAIDEN_WORDS} | {*pairs, *(at + 1 for at in pairs)}


def _joined_surnames(name: str) -> dict[str, str]:
    """Return the words on both sides of "e", "y" or "i" in a name of the register, as {folded: written}. In "Ana Costa e Silva Prata" all are surnames."""
    import evidence_audit as audit
    if not re.search(r"\s[eyi&]\s", name, re.I):
        return {}
    written, maiden = [], audit.MAIDEN_WORDS.union(*audit.MAIDEN_PAIRS)
    for word in _register_words(name):
        if word.islower() and word not in audit.SURNAME_JOINS and audit._fold(word) not in maiden and sum(map(_opens_with_capital, written)) > 1:
            break  # In "Ana Sousa wife of Rui Costa e Silva" another person follows.
        if word.casefold() not in audit.SURNAME_JOINS - {"e", "y", "i"}:
            written.append(word)
    return {audit._fold(word): word for at in range(1, len(written) - 1) if written[at] in ("e", "y", "i", "&") or written[at] in ("E", "Y", "I") and (name.isupper() or at > 1)
            for word in (written[at - 1], written[at + 1]) if len(word) > 1 and _opens_with_capital(word) and audit._fold(word) not in _given_names()}


def _names_person(wanted: frozenset[str], form: frozenset[str]) -> int:
    """Tell whether a name from --term is a whole name form (2), a shorter form of it (1) or another name (0).

    Anna is a shorter form of Anna Maria, but not of Anna-Maria, and Nowak is not one of Nowak-Lis.
    """
    said, held = ({part for word in words for part in word.split("-")} for words in (wanted, form))
    if said == held:
        return 2
    return int(said < held and all(said.issuperset(parts) or said.isdisjoint(parts) for parts in (word.split("-") for word in form)))


class LeftOut(dict):
    """The people who were not searched. `undated` holds the lines of the register without a year, and `parents` the undated people who were searched because of a child."""

    undated: list[int] = []
    parents: list[str] = []


def _register_mark(path: Path, required: set[str]) -> str:
    """Return the sign between the columns. Excel writes semicolons where the comma is the decimal sign."""
    mark = ","
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            header = handle.readline(100000).rstrip("\r\n")
        mark = next((sign for sign in ";\t" if required <= set(next(csv.reader([header], delimiter=sign), []))), ",")
    except (UnicodeDecodeError, csv.Error):
        pass  # read_csv() names the fault.
    return mark


def _register_rows(path: Path, required: set[str]) -> tuple[list[dict[str, str]], list[str]]:
    """Read a register with commas, semicolons or tabs between the columns. The search only reads the file."""
    from evidence_audit import read_csv
    return read_csv(path, required, _register_mark(path, required))


def read_kin(register: Path) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Return the relationships and the events that stand beside a person register. A missing or faulty file gives none."""
    found = []
    for name, columns in (("relationship-register.csv", {"person_a_id", "relationship_type", "person_b_id", "status"}),
                          ("event-register.csv", {"person_ids", "event_type", "date_as_written", "date_sorted", "status"})):
        path = register.with_name(name)
        try:
            rows, errors = _register_rows(path, columns) if path.is_file() else ([], [])
        except (OSError, ValueError, csv.Error):
            rows, errors = [], []
        found.append([] if errors else [row for row in rows if not _disproven(row["status"])])
    return found[0], found[1]


def _disproven(status: str) -> bool:
    from evidence_audit import REJECTED_RE
    return bool(re.match(r"\W*(?:disproven|contradicted)", status, re.I) or REJECTED_RE.match(status.strip()))


def _is_parent_row(row: dict[str, str]) -> bool:
    from evidence_audit import label_key
    return label_key(row["relationship_type"]) == "parent-of"


def _years(*texts: str | None) -> list[int]:
    return [int(year) for text in texts for year in re.findall(r"(?<!\d)\d{4}(?!\d)", text or "")]


def _historic_birth(date: str, written: str = "") -> int:
    """Return the year of a birth over 110 years ago, or 0 if the date or the words of the record leave any doubt."""
    from evidence_audit import OPEN_ESTIMATE_RE, possibly_living
    if possibly_living({"living_status": "unknown", "birth_estimate": date}):
        return 0
    year = max(_years(date), default=0)
    doubt = written.strip() and (set(_years(written)) != {year} or OPEN_ESTIMATE_RE.search(written) or re.search(r"[()\[\]\"]|\d{5}|\b(?:aft|int)\b", written, re.I))
    return 0 if doubt else year


def _event_date(row: dict[str, str]) -> tuple[str, str]:
    """Return the sorted date of an event with the words of the record, or those words alone as the date."""
    return (row["date_sorted"], row["date_as_written"]) if row["date_sorted"].strip() else (row["date_as_written"].strip(), "")


def _historic_parents(people: dict[str, dict[str, str]], kin: list[dict[str, str]], events: list[dict[str, str]]) -> set[str]:
    """Return the undated people with an established child who was born over 110 years ago. `people` holds the rows that stay in the tree.

    Any doubt leaves a person out: a mark of a living person in the near family, a doubtful birth of a child, or a later event.
    """
    from evidence_audit import CORROBORATED_STATUSES, SINGLE_CHAIN_STATUSES, event_kind, group_key, label_key

    def established(row: dict[str, str]) -> bool:
        return label_key(row["status"]) in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES

    undated = {key for key, row in people.items() if group_key(row["living_status"]) in ("", "unknown") and not (row.get("birth_estimate") or "").strip() and not (row.get("death_estimate") or "").strip()}
    children: dict[str, set[str]] = {}
    sure: dict[str, set[str]] = {}
    beside: dict[str, set[str]] = {}
    for row in kin:
        one, other = (" ".join(row[name].split()) for name in ("person_a_id", "person_b_id"))
        beside.setdefault(one, set()).add(other)
        beside.setdefault(other, set()).add(one)
        if _is_parent_row(row):
            children.setdefault(one, set()).add(other)
            if established(row) and group_key(row.get("biological_legal_household") or "") in ("", "biological"):
                sure.setdefault(one, set()).add(other)
    dated: dict[str, list[dict[str, str]]] = {}
    for row in events if undated & sure.keys() else ():
        for key in re.split("[,;]", row["person_ids"]):
            dated.setdefault(" ".join(key.split()), []).append(row)

    def born_by(key: str) -> list[dict[str, str]]:
        """Return the events of a birth or a baptism of a person."""
        return [row for row in dated.get(key, ()) if event_kind(row["event_type"])[0] in ("birth", "baptism", "christening")]

    def births(key: str) -> list[tuple[str, str]]:
        """Return the date of each birth and baptism of a person, with the words of the record."""
        return [(text, "") for text in [people[key].get("birth_estimate") or ""] if text.strip()] + [_event_date(row) for row in born_by(key)]

    def latest(key: str) -> int:
        """Return the last year that the register gives for a person."""
        return max(_years(people[key].get("birth_estimate"), people[key].get("death_estimate"), *(row[name] for row in dated.get(key, ()) for name in ("date_sorted", "date_as_written"))), default=0)

    def historic(parent: str) -> bool:
        near = beside[parent]
        if not near <= people.keys() or any(group_key(people[key]["living_status"]).startswith("living") for key in near):
            return False
        born = {key: years for key in children[parent] if (years := [_historic_birth(*birth) for birth in births(key)])}
        if not any(born_by(key) and all(map(established, born_by(key))) for key in born.keys() & sure[parent]):
            return False
        if any(any(date) and not _historic_birth(*date) for date in map(_event_date, dated.get(parent, ()))):
            return False
        first = min(map(min, born.values()))  # 0 for a doubtful birth.
        # A later event, or a grandchild born late, shows that the year of birth is wrong, such as 1889 for 1989, or belongs to somebody else.
        return first > 0 and latest(parent) <= first + 80 and all(latest(key) <= min(born.get(key, [first])) + 95 for key in near) and all(
            max(_years(*chain(*births(grandchild))), default=0) <= min(years) + 80 for key, years in born.items() for grandchild in children.get(key, ()) if grandchild in people)

    return {key for key in undated & sure.keys() if historic(key)}


def read_people(path: Path, named: list[str]) -> tuple[list[Person], int, LeftOut, list[Person], list[dict[str, str]]]:
    """Read the people to search for. Leave out those who left the tree, and the living unless `named` holds their full name.

    The fourth value holds the living whom nobody named. Print none of their names. The last one holds the relationships beside the register.
    """
    from evidence_audit import MERGED_RE, REJECTED_RE, group_key, possibly_living, written_names
    if not path.is_file():
        raise ValueError(f"{path}: no such file")
    rows, errors = _register_rows(path, {"person_id", "preferred_label", "living_status", "candidate_status"})
    if errors:
        raise ValueError(f"{errors[0].rstrip('.')}. Correct the register and search again.")
    if not rows:
        raise ValueError(f"{path.name}: the register holds no people")
    people: dict[str, Person] = {}
    status: dict[str, str] = {}
    living = set()
    numbers: dict[str, int] = {}  # The lines of the undated people.
    held: dict[str, dict[str, str]] = {}
    firsts: dict[str, set[str]] = {}
    for row in rows:
        key = " ".join(row["person_id"].split()) or f"line {row.number}"
        held[key] = row
        if key in people:
            raise ValueError(f"{path.name}: {key} stands in more than one row. Give each person one ID.")
        person = people[key] = Person(key)
        status[key] = row["candidate_status"]
        if possibly_living(row):
            living.add(key)
            if not group_key(row["living_status"]).startswith("living") and not re.search(r"\d{4}", (row.get("birth_estimate") or "") + (row.get("death_estimate") or "")):
                numbers[key] = row.number
        for name in (part for text in written_names(row) for part in text.split("|")):
            given, surnames, words = _name_parts(name)
            if words and words not in person.forms:
                person.forms.append(words)
            if words:
                person.written.append(name)
            elif key in living:
                person.unread.append(name)
            person.longest = max(person.longest, len(re.findall(r"\w+", name)))
            if given.keys() & person.surnames.keys() and surnames.keys() & person.given.keys():
                given, surnames = surnames, given  # "Nowak Anna" beside "Anna Nowak".
            if words and any(_is_second_name(word, next(iter(given), "")) for word in words):
                person.second.update((fold, word) for fold, word in _name_parts(name, True)[1].items() if fold not in surnames and fold not in given)
            person.behind.update([*given][1:])
            firsts.setdefault(key, set()).update(part for word in [*given][:1] for part in (word, word.split("-")[0]))
            for known, found in ((person.given, given), (person.surnames, surnames)):
                known.update((fold, word) for fold, word in found.items() if fold not in known)
        if key in living and not (person.given and person.surnames):  # "Zofia z domu Lis" has no other surname.
            for name in (part for text in written_names(row) for part in text.split("|")):
                given, surnames, words = _maiden_parts(name)
                if words:
                    person.given.update(given)
                    person.surnames.update(surnames)
                    person.forms.append(words)
                    person.written.append(name)
    for key, names in firsts.items():
        people[key].behind -= names
    merged = {key: next((word for word in re.findall(r"[\w-]+", text) if word in people and word != key), "")
              for key, text in status.items() if MERGED_RE.match(text)}
    # "Merged with P-0002" can also stand in the row of the person who stays.
    gone = {key for key, text in status.items() if REJECTED_RE.match(text) or key in merged and not (
        MERGED_RE.match(text)["mutual"] and merged.get(merged[key]) == key)}
    kin, events = read_kin(path)
    parents = _historic_parents({key: row for key, row in held.items() if key not in gone}, kin, events) & living if numbers and kin else set()
    living -= parents
    private = living - gone
    for number, value in enumerate(named, 1):
        wanted = [_name_parts(name) for name in value.split("|")]
        same = set()
        for given, surnames, words in wanted:
            first = next(iter(given), "")
            given = {first, first.split("-")[0]} & given.keys()
            fits = {key: max((_names_person(words, form) for form in person.forms), default=0) for key, person in people.items()
                    if given & person.given.keys() - person.behind and surnames.keys() & (person.surnames.keys() | person.second.keys())}
            best = max(fits.values(), default=0)  # A person with exactly this name leaves out one with a longer name.
            chosen = {key for key, fit in fits.items() if fit and fit == best}
            if best == 1 and len(chosen & private) > 1:
                raise ValueError(f"--term{f' number {number}' if len(named) > 1 else ''} fits {len(chosen & private)} people of {path.name} who are or may be living, "
                                 "so it selects nobody. Give the full name of one of them, with each given name"
                                 + (", also in each spelling after '|'." if len(wanted) > 1 else "."))
            same |= chosen
        if not same:
            raise ValueError(f"--term {value!r} names nobody in {path.name}. With --people, a term is the full name of a living person of the register. "
                             "Search for other names without --people.")
        living -= same
        for key in same & private:
            people[key].private = True
    for person in map(people.get, living):
        for name in person.unread if person.given and person.surnames else ():  # A maiden name beside the full one.
            given, surnames, words = _maiden_parts(name)
            if words and words not in person.forms:
                person.given.update((fold, word) for fold, word in given.items() if fold not in person.given)
                person.surnames.update((fold, word) for fold, word in surnames.items() if fold not in person.surnames)
                person.forms.append(words)
                person.written.append(name)
    left = gone | living
    nameless = [key for key, person in people.items() if key not in left and not (person.given and person.surnames)]
    left.update(nameless)
    left_out = LeftOut({"living_or_possibly_living": len(living - gone), "merged_or_excluded": len(gone), "without_full_name": nameless})
    left_out.undated = [number for key, number in numbers.items() if key in living - gone]
    left_out.parents = [key for key in people if key in parents - left]
    return ([person for key, person in people.items() if key not in left], len(people), left_out,
            [person for key, person in people.items() if key in living and (person.given and person.surnames or person.unread)], kin)


def _count(number: int, one: str, many: str) -> str:
    return f"{number} {one if number == 1 else many}"


def left_out_notes(left_out: LeftOut) -> list[str]:
    """Say who was not searched and what to do. Never name the living."""
    notes = []
    if count := left_out["living_or_possibly_living"]:
        notes.append(f"{_count(count, 'person who is or may be living', 'people who are or may be living')}. "
                     "If a record shows the death, write deceased in living_status. To search for one of them, add --term with the full name. "
                     + (f"{_count(len(left_out.undated), 'row has', 'rows have')} no year ({_first([f'line {number}' for number in left_out.undated])} in the register). If that person was born over 110 years ago, "
                        "write an estimated birth year in birth_estimate, such as 'before 1871'. " if left_out.undated else "") +
                     f"In the lines below, {WITHHELD} stands for their full names. "
                     "A first name alone can remain, so check the lines before you share them.")
    if count := left_out["merged_or_excluded"]:
        notes.append(f"{_count(count, 'person', 'people')} whom candidate_status calls merged or excluded. "
                     "Add other names of a merged person to names_as_written of the person who stays.")
    if keys := left_out["without_full_name"]:
        notes.append(f"{_count(len(keys), 'person', 'people')} without a given name and a surname in the register: {_first(keys)}. "
                     "Complete the name, or search for it with --term and without --people.")
    return notes


class NameWords:
    """Names of one kind and the page words that fit them. Each distinct word is compared once, however many people there are."""

    def __init__(self, max_edits: int | None, spellings: str = "") -> None:
        """With `spellings`, first names fit in another old spelling too: "short" ones that allow no edit, or "all"."""
        self.max_edits = max_edits
        self.spellings = spellings
        self.keys: dict[str, set[int]] = {}
        self.names: list[str] = []
        self.terms: list[Term | None] = []
        self.limits: list[int] = []
        self.ids: dict[tuple, int] = {}
        # By script: whole words, patterns by their first three letters (long ones also by two), and parts of a pattern. An edit leaves one part intact.
        self.forms: tuple[dict[str, set[int]], ...] = ({}, {})
        self.starts: tuple[dict[str, list[tuple[str, int]]], ...] = ({}, {})
        self.pieces: tuple[dict[str, list[tuple[int, str, int]]], ...] = ({}, {})
        self.found: dict[str, tuple[tuple[int, int, bool], ...]] = {}

    def add(self, word: str, forms: set[str] | frozenset[str] = frozenset()) -> int:
        """Add a name with the patterns of --term, and forms of it that count as a whole word. Return its number."""
        cyr = is_cyrillic_term(word)
        try:
            term = parse_terms([word])[0]
        except argparse.ArgumentTypeError:  # Too short for a stem, as Ян or Li. It must fill a word.
            term = None
        whole = normalize_for_script(word, cyr)
        key = tuple(term.patterns) if term else (whole, cyr)
        if self.spellings:  # Francisco and Francisca have one stem.
            key = *key, _sexed(whole)[1]
        name = self.ids.setdefault(key, len(self.names))
        if name == len(self.names):
            self.names.append(word)
            self.terms.append(term)
            self.limits.append(0)
            for pattern, _ in term.patterns if term else ():
                for size in (2, 3) if len(pattern) > 5 else (3,):
                    self.starts[cyr].setdefault(pattern[:size], []).append((pattern, name))
                if (pattern, cyr) in term.respelled:
                    continue
                limit = self.limits[name] = min(default_edits(pattern), len(pattern) if self.max_edits is None else self.max_edits)
                at = 0
                for left in range(limit + 1, 0, -1) if limit else ():
                    size = (len(pattern) - at) // left
                    self.pieces[cyr].setdefault(pattern[at:at + size], []).append((at, pattern, name))
                    at += size
            if self.spellings == "all" or self.spellings and not self.limits[name]:
                self.keys.setdefault(_spelling(whole), set()).add(name)
        for form in (word, *forms):
            if fold := normalize_for_script(form, cyr):
                self.forms[cyr].setdefault(fold, set()).add(name)
        return name

    def may_open(self, word: str) -> bool:
        """Tell without a full comparison whether a word can start with one of the names."""
        cyr = is_cyrillic_term(word)
        fold = normalize_for_script(word, cyr)
        return fold in self.forms[cyr] or any(fold.startswith(pattern) for pattern, _ in self.starts[cyr].get(fold[:3], ()))

    def fits(self, word: str) -> tuple[tuple[int, int, bool], ...]:
        """Return the number of each name that fits a page word, its edits, and whether the word has a gap."""
        if (known := self.found.get(word)) is None:
            known = self.found[word] = self._compare(word)
        return known

    def _compare(self, word: str) -> tuple[tuple[int, int, bool], ...]:
        exact: set[int] = set()
        held: set[int] = set()
        near: dict[int, int] = {}
        for cyr in (False, True):
            if not self.forms[cyr] or cyr and not CYRILLIC_ONLY_SHAPE.search(word):
                continue
            sizes = set(map(len, self.pieces[cyr]))
            for fold, _ in _folds(word, cyr):
                exact |= self.forms[cyr].get(fold, set())
                held.update(name for at in range(len(fold) - 2) for pattern, name in self.starts[cyr].get(fold[at:at + 3], ())
                            if fold.startswith(pattern, at))
                tried = set()
                for size in sizes if len(fold) < 60 else ():
                    for at in range(len(fold) - size + 1):
                        for place, pattern, name in self.pieces[cyr].get(fold[at:at + size], ()):
                            limit = self.limits[name]
                            if abs(at - place) > limit or (pattern, name) in tried or len(fold) > len(pattern) + limit + 4:
                                continue
                            tried.add((pattern, name))
                            if (edits := substring_distance(pattern, fold)) <= limit:
                                near[name] = min(edits, near.get(name, limit))
                for name in self.keys.get(_spelling(fold), ()) if self.keys else ():
                    edits = max(1, _word_distance(normalize_for_script(self.names[name], cyr), fold))
                    if self.max_edits is None or edits <= self.max_edits:
                        near[name] = min(edits, near.get(name, edits))
        for name in held - exact:
            hit = _best_hit(self.terms[name], [[word]], 0, {}, {}, {})
            if hit and (hit[3] in (WHOLE, ENDING)):
                exact.add(name)
        gapped: list[int] = []
        # The letters of Kowal[...]ska give a whole name, but others can be lost between them.
        has_gap = _may_have_gap(word) and len(parts := NAME_GAP.split(word)) > 1
        if has_gap:
            gapped = [name for name, term in enumerate(self.terms) if term and name not in exact and any(_fits_gap(parts, pattern) for pattern in term.patterns)]
        # An ordinary word can be one letter away from a name.
        near = {name: edits for name, edits in near.items() if name not in held} if _opens_with_capital(word) else {}
        return (*((name, 0, has_gap) for name in sorted(exact)), *((name, 0, True) for name in gapped),
                *((name, edits, has_gap) for name, edits in sorted(near.items()) if name not in exact and name not in gapped))


def _known_name(word: str, names: frozenset[str]) -> bool:
    from evidence_audit import _fold
    return _fold(word.strip(".")).rstrip("ъ") in names


def _readings(lines: list[list[str]]) -> list[list[str]]:
    """Return the lines of each reading of a page. A line that a reading of its region lacks is empty."""
    last: dict[int, int] = {}  # By identity, because a row of a JSON file is a region too.
    for raw in (raw for variants in lines for raw in variants if isinstance(raw, RegionLine)):
        last[id(raw.region)] = max(last.get(id(raw.region), 0), *raw.readings)
    return [[next((raw for raw in variants if min(reading, last[id(raw.region)]) in raw.readings), "") if isinstance(variants[0], RegionLine)
             else variants[min(reading, len(variants) - 1)] for variants in lines]
            for reading in range(max(max(map(len, lines)), max(last.values(), default=0) + 1))]


def _word_stream(lines: list[str]) -> tuple[list[str], list[str], list[tuple[int, int]], list[tuple[list[str], int]]]:
    """Return the words of a page, the marks before each word and its lines. A hyphen at a line break joins the parts of a word.

    The last value holds each line, split into words and marks, with the number of its first word.
    """
    words: list[str] = []
    marks: list[str] = []
    places: list[tuple[int, int]] = []
    rows: list[tuple[list[str], int]] = []
    previous = waiting = ""
    for number, raw in enumerate(lines, 1):
        text = _without_notes(_unnumbered(previous, raw)[1]).strip()
        parts = MARKS_AND_WORDS.split(GAP_LABEL.sub("[...]", text) if _may_have_gap(text) else text)
        if words and _hyphen_wrap(previous, raw):
            if len(words) > 1 and not words[-1].strip("".join(HYPHENS)):  # "Kowal -"
                del words[-1], marks[-1], places[-1]
            words[-1] = words[-1].rstrip("".join(HYPHENS)) + parts[0].lstrip("".join(HYPHENS))
            places[-1] = (places[-1][0], number)
            rows.append((parts, len(words) - bool(parts[0])))
            parts = ["", *parts[1:]]
        else:
            rows.append((parts, len(words)))
        waiting += "\n"
        for mark, word in zip(["", *parts[1::2]], parts[::2]):
            waiting += mark
            if word:
                words.append(word)
                marks.append(waiting)
                places.append((number, number))
                waiting = ""
        previous = raw
    return words, marks, places, rows


def _without_slashes(mark: str, before: bool, behind: bool) -> str:
    """Take the closing slash at the start of a mark and the opening slash at its end away."""
    breaks = mark[:len(mark) - len(mark.lstrip("\n"))]
    if before and mark.strip("\n ").startswith("/"):
        mark = breaks + mark.lstrip("\n ").lstrip("/")
    slash = mark.rstrip("\n ")
    return slash.rstrip("/") + mark[len(slash):].strip(" ") if behind and slash.endswith("/") else mark


def _goes_on(words: list[str], marks: list[str], at: int) -> bool:
    """Tell whether a word with a capital stands here on the same line, without a mark before it."""
    return at < len(words) and _plain(marks[at]) and _opens_with_capital(words[at])


def _best_places(found: dict[tuple[int, int], tuple]) -> list[tuple[tuple[int, int], tuple]]:
    """Return the best place of a name on a page. Beside a loose one also the others, because its line can be a signature.

    A place with more surnames of the person, the sixth value of a full name, comes first.
    """
    ranked = sorted(found.items(), key=lambda item: (item[1][5:6], item[1], item[0]))
    return ranked if ranked[0][1][0] else ranked[:1]


class PeopleSearch:
    """Search pages for the full names of many people at once, and for their surnames alone."""

    def __init__(self, people: list[Person], max_edits: int | None, withheld: list[Person] | None = None, hiding: bool = False) -> None:
        from evidence_audit import SURNAME_JOINS, _case_forms
        self.people = people
        self.withheld = withheld
        self.hidden: PeopleSearch | None = None  # Finds the names of the withheld people. Built for the first page with a hit.
        self.namesakes: dict[int, set[int]] | None = None  # The people by their first name.
        self.alike: PeopleSearch | None = None  # Finds the names of the searched people in the same way.
        self.hiding = hiding  # A search for names to hide reads longer names, and any middle name.
        # Each way to read a name hides the living. A name of a searched person lifts that only in the plain reading, so False for the withheld people alone.
        self.narrow = True
        self.late: set[tuple[int, int]] = set()  # The pairs whose first name stands behind a word that can be a title.
        # The words before a surname in which its given name can stand. A line end can cut two of them.
        self.reach = max(10, *(person.longest + 2 for person in people)) if hiding and people else max([4] + [
            person.longest + 1 for person in people if person.second])
        self.joins = SURNAME_JOINS | {"&"}
        self.particles = SURNAME_JOINS - {"i", "e", "y"}  # These three also stand for "and".
        self.max_edits = max_edits
        used = Counter(name for person in people for name in person.given)
        borne = Counter(name for person in people for name in person.surnames)
        self.second = frozenset().union(*_second_names())
        # The same people by their second first names, as Josefa in "Maria Josefa Quintella". A page can misspell them, or leave the surname out.
        bearers = {} if hiding else {number: replace(person, surnames=person.second, second={}) for number, person in enumerate(people) if person.second}
        self.by_second = (PeopleSearch([*bearers.values()], max_edits), [*bearers]) if bearers else None
        self.middle = self.by_second[0].surnames if self.by_second else NameWords(max_edits)
        self.known_given = _given_names() | {name for name in used if used[name] >= borne[name]}
        self.spelled_given = frozenset(map(_spelling, self.known_given))  # Roza between two names is a first name as Rosa is.
        self.spelled_second = frozenset(map(_spelling, _second_names()[0]))
        self.given = NameWords(max_edits, "all" if hiding else "short")
        self.same_sex = not hiding  # To hide Francisca, a search for names to hide also hides Francisco.
        self.wide: dict[str, tuple[tuple[int, int, bool], ...]] = {}  # The first names that fit a word.
        self.capitals: dict[str, str] = {}  # Words in small letters as they stand in a name to hide.
        self.short: dict[str, list[int]] = {}  # The first names that a short form on a page fits.
        self.neighbours = self.given  # The first names of the searched people, for a search for names to hide.
        self.borne = frozenset(word for person in people for form in person.forms for word in form)
        self.surnames = NameWords(max_edits)
        self.pairs: dict[tuple[int, int], set[int]] = {}
        self.own: dict[tuple[int, int], str] = {}  # How a person writes a surname. Kowalski and Kowalska share a number.
        self.whole: set[tuple[int, int]] = set()  # The pairs without a part of a name, such as Lis for Lis-Sowa.
        # Every word of a name, and by pair the words in the names of its people. They tell whose name a longer name on the page is.
        self.words = NameWords(max_edits, "all" if hiding else "short")
        self.others: dict[tuple[int, int], set[int]] = {}
        self.names: dict[tuple[int, int], set[frozenset[int]]] = {}
        numbers: dict[str, int] = {}
        self.numbers = numbers
        self.orders: dict[int, list[list[tuple[set[int], bool, bool]]]] = {}
        self.families: dict[int, set[int]] = {}
        self.usual: set[tuple[int, int]] = set()  # The pairs with a surname that a search takes too, so not only a word beside "e".
        self.alone: set[int] = set()  # A surname such as Adam or Paul is a given name too often to count alone.
        for number, person in enumerate(people):
            given = [self.given.add(word, _case_forms(fold)) for fold, word in person.given.items()]
            words = set().union(*person.forms)
            parts = {part for word in words for part in (word, *word.split("-")) if part} if withheld or hiding else set()
            for part in parts - numbers.keys():
                numbers[part] = self.words.add(part, _case_forms(part))
            forms = [frozenset(numbers[part] for word in form for part in word.split("-") if part) for form in person.forms] if parts else []
            joined = {fold: word for name in person.written for fold, word in _joined_surnames(name).items() if fold not in person.given} if hiding else {}
            surnames = {**person.surnames, **person.second} if hiding else person.surnames
            for fold, word in {**joined, **surnames}.items():
                surname = self.surnames.add(word)
                if fold not in self.known_given and self.surnames.terms[surname]:
                    self.alone.add(surname)
                self.families.setdefault(surname, set()).add(number)
                self.own.setdefault((number, surname), fold)
                for name, known in zip(given, person.given):
                    if (name, surname) not in self.pairs or known not in person.behind:
                        (self.late.add if known in person.behind else self.late.discard)((name, surname))
                    self.pairs.setdefault((name, surname), set()).add(number)
                    if fold in surnames:
                        self.usual.add((name, surname))
                    if parts:
                        self.others.setdefault((name, surname), set()).update(map(numbers.get, parts))
                        self.names.setdefault((name, surname), set()).update(forms)
                    if fold in words and known in words:
                        self.whole.add((name, surname))
        # The surnames of each name form, for people with two or more in one form.
        self.sets: dict[int, list[set[int]]] = {}
        for number, person in enumerate(people) if not hiding else ():
            sets = [{self.surnames.add(word) for fold, word in person.surnames.items() if fold in form} for form in person.forms] if len(person.surnames) > 1 else []
            if max(map(len, sets), default=0) > 1:
                self.sets[number] = sets
        self.full: dict[int, list[tuple]] = {}
        self.weak: dict[int, list[tuple]] = {}
        self.near: dict[int, list[tuple]] = {}  # The pages that come near a full name and stand in none of the two lists above.
        self.clipped: dict[int, list[tuple]] = {}  # The pages with a possible short form of the surname, without the full name.
        self.lone: dict[int, list[tuple]] = {}  # The pages with the first name of a child alone and the full name of a parent.
        self.back: list[tuple[dict, int, Path, list, int | None]] = []  # The pages for a name that can only be the one of a withheld person, with their list, and the person if a surname alone stands for a full name.
        self.children: dict[int, list[int]] = {}  # By the number of a parent.
        self.saved: Callable[[Path], list[dict]] | None = None  # The rows of the artifact register that name a page.
        self.middles: dict[int, list[list[set[str]]]] = {}
        self.small: dict[str, str] = {}  # First names in small letters, with a capital.
        self.letters: dict[str, list[int]] | None = None  # The surnames by their first letter.
        self.borne_by: list[set[int]] | None = None  # The names of each withheld person.
        self.unread: dict[str, set[tuple[tuple[str, ...], bool]]] | None = None  # The names that are no full name, by their first word.
        self.letter_forms: tuple[set[tuple[str, ...]], ...] | None = None  # The names of the withheld and of the dead people.
        self.shortened: dict[str, tuple[int, ...]] = {}  # The surnames that a short form on a page fits.
        # A word can fit Nowak and Nowakowa. The groups number each surname on a page with the people of all surnames that fit the word.
        self.groups: dict[tuple[int, tuple[int, ...]], int] = {}
        self.bearers: dict[tuple[int, ...], int] = {}
        self.members: dict[int, frozenset[int]] = {}  # The same people by the number of the group.
        # People whose names stand in one script only miss the pages in the other one.
        self.one_script = {}
        for script, other in (("Cyrillic", False), ("Latin", True)):
            lacking = [person for person in people if {is_cyrillic_term(name) for name in person.surnames.values()} == {other}]
            if lacking:
                self.one_script[script] = ([person.key for person in lacking], [Term("", [("", other)])])

    def _part_of_name(self, words: list[str], at: int, beside_surname: bool, opens_line: bool = False, narrow: bool = False) -> bool:
        """Tell whether a word can stand inside one name. In "Anna Nowak Jan" a capital after a capital starts another name, and Bento at the start of a line too."""
        word = words[at].strip(".")
        return (not _opens_with_capital(word) or not _opens_with_capital(words[at - 1]) or len(word) < 3 or word.casefold() in self.particles or MIDDLE_NAME.fullmatch(word) is not None
                or beside_surname and (self.hiding or SHORT_PATRONYMIC.fullmatch(word) is not None) or _known_name(word, self.known_given)
                or self.hiding and bool(self.words.fits(words[at]))
                or any(not edits and not gap for _, edits, gap in self.given.fits(words[at]))
                or not opens_line and (_known_name(word, self.second) or bool(self.middle.names and self.middle.fits(words[at])))
                or not narrow and self._is_written_otherwise(words[at], opens_line, words[at + 1] if at + 1 < len(words) else ""))

    def _is_written_otherwise(self, word: str, opens_line: bool, behind: str) -> bool:
        """Tell whether a word is a first name in an old spelling, as Roza or Ignez, or a name with raised letters, as "J.e" and "Ferr.ª".

        A full stop alone can end a sentence. In "António Teix.ra Maria Lopes" a first name behind the raised letters starts another name.
        """
        from evidence_audit import _fold
        key = _spelling(_fold(word.strip(".")))
        return not _full_stop(word) and (key in self.spelled_given or not opens_line and key in self.spelled_second or len(_short_form(word)) > 1 and (
            self.hiding or _spelling(_fold(behind.strip("."))) not in self.spelled_given))

    def _middle_rank(self, person: int, words: list[str], marks: list[str], at: int, first: int, last: int) -> int:
        """Compare the words inside a name on the page with the middle names of a person: 0 if all stand there and no others, 2 if another first name stands there, else 1.

        A person without middle names has 0. "Maria Lis" for "Zenobia Maria Lis" has 3, because only a title can stand before the first name.
        """
        from evidence_audit import _case_forms, _fold
        behind = self.people[person].behind
        if (forms := self.middles.get(person)) is None:
            who = self.people[person]
            known = {part for word in (*who.given, *who.surnames) if word not in behind for part in (word, *word.split("-"))}
            forms = self.middles[person] = [names for form in who.forms if (names := [{*map(_spelling, (word, *_case_forms(word)))} for word in sorted(form) if known.isdisjoint((word, *word.split("-")))])]
        if not forms:
            return 0
        if behind and _spelling(_fold(words[at].strip(".,()[]"))) in map(_spelling, behind):
            return 3
        if at < first:
            inner = words[at + 1:first]
        else:
            until = at + 1
            while _goes_on(words, marks, until) and until - at <= max(map(len, forms)):
                until += 1
            inner = words[at + 1:until]
        if not inner:
            return 1
        if at < first and any(_full_stop(word) and len(_short_form(word)) < 2 for word in inner):
            return 2  # In "Maria Rosa. Pinto casou" a sentence ends inside.
        said = [_fold(word.strip(".,()[]")) for word in inner if word.casefold() not in self.joins]
        own = {*map(_spelling, self.people[person].surnames)}
        keys = [key for word in said if (key := _spelling(word)) not in own]
        for form in forms:
            rest = keys[:]
            for names in form:
                if (key := next((key for key in rest if key in names), None)) is None:
                    break
                rest.remove(key)
            else:
                if not rest or at > last:
                    return 0
        other = at < first and any(_is_first_name(word) and not any(_spelling(word) in names for form in forms for names in form) and _spelling(word) not in own for word in said)
        return 2 if other else 1

    def _with_small_letters(self, words: list[str], marks: list[str], at: int, first: int, surnames: tuple[tuple[int, int, bool], ...]) -> list[tuple[int, bool, int]]:
        """Return the people whose first name stands in small letters in another spelling, as "manoel teixeira". The surname must fit exactly."""
        from evidence_audit import _fold
        word = words[at]
        if (capital := self.small.get(word)) is None:
            capital = self.small[word] = word[0].upper() + word[1:] if len(word) > 2 and word.islower() and _is_first_name(_fold(word)) else ""
        if not capital or at > first or not all(other.casefold() in self.particles or _is_first_name(_fold(other)) for other in words[at + 1:first]):
            return []
        return self._fits(capital, words[first], tuple(entry for entry in surnames if not entry[1] and not entry[2]))

    def _shortens_surname(self, word: str) -> tuple[int, ...]:
        """Return the surnames whose letters a short form holds, as "Per.ª" those of Pereira. An initial fits none."""
        from evidence_audit import _fold
        if (known := self.shortened.get(word)) is None:
            parts = _short_form(word)
            if self.letters is None:
                self.letters = {}
                for number, name in enumerate(self.surnames.names):
                    self.letters.setdefault(_fold(name)[:1], []).append(number)
                self.spelled = {}  # The other spellings of a surname, as Ковалъ beside Коваль, to hide each of them.
                for name in {name for person in self.people for name in person.surnames.values()} - {*self.surnames.names} if self.hiding else ():
                    for number in {number for number, edits, gap in self.surnames.fits(name) if not edits and not gap}:
                        self.spelled.setdefault(number, []).append(name)
            known = self.shortened[word] = tuple(
                number for number in self.letters.get(parts[0][:1], ()) if any(_shortens(parts, name) for name in (self.surnames.names[number], *self.spelled.get(number, ())))) if parts and parts[0] and len("".join(parts)) > 1 else ()
        return known

    def _short_surnames(self, words: list[str], marks: list[str], sure: bool) -> Iterator[tuple[int, int, int, set[int]]]:
        """Yield the place of the first name, that of a shortened surname, the edits of the first name and the people, as for "Manoel Per.ª".

        With `sure`, for a lead, the surname must show three letters and the first name two. To hide names, less will do.
        """
        for at, word in [(at, word) for at, word in enumerate(words) if "." in word or word[-1] in "ªº°"] if _may_shorten(words) else ():
            surnames, initial = self._shortens_surname(word), ()
            if not surnames and not sure and not _goes_on(words, marks, at + 1) and len("".join(initial := _short_form(word))) == 1:
                surnames = tuple(self.letters.get(initial[0], ()))  # As "Ivan B." for a hidden name.
            if not surnames:
                continue
            left, right = words[at - 1] if at else "", words[at + 1] if at + 1 < len(words) else ""
            if sure:
                dated = DAY_NUMBER.fullmatch(left) or left[-4:].isdigit() or right[:1].isdigit() or DATE_WORD.fullmatch(left) or DATE_WORD.fullmatch(right)
                whole = {name for name, _, _ in self.surnames.fits(word)}
                surnames = tuple(name for name in surnames if name not in whole and _shortens_word(word, self.surnames.names[name], left, right, bool(dated)))
            for given, _ in self._beside(words, marks, at, at) if surnames else ():
                if initial and (given > at or _short_form(words[given])):
                    continue
                if sure and (given > at and "," not in marks[given] or sum(len(_short_form(other)) > 1 for other in words[given + 1:at]) > 1 or not all(
                        other.casefold() in self.particles or _is_first_name(fold_latin(other.strip("."))) or _short_form(other) for other in words[given + 1:at])):
                    continue
                fits = {name: edits for name, edits, gap in self._given_fits(words[given]) if not gap}
                if (parts := _short_form(words[given])) and (not sure or parts[0] and len("".join(parts)) > 1):
                    for name, whole_name in enumerate(self.given.names):
                        if _shortens(parts, whole_name):
                            fits.setdefault(name, 0)
                found: dict[int, set[int]] = {}
                for name, edits in fits.items():
                    for surname in surnames:
                        if (name, surname) in self.pairs and not (sure and _other_sex(self.given.names[name], words[given], self.surnames.names[surname], self.surnames.names[surname])):
                            found.setdefault(edits, set()).update(self.pairs[name, surname])
                if found:
                    yield given, at, min(found), found[min(found)]

    def _short_surnames_withheld(self, words: list[str], marks: list[str]) -> list[tuple[int, int]]:
        """Return the first and last word of each name that can be the one of a withheld person with a shortened surname, as "Rita Teix.ra"."""
        spans = []
        for given, at, _, people in self.hidden._short_surnames(words, marks, False):
            start, end = min(given, at), max(given, at)
            while _goes_on(words, marks, end + 1) and self.hidden._bears(people, words[end + 1]):
                end += 1
            spans.append((start, end))
        return spans

    def _holds_two_names(self, words: list[str]) -> bool:
        """Tell whether two of the words can be two names of one withheld person, also in short."""
        if self.borne_by is None:
            self.borne_by = [{self.hidden.numbers[part] for form in person.forms for word in form for part in word.split("-") if part} for person in self.hidden.people]
            self.plain_names = [(re.sub("[’'ʼ‘`´]", "", name), number) for name, number in self.hidden.numbers.items()]
        fits = [{name for name, _, _ in self.hidden.words.fits(word[:1].upper() + word[1:])} | {
            number for name, number in self.plain_names if (short := _short_form(word)) and _shortens(short, name)} for word in words]
        return any(len((one | other) & names) > 1 for names in self.borne_by for one, other in combinations([near for near in fits if near & names], 2))

    def hides(self, texts: list[str]) -> list[bool]:
        """Tell for each short text, such as a search term or a file name, whether it holds the name of a withheld person, or a part of a name that the texts hold together.

        A search log needs no such text, so two words of one name are enough, also as in "J. Roe". Only the whole name of a searched person stays.
        """
        found, parts = [], []
        own = {order for person in self.people for order in person.orders()}
        self._redacted([], [], [], [])
        for text in texts:
            plain = re.sub(r"(?<=[^\W\d_])[’'ʼ‘`´](?=[^\W\d_])", "", re.sub(r"(?<=[a-zà-ÿ])(?=[A-ZÀ-Þ])", " ", text))
            words = re.findall(r"[^\W\d_]+", plain)
            hidden = False
            for form in dict.fromkeys((text, plain, " ".join(word.capitalize() for word in words))):
                stream = _word_stream([form])
                hidden = hidden or bool(self._redacted(stream[0], stream[1], stream[3], list(self._surnames(*stream[:2])))[1])
                hidden = hidden or self._holds_two_names(stream[0])
            found.append(hidden and (_folded_words(text) not in own or self._is_living_form(_word_stream([text])[0])))
            words = [word.capitalize() for word in [*words, *map("".join, zip(words, words[1:])), *re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)+", plain)]]
            parts.append(tuple({name for word in words for name, _, _ in fits(word)} for fits in (self.hidden._given_fits, self.hidden.surnames.fits)))
        given, surnames = (set().union(*(part[at] for part in parts)) for at in (0, 1))
        pairs = [(name, surname) for name, surname in self.hidden.pairs if name in given and surname in surnames] if len(texts) > 1 else []
        return [hidden or any(name in part[0] or surname in part[1] for name, surname in pairs) for hidden, part in zip(found, parts)]

    def set_family(self, kin: list[dict[str, str]]) -> None:
        """Keep the parents of the people, for children whose first name stands alone in a baptism."""
        numbers = {person.key: number for number, person in enumerate(self.people)}
        for row in filter(_is_parent_row, kin):
            parent, child = (numbers.get(" ".join(row[name].split())) for name in ("person_a_id", "person_b_id"))
            if parent is not None and child is not None and parent != child and child not in self.children.setdefault(parent, []):
                self.children[parent].append(child)

    def _stands_alone(self, person: int, words: list[str], marks: list[str], spans: Container[int]) -> Iterator[int]:
        """Yield the places where the first name of a person stands without a surname, as in "o nome de Anna, filho legitimo de". In "Anna de Jesus" it does not."""
        from evidence_audit import _case_forms, _fold
        who = self.people[person]
        keys = {_spelling(form) for name in who.given for form in (name, *_case_forms(name))}
        for at, word in enumerate(words):
            if at in spans or not _opens_with_capital(word) or _spelling(_fold(word.strip(".()[]\"'„“”«»"))) not in keys or at and _plain(marks[at]) and _opens_with_capital(words[at - 1]):
                continue
            end = at + 1
            while _goes_on(words, marks, end) and not _full_stop(words[end - 1]) and any(_fold(words[end].strip(".")) in form for form in who.forms) and not self.surnames.fits(words[end]):
                end += 1  # Her own second name.
            if end < len(words) and words[end][0].isdigit() and "\n" not in marks[end]:
                continue  # As the month in "1 Jan 1900".
            if end == len(words) or _full_stop(words[end - 1]) or marks[end].strip():
                yield at
            elif words[end].casefold() not in self.particles and not (_opens_with_capital(words[end]) and (
                    _plain(marks[end]) or _is_first_name(_fold(words[end])) or self.surnames.fits(words[end]) or _short_form(words[end]))):
                yield at

    def _beside(self, words: list[str], marks: list[str], first: int, last: int, narrow: bool = False) -> Iterator[tuple[int, int]]:
        """Yield the places where the given name of a surname can stand, with the count of words between them. With `narrow`, no word inside is written otherwise."""
        crossed, one_name = False, True
        until = 0  # The word behind the surnames, if a line ends before them.
        small = 0  # Words such as "dos" right before the surname. In "Pilar Lopes dos Castro" a living Pilar Castro can have another surname.
        while self.hiding and small < 4 and first - 1 - small > 0 and words[first - 1 - small].casefold() in self.particles:
            small += 1
        if small and (not all(map(_plain, marks[first - 1 - small:first + 1])) or self.neighbours.fits(words[first - 1 - small])):
            small = 0  # Another person can stand there.
        for at in range(first - 1, max(first - self.reach, -1), -1):
            mark, between = marks[at + 1], first - 1 - at
            crossed = crossed or "\n" in mark
            one_name = one_name and (not between or _opens_with_capital(words[at + 1]) or words[at + 1].casefold() in self.particles or bool(self.middle.names and self.middle.fits(words[at + 1])))
            if mark != " " and re.search("[,;:/]", mark) or between and "|" in mark or between > 2 and not one_name:
                break
            if crossed and not until and not self.hiding:
                until = self._last_surname(words, marks, last) + 1
                if _goes_on(words, marks, until):  # Two rows of a list.
                    break
            if between and (not self._part_of_name(words, at + 1, between == 1 + small, "\n" in mark, narrow) or words[at].endswith((".", "!", "?")) and (
                    len(words[at]) > 4 or not self.hiding and (_known_name(words[at].strip(".!?"), self.known_given) or bool(self.middle.fits(words[at].strip(".!?")))))):
                break
            if 0 < until < len(words) and (between or until > last + 1) and "," in marks[until] and _known_name(words[until], self.known_given) and not _goes_on(words, marks, until + 1):
                break  # In "Ana\nLima Lopes, Eva" the next line names another person.
            yield at, between
        after = last + 1
        if after < len(words) and not re.search("[;:/]", marks[after]):
            before, joins = first - 1, self.joins if words[first].isupper() else self.particles
            if self.hiding and first and words[before].casefold() in joins:
                before = self._before_surname(words, marks, first, joins)
            # In "Jan Nowak, Anna Kowalska" the surname ends another name.
            named = before >= 0 and _plain(marks[before + 1]) and _opens_with_capital(words[before]) and not (words[first].isupper() and not words[before].isupper()) \
                and not self._same_family(words[before], words[first]) and (
                    not self.hiding or len(words[before].strip(".")) < 3 or _known_name(words[before], self.known_given))
            ends = not _plain(marks[after]) or words[last].endswith(".") or _goes_on(words, marks, after + 1) and not self._part_of_name(words, after + 1, False, narrow=narrow)
            if not (named and ends):
                yield after, 0

    def _last_surname(self, words: list[str], marks: list[str], last: int) -> int:
        """Return the last of the surnames that one person bears side by side, as Quintella in "Fernandes Quintella"."""
        while _goes_on(words, marks, last + 1) and self._same_family(words[last], words[last + 1]):
            last += 1
        return last

    def _lacking(self, person: int, words: list[str], marks: list[str], at: int, first: int, last: int) -> int:
        """Return how many surnames of the longest name form of a person with several do not stand in this name on the page."""
        small = self.joins if any(re.search(r"\s[eyi]\s", name, re.I) for name in self.people[person].written) else self.particles
        start, end = min(at, first), max(at, last)
        place = end + 1
        while place < len(words) and place - end < 9 and not _full_stop(words[place - 1]) and (_plain(marks[place]) or marks[place] == "\n" and not _goes_on(
                words, marks, self._last_surname(words, marks, place) + 1)) and (_opens_with_capital(words[place]) or words[place].casefold() in small):
            place += 1
        while first < at and start and end - start < 9 and _plain(marks[start]) and not _full_stop(words[start - 1]) and (
                _opens_with_capital(words[start - 1]) or words[start - 1].casefold() in small):
            start -= 1
        found = {name for word in words[start:place] for name, _, _ in self.surnames.fits(word)}
        return max(map(len, self.sets[person])) - max(len(names & found) for names in self.sets[person])

    def _before_surname(self, words: list[str], marks: list[str], first: int, small: Container[str]) -> int:
        """Return the word before a surname with small words in capitals, as Jan in "Jan DE SOUSA E SILVA", or -1 if the surname stands first."""
        for at in range(first - 1, max(first - 1 - self.reach, -1), -1):
            if not _plain(marks[at + 1]) or not _opens_with_capital(words[at]) or _full_stop(words[at]):
                break
            if words[at].casefold() not in self.joins and not self._same_family(words[at], words[first]):
                return at
        return -1

    def _same_family(self, first: str, second: str) -> bool:
        """Tell whether one person bears two surnames, as in "García López, María"."""
        return any(one != other and not (edits or more) and not self.families[one].isdisjoint(self.families[other])
                   for one, edits, _ in self.surnames.fits(first) for other, more, _ in self.surnames.fits(second))

    def _surname_slashes(self, words: list[str], marks: list[str]) -> tuple[set[int], set[int]]:
        """Return the words after an opening slash and those before a closing one, as in "Inês /Prata/". A date and "Jan/Johann" have none.

        Slashes with spaces inside, as in "Inês / Prata /", count around a surname only. Others stand between people.
        """
        def surname(names: list[str]) -> bool:
            return bool(names) and all(map(self.words.fits, names)) and not any(map(self.given.fits, names))

        opened, closed, spent = set(), set(), set()
        for at in (at for at, mark in enumerate(marks) if mark.rstrip("\n ").endswith("/") and not words[at][0].isdigit()):
            if at - 1 in spent and not _without_slashes(marks[at], True, False).rstrip("\n ").endswith("/"):
                continue  # In "/Prata/ Inês / Jan" the second slash opens nothing.
            small = sum(word.casefold() in self.joins for word in words[at:at + 24])  # As in "/de la Cruz y de la Vega i dos Santos/".
            end = next((n for n in range(at, min(at + 12 + small, len(words))) if n + 1 == len(words) or marks[n + 1].strip()), at)
            following = marks[end + 1].lstrip("\n") if end + 1 < len(words) else "/ "  # A name that a hyphen joins has the line break behind it.
            # The slash in "Prata i /Lis/" opens the next surname.
            closing = following.strip(" ").startswith("/") and (following[-1] != "/" or marks[end + 1].startswith("//") or following.strip(" ").strip("/") != "")
            loose = marks[at][-1] != "/" or following.startswith(" ")
            if following.endswith("/") and not closing:  # As in "João/López/.", "João / López /." and "João/López/i Jan". "12/Luty/1890" is a date.
                letter, number = words[end + 1][0].isalpha(), words[end + 1][0].isdigit()
                closing = following == "/" if letter else not (number and at and words[at - 1][-1].isdigit())
                loose = loose or letter
            names = [word for word in words[at:end + 1] if _opens_with_capital(word)]
            if closing and loose:
                closing = len(names) == 1 or surname(names)
            if closing:
                closed.add(end)
                if (not loose or _opens_with_capital(words[end])) and not "".join(marks[end + 1:end + 2]).startswith("\n"):  # A sure end of a surname.
                    spent.add(end)
            # Without its second slash. "João/López, Jan" is one person if João is a given name and López is not.
            if closing or marks[at][-1] == "/" and (marks[at] != "/" or not at or not words[at - 1][-1].isalnum() or self.given.fits(words[at - 1]) and surname(names)):
                opened.add(at)
        return opened, closed

    def _surnames(self, words: list[str], marks: list[str]) -> Iterator[tuple[int, int, tuple[tuple[int, int, bool], ...]]]:
        """Yield the first and last word of each surname with the names that fit."""
        for at, word in enumerate(words):
            if found := self.surnames.fits(word):
                yield at, at, found
            if at + 1 == len(words) or not marks[at + 1].startswith("\n"):
                continue
            word = word.rstrip("".join(HYPHENS)) or word  # A blank row below "Kowal-" makes the join a guess.
            if self.max_edits != 0 and _opens_with_capital(word) \
                    and word[-1].isalpha() and word[-1] not in "ъЪ" and (not _opens_with_capital(words[at + 1]) or word.isupper() and words[at + 1].isupper()):
                cyr = is_cyrillic_term(word)
                start = normalize_for_script(word, cyr)
                if len(start) > 1 and cyr == is_cyrillic_term(words[at + 1]) and any(
                        len(pattern) > 5 and pattern.startswith(start) for pattern, _ in self.surnames.starts[cyr].get(start[:3], ())):
                    alone = {name for name, _, _ in found}
                    if joined := tuple(entry for entry in self.surnames.fits(word + words[at + 1]) if not entry[1] and entry[0] not in alone):
                        yield at, at + 1, joined

    def _near_given(self, word: str) -> tuple[int, ...]:
        """Return the short first names that are one letter away from a word, unless the word is another first name. Only for names to hide."""
        from evidence_audit import _fold
        fold = _fold(word.strip(".,;:()[]"))
        other = not 2 < len(fold) < 6 or not _opens_with_capital(word) or _spelling(fold) in _name_keys() or any(not edits for _, edits, _ in self.neighbours.fits(word))
        return () if other else tuple(
            number for number, name in enumerate(self.given.names) if not self.given.limits[number] and 2 < len(name) < 5 and abs(len(fold) - len(name)) < 2
            and is_cyrillic_term(name) == is_cyrillic_term(fold) and max(_word_distance(_fold(name), fold), _word_distance(fold, _fold(name))) == 1)

    def _given_fits(self, word: str) -> tuple[tuple[int, int, bool], ...]:
        """Return the first names that fit a word, with its edits and whether it has a gap. To hide names, a short one may have one wrong letter."""
        if (known := self.wide.get(word)) is None:
            known = given = self.given.fits(word)
            if self.hiding:
                known += tuple((name, 1, False) for name in self._near_given(word) if all(name != other for other, _, _ in given))
            self.wide[word] = known
        return known

    def _pairs_beside(self, word: str, beside: str, surnames: tuple[tuple[int, int, bool], ...], any_sex: bool = False) -> Iterator[tuple[int, bool, tuple[int, int]]]:
        """Yield the edits, the gap and the numbers of each given name and surname that fit a word and the surname beside it."""
        from evidence_audit import _fold
        for name, given_edits, given_gap in self._given_fits(word):
            for surname, edits, gap in surnames:
                if (name, surname) not in self.pairs:
                    continue
                written = self.surnames.names[surname]
                if given_edits and edits and not self.given.limits[name] and _spelling(_fold(beside.strip(".,;:()[]"))) != _spelling(_fold(written)):
                    continue  # A short name in another spelling needs its surname.
                if any_sex or not (self.same_sex and _other_sex(self.given.names[name], word, beside, written)):
                    yield given_edits + edits, gap or given_gap, (name, surname)

    def _fits(self, word: str, beside: str, surnames: tuple[tuple[int, int, bool], ...], any_sex: bool = False) -> list[tuple[int, bool, int]]:
        """Return the edits, the gap and the number of each person whose given name fits a word beside these surnames."""
        if (known := self.wide.get(word)) is None:
            known = self._given_fits(word)
        if not known:  # Most words.
            return []
        return [(edits, gap, person) for edits, gap, pair in self._pairs_beside(word, beside, surnames, any_sex) for person in self.pairs[pair]]

    def _order(self, number: int) -> list[list[tuple[set[int], bool, bool]]]:
        """Return the words of each name of a person in the order of the register, and whether a word such as "de", or "e", "y" or "i", stands before them."""
        from evidence_audit import _fold
        if (known := self.orders.get(number)) is None:
            known = self.orders[number] = []
            for name in self.people[number].written:
                order, joins = [], set()
                for word in map(_fold, _register_words(name)):
                    if word in self.joins:
                        joins.add(word)
                    elif names := {self.numbers[part] for part in (word, *word.split("-")) if part in self.numbers}:
                        order.append((names, not joins.isdisjoint(self.particles), not joins <= self.particles))
                        joins = set()
                known.append(order)
        return known

    def _past_joins(self, words: list[str], marks: list[str], place: int, step: int, pairs: frozenset[tuple[int, int]]) -> tuple[int, bool]:
        """Return the next word of a name behind "de" or "e", as in "Sousa e Silva", and True. Without one, return the first "de" before the name.

        The register must hold both words in this order. An "e" also stands between two people, so the register must have one too.
        """
        def fitting(at: int) -> set[int]:  # A small letter opens d'Ávila too, but such a word must fit without an edit.
            return {name for name, edits, _ in self.words.fits(words[at]) if not edits or _opens_with_capital(words[at])}

        after, both, near, far = place + step, False, place, place
        while 0 <= after < len(words) and abs(after - place) < 5 and not re.search("[,;:/|]", marks[max(after, after - step)]) \
                and not (_full_stop(words[min(after, after - step)]) and self.words.fits(words[min(after, after - step)])):
            word = words[after].casefold()
            if word not in self.joins and not (len(word) == 1 and words[after].islower()):  # "Sousa c Silva" is a misread "e".
                break
            if word in self.particles:
                near, far = near if both else after, after
            both = both or word not in self.particles
            after += step
        else:
            after = place
        there = fitting(after) if after != place and (after != place + step or not words[after].islower() and not _opens_with_capital(words[after])) else set()
        if not there and near == far == place:
            return place, False
        here = fitting(place)
        left, right = (here, there) if step > 0 else (there, here)
        orders = [order for number in sorted(set().union(*(self.pairs[pair] for pair in pairs))) for order in self._order(number)]
        for order in orders if there else ():
            start = next((at for at, (names, _, _) in enumerate(order) if names & left and (not both or at + 1 < len(order) and order[at + 1][2])), len(order))
            if any(names & right for names, _, _ in order[start + 1:]):
                return after, True
        before = [both for order in orders for names, particle, both in order if particle and names & here] if step < 0 else []
        return (far if any(before) else near) if before else place, False

    def _names(self, words: list[str], marks: list[str], first: int, last: int, surnames: tuple[tuple[int, int, bool], ...],
               ends: dict[tuple[int, str, frozenset[tuple[int, int]]], dict[int, int]]
               ) -> Iterator[tuple[int, int, bool, tuple[int, int], list[int], list[tuple[int, int]], tuple[int, int]]]:
        """Yield each name beside a surname, with the words around it that the same people bear.

        A name has its first and last word, a mark for one run of capitals, its distance, the words inside that these people do not bear,
        the pairs of given name and surname that fit, and its first and last word with the parts behind "de" and "e", as in "Inês de Sousa e Silva".
        The distance holds the edits, and how often only a part of a word fits, as Anna in Anna-Zofia.
        `ends` keeps the ends of the names of these words, because a page can repeat one name many times.
        """
        joined = "".join(HYPHENS)

        def part(whole: str, name: str) -> bool:
            return any(mark in whole.strip(joined) for mark in HYPHENS) and not any(mark in name for mark in HYPHENS)

        for at, _ in self._beside(words, marks, first, last, self.narrow):
            if not self._given_fits(words[at]):
                continue
            fits = [((edits, part(words[at], self.given.names[given]) + part(words[first], self.surnames.names[surname])
                      + ((given, surname) not in self.whole)), (given, surname))
                    for edits, _, (given, surname) in self._pairs_beside(words[at], words[first], surnames) if not self.narrow or (given, surname) not in self.late]
            if not fits:
                continue
            pairs = frozenset(pair for _, pair in fits)
            others = set().union(*(self.others[pair] for pair in pairs))

            def borne(place: int) -> bool:
                return any(name in others for name, _, _ in self.words.fits(words[place]))

            def end_of_name(place: int, step: int, whole: bool = False) -> int:
                known = ends.setdefault((step, "sentence" if whole else "", pairs), {})
                passed = []
                while place not in known:
                    passed.append(place)
                    after = place + step
                    # The next line can hold another person, so a name that stays must not grow over it.
                    if not (0 <= after < len(words) and _opens_with_capital(words[after]) and borne(after)
                            and not re.search("[,;:/|]" if self.hiding else "[,;:/|\n]", marks[max(place, after)])
                            and not (whole and _full_stop(words[min(place, after)]))):
                        break
                    place = after
                known.update(dict.fromkeys(passed, known.get(place, place)))
                return known[place]

            def end_of_whole(place: int, step: int) -> int:
                if not 0 <= place + step < len(words) or words[place + step].islower() and len(words[place + step]) > 1 and words[place + step] not in self.joins:
                    return place
                known = ends.setdefault((step, "whole", pairs), {})
                passed, goes_on = [place], True
                while place not in known and goes_on:
                    place, goes_on = self._past_joins(words, marks, place, step, pairs)
                    if goes_on:
                        place = end_of_name(place, step, True)
                        passed.append(place)
                known.update(dict.fromkeys(passed, known.get(place, place)))
                return known[passed[0]]

            inner = range(at + 1, first)
            strange = [place for place in inner if not borne(place)]
            if self.hiding and any("\n" in marks[place] for place in range(at + 1, first + 1)) and _goes_on(words, marks, last + 1) and (strange or not inner):
                continue  # Two rows of a list.
            start, end = end_of_name(min(at, first), -1), end_of_name(max(at, last), 1)
            yield start, end, all(_plain(marks[place]) and _opens_with_capital(words[place]) for place in inner), min(fits)[0], strange, \
                [pair for _, pair in fits], (end_of_whole(start, -1), end_of_whole(end, 1))

    def _unlike(self, words: list[str], pairs: list[tuple[int, int]]) -> tuple[int, int]:
        """Compare a name on the page with the nearest whole name of these people: the edits, then the words that the page lacks, less the shared ones."""
        fits = [self.words.fits(word) for word in words]

        def distance(form: frozenset[int]) -> tuple[int, int]:
            held, total = set(), 0
            for found in fits:  # Maria on the page is no second hit for Marta.
                near = [(edits, name) for name, edits, _ in found if name in form]
                least = min(near)[0] if near else 3
                held.update(name for edits, name in near if edits == least)
                total += least
            return total, len(form) - 2 * len(held)

        return min(distance(form) for pair in pairs for form in self.names[pair])

    def _without_wraps(self, words: list[str], marks: list[str], starts: list[int]) -> tuple[list[str], list[str], list[int]] | None:
        """Join the parts of a word at a line end without a hyphen where they give a name of these people, or return None.

        `starts` holds the first word of each line. The last value numbers the first part of each word.
        """
        def names(word: str) -> set[int]:
            return {name for name, edits, _ in self.words.fits(word) if not edits}

        def alone(word: str) -> bool:
            return any(not edits for kind in (self.given, self.surnames) for _, edits, _ in kind.fits(word))

        texts, signs, places = words[:], marks[:], [*range(len(words) + 1)]
        joined = 0
        for at in reversed(starts):
            if at in (0, len(words), joined, joined - 1) or not marks[at].startswith("\n") or not _opens_with_capital(words[at - 1]):
                continue
            first, second = words[at - 1].rstrip("".join(HYPHENS)) or words[at - 1], words[at]
            # "Lis" above "ze" can look like a case form of Lis.
            if (not _opens_with_capital(second) or first.isupper() and second.isupper()) and self.words.may_open(first + second) \
                    and names(first + second) - (names(first) if alone(first) else set()):
                texts[at - 1:at + 1] = [first + second]
                del signs[at], places[at]
                joined = at
        return (texts, signs, places) if joined else None

    def _redacted(self, words: list[str], marks: list[str], rows: list[tuple[list[str], int]], searched: list[tuple[int, int, tuple]]
                  ) -> tuple[dict[int, str], dict[int, int]]:
        """Return the lines with a name of a withheld person, without that name, and the words that such names hold, each with the first word of its name.

        `searched` holds the surnames of searched people on the page.
        """
        if self.hidden is None:
            self.hidden = PeopleSearch([person for person in self.withheld or [] if person.given and person.surnames], None, hiding=True)
            self.hidden.neighbours = self.given
            self.hidden.narrow = False
        searched_here = searched
        found = self._withheld_names(words, marks, rows, searched)
        # A name in small letters is a name too, so read those words again with a capital.
        known = self.hidden.capitals
        if (capital := [known.get(word) or self._with_capital(word) for word in words]) != words:
            found += self._withheld_names(capital, marks, rows, searched := list(self._surnames(capital, marks))) + self._short_withheld(capital, marks, searched) \
                + self._short_surnames_withheld(capital, marks)
        opened, closed = self.hidden._surname_slashes(words, marks) if "/" in "".join(marks) else ((), ())
        if opened:  # Only here. A search must not find more people because of such slashes. They can also stand between people, so both ways count.
            found += self._withheld_names(words, [_without_slashes(mark, at - 1 in closed, at in opened) if "/" in mark else mark
                                                  for at, mark in enumerate(marks)], rows, searched)
        found += self._short_withheld(words, marks, searched) + self._short_surnames_withheld(words, marks)
        if not MAIDEN_MARKS.isdisjoint(words) and (inner := _maiden_words(words)):  # Read "Zofia z domu Lis" as Zofia Lis too.
            places = [at for at in range(len(words)) if at not in inner]
            texts = [words[at] for at in places]
            signs = [" " if at - 1 in inner else marks[at] for at in places]
            lines = [(parts, sum(at < word for at in places)) for parts, word in rows]
            found += [(places[start], places[end]) for start, end in
                      self._withheld_names(texts, signs, lines, list(self._surnames(texts, signs)), True) + self._short_surnames_withheld(texts, signs) + [name[:2] for name in self.hidden._short_names(texts, signs)]]
        found += self._unread_names(words, marks)
        if found:
            found = self._without_exact_names(words, marks, found, searched_here)
        spans: dict[int, int] = {}  # The first word of the name that holds a word.
        name = reached = -1
        for start, end in sorted(found):
            name = start if start > reached else name
            spans.update(dict.fromkeys(range(max(start, reached + 1), end + 1), name))
            reached = max(reached, end)
        shown = {}
        for number, (parts, word) in enumerate(rows, 1) if spans else ():
            text, open_name = "", -1
            for mark, part in zip(["", *parts[1::2]], parts[::2]):
                name = spans.get(word, -1) if part else -1
                if opened:
                    mark = _without_slashes(mark, open_name >= 0 and word - 1 in closed, name >= 0 and word in opened)
                if name < 0:
                    text += mark + part
                elif name != open_name:
                    text += mark + WITHHELD
                open_name = name
                word += bool(part)
            if WITHHELD in text:
                shown[number] = text.strip()
        return shown, spans

    def _with_capital(self, word: str) -> str:
        """Return a word in small letters with a capital if it can then stand in the name of a withheld person, as "anna" or "a." for Ana."""
        if (known := self.hidden.capitals.get(word)) is None:
            known = re.sub(r"(?<![^\W\d_])[^\W\d_]", lambda match: match[0].upper(), word)
            if known == word or word.casefold() in self.joins:
                self.hidden.capitals[word] = word
                return word
            initial = len(word) == 2 and word[1] == "." and any(_shortens((word[0],), name) for name in self.hidden.given.names)
            if not (initial or self.hidden._given_fits(known) or self.hidden.surnames.fits(known) or self.hidden.words.fits(known)):
                # "teix.ra" for Teixeira.
                known = word[0].upper() + word[1:] if ("." in word or word[-1] in "ªº°") and self.hidden._shortens_surname(word[0].upper() + word[1:]) else word
            self.hidden.capitals[word] = known
        return known

    def _withheld_names(self, words: list[str], marks: list[str], rows: list[tuple[list[str], int]], searched: list[tuple[int, int, tuple]], maiden: bool = False
                        ) -> list[tuple[int, int]]:
        """Return the first and last word of each name of a withheld person. With `maiden`, a name that fits both as well is hidden.

        A name that fits the searched people at least as well stays, also inside a longer name: Maria Lis in Anna Maria Lis.
        """
        from evidence_audit import _fold
        streams = [(words, marks, range(len(words) + 1)), self.hidden._without_wraps(words, marks, [word for _, word in rows])]
        candidates = [(texts, signs, places, first, last, name) for texts, signs, places in filter(None, streams) for ends in ({},)
                      for first, last, surnames in self.hidden._surnames(texts, signs) for name in self.hidden._names(texts, signs, first, last, surnames, ends)]
        if not candidates:
            return []
        own: dict[int, list[tuple]] = {}  # The names of searched people by their surname.
        ends: dict[tuple[int, str, frozenset[tuple[int, int]]], dict[int, int]] = {}
        for first, last, surnames in searched:
            own.setdefault(first, []).extend(self._names(words, marks, first, last, surnames, ends))
        taken: dict[int, set[int]] = {}  # The surnames of searched people whose exact name holds a word.
        holders: dict[tuple[int, int], set[int]] = {}
        for surname, names in own.items():
            for start, end, one_name, (edits, _), *_ in names:
                held = holders.setdefault((start, end), set())
                if one_name and not edits and len(held) < 2 and surname not in held:  # Two tell enough: one of them is another surname.
                    held.add(surname)
                    for place in range(start, end + 1):
                        taken.setdefault(place, set()).add(surname)

        @lru_cache(maxsize=None)
        def unlike(people: PeopleSearch, joined: bool, start: int, end: int, pairs: tuple[tuple[int, int], ...]) -> tuple[int, int]:
            return people._unlike((streams[1][0] if joined else words)[start:end + 1], pairs)

        @lru_cache(maxsize=None)
        def exactly(joined: bool, start: int, end: int, pairs: tuple[tuple[int, int], ...], theirs: tuple[tuple[int, int], ...]) -> bool:
            texts, signs = streams[1][:2] if joined else (words, marks)
            comma = next((at for at in range(start + 1, end + 1) if "," in signs[at]), start)  # "Lis, Jan" is Jan Lis.
            text = texts[comma:end + 1] + texts[start:comma]
            # "Lis Jan" is Jan Lis too, unless a living person bears that very name.
            return self._bears_exactly(pairs, text) or self._bears_exactly(pairs, text[1:] + text[:1]) and not self.hidden._bears_exactly(theirs, text)

        alike: dict[int, list[tuple]] | None = None  # The same, read in the same way as the names to hide.
        opening: set[int] | None = None  # The first word of each exact name of a searched person that begins with the given name.
        found: list[tuple[int, int]] = []
        for texts, signs, places, first, last, (start, end, _, distance, strange, pairs, whole) in candidates:
            if any(taken.get(places[place], set()) - {places[first]} for place in strange):  # In "Jan Lis Anna Wrona" two people stand side by side.
                continue
            if start + 1 < first and _spelling(_fold(texts[start])) == _spelling(_fold(texts[start + 1])):
                start, whole = start + 1, (max(start + 1, whole[0]), whole[1])  # In "Anna\nAna Lis" the second name opens another one.
            # In "KOS I LIS, Jan" only a search for names to hide reads the given name.
            in_capitals = first and end > last and _opens_with_capital(texts[first - 1]) and texts[first - 1].casefold() in self.joins
            if in_capitals and len(texts[first - 1]) < 3 and "," in signs[last + 1] and not _full_stop(texts[last + 1]):
                if opening is None:
                    opening = {start for names in own.values() for start, _, one_name, (edits, _), _, own_pairs, _ in names
                               if one_name and not edits and {name for name, *_ in self.given.fits(words[start])} & {given for given, _ in own_pairs}}
                if places[last + 1] in opening:
                    continue  # In "RUI KOS I LIS, JAN NOWAK" the given name belongs to Nowak.
            added = any(  # As Lopes in "Pilar Lopes dos Castro".
                place + 1 < first and texts[place + 1].casefold() in self.particles and not self.hidden._part_of_name(texts, place, False) for place in strange)
            read_alike = in_capitals or added or self.hidden.usual.isdisjoint(pairs)
            if read_alike and alike is None:
                self.alike, alike, ends = self.alike or PeopleSearch(self.people, self.max_edits, hiding=True), {}, {}
                self.alike.same_sex = True
                for at, until, fitting in self.alike._surnames(words, marks):
                    alike.setdefault(at, []).extend(self.alike._names(words, marks, at, until, fitting, ends))
            if added:  # In "Ana Lis\nPilar Lopes dos Lis" the other line names another person.
                at = next((at for at in range(strange[0] - 1, start, -1) if self.hidden.given.fits(texts[at])), start)
                before = next((at for at in range(at, whole[0], -1) if "\n" in signs[at]), whole[0])
                until = next((at - 1 for at in range(last + 1, whole[1] + 1) if "\n" in signs[at]), whole[1])
                start, end, whole = max(start, before), min(end, until), (before, until)
                below = next((place for place in range(at + 1, first) if "\n" in signs[place]), at)  # In "Lima, Ana\nR. Lopes dos Lima e Prata" Rui stands below.
                if texts is words and any(self._names_searched(words, marks, place, place + 1, until, True) for place in {at, below}):
                    continue  # "Rui Lopes dos Lima do Prata" holds all of Rui Lima do Prata, and only a part is Rui Lima.
            names, surname_end = (alike if read_alike else own).get(places[first], ()), places[last + 1] - 1
            if end > last and "," in signs[last + 1] and _plain(signs[first]) and any(
                    one_name and nearest <= distance and right == surname_end and left < places[first] for left, right, one_name, nearest, *_ in names):
                continue  # In "Jan Lis, Anna Wrona" the surname belongs to Jan.
            raw = start, end
            for span in dict.fromkeys((raw, whole)):  # The page can hold the whole name of a living person, and only a part of it fits a searched one.
                text = (texts is not words, *span)
                start, end = places[span[0]], places[span[1] + 1] - 1
                for left, right, one_name, nearest, unknown, own_pairs, own_whole in names:
                    if text[1:] != raw or in_capitals and nearest <= distance and own_whole[0] < start and end <= own_whole[1]:
                        left, right = own_whole
                    if (left, right) != (start, end):
                        stays = (one_name or added) and nearest <= distance and left <= start and end <= right and not (
                            start in unknown and not _known_name(words[start], self.known_given)  # In "Ana Bento Lis" Bento can open another name.
                            or left == start - 1 and _spelling(_fold(words[left])) == _spelling(_fold(words[start])))
                    else:
                        ours, theirs = (nearest, len(unknown)), (distance, len(strange))
                        stays = ours < theirs
                        if ours == theirs:
                            ours, theirs = unlike(self.alike if read_alike else self, *text, tuple(own_pairs)), unlike(self.hidden, *text, tuple(pairs))
                            # A name that fits both as well can be the living person, unless the register writes a searched one in just this way.
                            stays = ours < theirs or ours == theirs and not maiden and exactly(*text, tuple(own_pairs), tuple(pairs))
                    if stays:
                        break
                else:
                    found.append((places[whole[0]], places[whole[1] + 1] - 1))
                    break
        return found

    def _unread_names(self, words: list[str], marks: list[str]) -> list[tuple[int, int]]:
        """Return the first and last word of each name of a withheld person that is no full name, as the register writes it."""
        from evidence_audit import HIDDEN_NAME_WORDS, _fold
        if self.unread is None:
            self.unread = {}
            for name in {name for person in self.withheld or () for name in person.unread}:
                order = tuple(map(_fold, _same_letters(_word_stream([name])[0])))
                if len(order) > 1 and HIDDEN_NAME_WORDS.isdisjoint(order):
                    self.unread.setdefault(order[0], set()).add((order, "," in name))
        if not self.unread:
            return []
        folds = [_fold("".join(_same_letters([word]))) for word in words]
        return [(at, at + len(order) - 1) for at, fold in enumerate(folds) for order, comma in self.unread.get(fold, ()) if tuple(folds[at:at + len(order)]) == order
                and not any(re.search("[;:|/]" if comma else "[,;:|/]", mark) for mark in marks[at + 1:at + len(order)])]

    def _is_living_form(self, words: list[str]) -> bool:
        """Tell whether the register writes a withheld person with just these letters, and no dead one. Capitals do not count."""
        if self.letter_forms is None:
            self.letter_forms = tuple({_same_letters(_word_stream([name])[0]) for person in people or () for name in (*person.written, *person.unread)}
                                      for people in (self.withheld, [person for person in self.people if not person.private]))
        said = _same_letters(words)
        return said in self.letter_forms[0] and said not in self.letter_forms[1]

    def _without_exact_names(self, words: list[str], marks: list[str], found: list[tuple[int, int]], searched: list[tuple[int, int, tuple]]) -> list[tuple[int, int]]:
        """Take the whole name of a searched person who is dead, written exactly as in the register and with no other part of a name beside it, out of the names to hide.

        In "Ana Silva" above "Anna Silva" the first line stays. In "Ana Silva" above "Lopes" a living Ana Silva Lopes can stand.
        """
        from evidence_audit import _fold
        names: list[list[int]] = []
        for start, end in sorted(found):
            if names and start <= names[-1][1]:
                names[-1][1] = max(names[-1][1], end)
            else:
                names.append([start, end])
        maiden = set() if MAIDEN_MARKS.isdisjoint(words) else _maiden_words(words)

        def parts(at: int) -> bool:
            """Tell whether a word beside a name is no part of it, as "syn" in "syn Jan Lis" and "e" in "Ana Lima e Rui Costa"."""
            return not _opens_with_capital(words[at]) and words[at].isalpha() and words[at].casefold() not in self.particles and at not in maiden

        held = {at: number for number, (start, end) in enumerate(names) for at in range(start, end + 1)}
        exact: dict[int, set[tuple[int, int]]] = {}  # By the name to hide.
        for first, last, surnames in searched:
            after = last + 1
            if first not in held or after < len(words) and _plain(marks[after]) and not (_opens_with_capital(words[last]) and parts(after) and (
                    words[after].casefold() not in self.joins or _goes_on(words, marks, after + 1) and _known_name(words[after + 1], self.known_given) and (after + 2 in maiden or _goes_on(words, marks, after + 2)))):
                continue
            for order in {order for surname, edits, gap in surnames if not edits and not gap for person in self.families[surname] if not self.people[person].private for order in self.people[person].orders() if all(
                    word in self.joins or word in self.known_given or word in self.people[person].surnames or word in self.people[person].second for word in order)}:
                start = last + 1 - len(order)
                if start >= 0 and not (start and _plain(marks[start]) and not (_opens_with_capital(words[start]) and parts(start - 1))) and all(map(_plain, marks[start + 1:last + 1])) and tuple(_fold(word.translate(APOSTROPHES)) for word in words[start:last + 1]) == order \
                        and not self._is_living_form(words[start:last + 1]):
                    exact.setdefault(held[first], set()).add((start, last))

        cut: dict[int, list[tuple[int, int]]] = {}
        for number, spans in exact.items():
            start, end = names[number]
            rest = []
            for first, last in sorted(spans):
                rest.append((start, first - 1))
                start = last + 1
            rest = [(left, right) for left, right in (*rest, (start, end)) if left <= right]
            if all(self._holds_two_names(words[left:right + 1]) for left, right in rest):
                cut[number] = rest
        return [span for number, (start, end) in enumerate(names) for span in cut.get(number, [(start, end)])]

    def _bears_exactly(self, pairs: Iterable[tuple[int, int]], words: list[str]) -> bool:
        """Tell whether the register writes a person with such a first name and surname in just this way, in the same order. Words that are none of the names do not count."""
        from evidence_audit import _fold
        said = [_fold(word.strip(".,;:()[]").translate(APOSTROPHES)) for word in words if word.casefold() not in self.joins]
        for person in {person for pair in pairs for person in self.pairs.get(pair, ())}:
            for form in self.people[person].forms:
                if any(_spelling(word) == _spelling(name) or _word_distance(name, word) <= default_edits(name) for word in said if word not in form for name in form):
                    continue
                held = [word for word in said if word in form]
                if any([word for word in order if word in held] == held for order in self.people[person].orders()):
                    return True
        return False

    def _bearers(self, word: str, surname: str) -> set[int]:
        """Return the people with this surname, in its exact spelling, whose first name the word shortens or gives exactly."""
        surnames = [name for name, edits, gap in self.surnames.fits(surname) if not edits and not gap]
        if not surnames:
            return set()
        if (given := self.short.get(word)) is None:
            parts = _short_form(word)
            given = self.short[word] = [n for n, name in enumerate(self.given.names) if _shortens(parts, name)] if parts else []
        return {person for name in given for other in surnames if not self.narrow or (name, other) not in self.late for person in self.pairs.get((name, other), ())}

    def _bears(self, people: set[int], word: str) -> set[int]:
        """Return those of these people whose names hold the word."""
        from evidence_audit import _fold
        fold = _fold(word.strip(".()[]"))
        return {person for person in people if any(fold in form for form in self.people[person].forms)}

    def _bear_all(self, people: set[int], words: list[str]) -> set[int]:
        """Return those of these people whose names hold each word, or a name that a short form fits. A name counts once."""
        from evidence_audit import _fold
        held = [(_fold(word.strip(".()[]")), _short_form(word)) for word in words if word.casefold() not in self.joins]

        def bears(form: frozenset[str]) -> bool:
            rest, short = set(form), []
            for word, parts in held:
                if word in rest:
                    rest.remove(word)
                elif parts:
                    short.append(parts)
                else:
                    return False
            for parts in sorted(short, key=lambda parts: -len("".join(parts))):
                if not (name := next((name for name in sorted(rest) if _shortens(parts, name)), "")):
                    return False
                rest.remove(name)
            return True

        return {person for person in people if any(map(bears, self.people[person].forms))}

    def _namesakes(self, names: Iterable[int]) -> set[int]:
        """Return the people who bear one of these first names."""
        if self.namesakes is None:
            self.namesakes = {}
            for (name, surname), people in self.pairs.items():
                if not self.narrow or (name, surname) not in self.late:
                    self.namesakes.setdefault(name, set()).update(people)
        return set().union(*(self.namesakes.get(name, ()) for name in names))

    def _ends_searched(self, words: list[str], marks: list[str], first: int) -> bool:
        """Tell whether the surname before an initial ends the full name of a searched person, as in "Rui Lima e Prata, A."."""
        last = first
        while last + 1 < len(words) and _plain(marks[last + 1]) and not _short_form(words[last + 1]):
            last += 1
        for at in range(first - 1, max(first - 10, -1), -1):
            if not _plain(marks[at + 1]) or not _opens_with_capital(words[at]) and words[at].casefold() not in self.joins:
                return False
            if (names := [name for name, edits, gap in self.given.fits(words[at]) if not edits and not gap]) and words[at + 1].casefold() not in self.joins - self.particles:
                return bool(self._bear_all(self._namesakes(names), words[at:last + 1]))
        return False

    def _names_searched(self, words: list[str], marks: list[str], given: int, first: int, last: int, added: bool) -> bool:
        """Tell whether the words are a better fit for one searched person, whose name goes on behind them, as "H. Lima" in "H. Lima e Prata".

        With `added`, the withheld people do not bear one of the words. A searched person who bears them all has the better fit too.
        """
        parts = _short_form(words[given])
        names = {n for n, edits, gap in self.given.fits(words[given]) if not edits and not gap}
        names.update(n for n, name in enumerate(self.given.names) if parts and _shortens(parts, name))
        people, unknown = self._namesakes(names), 0
        for place in range(first, last + 1) if people else ():
            if words[place].casefold() not in self.joins and not _short_form(words[place]):
                if same := self._bears(people, words[place]):
                    people = same
                else:
                    unknown += 1
        if not people or unknown > added:
            return False
        if added and not unknown:
            return True
        at = last + 1
        while at < len(words) and _plain(marks[at]) and (words[at].casefold() in self.joins or words[at].islower() and self._bears(people, words[at])):  # As "en" in "Berg en Bakker".
            at += 1
        return at < len(words) and _plain(marks[at]) and _opens_with_capital(words[at]) and bool(self._bears(people, words[at]))

    def _short_names(self, words: list[str], marks: list[str], added: bool = False) -> Iterator[tuple[int, int, set[int]]]:
        """Yield the first and last word of each name with a shortened first name, as "B. Noronha e Sequeira", "Ant.o Prata" or "Prata, A.", and its people.

        With `added`, one surname that these people do not bear can stand inside, as Lopes in "P. Lopes dos Castro".
        """
        def follows(at: int) -> bool:  # A line can end inside a name.
            return at < len(words) and not marks[at].strip() and marks[at].count("\n") < 2

        for at, word in enumerate(words):
            if not (parts := _short_form(word)):
                continue
            last, people, seen = at, set(), set()  # A name holds a surname once.
            unknown = crossed = False
            for place in range(at + 1, min(at + self.reach + 1, len(words))):
                low = words[place].casefold()
                if not follows(place) or people and "\n" in marks[place] and low not in self.joins and words[place - 1].casefold() not in self.joins:
                    break
                crossed = crossed or "\n" in marks[place] and bool(_short_form(words[place]) or _known_name(words[place], self.known_given))
                if low in self.joins:
                    if (place == at + 1 or unknown and not people) and low not in self.particles:
                        break  # In "Costa, B. e Sequeira" the "e" parts two people.
                    continue
                if people:
                    if low in seen or not _opens_with_capital(words[place]) or not (same := self._bears(people, words[place])):
                        break
                    people, last = same, place
                    seen.add(low)
                elif found := self._bearers(word, words[place]):
                    people, last = found, place
                    seen.add(low)
                elif unknown or not _opens_with_capital(words[place]):
                    break
                elif not (_short_form(words[place]) or _known_name(words[place], self.known_given) or _known_name(words[place], self.borne)):
                    if not added or "\n" in marks[place]:
                        break
                    unknown = True
                if people and _full_stop(words[place]):
                    break
            if crossed:  # In "H.\nL. Lis" two people can stand.
                people = self._bear_all(people, words[at:last + 1])
            if people:
                yield at, last, people
            # "Prata, A." In "Ana Prata, A. Costa" the surname belongs to Ana and the initial to Costa.
            first = at - 1
            if first < 0 or marks[at].strip() not in ("", ",") or marks[at].count("\n") > 1 or _full_stop(words[first]) or not (people := self._bearers(word, words[first])):
                continue
            last = at
            while follows(last + 1) and "\n" not in marks[last + 1] and len(_short_form(words[last + 1])) == 1 and len(words[last + 1].strip(".")) == 1 and last - at < 4:
                last += 1
            if marks[at] == "\n":  # In "Ana Prata\nB. Lima" two people can stand.
                start, end = first, last + 1
                while start and _plain(marks[start]) and (_opens_with_capital(words[start - 1]) or words[start - 1].casefold() in self.joins):
                    start -= 1
                alone = sum(map(_opens_with_capital, words[start:at])) == 1  # In "Prata\nB.\nLima" the "B." can belong to Lima.
                while end < len(words) and (_plain(marks[end]) or alone and end == last + 1 and marks[end] == "\n") and _opens_with_capital(words[end]):
                    end += 1
                if not (people := self._bear_all(people, words[start:end])):
                    continue
            if last + 1 < len(words) and _plain(marks[last + 1]) and (
                    words[last + 1].casefold() in self.particles or _opens_with_capital(words[last + 1]) and not _known_name(words[last + 1], self.known_given)
                    and not any(kind.fits(words[last + 1]) for kind in (self.given, self.neighbours))):
                continue
            place, seen = first - 1, {words[first].casefold()}
            while place >= 0 and first - place < self.reach and _plain(marks[place + 1]) and not _full_stop(words[place]):
                if words[place].casefold() in self.particles:
                    first = place
                elif words[place].casefold() not in self.joins:
                    if words[place].casefold() in seen or not _opens_with_capital(words[place]) or _short_form(words[place]) or _known_name(words[place], self.known_given) or not (same := self._bears(people, words[place])):
                        break
                    people, first = same, place
                    seen.add(words[place].casefold())
                place -= 1
            # In "Ana e Sequeira, B." the "e" parts two people.
            apart = any(word.casefold() in self.joins - self.particles for word in words[place + 1:first])
            if apart or not (place >= 0 and _plain(marks[place + 1]) and (_short_form(words[place]) or _known_name(words[place], self.known_given) or self.given.fits(words[place]))):
                yield first, last, people

    def _form_names(self, words: list[str], marks: list[str]) -> Iterator[tuple[list[tuple[int, int]], set[int], list[tuple[int, int]]]]:
        """Yield the first and last words of both parts of a name between labels, as in "Apelido: Sequeira Nome: Bento", its people, and both parts to their ends."""
        labels: dict[int, tuple[int, bool | None]] = {}  # By the first word of a label: the word behind it, and whether a first name follows. "Name" can mean both.
        for after in (at for at in range(1, len(words)) if marks[at].strip().startswith(":")):
            for size in (3, 2, 1):
                text = " ".join(words[max(after - size, 0):after]).casefold().replace("’", "'")
                if after >= size and (text in GIVEN_LABELS or text in SURNAME_LABELS or text == "name"):
                    labels[after - size] = after, None if text == "name" else text in GIVEN_LABELS
                    break
        fields = []  # The first and last word of each part, whether it is a first name, and the word behind it.
        for label, (start, given) in labels.items():
            end = start
            while end < min(start + 8, len(words)) and end not in labels and (end == start or not marks[end].strip() and "\n" not in marks[end]) \
                    and (_opens_with_capital(words[end]) or words[end].casefold() in (self.joins if given is False else self.particles)) \
                    and not (end > start and given is False and any(kind.fits(words[end]) for kind in (self.given, self.neighbours))) and not (end + 1 < len(words) and marks[end + 1].strip().startswith(":")):
                end += 1
            fields.append((start, end - 1, given, label))
        at = 0
        while at + 1 < len(fields):
            one, other = fields[at], fields[at + 1]
            at += 1
            if one[2] is None and other[2] is not None:  # "Name: Mary Surname: Hart", but "Name: Hart Vorname: Mary".
                one = (*one[:2], not other[2], one[3])
            elif other[2] is None and one[2] is not None:
                other = (*other[:2], not one[2], other[3])
            if one[2] == other[2] or min(one[1] - one[0], other[1] - other[0]) < 0 or any(map(_opens_with_capital, words[one[1] + 1:other[3]])) or other[3] - one[1] > 3:
                continue
            at += 1  # In "Nome: Rui Apelido: Costa Nome: Ana" Costa belongs to Rui.
            (start, end, *_), (first, last, *_) = (one, other) if one[2] else (other, one)
            full = {name for name, edits, gap in self.given.fits(words[start]) if not edits and not gap}
            people, seen, whole = set(), set(), [(start, end), (first, last)]
            for place in range(first, last + 1):
                # In "Nazwisko: Lis i Wrona Ewa" another person can follow the "i".
                if place > first and words[place - 1].casefold() in self.joins - self.particles and (words[place].casefold() in seen or not self._bears(people, words[place])):
                    last = place - 2
                    break
                seen.add(words[place].casefold())
                people |= self._bearers(words[start], words[place]) | {person for surname, edits, gap in self.surnames.fits(words[place]) if not edits and not gap
                                                                       for name in full for person in self.pairs.get((name, surname), ())}
            if people:
                yield [(start, end), (first, last)], people, whole

    def _short_withheld(self, words: list[str], marks: list[str], searched: list[tuple[int, int, tuple]]) -> list[tuple[int, int]]:
        """Return the first and last word of each name of a withheld person with a short first name or between labels of a form.

        A name that fits a searched person in all its words stays.
        """
        bearers: dict[tuple[int, int], set[int]] = {}
        short: dict[tuple[int, int], bool] = {}  # Whether a surname that the living do not bear stands inside.
        for added in (False, True) if _may_shorten(words) else ():
            for start, end, people in self.hidden._short_names(words, marks, added):
                if short.setdefault((start, end), added) == added and end > start + 1:
                    bearers[start, end] = people
        forms = list(self.hidden._form_names(words, marks)) if any(":" in mark for mark in marks) else []
        if not short and not forms:
            return []
        own = {added: {(start, end) for start, end, people in self._short_names(words, marks, added) if (start, end) not in bearers
                       or not self.hidden._bear_all(bearers[start, end], words[start:end + 1]) or self._bear_all(people, words[start:end + 1])} for added in set(short.values())}
        taken: set[int] = set()
        ends: dict[tuple[int, str, frozenset[tuple[int, int]]], dict[int, int]] = {}
        for first, last, surnames in searched if short else ():
            for start, end, one_name, (edits, _), *_ in self._names(words, marks, first, last, surnames, ends):
                # The next row can begin with a first name, and in "P. Lopes dos Castro, Rui Castro" the first surname is not Rui's.
                one_name = one_name or all(_plain(marks[at]) and (_opens_with_capital(words[at]) or words[at].casefold() in self.particles) for at in range(start + 1, last + 1))
                until = end + 1
                while until < len(words) and _plain(marks[until]) and words[until].casefold() in self.particles:  # As "de" in "P. de Castro, Rui de Castro".
                    until += 1
                until += until < len(words) and _plain(marks[until])
                if one_name and not edits and not any("\n" in marks[at] for at in range(last + 1, end + 1)) and not any(
                        words[at].casefold() == words[first].casefold() for at in range(last + 1, until)):
                    taken.update(range(start, end + 1))
        found = [(start, end) for (start, end), added in short.items() if taken.isdisjoint(range(start, end + 1))
                 and not any(left <= start and end <= right for left, right in own[added]) and not self._names_searched(words, marks, start, start + 1, end, added)
                 and (_short_form(words[start]) or not self._ends_searched(words, marks, start))]
        same = {tuple(whole): (people, spans) for spans, people, whole in self._form_names(words, marks)} if forms else {}
        for spans, _, whole in forms:
            people, mine = same.get(tuple(whole), (set(), []))
            # The searched person must bear each word that would be hidden, and no shorter part of the name.
            if (not people or any(one[1] < other[1] for one, other in zip(mine, spans)) or not all(
                    self._bears(people, words[at]) for start, end in spans for at in range(start, end + 1)
                    if words[at].casefold() not in self.joins and not _short_form(words[at]))) and not self._names_searched(words, marks, spans[0][0], *spans[1], False):
                found += spans
        return found

    def _may_name_living(self, words: list[str], rows: list[tuple[list[str], int]], own: set[int]) -> bool:
        """Tell whether lines hold more of a withheld name than the surnames at `own`, as "P. Vries y Molen" or "Berg: Grietje". No other check hides these."""
        from evidence_audit import _fold
        start, end = max(0, rows[0][1] - 1), rows[-1][1] + len(rows[-1][0]) + 1
        words = [*words[:start], *map(self._with_capital, words[start:end]), *words[end:]]
        surnames = {name for at in own for name, *_ in self.hidden.surnames.fits(words[at])}
        middle = any(self.hidden.words.fits(words[at]) and not self.hidden.surnames.fits(words[at]) for at in own)  # Dudek in "Piotr Dudek Lis Sowa".
        # In "Jan -\nMazur" the dash joins both names to one word.
        for word in (word for at in own if (word := _fold(words[at])) and not any(word == _fold(self.hidden.surnames.names[name]) for name, *_ in self.hidden.surnames.fits(words[at]))):
            if any(word.startswith(_fold(self.hidden.given.names[name])) and word.endswith(_fold(self.hidden.surnames.names[surname])) for name, surname in self.hidden.pairs):
                return True
        # A first name alone can belong to the surname at the end of the line above or at the start of the next one.
        around = rows[0][1] - 1, rows[-1][1] + sum(map(bool, rows[-1][0][::2]))
        surnames |= {name for at in around if 0 <= at < len(words) for name, *_ in self.hidden.surnames.fits(words[at])}
        for parts, start in rows:
            for at in range(start, min(start + sum(map(bool, parts[::2])), len(words))):
                if at in own or not _opens_with_capital(words[at]):
                    continue
                given = [name for name, *_ in self.hidden.given.fits(words[at])]
                if "." in words[at] or words[at][-1] in "ªº°":  # Also a title such as "Ks." can be a first name.
                    given += [n for n, name in enumerate(self.hidden.given.names) if _can_shorten(words[at], name)]
                if (middle if given else self.hidden.words.fits(words[at])) or self.hidden.surnames.fits(words[at]) or any(
                        (name, surname) in self.hidden.pairs for name in given for surname in surnames):
                    return True
        return False

    def _group(self, surnames: tuple[int, ...]) -> int:
        """Return the number of the first of these surnames together with the people who bear one of them."""
        if (known := self.bearers.get(surnames)) is None:
            people = tuple(sorted(set().union(*(self.families[surname] for surname in surnames))))
            known = self.bearers[surnames] = self.groups.setdefault((surnames[0], people), len(self.groups))
            self.members[known] = frozenset(people)
        return known

    def page(self, path: Path, lines: list[list[str]], image: str) -> bool:
        """Keep the hits of one page. Tell whether it holds a full name."""
        import evidence_audit as audit
        full: dict[int, dict[tuple[int, int], tuple]] = {}
        weak: dict[int, dict[tuple[int, int], tuple]] = {}
        readings = _readings(lines)
        streams, located = [], []
        certain: set[tuple[int, tuple[int, int], int]] = set()  # The person, place and reading of each exact full name in one piece.
        spots: dict[tuple[int, tuple[int, int], int], list[int]] = {}  # The words of a surname alone by its group, place and reading.
        spot_groups: dict[tuple[int, int], list[int]] = {}  # The groups of a surname alone by its reading and word.
        missed: list[tuple[int, int, int, tuple]] = []  # The surnames by their reading that stand in no hit.
        redacted: dict[int, tuple[dict[int, str], dict[int, int]]] = {}
        clipped: dict[int, dict[tuple[int, int], tuple]] = {}
        every: dict[tuple[int, int, tuple[int, int]], list[tuple]] = {}  # All hits of a person in one place, because the best one can be the name of a living person.
        for reading, text in enumerate(readings):
            words, marks, places, rows = _word_stream(text)
            located.append(places)
            streams.append((words, marks, rows, list(self._surnames(words, marks))))
            for first, last, surnames in streams[-1][3]:
                named = False
                for at, between in self._beside(words, marks, first, last):
                    place = (min(places[at][0], places[first][0]), max(places[at][1], places[last][1]))
                    fits = self._fits(words[at], words[first], surnames) or self.small.get(words[at], True) and self._with_small_letters(words, marks, at, first, surnames) or ()
                    nearest = min(fits)[0] if fits else 0
                    for edits, gap, person in fits:
                        if edits == nearest:  # The exact name of one person is no misreading of another one.
                            own = next(filter(None, [self.own.get((person, name)) for name, _, _ in surnames]), "")
                            strange = between
                            if between and (second := self.people[person].second) and all(
                                    audit._fold(word) in second for word in words[at + 1:first] if word.casefold() not in self.particles):
                                strange = 0  # Her own second name is no other word.
                            elif between > 2 and not any(map(self.middle.fits, words[at + 1:first])):
                                continue  # Only her own second name lets a name be that long.
                            if strange and any("\n" in marks[n] for n in range(at + 1, first + 1)) and _goes_on(words, marks, last + 1) and any(
                                    not any(audit._fold(word) in form for form in self.people[person].forms) for word in words[at + 1:first] if word.casefold() not in self.joins):
                                continue  # In "Ana\nEva Lima Lopes" the next line names another person.
                            if strange and self.withheld:
                                if reading not in redacted:
                                    redacted[reading] = self._redacted(*streams[reading])
                                hidden_from = redacted[reading][1].get(first, at)
                                if at < hidden_from < first and not _known_name(words[hidden_from], self.known_given):
                                    continue  # The words behind the first name are the name of a withheld person.
                            named = True
                            middle = self._middle_rank(person, words, marks, at, first, last)
                            lacking = 4 * (self._lacking(person, words, marks, at, first, last) if person in self.sets else 0) + middle
                            hit = (edits, gap, last > first, strange if middle or not self.middles[person] else 0, reading, lacking, at, own, (min(at, first), max(at, last)))
                            found = full.setdefault(person, {})
                            if (kept := found.get(place)) is None or (lacking, hit) < (kept[5], kept):
                                found[place] = hit
                            if self.withheld:
                                every.setdefault((id(full), person, place), []).append(hit)
                            if not edits and not gap and all(_opens_with_capital(word) or word.casefold() in self.particles for word in words[at + 1:first]):
                                certain.add((person, place, reading))
                alone = []
                if not named and first == last and _opens_with_capital(words[first]):
                    alone = [surname for surname, edits, gap in surnames if surname in self.alone and not edits and not gap]
                    # Nowakowo is a village.
                    if alone and (not words[first].endswith(("owo", "ewo")) or self.surnames.names[alone[0]].endswith(("owo", "ewo"))):
                        group = self._group(tuple(alone))
                        weak.setdefault(group, {}).setdefault(places[first], (0, False, False, 0, reading))
                        spots.setdefault((group, places[first], reading), []).append(first)
                        spot_groups.setdefault((reading, first), []).append(group)
                    else:
                        alone = []
                if not named and not alone:
                    missed.append((reading, first, last, surnames))
            may_shorten = _may_shorten(words)
            for given, at, edits, people in self._short_surnames(words, marks, True) if may_shorten else ():
                start, end = min(given, at), max(given, at)
                for person in people:
                    hit = (edits, False, False, 0, reading, 0, start, end)
                    found = clipped.setdefault(person, {})
                    place = (places[start][0], places[end][1])
                    found[place] = min(hit, found.get(place, hit))
                    every.setdefault((id(clipped), person, place), []).append(hit)
            for start, end, people in self._short_names(words, marks) if weak and may_shorten else ():
                for at in range(start, end + 1):
                    for group in spot_groups.get((reading, at), ()):
                        if not people.isdisjoint(self.members[group]):
                            weak[group][places[at]] = (0, False, False, SHORT_FORM, reading)
        for group, found in weak.items():
            if any(hit[3] == SHORT_FORM for hit in found.values()):  # A line with the first name in full, as in "Nome: Ana Apelido: Lis", stays the best one.
                plain = {place: (0, False, False, 0, hit[4]) for place, hit in found.items()}
                (first, last), hit = _best_places(plain)[0]
                words, _, rows, _ = streams[hit[4]]
                given = {name for person in self.members[group] for name in self.people[person].given.values()}
                until = rows[last][1] + 1 if last < len(rows) else len(words)
                if any(self.given.names[name] in given and not edits and not gap for word in words[rows[first - 1][1]:until] for name, edits, gap in self.given.fits(word)):
                    weak[group] = plain
        if len(readings) > 1:  # Another reading of the line can hold the full name.
            complete = {place for found in full.values() for place in found}
            weak = {group: rest for group, found in weak.items() if (rest := {place: hit for place, hit in found.items() if place not in complete})}
        for person in clipped.keys() & full.keys():
            del clipped[person]
        near = self._near_people(streams, located, missed, full.keys() | {person for group in weak for person in self.members[group]})
        for reading in {hit[4] for kept in (full, weak, near, clipped) for found in kept.values() for hit in found.values()} - redacted.keys() \
                if self.withheld else ():
            redacted[reading] = self._redacted(*streams[reading])
        owners: dict[int, int] = {}  # The person whose hit became a surname alone.
        back: set[tuple[int, int]] = set()  # The list and the number of each name that can only be the one of a withheld person here.
        for kept in (full, near, clipped) if redacted else ():
            for person, found in list(kept.items()):
                # The name of a living person is no hit for somebody else, and must not take the place of one.
                names = {place: [(hit[4], redacted[hit[4]][1].get(at, -1)) for at in (hit[6:8] if kept is clipped else hit[8])] for place, hit in found.items()}
                if hidden := {first for first, last in names.values() if first == last and first[1] >= 0}:
                    for place in [place for place in found if not hidden.isdisjoint(names[place])]:
                        if free := [hit for hit in every.get((id(kept), person, place), ()) if hit[4] in redacted and redacted[hit[4]][1].keys().isdisjoint(hit[6:8] if kept is clipped else hit[8])]:
                            found[place] = min(free, key=lambda hit: (hit[5], hit))
                            names[place] = []
                    if rest := {place: hit for place, hit in found.items() if hidden.isdisjoint(names[place])}:
                        kept[person] = rest
                    elif kept is not full or any(self._reads_plainly(person, streams[hit[4]], *hit[6:9]) for hit in found.values()):
                        back.add((id(kept), person))
                    else:  # The surname alone keeps the page.
                        del full[person]
                        for place, hit in found.items():
                            words, at = streams[hit[4]][0], hit[6]
                            first = next(n for n in hit[8] if n != at)
                            if alone := tuple(surname for surname, edits, gap in self.surnames.fits(words[first]) if surname in self.alone and not edits and not gap):
                                group, lines_held = self._group(alone), located[hit[4]][first]
                                owners[group] = person
                                weak.setdefault(group, {}).setdefault(lines_held, (0, False, False, 0, hit[4]))
                                spots.setdefault((group, lines_held, hit[4]), []).append(first)
        shown = [(person, *place, hit[4]) for person, found in full.items() for place, hit in _best_places(found) if (person, place, hit[4]) in certain]
        for group, found in list(weak.items()) if shown or redacted else ():
            # A line that stands under the full name is not shown again, and the hidden name of a living person is no lead beside another one.
            plain = sorted(((place, (0, False, False, 0, hit[4])) for place, hit in found.items()), key=lambda item: item[::-1])
            lines_shown = [(first, last, reading) for person, first, last, reading in shown if person in self.members[group]]
            listed = {place for place, hit in found.items() if any(first <= place[0] and place[1] <= last and reading == hit[4] for first, last, reading in lines_shown)}
            rest = {place: hit for place, hit in found.items() if place not in listed and (
                hit[4] not in redacted or any(word not in redacted[hit[4]][1] for word in spots[group, place, hit[4]]))}
            if rest:
                best, hit = _best_places(rest)[0]
                if best == plain[0][0] or not redacted or not (
                        any(number in redacted[hit[4]][0] for number in range(best[0], best[1] + 1))
                        or self._may_name_living(streams[hit[4]][0], streams[hit[4]][2][best[0] - 1:best[1]], set(spots[group, best, hit[4]]))):
                    weak[group] = rest
                else:
                    weak[group] = dict(plain)
            elif len(listed) == len(found):
                del weak[group]
            else:
                weak[group] = dict(plain)
                back.add((id(weak), group))
        named = {person: found for person, found in full.items() if (id(full), person) not in back} if back else full
        lone = self._lone_names(named, streams, located, redacted) if self.children else {}
        for kept, hits in ((self.full, full), (self.weak, weak), (self.near, near), (self.clipped, clipped), (self.lone, lone)):
            for number, found in hits.items():
                ways = []
                for place, hit in _best_places(found):
                    hidden = redacted[hit[4]][0] if redacted else {}
                    raws = [(n, raw) for n, raw in enumerate(readings[hit[4]][place[0] - 1:place[1]], place[0]) if raw]
                    ways.append((hit[:4], path, image, " | ".join(hidden.get(n) or _written(raw).strip() for n, raw in raws),
                                 any(isinstance(raw, Expanded) for _, raw in raws), place, len(found) - 1, hit[4:], hit[5] if len(hit) > 5 else 0))
                if kept is self.clipped:
                    words, (reading, start, end) = streams[ways[0][7][0]][0], (ways[0][7][0], *ways[0][7][2:4])
                    spans = redacted[reading][1] if redacted else {}
                    ways = ways[0], WITHHELD if any(at in spans for at in range(start, end + 1)) else " ".join(words[start:end + 1]).strip("()[],;:\"'„“”«»")
                elif kept is self.lone:
                    ways = ways[0], [parent for parent in sorted(full) if number in self.children.get(parent, ())]
                if (id(hits), number) in back:
                    self.back.append((kept, number, path, ways, owners.get(number) if hits is weak else None))
                else:
                    kept.setdefault(number, []).append(ways)
        return bool(named)

    def _reads_plainly(self, person: int, stream: tuple, at: int, _: str, ends: tuple[int, int]) -> bool:
        """Tell whether a hit needs no old spelling between the names, no first name in small letters and no first word left out."""
        from evidence_audit import _fold
        words, marks = stream[:2]
        first, last = (ends[0], at - 1) if at == ends[1] else (ends[1], ends[1])
        return _opens_with_capital(words[at]) and _fold(words[at]) not in self.people[person].behind and any(place == at for place, _ in self._beside(words, marks, first, last, True))

    def _lone_names(self, full: dict[int, dict[tuple[int, int], tuple]], streams: list[tuple], located: list[list[tuple[int, int]]], redacted: dict[int, tuple[dict[int, str], dict[int, int]]]
                    ) -> dict[int, dict[tuple[int, int], tuple]]:
        """Return the line with the first name alone of each child without a full name whose parent the page names, the one nearest to the parent."""
        found: dict[int, dict[tuple[int, int], tuple]] = {}
        for parent in full.keys() & self.children.keys():
            (line, _), hit = _best_places(full[parent])[0]
            reading = hit[4]
            words, marks = streams[reading][:2]
            taken = set()
            for hits in full.values():
                names = [hit[8] for hit in hits.values() if hit[4] == reading]
                taken.update(at for start, end in names if not any(start <= one and other <= end and (one, other) != (start, end) for one, other in names) for at in range(start, end + 1))
            taken.update(redacted[reading][1] if redacted else ())
            for child in self.children[parent]:
                if child not in full and child not in found:
                    alone = list(self._stands_alone(child, words, marks, taken))
                    if alone:
                        at = min(alone, key=lambda at: (abs(located[reading][at][0] - line), at))
                        found[child] = {located[reading][at]: (0, False, False, 0, reading)}
        return found

    def _near_people(self, streams: list[tuple], located: list[list[tuple[int, int]]], missed: list[tuple[int, int, int, tuple]], listed: Container[int]) -> dict[int, dict[tuple[int, int], tuple]]:
        """Return the places that come near the full name of a person whom no other list of the page names, so that no near line is lost.

        The first name can be the one of the other sex, and a second first name can stand without the surname.
        """
        near: dict[int, dict[tuple[int, int], tuple]] = {}
        looks = [(self, range(len(self.people)), missed)]
        if self.by_second:
            search, numbers = self.by_second
            looks.append((search, numbers, ((reading, *spot) for reading, stream in enumerate(streams) for spot in search._surnames(*stream[:2]))))
        for search, numbers, spots in looks:
            for reading, first, last, surnames in spots:
                words, marks = streams[reading][:2]
                places = located[reading]
                for at, between in self._beside(words, marks, first, last):
                    for edits, gap, person in search._fits(words[at], words[first], surnames, True):
                        if numbers[person] not in listed:
                            place = min(places[at][0], places[first][0]), max(places[at][1], places[last][1])
                            hit = (edits, gap, last > first, between, reading, 0, at, "", (min(at, first), max(at, last)))
                            found = near.setdefault(numbers[person], {})
                            found[place] = min(hit, found.get(place, hit))
        return near

    def _ranked(self, pages: list[list[tuple]], new_first: bool = False) -> tuple[list[tuple], dict[str, tuple[int, int]]]:
        """Return the best hit of each page, best page first, and the loose lines that stand on many pages, with edits and page count.

        Such a line is a signature or printed text. A page counts by its other hits, and comes last without one.
        With `new_first`, a page that the artifact register names stands below the others.
        """
        counts = Counter(line for ways in pages for line in {way[3] for way in ways if way[0][0]})
        common = {line for line, count in counts.items() if count >= COMMON_PAGES}
        best = [next(((False, *way) for way in ways if way[3] not in common), (True, *ways[0])) if ways[0][0][0] else (False, *ways[0]) for ways in pages]
        edits = {way[3]: way[0][0] for ways in pages for way in reversed(ways) if way[3] in common and way[0][0]} if common else {}
        return sorted(best, key=lambda entry: (bool(new_first and self.saved and self.saved(entry[2])), entry[0], entry[-1], entry[1])), {line: (edits[line], counts[line]) for line in sorted(common, key=lambda line: (-counts[line], line))}

    def _heading(self, person: Person) -> str:
        """Return the name of a person as the register writes it, or the first name and a surname if it holds the name of a withheld person."""
        for name in (person.name, person.short_name) if self.withheld else ():
            words, marks, _, rows = _word_stream([name])
            if not (hidden := self._redacted(words, marks, rows, list(self._surnames(words, marks)))[0]):
                return name
        return " ".join(hidden.values()) if self.withheld else person.name

    def report(self, top: int, places: dict[Path, list[int]] | None) -> dict:
        """List the best pages for each person, then for each surname alone. With `places`, add line numbers."""
        def matches(entries: list[tuple], several: bool = False) -> list[dict]:
            shown = []
            for repeated, (edits, gap, joined, between), path, image, text, expanded, (first, last), others, spot, lacking in entries[:top]:
                match = Match({"page": path.stem, "source_file": str(path), **({"image_file": image} if image else {}), "edits": edits, "line": text})
                match.spot = spot[0], *spot[2:4]
                match.update({key: value for key, value in (("whole_name", several and not lacking), ("without_front_word", several and lacking % 4 == 3), ("words_between", max(between, 0)), ("possible_short_form", between == SHORT_FORM), ("joined_without_hyphen", joined), ("gap_in_reading", gap),
                                                            ("from_expansion", expanded), ("on_repeated_line", repeated), ("other_matching_lines", others)) if value})
                if places is not None:
                    match["transcription_lines"] = list(dict.fromkeys((first, last)))
                    if path in places and (own := [places[path][number - 1] for number in match["transcription_lines"]]) != match["transcription_lines"]:
                        match["file_lines"] = own
                if saved := self.saved and self.saved(path):
                    match["saved_as"] = saved
                shown.append(match)
            return shown

        def leads(kept: dict[int, list[tuple]], key: str, rank: Callable[[tuple], object], value: Callable[[object], object]) -> list[dict]:
            found = []
            for n in sorted(kept):
                pages = sorted(kept[n], key=rank)
                shown = matches([(False, *way) for way, _ in pages])
                for match, (_, more) in zip(shown, pages):
                    match[key] = value(more)
                found.append({"person_id": self.people[n].key, "name": self._heading(self.people[n]), "pages_matched": len(pages), "matches": shown})
            return found

        # Such a page takes no place among the others. It is listed only for a name without another page.
        alone = {(id(kept), n) for kept, n, _, _, owner in self.back if n not in kept and (kept is self.full or kept is self.weak and owner not in self.full)}
        for kept, n, _, ways, _ in self.back:
            if (id(kept), n) in alone:
                kept.setdefault(n, []).append(ways)
        withheld = len({path for kept, n, path, *_ in self.back if (id(kept), n) not in alone})
        ranked = {n: self._ranked(self.full[n], True) for n in sorted(self.full)}
        several = self._several_people({n: entries for n, (entries, _) in ranked.items()})
        clipped = leads(self.clipped, "short_form", lambda page: page[0][0], lambda form: form)
        lone = leads({n: pages for n, pages in self.lone.items() if n not in self.full}, "parent_ids", lambda page: -len(page[1]), lambda parents: [self.people[n].key for n in parents])
        near = {n: self._ranked(self.near[n])[0] for n in sorted(self.near)}
        return {
            "people": [{"person_id": self.people[n].key, "name": self._heading(self.people[n]), "pages_matched": len(entries), "matches": matches(entries, n in self.sets or bool(self.middles.get(n)))}
                       for n, (entries, _) in ranked.items()],
            "surname_only": [{"surname": self.surnames.names[surname], "person_ids": [self.people[member].key for member in members],
                              "pages_matched": len(self.weak[n]), "matches": matches(self._ranked(self.weak[n])[0])}
                             for (surname, members), n in sorted(self.groups.items()) if n in self.weak],
            "repeated_lines": [{"person_id": self.people[n].key, "line": line, "edits": edits, "pages": pages}
                               for n, (_, common) in ranked.items() for line, (edits, pages) in common.items()],
            "people_without_match": [person.key for n, person in enumerate(self.people) if n not in self.full],
            **({"nearest_spellings": [{"person_id": self.people[n].key, "name": self._heading(self.people[n]), "pages_matched": len(entries), "matches": matches(entries)}
                               for n, entries in near.items()]} if near else {}),
            **({"pages_with_several_people": several} if several else {}),
            **({"possible_short_forms": clipped} if clipped else {}),
            **({"first_names_beside_parents": lone} if lone else {}),
            **({"pages_withheld": withheld} if withheld else {}),
            "note": PEOPLE_NOTE,
        }

    def _several_people(self, ranked: dict[int, list[tuple]]) -> list[dict]:
        """List the pages with the full names of two people or more, most names first. People whose names stand on the same words count as one name."""
        pages: dict[Path, list[tuple]] = {}
        for person, entries in ranked.items():
            for repeated, _, path, *_, place, _, spot, _ in entries:
                if not repeated:
                    pages.setdefault(path, []).append((spot[0], spot[4], place, person))
        found = []
        for path, hits in pages.items():
            names: list[list[tuple]] = []
            for hit in sorted(hits):
                # Two readings of a page number their words apart, so compare the lines then.
                same = [name for name in names if any(
                    other[1][0] <= hit[1][1] and hit[1][0] <= other[1][1] if other[0] == hit[0] else other[2][0] <= hit[2][1] and hit[2][0] <= other[2][1] for other in name)]
                names = [name for name in names if name not in same] + [[*chain(*same), hit]]
            if len(names) > 1:
                found.append({"page": path.stem, "source_file": str(path), "names_on_page": len(names), "person_ids": [self.people[n].key for n in sorted(hit[3] for hit in hits)]})
        return sorted(found, key=lambda page: -page["names_on_page"])


def _longer_words(term: Term, raw: str) -> list[str]:
    """Return the words of a line that hold a term inside, as Joanna holds Anna."""
    words = [word.strip("()[].\"'„“”«»!?") for word in WORD_GAP.split(raw)]
    return [word for word in words if any(pattern in fold and len(fold) > len(pattern) for pattern, cyr in term.patterns for fold in [_word_fold(word, cyr, 0)])]


def print_people(report: dict, pages: int = 0) -> None:
    """Print the pages for each person, then the pages that hold a surname alone. `pages` counts the pages with text.

    A line with one name that fits several people stands once, under all their IDs.
    """
    repeated: dict[str, dict[str, dict]] = {}
    for entry in report["repeated_lines"]:
        repeated.setdefault(entry["person_id"], {})[entry["line"]] = entry

    def shown(match: dict, edits: bool, key: str = "") -> str:
        notes = [f"edits={match['edits']}"] if edits else []
        if "whole_name" in match:
            notes.append("whole name")
        if "without_front_word" in match:
            notes.append("without the first word of the register name")
        if between := match.get("words_between"):
            notes.append(f"words between: {between}")
        if "short_form" in match:
            notes.append(f"possible short form: {match['short_form']}")
        if "parent_ids" in match:
            notes.append(f"with {' and '.join(match['parent_ids'])}")
        notes += [note for key, note in (("possible_short_form", SHORT_FORM_NOTE), ("joined_without_hyphen", UNMARKED_NOTE), ("gap_in_reading", GAP_NOTE), ("from_expansion", EXPANSION_NOTE)) if key in match]
        text = "".join(f" [{note}]" for note in notes) + (
            f" [same line as on {repeated[key][match['line']]['pages']} pages]" if "on_repeated_line" in match else f" {match['line']!r}")
        if others := match.get("other_matching_lines"):
            text += f" (+{_count(others, 'more line', 'more lines')})"
        text += "".join(f" [{label}={'-'.join(map(str, match[key]))}]" for key, label in (("transcription_lines", "lines"), ("file_lines", "file lines")) if key in match)
        if saved := match.get("saved_as"):
            text += f" [saved as {', '.join(row['artifact_id'] + (', rejected' if 'rejected' in row else '') for row in saved)}]"
        return f"  {match['source_file']}{text}" + (f"\timage: {match['image_file']}" if "image_file" in match else "")

    if several := report.get("pages_with_several_people"):
        stems = Counter(page["page"] for page in several)
        print("Pages with several of these people: " + "; ".join(f"{page['page'] if stems[page['page']] == 1 else page['source_file']} ({', '.join(page['person_ids'])})" for page in several[:10])
              + (f"; and {_count(len(several) - 10, 'more page', 'more pages')}. See 'pages_with_several_people' in the --json output" if len(several) > 10 else "") + ".")
    people = {person["person_id"]: person for person in report["people"]}
    found = {key: [(shown(match, True, key), match.spot) for match in person["matches"]] for key, person in people.items()}
    bearers: dict[tuple, list[str]] = {}
    for key, entries in found.items():
        for entry in entries:
            bearers.setdefault(entry, []).append(key)
    blocks: dict[tuple[str, ...], list[str]] = {}
    for key, entries in found.items():
        for entry in entries:
            if bearers[entry][0] == key:  # Each line once. The best line of a person opens the first block.
                blocks.setdefault(tuple(bearers[entry]), []).append(entry[0])
        if people[key]["pages_matched"] > len(entries):  # Its own line says how many pages are not shown.
            blocks.setdefault((key,), [])
    for keys, lines in blocks.items():
        names = " / ".join(dict.fromkeys(people[key]["name"] for key in keys))
        if len(keys) > 1:
            print(f"{', '.join(keys)}  {names}: {_count(len(lines), 'page', 'pages')}, fits {len(keys)} people")
        else:
            total, held = people[keys[0]]["pages_matched"], len(people[keys[0]]["matches"])
            shared = f", {held - len(lines)} of them listed under several people" if held > len(lines) else ""
            more = f", {held} shown. Raise --top to see more" if held < total else ""
            print(f"{keys[0]}  {names}: {_count(total, 'page', 'pages')}{shared}{more}")
        for entry in {line: entry for key in keys for line, entry in repeated.get(key, {}).items()}.values() if lines else ():
            print(f"  The same line is the nearest match on {entry['pages']} pages (edits={entry['edits']}): {entry['line']!r}. "
                  "It can be a signature or printed text. Pages without another match come last.")
        print(*lines, sep="\n", end="\n" if lines else "")
    if missing := report["people_without_match"]:
        weaker = {person["person_id"] for key in ("possible_short_forms", "first_names_beside_parents") for person in report.get(key, ())}
        listed = [key for key in missing if key in weaker]
        print(f"No full name found for {_count(len(missing), 'person', 'people')}: {', '.join(missing[:20])}{' ...' if len(missing) > 20 else ''}."
              + (f" A weaker lead stands below for {_first(listed)}." if listed else ""))
    for key, heading in (("possible_short_forms", "Possible short form of the surname (weaker than a full name, so compare the letters on the image):"),
                         ("first_names_beside_parents", "First name alone on a page with the full name of a parent (weaker: perhaps the baptism, perhaps another person):")):
        for number, person in enumerate(report.get(key, ())):
            if not number:
                print(heading)
            total = person["pages_matched"]
            print(f"{person['person_id']}  {person['name']}: {_count(total, 'page', 'pages')}")
            for match in person["matches"][:5]:
                print(shown(match, False))
            if rest := total - min(5, len(person["matches"])):
                print(f"  and {_count(rest, 'more page', 'more pages')}. See {key!r} in the --json output")
    if report["surname_only"]:
        print("Surname alone (weaker: the given name beside it is missing, unread or another one):")
    for family in report["surname_only"]:
        total, matches = family["pages_matched"], family["matches"]
        common = pages >= 20 and total * 2 > pages
        print(f"{family['surname']} ({_first(family['person_ids'])}): " + (f"{total} of {pages} pages, too common to help alone" if common else _count(total, "page", "pages")))
        if common:  # A fitting short first name still helps.
            matches = [match for match in matches if "possible_short_form" in match]
        for match in matches if common else matches[:5]:
            print(shown(match, False))
        if (rest := total - min(5, len(matches))) and not common:
            print(f"  and {_count(rest, 'more page', 'more pages')}. See them with --term {_quoted(family['surname'])}")
    if report.get("nearest_spellings"):
        print("Near a full name (weaker: a surname is missing or misspelled, or the first name is another one):")
    for person in report.get("nearest_spellings", ()):
        total = person["pages_matched"]
        print(f"{person['person_id']}  {person['name']}: {_count(total, 'page', 'pages')}")
        for match in person["matches"][:5]:
            print(shown(match, False))
        if (rest := total - min(5, len(person["matches"]))):
            print(f"  and {_count(rest, 'more page', 'more pages')}")
    if withheld := report.get("pages_withheld"):
        print(f"Not listed: {_count(withheld, 'page', 'pages')} where the name can belong to a person who is or may be living.")
    print(report["note"])



NO_TEXT_NOTE = ("Page lines, names and search terms are left out (null). 'term 1' is the first term that you gave, and 'line 5' in place of a person ID is that line "
                "of the register. File names stay. They can hold a name too.")
# The text fields that --no-text shows. It leaves out any other.
PLAIN_FIELDS = frozenset("""page source_file image_file file copies others pages_in_other_script garbled_files pages_without_text scans_without_text pages_failed
input_errors searched_on searched_paths unsearched_folders skipped_files table_files metadata_files crop_notes multipage_files read_as_utf8 pages_with_name_between files page_script note location_note text_note""".split())
TERM_FIELDS = frozenset("term label same_as terms_without_match terms_only_on_pages_not_shown".split())
ID_FIELDS = frozenset("person_id person_ids people_without_match without_full_name parent_ids people_searched_as_parents artifact_id".split())
ID_WORDS = frozenset("person pers per indi ind line".split())


def _without_text(value: object, labels: dict[str, str], ids: dict[str, str], known: Iterable[str], name: str = "") -> object:
    """Copy a JSON report without page lines, names and terms. `labels` and `ids` hold what stands for a term or an ID."""
    if isinstance(value, dict):
        if "patterns" in value:
            numbers = {pattern: f"pattern {n}" for n, pattern in enumerate(value["patterns"], 1)}
            return {**value, "label": labels[value["label"]], "patterns": [*numbers.values()], "edit_limits": {numbers[p]: n for p, n in value["edit_limits"].items()}}
        return {labels[key] if name == "terms" else key: _without_text(item, labels, ids, known, key) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_without_text(item, labels, ids, known, name) for item in value]
    if not isinstance(value, str) or name in PLAIN_FIELDS:
        return value
    if name == "reason":
        return _without_quotes(value, ids, known)
    return ids.get(value, value) if name in ID_FIELDS else labels.get(value) if name in TERM_FIELDS else None


def _without_quotes(message: str, ids: Iterable[str], known: Iterable[str]) -> str:
    """Leave out a message that quotes anything but the `known` field names. It can hold a term, a name or a field of the page."""
    rest = message
    for word in known:
        rest = rest.replace(repr(word), "")
    if re.search("[\"'&]", rest) or any(key in rest for key in ids):
        return "The message can quote a name, so it is left out. Search again without --no-text to read it."
    return message


def _may_hold_name(key: str) -> bool:
    """Tell whether an ID can hold a name, such as "kowal-jan". P-0002 and I12 hold none."""
    return not (any(map(str.isdigit, key)) and all(len(word) < 3 or word.casefold() in ID_WORDS for word in re.findall(r"[^\W\d_]+", key)))


def saved_pages(register: Path, files: list[Path]) -> Callable[[Path], list[dict]] | None:
    """Return a function that names the rows of the artifact register beside a person register that hold a page, or None without such rows.

    A row names a page by the file name without its extension. Where that fits files in two folders, or is little more than a number, the folder must fit too.
    """
    from evidence_audit import SCAN_PATH_RE
    path = register.with_name("artifact-register.csv")
    try:
        rows, errors = _register_rows(path, {"artifact_id", "source_url_or_path", "access_notes", "status"}) if path.is_file() else ([], [])
    except (OSError, ValueError, csv.Error):
        rows, errors = [], []

    def name_of(text: str) -> tuple[str, str]:
        """Return the folder and the file name without its extension, folded."""
        parts = [part for part in unicodedata.normalize("NFC", text.strip()).casefold().replace("\\", "/").split("/") if part not in ("", ".")]
        return (parts[-2] if len(parts) > 1 else "", Path(parts[-1]).stem) if parts else ("", "")

    named: dict[str, dict[int, set[str]]] = {}
    for number, row in enumerate(rows if not errors else ()):
        for text in (row["source_url_or_path"], *SCAN_PATH_RE.findall(row["access_notes"])):
            folder, stem = name_of(text)
            if stem:
                named.setdefault(stem, {}).setdefault(number, set()).add(folder)
    folders: dict[str, set[str]] = {}
    for file in files if named else ():
        folder, stem = name_of(str(file.absolute()))
        folders.setdefault(stem, set()).add(folder)

    def saved_as(page: Path) -> list[dict]:
        folder, stem = name_of(str(page.absolute()))
        held = named.get(stem, {})
        if held and (len(folders.get(stem, ())) > 1 or not set.intersection(*held.values()) or sum(map(str.isalpha, stem)) < 6):
            held = {number: places for number, places in held.items() if folder in places}
        return [{"artifact_id": f"line {rows[number].number}" if _may_hold_name(rows[number]["artifact_id"]) else rows[number]["artifact_id"].strip(),
                 **({"rejected": True} if _disproven(rows[number]["status"]) else {})} for number in held]

    return lru_cache(maxsize=None)(saved_as) if named else None


def _ids_with_names(register: Path) -> dict[str, str]:
    """Return {ID: line of the register} for each ID that can hold a name, such as "kowal-jan". P-0002 and I12 hold none."""
    try:
        rows, _ = _register_rows(register, {"person_id"})
    except (OSError, ValueError):
        return {}  # The search itself reports the fault.
    ids = {" ".join((row.get("person_id") or "").split()): f"line {row.number}" for row in rows}
    return {key: line for key, line in ids.items() if key and _may_hold_name(key)}


def main(argv: list[str] | None = None) -> int:
    # Escape letters that a legacy console cannot print. This form is also valid in JSON.
    if hasattr(sys.stdout, "reconfigure") and sys.stdout.errors == "strict":
        codecs.register_error("jsonescape", lambda exc: (json.dumps(exc.object[exc.start:exc.end])[1:-1], exc.end))
        sys.stdout.reconfigure(errors="jsonescape")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("paths", nargs="+", type=Path, help="Files or directories with recognized page text")
    ap.add_argument("--term", action="append",
                    help="Use at least three letters per stem. Separate variants with '|'. Repeat for multiple terms. "
                    "The signs * ? _ and [ ] are no wildcards.")
    ap.add_argument("--known", type=Path, metavar="CSV",
                    help="Test the search on names you verified on the image. Columns: file, term, separated by commas, semicolons or tabs. "
                    "The file can be a page file, its path or the scan of the same name. A missed name shows the closest line. Use without --term.")
    ap.add_argument("--people", type=Path, metavar="CSV",
                    help="Search for each person in person-register.csv at once and group the pages by person. Needs a given name beside a surname. "
                         "Lists a surname alone apart, in its exact spelling only. A possible short first name, as in Ant.o Prata, comes first there. Leaves out merged and excluded people and those who may be living. "
                         "Reads relationship-register.csv, event-register.csv and artifact-register.csv in the same folder, if they are there. "
                         "To search for a living person too, add --term with the full name.")
    ap.add_argument("--min-terms", type=int, default=1, help="Minimum distinct terms required per page")
    ap.add_argument("--max-edits", type=int, help="Set tolerance below each pattern length (default: 0 for <=4 chars, else len//4). "
                    "With --people it can only lower the default. "
                    "An explicit 0 also turns off joins of a name split across lines without a hyphen.")
    ap.add_argument("--json-field", action="append", dest="json_fields",
                    help="JSON line text field(s) to read (default: text)")
    ap.add_argument("-r", "--recursive", action="store_true", help="Recursively scan subdirectories")
    ap.add_argument("--include-notes", action="store_true",
                    help="Also search the Markdown notes (.md) in folders. A note that you name is always searched.")
    ap.add_argument("--encoding", default="utf-8-sig", help="Encoding for .txt and .md files (default: utf-8-sig; e.g., cp1251). "
                    "With a single-byte encoding, files that hold valid UTF-8 are read as UTF-8 and named.")
    ap.add_argument("--top", type=int, default=50, help="Maximum ranked pages to return, with --people for each person (default: 50)")
    ap.add_argument("--locations", action="store_true", help="Count nonempty transcription lines from 1 for each hit, and list the other matching lines")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    ap.add_argument("--no-text", action="store_true", help="With --json, leave out page lines, names and search terms, for a log or a public report. "
                    "File names, edits and the line numbers of --locations stay. 'term 1' stands for the first term.")
    args = ap.parse_args(argv)

    if args.no_text and not args.json:
        ap.error("Use --no-text with --json. The plain text always shows the lines.")
    args.locations = args.locations or args.no_text
    named_fields = ("file", "term", "lines", *(args.json_fields or ["text"]))
    ids = _ids_with_names(args.people) if args.no_text and args.people else {}

    def told(exc: Exception) -> str:
        """Return the message of a fault. With --no-text it quotes nothing."""
        return _without_quotes(exc.strerror or "" if isinstance(exc, OSError) else str(exc), ids, named_fields) if args.no_text else str(exc)

    def warn(notes: list[str], prefix: str = "") -> None:
        if notes and args.no_text:
            notes = [f"{_count(len(notes), 'note', 'notes')} on the search terms left out. Search again without --no-text to read {'it' if len(notes) == 1 else 'them'}."]
        for note in notes:
            print(f"{prefix}{note}", file=sys.stderr)

    def emit(report: dict, labels: Iterable[str]) -> None:
        if args.no_text:
            report = _without_text({**report, "text_note": NO_TEXT_NOTE}, {label: f"term {n}" for n, label in enumerate(labels, 1)}, ids, named_fields)
        print(json.dumps(report, ensure_ascii=False, indent=2))

    if args.people and (args.known or args.min_terms != 1):
        ap.error("Use --people without --known and --min-terms.")
    if not args.people and bool(args.term) == bool(args.known):
        ap.error("Supply --term to search, --people to search for a whole register, or --known to test the search.")
    try:
        terms = parse_terms([] if args.people else args.term or [])
        _check_edit_limit(terms, args.max_edits)
    except (argparse.ArgumentTypeError, ValueError) as exc:
        ap.error(told(exc))
    if terms and (args.min_terms < 1 or args.min_terms > len(terms)):
        ap.error("--min-terms must be between 1 and the number of distinct terms")
    if args.top < 0:
        ap.error("--top must be non-negative")
    if any(not field.strip() for field in args.json_fields or ()):
        ap.error("Supply a nonblank field name for --json-field.")
    try:
        io.TextIOWrapper(io.BytesIO(), encoding=args.encoding).close()
    except (LookupError, ValueError) as exc:
        ap.error(f"--encoding: {exc}")

    search = None
    if args.people:
        try:
            people, people_total, left_out, withheld, kin = read_people(args.people, args.term or [])
        except (OSError, ValueError) as exc:
            print(f"Error: {told(exc)}", file=sys.stderr)
            return 2
        left_out["without_full_name"] = [ids.get(key, key) for key in left_out["without_full_name"]]
        if not people:
            mark = {";": " (columns separated by semicolons)", "\t": " (columns separated by tabs)"}.get(_register_mark(args.people, {"person_id", "living_status"}), "")
            print(f"Error: {args.people.name}{mark} gives nobody to search for. Left out: {' '.join(left_out_notes(left_out))}", file=sys.stderr)
            return 2
        search = PeopleSearch(people, args.max_edits, withheld)
        search.set_family(kin)

    warn(term_notes([] if search else args.term or []))

    files, input_errors = collect_files(args.paths, recursive=args.recursive, notes=args.include_notes)
    unsearched, skipped, images = find_unsearched(args.paths, args.recursive, files, notes=args.include_notes)
    registers = {path.resolve() for path in (args.people, args.known) if path}  # The command names them, so they are no tables left unread.
    tables = [name for name in skipped if Path(name).suffix.lower() in TABLE_SUFFIXES and Path(name).resolve() not in registers]
    skipped = [name for name in skipped if Path(name).suffix.lower() not in TABLE_SUFFIXES]

    if search:
        search.saved = saved_pages(args.people, files)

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
        report = check_known(known, files, args.max_edits, args.json_fields or ["text"], args.encoding, images)
        warn(known_notes(known, report), f"{args.known.name}: ")
        report["input_errors"] = input_errors
        report["unsearched_folders"] = unsearched
        if args.json:
            emit(report, dict.fromkeys(term for _, term in known))
        else:
            exact, loose = report["exact_count"], report["loose_count"]
            print(f"Known names found: {report['found_count']} of {report['known_total']}"
                  f"{f' ({exact} exact, {loose} loose: compare the text)' if loose else ''}")
            for entry in sorted(report["found"], key=lambda entry: "loose" not in entry):
                print(f"  found   {entry['file']}: {entry['term']} -> {entry['matched_text']} ({entry['edits']} edits"
                      f"{f', {UNMARKED_NOTE}' if entry.get('joined_without_hyphen') else ''}"
                      f"{f', {EXPANSION_NOTE}' if entry.get('from_expansion') else ''}"
                      f"{f', {CROSSING_NOTE}' if entry.get('crosses_words') else ''}"
                      f"{f', {APART_NOTE}' if entry.get('written_apart') else ''}"
                      f"{f', {INSIDE_NOTE}' if entry.get('inside_longer_word') else ''}"
                      f"{f', {GAP_NOTE}' if entry.get('gap_in_reading') else ''})")
            for entry in report["missed"]:
                edits = entry.get("closest_edits")
                print(f"  missed  {entry['file']}: {entry['term']}" + (
                    f" (closest line: {entry['closest_line']!r}, {edits} edit{'s' if edits > 1 else ''}, limit {entry['edit_limit']})" if edits else ""))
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
    with_text = matched = with_all = with_name = 0
    other_script: Counter[str] = Counter()
    in_other_script: list[str] = []
    garbled: list[str] = []
    found_terms: set[str] = set()
    whole_terms: set[str] = set()  # The terms that stand as a whole word on some page.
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
    formats = page_formats(files)
    readings: dict[Path, dict[bytes, list[tuple[Path, frozenset[str], Breaks]]]] = {}
    other_formats: dict[Path, list[Path]] = {}
    # Lines that match a term, with the pages that show them. On many pages, such a line is a signature or printed text.
    loose_lines: dict[tuple[str, str], list[Path]] = {}
    common: dict[tuple[str, str], int] = {}
    ranks: list[tuple[tuple[int, float, int, int], Path]] = []
    otherwise = WrittenOtherwise([] if search else args.term or [], terms, args.max_edits)
    short_forms: list[tuple[Path, list[tuple[str, str, str, int]]]] = []
    name_between: dict[str, list[str]] = {}
    other_order: dict[str, list[str]] = {}
    # Each line that comes near a term without a hit on its page: the edits, the number of the page, its path, the line and the reason. No such page is left out in silence.
    near_lines: dict[str, list[tuple[int, int, str, str, dict]]] = {}
    nearest = NearestSpellings([] if search else args.term or [], terms, args.max_edits)
    for path in dict.fromkeys(p for path in files for p in formats.get(path, (path,))) if formats else files:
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
            failed.append(f"{path}: {told(exc)}")
            continue
        if path in formats:
            letters, others, words = _page_letters(lines)
            same_page = readings.setdefault(formats[path][0], {}).setdefault(letters, [])
            kept = next((page for page, held, split in same_page if others <= held and _same_words(words, split)), None)
            if not kept:  # A file with another reading of a line, or with other spaces, is searched too.
                same_page.append((path, others, words))
            else:
                other_formats.setdefault(kept, []).append(path)
                empty_lines.pop(path, None)
                if str(path) in multipage[-1:]:
                    multipage.pop()
                continue
        if not lines:
            empty.append(str(path))
            continue
        if not any(fold_latin(raw) or fold_cyrillic(raw) for variants in lines for raw in variants):
            failed.append(f"{path}: No searchable Latin or Cyrillic letters. Check the original scan.")
            continue
        if _is_unread(lines):
            empty.append(str(path))
            continue
        with_text += 1
        if script := _missing_script(lines, terms):
            other_script[script] += 1
        for _, spelled in search.one_script.values() if search else ():
            if script := _missing_script(lines, spelled):
                other_script[script] += 1
        page_text = "\n".join(raw for variants in lines for raw in variants)
        if _in_other_script(page_text):
            in_other_script.append(str(path))
        if _is_garbled(page_text):
            garbled.append(str(path))
        same = texts.setdefault(hashlib.sha1(page_text.encode("utf-8", "replace")).digest(), [])
        # Two exports of one page, as f_1.txt and f_1.xml, are no copies.
        if not same or _is_page_content(page_text) and any(
                (p.stem, p.suffix == path.suffix) != (path.stem, False) for p in (same[0], *other_formats.get(same[0], ()))):
            same.append(path)
        if search:
            with_name += search.page(path, lines, image_names.get(path, ""))
            continue
        res = search_page(path.stem, lines, terms, args.max_edits, common)
        # With a higher --min-terms, the name of the other sex is no found term. The report names such a page beside the nearest spellings.
        listed = len(res.terms) - (len(res.other_name) if args.min_terms > 1 else 0) >= args.min_terms
        found_terms.update(res.terms if listed else res.terms.keys() - res.other_name)
        for label in res.other_name if not listed else ():
            near_lines.setdefault(label, []).append((res.terms[label][0], with_text, str(path), _written(res.terms[label][1]).strip(), {"another_first_name": True}))
        with_all += len(res.terms) - len(res.other_name) == len(terms)
        missing = [term.label for term in terms if term.label not in res.terms]
        words, marked = otherwise.page_words(page_text) if missing else (set(), set())
        short = [(label, *found) for label in missing if (found := otherwise.short_form(label, lines, marked, res.joined))]
        if short and len(res.terms) - (0 if listed else len(res.other_name)) + len(short) >= args.min_terms:
            short_forms.append((path, short))
            nearest.short.update((label, form.rstrip(".°")) for label, form, _, _ in short)
        for label in missing:
            divided, beside = otherwise.has_name_between(label, res.folded, res.joined)
            if divided:
                name_between.setdefault(label, []).append(str(path))
            if label in otherwise.parts and otherwise.has_other_order(label, res.folded, res.joined):
                other_order.setdefault(label, []).append(str(path))
            if label not in found_terms:
                nearest.page(label, words, path)
            if label in res.passed:
                edits, raw, limit = res.passed[label]
                near_lines.setdefault(label, []).append((edits, with_text, str(path), _written(raw).strip(), {"edits": edits, "edit_limit": limit, "another_name": True}))
            elif beside:
                near_lines.setdefault(label, []).append((0, with_text, str(path), _written(beside).strip(), {"another_form": True}))
        res.folded, res.joined = {}, {}  # A ranked page needs no second copy of its text.
        if not listed:
            continue
        matched += 1
        matched_terms.update(res.terms)
        whole_terms.update(label for label, (edits, _) in res.terms.items() if not edits and not any(label in marked for marked in (res.inside, res.crossing, res.other_name)))
        ranks.append((res.rank, path))
        for label, (edits, raw) in res.terms.items():
            # A page can show another line than the common one that comes nearest. An exact line with at most one word beside the name can be a cell of a table.
            for line in [raw] * (edits > 0 or label not in res.unmarked and _word_count(raw) > _word_count(label) + 1) + [line for line in (res.common.get(label, raw),) if line != raw]:
                pages = loose_lines.setdefault((label, line), [])
                pages.append(path)
                if len(pages) == COMMON_PAGES:
                    common[label, line] = edits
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

    if common and args.top:
        # The first pages with such a line were ranked before its count was known, and they can have pushed out better ones.
        held = {-order: res for _, order, res in ranked}
        early = {path for key in common for path in loose_lines[key][:COMMON_PAGES]}

        def look_again(number: int) -> None:
            path = ranks[number - 1][1]
            try:
                lines = read_lines(path, args.json_fields or ["text"], text_encoding=args.encoding)
            except (ET.ParseError, ValueError, LookupError, OSError) as exc:
                failed.append(f"{path}: {told(exc)}")
                return
            held[number] = res = search_page(path.stem, lines, terms, args.max_edits, common)
            res.source_file, res.image_file = str(path), image_names.get(path, "")
            for term in terms:
                if term.label in res.terms:
                    res.other_lines[term.label], res.loose_lines[term.label] = count_other_lines(
                        term, lines, args.max_edits, res.locations[term.label])
            ranks[number - 1] = (res.rank, path)

        for number, (_, path) in enumerate(ranks, 1):
            if path in early:
                look_again(number)
        best = heapq.nlargest(args.top, ((rank, -number) for number, (rank, _) in enumerate(ranks, 1)))
        for _, order in best:
            if -order not in held:
                look_again(-order)
        ranked = [(rank, order, held[-order]) for rank, order in best if -order in held]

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
    for kept, others in other_formats.items():
        group = (kept, *others)
        if link := next((image_names[path] for path in group if path in image_names), ""):
            for path in group:
                image_names.setdefault(path, link)
    no_text = scans_without_text(images, [p for p in files if p not in no_pages], image_names) if images else []
    copies = [{"file": str(same[0]), "copies": [str(p) for p in same[1:]]} for same in texts.values() if len(same) > 1]
    repeats = sum(map(len, other_formats.values()))
    page_count = len(files) - len(metadata) - len(crop_notes) - repeats
    hits = [entry[2] for entry in sorted(ranked, reverse=True)]
    without_match = [t.label for t in terms if t.label not in found_terms]
    not_shown = [t.label for t in terms if t.label in found_terms and not any(t.label in r.terms for r in hits)]
    repeated_lines = sorted(({"term": label, "line": line, "edits": edits, "pages": len(loose_lines[label, line])}
                             for (label, line), edits in common.items()), key=lambda entry: -entry["pages"])
    warn([note for note in term_notes([value for term, value in zip(terms, args.term or [])
                                         if term.label in name_between or term.label in other_order or term.label not in found_terms], turned=args.term or [])
          if note.startswith("Word order")])
    near_words = [{"term": label, "word": word, "source_file": str(path), "edits": edits, "edit_limit": limit}
                  for label in without_match for word, path, edits, limit in nearest.found(label)]
    near_words += [{"term": label, "line": line, "source_file": path, **reason} for label, pages in near_lines.items() for _, _, path, line, reason in sorted(pages, key=lambda page: page[:2])]
    summary = {
        "searched_on": datetime.now(timezone.utc).date().isoformat(),
        "searched_paths": [str(path) if path.name and ".." not in path.parts else path.resolve().name for path in args.paths],
        "max_edits": args.max_edits,
        "pages_total": page_count,
        "pages_with_text": with_text,
        "pages_in_script_without_term": sum(other_script.values()),
        "pages_in_other_script": in_other_script,
        "garbled_files": garbled,
        "pages_without_text": empty,
        "pages_with_empty_lines": [{"file": str(p), "lines_without_text": blank, "lines": total} for p, (blank, total) in empty_lines.items()],
        "scans_without_text": no_text,
        "same_text_files": copies,
        "other_formats": [{"file": str(kept), "others": list(map(str, others))} for kept, others in other_formats.items()],
        "repeated_lines": repeated_lines,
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
        **({"pages_with_all_terms": with_all} if len(terms) > 1 else {}),
        **({"pages_with_name_between": [{"term": label, "files": paths} for label, paths in name_between.items()]} if name_between else {}),
        **({"pages_with_other_order": [{"term": label, "files": paths} for label, paths in other_order.items()]} if other_order else {}),
        "matches_shown": len(hits),
        "terms_without_match": without_match,
        **({"nearest_spellings": near_words} if near_words else {}),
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

    def split_name(result: PageResult, label: str) -> dict:
        raw, places = result.split[label]
        found = {"line": raw}
        if args.locations:
            found["transcription_lines"] = places
            if Path(result.source_file) in file_lines and in_file(result, places) != list(places):
                found["file_lines"] = in_file(result, places)
        return found

    if search:
        report = search.report(args.top, file_lines if args.locations else None)
    if args.json:
        if args.locations:
            summary["location_note"] = location_note
        if search:
            for key in ("matches_shown", "terms_without_match", "terms_only_on_pages_not_shown", "min_terms", "terms"):
                del summary[key]
            summary.update({"pages_matched": with_name, "people_total": people_total, "people_searched": len(people), "people_not_searched": left_out,
                            **({"register_lines_without_year": left_out.undated} if left_out.undated else {}),
                            **({"people_searched_as_parents": left_out.parents} if left_out.parents else {}), **report})
            emit(summary, ())
            return 1 if failed or input_errors else 0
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
                if label in r.apart:
                    details[label]["written_apart"] = True
                if label in r.inside:
                    details[label]["inside_longer_word"] = True
                if label in r.gapped:
                    details[label]["gap_in_reading"] = True
                if label in r.across:
                    details[label]["read_across_line_end"] = True
                if label in r.other_name:
                    details[label]["another_first_name"] = True
                if label in r.repeated:
                    details[label]["on_repeated_line"] = True
                if label in r.split:
                    details[label]["split_name"] = split_name(r, label)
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
                            **({"image_file": r.image_file} if r.image_file else {}),
                            **({"lines_apart": apart} if (apart := _lines_apart(r)) else {}), "terms": details})
        summary["matches"] = matches
        if short_forms:
            summary["pages_with_possible_short_forms"] = len(short_forms)
            summary["possible_short_forms"] = [
                {"source_file": str(path), "term": label, "short_form": form, "line": raw, **({"transcription_lines": [number]} if args.locations else {})}
                for path, short in short_forms[:args.top] for label, form, raw, number in short]
        emit(summary, (t.label for t in terms))
        return 1 if failed or input_errors else 0

    if search:
        print(f"Pages: {page_count}, with text: {with_text}, with a full name: {with_name}. People searched: {len(people)} of {people_total}.")
        if left_out.parents:
            print(f"Searched without a year of their own, as the parent of a person born over 110 years ago: {_first(left_out.parents)}.")
        for note in left_out_notes(left_out):
            print(f"Not searched: {note}")
    else:
        print(f"Pages: {page_count}, with text: {with_text}, matched (>={args.min_terms} terms): {matched}"
              f"{f', with all {len(terms)} terms: {with_all}' if len(terms) > args.min_terms else ''}")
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
    for label, paths in name_between.items():
        print(f"{_count(len(paths), 'more page holds', 'more pages hold')} {label!r} with another name between the words: {', '.join(paths[:5])}{' ...' if len(paths) > 5 else ''}.")
    for label, paths in other_order.items():
        print(f"{_count(len(paths), 'more page holds', 'more pages hold')} the words{f' of {label!r}' if len(terms) > 1 else ''} in another order: {', '.join(paths[:5])}{' ...' if len(paths) > 5 else ''}.")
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
    if other_formats:
        names = [str(path) for others in other_formats.values() for path in others]
        print(f"{repeats} file{'s repeat' if repeats > 1 else ' repeats'} the text of {len(other_formats)} page{'s' if len(other_formats) > 1 else ''} "
              f"in {'other formats' if repeats > 1 else 'another format'}: {', '.join(names[:5])}{' ...' if repeats > 5 else ''}. Each page counts once.")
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
        if search:
            print(f"Pages mainly in {script} letters: {count} of {with_text}. The search can miss {_first(search.one_script[script][0])} there, because the register "
                  f"has no {script} spelling of the surname. Add it to normalized_name_variants after a semicolon.")
            continue
        print(f"Pages mainly in {script} letters: {count} of {with_text}. No term has a {script} spelling, so the search can "
              "miss names there. Add that spelling to each term after '|'.")
    if args.max_edits is None:
        # A second form in the same script shows that the user has added spellings.
        exact = [t.label for t in terms if len({cyr for _, cyr in t.patterns}) == len(t.patterns) - len(t.respelled)
                 and not any(t.limit(p, None) for p in t.patterns)]
        if exact:
            print(f"Exact spelling only, because the search stem is short: {_first(exact)}. "
                  f"Add other forms of the name, such as --term {_quoted('Anna|Anny')}.")
    for err in input_errors + failed:
        print(f"Read error: {err}")
    if args.locations:
        print(location_note)
    if search:
        print_people(report, with_text)
        return 1 if failed or input_errors else 0
    named_lines = {(entry["term"], entry["line"]) for entry in repeated_lines[:3]}
    for entry in repeated_lines[:3] if hits else ():
        print(f"The same line is the nearest match for {entry['term']} on {entry['pages']} pages (edits={entry['edits']}): {entry['line']!r}. "
              f"It can be a signature or printed text{'' if entry['edits'] else ', but the priest or clerk who signs can also be the person you look for'}. Pages without another match for this term come last.")
    if hits and len(repeated_lines) > 3:
        print(f"{len(repeated_lines) - 3} more lines repeat on {COMMON_PAGES} or more pages. See 'repeated_lines' in the --json output.")
    # An exact signature on many pages, and Joanna for Anna, would hide the pages to read. A short list stays.
    repeats_only = [r for r in hits if r.terms and all(not edits and label in r.repeated and (label, raw) in named_lines for label, (edits, raw) in r.terms.items())]
    repeats_only = repeats_only if len(repeats_only) >= COMMON_PAGES else []
    inside_only = [r for r in hits if r.terms and all(label in r.inside and label in whole_terms for label in r.terms)]
    inside_only = inside_only if len(inside_only) > 5 else []
    counted = set(map(id, repeats_only + inside_only))
    for r in hits:
        if id(r) in counted:
            continue
        entries: dict[tuple, list[tuple[str, str]]] = {}  # Terms on the same line share its text.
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
            guess += f" [{CROSSING_NOTE}]" if label in r.crossing else f" [{APART_NOTE}]" if label in r.apart else f" [{INSIDE_NOTE}]" if label in r.inside else ""
            guess += f" [{GAP_NOTE}]" if label in r.gapped else f" [{ACROSS_NOTE}]" if label in r.across else ""
            guess += f" [{OTHER_NAME_NOTE}]" if label in r.other_name else ""
            if label in r.split:
                joined = split_name(r, label)
                more += f" [also {UNMARKED_NOTE}: {joined['line']!r}" + "".join(
                    f", {name}={'-'.join(map(str, joined[key]))}" for name, key in (("lines", "transcription_lines"), ("file lines", "file_lines")) if key in joined) + "]"
            shown = f"[same line as on {len(loose_lines[label, raw])} pages]" if label in r.repeated and (label, raw) in named_lines else repr(raw)
            entries.setdefault((shown, r.locations[label], lines_note), []).append((f"{label} [edits={edits}]{guess}" if len(terms) > 1 else (f" [edits={edits}]" if edits else "") + guess, more))
        found = "; ".join("".join(f"{head}{more}, " for head, more in group[:-1]) + f"{group[-1][0]}{lines_note} {shown}{group[-1][1]}"
                          for (shown, _, lines_note), group in entries.items())
        if apart := _lines_apart(r):
            found += f"; {apart} lines apart: perhaps two entries"
        print(f"{r.source_file}{chr(9)}{f'{len(r.terms) - len(r.other_name)}/{len(terms)}{chr(9)}' if len(terms) > 1 else ''}{found.lstrip()}"
              f"{f'{chr(9)}image: {r.image_file}' if r.image_file else ''}")
    if repeats_only:
        print(f"{_count(len(repeats_only), 'more page holds', 'more pages hold')} only the repeated line. See them with --json.")
    if inside_only:
        longer = list(dict.fromkeys(word for r in inside_only for label, (_, raw) in r.terms.items() for word in _longer_words(next(term for term in terms if term.label == label), raw)))
        print(f"{_count(len(inside_only), 'more page holds', 'more pages hold')} {'it' if len(terms) == 1 else 'the terms'} only inside a longer word: "
              f"{', '.join(longer[:5])}{' ...' if len(longer) > 5 else ''}. See them with --json.")
    for path, short in short_forms[:5] if args.top else ():
        lines_found: dict[tuple[str, int], list[str]] = {}
        for label, form, raw, number in short:
            lines_found.setdefault((raw, number), []).append(form + (f" for {label}" if len(terms) > 1 else ""))
        found = "; ".join(f"{', '.join(forms)}{f' [lines={number}]' if args.locations else ''} {raw!r}" for (raw, number), forms in lines_found.items())
        print(f"{path}\tpossible short form: {found}")
    if args.top and len(short_forms) > 5:
        print(f"{_count(len(short_forms) - 5, 'more page has', 'more pages have')} a possible short form. See 'possible_short_forms' in the --json output.")
    near_text = {label: told for label in without_match if (told := nearest.told(label))}
    reasons = {"another_name": "one word is another name", "another_first_name": OTHER_NAME_NOTE, "another_form": "perhaps another form of the name"}
    for label, pages in near_lines.items():
        text = "; ".join([f"{line!r} on {path}, {next(note for key, note in reasons.items() if key in reason)}" for _, _, path, line, reason in sorted(pages, key=lambda page: page[:2])[:3]])
        near_text[label] = "; ".join(filter(None, (near_text.get(label), text, len(pages) > 3 and f"and {_count(len(pages) - 3, 'more page', 'more pages')}")))
    candidates = found_terms or short_forms or name_between or other_order or not with_text
    if candidates or len(terms) > 1:
        for label, text in near_text.items():
            print(f"Nearest to {label!r}: {text}.")
    if candidates:
        print("Verify candidate pages on the original scan image. Zero matches never proves absence.")
    else:
        print(f"No match.{f' Nearest: {near_text[terms[0].label]}.' if near_text and len(terms) == 1 else ''} Zero matches never proves absence. "
              "To test the spellings on names that you can read on these pages, use --known.")
    return 1 if failed or input_errors else 0


if __name__ == "__main__":
    sys.exit(main())
