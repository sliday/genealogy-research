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
Finds living people also by names in another case, with one of two surnames, or split over table cells.
Names spreadsheet error values, damaged letters in names, dates that lost their century, sorted
days that differ from the written date, and scans that the scan log names but not as read.
Questions claims whose text or records are about other people, births that rest on older records,
and report rows with another date, person or artifact than the registers. Notes name people entered
twice, deaths without a source, empty template parts of a report and second scan logs.
Compares the dates, events, names, artifacts and search results in the tables of final-report.md and
report.html with the registers, the date of a sentence with its claim, and the grade of a range of claims.
Questions a claim with another date than its event, links that cite the claim of another pair, a grandparent
entered as a parent, and a birth_estimate far from the birth event. Notes name record dates and call
numbers that a spreadsheet changed, and saved search results without a register row.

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
from bisect import bisect_right
from collections import Counter
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from html.parser import HTMLParser
from itertools import accumulate, product
from pathlib import Path, PurePosixPath
from typing import Callable, Iterable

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
    r"|comprovad[oa]|provável|possível|bewezen|waarschijnlijk|mogelijk|onopgelost|weerlegd|prokázán[oay]?|pravděpodobn[ýáéě]|možn[ýáéá]|bevisad|sannolik|möjlig", re.I)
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
REJECTED_RE = re.compile(
    rf"(?:(?:rejected|excluded)(?:\s{{1,3}}namesake\b)?|wykluczon[yae]|odrzucon[yae]|исключ[её]н[ао]?|отклон[её]н[ао]?|виключен(?:ий|[ао])|відхилен(?:ий|[ао])"
    rf"|ausgeschlossen|abgelehnt)\s*(?:$|[:;,.({DASHES}]|-\s)", re.I)
# "merged from P-0002" names the person who stays. "Merged with", "duplicate of" and "same as" need the ID right after them.
MERGED_RE = re.compile(
    r"merged\s*(?:$|[:;,.(→]|->|(?:in)?to\b)(?!.{0,80}\b(?:from|with)\b)|merge\s{1,3}(?:in)?to\b(?!.{0,80}(?:\?|\b(?:from|with)\b))"
    r"|(?P<mutual>merged with|duplicate of|same (?:person )?as)\s{1,3}[^\W\d_]{1,10}[_-]?\d{1,9}(?![\w-]|\s{0,3}\?)", re.I | re.S)
# Other words for a merge give a note.
MERGE_WORD_RE = re.compile(r"(?:merg|duplic|dubl|scalon|połączon|объедин|слит|об.єднан|zusammengef|vereinigt|fusion)(?!.{0,80}(?:\?|\b(?:from|records?)\b))", re.I | re.S)
NO_DATA_RE = re.compile(r"brak\b|no data|not (?:known|recorded)|unknown|нет данных|немає даних|keine angaben?|nieznan|неизвест|невідом|unbekannt")
GREGORIAN_RE = re.compile("gregor|григор")
FOUR_DIGITS_RE = re.compile(r"(?<![0-9])[0-9]{4}(?![0-9])")
# "1850s", "1879-80" and "1720/21" name no single year.
YEAR_SPAN_RE = re.compile(r"[0-9]{4}(?:['’]?s\b|\s?-?(?:х|е|er|ые|ті)\b|/[0-9]{1,4}(?![0-9/])|\s?-\s?(?:1[3-9]|[2-9][0-9])(?![0-9-]))")
# A limit, an age or an act number says little about the year of the event.
LOOSE_DATE_RE = re.compile(
    r"\b(?:before|after|by|przed|po|до|после|після|vor|nach|avant|après|aged?|old|year|lat|wiek\w*|years|лет|рок[иів]+|(?<![0-9])[0-9]{1,2} года?|jahr\w*|ans"
    r"|do|bis|until|till|prior|ранее|раніше|позднее|пізніше|act|akt\w*|no|nr|дело|акт"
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
MIN_PARENT_AGE = 14  # references/dating-estimation-and-kin-terms.md
MAX_PARENT_AGE = 75  # The register holds no sex, so the limit of a father serves both. gedcom_check.py has the same.
MIN_MARRIAGE_AGE, MAX_LIFE_YEARS = 14, 105


def split_ids(value: str) -> list[str]:
    if not value:
        return []
    if "," not in value and ";" not in value:
        return [value.strip()] if value.strip() else []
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


class Row(dict):
    """CSV row that remembers its position in the file, counting the header as 1."""
    number = 0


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
                # Spreadsheets leave rows of bare commas after the data.
                if not any(row.values()) or None in row and not any(any(v) if isinstance(v, list) else v for v in row.values()):
                    continue
                if None in row:
                    extra = row.pop(None)
                    if len(fields) + len(extra) > width:
                        errors.append(
                            f"{path.name}: line {reader.line_num} has more fields than header (unquoted comma?)"
                        )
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


@lru_cache(maxsize=4096)
def source_group_key(label: str) -> str:
    """Fold lookalike letters too. References keep theirs, because LEVEL_WORDS has Cyrillic words."""
    return chain_key(label).translate(LOOKALIKE_FOLD)


@lru_cache(maxsize=4096)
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


def address_key(url: str) -> str:
    """Reduce a web address to host, path and query. Keep the case of the path.

    A FamilySearch ark alone names its record or image. Its language and browsing parts do not.
    """
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return url
    if parts.scheme not in {"http", "https"}:
        return url
    if ark := re.search(r"/ark:/?(61903/\d+:\d+:[\w-]+)", parts.path):
        parts = parts._replace(path=f"/ark:/{ark[1]}", query="", fragment="")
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
            warnings.append(
                f"{owner}: all supporting artifacts are lead-only. Verify the original records. Then update status and directness. "
                f"Fields that still say lead-only: {', '.join(named[:5])}" + (f" and {len(named) - 5} more" if len(named) > 5 else "") + "."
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
    if words & set(others) or named_labels(row.get("claim_text", ""), other_rows) - named_labels(labels[0], other_rows):
        return []
    shown = " ; ".join(artifact_by_id[aid].get("names_as_written", "") for aid in named)
    if shown.strip(" ;") and named_labels(shown, subject_rows) - named_labels(labels[1], subject_rows):
        return []
    return [f"{cid}: status {row.get('status', '')!r} rests only on records about other people: "
            f"{first_five(f'{aid} (about {first_five(people)})' for aid, people in named.items())}. "
            f"Check artifact_ids and the person_ids of each record, or name the record in {field} and say why it counts."]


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


def is_unverified(artifact: dict[str, str]) -> bool:
    return UNVERIFIED_MARK in chain_key(artifact.get("provenance_level", ""))


def is_unreadable(artifact: dict[str, str]) -> bool:
    return label_key(artifact.get("legibility", "")) in {"unreadable", "illegible"}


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
                row.get("source_url_or_path", "").strip().casefold() not in PLACEHOLDERS
                or row.get("archival_reference", "").strip().casefold() not in PLACEHOLDERS
            )
        ):
            return True
    return False


