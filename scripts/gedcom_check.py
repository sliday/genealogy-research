#!/usr/bin/env python3
"""Sanity-check a GEDCOM file before and after enrichment.

Stdlib only. Works on GEDCOM 5.5, 5.5.1 and 7.0 line syntax.

Reports:
  - version, declared encoding, SHA-256, record counts by tag
  - duplicate XREF definitions
  - dangling cross-references and pointer target-type mismatches
  - broken INDI<->FAM link reciprocity (HUSB/WIFE/CHIL vs FAMS/FAMC) and repeated links
  - reversed birth, death, burial or cremation dates and life events before birth or after death for one individual, with
    the burial in place of a missing death date (warnings only)
  - a burial over 60 days after the death (hint for review only)
  - divorce before marriage, a marriage outside the life of a spouse, a child christened before a parent's birth, and a
    child born before a parent, after the mother's death or over a year after the father's death (warnings only)
  - these order checks also use several birth dates of one person, and BET, BEF and AFT dates, if no day of them fits
  - the English words Abt., About, Circa, Bef., Before, Aft., After, Bet., Between, Est. and Cal. count as their codes, so "Abt. 1850" is ABT 1850 and "Bet. 1850 and 1855" is
    BET 1850 AND 1855. Other words, such as "perhaps", and words of other languages give a format warning
  - a marriage or a child's birth or baptism before the christening of a spouse or parent, a christening over a year after the death of the mother or over two
    years after the death of the father, and baptisms of two children of one mother 30 to 209 days apart, if no birth has a date (hints for review only)
  - a probate before the death, a divorce, engagement, marriage bann or license after the death of a spouse, and two children of one mother born
    3 to 209 days apart (warnings only). A Julian day counts as up to 14 days later
  - a custom event, fact, will or probate before the birth, and an ABT, EST or CAL date that puts a death before the birth, or a child before a
    parent, even with ten years on each side (hints for review only)
  - a parent under 14, a mother over 55 or a father over 75 at a birth, and a stated age at death over 3 years off the
    recorded dates (hints for review only)
  - an age stated at a marriage, or in a census, residence, immigration or emigration, over 5 years off the recorded birth (hints for review only)
  - the lowest age of a parent and a spouse also counts from a christening or baptism if no birth has a date (hint for review only)
  - a life over 105 years, a life event over 105 years after a birth without a death date, both also from a christening if no birth has a date, a spouse under 15 at the marriage, and a child
    born over 45 years after or over 25 years before the only marriage of the parents (hints for review only)
  - a couple born 40 or more years apart, or 45 with an ABT, EST or CAL date (hints for review only)
  - a couple who are siblings, or parent and child, by their birth links (warnings only)
  - a person with SEX F and SEX M, a HUSB with SEX F and a WIFE with SEX M (warnings only)
  - a person who is their own ancestor by birth links, with the IDs of the loop in order (warnings only)
  - a slash year whose second part is not the next year, such as 1850/60, which needs BET or FROM (warnings only)
  - people with fewer children linked in all their families than their own NCHI line gives, and people with one surname and one full birth date
    if one record gives more given names (lists for review)
  - DATE, PLAC, AGE, CAUS, PAGE and QUAY lines directly under a person or family, and DATE or PLAC under a name or link (warnings only)
  - an event with two DATE or PLAC lines, as after a lost event line, and names with Latin and Cyrillic letters in one word (warnings only)
  - numeric, future, impossible, spelled-out, month-first or unknown-month dates, note text read as a tag, note lines on
    the wrong level, competing versions, login details in links and two families with the same couple (warnings only)
  - dates that the checks cannot read, with the BET form of a quarter or a year range, a qualifier without a date, years cut short such as 187?, mistyped such as 188O or split such as 18 80, ranges that end before they start, names, places and titles damaged by a wrong character conversion,
    a missing version and two birth families for one person (warnings only)
  - a tree in a declared code page other than the Western ones, such as WINDOWS-1251 or WINDOWS-1257, with the code page that the check used and words that
    do not look right in it (warnings only)
  - a declared character set that does not match the bytes, an ANSEL, ANSI, unknown or undeclared set that leaves letters uncertain, and bytes that are not valid
    UTF-8 (warnings only)
  - GEDCOM 5.5.1 / 7.0 structural warnings (HEAD/TRLR, CONC/SNOTE, UTF-8 CONC splits, >255 chars, @ escaping, Julian date portability)
  - individuals and families that no family or individual points to, and people linked only as associates, also by _ASSO or _SHAR
  - family groups that no link joins to the largest one
  - events (BIRT, CHR, DEAT, BURI, MARR, ...) and names without a SOUR citation, except denied events and blank, unknown or hidden names.
    A cited birth or baptism also covers the given name of its person
  - facts cited only to another family tree or family site, and citations without a page, entry, record number or record link, with counts by event type above a long list.
    A long list of facts without a citation starts with the births, marriages and deaths
  - possibly living people (by default born in the last 110 years; recent birth, christening or baptism without affirmative death or burial), with the years used
  - people not assessed for privacy (no usable birth date and no confirmed death), and apart from them the people with an own event before the privacy window and no later event of their own or their family
  - families with a dated, placed, cited or pictured marriage, divorce or other event, a note or a separation tag, and a spouse who may be
    living
  - people with two birth or two death dates that disagree (hints for review only)
  - events that one person or family holds twice with the same date and place, source records with one title and author, and source records that
    nothing cites (hints for review only)
  - names whose GIVN or SURN line gives another name (warnings only), and families with fewer or more children linked than NCHI records
  - lines with a phone, email or identity number, DNA or medical facts and the address of the submitter, without the value,
    and email addresses, phone numbers, identity numbers and DNA kit numbers inside notes, facts, addresses, citations, source titles, custom tags and the file header
  - web pages of people who may be living, and notes, titles, pages, facts and custom tags that give a birth within the privacy window, also as "(1988- )"
  - notes and facts that say that a named person lives or is still alive, without the text
  - people with a hidden name whose record still holds facts, notes or photos
  - records marked confidential or private, also with _PRIV or the flags of Family Historian, and paths in media links, notes, pages and custom tags that can show a user or disk name
  - child links whose family and birth both lack a citation, except those of living children with a hidden name, and people who share a name, also in another order, without accents or in old Russian letters, and a full birth date, or a full christening date if no birth has a date
  - children of one couple who share a name and a birth year, and children who share given names and a birth or baptism date if not each record gives a surname (lists for review)
  - with --baseline OLD.ged: record changes, new family links with the names, places with added parts, added facts with their date, place and cited page, notes, pictures and associates, notes with more text, facts that gained a first or further citation, cited facts with a changed value, names that gained a part, replaced titles of cited sources, the numbers of uncited facts and child links before and after, people who left the privacy review, removed facts with their date, place or value, notes, family links, adoption marks, associates, register IDs,
    privacy marks, date qualifiers, citations, pages, custom tags, media links and source details, texts cut short,
    replaced dates, places, names, deleted parts of names, occupations, titles, notes, sexes, register IDs, associates, pages, quality marks and transcripts, roles of associates, call numbers and offices lost from a source, texts, file names and name parts that still name a redacted person, program IDs and time stamps that an export dropped, sources, facts, notes, media and register IDs lost with a removed person or family, a changed version or character set, renumbered IDs, two identical files, new format and chronology warnings, reused IDs, new people for privacy review, changed records that no other list explains, and records left out
    of the comparison, or reasons to skip an unreliable comparison

Order, age and conflict warnings end with the dates that they compare. In JSON, dates_in_warnings gives the date under each line number.
A line "Names" under these lists, under the removed facts and under the lists of children and possible duplicates names the people, except private ones. An uncited child link names its child itself. With --baseline, the comparison comes after the errors,
and the lists for the whole tree show only their counts. --json keeps them.
The comparison hides a record or an event that either file marks as private. An added or removed fact of a person or couple who may be living shows only its tag and line. The lists for the whole tree follow the marks of the new file.
The text output counts the lists without findings on one line, and it ends with the number of errors and warnings, the exit code, the open privacy counts and the losses against a baseline. With --json,
the key summary holds the same line and its numbers. Over 40 format
warnings are grouped by kind there. With --case-dir, it also names established parent and spouse rows that the tree lacks,
legal or household parent rows that the tree shows as birth, people whom the register marks as merged, excluded or rejected,
REFN values that join two different names, have no row or give a register ID in another form, couples with only one mapped spouse, parent rows in the wrong direction, registered relatives whom the tree lacks, people whom the register calls living or unknown although the tree gives a death, people whom it does not call deceased (but not those with a birth_estimate over 110 years ago, if neither file gives a sign of life), established births, deaths and marriages in event-register.csv that the tree dates otherwise or not at all, event dates that it cannot read, and
established baptisms, burials and emigration there that the tree dates otherwise.
With --kinship ID ID, it only says how two people are related: the name of the relation both ways, the path person by person, the
shared ancestors, half, adoptive, foster, step and marriage links, each further way, and each link without a citation. It leaves out the name in a record marked confidential or private,
and the links of a family so marked. With --json, the key kinship
holds the answer.
With --list-gaps ID, it only lists where the known lines of one person end: each ancestor whose father, mother or both are missing, the nearest generation
first, with the dated or placed events, spouses, marriages and children, and with the lines of the uncited parent links on the way to that ancestor, and with the father's or mother's side from the grandparents up. It counts people who may be living, and people in records marked
confidential or private, and does not name them. It does not follow the parent links of a family so marked. With --json, the key gaps holds the list.
Exit code 1 for parse, structural integrity or case register errors. Warnings alone return 0.
Exit code 2 for invalid arguments or an unreadable input or baseline.

Usage:
  python3 scripts/gedcom_check.py tree.ged
  python3 scripts/gedcom_check.py tree.enriched.ged --baseline tree.ged --json
  python3 scripts/gedcom_check.py tree.ged --kinship @I1@ @I9@
  python3 scripts/gedcom_check.py tree.ged --list-gaps @I1@
  python3 scripts/gedcom_check.py tree.ged --list-sources @I12@
  python3 scripts/gedcom_check.py tree.ged --list-sources P-0001
"""
from __future__ import annotations

import argparse
import codecs
import csv
import gc
import hashlib
import json
import re
import sys
import unicodedata
from bisect import bisect_left, bisect_right
from calendar import monthrange
from collections import Counter, defaultdict, deque, namedtuple
from datetime import date, timedelta
from functools import lru_cache
from heapq import heappop, heappush
from itertools import combinations
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import unquote

ESTABLISHED_REL_STATUSES = {
    "proven", "probable", "single-source", "corroborated", "strongly-corroborated",
}

SHARING_YEARS = 110  # the privacy rule for births before a tree is shared
LINE_RE = re.compile(r"^(\d+)\s+(?:(@[^@]+@)\s+)?([A-Za-z0-9_]+)(?:\s(.*))?$")
POINTER_RE = re.compile(r"@(?!#)[^@\s]+@")
EVENT_TAGS = {"BIRT", "CHR", "BAPM", "DEAT", "BURI", "CREM", "MARR", "DIV", "ADOP",
              "IMMI", "EMIG", "NATU", "CENS", "RESI", "OCCU", "EVEN", "WILL", "PROB"}
MORE_CITEABLE_TAGS = {
    "ANUL", "BARM", "BASM", "BLES", "CAST", "CHRA", "CONF", "DIVF", "DSCR", "EDUC", "ENGA", "FACT", "FCOM", "GRAD",
    "IDNO", "MARB", "MARC", "MARL", "MARS", "NATI", "NCHI", "NMR", "ORDN", "PROP", "RELI", "RETI", "SSN", "TITL",
}
CITEABLE_TAGS = EVENT_TAGS | MORE_CITEABLE_TAGS | {"NAME"}
RECORD_TAGS = {"INDI", "FAM", "SOUR", "REPO", "NOTE", "OBJE", "SNOTE", "SUBM"}
POINTER_TARGETS = {
    "FAMC": "FAM", "FAMS": "FAM",
    "HUSB": "INDI", "WIFE": "INDI", "CHIL": "INDI", "ASSO": "INDI", "ALIA": "INDI",
    "SUBM": "SUBM", "ANCI": "SUBM", "DESI": "SUBM", "SUBN": "SUBN",
    "SOUR": "SOUR", "REPO": "REPO", "OBJE": "OBJE", "NOTE": "NOTE", "SNOTE": "SNOTE",
}
YEAR_RE = re.compile(r"(\d{4})")
_WORD_RE = re.compile(r"[^\W_]+")
# 1924-30 and 1924/35, but no day such as 1924-05-30 and no start of 30 MAY 1925.
SHORT_RANGE_RE = re.compile(r"(?<!\d)(\d{4}) ?[-–/] ?(\d{1,2})(?!\d| ?[-–/.] ?\d| (?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)\b)")
GREGORIAN_DATE_RE = re.compile(
    r"(?:(?:@#DGREGORIAN@|GREGORIAN) )?(?:(?:([0-9]{1,2}) )?([A-Z]{3}) )?([0-9]{4})"
)
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
NAMED_MONTH_RE = re.compile(r"(?:(?:@#DGREGORIAN@|GREGORIAN) )?[0-9]{1,2} ([^\W\d_]{3,})\.? [0-9]{4}")
# Two parts count only as month and year: 1699/00 is a dual year and 1860-61 is a range.
NUMERIC_DATE_RE = re.compile(
    r"(?<![\d./-])(?:\d{1,4} ?([./-]) ?\d{1,2} ?\1 ?\d{1,4}|\d{1,2}[./-]\d{4})(?![\d/])"
)
JULIAN_DAY_RE = re.compile(r"(?:@#DJULIAN@|JULIAN) ?(?=[0-9]{1,2} [A-Z]{3} [0-9]{4}\Z)")
ABOUT_DATE_RE = re.compile(r"(@#D(?:JULIAN|GREGORIAN)@ )?(?:ABT|EST|CAL) ")
DAY_DATE_RE = re.compile(r"(?:(?:@#DGREGORIAN@|GREGORIAN|@#DJULIAN@|JULIAN) )?([0-9]{1,2}) ([A-Z]{3}) ([0-9]{4})(/[0-9]{2,4})?")
SPELLED_DATE_RE = re.compile(
    r"(?:@#D(?:GREGORIAN|JULIAN)@ )?(?:(?P<ABT>ABOUT|AROUND|CIRCA|APPROX(?:IMATELY)?|CA|C|~|ABT\.)|(?P<BEF>BEFORE|BEF\.)|(?P<AFT>AFTER|AFT\.)"
    r"|(?P<BET>BETWEEN|BET\.)|(?P<EST>ESTIMATED|EST\.)|(?P<CAL>CALCULATED|CAL\.))(?![^\W\d_])\.? ?.*[0-9]{3}"
)
ENGLISH_MONTH = (r"(?:JAN(?:UARY)?|FEB(?:RUARY)?|MAR(?:CH)?|APR(?:IL)?|MAY|JUNE?|JULY?|AUG(?:UST)?|SEPT?(?:EMBER)?"
                 r"|OCT(?:OBER)?|NOV(?:EMBER)?|DEC(?:EMBER)?)")
CUT_YEAR_RE = re.compile(rf"(?<![\w./-])[0-9]{{1,2}}\.? {ENGLISH_MONTH}\.? ['’]?[0-9]{{2}}(?![\w/])")
# A year with five digits, or with the letter O, l or I in place of a digit. The Cyrillic О and І look the same.
MISTYPED_YEAR_RE = re.compile(
    rf"(?:\A|(?<![^\W_])(?:{ENGLISH_MONTH}\.?|ABT|EST|CAL|BEF|AFT|BET|AND|FROM|TO) )(?:[0-9]{{5,6}}|(?=[0-9OILОІ]{{0,6}}[OILОІ])(?=[OILОІ]{{0,6}}[0-9][OILОІ]{{0,6}}[0-9])[0-9OILОІ]{{4,8}})(?= (?:AND|TO) |\Z)")
# "5 MAY 188 0" and "18 80", in a text without a year of four digits.
SPLIT_YEAR_RE = re.compile(
    rf"\A(?:(?:ABT|EST|CAL|INT|BEF|AFT|FROM|TO) )?(?:(?:[0-9]{{1,2}} )?{ENGLISH_MONTH}\.? )?(?:1 ?[5-9]|2 ?0) ?[0-9] ?[0-9]\Z")
ERA_RE = re.compile(
    r"(?<![^\W_])(?:B\.? ?C(?:\.? ?E)?|A\.? ?D|C\.? ?E|(?:P\.? ?)?N\.? ?E|(?:V|N|VOR|NACH)\.? ?CHR(?:ISTUS|ISTI)?|J\.? ?-? ?C|Н\.? ?[ЭЕ]|Р\.? ?Х)(?![^\W_])")
MONTH_ORDER_RE = re.compile(
    rf"\b{ENGLISH_MONTH}\.? [0-9]{{1,2}}(?:ST|ND|RD|TH)?(?:, ?| )[0-9]{{4}}\b|\b[0-9]{{1,2}}([-./]){ENGLISH_MONTH}\1[0-9]{{4}}\b"
)
OTHER_CALENDAR_RE = re.compile(r"@#D(?!GREGORIAN|JULIAN)|\b(?:HEBREW|FRENCH_R)\b")
_DATE = (r"(?:(?:@#D(?:GREGORIAN|JULIAN)@|GREGORIAN|JULIAN) )?(?:(?:[0-9]{1,2} )?(?:" + "|".join(MONTHS)
         + r") )?[0-9]{1,4}(?:/[0-9]{2,4})?(?: ?B\.?C\.?(?:E\.?)?)?")
GEDCOM_DATE_RE = re.compile(
    rf"(?:@#D(?:GREGORIAN|JULIAN)@ )?(?:(?:(?:ABT|EST|CAL|INT|BEF|AFT|FROM|TO) )?{_DATE}|BET {_DATE} AND {_DATE}|FROM {_DATE} TO {_DATE})")
DATE_RANGE_RE = re.compile(r"(?:BET (.+?) AND|FROM (.+?) TO) (.+)")
SLASH_YEAR_RE = re.compile(r"(?<![0-9])([0-9]{3,4})/([0-9]{2,4})(?![0-9])")
RANGE_END_RE = re.compile(
    r"(?:(?:@#D)?(GREGORIAN|JULIAN)@? )?(?:(?:([0-9]{1,2}) )?(" + "|".join(MONTHS) + r") )?([0-9]{3,4})(/[0-9]{2,4})?")
ROMAN_MONTHS = "I II III IV V VI VII VIII IX X XI XII".split()
ROMAN_MONTH_RE = re.compile(
    r"\b(?:([0-9]{1,2})[ ./-]{1,2})?(I{1,3}|I[VX]|VI{0,3}|XI{0,2})[ ./-]{1,2}(?=[0-9]{4}\b)")
DATE_QUALIFIER_RE = re.compile(r"(?:@#D(?:GREGORIAN|JULIAN)@ )?(ABT|EST|CAL|INT|BEF|AFT|BET|FROM|TO) ")
FOREIGN_QUALIFIER_RE = re.compile(
    r"(?:(?P<ABT>OKOŁO|OKOLO|OK|UM|ETWA|CCA|VERS|ENVIRON|ОКОЛО|ОК|ПРИМЕРНО|БЛИЗЬКО|БЛ|ПРИБЛИЗНО"
    r"|HACIA(?: EL)?|ALREDEDOR DE|CERCA D[EO]L?|INTORNO AL?|VERSO(?: IL)?|POR VOLTA DE"
    r"|OMSTREEKS|OMKRING|NOIN|KOLEM|[ÎI]N JUR(?:UL)?(?: DE| ANULUI)?|ΠΕΡ[ΊΙ]ΠΟΥ)"
    r"|(?P<BEF>PRZED|DO|VOR|AVANT|ДО|ПЕРЕД|ANTES(?: D[EO]L?)?|PRIMA(?: DEL?)?"
    r"|VOOR|FÖRE|FØR|ENNEN|PŘED|[ÎI]NAINTE(?: DE)?|ΠΡΙΝ(?: ΑΠ[ΌΟ])?(?: ΤΟ)?)"
    r"|(?P<AFT>PO|NACH|APRÈS|ПОСЛЕ|ПІСЛЯ|DESPU(?:É|E\u0301?)S(?: DEL?)?|DOPO(?: IL)?|DEPOIS(?: D[EO])?"
    r"|EFTER|ETTER|NA(?= \D{0,20}\d)|DUPĂ|DUPA|PĒC|PÄRAST|ΜΕΤ[ΆΑ](?: ΤΟ)?|SONRA|NAKON|СЛЕД|JÄLKEEN))(?![^\W\d_])\.? ?")
# A date in capitals with a start and no end, apart from AFT and FROM.
OPEN_END_RE = re.compile(
    r"\A(?:[>≥]|(?:NOT BEFORE|NO EARLIER THAN|NIE WCZEŚNIEJ|NICHT VOR|НЕ РАНЕЕ|НЕ РАНЬШЕ|НЕ РАНІШЕ"
    r"|NO ANTES DE|NÃO ANTES DE|NON PRIMA DEL?|PAS AVANT)\b"
    r"|(?:SINCE|SEIT|DEPUIS|OD|С|З|ВІД)(?![^\W\d_])(?!.* (?:TO|UNTIL|TILL|DO|BIS|JUSQU\w{0,3}|À|AU|ПО|ДО)\b)"
    r"|(?:DESDE|[AÀ] PARTIR D[EUO]L?|A PARTIRE DAL?|DAL)(?![^\W\d_])(?!.* (?:HASTA|AL?|ATÉ|FINO|JUSQU\w{0,3}|AU)\b)"
    # The Italian "fra 1905 e 1910" means between.
    r"|(?:FRÅN(?: OCH MED)?|VANAF|FRA)(?![^\W\d_])(?!.* (?:TILL?|TOT|T/M|T\.?O\.?M|EN MET|ED?)\b))"
    r"|\d ?\+\W*\Z|\d (?:(?:OR|AND) (?:LATER|AFTER)|ONWARDS?|(?:LUB|I) PÓŹNIEJ|(?:ODER|UND) SPÄTER|(?:ИЛИ|И) ПОЗЖЕ|(?:АБО|І) ПІЗНІШЕ)\b"
    r"|\d(?:\.? (?:UTÁN|JÄLKEEN)|(?:['’]?[DT][AE]N)? SONRA(?:SI)?)\b")
DECADE_RE = re.compile(r"(?<!\d)(\d{3}0)(?:(['’]?S)|-?ER|-?(?:Е|Х|ЫЕ|ЫХ|ТІ|ТИХ))(?![^\W_])")
CUT_DECADE_RE = re.compile(r"(?<![\w./-])(?:1\d|20)(?:\d[?_*X-]|[?_*X]{2}|--|\.\.)(?!\w| ?\d)")
# A phrase with a doubt or the old calendar beside a date makes the day or year unsure.
DATE_DOUBT_RE = re.compile(
    r"\?|~|±|\b(?:uncertain|unsure|unclear|estimat\w*|approx\w*|about|around|circa|ca|c|abt|est|cal|calculated|probabl[ey]|possibl[ey]|perhaps|maybe|presum\w*"
    r"|assum\w*|guess\w*|likely|doubt\w*|unknown|illegible|or|between|before|after|not|old style|o\. ?s|julian"
    r"|niepewn\w*|oko[łl]o|ok|szacun\w*|prawdopodobn\w*|możliw\w*|przypuszcz\w*|chyba|lub|albo|między|przed|po|nie|nieczyteln\w*|starego stylu"
    r"|unsicher\w*|ungefähr|etwa|um|geschätzt\w*|vermutlich\w*|wahrscheinlich\w*|möglich\w*|wohl|oder|zwischen|vor|nach|nicht|unleserlich\w*|alten stils"
    r"|environ|vers|peut-être|probablement|incertain\w*|estimée?|ou|entre|avant|après"
    r"|около|ок|примерн\w*|приблизительн\w*|вероятн\w*|возможн\w*|предположительн\w*|неточн\w*|или|между|до|после|не|неразборчив\w*|ст\. ?ст|старый стиль|старого стиля"
    r"|близько|бл|приблизн\w*|ймовірн\w*|можлив\w*|орієнтовн\w*|імовірн\w*|або|між|після|старого стилю)\b"
    r"|\bst\. ?st\b", re.I)
# "um 10 Uhr" and "po południu" name the time of day and leave the date sure.
TIME_OF_DAY_RE = re.compile(
    r"(?:\b(?:um|at|about|around|около|близько|о|в) )?\b\d{1,2}(?:[:.]\d\d)? ?(?:uhr|o['’]clock|[ap]\.? ?m\b|час(?:а|ов|ів|у)?\b|годин\w{0,2})"
    r"|\b(?:po południu|przed południem|po północy|przed północą|(?:nach|vor) (?:mittag|mitternacht)|(?:after|before) (?:noon|midnight)|après[- ]midi"
    r"|(?:после|до) (?:полудня|полуночи)|(?:після|до) (?:обіду|полудня|опівночі))\b", re.I)
OLD_CALENDAR_RE = re.compile(r"@#D([A-Z ]{1,20})@", re.I)
CALENDAR_WORDS = {"GREGORIAN": "GREGORIAN", "JULIAN": "JULIAN", "HEBREW": "HEBREW", "FRENCH R": "FRENCH_R"}
# Repeat a date in advice only if it holds nothing but date words.
PLAIN_DATE_RE = re.compile(r"(?:(?:[0-9]{1,4}(?:/[0-9]{2,4})?|[A-Z]{3}|VEND|BRUM|FRIM|NIVO|PLUV|VENT|GERM|FLOR|PRAI|MESS|THER|FRUC|GREGORIAN|JULIAN|HEBREW|FRENCH_R|FROM|TO|COMP|BCE|B\.C\.)(?: |$))+")
BIRTH_TIES = {"natural", "biological", "birth"}
BIRTH_ROLE_RE = re.compile(r"(?<!not )(?<!non-)\b(?:natural|biological|birth)\b", re.I)
OTHER_ROLE_RE = re.compile(r"\b(?:legal|household|adopt|step|foster|guardian)", re.I)
# These custom tags hold a record number or a time stamp of the program.
PROGRAM_TAG_RE = re.compile(r"_(?:\w*ID|UPD\w*|CREA\w*|CH(?:AN|NG)\w*|MOD\w*|PRIM\w*|RIN|SORT\w*|COLOU?R)")
# These IDs and time stamps of a program go with most exports, so a comparison counts them once.
LOST_STAMP_RE = re.compile(
    r"\A([^:]+): (?:\w+ )?(_(?:UPD\w*|[A-Z]{0,5}ID|(?:PHOTO_|PARENT)?RINS?|CREA\w*|CH(?:AN|NG)\w*|MOD\w*))(?: \(baseline line (\d+)\))?\Z")
MARK_TAGS = {"ASSO", "REFN", "RESN", "ALIA", "SEX"}
# A record of a hidden person can keep these lines.
HIDDEN_RECORD_TAGS = {"NAME", "SEX", "FAMC", "FAMS", "REFN", "RESN", "CHAN", "RIN", "UID", "EXID", "AFN", "RFN", "SUBM", "_LIVING", "_FLGS", "_PRIV", "_PRIVATE", "__PRIVATE"}
OTHER_LOST_TAGS = {"BAPL", "CONL", "ENDL", "INIL", "SLGC", "SLGS", "WWW", "URL", "EMAIL", "PHON", "FAX", "ADDR", "AFN", "RFN", "EXID", "ANCI", "DESI"}
CONTACT_TAGS = {"PHON", "PHONE", "EMAIL", "EMAI", "FAX", "SSN", "IDNO"}
OFFICE_CONTACT_TAGS = {"PHON", "PHONE", "EMAIL", "EMAI", "FAX"}  # Under a repository, these belong to the archive.
WEB_TAGS = {"WWW", "URL"}
CONTACT_TEXT_TAGS = CITEABLE_TAGS | {"NOTE", "SNOTE", "TEXT", "PAGE", "TITL", "AUTH", "PUBL", "ADDR", "COPR", "SOUR", "CAUS", "AGNC", "PLAC", "TYPE", "PHRASE"}
# Without a text, a line with one of these tags holds nothing to review.
BARE_TAGS = {"BIRT", "CHR", "BAPM", "DEAT", "BURI", "MARR", "FAMS", "FAMC", "HUSB", "WIFE", "CHIL"}
# A text under these tags, or under a custom tag, can give the birth of a living person.
BIRTH_TEXT_TAGS = {"NOTE", "SNOTE", "TEXT", "TITL", "ABBR", "PAGE", "SOUR", "EVEN", "FACT", "OCCU", "DSCR", "EDUC", "RESI", "TYPE", "CAUS"}
# A transcript or a title can hold an old text in the present tense.
LIVING_TEXT_TAGS = {"NOTE", "SNOTE", "EVEN", "FACT", "DSCR", "RESI"}
# A text under these tags can still name a person whom the tree now hides.
OLD_NAME_TAGS = (CONTACT_TEXT_TAGS | {"FILE", "WWW"}) - {"NAME"}
OTHER_NAME_TAGS = {"NICK", "ALIA", "_AKA", "_ALIA", "_ALIAS", "_NICK", "_NAME", "_MARNM", "_RUFNAME"}
NOT_MARKED = {"N", "NO", "0", "FALSE"}
CONTACT_TYPE_RE = re.compile(
    r"\b(?:e-?mail|(?:tele|mobile )?phone|mobile|telefon\w*|social security|ssn|pesel|passport|paszport|reisepass|personalausweis"
    r"|identity (?:card|number)|dowód osobisty|телефон|паспорт|снилс|инн|іпн"
    r"|teléfonos?|téléphones?|correo (?:electrónico|electronico)|courriel|adresse électronique|posta elettronica|cellulare|pasaporte|passeport|passaporto"
    # In capitals only, because "dni" means days in Polish.
    r"|(?-i:DNI|D\.N\.I)|documento (?:nacional )?de identidad|cédula de identidad|carte d['’]identité|carta d['’]identità|codice fiscale"
    r"|n[úu]m[eé]ro de (?:la )?(?:seguridad social|sécurité sociale))\b", re.I)
SENSITIVE_TAGS = {"_DNA", "_MDCL"}
# "Medical" and "health" also name schools, units and jobs, so they count alone or before a word for a condition.
SENSITIVE_TYPE_RE = re.compile(
    r"(?<![^\W_])(?:(?:mt|y|at|x|ft|ancestry)?-?dna|днк|adn|gedmatch|23andme|(?:haplog|гаплог)\w{3,8}"
    r"|(?:medical|health|genetic) (?:condition|history|info|information|record|data|fact|note|problem|issue|status|diagnosis|disorder|test)s?"
    r"|illness|disease|diagnos(?:is|e)|chorob[ay]|stan zdrowia|dane medyczne|krankheit|erkrankung|krankengeschichte|болезнь|заболевание|диагноз"
    r"|enfermedad(?:es)?|(?<!assurance )(?<!assurance-)(?<!caisse )maladies?|malatti[ae]|diagnóstico|diagnosi|diagnostic médical"
    r"|estado de salud|état de santé|stato di salute|historia clínica|dossier médical|cartella clinica"
    r"|хвороба|захворювання|діагноз)(?![^\W_])|\A\W*(?:medical|health)\W*\Z", re.I)
# The kind of a custom event can name an illness in any language, so only these plain words are shown.
PLAIN_KIND_WORDS = set((
    "military service draft enlistment discharge army navy war conscription education school university graduation degree emigration immigration migration arrival "
    "departure travel voyage passage passenger list land property purchase sale deed award medal honor honour census residence address move occupation employment job "
    "work retirement marriage engagement wedding baptism christening confirmation funeral obituary election office membership naturalization citizenship passport "
    "tax will probate inheritance publication of and the a in to "
    "służba wojskowa wojsko pobór wojna edukacja szkoła wykształcenie studia matura emigracja imigracja migracja przyjazd wyjazd podróż ziemia majątek zakup sprzedaż "
    "nagroda odznaczenie medal order spis ludności zamieszkanie przeprowadzka zawód praca zatrudnienie emerytura ślub zaręczyny chrzest bierzmowanie pogrzeb nekrolog "
    "obywatelstwo paszport testament spadek i w do z "
    "военная воинская служба армия призыв война образование учеба учёба школа университет эмиграция иммиграция переезд прибытие отъезд земля имущество покупка продажа "
    "награда награждение медаль орден перепись проживание профессия работа пенсия брак свадьба помолвка крещение похороны некролог гражданство паспорт завещание наследство и в на "
    "військова служба армія призов війна освіта навчання університет еміграція імміграція переїзд прибуття від'їзд майно купівля продаж нагорода нагородження перепис "
    "проживання професія робота пенсія шлюб весілля заручини хрещення похорон некролог громадянство заповіт спадщина і у "
    "militär militärdienst wehrdienst kriegsdienst krieg einberufung ausbildung schule studium universität auswanderung einwanderung ankunft abreise reise umzug land "
    "grundbesitz kauf verkauf auszeichnung orden medaille volkszählung wohnort wohnsitz beruf arbeit ruhestand hochzeit heirat verlobung taufe konfirmation beerdigung "
    "begräbnis nachruf einbürgerung staatsbürgerschaft reisepass erbe und der die das in").split())
NAME_PARTS = {"NAME", "NPFX", "GIVN", "NICK", "SPFX", "SURN", "NSFX", "ROMN", "FONE", "TRAN"}
UNKNOWN_NAMES = {"unknown", "nn", "n.n", "unnamed", "nieznany", "nieznana", "nieznane", "bezimienny", "bezimienna", "unbekannt", "inconnu",
                 "inconnue", "неизвестный", "неизвестная", "неизвестно", "невідомий", "невідома", "невідомо"}
# A name with one of these words is redacted. evidence_audit.py keeps a list of the same kind in HIDDEN_NAME_WORDS.
HIDDEN_NAMES = set((
    "living private redacted withheld anonymous hidden confidential x xx xxx żyjący żyjąca żyjące prywatny prywatna prywatne ukryty ukryta ukryte lebend lebende lebender "
    "privat private privater vertraulich vivant vivante privé privée confidentiel viviente privado privada oculto oculta vivente privato privata levend levande levende nulevende "
    "живой живая живущий живущая частное частный частная скрыто скрыт скрыта приватно живий жива приховано žijící soukromé").split())
# A date or place that holds only these words, and at least one of MISSING_WORDS, gives no fact.
MISSING_WORDS = {word for name in UNKNOWN_NAMES for word in name.split(".")} | {
    "unk", "unkn", "none", "no", "not", "n", "na", "missing", "00", "0000", "nie", "brak", "nieznanego", "nicht", "keine", "unbekanntes", "unbekannter",
    "ohne", "неизвестна", "неизвестен", "нет", "не", "невідомий", "невідоме", "немає", "non", "desconocido", "desconocida", "sconosciuto", "sconosciuta",
    "private", "withheld", "confidential", "hidden", "redacted", "prywatne", "prywatny", "prywatna", "poufne", "ukryte", "privat", "vertraulich", "privé", "privée",
    "confidentiel", "приватно", "скрыто", "конфиденциально", "приховано", "конфіденційно",
    "desconoce", "desconocidos", "ignorado", "ignorada", "desconhecido", "desconhecida", "sin", "tbd", "неустановлено", "невстановлено", "nieustalone", "nieustalony",
    # In small letters by str.casefold, a Greek word ends with σ.
    "okänd", "okänt", "okända", "ukjent", "ukendt", "onbekend", "onbekende", "ismeretlen", "necunoscut", "necunoscută", "neznámé", "neznámý", "neznámá", "neznámo", "neznáme",
    "nežinoma", "nežinomas", "nezināms", "nezināma", "teadmata", "tundmatu", "tuntematon", "άγνωστο", "άγνωστοσ", "άγνωστη", "αγνωστο", "անհայտ", "უცნობი", "უცნობია", "לא", "غير", "مجهول",
    "不明", "不詳", "不详", "未知", "bilinmiyor", "bilinmeyen", "nepoznato", "nepoznat", "nepoznata", "непознато", "непознат", "невядома"}
# Some of those words are also surnames, and N is also an initial.
NO_NAME_WORDS = (MISSING_WORDS | UNKNOWN_NAMES) - {"n", "na", "nie", "no", "non", "none", "not", "sin", "brak", "ohne"}
# These words join two surnames in one NAME.
NAME_JOINERS = set("née né nee geb geboren geborene geborener born formerly alias aka vel recte genannt dit dite z domu de domo ur urodzona roz rozená урождённая урожденная урожд рожд".split())
MISSING_FILLERS = {
    "a", "date", "place", "location", "year", "of", "death", "burial", "cause", "age", "known", "recorded", "given", "stated", "available", "found", "data",
    "info", "information", "details", "record", "miejsce", "rok", "danych", "wiadomo", "zgonu", "śmierci", "datum", "ort", "bekannt", "angabe", "angaben", "daten",
    "дата", "место", "данных", "сведений", "известно", "смерти", "місце", "даних", "відомостей", "відомо", "смерті", "connu", "connue",
    "consta", "se", "sabe", "el", "la", "de", "muerte", "fallecimiento", "defunción", "lugar", "fecha", "datos", "información", "lieu", "décès", "luogo", "noto", "nota", "установлено", "встановлено", "указано", "указана",
    "вказано", "ustalono", "podano", "ermittelt", "angegeben", "précisé", "établi",
    "plats", "plaats", "sted", "hely", "loc", "místo", "miesto", "paikka", "koht", "vieta", "τόποσ", "mjesto", "място", "ידוע", "מקום", "معروف", "مكان"}
MISSING_OR_FILLERS = MISSING_WORDS | MISSING_FILLERS
NAME_PARTICLES = {"de", "da", "di", "do", "dos", "du", "del", "della", "la", "le", "van", "von", "der", "den", "af", "av", "zu", "dr", "mr", "mrs"}
# Two unnamed children of one birth are no duplicate.
UNNAMED_CHILDREN = {"infant", "baby", "child", "son", "daughter", "boy", "girl", "twin", "stillborn", "syn", "córka", "dziecko", "kind", "sohn",
                    "tochter", "knabe", "mädchen", "totgeburt", "сын", "дочь", "ребенок", "ребёнок", "младенец", "син", "донька", "дитина",
                    "немовля"}
# A help address in the header belongs to the maker of the program.
SERVICE_MAIL_RE = re.compile(r"(?:help|helpdesk|support|sales|no-?reply)@", re.I)
_PHONE_GAP = r"[\s().\-–‑/]"
# A plus sign can mark a death date, and a call can have a date. An act or a range of years is no phone number either.
_NO_PHONE = (r"(?!\d{1,2}[ ./-]\d{1,2}[ ./-](?:1[5-9]|20)\d\d(?!\d)|(?:0?[1-9]|[12]\d|3[01])([./-])(?:0?[1-9]|1[0-2])\{G}\d\d(?![ ./-]?\d)"
             r"|(?:1[5-9]|20)\d\d[ ./-]\d{1,2}[ ./-]\d{1,2}(?!\d)"
             r"|(?:1[5-9]|20)\d\d ?[ –/-] ?(?:1[5-9]|20)?\d\d(?!\d)|\d{1,6}/(?:1[5-9]|20)\d\d(?!\d)|\d{1,3}\.\d{4})")
_PHONE_FILLER = r"\W{0,4}(?:(?:nr|no|num|number|numer|nummer|номер|is|kom|mob|моб|home|work|dom|privat)\b\W{0,4}){0,2}"
PHONE_RE = re.compile(
    rf"(?<![\w+])\+\s{{0,2}}{_NO_PHONE.replace('{G}', '1')}[1-9](?:{_PHONE_GAP}{{0,3}}\d){{7,14}}(?!\d)"
    rf"|(?<![^\W_])(?:t[eé]l(?:[eéè]f[oóô]n(?:[aeou]|nummer|nr|szám)?|efoon(?:nummer)?|[eé]phone|em[oó]vel)?|phone|mobile|fax|тел(?:ефон[ау]?)?"
    rf"|(?:tlf|tfn)(?:nr)?|(?:mobil|mobiel|handy)(?:nummer|nr)|mobiltelefon(?:nummer)?|whats ?app|puh(?:elin(?:numero)?)?|τηλ(?:[έε]φωνο)?|טלפון|טל['׳]|هاتف){_PHONE_FILLER}{_NO_PHONE.replace('{G}', '2')}"
    rf"\d(?:{_PHONE_GAP}{{0,3}}\d){{5,14}}(?!\d)"
    # These words also name a commission, a room or a skill, so they need a full mobile number.
    rf"|(?<![^\W_])(?:kom(?:órk[aięo]\w?)?|cell?|mob|handy|моб|mobil|mobiel|m[oó]vil|cellulare|celular|portable|gsm|matkapuhelin|κιν(?:ητ[όο])?|נייד){_PHONE_FILLER}{_NO_PHONE.replace('{G}', '3')}\d(?:{_PHONE_GAP}{{0,3}}\d){{8,14}}(?!\d)", re.I)
# Each phone number holds six digits near each other. This quick test spares most lines the slow search.
SIX_DIGITS_RE = re.compile(rf"\d(?:{_PHONE_GAP}{{0,3}}\d){{5}}")
EMAIL_RE = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@@?(?:[\w-]{1,63}\.){1,8}[^\W\d_]{2,24}\b")
FULL_PATH_RE = re.compile(r"(?:file:/*)?[a-z]:[\\/]|\\\\[^\\/]|(?:file:(?://(?:localhost)?)?)?/(?:(?:users|home|volumes|mnt)/[^/\s]|(?:run/)?media/[^/\s][^/\n]{0,80}/[^/\n]{1,80}/)"
                          r"|(?<![^\s\"'(])~/[^/\s]", re.I)
# In a text, a path stands after a space, a quote, a bracket or a mark such as the colon in "scan: C:\\Users".
TEXT_PATH_RE = re.compile(rf"(?<![^\s\"'“„«(\[<:=,;])(?:{FULL_PATH_RE.pattern})", re.I)
_ID_FILLER = r"(?:\W{0,3}(?:nr|no?|num|number|numer|nummer|номер|is|to|kit|id|seri(?:es|a|e)|сер[иі]я)(?![^\W_])){0,3}\W{0,4}"
# An identity word or a DNA site with a number beside it. A date, a range of years and the name of an index are no number.
IDENTITY_RE = re.compile(
    r"(?<![^\W_])(?:(?:pesel|ssn|social security|passport|paszport|reisepass|personalausweis|identity (?:card|number)|dowód osobisty|паспорт|снилс|инн|іпн|рнокпп"
    r"|(?-i:DNI)|pasaporte|passeport|passaporto|documento (?:nacional )?de identidad|cédula de identidad|carte d['’]identité|carta d['’]identità"
    r"|(?:seguridad social|sécurité sociale)|gedmatch|23andme|(?:ancestry|ft|my)? ?dna(?: test)?(?: kit)?|днк|adn)"
    rf"{_ID_FILLER}{_NO_PHONE.replace('{G}', '1')}(?:[^\W\d_]{{1,3}}[ -]?)?\d(?:[ .-]?\d){{5,14}}[A-Z]?(?![^\W_])"
    r"|kit\W{0,3}(?:(?:no|nr|number|id)\W{0,3})?[A-Z]{1,2}\d{6,7}(?![^\W_])|codice fiscale\W{0,4}[A-Z]{6}\d\d[A-Z]\d\d[A-Z]\d{3}[A-Z](?![^\W_]))", re.I)
# A word for "born". A short form such as "geb." also marks a maiden name, so a date must follow it at once.
BORN_RE = re.compile(
    r"(?<![^\W_])(?:born|date of birth|birth ?date|dob|urodzon[aey]|urodził[ao]?|data urodzenia|родил(?:ся|[ао]сь|ись|[аи])?|рожден[аы]?|рождён|дата рождения"
    r"|народи(?:вся|лася|лись|ла|в)|народжен(?:[аиі]|ий)|дата народження|geboren|geburtsdatum|date de naissance|nacid[oa]s?|nació|fecha de nacimiento|(?-i:nat[oa])|data di nascita"
    r"|nascid[oa]s?|nasceu|född|født|narozen[aáýy]?|született|geboortedatum)(?![^\W_])"
    r"|(?<![^\W_])(?:b\.|ur\.?|geb\.?|род\.?|нар\.|nar\.|née?s?|\*) ?(?=\d|(?:am|im|in|on|w|we|dnia|в|во|у|en|le|à|au|vers|about|abt|ca?|ok|около|ок)[. ])", re.I)
# A christening tells of a birth too. "He baptised 40 children" does not.
CHRISTENED_RE = re.compile(r"(?<![^\W_])(?:bapti[sz]ed|christened)(?![^\W_])"
                           r"(?! (?!as )(?:\w{1,20} ){0,2}(?:children|people|persons|infants|babies|souls|converts)(?![^\W_]))", re.I)
# "Olga Mill, b 1950" gives a birth, and "plot b 1950" none. The caller reads the name before the comma or bracket.
# Only a plain thing that opens the sentence, such as "The new church bell was". "The organist was" and "In Leeds church Olga Mill was" tell of a person.
CHRISTENED_THING_RE = re.compile(r"(?:\A|[.;!?]\s|\n)(?:The|A|An|Our|This)\s(?:(?:new|old|first|second|third|big|great|small|church|parish|town)\s){0,2}(?:bell|ship|vessel|church|chapel|organ|parish|town|society|building|boat)s?\s"
                                 r"(?:(?:of|in|at|for)\s(?:the\s|our\s)?[a-z]{1,20}\s)?(?:was|were|had\sbeen)\s\Z")
SHORT_BORN_RE = re.compile(r"[,(] ?b (?=\d|(?:in|c|ca|abt|about) )")
SHORT_DIED_RE = re.compile(r",? ?d (?=\d|(?:in|c|ca|abt|about) )")
BORN_AFTER_RE = re.compile(r"(?<!\d)(\d{4}),?\s{0,2}(?:г\. ?р(?![^\W_])|г(?:\.|ода?) ?рожд|р\. ?н(?![^\W_])|року народж)", re.I)
# "Ewa Mill (1988- )" gives a life without an end. The caller reads the name before the bracket.
OPEN_LIFE_RE = re.compile(
    r"\((?:\d{1,2}[. ]{1,2}(?:[^\W\d_]{3,12}|\d{1,2})[. ]{1,2})?(\d{4}) ?[-–—] ?(?:\?|\.{2,3}|…"
    r"|(?:living|alive|żyj\w{1,4}|lebt|lebend\w{0,2}|жив\w{0,4}|vivante?|vive|viviente|vivente|en vie)(?![^\W_])[^()\n]{0,40})? ?\)", re.I)
# A journal, a museum or a society has such years too.
PERIODICAL_RE = re.compile(
    r"(?<![^\W_])(?:rocznik|czasopism|gazet|kwartalnik|miesięcznik|tygodnik|biuletyn|zeszyt|journal|magazine|newspaper|bulletin|review|newsletter|quarterly|annals|yearbook|series"
    r"|zeitschrift|zeitung|jahrbuch|blätter|revue|журнал|газет|вестник|вісник|альманах|ежегодник|щорічник|museum|muzeum|музе|archiv|archiw|архив|архів|society|association|towarzystw|verein)", re.I)
# These whole words name a paper, a place or a register, so a title with one of them names no person.
TITLE_WORDS = set((
    "the old new family street house church parish register registers index list book books births baptisms persons people children county district city town village school cemetery club company "
    "times herald tribune post gazette chronicle news courier echo star voice guardian "
    "kurier dziennik przegląd głos życie słowo kronika wiadomości nowiny tygodnik ulica dom rodzina parafia parafii kościół księga księgi spis indeks lista rejestr urodzenia urodzeni osoby dzieci powiat gmina miasto wieś szkoła cmentarz stary nowy "
    "известия правда новости вестник голос жизнь слово хроника улица дом семья приход церковь книга список указатель метрическая рождения люди дети уезд село город школа кладбище старый новый "
    "вісті голос життя слово вулиця будинок родина парафія церква метрична список народження діти повіт село місто "
    "anzeiger nachrichten tageblatt blatt rundschau bote post straße haus familie kirche kirchenbuch gemeinde taufen geburten personen kinder verzeichnis register kreis stadt dorf schule friedhof alte neue").split())
PLACE_WORDS = {"in", "at", "w", "we", "в", "во", "у", "im", "am"}
RECENT_YEAR_RE = re.compile(r"(?:19|20)\d\d")
LONE_YEAR_RE = re.compile(r"(?<!\d)\d{4}(?!\d)")
# A new sentence or line that opens with a name is about somebody else.
NEXT_PERSON_RE = re.compile(r"(?:(?:\A|[^\W\d_]{3})[.;]\s+|\n\s*)(?!(?:He|She|They|Ona?|Он[а]?|Він|Вона|Er|Sie|Ihr|Ils?|Elles?)\b)(?=[^\W\d_])(?-i:[A-ZÀ-ÖØ-ÞĄĆĘŁŃŚŹŻČŠŽŘĚА-ЯЁІЇЄҐ])")
SENTENCE_END_RE = re.compile(r"[;!?]|[^\W\d_]{3}\.\s+[^\W\d_]")
DIED_AFTER_RE = re.compile(
    r"[†✝]|\+ ?(?=\d)|(?<![^\W_])(?:died|dead|deceased|killed|d\.|zm\.?|zmar\w{1,4}|zgin\w{1,4}|ум\.|умер\w{0,3}|помер\w{0,3}|погиб\w{0,3}|загин\w{1,4}|gest\.?|gestorben|verstorben|gefallen"
    r"|décéd\w{1,3}|morte?|mort[oa]|fallecid[oa]|murió|overleden|död|død|zemřel\w?)(?![^\W_])", re.I)
# "Born 1988, her mother died 1990" gives the death of another person.
# "Peter Mill lives in Leeds" and "Peter Mill is still alive" speak of today.
LIVES_NOW_RE = re.compile(r"(?<![^\W_])(?:is\s(?:(?:still|now|currently|presently)\s)?(?:alive|living)|(?:(?:still|now|currently|presently)\s)?lives\s(?:in|at|near|on|there|here|with)|(?:still|now|currently|presently)\slives)(?![^\W_])")
LIVING_NAME_RE = re.compile(r"((?:(?<![^\W_])[^\W\d_][^\W_]*[.\s'’-]{1,3}){0,3}(?<![^\W_])[^\W\d_][^\W_]*)[\s,]{0,3}(?:\([^()]{0,40}\))?\Z")
TEXT_BREAK_RE = re.compile(r"(?<!\b[^\W\d_])[.;!?](?=\s|\Z)|\n(?![^\W\d_A-Z])")
NO_PERSONS = set("i he she it they we you who the this that one each everyone everybody someone somebody anyone anybody nobody no none god christ jesus lord widow widower nephew niece uncle aunt cousin grandson "
                 "granddaughter grandfather grandmother farmer labourer now today also there here".split())
SAINT_WORDS = {"saint", "st", "sankt", "santa", "święty", "święta", "św"}
# An old year in the sentence before makes the text an old one only beside one of these words. "He emigrated in 1905" tells of the family.
OLD_TEXT_RE = re.compile(r"(?<![^\W_])(?:census(?:es)?|letters?|registers?|lists?|director(?:y|ies)|newspapers?)(?![^\W_])", re.I)
LIFE_TOLD_RE = re.compile(r"(?<![^\W_])(?:died|dead|death|born|birth|buried|b|d)(?![^\W_])", re.I)
KIN_WORDS = set((
    "her his their whose mother father parents husband wife brother sister son daughter jej jego ich matka ojciec mąż żona brat siostra syn córka её ее его их мать отец муж жена брат сестра сын дочь "
    "її його мати батько чоловік дружина син донька ihr ihre sein seine mutter vater mann frau bruder schwester sohn tochter sa mère père mari femme frère sœur fils fille not nie nicht не").split())
# "She was born 1930" repeats the birth of the person of the record.
PRONOUNS = set("he she they was were on ona on była był он она был была він вона був була er sie wurde war il elle est".split())
_TREE_SITE = "(?:ancestry|myheritage|geneanet|familysearch|geni|filae)"
_TREE_WORD = ("(?:(?:familien)?stamm(?:baum|bäume)|drzew[ao] (?:genealogiczne|rodzinne)|arbres?(?: généalogiques?)?(?: en ligne)?|árbol(?:es)? genealógicos?|alber[oi] genealogic[oi]"
              "|stambo(?:om|men)|släktträd|slektstr(?:e|ær)|stamtræ(?:er)?|sukupuut?|árvores? genealógicas?|családf(?:a|ák)|rodokmen[yů]?|arbor(?:e|i) genealogici?"
              "|(?:генеалогическое|семейное|родословное) (?:древо|дерево)|(?:генеалогічне|родинне|сімейне) дерево)")
# A book can hold family trees too, so the site or the kind of import must stand beside the word.
TREE_SOURCE_RE = re.compile(
    r"\b(?:(?:ancestry|myheritage|geneanet|findmypast|geni)(?:\.\w{2,3})?\W{0,3}(?:(?:community|public|private|personal|member|world|online|family) ){1,4}trees"
    r"|(?:familysearch|myheritage|geni)(?:\.\w{2,3})? (?:world )?family tree|member trees?|one ?world ?tree|world family tree|wikitree"
    r"|(?:drzewa genealogiczne|stammbäume|семейные деревья|сімейні дерева) (?:von |na |в )?(?:ancestry|myheritage|geneanet|familysearch)"
    # In "Ancestral file of the parish" the words name another thing.
    r"|ancestral file(?! (?:of|for|at|in|from|on the)\b)|pedigree resource file"
    rf"|{_TREE_WORD}(?:[ –-]{{1,3}}[^\W_]{{1,30}}\.?){{0,5}}[ ,:(|–-]{{1,3}}{_TREE_SITE}|{_TREE_SITE}(?:\.\w{{2,3}})?[ ,:|–-]{{1,3}}{_TREE_WORD}"
    # "Genealogie online" and "rodovid" are also plain words, so they count only as the name of the site.
    r"|gedbas|world ?connect|onegreatfamily|genealogie ?online(?=\.nl|\W{0,3}(?:\Z|stambo))|rodovid(?=\.org|\W{0,3}\Z)"
    r"|mitglieder-?stammbäume|gedcom (?:file )?(?:import|export|upload|submitted)(?:ed)?|import(?:ed)? (?:from|of) (?:an? |the )?gedcom)\b"
    r"|\A[^/\\\n]{1,80}\.(?:ged|ftw|ftm)\Z", re.I)
# The words alone can also name a book with a printed tree. They are no proof that a record names a child.
BARE_TREE_RE = re.compile(rf"(?:[^\W_][\w'’.&-]*,? ){{0,5}}(?:family trees?|{_TREE_WORD})(?: [^\W_][\w'’.&-]*,?){{0,5}}\W*", re.I)
TREE_FILES_RE = re.compile(r"\bfamily tree files? submitted by\b|\b(?:public|private) member trees?\b", re.I)
# A bare number can count days or months, so it is no age here.
AGE_RE = re.compile(
    r"(?:([<>]) ?)?(?:(\d{1,3}) ?(?:y(?:rs?|ears?)?|lat|jahre?|лет|років) ?)?(?:(\d{1,3}) ?m(?:os?|onths?)? ?)?"
    r"(?:(\d{1,3}) ?w(?:eeks?)? ?)?(?:(\d{1,5}) ?d(?:ays?)?)?")
_SHOWN_DAY = r"(?:(?:@#D[A-Z ]{3,12}@|GREGORIAN|JULIAN|FRENCH_R|HEBREW) )?(?:(?:\d{1,2}\.? )?[^\W\d_]{3,12}\.? )?\d{3,4}(?:/\d{2})?(?: ?B\.?C\.?E?\.?)?"
SHOWN_DATE_RE = re.compile(
    rf"(?:(?:ABT|ABOUT|EST|CAL|BEF|AFT|INT|FROM|TO|BET)\.? )?{_SHOWN_DAY}(?: (?:AND|TO) {_SHOWN_DAY})?|\d{{1,2}}[./-]\d{{1,2}}[./-]\d{{4}}|\d{{4}}-\d\d-\d\d", re.I)
AGE_WORDS = {"child": (0, 7), "infant": (0, 0), "stillborn": (0, 0)}
OTHER_TIE_RE = re.compile(
    r"\b(?:step[- ]?(?:child|son|daughter|father|mother|parent)|adopt|foster|guardian|ward\b|not (?:the |a )?(?:biological|birth|natural)"
    r"|pasierb|ojczym|macoch|adopcj|przysposob|przybran|opiekun|stief|pflege|mündel|vormund"
    r"|пасын|падчериц|отчим|мачех|усынов|удочер|при[её]мн|опекун|пасин|пасербиц|вітчим|мачух|усиновл|прийомн|опікун)", re.I)
NOT_BEFORE_RE = re.compile(r"(?<![^\W_])(?:not|never|nie|nicht|keine?|не|pas|non)\W{1,3}(?:(?:an?|the|his|her|ein\w{0,2})\W{1,3})?\Z", re.I)
OTHER_PARENT_RE = re.compile(r"(?:step|adoptive|foster|legal)-?(?:parent|father|mother)-of|(?:legal-)?guardian-of")
FACT_PARTS = ("TYPE", "ADDR", "AGNC", "NICK", "ROMN", "FONE", "TRAN")
LEADING_IDS_RE = re.compile(r"@[^@]+@(?: and @[^@]+@)?(?=: )")
# The text shows so many items of a list.
LIST_LIMIT = 40
OPENING_IDS_RE = re.compile(r"(?:line \d+: )?(@[^@]+@(?: \(line \d+\))?(?: and @[^@]+@(?: \(line \d+\))?)*)")
LINE_NUMBER_RE = re.compile(r"\blines? \d+(?: and \d+)?")
# These counts change with an edit that adds no problem.
WARNING_COUNT_RE = re.compile(r"\b\d+(?= (?:chars exceeds|event\(s\) use|line\(s\) hold) )")
LIVING_RE = re.compile(
    r"\b(?:(?:still |now |currently |presently )?(?:living|alive)|not (?:yet )?(?:dead|deceased)"
    r"|lebt|lebend|am leben|żyje|żyjąc[ya]|жив[аы]?|живой|живая|жив[её]т|живий|живе|живі|vivante?s?|vive|en vie"
    r"|nog (?:steeds )?in leven|sigue (?:viv[oa]|con vida)|(?:aún|todavía|ainda|ancora) viv[oa]|ancora in vita)\b", re.I,
)
# A place such as "still alive in 2020" or "Testville (lebt noch)" says that the person lives. Living Springs, Vive and Leven are places.
_IN_YEAR = r"\W{1,3}(?:19|20)\d\d\b"
LIVING_PLACE_RE = re.compile(
    r"(?:\A|[,;:(\[])\W{0,3}(?:(?:still|currently|presently) (?:living|alive|lives)"
    rf"|(?:living|alive|lives)(?= (?:in(?! christ)|at|near|now|today|as of)\b|\W{{1,3}}(?:and|&) well\b|{_IN_YEAR})"
    rf"|lebt(?= (?:immer )?(?:noch|weiterhin|heute|jetzt|in|im|bei)\b|{_IN_YEAR})|noch (?:am leben|lebend\w{{0,2}})"
    r"|nog (?:steeds )?(?:in leven|levend)|leeft(?= (?:nog|in|te)\b)"
    rf"|(?:toujours|encore) (?:en vie|vivante?)|(?:en vie|vivante?)(?= en{_IN_YEAR})|vit(?= (?:encore|toujours|à|en|au)\b)"
    r"|sigue (?:viv[oa]|con vida|viviendo)|(?:aún|aun|todav[ií]a|ainda|ancora) (?:viv[oae]|con vida|in vita)"
    rf"|vive(?= (?:en|em|a|in|aún|todav[ií]a|ainda|ancora|encore|toujours)\b)|viv[oa](?= (?:en|em|in|nel){_IN_YEAR})"
    r"|(?:nadal|wciąż|jeszcze|ciągle|dalej|obecnie|w dalszym ciągu) żyj(?:e|ąc[yae])"
    rf"|żyje(?= (?:nadal|wciąż|jeszcze|ciągle|dalej|obecnie|do dziś|do dzisiaj|w|we|na)\b|{_IN_YEAR})"
    r"|(?:(?:вс[её] )?ещ[её]|до сих пор|по сей день|ныне|пока|ще|(?:[ій] )?досі|дотепер|нині) (?:жив(?:[аыеі]|ой|ая|ий|[её]т)?|здравств\w{2,5})|здравствует"
    rf"|жив(?:[аыеі]|ой|ая|ий|[её]т)?(?= (?:и|і|й|та|в|во|у|на|до|по|ещ[её]|ще|досі|сейчас|ныне|нині)\b|{_IN_YEAR})"
    r"|(?:ännu|fortfarande|fortsatt|ennå|endnu|stadig) (?:lever|lev[ae]nde|i live|i livet|vid liv)|lever(?= (?:ännu|än|fortfarande|fortsatt|ennå|endnu|enda|stadig)\b)"
    r"|(?:stále|ještě|dosud|ešte) (?:žije|naživu|nažive)|žije(?= (?:v|ve|na|stále|ještě|dosud)\b)"
    # These words count only at the end.
    r"|(?:vivente|viviente|viv[oa]|in leven|in vita|con vida|i live|nulevende|levende|levande|žije|naživu|nažive)(?=\W{0,3}\Z))(?![^\W_])", re.I)
# A DATE without a digit confirms a death only with one of these words.
DEATH_WORD_RE = re.compile(
    r"(?<!not )(?<!not yet )(?<!never )(?<!nie )(?<!nicht )(?<!не )(?<!pas )"
    r"\b(?:died|dead\b|deceased|killed|drowned|murdered|executed|stillborn|(?:in|as an?) (?:infan|childhood)"
    r"|zmar[łl]|zgin[ąęa]|poleg[łl]|zamordowan|rozstrzelan|gestorben|verstorben|gefallen|ermordet|totgeb|tot\b|décédée?|décès\b|morte?\b"
    r"|buried|interred|pochowan|beerdigt|begraben|bestattet|inhumée?\b|enterrad|sepult|похорон|похован"
    r"|умер|помер|погиб|загин|убит|вбит|расстрелян|розстрілян|мертв)", re.I)
# Text beside a dated DEAT confirms the death only if it names a death or a cause. Other text keeps the review.
DEATH_TEXT_RE = re.compile(
    r"\b(?:died|dead\b|death|deceased|killed|drown|murder|suicid|accident|injur|wound|fever|heart|cardiac|stroke|cancer|tumou?r|pneumon"
    r"|influenza|bronch|(?<!to be )(?:executed|shot|hanged)\b|natural causes|kia\b"
    # A sentence is no death, so the bare noun counts only at the start, alone or before a date, a place or a method.
    r"|\A(?:execution|расстрел|розстріл|казнь|rozstrzelanie|hinrichtung)(?=\W*(?:\Z|\d|(?:in|at|by|on|near|am|bei|durch|w|we|przez|в|во|у|под|через|бутов\w*|вмн)\b))"
    r"|tubercul|consumption|cholera|typh|smallpox|plague|dysenter|diphther|scarlet|measles|whooping|diabet|kidney|liver"
    r"|sepsis|covid|old age|childbirth|starv|infect|disease|illness"
    r"|rozstrzelan[aoy]\b|(?<!kontakt )(?<!ślad )stracon[ay]\b(?! (?:kontakt|ślad))|zmar[łl]|zgon|zgin[ąęa]|poleg|uton[ąęa]|zawa[łl]|serc|rak(?:a|iem)?\b|gru[źz]lic|tyfus|osp[aęy]\b|zapaleni|udar|staro[śs][ćc]|wypad|nowotw"
    r"|hingerichtet|erschossen|gestorben|verstorben|tod\b|gefallen|ermordet|ertrunken|herz|schlaganfall|krebs|lungen|fieber|schwindsucht|altersschw|unfall|pocken|krankheit"
    r"|расстрелян|розстрілян|казн[её]н|страчен|умер|помер|погиб|загин|убит|вбит|тиф|холер|чахотк|туберкул|сердц|серц|[иі]нфаркт|[иі]нсульт|рак\b|воспалени|запаленн|осп[аы]\b"
    r"|старост|пневмон|утонул|голод|болезн|хвороб"
    r"|passed away\b|umar[łl]|скончал|(?:gest|zm|ум)\.)", re.I,
)
# "Father passed away" tells of another person. "Died as a child" and the name of a hospital do not.
KIN_NOUN_RE = re.compile(
    r"(?<![^\W_])(?:(?:great-?|grand|step|half-?|god|foster-?)*(?:father|mother|parent|brother|sister|son|daughter|child(?:ren)?)s?|husband|wife|spouse|partner|uncle|aunt|cousin|nephew|niece|dad|mum|mom"
    r"|oj(?:ciec|c\w{1,3})|matk\w{1,3}|matce|rodzic\w{0,3}|mąż|męż\w{1,3}|żon\w{1,2}|brat(?:a|u|em|owa)?|braci\w?|siostr\w{1,2}|syn(?:a|em|owi|owie|ów|owa)?|córk\w{1,3}|córce|dzieck\w|dzieci|tata|mama"
    r"|dziad(?:ek|k\w{1,3})|babci\w|babk\w|wuj\w{0,3}|stryj\w{0,3}|ciotk\w|teś\w{1,5}|kuzyn\w{0,2}|wnu(?:k|czka)"
    r"|от(?:ец|ц\w{1,2})|мат(?:ь|ер\w{1,3}|и)|родител\w{1,3}|муж(?:а|у|ем)?|жен(?:а|ы|у|е|ой)|брат(?:а|у|ом|ья)?|с[её]стр\w{1,2}|сын(?:а|у|ом|овья)?|доч(?:ь|ер\w{1,3}|ка|ки)|реб[её]н\w{1,3}|дети|детей|папа|мама"
    r"|дед(?:а|ушк\w)?|бабушк\w|дядя|т[её]тя|т[её]ща|тесть|свекровь|св[её]кор|внук|внучка"
    r"|батьк\w{1,3}|чоловік(?:а|ом)?|дружин\w{1,2}|син(?:а|и|ом)?|до(?:нь|ч)к\w{1,2}|дитин\w{1,2}|діти|дітей|дід(?:а|усь)?|бабус\w|дядько|тітка|онук\w?"
    r"|(?:gro(?:ß|ss)|ur|stief|schwieger|pflege|ehe)*(?:vater|mutter|eltern|bruder|schwester|sohn|tochter|mann|frau|kind)(?:s|n|es|er)?|brüder|söhne|töchter|gatt(?:e|in)|onkel|tante|oma|opa)(?![^\W_])"
    r"(?! of (?:mercy|charity))(?!['’]?s? (?:hospital|clinic|ward)\b)", re.I)
DEATH_LEAD_WORDS = PRONOUNS | set("has had have is ist hat został została and und oraz i и та".split())
AS_CHILD_RE = re.compile(r"(?<![^\W_])(?:as(?: an?)?|als|jako) (?:(?:\w{1,12}) )?(?:child|kind|dziecko)(?![^\W_])", re.I)
DEATH_DOUBT_RE = re.compile(
    r"\?|\b(?:n|no|not|never|none|unknown|uncertain|unconfirmed|unverified|unsure|maybe|perhaps|possibl[ey]|probabl[ey]|presumed"
    r"|nicht|nein|kein|unbekannt|nie|nieznan\w*|не|нет|неизвестн\w*|unproven|rumou?r\w*|allegedly|vermutlich|angeblich|möglich\w*|wohl|brak|podobno|rzekom\w*"
    r"|prawdopodobn\w*|możliw\w*|soll|reportedly|supposedly|surviv\w*|of (?:the |his |her )?will|возможно|вероятно|якобы|нібито|можливо|ймовірно|невідом\w*)\b", re.I,
)
SINGLE_BYTE_SETS = {"ANSEL", "ASCII", "ANSI", "IBMPC", "MACINTOSH", "LATIN1", "LATIN-1", "ISO-8859-1", "WINDOWS-1250",
                    "WINDOWS-1251", "WINDOWS-1252", "CP1250", "CP1251", "CP1252"}
# These names fix one code page. ANSI, ANSEL and MACINTOSH do not, so their letters stay a guess.
DECLARED_PAGE_RE = re.compile(r"(?:(?:WINDOWS|WIN|CP|IBM|MS)[ _-]?)?(?P<cp>125[0-8]|852|866)|ISO[ _-]?8859[ _-](?P<iso>[2-9]|1[013-6])|(?P<koi>KOI8-[RU])")
# Western files use these pages. Their letters are right unless a word looks wrong.
WESTERN_PAGES = {"cp1252", "iso8859-15"}
WESTERN_SET_RE = re.compile(r"ANSI|IBM[ _-]?WINDOWS|WINDOWS|LATIN[ _-]?1|ISO[ _-]?8859[ _-]1|CP[ _-]?819")
# Text in the wrong code page: control characters, two scripts in one word, small and capital letters exchanged, signs or box lines inside a word,
# or five accented Latin letters in a row. A Roman numeral such as XIX can stand before a Cyrillic letter.
WRONG_PAGE_RE = re.compile(
    r"[\x80-\x9f]|[\u0400-\u04ff][A-BD-HJ-KN-UWYZa-z\xc0-\u017e]|[A-BD-HJ-KN-UWYZa-z\xc0-\u017e][\u0400-\u04ff]|(?<![^\W_])[а-яё][А-ЯЁ]{3}"
    r"|[\u0400-\u04ff][¤¦©¬®±µ¶‡‰€‹›‚][\u0400-\u04ff]|[^\W\d_][\u2500-\u25a0]|[\u2500-\u25a0][^\W\d_]|[\xc0-\u017e]{5}")
# Read as Latin-1, a letter of another code page can turn into a sign inside a word. An apostrophe or a dash can too, so those do not count.
WRONG_SIGN_RE = re.compile(r"(?<=[^\W\d_])[£³¹¿¯¥¼¾\x80-\x84\x86-\x90\x95\x98-\x9f]|[£¯¥¼¾³¹\x80-\x84\x86-\x90\x95\x98-\x9f](?=[^\W\d_])")
CONC_PREFIX_RE = re.compile(rb"[ \t]*\d+ CONC ")
URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
LINK_RE = re.compile(URL_RE.pattern + r"|(?<![^\s(\[<\"':;,])www\.[^\s<>\"'.]{1,63}\.[^\s<>\"']+", re.I)
SECRET_NAME_RE = re.compile(
    r"(?:^|[._-])(?:sig|auth|authorization|sid|pwd|pass|jwt)$"
    # These keys name a record, image or order in an archive. Hide any other key.
    r"|^(?!(?:record|image|page|item|entry|object|document|doc|file|film|collection|series|unit|person|family|place|author|title"
    r"|source|sygn|sort|order|row)[._-]key$)(?:.*[._-])?key$"
    r"|(?:token|(?:api|access|auth|private|secret)[_-]?key|signature|session(?:_?id)?|sessid|pass(?:word|wd|code)|secret)$",
    re.I,
)
EMPTY_URL_FIELD_RE = re.compile(r"(?<=[?&#;])[^=?&#;]+=(?=[&#;]|$)")
URL_FIELD_RE = re.compile(r"([?&#])([^=&#\s]+)=([^&#\s]*)")
PATH_FIELD_RE = re.compile(r";([^=;/?#\s]+)=([^;/?#\s]*)")
URL_LOGIN_RE = re.compile(r"(https?://|\Awww\.)(?:[^/?#\s]*|[^/?#\s:]*:(?!\d+/)[^?#\s]*)@", re.I)


class Node:
    __slots__ = ("level", "xref", "tag", "value", "children", "line_no")

    def __init__(self, level, xref, tag, value, line_no):
        self.level = level
        self.xref = xref
        self.tag = tag
        self.value = value or ""
        self.children = []
        self.line_no = line_no

    def find(self, tag):
        return [c for c in self.children if c.tag == tag]

    def first(self, tag):
        for c in self.children:
            if c.tag == tag:
                return c
        return None

    def values(self, tag):
        return [c.value.strip() for c in self.children if c.tag == tag and c.value.strip()]

    def walk(self):
        stack = [self]
        while stack:
            node = stack.pop()
            yield node
            if node.children:
                stack += node.children[::-1]

    def fingerprint(self, stamp=True):
        if not self.children:
            return f"\n{self.level} {self.tag} {self.value}"
        parts = []
        stamps = set() if stamp else {id(n) for c in self.children if c.tag == "CHAN" for n in c.walk() if n.tag in {"CHAN", "DATE", "TIME"}}
        last = None
        for n in self.walk():
            if id(n) in stamps:
                continue
            # Programs split a long text at different points, so its CONC parts count as one text.
            if n.tag == "CONC" and last is not None and (last.level == n.level - 1 or last.level == n.level and last.tag in {"CONC", "CONT"}):
                parts.append(n.value)
            else:
                parts.append(f"\n{n.level} {n.tag} {n.value}")
            last = n
        return "".join(parts)


def _cut_utf8_tail(data: bytes) -> int:
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        decoder.decode(data)
    except UnicodeDecodeError:
        return 0
    return len(decoder.getstate()[0])


def _completes_utf8(tail: bytes, head: bytes) -> bool:
    for size in range(1, 4):
        try:
            (tail + head[:size]).decode("utf-8")
        except UnicodeDecodeError:
            continue
        return True
    return False


def recover_conc_utf8_splits(raw: bytes) -> tuple[bytes, list[int]]:
    """Recover GEDCOM 5.5.1 CONC lines that split a multibyte UTF-8 character in memory."""
    bom = codecs.BOM_UTF8 if raw.startswith(codecs.BOM_UTF8) else b""
    body_bytes = raw[len(bom):]
    lines = re.findall(rb"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+$", body_bytes)
    split_lines: list[int] = []
    for idx in range(len(lines) - 1):
        m = CONC_PREFIX_RE.match(lines[idx + 1])
        if not m:
            continue
        body = lines[idx].rstrip(b"\r\n")
        cut = _cut_utf8_tail(body)
        tail_val = lines[idx + 1][m.end():]
        if cut and _completes_utf8(body[-cut:], tail_val):
            lines[idx] = body[:-cut] + lines[idx][len(body):]
            lines[idx + 1] = m.group() + body[-cut:] + tail_val
            split_lines.append(idx + 2)
    return bom + b"".join(lines), split_lines


def detect_conc_utf8_splits(raw: bytes) -> list[int]:
    """Detect GEDCOM 5.5.1 CONC lines that split a multibyte UTF-8 character."""
    _, split_lines = recover_conc_utf8_splits(raw)
    return split_lines


def _declared_page(raw: bytes) -> str | None:
    """Return the code page that HEAD.CHAR fixes by name."""
    head = re.match(rb"\s*0[ \t]+HEAD\b[^\r\n]*(?:[\r\n]+[ \t]*[1-9][^\r\n]*)*", raw)
    char = re.search(rb"[\r\n][ \t]*1[ \t]+CHAR[ \t]+([^\r\n]+)", head[0], re.I) if head else None
    match = DECLARED_PAGE_RE.fullmatch(char[1].decode("latin-1").strip().upper()) if char else None
    if not match:
        return None
    return f"cp{match['cp']}" if match["cp"] else f"iso8859-{match['iso']}" if match["iso"] else match["koi"].lower()


def read_text(path: Path) -> tuple[str, str, bytes, list[int]]:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        recovered, splits = recover_conc_utf8_splits(raw)
        try:
            return recovered[3:].decode("utf-8"), "utf-8-bom", raw, splits
        except UnicodeDecodeError:
            return raw[3:].decode("utf-8", errors="replace"), "utf-8-bom (invalid bytes)", raw, splits
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16"), "utf-16", raw, []
        except UnicodeDecodeError as exc:
            raise UnicodeError(f"the UTF-16 text is cut or damaged at byte {exc.start + 1}. "
                               "Copy or export the file again.") from None
    try:
        return raw.decode("utf-8"), "utf-8", raw, []
    except UnicodeDecodeError:
        recovered, splits = recover_conc_utf8_splits(raw)
        if splits:
            try:
                return recovered.decode("utf-8"), "utf-8 (CONC-split recovered in memory)", raw, splits
            except UnicodeDecodeError:
                pass
        if page := _declared_page(raw):
            try:
                return raw.decode(page), f"{page} (declared in HEAD.CHAR)", raw, []
            except UnicodeDecodeError:
                pass
        return raw.decode("latin-1"), "latin-1 (fallback; check HEAD.CHAR)", raw, splits


def _invalid_utf8_lines(raw: bytes) -> list[int]:
    """Return the lines that hold bytes outside UTF-8. A character split by CONC is no such line."""
    lines = []
    for number, line in enumerate(re.split(rb"\r\n|\r|\n", recover_conc_utf8_splits(raw)[0]), 1):
        try:
            line.decode("utf-8")
        except UnicodeDecodeError:
            lines.append(number)
    return lines


def _odd_page_line(roots: list[Node], encoding: str) -> int | None:
    """Return the first line whose text does not look right in the declared code page."""
    if "declared in" not in encoding:
        return None
    return next((n.line_no for r in roots for n in r.walk() if not n.value.isascii() and WRONG_PAGE_RE.search(n.value)), None)


def _unread_charset(roots: list[Node], encoding: str) -> str | None:
    """Name the character set if the letters above ASCII are a guess."""
    head = next((r for r in roots if r.tag == "HEAD"), None)
    char = head.first("CHAR") if head else None
    declared = char.value.strip().upper() if char else ""
    if not encoding.startswith("latin-1"):
        return declared if _odd_page_line(roots, encoding) else None
    if DECLARED_PAGE_RE.fullmatch(declared):
        return declared
    if WESTERN_SET_RE.fullmatch(declared):
        # ANSI names no code page. A name with ordinary Western letters gives no reason for doubt.
        names = [part.value for r in roots if r.tag == "INDI" for name in r.find("NAME") for part in name.walk() if not part.value.isascii()]
        wrong = any(WRONG_SIGN_RE.search(name) or declared == "ANSI" and re.search(r"[À-ÖØ-öø-ÿ]{4}", name) for name in names)
        return declared if wrong else None
    # The bytes contradict UTF-8, which has a warning of its own.
    return None if declared in {"UTF-8", "UTF8"} else declared or "no character set"


def _fits_page(line: bytes, page: str) -> bool:
    try:
        line.decode(page)
    except UnicodeDecodeError:
        return False
    return True


def _charset_warning(roots: list[Node], encoding: str, raw: bytes) -> str | None:
    """Compare HEAD.CHAR with the bytes. Plain ASCII fits each set."""
    head = next((r for r in roots if r.tag == "HEAD"), None)
    char = head.first("CHAR") if head else None
    declared = char.value.strip().upper() if char else ""
    if raw.isascii():
        return None
    if page := _declared_page(raw) if "declared in" in encoding or encoding.startswith("latin-1") else None:
        advice = "Names can show wrong letters. Export the file again as UTF-8."
        if encoding.startswith("latin-1"):
            bad = next(number for number, line in enumerate(re.split(rb"\r\n|\r|\n", raw), 1) if not _fits_page(line, page))
            return f"line {char.line_no}: CHAR says {declared}, but line {bad} holds a byte that is not in that code page, so the letters are a guess. {advice}"
        odd = _odd_page_line(roots, encoding)
        if page in WESTERN_PAGES and not odd:
            return None
        proof = (f"Some words do not look right in it, first at line {odd}. The declaration may be wrong." if odd else
                 "The bytes cannot prove that the declaration is right.")
        return f"line {char.line_no}: CHAR says {declared}, so this check read the bytes as {page}. {proof} {advice}"
    if unread := _unread_charset(roots, encoding):
        line_no = char.line_no if char else head.line_no if head else 1
        issue = ("the file names no character set in CHAR, and the bytes are not UTF-8" if not declared else
                 f"CHAR says {declared}, which names no code page, so the letters are a guess" if declared in {"ANSI", "WINDOWS"} else
                 f"CHAR says {declared}, but the bytes are not in that set, so the letters are a guess" if declared in {"ASCII", "UNICODE", "UTF-16"} else
                 f"CHAR says {unread}, which this check cannot decode")
        return f"line {line_no}: {issue}. Names can show wrong letters. Export the file again as UTF-8."
    if declared in {"UTF-8", "UTF8"} and encoding.startswith("latin-1"):
        bad = _invalid_utf8_lines(raw)
        return (f"line {char.line_no}: CHAR says {declared}, but {len(bad)} line(s) hold bytes that are not UTF-8, "
                f"first at line {bad[0]}. Names can show wrong letters. Export the file again as UTF-8.")
    if declared in {"UTF-8", "UTF8"} and encoding == "utf-16":
        return f"line {char.line_no}: CHAR says {declared}, but the bytes are UTF-16. Export the file again as UTF-8."
    if (declared in SINGLE_BYTE_SETS or DECLARED_PAGE_RE.fullmatch(declared)) and encoding.startswith("utf-8") and "invalid" not in encoding:
        return (f"line {char.line_no}: CHAR says {declared}, but the bytes read as UTF-8. An importer can show wrong letters. "
                "Check the names, then set CHAR to UTF-8.")
    return None


def _split_lines(text: str) -> list[str]:
    """Split at the line endings of a text editor. str.splitlines also splits at U+2028 and 0x85."""
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def parse(text: str) -> tuple[list[Node], list[str], list[str]]:
    roots: list[Node] = []
    stack: list[Node] = []
    problems: list[str] = []
    line_warnings: list[str] = []
    for i, raw_line in enumerate(_split_lines(text), 1):
        line = raw_line.rstrip("\r")
        if not line.strip():
            continue
        if line[0] in " \t":
            line_warnings.append(f"line {i}: leading whitespace before level number")
            line = line.lstrip(" \t")
        m = LINE_RE.match(line)
        if not m:
            problems.append(f"line {i}: unparseable GEDCOM line")
            continue
        number, xref, tag, value = m.groups()
        upper = tag.upper()
        if tag != upper and not tag.startswith("_"):
            line_warnings.append(f"line {i}: the tag is not in capitals. This could be note text after a broken line. "
                                 "Compare it with the source file.")
        level = int(number)
        node = Node(level, xref, upper, value, i)
        if level == 0:
            if node.xref and re.search(r"\s", node.xref):
                problems.append(f"line {i}: whitespace in record XREF")
            roots.append(node)
            stack = [node]
            continue
        while stack and stack[-1].level >= level:
            stack.pop()
        if not stack:
            problems.append(f"line {i}: level {level} without parent")
            continue
        if stack[-1].level != level - 1:
            problems.append(f"line {i}: level jumps from {stack[-1].level} to {level}")
        stack[-1].children.append(node)
        stack.append(node)
    if not roots and not problems:
        problems.append("line 1: empty GEDCOM file")
    return roots, problems, line_warnings


def flatten_conc(node: Node) -> str:
    value = node.value
    for c in node.children:
        if c.tag == "CONC":
            value += c.value
        elif c.tag == "CONT":
            value += "\n" + c.value
    return value


def name_of(indi: Node) -> str:
    n = indi.first("NAME")
    return n.value.replace("/", "").strip() if n else "(no name)"


def _record_label(record: Node) -> str:
    return record.xref or f"{record.tag} line {record.line_no}"


@lru_cache(maxsize=4096)
def _place_says_living(text: str, dated: bool = False) -> bool:
    text = " ".join(unicodedata.normalize("NFC", text).split())
    return bool(LIVING_RE.fullmatch(text.strip(" ()[]<>.,;*\"'")) or not dated and LIVING_PLACE_RE.search(text))


def _has_past_date(event: Node) -> bool:
    """Tell whether an event holds a date in GEDCOM form with a year, an end and no doubt, that is not in the future."""
    return any(GEDCOM_DATE_RE.fullmatch(value := " ".join(when.value.upper().split())) and _last_year(value) and not _is_future(value) and not _doubts_date(when)
               for when in event.find("DATE"))


def _has_dated_burial(person: Node) -> bool:
    return any(_has_past_date(event) and _affirms_death(event) for event in person.find("BURI") + person.find("CREM"))


def _says_living(event: Node, person: Node | None = None) -> bool:
    """Tell whether the text of a death event states that the person is alive.

    Vivo is also a town, so a dated death, or a dated burial of the given person, wins over such a place. A place that says only "living" still counts.
    """
    dates = event.find("DATE")
    texts = [event.value, *(when.value for when in dates), *(text for when in dates if when.children for text in when.values("PHRASE"))]
    # A place can be called Living Springs, so the other fields count only as a whole or in a phrase. As a cause, "lever" is the liver.
    if any(LIVING_RE.search(text) for text in texts if len(text) > 1):
        return True
    # Few places hold such a word, so the dates are read only for those.
    found = [child for child in event.children if child.tag in {"PLAC", "ADDR", "AGE", "CAUS"}
             and (_place_says_living(child.value) or child.tag == "PLAC" and child.value.strip() == "lever")]
    if not found:
        return False
    return any(child.tag not in {"PLAC", "ADDR"} or _place_says_living(child.value, True) for child in found) or not (
        _has_past_date(event) or person is not None and _has_dated_burial(person))


def _names_death(event: Node) -> bool:
    """Tell whether the event text names the death of the person or its cause. Burial text often names the cemetery."""
    if DEATH_DOUBT_RE.search(event.value):
        return False
    if event.tag != "DEAT":
        return True
    text = unicodedata.normalize("NFC", event.value)

    def of_relative(at: int, end: int) -> bool:
        """Look for a relative earlier in the sentence, or in the next five words. "Died in Kutno, son of Jan" names the parent."""
        before = re.split(r"[;!?]|(?<=[^\W\d_]{3})\.\s", text[max(at - 80, 0):at])[-1]
        after = re.match(r"\w{0,20}(?:[^\w,;.]{1,3}\w{1,30}(?:['’]s)?){0,5}", text[end:end + 160])[0]
        before, after = (AS_CHILD_RE.sub(" ", part) for part in (before, after))
        # No list holds each word for a relative, so an unknown word before the death word can be one.
        others = _WORD_RE.findall(re.sub(r"\d{1,2}\.? \w{3,12}\.? \d{4}", " ", before.rpartition(",")[2]).casefold())
        return any(map(KIN_NOUN_RE.search, (before, after))) or not DEATH_LEAD_WORDS.issuperset(w for w in others if w.isalpha())

    return any(not of_relative(m.start(), m.end()) for m in DEATH_TEXT_RE.finditer(text))


def _is_missing(value: str) -> bool:
    """Tell whether a value is blank, holds marks only, or says in words that the fact is unknown."""
    words = set(re.findall(r"[^\W_]+", unicodedata.normalize("NFC", value).casefold()))
    return not words or words <= MISSING_OR_FILLERS and not words.isdisjoint(MISSING_WORDS)


def _gives_fact(part: Node) -> bool:
    """Tell whether a detail of a death event holds a fact. A date in words must name the death."""
    text = flatten_conc(part)
    if _is_missing(text) or part.tag != "DATE" or re.search(r"\d", text):
        return not _is_missing(text)
    text = " ".join(text.split())
    # In "Deceased, date unknown" the doubt concerns the date. In "possibly buried" it concerns the death.
    word = DEATH_WORD_RE.search(text)
    return bool(word and not DEATH_DOUBT_RE.search(text[:word.start()].rpartition(",")[2]) and not re.match(r"\w*\W?\?", text[word.end():]))


def _affirms_death(event: Node) -> bool:
    if _says_living(event):
        return False
    marker = event.value.strip().upper()
    if marker in {"Y", "N"}:
        return marker == "Y"
    if any(_is_future(when.value) for when in event.find("DATE")):
        return False
    if marker:
        # Free text can also deny a death, so it needs a year beside it and no word of doubt.
        return _names_death(event) and any(
            int(year) for when in event.find("DATE") for year in YEAR_RE.findall(when.value))
    return any(child.tag in {"DATE", "PLAC", "ADDR", "AGE", "CAUS"} and _gives_fact(child)
               for child in event.children)


def _has_died(person: Node) -> bool:
    return any(map(_affirms_death, person.find("DEAT") + person.find("BURI") + person.find("CREM")))


def _living_flag(person: Node) -> Node | None:
    """Return the first _LIVING or __LIVING line with a value, also one that says that the person does not live."""
    for top in person.children:
        if top.tag[0] == "_":
            for n in (top, *top.children):
                if n.tag in {"_LIVING", "__LIVING"} and n.value.strip():
                    return n
    return None


def _flag_value(flag: Node) -> str:
    value = flag.value.strip()
    return value if re.fullmatch(r"(?i:y|n|yes|no|true|false|0|1)", value) else "with a text"


def _living_mark(person: Node) -> Node | None:
    """Return the _LIVING line, or the __LIVING flag of Family Historian, that marks a person as living."""
    return next((n for top in person.children if top.tag.startswith("_") for n in (top, *top.children)
                 if n.tag in {"_LIVING", "__LIVING"} and n.value.strip().upper() not in NOT_MARKED), None)


def _says_alive(person: Node) -> bool:
    """Tell whether a record says that the person lives or did not die, and gives no date of a death or burial."""
    deaths = person.find("DEAT")
    return bool(_living_mark(person) or any(event.value.strip().upper() == "N" or _says_living(event) for event in deaths)) and not any(
        _has_past_date(event) and _affirms_death(event) for event in deaths + person.find("BURI") + person.find("CREM"))


def _has_privacy_mark(node: Node) -> bool:
    """Tell whether a record or its name is marked confidential or private. In an event the mark can stand on any line."""
    return any(n.tag == "RESN" and not {"confidential", "privacy"}.isdisjoint(part.strip().casefold() for part in n.value.split(","))
               or n.tag in {"_PRIV", "_PRIVATE", "__PRIVATE"} and n.value.strip().upper() not in NOT_MARKED
               for top in node.children for n in (top.walk() if node.level or top.tag in {"NAME", "_FLGS"} else (top,)))


def _privacy_unassessed(person: Node) -> bool:
    """Report a person with neither a confirmed death nor a year for birth, christening or baptism."""
    if any(int(year) for tag in ("BIRT", "CHR", "BAPM") for event in person.find(tag) for when in event.find("DATE") for year in YEAR_RE.findall(when.value) if not re.search(r"\d{5}", when.value)):
        return False
    deaths = person.find("DEAT")
    mark = _living_mark(person)
    conflict = {"Y", "N"} <= {event.value.strip().upper() for event in deaths} or any(_says_living(event, person) for event in deaths)
    dead = any(_affirms_death(event) for event in deaths + person.find("BURI") + person.find("CREM"))
    # A living mark without a death puts the person in the list of living people.
    return not (dead and not conflict and not mark or mark and not dead)


def _has_no_end(value: str) -> bool:
    """Tell whether a DATE in capitals names a start and no end."""
    value = unicodedata.normalize("NFC", value).lstrip("( ")
    qualifier = _date_qualifier(value)
    return qualifier == "AFT" or qualifier == "FROM" and " TO " not in value or bool(OPEN_END_RE.search(value))


def _last_year(value: str) -> int | None:
    """Return the last year that a DATE names, or None without a year or an end."""
    value = " ".join(value.upper().split())
    if _has_no_end(value):
        return None
    return max([int(y) for y in YEAR_RE.findall(value)] + _short_range_ends(value), default=None)


def _living_couple_events(family: Node, living: set[str], unassessed: set[str], first_year: int, by_xref: dict[str, Node]) -> str | None:
    """Name the events with a date, place, note, cited page or media file, the notes and the custom tags of a family whose spouse may be living."""
    def text_of(node: Node) -> str:
        return flatten_conc(by_xref.get(node.value.strip(), node))

    def holds_detail(event: Node) -> bool:
        return any(n.tag in {"DATE", "PLAC", "ADDR", "NOTE", "SNOTE"} and not _is_missing(text_of(n)) for n in event.children)

    def tells(text: str) -> bool:
        # For people without dates, a page that gives only old years speaks of an old event.
        years = [int(year) for year in YEAR_RE.findall(text)]
        return not _is_missing(text) and (not years or max(years) >= first_year or not living.isdisjoint(people))

    def holds_media(node: Node) -> bool:
        return node.tag == "OBJE" and node.value.strip() != "@VOID@" and any(flatten_conc(n).strip() for n in node.walk())

    def holds_proof(event: Node) -> bool:
        """Tell whether a cited page, a cited text or a media file can show the date or place."""
        return any(holds_media(n) or n.tag == "SOUR" and (
            not POINTER_RE.fullmatch(n.value.strip()) and tells(flatten_conc(n))
            or any(holds_media(part) or part.tag in {"PAGE", "TEXT", "DATE", "NOTE", "SNOTE"} and tells(text_of(part))
                   for child in n.children for part in (child, *child.children))) for n in event.children)

    spouses = list(dict.fromkeys(x for tag in ("HUSB", "WIFE") for x in family.values(tag)))
    people = [x for x in spouses if x in living or x in unassessed]
    if not people:
        return None
    # Spouses without dates whose family events all came before the privacy window are not alive.
    custom = [n for n in family.children if n.tag.startswith("_") and not PROGRAM_TAG_RE.fullmatch(n.tag) and n.value.strip().upper() != "N"
              and not POINTER_RE.fullmatch(n.value.strip()) and (not _is_missing(flatten_conc(n)) or holds_detail(n) or holds_proof(n))]
    dated = [event for event in family.children if event.tag in CITEABLE_TAGS and event.value.strip().upper() != "N"]
    years = [_last_year(v) for nodes in (dated, custom) for event in nodes for v in event.values("DATE") if not _is_missing(v)]
    if years and None not in years and max(years) < first_year and living.isdisjoint(people):
        return None
    events = [event for event in family.children if event.tag in CITEABLE_TAGS and (holds_detail(event) or holds_proof(event))]
    # Without a birth date or an event, only a recent year ties a note to people who may be living.
    notes = [n for n in family.children if n.tag in {"NOTE", "SNOTE"} and not _is_missing(text := text_of(n)) and (
        events or custom or not living.isdisjoint(people) or any(int(year) >= first_year for year in YEAR_RE.findall(text)))]
    others = sorted(custom + notes, key=lambda n: n.line_no)
    if not events and not others:
        return None
    named, more = (", ".join(f"{n.tag} (line {n.line_no})" for n in nodes) for nodes in (events, others))
    held = "date, place or note" if all(map(holds_detail, events)) else "date, place, note, citation or media file"
    named = " and ".join([f"{named} with a {held}"] * bool(events) + [more] * bool(others))
    return (f"line {min(n.line_no for n in events + others)}: {_record_label(family)} has {named}, and {' and '.join(people)} may be living. "
            f"Review the events{' and notes' if others else ''} before you share the tree.")


def _short_range_ends(value: str) -> list[int]:
    """Return the full last year of each range such as 1924-30 or 1899/00, and of each decade such as 1910S."""
    # The English 1900s can mean the whole century.
    ends = [int(start) + (99 if english and start.endswith("00") else 9) for start, english in DECADE_RE.findall(value)]
    for start, short in SHORT_RANGE_RE.findall(value):
        end = int(start[:-len(short)] + short)
        if end < int(start) and len(short) == 2:
            end += 100
        # 1924-05 is more likely May 1924 than a range up to 2005.
        if 0 < end - int(start) <= 50 or end // 100 == int(start) // 100:
            ends.append(end)
    return ends


def _named_review(person: Node, line_no: int, reason: str, hidden: bool | None = None) -> str:
    return f"{_record_label(person)} {_shown_name(person, _is_marked(person) if hidden is None else hidden)} (line {line_no}): {reason}. Review privacy."


def _privacy_notice(person: Node, cutoff: tuple[int, int, int]) -> tuple[str, str] | None:
    """Return the notice about a person who may be living, and the same notice with the name of the person."""
    deaths = person.find("DEAT")
    endings = deaths + person.find("BURI") + person.find("CREM")
    markers = {event.value.strip().upper(): event.line_no for event in deaths}
    conflict = "Y" in markers and "N" in markers
    mark = _living_mark(person)
    living = next((event for event in deaths if _says_living(event, person)), mark)
    dead = any(_affirms_death(event) for event in endings)
    if not conflict and not living and dead:
        return None
    if mark and not dead:
        reason = f"{mark.tag} says living"
        return f"line {mark.line_no}: {person.xref or person.tag} {reason}. Review privacy.", _named_review(person, mark.line_no, reason)
    for tag in ("BIRT", "CHR", "BAPM"):
        events = person.find(tag)
        for event in events:
            dates = event.find("DATE")
            for when in dates:
                value = " ".join(when.value.upper().split())
                open_end = _has_no_end(value)
                year = max([int(y) for y in YEAR_RE.findall(value)] + _short_range_ends(value), default=None)
                if not open_end and (year is None or year < cutoff[0]):
                    continue
                bounds = _event_bounds(person, tag) if event.value.strip() in ("", "Y") and not when.find("PHRASE") else None
                if bounds and year == cutoff[0] and (bounds[1].month, bounds[1].day) < cutoff[1:]:
                    continue
                label = person.xref or person.tag
                if conflict:
                    line_no, reason = markers["N"], f"DEAT N conflicts with DEAT Y on line {markers['Y']}"
                elif living:
                    line_no, reason = living.line_no, f"{living.tag} says living"
                elif endings:
                    end = endings[0]
                    unknown = not end.value.strip() and any(
                        c.tag in {"DATE", "PLAC", "ADDR"} and (text := flatten_conc(c)).strip() and _is_missing(text) for c in end.children)
                    reason = "N" if end.value.strip().upper() == "N" else "has an unknown date or place" if unknown else "lacks confirmation"
                    line_no, reason = end.line_no, f"{end.tag} {reason}"
                elif tag == "BIRT" and bounds and not when.children and year != cutoff[0]:
                    hidden = _is_marked(person)
                    year = "(date hidden for privacy)" if hidden else bounds[0].year
                    return (f"{label} {_shown_name(person, hidden)} b. {year}",
                            _named_review(person, when.line_no, f"born {year}, without a death or burial", hidden))
                else:
                    line_no, reason = when.line_no, f"{tag} date {'has no upper bound' if open_end else 'may fall within the privacy window'}"
                return f"line {line_no}: {label} {reason}. Review privacy.", _named_review(person, line_no, reason)
    return None


def _event_bounds(person: Node, tag: str, julian: bool = False, about: bool = False) -> tuple[date, date, int] | None:
    """Return the earliest day, latest day and line of one unqualified DATE. The options are those of _date_line_bounds."""
    events = person.find(tag)
    if len(events) != 1 or events[0].value.strip().upper() == "N":
        return None
    if tag == "DEAT" and (_says_living(events[0]) or events[0].value.strip().upper() not in {"", "Y"}
                          and not _names_death(events[0])):
        return None
    return _date_line_bounds(events[0], julian=julian, about=about)


def _span_bounds(event: Node) -> tuple[date, date, int] | None:
    """Return the first and last day that a BET, BEF or AFT date allows. BEF 1850 can still mean a day in 1850. Use them only to compare the order of events."""
    if event.tag in {"DEAT", "BURI", "CREM"} and _says_living(event):
        return None
    if bounds := _date_line_bounds(event, julian=True):
        return bounds
    dates = event.find("DATE")
    limits = SPAN_DATE_RE.fullmatch(" ".join(_coded_date(dates[0].value).split())) if len(dates) == 1 and event.level == 1 and dates[0].level == 2 and not dates[0].children else None
    ends = [_date_bounds(part) for part in limits.groups() if part] if limits else [None]
    if not all(ends) or ends[-1][1] < ends[0][0]:
        return None
    return date.min if limits[3] else ends[0][0], date.max if limits[4] else ends[-1][1], dates[0].line_no


def _end_order(person: Node) -> tuple[date, date, int] | None:
    """Return the days that the death allows, or the burial if no DEAT has a date. A death on an unsure day stays out."""
    end, tag, _ = _end_bounds(person)
    events = person.find(tag)
    return end or (_span_bounds(events[0]) if len(events) == 1 and events[0].value.strip().upper() in {"", "Y"} else None)


def _order_bounds(person: Node) -> tuple[date, date, int] | None:
    """Return the first and last day that a range, an open date or several birth dates allow, and the line of the first. Use them only to compare the order of events. A birth without a date allows any day."""
    events = person.find("BIRT")
    days = [_span_bounds(e) for e in events if e.value.strip().upper() != "N"]
    if not days or not all(days):
        return None
    start, _, line = min(days)
    return start, max(d[1] for d in days), line


def _doubts_date(when: Node) -> bool:
    """Tell whether a phrase beside a DATE says that the date is unsure."""
    return any(DATE_DOUBT_RE.search(TIME_OF_DAY_RE.sub(" ", " ".join(flatten_conc(phrase).split()))) for phrase in when.find("PHRASE"))


SPAN_DATE_RE = re.compile(r"BET (.+) AND (.+)|BEF (.+)|AFT (.+)")


def _date_line_bounds(event: Node, any_phrase: bool = False, julian: bool = False, about: bool = False) -> tuple[date, date, int] | None:
    """Return the earliest day, latest day and line of the one DATE of an event.

    With julian, a Julian day counts too, up to 14 days later. With about, an ABT, EST or CAL date counts with ten years on each side.
    """
    dates = event.find("DATE")
    if (event.level != 1 or len(dates) != 1 or dates[0].level != 2 or any(c.tag not in {"TIME", "PHRASE"} for c in dates[0].children)
            or dates[0].children and not any_phrase and _doubts_date(dates[0])):
        return None
    value = _coded_date(dates[0].value)
    near = ABOUT_DATE_RE.match(value) if about else None
    if near:
        value = (near[1] or "") + value[near.end():]
    old_style = JULIAN_DAY_RE.match(value) if julian and "JULIAN" in value else None
    bounds = _date_bounds(value[old_style.end():] if old_style else value)
    if bounds and old_style:
        bounds = bounds[0], min(bounds[1], date(9998, 12, 31)) + timedelta(days=14)
    if bounds and near:
        bounds = date(max(bounds[0].year - 10, 1), 1, 1), date(min(bounds[1].year + 10, 9999), 12, 31)
    return (*bounds, dates[0].line_no) if bounds else None


def _is_future(value: str) -> bool:
    """Tell whether each day a Gregorian DATE allows is later than today."""
    today = date.today()
    if not any(int(year) >= today.year for year in YEAR_RE.findall(value)):
        return False
    value = re.sub(r"^(?:ABT|EST|CAL|AFT|FROM|BET) ", "", " ".join(_coded_date(value).split()))
    bounds = [_date_bounds(part) for part in re.split(r" (?:AND|TO) ", value)]
    return all(b and b[0] > today for b in bounds)


def _impossible_day(value: str) -> str | None:
    """Return the first day that its month lacks, in a date, a qualified date or a range."""
    value = _coded_date(" ".join(re.sub(r"\([^)]*\)?", "", value.upper()).split()))
    julian = "JULIAN" in value
    value = re.sub(r"^(?:@#D(?:JULIAN|GREGORIAN)@ )?(?:ABT|EST|CAL|INT|BEF|AFT|FROM|TO|BET) ", "", value)
    for part in re.split(r" (?:AND|TO) ", value):
        match = DAY_DATE_RE.fullmatch(part)
        if not match or match[2] not in MONTHS:
            continue
        year = int(match[3])
        # 29 FEB 1699/00 is a real Julian day.
        leap = year % 4 == 0 if julian else year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        number = MONTHS.index(match[2]) + 1
        if not 1 <= int(match[1]) <= monthrange(2000 if leap or match[4] else 2001, number)[1]:
            return match[1]
    return None


@lru_cache(maxsize=65536)
def _coded_date(value: str) -> str:
    """Return a DATE in capitals, with the GEDCOM code for an English word such as "Abt." or "before". A date that fits no GEDCOM form with the code keeps its word."""
    value = value.strip().upper()
    if not (spelled := SPELLED_DATE_RE.match(value)):
        return value
    code = spelled.lastgroup
    coded = " ".join(f"{value[:spelled.start(code)]}{code} {value[spelled.end(code):].lstrip('. ')}".split())
    return coded if GEDCOM_DATE_RE.fullmatch(coded) else value


@lru_cache(maxsize=65536)
def _date_bounds(value: str) -> tuple[date, date] | None:
    match = GREGORIAN_DATE_RE.fullmatch(value)
    if not match:
        return None
    day, month, year_text = match.groups()
    year = int(year_text)
    try:
        number = MONTHS.index(month) + 1 if month else None
        earliest = date(year, number or 1, int(day or 1))
        latest = earliest if day else date(year, number or 12, monthrange(year, number or 12)[1])
    except ValueError:
        return None
    return earliest, latest


def _date_qualifier(value: str) -> str | None:
    """Return the GEDCOM code of the qualifier in a DATE, or '?' for a question mark."""
    value = unicodedata.normalize("NFC", " ".join(value.upper().split()))
    if match := DATE_QUALIFIER_RE.match(value):
        return match[1]
    if match := SPELLED_DATE_RE.match(value) or FOREIGN_QUALIFIER_RE.match(value):
        return match.lastgroup
    return "?" if "?" in value else None


def _reversed_range(value: str) -> bool:
    """Tell whether the last day of a range is before its first day. Two calendars are not compared."""
    match = DATE_RANGE_RE.fullmatch(value)
    ends = [RANGE_END_RE.fullmatch(part) for part in (match[1] or match[2], match[3])] if match else [None]
    if not all(ends) or len({end[1] or "GREGORIAN" for end in ends}) > 1:
        return False
    start, end = ends
    first = (int(start[4]) + bool(start[5] and end[5]), MONTHS.index(start[3]) if start[3] else 0, int(start[2] or 0))
    # 5 FEB 1700/01 is in 1701 by the new style.
    last = (int(end[4]) + bool(end[5]), MONTHS.index(end[3]) if end[3] else 12, int(end[2] or 31))
    return last < first


_MONTHS_JOIN = r"\.? ?(?:[-–/,]|TO\b| ) ?"
MONTH_SPAN_RE = re.compile(rf"({ENGLISH_MONTH})(?:{_MONTHS_JOIN}({ENGLISH_MONTH}){_MONTHS_JOIN}|\.? ?(?:[-–/]|TO\b) ?)({ENGLISH_MONTH})\.?,? ?([0-9]{{4}})")
_QUARTER = r"Q(?:TR|UARTER)?"
QUARTER_RE = re.compile(
    rf"(?P<month>{ENGLISH_MONTH})\.? {_QUARTER}\.?,? (?P<y1>[0-9]{{4}})|(?:Q ?(?P<q1>[1-4])|(?P<q2>[1-4])(?:ST|ND|RD|TH)? ?{_QUARTER}\.?),?[ /-](?P<y2>[0-9]{{4}})"
    rf"|(?P<y3>[0-9]{{4}}),?[ /-]?(?:Q ?(?P<q3>[1-4])|(?P<q4>[1-4])(?:ST|ND|RD|TH)? ?{_QUARTER}\.?)")
YEAR_SPAN_RE = re.compile(r"([0-9]{4}) ?[-–] ?([0-9]{4})")
NO_DATE_RE = re.compile(r"(?:@#D(?:GREGORIAN|JULIAN)@ )?((?:ABT|EST|CAL|BEF|AFT|BET|FROM|TO|INT|ABOUT|BEFORE|AFTER|BETWEEN|CIRCA|CA)\.?)(?: (?:AND|TO))?")


def _span_form(value: str) -> str | None:
    """Return the BET form of a registration quarter, of months in one year or of two years, such as JAN-MAR 1880 or 1880-1890."""
    if match := YEAR_SPAN_RE.fullmatch(value):
        return f"BET {match[1]} AND {match[2]}" if match[1] < match[2] else None
    if match := MONTH_SPAN_RE.fullmatch(value):
        first, middle, last = (MONTHS.index(part[:3]) if part else None for part in match.groups()[:3])
        year = match[4]
        if first >= last or middle is not None and (middle, last) != (first + 1, first + 2):
            return None
    elif match := QUARTER_RE.fullmatch(value):
        year = match["y1"] or match["y2"] or match["y3"]
        if match["month"]:
            number = MONTHS.index(match["month"][:3])
            if number % 3 == 1:  # A quarter has the name of its first or last month.
                return None
            first = number - number % 3
        else:
            first = 3 * int(match["q1"] or match["q2"] or match["q3"] or match["q4"]) - 3
        last = first + 2
    else:
        return None
    return f"BET {MONTHS[first]} {year} AND {MONTHS[last]} {year}"


def _unread_date(value: str, is_v7: bool) -> str | None:
    """Explain a DATE with a year that fits no GEDCOM form or has a gap. A phrase and another calendar are no fault."""
    value = _coded_date(unicodedata.normalize("NFC", " ".join(value.upper().split())))
    if (match := GREGORIAN_DATE_RE.fullmatch(value)) and (not match[2] or match[2] in MONTHS):
        return None
    if match := NO_DATE_RE.fullmatch(value):
        return f"no date after {match[1]} in DATE. Copy the date from the source, or remove the line if the source gives none."
    years = re.findall(r"(?<!\d)\d{4}(?!\d)", value)
    if "(" not in value and MISTYPED_YEAR_RE.search(value) and not OTHER_CALENDAR_RE.search(value) and not ERA_RE.search(value):
        return "the year in DATE seems mistyped, so the date checks skip it. Check the source, then write four digits, as in 12 MAR 1881."
    if not years and "(" not in value and not OTHER_CALENDAR_RE.search(value) and not ERA_RE.search(value):
        if CUT_DECADE_RE.search(value):
            return ("the year in DATE is not complete, so the date checks skip it. Write the full year from the source, or a range such as "
                    "BET 1870 AND 1879.")
        if CUT_YEAR_RE.search(value):
            return "the year in DATE has two digits, so the date checks skip it. Write the full year from the source, as in 12 MAR 1881."
        if SPLIT_YEAR_RE.match(value):
            return "the year in DATE has a gap, so the date checks skip it. Check the source, then write it like 12 MAR 1881."
    if (not years or "(" in value or OTHER_CALENDAR_RE.search(value) or re.search(r"\b_[A-Z]", value) or GEDCOM_DATE_RE.fullmatch(value)
            or min(map(int, years)) > 5000 or re.fullmatch(r"(?:[A-Z]{3} )?\d{4} ?[-–] ?\d{2}", value)):
        return None
    roman = ROMAN_MONTH_RE.sub(lambda m: f"{m[1] + ' ' if m[1] else ''}{MONTHS[ROMAN_MONTHS.index(m[2])]} ", value)
    if roman != value and GEDCOM_DATE_RE.fullmatch(roman):
        return f"DATE has a Roman month, so the date checks skip it. Check it against the source, then write {roman}."
    if form := _span_form(value):
        start, end = form[4:].split(" AND ")
        return (f"the date checks cannot read this DATE. Check it against the source, then write {form}. BET is for one event on an unknown day. "
                f"For a state that lasted, write FROM {start} TO {end}.")
    if qualifier := FOREIGN_QUALIFIER_RE.match(value):
        code = qualifier.lastgroup
        return f"the qualifier in DATE is not standard, so the date checks skip it. Write {code}, as in {code} 1850."
    plain = value.rstrip("? ")
    if plain != value and GEDCOM_DATE_RE.fullmatch(plain) and not _date_qualifier(plain):
        return f"DATE has a question mark, so the date checks skip it. If the date is uncertain, write ABT {plain}."
    keep = "move the text to PHRASE" if is_v7 else "put the text in brackets"
    return ("the date checks cannot read this DATE. Write it like 12 MAR 1881, MAR 1881 or BET 1850 AND 1860, "
            f"name the calendar, or {keep}.")


def _slash_years(value: str) -> str | None:
    """Explain a slash year whose second part is not the next year, such as 1850/60. In 1699/00 the slash is right."""
    if "/" not in value or OTHER_CALENDAR_RE.search(value) or ERA_RE.search(value):
        return None
    value = unicodedata.normalize("NFC", value)
    if qualifier := SPELLED_DATE_RE.match(value) or FOREIGN_QUALIFIER_RE.match(value):
        value = re.sub(r"\A\D+", "", value) if qualifier.lastgroup != "BET" else value
    if not GEDCOM_DATE_RE.fullmatch(value):
        return None
    wrong = []
    for first, second in SLASH_YEAR_RE.findall(value):
        # 1899/05 ends in 1905.
        start, size = int(first), 10 ** len(second)
        end = int(second) if len(second) >= len(first) else start - start % size + int(second)
        end += size if end <= start and len(second) < len(first) else 0
        if start and end != start + 1:
            wrong.append((start, second, end))
    if not wrong:
        return None
    start, second, end = wrong[0]
    if not 0 < end - start <= 50:
        advice = "Check the year against the source."
    elif re.search(r"\A(?:BET|FROM) .* (?:AND|TO) |\b(?:" + "|".join(MONTHS) + r")\b", value):
        advice = "Check the source, then write one year for each date."
    else:
        advice = f"For a span, write BET {start} AND {end} or FROM {start} TO {end}. BET is for one event on an unknown day, and FROM is for a state that lasted."
    if len(second) == 2 and 1 <= int(second) <= 12:
        advice += f" If {second} is a month, write {MONTHS[int(second) - 1]} {start}."
    return f"the slash in DATE stands for one year in two calendars, as in 1699/00, but {second} is not the year after {start}. {advice}"


def _top_node(record: Node, line_no: int) -> Node:
    """Return the event that holds a line. A DATE can be a record of its own, and an event can stand on a wrong level."""
    low, high = 0, len(record.children)
    while low < high:
        middle = (low + high) // 2
        low, high = (middle + 1, high) if record.children[middle].line_no <= line_no else (low, middle)
    return record.children[low - 1] if low else record


def _has_recent_event(person: Node, first_year: int) -> bool:
    return any(int(year) >= first_year for event in person.children if event.tag in CITEABLE_TAGS for value in event.values("DATE") for year in YEAR_RE.findall(value))


def _old_event(person: Node, first_year: int) -> Node | None:
    """Return an own event with a sure date before the privacy window."""
    return next((event for event in person.children if event.tag in DATED_LIFE_TAGS and event.value.strip().upper() != "N" for when in event.find("DATE")
                 if not _doubts_date(when) and not re.search(r"\d{5}", when.value) and 1000 <= (_last_year(when.value) or 0) < first_year), None)


# These lines hold a name, a link, an ID or a place, so a number there tells nothing of a later life.
NO_YEAR_TAGS = {"NAME", "SEX", "REFN", "RIN", "UID", "EXID", "AFN", "RFN", "FAMS", "FAMC", "HUSB", "WIFE", "CHIL", "PLAC", "SUBM", "TIME", "QUAY", "NCHI"}

# A year before Christ, a year of five digits, and a year of one to three digits such as the end of BET 1772 AND 32. A day has its month.
UNCLEAR_YEAR_RE = re.compile(r"\d{5}|(?<![\d/])\d{1,3}(?!\d| (?:" + "|".join(MONTHS) + r")\b)|\bB\.? ?C\b")


def _is_unclear_or_late(when: Node, first_year: int) -> bool:
    """Tell whether a DATE can fall inside the privacy window, or is no date that the check can read."""
    value = " ".join(unicodedata.normalize("NFC", flatten_conc(when)).upper().split())
    if not value:
        return False
    plain = _coded_date(value)
    return bool(not GEDCOM_DATE_RE.fullmatch(plain) or UNCLEAR_YEAR_RE.search(value) or _may_be_recent(plain, first_year) or _impossible_day(plain) or _reversed_range(plain) or _slash_years(plain)
                or max(map(int, YEAR_RE.findall(value)), default=first_year) >= first_year or when.find("PHRASE"))


def _old_circle_rule(by_xref: dict[str, Node], first_year: int, skipped: Iterable[str] = ()) -> Callable[[str], bool]:
    """Return a function that tells whether nothing in the record of a person, or near the person, speaks for a life inside the privacy window.

    In the own record each note, mark, contact line or denied event speaks for it, because nobody can read each language. Near are the families by FAMS, FAMC and ADOP, the people there,
    and the other families of each partner with their people. One late or unclear date, or a record that the file lacks, is enough there. The change date of a record does not count,
    and no event with a tag in skipped.
    The function judges each record and each family once.
    """
    homes: dict[str, set[str]] = defaultdict(set)
    partners: dict[str, set[str]] = defaultdict(set)
    members: dict[str, set[str]] = defaultdict(set)
    shared: dict[str, set[str]] = defaultdict(set)
    for x, record in by_xref.items():
        links = [(link.tag, link.value.strip()) for top in record.children for link in (top, *(top.find("FAMC") if top.tag == "ADOP" else ()))] if record.tag in {"INDI", "FAM"} else ()
        for tag, other in links:
            if tag not in ({"FAMS", "FAMC"} if record.tag == "INDI" else {"HUSB", "WIFE", "CHIL"}) or other in {"", "@VOID@"}:
                continue
            family, member = (other, x) if record.tag == "INDI" else (x, other)
            members[family].add(member)
            homes[member].add(family)
            if tag in {"FAMS", "HUSB", "WIFE"}:
                partners[family].add(member)
                shared[member].add(family)

    @lru_cache(maxsize=None)
    def is_late(x: str) -> bool:
        record = by_xref.get(x)
        waiting = [n for n in record.children if n.tag not in {"CHAN", "CREA", *skipped} and not PROGRAM_TAG_RE.fullmatch(n.tag)] if record else []
        for n in waiting:
            waiting += n.children
            if n.tag == "DATE" and _is_unclear_or_late(n, first_year) or n.tag not in NO_YEAR_TAGS and any(
                    int(year) >= first_year for year in LONE_YEAR_RE.findall(n.value)):
                return True
        return record is None

    @lru_cache(maxsize=None)
    def is_late_family(family: str) -> bool:
        return is_late(family) or any(map(is_late, members[family]))

    @lru_cache(maxsize=None)
    def has_late_family(partner: str) -> bool:
        return any(map(is_late_family, shared[partner]))

    @lru_cache(maxsize=None)
    def has_late_partner(family: str) -> bool:
        return any(map(has_late_family, partners[family]))

    def is_old(x: str) -> bool:
        speaks = any(n.tag in {"NOTE", "SNOTE", "TEXT", "PHRASE", "NO", "RESN", "WWW", "URL", "_LIVING", "__LIVING", "_PRIV", "_PRIVATE", "__PRIVATE"} | CONTACT_TAGS or n.level == 1 and n.value.strip().upper() in {"N", "NO"}
                     for n in by_xref[x].walk() if n is not by_xref[x])
        return not (speaks or is_late(x) or any(map(is_late_family, homes[x])) or any(map(has_late_partner, shared[x])))
    return is_old


@lru_cache(maxsize=4096)
def _may_be_recent(value: str, first_year: int) -> bool:
    """Tell whether a DATE can fall inside the privacy window. AFT 1841 and FROM 1841 have no end."""
    return _has_no_end(" ".join(value.upper().split())) or (_last_year(value) or 0) >= first_year


def _is_recent(record: Node, first_year: int) -> bool:
    """Tell whether a person or a family has an event that can fall inside the privacy window."""
    return any(_may_be_recent(value, first_year) for event in record.children
               if event.tag in CITEABLE_TAGS or event.tag in DATED_LIFE_TAGS or event.tag.startswith("_") and not PROGRAM_TAG_RE.fullmatch(event.tag)
               for value in event.values("DATE"))


def _with_recent_family(by_xref: dict[str, Node], first_year: int) -> set[str]:
    """Return the partners of each family with an event, a child or a grandchild inside the privacy window. The child counts for its own events and for those of its family."""
    partners, children = defaultdict(set), defaultdict(set)
    for x, record in by_xref.items():
        for link in record.children if record.tag in {"INDI", "FAM"} else ():
            other = link.value.strip()
            if link.tag in {"HUSB", "WIFE", "FAMS"}:
                (partners[x].add(other) if record.tag == "FAM" else partners[other].add(x))
            elif link.tag in {"CHIL", "FAMC"}:
                (children[x].add(other) if record.tag == "FAM" else children[other].add(x))
    recent = {x for x, record in by_xref.items() if record.tag in {"INDI", "FAM"} and _is_recent(record, first_year)}
    # A child born before the window has older parents, so a late death of that child tells nothing about them.
    old = {x for x, record in by_xref.items() if record.tag == "INDI" and (births := [v for tag in ("BIRT", "CHR", "BAPM") for event in record.find(tag) for v in event.values("DATE")])
           and all(_last_year(v) and not _may_be_recent(v, first_year) for v in births)}
    tied: set[str] = set()
    # The second round adds the grandparents.
    for _ in range(2):
        tied |= {x for family, people in partners.items() if family in recent or not children[family].isdisjoint((recent | tied) - old) for x in people}
    return tied


def _living_people_lines(node: Node, record: Node, first_year: int, is_open: bool) -> list[int]:
    """Return the first line of each text line that says that a named person lives. The own name of a person who is not under review does not count, and a year before the privacy window makes the text an old one."""
    lines = _text_lines(node)
    text = unicodedata.normalize("NFC", "\n".join(part for _, part in lines))
    if not LIVES_NOW_RE.search(text):
        return []
    starts = [0]
    for _, part in lines[:-1]:
        starts.append(starts[-1] + len(unicodedata.normalize("NFC", part)) + 1)
    own = {word for v in record.values("NAME") for word in _name_words(v)} if record.tag == "INDI" and not is_open else set()
    found = {}
    for m in LIVES_NOW_RE.finditer(text):
        low = max(m.start() - 120, 0)
        named = LIVING_NAME_RE.search(re.sub(r"[\s,]{1,3}(?:who)?[\s,]{0,3}\Z", "", text[low:m.start()]))
        if not named:
            continue
        # Only the words with a capital letter at the end are the name.
        name = []
        for word in reversed(_WORD_RE.findall(named[1])):
            if not word[0].isupper():
                break
            name.append(word)
        if not name or name[0].casefold() in NO_PERSONS | KIN_WORDS | TITLE_WORDS or len(name) < 3 and name[-1].casefold() in SAINT_WORDS or set(_name_words(" ".join(name))) <= own:
            continue
        line = lines[bisect_right(starts, low + named.start(1)) - 1][0] if "\n" not in named[1] else lines[bisect_right(starts, low + named.end(1) - 1) - 1][0]
        if line in found:
            continue
        before = text[max(m.start() - 200, 0):m.start()]
        after = text[m.end():m.end() + 200]
        stops = [0, 0, *(stop.end() for stop in TEXT_BREAK_RE.finditer(before, 0, max(len(before) - len(named[0]), 0)) if before[:stop.start()].strip())]
        end = TEXT_BREAK_RE.search(after)
        previous = before[stops[-2]:stops[-1]]
        if all(int(year) >= first_year for part in (before[stops[-1]:], after[:end.start()] if end else after, previous if OLD_TEXT_RE.search(previous) and not LIFE_TOLD_RE.search(previous) else "") for year in LONE_YEAR_RE.findall(part)):
            found[line] = None
    return list(found)


def _with_undated_kin(by_xref: dict[str, Node], start: set[str], undated: set[str], parents: set[str]) -> set[str]:
    """Add the undated partners and children of these people, and the undated partners and children of those. Of parents, add only the children."""
    if not undated:
        return start
    families, members, children = defaultdict(set), defaultdict(set), defaultdict(set)
    for x, record in by_xref.items():
        for link in record.children if record.tag in {"INDI", "FAM"} else ():
            other = link.value.strip()
            if link.tag in {"HUSB", "WIFE", "FAMS"}:
                person, family = (other, x) if record.tag == "FAM" else (x, other)
                families[person].add(family)
                members[family].add(person)
            elif link.tag in {"CHIL", "FAMC"}:
                family, child = (x, other) if record.tag == "FAM" else (other, x)
                members[family].add(child)
                children[family].add(child)
    found = start | {x for family in {f for parent in parents for f in families.get(parent, ())} for x in children[family] & undated}
    waiting = list(found)
    while waiting:
        for family in families.pop(waiting.pop(), ()):
            new = (members.pop(family, set()) & undated) - found
            found |= new
            waiting += new
    return found


def _may_live(person: Node, cutoff: tuple[int, int, int], undated: bool) -> bool:
    """Tell whether a person may be living. Without undated, a person who has no birth year and no death counts only if another event has a recent year."""
    return bool(_privacy_notice(person, cutoff)) or _privacy_unassessed(person) and (undated or _has_recent_event(person, cutoff[0])) or _says_alive(person)


def _people_of(record: Node, by_xref: dict[str, Node]) -> list[Node]:
    """Return the person, or the spouses of a family."""
    people = [record] if record.tag == "INDI" else [by_xref.get(n.value.strip()) for n in record.children if n.tag in {"HUSB", "WIFE"}] if record.tag == "FAM" else []
    return [person for person in people if person is not None and person.tag == "INDI"]


def _hides_record(record: Node, by_xref: dict[str, Node], privacy_years: int) -> bool:
    """Tell whether a record has a privacy mark, or belongs to a person or a couple who may be living."""
    today = date.today()
    cutoff = (today.year - privacy_years, today.month, today.day)
    return _has_privacy_mark(record) or any(_has_privacy_mark(person) or _may_live(person, cutoff, True) for person in _people_of(record, by_xref))


class _Masked(str):
    """A message without a private value. Full holds the message with the value, only to compare two files."""
    full: str


def _masked(shown: str, full: str) -> str:
    if shown == full:
        return shown
    item = _Masked(shown)
    item.full = full
    return item


class _Told(str):
    """A message that shows a name, a date or a place. Such a value can look like a line number or an ID, so the message keeps its own."""
    lines: tuple[set[int], set[int]]
    ids: set[str]


def _told(text: str, before: int | None, after: int | None, *ids: str) -> str:
    item = _Told(text)
    item.lines, item.ids = ({before} - {None}, {after} - {None}), set(ids)
    return item


def _lines_of(item: str) -> tuple[set[int], set[int]]:
    """Return the baseline lines and the current lines that a message names."""
    if isinstance(item, _Told):
        return item.lines
    found: tuple[set[int], set[int]] = set(), set()
    for old_line, line in NAMED_LINES_RE.findall(item):
        found[not old_line].add(int(line))
    return found


def _full(item: str) -> str:
    return getattr(item, "full", item)


def _privacy_rule(by_xref: dict[str, Node], privacy_years: int, marked: set[int] | None = None, living: set[int] | None = None, undated: bool = False) -> Callable[..., bool]:
    """Return a function that tells whether a list may give no name, date or place of a record or of its event. It judges each record once.

    Marked holds the id() of each record and event with a mark on any line, and living the id() of each person who may be living, if the caller knows them.
    With undated, a person who has no birth year and no death counts as living.
    """
    today = date.today()
    cutoff = (today.year - privacy_years, today.month, today.day)
    known: dict[int, bool] = {}
    marks: dict[int, bool] = {}

    def has_mark(node: Node) -> bool:
        if marked is not None and id(node) not in marked:
            return False
        if (key := id(node)) not in marks:
            marks[key] = _has_privacy_mark(node)
        return marks[key]

    def hides(record: Node, *events: Node) -> bool:
        if (key := id(record)) not in known:
            known[key] = has_mark(record) or any(
                has_mark(person) or (_may_live(person, cutoff, undated) if living is None else id(person) in living) for person in _people_of(record, by_xref))
        return known[key] or any(map(has_mark, events))
    return hides


def _shown_name(person: Node, hidden: bool) -> str:
    return "(name hidden for privacy)" if hidden else name_of(person)


def _hides_couple(family: Node, by_xref: dict[str, Node]) -> bool:
    """Tell whether a mark stands on a family, on one of its events or on the link of a partner. The two names together would tell of the event."""
    return _has_privacy_mark(family) or any(event.tag != "CHIL" and event.children and _has_privacy_mark(event) for event in family.children) or any(
        link.value.strip() == family.xref and link.children and _has_privacy_mark(link) for person in _people_of(family, by_xref) for link in person.find("FAMS"))


def _private_tags(record: Node) -> set[str]:
    """Return the tags of the events with a mark. A name beside such a tag would tell of the event."""
    return {event.tag for event in record.children if event.children and event.tag != "NAME" and _has_privacy_mark(event)}


def _is_marked(person: Node) -> bool:
    """Tell whether a mark stands on a person, or on one of the events."""
    return _has_privacy_mark(person) or bool(_private_tags(person))


def _hides_adoption(person: Node) -> bool:
    """Tell whether an adoption event has a mark. An event without a family hides each family of the child."""
    return any(_has_privacy_mark(event) and not event.values("FAMC") for event in person.find("ADOP"))


def _couple_name(family: Node, by_xref: dict[str, Node], hides: Callable[..., bool], secret: bool = False) -> str:
    """Return the names of the partners, or an empty text if none is known or all are private."""
    if secret or _hides_couple(family, by_xref):
        return ""
    people = [by_xref.get(x) for x in dict.fromkeys(v.strip() for tag in ("HUSB", "WIFE") for v in family.values(tag))]
    people = [p for p in people if p is not None and p.tag == "INDI"]
    return "" if all(map(hides, people)) else " and ".join("(name hidden for privacy)" if hides(p) else _plain_name(p) or p.xref for p in people)


def _plain_name(person: Node) -> str:
    """Return the name of a person, or an empty text if the record has none or the name holds a contact or an ID number."""
    name = " ".join(name_of(person).split()) if person.find("NAME") else ""
    return name if name and _shown_text(name, "name") == name else ""


def _name_beside(by_xref: dict[str, Node], hides: Callable[..., bool], private_tags: Callable[[Node], set[str]], secret: Callable[[Node], bool] = lambda family: False) -> Callable[[str], str]:
    """Return a function that adds the name to each ID at the start of a message. A private record keeps the bare ID, and so does a message about an event with a mark."""
    def named(match: re.Match, words: set[str]) -> str:
        record = by_xref.get(match[0])
        if record is not None and not words.isdisjoint(private_tags(record)):
            return match[0]
        name = "" if record is None else _couple_name(record, by_xref, hides, secret(record)) if record.tag == "FAM" else _plain_name(record) if record.tag == "INDI" and not hides(record) else ""
        return f"{match[0]} {name}".rstrip()

    def add(item: str) -> str:
        head = LEADING_IDS_RE.match(item)
        words = set(re.findall(r"\b[A-Z_]{3,}\b", item[head.end():])) if head else set()
        return re.sub(r"@[^@]+@", lambda match: named(match, words), head[0]) + item[head.end():] if head else item
    return add


def _names_in(by_xref: dict[str, Node], hides: Callable[..., bool]) -> Callable[..., list[str]]:
    """Return a function that gives each ID at the start of the messages with its name. Private people and their undated family keep the bare ID, so it leaves them out.

    With alike, the message says that the people share a name. One name then gives the other, so a private person also hides the names beside it.
    """
    def names(items: list[str], alike: bool = False) -> list[str]:
        named = _name_beside(by_xref, hides, _private_tags)
        heads = [(re.findall(r"@[^@]+@", m[1]), item[m.end():]) for item in items if (m := OPENING_IDS_RE.match(item))]
        shown = [{x: text for x in ids if (text := named(f"{x}: {rest}").partition(": ")[0]) != x} for ids, rest in heads]
        closed = {x for (ids, _), texts in zip(heads, shown) for x in ids if x not in texts} if alike else set()
        size = -1
        while size != len(closed):
            size = len(closed)
            closed.update(x for ids, _ in heads if not closed.isdisjoint(ids) for x in ids)
        return list(dict.fromkeys(text for texts in shown for x, text in texts.items() if x not in closed))
    return names


def _birth_rule(hides: Callable[..., bool]) -> Callable[[Node], bool]:
    """Return a function that tells whether a message may give no birth year of a person. It judges each person once."""
    known: dict[int, bool] = {}

    def hides_birth(person: Node) -> bool:
        if (key := id(person)) not in known:
            known[key] = hides(person, *person.find("BIRT"))
        return known[key]
    return hides_birth


def _name_rule(people: Iterable[Node], hides: Callable[..., bool]) -> Callable[[str], bool]:
    """Return a function that tells whether a text holds a given name and a surname of one person whom the lists hide. A surname alone names a family."""
    given_of: dict[str, set[str]] = defaultdict(set)
    for person in people:
        if person.tag != "INDI" or not hides(person):
            continue
        given, surnames, married = set(), set(), set()
        for top in person.children:
            if top.tag != "NAME" and top.tag not in OTHER_NAME_TAGS:
                continue
            for n in top.walk():
                text = "" if POINTER_RE.fullmatch(n.value.strip()) else flatten_conc(n)
                if n.tag == "SURN":
                    surnames |= _search_words(text)
                elif n.tag in {"GIVN", "NICK", "_NICK", "_RUFNAME"}:
                    given |= _search_words(text)
                elif n.tag == "_MARNM" and "/" not in text:
                    married |= _search_words(text)
                elif n.tag in {"NAME", "ROMN", "FONE", "TRAN"} | OTHER_NAME_TAGS:
                    outside, *inside = text.split("/", 2)
                    first = _search_words(" ".join([outside, *inside[1:]]))
                    given |= first
                    # Without slashes nobody can tell which word is the surname.
                    surnames |= _search_words(inside[0]) if inside else first
        # A letter alone is a page mark or an initial.
        given = {word for word in given if len(word) > 1}
        for word in surnames | married - given:
            if len(word) > 1 and word not in NAME_PARTICLES:
                given_of[word] |= given

    def names(text: str) -> bool:
        words = _search_words(text) if given_of else set()
        for word in words & given_of.keys():
            if len(given_of[word] & words) > (word in given_of[word]):
                return True
        return False
    return names


def _charset_bytes(charset: str) -> dict[str, int]:
    return {bytes([n]).decode(charset, "ignore") or chr(n): n for n in range(256)}


WRONG_CHARSETS = {charset: _charset_bytes(charset) for charset in ("cp1252", "cp1250", "cp1251", "latin-1")}


@lru_cache(maxsize=4096)
def _is_damaged_word(word: str) -> bool:
    """Tell whether a word turns into plain letters when its bytes are read as UTF-8."""
    for charset, table in WRONG_CHARSETS.items():
        try:
            text = bytes([table[c] for c in word]).decode("utf-8")
        except (KeyError, UnicodeDecodeError):
            continue
        odd = [c for c in text if not c.isascii()]
        latin = sum("À" <= c <= "ž" and c not in "×÷" or c in "ȘșȚț" or "\u1e00" <= c <= "\u1eff" for c in odd)
        other = sum("\u0386" <= c <= "\u045f" or c in "Ґґ" or "\u05d0" <= c <= "\u05ea" for c in odd)
        marks = sum("\u2010" <= c <= "\u2027" for c in odd)
        if latin + other + marks + sum("\xa0" <= c <= "\xbf" for c in odd) != len(odd):
            continue
        if other:
            if other >= 2:
                return True
            continue
        # Capitals such as ĂŞ or ГІ can be real letters that match the bytes of one small letter.
        if len(odd) < 3 and "ß" not in text and word.isupper() and not text.isupper():
            continue
        # A short Cyrillic name such as Гі is also valid UTF-8. Latin letters beside it, or three pairs, are proof.
        if charset == "cp1251" and len(odd) < 3 and not re.search(r"[A-Za-z]", word):
            continue
        if latin or marks:
            return True
    return False


# A word with letters of both alphabets has two of them side by side.
_LATIN, _CYRILLIC = r"[A-Za-z\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u024f]", r"[\u0400-\u0481\u048a-\u04ff]"
MIXED_WORD_RE = re.compile(f"{_LATIN}{_CYRILLIC}|{_CYRILLIC}{_LATIN}")


def _mixed_name(name: Node) -> str | None:
    """Report a word with Latin and Cyrillic letters in a name, and show the letters of the rarer alphabet."""
    parts = [n for n in name.walk() if (n is name or n.tag in NAME_PARTS) and not n.value.isascii() and MIXED_WORD_RE.search(n.value)]
    if not parts:
        return None
    word = next(w for w in re.findall(r"[^\W\d_]+", parts[0].value) if MIXED_WORD_RE.search(w))
    cyrillic = {c: None for c in word if "\u0400" <= c <= "\u04ff"}
    latin = {c: None for c in word if c not in cyrillic}
    few, script = (latin, "Latin") if len(latin) <= len(cyrillic) else (cyrillic, "Cyrillic")
    also = f" The same is true for line {', '.join(str(n.line_no) for n in parts[1:])}." if len(parts) > 1 else ""
    return (f"line {parts[0].line_no}: a word in {parts[0].tag} mixes Latin and Cyrillic letters ({script}: {' '.join(few)}), so a search for the name can miss it. "
            f"Type the word again in one alphabet.{also}")


def _damaged_name(name: Node, decoded: bool) -> Node | None:
    """Return the first part of a name, place or title whose letters look damaged by a wrong conversion."""
    for part in name.walk():
        if part.value.isascii() or not (part is name or part.tag in NAME_PARTS or part.tag.startswith("_")):
            continue
        # Cyrillic read as Latin-1 gives runs such as Èâàíîâ.
        if decoded and re.search(r"[À-ÖØ-öø-ÿ]{4}", part.value):
            return part
        if any(_is_damaged_word(word) for word in re.split(r"[ \t/]+", part.value) if not word.isascii()):
            return part
    return None


_FOLDED = str.maketrans({"ł": "l", "ø": "o", "đ": "d", "ð": "d", "ı": "i", "æ": "a", "œ": "o"})


def _fold_name(text: str) -> str:
    """Drop accents and case, so Müller, Mueller and Muller are one."""
    text = text.casefold()
    if not text.isascii():
        text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).translate(_FOLDED)
    return re.sub(r"([aou])e", r"\1", text)


_TWO_LETTERS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ø": "oe", "å": "aa", "æ": "ae", "œ": "oe"})


def _plain_letters(text: str) -> str:
    """Drop accents and case, so Stanisław and Stanislaw are one. Mueller and Muller stay two names."""
    text = text.casefold()
    if text.isascii():
        return text
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).translate(_FOLDED)


def _spellings(word: str) -> set[str]:
    """Return the forms of a word without accents. Müller gives muller and mueller."""
    return {_plain_letters(word), _plain_letters(unicodedata.normalize("NFC", word.casefold()).translate(_TWO_LETTERS))}


NO_NAMES = {_fold_name(name) for name in UNKNOWN_NAMES} | {"n"}


@lru_cache(maxsize=4096)
def _name_words(text: str) -> tuple[str, ...]:
    """Return the known words of a name in one spelling. An abbreviation keeps its dot."""
    return tuple(w for w in re.findall(r"[^\W\d_]+\.?", _fold_name(text)) if w.strip(".") not in NO_NAMES)


def _scripts(words: tuple[str, ...]) -> set[str]:
    return {unicodedata.name(word[0], "?").split()[0] for word in words}


def _share_name(first: tuple[str, ...], second: tuple[str, ...]) -> bool:
    """Tell whether two names share a word, an initial or an abbreviation, or another ending of one word such as Kowalski and Kowalska."""
    def alike(a: str, b: str) -> bool:
        if a[0] != b[0]:
            return False
        a, b = sorted((a, b), key=len)
        if len(a.strip(".")) == 1 or "." in a + b or len(a) >= 3 and b.startswith(a):
            return True
        same = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), len(a))
        return same >= max(4, len(a) - 2)

    if not set(first).isdisjoint(second) or any(alike(a, b) for a in first for b in second):
        return True
    joined = sorted(("".join(words).replace(".", "") for words in (first, second)), key=len)
    return len(joined[0]) >= 3 and joined[0] in joined[1]


def _other_name_parts(name: Node) -> list[Node]:
    """Return the GIVN and SURN lines that share no word with the NAME line. A missing or unknown part is no fault."""
    value = flatten_conc(name)
    given, slash, rest = value.partition("/")
    found = []
    for tag, side, extra in (("GIVN", given, "NICK"), ("SURN", rest.partition("/")[0] if slash else "", "SPFX")):
        parts = [n for n in name.find(tag) if n.value.strip()]
        if not side.strip() or not parts or all(n.value.casefold() in side.casefold() for n in parts):
            continue
        shown = _name_words(side)
        more = [w for n in name.find(extra) for w in _name_words(flatten_conc(n))]
        held = tuple(w for n in parts for w in _name_words(flatten_conc(n)))
        if tag == "GIVN":
            held += tuple(more)
        else:  # Two surnames can share a "von".
            shown, held = (tuple(w for w in words if w not in more) or words for words in (shown, held))
        # A second spelling in another script is a transcription.
        if shown and any(_name_words(flatten_conc(n)) for n in parts) and _scripts(shown) & _scripts(held) and not _share_name(shown, held):
            found.append(parts[0])
    return found


LIFE_EVENTS = {
    "CENS": "census", "RESI": "residence", "OCCU": "occupation", "IMMI": "immigration", "EMIG": "emigration",
    "NATU": "naturalization", "CHR": "christening", "BAPM": "baptism", "EDUC": "education", "GRAD": "graduation", "ORDN": "ordination",
    "CONF": "confirmation", "FCOM": "first communion", "RETI": "retirement",
    "BARM": "bar mitzvah", "BASM": "bat mitzvah", "BLES": "blessing", "CHRA": "adult christening", "ADOP": "adoption",
}


def _plain_kind(event: Node) -> str:
    """Return the TYPE of an event if it holds only plain words. Another text can name an illness or a person."""
    kind = _source_text(event, "TYPE")
    plain = unicodedata.normalize("NFC", kind).casefold().replace("’", "'")
    return kind if kind and not _holds_contact(event) and all(word in PLAIN_KIND_WORDS for word in re.split(r"[ ,/&-]+", plain)) else ""


def _end_bounds(person: Node, about: bool = False) -> tuple[tuple[date, date, int] | None, str, str]:
    """Return the days, the tag and the name of the death, or of the burial if no DEAT has a date or denies the death."""
    deaths, burials = person.find("DEAT"), person.find("BURI")
    if not burials or any(_says_living(e, person) or e.value.strip().upper() == "N" or any(re.search(r"\d", v) for v in e.values("DATE")) for e in deaths) or (
            any(map(_says_living, burials))):
        return _event_bounds(person, "DEAT", True, about), "DEAT", "death"
    return _event_bounds(person, "BURI", True, about), "BURI", "burial"


def _chronology_warnings(person: Node, ages: list[str], hides_birth: Callable[[Node], bool]) -> list[str]:
    """Compare the dates of one person. Add a life that needs a review to ages."""
    held = {n.tag for n in person.children}
    bounds = {tag: _event_bounds(person, tag, True) if tag in held else None for tag in ("BIRT", "DEAT", "BURI", "CREM", "BAPM", "CHR", "MARR", "DIV", "PROB")}
    # Several birth dates can still settle the order.
    first_birth = bounds["BIRT"] or _order_bounds(person)
    warnings = []
    for first, second, issue in (
        ("BIRT", "DEAT", "death before birth"),
        ("DEAT", "BURI", "burial before death"),
        ("BIRT", "BURI", "burial before birth"),
        ("DEAT", "CREM", "cremation before death"),
        ("BIRT", "CREM", "cremation before birth"),
        ("BIRT", "BAPM", "baptism before birth"),
        ("BIRT", "CHR", "christening before birth"),
        ("MARR", "DIV", "divorce before marriage"),
        ("DEAT", "PROB", "probate before death"),
    ):
        earlier, later = (first_birth if tag == "BIRT" else bounds[tag] or (_span_bounds(events[0]) if tag in held and len(events := person.find(tag)) == 1 and events[0].value.strip().upper() in {"", "Y"} else None)
                          for tag in (first, second))
        if earlier and later and later[1] < earlier[0]:
            warnings.append(
                f"{_record_label(person)}: {issue} ({second} line {later[2]}, {first} line {earlier[2]})"
            )
    birth, death, burial = bounds["BIRT"], bounds["DEAT"], bounds["BURI"]
    if death and burial and (burial[0] - death[1]).days > 60:
        ages.append(f"{_record_label(person)}: the burial is over 60 days after the death (DEAT line {death[2]}, BURI line {burial[2]}). "
                    "Check both dates for a misread year. A reburial is also possible.")
    end, end_tag, end_word = _end_bounds(person)
    if not (birth and end):
        near, (near_end, near_tag, near_word) = birth or _event_bounds(person, "BIRT", True, True), _end_bounds(person, True)
        if near and near_end and near_end[1] < near[0]:
            ages.append(f"{_record_label(person)}: the {near_word} is years before the birth, even if the approximate date is ten years off "
                        f"({near_tag} line {near_end[2]}, BIRT line {near[2]}). Review both dates and check for two people with one name.")
    # A birth is never later than the christening, so the life is at least that long.
    start, start_tag = birth, "BIRT"
    if not birth and not any(event.values("DATE") for event in person.find("BIRT")):
        start, start_tag = next(((bounds[tag], tag) for tag in ("CHR", "BAPM") if bounds[tag]), (None, ""))
    late, early, ages_told = [], [], []
    last_end = end or _end_order(person)
    for event in person.children if first_birth or last_end or start else ():
        if event.tag in LIFE_EVENTS and event.value.strip().upper() != "N":
            when = _date_line_bounds(event, julian=True)
            if birth and when and event.tag in AGED_EVENTS:
                ages_told += [(event, n, when) for n in event.find("AGE") if _misfit_years(n, birth, when)]
            if when and start and not end and _full_years(start[1], when[0]) > 105:
                late.append((event.tag, when[2]))
            held_days = when or _span_bounds(event)
            if held_days and first_birth and held_days[1] < first_birth[0] and event.tag not in {"CHR", "BAPM"}:
                warnings.append(f"{_record_label(person)}: {LIFE_EVENTS[event.tag]} before birth "
                                f"({event.tag} line {held_days[2]}, BIRT line {first_birth[2]})")
            if held_days and last_end and held_days[0] > last_end[1]:
                warnings.append(f"{_record_label(person)}: {LIFE_EVENTS[event.tag]} after {end_word} "
                                f"({event.tag} line {held_days[2]}, {end_tag} line {last_end[2]})")
        elif birth and event.tag in {"EVEN", "FACT", "WILL", "PROB"} and event.value.strip().upper() != "N":
            when = _date_line_bounds(event, julian=True)
            # A probate before the death has its own warning.
            if when and when[1] < birth[0] and not (event.tag == "PROB" and death):
                early.append((event, when[2]))
    if early:
        texts = []
        for full in (False, True):
            named = [f"{event.tag}{f' ({kind})' if kind else ''} line {line}" for event, line in early
                     for kind in [_plain_kind(event) if full or not (hides_birth(person) or _has_privacy_mark(event)) else ""]]
            texts.append(f"{_record_label(person)}: {', '.join(named)} {'has a date' if len(early) == 1 else 'have dates'} before the birth (BIRT line {birth[2]}). "
                         "Such an event can concern a parent or a namesake. Review the date and the person.")
        ages.append(_masked(*texts))
    if ages_told:
        texts = []
        for full in (False, True):
            told = "; ".join(f"the {LIFE_EVENTS[event.tag]} AGE line {n.line_no}{f' means a birth {_misfit_years(n, birth, when)}' if full or not (hides_birth(person) or _has_privacy_mark(event)) else ''}"
                             for event, n, when in ages_told[:8]) + (f"; {len(ages_told) - 8} more" if len(ages_told) > 8 else "")
            texts.append(f"{_record_label(person)}: a stated age is over 5 years off the recorded birth (BIRT line {birth[2]}): {told}. "
                         "Review the readings and check for two people with one name.")
        ages.append(_masked(*texts))
    if issue := _death_age_warning(person, birth, death or bounds["BURI"], hides_birth):
        warnings.append(issue)
    elif start and end and _full_years(start[1], end[0]) > 105:
        ages.append(f"{_record_label(person)}: this life is over 105 years long ({start_tag} line {start[2]}, {end_tag} line {end[2]}). "
                    "Review both dates and check for two people with one name.")
    if late:
        named = ", ".join(f"{tag} line {line}" for tag, line in late)
        ages.append(f"{_record_label(person)}: the {LIFE_EVENTS[late[0][0]]} is over 105 years after the {LIFE_EVENTS.get(start_tag, 'birth')} ({start_tag} line {start[2]}, {named}). "
                    "Check both years, a namesake, and privacy.")
    return warnings


def _conflicting_dates(person: Node) -> list[str]:
    """List the birth and death dates of one person that cannot be the same day. A less exact form of one date is no conflict."""
    found = []
    for tag, word in (("BIRT", "birth"), ("DEAT", "death")):
        events = person.find(tag)
        if len(events) < 2:
            continue
        dates = []
        for event in events:
            text = event.value.strip().upper()
            if text == "N" or tag == "DEAT" and (_says_living(event) or text not in {"", "Y"} and not _names_death(event)):
                continue
            if when := _date_line_bounds(event, any_phrase=True):
                dates.append(when)
        kept = []
        for start, end, line in sorted(dates, key=lambda d: (d[1] - d[0], d[2])):
            if any(start <= first and last <= end for first, last, _ in kept):
                continue
            other = next((k for k in kept if end < k[0] or k[1] < start), None)
            kept.append((start, end, line))
            if other:
                hint = (" They can also be one day in the Julian and the Gregorian calendar."
                        if start == end and other[0] == other[1] and 10 <= abs((start - other[0]).days) <= 13 else "")
                found.append(f"{_record_label(person)}: two {word} dates disagree ({tag} line {min(line, other[2])} and {max(line, other[2])}).{hint} "
                             "Compare the sources and keep both until you resolve the conflict.")
    return found


WARNED_LINE_RE = re.compile(r"\bline (\d+)(?: and (?:line )?(\d+))?")


def _dates_in_warnings(items: list[str], roots: list[Node], raw_lines: list[str], by_xref: dict[str, Node], privacy_years: int) -> dict[str, str]:
    """Return the date on each DATE line that a warning names, under its line number. A date line can hold any text, also a private one."""
    found = {}
    starts = [r.line_no for r in roots]
    # A record or an event can hold many dates, so judge each one once.
    record, hides, tops, marked = None, False, [], {}
    for number in sorted({int(line) for item in items for match in WARNED_LINE_RE.findall(item) for line in match if line}):
        match = re.match(r"\s*\d+\s+DATE\s+(.*)", raw_lines[number - 1], re.I)
        if match:
            text = " ".join(match[1].split())
            if record is not (owner := roots[bisect_right(starts, number) - 1]):
                record, hides, tops, marked = owner, _hides_record(owner, by_xref, privacy_years), [n.line_no for n in owner.children], {}
            top = bisect_right(tops, number)
            if top and top not in marked:
                marked[top] = _has_privacy_mark(record.children[top - 1])
            hidden = hides or marked.get(top, False)
            found[str(number)] = "hidden for privacy" if hidden else text if SHOWN_DATE_RE.fullmatch(text) or GEDCOM_DATE_RE.fullmatch(_coded_date(text)) else "a text"
    return found


def _with_dates(item: str, dates: dict[str, str]) -> str:
    """Add the dates that a warning compares to its end."""
    lines = dict.fromkeys(line for match in WARNED_LINE_RE.findall(item) for line in match if line in dates)
    return f"{item.rstrip('.')}. Dates: {'; '.join(f'line {line}: {dates[line]}' for line in lines)}." if lines else item


def _named_lines(lines: list[int]) -> str:
    """Return "7 and 12", with at most 12 numbers."""
    shown = [str(line) for line in sorted(lines)[:12]] + ([f"{len(lines) - 12} more"] if len(lines) > 12 else [])
    return ", ".join(shown[:-1]) + f" and {shown[-1]}"


def _repeated_events(record: Node) -> list[str]:
    """List the events that one person or family holds twice, as after a second import or a merge. Only their citations and program tags can differ."""
    def details(event: Node) -> tuple[tuple[int, str, str], ...]:
        found, stack = [], list(event.children)
        while stack:
            n = stack.pop()
            if n.tag in {"SOUR", "CONC", "CONT"} or PROGRAM_TAG_RE.fullmatch(n.tag):
                continue
            text = " ".join(unicodedata.normalize("NFC", flatten_conc(n)).casefold().split())
            if n.tag in {"DATE", "PLAC"}:
                text = "" if _is_missing(text) else _plain_date(text) if n.tag == "DATE" else ",".join(part for v in re.split(r"[,;()\[\]/]", text) if (part := v.strip()))
            if text:
                found.append((n.level, n.tag, text))
            stack += n.children
        return tuple(sorted(found))

    tags = [n.tag for n in record.children if n.tag in CITEABLE_TAGS]
    if len(set(tags)) == len(tags):
        return []
    events: dict[str, list[Node]] = defaultdict(list)
    for n in record.children:
        if n.tag in CITEABLE_TAGS and n.tag != "NAME" and n.value.strip().upper() != "N":
            events[n.tag].append(n)
    found = []
    for tag, nodes in events.items():
        groups: dict[tuple, list[int]] = defaultdict(list)
        for n in nodes if len(nodes) > 1 else ():
            value = " ".join(unicodedata.normalize("NFC", flatten_conc(n)).casefold().split())
            groups["" if value == "y" else value, details(n)].append(n.line_no)
        for (value, parts), lines in groups.items():
            if len(lines) > 1 and (value or parts):
                held = {part for _, part, _ in parts}
                same = "the same details and no date" if "DATE" not in held else "the same date and place" if "PLAC" in held else "the same date"
                found.append(f"{_record_label(record)}: {tag} stands {len(lines)} times with {same} (lines {_named_lines(lines)}). "
                             "If they are one event, keep one and move the citations of the others to it.")
    return found


def _full_years(start: date, end: date) -> int:
    return end.year - start.year - ((end.month, end.day) < (start.month, start.day))


def _stated_age(value: str) -> tuple[int, int] | None:
    """Return the lowest and highest age in full years that an AGE value allows."""
    value = " ".join(value.casefold().split())
    match = AGE_RE.fullmatch(value)
    if value in AGE_WORDS or not match or not any(match.groups()[1:]):
        return AGE_WORDS.get(value)
    years, months, weeks, days = (int(part or 0) for part in match.groups()[1:])
    age = years + months // 12 + (weeks * 7 + days) // 365
    return {"<": (0, age), ">": (age, 150)}.get(match[1], (age, age))


AGED_EVENTS = {"CENS", "RESI", "IMMI", "EMIG"}


def _misfit_years(node: Node, birth: tuple[date, date, int], when: tuple[date, date, int]) -> str | None:
    """Return the birth years that a stated age means if it is over five years off the recorded birth. Clerks often rounded an age."""
    age = _stated_age(node.value)
    if not age or when[1] < birth[0]:
        return None
    lowest, highest = max(_full_years(birth[1], when[0]), 0), _full_years(birth[0], when[1])
    if lowest - age[1] <= 5 and age[0] - highest <= 5:
        return None
    first, last = when[0].year - age[1] - 1, when[1].year - age[0]
    return f"in {last} or earlier" if age[1] == 150 else f"in {first} or later" if node.value.lstrip().startswith("<") else f"in {first} to {last}"


def _death_age_warning(person: Node, birth: tuple[date, date, int] | None, death: tuple[date, date, int] | None, hides_birth: Callable[[Node], bool]) -> str | None:
    """Compare the age stated at death with the recorded dates. Informants often erred by up to three years."""
    if not birth and len(person.find("BIRT")) > 1:
        # Repeated birth events count from the first to the last day that any of them allows.
        births = [None if event.value.strip().upper() == "N" else _date_line_bounds(event) for event in person.find("BIRT")]
        birth = (min(b[0] for b in births), max(b[1] for b in births), births[0][2]) if all(births) else None
    if not birth:
        return None
    several = len(person.find("DEAT")) > 1
    for event, node in ((event, n) for tag in ("DEAT", "BURI") for event in person.find(tag) for n in event.find("AGE")):
        # With several death dates, an age belongs to the date of its own event.
        when = _date_line_bounds(event, julian=True) if several else death
        if not when or when[1] < birth[0]:
            continue
        lowest, highest = max(_full_years(birth[1], when[0]), 0), _full_years(birth[0], when[1])
        age = _stated_age(node.value)
        if age and (lowest - age[1] > 3 or age[0] - highest > 3):
            first, last = when[0].year - age[1] - 1, when[1].year - age[0]
            implied = f"in {last} or earlier" if age[1] == 150 else f"in {first} to {last}"
            texts = [f"{_record_label(person)}: the stated age at death does not fit the recorded birth (AGE line {node.line_no}{means}, BIRT line {birth[2]}). Review both readings and check for two people with one name."
                     for means in ("", f" means a birth {implied}")]
            return _masked(*texts) if hides_birth(person) or _has_privacy_mark(event) else texts[1]
    return None


def _family_chronology_warnings(family: Node, by_xref: dict[str, Node], duplicate_ids: set[str], ages: list[str],
                                young: list[str], births: dict[str, list[tuple[date, int, str, list[Node]]]], baptisms: dict[str, list[tuple[date, int, str, list[Node], str]]],
                                hides_birth: Callable[[Node], bool]) -> list[str]:
    """Compare the marriage with the life of each spouse, and the birth of each child with the life of both parents.

    Add the parents whose age at a birth needs a review, and the children born decades away from the marriage, to ages.
    Add the spouses under 15 at the marriage, and the couples born 40 or more years apart, to young.
    Add the exact birth of each child to births, under the ID of its mother. Without a birth date, add the exact christening with its tag to baptisms.
    """
    def members(tags: set[str]) -> dict[str, Node]:
        found = {link.value.strip(): link for link in reversed(family.children) if link.tag in tags}
        return {x: found[x] for x in reversed(found)
                if x not in duplicate_ids and x in by_xref and by_xref[x].tag == "INDI"}

    parents = []
    warnings = []
    weddings = [when for event in family.find("MARR") if event.value.strip().upper() != "N" and (when := _date_line_bounds(event, julian=True))]
    others = [(word, event.tag, when) for event in family.children if (word := {"DIV": "divorce", "ENGA": "engagement", "MARB": "marriage bann", "MARL": "marriage license"}.get(event.tag))
              and event.value.strip().upper() != "N" and (when := _date_line_bounds(event, julian=True))]
    wedding = weddings[0] if weddings and len(family.find("MARR")) == 1 else None
    spouses = members({"HUSB", "WIFE"})
    sexes = {xref: {v.upper() for v in by_xref[xref].values("SEX")} & {"M", "F"} for xref in spouses}
    # Two parents of one sex cannot both be birth parents, so no age limit fits.
    one_sex = len(spouses) == 2 and list(sexes.values()) in ([{"M"}] * 2, [{"F"}] * 2)
    for xref, link in spouses.items():
        person = by_xref[xref]
        role_fits = ("M" if link.tag == "WIFE" else "F") not in (v.upper() for v in person.values("SEX"))
        born, (died, end_tag, end_word) = _event_bounds(person, "BIRT", True), _end_bounds(person)
        died = died or _end_order(person)
        first_birth = born or _order_bounds(person)
        warnings += [f"{_record_label(family)}: {word} after the {end_word} of {xref} ({tag} line {when[2]}, {xref} {end_tag} line {died[2]})"
                     for word, tag, when in others if died and when[0] > died[1]]
        # A parish tree often holds christenings only.
        christened = None if born or any(event.values("DATE") for event in person.find("BIRT")) else min(
            ((when, tag) for tag in ("CHR", "BAPM") if (when := _event_bounds(person, tag, True))), default=None)
        for when in weddings:
            if first_birth and when[1] < first_birth[0]:
                warnings.append(f"{_record_label(family)}: marriage before the birth of {xref} "
                                f"(MARR line {when[2]}, {xref} BIRT line {first_birth[2]})")
            if died and when[0] > died[1]:
                warnings.append(f"{_record_label(family)}: marriage after the {end_word} of {xref} "
                                f"(MARR line {when[2]}, {xref} {end_tag} line {died[2]})")
        if born and len(family.find(link.tag)) == 1:
            private = None
            for event, n in ((event, n) for event in family.find("MARR") if event.value.strip().upper() != "N"
                             for side in event.find(link.tag) for n in side.find("AGE")):
                if (when := _date_line_bounds(event, julian=True)) and (years := _misfit_years(n, born, when)):
                    if private is None:
                        private = _has_privacy_mark(family) or hides_birth(person)
                    texts = [f"{_record_label(family)}: the stated age of {xref} at this marriage {means} over 5 years off the recorded birth "
                             f"(AGE line {n.line_no}, MARR line {when[2]}, {xref} BIRT line {born[2]}). Review the readings and check for two people with one name."
                             for means in ("is", f"means a birth {years}, which is")]
                    young.append(_masked(*texts) if private or _has_privacy_mark(event) else texts[1])
        if born and (when := next((w for w in weddings if w[1] >= born[0] and _full_years(born[0], w[1]) < 15), None)):
            young.append(f"{_record_label(family)}: spouse {xref} was under 15 at this marriage (MARR line {when[2]}, {xref} BIRT line {born[2]}). "
                         "Review the dates and the identity.")
        if christened and (when := next((w for w in weddings if w[1] >= christened[0][0] and _full_years(christened[0][0], w[1]) < 15), None)):
            young.append(f"{_record_label(family)}: spouse {xref} was christened under 15 years before this marriage (MARR line {when[2]}, {xref} {christened[1]} line {christened[0][2]}). "
                         "Review the dates and the identity. An adult baptism is also possible.")
        if christened and (when := next((w for w in weddings if w[1] < christened[0][0]), None)):
            young.append(f"{_record_label(family)}: this marriage stands before the christening of spouse {xref} (MARR line {when[2]}, {xref} {christened[1]} line {christened[0][2]}). "
                         "Review the dates and the identity. An adult baptism is also possible.")
        woman = sexes[xref] == {"F"} or (link.tag == "WIFE" and sexes[xref] != {"M"})
        parents.append((xref, link.tag, born, died if role_fits else None, None if one_sex else 55 if woman else 75,
                        end_tag, end_word, born or _event_bounds(person, "BIRT", True, True), woman and not one_sex, first_birth, christened))
    for (one, first, exact), (two, second, exact_too) in combinations([(p[0], p[7], bool(p[2])) for p in parents if p[7]], 2):
        # An approximate date counts with its own year here, not with ten years on each side, and needs a wider gap.
        rough = 2 - exact - exact_too
        gap = _full_years(min(first[0], second[0]), max(first[1], second[1])) - 10 * rough
        if gap >= (45 if rough else 40):
            # With the date of one person, the exact gap gives the date of the other person.
            texts = [f"{_record_label(family)}: the couple {one} and {two} were born {apart} years apart ({one} BIRT line {first[2]}, {two} BIRT line {second[2]}). "
                     "Review both dates and both IDs. A link to a namesake one generation away is a common cause."
                     for apart in (f"{45 if rough else 40} or more", f"{'about ' if rough else ''}{gap}")]
            young.append(_masked(*texts) if any(hides_birth(by_xref[x]) for x in (one, two)) else texts[1])
    for xref, link in members({"CHIL"}).items() if parents else ():
        child = by_xref[xref]
        birth, christening = _event_bounds(child, "BIRT", True), None
        near_birth = birth or _event_bounds(child, "BIRT", True, True)
        order_birth = birth or _order_bounds(child)
        if not birth and not any(event.values("DATE") for event in child.find("BIRT")):
            christening = next(((tag, when) for tag in ("CHR", "BAPM") if (when := _event_bounds(child, tag, True))), None)
        links = [famc for famc in child.find("FAMC") if famc.value.strip() == family.xref]
        if (not (near_birth or christening or order_birth) or any(_is_unasserted_famc(famc) for famc in links)
                or any(v.casefold() != "birth" for famc in links for v in famc.values("PEDI"))
                or family.xref in _adoptive_families(child)):
            continue
        away = None if not wedding or not birth else (
            "over 45 years after" if _full_years(wedding[1], birth[0]) > 45 else "over 25 years before" if _full_years(birth[1], wedding[0]) > 25 else None)
        if away and not _names_other_tie(child, [link, *links], by_xref) and all(
                v.casefold() in BIRTH_TIES for node in (link, *links) for tag in ("_FREL", "_MREL") for v in node.values(tag)):
            ages.append(f"{xref}: born {away} the marriage of the parents in {_record_label(family)} (BIRT line {birth[2]}, MARR line {wedding[2]}). "
                        "Review both dates, the identity and the kind of link.")
        for parent, role, born, died, oldest, end_tag, end_word, near, mother, first_birth, christened in parents:
            # Some programs export the link to each parent as _FREL and _MREL.
            ties = [v for node in (link, *links) for v in node.values("_FREL" if role == "HUSB" else "_MREL")]
            if any(v.casefold() not in BIRTH_TIES for v in ties):
                continue
            if christened and oldest and (baptism := christening or birth and ("BIRT", birth)):
                tag, when = baptism
                if when[1] < christened[0][0] and not _names_other_tie(child, [link, *links], by_xref):
                    ages.append(f"{xref}: this {'baptism' if christening else 'birth'} stands before the christening of parent {parent} ({tag} line {when[2]}, {parent} {christened[1]} line {christened[0][2]}). "
                                "Review the dates, the identity and the kind of link. An adult baptism is also possible.")
                elif when[1] >= christened[0][0] and _full_years(christened[0][0], when[1]) < 14 and not _names_other_tie(child, [link, *links], by_xref):
                    ages.append(f"{xref}: parent {parent} was christened under 14 years before this {'baptism' if christening else 'birth'} ({tag} line {when[2]}, {parent} {christened[1]} line {christened[0][2]}). "
                                "Review the dates, the identity and the kind of link. An adult baptism is also possible.")
            if christening:
                tag, when = christening
                if first_birth and when[1] < first_birth[0]:
                    warnings.append(f"{xref}: christened before parent {parent} was born "
                                    f"({tag} line {when[2]}, {parent} BIRT line {first_birth[2]})")
                elif born and oldest and _full_years(born[0], when[1]) < 14 and not _names_other_tie(child, [link, *links], by_xref):
                    ages.append(f"{xref}: parent {parent} was under 14 at this baptism ({tag} line {when[2]}, {parent} BIRT line {born[2]}). "
                                "Review the dates, the identity and the kind of link.")
                limit, years = (366, "a year") if role == "WIFE" else (731, "two years")
                if died and (when[0] - died[1]).days > limit and not _names_other_tie(child, [link, *links], by_xref):
                    ages.append(f"{xref}: christened over {years} after the {end_word} of {'mother' if role == 'WIFE' else 'father'} {parent} ({tag} line {when[2]}, {parent} {end_tag} line {died[2]}). "
                                "A late baptism is possible. Review the dates, the identity and the kind of link.")
                if mother and when[0] == when[1]:
                    baptisms[parent].append((when[0], when[2], xref, [link, *links], tag))
                continue
            if not (birth and born) and near and near_birth and near_birth[1] < near[0]:
                ages.append(f"{xref}: born years before parent {parent}, even if the approximate date is ten years off (BIRT line {near_birth[2]}, {parent} BIRT line {near[2]}). "
                            "Review the dates, the identity and the kind of link.")
            if order_birth and first_birth and order_birth[1] < first_birth[0]:
                warnings.append(f"{xref}: born before parent {parent} (BIRT line {order_birth[2]}, {parent} BIRT line {first_birth[2]})")
            if order_birth and died and role == "HUSB" and (order_birth[0] - died[1]).days > 366:
                warnings.append(f"{xref}: born over a year after the {end_word} of father {parent} "
                                f"(BIRT line {order_birth[2]}, {parent} {end_tag} line {died[2]})")
            if order_birth and died and role == "WIFE" and order_birth[0] > died[1]:
                warnings.append(f"{xref}: born after the {end_word} of mother {parent} "
                                f"(BIRT line {order_birth[2]}, {parent} {end_tag} line {died[2]})")
            if not birth:
                continue
            if mother and birth[0] == birth[1]:
                births[parent].append((birth[0], birth[2], xref, [link, *links]))
            if born and oldest and birth[1] >= born[0]:
                issue = ("under 14" if _full_years(born[0], birth[1]) < 14
                         else f"over {oldest}" if _full_years(born[1], birth[0]) > oldest else None)
                if issue and not _names_other_tie(child, [link, *links], by_xref):
                    ages.append(f"{xref}: parent {parent} was {issue} at this birth (BIRT line {birth[2]}, {parent} BIRT line {born[2]}). "
                                "Review the dates, the identity and the kind of link.")
    return warnings


def _close_siblings(births: dict[str, list[tuple]], by_xref: dict[str, Node], hides_birth: Callable[[Node], bool], least: int = 2) -> list[str]:
    """Report two children of one mother who were born over two days and under seven months apart. Twins can have two days of baptism, so baptisms need a higher least number of days."""
    warnings = []
    for mother, children in births.items():
        last = None
        for child in sorted({xref: item for item in children for xref in (item[2],)}.values(), key=lambda item: item[:2]) if len(children) > 1 else ():
            if last and least < (gap := (child[0] - last[0]).days) < 210:
                if _names_other_tie(by_xref[child[2]], child[3], by_xref):
                    continue
                if not _names_other_tie(by_xref[last[2]], last[3], by_xref):
                    texts = [f"{last[2]} and {child[2]}: born {apart} apart, too close for one mother, {mother} (BIRT line {last[1]} and line {child[1]}). "
                             "Check both dates, the mother, and whether one child has two records." if least == 2 else
                             f"{last[2]} and {child[2]}: baptized {apart} apart, too close for two births of one mother, {mother} ({last[4]} line {last[1]}, {child[4]} line {child[1]}). "
                             "Check for a late baptism or another mother, and whether one child has two records." for apart in ("under seven months" if least == 2 else "a few months", f"{gap} days")]
                    # The days between a hidden and an open date give the hidden one.
                    private = any(hides_birth(by_xref[x[2]]) or least != 2 and any(map(_has_privacy_mark, by_xref[x[2]].find(x[4]))) for x in (last, child))
                    warnings.append(_masked(*texts) if private else texts[1])
            last = child
    return warnings


def _names_other_tie(child: Node, links: list[Node], by_xref: dict[str, Node]) -> bool:
    """Tell whether a note on the link or an adoption event says that the tie may not be a birth tie."""
    notes = [by_xref.get(n.value.strip(), n) for link in links for n in link.children if n.tag in {"NOTE", "SNOTE"}]
    types = [v for event in child.children if event.tag in {"EVEN", "FACT"} for v in event.values("TYPE")]
    return any(event.tag == "ADOP" and event.value.strip().upper() != "N" and not event.values("FAMC") for event in child.children) or any(
        _names_step_tie(text) for text in [*map(flatten_conc, notes), *types])


def _names_step_tie(text: str) -> bool:
    """Tell whether a text names a step, adoptive or foster tie. In "not adopted" it does not."""
    return any(m[0][:4].casefold() == "not " or not NOT_BEFORE_RE.search(text[max(m.start() - 24, 0):m.start()]) for m in OTHER_TIE_RE.finditer(text))


def _adoptive_families(child: Node) -> set[str]:
    """Return the families that an adoption event names. ADOP N denies the adoption."""
    return {xref for event in child.find("ADOP") if event.value.strip().upper() != "N" for xref in event.values("FAMC")}


def _is_unasserted_famc(link: Node) -> bool:
    stat = link.first("STAT")
    return bool(stat and stat.value.strip().upper() in {"CHALLENGED", "DISPROVEN"})


def _is_birth_link(family: Node, link: Node, by_xref: dict[str, Node]) -> bool:
    """Tell whether nothing on either side says that a linked child is no birth child of the couple."""
    child = by_xref.get(link.value.strip())
    if child is None:
        return True
    links = [famc for famc in child.find("FAMC") if famc.value.strip() == family.xref]
    return not (any(_is_unasserted_famc(famc) or any(v.casefold() != "birth" for v in famc.values("PEDI")) for famc in links)
                or any(v.casefold() not in BIRTH_TIES for side in (link, *links) for tag in ("_FREL", "_MREL") for v in side.values(tag))
                or family.xref in _adoptive_families(child)
                or _names_other_tie(child, [link, *links], by_xref))


def _birth_family_warning(person: Node, by_xref: dict[str, Node]) -> str | None:
    """Report two families that both read as the birth family."""
    if len(person.find("FAMC")) < 2:
        return None
    adopted = _adoptive_families(person)
    links: dict[str, Node] = {}
    for link in person.find("FAMC"):
        xref = link.value.strip()
        family = by_xref.get(xref)
        if family is None or family.tag != "FAM" or xref in adopted or _is_unasserted_famc(link) or (
                any(v.casefold() != "birth" for v in link.values("PEDI"))):
            continue
        sides = [link, *(chil for chil in family.find("CHIL") if chil.value.strip() == person.xref)]
        # GEDCOM 5.5.1 has no PEDI value for a step tie, so a note says it.
        if any(_names_step_tie(flatten_conc(by_xref.get(n.value.strip(), n))) for side in sides for n in side.children if n.tag in {"NOTE", "SNOTE"}):
            continue
        if all(v.casefold() in BIRTH_TIES for side in sides for tag in ("_FREL", "_MREL") for v in side.values(tag)):
            links.setdefault(xref, link)
    # A link marked as birth explains an unmarked one beside it.
    if marked := {xref: link for xref, link in links.items() if link.values("PEDI")}:
        links = marked
    if len(links) < 2:
        return None
    named = " and ".join(f"{xref} (line {link.line_no})" for xref, link in links.items())
    return (f"line {list(links.values())[1].line_no}: {_record_label(person)} has more than one birth family: {named}. "
            "Review them. Add PEDI for an adoptive or foster family, or remove the wrong link.")


def _related_couple(family: Node, by_xref: dict[str, Node], duplicate_ids: set[str]) -> list[str]:
    """Report a couple whose birth links make them siblings, or parent and child."""
    couple = list(dict.fromkeys(family.values("HUSB") + family.values("WIFE")))
    births: list[set[str]] = []
    for xref in couple:
        person = by_xref[xref]
        adopted = _adoptive_families(person)
        found = set()
        for link in person.find("FAMC"):
            home = by_xref.get(link.value.strip())
            if home is None or home.tag != "FAM" or home is family or home.xref in adopted | duplicate_ids:
                continue
            sides = [link, *(chil for chil in home.find("CHIL") if chil.value.strip() == xref)]
            if not (_is_unasserted_famc(link) or any(v.casefold() != "birth" for v in link.values("PEDI")) or _names_other_tie(person, sides, by_xref)
                    or any(v.casefold() not in BIRTH_TIES for side in sides for tag in ("_FREL", "_MREL") for v in side.values(tag))):
                found.add(home.xref)
        births.append(found)
    start, advice = f"line {family.line_no}: ", "Check for a wrong ID. Close marriages also occur."
    if shared := sorted(births[0] & births[1]):
        return [f"{start}{couple[0]} and {couple[1]}, the couple of {_record_label(family)}, are both children of {shared[0]}. {advice}"]
    return [f"{start}{parent} is a parent of {child} in {home}, and both are the couple of {_record_label(family)}. {advice}"
            for (child, homes), parent in zip(zip(couple, births), reversed(couple)) for home in sorted(homes)
            if parent in by_xref[home].values("HUSB") + by_xref[home].values("WIFE")][:1]


def _sex_warnings(roots: list[Node], duplicate_ids: set[str]) -> list[str]:
    """Report people with SEX F and SEX M, and people whose sex does not fit HUSB or WIFE. One person gives one line for all families."""
    found = []
    sexes: dict[str, tuple[str, int]] = {}
    for person in roots:
        if person.tag != "INDI" or person.xref in duplicate_ids:
            continue
        given: dict[str, int] = {}
        for line in person.find("SEX"):
            if (value := line.value.strip().upper()) in {"M", "F"}:
                given.setdefault(value, line.line_no)
        if len(given) == 2:
            named = " and ".join(f"SEX {value} (line {number})" for value, number in given.items())
            found.append(f"line {max(given.values())}: {_record_label(person)} has {named}. Check the sources and keep the right one. The record can also mix two people.")
        elif given and person.xref:
            sexes[person.xref] = next(iter(given.items()))
    misfits: dict[str, list[tuple[Node, Node, bool]]] = defaultdict(list)
    for family in roots:
        if family.tag != "FAM" or family.xref in duplicate_ids:
            continue
        links = {link.value.strip(): link for link in reversed(family.children) if link.tag in {"HUSB", "WIFE"}}
        wrong = {x: link for x, link in links.items() if x in sexes and sexes[x][0] != ("M" if link.tag == "HUSB" else "F")}
        if len(wrong) == 2 and len(links) == 2 and len({link.tag for link in wrong.values()}) == 2:
            named = " and ".join(f"{link.tag} {x} (line {link.line_no}) has SEX {sexes[x][0]} (line {sexes[x][1]})" for x, link in sorted(wrong.items(), key=lambda item: item[1].line_no))
            found.append(f"line {min(link.line_no for link in wrong.values())}: in {_record_label(family)}, {named}. Review whether the two roles are swapped.")
            continue
        for x, link in wrong.items():
            misfits[x].append((family, link, any(sexes.get(other, "?")[0] == sexes[x][0] for other in links if other != x)))
    for x, items in misfits.items():
        sex, number = sexes[x]
        named = ", ".join(f"{_record_label(family)} (line {link.line_no})" for family, link, _ in items[:8]) + (f" and {len(items) - 8} more" if len(items) > 8 else "")
        alike = [_record_label(family) for family, _, same in items if same]
        found.append(f"line {items[0][1].line_no}: {x} is {items[0][1].tag} in {named}, but has SEX {sex} (line {number}). Review the sex, the role and the ID."
                     + (f" The partner in {alike[0]} has the same sex, so a couple of two {'men' if sex == 'M' else 'women'} is possible." if alike else ""))
    return found


def _ancestor_loops(roots: list[Node], duplicate_ids: set[str]) -> list[str]:
    """Name each loop in which a person is their own ancestor by birth links. Loops that share a person give one message."""
    links = FamilyLinks({r.xref: r for r in roots if r.xref and r.xref not in duplicate_ids})

    def walk(parents) -> tuple[list[list[str]], int]:
        """Follow the parents of each person without recursion. A parent who already stands on the path closes a loop."""
        found, count = [], 0
        place: dict[str, int] = {}
        for start in links.homes:
            if start in place:
                continue
            path, waiting = [start], [iter(parents(start))]
            place[start] = 0
            while path:
                parent = next(waiting[-1], None)
                if parent is None:
                    place[path.pop()] = -1
                    waiting.pop()
                elif parent not in place:
                    place[parent] = len(path)
                    path.append(parent)
                    waiting.append(iter(parents(parent)))
                elif place[parent] >= 0:
                    count += 1
                    if len(found) < 100:
                        found.append(path[place[parent]:])
        return found, count

    # Few trees hold a loop, so the kind of each link counts only after a first look.
    if not walk(lambda x: [p for family in links.homes.get(x, ()) for p in links.spouses.get(family, ()) if p != x])[1]:
        return []
    loops, count = walk(lambda x: [tie.parent for tie in links.parents(x) if tie.kind == "birth"])
    groups: list[tuple[list[str], set[str], list[list[str]]]] = []
    for loop in sorted(loops, key=len):
        group = next((g for g in groups if not g[1].isdisjoint(loop)), None)
        if group is None:
            groups.append((loop, set(loop), []))
        else:
            group[1].update(loop)
            group[2].append(loop)
    found = []
    for loop, _, others in groups:
        first = min(range(len(loop)), key=lambda at: links.by_xref[loop[at]].line_no)
        loop = loop[first:] + loop[:first]
        lines = [links.child_line(next(tie for tie in links.parents(x) if tie.parent == parent)) for x, parent in zip(loop, loop[1:] + loop[:1])]
        steps = [f"{x} (line {line})" for x, line in zip(loop, lines)]
        if len(steps) > 24:
            steps = [*steps[:20], f"{len(steps) - 22} more people", *steps[-2:]]
        rest = sorted({x for other in others for x in other} - set(loop), key=lambda x: links.by_xref[x].line_no)
        found.append(f"line {lines[0]}: {loop[0]} is their own ancestor in the parent links. Each next person is a parent of the one before: {', '.join(steps)}, {loop[0]}. "
                     "Check these links against the sources and remove the wrong one."
                     + (f" {len(others)} more loop{'s' * (len(others) != 1)} hold{'s' * (len(others) == 1)} some of these people"
                        + (f", with {', '.join(rest[:8])}{f' and {len(rest) - 8} more' if len(rest) > 8 else ''}" if rest else "") + ". Run the check again after the repair." if others else ""))
    if count > len(loops):
        found.append(f"{count - len(loops)} more loops in the parent links have no line here. Repair the named ones, then run the check again.")
    return found


def _possible_duplicates(roots: list[Node], duplicate_ids: set[str]) -> list[str]:
    """Group people who share a name and a full birth date, or a full christening date if no birth has a date. A year alone is too common."""
    born: dict[tuple, list[Node]] = defaultdict(list)
    christened: dict[tuple, list[Node]] = defaultdict(list)
    for person in roots:
        if person.tag != "INDI" or person.xref in duplicate_ids:
            continue
        tags, known = ("BIRT",), born
        if not any(event.values("DATE") for event in person.find("BIRT")):
            tags, known = ("CHR", "BAPM"), christened
        days = {(m[2], int(m[1]), m[3], m[4], "JULIAN" in m[0]) for event in person.children if event.tag in tags for value in event.values("DATE")
                if (m := DAY_DATE_RE.fullmatch(" ".join(value.upper().split()))) and m[2] in MONTHS}
        for day in days:
            known[day].append(person)
    groups: dict[tuple, list[Node]] = defaultdict(list)
    # Names are compared only if two people share a day.
    for word, known in (("birth", born), ("christening", christened)):
        for day, people in known.items():
            for person in people if len(people) > 1 else ():
                for key in {key for value in person.values("NAME") if (key := _name_key(value))}:
                    groups[key, day, word].append(person)
    found = {}
    alike = set()
    words = {}
    for (*_, word), people in groups.items():
        if len(people) < 2:
            continue
        sexes = [{v.upper() for v in p.values("SEX")} & {"M", "F"} for p in people]
        sides = [[p for p, sex in zip(people, sexes) if sex == {side}] for side in "MF"] if {"M"} in sexes and {"F"} in sexes else [people]
        for side in sides:
            if len(side) > 1:
                if not set.intersection(*({_full_name(v) for v in p.values("NAME")} - {None} for p in side)):
                    alike.add(tuple(p.line_no for p in side))
                words[tuple(p.line_no for p in side)] = word
                found[tuple(p.line_no for p in side)] = " and ".join(f"{_record_label(p)} (line {p.line_no})" for p in side)
    return [f"{people}: same {f'{words[lines]} date, and names that differ only in order, accents or old spelling' if lines in alike else f'name and {words[lines]} date'}. "
            "Review them as possible duplicates before you merge or add people." for lines, people in sorted(found.items())] + _longer_names(born) + _children_twice(roots, duplicate_ids, found)


BIRTH_YEAR_RE = re.compile(r"(?:@#D(?:GREGORIAN|JULIAN)@ )?(?:(?:ABT|EST|CAL) )?(?:(?:[0-9]{1,2} )?[A-Z]{3} )?([0-9]{4})")


def _alive_together(people: list[Node]) -> list[list[Node]]:
    """Split people of one name where one died or was buried before the next was born. A child often got the name of a dead sibling."""
    if len(people) < 2:
        return []
    spans = []
    for person in people:
        born, (died, *_) = _event_bounds(person, "BIRT", True), _end_bounds(person)
        spans.append((born[0] if born else date.min, died[1] if died else date.max, person))
    groups: list[list[Node]] = []
    last = date.min
    for first, end, person in sorted(spans, key=lambda span: span[:2]):
        if not groups or first > last:
            groups.append([])
        groups[-1].append(person)
        last = max(last, end)
    return groups


def _children_twice(roots: list[Node], duplicate_ids: set[str], known: Iterable[tuple[int, ...]]) -> list[str]:
    """Group the children of one couple who share a name and a birth year. Another year of death shows a second child who got the name of the first."""
    people = {r.xref: r for r in roots if r.tag == "INDI" and r.xref and r.xref not in duplicate_ids}
    families = {r.xref: r for r in roots if r.tag == "FAM" and r.xref and r.xref not in duplicate_ids}
    links = [(f, x.strip()) for f, r in families.items() for x in r.values("CHIL")] + [
        (link.value.strip(), x) for x, r in people.items() for link in r.find("FAMC") if not _is_unasserted_famc(link)]
    homes: dict[object, dict[str, None]] = defaultdict(dict)
    couples = {f: frozenset(n.value.strip() for n in r.children if n.tag in {"HUSB", "WIFE"} and n.value.strip()) for f, r in families.items()}
    for family, x in links:
        if family in families and x in people:
            couple = couples[family]
            homes[couple if len(couple) == 2 else family][x] = None
    bare = {x for x, r in people.items() for v in r.values("NAME") if _given_only(v)}
    unsure = _children_without_surname([people[x] for x in children] for children in homes.values() if len(children) > 1 and not bare.isdisjoint(children)) if bare else []
    held = defaultdict(set)
    for at, lines in enumerate(known):
        for line in lines:
            held[line].add(at)

    def years(person: Node, tags: tuple[str, ...]) -> set[str]:
        return {m[1] for event in person.children if event.tag in tags for v in event.values("DATE") if (m := BIRTH_YEAR_RE.fullmatch(" ".join(v.upper().split())))}

    found = {}
    for children in homes.values():
        by_year: dict[str, list[str]] = defaultdict(list)
        for x in children if len(children) > 1 else ():
            for year in years(people[x], ("BIRT",)):
                by_year[year].append(x)
        # Few children share a year, so read only their names.
        groups: dict[tuple, dict[str, None]] = defaultdict(dict)
        for year, group in by_year.items():
            for x in group if len(group) > 1 else ():
                for key in {key for value in people[x].values("NAME") if (key := _name_key(value))}:
                    groups[key, year][x] = None
        for twins in groups.values():
            if len(twins) < 2:
                continue
            sexes = {x: {v.upper() for v in people[x].values("SEX")} & {"M", "F"} for x in twins}
            for sex in "MF" if {"M"} in sexes.values() and {"F"} in sexes.values() else " ":
                for side in _alive_together([people[x] for x in twins if sex == " " or sexes[x] == {sex}]):
                    by_end: dict[str, list[Node]] = defaultdict(list)
                    for person in side:
                        for end in years(person, ("DEAT", "BURI")) or {""}:
                            by_end[end].append(person)
                    # A record without a death can be the same child as each of the others.
                    open_end = by_end.pop("", [])
                    if len(open_end) * len(by_end) > 2 * len(side):
                        by_end = {"": side}
                    for group in [group + open_end for group in by_end.values()] or [open_end]:
                        group.sort(key=lambda person: person.line_no)
                        if len(group) > 1 and not set.intersection(*(held[person.line_no] for person in group)):
                            found[tuple(person.line_no for person in group)] = " and ".join(f"{person.xref} (line {person.line_no})" for person in group)
    return [f"{named}: same parents, name and birth year. One child can have two records. Compare them before you merge or add people." for _, named in sorted(found.items())] + unsure


def _given_only(value: str) -> tuple[str, ...] | None:
    """Return the given names of a name without a surname, or None. A name without slashes can be one."""
    given, _, rest = value.partition("/")
    rest = rest.strip("/ .,;:()[]?_-")
    return _given_names(given) if not rest or rest.casefold() in UNKNOWN_NAMES else None


def _given_names(text: str) -> tuple[str, ...] | None:
    """Return the given names without accents, or None if a word is unknown, hidden or no name."""
    words = [w for word in unicodedata.normalize("NFC", text).casefold().split() if (w := word.strip(".,;:()[]\"'"))]
    return None if not words or "?" in text or not (UNKNOWN_NAMES | UNNAMED_CHILDREN | HIDDEN_NAMES | {"n"}).isdisjoint(words) else tuple(map(_word_key, words))


def _children_without_surname(homes: Iterable[Iterable[Node]]) -> list[str]:
    """Group the children of one couple who share the given names and a full birth or baptism date, if a record gives no surname. A baptism often gives none."""
    def days(person: Node, tags: tuple[str, ...]) -> set[tuple]:
        return {(m[2], int(m[1]), m[3], "JULIAN" in m[0]) for event in person.children if event.tag in tags for v in event.values("DATE")
                if (m := DAY_DATE_RE.fullmatch(" ".join(v.upper().split()))) and m[2] in MONTHS}

    found = {}
    for children in homes:
        names = {person.line_no: ([given for v in person.values("NAME") if (given := _given_only(v))],
                                  [given for v in person.values("NAME") if "/" in v and (given := _given_names(v.partition("/")[0]))]) for person in children}
        groups: dict[tuple, list[Node]] = defaultdict(list)
        for person in children:
            for given in {name for side in names[person.line_no] for name in side}:
                for word, tags in (("birth", ("BIRT",)), ("baptism", ("CHR", "BAPM"))):
                    for day in days(person, tags):
                        groups[given, word, day].append(person)
        for (given, word, _), people in groups.items():
            if len(people) < 2:
                continue
            sexes = [{v.upper() for v in p.values("SEX")} & {"M", "F"} for p in people]
            for side in [[p for p, sex in zip(people, sexes) if sex != {other}] for other in "FM"] if {"M"} in sexes and {"F"} in sexes else [people]:
                # Two dates of death in different years show two children.
                ends = [{year for event in p.children if event.tag in {"DEAT", "BURI"} for v in event.values("DATE") for year in YEAR_RE.findall(v)[:1]} for p in side]
                if len(side) > 1 and any(given in names[p.line_no][0] for p in side) and not (len(side) == 2 and all(ends) and ends[0].isdisjoint(ends[1])):
                    side.sort(key=lambda p: p.line_no)
                    # An open date of one child would give the hidden date of the other.
                    found.setdefault(tuple(p.line_no for p in side), ("given names" if any(map(_is_marked, side)) else f"given names and {word} date", " and ".join(f"{_record_label(p)} (line {p.line_no})" for p in side)))
    return [f"{named}: same parents, {shared}, but not each record gives a surname. Review them as possible duplicates before you merge or add people."
            for _, (shared, named) in sorted(found.items())]


def _longer_names(born: dict[tuple, list[Node]]) -> list[str]:
    """Pair people with one surname and one birth date if one record gives all given names of the other and more. Anna Maria and Anna Rosa can be twins."""
    found = []
    for people in born.values():
        # A longer name has two given names and a surname.
        if len(people) < 2 or not any(len(value.replace("/", " ").split()) > 2 for person in people for value in person.values("NAME")):
            continue
        surnames: dict[tuple[str, ...], dict[frozenset[str], list[Node]]] = defaultdict(lambda: defaultdict(list))
        for person in people:
            for surname, given in {parts for value in person.values("NAME") if (parts := _name_parts(value))}:
                surnames[surname][given].append(person)
        for names in surnames.values():
            sides = {given: {sex: [p for p in owners if ({v.upper() for v in p.values("SEX")} & {"M", "F"} or {""}) == {sex}] for sex in ("M", "F", "")}
                     for given, owners in names.items()} if len(names) > 1 else {}
            for given in sides:
                # The shorter names of up to eight words are all looked up. A longer name is compared with names of up to three words.
                sizes = range(1, len(given)) if len(given) <= 8 else (1, 2, 3) if len(given) <= 16 else ()
                for shorter in [part for size in sizes for words in combinations(sorted(given), size) if (part := frozenset(words)) in sides]:
                    if all(len(word) < 2 or word in NAME_PARTICLES for word in shorter):
                        continue
                    groups = [sides[shorter], sides[given]]
                    mixed = all(any(group[sex] for group in groups) for sex in "MF")
                    for sexes in (("M",), ("F",)) if mixed else (("M", "F", ""),):
                        # One person can have both names.
                        few, many = ({p.line_no: p for sex in sexes for p in group[sex]} for group in groups)
                        both = few.keys() & many.keys()
                        pair = [p for group in (few, many) for p in list(group.values())[:8 + len(both)] if p.line_no not in both]
                        if len(few) > len(both) and len(many) > len(both):
                            more = len(few) + len(many) - 2 * len(both) - len(pair)
                            found.append((min(p.line_no for p in pair), " and ".join(f"{_record_label(p)} (line {p.line_no})" for p in sorted(pair, key=lambda p: p.line_no))
                                          + (f" and {more} more" if more else "")
                                          + f": same surname and birth date, and {'one record has' if len(many) - len(both) == 1 else 'some records have'} more given names. "
                                          "Review them as possible duplicates before you merge or add people."))
    return [text for _, text in sorted(found)]


def _name_parts(value: str) -> tuple[tuple[str, ...], frozenset[str]] | None:
    """Return the surname and the given names in the form of _word_key."""
    if value.lstrip().startswith("/"):
        value = re.sub(r"\A\s*(/[^/]+/)\s*([^/\s][^/]*)\Z", r"\2 \1", value)
    words = [_word_key(word) for word in (_full_name(value) or "").split()]
    last = sum(bool(word.strip(".,;:()[]\"'")) for word in value.partition("/")[2].replace("/", " ").split()) or 1
    return (tuple(words[-last:]), frozenset(words[:-last])) if words else None


def _same_sources(roots: list[Node], duplicate_ids: set[str]) -> list[str]:
    """Group source records with one title and author. Another publication, archive, call number, period, text or link makes another source."""
    archives = {r.xref: _source_text(r, "NAME") for r in roots if r.tag == "REPO" and r.xref}
    titled: dict[tuple[str, str], list[Node]] = defaultdict(list)

    def plain(texts: list[str]) -> str:
        return "; ".join(" ".join(unicodedata.normalize("NFC", text).casefold().split()).strip(" .") for text in texts)

    for r in roots:
        if r.tag == "SOUR" and r.xref and r.xref not in duplicate_ids and not _is_missing(title := _source_text(r, "TITL")):
            titled[plain([title]), plain([_source_text(r, "AUTH")])].append(r)
    found = []
    for (_, author), sources in titled.items():
        if len(sources) < 2:
            continue
        marks = [[plain(texts) for texts in (
            [_source_text(r, "PUBL")], [_source_text(r, "TEXT")], [archives.get(link.value.strip()) or flatten_conc(link) for link in r.find("REPO")], [flatten_conc(n) for link in r.find("REPO") for n in link.find("CALN")],
            [n.value for data in r.find("DATA") for event in data.find("EVEN") for n in event.children if n.tag in {"DATE", "PLAC"}],
            [n.value for n in r.children if n.tag.strip("_") in WEB_TAGS | {"LINK", "APID"}])] for r in sources]
        # A blank part tells nothing, so only a part with two values divides the group.
        telling = [i for i in range(len(marks[0])) if len({m[i] for m in marks if m[i]}) > 1]
        groups: dict[tuple, list[Node]] = defaultdict(list)
        for r, mark in zip(sources, marks):
            groups[tuple(mark[i] for i in telling)].append(r)
        for group in groups.values():
            if len(group) > 1:
                named = [f"{r.xref} (line {r.line_no})" for r in group[:12]] + ([f"{len(group) - 12} more"] if len(group) > 12 else [])
                found.append((group[0].line_no, f"{', '.join(named[:-1])} and {named[-1]}: same title{' and author' if author else ''}. Compare the period, the call "
                              "number and the link. If they are one source, cite one record. If not, write the difference in the titles."))
    return [text for _, text in sorted(found)]


def _name_key(value: str) -> tuple[str, ...] | None:
    """Return the words of a full name without accents, so Nagy István and István Nagy are one.

    The surname can stand first or last. The given names keep their order, because Anna Maria and Maria Anna can be twins.
    """
    # "/Nagy/ István" gives the surname first.
    name = _full_name(re.sub(r"\A\s*(/[^/]+/)\s*([^/\s][^/]*)\Z", r"\2 \1", value) if value.lstrip().startswith("/") else value)
    words = tuple(map(_word_key, name.split())) if name else ()
    if len(words) > 12:
        return words
    return min((words[i:] + words[:i] for i in range(len(words))), default=None)


_OLD_RUSSIAN = str.maketrans("ѣіѳѵ", "еифи")


@lru_cache(maxsize=4096)
def _word_key(word: str) -> str:
    """Return a word of a name without accents, in the letters of the new Russian spelling and without the hard sign that the old one adds."""
    return re.sub(r"(?<=[бвгджзклмнпрстфхцчшщ])ъ\Z", "", _fold_name(word).translate(_OLD_RUSSIAN))


def _full_name(value: str) -> str | None:
    """Return a name to compare, or None if the given name or surname is missing or unknown."""
    if "?" in value:
        return None
    value = unicodedata.normalize("NFC", value).casefold()
    given, _, rest = value.partition("/")
    words = [[w for word in part.split() if (w := word.strip(".,;:()[]\"'"))] for part in (given, rest.replace("/", " "))]
    if "/" not in value:
        words = [words[0][:-1], words[0][-1:]]
    if not all(words) or set(words[0] + words[1]) & UNKNOWN_NAMES or set(words[0]) & UNNAMED_CHILDREN or set(words[0] + words[1]) == {"n"}:
        return None
    return " ".join(words[0] + words[1])


def _family_groups(joins: list[tuple[Node, Node, bool]], hides: Callable[..., bool]) -> tuple[int, list[str]]:
    """Count the groups of relatives that no link joins, and name each group except the largest.

    Each join holds two records and tells whether the link is a family link. An associate also joins two groups.
    """
    above: dict[int, int] = {}

    def top(key: int) -> int:
        while above.setdefault(key, key) != key:
            above[key] = above[above[key]]
            key = above[key]
        return key

    relatives = {}
    for first, second, kin in joins:
        above[top(id(first))] = top(id(second))
        if kin:
            relatives.update((id(r), r) for r in (first, second) if r.tag == "INDI")
    groups = defaultdict(list)
    for key, person in relatives.items():
        groups[top(key)].append(person)
    ranked = sorted(((min(people, key=lambda p: p.line_no), len(people)) for people in groups.values()), key=lambda item: (-item[1], item[0].line_no))
    return len(ranked), [
        f"line {person.line_no}: {_record_label(person)} {_shown_name(person, hides(person))} is the first of {size} {'person' if size == 1 else 'people'} in a family group that no link "
        f"joins to the largest group ({ranked[0][1]} people). Check for a lost link. The group can also be a line that you have not joined yet."
        for person, size in ranked[1:]]


def _children_to_find(roots: list[Node]) -> list[str]:
    """Compare the recorded number of children with the linked ones."""
    found = []
    for family in roots:
        counts = [(int(n.value), n) for n in family.find("NCHI") if re.fullmatch(r"\s*[0-9]{1,2}\s*", n.value)] if family.tag == "FAM" else []
        if not counts:
            continue
        number, node = max(counts, key=lambda item: item[0])
        linked = len(set(family.values("CHIL")) - {"@VOID@"})
        if left := max(number - linked, 0):
            found.append(f"line {node.line_no}: {_record_label(family)} NCHI gives {number}, and the tree links {linked}. {left} "
                         f"{'child remains' if left == 1 else 'children remain'} to find. Check what the number counts.")
    return found


def _children_of_people(roots: list[Node], by_xref: dict[str, Node], duplicate_ids: set[str]) -> list[str]:
    """Compare the number of children on a person with the children linked in all families of that person.

    A number that the family record already explains gives no second line, and a couple with one number gives one line.
    """
    def recorded(record: Node) -> tuple[int, int] | None:
        return max(((int(n.value), -n.line_no) for n in record.find("NCHI") if re.fullmatch(r"\s*[0-9]{1,2}\s*", n.value)), default=None)

    counts = {r.xref: (number[0], -number[1]) for r in roots if r.tag == "INDI" and r.xref not in duplicate_ids and (number := recorded(r))}
    if not counts:
        return []
    families: dict[str, dict[str, None]] = {x: {} for x in counts}
    for record in roots:
        for link in record.children if record.tag in {"INDI", "FAM"} else ():
            person, family = (record.xref, link.value.strip()) if link.tag == "FAMS" else (link.value.strip(), record.xref) if link.tag in {"HUSB", "WIFE"} else ("", "")
            if person in families and family in by_xref and by_xref[family].tag == "FAM":
                families[person][family] = None
    alike: dict[tuple, list[tuple[str, int]]] = defaultdict(list)
    for person, (number, line) in counts.items():
        linked = {x: set(by_xref[x].values("CHIL")) - {"@VOID@"} for x in families[person]}
        children = frozenset().union(*linked.values())
        explained = sum(max(own[0] - len(linked[x]), 0) for x in linked if (own := recorded(by_xref[x])))
        if number - len(children) > explained:
            alike[number, children, "" if children else person].append((person, line))
    found = []
    for (number, children, _), people in alike.items():
        left = number - len(children)
        named = " and ".join([people[0][0], *(f"{x} (line {line})" for x, line in people[1:])])
        found.append(f"line {people[0][1]}: {named} NCHI gives {number}, and the tree links {len(children)} in all families of this {'person' if len(people) == 1 else 'couple'}. "
                     f"{left} {'child remains' if left == 1 else 'children remain'} to find. Check what the number counts.")
    return found


def _children_over_count(roots: list[Node], by_xref: dict[str, Node]) -> list[str]:
    """Name each family that links more birth children than its record counts."""
    found = []
    for family in roots:
        counts = [(int(n.value), n) for n in family.find("NCHI") if re.fullmatch(r"\s*[0-9]{1,2}\s*", n.value)] if family.tag == "FAM" else []
        if not counts:
            continue
        number, node = max(counts, key=lambda item: item[0])
        links = {link.value.strip(): link for link in family.find("CHIL") if link.value.strip() not in {"", "@VOID@"}}
        if len(links) > number and (linked := sum(_is_birth_link(family, link, by_xref) for link in links.values())) > number:
            found.append(f"line {node.line_no}: {_record_label(family)} NCHI gives {number}, but the tree links {linked}. Check whether a child belongs to "
                         "another family, or whether the number counts only living children.")
    return found


def _uncited_child_links(roots: list[Node], by_xref: dict[str, Node], is_v7: bool, duplicate_ids: set[str]) -> list[str]:
    """List each child link that no citation on the family, the link or the birth supports. A living child whose name someone hid needs no citation."""
    def cited(node: Node) -> bool:
        return any(_has_source(source, by_xref, is_v7, duplicate_ids) for source in node.find("SOUR"))

    families = {r.xref for r in roots if r.tag == "FAM" and cited(r)}
    children = {(r.xref, link.value.strip()) for r in roots if r.tag == "FAM" for link in r.find("CHIL") if cited(link)}
    found = []
    for person in roots:
        links = [] if person.tag != "INDI" else [
            link for link in person.find("FAMC") if link.value.strip() in by_xref and not _is_unasserted_famc(link)
            and link.value.strip() not in families and (link.value.strip(), person.xref) not in children and not cited(link)]
        if links and not cited(person) and not any(cited(e) for e in person.children if e.tag in {"BIRT", "CHR", "BAPM", "ADOP"}) and not (_hidden_on_purpose(person, True) and not _has_died(person)):
            found += [f"line {link.line_no}: {_record_label(person)} FAMC {link.value.strip()} has no citation on the link, the family "
                      "or the birth. Cite the record that names the parents." for link in links]
    return found


def _misplaced_lines(record: Node) -> list[str]:
    """Report event and citation details that hang on the record itself, or on a name or link that takes none."""
    found = []
    owner = None
    for child in record.children:
        if child.tag in {"DATE", "PLAC", "AGE", "CAUS", "PAGE", "QUAY"}:
            cites = child.tag in {"PAGE", "QUAY"}
            holder = owner if not cites else next((n for n in reversed(list(owner.walk())) if n.tag == "SOUR"), None) if owner else None
            if holder and not cites and (holder.tag not in CITEABLE_TAGS or holder.tag == "NAME"):
                holder = None
            advice = (f"If it belongs to {holder.tag} on line {holder.line_no}, set its level to {holder.level + 1}." if holder else
                      "Set its level to one more than the line it belongs to.")
            found.append(f"line {child.line_no}: {child.tag} sits directly under {_record_label(record)}, so it belongs to no {'citation' if cites else 'event'} "
                         f"and the checks skip it. {advice}")
            continue
        owner = child
        if child.tag in CITEABLE_TAGS and child.tag != "NAME" and len(child.children) > 1:
            doubled = [nodes for tag in ("DATE", "PLAC") if len(nodes := [n for n in child.children if n.tag == tag]) > 1]
            if doubled:
                named = " and ".join(f"{'two' if len(nodes) == 2 else len(nodes)} {nodes[0].tag} lines (lines {nodes[0].line_no} and {nodes[1].line_no}"
                                     f"{f' and {len(nodes) - 2} more' if len(nodes) > 2 else ''})" for nodes in doubled)
                lost = "DIV" if record.tag == "FAM" else "BURI" if child.tag == "DEAT" else "DEAT"
                found.append(f"line {doubled[0][0].line_no}: {child.tag} holds {named}{', so the date checks skip this event' if doubled[0][0].tag == 'DATE' else ''}. "
                             f"Keep one of each, or write back the event line that is missing between them, such as 1 {lost}.")
        if child.tag in {"NAME", "SEX", "REFN", "FAMS", "FAMC", "HUSB", "WIFE", "CHIL"} and (parts := [n for n in child.children if n.tag in {"DATE", "PLAC"}]):
            first, *rest = parts
            named = first.tag + "".join(f" and {n.tag} (line {n.line_no})" for n in rest)
            found.append(f"line {first.line_no}: {named} {'sit' if rest else 'sits'} under {child.tag}, so {'they belong' if rest else 'it belongs'} to no event and the "
                         f"checks skip {'them' if rest else 'it'}. If the line of an event is lost, write it back above with level 1, such as 1 {'BIRT' if record.tag == 'INDI' else 'MARR'}.")
    return found


def _holds_contact(node: Node) -> bool:
    """Tell whether a line holds a phone, an email address, an identity number, or a DNA or medical fact."""
    if node.tag.strip("_") in CONTACT_TAGS or node.tag in SENSITIVE_TAGS:
        return bool(node.value.strip() or node.children)
    return node.tag in {"FACT", "EVEN"} and any(
        CONTACT_TYPE_RE.search(v) or SENSITIVE_TYPE_RE.search(v) for v in (unicodedata.normalize("NFC", " ".join(flatten_conc(t).split())) for t in node.find("TYPE")))


EMPTY_NAMES = UNKNOWN_NAMES | HIDDEN_NAMES | {"n"}


def _states_nothing(event: Node) -> bool:
    """Tell whether a name is blank, unknown or hidden, or whether an event is denied. No record can be cited for these."""
    if event.tag != "NAME":
        return event.value.strip().upper() == "N"
    # A first word such as Anna settles most names at once.
    first = event.value.partition(" ")[0]
    if first.isascii() and first.isalnum() and first.casefold() not in EMPTY_NAMES and not (event.children and event.children[0].tag == "CONC"):
        return False

    def words(text: str) -> set[str]:
        return set(re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text).casefold()))

    value = flatten_conc(event)
    given = words(value.partition("/")[0])
    # "Living /Hart/" keeps the surname of a hidden person.
    hidden = given <= EMPTY_NAMES and not given.isdisjoint(HIDDEN_NAMES)
    if not hidden and not words(value) <= EMPTY_NAMES:
        return False
    parts = {"GIVN", "NICK", "ROMN", "FONE", "TRAN"} | (set() if hidden else {"SURN"})
    return all(words(flatten_conc(n)) <= EMPTY_NAMES for n in event.children if n.tag in parts)


def _hidden_on_purpose(person: Node, sure: bool = False) -> bool:
    """Tell whether only a word such as Living stands in the place of the first name of a person. Unknown hides nobody.

    Sure asks for such a word in each name of the person, and X is no such word, because it can be an initial."""
    names = person.find("NAME")
    for name in names if sure else names[:1]:
        value = unicodedata.normalize("NFC", flatten_conc(name)).casefold()
        given = set(_WORD_RE.findall(value.partition("/")[0])) or set(_WORD_RE.findall(value))
        if not given <= EMPTY_NAMES or given.isdisjoint(HIDDEN_NAMES - {"x", "xx", "xxx"} if sure else HIDDEN_NAMES):
            return False
    return bool(names)


def _hidden_details(person: Node) -> str | None:
    """Name the facts, notes and photos that the record of a hidden person still holds."""
    names = [_WORD_RE.findall(unicodedata.normalize("NFC", value).casefold()) for value in person.values("NAME")]
    # Privat is a surname too, so it hides a name only without a given name before it.
    if not any(word in HIDDEN_NAMES and (word != "privat" or set(words) <= EMPTY_NAMES or place == 0) for words in names for place, word in enumerate(words)):
        return None
    held = [n for n in person.children if n.tag not in HIDDEN_RECORD_TAGS and not PROGRAM_TAG_RE.fullmatch(n.tag) and n.value.strip().upper() != "N"
            and any(part.value.strip() for part in n.walk())]
    if not held:
        return None
    named = ", ".join(f"{n.tag} (line {n.line_no})" for n in held[:12]) + (f" and {len(held) - 12} more" if len(held) > 12 else "")
    return (f"line {held[0].line_no}: {_record_label(person)} hides the name of a person, but it still holds {named}. "
            "Remove what the person did not agree to share.")


def _only_contact(event: Node) -> bool:
    """Tell whether a residence holds only an email address, a phone or a web page. That states no fact to cite."""
    parts = [n.tag for n in event.children if n.tag != "RIN" and not PROGRAM_TAG_RE.fullmatch(n.tag)]
    return not event.value.strip() and bool(parts) and all(tag.strip("_") in CONTACT_TAGS | WEB_TAGS for tag in parts)


def _web_pages(node: Node) -> list[Node]:
    """Return the web address lines of a person. An address in a citation belongs to the source."""
    return [n for child in node.children if child.tag != "SOUR" for n in
            ([child] if child.tag.strip("_") in WEB_TAGS and child.value.strip() else []) + _web_pages(child)]


def _holds_private_text(text: str) -> bool:
    """Tell whether a short text holds an email address, a phone number or a login."""
    return bool(EMAIL_RE.search(text) or PHONE_RE.search(URL_RE.sub(" ", text)) or _clean_url(text) != text)


def _is_gedcom7(version: str | None) -> bool:
    return bool(version and re.fullmatch(r"7(?:\.\d+)*", version.strip()))


def _has_source(source: Node, by_xref: dict[str, Node], is_v7: bool, duplicate_ids: set[str]) -> bool:
    value = flatten_conc(source).strip()
    if not value or (is_v7 and value == "@VOID@"):
        return any(flatten_conc(page).strip() for page in source.find("PAGE"))
    if value.startswith("@") and value.endswith("@") and not value.startswith("@@"):
        target = by_xref.get(value)
        if target is None or target.tag != "SOUR" or value in duplicate_ids:
            return False
        # An empty record names no source unless the citation itself gives the detail.
        return any(n.value.strip() and n.value.strip() != "@VOID@" and n.tag not in {"CHAN", "DATE", "TIME", "RIN", "REFN", "_UID", "UID", "QUAY"}
                   for top in (target, source) for child in top.children for n in child.walk())
    return True


def _is_tree_source(source: Node) -> bool:
    """Tell whether a source record names a collection of user trees, a family site or an imported tree file."""
    # The text of a register can mention a tree, so only a first line that is nothing but the name of a tree counts.
    firsts = [next((line for _, text in _text_lines(n) if (line := text.strip(" \t.,;:"))), "") for n in source.find("TEXT")]
    if any(map(TREE_SOURCE_RE.fullmatch, firsts)) or any(v.casefold() == "smart_matching" for v in source.values("_TYPE")):
        return True
    return any(TREE_SOURCE_RE.search(_source_text(source, tag)) for tag in ("TITL", "ABBR")) or any(
        TREE_FILES_RE.search(_source_text(source, tag)) for tag in ("PUBL", "AUTH"))


def _clean_url(url: str, depth: int = 0) -> str:
    """Hide a login before the host and the values of fields that can hold a key. Links nested over 20 deep count as a key."""
    def secret(name: str, value: str) -> bool:
        name, value = unquote(name).split("[")[0], unquote(unquote(value))
        # An OAuth code is long. A short code can be an archive reference.
        return bool(SECRET_NAME_RE.search(name)) or (name.lower() == "code" and len(value) >= 20) or (
            depth >= 20 or _clean_url(value, depth + 1) != value if re.search(r"[?&#;]|://", value) else False)

    url = URL_LOGIN_RE.sub(r"\1[hidden]@", url)
    url = PATH_FIELD_RE.sub(lambda m: f";{m[1]}=[hidden]" if secret(m[1], m[2]) else m[0], url)
    return URL_FIELD_RE.sub(lambda m: f"{m[1]}{m[2]}=[hidden]" if secret(m[2], m[3]) else m[0], url)


def _text_lines(node: Node) -> list[tuple[int, str]]:
    """Return each text line of a node with its first line number. CONC parts are joined."""
    if not node.children:
        return [(node.line_no, node.value)]
    texts = [(node.line_no, [node.value])]
    for child in node.children:
        if child.tag == "CONC":
            texts[-1][1].append(child.value)
        elif child.tag == "CONT":
            texts.append((child.line_no, [child.value]))
    return [(line_no, "".join(parts)) for line_no, parts in texts]


def _login_link_lines(node: Node) -> list[int]:
    """Return the first line of each text line whose web link holds a login or key."""
    if node.tag in {"CONC", "CONT"}:
        return []
    lines = []
    for line_no, text in _text_lines(node):
        if "://" not in text:
            continue
        links = [EMPTY_URL_FIELD_RE.sub("", url.rstrip(".,;)")) for url in URL_RE.findall(text)]
        if any(_clean_url(url) != url for url in links):
            lines.append(line_no)
    return lines


def _email_lines(node: Node, in_header: bool = False) -> list[int]:
    """Return the first line of each text line that holds an email address outside a web login."""
    return [line_no for line_no, text in _text_lines(node)
            if "@" in text and any(not (in_header and SERVICE_MAIL_RE.match(m[0]))
                                   for m in EMAIL_RE.finditer(URL_LOGIN_RE.sub(r"\1", text) if "://" in text else text))]


def _phone_lines(node: Node) -> list[int]:
    """Return the first line of each text line that holds a phone number outside a web link."""
    return [line_no for line_no, text in _text_lines(node) if SIX_DIGITS_RE.search(text)
            and PHONE_RE.search(unicodedata.normalize("NFC", URL_RE.sub(" ", text) if "://" in text else text))]


def _identity_lines(node: Node) -> list[int]:
    """Return the first line of each text line that holds an identity number or a DNA kit number."""
    return [line_no for line_no, text in _text_lines(node) if (SIX_DIGITS_RE.search(text) or "fiscale" in text.casefold())
            and IDENTITY_RE.search(unicodedata.normalize("NFC", URL_RE.sub(" ", text) if "://" in text else text))]


def _path_lines(node: Node) -> list[int]:
    """Return the first line of each text line that holds a full path outside a web link."""
    return [line_no for line_no, text in _text_lines(node) if ("/" in text or "\\" in text) and TEXT_PATH_RE.search(LINK_RE.sub(" ", text))]


def _open_life(text: str, at: int) -> bool:
    """Tell whether the word before a bracket with an open life can end the name of a person."""
    before = text[max(at - 80, 0):at].rstrip(" /.\"'”’")
    words = _WORD_RE.findall(re.split(r"[,;:.()\n]", before)[-1])
    if not words or not before.endswith(words[-1]) or not words[-1].isalpha() or not words[-1][0].isupper() or any(map(PERIODICAL_RE.match, words)):
        return False
    # "He lived in Kutno (1988-)" gives the years in a place.
    lower = next((word for word in reversed(words) if not word[0].isupper()), "")
    return lower not in PLACE_WORDS


def _surname_forms(words: list[str]) -> set[str]:
    """Return surnames in one spelling. Warszawski and Warszawska are one."""
    return {re.sub(r"(?<=.{3}[sc]k)[iay]\Z|(?<=.{3}ск)(?:ии|ая|а|ий)\Z", "", _fold_name(word)) for word in words}


def _tree_surnames(roots: list[Node]) -> set[str]:
    """Return the words of each surname in the tree."""
    texts = {part for r in roots if r.tag == "INDI" for name in r.find("NAME") for part in (name.value.split("/")[1:2] + name.values("SURN"))}
    return _surname_forms([word for text in texts for word in _WORD_RE.findall(unicodedata.normalize("NFC", text)) if len(word) > 2])


def _names_relative(before: str, surnames: set[str]) -> bool:
    """Tell whether a title ends with the full name of a person who has a surname of the tree, such as "Letters of Ewa Mill"."""
    if not (match := re.search(r"([^\W\d_]+)(,?) ([^\W\d_]+)[ /]{0,2}\Z", before[-80:].replace("/", ""))):
        return False
    first, comma, last = match.groups()
    return (first[0].isupper() and last[0].isupper() and TITLE_WORDS.isdisjoint((first.casefold(), last.casefold())) and not PERIODICAL_RE.match(first) and not PERIODICAL_RE.match(last)
            and not _surname_forms([first if comma else last]).isdisjoint(surnames))


def _recent_birth_lines(node: Node, record: Node, first_year: int, last_year: int, surnames: set[str] | frozenset[str] = frozenset()) -> list[int]:
    """Return the first line of each text line that gives a birth in these years without a death after it."""
    def repeats_record(before: str, year: int) -> bool:
        """Tell whether a note repeats the birth of the person of the record, and this person is dead."""
        return (record.tag == "INDI" and any(str(year) in v for birth in record.find("BIRT") for v in birth.values("DATE"))
                and set(_name_words(before)) - PRONOUNS <= {word for v in record.values("NAME") for word in _name_words(v)}
                and any(map(_affirms_death, record.find("DEAT") + record.find("BURI") + record.find("CREM"))))

    # A title can name a register of people "born 1930-1935", and a journal can run from 1988.
    title = node.tag in {"TITL", "ABBR", "PAGE", "SOUR"} or record.tag == "SOUR"
    lives = node.tag not in {"PAGE", "SOUR"} and record.tag != "SOUR"

    def names_somebody(before: str) -> bool:
        """Tell whether a capital letter opens the last word, or any word after the first. "Index of persons" names nobody."""
        words = [word for word in _WORD_RE.findall(before) if word.isalpha()]
        return bool(words) and any(word[0].isupper() for word in (words[-1], *words[1:]))

    def full_name(before: str) -> bool:
        """Tell whether the two words before the word for "born" can be a full name. "Kutno Parish" is none."""
        match = re.search(r"([^\W\d_]+) ([^\W\d_]+)[ ,(]{0,3}\Z", before[-80:])
        return bool(match) and all(word[0].isupper() and word.casefold() not in TITLE_WORDS and not PERIODICAL_RE.match(word) for word in match.groups())

    def names_person(before: str) -> bool:
        """Tell whether the last word can end a name. "Kutno Parish" is a place, unless the tree has the surname Parish."""
        words = _WORD_RE.findall(before)[-1:]
        return not words or words[0].casefold() not in TITLE_WORDS or not surnames.isdisjoint(_surname_forms(words))

    def recent(text: str, following: str) -> bool:
        size = len(text)
        if "(" in text and any(first_year <= int(m[1]) <= last_year and (_open_life(text, m.start()) if lives else _names_relative(text[max(m.start() - 80, 0):m.start()], surnames)) and not repeats_record(text[max(m.start() - 200, 0):m.start()], int(m[1]))
                                         for m in OPEN_LIFE_RE.finditer(text)):
            return True
        text += "\n" + following if following else ""
        born = [*BORN_RE.finditer(text), *(m for m in CHRISTENED_RE.finditer(text) if not CHRISTENED_THING_RE.search(text, max(m.start() - 90, 0), m.start())), *(m for m in SHORT_BORN_RE.finditer(text) if names_person(text[max(m.start() - 40, 0):m.start()]) and _open_life(text, m.start()) and text[max(m.start() - 3, 0):m.start()].rstrip()[-2:].isalpha())]
        births = [(m.start(), year.start(), year.end()) for m in born
                  if m.start() < size and (year := LONE_YEAR_RE.search(text, m.end(), m.end() + 35)) and not SENTENCE_END_RE.search(text, m.end(), year.start())
                  and not ("\n" in text[m.end():year.start()] and _WORD_RE.search(text, m.end(), year.start()))]
        births += [(m.start(1), m.start(1), m.end()) for m in BORN_AFTER_RE.finditer(text, 0, size)]
        for start, at, end in births:
            year = int(text[at:at + 4])
            if title and not (full_name if re.match(r" ?[-–—/] ?\d{4}(?!\d)", text[end:end + 8]) else names_somebody)(text[max(start - 200, 0):start]):
                continue
            if not first_year <= year <= last_year or repeats_record(text[max(start - 200, 0):start], year):
                continue
            after = text[end:end + 80]
            if SHORT_DIED_RE.match(after):
                continue
            died = DIED_AFTER_RE.search(after)
            between = after[:died.start()] if died else ""
            words = _WORD_RE.findall(between.casefold())
            if not died or len(words) > 6 or not KIN_WORDS.isdisjoint(words) or BORN_RE.search(between) or NEXT_PERSON_RE.search(between) or DEATH_DOUBT_RE.search(between[-25:]) or re.match(r"\s?\(?\?", after[died.end():]):
                return True
        return False

    lines = _text_lines(node)
    return [line_no for (line_no, text), (_, following) in zip(lines, [*lines[1:], (0, "")]) if (RECENT_YEAR_RE.search(text) or following and RECENT_YEAR_RE.search(following))
            and recent(unicodedata.normalize("NFC", text), unicodedata.normalize("NFC", following))]


def _source_text(node: Node, tag: str) -> str:
    return " ".join(" ".join(flatten_conc(child).split()) for child in node.find(tag)).strip()


def _author(source: Node) -> str | None:
    """Return the author of a source without contact data and identity numbers."""
    text = _clean_url(unicodedata.normalize("NFC", _source_text(source, "AUTH")))
    for private in (EMAIL_RE, IDENTITY_RE, PHONE_RE):
        text = private.sub("[hidden]", text)
    if path := TEXT_PATH_RE.search(LINK_RE.sub(lambda link: "x" * len(link[0]), text)):
        text = text[:path.start()] + "[hidden]"
    return text or None


def _links_in(text: str) -> list[str]:
    """Return the web links of a text without the marks that end a sentence. A bracket that the link opened stays."""
    links = []
    for link in LINK_RE.findall(text):
        extra, end = link.count(")") - link.count("("), len(link)
        while end and (link[end - 1] in ".,;" or link[end - 1] == ")" and extra > 0):
            extra -= link[end - 1] == ")"
            end -= 1
        links.append(link[:end])
    return links


# Database and record. The number 0 names the whole database.
ANCESTRY_RECORD_RE = re.compile(r"[0-9]{1,6},[0-9]{1,9}::0{0,9}[1-9][0-9]{0,19}")


# These keys choose a language, count a visit or hold a session. They name no record.
SITE_KEY_RE = re.compile(r"(?:ui_?|set_?)?lang(?:uage|_?code)?|lng|hl|locale|ui_locales|culture|utm_\w+|gclid|fbclid|msclkid|mc_[ce]id|_ga|sid|(?:php|j|asp)?_?sess(?:ion)?_?(?:id)?", re.I)


# These parts of a path lead to the start page, a language or a search form.
START_PAGE_RE = re.compile(r"(?:index|default|home(?:page)?|main|start|welcome|search|about|contact|login|#?!)?(?:\.\w+)?|[a-z]{2}(?:[-_][a-z]{2,4})?", re.I)


def _is_entry_link(link: str) -> bool:
    """Tell whether a web address has a path, query or fragment that can name one record."""
    base, _, fragment = link.partition("#")
    base, _, query = base.partition("?")
    path = re.sub(r"\A[a-z][a-z0-9+.-]*://", "", base.strip(), flags=re.I).split("/")[1:] + fragment.strip().split("/")[1:]
    if not all(map(START_PAGE_RE.fullmatch, path)):
        return True
    fields = [field.partition("=") for field in re.split(r"&amp;|[&;]", f"{query}&{fragment}")]
    return any(value.strip() and not SITE_KEY_RE.fullmatch(key) if mark else re.search(r"\d", key) for key, mark, value in fields)


def _names_entry(citation: Node) -> bool:
    """Tell whether a citation gives the number or the web address of one record. A link to the start page of a site names no record."""
    lines = [n for part in citation.children for n in ((part, *part.children) if part.tag == "DATA" else (part,))]
    return any(ANCESTRY_RECORD_RE.fullmatch(n.value.strip()) if n.tag == "_APID" else
               n.tag.strip("_") in WEB_TAGS | {"LINK"} and any(map(_is_entry_link, _links_in(n.value))) for n in lines)


def _asked_records(roots: list[Node], asked: list[str], families: bool = False) -> list[str]:
    """Return the record ID for each given ID or register ID in REFN. For a name, the error lists the people who have it."""
    kinds = {"INDI", "FAM"} if families else {"INDI"}
    by_xref = {r.xref: r for r in reversed(roots) if r.xref and r.xref != "@VOID@"}
    wanted = {x: f"@{x.strip().strip('@')}@" for x in asked}
    unknown = {x: ref for x, ref in wanted.items() if ref not in by_xref or by_xref[ref].tag not in kinds}
    if unknown:
        numbered: dict[str, list[Node]] = defaultdict(list)
        for r in roots:
            for refn in {v.strip().casefold() for v in r.values("REFN")} if r.tag == "INDI" and r.xref else ():
                numbered[refn].append(r)
        issues = {}
        for x, ref in unknown.items():
            refn = ref.strip("@")
            people = numbered.get(refn.casefold(), [])
            if len(people) == 1:
                wanted[x] = people[0].xref
            elif people:
                issues[ref] = f"REFN {refn} stands on {_named_records(people)}. Give the ID of the person that you mean"
            else:
                issues[ref] = f"no person {'or family ' * families}with ID {ref} and no person with REFN {refn}"
                words = _search_words(refn)
                if words and (named := [r for r in roots if r.tag == "INDI" and r.xref and any(words <= _search_words(flatten_conc(n)) for n in r.find("NAME"))]):
                    issues[ref] += f". The name fits {_named_records(named)}. Give the ID of the person that you mean"
        if issues:
            raise ValueError("; ".join(issues[ref] for ref in sorted(issues)))
    return [wanted[x] for x in asked]


def _search_words(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", _plain_letters(unicodedata.normalize("NFC", text))))


def _named_records(people: list[Node]) -> str:
    """Return "@I1@ (line 5) and @I2@ (line 9)", with at most 12 records."""
    named = [f"{r.xref} (line {r.line_no})" for r in people[:12]] + ([f"{len(people) - 12} more"] if len(people) > 12 else [])
    return ", ".join(named[:-1]) + " and " * (len(named) > 1) + named[-1]


def list_sources(roots: list[Node], selected: list[str], privacy_years: int = SHARING_YEARS) -> list[dict]:
    """Group the citations of chosen people, and of their families, by source and page. A register ID in REFN also names a person."""
    by_xref = {r.xref: r for r in reversed(roots) if r.xref}
    wanted = set(_asked_records(roots, selected, families=True))
    for xref in list(wanted):
        wanted.update(v for tag in ("FAMC", "FAMS") for v in by_xref[xref].values(tag))

    hides = _privacy_rule(by_xref, privacy_years)
    groups: dict[tuple[str, str, str], dict] = {}
    followed: set[tuple[str | None, str, str]] = set()

    def linked(node: Node) -> Node | None:
        """Return the shared note or media record that a node points to."""
        target = by_xref.get(node.value.strip()) if node.tag in {"NOTE", "SNOTE", "OBJE"} else None
        return target if target is not None and target.tag in {"NOTE", "SNOTE", "OBJE"} else None

    def texts_of(start: Node, seen: set[str]) -> list[str]:
        found = [flatten_conc(start)]
        target = linked(start)
        if target is not None and target.xref not in seen:
            seen.add(target.xref)
            found += texts_of(target, seen)
        for child in start.children:
            if child.tag not in {"CONC", "CONT", "SOUR"}:
                found += texts_of(child, seen)
        return found

    held: dict[str, list[dict]] = {}

    def repositories(source: Node) -> list[dict]:
        found = []
        for link in source.find("REPO"):
            value = " ".join(flatten_conc(link).split())
            pointer = value if POINTER_RE.fullmatch(value) and value != "@VOID@" else None
            target = by_xref.get(pointer) if pointer else None
            name = _source_text(target, "NAME") if target else "" if value == "@VOID@" or pointer else value
            item = {"repository_id": pointer, "name": shown(_clean_url(name), "repository", (target.first("NAME") if target else None) or link) or None,
                    "call_numbers": [shown(_clean_url(text), "call number", n) for n in link.find("CALN") if (text := " ".join(flatten_conc(n).split()))]}
            if pages := list(dict.fromkeys(shown(_clean_url(" ".join(flatten_conc(n).split())), "link", n) for n in _web_pages(target))) if target else []:
                item["links"] = pages
            if (pointer or name or item["call_numbers"]) and item not in found:
                found.append(item)
        return found

    names = _name_rule(roots, hides)

    def shown(text: str, what: str, node: Node) -> str:
        return f"{what} hidden for privacy (line {node.line_no})" if names(text) else text

    labelled: set[tuple[int, str]] = set()
    name_words: dict[tuple[int, bool], set[str]] = {}

    def private_words(record: Node, secret: bool) -> set[str]:
        """Return the words of three or more letters in the names of the hidden people of a record. A private event hides all of its people."""
        if (key := (id(record), secret)) not in name_words:
            people = [record] if record.tag == "INDI" else [r for n in record.children if n.tag in {"HUSB", "WIFE", "CHIL"} and (r := by_xref.get(n.value.strip()))]
            names = [n for person in people if secret or hides(person) or _has_privacy_mark(record) for top in person.children
                     if top.tag == "NAME" or top.tag in OTHER_NAME_TAGS for n in top.walk() if n.tag in NAME_PARTS | OTHER_NAME_TAGS]
            name_words[key] = {word for n in names if not POINTER_RE.fullmatch(n.value.strip()) for word in _search_words(flatten_conc(n)) if len(word) > 2}
        return name_words[key]

    def visit(record: Node, node: Node, trail: list[str], private: bool = False) -> None:
        for child in node.children:
            secret = private or not trail and bool(child.children) and _has_privacy_mark(child)
            target = linked(child)
            if target is not None:
                step = (record.xref, trail[0] if trail else child.tag, target.xref)
                if step not in followed:
                    followed.add(step)
                    visit(record, target, [*trail, child.tag], secret)
            visit(record, child, [*trail, child.tag], secret)
            if child.tag != "SOUR":
                continue
            value = " ".join(flatten_conc(child).split())
            pointer = value if re.fullmatch(r"@[^@\s]+@", value) else ""
            source = by_xref.get(pointer) if pointer else None
            if source is not None and source.tag != "SOUR":
                source = None
            page = _source_text(child, "PAGE")
            title = (_source_text(source, "TITL") or _source_text(source, "ABBR")) if source else ("" if pointer else value)
            seen: set[str] = set()
            texts = [text for start in (child, source) if start for text in texts_of(start, seen)]
            links = {shown(_clean_url(link), "link", child) for t in texts for link in _links_in(t)}
            if source is not None and pointer not in held:
                held[pointer] = repositories(source)
            if (key := (pointer, _clean_url(title), page)) not in groups:
                author = _author(source) if source else None
                groups[key] = {
                    "source_id": pointer or None, "title": shown(key[1], "title", (source.first("TITL") or source.first("ABBR") or source) if source else child) or None,
                    "author": author and shown(author, "author", source.first("AUTH")), "page": shown(_clean_url(page), "page text", child.first("PAGE") or child) or None,
                    "record_found": bool(source) if pointer else None, "repositories": held.get(pointer, []), "links": [], "record_numbers": [], "cited_by": [],
                }
            entry = groups[key]
            if page and (words := private_words(record, secret)) and not words.isdisjoint(_search_words(page)):
                entry["page"] = f"page text hidden for privacy (line {child.first('PAGE').line_no})"
            entry["links"] = sorted({*entry["links"], *links})
            entry["record_numbers"] += [n.value.strip() for n in child.walk() if n.tag == "_APID" and ANCESTRY_RECORD_RE.fullmatch(n.value.strip())]
            name = f" {_shown_name(record, secret or hides(record))}" if record.tag == "INDI" else ""
            label = f"{_record_label(record)}{name}: {'.'.join(trail) or 'whole record'}"
            if (id(entry), label) not in labelled:
                labelled.add((id(entry), label))
                entry["cited_by"].append(label)

    for record in roots:
        if record.tag in {"INDI", "FAM"} and (not selected or record.xref in wanted):
            visit(record, record, [])
    for entry in groups.values():
        entry["record_numbers"] = list(dict.fromkeys(entry["record_numbers"]))
    return list(groups.values())


def print_sources(sources: list[dict], limit: int | None = None) -> None:
    books: dict[tuple[str | None, str | None], list[dict]] = defaultdict(list)
    for item in sources:
        books[item["source_id"], item["title"]].append(item)
    print(f"Sources cited: {len(books)}, pages: {sum(bool(item['page']) for item in sources)}. Treat each as a lead until you open it. "
          "This list can name living people.")
    for number, items in enumerate(books.values(), 1):
        item = items[0]
        title = item["title"] or "(no title)"
        if item["record_found"] is False:
            title += " (source record missing)"
        print(f"\n{number}. {title}" + (f" [{item['source_id']}]" if item["source_id"] else ""))
        if item["author"]:
            print(f"   author: {item['author']}")
        for place in item["repositories"]:
            name = place["name"] or (f"{place['repository_id']} (record missing or without a name)" if place["repository_id"] else "none given")
            print(f"   repository: {name}" + (f"; call number: {', '.join(place['call_numbers'])}" if place["call_numbers"] else "")
                  + (f"; web: {', '.join(place['links'])}" if place.get("links") else ""))
        shared = set.intersection(*(set(item["links"]) for item in items)) if len(items) > 1 else set()
        for link in sorted(shared):
            print(f"   link: {link}")
        indent = "     " if len(items) > 1 else "   "
        for item in items:
            print(f"   page: {item['page'] or 'none given'}")
            for link in item["links"]:
                if link not in shared:
                    print(f"{indent}link: {link}")
            for record in item["record_numbers"]:
                print(f"{indent}Ancestry record number: {record}")
            for label in item["cited_by"][:limit]:
                print(f"{indent}cited by: {label}")
            if limit is not None and len(item["cited_by"]) > limit:
                print(f"{indent}... {len(item['cited_by']) - limit} more. Give an ID to see them.")


# The words of a path for each kind of link that is no birth link.
KIN_LINKS = {
    "adoptive": "by adoption", "foster": "through a foster link", "step": "through a step link", "guardian": "through a guardian link",
    "sealing": "through a sealing link", "other": "through a link that the tree does not mark as birth", "unclear": "through a link that may not be a birth link",
}
KIN_KINDS = (
    ("birth", re.compile(r"\A(?:birth|natural|biological)\Z", re.I)),
    ("step", re.compile(r"step|pasierb|ojczym|macoch|stief|пасын|падчериц|отчим|мачех|пасин|пасербиц|вітчим|мачух", re.I)),
    ("adoptive", re.compile(r"adopt|adopcj|przysposob|усынов|удочер|усиновл", re.I)),
    ("foster", re.compile(r"foster|pflege", re.I)),
    ("guardian", re.compile(r"guardian|ward\b|opiekun|mündel|vormund|опекун|опікун", re.I)),
    ("sealing", re.compile(r"\Asealing\Z", re.I)),
)
# A note about a stepfather says nothing about the mother.
KIN_FATHER_RE = re.compile(r"step[- ]?father|ojczym|stiefvater|отчим|вітчим", re.I)
KIN_MOTHER_RE = re.compile(r"step[- ]?mother|macoch|stiefmutter|мачех|мачух", re.I)
KIN_BACK = {"parent": "child", "child": "parent", "spouse": "spouse"}
# An answer lists this many ways by descent, and counts the rest up to the second number.
KIN_WAYS, KIN_MANY = 50, 1_000_001
KinLink = namedtuple("KinLink", "child parent family kind lines marked")
Marriage = namedtuple("Marriage", "family lines state roles")


def _tie_kind(text: str) -> str:
    return next((kind for kind, words in KIN_KINDS if words.search(text.strip())), "other")


class FamilyLinks:
    """Hold each family with its spouses and children, each person with the families, and the lines on both sides. One side can be missing.

    The set secret holds each family with a person whose place in it is marked confidential or private: on the family, on the link or on the adoption.
    With open_only, these links are left out.
    """

    def __init__(self, by_xref: dict[str, Node], open_only: bool = False):
        self.by_xref = by_xref
        self.spouses: dict[str, dict[str, list[Node]]] = defaultdict(dict)
        self.children: dict[str, dict[str, list[Node]]] = defaultdict(dict)
        self.homes: dict[str, dict[str, None]] = defaultdict(dict)
        self.unions: dict[str, dict[str, None]] = defaultdict(dict)
        self.left_out: dict[int, str] = {}
        self.known: dict[str, list[KinLink]] = {}
        self.secret: set[tuple[str, str]] = set()
        for record in by_xref.values():
            for link in record.children if record.tag in {"INDI", "FAM"} else ():
                other = by_xref.get(link.value.strip()) if link.tag in {"HUSB", "WIFE", "CHIL", "FAMC", "FAMS"} else None
                if other is None or {record.tag, other.tag} != {"INDI", "FAM"} or (link.tag in {"FAMC", "FAMS"}) != (record.tag == "INDI"):
                    continue
                person, family = (record.xref, other.xref) if record.tag == "INDI" else (other.xref, record.xref)
                below = link.tag in {"CHIL", "FAMC"}
                (self.children if below else self.spouses)[family].setdefault(person, []).append(link)
                (self.homes if below else self.unions)[person][family] = None
                if link.children and _has_privacy_mark(link):
                    self.secret.add((family, person))
        for person in [r for r in by_xref.values() if r.tag == "INDI"]:
            for event, home in [(event, n) for event in person.find("ADOP") if event.value.strip().upper() != "N" for n in event.find("FAMC")]:
                # Some programs name the adoptive family in the event only.
                family = home.value.strip()
                if family in by_xref and by_xref[family].tag == "FAM" and _has_privacy_mark(event):
                    self.secret.add((family, person.xref))
                if family in by_xref and by_xref[family].tag == "FAM" and not any(n.tag == "FAMC" for n in self.children[family].get(person.xref, ())):
                    self.children[family].setdefault(person.xref, []).append(home)
                    self.homes[person.xref][family] = None

        for family in [r.xref for r in by_xref.values() if r.tag == "FAM" and _has_privacy_mark(r)]:
            self.secret.update((family, x) for x in (*self.spouses.get(family, ()), *self.children.get(family, ())))
        for family, person in self.secret if open_only else ():
            for side, back in ((self.spouses, self.unions), (self.children, self.homes)):
                side[family].pop(person, None)
                back[person].pop(family, None)

    def is_secret(self, family: str, *people: str) -> bool:
        return any((family, x) in self.secret for x in people)

    def note_kinds(self, nodes: list[Node], role: str | None) -> list[str]:
        """Read the kind of a tie from the notes on a link. A note about one parent says nothing about the other."""
        texts = [flatten_conc(self.by_xref.get(n.value.strip(), n)) for node in nodes for n in node.children if n.tag in {"NOTE", "SNOTE"}]
        texts = [m[0] for text in texts for m in OTHER_TIE_RE.finditer(text) if m[0][:4].casefold() == "not "
                 or not NOT_BEFORE_RE.search(text[max(m.start() - 24, 0):m.start()])]
        other = {"HUSB": KIN_MOTHER_RE, "WIFE": KIN_FATHER_RE}.get(role)
        return [_tie_kind(text) for text in texts if not (other and other.search(text))]

    def parents(self, child: str) -> list[KinLink]:
        """Return one link for each parent, with its kind. A link without a mark counts as birth."""
        if child in self.known:
            return self.known[child]
        person = self.by_xref[child]
        adoptions = [(event, home) for event in person.find("ADOP") if event.value.strip().upper() != "N" for home in event.find("FAMC")]
        found: dict[str, list[KinLink]] = defaultdict(list)
        for family in self.homes.get(child, ()):
            links = self.children[family][child]
            sides = [n for n in links if n.tag == "FAMC"]
            if any(map(_is_unasserted_famc, sides)):
                sides = [n for n in sides if not _is_unasserted_famc(n)]
                if not sides:
                    self.left_out.update((n.line_no, child) for n in links)
                    continue
                links = sides + [n for n in links if n.tag == "CHIL"]
            lines = tuple(sorted(n.line_no for n in links))
            adopters = {role for _, home in adoptions if home.value.strip() == family for role in (
                [v.upper() for v in home.values("ADOP")] or ["BOTH"])}
            marks = [[_tie_kind(p.value if p.value.strip().upper() != "OTHER" else " ".join(p.values("PHRASE")) or p.value) for p in n.find("PEDI")] for n in sides]
            # One child can have a birth link and an adoption link to one family.
            marks = [next((kind for kind in kinds if kind != "birth"), "birth") for kinds in marks if kinds]
            for parent, ties in self.spouses.get(family, {}).items():
                if parent == child:
                    continue
                role = next((n.tag for n in ties if n.tag in {"HUSB", "WIFE"}), None)
                named = [v for n in links for v in n.values({"HUSB": "_FREL", "WIFE": "_MREL"}.get(role, "_FREL"))] if role else []
                if any(v.casefold() in {"disproven", "challenged"} for v in named):
                    self.left_out.update((line, child) for line in lines)
                    continue
                kinds = [_tie_kind(v) for v in named]
                if kinds:
                    kind = next((k for k in kinds if k != "birth"), "birth")
                elif role in adopters or "birth" not in marks and "BOTH" in adopters:
                    kind = "adoptive"
                elif "birth" in marks:
                    kind = "birth"
                else:
                    kind = next(iter(marks or self.note_kinds(links, role)), "")
                    if kind == "adoptive" and adopters:
                        # The event names the other parent as the one who adopted, so the mark on the whole family does not tell what this parent is.
                        kind = "unclear"
                found[parent].append(KinLink(child, parent, family, kind or "birth", lines, bool(kind)))
        ties = [min(links, key=lambda n: n.kind != "birth") for links in found.values()]
        if all(tie.kind == "birth" for tie in ties) and _names_other_tie(person, [], self.by_xref):
            # The record tells of an adoption or a step tie, but no link says which.
            ties = [tie if tie.marked or adoptions else tie._replace(kind="unclear") for tie in ties]
        self.known[child] = ties
        return ties

    def child_line(self, tie: KinLink) -> int:
        """Return the line in the record of the child that holds the link, or the first line of the link."""
        return next((n.line_no for n in self.children[tie.family][tie.child] if n.tag == "FAMC"), tie.lines[0])


def _citation_rule(roots: list[Node], links: FamilyLinks) -> Callable[..., bool]:
    """Return a function that tells whether a record supports one step of a path: a link to a parent or child, or a marriage."""
    duplicate_ids = {x for x, count in Counter(r.xref for r in roots if r.xref).items() if count > 1}
    is_v7 = _is_gedcom7(next((v for r in roots if r.tag == "HEAD" for gedc in r.find("GEDC") for v in gedc.values("VERS")), None))

    def cited(node: Node) -> bool:
        return any(_has_source(source, links.by_xref, is_v7, duplicate_ids) for source in node.find("SOUR"))

    def names_tie(event: Node, tie: KinLink) -> bool:
        """Tell whether the record of a birth or an adoption is about this family and this parent."""
        homes = event.find("FAMC")
        if event.value.strip().upper() == "N" or homes and all(home.value.strip() != tie.family for home in homes):
            return False
        # The record of a birth names the birth parents, so it supports no other kind of link.
        if event.tag != "ADOP" or tie.kind == "birth":
            return tie.kind == "birth" and (event.tag in {"BIRT", "CHR", "BAPM"} or event.tag == "ADOP" and bool(homes))
        if homes:
            role = next((n.tag for n in links.spouses[tie.family][tie.parent] if n.tag in {"HUSB", "WIFE"}), None)
            adopters = {v.strip().upper() for home in homes if home.value.strip() == tie.family for v in home.values("ADOP") or ["BOTH"]}
            return role is None or not adopters.isdisjoint({"BOTH", role})
        # An event without a family speaks of the only adoptive family. With two of them nobody can tell which.
        kinds = {t.family: t.kind for t in links.parents(tie.child) if t.kind in {"adoptive", "unclear"}}
        return {family for family, kind in kinds.items() if kind == "adoptive" or "adoptive" not in kinds.values()} == {tie.family}

    def is_cited(step: str, tie: KinLink | Marriage) -> bool:
        family = links.by_xref[tie.family]
        if cited(family):
            return True
        if step == "spouse":
            return any(cited(n) for n in family.children if n.tag in {"MARR", "MARB", "MARC", "MARL", "MARS", "ENGA", "DIV", "ANUL"}
                       or n.tag in {"HUSB", "WIFE"} and n.value.strip() in tie.roles)
        child = links.by_xref[tie.child]
        return cited(child) or any(cited(n) for n in links.children[tie.family][tie.child] + [e for e in child.children if names_tie(e, tie)])
    return is_cited


def _nth(number: int) -> str:
    return f"{number}{'th' if number % 100 in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(number % 10, 'th')}"


def _kin_name(up: int, down: int, sex: str, half: bool | None = False, kinds: frozenset[str] = frozenset()) -> str:
    """Name a relative who stands down generations below the shared ancestor, for a person who stands up generations below it.

    Half is None if the tree does not show whether the second parent is shared. Kinds holds the links that are no birth links.
    """
    def by_sex(man: str, woman: str, *other: str) -> list[str]:
        return [man] if sex == "M" else [woman] if sex == "F" else list(other)

    greats = max(up, down) - 2
    great = "great-" * greats if greats < 4 else f"{_nth(greats)} great-"
    near = up + down == 1 or up == down == 1
    if up == down == 1:
        names = by_sex("brother", "sister", "sibling")
    elif not up or not down:
        names = by_sex(*(("father", "mother", "parent") if up else ("son", "daughter", "child")))
        names = names if near else [f"{great}grand{name}" for name in names]
    elif up == 1 or down == 1:
        names = [great + name for name in (by_sex("uncle", "aunt", "uncle", "aunt") if down == 1 else by_sex("nephew", "niece", "nephew", "niece"))]
    else:
        degree, removed = min(up, down) - 1, abs(up - down)
        words = "first second third fourth fifth sixth seventh eighth ninth tenth".split()
        times = {1: "once", 2: "twice", 3: "three times", 4: "four times", 5: "five times", 6: "six times"}.get(removed, f"{removed} times")
        names = [f"{words[degree - 1] if degree <= len(words) else _nth(degree)} cousin" + (f" {times} removed" if removed else "")]
    if half is not False:
        halves = [f"half{' ' if ' ' in name or 'great-' in name else '-'}{name}" for name in names]
        names = halves if half else names + halves
    if near and len(kinds) == 1 and (kind := next(iter(kinds))) in {"adoptive", "foster", "step"}:
        first = "step" if kind == "step" else "adopted " if kind == "adoptive" and down and not up else f"{kind} "
        return " or ".join(first + name for name in names)
    return " or ".join(names) + "".join(f"{' and' if at else ''} {KIN_LINKS[kind]}" for at, kind in enumerate(sorted(kinds)))


def _with_article(name: str) -> str:
    if re.match(r"(?:former )?(?:father|mother|wife|husband|spouse|partner)\b", name):
        return f"the {name}"
    return f"{'an' if re.match(r'[aeiou]|8|1[18]th', name) else 'a'} {name}"


def _in_law_name(first: tuple[int, int], second: tuple[int, int], sex: str) -> str | None:
    """Return the common name for a path with one marriage. Each pair counts the steps up and down before and after the marriage."""
    def by_sex(man: str, woman: str, other: str) -> str:
        return man if sex == "M" else woman if sex == "F" else other

    if (first, second) in {((0, 0), (1, 1)), ((1, 1), (0, 0))}:
        return by_sex("brother-in-law", "sister-in-law", "sibling-in-law")
    if (first, second) == ((1, 0), (0, 1)):
        return _kin_name(1, 1, sex, kinds=frozenset({"step"}))
    if (first, second) == ((0, 0), (1, 0)):
        return by_sex("father-in-law", "mother-in-law", "parent-in-law")
    if (first, second) == ((0, 1), (0, 0)):
        return by_sex("son-in-law", "daughter-in-law", "child-in-law")
    up, down = first if second == (0, 0) else second
    if second == (0, 0) and up and not down or first == (0, 0) and down and not up:
        name = _kin_name(up, down, sex)
        return f"step{name}" if up + down == 1 else f"step-{name}"
    if second == (0, 0) and down == 1 and up > 1 or first == (0, 0) and up == 1 and down > 1:
        return f"{_kin_name(up, down, sex)} by marriage"
    return None


def kinship(roots: list[Node], first: str, second: str, privacy_years: int) -> dict:
    """Name each way in which two people are related, with the path person by person and the links that no citation supports.

    The way by descent goes up from both people to the nearest shared ancestors. A way through a marriage counts if it is short,
    or if no other way joins the two people.
    """
    by_xref: dict[str, Node] = {}
    for record in roots:
        if record.xref and record.xref != "@VOID@":
            by_xref.setdefault(record.xref, record)
    start, goal = _asked_records(roots, [first, second])
    if start == goal:
        raise ValueError("--kinship needs two different people")
    duplicate_ids = {x for x, count in Counter(r.xref for r in roots if r.xref).items() if count > 1}

    links_of = FamilyLinks(by_xref, open_only=True)
    spouses, children, unions, left_out, parents = links_of.spouses, links_of.children, links_of.unions, links_of.left_out, links_of.parents
    circles: set[str] = set()

    def below(parent: str) -> list[KinLink]:
        found = {}
        for family in unions[parent]:
            for child in children[family]:
                found.update((child, tie) for tie in parents(child) if tie.parent == parent)
        return list(found.values())

    def marriages(person: str) -> list[tuple[str, Marriage]]:
        """Return each spouse once. Of two records for one couple, the one that tells of a lasting marriage counts."""
        ranks = ("", "former ", "no event", "partner")
        found: dict[str, Marriage] = {}
        for family in unions[person]:
            record = by_xref[family]
            events = [e for e in record.children if e.tag in {"MARR", "DIV", "ANUL"}]
            denied = "MARR" in record.values("NO") or any(e.tag == "MARR" and e.value.strip().upper() == "N" for e in events)
            ended = any(e.tag != "MARR" and e.value.strip().upper() != "N" for e in events)
            state = "former " if ended else "partner" if denied else "" if any(e.tag == "MARR" for e in events) else "no event"
            for other, links in spouses[family].items():
                if other != person and (other not in found or ranks.index(state) < ranks.index(found[other].state)):
                    roles = {x: next((n.tag for n in spouses[family][x] if n.tag != "FAMS"), "") for x in (person, other)}
                    found[other] = Marriage(family, tuple(sorted(n.line_no for x in (person, other) for n in spouses[family][x])), state, roles)
        return list(found.items())

    def sex_of(x: str) -> str:
        sexes = {v.upper() for v in by_xref[x].values("SEX")}
        return next(iter(sexes)) if len(sexes) == 1 else "" if not sexes else "?"

    def spouse_word(marriage: Marriage, x: str) -> str:
        if marriage.state == "partner":
            return "partner"
        sex = sex_of(x) or {"HUSB": "M", "WIFE": "F"}.get(marriage.roles.get(x, ""), "")
        return f"{marriage.state if marriage.state == 'former ' else ''}{ {'M': 'husband', 'F': 'wife'}.get(sex, 'spouse')}"

    def by_birth(child: str) -> set[str]:
        return {tie.parent for tie in parents(child) if tie.kind == "birth"}

    def is_half(one: str, two: str) -> bool | None:
        """Tell whether two children of one birth parent have different second parents. None means that the tree does not show it."""
        shared = by_birth(one) & by_birth(two)
        if len(shared) != 1:
            return False
        rest = [by_birth(x) - shared for x in (one, two)]
        others = [{tie.parent for tie in parents(x) if tie.kind not in {"birth", "unclear"}} for x in (one, two)]
        if all(rest) or rest[0] & others[1] or rest[1] & others[0]:
            return True
        homes_of = [{tie.family for tie in parents(x) if tie.parent in shared} for x in (one, two)]
        return False if not any(rest) and homes_of[0] & homes_of[1] else None

    def turned(people: list[str], links: list) -> tuple[list[str], list]:
        return people[::-1], [(KIN_BACK[step], tie) for step, tie in reversed(links)]

    def names_of(people: list[str], links: list) -> tuple[str, str]:
        """Return the common name of the last person for the first one, and the same in the words of the path."""
        parts, shape, plain = [], [], True
        at = 0
        while at <= len(links):
            end = next((n for n in range(at, len(links)) if links[n][0] == "spouse"), len(links))
            up = sum(step == "parent" for step, _ in links[at:end])
            down = end - at - up
            shape.append((up, down))
            if up or down:
                kinds = frozenset(tie.kind for _, tie in links[at:end]) - {"birth"}
                plain = plain and not kinds
                half = is_half(people[at + up - 1], people[at + up + 1]) if up and down and links[at + up - 1][1].kind == links[at + up][1].kind == "birth" else False
                parts.append(_kin_name(up, down, sex_of(people[end]), half, kinds))
            if end < len(links):
                parts.append(spouse_word(links[end][1], people[end + 1]))
            at = end + 1
        full = parts[0]
        # The words of a long chain help nobody. The path still names each step.
        if len(shape) > 5:
            return (f"relative through {len(shape) - 1} marriages",) * 2
        for part in parts[1:]:
            full = f"{part} of {_with_article(full)}"
        name = _in_law_name(*shape, sex_of(people[-1])) if plain and len(shape) == 2 and any(map(any, shape)) else None
        state = next((tie.state for step, tie in links if step == "spouse"), "")
        # The father of a partner without a marriage is no father-in-law.
        return f"{state if state == 'former ' else ''}{name}" if name and state != "partner" else full, full

    def climb(person: str) -> tuple[list[tuple], dict[str, list[int]], dict[str, int], dict[str, list[KinLink]]]:
        """Follow the parents up. A state holds the person, the state below, the link, the distance, and whether a link is no birth link.

        Return the states, the nearest states of each ancestor, the number of all lines to each ancestor, and the links that lead up to each ancestor.
        """
        lower: dict[str, list[KinLink]] = {person: []}
        order = [person]
        for x in order:
            for tie in parents(x):
                if tie.parent not in lower:
                    lower[tie.parent] = []
                    order.append(tie.parent)
                lower[tie.parent].append(tie)
        # Cousin marriages double the lines in each generation, so count them from child to parent and do not walk each one.
        waiting = {x: len(ties) for x, ties in lower.items()}
        lines = Counter({person: 1})
        counted = dict.fromkeys(x for x in order if not waiting[x])
        done = list(counted)
        for x in done:
            for tie in parents(x):
                lines[tie.parent] = min(lines[tie.parent] + lines[x], KIN_MANY)
                waiting[tie.parent] -= 1
                if not waiting[tie.parent]:
                    counted[tie.parent] = None
                    done.append(tie.parent)
        states: list[tuple] = []
        nearest: dict[str, list[int]] = defaultdict(list)
        heap = [(0, False, 0, person, None, None)]
        pushed = 0
        while heap:
            distance, mixed, _, x, back, tie = heappop(heap)
            if len(nearest[x]) == KIN_WAYS:
                continue
            at = len(states)
            nearest[x].append(at)
            states.append((x, back, tie, distance, mixed))
            # A person without a full count stands on or above a circle.
            trail, below_it = set(), at
            while below_it is not None and states[below_it][0] not in counted:
                trail.add(states[below_it][0])
                below_it = states[below_it][1]
            for tie in parents(x):
                if tie.parent in trail:
                    circles.add(tie.parent)
                elif len(nearest[tie.parent]) < KIN_WAYS:
                    pushed += 1
                    heappush(heap, (distance + 1, mixed or tie.kind != "birth", pushed, tie.parent, at, tie))
        lines.update({x: len(nearest[x]) - lines[x] for x in order if x not in counted})
        return states, nearest, lines, lower

    def line_to(states: list[tuple], at: int) -> tuple[list[str], list]:
        """Return the people from the start up to one state, and the links between them."""
        people, links = [], []
        while at is not None:
            person, back, tie, *_ = states[at]
            people.append(person)
            if tie:
                links.append(("parent", tie))
            at = back
        return people[::-1], links[::-1]

    def descents() -> tuple[int, list[tuple[list[str], list, list[str]]]]:
        """Return the ways by descent, the closest first: the people, the links and the shared ancestors."""
        (up_states, up_near, up_lines, up_ties), (down_states, down_near, down_lines, down_ties) = climb(start), climb(goal)
        common = up_ties.keys() & down_ties.keys()
        # Each group holds the lines on both sides that join two people below the same shared ancestors.
        groups, total = [], 0
        meetings: dict[tuple[str, str], list[tuple[str, KinLink, KinLink]]] = defaultdict(list)
        for top in sorted(common, key=lambda x: by_xref[x].line_no):
            if top in (start, goal):
                groups.append((up_near[goal], [None], False, [(top, None, None)]) if top == goal else ([None], down_near[start], False, [(top, None, None)]))
                total += up_lines[goal] if top == goal else down_lines[start]
                continue
            for tie in up_ties[top]:
                for tie_too in down_ties[top]:
                    # If both children are shared ancestors too, this way only repeats a nearer one.
                    if tie.child != tie_too.child and not (tie.child in common and tie_too.child in common):
                        meetings[tie.child, tie_too.child].append((top, tie, tie_too))
        for (one, two), tops in meetings.items():
            by_kind: dict[frozenset[str], list] = defaultdict(list)
            for item in tops:
                by_kind[frozenset({item[1].kind, item[2].kind}) - {"birth"}].append(item)
            for kinds, items in by_kind.items():
                # The wife of the shared father is a step-parent of his other children, so the half relation says it all.
                if kinds != {"step"} or frozenset() not in by_kind:
                    groups.append((up_near[one], down_near[two], bool(kinds), items))
                    total += up_lines[one] * down_lines[two]
        heap = []

        def offer(number: int, i: int, j: int) -> None:
            ups, downs, mixed, items = groups[number]
            if i < len(ups) and j < len(downs):
                ends = [states[at] for states, at in ((up_states, ups[i]), (down_states, downs[j])) if at is not None]
                length = sum(state[3] for state in ends) + 2 * (len(ends) == 2)
                heappush(heap, (length, mixed or any(state[4] for state in ends), by_xref[items[0][0]].line_no, number, i, j))

        for number in range(len(groups)):
            offer(number, 0, 0)
        ways = []
        while heap and len(ways) < KIN_WAYS:
            *_, number, i, j = heappop(heap)
            ups, downs, _, items = groups[number]
            ways.append((ups[i], downs[j], items))
            offer(number, i + 1, j)
            if not i:
                offer(number, 0, j + 1)
        found = []
        for at, other, tops in ways:
            top, tie, tie_too = tops[0]
            people, links = line_to(up_states, at) if at is not None else ([], [])
            if tie:
                people, links = [*people, top], [*links, ("parent", tie)]
            if other is not None:
                rest, back = turned(*line_to(down_states, other))
                people, links = people + rest, [*links, *([("child", tie_too)] if tie_too else []), *back]
            found.append((people, links, [t[0] for t in tops]))
        return total, found

    def short_marriages() -> list[tuple[list[str], list]]:
        """Return the ways with a marriage and up to four links that say more than the parents and children already do."""
        found = []
        waiting = [([start], [])]
        while waiting:
            people, links = waiting.pop()
            here, step = people[-1], links[-1][0] if links else ""
            if here == goal:
                if any(s == "spouse" for s, _ in links):
                    found.append((people, links))
                continue
            if len(links) == 4:
                continue
            nexts = [("parent", tie, tie.parent) for tie in parents(here)] if step != "child" else []
            for tie in below(here):
                # Siblings meet in one of their shared parents only.
                both = [t.parent for t in parents(people[-2]) if t.parent in {b.parent for b in parents(tie.child)}] if step == "parent" else [here]
                if both[:1] == [here] and not any(t.parent in people[:-1] for t in parents(tie.child)):
                    nexts.append(("child", tie, tie.child))
            nexts += [("spouse", marriage, x) for x, marriage in marriages(here) if not any(t.parent == x for p in people for t in parents(p))]
            waiting += [([*people, x], [*links, (move, tie)]) for move, tie, x in nexts if x not in people]
        return sorted(found, key=lambda way: len(way[1]))

    def any_marriage() -> tuple[list[str], list] | None:
        """Return the shortest way through marriages, with the fewest marriages among equal ones."""
        states = [(start, None, None)]
        heap = [(0, 0, 0, "up")]
        done = set()
        while heap:
            length, weddings, at, phase = heappop(heap)
            person = states[at][0]
            if (person, phase) in done:
                continue
            done.add((person, phase))
            if person == goal:
                people, links = [], []
                while at is not None:
                    person, at, link = states[at]
                    people.append(person)
                    links += [link] if link else []
                return people[::-1], links[::-1]
            for move, tie, x in [*((("parent", t, t.parent) for t in parents(person)) if phase == "up" else ()), *(("child", t, t.child) for t in below(person)),
                                 *(("spouse", m, x) for x, m in marriages(person))]:
                then = "down" if move == "child" else "up"
                if (x, then) not in done:
                    states.append((x, at, (move, tie)))
                    heappush(heap, (length + 1, weddings + (move == "spouse"), len(states) - 1, then))
        return None

    is_cited = _citation_rule(roots, links_of)

    def shown(x: str) -> dict:
        if _has_privacy_mark(by_xref[x]):
            return {"id": x, "name": "(name left out, because the record is marked confidential or private)"}
        if hides(by_xref[x]):
            return {"id": x, "name": "(name left out, because the person may be living)"}
        name = name_of(by_xref[x])
        # A name can hold an email address or a number by mistake.
        return {"id": x, "name": "(name left out, because it holds a contact or an ID number)" if _holds_private_text(name) or IDENTITY_RE.search(name) else name}

    def label(x: str) -> str:
        return f"{x} {shown(x)['name']}"

    hides = _privacy_rule(by_xref, privacy_years)
    total, found = descents()
    too_many = total >= KIN_MANY
    total = min(total, KIN_MANY - 1)
    ways = [(people, links, tops, *names_of(people, links)) for people, links, tops in found]
    weddings = [(people, links, [], *names_of(people, links)) for people, links in short_marriages()]
    shortest = min((len(way[1]) for way in weddings), default=0)
    # A long way through a marriage says little about two people who share an ancestor.
    weddings = [way for way in weddings if way[3] != way[4] or len(way[1]) == (1 if ways else shortest)]
    if not ways and not weddings and (way := any_marriage()):
        weddings = [(*way, [], *names_of(*way))]
    total += len(weddings)
    ways = sorted(ways + weddings, key=lambda way: len(way[1]))

    relations, uncited, notes = [], {}, []
    named: dict[str, None] = {}
    for people, links, tops, name, full in ways:
        tail = turned(people, links)
        reverse = names_of(*tail)[0]
        path = [{**shown(start), "step": "start", "link": None, "family": None, "lines": [], "cited": None}]
        for x, (step, tie) in zip(people[1:], links):
            supported = is_cited(step, tie)
            kind = tie.kind if step != "spouse" else {"former ": "former marriage", "partner": "no marriage", "no event": "couple without a marriage event"}.get(tie.state, "marriage")
            path.append({**shown(x), "step": step, "link": kind, "family": tie.family, "lines": list(tie.lines), "cited": supported})
            if not supported and step == "spouse":
                one, two = tie.roles
                uncited[tie.lines[0], one] = f"line {tie.lines[0]}: {tie.family}, the couple {one} and {two}, has no citation on the family or the marriage."
            elif not supported:
                line = links_of.child_line(tie)
                where = "the link, the family or the birth" if tie.kind == "birth" else "the link, the family or an adoption event for this family"
                uncited[line, tie.child] = f"line {line}: {tie.child} FAMC {tie.family} has no citation on {where}."
        named.update(dict.fromkeys(people + tops))
        up = sum(step == "parent" for step, _ in links)
        half = is_half(people[up - 1], people[up + 1]) if tops and 0 < up < len(links) and links[up - 1][1].kind == links[up][1].kind == "birth" else False
        relations.append({
            "relation": name, "in_full": full, "reverse_relation": reverse, "by": "parent links" if tops else "marriage", "half": half,
            "sentence": f"{label(goal)} is {_with_article(name)} of {label(start)}" + (f": {_with_article(full)}." if full != name else "."),
            "reverse_sentence": f"{label(start)} is {_with_article(reverse)} of {label(goal)}.",
            "shared_ancestors": [shown(x) for x in tops] if 0 < up < len(links) else [],
            "generations": [up, len(links) - up] if tops else None, "links": len(links), "path": path,
        })
        if half is None:
            notes.append(f"The tree does not name a second parent for both {people[up - 1]} and {people[up + 1]}. A full and a half relation are both possible.")
        if not tops and name.startswith(("step", "former step")):
            # A step-parent can be the birth parent whom the tree does not name.
            ends = [x for x, (step, _) in ((people[0], links[0]), (people[-1], links[-1])) if (step == "parent" if x == people[0] else step == "child")]
            notes += [f"The tree does not name both birth parents of {x}, so the step relation is not certain." for x in ends if len(by_birth(x)) < 2]
    ties = [(step, tie) for _, links, *_ in ways for step, tie in links]
    if plain := sorted({tie.child for step, tie in ties if step != "spouse" and tie.kind == "birth" and not tie.marked}):
        notes.append(f"{len(plain)} parent link{'s' * (len(plain) != 1)} on these paths ha{'s' if len(plain) == 1 else 've'} no mark for the kind. A link without a mark counts as birth.")
    if lines := sorted({tie.lines[0] for step, tie in ties if step != "spouse" and len({n.tag for n in children[tie.family][tie.child]}) == 1}
                       | {tie.lines[0] for step, tie in ties if step == "spouse" and len(tie.lines) < 4}):
        notes.append(f"Only one side holds the link on line{'s' * (len(lines) != 1)} {', '.join(map(str, lines[:8]))}. Run the check without --kinship and repair it.")
    if doubled := sorted(x for x in {*named, start, goal} if x in duplicate_ids):
        notes.append(f"{', '.join(doubled)} stand{'s' * (len(doubled) == 1)} more than once in the file. This answer read the first record of each.")
    if skipped := sorted(line for line, child in left_out.items() if not ways or child in named):
        notes.append(f"Links marked as challenged or disproven do not count here: line{'s' * (len(skipped) != 1)} {', '.join(map(str, skipped[:8]))}"
                     f"{f' and {len(skipped) - 8} more' if len(skipped) > 8 else ''}.")
    if ways and not any(tops for _, _, tops, *_ in ways):
        notes.insert(0, "These paths go through marriages. The tree shows no shared ancestor.")
    if circles:
        notes.append(f"The parent links form a circle at {', '.join(sorted(circles)[:8])}, so somebody is an own ancestor. Correct them before you trust this answer.")
    if not ways and (both := {tie.child for tie in below(start)} & {tie.child for tie in below(goal)}):
        notes.append(f"Both are parents of {', '.join(sorted(both))}, but no family record joins them as a couple.")
    if too_many:
        notes.append(f"Cousin marriages make more than {KIN_MANY - 1} ways. This answer stopped counting there.")
    today = date.today()
    cutoff = (today.year - privacy_years, today.month, today.day)
    marked = [x for x in named or (start, goal) if _has_privacy_mark(by_xref[x])]
    marked += dict.fromkeys(tie.family for step, tie in ties
                            if step == "spouse" and any(_has_privacy_mark(e) for e in by_xref[tie.family].children if e.tag in COUPLE_TAGS))
    if closed := len({family for family, _ in links_of.secret}):
        notes.append(f"In this tree, {closed} family record{' holds' if closed == 1 else 's hold'} links that are marked confidential or private. "
                     "This answer does not use them, so a path can be missing.")
    living = [x for x in named or (start, goal) if _privacy_notice(by_xref[x], cutoff) or _privacy_unassessed(by_xref[x]) or _says_alive(by_xref[x])]
    return {
        "people": [shown(start), shown(goal)], "related": bool(relations), "relations": relations, "more_relations": max(total - len(relations), 0),
        "uncited_links": list(uncited.values()), "may_be_living": living, "marked_private": marked, "marked_families_left_out": closed, "notes": list(dict.fromkeys(notes)),
    }


def print_kinship(answer: dict, limit: int = 5) -> None:
    first, second = (f"{p['id']} {p['name']}" for p in answer["people"])
    ways = answer["relations"]
    count = len(ways) + answer["more_relations"]
    if not ways:
        print(f"The tree holds no path between {first} and {second}. That does not prove that they are no relatives: a parent or a marriage can be missing.")
    elif count > 1:
        print(f"{first} and {second} are related in {count} ways.")
    words = {"parent": ("parent", "parents"), "child": ("child", "child"), "spouse": ("spouse", "spouse")}
    for number, way in enumerate(ways[:limit], 1):
        print(f"{f'{chr(10)}{number}. ' if count > 1 else ''}{way['sentence']}")
        if way["reverse_relation"] != way["relation"]:
            print(f"   {way['reverse_sentence']}")
        tops = way["shared_ancestors"]
        if tops:
            up, down = way["generations"]
            print(f"   shared ancestor{'s' * (len(tops) > 1)}: {' and '.join(p['id'] + ' ' + p['name'] for p in tops)}, "
                  f"{up} generation{'s' * (up != 1)} above {answer['people'][0]['id']} and {down} above {answer['people'][1]['id']}")
        print(f"   path, {way['links']} link{'s' * (way['links'] != 1)}:")
        for at, step in enumerate(way["path"]):
            if not at:
                print(f"     {step['id']} {step['name']}")
                continue
            both = tops if tops and at == way["generations"][0] else [step]
            kind = "" if step["link"] in {"birth", "marriage"} else f"{step['link']}, "
            print(f"     {words[step['step']][len(both) > 1]}: {' and '.join(p['id'] + ' ' + p['name'] for p in both)} ({kind}{step['family']}, "
                  f"line{'s' * (len(step['lines']) != 1)} {', '.join(map(str, step['lines']))}){'' if step['cited'] else ', no citation'}")
    if count > limit:
        print(f"\n{count - min(len(ways), limit)} more distant ways are not shown." + (" Use --json for more of them." if len(ways) > limit else ""))
    if answer["uncited_links"]:
        print(f"\nLinks without a citation: {len(answer['uncited_links'])}. Cite the record that names the parents or the couple.")
        for item in answer["uncited_links"]:
            print(f"  - {item}")
    for note in answer["notes"]:
        print(f"\n{note}" if note == answer["notes"][0] else note)
    if living := [x for x in answer["may_be_living"] if x not in answer["marked_private"]]:
        print(f"\nThis answer names people who may be living: {', '.join(living)}. Review privacy before you share it.")
    if marked := answer["marked_private"]:
        print(f"\nThis answer uses records that are marked confidential or private: {', '.join(marked)}. Ask the owner of the tree before you share it.")


# These events show that a person was alive in that year, or had lived before it.
DATED_LIFE_TAGS = LIFE_EVENTS.keys() | {"BIRT", "DEAT", "BURI", "CREM"}
COUPLE_TAGS = {"MARR", "MARB", "MARC", "MARL", "MARS", "ENGA", "DIV", "ANUL"}


def _shown_text(text: str, what: str) -> str:
    """Return a name, date or place, or a remark if it holds something private."""
    if _holds_private_text(text) or IDENTITY_RE.search(text) or TEXT_PATH_RE.search(LINK_RE.sub(lambda link: "x" * len(link[0]), text)):
        return f"({what} left out, because it holds a contact, a login, an ID number or a file path)"
    return text


def _date_and_place(event: Node) -> dict:
    """Return the first date and place of an event. A phrase stands in brackets if the date is empty."""
    dates = [" ".join(n.value.split()) or f"({_source_text(n, 'PHRASE')})" for n in event.find("DATE")]
    places = [" ".join(flatten_conc(n).split()) for n in event.find("PLAC")]
    when, where = (next((v for v in values if not _is_missing(v)), None) for values in (dates, places))
    return {"date": when and _shown_text(when, "date"), "place": where and _shown_text(where, "place"), "line": event.line_no}


def list_gaps(roots: list[Node], person: str, privacy_years: int) -> dict:
    """List each ancestor of a person whose father or mother the tree does not name, the nearest generation first.

    Only birth links lead up. People who may be living, and people whose record is marked confidential or private, are counted and not named. A record without dates is named only if an old event
    of the person, a spouse, a parent or a descendant shows that the person was born before the privacy window.
    """
    by_xref: dict[str, Node] = {}
    for record in roots:
        if record.xref and record.xref != "@VOID@":
            by_xref.setdefault(record.xref, record)
    start, = _asked_records(roots, [person])
    links = FamilyLinks(by_xref)
    today = date.today()
    cutoff = (today.year - privacy_years, today.month, today.day)

    def is_old(record: Node, tags: set[str], limit: int = cutoff[0]) -> bool:
        years = [_last_year(when.value) for event in record.children if event.tag in tags and event.value.strip().upper() != "N"
                 for when in event.find("DATE") if not _doubts_date(when)]
        return any(year and 1000 <= year < limit for year in years)

    old = {x for x, r in by_xref.items() if r.tag == "INDI" and is_old(r, DATED_LIFE_TAGS)}
    # The spouses and children of these people were born before the window too: nobody marries or has a child at 100 years of age, or two years after death.
    early = {x for x in old if is_old(by_xref[x], {"DEAT", "BURI", "CREM"}, cutoff[0] - 1) or is_old(by_xref[x], {"BIRT", "CHR", "BAPM"}, cutoff[0] - 100)}
    old.update(x for family, couple in links.spouses.items() if not early.isdisjoint(couple) or is_old(by_xref[family], COUPLE_TAGS) for x in couple)
    old.update(x for x in links.homes if any(tie.kind == "birth" and tie.parent in early for tie in links.parents(x)))
    waiting = list(old)
    while waiting:
        parents = {tie.parent for tie in links.parents(waiting.pop()) if tie.kind == "birth"} - old
        old |= parents
        waiting += parents

    def may_live(x: str) -> bool:
        return bool(_privacy_notice(by_xref[x], cutoff)) or _says_alive(by_xref[x]) or x not in old and _privacy_unassessed(by_xref[x])

    def is_hidden(x: str) -> bool:
        return may_live(x) or _has_privacy_mark(by_xref[x])

    def sex_of(x: str) -> str:
        sexes = {v.strip().upper() for v in by_xref[x].values("SEX")}
        return next(iter(sexes)) if len(sexes) == 1 else ""

    def shown(x: str) -> dict:
        return {"id": x, "name": _shown_text(name_of(by_xref[x]), "name")}

    def missing(x: str) -> list[str]:
        ties = [tie for tie in links.parents(x) if tie.kind in {"birth", "unclear"}]
        if len(ties) != 1:
            return [] if ties else ["father", "mother"]
        sex = sex_of(ties[0].parent)
        if sex not in {"M", "F"}:
            sex = next(({"HUSB": "M", "WIFE": "F"}[n.tag] for n in links.spouses[ties[0].family][ties[0].parent] if n.tag != "FAMS"), "")
        return [{"M": "mother", "F": "father"}.get(sex, "father or mother")]

    generations = {start: 0}
    order = [start]
    closed = set()
    for x in order:
        for tie in links.parents(x):
            if tie.kind in {"birth", "unclear"} and links.is_secret(tie.family, x, tie.parent):
                closed.add(x)
            elif tie.kind in {"birth", "unclear"} and tie.parent not in generations:
                generations[tie.parent] = generations[x] + 1
                order.append(tie.parent)

    # A parent of unknown sex gives no side.
    sides: dict[str, set[str]] = defaultdict(set)
    first: dict[str, set[str]] = defaultdict(set)
    for tie in links.parents(start) if start not in closed else ():
        if tie.kind in {"birth", "unclear"}:
            first[{"M": "father", "F": "mother"}.get(sex_of(tie.parent), "")].add(tie.parent)
    for side, waiting in first.items():
        above = list(waiting)
        for x in above:
            sides[x].add(side)
            above += [y for y in dict.fromkeys(tie.parent for tie in links.parents(x) if tie.kind in {"birth", "unclear"}) if x not in closed and side not in sides[y] and not sides[y].add(side)]

    def side_of(x: str) -> str | None:
        if generations[x] < 2 or "" in sides[x]:
            return None
        return "both" if len(sides[x]) > 1 else next(iter(sides[x]), None)

    # The way with the fewest links without a citation, as their number and the first lines from the start up.
    is_cited = _citation_rule(roots, links)
    weak: dict[str, tuple[int, tuple[int, ...]]] = {start: (0, ())}
    ways, settled = deque([start]), set()
    while ways:
        if (x := ways.popleft()) in settled:
            continue
        settled.add(x)
        for tie in links.parents(x):
            if tie.kind in {"birth", "unclear"} and not links.is_secret(tie.family, x, tie.parent):
                supported, (count, lines) = is_cited("parent", tie), weak[x]
                if not supported:
                    count, lines = count + 1, (*lines, links.child_line(tie))[:8]
                if tie.parent not in weak or count < weak[tie.parent][0]:
                    weak[tie.parent] = count, lines
                    (ways.appendleft if supported else ways.append)(tie.parent)

    ancestors, living, marked, notes = [], 0, 0, []
    def baptized(x: str) -> dict:
        """Return the first dated birth, christening or baptism, if possible one with a place. The entry can name the grandparents."""
        events = [{"tag": tag, **_date_and_place(e)} for tag in ("BIRT", "CHR", "BAPM") for e in by_xref[x].find(tag)
                  if e.value.strip().upper() != "N" and not _holds_contact(e) and not _has_privacy_mark(e)]
        events = [e for e in events if e["date"]]
        return next((e for e in events if e["place"]), events[0] if events else None)

    for x in order:
        gap = missing(x)
        if not gap or x in closed:
            continue
        if may_live(x):
            living += 1
            continue
        if is_hidden(x):
            marked += 1
            continue
        relatives: dict[str, None] = {}
        secret: dict[str, None] = {}
        spouses, children = [], {}
        for family in links.unions.get(x, ()):
            marriages = [_date_and_place(e) for e in by_xref[family].find("MARR") if e.value.strip().upper() != "N" and not _has_privacy_mark(e)]
            marriages = [m for m in marriages if m["date"] or m["place"]]
            others = [y for y in links.spouses[family] if y != x]
            relatives.update(dict.fromkeys(others))
            secret.update(dict.fromkeys(y for y in (*others, *(y for y in links.children.get(family, ()) if any(tie.parent == x for tie in links.parents(y))))
                                        if links.is_secret(family, x, y)))
            if links.is_secret(family, x):
                continue
            spouses += [{**shown(y), "family": family, "marriages": marriages} for y in others if not is_hidden(y) and y not in secret]
            if not others and marriages:
                spouses.append({"id": None, "name": None, "family": family, "marriages": marriages})
            for child in links.children.get(family, ()):
                kind = next((tie.kind for tie in links.parents(child) if tie.parent == x), None)
                if kind:
                    relatives[child] = None
                    if not is_hidden(child) and child not in secret:
                        children[child] = {**shown(child), "link": kind, "event": baptized(child)}
        others = [tie for tie in links.parents(x) if tie.kind not in {"birth", "unclear"}]
        relatives.update(dict.fromkeys(tie.parent for tie in others))
        secret.update(dict.fromkeys(tie.parent for tie in others if links.is_secret(tie.family, x, tie.parent)))
        relatives.update(secret)
        events = [{"tag": e.tag, "type": _shown_text(_plain_kind(e), "type") or None, **_date_and_place(e)} for e in by_xref[x].children
                  if e.tag in CITEABLE_TAGS and e.value.strip().upper() != "N" and not _holds_contact(e) and not _has_privacy_mark(e)]
        ancestors.append({
            **shown(x), "generation": generations[x], "relation": _kin_name(generations[x], 0, sex_of(x)) if generations[x] else "start", "side": side_of(x),
            "line": by_xref[x].line_no, "missing": gap, "uncited_links_below": list(weak[x][1]), "uncited_links_below_count": weak[x][0], "events": [e for e in events if e["date"] or e["place"]], "spouses": spouses, "children": list(children.values()),
            "other_parents": [{**shown(tie.parent), "link": tie.kind} for tie in others if not is_hidden(tie.parent) and tie.parent not in secret],
            "living_relatives_not_named": sum(map(may_live, relatives)),
            "marked_relatives_not_named": sum(not may_live(y) and (y in secret or is_hidden(y)) for y in relatives),
        })
    if unclear := sum(any(tie.kind == "unclear" for tie in links.parents(x)) for x in order):
        notes.append(f"{unclear} record{'s' * (unclear != 1)} on these lines tell{'s' * (unclear == 1)} of an adoption or a step tie, but not which link it is. This list follows the link.")
    if wrong := sorted(line for line, child in links.left_out.items() if child in generations):
        notes.append(f"Links marked as challenged or disproven do not count here: line{'s' * (len(wrong) != 1)} {', '.join(map(str, wrong[:8]))}"
                     f"{f' and {len(wrong) - 8} more' if len(wrong) > 8 else ''}.")
    counts = Counter(r.xref for r in roots if r.xref)
    if doubled := [x for x in order if counts[x] > 1]:
        notes.append(f"{len(doubled)} ID{'s' * (len(doubled) != 1)} on these lines stand{'s' * (len(doubled) == 1)} more than once in the file. This list read the first record of each.")
    if _ancestor_loops([by_xref[x] for x in order] + [r for r in by_xref.values() if r.tag == "FAM"], set()):
        notes.append("A person on these lines is their own ancestor in the parent links, so this list can be wrong. Run the check without --list-gaps, and repair the loop.")
    return {"person": {"id": start, "name": None if is_hidden(start) else shown(start)["name"], "may_be_living": may_live(start), "marked_private": _has_privacy_mark(by_xref[start])},
            "known_ancestors": len(order) - 1, "ancestors": ancestors, "living_not_named": living, "marked_not_named": marked,
            "marked_links_not_followed": len(closed), "notes": notes}


SIDES = {None: "", "father": " on the father's side", "mother": " on the mother's side", "both": " on both sides"}


def print_gaps(found: dict) -> None:
    person, ancestors = found["person"], found["ancestors"]
    unnamed = "(may be living, so not named)" if person["may_be_living"] else "(marked confidential or private, so not named)"
    print(f"Ends of the known lines of {person['id']} {person['name'] or unnamed}: {len(ancestors)}. "
          f"The tree names {found['known_ancestors']} ancestor{'s' * (found['known_ancestors'] != 1)}.")

    def fact(item: dict) -> str:
        return f"{', '.join(v for v in (item['date'], item['place']) if v)} (line {item['line']})"

    def label(item: dict) -> str:
        kind = f" ({item['link']})" if item.get("link", "birth") not in {"birth", "unclear"} else ""
        return f"{item['id']} {item['name']}{kind}" if item["id"] else "not recorded"

    def children_line(children: list[dict]) -> str:
        """Give the date and place of up to three children. Of more children, the earliest and the latest show the years and the parish."""
        dated = sorted((c for c in children if c["event"]), key=lambda c: _last_year(c["event"]["date"]) or 9999)
        told = [c["id"] for c in (dated if len(children) <= 3 else dated[:1] + dated[-1:])]
        return ("; " if told else ", ").join(label(c) + (f", {c['event']['tag']} {fact(c['event'])}" if c["id"] in told else "") for c in children)

    for at, item in enumerate(ancestors):
        if not at or item["generation"] != ancestors[at - 1]["generation"]:
            print(f"\nGeneration {item['generation']}" + (" (the person)" if not item["generation"] else ""))
        print(f"  {item['id']} {item['name']}{', ' + item['relation'] if item['generation'] else ''}{SIDES[item['side']]} (line {item['line']}): {' and '.join(item['missing'])} missing")
        if count := item["uncited_links_below_count"]:
            lines = [str(line) for line in item["uncited_links_below"]] + ([f"{count - 8} more"] if count > 8 else [])
            print(f"    above {'an' if count == 1 else count} uncited parent link{'s' * (count != 1)}: line{'s' * (count != 1)} {', '.join(lines[:-1])}{' and ' * (len(lines) > 1)}{lines[-1]}")
        for event in item["events"]:
            print(f"    {event['tag']}{' ' + event['type'] if event['type'] else ''}: {fact(event)}")
        for spouse in item["spouses"]:
            print(f"    spouse: {label(spouse)}" + "".join(f", MARR {fact(m)}" for m in spouse["marriages"]))
        if item["children"]:
            print(f"    child{'ren' * (len(item['children']) != 1)}: {children_line(item['children'])}")
        for parent in item["other_parents"]:
            print(f"    other parent: {label(parent)}")
        if count := item["living_relatives_not_named"]:
            print(f"    not named: {count} relative{'s' * (count != 1)} who may be living")
        if count := item["marked_relatives_not_named"]:
            print(f"    not named: {count} relative{'s' * (count != 1)} in records marked confidential or private")
    if any(item["uncited_links_below_count"] for item in ancestors):
        print("\nCite the uncited parent links first, in the order given. Otherwise a person searches for the parents of someone who may be no ancestor.")
    if count := found["living_not_named"]:
        print(f"\nNot named: {count} {'person' if count == 1 else 'people'} who may be living, with a missing parent.")
    if count := found["marked_not_named"]:
        print(f"\nNot named: {count} {'person' if count == 1 else 'people'} whose record is marked confidential or private, with a missing parent.")
    if count := found["marked_links_not_followed"]:
        print(f"\nNot followed: the parent links of {count} {'person' if count == 1 else 'people'}, in records marked confidential or private.")
    if not ancestors and not any(found[key] for key in ("living_not_named", "marked_not_named", "marked_links_not_followed")):
        print("\nThe tree names both parents of each person on these lines.")
    for note in found["notes"]:
        print(f"\n{note}")


def _dropped_marks(before: dict[str, Node], after: dict[str, Node]) -> dict[str, set[str]]:
    """Return the records that lost a privacy mark, each with the tags of the events that lost one. An empty tag stands for the record."""
    def marks(record: Node) -> Counter[str]:
        return Counter([""] * _has_privacy_mark(record) + [event.tag for event in record.children if _has_privacy_mark(event)])
    return {x: set(lost) for x in before.keys() & after.keys() if (held := marks(before[x])) and (lost := held - marks(after[x]))}


def _set_marks(by_xref: dict[str, Node], dropped: dict[str, set[str]]) -> None:
    """Mark records and events again. The mark comes first, because the children stand in the order of their lines."""
    for x, tags in dropped.items():
        for node in [by_xref[x]] * ("" in tags) + [event for event in by_xref[x].children if event.tag in tags]:
            node.children.insert(0, Node(node.level + 1, None, "RESN", "confidential", node.line_no))


NO_LAST_BREAK = "file is missing a trailing newline after 0 TRLR"


def analyze(path: Path, privacy_years: int, dropped: dict[str, set[str]] | None = None, register: set[tuple[str, str] | str] | None = None) -> dict:
    """Check one file. Dropped names the records and events that a baseline marks as private and this file does not. Register holds the people whom the case register may hold for living."""
    if privacy_years <= 0:
        raise ValueError("The privacy window must be positive.")
    text, encoding, raw, conc_utf8_splits = read_text(path)
    roots, problems, line_warnings = parse(text)
    counts = Counter(r.tag for r in roots)

    # Duplicate XREFs
    by_xref: dict[str, Node] = {}
    duplicate_xrefs: list[str] = []
    duplicate_ids: set[str] = set()
    for r in roots:
        if r.xref:
            if r.xref in by_xref:
                duplicate_ids.add(r.xref)
                duplicate_xrefs.append(
                    f"line {r.line_no}: duplicate XREF {r.xref} (first defined at line {by_xref[r.xref].line_no})"
                )
            else:
                by_xref[r.xref] = r
    _set_marks(by_xref, dropped or {})

    head = next((r for r in roots if r.tag == "HEAD"), None)
    version = declared_char = None
    if head:
        gedc = head.first("GEDC")
        if gedc and gedc.first("VERS"):
            version = gedc.first("VERS").value.strip()
        if head.first("CHAR"):
            declared_char = head.first("CHAR").value.strip()
    declared = [v for r in roots if r.tag == "HEAD" for gedc in r.find("GEDC") for v in gedc.find("VERS") if v.value.strip()]
    is_v7 = _is_gedcom7(version)
    is_551 = bool(version and version.startswith("5.5"))
    format_warnings: list[str] = list(line_warnings)
    for v in declared[1:]:
        if v.value.strip() != declared[0].value.strip():
            format_warnings.append(
                f"line {v.line_no}: GEDC VERS {v.value.strip()} conflicts with {declared[0].value.strip()} on line "
                f"{declared[0].line_no}. This check read the file as {version or 'an unknown version'}. Keep one version."
            )

    if mismatch := _charset_warning(roots, encoding, raw):
        format_warnings.append(mismatch)
    if head and not declared:
        format_warnings.append(
            f"line {head.line_no}: HEAD has no GEDC.VERS, so the checks for GEDCOM 5.5.1 and 7.0 did not run. "
            "Add the version that the program exported.")
    invalid_lines = _invalid_utf8_lines(raw) if encoding == "utf-8-bom (invalid bytes)" else []
    format_warnings.extend(
        f"line {number}: some bytes are not UTF-8, so this check read them as replacement characters. "
        "Restore the text from the original file." for number in invalid_lines)

    # Dangling pointers and target-type mismatches
    dangling: list[str] = []
    type_mismatches: list[str] = []
    pointed_to: Counter[str] = Counter()
    associates: set[str] = set()
    joins: list[tuple[Node, Node, bool]] = []
    for r in roots:
        if is_v7 and r.xref == "@VOID@":
            problems.append(f"line {r.line_no}: GEDCOM 7 reserves @VOID@ for null pointers")
        if r.tag in {"INDI", "FAM"} and not r.xref:
            issue = f"line {r.line_no}: {r.tag} has no XREF"
            if is_551:
                problems.append(issue)
            else:
                format_warnings.append(f"{issue}. Link comparison unavailable.")
        if r.tag in {"INDI", "FAM", "SOUR"} and not r.value.strip():
            format_warnings.extend(
                f"line {c.line_no}: {c.tag} sits directly under {_record_label(r)}, so its text belongs to no note. "
                "Set its level to one more than the line it continues." for c in r.children if c.tag in {"CONT", "CONC"})
        if r.tag in {"INDI", "FAM"}:
            format_warnings.extend(_misplaced_lines(r))
        for n in r.walk():
            if n.level == 0:
                continue
            v = n.value.strip()
            is_ptr = v[:1] == "@" and POINTER_RE.fullmatch(v)
            if n.level == 1 and (
                (r.tag == "INDI" and n.tag in {"FAMC", "FAMS"})
                or (r.tag == "FAM" and n.tag in {"HUSB", "WIFE", "CHIL"})
            ) and not is_ptr:
                problems.append(f"line {n.line_no}: {r.tag} {n.tag} needs a pointer such as @ID@")
                continue
            if is_ptr:
                if is_v7 and v == "@VOID@":
                    continue
                pointed_to[v] += 1
                if n.tag in {"ASSO", "_ASSO", "_SHAR"} and r.tag in {"INDI", "FAM"} and v != r.xref:
                    associates.add(v)
                target = by_xref.get(v)
                if target is None:
                    dangling.append(f"line {n.line_no}: {r.tag} {r.xref} {n.tag} -> {v} (undefined)")
                else:
                    if r.tag in {"INDI", "FAM"} and target.tag in {"INDI", "FAM"}:
                        joins.append((r, target, n.level == 1 and n.tag in {"FAMC", "FAMS", "HUSB", "WIFE", "CHIL"}))
                    expected = POINTER_TARGETS.get(n.tag)
                    if is_v7 and n.tag == "NOTE":
                        expected = None
                    if expected and target.tag != expected:
                        type_mismatches.append(
                            f"line {n.line_no}: {r.tag} {r.xref} {n.tag} -> {v} is {target.tag}, expected {expected}"
                        )

    # After a wrong decoding the damage is in this reading, not in the file.
    misread = bool(mismatch) and (encoding.startswith("latin-1") or _odd_page_line(roots, encoding) is not None)
    for r in roots:
        if r.tag == "INDI" and (issue := _birth_family_warning(r, by_xref)):
            format_warnings.append(issue)
        for name in r.find("NAME") if not misread else ():
            if part := _damaged_name(name, not encoding.startswith("latin-1")):
                format_warnings.append(
                    f"line {part.line_no}: a wrong character conversion seems to have damaged the letters in {part.tag}. "
                    "Repair the encoding in the source program before you edit or compare names.")
            elif r.tag == "INDI" and (issue := _mixed_name(name)):
                format_warnings.append(issue)

    for r in roots:
        for name in r.find("NAME") if r.tag == "INDI" else ():
            if (parts := _other_name_parts(name)) and not _damaged_name(name, not encoding.startswith("latin-1")):
                named = " and ".join(f"{part.tag} on line {part.line_no}" for part in parts)
                format_warnings.append(f"line {name.line_no}: {_record_label(r)} NAME shares no word with {named}. A program that reads the parts can show the "
                                       "other name. Check the source, then correct the wrong line.")

    format_warnings.extend(_sex_warnings(roots, duplicate_ids))
    format_warnings.extend(_ancestor_loops(roots, duplicate_ids))

    # INDI <-> FAM link reciprocity
    reciprocity: list[str] = []
    couples: dict[frozenset[str], Node] = {}
    # A family can hold many children, so read its links once.
    members = {(r.xref, n.tag, n.value.strip()) for r in by_xref.values() if r.tag == "FAM" for n in r.children if n.tag in {"HUSB", "WIFE", "CHIL"}}
    for r in roots:
        if r.tag == "FAM":
            couple = frozenset(r.values("HUSB") + r.values("WIFE"))
            if len(couple) == 2 and r.xref not in duplicate_ids and all(
                    x in by_xref and by_xref[x].tag == "INDI" for x in couple):
                same = couples.setdefault(couple, r)
                if same is not r:
                    format_warnings.append(
                        f"line {r.line_no}: {_record_label(r)} holds the same couple as {_record_label(same)} "
                        f"(line {same.line_no}). Review both. A remarriage can be legitimate."
                    )
                format_warnings.extend(_related_couple(r, by_xref, duplicate_ids))
            roles_by_person: dict[str, Node] = {}
            spouse_roles: dict[str, Node] = {}
            for link in r.children:
                role = link.tag
                if role not in {"HUSB", "WIFE", "CHIL"}:
                    continue
                person_xref = link.value.strip()
                target = by_xref.get(person_xref)
                if target is None or target.tag != "INDI" or (is_v7 and person_xref == "@VOID@"):
                    continue
                prior = roles_by_person.setdefault(person_xref, link)
                if prior.tag != role:
                    reciprocity.append(
                        f"{r.xref or 'FAM'}: {person_xref} has conflicting roles "
                        f"{prior.tag} (line {prior.line_no}) and {role} (line {link.line_no})"
                    )
                elif role == "CHIL" and prior is not link:
                    reciprocity.append(
                        f"{_record_label(r)}: repeated CHIL {person_xref} (lines {prior.line_no} and {link.line_no})"
                    )
                if role in {"HUSB", "WIFE"}:
                    first = spouse_roles.setdefault(role, link)
                    if first.value.strip() != person_xref:
                        reciprocity.append(
                            f"{_record_label(r)}: conflicting {role} links to {first.value.strip()} "
                            f"(line {first.line_no}) and {person_xref} (line {link.line_no})"
                        )
                back = "FAMC" if role == "CHIL" else "FAMS"
                if r.xref and r.xref not in target.values(back):
                    reciprocity.append(
                        f"{r.xref} {role} {person_xref}: {person_xref} is missing {back} {r.xref} (line {link.line_no}). "
                        f"Add 1 {back} {r.xref} to {person_xref}, or remove the link on line {link.line_no} if it is wrong."
                    )
        elif r.tag == "INDI" and r.xref:
            for back, roles in (("FAMS", ("HUSB", "WIFE")), ("FAMC", ("CHIL",))):
                seen_links: dict[tuple[str, str], Node] = {}
                for link in r.find(back):
                    if back == "FAMC" and _is_unasserted_famc(link):
                        continue
                    fam_xref = link.value.strip()
                    target = by_xref.get(fam_xref)
                    if target is not None and target.tag == "FAM":
                        # One child can have a birth link and an adoption link to one family.
                        kind = " ".join(link.values("PEDI")).casefold() or "birth"
                        prior = seen_links.setdefault((fam_xref, kind), link)
                        if prior is not link:
                            reciprocity.append(
                                f"{r.xref}: repeated {back} {fam_xref} (lines {prior.line_no} and {link.line_no})"
                            )
                        if not any((fam_xref, role, r.xref) in members for role in roles):
                            free = [role for role in roles if role == "CHIL" or not target.values(role)]
                            wrong = {"M": "WIFE", "F": "HUSB"}.get("".join(v.upper() for v in r.values("SEX")))
                            free = [role for role in free if role != wrong] or free
                            repair = f"Add 1 {' or 1 '.join(free)} {r.xref} to {fam_xref}" if free else f"{fam_xref} already has a husband and a wife. Correct its links"
                            reciprocity.append(
                                f"{r.xref} {back} {fam_xref}: {fam_xref} is missing {r.xref} as {'/'.join(roles)} (line {link.line_no}). "
                                f"{repair}, or remove the link on line {link.line_no} if it is wrong."
                            )

    # GEDCOM 5.5.1 / 7.0 structural format warnings (non-fatal)
    if roots:
        if roots[0].tag != "HEAD":
            format_warnings.append(f"line {roots[0].line_no}: first record should be HEAD")
        if roots[-1].tag != "TRLR":
            format_warnings.append(f"line {roots[-1].line_no}: last record should be TRLR")
        for req_tag in ("HEAD", "TRLR"):
            if counts[req_tag] != 1:
                format_warnings.append(f"expected exactly 1 {req_tag} record, found {counts[req_tag]}")
        for r in roots:
            if r.tag in ("HEAD", "TRLR") and (r.xref or r.value.strip()):
                format_warnings.append(f"line {r.line_no}: {r.tag} must not have an XREF or value")
            if r.tag == "TRLR" and r.children:
                format_warnings.append(f"line {r.line_no}: TRLR must not have child records")
    if text and not text.endswith(("\n", "\r")):
        format_warnings.append(NO_LAST_BREAK)
    for split_line in conc_utf8_splits:
        format_warnings.append(
            f"line {split_line}: CONC splits a multibyte UTF-8 character across lines"
        )
    raw_lines = _split_lines(text)
    julian_count = 0
    contact_details: list[str] = []
    full_paths: list[str] = []
    restricted: list[str] = []
    births_in_notes: list[str] = []
    living_in_notes: list[str] = []
    # A CONC line can split the bracket with the years.
    surnames = _tree_surnames(roots) if " CONC " in text or ", b " in text or "(b " in text or OPEN_LIFE_RE.search(text) else set()
    damaged_lines: dict[str, list[int]] = {}
    this_year = date.today().year
    no_page: list[str] = []
    hides, hides_undated = (_privacy_rule(by_xref, privacy_years, undated=undated) for undated in (False, True))
    hides_birth = _birth_rule(hides_undated)
    marked: set[int] = set()
    gaps: dict[str, Counter[str]] = {key: Counter() for key in ("uncited_assertions", "tree_only_facts", "citations_without_page")}
    # The maker of the program is no private contact.
    maker_lines = {n.line_no for r in roots if r.tag == "HEAD" for top in r.find("SOUR") for n in top.walk()}
    # A CONC line can split the "://" of a link.
    may_hold_links = "://" in text or " CONC " in text
    for r in roots:
        fact, top = "", r
        for n in r.walk():
            val = n.value
            if n.level == 1:
                fact, top = n.tag, n
            is_ptr = "@" in val and POINTER_RE.fullmatch(val.strip())
            # Most lines are a link, an event line without text or a plain date. No rule below concerns them.
            if n.tag in BARE_TAGS and (is_ptr or not val) and not (n.children and any([c.tag in {"CONC", "CONT"} for c in n.children])):
                continue
            if n.tag == "DATE" and not n.children and "@" not in val and (days := _date_bounds(val)) and days[1].year < this_year:
                continue
            if r.tag == "REPO" and n.tag.strip("_") in OFFICE_CONTACT_TAGS:
                pass
            elif _holds_contact(n) and n.line_no not in maker_lines:
                contact_details.append(f"line {n.line_no}: {_record_label(r)} {n.tag}. Review it before you share the tree.")
            elif n.tag == "ADDR" and n.level == 1 and r.tag == "SUBM" and (val.strip() or any(c.value.strip() for c in n.children)):
                contact_details.append(f"line {n.line_no}: {_record_label(r)} ADDR. This is the address of the submitter, often the living owner "
                                       "of the tree. Review it before you share the tree.")
            elif (n.tag in CONTACT_TEXT_TAGS or n.tag.startswith("_")) and r.tag != "REPO" and n.line_no not in maker_lines:
                # Most texts have one line without "@" and with few digits, so a quick look saves the full checks.
                longer = n.children and any([c.tag in {"CONC", "CONT"} for c in n.children])
                if longer or "@" in val:
                    contact_details.extend(f"line {line_no}: {_record_label(r)} {n.tag}. An email address stands in the text. Review it before "
                                           "you share the tree." for line_no in _email_lines(n, r.tag == "HEAD"))
                digits = longer or SIX_DIGITS_RE.search(val)
                if digits:
                    contact_details.extend(f"line {line_no}: {_record_label(r)} {n.tag}. A phone number seems to stand in the text. Review it before "
                                           "you share the tree." for line_no in _phone_lines(n))
                if (digits or "fiscale" in val.casefold()) and n.tag not in {"PAGE", "TITL", "PUBL", "AUTH", "PLAC", "NAME"}:
                    contact_details.extend(f"line {line_no}: {_record_label(r)} {n.tag}. An identity or DNA kit number seems to stand in the text. Review it "
                                           "before you share the tree." for line_no in _identity_lines(n))
            if ((n.tag in BIRTH_TEXT_TAGS or n.tag[:1] == "_" and not PROGRAM_TAG_RE.fullmatch(n.tag)) and not is_ptr and r.tag in {"INDI", "FAM", "NOTE", "SNOTE", "OBJE", "SOUR"}
                    and (RECENT_YEAR_RE.search(val) or n.children and any([c.tag in {"CONC", "CONT"} for c in n.children]))):
                births_in_notes.extend(f"line {line_no}: {_record_label(r)} {n.tag}. The text gives a birth within the privacy window. Review it before you share the tree."
                                       for line_no in _recent_birth_lines(n, r, this_year - privacy_years, this_year, surnames))
            if n.tag in LIVING_TEXT_TAGS and not is_ptr and ("liv" in val or n.children) and not any(int(year) < this_year - privacy_years for v in top.values("DATE") for year in YEAR_RE.findall(v)):
                living_in_notes.extend(f"line {line_no}: {_record_label(r)} {n.tag}. The text may speak of a living person. Review it before you share the tree."
                                       for line_no in _living_people_lines(n, r, this_year - privacy_years, hides(r)))
            if n.tag in {"PLAC", "TITL"} and not misread and not val.isascii() and _damaged_name(n, not encoding.startswith("latin-1")):
                damaged_lines.setdefault(n.tag, []).append(n.line_no)
            if n.tag == "FILE" and FULL_PATH_RE.match(val.strip()):
                full_paths.append(f"line {n.line_no}: {_record_label(r)} FILE. The full path can show a user name and fails on another "
                                  "computer. Write a relative path before you share the tree.")
            elif (n.children or "/" in val or "\\" in val) and (n.tag in {"NOTE", "SNOTE", "TEXT", "PAGE"} or n.tag.startswith("_")) and not is_ptr:
                full_paths.extend(f"line {line_no}: {_record_label(r)} {n.tag}. A full path in the text can show a user name. Remove it, or write a relative path "
                                  "before you share the tree." for line_no in _path_lines(n))
            if n.tag in {"RESN", "_PRIV", "_PRIVATE", "__PRIVATE"} and n.level:
                marked.update((id(r), id(_top_node(r, n.line_no))))
                if n.tag == "RESN":
                    marks = [mark for part in val.split(",") if (mark := part.strip().casefold()) in {"confidential", "privacy"}]
                    if marks:
                        place = "" if n.level == 1 else f" {fact}"
                        restricted.append(f"line {n.line_no}: {_record_label(r)}{place} is marked {' and '.join(marks)}. "
                                          "Ask the owner of the tree before you share it.")
                elif val.strip().upper() not in NOT_MARKED:
                    place = "" if n.level == 1 or fact == "_FLGS" else f" {fact}"
                    restricted.append(f"line {n.line_no}: {_record_label(r)}{place} is marked private. Ask the owner of the tree before you share it.")
            if n.tag == "SOUR" and is_ptr and r.tag in {"INDI", "FAM"} and not any(flatten_conc(p).strip() for p in n.find("PAGE")):
                target = by_xref.get(val.strip())
                if target is not None and target.tag == "SOUR" and not _names_entry(n):
                    no_page.append(f"line {n.line_no}: {_record_label(r)} {'whole record' if n.level == 1 else fact} cites {val.strip()} "
                                   "without a page or entry.")
                    gaps["citations_without_page"]["whole record" if n.level == 1 else fact] += 1
            warned = len(format_warnings)
            if n.tag == "DATE" and not is_v7 and "@#DJULIAN@" in val.upper():
                julian_count += 1
            if n.tag == "DATE" and all(c.tag in {"TIME", "PHRASE"} for c in n.children) and not _doubts_date(n):
                match = GREGORIAN_DATE_RE.fullmatch(val.strip().upper())
                if match and match[1] and match[2] in MONTHS:
                    try:
                        date(int(match[3]), MONTHS.index(match[2]) + 1, int(match[1]))
                    except ValueError:
                        format_warnings.append(f"line {n.line_no}: invalid Gregorian DATE")
                elif not match and (day := _impossible_day(val)):
                    texts = [f"line {n.line_no}: invalid DATE. The month has no day {named}. Check it against the source." for named in ("of that number", day)]
                    format_warnings.append(_masked(*texts) if hides(r, _top_node(r, n.line_no)) else texts[1])
                named = NAMED_MONTH_RE.fullmatch(val.strip().upper())
                if named and named[1] not in MONTHS:
                    format_warnings.append(
                        f"line {n.line_no}: unknown month code in DATE. Use JAN to DEC, or name the calendar."
                    )
            if n.tag == "DATE":
                plain = re.sub(r"\([^)]*\)?", "", val.upper()) if "(" in val else val.upper()
                if NUMERIC_DATE_RE.search(plain) and not OTHER_CALENDAR_RE.search(plain):
                    format_warnings.append(
                        f"line {n.line_no}: numeric DATE skips the date checks. "
                        "Confirm the day and month in the source, then write it like 15 MAR 1879."
                    )
                plain = " ".join(plain.split())
                # Brackets hold a remark, so the checks skip such a date.
                plain = _coded_date(plain) if "(" not in val else plain
                if spelled := SPELLED_DATE_RE.match(plain):
                    code = spelled.lastgroup
                    form = "BET 1850 AND 1855" if code == "BET" else f"{code} 1850"
                    format_warnings.append(
                        f"line {n.line_no}: the qualifier in DATE is not standard, so the date checks skip it. "
                        f"Write {code}, as in {form}.")
                if MONTH_ORDER_RE.search(plain):
                    format_warnings.append(
                        f"line {n.line_no}: DATE is not in day, month, year form, so the date checks skip it. "
                        "Write it like 12 MAR 1881.")
                if _is_future(val):
                    format_warnings.append(f"line {n.line_no}: DATE is later than today. Check it against the source.")
                if _reversed_range(plain):
                    format_warnings.append(
                        f"line {n.line_no}: the DATE range ends before it starts. Check both dates against the source.")
                if len(format_warnings) == warned and not n.values("PHRASE") and (issue := _unread_date(val, is_v7)):
                    full = issue
                    # These two texts repeat the date in another form.
                    if issue.startswith(("DATE has", "the date checks cannot read this DATE. Check")) and hides(r, _top_node(r, n.line_no)):
                        issue = "the date checks cannot read this DATE. Check it against the source, then write it like 12 MAR 1881, ABT 1881 or BET 1850 AND 1860."
                    format_warnings.append(_masked(f"line {n.line_no}: {issue}", f"line {n.line_no}: {full}"))
                if issue := _slash_years(plain):
                    full = issue
                    if hides_undated(r, _top_node(r, n.line_no)):
                        issue = ("the slash in DATE stands for one year in two calendars, as in 1699/00, but the second year here is not the next one. "
                                 "For a span, write BET or FROM, as in BET 1850 AND 1860 or FROM 1850 TO 1860.")
                    format_warnings.append(_masked(f"line {n.line_no}: {issue}", f"line {n.line_no}: {full}"))
            if may_hold_links and (n.children or "://" in val):
                format_warnings.extend(
                    f"line {line_no}: a link in {n.tag} holds a login or key. Replace it with a permanent link."
                    for line_no in _login_link_lines(n)
                )
            if is_v7:
                if n.tag == "CONC":
                    format_warnings.append(f"line {n.line_no}: CONC is removed in GEDCOM 7. To keep the text, join its text to the line above, then remove the line.")
                if n.tag == "NOTE" and (n.level == 0 or is_ptr):
                    format_warnings.append(f"line {n.line_no}: GEDCOM 7 uses SNOTE for shared notes, not NOTE")
                old_calendar = OLD_CALENDAR_RE.search(val) if n.tag == "DATE" else None
                if old_calendar:
                    known = all(name.upper() in CALENDAR_WORDS for name in OLD_CALENDAR_RE.findall(val))
                    form = OLD_CALENDAR_RE.sub(lambda m: CALENDAR_WORDS.get(m[1].upper(), m[1]), val.strip())
                    advice = "Move the date text to PHRASE" if not known else (
                        f"Write {form}" if PLAIN_DATE_RE.fullmatch(form.upper()) else f"Write {CALENDAR_WORDS[old_calendar[1].upper()]} before the date")
                    format_warnings.append(f"line {n.line_no}: GEDCOM 7 has no {old_calendar[0]} calendar escape. {advice}.")
                elif val.startswith("@") and not is_ptr and not val.startswith("@@"):
                    format_warnings.append(f"line {n.line_no}: GEDCOM 7 requires doubling a leading '@' ('@@')")
            elif is_551:
                if n.tag == "SNOTE":
                    format_warnings.append(f"line {n.line_no}: SNOTE is a GEDCOM 7 tag, not valid in 5.5.1")
                if "@" in val and not is_ptr and "@" in re.sub(r"@@|@#[^@]*@", "", val):
                    format_warnings.append(f"line {n.line_no}: single '@' in text should be escaped as '@@' in 5.5.1")
                if n.tag == "CONC" and n.line_no >= 2:
                    prev_text = raw_lines[n.line_no - 2] if n.line_no - 2 < len(raw_lines) else ""
                    if val.startswith(" ") or prev_text.endswith(" "):
                        format_warnings.append(
                            f"line {n.line_no}: CONC breaks on whitespace (some importers strip boundary spaces)"
                        )
    for tag, lines in damaged_lines.items():
        format_warnings.append(f"line {lines[0]}: {len(lines)} line(s) hold {tag} text whose letters a wrong character conversion seems to have damaged. "
                               "Repair the encoding in the source program before you edit or compare them.")
    if is_551:
        for idx, raw_line in enumerate(raw_lines, 1):
            if len(raw_line) > 255:
                format_warnings.append(f"line {idx}: {len(raw_line)} chars exceeds GEDCOM 5.5.1 255-char limit. Split it inside a word, not at a space, and write the rest "
                                       "on a CONC line below: one level deeper, or on the same level after CONC or CONT.")
    if julian_count:
        format_warnings.append(
            f"{julian_count} event(s) use @#DJULIAN@ dates; valid in GEDCOM 5.5.1, but verify destination importer support (some web importers drop them silently)"
        )

    chronology_warnings = []
    parent_ages: list[str] = []
    age_review: list[str] = []
    conflicting_dates: list[str] = []
    repeated_events: list[str] = []
    births: dict[str, list[tuple[date, int, str, list[Node]]]] = defaultdict(list)
    baptisms: dict[str, list[tuple[date, int, str, list[Node], str]]] = defaultdict(list)
    for r in roots:
        if r.tag == "INDI" and r.xref not in duplicate_ids:
            conflicting_dates.extend(_conflicting_dates(r))
        if r.tag in {"INDI", "FAM"} and r.xref not in duplicate_ids:
            repeated_events.extend(_repeated_events(r))
            chronology_warnings.extend(_chronology_warnings(r, age_review, hides_birth))
        if r.tag == "FAM" and r.xref not in duplicate_ids:
            chronology_warnings.extend(_family_chronology_warnings(r, by_xref, duplicate_ids, parent_ages, age_review, births, baptisms, hides_birth))
    chronology_warnings.extend(_close_siblings(births, by_xref, hides_birth))
    parent_ages.extend(_close_siblings(baptisms, by_xref, hides_birth, 30))

    # Unlinked individuals/families
    def has_link(record: Node, roles: tuple[str, ...]) -> bool:
        return any(c.tag in roles and not (is_v7 and c.value.strip() == "@VOID@") for c in record.children)

    # Possibly living
    today = date.today()
    cutoff = (today.year - privacy_years, today.month, today.day)
    notices = [(r, notice) for r in roots if r.tag == "INDI" and (notice := _privacy_notice(r, cutoff))]
    living = [(r.xref, *notice) for r, notice in notices]
    unassessed = [r for r in roots if r.tag == "INDI" and _privacy_unassessed(r)]
    # A person in a census of 1841 was born before the privacy window, unless the person or the family has a later event.
    tied = _with_recent_family(by_xref, cutoff[0]) if unassessed else set()
    historic = {id(r): event for r in unassessed if not _says_alive(r) and not _is_recent(r, cutoff[0]) and r.xref not in tied and (event := _old_event(r, cutoff[0]))}
    unassessed = [r for r in unassessed if id(r) not in historic]
    living_ids, unassessed_ids = {xref for xref, *_ in living if xref}, {r.xref for r in unassessed if r.xref}
    couple_events = {id(r): item for r in roots if r.tag == "FAM" and (item := _living_couple_events(r, living_ids, unassessed_ids, cutoff[0], by_xref))}
    may_live = {id(r) for r, _ in notices} | {id(r) for r in unassessed if _has_recent_event(r, cutoff[0])} | {id(r) for r in roots if r.tag == "INDI" and _says_alive(r)}
    hides = _privacy_rule(by_xref, privacy_years, marked, may_live)
    # No list says that these people are dead, and the family tells that they may be living, so no name stands beside their IDs.
    maybe = {r.xref for r in unassessed if r.xref in tied} | {x for r in roots if id(r) in couple_events for tag in ("HUSB", "WIFE") for x in r.values(tag) if x in unassessed_ids}
    # A father who was born in 1950 and died in 2010 can have children who live. So can a parent who was born a little before the window, or has only a recent death.
    born_late, parents_late = set(), set()
    for r in roots if unassessed_ids else ():
        if r.tag == "INDI" and r.xref:
            birth_years, death_years = ([int(year) for event in r.children if event.tag in tags for v in event.values("DATE") for year in YEAR_RE.findall(v)]
                                        for tags in (("BIRT", "CHR", "BAPM"), ("DEAT", "BURI", "CREM")))
            if birth_years and max(birth_years) >= cutoff[0]:
                born_late.add(r.xref)
            # Few people have a child after the age of 50, and none over a year after the death.
            elif (birth_years or death_years) and min(max(birth_years, default=9999) + 50, max(death_years, default=9999) + 1) >= cutoff[0]:
                parents_late.add(r.xref)
    maybe |= _with_undated_kin(by_xref, living_ids | maybe | born_late | {r.xref for r in roots if r.xref and id(r) in may_live}, unassessed_ids, parents_late) & unassessed_ids

    def hides_name(record: Node) -> bool:
        return hides(record) or record.xref in maybe

    unlinked = [r for r in roots if r.tag == "INDI" and not has_link(r, ("FAMS", "FAMC"))]
    unlinked_indi = [f"{_record_label(r)} {_shown_name(r, hides_name(r))}" for r in unlinked if r.xref not in associates]
    unlinked_fam = [_record_label(r) for r in roots
                    if r.tag == "FAM" and not has_link(r, ("HUSB", "WIFE", "CHIL"))]

    group_count, separate_groups = _family_groups(joins, hides_name)

    # Uncited assertions
    uncited = []
    uncited_lines = []
    uncited_tags = {}
    uncited_keys = []  # The same items without the name, so a renamed person keeps the old ones.
    tree_only = []
    tree_citation_lines = {}  # The citations of these facts, each with the tag of its fact.
    tree_sources = {r.xref for r in roots if r.tag == "SOUR" and r.xref and _is_tree_source(r)}
    birth_names: set[int] = set()  # The lines of the first names that a cited birth or baptism covers.

    # Most citations point to a few source records, so read each record once.
    named_sources = {r.xref for r in roots if r.tag == "SOUR" and r.xref and _has_source(Node(2, None, "SOUR", r.xref, 0), by_xref, is_v7, duplicate_ids)}

    def is_bare_tree(text: str) -> bool:
        text = " ".join(text.split())
        return bool(BARE_TREE_RE.fullmatch(text) or TREE_SOURCE_RE.match(text) and ";" not in text)

    records = {r.xref for r in roots if r.xref in named_sources and r.xref not in tree_sources and not any(is_bare_tree(_source_text(r, tag)) for tag in ("TITL", "ABBR"))}

    def is_usable(source: Node) -> bool:
        return source.value in named_sources or _has_source(source, by_xref, is_v7, duplicate_ids)

    def names_child(person: Node, name: Node) -> bool:
        """Tell whether the birth, christening or baptism cites a record, which names the child too. Another family tree is no record, and a married name has another source."""
        if name.children and any(v.casefold() != "birth" for v in name.values("TYPE")):
            return False
        for event in person.children:
            if event.tag in {"BIRT", "CHR", "BAPM"} and event.value.strip().upper() != "N":
                for source in event.children:
                    if source.tag == "SOUR" and (source.value in records or source.value not in named_sources and is_usable(source) and not of_tree(source) and not is_bare_tree(source.value)):
                        return True
        return False

    def of_tree(source: Node) -> bool:
        value = source.value.strip()
        return value in tree_sources or value not in named_sources and bool(TREE_SOURCE_RE.match(value)) and ";" not in flatten_conc(source)

    for r in roots:
        if r.tag not in {"INDI", "FAM"}:
            continue
        private = hides_name(r)
        couple = None
        first_name = r.first("NAME") if r.tag == "INDI" else None
        for n in r.children:
            if n.tag not in CITEABLE_TAGS or n.tag == "RESI" and _only_contact(n):
                continue
            sources = n.find("SOUR")
            if n is first_name and not any(is_usable(source) for source in sources) and names_child(r, n):
                birth_names.add(n.line_no)
                continue
            if not sources and _states_nothing(n):
                continue
            listed = len(uncited)
            if not sources and n.tag in MORE_CITEABLE_TAGS:
                # These values can be an ID number or a faith, so give the line only.
                uncited.append(f"line {n.line_no}: {_record_label(r)} {n.tag} without a SOUR")
                uncited_keys.append(uncited[-1])
            elif not sources:
                label = _record_label(r)
                if r.tag == "INDI":
                    label += f" {name_of(r)}"
                else:
                    # One family can hold many events, so read the partners once.
                    couple = _couple_name(r, by_xref, hides_name) if couple is None else couple
                    label += f" {couple}" if couple else ""
                shown = n.first("DATE") or n
                detail, text = shown.value, " ".join(flatten_conc(shown).split())
                # A long line can split a login, so clean the joined text.
                if "://" in text and (cleaned := _clean_url(text)) != text:
                    detail = cleaned
                kind = f" ({kind})" if n.tag == "EVEN" and (kind := _plain_kind(n)) else ""
                uncited.append(f"{_record_label(r)}: {n.tag} hidden for privacy" if private or id(n) in marked and hides(r, n) else f"{label}: {n.tag}{kind} {detail}".rstrip())
                # Another spelling of the same date is no new fact.
                same = _plain_date(detail) if shown.tag == "DATE" else detail
                if shown.tag == "NAME":
                    same = " ".join(unicodedata.normalize("NFC", detail).casefold().replace("/", " / ").split())
                uncited_keys.append(f"{r.xref or (label if r.tag == 'INDI' else _record_label(r))}: {n.tag}{kind.casefold()} {same}".rstrip())
            elif not any(is_usable(source) for source in sources):
                uncited.append(f"line {n.line_no}: {_record_label(r)} {n.tag} without a usable SOUR")
                uncited_keys.append(uncited[-1])
            else:
                trees = [source.value.strip() for source in sources if of_tree(source)]
                if trees and not any(source.value.strip() not in trees and is_usable(source)
                                     for source in sources):
                    named = ", ".join(dict.fromkeys(v if v in tree_sources else "in plain text" for v in trees))
                    tree_only.append(f"line {n.line_no}: {_record_label(r)} {n.tag} cites only another family tree ({named}).")
                    gaps["tree_only_facts"][n.tag] += 1
                    tree_citation_lines.update((source.line_no, n.tag) for source in sources if source.value.strip() in trees)
            if len(uncited) > listed:
                uncited_lines.append(n.line_no)
                uncited_tags[n.line_no] = n.tag
                gaps["uncited_assertions"][n.tag] += 1

    web_pages = [(_record_label(r), n) for r in roots if r.xref in living_ids or r.xref in unassessed_ids for n in _web_pages(r)]
    if web_pages:
        known = {int(item[5:item.index(":")]) for item in contact_details}
        contact_details += [f"line {n.line_no}: {owner} {n.tag}. This can be the personal web page of a person who may be living. Review it before you "
                            "share the tree." for owner, n in web_pages if n.line_no not in known]
        contact_details.sort(key=lambda item: int(item[5:item.index(":")]))
    # A birth year of five digits can be a typing mistake for a recent one, so the name stays out.
    undated = [_named_review(r, r.line_no, "no usable birth date and no confirmed death", id(r) in marked and _is_marked(r) or any(
        re.search(r"\d{5}", v) for tag in ("BIRT", "CHR", "BAPM") for event in r.find(tag) for v in event.values("DATE"))) for r in unassessed]
    first_day = date(max(cutoff[0], 1), today.month, min(today.day, monthrange(max(cutoff[0], 1), today.month)[1]))

    return {
        "file": str(path),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "encoding_detected": encoding,
        "head_char": declared_char,
        "gedcom_version": version,
        "records": dict(sorted(counts.items())),
        "parse_problems": problems,
        "duplicate_xrefs": duplicate_xrefs,
        "dangling_references": dangling,
        "pointer_type_mismatches": type_mismatches,
        "reciprocity_issues": reciprocity,
        "format_warnings": format_warnings,
        "chronology_warnings": chronology_warnings,
        "parent_age_review": parent_ages,
        "age_review": age_review,
        "conflicting_dates": conflicting_dates,
        "_dates_of": lambda items: _dates_in_warnings(items, roots, raw_lines, by_xref, privacy_years),
        "repeated_events": repeated_events,
        "unlinked_individuals": unlinked_indi,
        "empty_families": unlinked_fam,
        "family_group_count": group_count,
        "separate_family_groups": separate_groups,
        "uncited_assertions": uncited,
        "uncited_assertion_lines": uncited_lines,
        "citation_gaps_by_type": {key: dict(sorted(kinds.items(), key=lambda kind: (-kind[1], kind[0]))) for key, kinds in gaps.items()},
        "possibly_living": [notice for _, notice, _ in living],
        "possibly_living_people": [named for *_, named in living],
        "privacy_not_assessed": [
            f"line {r.line_no}: {_record_label(r)} has no usable birth date and no confirmed death. Review privacy."
            for r in unassessed
        ],
        "privacy_not_assessed_people": undated,
        "historic_by_own_event": [f"line {r.line_no}: {_record_label(r)} {_shown_name(r, hides(r))} has no usable birth date and no confirmed death, but {historic[id(r)].tag} on line "
                                  f"{historic[id(r)].line_no} is older than the privacy window." for r in roots if id(r) in historic],
        "privacy_years": privacy_years,
        "privacy_cutoff": first_day.isoformat(),
        "privacy_note": f"This window is shorter than the {SHARING_YEARS} years of the rule for sharing a tree." if privacy_years < SHARING_YEARS else None,
        "living_couple_events": list(couple_events.values()),
        "contact_details": contact_details,
        "full_file_paths": full_paths,
        "restricted_records": restricted,
        "births_in_notes": births_in_notes,
        "living_people_in_notes": living_in_notes,
        # A person with a confirmed death needs no hiding, and "Private" is also a rank.
        "hidden_records_with_details": [item for r in roots if r.tag == "INDI" and (not r.xref or r.xref in living_ids or r.xref in unassessed_ids)
                                        and (item := _hidden_details(r))],
        "associates_only": [f"{_record_label(r)} {_shown_name(r, hides_name(r))}" for r in unlinked if r.xref in associates],
        "tree_only_facts": tree_only,
        "citations_without_page": no_page,
        "uncited_child_links": _uncited_child_links(roots, by_xref, is_v7, duplicate_ids),
        "children_to_find": _children_to_find(roots) + _children_of_people(roots, by_xref, duplicate_ids),
        "more_children_than_recorded": _children_over_count(roots, by_xref),
        "possible_duplicates": _possible_duplicates(roots, duplicate_ids),
        "possible_duplicate_sources": _same_sources(roots, duplicate_ids),
        # A title can hold the old name of a person whom the tree hides now.
        "uncited_sources": [f"line {r.line_no}: {_record_label(r)}" for r in roots if r.tag == "SOUR" and r.xref not in pointed_to],
        "_reviews": {**{r.xref: item for r, item in zip(unassessed, undated) if r.xref},
                     **{xref: named for xref, _, named in living if xref}},
        "_living": living_ids,
        "_open": living_ids | maybe | {r.xref for r in roots if r.xref and id(r) in may_live},
        "_unassessed": unassessed_ids,
        "_historic": {r.xref for r in roots if id(r) in historic},
        "_roots": roots,
        "_hides": hides,
        "_with_marks": lambda dropped: analyze(path, privacy_years, dropped, register),
        "_register_open": {r.xref for r in roots if r.tag == "INDI" and r.xref and ("*" in register or any(key in register for v in r.values("REFN") for key in (v.strip(), _id_form(v.strip()))))} if register else set(),
        "_hides_name": hides_name,
        "_name": _name_beside(by_xref, hides_name, _private_tags),
        "_names_in": _names_in(by_xref, hides_name),
        "_uncited_keys": uncited_keys,
        "_uncited_tags": uncited_tags,
        "_birth_names": birth_names,
        "_tree_citation_lines": tree_citation_lines,
        "_maybe_living": maybe,
        "_invalid_lines": invalid_lines,
        "_unread_charset": None if raw.isascii() else _unread_charset(roots, encoding),
    }


_DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d"
# The words of REJECTED_RE and MERGED_RE in evidence_audit.py, which loads too slowly for each check of a tree. A test compares the two.
# A "different person" can stay in the tree, as a cousin does, and "merged from P-0002" names the person who stays.
LEFT_TREE_RE = re.compile(
    rf"(?:(?:rejected|excluded)(?:\s{{1,3}}namesake\b)?|wykluczon[yae]|odrzucon[yae]|исключ[её]н[ао]?|отклон[её]н[ао]?|виключен(?:ий|[ао])|відхилен(?:ий|[ао])"
    rf"|ausgeschlossen|abgelehnt|exclu(?:i|í|i\u0301)d[oa]|(?:rejeitad|descartad|rechazad)[oa]|exclue?|(?:rejet|[eé]cart)(?:é|e\u0301)e?)\s*(?:$|[:;,.({_DASHES}]|-\s)"
    r"|merged\s*(?:$|[:;,.(→]|->|(?:in)?to\b)(?!.{0,80}\b(?:from|with)\b)|merge\s{1,3}(?:in)?to\b(?!.{0,80}(?:\?|\b(?:from|with)\b))"
    r"|(?:merged with|duplicate of|same (?:person )?as)\s{1,3}(?P<twin>[^\W\d_]{1,10}[_-]?\d{1,9})(?![\w-]|\s{0,3}\?)", re.I | re.S)
JULIAN_CALENDAR_RE = re.compile(
    r"julia|juliá|julien|giulian|юлиан|юліан|юл\.|old style|\bo\. ?s\b|star\w{1,3} styl|\bst\. ?st\b|\bст\. ?ст\b|стар\w{0,3} стил|alte[nmr] stil"
    r"|iulian|stil(?:ul)? vechi|ιουλιαν|παλαιό\w? ημερολ|παλιό ημερολ|јулијан|julijan|julijaus|jūlija kalend|juliaani|juuliuse|stari stil|starý štýl"
    r"|gam(?:la|mal|mel) stil|vana (?:kalend|stiil)|vec(?:ais|ā) stil|sen(?:asis|ojo|uoju|as) stili|vanhan? (?:luku|kalent)", re.I)
# "Father of Anna Mill" describes a person whose name is unknown.
KIN_LABEL_RE = re.compile(
    r"\A\W*(?:(?:the|first|second|an?) )?(?:unknown|unnamed|father|mother|parent|wife|husband|spouse|son|daughter|child|infant|brother|sister|widow|person|living|private"
    r"|nieznan\w*|ojciec|matka|żona|mąż|syn|córka|dziecko|unbekannt\w*|vater|mutter|ehefrau|ehemann|sohn|tochter|kind"
    r"|неизвестн\w*|отец|мать|жена|муж|сын|дочь|ребенок|невідом\w*|батько|мати|дружина|чоловік|син|донька|дитина)\b", re.I)


def _other_register_names(person_of: dict[str, str], people: dict[str, dict[str, str]], by_xref: dict[str, Node], hides: Callable[..., bool], names: Callable[[str], bool]) -> list[str]:
    """Report each REFN that joins two people whose names share no word. Names in two scripts are not compared."""
    def grouped(names: list[str]) -> dict[str, list[tuple[str, tuple[str, ...]]]]:
        found = defaultdict(list)
        for name in names:
            words = tuple(w for w in _name_words(name) if w not in {"living", "private"})
            # An ID such as P-2 is no name.
            if any(len(w.strip(".")) > 1 for w in words) and not KIN_LABEL_RE.match(name) and len(scripts := _scripts(words)) == 1:
                found[scripts.pop()].append((name, words))
        return found

    def show(name: str) -> str:
        name = " ".join(name.replace("/", " ").split())
        return name if len(name) <= 80 and not _holds_private_text(name) else "a long or private text"

    warnings = []
    for xref, pid in person_of.items():
        row = people[pid]
        tree = grouped([flatten_conc(n) for name in by_xref[xref].find("NAME") for n in [name, *(p for p in name.children if p.tag in {"ROMN", "FONE", "TRAN"})]])
        register = grouped([part for key in ("preferred_label", "names_as_written", "normalized_name_variants") for part in re.split(r"[;|]", row.get(key) or "")])
        both = [script for script in tree if script in register]
        if both and not any(_share_name(a, b) for script in both for _, a in tree[script] for _, b in register[script]):
            named = ("the name in the tree (hidden for privacy) shares no word with the name in person-register.csv" if hides(by_xref[xref])
                     else f"the tree names {show(tree[both[0]][0][0])}, but person-register.csv names {'a hidden person' if names(register[both[0]][0][0]) else show(register[both[0]][0][0])}")
            warnings.append(f"{xref} ({pid}): {named}. "
                            "Check that the REFN gives the right person.")
    return warnings


# The tags that hold an event of the register. A tree can record a baptism under either of two.
REGISTER_EVENTS = {"birth": ("BIRT",), "death": ("DEAT",), "baptism": ("BAPM", "CHR"), "christening": ("BAPM", "CHR"), "burial": ("BURI",), "emigration": ("EMIG",),
                   "marriage": ("MARR",)}


def _shown_id(value: str, other: str) -> str:
    """Return an ID from a case file, or the other text if the ID can hold private data."""
    return value if re.fullmatch(r"[\w.:-]{1,40}", value) and not re.search(r"\d{7}", value) and len(re.findall(r"\d", value)) <= 8 else other


def _other_register_dates(events: list[dict[str, str]], person_of: dict[str, str], by_xref: dict[str, Node], people: dict[str, dict[str, str]],
                          families: dict[str, Node], hides: Callable[..., bool]) -> list[str]:
    """Report each established event in the register that no day of the tree date fits, and each established birth or death without a date in the tree."""
    holders = {pid: by_xref[xref] for xref, pid in person_of.items()}
    dated = defaultdict(list)
    unread = []
    for row in events:
        row["event_id"] = _shown_id(row["event_id"], f"line {row['#line']}")
        ids = [part.strip() for part in re.split(r"[,;]", row["person_ids"]) if part.strip()]
        tags = REGISTER_EVENTS.get(row["event_type"].casefold())
        when = re.fullmatch(r"([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2}))?)?", row["date_sorted"])
        if (not tags or not 1 <= len(ids) <= 1 + (tags == ("MARR",)) or any(x not in holders for x in ids) or row["status"].casefold() not in ESTABLISHED_REL_STATUSES
                or DATE_DOUBT_RE.search(TIME_OF_DAY_RE.sub(" ", row.get("date_as_written") or ""))):
            continue
        if not when:
            unread += [row["event_id"]] if not _is_missing(row["date_sorted"]) else []
            continue
        record = holders[ids[0]]
        if tags == ("MARR",):
            # With several families, the row can mean a marriage that the tree lacks.
            shared = set.intersection(*(set(holders[x].values("FAMS")) for x in ids))
            if len(shared) != 1 or (record := families.get(shared.pop())) is None:
                continue
        try:
            month = int(when[2] or 1)
            start = date(int(when[1]), month, int(when[3] or 1))
            last = 12 if not when[2] else month
            end = start if when[3] else date(start.year, last, monthrange(start.year, last)[1])
        except ValueError:
            unread.append(row["event_id"])
            continue
        dated[id(record), tags].append((start, end, row, record, ids))
    warnings = []
    if unread:
        named = ", ".join(unread[:3]) + (f" and {len(unread) - 3} more" if len(unread) > 3 else "")
        warnings.append(f"{named}: date_sorted in event-register.csv is not in the form YYYY-MM-DD, YYYY-MM or YYYY, so the tree check skipped "
                        f"{'this event' if len(unread) == 1 else 'these events'}. A spreadsheet can rewrite dates. Write the date again from the source.")
    for (_, tags), rows in dated.items():
        record = rows[0][3]
        vital = tags in {("BIRT",), ("DEAT",)}
        whole = [event for tag in tags for event in record.find(tag)]
        secret = hides(record, *whole)
        trees = [(tag, bounds) for tag in tags if (bounds := _event_bounds(record, tag))]
        # A marriage counts only if the row names both people, and the tree does not deny it.
        couple = tags == ("MARR",) and len(rows[0][4]) == 2 and not any(event.value.strip().upper() == "N" for event in whole)
        if (vital or couple) and not trees and not any(not _is_missing(flatten_conc(n)) for event in whole for when in event.find("DATE") for n in (when, *when.find("PHRASE"))):
            row, ids = rows[0][2], rows[0][4]
            # The date of a person who may be living stays out.
            given = f"as {row['date_sorted']} ({row['status']})" if not secret and all(people[pid].get("living_status", "").casefold() == "deceased" for pid in ids) else f"({row['status']})"
            kind = row["event_type"].casefold()
            warnings.append(f"{', '.join(other[2]['event_id'] for other in rows)}: event-register.csv gives the {kind} of {' and '.join(_shown_id(pid, 'a person') for pid in ids)} {given}, but {_record_label(record)} has no "
                            f"{kind} date in the tree. Add it with its source, or correct the register.")
        # An event without a clear date can be the one in the register.
        if not trees or not vital and sum(bool(event.values("DATE")) for event in whole) != len(trees):
            continue
        misfits = []
        for start, end, row, _, ids in rows:
            # A row or a tree can hold the Julian day of an event.
            slack = timedelta(days=13 if JULIAN_CALENDAR_RE.search(row.get("calendar") or "") else 0)
            if any(start - tree[1] <= slack and tree[0] - end <= slack for _, tree in trees):
                continue
            tag, tree = trees[0]
            hint = (" They can also be one day in the Julian and the Gregorian calendar."
                    if start == end and tree[0] == tree[1] and 10 <= abs((start - tree[0]).days) <= 13 else "")
            named, given, shown = " and ".join(_shown_id(pid, "a person") for pid in ids), f" as {row['date_sorted']}", ""
            if secret:
                given = ""
            elif not vital and all(people[x].get("living_status", "").casefold() == "deceased" for x in ids):
                shown = f" ({' '.join(record.first(tag).values('DATE')[0].split())})"
            elif not vital:
                given = ""
            misfits.append(f"{row['event_id']}: event-register.csv gives the {row['event_type'].casefold()} of {named}{given} ({row['status']}), but "
                           f"{_record_label(record)} {tag} on line {tree[2]} has another date{shown}.{hint} Compare the sources, then correct the tree or the register.")
        # A couple can have a civil and a church marriage, and the tree can hold one of them.
        if vital or len(misfits) == len(rows):
            warnings += misfits
    return warnings


# Cyrillic letters that look like Latin ones in an ID.
_LIKE_LATIN = str.maketrans("аверкмностухі", "abepkmhoctyxi")


def _id_form(value: str) -> tuple[str, str] | None:
    """Return the letters and the number of an ID such as P-0003, so p-0003, P0003 and P-3 are one."""
    match = re.fullmatch(r"([^\W\d_]{1,10})[-_. ]?0*([0-9]{1,9})", value.casefold().translate(_LIKE_LATIN))
    return (match[1], match[2]) if match else None


# In "the husband's first marriage" the husband is not the parent that the tie concerns.
NAMED_PARENT_RE = re.compile(r"\b(?:(?P<HUSB>husband|(?:step|foster|adoptive )?-?father)|(?P<WIFE>wife|(?:step|foster|adoptive )?-?mother))\b(?!['’]s)", re.I)
BIRTH_WORD_RE = re.compile(r"\b(?:biological|natural|genetic|blood|birth[- ](?:child|son|daughter|father|mother|parent))", re.I)
CLAUSE_END_RE = re.compile(r"[;,.\n]|\bbut\b|\band\b(?=[^;,.\n]{0,40}?\b(?:step|adopt|foster|biological|natural|genetic|blood|birth|child|son|daughter))", re.I)
AND_RE = re.compile(r"\s*(?:and|or|&|/|\+)\s*(?:(?:by|of)\s+)?(?:the\s+)?", re.I)


def _other_parents(text: str) -> set[str]:
    """Return HUSB, WIFE or both for the parents that a note gives a step, adoptive or foster tie. A note that names no parent gives none."""
    found = set()
    for clause in CLAUSE_END_RE.split(text):
        tie = next((m for m in OTHER_TIE_RE.finditer(clause) if m[0][:4].casefold() == "not " or not NOT_BEFORE_RE.search(clause[max(m.start() - 24, 0):m.start()])), None)
        named = list(NAMED_PARENT_RE.finditer(clause)) if tie else []
        # A clause that also speaks of a birth tie does not tell which parent has which tie.
        if not named or BIRTH_WORD_RE.search(OTHER_TIE_RE.sub(" ", clause)):
            continue
        near = min(range(len(named)), key=lambda i: max(tie.start() - named[i].end(), named[i].start() - tie.end(), 0))
        found.add(named[near].lastgroup)
        found.update(two.lastgroup for one, two in ((near, near - 1), (near, near + 1)) for two in named[max(two, 0):two + 1]
                     if AND_RE.fullmatch(clause, min(named[one].end(), two.end()), max(named[one].start(), two.start())))
    return found


CLOSED_ESTIMATE_WORDS = set("c ca circa about abt est estimated approx around born b s before bef by between bet and ok około ur przed między i a около ок род до между и близько біля нар між та um etwa geb vor zwischen und".split()) | {
    month.casefold() for month in MONTHS} | set("january february march april june july august september october november december sept".split())


def _registered_people(case_dir: Path) -> set[tuple[str, str] | str]:
    """Return the register IDs of the people whom the register may hold for living.

    Without a register that the check can read, the key "*" stands for everyone. check_case_registers names the fault.
    """
    found: set[tuple[str, str] | str] = set()
    try:
        with (case_dir / "person-register.csv").open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = [{(key or "").strip(): value.strip() for key, value in row.items() if isinstance(value, str)} for row in reader]
            known = "person_id" in {(field or "").strip() for field in reader.fieldnames or []}
    except (OSError, UnicodeError, csv.Error):
        known = False
    if not known:
        return {"*"}
    for row in rows:
        status, born = unicodedata.normalize("NFC", row.get("living_status", "")).casefold(), row.get("birth_estimate", "")
        if (pid := row.get("person_id", "")) and (status.startswith(("living", "alive")) or status != "deceased" and re.search(r"\d", born) and not _registered_long_ago(row)):
            found.update(filter(None, (pid, _id_form(pid))))
    return found


def _registered_long_ago(row: dict[str, str]) -> bool:
    """Tell whether the register gives a birth over 110 years ago without an open end. evidence_audit.py holds the rule, and it takes a moment to load."""
    born = unicodedata.normalize("NFC", row.get("birth_estimate") or "").casefold()
    # A word such as "desde" opens the estimate, so each word must be a known one.
    if not LONE_YEAR_RE.search(born) or re.search(r"[^\w\s.,/()~-]|\d{5}|-\s*\Z", born) or not set(re.findall(r"[^\W\d_]+", born)) <= CLOSED_ESTIMATE_WORDS:
        return False
    from evidence_audit import possibly_living

    return not possibly_living(row)


def check_case_registers(roots: list[Node], case_dir: Path, privacy_years: int = SHARING_YEARS, settled: set[str] | None = None, open_ids: set[str] | frozenset[str] = frozenset()) -> tuple[list[str], list[str]]:
    """Cross-check exported INDI/FAM records against person-register.csv and relationship-register.csv.

    Settled takes the IDs of the people whose register row gives a birth over 110 years ago, so nobody has to review them. Open_ids holds the people who may be living by the tree.
    """
    errors: list[str] = []
    warnings: list[str] = []

    def _load(name: str, req: set[str], id_key: str) -> list[dict[str, str]]:
        p = case_dir / name
        if not p.is_file():
            errors.append(f"Missing {name} in {case_dir}")
            return []
        try:
            with p.open("r", encoding="utf-8-sig", newline="") as handle:
                first = handle.readline()
                handle.seek(0)
                used = next((mark for mark in ";\t" if first.count(mark) > first.count(",")), "")
                if "\0" in first:
                    raise UnicodeError
                if used and not req <= {field.strip().strip('"') for field in first.split(",")}:
                    errors.append(f"{name}: the columns are separated by {'semicolons' if used == ';' else 'tabs'}. Save the file as CSV with commas.")
                    return []
                reader = csv.DictReader(handle, strict=True)
                headers = [field.strip() for field in reader.fieldnames or []]
                if len(headers) != len(set(headers)):
                    errors.append(f"{name}: line 1 has duplicate column names")
                    return []
                if not reader.fieldnames or not req.issubset(set(reader.fieldnames)):
                    errors.append(f"{name}: missing required columns {sorted(req - set(reader.fieldnames or []))}")
                    return []
                id_fields = [field for field in reader.fieldnames if field in req and field.endswith("_id")]
                rows: list[dict[str, str]] = []
                for r in reader:
                    # Spreadsheets leave rows of bare commas after the data.
                    if not any(cell and cell.strip() for v in r.values() for cell in (v if isinstance(v, list) else [v])):
                        continue
                    if None in r or any(v is None for v in r.values()):
                        errors.append(f"{name}: line {reader.line_num} has mismatched column count")
                        continue
                    row = {k: v.strip() for k, v in r.items()}
                    if not row[id_key]:
                        errors.append(f"{name}: line {reader.line_num} has a blank {id_key}")
                        continue
                    bad_key = next((key for key in id_fields if "," in row[key] or ";" in row[key]), None)
                    if bad_key:
                        errors.append(f"{name}: line {reader.line_num} has a list separator in {bad_key}")
                        continue
                    row["#line"] = str(reader.line_num)
                    rows.append(row)
                dups = sorted(k for k, c in Counter(r[id_key] for r in rows).items() if c > 1)
                if dups:
                    errors.append(f"{name}: duplicate {id_key}: {', '.join(dups)}")
                return rows
        except UnicodeError:
            errors.append(f"{name}: read error: the file is not in UTF-8. Open it with the encoding that it has, such as Windows-1250 or UTF-16, "
                          "and save it as CSV UTF-8.")
            return []
        except (OSError, csv.Error) as exc:
            errors.append(f"{name}: read error: {exc}")
            return []

    person_rows = _load("person-register.csv", {"person_id"}, "person_id")
    rel_rows = _load(
        "relationship-register.csv",
        {"relationship_id", "person_a_id", "relationship_type", "person_b_id", "status"},
        "relationship_id",
    )
    if errors:
        return errors, warnings

    people = {r["person_id"]: r for r in person_rows if r.get("person_id")}
    indi_by_xref = {r.xref: r for r in roots if r.tag == "INDI" and r.xref}
    by_xref = {r.xref: r for r in reversed(roots) if r.xref}
    hides = _privacy_rule(by_xref, privacy_years)
    names = _name_rule(roots, hides)
    person_of: dict[str, str] = {}
    in_tree: set[str] = set()
    unmatched: list[str] = []
    refns = {val: n.line_no for r in roots if r.tag == "INDI" for n in r.find("REFN") if (val := n.value.strip())}
    prefixes = {m[1] for pid in people if (m := re.fullmatch(r"([^\W\d_]{1,10}[-_])\d{1,9}", pid))}
    no_row: list[str] = []
    forms = defaultdict(set)
    for pid in people:
        forms[_id_form(pid)].add(pid)
    meant: dict[str, str] = {}  # People whose REFN gives a register ID in another form.
    other_form: list[str] = []
    for r in roots:
        if r.tag != "INDI" or not r.xref:
            continue
        ids = sorted({val for val in r.values("REFN") if val in people})
        if len(ids) > 1:
            errors.append(f"{r.xref}: multiple REFN values map to different person_ids: {', '.join(ids)}")
            continue
        near = next(((n, *forms[form]) for n in r.find("REFN") if (form := _id_form(n.value.strip())) and len(forms.get(form, ())) == 1), None) if not ids else None
        if near:
            meant[r.xref] = near[1]
            written = near[0].value.strip()
            shown = written if _shown_id(written.replace(" ", "-"), "") else "with a long number"
            other_form.append(f"line {near[0].line_no}: {r.xref} has REFN {shown}, which seems to mean {_shown_id(near[1], 'one person')} in person-register.csv. "
                              "Write it in the same form, because the check skips this person until then.")
            continue
        if not ids:
            wrong = [n for n in r.find("REFN") if (m := re.fullmatch(r"([^\W\d_]{1,10}[-_])\d{1,9}", n.value.strip())) and m[1] in prefixes]
            no_row += [f"{r.xref} has REFN {n.value.strip()} on line {n.line_no}, but person-register.csv has no such person. "
                       "Check for a typing error or a deleted row." for n in wrong]
            if not wrong:
                unmatched.append(r.xref)
            continue
        if ids[0] in in_tree:
            errors.append(f"{r.xref}: person_id {ids[0]} is already mapped to another INDI")
        in_tree.add(ids[0])
        person_of[r.xref] = ids[0]

    if len(other_form) > 20:
        other_form[20:] = [f"{len(other_form) - 20} more REFN lines also give a register ID in another form. Correct them in the same way."]
    warnings += other_form
    if not person_of:
        warnings.append("No INDI has a REFN matching person_id in person-register.csv; register cross-check skipped")
        return errors, warnings
    if unmatched:
        more = f" and {len(unmatched) - 20} more" if len(unmatched) > 20 else ""
        warnings.append(f"INDI without matching REFN person_id (unchecked, {len(unmatched)} in total): {', '.join(unmatched[:20])}{more}")

    warnings += no_row
    warnings += _other_register_names(person_of, people, indi_by_xref, hides, names)
    if (case_dir / "event-register.csv").is_file():
        known = len(errors)
        events = _load("event-register.csv", {"event_id", "person_ids", "event_type", "date_sorted", "status"}, "event_id")
        # The audit judges this optional file. Here a fault only limits the comparison.
        warnings += [f"{issue}. The check of the event dates may be incomplete." for issue in errors[known:]]
        del errors[known:]
        warnings += _other_register_dates(events, person_of, indi_by_xref, people, {r.xref: r for r in roots if r.tag == "FAM" and r.xref}, hides)

    parent_rows = defaultdict(list)
    spouse_rows = defaultdict(list)
    other_parent_rows = defaultdict(list)
    expected_parents = []
    expected_couples = defaultdict(list)
    absent = defaultdict(list)
    partner_rows = defaultdict(list)
    meant_ids = set(meant.values())

    def left_tree(pid: str) -> bool:
        """Tell whether the register says that a person left the tree. Of two rows that name each other, one person stays."""
        def match(x: str) -> re.Match | None:
            return LEFT_TREE_RE.match(" ".join((people.get(x, {}).get("candidate_status") or "").split()))

        found = match(pid)
        if not found or not (twin := found["twin"]) or twin in in_tree:
            return bool(found)
        back = match(twin)
        return not (back and back["twin"] == pid)

    def note_absent(row: dict[str, str], edge: tuple[str, str]) -> None:
        """Keep an established row whose one person is in the tree and whose other person is registered and not in it."""
        away = edge[0] if edge[1] in in_tree else edge[1]
        if row["status"].casefold() not in ESTABLISHED_REL_STATUSES or (edge[0] in in_tree) == (edge[1] in in_tree) or away in refns or away in meant_ids or away not in people:
            return
        status = " ".join((people[away].get("candidate_status") or "").split())
        if not left_tree(away) and not re.match(r"(?:\w+ )?candidate\b", status, re.I):
            absent[away].append((row, edge))

    for row in rel_rows:
        kind = re.sub(r"[\s_-]+", "-", row["relationship_type"]).casefold()
        edge = (row["person_a_id"], row["person_b_id"])
        if kind == "parent-of":
            parent_rows[edge].append(row)
            note_absent(row, edge)
            if row["status"].casefold() in ESTABLISHED_REL_STATUSES and edge[0] in in_tree and edge[1] in in_tree:
                expected_parents.append((edge, row))
        elif kind in {"spouse-of", "spouse"}:
            spouse_rows[frozenset(edge)].append(row)
            note_absent(row, edge)
            if row["status"].casefold() in ESTABLISHED_REL_STATUSES and edge[0] != edge[1] and edge[0] in in_tree and edge[1] in in_tree:
                expected_couples[frozenset(edge)].append(row)
        elif kind in {"partner-of", "partner"}:
            partner_rows[frozenset(edge)].append(row)
        elif OTHER_PARENT_RE.fullmatch(kind):
            other_parent_rows[edge].append(row)

    def check_grades(label: str, matches: list[dict[str, str]]) -> None:
        grades = {row["status"].casefold() for row in matches}
        if grades.isdisjoint(ESTABLISHED_REL_STATUSES):
            statuses = ", ".join(sorted({row["status"] for row in matches}))
            errors.append(f"{label} has unestablished status ({statuses}) in register")
        elif grades.intersection({"disproven", "contradicted"}):
            details = ", ".join(f"{row['relationship_id']} {row['status']}" for row in matches)
            errors.append(f"{label} has conflicting grades ({details}). Review the register before export.")

    def marked_by_note(link: Node, links: list[Node], role: str) -> int | None:
        """Return the line of the note on the link that marks the tie to this parent. "Stepchild of the wife" marks only the link to the wife, and "Stepchild" marks none.

        A link that says birth contradicts such a note, so the note explains nothing there.
        """
        if any(node.values("PEDI") or node.values("_FREL" if role == "HUSB" else "_MREL") for node in (link, *links)):
            return None
        notes = [(n.line_no, flatten_conc(by_xref.get(n.value.strip(), n))) for side in (link, *links) for n in side.children if n.tag in {"NOTE", "SNOTE"}]
        return next((line for line, text in notes if role in _other_parents(text)), None)

    def shown_as_birth(child: str, link: Node, links: list[Node], role: str, matches: list[dict[str, str]]) -> str | None:
        """Report established rows that give only a legal or household tie for a link that an importer reads as birth."""
        if any(v.casefold() not in BIRTH_TIES for node in (link, *links) for v in node.values(role)):
            return None
        rows = [row for row in matches if row["status"].casefold() in ESTABLISHED_REL_STATUSES]
        kinds = [row.get("biological_legal_household") or "" for row in rows]
        if not rows or not all(OTHER_ROLE_RE.search(kind) and not BIRTH_ROLE_RE.search(kind) for kind in kinds):
            return None
        named = ", ".join(f"{row['relationship_id']} ({kind})" for row, kind in zip(rows, kinds))
        return (f"{child}: the register gives {named} as the tie of {rows[0]['person_a_id']} to {rows[0]['person_b_id']}, but the tree link "
                "can read as birth. Mark the kind of link in the tree.")

    exported_parent_edges: set[tuple[str, str]] = set()
    turned_edges: set[tuple[str, str]] = set()
    exported_couples: set[frozenset[str]] = set()
    half_known: list[str] = []
    for r in roots:
        if r.tag != "FAM":
            continue
        parents = [person_of[x] for x in r.values("HUSB") + r.values("WIFE") if x in person_of]
        exported_couples.update(frozenset((a, b)) for a in parents for b in parents)
        fathers = {person_of[x] for x in r.values("HUSB") if x in person_of}
        if len(parents) == 2:
            # The vault template writes partner-of for a couple without a marriage.
            matches = spouse_rows.get(frozenset(parents)) or partner_rows.get(frozenset(parents))
            if not matches:
                warnings.append(f"{r.xref}: couple {parents[0]} & {parents[1]} has no spouse-of/spouse row in relationship-register.csv")
            else:
                check_grades(f"{r.xref}: couple {parents[0]} & {parents[1]}", matches)
        elif len(parents) == 1:
            half_known += [f"{r.xref} ({_shown_id(parents[0], 'a person')} and {x})" for x in dict.fromkeys(r.values("HUSB") + r.values("WIFE")) if x in indi_by_xref and x not in person_of and x not in meant]
        for link in r.find("CHIL"):
            child_xref = link.value.strip()
            if child_xref not in person_of:
                continue
            child_node = indi_by_xref[child_xref]
            links = [lk for lk in child_node.find("FAMC") if lk.value.strip() == r.xref]
            is_adop = r.xref in _adoptive_families(child_node)
            non_birth_pedi = any(
                (p.value or "").strip().casefold() != "birth"
                for lk in links for p in lk.find("PEDI")
            )
            if is_adop or non_birth_pedi or any(_is_unasserted_famc(lk) for lk in links):
                warnings.append(
                    f"{r.xref} CHIL {child_xref}: non-birth PEDI, ADOP, or challenged FAMC.STAT; skipped automatic parent-edge check"
                )
                exported_parent_edges.update((p, person_of[child_xref]) for p in parents)
                continue
            for p_id in parents:
                edge = (p_id, person_of[child_xref])
                exported_parent_edges.add(edge)
                matches = parent_rows.get(edge)
                if not matches and (others := other_parent_rows.get(edge)):
                    named = ", ".join(f"{row['relationship_id']} {row['relationship_type']}" for row in others)
                    check_grades(f"{r.xref}: {p_id} {others[0]['relationship_type']} {person_of[child_xref]}", others)
                    if note := marked_by_note(link, links, "HUSB" if p_id in fathers else "WIFE"):
                        warnings.append(f"{r.xref} CHIL {child_xref}: the register gives {named} for {p_id} and {person_of[child_xref]}, and the note "
                                        f"on line {note} of the tree marks such a tie. Check that a program that reads the tree shows it.")
                    else:
                        warnings.append(f"{r.xref} CHIL {child_xref}: the register gives {named} for {p_id} and {person_of[child_xref]}, but the tree link "
                                        "can read as birth. Mark the kind of link in the tree.")
                elif not matches and (turned := [row for row in parent_rows.get(edge[::-1], ()) if row["status"].casefold() in ESTABLISHED_REL_STATUSES]):
                    turned_edges.add(edge[::-1])
                    errors.append(f"{r.xref}: {edge[0]} parent-of {edge[1]} is missing from relationship-register.csv, but {', '.join(row['relationship_id'] for row in turned)} gives the link "
                                  f"in the other direction ({edge[1]} parent-of {edge[0]}). The first person in a parent-of row is the parent. "
                                  "Compare the source, then correct the row or the tree.")
                elif not matches:
                    errors.append(f"{r.xref}: {p_id} parent-of {person_of[child_xref]} is missing from relationship-register.csv")
                else:
                    check_grades(f"{r.xref}: {p_id} parent-of {person_of[child_xref]}", matches)
                    if not marked_by_note(link, links, "HUSB" if p_id in fathers else "WIFE") and (issue := shown_as_birth(f"{r.xref} CHIL {child_xref}", link, links, "_FREL" if p_id in fathers else "_MREL", matches)):
                        warnings.append(issue)

    if half_known:
        more = f" and {len(half_known) - 20} more" if len(half_known) > 20 else ""
        warnings.append(f"{len(half_known)} couple{'s' * (len(half_known) != 1)} not checked, because one spouse has no REFN that matches person-register.csv: "
                        f"{', '.join(half_known[:20])}{more}. Add the REFN, then run the check again.")

    for edge, row in expected_parents:
        if edge not in exported_parent_edges and edge not in turned_edges:
            warnings.append(
                f"{row['relationship_id']}: established {edge[0]} parent-of {edge[1]} ({row['status']}) is omitted from GEDCOM"
            )
    for couple, rows in expected_couples.items():
        # A conflict in the register comes before the export.
        if couple not in exported_couples and not any(row["status"].casefold() in {"disproven", "contradicted"} for row in spouse_rows[couple]):
            named = ", ".join(f"{row['relationship_id']} ({row['status']})" for row in rows)
            warnings.append(f"{named}: established {rows[0]['person_a_id']} spouse-of {rows[0]['person_b_id']} is omitted from GEDCOM")
    for pid, rows in absent.items():
        rows = [(row, edge) for row, edge in rows if not any(
            other["status"].casefold() in {"disproven", "contradicted"} for other in (*parent_rows.get(edge, ()), *spouse_rows.get(frozenset(edge), ())))]
        named = ", ".join(f"{row['relationship_id']} ({edge[0]} {row['relationship_type']} {edge[1]})" for row, edge in rows[:10])
        # A spouse alone is often left out on purpose.
        if any(edge in parent_rows for _, edge in rows):
            warnings.append(f"{pid}: no person in the tree has this REFN, but established rows link {pid} to people in the tree: {named}"
                            f"{f' and {len(rows) - 10} more' if len(rows) > 10 else ''}. Add the person, or note why the tree leaves the person out.")
    # A child who died in 1950 says nothing against a birth about 1860.
    is_old = _old_circle_rule(by_xref, date.today().year - privacy_years, ("DEAT", "BURI", "CREM", "PROB", "WILL")) if settled is not None else lambda x: False
    for xref, pid in person_of.items():
        candidate = " ".join((people[pid].get("candidate_status") or "").split())
        if left_tree(pid):
            shown = candidate if len(candidate) <= 60 and len(re.findall(r"\d", candidate)) < 9 and not _holds_private_text(candidate) and not names(candidate) else re.match(r"\w+", candidate)[0]
            warnings.append(f"{xref} ({pid}): candidate_status in person-register.csv is {shown!r}, but the person is still in the tree. "
                            "Merge or remove the person in the tree, or correct the status.")
        lstat = people[pid].get("living_status", "")
        if lstat.casefold() != "deceased":
            death = _tree_death(indi_by_xref[xref], unicodedata.normalize("NFC", lstat).casefold().startswith("living"), hides)
            if not death and settled is not None and xref not in open_ids and is_old(xref) and privacy_years <= SHARING_YEARS and _registered_long_ago(people[pid]):
                settled.add(xref)
                continue
            warnings.append(f"{xref} ({pid}): living_status is {lstat or '(blank)'!r}; review privacy redaction before sharing{death}")
    return errors, warnings


def _tree_death(person: Node, living: bool, hides: Callable[..., bool]) -> str:
    """Say that the tree gives a death or burial although the register does not, or return an empty text. The advice follows evidence_audit.py."""
    deaths = person.find("DEAT")
    if any(_says_living(event, person) or event.value.strip().upper() == "N" for event in deaths):
        return ""
    event = next(filter(_affirms_death, deaths + person.find("BURI") + person.find("CREM")), None)
    if event is None:
        return ""
    word = {"DEAT": "death", "BURI": "burial"}.get(event.tag, "cremation")
    # A date line can hold any text, also a private one.
    when = next((f"{text}, " for value in event.values("DATE") if SHOWN_DATE_RE.fullmatch(text := " ".join(value.split())) and not hides(person, event)), "")
    advice = f"Review the status and whether the {word} belongs to a namesake." if living else "Write deceased if both describe the same person."
    return f". But the tree gives a {word} ({when}{event.tag} line {event.line_no}). {advice}"


def _new_items(old: list[str], new: list[str], shown: list[str] | None = None) -> list[str]:
    """Return the messages that new holds more often than old, whatever their line numbers. Shown gives their full text."""
    def key(item: str) -> str:
        return WARNING_COUNT_RE.sub("", LINE_NUMBER_RE.sub("line", _full(item)))

    extra = Counter(map(key, new)) - Counter(map(key, old))
    found = []
    for item, text in zip(reversed(new), reversed(shown or new)):
        if extra[key(item)] > 0:
            extra[key(item)] -= 1
            found.append(text)
    return sorted(found)


def _open_format_warnings(report: dict) -> list[str]:
    """Leave out the missing line break after a whole last record. Programs read such a file, and nothing is lost."""
    roots = report["_roots"]
    whole = roots and roots[-1].tag == "TRLR" and not roots[-1].children
    return [item for item in report["format_warnings"] if not whole or item != NO_LAST_BREAK]


def _new_format_warnings(old: dict, new: dict) -> list[str]:
    """Match warnings within one record, so a repair in one record cannot hide a new problem in another."""
    def placed(report: dict) -> list[str]:
        roots = report["_roots"]
        starts = [r.line_no for r in roots]
        items = []
        for item in _open_format_warnings(report):
            line = re.match(r"line (\d+)", item)
            at = bisect_right(starts, int(line[1])) - 1 if line else -1
            items.append(f"{roots[at].xref or roots[at].tag if at >= 0 else ''}\t{_full(item)}")
        return items

    return _new_items(placed(old), placed(new), _open_format_warnings(new))


def _lost(before: list[Node], after: list[Node]) -> list[str]:
    """Return one place per lost node. An edit beside the loss hides which of them went."""
    lost = len(before) - len(after)
    if lost <= 0:
        return []
    kept = Counter(n.fingerprint() for n in after)
    missing = []
    for n in before:
        if kept[n.fingerprint()] > 0:
            kept[n.fingerprint()] -= 1
        else:
            missing.append(n)
    return [f" (baseline line {n.line_no})" for n in missing] if len(missing) == lost else [""] * lost


APART = "\x1f"  # Stands before the line of a lost date, place or citation. diff() gives these lines in a list of their own.


def _lost_citation_parts(before: list[Node], after: list[Node], media: tuple[dict[str, Node], dict[str, Node], set]) -> list[str]:
    """Pair the citations of one source and name the pages, texts, notes, marks and media that the surviving ones lost."""
    def pages(citation: Node) -> list[Node]:
        return [p for p in citation.find("PAGE") if flatten_conc(p).strip()]

    def details(citation: Node) -> tuple[str, ...]:
        return tuple(n.fingerprint() for n in citation.children if n.tag != "PAGE")

    def parts(citation: Node, tags: set[str]) -> list[Node]:
        nodes = citation.children + [n for data in citation.find("DATA") for n in data.find("TEXT")]
        return [n for n in nodes if n.tag in tags and flatten_conc(n).strip()]

    pairs = []
    if len(before) == len(after) == 1:
        pairs = [(before[0], after[0])]
    else:
        left, right = list(before), list(after)
        # Pair equal citations first, then equal pages, then equal details, then the rest in file order.
        for key in (Node.fingerprint, lambda c: tuple(p.fingerprint() for p in pages(c)), details, lambda c: ("any",)):
            waiting = defaultdict(list)
            for citation in reversed(right):
                waiting[key(citation)].append(citation)
            unpaired = []
            for citation in left:
                if not (found := key(citation)) or not waiting[found]:
                    unpaired.append(citation)
                    continue
                twin = waiting[found].pop()
                right.remove(twin)
                pairs.append((citation, twin))
            left = unpaired
    lost = []
    for citation, twin in sorted(pairs, key=lambda pair: pair[0].line_no):
        lost += [f"PAGE (baseline line {p.line_no})" for p in pages(citation)[len(pages(twin)):]]
        for name, tags in (("QUAY", {"QUAY"}), ("TEXT", {"TEXT"}), ("NOTE", {"NOTE", "SNOTE"})):
            had, kept = parts(citation, tags), parts(twin, tags)
            lost += [f"{name}{place}" for place in _lost(had, kept)]
            if name != "QUAY":
                lost += [f"{name} {item}" for item in _cut_short(had, kept)]
        lost += _lost_media(citation.find("OBJE"), twin.find("OBJE"), media)
    return lost




def _padded_words(text: str) -> str:
    """Join the words with spaces on both ends, so that `in` finds whole words."""
    return f" {' '.join(_WORD_RE.findall(text.casefold()))} "


def _changed_citations(old: Node, new: Node) -> list[str]:
    """Name each page, quality mark and transcript that an edit replaced in a citation of a kept event, or in a source record. An unsure match stays out."""
    def squash(node: Node) -> str:
        return "".join(flatten_conc(node).replace("@@", "@").split()).casefold()

    def matched(before: list[Node], after: list[Node], keys: tuple) -> list[tuple[Node, Node]]:
        """Pair the nodes that share a key. Unequal numbers leave no sure pair."""
        pairs = []
        for key in keys:
            sides = []
            for nodes in (before, after):
                groups = defaultdict(list)
                for n in nodes:
                    if k := key(n):
                        groups[k].append(n)
                sides.append(groups)
            found = [pair for k, nodes in sides[0].items() if len(nodes) == len(sides[1].get(k, ())) for pair in zip(nodes, sides[1][k])]
            used = {id(n) for pair in found for n in pair}
            before, after = ([n for n in nodes if id(n) not in used] for nodes in (before, after))
            pairs += found
        return pairs

    def single(citation: Node, tag: str) -> Node | None:
        nodes = [n for n in citation.find(tag) if squash(n)]
        return nodes[0] if len(nodes) == 1 else None

    def page(citation: Node) -> str:
        return "\n".join(squash(n) for n in citation.find("PAGE"))

    def details(citation: Node) -> tuple[str, ...]:
        return tuple(n.fingerprint() for n in citation.children if n.tag != "PAGE")

    def replaced(first: Node, second: Node) -> bool:
        # A page with more detail keeps the old text.
        words = [_padded_words(flatten_conc(n)) for n in (first, second)]
        return squash(first) != squash(second) and not (words[0].strip() and words[0] in words[1])

    def other_text(first: Node, second: Node) -> tuple[Node, Node] | None:
        """Return the transcript that went and the one in its place. Added words, line breaks and accents are no change, and a text cut short has its own line."""
        had, kept = ({squash(n): n for top in (node, *node.find("DATA")) for n in top.find("TEXT") if squash(n)} for node in (first, second))
        left, right = ([(text, n) for text, n in side.items() if text not in other] for side, other in ((had, kept), (kept, had)))
        if len(left) != 1 or len(right) != 1 or left[0][0] in right[0][0] or left[0][0].startswith(right[0][0]):
            return None
        words, more = (_WORD_RE.findall(_plain_letters(flatten_conc(side[0][1]))) for side in (left, right))
        rest = iter(more)
        return None if words and all(word in rest for word in words) else (left[0][1], right[0][1])

    found = []
    if old.tag == "SOUR":
        return [f"{_record_label(old)}: TEXT replaced (baseline line {first.line_no}, current line {second.line_no}). Check the new value against the source."
                for first, second in filter(None, [other_text(old, new)])]
    for tag in dict.fromkeys(n.tag for n in old.children):
        before, after = old.find(tag), new.find(tag)
        if tag == "SOUR":
            groups = [("record", before, after)]
        elif len(before) == len(after) == 1 and tag in {"NAME", "BIRT", "CHR", "BAPM", "DEAT", "BURI", "CREM", "MARR", "DIV"}:
            groups = [(tag, before, after)]
        else:
            groups = [(tag, [a], [b]) for a, b in matched(before, after, (
                Node.fingerprint, lambda e: (tuple(map(_plain_date, e.values("DATE"))), e.value.strip())))]
        for name, *sides in groups:
            cited = []
            for tops in sides:
                sources = defaultdict(list)
                for n in (n for top in tops for n in ([top] if name == "record" else top.walk()) if n.tag == "SOUR"):
                    sources[squash(n)].append(n)
                cited.append(sources)
            for key, citations in cited[0].items():
                source = citations[0].value.strip()
                shown = source if POINTER_RE.fullmatch(source) else "in plain text"
                for a, b in matched(citations, cited[1].get(key, []), (Node.fingerprint, page, details, lambda c: "any")):
                    for part in ("PAGE", "QUAY", "TEXT"):
                        first, second = (single(a, part), single(b, part)) if part != "TEXT" else other_text(a, b) or (None, None)
                        if first and second and (part == "TEXT" or replaced(first, second)):
                            found.append((first.line_no, f"{_record_label(old)}: {name} citation {shown} {part} replaced (baseline line {first.line_no}, "
                                          f"current line {second.line_no}). Check the new value against the source."))
    return [item for _, item in sorted(found)]


def _changed_source_titles(changed: list[str], old: dict[str, Node], new: dict[str, Node], removed: set[int]) -> list[str]:
    """Name each source whose title has other words, with the number of facts that cite it. Case, accents, spaces and punctuation are no change. The titles stay out, because they can be private."""
    def plain(title: str) -> str:
        return "".join(_WORD_RE.findall(_plain_letters(title)))

    pairs = {x: (a, b) for x in changed if old[x].tag == new[x].tag == "SOUR" and (a := old[x].first("TITL")) and (b := new[x].first("TITL")) and a.line_no not in removed
             and (had := plain(flatten_conc(a))) and (has := plain(flatten_conc(b))) and had != has}
    facts, whole = Counter(), Counter()
    for r in new.values() if pairs else ():
        if r.tag in {"INDI", "FAM"}:
            whole.update({n.value.strip() for n in r.children if n.tag == "SOUR"})
            for fact in r.children:
                cited = []
                for part in fact.children if fact.tag != "SOUR" else ():
                    if part.tag == "SOUR":
                        cited.append(part)
                    elif part.children:
                        cited += [n for n in part.walk() if n.tag == "SOUR"]
                if cited:
                    for x in {n.value.strip() for n in cited}:
                        facts[x] += 1

    def users(x: str) -> str:
        counts = [f"{count} {kind}{'s' if count > 1 else ''}" for count, kind in ((facts[x], "fact"), (whole[x], "whole record")) if count]
        return f"{' and '.join(counts) or 'No fact'} cite{'s' if facts[x] + whole[x] < 2 else ''}"

    return [f"{x}: TITL replaced (baseline line {a.line_no}, current line {b.line_no}). {users(x)} this source. "
            "Check that the citations still name the right book." for x, (a, b) in pairs.items()]


def _cut_short(before: list[Node], after: list[Node]) -> list[str]:
    """Report each text whose new form is only its beginning. Line breaks and spaces do not count."""
    def texts(nodes: list[Node]) -> list[tuple[str, Node]]:
        # GEDCOM 5.5.1 doubles each @, and some programs strip the spaces around CONC.
        found = [("".join(flatten_conc(n).replace("@@", "@").split()), n) for n in nodes]
        return [(text, n) for text, n in found if text and not POINTER_RE.fullmatch(text)]

    had, kept = texts(before), texts(after)
    old, new = {text for text, _ in had}, {text for text, _ in kept}
    # In sorted order, a longer form of a text comes right after it.
    longer = sorted(((text, n) for text, n in had if text not in new), key=lambda item: item[0])
    keys = [text for text, _ in longer]
    found = []
    for text, n in kept:
        at = bisect_left(keys, text)
        if text not in old and at < len(keys) and keys[at].startswith(text):
            keys.pop(at)
            found.append((longer.pop(at)[1].line_no, n.line_no))
    return [f"cut short (baseline line {first}, current line {second})" for first, second in sorted(found)]


def _media_files(node: Node, by_xref: dict[str, Node]) -> tuple[str, ...]:
    """Return the file names of a media link without their folders."""
    target = by_xref.get(node.value.strip(), node)
    return tuple(sorted(re.split(r"[\\/]", unquote(flatten_conc(f).strip()))[-1].casefold() for f in target.find("FILE")))


def _lost_media(before: list[Node], after: list[Node], media: tuple[dict[str, Node], dict[str, Node], set]) -> list[str]:
    """Name the media links that went. A new path, a new record ID or an embedded record keeps the same file name."""
    left, right = ([(n, n.value.strip(), _media_files(n, by_xref)) for n in nodes] for nodes, by_xref in zip((before, after), media))
    for key in (lambda item: item[1:], lambda item: item[2], lambda item: item[1]):
        waiting = Counter(key(item) for item in right if any(key(item)))
        paired = Counter()
        unpaired = []
        for item in left:
            if waiting[key(item)] > paired[key(item)]:
                paired[key(item)] += 1
            else:
                unpaired.append(item)
        rest = []
        for item in right:
            if paired[key(item)] > 0:
                paired[key(item)] -= 1
            else:
                rest.append(item)
        left, right = unpaired, rest
    left = [item for item in left if (item[2] or item[1]) not in media[2]]
    linked = [f"OBJE {value} (baseline line {n.line_no})" for n, value, _ in left if value]
    return linked + [f"OBJE{place}" for place in _lost([n for n, value, _ in left if not value], [n for n, value, _ in right if not value])]


@lru_cache(maxsize=65536)
def _plain_date(value: str) -> str:
    """Return one spelling for a date, so another form of the same date is no change."""
    value = OLD_CALENDAR_RE.sub(lambda m: CALENDAR_WORDS.get(m[1].upper(), m[1]), " ".join(value.upper().split()))
    value = re.sub(r"\b0+(?=\d)", "", value.replace("GREGORIAN ", ""))
    if match := SPELLED_DATE_RE.match(value) or FOREIGN_QUALIFIER_RE.match(value):
        value = f"{match.lastgroup} {value[match.end(match.lastgroup):].lstrip('. ')}"
    return value


def _place_parts(value: str) -> frozenset[str]:
    parts = re.split(r"[,;()\[\]/]", unicodedata.normalize("NFC", value).casefold())
    return frozenset(part for text in parts if (part := " ".join(text.split())))


def _regained(old: frozenset[str], new: frozenset[str]) -> frozenset[str]:
    """Give the parts of an old place the accents that they gained in the new one. Łódź for Lodz is the same place. A lost accent, or a letter of another alphabet, is a change."""
    plain = {_plain_letters(part): part for part in new - old}

    def gained(part: str) -> str:
        full = plain.get(part if part.isascii() else _plain_letters(part), part)
        return full if len(full) == len(part) and all(a == b or a.isascii() and a == _plain_letters(b) for a, b in zip(part, full)) else part
    return frozenset(part if part in new else gained(part) for part in old)


# A person can have several events of these kinds.
OTHER_DATED_TAGS = ("DIV", "IMMI", "EMIG", "NATU", "CENS", "RESI", "ENGA", "ADOP", "OCCU", "EDUC", "GRAD", "CONF", "FCOM", "ORDN", "RETI", "PROB", "WILL",
                    "BARM", "BASM", "BLES", "CHRA", "EVEN", "FACT")


OTHER_CHANGE_RE = re.compile(rf"\A[^:]+: (?:{'|'.join(OTHER_DATED_TAGS)}) (?:DATE|PLAC) ")


def _event_pairs(before: list[Node], after: list[Node]) -> list[tuple[Node, Node]]:
    """Pair the edited events of one kind by their date, then by their place. An unsure match stays out."""
    def dates(event: Node) -> tuple:
        return tuple(map(_plain_date, event.values("DATE")))

    def places(event: Node) -> tuple:
        return tuple(map(_place_parts, event.values("PLAC")))

    kept = Counter((dates(e), places(e)) for e in before) & Counter((dates(e), places(e)) for e in after)
    left = []
    for events in (before, after):
        same = Counter(kept)
        rest = []
        for event in events:
            key = dates(event), places(event)
            if same[key]:
                same[key] -= 1
            else:
                rest.append(event)
        left.append(rest)
    pairs = []
    for key in (dates, places):
        sides = []
        for events in left:
            groups = defaultdict(list)
            for event in events:
                groups[key(event)].append(event)
            sides.append(groups)
        found = [(events[0], sides[1][k][0]) for k, events in sides[0].items() if k and len(events) == len(sides[1].get(k, ())) == 1]
        used = {id(event) for pair in found for event in pair}
        left = [[event for event in events if id(event) not in used] for events in left]
        pairs += found
    return pairs + ([(left[0][0], left[1][0])] if len(left[0]) == len(left[1]) == 1 else [])


def _wide_bounds(value: str) -> tuple[date, date] | None:
    """Return the first and last day that a plain, BET, BEF or AFT date allows. ABT, EST or CAL with a year alone allows this year, and with a month or a day it gives no clear limits."""
    if about := ABOUT_DATE_RE.match(value):
        return _date_bounds(value[about.end():]) if re.fullmatch(r"\d{4}", value[about.end():]) and not about[1] else None
    limits = SPAN_DATE_RE.fullmatch(value)
    if not limits:
        return _date_bounds(value)
    first, last, before, after = (_date_bounds(part) if part else None for part in limits.groups())
    if before:
        return (date.min, before[0] - timedelta(days=1)) if before[0] > date.min else None
    if after:
        return (after[1] + timedelta(days=1), date.max) if after[1] < date.max else None
    return (first[0], last[1]) if first and last else None


def _open_value(node: Node, part: str) -> str:
    """Return a date, a place or another value. Such a line can hold any text, also a private one."""
    text = " ".join(flatten_conc(node).split())
    if part == "DATE":
        return text if SHOWN_DATE_RE.fullmatch(text) else "a text"
    return "a text" if len(text) > 200 or "://" in text or FULL_PATH_RE.search(text) or len(re.findall(r"\d", text)) > 6 or _holds_private_text(text) else text


def _told_value(node: Node, part: str, names: Callable[[str], bool]) -> str:
    """Return at most 80 characters of a value for a list of added or removed facts. Names tells whether a text names a person whom the lists hide."""
    text = " ".join(flatten_conc(node).split())
    if part == "DATE":
        return text if SHOWN_DATE_RE.fullmatch(text) or GEDCOM_DATE_RE.fullmatch(_coded_date(text)) else "a text"
    # A page can hold the long number of a film.
    value = text if part == "PAGE" and len(text) <= 200 and "://" not in text and _shown_text(text, "") == text else _open_value(node, part)
    value = "a text" if names(value) or _shown_text(value, "") != value else value
    return value if len(value) <= 80 else value[:79].rstrip(" ,;") + "…"


def _fact_value(event: Node, part: str, names: Callable[[str], bool]) -> str:
    """Return the value, the date and the place of an event, or its first date or place only. The value of a fact about health, faith or an identity number stays out."""
    if part:
        return next((_told_value(n, part, names) for n in event.find(part) if not _is_missing(flatten_conc(n))), "")
    if _holds_contact(event):
        return ""
    found = [_plain_kind(event)] if event.tag in {"EVEN", "FACT"} else [
        _told_value(event, "", names).replace("/", "" if event.tag == "NAME" else "/").strip()] if event.tag in {"OCCU", "RESI", "NAME"} and not _is_missing(flatten_conc(event)) else []
    found += [_told_value(n, tag, names) for tag in ("DATE", "PLAC") for n in event.find(tag)[:1] if not _is_missing(flatten_conc(n))]
    text = ", ".join(filter(None, found))
    return text if len(text) <= 80 else text[:79].rstrip(" ,;") + "…"


def _cited_page(event: Node, names: Callable[[str], bool]) -> str:
    """Return the first page that an event cites, or say that it has none."""
    sources = [n for n in event.find("SOUR") if flatten_conc(n).strip() not in {"", "@VOID@"} or n.find("PAGE")]
    page = next((n for source in sources for n in source.find("PAGE") if flatten_conc(n).strip()), None)
    return f"cites {_told_value(page, 'PAGE', names)}" if page else "cites a source without a page" if sources else "no source"


def _changed_values(old: Node, new: Node, part: str, hides: Callable[..., bool], extended: list[str] | None = None) -> list[str]:
    """Name each date or place of an event that one other replaced. A place with more detail is no change and goes to extended."""
    def values(events: list[Node]) -> list[tuple[str | frozenset[str], Node]]:
        plain = _plain_date if part == "DATE" else _place_parts
        return [(plain(flatten_conc(n)), n) for event in events for n in event.find(part) if n.value.strip()]

    def show(node: Node) -> str:
        return _open_value(node, part)

    found = []
    groups = [(tag, old.find(tag), new.find(tag)) for tag in ("BIRT", "CHR", "BAPM", "DEAT", "BURI", "CREM", "MARR")]
    shared = {n.tag for n in old.children} & {n.tag for n in new.children}
    for tag in OTHER_DATED_TAGS:
        if tag not in shared:
            continue
        # Another occupation or another kind of event is another fact.
        kinds: dict[str, tuple[list[Node], list[Node]]] = defaultdict(lambda: ([], []))
        for side, record in enumerate((old, new)):
            for event in record.find(tag):
                text = _source_text(event, "TYPE") if tag in {"EVEN", "FACT"} else flatten_conc(event) if tag in {"OCCU", "EDUC"} else ""
                kinds[" ".join(unicodedata.normalize("NFC", text).casefold().split())][side].append(event)
        groups += [(tag, [a], [b]) for before, after in kinds.values() if before and after for a, b in _event_pairs(before, after)]
    for tag, *sides in groups:
        before, after = map(values, sides)
        if part == "PLAC":
            places = list(dict.fromkeys(value for value, _ in after))[:20]
            before = [(next((place for place in places if _regained(value, place) == place), value) if value not in places else value, n) for value, n in before]
        had, kept = {value for value, _ in before}, {value for value, _ in after}
        first = [n for value, n in before if value not in kept]
        second = [n for value, n in after if value not in had]
        if len(first) == len(second) == 1:
            texts = [flatten_conc(n) for n in (first[0], second[0])]
            if part == "PLAC" and _is_missing(texts[0]):
                continue
            grown = part == "PLAC" and _regained(*map(_place_parts, texts)) <= _place_parts(texts[1])
            # A mark in one of the two files hides both values.
            secret = hides(old) or any(_has_privacy_mark(event) for events in sides for event in events if any(n is node for n in event.children for node in (first[0], second[0])))
            days = [read(_plain_date(text)) if part == "DATE" else None for read, text in zip((_wide_bounds, _date_bounds), texts)]
            advice = f"Check the source and keep a conflicting {'date' if part == 'DATE' else 'place'} in a note."
            if all(days) and days[0] != days[1] and days[0][0] <= days[1][0] and days[1][1] <= days[0][1]:
                advice = "The new date is more exact. Check that the source gives it."
            if grown:
                advice = "Check that the source gives the added parts. A list of places can complete a short name to the wrong country."
            (found if not grown else extended if extended is not None else []).append(_told(f"{_record_label(old)}: {tag} {part} {'hidden for privacy' if secret else show(first[0])} (baseline line {first[0].line_no}) is now {'hidden for privacy' if secret else show(second[0])} "
                         f"(current line {second[0].line_no}). {advice}", first[0].line_no, second[0].line_no))
    return found


# These words join others and name no occupation.
JOINING_WORDS = set("the and for von der die das den dem und des les una uno las los del dla przy pod nad при для над под".split())


def _replaced_facts(old: Node, new: Node) -> list[str]:
    """Name each occupation, title or other fact that a value without a common word replaced. The values stay out, because they can be private."""
    def words(event: Node) -> frozenset[str]:
        text = flatten_conc(event)
        found = {w.strip(".") for w in _name_words(text)} or set(_WORD_RE.findall(text.casefold()))
        return frozenset({w for w in found if len(w) > 2 and w not in JOINING_WORDS} or found)

    def alike(first: Node, second: Node) -> bool:
        return any(a == b or min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a)) for a in words(first) for b in words(second))

    def dates(event: Node) -> tuple[str, ...]:
        return tuple(map(_plain_date, event.values("DATE")))

    def unlike(first: list[Node], second: list[Node], key) -> list[list[Node]]:
        """Leave out the events that both sides hold."""
        same, left = Counter(map(key, first)) & Counter(map(key, second)), []
        for events in (first, second):
            kept, rest = Counter(same), []
            for event in events:
                if kept[key(event)]:
                    kept[key(event)] -= 1
                else:
                    rest.append(event)
            left.append(rest)
        return left

    found = []
    for tag in ("OCCU", "TITL", "RELI", "EDUC", "NATI", "FACT"):
        sides = []
        for record in (old, new):
            kinds = defaultdict(list)
            for event in record.find(tag):
                if flatten_conc(event).strip():
                    kinds[_source_text(event, "TYPE").casefold() if tag == "FACT" else ""].append(event)
            sides.append(kinds)
        for kind, before in sides[0].items():
            after = sides[1].get(kind, [])
            left = unlike(before, after, lambda event: (words(event), dates(event)))
            days = [Counter(filter(None, map(dates, events))) for events in left]
            pairs = [(a, b) for a in left[0] if days[0][dates(a)] == days[1][dates(a)] == 1 for b in left[1] if dates(b) == dates(a)]
            used = {id(event) for pair in pairs for event in pair}
            left = unlike(*([event for event in events if id(event) not in used] for events in left), words)
            pairs += [(left[0][0], left[1][0])] if len(left[0]) == len(left[1]) == 1 else []
            found += [f"{_record_label(old)}: {tag} has another value (baseline line {a.line_no}, current line {b.line_no}). "
                      "Check the source, and keep both if both are true." for a, b in pairs if not alike(a, b) and not _is_missing(flatten_conc(a))]
    return found


def _changed_marks(old: Node, new: Node) -> list[str]:
    """Name each sex, register ID, privacy mark, associate or alias that another value replaced. A mark in one of the two files hides the values."""
    @lru_cache(maxsize=None)
    def is_private() -> bool:
        return _is_marked(old) or _is_marked(new)

    def show(node: Node) -> str:
        if is_private():
            return "hidden for privacy"
        value = " ".join(node.value.split())
        # A REFN, alias or privacy mark can hold any text, also a private one.
        plain = {"ASSO": POINTER_RE.pattern, "ALIA": POINTER_RE.pattern, "SEX": r"[A-Za-z]", "RESN": r"(?i:(?:(?:confidential|locked|privacy)(?:, ?|\Z))+)"}.get(node.tag, r"P-?[0-9]{1,6}")
        return value if re.fullmatch(plain, value) else "a text"

    def mark_changed(first: Node, second: Node) -> str:
        return f"{_record_label(old)}: a privacy mark changed (baseline line {first.line_no}, current line {second.line_no}). Check the new mark."

    def marks(record: Node) -> dict[str, list[Node]]:
        found = defaultdict(list)
        for n in record.children:
            if n.tag in {"SEX", "REFN", "RESN", "ASSO", "ALIA"}:
                found[n.tag].append(n)
        return found

    def key(node: Node) -> str:
        value = " ".join(node.value.split())
        return value if node.tag == "REFN" else value.casefold()

    found = []
    had, kept = marks(old), marks(new)
    for tag in ("SEX", "REFN", "RESN", "ASSO", "ALIA"):
        if tag not in had or tag not in kept:
            continue
        values = [set(map(key, side[tag])) for side in (had, kept)]
        if values[0] == values[1]:
            continue
        kinds = [defaultdict(dict), defaultdict(dict)]
        for side, other, groups in zip((had, kept), values[::-1], kinds):
            for n in side[tag]:
                # A sex that was unknown before is new, not replaced.
                if (value := key(n)) and value not in other and not (tag == "SEX" and value == "u"):
                    groups[_source_text(n, "TYPE").casefold()][value] = n
        for kind, before in kinds[0].items():
            if kind in kinds[1]:
                if tag == "RESN" and is_private():
                    found.append(mark_changed(next(iter(before.values())), next(iter(kinds[1][kind].values()))))
                    continue
                texts = [" and ".join(f"{show(n)} ({side} line {n.line_no})" for n in nodes.values()) for side, nodes in (("baseline", before), ("current", kinds[1][kind]))]
                found.append(f"{_record_label(old)}: {tag} {texts[0]} is now {texts[1]}. Check the new value against the source.")
    first = _living_flag(old)
    flags = first, first and _living_flag(new)
    if all(flags) and flags[0].value.strip().upper() != flags[1].value.strip().upper():
        texts = [f"{_flag_value(flag)} ({side} line {flag.line_no})" for side, flag in zip(("baseline", "current"), flags)]
        found.append(mark_changed(*flags) if is_private() else f"{_record_label(old)}: {flags[1].tag} {texts[0]} is now {texts[1]}. Check whether the person lives.")
    return found


def _replaced_notes(before: list[Node], after: list[Node], records: tuple[Node, Node], ids: tuple[dict[str, Node], dict[str, Node]]) -> list[str]:
    """Report each note whose text went while another text took its place. A reworded, moved or shortened note stays out."""
    def squash(node: Node) -> str:
        return "".join(flatten_conc(node).replace("@@", "@").split())

    def words(text: str) -> set[str]:
        return {word for word in _WORD_RE.findall(unicodedata.normalize("NFC", text).casefold()) if len(word) > 3}

    if [n.value for n in before] == [n.value for n in after] and not any(n.children for n in (*before, *after)):
        return []
    had, kept = ({text: n for n in nodes if (text := squash(n)) and not POINTER_RE.fullmatch(text)} for nodes in (before, after))
    left, right = ({text: n for text, n in side.items() if text not in other} for side, other in ((had, kept), (kept, had)))
    keys = sorted(left)
    for text in list(right):  # _cut_short reports a text of which only the beginning stays.
        at = bisect_left(keys, text)
        if at < len(keys) and keys[at].startswith(text):
            del left[keys.pop(at)], right[text]
    if not left or not right or len(left) > len(right):
        return []
    first, second = ({squash(note): note for n in record.walk() if n.tag in {"NOTE", "SNOTE", "TEXT"} for note in [by_xref.get(n.value.strip(), n)]} for record, by_xref in zip(records, ids))
    held = words(" ".join(flatten_conc(n) for text, n in second.items() if text not in first))
    # A note that was there before keeps the lost text only if it holds each word of it.
    unchanged = defaultdict(list)
    for text, n in second.items():
        for word in (has := words(flatten_conc(n))) if text in first else ():
            unchanged[word].append(has)
    gone = [(n, twin) for n, twin in zip(left.values(), right.values()) if (old := words(flatten_conc(n))) and len(old & held) * 5 < len(old)
            and not any(old <= has for has in min((unchanged.get(word, []) for word in old), key=len)[:50])]
    return [f"replaced by another text (baseline line {n.line_no}" + (f", current line {twin.line_no})" if len(left) == len(right) else ")") for n, twin in gone]


def _emptied_parts(before: list[Node], after: list[Node]) -> list[str]:
    """Pair the events of one kind and name the text and details that the surviving ones lost."""
    def dates(event: Node) -> tuple[str, ...]:
        return tuple(_plain_date(v) for v in event.values("DATE"))

    def words(node: Node) -> str:
        return _padded_words(" ".join(flatten_conc(n) for n in node.walk() if n.tag not in {"CONC", "CONT"}))

    def facts(event: Node) -> dict[str, list[tuple[str, int]]]:
        found = defaultdict(list)
        text = flatten_conc(event).strip()
        # Y only says that the event took place. A date says that too.
        if text and text.upper() != "Y":
            found["text"].append((_padded_words(text), event.line_no))
        for n in event.children:
            if n.tag in FACT_PARTS and words(n).strip() and not (event.tag == "NAME" and n.tag == "TYPE" and n.value.strip().casefold() == "birth"):
                found[n.tag].append((words(n), n.line_no))
        return found

    left, right, pairs, lost = list(before), list(after), [], []
    for key in (Node.fingerprint, lambda e: (dates(e), e.value.strip()) if dates(e) else None, lambda e: e.value.strip(), dates):
        waiting = defaultdict(list)
        for event in reversed(right):
            waiting[key(event)].append(event)
        unpaired, used = [], set()
        for event in left:
            if (found := key(event)) and waiting[found]:
                twin = waiting[found].pop()
                used.add(id(twin))
                if key is not Node.fingerprint:
                    pairs.append((event, twin))
            else:
                unpaired.append(event)
        left, right = unpaired, [event for event in right if id(event) not in used]
    # Without a date or value, two events of one kind cannot be told apart.
    pairs += zip(left, right) if len(left) == len(right) == 1 else ()
    if len(left) == len(right) > 1:
        had, kept = (Counter(part for event in events for part, items in facts(event).items() for _ in items) for events in (left, right))
        lost += [(left[0].line_no, part) for part in sorted(had - kept) for _ in range(had[part] - kept[part])]
    totals = [Counter((part, text) for event in events for part, items in facts(event).items() for text, _ in items) for events in (before, after)
              ] if pairs else []
    for event, twin in pairs:
        kept = facts(twin)
        whole = None
        for part, items in facts(event).items():
            if len(items) <= len(kept[part]):
                continue
            whole = whole or (words(event), words(twin))
            texts = {text for text, _ in kept[part]}
            gone = [(text, line) for text, line in items if text not in texts]
            # The text can move to another line of the same event, or to another event of the same kind.
            lost += [(line, f"{part} (baseline line {line})") for text, line in gone[:len(items) - len(kept[part])]
                     if whole[1].count(text) < whole[0].count(text) and totals[1][part, text] < totals[0][part, text]]
    return [item for _, item in sorted(lost)]


def _lost_qualifiers(before: list[Node], after: list[Node]) -> list[str]:
    """Report a date that reads as exact now and did not before."""
    if len(before) != 1 or len(after) != 1 or not after[0].value.strip() or "(" in after[0].value:
        return []
    code = _date_qualifier(before[0].value)
    if not code or _date_qualifier(after[0].value):
        return []
    return [f"DATE lost {code} (baseline line {before[0].line_no}, current line {after[0].line_no}). "
            "Check that the source gives the exact date."]


def _lost_link_marks(old: Node, new: Node) -> list[str]:
    """Name the adoption and status marks that a kept child link lost. No PEDI means birth, so a lost birth mark is no loss."""
    def marks(links: list[Node], tag: str) -> list[Node]:
        return [n for link in links for n in link.find(tag) if n.value.strip()]

    found = []
    for family in dict.fromkeys(old.values("FAMC")):
        before, after = ([link for link in r.find("FAMC") if link.value.strip() == family] for r in (old, new))
        for tag in ("PEDI", "STAT", "PHRASE") if after else ():
            had, kept = marks(before, tag), marks(after, tag)
            if lost := _lost([n for n in had if n.value.strip().casefold() != "birth"], kept):
                found += [f"{family} {tag}{place}" for place in lost]
            else:
                found += [f"{family} {tag} PHRASE{place}" for place in _lost(marks(had, "PHRASE"), marks(kept, "PHRASE"))]
    return found


def _removed_facts(old: Node, new: Node, before_ids: dict[str, Node], after_ids: dict[str, Node]) -> list[str]:
    """Name the events, details, notes, media, citations and custom tags that a record lost. Edited text is no loss."""
    def cited(nodes: list[Node]) -> dict[str, list[Node]]:
        found = defaultdict(list)
        for top in nodes:
            for n in top.walk():
                if n.tag == "SOUR":
                    found[v if POINTER_RE.fullmatch(v := n.value.strip()) else "in plain text"].append(n)
        return found

    def lost_citations(before: list[Node], after: list[Node]) -> list[str]:
        had, kept = cited(before), cited(after)
        found = []
        for source in sorted(had):
            found += [f"citation {source}{APART}{place}" for place in _lost(had[source], kept[source])]
            # A lost citation takes its own page and details with it.
            found += [f"citation {source} {item}" for item in _lost_citation_parts(had[source], kept[source], media)]
        return found

    def tops(record: Node) -> dict[str, list[Node]]:
        """Group the lines under a record. GEDCOM 7 writes a shared note as SNOTE."""
        found = defaultdict(list)
        for n in record.children:
            if personal and n.tag in MARK_TAGS and not n.value.strip() and not n.children:
                continue
            tag = "NOTE" if n.tag == "SNOTE" else n.tag
            if tag != "NOTE" and not detailed or flatten_conc(n).strip() or n.children:
                found[tag].append(n)
        return found

    def nested(nodes: list[Node]) -> dict[str, list[Node]]:
        found = defaultdict(list)
        for top in nodes:
            for n in top.children:
                if n.tag in {"NOTE", "SNOTE"} and flatten_conc(n).strip():
                    found["NOTE"].append(n)
                if n.tag in {"ASSO", "RESN"} and n.value.strip():
                    found[n.tag].append(n)
            for n in top.walk():
                if n is not top and n.tag.startswith("_"):
                    found[n.tag].append(n)
        return found

    def lost_details(before: list[Node], after: list[Node], place: str) -> list[str]:
        """Name the call numbers, offices, periods and media types that a kept part of a source record lost."""
        found = []
        for tag in ("CALN", "MEDI", "AGNC", "EVEN", "DATE", "PLAC"):
            had, kept = ([n for top in tops for n in top.find(tag) if flatten_conc(n).strip()] for tops in (before, after))
            found += [f"{place} {tag}{line}" for line in _lost(had, kept)]
            if had and len(had) <= len(kept):
                found += lost_details(had, kept, f"{place} {tag}")
        return found

    def lost_roles(before: list[Node], after: list[Node]) -> list[str]:
        """Pair the kept associates by pointer and name each role or phrase that went. A role in another form, such as RELA text in a PHRASE, is no loss."""
        def text(node: Node) -> str:
            return " ".join(flatten_conc(node).casefold().split())

        def parts(link: Node) -> tuple[list[Node], list[Node]]:
            roles = [n for n in link.children if n.tag in {"RELA", "ROLE"} and text(n)]
            return roles, [p for n in (link, *roles) for p in n.find("PHRASE") if text(p)]

        def said(link: Node) -> frozenset[str]:
            return frozenset(text(n) for nodes in parts(link) for n in nodes)

        def unpaired(nodes: list[Node], others: list[Node]) -> dict[str, list[Node]]:
            """Group by pointer the associates without an equal one on the other side."""
            equal = Counter((n.value.strip(), said(n)) for n in others)
            left = defaultdict(list)
            for n in nodes:
                what = n.value.strip(), said(n)
                equal[what] -= 1
                if equal[what] < 0 and what[0]:
                    left[what[0]].append(n)
            return left

        found = []
        twins = unpaired(after, before)
        for value, links in unpaired(before, after).items():
            for link, twin in zip(links, twins.get(value, [])):
                (roles, phrases), (kept_roles, kept_phrases), kept = parts(link), parts(twin), said(twin)
                # ROLE OTHER alone names no role.
                gone = [n for n in roles if text(n) not in kept] if not kept_roles or kept <= {"other"} and not phrases else []
                under = {id(p) for n in gone for p in n.find("PHRASE")}
                if len(phrases) > len(kept_phrases):
                    gone += [p for p in phrases if id(p) not in under and text(p) not in kept]
                shown = value if POINTER_RE.fullmatch(value) else "in plain text"
                found += [f"ASSO {shown} {n.tag} (baseline line {n.line_no})" for n in sorted(gone, key=lambda n: n.line_no)]
        return found

    label = _record_label(old)
    detailed = old.tag in {"SOUR", "REPO"}
    personal = old.tag in {"INDI", "FAM"}
    removed = []
    had_media, kept_media = (Counter(_media_files(n, ids) or n.value.strip() for n in record.walk() if n.tag == "OBJE")
                             for record, ids in ((old, before_ids), (new, after_ids)))
    # A picture that moved from the person to an event is still there.
    media = (before_ids, after_ids, {key for key, count in had_media.items() if key and kept_media[key] >= count})
    if old.tag in {"NOTE", "SNOTE"}:
        removed = [f"{label}: NOTE {item}" for item in _cut_short([old], [new])]
        if flatten_conc(old).strip() and not flatten_conc(new).strip():
            removed = [f"{label}: NOTE cut short (baseline line {old.line_no}, current line {new.line_no})"]
        removed += [f"{label}: NOTE {item}" for item in _replaced_notes([old], [new], (old, new), (before_ids, after_ids))] if not removed else []
    kept_tops = tops(new)
    for tag, before in sorted(tops(old).items()):
        if tag in {"SOUR", "CHAN"}:
            continue
        after = kept_tops[tag]
        if detailed:
            removed += [f"{label}: {tag}"] * (len(before) - len(after))
            removed += [f"{label}: {item}" for item in lost_details(before, after, tag)] if tag in {"REPO", "DATA"} and len(before) <= len(after) else []
        elif tag == "NOTE" or tag.startswith("_") or (personal and tag in CITEABLE_TAGS | MARK_TAGS | OTHER_LOST_TAGS):
            removed += [f"{label}: {tag}{place}" for place in _lost(before, after)]
        elif tag == "OBJE":
            removed += [f"{label}: {item}" for item in _lost_media(before, after, media)]
        if tag == "NOTE" or (detailed and tag == "TEXT"):
            removed += [f"{label}: {tag} {item}" for item in _cut_short(before, after)]
        if after and personal:
            links = [events if tag == "ASSO" else [n for event in events for n in event.find("ASSO")] for events in (before, after)]
            removed += [f"{label}: {item}" if tag == "ASSO" else f"{label}: {tag} {item}" for item in (lost_roles(*links) if all(links) else [])]
        if after:
            notes = nested(before)["NOTE"], nested(after)["NOTE"]
            removed += [f"{label}: {tag} NOTE {item}" for item in (_cut_short(*notes) + _replaced_notes(*notes, (old, new), (before_ids, after_ids)) if notes[0] else [])]
        if tag == "NOTE":
            removed += [f"{label}: {tag} {item}" for item in _replaced_notes(before, after, (old, new), (before_ids, after_ids))]
        if after and personal and tag in CITEABLE_TAGS:
            removed += [f"{label}: {tag} {item}" for item in _emptied_parts(before, after)]
        if len(before) <= len(after):
            for part in ("DATE", "PLAC", "AGE", "CAUS") if personal and tag in CITEABLE_TAGS else ():
                parts = [[n for event in events for n in event.find(part) if n.value.strip()] for events in (before, after)]
                removed += [f"{label}: {tag} {part}{APART}{place}" for place in _lost(*parts)]
            for role in ("HUSB", "WIFE") if old.tag == "FAM" and tag in CITEABLE_TAGS else ():
                ages = [[n for event in events for side in event.find(role) for n in side.find("AGE") if n.value.strip()] for events in (before, after)]
                removed += [f"{label}: {tag} {role} AGE{place}" for place in _lost(*ages)]
            inner = nested(after)
            for part, nodes in sorted(nested(before).items()):
                removed += [f"{label}: {tag} {part}{place}" for place in _lost(nodes, inner[part])]
            if personal:
                removed += [f"{label}: {tag} {item}" for item in _lost_media(
                    *([n for top in nodes for n in top.find("OBJE") if n.value.strip() or n.children] for nodes in (before, after)), media)]
        if personal and tag in CITEABLE_TAGS and len(before) == len(after) == 1:
            removed += [f"{label}: {tag} {item}" for item in _lost_qualifiers(before[0].find("DATE"), after[0].find("DATE"))]
        if after:
            removed += [f"{label}: {tag} {item}" for item in lost_citations(before, after)]
    if old.tag == "INDI":
        removed += [f"{label}: FAMC {item}" for item in _lost_link_marks(old, new)]
    return removed + [f"{label}: record {item}" for item in lost_citations(old.find("SOUR"), new.find("SOUR"))]


def _count_lost_stamps(facts: list[str]) -> tuple[list[str], dict[str, int]]:
    """Move the program IDs and time stamps that over three records lost to one line per tag at the end. Return the number of records per tag too."""
    lost = defaultdict(list)
    for fact in facts:
        if match := LOST_STAMP_RE.match(fact):
            lost[match[2]].append(match)
    dropped = {tag: count for tag, found in sorted(lost.items()) if (count := len({match[1] for match in found})) > 3}
    kept = [fact for fact in facts if not dropped or not (match := LOST_STAMP_RE.match(fact)) or match[2] not in dropped]
    for tag, count in dropped.items():
        first = next((f", first at baseline line {match[3]}" for match in lost[tag] if match[3]), "")
        kept.append(f"The export dropped {tag} in {count} records ({len(lost[tag])} lines{first}). The tag holds an ID or a time stamp of a program.")
    return kept, dropped


def _lost_links(old: Node, new: Node, before: dict[str, Node], after: dict[str, Node]) -> list[str]:
    """Name the family links that a person or family lost, and the families that the person joined."""
    def links(record: Node) -> dict[tuple[str, str], list[Node]]:
        found = defaultdict(list)
        for n in record.children:
            if n.tag in tags:
                found[n.tag, n.value.strip()].append(n)
        return found

    tags = {"INDI": ("FAMC", "FAMS"), "FAM": ("HUSB", "WIFE", "CHIL")}.get(old.tag, ())
    had, kept = links(old), links(new)
    found = []
    for (tag, target), nodes in had.items():
        gone = len(nodes) - len(kept[tag, target])
        if gone <= 0:
            continue
        back = tag if old.tag == "INDI" else "FAMC" if tag == "CHIL" else "FAMS"
        person = old.xref if old.tag == "INDI" else target
        joined = sorted(set(after[person].values(back)) - set(before[person].values(back))
                        ) if person in before and person in after else []
        now = f". Now {back} {', '.join(joined)}" if joined else ""
        found += [f"{_record_label(old)}: {tag} {target} (baseline line {n.line_no}){now}" for n in nodes[-gone:]]
    return found


def _same_events(old: Node, new: Node, tag: str) -> tuple[list[tuple[Node, Node]], list[Node]]:
    """Pair the events of one kind in two versions of a record. Return the pairs and the events that are new."""
    def dates(event: Node) -> tuple:
        return tuple(map(_plain_date, event.values("DATE")))

    def places(event: Node) -> tuple:
        return tuple(map(_place_parts, event.values("PLAC")))

    def text(event: Node) -> tuple[str, str]:
        if id(event) not in texts:
            texts[id(event)] = tuple(" ".join(unicodedata.normalize("NFC", v).casefold().split()) for v in (flatten_conc(event), _source_text(event, "TYPE")))
        return texts[id(event)]

    texts = {}
    left, right, pairs = old.find(tag), new.find(tag), []
    # The surest match comes first, so a new event cannot take the partner of an old one.
    for key in (Node.fingerprint, lambda e: (dates(e), places(e), text(e)), lambda e: any(text(e)) and (dates(e), text(e)), lambda e: dates(e) and (dates(e), places(e)), dates,
                lambda e: any(text(e)) and text(e), places):
        if not right or len(left) == len(right) == 1 and key is not Node.fingerprint:
            break
        waiting = defaultdict(list)
        for event in reversed(right):
            waiting[key(event)].append(event)
        rest, used = [], set()
        for event in left:
            if (k := key(event)) and waiting[k]:
                twin = waiting[k].pop()
                used.add(id(twin))
                pairs.append((event, twin))
            else:
                rest.append(event)
        left, right = rest, [event for event in right if id(event) not in used]
    if len(left) == len(right) == 1:
        pairs.append((left[0], right[0]))
        right = []
    return pairs, right


def _added_notes(old: Node, new: Node) -> list[str]:
    """Name each note, picture and associate that a record gained, and of each note that grew. Another split into CONC lines is no change."""
    def squash(node: Node) -> str:
        return "".join(unicodedata.normalize("NFC", flatten_conc(node)).split())

    def key(node: Node) -> str:
        if node.tag == "ASSO":
            return " ".join((node.value.strip(), *node.values("RELA"))).casefold()
        if node.tag == "OBJE":
            return node.value.strip() or " ".join(node.values("FILE")) or str(node.fingerprint())
        return squash(node)

    found = []
    for tags in (("NOTE", "SNOTE"), ("OBJE",), ("ASSO",)):
        after = [n for n in new.children if n.tag in tags and (n.value.strip() or n.children)]
        if not after:
            continue
        before = [n for n in old.children if n.tag in tags]
        had, kept = Counter(map(key, before)), Counter(map(key, after))
        left, right = [], []
        for nodes, other, rest in ((before, kept, left), (after, had, right)):
            same = Counter(other)
            for n in nodes:
                if same[key(n)]:
                    same[key(n)] -= 1
                elif key(n):
                    rest.append((key(n), n))
        if left and right and tags[0] == "NOTE":
            texts = sorted((text, n.line_no) for text, n in right)
            used = set()
            # The longest old text chooses first.
            for at, (text, _) in reversed(list(enumerate(left := sorted(left, key=lambda item: item[0])))):
                start = bisect_left(texts, (text, 0))
                line = next((line for longer, line in texts[start:start + 50] if longer.startswith(text) and line not in used), None)
                if line and not POINTER_RE.fullmatch(text):
                    used.add(line)
                    del left[at]
            found += [(line, "NOTE text") for line in used]
            right = [(text, n) for text, n in right if n.line_no not in used]
        # An edited line takes the place of an old one, so only the others are new.
        found += [(n.line_no, tags[0]) for _, n in right[len(left):]]
    return [f"{_record_label(old)}: {what} added (current line {line}). Check it against its source." for line, what in sorted(found)]


def _added_facts(old: Node, new: Node, tell: Callable[[Node, str], str]) -> list[tuple[str, str]]:
    """Name each event that a record gained, and each first date or place of an event that was there before. A replaced value has its own list.

    The second text of each pair gives the fact itself. Tell returns the words after the tag, with the cited page, or an empty text if the list must hide them.
    """
    def gives(event: Node, part: str) -> list[Node]:
        return [n for n in event.find(part) if not _is_missing(flatten_conc(n))]

    found = []
    for tag in dict.fromkeys(n.tag for n in new.children if n.tag in CITEABLE_TAGS):
        pairs, right = _same_events(old, new, tag)
        found += [(n.line_no, tag, tell(n, "")) for n in right if not _states_nothing(n) and (flatten_conc(n).strip() or n.children)]
        found += [(first.line_no, f"{tag} {part}", tell(twin, part)) for event, twin in pairs for part in ("DATE", "PLAC") if not gives(event, part) for first in gives(twin, part)[:1]]
    if (flag := _living_flag(new)) and not _living_flag(old):
        found.append((flag.line_no, "a privacy mark" if _is_marked(old) or _is_marked(new) else f"{flag.tag} {_flag_value(flag)}", ""))
    return [(f"{_record_label(old)}: {what} added (current line {line}). Check it against its source.", f"{_record_label(old)}: {what}{value or ' added'} (current line {line})")
            for line, what, value in sorted(found)]


def _same_fact(old: Node, new: Node) -> bool:
    """Tell whether two events of one kind have the same value and TYPE, and whether the new date of an event that can occur twice fits the old one."""
    def text(event: Node) -> list[list[str]]:
        found = [unicodedata.normalize("NFC", v).casefold().replace("/", " ").split() for v in (flatten_conc(event), _source_text(event, "TYPE"))]
        return [[] if words == ["y"] else words for words in found]

    if text(old) != text(new):
        return False
    first, second = ([_plain_date(v) for v in event.values("DATE") if v.strip()] for event in (old, new))
    if old.tag not in OTHER_DATED_TAGS or not first or first == second:
        return True
    limits = [read(days[0]) if len(days) == 1 else None for read, days in ((_wide_bounds, first), (_date_bounds, second))]
    return bool(all(limits) and limits[0][0] <= limits[1][0] and limits[1][1] <= limits[0][1])


def _old_uncited(lines: list[int], old: dict[str, Node], new: dict[str, Node], edited: list[str]) -> dict[int, tuple[Node | None, Node, str]]:
    """Return the uncited facts and child links that the old file held too: the line of each, with the old and the new node and the record. A new date, or a lost citation, makes no new fact.

    A child link that the old file held only on the side of the family has no old node.
    """
    wanted, held = set(lines), {}
    for x in edited:
        before, after = old[x], new[x]
        for tag in dict.fromkeys(n.tag for n in after.children if n.line_no in wanted):
            if tag == "FAMC":
                links = {link.value.strip(): link for link in before.find(tag)}
                held.update((n.line_no, (links.get(n.value.strip()), n, x)) for n in after.find(tag)
                            if n.value.strip() in links or (family := old.get(n.value.strip())) and x in family.values("CHIL"))
            else:
                one, two = before.find(tag), after.find(tag)
                held.update((twin.line_no, (event, twin, x)) for event, twin in ([(one[0], two[0])] if len(one) == len(two) == 1 else _same_events(before, after, tag)[0] if one else ())
                            if tag not in {"EVEN", "FACT"} or _source_text(event, "TYPE").casefold().split() == _source_text(twin, "TYPE").casefold().split())
    return held


def _one_case(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def _same_value(first: Node, second: Node) -> bool:
    """Tell whether the values of two events differ only in case and spaces. DEAT Y with a date says no more than DEAT with a date."""
    one, two = (_one_case(flatten_conc(n)) for n in (first, second))
    dated = bool(second.find("DATE") or second.find("PLAC"))
    return one == two or dated and (one == "y" and not two or two == "y" and not one and bool(first.find("DATE") or first.find("PLAC")))


PLAIN_VALUE_TAGS = {"RESI", "EVEN", "NCHI", "NMR", "CAST", "DSCR", "IDNO", "SSN", "PROP"}


def _changed_uncited_values(old: Node, new: Node, bare: set[int], told: set[int]) -> list[str]:
    """Name each uncited fact with another value that no other list gives. Bare holds the lines of the uncited facts, and told the lines in other lists. The values stay out, because they can be private."""
    found = []
    for tag in dict.fromkeys(n.tag for n in new.children if n.line_no in bare and n.line_no not in told and n.tag != "NAME"):
        found += [(twin.line_no, f"{_record_label(old)}: {tag} has another value (baseline line {event.line_no}, current line {twin.line_no}). Check the source, and keep both if both are true.")
                  for event, twin in _same_events(old, new, tag)[0] if twin.line_no in bare and twin.line_no not in told and flatten_conc(twin).strip() and not _same_value(event, twin)]
    return [item for _, item in sorted(found)]


def _changed_cited_values(old: Node, new: Node, told: set[int], removed: set[int]) -> list[str]:
    """Name each cited home, custom event, count or other plain fact with another value. Told holds the current lines, and removed the baseline lines, in other lists. _replaced_facts reads occupations, titles and facts of their kind."""
    found = []
    for tag in dict.fromkeys(n.tag for n in new.children if n.tag in PLAIN_VALUE_TAGS and n.line_no not in told):
        found += [(twin.line_no, f"{_record_label(old)}: {tag} has another value (baseline line {event.line_no}, current line {twin.line_no}). Check the source, and keep both if both are true.")
                  for event, twin in _same_events(old, new, tag)[0] if twin.line_no not in told and event.line_no not in removed
                  and flatten_conc(event).strip() and flatten_conc(twin).strip() and not _same_value(event, twin)]
    return [item for _, item in sorted(found)]


def _edited_uncited(held: dict[int, tuple[Node | None, Node, str]], lines: list[int], old: dict, before: dict[str, Node], after: dict[str, Node], named: set[int], added: set[int]) -> tuple[list[int], set[int]]:
    """Return the lines of the old uncited facts whose edit needs no line here, and the lines whose text changed without a line in another list.

    Named holds the baseline lines that other lists print, and added the current lines.
    A fact that lost its citation stays new, unless the edit hid the person. So does a fact that gained or lost a claim which no other list prints.
    """
    bare = old["_birth_names"].union(old["uncited_assertion_lines"])

    def same_value(first: Node, second: Node) -> bool:
        if first.line_no in named or first.tag == "NAME" and second.line_no in added:
            return True
        if first.tag == "NAME":
            had, has = (_known_words(n) for n in (first, second))
            return _holds_name(has, had) and _holds_name(had, [w for w in has if w not in HIDDEN_NAMES])
        return _same_value(first, second)

    def same(first: Node, second: Node) -> bool:
        if not same_value(first, second) or _one_case(_source_text(first, "TYPE")) != _one_case(_source_text(second, "TYPE")):
            return False
        for part, form in (("DATE", _plain_date), ("PLAC", _place_parts)):
            had, has = ([(n.line_no, form(flatten_conc(n))) for n in event.find(part) if not _is_missing(flatten_conc(n))] for event in (first, second))
            if {text for _, text in had} != {text for _, text in has} and not (had and all(line in named for line, _ in had) or not had and len(has) == 1 and has[0][0] in added):
                return False
        return True

    hidden: dict[str, bool] = {}

    def hid(x: str) -> bool:
        if x not in hidden:
            hidden[x] = any(person.xref in before and _hides_old_name(before[person.xref], person) for person in _people_of(after[x], after))
        return hidden[x]

    edited = {line for line in lines if line in held and held[line][0] is not None and not same(*held[line][:2])}
    return [line for line in lines if line in held and line not in edited and (hid(held[line][2]) or held[line][0] is not None and held[line][0].line_no in bare)], edited


def _newly_cited(old: dict, new: dict, edited: list[tuple[Node, Node]]) -> list[str]:
    """Name each fact that had no usable citation before and has one now."""
    bare, still_bare = (report["_birth_names"].union(report["uncited_assertion_lines"]) for report in (old, new))
    found = []
    for before, after in edited:
        tags = {n.tag for n in before.children if n.line_no in bare}
        for tag in dict.fromkeys(n.tag for n in after.children if n.tag in tags):
            pairs, _ = _same_events(before, after, tag)
            found += [(twin.line_no, f"{_record_label(after)}: {tag} now has a citation (current line {twin.line_no})") for event, twin in pairs
                      if event.line_no in bare and twin.line_no not in still_bare and twin.find("SOUR") and _same_fact(event, twin)]
    return [item for _, item in sorted(found)]


def _further_cited(old: dict, new: dict, before_ids: dict[str, Node], after_ids: dict[str, Node], edited: list[tuple[Node, Node]]) -> list[str]:
    """Name each fact that had a usable citation and now cites one more source. Another page, an edited text or a citation from elsewhere in the record is no further source."""
    def usable(nodes: Iterable[Node], report: dict, ids: dict[str, Node], others: dict[str, Node]) -> list[tuple[str, int]]:
        found = []
        for n in nodes:
            if n.tag == "SOUR" and _has_source(n, ids, _is_gedcom7(report["gedcom_version"]), set()):
                value = " ".join(flatten_conc(n).split())
                # A program can give a source another ID.
                title = _source_text(ids[value], "TITL") if value in ids and value not in others else ""
                found.append((title.casefold() or value.casefold(), n.line_no))
        return found

    bare = set(old["uncited_assertion_lines"])
    sides = (old, before_ids, after_ids), (new, after_ids, before_ids)
    found = []
    for records in edited:
        tags = {n.tag for n in records[0].children if n.tag in CITEABLE_TAGS and n.line_no not in bare and n.find("SOUR")}
        counts = None
        for tag in dict.fromkeys(n.tag for n in records[1].children if n.tag in tags):
            for event, twin in _same_events(*records, tag)[0]:
                had, kept = (dict(reversed(usable(top.find("SOUR"), *side))) for top, side in zip((event, twin), sides))
                if len(kept) <= len(had) or had.keys().isdisjoint(kept) or not _same_fact(event, twin):
                    continue
                counts = counts or [Counter(key for key, _ in usable(record.walk(), *side)) for record, side in zip(records, sides)]
                if fresh := [line for key, line in kept.items() if key not in had and counts[1][key] > counts[0][key]]:
                    found.append((min(fresh), f"{_record_label(records[1])}: {tag} has a further citation (current line {min(fresh)})"))
    return [item for _, item in sorted(found)]


def _left_review(old: dict, new: dict, before: dict[str, Node], after: dict[str, Node], edited: list[str]) -> list[str]:
    """Name each person whom an edit took off the privacy review, with the line that did it. An old event of an undated person needs no second look."""
    first_year = int(new["privacy_cutoff"][:4])
    found = []
    for x in edited:
        was_living = x in old["_living"]
        if not was_living and x not in old["_unassessed"] or x in new["_living"] or x in new["_unassessed"]:
            continue
        person = after[x]
        if not was_living and (x in new["_historic"] or not _has_recent_event(person, first_year) and _old_event(person, first_year)):
            continue
        had = {event.fingerprint() for event in before[x].children}
        fresh = [event for event in person.children if event.fingerprint() not in had]
        end = next((event for event in fresh if event.tag in {"DEAT", "BURI", "CREM"} and _affirms_death(event)), None)
        birth = next((event for event in fresh if event.tag in {"BIRT", "CHR", "BAPM"}), None)
        event, why = (end, f"{end.tag} now tells of a death. Check that a record gives the death") if end else (
            birth, f"{birth.tag} has another date. Check that a record gives the date") if birth else (person, "a line of the record changed or went. Check the change")
        # The new file decides, because the old one held this person for review.
        name = "" if new["_hides_name"](person) or _is_marked(before[x]) or _is_marked(person) else _plain_name(person)
        found.append(_told(f"{f'{x} {name}'.rstrip()} (current line {event.line_no}): no longer under privacy review, because {why}.", None, event.line_no))
    return found


CHILD_WORDS = {"birth": "a child", "adoptive": "an adopted child", "foster": "a foster child", "step": "a stepchild", "guardian": "a ward"}


def _new_family_links(before: dict[str, Node], after: dict[str, Node], edited: list[str], hides: Callable[..., bool], closed: Callable[[Node], bool]) -> list[str]:
    """Name the parents and partners whom a person of the tree did not have before, one line for each new member of a family. A line between two added people stays out."""
    def links(record: Node | None) -> set[str]:
        return {n.fingerprint() for n in record.children if n.tag in {"HUSB", "WIFE", "CHIL", "FAMC", "FAMS"} or n.tag == "ADOP" and n.find("FAMC")} if record else set()

    touched = [x for x in edited if after[x].tag in {"INDI", "FAM"} and links(after[x]) != links(before.get(x))]
    families = dict.fromkeys(f for x in touched for f in ([x] if after[x].tag == "FAM" else [v.strip() for n in after[x].children if n.tag in {"FAMC", "FAMS", "ADOP"}
                                                                                             for v in ([n.value] if n.tag != "ADOP" else n.values("FAMC"))]) if f in after)
    if not families:
        return []
    was, now = FamilyLinks(before), FamilyLinks(after)
    known: dict[str, set[str]] = {}

    def partners(x: str) -> set[str]:
        """Return the people who shared a family with a person in the old file."""
        if x not in known:
            known[x] = {y for family in was.unions.get(x, ()) for y in was.spouses[family]}
        return known[x]

    found = []
    for family in sorted(families, key=lambda f: after[f].line_no):
        spouses, children = now.spouses.get(family, {}), now.children.get(family, {})
        whole = closed(after[family])
        joined = [x for x in spouses if x not in was.spouses.get(family, ())]
        # The line of a new parent names the children who were in the family before.
        gained: dict[str, list[str]] = defaultdict(list)

        def tell(x: str, links: list[Node], parts: list[tuple[str, list[str]]], advice: str) -> None:
            people = [x, *(y for _, ys in parts for y in ys)]
            if not any(y in before for y in people):
                return
            secret = whole or any(side.is_secret(family, *people) for side in (was, now)) or any(
                y in children and y in side and _hides_adoption(side[y]) for side in (before, after) for y in people)

            def shown(y: str) -> str:
                return f"{y} (name hidden for privacy)" if secret or hides(after[y]) else _shown_text(name_of(after[y]), "name") or y

            named = []
            for word, ys in parts:
                names = [*map(shown, ys[:8]), *([f"{len(ys) - 8} more"] if len(ys) > 8 else [])]
                named.append(f"{word} of {', '.join(names[:-1])}{' and ' * (len(names) > 1)}{names[-1]}")
            line = min(links, key=lambda n: n.tag not in {"CHIL", "HUSB", "WIFE"}).line_no
            found.append(_told(f"{x} in {family} (current line {line}): {shown(x)} is now {' and '.join(named)}. {advice}", None, line, x, family, *(y for _, ys in parts for y in ys[:8])))

        for x, nodes in children.items():
            had = {tie.parent for tie in was.parents(x)} if x in before and before[x].tag == "INDI" else set()
            ties = sorted((tie for tie in now.parents(x) if tie.family == family and tie.parent not in had), key=lambda tie: all(n.tag != "HUSB" for n in spouses[tie.parent]))
            if x in was.children.get(family, ()) and all(tie.parent in joined for tie in ties):
                for tie in ties:
                    gained[tie.parent].append(x)
                continue
            kinds: dict[str, list[str]] = defaultdict(list)
            for tie in ties:
                kinds[CHILD_WORDS.get(tie.kind, "a child, by a link of another or unclear kind,")].append(tie.parent)
            if ties:
                tell(x, nodes, list(kinds.items()), "Check that a source names the parents.")
        for at, x in enumerate(joined):
            others = [y for y in spouses if y != x and y not in joined[:at] and y not in partners(x)]
            parts = [(word, ys) for word, ys in (("a partner", others), ("a parent", gained[x])) if ys]
            if parts:
                tell(x, spouses[x], parts, "Check that a source names the couple and the children." if gained[x] else "Check that a source names the couple.")
    return found


def _comparison_limits(old: dict, new: dict) -> list[str]:
    """Say which records and lines the comparison cannot judge. A record without an ID has no counterpart."""
    found = []
    sides = [(side, [r for r in report["_roots"] if r.tag in RECORD_TAGS])
             for side, report in (("baseline", old), ("current", new))]
    if any(not r.xref for _, records in sides for r in records):
        for side, records in sides:
            unnamed = [r for r in records if not r.xref]
            item = f"{side}: compared {len(records) - len(unnamed)} of {len(records)} records by ID"
            if unnamed:
                counts = ", ".join(f"{count} {tag}" for tag, count in sorted(Counter(r.tag for r in unnamed).items()))
                item += f". No ID: {counts}, first at line {unnamed[0].line_no}. Compare them by hand"
            found.append(item + ".")
    for side, report in (("baseline", old), ("current", new)):
        if bad := report["_invalid_lines"]:
            found.append(f"{side}: {len(bad)} line(s) hold bytes that are not UTF-8, first at line {bad[0]}. "
                         "Changes there can stay hidden. Restore the text first.")
    heads = [next((r for r in report["_roots"] if r.tag == "HEAD"), None) for report in (old, new)]
    dates = [" ".join(head.values("DATE")[0].upper().split()) if head and head.values("DATE") else "" for head in heads]
    first, last = map(_date_bounds, dates)
    if first and last and first[0] > last[1]:
        found.append(f"The baseline has the later export date in HEAD ({dates[0]}, current file {dates[1]}), so the two files may be swapped. "
                     "Check the order of the files in your command.")
    if old["_unread_charset"] != new["_unread_charset"]:
        found += [f"{side}: CHAR gives {report['_unread_charset']}, so names can show wrong letters and unedited records can count "
                  "as changed. Export the file again as UTF-8, then compare."
                  for side, report in (("baseline", old), ("current", new)) if report["_unread_charset"]]
    return found


def _header_changes(old: dict, new: dict) -> list[str]:
    """Name a changed GEDCOM version or character set. GEDCOM 7 has no CHAR line, because it is always UTF-8."""
    def charset(report: dict) -> str:
        name = (report["head_char"] or ("UTF-8" if _is_gedcom7(report["gedcom_version"]) else "none")).upper()
        return "UTF-8" if name == "UTF8" else name

    found = []
    if old["gedcom_version"] != new["gedcom_version"]:
        found.append(f"GEDCOM version: baseline {old['gedcom_version'] or 'none'}, current {new['gedcom_version'] or 'none'}. "
                     "Check that the program converted the records too.")
    if charset(old) != charset(new):
        found.append(f"Character set: baseline {charset(old)}, current {charset(new)}. Check names with special letters.")
    return found


def _renumbered(old: dict, new: dict) -> list[str]:
    """Warn that no person kept an ID, or that many IDs moved to other people, although the same names are in both files."""
    ids, names = ([{r.xref for r in report["_roots"] if r.tag == "INDI" and r.xref} for report in (old, new)],
                  [{name for r in report["_roots"] if r.tag == "INDI" for v in r.values("NAME") if (name := _full_name(v))} for report in (old, new)])
    shared = len(names[0] & names[1])
    kept = ids[0] & ids[1]
    if kept and shared:
        first, last = ({r.xref: r for r in report["_roots"] if r.tag == "INDI" and r.xref in kept} for report in (old, new))
        moved = sum(_names_differ(first[x], last[x]) and any(_full_name(v) in names[1] for v in first[x].values("NAME")) for x in kept)
        if moved >= 3 and moved * 3 > len(kept):
            return [f"{moved} of {len(kept)} person IDs in both files now carry another name, and the old name stands under another ID. The program "
                    "probably renumbered the tree, so the lists by ID are unreliable. Export again with the old IDs, or compare the people by name."]
    if not all(ids) or kept or not shared:
        return []
    return [f"No person ID of the baseline is in the current file, but {shared} {'name is' if shared == 1 else 'names are'} in both. The program "
            "probably renumbered the tree, so the lists by ID are unreliable. Export again with the old IDs, or compare the people by name."]


def _lost_sources(removed: list[Node], old: dict[str, Node], new: dict) -> list[str]:
    """Name the citations of removed people and families whose source and page no record in the new file holds."""
    def keys(citation: Node, by_xref: dict[str, Node]) -> list[tuple[str, str]]:
        value = " ".join(flatten_conc(citation).split()).casefold()
        source = by_xref.get(citation.value.strip())
        title = _source_text(source, "TITL").casefold() if source else ""
        page = _source_text(citation, "PAGE").casefold()
        return [(name, page) for name in (value, title) if name]

    if not removed:
        return []
    by_xref = {r.xref: r for r in new["_roots"] if r.xref}
    held = {key for r in new["_roots"] for n in r.walk() if n.tag == "SOUR" and n.level for key in keys(n, by_xref)}
    found = []
    for record in removed:
        for top in record.children:
            for n in top.walk():
                if n.tag == "SOUR" and (named := keys(n, old)) and held.isdisjoint(named):
                    source = n.value.strip() if POINTER_RE.fullmatch(n.value.strip()) else "in plain text"
                    found.append(f"{_record_label(record)}: {'record' if n is top else top.tag} citation {source} (baseline line {n.line_no})")
    return found


def _lost_with_records(removed: list[Node], old: dict[str, Node], new: dict[str, Node], lost_sources: list[str]) -> list[str]:
    """Name the facts, notes, media, IDs and associates of removed people and families that no kept record holds. An event whose source is in lost_sources stays out.

    An event can stand on the record of the same couple, or of a person whose name or birth agrees. "Farmer" on another person is another fact, also with a shared
    census day or birthday. A note, a file or an ID can stand on any record. The items give no name, because the removed person can be private.
    """
    def squash(node: Node, ids: dict[str, Node]) -> str:
        return "".join(flatten_conc(ids.get(node.value.strip(), node)).replace("@@", "@").split()).casefold()

    def names(record: Node, ids: dict[str, Node]) -> list[tuple]:
        if record.tag == "INDI":
            return [key for v in record.values("NAME") if (key := _name_key(v))]
        couple = [key for tag in ("HUSB", "WIFE") for x in record.values(tag) if x in ids and ids[x].tag == "INDI" for key in names(ids[x], ids)[:1]] if record.tag == "FAM" else []
        return [("couple", *sorted(couple))] if couple else []

    def takers(record: Node) -> set[str]:
        """Return the records that a family or person of the removed record links to now and did not before."""
        tags, back = (("FAMC", "FAMS"), ("HUSB", "WIFE", "CHIL")) if record.tag == "INDI" else (("HUSB", "WIFE", "CHIL"), ("FAMC", "FAMS"))
        shared = [x for tag in tags for x in record.values(tag) if x in old and x in new]
        taken = {y for x in shared for tag in back for y in new[x].values(tag)} - {y for x in shared for tag in back for y in old[x].values(tag)}
        return {x for x in taken if x in new and new[x].tag == record.tag}

    def words(person: Node, given: bool = False) -> set[str]:
        """Return the words of the names, or those outside the slashes of the surname."""
        texts = [re.sub(r"/[^/]*/?", " ", v) if given else v for v in person.values("NAME")]
        return {_word_key(w) for text in texts for w in _WORD_RE.findall(unicodedata.normalize("NFC", text).casefold())
                if len(w) > 1 and w not in NAME_PARTICLES | HIDDEN_NAMES | UNKNOWN_NAMES}

    def life(person: Node) -> tuple[set[str], tuple[date, date, int] | None]:
        return {v.strip().upper() for v in person.values("SEX")} & {"M", "F"}, _event_bounds(person, "BIRT")

    def conflict(first: tuple, second: tuple) -> bool:
        """Tell whether the sex or a birth over ten years apart shows two people, such as a father and a son of one name."""
        (sex, birth), (other_sex, other) = first, second
        return bool(sex and other_sex and sex.isdisjoint(other_sex) or birth and other and max((other[0] - birth[1]).days, (birth[0] - other[1]).days) > 3653)

    def date_of(event: Node) -> str:
        return " AND ".join(_plain_date(v) for v in event.values("DATE") if not _is_missing(v))

    def dates(event: Node, kept: bool) -> set[str]:
        """Return the forms of a date that match. A kept full date also holds its year, and ABT 1850 is no news beside 1850."""
        date_text = date_of(event)
        forms = {date_text}
        if kept:
            forms.add("")
            if match := GREGORIAN_DATE_RE.fullmatch(date_text):
                forms |= {match[3], f"{match[2]} {match[3]}"}
        elif match := ABOUT_DATE_RE.match(date_text):
            forms.add(date_text[match.end():])
        return forms

    def fact(event: Node) -> tuple[str, str]:
        value = " ".join(unicodedata.normalize("NFC", flatten_conc(event)).casefold().split())
        return event.tag, " ".join(_name_key(event.value) or (value,)) if event.tag == "NAME" else "" if value == "y" else value

    def details(event: Node) -> frozenset[tuple[str, str]]:
        found = {("PLAC", part) for v in event.values("PLAC") if not _is_missing(v) for part in _place_parts(v)}
        tags = {"AGE", "CAUS", "ADDR", "AGNC"} | ({"TYPE"} if event.tag in {"EVEN", "FACT", "IDNO", "MARR"} else set())
        return frozenset(found | {(n.tag, text) for n in event.children if n.tag in tags and (text := squash(n, {}))})

    def extras(record: Node) -> list[tuple[Node | None, Node]]:
        """Return the notes, media, associates and IDs under a record and under its events, each with its event."""
        return [(top if n is not top else None, n) for top in record.children for n in ((top, *top.children) if top.tag not in {"SOUR", "CHAN"} else ())
                if n.tag in {"NOTE", "SNOTE", "OBJE", "ASSO"} or n is top and n.tag == "REFN"]

    def key(node: Node, ids: dict[str, Node]) -> tuple:
        if node.tag == "OBJE":
            return "OBJE", _media_files(node, ids) or node.value.strip() or node.fingerprint()
        return ("NOTE", squash(node, ids)) if node.tag in {"NOTE", "SNOTE"} else (node.tag, node.value.strip())

    if not removed:
        return []
    cited = {int(m[1]) for item in lost_sources if (m := re.search(r"\(baseline line (\d+)\)\Z", item))}
    wanted = {name for record in removed for name in names(record, old)}
    namesakes: dict[tuple, set[str]] = defaultdict(set)
    born: dict[tuple, list[tuple[str, frozenset]]] = defaultdict(list)
    held: set[tuple] = set()
    for r in new.values():
        if r.tag not in {"INDI", "FAM"}:
            continue
        for name in wanted.intersection(names(r, new)) if r.xref else ():
            namesakes[name].add(r.xref)
        held.update(key(n, new) for _, n in extras(r))
        for event in r.children if r.tag == "INDI" and r.xref else ():
            for form in dates(event, True) - {""} if event.tag in {"BIRT", "CHR", "BAPM"} else ():
                born[event.tag, form].append((r.xref, details(event)))

    @lru_cache(maxsize=None)
    def life_of(xref: str) -> tuple:
        return life(new[xref])

    @lru_cache(maxsize=1024)
    def events_of(xrefs: frozenset[str]) -> dict[tuple, set[frozenset]]:
        found = defaultdict(set)
        for event in (event for x in xrefs for event in new[x].children if event.tag in CITEABLE_TAGS):
            for form in dates(event, True):
                found[(*fact(event), form)].add(details(event))
        return found

    @lru_cache(maxsize=1024)
    def notes_of(xrefs: frozenset[str]) -> str:
        return "\n".join(squash(n, new) for x in xrefs for _, n in extras(new[x]) if n.tag in {"NOTE", "SNOTE"})

    found = []
    for record in removed:
        named = [namesakes[name] for name in names(record, old) if name in namesakes]
        alike, near, birthday = named[0] if len(named) == 1 else set().union(*named), set(), set()
        for event in record.children if record.tag == "INDI" else ():
            for form in dates(event, False) - {""} if event.tag in {"BIRT", "CHR", "BAPM"} else ():
                same = born.get((event.tag, form), ())
                # A year that many people share tells little.
                both = {x for x, other in same if details(event) <= other} if len(same) <= 500 else set()
                near |= both
                if DAY_DATE_RE.fullmatch(form):
                    birthday |= both if event.first("PLAC") else {x for x in both if words(record) & words(new[x])}
        likely = takers(record)
        if record.tag == "INDI":
            likely = {x for x in likely if x in alike or x in near or words(record, True) & words(new[x], True)}
        likely, own = likely | (alike & near or alike), life(record)
        if record.tag == "INDI" and len(likely) <= 200:
            likely = {x for x in likely if not conflict(own, life_of(x))}
        likely = frozenset(likely or (x for x in birthday if not conflict(own, life_of(x))))
        pool = events_of(likely)
        lost, gone = [], set()
        first_name = record.first("NAME")
        for event in record.children:
            # The list of removed records gives the first name.
            if event.tag not in CITEABLE_TAGS or event is first_name or not event.value.strip() and all(n.tag == "SOUR" for n in event.children):
                continue
            what, parts = fact(event), details(event)
            if any(parts <= other for form in dates(event, False) for other in pool.get((*what, form), ())):
                continue
            gone.add(event.line_no)
            if not any(n.line_no in cited for n in event.walk()):
                lost.append((event.line_no, event.tag))
        for event, n in extras(record):
            if event and event.line_no in gone or not (n.value.strip() or n.children) or n.value.strip() == "@VOID@" or key(n, old) in held:
                continue
            if n.tag in {"NOTE", "SNOTE"} and (not (text := squash(n, old)) or len(likely) <= 50 and text in notes_of(likely)):
                continue
            lost.append((n.line_no, f"{event.tag} {n.tag}" if event else n.tag))
        if lost:
            found.append(f"{_record_label(record)}: " + ", ".join(f"{name} (baseline line {line})" for line, name in sorted(lost)[:100]) + (f" and {len(lost) - 100} more" if len(lost) > 100 else ""))
    return found


def _names_differ(old: Node, new: Node) -> bool:
    """Tell whether no name matches. An added or dropped name part still matches."""
    before, after = ([set(v.replace("/", " ").casefold().split()) for v in r.values("NAME")] for r in (old, new))
    return bool(before and after) and not any(a <= b or b <= a for a in before for b in after)


def _name_lines(names: list[Node]) -> list[list[str]]:
    """Return the words of each name that is not blank."""
    texts = [unicodedata.normalize("NFC", flatten_conc(n)).casefold() for n in names if n.value.strip()]
    return [[w for word in text.replace("/", " ").split() if (w := word.strip(".,;:()[]\"'?"))] for text in texts]


def _known_words(name: Node) -> list[str]:
    """Return the words of a name without the marks for a missing part, such as _____, desconocido or N. N."""
    words = [w for words in _name_lines([name]) for w in words if w not in NO_NAME_WORDS and any(c.isalpha() for c in w)]
    return [w for w in words if w != "n"] if words.count("n") > 1 else words


def _holds_name(whole: Iterable[str], part: Iterable[str]) -> bool:
    """Tell whether a name holds each word of another one. Accents, and ae for ä, do not count."""
    forms = set().union(*map(_spellings, whole))
    return all(not forms.isdisjoint(_spellings(word)) for word in part)


def _hides_old_name(old: Node, new: Node) -> bool:
    """Tell whether an edit put a word such as Living in the place of a name."""
    now, was = ({word for name in _name_lines(record.find("NAME")) for word in name} & HIDDEN_NAMES for record in (new, old))
    return not now <= was


def _added_half(old: Node, new: Node, gained: list[str]) -> str:
    """Say which half of a name was blank or unknown before, if an edit added that half and no other word. Else return an empty text."""
    def halves(name: Node) -> list[list[str]]:
        given, _, rest = flatten_conc(name).partition("/")
        surname, _, suffix = rest.partition("/")
        return [_known_words(Node(1, None, "NAME", text, 0)) for text in (f"{given} {suffix}", surname)]

    had, has = halves(old), halves(new)
    if not any(had):
        return "text"
    return next((word for word, blank, other in (("surname", 1, 0), ("given name", 0, 1)) if not had[blank] and set(gained) <= set(has[blank]) and _holds_name(has[other], had[other])), "")


def _cut_names(old: Node, new: Node, hides: Callable[..., bool], grown: bool = False) -> list[tuple[int, str, object]]:
    """Name, with its baseline line and whether the NAME is empty now, each name that lost a word, if no other name line of the new record holds the word. A hidden name, or a word in a new line such as NICK, is no loss.

    With grown, name each name that gained a word which no old name line holds, with its current line and the half that was blank before.
    """
    known: dict[tuple, list[str]] = {}

    def missing(whole: list[str], part: list[str]) -> list[str]:
        """Return the words of a name that another one lacks. James /James/ needs the word twice."""
        key = (tuple(whole), tuple(part))
        if key not in known:
            places: dict[str, list[int]] = {}
            for i in reversed(range(len(part))):
                for form in _spellings(part[i]):
                    places.setdefault(form, []).append(i)
            used, known[key] = set(), []
            for word in whole:
                lines = [places[form] for form in _spellings(word) if form in places]
                for line in lines:
                    while line and line[-1] in used:
                        line.pop()
                at = min((line[-1] for line in lines if line), default=None)
                if at is None:
                    known[key].append(word)
                else:
                    used.add(at)
        return known[key]

    def beside(record: Node) -> Counter[str]:
        """Count the lines under the names, and the other name lines, that hold a word."""
        nodes = [n for top in record.children if top.tag == "NAME" or top.tag in OTHER_NAME_TAGS for n in top.walk() if n.tag != "NAME" and n.tag in NAME_PARTS | OTHER_NAME_TAGS]
        return Counter(form for n in nodes for form in {form for word in _WORD_RE.findall(flatten_conc(n)) for form in _spellings(word)})

    if [n.value for n in old.find("NAME")] == [n.value for n in new.find("NAME")] and not any(n.children for n in new.find("NAME")) or _hides_old_name(old, new):
        return []
    records = (new, old) if grown else (old, new)
    before, after = ([(n, _known_words(n)) for n in record.find("NAME")] for record in records)
    olds, news = ({tuple(sorted(words)): words for _, words in side} for side in (before, after))
    # With many names, compare only those that share the rarest word.
    holders: dict[str, list[list[str]]] = defaultdict(list)
    for words in news.values() if len(news) > 20 else ():
        for form in {form for word in words for form in _spellings(word)}:
            holders[form].append(words)

    def rarest(words: list[str]) -> set[str]:
        return min(map(_spellings, words), key=lambda forms: sum(len(holders.get(form, ())) for form in forms))

    def holding(words: list[str]) -> Iterable[list[str]]:
        return (other for form in rarest(words) for other in holders.get(form, ())) if holders and words else news.values()

    whole = {key for key, words in olds.items() if key in news or any(not missing(words, other) for other in holding(words))}
    left = [item for item in before if item[1] and tuple(sorted(item[1])) not in whole]
    if not left:
        return []
    had, kept = map(beside, records)
    # A name that stands in both files takes no part of another one.
    free = {i: item for i, item in enumerate(after) if tuple(sorted(item[1])) not in olds}
    parts: dict[str, set[int]] = defaultdict(set)
    for i, item in free.items() if holders else ():
        for form in rarest(item[1]) if item[1] else {""}:
            parts[form].add(i)
    held = Counter(form for _, words in after for word in words for form in _spellings(word))
    found = []
    for node, words in left:
        near = sorted(set().union(*(parts.get(form, ()) for form in {"", *(form for word in words for form in _spellings(word))}))) if holders else free
        at = max((i for i in near if i in free and not missing(free[i][1], words)), key=lambda i: len(free[i][1]), default=None)
        if at is None:
            continue
        part = free.pop(at)
        own = Counter(form for word in part[1] for form in _spellings(word))
        lost = missing(words, part[1])
        gone = [word for word in lost if not any(held[form] > own[form] or kept[form] > (0 if grown else had[form]) for form in _spellings(word))]
        if not gone or len(gone) < len(lost) and NAME_JOINERS.issuperset(gone):
            continue
        if grown:
            half = _added_half(part[0], node, gone)
            shown = ["(name hidden for privacy)" if hides(old) else " ".join(flatten_conc(n).replace("/", "").split()) for n in (part[0], node)]
            found.append((node.line_no, f"{_record_label(old)}: NAME {half} added (current line {node.line_no}). Check it against its source." if half else
                          _told(f"{_record_label(old)}: {shown[0]} (baseline line {part[0].line_no}) is now {shown[1]} (current line {node.line_no}). The name has more words now. Check that the source gives them.",
                                part[0].line_no, node.line_no), half))
            continue
        shown = ["(name hidden for privacy)" if hides(old) else " ".join(flatten_conc(n).replace("/", "").split()) or "a blank name" for n in (node, part[0])]
        found.append((node.line_no, _told(f"{_record_label(old)}: {shown[0]} (baseline line {node.line_no}) is now {shown[1]} (current line {part[0].line_no}). A part of the name went. Check that this part was wrong.", node.line_no, part[0].line_no), not flatten_conc(part[0]).strip()))
    return found


def _changed_name(old: Node, new: Node, hides: Callable[..., bool]) -> str | None:
    """Name the old and the new name if one replaced the other. A name that was unknown before, or that a redaction hides, is no fault."""
    before, after = [name - UNKNOWN_NAMES - {"n"} for name in map(set, _name_lines(old.find("NAME")))], [name - HIDDEN_NAMES for name in map(set, _name_lines(new.find("NAME")))]
    if not before or not after or any(a <= b or b <= a or _holds_name(b, a) or _holds_name(a, b) for a in before for b in after):
        return None
    names = [next(n for n in record.find("NAME") if n.value.strip()) for record in (old, new)]
    shown = ["(name hidden for privacy)" if hides(old) else " ".join(flatten_conc(n).replace("/", "").split()) for n in names]
    sexes = [{v.upper() for v in record.values("SEX")} & {"M", "F"} for record in (old, new)]
    sex = f", and SEX {min(sexes[0])} is now {min(sexes[1])}" if len(sexes[0]) == len(sexes[1]) == 1 and sexes[0] != sexes[1] else ""
    return _told(f"{_record_label(old)}: {shown[0]} (baseline line {names[0].line_no}) is now {shown[1]} (current line {names[1].line_no}){sex}. "
                 "Check that the ID still names the same person.", names[0].line_no, names[1].line_no)


def _redacted_names(old: dict, new: dict, before: dict[str, Node], after: dict[str, Node]) -> list[str]:
    """Name the texts that still hold the full name of a person whom the new file hides or left out. The text itself stays out.

    Also name the lines of a hidden record that still give another part of the name.
    """
    def words(value: str) -> list[str]:
        return _WORD_RE.findall(unicodedata.normalize("NFC", value).casefold())

    def given_first(value: str) -> str:
        if re.match(r"\s*/[^/]+/\s*\S", value):  # "/Nagy/ István" gives the surname first.
            value = re.sub(r"\s*(/[^/]+/)(.*)", r"\2 \1", value, flags=re.S)
        return value

    def halves(value: str) -> tuple[list[str], list[str]]:
        """Return the words of the given name and of the surname."""
        given, _, rest = value.partition("/")
        return (words(given), words(rest.partition("/")[0])) if "/" in value else (words(value)[:-1], words(value)[-1:])

    def cut(full: list[str], short: list[str]) -> bool:
        """Tell whether only initials of a name are left."""
        return bool(short) and all(len(w) == 1 for w in short) and any(len(w) > 1 for w in full) and set(short) <= {w[0] for w in full}

    def text_of(node: Node) -> list[str]:
        text = flatten_conc(node)
        if node.tag != "FILE":
            return words(text)
        # RobertHart1985.jpg has no space between the words. A surname such as McKay stays whole in the first form.
        text = unicodedata.normalize("NFC", unquote(text))
        return [*words(text), "", *words(re.sub(r"(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_])|(?<=[^\W\d_A-Z])(?=[A-Z])", " ", text))]

    def leftovers(record: Node, names: list[tuple[list[str], list[str]]], had: set[str], given_shown: bool) -> list[Node]:
        """Return the name lines of a hidden record that hold a hidden word, or a further name without a word that hides it."""
        given, surname = ({w for name in names for w in name[side]} - NAME_PARTICLES for side in (0, 1))
        shown = set(words(record.values("NAME")[0])) if record.values("NAME") else set()
        secret = {w for w in (set() if given_shown else given) | surname - shown if len(w) > 1} - HIDDEN_NAMES
        plain = surname | had - given | NAME_PARTICLES | (given if given_shown else set())
        found = []
        for n in (n for top in record.children if top.tag == "NAME" or top.tag in OTHER_NAME_TAGS for n in top.walk()):
            held = set(words(flatten_conc(n))) if n.tag in {"NAME", "GIVN", "SURN", "ROMN", "FONE", "TRAN"} | OTHER_NAME_TAGS and not POINTER_RE.fullmatch(n.value.strip()) else set()
            if held & secret or n.tag != "SURN" and held.isdisjoint(HIDDEN_NAMES | UNKNOWN_NAMES) and any(len(w) > 1 for w in held - plain):
                found.append(n)
        return found

    found: list[tuple[int, str]] = []
    standing = {name for r in new["_roots"] if r.tag == "INDI" for v in r.values("NAME") if (name := _full_name(v))}
    wanted: dict[tuple[str, ...], set[str]] = defaultdict(set)
    for xref in old["_living"] | old["_unassessed"]:
        names = before[xref].values("NAME")
        had = {word for v in names for word in words(v)}
        now = after.get(xref)
        kept = {word for v in now.values("NAME") for word in words(v)} if now is not None and now.tag == "INDI" else None
        names = list(map(given_first, names))
        halved = [halves(v) for v in names]
        given_cut = surname_cut = False
        if kept and halved:
            first, last = halved[0], halves(given_first(now.values("NAME")[0]))
            given_cut, surname_cut = (cut(first[i], last[i]) and kept.isdisjoint(w for w in first[i] if len(w) > 1) for i in (0, 1))
        hidden = kept is not None and (not kept or bool(kept & HIDDEN_NAMES - had) or given_cut or surname_cut
                                       or bool(kept & UNKNOWN_NAMES - had) and kept.isdisjoint(w for given, _ in halved for w in given))
        if hidden:
            found += [(n.line_no, f"line {n.line_no}: {_record_label(now)} {n.tag} still holds a name of this hidden person. Remove the name before you share the tree.")
                      for n in leftovers(now, halved, had, surname_cut and not given_cut)]
        if kept and not hidden and kept & had:
            continue
        for value, (given, surname) in zip(names, halved):
            # A person who moved to another ID is not hidden.
            if not (full := _full_name(value)) or not hidden and full in standing:
                continue
            if given and surname:
                for first in (given, given[:1]):
                    if len(first) > 1 or len(first[0]) > 1:
                        wanted[(*first, *surname)].add(xref)
                        wanted[(*surname, *first)].add(xref)
    if not wanted:
        return [item for _, item in sorted(found)]
    sizes = sorted({len(name) for name in wanted})
    starts = {name[0] for name in wanted}
    listed = {line_no for line_no, _ in found}
    for r in new["_roots"]:
        for n in r.walk():
            if n.tag not in OLD_NAME_TAGS and not n.tag.startswith("_") or not n.value and not n.children or n.line_no in listed:
                continue
            text = text_of(n)
            if people := {x for i, word in enumerate(text) if word in starts for size in sizes for x in wanted.get(tuple(text[i:i + size]), ())}:
                found.append((n.line_no, f"line {n.line_no}: {_record_label(r)} {n.tag} still holds the old name of {' and '.join(sorted(people))}. "
                              "Remove the name before you share the tree."))
    return [item for _, item in sorted(found)]


def _births_differ(old: Node, new: Node) -> bool:
    before, after = _event_bounds(old, "BIRT"), _event_bounds(new, "BIRT")
    return bool(before and after and (before[1] < after[0] or after[1] < before[0]))


def diff(old: dict, new: dict) -> dict:
    reasons = []
    for side, report in (("baseline", old), ("current", new)):
        for key, issue in (("parse_problems", "parse errors"), ("duplicate_xrefs", "duplicate XREFs")):
            if report[key]:
                first_line = report[key][0].split(":", 1)[0]
                reasons.append(f"{side} {first_line}: {issue}")
    if reasons:
        return {"skipped": reasons}
    o = {r.xref: r for r in old["_roots"] if r.xref}
    n = {r.xref: r for r in new["_roots"] if r.xref}

    def hides(record: Node) -> bool:
        """Follow the stricter of the two files, so an old name or date stays out after an edit."""
        return any(report["_hides"](side[record.xref]) for report, side in ((old, o), (new, n)) if record.xref in side)

    def hides_name(record: Node) -> bool:
        return any(report["_hides_name"](side[record.xref]) for report, side in ((old, o), (new, n)) if record.xref in side)

    def closed(family: Node) -> bool:
        return any(family.xref in side and _hides_couple(side[family.xref], side) for side in (o, n))

    # The lists for the whole tree follow the new file. The comparison also keeps the marks of the baseline.
    dropped_marks = _dropped_marks(o, n)
    told = new["_with_marks"](dropped_marks) if dropped_marks else new
    added = sorted(set(n) - set(o))
    removed = sorted(set(o) - set(n))
    changed = sorted(x for x in set(o) & set(n) if o[x].fingerprint() != n[x].fingerprint())
    restamped = [x for x in changed if o[x].fingerprint(stamp=False) == n[x].fingerprint(stamp=False)]
    changed = sorted(set(changed) - set(restamped))
    kept_people = [x for x in changed if o[x].tag == n[x].tag == "INDI"]
    # An added person without dates is no edit to an earlier privacy answer, unless a parent or partner may be living.
    reused = [x for x in kept_people if _names_differ(o[x], n[x]) and _births_differ(o[x], n[x])]
    exposed = (new["_living"] - old["_living"]) | (
        new["_unassessed"] & set(kept_people)) - old["_unassessed"] - old["_living"] | new["_maybe_living"] & set(added)
    lost_sources = _lost_sources([o[x] for x in removed if o[x].tag in {"INDI", "FAM"}], o, new)
    fresh = _new_items(old["_uncited_keys"], told["_uncited_keys"], list(zip(told["uncited_assertions"], told["uncited_assertion_lines"])))
    marked = {r.xref: r for r in told["_roots"] if r.xref}
    couples: dict[str, tuple[str, str]] = {}

    def as_couple(item: str) -> str:
        """Give the partners as both files allow. The text follows the new file only."""
        x = item.partition(" ")[0]
        if x not in marked or marked[x].tag != "FAM":
            return item
        if x not in couples:
            couples[x] = (f"{x} {_couple_name(marked[x], marked, told['_hides_name'])}: ", f"{x} {_couple_name(n[x], n, hides_name, closed(n[x]))}".rstrip() + ": ")
        shown, allowed = couples[x]
        return allowed + item[len(shown):] if item.startswith(shown) else item

    fresh = [(as_couple(item), line) for item, line in fresh]
    fresh_links = _new_items(old["uncited_child_links"], told["uncited_child_links"])
    removed_facts, dropped = _count_lost_stamps([
        fact for x in changed if o[x].tag == n[x].tag or {o[x].tag, n[x].tag} == {"NOTE", "SNOTE"}
        for fact in _removed_facts(o[x], n[x], o, n) + _lost_links(o[x], n[x], o, n)])

    def plain_words(text: str) -> set[str]:
        return {word for form in _spellings(text) for word in _WORD_RE.findall(form) if not word.isdigit()}

    @lru_cache(maxsize=None)
    def names_hidden() -> Callable[[str], bool]:
        # A person who is under review, or whose name the new file hides, counts with each name of both files.
        edited = set(changed)
        secret = {x for x, record in {**o, **n}.items() if any(person.tag == "INDI" and (x in under_review or x not in n and x in old["_unassessed"] or hides_name(person) or _is_marked(person)
                                                                                         or _living_mark(person) or _hidden_on_purpose(person))
                                                               for person in ((record, o[x]) if x in edited else (record,)))}
        rules = [_name_rule(side.values(), lambda person: person.xref in secret) for side in (o, n)]
        # Any word of a name can tell who is meant, also an initial. A name such as 林明 has no space, so two of its letters in a text name the person.
        beside: dict[str, set[str]] = defaultdict(set)
        secret_words: set[str] = set()
        for name in {name for side in (o, n) for x in secret & side.keys() for name in side[x].children if name.tag == "NAME" or name.tag in OTHER_NAME_TAGS}:
            plain = unicodedata.normalize("NFC", flatten_conc(name)).casefold()
            letters = set(ASIAN_LETTER_RE.findall(plain + "".join(flatten_conc(part) for part in name.children)))
            for letter in letters:
                beside[letter] |= letters - {letter} or {letter}
            for part in name.walk():
                if part.tag in {"NAME", "GIVN", "SURN", "ROMN", "FONE", "TRAN"} | OTHER_NAME_TAGS and not POINTER_RE.fullmatch(part.value.strip()):
                    secret_words |= plain_words(flatten_conc(part))

        def names(text: str) -> bool:
            plain = unicodedata.normalize("NFC", text).casefold()
            letters = set(ASIAN_LETTER_RE.findall(plain)) if beside else set()
            return (not secret_words.isdisjoint(plain_words(text)) or any(rule(text) for rule in rules)
                    or any(not beside[letter].isdisjoint(letters) for letter in letters & beside.keys()))
        return names

    first_year = int(new["privacy_cutoff"][:4])
    under_review = new["_living"] | new["_unassessed"] | new["_register_open"] | old["_living"] | old["_register_open"]

    @lru_cache(maxsize=None)
    def linked_people() -> dict[str, list[tuple[str, Node]]]:
        """Return the people who name a family in either file, each with the tag of the link. The family can lack the link back."""
        found = defaultdict(list)
        for side in (o, n):
            for person in side.values():
                for link in [part for top in person.children for part in (top, *(top.find("FAMC") if top.tag == "ADOP" else ()))] if person.tag == "INDI" else ():
                    if link.tag in {"FAMS", "FAMC"}:
                        found[link.value.strip()].append((link.tag, person))
        return found

    @lru_cache(maxsize=None)
    def old_circles() -> list[tuple[dict[str, Node], Callable[[str], bool]]]:
        return [(side, _old_circle_rule(side, first_year)) for side in (o, n)]

    def is_open(x: str, before: bool) -> bool:
        """Tell whether the values of a person or a couple must stay out of the lists of added and lost facts. If in doubt, they stay out. Before asks for a value of the baseline."""
        records = [(side[x], side) for side in (o, n) if x in side]
        people = _people_of(n[x], n) if x in n else []
        rules = old_circles()
        held = [p for record, side in records for p in _people_of(record, side)]
        if records[0][0].tag == "FAM":
            # The value tells of the children too. Nobody knows whom it tells of without a recorded spouse, or with a link to a record that the file lacks.
            linked = linked_people()[x]
            members = [side.get(link.value.strip()) for record, side in records for link in record.children if link.tag in {"HUSB", "WIFE", "CHIL"}]
            if not held and all(tag == "FAMC" for tag, _ in linked) or any(p is None or p.tag != "INDI" for p in members):
                return True
            held = [*members, *(p for _, p in linked)]
        return (hides_name(records[0][0]) or any(hides_name(p) or _is_marked(p) or _living_mark(p) or _hidden_on_purpose(p) or p.xref in under_review or before and p.xref in old["_unassessed"] for p in held)
                or any(not is_old(p.xref) for side, is_old in rules for p in {q.xref: q for q in held}.values() if p.xref in side and (not _has_died(side[p.xref]) or side[p.xref].find("NO")))
                or records[0][0].tag == "FAM" and closed(records[0][0])
                or any(_is_recent(record, first_year) for record, _ in records) and not (people and all(map(_has_died, people))))

    def telling(x: str, side: dict[str, Node]) -> Callable[[Node, str], str]:
        """Return a function that gives the words after the tag of an event in the lists of added and lost facts, or an empty text if they must hide the value."""
        secret: list[bool] = []

        def tell(event: Node, part: str) -> str:
            secret[:] = secret or [is_open(x, side is o)]
            if secret[0] or any(event.tag in _private_tags(both[x]) for both in (o, n) if x in both) or _holds_contact(event):
                return ""
            value = _fact_value(event, part, names_hidden())
            return f" {value or 'added'}; {_cited_page(event, names_hidden())}" if side is n else value
        return tell

    def lost_value(line: int | None, fact: str) -> str:
        """Return the value of a removed event, date or place, or an empty text for each other loss."""
        label, _, what = fact.partition(APART)[0].partition(" (baseline line ")[0].partition(": ")
        found = re.fullmatch(r"([A-Z]+)(?: (DATE|PLAC))?", what)
        if line is None or not found or found[1] not in CITEABLE_TAGS or label not in o or o[label].tag not in {"INDI", "FAM"}:
            return ""
        event = _top_node(o[label], line)
        if event.tag != found[1] or not found[2] and event.line_no != line:
            return ""
        if not found[2]:
            return telling(label, o)(event, "")
        part = next((n for n in event.find(found[2]) if n.line_no == line), None)
        return _told_value(part, found[2], names_hidden()) if part and telling(label, o)(event, found[2]) else ""

    def described(x: str, side: dict[str, Node]) -> str:
        record = side[x]
        name = _shown_name(record, hides_name(record)) if record.tag == "INDI" else _couple_name(record, side, hides_name, closed(record)) if record.tag == "FAM" else ""
        return f"{x} {record.tag} {name}".strip()

    extended: list[str] = []
    edited = [x for x in changed if o[x].tag == n[x].tag and o[x].tag in {"INDI", "FAM"}]

    replaced_names = {x: item for x in kept_people if not _births_differ(o[x], n[x]) and (item := _changed_name(o[x], n[x], hides_name))}
    removed_lines = [int(m[1]) if (m := re.search(r"baseline line (\d+)", fact)) else None for fact in removed_facts]
    shortened, text_lines, lost_texts = [], list(removed_lines), defaultdict(list)
    for i, fact in enumerate(removed_facts):
        if removed_lines[i] is None and fact.partition(APART)[0].endswith(": NAME text"):
            lost_texts[fact.partition(": ")[0]].append(i)
    removed_at = set(removed_lines)
    for x in kept_people:
        for line, item, emptied in _cut_names(o[x], n[x], hides_name) if x not in replaced_names and x not in reused else ():
            # The list of removed facts counts an emptied NAME. It gives no line if the person has more than one name.
            if emptied and (waiting := lost_texts[_record_label(o[x])]):
                text_lines[waiting.pop(0)] = line
            elif line not in removed_at:
                shortened.append(item)
    longer = [(item, half) for x in kept_people if x not in replaced_names and x not in reused for _, item, half in _cut_names(o[x], n[x], hides_name, True)]
    lengthened = [item for item, half in longer if not half]
    changed_dates, changed_places = ([item for x in edited for item in _changed_values(o[x], n[x], part, hides_name, extended)] for part in ("DATE", "PLAC"))
    changed_facts = [item for x in kept_people for item in _replaced_facts(o[x], n[x])]

    def baseline_lines(items: list[str]) -> set[int]:
        return {line for item in items for line in _lines_of(item)[0]}

    dated = baseline_lines(_printed_values(changed_dates))
    also_replaced = [line for line, fact in zip(removed_lines, removed_facts) if line in dated and " DATE lost " in fact]
    removed_shown = [line for line, fact in zip(removed_lines, removed_facts) if line not in dated or " DATE lost " not in fact][:LIST_LIMIT]
    added_pairs = [pair for x in edited for pair in _added_facts(o[x], n[x], telling(x, n))] + [(item, item.replace(" Check it against its source.", "")) for item, half in longer if half]
    added_facts = [item for item, _ in added_pairs]
    uncited_lines = [line for _, line in fresh] + [int(item[5:item.index(":")]) for item in fresh_links]
    held = _old_uncited(uncited_lines, o, n, [x for x in n if x in o and o[x].tag == n[x].tag]) if uncited_lines else {}
    quiet, claims = _edited_uncited(held, uncited_lines, old, o, n, {
        *dated, *baseline_lines([*_printed_values(changed_places), *extended[:LIST_LIMIT], *[*replaced_names.values(), *shortened, *lengthened][:LIST_LIMIT], *changed_facts[:LIST_LIMIT]]), *removed_shown,
        *(name.line_no for x in reused[:LIST_LIMIT] for name in o[x].find("NAME"))}, {int(m[1]) for item in added_facts[:LIST_LIMIT] if (m := re.search(r"current line (\d+)", item))})
    told_lines = {*uncited_lines, *(int(m[1]) for item in changed_facts if (m := re.search(r"current line (\d+)", item)))}
    bare = set(new["uncited_assertion_lines"])
    changed_uncited = [item for x in edited for item in _changed_uncited_values(o[x], n[x], bare, told_lines)]
    told_lines |= bare
    changed_cited = [item for x in edited for item in _changed_cited_values(o[x], n[x], told_lines, removed_at)]
    # An edit that hides a child takes the link out of the new list, so the old number leaves it out too.
    hidden_now = {x for x, r in n.items() if r.tag == "INDI" and x in o and _hidden_on_purpose(r, True) and not _has_died(r)} if old["uncited_child_links"] else ()
    old_links = [item for item in old["uncited_child_links"] if not (found := UNCITED_LINK_RE.match(item)) or found[2] not in hidden_now]
    counts = {name: [len(report[key]) for report in (old, new)] for name, key in (("facts", "uncited_assertions"), ("child_links", "uncited_child_links"))}
    counts["child_links"][0] = len(old_links)
    d = {
        "added": [described(x, n) for x in added],
        "removed": [described(x, o) for x in removed],
        "changed": [described(x, n) for x in changed],
        "restamped": [described(x, n) for x in restamped],
        "header_changes": _header_changes(old, new),
        "changed_dates": changed_dates,
        "changed_places": changed_places,
        "extended_places": extended,
        "added_facts": added_facts,
        "added_fact_details": [item for _, item in added_pairs],
        "added_notes": [item for x in changed if o[x].tag == n[x].tag and o[x].tag in {"INDI", "FAM"} for item in _added_notes(o[x], n[x])],
        "newly_cited": _newly_cited(old, new, [(o[x], n[x]) for x in changed if o[x].tag == n[x].tag and o[x].tag in {"INDI", "FAM"}]),
        "further_cited": _further_cited(old, new, o, n, [(o[x], n[x]) for x in edited]),
        "new_family_links": _new_family_links(o, n, [*added, *changed], hides_name, closed),
        "changed_facts": changed_facts,
        "changed_uncited_values": changed_uncited,
        "changed_cited_values": changed_cited,
        "changed_marks": [item for x in kept_people for item in _changed_marks(o[x], n[x])],
        "lost_sources": lost_sources,
        "lost_facts_of_removed_records": _lost_with_records([o[x] for x in removed if o[x].tag in {"INDI", "FAM"}], o, n, lost_sources),
        "new_uncited": [item for item, _ in fresh] + fresh_links,
        "new_uncited_lines": uncited_lines,
        "new_uncited_edited_lines": quiet,
        "_new_uncited_count": sum(line not in held or line in claims for line in uncited_lines),
        "uncited_counts": counts if any(first != last for first, last in counts.values()) else {},
        "new_dangling": _new_items(old["dangling_references"], told["dangling_references"]),
        "new_duplicate_xrefs": _new_items(old["duplicate_xrefs"], new["duplicate_xrefs"]),
        "new_pointer_type_mismatches": _new_items(old["pointer_type_mismatches"], told["pointer_type_mismatches"]),
        "new_reciprocity_issues": _new_items(old["reciprocity_issues"], told["reciprocity_issues"]),
        "id_reused": [
            f"{x}: possible different person. Baseline: {_shown_name(o[x], hides_name(o[x]))}. Current: {_shown_name(n[x], hides_name(n[x]))}. Check who the ID names."
            for x in reused
        ],
        "changed_names": list(replaced_names.values()),
        "shortened_names": shortened,
        "lengthened_names": lengthened,
        "changed_source_titles": _changed_source_titles(changed, o, n, removed_at),
        "changed_citations": [item for x in changed if o[x].tag == n[x].tag and o[x].tag in {"INDI", "FAM", "SOUR"} for item in _changed_citations(o[x], n[x])],
        "removed_facts": [fact.partition(APART)[0] for fact in removed_facts],
        "removed_facts_lines": removed_lines,
        "removed_fact_values": [lost_value(line, fact) for line, fact in zip(text_lines, removed_facts)],
        "_removed_text_lines": text_lines,
        "removed_facts_also_replaced": also_replaced,
        "dropped_program_tags": dropped,
        "new_privacy_review": sorted(exposed),
        "new_privacy_review_people": [told["_reviews"].get(x, new["_reviews"][x]) for x in sorted(exposed)],
        "left_privacy_review": _left_review(old, new, o, n, kept_people),
        "_name": _name_beside({**o, **n}, hides_name, lambda r: set().union(*(_private_tags(side[r.xref]) for side in (o, n) if r.xref in side)), closed),
        "_dates_of": told["_dates_of"],
        "redacted_names_in_text": _redacted_names(old, new, o, n),
        "new_format_warnings": _new_format_warnings(old, told),
        "new_chronology_warnings": _new_items(old["chronology_warnings"], told["chronology_warnings"]),
        "new_parent_age_review": _new_items(old["parent_age_review"], told["parent_age_review"]),
        "new_age_review": _new_items(old["age_review"], told["age_review"]),
        "new_conflicting_dates": _new_items(old["conflicting_dates"], told["conflicting_dates"]),
        "comparison_limits": _renumbered(old, new) + _comparison_limits(old, new),
    }
    d["_unexplained"] = [f"{x} {described(x, n).partition(' ')[2].removeprefix('INDI ')} (line {n[x].line_no})" for x in _unexplained(changed, o, n, d, new["_uncited_tags"])]
    return d


# These lists say what an edit changed. A warning or another privacy list names a line for another reason.
CHANGE_LISTS = ("changed_dates", "changed_places", "extended_places", "added_facts", "added_notes", "newly_cited", "further_cited", "new_family_links", "changed_facts", "changed_uncited_values",
                "changed_cited_values", "changed_marks", "changed_names", "shortened_names", "lengthened_names", "changed_source_titles", "changed_citations", "removed_facts", "left_privacy_review", "new_dangling")
NAMED_LINES_RE = re.compile(r"(baseline )?\blines? (\d+)")
LINK_TAGS = {"HUSB", "WIFE", "CHIL", "FAMC", "FAMS"}


def _printed_values(items: list[str]) -> list[str]:
    """Return the replaced dates or places that the text shows. Each list stops after LIST_LIMIT items, and those of other events have their own list."""
    return [item for other in (False, True) for item in [item for item in items if bool(OTHER_CHANGE_RE.search(item)) == other][:LIST_LIMIT]]


def _vital_first(pairs: list[tuple[int, str]], tags: dict[int, str]) -> list[tuple[int, str]]:
    """Sort the uncited facts for a list that the text cuts. It starts with the births, marriages and deaths, because the family links depend on them."""
    # A child link has no tag here and names the parents, so it stands first too.
    return sorted(pairs, key=lambda pair: {"BIRT": 0, "MARR": 0, "DEAT": 0, "CHR": 1, "BAPM": 1, "BURI": 1}.get(tags.get(pair[0], "BIRT"), 2)) if len(pairs) > LIST_LIMIT else pairs


def _printed_changes(d: dict, tags: dict[int, str]) -> dict[str, list]:
    """Return the items that the text of the comparison prints. Removed and uncited facts come with their line. Lists under one title share one limit."""
    shown: dict[str, list] = {"left_privacy_review": d["left_privacy_review"]}
    for keys in (("extended_places",), ("added_facts",), ("added_notes",), ("changed_names", "shortened_names", "lengthened_names"), ("changed_facts", "changed_uncited_values", "changed_cited_values"),
                 ("changed_marks",), ("changed_source_titles",), ("changed_citations",), ("newly_cited", "further_cited"), ("new_family_links",), ("new_dangling",), ("id_reused",)):
        room = LIST_LIMIT
        for key in keys:
            shown[key] = d[key][:room]
            room -= len(shown[key])
    for key in ("changed_dates", "changed_places"):
        shown[key] = _printed_values(d[key])
    replaced, quiet = set(d["removed_facts_also_replaced"]), set(d["new_uncited_edited_lines"])
    shown["removed_facts"] = [(line, fact) for line, fact in zip(d["_removed_text_lines"], d["removed_facts"]) if line not in replaced or " DATE lost " not in fact][:LIST_LIMIT]
    shown["new_uncited"] = _vital_first([pair for pair in zip(d["new_uncited_lines"], d["new_uncited"]) if pair[0] not in quiet], tags)[:LIST_LIMIT]
    return shown


def _unexplained(changed: list[str], before: dict[str, Node], after: dict[str, Node], d: dict, tags: dict[int, str]) -> list[str]:
    """Return the changed records with an edit that no printed line of the comparison names, by its line or else by its tag. A line that a list cuts explains nothing."""
    shown = _printed_changes(d, tags)
    named: tuple[set[int], set[int]] = {line for line, _ in shown["removed_facts"] if line}, {line for line, _ in shown["new_uncited"]}
    cited: set[int] = set()
    tagged: dict[str, set[str]] = defaultdict(set)
    linked: dict[str, set[str]] = defaultdict(set)  # The IDs that stand in one message with an ID.
    for key in CHANGE_LISTS:
        for item in shown[key] if key != "removed_facts" else [fact for _, fact in shown[key]]:
            lines = _lines_of(item)
            named[0].update(lines[0])
            (cited if key in {"newly_cited", "further_cited"} else named[1]).update(lines[1])
            if not any(lines):
                tagged[item.partition(":")[0]].update(item.split(". ")[0].split())
            if key in {"new_family_links", "removed_facts"}:
                ids = item.ids if isinstance(item, _Told) else set(POINTER_RE.findall(item))
                for one in ids if len(ids) > 1 else ():
                    linked[one] |= ids

    def is_named(node: Node, side: int) -> bool:
        return any(n.line_no in named[side] for n in node.walk())

    def differing(one: list[Node], two: list[Node]) -> tuple[list[Node], list[Node]]:
        """Return the nodes that the other side lacks. Time stamps, program IDs and split texts do not count."""
        sides = [[(n.fingerprint() if n.children else (n.tag, n.value), n) for n in nodes] for nodes in (one, two)]
        left = []
        for nodes, other in (sides, sides[::-1]):
            same, rest = {}, []
            for text, _ in other:
                same[text] = same.get(text, 0) + 1
            for text, n in nodes:
                if same.get(text):
                    same[text] -= 1
                elif n.tag not in {"CHAN", "RIN", "CONC", "CONT"} and not PROGRAM_TAG_RE.fullmatch(n.tag):
                    rest.append(n)
            left.append(rest)
        return left[0], left[1]

    def are_named(sides: tuple[list[Node], list[Node]], known: set[str]) -> bool:
        """Tell whether a line names each node, or another node with its tag."""
        found = {n.tag for side, nodes in enumerate(sides) for n in nodes if is_named(n, side)}
        return all(n.tag in known or n.tag in found for nodes in sides for n in nodes)

    def are_sources_told(twin: Node, one: list[Node], two: list[Node]) -> bool:
        """Tell whether the lists name each part that differs between the citations of a fact."""
        if twin.line_no in cited:
            return True
        further = any(n.line_no in cited for n in twin.children)
        for a in one:
            b = next((b for b in two if b.value == a.value), None)
            if b is None and not is_named(a, 0) or b is not None and not are_named(differing(a.children, b.children), set()):
                return False
            two = [n for n in two if n is not b]
        return further or all(is_named(n, 1) for n in two)

    def is_told(x: str, event: Node, twin: Node) -> bool:
        """Tell whether the lists name each part that differs between two versions of one fact."""
        whole = event.line_no in named[0] or twin.line_no in named[1] or twin.line_no in cited
        if not whole and flatten_conc(event).split() != flatten_conc(twin).split():
            return False
        if not event.children and not twin.children:
            return True
        # A line for the whole fact gives its value, date and place. Only a line about a citation tells of the sources.
        known = ({"DATE", "PLAC", "TYPE"} | NAME_PARTS if whole else set()) | (tagged[x] if event.tag in tagged[x] else set())
        sides = differing(event.children, twin.children)
        return are_named(sides, known | {"SOUR"}) and are_sources_told(twin, *([n for n in nodes if n.tag == "SOUR"] for nodes in sides))

    def is_explained(x: str) -> bool:
        old, new = before[x], after[x]
        if old.tag != new.tag:
            return False
        left, right = differing(old.children, new.children)
        own = flatten_conc(old) != flatten_conc(new)
        if not (left or right or own) or own and not any(top.line_no in named[side] for side, top in enumerate((old, new))) and old.tag not in tagged[x]:
            return False
        for tag in dict.fromkeys(n.tag for n in (*left, *right)):
            one, two = Node(0, x, old.tag, "", 0), Node(0, x, new.tag, "", 0)
            one.children, two.children = ([n for n in nodes if n.tag == tag] for nodes in (left, right))
            if tag in LINK_TAGS:
                pairs = [(a, b) for a in one.children for b in two.children if a.value.strip() == b.value.strip()]
                paired = {id(n) for pair in pairs for n in pair}
                if any(id(n) not in paired and n.value.strip() not in linked[x] and not is_named(n, side) for side, top in enumerate((one, two)) for n in top.children):
                    return False
            else:
                pairs, _ = _same_events(one, two, tag)
                paired = {id(n) for pair in pairs for n in pair}
                if any(id(n) not in paired and not is_named(n, side) and not (not side and tag in tagged[x]) for side, top in enumerate((one, two)) for n in top.children):
                    return False
            if not all(is_told(x, *pair) for pair in pairs):
                return False
        return True

    reused = {item.partition(":")[0] for item in d["id_reused"]}
    return [x for x in changed if x not in reused and not is_explained(x)]


def _comparison_result(d: dict) -> str:
    """Count the losses, the replacements and what is new in a comparison for the last line of the report."""
    stamps = len(d["dropped_program_tags"])
    counts = ((len(d["removed"]), "removed record", "removed records"), (len(d["removed_facts"]) - len(d["removed_facts_also_replaced"]) - stamps, "removed fact", "removed facts"),
              (stamps, "kind of program tags dropped", "kinds of program tags dropped"),
              (sum(len(d[key]) for key in ("changed_dates", "changed_places", "changed_names", "shortened_names", "lengthened_names", "changed_facts", "changed_uncited_values", "changed_cited_values", "changed_marks", "changed_source_titles", "changed_citations")), "replaced value", "replaced values"),
              (len(d["lost_sources"]), "lost source of a removed record", "lost sources of removed records"),
              (len(d["lost_facts_of_removed_records"]), "removed record with facts that no kept record holds", "removed records with facts that no kept record holds"),
              (len(d["redacted_names_in_text"]), "line with the name of a hidden person", "lines with the name of a hidden person"))
    new = ((len(d["added"]), "added record", "added records"), (len(d["id_reused"]), "ID with a possible different person", "IDs with a possible different person"),
           (sum(len(d[key]) for key in ("new_dangling", "new_duplicate_xrefs", "new_pointer_type_mismatches", "new_reciprocity_issues")), "new error", "new errors"),
           (sum(len(d[key]) for key in ("new_format_warnings", "new_chronology_warnings", "new_parent_age_review", "new_age_review", "new_conflicting_dates")), "new warning", "new warnings"),
           (len(d["new_privacy_review"]), "new person for privacy review", "new people for privacy review"),
           (len(d["left_privacy_review"]), "person no longer under privacy review", "people no longer under privacy review"))
    grown = ((len(d["added_facts"]), "added fact", "added facts"), (len(d["added_notes"]), "added note, picture or associate", "added notes, pictures or associates"), (len(d["newly_cited"]) + len(d["further_cited"]), "fact that gained a citation", "facts that gained a citation"), (d["_new_uncited_count"], "new fact without a citation", "new facts without a citation"),
             (len(d["new_family_links"]), "new family link", "new family links"))
    named, more = (", ".join(f"{count} {one if count == 1 else many}" for count, one, many in parts if count) for parts in (counts + new, grown))
    more = f" Since the baseline: {more}." if more else ""
    if named and not any(count for count, *_ in counts + new[1:]):
        named += ". The comparison found nothing removed or replaced"
    changed = len(d["changed"])
    limits = " Read the limits of this comparison above." if d["comparison_limits"] else ""
    if named:
        return f"{more} Compared with the baseline: {named}.{limits}"
    return (f"{more} The comparison found nothing removed or replaced" + (f", but {changed} record{'s' * (changed != 1)} changed" if changed else "") + f".{limits}")


def _by_kind(items: list[str]) -> list[str]:
    """Shorten each kind of warning that comes more than three times to its count and first lines. Rare kinds come first.

    Three examples stay if the texts differ, because the advice can name a date.
    """
    kinds = defaultdict(list)
    for item in items:
        kind = re.sub(r"\Aline \d+: ", "", item)
        kinds[re.sub(rf"(?:(?:@[^@\s]+@|\d+|\b(?:{'|'.join(MONTHS)})\b) ?)+", "#", kind)].append(item)
    shown = []
    for group in sorted(kinds.values(), key=len):
        if len(group) <= 3:
            shown += group
            continue
        same = len({item.partition(": ")[2] for item in group}) == 1
        shown += group[:2] if not same else []
        first, *rest = group if same else group[2:]
        lines = list(dict.fromkeys(m[1] for item in rest if (m := re.match(r"line (\d+)", item))))
        more = f" and {len(lines) - 8} more" if len(lines) > 8 else ""
        shown.append(f"{first} ({len(group)} of this kind, also on lines {', '.join(lines[:8])}{more})")
    return shown


UNCITED_LINK_RE = re.compile(r"(line \d+): (@[^@]+@|INDI line \d+) FAMC (@[^@]+@) has no citation")


def _short_child_link(item: str, name: Callable[[str], str]) -> str:
    """Give the line, the child and the family only, because the title of the list says the rest."""
    found = UNCITED_LINK_RE.match(item)
    return f"{found[1]}: {name(f'{found[2]}: FAMC').partition(': ')[0]}, child in {found[3]}" if found else item


ASIAN_LETTER_RE = re.compile(r"[\u0e00-\u0eff\u1100-\u11ff\u2e80-\ud7ff\uf900-\ufaff]")
STANDARD_REVIEW_RE = re.compile(r"(?<=: )(born (?:\d+|\(date hidden for privacy\))), without a death or burial\. Review privacy\.\Z")
UNASSESSED_REVIEW_RE = re.compile(r"()(?<=\)): no usable birth date and no confirmed death\. Review privacy\.\Z")


def _without_shared_reason(items: list[str], reason: re.Pattern) -> tuple[list[str], bool]:
    """Take a reason that two or more rows share out of each of them, and tell whether the text must give it once above the list."""
    shared = sum(bool(reason.search(item)) for item in items) > 1
    return [reason.sub(r"\1", item) for item in items] if shared else items, shared


def _short_couple_events(item: str) -> str:
    """Leave out what each line of this list repeats: the first line number, the kinds of detail and the advice."""
    line, _, text = item.partition(": ")
    text = re.sub(r" with a date, place(?: or note|, note, citation or media file)(?=,? and )", "", text.partition(". Review the events")[0])
    return f"{line}: {text.replace(f' ({line})', '', 1)}"


def print_report(rep: dict, d: dict | None) -> None:
    print(f"File: {rep['file']}")
    print(f"SHA-256: {rep['sha256']}")
    print(f"GEDCOM version: {rep['gedcom_version'] or 'unknown'}; HEAD.CHAR: {rep['head_char'] or 'none'}; "
          f"bytes decoded as {rep['encoding_detected']}")
    print("Records: " + ", ".join(f"{k}={v}" for k, v in rep["records"].items()))
    if rep["family_group_count"]:
        print(f"Family groups: {rep['family_group_count']}")

    empty: list[str] = []
    printed = 0
    counted: list[str] | None = None  # With a baseline, the lists of the whole tree give only their counts.

    def section(title, items, limit=LIST_LIMIT, keep=False, kinds=None, name=None, names=(), note=None):
        """Print a list. The privacy lists have no limit, because a person left out would stay in the shared copy."""
        if not items and not keep:
            empty.append(title)
            return
        nonlocal printed
        printed += 1
        if counted is not None:
            counted.append(f"{title.partition(' (')[0]} {len(items)}")
            return
        print(f"\n{title}: {len(items)}")
        if note:
            print(f"  {note}")
        if kinds and len(items) > 10:
            print(f"  By type: {', '.join(f'{kind} {count}' for kind, count in kinds.items())}")
        for it in items[:limit]:
            print(f"  - {it}")
        if limit is not None and len(items) > limit:
            print(f"  ... {len(items) - limit} more. Use --json for the full list.")
        # The lines keep the bare IDs, so a search for a line of the JSON still finds it.
        named_ids = [(it[:m.end()], name(it)[:m.end() - len(it)] if m.end() < len(it) else m[0]) for it in items[:limit] if name and (m := LEADING_IDS_RE.match(it))]
        if people := names or dict.fromkeys(shown for x, shown in named_ids if shown != x):
            print(f"  Names: {'; '.join(people)}")

    def named(items, name=rep["_name"]):
        return [*map(name, items[:40]), *items[40:]]

    def dated(items, source=rep):
        # A section shows 40 items.
        dates = source["_dates_of"](items[:40])
        return [_with_dates(it, dates) for it in items[:40]] + items[40:]

    def nothing_found():
        nonlocal printed
        if empty:
            print(f"\n{'The other' if printed else 'All'} {f'{len(empty)} lists are' if len(empty) > 1 else 'list is'} empty.")
        empty.clear()
        printed = 0

    def uncited(lines, items):
        """Put a line number before each item."""
        pairs = _vital_first(list(zip(lines, items)), rep["_uncited_tags"])
        return [item if item.startswith("line ") else f"line {number}: {item}" for number, item in pairs]

    def format_section(title, items):
        nonlocal printed
        if len(items) <= 40 or counted is not None:
            return section(title, items)
        printed += 1
        print(f"\n{title}: {len(items)}")
        for it in _by_kind(items):
            print(f"  - {it}")
        print("  Warnings of one kind share a line. Use --json for the full list.")

    def comparison():
        if "skipped" in d:
            section("Comparison skipped", d["skipped"])
            return
        print("\n== Diff vs baseline ==")
        section("Added records", d["added"])
        section("Removed records", d["removed"])
        section("Records with only a new change date", d["restamped"], 10)
        section("Changed version or character set", d["header_changes"])
        for title, other in (("Replaced birth, baptism, marriage, death and burial dates", False), ("Replaced dates of other events", True)):
            section(title, named([item for item in d["changed_dates"] if bool(OTHER_CHANGE_RE.search(item)) == other], d["_name"]))
        for title, other in (("Replaced birth, baptism, marriage, death and burial places", False), ("Replaced places of other events", True)):
            section(title, named([item for item in d["changed_places"] if bool(OTHER_CHANGE_RE.search(item)) == other], d["_name"]))
        section("Places with added parts", named(d["extended_places"], d["_name"]))
        section("Added facts of records that the baseline holds", named(d["added_fact_details"], d["_name"]), note="Check each against its source.")
        section("Added notes, pictures and associates", named(d["added_notes"], d["_name"]))
        section("Replaced names", d["changed_names"] + d["shortened_names"] + d["lengthened_names"])
        section("Replaced occupations, titles and other facts", named(d["changed_facts"] + d["changed_uncited_values"] + d["changed_cited_values"], d["_name"]))
        section("Replaced sex, register IDs, privacy marks and associates", named(d["changed_marks"], d["_name"]))
        section("Replaced source titles", d["changed_source_titles"])
        section("Replaced pages and quality marks, and transcripts", named(d["changed_citations"], d["_name"]))
        section("Facts that gained a citation", named(d["newly_cited"] + d["further_cited"], d["_name"]))
        edited = set(d["new_uncited_edited_lines"])
        fresh = [(line, item) for line, item in zip(d["new_uncited_lines"], d["new_uncited"]) if line not in edited]
        section("New uncited assertions", uncited([line for line, _ in fresh], [item for _, item in fresh]))
        if d["uncited_counts"]:
            facts, links = d["uncited_counts"]["facts"], d["uncited_counts"]["child_links"]
            print(f"\nFacts without a citation: {facts[0]} before, {facts[1]} now. Child links without a citation: {links[0]} before, {links[1]} now.")
        section("New family links", d["new_family_links"])
        section("New dangling references", d["new_dangling"])
        section("New duplicate XREFs", d["new_duplicate_xrefs"])
        section("New pointer target-type mismatches", d["new_pointer_type_mismatches"])
        section("New reciprocity issues", d["new_reciprocity_issues"])
        section("Possible different person under one ID", d["id_reused"])
        format_section("New format warnings", d["new_format_warnings"])
        section("New chronology warnings", dated(d["new_chronology_warnings"], d), name=d["_name"])
        section("New parent ages to review", dated(d["new_parent_age_review"], d), name=d["_name"])
        section("New ages to review", dated(d["new_age_review"], d), name=d["_name"])
        section("New birth or death dates that disagree", dated(d["new_conflicting_dates"], d), name=d["_name"])
        replaced = set(d["removed_facts_also_replaced"])
        section("Facts or citations removed", [fact.replace(" (baseline line", f" {value} (baseline line", 1) if value and "baseline line " in fact else
                                               fact if number is None or "baseline line " in fact else f"{f'{fact} {value}'.rstrip()} (baseline line {number})"
                                               for number, fact, value in zip(d["_removed_text_lines"], d["removed_facts"], d["removed_fact_values"])
                                               if number not in replaced or " DATE lost " not in fact], name=d["_name"])
        section("Sources lost with removed records", d["lost_sources"])
        section("Facts, notes and media lost with removed records (move what you need to the record that you keep)", d["lost_facts_of_removed_records"])
        section("New people for privacy review", d["new_privacy_review_people"], None)
        section("People no longer under privacy review", d["left_privacy_review"], None)
        section("Texts that still hold the old name of a hidden, renamed or removed person", d["redacted_names_in_text"], None)
        section("Changed, but no list above says how (compare both versions)", d["_unexplained"])
        section("Limits of this comparison", d["comparison_limits"])
        nothing_found()

    section("Parse problems", rep["parse_problems"])
    section("Duplicate XREFs", rep["duplicate_xrefs"])
    section("Dangling references", rep["dangling_references"])
    section("Pointer target-type mismatches", rep["pointer_type_mismatches"])
    section("Link reciprocity issues", rep["reciprocity_issues"])
    if "register_errors" in rep and d:
        section("Case register cross-check errors", rep["register_errors"])
    if "identical_files" in rep:
        print(f"\n{rep['identical_files']}")
    if d:
        # The line for the whole tree names the error lists without an entry too.
        (waiting, empty), (before, printed) = (empty, []), (printed, 0)
        comparison()
        empty, printed = waiting, before
        print("\n== Whole tree ==")
        counted = None if "skipped" in d else []
    format_section("Format warnings", rep["format_warnings"])
    section("Chronology warnings", dated(rep["chronology_warnings"]), name=rep["_name"])
    section("Parent ages to review", dated(rep["parent_age_review"]), name=rep["_name"])
    section("Ages to review", dated(rep["age_review"]), name=rep["_name"])
    section("Birth or death dates that disagree", dated(rep["conflicting_dates"]), name=rep["_name"])
    section("Events that one person or family holds twice", named(rep["repeated_events"]))
    section("Individuals with no family link", rep["unlinked_individuals"])
    section("People linked only as associates", rep["associates_only"], 10)
    section("Families with no members", rep["empty_families"])
    section("Family groups that no link joins to the largest one", rep["separate_family_groups"], 10)
    section("Assertions without SOUR citation", uncited(rep["uncited_assertion_lines"], rep["uncited_assertions"]), kinds=rep["citation_gaps_by_type"]["uncited_assertions"])
    section("Facts cited only to another family tree", rep["tree_only_facts"], 10, kinds=rep["citation_gaps_by_type"]["tree_only_facts"])
    # A page of another person's tree is no repair, and the list above names these facts.
    of_trees = {line: tag for item in rep["citations_without_page"] if (line := int(item[5:item.index(":")])) in rep["_tree_citation_lines"] for tag in [rep["_tree_citation_lines"][line]]}
    kinds = Counter(rep["citation_gaps_by_type"]["citations_without_page"])
    kinds.subtract(of_trees.values())
    section("Citations without a page or entry (a source with one document needs none)",
            [item for item in rep["citations_without_page"] if int(item[5:item.index(":")]) not in of_trees], 10, kinds=dict((+kinds).most_common()))
    people, shared = _without_shared_reason(rep["possibly_living_people"], STANDARD_REVIEW_RE)
    section(f"Possibly living (recent birth, christening or baptism: within {rep['privacy_years']} years, on or after {rep['privacy_cutoff']})",
            people, None, keep=bool(rep["privacy_note"]), note=shared and "Each row that ends with the birth is of a person without a death or burial. Review privacy.")
    if rep["privacy_note"] and counted is None:
        print(f"  {rep['privacy_note']}")
    people, shared = _without_shared_reason(rep["privacy_not_assessed_people"], UNASSESSED_REVIEW_RE)
    section("Not assessed for privacy (no usable birth date, no confirmed death)", people, None, note=shared and "Review privacy.")
    section("Not counted for privacy (no birth date and no death, but an own event before the privacy window)", rep["historic_by_own_event"], 10)
    section("Family events of people who may be living", [_short_couple_events(item) for item in rep["living_couple_events"]], None)
    if rep["living_couple_events"] and counted is None:
        print("  Review the events and notes before you share the tree.")
    section("Contact details, identity numbers, DNA and medical facts", rep["contact_details"], None)
    section("Notes that give a birth within the privacy window", rep["births_in_notes"], None)
    section("Notes that may speak of a living person", rep["living_people_in_notes"], None)
    section("Hidden people whose record still holds details", rep["hidden_records_with_details"], None)
    section("Records marked confidential or private", rep["restricted_records"], None)
    section("Files with a full path on one computer", rep["full_file_paths"], 10)
    links = rep["uncited_child_links"]
    section("Child links with no citation on the link, the family or the birth", [*(_short_child_link(it, rep["_name"]) for it in links[:40]), *links[40:]])
    section("Families with fewer children linked than recorded", rep["children_to_find"], names=rep["_names_in"](rep["children_to_find"][:40]))
    section("Families with more children linked than recorded", rep["more_children_than_recorded"], names=rep["_names_in"](rep["more_children_than_recorded"][:40]))
    section("Possible duplicate people", rep["possible_duplicates"], names=rep["_names_in"](rep["possible_duplicates"][:40], True))
    section("Possible duplicate sources", rep["possible_duplicate_sources"])
    section("Source records that nothing cites (cite each where you used it)", rep["uncited_sources"], 10)
    if "register_errors" in rep:
        if not d:
            section("Case register cross-check errors", rep["register_errors"])
        # The comparison does not hold these warnings.
        lists, counted = counted, None
        section("Case register cross-check warnings", rep["register_warnings"])
        counted = lists
    if counted:
        print(f"\nNot printed here: {', '.join(counted)}. Run the check without --baseline to read these lists.")
    nothing_found()


def _settle_privacy(rep: dict, d: dict | None, settled: set[str]) -> None:
    """Take the people whose birth the case register puts before the privacy window out of the lists for privacy."""
    left = [any(item.startswith(f"{x} ") for x in settled) for item in rep["privacy_not_assessed_people"]]
    for key in ("privacy_not_assessed", "privacy_not_assessed_people"):
        rep[key] = [item for item, gone in zip(rep[key], left) if not gone]
    unassessed, by_xref = rep["_unassessed"] - settled, {r.xref: r for r in rep["_roots"] if r.xref}
    rep["living_couple_events"] = [item for r in rep["_roots"] if r.tag == "FAM" and (item := _living_couple_events(r, rep["_living"], unassessed, int(rep["privacy_cutoff"][:4]), by_xref))]
    if d and "skipped" not in d:
        kept = [(x, item) for x, item in zip(d["new_privacy_review"], d["new_privacy_review_people"]) if x not in settled]
        d["new_privacy_review"], d["new_privacy_review_people"] = [x for x, _ in kept], [item for _, item in kept]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("gedcom", type=Path)
    ap.add_argument("--baseline", type=Path, help="earlier version of the same file for a semantic diff")
    ap.add_argument("--case-dir", type=Path, help="optional case directory to cross-check REFN person_ids and relationship-register.csv")
    ap.add_argument("--kinship", nargs=2, metavar=("ID", "ID"),
                    help="say how two people are related, with the path, the shared ancestors and each link without a citation. "
                         "An ID can also be a register ID in REFN, such as P-0001")
    ap.add_argument("--list-gaps", metavar="ID",
                    help="list each known ancestor of a person whose father or mother is missing, the nearest generation first. "
                         "The ID can also be a register ID in REFN")
    ap.add_argument("--privacy-years", type=int, default=SHARING_YEARS,
                    help=f"positive review window for births, christenings and baptisms (default {SHARING_YEARS} years, the rule for sharing a tree)")
    ap.add_argument("--list-sources", nargs="*", metavar="ID",
                    help="list the sources the tree already cites, for all records or for the given people and their families. "
                         "An ID can be a record ID or the register ID of a person in REFN, such as P-0001. A name lists the IDs of the people who have it. "
                         "Without an ID, the text shows the first five facts for each page")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv)
    if args.privacy_years <= 0:
        ap.error("--privacy-years must be positive")
    unicode_out = codecs.lookup(getattr(sys.stdout, "encoding", None) or "utf-8").name.startswith("utf")
    if not unicode_out and sys.stdout.errors == "strict" and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    if args.kinship or args.list_gaps:
        option, key = ("--kinship", "kinship") if args.kinship else ("--list-gaps", "gaps")
        if args.baseline or args.case_dir or args.list_sources is not None or args.kinship and args.list_gaps:
            ap.error(f"{option} works alone")
        try:
            text, encoding, raw, _ = read_text(args.gedcom)
            roots, problems, _ = parse(text)
            found = kinship(roots, *args.kinship, args.privacy_years) if args.kinship else list_gaps(roots, args.list_gaps, args.privacy_years)
        except (OSError, ValueError) as exc:
            print(f"Cannot {'name the kinship' if args.kinship else 'list the ends of the lines'}: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps({key: found, "parse_problems": problems}, indent=2, ensure_ascii=not unicode_out))
        else:
            (print_kinship if args.kinship else print_gaps)(found)
        if issue := _charset_warning(roots, encoding, raw):
            print(f"Warning: {issue}", file=sys.stderr)
        elif "invalid" in encoding:
            print(f"Warning: some lines hold bytes that are not UTF-8, first at line {_invalid_utf8_lines(raw)[0]}. Names can show wrong letters. "
                  "Restore the text from the original file.", file=sys.stderr)
        for problem in problems:
            print(f"This answer may be incomplete: {problem}", file=sys.stderr)
        return 1 if problems else 0

    if args.list_sources is not None:
        if args.baseline or args.case_dir:
            ap.error("--list-sources works alone")
        try:
            text, encoding, raw, _ = read_text(args.gedcom)
            roots, problems, _ = parse(text)
            sources = list_sources(roots, args.list_sources, args.privacy_years)
        except (OSError, ValueError) as exc:
            print(f"Cannot list sources: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps({"sources": sources, "parse_problems": problems}, indent=2, ensure_ascii=not unicode_out))
        else:
            print_sources(sources, None if args.list_sources else 5)
        if (encoding.startswith("latin-1") or "declared in" in encoding) and (issue := _charset_warning(roots, encoding, raw)):
            print(f"Warning: {issue}", file=sys.stderr)
        elif "invalid" in encoding:
            bad = _invalid_utf8_lines(raw)
            print(f"Warning: {len(bad)} line(s) hold bytes that are not UTF-8, first at line {bad[0]}. Names can show wrong letters. "
                  "Restore the text from the original file.", file=sys.stderr)
        for problem in problems:
            print(f"List may be incomplete: {problem}", file=sys.stderr)
        return 1 if problems else 0

    role = "input"
    try:
        register = _registered_people(args.case_dir.expanduser().resolve()) if args.case_dir else None
        rep = analyze(args.gedcom, args.privacy_years, register=register)
        role = "baseline"
        old = analyze(args.baseline, args.privacy_years, register=register) if args.baseline else None
    except (OSError, UnicodeError) as exc:
        print(f"Cannot read GEDCOM {role}: {exc}", file=sys.stderr)
        return 2
    rep["format_warnings"] = _open_format_warnings(rep)
    d = diff(old, rep) if old else None
    if old and old["sha256"] == rep["sha256"]:
        rep["identical_files"] = (f"Both files are identical (same bytes): {old['file']} and {rep['file']}. "
                                  "Check that you named the right baseline.")
    if args.case_dir:
        settled: set[str] = set()
        reg_errors, reg_warnings = check_case_registers(rep["_roots"], args.case_dir.expanduser().resolve(), args.privacy_years, settled, rep["_open"])
        if settled:
            _settle_privacy(rep, d, settled)
        rep["register_errors"] = reg_errors
        rep["register_warnings"] = reg_warnings

    errors = sum(len(rep.get(key, ())) for key in (
        "parse_problems", "dangling_references", "duplicate_xrefs", "pointer_type_mismatches", "reciprocity_issues", "register_errors"))
    errors += len(d.get("skipped", ())) if d else 0
    code = 1 if errors else 0
    warnings = sum(len(rep.get(key, ())) for key in ("format_warnings", "chronology_warnings", "parent_age_review", "age_review", "conflicting_dates", "register_warnings"))
    meaning = "Correct the errors above, then run the check again." if errors else "No errors. Review the warnings and the lists above."
    living, unassessed = len(rep["possibly_living"]), len(rep["privacy_not_assessed"])
    contacts = len({item.partition(":")[0] for item in rep["contact_details"]})
    open_items = []
    if living or unassessed or contacts:
        open_items = [f"{living} {'person' if living == 1 else 'people'} who may be living, {unassessed} not assessed, "
                      f"{contacts} contact line{'s' * (contacts != 1)}"]
    for key, one, many in (("restricted_records", "mark as confidential or private", "marks as confidential or private"),
                           ("births_in_notes", "note line with a recent birth", "note lines with a recent birth"),
                           ("living_people_in_notes", "note line that may speak of a living person", "note lines that may speak of a living person"),
                           ("hidden_records_with_details", "hidden record with details", "hidden records with details"),
                           ("full_file_paths", "full file path", "full file paths"),
                           ("living_couple_events", "family with events of people who may be living", "families with events of people who may be living")):
        if rep[key]:
            open_items.append(f"{len(rep[key])} {one if len(rep[key]) == 1 else many}")
    if open_items:
        meaning += f" Before you share: {', '.join(open_items)}."
    if d and "skipped" not in d:
        meaning += _comparison_result(d)
    sentence = f"Result: {errors} error{'s' * (errors != 1)}, {warnings} warning{'s' * (warnings != 1)}. Exit code {code}: {meaning}"
    if args.json:
        out = {k: v for k, v in rep.items() if not k.startswith("_")}
        out["dates_in_warnings"] = rep["_dates_of"]([it for key in ("chronology_warnings", "parent_age_review", "age_review", "conflicting_dates") for it in rep[key]])
        if d:
            out["diff"] = {k: v for k, v in d.items() if not k.startswith("_")}
        out["summary"] = {"errors": errors, "warnings": warnings, "exit_code": code, "sentence": sentence}
        print(json.dumps(out, indent=2, ensure_ascii=not unicode_out))
    else:
        print_report(rep, d)
        print(f"\n{sentence}")
    return code


if __name__ == "__main__":
    # One run builds one tree and ends, so a search for unused objects only costs time.
    gc.disable()
    sys.exit(main())
