#!/usr/bin/env python3
"""Audit genealogy case CSV registers for integrity and corroboration discipline.

Stdlib only. Validates referential integrity, malformed CSV rows, duplicate IDs,
independence_group backing, GPS conclusion status discipline, stored hashes of
local case files, birth and death dates, login keys in links, and the search log
without declaring historical truth. Compares the grades and kinship headings in final-report.md with
the registers and says when it found no such report. Compares grades beside claim
and relationship IDs in report.html too. Lists the people a report names by ID
or by full name whom the person register does not mark deceased. Reads name variants
and names with the surname first too. Lists blocked and partial searches. Counts
uncited leads without a source group and says when a case has no search log. Names
other report files that it did not check, and saved files that no register row
names. Use --report to check another report file, such as a copy for a relative.
Names IDs in a rationale that no register holds, links graded above their claim,
and one claim that stands twice with different grades. A rationale settles a conflict
or a shared scan only if it names each artifact with a reason. Notes list events with
several people that the date checks skip, and spreadsheet copies newer than their register.
Questions dates after today, lives over 105 years and marriages under 14. Notes name event
types in other languages, copies of a register, missing columns and merged people in a report.
Lists artifacts whose file lies outside the case folder, and claims without a text or people.
Questions merges into a missing person, merges in a circle, and parent links in a circle.
Finds living people also by names in another case, with one of two surnames, or split over table cells.
Names spreadsheet error values, damaged letters in names, dates that lost their century, sorted
days that differ from the written date, and scans that the scan log names but not as read.
Questions claims whose text or records are about other people, births that rest on older records,
and report rows with another date, person or artifact than the registers. Notes name people entered
twice, deaths without a source, empty template parts of a report and second scan logs.
Compares the dates, events, names, artifacts and search results in the tables of final-report.md and
report.html with the registers, the date of a sentence with its claim, and the grade of a range of claims.
Questions a claim with another date than its event, links that cite the claim of another pair, a grandparent
entered as a parent, and a birth_estimate or death_estimate far from its event. Notes name record dates and call
numbers that a spreadsheet changed, and saved search results without a register row.
Counts one scan as one source if its links differ only in the zoom or position of a known viewer. Questions one
image that records of different years cite, and an exact birth date that rests only on an age. Lists each site
whose newest search is blocked or partial, with the blocker, the next step and the day when it last worked.
A text of such a search that can name a living person shows only the ID of the search.
Questions a quotation in the report that gives another name, number or trade than the saved reading of its
artifact, and an estimated year that does not fit an event or a child. Notes name events and relationships that
stand in two rows. Gives the line of the report where the name of each possibly living person stands.
Counts a group label in the scan log, such as 008-009, as its images, by the same rule as scan_log.py.
Notes name register cells with citation marks that an AI chat left, by the same rule as build_pdf.py.
One note names the relationship types that the audit does not know and the event types that look misspelled, because it did not check those rows.
Questions an artifact whose path opens only inside an AI chat. Notes question a parent link, a life
and a marriage by baptisms and burials if the case holds no birth or death, unless the notes call the baptism adult or late. They name unknown IDs and chat marks in research-state.md, and a biological tie written in another language.
Questions a search dated after today. Lists the claims with an open next action by ID, without the text.
Compares a month, a year or a label such as "Born:" beside a claim, the birth and death columns of a people table and the life
years in a heading with the events, and the direction of a parent link in a sentence with its register row. Notes name
Probable claims that rest on one index, lines that give a living person by the first name alone, two marriages of
one couple over a year apart, and a wrong birth or death date after a full name in a paragraph without a claim tag.
Compares the life dates in a people table and the date in a claims table with the events. One note names verified records
whose row still holds parts of a search lead. Ends a clean audit with the people to review before you share the report.
Compares a chronology row with the event of its one claim. A note names life years in brackets after a full name that
do not fit the events. Names a checked record without a source group once, with the rows that declare a group for it.
Questions a parent link that turns round the parent and child of its claim. Notes name the lines of final-report.md that hold
contact details, private links or the birth date of a living person, without the text. Register messages leave out the dates of
people who can be living. Reads a marriage or death from a note in the margin of an older record as supported.
Questions a row of online-changes.md that waits for a change whose claim or link is not Proven or Probable, a link left Unresolved
beside a Proven claim about the same two people, a report sentence that states an open claim as a fact, and a section that
calls a claim free of contradictions when its register row lists some. Leaves a row with a cell too many out of the checks, and says so.
Reads dates spelled out in Portuguese. Compares a birth or death claim also with an event that cites no claim but shares its
artifact. Notes name an old grade in research-state.md, and artifact rows with the same title and path.

Also supports scaffolding a new case folder with --init (refuses to write inside
this skill repository to keep private family data out of git checkouts).

Usage:
  python3 scripts/evidence_audit.py --case-dir ~/family-cases/my-case
  python3 scripts/evidence_audit.py --case-dir ~/family-cases/my-case --json --strict
  python3 scripts/evidence_audit.py --case-dir ~/family-cases/my-case --report ~/family-cases/my-case/report-for-maria.md
  python3 scripts/evidence_audit.py --init --case-dir ~/family-cases/my-case
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import os
import re
import shlex
import sys
import unicodedata
import urllib.parse
from bisect import bisect_left, bisect_right
from collections import Counter
from difflib import SequenceMatcher, get_close_matches
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from html.parser import HTMLParser
from itertools import accumulate, product
from pathlib import Path, PurePosixPath
from typing import Callable, Iterable, NamedTuple

REGISTER_SCHEMAS: dict[str, list[str]] = {
    "person-register.csv": [
        "person_id", "preferred_label", "living_status", "names_as_written",
        "normalized_name_variants", "birth_estimate", "death_estimate", "places",
        "historical_jurisdictions", "relatives_as_reported", "occupation_or_status",
        "confession_or_community_as_recorded", "source_artifact_ids",
        "candidate_status", "merge_or_split_rationale", "notes",
    ],
    "artifact-register.csv": [
        "artifact_id", "captured_at", "source_title", "source_url_or_path",
        "source_type", "repository_or_archive", "archival_reference", "record_date",
        "place_as_written", "language_script", "person_ids", "names_as_written",
        "summary", "provenance_level", "directness", "originality",
        "independence_group", "legibility", "access_notes", "sha256",
        "related_claim_ids", "reliability_notes", "status",
    ],
    "claims-register.csv": [
        "claim_id", "claim_text", "subject_person_ids", "claim_type",
        "artifact_ids", "supporting_independence_groups",
        "contradicting_artifact_ids", "status", "confidence", "rationale",
        "next_action",
    ],
    "relationship-register.csv": [
        "relationship_id", "person_a_id", "relationship_type", "person_b_id",
        "biological_legal_household", "claim_ids", "supporting_artifact_ids",
        "contradicting_artifact_ids", "independence_groups", "status",
        "confidence", "rationale",
    ],
    "search-log.csv": [
        "search_id", "timestamp", "target_person_ids", "research_goal", "query",
        "language_locale", "source_or_domain", "filters", "result_status",
        "artifact_ids", "blocker", "next_step",
    ],
    "artifact-region.csv": [
        "region_id", "artifact_id", "claim_ids", "image_path", "locator", "box",
        "rotation", "label", "reading", "translation", "reader", "notes",
    ],
    "event-register.csv": [
        "event_id", "person_ids", "event_type", "date_as_written", "calendar",
        "date_sorted", "place_id", "claim_ids", "artifact_ids", "status", "notes",
    ],
    "place-register.csv": [
        "place_id", "name_as_written", "period_jurisdiction", "modern_name",
        "latitude", "longitude", "precision", "source", "notes",
    ],
}

REQUIRED_COLUMNS: dict[str, set[str]] = {
    "person-register.csv": {"person_id"},
    "artifact-register.csv": {
        "artifact_id", "independence_group", "directness", "originality",
        "related_claim_ids", "status",
    },
    "claims-register.csv": {
        "claim_id", "artifact_ids", "supporting_independence_groups",
        "contradicting_artifact_ids", "status", "rationale",
    },
    "relationship-register.csv": {
        "relationship_id", "person_a_id", "person_b_id", "claim_ids",
        "supporting_artifact_ids", "contradicting_artifact_ids",
        "independence_groups", "status", "rationale",
    },
}

# Older cases lack these files. Audit them only when present.
OPTIONAL_COLUMNS: dict[str, set[str]] = {
    "artifact-region.csv": {"region_id", "artifact_id", "image_path", "box"},
    "event-register.csv": {"event_id", "person_ids", "event_type", "status"},
    "place-register.csv": {"place_id", "name_as_written"},
}

# Without one of these columns, the audit runs but skips the checks named here.
COLUMN_CHECKS: dict[str, dict[str, str]] = {
    "person-register.csv": {"living_status": "living people", "candidate_status": "merged and excluded people",
                            "birth_estimate": "estimates of birth", "death_estimate": "estimates of death"},
    "artifact-register.csv": {"provenance_level": "direct records behind a Proven grade", "source_url_or_path": "files and links",
                              "archival_reference": "one entry cited twice", "sha256": "stored hashes"},
    "claims-register.csv": {"claim_text": "claims that stand twice", "subject_person_ids": "claims about other people"},
    "relationship-register.csv": {"relationship_type": "parents and spouses",
                                  "biological_legal_household": "the age and the number of birth parents"},
    "event-register.csv": {"date_sorted": "all comparisons of dates", "date_as_written": "the year of a sorted date", "calendar": "Julian dates"},
}

# Supports both the canonical 5 GPS statuses and ex-USSR corroboration aliases.
GPS_STATUSES = {"proven", "probable", "possible", "unresolved", "disproven"}
COMPAT_STATUSES = {
    "hypothesis", "single-source", "corroborated", "strongly-corroborated",
    "contradicted",
}
VALID_STATUSES = {""} | GPS_STATUSES | COMPAT_STATUSES
CORROBORATED_STATUSES = {"proven", "corroborated", "strongly-corroborated"}
DIRECT_REQUIRED_STATUSES = {"proven", "strongly-corroborated"}
SINGLE_CHAIN_STATUSES = {"probable", "single-source"}
GRADE_RANK = {"possible": 1, "hypothesis": 1, "probable": 2, "single-source": 2} | dict.fromkeys(CORROBORATED_STATUSES, 3)
LINK_RANK = GRADE_RANK | {"unresolved": 0, "disproven": -1, "contradicted": -1}
TRANSLATED_GRADE_RE = re.compile(
    r"(?:udowodnion|dowiedzion|prawdopodobn|możliw|nierozstrzygnięt|niewyjaśnion|obalon)[yaei]|(?:доказан|подтвержд[её]н|вероятн|возможн|опровергнут|не решен|невыяснен)[а-я]{0,2}"
    r"|(?:доведен|підтверджен|ймовірн|імовірн|можлив|спростован|не вирішен|нез.ясован)[а-яі]{0,2}|bewiesen|nachgewiesen|wahrscheinlich|möglich|ungeklärt|ungelöst|widerlegt"
    r"|prouvée?|non résolue?|réfutée?|probad[oa]|posible|no resuelt[oa]|refutad[oa]|provat[oa]|probabile|possibile|irrisolt[oa]|non risolt[oa]|confutat[oa]"
    r"|comprovad[oa]|(?:não )?provad[oa]|provável|possível|não resolvid[oa]|por resolver|bewezen|waarschijnlijk|mogelijk|onopgelost|weerlegd|prokázán[oay]?|pravděpodobn[ýáéě]|možn[ýáéá]|bevisad|sannolik|möjlig", re.I)
GRADE_ADVICE = ("Write Proven, Probable, Possible, Unresolved or Disproven. "
                "Until then the audit skips the grade checks of this row.")
VALID_CONFIDENCE = {"", "low", "moderate", "high"}
DIRECT_ORIGINALS = {"original", "image-of-original", "official-extract"}
PLACEHOLDERS = {"", "?", "-", "unknown", "unverified", "n/a", "none", "null", "tbd", "–", "—", "...", "…",
                "n.a.", "tbc", "not known", "неизвестно", "невідомо", "нет", "nieznane", "brak", "unbekannt", "keine"}
# In independence_group these words name no chain. Other fields can use them for something else.
NO_GROUP_WORDS = set((
    "not recorded|not assigned|not determined|not stated|unassigned|undetermined|unclear|to check|to be checked|to do|todo|pending|no data|no group|#n/a|nan"
    "|nieznana|nieznany|nieustalone|nieustalona|do sprawdzenia|do ustalenia|brak danych|неизвестна|неизвестен|неизвестный|не известно|не указано|не указана|нет данных"
    "|проверить|уточнить|невідома|невідомий|не вказано|немає даних|перевірити|unbekannte|keine angabe|keine angaben|zu prüfen|offen|inconnu|inconnue|à vérifier"
    "|onbekend|desconocido|desconocida|por verificar|desconhecido|desconhecida|sconosciuto|sconosciuta|da verificare|okänd|okänt|ukendt|ukjent"
    "|neznámý|neznámá|neznámé|neznámy|tuntematon|ismeretlen|necunoscut|nežinoma|nezināms|teadmata|άγνωστο").split("|"))
# A spreadsheet writes #NAME? or #REF! for a cell that it cannot work out, also in the user's language.
SHEET_ERROR_RE = re.compile(r"#(?:[¿¡]?[^\W\d_a-zà-öø-ÿ]{2,12}[!?]|N/A|N/D!?|Н/Д|NV|¡?[^\W\d_a-z]{2,6}/0!)")
DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d"
DASH_FOLD = str.maketrans(dict.fromkeys(DASHES, "-"))
# Cyrillic letters that look like Latin ones, after casefold.
LOOKALIKE_FOLD = str.maketrans("авекмнорстухіјѕ", "abekmhopctyxijs")
# Words that name a level of a reference. Any other word can name the archive.
LEVEL_WORDS = set(
    "fond fonds fonda op opis inventory delo unit file folio fol leaf list ob act akt aktu page pp volume vol no nr "
    "series ser item box roll film image frame entry record book sygn poz str "
    "fols folios ff leaves sheet sheets acts pages vols volumes nos numbers items boxes rolls films images frames "
    "entries records books files units "
    "bd band bestand bl blatt seite akte karta strona teczka zespół liasse registre feuille acte vue busta foglio atto "
    "legajo libro foja byla lapas "
    "фонд фонда опись описи оп дело дела дд ед хр лист листа листы листов лл об акт акта акты стр страница страницы "
    "том тома кн книга книги запись записи спр справа справи арк аркуш аркуші".split()
)
SHA256_RE = re.compile(r"[0-9a-f]{64}")
ROTATIONS = {"", "0", "90", "-90", "180"}
PLACE_PRECISIONS = {"building", "settlement", "parish", "district", "region"}
SORTED_DATE_RE = re.compile(r"\d{4}(?:-\d{2}(?:-\d{2})?)?")
MAX_FIELD_CHARS = 2**31 - 1  # A long transcription passes the csv default. Windows accepts no higher limit.
UNVERIFIED_MARK = "original unverified"  # register_search.py writes it for each lead.
TREE_NOUNS = set("tree trees drzewo drzewa древо древа дерево stammbaum stammbäume arbre arbres árbol arbol árboles albero alberi stamboom stambomen "
                 "árvore árvores släktträd slektstre stamtræ sukupuu családfa ancestral".split())
TREE_SITES = {"wikitree", "geni", "geneanet"}  # A "Geneanet copy" can show a record, so the word copy leaves the label open.
# A label made only of these words names a user tree. "Register image found through a user tree" does not.
TREE_WORDS = TREE_NOUNS | set(
    "a an the of on by from and my online web website internet site page user users member members public private shared "
    "family genealogy genealogical genealogic contributed submitted uploaded collaborative compiled derivative unsourced "
    "ancestry com org myheritage heritage geni wikitree familysearch geneanet findmypast gedmatch gedcom copy "
    "genealogiczne rodzinne internetowe użytkownika семейное родословное генеалогическое онлайн пользователя интернет "
    "пользовательское родинне сімейне генеалогічне родовідне користувача familien généalogique famille en ligne "
    "profile profiles profil profils profilo perfil профиль профіль file genealógico genealogico genealógicos genealogici genealógica familiar familiare "
    "famiglia familia família de di da del en línea linea família pubblico público público openbare publieke persoonlijke usuario utente gebruiker".split())
SCAN_PATH_RE = re.compile(r"(?:^|;)\s*scan=([^;]+)")
SNAPSHOT_RE = re.compile(r"(?:^|;)\s*snapshot=([^;]+)")
MULTIPAGE_RE = re.compile(r"\.(?:pdf|djvu?|tiff?|zip|cbz)(?!\w)", re.I)
EXPORTED_RE = re.compile("export|eksport|экспорт|експорт", re.I)
JULIAN_RE = re.compile(
    r"\W*(?:(?:kalendarz\w{0,3}|kalendář\w{0,3}|kalender\w{0,2}|calendar|calendario|calendrier|календар\w{0,3}|według|wg|nach|dem|im|in|the|po|w|по|за|в"
    r"|styl\w{0,2}|style|stil|estilo|стил\w{1,3}|calendarul|kalendar\w{0,2}|kalendor\w{0,4}|kalendār\w{0,2}|ημερολόγιο|το|russian|orthodox|church|православн\w{2,3}|prawosławn\w{1,3})[\s,]{1,3}){0,5}"
    r"(?:(?:@#d)?julian|juliań|juliá|juliaan|julien|giulian|jul\.|юлиан|юліан|юл\.|old style\b|o\. ?s\.|star(?:y|ego|ym) styl|st\. ?st\.|ст\. ?ст(?:\.|иль)"
    r"|стар(?:ый|ий|ого|ому|им|ом) стил|alter stil\b|altem stil\b|a\. ?st\.|estilo antiguo\b|antiguo estilo\b"
    r"|iulian|stil(?:ul)? vechi|ιουλιαν|παλαιό\w? ημερολ|παλιό ημερολ|јулијан|julijan|julijaus|jūlija kalend|juliaani|juuliuse|стар(?:и|ия)? стил|stari stil|starý styl|starý štýl"
    r"|gam(?:la|mal|mel) stil|vana (?:kalend|stiil)|vecais stil|vecā stil|sen(?:asis|ojo|uoju|as) stili|vanha(?:n)? luku|vanha(?:n)? kalent)")
NEW_STYLE_RE = re.compile(r"greg|григ|new style|\bн\. ?ст|нов\w{0,4}\.? ст|now\w{0,4} styl|neue\w? stil|\bn\. ?s(?:t)?\.|stil(?:ul)? nou|\bny(?:a|tt)? stil|novi stil|νέο\w? ημερολ|uus kalend|nauj\w+ stili")
# "5/17 May" and "24 April (6 May)" give the Julian and the Gregorian day. "5/17/1879" is one date.
DOUBLE_DAY_RE = re.compile(r"(?<![\d./])(\d{1,2})(?:\.?\s[^\W\d_]{3,12}\.?|\s?\.\s?\d{1,2}\.?)?\s?[/(\[]\s?(\d{1,2})(?![\d/])")
SPREADSHEET_DATE_RE = re.compile(
    r"[^\W\d_]{3,4}\.?[- ]\d\d|\d{1,2}[/.]\d{1,2}[/.]\d{2,4}|\d{1,2}-[^\W\d_]{3,4}\.?(?:-\d{2,4})?|\d{1,2}-\d{4}|\d{5}")
# Excel rewrites "15 March 1905" as 15-Mar-05 and "March 1925" as Mar-25.
SHORT_YEAR_RE = re.compile(r"(?:\d{1,2}-)?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)-\d\d", re.I)
RITES = {"baptism": "birth", "christening": "birth", "burial": "death", "cremation": "death"}
LIFE_EVENTS = {
    "marriage", "wedding", "divorce", "census", "residence", "occupation", "immigration", "emigration", "naturalization", "naturalisation",
    "confirmation", "ordination", "education", "graduation", "first communion", "retirement"}
# In "birth (civil register)" and "death: hospital" the first word names the event.
EVENT_REMARK_RE = re.compile(rf"([^(\[:;,]{{2,40}}?)\s{{0,3}}(?:[(\[:;,]|\s[{DASHES}-]\s)\s{{0,3}}(.*)", re.S)
COMPARED_EVENTS = sorted({"birth", "death", *RITES, *LIFE_EVENTS})
# These words only look like one of them.
OTHER_EVENTS = {*COMPARED_EVENTS, "migration", "miscarriage", "reburial", "remarriage"}
# These remarks give the event to another person, or the date to another act.
OTHER_EVENT_RE = re.compile(
    r"\b(?:of|sons?|daughters?|child\w*|wife|husband|spouse|father|mother|parents?|brother|sister|widow\w*|heir|witness\w*|god\w+|sponsor|informant|declarant|midwife"
    r"|register(?:ed|ing)|registration|certificate|issued|copy|notice|announce\w*|obituary|notification|anniversary|delayed|reburial|moved|transfer\w*|lds|proxy|posthumous"
    r"|birth|death|marriage|burial|baptism|synów?|syna|córk\w*|dzieck\w*|dzieci|żon\w*|męża|mąż|ojc\w*|ojciec|matk\w*|brat\w*|siostr\w*|świad\w*|chrzest\w*|zgłosz\w*|odpis\w*"
    r"|сын\w*|доч\w*|реб[её]н\w*|дет[иь]\w*|жен[аыу]|муж\w*|от[е]?ц\w*|мат[ьи]\w*|брат\w*|сестр\w*|свидет\w*|кр[её]стн\w*|восприемн\w*|син\w*|дитин\w*|дружин\w*|чоловік\w*"
    r"|батьк\w*|свід\w*|хрещен\w*|sohn\w*|tochter|töchter|kind\w*|ehefrau|frau|ehemann|mann|vater\w*|mutter\w*|bruder\w*|schwester|zeug\w*|pat(?:e|in|en)|fils|fille"
    r"|enfant\w*|femme|mari|père|mère|témoin|hij[oa]s?|esposa|padre|madre|testigo)\b", re.I)
# Words that name a birth or a death, but keep the event out of the date checks.
VITAL_WORDS = dict.fromkeys(
    ("born", "geburt", "geboren", "urodzenie", "urodziny", "рождение", "родился", "родилась", "народження", "народився", "народилася",
     "naissance", "né", "née", "nascita", "nato", "nata", "nacimiento", "nascimento", "geboorte", "födelse", "fødsel", "född", "født",
     "narození", "narozen", "narodziny", "narodenie", "naștere", "naştere", "nașterea", "născut", "născută", "születés", "született", "gimimas", "gimė", "dzimšana",
     "dzimis", "dzimusi", "sünd", "sündimine", "sündinud", "γέννηση", "γεννηση", "γεννήθηκε", "rođenje", "rođen", "rođena", "рођење", "рођен", "рођена", "rojstvo",
     "раждане", "роден", "родена", "раѓање", "syntymä"), "birth") | dict.fromkeys(
    ("died", "tod", "gestorben", "zgon", "śmierć", "смерть", "умер", "умерла", "помер", "померла", "décès", "mort",
     "morte", "muerte", "defunción", "fallecimiento", "óbito", "falecimento", "overlijden", "overleden", "död", "død", "dödsfall", "dødsfall",
     "úmrtí", "úmrtie", "smrt", "smrť", "deces", "decesul", "decedat", "decedată", "moarte", "halál", "haláleset", "halálozás", "meghalt", "elhunyt", "mirtis", "mirė",
     "nāve", "miris", "mirusi", "surm", "surnud", "θάνατοσ", "θανατοσ", "απεβίωσε", "umro", "umrla", "смрт", "умро", "умрла", "смърт", "почина", "kuolema"), "death")
# Words for a baptism, a burial or a marriage, which the date checks know only in English.
RITE_WORDS = dict.fromkeys(
    ("baptized", "baptised", "christened", "chrzest", "chrzciny", "ochrzczony", "ochrzczona", "крещение", "крещен", "крещён", "крещена", "крестины",
     "хрещення", "хрещений", "хрещена", "taufe", "getauft", "bautismo", "bautizo", "baptême", "battesimo", "batismo", "doop", "křest", "dop", "dåb", "dåp",
     "krst", "botez", "botezat", "botezată", "keresztelés", "keresztelő", "megkeresztelték", "krikštas", "krikštynos", "kristības", "kristīšana", "ristimine",
     "βάπτιση", "βαπτιση", "βάπτισμα", "krštenje", "kršten", "krštena", "крштење", "крштен", "кръщене", "кръщение", "kaste"),
    "baptism") | dict.fromkeys(
    ("buried", "interred", "interment", "funeral", "pogrzeb", "pochowany", "pochowana", "похороны", "погребение", "похоронен", "похоронена", "погребён",
     "погребен", "погребена", "поховання", "похорон", "похований", "похована", "begräbnis", "beerdigung", "bestattung", "begraben", "beerdigt", "entierro",
     "sepultura", "inhumation", "enterrement", "sepoltura", "pohřeb", "begrafenis", "begravning", "begravelse",
     "pohreb", "înmormântare", "înmormântat", "înhumare", "temetés", "eltemették", "laidotuvės", "palaidotas", "palaidota", "bēres", "apbedīšana", "matused", "matmine",
     "ταφή", "ταφη", "κηδεία", "κηδεια", "sahrana", "pokop", "ukop", "сахрана", "hautaus"), "burial") | dict.fromkeys(
    ("married", "wed", "ślub", "małżeństwo", "zaślubiny", "брак", "венчание", "бракосочетание", "свадьба", "шлюб", "вінчання", "одруження", "heirat",
     "hochzeit", "trauung", "eheschliessung", "verheiratet", "matrimonio", "casamiento", "boda", "mariage", "casamento", "svatba", "sňatek", "huwelijk",
     "bryllup", "vigsel", "sobáš", "căsătorie", "cununie", "nuntă", "căsătorit", "căsătorită", "házasság", "házasságkötés", "esküvő", "santuoka", "vestuvės",
     "laulība", "laulības", "kāzas", "abielu", "laulatus", "γάμοσ", "γαμοσ", "vjenčanje", "венчање", "poroka", "сватба", "avioliitto"), "marriage")
# Usual names for the two types that the audit checks.
OTHER_KIN_TYPES = {
    "father", "father-of", "mother", "mother-of", "son", "son-of", "daughter", "daughter-of", "parent",
    "husband", "husband-of", "wife", "wife-of", "married", "married-to", "marriage", "child", "child-of", "children", "spouses"}
PARTNER_TYPES = {"partner", "partner-of"}
CHILD_TYPES = {"child", "child-of", "children", "son", "son-of", "daughter", "daughter-of"}
# The same names in other languages, with an English one for each.
KIN_WORDS = {word + after: use for use, afters, words in (
    ("parent", " ", "ojciec matka rodzic rodzice отец мать родитель родители батько мати батьки eltern"),
    ("son", " ", "syn córka сын дочь син дочка донька"),
    ("married", " ", "mąż żona małżonek małżonka małżonkowie małżeństwo ślub муж жена супруг супруга супруги брак чоловік дружина подружжя шлюб ehe ehepaar ehepartner eheleute"
     " verheiratet verheiratet-mit casado casada casados casado-com casada-com casado-con casada-con casamento matrimonio mariage marié mariée mariés marié-à mariée-à"
     " sposato sposata sposati sposato-con sposata-con"),
    ("parent", " -de -do -da -del -du -di -della -von -der -des", "pai mãe genitor genitora padre madre progenitor progenitora père mère genitore vater mutter elternteil"),
    ("son", " -de -do -da -del -du -di -della -von -der -des", "filho filha hijo hija fils fille figlio figlia sohn tochter"),
    ("child", " ", "dziecko dzieci ребенок ребёнок дети дитина діти"),
    ("child", " -de -du -von -der -des", "enfant enfants kind kinder"),
    ("husband", " -de -do -da -del -du -di -della -von -der -des", "marido esposo esposa mulher mujer cônjuge cônjuges cónyuge cónyuges mari époux épouse femme conjoint conjointe"
     " marito moglie coniuge coniugi ehemann ehefrau gatte gattin")) for word in words.split() for after in afters.split(" ")}
# Ties that the audit knows but does not compare. An unknown word can be a typing error in a type that it should compare.
FAMILY_TIE_RE = re.compile(
    r"(?:(?:great|grand|step|half|foster|adoptive|adopted|god|maternal|paternal)-?){1,4}(?:parent|father|mother|child|children|son|daughter|brother|sister|sibling|uncle|aunt|nephew|niece|cousin)s?"
    r"|(?:parent|father|mother|son|daughter|brother|sister)s?-in-law")
OTHER_TIES = set((
    "brother sister sibling siblings twin twins uncle aunt nephew niece cousin cousins relative related kin kinship in-law in-laws ancestor descendant namesake guardian ward witness sponsor surety bondsman"
    " informant declarant neighbor neighbour neighbors neighbours friend associate colleague comrade employer employee servant maid nurse midwife priest master apprentice teacher pupil student executor"
    " administrator heir legatee testator beneficiary lodger boarder tenant landlord household household-member head-of-household business-partner fiancé fiancée fiance fiancee betrothed engaged concubine"
    " enslaver enslaved-by same-person same-as"
    " chrzestny chrzestna chrzestni ojciec-chrzestny matka-chrzestna rodzice-chrzestni świadek świadkowie sąsiad sąsiadka brat siostra rodzeństwo dziadek babcia wnuk wnuczka wuj stryj ciotka kuzyn kuzynka"
    " szwagier szwagierka teść teściowa zięć synowa ojczym macocha pasierb pasierbica opiekun opiekunka krewny krewna konkubina konkubent"
    " крёстный крестный крёстная крестная крёстный-отец крестный-отец крёстная-мать крестная-мать восприемник восприемница свидетель свидетельница сосед соседка брат сестра дед дедушка бабка бабушка внук внучка"
    " дядя тётя тетя племянник племянница тесть тёща теща свёкор свекор свекровь зять невестка сноха отчим мачеха пасынок падчерица опекун поручитель родственник"
    " хрещений хрещена хрещений-батько хрещена-мати свідок сусід сусідка дід баба бабуся онук онука дядько тітка племінник племінниця свекруха вітчим мачуха пасинок падчерка опікун родич"
    " pate patin paten taufpate taufpatin zeuge zeugin trauzeuge nachbar nachbarin bruder schwester geschwister grossvater grossmutter enkel enkelin onkel tante neffe nichte cousine schwager schwägerin"
    " schwiegervater schwiegermutter schwiegersohn schwiegertochter stiefvater stiefmutter stiefsohn stieftochter vormund"
    " padrinho madrinha testemunha vizinho vizinha irmão irmã avô avó neto neta tio tia sobrinho sobrinha primo prima cunhado cunhada sogro sogra genro nora padrasto madrasta enteado enteada tutor"
    " padrino madrina testigo vecino vecina hermano hermana abuelo abuela nieto nieta tío tía sobrino sobrina cuñado cuñada suegro suegra yerno nuera padrastro madrastra"
    " parrain marraine témoin voisin voisine frère sœur soeur grand-père grand-mère petit-fils petite-fille oncle neveu nièce beau-père belle-mère beau-frère belle-sœur beau-fils belle-fille tuteur"
    " testimone vicino vicina fratello sorella nonno nonna nipote zio zia cugino cugina cognato cognata suocero suocera genero nuora patrigno matrigna").split())
TIE_END_RE = re.compile(r"-(?:of|to|with|for|de|do|da|del|du|di|von|der|des)$")
# A word that a message can show. Other text can hold a name, an address or a number of a person.
SHOWN_TYPE_RE = re.compile(r"[^\W\d_](?!.*[0-9]{4})[\w'’-]{0,19}")
REJECTED_RE = re.compile(
    rf"(?:(?:rejected|excluded)(?:\s{{1,3}}namesake\b)?|wykluczon[yae]|odrzucon[yae]|исключ[её]н[ао]?|отклон[её]н[ао]?|виключен(?:ий|[ао])|відхилен(?:ий|[ао])"
    rf"|ausgeschlossen|abgelehnt|exclu(?:i|í|i\u0301)d[oa]|(?:rejeitad|descartad|rechazad)[oa]|exclue?|(?:rejet|[eé]cart)(?:é|e\u0301)e?"
    rf"|(?:not the same|(?:a )?different) person)\s*(?:$|[:;,.({DASHES}]|-\s)", re.I)
# On an artifact these words reject the record. A person with them can stay in the tree, as a cousin does.
NAMESAKE_STATUS_RE = re.compile(r"(?:not the same|(?:a )?different) person", re.I)
# "merged from P-0002" names the person who stays. "Merged with", "duplicate of" and "same as" need the ID right after them.
MERGED_RE = re.compile(
    r"merged\s*(?:$|[:;,.(→]|->|(?:in)?to\b)(?!.{0,80}\b(?:from|with)\b)|merge\s{1,3}(?:in)?to\b(?!.{0,80}(?:\?|\b(?:from|with)\b))"
    r"|(?P<mutual>merged with|duplicate of|same (?:person )?as)\s{1,3}[^\W\d_]{1,10}[_-]?\d{1,9}(?![\w-]|\s{0,3}\?)", re.I | re.S)
# Other words for a merge give a note.
MERGE_WORD_RE = re.compile(r"(?:merg|duplic|dubl|scalon|połączon|объедин|слит|об.єднан|zusammengef|vereinigt|fusion)(?!.{0,80}(?:\?|\b(?:from|records?)\b))", re.I | re.S)
# The ID in "merged into P-0099", also one that the register lacks.
MERGE_TARGET_RE = re.compile(rf"(?<![\w{DASHES}-])([^\W\d_]{{1,10}}[_{DASHES}-]?)[0-9]{{1,9}}(?![\w{DASHES}-])")
NO_DATA_RE = re.compile(r"brak\b|no data|not (?:known|recorded)|unknown|нет данных|немає даних|keine angaben?|nieznan|неизвест|невідом|unbekannt")
GREGORIAN_RE = re.compile("gregor|григор")
FOUR_DIGITS_RE = re.compile(r"(?<![0-9])[0-9]{4}(?![0-9])")
# "1850s", "1879-80" and "1720/21" name no single year.
YEAR_SPAN_RE = re.compile(r"[0-9]{4}(?:['’]?s\b|\s?-?(?:х|е|er|ые|ті)\b|/[0-9]{1,4}(?![0-9/])|\s?-\s?(?:1[3-9]|[2-9][0-9])(?![0-9-]))")
# A limit, an age or an act number says little about the year of the event.
LOOSE_DATE_RE = re.compile(
    r"\b(?:before|after|by|przed|po|до|после|після|vor|nach|avant|après|aged?|old|year|lat|wiek\w*|years|лет|рок[иів]+|(?<![0-9])[0-9]{1,2} года?|jahr\w*|ans"
    r"|até|hasta|do|bis|until|till|prior|ранее|раніше|позднее|пізніше|act|akt\w*|no|nr|дело|акт"
    r"|bef|aft|pre|later|earlier|latest|före|innan|efter|før|inden|etter|antes|después|depois|prima|dopo|voor|πριν|μετά|előtt|után|před|pred|prije|преди|преді"
    r"|înainte|după|prieš|pirms|enne|pärast|ennen|jälkeen"
    # An age: "22-letni w 1901" and "22 år 1901". "År 1901" gives the year itself.
    r"|(?<![0-9])[0-9]{1,3}[\s-]{0,3}(?:letni\w{0,3}|let[áýé]?|roků|rok[uy]|år\w{0,3}|jaar|jarige?|jährige?\w?|anni|años|anos|ani|metų|gad[uiī]\w{0,2}|éves|évesen|aasta\w{0,3}"
    r"|vuot\w{0,5}|летн\w{2,3}|річн\w{1,3}|годин\w{1,3}|godin\w{1,3}|ετών|χρονών|χρόνων))\b|[№<≤]", re.I)
# "Im Jahre 1879" and "in the year 1879" give the year itself, not an age.
YEAR_LABEL_RE = re.compile(r"(?:^|[,(]\s*|\b(?:im|dem|des|the)\s+)(?:year|jahr(?:e[ns]?)?)\s+(?=[0-9]{4}(?![0-9]))", re.I)
# These words leave the latest year open, or deny the event.
OPEN_ESTIMATE_RE = re.compile(
    r"[>≥+?]|[0-9]\s?[–—-]\s*$|\b(?:after|since|later|from|po|od|после|с|після|з|nach|ab|seit|après|dopo|después|not|no|nie|не|nicht|living|alive"
    r"|żyj\w*|жив\w*|lebt)\b|[0-9]s\b|[0-9]-?[ех]\b", re.I)
# ">1850", "1850+", "1850-" and "1850/" set no latest year. "1850 +/- 5" does.
OPEN_END_RE = re.compile(r"[>≥]\W{0,9}[0-9]|[0-9][^\w+]{0,9}\+(?!\s?/?\s?-)|(?:[/…→-]|\.\.)\W{0,9}$")
# "1820s", "1820-х годов" and "1820er Jahre" run to 1829.
DECADE_RE = re.compile(r"(?<=[0-9]{4})(?:['’]?s|\s?-?(?:х|е|ые|ті|er|te))\b|\b(?:годы|годов|годах|роки|років|роках|jahren?|lata|latach|years)\b")
# Only these words, a month and a calendar can stand beside the year of a historic birth. "After" and unknown words keep the privacy review.
BIRTH_WORDS = set((
    "before bef by until till prior to ante przed do до перед vor bis avant antes prima de del c ca cca cir circa about abt approx approximately around est estimated ok około ок около"
    " прибл приблизительно примерно близько біля приблизно um gegen etwa ungefähr env environ vers hacia b born birth ur urodzony urodzona род родился родилась нар народився народилася"
    " geb geboren né née nato nata nacido nacida bapt baptized baptised in on the of and or between bet betw early mid late beginning end spring summer autumn fall winter year st nd rd th"
    " w we dnia r rok roku lub albo i a między początek początku koniec końcu połowa połowie wiosną latem jesienią zimą в во г гг год года году или и между начало начале конец конце середина середине"
    " весной летом осенью зимой го у р рр рік року році або і й та між початок початку кінець кінці навесні влітку восени взимку im am den dem der des jahr jahres und oder zwischen anfang ende mitte"
    " frühjahr frühling sommer herbst old new style o s n os ns ст нов стиль стиля стилю стилем styl stylu starego nowego kalendarz kalendarza stil stils alten neuen kalender calendar"
    # Months that month_number does not read
    " listopad listopada listopadzie листопад листопада листопаді липень мае").split())
# The day or month beside a year: "15.03.1850", "03.1850", "1850-03-15", "3/15 March 1850" and "March 15, 1850".
BIRTH_DAY_RE = re.compile(
    r"(?<![0-9])(?:[0-9]{1,2}\s?[./-]\s?){1,2}(?=[0-9]{4}(?![0-9]))|(?<=[0-9]{4})(?:\s?[./-]\s?[0-9]{1,2}){2}(?![0-9])"
    r"|(?<![0-9])(?:[0-9]{1,2}\s?/\s?)?[0-9]{1,2}(?:\.|st|nd|rd|th|-?го)?\s{0,3}(?=(?:(?:of|de|den)\s)?(?P<after>[^\W\d_]{3,12}|[ivx]{1,4}(?=\.?\s?[0-9]{4})))"
    r"|(?P<before>[^\W\d_]{3,12})\.?\s[0-9]{1,2}(?:st|nd|rd|th)?,?\s(?=[0-9]{4}(?![0-9]))")
CALENDAR_NAME_RE = re.compile(r"(?:julia|gregor|юлиан|юліан|григор)\w{0,10}")
MIN_PARENT_AGE = 14  # references/dating-estimation-and-kin-terms.md
MAX_PARENT_AGE = 75  # The register holds no sex, so the limit of a father serves both. gedcom_check.py has the same.
MIN_MARRIAGE_AGE, MAX_LIFE_YEARS = 14, 105


def split_ids(value: str) -> list[str]:
    if not value:
        return []
    if "," not in value and ";" not in value:
        value = value.strip()
        return [value] if value else []
    return [part.strip() for part in value.replace(",", ";").split(";") if part.strip()]


SEARCH_RESULTS = ("found", "not-found", "partial", "blocked")
# "blocked (login)" and "partial: page 3", after label_key.
RESULT_REMARK_RE = re.compile(r"(found|not-found|negative|partial|blocked)-?[(\[:;,.!]")
NO_RESULT_WORDS = set("nothing nothing-found none-found no-result no-results no-match no-matches no-hits no-records no-records-found "
                      "0 0-results 0-hits zero zero-results".split())


def one_slip(word: str, value: str) -> bool:
    """Say whether one letter was added, dropped, replaced or swapped with its neighbour."""
    if abs(len(word) - len(value)) > 1:
        return False
    start = next((i for i, (a, b) in enumerate(zip(word, value)) if a != b), min(len(word), len(value)))
    rest, right = word[start:], value[start:]
    return rest[1:] == right or rest == right[1:] or rest[1:] == right[1:] or rest[:2] == right[1::-1] and rest[2:] == right[2:]


def one_line(item: str, known: Iterable[str]) -> str:
    """Show an unknown ID on one line. Say how to separate IDs that a space, slash or line break joins."""
    parts = [part for part in re.split(r"[\s/|+&]+", item) if part]
    if len(parts) > 1 and any(part in known for part in parts) and all(
            part in known or re.fullmatch(r"[^\W\d_]{1,10}-?\d{1,9}", part) for part in parts):
        return f"{' '.join(item.split())}. Separate the IDs with a semicolon: {'; '.join(parts)}"
    return " ".join(item.split())


def first_five(items: Iterable[str]) -> str:
    items = list(items)
    return ", ".join(items[:5]) + (f" and {len(items) - 5} more" if len(items) > 5 else "")


ROW_ID_RE = re.compile(r"[^\W\d_]{1,3}-[0-9]{1,6}")


class Row(dict):
    """CSV row that remembers its position in the file, counting the header as 1, and the error about its extra fields with all its cells."""
    number = 0
    shifted = ""
    cells: tuple[str, ...] = ()


def read_csv(path: Path, required: set[str], separator: str = ",") -> tuple[list[dict[str, str]], list[str]]:
    errors: list[str] = []
    csv.field_size_limit(MAX_FIELD_CHARS)
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, strict=True, delimiter=separator)
            if not reader.fieldnames:
                return [], [f"{path.name}: missing header row"]
            fields = list(reader.fieldnames)
            width = len(fields)
            # A spreadsheet can add empty columns after the last one. Their cells go to the key None.
            while fields and not fields[-1].strip():
                fields.pop()
            if not fields:
                return [], [f"{path.name}: missing header row"]
            reader.fieldnames = fields
            headers = [field.strip() for field in fields]
            if "" in headers or len(headers) != len(set(headers)):
                place = {name: n for n, name in reversed(list(enumerate(headers, 1)))}
                faults = [f"column {n} has no name" if not name else f"column {n} repeats "
                          f"{repr(name) if name in REGISTER_SCHEMAS.get(path.name, ()) else 'the name'} of column {place[name]}"
                          for n, name in enumerate(headers, 1) if not name or place[name] < n]
                return [], [f"{path.name}: blank or duplicate CSV column: {'; '.join(faults[:5])}. Give each column its own name."]
            primary_key = REGISTER_SCHEMAS[path.name][0] if path.name in REGISTER_SCHEMAS else None
            missing = sorted(required - set(reader.fieldnames))
            if missing and separator == "," and (used := next((mark for mark in ";\t" if mark in headers[0]), "")):
                # Read the rows all the same, so that other registers do not seem to name unknown IDs.
                rows, faults = read_csv(path, required, used)
                return [] if faults else rows, [f"{path.name}: the columns are separated by {'semicolons' if used == ';' else 'tabs'}. "
                                                "Save the file as CSV with commas."]
            if missing:
                errors.append(f"{path.name}: missing required columns: {', '.join(missing)}")
            rows: list[dict[str, str]] = []
            for number, row in enumerate(reader, start=2):
                shifted, cells = "", ()
                # Spreadsheets leave rows of bare commas after the data.
                if not any(row.values()) or None in row and not any(any(v) if isinstance(v, list) else v for v in row.values()):
                    continue
                if None in row:
                    extra = row.pop(None)
                    if len(fields) + len(extra) > width:
                        cells = tuple((cell or "").strip() for cell in (*row.values(), *extra))
                        # Before the comma, the cells are in place. Another ID column can hold a date or a name now.
                        shifted = (f"{path.name}: line {reader.line_num} has more fields than header (unquoted comma?)"
                                   + (f" in the row of {cells[0]}" if fields[0].strip() == primary_key and ROW_ID_RE.fullmatch(cells[0]) else "")
                                   + ". Put the cell that holds the comma in quotation marks.")
                        errors.append(shifted)
                    elif at := next((n for n, cell in enumerate(extra, len(fields) + 1) if cell.strip()), 0):
                        return [], [f"{path.name}: blank or duplicate CSV column: column {at} has no name, but line {reader.line_num} holds text there. "
                                    "Name the column, or move the text."]
                if None in row.values():
                    present = sum(value is not None for value in row.values())
                    errors.append(
                        f"{path.name}: line {reader.line_num} has fewer fields than header "
                        f"({present} of {len(reader.fieldnames)}); columns may be shifted"
                    )
                if primary_key and re.search("[,;]", row.get(primary_key) or ""):
                    errors.append(f"{path.name}: line {reader.line_num} has a list separator in {primary_key}")
                    continue
                rows.append(Row({k: (v or "").strip() for k, v in row.items()}))
                rows[-1].number = number
                rows[-1].shifted, rows[-1].cells = shifted, cells
            if width > len(fields) and not rows:
                errors.append(f"{path.name}: blank or duplicate CSV column: column {len(fields) + 1} has no name. Remove the comma at the end of the header.")
            return rows, errors
    except UnicodeError:
        return [], [f"{path.name}: read error: the file is not in UTF-8. Open it with the encoding that it has, such as Windows-1251, "
                    "and save it as CSV UTF-8."]
    except (OSError, csv.Error) as exc:
        return [], [f"{path.name}: read error: {exc}"]


def missing_columns(filename: str, rows: list[dict[str, str]], skip: Iterable[str] = ()) -> list[str]:
    """Name the columns that a register lacks and the checks that need them."""
    lost = [f"{field} ({checks})" for field, checks in COLUMN_CHECKS.get(filename, {}).items() if rows and field not in rows[0] and field not in skip]
    return [f"{filename}: no column {', '.join(lost)}. The audit skipped the checks named in brackets. "
            "Add the column, or give it this name."] if lost else []


def row_name(filename: str, row: dict[str, str]) -> str:
    """Return the ID of a row, or its line if the ID is blank or damaged. The first column can hold a private name."""
    own = row.get(REGISTER_SCHEMAS[filename][0], "")
    return own if own and not SHEET_ERROR_RE.fullmatch(own) else f"line {getattr(row, 'number', 0)}"


# A generic mark of each kind, for the messages.
CHAT_MARK_KINDS = (("†", "【1†source】"), ("oaicite", "contentReference[oaicite:0]"), ("[cite", "[cite: 1]"), ("turn", "turn0search1"))


def sheet_errors(filename: str, rows: list[dict[str, str]]) -> list[str]:
    """Name the cells that hold a spreadsheet error such as #NAME?. Blank such a rationale or note, because it explains nothing."""
    found = []
    for row in rows:
        fields = [field for field, value in row.items() if value[:1] == "#" and SHEET_ERROR_RE.fullmatch(value)]
        if fields:
            # A header that the audit does not know can hold a private name, so give its position.
            shown = [field if field in REGISTER_SCHEMAS[filename] else f"column {list(row).index(field) + 1}" for field in fields]
            found.append(f"{row_name(filename, row)} ({', '.join(shown)})")
            row.update((field, "") for field in fields if field in {"rationale", "notes"})
    return [f"{filename}: a spreadsheet put an error value such as #NAME? in place of the text: {first_five(found)}. "
            "Restore the text from the record or an older copy, and format the column as text."] if found else []


def chat_mark_pattern(raw: bytes) -> re.Pattern[str] | None:
    """Return the pattern of build_pdf.py if the file can hold such a mark."""
    # Each mark holds one of these signs. Most registers hold none, so the audit need not read each cell again.
    if not ("【".encode() in raw and "†".encode() in raw or b"[oaicite" in raw or b"[cite" in raw or b"turn" in raw and re.search(rb"turn[0-9]", raw)):
        return None
    folder = str(Path(__file__).resolve().parent)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    from build_pdf import AI_MARK_RE
    return AI_MARK_RE


def chat_marks(path: Path, rows: list[dict[str, str]]) -> list[str]:
    """Name the cells that hold a citation mark of an AI chat, by the pattern of build_pdf.py. Do not quote a cell."""
    AI_MARK_RE = chat_mark_pattern(path.read_bytes() if rows else b"")
    if not AI_MARK_RE:
        return []
    found, marked = [], []
    for row in rows:
        cells = {field: " and ".join(dict.fromkeys(next((kind for sign, kind in CHAT_MARK_KINDS if sign in mark[0]), "other") for mark in AI_MARK_RE.finditer(value)))
                 for field, value in row.items() if AI_MARK_RE.search(value)}
        if cells:
            marked.append(row)
            name = f"line {getattr(row, 'number', 0)}" if REGISTER_SCHEMAS[path.name][0] in cells else row_name(path.name, row)
            found.extend(f"{name} ({field if field in REGISTER_SCHEMAS[path.name] else f'column {list(row).index(field) + 1}'}, kind {kinds})" for field, kinds in cells.items())
    return [f"{path.name}: an AI chat left citation marks that nobody can open outside that chat: {first_five(found)}. "
            f"Put the source that you saw there, or remove the statement.{rows_named(marked, path.name)}"] if found else []


def damaged_names(filename: str, rows: list[dict[str, str]], fields: Iterable[str]) -> list[str]:
    """Name the rows whose names look damaged by a wrong character conversion. Do not quote the names."""
    found = [f"{row_name(filename, row)} ({field})" for row in rows if (field := next((f for f in fields if _is_damaged_name(row.get(f, ""))), ""))]
    return [f"{filename}: a wrong character conversion seems to have damaged a name: {first_five(found)}. Repair the encoding first: "
            "save the original again as CSV UTF-8, or type the name again. A search of the report cannot find a damaged name."] if found else []


def _is_damaged_name(name: str) -> bool:
    # "J?zef" and "?ukasz" lost a letter. In "Mill?" and "Mill?Berg" the mark shows a doubt.
    if "?" in name and any(not (before.islower() and after.isupper()) and (before or after.islower())
                           for before, after in re.findall(r"((?<!\S)|[^\W\d_])\?([^\W\d_])", name)):
        return True
    return "\ufffd" in name or not name.isascii() and any(map(_is_damaged, name.split()))


def _is_damaged(word: str) -> bool:
    if word.isascii():
        return False
    # Load the tree check only for a name that is not in plain letters.
    folder = str(Path(__file__).resolve().parent)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    from gedcom_check import _is_damaged_word
    return _is_damaged_word(word)


def parse_region_box(value: str) -> tuple[float, float, float, float]:
    """Parse fractions of the upright image, measured from the upper left."""
    try:
        x0, y0, x1, y1 = (float(part) for part in value.split(","))
    except ValueError:
        raise ValueError("box needs four numbers: x0,y0,x1,y1") from None
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError("box must stay inside the image: 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1"
                         + (". Divide percent values by 100. Divide pixel values by the image size: x by the width and y by the height"
                            if max(x0, y0, x1, y1) > 1 else ""))
    return x0, y0, x1, y1


def duplicate_ids(rows: Iterable[dict[str, str]], field: str) -> list[str]:
    ids = [row.get(field, "") for row in rows if row.get(field, "")]
    return sorted(key for key, count in Counter(ids).items() if count > 1)


@lru_cache(maxsize=16384)
def group_key(label: str) -> str:
    return unicodedata.normalize("NFC", label.strip()).casefold()


@lru_cache(maxsize=16384)
def chain_key(label: str) -> str:
    """Fold dash and spacing variants. Keep R1, R-1 and R 1 apart."""
    return group_key(" ".join(label.translate(DASH_FOLD).split()))


@lru_cache(maxsize=256)
def label_key(value: str) -> str:
    return re.sub(r"[\s_-]+", "-", value.strip()).casefold()


@lru_cache(maxsize=16384)
def source_group_key(label: str) -> str:
    """Fold lookalike letters too. References keep theirs, because LEVEL_WORDS has Cyrillic words."""
    return chain_key(label).translate(LOOKALIKE_FOLD)


@lru_cache(maxsize=16384)
def names_no_group(label: str) -> bool:
    key = chain_key(label)
    return (key in PLACEHOLDERS or re.sub(r"[\s_-]+", " ", key) in NO_GROUP_WORDS or bool(SHEET_ERROR_RE.fullmatch(label.strip()))
            or not re.search(r"[^\W_]|[;,]", label))


def artifact_group(artifact: dict[str, str]) -> str:
    label = artifact.get("independence_group", "")
    return "" if names_no_group(label) or ";" in label or "," in label else source_group_key(label)


def artifact_groups(
    artifact_ids: Iterable[str], artifact_by_id: dict[str, dict[str, str]]
) -> set[str]:
    groups: set[str] = set()
    for artifact_id in artifact_ids:
        group = artifact_group(artifact_by_id.get(artifact_id, {}))
        if group:
            groups.add(group)
    return groups


def chain_note(artifact_ids: Iterable[str], artifact_by_id: dict[str, dict[str, str]]) -> str:
    """Name the artifacts of the only chain, and those without a group."""
    known = [aid for aid in dict.fromkeys(artifact_ids) if aid in artifact_by_id]
    grouped = [aid for aid in known if artifact_group(artifact_by_id[aid])]
    if len(artifact_groups(grouped, artifact_by_id)) != 1:
        return ""
    rest = [aid for aid in known if aid not in grouped]
    return f". One chain: {', '.join(grouped)}" + (f". Without a usable group: {', '.join(rest)}" if rest else "")


def thin_support(owner: str, status: str, groups: set[str], note: str, rationale: str) -> list[str]:
    """Question a grade that needs two source chains and a rationale. A row without both gives one message."""
    thin = f"{owner}: status {status!r} has fewer than 2 independent chains (found {len(groups)}"
    if group_key(rationale) not in PLACEHOLDERS:
        return [f"{thin}){note}"]
    way = "Add a second chain and a rationale, or write Probable." if groups else "Add two chains and a rationale, or lower the status."
    return [f"{thin}) and no rationale{note}. {way}"]


def is_lead(artifact: dict[str, str]) -> bool:
    return any(label_key(artifact.get(field, "")) == "lead-only" for field in ("status", "directness"))


@lru_cache(maxsize=1024)
def _source_words(value: str) -> frozenset[str]:
    return frozenset(re.findall(r"[^\W\d_]+", group_key(value)))


def is_user_tree(artifact: dict[str, str]) -> bool:
    """Say whether the source type or provenance names only a family tree. A scan attached to a tree is a record."""
    if label_key(artifact.get("originality", "")) in DIRECT_ORIGINALS - {"original"}:
        return False
    kind, provenance = (_source_words(artifact.get(field, "")) for field in ("source_type", "provenance_level"))
    if kind and not kind <= TREE_WORDS and group_key(artifact.get("source_type", "")) not in PLACEHOLDERS:
        return False
    return any(words <= TREE_WORDS and (words & TREE_NOUNS or words & TREE_SITES and "copy" not in words) for words in (kind, provenance))


# These viewers keep the zoom and the position in the link. On another site x and y can name the record.
VIEWER_HOST_RE = re.compile(
    r"(?:^|\.)(?:genealodzy\.pl|familysearch\.org|szukajwarchiwach\.(?:gov\.)?pl|matricula-online\.eu|ancestry(?:library|institution)?\.(?:com?\.)?[a-z]{2,3})$")
VIEW_FIELD_RE = re.compile(r"(?:^|&(?:amp;)?)(?:x|y|zoom(?:_?level)?|rotation|xywh)=[^&]*", re.I)


@lru_cache(maxsize=16384)
def address_key(url: str) -> str:
    """Reduce a web address to host, path and query. Keep the case of the path.

    A FamilySearch ark alone names its record or image. Its language and browsing parts do not.
    The zoom and the position in a known viewer name no other scan.
    """
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return url
    if parts.scheme not in {"http", "https"}:
        return url
    if ark := re.search(r"/ark:/?(61903/\d+:\d+:[\w-]+)", parts.path):
        parts = parts._replace(path=f"/ark:/{ark[1]}", query="", fragment="")
    elif "=" in parts.query + parts.fragment and VIEWER_HOST_RE.search(parts.hostname or ""):
        parts = parts._replace(**{field: VIEW_FIELD_RE.sub("", getattr(parts, field)).strip("&") for field in ("query", "fragment")})
    return parts._replace(
        scheme="", netloc=parts.netloc.lower().removeprefix("www."), path=parts.path.removesuffix("/")).geturl()


def shared_locators(supporting: Iterable[str], artifact_by_id: dict[str, dict[str, str]]) -> dict[tuple[str, ...], str]:
    """Map artifacts from different groups to the reference or address they share."""
    by_ref: dict[tuple[str, str], dict[str, str]] = {}
    by_url: dict[str, dict[str, str]] = {}
    refs: dict[str, str] = {}
    for aid in dict.fromkeys(supporting):
        artifact = artifact_by_id.get(aid, {})
        group = artifact_group(artifact)
        if not group:
            continue
        ref, url = chain_key(artifact.get("archival_reference", "")), artifact.get("source_url_or_path", "").strip()
        refs[aid] = "" if ref in PLACEHOLDERS else ref
        # "Act 12" recurs in every archive. A fuller signature can match across portals.
        numbers = len(re.findall(r"\d+", ref))
        if numbers:
            named = any(word not in LEVEL_WORDS for word in re.findall(r"[^\W\d_]{2,}", ref))
            holder = "" if named and numbers >= 3 else chain_key(artifact.get("repository_or_archive", ""))
            by_ref.setdefault((ref, holder), {})[aid] = group
        if group_key(url) not in PLACEHOLDERS:
            by_url.setdefault(address_key(url), {})[aid] = group
    found: dict[tuple[str, ...], str] = {}
    for matches in by_ref.values():
        if len(set(matches.values())) > 1:
            found[tuple(sorted(matches))] = "archival_reference"
    for url, matches in by_url.items():
        if len(set(matches.values())) < 2 or len({refs[aid] for aid in matches} - {""}) > 1:
            continue
        try:
            parts = urllib.parse.urlsplit(url)
        except ValueError:
            continue
        if parts.netloc and not (parts.path.strip("/") or parts.query or parts.fragment):
            continue  # A site's home page locates no record.
        found.setdefault(tuple(sorted(matches)), "source_url_or_path")
    return found


# These words count images. The others of PLACE_IN_BOOK_RE count pages and leaves. "f. 1" can be a fond and "k. 12" a box, so they stay out.
IMAGE_WORDS = "images?|img|scans?|skan|frame|klatka|kadr|скан|кадр|снимок|изображение|зображення|знімок|bild|aufnahme|vue|immagine|imagen"
PLACE_IN_BOOK_RE = re.compile(
    rf"(?<![^\W_])(?:(?P<image>{IMAGE_WORDS})|pages?|pp|str|strona|стр|страница|стор|сторінка|лист|арк|аркуш|karta|folio|fol|bl|blatt|seite|side|sida|[psсл](?=\.))"
    r"\.?\s{0,2}(?:n[ro]\.?|№)?\s{0,2}(?P<number>[0-9]{1,6})(?![0-9])")
ACT_NUMBER_RE = re.compile(
    r"(?<![^\W_])(?:acts?|akt\w?|entry|entries|record|row|line|poz|wpis|акт|запись|зап|запис|eintrag|acte|atto)\.?\s{0,2}(?:n[ro]\.?|№)?\s{0,2}[0-9]{1,6}(?:\s?[/-]\s?[0-9]{1,6})?[a-z]?(?![^\W_])")
# After the image, a bare number counts the entries. Before it, "no. 9" can be the volume.
ON_IMAGE_RE = re.compile(
    r"(?<![^\W_])(?:(?:n[ro]|№|poz|pos|item)\.?\s{0,2}[0-9]{1,6}|(?:left|right|upper|lower|lewa|prawa|левая|правая|ліва|права|links|rechts)(?:\s(?:page|side|strona|half|страница|сторінка|seite))?)(?![^\W_])")
IMAGE_LINK_RE = re.compile(
    r"\.(?:jpe?g|png|gif|webp|jp2|bmp|heic)(?![\w.])|/ark:/61903/3:[0-9]:|^//(?:[\w-]{1,40}\.)?(?:szukajwarchiwach\.(?:gov\.)?pl/(?:.{1,80}/)?skan/|matricula-online\.eu/.{1,300}[?&]pg=[0-9]"
    r"|ancestry\.[a-z.]{2,6}/.{1,200}/images/)", re.I)
# One image of such a document holds events of many years.
MANY_YEARS_RE = re.compile(
    r"\b(?:famil(?:y|ies)[\s_-](?:list|sheet|card|book|register|bible|group|record|table|tree|page|chart)|households?|inhabitants|population|residents?|genealog|pedigree|grave|headstone|tombstone|epitaph"
    r"|cemetery (?:register|card|book|photo)|service (?:record|file|card)|personnel|passport|notebook|diary|memoir|scrapbook|album|histor(?:y|ia|ii)\b|monograph|correspondence|kroni[kc]|chronik|хроник|хронік|истори|історі|pamiętnik|wspomn|воспоминан|спогад|tagebuch|erinnerung|monument|memorial|plaque|chronicle|marginal|margins?\b|annotation|status animarum|land (?:register|book)|cadast"
    r"|(?:spis|kart|arkusz|ksi[ęe]g)\w{0,3} (?:rodzin|ludno|mieszka|meldunk|domow)|rodow|nagrob|adnotacj|dopisek|dopisk|przypis|kartotek|biblia"
    r"|(?:посемейн|домов|похозяйств|семейн|родослов|надгроб|пометк|примечан|картотек|послужн|формулярн|личн\w{1,3} дел|особов\w{1,2} справ|посімейн|погосподар|сімейн|родовід|примітк|позначк)"
    r"|(?:familien|sippen|seelen|einwohner|melde|hausbuch|grabst|randverm|beischreib|stammb|stammtaf|ahnen|kartei|grundbuch)"
    r"|livret de famille|mentions? marginale|registre de population|pierre tombale|stato (?:di famiglia|delle anime)|annotazion|anotaci|lapid|lápida|gezins|bevolkingsreg|persoonskaart|grafste|husförh|församlingsb|familjebl|grav(?:sten|stein)|náhrob|rodinn)", re.I)
# A page of an issue, a letter or a photograph is no page of one bound register.
LOOSE_KIND_RE = re.compile(r"newspaper|gazet|газет|zeitung|journal|periodical|magazine|obituar|\bletter|письмо|^(?:photo(?:graph)?|фото(?:графия)?|foto(?:grafia)?|zdjęcie|postcard)$", re.I)
INDEX_RE = re.compile(r"\b(?:ind(?:ex|ices|exes|eks\w{0,3}|ice|ici)|skorowidz\w{0,2}|индекс\w{0,3}|указател\w{1,3}|алфавит\w{0,4}|показчик\w{0,3}|індекс\w{0,3}|namen\w{0,8}verzeichnis\w{0,2}|répertoire|tables? (?:décennale|alphabétique)s?|índice|rejstřík|klapper|mutató)\b", re.I)


def one_image_warnings(artifact_by_id: dict[str, dict[str, str]], notes: list[str]) -> list[str]:
    """Question records of different years that cite one image. A small gap gives a note, because a page of a small parish can hold a few years."""
    places: dict[tuple[str, str], list[tuple[int, str]]] = {}
    for aid, row in artifact_by_id.items():
        if (year := record_year(row.get("record_date", ""))) and not REJECTED_RE.match(row.get("status", "")):
            link = row.get("source_url_or_path", "").strip()
            place = ("link", address_key(link)) if group_key(link) not in PLACEHOLDERS else ("archive", chain_key(row.get("repository_or_archive", "")))
            if place[1] not in PLACEHOLDERS:
                places.setdefault(place, []).append((year, aid))
    images: dict[tuple[str, str], list[tuple[int, str]]] = {}
    for place, found in places.items():
        if max(found)[0] - min(found)[0] > 1:
            single = bool(place[0] == "link" and IMAGE_LINK_RE.search(place[1]))
            for year, aid in found:
                image = "one" if single else image_in_reference(artifact_by_id[aid].get("archival_reference", ""))
                if image and (place[0] == "link" or image.count(" ") > 1):  # "p. 3" alone names no volume.
                    images.setdefault((place[1], image), []).append((year, aid))
    warnings = []
    for found in images.values():
        if max(found)[0] - min(found)[0] > 1:  # The search for the kind of document is slow.
            found = sorted(pair for pair in found if not holds_many_years(artifact_by_id[pair[1]]))
        gap = max((later[0] - year for (year, _), later in zip(found, found[1:])), default=0)
        ids = [aid for _, aid in found]
        if gap < 2:
            continue
        explained: set[str] = set()
        for aid in ids:
            text = " ".join(artifact_by_id[aid].get(field, "") for field in ("reliability_notes", "access_notes", "summary"))
            if other := named_ids(text, ids) - {aid} - set(unexplained(text, ids)):
                explained |= other | {aid}
        if not explained.issuperset(ids):
            (warnings if gap > 5 else notes).append(
                f"{first_five(f'{aid} ({year})' for year, aid in found)}: these records cite one image, but {gap} years lie between them. "
                "Review the image number, the link and the record_date of each record. If the image holds both years, name the other artifact in reliability_notes and say why.")
    return warnings


def record_year(day: str) -> int:
    """Return the year of a record_date, or 0 for a doubt, a limit or a span."""
    if SORTED_DATE_RE.fullmatch(day):
        return int(day[:4]) if int(day[:4]) >= 1000 else 0
    if days := full_dates(day):
        return days[0][0]
    return (month_only(day) or (0, 0))[0]


def image_in_reference(reference: str) -> str:
    """Return the part of a call number that names one image or page, without the act on it, or an empty text."""
    if len(reference) > 300:
        return ""
    text = ACT_NUMBER_RE.sub(" ", chain_key(reference))
    if not (found := next((m for m in PLACE_IN_BOOK_RE.finditer(text) if m["image"]), None) or PLACE_IN_BOOK_RE.search(text)):
        return ""
    rest = re.findall(r"[^\W_]+", f"{text[:found.start()]} {ON_IMAGE_RE.sub(' ', text[found.end():])}")
    return " ".join(("image" if found["image"] else "page", str(int(found["number"])), *rest))


def holds_many_years(artifact: dict[str, str]) -> bool:
    kind = " ; ".join(artifact.get(field, "")[:1000] for field in ("source_type", "source_title", "archival_reference", "originality", "provenance_level"))
    link = re.sub(r"index\.\w+|[_\W]+", " ", artifact.get("source_url_or_path", "")[:1000])
    return bool(LOOSE_KIND_RE.search(artifact.get("source_type", "").strip()[:1000]) or group_key(artifact.get("source_type", "")) in {"book", "książka", "книга", "buch", "livre", "libro"}
                or label_key(artifact.get("originality", "")) in {"derivative", "compiled", "abstract"} or INDEX_RE.search(f"{kind} ; {link}")
                or MANY_YEARS_RE.search(" ; ".join((kind, link, *(artifact.get(field, "")[:1000] for field in ("summary", "reliability_notes"))))))


def support_warnings(
    owner: str, status: str, supporting: list[str], contradicting: Iterable[str],
    artifact_by_id: dict[str, dict[str, str]], rationale: str = "", linked: Iterable[str] = (), field: str = "rationale",
    sides: list[tuple[list[str], list[str]]] | None = None,
) -> list[str]:
    """Question the artifacts behind a grade. `linked` holds the rationales of the established claims that the row cites.

    `sides` holds the supporting and the contradicting artifacts of the row and of each claim that it cites. With two
    claims or more, a record can be right for one claim and wrong for another.
    """
    warnings = []
    contrary = set(contradicting)
    if contrary and supporting:
        pairs = [(set(a), set(b)) for a, b in (((supporting, contrary),) if sides is None or len(sides) < 3 else sides)]
        overlap = sorted({aid for a, b in pairs for aid in a & b})
        if overlap:
            warnings.append(f"{owner}: review artifacts listed as both supporting and contradicting: {', '.join(overlap)}")
        for support, against in pairs:
            by_group: dict[str, set[str]] = {}
            for aid in sorted(support | against) if support and against else ():
                group = artifact_group(artifact_by_id.get(aid, {}))
                if group:
                    by_group.setdefault(group, set()).add(aid)
            for ids in by_group.values():
                if len(ids) > 1 and not ids.isdisjoint(support) and not ids.isdisjoint(against):
                    message = (
                        f"{owner}: review opposite readings within a source chain. "
                        f"Support: {', '.join(sorted(ids & support))}. Contrary: {', '.join(sorted(ids & against))}."
                    )
                    if message not in warnings:
                        warnings.append(message)
    if contrary and status in SINGLE_CHAIN_STATUSES and group_key(rationale) in PLACEHOLDERS and unsettled(rationale, linked, contrary):
        warnings.append(f"{owner}: explain contrary evidence in {field}")
    if not contrary and status in {"disproven", "contradicted"} and group_key(rationale) in PLACEHOLDERS:
        warnings.append(f"{owner}: cite contrary evidence or explain the rejection in {field}")
    if contrary and status in {"disproven", "contradicted"} and not list(linked):
        void = {aid: "rejected" if REJECTED_RE.match(row.get("status", "")) else "lead-only" for aid in sorted(contrary)
                if (row := artifact_by_id.get(aid)) and (is_lead(row) or REJECTED_RE.match(row.get("status", "")))}
        if len(void) == len(contrary):
            warnings.append(f"{owner}: the grade {status} rests only on contrary records that nobody confirmed: "
                            f"{first_five(f'{aid} ({why})' for aid, why in void.items())}. Cite a checked contrary record, or review the grade.")

    if supporting and (status in CORROBORATED_STATUSES or status in SINGLE_CHAIN_STATUSES):
        records = [aid for aid in supporting if not is_lead(artifact_by_id.get(aid, {}))]
        if not records:
            named = [f"{aid} ({', '.join(f for f in ('status', 'directness') if label_key(artifact_by_id[aid].get(f, '')) == 'lead-only')})"
                     for aid in dict.fromkeys(supporting)]
            needs = []
            if status in CORROBORATED_STATUSES and only_leads(supporting, artifact_by_id):
                needs.append(f"2 independent chains (found {len(artifact_groups(supporting, artifact_by_id))}{chain_note(supporting, artifact_by_id)})")
                if status in DIRECT_REQUIRED_STATUSES:
                    needs.append(f"a direct original record with provenance & locator{unverified_note(supporting, artifact_by_id)}")
            warnings.append(
                f"{owner}: all supporting artifacts are lead-only. Verify the original records. Then update status and directness. "
                f"Fields that still say lead-only: {', '.join(named[:5])}" + (f" and {len(named) - 5} more" if len(named) > 5 else "") + "."
                + (f" The status {status.capitalize()!r} also needs {' and '.join(needs)}".rstrip(".") + "." if needs else "")
            )
        elif (status in CORROBORATED_STATUSES and len(records) < len(supporting)
              and len(artifact_groups(records, artifact_by_id)) < 2 <= len(artifact_groups(supporting, artifact_by_id))):
            warnings.append(f"{owner}: fewer than 2 independent chains without lead-only artifacts. Verify the originals.")
        if rejected := [aid for aid in dict.fromkeys(supporting) if REJECTED_RE.match(artifact_by_id.get(aid, {}).get("status", ""))]:
            warnings.append(
                f"{owner}: rests on {', '.join(rejected)}, whose status in artifact-register.csv is rejected or excluded. "
                "Remove the link and review the grade, or correct the artifact's status."
            )
        if records and all(is_user_tree(artifact_by_id.get(aid, {})) for aid in records):
            warnings.append(
                f"{owner}: rests only on {', '.join(dict.fromkeys(records))}, which the register describes as a family tree. "
                "Find the record that the tree copies, or review the grade."
            )
    if status not in CORROBORATED_STATUSES:
        return warnings

    by_hash: dict[str, dict[str, str]] = {}
    for aid in supporting:
        artifact = artifact_by_id.get(aid, {})
        digest = artifact.get("sha256", "").lower()
        group = artifact_group(artifact)
        if group and SHA256_RE.fullmatch(digest):
            by_hash.setdefault(digest, {})[aid] = group
    def distinct(ids: Iterable[str]) -> bool:
        texts = [text for text in (rationale, *linked) if text]
        return not left_open(rationale) and not any(admits_copies(text, ids) for text in texts) and any(
            shows_distinct_entries(text, ids) for text in texts)

    advice = f" If they are distinct entries, name each artifact in {field} and say why."
    for matches in by_hash.values():
        if len(set(matches.values())) > 1 and not distinct(matches):
            warnings.append(
                f"{owner}: {', '.join(sorted(matches))} share a SHA-256 across independence groups. "
                f"Check for copies or distinct records in a composite scan.{advice}"
            )
    same_scan = {tuple(sorted(matches)) for matches in by_hash.values()}
    for ids, field in shared_locators(supporting, artifact_by_id).items():
        if ids not in same_scan and not distinct(ids):
            warnings.append(
                f"{owner}: {', '.join(ids)} cite the same {field} in different independence groups. "
                f"Review whether they show one entry or distinct entries.{advice}"
            )
    return warnings


def index_only_note(claims: Iterable[dict[str, str]], artifact_by_id: dict[str, dict[str, str]]) -> list[str]:
    """Name the Probable claims that rest on one source group of indexes or copies. Leads and family trees have their own warnings."""
    copies = {aid for aid, row in artifact_by_id.items() if label_key(row.get("originality", "")) in {"index", "derivative"}}
    found = []
    for row in claims if copies else ():
        ids = split_ids(row.get("artifact_ids", "")) if row.get("status", "").casefold() == "probable" else []
        if (ids and copies.issuperset(ids) and (records := [artifact_by_id[aid] for aid in ids])
                and len(set(filter(None, map(artifact_group, records)))) < 2 and not all(map(is_lead, records)) and not all(map(is_user_tree, records))):
            found.append(row.get("claim_id") or "<no ID>")
    return [f"{first_five(found)}: the grade Probable rests only on an index or another copy from one source. Read the original, or write Possible."] if found else []


OPEN_CONFLICT_RE = re.compile(
    r"\bunresolved|\bnot (?:yet )?(?:resolved|explained)|\bnierozstrzyg|\bnierozwiązan|\bungeklärt|\bungelöst|\bnon résolu"
    r"|\bне (?:разреш|реш|объясн|вирішен|поясн)|\bнеразреш|\bнерозв", re.I)
# "No conflict remains unresolved" and "a previously unresolved conflict" leave nothing open.
CLOSED_BEFORE_RE = re.compile(
    r"\b(?:(?:no longer|no more|not|nothing|none|previously|formerly|initially|już nie|wcześniej|dawniej|больше не|ранее|раньше|раніше|früher|zuvor)(?: (?:is|are|was|remains?|stays?|left))?"
    r"|(?:no|żaden|kein\w{0,2}) (?:other |further |open )?[^\W\d_]{4,20}(?: (?:with|in|about) [\w-]{1,20})?(?: (?:is|are|remains?|stays?|left|bleibt|ist))?(?: (?:still|now))?)\s$", re.I)
# "The unresolved conflict with A-3 is settled". A comma can start another subject, and "until it is settled" keeps it open.
CLOSED_AFTER_RE = re.compile(
    r"(?!.{0,80}\b(?:not|never|until|till|unless|if|when|once|cannot|be|remains?|still|nie|не|ні|nicht)\b)[^.;,!?\n]{0,80}?"
    r"\b(?:settled|resolved|solved|explained|answered|closed|rozstrzygnięt\w|wyjaśnion\w|rozwiązan\w|разреш[её]н\w?|реш[её]н\w?|устран[её]н\w?|вирішен\w|з.ясован\w|gelöst|geklärt|résolue?)\b", re.I)


@lru_cache(maxsize=None)  # A row reads its rationale several times, and each link reads the rationales of its claims.
def left_open(text: str) -> bool:
    """Say whether a rationale calls a conflict open. A conflict that the same sentence settles is closed."""
    for match in OPEN_CONFLICT_RE.finditer(text):
        before = re.split(r"[.;!?\n]", text[max(0, match.start() - 80):match.start()])[-1]
        after = re.split(r"[.;!?\n]", text[match.end():match.end() + 120])[0]
        if CLOSED_BEFORE_RE.search(before) and not re.search(r"\b(?:still|remains?|stays?)\b", after, re.I):
            continue
        if not CLOSED_AFTER_RE.match(after):
            return True
    return False


def open_or_unnamed(text: str, unnamed: list[str], field: str, item: str) -> str:
    """Say what keeps a conflict from being settled: the words of the text itself, or IDs without a reason."""
    if left_open(text):
        return f"The text in {field} calls the conflict open. Name {', '.join(unnamed)} in {field} and say how you settled it, or lower the grade"
    return f"Name {', '.join(unnamed)} in {field} and say why the {item} still holds"


ID_EDGE_RE, ID_REST_RE = re.compile(r"[\w-]"), re.compile(r"\w|-\w")
# These words point to a source and explain nothing.
POINTER_WORDS = set((
    "see and also artifact artifacts claim claims siehe und auch oraz patrz zob por także również смотри также див дивись також").translate(LOOKALIKE_FOLD).split())


@lru_cache(maxsize=None)  # Links and events read the rationale of a claim again.
def _reason_parts(rationale: str) -> tuple[str, list[int], list[int]]:
    """Return the folded text, the start of each word that can give a reason, and the start of each sentence."""
    folded = _id_key(rationale)
    plain = re.sub(r"(?<![\w-])[\w-]*\d[\w-]*", lambda m: " " * len(m[0]), folded)
    words = [m.start() for m in re.finditer(r"(?<![^\W\d_])[^\W\d_]{3,}", plain) if m[0] not in POINTER_WORDS]
    # "ks. A-3" and "f. 3" end no sentence.
    return folded, words, [0, *(m.end() for m in re.finditer(r"(?<=\w{4})[.!?]\s|;|\n", folded))]


def unnamed_contrary(rationale: str, contrary: Iterable[str]) -> list[str]:
    """Return the IDs that the rationale leaves out or names without a reason. Bare IDs explain nothing.

    The reason stands after the ID or before it in the same sentence.
    """
    contrary = list(dict.fromkeys(contrary))
    return contrary if not contrary or not rationale or left_open(rationale) else unexplained(rationale, contrary)


def unexplained(rationale: str, ids: Iterable[str]) -> list[str]:
    """Return the IDs that no reason in the text goes with, also in a text that leaves a conflict open."""
    contrary = list(dict.fromkeys(ids))
    folded, words, starts = _reason_parts(rationale)
    if not words:
        return contrary

    def explained(aid: str) -> bool:
        key = _id_key(aid)
        at = folded.find(key) if key else -1
        while at >= 0:
            if not ID_EDGE_RE.match(folded[at - 1:at]) and not ID_REST_RE.match(folded, at + len(key)):
                if words[-1] > at or words[bisect_right(words, at) - 1] >= starts[bisect_right(starts, at) - 1]:
                    return True
            at = folded.find(key, at + 1)
        return False

    return [aid for aid in contrary if not explained(aid)]


# "A-1 and A-2 are copies of one entry". A word such as "not" or "distinct" leaves the sentence open.
COPIES_RE = re.compile(
    r"\bcop(?:y|ies) of (?:one\b|a single\b|each other|the same\b|(?=[\w-]{0,20}\d)[^\W\d_]{1,10}-\d)"
    r"|\bsame (?:entry|act|record)\b(?! n(?:o|umber))"
    r"|\b(?:ten sam|tego samego) (?:akt|wpis)|\bодна и та же запись|\bтот же акт|\bтой самий (?:запис|акт)|\bта сама запис"
    r"|\b(?:derselbe|denselben|dieselbe|demselben) (?:eintrag|akte?)\b")
DISTINCT_RE = re.compile(r"\b(?:not|no|nor|never|distinct|different|separate|nie|różn\w*|не|ні|разн\w*|різн\w*|nicht|kein\w*|verschieden\w*)\b")


def _sentences(text: str) -> list[str]:
    """Split a rationale into sentences. A semicolon stays, because it can join IDs."""
    found, start = [], 0
    for match in re.finditer(r"\n|(?<=[\w)*_`])[.!?]\s", text):
        # "ks. A-3" and "f. 3" end no sentence. "A-2. Both" does.
        if match[0] == "\n" or re.match(r"\w{4}|.{3}[\d)*_`]", text[max(0, match.start() - 4):match.start()].rjust(4)) and not text[match.end():match.end() + 1].islower():
            found.append(text[start:match.end()])
            start = match.end()
    return [*found, text[start:]]


def admits_copies(text: str, ids: Iterable[str]) -> bool:
    """Say whether a sentence about these artifacts calls them copies of one entry."""
    return any(COPIES_RE.search(sentence) and not DISTINCT_RE.search(sentence) and named_ids(sentence, ids)
               for sentence in map(str.casefold, _sentences(text)))


def shows_distinct_entries(text: str, ids: Iterable[str]) -> bool:
    """Say whether the text names each artifact in a sentence that also gives a reason."""
    left = set(ids)
    for sentence in _sentences(text):
        # A bare ID before a semicolon belongs to the words after it: "A-1; A-2 are acts 51 and 52".
        waiting: set[str] = set()
        for part in sentence.split(";"):
            waiting |= named_ids(part, left) if left else set()
            if _reason_parts(part)[1]:
                left -= waiting
                waiting = set()
    return not left


def unsettled(rationale: str, linked: Iterable[str], contrary: Iterable[str]) -> list[str]:
    """Return the contrary artifacts that neither the row's own text nor a linked claim explains."""
    left = unnamed_contrary(rationale, contrary)
    if not left_open(rationale):  # The row itself can keep a conflict open.
        for text in linked:
            left = unnamed_contrary(text, left)
    return left


def twice_graded(claim_by_id: dict[str, dict[str, str]]) -> list[str]:
    """Name claims with the same people and the same words, but with different grades."""
    same: dict[tuple[frozenset[str], str], list[str]] = {}
    for cid, row in claim_by_id.items():
        if (words := re.sub(r"[\W_]+", " ", chain_key(row.get("claim_text", ""))).strip()) and row.get("status", ""):
            same.setdefault((frozenset(split_ids(row.get("subject_person_ids", ""))), words), []).append(cid)
    warnings = []
    for cids in same.values():
        by_grade: dict[str, str] = {}
        for cid in cids:
            by_grade.setdefault(claim_by_id[cid]["status"].casefold(), cid)
        first = list(by_grade.values())
        # A rationale such as "C-0040 replaces C-0007 after the second reading" settles the pair.
        if any(unnamed_contrary(claim_by_id[a].get("rationale", ""), [b]) and unnamed_contrary(claim_by_id[b].get("rationale", ""), [a])
               for i, a in enumerate(first) for b in first[i + 1:]):
            shown = [(cid, claim_by_id[cid]["status"]) for cid in (*first, *(cid for cid in cids if cid not in first))]
            warnings.append(f"{first_five(f'{cid} ({grade})' for cid, grade in shown)}: "
                            "one claim about the same people has different grades. "
                            "Keep one row, or name the other claim in rationale and say what differs.")
    return warnings


INDIRECT_PROOF_RE = re.compile(rf"\W{{0,3}}indirect proof(?: argument)?\s{{0,3}}(?:[:.]|[{DASHES}-](?=\s))\s{{0,3}}(?=(?:\S+\s+){{2}}\S)", re.I)


def checked_groups(artifact_ids: Iterable[str], artifact_by_id: dict[str, dict[str, str]]) -> set[str]:
    return artifact_groups((aid for aid in artifact_ids if (row := artifact_by_id.get(aid)) and not (
        is_lead(row) or is_unverified(row) or is_unreadable(row) or REJECTED_RE.match(row.get("status", "")))), artifact_by_id)


def only_leads(artifact_ids: Iterable[str], artifact_by_id: dict[str, dict[str, str]]) -> bool:
    """Say whether a row rests on nothing but leads of one chain. support_warnings then names all that the grade lacks in one line."""
    ids = list(artifact_ids)
    return bool(ids) and all(is_lead(artifact_by_id.get(aid, {})) for aid in ids) and len(artifact_groups(ids, artifact_by_id)) < 2


def argued_indirectly(texts: Iterable[str], artifact_ids: Iterable[str], artifact_by_id: dict[str, dict[str, str]]) -> bool:
    """Say whether a text starts with "Indirect proof:" and an argument, and two chains of checked records support it."""
    return any(map(INDIRECT_PROOF_RE.match, texts)) and len(checked_groups(artifact_ids, artifact_by_id)) > 1


def other_people_warning(
    owner: str, people: Iterable[str], cids: Iterable[str], claim_by_id: dict[str, dict[str, str]],
    person_ids: set[str], merged: dict[str, str], text: str, field: str = "rationale", labels: dict[str, str] | None = None,
) -> list[str]:
    """Question a row that cites a claim about nobody in the row. A merged person counts as the one who stays.

    A claim is also about the people whom claim_text names by ID, or by the full name in `labels`.
    """
    def stays(pid: str) -> str:
        for _ in range(9):
            pid = merged.get(pid) or pid
        return pid

    def named_in(claim_text: str, subjects: list[str]) -> bool:
        if any(stays(word) in people for word in re.findall(r"[\w-]+", claim_text.translate(DASH_FOLD)) if word in person_ids):
            return True
        # A namesake of the subject proves nothing.
        taken = " ; ".join((labels or {}).get(pid, "") for pid in subjects)
        rows = [dict(person_id=pid, preferred_label=(labels or {}).get(pid, "")) for pid in own]
        return bool(named_labels(claim_text, rows) - named_labels(taken, rows))

    own = [pid for pid in dict.fromkeys(people) if pid in person_ids]
    people = {stays(pid) for pid in own}
    others = []
    for cid in dict.fromkeys(cids) if people else ():
        subjects = [pid for pid in split_ids(claim_by_id.get(cid, {}).get("subject_person_ids", "")) if pid in person_ids]
        if (subjects and people.isdisjoint(map(stays, subjects)) and not any(merged.get(pid) == "" for pid in subjects)
                and unnamed_contrary(text, [cid]) and not named_in(claim_by_id[cid].get("claim_text", ""), subjects)):
            others.append(f"{cid} (about {first_five(subjects)})")
    return [f"{owner}: cites {', '.join(others)}, but this row names other people. "
            f"Check the claim ID, or name the claim in {field} and say why it counts."] if others else []


def other_pair_warning(
    rid: str, row: dict[str, str], claim_by_id: dict[str, dict[str, str]], pairs: Callable[[], dict[frozenset[str], str]],
    persons: dict[str, dict[str, str]], stays: Callable[[str], str],
) -> list[str]:
    """Question a link whose claims leave out one of its people, if a claim is about the two people of another link."""
    pair = [row.get("person_a_id", ""), row.get("person_b_id", "")]
    kept = frozenset(map(stays, pair))
    claims = {cid: claim_by_id[cid] for cid in split_ids(row.get("claim_ids", "")) if cid in claim_by_id}
    found = []
    subjects = {}
    for cid, claim in claims.items():
        subjects[cid] = frozenset(map(stays, split_ids(claim.get("subject_person_ids", ""))))
        if not subjects[cid] or kept <= subjects[cid]:
            return []
        if len(subjects[cid]) == 2 and subjects[cid] & kept and (other := pairs().get(subjects[cid])):
            found.append((cid, other))
    if not found or len(kept) != 2 or "" in kept:
        return []
    open_claims = unnamed_contrary(row.get("rationale", ""), [cid for cid, _ in found])
    people = [persons[pid] for pid in pair if pid in persons]
    for cid, claim in claims.items():
        text = claim.get("claim_text", "")
        named = {pid for pid in re.findall(r"[\w-]+", text.translate(DASH_FOLD)) if pid in persons} | named_labels(text, people)
        if kept <= subjects[cid] | set(map(stays, named)):
            return []
    return [f"{rid}: cites {cid}, which is about {' and '.join(sorted(subjects[cid]))}, the people of {other}. "
            "Check the claim ID, or name the claim in rationale and say why it counts." for cid, other in found if cid in open_claims]


DENIAL_RE = re.compile(r"\b(?:not|never|no|nie|не|ні|nicht|kein\w{0,2})\b|n['’]t\b", re.I)


# These words can bring another person into a sentence whose subject is somebody else.
KIN_WORD_RE = re.compile(
    r"\b(?:sons?|daughters?|child\w*|wife|husband|spouses?|father\w*|mother\w*|parent\w*|brothers?|sisters?|sibling\w*|twins?|widow\w*|heirs?|heiress|witness\w*|god\w+|grand\w+"
    r"|uncle|aunt|cousins?|nephew|niece|relative\w*|relati\w+|family|marri\w*|wed|wedding|informant|sponsor|declarant|midwife|neighbou?r\w*|him|them|her"
    r"|syn\w*|córk\w*|dzieck\w*|dzieci|żon\w*|męż\w*|mąż|ojc\w*|ojciec|matk\w*|brat\w*|siostr\w*|rodzic\w*|świad\w*|ślub\w*|małż\w*|wnu\w*|teść\w*|zięć\w*"
    r"|сын\w*|доч\w*|реб[её]н\w*|дет[иь]\w*|жен\w*|муж\w*|от[е]?ц\w*|мат[ьи]\w*|брат\w*|брак\w*|сестр\w*|родител\w*|свидет\w*|восприемн\w*|внук\w*|внуч\w*"
    r"|син\w*|дитин\w*|діт\w*|дружин\w*|чоловік\w*|батьк\w*|свід\w*|шлюб\w*|онук\w*"
    r"|sohn\w*|tochter|töchter|kind\w*|ehefrau|frau|ehemann|mann|vater\w*|mutter\w*|bruder\w*|schwester\w*|eltern\w*|enkel\w*|zeug\w*|pat(?:e|in|en)|heirat\w*|verheiratet"
    r"|fils|fille|enfant\w*|femme|mari|père|mère|témoin\w*|épou\w*|hij[oa]s?|espos[oa]|padres?|madre|testigo\w*|hermano|hermana)\b", re.I)
# "Birth of Jan Nowak" and "On 3 March 1879 Jan Nowak was born" start with other words than the name.
LEAD_WORDS = set(
    "on in of the at about circa c ca a an birth baptism death burial christening record act entry number no born died "
    "urodzenie urodziny chrzest smierc zgon pogrzeb akt w dnia dn roku рождение рождения крещение смерть погребение акт в году народження хрещення смерті у "
    "geburt taufe tod begrabnis eintrag von am im naissance bapteme deces acte de du le".split())


class ClaimNames:
    """Find the registered person whose full name opens a claim, written as in the register."""

    def __init__(self, persons: Iterable[dict[str, str]]) -> None:
        self.names: dict[str, dict[int, dict[tuple[str, ...], set[str]]]] = {}
        for person in persons:
            for words in filter(None, map(full_name, written_names(person))) if person.get("person_id") else ():
                form = tuple(_name_form(words)[0])
                forms = {form, tuple(word for word in form if word != ",")}
                if form.count(",") == 1:
                    comma = form.index(",")
                    forms.add(form[comma + 1:] + form[:comma])
                elif "," not in form:
                    forms.add((form[-1], ",", *form[:-1]))
                for key in forms:
                    self.names.setdefault(key[0], {}).setdefault(len(key), {}).setdefault(key, set()).add(person["person_id"])

    def opening(self, text: str) -> tuple[str, set[str]]:
        """Return the first word of the name that opens the text, and the people who bear this name."""
        words = _name_form(_name_words(text[:200]))[0]
        for start, word in enumerate(words[:20]):
            for size, names in sorted(self.names.get(word, {}).items(), reverse=True):
                if found := names.get(tuple(words[start:start + size])):
                    return word, found
            if word[:1].isalpha() and word not in LEAD_WORDS and word not in TITLE_WORDS and not month_number(word):
                break
        return "", set()


def other_name_warning(
    cid: str, row: dict[str, str], subjects: list[str], names: Callable[[], ClaimNames], persons: dict[str, dict[str, str]], stays: Callable[[str], str],
) -> list[str]:
    """Question a claim that opens with the full name of a registered person who is no subject. A kinship word or a subject's given name leaves it open."""
    text = row.get("claim_text", "")
    if not text or not subjects or any(pid not in persons for pid in subjects):
        return []
    # Most claims name their subject as the register does.
    if any((label := persons[pid].get("preferred_label", "")) and label.partition(" ")[0] in text for pid in subjects):
        return []
    first, found = names().opening(text)
    kept = {stays(pid) for pid in found}
    if len(kept) != 1 or "" in kept or kept & set(map(stays, subjects)) or KIN_WORD_RE.search(text):
        return []
    own = [[word for word in _name_form(words)[0] if word.isalpha()] for pid in subjects for words in map(full_name, written_names(persons[pid])) if words]
    # A subject without a full name in these letters can stand in the text under another spelling.
    if not all(any(words and words[0].isascii() == first.isascii() for words in map(full_name, written_names(persons[pid]))) for pid in subjects):
        return []
    written = _name_form(_name_words(text[:4000]))[0]
    named = next(iter(kept))
    surnames = {word for words in map(full_name, written_names(persons.get(named, {}))) for word in _name_form(words)[0]}
    given = {word[:4] for words in own for word in words if word not in surnames and len(word) > 1}
    if set(subjects) & set(re.findall(r"[\w-]+", text.translate(DASH_FOLD))) or any(
            word.startswith(start) or len(word) > 2 and start.startswith(word) for word in set(written) for start in given):
        return []
    return [f"{cid}: claim_text names {named}, but subject_person_ids holds {first_five(subjects)}. "
            "Check whom the claim is about, or name the subject in claim_text."]


def tied_people(*registers: tuple[Iterable[dict[str, str]], tuple[str, ...]]) -> dict[str, set[int]]:
    """Return for each person the rows that name several people, such as a link, a marriage or a claim about a family. Disproven rows count for nothing."""
    rows: dict[str, set[int]] = {}
    number = 0
    for register, fields in registers:
        for row in register:
            people = [pid for field in fields for pid in split_ids(row.get(field, ""))]
            if len(people) > 1 and row.get("status", "").casefold() not in {"disproven", "contradicted"}:
                number += 1
                for pid in people:
                    rows.setdefault(pid, set()).add(number)
    return rows


def other_records_warning(
    cid: str, row: dict[str, str], subjects: list[str], records: list[str], artifact_by_id: dict[str, dict[str, str]],
    persons: dict[str, dict[str, str]], stays: Callable[[str], str], ties: Callable[[], dict[str, set[int]]], field: str = "rationale",
) -> list[str]:
    """Question an established claim or event whose records all name only other people. A relative, a reason or a record without people leaves it open."""
    named: dict[str, list[str]] = {}
    for aid in records:
        people = split_ids(artifact_by_id.get(aid, {}).get("person_ids", ""))
        if not people or any(pid in subjects or pid not in persons for pid in people):
            return []
        named[aid] = people
    own = {stays(pid) for pid in subjects}
    others = dict.fromkeys(pid for people in named.values() for pid in people)
    if not named or not own or "" in own or any(pid not in persons for pid in subjects) or any(stays(pid) in own or not stays(pid) for pid in others):
        return []
    if set(named) - set(unexplained(row.get("rationale", ""), named)):
        return []
    tied = ties()
    if any(tied.get(a, set()) & tied.get(b, set()) for a in subjects for b in others):
        return []
    # The claim or the record can name both sides. The name of a namesake says nothing.
    subject_rows, other_rows = ([dict(persons[pid], person_id=pid) for pid in ids] for ids in (subjects, others))
    labels = [" ; ".join(name for person in rows for name in written_names(person)) for rows in (subject_rows, other_rows)]
    words = set(re.findall(r"[\w-]+", row.get("claim_text", "").translate(DASH_FOLD)))
    if words & set(others) or (found := named_labels(row.get("claim_text", ""), other_rows)) and found - named_labels(labels[0], other_rows):
        return []
    shown = " ; ".join(artifact_by_id[aid].get("names_as_written", "") for aid in named)
    if shown.strip(" ;") and (found := named_labels(shown, subject_rows)) and found - named_labels(labels[1], subject_rows):
        return []
    return [f"{cid}: status {row.get('status', '')!r} rests only on records about other people: "
            f"{first_five(f'{aid} (about {first_five(people)})' for aid, people in named.items())}. "
            f"Check artifact_ids and the person_ids of each record, or name the record in {field} and say why it counts."]


def names_kin(text: str) -> bool:
    return bool(KIN_WORD_RE.search(text)) or any(map(ROMANCE_KIN_WORD_RE.fullmatch, re.findall(r"[^\W\d_]+", text)))


def claim_ties(text: str, subjects: set[str], pair: set[str], person_ids: set[str]) -> bool:
    """Say whether an established claim can assert a tie between both people. A claim about a third person can refute it."""
    if DENIAL_RE.search(text):
        return False
    if not subjects or pair <= subjects:
        return True
    return subjects | {word for word in re.findall(r"[\w-]+", text.translate(DASH_FOLD)) if word in person_ids} == pair


def unbacked_declared_groups(
    declared: str,
    valid_groups: set[str],
    artifact_ids: Iterable[str],
    malformed: dict[str, set[str]],
) -> list[str]:
    if names_no_group(declared):
        return []  # A lone mark names no group. In a list it poses as one more.
    already_reported = {
        g for aid in artifact_ids for g in malformed.get(aid, ())
    }
    labels = {source_group_key(g): g for g in split_ids(declared)}
    return sorted(g for key, g in labels.items() if key not in valid_groups and key not in already_reported)


def blank_group_rows(undeclared: list[tuple[str, str, str, list[str]]], ungrouped: set[str], artifact_by_id: dict[str, dict[str, str]]) -> dict[str, list[tuple[str, str, str]]]:
    """Return for each record without a group the rows that declare one for it, as (row, group, error).

    A row shows the record if it leaves one group open and cites one record without a group and no record of an undeclared group. Then the other rows with this group follow.
    """
    declared: dict[str, int] = Counter(owner for _, owner, _, _ in undeclared)
    found: dict[tuple[str, str], list[tuple[str, str, str]]] = {}
    others = []
    for error, owner, group, cited in undeclared:
        open_records = [aid for aid in dict.fromkeys(cited) if aid not in artifact_by_id or not artifact_group(artifact_by_id[aid])]
        if not ungrouped.isdisjoint(open_records) and not names_no_group(group):
            if declared[owner] == len(open_records) == 1 and "The cited artifacts hold:" not in error:
                found.setdefault((open_records[0], source_group_key(group)), []).append((owner, group, error))
            else:
                others.append((error, owner, group, open_records))
    for error, owner, group, open_records in others:
        for aid in open_records:
            if (aid, source_group_key(group)) in found:
                found[aid, source_group_key(group)].append((owner, group, error))
                break
    result: dict[str, list[tuple[str, str, str]]] = {}
    for (aid, _), rows in found.items():
        result.setdefault(aid, []).extend(rows)
    at = {error: n for n, (error, *_) in enumerate(undeclared)}
    return {aid: sorted(rows, key=lambda row: at[row[2]]) for aid, rows in result.items()}


def declared_group(group: str, declared: str, living: Callable[[], set[str]]) -> str:
    """Quote a group that a row declares, or give its place in the list when its text can name a living person."""
    if holds_name(group, living()):
        return f"number {split_ids(declared).index(group) + 1} (it can name a living person)"
    return repr(clean_text(group))


def groups_held(declared: str, artifact_ids: Iterable[str], artifact_by_id: dict[str, dict[str, str]], living: Callable[[], set[str]]) -> str:
    """Name the groups of the cited artifacts that the row does not declare. One of them can be the new name of a group.

    `living` gives the words of name_words for people who can be alive. A group text with one of them stays out of the message.
    """
    named = {source_group_key(g) for g in split_ids(declared)}
    held: dict[str, list[str]] = {}
    for aid in dict.fromkeys(artifact_ids):
        if (group := artifact_group(artifact_by_id.get(aid, {}))) and group not in named:
            held.setdefault(group, []).append(aid)
    shown = []
    for ids in held.values():
        label = artifact_by_id[ids[0]]["independence_group"]
        shown.append(f"{'a group that can name a living person' if holds_name(label, living()) else clean_text(label)} ({first_five(ids)})")
    return f". The cited artifacts hold: {first_five(shown)}. Correct the group or the artifacts." if shown else ""


def is_unverified(artifact: dict[str, str]) -> bool:
    return UNVERIFIED_MARK in chain_key(artifact.get("provenance_level", ""))


UNREADABLE_WORDS = set((
    "unreadable illegible not-readable ilegível ilegivel ilegible illisible illeggibile nieczytelny nieczytelna nieczytelne unleserlich nicht-lesbar"
    " нечитаемо нечитаемый нечитаемая нечитаемое нечитаем нечитаема нечитабельно нечитабельний нечитабельна неразборчиво нерозбірливо не-читается не-читається").split())


def is_unreadable(artifact: dict[str, str]) -> bool:
    word = label_key(artifact.get("legibility", ""))
    return (word if word.isascii() else unicodedata.normalize("NFC", word)) in UNREADABLE_WORDS


# An AI chat deletes its files, and a blob address lives as long as its browser tab.
CHAT_PATH_RE = re.compile(r"\s{0,9}(?:(?:file:(?://(?:localhost)?)?)?/mnt/data/|sandbox:/|blob:(?=\w)|about:blank)", re.I)


def chat_only(artifact: dict[str, str]) -> bool:
    """Say whether nobody can open the source again. A saved scan, or a disk of this computer with that name, keeps the source."""
    path = artifact.get("source_url_or_path", "")
    return bool(CHAT_PATH_RE.match(path)) and not SCAN_PATH_RE.search(artifact.get("access_notes", "")) and not os.path.isfile(path.strip())


def chat_path_warning(artifacts: list[dict[str, str]], established: Iterable[tuple[str, list[str]]]) -> list[str]:
    """Name the artifacts behind established rows whose path opens only inside an AI chat or a browser tab. Do not quote the path."""
    lost = {row.get("artifact_id", "") for row in artifacts if chat_only(row) and not REJECTED_RE.match(row.get("status", ""))}
    if not lost:
        return []
    owners, used = [], []
    for owner, ids in established:
        if named := lost.intersection(ids):
            owners.append(owner)
            used.extend(aid for aid in ids if aid in named)
    used = list(dict.fromkeys(used))
    return [f"{first_five(used)}: source_url_or_path opens only inside one AI chat or one browser tab, and {first_five(owners)} rest{'s' if len(owners) == 1 else ''} on "
            f"{'it' if len(used) == 1 else 'them'}. Save the file in sources/ and write its path, such as sources/birth.jpg."] if used else []


def unverified_note(artifact_ids: Iterable[str], artifact_by_id: dict[str, dict[str, str]]) -> str:
    ids = list(dict.fromkeys(artifact_ids))
    stale = [aid for aid in ids if is_unverified(artifact_by_id.get(aid, {}))]
    unread = [aid for aid in ids if is_unreadable(artifact_by_id.get(aid, {}))]
    note = ""
    if stale:
        note = (f". {', '.join(stale)}: provenance_level still says {UNVERIFIED_MARK!r}. "
                "Update it if you inspected the original.")
    if unread:
        note = (f"{note or '.'} {', '.join(unread)}: legibility says that nobody can read the record. "
                "Find a readable copy or review the grade.")
    return note


# Usual words for a record that cannot stand as direct and original. Any other word can be a slip.
INDIRECT_WORDS = {"indirect", "negative", "lead-only"}
DERIVED_WORDS = {"index", "transcription", "transcript", "derivative", "copy", "translation", "abstract", "compiled", "lead-only"}


def field_note(artifact_ids: Iterable[str], artifact_by_id: dict[str, dict[str, str]]) -> str:
    """Name the values of directness and originality that the check for a direct record does not know."""
    odd = []
    for aid in dict.fromkeys(artifact_ids):
        row = artifact_by_id.get(aid, {})
        for field, known in (("directness", INDIRECT_WORDS | {"direct"}), ("originality", DERIVED_WORDS | DIRECT_ORIGINALS)):
            value = row.get(field, "")
            if not is_lead(row) and label_key(value) not in known and group_key(value) not in PLACEHOLDERS:
                # Another text, such as a web address, can hold a login.
                plain = len(value) <= 40 and re.fullmatch(r"[^\W\d_]+(?:[ -][^\W\d_]+){0,3}", value)
                odd.append(f"{aid} {field}" + (f" {value!r}" if plain else ""))
    return (f". The check does not know {first_five(odd)}. It accepts direct in directness, "
            "and original, image-of-original or official-extract in originality") if odd else ""


def no_direct_note(artifact_ids: list[str], artifact_by_id: dict[str, dict[str, str]], field: str = "rationale") -> str:
    """Say what keeps a grade without a direct record, or how to write an indirect proof."""
    odd = field_note(artifact_ids, artifact_by_id)
    note = odd + unverified_note(artifact_ids, artifact_by_id)
    if odd or len(checked_groups(artifact_ids, artifact_by_id)) < 2:
        return note
    return f"{note.rstrip('.')}. If indirect records prove it together, start {field} with 'Indirect proof:' and give the argument."


def has_direct_provenanced_record(
    artifact_ids: Iterable[str], artifact_by_id: dict[str, dict[str, str]]
) -> bool:
    for artifact_id in artifact_ids:
        row = artifact_by_id.get(artifact_id, {})
        provenance = row.get("provenance_level", "").strip().casefold()
        if (
            row.get("directness", "").casefold() == "direct"
            and not is_lead(row)
            and label_key(row.get("originality", "")) in DIRECT_ORIGINALS
            and not is_unreadable(row)
            and provenance not in PLACEHOLDERS
            and not is_unverified(row)
            and (
                row.get("source_url_or_path", "").strip().casefold() not in PLACEHOLDERS and not chat_only(row)
                or row.get("archival_reference", "").strip().casefold() not in PLACEHOLDERS
            )
        ):
            return True
    return False


def merge_faults(merged: dict[str, str], states: dict[str, str], person_ids: set[str]) -> tuple[list[str], list[str]]:
    """Question merges into a person whom the register lacks and merges in a circle. Add a note on merges that name nobody.

    `merged` gives the person who took over each merged one, and `states` the candidate_status of each person.
    """
    prefixes = {_id_key(_id_prefix(pid)) for pid in person_ids}
    lost: dict[str, list[str]] = {}
    nameless: list[str] = []
    for pid, other in merged.items():
        target = next((m[0] for m in MERGE_TARGET_RE.finditer(states.get(pid, "")) if m[0] != pid and (m[0] in person_ids or _id_key(m[1]) in prefixes)), "")
        if target and target not in person_ids:
            lost.setdefault(target, []).append(pid)
        elif not target and not other:
            nameless.append(pid)
    warnings = [f"{first_five(pids)}: candidate_status names {target}, which person-register.csv does not hold. "
                "Correct the ID, or add the row of the person who stays." for target, pids in lost.items()]
    seen: dict[str, str] = {}
    for start in merged:
        path, pid = [], start
        while pid in merged and pid not in seen:
            seen[pid] = start
            path.append(pid)
            pid = merged[pid]
        if path and seen.get(pid) == start:
            warnings.append(f"{first_five(path[path.index(pid):])}: candidate_status merges these people in a circle, so nobody stays. "
                            "Decide who stays, and clear candidate_status in that row.")
    return warnings, [f"{first_five(nameless)}: candidate_status speaks of a merge, but names no other person of the register. Write merged into ID."] if nameless else []


def parent_loops(children: dict[str, dict[str, str]]) -> list[str]:
    """Name each loop of more than two parent links. `children` gives the children of each parent with the row of the link.

    Two people who are each other's parents have their own warning.
    """
    found: list[str] = []
    place: dict[str, int] = {}  # The place of a person on the current path, or -1 once all their descendants are done.
    for start in children:
        if start in place:
            continue
        place[start] = 0
        path, walk = [start], [iter(children[start])]
        while path:
            child = next(walk[-1], None)
            if child is None:
                place[path.pop()] = -1
                walk.pop()
            elif child not in place:
                place[child] = len(path)
                path.append(child)
                walk.append(iter(children.get(child, ())))
            elif place[child] >= 0 and (size := len(path) - place[child]) > 2:
                ring = path[place[child]:place[child] + 6]
                rows = [children[a][b] for a, b in zip(ring[:5], [*ring[1:], child])]
                more = f" and {size - 5} more" if size > 5 else ""
                found.append(f"{', '.join(rows)}{more}: these parent links run in a circle, from {', '.join(ring[:5])}{more} back to {child}. "
                             "Nobody is their own ancestor. Check the direction and the person IDs of each row.")
    return found


def unknown_tie(value: str) -> str:
    """Return the words of a relationship type that the audit does not know."""
    kind, plain = label_key(unicodedata.normalize("NFC", value)), group_key(value)
    word = TIE_END_RE.sub("", kind)
    known = (kind in {"parent-of", "spouse-of", "spouse"} or kind in OTHER_KIN_TYPES or kind in PARTNER_TYPES or kind in KIN_WORDS or word in OTHER_TIES
             or FAMILY_TIE_RE.fullmatch(word) or plain in PLACEHOLDERS or NO_DATA_RE.match(plain))
    return "" if known else value


def unknown_event(value: str) -> str:
    """Return an event type that looks like a misspelled one, such as "berth". Any other type is free text, as the guide says."""
    kind, said = event_kind(value)
    if not 3 < len(kind) < 21 or " " in kind or event_use(kind) or kind in OTHER_EVENTS:
        return ""
    return said if get_close_matches(kind, COMPARED_EVENTS, 1, 0.75) else ""


def unknown_types(filename: str, rows: list[dict[str, str]], persons: list[dict[str, str]]) -> list[str]:
    """Name the types that the audit does not know, in one note. Show only a short word that is no part of a name in the person register."""
    field, unknown, left, advice = (
        ("relationship_type", unknown_tie, ("did not check this link", "did not check these links"), "Write parent-of or spouse-of if one of them fits. Any other tie can stay as it is.")
        if filename == "relationship-register.csv" else
        ("event_type", unknown_event, ("did not compare the date of this event", "did not compare the dates of these events"),
         "Write birth, death, baptism, burial, marriage or another type of the guide if one of them fits. Any other event can stay as it is."))
    strange = {value: word for value in {row.get(field, "") for row in rows} if value and (word := unknown(value))}
    if not strange:
        return []
    names = {word for row in persons for word in re.findall(r"[^\W\d_]+", row.get("preferred_label", "").casefold())}
    shown: dict[str, str] = {}
    hidden: set[str] = set()
    found, held_back = [], []
    for row in rows:
        if not (said := strange.get(row.get(field, ""))):
            continue
        found.append(row)
        word = said.casefold()
        if SHOWN_TYPE_RE.fullmatch(said) and word not in names and not any(len(part) > 3 and part in names for part in re.findall(r"[^\W\d_]+", word)):
            shown.setdefault(word, said)
        else:
            hidden.add(word)
            held_back.append(row)

    def lines_of(part: list[dict[str, str]]) -> str:
        return f"row{'' if len(part) == 1 else 's'} {first_five(str(getattr(row, 'number', 0)) for row in part)}"

    words = "these words" if len(shown) + len(hidden) > 1 else "this word" if shown else "this text"
    return [f"{' '.join(filter(None, (field, first_five(shown.values()))))}: the audit does not know {words} and {left[len(found) > 1]} ({lines_of(found)} of {filename}). {advice}"
            + (f" The audit does not print the text of {lines_of(held_back)}, because it can hold a name." if held_back else "")]


def rows_named(rows: list[dict[str, str]], name: str) -> str:
    """Say in which rows of a register the audit found something. A row that comes from no file has no number."""
    numbers = [str(row.number) for row in rows if getattr(row, "number", 0)]
    return f" See row{'' if len(numbers) == 1 else 's'} {first_five(numbers)} of {name}." if numbers else ""


BIOLOGICAL_WORDS = set((
    "biologiczny biologiczna biologiczne biologiczni biológico biológica biologico biologica biologique biologisch biologische biologischer biologisches leiblich leibliche leiblicher leibliches genetic"
    " genetyczny genetisch кровное кровный кровная кровний кровна кровне биологический биологическая биологическое біологічний біологічна біологічне").split())


def relationship_warnings(rows: list[dict[str, str]], people: set[str], notes: list[str] | None = None) -> list[str]:
    """Compare the rows. Append to `notes` the links that the audit skips because of a word of another language."""
    if rows and "relationship_type" not in rows[0]:
        return missing_columns("relationship-register.csv", rows, {"biological_legal_household"})
    warnings = []
    seen: dict[tuple[str, str, str, str, bool], str] = {}
    first: dict[tuple[str, str, str, str], tuple[str, int]] = {}
    parents: dict[str, dict[str, str]] = {}
    children: dict[str, dict[str, str]] = {}
    links: dict[tuple[str, str], str] = {}  # The first established row for each parent and child, in any role.
    turned: set[tuple[str, str]] = set()
    spouses: dict[tuple[str, str], str] = {}
    skipped: dict[tuple[str, str], list[dict[str, str]]] = {}
    foreign: list[dict[str, str]] = []
    checked = {(row.get("person_a_id", ""), row.get("person_b_id", "")) for row in rows
               if label_key(row.get("relationship_type", "")) == "parent-of" and row.get("status", "").casefold() not in {"disproven", "contradicted"}}
    for row in rows:
        rid = row.get("relationship_id", "")
        kind = label_key(row.get("relationship_type", ""))
        name = KIN_WORDS.get(kind if kind.isascii() else unicodedata.normalize("NFC", kind), kind)
        # A child-of row that repeats a parent-of row leaves nothing unchecked.
        mirrored = name in {"child", "child-of", "children"} and (row.get("person_b_id", ""), row.get("person_a_id", "")) in checked
        partners = kind in PARTNER_TYPES and group_key(row.get("biological_legal_household", "")) == "biological"
        if rid and (not kind or name in OTHER_KIN_TYPES or partners) and not mirrored:
            skipped.setdefault((kind, name), []).append(row)
        a, b = row.get("person_a_id", ""), row.get("person_b_id", "")
        if not rid or a == b or a not in people or b not in people:
            continue
        status = row.get("status", "").casefold()
        established = status in CORROBORATED_STATUSES or status in SINGLE_CHAIN_STATUSES
        rank = GRADE_RANK.get(status, {"unresolved": 0, "disproven": -1, "contradicted": -1}.get(status))
        if rank is None:
            continue
        stored_role = group_key(row.get("biological_legal_household", ""))
        if kind in {"spouse-of", "spouse"}:
            kind = "spouse-of"
            a, b = sorted((a, b))
            role = ""
            if established:
                spouses.setdefault((a, b), rid)
        elif kind == "parent-of":
            role = stored_role
            if established and role in BIOLOGICAL_WORDS:
                foreign.append(row)
            if established and role == "biological":
                parents.setdefault(b, {}).setdefault(a, rid)
            if established and role not in {"step", "household"}:  # Such a tie can join older and younger people.
                children.setdefault(a, {}).setdefault(b, rid)
            if established and (other := seen.get((kind, b, a, role, True))):
                warnings.append(f"{rid} and {other}: each person is the other's parent. Check the direction.")
                turned.add((min(a, b), max(a, b)))
            if established:
                links.setdefault((a, b), rid)
        else:
            continue
        other = seen.get((kind, a, b, role, not established)) if established or rank < 0 else None
        if not other and kind == "parent-of" and role in {"", "biological"} and (established or rank < 0):
            other = seen.get((kind, a, b, "" if role else "biological", not established))
        earlier, grade = first.setdefault((kind, a, b, stored_role), (rid, rank))
        if other or grade != rank:
            other = other or earlier
            warnings.append(f"{rid} and {other}: conflicting grades for the same {kind} relationship. Review both rows.")
        if established or rank < 0:
            seen.setdefault((kind, a, b, role, established), rid)
    if foreign and notes is not None:
        words = dict.fromkeys(group_key(row["biological_legal_household"]) for row in foreign)
        notes.append(f"{first_five(row['relationship_id'] for row in foreign)}: biological_legal_household says {first_five(words)}, so the parent checks skip "
                     f"{'this link' if len(foreign) == 1 else 'these links'}. Write biological.{rows_named(foreign, 'relationship-register.csv')}")
    for (kind, name), found in skipped.items():
        if (listed := warnings if kind == name else notes) is not None:
            listed.append(f"{first_five(row['relationship_id'] for row in found)}: relationship_type is {kind or 'blank'}, so the audit did not check {'this link' if len(found) == 1 else 'these links'}. "
                          "It checks parent-of (the parent stands first) and spouse-of. Use one of them if it fits."
                          + (" For parent-of, swap the two people." if name in CHILD_TYPES else "")
                          + (" For a couple without a marriage, keep it and write household in biological_legal_household." if kind in PARTNER_TYPES else "")
                          + rows_named(found, "relationship-register.csv"))
    for child, by_parent in parents.items():
        # Two people who are each other's parents have their own warning.
        older = [(parent, near) for near in by_parent for parent in parents.get(near, ()) if parent in by_parent and near not in parents.get(parent, ())]
        if len(by_parent) > 2:
            warnings.append(f"{', '.join(by_parent.values())}: {child} has {len(by_parent)} established biological parents "
                            f"({', '.join(by_parent)}). Review the identities, the roles and the grades."
                            + "".join(f" {parent} is also a biological parent of {near} ({parents[near][parent]}). Check whether {parent} is a grandparent." for parent, near in older))
        elif older:
            parent, near = older[0]
            warnings.append(f"{by_parent[parent]}, {by_parent[near]} and {parents[near][parent]}: {parent} is recorded as a biological parent of {child} and of {near}, "
                            f"who is also a biological parent of {child}. Check whether {parent} is a grandparent, and correct the row that is wrong.")
        for parent, rid in by_parent.items():
            if married := spouses.get((min(parent, child), max(parent, child))):
                warnings.append(f"{rid} and {married}: {parent} is recorded both as a biological parent and as a spouse of {child}. "
                                "Check the person IDs in both rows.")
    places = {link: n for n, link in enumerate(links)}
    warnings.extend(f"{rid} and {links[b, a]}: each person is the other's parent. Check the direction and the roles."
                    for (a, b), rid in links.items() if places.get((b, a), len(links)) < places[a, b] and (min(a, b), max(a, b)) not in turned)
    warnings.extend(parent_loops(children))
    return warnings


def case_path(base: Path, text: str) -> Path:
    """Locate a register path in the case folder, also one written on Windows."""
    path = base / text
    if "\\" in text and not path.exists():
        path = base / text.replace("\\", "/")
    return path


def tool_command(script: str, case_dir: Path, *options: str) -> str:
    """Return a complete command for another script of this skill."""
    def quote(text: str) -> str:
        return '"' + text.replace('"', "") + '"' if os.name == "nt" else shlex.quote(text)  # No Windows name holds a quotation mark.

    # A value from a register can start with "--" too, so each word gets quotes if it needs them.
    return " ".join(["python3", quote(str(Path(__file__).resolve().parent / script)), "--case-dir", quote(str(case_dir)),
                     *map(quote, options)])


def note_image(case_dir: Path, text: str) -> str:
    """Return the image path for a crop note: from the case folder if the file lies inside it, else only the file name."""
    # On a Mac, a Windows path or a file address would look like a name inside the case.
    if not re.match(r"\s*(?:[a-z]:|\\\\|[a-z][a-z0-9+.-]{1,20}:/)", text, re.I) or case_path(case_dir, text).is_file():
        path = case_path(case_dir, text)
        # The case folder or the scan can be a link, so try the path as written first.
        for full, base in ((os.path.abspath(path), os.path.abspath(case_dir)), (os.path.realpath(path), os.path.realpath(case_dir))):
            if Path(full).is_relative_to(base):
                return Path(full).relative_to(base).as_posix()
    return re.split(r"[\\/]", re.split("[?#]", text)[0] if "://" in text else text)[-1]


@lru_cache(maxsize=16384)
def link_holds_key(text: str) -> bool:
    """Say whether a web address holds a login or a field that gedcom_check.py hides as a key."""
    if "://" not in text:
        return False
    if __package__:
        from .gedcom_check import EMPTY_URL_FIELD_RE, URL_RE, _clean_url
    else:
        from gedcom_check import EMPTY_URL_FIELD_RE, URL_RE, _clean_url
    links = [EMPTY_URL_FIELD_RE.sub("", re.sub("%5bhidden%5d", "[hidden]", url, flags=re.I)) for url in URL_RE.findall(text)]
    return any(_clean_url(url) != url for url in links)


def clean_text(text: str) -> str:
    """Return a file name or a cell for a message, without an identity number, an email, a phone number, a login or a home folder."""
    if __package__:
        from .gedcom_check import EMAIL_RE, IDENTITY_RE, PHONE_RE, TEXT_PATH_RE, _clean_url
    else:
        from gedcom_check import EMAIL_RE, IDENTITY_RE, PHONE_RE, TEXT_PATH_RE, _clean_url
    text = _clean_url(" ".join(text.split()))
    for private in (EMAIL_RE, IDENTITY_RE, PHONE_RE):
        text = private.sub("[hidden]", text)
    path = TEXT_PATH_RE.search(text)
    return text[:path.start()] + "[hidden]" if path else text


HOME_FOLDER_RE = re.compile(
    r"\s*(?:file:/{0,2}(?:localhost)?)?(?:/(?:Users|home)/(?!Shared/)[^/\\]+/"
    r"|/?[a-z]:[\\/]{1,2}(?:Users|Documents and Settings)[\\/]{1,2}(?!Public[\\/])[^\\/]+[\\/])", re.I)


def home_folder_file(text: str) -> str:
    """Return the file name of a path inside a personal home folder, or an empty text."""
    if not HOME_FOLDER_RE.match(text):
        return ""
    # A file address can end in ?token=..., which a message must not repeat.
    path = re.split("[?#]", text)[0] if text.lstrip()[:5].casefold() == "file:" else text
    return re.split(r"[\\/]", urllib.parse.unquote(path.strip()))[-1] or "FILE"


def home_folder_warning(owner: str, field: str, text: str) -> list[str]:
    name = home_folder_file(text)
    return [f"{owner}: {field} shows the home folder of a computer user, and the path fails on another computer. "
            f"Copy the file into the case and write a path from the case folder, such as sources/{name}."] if name else []


IMPORT_FOLDERS = {"manual", "familysearch", "gwar"}  # register_search.py keeps its snapshots there.


# "sources/book.pdf, p. 12" and "sources/book.pdf (p. 12)"
PAGE_NOTE_RE = re.compile(
    r"(.*\.\w{2,5})(?:\s{0,3},\s{0,3}|\s{0,3}\(\s{0,2}|\s{1,3})(?:pages?|pp?|pag|strona|strony|str|s|seiten?|blatt|bl|folio|fol|ff?|karta|karty|k|image|frame"
    r"|страниц[аы]|стор|стр|с|листы?|лл?|аркуш|арк)\.?\s{0,3}\d[\w.,\s\u2013-]{0,40}\)?\s{0,3}$", re.I)
TEXT_SUFFIXES = {".txt", ".md", ".json", ".xml", ".doc", ".docx", ".odt", ".rtf", ".html", ".srt", ".vtt"}
EXPORT_FOLDERS = {"page", "alto"}  # A Transkribus export keeps the text of 0001.jpg in page/0001.xml and alto/0001.xml, and mets.xml beside these folders.


def unregistered_files(case_dir: Path, artifacts: Iterable[dict[str, str]], regions: Iterable[dict[str, str]]) -> list[str]:
    """List the files under sources and photos that no artifact, region or snapshot names."""
    def key(path: str) -> str:
        return unicodedata.normalize("NFC", os.path.normpath(path.strip().replace("\\", "/")).replace("\\", "/")).casefold()

    if not any(files for top in ("sources", "photos") for _, _, files in os.walk(case_dir / top)):
        return []
    base = key(str(case_dir)) + "/"
    paths: set[str] = set()
    names: set[str] = set()  # A note can name a second file without its folder.
    for row in (*artifacts, *regions):
        values = [row.get("source_url_or_path", ""), row.get("image_path", "")]
        if snapshot := SNAPSHOT_RE.search(row.get("access_notes", "")):
            values.append(snapshot[1])
        values.extend(SCAN_PATH_RE.findall(row.get("access_notes", "")))
        for value in filter(None, values):
            paths.update(key(part).removeprefix(base) for part in (value, value.partition("#")[0], *value.split(";")) if part.strip())
            if page := PAGE_NOTE_RE.match(value):
                paths.add(key(page[1]).removeprefix(base))
        for field in ("source_url_or_path", "access_notes", "reliability_notes", "summary", "notes"):
            names.update(key(name) for name in re.findall(r"(?<![^\s/\\;,\"'()<>])[^\s/\\;,\"'()<>]+\.\w{2,5}(?!\w)", row.get(field, ""))
                         if field != "source_url_or_path" or "," in row[field])
    stems = {os.path.splitext(path)[0] for path in paths}
    found = []
    for top in ("sources", "photos"):
        for folder, folders, files in os.walk(case_dir / top):
            place = Path(folder).relative_to(case_dir).as_posix()
            export = any(name.casefold() in EXPORT_FOLDERS for name in folders)
            scans = place.rpartition("/")[0] if place.rpartition("/")[2].casefold() in EXPORT_FOLDERS else place
            folders[:] = sorted(name for name in folders if not name.startswith(".") and key(f"{place}/{name}") not in paths
                                and not (place == "sources" and name in IMPORT_FOLDERS))
            if key(place) in paths:
                continue
            for name in sorted(files):
                path = key(f"{place}/{name}")
                # act77.txt beside a registered act77.jpg is its transcription.
                if not (name.startswith(".") or name.casefold() in {"thumbs.db", "desktop.ini"} or path in paths
                        or key(name) in names or os.path.splitext(path)[1] in TEXT_SUFFIXES and (
                            os.path.splitext(path)[0] in stems or scans != place and os.path.splitext(key(f"{scans}/{name}"))[0] in stems)
                        or export and name.casefold() in {"mets.xml", "metadata.xml"}):
                    found.append(f"{place}/{name}")
    return found


# The end of a file name in a sentence. noted_files looks for its start.
NOTED_FILE_RE = re.compile(r"\.\w{2,5}(?![\w/]|\.\w)")


def noted_files(files: list[str], case_dir: Path, texts: Iterable[tuple[str, str]]) -> set[str]:
    """Return the files that a text names, by path or by a name that no other file has. Each text comes with the folder that its paths start from.

    The longest name counts, so "photos/03 group.jpg" does not cover photos/group.jpg.
    """
    def key(path: str) -> str:
        return unicodedata.normalize("NFC", path).casefold().replace("\\", "/")

    wanted = {key(name): name for name in files}
    known: set[str] = set()
    named: dict[str, list[str]] = {}
    found: set[str] = set()
    for folder, text in texts:
        text = key(text[:2_000_000])
        for match in NOTED_FILE_RE.finditer(text):
            if not known:
                for top in ("sources", "photos"):
                    for place, _, names in os.walk(case_dir / top):
                        for name in names:
                            path = key(f"{Path(place).relative_to(case_dir).as_posix()}/{name}")
                            known.add(path)
                            named.setdefault(path.rpartition("/")[2], []).append(path)
                ends = {re.split(r"[^\w.-]", path)[-1][-12:] for path in known}
            if len(found) == len(files):
                return found
            near = text[max(0, match.end() - 250):match.end()].rpartition("\n")[2]
            if re.split(r"[^\w.-]", near)[-1][-12:] not in ends:
                continue
            for start in (m.start() for m in re.finditer(r"(?<![\w/.-])(?:\./)?[\w(\[.]", near)):
                name = near[start:].removeprefix("./")
                paths = [path for path in (name, f"{folder}/{name}") if path in known]
                # In "photos/old group.jpg" the last word belongs to a longer path.
                if not paths and "/" not in name and len(named.get(name, ())) == 1 and not re.search(r"/[^\s/|;,]*\s$", near[:start]):
                    paths = named[name]
                if paths:
                    found.update(wanted[path] for path in paths[:1] if path in wanted)
                    break
    return found


def saved_results(case_dir: Path, artifacts: Iterable[dict[str, str]]) -> list[str]:
    """List the saved search results that no artifact names as its snapshot."""
    def key(path: str) -> str:
        return unicodedata.normalize("NFC", os.path.normpath(path.strip().replace("\\", "/"))).casefold().replace("\\", "/")

    files = [f"{Path(folder).relative_to(case_dir).as_posix()}/{name}" for top in sorted(IMPORT_FOLDERS)
             for folder, _, names in os.walk(case_dir / "sources" / top) for name in sorted(names) if name.casefold().endswith(".json") and name[0] != "."]
    if not files:
        return []
    base = key(str(case_dir)) + "/"
    named = {key(value).removeprefix(base) for row in artifacts for value in (
        row.get("source_url_or_path", ""), *SNAPSHOT_RE.findall(row.get("access_notes", "")), *SCAN_PATH_RE.findall(row.get("access_notes", ""))) if value}
    return [name for name in files if key(name) not in named]


UNREAD_SCANS = {"partial", "unreadable", "blocked", "triaged", "skipped"}  # scan_log.py --resume lists them as pending.


def scan_log_words(case_dir: Path) -> tuple[dict[str, dict[str, tuple[int, bool]]], dict[str, dict[str, tuple[int, bool, bool]]]]:
    """Return the units that log each image name, and for each unit the pieces of its notes that start with a path in sources or photos.

    Each value holds the number of the last entry and whether it counts as read. For a piece it also says whether an entry was read.
    A log without a status counts as read. A group such as 008-009 counts as its images, by the rule of scan_log.py.
    """
    if __package__:
        from .scan_log import frames
    else:
        from scan_log import frames
    images: dict[str, dict[str, tuple[int, bool]]] = {}
    pieces: dict[str, dict[str, tuple[int, bool, bool]]] = {}
    try:
        with (case_dir / "scan-log.jsonl").open(encoding="utf-8", errors="replace") as handle:
            for number, line in enumerate(handle):
                try:
                    row = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(row, dict):
                    continue
                image, note = (unicodedata.normalize("NFC", str(row.get(name) or "")).casefold().replace("\\", "/") for name in ("image", "note"))
                unit = str(row.get("unit") or "")
                read = str(row.get("status") or "").casefold() not in UNREAD_SCANS
                for image in frames(image):
                    if image := image.rpartition("/")[2]:
                        images.setdefault(image, {})[unit] = (number, read)
                for piece in re.findall(r"(?<!\w)(?:sources|photos)/[^\n;\"'<>]{1,200}", note[:20_000]):
                    known = pieces.setdefault(unit, {})
                    known[piece] = (number, read, read or known.get(piece, (0, False, False))[2])
    except OSError:
        pass
    return images, pieces


def in_scan_log(files: list[str], case_dir: Path) -> tuple[list[str], list[str]]:
    """Return the unregistered files that the scan log covers: by path, by folder, or by image name in a folder of scans.

    The second list holds the files that the log names, but whose last entry is not "read".

    An image name in several folders counts only in a folder that a note of its unit names.
    """
    if not files:
        return [], []
    images, pieces = scan_log_words(case_dir)
    if not images and not pieces:
        return [], []
    if __package__:
        from .scan_log import frames
    else:
        from scan_log import frames

    def key(name: str) -> str:
        return unicodedata.normalize("NFC", name).casefold()

    known: set[str] = set()
    folders: set[str] = set()
    places: dict[str, set[str]] = {}  # The folders that hold a file of this name, also a registered one.
    for top in ("sources", "photos"):
        for folder, _, names in os.walk(case_dir / top):
            place = key(Path(folder).relative_to(case_dir).as_posix())
            if "/" in place:
                known.add(place)
                folders.add(place)
            for name in map(key, names):
                known.add(f"{place}/{name}")
                places.setdefault(os.path.splitext(name)[0], set()).add(place)
    logged: dict[str, tuple[int, bool]] = {}
    unit_folders: dict[str, set[str]] = {}
    for unit, found in pieces.items():
        for piece, (number, last, once) in found.items():
            # A name can hold spaces, and a sentence can go on after it. The longest name counts.
            for cut in sorted({m.start() for m in re.finditer(r"[\s,.:)\]]|$", piece)}, reverse=True):
                if (path := piece[:cut].rstrip("/. ")) in known:
                    # The last entry for a file counts. A folder holds many images, so one that was read is enough.
                    entry = (number, once or logged.get(path, (0, False))[1]) if path in folders else (number, last)
                    logged[path] = max(entry, logged.get(path, entry))
                    unit_folders.setdefault(unit, set()).update((path, path.rpartition("/")[0]))
                    break

    def by_image(path: PurePosixPath) -> list[bool]:
        """Return whether each unit that logs this image has read it."""
        if path.parts[0] != "sources" or len(path.parts) < 3:
            return []
        folder, alone = str(path.parent), len(places.get(path.stem, ())) < 2
        last: dict[str, tuple[int, bool]] = {}
        logs = [images.get(name, {}) for name in (path.name, path.stem)]
        if len(group := frames(path.stem)) > 1:
            # One file can hold a double page. It is read if each of its images is read.
            parts = [images.get(name, {}) for name in group]
            logs.append({unit: (max(part[unit][0] for part in parts), all(part[unit][1] for part in parts)) for unit in parts[0] if all(unit in part for part in parts)})
        for entries in logs:
            for unit, entry in entries.items():
                if folder in unit_folders[unit] if unit in unit_folders else alone:
                    last[unit] = max(entry, last.get(unit, entry))
        return [read for _, read in last.values()]

    covered, unread = [], []
    for name in files:
        path = PurePosixPath(key(name))
        # An entry for the image itself says more than a note that names its path or folder.
        if found := by_image(path) or [logged[place][1] for place in map(str, (path, *path.parents)) if place in logged][:1]:
            (covered if any(found) else unread).append(name)
    return covered, unread


def by_folder(files: list[str]) -> list[str]:
    """Shorten a list of files: single files first, then each folder of more than five files with its count."""
    counts = Counter(name.rpartition("/")[0] for name in files)
    large = {folder: count for folder, count in counts.items() if count > 5 and "/" in folder}
    return [name for name in files if name.rpartition("/")[0] not in large] + [f"{folder}/ ({count} files)" for folder, count in large.items()]


def newer_spreadsheets(case_dir: Path) -> list[str]:
    """Name the spreadsheet copies that someone saved after the register that the audit reads."""
    try:
        found = sorted(path for path in case_dir.iterdir() if path.suffix.casefold() in {".xlsx", ".xlsm", ".xls", ".ods", ".numbers"})
    except OSError:
        return []
    newer = []
    for path in found:
        register = case_dir / f"{path.stem.casefold()}.csv"
        try:
            if register.name in REGISTER_SCHEMAS and path.stat().st_mtime_ns > register.stat().st_mtime_ns:
                newer.append(f"{path.name} is newer than {register.name}")
        except OSError:
            continue
    return [f"{'; '.join(newer)}. The audit reads only the CSV file. If the spreadsheet holds your last changes, "
            "export it as CSV UTF-8 under the register's name."] if newer else []


OUTSIDE_PATH_RE = re.compile(r"\s*(?:[a-z]:[\\/]|\\\\(?=\w)|~[\w.-]{0,40}[\\/]|/(?![\s/\\]|ark:)|\.\.[\\/])", re.I)


def outside_case(row: dict[str, str], case_dir: Path) -> bool:
    """Say whether an artifact names a file outside the case folder. A home folder has its own warning."""
    text = row.get("source_url_or_path", "")
    if not text or text.startswith("http") or "\0" in text:
        return False
    text = re.sub(r"^\s*file:(?://(?:localhost)?)?(?=/)", "", text, flags=re.I)
    if "://" in text or not (OUTSIDE_PATH_RE.match(text) or ".." in text and os.path.normpath(text.replace("\\", "/")).startswith("../")):
        return False
    if home_folder_file(text) or any(case_path(case_dir, scan.strip()).is_file() for scan in SCAN_PATH_RE.findall(row.get("access_notes", ""))):
        return False
    if not os.path.isabs(text) and not re.match(r"\s*(?![a-z]:)[^~\\]", text, re.I):
        return True  # A path of Windows or of a home folder. It would look like a name inside the case.
    path = case_path(case_dir, text.strip())
    return not any(Path(full(path)).is_relative_to(full(case_dir)) for full in (os.path.abspath, os.path.realpath))


_REGISTER_NAMES = "|".join(name[:-4] for name in REGISTER_SCHEMAS)
# Google Sheets names a downloaded tab "Nowak case - claims-register.csv".
COPY_NAME_RE = re.compile(
    rf"(?:.*\s[{DASHES}-]\s|(?:.*\s)?(?:copy of|kopia|kopie|kopi|kopie von|копия|копія|copi[ea] d[ei]|cópia de|kopi[ea]? a[vf]|kopie van|másolat)\s)\s*({_REGISTER_NAMES})(?:[\s(\[].*)?"
    rf"|({_REGISTER_NAMES})(?:[\s(\[]|[_.{DASHES}-]?(?:\d|cop|kop|коп)"
    rf"|[_.]old(?![^\W_])|[_.{DASHES}-](?:v\d|(?:backup|bak|final|new|stara|stare|stary|nowa|nowy|alt|neu|стар\w\w|нов\w\w)(?![^\W_]))).*", re.I | re.S)


def register_copies(case_dir: Path) -> list[str]:
    """Name files such as "claims-register (1).csv" and "scan-log 2.jsonl", which the audit does not read."""
    try:
        names = sorted(path.name for path in case_dir.iterdir() if path.suffix.casefold() in {".csv", ".xlsx", ".xlsm", ".xls", ".ods", ".numbers", ".jsonl"})
    except OSError:
        return []
    logs = [name for name in names if name.casefold().endswith(".jsonl")]
    names = [name for name in names if name not in logs]
    logs = [name for name in logs if "scan-log" in name.casefold() and name != "scan-log.jsonl"] if "scan-log.jsonl" in logs else []
    copies = {name: f"{(match[1] or match[2]).casefold()}.csv" for name in names if (match := COPY_NAME_RE.fullmatch(name.rpartition(".")[0]))}
    shown, shown_logs = (first_five(re.sub(r"[^\s()@]+@[^\s()@]+", "[hidden]", name) for name in found) for found in (copies, logs))
    # scan_log.py prints the same words.
    return [f"Other scan logs beside scan-log.jsonl: {shown_logs}. Images logged there do not count here. "
            "If two computers logged this case, compare the files and add the missing lines."] * bool(logs) + [
            f"{shown}: the name looks like a copy of a register. The audit reads only {', '.join(dict.fromkeys(copies.values()))}. "
            "Compare each copy with its register, then move or delete it."] * bool(copies)


VERIFIED_RE = re.compile(
    r"(?:verified|checked|confirmed|reviewed|inspected|accepted|zweryfikowan\w|sprawdzon\w|potwierdzon\w|проверен\w?|подтвержд[её]н\w?|перевірен\w|підтверджен\w|geprüft|verifiziert|bestätigt|verificad[oa]|verificat[oa]|vérifiée?)\b")
# The texts that register_search.py writes for a lead.
LEAD_TEXTS = (
    ("summary", re.compile(r"\b(?:search|index|image|card) lead\b[^;]{0,40}; verify ", re.I)), ("repository_or_archive", re.compile(r"verify from source|; verify (?:holding archive|original card image)", re.I)),
    ("provenance_level", re.compile("; original unverified", re.I)), ("reliability_notes", re.compile("Unverified lead; inspect original record", re.I)))


def lead_fields(row: dict[str, str], case_dir: Path) -> list[str]:
    """Return the fields of a verified record that still hold what the import of a search lead wrote."""
    status = group_key(row.get("status", ""))
    if not VERIFIED_RE.match(status) or "?" in status or DENIAL_RE.search(status):
        return []
    found = [field for field, pattern in LEAD_TEXTS if "verif" in (text := row.get(field, "")).casefold() and pattern.search(text)]
    if label_key(row.get("source_type", "")) == "index" and label_key(row.get("originality", "")) in {"original", "image-of-original", "official-extract"}:
        found.insert(0, "source_type")
    if (digest := row.get("sha256", "").strip().lower()) and (snapshot := SNAPSHOT_RE.search(row.get("access_notes", ""))):
        try:
            path = case_path(case_dir, snapshot[1].strip()).resolve()
            if path.is_relative_to(case_dir.resolve()) and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
                found.append("sha256")
        except (OSError, ValueError, RuntimeError):
            pass
    return found


def file_warnings(
    artifact_by_id: dict[str, dict[str, str]], case_dir: Path, notes: list[str] | None = None, skipped: list[str] | None = None,
) -> list[str]:
    """Compare stored hashes with files inside the case. Ignore addresses and outside paths.

    Without a hash, add only a missing file, and add it to `notes`. Append to `skipped` each artifact whose hash had no file to compare.
    """
    warnings = []
    base = case_dir.resolve()
    digests: dict[Path, str] = {}

    def problem(source: str, expected: str) -> str | None:
        """Return "" for a matching file and None when the text names no case file."""
        if "://" in source or group_key(source) in PLACEHOLDERS:
            return None
        try:
            path = case_path(base, source).resolve()
            if not path.is_file() and "#" in source:
                path = case_path(base, source.partition("#")[0]).resolve()
            if not path.is_file() and (page := PAGE_NOTE_RE.match(source)) and case_path(base, page[1]).is_file():
                path = case_path(base, page[1]).resolve()
            if not path.is_relative_to(base) or path.is_dir():
                return None
            if not path.is_file():
                # Free text such as "album, box 2" is no path. Report only names under a real case folder.
                if ";" not in source and path.parent != base and (
                        (top := path.relative_to(base).parts[0]) in {"sources", "photos"} or (base / top).is_dir()):
                    return f"{source} not found in the case folder. Check the path or restore the file."
                return None
            if not expected:
                return ""
            if path not in digests:
                digest = hashlib.sha256()
                with path.open("rb") as handle:
                    while chunk := handle.read(1 << 20):
                        digest.update(chunk)
                digests[path] = digest.hexdigest()
        except PermissionError:
            return f"cannot read {source}. Check file access."
        except (OSError, ValueError, RuntimeError):
            return None
        if digests[path] != expected:
            return f"{source} differs from its stored SHA-256. Check whether the file changed or the hash belongs to another copy."
        return ""

    for aid, row in artifact_by_id.items():
        expected = row.get("sha256", "").lower()
        sources = [row.get("source_url_or_path", "")]
        if not expected:
            # Only one plain file name counts here. "sources/album, box 2" and a list of scans name no single file.
            if len(re.findall(r"\.\w{2,5}(?=[\s,;#]|$)", sources[0])) == 1 and re.search(r"\.\w{2,5}(?:#\S*)?$", sources[0]) and "*" not in sources[0]:
                if notes is not None and (text := problem(sources[0], "")):
                    notes.append(f"{aid}: {text}")
            continue
        if not SHA256_RE.fullmatch(expected):
            continue
        # An import hashes its snapshot. The user can replace that hash with the hash of a scan.
        if snapshot := SNAPSHOT_RE.search(row.get("access_notes", "")):
            sources.insert(0 if is_lead(row) else 1, snapshot[1].strip())
        scans = [path.strip() for path in SCAN_PATH_RE.findall(row.get("access_notes", ""))]
        sources[len(sources) if is_lead(row) else 0:0] = scans
        found = []
        for source in sources:
            result = problem(source, expected)
            if result == "":
                break
            found.append(result)
        else:
            if text := next(filter(None, found), None):
                if snapshot and not is_lead(row) and not scans and " differs from its stored SHA-256." in text and found[0] is None:
                    text = (f"the import snapshot {snapshot[1].strip()} differs from the stored SHA-256. If that is the hash of your scan, add "
                            "scan=PATH to access_notes, such as scan=sources/act-12.jpg. Otherwise check whether the snapshot changed.")
                warnings.append(f"{aid}: {text}")
            elif skipped is not None:
                skipped.append(aid)
    return warnings


def names_other_file(artifact: dict[str, str], region: dict[str, str], scan_hash: str, case_dir: Path) -> bool:
    """Say whether the artifact's sha256 rules out the cropped scan. Pages of a larger file have their own hash."""
    recorded = artifact.get("sha256", "").lower()
    if not SHA256_RE.fullmatch(recorded) or recorded == scan_hash or MULTIPAGE_RE.search(artifact.get("source_url_or_path", "")):
        return False
    notes = " ".join((region.get("notes", ""), artifact.get("access_notes", ""), artifact.get("reliability_notes", "")))
    name = re.split(r"[/\\]", region.get("image_path", ""))[-1]
    if EXPORTED_RE.search(notes) or not name or re.search(rf"(?<![\w.-]){re.escape(name)}(?!\w)", notes):
        return False
    snapshot = SNAPSHOT_RE.search(artifact.get("access_notes", ""))
    try:
        return not snapshot or hashlib.sha256(case_path(case_dir, snapshot[1].strip()).read_bytes()).hexdigest() != recorded
    except (OSError, ValueError):
        return True


def audit_regions(
    rows: list[dict[str, str]], case_dir: Path,
    artifact_by_id: dict[str, dict[str, str]], claim_by_id: dict[str, dict[str, str]], notes: list[str] | None = None,
) -> tuple[list[str], list[str]]:
    if __package__:
        from .gedcom_check import _clean_url
    else:
        from gedcom_check import _clean_url
    errors, warnings = [], []
    for row in rows:
        rid = row.get("region_id") or "<no ID>"
        aid = row.get("artifact_id", "")
        if aid not in artifact_by_id:
            errors.append(f"{rid}: unknown artifact_id {one_line(aid, artifact_by_id) or '(blank)'}")
        for cid in split_ids(row.get("claim_ids", "")):
            claim = claim_by_id.get(cid)
            if claim is None:
                errors.append(f"{rid}: unknown claim_id {one_line(cid, claim_by_id)}")
            elif aid not in split_ids(claim.get("artifact_ids", "")) + split_ids(claim.get("contradicting_artifact_ids", "")):
                warnings.append(f"{rid}: {cid} does not cite {aid or 'an artifact'}. Check the link.")
        box = None
        try:
            box = parse_region_box(row.get("box", ""))
        except ValueError as exc:
            errors.append(f"{rid}: {exc}")
        rotation = row.get("rotation", "")
        if rotation not in ROTATIONS:
            errors.append(f"{rid}: rotation must be 0, 90, -90 or 180")
        image = row.get("image_path", "")
        scan = case_path(case_dir, image)
        if not image:
            warnings.append(f"{rid}: image_path is blank. Enter the path of the scan from the case folder")
        elif not scan.is_file():
            warnings.append(f"{rid}: image_path does not point to a local scan: {image}. Folder searched: {scan.parent}")
        warnings.extend(home_folder_warning(rid, "image_path", image))
        if group_key(row.get("locator", "")) in PLACEHOLDERS:
            warnings.append(f"{rid}: missing locator (page, folio or entry)")
        if (row.get("reading") or row.get("translation")) and group_key(row.get("reader", "")) in PLACEHOLDERS:
            warnings.append(f"{rid}: name the reader")
        if row.get("translation") and not row.get("reading"):
            warnings.append(f"{rid}: translation without a reading in the original language")
        sidecar = case_dir / "crops" / f"{rid}.json"
        crop_again = tool_command("evidence_crop.py", case_dir, "--region", rid, "--replace") if box else ""
        if box and not sidecar.is_file() and (saved_images := [
                name for name in (f"{rid}.png", f"{rid}-page.jpg") if (case_dir / "crops" / name).is_file()]):
            warnings.append(f"{rid}: {' and '.join(f'crops/{name}' for name in saved_images)} {'have' if len(saved_images) > 1 else 'has'} no source note "
                            f"crops/{rid}.json, which holds the scan hash and the locator. Run {crop_again} to cut it again, or restore the note.")
        if box and sidecar.is_file():
            try:
                saved = json.loads(sidecar.read_text(encoding="utf-8"))
                # evidence_crop.py hides login values in the note. Older notes keep them.
                current = (saved["artifact_id"], saved["image_path"] in (image, note_image(case_dir, image)),
                           saved["box"], saved["rotation"], _clean_url(saved["locator"]))
                scan_hash = saved["image_sha256"]
                lost = [name for name in (f"{rid}.png", f"{rid}-page.jpg") if not (case_dir / "crops" / name).is_file()]
                if lost:
                    text = (f"{rid}: {' and '.join(f'crops/{name}' for name in lost)} {'are' if len(lost) > 1 else 'is'} missing, but the note "
                            f"crops/{rid}.json is there. Run {crop_again} to cut it again, or restore the file.")
                    # A note without the pixel box is no work of evidence_crop.py, so the images may never have existed.
                    if "crop_pixels" in saved:
                        warnings.append(text)
                    elif notes is not None:
                        notes.append(text)
            except (OSError, ValueError, KeyError, TypeError):
                warnings.append(f"{rid}: cannot read crops/{rid}.json")
            else:
                if current != (aid, True, list(box), int(rotation or 0) if rotation in ROTATIONS else None,
                               _clean_url(row.get("locator", ""))):
                    warnings.append(f"{rid}: the saved crop differs from the register. Make a new crop.")
                elif scan.is_file() and hashlib.sha256(scan.read_bytes()).hexdigest() != scan_hash:
                    warnings.append(f"{rid}: the scan changed after you made the crop. Check it and make a new crop.")
                elif names_other_file(artifact_by_id.get(aid, {}), row, scan_hash, case_dir):
                    warnings.append(f"{rid}: the cropped scan does not match the sha256 of {aid}. Check that image_path is that artifact. "
                                    "If someone exported the page from it, say so in notes.")
    return errors, warnings


def audit_places(rows: list[dict[str, str]]) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    for row in rows:
        pid = row.get("place_id") or "<no ID>"
        precision = group_key(row.get("precision", ""))
        if precision not in PLACEHOLDERS | PLACE_PRECISIONS:
            warnings.append(f"{pid}: precision must be one of {', '.join(sorted(PLACE_PRECISIONS))}")
        latitude, longitude = row.get("latitude", ""), row.get("longitude", "")
        if not latitude and not longitude:
            continue
        try:
            valid = abs(float(latitude)) <= 90 and abs(float(longitude)) <= 180
        except ValueError:
            valid = False
        if not valid:
            errors.append(f"{pid}: give both latitude (-90 to 90) and longitude (-180 to 180) in decimal degrees")
        if precision in PLACEHOLDERS:
            warnings.append(f"{pid}: coordinates without precision")
        if group_key(row.get("source", "")) in PLACEHOLDERS:
            warnings.append(f"{pid}: coordinates without a source")
    return errors, warnings


def julian_date_fault(calendar: str, written: str, date_sorted: str) -> str:
    """Say what is wrong if date_sorted repeats or misconverts the day of a Julian date, or return an empty text."""
    calendar = group_key(calendar)
    if len(date_sorted) != 10 or not JULIAN_RE.match(calendar) or NEW_STYLE_RE.search(calendar):
        return ""
    year, month, day = map(int, date_sorted.split("-"))
    if not 1000 <= year < 9999:
        return ""
    shown = datetime(year, month, day)
    numbers = sorted(int(n) for n in re.findall(r"\d{1,4}", written))
    known = full_dates(written)

    def shift(date: datetime) -> int:
        century = (date.year - (date.month <= 2)) // 100
        return century - century // 4 - 2

    def written_as(date: datetime) -> bool:
        # The shift never keeps the day of the month, so the month can be a word in any language.
        return (date.year, date.month, date.day) in known if known else numbers in (sorted((date.year, date.day)), sorted((date.year, date.month, date.day)))

    gregorian = shown + timedelta(days=shift(shown))
    repeated = (f"calendar is Julian, but date_sorted {date_sorted} repeats the day in date_as_written. "
                f"Put the Gregorian date in date_sorted, here {gregorian:%Y-%m-%d}.")
    for pair in DOUBLE_DAY_RE.finditer(written):
        first, second = int(pair[1]), int(pair[2])
        for julian, other in ((first, second), (second, first)):
            if julian + shift(shown) - other in {0, 28, 29, 30, 31}:
                return repeated if year in numbers and (day, gregorian.day) == (julian, other) else ""
    if written_as(shown):
        return repeated
    if LOOSE_DATE_RE.search(YEAR_LABEL_RE.sub(" ", written)):
        return ""
    # Take the usual slips only: the shift of another century, or a shift in the wrong direction.
    candidates = [shown - timedelta(days=days) for days in (10, 11, 12, 13)]
    if any(written_as(date) and date + timedelta(days=shift(date)) == shown for date in candidates):
        return ""
    if date := next(filter(written_as, (*candidates, gregorian)), None):
        return (f"calendar is Julian, but date_sorted {date_sorted} is not the Gregorian form of the day in date_as_written. "
                f"The shift is {shift(date)} days, which gives {date + timedelta(days=shift(date)):%Y-%m-%d}. Review both dates.")
    if written_year_differs(calendar, written, date_sorted):  # It has its own message.
        return ""
    fits = []
    for parts in known:
        # Before 1752 an English year began in March.
        for year in (parts[0], parts[0] + 1) if parts[1] <= 3 and parts[0] <= 1752 else (parts[0],):
            try:
                date = datetime(year, *parts[1:])
                fits.append((shift(date), date + timedelta(days=shift(date))))
            except (ValueError, OverflowError):
                return ""  # Such as 29 February 1900, which only the Julian calendar has.
    # A few days off can be another day of the same record, such as the baptism after the birth.
    if fits and all(abs((shown - day).days) > 7 for _, day in fits):
        return (f"calendar is Julian, but date_sorted {date_sorted} is not the Gregorian form of the day in date_as_written. "
                f"The shift is {fits[0][0]} days, which gives {fits[0][1]:%Y-%m-%d}"
                + (f" or {fits[1][1]:%Y-%m-%d}" if len(fits) > 1 else "") + ". Review both dates.")
    return ""


def written_year_differs(calendar: str, written: str, date_sorted: str) -> bool:
    """Say whether the only year in date_as_written disagrees with date_sorted. Other calendars and loose dates pass."""
    calendar, written = group_key(calendar), written.translate(DASH_FOLD)
    years = FOUR_DIGITS_RE.findall(written)
    julian = bool(JULIAN_RE.match(calendar))
    if (calendar and not julian and not GREGORIAN_RE.match(calendar)) or len(years) != 1:
        return False
    if YEAR_SPAN_RE.search(written) or LOOSE_DATE_RE.search(YEAR_LABEL_RE.sub(" ", written)):
        return False
    year, shown = int(years[0]), int(date_sorted[:4])
    # A blank calendar can also hide a Hebrew, Islamic or Coptic year.
    if year == shown or not calendar and (not 1000 <= year <= 2100 or shown - year in {283, 284} or 540 <= abs(shown - year) <= 600):
        return False
    # A Julian December falls in January. Before 1752 an English year began in March.
    early = date_sorted[5:7] in ({"", "01", "02", "03"} if shown <= 1752 else {"", "01"})
    return not (shown == year + 1 and (julian or early and not calendar))


# "About 1880", "ok. marca 1880" and "um 3. März 1880". In "about noon on 15 March 1879" the doubt concerns the hour.
ABOUT_WORDS = (r"(?:(?:c|ca|cca|cir|circa(?: il)?|zirka|abt|about|approx|approximately|around|est|estimated|ok|około|ок|около|прибл|приблизительно"
               r"|примерно|бл|близько|біля|коло|приблизно|um|gegen|etwa|ungefähr|env|environ|vers|hacia|alrededor de|cerca de|aprox|aproximadamente"
               r"|mniej więcej|omkring|omkr|cirka|kring|noin|kolem|asi|přibližně|okolo|oko|око|приближно|περίπου(?: το)?|περί(?: το)?|γύρω στο|körülbelül|kb|körül|táján"
               r"|apie|maždaug|aptuveni|umbes|ongeveer|omstreeks|rond|por volta de|aproximativ|în jurul(?: anului)?|în jur de)(?![^\W\d_])|~|≈)")
BORN_WORDS = (r"(?:(?:born|b|died|d|urodzon[ya]|ur|zmarł[ya]?|zm|geboren|geb|gestorben|gest|родил(?:ся|ась)|род|умер(?:ла)?|ум|народи(?:вся|лася)|нар"
              r"|помер(?:ла)?|nacid[oa]|née?|nat[oa])\.?\s{1,3})?")
ABOUT_RE = re.compile(
    rf"\W{{0,3}}{BORN_WORDS}{ABOUT_WORDS}[\s.~]{{0,4}}"
    r"(?:(?!noon|midn|dawn|morn|even|połud|półn|полд|полн|утр|вечер|опів|полуд|mittag|mittern|morgen|abend|midi|minuit|mediod|mañan|tarde|noche"
    r"|rano|ранк|midd|poled|půln|noci|délb|délu|déle|éjf|μεσ|vidur|pusna|pusdi|miezul|amiaz|keskp|keskö|puolip|keskip)[^\W\d_]{3,12}\.?\s{1,3}){0,2}"
    r"([0-9]{1,2}(?:st|nd|rd|th)?[\s./-]{1,3}(?:[^\W\d_]{3,12}[.,]?\s{1,3}|[0-9]{1,2}[./-]))?[0-9]{4}(?![0-9])")
# "1880 circa" and "1880 (около)". In "1880 (ok)" the word can mean that the year is right.
YEAR_ABOUT_RE = re.compile(
    rf"\W{{0,3}}{BORN_WORDS}[0-9]{{4}}(?:\s?[rгр]\.)?\s{{0,3}}[,(\[]?\s{{0,3}}(?!ok(?!\.)){ABOUT_WORDS}\W{{0,3}}$")


# A spreadsheet turns the call number 12-3 into 12-Mar and 456789000000 into 4.56789E+11.
ROUNDED_NUMBER_RE = re.compile(r"[0-9]{1,3}(?:[.,][0-9]{1,15})?E\+[0-9]{1,3}", re.I)
DAY_MONTH_RE = re.compile(r"[0-9]{1,2}[-.]([^\W\d_]{3,4})\.?|([^\W\d_]{3,4})\.?-[0-9]{2}")


def sheet_call_number(text: str) -> bool:
    """Say whether a call number looks like a value that a spreadsheet made. III-12 and MAR-12 can be real ones."""
    if ROUNDED_NUMBER_RE.fullmatch(text):
        return True
    match = DAY_MONTH_RE.fullmatch(text)
    word = (match[1] or match[2]) if match else ""
    return bool(word and not word.isupper() and not re.fullmatch("[ivx]+", word, re.I) and month_number(word.casefold()))


DIGIT_DATE_RE = re.compile(r"([0-9]{1,2})\s?([./-])\s?([0-9]{1,2})\s?\2\s?([0-9]{4})\s?(?:[гrр]\.?)?")
ISO_DATE_RE = re.compile(r"([0-9]{4})\s?[./-]\s?([0-9]{1,2})\s?[./-]\s?([0-9]{1,2})\.?")
WEEKDAY = (r"(?:(?:(?:sun|mon|tue|wed|thu|fri|sat)[a-z]{0,7}|(?:sonn|mon|diens|donners|frei|sams)tag|mittwoch|sonnabend|niedziel[aeęi]|poniedzia\w{2,4}|wtor\w{2,3}|środ[aęy]|czwart\w{2,3}"
           r"|piąt\w{2,3}|sobot[aęy]|воскресень\w|понедельник\w?|вторник\w?|сред[ауы]|четверг\w?|пятниц\w|суббот\w|неділ\w|понеділ\w{2,3}|вівтор\w{2,3}|серед[ауи]|четвер\w{0,2}|п.ятниц\w|субот\w"
           r"|(?:lun|mar|mercre|jeu|vendre|same)di|dimanche|(?:lune|marte|mercole|giove|vener)dì|sabato|domenica|lunes|martes|miércoles|jueves|viernes|sábado|domingo)[.,]{0,2}\s)?")
WORD_DATE_RES = tuple(re.compile(pattern) for pattern in (
    WEEKDAY + r"(?:(?:den|le|el|il|am|dnia|the|die|addì|addi|a dì)\s)?(?P<day>[0-9]{1,2})(?:st|nd|rd|th|er|º|-?го|-?s?ten)?[\s./-]{1,3}(?:(?:of|de|dnia|des|mensis)\s|d'\s?)?(?P<month>[^\W\d_]{1,12})[\s./,-]{1,3}(?:(?:de|del|do|anno)\s)?(?P<year>[0-9]{4})"
    r"\s?(?:[гrрm]\.?|рок[уи]|року|года|roku)?",
    WEEKDAY + r"(?P<month>[^\W\d_]{3,12})\.?\s(?P<day>[0-9]{1,2})(?:st|nd|rd|th)?,?\s(?P<year>[0-9]{4})",
    r"(?P<year>[0-9]{4})(?:[.,]|\s?m\.|\smetų)?\s(?P<month>[^\W\d_]{3,12})\.?\s(?P<day>[0-9]{1,2})\.?(?:\s?d\.|\s(?:d|dien\w{1,2}))?",
    r"(?P<year>[0-9]{4})\.?\sgada\s(?P<day>[0-9]{1,2})\.?\s(?P<month>[^\W\d_]{3,12})"))
# A full date inside a sentence. full_dates reads it.
FIND_DATE_RE = re.compile(
    r"(?<![\w./-])(?:[0-9]{1,2}\s?[./-]\s?[0-9]{1,2}\s?[./-]\s?[0-9]{4}|[0-9]{4}\s?[./-]\s?[0-9]{1,2}\s?[./-]\s?[0-9]{1,2}|"
    + "|".join(re.sub(r"\?P<\w+>", "", pattern.pattern) for pattern in WORD_DATE_RES) + r")(?![\w/-])", re.I)
# The first letters of each month without diacritics. Listopad is November in Polish and October in Croatian, so it stays out.
MONTH_STEMS = tuple(tuple(stems.split()) for stems in (
    "jan янв січ stycz led gen ene sijec sausi", "feb фев лют lut fev unor veljac vasari", "mar mrz maa maer мар берез brez ozuj kovo kovas",
    "apr апр abr avr квіт kwie dub travn travan baland", "may mai maj mei mag маи мая трав kvet svib geguz",
    "jun июн черв czerw cervn giu juin lipnj lipan birzel", "jul июл липн lipc lipiec lug juil cervenc srpnj srpan liepos liepa", "aug авг серп sierp srpna srpen ago aou kolov rugpj",
    "sep set сен верес wrze zari szept rujn rujan rugsej", "oct okt окт жовт pazdz out ott rijn rijen spali", "nov ноя noi studen lapkr", "dec дек груд grud dez dic pros des gruod"))
ROMAN_MONTH = {name: n for n, name in enumerate("i ii iii iv v vi vii viii ix x xi xii".split(), 1)}


@lru_cache(maxsize=512)
def month_number(word: str) -> int:
    """Read the name of a month in the usual languages, or a Roman month. Return 0 for another word."""
    if word in ROMAN_MONTH:
        return ROMAN_MONTH[word]
    plain = re.sub("[\u0300-\u036f]+", "", unicodedata.normalize("NFD", word))
    found = [n for n, stems in enumerate(MONTH_STEMS, 1) if len(plain) > 2 and plain.startswith(stems)]
    return found[0] if len(found) == 1 else 0


def about_years(written: str) -> int:
    """Return how many years the comparisons allow for a date such as "about 1880"."""
    written = group_key(written[:200])
    match = ABOUT_RE.match(written)
    return 3 if YEAR_ABOUT_RE.match(written) else 0 if not match else 1 if match[1] else 3


@lru_cache(maxsize=4096)
def is_loose(written: str) -> bool:
    """Say whether a date gives only a limit, a span or another number."""
    return bool(LOOSE_DATE_RE.search(YEAR_LABEL_RE.sub(" ", written)) or OPEN_ESTIMATE_RE.search(written))


def moved(day: str, years: int) -> str:
    return f"{min(max(int(day[:4]) + years, 0), 9999):04d}{day[4:]}" if years else day


@lru_cache(maxsize=256)
def event_kind(event_type: str) -> tuple[str, str]:
    """Return the type to check and the words to quote. A remark leaves the type, unless it names another person or act."""
    text = event_type.strip()
    match = EVENT_REMARK_RE.fullmatch(text)
    if not match or OTHER_EVENT_RE.search(match[2]):
        return group_key(text), text
    return group_key(match[1]), match[1]


# "Aos 3 dias do mês de março" and "3rd day of March" give the day in a longer form.
LONG_DAY_RE = re.compile(
    r"^(?:(?:aos?|em|a los|al|on|the|this)\s){0,2}([0-9]{1,2})(?:st|nd|rd|th)?\s(?:dias?|días?|day)\s(?:do|del?|of)\s(?:(?:the\s)?(?:mês|mes|month)\s(?:de|of)\s)?")
# Scribes counted September as the seventh month, so "7bre" and "8ber" stand for September and October.
SHORT_MONTH_RE = re.compile(r"(?<![^\W_])(7|8|9|10|x)(?:bre|bro|ber|bris)(?![^\W_])")
SHORT_MONTHS = {"7": "september", "8": "october", "9": "november", "10": "december", "x": "december"}


def plain_date(written: str) -> str:
    """Return a date for the patterns, with a long day and an old short month in their usual form."""
    text = group_key(written.translate(DASH_FOLD))
    if "b" in text:
        text = SHORT_MONTH_RE.sub(lambda m: SHORT_MONTHS[m[1]], text)
    return LONG_DAY_RE.sub(r"\1 ", text) if "d" in text else text


def full_dates(written: str) -> list[tuple[int, int, int]]:
    """Return the year, month and day of a full date in each order that its form allows. A doubt or an unknown month gives none."""
    if len(written) > 60:
        return []
    text = plain_date(written)
    found: list[tuple[int, int, int]] = []
    if match := DIGIT_DATE_RE.fullmatch(text):
        first, second, year = int(match[1]), int(match[3]), int(match[4])
        found = [(year, second, first)] + ([(year, first, second)] if match[2] != "." else [])
    elif match := ISO_DATE_RE.fullmatch(text):
        found = [(int(match[1]), int(match[2]), int(match[3]))]
    elif match := next((m for m in (pattern.fullmatch(text) for pattern in WORD_DATE_RES) if m), None):
        if month := month_number(match["month"]):
            found = [(int(match["year"]), month, int(match["day"]))]
    return [parts for parts in found if 1 <= parts[1] <= 12 and 1 <= parts[2] <= 31]


PORTUGUESE_NUMBERS = {word: value for value, words in (
    *enumerate("um|hum dois tres quatro cinco seis sete|septe oito nove dez onze doze treze catorze|quatorze quinze dezasseis|dezesseis dezassete|dezessete dezoito dezanove|dezenove".split(), 1),
    *zip(range(20, 100, 10), "vinte trinta quarenta cinquenta|cincoenta sessenta setenta oitenta noventa".split()),
    *zip(range(100, 1000, 100), "cento duzentos trezentos quatrocentos quinhentos seiscentos setecentos oitocentos novecentos".split()), (1000, "mil")) for word in words.split("|")}
# "Aos dezoito dias do mês de maio de mil novecentos e doze" in a parish register.
SPELLED_DATE_RE = re.compile(
    r"(?:(?:aos?|em|no|a)\s)?(?:dia\s)?([a-z0-9 ]{1,30}?)\s(?:dias?\s)?(?:do|de)\s(?:me[sz]\s(?:de|do)\s)?([a-z]{4,9})\s(?:do\sann?o\s)?de\s(mil(?:\s[a-z]{1,12}){0,8})[.,]?")


def spelled_number(text: str) -> int:
    """Read a number in Portuguese words, or return 0 for any other text."""
    total, below = 0, 10000
    for word in text.split():
        if word != "e":
            value = PORTUGUESE_NUMBERS.get(word, 0)
            if not 0 < value < below:
                return 0
            total, below = total + value, 1000 if value == 1000 else 100 if value >= 100 else 10 if value >= 20 else 1
    return 0 if text.endswith(" e") else total  # "mil novecentos e" lacks its end.


def date_in_figures(written: str) -> str:
    """Return a Portuguese date in words as "18 de maio de 1912", and any other text as it is."""
    if len(written) > 160 or "mil" not in written.casefold():
        return written
    match = SPELLED_DATE_RE.fullmatch(" ".join(_fold(written).split()))
    if not match or not month_number(match[2]):
        return written
    day = int(match[1]) if re.fullmatch("[0-9]{1,2}", match[1]) else 1 if match[1] == "primeiro" else spelled_number(match[1])
    year = spelled_number(match[3])
    return f"{day} de {match[2]} de {year}" if 1 <= day <= 31 and year >= 1500 else written


# "March 1879", "w marcu 1879", "03.1879" and "1879-03". Martinmas and Mariä are no months, and Jul can be Christmas.
MONTH_DATE_RE = re.compile(
    r"(?:(?:in|im|w|we|в|у|en|the)\s)?(?P<word>(?!mart[iy]n|marcin|mari|jul\s)[^\W\d_]{3,12})\.?,?\s(?:(?:of|de|del|do)\s)?(?P<year>[0-9]{4})"
    r"\s?(?:[гrр]\.?|рок[уи]|року|года|roku)?|(?P<month>[0-9]{1,2})\.(?P<year2>[0-9]{4})|(?P<year3>[0-9]{4})-(?P<month3>[0-9]{2})")


def month_only(written: str) -> tuple[int, int] | None:
    """Return the year and month of a date without a day."""
    match = MONTH_DATE_RE.fullmatch(plain_date(written)) if len(written) <= 60 else None
    if not match:
        return None
    month = month_number(match["word"]) if match["word"] else int(match["month"] or match["month3"])
    return (int(match["year"] or match["year2"] or match["year3"]), month) if 1 <= month <= 12 else None


def written_day_differs(calendar: str, written: str, date_sorted: str) -> str:
    """Return "day" or "month" if date_sorted holds another one than the date in date_as_written, or an empty text.

    A year alone, a doubt, an unknown month and a calendar other than Gregorian pass.
    """
    calendar = group_key(calendar)
    if len(date_sorted) < 7 or calendar and not GREGORIAN_RE.match(calendar):
        return ""
    found = full_dates(written)
    shown = tuple(map(int, date_sorted.split("-")))
    if not found and (alone := month_only(written)):
        # Without a calendar, the last days of a Julian month fall in the next one.
        return "month" if alone[0] == shown[0] and alone[1] != shown[1] and (calendar or alone[1] + 1 != shown[1]) else ""
    if not found or any(parts[0] != shown[0] for parts in found) or any(parts[:len(shown)] == shown for parts in found):
        return ""
    if not calendar:  # Someone can convert a Julian date, also one day wrong, without naming the calendar.
        for year, month, day in found:
            century = (year - (month <= 2)) // 100
            for days in range(century - century // 4 - 3, century - century // 4):
                try:
                    converted = datetime(year, month, day) + timedelta(days=days)
                except (ValueError, OverflowError):
                    continue
                if (converted.year, converted.month, converted.day)[:len(shown)] == shown:
                    return ""
    return "day" if any(parts[1] == shown[1] for parts in found) else "month"


def is_real_day(parts: tuple[int, int, int]) -> bool:
    try:
        return bool(datetime(*parts))
    except ValueError:
        return False


# Verbs of a sentence.
EVENT_VERBS = dict.fromkeys(("urodził", "urodziła", "urodzony", "urodzona", "naquit", "nacque", "nació"), "birth") | dict.fromkeys(
    ("zmarł", "zmarła", "starb", "verstarb", "verstorben", "mourut", "morì", "murió", "falleció"), "death") | dict.fromkeys(
    ("poślubił", "poślubiła", "heiratete", "épousa", "sposò"), "marriage")
# All words that name one of the five events in event_type. In a sentence the last ones can describe a relative: "filho do falecido João".
EVENT_TYPE_WORDS = VITAL_WORDS | RITE_WORDS | EVENT_VERBS | {word: use for use, words in (
    ("birth", "urodzenia рождения рожден рождён рождена nascido nascida nascidos nasceu nacido nacida"),
    ("death", "zmarły śmierci zgonu смерти кончина скончался скончалась sterbefall décédé décédée falecido falecida falecidos faleceu morreu morto morta óbitos obito fallecido fallecida defuncion"
     " muerto muerta deceduto deceduta decesso"),
    ("baptism", "chrztu окрещен окрещён охрещений охрещена batizado batizada batizados baptizado baptizada baptismo bautizado bautizada baptisé baptisée battezzato battezzata"),
    ("burial", "pochowek pochówek pogrzebu захоронение захоронен захоронена похорони поховано beisetzung beigesetzt bestattet enterro enterrado enterrada sepultamento sepultado sepultada sepelio inhumación"
     " inhumé inhumée enterré enterrée obsèques sépulture sepolto sepolta seppellito tumulazione"),
    ("marriage", "ślubu małżeństwa zaślubieni женитьба повенчан повенчаны венчался венчались одружився одружилася весілля vermählung casado casada casados matrimónio matrimônio marié mariée mariés"
     " sposato sposata sposati nozze")) for word in words.split()}
# Names of a record. The date can be the day of its issue.
RECORD_NAMES = {word: use for use, words in (
    ("birth", "birth record|birth certificate|birth entry|akt urodzenia|assento de nascimento|certidão de nascimento|registo de nascimento|registro de nascimento|acta de nacimiento|partida de nacimiento"
     "|acte de naissance|atto di nascita|geburtsurkunde|geburtseintrag|свидетельство о рождении|запись о рождении|свідоцтво про народження|запис про народження"),
    ("death", "death record|death certificate|death entry|akt zgonu|assento de óbito|certidão de óbito|registo de óbito|registro de óbito|acta de defunción|partida de defunción|acte de décès|atto di morte"
     "|sterbeurkunde|sterbeeintrag|свидетельство о смерти|запись о смерти|свідоцтво про смерть|запис про смерть"),
    ("baptism", "baptism record|baptismal record|baptism certificate|baptism entry|akt chrztu|assento de batismo|assento de baptismo|registo de batismo|registo de baptismo|acta de bautismo|partida de bautismo"
     "|acte de baptême|atto di battesimo|taufeintrag|taufurkunde|запись о крещении|запис про хрещення"),
    ("burial", "burial record|burial certificate|burial entry|akt pogrzebu|assento de enterro|acte de sépulture|begräbniseintrag|запись о погребении|запис про поховання"),
    ("marriage", "marriage record|marriage certificate|marriage entry|akt ślubu|akt małżeństwa|assento de casamento|certidão de casamento|registo de casamento|registro de casamento|acta de matrimonio"
     "|partida de matrimonio|acte de mariage|atto di matrimonio|heiratsurkunde|heiratseintrag|trauungseintrag|свидетельство о браке|запись о браке|свідоцтво про шлюб|запис про шлюб")) for word in words.split("|")}
KILLED_WORDS = dict.fromkeys((
    "killed|killed in action|died in action|fell in action|died of wounds|poległ|poległa|zginął|zginęła|rozstrzelany|rozstrzelana|погиб"
    "|погибла|убит|убита|расстрелян|расстреляна|загинув|загинула|вбитий|вбита|розстріляний|розстріляна|gefallen|mort pour la france").split("|"), "death")
EVENT_JOIN_RE = re.compile(r"\s?[/&+]\s?|\s(?:and|i|и|і|та|und|et|y|e)\s")


def joined_events(kind: str) -> list[str]:
    """Return the English types that a value such as "birth/baptism" joins, or an empty list if one part is another word."""
    if len(kind) > 60 or not ("/" in kind or " " in kind or "&" in kind or "+" in kind):
        return []
    parts = EVENT_JOIN_RE.split(kind)
    uses = [part if part in RITES or part in {"birth", "death", "marriage"} else EVENT_TYPE_WORDS.get(part, "") for part in parts]
    return list(dict.fromkeys(uses)) if len(parts) > 1 and all(uses) else []


@lru_cache(maxsize=256)
def event_use(kind: str) -> str:
    """Return the type to write for a word that keeps an event out of the date checks, or an empty text."""
    return EVENT_TYPE_WORDS.get(kind) or RECORD_NAMES.get(kind) or KILLED_WORDS.get(kind) or next(iter(joined_events(kind)), "")


# After these words the date can belong to another act of the sentence.
NEW_CLAUSE_RE = re.compile(r"[,;:.!?()\[\]\d]|\b(?:and|who|which|that|where|when|while|but|then|as|i|oraz|gdy|któr\w{1,3}|и|котор\w{2,3}|когда|і|та|як\w{1,2}|коли|und|als|et|qui|y|que|e|che)\b", re.I)
RECORD_WORD_RE = re.compile(
    r"\b(?:acts?|records?|entry|entries|census|letters?|will|testament\w*|akt\w*|zapis\w*|metry[kc]\w*|spis\w*|testament\w*|запис\w*|метри\w*|перепис\w*|письм\w*|лист\w*"
    r"|eintrag\w*|urkunde\w*|kirchenbuch\w*|brief\w*|visit\w*)\b", re.I)
# Such a sentence can report the date of a namesake, an index or a family tree.
WRONG_DATE_RE = re.compile(
    r"\?|\b(?:wrong\w*|mistak\w*|instead|earlier|previous\w*|former\w*|if|but|although|namesake\w*|trees?|ind(?:ex|ices|exes)|headstone|gravestone|tombstone|according|report(?:s|ed|edly)|alleg\w*"
    r"|suppos\w*|claim(?:s|ed)|says?|said|błędn\w*|jeśli|ale|imienni\w*|drzew\w*|indeks\w*|nagrob\w*|według|podobno|rzekomo|ошибочн\w*|если|но|однофам\w*|т[её]зк\w*|древ\w*|дерев\w*|индекс\w*"
    r"|надгроб\w*|согласно|якобы|помилков\w*|якщо|але|індекс\w*|згідно|нібито|falsch\w*|irrtümlich\w*|wenn|aber|namensvetter\w*|stammb\w*|grabstein\w*|laut|angeblich\w*)\b", re.I)
ABOUT_WORD_RE = re.compile(rf"(?<![^\W\d_]){ABOUT_WORDS}")
CHILD_RE = re.compile(r"\b(?:[Ss]on|[Dd]aughter|[Cc]hild) of\b|\b(?:[Ss]yn|[Cc]órka|[Сс]ын|[Дд]очь|[Сс]ин|[Дд]очка|Sohn|Tochter)\s(?=(?:von\s|der\s|des\s)?[^\W\d_a-zа-яёіїєґ])")
# In "Jan was the son of Piotr, who died" and "son of Piotr (died" the event belongs to the last person.
LAST_PERSON_RE = re.compile(r"\b(?:who|whom|whose|which|któr\w{1,3}|котор\w{2,3}|як(?:ий|а|ого|ої)|qui|que)\b|,\s{0,2}(?:der|die|das|dessen|deren)\b", re.I)
IS_CHILD_RE = re.compile(r"\b(?:is|was|the|a|an|as|jest|był\w{0,2}|jako|был\w?|бу[вл]\w?|ist|war|als|der|die)\s{1,3}$", re.I)
NEW_STYLE_AFTER_RE = re.compile(
    r"\s{0,3}(?:[гrр]\.|года|roku|року)?\s{0,3}[,(\[]?\s{0,3}(?:gregorian|gregoriań|григориан|григоріан|new style|n\.\s?s(?:t)?\.|н\.\s?ст|нов\w{2,3} ст|now\w{2,3} styl|neue\w? stil)", re.I)
# These verbs count only in a sentence.
SENTENCE_VERBS = dict(nasceu="birth", faleceu="death", morreu="death", casou="marriage")
# In these languages "O padrasto de João Vilar faleceu" has the form of any sentence, so the date counts only beside the name of the person.
ROMANCE_VERBS = set(SENTENCE_VERBS) | set("naquit nacque nació mourut morì murió falleció épousa sposò né née nato nata décédé décédée".split())
ROMANCE_NOUNS = set("naissance nascita nacimiento nascimento décès mort morte muerte defunción fallecimiento óbito falecimento mariage matrimonio casamiento casamento boda".split())
NAME_PARTICLES = set("de da do das dos du des del della delle dello dei degli di d e y et la le van von".split())
ROMANCE_HELPERS = set("est è se s si foi fue fu".split())
ROMANCE_ARTICLES = set("o a el la il lo le l".split())
ROMANCE_TITLES = set("d don doña dona dom sr sra señor señora senhor senhora m mr mme mlle monsieur madame mademoiselle sieur sig signor signora signore padre père fray frei fra abbé".split())
ROMANCE_PRONOUNS = set("él el ella il elle egli lui lei".split())
ROMANCE_DOUBT_RE = re.compile(
    r"\b(?:não|nunca|jamais|nem|sem|pas|non|mai|sin|aucun\w*|talvez|tal vez|quizás?|acaso|forse|magari|parece\w*|pare|sembra\w*|semble\w*|consta|(?:prov|prob)\w{0,6}(?:mente|ment)|poss?i\w{0,4}(?:mente|ment)"
    r"|presum\w*|peut-être|sans doute|quando|cuando|quand|lorsque?|que[mn]|quien|chi|teria\w*|ter[áa]|haver?ia\w*|haverá|habr[íi]a\w*|habrá|aura(?:it|ient)?|sera(?:it|ient)?|sar(?:ebbe|ebbero|à)|avr(?:ebbe|ebbero|à)"
    r"|poderia|podría|puede|pode|pourrait|potrebbe|creio|creo|credo|supon\w*|suppos\w*|dúvid\w*|dud\w*|doute\w*|dubbi\w*"
    r"|índices?|indice|diz\w*|dic(?:e|en|ono|esi)|dit|disent|on-dit|segundo|según|secondo|selon|árvore|árbol|albero|arbre|d['’]après|lápid[ae]|tombe|tomba|mas|mais|pero|ma|errad\w*|err[óo]n\w*|engan\w*|equivoc\w*|sbagliat\w*"
    r"|sup[ou]e?st\w*|alegad\w*|hom[óôo]n[iy]m\w*|omonim\w*|assentos?|regist[or]\w*|certidão|actes?|atto|actas?|partidas?|livro|libro|livre|transcri\w*"
    r"|hacia|vers|verso|volta|alrededor|environ|cerca|sobre|entre|antes|depois|después|avant|après|prima|dopo)\b", re.I)
ROMANCE_KIN = (
    r"pais?|mãe|filh[oa]s?|hij[oa]s?|figli[oae]?|fils|fille|irm(?:ão|ãos|ã|ãs)|herman[oa]s?|fratell[oi]|sorell[ae]|marido|mari|marito|mulher|mujer|esposa|esposo|femme|moglie|viúv[oa]|viud[oa]|vedov[oa]|neta|neto|niet[oa]|(?:bis|tris?|tatar)?(?:av[óôo]s?|abuel[oa]s?)|(?:bis)?nonn[oaie]"
    r"|padre|madre|père|mère|afilhad[oa]|ahijad[oa]|filleule?|criad[oa]")
ROMANCE_KIN_RE = re.compile(rf"\b(?:{ROMANCE_KIN})\b", re.I)
# More relatives, with words such as "prima" and "primo" that say something else in a sentence. Each pattern asks for a name near them.
MORE_ROMANCE_KIN = (
    ROMANCE_KIN + r"|mães|netos|netas|bisnet[oa]s?|bisniet[oa]s?|t[ií][oa]s?|zi[oa]|prim[oa]s?|sobrinh[oa]s?|sobrin[oa]s?|nipot[ei]|madrinha|padrinho|madrina|padrino|comadre|compadre|testemunhas?|testimon[ei]|sogr[oa]|suegr[oa]|cunhad[oa]|cuñad[oa]"
    r"|entead[oa]|padrasto|madrasta|tante|oncle|neveu|nièce|veuve|veuf|marraine|parrain")
ROMANCE_KIN_WORD_RE = re.compile(rf"(?!Neto)(?:{MORE_ROMANCE_KIN})", re.I)
# "A tia Helena" and "A filha mais nova, Helena". In "o filho vive em Sofia" the word is a place.
KIN_BEFORE_NAME_RE = re.compile(
    rf"\b(?:{MORE_ROMANCE_KIN})(?:\s(?:d[aeio]s?|del|della))?,?\s(?:(?!(?:em|en|in|a|à|ad|para|por|per|pour|nach|aus)\s)[^\W\d_]{{1,12}},?\s){{0,2}}$", re.I)
# These relatives of a storyteller stand right before the first name.
ELDER_BEFORE_NAME_RE = re.compile(
    r"\b(?:cioci\w{1,3}|ciotk\w{1,3}|wuj\w{0,4}|stryj\w{0,4}|babci\w{1,3}|dziad\w{1,4}|kuzyn\w{0,4}|т[её]т\w{1,4}|тітк\w{1,3}|тітонь\w{1,3}|дяд\w{1,5}|бабушк\w{1,3}|дедушк\w{1,3}|бабус\w{1,3}|дідус\w{1,4}"
    r"|tanten?|onkels?|oma|opa|cousine|kusine|vetter|nichte|neffe)\s$", re.I)
# "Filho de Joaquim", but not the surname Neto da Silva.
ROMANCE_KIN_OF_RE = re.compile(rf"(?:^[\W_]*|(?<![^\W\d_])(?=(?-i:[a-zà-öø-ÿ])))(?:{MORE_ROMANCE_KIN})\s(?:[^\W\d_]{{2,10}}\s){{0,2}}?d(?:[aeiou]s?|el|ella|ello)?(?:\s|['’])", re.I)


def parent_first(cell: str, pid: str) -> bool:
    """Say whether the ID of a cell belongs to the parent or the husband, as in "Filho de Joaquim (P-0001)". In "P-0001, filho de Joaquim" it belongs to the son."""
    return bool((match := ROMANCE_KIN_OF_RE.search(cell)) and match.start() < cell.translate(DASH_FOLD).find(pid))


IF_RE = re.compile(r"\b(?:se|si|s['’]il)\b", re.I)
SECOND_DATE_RE = re.compile(r"\s{0,3}(?:[/\u2013-]|(?:or|lub|albo|или|або|oder|ou)\b)", re.I)


def event_word(word: str) -> str:
    """Return the English type of event that a word names, or an empty text."""
    word = group_key(word)
    return word if word in {"birth", "death", "marriage", "baptism", "burial"} else VITAL_WORDS.get(word) or RITE_WORDS.get(word) or EVENT_VERBS.get(word, "")


def plain_words(text: str) -> list[str]:
    """Return the words of a text without their accents."""
    return re.findall(r"[^\W\d_]+", "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c)))


def is_named(phrase: str, known: set[str]) -> bool:
    """Say whether a phrase is the name of the person: a title, the first name, other capitalized names and the surname. One phrase between commas can follow.

    "O bisavô de João" and "Padrasto de João" name a relative. Without `known` words, any capitalized name counts.
    """
    parts = [part for part in re.split(r"\s*,\s*", phrase.strip(" ,(*_-")) if part]
    if len(parts) > 1 and not known.issuperset(map(str.casefold, plain_words(" ".join(parts)))):
        added = parts.pop()
        words = added.split()
        if len(parts) > 1 or not phrase.rstrip().endswith(",") or len(words) > 5 or words[0].casefold() in ROMANCE_ARTICLES | {"su", "seu", "sua", "son", "sa", "suo", "un", "une", "um", "uma", "una"}:
            return False
    words = plain_words(" ".join(parts)) if len(phrase) < 400 else []
    article = bool(words and words[0].casefold() in ROMANCE_ARTICLES)
    words = words[article:]
    while words and words[0].casefold() in PLAIN_TITLES:
        article, words = False, words[1:]
    if not words or words[0] in NAME_PARTICLES or not words[0][0].isupper():
        return False
    folded = [word.casefold() for word in words]
    if not all(word[0].isupper() or word in NAME_PARTICLES for word in words):
        return False
    if not known:
        return not article and not ROMANCE_KIN_RE.search(phrase) and (len(words) < 2 or words[1] not in NAME_PARTICLES)
    if folded[0] not in known:
        return False
    if all(word in known or words[at] in NAME_PARTICLES for at, word in enumerate(folded)):
        return True
    # "Juan José Pérez" is Juan Pérez. "Juan y Ana Pérez" are two people, and "Juan Gómez" is another one.
    return not {"e", "y", "et"}.intersection(words) and len(known.intersection(folded)) > 1


PLAIN_TITLES = {word.casefold() for title in ROMANCE_TITLES for word in plain_words(title)}
CAPITAL_PHRASE_RE = re.compile(
    rf"\s{{0,3}}(?:(?:{'|'.join(ROMANCE_ARTICLES | {'de', 'du', 'di', 'del', 'do', 'da', 'des'})})\s+|d['’])?(?:(?:{'|'.join(sorted(ROMANCE_TITLES, key=len, reverse=True))})\b\.?\s+)?"
    rf"(?-i:[^\W\d_a-zà-öø-ÿ][\w'’-]*(?:\s+(?:(?:{'|'.join(sorted(NAME_PARTICLES))})\s+){{0,3}}[^\W\d_a-zà-öø-ÿ][\w'’-]*){{0,8}})", re.I)


def romance_subject(text: str, verb: re.Match[str], day: re.Match[str], names: str | None) -> bool:
    """Say whether a Portuguese, Spanish, French or Italian sentence gives the date of the person with these `names`, and nobody else's."""
    known = {word.casefold() for word in plain_words(names or "")} - NAME_PARTICLES
    lead, gap = text[:min(verb.start(), day.start())], text[verb.end():day.start()]
    if "(" in lead:
        lead = re.sub(r"\([^()]*\)", " ", lead)
    word = group_key(verb[0])
    if not known and not event_word(word):
        return False

    def follows(tail: str) -> bool:
        """Say whether the name stands right after the verb or the noun, as in "Nació Juan Pérez"."""
        phrase = CAPITAL_PHRASE_RE.match(tail)
        if not phrase:
            return False
        return is_named(re.sub(r"^\s*(?:(?:de|du|di|del|do|da|des)\s+|d['’])", "", phrase[0]) if word in ROMANCE_NOUNS else phrase[0], known)

    def unnamed(tail: str) -> bool:
        """Say whether no person follows a date, as in "Nació el 4 de junio de 1879 en Sevilla"."""
        return not re.match(r"\s*[^\W\d_]", tail) or bool(re.match(r"\s*(?:en|em|à|in|a|ad|au|aux|dans)\s", tail))

    if verb.start() > day.start():
        found = bool(event_word(word)) and follows(text[verb.end():])
    elif word in {"épousa", "sposò"} and follows(gap):
        found = True
    elif lead.strip(" \t*_-•(\"'«“") and len(lead) < 400:
        shown = re.sub(rf"(?:\s(?:{'|'.join(ROMANCE_HELPERS)})\b['’]?)+\s*$", "", lead)
        words = re.findall(r"[^\W\d_]+", shown)
        found = len(words) == 1 and words[0].casefold() in ROMANCE_PRONOUNS and bool(event_word(word)) or is_named(shown, known)
    elif len(lead) >= 400:
        found = False
    else:
        found = follows(gap) or bool(event_word(word)) and bool(re.fullmatch(r"\W*(?:(?:el|il|le|em|en|a|in|à|l)\b\W*)?(?:(?:en|em|à|in|a)\s[^\W\d_]+\s(?:(?:el|il|le|em)\s)?)?", gap)) and (
            unnamed(text[day.end():]) or follows(text[day.end():]))
    return (found and not (ROMANCE_KIN_RE.search(gap) or KIN_WORD_RE.search(gap)) and not ROMANCE_DOUBT_RE.search(text)
            and not IF_RE.search(text, max(verb.end(), day.end())))


def dated_event(text: str, known: Callable[[list[tuple[int, int, int]], bool], bool] = lambda days, new_style: False,
                names: str | None = None) -> tuple[str, list[tuple[int, int, int]]] | None:
    """Return the event and the date of a text such as "Jan died on 10 June 1912". A second date or event, a doubt or a relative gives None.

    So does a date that is `known`, before the slower checks. The second value for `known` says whether the text names the Gregorian calendar.
    `names` holds the names of the people of the event.
    """
    text = text.replace(" no dia ", " em dia ")  # Portuguese for "on the day". DENIAL_RE reads the English "no".
    dates = [(match, parts) for match in FIND_DATE_RE.finditer(text) if (parts := full_dates(match[0]))]
    if len(dates) != 1 or known(dates[0][1], bool(NEW_STYLE_AFTER_RE.match(text, dates[0][0].end()))) or DENIAL_RE.search(text) or WRONG_DATE_RE.search(text):
        return None
    match, parts = dates[0]
    named = [(word, kind) for word in re.finditer(r"[^\W\d_]+", text) if (kind := event_word(word[0]) or SENTENCE_VERBS.get(word[0].casefold(), "")
             or ("death" if group_key(word[0]) in {"décédé", "décédée"} and text[:word.start()].endswith("est ") else ""))]
    if len({kind for _, kind in named}) != 1:
        return None

    def open_words(near: str) -> bool:
        return bool(is_loose(near) or ABOUT_WORD_RE.search(near.casefold()) or RECORD_WORD_RE.search(near) or OTHER_ACT_RE.search(near))

    kind = named[0][1]
    before = next((word for word, _ in reversed(named) if word.end() <= match.start()), None)
    after = next((word for word, _ in named if word.start() >= match.end()), None)
    if before and match.start() - before.end() <= 40 and not NEW_CLAUSE_RE.search(gap := text[before.end():match.start()]) and not open_words(gap):
        word = before
    elif (after and after.start() - match.end() <= 40 and not NEW_CLAUSE_RE.search(text[match.end():after.start()])
          and not RECORD_WORD_RE.search(text[:match.start()]) and not open_words(text[max(0, match.start() - 20):match.start()])):
        word = after
    else:
        return None
    if SECOND_DATE_RE.match(text, match.end()):
        return None
    if group_key(word[0]) in ROMANCE_VERBS | ROMANCE_NOUNS and not romance_subject(text, word, match, names):
        return None
    # "Jan, son of Piotr, died" is about Jan. "The son died" is about a relative.
    return None if names_relative(text[:word.start()]) else (kind, parts)


ENGLISH_MONTHS = "January February March April May June July August September October November December".split()


def same_day(found: Iterable[tuple[int, int, int]], there: str) -> bool:
    """Say whether date_sorted holds one of these days, as written or converted from one calendar to the other."""
    for year, month, day in found:
        if f"{year:04d}-{month:02d}-{day:02d}".startswith(there):
            return True
        # Before 1752 an English year began in March.
        for start in (year, year + 1) if month <= 3 and year <= 1752 else (year,):
            century = (start - (month <= 2)) // 100
            shift = century - century // 4 - 2
            try:
                if any((datetime(start, month, day) + timedelta(days=days)).isoformat()[:len(there)] == there for days in (0, shift, -shift)):
                    return True
            except (ValueError, OverflowError):
                return True  # Such as 29 February 1900, which only the Julian calendar has.
    return False


def repeats_day(text: str, there: str) -> bool:
    """Say whether a text gives the sorted date of an event in English and no other year. This is the cheap way to see it."""
    year, month, day = (there + "-00-00")[:10].split("-")
    return (int(day) and 0 < int(month) < 13 and (at := text.find(f"{int(day)} {ENGLISH_MONTHS[int(month) - 1]} {year}")) >= 0 and (not at or text[at - 1] in " (")
            and len(FOUR_DIGITS_RE.findall(text)) == 1)


def day_beside_event(text: str, event: dict[str, str], labels: dict[str, str], subjects: Iterable[str] = ()) -> str:
    """Return the day that a sentence gives for an event of this type, if the event has another one. `labels` gives the name of each person, and `subjects` the people of the claim."""
    there, written = event.get("date_sorted", ""), event.get("date_as_written", "")
    if not text or not FOUR_DIGITS_RE.search(text) or not SORTED_DATE_RE.fullmatch(there):
        return ""
    # Most sentences repeat the date of the event.
    if repeats_day(text, there):
        return ""
    year = there[:4]
    if text.rstrip().endswith(f" in {year}") and len(FOUR_DIGITS_RE.findall(text)) == 1:
        return ""
    label = LABEL_RE.match(text) if ":" in text[:40] else None
    if label and event_word(label[1]) not in {"birth", "death", "marriage"}:
        label = None

    def known(days: list[tuple[int, int, int]], new_style: bool) -> bool:
        if any("{:04d}-{:02d}-{:02d}".format(*day).startswith(there) for day in days):
            return True
        # The written date of a Julian event is no Gregorian date.
        if new_style and JULIAN_RE.match(group_key(event.get("calendar", ""))):
            return False
        return bool(set(days) & set(full_dates(written))) or not new_style and same_day(days, there)

    short = None
    names = " ".join(labels.get(pid) or "" for pid in split_ids(event.get("person_ids", "")))
    if not (said := dated_event(f"{label[1]} {text[label.end():]}" if label else text, known, names)):
        if not (short := short_event(text, label, names, len(own := set(split_ids(event.get("person_ids", "")))) == 1 and own == set(subjects))):
            return ""
    lead = text[:FOUR_DIGITS_RE.search(text).start()]
    if reported_or_namesake(text, lead, names) if short or label else any(_fold(match[2]) in _name_words(names) and _fold(match[1]) not in _name_words(names) for match in ANOTHER_RE.finditer(lead)):
        return ""
    kind = event_kind(event.get("event_type", ""))[0]
    if (short or label) and kind in {"marriage", "wedding"} and (names_other_spouse(text[label.end():] if label else re.split("married|casou|épousa|sposò", text, maxsplit=1)[-1], names) or re.search(
            r"\b(?:again|second|third|segund[ao]s?|terceir[ao]s?|outra vez|de novo|novamente|second[ae]s?|di nuovo)\b", text)):
        return ""
    if (said or short)[0] != ("marriage" if kind == "wedding" else event_word(kind)) or is_loose(written) or ABOUT_RE.match(group_key(written)):
        return ""
    if short:
        # Old and new years, and an age in a record, can move the year by one. An event with two years is open.
        if not label and not short[1][0][1] and (abs(short[1][0][0] - int(year)) < 2 or len(FOUR_DIGITS_RE.findall(written)) > 1):
            return ""
        return other_day(short[1], event)
    return "{:04d}-{:02d}-{:02d}".format(*said[1][0])


YEAR_ALONE_RE = re.compile(r"(?:(?:in|im|w|we|в|у|en)\s)?([0-9]{4})\s?(?:[гrр]\.?|рок[уи]|року|года|году|roku)?")
# A place after the date: "1851, Millbrook" and "18 March 1851 in Millbrook".
THEN_PLACE_RE = re.compile(r"(.{3,40}?[0-9])(?:,|\s(?:in|at|near|w|we|в|у))\s([^\d()\[\]?]{2,60})")
# "Born: 18 March 1851" at the start of a line.
LABEL_RE = re.compile(r"(?:[-*+]\s{1,3})?[*_]{0,3}(?:(?:Date of|Data|Дата)\s)?([^\W\d_]{3,12})[*_]{0,3}:[*_]{0,3}\s{1,3}")
CAPITAL_WORD = r"[A-ZÀ-ÖØ-ÞĄĆĘŁŃŚŹŻА-ЯЁІЇЄҐ][\w'’]{1,20}"
# A month and a year right after the verb, or after the verb and a place.
EVENT_THEN = (
    rf"(?<!\w)(born|died|married|urodziła?\ssię|urodzon[ya]|zmarła?|родил(?:ся|ась)|умер(?:ла)?|народи(?:вся|лася)|помер(?:ла)?|geboren|gestorben|starb|verstarb)"
    rf"(?:\s(?:(?:in|at|near|we?|в|у)\s)?{CAPITAL_WORD}(?:[ -]{CAPITAL_WORD}){{0,3}},?)?\s")
MONTH_EVENT_RE = re.compile(EVENT_THEN + r"((?:in|im|we?|в|у)\s[^\W\d_]{3,12}\s[0-9]{4})(?![\w/–-])")
YEAR_EVENT_RE = re.compile(EVENT_THEN + r"(?:in|im(?:\sJahre?)?|we?(?:\sroku)?|в|у)\s([0-9]{4})(?![\w/–-])(?!\sat\sthe)")
# The same in Portuguese, Spanish, French and Italian, also after "com Ana Moreira" and a place.
ROMANCE_THEN_RE = re.compile(
    rf"(?<!\w)([Nn](?:asceu|ació|ée?|acque|at[oa]|aquit)|[Ff](?:aleceu|alleció)|[Mm](?:orreu|urió|ourut|orì)|[Dd]écédée?|[Cc]asou|épousa|sposò)"
    rf"((?:-se)?(?:\s(?:(?:com|con|avec)\s)?{CAPITAL_WORD}(?:[ -](?:d[aeio]s?\s|del\s)?{CAPITAL_WORD}){{0,5}})?(?:\s(?:em|en|à|a|ad|in)\s{CAPITAL_WORD}(?:[ -](?:d[aeio]s?\s|del\s)?{CAPITAL_WORD}){{0,3}})?,?)"
    r"\s(?:(?:em|en|nel)(?:\s(?:el\s|l['’])?(?:ano|año|année|anno)(?:\s(?:de|del|di))?)?|nell['’]anno|en\sl['’]an(?:née)?)\s((?:[^\W\d_]{3,12}\s(?:d(?:e|i|el|o)\s)?)?[0-9]{4})(?![\w/–-])")
PRONOUNS = set("he she on ona он она він вона er sie".split())
PLAIN_YEAR_RE = re.compile(r"(?<![\w-])[0-9]{4}(?![0-9])")
STORY_RE = re.compile(r"\b(?:possibly|perhaps|maybe|may|might|could|would|already|believed|thought|told|probably|likely|recall\w*|remember\w*|tradition\w*|stor(?:y|ies)|legend\w*|memor\w+|może|być może|prawdopodobnie|возможно|вероятно|можливо|ймовірно|vielleicht|wahrscheinlich)\b")


def plain_days(text: str) -> list[tuple[int, int, int]]:
    """Return the year, month and day of a text that holds only a date and perhaps a place, with 0 for a missing part. A doubt or another word gives none."""
    text = text.strip(" *_`.;")
    if len(text) == 4 and text.isdecimal():
        return [(int(text), 0, 0)]
    if (match := THEN_PLACE_RE.fullmatch(text)) and all(word[0].isupper() or word in NAME_PARTICLES for word in re.findall(r"[^\W\d_]+", match[2])) and not (
            RECORD_WORD_RE.search(match[2]) or WRONG_DATE_RE.search(match[2]) or OTHER_ACT_RE.search(match[2])):
        text = match[1]
    if days := full_dates(text):
        return days
    # "1850-10" can be a month or a range.
    if (alone := month_only(text)) and not re.fullmatch(rf"[0-9]{{4}}[{DASHES}-][0-9]{{2}}", text):
        return [(*alone, 0)]
    match = YEAR_ALONE_RE.fullmatch(group_key(text)) if len(text) < 20 else None
    return [(int(match[1]), 0, 0)] if match else []


def shown_day(parts: tuple[int, int, int]) -> str:
    return "-".join(f"{part:0{size}d}" for part, size in zip(parts, (4, 2, 2)) if part)


def other_day(days: list[tuple[int, int, int]], event: dict[str, str]) -> str:
    """Return the first of these days if none fits the event, at the shorter precision, or an empty text.

    An open date of the event passes, and so does a day that only another calendar moves into the next month or year.
    """
    there, written = event.get("date_sorted", ""), event.get("date_as_written", "")
    if any(there.startswith(shown_day(day)) for day in days) or not days or not SORTED_DATE_RE.fullmatch(there) or is_loose(written) or about_years(written) or YEAR_SPAN_RE.search(written):
        return ""
    here = full_dates(written) or [(*alone, 0) for alone in [month_only(written)] if alone] or [(int(year), 0, 0) for year in FOUR_DIGITS_RE.findall(written)]
    for year, month, day in days:
        if any(all(a == b or not a or not b for a, b in zip((year, month, day), other)) for other in here):
            return ""
        if day:
            if same_day([(year, month, day)], there):
                return ""
            continue
        shown = shown_day((year, month, 0))
        shared = min(len(shown), len(there))
        if shown[:shared] == there[:shared]:
            return ""
        if shared == len(there) == 4 and not month:
            continue
        try:
            (first, last), (start, end) = (
                (date(y, m or 1, d or 1), date(y, m or 12, d) if d else date(y + (m or 12) // 12, (m or 12) % 12 + 1, 1) - timedelta(days=1))
                for y, m, d in ((year, month, 0), tuple(map(int, (there + "-00-00")[:10].split("-")))))
            # Before 1752 an English year began in March.
            moves = (0, 365) if start.year <= 1752 and start.month <= 3 else (0,)
            if any(first + timedelta(days=days) <= end + timedelta(days=13) and last + timedelta(days=days) >= start - timedelta(days=13) for days in moves):
                return ""
        except (ValueError, OverflowError):
            return ""
    return shown_day(days[0])


def names_relative(lead: str) -> bool:
    """Say whether the words before the verb make a relative the subject of the sentence."""
    if LAST_PERSON_RE.search(lead):
        return True
    if child := CHILD_RE.search(lead):
        rest = lead[child.end():]
        if IS_CHILD_RE.search(lead[:child.start()]) or rest.count("(") > rest.count(")"):
            return True
    return bool(KIN_WORD_RE.search(CHILD_RE.sub(" ", lead)))


# "Another Jan Mill" and "Jan Mill the younger" name a person of the same name.
NAMESAKE_WORD_RE = re.compile(
    rf"(?<!\w)(?P<before>(?i:another|other|second|younger|elder|older|first|inn[yaei]|inneg\w|drug[iae]|młodsz\w+|starsz\w+|pierwsz\w+|anderer|andere|anderen|jünger\w*|älter\w*|zweit\w*|erste[rsn]?|друг\w+|младш\w+|старш\w+|втор\w+"
    rf"|перв\w+|інш\w+|молодш\w+|перш\w+|outr[oa]|otr[oa]|segund[oa]))\s{CAPITAL_WORD}|{CAPITAL_WORD}\s(?:the\s|der\s|die\s)?(?P<after>younger|elder|junior|senior|młodsz[ya]|starsz[ya]|младш\w+|старш\w+|молодш\w+|[Jj]üngere|[Ää]ltere)(?!\w)")
# The date of such a sentence is the one that a paper or the person gives.
SAID_BY_RE = re.compile(
    r"\b(?:passports?|books?|bible|certificates?|naturali[sz]ation|applications?|manifest|obituary|newspapers?|diary|cards?|declar\w+|stat(?:es|ed)|wrote|writes|g[ai]ves?|own count|paszpor\w*|księ(?:ga|gi|dze|gach)|książ(?:ka|ce|eczka|eczce)|świadectw\w*"
    r"|gazet\w*|twierdzi\w*|poda(?:ł\w*|je)|pisał\w*|mówi\w*|паспорт\w*|книг\w*|свидетельств\w*|газет\w*|утвержда\w*|писал\w*|говори\w*|сказа\w*|стверджу\w*|писав|каза[вл]\w*|(?:reise)?pass|buch(?:e|es)?|zeitung(?:en)?|schrieb|sagte|behaupt\w*"
    r"|passaporte|pasaporte|livros?|libros?)\b", re.I)


# In an older check of full dates, only such a sentence passes.
ANOTHER_RE = re.compile(rf"(?<!\w)((?i:another|inn[ya]|anderer|andere|друг(?:ой|ая)|інш(?:ий|а)|outr[oa]|otr[oa]))\s({CAPITAL_WORD})")


def reported_or_namesake(text: str, lead: str, names: str) -> bool:
    """Say whether a text gives the date of a paper or of the person, or its `lead` names a namesake. A word of these `names`, such as Buch or Segundo, says neither."""
    own = set(_name_words(names))
    return any(_fold(match[0]) not in own for match in SAID_BY_RE.finditer(text)) or any(
        _fold(match["before"] or match["after"]) not in own for match in NAMESAKE_WORD_RE.finditer(lead))


def names_other_spouse(text: str, names: str) -> bool:
    """Say whether a text such as "1899, Anna Reed" names a person without a word of these `names`. A name after "in" is a place."""
    own = set(_name_form(_name_words(names))[0])
    return any(own.isdisjoint(_name_form(words := _name_words(run))[0]) and (len(words) > 1 or words[0] in GIVEN_NAMES) for lead, run in re.findall(
        rf"(?:(?<!\w)(?!{CAPITAL_WORD})([^\W\d_]+)\s)?({CAPITAL_WORD}(?:[ -]{CAPITAL_WORD}){{0,3}})", text) if lead not in BEFORE_PLACES | {"the"} and not month_number(run))


def about_person(lead: str, names: str) -> bool:
    """Say whether the words before the verb name nobody, or end with a pronoun or a person of the event."""
    runs = re.findall(rf"(?:(?<!\w)([^\W\d_]+)\s)?({CAPITAL_WORD}(?:[ -]{CAPITAL_WORD}){{0,4}})", lead)
    own = set(_name_form(_name_words(names))[0])
    fits = [not own.isdisjoint(_name_form(_name_words(run))[0]) for _, run in runs]
    if re.search(r"['’]s\b|\b(?:and|i|и|і|та|und)\s", lead):
        return False
    return not runs or runs[-1][1].casefold() in PRONOUNS | {"they"} or fits[-1] or any(fits) and runs[-1][0] in {"in", "of", "from", "at", "near", "z", "w", "из", "в", "з", "aus", "von"}


WORD_RE = re.compile(r"[^\W\d_]+")
DAY_TEXT_RE = re.compile(r"(?:[^\W\d_]+\s){0,2}[0-9]{4}")


def short_event(text: str, label: re.Match[str] | None, names: str, sole: bool = False) -> tuple[str, list[tuple[int, int, int]]] | None:
    """Return the event and the date of "Jan was born in March 1851" or "in 1851", or of a label with a month or a year. `names` holds the names of the people of the event.

    With `sole`, the text is about one person, whom it does not have to name.
    """
    if label:
        days = plain_days(text[label.end():])
        return (event_word(label[1]), days) if days else None
    alone = month_only(match[2]) if (match := MONTH_EVENT_RE.search(text)) else None
    if not alone and (match := YEAR_EVENT_RE.search(text)):
        alone = (int(match[2]), 0) if about_person(text[:match.start()], names) else None
    if not match and (romance := ROMANCE_THEN_RE.search(text := text.replace(" no ano ", " em ano "))):
        verb, day = WORD_RE.match(text, romance.start(1)), DAY_TEXT_RE.match(text, romance.start(3))
        alone = month_only(romance[3]) if len(romance[3]) > 4 else (int(romance[3]), 0)
        # "Nasceu em 1892" has no subject, so the claim must name one person only.
        bare = sole and not re.search(r"[^\W\d_]", text[:verb.start()]) and not CAPITAL_PHRASE_RE.search(re.sub(r"\s(?:em|en|à|a|ad|in)\s[^\W\d_]+", " ", text[verb.end():day.start()])) and not (
            ROMANCE_DOUBT_RE.search(text) or IF_RE.search(text) or ROMANCE_KIN_RE.search(text) or re.match(r"\s*[^\W\d_]", text[day.end():]))
        if not alone or not bare and not romance_subject(text, verb, day, names):
            return None
        match = romance
    # A register in Latin letters can hold the name that a Russian sentence gives in Cyrillic.
    if not match or not alone or match.re is not ROMANCE_THEN_RE and re.search("[A-Za-z]", lead := text[:match.start()]) and not about_person(lead, names):
        return None
    if (len(PLAIN_YEAR_RE.findall(text)) != 1 or DENIAL_RE.search(text) or WRONG_DATE_RE.search(text) or STORY_RE.search(text) or SECOND_DATE_RE.match(text, match.end())
            or len({kind for word in re.findall(r"[^\W\d_]+", text) if (kind := event_word(word))} - {""}) > 1 or names_relative(text[:match.start()])):
        return None
    rest = text[match.end():match.end() + 40]
    if RECORD_WORD_RE.search(rest) or is_loose(rest) or match[1] != "married" and re.search(r"\bthey\b", text[:match.start()], re.I):
        return None
    return {"married": "marriage"}.get(match[1]) or SENTENCE_VERBS.get(match[1].casefold()) or event_word(match[1].split()[0]), [(*alone, 0)]


@lru_cache(maxsize=4096)
def report_date_fault(written: str, day: str) -> str:
    """Say how the normalized date of a report row differs from the written one, such as "28 May 1911 (Julian)"."""
    if not is_real_day(tuple(map(int, (day + "-01-01")[:10].split("-")))) or is_loose(written) or ABOUT_RE.match(group_key(written)):
        return ""
    # Other words in the brackets take the place of the calendar, and the comparisons skip the row.
    match = re.fullmatch(r"([^()\[\],]{1,60}?)\s{0,3}[,(\[]\s{0,3}([^\W\d_][^()\[\]0-9]{1,60})[)\]]?\W{0,3}", written)
    text, calendar = match.groups() if match else (written, "")
    if fault := julian_date_fault(calendar, text, day):
        return fault.replace("date_sorted", "the normalized date").replace("date_as_written", "the written date")
    part = "year" if written_year_differs(calendar, text, day) else written_day_differs(calendar, text, day)
    return f"the normalized date {day} has another {part} than the written date in this row. Review both, or name the calendar beside the written date." if part else ""


def estimate_event_warnings(persons: Iterable[dict[str, str]], events: Iterable[dict[str, str]], notes: list[str]) -> list[str]:
    """Question a birth_estimate more than five years from each established birth event. Append to `notes` a death_estimate more than two years from each death event."""
    known: dict[tuple[str, str], list[dict[str, str]]] = {}
    today = datetime.now().strftime("%Y-%m-%d")
    for row in events:
        if ((kind := event_kind(row.get("event_type", ""))[0]) in {"birth", "death"} and row.get("status", "").casefold() in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES
                and len(people := set(split_ids(row.get("person_ids", "")))) == 1):
            known.setdefault((people.pop(), kind), []).append(row)
    warnings = []
    for person, kind, margin in ((person, *part) for person in persons for part in (("birth", 5), ("death", 2)) if person.get(f"{part[0]}_estimate")):
        text, rows = person[f"{kind}_estimate"], known.get((person.get("person_id", ""), kind), [])
        if not rows or len(rows) == 1 and rows[0].get("date_sorted", "")[:4] == text[:4]:
            continue
        found = [(row, about_years(row.get("date_as_written", ""))) for row in rows
                 if SORTED_DATE_RE.fullmatch(day := row.get("date_sorted", "")) and day <= today and not is_loose(row.get("date_as_written", ""))]
        if not found:
            continue
        years = FOUR_DIGITS_RE.findall(text)
        if len(years) != 1 or not 1000 <= int(years[0]) <= 2100 or YEAR_SPAN_RE.search(text) or is_loose(text):
            continue
        if all(abs(int(row["date_sorted"][:4]) - int(years[0])) > margin + about_years(text) + slack for row, slack in found):
            row = found[0][0]
            eid = row.get("event_id") or "<no ID>"
            said = (f"{kind}_estimate gives another year than {eid}, an established {kind} event" if keeps_private([possibly_living(person)], years[0], row["date_sorted"]) else
                    f"{kind}_estimate gives {years[0]}, but {eid} is an established {kind} event of {row['date_sorted']}")
            (warnings if kind == "birth" else notes).append(f"{person['person_id']}: {said}. "
                            f"Correct the estimate{', which the privacy checks read,' if kind == 'birth' else ''} or review whether the event describes a namesake.")
    return warnings


FULL_NAME = rf"{CAPITAL_WORD}(?:[ -](?:(?:de|da|do|das|dos|di|del|della|du|von|van|y|e la|la)\s){{0,2}}{CAPITAL_WORD}){{0,6}}"
# "António Ferreira was the father of Joaquim" and "Joaquim, filho de António".
PARENT_SAID_RE = re.compile(
    rf"(?<![\w'’-])({FULL_NAME})(?:\s?\(([\w-]{{2,30}})\))?(?:,|,?\s(?:was|is|era|é|foi|es|fue|est|était|fut|è|fu))\s(?:(?:the|an?|o|el|la|le|il)\s)?(?:(?:legitimate|natural|biological|(?:first|second|eldest|oldest|youngest|only))\s)?"
    rf"(father|mother|son|daughter|pai|mãe|filh[oa]|padre|madre|hij[oa]|père|mère|fils|fille|figli[oa])(?:\s(?:leg[ií]tim[oa]|natural|légitime|legittim[oa]))?\s(?:of|d[aeiou]|del)\s({FULL_NAME})(?![\w'’-])(?:\s?\(([\w-]{{2,30}})\))?")


def turned_parent(row: dict[str, str], claim_by_id: dict[str, dict[str, str]], person_by_id: dict[str, dict[str, str]]) -> str:
    """Return the claim of a parent-of row whose text makes the child the parent, or an empty text. An ID beside a name decides. A name that fits two people of the claim says nothing."""
    parent, child = row.get("person_a_id", ""), row.get("person_b_id", "")
    if label_key(row.get("relationship_type", "")) != "parent-of" or parent == child or row.get("status", "").casefold() in {"disproven", "contradicted"}:
        return ""
    for cid in split_ids(row.get("claim_ids", "")):
        claim = claim_by_id.get(cid, {})
        people = list(dict.fromkeys(split_ids(claim.get("subject_person_ids", ""))))
        if claim.get("status", "").casefold() in {"disproven", "contradicted"} or not {parent, child} <= set(people):
            continue
        said: set[str] = set()
        words: dict[str, set[str]] = {}
        for part in re.split(r"(?<=[^\W\d_]{3})[.;!]\s", claim.get("claim_text", "")[:5000]):
            for match in PARENT_SAID_RE.finditer(part):
                if "?" in part or DENIAL_RE.search(part) or WRONG_DATE_RE.search(part) or STORY_RE.search(part) or ROMANCE_DOUBT_RE.search(part):
                    break
                words = words or {pid: {_fold(word) for name in written_names(person_by_id.get(pid, {})) for word in re.findall(r"[^\W\d_]+", name)} for pid in people}
                sides = [[pid] if pid in person_by_id else [other for other in people if {_fold(word) for word in re.findall(r"[^\W\d_]+", name) if word not in NAME_PARTICLES and _fold(word) not in TITLE_WORDS} <= words[other]]
                         for name, pid in ((match[1], match[2]), (match[4], match[5]))]
                if all(len(side) == 1 for side in sides) and {*sides[0], *sides[1]} == {parent, child}:
                    said.add(sides[0 if re.match("father|mother|pai|mãe|padre|madre|père|mère", match[3]) else 1][0])
        if said == {child}:
            return cid
    return ""


def long_dead(people: Iterable[dict[str, str]], events: Iterable[dict[str, str]], claims: Iterable[dict[str, str]]) -> set[str]:
    """Return the people without the status living whose established death, burial or marriage lies over 110 years back. A later date in one of their rows or claims keeps them out.

    A death_estimate alone is a guess, so it needs 150 years.
    """
    limit = datetime.now(timezone.utc).year - 110
    asked = {row["person_id"]: row for row in people if possibly_living(row) != "living"}
    old = {pid for pid, row in asked.items() if 0 < latest_birth_year(row.get("death_estimate", "")) < limit - 40}
    late = {pid for pid, row in asked.items() if any(int(year) >= limit for field in ("birth_estimate", "death_estimate") for year in FOUR_DIGITS_RE.findall(row.get(field, "")))}
    for row in events if asked else ():
        named = [pid for pid in split_ids(row.get("person_ids", "")) if pid in asked]
        if not named or row.get("status", "").casefold() in {"disproven", "contradicted"}:
            continue
        day, written = row.get("date_sorted", ""), row.get("date_as_written", "")
        years = [int(year) for year in FOUR_DIGITS_RE.findall(f"{day} {written}")]
        kind = event_kind(row.get("event_type", ""))[0]
        if years and max(years) >= limit:
            late.update(named)
        elif (row.get("status", "").casefold() in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES and SORTED_DATE_RE.fullmatch(day) and not is_loose(written) and int(day[:4]) + about_years(written) < limit
              and (kind in {"marriage", "wedding"} or kind in {"death", "burial", "cremation"} and len(set(split_ids(row["person_ids"]))) == 1)):
            old.update(named)
    old -= late
    for row in claims if old else ():
        text = f"{row.get('claim_text', '')} {row.get('rationale', '')}"
        if any(int(year) >= limit for year in FOUR_DIGITS_RE.findall(text)):
            old.difference_update(split_ids(row.get("subject_person_ids", "")), re.findall(r"[\w-]+", text.translate(DASH_FOLD)))
    return old


def long_born(
    persons: Iterable[dict[str, str]], events: Iterable[dict[str, str]], relationships: Iterable[dict[str, str]], claims: dict[str, dict[str, str]], stays: Callable[[str], str],
) -> set[str]:
    """Return the people with a blank status and nothing but an established birth over 110 years ago. A missed living person costs more than a name too many.

    A note, an estimate, a weak claim, a merged row, a later event and a tie to a person who can be living or was born later keep a person out of this set.
    """
    limit = datetime.now(timezone.utc).year - 110
    grades = CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES
    rows = {row["person_id"].translate(DASH_FOLD).upper(): row for row in persons if row.get("person_id")}
    merged = {stays(row["person_id"]) for row in rows.values() if stays(row["person_id"]) != row["person_id"]}

    def late(*texts: str) -> bool:
        return any(int(year) >= limit for text in texts for year in FOUR_DIGITS_RE.findall(text))

    open_rows = {
        key for key, row in rows.items() if row["person_id"] not in merged and not row.get("notes", "").strip()
        and {group_key(row.get(field, "")) for field in ("living_status", "birth_estimate", "death_estimate", "candidate_status")} <= PLACEHOLDERS
        and not late(*(row.get(field, "") for field in ("relatives_as_reported", "occupation_or_status", "places", "merge_or_split_rationale")))}
    if not open_rows:
        return set()

    def people(text: str) -> set[str]:
        return {stays(pid).translate(DASH_FOLD).upper() for pid in split_ids(text)}

    old: dict[str, bool] = {}
    young: set[str] = set()
    for row in events:
        named = people(row.get("person_ids", ""))
        day, written = row.get("date_sorted", ""), row.get("date_as_written", "")
        kind = event_kind(row.get("event_type", ""))[0]
        if RITES.get(kind, kind) == "birth" and late(day, written):
            young |= named
        if named.isdisjoint(open_rows):
            continue
        years = [int(year) for year in FOUR_DIGITS_RE.findall(f"{day} {written}")]
        birth = kind == "birth"
        cited = [claims.get(cid, {}).get("status", "").casefold() in grades for cid in split_ids(row.get("claim_ids", ""))] if birth else []
        plain = not birth or bool(
            len(split_ids(row["person_ids"])) == 1 and row.get("status", "").casefold() in grades and all(cited) and SORTED_DATE_RE.fullmatch(day) and len(years) == 2
            and (YEAR_ALONE_RE.fullmatch(written) or FIND_DATE_RE.fullmatch(written)) and not written_year_differs(row.get("calendar", ""), written, day))
        fits = plain and (max(years) < limit if years else not (day or written))
        for key in named & open_rows:
            if not fits or birth:
                old[key] = fits and old.get(key, True)
    sure = {key for key, fits in old.items() if fits}
    doubtful: set[str] = set()
    for row in claims.values() if sure else ():
        if row.get("status", "").casefold() not in grades or late(row.get("claim_text", ""), row.get("rationale", "")):
            doubtful |= people(";".join(re.findall(r"[\w-]+", f"{row.get('subject_person_ids', '')} {row.get('claim_text', '')}".translate(DASH_FOLD))))
    for row in relationships if sure else ():
        pair = [people(row.get(field, "")) for field in ("person_a_id", "person_b_id")]
        for named, others in (pair, pair[::-1]):
            if any(key not in rows or key in young or late(rows[key].get("birth_estimate", "")) or possibly_living(rows[key]) and key not in sure for key in others):
                doubtful |= named
    return {rows[key]["person_id"] for key in sure - doubtful}


def plain_year(text: str) -> int:
    """Return the year of an estimate that is a plain year or a full date, or 0."""
    return int(text[:4]) if SORTED_DATE_RE.fullmatch(text := text.strip()) and 1000 <= int(text[:4]) <= 2100 else 0


def estimate_year_warnings(
    persons: Iterable[dict[str, str]], events: Iterable[dict[str, str]], relationships: Iterable[dict[str, str]],
) -> list[str]:
    """Compare birth_estimate and death_estimate with the events, for people without a dated birth or death event. An estimate gets two years of margin."""
    persons = list(persons)
    guesses = {row["person_id"]: found for row in persons if row.get("person_id") and any(
        found := (plain_year(row.get("birth_estimate", "")), plain_year(row.get("death_estimate", ""))))}
    if not guesses:
        return []
    today = datetime.now().strftime("%Y-%m-%d")
    births: dict[str, list[tuple[int, int, str]]] = {}  # Year, margin and the place of the year.
    deaths: dict[str, list[tuple[int, int, str]]] = {}
    lives: dict[str, list[tuple[int, int, str, str]]] = {}
    people_of: dict[str, set[str]] = {}  # The event as a message names it, and its people.

    @lru_cache(maxsize=None)
    def status_of() -> dict[str, str]:
        return {row["person_id"]: possibly_living(row) for row in persons if row.get("person_id")}

    def secret(pid: str, *years: int) -> bool:
        return keeps_private([status_of().get(pid, "")], *(f"{year:04d}" for year in years))

    for row in events:
        day, written = row.get("date_sorted", ""), row.get("date_as_written", "")
        if not SORTED_DATE_RE.fullmatch(day) or day > today or row.get("status", "").casefold() in {"disproven", "contradicted"}:
            continue
        people, kind = set(split_ids(row.get("person_ids", ""))), event_kind(row.get("event_type", ""))[0]
        eid, year, slack = row.get("event_id") or "<no ID>", int(day[:4]), about_years(written)
        if len(people) == 1 and (kind == "birth" or kind == "death" or RITES.get(kind) == "death"):
            (births if kind == "birth" else deaths).setdefault(*people, []).append((year, slack, eid))
        elif kind not in LIFE_EVENTS and not (RITES.get(kind) == "birth" and len(people) == 1):
            continue
        if not is_loose(written):
            for pid in people & guesses.keys():
                name = f"{eid} ({kind}, {day})"
                people_of[name] = people
                lives.setdefault(pid, []).append((year, slack, kind, name))
    warnings = []
    for pid, found in lives.items():
        born, died = guesses[pid]
        early = [name for year, slack, _, name in found if year + slack + 2 < born] if pid not in births else []
        young = [name for year, slack, kind, name in found if kind in {"marriage", "wedding"} and year + slack + 2 < born + MIN_MARRIAGE_AGE] if pid not in births and not early else []
        late = [name for year, slack, kind, name in found if died and RITES.get(kind) != "death" and year - slack - 2 > died] if pid not in deaths else []
        for field, year, names, fault in (("birth_estimate", born, early, "come{} earlier"), ("birth_estimate", born, young, f"give{{}} an age under {MIN_MARRIAGE_AGE}"), ("death_estimate", died, late, "come{} later")):
            if names:
                dated = {text: int(re.search(r"([0-9]{4})[0-9-]*\)$", text)[1]) for text in names}
                private = secret(pid, year, *dated.values())
                names = [re.sub(r", [0-9-]+\)$", ")", text) if private or any(secret(other, dated[text]) for other in people_of[text]) else text for text in names]
                warnings.append(f"{pid}: {field} gives {'a year' if private else year}, but {first_five(names)} {fault.format('s' if len(names) == 1 else '')}. "
                                "Correct the estimate in person-register.csv, or review whether the event describes a namesake.")

    def known(pid: str, dated: dict[str, list[tuple[int, int, str]]], side: int) -> list[tuple[int, int, str]]:
        guess = guesses.get(pid, (0, 0))[side]
        return dated.get(pid) or ([(guess, 2, ("birth_estimate", "death_estimate")[side])] if guess else [])

    compared: set[tuple[str, str]] = set()
    same: dict[tuple[str, int], tuple[int, list[str]]] = {}  # One wrong year of a parent gives one message.
    for row in relationships:
        parent, child = row.get("person_a_id", ""), row.get("person_b_id", "")
        if (parent not in guesses and child not in guesses or parent == child or (parent, child) in compared or label_key(row.get("relationship_type", "")) != "parent-of"
                or group_key(row.get("biological_legal_household", "")) != "biological" or row.get("status", "").casefold() not in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES):
            continue
        compared.add((parent, child))
        for side, dated in enumerate((births, deaths)):
            ours, theirs = known(parent, dated, side), known(child, births, 0)
            if not ours or not theirs or parent in dated and child in births:  # The event checks compare two events.
                continue
            gaps = [(later - more - year - slack, later + more - year + slack) for year, slack, _ in ours for later, more, _ in theirs]
            year, _, place = ours[0]
            when = f"(see {place})" if secret(parent, year) else f"in {year} ({place})"
            words = f"(see {theirs[0][2]})" if secret(child, theirs[0][0]) else f"in {theirs[0][0]} ({theirs[0][2]})"
            if side:
                fault = f"{parent} died {when}, more than one year before the birth of {child} {words}" if min(low for low, _ in gaps) > 1 else ""
            else:
                old = next((text for text, fits in (
                    ("was born after the child", all(high < 0 for _, high in gaps)), (f"was under {MIN_PARENT_AGE}", all(high < MIN_PARENT_AGE for _, high in gaps)),
                    (f"was over {MAX_PARENT_AGE}", all(low > MAX_PARENT_AGE + 1 for low, _ in gaps))) if fits), "")
                fault = old and f"{parent} was born {when} and {child} {words}, so the parent {old}"
            if not fault:
                continue
            rid = row.get("relationship_id") or "<no ID>"
            if place.endswith("_estimate") and (parent, side) in same:
                same[parent, side][1].append(rid)
                continue
            same.setdefault((parent, side), (len(warnings), []))
            warnings.append(f"{rid}: {fault}. Review the estimate in person-register.csv, the link and whether the parent is a namesake.")
    for at, more in same.values():
        if more:
            warnings[at] += f" The same year does not fit {first_five(more)}."
    return warnings


BIRTH_WORD_RE = re.compile(
    r"(?<![^\W_])(?:birth|born|dob\b|b\.\s?(?=[0-9])|bapti|christen|urodz|ur\.|chrz[ctę]|chrzest|ochrz|metryk\w{0,2} ur|рожд|родил|род\.|р\.\s?(?=[0-9])|крещ|крещён|окрещ|народ(?:ж|ив|ил)|нар\.|хрещ|охрещ|geb(?:or|urt|\.)|tauf|getauft"
    r"|naiss|née?\b|nat(?:us|a|um|i|o)\b|natal|nasc|nacid|naci[mó]|bapt[eê]|batt[ei][sz]|bauti|batiz|geboor|gedoopt|doop|född|fødsel|født|född|dop\b|døb|dåb|naroz|křt|křest|gim[eėi]|krikšt|dzim|krist|syntyn|születe|keresztel|născ|botez|rođen|kršt|рођ)", re.I)
# "Born in Vale" and "birth about 1850" give no day. A place name follows the preposition, not a month.
BIRTH_PLACE_RE = re.compile(
    r"\w{0,12}\s{1,3}(?:in|at|w|we|в|у|во|im|aus|zu|à|en|v|ve|i)\s{1,3}(?:(?:the|der|den)\s{1,3})?(?P<place>[^\W\d_]{2,30})", re.I)
# "Anna Mill née Lis" and "Anna Mill geb. Lis" give the maiden name.
MAIDEN_NAME_RE = re.compile(r"(?i:née?|geb\.|ur\.|нар\.|род\.)\s{1,3}(?P<place>[^\W\d_a-zà-öø-ÿа-яёіїєґąćęłńśźż][^\W\d_]{1,30})")
NEAR_ABOUT_RE = re.compile(rf"[^0-9.;]{{0,24}}(?<![^\W\d_]){ABOUT_WORDS}", re.I)
_ABOUT_AGE = r"(?:(?:of|about|abt|c|ca|circa|von|de|di|anni|około|ok|około|lat|около|лет|близько|etwa|ungefähr|environ)[\s.:]{1,3}){0,3}"
AGE_RE = re.compile(
    rf"(?<![^\W_])(?:aged?(?: at (?:death|burial|marriage|the time))?|aetatis|aet|wiek\w{{0,2}}|lat|возраст\w{{0,3}}|роду|вік\w{{0,2}}|віці|alter|alt|âgée?|edad|età|anni|annorum|annos)[\s.:,]{{1,3}}{_ABOUT_AGE}(?P<after>[0-9]{{1,3}})(?![0-9]|[.,][0-9])"
    r"|(?<![\w./-])(?P<before>[0-9]{1,3})(?:(?:st|nd|rd|th)\s{1,2}year|[\s-]{0,2}(?:(?:years?|yrs?|y)[\s.-]{0,2}(?:old|of age)|lat[a]?|letni\w{0,3}|лет|года?|летн\w{2,3}|рок(?:и|ів)|річн\w{2,3}|jahren?|jährig\w{0,2}|ans|anni|años|anos|let|metų))(?![^\W_])", re.I)
# "aged 54 years, 2 months and 3 days" gives the day of the birth.
AGE_TO_THE_DAY_RE = re.compile(
    r".{0,16}?(?<![0-9])[0-9]{1,2}(?:[mdw]|\s?[md]\.|\s{0,2}(?:mos?|months?|days?|weeks?|mies\w{0,8}|mc|dni|dzień|tyg\w{0,6}|мес\w{0,6}|дн\w{0,3}|день|нед\w{0,4}|міс\w{0,6}|тиж\w{0,5}|monat\w{0,2}|tage?n?|wochen?|mois|jours?|semaines?"
    r"|mesi|giorn[oi]|meses|días?|mensium|dierum))(?![^\W_])|\D{0,16}(?:mies\w{0,8}|dni)\s[0-9]", re.I | re.S)


# This plain search spares most births the slow one.
BIRTH_TITLE_PARTS = ("birth", "bapti", "christen", "urodz", "chrzest", "chrzt", "chrzc", "рожд", "крещ", "народж", "хрещ", "gebur", "tauf", "naiss", "nasc", "nacim")


def names_birth(text: str) -> bool:
    """Say whether a text mentions a birth or a baptism, other than its place or an estimate of its year."""
    for match in BIRTH_WORD_RE.finditer(text):
        after = text[match.end():match.end() + 60]
        place = BIRTH_PLACE_RE.match(after) or MAIDEN_NAME_RE.match(text, match.start())
        if not (place and not month_number(group_key(place["place"]))) and not NEAR_ABOUT_RE.match(re.sub(r"^\w{0,12}", "", after)):
            return True
    return False


def exact_birth(text: str) -> int:
    """Return the year of a birth that a sentence dates to the day or the month, or 0."""
    if len(text) > 2000 or DENIAL_RE.search(text) or WRONG_DATE_RE.search(text):
        return 0
    text = re.sub(r"(?<![^\W_])(?:b|ur|род|нар|geb)\.\s?(?=[0-9])", "born ", re.sub(r"(?<=[^\W\d_]):\s", " ", text))
    for part in dict.fromkeys((text, *re.split(r"[;(]|,\s(?![0-9]{4}(?![0-9]))|\s(?:and|i|oraz|и|та|і|und|et)\s", text))):
        if (said := dated_event(part.strip(" )."))) and said[0] == "birth":
            return said[1][0][0]
    for word in re.finditer(r"[^\W\d_]+", text):
        if event_word(word[0]) == "birth" and (month := MONTH_DATE_RE.match(group_key(text[word.end():word.end() + 40]))):
            if found := month_only(month[0]):
                return found[0]
    return 0


def age_only_births(
    claims: Iterable[dict[str, str]], events: Iterable[dict[str, str]], regions: Iterable[dict[str, str]],
    artifact_by_id: dict[str, dict[str, str]], claim_by_id: dict[str, dict[str, str]],
) -> list[str]:
    """Question an exact birth date if the cited records give only an age that fits its year.

    A record that names a birth, the year itself or an age to the day can give the date. So can one that says too little about itself.
    """
    readings: dict[str, list[str]] = {}
    for row in regions:
        readings.setdefault(row.get("artifact_id", ""), []).extend((row.get("reading", ""), row.get("translation", "")))
    texts: dict[str, str] = {}
    ages: dict[str, set[int]] = {}

    @lru_cache(maxsize=None)
    def birth_record(aid: str) -> bool:
        row = artifact_by_id.get(aid, {})
        title = f"{row.get('source_type', '')} {row.get('source_title', '')}".casefold()
        return any(part in title for part in BIRTH_TITLE_PARTS)

    def born_by_age(aid: str) -> set[int]:
        """Return the years of birth that the ages in a record give."""
        if aid not in ages:
            row = artifact_by_id.get(aid, {})
            texts[aid] = text = " | ".join((*(row.get(field, "") for field in (
                "source_type", "source_title", "summary", "record_date", "archival_reference", "names_as_written", "reliability_notes", "access_notes", "source_url_or_path")), *readings.get(aid, ())))
            found = [] if len(text) > 20_000 else list(AGE_RE.finditer(text))
            years = {year} if found and (year := record_year(row.get("record_date", ""))) else {int(y) for y in FOUR_DIGITS_RE.findall(text)[:20]} if found else set()
            to_the_day = any(AGE_TO_THE_DAY_RE.match(text, m.end()) for m in found)
            ages[aid] = set() if to_the_day else {year - int(m["after"] or m["before"]) for year in years for m in found[:20]}
        return ages[aid]

    def only_ages(records: Iterable[str], birth: Callable[[], int], reason: str) -> list[str]:
        records = [aid for aid in dict.fromkeys(records) if aid in artifact_by_id]
        aged = [aid for aid in records if born_by_age(aid)]
        if not aged or not (year := birth()):
            return []
        aged = [aid for aid in aged if any(abs(born - year) <= 5 for born in ages[aid])]
        if not aged:
            return []
        for aid in records:
            if names_birth(texts[aid]) or any(not ABOUT_WORD_RE.search(texts[aid][max(0, m.start() - 12):m.start()].casefold()) for m in re.finditer(rf"(?<![0-9]){year}(?![0-9])", texts[aid])):
                return []
            # A passport or a letter without a summary can give the date.
            if aid not in aged and not any(event_word(word) for word in re.findall(r"[^\W\d_]+", texts[aid][:2000])):
                return []
        if any(day[0] == year for m in FIND_DATE_RE.finditer(reason[:2000]) for day in full_dates(m[0])) or any(AGE_TO_THE_DAY_RE.match(reason, m.end()) for m in AGE_RE.finditer(reason[:2000])):
            return []
        return aged

    def message(owner: str, field: str, aged: list[str]) -> str:
        return (f"{owner}: {field} gives an exact birth date, but {first_five(aged)} give{'s' if len(aged) == 1 else ''} only an age, and an age gives a range of years. "
                "Cite the record that gives the date, or write the year as an estimate, such as \"about 1850\". If a cited record gives the date, copy it into its summary.")

    warnings, warned = [], set()
    good = CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES
    for row in claims:
        text = row.get("claim_text", "")
        records = split_ids(row.get("artifact_ids", ""))
        if row.get("status", "").casefold() in good and not any(map(birth_record, records)) and FOUR_DIGITS_RE.search(text) and BIRTH_WORD_RE.search(text):
            if aged := only_ages(records, lambda: exact_birth(text), row.get("rationale", "")):
                warnings.append(message(row.get("claim_id") or "<no ID>", "claim_text", aged))
                warned.add(row.get("claim_id", ""))
    for row in events:
        day, written, cids = row.get("date_sorted", ""), row.get("date_as_written", ""), split_ids(row.get("claim_ids", ""))
        if (len(day) > 4 and row.get("status", "").casefold() in good and warned.isdisjoint(cids) and event_kind(row.get("event_type", ""))[0] == "birth"
                and SORTED_DATE_RE.fullmatch(day) and not is_loose(written) and not about_years(written)):
            records = [*split_ids(row.get("artifact_ids", "")), *(aid for cid in cids for aid in split_ids(claim_by_id.get(cid, {}).get("artifact_ids", "")))]
            if not any(map(birth_record, records)) and (aged := only_ages(records, lambda: int(day[:4]), row.get("notes", ""))):
                warnings.append(message(row.get("event_id") or "<no ID>", "date_sorted", aged))
    return warnings


def keeps_private(statuses: Iterable[str], *days: str) -> bool:
    """Say whether a message must leave out these dates, because possibly_living calls a person living, or unknown with a date of the last 110 years."""
    statuses = set(statuses)
    return "living" in statuses or any(statuses) and any(int(year) >= datetime.now(timezone.utc).year - 110 for day in days for year in FOUR_DIGITS_RE.findall(day))


def records_before(day: str, years: int, written: str, records: Iterable[str], artifact_by_id: dict[str, dict[str, str]]) -> list[str]:
    """Return the records with their dates if each of them is older than the event. A record without a clear date leaves it open."""
    found = []
    for aid in dict.fromkeys(records):
        dated = artifact_by_id.get(aid, {}).get("record_date", "")
        shared = min(len(dated), len(day))
        if dated[:shared] >= day[:shared] or not SORTED_DATE_RE.fullmatch(dated):
            return []
        found.append((dated, aid))
    if not found or int(day[:4]) < 1000 or is_loose(written):
        return []
    latest = max(dated + "-12-31"[len(dated) - 4:] for dated, _ in found)
    if years:
        return [f"{aid} ({dated})" for dated, aid in found] if int(latest[:4]) < int(day[:4]) - years else []
    # A record in the Julian calendar seems up to 13 days older. Before 1752 the year could begin in March.
    first = datetime.fromisoformat(day + "-01-01"[len(day) - 4:]) - timedelta(days=14 if int(day[:4]) > 1752 else 380)
    return [f"{aid} ({dated})" for dated, aid in found] if latest < first.isoformat()[:10] else []


# A note in the margin of an older record can give a later marriage or death. A margin alone, such as "Blank margin", says nothing.
MARGIN_RE = re.compile(
    r"(?<![^\W_])(?:margin(?:al|alia|ally)\b|margin\s(?:note|entr)\w*|marginal(?:e|es|nota|notiz\w*|vermerk\w*)\b|(?:in|on)\s(?:the\s)?margins?\b|[àa]\s?l?\s?marg(?:em|en)\b|en\s(?:la\s)?marge\b|(?:in|a)\s?margine\b|na\smargines\w*|margem:"
    r"|averba[dm]\w*|annota[tz]ion\w*|anotaci[oó]n\w*|anotaç\w*|adnotacj\w*|dopisek|dopisk\w*|przypis\w*|na polach|пометк\w*|отметк\w*|примечан\w*|приписк\w*|на полях|позначк\w*|примітк\w*"
    r"|randverm\w*|randnot\w*|am rande|beischreib\w*)", re.I)
NO_ENTRY_RE = re.compile(
    r"(?<![^\W_])(?:blank|empty|torn|cut|trimm\w*|damag\w*|illegib\w*|eras\w*|nothing|none|unrelated|decorat\w*|em branco|en blanco|vazi[ao]|vací[ao]|nada|nenhum\w*|ningun\w*|rasgad\w*|cortad\w*|ileg[ií]v?\w*|(?-i:blanche?)|vide|rien|déchir\w*|illisib\w*"
    r"|(?-i:bianc[ao])|vuot[ao]|nessun\w*|strappat\w*|pust[eyao]\w*|brak|nieczyteln\w*|oderwan\w*|пуст\w*|нет|оторван\w*|неразборчив\w*|немає|порожн\w*|відірван\w*|нерозбірлив\w*|leer\w*|nichts|keine?|unleserlich\w*|abgerissen\w*|abgeschnitten\w*)(?![^\W_])", re.I)


# "Marginal notes on this page are illegible" and "Marginal note: none", but not "Marginal note: died, place illegible".
SAME_PHRASE_RE = re.compile(r"(?:\s{1,3}[^\W\d_]{1,12}){0,5}\s{0,3}[:(-]?\s{0,3}")


def margin_tells(year: str, kind: str, records: Iterable[str], texts: Iterable[str]) -> bool:
    """Say whether one of these texts names an entry in the margin. An entry that gives only another year or another event is about something else."""
    own = {record[:4] for record in records}
    for text in texts:
        for match in MARGIN_RE.finditer(text):
            before, after = text[max(0, match.start() - 40):match.start()], text[match.end():match.end() + 200]
            if NOT_LATE_RE.search(before) or any(re.fullmatch(r"(?:\s{1,3}[^\W\d_]{1,12}){0,4}\s{0,3}", before[word.end():]) for word in NO_ENTRY_RE.finditer(before)) or any(
                    SAME_PHRASE_RE.fullmatch(after[:word.start()] if re.match(r"\s?[^.;\n]", after[word.end():]) else re.sub(r":\s?[^\W\d_]{1,12}\s$", ":", after[:word.start()]))
                    for word in NO_ENTRY_RE.finditer(after[:80])):
                continue
            if year in FOUR_DIGITS_RE.findall(text):
                return True
            named = {event for word in re.findall(r"[^\W\d_]+", after) if (event := event_word(word) or SENTENCE_VERBS.get(word.casefold(), ""))} - {"birth"}
            if own.issuperset(FOUR_DIGITS_RE.findall(after)) and (not named or ("marriage" if kind in {"marriage", "wedding"} else "death") in named):
                return True
    return False


# These records come before a marriage.
BEFORE_WEDDING_RE = re.compile(
    r"\b(?:banns|engage\w*|betroth\w*|allegation|bond|licen[cs]es?|contract|intentions?|zapowied\w*|zaręczyn\w*|intercyz\w*|обыск\w*|оглашен\w*|помолв\w*|оголошен\w*|заручин\w*"
    r"|proclamas?|banhos|pregões|process\w* (?:de [ck]a[sz]amento|matrimonia\w+)|expediente matrimonial|habilitação|dispens(?:as?|ación|ações|ação|ations?)|amonestacion\w*"
    r"|(?:ehe)?aufgebot\w*|verlob\w*|verkünd\w*|ehevertrag\w*|publications?|fiançailles|contrat|pubblicazion\w*|ohlášk\w*|lysning\w*)\b", re.I)


# Such a baptism says little about the year of birth.
LATE_BAPTISM_RE = re.compile(
    r"\badult(?![eé]r)|\b(?:late|delayed) (?:baptism|christening)|\bconvert|\byears after (?:the |her |his )?birth|\bdorosł|взросл|доросл|\berwachsene|\b(?:batismo|baptismo|bautismo|bautizo) tard[ií]o|\bbaptême tardif|\bbattesimo tardivo"
    r"|z opóźnieniem|późny chrzest|поздн\w{1,3} крещ|поздно крещ|пізн\w{1,3} хрещ|\bspättauf|\bspäte taufe|\bspät getauft"
    r"|(?P<age>\bage of (?:\w{3,5}teen|twenty|thirty|forty|fifty|sixty)|\b(?:aged?|age of|lat|wiek|возраст|вік) [1-9][0-9]\b|(?<![0-9])[1-9][0-9] (?:years|lat|лет|років|jahren?|anos|años|anni|ans)\b)", re.I)
# "Father Piotr, lat 30" gives the age of another person.
OLDER_KIN_RE = re.compile(
    r"\b(?:father|mother|parents?|husband|wife|widow\w*|god\w+|witness\w*|sponsors?|informant|priest|midwife|ojc\w{1,3}|ojciec|matk\w|rodzic\w*|mąż|męż\w*|żon\w*|chrzestn\w*|świad\w*|kum\w?|akuszerk\w"
    r"|от[е]?ц\w*|мат[ьи]\w*|родител\w*|муж\w?|жен\w|восприемн\w*|кум\w?|свидет\w*|батьк\w*|чоловік\w?|дружин\w|свід\w*|vater\w*|mutter\w*|eltern|ehe\w+|pat(?:e|in|en)|taufpat\w*|zeug\w*"
    r"|pais?|mãe|padres?|madres?|marido|mulher|mujer|espos[oa]|padrinh?os?|madrinh?as?|testemunhas?|testigos?|père|mère|parrain|marraine|témoins?|mari|femme|genitori|marito|moglie|padrin[oi]|madrin[ae]|testimon[ei]|compadre|comadre)\b", re.I)
NO_BANNS_RE = re.compile(r"(?<![^\W_])(?:not|never|sem|sin|sans|senza|without|nem|não|nessun\w*|ningun\w*|nenhum\w*|aucun\w*|nie|bez|brak|без|не|нет|ні|немає|ohne|kein\w{0,2}|no)\s(?:[^\W\d_]{1,12}\s)?$", re.I)


def names_banns(text: str) -> bool:
    """Say whether a text names a record from before a marriage, and does not deny it, as in "sem proclamas"."""
    # The Portuguese "no processo" means "in the file".
    return any(re.match(r"process|habilita", match[0], re.I) and re.search(r"\bno\s$", text[max(0, match.start() - 4):match.start()], re.I)
               or not NO_BANNS_RE.search(text[max(0, match.start() - 40):match.start()]) for match in BEFORE_WEDDING_RE.finditer(text))


NOT_LATE_RE = re.compile(r"\b(?:not|no|never|nie|не|ні|nicht|kein\w{0,2}|não|nem|sem|sin|pas|non|sans|without|bez|без|ohne)\b[^,;.]{0,20}$", re.I)


def is_late_baptism(event: dict[str, str]) -> bool:
    """Say whether the type or the notes call a baptism adult or late, or give the age of the person."""
    for sentence in re.split(r"[.;\n]", f"{event.get('event_type', '')}. {event.get('notes', '')[:2000]}"):
        older = None
        for match in LATE_BAPTISM_RE.finditer(sentence):
            if match["age"]:
                if older is None:
                    kin = OLDER_KIN_RE.search(sentence)
                    older = kin.start() if kin else len(sentence)
                if older < match.start():
                    continue
            if not NOT_LATE_RE.search(sentence[max(0, match.start() - 40):match.start()]):
                return True
    return False


def events_without_link(events: Iterable[dict[str, str]], claims: Iterable[dict[str, str]], stays: Callable[[str], str]) -> dict[str, dict[str, str]]:
    """Return the event of each birth or death claim that no event cites: the only event of this kind of the person, if it cites no claim and shares an artifact."""
    events = list(events)
    told = [(stays(subjects[0]), claim) for claim in claims if len(subjects := split_ids(claim.get("subject_person_ids", ""))) == 1 and claim.get("status", "").casefold() not in OPEN_GRADES]
    subjects = {person for person, _ in told}
    lived = [(person, row) for row in events if len(people := split_ids(row.get("person_ids", ""))) == 1 and (person := stays(people[0])) in subjects] if told else []
    alone = {person for person, row in lived if not row.get("claim_ids") and row.get("artifact_ids")}
    vital: dict[tuple[str, str], list[dict[str, str]]] = {}
    for person, row in lived:
        if person not in alone:
            continue
        kind = event_kind(row.get("event_type", ""))[0]
        if (kind := EVENT_TYPE_WORDS.get(kind, kind)) in {"birth", "death"} and row.get("status", "").casefold() not in {"disproven", "contradicted"}:
            vital.setdefault((person, kind), []).append(row)
    found = {}
    for person, claim in told if vital else ():
        if person not in alone:
            continue
        fits = {kind: rows[0] for kind in ("birth", "death") if len(rows := vital.get((person, kind), ())) == 1 and not split_ids(rows[0].get("claim_ids", ""))
                and not set(split_ids(rows[0].get("artifact_ids", ""))).isdisjoint(split_ids(claim.get("artifact_ids", "")))}
        if fits and len(kinds := event_words(claim.get("claim_text", "")) & {"birth", "death", "marriage"}) == 1 and (row := fits.get(*kinds)):
            found[claim.get("claim_id", "")] = row
    for cid in {cid for row in events for cid in split_ids(row.get("claim_ids", ""))} if found else ():
        found.pop(cid, None)
    return found


def words_of(names: Iterable[str]) -> set[str]:
    return {_fold(word) for name in names for word in re.findall(r"[^\W\d_]{2,}", name)} - NAME_PARTICLES


def people_by_word(names: Iterable[tuple[str, str]]) -> dict[str, set[str]]:
    """Return the IDs of the people whose names hold each word, from pairs of ID and name."""
    found: dict[str, set[str]] = {}
    for pid, name in names:
        for word in words_of([name]):
            found.setdefault(word, set()).add(pid)
    return found


def names_another(text: str, own: Iterable[str], living: dict[str, set[str]], strangers: bool = True) -> bool:
    """Say whether a text can name somebody besides the people with the names `own`: one of the words `living` from the names of others.
    With `strangers`, also if all its words from `own` fit one of these others, a relative, or a capitalized word that is no month, event, grade or place after "in"."""
    known, before = words_of(own) | NAME_PARTICLES, ""
    for word in re.findall(r"[^\W_]+(?:-[0-9]+)?", text):
        plain = _fold(word)
        if plain not in known and word.isalpha() and (plain in living or strangers and word[0].isupper() and before not in PLACE_WORDS
                                                      and word.casefold() not in GPS_STATUSES and not month_number(word.casefold()) and not event_word(word)):
            return True
        before = word.casefold()
    shared = [living.get(word, set()) for word in words_of([text]) & known]
    return strangers and (bool(shared and set.intersection(*shared)) or names_kin(re.sub(r"\b(?:marri|wed|ślub|брак|шлюб|heirat|verheirat)\w*", "", text, flags=re.I)))


def audit_events(
    rows: list[dict[str, str]], person_ids: set[str], place_ids: set[str],
    artifact_by_id: dict[str, dict[str, str]], claim_by_id: dict[str, dict[str, str]],
    relationships: Iterable[dict[str, str]] = (), living: Iterable[str] = (),
    unsure: Iterable[str] = (), merged: dict[str, str] | None = None, several: list[str] | None = None,
    notes: list[str] | None = None, labels: dict[str, str] | None = None,
    records_about: Callable[[str, dict[str, str], list[str], list[str]], list[str]] | None = None, questioned: Iterable[str] = (),
    fallen: dict[tuple[str, str], list[str]] | None = None, maybe_living: dict[str, str] | None = None,
) -> tuple[list[str], list[str]]:
    """Check the event rows and compare their dates.

    `unsure` holds the people whose living_status is blank or unknown. Append to `several` each birth, death,
    baptism and burial that the date checks skip, because it names several people. Append to `notes` advice that
    needs no change for --strict. `labels` gives the name of each person. `records_about` questions records about
    other people, except for the claims in `questioned`, which have this warning. `fallen` collects the rows that
    share their artifacts with an Unresolved claim. The notes about baptisms give no dates of the people in `maybe_living`, which holds the status of each.
    """
    errors, warnings = [], []
    unsure, settled = set(unsure), {}
    slack: dict[tuple[str, str], int] = {}
    vital: dict[str, dict[str, list[tuple[str, str]]]] = {}
    established: dict[tuple[str, str], list[tuple[str, str]]] = {}
    in_life: dict[tuple[str, str], str] = {}
    rites: list[tuple[str, str, str, str]] = []
    alive = set(living)
    foreign: dict[tuple[str, str], list[dict[str, str]]] = {}
    written_as: dict[tuple[str, str], str] = {}
    weddings: dict[str, list[str]] = {}
    couples: dict[frozenset[str], list[tuple[str, str, str]]] = {}  # Two people: the day, ID and notes of each established marriage.
    divorced: set[frozenset[str]] = set()
    buried: dict[str, str] = {}
    said_dead: set[str] = set()
    short_years: list[str] = []
    unsorted: list[str] = []
    graves: dict[tuple[str, str], list[tuple[str, str]]] = {}
    sure_rites: dict[tuple[str, str], list[tuple[str, str]]] = {}
    baptisms: dict[str, list[dict[str, str]]] = {}
    ranks_of: dict[tuple[str, str], int] = {}
    today = datetime.now().strftime("%Y-%m-%d")
    dated_claims: dict[str, list[dict[str, str]]] = {}
    rewritten: dict[int, str] = {}  # The place in errors and the event of each date that a spreadsheet changed.
    hidden = maybe_living or {}

    def secret(people: Iterable[str], *days: str) -> bool:
        """Say whether a message must leave out these dates of these people."""
        return keeps_private(["living" if pid in alive else hidden.get(pid, "") for pid in people], *days)

    @lru_cache(maxsize=None)
    def living_words() -> dict[str, set[str]]:
        return people_by_word((pid, (labels or {}).get(pid, "")) for pid in {*alive, *hidden})

    people_at: dict[str, list[str]] = {}

    def shown_event(event: tuple[str, str], *people: str) -> str:
        return event[1] if secret([*people, *people_at.get(event[1], ())], event[0]) else f"{event[1]} ({event[0]})"

    for row in rows:
        eid = row.get("event_id") or "<no ID>"
        people = split_ids(row.get("person_ids", ""))
        people_at[eid] = people
        if not people:
            warnings.append(f"{eid}: no person_ids")
        errors.extend(f"{eid}: unknown person_id {one_line(pid, person_ids)}" for pid in people if pid not in person_ids)
        kind, said = event_kind(row.get("event_type", ""))
        if kind == "divorce":
            divorced.add(frozenset((merged or {}).get(pid, pid) for pid in people))
        if (use := event_use(kind)) and (use not in {"baptism", "burial"} or len(set(people)) < 2):
            foreign.setdefault((kind, use), []).append(row)
        sound = row.get("status", "").casefold() in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES
        if not kind and (sound or notes is not None):
            (warnings if sound else notes).append(f"{eid}: event_type is blank, so the date checks skip this event. "
                                                  "Write birth, death, marriage or another type.")
        if kind == "burial" and len(set(people)) == 1 and people[0] in alive and sound:
            buried.setdefault(people[0], eid)
        if kind == "death" and len(set(people)) == 1 and people[0] in alive and sound:
            said_dead.add(people[0])
            warnings.append(f"{people[0]}: living_status is living, but {eid} is an established death event. "
                            "Review the status and whether the event describes a namesake.")
        if (kind in {"death", "burial", "cremation"} and len(set(people)) == 1 and people[0] in unsure
                and row.get("status", "").casefold() in CORROBORATED_STATUSES):
            if kind == "death" and settled.get(people[0], ("",))[0] != "death":
                settled[people[0]] = kind, eid
            settled.setdefault(people[0], (kind, eid))
        if (several is not None and len(set(people)) > 1 and (kind in RITES or kind in {"birth", "death"})
                and row.get("status", "").casefold() not in {"disproven", "contradicted"}):
            several.append(f"{eid} ({kind})")
        place = row.get("place_id", "")
        if place and place not in place_ids:
            errors.append(f"{eid}: unknown place_id {place}")
        date_sorted = row.get("date_sorted", "")
        if SHORT_YEAR_RE.fullmatch(row.get("date_as_written", "")):
            short_years.append(eid if secret(people, date_sorted or today) else f"{eid} ({row['date_as_written']})")
        if (not date_sorted and kind in {"birth", "death"} and row.get("status", "").casefold() not in {"disproven", "contradicted"}
                and GREGORIAN_RE.match(group_key(row.get("calendar", "")))
                and len(days := full_dates(row.get("date_as_written", ""))) == 1 and is_real_day(days[0])):
            unsorted.append(shown_event(("{:04d}-{:02d}-{:02d}".format(*days[0]), eid), *people))
        if date_sorted:
            try:
                if not SORTED_DATE_RE.fullmatch(date_sorted):
                    raise ValueError
                datetime.fromisoformat((date_sorted + "-01-01")[:10])
            except ValueError:
                if SPREADSHEET_DATE_RE.fullmatch(date_sorted):
                    rewritten[len(errors)] = eid
                shown = "" if secret(people, date_sorted, today) else f" {date_sorted!r}" if len(date_sorted) <= 40 else f" {date_sorted[:40] + '...'!r}"
                errors.append(f"{eid}: date_sorted{shown} must be a real date as YYYY, YYYY-MM or YYYY-MM-DD"
                              + (". A spreadsheet can rewrite dates like this. Format the column as text and restore the date from date_as_written."
                                 if SPREADSHEET_DATE_RE.fullmatch(date_sorted) else ""))
            else:
                if fault := julian_date_fault(row.get("calendar", ""), row.get("date_as_written", ""), date_sorted):
                    private = secret(people, date_sorted, row.get("date_as_written", ""))
                    warnings.append(f"{eid}: " + ("calendar is Julian, but date_sorted is not the Gregorian form of the day in date_as_written. Review both dates." if private else fault))
                future = (date_sorted + "-01-01")[:10] > today
                in_figures = date_in_figures(row.get("date_as_written", ""))
                if written_year_differs(row.get("calendar", ""), in_figures, date_sorted):
                    private = secret(people, date_sorted, in_figures)
                    warnings.append((f"{eid}: date_sorted has another year than date_as_written" if private else
                                     f"{eid}: date_sorted {date_sorted} has another year than date_as_written {row['date_as_written'][:80]!r}")
                                    + ". Review both, or note the reason in calendar.")
                elif part := written_day_differs(row.get("calendar", ""), in_figures, date_sorted):
                    private = secret(people, date_sorted, in_figures)
                    warnings.append((f"{eid}: date_sorted has another {part} than date_as_written" if private else
                                     f"{eid}: date_sorted {date_sorted} has another {part} than date_as_written {row['date_as_written']!r}")
                                    + ". Review both, or name the calendar in calendar.")
                elif future:
                    warnings.append(f"{eid}: date_sorted{'' if secret(people, date_sorted) else ' ' + date_sorted} lies after today. Review the date, which the other date checks skip.")
                slack[date_sorted, eid] = about_years(row.get("date_as_written", ""))
                ranks_of[date_sorted, eid] = GRADE_RANK.get(row.get("status", "").casefold(), 0)
                written_as[date_sorted, eid] = row.get("date_as_written", "")
                if kind in {"marriage", "wedding"}:
                    weddings[eid] = people
                    if sound and not future and len(pair := frozenset((merged or {}).get(pid, pid) for pid in people)) == 2 and not slack[date_sorted, eid] and not is_loose(row.get("date_as_written", "")):
                        couples.setdefault(pair, []).append((date_sorted, eid, row.get("notes", "")))
                # With several people, the row does not say who was born or died.
                if future:
                    pass
                elif kind in {"birth", "death"} and len(set(people)) == 1 and (
                    row.get("status", "").casefold() not in {"disproven", "contradicted"}
                ):
                    vital.setdefault(people[0], {"birth": [], "death": []})[kind].append((date_sorted, eid))
                    if row.get("status", "").casefold() in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES:
                        established.setdefault((people[0], kind), []).append((date_sorted, eid))
                elif kind in LIFE_EVENTS and row.get("status", "").casefold() not in {"disproven", "contradicted"}:
                    in_life.update(((pid, eid), date_sorted) for pid in people)
                elif kind in RITES and len(set(people)) == 1 and row.get("status", "").casefold() not in {"disproven", "contradicted"}:
                    rites.append((people[0], eid, kind, date_sorted))
                    if kind in {"burial", "cremation"}:
                        graves.setdefault((people[0], kind), []).append((date_sorted, eid))
                    if sound:
                        if RITES[kind] == "birth":
                            baptisms.setdefault(people[0], []).append(row)
                        sure_rites.setdefault((people[0], kind), []).append((date_sorted, eid))
            if not row.get("date_as_written"):
                warnings.append(f"{eid}: date_sorted without date_as_written")

        status_raw = row.get("status", "")
        status = status_raw.casefold()
        if not status:
            warnings.append(f"{eid}: blank status")
        elif status not in VALID_STATUSES:
            warnings.append(f"{eid}: unrecognized status {status_raw!r}. {GRADE_ADVICE}")
        backing = split_ids(row.get("artifact_ids", ""))
        own_support = bool(backing)
        contrary: list[str] = []
        sides = [(backing, contrary[:])]
        linked: list[str] = []
        warnings.extend(other_people_warning(
            eid, people, split_ids(row.get("claim_ids", "")), claim_by_id, person_ids, merged or {}, row.get("notes", ""), "notes", labels))
        claim_grades: list[tuple[int, str]] = []
        errors.extend(f"{eid}: unknown artifact_id {one_line(aid, artifact_by_id)}" for aid in backing if aid not in artifact_by_id)
        for cid in split_ids(row.get("claim_ids", "")):
            claim = claim_by_id.get(cid)
            if claim is None:
                errors.append(f"{eid}: unknown claim_id {one_line(cid, claim_by_id)}")
                continue
            sides.append((split_ids(claim.get("artifact_ids", "")), split_ids(claim.get("contradicting_artifact_ids", ""))))
            backing.extend(sides[-1][0])
            contrary.extend(sides[-1][1])
            claim_status = claim.get("status", "").casefold()
            if claim_status in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES:
                linked.append(claim.get("rationale", ""))
            if kind in {"birth", "death", "marriage", "wedding"} and not {status, claim_status} & {"disproven", "contradicted"}:
                dated_claims.setdefault(cid, []).append(row)
            if claim_status not in {"disproven", "contradicted"} and not any(name.startswith(f"{cid} (") for _, name in claim_grades):
                claim_grades.append((GRADE_RANK.get(claim_status, 0), f"{cid} ({claim.get('status') or 'blank status'})"))
            if status in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES and (
                claim.get("status", "").casefold() in {"disproven", "contradicted"}
            ):
                warnings.append(f"{eid}: review {cid} (disproven or contradicted)")
        if (kind in RITES or kind in {"birth", "death", "marriage", "wedding"}) and (date_sorted, eid) in slack and status not in {"disproven", "contradicted"}:
            records = split_ids(row.get("artifact_ids", "")) or backing
            early_records = records_before(date_sorted, slack[date_sorted, eid], row.get("date_as_written", ""), records, artifact_by_id)
            if early_records and not (kind in {"marriage", "wedding"} and any(
                    names_banns(artifact_by_id.get(aid, {}).get(field, "")) for aid in records for field in ("source_type", "source_title", "summary"))) and not (
                    kind in {"marriage", "wedding", "death", "burial", "cremation"} and margin_tells(date_sorted[:4], kind, (artifact_by_id[aid]["record_date"] for aid in records), (
                        *(artifact_by_id[aid].get(field, "") for aid in records for field in ("source_title", "summary", "reliability_notes", "access_notes")), row.get("notes", ""),
                        *(claim_by_id.get(cid, {}).get(field, "") for cid in split_ids(row.get("claim_ids", "")) for field in ("claim_text", "rationale"))))):
                private = secret(people, date_sorted)
                warnings.append(f"{eid}: {kind}{'' if private else ' of ' + date_sorted} rests only on records from before it: "
                                f"{first_five(text.partition(' (')[0] if private else text for text in early_records)}. "
                                "Check date_sorted, the record_date and the artifact IDs.")
        if status in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES and own_support:
            own, cids = split_ids(row.get("artifact_ids", "")), [cid for cid in split_ids(row.get("claim_ids", "")) if cid in claim_by_id]
            if records_about and not any(cid in questioned and set(own) <= set(split_ids(claim_by_id[cid].get("artifact_ids", ""))) for cid in cids):
                warnings.extend(records_about(eid, dict(
                    row, rationale=" ".join((row.get("notes", ""), *linked)), claim_text=" ; ".join((row.get("notes", ""), *(claim_by_id[cid].get("claim_text", "") for cid in cids)))), people, own))
            names = [name for _, name in claim_grades]
            if fallen is not None and names and all(name.casefold().endswith("(unresolved)") for name in names):
                weak_ids = [name.partition(" (")[0] for name in names]
                if (set(own) <= {aid for cid in weak_ids for aid in split_ids(claim_by_id[cid].get("artifact_ids", ""))}
                        and len(artifact_groups(own, artifact_by_id)) < 2 and unnamed_contrary(row.get("notes", ""), weak_ids)):
                    fallen.setdefault((status_raw, ", ".join(names)), []).append(eid)
        if status in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES:
            if not backing:
                warnings.append(f"{eid}: status {status_raw!r} has no supporting artifacts")
            else:
                warnings.extend(support_warnings(eid, status, backing, contrary, artifact_by_id, row.get("notes", ""), linked, "notes", sides))
        ranks = [rank for rank, _ in claim_grades]
        weak = ""
        # Two Probable claims can prove an event together.
        if not own_support and ranks and max(ranks) < GRADE_RANK.get(status, 0) and ranks.count(2) < 2:
            weak = (f"rests only on {', '.join(name for _, name in claim_grades)}. "
                    "Review the grades or cite the event's own artifacts in artifact_ids.")
        if status in CORROBORATED_STATUSES and (unnamed := unsettled(row.get("notes", ""), linked, contrary)):
            warnings.append(f"{eid}: status {status_raw!r} rests on a claim with contradicting artifacts; verify conflict resolution. "
                            f"{open_or_unnamed(row.get('notes', ''), unnamed, 'notes', 'event')}"
                            + (f". It {weak}" if weak else ""))
        elif weak:
            warnings.append(f"{eid}: status {status_raw!r} {weak}")
        if status in CORROBORATED_STATUSES and backing and len(artifact_groups(backing, artifact_by_id)) < 2 and not only_leads(backing, artifact_by_id):
            warnings.append(f"{eid}: status {status_raw!r} has fewer than 2 independent chains"
                            + chain_note(backing, artifact_by_id))
        if (status in DIRECT_REQUIRED_STATUSES and backing and not only_leads(backing, artifact_by_id) and not has_direct_provenanced_record(backing, artifact_by_id)
                and not argued_indirectly([row.get("notes", ""), *linked], backing, artifact_by_id)):
            warnings.append(
                f"{eid}: status {status_raw!r} has no direct original record with provenance & locator"
                + no_direct_note(backing, artifact_by_id, "notes")
            )
    if len(rewritten) > 2:
        first = min(rewritten)
        errors[first] = (f"{len(rewritten)} events ({first_five(rewritten.values())}): date_sorted must be a real date as YYYY, YYYY-MM or YYYY-MM-DD. "
                                  "A spreadsheet can rewrite dates like this. Format the column as text and restore the date from date_as_written.")
        errors = [text for at, text in enumerate(errors) if at == first or at not in rewritten]
    for cid, row in events_without_link(rows, claim_by_id.values(), lambda pid: (merged or {}).get(pid) or pid).items():
        dated_claims.setdefault(cid, []).append(row)
    for cid, found in dated_claims.items():
        subjects = set(split_ids(claim_by_id[cid].get("subject_person_ids", "")))
        if len(found) == 1 and not (subjects and subjects.isdisjoint(split_ids(found[0].get("person_ids", "")))):
            if day := day_beside_event(claim_by_id[cid].get("claim_text", ""), found[0], labels or {}, subjects):
                eid = found[0].get("event_id") or "its event"
                people = [*subjects, *split_ids(found[0].get("person_ids", ""))]
                new = not found[0].get("claim_ids")
                private = secret(people, day, found[0]["date_sorted"]) or new and keeps_private(["unknown"], day, found[0]["date_sorted"]) or names_another(
                    claim_by_id[cid].get("claim_text", ""), [(labels or {}).get(pid, "") for pid in people], living_words(), new)
                warnings.append((f"{cid}: claim_text gives another date than {eid} in event-register.csv. " if private else
                                 f"{cid}: claim_text gives {day}, but {eid} in event-register.csv has {found[0]['date_sorted']}. ") +
                                "Check which date the record gives, and correct the other one.")
    for pid, eid in buried.items():
        if pid not in said_dead:
            warnings.append(f"{pid}: living_status is living, but {eid} is an established burial event. "
                            "Review the status and whether the event describes a namesake.")
    if unsorted and notes is not None:
        notes.append(f"{first_five(unsorted)}: date_sorted is blank, so the date checks skip {'this event' if len(unsorted) == 1 else 'these events'}. "
                     + ("Copy the date in brackets to date_sorted." if all(text.endswith(")") for text in unsorted) else "Write the date there as YYYY-MM-DD."))
    if short_years and notes is not None:
        notes.append(f"{first_five(short_years)}: date_as_written gives only two digits of the year, as a spreadsheet writes a date. The century is lost. "
                     "Copy the date from the record again and format the column as text.")
    for (kind, use), found in foreign.items():
        others = joined_events(kind)[1:]
        issued = kind in RECORD_NAMES
        if (listed := warnings if use in {"birth", "death"} and not issued else notes) is not None:
            listed.append(f"{first_five(row.get('event_id') or '<no ID>' for row in found)}: event_type {event_kind(found[0]['event_type'])[1]!r} "
                          f"keeps {'this event' if len(found) == 1 else 'these events'} out of the date checks. "
                          + (f"If the date is the day of the {use}, write {use}. If it is the day of issue, keep the type" if issued else f"Write {use}")
                          + (f", and give the {' and the '.join(others)} a row of its own" if others else "") + f".{rows_named(found, 'event-register.csv')}")
    if settled and notes is not None:
        kinds = {kind for kind, _ in settled.values()}
        notes.append(f"{', '.join(settled) if len(settled) == 1 else f'{len(settled)} people'}: living_status is unknown or blank, but the register "
                     f"holds an established {' or '.join(kind for kind in ('death', 'burial', 'cremation') if kind in kinds)} event: {', '.join(f'{pid} ({eid})' for pid, (_, eid) in settled.items())}. "
                     "Write deceased if both rows describe the same person.")

    def early(dated: tuple[str, str]) -> str:
        return moved(dated[0], -slack.get(dated, 0))

    def late(dated: tuple[str, str]) -> str:
        return moved(dated[0], slack.get(dated, 0))

    def first_day(dated: tuple[str, str]) -> str:
        return early(dated) + "-01-01"[len(dated[0]) - 4:]

    def last_day(dated: tuple[str, str]) -> str:
        return late(dated) + "-12-31"[len(dated[0]) - 4:]

    def life_end(pid: str) -> tuple[str, list[tuple[str, str]]]:
        """Return the death events. If none has a date, return the burials, because a parish book can hold only them."""
        if deaths := established.get((pid, "death")) or vital.get(pid, {}).get("death"):
            return "death", deaths
        return next(((kind, graves[pid, kind]) for kind in ("burial", "cremation") if (pid, kind) in graves), ("death", []))

    def best_graded(dates: list[tuple[str, str]]) -> list[tuple[str, str]]:
        """Leave out a Possible or Unresolved date beside a better one. A kept rival date is no fault."""
        if len(dates) < 2:
            return dates
        best = min(max(map(ranks_of.__getitem__, dates)), GRADE_RANK["probable"])
        return [d for d in dates if ranks_of[d] >= best]

    old = datetime.now(timezone.utc).year - 111
    for (pid, kind), dates in established.items():
        if kind == "birth" and pid in alive:
            latest_birth = max(dates, key=last_day)
            if int(last_day(latest_birth)[:4]) <= old and not is_loose(written_as[latest_birth]):
                warnings.append(f"{pid}: living_status is living, but {latest_birth[1]} is an established birth event "
                                "over 110 years ago. Review the status and whether the event describes a namesake.")
    for pid, dates in vital.items():
        # A burial before the birth stays a note, because the burial can be of a namesake child.
        end, ends = ("death", dates["death"]) if dates["death"] else life_end(pid)
        found_in = warnings if end == "death" else notes if notes is not None else []
        born, ends = best_graded(dates["birth"]), best_graded(ends)
        for size in (4, 7, 10) if born and ends else ():  # Compare year, month or day only where both dates give it.
            birth = max((d for d in born if len(d[0]) >= size), key=lambda d: early(d)[:size], default=None)
            death = min((d for d in ends if len(d[0]) >= size), key=lambda d: late(d)[:size], default=None)
            if birth and death and late(death)[:size] < early(birth)[:size]:
                found_in.append(
                    f"{pid}: {end} event {shown_event(death, pid)} comes before birth event {shown_event(birth, pid)}. "
                    "Review the dates and whether both rows describe one person."
                )
                break
    for (pid, kind), dates in established.items():
        fullest = max(dates, key=lambda d: (not slack.get(d), len(d[0])))
        # 1879 agrees with 1879-03, and "about 1880" with 1879.
        others = [d for d in dates if not fullest[0].startswith(d[0]) and not (
            (years := slack.get(d, 0) + slack.get(fullest, 0)) and abs(int(d[0][:4]) - int(fullest[0][:4])) <= years)]
        if others:
            named = ", ".join(shown_event((date, eid), pid) for date, eid in dates if (date, eid) == fullest or (date, eid) in others)
            warnings.append(f"{pid}: established {kind} events give different dates: {named}. "
                            "Review the dates, the calendar and whether the rows describe one person.")

    def recorded(pid: str, kind: str) -> list[tuple[str, str]]:
        return established.get((pid, kind)) or vital.get(pid, {}).get(kind, [])

    def births(pid: str) -> list[tuple[str, str]]:
        return recorded(pid, "birth")

    # One parent can have thousands of links, so each of these answers is found once.
    @lru_cache(maxsize=None)
    def life_edge(pid: str, edge: str) -> tuple[str, list[tuple[str, str]]]:
        """Return the birth or death events. If none has a date, return an established baptism or burial that gives no mere limit."""
        if dates := recorded(pid, edge):
            return edge, dates
        for kind, stands_for in RITES.items():
            if stands_for == edge and (pid, kind) in sure_rites and (dates := [d for d in sure_rites[pid, kind] if not is_loose(written_as[d])]):
                return kind, dates
        return edge, []

    @lru_cache(maxsize=None)
    def first_of(pid: str, edge: str) -> tuple[str, str]:
        return min(life_edge(pid, edge)[1], key=first_day)

    @lru_cache(maxsize=None)
    def last_of(pid: str, edge: str) -> tuple[str, str]:
        return max(life_edge(pid, edge)[1], key=last_day)

    @lru_cache(maxsize=None)
    def first_birth(pid: str) -> tuple[str, str]:
        return min(births(pid), key=lambda d: (early(d), d))

    @lru_cache(maxsize=None)
    def last_end(pid: str) -> tuple[str, tuple[str, str] | None]:
        end, deaths = life_end(pid)
        return end, max(deaths, key=last_day, default=None)

    @lru_cache(maxsize=None)
    def late_baptized(pid: str) -> bool:
        return any(map(is_late_baptism, baptisms.get(pid, ())))

    def dated(event: tuple[str, str], *people: str) -> str:
        """Show the date of an event, unless one of its people may be living."""
        return f" ({event[0]})" if hidden.keys().isdisjoint(people) else ""

    for pair, acts in couples.items() if notes is not None else ():
        if len(acts) < 2 or pair in divorced:
            continue
        acts.sort()
        mentions = [set(re.findall(r"[\w-]+", text.translate(DASH_FOLD))) for _, _, text in acts]
        apart = [any(abs(int(act[0][:4]) - int(acts[end][0][:4])) > 1 and act[1] not in mentions[end] and acts[end][1] not in mentions[at] for end in (0, -1)) for at, act in enumerate(acts)]
        if any(apart):
            notes.append(f"{' and '.join(sorted(pair))}: marriage events lie more than a year apart: "
                         f"{first_five([eid + dated((day, eid), *pair) for (day, eid, _), far in zip(acts, apart) if far])}. "
                         "Review whether one row describes a namesake. If both are right, name the other event in notes.")

    late_advice = "A baptism can come years after the birth. If this one did, write adult baptism in notes of "
    if notes is not None:
        for pid in dict.fromkeys(pid for pid, kind in sure_rites if RITES[kind] == "birth" and not births(pid)):
            start, begins = life_edge(pid, "birth")
            end, ends = life_edge(pid, "death")
            if begins and ends and (end != "death" or (pid, "death") in established):
                born, died = last_of(pid, "birth"), first_of(pid, "death")
                limit = last_day(born)
                if first_day(died) >= f"{int(limit[:4]) + MAX_LIFE_YEARS + 1:04d}{limit[4:]}" and not is_loose(written_as[died]):
                    notes.append(f"{pid}: {start} event {born[1]}{dated(born, pid)} and {end} event {died[1]}{dated(died, pid)} give a life of over {MAX_LIFE_YEARS} years. "
                                 "Review the dates and whether the rows describe two namesakes.")
    for pid in vital:
        if births(pid) and (deaths := recorded(pid, "death")):
            # Take the shortest life that the dates allow.
            born, died = max(births(pid), key=last_day), min(deaths, key=first_day)
            limit = last_day(born)
            if first_day(died) >= f"{int(limit[:4]) + MAX_LIFE_YEARS + 1:04d}{limit[4:]}" and not (is_loose(written_as[born]) or is_loose(written_as[died])):
                warnings.append(f"{pid}: birth event {shown_event(born, pid)} and death event {shown_event(died, pid)} give a life of over {MAX_LIFE_YEARS} years. "
                                "Review the dates and whether the rows describe two namesakes.")
    for (pid, eid), day in in_life.items():
        if notes is not None and eid in weddings and ranks_of[day, eid] > 1 and not births(pid) and not is_loose(written_as[day, eid]):
            start, begins = life_edge(pid, "birth")
            if begins:
                born = first_of(pid, "birth")
                limit, latest = first_day(born), last_day((day, eid))
                if latest < f"{int(limit[:4]) + MIN_MARRIAGE_AGE:04d}{limit[4:]}" and not late_baptized(pid):
                    notes.append(f"{pid}: marriage event {eid}{dated((day, eid), *weddings[eid])} comes {'before' if latest < limit else f'less than {MIN_MARRIAGE_AGE} years after'} {start} event {born[1]}{dated(born, pid)}. "
                                 f"{late_advice}{born[1]}. Otherwise review the dates and whether one row describes a namesake.")
        # Each recorded date must exclude the event, at the precision that both dates share.
        for (kind, dates), order in ((("birth", births(pid)), "before"), (life_end(pid), "after")):
            event = day, eid
            if dates and all(late(event)[:len(d[0])] < early(d)[:len(day)] if order == "before"
                             else early(event)[:len(d[0])] > late(d)[:len(day)] for d in dates):
                warnings.append(f"{pid}: event {shown_event(event, pid, *weddings.get(eid, ()))} comes {order} {kind} event {shown_event(dates[0], pid)}. "
                                "Review the dates and whether one row describes a namesake.")
            elif kind == "birth" and dates and eid in weddings:
                born = first_of(pid, "birth")
                limit = first_day(born)
                if last_day(event) < f"{int(limit[:4]) + MIN_MARRIAGE_AGE:04d}{limit[4:]}" and not (
                        is_loose(written_as[born]) or is_loose(written_as[event])):
                    warnings.append(f"{pid}: marriage event {shown_event(event, pid, *weddings[eid])} and birth event {shown_event(born, pid)} give an age under {MIN_MARRIAGE_AGE}. "
                                    "Review the dates and whether one row describes a namesake.")
    for pid, eid, kind, day in rites:
        dates = recorded(pid, RITES[kind])
        if dates and all(late((day, eid))[:len(d[0])] < early(d)[:len(day)] for d in dates):
            warnings.append(f"{pid}: {kind} event {shown_event((day, eid), pid)} comes before {RITES[kind]} event {shown_event(dates[0], pid)}. "
                            "Review the dates, the calendar and whether both rows describe one person.")
        dates = recorded(pid, "death") if RITES[kind] == "birth" else ()
        if dates and all(early((day, eid))[:len(d[0])] > late(d)[:len(day)] for d in dates):
            warnings.append(f"{pid}: {kind} event {shown_event((day, eid), pid)} comes after death event {shown_event(dates[0], pid)}. "
                            "Review the dates and whether one row describes a namesake.")
    def rite_questions(rid: str, parent: str, child: str) -> list[str]:
        """Compare parent and child by the baptisms and burials that stand for a birth or a death. Two birth events have their own warning."""
        review = "eview the dates, the link and whether the parent is a namesake."
        found = []
        start, born = life_edge(child, "birth")
        end, died = life_edge(parent, "death")
        first = first_of(child, "birth")
        # A birth or a death can stand here with a weak grade. It says too little beside a baptism.
        if start != "birth" and died and (end != "death" or (parent, "death") in established):
            last = last_of(parent, "death")
            limit = last_day(last)
            if first_day(first) > f"{int(limit[:4]) + 1:04d}{limit[4:]}" and not late_baptized(child):
                found.append(f"{rid}: {start} event {first[1]} of {child}{dated(first, child)} comes more than one year after {end} event {last[1]} of {parent}{dated(last, parent)}. "
                             f"{late_advice}{first[1]}. Otherwise r{review}")
        begin, dates = life_edge(parent, "birth")
        # A late baptism of the child makes the child older, and the gap worse.
        if dates and all(kind != "birth" or (pid, kind) in established for pid, kind in ((parent, begin), (child, start))):
            first, last = first_of(parent, "birth"), last_of(child, "birth")
            limit, latest = first_day(first), last_day(last)
            if latest < f"{int(limit[:4]) + MIN_PARENT_AGE:04d}{limit[4:]}" and (begin == "birth" or not late_baptized(parent)):
                fault = "put the birth of the parent after the child" if latest < limit else f"make the parent under {MIN_PARENT_AGE}"
                found.append(f"{rid}: {begin} event {first[1]} of {parent}{dated(first, parent)} and {start} event {last[1]} of {child}{dated(last, child)} would {fault}. "
                             + (f"R{review}" if begin == "birth" else f"{late_advice}{first[1]}. Otherwise r{review}"))
        return found

    def born_as(pid: str, event: tuple[str, str]) -> str:
        return f"{pid} the date of {event[1]}" if secret([pid], event[0]) else f"{pid} as born {event[0]} ({event[1]})"

    compared: set[tuple[str, str]] = set()
    for row in relationships:
        parent, child = row.get("person_a_id", ""), row.get("person_b_id", "")
        if (label_key(row.get("relationship_type", "")) != "parent-of" or parent == child or (parent, child) in compared
                or group_key(row.get("biological_legal_household", "")) != "biological"
                or row.get("status", "").casefold() not in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES
                or not life_edge(child, "birth")[1]):
            continue
        compared.add((parent, child))
        if notes is not None and not (births(parent) and births(child)):
            notes.extend(rite_questions(row.get("relationship_id") or "<no ID>", parent, child))
        if not births(child):
            continue
        late_birth = False
        end, died = last_end(parent)
        if died:
            born = first_birth(child)
            latest = late(died) + "-12-31"[len(died[0]) - 4:]
            if early(born) + "-01-01"[len(born[0]) - 4:] > f"{int(latest[:4]) + 1:04d}{latest[4:]}":
                late_birth = True
                warnings.append(f"{row.get('relationship_id') or '<no ID>'}: birth event {born[1]} of {child}{'' if secret([child], born[0]) else f' ({born[0]})'} comes more than one "
                                f"year after {end} event {died[1]} of {parent}{'' if secret([parent], died[0]) else f' ({died[0]})'}. "
                                "Review the dates, the link and whether the parent is a namesake.")
        if not births(parent):
            continue
        # Take the greatest age that the dates allow.
        first, last = first_birth(parent), last_of(child, "birth")
        earliest, latest = early(first) + "-01-01"[len(first[0]) - 4:], late(last) + "-12-31"[len(last[0]) - 4:]
        if latest < f"{int(earliest[:4]) + MIN_PARENT_AGE:04d}{earliest[4:]}":
            fault = "was born after the child" if latest < earliest else f"was under {MIN_PARENT_AGE}"
            warnings.append(f"{row.get('relationship_id') or '<no ID>'}: birth events give {born_as(parent, first)} and "
                            f"{born_as(child, last)}, so the parent {fault}. "
                            "Review the dates, the link and whether the parent is a namesake.")
            continue
        # Take the smallest age that the dates allow.
        first, last = last_of(parent, "birth"), first_of(child, "birth")
        limit = last_day(first)
        if (not late_birth and first_day(last) > f"{int(limit[:4]) + MAX_PARENT_AGE + 1:04d}{limit[4:]}"
                and not (is_loose(written_as[first]) or is_loose(written_as[last]))):
            warnings.append(f"{row.get('relationship_id') or '<no ID>'}: birth events give {born_as(parent, first)} and "
                            f"{born_as(child, last)}, so the parent was over {MAX_PARENT_AGE}. "
                            "Review the dates, the link and whether the parent is a namesake, such as a grandparent.")
    return errors, warnings


def _yaml_quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def init_case(
    case_dir: Path,
    research_question: str = "",
    subject_label: str = "",
) -> int:
    skill_root = Path(__file__).resolve().parent.parent
    resolved = case_dir.expanduser().resolve()
    try:
        resolved.relative_to(skill_root)
        print(
            f"Error: refusing to create a private case inside the skill repository ({skill_root}). "
            "Choose a folder outside the skill checkout.",
            file=sys.stderr,
        )
        return 2
    except ValueError:
        pass

    resolved.mkdir(parents=True, exist_ok=True)
    created: list[str] = []
    for filename, headers in REGISTER_SCHEMAS.items():
        target = resolved / filename
        if not target.exists():
            with target.open("w", encoding="utf-8", newline="") as handle:
                csv.writer(handle).writerow(headers)
            created.append(filename)
    for subdir in ("sources", "photos", "requests"):
        (resolved / subdir).mkdir(exist_ok=True)
    state_file = resolved / "research-state.md"
    if not state_file.exists():
        state_file.write_text(
            f"# Research State\n\n## Question\n{' '.join(research_question.split())}\n\n"
            "## Verification Queue\n- [ ]\n\n"
            "## Known losses and gaps\n"
            "<!-- Place / office / denomination | record type and copy | dates | survival | online / index | "
            "pages read | source and locator / date checked | next route -->\n-\n\n"
            "## Blocked Routes\n-\n\n"
            "## Excluded Candidates\n-\n\n"
            "## Open Questions for User\n-\n\n"
            "## Answers and Decisions\n"
            "<!-- date | question | answer or decision, also “does not know” and “no”. Answers can name living people: keep this file private -->\n-\n\n"
            "## Waiting For\n<!-- who | what (reply, photo, answer) | sent on | reference number | reply date, if the archive gave one | last asked. Remove a line when it arrives -->\n-\n\n"
            "## Resume Point\n<!-- Date and time zone | image log and unit | actual coverage | gaps | exact next step -->\n-\n",
            encoding="utf-8",
        )
        created.append("research-state.md")
    intake_file = resolved / "case-intake.yaml"
    if not intake_file.exists():
        created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        intake_file.write_text(
            f"case_id: {_yaml_quote(resolved.name)}\n"
            f"created_at: {_yaml_quote(created_at)}\n"
            f"research_question: {_yaml_quote(research_question)}\n"
            f"subject_label: {_yaml_quote(subject_label)}\n"
            'requested_output_language: "auto"\n'
            "scope:\n"
            '  target_relationship: ""\n'
            '  time_range: ""\n'
            "  geographic_scope: []\n"
            "  prohibited_sources: []\n"
            "  paid_sources_allowed: false\n"
            "  third_party_upload_allowed: false\n"
            "  contact_with_people_or_archives_allowed: false\n"
            "privacy:\n"
            "  redact_living_people_in_shared_report: true\n"
            "  exclude_current_contacts_and_addresses: true\n"
            "  sensitive_topics: []\n"
            "known_constraints: []\n",
            encoding="utf-8",
        )
        created.append("case-intake.yaml")
    ignored = []
    if "case-intake.yaml" not in created:
        kept = intake_file.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        ignored = [field for field, value in (("research_question", research_question), ("subject_label", subject_label))
                   if value.strip() and not {f"{field}: {_yaml_quote(value)}", f"{field}: {value}", f"{field}: '{value}'"} & set(kept)]
    print(f"Initialized case directory: {resolved}")
    if created:
        print("Created: " + ", ".join(created))
    else:
        print("All register files already existed; nothing overwritten.")
    if ignored:
        print(f"case-intake.yaml was kept, so the {' and the '.join(f.replace('_', ' ') for f in ignored)} "
              f"{'were' if len(ignored) > 1 else 'was'} not saved. Edit {' and '.join(ignored)} in {intake_file}.")
    return 0


REPORT_MARKERS = ("[illegible]", "[tentative", "[неразборчиво]", "[предположительно")
HEADING_RE = re.compile(r"^#{2,6}\s")
TAG_JOIN = r"(?:\s*[,;/&]\s*|\s+and\s+)"
ID_LIST = rf"[\w{DASHES}-]+(?:{TAG_JOIN}[\w{DASHES}-]+)*"
INLINE_STATUS_RE = re.compile(rf"\[\s*({ID_LIST})\s*:([^\[\]]*)\]")
MARKS = "[*_`]{0,3}"
# The next IDs in "[C-0001: Proven; C-0002: Possible]". A colon in a remark, such as "see C-0002: the other act", starts no new pair.
NEXT_PAIR_RE = re.compile(
    rf"(?:[,;/&|]|\band\b)\s{{0,3}}{MARKS}((?=[^\W\d_]{{1,10}}[_{DASHES}-]?[0-9])[\w{DASHES}-]{{1,40}}(?:[*`]{{0,3}}(?:\s{{0,3}}[,;/&]\s{{0,3}}|\s{{1,3}}and\s{{1,3}})[*`]{{0,3}}[\w{DASHES}-]{{1,40}}){{0,30}})"
    rf"{MARKS}\s{{0,3}}:(?=\s{{0,3}}{MARKS}(?:(?:{'|'.join(sorted(GPS_STATUSES))})\b|[\w-]{{1,40}}{MARKS}\s{{0,3}}(?:$|[,;/&|])))", re.I)
MARKED_ID = rf"{MARKS}[\w{DASHES}-]+{MARKS}"
# "_Jan_, _Anna_, ...": an underscore is a mark and a letter, so "ID, join, ID" can read each name in four ways.
# The lookahead checks an ID before a join once, and the pattern then takes all of it.
MARKED_LIST = rf"(?:(?={MARKED_ID}[\s,;/&])[\w*`{DASHES}-]+{TAG_JOIN})*{MARKED_ID}"
# (C-0001: Proven; C-0002: Possible) and [**C-0001**: Proven; **C-0002**: Possible], unless a change of grade follows.
PAIR_TAG_RE = re.compile(
    rf"[\[(]\s{{0,3}}([*`]{{0,3}}[\w{DASHES}-]+[*`]{{0,3}}(?:{TAG_JOIN}[*`]{{0,3}}[\w{DASHES}-]+[*`]{{0,3}})*)\s{{0,3}}:([^\[\]()]*)[\])]"
    r"(?!\s{0,3}(?:\?|→|->|,?\s?(?:to|now|obecnie|teraz|теперь|сейчас|ныне|тепер|зараз|jetzt|nun|maintenant|désormais)\b))", re.I)
# (C-0001: Proven), [C-0001, Proven], [C-0001 — Proven], [**C-0001**: Proven] and [C-0001 Proven].
BRACKET_STATUS_RE = re.compile(
    rf"[\[(]\s*({MARKED_LIST})(?:\s*([:,;{DASHES}-])\s*|\s+)({MARKS}[A-Za-z-]{{3,24}}{MARKS})\s*[\])]"
)
GPS_GRADE = rf"{MARKS}({'|'.join(sorted(GPS_STATUSES))}){MARKS}"
GRADE_AFTER_RE = re.compile(rf"[*_`]{{0,3}}\s{{0,3}}[:({DASHES}-]\s{{0,3}}{MARKS}(?:{'|'.join(sorted(s.capitalize() for s in GPS_STATUSES))})\b")
# C-0001 (Proven), also with a linked ID. An arrow, "to" or "now" shows a change of grade.
ID_GRADE_RE = re.compile(
    rf"(?<![\w{DASHES}-])([\w{DASHES}-]+)[*`]{{0,3}}(?:\]{{1,2}}(?:\([^()\s]{{0,300}}\))?{MARKS})?\s{{0,3}}"
    rf"\(\s*{GPS_GRADE}\s*\)(?!\s*(?:\?|→|->|,?\s?(?:to|now|obecnie|teraz|теперь|сейчас|ныне|тепер|зараз|jetzt|nun|maintenant|désormais)\b))", re.I
)
EARLIER_GRADE_RE = re.compile(
    r"\b(?:old|previous(?:ly)?|formerly|earlier|poprzedni\w*|wcześniej\w*|dawn(?:iej|y)|прежн\w*|раньше|ранее|попередн\w*|раніше"
    r"|früher\w*|vorher\w*|bisher\w*|ancien(?:ne)?(?:ment)?|précéd\w*)\b[^.;|]{0,20}$", re.I)
# The open end of a tag that an editor wrapped, after its bracket.
OPEN_TAG_RE = re.compile(rf"\s*{MARKED_LIST}\s*(?:[:,;/&]|\band\b)?")
ID_WORD_RE = re.compile(rf"[\w{DASHES}-]+")
# "Event and status" in the template. These other columns hold no grade of a claim.
OTHER_STATUS_RE = re.compile(
    r"\b(?:living|life|marital|family|civil|legal|social|search|result|request|access|privacy|scan|image|index|review|research|before|until)\b")
# A grade that stands apart in such a cell: "born, Proven (C-0001)". "A possible address" is no grade.
EVENT_GRADE_RE = re.compile(
    rf"(?:^|[,;:.(\[{DASHES}]|\s-|<br\s*/?>|(?<=\s)(?=[*_`]{{0,3}}(?-i:[A-Z])))\s*{GPS_GRADE}\s*"
    rf"(?=$|[,;.()\[\]{DASHES}]|<br|[*_`]{{0,3}}[^\W\d_]{{1,4}}-\d)", re.I)
# (Proven, C-0001), [Proven: C-0001] and Proven (C-0001). A small letter can start an explanation.
CAPITAL_GRADE = rf"{MARKS}({'|'.join(sorted(s.capitalize() for s in GPS_STATUSES))}){MARKS}"
MARKED_IDS = rf"(?:(?={MARKED_ID}[\s,;])[\w*`{DASHES}-]+\s*[,;]\s*)*{MARKED_ID}"
GRADE_FIRST_RE = re.compile(rf"[\[(]\s{{0,3}}{CAPITAL_GRADE}\s{{0,3}}[:,;{DASHES}-]\s{{0,3}}({MARKED_IDS})\s{{0,3}}[\])]")
GRADE_THEN_ID_RE = re.compile(
    rf"(?<![\w{DASHES}-]){CAPITAL_GRADE}\s{{0,3}}\(\s{{0,3}}({MARKED_IDS})\s{{0,3}}\)(?!\s*(?:\?|→|->|,?\s?(?:to|now)\b))")
# After these words the grade can belong to a row, to the past or to a condition.
OPEN_GRADE_RE = re.compile(
    r"(?:\b(?:status|grade)[\s*_`]*:|\b(?:was|were|if|when|once|until|would|could|may|might|becomes?)\b(?:\s+\w+)?)[\s*_`]*$", re.I)
# "less than Proven" denies the grade. "Nothing less than Proven" states it.
SHORT_OF_RE = re.compile(r"(?<!\bno )(?<!\bnot )(?<!never )(?<!nothing )(?<!little )\b(?:less than|short of)[\s*_`]*$", re.I)
CLAUSE_END_RE = re.compile(r"[.:;!?](?=[\s*_`]|$)")
# A sentence with such a word states a fact, also beside the words of a goal: "We have enough evidence to reach Proven".
STATED_RE = re.compile(
    r"\b(?:currently|now|already|today|presently|is|are|enough|sufficient(?:ly)?|suffices?|reached|proved|no|not|nothing|never|none|nobody"
    r"|obecnie|teraz|już|wystarcz\w*|сейчас|теперь|уже|достаточно|хватило|зараз|тепер|вже|достатньо|вистачило|jetzt|derzeit|bereits|genug|genüg\w*"
    r"|actuellement|déjà|assez|suffi\w*|actualmente|ahora|ya|atualmente|agora|já|attualmente|adesso|già|abbastanza)\b", re.I)
NO_NEED = r"(?!\s+(?:no|nothing|not|был[аои]?|бу(?:в|ла|ло|ли)|był[aoy]?)\b|\s+(?:[\w-]+\s+){0,2}(?:review|check|revis)\w*)"
# "We hope to reach Proven", "it needs to be Proven"
WANTED_GRADE_RE = re.compile(
    r"\b(?:hop(?:e|es|ing)|wants?|wish(?:es)?|aims?|plans?|try|tries|trying|needs?)\b(?:\s+(?!(?:to|that)\b)[\w'’-]+){0,6}\s+to\s+(?:reach|make)\b(?:\s+\w+){0,3}[\s*_`]*$"
    r"|\bneeds?\s+to\s+(?:be|become)[\s*_`]*$", re.I)
# "To reach Proven (C-0001), order the will." Without the need after the ID, the sentence can tell a result.
GOAL_GRADE_RE = re.compile(
    r"\b(?:to (?:reach|make)|um|aby|żeby|чтобы|щоб|для"
    r"|(?:pour|para|per) (?:atteindre|obtenir|arriver|alcanzar|llegar|lograr|obtener|chegar|atingir|alcançar|obter|raggiungere|arrivare|ottenere))\b(?:\s+\w+){0,3}[\s*_`]*$", re.I)
GOAL_NEED_RE = re.compile(
    r"[\s*_`]*(?:zu\s+\w+\s*)?,?\s{0,3}(?:(?:(?:we|you|I|one|it|they)\s+)?(?:(?:still|also|first)\s+)?(?:needs?|must|should|requires?|have to|has to)"
    r"|order|read|find|get|ask|search|look|request|compare|obtain|add|seek|locate|visit|copy"
    r"|potrzebn[yea]|potrzeba|trzeba|należy|brakuje|нужн\w{1,3}|нужен|надо|необходим\w{0,2}|требуется|не хватает|потрібн\w{1,3}|потрібен|треба|необхідн\w{1,3}|слід|бракує"
    r"|fehl(?:t|en)|(?:brauch|benötig)(?:en|t)|(?:wir\s+)?müssen|(?:il\s+)?(?:faut|manque)|nous devons|(?:hace\s+)?falta[nm]?|hay que|necesitamos|se necesita|debemos"
    r"|precisamos|é preciso|é necessário|devemos|serv(?:e|ono)|manca(?:no)?|occorre|bisogna|dobbiamo)\b" + NO_NEED, re.I)
# "Proven (C-0001) would need a second record."
WOULD_NEED_RE = re.compile(r"[\s*_`]*would\s+(?:need|require|take)\b" + NO_NEED, re.I)
# In the field "What would raise or lower the status": "R-0001 (Proven) needs a second record", "A will would make R-0001 (Proven)"
FIELD_NEED_RE = re.compile(r"[\s*_`]*(?:would\s+)?(?:needs?|requires?|takes?)\b" + NO_NEED, re.I)
FIELD_GIVES_RE = re.compile(r"\b(?:would|could|might|may)\s+(?:make|give|raise|bring|lift)\s+(?:\w+\s+)?[\s*_`]*$", re.I)
GOAL_FIELD_RE = re.compile(
    r"(?P<head>#{1,6}\s{1,3})?(?:>\s{0,3}|[-*+]\s{1,3}|\d{1,3}[.)]\s{1,3}){0,3}(?P<bold>\*\*|__)?What would (?:raise|lower)\b[^:*_]{0,60}(?:[:*_]{1,4}|$)\s*(?P<rest>.*)", re.I)
# - C-0001: Proven
# Also a task, a quote or a callout, and a line that starts with the ID.
LIST_LEAD = r"(?:>\s{0,3}){0,3}(?:\[![\w-]{1,20}\][+-]?\s{1,3})?(?:(?:[-*+]|\d{1,3}[.)])\s{1,4})?(?:\[[ xX]\]\s{1,3})?"
LIST_GRADE_RE = re.compile(
    rf"{LIST_LEAD}({MARKED_IDS})(?:{MARKS}:{MARKS}|\s{{0,3}}[{DASHES}]|\s{{1,3}}-)\s{{1,3}}"
    rf"(?:{CAPITAL_GRADE}(?=\s*(?:$|[,;.(]))|({'|'.join(sorted(GPS_STATUSES))})(?=\.?$))")
LIST_ITEM_RE = re.compile(rf"{LIST_LEAD}({MARKED_IDS})(?![\w{DASHES}-])")
# [[C-0001]], [[C-0001|birth of Jan]] and [C-0001](#c-0001) name the ID.
LINKED_ID_RE = re.compile(rf"\[\[([\w{DASHES}-]{{1,60}})(?:[#|][^\[\]]{{0,200}})?\]\]|\[([\w{DASHES}-]{{1,60}})\]\([^()\s]{{0,300}}\)")
# The brackets and colon of a Chinese or Japanese keyboard, only around a grade. Other text keeps them.
WIDE_TAG_RE = re.compile(rf"[［\[]([^\[\]［］：:\n]{{1,200}})[：:]\s{{0,3}}{GPS_GRADE}\s{{0,3}}[］\]]", re.I)
WIDE_REMARK_RE = re.compile(rf"（\s{{0,3}}{GPS_GRADE}\s{{0,3}}）", re.I)
WIDE_COLON_RE = re.compile(rf"：\s{{0,3}}(?={GPS_GRADE}(?!\w))", re.I)
GRADE_HEADING_RE = re.compile(rf"(#{{1,6}})\s+{GPS_GRADE}[\s#:]*", re.I)
OLD_LIST_RE = re.compile(r"\b(?:old|previous(?:ly)?|formerly|former|earlier|prior|history|changes?|changed)\b", re.I)
GPS_WORD_RE = re.compile(rf"(?<![\w-])(?:{'|'.join(sorted(GPS_STATUSES))})(?![\w-])", re.I)
# A grade of the line itself: with a capital, alone after a mark, or after a word for a change. "The witnesses are unresolved" gives none.
OWN_GRADE_RE = re.compile(
    rf"(?<![\w-])(?-i:{'|'.join(s.capitalize() for s in sorted(GPS_STATUSES))}|{'|'.join(s.upper() for s in sorted(GPS_STATUSES))})(?![\w-])"
    rf"|(?:^|[:=(\[|*_`>→{DASHES}]|\s-|\b(?:now|was|were|to|from|only|graded|grade|status|currently|longer|not|never|formerly|previously|earlier|old|became|becomes"
    rf"|teraz|obecnie|теперь|сейчас|тепер|зараз|jetzt|nun|maintenant))[\s*_`]{{0,3}}(?:{'|'.join(sorted(GPS_STATUSES))})(?![\w-])"
    rf"|(?<![\w-])(?:{'|'.join(sorted(GPS_STATUSES))})[*_`)\]]{{0,4}}\s{{0,3}}(?:[)\]*_`]|→|->)", re.I)
# "- Jan married Marianna (C-0004)". In "(see C-0004)" the ID is a source.
LAST_ID_RE = re.compile(rf"\s{{0,3}}(?:[\[(]\s{{0,3}}({MARKED_ID})\s{{0,3}}[\])])[\s.;*_`]{{0,5}}$")
LAST_LINK_RE, LAST_WORD_RE = re.compile(r"\](?:\]|\([^()\s]{0,300}\))[\s.;*_`]{0,5}$"), re.compile(rf"(?<![\w{DASHES}-])([\w{DASHES}-]{{1,60}})[\s.;*_`]{{0,5}}$")
CONTRARY_RE = re.compile(r"\b(?:contradict\w*|conflicts?|against|unlike|refut\w*|replaces|instead)\b", re.I)
DENIED_RE = re.compile(r"\b(?:not|never|no longer|nie|не|nicht)(?:\s+[^\W\d_]+){0,2}[\s*_`]*$", re.I)
HEADING_GRADE_RE = re.compile(
    rf"(?:(?:(?<=\s)-|[{DASHES}]|(?<=[\d)\]]){MARKS}:)\s*{GPS_GRADE}|[\[(]\s*{GPS_GRADE}\s*[\])])$", re.I
)
# [C-0001–C-0003: Possible] and "C-0001–C-0003 (Possible)"
RANGE_GRADE_RE = re.compile(
    rf"(?<![\w-]){MARKS}([^\W\d_]{{1,4}}-?)([0-9]{{1,9}}){MARKS}\s{{0,3}}(?:[{DASHES}-]|\.{{2,3}}|…|(?:to|do|bis|по|до)\s)\s{{0,3}}{MARKS}\1([0-9]{{1,9}}){MARKS}"
    rf"\s{{0,3}}[:(]\s{{0,3}}{MARKS}((?i:{'|'.join(sorted(GPS_STATUSES))})){MARKS}\s{{0,3}}(?=$|[,;.)\]])")
RANGE_START_RE = re.compile(rf"[0-9]{MARKS}\s{{0,3}}(?:[{DASHES}-]|\.{{2,3}}|…|(?:to|do|bis|по|до)\s)\s{{0,3}}{MARKS}[^\W\d_]{{1,4}}-?[0-9]")
OLD_GRADE_RE = re.compile(r"\b(?:old|previous|prior|former|earlier|initial|candidate)\s+(?:status|grade)\b", re.I)
STATUS_LABEL = r"(?:(?:current|new|final|evidence|gps|claim|relationship|proof)[ _]+)?(?:status|grade)"
STATUS_IN_OTHER_LANGUAGE_RE = re.compile(
    r"(?:estado|situação|estatuto|estatus|statut|stato|stan|ocena|статус|стан|оценка|оцінка|einstufung|bewertung|beurteilung)(?: a(?:c?tual|ctuel|ttuale))?")
SECTION_STATUS_RE = re.compile(rf"{MARKS}({STATUS_LABEL}){MARKS}\s*:{MARKS}\s*(.*)", re.I)
LIST_MARK_RE = re.compile(r"(?:[-*+]\s+|>\s*)+")
# An archive can number a fond like a register ID: "fond R-9401, op. 1" or "R-9401/1/57".
FOND_BEFORE_RE = re.compile(
    r"\b(?:fonds?|fonda|fondu|bestand|zesp[oó][lł]\w{0,2}|фонд\w{0,3})[\s*_`.:№]*(?:n[or]\.?\s*)?$", re.I)
FOND_AFTER_RE = re.compile(
    r"[*_`]{0,3}\s{0,3}(?:[,;.]?\s{0,3}(?:(?:op|inv|оп)\.|opis|опись|опис)\s{0,3}\d|/\s?\d{1,5}\s?/\s?\d)", re.I)
# Films and shelfmarks can look like a search ID: "microfilm S-1234".
CALL_NUMBER_BEFORE_RE = re.compile(
    r"(?:\b(?:reels?|rolls?|films?|microfilms?|shelfmark|call n(?:o|umber)|signatur\w{0,3}|sygn\w{0,6}|rolk\w{1,3}|mikrofilm\w{0,3}|cote)"
    r"|микрофильм\w{0,3}|мікрофільм\w{0,3}|пл[её]нк\w{1,3}|плівк\w{1,3}|шифр\w{0,3}|сигнатур\w{0,3})[\s*_`.:№]*(?:n[or]\.?\s*)?$", re.I)
# "A-File A-7654321" and "naturalization certificate C-1234567" are files of an immigration office.
FILE_NUMBER_BEFORE_RE = re.compile(
    rf"\b(?:[ac][{DASHES}-]files?|alien (?:files?|registration)|naturali[sz]ation (?:certificates?|files?|papers)|certificate files?)[\s*_`.:№#]*(?:(?:numbers?|n[or]\.?|№|#)[\s*_`.:]*)?$", re.I)
# "reels C-9956, C-9957 and C-9958" and "reels C-9956 to C-9960", also over the end of a wrapped line. "microfilm C-9956, C-9957" can name a claim.
NEXT_WORD = r"(?:and|or|to|i|oraz|lub|do|и|или|до|і|й|та|або|und|oder|bis)(?:[ \t]{1,3}|[ \t]?\r?\n[ \t]{0,3})"
NEXT_NUMBER_RE = re.compile(rf"[ \t]{{0,3}}(?:[,/&{DASHES}-](?:[ \t]{{0,3}}|\r?\n[ \t]{{0,3}})(?:{NEXT_WORD})?|(?:\r?\n[ \t]{{0,3}})?{NEXT_WORD})")
MANY_FILMS_RE = re.compile(
    r"(?:\b(?:reels|rolls|films|microfilms|files|certificates|rolki|rolek|(?:mikro)?film(?:y|ów|e|en|ach))|(?:микро)?фильм(?:ы|ов|ах)|пл[её]нк(?:и|ах)|(?:мікро)?фільм(?:и|ів|ах)|плівк(?:и|ах))\b[^\w\n]*(?:\w{1,2}\b[^\w\n]*)?$", re.I)
FILM_SENTENCE_RE = re.compile(r"(?:films?|reels?|rolls?|фильм\w{0,3}|фільм\w{0,3}|пл[её]нк\w{1,3}|плівк\w{1,3}|files?|certificates?)[*_`]{0,3}\.\s*$", re.I)
OTHER_NUMBER_BEFORE_RE = re.compile(
    r"(?:\b(?:box|karton|pud\w{1,4}|act|acts|akt\w{0,2}|entry|room|cabin|house|highway|motorway|autobahn|autostrad\w{1,2}|road|route|form|formular\w{0,2}"
    r"|flight|hut|block|barrack|plot|grave|grab|grób|sector|sektor|kwatera|shelf|page|file|folder|teczka|manifest|ship)"
    r"|трасс\w{1,2}|короб\w{1,3}|карт\w{1,4}|дел[оау]|справ\w|лист\w{0,2}|арк\w{0,4}|акт\w{0,2}|барак\w{0,2}|участ\w{1,4})[\s*_`.:№]*(?:n[or]\.?\s*)?$", re.I)
WEB_ADDRESS_RE = re.compile(r"https?://(?:\([^\s()<>]*\)|[^\s()<>\[\]|\"`])+", re.I)
RELATION_LABEL_RE = re.compile(r"\b(?:relation\w*|link|tie|kinship|parents?|spouses?)\b")
BASIS_LABEL_RE = re.compile(r"\b(?:basis|based|evidence|support\w*|sources?|notes?|rationale|remarks?|see|against|contra\w*)\b")
GRADE_RE = re.compile(r"(\*{1,3}|_{1,3}|`?)([\w-]+)\1")
# "Proven, act 42" and "Proven (p. 3)" in a tag. A doubt, another grade or a change leaves the tag open.
GRADE_REMARK_RE = re.compile(
    r"(?!.*(?:[?→]|->))"
    r"(\*{1,3}|_{1,3}|`?)([\w-]+)\1\s{0,3}([,;]\s{0,3}[^\s,;].*|\([^()]+\))", re.S)
REMARK_DOUBT_RE = re.compile(
    rf"\b(?:{'|'.join(sorted(GPS_STATUSES))}|not|never|no longer|nie|не|nicht|pas|was|were|if|unless|until|once|now|before|after"
    r"|old|former\w*|earlier|previous\w*|pending|maybe|perhaps|likely|almost|nearly)\b", re.I)
# "act 42 (not 43)" and "f. 5, now f. 7" correct the locator and leave the grade alone.
OTHER_LOCATOR_RE = re.compile(
    r"\b(?:not|nie|не|nicht|pas|was|now|old|former|formerly|previously|before|after)\s{1,3}(?:([^\W\d_]{1,9})\.?\s{0,3})?(?=[0-9])", re.I)
# A grade at the start of a table cell. A doubt or a second choice leaves it open.
CELL_GRADE_RE = re.compile(r"([\w-]+)(?![\w-])(?![\w`*-]*\s*(?:\(?\?|/|→|->|(?:or|to)\b))")
ID_SEPARATOR_RE = re.compile(r"\s*(?:[,;/&\s]|<br\s*/?>|\band\b)\s*", re.I)
KINSHIP_RE = re.compile(r"(?<![\w-])(parent|child|spouse)[\s_-]+of(?![\w-])", re.I)
# "P-0001 is the father of P-0002", with at most a name before the second ID.
CLOSE_KIN_RE = re.compile(
    r"[\s*_`)\],:;–—-]*(?:(?:is|was|as|the|a|an|probably|possibly|likely|presumed|alleged|biological|natural|legal|adoptive|eldest|oldest|youngest"
    r"|elder|younger|only|first|second)[\s*_`-]+)*(father|mother|son|daughter)[\s_-]+of(?![\w-])([^,;:)]*)", re.I)
CLOSE_KIN = {"father": "parent-of", "mother": "parent-of", "son": "child-of", "daughter": "child-of"}
PREPARED_PROMPT_RE = re.compile(r"[*_]{0,3}Prepared:[*_]{0,3}\s{0,3}\[YYYY-MM-DD\](?![\[(])")
REPORT_PROMPT_RE = re.compile(
    r"\[(?:Subject / Research Question|parent-of / spouse-of|Artifact ID or short citation, if available|"
    r"(?:Answer the family’s question|Say what you could verify|Explain any doubts|Name the next record|"
    r"Describe jurisdictions by event year|List each `independence_group`|List the relationship IDs|"
    r"Compare the accounts and plausible causes|Rank checks by value|Describe privacy cuts)"
    r"[^\[\]]*\.)\](?![\[(])"
)
STATUS_PROMPT_RE = re.compile(r"(?:^\*\*Status:\*\*\s*`?|^\*\*.+\*\*\s+)\[Status\]`?$")


BRACKET_GRADE_RE = re.compile(rf"{MARKS}\[\s{{0,3}}{MARKS}({'|'.join(sorted(VALID_STATUSES - {''}))}){MARKS}\s{{0,3}}\]{MARKS}(?![\[(:])", re.I)


TRANSLATED_THEN_ENGLISH_RE = re.compile(rf"[\s*_`]{{0,3}}([^\W\d_][^\d_()\[\]?→>|/]{{2,40}}?)[\s*_`]{{0,3}}\(\s{{0,3}}{GPS_GRADE}\s{{0,3}}\)[\s*_`.]{{0,4}}", re.I)


def english_grade(text: str) -> str:
    """Return the English grade of a status such as "Prawdopodobne (Probable)". Other text stays."""
    match = TRANSLATED_THEN_ENGLISH_RE.fullmatch(text) if "(" in text else None
    return match[2] if match and not (GPS_WORD_RE.search(match[1]) or REMARK_DOUBT_RE.search(match[1]) or EARLIER_GRADE_RE.search(match[1])) else text


def unbracketed(text: str) -> str:
    """Return "[Probable]" at the start of a cell or a status as a plain grade."""
    match = BRACKET_GRADE_RE.match(text)
    return match[1] + text[match.end():] if match else text


def graded_remark(text: str) -> re.Match[str] | None:
    """Match a grade with a locator or a note after it, such as "Proven, act 42". A doubt about the grade gives None."""
    match = GRADE_REMARK_RE.fullmatch(text)
    if not match:
        return None
    rest = match[3]
    number = re.search("[0-9]", rest)

    def locator(m: re.Match[str]) -> str:
        word = (m[1] or "").casefold()
        return " " if number and number.start() < m.start() and (len(word) < 2 or word in LEVEL_WORDS) else m[0]

    return None if REMARK_DOUBT_RE.search(OTHER_LOCATOR_RE.sub(locator, rest)) else match


def _id_prefix(value: str) -> str:
    return value.rstrip("0123456789")


def _id_key(value: str) -> str:
    return value.translate(DASH_FOLD).casefold().translate(LOOKALIKE_FOLD)


def _cell_ids(cell: str, statuses: dict[str, str], resolve: Callable[[str], str]) -> list[str]:
    """Return the graded IDs of a table cell that holds only IDs, plain or linked. `resolve` reads odd spellings."""
    if cell in statuses:
        return [cell]

    def wikilink(match: re.Match[str]) -> str:
        target, _, alias = match[1].replace("\\|", "|").partition("|")
        target = re.split("[#/]", target)[-1].strip()
        return target if target in statuses else alias

    cell = re.sub(r"\[\[([^\[\]]*)\]\]", wikilink, cell)
    cell = re.sub(r"\[([^\[\]]*)\]\([^()]*\)", r"\1", cell)
    items = [item.strip("`*_") for item in ID_SEPARATOR_RE.split(re.sub(r"\s\([^()]*\)$", "", cell))]
    if not all(re.fullmatch(rf"[\w{DASHES}-]*\d", item) for item in items if item):
        return []
    return list(dict.fromkeys(filter(None, map(resolve, items))))


def _kinship(a: str, kind: str, b: str) -> tuple[str, str, str] | None:
    """Order both people so that two spellings of one relationship compare equal."""
    kind = label_key(kind)
    if kind == "child-of":
        return b, "parent-of", a
    if kind in {"spouse-of", "spouse"}:
        return min(a, b), "spouse-of", max(a, b)
    return (a, kind, b) if kind == "parent-of" else None


def _heading_mismatch(heading: str, relationships: dict[str, dict[str, str]], people: set[str]) -> str:
    """Compare a heading such as "R-0001: P-0001 parent-of P-0002" with its register row."""
    words = {m[0]: m for m in reversed(list(re.finditer(r"[\w-]+", heading)))}  # Keep the first of each.
    rids = [word for word in words if word in relationships]
    pair = sorted((m for word, m in words.items() if word in people), key=lambda m: m.start())
    if len(rids) != 1 or len(pair) != 2:
        return ""
    rid, a, b = rids[0], pair[0][0], pair[1][0]
    kinds = list(KINSHIP_RE.finditer(heading, pair[0].end(), pair[1].start()))
    denied = re.search(r"\b(?:not|never)\b|n['’]t\b", heading[pair[0].end():pair[1].start()], re.I)
    close = None if kinds else CLOSE_KIN_RE.fullmatch(heading, pair[0].end(), pair[1].start())
    if close and re.search(r"\b(?:of|and)\b", close[2], re.I):
        return ""
    if len(kinds) != 1 and not close or denied or heading.rstrip("#*_ ").endswith("?"):
        return ""
    row = relationships[rid]
    stored = row.get("person_a_id", ""), row.get("relationship_type", ""), row.get("person_b_id", "")
    word = (close or kinds[0])[1].lower()
    expected, kind = _kinship(*stored), f"{word} of" if close else f"{word}-of"
    if not expected or not stored[0] or not stored[2] or _kinship(a, CLOSE_KIN.get(word, kind), b) == expected:
        return ""
    return f"{rid} is {f'{a} {kind} {b}'!r} in report, but {' '.join(stored)!r} in register"


CLAIM_LABEL_RE = re.compile(r"\b(?:claim|statement|fact|finding|conclusion)s?\b")
# After these words the ID is a source, and the row speaks of something else.
CITED_BEFORE_RE = re.compile(r"\b(?:see|cf|from|via|per|based on|basis|evidence|unlike|not|replaces|zob|por|siehe|vgl|см|див)\b[\W_]{0,6}$", re.I)


def row_subject(cell: str) -> str:
    """Return the first or the last word with a digit of a cell such as "R-0001: Jan → Ada" or "Jan → Ada (R-0001)"."""
    cell = cell[:500]
    words = [word.strip("_") for word in re.findall(rf"[\w{DASHES}-]+", cell)]
    if len(re.findall("→|->", cell)) > 1 or not words:
        return ""  # A path has more than one link.
    if re.search(r"\d", words[0]):
        return words[0]
    last = words[-1]
    return last if re.search(r"\d", last) and not CITED_BEFORE_RE.search(cell[:cell.rfind(last)][-40:]) else ""


PATH_WORD_RE = re.compile(r"\b(?:path|chain|ścieżk\w|łańcuch\w{0,2}|путь|цепочк\w|шлях|ланцюг|pfad|kette)\b", re.I)
PATH_JOIN_RE = re.compile(r"[\s*_`\]\[,;/&+→>|\u2010-\u2015-]*(?:\b(?:and|then|und|oraz|и|та)\b[\s*_`\[]*)?")


def path_links(heading: str, first: str, relationships: dict[str, dict[str, str]]) -> list[str]:
    """Return the links of a heading such as "Path: R-0001, R-0006", or nothing if it names fewer than two.

    Without the word path, take only IDs that stand side by side. "R-0001 (see R-0006)" is about one link.
    """
    if first not in relationships:
        return []
    found: list[str] = []
    end = 0
    named_path = PATH_WORD_RE.search(heading)
    for match in re.finditer(r"[\w-]+", re.sub(r"\([^()]*\)", lambda m: " " * len(m[0]), heading.translate(DASH_FOLD))):
        if match[0] in relationships:
            if found and not named_path and not PATH_JOIN_RE.fullmatch(heading, end, match.start()):
                break
            found.append(match[0])
            end = match.end()
    found = list(dict.fromkeys(found))
    return found if len(found) > 1 else []


@lru_cache(maxsize=16)
def _id_pattern(prefixes: tuple[str, ...]) -> re.Pattern[str]:
    return re.compile(rf"(?<![\w-])({'|'.join(map(re.escape, prefixes))})\d+(?!\w)")


def unknown_ids(
    text: str, known_ids: dict[str, set[str]], search_prefix: str = "", in_register: bool = False, wrapped: bool = True,
) -> list[tuple[str, int]]:
    """Return each ID that the registers lack with its first line, sorted by prefix. Skip archive and film numbers.

    In free text of a register (`in_register`), take a number after words such as "box" or "motorway" for no ID.
    Without `wrapped`, as in the text of a page, each line is a paragraph of its own.
    """
    if not text:
        return []
    prefixes = sorted(filter(None, known_ids))  # Bare numbers can also be years or page numbers.
    if not prefixes:
        return []
    pattern = _id_pattern(tuple(prefixes))
    if not pattern.search(text):
        return []
    missing: dict[str, dict[str, int]] = {}
    top_artifact = -1
    film, film_end = "", 0  # The last number in a list of films or immigration files.
    plain, counted, line_no = WEB_ADDRESS_RE.sub(" ", text) if "://" in text else text, 0, 1
    for match in pattern.finditer(plain):
        if match[0] in known_ids[match[1]] or match[0] in missing.get(match[1], ()):
            continue
        if FOND_BEFORE_RE.search(plain[max(0, match.start() - 40):match.start()]) or FOND_AFTER_RE.match(plain, match.end()):
            continue
        number = match[0][len(match[1]):]
        # A number such as C-0099 has the form of a register ID, and a grade makes a claim of C-9957.
        if number[0] != "0" and len(number) < 10 and not GRADE_AFTER_RE.match(plain, match.end()):
            before = plain[max(0, match.start() - 40):match.start()]
            if "\n" in before:  # A heading "Films" and a paragraph that ends in "film" say nothing about the next paragraph.
                tail = before.rpartition("\n")[2]
                line_end = match.start() - len(tail) - 1
                above = plain[plain.rfind("\n", 0, line_end) + 1:line_end].strip()
                if not wrapped or len(above) < 40 or above[0] in "#|" or re.match(r"\s*(?:[-*+#|]|\d{1,3}[.)])", tail):
                    before = tail
            if before.endswith("[") and plain.startswith("](", match.end()):
                before = before[:-1]
            is_film = not FILM_SENTENCE_RE.search(before) and CALL_NUMBER_BEFORE_RE.search(before)
            if is_film and match[1] == "A-":  # A film can be an artifact of the case, so "film A-7" stays an ID.
                if top_artifact < 0:
                    top_artifact = max((int(item[2:]) for item in known_ids["A-"] if item[2:].isdecimal() and len(item) < 12), default=0)
                is_film = int(number) > top_artifact + 1000
            if is_film or len(number) > 5 and FILE_NUMBER_BEFORE_RE.search(before):
                film, film_end = match[0] if MANY_FILMS_RE.search(before) else "", match.end()
                continue
            if film.startswith(match[1]) and len(film) == len(match[0]) and (join := NEXT_NUMBER_RE.fullmatch(plain, film_end, match.start())) and (
                    wrapped or "\n" not in join[0]):
                film, film_end = match[0], match.end()
                continue
        if in_register and OTHER_NUMBER_BEFORE_RE.search(plain[max(0, match.start() - 40):match.start()]):
            continue
        if (in_register or match[1] == search_prefix) and (CALL_NUMBER_BEFORE_RE.search(plain[max(0, match.start() - 40):match.start()])
                                          or re.match(r"[-/.]\d", plain[match.end():match.end() + 2])):
            continue
        line_no += plain.count("\n", counted, match.start())
        counted = match.start()
        missing.setdefault(match[1], {})[match[0]] = line_no
    return [(cited, missing[prefix][cited]) for prefix in sorted(missing) for cited in sorted(missing[prefix])]


CODE_BLOCK_RE = re.compile(r"^ {0,3}(```|~~~).*?^ {0,3}\1[^\n]*", re.M | re.S)
# "Next free IDs: C-0100, A-0034" names IDs that no row holds yet. "Next steps: check C-0099" and "Next: ask about C-0099" give a task.
NEXT_WORD_RE = re.compile(
    r"\b(?:next|следующ\w{2,3}|наступн\w{1,3}|następn\w{1,3}|kolejn\w{1,3}|nächste\w?|próxim[oa]s?|siguientes?|seguintes?|prochaine?s?|suivante?s?|prossim[oaie])\b", re.I)
FREE_WORD_RE = re.compile(
    r"\b(?:free|available|unused|(?:start|begin|continue)s?|свободн\w{2,3}|вільн\w{1,3}|woln[yae]\w{0,2}|freie?\w?|livres?|libres?|liber[oaie])\b", re.I)
ID_NOUN_RE = re.compile(r"\b(?:ids?|numbers?|identifiers?|numer\w{0,3}|номер\w{0,3}|número?s?|numéros?|numeri?o?|nummern?|kennung\w*)\b", re.I)
TASK_WORD_RE = re.compile(
    r"\b(?:steps?|actions?|tasks?|sessions?|to-?do|шаг\w{0,2}|задач\w{1,3}|действи\w{1,2}|крок\w{0,2}|завдан\w{1,3}|krok\w{0,2}|zadani\w{1,2}|działani\w{1,2}|schritt\w{0,2}|aufgaben?|passos?|tarefas?|pasos?|tareas?|étapes?|tâches?|pass[oi]|compit[oi])\b"
    r"|\bnext\W{0,3}:\W{0,3}(?!(?:free|claim|artifact|person|relationship|event|search)\b)[^\W\d_]{2}", re.I)
# After "Next: C-0096" these words name more IDs. Other words give a task.
NEXT_LIST_WORDS = set("and then or next claim artifact person relationship event search for the i oraz и und et y e".split())
NEXT_NUMBER_WORDS_RE = re.compile(rf"(?:{FREE_WORD_RE.pattern})\W+(?:\w+\W+){{0,2}}(?:{ID_NOUN_RE.pattern})|(?:{ID_NOUN_RE.pattern})\W+(?:\w+\W+)?(?:{FREE_WORD_RE.pattern})", re.I)
# "C-0003 was merged into C-0002 and deleted" explains why no row holds the ID. "The proof was removed from C-0098" does not.
GONE_WORD_RE = re.compile(
    r"\b(?:merged|deleted|removed|dropped|withdrawn|retired|renumbered|replaced|renamed|(?:not|never|no longer) (?:used|in use)|unused|skipped|reserved|usunię\w*|scalon\w*|połączon\w*|zastąpion\w*|pominię\w*|удал[её]н\w*"
    r"|объедин\w*|замен[её]н\w*|видален\w*|об.єднан\w*|замінен\w*|gelöscht\w*|entfernt\w*|zusammengef\w*|ersetzt\w*|supprim\w*|fusionn?\w*|remplac\w*|exclu[ií]d\w*|apagad\w*|eliminad\w*|removid\w*|fundid\w*"
    r"|substituíd\w*|borrad\w*|reemplazad\w*|eliminat\w*|unit[oaie]|sostituit\w*)\b", re.I)
GONE_AFTER_RE = re.compile(
    r"(?:[\s,:;()*_`-]{1,4}(?:[^\W\d_]{1,3}-?[0-9]{1,9}|was|were|is|are|has|have|had|been|an?|the|and|then|later|now|duplicate|double|copy|mistake|error|empty|to|into|of|with|został[aoy]?|jest|i|był[aoi]?|i|и|был[аои]?"
    r"|було|був|була|wurden?|ist|und|foi|foram|fue|fueron|été|a|est|sont|è|stat[oa]|e|y|et)(?![\w-])){0,10}[\s,:;()*_`-]{1,4}" + GONE_WORD_RE.pattern, re.I)


def names_next_ids(line: str) -> bool:
    """Say whether a line names the next free IDs."""
    if ID_NOUN_RE.search(line):
        return bool(NEXT_WORD_RE.search(line) or NEXT_NUMBER_WORDS_RE.search(line))
    if not (label := NEXT_WORD_RE.search(line)) or TASK_WORD_RE.search(line):
        return False
    first = re.compile(r"(?<![\w-])[^\W\d_]{1,3}-?[0-9]{1,9}(?![\w-])").search(line, label.end())
    return not first or bool(FREE_WORD_RE.search(line)) or all(word.casefold() in NEXT_LIST_WORDS for word in re.findall(r"(?<![\w-])[^\W\d_]+(?![\w-])", line[first.end():]))


def lines_of_next_ids(lines: list[str]) -> set[int]:
    """Return the numbers of the lines that name the next free IDs, also below such a heading, a table header or a line before a list."""
    found = set()
    section = opened = False
    before = ""
    for number, line in enumerate(lines):
        shown = line.strip()
        here = names_next_ids(line)
        if shown.startswith("#"):
            section, opened = here and bool(ID_NOUN_RE.search(line)), False
        elif shown.startswith("|"):
            if not before.startswith("|"):
                opened = here and bool(ID_NOUN_RE.search(line))
        elif shown and not re.match(r"[-*+]\s|\d{1,3}[.)]\s", shown):
            opened = here and shown.rstrip("*_ ").endswith(":")
        if here or section or opened:
            found.add(number)
        before = shown
    return found


def without_code(text: str) -> str:
    """Return a Markdown text with blank lines in place of its code and comments."""
    def blank(part: str) -> str:
        return "\n" * part.count("\n")

    if "```" in text or "~~~" in text:
        text = CODE_BLOCK_RE.sub(lambda m: blank(m[0]), text)
    kept, at = [], 0
    while (start := text.find("<!--", at)) >= 0 and (end := text.find("-->", start)) >= 0:
        kept += text[at:start], blank(text[start:end])
        at = end + 3
    return "".join(kept) + text[at:]


# A sentence with such a word can tell an old grade, a goal or a question.
NOT_NOW_RE = re.compile(
    r"\b(?:until|before|old|previous\w*|former\w*|earlier|history|changed?|fell|raised?|lowered|downgraded|upgraded|from\W{1,4}(?:proven|probable|possible|unresolved|disproven)|to (?:reach|make|be)|if|when|once|could|would|may|might|not|never|goal|aim"
    r"|poprzedni\w*|wcześniej\w*|dawn(?:iej|y)|прежн\w*|раньше|ранее|попередн\w*|раніше|früher\w*|vorher\w*|bisher\w*|ancien\w*|avant|antes|anterior\w*|prima)\b|→|->", re.I)
# "C-1 was Proven" tells an old grade. "Jan was born in 1870 [C-1: Proven]" does not.
WAS_RE = re.compile(r"\b(?:was|were|had|było?|był[ay]?|был[аои]?|бу(?:в|ла|ло|ли)|war|était|era|foi|estava|fue)\b", re.I)
WAS_GRADE_RE = re.compile(rf"(?:{WAS_RE.pattern})\W{{0,4}}(?:\w{{1,8}}\W{{1,4}}){{0,2}}(?:{'|'.join(sorted(GPS_STATUSES))})|(?<![\w-])[A-Z]-[0-9]+\W{{1,4}}(?:{WAS_RE.pattern})", re.I)
# A heading or a label with such a word stands over old grades or open questions.
PAST_LABEL_RE = re.compile(
    r"\b(?:past|outdated|superseded|obsolete|archived?|log|sessions?|questions?|open|doubt\w*|antig\w*|passad\w*|histór\w*|dawne|stare|poprzed\w*|minion\w*|precedent\w*|précédent\w*|passat\w*|passé\w*|pasad\w*|previ[oa]s?|prévi[oa]s?|vecchi\w*|velh[oa]s?|viej[oa]s?|prior|last|legacy|alte[rns]?|vorherig\w*|vergangen\w*|vorig\w*|eerdere|oude|předchoz\w*|dřívější\w*|предыдущ\w*|прошл\w*|минул\w*|histori\w*|истори\w*|історі\w*|старые|старі)\b|\?", re.I)
WORK_YEAR_RE = re.compile(r"(?<![0-9])20[0-9]{2}(?![0-9])")


def tells_past(label: str) -> bool:
    label = re.sub(r"\bfamily history\b", "", label, flags=re.I)
    return any(pattern.search(label) for pattern in (OLD_LIST_RE, NOT_NOW_RE, WAS_RE, PAST_LABEL_RE))


def not_now(said: str) -> bool:
    return bool(NOT_NOW_RE.search(said)) or bool(WAS_RE.search(said)) and (not CLAIM_TAG_RE.search(said) or bool(WAS_GRADE_RE.search(said)))


def state_grades(text: str, statuses: dict[str, str]) -> list[str]:
    """Name in one note the grades in research-state.md that differ from the registers.

    A dated line tells history. Under "Resume Point" it does so only if the sheet has a later date.
    """
    lines = without_code(text).splitlines()
    folded = "\n".join(lines).casefold()
    grades = [grade for grade in GPS_STATUSES if grade in folded]
    if not grades:
        return []
    if "20" in folded:
        plain = [re.sub(r"(?<![\w-])[A-Z]-[0-9]+(?![\w-])", "", line) if "20" in line else "" for line in lines]  # C-2001 is no year.
        dated = [bool(line) and bool(WORK_YEAR_RE.search(line)) for line in plain]
        days = {n: max((day for match in FIND_DATE_RE.finditer(plain[n]) for day in full_dates(match[0]) if day[0] >= 2000), default=None) for n, found in enumerate(dated) if found}
    else:
        dated, days = [False] * len(lines), {}
    last = max(filter(None, days.values()), default=None)
    # Most lines of a long sheet give no grade. Keep the others with their neighbors, headings, labels and tables.
    kept = {n for n, line in enumerate(lines) if line and (line[0] in "#|" or line[-1] in ":*_" and line.endswith((":", ":**", ":*", ":__")))}
    for grade in grades:
        n, last_at, at = 0, 0, folded.find(grade)
        while at >= 0:
            n += folded.count("\n", last_at, at)
            kept.update(range(max(0, n - 2), min(len(lines), n + 3)))
            last_at, at = at, folded.find("\n", at)
            at = folded.find(grade, at) if at >= 0 else -1
    resume, old, label = False, {}, False
    shown: list[str] = []
    numbers: list[int] = []
    before = ""
    for n in sorted(kept):
        line = lines[n]
        if numbers and numbers[-1] != n:
            shown.append("")
            numbers.append(n)
        if level := re.match(r"#{1,6}(?=\s)", line):
            resume = bool(re.search(r"\bresume\b", line, re.I))
            old = {depth: value for depth, value in old.items() if depth < len(level[0])} | {len(level[0]): tells_past(line) or not resume and dated[n]}
            label = False
        elif line.startswith("|"):
            if not before.startswith("|"):
                label = label or tells_past(line)
        elif line.rstrip("*_ ").endswith(":"):
            label = tells_past(line)
        elif line.strip() and n and not lines[n - 1].strip() and not re.match(r"\s*(?:[-*+]|\d{1,3}[.)])\s", line):
            label = False
        if line.strip():
            before = line
        if label or any(old.values()) or (days.get(n) and days[n] < last if resume else dated[n]):
            line = ""
        elif not_now(line):
            line = " ".join("" if not_now(part) else part for part in re.split(r"(?<=[.!?])\s+", line))
        shown.append(line)
        numbers.append(n + 1)
    found: dict[str, str] = {}
    for error in audit_markdown_report("\n".join(shown), {}, {item: status for item, status in statuses.items() if status})[0]:
        if (match := re.match(r"final-report\.md:(\d+): (\S+) is '([\w-]+)' in report, but '([\w-]+)' in register$", error)) and match[2] in shown[int(match[1]) - 1].translate(DASH_FOLD):
            found.setdefault(match[2], f"{match[2]} is {match[3].capitalize()} on line {numbers[int(match[1]) - 1]}, but {match[4].capitalize()} in the register")
    said = [*found.values()][:5]
    return [f"research-state.md: {', and '.join(said)}{f', and {len(found) - 5} more' if len(found) > 5 else ''}. "
            f"Correct the grade{'s' if len(found) > 1 else ''} in the sheet, before a new session starts from this file."] if found else []


STATE_LABEL_RE = re.compile(r"(?:state|status|estado|estatuto|situação|stan|статус|состояние|стан|stand)\b")
WAITING_RE = re.compile(r"(?<!\bas )(?<!\bwie )(?<!\bjak )(?<!\bкак )(?<!\bяк )(?<!\bcomo )(?<!\bcome )(?<!\bcomme )(?:approv|plan(?=\w)|aprov|autoriz|zatwierdz|zaakcept|одобр|утвержд|заплан|схвал|genehmig|geplant)", re.I)
# "refused, then approved" gives a second state. "saved as the user approved" gives one.
NEXT_STATE_RE = re.compile(r"[,;:./→>|]|\s[–—-]\s|\b(?:then|now|but|and|again|later|potem|teraz|ale|затем|потом|теперь|но|потім|тепер|але|dann|jetzt|aber|depois|agora|mas|luego|ahora)\b", re.I)
TIME_LABEL_RE = re.compile(r"(?:time|date|when|data|hora|czas|kiedy|дата|время|час|datum|zeit)\b")
# A change in another state still waits, unless its row has a time.
CLOSED_STATE_RE = re.compile(
    r"(?<!\w)(?<!\bnot )(?<!\byet )(?<!\bbe )(?<!\bnie )(?<!\bне )(?<!\bnão )(?<!\bnicht )(?:refus|declin|reject|drop|cancel|withdr|revert|saved|done|applied|read\b|recus|rejeit|cancel|guardad|gravad|feit|lid|relid|descart|rechaz|odrzuc|odmow|zapisan|cofnię|anulow|odczyt"
    r"|отказ|отклон|отмен|сохран|сделан|прочит|відмов|відхил|скасов|збереж|зроблен|abgelehnt|verworfen|gespeichert|erledigt|geprüft|storniert)", re.I)


def online_change_warnings(text: str, statuses: dict[str, str], behind: dict[str, list[str]] | None = None) -> list[str]:
    """Question each row of online-changes.md that waits for a change, unless each claim and link that it names is Proven or Probable. `behind` gives the claims of a link."""
    header: list[str] = []
    found: dict[str, list[int]] = {}
    lines = without_code(text).splitlines() if "|" in text else []
    prefixes = {"C-", "R-", *map(_id_prefix, statuses)}
    for number, line in enumerate(lines, 1):
        if "|" not in line:
            header = []
            continue
        cells = [cell.strip(" *_`") for cell in re.split(r"(?<!\\)\|", line.strip().removeprefix("|").removesuffix("|"))]
        if number < len(lines) and "|" in lines[number] and re.fullmatch(r"[\s|:-]*-[\s|:-]*", lines[number]):
            header = [cell.casefold() for cell in cells]
            continue
        at, when = (next((i for i, label in enumerate(header) if pattern.match(label) and i < len(cells)), None) for pattern in (STATE_LABEL_RE, TIME_LABEL_RE))
        if at is None:
            continue
        # The last word of the cell counts: "refused, then approved" waits. In "saved (approved 9 Nov)" the brackets tell the past.
        for state in (re.sub(r"\([^()]*\)", " ", cells[at]), cells[at]):
            closed = max((match.end() for match in CLOSED_STATE_RE.finditer(state)), default=0)
            following = NEXT_STATE_RE.search(state, closed) if closed else None
            waiting = max((match.end() for match in WAITING_RE.finditer(state) if match.start() < closed or not closed or following and following.start() < match.start()), default=0)
            if closed or waiting:
                break
        if closed > waiting or not waiting and when is not None and re.search("[0-9]", cells[when]):
            continue
        named = [item for item in dict.fromkeys(re.findall(r"[\w-]+", line.translate(DASH_FOLD))) if item in statuses or ROW_ID_RE.fullmatch(item) and _id_prefix(item) in prefixes]
        for item in dict.fromkeys([*named, *(cid for rid in named for cid in (behind or {}).get(rid, ()))]):
            if statuses.get(item, "").casefold() not in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES:
                found.setdefault(item, []).append(number)
    warnings = []
    for item, rows in found.items():
        several = len(rows) > 1
        where = f"lines {', '.join(map(str, rows[:-1]))} and {rows[-1]} wait for changes" if several else f"line {rows[0]} waits for a change"
        grade = statuses.get(item, "")
        warnings.append(f"online-changes.md: {where} in the online tree, but "
                        + (f"the grade of {item} in the register is {grade.capitalize()}. " if grade and grade.casefold() in GPS_STATUSES | VALID_STATUSES else f"the registers give no grade for {item} that the audit can read. ")
                        + f"Do not make {'these changes' if several else 'this change'}. Set the row{'s' if several else ''} back to planned and ask the user again, or drop {'them' if several else 'it'}.")
    return warnings


def state_notes(text: str, known_ids: dict[str, set[str]], search_prefix: str, spans: dict[str, tuple[int, int]] | None = None) -> list[str]:
    """Name the unknown IDs and the marks of an AI chat in research-state.md. Skip code and comments."""
    text = without_code(text)
    lines = text.split("\n")
    if spans := spans or {}:
        number_re = re.compile(rf"(?<![\w-])({'|'.join(map(re.escape, spans))})([0-9]{{1,9}})(?![\w-])")
        upcoming = lines_of_next_ids(lines) if NEXT_WORD_RE.search(text) or FREE_WORD_RE.search(text) else ()

        def without_new(line: str) -> str:
            return number_re.sub(lambda m: "" if int(m[2]) > spans[m[1]][1] else m[0], line)

        shown = [without_new(line) if number in upcoming else line for number, line in enumerate(lines)]
        if GONE_WORD_RE.search(text):
            shown = [number_re.sub(lambda m: "" if GONE_AFTER_RE.match(line, m.end()) else m[0], line) if GONE_WORD_RE.search(line) else line for line in shown]
        text = "\n".join(shown)
    unknown = []
    for cited, line in unknown_ids(text, known_ids, search_prefix, in_register=True):
        number = cited[len(_id_prefix(cited)):]
        shortest, highest = spans.get(_id_prefix(cited), (99, 0))
        if len(number) < 10 and (number[0] == "0" or len(number) >= shortest) and int(number) <= highest + 1000 and (
                # "A-4 paper" and "C-14 dating" look like the IDs of a case with C-1.
                number[0] == "0" or shortest > 2 or int(number) <= highest):
            unknown.append(f"{cited} (line {line})")
    found = [f"research-state.md: {first_five(unknown)} stand{'s' if len(unknown) == 1 else ''} in no register. "
             "Correct the ID or add its row, before a new session starts from this file."] if unknown else []
    if pattern := chat_mark_pattern(text.encode("utf-8", "replace")):
        marks = [f"line {n} (kind {kinds})" for n, line in enumerate(lines, 1) if (kinds := " and ".join(dict.fromkeys(
            next((kind for sign, kind in CHAT_MARK_KINDS if sign in mark[0]), "other") for mark in pattern.finditer(line))))]
        if marks:
            found.append(f"research-state.md: an AI chat left citation marks that nobody can open outside that chat: {first_five(marks)}. "
                         "Put the source that you saw there, or remove the statement.")
    return found


def tag_pairs(tag: re.Match[str]) -> list[tuple[str, str]]:
    """Return the IDs and the grade of each part of a tag such as [C-0001: Proven; C-0002: Possible]."""
    ids, start, pairs = tag[1], 0, []
    for part in NEXT_PAIR_RE.finditer(tag[2]) if ":" in tag[2] else ():
        pairs.append((ids, tag[2][start:part.start()]))
        ids, start = part[1], part.end()
    return [*pairs, (ids, tag[2][start:])]


def graded_words(text: str) -> set[str]:
    """Return the words that stand with a grade in one tag, such as C-0009 in [C-0009: Proven]."""
    found = {word for m in INLINE_STATUS_RE.finditer(text) for ids, grade in tag_pairs(m) if grade.strip("*_` ").casefold() in GPS_STATUSES
             for word in re.split(TAG_JOIN, ids)}
    found |= {word.strip("*_`") for m in PAIR_TAG_RE.finditer(text) if len(pairs := tag_pairs(m)) > 1 for ids, grade in pairs
              if grade.strip("*_` ").casefold() in GPS_STATUSES for word in re.split(TAG_JOIN, ids)}
    found |= {word.strip("*_`") for m in BRACKET_STATUS_RE.finditer(text) if m[3].strip("*_`").casefold() in GPS_STATUSES
              for word in re.split(TAG_JOIN, m[1])}
    return found | {m[1] for m in ID_GRADE_RE.finditer(text)}


def is_goal(before: str, after: str, field: bool, id_first: bool = False) -> bool:
    """Say whether the words beside a grade name it as a goal. If that is in doubt, the grade counts as a statement."""
    before, after = CLAUSE_END_RE.split(before[-600:])[-1], CLAUSE_END_RE.split(after[:600], maxsplit=1)[0]
    if not id_first and SHORT_OF_RE.search(before):
        return True
    if STATED_RE.search(before) or STATED_RE.search(after):
        return False
    if field and (FIELD_NEED_RE.match(after) or FIELD_GIVES_RE.search(before)):
        return True
    return not id_first and bool(WANTED_GRADE_RE.search(before) or GOAL_GRADE_RE.search(before) and GOAL_NEED_RE.match(after)
                                 or not before.strip("*_`>- ") and WOULD_NEED_RE.match(after))


def audit_markdown_report(
    text: str,
    known_ids: dict[str, set[str]],
    statuses: dict[str, str],
    warnings: list[str] | None = None,
    relationships: dict[str, dict[str, str]] | None = None,
    people: set[str] | None = None,
    locate_missing: bool = False,
    search_prefix: str = "",
) -> tuple[list[str], dict[str, int]]:
    """Find unfinished template prompts and verify IDs and statuses against registers.

    Append odd ID spellings to `warnings` when the caller supplies a list.
    Compare kinship headings when the caller supplies `relationships` and `people`.
    Give the first line of each unknown ID when `locate_missing` is set.
    Skip film numbers and shelfmarks that begin like `search_prefix`.
    """
    report_errors: list[str] = []
    for cited, number in unknown_ids(text, known_ids, search_prefix):
        place = f"final-report.md:{number}" if locate_missing else "final-report.md"
        report_errors.append(f"{place}: cites {cited}, which does not exist in registers")

    valid_lower = VALID_STATUSES - {""}
    by_key: dict[str, list[str]] = {}
    odd_ids: set[str] = set()
    section_id = section_heading = ""
    section_checked = False
    path_ids: list[str] = []
    other_item = False
    table_columns = None
    old_columns: set[int] = set()
    in_table = False
    event_column: int | None = None
    grade_column: int | None = None
    named_column: int | None = None
    ties_only = False
    basis_columns: set[int] = set()

    def grade_help(item: str, value: str) -> tuple[str, str]:
        """Return the word, if it is a known translation of a grade, and what to write. Other text can be private."""
        grade = statuses[item] if statuses[item].casefold() in GPS_STATUSES else "Probable"
        return (f" {value!r}" if TRANSLATED_GRADE_RE.fullmatch(value) else "",
                f". The audit reads Proven, Probable, Possible, Unresolved and Disproven, also in brackets after a translation. "
                f"Write the English grade here, such as {grade}, or put a tag such as [{item}: {grade}] beside the translation")

    def register_id(item: str) -> str:
        """Return the graded register ID that the report means, or an empty text."""
        if item in statuses:
            return item
        if not by_key:
            for known in statuses:
                by_key.setdefault(_id_key(known), []).append(known)
        candidates = by_key.get(_id_key(item), [])
        if len(candidates) != 1:
            return ""
        if warnings is not None and item not in odd_ids:
            warnings.append(
                f"final-report.md:{line_no}: {item} looks like {candidates[0]} with another dash, "
                "letter or case. Copy the register ID."
            )
        odd_ids.add(item)
        return candidates[0]

    def spelled_id(item: str) -> str:
        """Resolve a word outside a tag. Without a digit it can be an ordinary word."""
        return item if item in statuses else register_id(item) if re.search(r"\d", item) else ""

    def ids_in(part: str) -> list[str]:
        """Return the graded IDs in running text, also those with a typographic dash."""
        found: list[str] = []
        for match in ID_WORD_RE.finditer(part):
            fond = match[0] not in statuses and FOND_BEFORE_RE.search(part[max(0, match.start() - 40):match.start()])
            if item := "" if fond else spelled_id(match[0]):
                found.append(item)
            else:
                found.extend(word for word in re.findall(r"[\w-]+", match[0]) if word in statuses)
        return found

    def compare(item: str, shown: str) -> None:
        if shown.casefold() != statuses[item].casefold() and statuses[item].casefold() in VALID_STATUSES:
            message = (
                f"final-report.md:{line_no}: {item} is {shown or '(blank)'!r} in report, "
                f"but {statuses[item] or '(blank)'!r} in register"
            )
            if message not in report_errors[line_start:]:  # Two patterns can read one grade.
                report_errors.append(message)

    def text_after(marker: re.Match[str]) -> str:
        """Return the rest of the line and the next line, because a sentence can go on there."""
        return stripped[marker.end():] + (f" {lines[line_no]}" if line_no < len(lines) else "")

    def compare_path(shown: str) -> None:
        """Take the weakest link as the ceiling. Only a disproven link makes the path Disproven."""
        ranks = {item: LINK_RANK.get(statuses[item].casefold(), 0) for item in path_ids if statuses[item].casefold() in VALID_STATUSES}
        if not ranks:
            return
        weakest = min(ranks, key=ranks.__getitem__)
        rank = LINK_RANK[shown.casefold()]
        # A link whose grade the audit cannot read can be weaker, but no stronger than the weakest of the others helps.
        if rank > ranks[weakest] or rank < 0 <= ranks[weakest] and len(ranks) == len(path_ids):
            report_errors.append(f"final-report.md:{line_no}: the path is {shown!r} in report, but its weakest link {weakest} is "
                                 f"{statuses[weakest] or '(blank)'!r} in register")

    def compare_all(ids: str, shown: str) -> None:
        items = list(dict.fromkeys(filter(None, (spelled_id(i.strip("*_` ")) for i in re.split("[,;]", ids)))))
        if len({_id_prefix(item) for item in items}) < 2:  # In "Proven (R-1; C-1)" the claim can be the basis of the link.
            for item in items:
                compare(item, shown)

    def compare_group(entry: str) -> None:
        """Compare a list line or a table row that opens with an ID with the grade in the heading above."""
        if entry.startswith("|"):
            first, _, rest = entry[1:].partition("|")
            ids = first.strip() if re.fullmatch(MARKED_IDS, first.strip()) else ""
        elif not re.match(r"(?:>\s*)*(?:[-*+]|\d{1,3}[.)])\s", entry):
            return
        elif (item := LIST_ITEM_RE.match(entry)) and any(spelled_id(i.strip("*_` ")) for i in re.split("[,;]", item[1])):  # In "- Jan married", the word is no ID.
            ids, rest = item[1], entry[item.end():]
        elif (item := LAST_ID_RE.search(entry[-120:]) or entry != stripped and LAST_LINK_RE.search(stripped[-400:]) and LAST_WORD_RE.search(entry[-120:])
              ) and len(set(ids_in(entry))) == 1:
            ids, rest = item[1], entry[:len(entry) - len(item[0])]
            if CITED_BEFORE_RE.search(rest[-40:]) or CONTRARY_RE.search(rest):  # The ID can be a source or the other side.
                return
        else:
            return
        # A grade in the line itself has its own check, or explains a change.
        if not ids or OWN_GRADE_RE.search(rest):
            return
        if grade_over.casefold() == "unresolved":  # Such a heading often stands over open questions. Only a proven claim contradicts it.
            ids = ";".join(i for i in re.split("[,;]", ids) if statuses.get(spelled_id(i.strip("*_` ")), "").casefold() in CORROBORATED_STATUSES)
        compare_all(ids, grade_over.capitalize())

    if "：" in text or "（" in text:
        text = WIDE_COLON_RE.sub(": ", WIDE_REMARK_RE.sub(r"(\1)", WIDE_TAG_RE.sub(r"[\1: \2]", text)))
    lines = text.splitlines()
    grade_over = ""  # The grade of a heading such as "## Proven", its level, and the headings above that speak of earlier grades.
    grade_level = 0
    old_levels: dict[int, bool] = {}
    fence = ""  # The marks that opened a block of code.
    fence_ends = {end[:3]: n for n, line in enumerate(lines, start=1) if (end := line.strip())[:3] in {"```", "~~~"} and not end.strip(end[0])}
    list_indent = 99  # The smallest indent of a list item under the last heading.
    old_list = [False, False]  # The last heading, and a line that introduces a list, speak of earlier grades.
    goal = ""  # The part of the field "What would raise or lower the status" that this line stands in.
    goal_line = False  # The label has no marks, as in an HTML report, where each line is a paragraph.
    for line_no, line in enumerate(lines, start=1):
        stripped = line.strip()
        line_start = len(report_errors)
        if "|" not in stripped or HEADING_RE.match(stripped):
            table_columns = event_column = grade_column = named_column = None
            old_columns = set()
            in_table = False
        if "hat would " in stripped and (field := GOAL_FIELD_RE.match(stripped)):
            goal, goal_line = "section" if field["head"] else "text" if field["rest"] else "next", not field["bold"]
        elif goal and (re.match(r"#{1,6}\s", stripped) or (field := BARE_LABEL_RE.match(stripped)) and not re.search(r"\d", field[1])):
            goal = ""
        elif goal == "next" and stripped:
            goal = "text"
        elif goal in {"text", "gap"}:  # After a blank line only a list goes on.
            goal = "gap" if not stripped else "text" if re.match(r"[-*+]\s|\d{1,3}[.)]\s", stripped) or goal == "text" and not goal_line else ""
        for prompt in REPORT_PROMPT_RE.findall(stripped):
            report_errors.append(f"final-report.md:{line_no}: unfilled template prompt {prompt}")
        if STATUS_PROMPT_RE.match(stripped):
            report_errors.append(f"final-report.md:{line_no}: unfilled template prompt [Status]")
        if PREPARED_PROMPT_RE.match(stripped):
            report_errors.append(f"final-report.md:{line_no}: unfilled template prompt [YYYY-MM-DD]")
        if stripped.startswith("<!-- Remove unused sections. Mark unknowns."):
            report_errors.append(f"final-report.md:{line_no}: remove the template instructions")
        wrapped = ""
        opening = max(stripped.rfind("["), stripped.rfind("("))
        if opening >= 0 and line_no < len(lines) and "|" not in stripped and not HEADING_RE.match(stripped) and (
                OPEN_TAG_RE.fullmatch(stripped, opening + 1)):
            following = re.sub(r"^(?:>\s*)+", "", lines[line_no].strip())
            if following and not following.startswith("|") and not HEADING_RE.match(following):
                wrapped = f"{stripped[opening:]} {following}"
        opening = stripped.rfind("[")
        if opening < 0 or "]" in stripped[opening:]:
            opening = stripped.rfind("(") if ")" not in stripped[stripped.rfind("("):] else -1
        if opening >= 0 and not wrapped and ":" in stripped[opening:] and line_no < len(lines) and "|" not in stripped:
            following = re.sub(r"^(?:>\s*)+", "", lines[line_no].strip())
            tag = INLINE_STATUS_RE.match(f"{stripped[opening:]} {following}") or PAIR_TAG_RE.match(f"{stripped[opening:]} {following}")
            if tag and len(tag_pairs(tag)) > 1:  # "[C-0001: Proven;" continues on the next line.
                wrapped = tag.string
        for marker, ids, raw in ((m, *pair) for m in filter(None, (*INLINE_STATUS_RE.finditer(stripped), INLINE_STATUS_RE.match(wrapped))) for pair in tag_pairs(m)):
            items = re.split(TAG_JOIN, ids)
            grade = GRADE_RE.fullmatch(raw.strip()) or graded_remark(raw.strip())
            status = grade.group(2) if grade else ""
            if status.casefold() not in valid_lower:
                # Several IDs before a colon can also introduce a remark.
                if len(items) > 1 or not (item := register_id(items[0])):
                    continue
                if marker.string.startswith("(", marker.end()) and len(raw.split()) > 1:
                    continue
                report_errors.append(f"final-report.md:{line_no}: {item} has an unrecognized inline status")
                continue
            for item in dict.fromkeys(filter(None, map(register_id, items))):
                compare(item, status)
        for marker in filter(None, (*PAIR_TAG_RE.finditer(stripped), PAIR_TAG_RE.match(wrapped))) if ":" in stripped else ():
            if len(pairs := tag_pairs(marker)) < 2:
                continue
            at = marker.start() if marker.string is stripped else stripped.rfind(wrapped[0])
            near = stripped[max(0, at - 40):at]
            if len(near) < 40 and line_no > 1 and not HEADING_RE.match(lines[line_no - 2]):
                near = f"{lines[line_no - 2].strip()[-40:]} {near}"  # A sentence can start on the line above.
            if EARLIER_GRADE_RE.search(near) or DENIED_RE.search(near) or OPEN_GRADE_RE.search(near) and not near.rstrip("*_` ").endswith(":"):
                continue
            for ids, raw in pairs:
                if (grade := GRADE_RE.fullmatch(raw.strip()) or graded_remark(raw.strip())) and grade[2].casefold() in GPS_STATUSES:
                    for item in dict.fromkeys(filter(None, (spelled_id(i.strip("*_`")) for i in re.split(TAG_JOIN, ids)))):
                        compare(item, grade[2])
        for marker in filter(None, (*BRACKET_STATUS_RE.finditer(stripped), BRACKET_STATUS_RE.match(wrapped))):
            status = marker[3].strip("*_`")
            # After a comma or dash, "corroborated" can describe the evidence.
            if status.casefold() in (valid_lower if marker[2] == ":" else GPS_STATUSES):
                items = [item.strip("*_`") for item in re.split(TAG_JOIN, marker[1])]
                for item in dict.fromkeys(filter(None, map(register_id, items))):
                    compare(item, status)
        for marker in ID_GRADE_RE.finditer(stripped) if "(" in stripped else ():
            if (item := register_id(marker[1].strip("_"))) and not EARLIER_GRADE_RE.search(stripped[max(0, marker.start() - 40):marker.start()]):
                known = len(report_errors)
                compare(item, marker[2])
                if goal and len(report_errors) > known and is_goal(stripped[:marker.start()], text_after(marker), True, True):
                    del report_errors[known:]
        for marker in GRADE_FIRST_RE.finditer(stripped):
            if not EARLIER_GRADE_RE.search(stripped[max(0, marker.start() - 40):marker.start()]):
                compare_all(marker[2], marker[1])
        read_to = 0
        for marker in GRADE_THEN_ID_RE.finditer(stripped) if "(" in stripped and "|" not in stripped else ():
            before = stripped[read_to:marker.start()]
            if not read_to and line_no > 1 and not HEADING_RE.match(lines[line_no - 2]):
                before = f"{lines[line_no - 2]} {before}"  # A sentence can start on the line above.
            read_to, near = marker.end(), before[-40:]
            if section_id and section_id not in ids_in(marker[2]) and not HEADING_RE.match(stripped):
                continue  # The grade can belong to the item in the heading.
            if not (DENIED_RE.search(near) or EARLIER_GRADE_RE.search(near) or OPEN_GRADE_RE.search(near) or KINSHIP_RE.search(before)
                    or any(word in statuses for word in re.findall(r"[\w-]+", before))):
                known = len(report_errors)
                compare_all(marker[2], marker[1])
                if len(report_errors) > known and is_goal(before, text_after(marker), bool(goal)):
                    del report_errors[known:]
        fenced = bool(fence)
        if mark := re.match(r"```(?!.*`)|~~~", stripped):
            closes = stripped.strip(mark[0][0]) == ""
            if not fence and fence_ends.get(mark[0], 0) > line_no:  # Without an end, a fence would hide the rest of the report.
                fence, fenced = mark[0], True
            elif fence == mark[0] and closes:
                fence = ""
        if level := len(stripped) - len(stripped.lstrip("#")) if not fenced and re.match(r"#{1,6}\s", stripped) else 0:
            list_indent = 99
            old_levels = {n: old for n, old in old_levels.items() if n < level} | {level: bool(OLD_LIST_RE.search(stripped))}
            if (own := GRADE_HEADING_RE.fullmatch(stripped)) and not any(old_levels.values()):
                grade_over, grade_level = own[2], level
            elif level <= grade_level:
                grade_over = ""
        entry = LINKED_ID_RE.sub(lambda m: m[1] or m[2], stripped) if "[" in stripped else stripped
        marker = LIST_GRADE_RE.match(entry) if "|" not in entry and not fenced else None
        plain_line = not re.match(r"[-*+]\s|\d{1,3}[.)]\s", stripped)
        if marker and plain_line and entry == stripped and entry[:1] not in ">[" and line_no > 1:
            # An editor can wrap a sentence before the ID.
            above = lines[line_no - 2].strip()
            if above and not re.search(r"[.:!?|>]\W*$", above) and not re.match(r"#|>|[-*+]\s", above) and not LIST_GRADE_RE.match(above):
                marker = None
        if grade_over and not level and not marker and not old_list[1] and not fenced and not any(old_levels.values()):
            indent = len(line.expandtabs(4)) - len(line.expandtabs(4).lstrip())
            if not plain_line:
                list_indent = min(list_indent, indent)
            if indent <= min(list_indent, 3):  # A deeper item can hold the basis of the item above.
                compare_group(entry)
        if HEADING_RE.match(stripped):
            old_list = [bool(OLD_LIST_RE.search(stripped)), False]
        elif stripped and plain_line and not marker:
            old_list[1] = (stripped.rstrip("*_` ").endswith(":") or bool(re.match(r">\s{0,3}\[!", stripped))) and bool(OLD_LIST_RE.search(stripped))
        elif not any(old_list) and marker:
            rest = entry[marker.end():]
            other = next((m for m in GPS_WORD_RE.finditer(rest) if not DENIED_RE.search(rest[max(0, m.start() - 40):m.start()])), None)
            # "Proven, now Probable" and "Proven (old grade)" show a change.
            if not re.match(r"\s*\([^():]{0,60}\b(?:old|previous|former|earlier)\b[^():]{0,60}\)", rest) and (
                    not other or any(word in statuses for word in re.findall(r"[\w-]+", rest[:other.start()]))):
                compare_all(marker[1], marker[2] or marker[3])
        if HEADING_RE.match(stripped):
            heading_ids = ids_in(stripped)
            section_id = heading_ids[0] if heading_ids else ""
            section_heading = stripped.translate(DASH_FOLD)
            path_ids = path_links(stripped, section_id, relationships or {})
            section_checked = other_item = False
            grade = HEADING_GRADE_RE.search(stripped.rstrip("#*_` "))
            if grade and len(set(heading_ids)) == 1 and not OLD_GRADE_RE.search(stripped):
                compare(section_id, grade[1] or grade[2])
            if relationships and people and (mismatch := _heading_mismatch(stripped, relationships, people)):
                report_errors.append(f"final-report.md:{line_no}: {mismatch}")
            continue
        if "|" in stripped:
            cells = [c.strip().strip("`*_ ") for c in re.split(r"(?<!\\)\|", stripped.removeprefix("|").removesuffix("|"))]
            if "[" in stripped:
                cells = [unbracketed(c) for c in cells]
            labels = [c.casefold().replace("_", " ") for c in cells]
            ids = [i for i, label in enumerate(labels) if label in {"id", "claim id", "relationship id"}]
            if len(ids) == 1:
                graded = sorted((label not in {"status", "current status"}, i) for i, label in enumerate(labels)
                                if re.fullmatch(STATUS_LABEL, label))
                old = {i for i, label in enumerate(labels) if OLD_GRADE_RE.fullmatch(label)}
                if "status" in labels:
                    table_columns = ids[0], labels.index("status"), True
                elif graded:
                    table_columns = ids[0], graded[0][1], False
                if graded or old:
                    old_columns = old
                    continue
            if not in_table and not table_columns:
                # Here the ID can stand in any cell. A tie can rest on a claim with another grade.
                grade_column = None if ids or RELATION_LABEL_RE.search(labels[0]) else next(
                    (i for i, label in enumerate(labels) if re.fullmatch(STATUS_LABEL, label)), None)
                statuses_at = [i for i, label in enumerate(labels) if re.fullmatch(STATUS_LABEL, label)]
                ties_only = bool(RELATION_LABEL_RE.search(labels[0]))
                named_column = statuses_at[0] if len(statuses_at) == 1 and (ties_only or CLAIM_LABEL_RE.search(labels[0])) else None
                basis_columns = {i for i, label in enumerate(labels) if BASIS_LABEL_RE.search(label)}
                event_column = next((i for i, label in enumerate(labels) if re.search(r"\bstatus\b|\bстатус\b", label) and not (
                    re.fullmatch(STATUS_LABEL, label) or OLD_GRADE_RE.search(label) or OTHER_STATUS_RE.search(label))), None)
            in_table = True
            if table_columns:
                id_col, status_col, exact = table_columns
                actual = english_grade(cells[status_col]) if status_col < len(cells) else ""
                row_ids = _cell_ids(cells[id_col], statuses, spelled_id) if id_col < len(cells) else []
                tag = INLINE_STATUS_RE.fullmatch(actual)
                pairs = tag_pairs(paired) if (paired := tag or PAIR_TAG_RE.fullmatch(actual)) else []
                if len(pairs) > 1 and (tag or all(raw.strip("*_` ").casefold() in GPS_STATUSES for _, raw in pairs)) and (
                        set(row_ids) <= {spelled_id(item.strip("*_`")) for ids, _ in pairs for item in re.split(TAG_JOIN, ids)}):
                    row_ids = []  # The search for tags above compared each pair.
                if tag and row_ids and set(row_ids) <= {spelled_id(item) for item in re.split(TAG_JOIN, tag[1])}:
                    actual = tag[2].strip("*_` ")
                grade = CELL_GRADE_RE.match(actual)
                shown = grade[1].strip("_-") if grade else ""
            # A looser header can stand over other words. Compare only its grades.
            if table_columns and (exact or shown.casefold() in valid_lower):
                # A list such as "Probable, Unresolved" gives each claim a grade. A remark such as "was Probable" does not.
                words = {w.casefold() for w in re.findall(r"[\w-]+", re.sub(r"\([^()]*\)|<br\s*/?>", " ", actual, flags=re.I)) if w not in statuses}
                listed = words if len(row_ids) > 1 and words <= {*valid_lower, "both", "all", "each", "and"} else set()
                for row_id in row_ids:
                    expected = statuses[row_id].casefold()
                    if actual.casefold() == expected or (expected and expected in listed):
                        continue
                    if not actual or shown.casefold() in valid_lower:
                        compare(row_id, shown)
                    else:
                        quoted, advice = grade_help(row_id, actual)
                        report_errors.append(
                            f"final-report.md:{line_no}: {row_id} has an unrecognized table status{quoted}, "
                            f"but {statuses[row_id] or '(blank)'!r} in register{advice}."
                        )
                continue
            if grade_column is not None and grade_column < len(cells) and not _cell_ids(cells[0], statuses, spelled_id):
                grade = CELL_GRADE_RE.match(english_grade(cells[grade_column]))
                shown = grade[1].strip("_-") if grade else ""
                if shown.casefold() in GPS_STATUSES and len(row_ids := set(ids_in(stripped))) == 1 and any(
                        _cell_ids(cell, statuses, spelled_id) for i, cell in enumerate(cells) if i not in basis_columns):
                    compare(row_ids.pop(), shown)
            if named_column is not None and named_column < len(cells) and (grade := CELL_GRADE_RE.match(english_grade(cells[named_column]))):
                shown = grade[1].strip("_-")
                if (shown.casefold() in GPS_STATUSES and not _cell_ids(cells[0], statuses, spelled_id) and (item := row_subject(cells[0]))
                        and {spelled_id(item)} == set(ids_in(stripped)) and (not ties_only or spelled_id(item) in (relationships or {}))):
                    compare(spelled_id(item), shown)
            if event_column is not None and event_column < len(cells):
                cell = cells[event_column]
                grade = EVENT_GRADE_RE.search(cell)
                if grade and len(GPS_WORD_RE.findall(cell)) == 1 and len(row_ids := set(ids_in(stripped))) == 1:
                    before = cell[:grade.start(1)]
                    remark = grade[1].islower() and re.match(r"[*_`]*\s*[,;.]", cell[grade.end(1):])  # "possible, see C-0001"
                    if not remark and not DENIED_RE.search(before) and not EARLIER_GRADE_RE.search(before[-40:]):
                        compare(row_ids.pop(), grade[1])
            if stripped.startswith("|"):
                row_statuses = [c for i, c in enumerate(cells) if i and i not in old_columns and c.casefold() in valid_lower]
                row_ids = _cell_ids(cells[0], statuses, spelled_id) if row_statuses else []
                if row_ids and row_ids != [spelled_id(cells[0])] and any(c in statuses for c in cells[1:]):
                    continue  # The grade can belong to the item in the other cell.
                for row_id in row_ids:
                    if statuses[row_id].casefold() not in {s.casefold() for s in row_statuses}:
                        compare(row_id, row_statuses[0])
                continue
        if not section_id:
            continue
        m = re.match(r"^(?:\*\*([^*]+):\*\*|((?:current )?status):)\s*(.*)$", stripped, re.I)
        if m:
            label = (m[1] or m[2]).strip().casefold()
            current = label in {"status", "current status"}
            if re.match(r"^(old|previous|prior|former|initial|original)\b", label):
                continue
            if section_checked and not current:
                continue
            if INLINE_STATUS_RE.match(m[3].lstrip("*_`")) or STATUS_PROMPT_RE.match(stripped):
                continue
            grade = re.match(r"[`*_]*([\w-]+)[`*_]*\s*(\??)", english_grade(unbracketed(m[3])))
            value = grade[1].strip("_") if grade else ""
            if not grade or grade[2] or value.casefold() not in valid_lower:
                if current or STATUS_IN_OTHER_LANGUAGE_RE.fullmatch(label) and TRANSLATED_GRADE_RE.match(said := m[3].strip("*_` ")) and re.match(
                        rf"#+\s[*_`\[]{{0,5}}{re.escape(section_id)}(?![\w-])", section_heading) and not re.match(r"\w", said[TRANSLATED_GRADE_RE.match(said).end():]):
                    quoted, advice = grade_help(section_id, m[3].strip("*_` "))
                    report_errors.append(f"final-report.md:{line_no}: {section_id} has an unrecognized section status{quoted}{advice}.")
                continue
            section_checked = True
            if path_ids:
                compare_path(value)
                continue
            expected = statuses[section_id]
            if value.casefold() != expected.casefold() and expected.casefold() in VALID_STATUSES:
                report_errors.append(
                    f"final-report.md:{line_no}: {section_id} is {value!r} in report, "
                    f"but {expected or '(blank)'!r} in register"
                )
            continue
        mark = LIST_MARK_RE.match(stripped)
        entry = stripped[mark.end():] if mark else stripped
        if mark:
            if line[:1].isspace():
                continue  # A nested line can grade the item above it.
            first = re.match(r"[*_`\[(]*([\w-]+)", entry)
            if first and (named := first[1].strip("_")) in statuses:
                other_item = named != section_id
        if (m := SECTION_STATUS_RE.match(entry)) and not (mark and other_item):
            current = m[1].casefold() in {"status", "current status"}
            grade = CELL_GRADE_RE.match(english_grade(unbracketed(m[2].lstrip("*_` "))))
            value = grade[1].strip("_-") if grade else ""
            if value.casefold() in valid_lower and (current or not section_checked):
                section_checked = True
                if path_ids:
                    compare_path(value)
                else:
                    compare(section_id, value)

    markers = {m.strip("[]"): text.count(m) for m in REPORT_MARKERS if text.count(m)}
    return report_errors, markers


# A colored tag that holds an ID and its grade: "R-0001: Possible" and "Possible · R-0001".
TAG_ID = rf"([^\W\d_][\w{DASHES}-]{{0,38}}\d)"
TAG_ID_FIRST_RE = re.compile(rf"\x01\s?{TAG_ID}\s?[:,;·•(\[{DASHES}-]?\s?{GPS_GRADE}\s?[)\]]?\s?\x02", re.I)
TAG_ID_LAST_RE = re.compile(rf"\x01\s?{GPS_GRADE}\s?[:,;·•(\[{DASHES}-]?\s?{TAG_ID}\s?[)\]]?\s?\x02", re.I)


class ReportText(HTMLParser):
    """Rewrite an HTML report as Markdown lines for audit_markdown_report, with their source lines."""
    HIDDEN = {"script", "style", "title", "template"}
    HEADINGS = {f"h{n}" for n in range(2, 7)}
    BLOCKS = HEADINGS | set(
        "address article aside blockquote body caption dd details div dl dt figcaption figure footer form h1 header hr "
        "li main nav ol p pre section summary table tbody tfoot thead ul".split())
    META_NAMES = {"description", "keywords", "og:title", "og:description", "twitter:title", "twitter:description"}
    GRADE_CLASSES = {"tag", "person-status"}  # assets/report.template.html marks each grade with one of them.

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []
        self.numbers: list[int] = []
        self.parts: list[str] = []
        self.number = 0
        self.prefix = ""
        self.depth = 2
        self.depths: dict[int, int] = {}  # The level of the heading on each of these lines.
        self.hidden = 0
        self.in_title = False
        self.labels: list[str] = []  # The title, descriptions, tooltips and file names. Only the name search reads them.
        self.grade_tag = ""
        self.nested = 0
        self.row: list[str] | None = None
        self.in_cell = False
        self.span = 1, 1
        self.carried: dict[int, tuple[int, str]] = {}  # Column: rows left and text of a cell with rowspan.

    def take(self) -> str:
        text = " ".join("".join(self.parts).split())
        self.parts = []
        if "\x01" not in text and "\x02" not in text:
            return text
        # A grade right after an ID reads as "C-0001 (Proven)". Elsewhere it stays a plain word.
        text = re.sub(r"([\[(][^\[\]()\x01]*)\x01([^\x01\x02]*)\x02", r"\1\2", text)
        if "\x01" in text:
            for pattern, tag in ((TAG_ID_FIRST_RE, r"[\1: \2]"), (TAG_ID_LAST_RE, r"[\2: \1]")):
                text = pattern.sub(lambda m: m[0] if EARLIER_GRADE_RE.search(m.string[max(0, m.start() - 60):m.start()]) else m.expand(tag), text)
        text = re.sub(r"(?<=\w)\s?[:\u2013\u2014-]?\s?\x01([^\x01\x02]*)\x02", r" (\1)", text)
        return re.sub("[\x01\x02]", "", text).strip()

    def add(self, text: str) -> None:
        self.lines.append(text)
        self.numbers.append(self.number or self.getpos()[0])
        self.number = 0

    def flush(self) -> None:
        if text := self.take():
            if self.prefix:
                self.depths[len(self.lines)] = self.depth
            self.add(self.prefix + text)
        self.prefix = ""

    def carry(self) -> None:
        while self.row is not None and (cell := self.carried.pop(len(self.row), None)):
            left, text = cell
            if left > 1:
                self.carried[len(self.row)] = left - 1, text
            self.row.append(text)

    def end_cell(self) -> None:
        if not self.in_cell:
            return
        self.in_cell = False
        text, (columns, rows) = self.take().replace("|", "\\|"), self.span
        # Leave tags out of a copy, so that the check reads each of them once.
        copy = "" if self.span == (1, 1) else re.sub(r"\([^()]*\)|\[[^\[\]]*\]", "", text).strip()
        for offset in range(columns):
            if rows > 1:
                self.carried[len(self.row)] = rows - 1, copy
            self.row.append(copy if offset else text)

    def end_row(self) -> None:
        self.end_cell()
        if self.row is not None:
            self.carry()
            self.add(f"| {' | '.join(self.row)} |")
            self.row = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if not self.hidden:
            if values:
                self.labels.extend(filter(None, map(values.get, ("alt", "title", "aria-label"))))
                self.labels.extend(path_words(target) for name in ("src", "href") if (target := values.get(name)))
            if tag == "meta" and (values.get("name") or values.get("property") or "").casefold() in self.META_NAMES:
                self.labels.append(values.get("content") or "")
            if tag == "title":
                self.in_title = True
                self.labels.append("")
        if tag in self.HIDDEN:
            self.hidden += 1
        elif tag == "table":
            self.end_row()
            self.flush()
            self.carried = {}
            self.add("")
        elif tag == "tr":
            self.end_row()
            self.flush()
            self.row = []
        elif tag in {"td", "th"}:
            self.end_cell()
            if self.row is None:
                self.flush()
                self.row = []
            self.carry()
            self.in_cell = True
            self.span = tuple(
                min(int(value), 1000) if re.fullmatch("0{0,9}[1-9][0-9]{0,6}", value := (values.get(name) or "").strip()) else 1
                for name in ("colspan", "rowspan")) if values else (1, 1)
        elif tag == "br" and self.in_cell:
            self.parts.append(" <br> ")
        elif tag == "br" or tag in self.BLOCKS:
            self.break_line()
            self.prefix = "## " if tag in self.HEADINGS else ""
            self.depth = int(tag[1]) if self.prefix else self.depth
        elif tag == self.grade_tag:
            self.nested += 1
        elif not self.grade_tag and self.GRADE_CLASSES & set((values.get("class") or "").split()):
            self.grade_tag = tag
            self.parts.append("\x01")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in self.HIDDEN:
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag in self.HIDDEN:
            self.hidden = max(0, self.hidden - 1)
            self.in_title = self.in_title and tag != "title"
        elif tag in {"td", "th"}:
            self.end_cell()
        elif tag in {"tr", "table"}:
            self.end_row()
            if tag == "table":
                self.carried = {}
                self.add("")
        elif tag in self.BLOCKS:
            self.break_line()
        elif tag == self.grade_tag and self.nested:
            self.nested -= 1
        elif tag == self.grade_tag:
            self.grade_tag = ""
            self.parts.append("\x02")
        elif tag == "a" and self.parts and self.parts[-1].rstrip().endswith("]"):
            self.parts.append("(#)")  # As in Markdown, linked words in brackets can be a remark.

    def break_line(self) -> None:
        if self.in_cell:
            self.parts.append(" ")
        else:
            self.flush()

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.labels[-1] += data
        if self.hidden or (self.row is not None and not self.in_cell):
            return
        if not self.number and data.strip():
            self.number = self.getpos()[0] + data[:len(data) - len(data.lstrip())].count("\n")
        self.parts.append(data.replace("\x01", "").replace("\x02", ""))

    def finish(self) -> None:
        self.close()
        self.end_row()
        self.flush()

    def markdown(self) -> tuple[str, list[int]]:
        """Return the page as Markdown for report_rows, with the source line of each line. The first row of a table is its header."""
        lines: list[str] = []
        numbers: list[int] = []
        in_table = False
        for index, (line, number) in enumerate(zip(self.lines, self.numbers)):
            lines.append("#" * self.depths[index] + line[2:] if index in self.depths else line)
            numbers.append(number)
            if line[:1] == "|" and not in_table:
                lines.append("|---|")
                numbers.append(number)
            in_table = line[:1] == "|"
        return "\n".join(lines), numbers


def named_ids(text: str, ids: Iterable[str]) -> set[str]:
    """Return the IDs that a report names, also with another dash, letter or case."""
    keys = {item: _id_key(item) for item in ids}
    if "://" in text:
        text = WEB_ADDRESS_RE.sub(" ", text)
    folded = _id_key("\n".join(set(ID_WORD_RE.findall(text))))
    prefixes = "|".join(map(re.escape, {_id_prefix(key) for key in keys.values() if _id_prefix(key) != key} - {""}))
    named = {word.strip("_") for word in re.findall(r"[\w-]+", folded)}
    if prefixes:
        named.update(re.findall(rf"(?<![^\W_])(?:{prefixes})\d+", folded))  # Also both ends of C-1–C-3.
    return {item for item, key in keys.items() if key in named}


LINK_TARGET_RE = re.compile(
    r"\]\(\s{0,3}(?:<([^<>\n]{1,500})>|([^()\s<>]{1,500}))|!?\[\[([^\[\]\n]{1,500})\]\]|^\s{0,3}\[[^\[\]\n]{1,200}\]:\s{0,3}(\S{1,500})"
    r"|\b(?:src|href)=[\"']([^\"'\n]{1,500})", re.M | re.I)


def path_words(target: str) -> str:
    """Turn a local file name such as Anna_Nowak.jpg into words. A web address or embedded data gives none."""
    if re.match(r"\s*(?:[a-z][a-z0-9+.-]{1,20}:|//|#)", target, re.I):
        return ""
    words = urllib.parse.unquote(target[:2000]).replace("_", " ").replace("+", " ")
    return f"{words}\n\n{words.replace('-', ' ')}"  # A double surname keeps its hyphen in the first copy.


def link_names(text: str) -> str:
    if not any(mark in text for mark in ("](", "[[", "]:")) and not re.search("(?:src|href)=", text, re.I):
        return ""
    return "\n\n".join(filter(None, (path_words(next(filter(None, m.groups()), "")) for m in LINK_TARGET_RE.finditer(text))))


PLAIN_LETTERS = str.maketrans({"ł": "l", "ø": "o", "đ": "d", "ð": "d", "ı": "i", "œ": "oe", "æ": "ae"})
# Each dash becomes a hyphen and each apostrophe a straight one. Soft hyphens and joiners show nothing.
NAME_MARKS = DASH_FOLD | str.maketrans(dict.fromkeys("\u2018\u2019\u201b\u02b9\u02bb\u02bc\u02c8\u2032\u00b4\uff07", "'")) | dict.fromkeys(
    map(ord, "\u00ad\u200b\u200c\u200d\u2060\ufeff"))
LETTER_TAG_RE = re.compile(
    r"</?(?:b|i|u|em|strong|mark|small|span|font|sup|sub|a|abbr|wbr)(?:\s{1,3}(?:class|style|id|lang|dir)\s?=\s?(?:\"[^\"<>]{0,300}\"|'[^'<>]{0,300}'))*\s{0,3}/?>", re.I)


def shown_text(text: str) -> str:
    """Return the text as a reader sees it, without the HTML that can stand inside a name."""
    if "<" in text:
        text = re.sub(r"<br\s{0,3}/?>", " ", LETTER_TAG_RE.sub("", text), flags=re.I)
    return html.unescape(text) if "&" in text else text


def _fold(text: str) -> str:
    """Use small letters without diacritics."""
    if text.isascii():
        return text.lower()
    text = re.sub("[\u0300-\u036f]+", "", unicodedata.normalize("NFD", text.casefold())).translate(PLAIN_LETTERS)
    return unicodedata.normalize("NFC", text)


def _name_words(text: str, fold: bool = True, whole: bool = False) -> list[str]:
    """Split text into words and marks. A blank line or an address stands between two names.

    With `fold`, use small letters without diacritics, because a report can drop them. With `whole`, keep O'Brien in one word.
    """
    text = WEB_ADDRESS_RE.sub(" | ", text) if "://" in text else text
    if "\n" in text or "\u2014" in text or "\u2015" in text:
        text = re.sub(r"\n\s*\n|[\u2014\u2015]", " | ", text)
    if "`" in text:
        text = re.sub(r"(?<=\w)`(?=\w)", "'", text)
    if "*" in text or "`" in text or "_" in text:
        text = re.sub(r"[*`]|(?<!\w)_+|_+(?!\w)", "", text)
    text = text.translate(NAME_MARKS)
    text = unicodedata.normalize("NFC", text)
    if fold:
        text = _fold(text)
    return re.findall(r"[\w-]+(?:'[\w-]+)*|[^\w\s]" if whole else r"[\w-]+|[^\w\s]", text)


def _both_words(text: str) -> tuple[list[str], list[str]]:
    """Return the words of a long text as written and folded. Each distinct word is folded once."""
    words = _name_words(text, fold=False)
    known = {word: _fold(word) for word in set(words)}
    if any("\u0300" <= word <= "\u036f" for word in known):
        return words, _name_words(text)  # A mark that joins no letter splits a word in one form only.
    return words, [known[word] for word in words]


# Mueller is Müller and Aase is Åse, after _name_words made them muller and ase. Michael, Samuel, Joel and Bauer keep their vowels.
UMLAUT_RE = re.compile(r"ae(?!l(?:a|e|is)?$)|oe(?!l?$|mi|be$)|(?<![aeoq])ue(?!l[ao]?$)|aa")


@lru_cache(maxsize=65536)
def _plain_vowels(word: str) -> str:
    return UMLAUT_RE.sub(lambda m: m[0][0], word)


def _name_form(words: Iterable[str], plain: bool = True) -> tuple[list[str], set[int]]:
    """Return the normal form of folded words, which labels and reports share, and the places where a hyphen joins two words.

    Smith-Jones gives two words, so it equals Smith Jones. An apostrophe stands alone. Without `plain`, keep each vowel.
    """
    parts: list[str] = []
    glued: set[int] = set()
    words = list(words)
    joined = {word for word in set(words) if "-" in word and word.strip("-")}
    after = 0
    for index in [i for i, word in enumerate(words) if word in joined] if joined else ():
        parts += words[after:index]
        after, word = index + 1, words[index]
        pieces = word.split("-")
        if not pieces[0]:
            parts.append("-")
        for piece in filter(None, pieces):
            parts.append(piece)
            glued.add(len(parts) - 1)
        if pieces[-1]:
            glued.discard(len(parts) - 1)
    parts += words[after:]
    if plain:
        known = {word: _plain_vowels(word) for word in set(parts)}
        parts = [known[word] for word in parts]
    return parts, glued


# A label such as "Living Mill" already hides the name.
HIDDEN_NAME_WORDS = set(_name_words(
    "living private redacted withheld anonymous unnamed unknown żyjąca żyjący живой живая живущий живущая живий жива "
    "lebend lebende lebender"))
TITLE_WORDS = set(_name_words(
    "dr prof mgr inż ing mr mrs ms miss sir lady rev hr herr frau pan pani ks mme mlle д-р проф г-н г-жа пан пани"))
MAIDEN_WORDS = set(_name_words("née né nee geb geborene born урожд урожденная рожд уроджена roz rozená født född"))
MAIDEN_PAIRS = {("z", "domu"), ("z", "d"), ("з", "дому"), ("в", "девичестве")}
SURNAME_PARTICLES = {"van", "von", "de", "der", "den", "di", "da", "dos", "del", "della", "la", "le", "du", "zu", "af", "ter", "ten"}
NAME_SUFFIXES = {"jr", "sr", "jun", "sen", "ii", "iii", "iv", "мл", "ст"}
PATRONYMIC_RE = re.compile(r"\w{2,30}(?:ич|овна|евна|івна|ична|ovich|evich|ovych|ovna|evna|ivna)")
SURNAME_JOINS = SURNAME_PARTICLES | {"do", "das", "los", "las", "y", "e", "i"}
# As a second word, these are middle names: "Anna Maria" names other people than Anna Maria Nowak too.
GIVEN_NAMES = set(_name_words(
    "maria marie mary mariana anna ann anne ana annie jan john johann johannes jean jose juan joao luis luiz louis carlos pedro paulo pablo antonio antoni anton francisco francesco "
    "franz franciszek jozef joseph josef piotr peter petr pawel paul karl karol karel carl charles wilhelm william friedrich heinrich henry georg george jerzy james thomas tomasz "
    "michael michal marek krzysztof stanislaw elizabeth elisabeth elzbieta katarzyna katharina catherine magdalena margaret margarete malgorzata teresa theresa barbara ewa eva helena "
    "helene sophie zofia sofia luise luisa louise rose rosa jane lee lynn grace ellen isabel carmen jesus dolores pilar mercedes fernando miguel angel manuel alberto eduardo giovanni "
    "battista giuseppe maciej andrzej adam aleksander alexander jakub wojciech jadwiga janina krystyna danuta irena halina beata agnieszka joanna kazimierz robert david edward albert"))


def _short_names(words: list[str]) -> tuple[list[tuple[str, ...]], tuple[str, ...]]:
    """Return the forms of a folded name without titles, middle names, patronymic and maiden name, given name first.

    The second value is the given name with the maiden name, or empty.
    """
    end = next((i for i in range(1, len(words)) if words[i] in MAIDEN_WORDS or tuple(words[i:i + 2]) in MAIDEN_PAIRS), len(words))
    maiden: list[str] = []
    if end < len(words):
        for at in range(end + (1 if words[end] in MAIDEN_WORDS else 2), len(words)):
            if words[at].replace("-", "").replace("'", "").isalpha():
                maiden.append(words[at])
            elif words[at] != "." or maiden:
                break
        # "Mill née Reed, Anna" goes on with the given name.
        if "," not in words[:end] and "," in words[end:]:
            words = [word for word in words[:end] if word != "("] + words[words.index(",", end):]
            end = len(words)
    kept, depth = [], 0
    for word in words[:end]:
        depth += (word == "(") - (word == ")" and depth > 0)
        if word == "," or not depth and any(map(str.isalpha, word)):
            kept.append(word)
    while kept and kept[-1] == ",":
        kept.pop()
    comma = kept.index(",") if kept.count(",") == 1 else 0

    def plain(part: list[str]) -> list[str]:
        start = next((i for i, word in enumerate(part) if word not in TITLE_WORDS), len(part))
        return [word for word in part[start:] if word != ","]

    if comma:
        surname, given = plain(kept[:comma]), plain(kept[comma + 1:])
    else:
        full = plain(kept)
        while len(full) > 2 and full[-1] in NAME_SUFFIXES:
            full.pop()
        start = next((i for i in range(1, len(full) - 1) if full[i] in SURNAME_PARTICLES), len(full) - 1)
        given, surname = full[:max(start, 0)], full[max(start, 0):]
    found = []
    if first := next((word for word in given if len(word) > 1), ""):
        found = [(first, *surname)] if surname else []
        if not comma and len(full) > 2 and PATRONYMIC_RE.fullmatch(full[-1]):
            found += [(*full[1:], full[0]), (full[-2], full[0])]
        else:
            # "María García López" is also María García, and "João da Silva Santos" also João Santos.
            rest = surname if comma else full[full.index(first) + 1:]
            units: list[tuple[str, ...]] = []
            joins: list[str] = []
            for word in rest:
                joins.append(word)
                if word not in SURNAME_JOINS:
                    units += [tuple(joins)] if len(joins) > 1 else [(piece,) for piece in word.split("-") if len(piece) > 1]
                    joins = []
            while not comma and len(units) > 1 and (units[0][0] in GIVEN_NAMES or PATRONYMIC_RE.fullmatch(units[0][0])):
                units.pop(0)
            for unit in units[:4] if len(units) > 1 else ():
                while len(unit) > 1 and unit[0] in {"y", "e", "i"}:
                    unit = unit[1:]
                found.append((first, *unit))
    return list(dict.fromkeys(found)), (first, *maiden) if first and 0 < len(maiden) < 3 else ()


# The endings that a word takes in Slavic and Baltic languages, by the end of its nominative without diacritics: letters to drop, endings to add.
# й is и here, because _name_words folds it.
CASE_ENDINGS: tuple[tuple[tuple[str, ...], int, str], ...] = (
    (("ая",), 2, "ои ую ею ою"), (("яя",), 2, "еи юю ею"), (("я",), 1, "и і ю е еи єи ею єю"),
    (("а",), 1, "ы и і е у ои ою оі іи"), (("га",), 2, "зі"), (("ка",), 2, "ці"), (("ха",), 2, "сі"),
    (("ии", "іи", "ыи", "ои"), 2, "ого ому его ему им ім ым ом ем"), (("ии", "іи", "еи", "єи", "аи", "ои", "уи"), 1, "я ю ем єм е є і єві"),
    (("ь",), 1, "я ю ем е и єві еві"), (("о",), 1, "а у ом ові е і"),
    (("ел", "ек", "ец", "ок"), 2, "{0}а {0}у {0}ом {0}ем {0}е {0}ові"),
    (tuple("бвгджзклмнпрстфхцчшщ"), 0, "а у ом ем е ым им ові еві"),
    (("a",), 1, "y ie e u ou om oj ej iej ovi as ai os"), (("ka", "ga", "la", "ja", "ia", "ca"), 1, "i"),
    (("ra",), 1, "ze"), (("ta",), 2, "cie"), (("da",), 1, "zie"), (("ka",), 2, "ce"), (("ga",), 2, "dze"),
    (("ie",), 1, "i"), (("e",), 1, "es ei"),
    (("i", "y"), 0, "ego emu m"), (("i", "y"), 1, "eho emu ym ho mu"), (("o",), 1, "i u om owi ovi"),
    (("is", "ys"), 2, "a im i io iui iu"), (("as",), 2, "o ui a u am"), (("us",), 2, "aus ui um u"), (("s",), 1, "a am u i"),
    (("dis",), 3, "za zim zi"), (("tis",), 3, "sa sim si"),
    (("iek", "iec"), 3, "{0}a {0}owi {0}iem {0}em {0}u"), (("ek", "ec", "el"), 2, "{0}a {0}owi {0}iem {0}em {0}u {0}om {0}ovi"), (("r",), 0, "ze"),
    (tuple("bcdfghjklmnprstvwxz"), 0, "a owi em iem ie u ovi om"),
)
CASE_ENDS = {end[-1] for ends, _, _ in CASE_ENDINGS for end in ends}
# The genitive of a man's name can be the name of a woman: "Петра Семенова", "Александра Шевченко", "Jana Petrova".
WOMEN_NAMES = set("петра александра валентина евгения ивана яна валерия станислава мирослава владислава олександра євгенія petra alexandra aleksandra valentina ivana jana "
                  "jozefa pavla paula karola stanislava stanislawa miroslava vladislava wladyslawa kazimiera bronislawa czeslawa boleslawa mieczyslawa michala gabriela daniela".split())


def _case_forms(word: str) -> set[str]:
    """Return the usual case forms of a name in the normal form of _name_form, without the nominative."""
    forms = set()
    if len(word) > 1 and word[-1] in CASE_ENDS:
        for ends, drop, endings in CASE_ENDINGS:
            if word.endswith(ends) and len(word) > drop:
                stem = word[:len(word) - drop]
                # {0} is the last consonant, which stays when the vowel before it falls out: Marek, Marka.
                forms.update(_plain_vowels(stem + (ending.format(word[-1]) if "{" in ending else ending)) for ending in endings.split())
    return forms - {word}


class CaseIndex:
    """Find people whose name stands in another case, such as "Анны Мельник" for Анна Мельник."""

    def __init__(self, report: Iterable[str]) -> None:
        self.starts = {word[:size] for word in set(report) for size in range(1, 5)}
        self.names: dict[tuple[str, ...], set[str]] = {}
        self.given: dict[str, set[str]] = {}  # Case form: nominatives.
        self.forms: dict[str, set[str]] = {}
        self.lengths: dict[str, set[int]] = {}

    def add(self, words: tuple[str, ...], pid: str) -> None:
        if not 2 <= len(words) <= 5 or not words[0].isalpha():
            return
        # An ending changes the last three letters at most, so most people need no forms.
        if not all(len(word) < 4 or word[:min(4, len(word) - 3)] in self.starts for word in words):
            return
        if words not in self.names:
            for form in _case_forms(words[0]) if words[0] not in self.lengths else ():
                self.given.setdefault(form, set()).add(words[0])
            for word in words[1:]:
                if word not in self.forms.get(word, ()):
                    for form in (word, *_case_forms(word)):
                        self.forms.setdefault(form, set()).add(word)
            self.lengths.setdefault(words[0], set()).add(len(words) - 1)
        self.names.setdefault(words, set()).add(pid)

    def match(self, form: str, written: str, rest: list[str]) -> set[str]:
        """Return the people for a given name in another case and the words of the surname beside it."""
        found: set[str] = set()
        for first in self.given[form]:
            if len(rest) not in self.lengths[first]:
                continue
            for others in product(*(self.forms.get(word, ()) for word in rest)):
                # A label of two words can start with the surname, so both words must fit in both roles.
                if ((pids := self.names.get((first, *others))) and self._agrees(first, form, written, others[-1], rest[-1])
                        and (len(rest) > 1 or self._agrees(others[0], rest[0], "", first, form))):
                    found |= pids
        return found

    @staticmethod
    def _agrees(first: str, form: str, written: str, surname: str, shown: str) -> bool:
        if first[-1] in "аяae":
            # "Marie Stein" and "Anne Stein" are other names than Maria and Anna. In "Marię" the mark shows the case.
            return not (shown == surname and form == first[:-1] + "e" and written[-1:].casefold() == "e")
        # A man's surname takes an ending too, unless it is like Шевченко or Черных. "Józefa Wójcik" is a woman.
        if shown == surname and not surname.endswith(("о", "е", "и", "у", "ю", "их", "ых")):
            return False
        return form not in WOMEN_NAMES or not (
            shown == surname or shown[:-1] == surname and surname.endswith(("ов", "ев", "ин", "ын", "ін", "ov", "ev", "in")))


def written_names(person: dict[str, str]) -> list[str]:
    return list(dict.fromkeys([person.get("preferred_label", ""), *person.get("names_as_written", "").split(";"),
                               *person.get("normalized_name_variants", "").split(";")]))


@lru_cache(maxsize=None)
def full_name(name: str) -> tuple[str, ...]:
    """Return the folded words of a name that a text can be searched for. One word alone, or a hidden name, gives none."""
    words = tuple(_name_words(re.sub(r"\([^()]*\)\s*$", "", shown_text(name)), whole=True))
    usable = len(words) <= 40 and sum(any(c.isalpha() for c in word) for word in words) >= 2 and not HIDDEN_NAME_WORDS & set(words)
    return words if usable else ()


def later_given_names(living: Iterable[dict[str, str]], persons: Iterable[dict[str, str]]) -> list[dict[str, str]]:
    """Return rows with the names that people with several given names can use, such as Helena da Silva Moreira for Maria Helena da Silva Moreira.

    Only a word of GIVEN_NAMES counts, because a later word can be a surname. Maria stands second in so many names that "Maria Nowak" is mostly another person.
    A name that another person has in the register stays out.
    """
    found: list[tuple[str, tuple[str, ...]]] = []
    for person in living:
        for name in written_names(person):
            words = [word for word in full_name(name) if word not in TITLE_WORDS]
            words = words[:next((at for at, word in enumerate(words) if word in MAIDEN_WORDS or word == "("), len(words))]
            if words.count(",") == 1:
                comma = words.index(",")
                given, words = len(words) - comma - 1, words[comma + 1:] + words[:comma]
            else:
                given = len(words) - 1
            for at in range(1, given if "," not in words else 0):
                if words[at] not in GIVEN_NAMES:
                    break
                if words[at] in {"maria", "marie", "мария", "марія"}:
                    continue
                found.append((person["person_id"], tuple(words[at:])))
    if not found:
        return []
    wanted = {(words[0], words[-1]) for _, words in found}
    taken: dict[tuple[str, str], set[str]] = {}
    for person in persons:
        for name in written_names(person):
            words = [word for word in full_name(name) if word not in TITLE_WORDS and word != ","]
            for pair in {(first, last) for first in (words[:1] if "," not in name else words) for last in words} & wanted if words else ():
                taken.setdefault(pair, set()).add(person.get("person_id", ""))
    return [dict(person_id=pid, preferred_label=" ".join(words)) for pid, words in dict.fromkeys(found) if not taken.get((words[0], words[-1]), set()) - {pid}]


def name_words(people: Iterable[dict[str, str]]) -> set[str]:
    """Return each word in the names of the people, in the normal form of _name_form and in its usual cases."""
    words = {word for person in people for name in written_names(person) for word in _name_form(_name_words(shown_text(name)))[0] if len(word) > 1 and word.isalpha()}
    words -= HIDDEN_NAME_WORDS | TITLE_WORDS | MAIDEN_WORDS | SURNAME_JOINS
    return words.union(*map(_case_forms, words))


def holds_name(label: str, names: set[str], inside: bool = True) -> bool:
    """Say whether one word of `names` stands in a short label, also in "interview_AdaMill" or "adamill".

    Without `inside`, for a sentence, a word counts only as a whole or as two names in one. "January" does not name Jan.
    """
    apart = re.sub(r"(?<=[^\W\d_])(?=[^\W\d_])", lambda m: " " if label[m.start() - 1].islower() and label[m.start()].isupper() else "", label)
    whole = _name_words(re.sub(r"[\d_]+", " ", label))
    for word in {*_name_form(_name_words(re.sub(r"[\d_]+", " ", apart)))[0], *_name_form(whole)[0], *_name_form(whole, plain=False)[0]}:
        least = 2 if word[0] > "\u2fff" else 4  # A Chinese name has two or three signs.
        if word in names or (inside or least == 2) and any(word[i:j] in names for i in range(min(len(word), 60)) for j in range(i + least, min(len(word), i + 30) + 1)):
            return True
        if not inside and any(word[:i] in names and word[i:] in names for i in range(3, min(len(word), 60) - 2)):
            return True
    return False


@lru_cache(maxsize=None)
def _name_keys(words: tuple[str, ...]) -> tuple[tuple[str, ...], ...]:
    """Return the normal forms of a name. A report can also write OBrien or O Brien."""
    return tuple(
        tuple(_name_form([part for word in words for part in (re.split("(')", word) if mark == "'" else [word.replace("'", mark)])])[0])
        for mark in (("'", "", "-") if any("'" in word[1:-1] for word in words) else ("'",)))


@lru_cache(maxsize=None)
def _short_names_of(name: str) -> tuple[list[tuple[str, ...]], tuple[str, ...]]:
    return _short_names(_name_words(name, whole=True))


def named_labels(
    text: str, people: Iterable[dict[str, str]], at: dict[str, tuple[str, int]] | None = None, words_in: set[str] | None = None,
) -> set[str]:
    """Return the IDs of the people whose full name, of two words or more, stands in the text.

    Read preferred_label, names_as_written and normalized_name_variants, also with the surname first.
    Read each name also without its title, middle names, patronymic and maiden name, with one of two surnames,
    in another case, and split over two cells of a table row. Labels and text share the normal form of _name_form.
    `at` collects the first place of each person for name_lines: a word and which of its uses in the text, or "|" and a table row.
    `words_in` collects the words of the text in that form.
    """
    names: list[tuple[str, str, tuple[str, ...]]] = []
    for person in people:
        for name in written_names(person):
            if words := full_name(name):
                names.append((person["person_id"], shown_text(name), words))
    if not names:
        return set()
    text = shown_text(text)
    written_words, folded = _both_words(text)
    report, glued = _name_form(folded)
    seen = set(report)
    if words_in is not None:
        words_in.update(seen)
    labels: dict[str, dict[int, dict[tuple[str, ...], list[tuple[str, bool, bool]]]]] = {}
    cases = CaseIndex(seen)

    def add(words: tuple[str, ...], pid: str, turned: bool, short: bool = False) -> None:
        for key in _name_keys(words):
            if key[0] in seen:
                labels.setdefault(key[0], {}).setdefault(len(key), {}).setdefault(key, []).append((pid, turned, short))
            if "," not in key and (not turned or len(key) == 2):  # A label can start with the surname.
                cases.add(key, pid)

    bearers: dict[tuple[str, ...], set[str]] = {}
    maidens: list[tuple[str, tuple[str, ...]]] = []
    for pid, name, words in names:
        add(words, pid, False)
        if words.count(",") == 1 and 0 < (comma := words.index(",")) < len(words) - 1:
            add(words[comma + 1:] + words[:comma], pid, False)
        elif "," not in words:
            add((words[-1], ",", *words[:-1]), pid, True)
            add((words[-1], *words[:-1]), pid, True)
        shorts, maiden = _short_names_of(name)
        for short in shorts:
            if short != words:
                add(short, pid, False, True)
                add((*short[1:], ",", short[0]), pid, True, True)
                add((*short[1:], short[0]), pid, True, True)
            bearers.setdefault(short, set()).add(pid)
        if maiden:
            maidens.append((pid, maiden))
    for pid, maiden in maidens:  # A report can name Anna Mill née Reed as Anna Reed, unless another person has this name.
        if not bearers.get(maiden, set()) - {pid}:
            add(maiden, pid, False, True)
            add((*maiden[1:], ",", maiden[0]), pid, True, True)
            add((*maiden[1:], maiden[0]), pid, True, True)
    found: set[str] = set()
    starts: dict[int, list[str]] = {}

    def follows_first_name(start: int) -> bool:
        """Say whether the surname ends another name, as in "Jan Mill, Anna and Eva". "Familie MILL Anna" starts one."""
        before, surname = cased[start - 1], cased[start]
        capitals = surname.isupper() and sum(map(str.isalpha, surname)) > 1 and not before.isupper()
        return before[0].isupper() and not capitals

    if labels or cases.names:
        cased = _name_form(written_words, plain=False)[0]
        aligned = len(cased) == len(report)
        wanted = labels.keys() | cases.given.keys()
        for start, word in enumerate(report):
            if word not in wanted:
                continue
            for size, names in labels.get(word, {}).items():
                for pid, turned, short in names.get(tuple(report[start:start + size]), ()):
                    # Mill-Berg is another surname than Mill.
                    if start - 1 in glued or start + size - 1 in glued:
                        continue
                    # "Mill, Anna Petrovna" names another woman than Anna Ivanovna Mill.
                    if turned and short and PATRONYMIC_RE.fullmatch(next(iter(report[start + size:start + size + 1]), "")):
                        continue
                    if not (turned and start and aligned and follows_first_name(start)):
                        if at is not None and pid not in found:
                            starts.setdefault(start, []).append(pid)
                        found.add(pid)
            if word in cases.given and not (aligned and cased[start][0].islower()):
                before = set(found) if at is not None else found
                written = cased[start] if aligned else word
                for size in range(1, 5):
                    first, last = start - size, start + size
                    if last < len(report) and not {start - 1, last} & glued:
                        found |= cases.match(word, written, report[start + 1:last + 1])
                    if first >= 0 and not {first - 1, start} & glued and not (first and aligned and follows_first_name(first)):
                        found |= cases.match(word, written, report[first:start])
                if at is not None and len(found) > len(before):
                    starts.setdefault(start, []).extend(found - before)
        if "|" in text:
            in_cells = _names_in_cells(text, labels)
            if at is not None:
                at.update((pid, ("|", row)) for pid, row in in_cells.items() if pid not in found)
            found |= in_cells.keys()
    if starts:
        uses = dict.fromkeys((report[start] for start in starts), 0)
        for start, word in enumerate(report[:max(starts) + 1]):
            if word in uses:
                uses[word] += 1
                at.update((pid, (word, uses[word])) for pid in starts.get(start, ()))
    return found


def name_lines(lines: Iterable[tuple[str, int]], at: dict[str, tuple[str, int]]) -> dict[str, int]:
    """Return the line number of each place that named_labels found. `lines` holds the same text in lines, each with its number."""
    wanted: dict[tuple[str, int], list[str]] = {}
    for pid, place in at.items():
        wanted.setdefault(place, []).append(pid)
    lines = [(shown_text(text), number) for text, number in lines]
    uses = {word: 0 for word, _ in wanted}
    found: dict[str, int] = {}
    if "|" in uses:
        for number, row in enumerate((number for text, number in lines if "|" in text), 1):
            found.update((pid, row) for pid in wanted.get(("|", number), ()))
    line = 0
    # The mark stands between two lines, so one pass reads all words.
    for word in _name_form(_both_words(" \x02 ".join(text for text, _ in lines))[1])[0]:
        if word == "\x02":
            line += 1
        elif word in uses and word != "|":
            uses[word] += 1
            found.update((pid, lines[line][1]) for pid in wanted.get((word, uses[word]), ()))
    return found


# As a first name, these need a word such as "granddaughter" before them. Alone they are words or places.
COMMON_NAMES = set(
    "april may june august will mark grace rose hope faith joy dawn ivy iris lily daisy olive pearl ruby amber violet heather holly summer autumn bill art frank miles victor christian page sky star penny rich "
    "victoria florence charlotte sydney paris georgia virginia carolina regina adelaide sofia helena chelsea israel jordan asia china wiera nadzieja вера надежда любовь роза лев віра надія любов".split())
OPENING_WORDS = set("a the and but when then while for from to by with as after before since today our my his their what does did only also i a gdy dla od do и а когда для від für von mit und als".split())
BEFORE_PLACES = {"in", "at", "near", "w", "we", "в", "у", "bei"}


# An old act names these people beside the family.
ACT_ROLE_RE = re.compile(r"\b(?:god\w+|witness\w*|informant|sponsor|declarant|midwife|neighbou?r\w*|świad\w*|свидет\w*|восприемн\w*|свід\w*|zeug\w*|pat(?:e|in|en)|témoin\w*|testigo\w*)\b", re.I)
SAINT_WORDS = set(map(_fold, "św święta święty świętej świętego st saint sankt sant santa santo san são sainte св святая святой святого святая свята святий святої sv svatá svatý".split()))


# The life of the person right after the name: "(1850-1920)", ", 1850-1920", "(b. 1850)" and "*1850".
LIFE_AFTER_NAME_RE = re.compile(
    rf"[\s,]{{0,3}}(?:\(\s?(?P<a>[0-9]{{4}})\s?[{DASHES})-]|(?P<b>[0-9]{{4}})\s?[{DASHES}-]\s?[0-9]{{4}}(?![0-9])"
    rf"|[(\s]{{0,2}}(?:[*†]|(?:b|d|ur|zm|geb|gest|род|ум|нар|пом|р|n|f|m|née?|nat[oa])\b\.?)\s?(?P<c>[^;!?|()]{{0,24}}?[0-9]{{4}})(?![0-9]))", re.I)
LIFE_VERB_RE = re.compile(
    r"[\s,(]{0,3}(?:(?:who|she|he|was|wurde|została|foi|была|була|fue|fu|est|è)\s){0,2}(?P<verb>[^\W\d_]{2,20})(?P<c>\s[^;!?|()]{0,30}?[0-9]{4})(?![0-9])")
LIFE_WORD_RE = re.compile(
    r"die[ds]\b|dead\b|death|married|wed\b|buried|zmar|umar|pochow|умер|сконч|похорон|помер|похов|gestorb|starb|verst|heirat|begrab|falec|morr|sepult|cas(?:ou|ada)|muri|mort|falle|déc|sposat|épou", re.I)
YEAR_LINKS = set("in on at the of about around circa c ca abt się w we dnia dn roku r dne v в во у р року року́ im am um no na em a o de do dia del el en le la il nel około ok около близько etwa vers".split())


def own_life(after: str) -> int:
    """Return the year of the birth, marriage or death that the words right after a name give for that person, or 0. Any other word before the year leaves it open."""
    surnames = re.match(r"(?:\s(?:d[aeo]s?\s)?[A-ZÀ-ÖØ-ÞĄĆĘŁŃŚŹŻА-ЯЁІЇЄҐ][\w'’-]{1,20}){1,3}", after)
    if after.isupper():
        # In capitals, the verb looks like a surname.
        words = [0, *(match.end() for match in re.finditer(r"\s[^\W\d_]{2,20}(?=\s)", after[:60]) if not re.search(r"\b(?:WHO|SHE|HE|THAT)\b", after))][:3]
        return next(filter(None, (own_life(after[at:].lower()) for at in words)), 0)
    after = after[surnames.end():] if surnames else after
    match = LIFE_AFTER_NAME_RE.match(after)
    if not match and (match := LIFE_VERB_RE.match(after)) and not (BIRTH_WORD_RE.match(match["verb"]) or LIFE_WORD_RE.match(match["verb"])):
        return 0
    if not match:
        return 0
    words = re.findall(r"[^\W\d_]+", match["c"] or "")
    if any(not month_number(word.casefold()) and word.casefold() not in YEAR_LINKS for word in words) or re.search(r"[^\W\d_]{3}\.\s", match["c"] or ""):
        return 0
    return int(re.search(r"[0-9]{4}", match[0])[0])


def first_name_note(
    name: str, text: str, line_of: Callable[[int], int], maybe_living: Iterable[dict[str, str]], named: set[str], persons: Iterable[dict[str, str]], words_in: set[str],
) -> list[str]:
    """Name the living people whose first name stands alone in a report that does not name them in full. Never quote the name.
    `words_in` holds the words of the text from named_labels.

    A first name that a row of another status holds too, a name beside another surname, a place and a person of an old year pass.
    """
    given: dict[str, dict[str, set[str]]] = {}  # First name: each ID with the folded words of its names.
    for row in maybe_living:
        if row["person_id"] in named or possibly_living(row) != "living":
            continue
        for label in filter(full_name, written_names(row)):
            words = re.findall(r"[^\W\d_]+(?:['’-][^\W\d_]+)*|,", shown_text(label))
            words = [word for word in words[words.index(",") + 1 if "," in words else 0:] if _fold(word) not in TITLE_WORDS]
            first = words[0].title() if words and words[0].isupper() else words[0] if words else ""
            if ("," in label or len(words) > 1) and len(first) > 2 and first[0].isupper() and words_in.issuperset(_name_form(_name_words(first))[0]):
                given.setdefault(first, {}).setdefault(row["person_id"], set()).update(
                    _fold(word) for other in written_names(row) for word in re.findall(r"[^\W\d_]+", other))
    if not given:
        return []
    if "*" in text or "_" in text or "](" in text:
        text = re.sub(r"\*+|(?<!\w)_+|_+(?!\w)", "", re.sub(r"\[([^\[\]\n]{1,80})\]\([^()\n]{0,300}\)", r"\1", text))
    others = _fold("\n".join(label for row in persons if group_key(row.get("living_status", ""))[:6] != "living" for label in written_names(row)))
    found: dict[str, int] = {}
    for first, bearers in given.items():
        if re.search(rf"(?<!\w){re.escape(_fold(first))}(?!\w)", others):
            continue
        own = set().union(*bearers.values())
        strict, places = _fold(first) in COMMON_NAMES, []
        for match in re.finditer(rf"(?<![\w/@#=.-])(?:{re.escape(first)}|{re.escape(first.upper())})(?![\w/@=-]|\.\w)", text):
            before = text[max(0, match.start() - 60):match.start()].rpartition("\n")[2]
            after = text[match.end():match.end() + 40].partition("\n")[0]
            kin = bool(KIN_WORD_RE.search(before[-30:]) or KIN_BEFORE_NAME_RE.search(before) or ELDER_BEFORE_NAME_RE.search(before))
            following = re.match(r"\s{1,3}([^\W\d_][\w'’-]*)", after)
            if kin and following and match[0].isupper() and following[1].isupper() and not re.search(rf"(?<!\w){re.escape(_fold(following[1]))}(?!\w)", others):
                following = None  # In capitals, "SAYS" looks like a surname.
            if following and following[1] in SURNAME_PARTICLES:
                following = re.match(r"(?:\s{1,3}[^\W\d_]{2,5}){1,2}\s{1,3}([^\W\d_][\w'’-]*)", after) or following
            if following and following[1][0].isupper() and not any(word.startswith(_fold(following[1])) for word in own):
                strict = True  # The report names another person with this first name.
                continue
            if places and not kin:
                continue  # Only the first place counts.
            last = re.search(r"([^\W\d_][\w'’-]*)\.?\s{1,3}$", before)
            if last and last[1][0].isupper() and not (last[1].casefold() in OPENING_WORDS or _fold(last[1]) in TITLE_WORDS | own or ELDER_BEFORE_NAME_RE.search(before) or KIN_WORD_RE.fullmatch(last[1]) or ROMANCE_KIN_WORD_RE.fullmatch(last[1])):
                continue
            if re.search(r"[0-9]\.?\s$", before) or re.match(r"\.?\s[0-9]", after):
                continue  # Jan can be a month.
            year = re.match(r"[^.;|]{0,25}?(?<![\w-])([0-9]{4})(?![0-9])", after)
            old = re.search(r"(?<![\w-])([0-9]{4})(?![0-9])[^.;|]*$", before)
            if last and _fold(last[1]) in SAINT_WORDS or old and int(old[1]) < datetime.now(timezone.utc).year - 110 and (not kin or ACT_ROLE_RE.search(before[-30:])):
                continue
            if kin and not ACT_ROLE_RE.search(before[-30:]):
                year = re.search("([0-9]{4})", str(own_life(after)))  # "Aunt Zofia says 1882" is about today.
            if year and re.match(r"\s(?:keeps|has|holds|owns)\s", after):
                year = None  # "Zofia keeps the act of 1882" is about today.
            if last and last[1] in BEFORE_PLACES and after[:2] not in {"'s", "’s"} or year and int(year[1]) < datetime.now(timezone.utc).year - 110:
                continue
            places.append((match.start(), kin))
            if kin:
                break
        if (at := next((start for start, kin in places if kin or not strict), None)) is not None:
            found.update(dict.fromkeys(bearers, line_of(text.count("\n", 0, at))))
    return [f"{name}: a first name stands alone that in the register only living people have: {', '.join(f'{pid} (line {line})' for pid, line in found.items())}. "
            "Check who is meant, and take the name out before you share the report."] if found else []


def _names_in_cells(text: str, labels: dict[str, dict[int, dict[tuple[str, ...], list[tuple[str, bool, bool]]]]]) -> dict[str, int]:
    """Return the IDs of the people whose name fills two or three cells side by side, such as "| Anna | Nowak |", each with the first such row."""
    found: dict[str, int] = {}
    row = 1
    rows = "\x02".join(line for line in text.splitlines() if "|" in line).replace("\u2014", "\x03").replace("\u2015", "\x03")
    cells: list[list[str] | None] = []
    cell: list[str] | None = []
    for word in [*_name_form(_both_words(rows)[1])[0], "\x02"]:
        if word not in {"|", "\x02"}:
            # A cell with another mark or a number holds more than a name.
            cell = [*cell, word] if cell is not None and len(cell) < 6 and (word.isalpha() or word in {"'", "."}) else None
            continue
        if cell != []:
            cells.append(cell)
            for size in (2, 3):
                near = cells[-size:]
                if len(near) == size and None not in near:
                    words = tuple(w for part in near for w in part if w != ".")
                    for pid, _, _ in labels.get(words[0] if words else "", {}).get(len(words), {}).get(words, ()):
                        found.setdefault(pid, row)
        cell = []
        if word == "\x02":
            cells = []
            row += 1
    return found


def living_place(places: list[str] | None) -> str:
    """Say where a report names a person. None means that the register gives no full name for the search."""
    if places is None:
        return "ID found, no full name in the register to search for"
    at = [place for place in places if re.search(r":[0-9]+$", place)]
    inside = [f"name in {'the title, a tooltip or a file name of ' if place.casefold().endswith(('.html', '.htm')) else ''}{place}" for place in places if place not in at]
    return " and ".join(([f"name at {' and '.join(at)}"] if at else []) + inside) or "ID only"


def living_lines(people: list[str], names_at: dict[str, list[str] | None]) -> str:
    """List the people with the places of their names. With two places or more, the name of each report stands once, before the list."""
    places = {person: names_at.get(person.rpartition(" (")[0]) for person in people}
    files = list(dict.fromkeys(match[1] for found in places.values() for place in found or () if (match := re.fullmatch(r"(.*):[0-9]+", place))))
    if sum(bool(re.search(r":[0-9]+$", place)) for found in places.values() for place in found or ()) < 2 or len(people) < 2:
        return ": " + "; ".join(f"{person}, {living_place(found)}" for person, found in places.items())
    labels = {file: f"{'HTML ' if file.lower().endswith(('.html', '.htm')) else ''}line" for file in files}

    def shown(found: list[str] | None) -> str:
        lines = [(labels[match[1]], match[2]) for place in found or () if (match := re.fullmatch(r"(.*):([0-9]+)", place))]
        others = [place for place in found or () if not re.search(r":[0-9]+$", place)]
        return " and ".join([f"{label} {number}" for label, number in lines] + ([living_place(others)] if others else [])) if lines else living_place(found)

    return (f", with the {' and the '.join(f'{label} in {file}' for file, label in labels.items())} that gives the name: "
            + "; ".join(f"{person}, {shown(found)}" for person, found in places.items()))


def range_end(start: int, short: str) -> int:
    """Return the last year of a range such as 1890-99 or 1890-30, which ends in 1930. "1905-03" is a month, because it cannot run to 2003."""
    size = 10 ** len(short)
    end = start // size * size + int(short)
    if end >= start:
        return end
    return start if 1 <= int(short) <= 12 and end + size - start > 50 else end + size


@lru_cache(maxsize=4096)
def latest_birth_year(born: str) -> int:
    """Return the last possible year of a birth such as "15 Mar 1850", "1850 (Julian)", "before 1850" or "1820s". Return 0 if a word or a mark leaves it open."""
    text = group_key(born.translate(DASH_FOLD)) if len(born) < 80 else ""
    if not FOUR_DIGITS_RE.search(text) or re.search(r"[0-9]{5}|(?<![0-9])[0-9]{3}(?![0-9])|[>≥+?…]|\.\.|(?:[/→-]|\b(?:to|till|until|do|до|bis))\W*$", text):
        return 0
    if days := full_dates(text):
        years = [day[0] for day in days]
    else:
        years = [int(year) for year in FOUR_DIGITS_RE.findall(text)]
        if DECADE_RE.search(text):
            years += [year + (9 if year % 100 else 99) for year in years if not year % 10]
        rest = BIRTH_DAY_RE.sub(lambda m: " " if not (month := m["after"] or m["before"]) or month_number(month) else m[0], text)
        spans = re.compile(r"(?<![0-9])([0-9]{4})\s?[-/]\s?([0-9]{1,2})(?![0-9])")  # 1900-20 can be a range.
        years += [range_end(int(start), short) for start, short in spans.findall(rest)]
        # Another short number can be the end of a range too: "1890 to 30".
        if re.search(r"(?<![0-9])[0-9]{1,2}(?![0-9])", spans.sub(" ", rest)) or any(
                word in ("maybe", "después", "despues", "desde", "après", "apres", "aprés") or not (word in BIRTH_WORDS or month_number(word) or CALENDAR_NAME_RE.fullmatch(word))
                for word in re.findall(r"[^\W0-9_]+", DECADE_RE.sub(" ", text))):
            return 0
    # The Islamic year 1340 is 1921.
    return max(years) if min(years) >= 1500 else 0


def possibly_living(person: dict[str, str]) -> str:
    """Return the living status to review, or an empty text for the dead and for births over 110 years ago."""
    status = group_key(person.get("living_status", ""))
    if status == "deceased":
        return ""
    if status.startswith("living"):
        return "living"
    if len(person.get("birth_estimate", "")) < 80 and OPEN_END_RE.search(person.get("birth_estimate", "").translate(DASH_FOLD)):
        return "unknown" if status else "not recorded"
    # "after 1801" sets no latest year.
    born = re.fullmatch(r"\W*(?:(?:c|ca|circa|about|abt|est|ok|około|ок|около|близько|um)\W+)?(\d{4}(?:\W+\d{1,4}){0,2})\W*",
                        person.get("birth_estimate", ""), re.I)
    years = list(map(int, re.findall(r"\d{4}", born[1]))) if born else []
    if born and (short := re.fullmatch(r"\d{4}\W+(\d{2})", born[1])):  # 1900-99 can be a range.
        years.append(range_end(years[0], short[1]))
    if years and max(years) < datetime.now(timezone.utc).year - 110:
        return ""
    if not born and 0 < latest_birth_year(person.get("birth_estimate", "")) < datetime.now(timezone.utc).year - 110:
        return ""
    return "unknown" if status else "not recorded"


def search_scope(filters: str) -> str:
    """Return the limits of a search. An import also writes its own key and page data to filters, which differ each time."""
    if "search_key=" not in filters:
        return filters
    try:
        coverage = json.loads(filters).get("coverage")
    except (ValueError, AttributeError, RecursionError):
        return ""
    if not isinstance(coverage, dict):
        return ""
    limits = {name: value for name, value in coverage.items() if not re.search("complete|page|result|count|total", name, re.I)}
    return json.dumps(limits, ensure_ascii=False, sort_keys=True) if limits else ""


def entered_twice(persons: list[dict[str, str]], left: set[str]) -> list[str]:
    """Name the people who seem to stand twice in the register: one full name, one year of birth and no other year of death.

    `left` holds the merged and excluded people. A row that names the other one settles the pair.
    """
    same: dict[tuple[str, str], list[dict[str, str]]] = {}
    for row in persons:
        label, born = row.get("preferred_label", ""), row.get("birth_estimate", "")
        if " " in label and born and row.get("person_id") and row["person_id"] not in left:
            same.setdefault((_fold(label), born), []).append(row)
    found = []
    for rows in same.values():
        if len(rows) < 2 or not full_name(rows[0]["preferred_label"]) or not FOUR_DIGITS_RE.search(rows[0]["birth_estimate"]):
            continue
        # Different years of death show two people. A row without one can be either.
        by_death: dict[str, list[str]] = {}
        for row in rows:
            texts = " ".join(row.get(field, "") for field in ("candidate_status", "merge_or_split_rationale", "notes"))
            if not any(other["person_id"] != row["person_id"] and other["person_id"] in texts for other in rows[:50]):
                death = row.get("death_estimate", "")
                years = FOUR_DIGITS_RE.findall(death)
                by_death.setdefault(years[0] if years else "", []).append(row["person_id"])
        blank = by_death.pop("", [])
        groups = [ids + blank for ids in by_death.values()] if len(by_death) < 2 else list(by_death.values())
        found += [ids for ids in groups or [blank] if len(set(ids)) > 1]
    return [f"person-register.csv: {'; '.join(first_five(ids) for ids in found[:5])}{f' and {len(found) - 5} more groups' if len(found) > 5 else ''}: "
            "these rows give the same name and birth. If they describe one person, write merged into ID in candidate_status of the row that leaves. "
            "If not, name the other person in notes and say how they differ."] if found else []


def leads_entered_twice(artifacts: list[dict[str, str]]) -> list[str]:
    """Name the artifacts with one title and one path. Two people, dates or references, or a row that names the other one, settle the pair."""
    groups: dict[tuple[str, str], dict[str, dict[str, str]]] = {}
    paths = [" ".join(row.get("source_url_or_path", "").split()).casefold() for row in artifacts]
    several = Counter(paths)
    for path, row in zip(paths, artifacts):
        if several[path] > 1 and path and (title := " ".join(row.get("source_title", "").split()).casefold()) and row.get("artifact_id") and not REJECTED_RE.match(row.get("status", "")):
            groups.setdefault((title, path), {})[row["artifact_id"]] = row
    found = []
    for group in groups.values():
        if len(group) < 2:
            continue
        ids = [aid for aid, row in group.items() if not (said := f"{row.get('reliability_notes', '')} {row.get('access_notes', '')} {row.get('summary', '')}").strip()
               or not any(word != aid and word in group for word in re.findall(r"[\w-]+", said.translate(DASH_FOLD)))]
        if len(ids) > 1 and not any(len({group_key(row[field]) for aid in ids if (row := group[aid]).get(field)}) > 1 for field in ("person_ids", "record_date", "archival_reference")):
            found.append(ids)
    return [f"artifact-register.csv: {'; '.join(map(first_five, found[:5]))}{f' and {len(found) - 5} more groups' if len(found) > 5 else ''}: these rows give the same source_title and source_url_or_path. "
            "If they record one entry, count it once: keep one row and move the other IDs to it. If not, name the other ID in reliability_notes and say how they differ."] if found else []


def rows_entered_twice(events: list[dict[str, str]], relationships: list[dict[str, str]]) -> list[str]:
    """Name the events and the relationships that stand twice under two IDs. A row that names the other one settles the pair."""
    def same_rows(rows: list[dict[str, str]], field: str, key: Callable[[dict[str, str]], Iterable[tuple]], reason: str) -> list[list[str]]:
        groups: dict[tuple, dict[str, dict[str, str]]] = {}
        for row in rows:
            for part in key(row) if row.get(field) else ():
                groups.setdefault(part, {}).setdefault(row[field], row)
        found: dict[tuple[str, ...], None] = {}
        for group in groups.values():
            if len(group) > 1:
                ids = [rid for rid, row in group.items() if not (group.keys() - {rid}) & set(re.findall(r"[\w-]+", row.get(reason, "").translate(DASH_FOLD)))]
                if len(ids) > 1:
                    found[tuple(ids)] = None
        return [list(ids) for ids in found if not any(set(ids) < set(other) for other in list(found)[:200])]

    def rejected(row: dict[str, str]) -> bool:
        return row.get("status", "").casefold() in {"disproven", "contradicted"}

    def event_keys(row: dict[str, str]) -> Iterable[tuple]:
        people, day, said = frozenset(split_ids(row.get("person_ids", ""))), row.get("date_sorted", ""), group_key(row.get("event_type", ""))
        kind = event_kind(said)[0]
        single = kind in RITES or kind in {"birth", "death"}
        # Other notes ask first for an English type, or for one person in a birth.
        if not people or not said or kind in EVENT_TYPE_WORDS or single and len(people) > 1:
            return
        yield (people, said, day, rejected(row), *(" ".join(row.get(field, "").split()) for field in ("date_as_written", "place_id", "notes")),
               *(frozenset(split_ids(row.get(field, ""))) for field in ("artifact_ids", "claim_ids")))
        # Nobody is born, baptized or buried twice on one day. A couple can have a civil and a church act.
        if single and len(day) == 10:
            yield people, "baptism" if kind == "christening" else kind, day, rejected(row)

    def link_keys(row: dict[str, str]) -> Iterable[tuple]:
        kind, pair = label_key(row.get("relationship_type", "")), (row.get("person_a_id", ""), row.get("person_b_id", ""))
        kind = "spouse-of" if kind == "spouse" else kind
        if kind and all(pair):
            # Two grades for one relationship have their own warning.
            yield (kind, tuple(sorted(pair)) if kind in PARTNER_TYPES | {"spouse-of", "spouses", "married", "married-to", "marriage", "sibling", "sibling-of"} else pair,
                   group_key(row.get("biological_legal_household", "")), row.get("status", "").casefold())

    notes = []
    # Most rows have a day and a pair of people of their own.
    days = Counter(row.get("date_sorted", "") for row in events)
    shared = [row for row in events if days[row.get("date_sorted", "")] > 1]
    keys = [(row.get("date_sorted", ""), min(split_ids(row.get("person_ids", "")), default="")) for row in shared]
    first = Counter(keys)
    shared = [row for row, key in zip(shared, keys) if first[key] > 1]
    pairs = [frozenset((row.get("person_a_id", ""), row.get("person_b_id", ""))) for row in relationships]
    couples = Counter(pairs)
    linked = [row for row, pair in zip(relationships, pairs) if couples[pair] > 1]
    for name, found, words, reason in (
            ("event-register.csv", same_rows(shared, "event_id", event_keys, "notes"), "people, type and date. If they record one event", "notes"),
            ("relationship-register.csv", same_rows(linked, "relationship_id", link_keys, "rationale"), "people and relationship_type. If they record one relationship", "rationale")):
        if found:
            notes.append(f"{name}: {'; '.join(first_five(ids) for ids in found[:5])}{f' and {len(found) - 5} more groups' if len(found) > 5 else ''}: these rows give the same {words}, "
                         f"keep one row and move the artifact and claim IDs of the other to it. If not, name the other ID in {reason} and say how they differ.")
    return notes


def deaths_without_record(persons: list[dict[str, str]], events: list[dict[str, str]], claims: list[dict[str, str]]) -> list[str]:
    """Name the people born in the last 110 years whom only the word deceased marks as dead."""
    limit = datetime.now().year - 111
    recent: dict[str, str] = {}
    unknown: set[str] = set()
    for row in persons:
        if group_key(row.get("living_status", "")) != "deceased" or not row.get("person_id") or not (
                group_key(row.get("death_estimate", "")) in PLACEHOLDERS or NO_DATA_RE.match(group_key(row["death_estimate"]))):
            continue
        born = row.get("birth_estimate", "")
        if years := FOUR_DIGITS_RE.findall(born):
            # "Before 1958" can be 1850.
            if int(max(years)) > limit and (not is_loose(born) or re.search(r"\b(?:after|since|po|od|после|після|nach|ab|seit|après|dopo|después)\b|>", born, re.I)):
                recent[row["person_id"]] = max(years)
        else:
            unknown.add(row["person_id"])
    if not recent and not unknown:
        return []
    dead: set[str] = set()
    for row in events:
        if row.get("status", "").casefold() in {"disproven", "contradicted"}:
            continue
        kind = event_kind(row.get("event_type", ""))[0]
        kind = EVENT_TYPE_WORDS.get(kind, kind)
        if kind in {"death", "burial", "cremation"}:
            dead.update(split_ids(row.get("person_ids", "")))
        elif kind == "birth" and (day := row.get("date_sorted", ""))[:4].isdecimal() and int(day[:4]) > limit and len(people := split_ids(row.get("person_ids", ""))) == 1:
            # A date that lost its century says less about the year.
            if people[0] in unknown and (int(day[:4]) > limit + 11 or not SHORT_YEAR_RE.fullmatch(row.get("date_as_written", ""))):
                recent.setdefault(people[0], day[:4])
    if recent.keys() - dead:
        for row in claims:
            if re.search(r"\b(?:death|died|burial|zgon|śmierć|смерть|tod)\b", row.get("claim_type", ""), re.I) and row.get("status", "").casefold() not in {"disproven", "contradicted"}:
                dead.update(split_ids(row.get("subject_person_ids", "")))
    found = [f"{pid} (born {year})" for pid, year in recent.items() if pid not in dead]
    return [f"{first_five(found)}: living_status is deceased, but no estimate, event or claim gives the death. The privacy checks skip {'this person' if len(found) == 1 else 'these people'}. "
            "Write the death in death_estimate, or unknown in living_status."] if found else []


def living_conflict(person: dict[str, str]) -> str:
    """Name the estimate that contradicts the status living, or return an empty text."""
    if possibly_living(person) != "living":
        return ""
    for field, latest in (("death_estimate", 9999), ("birth_estimate", datetime.now(timezone.utc).year - 111)):
        text = person.get(field, "")
        years = list(map(int, FOUR_DIGITS_RE.findall(text)))
        if short := re.search(r"(?<![0-9])([0-9]{2})[0-9]{2}\s?[-–/]\s?([0-9]{2})(?![0-9])", text):  # 1900-20 can be a range.
            years.append(int(short[1] + short[2]))
        if years and max(years) <= latest and not OPEN_ESTIMATE_RE.search(text):
            return f"{field} in person-register.csv gives a year{' over 110 years ago' if field == 'birth_estimate' else ''}"
    return ""


def estimate_conflict(person: dict[str, str]) -> str:
    """Say that death_estimate comes before birth_estimate, or return an empty text. Limits, spans and doubts pass."""
    born, died = person.get("birth_estimate", ""), person.get("death_estimate", "")
    births, deaths = (list(map(int, FOUR_DIGITS_RE.findall(text))) for text in (born, died))
    # A larger gap comes from a Hebrew or an Islamic year.
    if births and deaths and 0 < min(births) - max(deaths) <= 250 and min(births) - max(deaths) > about_years(born) + about_years(died) and not any(
            YEAR_SPAN_RE.search(text) or is_loose(text) for text in (born, died)):
        if keeps_private([possibly_living(person)], born, died):
            return "death_estimate comes before birth_estimate"
        return f"death_estimate gives {max(deaths)}, which comes before {min(births)} in birth_estimate"
    return ""


QUOTED_RE = re.compile(
    "[„“]([^„“”\"\n]{1,4000})[“”\"]|«([^«»\n]{1,4000})»|»([^«»\n]{1,4000})«|‘([^‘’\n]{1,4000})’|(?<![\\w\"=])\"(?=\\S)([^\"\n]{1,4000})(?<=\\S)\"(?!\\w)")
ELLIPSIS_RE = re.compile(r"\[[^\[\]]{0,40}(?:\.\.|…)[^\[\]]{0,40}\]|\(\s?(?:\.{2,9}|…)\s?\)|\.{2,9}|…")
# These sentences quote a wrong reading on purpose.
MISREAD_RE = re.compile(
    r"\b(?:mis(?:read\w*|quot\w*|transcri\w*)|wrong\w*|mistak\w*|errors?|erroneous\w*|incorrect\w*|corrected|instead|earlier|previous\w*|formerly|draft|should (?:read|be|say)|rather than"
    r"|błędn\w*|omyłk\w*|zamiast|wcześniej\w*|poprawion\w*|ошиб\w*|неверн\w*|вместо|ранее|исправлен\w*|помилк\w*|хибн\w*|замість|раніше|виправлен\w*|falsch\w*|irrt\w*|fehler\w*|statt|früher\w*|verlesen|korrigiert)\b", re.I)
# Here the quotation can come from another source than the artifact in the sentence.
OTHER_VOICE_RE = re.compile(
    r"\b(?:but|while|whereas|however|although|though|unlike|not|contradict\w*|disagree\w*|differ\w*|against|family|story|stories|tradition\w*|legend|memor\w*|remember\w*|tree|grand\w+|index\w*|obituary"
    r"|ale|lecz|natomiast|jednak|choć|nie|rodzin\w*|tradycj\w*|wspomn\w*|drzew\w*|indeks\w*|но|а|однако|хотя|не|семь\w*|семейн\w*|предани\w*|воспомин\w*|древ\w*|індекс\w*|индекс\w*|але|проте|однак|хоча|родин\w*|спогад\w*"
    r"|aber|doch|jedoch|während|obwohl|nicht|familie\w*|überliefer\w*|erinner\w*|stammb\w*|mais|pero)\b", re.I)
CALENDAR_WORD_RE = re.compile(r"\b(?:julian|gregorian|(?:old|new) style|[on]\. ?s\.|juliań|gregoriań|(?:star|now)\w{1,3} styl|юлиан|юліан|григори?ан|(?:стар|нов)\w{1,3} стил|(?:ст|н)\. ?ст)", re.I)
AFTER_QUOTE_RE = re.compile(r"[\s.,;:*_]{0,6}[(\[]([^()\[\]]{1,120})[)\]]")
READ_WORD_RE = re.compile(r"(?P<word>[^\W_]+)(?P<doubt>\x01?)|(?P<mark>[^\w\s'’\x01-])")
# The words for one trade in several languages stand on one line, and so do trades that translators mix. Only a word from another line is another trade.
TRADES = tuple(tuple(line.split()) for line in (
    "miller moleir mlynarz млынар мельник мирошник мірошник muller mueller meunier molitor", "weaver tkacz ткач weber tecel tisserand textor",
    "farmer peasant husbandman yeoman gospodarz rolnik wloscian chlop kmiec крестьян селян земледел хлебороб хлебопаш господар bauer landwirt landmann colonus agricola rusticus cultivateur laboureur lavrador labrador agricult contadin",
    "labourer laborer workman wyrobnik robotnik рабоч робітник поденщик чернорабоч tagelohner taglohner arbeiter journalier operarius jornaleir jornaler bracciant",
    "blacksmith smith locksmith kowal slusarz кузнец ковал слесар слюсар schmied schmidt schlosser forgeron faber ferreiro serralheir fabbro", "carpenter joiner wheelwright ciesl stolarz stelmach kolodziej плотник стельмах столяр тесля тесл zimmermann tischler schreiner charpentier menuisier lignarius carpinteir marceneir falegnam",
    "shoemaker cobbler cordwainer bootmaker szewc сапожник чоботар швец schuster schuhmacher cordonnier sutor sapateir calzola", "tailor seamstress krawiec krawc портн кравец кравц schneider tailleur sartor alfaiat",
    "merchant trader shopkeeper dealer grocer kupiec kupc handlarz купец купц торгов крамар kaufmann handler marchand negociant mercator mercador negociante", "innkeeper publican brewer distiller karczmarz piwowar gorzelnik трактирщик корчмар шинкар пивовар винокур gastwirt brauer aubergiste taberneir taverneir",
    "teacher schoolmaster nauczyciel учитель вчитель lehrer instituteur", "mason bricklayer murarz каменщик каменяр муляр maurer macon murarius pedreir murator", "baker piekarz пекар backer boulanger pistor padeir", "butcher rzeznik мясник різник резник metzger fleischer schlachter boucher lanio",
    "cooper bednarz бондар bottcher fassbinder kufer tonnelier", "fisherman rybak рыбак рибалк fischer pecheur piscator pescador pescator", "sailor mariner seaman marynarz матрос моряк matrose seemann nauta marinheir marinaio", "shepherd pasterz owczarz пастух чабан schafer hirte",
    "forester gamekeeper lesnicz gajowy лесник леснич лісник лісничий forster jager", "potter garncarz гончар topfer figulus", "miner gornik шахтер шахтар горняк гірник bergmann mineur",
    "coachman carter furman woznica кучер извозчик візник ямщик kutscher fuhrmann cocher", "tanner currier garbarz кожевник гарбар кушнір gerber tanneur furrier kusnierz скорняк kurschner"))
# These forms of one given name share too few letters for a comparison.
SAME_NAMES = {name: n for n, names in enumerate((
    "george georg georgius jerzy jiri jorge giorgio jurgen georges yuri yurii георгии егор юрии юріи", "adalbert wojciech vojtech albert albrecht воитех", "john jan johann johannes joannes ioannes johannis joannis hans jean juan joao giovanni ivan iwan jack jno иван іван ян иоанн",
    "james jakub jacob jacobus iacobus jacobi jacques jaime diego giacomo yankel jankiel jim яков якив яків иаков", "william wilhelm guillaume guillermo gulielmus guglielmo vilem bill вильгельм", "elizabeth elisabeth elzbieta isabel isabella betty bess lizzie lisa елизавета елисавета erzsebet",
    "stephen steven stefan stephan szczepan etienne istvan esteban степан стефан", "lawrence laurence wawrzyniec laurentius lorenz лаврентии", "joseph jozef josef osip yosyp osyp giuseppe jose joe иосиф осип иосип", "theodore teodor theodor fedor fyodor fedir федор федір теодор",
    "hedwig jadwiga", "andrew andrzej andreas andre andrei андреи андріи", "charles karl karol carolus carl carlo", "louis ludwig ludwik luigi ludovicus aloysius alojzy", "matthew mateusz matthias maciej matthaus matthaeus matvei matvii matwiej матвеи матвіи", "nicholas mikolaj nikolaus nicolaus nikolai mykola klaus claus николаи микола",
    "giles idzi aegidius", "hyacinth jacek", "blaise blazej blasius", "basil wasyl vasily vasyl basilius василии василь bazyli", "agnes agnieszka inez jagna", "anna ann anne hanna ganna nancy анна ганна", "eve eva ewa ева єва", "mary maria marie marya polly molly мария маріа",
    "sophia zofia sophie zosia софия софіа", "helen helena elena olena ilona nelly елена олена алена", "gregory grzegorz gregorius hryhorii григории григоріи", "michael michal mikhail miguel михаил михаило", "simon szymon semen семен симон", "catherine katarzyna katharina ekaterina kateryna kasia kate екатерина катерина",
    "tekla thekla фекла текла", "eugene evgeny yevhen евгении", "elias eliasz elijah ilya illia илья ілля", "irene irena irina yaryna ирина ярина", "timothy tymoteusz timofei tymofii", "gabriel gavriil havrylo гавриил", "moses mojzesz moshe moisei moise", "isaac izaak itzhak icek", "solomon salomon szlama shlomo",
    "rebecca rywka rivka", "leah lea laja", "chaim hyman", "baruch berek", "henry heinrich henryk enrico henricus jindrich harry", "gottlieb bogumil teofil theophil", "christopher krzysztof christoph kristof", "susan zuzanna susanna", "maurice moritz maurycy", "denis denys dionizy dionysius",
    "eudokia evdokia yavdokha avdotya евдокия явдоха авдотя", "xenia ksenia aksinia oksana ксения аксиня оксана", "agatha agafia hafia агафия гафия", "margaret malgorzata margarete peggy", "sarah sara sura sally", "robert bob", "richard ryszard dick", "frederick friedrich fryderyk fritz", "stanislaw stanislaus staszek", "afanasy opanas panas афанасии панас опанас",
    "lukerya glikeria лукеря гликерия", "peter piotr petrus pierre pedro petro pietro петр петро", "paul pawel paulus pablo paolo pavlo павел павло", "francis franz franciszek franciscus francesco frank франц", "adam адам", "alexander aleksander александр олександр", "alexius aleksy алексеи олексіи",
    "roman роман", "daniel danylo даниил данило", "maxim максим", "nikita никита микита", "ignatius ignacy игнатии гнат", "natalia наталья наталия наталія", "tatiana tetiana татьяна тетяна", "barbara varvara варвара", "martha marfa марфа", "daria дарья дария дарія", "praskovia paraskeva прасковья параскева параска")) for name in names.split()}
PLACE_WORDS = set("in at near from into on aboard the w we z ze pod koło przy do в во из у під з із зі зі біля возле под im am aus zu bei nahe à en près".split())
OF_WORDS = {"of", "de", "du", "von", "des"}
GERMAN_WORDS = {"der", "des", "dem", "von", "und"}  # German writes each noun with a capital.
NO_NAMES = {"nn", "xx", "xxx", "unknown", "illegible", "nieznany", "nieznana", "unbekannt", "неизвестно", "невідомо"}
# A record can name several people in one of these roles, and the summary can give another one.
SHARED_ROLE_RE = re.compile(
    r"witness|god|sponsor|informant|brother|sister|sibling|child|grand|neighbo|relat|cousin|swiad|kum|brat|siostr|dzie|wnu|свид|свід|восприем|кум|брат|сестр|дет|діт|внук|внуч|онук|хрещ|zeug|pat|bruder|schwest|kind|enkel|temoin|enfant|testig|herman|hij"
    r"|filh|figli|net[oa]|niet|bisn|nipot|irma|fratell|sorell|padrin|madrin|testem|testimon|comadre|compadre|ti[oa]s?$|zi[oa]$|prim[oa]|sobrin|afilhad|ahijad|entead|cunhad|cunad")

CHILD_ROLE_RE = re.compile(r"son|dau|syn|cork|сын|доч|син|sohn|tochter|fils|fille")
HIS_OR_HER = set("his her their jego jej ich его ее их його її їх sein seine ihr ihre son sa".split())


class ReadWord(NamedTuple):
    key: str
    shown: str
    sure: bool  # Without a question mark or square brackets.
    joined: bool  # No comma or other mark stands before it.


def read_words(text: str) -> list[ReadWord]:
    """Split a reading or a quotation into words. P[eter] gives Peter, and Peter[?] gives an unsure word."""
    text = re.sub(r"[*_`]+", "", unicodedata.normalize("NFC", shown_text(text)))
    text = re.sub(r"\s?[\[(]\s?sic\s?!?\s?[\])]", "\x01", text, flags=re.I)
    text = re.sub(r"(?<=\w)[\[<(](\w{1,20})[\]>)]|[\[<(](\w{1,20})[\]>)](?=\w)", lambda m: m[1] or m[2], text)
    text = re.sub(r"\[([^\[\]]{1,60})\]", lambda m: re.sub(r"(\w+)", "\\1\x01", m[1]), text)
    text = re.sub(r"(?<=\w)\s?[\[(]?\?{1,3}[\])]?", "\x01", text)
    words, joined = [], False
    for m in READ_WORD_RE.finditer(text):
        if m["mark"]:
            joined = False
            continue
        key = _fold(m["word"])
        if number := re.fullmatch(r"([0-9]{1,18})(?:st|nd|rd|th|go|ego|го|и|ter|er|e)?", key):
            key = str(int(number[1]))
        words.append(ReadWord(key, m["word"], not m["doubt"], joined))
        joined = True
    return words


@lru_cache(maxsize=4096)
def trade_of(word: str) -> int:
    """Return the line of TRADES for a folded word, also with a short ending, or -1."""
    return next((n for n, stems in enumerate(TRADES) if word.startswith(stems) and any(word.startswith(stem) and len(word) - len(stem) < 5 for stem in stems)), -1)


def comparable(a: str, b: str) -> bool:
    """Say whether two folded words are two numbers, or two words in one script."""
    return a.isdecimal() == b.isdecimal() and (a.isdecimal() or ("a" <= a[0] <= "z") == ("a" <= b[0] <= "z"))


@lru_cache(maxsize=8192)
def one_word(a: str, b: str) -> bool:
    """Say whether two folded words can be spellings, forms or short forms of one word."""
    if a == b:
        return True
    if not comparable(a, b) or a.isdecimal():
        return False
    if trade_of(a) >= 0 and trade_of(b) >= 0:
        return trade_of(a) == trade_of(b)
    if event_word(a) and event_word(b):
        return event_word(a) == event_word(b)
    if a.startswith(b) or b.startswith(a):
        return True
    if KIN_WORD_RE.fullmatch(a) or KIN_WORD_RE.fullmatch(b):
        return a[:3] == b[:3] and len(os.path.commonprefix((a, b))) >= min(len(a), len(b)) - 2  # Godfather is not godmother.
    short, long = sorted((a, b), key=len)
    if a[0] == b[0] and 1 < len(short) < 6:
        letters = iter(long)
        if all(letter in letters for letter in short):
            return True  # Wm, Thos and Chas.
    # A name can have an ending in the reading, such as Jana for Jan.
    names = [next((SAME_NAMES[word[:size]] for size in range(len(word), max(2, len(word) - 3), -1) if word[:size] in SAME_NAMES), None) for word in (a, b)]
    return names[0] is not None and names[0] == names[1] or SequenceMatcher(None, _plain_vowels(a), _plain_vowels(b), autojunk=False).ratio() >= 0.55


class ReadRow:
    """All words of an artifact row and its readings, counted once."""

    def __init__(self, words: list[ReadWord], text: str) -> None:
        self.words = words
        self.keys = {word.key for word in words}
        self.counts = Counter(word.key for at, word in enumerate(words) if not month_beside(words, at))
        self.names = {word.key for word in words if word.shown[0].isupper() and len(word.key) > 2}
        self.calendars = bool(CALENDAR_WORD_RE.search(text))


def month_beside(words: list[ReadWord], at: int) -> int:
    """Return the number of a month that stands beside a number, or 0."""
    return month_number(words[at].key) if any(0 <= near < len(words) and words[near].key.isdecimal() for near in (at - 1, at + 1)) else 0


@lru_cache(maxsize=16384)
def kin_word(shown: str) -> bool:
    """Say whether a word of a quotation names a relative. Filho and Neto at the end of a name do so too, and then the comparison says less."""
    return bool(KIN_WORD_RE.fullmatch(shown) or ROMANCE_KIN_WORD_RE.fullmatch(shown))


@lru_cache(maxsize=16384)
def plain_word(shown: str, key: str) -> bool:
    """Say whether a word is no name, such as a relative, a title or a trade."""
    return bool(not shown[0].isupper() or key in TITLE_WORDS or kin_word(shown) or KIN_WORD_RE.fullmatch(key) or event_word(shown) or trade_of(key) >= 0)


class ReadingMatch:
    """Compare a quotation, word by word, with a stretch of a saved reading.

    `equal` counts the words that agree, and `faults` holds the names, numbers and trades that differ. An added or a missing word is no fault,
    because a summary can be shorter than the record. The rules prefer silence: another person, another role, a translation or a second date gives no fault.
    """

    def __init__(self, quote: list[ReadWord], reading: list[ReadWord], known: Callable[[], set[str]], row: ReadRow, calendars: bool) -> None:
        self.texts = quote, reading
        self.known, self.calendars = known, calendars
        self.same: dict[int, int] = {}
        self.pairs: list[tuple[int, int]] = []
        self.equal, self.faults = 0, []
        replaced: list[int] = []
        for kind, a, b, c, d in SequenceMatcher(None, [word.key for word in reading], [word.key for word in quote], autojunk=False).get_opcodes():
            if kind == "equal":
                self.same.update(zip(range(c, d), range(a, b)))
            elif kind == "replace":
                replaced.extend(range(c, d))
                if b - a == d - c or b - a > d - c and (c == 0 or d == len(quote)):  # The reading goes on before and after the quotation.
                    self.pairs.extend(zip(range(c, d), range(b - d + c, b) if c == 0 else range(a, b)))
                else:
                    ours, theirs = [i for i in range(c, d) if trade_of(quote[i].key) >= 0], [j for j in range(a, b) if trade_of(reading[j].key) >= 0]
                    self.pairs.extend(zip(ours, theirs) if len(ours) == len(theirs) == 1 else ())
        for i, j in self.pairs:
            month, other = self.month(0, i), self.month(1, j)
            if month == other if month and other else one_word(quote[i].key, reading[j].key):
                self.same[i] = j
        self.pairs = [(i, j) for i, j in self.pairs if i not in self.same and comparable(quote[i].key, reading[j].key)]
        support = len(self.same) + sum(word.key in row.keys for i, word in enumerate(quote) if i not in self.same)
        if len(self.same) < 3 or len(self.same) * 2 < len(quote) or support * 5 < len(quote) * 3:
            return
        self.equal = len(self.same)
        if not self.pairs:
            return
        # A translation agrees in names and numbers only.
        common = [i for i, word in enumerate(quote) if self.plain(word) and word.key.isalpha() and trade_of(word.key) < 0 and not self.month(0, i)]
        if len(self.pairs) > 4 or 2 * sum(i in replaced and i not in self.same for i in common) > sum(i in self.same for i in common):
            return
        dates = Counter(self.near(0, i, -1) for i, j in self.pairs if self.month(0, i) and self.month(1, j) or quote[i].key.isdecimal() and reading[j].key.isdecimal())
        named = {(i, j): self.other_name(i, j) for i, j in self.pairs}
        if -1 in named.values() or max(dates.values(), default=0) > 1:  # Another day and another month show another entry, such as that of a brother.
            return
        named = {pair for pair, found in named.items() if found}
        faults = [pair for pair in self.pairs if quote[pair[0]].sure and reading[pair[1]].sure and (pair in named or self.other_number(*pair) or self.other_trade(*pair, named))]
        if not faults:
            return
        # Another part of the row can hold the word too, such as a second date. The quotation can also hold the word of the reading at another place.
        used = Counter(quote[i].key for i in self.same if not self.month(0, i))
        rest = [word for i, word in enumerate(quote) if i not in self.same]
        faults = [(i, j) for i, j in faults if not (
            row.counts[quote[i].key] > used[quote[i].key] or any(word.key == reading[j].key for word in rest)
            or (i, j) in named and (any(row.counts[key] > used[key] and one_word(quote[i].key, key) for key in row.names)
                                    or any(word.shown[0].isupper() and len(word.key) > 2 and one_word(reading[j].key, word.key) for word in rest))
            or self.month(0, i) and row.counts[str(self.month(0, i))] > used[str(self.month(0, i))]
            # A wife can stand under the name of her father or of her husband.
            or (i, j) in named and any(key in keys and key not in GIVEN_NAMES and key not in SAME_NAMES for key, keys in ((quote[i].key, row.keys), (reading[j].key, {word.key for word in quote}))))]
        # The same person must stand in both texts. Else the quotation can show a part that the summary leaves out.
        changed = {self.group(0, i) for i, word in enumerate(quote) if i not in self.same and word.key not in row.keys and not self.plain(word)}
        if any(self.group(0, i) not in changed and not self.plain(quote[i]) and not self.place(0, i) and (
                quote[i].key in known() or self.beside_name(0, i) or i + 1 < len(quote) and kin_word(quote[i + 1].shown)) for i in self.same):
            self.faults = [(quote[i].shown, reading[j].shown) for i, j in faults]

    def month(self, side: int, at: int) -> int:
        return month_beside(self.texts[side], at)

    @staticmethod
    def plain(word: ReadWord) -> bool:
        return plain_word(word.shown, word.key)

    def surname(self, side: int, at: int) -> bool:
        """Say whether a trade is a surname, as in "Jan Smith"."""
        words = self.texts[side]
        return at > 0 and words[at].joined and trade_of(words[at].key) >= 0 and words[at].shown[0].isupper() and not self.plain(words[at - 1])

    def beside_name(self, side: int, at: int) -> bool:
        """Say whether another name stands beside the word without a comma, as in "Peter Mill"."""
        words = self.texts[side]
        return at > 0 and words[at].joined and not self.plain(words[at - 1]) or at + 1 < len(words) and words[at + 1].joined and not self.plain(words[at + 1])

    def group(self, side: int, at: int) -> int:
        """Return the place of the first word of a name such as "Peter Mill"."""
        words = self.texts[side]
        while at and words[at].joined and words[at].shown[0].isupper() and not self.plain(words[at - 1]):
            at -= 1
        return at

    def place(self, side: int, at: int) -> bool:
        words, at = self.texts[side], self.group(side, at)
        kin = at - 2 - (at > 2 and words[at - 2].key.startswith("legitim"))
        return at > 0 and (words[at - 1].key in PLACE_WORDS or words[at - 1].key in OF_WORDS and not (at > 1 and (kin_word(words[kin].shown) or event_word(words[at - 2].shown))))

    def other_name(self, i: int, j: int) -> int:
        """Return 1 for another name of the same person, 0 for words that say nothing, and -1 if the two texts can tell of two people."""
        quote, reading = self.texts
        ours, theirs = quote[i], reading[j]
        if any(self.plain(word) and not self.surname(side, at) or not word.key.isalpha() or len(word.key) < 2 or word.key in NO_NAMES for side, at, word in ((0, i, ours), (1, j, theirs))) or self.month(0, i) or self.month(1, j) or self.place(0, i) or self.place(1, j):
            return 0
        german = not GERMAN_WORDS.isdisjoint(word.key for word in (*quote, *reading))
        capitals = sum(word.shown[0].isupper() for word in quote) * 3 > len(quote) * 2
        for side, at, key in ((0, i, ours.key), (1, j, theirs.key)):
            if self.known().isdisjoint({key} if german else {key, key[:-1], key[:-2]}) and (german or capitals or not self.beside_name(side, at)):
                return -1
        first, other = self.group(0, i), self.group(1, j)
        role, other_role = (next((at for at in range(at - 1, max(-1, at - 5), -1) if kin_word(words[at].shown) or KIN_WORD_RE.fullmatch(words[at].key)), None) for words, at in ((quote, first), (reading, other)))
        if role is None and other_role is None:
            # Two children of one father can stand on one page. Only the same date shows that the entry is the same.
            numbers = [at in self.same for at, word in enumerate(quote) if word.key.isdecimal() or self.month(0, at)]
            whole = first + 1 < len(quote) and self.group(0, first + 1) == first and not any(self.group(0, at) == first for at in self.same)
            return 1 if numbers and all(numbers) and not whole else -1
        if role is None or other_role is None or self.same.get(role) != other_role:
            return -1
        # "Filho de" and "filho legitimo de" name a parent.
        after_role = role + 1 + bool(quote[role + 1].key.startswith("legitim") and role + 2 < len(quote))
        if quote[after_role].key in OF_WORDS or quote[after_role].key == "di":
            return 1
        if CHILD_ROLE_RE.match(quote[role].key):
            # "Ada, córka Jana" names the father, and "jego córka Ada" or "córka Ada, 5" names one of the children.
            after = next((word for word in quote[i + 1:] if not word.joined or self.plain(word)), None)
            return int(not re.match("son|dau", quote[role].key) and quote[role - 1].key not in HIS_OR_HER and any(not self.plain(word) for word in quote[max(0, role - 2):role]) and not (after and after.key.isdecimal()))
        return 0 if any(SHARED_ROLE_RE.match(word.key) for word in quote[max(0, role - 1):role + 1]) else 1

    def owner(self, side: int, at: int, step: int = -1) -> int | None:
        """Return the nearest name or relative before a word, to which the word belongs."""
        words = self.texts[side]
        return next((near for near in range(at + step, -1 if step < 0 else len(words), step) if not self.month(side, near) and (
            kin_word(words[near].shown) or not self.plain(words[near]) and not self.place(side, near))), None)

    def same_owner(self, i: int, j: int, named: Iterable[tuple[int, int]] = ()) -> bool:
        ours, theirs = self.owner(0, i), self.owner(1, j)
        if ours is None and theirs is None:
            ours, theirs = self.owner(0, i, 1), self.owner(1, j, 1)
        return ours is not None and (self.same.get(ours) == theirs or (ours, theirs) in named)

    def other_trade(self, i: int, j: int, named: Iterable[tuple[int, int]]) -> bool:
        trade, other = trade_of(self.texts[0][i].key), trade_of(self.texts[1][j].key)
        return trade >= 0 and other >= 0 and trade != other and not (self.surname(0, i) and self.surname(1, j)) and self.same_owner(i, j, named)

    def near(self, side: int, at: int, step: int) -> int | None:
        """Return the first word before or after a date or a number."""
        words, at = self.texts[side], at + step
        while 0 <= at < len(words) and (words[at].key.isdecimal() or self.month(side, at)):
            at += step
        return at if 0 <= at < len(words) else None

    def other_number(self, i: int, j: int) -> bool:
        """Say whether two numbers or months differ and stand at the same place of the same date, age or entry."""
        quote, reading = self.texts
        a, b = quote[i].key, reading[j].key
        if not (self.month(0, i) and self.month(1, j)) and not (a.isdecimal() and b.isdecimal() and (len(a) == 4) == (len(b) == 4)):
            return False
        before, before_there, after, after_there = self.near(0, i, -1), self.near(1, j, -1), self.near(0, i, 1), self.near(1, j, 1)
        follows = after in self.same and self.same[after] == after_there
        if before is None and not follows or before is not None and (self.same.get(before, -1) != before_there or quote[before].key[0] != reading[before_there].key[0]):
            return False
        if after is not None and not follows and (event_word(quote[after].shown) or after_there is not None and event_word(reading[after_there].shown)):
            return False
        # A record gives the day of birth and the day of baptism.
        there = set(self.same.values())
        if any(event_word(quote[at].shown) and at not in self.same for at in range(max(0, i - 6), i)) or any(event_word(reading[at].shown) and at not in there for at in range(max(0, j - 6), j)):
            return False
        if a.isdecimal() and 10 <= abs(int(a) - int(b)) <= 13 and max(int(a), int(b)) < 32 and self.calendars:  # The day of the other calendar.
            return False
        return self.same_owner(i, j)


def compare_reading(quote: list[ReadWord], reading: list[ReadWord], known: Callable[[], set[str]], row: ReadRow, calendars: bool) -> tuple[int, list[tuple[str, str]]]:
    """Find the stretch of a saved reading that fits a quotation best. Return the number of equal words, and the names, numbers and trades that differ."""
    wanted, size = {word.key for word in quote}, len(quote) + max(4, len(quote) // 3)
    counts = [0, *accumulate(word.key in wanted for word in reading)]
    scores = [counts[min(start + size, len(reading))] - counts[start] for start in range(max(1, len(reading) - size + 1))]
    limit = max(scores) - 1
    if (limit + 1) * 5 < len(quote) * 2:
        return 0, []
    starts: list[int] = []
    for start, score in enumerate(scores):
        if score >= limit and (not starts or start >= starts[-1] + len(quote) // 2 + 1) and len(starts) < 8:
            starts.append(start)
    found = [ReadingMatch(quote, reading[start:start + size], known, row, calendars) for start in starts]
    best = max(found, key=lambda match: (match.equal, -len(match.faults)))
    return best.equal, best.faults


def quotation_warnings(
    name: str, lines: list[str], numbers: Iterable[int], artifact_by_id: dict[str, dict[str, str]], regions: Iterable[dict[str, str]],
    persons: Iterable[dict[str, str]], living: Iterable[dict[str, str]],
) -> list[str]:
    """Question a quotation of five words or more that fits the saved reading of its artifact, but gives another name, number or trade."""
    if not any(mark in line for line in lines for mark in '"“„«‘'):
        return []
    paragraphs: list[list[tuple[str, int]]] = [[]]
    fence, commented = "", False
    for line, number in zip(lines, numbers):
        text = line
        if commented or "<!--" in text:
            text, rest = "", line
            while rest:
                shown, mark, rest = rest.partition("-->" if commented else "<!--")
                text += "" if commented else shown + " "
                commented = commented != bool(mark)
        text = re.sub(r"^\s{0,8}(?:>\s?){1,5}", "", text).strip()
        if text[:3] in {"```", "~~~"} and (not fence or fence == text[:3]):
            fence = "" if fence else text[:3]
            text = ""
        if fence or not text or re.match(r"[|#]|[-*+]\s|\d{1,3}[.)]\s", text):
            paragraphs.append([])
        if text and not fence:
            paragraphs[-1].append((text, number))
            if text[0] in "|#":
                paragraphs.append([])

    @lru_cache(maxsize=None)
    def known() -> set[str]:
        return GIVEN_NAMES | SAME_NAMES.keys() | {word for person in persons for label in written_names(person) for word in _fold(label).replace("-", " ").split() if len(word) > 2} - SURNAME_JOINS

    @lru_cache(maxsize=None)
    def private_words() -> set[str]:
        return {word.key for person in living for label in written_names(person) for word in read_words(label)}

    @lru_cache(maxsize=None)
    def private_forms() -> set[str]:
        return name_words(living)

    def can_name_living(text: str) -> bool:
        """Say whether a word of a quotation can be the name of a living person, also in another case or language."""
        return holds_name(text, private_forms()) or any(one_word(word.key, name) for word in read_words(text) for name in private_words())

    def private_numbers(aid: str, quote: str, *numbers: str) -> bool:
        """Say whether the numbers can date a person of the record who is living. Without person_ids, a name in the quotation decides."""
        people = set(split_ids(artifact_by_id[aid].get("person_ids", "")))
        if not people:
            return can_name_living(quote)
        return keeps_private([possibly_living(person) for person in living if person["person_id"] in people], quote, artifact_by_id[aid].get("record_date", ""), *numbers)

    @lru_cache(maxsize=None)
    def regions_of() -> dict[str, list[dict[str, str]]]:
        found: dict[str, list[dict[str, str]]] = {}
        for region in regions:
            found.setdefault(region.get("artifact_id", ""), []).append(region)
        return found

    @lru_cache(maxsize=None)
    def readings(aid: str) -> tuple[list[tuple[str, list[ReadWord]]], ReadRow | None]:
        """Return the saved readings of an artifact, each with its place, and all words of its row. The other fields of the row have no place."""
        row = artifact_by_id[aid]
        texts = [("its summary in artifact-register.csv", row.get("summary", ""))] + [
            ("its reading in artifact-region.csv", region.get(field, "")) for region in regions_of().get(aid, ()) for field in ("reading", "translation")]
        found = [(place, words) for place, text in texts if text.strip() and len(words := read_words(text[:60_000])) > 2]
        if not found:
            return [], None
        fields = " ; ".join(row.get(field, "")[:5000] for field in (
            "source_title", "names_as_written", "record_date", "place_as_written", "archival_reference", "reliability_notes", "access_notes"))
        found.append(("", read_words(fields)))
        return found, ReadRow([word for _, words in found for word in words], " ; ".join([fields, *(text[:5000] for _, text in texts)]))

    def cited(text: str) -> list[str]:
        return list(dict.fromkeys(word for word in re.findall(r"[\w-]+", text.translate(DASH_FOLD)) if word in artifact_by_id))

    warnings = []
    for paragraph in paragraphs:
        text = " ".join(part for part, _ in paragraph)
        if not any(mark in text for mark in '"“„«‘') or not cited(text):
            continue
        calendars = bool(CALENDAR_WORD_RE.search(text))
        quotes = list(QUOTED_RE.finditer(text))
        # The dots inside a quotation end no sentence of the report.
        masked = QUOTED_RE.sub(lambda m: "\x02" * len(m[0]), text)
        ends = [m.end() for m in re.finditer(r"[.!?][*_]{0,3}\s+", masked) if masked[m.end():m.end() + 1].isupper() or masked[m.end():m.end() + 1] == "\x02"]
        last = 0
        for n, quote in enumerate(quotes):
            words_of_quote = next(filter(None, quote.groups()))
            beside = AFTER_QUOTE_RE.match(masked, quote.end())
            before, last = last, beside.end() if beside else quote.end()
            if len(words_of_quote) < 15:
                continue
            at = bisect_right(ends, quote.start())
            start, at = max(quote.start() - 1000, ends[at - 1] if at else 0), bisect_left(ends, quote.end())
            end = min(quote.end() + 1000, ends[at] if at < len(ends) else len(masked))
            sentence = masked[start:end]
            sources = cited(beside[1]) if beside else []
            if not sources and not OTHER_VOICE_RE.search(sentence):
                # An ID after the next quotation belongs to that one.
                sources = cited(masked[max(start, before):quote.start()] + (" " + masked[quote.end():end] if n + 1 == len(quotes) or quotes[n + 1].start() >= end else ""))
            if len(sources) != 1 or MISREAD_RE.search(sentence):
                continue
            aid = sources[0]
            saved, row = readings(aid)
            for part in ELLIPSIS_RE.split(words_of_quote) if saved else ():
                words = read_words(part)
                faults: list[tuple[str, str, str]] = []
                for at in range(0, len(words), 60):  # A long quotation goes in pieces, so the comparison stays fast.
                    piece = words[at:at + 60]
                    if len(piece) < 5:
                        continue
                    found = [(*compare_reading(piece, reading, known, row, row.calendars or calendars), place) for place, reading in saved]
                    best = max(equal for equal, _, _ in found)
                    # One reading without a fault is enough, and so is the title of the record.
                    if best and all(place and differ for equal, differ, place in found if equal == best):
                        faults.extend((*pair, place) for equal, differ, place in found if equal == best for pair in differ)
                        break
                if not faults:
                    continue
                offset, number = 0, paragraph[0][1]
                for line, at_line in paragraph:
                    if offset > quote.start():
                        break
                    offset, number = offset + len(line) + 1, at_line
                place = faults[0][2]
                faults = [fault for fault in dict.fromkeys(faults) if fault[2] == place][:3]
                hidden = clean_text(words_of_quote) != " ".join(words_of_quote.split()) or any(re.search("[0-9]{5}", word) or can_name_living(word) for fault in faults for word in fault[:2]) or (
                    any(re.search("[0-9]", word) for fault in faults for word in fault[:2]) and private_numbers(aid, words_of_quote, *(word for fault in faults for word in fault[:2])))
                ours, theirs = (", ".join(f'"{fault[side][:40]}"' for fault in faults) for side in (0, 1))
                warnings.append(f"{name}:{number}: the quotation beside {aid} gives "
                                + (f"another name or number than {place}" if hidden else f"{ours}, but {place} gives {theirs}")
                                + ". Compare both with the record, and correct the wrong one.")
                break
    return warnings


DIGIT_RUN_RE = re.compile(r"[0-9](?:[ ().\u00a0/\u2011\u2013-]{0,3}[0-9]){5,20}")
# "Contacto: 912 345 678". The patterns of build_pdf.py know the English and the French word.
CONTACT_PHONE_RE = re.compile(r"(?<![^\W_])(?:conta(?:ct|t|tt)[oi]s?|kontakt|контакт\w{0,2})[^\w\n]{1,4}\+?[0-9](?:[ ().-]{0,2}[0-9]){8,13}(?![0-9])", re.I)
CONTACT_WORD_RE = re.compile(
    r"(?<![^\W_])(?:tel|tél|telef|télé|telem|phone|mobil|móvil|cell|handy|fax|gsm|whats|viber|signal|conta[ct]|kontakt|контакт|kom(?:órk|\.)|puh|tlf|тел|моб|факс|nif\b|cpf\b|nip\b|niss\b|dni\b|pesel|ssn\b|social|pass|pasz|pasa|cart|bilhete|contribuinte|identi"
    r"|dow[oó]d|документ|паспорт|снилс|инн\b|іпн\b|documento|cédula|gedmatch|23andme|dna|днк|adn\b|kit\b|codice)|\+\s?[0-9]|[☎☏✆📞📱]", re.I)
# Each address, link and path that contact_note looks for holds one of these.
CONTACT_SIGNS = (
    "@", "[at]", "(at)", "/users/", "\\users\\", "/home/", "documents and settings", "dropbox", "drive.google", "docs.google", "photos.google", "gemini", "notebooklm", "goo.gl", "1drv", "onedrive", "sharepoint", "icloud", "yadi.", "yandex",
    "cloud.mail", "we.tl", "wetransfer", "mega.", "chatgpt", "openai", "claude.ai", "grok", "copilot", "rlkey=", "resourcekey=", "ticket=", "tel:", "sms:", "wa.me")


def contact_note(name: str, text: str) -> list[str]:
    """Give the lines of contact details and private links in a Markdown report, without their text. The patterns are those of build_pdf.py."""
    for sign, codes in (("@", ("%40", "&#64;", "&#x40;", "&commat;")), ("+", ("%2B", "%2b"))):
        for code in codes:
            text = text.replace(code, sign)
    low, lines = text.lower(), text.split("\n")
    asked = {text.count("\n", 0, match.start()) for sign in CONTACT_SIGNS if sign in low for match in re.finditer(re.escape(sign), text, re.I)}
    for n, line in enumerate(lines):
        if DIGIT_RUN_RE.search(line) and (runs := DIGIT_RUN_RE.findall(FIND_DATE_RE.sub(" | ", line))) and (
                any(sum(map(str.isdecimal, run)) > 8 for run in runs) or CONTACT_WORD_RE.search(line) or n and CONTACT_WORD_RE.search(lines[n - 1])):
            asked.add(n)
    if not asked:
        return []
    if __package__:
        from . import build_pdf
    else:
        import build_pdf
    # The line before can hold the word that explains a number.
    text = "\n".join(line if {n, n + 1} & asked else "" for n, line in enumerate(lines))
    plain = build_pdf.URL_RE.sub(lambda url: " " * len(url[0]), text)
    links = [(match.start(), urllib.parse.unquote(urllib.parse.unquote(match[0]))) for match in build_pdf.URL_RE.finditer(text)]
    found = {
        "an email address": [match.start() for pattern in (build_pdf.EMAIL_RE, build_pdf.WRITTEN_AT_RE) for match in pattern.finditer(plain)],
        "a phone number": build_pdf.find_phones(plain) + [match.start() for pattern in (CONTACT_PHONE_RE, re.compile(r"(?:tel|sms):\+?[0-9]|//(?:www\.)?wa\.me/[0-9]")) for match in pattern.finditer(text)],
        "a tax, identity or DNA kit number": build_pdf.identity_places(text),
        "a link to a shared folder, file or chat": [at for at, url in links if any(pattern.search(url) for pattern in (build_pdf.SHARE_LINK_RE, build_pdf.SHARE_KEY_RE, build_pdf.AI_CHAT_RE))],
        "a path with a user name": [match.start() for match in build_pdf.HOME_PATH_RE.finditer(plain)],
    }
    shown = [f"{what} ({'line' if len(places) == 1 else 'lines'} {', '.join(map(str, places))})" for what, starts in found.items()
             if (places := sorted({text.count("\n", 0, at) + 1 for at in starts}))]
    return [f"{name}: the report can hold {' and '.join(filter(None, (', '.join(shown[:-1]), shown[-1])))}. Take out what belongs to a living person before you share the report."] if shown else []


# "Her birth certificate was issued in 2024" gives no birth. The line stands before the birth word.
BIRTH_PAPER_RE = re.compile(
    r"\b(?:certi\w+|akt\w*|act[ea]|atto|partida|registr?o|assento|odpis\w*|metryk\w*|свидетельств\w*|свідоцтв\w*|запис\w*)\s(?:\w{1,3}\s)?\||\|\w{1,12}(?:urkunde|\s(?:certificate|record|registration|entry))\b", re.I)


def born_to_kin(before: str, person: dict[str, str]) -> bool:
    """Say whether the words before a birth name a relative, as in "Her mother was born". "Helena, daughter of Rui," and "the daughter Helena" name the person."""
    before = re.split(r"[.;\n]", before)[-1]
    own = {person["person_id"].casefold(), *re.findall(r"\w+", person.get("preferred_label", "").casefold())}
    before = re.sub(r"([\w-]{1,40})\s?(?:\([^()]{1,80}\)|,[^,]{1,80},)", lambda m: m[1] if m[1].casefold() in own else m[0], before)
    kin = next((match for pattern in (KIN_WORD_RE, ROMANCE_KIN_RE) for match in pattern.finditer(before) if not re.match(r"her|him|them|marri|wed", match[0], re.I)), None)
    return bool(kin) and not ((rest := re.findall(r"[\w-]+", before[kin.end():].casefold())) and rest[0] in own)


def doubtful_claims(rows: Iterable[Row], person_by_id: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
    """Return claims for the privacy review from rows with a cell too many: each living person in any cell, with the text before the comma and the whole text."""
    found = {}
    for row in rows:
        people = [pid for cell in row.cells for pid in split_ids(cell) if possibly_living(person_by_id.get(pid, {"living_status": "deceased"})) == "living"]
        whole = " ".join(cell for cell in row.cells if not ROW_ID_RE.fullmatch(cell))
        for cid in {row.get("claim_id", ""), *(cell for cell in row.cells if re.fullmatch(r"[^\W\d_]{1,9}-?[0-9]{1,9}", cell))} - {"", *people} if people else ():
            found[cid] = dict(subject_person_ids=";".join(people), claim_text=row.get("claim_text", ""))
            # The key with a space is no ID that a report can cite.
            found.update({f"{cid} {n} {pid}": dict(subject_person_ids=pid, claim_text=text) for pid in people for n, text in enumerate((row.get("claim_text", ""), whole))})
    return found


def doubtful_events(rows: Iterable[Row], person_by_id: dict[str, dict[str, str]]) -> list[dict[str, str]]:
    """Return birth events for the privacy review from rows with a cell too many."""
    return [dict(person_ids=pid, event_type="birth", date_as_written=", ".join(cell for cell in row.cells if not ROW_ID_RE.fullmatch(cell)))
            for row in rows if any(event_kind(cell)[0] == "birth" for cell in row.cells) for cell in row.cells for pid in split_ids(cell) if pid in person_by_id]


def birth_dates_note(
    name: str, text: str, claim_by_id: dict[str, dict[str, str]], person_by_id: dict[str, dict[str, str]], events: Iterable[dict[str, str]], stays: Callable[[str], str], known_ids: set[str],
) -> list[str]:
    """Give the lines where a report dates the birth of a person with the status living, by the ID of the person or of a claim. Never give the date."""
    living = {pid for pid, row in person_by_id.items() if possibly_living(row) == "living"}
    living |= {pid for pid in person_by_id if stays(pid) in living}
    days: dict[str, set[tuple[int, int, int]]] = {}
    years: dict[str, set[str]] = {}

    def without_ids(said: str) -> str:
        """Blank the IDs of the registers, because P-1948 is no year. MAY-1948 is a date."""
        return re.sub(r"[\w-]+", lambda m: " " * len(m[0]) if m[0] in known_ids else m[0], said.translate(DASH_FOLD))

    for row in events if living else ():
        people = split_ids(row.get("person_ids", ""))
        if len(set(people)) == 1 and people[0] in living and event_kind(row.get("event_type", ""))[0] == "birth" and row.get("status", "").casefold() not in {"disproven", "contradicted"}:
            days.setdefault(stays(people[0]), set()).update(full_dates(row.get("date_sorted", "")) + full_dates(row.get("date_as_written", "")))
            years.setdefault(stays(people[0]), set()).update(FOUR_DIGITS_RE.findall(f"{row.get('date_sorted', '')} {row.get('date_as_written', '')}"))
    for pid in living:
        if born := person_by_id[pid].get("birth_estimate", ""):
            days.setdefault(stays(pid), set()).update(full_dates(born))
            years.setdefault(stays(pid), set()).update(FOUR_DIGITS_RE.findall(born))
    for row in claim_by_id.values() if living else ():
        people = split_ids(row.get("subject_person_ids", ""))
        if len(people) == 1 and people[0] in living and row.get("status", "").casefold() not in {"disproven", "contradicted"} and len(year := FOUR_DIGITS_RE.findall(said := without_ids(row.get("claim_text", "")))) == 1:
            # "Born 4 May 1948" in a claim counts like an event.
            if (born := next((match for match in BIRTH_WORD_RE.finditer(said) if not BIRTH_PAPER_RE.search(said[max(0, match.start() - 30):match.start()] + "|" + said[match.start():match.start() + 40])), None)) and 0 < said.index(year[0]) - born.start() < 80 and not born_to_kin(said[:born.start()], person_by_id[people[0]]):
                days.setdefault(stays(people[0]), set()).update(full_dates(said))
                years.setdefault(stays(people[0]), set()).update(year)
    if not (all_years := set().union(*years.values())):
        return []
    found: dict[str, set[int]] = {}
    start = 0
    for block in re.split(r"(\n[ \t]*(?=\n)|\n(?=[ \t]*\|))", text):
        block_start, start = start, start + len(block)
        if all_years.isdisjoint(FOUR_DIGITS_RE.findall(block)):
            continue
        row = block.lstrip()[:1] == "|"
        tags = () if row else re.finditer(r"\[[^\[\]\n]{1,200}\]", block)
        ends = [0, *(tag.end() for tag in tags if not claim_by_id.keys().isdisjoint(re.findall(r"[\w-]+", tag[0].translate(DASH_FOLD)))), len(block)]
        for n, at in enumerate(ends[:-1]):
            part = block[at:ends[n + 1]]
            if not re.search(r"[^\W\d_]{2}", re.sub(r"\[[^\[\]]*\]", "", part)):
                part = block[at:ends[min(n + 2, len(ends) - 1)]]  # The tag stands before its sentence.
            cited = re.findall(r"[\w-]+", part.translate(DASH_FOLD))
            part = without_ids(part)
            people = {stays(pid) for word in cited for pid in ([word] if word in person_by_id else split_ids(claim_by_id[word].get("subject_person_ids", "")) if word in claim_by_id else ())} & years.keys()
            for pid in people:
                place = next((match.start() for match in FIND_DATE_RE.finditer(part) if days.get(pid, set()).intersection(full_dates(match[0]))), None)
                if place is None and (year := next((match for match in FOUR_DIGITS_RE.finditer(part) if match[0] in years[pid]), None)):
                    if any(row or 0 < year.start() - born.start() < 80 and not FOUR_DIGITS_RE.search(part[born.end():year.start()]) for born in BIRTH_WORD_RE.finditer(part)):
                        place = year.start()
                if place is not None:
                    found.setdefault(pid, set()).add(text.count("\n", 0, block_start + at + place) + 1)
    shown = [f"{pid} ({'line' if len(lines) == 1 else 'lines'} {', '.join(map(str, sorted(lines)))})" for pid, lines in found.items()]
    return [f"{name}: the report gives the birth date of a living person: {'; '.join(shown)}. "
            "Take the date out before you share the report."] if found else []


def merged_in_report(name: str, lines: list[str], numbers: list[int], merged: dict[str, str]) -> list[str]:
    """Name the merged people whom a report still shows, unless the same sentence names the person who stays."""
    def stays(pid: str) -> str:
        for _ in range(9):
            pid = merged.get(pid) or pid
        return pid

    def words(line: str) -> set[str]:
        folded = _id_key(WEB_ADDRESS_RE.sub(" ", line) if "://" in line else line)
        return {word.strip("_") for word in re.findall(r"[\w-]+", folded)} | set(re.findall(r"[^\W\d_]{1,10}-?\d{1,9}", folded))

    def goes_on(line: str, following: str) -> bool:
        """Say whether an editor wrapped a sentence between these lines."""
        return bool(line.strip() and following.strip()) and not re.search(r"[.!?:|]\W{0,3}$", line) and not re.match(r"\s*(?:[|#>*+-]|\d+[.)])", following)

    keys = {_id_key(pid): pid for pid in merged}
    found: dict[str, list[int]] = {}
    for index, line in enumerate(lines):
        if not line or line.isspace():
            continue
        named = words(line)
        for key in named & keys.keys():
            others = set(named)
            if index and goes_on(lines[index - 1], line):
                others |= words(lines[index - 1])
            if index + 1 < len(lines) and goes_on(line, lines[index + 1]):
                others |= words(lines[index + 1])
            pid = keys[key]
            if not {_id_key(stays(pid)), _id_key(merged[pid])} - {key} & others:
                found.setdefault(pid, []).append(numbers[index])
    shown = [f"{pid} (line{'s' if len(places) > 1 else ''} {first_five(map(str, places))}{f', now {stays(pid)}' if merged[pid] else ''})"
             for pid, places in sorted(found.items())]
    return [f"{name} names {first_five(shown)}, but candidate_status says that another person took over the row. "
            "Name the person who stays, or say in the same sentence that both are one person."] if shown else []


NORMAL_DATE_RE = re.compile(
    r"normali[sz]ed? date|date \(?normali[sz]ed\)?|(?:iso|sorted|standard|gregorian) date|date \((?:iso|sorted)\)|date sorted|data znormalizowana|znormalizowana data"
    r"|нормализованная дата|дата \(iso\)|нормалізована дата|normalisiertes datum|datum \(iso\)|data \(iso\)")
PERSON_LABEL_RE = re.compile(r"\b(?:persons?|people|osob\w*|osób|персон\w*|особ\w*|лиц[оа]|personen\w*|individuals?)\b")
OTHER_PERSON_RE = re.compile(r"\b(?:other|witness\w*|parents?|father|mother|relatives?|god\w+|informant|inne|świad\w*|друг\w*|andere)\b")
RECORD_LABEL_RE = re.compile(r"\b(?:artifacts?|artefacts?|support\w*|contradict\w*|against|artefakt\w*|popiera\w*|sprzeczn\w*|артефакт\w*|подтвержда\w*|противореч\w*|підтвердж\w*|супереч\w*"
                             r"|belege?|widerspr\w*)\b")
OTHER_LABEL_RE = re.compile(r"\b(?:rationale|notes?|next|missing|needed|wanted|rejected|excluded|related|see|reasons?|comments?|open|check|search\w*|uwagi|примечан\w*|bemerk\w*)\b")
LEFT_OUT_RE = re.compile(r"\b(?:not|never|no longer|nie|не|ні|nicht|kein\w{0,2}|except|without|exclud\w*|reject\w*|unlike|see|cf|compare|instead|formerly|namesake|bez|без|ohne|por|vgl|siehe|см)\b", re.I)
SUPPORT_LINE_RE = re.compile(r"(?:[-*+]\s{1,3})?\*\*Supporting (?:independent )?(?:chains|artifacts|records|evidence)(?::\*\*|\*\*:)(.*)", re.I)
BARE_LABEL_RE = re.compile(r"(?:[-*+]\s{1,3})?\*\*([^*]{1,120})(?::\*\*|\*\*:)")
# "Birth registration" and "banns" give the date of another act than the event.
OTHER_ACT_RE = re.compile(r"\b(?:regist\w*|certificate|issued|copy|notice|announc\w*|obituary|banns|zapowied\w*|zgłosz\w*|odpis\w*|оглашен\w*|зарегистр\w*|aufgebot|gemeldet)\b", re.I)


# The event of a chronology row. "Marriage of a son" still brings in another person.
MARRIAGE_CELL_RE = re.compile(r"(?<![^|\s])(?:marriage|ślub|брак|шлюб|heirat)\b(?=\s*(?:[,;:|(\[]|\Z))", re.I)


def event_words(text: str) -> set[str]:
    """Return the words of a text, each also as the English type of event that it names."""
    words = set(re.findall(r"[^\W\d_]+", group_key(text)))
    return words | {kind for word in words if (kind := VITAL_WORDS.get(word) or RITE_WORDS.get(word))}


DATE_LABEL_RE = re.compile(r"\b(?:date|data|дата|datum)\b")
GRADE_LABEL_RE = re.compile(r"(?:event )?(?:status|grade)")
SEARCH_LABEL_RE = re.compile(r"(?:search )?(?:results?|outcome)|result status|wynik\w{0,3}|результат\w{0,2}|ergebnis\w{0,3}")
NAME_LABEL_RE = re.compile(
    r"(?:(?:full|preferred|person|recorded) )?names?(?: as written)?|preferred label|person|imię i nazwisko|nazwisko i imię|osoba|имя|фио|имя и фамилия|фамилия(?: и|,)? имя"
    r"|ім.я|піб|ім.я та прізвище|прізвище(?: та|,)? ім.я|name der person|nom|nome|nombre")
# "Name (as written / variants)" gives forms of one name. "Name (spouse)" gives another person.
NAME_FORM_WORDS = set("as written recorded registered spelled in the a record records register report and or all full preferred original modern normalized latin variant variants form forms spelling spellings "
                      "como escrito registado completo variantes jak zapisano warianty wie geschrieben varianten как записано варианты як варіанти".split())
ID_LABEL_RE = re.compile(r"\bids?\b")
GROUP_LABEL_RE = re.compile(r"(?:independence |source )group")
REFERENCE_LABEL_RE = re.compile(r"\barchiv(?:e|al) ref(?:erence|\.)")
ORIGINAL_LABEL_RE = re.compile(r"\boriginality\b")
ORIGINAL_WORDS = {"original", "image-of-original", "official-extract", "index", "transcription", "derivative"}
WRITTEN_LABEL_RE = re.compile(r"(?:dates?|data|дата|datum|(?:written|original) date)\b(?!.*\b(?:checked|search\w*|captured|records?|issued|accessed|regist\w*|published)\b)")
# The capitalized words of these columns are no people.
OTHER_NAMES_LABEL_RE = re.compile(
    r"\b(?:place|jurisdiction|parish|town|village|artifact|artefact|source|record|archiv\w*|group|date|status|grade|type|calendar)s?\b|miejsc|мест|місц|\bort\b|lugar|źródł|источник|джерел|quelle|\bdat[auey]m?\b|дата")
EVENT_LABEL_RE = re.compile(r"\b(?:events?|zdarzen\w*|wydarzen\w*|событ\w*|поді[яїю]|ereignis\w*)\b")
LABELLED_NUMBER_RE = re.compile(r"(?<![^\W_])([^\W\d_]{1,12})\.?\s{0,2}(?:n[or]\.?\s{0,2}|№\s{0,2})?([0-9]{1,7})(?![0-9])")
PAGE_WORDS = set("p pp page pages s str strona strony с стр страница л лист f ff fol folio k karta арк bl blatt seite image frame".split())
CLAIM_TAG_RE = re.compile(rf"[\[(]\s{{0,3}}{MARKED_ID}\s{{0,3}}:\s{{0,3}}{GPS_GRADE}\s{{0,3}}[\])]", re.I)
# The other forms of a tag with one ID: (C-0001, Possible), (Possible, C-0001), C-0001 (Possible) and Possible (C-0001).
ONE_ID = rf"[*_`]{{0,3}}[^\W_][\w{DASHES}-]{{0,39}}[*`]{{0,3}}"
ANY_TAG_RE = re.compile(
    rf"{CLAIM_TAG_RE.pattern}|[\[(]\s{{0,3}}(?:{ONE_ID}\s{{0,3}}[,;{DASHES}-]\s{{0,3}}{GPS_GRADE}|{GPS_GRADE}\s{{0,3}}[:,;{DASHES}-]\s{{0,3}}{ONE_ID})\s{{0,3}}[\])]"
    rf"|(?<![\w{DASHES}-])(?:{ONE_ID}\s{{0,3}}\(\s{{0,3}}{GPS_GRADE}|(?-i:{CAPITAL_GRADE})\s{{0,3}}\(\s{{0,3}}{ONE_ID})\s{{0,3}}\)", re.I)
# Near these words a report can quote a date that the research did not accept.
DISPUTE_RE = re.compile(
    r"\b(?:reject|disprov|refut|discard|exclud|dismiss|contradict|conflict|discrepan|disput|unresolved|incorrect|corrected|correction|false|hypothe|alternativ|version|candidat|merge|duplicat|possible\b|(?:still|left|remains?|is|are) open\b(?! (?:to|on|for|daily|book)\b)|open (?:question|conflict|issue|point|problem|matter|case)|(?<=\| )open(?= \||\Z)|unsure|uncertain"
    r"|odrzuc|wyklucz|sprzeczn|hipote|wersj|kandydat|scalon|połączon|nierozstrz|możliw|отверг|отклон|исключ|опроверг|противореч|гипоте|верси|кандидат|объедин|возможн|спорн"
    r"|відкин|відхил|виключ|спросто|супереч|гіпоте|версі|об.єднан|можлив|verworfen|abgelehnt|ausgeschlossen|widerleg|widersp|kandidat|zusammengef|möglich|ungeklärt|strittig"
    r"|rejeit|descart|rechaz|exclu|conflit|hipót|versão|versión|rejet|écart|contredi|contradi|possível|posible)\w*", re.I)
NO_DISPUTE_RE = re.compile(r"\b(?:no|without|bez|без|keine?|ohne|sem|sin|sans) (?:[^\W\d_]{1,12} )?(?:conflict|contradict|candidat|sprzeczn|противореч|супереч|widersp|conflit|contradi)\w*", re.I)
OPEN_GRADES = {"disproven", "contradicted", "unresolved"}
CLAIM_LABEL_RE = re.compile(r"(?:claims?|claim text|statements?|conclusions?|twierdzeni[ea]|утверждени[ея]|твердження|behauptung|aussage|afirmação|afirmación|affirmation)")
# A column with the life of a person, as both report templates have it.
LIFE_LABEL_RE = re.compile(r"dates|years|life(?: ?span| dates| years)?|daty|lata(?: życia)?|даты(?: жизни)?|годы(?: жизни)?|дати(?: життя)?|роки(?: життя)?|lebensdaten|daten|datas|fechas")
BESIDE_LIFE_RE = re.compile(r"(?:full |preferred )?names?\b.*|relation(?:ship)?|sex|gender|płeć|пол|стать|geschlecht")
LIFE_PART_RE = re.compile(
    r"(?<!\w)(?:(?P<birth>b\.?|born|ur\.?|urodzon[ya]|urodziła? się|geb\.?|geboren|р\.|род\.?|родил(?:ся|ась)|нар\.?|народи(?:вся|лася)|\*)"
    r"|(?:d\.?|died|zm\.?|zmarła?|gest\.?|gestorben|ум\.?|умер(?:ла)?|пом\.?|помер(?:ла)?|†))(?:\s{1,3}|(?<=[.*†])(?=[0-9]))", re.I)
# "am 15. März" and "1889 г." end no sentence.
CONTRARY_LABEL_RE = re.compile(
    r"(?:known )?(?:contradictions?|contradicting|contradiç(?:ão|ões)|contradicoes|contradicciones|sprzeczności|противоречия|суперечності|widersprüche|conflicts?|contrary)"
    r"(?:\s{0,2}[/&]?\s{0,2}(?:and|evidence|records?|artifacts?|sources?|claims?|conflicts?|contradictions?|found|known|noted|ids?)\b){0,4}", re.I)
NONE_WORD_RE = re.compile(
    rf"(?:none|no|nil|n/a|nenhum[a]?|ningun[oa]|nessun[oa]|aucune?|brak|нет|немає|keine?)(?: (?:contradictions|conflicts))?(?: (?:found|known|recorded|noted))?|[{DASHES}-]+", re.I)
# These words, in the paragraph or the heading, leave open whether a sentence states a fact.
OPEN_WORD_RE = re.compile(
    r"\b(?:talvez|quizás?|forse|peut-être|prov[aá]ve\w*|probab\w*|não|non|pas|incert\w*|dúvid\w*|dud[ao]s?|unproven|unclear|unknown|unsettled|open|seems?|appears?|claim(?:s|ed)?|says?|said|according|alleged\w*|past|former\w*|previous\w*|earlier|superseded|outdated|obsolete|rejected|hypothes\w*|tentative\w*|uncertain\w*"
    r"|un(?:verified|confirmed|checked|tested|supported|sourced|documented|substantiated|corroborated|certified)|drafts?|leads?|clues?|ideas?|pending|to (?:check|verify|confirm|do)|rumou?r\w*|hearsay|speculat\w*|conjectur\w*"
    r"|niezweryfik\w*|niepotwierdz\w*|niesprawdz\w*|непровер\w*|неподтвержд\w*|неперевір\w*|непідтвердж\w*|ungeprüft\w*|unbestätigt\w*|ungesichert\w*|sin (?:verificar|confirmar)|sem confirmação|por (?:verificar|confirmar)|da verificare"
    r"|podobno|rzekomo|chyba|якобы|наверное|нібито|мабуть|angeblich|vermutlich|suposta\w*|alegad\w*|supuest\w*"
    r"|suggest\w*|suppos\w*|presum\w*|assum\w*|guess\w*|doubt\w*|questions?|if|whether|theor(?:y|ies))\b", re.I)
SENTENCE_END_RE = re.compile(r"(?:(?<=[^\W\d_]{3})|(?<=[0-9]{4})|(?<=[)\]]))[.!?][\"'”»)]{0,2}\s{1,3}(?=[^\W\d_a-zа-яёіїєґąćęłńóśźżäöü])")
ARROW_RE = re.compile("→|->")
# "Jan Mill was born" and "Jan Mill (P-0001), born" in a copy without the IDs of claims.
FAMILY_COPY_NAME_RE = re.compile(rf"(?<![\w'’.-])({CAPITAL_WORD}(?:[ -]{CAPITAL_WORD}){{1,4}})[*_]{{0,3}}(?:\s\([^()]{{0,60}}\))?,?\s(?:(was|wurde)\s)?(?=([^\W\d_]+))")
DAY_NUMBER_RE = re.compile("(?<![0-9])[0-9]{1,2}(?![0-9])")
# A cheap first test for "Jan Mill was born on 8 March 1850 and died on 1 February 1910".
FITTING_DAY_RE = re.compile(rf"({CAPITAL_WORD}(?: {CAPITAL_WORD}){{1,4}}),? (?:was )?(born|died) on ([0-9]{{1,2}} [A-Z][a-z]+ [0-9]{{4}})(?:,? (?:and )?died on ([0-9]{{1,2}} [A-Z][a-z]+ [0-9]{{4}}))?")
FAMILY_COPY_JOINT_RE = re.compile(rf",?\s(?:and|i|oraz|a|и|а|і|й|та|und)\s(?:(?:he|she|was|then|on|ona|он|она|він|вона|er|sie|wurde)\s){{0,2}}({CAPITAL_WORD}\s[^.;]{{0,40}})?$")
# The header of a column of births or deaths, such as "born", "birth date" or "data urodzenia".
VITAL_LABEL_RE = re.compile(r"(?:(?:date of|year of|data|дата|datum der|(?:data|ano|anno) d[aeio]|(?:fecha|año) de(?: la|l)?|(?:date|année) d(?:e(?: la)?|u)) )?([^\W\d_]{3,14})(?: (?:date|year))?")
GERMAN_LABELS = {start + end: kind for kind, starts in (("birth", ("geburts",)), ("death", ("sterbe", "todes"))) for start in starts for end in ("datum", "tag", "jahr")}
SOURCE_COLUMN_RE = re.compile(r"\b(?:sources?|records?|documents?|census|acts?|candidates?|hits?|źród\w*|dokument\w*|akt\w*|kandydat\w*|источник\w*|документ\w*|запис\w*|кандидат\w*|джерел\w*|quellen?|urkunden?|fontes?|fuentes?|documentos?)\b")
LIFE_YEARS_RE = re.compile(rf"(?<![\w/{DASHES}-])\*?([0-9]{{4}})\*?\s?[{DASHES}-]\s?†?\s?([0-9]{{4}})(?![\w/{DASHES}-])")
# "Anna Reed (1852–1920)", "Anna Reed (b. 1852)" and the heading "Anna Reed, 1852–1920".
LIFE_BRACKET_RE = re.compile(r"\((?=[^()]{0,70}[0-9]{4})([^()]{4,80})\)")
NAME_BEFORE_RE = re.compile(rf"(?<![\w'’.-])({CAPITAL_WORD}(?:[ -]{CAPITAL_WORD}){{1,4}})[*_\]]{{0,5}}(?:\([^()\s]{{1,150}}\))?\s{{1,2}}$")
LIFE_HEADING_RE = re.compile(rf"#+\s+(?:[0-9]{{1,3}}[.)]\s)?[*_]{{0,3}}({CAPITAL_WORD}(?:[ -]{CAPITAL_WORD}){{1,4}})[*_]{{0,3}}(?:,\s|\s\(|\s)([^()]{{4,80}})\)?[*_]{{0,3}}")
# "P-0005 was the father of Jan (P-0001", a cheap first test.
ID_KIN_RE = re.compile(r"[0-9](?![0-9])[^.;?!]{0,60}?\b(?:father|mother|son|daughter)\sof\s(?:[^.;?!\[]|\[(?![^\]]{1,30}:)){0,80}?[^\W\d_]-?[0-9]")


EVENT_VERB_RE = re.compile(r"born|died|married|wed|bapti[sz]ed|christened|buried|geboren|gestorben|verheiratet|getauft|begraben|ochrzczon[ya]|pochowan[ya]|родил(?:ся|ась)|умер(?:ла)?|женил(?:ся|ась)|крещен[а]?|похоронен[а]?|народи(?:вся|лася)|помер(?:ла)?")
# "Birth of Anna" and "Death, Millbrook" name an event. "Death record of Anna" and "Marriage plans" name something else.
EVENT_START_RE = re.compile(r"\W*([^\W\d_]+)[*_]{0,3}(?=\W*\Z|\s*[,;:(\[\].|/]|\s(?:of|in|at|near|to|w|we|z|в|у|во|von|der|des|im|bei|de|da|do|dos|das|du|di|del|em|en|à|a)\s|\s(?-i:[^\W\d_a-zа-яёіїєґąćęłńóśźżäöüß]))", re.I)
NAMED_START_RE = re.compile(rf"\W*{CAPITAL_WORD}(?:[ -]{CAPITAL_WORD}){{1,4}}(?:\s(?:and|i|и|і|und|e|y)\s{CAPITAL_WORD}(?:[ -]{CAPITAL_WORD}){{0,4}})?(?:\s\([^()]{{0,40}}\))?,?\s(?:(?:was|were|wurde|wurden|foi)\s)?([^\W\d_]+)")


PLACE_LINKS = set("in at near w we в у во im bei em en à".split())
CELL_LINKS = set("of to the and z з i и і von der des und was were wurde wurden foi się de da do dos das du di del e y a".split())
# "Two dates exist." and "The sources differ." open the date in the next sentence.
DOUBT_BEFORE_RE = re.compile(
    r"\b(?:two|both|three|several|different|dwie|różne|две|разные|дві|різні|zwei|verschiedene|dos|deux|duas|due) (?:[^\W\d_]+ )?(?:dates?|days|births|daty|даты|дати|daten|fechas|datas)\b"
    r"|\b(?:differ|disagree|różni|расход|розход|unterscheid)\w*", re.I)


def starts_with_event(text: str) -> str:
    """Return the event with which a chronology cell starts, as in "Birth of Anna Reed" or "Anna Reed was born", or an empty text."""
    if match := EVENT_START_RE.match(text):
        if kind := event_word(match[1]):
            return kind
    if (match := NAMED_START_RE.match(text)) and (word := group_key(match[1])) not in {"birth", "death", "marriage", "baptism", "burial"}:
        return EVENT_VERBS.get(word) or SENTENCE_VERBS.get(word) or (event_word(word) if EVENT_VERB_RE.fullmatch(word) else "")
    return ""


def only_event(what: str, known: str) -> bool:
    """Say whether a chronology cell holds only an event with names, a place or a date. After a comma, a word must be in `known`, because "Birth, Census Return" has a second matter."""
    text = re.sub(r"\[([^\[\]]*)\]\([^()]*\)", r"\1", what)
    text = re.sub(r"(?<![\w-])[A-Z]-?[0-9]+(?![\w-]):?|\b(?:act|akt|акт)\s(?:no|nr|№)?\.?\s?[0-9]+|\b[0-9]{1,2}\.?\s[^\W\d_]{3,12}\.?\s[0-9]{4}\b", " ", text)
    if re.search(r"[;:/|]", text):
        return False
    names = set(re.findall(r"[^\W\d_]+", group_key(known)))
    for at, part in enumerate(re.split(r"[,()\[\]]", text)):
        free = not at
        for word in re.findall(r"[^\W\d_]+", part):
            key = group_key(word)
            if key in PLACE_LINKS:
                free = True
            elif not (key in CELL_LINKS or key in GPS_STATUSES or event_word(word) or key in SENTENCE_VERBS) and (
                    not word[0].isupper() or RECORD_WORD_RE.fullmatch(word) or OTHER_ACT_RE.fullmatch(word) or not free and key not in names):
                return False
    return True


def quotes_dispute(text: str) -> bool:
    """Say whether a text can quote a date that the research did not accept."""
    return bool(DISPUTE_RE.search(NO_DISPUTE_RE.sub(" ", text)))


def life_dates(text: str) -> tuple[bool, dict[str, list[tuple[int, int, int]]]]:
    """Return the birth and the death of a cell such as "1852–1920" or "b. 1852, d. 1920", and say whether it names both events. Any other word gives none."""
    text = text.strip(" *_`;,()")
    if len(text) > 120:
        return False, {}
    if match := LIFE_YEARS_RE.fullmatch(text):
        return False, {"birth": [(int(match[1]), 0, 0)], "death": [(int(match[2]), 0, 0)]}
    parts = list(LIFE_PART_RE.finditer(text))
    first = plain_days(text[:parts[0].start()].rstrip(" ,;")) if parts else []
    if parts and (first or not parts[0].start()):  # "1852, d. 1920" and "1852 †1920" give the birth first.
        found = {"birth": first} if first else {}
        for part, end in zip(parts, [*(part.start() for part in parts[1:]), len(text)]):
            days = plain_days(re.sub(rf"[\s,;/{DASHES}-]+$", "", text[part.end():end]))
            if not days or (kind := "birth" if part["birth"] else "death") in found:
                return False, {}
            found[kind] = days
        return True, found
    sides = [plain_days(side) for side in re.split(rf"\s[{DASHES}-]\s", text)]
    return (True, dict(zip(("birth", "death"), sides))) if len(sides) == 2 and all(len(side[0]) == 3 and side[0][2] for side in sides if side) and all(sides) else (False, {})


def result_word(text: str) -> str:
    """Return found, not-found, partial or blocked for a search result, or an empty text if it says something else or two things."""
    key = label_key(text.strip("*_` "))
    if key in NO_RESULT_WORDS or key == "negative":
        return "not-found"
    if key in SEARCH_RESULTS:
        return key
    match = RESULT_REMARK_RE.match(key)
    if not match or re.search("found|negative|partial|blocked|nothing", key[match.end():]) or DENIAL_RE.search(key[match.end():]):
        return ""
    return "not-found" if match[1] == "negative" else match[1]


def other_reference(shown: str, artifact: dict[str, str]) -> bool:
    """Say whether an archive reference gives another number than the register for the same label, such as act 82 for act 28."""
    def labelled(text: str) -> dict[str, set[int]]:
        found: dict[str, set[int]] = {}
        for word, number in LABELLED_NUMBER_RE.findall(text.casefold()):
            found.setdefault(word, set()).add(int(number))
        return found

    shown, stored = (WEB_ADDRESS_RE.sub(" ", text) for text in (shown, artifact.get("archival_reference", "")))
    here, there = labelled(shown), labelled(stored)
    wrong = {word: numbers for word in here.keys() & there.keys() if (numbers := here[word] - there[word])
             and not (word in PAGE_WORDS and here[word] & there[word])}
    if wrong:
        # The title or a note can give the same number.
        known = labelled(" ; ".join(WEB_ADDRESS_RE.sub(" ", artifact.get(field, "")) for field in ("source_title", "summary", "access_notes", "reliability_notes")))
        return any(numbers - known.get(word, set()) for word, numbers in wrong.items())
    lists = [re.findall("[0-9]{1,7}", text) for text in (shown, stored)]
    return not here and not there and len(lists[0]) == len(lists[1]) > 1 and lists[0] != lists[1] and any(int(a) == int(b) for a, b in zip(*lists))


class NameIndex:
    """Find the registered people whose preferred_label is the whole text of a cell."""

    def __init__(self, persons: Iterable[dict[str, str]]) -> None:
        self.people: dict[tuple[str, ...], set[str]] = {}
        for person in persons:
            if person.get("person_id"):
                for key in self.keys(person.get("preferred_label", "")):
                    self.people.setdefault(key, set()).add(person["person_id"])

    @staticmethod
    def keys(text: str) -> set[tuple[str, ...]]:
        words = full_name(text)
        if not words:
            return set()
        form = _name_form(words)[0]
        if form.count(",") == 1:
            comma = form.index(",")
            return {tuple(form[comma + 1:] + form[:comma])}
        return set() if "," in form else {tuple(form)}

    def find(self, text: str) -> set[str]:
        return {pid for key in self.keys(text) for pid in self.people.get(key, ())}


def page_link(cell: str, row: dict[str, str], persons: dict[str, dict[str, str]], names: Callable[[], NameIndex], stays: Callable[[str], str]) -> str:
    """Say how a cell such as "Piotr Kowalski → Jan Kowalski" differs from its link. The parent stands before the arrow.

    A kinship word, a nickname or a name in other letters leaves the cell open. Never quote a name.
    """
    ordered = _kinship(row.get("person_a_id", ""), row.get("relationship_type", ""), row.get("person_b_id", ""))
    sides = [re.sub(r"\([^()]*\)|\[[^\[\]]*\]", " ", side).strip(" *_`") for side in ARROW_RE.split(cell)]
    if not ordered or len(sides) != 2 or KIN_WORD_RE.search(cell):
        return ""
    first, kind, second = ordered
    if first not in persons or second not in persons or stays(first) == stays(second):
        return ""
    turned = f"shows the link in the other direction. The register has {first} {kind} {second}. Check which person is the parent."

    def other(pid: str) -> str:
        return f"stands beside another person than {pid}, whom the register has in this link. Check the name and the relationship ID."

    cited = [[word for word in re.findall(r"[\w-]+", side.translate(DASH_FOLD)) if word in persons] for side in sides]
    if all(len(ids) == 1 for ids in cited):
        shown = [stays(ids[0]) for ids in cited]
        fits = [[pid == stays(own) for own in (first, second)] for pid in shown]
    else:
        fits = [[bool(named_labels(side, [persons[own]])) for own in (first, second)] for side in sides]
    (left_first, left_second), (right_first, right_second) = fits
    if left_second and right_first and not left_first and not right_second:
        return turned if kind == "parent-of" else ""
    if kind == "spouse-of" and (left_second or right_first) and not (left_first or right_second):
        first, second, left_first, right_second = second, first, left_second, right_first
    if left_first == right_second:
        return ""
    pid, side, ids = (second, sides[1], cited[1]) if left_first else (first, sides[0], cited[0])
    if all(len(ids) == 1 for ids in cited):
        return other(pid)
    found = set(map(stays, names().find(side)))
    if found and "" not in found and not found & {stays(first), stays(second)}:
        return other(pid)
    words = re.findall(r"[^\W\d_]+", side)
    if ids or not 2 <= len(words) <= 4 or not all(word[0].isupper() and len(word) > 1 for word in words) or not full_name(side) or re.search(r"[0-9?/]", side):
        return ""
    own = [word for name in map(full_name, written_names(persons[pid])) for word in name if word[0].isalpha()]
    shown_words = [word for word in full_name(side) if word[0].isalpha()]
    # A married name, a short form and a transliteration share the start of a word or use other letters.
    if not own or any(a[:3] == b[:3] for a in own for b in shown_words) or not all(word.isascii() for word in (*own, *shown_words)):
        return ""
    return other(pid)


def report_rows(
    name: str, text: str, claim_by_id: dict[str, dict[str, str]], link_by_id: dict[str, dict[str, str]], events: list[dict[str, str]],
    artifact_by_id: dict[str, dict[str, str]], person_by_id: dict[str, dict[str, str]], merged: dict[str, str], stays: Callable[[str], str],
    searches: Iterable[dict[str, str]] = (), arrows: bool = False, family_copy: bool = False, place_rows: Iterable[dict[str, str]] = (),
) -> tuple[list[str], list[str]]:
    """Compare dates, people, artifacts and search results in the tables of a Markdown report with the registers, and list empty rows and labels.

    Also compare the dates in a claims table, the date of a sentence with one claim tag, the grade of a range of claims, the life years in a heading or in brackets after a full name, the date of a chronology row, and the direction of a parent link in a sentence. With `arrows`, compare the people of cells such as "Jan → Ada".
    In a `family_copy`, which has no IDs of claims, compare a full birth or death date right after a full name.
    A row with several claims, unknown IDs, a relative or a remark stays open. Return warnings and notes.
    """
    results: dict[str, set[str]] = {}
    for row in searches:
        if row.get("search_id"):
            results.setdefault(row["search_id"], set()).add(result_word(row.get("result_status", "")))
    ranges = RANGE_START_RE.search(text)
    prose: list[tuple[int, str]] = []
    paragraphs: list[list[tuple[int, str]]] = [prose]
    warnings: list[str] = []
    in_copy: list[str] = []
    empty: list[str] = []
    lines = text.splitlines()
    by_claim: dict[str, list[dict[str, str]]] | None = None
    fence_ends = {line.strip()[:3]: n for n, line in enumerate(lines) if line.strip()[:3] in {"```", "~~~"} and not line.strip().strip(line.strip()[0])}
    last_comment_end = max((n for n, line in enumerate(lines) if "-->" in line), default=-1)
    commented = False
    fence = ""
    header: tuple[str, ...] | None = None
    records_at: list[int] = []
    dated = False
    old_levels: dict[int, bool] = {}
    section = ""
    listing = False
    label: tuple[int, int] | None = None  # The line and the heading level of a label without content.
    level = 0
    vital_at: tuple[tuple[int, str, tuple[int, ...]], ...] = ()
    life_at = 0
    claim_at: tuple[int, int] | None = None
    headings: dict[int, str] = {}
    over: dict[int, dict[int, str]] = {}  # The headings above each paragraph, by its first line.
    doubtful: set[int] = set()  # The first lines of the paragraphs under a heading such as "Unresolved conflicts".
    lives: dict[str, list[tuple[int, int, int, str]]] = {}  # The line and the years of each heading with the life of a person.
    named_headings: list[tuple[int, str, str]] = []  # The line, the name and the years of each heading without an ID.
    lives_said: set[tuple[str | int, ...]] = set()
    row_at: tuple[int, int] | None = None
    sure = False

    def ids(part: str, known: dict[str, dict[str, str]]) -> list[str]:
        return list(dict.fromkeys(word for word in re.findall(r"[\w-]+", part.translate(DASH_FOLD)) if word in known))

    def compare_records(item: str, part: str) -> None:
        """Question the artifacts that the register does not give for this claim or link."""
        part = WEB_ADDRESS_RE.sub(" ", re.sub(r"\]\([^()\n]*\)", "]", part))  # An ID in a link address cites nothing.
        if item in claim_by_id and part == claim_by_id[item].get("artifact_ids", "") or not (named := ids(part, artifact_by_id)):
            return
        rows = [claim_by_id[item]] if item in claim_by_id else [
            link_by_id[item], *(claim_by_id[cid] for cid in split_ids(link_by_id[item].get("claim_ids", "")) if cid in claim_by_id)]
        cited = {aid for row in rows for field in ("artifact_ids", "supporting_artifact_ids", "contradicting_artifact_ids") for aid in split_ids(row.get(field, ""))}
        extra = [aid for aid in named if aid not in cited]
        if not extra or LEFT_OUT_RE.search(part) or any(set(ids(row.get("rationale", ""), artifact_by_id)) & set(extra) for row in rows):
            return
        warnings.append(f"{name}:{number}: {item} stands beside {first_five(extra)}, but its register row does not cite {'it' if len(extra) == 1 else 'them'}. "
                        "Check the artifact ID, or add it to the register row.")

    @lru_cache(maxsize=None)
    def names() -> NameIndex:
        return NameIndex(person_by_id.values())

    @lru_cache(maxsize=None)
    def numbered() -> dict[str, list[tuple[int, str]]]:
        """Return the claims and links of each prefix in the order of their numbers."""
        found: dict[str, list[tuple[int, str]]] = {}
        for item in (*claim_by_id, *link_by_id):
            if (prefix := _id_prefix(item)) != item and len(item) - len(prefix) < 10:
                found.setdefault(prefix, []).append((int(item[len(prefix):]), item))
        return {prefix: sorted(items) for prefix, items in found.items()}

    @lru_cache(maxsize=None)
    def other_grades(first: str, last: str, grade: str) -> list[str]:
        prefix = _id_prefix(first)
        items = numbered()[prefix]
        low, high = int(first[len(prefix):]), int(last[len(prefix):])
        inside = items[bisect_right(items, (low - 1, "\uffff")):bisect_right(items, (high, "\uffff"))]
        return [f"{item} ({status or 'blank'})" for _, item in inside if (status := {**link_by_id.get(item, {}), **claim_by_id.get(item, {})}.get("status", "")).casefold() != grade
                and status.casefold() in VALID_STATUSES]

    def compare_range(text: str) -> None:
        """Question the one grade of a range, such as [C-0001–C-0003: Possible]."""
        for match in RANGE_GRADE_RE.finditer(text):
            first, last, grade = match[1] + match[2], match[1] + match[3], match[4]
            if (all(item in claim_by_id or item in link_by_id for item in (first, last)) and int(match[2]) < int(match[3])
                    and (grade[0].isupper() or text[match.end():match.end() + 1] in {")", "]"}) and (other := other_grades(first, last, grade.casefold()))):
                warnings.append(f"{name}:{number}: the range {first} to {last} has the grade {grade}, but the registers give {first_five(other)}. "
                                "List the IDs with commas, and give each claim its own grade.")

    @lru_cache(maxsize=None)
    def places(fits: Callable[[str], object], columns: tuple[str, ...]) -> list[int]:
        """Return the positions of the columns that fit. The rows of a table share them."""
        return [i for i, column in enumerate(columns) if fits(column)]

    def compare_search(cells: list[str], columns: tuple[str, ...]) -> None:
        at = [i for i in places(SEARCH_LABEL_RE.fullmatch, columns) if i]
        if len(at) != 1:
            return
        cited = [sid for sid in dict.fromkeys(re.findall(r"[\w-]+", cells[0].translate(DASH_FOLD))) if sid in results]
        if len(cited) != 1 or len(results[cited[0]]) != 1:
            return
        shown, logged = result_word(cells[at[0]]), next(iter(results[cited[0]]))
        if shown and logged and shown != logged:
            warnings.append(f"{name}:{number}: {cited[0]} is {shown!r} in report, but {logged!r} in search-log.csv. "
                            "Check what the search gave, and correct the wrong one.")

    def compare_name(cells: list[str], columns: tuple[str, ...]) -> None:
        """Question a name cell that holds only the name of another registered person."""
        pid, cell = cells[0], cells[1]
        if (not cell or not ID_LABEL_RE.search(columns[0]) or any(map(OTHER_PERSON_RE.search, columns[:2]))
                or not NAME_LABEL_RE.fullmatch(re.sub(
                    r"\s{0,3}\(([^()]*)\)", lambda m: "" if NAME_FORM_WORDS.issuperset(re.findall(r"[^\W\d_]+", m[1])) else m[0], columns[1]))):
            return
        pieces = re.split("[/;]", re.sub(r"\([^()]*\)|\[[^\[\]]*\]", " ", cell))
        found = {stays(other) for piece in pieces for other in names().find(piece.strip(" *_`"))}
        if (len(found) == 1 and "" not in found and stays(pid) not in found and any(map(full_name, written_names(person_by_id[pid])))
                and not named_labels(cell, [person_by_id[pid]])):
            warnings.append(f"{name}:{number}: {pid} stands beside the name of {found.pop()}. Check the person ID and the name. "
                            "If the name belongs to both people, add it to names_as_written.")

    def compare_artifact(cells: list[str], columns: tuple[str, ...]) -> None:
        artifact = artifact_by_id[cells[0]]
        faults = []
        for column, cell in zip(columns, cells):
            if not cell:
                continue
            if REFERENCE_LABEL_RE.search(column) and other_reference(cell, artifact):
                faults.append("archive reference")
            elif GROUP_LABEL_RE.fullmatch(column) and (own := artifact_group(artifact)):
                shown = source_group_key(re.sub(r"\s*\([^()]*\)$", "", cell).strip("*_` "))
                # Other words can describe the group.
                if shown != own and (shown in groups() or re.sub("[0-9]+", "0", shown) == re.sub("[0-9]+", "0", own) and re.fullmatch(r"[^\W\d_]{1,4}-?[0-9]{0,6}", shown)):
                    faults.append("independence group")
            elif ORIGINAL_LABEL_RE.search(column) and label_key(artifact.get("originality", "")) in ORIGINAL_WORDS:
                words = {label_key(part.strip("*_` ")) for part in re.split("[/;,]", cell)} & ORIGINAL_WORDS
                if len(words) == 1 and label_key(artifact["originality"]) not in words:
                    faults.append("originality")
        if faults:
            faults.sort(key=["independence group", "archive reference", "originality"].index if len(faults) < 2 else ["archive reference", "independence group", "originality"].index)
            warnings.append(f"{name}:{number}: {cells[0]} has another {' and '.join(faults)} than its row in artifact-register.csv. "
                            "Check the record, and correct the wrong one.")

    @lru_cache(maxsize=None)
    def groups() -> set[str]:
        return set(filter(None, map(artifact_group, artifact_by_id.values())))

    @lru_cache(maxsize=None)
    def dated_events() -> dict[str, dict[str, str]]:
        """Return the written dates of the events on each day, each with its calendar."""
        found: dict[str, dict[str, str]] = {}
        for row in events:
            if row.get("date_as_written"):
                found.setdefault(row.get("date_sorted", ""), {})[group_key(row["date_as_written"])] = group_key(row.get("calendar", ""))
        return found

    def compare_written(cells: list[str], columns: tuple[str, ...]) -> None:
        """Compare the written date of a row with the normalized date beside it."""
        date_at = places(NORMAL_DATE_RE.fullmatch, columns)[0]
        at = [i for i in places(WRITTEN_LABEL_RE.match, columns) if i != date_at]
        day = cells[date_at].translate(DASH_FOLD)
        if len(at) != 1 or not (written := cells[at[0]]) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            return
        # The event register has the same message for its own row.
        shown, same = group_key(written), dated_events().get(day, {})
        if shown in same:
            return
        alone = re.split(r"\s{0,3}[,(\[]", shown)[0]
        if (calendar := same.get(alone)) is not None:
            other = shown[len(alone):].strip(" ,()[]")
            # Another calendar makes it another date, unless the event has a fault too.
            if not (bool(JULIAN_RE.match(other)) != bool(JULIAN_RE.match(calendar)) and (JULIAN_RE.match(other) or NEW_STYLE_RE.search(other))) or (
                    report_date_fault(f"{alone} ({calendar})" if calendar else alone, day)):
                return
        if (fault := report_date_fault(written, day)) and not KIN_WORD_RE.search(MARRIAGE_CELL_RE.sub("", " | ".join(cells))):
            whole, people = " | ".join(cells), ids(" | ".join(cells), person_by_id)
            for cid in ids(whole, claim_by_id):
                people += [pid for row in (claim_by_id[cid], *events_of(cid)) for pid in split_ids(row.get("subject_person_ids", "") or row.get("person_ids", ""))]
            if not all_dead(people) or any(possibly_living(person) and any(label.strip() and label.strip() in whole for label in written_names(person)) for person in person_by_id.values()):
                fault = "the normalized date in this row does not fit the written date. Review both, or name the calendar beside the written date."
            warnings.append(f"{name}:{number}: {fault}")

    @lru_cache(maxsize=None)
    def vital() -> dict[tuple[str, str], list[dict[str, str]]]:
        """Return the birth and death events of each person. An event of several people can name the parents."""
        found: dict[tuple[str, str], list[dict[str, str]]] = {}
        for row in events:
            kind = event_kind(row.get("event_type", ""))[0]
            if (kind := EVENT_TYPE_WORDS.get(kind, kind)) in {"birth", "death"} and row.get("status", "").casefold() not in {"disproven", "contradicted"} and len(
                    people := [row["person_ids"]] if row.get("person_ids") in person_by_id else split_ids(row.get("person_ids", ""))) == 1:
                found.setdefault((stays(people[0]), kind), []).append(row)
        return found

    def vital_fault(pid: str, kind: str, days: list[tuple[int, int, int]]) -> tuple[str, dict[str, str]] | None:
        """Return the day as the report gives it and an established event, if no event of this kind fits."""
        rows = vital().get((stays(pid), kind), [])
        sure = [row for row in rows if row.get("status", "").casefold() in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES]
        shown = [other_day(days, row) for row in rows] if sure else []
        return (shown[0], sure[0]) if shown and all(shown) else None

    def vital_columns(columns: tuple[str, ...]) -> tuple[tuple[int, str, tuple[int, ...]], ...]:
        """Return each column of births or deaths with its event and the columns whose person it describes."""
        if any(SOURCE_COLUMN_RE.search(column) for column in columns):
            return ()  # Each row can give what one record says, or a person who may be another one.
        kin = [i for i, column in enumerate(columns) if OTHER_PERSON_RE.search(column) or i and KIN_WORD_RE.search(column)]
        people = [i for i, column in enumerate(columns) if i not in kin and (not i or PERSON_LABEL_RE.search(column) or NAME_LABEL_RE.fullmatch(column) or ID_LABEL_RE.search(column))]
        return tuple((at, kind, tuple(i for i in people if i < at and not any(i < other < at for other in kin))) for at, column in enumerate(columns)
                     if at and (match := VITAL_LABEL_RE.fullmatch(column)) and (kind := event_word(match[1]) or EVENT_TYPE_WORDS.get(match[1]) or GERMAN_LABELS.get(match[1], "")) in {"birth", "death"})

    def compare_vital(cells: list[str]) -> None:
        """Compare the birth and the death in the row of one person with the events."""
        if not any(cells[at] for at, _, _ in vital_at) or len(cited := ids(" ".join(cells), person_by_id)) != 1:
            return
        own = next(i for i, cell in enumerate(cells) if cited[0] in cell.translate(DASH_FOLD))
        if KIN_WORD_RE.search(cells[own]) or parent_first(cells[own], cited[0]):
            return
        for at, kind, people in vital_at:
            if any(row.get("date_sorted", "").startswith(cells[at]) for row in vital().get((stays(cited[0]), kind), ())):
                continue  # An empty cell, or the year of the event.
            cell = re.sub(r"\s{0,3}[\[(][^\[\]()]{0,60}[A-Za-z]-?[0-9]+[^\[\]()]{0,60}[\])]", "", cells[at][:200]) if "(" in cells[at] or "[" in cells[at] else cells[at][:200]
            if own in people and (fault := vital_fault(cited[0], kind, plain_days(cell))):
                row = re.sub(r"\?|\bno (?=[a-z])", "", " | ".join(cells))  # "no children" denies no date.
                if any(pattern.search(row) for pattern in (RECORD_WORD_RE, DENIAL_RE, WRONG_DATE_RE)) or reported_or_namesake(row, row, person_by_id[cited[0]].get("preferred_label", "")):
                    return
                eid = fault[1].get("event_id") or "its event"
                # The audit repeats no date of a living person.
                said = (f"the {kind} of {cited[0]} in this row is not the date of {eid} in event-register.csv" if not all_dead([cited[0], *split_ids(fault[1].get("person_ids", ""))]) else
                        f"the {kind} of {cited[0]} is {fault[0]} in this row, but {eid} in event-register.csv has {fault[1]['date_sorted']}")
                warnings.append(f"{name}:{number}: {said}. Check which date the record gives, and correct the other one.")

    def life_column(columns: tuple[str, ...]) -> int:
        """Return the column with the life dates in a table of people, or 0. Only the names may stand before it."""
        at = [i for i, column in enumerate(columns) if i and LIFE_LABEL_RE.fullmatch(column)]
        if len(at) != 1 or vital_at or any(SOURCE_COLUMN_RE.search(column) and column != "candidate status" or EVENT_LABEL_RE.search(column) or CLAIM_LABEL_RE.search(column) for column in columns):
            return 0
        before = columns[:at[0]]
        people = [PERSON_LABEL_RE.search(column) or NAME_LABEL_RE.fullmatch(column) or BESIDE_LIFE_RE.fullmatch(column) or ID_LABEL_RE.fullmatch(column) for column in before]
        return at[0] if all(people) and not any(map(OTHER_PERSON_RE.search, before)) else 0

    @lru_cache(maxsize=None)
    def open_words() -> dict[str, str]:
        """Return for each person the text of the rows that can hold a date which the research did not accept."""
        found: dict[str, list[str]] = {}
        for row in claim_by_id.values():
            text = f"{row.get('claim_text', '')} {row.get('rationale', '')}" if row.get("status", "").casefold() in OPEN_GRADES else row.get("rationale", "")
            for pid in split_ids(row.get("subject_person_ids", "")) if FOUR_DIGITS_RE.search(text) else ():
                found.setdefault(stays(pid), []).append(text)
        for row in events:
            if row.get("status", "").casefold() in OPEN_GRADES:
                for pid in split_ids(row.get("person_ids", "")):
                    found.setdefault(stays(pid), []).append(f"{row.get('date_as_written', '')} {row.get('date_sorted', '')}")
        return {pid: " ".join(texts) for pid, texts in found.items()}

    def known_dispute(people: Iterable[str], shown: str, there: str) -> bool:
        """Say whether the registers already discuss this day for one of these people. Another year than that of the event is enough."""
        texts = [open_words().get(stays(pid), "") for pid in people]
        if shown[:4] != there[:4]:
            return any(shown[:4] in text for text in texts)
        return any("{:04d}-{:02d}-{:02d}".format(*day) == shown for text in texts for match in FIND_DATE_RE.finditer(text) for day in full_dates(match[0]))

    @lru_cache(maxsize=None)
    def rites() -> set[tuple[str, str, int]]:
        """Return the person, birth or death, and the year of each baptism and burial."""
        return {(stays(pid), RITES[kind], int(day[:4])) for row in events if (kind := event_kind(row.get("event_type", ""))[0]) in RITES and (day := row.get("date_sorted", ""))[:4].isdecimal()
                for pid in split_ids(row.get("person_ids", ""))}

    @lru_cache(maxsize=None)
    def rows_of() -> dict[str, list[dict[str, str]]]:
        """Return the rows of each person, with those that were merged into it."""
        found: dict[str, list[dict[str, str]]] = {}
        for pid, person in person_by_id.items():
            found.setdefault(stays(pid), []).append(person)
        return found

    def all_dead(people: Iterable[str]) -> bool:
        """Say whether a message can give a date: the register holds each of these people, and no row of them, merged ones included, leaves open that the person lives."""
        people = list(people)
        return bool(people) and all(pid in person_by_id and stays(pid) in person_by_id and not any(map(possibly_living, rows_of()[stays(pid)])) for pid in people)

    def life_faults(pid: str, labelled: bool, days: dict[str, list[tuple[int, int, int]]]) -> dict[str, tuple[str, dict[str, str]]]:
        """Return the dates of life_dates that do not fit the birth or the death of a person, each with the event."""
        faults = {kind: fault for kind, day in days.items() if (fault := vital_fault(pid, kind, day))}
        if faults and not labelled:
            # Two years inside the life can be those of the records, and a life can begin with the baptism. As in a heading, a range needs both events.
            years = [[int(row["date_sorted"][:4]) for row in vital().get((stays(pid), kind), ()) if SORTED_DATE_RE.fullmatch(row.get("date_sorted", ""))] for kind in ("birth", "death")]
            if not all(years) or len(faults) > 1 and max(years[0]) <= days["birth"][0][0] and days["death"][0][0] <= min(years[1]) or any((stays(pid), kind, days[kind][0][0]) in rites() for kind in faults):
                return {}
        return faults

    def life_message(pid: str, faults: dict[str, tuple[str, dict[str, str]]], where: str) -> str:
        if not all_dead([pid, *(other for _, row in faults.values() for other in split_ids(row.get("person_ids", "")))]):
            said = f"the {' and the '.join(faults)} of {pid} {where} {'are not the dates' if len(faults) > 1 else 'is not the date'} of {' and '.join(row.get('event_id') or 'its event' for _, row in faults.values())} in event-register.csv"
        else:
            said = "; ".join(f"the {kind} of {pid} is {shown} {where}, but {row.get('event_id') or 'its event'} in event-register.csv has {row['date_sorted']}" for kind, (shown, row) in faults.items())
        return f"{said}. Check which date the record gives, and correct the other one."

    def named_life(person: str, shown: str, lead: str = "", rest: str = "") -> tuple[str, dict[str, list[tuple[int, int, int]]], dict[str, tuple[str, dict[str, str]]]] | None:
        """Return the one person with this full name, the dates of the life after it and those that do not fit the events. `lead` and `rest` are the other words of the sentence."""
        cited = ids(shown, person_by_id)
        for pid in cited:
            shown = re.sub(rf"[\s,;]{{0,3}}(?<![\w-]){re.escape(pid)}(?![\w-])[\s,;]{{0,3}}", "", shown.translate(DASH_FOLD))
        labelled_life, days = life_dates(shown)
        if not days or len(cited) > 1:
            return None
        people = {stays(pid) for pid in labelled().get(person) or names().find(person)}
        if len(people) != 1 or cited and {stays(cited[0])} != people or not (faults := life_faults(pid := next(iter(people)), labelled_life, days)):
            return None
        if len(faults) < len(days) and not labelled_life:
            kind, (day, row) = next(iter(faults.items()))
            if (int(day[:4]) - int(row["date_sorted"][:4])) * (1 if kind == "birth" else -1) > 15:
                return None  # "Anna Reed (1879–1920) kept the mill" can give the years of the work.
        # If no year fits, a namesake without a row can have them.
        if len(faults) == len(days) and not (labelled_life and all(abs(int(day[:4]) - int(row["date_sorted"][:4])) < 16 for day, row in faults.values())):
            return None
        if (not all(bearers().get(key) == people for key in NameIndex.keys(person)) or any(pattern.search(lead) for pattern in (KIN_WORD_RE, RECORD_WORD_RE, DENIAL_RE))
                or WRONG_DATE_RE.search(f"{lead} {rest}") or quotes_dispute(f"{lead} {rest}") or quotes_dispute(person_by_id.get(pid, {}).get("candidate_status", ""))
                or reported_or_namesake(lead, f"{lead} {person}", person)
                or any(row["date_sorted"][:4] in f"{lead} {rest}" or known_dispute([pid], day, row["date_sorted"]) for day, row in faults.values())):
            return None
        return pid, days, faults

    def say_life(number: int, found: tuple[str, dict[str, list[tuple[int, int, int]]], dict[str, tuple[str, dict[str, str]]]], where: str) -> None:
        """Report the same years of a person once. Only the name shows who it is, so this is a note."""
        pid, days, faults = found
        if (key := (pid, *(day[0][0] for day in days.values()))) not in lives_said:
            lives_said.add(key)
            in_copy.append(f"{name}:{number}: {life_message(pid, faults, where)}")

    def compare_brackets(paragraph: list[tuple[int, str]], text: str) -> None:
        """Compare the life years in brackets right after a full name with the events of the one person who has it."""
        ends: list[int] | None = None
        starts: list[int] = []
        for match in LIFE_BRACKET_RE.finditer(text):
            if not any(life_dates(re.sub(r"(?<![\w-])[^\W\d_]{1,9}-[0-9]{1,9}(?![\w-])[\s,;]{0,3}", "", match[1]).rstrip(" ,;"))[1]) or not (
                    before := NAME_BEFORE_RE.search(text[max(0, match.start() - 260):match.start()])):
                continue
            if ends is None:
                ends = [found.end() for found in SENTENCE_END_RE.finditer(text)]
            at = bisect_right(ends, match.start())
            start, end = ends[at - 1] if at else 0, ends[at] if at < len(ends) else len(text)
            name_at = match.start() - len(before[0])
            lead = text[max(start, name_at - 200):name_at].rstrip("*_[")
            # "the mill of Anna Reed (1849–1922)" and "Jan and Anna Reed (1849–1922)" can give other years.
            if re.search(r"(?:(?<![^\W\d_])(?:of|z|von|de)|[^)\s]\s{1,2}(?:and|i|oraz|a|и|і|й|та|und|e|y|et|&|\+))\s{1,2}$", lead):
                continue
            if found := named_life(before[1], match[1], lead, text[match.end():min(end, match.end() + 300)]):
                starts = starts or [0, *accumulate(len(line) + 1 for _, line in paragraph)]
                say_life(paragraph[bisect_right(starts, match.start()) - 1][0], found, "after the name")

    def fits_life(pid: str, cell: str) -> bool:
        """Say whether a cell such as "b. 1855", "1855–1920" or "b. 1855, d. 1920" gives the years of the events. This is the cheap way to see it."""
        if cell[:3] == "b. " and cell[7:12] in {"", ", d. "}:
            born, died = cell[3:7], cell[12:]
        elif len(cell) == 9 and cell[4] in "–-":
            born, died = cell[:4], cell[5:]
        else:
            return False
        person = stays(pid)
        return len(born) == 4 and all(any(row.get("date_sorted", "")[:4] == year for row in vital().get((person, kind), ())) for kind, year in (("birth", born), ("death", died)) if year)

    def compare_dates(cells: list[str]) -> None:
        """Compare the life dates in the row of one person with the birth and the death in the event register."""
        if cells[0] in person_by_id and fits_life(cells[0], cells[life_at]):
            return
        if not FOUR_DIGITS_RE.search(cells[life_at]) or len(cited := ids(" ".join(cells[:life_at]), person_by_id)) != 1:
            return
        labelled, days = life_dates(cells[life_at])
        pid = cited[0]
        faults = life_faults(pid, labelled, days)
        if not faults or len(ids(" ".join(cells), person_by_id)) != 1:
            return
        row = re.sub(r"\bno (?=[a-z])", "", " | ".join(cells))
        names_cell = " ".join(cells[:life_at])
        person = person_by_id[pid]
        own = next(cell for cell in cells if pid in cell.translate(DASH_FOLD))
        if (quotes_dispute(row) or DENIAL_RE.search(row) or WRONG_DATE_RE.search(row) or KIN_WORD_RE.search(own) or parent_first(own, pid)
                or re.search(r"[&+]|\s(?:and|i|oraz|и|і|та|und|et|e|y)\s", names_cell) or quotes_dispute(person.get("candidate_status", ""))
                or reported_or_namesake(row, row, person.get("preferred_label", "")) or any(known_dispute([pid], shown, event["date_sorted"]) for shown, event in faults.values())):
            return
        warnings.append(f"{name}:{number}: {life_message(pid, faults, 'in this row')}")

    def claim_columns(columns: tuple[str, ...]) -> tuple[int, int] | None:
        """Return the columns with the ID and the text of a claim."""
        by_id = next((i for i, column in enumerate(columns) if re.fullmatch(r"(?:claim )?ids?", column)), 0)
        at = [i for i, column in enumerate(columns) if i != by_id and CLAIM_LABEL_RE.fullmatch(column)]
        return (by_id, at[0]) if len(at) == 1 else None

    def compare_claim(cells: list[str]) -> None:
        """Compare the date in the text of one claim with its only event."""
        text = cells[claim_at[1]]
        cell = cells[claim_at[0]]
        if not FOUR_DIGITS_RE.search(text) or len(cited := [cell] if cell in claim_by_id else ids(cell, claim_by_id)) != 1 or len(events_of(cited[0])) != 1 or not (found := claim_day(cited[0], text)):
            return
        day, event = found
        # The audit already questions a claim in the register with the same date.
        if quotes_dispute(" | ".join(cells)) or known_dispute(split_ids(event.get("person_ids", "")), day, event["date_sorted"]) or claim_day(cited[0], claim_by_id[cited[0]].get("claim_text", "")):
            return
        say_day(number, f"the row for {cited[0]}", day, event, cells)

    def read_life(heading: str) -> None:
        """Keep the years of a heading that holds one person ID and one range of years."""
        years = LIFE_YEARS_RE.findall(heading)
        cited = ids(heading, person_by_id)
        if len(years) == 1 and len(cited) == 1:
            lives.setdefault(cited[0], []).append((number, *map(int, years[0]), heading))
        elif not cited and FOUR_DIGITS_RE.search(heading) and len(heading) < 200 and (match := LIFE_HEADING_RE.fullmatch(heading)) and not any(map(quotes_dispute, headings.values())):
            named_headings.append((number, match[1], match[2]))

    def compare_life(pid: str, number: int, born: int, died: int, heading: str) -> None:
        """Compare the life years in a heading that holds only words of the person's name beside them."""
        faults = [vital_fault(pid, kind, [(year, 0, 0)]) for kind, year in (("birth", born), ("death", died))]
        if not any(faults):
            return
        sure = [next((row for row in vital().get((stays(pid), kind), []) if row.get("status", "").casefold() in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES
                      and SORTED_DATE_RE.fullmatch(row.get("date_sorted", ""))), None) for kind in ("birth", "death")]
        if None in sure:
            return
        years = [int(row["date_sorted"][:4]) for row in sure]
        if years[0] <= born <= died <= years[1]:
            return  # Such a range can name a part of the life.
        rest = re.sub(rf"(?<![\w-]){re.escape(pid)}(?![\w-])", " ", CLAIM_TAG_RE.sub(" ", LIFE_YEARS_RE.sub(" ", re.sub(r"^#+\s+(?:[0-9]{1,3}[.)]\s)?", "", heading))).translate(DASH_FOLD))
        known = {word for label in written_names(person_by_id[pid]) for word in _name_words(label)}
        if re.search(r"[0-9?~≈<>±]", rest) or not {word for word in _name_words(rest) if word[0].isalpha()} <= known | TITLE_WORDS:
            return
        lives_said.add((stays(pid), born, died))
        known_events = ' and '.join(row.get('event_id') or 'its event' for row in sure)
        if all_dead([pid, *(other for row in sure for other in split_ids(row.get("person_ids", "")))]):
            warnings.append(f"{name}:{number}: the heading gives {pid} the life years {born}–{died}, but {known_events} in event-register.csv "
                            f"give {years[0]} and {years[1]}. Check the records, and correct the wrong years.")
        else:
            warnings.append(f"{name}:{number}: the life years of {pid} in this heading are not those of {known_events} in event-register.csv. Check the records, and correct the wrong years.")

    def compare_direction(sentence: str, number: int) -> None:
        """Question a sentence such as "P-0005 was the father of P-0001 (R-0004)" if the register has the two people the other way round."""
        folded = sentence.translate(DASH_FOLD)
        words = dict.fromkeys(re.findall(r"[\w-]+", folded))
        people = [word for word in words if word in person_by_id]
        if len(people) != 2 or len(cited := [word for word in words if word in link_by_id]) != 1:
            return
        row = link_by_id[cited[0]]
        # Most sentences give the parent and the child as the register does.
        kin = re.findall("father|mother|son|daughter", folded[folded.index(people[0]):folded.index(people[1])])
        if len(kin) == 1 and row.get("relationship_type") == "parent-of" and [row.get("person_a_id"), row.get("person_b_id")] == (people if kin[0].endswith("ther") else people[::-1]):
            return
        first, second = (re.search(rf"(?<![\w-]){re.escape(pid)}(?![\w-])", folded) for pid in people)
        linked = {stays(row.get("person_a_id", "")), stays(row.get("person_b_id", ""))}
        if not first or not second or set(people) != {row.get("person_a_id"), row.get("person_b_id")} or len(linked) != 2 or KINSHIP_RE.search(sentence):
            return
        between = re.split(r"\sof\b", folded[first.end():second.start()], maxsplit=1)[-1]
        if (DENIAL_RE.search(sentence) or WRONG_DATE_RE.search(sentence) or KIN_WORD_RE.search(sentence[:first.start()]) or KIN_WORD_RE.search(between) or RECORD_WORD_RE.search(between) or LAST_PERSON_RE.search(between)
                or re.search(r"['’]s\b", between) or re.match(r"[)\]*_]{0,3}['’]s\b", folded[second.end():])):
            return
        if fault := _heading_mismatch(folded, link_by_id, set(people)):
            warnings.append(f"{name}:{number}: {fault}. Check which person is the parent, and correct the wrong one.")

    @lru_cache(maxsize=None)
    def bearers() -> dict[tuple[str, ...], set[str]]:
        """Return the people who can have each name, also in a short or turned form."""
        found: dict[tuple[str, ...], set[str]] = {}
        for pid, person in person_by_id.items():
            for label in written_names(person):
                for words in (*NameIndex.keys(label), *_short_names(_name_words(label, whole=True))[0]):
                    form = _name_form(words)[0]
                    for key in (tuple(form), (*form[1:], *form[:1]), (*form[-1:], *form[:-1])):
                        found.setdefault(key, set()).add(stays(pid))
        return found

    @lru_cache(maxsize=None)
    def labelled() -> dict[str, list[str]]:
        """Return the people of each preferred_label as written, which is faster than names()."""
        found: dict[str, list[str]] = {}
        for pid, person in person_by_id.items():
            found.setdefault(person.get("preferred_label", ""), []).append(pid)
        return found

    @lru_cache(maxsize=None)
    def days_of(name: str, verb: str) -> set[str]:
        """Return the days of the births or deaths of the one person with this preferred_label, as an English text gives them."""
        people = labelled().get(name, ())
        rows = vital().get((stays(people[0]), event_word(verb)), ()) if len(people) == 1 else ()
        return {f"{int(day[8:])} {ENGLISH_MONTHS[int(day[5:7]) - 1]} {day[:4]}" for row in rows if len(day := row.get("date_sorted", "")) == 10 and SORTED_DATE_RE.fullmatch(day) and 0 < int(day[5:7]) < 13}

    def compare_copy(paragraph: list[tuple[int, str]], text: str) -> None:
        """Compare a full birth or death date right after a full name. In a report with the IDs of claims, a paragraph with a grade or a doubt stays open."""
        fitting, graded = 0, None
        for person, verb, day, death in FITTING_DAY_RE.findall(text):
            fitting += (day in days_of(person, verb)) + (death != "" and death in days_of(person, "died"))
        if fitting == len(FOUR_DIGITS_RE.findall(text)):
            return
        starts: list[int] = []
        ends: list[int] | None = None
        for match in FAMILY_COPY_NAME_RE.finditer(text):
            if match[2] != "wurde" and (event_word(match[3]) or SENTENCE_VERBS.get(match[3])) not in {"birth", "death"}:
                continue
            if ends is None:
                ends = [found.end() for found in SENTENCE_END_RE.finditer(text)]
            at = bisect_right(ends, match.start())
            start, end = ends[at - 1] if at else 0, ends[at] if at < len(ends) else len(text)
            lead, rest = text[max(start, match.start() - 200):match.start()].rstrip("*_"), text[match.end():min(end, match.end() + 300)]
            if not DAY_NUMBER_RE.search(rest):
                continue
            if (before := re.search(r"([^\W\d_][\w.'’-]*)\s$", lead)) and (before[1][0].isupper() or before[1] in {"of", "z", "von", "de"}):
                continue
            people = {stays(pid) for pid in labelled().get(match[1]) or names().find(match[1])}
            if len(people) != 1:
                continue
            pid, piece = next(iter(people)), rest
            while piece:
                # "and died on 1 May 1912" goes on with the same person. "and Ewa Reed died" does not.
                words = [found for found in re.finditer(r"[^\W\d_]+", piece) if event_word(found[0]) or found[0] in SENTENCE_VERBS]
                joint = FAMILY_COPY_JOINT_RE.search(piece[:words[1].start()]) if len(words) > 1 else None
                kind = event_word(words[0][0]) or SENTENCE_VERBS[words[0][0]] if words else ""
                rows = vital().get((pid, kind), [])
                sure = [row for row in rows if row.get("status", "").casefold() in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES]
                days = [day_beside_event(f"{match[1]} {piece[:joint.start()] if joint else piece}", row, {pid: match[1]}) for row in rows] if sure else []
                if days and all(len(day) == 10 for day in days) and all(bearers().get(key) == people for key in NameIndex.keys(match[1])) and not (
                        any(pattern.search(lead) for pattern in (KIN_WORD_RE, RECORD_WORD_RE, DENIAL_RE)) or WRONG_DATE_RE.search(lead + rest) or reported_or_namesake(lead, lead + match[1], match[1])) and (
                        family_copy or not (graded := graded_paragraph(text) if graded is None else graded) and not quotes_dispute(text[start:end]) and not doubted_before(text[ends[at - 3] if at > 2 else 0:start][-600:]) and not taken_back(text[end:end + 300], rows) and not any(
                            text[start:end].count(row["date_sorted"][:4]) > (row["date_sorted"][:4] == days[0][:4]) or known_dispute([pid], days[0], row["date_sorted"]) for row in rows)):
                    starts = starts or [0, *accumulate(len(line) + 1 for _, line in paragraph)]
                    number = paragraph[bisect_right(starts, match.start()) - 1][0]
                    eid = sure[0].get("event_id") or "its event"
                    said = (f"the {kind} of {pid} in this sentence is not the date of {eid} in event-register.csv" if not all_dead([pid, *split_ids(sure[0].get("person_ids", ""))]) else
                            f"the sentence gives {days[0]} as the {kind} of {pid}, but {eid} in event-register.csv has {sure[0]['date_sorted']}")
                    in_copy.append(f"{name}:{number}: {said}. Check which date the record gives, and correct the other one.")
                piece = piece[joint.end():] if joint and not joint[1] else ""

    def compare_sentences(paragraph: list[tuple[int, str]]) -> None:
        """Compare the date of a sentence with one claim tag with the event of this claim, and the direction of a parent link."""
        text = " ".join(line for _, line in paragraph)
        ends: list[int] | None = None
        if link_by_id and ("ther of " in text or "son of " in text or "ghter of " in text) and ID_KIN_RE.search(text):
            ends = [match.end() for match in SENTENCE_END_RE.finditer(text)]
            starts = [0, *accumulate(len(line) + 1 for _, line in paragraph)] if len(paragraph) > 1 else [0]
            for start, end in zip([0, *ends], [*ends, len(text)]):
                if " of " in text[start:end] and (match := ID_KIN_RE.search(text, start, end)):
                    compare_direction(text[start:end], paragraph[bisect_right(starts, match.start()) - 1][0])
        if family_copy and events and FOUR_DIGITS_RE.search(text):
            compare_copy(paragraph, text)
        if not FOUR_DIGITS_RE.search(text):
            return
        if events and "(" in text and paragraph[0][0] not in doubtful:
            for part in ([line] for line in paragraph) if arrows else (paragraph,):
                compare_brackets(part, " ".join(line for _, line in part))
        tags = list(CLAIM_TAG_RE.finditer(text))
        if "(" in text or "[" in text and not tags:
            # "Jan Mill (Probable)" holds no ID, so it is no tag.
            tags = [tag for tag in ANY_TAG_RE.finditer(text) if CLAIM_TAG_RE.match(tag[0]) or ids(tag[0], claim_by_id) or ids(tag[0], link_by_id)]
        if events and not family_copy and (arrows or not tags) and paragraph[0][0] not in doubtful:
            # The lines of a page are paragraphs of their own.
            for part in ([line] for line in paragraph) if arrows else (paragraph,):
                compare_copy(part, " ".join(line for _, line in part))
        if not tags:
            return
        if ends is None:
            ends = [match.end() for match in SENTENCE_END_RE.finditer(text)]
        parts = Counter(bisect_right(ends, tag.start()) for tag in tags)
        starts: list[int] = []
        for tag in tags:
            part = bisect_right(ends, tag.start())
            cited = ids(tag[0], claim_by_id)
            start = ends[part - 1] if part else 0
            if parts[part] > 1 or len(cited) != 1 or any(word in OPEN_GRADES for word in re.findall("[a-z]+", tag[0].casefold())):
                continue
            lead, rest = text[start:tag.start()], text[tag.end():ends[part] if part < len(ends) else len(text)]
            plain, more = bool(CLAIM_TAG_RE.match(tag[0])), bool(re.search(r"[^\W_]", rest))
            if "?" in rest or more and other_matter(rest) or (more or not plain) and ids(f"{lead} {rest}", claim_by_id):
                continue
            if not plain:
                lead = re.sub(rf"[\s,;:\[{DASHES}-]{{1,9}}$", "", lead)
            if found := claim_day(cited[0], lead):
                starts = starts or [0, *accumulate(len(line) + 1 for _, line in paragraph)]
                say_day(paragraph[bisect_right(starts, tag.start()) - 1][0], f"the sentence for {cited[0]}", *found, lead)

    def doubted_before(previous: str) -> bool:
        """Say whether the two sentences before a date leave it open, as in "There are two versions"."""
        return bool(previous) and (quotes_dispute(previous) or bool(DOUBT_BEFORE_RE.search(previous)))

    def taken_back(following: str, rows: list[dict[str, str]]) -> bool:
        """Say whether the next sentence doubts the date, as in "That date is wrong" or "The act gives 1855, not 1852"."""
        following = following[:end.end()] if (end := SENTENCE_END_RE.search(following)) else following
        if RECORD_WORD_RE.search(following) and any(row["date_sorted"][:4] in following for row in rows):
            return True
        return bool(DATE_LABEL_RE.search(following.casefold()) or any(row["date_sorted"][:4] in following for row in rows)) and bool(
            quotes_dispute(following) or WRONG_DATE_RE.search(following) or DENIAL_RE.search(following))

    def graded_paragraph(text: str) -> bool:
        """Say whether a paragraph has a grade for an ID or cites an open claim."""
        cited = [*ids(text, claim_by_id), *ids(text, link_by_id)]
        return bool(cited) and bool(GPS_WORD_RE.search(text) or any({**link_by_id.get(item, {}), **claim_by_id.get(item, {})}.get("status", "").casefold() in OPEN_GRADES for item in cited))

    def other_matter(rest: str) -> bool:
        """Say whether the words after a tag can change what the sentence says about its date, such as another year, event or doubt."""
        plain = re.sub(r"\([^()]{0,80}\)", " ", rest)
        return bool(FOUR_DIGITS_RE.search(rest) or any(event_word(word) or word.casefold() in SENTENCE_VERBS or group_key(word) in EVENT_TYPE_WORDS for word in re.findall(r"[^\W\d_]+", rest))
                    or any(pattern.search(rest) for pattern in (DENIAL_RE, WRONG_DATE_RE, STORY_RE, SAID_BY_RE)) or quotes_dispute(rest) or RECORD_WORD_RE.search(plain))

    def claim_day(cid: str, text: str) -> tuple[str, dict[str, str]] | None:
        """Return the day that a text gives for the one birth, death or marriage of a claim, and this event, if they differ. A claim that failed can quote a wrong date."""
        row, linked = claim_by_id[cid], events_of(cid)
        if not linked or len(linked) == 1 and SORTED_DATE_RE.fullmatch(there := linked[0].get("date_sorted", "")) and repeats_day(text, there):
            return None
        subjects = set(split_ids(row.get("subject_person_ids", "")))
        found = [event for event in linked if event_kind(event.get("event_type", ""))[0] in {"birth", "death", "marriage", "wedding"}]
        if row.get("status", "").casefold() in OPEN_GRADES or len(found) != 1 or subjects and subjects.isdisjoint(split_ids(found[0].get("person_ids", ""))):
            return None
        day = day_beside_event(text, found[0], {pid: person_by_id.get(pid, {}).get("preferred_label", "") for pid in split_ids(found[0].get("person_ids", ""))}, subjects)
        return (day, found[0]) if day else None

    @lru_cache(maxsize=None)
    def living_words() -> dict[str, set[str]]:
        return people_by_word((pid, label) for pid, person in person_by_id.items() if possibly_living(person) for label in written_names(person))

    def about_others(said: str | list[str], people: Iterable[str], linked: bool, *days: str) -> bool:
        """Say whether a sentence, or any cell of a row, can name somebody besides these people. Without a link from the event to the claim, any other name counts, except in a place or a record, and so does a day of the last 110 years."""
        if not linked and keeps_private(["unknown"], *days):
            return True
        own = [label for pid in people for label in written_names(person_by_id.get(pid, {}))]
        parts = [(said, not linked)] if isinstance(said, str) else [(cell, not linked and not OTHER_NAMES_LABEL_RE.search(column)) for cell, column in zip(said, header or ())]
        return any(names_another(re.sub(r"[*`]", "", text), own, living_words(), strangers) for text, strangers in parts)

    def say_day(number: int, where: str, day: str, event: dict[str, str], said_in: str | list[str]) -> None:
        people, kind = split_ids(event.get("person_ids", "")), event_kind(event.get("event_type", ""))[0]
        if any(row.get("date_sorted", "").startswith(day) for pid in people for row in vital().get((stays(pid), EVENT_TYPE_WORDS.get(kind, kind)), ())):
            return  # Another event of this person has the day. The audit questions two births on its own.
        eid = event.get("event_id") or "its event"
        said = (f"the date in {where} is not the date of {eid} in event-register.csv" if not all_dead(people) or about_others(said_in, people, bool(event.get("claim_ids")), day, event["date_sorted"]) else
                f"{where} gives {day}, but {eid} in event-register.csv has {event['date_sorted']}")
        warnings.append(f"{name}:{number}: {said}. Check which date the record gives, and correct the other one.")

    def events_of(cid: str) -> list[dict[str, str]]:
        nonlocal by_claim
        if by_claim is None:
            by_claim = {}
            for row in events:
                if row.get("status", "").casefold() not in {"disproven", "contradicted"}:
                    for linked in split_ids(row.get("claim_ids", "")):
                        by_claim.setdefault(linked, []).append(row)
            by_claim.update((cid, [row]) for cid, row in events_without_link(events, claim_by_id.values(), stays).items())
        return by_claim.get(cid, [])

    def row_columns(columns: tuple[str, ...]) -> tuple[int, int] | None:
        """Return the columns with the date and the event in a chronology such as "Date (Calendar) | Event | Status"."""
        at = [i for i, column in enumerate(columns) if DATE_LABEL_RE.search(column)]
        what = [i for i, column in enumerate(columns) if EVENT_LABEL_RE.search(column)]
        return (at[0], what[0]) if len(at) == len(what) == 1 and at != what and WRITTEN_LABEL_RE.match(columns[at[0]]) and not quotes_dispute(" | ".join(columns)) else None

    def single_matter(what: str, cid: str, event: dict[str, str]) -> bool:
        """Say whether a chronology cell holds only the event of its claim. The registers give the names and the places."""
        known = [claim_by_id.get(cid, {}).get("claim_text", ""), *(" ".join(written_names(person_by_id[pid])) for pid in split_ids(event.get("person_ids", "")) if pid in person_by_id),
                 *(f"{row.get('name_as_written', '')} {row.get('modern_name', '')}" for row in place_rows if event.get("place_id") and row.get("place_id") == event["place_id"])]
        return only_event(what, " ".join(known))

    def compare_contrary(item: str, said: str, in_table: bool = False) -> None:
        """Question a cell or a label that gives no contradictions for a claim or a link with contrary records. A cell gets a note if the rationale settles them."""
        if not NONE_WORD_RE.fullmatch(said.strip(" *_`.!")):
            return
        row, register = (claim_by_id[item], "claims-register.csv") if item in claim_by_id else (link_by_id[item], "relationship-register.csv")
        if held := split_ids(row.get("contradicting_artifact_ids", "")):
            settled = in_table and not unnamed_contrary(row.get("rationale", ""), held)
            (in_copy if settled else warnings).append(f"{name}:{number}: the report gives no contradictions for {item}, but its row in {register} lists {first_five(held)}. "
                            f"Name {'this record' if len(held) == 1 else 'these records'} in the report, or correct the register row.")

    def plain_sentence(text: str) -> str:
        if "](" in text:
            text = re.sub(r"\[([^\[\]]*)\]\([^()]*\)", r"\1", text)
        return " ".join(text.replace("*", "").replace("_", "").replace("`", "").casefold().split()).rstrip(" .!;")

    def leaves_open(text: str) -> bool:
        plain = re.sub(r"\bno\b\.?\s?(?=[0-9])", "", text)  # "act no. 12" denies nothing.
        plain = re.sub(r"\bMay\b(?=,?\s[0-9])|(?<=[0-9]\s)May\b", "", plain)
        return ("?" in plain or bool(STORY_RE.search(plain.casefold())) or any(pattern.search(plain) for pattern in (GPS_WORD_RE, DENIAL_RE, OPEN_WORD_RE, TRANSLATED_GRADE_RE)) or quotes_dispute(plain)
                or any(word in claim_by_id or word in link_by_id for word in re.findall(r"[\w-]+", plain.translate(DASH_FOLD))))

    def open_beside(paragraph: list[tuple[int, str]], cid: str, after: bool) -> bool:
        """Say whether the paragraph before or after a sentence leaves it open. Its words belong to another claim if it names only others."""
        text = "\n".join(line for _, line in paragraph)
        named = ids(text, claim_by_id)
        return (cid in named or not named) and leaves_open(text[:80] if after else text[-80:])

    def compare_open_claims() -> None:
        """Question a sentence that repeats the whole text of an open claim, if nothing near it gives a grade or a doubt."""
        stated: dict[str, str] = {}
        for cid, row in claim_by_id.items():
            if row.get("status", "").casefold() in {"unresolved", "possible"} and row.get("claim_text", "").count(" ") > 2:
                stated.setdefault(plain_sentence(row["claim_text"]), cid)
        firm: set[str] | None = None  # The texts of the other claims.
        intro = ""
        for at, paragraph in enumerate(paragraphs if stated else ()):
            text = "\n".join(line for _, line in paragraph)
            mark = re.match(r"(?:[-*+]|\d{1,3}[.)])\s+", text)
            if not mark:
                intro = text if text.rstrip("*_` ").endswith(":") else ""
            if any(word in claim_by_id for word in re.findall(r"\w+-\w+", text)):
                continue  # leaves_open gives the same answer later.
            start = mark.end() if mark else 0
            sentences = []
            for end in (*(match.start() + 1 for match in SENTENCE_END_RE.finditer(text, start)), len(text)):
                sentences.append((start, plain_sentence(text[start:end])))
                start = end
            for i, (begin, _) in enumerate(sentences):
                # An initial such as "J." can divide one sentence.
                key = next((key for n in range(1, 5) if (key := " ".join(part for _, part in sentences[i:i + n])) in stated), "")
                if not key:
                    continue
                if firm is None:
                    firm = {plain_sentence(row.get("claim_text", "")) for row in claim_by_id.values() if row.get("status", "").casefold() not in {"unresolved", "possible"}}
                if key in firm:
                    continue
                cid = stated[key]
                beside = [open_beside(paragraphs[n], cid, n > at) for n in (at - 1, at + 1) if 0 <= n < len(paragraphs) and paragraphs[n] and over[paragraphs[n][0][0]] == over[paragraph[0][0]]]
                if not any(beside) and not any(map(leaves_open, (text, intro, *over[paragraph[0][0]].values()))):
                    grade = claim_by_id[cid]["status"].capitalize()
                    begin += len(text[begin:]) - len(text[begin:].lstrip())
                    warnings.append(f"{name}:{paragraph[text.count(chr(10), 0, begin)][0]}: this sentence states {cid} as a fact, but its grade in the register is {grade}. "
                                    f"Put the tag [{cid}: {grade}] beside it, or say in the sentence that the question is open.")
                    del stated[key]

    def compare_row(cells: list[str]) -> None:
        """Compare the date of a chronology row with the event of its one claim. The date can be Julian."""
        shown, what = cells[row_at[0]], cells[row_at[1]]
        if not FOUR_DIGITS_RE.search(shown):
            return
        whole = " | ".join(cells)
        if len(cited := ids(whole, claim_by_id)) != 1 or claim_by_id[cited[0]].get("status", "").casefold() in OPEN_GRADES:
            return
        kinds = {"birth", "death", "marriage", "baptism", "burial"}

        def kind_of(event: dict[str, str]) -> str:
            kind = event_kind(event.get("event_type", ""))[0]
            return "marriage" if kind == "wedding" else EVENT_TYPE_WORDS.get(kind, kind)

        # Another word at the start, as in "Will proved after the death of Jan", gives the row another subject.
        said = event_words(re.sub(r"\[[^\[\]]*\]", " ", what)) & kinds | {starts_with_event(what)}
        found = [event for event in events_of(cited[0]) if {kind_of(event)} == said]
        if len(found) != 1:
            return
        event, there = found[0], found[0].get("date_sorted", "")
        match = re.fullmatch(r"([^()\[\],]{4,40}?)\s{0,3}[,(\[]\s{0,3}([^\W\d_][^()\[\]0-9]{1,40})[)\]]?", shown)
        if match and not (JULIAN_RE.match(group_key(match[2])) or NEW_STYLE_RE.search(group_key(match[2]))):
            return
        # Only a date that misses the event in both calendars counts.
        if not (day := other_day(plain_days(match[1] if match else shown), event)) or match and not report_date_fault(shown, there):
            return
        if len(day) == 4 and abs(int(day) - int(there[:4])) < 2:
            return  # The age in a census can move the year by one.
        if not single_matter(what, cited[0], event):
            return
        people, subjects = split_ids(event.get("person_ids", "")), split_ids(claim_by_id[cited[0]].get("subject_person_ids", ""))
        own = set(map(stays, people))
        plain = re.sub(r"\bno\b\.?\s?(?=[0-9])", "", whole)  # "act no. 12" denies nothing.
        rest = " | ".join(cell for i, cell in enumerate(cells) if i != row_at[0])
        if (own.isdisjoint(map(stays, subjects or people)) or not own.issuperset(map(stays, ids(whole, person_by_id))) or KIN_WORD_RE.search(MARRIAGE_CELL_RE.sub("", plain))
                or any(pattern.search(plain) for pattern in (OTHER_ACT_RE, DENIAL_RE, WRONG_DATE_RE)) or quotes_dispute(plain)
                or reported_or_namesake(rest, rest, " ".join(person_by_id.get(pid, {}).get("preferred_label", "") for pid in people))
                or (there[:4] in rest if there[:4] != day[:4] else any("{:04d}-{:02d}-{:02d}".format(*other) == there for other in full_dates(rest)))
                or known_dispute(people, day, there) or claim_day(cited[0], claim_by_id[cited[0]].get("claim_text", ""))):
            return
        say_day(number, f"the row for {cited[0]}", day, event, cells)

    @lru_cache(maxsize=None)
    def by_kind() -> dict[tuple[str, str], list[dict[str, str]]]:
        """Return the events of each person and kind. Another event than a marriage of several people can name the parents."""
        found: dict[tuple[str, str], list[dict[str, str]]] = {}
        for row in events:
            kind = event_kind(row.get("event_type", ""))[0]
            kind = "marriage" if kind == "wedding" else EVENT_TYPE_WORDS.get(kind, kind)
            own = set(map(stays, split_ids(row.get("person_ids", ""))))
            if row.get("status", "").casefold() not in {"disproven", "contradicted"} and (len(own) == 1 or kind == "marriage"):
                for pid in own:
                    found.setdefault((pid, kind), []).append(row)
        return found

    @lru_cache(maxsize=None)
    def by_word() -> dict[str, set[str]]:
        """Return the people of each word of a name."""
        found: dict[str, set[str]] = {}
        for pid, person in person_by_id.items():
            for word in re.findall(r"[^\W\d_]{2,}", _fold(" ".join(written_names(person)))):
                found.setdefault(word, set()).add(stays(pid))
        return found

    def about_another(text: str, people: Iterable[str]) -> bool:
        """Say whether a cell can name another person: two words of a name, or one word of a name of somebody who can be living."""
        own = set(map(stays, people))
        shared: Counter[str] = Counter()
        for word in set(re.findall(r"[^\W\d_]{2,}", _fold(text))):
            if own.isdisjoint(bearers := by_word().get(word, set())):
                shared.update(bearers)
        return any(count > 1 or not all_dead([pid]) for pid, count in shared.items())

    @lru_cache(maxsize=None)
    def by_person() -> dict[str, list[tuple[str, str, str]]]:
        found: dict[str, list[tuple[str, str, str]]] = {}
        for row in events:
            if kind := row.get("event_type", "").casefold():
                for pid in split_ids(row.get("person_ids", "")):
                    found.setdefault(pid, []).append((row.get("date_sorted", ""), kind, row.get("status", "").casefold()))
        return found

    def compare_unlinked(cells: list[str], columns: tuple[str, ...], people: list[str], day: str) -> None:
        """Compare the date and the grade of a chronology row without a claim with the only event of this kind of its person."""
        what = next(iter(places(EVENT_LABEL_RE.search, columns)), None)
        if what is None:
            return
        whole = " | ".join(cells)
        said = event_words(re.sub(r"\[[^\[\]]*\]|\([^()]*\)", " ", cells[what])) & {"birth", "death", "marriage", "baptism", "burial"}
        found = by_kind().get((stays(people[0]), *said), []) if len(said) == 1 else []
        if len(found) != 1 or ids(whole, link_by_id):
            return
        event, there = found[0], found[0].get("date_sorted", "")
        own, records, held = split_ids(event.get("person_ids", "")), ids(whole, artifact_by_id), split_ids(event.get("artifact_ids", ""))
        # A row with other records can give what another source says.
        if (not set(map(stays, people)) <= set(map(stays, own)) or records and held and set(records).isdisjoint(held) or OTHER_ACT_RE.search(whole)
                or any(map(quotes_dispute, (*headings.values(), *columns))) or not single_matter(cells[what].replace("*", ""), "", event) or "?" in cells[what] or about_another(cells[what], people)):
            return
        grades = {word for i in {what, *places(GRADE_LABEL_RE.fullmatch, columns)} for part in re.split(r"[,;()\[\]/]", cells[i]) if (word := part.strip(" *_`").casefold()) in GPS_STATUSES}
        grade, registered = grades.pop() if len(grades) == 1 else "", event.get("status", "").casefold()
        eid = event.get("event_id") or "its event"
        where = f"the row for the {said.pop()} of {' and '.join(people)}"
        shared = min(len(day), len(there))
        if SORTED_DATE_RE.fullmatch(day) and SORTED_DATE_RE.fullmatch(there) and day[:shared] != there[:shared]:
            written = (event.get("date_as_written", ""), *(cell for i, cell in enumerate(cells) if i in places(DATE_LABEL_RE.search, columns) and i not in places(NORMAL_DATE_RE.fullmatch, columns)))
            if (grade in OPEN_GRADES | {"possible"} or registered not in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES or known_dispute(people, day, there)
                    or any(is_loose(text) or ABOUT_RE.match(group_key(text)) for text in written)):
                return
            said_day = f"{where} gives {day}, but {eid} in event-register.csv has {there}" if all_dead([*people, *own]) and not about_others(cells, [*people, *own], False, day, there) else f"the date in {where} is not the date of {eid} in event-register.csv"
            # If the written date of the row fits the event, only its second date holds a slip.
            slip = any(report_date_fault(cell, day) and not report_date_fault(cell, there) for cell in written[1:])
            if not slip or len(day) < 10:  # compare_written names a whole day.
                (in_copy if slip else warnings).append(f"{name}:{number}: {said_day}. Check which date the record gives, and correct the other one.")
        elif grade and registered in GPS_STATUSES and grade != registered:
            warnings.append(f"{name}:{number}: {where} gives the grade {grade.capitalize()}, but {eid} in event-register.csv has {registered.capitalize()}. "
                            "Check the evidence, and correct the wrong grade.")

    def compare_chronology(cells: list[str], columns: tuple[str, ...]) -> None:
        person_at = [i for i in places(PERSON_LABEL_RE.search, columns) if i not in places(OTHER_PERSON_RE.search, columns)]
        date_at = next(iter(places(NORMAL_DATE_RE.fullmatch, columns)), None)
        if len(person_at) != 1 or date_at is None:
            return
        whole = " | ".join(cells)
        cited, people = ids(whole, claim_by_id), ids(cells[person_at[0]], person_by_id)
        if person_at[0] == 0 and cited:
            return
        if not cited and people:  # Most rows agree with an event.
            day, lower = cells[date_at], whole.casefold()
            if any(there == day and kind in lower and status in lower for there, kind, status in by_person().get(people[0], ())):
                return
        if len(cited) > 1 or not people or len(ids(whole, person_by_id)) != len(people) or KIN_WORD_RE.search(MARRIAGE_CELL_RE.sub("", whole)):
            return
        if not cited:
            compare_unlinked(cells, columns, people, cells[date_at].translate(DASH_FOLD))
            return
        cid = cited[0]
        subjects = split_ids(claim_by_id[cid].get("subject_person_ids", ""))
        labels = {pid: person_by_id.get(pid, {}).get("preferred_label", "") for pid in (*people, *subjects)}
        if set(people).isdisjoint(subjects) and KIN_WORD_RE.search(whole):
            return  # A spouse can stand in the row of a marriage.
        if set(people).isdisjoint(subjects) and other_people_warning(name, people, [cid], claim_by_id, set(person_by_id), merged, "", labels=labels):
            warnings.append(f"{name}:{number}: this row names {first_five(people)}, but {cid} is about {first_five(subjects)}. Check the person ID and the claim ID.")
            return
        day = cells[date_at].translate(DASH_FOLD)
        written = " ".join(cell for i, cell in enumerate(cells) if i != date_at and i in places(DATE_LABEL_RE.search, columns))
        if OTHER_ACT_RE.search(whole):
            return
        kept = set(map(stays, people))
        found = [row for row in events_of(cid) if kept & set(map(stays, split_ids(row.get("person_ids", ""))))]
        if len(found) != 1:
            return
        event, there = found[0], found[0].get("date_sorted", "")
        kind = event_kind(event.get("event_type", ""))[0]
        kind = EVENT_TYPE_WORDS.get(kind, kind)
        what = next(iter(places(EVENT_LABEL_RE.search, columns)), None)
        shown, own = whole if what is None else cells[what], "marriage" if kind == "wedding" else kind
        # With another date, the row can be about another event of the claim.
        said = event_words(re.sub(r"\[[^\[\]]*\]|\([^()]*\)", " ", shown)) & {"birth", "death", "marriage", "baptism", "burial"} if (
            day and there.startswith(day) and own in {"birth", "death", "marriage"} and own not in shown.casefold()) else set()
        if (len(said) == 1 and said <= {"birth", "death", "marriage"} and own not in said and not said & event_words(claim_by_id[cid].get("claim_text", ""))):
            warnings.append(f"{name}:{number}: the row for {cid} names a {said.pop()}, but {event.get('event_id') or 'its event'} in event-register.csv is a {own}. "
                            "Check the event and the claim ID.")
            return
        if not SORTED_DATE_RE.fullmatch(day) or is_loose(written) or ABOUT_RE.match(group_key(written)):
            return
        shared = min(len(day), len(there))
        if (SORTED_DATE_RE.fullmatch(there) and day[:shared] != there[:shared] and kind and event_words(kind) <= event_words(whole)
                and not is_loose(event.get("date_as_written", "")) and not ABOUT_RE.match(group_key(event.get("date_as_written", ""))) and (what is None or single_matter(cells[what], cid, event))):
            eid = event.get("event_id") or "its event"
            said = (f"the date in the row for {cid} is not the date of {eid} in event-register.csv" if not all_dead([*people, *split_ids(event.get("person_ids", ""))]) or about_others(cells, [*people, *split_ids(event.get("person_ids", ""))], bool(event.get("claim_ids")), day, there) else
                    f"the row for {cid} gives {day}, but {eid} in event-register.csv has {there}")
            warnings.append(f"{name}:{number}: {said}. "
                            "Check which date the record gives, and correct the other one.")

    for number, line in enumerate(lines, start=1):
        stripped = line.strip()
        if commented or not fence and stripped.startswith("<!--") and "-->" not in stripped and last_comment_end >= number:
            commented = "-->" not in stripped
            continue
        if mark := re.match(r"`{3,}(?!.*`)|~{3,}", stripped):
            if fence and stripped.startswith(fence) and not stripped.strip(fence[0]):
                fence = ""
            elif not fence and fence_ends.get(mark[0][:3], -1) >= number:
                fence = mark[0]
            label = None
            continue
        if fence or not stripped or re.fullmatch(r"<!--[^>]*-->", stripped):
            if not fence and not stripped:
                header = None
            continue
        depth = len(stripped) - len(stripped.lstrip("#")) if stripped[0] == "#" and re.match(r"#{1,6}\s", stripped) else 0
        if label:
            following = BARE_LABEL_RE.match(stripped)
            if depth and depth <= max(label[1], 1) or re.fullmatch(r"[-*_](?:\s?[-*_]){2,}", stripped) or following and not re.search(r"\d", following[1]):
                empty.append(f"line {label[0]}")
            label = None
        if depth:
            level, header, listing = depth, None, False
            old_levels = {n: old for n, old in old_levels.items() if n < depth} | {depth: bool(OLD_LIST_RE.search(re.sub(r"(?i)\bfamily history\b", "", stripped)))}
            items = [*ids(stripped, claim_by_id), *ids(stripped, link_by_id)]
            section = items[0] if len(items) == 1 else "" if items or depth <= 3 else section
            headings = {n: text for n, text in headings.items() if n < depth} | {depth: stripped}
            if ranges and not any(old_levels.values()):
                compare_range(stripped)
            if events and not any(old_levels.values()):
                read_life(stripped)
            continue
        if any(old_levels.values()):
            continue
        if ranges:
            compare_range(stripped)
        if stripped[0] == "|":
            cells = [cell.strip().strip("`*_ ") for cell in re.split(r"(?<!\\)\|", stripped[1:].removesuffix("|"))]
            following = lines[number].strip() if number < len(lines) else ""
            if "-" in following and "|" in following and re.fullmatch(r"[\s|:-]+", following):
                header = tuple(cell.casefold().replace("_", " ") for cell in cells)
                records_at = [i for i, column in enumerate(header) if i and RECORD_LABEL_RE.search(column) and not OTHER_LABEL_RE.search(column)]
                dated = any(map(NORMAL_DATE_RE.fullmatch, header))
                vital_at = vital_columns(header) if events else ()
                # Both templates list the accepted people under a heading that also names the candidates.
                sure = bool(events) and not any(quotes_dispute(re.sub(r"(?i)\bcandidates?\b", "", text)) for text in headings.values())
                life_at = life_column(header) if sure else 0
                claim_at = claim_columns(header) if sure else None
                row_at = row_columns(header) if sure and not dated else None
                sure = sure and not any(SOURCE_COLUMN_RE.search(column) and column != "candidate status" for column in header)
            elif len(cells) > 1 and not any(cells):
                empty.append(f"line {number}")
            elif header and len(cells) == len(header):
                before = len(warnings)
                if dated:
                    compare_chronology(cells, header)
                    if len(warnings) == before or " the row for the " in warnings[-1]:  # From compare_unlinked.
                        compare_written(cells, header)
                if vital_at:
                    compare_vital(cells)
                if life_at:
                    compare_dates(cells)
                if claim_at:
                    compare_claim(cells)
                if row_at and len(warnings) == before:
                    compare_row(cells)
                if sure and "(" in line and len(warnings) == before:
                    for cell in cells:
                        if cell.endswith(")") and (match := LIFE_BRACKET_RE.search(cell)) and match.end() == len(cell) and (own := NAME_BEFORE_RE.fullmatch(cell[:match.start()])):
                            others = " | ".join(other for other in cells if other is not cell)
                            if not KIN_WORD_RE.search(others) and (found := named_life(own[1], match[1], "", others)):
                                say_life(number, found, "after the name")
                if results:
                    compare_search(cells, header)
                if cells[0] in person_by_id and len(cells) > 1:
                    compare_name(cells, header)
                if cells[0] in artifact_by_id:
                    compare_artifact(cells, header)
                if arrows and len(at := [cell for cell in cells if ARROW_RE.search(cell)]) == 1 and len(cited := ids(" ".join(cells), link_by_id)) == 1:
                    if fault := page_link(at[0], link_by_id[cited[0]], person_by_id, names, stays):
                        warnings.append(f"{name}:{number}: {cited[0]} {fault}")
                first = cells[:1] if cells[0] in claim_by_id or cells[0] in link_by_id else [*ids(cells[0], claim_by_id), *ids(cells[0], link_by_id)]
                if len(first) == 1 and records_at:
                    compare_records(first[0], " ; ".join(cells[i] for i in records_at))
                if len(first) == 1 and len(at := places(CONTRARY_LABEL_RE.fullmatch, header)) == 1:
                    compare_contrary(first[0], cells[at[0]], True)
            continue
        header = None
        if not prose or prose[-1][0] != number - 1 or family_copy and arrows or re.match(r"[-*+]\s|\d{1,3}[.)]\s", stripped) or (label_at := LABEL_RE.match(stripped)) and event_word(label_at[1]):
            prose = []
            paragraphs.append(prose)
            over[number] = headings
            if any(map(quotes_dispute, headings.values())):
                doubtful.add(number)
        prose.append((number, stripped))
        if stripped[0] in "*-+" and "**" in stripped[:6] and BARE_LABEL_RE.fullmatch(stripped):
            label = number, level
        if section and "**" in stripped[:6] and (said := BARE_LABEL_RE.match(stripped)) and CONTRARY_LABEL_RE.fullmatch(said[1].strip()):
            compare_contrary(section, stripped[said.end():].strip("*_` ") or next(filter(None, map(str.strip, lines[number:number + 2])), ""))
        if section and (support := SUPPORT_LINE_RE.match(stripped)):
            compare_records(section, support[1])
            listing = True
        elif listing and re.match(r"[-*+]\s|\d{1,3}[.)]\s", stripped) and "**" not in stripped[:6]:
            compare_records(section, stripped)
        else:
            listing = False
    if label:
        empty.append(f"line {label[0]}")
    for pid, found in lives.items():
        if len(found) == 1:  # Two headings with years can divide one life.
            compare_life(pid, *found[0])
    by_heading: dict[str, set[str]] = {}
    for _, person, years in named_headings:
        by_heading.setdefault(person, set()).add(years.translate(DASH_FOLD).strip(" ,"))
    heading_years = {line_at: by_heading[person] for line_at, person, _ in named_headings}  # Two headings with years can divide one life.
    shown_lives = [(line_at, found) for line_at, person, years in named_headings if (found := named_life(person, years))]
    for line_at, found in shown_lives:
        if len(heading_years[line_at]) == 1:
            say_life(line_at, found, "in this heading")
    if events or link_by_id:
        for paragraph in paragraphs:
            compare_sentences(paragraph)
    if not arrows:  # A page can give the grade of a sentence in a part of its own.
        compare_open_claims()
    return warnings, in_copy + ([f"{name}: {len(empty)} empty template {'part' if len(empty) == 1 else 'parts'}: {first_five(empty)}. "
                      "Fill the table row or the label, or remove it."] if empty else [])


def count_grades(rows: list[dict[str, str]]) -> dict[str, int]:
    """Count the rows of each status. "probable" is the grade Probable."""
    counts: Counter[str] = Counter()
    for status, count in Counter(row.get("status", "") for row in rows).items():
        counts[status.capitalize() if status.casefold() in GPS_STATUSES else status or "(blank)"] += count
    return dict(counts)


def no_registers(case_dir: Path) -> str:
    """Say in one message that a folder holds no register, and name the folders inside it that do."""
    try:
        inside = sorted(path.parent.name for path in case_dir.glob("*/claims-register.csv") if path.is_file())
    except OSError:
        inside = []
    where = f" The registers stand in {', '.join(map(clean_text, inside[:3]))}{f' and {len(inside) - 3} more' if len(inside) > 3 else ''}. Give that folder after --case-dir." if inside else ""
    return (f"Missing required registers: {', '.join(REQUIRED_COLUMNS)}. The folder holds none of them.{where} "
            f"To start a new case here, run {tool_command('evidence_audit.py', case_dir, '--init')}.")


# These warnings count the records or claims behind a row. The others stay, because a row with a cell too many cannot cause them.
NEEDS_RECORDS_RE = re.compile(r"[\w-]{1,60}: (?:status '[^']{0,80}' (?:has |rests )|[^:;]{0,80}?(?:rests only on |fewer than 2 independent chains)|all supporting artifacts are lead-only|multiple independence_groups|declared independence_group|no supporting_artifact_ids)")
UNKNOWN_ID_RE = re.compile(r": unknown [a-z_]+(?: entry)? ([\w-]+)")


def audit_case(case_dir: Path, report: Path | None = None) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    notes: list[str] = []
    data: dict[str, list[dict[str, str]]] = {}
    # The IDs of rows with a cell too many, and the count of these rows. The columns after the comma hold the values of their neighbors.
    shifted_ids: set[str] = set()
    shifted_rows: dict[str, list[Row]] = {}

    def whole_rows(filename: str, rows: list[dict[str, str]], file_errors: list[str]) -> list[dict[str, str]]:
        """Return the rows that the audit can check, and say in the errors which ones it leaves out."""
        shifted = {row.shifted: row for row in rows if row.shifted}
        if not shifted or filename not in {"artifact-register.csv", "claims-register.csv", "relationship-register.csv", "event-register.csv"}:
            return rows
        file_errors[:] = [error + (" Until then the audit does not check this row, and leaves out the warnings that need it." if error in shifted else "") for error in file_errors]
        # An ID in another cell can be of another row.
        shifted_ids.update(row.cells[0] for row in shifted.values() if next(iter(row)).strip() == REGISTER_SCHEMAS[filename][0] and ROW_ID_RE.fullmatch(row.cells[0]))
        shifted_rows[filename] = [*shifted.values()]
        return [row for row in rows if not row.shifted]

    # A folder without any register is often the wrong folder.
    no_register = not any((case_dir / filename).is_file() for filename in REQUIRED_COLUMNS)
    if no_register:
        errors.append(no_registers(case_dir))
    for filename, required in REQUIRED_COLUMNS.items():
        path = case_dir / filename
        if not path.is_file():
            if not no_register:
                errors.append(f"Missing required register: {filename}")
            data[filename] = []
            continue
        rows, file_errors = read_csv(path, required)
        rows = whole_rows(filename, rows, file_errors)
        errors.extend(file_errors)
        warnings.extend(sheet_errors(filename, rows))
        notes.extend(chat_marks(path, rows))
        data[filename] = rows

    persons = data["person-register.csv"]
    warnings.extend(damaged_names("person-register.csv", persons, ("preferred_label",)))
    artifacts = data["artifact-register.csv"]
    claims = data["claims-register.csv"]
    relationships = data["relationship-register.csv"]

    for rows, field, label in [
        (persons, "person_id", "person"),
        (artifacts, "artifact_id", "artifact"),
        (claims, "claim_id", "claim"),
        (relationships, "relationship_id", "relationship"),
    ]:
        dups = duplicate_ids(rows, field)
        if dups:
            errors.append(f"Duplicate {label} IDs: {', '.join(dups)}")
        for row in rows:
            if not row.get(field, ""):
                warnings.append(f"{field}: blank ID at CSV line {row.number}")

    person_ids = {r["person_id"] for r in persons if r.get("person_id")}
    labels = {r["person_id"]: r.get("preferred_label", "") for r in persons if r.get("person_id")}
    artifact_by_id = {r["artifact_id"]: r for r in artifacts if r.get("artifact_id")}
    claim_by_id = {r["claim_id"]: r for r in claims if r.get("claim_id")}
    ambiguous = {r["relationship_id"] for r in relationships if r.get("relationship_id") in claim_by_id}
    for shared_id in sorted(ambiguous):
        errors.append(f"{shared_id}: claim_id and relationship_id must be distinct")

    merged: dict[str, str] = {}
    excluded: set[str] = set()
    mutual: set[str] = set()
    for row in persons:
        candidate = row.get("candidate_status", "")
        if pid := row.get("person_id", ""):
            if match := MERGED_RE.match(candidate):
                merged[pid] = next((word for word in re.findall(r"[\w-]+", candidate) if word in person_ids and word != pid), "")
                if match["mutual"]:
                    mutual.add(pid)
            elif REJECTED_RE.match(candidate) and not NAMESAKE_STATUS_RE.match(candidate):
                excluded.add(pid)
            elif MERGE_WORD_RE.match(candidate) and not DENIAL_RE.search(candidate) and (
                    other := next((word for word in re.findall(r"[\w-]+", candidate) if word in person_ids and word != pid), "")):
                notes.append(f"{pid}: candidate_status names {other}, but the audit does not read these words. "
                             f"If {pid} left the tree, write merged into {other}, duplicate of {other}, or rejected: REASON.")
    # Merged rows are one person, so each of them takes the most private status of the group. The checks of the status itself read the own one.
    own_status = {row.get("person_id", ""): possibly_living(row) for row in persons}
    unsure = {row.get("person_id", "") for row in persons if (known := group_key(row.get("living_status", ""))) in PLACEHOLDERS or NO_DATA_RE.match(known)} & {pid for pid, status in own_status.items() if status}
    shared_status: dict[str, str] = {}
    group_of: dict[str, set[str]] = {}
    for pid, other in merged.items():
        if other:
            group = group_of.get(pid, {pid}) | group_of.get(other, {other})
            group_of.update(dict.fromkeys(group, group))
    for pid, group in group_of.items():
        kept = {own_status[other] for other in group}
        if (status := "living" if "living" in kept else "unknown" if any(kept) else "") and own_status[pid] != "living" and (status == "living" or not own_status[pid]):
            shared_status[pid] = status
    # "Merged with P-0002" can also stand in the row of the person who stays.
    for pid in sorted(mutual):
        if (other := merged.get(pid)) and merged.get(other) == pid:
            del merged[pid]
            if other in mutual:
                del merged[other]
                notes.append(f"{pid} and {other}: the two rows name each other in candidate_status. Write merged into ID only in the row that left the tree.")

    def stays(pid: str) -> str:
        if pid not in merged:
            return pid
        for _ in range(9):
            pid = merged.get(pid, pid)
        return pid

    for row in persons:
        known = group_key(row.get("living_status", ""))
        if not (known.startswith("living") or known == "deceased" or known in PLACEHOLDERS or NO_DATA_RE.match(known)):
            warnings.append(f"{row.get('person_id') or '<no ID>'}: living_status holds a value that the audit does not know. "
                            "Write living, deceased or unknown.")
        if conflict := living_conflict(row):
            warnings.append(f"{row.get('person_id') or '<no ID>'}: living_status is living, but {conflict}. "
                            "Review both fields and whether the date belongs to a namesake.")
        if row.get("person_id") in shared_status:
            row["living_status"] = shared_status[row["person_id"]]
        if conflict := estimate_conflict(row):
            warnings.append(f"{row.get('person_id') or '<no ID>'}: {conflict}. "
                            "Review both fields and whether one date belongs to a namesake.")
        for aid in split_ids(row.get("source_artifact_ids", "")):
            if aid not in artifact_by_id:
                errors.append(f"{row.get('person_id') or '<no ID>'}: unknown source_artifact_ids entry {one_line(aid, artifact_by_id)}")

    if merged:
        merge_warnings, merge_notes = merge_faults(merged, {r.get("person_id", ""): r.get("candidate_status", "") for r in persons}, person_ids)
        warnings.extend(merge_warnings)
        notes.extend(merge_notes)

    def about_others(pid: str, records: Iterable[str]) -> bool:
        """Say whether each record names people, but not this person."""
        named = [split_ids(artifact_by_id.get(aid, {}).get("person_ids", "")) for aid in records]
        return bool(named) and all(people and pid not in people for people in named)

    def old_person_warning(owner: str, status: str, people: Iterable[str], text: str = "", tie: bool = False, records: Iterable[str] = ()) -> list[str]:
        """Question an established row that names a merged person, or a tie of an excluded one.

        An excluded person can have facts of his own. A row that also names somebody else, or that rests on `records` about others, is no such fact.
        """
        people = list(dict.fromkeys(people))
        if status.casefold() not in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES:
            return []
        named = re.findall(r"[\w-]+", text)
        old = []
        for pid in people:
            # A row that names both people can record the merge itself.
            if pid in merged and (tie or not merged[pid] or merged[pid] not in [*people, *named]):
                old.append(f"{pid} (merged{' into ' + merged[pid] if merged[pid] else ''})")
            elif pid in excluded and (tie or not (DENIAL_RE.search(text) or DISTINCT_RE.search(text.casefold())) and (
                    any(other not in excluded for other in people) or about_others(pid, records))):
                old.append(f"{pid} (excluded)")
        return [f"{owner}: names {', '.join(old)}, as candidate_status in person-register.csv says. "
                "Review the row: name the person who stays, lower the grade or correct candidate_status."] if old else []

    search_rows: list[dict[str, str]] = []
    search_errors: list[str] = []
    search_log = case_dir / "search-log.csv"
    if search_log.is_file():
        search_rows, search_errors = read_csv(search_log, {"search_id", "result_status", "artifact_ids"})
        warnings.extend(sheet_errors(search_log.name, search_rows))
        notes.extend(chat_marks(search_log, search_rows))
    known_ids: dict[str, set[str]] = {p: set() for p in ("P-", "A-", "C-", "R-")}
    for rows_list, field in [
        (persons, "person_id"),
        (artifacts, "artifact_id"),
        (claims, "claim_id"),
        (relationships, "relationship_id"),
    ]:
        for r in rows_list:
            val = r.get(field, "")
            if val and _id_prefix(val) != val:
                known_ids.setdefault(_id_prefix(val), set()).add(val)
    for val in shifted_ids:
        known_ids.setdefault(_id_prefix(val), set()).add(val)
    # Another numbering in the log leaves "S-" to other things. A damaged log can lack rows.
    search_ids = {r.get("search_id", "") for r in search_rows} - {""}
    check_searches = search_log.is_file() and not search_errors and (not search_ids or any(s.startswith("S-") for s in search_ids))
    search_prefix = "S-" if check_searches and "S-" not in known_ids else ""
    if check_searches:
        known_ids.setdefault("S-", set()).update(search_ids)
    spans = {prefix: (min(map(len, numbers)), max(map(int, numbers))) for prefix, ids in known_ids.items()
             if (numbers := [n for item in ids if len(n := item[len(prefix):]) < 10])}
    # An empty register holds no ID. One with another numbering or a fault says nothing about these prefixes.
    usual = min((shortest for shortest, _ in spans.values()), default=3)
    for prefix, filename in (("P-", "person-register.csv"), ("A-", "artifact-register.csv"), ("C-", "claims-register.csv"),
                             ("R-", "relationship-register.csv")):
        if prefix not in spans and not data[filename] and not any(filename in error for error in errors):
            spans[prefix] = usual, 0

    longest = {prefix: max((n for item in known_ids[prefix] if (n := len(item) - len(prefix)) < 10), default=span[0]) for prefix, span in spans.items()}
    checked_ids = {p: known_ids[p] for p in spans}

    notes.extend(state_notes(plain_text(case_dir / "research-state.md"), checked_ids, search_prefix, spans))

    def unknown_cited(row: dict[str, str], *fields: str) -> str:
        """Name the IDs in notes of a register that no row holds. A film, road or shelf number is no such ID."""
        found: dict[str, list[str]] = {}
        for field in filter(row.get, fields):
            for cited, _ in unknown_ids(row.get(field, ""), checked_ids, search_prefix, in_register=True):
                prefix = _id_prefix(cited)
                number = cited[len(prefix):]
                shortest, highest = spans.get(prefix, (99, 0))
                # A claim or a note can use such words for other things. Take only numbers written like those of the register.
                if field in {"claim_text", "notes"} and not (len(number) > 2 and shortest <= len(number) <= longest.get(prefix, 0)):
                    continue
                if 0 < len(number) < 10 and (number[0] == "0" or len(number) >= shortest) and int(number) <= highest + 1000:
                    found.setdefault(cited, []).append(field)
        named = list(dict.fromkeys(field for places in found.values() for field in places))
        return (f"{' and '.join(named)} cite{'' if len(named) > 1 else 's'} {first_five(found)}, which the registers do not hold. "
                "Correct the ID or add its row.") if found else ""

    malformed_groups: dict[str, set[str]] = {}
    ungrouped: set[str] = set()  # Checked records without a source group.
    undeclared: list[tuple[str, str, str, list[str]]] = []  # The error, the row, the group and the cited artifacts for a group that no cited artifact holds.
    waiting: list[str] = []
    dismissed: list[str] = []
    cited: dict[str, set[str]] = {}
    for aid, row in artifact_by_id.items():
        if link_holds_key(row.get("source_url_or_path", "")):
            warnings.append(f"{aid}: source_url_or_path holds a login or a session key. "
                            "Replace it with a link without that part, and end the session if you shared the file.")
        shown = row.get("source_url_or_path", "")
        # A Windows path often names the user's own copy outside the case, so it stays a note.
        (notes if re.match(r"\s*[a-z]:", shown, re.I) else warnings).extend(home_folder_warning(aid, "source_url_or_path", shown))
        digest = row.get("sha256", "")
        if digest and not SHA256_RE.fullmatch(digest.lower()):
            warnings.append(f"{aid}: invalid SHA-256. Supply 64 hexadecimal digits or leave the field blank.")
        group = row.get("independence_group", "")
        if names_no_group(group):
            warnings.append(f"{aid}: missing independence_group")
            if is_lead(row) and label_key(row.get("status", "")) in {"", "lead-only"}:
                waiting.append(aid)
            elif REJECTED_RE.match(row.get("status", "")):
                dismissed.append(aid)
            elif not is_lead(row):
                ungrouped.add(aid)
        elif ";" in group or "," in group:
            malformed_groups[aid] = {source_group_key(p) for p in split_ids(group)}
            errors.append(
                f"{aid}: independence_group must hold a single token; split composite sources into separate artifacts"
            )
        for pid in split_ids(row.get("person_ids", "")):
            if pid not in person_ids:
                errors.append(f"{aid}: unknown person_id {one_line(pid, person_ids)}")
        for cid in split_ids(row.get("related_claim_ids", "")):
            if cid not in claim_by_id:
                errors.append(f"{aid}: unknown related_claim_id {one_line(cid, claim_by_id)}")
        # A lead can wait for a check before a claim cites it.
        for cid in () if is_lead(row) else dict.fromkeys(split_ids(row.get("related_claim_ids", ""))):
            if claim := claim_by_id.get(cid):
                if cid not in cited:
                    cited[cid] = {a for f in ("artifact_ids", "contradicting_artifact_ids") for a in split_ids(claim.get(f, ""))}
                if aid not in cited[cid]:
                    warnings.append(
                        f"{aid}: related_claim_ids names {cid}, but {cid} does not cite {aid}. "
                        "List it as supporting or contradicting, or remove the link."
                    )
    for field, faulty, advice in (
        ("record_date", lambda text: SPREADSHEET_DATE_RE.fullmatch(text) or DIGIT_DATE_RE.fullmatch(text),
         "is in a form of a spreadsheet, so the audit does not compare it with the events. Write record_date as YYYY-MM-DD, such as 1869-03-27."),
        ("archival_reference", sheet_call_number,
         "looks like a call number that a spreadsheet changed into a date or a rounded number. Type it again from the record, and format the column as text."),
    ):
        if odd := [f"{aid} ({clean_text(text)})" for aid, row in artifact_by_id.items() if (text := row.get(field, "")) and faulty(text)]:
            notes.append(f"artifact-register.csv: {field} of {first_five(odd)} {advice}")
    unfinished_leads = {aid: fields for aid, row in artifact_by_id.items() if (fields := lead_fields(row, case_dir))}
    if unfinished_leads:
        one = len(unfinished_leads) == 1
        shown_leads = [f"{aid} ({', '.join(fields)})" for aid, fields in unfinished_leads.items()]
        notes.append(f"{len(unfinished_leads)} {'record is' if one else 'records are'} verified, but {'its row' if one else 'their rows'} in artifact-register.csv still {'holds' if one else 'hold'} parts of the search lead: "
                     f"{first_five(shown_leads)}. Write there what the original record is and says."
                     + (" For sha256, give the hash of your scan and add scan=PATH to access_notes." if any("sha256" in fields for fields in unfinished_leads.values()) else ""))
    not_compared: list[str] = []
    warnings.extend(file_warnings(artifact_by_id, case_dir, notes, not_compared))
    warnings.extend(one_image_warnings(artifact_by_id, notes))

    person_by_id = {r["person_id"]: r for r in persons if r.get("person_id")}

    @lru_cache(maxsize=None)
    def living_words() -> set[str]:
        return name_words(filter(possibly_living, persons))

    @lru_cache(maxsize=None)  # Most cases need neither of them.
    def claim_names() -> ClaimNames:
        return ClaimNames(persons)

    @lru_cache(maxsize=None)
    def ties() -> dict[str, set[int]]:
        return tied_people((claims, ("subject_person_ids",)), (relationships, ("person_a_id", "person_b_id")))

    @lru_cache(maxsize=None)
    def pairs() -> dict[frozenset[str], str]:
        found: dict[frozenset[str], str] = {}
        for row in relationships:
            if row.get("relationship_id") and row.get("status", "").casefold() not in {"disproven", "contradicted"}:
                found.setdefault(frozenset((stays(row.get("person_a_id", "")), stays(row.get("person_b_id", "")))), row["relationship_id"])
        return found

    questioned: set[str] = set()  # Claims whose records are about other people.
    fallen: dict[tuple[str, str], list[str]] = {}
    for cid, row in claim_by_id.items():
        status_raw = row.get("status", "")
        status = status_raw.casefold()
        subjects = split_ids(row.get("subject_person_ids", ""))
        old_people = [] if label_key(row.get("claim_type", "")) in {"identity", "identification", "namesake"} and not merged.keys() & set(subjects) else (
            old_person_warning(cid, status, subjects, row.get("claim_text", ""), records=split_ids(row.get("artifact_ids", ""))))
        warnings.extend(old_people)
        if not status:
            warnings.append(f"{cid}: blank status")
        elif status not in VALID_STATUSES:
            warnings.append(f"{cid}: unrecognized status {status_raw!r}. {GRADE_ADVICE}")
        conf = row.get("confidence", "").casefold()
        if conf not in VALID_CONFIDENCE:
            warnings.append(f"{cid}: confidence {row.get('confidence')!r} outside low/moderate/high")
        for pid in split_ids(row.get("subject_person_ids", "")):
            if pid not in person_ids:
                errors.append(f"{cid}: unknown subject_person_id {one_line(pid, person_ids)}")
        referenced = split_ids(row.get("artifact_ids", ""))
        contradictory = split_ids(row.get("contradicting_artifact_ids", ""))
        for aid in referenced + contradictory:
            if aid not in artifact_by_id:
                errors.append(f"{cid}: unknown artifact_id {one_line(aid, artifact_by_id)}")

        if not old_people:  # One wrong person gives one message.
            other_name = other_name_warning(cid, row, subjects, claim_names, person_by_id, stays)
            other_records = [] if other_name or status not in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES else (
                other_records_warning(cid, row, subjects, referenced, artifact_by_id, person_by_id, stays, ties))
            warnings.extend(other_name or other_records)
            if other_records:
                questioned.add(cid)

        groups = artifact_groups(referenced, artifact_by_id)
        warnings.extend(support_warnings(cid, status, referenced, contradictory, artifact_by_id, row.get("rationale", "")))
        for n, g in enumerate(unbacked_declared_groups(
            row.get("supporting_independence_groups", ""), groups, referenced, malformed_groups
        )):
            errors.append(
                f"{cid}: declared independence_group {declared_group(g, row['supporting_independence_groups'], living_words)} is not backed by any cited artifact_ids"
                + ("" if n else groups_held(row["supporting_independence_groups"], referenced, artifact_by_id, living_words))
            )
            undeclared.append((errors[-1], cid, g, referenced))

        stray = unknown_cited(row, "claim_text", "rationale", "next_action")
        if status in CORROBORATED_STATUSES:
            if len(groups) < 2 and not only_leads(referenced, artifact_by_id):
                warnings.extend(thin_support(cid, status_raw, groups, chain_note(referenced, artifact_by_id), row.get("rationale", "")))
            elif group_key(row.get("rationale", "")) in PLACEHOLDERS:
                warnings.append(f"{cid}: status {status_raw!r} missing rationale")
            if unnamed := unnamed_contrary(row.get("rationale", ""), contradictory):
                warnings.append(
                    f"{cid}: status {status_raw!r} lists contradicting_artifact_ids; verify conflict resolution in rationale. "
                    + (open_or_unnamed(row["rationale"], unnamed, "rationale", "claim") if left_open(row.get("rationale", ""))
                       else f"Name {', '.join(unnamed)} there and say why the claim still holds") + "."
                    + (f" The {stray}" if stray else "")
                )
                stray = ""
        if stray:
            warnings.append(f"{cid}: {stray}")
        if status in SINGLE_CHAIN_STATUSES and not referenced:
            warnings.append(f"{cid}: status {status_raw!r} has no supporting artifact_ids")
        if (status in SINGLE_CHAIN_STATUSES and len(groups) > 1 and not contradictory
                and group_key(row.get("rationale", "")) in PLACEHOLDERS):
            warnings.append(
                f"{cid}: multiple independence_groups present under {status_raw!r}; explain why in rationale"
            )
        if (status in DIRECT_REQUIRED_STATUSES and not only_leads(referenced, artifact_by_id) and not has_direct_provenanced_record(referenced, artifact_by_id)
                and not argued_indirectly([row.get("rationale", "")], referenced, artifact_by_id)):
            warnings.append(
                f"{cid}: status {status_raw!r} has no direct original/image/official-extract record with provenance & locator"
                + no_direct_note(referenced, artifact_by_id)
            )

    blank_claims = [f"{cid} ({', '.join(blank)})" for cid, row in claim_by_id.items()
                    if (blank := [field for field in ("claim_text", "subject_person_ids") if field in row and not row[field]])]
    warnings.extend(twice_graded(claim_by_id))
    for row in persons:
        if stray := unknown_cited(row, "merge_or_split_rationale", "notes"):
            warnings.append(f"{row.get('person_id') or '<no ID>'}: {stray}")
    warnings.extend(relationship_warnings(relationships, person_ids, notes))
    notes.extend(unknown_types("relationship-register.csv", relationships, persons))
    firm_links = {cid for row in relationships if row.get("status", "").casefold() != "unresolved" for cid in split_ids(row.get("claim_ids", ""))}
    for row in relationships:
        rid = row.get("relationship_id") or "<no ID>"
        status_raw = row.get("status", "")
        status = status_raw.casefold()
        warnings.extend(old_person_warning(rid, status, (row.get("person_a_id", ""), row.get("person_b_id", "")), tie=True))
        if not status:
            warnings.append(f"{rid}: blank status")
        elif status not in VALID_STATUSES:
            warnings.append(f"{rid}: unrecognized status {status_raw!r}. {GRADE_ADVICE}")
        conf = row.get("confidence", "").casefold()
        if conf not in VALID_CONFIDENCE:
            warnings.append(f"{rid}: confidence {row.get('confidence')!r} outside low/moderate/high")
        for pfield in ("person_a_id", "person_b_id"):
            pid = row.get(pfield, "")
            if not pid:
                warnings.append(f"{rid}: missing {pfield}")
            elif pid not in person_ids:
                errors.append(f"{rid}: unknown {pfield} {pid}")
        if row.get("person_a_id") and row["person_a_id"] == row.get("person_b_id"):
            errors.append(f"{rid}: person_a_id and person_b_id both refer to {row['person_a_id']}")
        direct_support = split_ids(row.get("supporting_artifact_ids", ""))
        direct_contra = split_ids(row.get("contradicting_artifact_ids", ""))
        for aid in direct_support + direct_contra:
            if aid not in artifact_by_id:
                errors.append(f"{rid}: unknown artifact_id {one_line(aid, artifact_by_id)}")

        backing_ids = list(direct_support)
        contra_ids = set(direct_contra)
        sides = [(backing_ids, direct_contra)]  # The link itself disputes its own contrary records, whichever claim uses them.
        weak_claims: list[str] = []
        weak_support: set[str] = set()
        linked: list[str] = []
        opposite: list[str] = []
        ahead: list[str] = []
        rests_on_weak = status in CORROBORATED_STATUSES
        only_weak = rests_on_weak or status in SINGLE_CHAIN_STATUSES
        rationale, pair = row.get("rationale", ""), {row.get("person_a_id", ""), row.get("person_b_id", "")}
        warnings.extend(other_people_warning(rid, pair, split_ids(row.get("claim_ids", "")), claim_by_id, person_ids, merged, rationale, labels=labels) or (
            [] if status in {"disproven", "contradicted"} else other_pair_warning(rid, row, claim_by_id, pairs, person_by_id, stays)))
        if turned := turned_parent(row, claim_by_id, person_by_id):
            parent, child = row["person_a_id"], row["person_b_id"]
            warnings.append(f"{rid}: this row makes {parent} the parent of {child}, but the text of {turned} makes {child} the parent of {parent}. "
                            "Check the record. Then swap person_a_id and person_b_id, or correct the claim.")
        for cid in dict.fromkeys(split_ids(row.get("claim_ids", ""))):
            claim = claim_by_id.get(cid)
            if claim is None:
                errors.append(f"{rid}: unknown claim_id {one_line(cid, claim_by_id)}")
                continue
            if (status in CORROBORATED_STATUSES or status in SINGLE_CHAIN_STATUSES) and (
                claim.get("status", "").casefold() in {"disproven", "contradicted"}
            ):
                warnings.append(f"{rid}: review whether {cid} (disproven or contradicted) supports or refutes this link")
            claim_status = claim.get("status", "").casefold()
            if claim_status in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES:
                rests_on_weak = only_weak = False
                linked.append(claim.get("rationale", ""))
                subjects, proof = set(split_ids(claim.get("subject_person_ids", ""))), set(split_ids(claim.get("artifact_ids", "")))
                # A claim about another parent, or with the contrary records of this row, refutes the link.
                if (status in {"disproven", "contradicted"} and claim_ties(claim.get("claim_text", ""), subjects, pair, person_ids)
                        and not (proof and proof <= set(direct_contra)) and unnamed_contrary(rationale, [cid])):
                    opposite.append(f"{cid} ({claim['status']})")
                if (status == "unresolved" and claim_status in CORROBORATED_STATUSES and cid not in firm_links and set(map(stays, subjects)) == set(map(stays, pair))
                        and (not direct_support or not proof.isdisjoint(direct_support)) and names_kin(claim.get("claim_text", "")) and not DENIAL_RE.search(claim["claim_text"])
                        and unnamed_contrary(rationale, [cid]) and rid not in re.findall(r"[\w-]+", claim.get("rationale", "").translate(DASH_FOLD))):
                    ahead.append(f"{cid} ({claim['status']})")
            elif claim_status not in {"disproven", "contradicted"}:
                weak_support.update(split_ids(claim.get("artifact_ids", "")))
                weak_claims.append(f"{cid} ({claim.get('status') or 'blank status'})")
            sides.append((split_ids(claim.get("artifact_ids", "")), split_ids(claim.get("contradicting_artifact_ids", ""))))
            backing_ids.extend(sides[-1][0])
            contra_ids.update(sides[-1][1])
        if only_weak and weak_claims and not direct_support:
            # A Probable link on a Possible claim can have its reasons, so it stays a note.
            firm = rests_on_weak or all(name.casefold().endswith("(unresolved)") for name in weak_claims)
            (warnings if firm else notes).append(
                f"{rid}: status {status_raw!r} rests only on {', '.join(weak_claims)}. "
                "Review the grades or cite direct artifacts in supporting_artifact_ids."
            )
        elif rests_on_weak and weak_claims and (
                weak_support == set(direct_support) or weak_support.issuperset(direct_support)
                and all(name.casefold().endswith("(unresolved)") for name in weak_claims)
        ) and unnamed_contrary(rationale, [name.partition(" (")[0] for name in weak_claims]):
            warnings.append(
                f"{rid}: status {status_raw!r} rests on the same artifacts as {', '.join(weak_claims)}. "
                "Review the grades, or name the claim in rationale and say why the link still holds."
            )
        elif only_weak and weak_claims and all(name.casefold().endswith("(unresolved)") for name in weak_claims) and (
                weak_support.issuperset(direct_support) and len(artifact_groups(direct_support, artifact_by_id)) < 2 and unnamed_contrary(rationale, [name.partition(" (")[0] for name in weak_claims])):
            fallen.setdefault((status_raw, ", ".join(weak_claims)), []).append(rid)
        if stray := unknown_cited(row, "rationale"):
            warnings.append(f"{rid}: {stray}")
        if ahead:
            warnings.append(f"{rid}: status {status_raw!r}, but it cites {', '.join(ahead)} about the same two people. "
                            "Review both grades, or name the claim in rationale and say why the link stays open.")
        if opposite:
            warnings.append(
                f"{rid}: status {status_raw!r}, but it cites {', '.join(opposite)}. "
                "Review the grades, or name the claim in rationale and say how it refutes the link."
            )
        groups = artifact_groups(backing_ids, artifact_by_id)
        warnings.extend(support_warnings(rid, status, backing_ids, contra_ids, artifact_by_id, rationale, linked, sides=sides))
        if status in SINGLE_CHAIN_STATUSES and not backing_ids:
            warnings.append(f"{rid}: no supporting_artifact_ids or supporting artifacts from linked claims")
        if (status in SINGLE_CHAIN_STATUSES and len(groups) > 1 and not contra_ids
                and group_key(row.get("rationale", "")) in PLACEHOLDERS):
            warnings.append(
                f"{rid}: multiple independence_groups present under {status_raw!r}; explain why in rationale"
            )
        for n, g in enumerate(unbacked_declared_groups(
            row.get("independence_groups", ""), groups, backing_ids, malformed_groups
        )):
            errors.append(
                f"{rid}: declared independence_group {declared_group(g, row['independence_groups'], living_words)} is not backed by any supporting artifact"
                + ("" if n else groups_held(row["independence_groups"], backing_ids, artifact_by_id, living_words))
            )
            undeclared.append((errors[-1], rid, g, backing_ids))
        if status in CORROBORATED_STATUSES:
            if len(groups) < 2 and not only_leads(backing_ids, artifact_by_id):
                warnings.extend(thin_support(rid, status_raw, groups, chain_note(backing_ids, artifact_by_id), row.get("rationale", "")))
            elif group_key(row.get("rationale", "")) in PLACEHOLDERS:
                warnings.append(f"{rid}: status {status_raw!r} missing rationale")
            if unnamed := unsettled(rationale, linked, sorted(contra_ids)):
                warnings.append(
                    f"{rid}: status {status_raw!r} lists contradicting artifacts; verify conflict resolution. "
                    f"{open_or_unnamed(rationale, unnamed, 'rationale', 'link')}."
                )
        if (status in DIRECT_REQUIRED_STATUSES and not only_leads(backing_ids, artifact_by_id) and not has_direct_provenanced_record(backing_ids, artifact_by_id)
                and not argued_indirectly([row.get("rationale", ""), *linked], backing_ids, artifact_by_id)):
            warnings.append(
                f"{rid}: status {status_raw!r} has no direct original/image/official-extract record with provenance & locator"
                + no_direct_note(backing_ids, artifact_by_id)
            )

    blank_groups = blank_group_rows(undeclared, ungrouped, artifact_by_id)
    explained = {error for rows in blank_groups.values() for _, _, error in rows}
    errors[:] = [error for error in errors if error not in explained]
    warnings[:] = [w for w in warnings if w not in {f"{aid}: missing independence_group" for aid in blank_groups}]
    for aid, rows in blank_groups.items():
        by_group: dict[str, list[tuple[str, str]]] = {}
        for owner, group, _ in rows:
            by_group.setdefault(source_group_key(group), []).append((owner, group))
        said = " and ".join(
            f"{', '.join(dict.fromkeys(owner for owner, _ in found))} declare{'s' if len({owner for owner, _ in found}) == 1 else ''} "
            + ("a group that can name a living person" if holds_name(found[0][1], living_words()) else repr(clean_text(found[0][1]))) for found in by_group.values())
        errors.append(f"{aid}: independence_group is blank, but {said}. "
                      + ("Write this group there, or correct the rows." if len(by_group) == 1 else "Write the right group there, and correct the other rows."))

    optional: dict[str, list[dict[str, str]]] = {}
    for filename, required in OPTIONAL_COLUMNS.items():
        optional[filename] = []
        if (case_dir / filename).is_file():
            rows, file_errors = read_csv(case_dir / filename, required)
            rows = whole_rows(filename, rows, file_errors)
            errors.extend(file_errors)
            warnings.extend(sheet_errors(filename, rows))
            notes.extend(chat_marks(case_dir / filename, rows))
            optional[filename] = rows
            field = REGISTER_SCHEMAS[filename][0]
            duplicates = duplicate_ids(rows, field)
            if duplicates:
                errors.append(f"Duplicate {field.removesuffix('_id')} IDs: {', '.join(duplicates)}")
            if any(not row.get(field) for row in rows):
                errors.append(f"{filename}: blank {field}")
    regions = optional["artifact-region.csv"]
    events = optional["event-register.csv"]
    places = optional["place-register.csv"]
    warnings.extend(damaged_names("place-register.csv", places, ("name_as_written", "modern_name")))
    if waiting or dismissed:
        used = {aid for rows, fields in (
            # A candidate can collect leads before anyone checks them.
            ([r for r in persons if label_key(r.get("candidate_status", "")).split("-")[0].rstrip(":;,.") != "candidate"], ("source_artifact_ids",)), (claims, ("artifact_ids", "contradicting_artifact_ids")),
            (relationships, ("supporting_artifact_ids", "contradicting_artifact_ids")),
            (events, ("artifact_ids",)), (regions, ("artifact_id",)),
        ) for r in rows for field in fields for aid in split_ids(r.get(field, ""))}
        waiting = [aid for aid in waiting if aid not in used]
        condensed = {f"{aid}: missing independence_group" for aid in [*waiting, *(aid for aid in dismissed if aid not in used)]}
        warnings = [w for w in warnings if w not in condensed]
    old_events: set[str] = set()
    for row in events:
        if old_people := old_person_warning(
                row.get("event_id") or "<no ID>", row.get("status", ""), split_ids(row.get("person_ids", "")), row.get("notes", ""),
                records=split_ids(row.get("artifact_ids", ""))):
            warnings.extend(old_people)
            old_events.add(row.get("event_id") or "<no ID>")
        if stray := unknown_cited(row, "notes"):
            warnings.append(f"{row.get('event_id') or '<no ID>'}: {stray}")

    def records_about(eid: str, row: dict[str, str], people: list[str], records: list[str]) -> list[str]:
        return [] if eid in old_events else other_records_warning(eid, row, people, records, artifact_by_id, person_by_id, stays, ties, "notes")

    several: list[str] = []
    place_ids = {r["place_id"] for r in places if r.get("place_id")}
    for found_errors, found_warnings in (
        audit_regions(regions, case_dir, artifact_by_id, claim_by_id, notes),
        audit_places(places),
        audit_events(events, person_ids, place_ids, artifact_by_id, claim_by_id, relationships,
                     [pid for pid, status in own_status.items() if pid and status == "living"],
                     unsure, merged, several, notes, labels, records_about, questioned, fallen,
                     {r["person_id"]: status for r in persons if r.get("person_id") and (status := possibly_living(r))}),
    ):
        errors.extend(found_errors)
        warnings.extend(found_warnings)
    for (status_raw, weak), rows_of_claim in fallen.items():
        many = len(rows_of_claim) > 1
        warnings.append(f"{first_five(rows_of_claim) if len(rows_of_claim) > 5 else ' and '.join(filter(None, (', '.join(rows_of_claim[:-1]), rows_of_claim[-1])))}: "
                        f"status {status_raw} rests on the same artifacts as {weak}. "
                        f"Review the grades, or name the claim in rationale or notes and say why the {'rows' if many else 'row'} still hold{'' if many else 's'}.")
    warnings.extend(estimate_event_warnings(persons, events, notes))
    warnings.extend(age_only_births(claims, events, regions, artifact_by_id, claim_by_id))
    warnings.extend(estimate_year_warnings(persons, events, relationships))
    notes.extend(unknown_types("event-register.csv", events, persons))
    notes.extend(entered_twice(persons, merged.keys() | excluded))
    notes.extend(deaths_without_record(persons, events, claims))
    notes.extend(index_only_note(claims, artifact_by_id))
    notes.extend(rows_entered_twice(events, relationships))
    notes.extend(leads_entered_twice(artifacts))
    if several:
        notes.append(f"event-register.csv: {'an event names' if len(several) == 1 else f'{len(several)} events name'} several people, "
                     f"so the date checks skip {'it' if len(several) == 1 else 'them'}: {first_five(several)}. Keep only the person who was born, "
                     "died, was baptized or was buried. Give twins one row each.")
    notes.extend(newer_spreadsheets(case_dir))
    notes.extend(register_copies(case_dir))
    outside = [aid for aid, row in artifact_by_id.items() if outside_case(row, case_dir)]
    for filename, rows in {**data, "event-register.csv": events}.items():
        notes.extend(missing_columns(filename, rows, {"relationship_type"}))

    row_links = {r["relationship_id"]: r for r in relationships if r.get("relationship_id") and r["relationship_id"] not in ambiguous}
    row_claims = {cid: r for cid, r in claim_by_id.items() if cid not in ambiguous}
    row_searches = search_rows if check_searches else []

    # Cross-check the report against registers if present
    report_markers: dict[str, int] = {}
    report_checked: str | None = None
    names_only = False
    html_checked: str | None = None
    html_names_only = False
    unknown_in_html: list[str] = []
    open_items: list[str] = []
    named_people: set[str] = set()
    names_at: dict[str, list[str]] = {}
    words_in_report: set[str] = set()

    def living_names(name: str, text: str, lines: Callable[[], list[tuple[str, int]]]) -> set[str]:
        """Return the possibly living people whom a report names, and collect the first line of each name."""
        at: dict[str, tuple[str, int]] = {}
        words_in_report.clear()
        if found := named_labels(text, maybe_living + later_names, at, words_in_report):
            numbers = name_lines(lines(), at)
            for pid in found:
                names_at.setdefault(pid, []).append(f"{name}:{numbers[pid]}" if numbers.get(pid) else name)
        return found

    maybe_living = [r for r in persons if r.get("person_id") and possibly_living(r)]
    # An event can put a birth over 110 years back that the person register leaves open.
    born_long_ago = long_born(persons, events, relationships, claim_by_id, stays) | long_dead(maybe_living, events, claims) if maybe_living else set()
    maybe_living = [r for r in maybe_living if r["person_id"] not in born_long_ago]

    later_names = later_given_names([r for r in maybe_living if possibly_living(r) == "living"], persons)

    if nameless := [r["person_id"] for r in maybe_living if possibly_living(r) == "living" and not any(map(full_name, written_names(r)))]:
        notes.append(f"{first_five(nameless)}: living, but without a full name that a search of the report can use. "
                     "Write the name in preferred_label, or check the report by hand.")
    status_map = {cid: r.get("status", "") for cid, r in claim_by_id.items() if cid not in ambiguous}
    for r in relationships:
        if r.get("relationship_id") and r["relationship_id"] not in ambiguous:
            status_map[r["relationship_id"]] = r.get("status", "")
    notes.extend(state_grades(plain_text(case_dir / "research-state.md"), status_map))
    warnings.extend(online_change_warnings(plain_text(case_dir / "online-changes.md"), status_map,
                                           {r["relationship_id"]: split_ids(r.get("claim_ids", "")) for r in relationships if r.get("relationship_id")}))
    page_given = report is not None and report.suffix.casefold() in {".html", ".htm"}
    report_path = None if page_given else report or case_dir / "final-report.md"
    html_path = (report if page_given else None) if report else case_dir / "report.html"
    strict_prefixes = {"P-", "A-"} | {_id_prefix(item) for item in (*person_ids, *artifact_by_id) if _id_prefix(item) != item}

    def open_items_beside(named: set[str]) -> list[str]:
        return [f"{item} ({status})" for item, status in status_map.items()
                if status.casefold() in {"unresolved", "disproven", "contradicted"} and item not in named]

    if report_path and report_path.is_file():
        try:
            report_text = report_path.read_text(encoding="utf-8-sig")
        except UnicodeError:
            errors.append(f"{report_path.name}: invalid UTF-8. Check the encoding before auditing the report. Save it as UTF-8.")
        except OSError:
            errors.append(f"{report_path.name}: cannot read the report. Check file access.")
        else:
            rep_warnings: list[str] = []
            rep_errors, report_markers = audit_markdown_report(
                report_text, known_ids, status_map, rep_warnings,
                {r["relationship_id"]: r for r in relationships if r.get("relationship_id") in status_map}, person_ids,
                locate_missing=True, search_prefix=search_prefix,
            )
            errors.extend(re.sub(r"^final-report\.md(?=:)", lambda m: report_path.name, e) for e in rep_errors)
            warnings.extend(re.sub(r"^final-report\.md(?=:)", lambda m: report_path.name, w) for w in rep_warnings)
            named = named_ids(report_text, [*status_map, *person_ids])
            row_warnings, row_notes = report_rows(
                report_path.name, report_text, row_claims, row_links, events, artifact_by_id, person_by_id, merged, stays, row_searches, family_copy=not named & status_map.keys(), place_rows=places)
            warnings.extend(row_warnings)
            notes.extend(row_notes)
            report_lines = report_text.splitlines()
            warnings.extend(quotation_warnings(report_path.name, report_lines, range(1, len(report_lines) + 1), artifact_by_id, regions, persons, maybe_living))
            if report is None or named & status_map.keys():
                report_checked = report_path.name
                open_items = open_items_beside(named)
            if not named & status_map.keys():  # A copy for the family can leave out the IDs of claims. The audit still compares its headings and tables of people and artifacts.
                compared = "\n".join(line for line in report_text.splitlines() if line.lstrip()[:1] in {"|", "#"})
                if compared and not {*person_by_id, *artifact_by_id, *search_ids}.isdisjoint(re.findall(r"[\w-]+", compared.translate(DASH_FOLD))):
                    report_checked = report_path.name
                else:
                    names_only = report is None
            if named & merged.keys():
                lines = report_text.splitlines()
                notes.extend(merged_in_report(report_path.name, lines, list(range(1, len(lines) + 1)), merged))
            named_people = named & person_ids | living_names(report_path.name, f"{report_text}\n\n{link_names(report_text)}", lambda: [
                *((line, n) for n, line in enumerate(report_text.splitlines(), 1)),
                *((path_words(next(filter(None, m.groups()), "")), report_text.count("\n", 0, m.start()) + 1) for m in LINK_TARGET_RE.finditer(report_text))])
            notes.extend(first_name_note(report_path.name, report_text, lambda index: index + 1, maybe_living, named_people, persons, words_in_report))
            notes.extend(birth_dates_note(report_path.name, report_text, {**doubtful_claims(shifted_rows.get("claims-register.csv", ()), person_by_id), **claim_by_id}, person_by_id,
                                          [*events, *doubtful_events(shifted_rows.get("event-register.csv", ()), person_by_id)], stays, set().union(*known_ids.values())))
            notes.extend(contact_note(report_path.name, report_text))

    if html_path and html_path.is_file():
        page = ReportText()
        try:
            page.feed(html_path.read_text(encoding="utf-8-sig"))
        except UnicodeError:
            warnings.append(f"{html_path.name}: not in UTF-8, so the audit did not check its grades. Save it as UTF-8.")
        except OSError:
            warnings.append(f"{html_path.name}: cannot read the report, so the audit did not check its grades. Check file access.")
        else:
            page.finish()
            page_text = "\n".join(page.lines)
            warnings.extend(quotation_warnings(html_path.name, page.lines, page.numbers, artifact_by_id, regions, persons, maybe_living))
            named = named_ids(page_text, [*status_map, *person_ids])
            if named & merged.keys():
                notes.extend(merged_in_report(html_path.name, page.lines, page.numbers, merged))
            in_page_named = named & person_ids | living_names(
                html_path.name, "\n\n".join(page.lines + page.labels), lambda: [*zip(page.lines, page.numbers), *((label, 0) for label in page.labels)])
            named_people |= in_page_named
            notes.extend(first_name_note(html_path.name, page_text, page.numbers.__getitem__, maybe_living, in_page_named, persons, words_in_report))
            graded = graded_words(page_text)
            for cited, number in unknown_ids(page_text, known_ids, search_prefix, wrapped=False):
                line = page.numbers[number - 1]
                # A family page can hold shelfmarks such as R-9401, so a bare claim or relationship number stays a note.
                if cited in graded or named and _id_prefix(cited) in strict_prefixes:
                    errors.append(f"{html_path.name}:{line}: cites {cited}, which does not exist in registers")
                else:
                    unknown_in_html.append(f"{cited} (line {line})")
            if named & status_map.keys():
                html_checked = html_path.name
                if not (report_path and report_path.is_file()):
                    open_items = open_items_beside(named)
                html_warnings: list[str] = []
                found, _ = audit_markdown_report(
                    page_text, {}, status_map, html_warnings,
                    {r["relationship_id"]: r for r in relationships if r.get("relationship_id") in status_map}, person_ids,
                )

                def in_page(message: str) -> str:
                    return re.sub(r"^final-report\.md:(\d+)", lambda m: f"{html_path.name}:{page.numbers[int(m[1]) - 1]}", message)

                # An HTML report can give grades in the user's language. Report only a different grade.
                errors.extend(in_page(e) for e in found if " in report, but " in e)
                warnings.extend(map(in_page, html_warnings))
            in_tables = "" if named & status_map.keys() else "\n".join(line for line in page.lines if line[:1] == "|")
            if in_tables and not {*person_by_id, *artifact_by_id, *search_ids}.isdisjoint(re.findall(r"[\w-]+", in_tables.translate(DASH_FOLD))):
                html_checked = html_path.name
            page_copy = not named & status_map.keys() and not (report_path and report_path.is_file())
            html_names_only = page_copy and html_checked is None and bool(events and page_text.strip())
            if html_checked or page_copy:
                tables, places_in_page = page.markdown()
                row_warnings, row_notes = report_rows(
                    html_path.name, tables, row_claims, row_links, events, artifact_by_id, person_by_id, merged, stays, row_searches, arrows=True, family_copy=page_copy, place_rows=places)
                start = f"{html_path.name}:"
                for text in row_warnings:
                    at, _, rest = text.removeprefix(start).partition(":")
                    warnings.append(f"{start}{places_in_page[int(at) - 1]}:{rest}")
                for text in row_notes:
                    at, _, rest = text.removeprefix(start).partition(":")
                    if at.isdecimal():  # The other notes are about the template of the Markdown report.
                        notes.append(f"{start}{places_in_page[int(at) - 1]}:{rest}")

    other_reports = [] if report else sorted(
        p.name for pattern in ("*.md", "*.html") for p in case_dir.glob(pattern)
        if "report" in p.name.casefold() and p.name.casefold() not in {"final-report.md", "report.html"} and p.is_file())
    unlinked_artifacts: list[str] | None = None
    unread: list[str] = []
    access: list[dict] = []
    unfinished: dict[str, list[str]] = {"blocked": [], "partial": []}
    if search_log.is_file():
        errors.extend(search_errors)
        duplicates = duplicate_ids(search_rows, "search_id")
        if duplicates:
            errors.append(f"Duplicate search IDs: {', '.join(duplicates)}")
        warnings.extend(future_searches(search_rows, datetime.now().date()))
        searched_aids: set[str] = set()
        slips: dict[str, list[str]] = {}
        open_searches: dict[tuple[str, ...], list[tuple[str, str, str]]] = {}
        finished: set[tuple[str, str]] = set()
        undated: list[str] = []
        read_rows: list[tuple[dict[str, str], str]] = []
        for row in search_rows:
            sid = row.get("search_id")
            if not sid:
                errors.append(f"search-log.csv: blank search_id at row {row.number}")
            for pid in split_ids(row.get("target_person_ids", "")):
                if pid not in person_ids:
                    errors.append(f"{sid or '<no ID>'}: unknown target_person_ids entry {one_line(pid, person_ids)}")
            aids = split_ids(row.get("artifact_ids", ""))
            searched_aids.update(aids)
            for aid in aids:
                if aid not in artifact_by_id:
                    warnings.append(
                        f"{row.get('search_id') or '<no ID>'}: unknown artifact_id {one_line(aid, artifact_by_id)} in search-log.csv"
                    )
            outcome = label_key(row.get("result_status", ""))
            read_as = outcome
            if outcome not in {"", "negative", *SEARCH_RESULTS}:
                if opened := RESULT_REMARK_RE.match(outcome):
                    read_as = opened[1]
                    slips.setdefault(f"holds more than the word {read_as}", []).append(sid or "<no ID>")
                elif outcome in NO_RESULT_WORDS or len(outcome) > 4 and any(one_slip(outcome, value) for value in (*SEARCH_RESULTS, "negative")):
                    slips.setdefault(f"{outcome!r} is no value that the audit reads", []).append(sid or "<no ID>")
                else:
                    unread.append(sid or "<no ID>")
            read_rows.append((row, read_as))
            limits = search_scope(row.get("filters", ""))
            # Without a query and a source, two rows can be different searches.
            same = tuple(chain_key(value) for value in (
                row.get("query", ""), row.get("source_or_domain", ""), limits))
            repeatable = not PLACEHOLDERS & set(same[:2])
            day = row.get("timestamp", "")
            if sid and read_as in unfinished:
                unfinished[read_as].append(sid)
                if repeatable:
                    open_searches.setdefault(same, []).append((read_as, sid, day))
            elif read_as in {"found", "not-found"} and repeatable:
                # A result from an earlier day does not finish a later search.
                for kind, old, since in open_searches.get(same, ()):
                    earlier = is_earlier(day, since)
                    # One ISO date beside another form gives the note.
                    mixed = earlier is not False and bool(ISO_DAY_RE.match(day)) != bool(ISO_DAY_RE.match(since))
                    if earlier is None or mixed:
                        undated.extend((old, sid or "<no ID>"))
                    if earlier is False:
                        finished.add((kind, old))
            if sid and not outcome:
                warnings.append(f"{sid}: result_status is blank. "
                                "Write found, not-found, partial or blocked.")
            absent = outcome in {"not-found", "negative"}
            # Older logs can lack both columns.
            scope = [row[field] for field in ("query", "filters") if field in row]
            unscoped = absent and bool(scope) and all(group_key(value) in PLACEHOLDERS for value in scope)
            scope_note = " Name what you searched in query or filters." if unscoped else ""
            blocker = group_key(row.get("blocker", "")) not in PLACEHOLDERS
            if unscoped and not aids and not blocker:
                warnings.append(f"{sid or '<no ID>'}: result_status={outcome} without a scope.{scope_note}")
            if outcome == "found" and not aids:
                warnings.append(
                    f"{row.get('search_id') or '<no ID>'}: result_status=found with empty artifact_ids. "
                    "List the records that it gave. For a call or a talk, register your note of it first. If nothing matched, write not-found."
                )
            elif absent and aids:
                warnings.append(f"{sid or '<no ID>'}: result_status={outcome} with artifact_ids. Review coverage.{scope_note}")
            if absent and blocker:
                warnings.append(f"{sid or '<no ID>'}: result_status={outcome} with a blocker. Review coverage.{scope_note}")
            if outcome == "blocked" and not blocker:
                warnings.append(f"{sid or '<no ID>'}: result_status=blocked without a blocker. "
                                "Name what stopped the search, such as a login, a fee or a fault.")
        for fault, sids in slips.items():
            warnings.append(f"{first_five(sids)}: result_status {fault}. Write only found, not-found, partial or blocked. "
                            "Put the details in blocker, filters or next_step.")
        if unread:
            notes.append(f"search-log.csv: the audit does not read result_status of {len(unread)} row{'s' if len(unread) > 1 else ''}: "
                         f"{first_five(unread)}. It reads found, not-found, partial and blocked.")
        if undated:
            notes.append(f"search-log.csv: the date form in timestamp leaves open which search came first: {first_five(dict.fromkeys(undated))}. "
                         "Check whether the open search is finished, and write each timestamp as YYYY-MM-DD.")
        unfinished = {outcome: [sid for sid in ids if (outcome, sid) not in finished] for outcome, ids in unfinished.items()}
        @lru_cache(maxsize=None)
        def living_word(word: str) -> bool:
            return holds_name(word, living_words(), inside=False)

        def private(texts: list[str]) -> list[bool]:
            # The person register can be long, so ask once for all full names first.
            full = named_labels("\n\n".join(texts), maybe_living)
            people = [r for r in maybe_living if r["person_id"] in full]
            return [any(map(living_word, text.split())) or bool(people and named_labels(text, people)) for text in texts]

        access = site_access(read_rows, private)
        if not search_errors:
            unlinked_artifacts = sorted(artifact_by_id.keys() - searched_aids)

    left = unregistered_files(case_dir, artifacts, regions)
    logged, logged_unread = in_scan_log(left, case_dir)
    if logged or logged_unread:
        covered = {*logged, *logged_unread}
        left = [name for name in left if name not in covered]
    artifacts_read = not any("artifact-register.csv" in error for error in errors)
    snapshots = saved_results(case_dir, artifacts) if artifacts_read else []
    if left or snapshots:
        texts = [(folder, text) for folder, path in (("", "research-state.md"), ("", "PROCESS.md"), ("photos", "photos/README.md")) if (text := plain_text(case_dir / path))]
        texts.extend(("", row[field]) for rows, fields in (
            (persons, ("notes", "merge_or_split_rationale")), (search_rows, ("research_goal", "query", "filters", "blocker", "next_step")), (claims, ("rationale", "next_action")),
            (relationships, ("rationale",)), (events, ("notes",)), (regions, ("notes",)), (artifacts, ("access_notes", "reliability_notes", "summary")),
        ) for row in rows for field in fields if "." in row.get(field, ""))
        noted = noted_files([*left, *snapshots], case_dir, texts)
        left = [name for name in left if name not in noted and not (name.casefold() == "photos/readme.md")]
        if snapshots := [clean_text(name) for name in snapshots if name not in noted]:
            notes.append(f"Saved search results without a register row: {len(snapshots)} ({first_five(snapshots)}). "
                         "Run register_search.py again with the same file, or add snapshot=PATH to access_notes of the lead in artifact-register.csv.")
    good = CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES
    warnings.extend(chat_path_warning(artifacts, (
        (row.get(field) or "<no ID>", split_ids(row.get(support, ""))) for rows, field, support in (
            (claims, "claim_id", "artifact_ids"), (relationships, "relationship_id", "supporting_artifact_ids"), (events, "event_id", "artifact_ids"))
        for row in rows if row.get("status", "").casefold() in good)))
    summary: dict = {
        "claims_by_status": count_grades(claims),
        "relationships_by_status": count_grades(relationships),
        "report_markers": report_markers,
        "report_checked": report_checked,
        "report_names_only": names_only,
        "open_items_not_in_report": open_items,
        "html_report_checked": html_checked,
        "html_names_only": html_names_only,
        "unknown_ids_in_html_report": unknown_in_html,
        "other_reports": other_reports,
        "notes": notes,
        "files_outside_case": outside,
        "hashes_not_compared": not_compared,
        "files_without_register_row": left,
        "files_in_scan_log": logged,
        "files_logged_but_not_read": logged_unread,
        "people_to_review_in_report": sorted((
            f"{r['person_id']} ({living})" for r in persons
            if r.get("person_id") in named_people and r["person_id"] not in born_long_ago and (living := possibly_living(r))
        ), key=lambda entry: not entry.endswith(" (living)")),
        "living_names_in_report": {
            r["person_id"]: names_at.get(r["person_id"], [] if any(map(full_name, written_names(r))) else None) for r in maybe_living if r["person_id"] in named_people},
        "uncited_leads_without_group": waiting,
        "rows_that_wait_for_a_group": {aid: list(dict.fromkeys(owner for owner, _, _ in rows)) for aid, rows in blank_groups.items()},
        "verified_records_with_lead_fields": unfinished_leads,
        "unfinished_searches": unfinished,
        "site_access": access,
        "unread_search_results": unread,
        "events_with_several_people": several,
        "open_next_actions": next_actions(claims),
        "claims_with_blank_fields": blank_claims,
        "search_log_checked": search_log.name if search_log.is_file() else None,
    }
    if unlinked_artifacts is not None:
        summary["artifacts_without_search_rows"] = unlinked_artifacts
        summary["rejected_artifacts_without_search_rows"] = [
            aid for aid in unlinked_artifacts if REJECTED_RE.match(artifact_by_id[aid].get("status", ""))]

    if shifted_ids:
        # Each row that cites a broken row in support, with the chains that the broken rows can add to it.
        citing: dict[str, int] = {}
        for filename, rows in {**data, **optional}.items():
            for row in rows:
                for field, value in row.items():
                    if field.endswith(("_id", "_ids")) and not field.startswith("contradicting") and (broken := shifted_ids.intersection(split_ids(value))) and (rid := row.get(REGISTER_SCHEMAS[filename][0], "")):
                        citing[rid] = citing.get(rid, 0) + (len(broken) if "artifact" in field else 2)

        def caused(warning: str) -> bool:
            rid = warning.partition(": ")[0]
            return rid in citing and bool(NEEDS_RECORDS_RE.match(warning)) and not ((match := re.search(r" independent chains \(found ([0-9]+)", warning)) and int(match[1]) + citing[rid] < 2)

        errors = [error for error in errors if not ((match := UNKNOWN_ID_RE.search(error)) and match[1] in shifted_ids) and not (
            error.partition(": ")[0] in citing and "is not backed by any" in error)]
        warnings = [warning for warning in warnings if not caused(warning)]

    return {
        "case_dir": str(case_dir),
        "counts": {
            "persons": len(persons),
            "artifacts": len(artifacts) + len(shifted_rows.get("artifact-register.csv", ())),
            "claims": len(claims) + len(shifted_rows.get("claims-register.csv", ())),
            "relationships": len(relationships) + len(shifted_rows.get("relationship-register.csv", ())),
            "searches": len(search_rows),
            "regions": len(regions),
            "events": len(events) + len(shifted_rows.get("event-register.csv", ())),
            "places": len(places),
        },
        "summary": summary,
        "errors": errors,
        "warnings": warnings,
    }


ISO_DAY_RE = re.compile(r"\s*([0-9]{4}-[0-9]{2}-[0-9]{2})")


def plain_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace") if path.is_file() else ""
    except OSError:
        return ""


def search_days(timestamp: str) -> set[str]:
    """Return the days that a timestamp can mean. A spreadsheet can write 3 February as 2/3/2026 or 3/2/2026."""
    if match := ISO_DAY_RE.match(timestamp):
        return {match[1]}
    match = re.match(r"\s*([0-9]{1,2})([./-])([0-9]{1,2})\2([0-9]{4})(?![0-9])", timestamp)
    if not match:
        return set()
    first, second = int(match[1]), int(match[3])
    orders = [(second, first)] + ([(first, second)] if match[2] != "." else [])
    return {f"{match[4]}-{month:02d}-{day:02d}" for month, day in orders if 1 <= month <= 12 and 1 <= day <= 31}


def future_searches(rows: Iterable[dict[str, str]], today: date) -> list[str]:
    """Question the searches with a day after today. In another time zone it can already be tomorrow."""
    latest = (today + timedelta(days=1)).isoformat()
    found = [row.get("search_id") or "<no ID>" for row in rows if (days := search_days(row.get("timestamp", ""))) and min(days) > latest]
    return [f"{first_five(found)}: timestamp in search-log.csv lies in the future. Correct the day. "
            "The newest search of a site gives its state, so a wrong day can hide a later search."] if found else []


def is_earlier(timestamp: str, other: str) -> bool | None:
    """Say whether the first timestamp lies on an earlier day. Return None if the date forms leave it open. A blank one is not earlier."""
    if not timestamp or not other or timestamp == other:
        return False
    answers = {day < since for day in search_days(timestamp) for since in search_days(other)}
    return answers.pop() if len(answers) == 1 else None


SITE_RE = re.compile(
    r"(?<![\w@./-])(?:[\w-]{1,63}\.){0,5}[\w-]{2,63}\.(?:[a-z]{2}|com|org|net|gov|edu|info|int|mil|online|museum|рф|укр)(?![\w@-]|\.\w)", re.I)
LINK_IN_CELL_RE = re.compile(r"https?://[^\s<>\"']{1,2000}", re.I)
# These words can stand beside a password. "A password is needed" gives none away.
PASSWORD_RE = re.compile(
    r"(?<![^\W_])(?P<word>passw(?:ord|ort|d)|passcode|pwd|pin|has[łl][oa]|парол[ья]|kennwort|mot de passe|contraseña|(?:login|log in|user ?name|user|логин|логін|użytkownik|benutzer(?:name)?)(?=\s?[:=]))"
    # "Password for Geni: abc123" and "password (Geni): abc123" name the site first.
    r"(?P<join>\s{1,3}(?:(?:for|at|on|do|na|w|для|от|к|на|до|für|bei|para|de|da|pour|sur)\s|\()(?:[^\n:=.;!?]|\.(?=\w)|:(?=//)){1,60}(?:\s?[:=]|\s(?:is|ist|jest)\s)[\s\"'„“«]{0,4}|(?:[\s:=\"'„“«(]|\b(?:is|to|ist|lautet|jest|это|це)\b){1,8})"
    r"(?!(?:is|to|ist|jest|needed|required|necessary|wall|page|expired|lost|wrong|forgotten|reset|and|or|for|from|i|lub|od|do|potrzebne|wymagane|wygasło|nötig|erforderlich|und|oder|для|от|и|нужен|нужна|потрібен|истек)\b)[^\s]{1,200}", re.I)


@lru_cache(maxsize=4096)
def sites_in(cell: str) -> tuple[str, ...]:
    """Return the hosts that source_or_domain names."""
    hosts = []
    for link in LINK_IN_CELL_RE.findall(cell[:2000]):
        try:
            hosts.append(urllib.parse.urlsplit(link).hostname or "")
        except ValueError:
            continue
    hosts.extend(SITE_RE.findall(LINK_IN_CELL_RE.sub(" ", cell[:2000])))
    return tuple(dict.fromkeys(host.casefold().removeprefix("www.") for host in hosts if host))


OPEN_RESULTS = {"blocked", "partial"}


def newest_search(rows: list[tuple[dict[str, str], str]]) -> tuple[dict[str, str], str, bool]:
    """Return the newest search with its result, and say whether a date such as 3/2/2026 leaves the order open. Then an open search counts."""
    days: list[list[str]] = []
    clocks = []
    zoned: list[tuple[datetime, int]] = []
    for at, (row, _) in enumerate(rows):
        stamp = row.get("timestamp", "")[:60]
        # A row without a date keeps its place in the log.
        days.append(sorted(search_days(stamp) or {"{:04d}-{:02d}-{:02d}".format(*day) for day in full_dates(stamp)}) or (days[-1] if days else [""]))
        clocks.append("")
        if ":" in stamp:
            # Python 3.9 reads neither Z nor -0500 nor half a second.
            stamp = re.sub(r"(?<=:[0-9]{2})[.,][0-9]{1,9}", "", re.sub(r"\s?(?:Z|UTC|GMT)$", "+00:00", stamp.strip(), flags=re.I))
            try:
                clock = datetime.fromisoformat(re.sub(r"\s?([+-][0-9]{2}):?([0-9]{2})?$", lambda m: f"{m[1]}:{m[2] or '00'}", stamp))
                clocks[-1] = clock.isoformat()[:19]
                if clock.tzinfo:
                    zoned.append((clock.astimezone(timezone.utc), at))
            except (ValueError, OverflowError):
                pass
    # Of the searches with a time zone only the newest counts, whatever the local dates say. The others have their local day and time.
    older = {i for _, i in sorted(zoned)[:-1]}
    since = max(found[0] for i, found in enumerate(days) if i not in older)
    last = [i for i, found in enumerate(days) if found[-1] >= since and i not in older]
    timed = all(clocks[i] for i in last)
    newest = max(last, key=lambda i: (days[i][-1], clocks[i] if timed else "", i))
    others = [i for i in last if days[i] != days[newest] and (rows[i][1] in OPEN_RESULTS) != (rows[newest][1] in OPEN_RESULTS)]
    if others and rows[newest][1] not in OPEN_RESULTS:
        newest = others[-1]
    return (*rows[newest], bool(others))


def site_access(rows: Iterable[tuple[dict[str, str], str]], private: Callable[[list[str]], list[bool]]) -> list[dict]:
    """Return the state of each site in its newest search. `rows` holds each search with its result. `private` says for each text whether it can name a living person."""
    read = []
    words: dict[str, set[str]] = {}
    for row, result in rows:
        if result in NO_RESULT_WORDS or result == "negative":
            result = "not-found"
        elif result not in SEARCH_RESULTS:
            result = next((value for value in SEARCH_RESULTS if len(result) > 4 and one_slip(result, value)), "")
        cell = " ".join(row.get("source_or_domain", "")[:2000].split())
        if result and group_key(cell) not in PLACEHOLDERS:
            read.append((row, result, cell, hosts := sites_in(cell)))
            for host in hosts:
                for word in host.split(".")[:-1]:
                    words.setdefault(word, set()).add(host)
    sites: dict[str, tuple[str, list[tuple[dict[str, str], str]]]] = {}
    for row, result, cell, hosts in read:
        if not hosts:
            # "FamilySearch" and familysearch.org are one site, unless another host has this name too.
            same = words.get(re.sub(r"[\W_]+", "", group_key(cell)), ())
            hosts = tuple(same) if len(same) == 1 else ()
        for site in hosts or (chain_key(cell),):
            sites.setdefault(site, (site if hosts else cell, []))[1].append((row, result))

    states = []
    for name, found in sites.values():
        row, result, unclear = newest_search(found)
        worked = [pair for pair in found if pair[1] not in OPEN_RESULTS]
        before = newest_search(worked)[0] if worked else {}
        states.append(dict(
            site=name, last_date=_search_day(row), last_result=result, search_id=row.get("search_id") or "<no ID>", blocker=row.get("blocker", ""), next_step=row.get("next_step", ""),
            last_worked=_search_day(before), last_worked_search_id=before.get("search_id") or None, sites_in_search=max(1, len(sites_in(" ".join(row["source_or_domain"][:2000].split())))), date_order_unclear=unclear))
    texts = ("site", "blocker", "next_step")
    for state in states:
        for field in texts:
            state[field] = "" if group_key(state[field]) in PLACEHOLDERS else PASSWORD_RE.sub(r"\g<word>\g<join>[hidden]", clean_text(state[field][:2000]))
    dates = ("last_date", "last_worked")  # A timestamp without a clear date is free text too.
    # In kowalska.pl the last part is a country and no name.
    named = iter(private([" ".join(re.split(r"[.-]", text)[:-1]) if field == "site" and sites_in(text) == (text,) else text
                          for state in states for field in (*texts, *dates) for text in (state[field] or "",)]))
    for state in states:
        for field, hide in zip((*texts, *dates), named):
            if field in dates:
                state[field] = None if hide else state[field]
            elif hide or field == "site" and "[hidden]" in state[field]:
                state[field] = f"the source of {state['search_id']}" if field == "site" else f"see {state['search_id']}"
            elif len(state[field]) > 160:
                state[field] = state[field][:160].rstrip() + "..."
    return states


# A cell can also say that nothing is left to do.
FINISHED_WORDS = set((
    "done|closed|complete|completed|finished|nothing|nothing to do|nothing more to do|nothing left to do|nothing further|none needed|none required|none left|not needed|not required"
    "|no action|no actions|no action needed|no action required|no further action|no further actions|no further action needed|no further action required|no further steps|no next action|no next step"
    "|zrobione|gotowe|zakończone|nic|nic do zrobienia|nic więcej|nie trzeba|niepotrzebne|bez dalszych działań|brak dalszych działań|brak działań"
    "|сделано|готово|ничего|ничего не нужно|ничего не требуется|не нужно|не требуется|действий не требуется|нет действий|больше ничего"
    "|зроблено|нічого|нічого не потрібно|нічого робити|не потрібно|дій не потрібно|більше нічого"
    "|erledigt|nichts|nichts zu tun|nichts mehr zu tun|nicht nötig|nicht erforderlich|keine weiteren schritte|keine weiteren massnahmen"
    "|feito|concluído|nada|nada a fazer|nada mais a fazer|não é necessário|não necessário|nenhuma ação|sem mais ações"
    "|hecho|nada que hacer|nada más que hacer|no es necesario|no necesario|ninguna acción|sin más acciones"
    "|fait|terminé|rien|rien à faire|plus rien à faire|pas nécessaire|aucune action").split("|"))


def next_actions(claims: list[dict[str, str]]) -> list[dict]:
    """Return the open claims with a next action. The text can name a living person or hold a password in any wording, so it stays in the register."""
    found = []
    for row in claims:
        text = row.get("next_action", "")
        if not text or row.get("status", "").casefold() not in {"unresolved", "possible", "probable"}:
            continue
        plain = " ".join(group_key(text[:200]).rstrip(" .!").split())
        if plain and plain not in PLACEHOLDERS and plain not in FINISHED_WORDS and not NO_DATA_RE.fullmatch(plain):
            found.append(dict(claim_id=row.get("claim_id") or "<no ID>", status=row.get("status", "")))
    return found


def _search_day(row: dict[str, str]) -> str | None:
    days = search_days(row.get("timestamp", ""))
    return days.pop() if len(days) == 1 else clean_text(row.get("timestamp", "")[:40]) or None


# report-family.html and report-for-maria.md are copies for relatives.
FAMILY_COPY_RE = re.compile(r"[-_ ](?:family\.[a-z]+\Z|for[-_ ])", re.I)


def site_line(state: dict) -> str:
    def sentence(text: str) -> str:
        return text if text.endswith((".", "!", "?")) else text + "."

    source = state["search_id"] + (f", which names {state['sites_in_search']} sites" if state["sites_in_search"] > 1 else "")
    return (f"{state['site']}: {state['last_result']}{' on ' + state['last_date'] if state['last_date'] else ', no date'} ({source}). "
            f"Blocker: {sentence(state['blocker'] or 'not named')} Next step: {sentence(state['next_step'] or 'not named')}"
            + (f" It last worked{' on ' + state['last_worked'] if state['last_worked'] else ''} ({state['last_worked_search_id'] or 'no ID'})."
               if state["last_worked"] or state["last_worked_search_id"]
               # A partial search with a next step or a blocker read a part of the source.
               else "" if state["last_result"] == "partial" and (state["next_step"] or state["blocker"]) else " The log shows no search there that worked.")
            + (" The date form in timestamp leaves open which search came last." if state["date_order_unclear"] else ""))


def is_office_file(path: Path) -> bool:
    """Say whether a report is a PDF, Word or OpenDocument file, by its name or its first bytes."""
    try:
        with path.open("rb") as handle:
            start = handle.read(5)
    except OSError:
        start = b""
    return path.suffix.casefold() in {".pdf", ".docx", ".doc", ".odt", ".rtf"} or start == b"%PDF-" or start[:4] == b"PK\x03\x04"


def case_folder(value: str) -> Path:
    # Path("") is the current folder, so an unset $CASE would work there.
    if not value.strip():
        raise argparse.ArgumentTypeError("The case folder is blank. Set the path, such as ~/family-cases/my-case. "
                                         "Use . for the current folder.")
    return Path(value)


# The docstring of this file lists the single checks.
HELP_TEXT = """Check the CSV registers of a family case and its report. Reads the registers, search-log.csv,
scan-log.jsonl, research-state.md, online-changes.md, final-report.md and report.html. Use --report for another report.
Exit code 0: no errors. 1: errors, or warnings with --strict. 2: folder or report not found."""
HELP_EXAMPLES = "Examples:" + (__doc__ or "").partition("\nUsage:")[2]


def main(argv: list[str] | None = None) -> int:
    # Escape letters that a legacy console cannot print.
    if hasattr(sys.stdout, "reconfigure") and sys.stdout.errors == "strict":
        sys.stdout.reconfigure(errors="backslashreplace")
    ap = argparse.ArgumentParser(description=HELP_TEXT, epilog=HELP_EXAMPLES, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--case-dir", required=True, type=case_folder, help="Path to the case directory")
    ap.add_argument("--init", action="store_true", help="Scaffold empty CSV registers, case-intake.yaml, and research-state.md")
    ap.add_argument("--research-question", default="", help="Initial research question (used with --init, for case-intake.yaml and research-state.md; existing files stay as they are)")
    ap.add_argument("--subject-label", default="", help="Primary subject label (used with --init; an existing case-intake.yaml stays as it is)")
    ap.add_argument("--report", type=Path, metavar="FILE",
                    help="Check this .md or .html report instead of final-report.md and report.html. "
                         "Give its path, or only its name if it lies in the case folder")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    ap.add_argument("--strict", action="store_true", help="Exit 1 on warnings as well as errors")
    args = ap.parse_args(argv)

    if args.init:
        return init_case(args.case_dir, args.research_question, args.subject_label)

    case_dir = args.case_dir.expanduser().resolve()
    if not case_dir.is_dir():
        print(f"Error: case directory not found: {case_dir}", file=sys.stderr)
        return 2

    report = args.report.expanduser().resolve() if args.report else None
    if report and not report.is_file():
        beside = case_dir / args.report
        if beside.is_file():
            report = beside.resolve()
    if report and not report.is_file():
        print(f"Error: report not found: {report}{f' or {beside}' if beside != report else ''}. Check the path after --report.", file=sys.stderr)
        return 2

    if report and is_office_file(report):
        other = next((path for path in (report.with_suffix(".md"), report.with_suffix(".html"), case_dir / "final-report.md", case_dir / "report.html")
                      if path != report and path.is_file() and not is_office_file(path)), None)
        shown = other.name if other and other.parent == case_dir else other
        print(f"Error: {report.name} is a PDF or Word file. The audit reads .md and .html. "
              + (f"Give --report {shlex.quote(str(shown))} instead." if other else "Give the .md or .html file from which you made it."), file=sys.stderr)
        return 2

    result = audit_case(case_dir, report)
    if args.json:
        out = json.dumps(result, indent=2, ensure_ascii=False)
        try:
            out.encode(getattr(sys.stdout, "encoding", None) or "utf-8")
        except UnicodeEncodeError:
            out = json.dumps(result, indent=2)  # backslashreplace can write \xe9, which JSON forbids.
        print(out)
    else:
        c = result["counts"]
        print(f"Case: {result['case_dir']}")
        print(
            f"Counts: persons={c['persons']}, artifacts={c['artifacts']}, "
            f"claims={c['claims']}, relationships={c['relationships']}, searches={c['searches']}, "
            f"regions={c['regions']}, events={c['events']}, places={c['places']}"
        )
        print("Claims by status: " + (", ".join(f"{k}={v}" for k, v in sorted(result["summary"]["claims_by_status"].items())) or "none"))
        print("Relationships by status: " + (", ".join(f"{k}={v}" for k, v in sorted(result["summary"]["relationships_by_status"].items())) or "none"))
        # Without the IDs of claims, the audit finds a person by the full name.
        by_name = "names, and full birth and death dates after a full name, and life years there" if c["events"] else "names only"
        if result["summary"]["report_checked"]:
            print(f"Report checked: {result['summary']['report_checked']}")
            if result["summary"]["report_names_only"]:
                print(f"  The audit checked {by_name}, because final-report.md holds no claim or relationship ID of this case.")
        elif report and result["summary"]["html_report_checked"]:
            pass
        elif report and not any(e.startswith(f"{report.name}: ") for e in result["errors"] + result["warnings"]):
            print(f"Report checked: {report.name} ({by_name}, because it holds no claim or relationship ID of this case)")
        elif report or (case_dir / "final-report.md").is_file():
            print(f"Report check: no report was checked. The audit could not read {report.name if report else 'final-report.md'}. "
                  "See Errors" + (" and Warnings." if report else "."))
        elif result["summary"]["html_names_only"]:
            print(f"Report checked: report.html ({by_name}, because it holds no claim or relationship ID of this case)")
        elif not result["summary"]["html_report_checked"]:
            others = result["summary"]["other_reports"]
            # A copy for relatives under the name of the report would replace the private one.
            copies = others if (case_dir / "report.html").is_file() else [other for other in others if FAMILY_COPY_RE.search(other)]
            others = [other for other in others if other not in copies]
            if any(w.startswith(("report.html: not in UTF-8", "report.html: cannot read")) for w in result["warnings"]):
                reads = ". The audit could not read report.html. See Warnings."
            elif (case_dir / "report.html").is_file():
                reads = ". report.html holds no claim or relationship ID of this case."
            else:
                reads = ", and report.html if it names claim or relationship IDs."
            print(f"Report check: no report was checked. The audit reads final-report.md in the case folder{reads}"
                  + (f" Found {', '.join(others)}. Give the current one that name." if others else "")
                  + (f" Other report files that the audit did not check: {', '.join(copies)}. Check one with --report FILE." if copies else ""))
        if result["summary"]["html_report_checked"]:
            print(f"Report checked: {result['summary']['html_report_checked']} (the grades, dates, people and artifacts beside register IDs)")
        if (result["summary"]["report_checked"] or result["summary"]["html_report_checked"] or result["summary"]["html_names_only"]) and (others := result["summary"]["other_reports"]):
            print(f"Other report files that the audit did not check: {', '.join(others)}. Check one with --report FILE.")
        if unknown := result["summary"]["unknown_ids_in_html_report"]:
            print(f"{report.name if report else 'report.html'} names IDs that the registers do not hold: {', '.join(unknown)}. "
                  "Correct them, unless they are archive numbers.")
        if people := result["summary"]["people_to_review_in_report"]:
            print(f"People whom the report names and the register does not mark deceased{living_lines(people, result['summary']['living_names_in_report'])}. Review their privacy before you share the report.")
        if open_items := result["summary"]["open_items_not_in_report"]:
            shown = "the report" if result["summary"]["report_checked"] else result["summary"]["html_report_checked"]
            print(f"Unresolved or disproven items that {shown} does not name: "
                  + (f"{len(open_items)} ({first_five(open_items)}). --json lists all. " if len(open_items) > 5 else f"{', '.join(open_items)}. ")
                  + "Add them, or say in the report what you left out.")
        markers = result["summary"].get("report_markers")
        if markers:
            print("Report uncertainty markers: " + ", ".join(f"[{k}]={v}" for k, v in sorted(markers.items())))
        if left := result["summary"]["files_without_register_row"]:
            print(f"Files in sources or photos that no register row names: {len(left)} ({first_five(by_folder(left))}). "
                  "Register each record, or say in a note what the file is.")
        if outside := result["summary"]["files_outside_case"]:
            print(f"Artifacts whose file lies outside the case folder: {len(outside)} ({first_five(outside)}). "
                  "Copy these files into sources before you hand over the case.")
        if skipped := result["summary"]["hashes_not_compared"]:
            print(f"Stored hashes that the audit did not compare: {len(skipped)} ({first_five(skipped)}). source_url_or_path names no file in the case folder. "
                  "Save the file in sources and add scan=PATH to access_notes, such as scan=sources/act-12.jpg.")
        if logged := result["summary"]["files_in_scan_log"]:
            print(f"Files without a register row that scan-log.jsonl seems to cover: {len(logged)} ({first_five(by_folder(logged))}). "
                  "Register a scan once you cite it.")
        if pending := result["summary"]["files_logged_but_not_read"]:
            print(f"Files that scan-log.jsonl names, but not as read: {len(pending)} ({first_five(by_folder(pending))}). "
                  f"Read them. Run {tool_command('scan_log.py', case_dir, '--list-units')} to find the unit of each image, "
                  f"then {tool_command('scan_log.py', case_dir, '--unit', 'UNIT', '--resume')} to see what is open in a unit.")
        if waiting := result["summary"]["uncited_leads_without_group"]:
            print(f"Uncited leads without independence_group: {len(waiting)} ({', '.join(waiting[:5])}"
                  + (f" and {len(waiting) - 5} more" if len(waiting) > 5 else "")
                  + "). Assign the group when you check the original.")
        if blank := result["summary"]["claims_with_blank_fields"]:
            print(f"Claims with a blank field: {first_five(blank)}. Write what the claim says and whom it is about. "
                  "Without the people, the audit does not check whether a row cites a claim about somebody else.")
        closed_sites = [state for state in result["summary"]["site_access"] if state["last_result"] in OPEN_RESULTS]
        listed = {state["search_id"] for state in closed_sites}
        if unfinished := [f"{outcome}: {', '.join(left)}" for outcome, ids in result["summary"]["unfinished_searches"].items() if (left := [sid for sid in ids if sid not in listed])]:
            print(f"Unfinished searches: {'; '.join(unfinished)}." + ("" if closed_sites else " They do not show that a record is missing."))
        if closed := list(map(site_line, closed_sites)):
            print(f"Sites whose newest search is blocked or partial: {len(closed)} of {len(result['summary']['site_access'])}. "
                  "Unfinished searches do not show that a record is missing. Read the blocker before you search there again.")
            for item in closed:
                print(f"  - {item}")
        if actions := [item["claim_id"] for item in result["summary"]["open_next_actions"]]:
            print(f"Open next actions: {len(actions)} ({first_five(actions)}). Read them in the column next_action of claims-register.csv.")
        if not result["summary"]["search_log_checked"]:
            print("Search log: no search-log.csv in the case folder, so the search checks did not run. "
                  "Run this script with --init to add an empty log. It keeps your other files.")
        if notes := result["summary"]["notes"]:
            print(f"Notes ({len(notes)}), which do not change the exit code:")
            for item in notes:
                print(f"  - {item}")
        if result["errors"]:
            print(f"\nErrors ({len(result['errors'])}):")
            for item in result["errors"]:
                print(f"  - {item}")
        if result["warnings"]:
            print(f"\nWarnings ({len(result['warnings'])}):")
            for item in result["warnings"]:
                print(f"  - {item}")
        if not result["errors"] and not result["warnings"]:
            people = [person.rpartition(" (")[0] for person in result["summary"]["people_to_review_in_report"]]
            print("No errors or warnings found."
                  + (f" Before you share the report, review {len(people)} {'person' if len(people) == 1 else 'people'}: {first_five(people)}." if people else ""))

    if result["errors"] or (args.strict and result["warnings"]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