def relationship_warnings(rows: list[dict[str, str]], people: set[str]) -> list[str]:
    if rows and "relationship_type" not in rows[0]:
        return missing_columns("relationship-register.csv", rows, {"biological_legal_household"})
    warnings = []
    seen: dict[tuple[str, str, str, str, bool], str] = {}
    first: dict[tuple[str, str, str, str], tuple[str, int]] = {}
    parents: dict[str, dict[str, str]] = {}
    spouses: dict[tuple[str, str], str] = {}
    checked = {(row.get("person_a_id", ""), row.get("person_b_id", "")) for row in rows
               if label_key(row.get("relationship_type", "")) == "parent-of" and row.get("status", "").casefold() not in {"disproven", "contradicted"}}
    for row in rows:
        rid = row.get("relationship_id", "")
        kind = label_key(row.get("relationship_type", ""))
        # A child-of row that repeats a parent-of row leaves nothing unchecked.
        mirrored = kind in {"child", "child-of", "children"} and (row.get("person_b_id", ""), row.get("person_a_id", "")) in checked
        partners = kind in PARTNER_TYPES and group_key(row.get("biological_legal_household", "")) == "biological"
        if rid and (not kind or kind in OTHER_KIN_TYPES or partners) and not mirrored:
            warnings.append(f"{rid}: relationship_type is {kind or 'blank'}, so the audit did not check this link. "
                            "It checks parent-of (the parent stands first) and spouse-of. Use one of them if it fits."
                            + (" For parent-of, swap the two people." if kind in CHILD_TYPES else "")
                            + (" For a couple without a marriage, keep it and write household in biological_legal_household." if partners else ""))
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
            if established and role == "biological":
                parents.setdefault(b, {}).setdefault(a, rid)
            if established and (other := seen.get((kind, b, a, role, True))):
                warnings.append(f"{rid} and {other}: each person is the other's parent. Check the direction.")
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
            folders[:] = sorted(name for name in folders if not name.startswith(".") and key(f"{place}/{name}") not in paths
                                and not (place == "sources" and name in IMPORT_FOLDERS))
            if key(place) in paths:
                continue
            for name in sorted(files):
                path = key(f"{place}/{name}")
                # act77.txt beside a registered act77.jpg is its transcription.
                if not (name.startswith(".") or name.casefold() in {"thumbs.db", "desktop.ini"} or path in paths
                        or key(name) in names or os.path.splitext(path)[0] in stems and os.path.splitext(path)[1] in TEXT_SUFFIXES):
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
    A log without a status counts as read.
    """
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
        for name in (path.name, path.stem):
            for unit, entry in images.get(name, {}).items():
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


def full_dates(written: str) -> list[tuple[int, int, int]]:
    """Return the year, month and day of a full date in each order that its form allows. A doubt or an unknown month gives none."""
    if len(written) > 60:
        return []
    text = group_key(written.translate(DASH_FOLD))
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


# "March 1879", "w marcu 1879", "03.1879" and "1879-03". Martinmas and Mariä are no months, and Jul can be Christmas.
MONTH_DATE_RE = re.compile(
    r"(?:(?:in|im|w|we|в|у|en|the)\s)?(?P<word>(?!mart[iy]n|marcin|mari|jul\s)[^\W\d_]{3,12})\.?,?\s(?:(?:of|de|del|do)\s)?(?P<year>[0-9]{4})"
    r"\s?(?:[гrр]\.?|рок[уи]|року|года|roku)?|(?P<month>[0-9]{1,2})\.(?P<year2>[0-9]{4})|(?P<year3>[0-9]{4})-(?P<month3>[0-9]{2})")


def month_only(written: str) -> tuple[int, int] | None:
    """Return the year and month of a date without a day."""
    match = MONTH_DATE_RE.fullmatch(group_key(written.translate(DASH_FOLD))) if len(written) <= 60 else None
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


# Verbs of a sentence. In event_type they give no message.
EVENT_VERBS = dict.fromkeys(("urodził", "urodziła", "urodzony", "urodzona", "naquit", "nacque", "nació"), "birth") | dict.fromkeys(
    ("zmarł", "zmarła", "starb", "verstarb", "verstorben", "mourut", "morì", "murió", "falleció"), "death") | dict.fromkeys(
    ("poślubił", "poślubiła", "heiratete", "épousa", "sposò"), "marriage")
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
SECOND_DATE_RE = re.compile(r"\s{0,3}(?:[/\u2013-]|(?:or|lub|albo|или|або|oder|ou)\b)", re.I)


def event_word(word: str) -> str:
    """Return the English type of event that a word names, or an empty text."""
    word = group_key(word)
    return word if word in {"birth", "death", "marriage", "baptism", "burial"} else VITAL_WORDS.get(word) or RITE_WORDS.get(word) or EVENT_VERBS.get(word, "")


def dated_event(text: str, known: Callable[[list[tuple[int, int, int]], bool], bool] = lambda days, new_style: False) -> tuple[str, list[tuple[int, int, int]]] | None:
    """Return the event and the date of a text such as "Jan died on 10 June 1912". A second date or event, a doubt or a relative gives None.

    So does a date that is `known`, before the slower checks. The second value for `known` says whether the text names the Gregorian calendar.
    """
    dates = [(match, parts) for match in FIND_DATE_RE.finditer(text) if (parts := full_dates(match[0]))]
    if len(dates) != 1 or known(dates[0][1], bool(NEW_STYLE_AFTER_RE.match(text, dates[0][0].end()))) or DENIAL_RE.search(text) or WRONG_DATE_RE.search(text):
        return None
    match, parts = dates[0]
    named = [(word, kind) for word in re.finditer(r"[^\W\d_]+", text) if (kind := event_word(word[0]))]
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
    # "Jan, son of Piotr, died" is about Jan. "The son died" is about a relative.
    lead = text[:word.start()]
    if LAST_PERSON_RE.search(lead):
        return None
    if child := CHILD_RE.search(lead):
        rest = lead[child.end():]
        if IS_CHILD_RE.search(lead[:child.start()]) or rest.count("(") > rest.count(")"):
            return None
    if KIN_WORD_RE.search(CHILD_RE.sub(" ", lead)):
        return None
    return kind, parts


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


def day_beside_event(text: str, event: dict[str, str]) -> str:
    """Return the day that a sentence gives for an event of this type, if the event has another one."""
    there, written = event.get("date_sorted", ""), event.get("date_as_written", "")
    if not text or not FOUR_DIGITS_RE.search(text) or not SORTED_DATE_RE.fullmatch(there):
        return ""
    # Most sentences repeat the date of the event. This plain search is the cheap way to see it.
    year, month, day = (there + "-00-00")[:10].split("-")
    if (int(day) and 0 < int(month) < 13 and (at := text.find(f"{int(day)} {ENGLISH_MONTHS[int(month) - 1]} {year}")) >= 0 and (not at or text[at - 1] in " (")
            and len(FOUR_DIGITS_RE.findall(text)) == 1):
        return ""

    def known(days: list[tuple[int, int, int]], new_style: bool) -> bool:
        if any("{:04d}-{:02d}-{:02d}".format(*day).startswith(there) for day in days):
            return True
        # The written date of a Julian event is no Gregorian date.
        if new_style and JULIAN_RE.match(group_key(event.get("calendar", ""))):
            return False
        return bool(set(days) & set(full_dates(written))) or not new_style and same_day(days, there)

    if not (said := dated_event(text, known)):
        return ""
    kind = event_kind(event.get("event_type", ""))[0]
    if said[0] != ("marriage" if kind == "wedding" else event_word(kind)) or is_loose(written) or ABOUT_RE.match(group_key(written)):
        return ""
    return "{:04d}-{:02d}-{:02d}".format(*said[1][0])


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


def birth_estimate_warnings(persons: Iterable[dict[str, str]], events: Iterable[dict[str, str]]) -> list[str]:
    """Question a birth_estimate that lies more than five years from each established birth event."""
    births: dict[str, list[tuple[dict[str, str], int]]] = {}
    today = datetime.now().strftime("%Y-%m-%d")
    for row in events:
        day, people = row.get("date_sorted", ""), set(split_ids(row.get("person_ids", "")))
        if (len(people) == 1 and row.get("status", "").casefold() in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES and event_kind(row.get("event_type", ""))[0] == "birth"
                and SORTED_DATE_RE.fullmatch(day) and day <= today and not is_loose(row.get("date_as_written", ""))):
            births.setdefault(people.pop(), []).append((row, about_years(row.get("date_as_written", ""))))
    warnings = []
    for person in persons:
        if not (found := births.get(person.get("person_id", ""))):
            continue
        text = person.get("birth_estimate", "")
        years = FOUR_DIGITS_RE.findall(text)
        if len(years) != 1 or not 1000 <= int(years[0]) <= 2100 or YEAR_SPAN_RE.search(text) or is_loose(text):
            continue
        if all(abs(int(row["date_sorted"][:4]) - int(years[0])) > 5 + about_years(text) + slack for row, slack in found):
            row = found[0][0]
            warnings.append(f"{person['person_id']}: birth_estimate gives {years[0]}, but {row.get('event_id') or '<no ID>'} is an established birth event of {row['date_sorted']}. "
                            "Correct the estimate, which the privacy checks read, or review whether the event describes a namesake.")
    return warnings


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


# These records come before a marriage.
BEFORE_WEDDING_RE = re.compile(
    r"\b(?:banns|engage\w*|betroth\w*|allegation|bond|licen[cs]es?|contract|intentions?|zapowied\w*|zaręczyn\w*|intercyz\w*|обыск\w*|оглашен\w*|помолв\w*|оголошен\w*|заручин\w*"
    r"|(?:ehe)?aufgebot\w*|verlob\w*|verkünd\w*|ehevertrag\w*|publications?|fiançailles|contrat|pubblicazion\w*|ohlášk\w*|lysning\w*)\b", re.I)


def audit_events(
    rows: list[dict[str, str]], person_ids: set[str], place_ids: set[str],
    artifact_by_id: dict[str, dict[str, str]], claim_by_id: dict[str, dict[str, str]],
    relationships: Iterable[dict[str, str]] = (), living: Iterable[str] = (),
    unsure: Iterable[str] = (), merged: dict[str, str] | None = None, several: list[str] | None = None,
    notes: list[str] | None = None, labels: dict[str, str] | None = None,
    records_about: Callable[[str, dict[str, str], list[str], list[str]], list[str]] | None = None, questioned: Iterable[str] = (),
    fallen: dict[tuple[str, str], list[str]] | None = None,
) -> tuple[list[str], list[str]]:
    """Check the event rows and compare their dates.

    `unsure` holds the people whose living_status is blank or unknown. Append to `several` each birth, death,
    baptism and burial that the date checks skip, because it names several people. Append to `notes` advice that
    needs no change for --strict. `labels` gives the name of each person. `records_about` questions records about
    other people, except for the claims in `questioned`, which have this warning. `fallen` collects the rows that
    share their artifacts with an Unresolved claim.
    """
    errors, warnings = [], []
    unsure, settled = set(unsure), {}
    slack: dict[tuple[str, str], int] = {}
    vital: dict[str, dict[str, list[tuple[str, str]]]] = {}
    established: dict[tuple[str, str], list[tuple[str, str]]] = {}
    in_life: dict[tuple[str, str], str] = {}
    rites: list[tuple[str, str, str, str]] = []
    alive = set(living)
    foreign: dict[str, list[tuple[str, str]]] = {}
    written_as: dict[tuple[str, str], str] = {}
    weddings: set[str] = set()
    buried: dict[str, str] = {}
    said_dead: set[str] = set()
    short_years: list[str] = []
    unsorted: list[str] = []
    graves: dict[tuple[str, str], list[tuple[str, str]]] = {}
    today = datetime.now().strftime("%Y-%m-%d")
    dated_claims: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        eid = row.get("event_id") or "<no ID>"
        people = split_ids(row.get("person_ids", ""))
        if not people:
            warnings.append(f"{eid}: no person_ids")
        errors.extend(f"{eid}: unknown person_id {one_line(pid, person_ids)}" for pid in people if pid not in person_ids)
        kind, said = event_kind(row.get("event_type", ""))
        if use := VITAL_WORDS.get(kind):
            warnings.append(f"{eid}: event_type {said!r} keeps this event out of the date checks. Write {use}.")
        if kind in RITE_WORDS and (len(set(people)) < 2 or RITE_WORDS[kind] == "marriage"):
            foreign.setdefault(kind, []).append((eid, said))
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
        if (kind == "death" and len(set(people)) == 1 and people[0] in unsure
                and row.get("status", "").casefold() in CORROBORATED_STATUSES):
            settled.setdefault(people[0], eid)
        if (several is not None and len(set(people)) > 1 and (kind in RITES or kind in {"birth", "death"})
                and row.get("status", "").casefold() not in {"disproven", "contradicted"}):
            several.append(f"{eid} ({kind})")
        place = row.get("place_id", "")
        if place and place not in place_ids:
            errors.append(f"{eid}: unknown place_id {place}")
        date_sorted = row.get("date_sorted", "")
        if SHORT_YEAR_RE.fullmatch(row.get("date_as_written", "")):
            short_years.append(f"{eid} ({row['date_as_written']})")
        if (not date_sorted and kind in {"birth", "death"} and row.get("status", "").casefold() not in {"disproven", "contradicted"}
                and GREGORIAN_RE.match(group_key(row.get("calendar", "")))
                and len(days := full_dates(row.get("date_as_written", ""))) == 1 and is_real_day(days[0])):
            unsorted.append(f"{eid} ({days[0][0]:04d}-{days[0][1]:02d}-{days[0][2]:02d})")
        if date_sorted:
            try:
                if not SORTED_DATE_RE.fullmatch(date_sorted):
                    raise ValueError
                datetime.fromisoformat((date_sorted + "-01-01")[:10])
            except ValueError:
                shown = date_sorted if len(date_sorted) <= 40 else date_sorted[:40] + "..."
                errors.append(f"{eid}: date_sorted {shown!r} must be a real date as YYYY, YYYY-MM or YYYY-MM-DD"
                              + (". A spreadsheet can rewrite dates like this. Format the column as text and restore the date from date_as_written."
                                 if SPREADSHEET_DATE_RE.fullmatch(date_sorted) else ""))
            else:
                if fault := julian_date_fault(row.get("calendar", ""), row.get("date_as_written", ""), date_sorted):
                    warnings.append(f"{eid}: {fault}")
                future = (date_sorted + "-01-01")[:10] > today
                if written_year_differs(row.get("calendar", ""), row.get("date_as_written", ""), date_sorted):
                    warnings.append(f"{eid}: date_sorted {date_sorted} has another year than date_as_written "
                                    f"{row['date_as_written'][:80]!r}. Review both, or note the reason in calendar.")
                elif part := written_day_differs(row.get("calendar", ""), row.get("date_as_written", ""), date_sorted):
                    warnings.append(f"{eid}: date_sorted {date_sorted} has another {part} than date_as_written "
                                    f"{row['date_as_written']!r}. Review both, or name the calendar in calendar.")
                elif future:
                    warnings.append(f"{eid}: date_sorted {date_sorted} lies after today. Review the date, which the other date checks skip.")
                slack[date_sorted, eid] = about_years(row.get("date_as_written", ""))
                written_as[date_sorted, eid] = row.get("date_as_written", "")
                if kind in {"marriage", "wedding"}:
                    weddings.add(eid)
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
                    BEFORE_WEDDING_RE.search(artifact_by_id.get(aid, {}).get(field, "")) for aid in records for field in ("source_type", "source_title", "summary"))):
                warnings.append(f"{eid}: {kind} of {date_sorted} rests only on records from before it: {first_five(early_records)}. "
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
        if status in CORROBORATED_STATUSES and backing and len(artifact_groups(backing, artifact_by_id)) < 2:
            warnings.append(f"{eid}: status {status_raw!r} has fewer than 2 independent chains"
                            + chain_note(backing, artifact_by_id))
        if (status in DIRECT_REQUIRED_STATUSES and backing and not has_direct_provenanced_record(backing, artifact_by_id)
                and not argued_indirectly([row.get("notes", ""), *linked], backing, artifact_by_id)):
            warnings.append(
                f"{eid}: status {status_raw!r} has no direct original record with provenance & locator"
                + no_direct_note(backing, artifact_by_id, "notes")
            )
    for cid, found in dated_claims.items():
        subjects = set(split_ids(claim_by_id[cid].get("subject_person_ids", "")))
        if len(found) == 1 and not (subjects and subjects.isdisjoint(split_ids(found[0].get("person_ids", "")))):
            if day := day_beside_event(claim_by_id[cid].get("claim_text", ""), found[0]):
                warnings.append(f"{cid}: claim_text gives {day}, but {found[0].get('event_id') or 'its event'} in event-register.csv has {found[0]['date_sorted']}. "
                                "Check which date the record gives, and correct the other one.")
    for pid, eid in buried.items():
        if pid not in said_dead:
            warnings.append(f"{pid}: living_status is living, but {eid} is an established burial event. "
                            "Review the status and whether the event describes a namesake.")
    if unsorted and notes is not None:
        notes.append(f"{first_five(unsorted)}: date_sorted is blank, so the date checks skip {'this event' if len(unsorted) == 1 else 'these events'}. "
                     "Copy the date in brackets to date_sorted.")
    if short_years and notes is not None:
        notes.append(f"{first_five(short_years)}: date_as_written gives only two digits of the year, as a spreadsheet writes a date. The century is lost. "
                     "Copy the date from the record again and format the column as text.")
    if notes is not None:
        for kind, found in foreign.items():
            notes.append(f"{first_five(eid for eid, _ in found)}: event_type {found[0][1]!r} keeps {'this event' if len(found) == 1 else 'these events'} out of the date checks. "
                         f"Write {RITE_WORDS[kind]}.")
    if settled and notes is not None:
        notes.append(f"{', '.join(settled) if len(settled) == 1 else f'{len(settled)} people'}: living_status is unknown or blank, but the register "
                     f"holds an established death event: {', '.join(f'{pid} ({eid})' for pid, eid in settled.items())}. "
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

    old = datetime.now(timezone.utc).year - 111
    for (pid, kind), dates in established.items():
        if kind == "birth" and pid in alive:
            latest_birth = max(dates, key=last_day)
            if int(last_day(latest_birth)[:4]) <= old and not is_loose(written_as[latest_birth]):
                warnings.append(f"{pid}: living_status is living, but {latest_birth[1]} is an established birth event of {latest_birth[0]}, "
                                "over 110 years ago. Review the status and whether the event describes a namesake.")
    for pid, dates in vital.items():
        # A burial before the birth stays a note, because the burial can be of a namesake child.
        end, ends = ("death", dates["death"]) if dates["death"] else life_end(pid)
        found_in = warnings if end == "death" else notes if notes is not None else []
        for size in (4, 7, 10):  # Compare year, month or day only where both dates give it.
            birth = max((d for d in dates["birth"] if len(d[0]) >= size), key=lambda d: early(d)[:size], default=None)
            death = min((d for d in ends if len(d[0]) >= size), key=lambda d: late(d)[:size], default=None)
            if birth and death and late(death)[:size] < early(birth)[:size]:
                found_in.append(
                    f"{pid}: {end} event {death[1]} ({death[0]}) comes before birth event {birth[1]} ({birth[0]}). "
                    "Review the dates and whether both rows describe one person."
                )
                break
    for (pid, kind), dates in established.items():
        fullest = max(dates, key=lambda d: (not slack.get(d), len(d[0])))
        # 1879 agrees with 1879-03, and "about 1880" with 1879.
        others = [d for d in dates if not fullest[0].startswith(d[0]) and not (
            (years := slack.get(d, 0) + slack.get(fullest, 0)) and abs(int(d[0][:4]) - int(fullest[0][:4])) <= years)]
        if others:
            named = ", ".join(f"{eid} ({date})" for date, eid in dates if (date, eid) == fullest or (date, eid) in others)
            warnings.append(f"{pid}: established {kind} events give different dates: {named}. "
                            "Review the dates, the calendar and whether the rows describe one person.")

    def recorded(pid: str, kind: str) -> list[tuple[str, str]]:
        return established.get((pid, kind)) or vital.get(pid, {}).get(kind, [])

    def births(pid: str) -> list[tuple[str, str]]:
        return recorded(pid, "birth")

    for pid in vital:
        if births(pid) and (deaths := recorded(pid, "death")):
            # Take the shortest life that the dates allow.
            born, died = max(births(pid), key=last_day), min(deaths, key=first_day)
            limit = last_day(born)
            if first_day(died) >= f"{int(limit[:4]) + MAX_LIFE_YEARS + 1:04d}{limit[4:]}" and not (is_loose(written_as[born]) or is_loose(written_as[died])):
                warnings.append(f"{pid}: birth event {born[1]} ({born[0]}) and death event {died[1]} ({died[0]}) give a life of over {MAX_LIFE_YEARS} years. "
                                "Review the dates and whether the rows describe two namesakes.")
    for (pid, eid), day in in_life.items():
        # Each recorded date must exclude the event, at the precision that both dates share.
        for (kind, dates), order in ((("birth", births(pid)), "before"), (life_end(pid), "after")):
            event = day, eid
            if dates and all(late(event)[:len(d[0])] < early(d)[:len(day)] if order == "before"
                             else early(event)[:len(d[0])] > late(d)[:len(day)] for d in dates):
                warnings.append(f"{pid}: event {eid} ({day}) comes {order} {kind} event {dates[0][1]} ({dates[0][0]}). "
                                "Review the dates and whether one row describes a namesake.")
            elif kind == "birth" and dates and eid in weddings:
                born = min(dates, key=first_day)
                limit = first_day(born)
                if last_day(event) < f"{int(limit[:4]) + MIN_MARRIAGE_AGE:04d}{limit[4:]}" and not (
                        is_loose(written_as[born]) or is_loose(written_as[event])):
                    warnings.append(f"{pid}: marriage event {eid} ({day}) and birth event {born[1]} ({born[0]}) give an age under {MIN_MARRIAGE_AGE}. "
                                    "Review the dates and whether one row describes a namesake.")
    for pid, eid, kind, day in rites:
        dates = recorded(pid, RITES[kind])
        if dates and all(late((day, eid))[:len(d[0])] < early(d)[:len(day)] for d in dates):
            warnings.append(f"{pid}: {kind} event {eid} ({day}) comes before {RITES[kind]} event {dates[0][1]} ({dates[0][0]}). "
                            "Review the dates, the calendar and whether both rows describe one person.")
        dates = recorded(pid, "death") if RITES[kind] == "birth" else ()
        if dates and all(early((day, eid))[:len(d[0])] > late(d)[:len(day)] for d in dates):
            warnings.append(f"{pid}: {kind} event {eid} ({day}) comes after death event {dates[0][1]} ({dates[0][0]}). "
                            "Review the dates and whether one row describes a namesake.")
    compared: set[tuple[str, str]] = set()
    for row in relationships:
        parent, child = row.get("person_a_id", ""), row.get("person_b_id", "")
        if (label_key(row.get("relationship_type", "")) != "parent-of" or parent == child or (parent, child) in compared
                or group_key(row.get("biological_legal_household", "")) != "biological"
                or row.get("status", "").casefold() not in CORROBORATED_STATUSES | SINGLE_CHAIN_STATUSES
                or not births(child)):
            continue
        compared.add((parent, child))
        late_birth = False
        end, deaths = life_end(parent)
        if deaths:
            died, born = max(deaths, key=lambda d: late(d) + "-12-31"[len(d[0]) - 4:]), min(births(child), key=lambda d: (early(d), d))
            latest = late(died) + "-12-31"[len(died[0]) - 4:]
            if early(born) + "-01-01"[len(born[0]) - 4:] > f"{int(latest[:4]) + 1:04d}{latest[4:]}":
                late_birth = True
                warnings.append(f"{row.get('relationship_id') or '<no ID>'}: birth event {born[1]} of {child} ({born[0]}) comes more than one "
                                f"year after {end} event {died[1]} of {parent} ({died[0]}). "
                                "Review the dates, the link and whether the parent is a namesake.")
        if not births(parent):
            continue
        # Take the greatest age that the dates allow.
        first, last = min(births(parent), key=lambda d: (early(d), d)), max(births(child), key=lambda d: late(d) + "-12-31"[len(d[0]) - 4:])
        earliest, latest = early(first) + "-01-01"[len(first[0]) - 4:], late(last) + "-12-31"[len(last[0]) - 4:]
        if latest < f"{int(earliest[:4]) + MIN_PARENT_AGE:04d}{earliest[4:]}":
            fault = "was born after the child" if latest < earliest else f"was under {MIN_PARENT_AGE}"
            warnings.append(f"{row.get('relationship_id') or '<no ID>'}: birth events give {parent} as born {first[0]} ({first[1]}) and "
                            f"{child} as born {last[0]} ({last[1]}), so the parent {fault}. "
                            "Review the dates, the link and whether the parent is a namesake.")
            continue
        # Take the smallest age that the dates allow.
        first, last = max(births(parent), key=last_day), min(births(child), key=first_day)
        limit = last_day(first)
        if (not late_birth and first_day(last) > f"{int(limit[:4]) + MAX_PARENT_AGE + 1:04d}{limit[4:]}"
                and not (is_loose(written_as[first]) or is_loose(written_as[last]))):
            warnings.append(f"{row.get('relationship_id') or '<no ID>'}: birth events give {parent} as born {first[0]} ({first[1]}) and "
                            f"{child} as born {last[0]} ({last[1]}), so the parent was over {MAX_PARENT_AGE}. "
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
            "# Research State\n\n"
            "## Verification Queue\n- [ ]\n\n"
            "## Known losses and gaps\n"
            "<!-- Place / office / denomination | record type and copy | dates | survival | online / index | "
            "pages read | source and locator / date checked | next route -->\n-\n\n"
            "## Blocked Routes\n-\n\n"
            "## Excluded Candidates\n-\n\n"
            "## Open Questions for User\n-\n\n"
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
MARKED_ID = rf"{MARKS}[\w{DASHES}-]+{MARKS}"
# (C-0001: Proven), [C-0001, Proven], [C-0001 — Proven], [**C-0001**: Proven] and [C-0001 Proven].
BRACKET_STATUS_RE = re.compile(
    rf"[\[(]\s*({MARKED_ID}(?:{TAG_JOIN}{MARKED_ID})*)(?:\s*([:,;{DASHES}-])\s*|\s+)({MARKS}[A-Za-z-]{{3,24}}{MARKS})\s*[\])]"
)
GPS_GRADE = rf"{MARKS}({'|'.join(sorted(GPS_STATUSES))}){MARKS}"
# C-0001 (Proven), also with a linked ID. An arrow, "to" or "now" shows a change of grade.
ID_GRADE_RE = re.compile(
    rf"(?<![\w{DASHES}-])([\w{DASHES}-]+)[*`]{{0,3}}(?:\]{{1,2}}(?:\([^()\s]{{0,300}}\))?{MARKS})?\s{{0,3}}"
    rf"\(\s*{GPS_GRADE}\s*\)(?!\s*(?:\?|→|->|,?\s?(?:to|now|obecnie|teraz|теперь|сейчас|ныне|тепер|зараз|jetzt|nun|maintenant|désormais)\b))", re.I
)
EARLIER_GRADE_RE = re.compile(
    r"\b(?:old|previous(?:ly)?|formerly|earlier|poprzedni\w*|wcześniej\w*|dawn(?:iej|y)|прежн\w*|раньше|ранее|попередн\w*|раніше"
    r"|früher\w*|vorher\w*|bisher\w*|ancien(?:ne)?(?:ment)?|précéd\w*)\b[^.;|]{0,20}$", re.I)
# The open end of a tag that an editor wrapped, after its bracket.
OPEN_TAG_RE = re.compile(rf"\s*{MARKED_ID}(?:{TAG_JOIN}{MARKED_ID})*\s*(?:[:,;/&]|\band\b)?")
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
MARKED_IDS = rf"{MARKED_ID}(?:\s*[,;]\s*{MARKED_ID})*"
GRADE_FIRST_RE = re.compile(rf"[\[(]\s{{0,3}}{CAPITAL_GRADE}\s{{0,3}}[:,;{DASHES}-]\s{{0,3}}({MARKED_IDS})\s{{0,3}}[\])]")
GRADE_THEN_ID_RE = re.compile(
    rf"(?<![\w{DASHES}-]){CAPITAL_GRADE}\s{{0,3}}\(\s{{0,3}}({MARKED_IDS})\s{{0,3}}\)(?!\s*(?:\?|→|->|,?\s?(?:to|now)\b))")
# After these words the grade can belong to a row, to the past or to a condition.
OPEN_GRADE_RE = re.compile(
    r"(?:\b(?:status|grade)[\s*_`]*:|\b(?:was|were|if|when|once|until|would|could|may|might|becomes?)\b(?:\s+\w+)?)[\s*_`]*$", re.I)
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
    text: str, known_ids: dict[str, set[str]], search_prefix: str = "", in_register: bool = False,
) -> list[tuple[str, int]]:
    """Return each ID that the registers lack with its first line, sorted by prefix. Skip archive and film numbers.

    In free text of a register (`in_register`), take a number after words such as "box" or "motorway" for no ID.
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
    plain, counted, line_no = WEB_ADDRESS_RE.sub(" ", text) if "://" in text else text, 0, 1
    for match in pattern.finditer(plain):
        if match[0] in known_ids[match[1]] or match[0] in missing.get(match[1], ()):
            continue
        if FOND_BEFORE_RE.search(plain[max(0, match.start() - 40):match.start()]) or FOND_AFTER_RE.match(plain, match.end()):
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


def graded_words(text: str) -> set[str]:
    """Return the words that stand with a grade in one tag, such as C-0009 in [C-0009: Proven]."""
    found = {word for m in INLINE_STATUS_RE.finditer(text) if m[2].strip("*_` ").casefold() in GPS_STATUSES for word in re.split(TAG_JOIN, m[1])}
    found |= {word.strip("*_`") for m in BRACKET_STATUS_RE.finditer(text) if m[3].strip("*_`").casefold() in GPS_STATUSES
              for word in re.split(TAG_JOIN, m[1])}
    return found | {m[1] for m in ID_GRADE_RE.finditer(text)}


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
    section_id = ""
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
        if shown.casefold() != statuses[item].casefold():
            message = (
                f"final-report.md:{line_no}: {item} is {shown or '(blank)'!r} in report, "
                f"but {statuses[item] or '(blank)'!r} in register"
            )
            if message not in report_errors[line_start:]:  # Two patterns can read one grade.
                report_errors.append(message)

    def compare_path(shown: str) -> None:
        """Take the weakest link as the ceiling. Only a disproven link makes the path Disproven."""
        ranks = {item: LINK_RANK.get(statuses[item].casefold(), 0) for item in path_ids}
        weakest = min(path_ids, key=ranks.__getitem__)
        rank = LINK_RANK[shown.casefold()]
        if rank > ranks[weakest] or rank < 0 <= ranks[weakest]:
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
    for line_no, line in enumerate(lines, start=1):
        stripped = line.strip()
        line_start = len(report_errors)
        if "|" not in stripped or HEADING_RE.match(stripped):
            table_columns = event_column = grade_column = named_column = None
            old_columns = set()
            in_table = False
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
        for marker in filter(None, (*INLINE_STATUS_RE.finditer(stripped), INLINE_STATUS_RE.match(wrapped))):
            items, raw = re.split(TAG_JOIN, marker[1]), marker[2]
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
        for marker in filter(None, (*BRACKET_STATUS_RE.finditer(stripped), BRACKET_STATUS_RE.match(wrapped))):
            status = marker[3].strip("*_`")
            # After a comma or dash, "corroborated" can describe the evidence.
            if status.casefold() in (valid_lower if marker[2] == ":" else GPS_STATUSES):
                items = [item.strip("*_`") for item in re.split(TAG_JOIN, marker[1])]
                for item in dict.fromkeys(filter(None, map(register_id, items))):
                    compare(item, status)
        for marker in ID_GRADE_RE.finditer(stripped) if "(" in stripped else ():
            if (item := register_id(marker[1].strip("_"))) and not EARLIER_GRADE_RE.search(stripped[max(0, marker.start() - 40):marker.start()]):
                compare(item, marker[2])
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
                compare_all(marker[2], marker[1])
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
                if current:
                    quoted, advice = grade_help(section_id, m[3].strip("*_` "))
                    report_errors.append(f"final-report.md:{line_no}: {section_id} has an unrecognized section status{quoted}{advice}.")
                continue
            section_checked = True
            if path_ids:
                compare_path(value)
                continue
            expected = statuses[section_id]
            if value.casefold() != expected.casefold():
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
    text = re.sub(r"\n\s*\n|[\u2014\u2015]", " | ", WEB_ADDRESS_RE.sub(" | ", text) if "://" in text else text)
    if "`" in text:
        text = re.sub(r"(?<=\w)`(?=\w)", "'", text)
    text = re.sub(r"[*`]|(?<!\w)_+|_+(?!\w)", "", text).translate(NAME_MARKS)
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


def named_labels(text: str, people: Iterable[dict[str, str]]) -> set[str]:
    """Return the IDs of the people whose full name, of two words or more, stands in the text.

    Read preferred_label, names_as_written and normalized_name_variants, also with the surname first.
    Read each name also without its title, middle names, patronymic and maiden name, with one of two surnames,
    in another case, and split over two cells of a table row. Labels and text share the normal form of _name_form.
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
    labels: dict[str, dict[int, dict[tuple[str, ...], list[tuple[str, bool, bool]]]]] = {}
    cases = CaseIndex(seen)

    def add(words: tuple[str, ...], pid: str, turned: bool, short: bool = False) -> None:
        # A report can also write OBrien or O Brien.
        for mark in ("'", "", "-") if any("'" in word[1:-1] for word in words) else ("'",):
            split = [part for word in words for part in (re.split("(')", word) if mark == "'" else [word.replace("'", mark)])]
            key = tuple(_name_form(split)[0])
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
        shorts, maiden = _short_names(_name_words(name, whole=True))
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
                        found.add(pid)
            if word in cases.given and not (aligned and cased[start][0].islower()):
                written = cased[start] if aligned else word
                for size in range(1, 5):
                    first, last = start - size, start + size
                    if last < len(report) and not {start - 1, last} & glued:
                        found |= cases.match(word, written, report[start + 1:last + 1])
                    if first >= 0 and not {first - 1, start} & glued and not (first and aligned and follows_first_name(first)):
                        found |= cases.match(word, written, report[first:start])
        if "|" in text:
            found |= _names_in_cells(text, labels)
    return found


def _names_in_cells(text: str, labels: dict[str, dict[int, dict[tuple[str, ...], list[tuple[str, bool, bool]]]]]) -> set[str]:
    """Return the IDs of the people whose name fills two or three cells side by side, such as "| Anna | Nowak |"."""
    found: set[str] = set()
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
                    found.update(pid for pid, _, _ in labels.get(words[0] if words else "", {}).get(len(words), {}).get(words, ()))
        cell = []
        if word == "\x02":
            cells = []
    return found


def possibly_living(person: dict[str, str]) -> str:
    """Return the living status to review, or an empty text for the dead and for births over 110 years ago."""
    status = group_key(person.get("living_status", ""))
    if status == "deceased":
        return ""
    if status.startswith("living"):
        return "living"
    # "after 1801" sets no latest year.
    born = re.fullmatch(r"\W*(?:(?:c|ca|circa|about|abt|est|ok|około|ок|около|близько|um)\W+)?(\d{4}(?:\W+\d{1,4}){0,2})\W*",
                        person.get("birth_estimate", ""), re.I)
    years = list(map(int, re.findall(r"\d{4}", born[1]))) if born else []
    if born and (short := re.fullmatch(r"\d{4}\W+(\d{2})", born[1])):  # 1900-99 can be a range.
        years.append(years[0] // 100 * 100 + int(short[1]))
    if years and max(years) < datetime.now(timezone.utc).year - 110:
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


def deaths_without_record(persons: list[dict[str, str]], events: list[dict[str, str]], claims: list[dict[str, str]]) -> list[str]:
    """Name the people born in the last 100 years whom only the word deceased marks as dead."""
    limit = datetime.now().year - 100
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
        kind = VITAL_WORDS.get(kind) or RITE_WORDS.get(kind) or kind
        if kind in {"death", "burial", "cremation"}:
            dead.update(split_ids(row.get("person_ids", "")))
        elif kind == "birth" and (day := row.get("date_sorted", ""))[:4].isdecimal() and int(day[:4]) > limit and len(people := split_ids(row.get("person_ids", ""))) == 1:
            if people[0] in unknown:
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
            return f"{field} gives {max(years)}"
    return ""


def estimate_conflict(person: dict[str, str]) -> str:
    """Say that death_estimate comes before birth_estimate, or return an empty text. Limits, spans and doubts pass."""
    born, died = person.get("birth_estimate", ""), person.get("death_estimate", "")
    births, deaths = (list(map(int, FOUR_DIGITS_RE.findall(text))) for text in (born, died))
    # A larger gap comes from a Hebrew or an Islamic year.
    if births and deaths and 0 < min(births) - max(deaths) <= 250 and min(births) - max(deaths) > about_years(born) + about_years(died) and not any(
            YEAR_SPAN_RE.search(text) or is_loose(text) for text in (born, died)):
        return f"death_estimate gives {max(deaths)}, which comes before {min(births)} in birth_estimate"
    return ""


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
SEARCH_LABEL_RE = re.compile(r"(?:search )?(?:results?|outcome)|result status|wynik\w{0,3}|результат\w{0,2}|ergebnis\w{0,3}")
NAME_LABEL_RE = re.compile(
    r"(?:(?:full|preferred|person|recorded) )?names?(?: as written)?|preferred label|person|imię i nazwisko|nazwisko i imię|osoba|имя|фио|имя и фамилия|фамилия(?: и|,)? имя"
    r"|ім.я|піб|ім.я та прізвище|прізвище(?: та|,)? ім.я|name der person|nom|nome|nombre")
ID_LABEL_RE = re.compile(r"\bids?\b")
GROUP_LABEL_RE = re.compile(r"(?:independence |source )group")
REFERENCE_LABEL_RE = re.compile(r"\barchiv(?:e|al) ref(?:erence|\.)")
ORIGINAL_LABEL_RE = re.compile(r"\boriginality\b")
ORIGINAL_WORDS = {"original", "image-of-original", "official-extract", "index", "transcription", "derivative"}
WRITTEN_LABEL_RE = re.compile(r"(?:dates?|data|дата|datum|(?:written|original) date)\b(?!.*\b(?:checked|search\w*|captured|records?|issued|accessed|regist\w*|published)\b)")
EVENT_LABEL_RE = re.compile(r"\b(?:events?|zdarzen\w*|wydarzen\w*|событ\w*|поді[яїю]|ereignis\w*)\b")
LABELLED_NUMBER_RE = re.compile(r"(?<![^\W_])([^\W\d_]{1,12})\.?\s{0,2}(?:n[or]\.?\s{0,2}|№\s{0,2})?([0-9]{1,7})(?![0-9])")
PAGE_WORDS = set("p pp page pages s str strona strony с стр страница л лист f ff fol folio k karta арк bl blatt seite image frame".split())
CLAIM_TAG_RE = re.compile(rf"[\[(]\s{{0,3}}{MARKED_ID}\s{{0,3}}:\s{{0,3}}{GPS_GRADE}\s{{0,3}}[\])]", re.I)
# "am 15. März" and "1889 г." end no sentence.
SENTENCE_END_RE = re.compile(r"(?:(?<=[^\W\d_]{3})|(?<=[0-9]{4})|(?<=[)\]]))[.!?][\"'”»)]{0,2}\s{1,3}(?=[^\W\d_a-zа-яёіїєґąćęłńóśźżäöü])")
ARROW_RE = re.compile("→|->")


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
    searches: Iterable[dict[str, str]] = (), arrows: bool = False,
) -> tuple[list[str], list[str]]:
    """Compare dates, people, artifacts and search results in the tables of a Markdown report with the registers, and list empty rows and labels.

    Also compare the date of a sentence with one claim tag, and the grade of a range of claims. With `arrows`, compare the people of cells such as "Jan → Ada".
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
        return [f"{item} ({status or 'blank'})" for _, item in inside if (status := {**link_by_id.get(item, {}), **claim_by_id.get(item, {})}.get("status", "")).casefold() != grade]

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
        if not cell or not ID_LABEL_RE.search(columns[0]) or OTHER_PERSON_RE.search(columns[0]) or not NAME_LABEL_RE.fullmatch(columns[1]):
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
            warnings.append(f"{name}:{number}: {fault}")

    def compare_sentences(paragraph: list[tuple[int, str]]) -> None:
        """Compare the date of a sentence that ends with one claim tag with the event of this claim."""
        text = " ".join(line for _, line in paragraph)
        tags = list(CLAIM_TAG_RE.finditer(text)) if FOUR_DIGITS_RE.search(text) else []
        if not tags:
            return
        ends = [match.end() for match in SENTENCE_END_RE.finditer(text)]
        starts = [0, *accumulate(len(line) + 1 for _, line in paragraph)]
        parts = Counter(bisect_right(ends, tag.start()) for tag in tags)
        for tag in tags:
            part = bisect_right(ends, tag.start())
            cited = ids(tag[0], claim_by_id)
            start = ends[part - 1] if part else 0
            if parts[part] > 1 or len(cited) != 1 or re.search(r"[^\W_]", text[tag.end():ends[part] if part < len(ends) else len(text)]):
                continue
            subjects = set(split_ids(claim_by_id[cited[0]].get("subject_person_ids", "")))
            found = [row for row in events_of(cited[0]) if event_kind(row.get("event_type", ""))[0] in {"birth", "death", "marriage", "wedding"}]
            if len(found) != 1 or subjects and subjects.isdisjoint(split_ids(found[0].get("person_ids", ""))):
                continue
            if day := day_beside_event(text[start:tag.start()], found[0]):
                number = paragraph[bisect_right(starts, tag.start()) - 1][0]
                warnings.append(f"{name}:{number}: the sentence for {cited[0]} gives {day}, but {found[0].get('event_id') or 'its event'} in event-register.csv has "
                                f"{found[0]['date_sorted']}. Check which date the record gives, and correct the other one.")

    def events_of(cid: str) -> list[dict[str, str]]:
        nonlocal by_claim
        if by_claim is None:
            by_claim = {}
            for row in events:
                if row.get("status", "").casefold() not in {"disproven", "contradicted"}:
                    for linked in split_ids(row.get("claim_ids", "")):
                        by_claim.setdefault(linked, []).append(row)
        return by_claim.get(cid, [])

    def compare_chronology(cells: list[str], columns: tuple[str, ...]) -> None:
        person_at = [i for i in places(PERSON_LABEL_RE.search, columns) if i not in places(OTHER_PERSON_RE.search, columns)]
        date_at = next(iter(places(NORMAL_DATE_RE.fullmatch, columns)), None)
        if len(person_at) != 1 or person_at[0] == 0 or date_at is None:
            return
        whole = " | ".join(cells)
        cited, people = ids(whole, claim_by_id), ids(cells[person_at[0]], person_by_id)
        if len(cited) != 1 or not people or len(ids(whole, person_by_id)) != len(people) or KIN_WORD_RE.search(MARRIAGE_CELL_RE.sub("", whole)):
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
        kind = VITAL_WORDS.get(kind) or RITE_WORDS.get(kind) or kind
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
                and not is_loose(event.get("date_as_written", "")) and not ABOUT_RE.match(group_key(event.get("date_as_written", "")))):
            warnings.append(f"{name}:{number}: the row for {cid} gives {day}, but {event.get('event_id') or 'its event'} in event-register.csv has {there}. "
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
            if ranges and not any(old_levels.values()):
                compare_range(stripped)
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
            elif len(cells) > 1 and not any(cells):
                empty.append(f"line {number}")
            elif header and len(cells) == len(header):
                before = len(warnings)
                if dated:
                    compare_chronology(cells, header)
                    if len(warnings) == before:
                        compare_written(cells, header)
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
            continue
        header = None
        if not prose or prose[-1][0] != number - 1 or re.match(r"[-*+]\s|\d{1,3}[.)]\s", stripped):
            prose = []
            paragraphs.append(prose)
        prose.append((number, stripped))
        if stripped[0] in "*-+" and "**" in stripped[:6] and BARE_LABEL_RE.fullmatch(stripped):
            label = number, level
        if section and (support := SUPPORT_LINE_RE.match(stripped)):
            compare_records(section, support[1])
            listing = True
        elif listing and re.match(r"[-*+]\s|\d{1,3}[.)]\s", stripped) and "**" not in stripped[:6]:
            compare_records(section, stripped)
        else:
            listing = False
    if label:
        empty.append(f"line {label[0]}")
    if events:
        for paragraph in paragraphs:
            compare_sentences(paragraph)
    return warnings, [f"{name}: {len(empty)} empty template {'part' if len(empty) == 1 else 'parts'}: {first_five(empty)}. "
                      "Fill the table row or the label, or remove it."] if empty else []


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


def audit_case(case_dir: Path, report: Path | None = None) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    notes: list[str] = []
    data: dict[str, list[dict[str, str]]] = {}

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
        errors.extend(file_errors)
        warnings.extend(sheet_errors(filename, rows))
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

    unsure = set()
    for row in persons:
        known = group_key(row.get("living_status", ""))
        if (known in PLACEHOLDERS or NO_DATA_RE.match(known)) and possibly_living(row):
            unsure.add(row.get("person_id", ""))
        if not (known.startswith("living") or known == "deceased" or known in PLACEHOLDERS or NO_DATA_RE.match(known)):
            warnings.append(f"{row.get('person_id') or '<no ID>'}: living_status holds a value that the audit does not know. "
                            "Write living, deceased or unknown.")
        if conflict := living_conflict(row):
            warnings.append(f"{row.get('person_id') or '<no ID>'}: living_status is living, but {conflict}. "
                            "Review both fields and whether the date belongs to a namesake.")
        if conflict := estimate_conflict(row):
            warnings.append(f"{row.get('person_id') or '<no ID>'}: {conflict}. "
                            "Review both fields and whether one date belongs to a namesake.")
        for aid in split_ids(row.get("source_artifact_ids", "")):
            if aid not in artifact_by_id:
                errors.append(f"{row.get('person_id') or '<no ID>'}: unknown source_artifact_ids entry {one_line(aid, artifact_by_id)}")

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
            elif REJECTED_RE.match(candidate):
                excluded.add(pid)
            elif MERGE_WORD_RE.match(candidate) and not DENIAL_RE.search(candidate) and (
                    other := next((word for word in re.findall(r"[\w-]+", candidate) if word in person_ids and word != pid), "")):
                notes.append(f"{pid}: candidate_status names {other}, but the audit does not read these words. "
                             f"If {pid} left the tree, write merged into {other}, duplicate of {other}, or rejected: REASON.")
    # "Merged with P-0002" can also stand in the row of the person who stays.
    for pid in sorted(mutual):
        if (other := merged.get(pid)) and merged.get(other) == pid:
            del merged[pid]
            if other in mutual:
                del merged[other]
                notes.append(f"{pid} and {other}: the two rows name each other in candidate_status. Write merged into ID only in the row that left the tree.")

    def about_others(pid: str, records: Iterable[str]) -> bool:
        """Say whether each record names people, but not this person."""
        named = [split_ids(artifact_by_id.get(aid, {}).get("person_ids", "")) for aid in records]
        return bool(named) and all(people and pid not in people for people in named)

    def stays(pid: str) -> str:
        if pid not in merged:
            return pid
        for _ in range(9):
            pid = merged.get(pid, pid)
        return pid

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
    not_compared: list[str] = []
    warnings.extend(file_warnings(artifact_by_id, case_dir, notes, not_compared))

    person_by_id = {r["person_id"]: r for r in persons if r.get("person_id")}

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
        for g in unbacked_declared_groups(
            row.get("supporting_independence_groups", ""), groups, referenced, malformed_groups
        ):
            errors.append(
                f"{cid}: declared independence_group {g!r} is not backed by any cited artifact_ids"
            )

        stray = unknown_cited(row, "claim_text", "rationale", "next_action")
        if status in CORROBORATED_STATUSES:
            if len(groups) < 2:
                warnings.append(
                    f"{cid}: status {status_raw!r} has fewer than 2 independent chains (found {len(groups)})"
                    + chain_note(referenced, artifact_by_id)
                )
            if group_key(row.get("rationale", "")) in PLACEHOLDERS:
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
        if (status in DIRECT_REQUIRED_STATUSES and not has_direct_provenanced_record(referenced, artifact_by_id)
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
    warnings.extend(relationship_warnings(relationships, person_ids))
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
        rests_on_weak = status in CORROBORATED_STATUSES
        only_weak = rests_on_weak or status in SINGLE_CHAIN_STATUSES
        rationale, pair = row.get("rationale", ""), {row.get("person_a_id", ""), row.get("person_b_id", "")}
        warnings.extend(other_people_warning(rid, pair, split_ids(row.get("claim_ids", "")), claim_by_id, person_ids, merged, rationale, labels=labels) or (
            [] if status in {"disproven", "contradicted"} else other_pair_warning(rid, row, claim_by_id, pairs, person_by_id, stays)))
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
        for g in unbacked_declared_groups(
            row.get("independence_groups", ""), groups, backing_ids, malformed_groups
        ):
            errors.append(
                f"{rid}: declared independence_group {g!r} is not backed by any supporting artifact"
            )
        if status in CORROBORATED_STATUSES:
            if len(groups) < 2:
                warnings.append(
                    f"{rid}: status {status_raw!r} has fewer than 2 independent chains (found {len(groups)})"
                    + chain_note(backing_ids, artifact_by_id)
                )
            if group_key(row.get("rationale", "")) in PLACEHOLDERS:
                warnings.append(f"{rid}: status {status_raw!r} missing rationale")
            if unnamed := unsettled(rationale, linked, sorted(contra_ids)):
                warnings.append(
                    f"{rid}: status {status_raw!r} lists contradicting artifacts; verify conflict resolution. "
                    f"{open_or_unnamed(rationale, unnamed, 'rationale', 'link')}."
                )
        if (status in DIRECT_REQUIRED_STATUSES and not has_direct_provenanced_record(backing_ids, artifact_by_id)
                and not argued_indirectly([row.get("rationale", ""), *linked], backing_ids, artifact_by_id)):
            warnings.append(
                f"{rid}: status {status_raw!r} has no direct original/image/official-extract record with provenance & locator"
                + no_direct_note(backing_ids, artifact_by_id)
            )

    optional: dict[str, list[dict[str, str]]] = {}
    for filename, required in OPTIONAL_COLUMNS.items():
        optional[filename] = []
        if (case_dir / filename).is_file():
            rows, file_errors = read_csv(case_dir / filename, required)
            errors.extend(file_errors)
            warnings.extend(sheet_errors(filename, rows))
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
                     [r["person_id"] for r in persons if r.get("person_id") and possibly_living(r) == "living"],
                     unsure, merged, several, notes, labels, records_about, questioned, fallen),
    ):
        errors.extend(found_errors)
        warnings.extend(found_warnings)
    for (status_raw, weak), rows_of_claim in fallen.items():
        many = len(rows_of_claim) > 1
        warnings.append(f"{first_five(rows_of_claim) if len(rows_of_claim) > 5 else ' and '.join(filter(None, (', '.join(rows_of_claim[:-1]), rows_of_claim[-1])))}: "
                        f"status {status_raw} rests on the same artifacts as {weak}. "
                        f"Review the grades, or name the claim in rationale or notes and say why the {'rows' if many else 'row'} still hold{'' if many else 's'}.")
    warnings.extend(birth_estimate_warnings(persons, events))
    notes.extend(entered_twice(persons, merged.keys() | excluded))
    notes.extend(deaths_without_record(persons, events, claims))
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
    html_checked: str | None = None
    unknown_in_html: list[str] = []
    open_items: list[str] = []
    named_people: set[str] = set()
    maybe_living = [r for r in persons if r.get("person_id") and possibly_living(r)]
    if nameless := [r["person_id"] for r in maybe_living if possibly_living(r) == "living" and not any(map(full_name, written_names(r)))]:
        notes.append(f"{first_five(nameless)}: living, but without a full name that a search of the report can use. "
                     "Write the name in preferred_label, or check the report by hand.")
    status_map = {cid: r.get("status", "") for cid, r in claim_by_id.items() if cid not in ambiguous}
    for r in relationships:
        if r.get("relationship_id") and r["relationship_id"] not in ambiguous:
            status_map[r["relationship_id"]] = r.get("status", "")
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
            errors.append(f"{report_path.name}: invalid UTF-8. Check the encoding before auditing the report.")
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
            report_checked = report_path.name
            row_warnings, row_notes = report_rows(
                report_path.name, report_text, row_claims, row_links, events, artifact_by_id, person_by_id, merged, stays, row_searches)
            warnings.extend(row_warnings)
            notes.extend(row_notes)
            named = named_ids(report_text, [*status_map, *person_ids])
            open_items = open_items_beside(named)
            if named & merged.keys():
                lines = report_text.splitlines()
                notes.extend(merged_in_report(report_path.name, lines, list(range(1, len(lines) + 1)), merged))
            named_people = named & person_ids | named_labels(f"{report_text}\n\n{link_names(report_text)}", maybe_living)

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
            named = named_ids(page_text, [*status_map, *person_ids])
            if named & merged.keys():
                notes.extend(merged_in_report(html_path.name, page.lines, page.numbers, merged))
            named_people |= named & person_ids | named_labels("\n\n".join(page.lines + page.labels), maybe_living)
            graded = graded_words(page_text)
            for cited, number in unknown_ids(page_text, known_ids, search_prefix):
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
            if html_checked:
                tables, places_in_page = page.markdown()
                row_warnings, _ = report_rows(
                    html_path.name, tables, row_claims, row_links, events, artifact_by_id, person_by_id, merged, stays, row_searches, arrows=True)
                start = f"{html_path.name}:"
                for text in row_warnings:
                    at, _, rest = text.removeprefix(start).partition(":")
                    warnings.append(f"{start}{places_in_page[int(at) - 1]}:{rest}")

    other_reports = [] if report else sorted(
        p.name for pattern in ("*.md", "*.html") for p in case_dir.glob(pattern)
        if "report" in p.name.casefold() and p.name.casefold() not in {"final-report.md", "report.html"} and p.is_file())
    unlinked_artifacts: list[str] | None = None
    unread: list[str] = []
    unfinished: dict[str, list[str]] = {"blocked": [], "partial": []}
    if search_log.is_file():
        errors.extend(search_errors)
        duplicates = duplicate_ids(search_rows, "search_id")
        if duplicates:
            errors.append(f"Duplicate search IDs: {', '.join(duplicates)}")
        searched_aids: set[str] = set()
        slips: dict[str, list[str]] = {}
        open_searches: dict[tuple[str, ...], list[tuple[str, str, str]]] = {}
        finished: set[tuple[str, str]] = set()
        undated: list[str] = []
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
                    f"{row.get('search_id') or '<no ID>'}: result_status=found with empty artifact_ids"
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
    summary: dict = {
        "claims_by_status": count_grades(claims),
        "relationships_by_status": count_grades(relationships),
        "report_markers": report_markers,
        "report_checked": report_checked,
        "open_items_not_in_report": open_items,
        "html_report_checked": html_checked,
        "unknown_ids_in_html_report": unknown_in_html,
        "other_reports": other_reports,
        "notes": notes,
        "files_outside_case": outside,
        "hashes_not_compared": not_compared,
        "files_without_register_row": left,
        "files_in_scan_log": logged,
        "files_logged_but_not_read": logged_unread,
        "people_to_review_in_report": [
            f"{r['person_id']} ({living})" for r in persons
            if r.get("person_id") in named_people and (living := possibly_living(r))
        ],
        "uncited_leads_without_group": waiting,
        "unfinished_searches": unfinished,
        "unread_search_results": unread,
        "events_with_several_people": several,
        "claims_with_blank_fields": blank_claims,
        "search_log_checked": search_log.name if search_log.is_file() else None,
    }
    if unlinked_artifacts is not None:
        summary["artifacts_without_search_rows"] = unlinked_artifacts
        summary["rejected_artifacts_without_search_rows"] = [
            aid for aid in unlinked_artifacts if REJECTED_RE.match(artifact_by_id[aid].get("status", ""))]

    return {
        "case_dir": str(case_dir),
        "counts": {
            "persons": len(persons),
            "artifacts": len(artifacts),
            "claims": len(claims),
            "relationships": len(relationships),
            "searches": len(search_rows),
            "regions": len(regions),
            "events": len(events),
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


def is_earlier(timestamp: str, other: str) -> bool | None:
    """Say whether the first timestamp lies on an earlier day. Return None if the date forms leave it open. A blank one is not earlier."""
    if not timestamp or not other or timestamp == other:
        return False
    answers = {day < since for day in search_days(timestamp) for since in search_days(other)}
    return answers.pop() if len(answers) == 1 else None


def case_folder(value: str) -> Path:
    # Path("") is the current folder, so an unset $CASE would work there.
    if not value.strip():
        raise argparse.ArgumentTypeError("The case folder is blank. Set the path, such as ~/family-cases/my-case. "
                                         "Use . for the current folder.")
    return Path(value)


def main(argv: list[str] | None = None) -> int:
    # Escape letters that a legacy console cannot print.
    if hasattr(sys.stdout, "reconfigure") and sys.stdout.errors == "strict":
        sys.stdout.reconfigure(errors="backslashreplace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--case-dir", required=True, type=case_folder, help="Path to the case directory")
    ap.add_argument("--init", action="store_true", help="Scaffold empty CSV registers, case-intake.yaml, and research-state.md")
    ap.add_argument("--research-question", default="", help="Initial research question (used with --init; an existing case-intake.yaml stays as it is)")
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
        if result["summary"]["report_checked"]:
            print(f"Report checked: {result['summary']['report_checked']}")
        elif report and result["summary"]["html_report_checked"]:
            pass
        elif report and not any(e.startswith(f"{report.name}: ") for e in result["errors"] + result["warnings"]):
            print(f"Report checked: {report.name} (names only, because it holds no claim or relationship ID of this case)")
        elif report or (case_dir / "final-report.md").is_file():
            print(f"Report check: no report was checked. The audit could not read {report.name if report else 'final-report.md'}. "
                  "See Errors" + (" and Warnings." if report else "."))
        elif not result["summary"]["html_report_checked"]:
            others = result["summary"]["other_reports"]
            print("Report check: no report was checked. The audit reads final-report.md in the case folder, "
                  "and report.html if it names claim or relationship IDs."
                  + (f" Found {', '.join(others)}. Give the current one that name." if others else ""))
        if result["summary"]["html_report_checked"]:
            print(f"Report checked: {result['summary']['html_report_checked']} (the grades, dates, people and artifacts beside register IDs)")
        if (result["summary"]["report_checked"] or result["summary"]["html_report_checked"]) and (others := result["summary"]["other_reports"]):
            print(f"Other report files that the audit did not check: {', '.join(others)}. Check one with --report FILE.")
        if unknown := result["summary"]["unknown_ids_in_html_report"]:
            print(f"{report.name if report else 'report.html'} names IDs that the registers do not hold: {', '.join(unknown)}. "
                  "Correct them, unless they are archive numbers.")
        if people := result["summary"]["people_to_review_in_report"]:
            print("People whom the report names and the register does not mark deceased: " + ", ".join(people)
                  + ". Review their privacy before you share the report.")
        if open_items := result["summary"]["open_items_not_in_report"]:
            shown = "the report" if result["summary"]["report_checked"] else result["summary"]["html_report_checked"]
            print(f"Unresolved or disproven items that {shown} does not name: " + ", ".join(open_items)
                  + ". Add them, or say in the report what you left out.")
        markers = result["summary"].get("report_markers")
        if markers:
            print("Report uncertainty markers: " + ", ".join(f"[{k}]={v}" for k, v in sorted(markers.items())))
        rejected = set(result["summary"].get("rejected_artifacts_without_search_rows", ()))
        unlinked = [aid for aid in result["summary"].get("artifacts_without_search_rows", ()) if aid not in rejected]
        if unlinked:
            print(f"Artifacts without search-log link (may include user-supplied items): {len(unlinked)} ({first_five(unlinked)})")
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
        if unfinished := [f"{outcome}: {', '.join(ids)}" for outcome, ids in result["summary"]["unfinished_searches"].items() if ids]:
            print(f"Unfinished searches: {'; '.join(unfinished)}. They do not show that a record is missing.")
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
            print("No errors or warnings found.")

    if result["errors"] or (args.strict and result["warnings"]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
