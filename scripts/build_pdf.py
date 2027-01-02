#!/usr/bin/env python3
"""Export a static standalone HTML genealogy report to PDF via headless Chrome/Chromium/Edge.

Stdlib only (optional `pypdfium2` for --png-dir visual page inspection).
Security & quality checks run before printing:
  - Rejects active HTML tags (<script>, <iframe>, <form>, <link>, etc.) and event handlers (on*)
  - Rejects unfilled <placeholder> tags in visible text or attributes, and square prompts such as [Status] in the text
  - Checks internal links, duplicate IDs and family card statuses against linked evidence rows
  - Rejects a file without HTML content, an empty <title>, and a comment or <style> without an end
  - Checks citation numbers against the source list and their spoken labels, and grade labels against
    their colors, and rejects a number that two sources of one list share
  - Rejects remote image URLs (only local files or data:image/ URIs allowed), also in styles and backgrounds
  - Verifies that local images and linked files exist, and that browsers can show the images
  - Rejects a JPEG or PNG image that lost its end during download
  - Gives review notes, which do not stop the export: a plain number such as [7] or a range such as [5-7] beyond the source
    list, HTML comments, file paths that work on one computer only, escaped prompts, grade tags
    without a color, links that lead nowhere, links to private case files, DNA files or a family tree
    file, links to interviews and recordings, web links that may hold a login or key or that share a cloud folder, email addresses, phone numbers, also those that only a name or "write to" shows, home addresses with a postal code, hidden text, files outside
    the report folder, a missing or wrong character encoding, listed sources that the text never
    cites, linked scans that are no images, linked documents that are empty, cut off or a web page, links to folders, working marks such as TODO, a source
    number in two lists, damaged letters such as Ã³ for ó, two source entries with the same text, a Proven or Probable kinship
    row without a citation, two family cards that open one evidence row, life years that run backwards, a denied or translated
    grade in the wrong color, the path of a home folder, identity numbers and DNA kit numbers, a family card with a recent
    year and no death, a source entry without text, repeated Ibid. entries, two grades for one pair of relatives, a card
    whose name is not in its evidence row, a solid tree line to a relative who is only Possible, a parent born after the
    child, a life of more than 110 years, days in the chronology that do not exist or lie in the future, a misspelled
    grade in a colored tag, Markdown marks such as ** and [[...]] in the text, photos that hold a GPS position or names of
    people, links to a shared AI chat, citation marks that an AI chat left, a full birth date of the last 110 years
    without a death, also in a table, life years in brackets that run backwards, two birth years or two death years of one person, and with --check-only a PDF or a family copy
    older than the report, or a PDF older than the family copy
  - With --check-only lists the files to send with the report, and gives the total size with the report from 1 MB on
  - With --family-copy writes a second file beside the report, such as report-family.html, without email addresses, phone,
    identity and kit numbers, home folders, links that hold a login, links to the full report and HTML comments. It never
    changes the report. It replaces an earlier copy only if this script wrote it and nobody changed it. It puts JPEG, PNG and WebP pictures inside the copy, without their metadata.
    It names the lines of what it hid and the files to send, notes recent births, birthdays, present ages and people who
    live somewhere now without a death, and named people who told or sent something in the last 30 years. It also names the
    lines with the people whom family_tree.py would hide as possibly living, if one GEDCOM file lies beside the report or --gedcom names it. It counts the notes
    that you still have to review, and --check-only and the export to PDF give the same notes for the copy. It cannot find all private details:
    read the copy yourself for phone numbers, home addresses, names of living people and pictures
  - Stops with exit code 2 at a file that is not UTF-8 text
  - Enforces strict Content-Security-Policy and disables browser networking
  - Uses atomic staging so a failed render never clobbers an existing PDF
  - Keeps a complete PDF when the browser does not close, and prints closed <details> sections open
  - Refuses to replace a PDF that another program made
  - Leaves links to local files out of the PDF, because they show your folder names and work on one
    computer only
  - Prints a page of family_tree.py or ancestor_fan.py too, in the size of its sheet and without the checks for reports

Usage:
  python3 scripts/build_pdf.py --html case/report.html --check-only
  python3 scripts/build_pdf.py --html case/report.html --out case/report.pdf
  python3 scripts/build_pdf.py --html case/report.html --family-copy
  python3 scripts/build_pdf.py --html case/report.html --family-copy --gedcom case/family.ged
  python3 scripts/build_pdf.py --html case/family-tree.html
"""
from __future__ import annotations

import argparse
import base64
import bisect
import contextlib
import difflib
import hashlib
import html
import html.parser
import io
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unicodedata
import zlib
from collections import Counter
from functools import lru_cache
from itertools import islice
from pathlib import Path
from typing import BinaryIO, Callable, Iterator
from urllib.parse import SplitResult, quote, unquote, unquote_to_bytes, urlsplit
from urllib.request import url2pathname

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gedcom_check import (  # noqa: E402
    _NO_PHONE, _PHONE_FILLER, _PHONE_GAP, BORN_AFTER_RE, BORN_RE, DIED_AFTER_RE, EMAIL_RE, EMPTY_URL_FIELD_RE, IDENTITY_RE, KIN_WORDS, PERIODICAL_RE, PHONE_RE, URL_RE, _clean_url,
)
from hash_artifact import RECORDING_SUFFIXES, detect_kind, missing_end  # noqa: E402

PLACEHOLDER_RE = re.compile(r"<[^<>\n]+>")
# Text such as Aged &lt;5 is no prompt. A character that no text uses stands in for each escaped bracket.
ESCAPED = "\ufdd0"
ESCAPED_LT_RE = re.compile(r"&(?:lt|LT|#0*60|#[xX]0*3[cC]);")
ESCAPED_PROMPT_RE = re.compile(ESCAPED + r"([^<>" + ESCAPED + r"]{1,200})>")
TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "report.template.html"
BROWSER_SECONDS = 180
STABLE_SECONDS = 1.0
STOP_SECONDS = 5.0
MEGABYTE = 1 << 20

CHROME_NAMES = [
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
    "chrome", "msedge", "microsoft-edge",
]
CHROME_PATHS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]

STATIC_TAGS = set(
    "html head body title meta style a abbr address area article aside b bdi bdo "
    "blockquote br caption cite code col colgroup data dd del details dfn div dl dt "
    "em figcaption figure footer h1 h2 h3 h4 h5 h6 header hgroup hr i img ins kbd "
    "li main map mark menu nav ol p pre q rp rt ruby s samp section small span "
    "strong sub summary sup table tbody td th thead time tr u ul var wbr".split()
)
ACTIVE_TAGS = {
    "script", "iframe", "frame", "frameset", "object", "embed", "applet",
    "portal", "fencedframe", "form", "input", "button", "select", "textarea",
    "base", "link",
}
# A valueless attribute outside this list is a word from a template prompt such as <Caption ...>.
BARE_ATTRS = set(
    "alt autofocus compact contenteditable download hidden inert ismap itemscope "
    "noshade nowrap open popover reversed spellcheck translate".split()
)
GRADE_CLASSES = {
    "proven": "ok", "probable": "ok", "possible": "maybe", "unresolved": "no", "disproven": "no",
}
# Words near a grade that are no misspelling: another word, a name, or the grade in another language.
NOT_MISSPELLED = set(
    "probate problem parable potable proben proeven provan provence provencal provenz provenza provender provident "
    "provable probabel probabil probabila probabili probables probabla possibel possibili possibles posibil posibles prouve".split()
)
# The end of a grade word: a bracket or a stop follows. In "Possible father" the word may be no grade.
GRADE_END_RE = re.compile(r"\W*[^\W\d_]+(?:$|\s*[^\w\s'’-]|\s+-)")
# The five grades in other languages, as whole labels.
TRANSLATED_GRADES_RE = re.compile(
    r"(?P<proven>udowodnion[yea]|dowiedzion[yea]|доказан[оаы]?|доведен[оаі]?|bewiesen|nachgewiesen|prouvée?|probad[oa]|provat[oa]|comprovad[oa]|bewezen|prokázán[oay]?|bevisad)"
    r"|(?P<probable>prawdopodobn[yea]|вероятн(?:о|ый|ая|ое)|[йі]мовірн(?:о|ий|а|е)|wahrscheinlich|probabile|provável|waarschijnlijk|pravděpodobn[ýáéě]|sannolik)"
    r"|(?P<possible>możliw[yea]|возможн(?:о|ый|ая|ое)|можлив(?:о|ий|а|е)|möglich|posible|possibile|possível|mogelijk|možn[ýáéě]|möjlig)"
    r"|(?P<unresolved>nierozstrzygnięt[yea]|niewyjaśnion[yea]|не реш[её]н[оаы]?|невыяснен[оаы]?|не вирішен[оаі]?|нез['’]ясован[оаі]?|ungeklärt|ungelöst|non résolue?|no resuelt[oa]"
    r"|irrisolt[oa]|non risolt[oa]|onopgelost)"
    r"|(?P<disproven>obalon[yea]|опровергнут[оаы]?|спростован[оаі]?|widerlegt|réfutée?|refutad[oa]|confutat[oa]|weerlegd|vyvrácen[oaéý]?)", re.IGNORECASE)
# Labels that deny or doubt a claim. Words such as Undisputed say the opposite.
DENIED_GRADE_RE = re.compile(
    r"\W*(?:not (?:yet )?(?:been )?(?:proven|proved|confirmed|verified|supported|established|certain|probable|likely|possible)"
    r"|un(?:proven|proved|confirmed|verified|supported|likely|certain)|refuted|disproved|improbable|impossible|(?P<open>hypothes[ie]s|hypothetical)"
    r"|nie ?(?:udowodnion|potwierdzon|dowiedzion)[yea]|не ?(?:доказан[оаы]?|доведен[оаі]?|подтвержд[её]н[оаы]?|підтверджен(?:[оаі]|ий)?)|(?:nicht |un)(?:bewiesen|bestätigt|belegt)"
    r"|nicht nachgewiesen|non (?:prouvée?|provat[oa]|confirmée?|confermat[oa])|no (?:probad|confirmad)[oa]|não (?:comprovad|provad|confirmad)[oa]"
    r"|(?:niet |on)(?:bewezen|bevestigd)|neprokázán[oaýáéy]?|nepotvrzen[oaýáéy]?|(?:(?:ej|inte) |o)(?:bevisad|bekräftad))\b", re.IGNORECASE)
YEAR_RE = re.compile(r"(?<![0-9])[0-9]{4}(?![0-9])")
# A dash or a death sign between two years. The dashes of 1879-03-01 belong to the date.
LIFE_SPAN_RE = re.compile(r"[-\u2010-\u2015\u2212†✝]|\b(?:died|d\.|zm\.|gest\.|ум\.)", re.IGNORECASE)
# No known person lived much longer than this many years.
LONG_LIFE = 110
STILLBORN_RE = re.compile(r"still-?born|totgebor|totgeburt|martwo ?urodz|мертворожд|мертвонародж", re.IGNORECASE)
# "zm. brak danych" and "not dead" confirm no death.
MORE_DEATHS = (r"(?<![^\W_])(?:ver)?starb(?![^\W_])|(?<![^\W_])(?:morreu|faleceu|falecid[oa]|falleció|mourut|morì|decedut[oa]|avled|umarł[ao]?|poległ[ao]?|perished|passed away|buried|pochowan[aoy]"
               r"|скончал(?:ся|ась)|похоронен[ао]?|похован(?:ий|а)|убит[ао]?|расстрелян[ао]?|begraben)(?![^\W_])")
UNKNOWN_DEATH_RE = re.compile(
    r"(?<![^\W_])(?:not|never|no|unknown|unsure|if|whether|presumed|possibly|perhaps|maybe|probably|nie|czy|nieznan\w{1,3}|prawdopodobnie|не|ли|неизвестно|возможно|вероятно|чи|невідомо|можливо"
    rf"|nicht|nie|ob|unbekannt|vermutlich|vielleicht|niet|non|pas|jamais|nunca)(?![^\W_])[^\d.;,()]{{0,25}}?(?:{DIED_AFTER_RE.pattern})"
    rf"|(?<![^\W_])(?:não|nunca|jamais|not|never|nicht|nie|не)\s(?:(?:foi|fue|was|wurde|została?|был[аи]?)\s)?(?:{MORE_DEATHS})"
    rf"|(?:{DIED_AFTER_RE.pattern}|{MORE_DEATHS})\W{{0,4}}(?:(?:date|data|дата|datum)(?![^\W_])\W{{0,3}})?(?:\?|(?:no (?:data|date|record|information)|not (?:yet )?(?:known|found|recorded)|unknown|n/a"
    r"|brak|nieznan\w{1,3}|nie (?:wiadomo|ustalono|znan\w{1,3})|нет (?:данных|сведений)|неизвест\w{1,4}|не (?:известно|установлен\w{0,2}|відомо|встановлен\w{0,2})|немає (?:даних|відомостей)|невідом\w{1,3}"
    r"|unbekannt|nicht bekannt|keine (?:angaben?|daten)|onbekend|inconnue?|desconocid[oa]|desconhecid[oa]|ignorad[oa]|sconosciut[oa]|(?:ainda )?não (?:encontrad|localizad|conhecid|registad|registrad)[oa]|por (?:localizar|encontrar|apurar)|sem (?:data|registo|registro))(?![^\W_]))", re.IGNORECASE)
# The words that can stand before a year of birth. After "before", "<" or "m." the year is no birth year.
BIRTH_BEFORE_RE = re.compile(
    r"[\s.,(*~≈]{0,4}(?:(?:b|born|ca?|circa|abt|about|ok|około|um|ur|urodz\w{0,5}|geb|geboren|р|род\w{0,5}|нар\w{0,7}|ок|около|n[ée]e?|nat[oa]|nacid[oa]|nar|född)(?![^\W_])[\s.,(*~≈]{0,4}){0,3}"
    r"(?:[0-9]{1,2}[\s./-]{1,2}(?:[0-9]{1,2}[./-]|[^\W\d_]{3,12}[\s.,]{1,2}))?", re.IGNORECASE)
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
MONTH = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?![^\W_])\.?")
WRITTEN_DAY_RE = re.compile(rf"(?<![\w/.-])([0-9]{{1,2}})(?:st|nd|rd|th)?\s{{1,3}}{MONTH},?\s{{0,3}}([0-9]{{4}})(?![\w/-])", re.IGNORECASE)
# A full date with a year from 1900, such as 3 May 1991, May 3, 1991, 3.05.1991, 3 V 1991 and 1991-05-03.
MONTH_START = (r"(?:jan|ene|gen|sty|led|feb|fev|fév|lut|úno|mar|mär|mrt|bře|apr|abr|avr|kwi|dub|ma[ijy]|mag|mei|kvě|jun|jui|giu|cze|čer|jul|lug|lip|aug|ago|aoû|sie|srp|sep|set|wrz|zář"
               r"|oct|okt|out|ott|paź|říj|nov|lis|dec|déc|dez|dic|gru|pro|янв|фев|мар|апр|ма[йя]|июн|июл|авг|сен|окт|ноя|дек|січ|лют|бер|кві|тра|чер|лип|сер|вер|жов|лис|гру)[^\W\d_]{0,9}\.?")
FULL_DATE_RE = re.compile(
    rf"(?<![\w./-])(?:[0-9]{{1,2}}(?:st|nd|rd|th|\.|º|-?го)?\s{{0,3}}(?:(?:de|of)\s)?(?:{MONTH_START}|[IVX]{{1,4}}\b\.?),?\s{{0,3}}(?:(?:de|del|of)\s)?((?:19|20)[0-9]{{2}})"
    rf"|{MONTH_START}\s[0-9]{{1,2}}(?:st|nd|rd|th)?,?\s((?:19|20)[0-9]{{2}})|[0-9]{{1,2}}([./-])\s?[0-9]{{1,2}}\3\s?((?:19|20)[0-9]{{2}})|((?:19|20)[0-9]{{2}})-[0-9]{{2}}-[0-9]{{2}})(?![\w/-])", re.IGNORECASE)
NO_MONTH_RE = re.compile(rf"(?!{MONTH_START}|[IVX]{{1,4}}\Z|(?:de|del|of|st|nd|rd|th)\Z)", re.IGNORECASE)
# The end of a life after the date of the birth: "3 May 1920 - 4 June 1980".
LIFE_END_RE = re.compile(
    r"(?:\s(?:r|г|р)\.)?\s?[-\u2010-\u2015\u2212]\s?(?:(?:19|20)[0-9]{2}(?![0-9])|" + FULL_DATE_RE.pattern.replace("(?<![\\w./-])", "") + r")(?!\s?\(?\?)", re.IGNORECASE)
# These words between "born" and a date give the date to another event, such as a marriage or the visit to a web page.
OTHER_EVENT_RE = re.compile(
    r"[;!?\0]|[0-9]{4}|[^\W\d_]{3}\.\s+[^\W\d_]|(?<![^\W_])(?:marri|wed|bapti|christen|emigr|immigr|arriv|moved|regist|record|certif|issued|dated|access|view|check|consult|retriev|download|read\b|cop(?:y|ie)"
    r"|ślub|poślub|ożen|wysz|zawar|ochrz|chrzc|wyjech|wyemigr|przyby|zgłosz|wydan|dostęp|odczyt|spisan|(?:об)?венч|брак|женил|вышла|крещ|крест|уехал|эмигр|приех|выдан|обращ|просмотр|запис|одруж|хрещ|виїха|перегля|дата об"
    r"|heirat|verheirat|getraut|getauft|tauf|ausgewand|ausgestellt|abgeruf|zugriff|eingesehen|eingetrag|cas(?:ou|ad|ó)|batiz|bautiz|emigrou|registad|registrad|emitid|acess|acced|consultad|mari[ée]|baptis|épous|sposat)", re.IGNORECASE)
# "born in Millbrook and enlisted on" and "born in Millbrook, joined the army on" give the date to a later event, but "born in Millbrook, occupied Poland, on" does not.
LATER_EVENT_RE = re.compile(
    r"(?:,|(?<![^\W_])(?:and|then|i|oraz|und|dann|и|та|й|e|y|et))\s(?:(?:he|she|was|were|then|later|er|sie|wurde|został|została|он|она|был|была|він|вона|був|була|ele|ela|foi|él|ella|fue|il|elle|fut|se|s'est)\s){0,3}"
    r"(?:(?!raised|named|called|delivered)[a-z]{2,12}ed|left|went|began|took|swore|became|wstąpił|zaciągn|powołan|wcielon|zmobiliz|rozpocz|służył|призван|поступил|вступи|зачислен|мобилизован|служил|начал|мобілізован|зарахован|служив"
    r"|eingezogen|einberufen|eingerückt|trat|meldete|diente|begann|alist|ingres|incorpor|recrut|reclut|engagé|enrôlé|mobilisé)[^\W\d_]{0,6}(?:-se)?(?=\s(?:[^\W\dA-ZĄĆĘŁŃÓŚŹŻА-ЯЁІЇЄҐÀ-Þ_]|\Z))[^,;]{0,60}\Z")
# The words between a date and "born" in "am 3. Mai 1991 in Köln geboren" and "On 3 May 1991 Ewa Nowak was born".
BEFORE_BIRTH_YEAR_RE = re.compile(
    r"[\s,.:]{0,3}(?:się\s)?(?:(?:in|w|we|в|во|у|im|em|en|zu|à|a)\s(?-i:[^\W\da-zà-öø-ÿа-яёіїєґąćęłńśźżčěřšťůž_])[^\W\d_]{0,30}(?:[ -][^\W\d_]{1,30}){0,2}[\s,]{1,2})?"
    r"(?:(?:się|in|on|w|we|в|во|у|im|em|en|vers|am|um|the|year|roku|году|році|jahre?|año|ano|anno|about|around|abt|circa|ca?|before|after|since|between|ok|około|przed|po|około|около|ок|до|после|біля|близько|etwa|vor|nach|environ|avant|après|hacia|cerca|de|nel)"
    rf"(?![^\W_])[\s.]{{1,2}}){{0,4}}(?:[0-9]{{1,2}}[./]\s?|(?:{MONTH_START}|мае)[\s,]{{1,2}}(?:(?:de|del|of)\s)?)?\(?", re.IGNORECASE)
# "born in Lipowa, 1950 census" gives the year of a source.
SOURCE_AFTER_YEAR_RE = re.compile(r"\s(?:(?-i:[A-Z])[\w.]{0,20}\s){0,2}(?:census|edition|book|register|directory|map|atlas|photo(?:graph)?)(?![^\W_])", re.IGNORECASE)
DIGIT_RE = re.compile(r"[0-9]")
RECENT_YEAR_RE = re.compile(r"(?<![0-9])(?:19|20)[0-9]{2}(?![0-9])")
# "Year of birth: 1961", and "(1961– )" after a name.
LABELLED_BIRTH_YEAR_RE = re.compile(
    r"(?<![^\W_])(?:year of birth|birth ?year|rok urodzenia|geburtsjahr|год рождения|рік народження|année de naissance|año de nacimiento|ano de nascimento|dzimšanas gads)\s?:?\s?((?:19|20)[0-9]{2})(?![0-9])", re.IGNORECASE)
OPEN_LIFE_RE = re.compile(r"\(\s?((?:19|20)[0-9]{2})\s?[-\u2010-\u2015\u2212]\s?(?:\?|living|alive|żyj\w{1,4}|lebt|lebend\w{0,2}|жив\w{0,4}|vivante?|viv[aeo]|vivente|viviente|en vie)?\s?\)", re.IGNORECASE)
# "Rosa Lopes, 1950–" without brackets, and the same years alone in a cell.
BARE_LIFE_RE = re.compile(r"(?<=[\s,])((?:19|20)[0-9]{2})\s?[-\u2010-\u2015\u2212]\s?(?:\?|living|alive|present|today|hoje|hoy|heute|dziś)?(?=\s{0,3}(?:[,.;:!?)\0]|\Z))", re.IGNORECASE)
CHILD_WORDS = "children|sons|daughters|siblings|grandchildren|filh[oa]s|irmãos|net[oa]s|hij[oa]s|nietos|hermanos|enfants|petits-enfants|figli|kinder|geschwister|enkel|dzieci|rodzeństwo|wnuki|дети|внуки|діти|онуки"
CHILD_LIST_RE = re.compile(
    rf"(?<![^\W_])(?:{CHILD_WORDS})(?![^\W_])(?:[^.!?;:()\0]{{0,60}}:|(?=\s{{0,3}}\0)|(?:,|\s(?:were|are|foram|são|eran|son|sont|étaient|sind|waren|byli|były|to))?(?=\s[^\W\d_]{{2,30}}(?:\s[^\W\d_]{{2,30}}){{0,2}}\s?\((?:19|20)[0-9]{{2}}\)))", re.IGNORECASE)
CHILD_YEAR_RE = re.compile(r"(?<![^\W_])([^\W\d_]{2,30})\s?\(\s?((?:19|20)[0-9]{2})\s?\)")
# "Records of people born after 1920" and "The club was born in 1920" tell of no single person, and "ur. 1920, akt 5" without a name is a record.
NO_PERSON_BORN_RE = re.compile(
    r"(?<![^\W_])(?:people|persons|individuals|anyone|anybody|everyone|everybody|those|records|births|osób|osoby|osobach|ludzie?|лиц\w{0,2}|людей|люди|осіб|personen|personnes|personas|pessoas"
    r"|club|society|association|company|firm|band|orchestra|choir|team|newspaper|journal|magazine|city|town|village|idea|project|nation|republic|state|party|union|movement)"
    r"\s(?:(?:who|that|które|die)\s)?(?:(?:was|were|is|are)\s)?\Z", re.IGNORECASE)
ACT_AFTER_YEAR_RE = re.compile(r"(?:\s?(?:r|г|р)\.)?[,;]?\s(?:akt\w{0,2}|acts?|nr|no|entry|poz|sygn|акт|запис\w?|№)\.?\s?[0-9]", re.IGNORECASE)
# The column of a table with the births, and the one with the deaths.
BORN_COLUMN_RE = re.compile(
    r"(?:born|birth|year of birth|birth ?(?:year|date)|date of birth|data de nascimento|fecha de nacimiento|date de naissance|ur\.?|urodz\w{1,7}|(?:rok|data) urodzenia|geb\.?|geboren|geburt|geburts(?:jahr|datum)|род\.?|родил(?:ся|ась)|рождение|(?:год|дата) рождения"
    r"|нар\.?|народи(?:вся|лася)|народження|(?:рік|дата) народження|née?|naissance|nacid[oa]|nacimiento|nat[oa]|nascita|nascid[oa]|nascimento|dzim\w{0,7}|b\.|\*):?", re.IGNORECASE)
DEATH_COLUMN_RE = re.compile(
    r"(?:died|death|year of death|date of death|death date|buried|burial|data d[eo] (?:óbito|falecimento|morte)|fecha de (?:defunción|fallecimiento|muerte)|date (?:de|du) décès|zm\.?|zmarł[ay]?|zgon|śmierć|(?:rok|data) (?:zgonu|śmierci)|gest\.?|gestorben|tod|todes(?:jahr|datum)|ум\.?|умер(?:ла)?|смерть|(?:год|дата) смерти|пом\.?|помер(?:ла)?"
    r"|(?:рік|дата) смерті|décès|décédée?|mort[oea]?|fallecid[oa]|fallecimiento|defunción|muerte|falecid[oa]|falecimento|óbito|mir\w{0,5}|d\.|†):?", re.IGNORECASE)
YEAR_CELL_RE = re.compile(r"[^0-9\0]{0,40}((?:19|20)[0-9]{2})[^0-9\0]{0,10}")
DEATH_YEAR_RE = re.compile(r"(?<![^\W_])(?:year of death|death year|rok śmierci|rok zgonu|todesjahr|sterbejahr|год смерти|рік смерті|année de décès|año de (?:muerte|fallecimiento)|ano de (?:morte|falecimento)|nāves gads)(?![^\W_])", re.IGNORECASE)
BORN_AFTER_DATE_RE = re.compile(
    r"(?:\s(?:r\.|roku|г\.|года|р\.|року))?(?:[ \n](?:(?-i:[^\W\d_a-zà-öø-ÿа-яёіїєґąćęłńśźżčěřšťůž])[^\W\d_]{0,30}\.?|was|were|wurden?|ist|in|w|we|в|во|у|bei|zu|em|en|się|a|o))"
    r"{0,7}[ \n](?:born|geboren|urodził[ao]?|родил(?:ся|[ао]сь)|народи(?:вся|лася)|nasceu|nació|född|født|né|née)(?![^\W_])")
DEATH_WORDS_RE = re.compile(rf"{DIED_AFTER_RE.pattern}|{MORE_DEATHS}", re.IGNORECASE)
# More words for a death. They end the note about a bare year only.
OTHER_DEATHS_RE = re.compile(
    r"(?<![^\W_])(?:executed(?!\s(?:the|an?|his|her|this|their)\s)|murdered|drowned|shot dead|missing in action|lost at sea|fell in (?:action|battle)|k\.?i\.?a|m\.?i\.?a|rozstrzelan[aey]|zamordowan[aey]|stracon[aey]|zagin(?:ął|ęła)"
    r"|казн[её]н[аы]?|пропал[а]? без вести|зник(?:ла)? безвісти|розстрілян(?:ий|а)|страчен(?:ий|а)|hingerichtet|ermordet|erschossen|vermisst|fusillée?|disparue?|fusilad[oa]|asesinad[oa]|fuzilad[oa]|assassinad[oa]|fucilat[oa]|dispers[oa])(?![^\W_])", re.IGNORECASE)
YEAR_DEATHS_RE = re.compile(rf"{DEATH_WORDS_RE.pattern}|{OTHER_DEATHS_RE.pattern}", re.IGNORECASE)
# "nasceu em 1920 e foi sepultado em 1990". These words clear a birth only in `buried_after`.
BURIED_RE = re.compile(r"(?<![^\W_])(?:sepultad[oa]|enterrad[oa]|sepolt[oa]|inhumée?|enterrée?|beigesetzt|óbito)(?![^\W_])", re.IGNORECASE)
# The next name in the list ends what the text says about a child.
NEXT_CHILD_RE = re.compile(rf"(?:[,;/]\s?|(?:,\s|\s)(?:and|e|y|et|und|i|oraz|и|та|і)\s)(?!{DEATH_WORDS_RE.pattern})(?-i:[^\W\d_a-zà-öø-ÿа-яёіїєґąćęłńśźżčěřšťůž])", re.IGNORECASE)
DEATH_BEFORE_BIRTH_RE = re.compile(
    r"\s?(?:(?:in|w|we|в|im|em|en)\s)?(?:[0-9]{1,2}\.?\s[^\W\d_]{3,12}\s)?(?:19|20)[0-9]{2}(?:\s(?:r\.|roku|году|г\.))?\)?[,;]?\s?(?:(?:and|und|i|и|e)\s)?((?:he|she|on|ona|он|она|він|вона|er|sie)\s)?(?:was\s|wurde\s)?")
# "granddaughter of Jan, executed in 1942" gives the death of Jan. A town can stand after "of" too.
RELATIVE_RE = re.compile(
    r"(?<![^\W_])(?:(?:great-?)*(?:grand|step)\w{3,10}|in-law|heirs?|fianc\w{1,3}|spouse|synow\w{1,3}|zięć|wnu[kc]\w{0,4}|prawnu\w{1,5}|syna|córk[ąi]|żon[ąy]|внук\w{0,2}|внуч\w{1,3}|онук\w{0,2}|онуч\w{1,3}|зять|невестка|enkel\w{0,3}|ehe(?:frau|mann)|net[oa]|niet[oa]"
    r"|petite?-fil\w{1,4}|sons?|daughters?|child|syn|córka|сын|дочь|син|дочка|донька|sohn|tochter|filh[oa]|hij[oa]|fils|fille|épou(?:x|se))(?![^\W_])", re.IGNORECASE)
OF_NAME_RE = re.compile(r"(?<![^\W_])(?:(town|village|city|parish|county|district|month|[0-9]{1,2}(?:st|nd|rd|th)?)\s)?(?:of|von|der|des|du|de|di|da|do)\s(?-i:[A-ZĄĆĘŁŃÓŚŹŻА-ЯЁІЇЄҐÀ-Þ])", re.IGNORECASE)
NAME_RUN_RE = re.compile(r"(?<![^\W_])[A-ZĄĆĘŁŃÓŚŹŻА-ЯЁІЇЄҐÀ-Þ][^\W\d_]{1,30}(?:[ -][A-ZĄĆĘŁŃÓŚŹŻА-ЯЁІЇЄҐÀ-Þ][^\W\d_]{1,30}){0,5}")
LIFE_BRACKET_RE = re.compile(r"\((?=[^()\0]{0,24}(?:1[5-9]|20)[0-9]{2})")
# "living in 2020" and "not before 1950" in a column for deaths give no death.
NO_DEATH_RE = re.compile(
    r"(?<![^\W_])(?:living|alive|lives?|still|żyj\w{1,4}|żyw[aey]?|lebt\w{0,2}|lebend\w{0,2}|жив\w{0,4}|viv[aeo]|vivante?|viv[ei]\w{0,4}|dzīv\w{0,2}|not?|never|nie|brak|не|ні|нет|nicht|kein\w{0,2}|non|pas|unknown|census|seen)(?![^\W_])", re.IGNORECASE)
PLACE_COLUMN_RE = re.compile(r"place|where|town|village|parish|miejsc|(?<![^\W_])ort(?![^\W_])|мест|місц|lieu|lugar|luogo", re.IGNORECASE)
# The column of a table that names the person, and those whose capital words name nobody.
PERSON_COLUMN_RE = re.compile(r"name|person|(?<![^\W_])(?:who|wer|kto|nome?|nombre|pessoa|child|osoba)(?![^\W_])|imi[eę]|nazwisk|имя|фио|кто|лицо|ім['’]я|хто|особа", re.IGNORECASE)
CHILD_COLUMN_RE = re.compile(rf"(?<![^\W_])(?:{CHILD_WORDS}|child|dziecko|ребёнок|ребенок|дитина|kind|enfant|filh[oa]|hij[oa])(?![^\W_])", re.IGNORECASE)
NO_PERSON_COLUMN_RE = re.compile(rf"{PLACE_COLUMN_RE.pattern}|source|record|evidence|status|grade|note|comment|font[ei]|fuente|quelle|źródł|источн|джерел|estado|uwag|прим", re.IGNORECASE)
OPEN_LIFE_CELL_RE = re.compile(r"((?:19|20)[0-9]{2})\s?[-\u2010-\u2015\u2212]\s?(?:\?|living|alive|present|today|hoje|hoy|heute|dziś)?", re.IGNORECASE)
CELL_NOTE_RE = re.compile(r"\([^()]{0,60}\)|\[[^\[\]]{0,40}\]|(?<![0-9])[0-9]{1,2}/(?=[0-9]{1,2}\s)")
# Headings inside the part about one person.
SECTION_WORD_RE = re.compile(
    r"(?<![^\W_])(?:youth|childhood|early|later|life|birth|family|biography|origins?|background|service|military|work|career|marriage|summary|timeline|chronology|education|facts|notes|młodość|dzieciństwo|życie|rodzina|narodziny|urodzenie|życiorys|biografia"
    r"|молодость|детство|жизнь|биография|рождение|семья|молодість|дитинство|життя|біографія|народження|родина|jugend|kindheit|leben|geburt|familie|biografie|jeunesse|enfance|vie|naissance|famille|biographie|juventud|infancia|vida|nacimiento|familia|biografía)(?![^\W_])", re.IGNORECASE)
# The parts of a sentence. A death counts for the person before it only if its part names nobody and holds no other word than these.
PART_END_RE = re.compile(r"[,;:.!?()|]|(?<![^\W_])(?:and|but|i|oraz|ale|und|aber|и|но|та|й|і|але|e|et|y|mas|pero|mais|och|og|en|until|till|where|aż|gdzie|wo|где|де|onde|donde|où)(?![^\W_])", re.IGNORECASE)
OWN_DEATH_WORDS = set(
    "he she they was were is has had have been later also then there in at on the year age of before after on ona był była został została jest tam potem później już w we roku rok dnia r po он она был была там потом позже в во году года г "
    "він вона був була там потім у році р er sie ist wurde dort später im am jahr jahre ele ela foi já em no ano depois él ella en año il elle est là a o fue fut été está".split())
PRONOUN_STARTS = set("then he she they in on at after later from until ona po od w we dnia он она в после с він вона у після er sie im am nach später ele ela em depois faleceu foi fue fut está él ella en después il elle après".split())
# "her father was ill and died in 2001": these words name another person. "the son of Adam" is still the person who was born.
OTHER_PEOPLE = {*KIN_WORDS, *(
    "child children parent grandmother grandfather uncle aunt cousin friend twin stepfather stepmother neighbour neighbor widow widower nephew niece dziadek babcia wuj stryj ciotka kuzyn kuzynka bliźniak rodzice "
    "дед дедушка бабушка дядя тётя тетя родители муж близнец дід бабуся дядько тітка großvater großmutter onkel tante eltern vetter kusine freund seu sua pai mãe pais avô avó tio tia irmão irmã marido esposa filho filha "
    "su padre madre hermano hermana hijo hija abuelo abuela parents oncle grand-père leur").split()} - {"not", "nie", "nicht", "не"}
DETERMINERS = set("the a an my our another one two der die das ein eine mein meine unser unsere o os as um uma el los un una le la les une".split())
CHILD_OF_RE = re.compile(
    r"\s*(?:(?:the|an?|als|der|die|o|a|el|la|le)\s)?(?:(?:only|eldest|oldest|youngest|first|second|third)\s)?(?:son|daughter|child|syn|córka|сын|дочь|син|дочка|донька|sohn|tochter|filh[oa]|hij[oa]|fils|fille)\s"
    r"(?:(?:of|von|des|der|de|do|da|del|du)\s)?(?:(?:the|an?|des|der|miller|farmer)\s){0,2}(?-i:[A-ZĄĆĘŁŃÓŚŹŻА-ЯЁІЇЄҐÀ-Þ][^\W\d_]{0,30}\.?[\s-]?){1,4}(?:\s?\[[0-9, -]{1,20}\])?\s*", re.IGNORECASE)
HE_WORDS, SHE_WORDS = set("he on он він er ele él il".split()), set("she ona она вона ela ella elle".split())
# The name before "born" or before a date of birth, as in "Jan Mill was born on" and "Jan Mill, born".
SUBJECT_RE = re.compile(r"((?:[A-ZĄĆĘŁŃÓŚŹŻА-ЯЁІЇЄҐÀ-Þ][^\W\d_]{1,30}\s){1,4}|[A-ZĄĆĘŁŃÓŚŹŻА-ЯЁІЇЄҐÀ-Þ][^\W\d_]{1,30}(?=[,(\s]))[,(\s]{0,3}(?:(?:was|wurde|ist|foi|a|est|am|on)\s){0,2}\Z")
DOUBT_RE = re.compile(
    r"\?|(?<![^\W_])(?:perhaps|probably|possibly|maybe|presumabl[ye]|presumed|allegedly|reportedly|apparently|likely|uncertain|unsure|unconfirmed|unproven|not (?:certain|sure|proven|confirmed)|prawdopodobnie|być może|może|chyba|podobno|zapewne|niepewn\w{1,3}"
    r"|возможно|вероятно|наверное|видимо|предположительно|неточно|можливо|ймовірно|імовірно|мабуть|vermutlich|vielleicht|wahrscheinlich|wohl|angeblich|möglicherweise|unsicher|provavelmente|talvez|possivelmente"
    r"|probablemente|quizás?|tal vez|posiblemente|probablement|peut-être|forse|probabilmente)(?![^\W_])", re.IGNORECASE)
# The end of what the text says about a death: a new sentence or the next statement.
DEATH_END_RE = re.compile(r"[;!\0]|\.\s{1,9}(?=[A-ZĄĆĘŁŃÓŚŹŻА-ЯЁІЇЄҐÀ-Þ])|\s(?:and|oraz|und|et)\s")
# The date between a word for a death and its subject: "Foi sepultado em 1990 o pai".
DIED_DATE_RE = re.compile(
    rf"(?:\s(?:(?:in|on|em|en|a|w|we|в|у|im|am|le|dnia)\s)?(?:[0-9]{{1,2}}\.?\s(?:de\s)?{MONTH_START}\s(?:de\s)?)?(?:19|20)[0-9]{{2}}(?:\s(?:r\.|roku|году|році))?)?((?:\s[^\W\d_]+){{0,4}})", re.IGNORECASE)
# These verbs often stand before their subject: "Faleceu o Manuel", "Zmarł Jan Nowak".
VERB_FIRST_RE = re.compile(r"falec|morr|sepult|enterr|fallec|muri|mour|inhum|umar|zmar|zgin|умер|помер|погиб|загин|скончал|похорон|похован", re.IGNORECASE)
# A month counts only beside a day or a year, because Jan, Maja, June and August are also names.
MONTH_IN_DATE_RE = re.compile(rf"(?<![0-9])([0-9]{{1,2}}(?:st|nd|rd|th|\.|º)?\s(?:(?:de|of)\s)?){MONTH_START}(?![^\W_])|(?<![^\W_]){MONTH_START}(?=\s[0-9])", re.IGNORECASE)
NAME_WORD_RE = re.compile(r"[^\W\d_]+")
# "Jan Mill died in 1980. He was born on": the end of the first sentence and the start of the second one.
PRONOUN_SUBJECT_RE = re.compile(r"[.!](?:\s?\[[0-9, -]{1,20}\])?\s{1,9}(?:He|She|They|On|Ona|Он|Она|Він|Вона|Er|Sie|Ele|Ela|Él|Ella|Il|Elle)(?:\s(?:was|were|had|been|wurde|war|am|est|a|on)){0,3}\s?\Z")
SENTENCE_START_RE = re.compile(r"[.!?;](?:\s?\[[0-9, -]{1,20}\])?\s{1,9}(?=[A-ZĄĆĘŁŃÓŚŹŻА-ЯЁІЇЄҐÀ-Þ])")
PLACE_BEFORE = {"in", "at", "near", "w", "we", "в", "во", "у", "zu", "bei", "im", "em", "en", "à"}
# Two years in brackets after a name, with or without days and signs for birth and death.
BRACKET_DAY = r"(?:[0-9]{1,2}[. ]{1,2}(?:[^\W\d_]{3,12}\.?|[0-9]{1,2}\.?|[IVX]{1,4}\.?)\s?)?"
BRACKET_LIFE_RE = re.compile(
    r"\(\s?(?:(?:born|b|ur|geb|род|р|нар|nasc|nac|n|née?|ca?|ok|ок)\.?\s|(?:b|ur|geb|род|нар|n|c)\.|\*\s?){0,2}" + BRACKET_DAY + r"([12][0-9]{3})(?:\s(?:r|г|р)\.)?\s?"
    r"(?:[-\u2010-\u2015\u2212]\s?(?:DIED\s?)?|[,;/]?\s?DIED\s?)".replace("DIED", r"(?:(?:died|zm|gest|ум|пом|fal|dec|déc|m|d|†|✝|\+)\.?)")
    + BRACKET_DAY + r"([12][0-9]{3})(?:\s(?:r|г|р)\.)?\s?\)(?!\s?(?:\[?sic|B\.?\s?C|p\.?\s?n\.?\s?e|до н|v\.?\s?Chr|a\.?\s?C\.|av\. J|f\.\s?Kr))", re.IGNORECASE)
# "on her 85th birthday", "Anna turns 85" and "Anna, now 84," give the year of birth to each reader who knows the year of the text.
# Each pattern has a part of a word that finds it fast. The last sign tells of a birthday (b), of a word for another anniversary too (a), of an age at a past or present day (t) of an age now (n) or of an age now after a name (s).
AGE = r"(?<![\w.,/-])(1[01][0-9]|[1-9][0-9]?)(?![0-9])"
AGE_AT = r"(?<![^\W_])(?:%s)\s{1,3}(1[01][0-9]|[1-9][0-9]?)(?![0-9])"
AGE_STOP = r"(?=\s{0,3}(?:[,.;:!?()\0]|\Z|(?:%s)(?![^\W_])))"
AGE_FORMS = [(stems.split("|"), re.compile(pattern, re.IGNORECASE), kind) for stems, pattern, kind in (
    ("birthday", AGE + r"\s?(?:st|nd|rd|th)?\s{1,3}birthday", "b"),
    ("geburtstag", AGE + r"(?:\.|-?s?te[nrs]?)?(?:\s{1,3}|-)geburtstag", "b"),
    ("urodzin", AGE + r"(?:\.|-?[^\W\d_]{1,4})?\s{1,3}(?:roczni\w{1,3}\s)?urodzin", "b"),
    ("рожд|народж", AGE + r"(?:-?[^\W\d_]{1,3})?\s{1,3}(?:день|дня|дню|дн[её]м|дне|дні) (?:рожд|народж)", "b"),
    ("dzimšanas dien", AGE + r"\.?\s{1,3}dzimšanas dien", "b"),
    ("cumpleaños", AGE + r"(?:\.?º)?\s{1,3}cumpleaños", "b"),
    ("лети|річч", AGE + r"-?\s?(?:лети(?:е|ю|я|ем)|річч(?:я|ю|ям))(?![^\W_])", "a"),
    ("anniversaire", AGE + r"(?:e|è?me|er|i?[èe]me)?\s{1,3}anniversaire", "a"),
    ("aniversário", AGE + r"(?:\.?[ºo])?\s{1,3}aniversário", "a"),
    ("turn", AGE_AT % "turn(?:s|ed|ing)?" + AGE_STOP % "on|in|this|last|next|years?|and|today|yesterday|when|at|just", "t"),
    ("now", r"(?:(?<=[^\W\d_])\s{0,2}[,(]|(?<![^\W_])(?:is|she|he))\s{0,3}now\s{1,3}(?:aged?\s)?(1[01][0-9]|[1-9][0-9]?)(?![0-9])" + AGE_STOP % "and|years? old", "n"),
    ("jetzt|heute", r"(?:(?<=[^\W\d_])\s{0,2}[,(]|(?<![^\W_])(?:ist|sie|er))\s{0,3}(?:jetzt|heute)\s{1,3}(1[01][0-9]|[1-9][0-9]?)(?![0-9])" + AGE_STOP % "und|jahre", "n"),
    ("is now|ist jetzt|ist heute|wird", AGE_AT % r"is now|ist (?:jetzt|heute)|wird(?:\s20[0-9]{2})?" + AGE_STOP % "and|und", "s"),
    ("dziś|dzisiaj|obecnie|teraz", r"(?:(?<=[^\W\d_])\s{0,2}[,(]\s{0,3}|(?<![^\W_])ma\s)(?:dziś|dzisiaj|obecnie|teraz)\s{1,3}(1[01][0-9]|[1-9][0-9]?)(?:-letni\w{0,3}|\s{1,3}lata?(?!\s(?:po|od|temu|później|przed)(?![^\W_])))(?![^\W_])", "n"),
    ("сейчас|ныне|теперь", r"(?<=[^\W\d_])\s{0,2}[,(]\s{0,3}(?:сейчас|ныне|теперь)\s{1,3}(1[01][0-9]|[1-9][0-9]?)\s{1,3}(?:лет|года?)(?![^\W_])(?!\s(?:назад|после|спустя|со?|как)(?![^\W_]))", "n"),
    ("нині|зараз|тепер", r"(?<=[^\W\d_])\s{0,2}[,(]\s{0,3}(?:нині|зараз|тепер)\s{1,3}(1[01][0-9]|[1-9][0-9]?)\s{1,3}(?:років|рок[иу]|рік)(?![^\W_])(?!\s(?:тому|після|потому|від|з|як)(?![^\W_]))", "n"),
    (" ans d", r"(?<![^\W_])les\s(1[01][0-9]|[1-9][0-9]?)\sans\sd(?:e\s|['’])(?=(?-i:[A-ZÀ-Þ][a-zà-ÿ]))", "b"),
    ("jahre alt", AGE + r"\s{1,3}jahre alt(?![^\W_])", "t"),
    ("kończ", AGE_AT % "(?:s|u)?kończy(?:ła?)?" + r"\s{1,3}lata?(?![^\W_])", "t"),
    ("исполн", AGE_AT % "исполн(?:яется|ялось|ится|илось)" + r"\s{1,3}(?:лет|года?)(?![^\W_])", "t"),
    ("виповн", AGE_AT % "виповн(?:юється|ювалося|иться|илося|илось)" + r"\s{1,3}(?:років|рок[иу]|рік)(?![^\W_])", "t"),
    ("fêt", AGE_AT % "fêt(?:e|é|era|ait|a|ent)\\s{1,3}ses" + r"\s{1,3}ans(?!\sde (?!vie|naissance))(?![^\W_])", "t"),
    ("faz|fez|fará|complet", AGE_AT % "faz|fez|fará|complet(?:a|ou|ará)" + r"\s{1,3}anos(?!\s(?:que|desde|de (?!idade|vida)))(?![^\W_])", "t"),
)]
# These keep their sense without a year: each reader of a letter or a card knows the year of the text.
AGE_NOW_RE = re.compile(r"(?:turn(?:s|ing)|kończy|исполняется|виповнюється|fête|faz|completa)(?![^\W_])", re.IGNORECASE)
# "Anna is now 84 (2026)" tells of a person, and "The index is now 84 (2026)" does not.
AGE_OWNER_RE = re.compile(r"(?:\A|(?<![^\W_]))(?!(?:the|this|a|an|our|der|die|das|ein|eine|dies\w{1,2}|unsere?)\s)(?:[^\W\d_]+\s|\A|(?<=[\0(.,;:] )|(?<=[\0(.,;:\n]))(?:(?-i:[A-ZÀ-Þ])[^\W\d_]{1,30}|she|he|who|sie|er)\s{1,3}\Z", re.IGNORECASE)
# "Mill Street, now 12, was sold" gives a number of a house.
NUMBERED_RE = re.compile(r"(?:(?<![^\W_])(?:street|st|road|avenue|lane|square|house|farm|plot|number|nummer|zahl|total|count|parish|district|ward|\w{2,20}(?:stra(?:ß|ss)e|gasse))|[0-9]\s?[a-z]?)\s{0,3}\Z", re.IGNORECASE)
# Things have anniversaries too. Mill, Church and Baum are also surnames, so these words need a small letter or an article.
THING = (r"(?:librar(?:y|ies)|parish|church|chapel|cathedral|synagogue|monastery|cemetery|firm|company|business|club|school|university|college|institute|society|association|foundation|organi[sz]ation|museum|archives?|mill|factory|brewery|farm"
         r"|village|town|city|district|house|building|bridge|hospital|hotel|shop|store|bank|railway|station|theat(?:re|er)|newspaper|journal|magazine|gazette|band|choir|orchestra|team|party|union|country|state|republic|nation|regiment|brigade|tree|ship"
         r"|vereins?|schule|kirche|pfarrei|gemeinde|firma|fabrik|gesellschaft|bibliothek|museums|stadt|dorf(?:es)?|haus(?:es)?|gebäudes?|zeitung|bund(?:es)?|baum(?:es)?|mühle|brücke|werks?|republik"
         r"|paroisse|église|école|entreprise|société|maison|usine|ville|village|pont|bibliothèque|musée|journal|république|libération|armistice|indépendance|association|arbre"
         r"|paróquia|igreja|escola|empresa|sociedade|casa|fábrica|cidade|aldeia|vila|ponte|biblioteca|museu|jornal|república|independência|associação|árvore)")
THING_RE = re.compile(
    rf"(?<![^\W_])(?:(?-i:{THING})|(?:the|this|our|its|das|der|die|des|dem|den|unser\w{{0,2}}|la|le|les|du|de la|l['’]|d['’]|de l['’]|[oa]|d[oa])\s?{THING}"
    r"|(?:библиотек|приход|церк(?:ов|в)|храм|завод|фабрик|фирм|компани|школ|университет|институт|музе[йяю]|архив|сел(?:о|а|у)(?![^\W_])|город|деревн|дом(?:а|у)?(?![^\W_])|мост|газет|клуб|обществ|союз|республик|театр|больниц|победы|октябр|ссср"
    r"|бібліотек|парафі|церкв|підприємств|університет|інститут|музе[йюя]|архів|міст[оаук]|будин|товариств|спілк|республік|лікарн|перемоги|незалежності"
    r"|parafi|kości[oó]ł|szkoł|szkół|firm|fabryk|zakład|bibliotek|muzeum|archiw|miast|wieś|wsi|wioski|dom(?:u|owi)?(?![^\W_])|most|gazet|klub|stowarzyszeni|towarzystw|związ|republik|budyn|niepodległości|teatr|szpital)[^\W\d_]{0,6})(?![^\W_])", re.IGNORECASE)
THING_AFTER_RE = re.compile(rf"\s{{1,3}}(?:(?:of|the|this|our|of the|von|unseres|naszej|naszego|nasz|нашего|нашей|нашого|нашої|великой|великой отечественной|de|da|do|de notre|da nossa|do nosso|de sa|de son)\s){{0,2}}(?:{THING_RE.pattern})", re.IGNORECASE)
# The words that can stand between a thing and its age: "The library in Radom has just", "The school's", "Завод отметил".
THING_JOIN_RE = re.compile(
    r"(?:['’]s)?(?:\s(?:in|at|w|we|в|во|у|à|em|zu)\s(?-i:[^\W\d_a-zà-öø-ÿа-яёіїєґąćęłńśźż])[\w-]{1,30})?(?:\s(?:is|was|has|had|will|just|now|ist|wird|jetzt|heute|celebrat\w{1,3}|mark(?:s|ed)|its|her|feiert\w?|seinen|ihren|den|das|sein|ihr|obchodzi\w{0,2}|świętuje|swoj\w{1,3}|swe"
    r"|отме\w{1,6}|праздн\w{1,6}|сво[йеёи]\w?|святк\w{1,6}|відзнач\w{1,5}|своє|a|le|son|sa|fêt\w{1,4}|celebr\w{1,4}|comemor\w{1,4}|[oa]|seus?|seu|já|(?:19|20)[0-9]{2}(?:\s(?:году|році|roku|r\.))?|in|en|em|w|в|у)){0,6}\s{0,3}", re.IGNORECASE)
# "the head of the school" and "a woman at the library" are people.
PERSON_OF_RE = re.compile(r"(?<![^\W_])(?:of|from|at|by|for|with|near|in|von|aus|an|in|im|bei|mit|für|de|du|des|d|à|da|do|dos|na|no|em|z|ze|w|we|od|przy|в|из|с|у|на|при|від|з|із)['’]?\s(?:\w{1,20}\s){0,2}\Z", re.IGNORECASE)
# Such a word tells of a birthday only before or beside these: "de notre mère", "бабушки", "em 2027" or a name.
OWN_DAY_RE = re.compile(
    r"\s{0,3}(?:\Z|[^\w\s]|[0-9]|(?-i:[^\W\d_a-zà-öø-ÿа-яёіїєґąćęłńśźż])|(?:em|en|le|no|a|à|e|et|est|é|foi|в|у|и|і|й|та|г|р)(?![^\W_])(?!\s(?:de|da|do)\s)|со дня рожд|від дня народж|з дня народж"
    r"|(?:моей|моего|нашей|нашего|её|ее|его|мо[єй]\w{1,3}|наш\w{1,3}|її|його)?\s?(?:мам|матер|пап|отц|батьк|тат[аоу]|бабу?[шс]|дед|дід|т[её]т|дяд|муж|жен|чолові|дружин|брат|сестр|сын|син|доч|друг|подруг)"
    r"|(?:de|du|da|do|d['’])\s?(?:(?:notre|votre|ma|mon|sa|son|leur|la|minha|meu|nossa|nosso|sua|seu)\s)?(?:(?-i:[^\W\d_a-zà-öø-ÿ])|grands?-|mère|père|maman|papa|m[ãa]e|pai|av[óôo]|ti[oa]|tante|oncle|sœur|frère|irm|filh|fil[sl]|épou|mari(?!a)|naissance|nascimento|vida))", re.IGNORECASE)
AGE_SENTENCE_RE = re.compile(r"(?:(?<=[0-9]{3})|(?<![0-9]))[.!?;](?:\s?\[[0-9, -]{1,20}\])?\s{1,9}(?=[A-ZĄĆĘŁŃÓŚŹŻА-ЯЁІЇЄҐÀ-Þ])")
LIFE_RE = re.compile(r"(?<![0-9])(1[5-9][0-9]{2}|20[0-9]{2})(?:\s(?:r|г|р)\.)?\s?(?:[-\u2010-\u2015\u2212]|,?\s?(?:died|d\.|zm\.|gest\.|ум\.|пом\.|[†✝]))\s?[^0-9()\0]{0,12}" + BRACKET_DAY + r"(?:1[5-9]|20)[0-9]{2}(?![0-9])(?!\s?\?)", re.IGNORECASE)
YEAR_OF_AGE_RE = re.compile(r"(?<![0-9])(?:1[5-9]|20)[0-9]{2}(?![0-9])")
# In a war, "fell at Radom" and "was shot" tell of a death.
WAR_DEATH_RE = re.compile(r"(?<![^\W_])(?:fell(?= (?:at|in|near|19))|was shot|fiel(?= (?:bei|in|im|am|19))|погиб(?:ла)?|загинув|загинула|zginął|zginęła|poległ)(?![^\W_])(?=[^0-9\0]{0,50}(?:[0-9]{1,2}\s[^\W\d_]{3,10}\s)?19(?:1[4-9]|2[01]|39|4[0-9]|5[0-3])(?![0-9]))", re.IGNORECASE)
# A part of each word for a death. A text without them needs no slow search.
DEATH_PARTS = tuple("""died dead deceas killed d. zm gin ум. умер помер погиб загин gest verstorben gefallen décéd mort murió overleden död død zemř † ✝ + starb morreu falec fallec mourut morì decedut avled umar poleg perish
 passed buried pochowan сконча похорон похован убит расстрел begrab execut murder drown shot missing lost fell fiel kia k.i ki.a mia m.i mi.a rozstrzel zamordowan stracon казн пропал зник розстр страчен hingericht ermordet erschoss
 vermisst fusil dispar asesin fuzil assassin fucilat dispers sepult enterr inhum beigesetzt óbito sepolt""".split())
# "The late Tom Roe was" and "Tom Roe, deceased, was" as the whole start of a sentence. A relative before the name leaves the death to that person.
_CAPITAL = r"[^\W\d_a-zà-öø-ÿа-яёіїєґąćęłńśźżčěřšťůž]"
_NAME = rf"{_CAPITAL}[^\W\d_]{{0,30}}\.?(?:[\s-](?:(?:da|de|do|dos|von|van)\s)?{_CAPITAL}[^\W\d_]{{0,30}}\.?){{0,4}}"
# These words alone are a greeting to nobody. "Happy 75th birthday, Uma!" and each other word keep the note.
BIRTHDAY_ALONE_RE = re.compile(
    r"\W*(?:(?:(?:for|on|to)\s)?(?:(?:an?|the)\s)?(?:happy\s)?[0-9]{1,3}\s?(?:st|nd|rd|th)?\sbirthday|(?:(?:para|pelo|no)\s)?(?:(?:um|o)\s)?(?:feliz\s)?[0-9]{1,3}\s?[.ºo]{0,2}\saniversário"
    r"|(?:zum|zu einem)\s[0-9]{1,3}\.?\sgeburtstag|(?:na|z okazji)\s[0-9]{1,3}\.?\surodzin[y]?)\W*", re.IGNORECASE)
FAMILY_TITLE_RE = re.compile(rf"(?:(?i:the|our|a)\s)?(?:(?i:family|família|familie|rodzina)(?:\s{_CAPITAL}[^\W\d_]+){{0,3}}(?:\s(?i:from|of|de|aus|z)\s{_CAPITAL}[^\W\d_]+)?|(?:{_CAPITAL}[^\W\d_]+\s){{0,3}}(?i:family))(?:\s(?i:history|report|tree|book))?\W*")
# Verbs that somebody else can suffer: "He killed a wolf in 1988" gives no death of his own.
KILL_RE = re.compile(r"killed|drowned|buried|murdered|executed|begraben|ermordet|erschossen", re.IGNORECASE)
PASSIVE_RE = re.compile(r"(?<![^\W_])(?:was|were|been|be|being|is|got|wurde|worden)\s(?:[^\W\d_]{2,12}ly\s|(?:also|later|then)\s|shot\s(?:and\s)?)?\Z", re.IGNORECASE)
OBJECT_RE = re.compile(rf"\s(?:(?:an?|the|his|her|their|its|some|two|three|four|five|many|several|one|another|him|them|himself|herself)(?![^\W_])|(?!{MONTH_START}(?:\s|\Z)|(?:in|on|at|by|near|during|while|when|as|from|under|with|and|or|but|after|before|there|here|together|where|outside|inside|aged|age|around|about|circa|then|later|early|somewhere|abroad|accidentally|along|beside|next|not|unknown)(?![^\W_]))[^\W\d_]{{2,}})", re.IGNORECASE)
# "born in 1950 to Tom Roe". After the year, only a place can stand before "to".
PARENT_RE = re.compile(rf"(?:,?\s(?:in|at|near)\s(?-i:{_CAPITAL})[^\W\d_]{{1,30}}(?:\s(?-i:{_CAPITAL})[^\W\d_]{{1,30}}){{0,2}})?,?\s(?:to|zu)\s(?:(?:the|a|an|his|her|parents?|farmers?|miller)\s){{0,2}}(?-i:{_CAPITAL})[^\W\d_]", re.IGNORECASE)
_LATE = r"(?:deceased|falecid[oa]|fallecid[oa]|difunt[oa]|décédée?|verstorben|zmarł[aey]|умерший|умершая|померлий|померла)"
LATE_BIRTH_RE = re.compile(
    rf"\s*(?:(?:[Tt]he late|[OA] (?:falecid|finad)[oa]|El difunto|La difunta|Feue?|Der verstorbene|Die verstorbene|Il defunto|La defunta|Świętej pamięci|Śp\.|Покойн(?:ый|ая)|Покійн(?:ий|а))\s{_NAME}|{_NAME}(?:,\s?(?:now |já |ya )?{_LATE}\s?,|\s?\({_LATE}\)))\s?(?:(?:was|foi|wurde|a|est)\s)?")
# "(n. 1950)" and "nasc. 1950" after a name, and "f. 1990" after such a birth. Alone, "n." is a number and "f." a folio or, in Danish, a birth.
SHORT_DATE = rf"(?:[0-9]{{1,2}}(?:\s(?:de\s)?{MONTH_START}\s(?:de\s)?|[/.-][0-9]{{1,2}}[/.-]))?(?:19|20)[0-9]{{2}}(?![0-9])"
SHORT_BORN_RE = re.compile(rf"(?<=[\s(,])(?:n|nasc)\.(?=\s?{SHORT_DATE})")
SHORT_DIED_RE = re.compile(rf"\s?{SHORT_DATE}[^()\0;]{{0,40}}?[\s,]((?:f|fal)\.)\s?(?:(?:em|en|a)\s)?{SHORT_DATE}")
# Words of an institution, a record or a thing that no name of a person holds.
_HE_OR_SHE = "he|she|on|ona|он|она|він|вона|er|sie|ele|ela|él|ella|il|elle"
STORY_BIRTH_RE = re.compile(rf"\s{{0,9}}((?-i:{_NAME})|(?:{_HE_OR_SHE})),?\s{{1,3}}(?:(?:was|wurde|ist|foi|est|é)\s)?(?:{BORN_RE.pattern})(?:\s(?:się|sie))?", re.IGNORECASE)
_PLAIN_DEATH = (r"died|passed\saway|(?:was|is)\sburied|zmarła?|umarła?|(?:został|został[ao]|był|była)\spochowan[ya]|morreu|faleceu|foi\s(?:sepultad|enterrad)[oa]|murió|falleció|fue\senterrad[oa]|mourut|est\s(?:morte?|décédée?)|starb|verstarb|wurde\s(?:begraben|beigesetzt)"
                r"|умерл?а?|скончал(?:ся|ась)|(?:был|была)\sпохоронена?|помер(?:ла)?|(?:був|була)\sпохован(?:ий|а)")
STORY_DEATH_RE = re.compile(rf"\s{{0,9}}((?-i:{_NAME})|(?:{_HE_OR_SHE}))\s(?:{_PLAIN_DEATH})(?![^\W_])", re.IGNORECASE)
SURVIVED_RE = re.compile(r"(?<![^\W_])(?:(?:but|ale|mas|но|але|aber|she|he|ona?|ele|ela)\s(?:\w+\s){0,2}?(?:surviv|recover|return|reviv|przeży|ocala|wróci|sobreviv|volt|выжи|верну|вижи|поверну|überleb)\w*|(?:laughter|riso|śmiechu|boredom|shame)(?![^\W_]))", re.IGNORECASE)
LIFE_ONLY_RE = re.compile(r"(?:\*\s?)?(?:[0-9]{1,2}\.?\s[^\W\d_]{3,12}\s)?((?:19|20)[0-9]{2})\s?[-\u2010-\u2015\u2212]\s?(?:[†✝]\s?)?(?:[0-9]{1,2}\.?\s[^\W\d_]{3,12}\s)?((?:19|20)[0-9]{2})")
TITLE_LIFE_RE = re.compile(rf"({_NAME}),?\s\(?({LIFE_ONLY_RE.pattern})\)?")
# Under "Rose Mill (1950\u20132010)", the text may hold only these words, the name, years up to 2010 and places after "in". Each other word keeps the note.
_TOLD_BIRTHS = "born nasceu nació né née nacque geboren urodził urodziła родился родилась народився народилася"
_TOLD_DEATHS = ("died buried morreu faleceu sepultado sepultada murió falleció enterrado enterrada mort morte mourut inhumé inhumée morì sepolto sepolta morto morta starb verstarb begraben zmarł zmarła pochowany pochowana"
                " умер умерла похоронен похоронена помер померла похований похована")
BIRTH_TOLD, DEATH_TOLD = set(_TOLD_BIRTHS.split()), set(_TOLD_DEATHS.split())
STORY_WORDS = BIRTH_TOLD | DEATH_TOLD | set(
    "was were in on at near the of a an and to from married worked moved became baptised baptized christened foi em na nas do da dos das de o e um uma casou trabalhou batizado batizada fue en el la se y casó trabajó bautizado bautizada"
    " à le du baptisé baptisée épousa nel nella il sposò battezzato battezzata wurde war im am und heiratete arbeitete getauft się był była w we dnia roku r i pracował pracowała ochrzczony ochrzczona"
    " был была в во году года г и работал работала крещён крещена був була у році року та працював працювала".split())
JOB_WORDS = set("mason farmer miller baker tailor weaver carpenter blacksmith teacher cook sailor mill farm church cemetery village town parish pedreiro lavrador lavradora professor professora maurer bauer lehrer lehrerin rolnik murarz".split())
STORY_LINE_RE = re.compile(r"[\0\s]*([^\0]*)")
STORY_PART_RE = re.compile(
    rf"(?P<skip>\[[0-9, -]{{1,20}}\]|[0-9]{{1,2}}(?:st|nd|rd|th|\.|º|-го)?\s(?:(?:de|of)\s)?(?i:{MONTH_START})(?=[\s,.])|[A-Z][a-z]{{2,8}}\s[0-9]{{1,2}}(?:st|nd|rd|th)?,?(?=\s(?:19|20)[0-9]{{2}})|[0-9]{{1,2}}[./-][0-9]{{1,2}}[./-](?=(?:19|20)[0-9]{{2}})|a\s(?:day|week|month|year)\slater(?![^\W_]))"
    r"|(?P<year>(?:1[5-9]|20)[0-9]{2})(?![0-9]|\s?[-\u2010-\u2015\u2212?/])|(?P<word>[^\W\d_]+)|(?P<other>[^\s\0.,;:()'’-])")
JOIN_WORDS = set("and und i oraz et e y и та і й or ou oder lub или або".split())
# The names whose last letter does not tell whether "he" or "she" fits. Another name keeps the note.
HIS_NAMES = set(
    "jan john carlos manuel josé jose joaquim miguel luís luis andré vicente henrique duarte david daniel samuel gabriel rafael adam piotr paweł tomasz andrzej stanisław józef jakub michał krzysztof wojciech kazimierz władysław marek james william george thomas charles henry edward robert joseph peter paul"
    " frank albert arthur karl hans heinrich wilhelm friedrich johann jean pierre louis jacques juan иван пётр петр павел степан василь іван михаил николай александр alexander luca kuba nikita ilya joshua ezra sasha misha илья никита фома лука кузьма данила саша миша микола".split())
HER_NAMES = set(
    "ines inês beatriz isabel raquel carmen ruth ann anne mary alice jane elizabeth margaret helen ellen edith florence rose grace emily dorothy agnes esther susan lucy nancy marie louise claire irene adelaide alice leonor pilar mercedes dolores rosario consuelo amparo socorro rocío любовь нинель".split())

# What keeps a year out of a comparison: "c. 1921", "1921/22", "1921 or 1922" and a statement whose grade or heading tells of a conflict.
ROUGH_YEAR_RE = re.compile(r"[?~≈<>]|(?<![^\W_])(?:ca?|circa|abt|about|around|before|after|bef|aft|between|est|ok|około|przed|po|ок|около|до|после|близько|um|vor|nach|etwa|cerca|antes|depois|vers|avant|après)(?![^\W_])", re.IGNORECASE)
COMPARED_RE = re.compile(
    r"(?<![^\W_])(?:or|but|not|versus|vs|although|though|instead|rather|whereas|while|according|another|other|differ\w*|conflict\w*|discrepan\w*|contradict\w*|disagree\w*|unresolved|disproven|possible|possibly|unclear|uncertain|wrong\w*|error|says|states?|gives?|claims?|suggests?"
    r"|lub|albo|ale|nie|według|sprzeczn\w*|rozbieżn\w*|nierozstrzygn\w*|możliw\w*|или|но|не|по данным|противореч\w*|расхожд\w*|возможн\w*|або|але|суперечн\w*|розбіжн\w*|можлив\w*|oder|aber|nicht|laut|widerspr\w*|ungeklärt|möglich\w*"
    r"|ou|mas|não|segundo|conflit\w*|discrepânc\w*|contradi\w*|possível|pero|según|posible|mais|selon|contradict\w*)(?![^\W_])", re.IGNORECASE)
GENERATION_RE = re.compile(r"(?<![^\W_])(?:jr|sr|jun|sen|junior|senior|ii|iii|iv|elder|younger|starszy|młodszy|старший|младший|молодший|filho|neto)(?![^\W_])", re.IGNORECASE)
NO_PERSON_RE = re.compile(
    r"(?<![^\W_])(?:(?:archiv|arquiv|archiw|архив|архів|bibliot|librar(?:y|i)|museum|museu|musée|muzeum|музе[йяю]|parafi|paróqui|parroqui|paroiss|pfarr(?:ei|amt|arch|kirch)|парафі|dioces|szkoł|школ|universi|sociedade|hospital|institut|cemiter|cemetery|cementerio|cmentarz|friedhof|кладбищ"
    r"|registr|registo|diário|diario|gazet|boletim|boletín|decreto|expediente|certidão|passaporte|documento|fotografia|imagem|página|edição|número|conservat|department|ministry|government|collection|coleção|database|website|familysearch|ancestry|geneteka|zeszyt|фабрик)\w{0,8}"
    r"|приход|parish(?:es)?|offices?|county|council|schools?|escola|escuela|école|(?:volks|ober|grund)?schule|college|society|company|registers?|assentos?|livros?|libros?|livre|maço|legajo|atto|busta|jornal|revista|times|tribune|lei|ley|legge|código|rua|calle|avenida|praça|largo|travessa|casa|cota|caixa|caja"
    r"|processo|rolo|filme|folha|foglio|câmara|tribunal|court|commission|commune|gemeinde|service|team|series|index|project|volumes?|issues|baptisms|marriages|burials|births|deaths|завод|книга|город)(?![^\W_])|" + PERIODICAL_RE.pattern, re.IGNORECASE)
# One cell of a chronology gives the event, and another one the date.
_BIRTH = "birth|nascimento|nacimiento|naissance|geburt|nascita|urodzenie|urodziny|narodziny|рождение|народження"
DIES_RE = re.compile(rf"{YEAR_DEATHS_RE.pattern}|(?<![^\W_])(?:dies|morre|muere|meurt|stirbt|muore|umiera|умирает|помирає)(?![^\W_])", re.IGNORECASE)
_DEATH = "death|burial|funeral|morte|óbito|falecimento|enterro|muerte|defunción|fallecimiento|entierro|décès|mort|inhumation|enterrement|tod|begräbnis|beerdigung|bestattung|śmierć|zgon|pogrzeb|смерть|похороны|похорон|похорони"
BIRTH_EVENT_RE = re.compile(rf"(?:the\s)?(?:{_BIRTH}|(baptism|christening|bati[sz](?:mo|ado)|bautismo|baptême|taufe|chrzest|крещение|хрещення))(?![^\W_])", re.IGNORECASE)
DEATH_EVENT_RE = re.compile(rf"(?:the\s)?(?:{_DEATH})(?![^\W_])", re.IGNORECASE)
BIRTH_AND_DEATH_RE = re.compile(rf"(?:the\s)?(?:{_BIRTH})\s(?:and|e|y|et|und|i|и|та|і)\s(?:{_DEATH})(?![^\W_])", re.IGNORECASE)
BORN_NOW_RE = re.compile(rf"(?<![^\W_])(?:nasce|nace|naît|rodzi się|рождается|народжується)(?![^\W_])|{BORN_RE.pattern}", re.IGNORECASE)
NAME_STOP_RE = re.compile(rf"[,(;:\0]|\s(?:in|at|near|em|en|à|w|we|в|у|во|bei|zu)\s(?={_CAPITAL})")
# A plain statement about today: "Anna is 84", "Ana tem 76 anos", "Анне 84 года" and "Rosa lives in Leeds". The word of the verb finds it, and the name must stand beside it.
NOW_WORDS = (r"today|now|currently|presently|nowadays|already|still|hoje|agora|atualmente|ainda|já|hoy|ahora|actualmente|todavía|aún|ya|heute|jetzt|derzeit|noch|schon|dziś|dzisiaj|obecnie|teraz|nadal|wciąż|już|aujourd['’]hui|actuellement|encore|toujours|oggi|adesso|ancora"
             r"|сегодня|сейчас|теперь|ныне|ещё|еще|уже|сьогодні|зараз|тепер|нині|ще|вже|досі")
NOW_RE = re.compile(rf"(?<![^\W_])(?:{NOW_WORDS})(?![^\W_])", re.IGNORECASE)
# "today" in a statement is stronger than a year. "still" and "now" can tell of the past.
TODAY_RE = re.compile(r"(?<![^\W_])(?:today|nowadays|currently|hoje|hoy|heute|dziś|dzisiaj|aujourd['’]hui|oggi|сегодня|сьогодні)(?![^\W_])", re.IGNORECASE)
# "at 1901 Mill Lane"
HOUSE_NUMBER_RE = re.compile(rf"(?<=\sat\s)[0-9]{{4}}(?=\s{_CAPITAL})")
AGE_TOLD_RE = re.compile(
    rf"(?<=\s)(?:(?:is|ist)\s(?:(?:{NOW_WORDS})\s)?(1[01][0-9]|[1-9][0-9]?)(?:\s(?:years? old|years of age))?(?=\s{{0,3}}(?:[,;:!?()\0]|\.(?![0-9])|\Z|(?:and|und|when|in|im|als|{NOW_WORDS})(?![^\W_])))"
    rf"|(?:is|ist|tem|tiene|a|ha|ma|är|er)\s(?:(?:{NOW_WORDS})\s)?(1[01][0-9]|[1-9][0-9]?)\s(?:anos(?: de idade)?|años(?: de edad)?|ans|anni|lata?|jahre(?: alt)?|jaar|år)(?![^\W_])(?!\s(?:de|d['’]|di|do|da|que|po|od|temu|później)(?![^\W_]))"
    rf"|(1[01][0-9]|[1-9][0-9]?)\s(?:лет|года?|рік|рок[иу]|років)(?=\s{{0,3}}(?:[,.;:!?()\0]|\Z|(?:и|і|та|й|{NOW_WORDS})(?![^\W_]))))")
LIVES_RE = re.compile(
    rf"(?<=\s)(?:lives(?!\son(?:\s(?:in|today|through|as)(?![^\W_])|\W*\Z|[.,;]))|resides|(?:is|are)\s(?:(?:{NOW_WORDS})\s)?(?:living|alive)|vivem?|moram?|residem?|habitam?|(?:é|está)\s(?:(?:{NOW_WORDS})\s)?viv[ao]|abita|habite|vit|est\s(?:(?:{NOW_WORDS})\s)?(?:en vie|vivante?)|mieszkają|mieszka|żyje|lebt|wohnt|woont"
    r"|жив[её]т|прожива[её]т|жива?|живе|мешкає|проживає)(?![^\W_])"
    rf"(?=\s?[,.;:!?)\0]|\s?\Z|\s(?:{NOW_WORDS}|in|at|near|on|with|there|here|abroad|alone|em|no|na|nos|nas|com|ali|en|con|sola?|à|au|aux|chez|dans|avec|w|we|z|ze|przy|pod|bei|mit|am|im|zu|auf|allein|a|в|во|на|у|с|со|з|із|под|під|біля)(?![^\W_])|\s{_CAPITAL})")
# The words between a name and its verb: brackets, ", widow of Tom," and ", who", with a word such as "now".
SUBJECT_TAIL_RE = re.compile(
    rf"(?:\s?\([^()\0]{{0,60}}\))?(?:,(?:[^,.;:!?()\0]|\([^()\0]{{0,40}}\)){{1,80}},)?(?:,?\s(?:who|que|qui|che|która|który|die|der|которая|который|яка|який))?(?:,?\s(?:{NOW_WORDS})){{0,2}}\s{{1,2}}\Z", re.IGNORECASE)
NAME_TOKEN_RE = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*\.?")
NAME_PARTICLES = set("da de do dos das di del della la le van von der den ter af av".split())
PERSON_TITLES = set("mr mrs ms miss dr prof sir lady rev fr sr sra dona dom don doña pan pani herr frau mme madame monsieur aunt uncle cousin grandma grandpa granny mum mom dad oma opa ciocia babcia avó avô tia tio tía tío tante onkel family familie descendants relatives neighbours".split())
# These start a sentence before a name or a number. They are no name.
NO_SUBJECTS = set(
    "here there this that these those what which total number count sum score age result average distance line item part page house farm street generation in at on by from after before when then while and but so yes no em na hoje w we dziś "
    "im am heute jetzt в на сегодня у сьогодні более свыше больше меньше уже после спустя ещё еще почти через прошло минуло всего около понад більше менше вже ще майже близько старше".split())
# "The 1911 census lists the family. Ada lives with two children." speaks of 1911.
CENSUS_RE = re.compile(r"(?<![^\W_])(?:census(?:es)?|censos?|recenseamento|recensement|censimento|spis(?:ie|u|em)?|volkszählung|перепис[ьіи]?)(?![^\W_])", re.IGNORECASE)
LATER_KIN_RE = re.compile(r"(?<![^\W_])(?:(?:great-?)*grand(?:son|daughter|child|niece|nephew)\w{0,3}|cousin|descendant|(?:bis)?net[oa]|prim[oa]|(?:bis)?niet[oa]|(?:ur)?enkel\w{0,2}|(?:pra)?wnu[kc]\w{0,4}|(?:пра)?вну[кч]\w{0,2}|(?:пра)?ону[кч]\w{0,2}|petite?-fil\w{1,2}|our|my)(?![^\W_])", re.IGNORECASE)
# A year is the time of a statement only if nothing but these words, relatives, numbers and names stands between them. Each other word keeps the note.
TIME_WORDS = set(
    "in on at by of the and with two three four five children child old years year age aged a an to as his her their its census register list book page photo photograph picture this single unmarried spinster bachelor school parish ship passenger roll act record "
    "em no na nos nas de do da dos das o os as e com dois duas três filhos anos ano idade censo registo fotografia en el la los las del y con tres hijos años año edad padrón recensement le les du des au aux à avec ans et "
    "im am der die das den dem mit und zwei drei jahr jahre jahren alt volkszählung w we z ze i dnia rok roku r lat lata spis spisie spisu в во на с и году год года г лет переписи перепись у з і та році року років р перепису перепис n ca c circa about".split())
SINCE_RE = re.compile(r"(?<![^\W_])(?:since|seit|desde|depuis|od|dal|с|з)\s\Z", re.IGNORECASE)
TIME_LINK_RE = re.compile(r"(?<![^\W_])(?:when|quando|cuando|quand|als|gdy|kiedy|когда|коли)(?![^\W_])", re.IGNORECASE)
STATEMENT_STOP_RE = re.compile(rf"(?<!\bMr)(?<!\bMrs)(?<!\bMs)(?<!\bDr)(?<!\bSt)(?<!\s[A-Z])[.!?;](?:\s?\[[0-9, -]{{1,20}}\])?\s{{1,9}}(?={_CAPITAL})")
# Someone who told or sent something a few years ago can be alive.
SPEAKER_YEARS = 30
SPEAKER_RE = re.compile(
    r"(?<![^\W_])(?:(?:interview|interviewed|conversation|talk|call|correspondence|e-?mail|message|letter|whatsapp|(?:personal )?communication|entrevista|conversa|conversación|mensagem|mensaje|correo|carta|entretien|courriel|lettre|wywiad|rozmowa|wiadomość|list|gespräch|nachricht|brief"
    r"|интервью|беседа|разговор|письмо|сообщение|інтерв['’]ю|бесіда|розмова|лист|повідомлення|intervista|lettera|messaggio)\s(?:with|from|by|a|à|ao|con|com|de|da|do|del|avec|z|ze|od|mit|von|с|со|от|із|від|di)"
    r"|(?:informant|informante|informator(?:ka)?|interviewee)s?(?:\s?:)?|(?:told|said|written|sent|given|shared|provided) by|told (?:me|us) by|courtesy of|(?:contad|enviad|cedid|narrad)[oa]s? por|(?:raconté|envoyé)e?s? par|erzählt von|со слов|зі слів)(?![^\W_])", re.IGNORECASE)
TOLD_RE = re.compile(
    r"(?:(?<=\s)|(?<=\0)|\A)(?:(?:has|have|kindly|also|a|ha|hat|nos|nous|uns|mi|nam)\s){0,2}(?:sent|told|gave|shared|showed|lent|provided|recalled|remembered|remembers|recalls|tells|enviou|contou|partilhou|mostrou|envió|contó|compartió|envoyé|raconté|partagé|schickte|geschickt|erzählte|erzählt|przysłała?"
    r"|wysłała?|opowiedziała?|przekazała?|прислала?|рассказала?|передала?|надіслала|надіслав|розповіла|розповів|передав)(?![^\W_])"
    r"|(?:,\s?|\s?\()(?:(?:telephone|phone|personal|oral|video|family)\s)?(?:interview|e-?mail|letter|conversation|pers\.? comm|personal communication|entrevista|wywiad|rozmowa|gespräch|интервью|інтерв['’]ю)(?![^\W_])", re.IGNORECASE)
# "accessed 3 May 2026" and "scan 2019" give the year of a visit or a copy.
VISIT_YEAR_RE = re.compile(
    r"(?<![^\W_])(?:accessed|viewed|seen|retrieved|consulted|copied|scanned|digiti[sz]ed|transcribed|published|(?:scan|copy)(?=\s[0-9])|consultad[oa]|acedido|visto|abgerufen|dostęp|odczyt\w{0,3}|обращения|просмотр\w{0,3}|звернення)[\s:,]{1,3}(?:(?:on|in|em|a|am|en|le|w|в|z|dnia)\s)?(?:[0-9]{1,2}[\s./-](?:de\s)?(?:[^\W\d_]{3,12}|[0-9]{1,2})[\s./-](?:de\s)?)?\Z", re.IGNORECASE)
OWN_RE = re.compile(r"(?<![^\W_])(?:(his|sein\w{0,2})|(her|ihr\w{0,2})|its|own|sw[oe]\w{0,3}|сво\w{1,3}|seus?|suas?|ses|sa)(?![^\W_])", re.IGNORECASE)
AT_PLACE_RE = re.compile(r"(?<![^\W_])(?:in|at|near|from|aus|z|ze|из|w|we|pod|в|во|у|под|під|bei|im|à|em|en)\s(?:(?-i:[A-ZĄĆĘŁŃÓŚŹŻА-ЯЁІЇЄҐÀ-Þ])[^\W\d_]{0,30}(?!['’])(?:[\s-]|\b)){1,3}", re.IGNORECASE)
# Words with a capital letter that name nobody.
NO_NAME_WORD_RE = re.compile(
    r"(?<![^\W_])(?:photo(?:graph)?|picture|portrait|this|here|for|from|at|on|in|the|foto|zdjęcie|bild|zum|am|im|nach|nachdem|(?-i:Tage?n?|Wochen?|Monate?n?|Jahre?n?|Stunden?)|z|w|na|dla|po|фото(?:графия|графія)?|на|в|у|до|к|pour|le|la|les|après)(?![^\W_])", re.IGNORECASE)
PICTURE_OF_RE = re.compile(r"(?<![^\W_])(?:photo(?:graph)?|picture|portrait|foto|bild|retrato)\s(?:of|von|de|du|da|do)\s", re.IGNORECASE)
# "the 75th birthday of Mary Martin (1921–2000)"
NAMED_AFTER_RE = re.compile(r"\w{0,4}\s{1,3}(?:(?:of|von|de|du|da|do|for|für)\s|d['’])?[A-ZĄĆĘŁŃÓŚŹŻА-ЯЁІЇЄҐÀ-Þ][^\W\d_]{1,30}(?:[ -][A-ZĄĆĘŁŃÓŚŹŻА-ЯЁІЇЄҐÀ-Þ][^\W\d_]{1,30}){0,4}\s?[,(]\s?(?:(?:born|b\.|ur\.|geb\.|род\.|нар\.|née?|\*)\s?)?")
CSS_FILE_RE = re.compile(r"url\(\s*(?:\"([^\"\n]+)\"|'([^'\n]+)'|([^\s\"'()]+))\s*\)", re.IGNORECASE)
SIC_RE = re.compile(r"(?<![^\W_])sic(?![^\W_])", re.IGNORECASE)
# The arrows that show who descends from whom. A <-> joins a couple.
KIN_ARROW_RE = re.compile("[→⇒]|(?<!<)->")
BACK_ARROW_RE = re.compile("←|<-(?!>)")
PAIR_SIGN_RE = re.compile("[→←↔⇒⇔]|<->|->|<-")
MARRIED_ROW_RE = re.compile(r"spouse|marri|wife|husband|couple|sibling|brother|sister")
# A row head or a card with such a word may name nobody.
NO_NAME_RE = re.compile(
    r"(?<![^\W_])(?:parents?|child(?:ren)?|spouse|subject|living|private|unknown|unnamed|withheld|hidden|n\.? ?n|nieznan\w{1,3}|żyjąc\w{1,3}|неизвест\w{1,4}|невідом\w{1,4}|unbekannt\w{0,2}|lebend\w{0,2})(?![^\W_])|\?")
# An entry that only points to the entry before it.
IBID_RE = re.compile(r"(?:ib[ií]d(?:em)?|tamże|там же|там само|ebd|ebenda|idem)(?![^\W_])|(?:id|ib)(?:\Z|\.?,|\.\s?(?:pp?|ff?|fol|ss?|str|k|act|akt|bl|стр|с|л)(?![^\W_]))")
# One evidence row can be about all of these people.
SHARED_ROW_RE = re.compile(r"(?<![a-z])(?:grand|god|step)?(?:parents|children|siblings|brothers|sisters|sons|daughters|twins|spouses|wives|husbands)(?![a-z])")
# A home folder names the user. /Users/Shared and an address such as example.org/home/page/ do not.
HOME_PATH_RE = re.compile(
    r"(?:(?<![\w./~:-])|(?<=file://)|(?<=file:)|(?<=localhost))(?:/Users/(?!Shared\b)[^\s/<>\"']|/home/[^\s/<>\"'][^/\n<>\"]{0,60}/[^\s<>\"'])"
    r"|(?<![^\W_])(?i:[a-z]:[\\/](?:Users|Documents and Settings)[\\/](?!(?:Public|Default|All Users)\b))[^\s\\/<>\"']")
# A folder name can hold spaces, as in C:\\Users\\Ada Mill\\My tree\\a.txt.
SHOWN_PATH_RE = re.compile(
    rf"(?:{HOME_PATH_RE.pattern})(?:[^\s\\/<>\"']{{0,80}}(?:[ ](?![A-Za-z]:|/)[^\s\\/<>\"']{{1,80}}){{0,3}}[\\/]){{0,30}}(?:[^\s\\/<>\"'.,;]{{0,80}}(?:[ ][^\s\\/<>\"'.,;]{{1,80}}){{0,5}}\.[A-Za-z]\w{{1,4}}(?!\w)|[^\s<>\"']*)")
PRINT_CSP = (
    "default-src 'none'; script-src 'none'; connect-src 'none'; "
    "frame-src 'none'; object-src 'none'; media-src 'none'; "
    "img-src file: data:; font-src file: data:; style-src 'unsafe-inline'; "
    "base-uri file:; form-action 'none'"
)


CSS_REMOTE_RE = re.compile(
    r"@import\b|url\(\s*(?:['\"]\s*)?(?:https?:|//|ftp:)", re.IGNORECASE
)
REMOTE_URL_RE = re.compile(r"\s*(?:https?:|ftp:|[\\/]{2})", re.IGNORECASE)

# [2] or [2, f. 14v]. A list of bare numbers such as [2, 3] names no single source.
CITATION_RE = re.compile(r"\[([0-9]+)(?:\s*[,;:](?![0-9,;:\s]*\])[^\]]*)?\]")
# A plain [7] may be a citation unless it is a folio, a count, or the second date of 1 [13] January.
# [2, 9], [5–7] and [9, f. 14v] count too. The limits keep a long unclosed bracket fast.
PLAIN_CITATION_RE = re.compile(
    r"\[([0-9]{1,2}(?:\s?[-\u2013]\s?[0-9]{1,2})?(?:\s*[,;]\s*[0-9]{1,2}(?:\s?[-\u2013]\s?[0-9]{1,2})?){0,9})(\s*(?:[,;]|:(?![0-9]))[^\[\]]{0,200})?\](?!\w)"
)
LOCATOR_WORDS = (
    r"(?:pp?|ff?|fol|folios?|fo|ss?|str|kk?|karta|nr|no|act|akt|bl|blatt|seite|page|image|img|frame|entry|item|sheet|"
    r"vol|poz|ark|лл?|лист|сс?|стр|кадр|акт|зап|арк|спр)\b\.?"
)
# Only a page, folio or act number after the comma shows that [9, f. 14v] cites a source. [42, no 2nd wife] does not.
LOCATOR_INSIDE_RE = re.compile(
    rf"\s*[,;:]\s*(?!no\s+[0-9]+(?:st|nd|rd|th)\b)(?:{LOCATOR_WORDS}|[№#])\s*[0-9]", re.IGNORECASE
)
LOCATOR_BEFORE_RE = re.compile(rf"(?:\b{LOCATOR_WORDS}|[№#])\s*$", re.IGNORECASE)
# A row that names a record by its number, such as "act 28" or "fonds 5".
NAMED_RECORD_RE = re.compile(
    rf"(?<![^\W_])(?!no\s+[0-9]+(?:st|nd|rd|th)\b)(?:{LOCATOR_WORDS}|fonds?|series|file|volume|register|zesp(?:ół|\.)?|sygn(?:atura|\.)?|bestand|фонд|опись|опис|дело|справа|[№#])\s{{0,3}}(?:(?:no|nr)\b\.?\s?|[№#]\s?)?[0-9]",
    re.IGNORECASE)
# A spoken label such as "Source [2]" or "Source [2, f. 14v]" names one source. A year has four digits.
SPOKEN_SOURCE_RE = re.compile(r"[^\d\[\]]*\[([0-9]{1,3})(?:\s*[,;:][^\[\]]*)?\]\W*")
SPOKEN_LIST_RE = re.compile(r"\[([0-9]{1,3}(?:\s*[,;]\s*[0-9]{1,3})+)\]")
SPOKEN_NUMBER_RE = re.compile(r"\[([0-9]{1,3})(?=(?:\s*[,;:][^\[\]]{0,200})?\])")
COUNT_AFTER_RE = re.compile(
    r"\s*(?:(?:pp?|str|s|k|лл?|с|стр|bl)\.|(?:years?|yrs?|months?|weeks?|days?|leaves|leaf|folios?|pages?|images?|children|"
    r"lat|lata|rok\w*|miesi\w+|tygodni\w*|dni|kart\w*|ans|anni|años|рок\w+|"
    r"лет|года?|месяц\w*|недел\w*|дн\w+|лист\w*|jahre?n?|monate?n?|wochen?|tagen?|blatt|seiten?)\b)",
    re.IGNORECASE,
)
# [7] January and [7]-летняя supply a missing number. "May" is also a verb, so it needs a year.
SUPPLIED_NUMBER_RE = re.compile(
    r"-[^\W\d]|\.?\s+(?:(?:may|march|mars|mai|maj\w*)\s+[0-9]{4}\b|(?:januar|februar|martii|april|maii|jun[ei]|jul[yi]|august|"
    r"septem|o[ck]to|novem|de[cz]em|märz|stycz|lut[ey]|mar[cz][ae]|kwie[ct]|czerw|lip(?:ca|iec)|sierp|wrze[sś]|pa[zź]dz|listopad|grud|"
    r"январ|феврал|март|апрел|ма[йя]\b|июн|июл|август|сентябр|октябр|ноябр|декабр|"
    r"січ[не]|лют|берез|квіт|трав|черв|лип[не]|серп|верес|жовт|груд)\w*)",
    re.IGNORECASE,
)
# www.example.org or example.org/page without https:// reads as a local path.
WEB_ADDRESS_RE = re.compile(r"www\.|(?:[\w-]+\.)+[^\W\d_]{2,}/", re.IGNORECASE)
DAY_BEFORE_RE = re.compile(r"\b([0-9]{1,2})\s*$")
QUOTE_TAGS = {"blockquote", "q", "pre", "code"}
# The working files of a case, which can hold people that the report leaves out.
CASE_FILES = {
    "person-register.csv", "artifact-register.csv", "claims-register.csv", "relationship-register.csv", "search-log.csv",
    "artifact-region.csv", "event-register.csv", "place-register.csv", "research-state.md", "case-intake.yaml", "scan-log.jsonl",
}
PRIVATE_NAME_RE = re.compile(
    r"(?:process|sources)\.md|.*\.(?:vcf|zip|7z|rar|tar|tgz|tar\.gz)"
    r"|.*\.(?:ged|uged|gedcom|gramps|gpkg|ftw|ftm|ftmb|ftmpkg|mftpkg|mftsql|rmtree|rmgc|rmgb|rmbackup|gdz|paf|gw|fdb|fh_data|ahn|familyfile[0-9]{0,2}|heredis)"
    r"(?:~|\.(?:txt|gz|bak))?", re.IGNORECASE | re.DOTALL)
# Raw data and match lists under the names that the testing companies give them.
DNA_NAME_RE = re.compile(
    r"dna[-_ ]{0,3}match|(?:ancestry|living)[-_ ]?dna|(?<![a-z])raw[-_ ]{0,3}dna|dna[-_ ]{0,3}raw(?![a-z])|shared[-_ ]{0,3}match|family[-_ ]?finder[-_ ]?match|\Agenome_"
    r"|(?:autosomal|x[-_ ]?chromosome)[-_ ]{0,3}o3[678](?![0-9])|(?<![a-z])chrom[-_ ](?:autosomal|x)(?![a-z])|(?<![a-z])one[-_ ]?to[-_ ]?many(?![a-z])", re.IGNORECASE)
DNA_SUFFIX_RE = re.compile(r"\.(?:txt|csv|tsv|xlsx?)(?:\.gz)?\Z", re.IGNORECASE)
# A copy of a working file, such as person-register.xlsx, "Copy of person-register.csv" or person-register.csv.bak. The endings belong to
# the kind of the file. "research-state-archives.md" names an archive.
TABLE_ENDINGS = {"csv", "tsv", "xlsx", "xlsm", "xls", "ods", "numbers"}
CASE_COPIES = [
    (re.compile(r"(?<![^\W_])(?:" + "|".join(sorted(re.escape(name[:-4]) for name in CASE_FILES if name.endswith(".csv"))) + r")(?![^\W_])"), TABLE_ENDINGS),
    (re.compile(r"(?<![^\W_])research-state(?![^\W_]|[ _-](?:archiv|librar|museum|universit|record))"), {"md", "markdown"}),
    (re.compile(r"(?<![^\W_])case-intake(?![^\W_])"), {"yaml", "yml"}), (re.compile(r"(?<![^\W_])scan-log(?![^\W_])"), {"jsonl"}),
    (re.compile(r"(?<![^\W_])(?:online-changes|archive-visit)(?![^\W_])"), {"md", "markdown", "html", "htm", "pdf"}),
]
BACKUP_RE = re.compile(r"(?:~|\.(?:bak|old|gz|txt))\Z")
PRIVATE_FOLDERS = {"vault", "requests"}
INTERVIEW_RE = re.compile(r"interview|entrevista|intervista|wywiad[ _-]z(?![^\W_])|интервью|інтерв", re.IGNORECASE)
DOCUMENT_SUFFIXES = {".pdf", ".docx", ".xlsx", ".odt"}
IMPORT_FOLDERS = {"manual", "familysearch", "gwar"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".svg", ".bmp", ".tif", ".tiff", ".jp2", ".heic"}
# Keys of shared cloud files. A short or plain ticket number is no key.
SHARE_KEY_RE = re.compile(
    r"[?&#;](?:(?:rlkey|resourcekey)=[^&#;\s\[]|ticket=(?=[^&#;]{0,200}[a-z])(?=[^&#;]{0,200}[0-9])[^&#;\s\[]{8})", re.IGNORECASE
)
# The whole address of a shared cloud folder or file is its key.
SHARE_LINK_RE = re.compile(
    r"//(?:www\.)?(?:drive\.google\.com/drive/(?:u/[0-9]+/)?folders/[^/?#\s]|(?:drive|docs)\.google\.com/[^?#\s]{1,300}\?(?:[^#\s]{0,300}&)?usp=(?:sharing|share_link|drive_link)"
    r"|drive\.google\.com/(?:a/[^/?#\s]{1,80}/)?(?:file/(?:u/[0-9]{1,3}/)?d/[^/?#\s]|(?:open|uc)\?(?:[^#\s]{0,300}&)?id=[^&#\s])"
    r"|(?:dl\.|m\.)?dropbox(?:usercontent)?\.com/sh?/[^/?#\s]|(?:disk\.(?:360\.)?yandex\.[a-z.]{2,6}|yadi\.sk|yadi\.sh)/[dia]/[^/?#\s]|cloud\.mail\.ru/public/[^/?#\s]"
    r"|photos\.app\.goo\.gl/[^/?#\s]|photos\.google\.com/share/[^/?#\s]|1drv\.ms/[^?#\s]|onedrive\.live\.com/[^#\s]{0,300}[?&]authkey=[^&#\s]|[\w-]{1,63}\.sharepoint\.com/:[a-z]:/"
    r"|icloud\.com/(?:iclouddrive/[^/?#\s]|(?:sharedalbum|photos)/[^#\s]{0,20}#[^\s])|share\.icloud\.com/[^/?#\s]{1,40}/[^/?#\s]"
    r"|we\.tl/t-[^/?#\s]|wetransfer\.com/downloads/[^/?#\s]|mega(?:\.co)?\.nz/(?:(?:folder|file)/[^#\s]{1,100}#[^\s]|#F?![^\s]))", re.IGNORECASE
)
# A shared chat or notebook of an AI service. The plain address of the service holds nothing private.
AI_CHAT_RE = re.compile(
    r"//(?:www\.)?(?:(?:chatgpt\.com|chat\.openai\.com|claude\.ai|gemini\.google\.com|g\.co/gemini|grok\.com|copilot\.microsoft\.com)/shares?/|notebooklm\.google\.com/notebook/)[^/?#\s]", re.IGNORECASE)
# Citation marks that open only inside the chat.
AI_MARK_RE = re.compile(r"【[0-9]{1,4}(?::[0-9]{1,4})?†[^】\0]{0,200}】|(?<![^\W_])(?:cite)?turn[0-9]{1,3}(?:search|view|news|fetch|file|image|academia)[0-9]{1,3}"
                        r"|contentReference\s?\[oaicite|\[cite_start\]|\[cite:\s?[0-9][0-9,\s-]{0,60}\]")
# Markdown that a browser shows as typed text: **bold** and [text](address). In "Mill** and Ola**" and **/**/1879 the stars have another meaning.
MARK_BOLD_RE = re.compile(r"(?<![\w*])\*{2,3}(?=[^\W_]|[\"'\u201c\u201e\u00ab(\[])(?:[^*\0]|\*(?!\*)){1,300}?(?<=[^\s*])\*{2,3}(?![\w*])")
MARK_LINK_ENDINGS = "|".join(sorted(s[1:] for s in IMAGE_SUFFIXES | DOCUMENT_SUFFIXES | RECORDING_SUFFIXES | {".html", ".htm", ".md", ".txt", ".csv"}))
MARK_LINK_RE = re.compile(
    r"\]\(\s?<?(?:(?:https?://|mailto:|file:|www\.|\.{1,2}/)[^\s()<>\0]|#[^\W\d_]"
    rf"|(?:[^\s()<>\0/]{{1,100}}/[^()<>\n\0]{{1,200}}?|[^\s<>\0]{{1,200}}?)\.(?:{MARK_LINK_ENDINGS})(?!\w))", re.IGNORECASE
)
# An Obsidian link: a file, a heading, another label, a register ID or a name of two words. [[illegible]] and [[1]] are marks of an editor.
MARK_WIKI_RE = re.compile(
    r"!\[\[[^\[\]\n\0]{1,200}\]\]|\[\[(?=[^\[\]\n\0]{0,200}[|#/]|[^\W\d_]{1,10}-[0-9]|[^\[\]\n\0]{1,200}\.[a-z]{2,4}\]|(?-i:[^\W\d_a-zà-öø-ÿа-яёіїєґąćęłńśźżčěřšťůž])[^\W\d_]{1,40}\s[^\W_])[^\[\]\n\0]{1,200}\]\]")
# A browser ends an open paragraph before each of these.
ENDS_PARAGRAPH = set("address article aside blockquote details div dl fieldset figure footer form h1 h2 h3 h4 h5 h6 header hr main nav ol p pre section table ul".split())
BLOCK_TAGS = ENDS_PARAGRAPH | {"td", "th", "tr", "li", "dt", "dd", "caption", "br", "summary", "figcaption", "title"}
STYLE_SHOW_RE = re.compile(r"(?:^|;)\s*(display|visibility)\s*:\s*([a-z-]+)(\s*!\s*important)?")
CHARSET_RE = re.compile(r"charset\s*=\s*[\"']?\s*([\w.:-]+)", re.IGNORECASE)
UTF8_NAMES = {"utf-8", "utf8", "unicode-1-1-utf-8"}
# Numbers that can cite a source: [2], [1, 2], [1-3] and "Source 2".
NUMBER_SIGN = r"(?:(?:(?:nos?|nr[ns]?|n[úu]ms?|n|č|number|numer|номер)\b\.?|№{1,2}|\#)\s{0,3}(?:[º°]|\[[oº°]\])?\s{0,3})"
# "Source 1 and 2 children" names one source.
NO_SOURCE_NEXT = (rf"(?![0-9]{{1,3}}(?:(?:st|nd|rd|th)\b|{COUNT_AFTER_RE.pattern}|{SUPPLIED_NUMBER_RE.pattern}"
                  r"|\s{1,3}(?:sons?|daughters?|brothers?|sisters?|dzieci|syn\w*|cór\w*|kinder|söhne|töchter|дет\w+|сын\w*|доч\w+|діт\w+|син\w*)\b))")
# In "Sources: 2 birth acts" the 2 is a count.
SOURCE_COLON = rf"\s{{0,3}}:\s{{0,3}}(?!{NUMBER_SIGN}?[0-9]{{1,3}}\s{{1,3}}(?!oraz\b)[^\W\d_]{{4}}){NO_SOURCE_NEXT}"
SOURCE_NUMBERS = (
    r"\b(?:(?:sources?|źród\w{1,6}|quellen?|источник\w{0,3}|джерел\w{0,3}|fuentes?|font[ei]|fontes|kilder?|källa|källor"
    r"|prameny?|zdroje?|bron(?:nen)?|források?|[הבלו]?מקור(?:ות)?)"
    rf"(?:{SOURCE_COLON}|\s{{1,3}})|(?:źr|src|ист|джер)(?:\.?{SOURCE_COLON}|\.\s{{0,3}}|\s{{1,3}}))"
    rf"(?:{NUMBER_SIGN}(?=[0-9]){NO_SOURCE_NEXT})?"
    r"([0-9](?:[0-9,;\s\u2013-]"
    rf"|(?:&\s{{0,3}}{NUMBER_SIGN}?|(?<=[\s,;])(?:(?:and|und|u\.|oraz|et|og|och|en|та|[iyeиій])\s{{1,3}}{NUMBER_SIGN}?|{NUMBER_SIGN}))(?=[0-9]){NO_SOURCE_NEXT}){{0,40}})"
)
SOURCE_NUMBERS_RE = re.compile(SOURCE_NUMBERS, re.IGNORECASE)
CITED_NUMBERS_RE = re.compile(r"\[\s{0,3}([0-9][^\[\]]{0,200})\]|" + SOURCE_NUMBERS, re.IGNORECASE)
# In "Source 2, 14" the 14 may be a page. "Sources 2, 14" names two sources.
ONE_SOURCE_RE = re.compile(r"(?:source|źródł(?:o|e|em|u)|quelle|источник(?:а|у|е|ом)?|джерел(?:о|і|у|ом)|fuente|fonte|src|źr|ист|джер)(?![^\W_])", re.IGNORECASE)
SPACED_CITATION_RE = re.compile(r"\[\s{0,3}([0-9]{1,2}(?:\s{0,3}[,;\u2013-]\s{0,3}[0-9]{1,2}){0,9})\s{0,3}(?=[\],;)])")
UNIT_BEFORE_RE = re.compile(r"(?:(?<![^\W\d_])(?:[kcdm]?m|[кдсм]?м|ha|ft|in|yd|mi)|(?<![0-9])[0-9]{1,2})\s{0,2}\Z")
# Raised digits such as ¹ or ¹⁻³ cite a source, but ² and ³ after a unit do not.
# "lines [4-6]", "1879 [10-12]" and "k. 12 [13-14]" give a range of the record and no sources.
RANGE_OF_RECORD_RE = re.compile(
    r"(?:[0-9][,.]?|(?<![^\W_])(?:lines?|lea(?:f|ves)|rows?|columns?|cols?|verso|recto|children|child|people|persons?|houses?|weeks?|months?|years?|ages?|aged|about|circa|ca|approximately|streets?|stron[ay]?|wiersz\w{0,2}|"
    r"kolumn\w|dzieci|dom(?:y|u|ów)?|około|ok|kinder|haus|häuser|zeilen?|spalten?|alter|etwa|строк\w|столб\w{1,4}|дет[ие]й?|дома?|около|рядк\w{1,2}|стовп\w{1,4}|діт\w{1,2}|будин\w{1,3}|близько)\.?)\s{0,3}\Z", re.IGNORECASE)
RAISED = "⁰¹²³⁴-⁹"
PLAIN_DIGITS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")
RAISED_RE = re.compile(rf"((?<![^\W\d_])(?:[kcdm]?m|[кдсм]?м|ha|ft|in|yd|mi)\s?(?=[²³](?![{RAISED}])))?([{RAISED}]+)(?:[⁻–-][{RAISED}]+)?")

# "Telefon do kuzynki Ewy: 601 234 567" has words between the phone word and a full number.
PHONE_AFTER_WORDS_RE = re.compile(
    r"(?<![^\W_])(?:t[eé]l(?:efon\w{0,6}|ephone)?|phone|mobile|тел(?:ефон\w{0,3})?)\b[^\d\n:|]{1,40}:\s{0,3}\+?[0-9](?:[ ().-]{0,2}[0-9]){8,13}(?!\d)", re.IGNORECASE
)
# The same words in more languages. Words that also name a thing or a person need a full number.
PHONE_WORDS = (r"tel(?:é|e\u0301?)fonos?|telefon[ei]|telefoon(?:nummer)?|telem(?:ó|o\u0301?)vel|m(?:ó|o\u0301?)vil|cellular[ei]|(?:matka)?puhelin(?:numero)?|tlf|whats ?app"
               r"|tlm|telem|viber|t(?:ā|a\u0304)lr(?:unis)?|τηλ(?:(?:[έε]|ε\u0301)φωνο)?|[הבלמו]?טלפון|(?:ال)?هاتف")
MORE_PHONES_RE = re.compile(
    rf"(?<![^\W_])(?:{PHONE_WORDS})\b{_PHONE_FILLER}{_NO_PHONE.replace('{G}', '1')}\d(?:{_PHONE_GAP}{{0,3}}\d){{5,14}}(?!\d)"
    rf"|(?<![^\W_])(?:{PHONE_WORDS})\b[^\d\n:|]{{1,40}}:\s{{0,3}}\+?[0-9](?:[ ().-]{{0,2}}[0-9]){{8,13}}(?!\d)"
    r"|(?<![^\W_])(?<!folha de )(?<!prova de )(?<!hoja de )(?<!prueba de )(?<!planche )(?<!planche-)(?:contact|contacto|contato)\b(?!\s(?:sheets?|prints?|strips?)\b)(?![^\n:|]{0,40}(?:film|proces|regist|livro|folha|cota|rolo|reference|número de))[^\d\n:|]{1,40}:\s{0,3}\+?[0-9](?:[ ().-]{0,2}[0-9]){8,13}(?!\d)"
    rf"|(?<![^\W_])(?:portable|celular|signal|mobil(?:nummer|e?nr)?|mobiel|gsm|puh|κιν(?:ητ[όο])?|נייד|(?<!folha de )(?<!prova de )(?<!hoja de )(?<!prueba de )(?<!planche )(?<!planche-)(?:contact|contacto|contato)){_PHONE_FILLER}{_NO_PHONE.replace('{G}', '2')}"
    rf"\d(?:{_PHONE_GAP}{{0,3}}\d){{8,14}}(?!\d)"
    rf"|[☎☏✆📞📱]\ufe0f?{_PHONE_FILLER}{_NO_PHONE.replace('{G}', '3')}\d(?:{_PHONE_GAP}{{0,3}}\d){{5,14}}(?!\d)", re.IGNORECASE
)
# Parts of these words. A plain search for them spares most reports the slow one.
PHONE_PARTS = "viber signal tālr ta\u0304lr ☎ ☏ ✆ 📞 📱 fono fone foni telefoon telem vil cellular puh tlf whats τηλ טלפון هاتف portable celular mobil mobiel gsm κιν נייד contact contato tlm".split()
# Each phone number holds six digits near each other. This quick test spares most reports the two slow searches.
SIX_DIGITS_RE = re.compile(rf"\d(?:{_PHONE_GAP}{{0,3}}\d){{5}}")
# The same, without the many lives such as 1872–1949. The phone patterns then read only the text around a number.
PHONE_RUN_RE = re.compile(rf"(?<!\d)(?:(?:1[5-9]|20)[0-9]{{2}} ?[\u2013-] ?(?:1[5-9]|20)[0-9]{{2}}(?!{_PHONE_GAP}{{0,3}}\d)|(\d(?:{_PHONE_GAP}{{0,3}}\d){{5}}))")
# A number of the United States or Canada without a phone word: (555) 123-4567, 555-123-4567 or 555.123.4567.
AMERICAN_PHONE_RE = re.compile(
    r"(?<![\w./=#&?%-])(?<![0-9]:)(?:\+?1[ .-]?)?(?:\([2-9][0-9]{2}\)\s?[0-9]{3}[-. \u2010\u2011\u2013]|[2-9][0-9]{2}([-.\u2010\u2011\u2013])[0-9]{3}\1)[0-9]{4}(?![\w-]|\.\w|/(?![2-9][0-9]{2}[-.])\w)")
AMERICAN_QUICK_RE = re.compile(r"[2-9][0-9]{2}[).\u2010\u2011\u2013-]\s?[0-9]{3}[-. \u2010\u2011\u2013][0-9]{4}")
# Usual ways to write a phone number that a call number can share. They give a note, and the family copy keeps them.
LOOSE_PHONE_RE = re.compile(
    r"(?<![\w./=#&?%+-])(?<![0-9][ \u00a0])(?:8[ -]?\(?[0-9]{3}\)?[ -][0-9]{3}[ -][0-9]{2}[ -][0-9]{2}|0[0-9]{4}[ -][0-9]{6}|0[0-9]{2}[ -][0-9]{4}[ -][0-9]{4}|0[0-9]{3}[ -][0-9]{3}[ -][0-9]{3}"
    r"|0[0-9](?:[ .][0-9]{2}){4}|\(0?[0-9]{2}\)\s?[0-9]{3}[ -][0-9]{2}[ -][0-9]{2}|[2-9][0-9]{2}[ /][0-9]{3}-(?!(?:1[5-9]|20)[0-9]{2}(?![0-9]))[0-9]{4}"
    r"|[2-9][0-9]{2}[ \u00a0][0-9]{3}[ \u00a0](?!1[5-9][0-9]{2}(?![0-9])|20[0-3][0-9](?![0-9]))[0-9]{4})(?![\w-]|[ \u00a0][0-9]|[./]\w)")
# Only a long run of digits and signs can hold one of these numbers.
NUMBER_RUN_RE = re.compile(r"[(+0-9][-0-9( .][-0-9() ./\u00a0\u2010\u2011\u2013]{7,}")
# A phone number without a phone word: nine digits, or ten or eleven after a zero. The words before it decide, and it gets a note only.
NAMED_PHONE_RE = re.compile(
    r"(?<![\w./=#&?%+-])(?<![\W\d_]:)(?<![0-9][ \u00a0])(?!00)(?:[0-9]{9}|[0-9]{3}([ \u00a0.-])[0-9]{3}\1[0-9]{3}|(?![0-9]{1,2}[ ./-][0-9]{1,2}[ ./-](?:1[5-9]|20)[0-9]{2})0[0-9](?:[ \u00a0/-]?[0-9]){8,9})"
    r"(?![\w/=]|[ \u00a0.-]?[0-9])")
# One quick search for the digits that can start such a number spares the slow pattern at each letter.
NAMED_PHONE_QUICK_RE = re.compile(r"[0-9](?:(?=[0-9]{2}[ \u00a0.-]?[0-9]{3})|(?<=0)(?=[0-9][ \u00a0/-]?[0-9]))")
POSTCODE_QUICK_RE = re.compile(r"[0-9](?:(?=[0-9]{3})(?!(?<=[12])(?:(?<=1)[5-9]|(?<=2)0)[0-9]{2}(?:[,.;:)\0\n]|\s[^A-Z]))|(?=[0-9]-[0-9]{3})|(?=[0-9]{2}[ \u00a0][0-9]{2})|(?=[A-Za-z0-9]?[ \u00a0][0-9][A-Za-z]))")
CONTACT_RE = re.compile(
    r"(?<![^\W_])(?:call|ring|phone|text|message|reach|contact|write\s(?:to|me|us)|ask\sfor|speak\sto|ligue|ligar|telefon[ea]r?|contact[eao]r?|contato|escrev[ae]r?|fale|llam[ea]r?|escrib[ae]r?|zadzwoń\w{0,3}|dzwoń\w{0,3}"
    r"|dzwonić|napisz\w{0,3}|pisz\w{0,3}|kontakt\w{0,8}|skontaktuj\w{0,3}|anrufen|ruf\w{0,3}|schreib\w{0,3}|erreichbar|appele[rz]|écri(?:re|vez)|joindre|(?:по)?звон\w{2,5}|(?:на)?пиш\w{2,4}|связ\w{2,8}|обращ\w{2,8}|дзвон\w{2,5}|зателефон\w{2,5}|зверта\w{2,6})(?![^\W_])", re.IGNORECASE)
# An archive, a registry or another office. Its own phone number and address are no private detail.
OFFICE_RE = re.compile(
    r"(?<![^\W_])(?:(?:(?:[^\W\d_]{3,12})?archiv(?!ist|ar)|arquiv(?!ist)|archiw(?!ist)|archief|архив(?!ист|ариус)|архів(?!іст|аріус)|bibliot(?!h?e[ck]ar)|библиот(?!екар)|бібліот(?!екар)|librar(?=y|i(?!an))|muse[uo]|musée|muzeum|музе[йяю]|conservat[oó]ri|registr(?=y)|parafi|paróqui|parroqui|paroiss|pfarr(?=amt|ei|büro)"
    r"|парафі|dioces|standesamt|cemiter|cemetery|cementerio|cmentarz|friedhof|кладбищ|universi|institut|towarzystw|familysearch|ancestry|findagrave|myheritage|geneteka)\w{0,12}"
    r"|registo\scivil|registro\scivil|urz(?:ąd|ędu|ędzie)|usc|загс\w?|рацс\w?|society|sociedade|offices?|câmara\smunicipal|(?:town|city)\shall|rathaus|consulate|consulado|konsulat|embassy"
    r"|church(?=\sof)|(?:the|parish|holy|st\.?|saint)\s(?:[^\W\d_]{1,20}\s){0,2}church|parish\b(?!\s?,))(?![^\W_])", re.IGNORECASE)
STREET_RE = re.compile(
    r"(?<![^\W_])(?:street|st|road|rd|lane|ln|avenue|ave?|drive|dr|close|crescent|terrace|court|way|place|square|boulevard|blvd|highway|rua|r|avenida|travessa|largo|praça|praceta|estrada|calle|c/|plaza|paseo|carrer|rue|place|chemin|allée|via|viale|piazza|corso"
    r"|ul|ulica|ulicy|al|aleja|aleje|os|osiedle|pl|plac|ул|улица|вул|вулиця|просп\w{0,6}|пр-т|пер|переулок|провулок|площадь|площа|iela|[^\W\d_]{2,30}(?:str|straße|strasse|gasse|weg|platz|allee|ring|damm|ufer|markt|gatan|gata|vej|straat|laan|gade)|weg|platz|allee|ring|markt)(?![^\W_])", re.IGNORECASE)
WORD_BEFORE_RE = re.compile(r"([^\W\d_]*[a-zа-яіїєґ]{2})\.?\s\Z")
LOW_CODE_RE = re.compile(r"(?<![\w/.=-])[a-z]{1,2}[0-9][a-z0-9]?[ \u00a0][0-9](?!st|nd|rd|th)[a-z]{2}(?![\w/=-])")
POSTCODE_RE = re.compile(
    r"(?<![\w/.=-])(?:((?-i:[A-Z]{1,2}[0-9][A-Z0-9]?[ \u00a0][0-9][A-Z]{2}|[A-Z][0-9][A-Z][ \u00a0][0-9][A-Z][0-9]))|([0-9]{4,5}-[0-9]{3}|[0-9]{2}-[0-9]{3})"
    r"|[0-9]{5}(?:-[0-9]{4})?|[0-9]{6}|[0-9]{3}[ \u00a0][0-9]{2}|[0-9]{4}[ \u00a0]?[A-Z]{2}|(?!1[5-9]|20)[1-9][0-9]{3}(?=\s" + _CAPITAL + r"))(?![\w/=-]|[ \u00a0.]?[0-9])")
# "1900 Oak Street" after a comma is a house, and "In 1900, Oak Street" is a year.
YEAR_HOUSE_RE = re.compile(rf"(?:\A|[,\0])\s?(?:1[5-9]|20)[0-9]{{2}}\s(?:{_CAPITAL}[\w'’-]{{0,30}}\s){{1,3}}(?i:{STREET_RE.pattern})")
HOUSE_RE = re.compile(r"(?<![\w./=-])(?!(?:1[5-9]|20)[0-9]{2}(?![0-9]))[0-9]{1,4}(?:\s?[A-Za-z](?![^\W_]))?(?:[/-][0-9]{1,4}[A-Za-z]?)?(?![\w=-])")
# A name or a title: words with a capital, and the small words inside it.
TITLE_JOINS = r"(?:(?:da|de|do|dos|das|di|del|della|la|le|van|von|der|den|of|the|in|em|w|we|в|у)\s){0,2}"
CAPITAL_RUN_RE = re.compile(rf"(?<![^\W_]){_CAPITAL}[\w'’-]{{0,40}}(?:\.?\s{{1,2}}{TITLE_JOINS}{_CAPITAL}[\w'’-]{{0,40}}){{0,8}}")
# "12 Museum Street" and "Rua do Arquivo 12" name no office.
OFFICE_STREET_RE = re.compile(rf"[0-9]{{1,4}}[A-Za-z]?\s(?:{_CAPITAL}[\w'’-]{{0,30}}\s){{1,3}}(?i:{STREET_RE.pattern})|(?i:{STREET_RE.pattern})\.?\s{TITLE_JOINS}{_CAPITAL}[\w'’-]{{0,30}}(?=\s[0-9])")
ROOM_WORDS = set("reading room rooms main front desk reception secretariat general enquiries inquiries information service services customer opening hours public search copy copies department head sala de leitura secretaria atendimento recepção czytelnia sekretariat informacja kancelaria читальный зал приёмная приемная lesesaal auskunft salle lecture accueil".split())
PIECE_END_RE = re.compile(rf"(?<=\w{{4}})[.!?]\s{{1,9}}(?={_CAPITAL})|[;\0]")
NO_NAME_BEFORE_RE = re.compile(r"(?:population|total|sum|ludność|população|población|einwohner|bevölkerung|население|населення|process[oe]?|proceso|registr?o|dossier|case|file|item|image|akte|fall|sprawa|rejestr|дело|справа|реестр|реєстр|folha|imagem|imagen|\w*marke|\w*nummer)\Z", re.IGNORECASE)
WRITTEN_AT_RE = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}(?:\s?[\[(]\s?(?:at|@)\s?[\])]\s?|\s@\s?|@\s)(?:[\w-]{1,63}\.){1,8}[^\W\d_]{2,24}\b", re.IGNORECASE)
# A film, an act or a call number can look the same, so the word before it decides.
RECORD_WORD_RE = re.compile(
    r"(?:(?:micro|mikro)?film\w{0,2}|rolls?|reels?|vol(?:umes?)?|books?|acts?|akt\w{0,2}|entry|entries|pages?|pp?|ff?|fol(?:ios?)?|images?|img|items?|records?|cert(?:ificates?)?|files?|series|fonds?"
    r"|ref(?:erences?)?|sygn(?:atur\w{0,2})?|signatur|zesp(?:ół|o\u0301ł)?|bestand|inv(?:entar\w{0,2})?|cases?|doc(?:uments?)?|code|id|rg|mg|dgs|fhl|lds|nara"
    r"|acc(?:essions?)?|box(?:es)?|barcodes?|petitions?|declarations?|folders?|lots?|dossiers?|registre|registers?|cat(?:alog(?:ue)?)?|serial|isbn"
    r"|bundles?|tek[aiąę]|sections?|kart[ayęą]|sheets?|plots?|graves?|memorial|neg(?:atives?)?"
    r"|микрофильм\w{0,2}|пл[её]нк\w|фонд\w{0,2}|опис[ьи]|дел[оа]|справ[аи]|акт\w{0,2}|запис[ьи]|лист\w{0,2}|шифр|арк)", re.IGNORECASE)
NUMBER_WORDS = {"no", "nos", "nr", "nrs", "num", "number", "numbers", "numer", "nummer", "№", "#"}
NUMBER_JOINS = {",", ";", "&", "/", "and", "i", "und", "et", "e", "y", "и", "і", "та"}
# A full stop after another word ends the sentence, as in "He read the book. 555-123-4567".
SHORT_WORDS = {"no", "nos", "nr", "vol", "p", "pp", "f", "ff", "fol", "img", "cert", "ref", "sygn", "zesp", "inv", "doc", "id", "akt", "арк", "cat", "acc", "ser", "neg"}
RECORD_TOKEN_RE = re.compile(r"[^\W\d_]+\.?|[0-9][0-9.-]*|[№#,;&/]")
# The next numbers in a list such as "Tel. 601 234 567, 602 345 678 or 603 456 789".
NEXT_NUMBER = (r"(?!(?:1[5-9]|20)[0-9]{2}(?![0-9])|[0-9]{1,2}[ ./-][0-9]{1,2}[ ./-](?:1[5-9]|20)[0-9]{2}(?![0-9])"
               r"|[0-9][ .]?[0-9]{3}[ .]?[0-9]{3}\s(?!(?:or|and|i|lub|oraz|oder|und|или|и|або|та|ou|et|o|y|e)(?!\w))[^\W\d_])"  # "1234567 acts" is a count.
               r"(?:\+?[0-9(](?:[ .()-]{0,2}[0-9]){6,13}|[A-Z]{1,2}[0-9]{6,9})(?!\w)")
NEXT_NUMBER_RE = re.compile(NEXT_NUMBER, re.IGNORECASE)
NUMBER_LIST_RE = re.compile(
    r"(?<=\[number\])(?:(?:\s?\([^()0-9\n]{1,20}\))?\s{0,5}(?:[,;/&\u2013-]|(?<!\w)(?:or|and|i|lub|oraz|oder|und|или|и|або|та|ou|et|o|y|e)(?!\w))\s{0,2}(?:(?:or|and)\s)?" + NEXT_NUMBER + r"){1,200}", re.IGNORECASE)
# The number itself at the end of a match, with the letters of its series. The word before it stays in the text.
NUMBER_END_RE = re.compile(
    r"(?:\+\s{0,2}|\()*(?:(?<![^\W_])(?!(?:nr|no|n(?=\.)|num|is|to|kit|id|kom|mob|моб|dom)(?![^\W\d_]))[^\W\d_]{1,3}[ -]?)?[0-9][0-9\s().\-\u2010\u2011\u2013/]*(?:[A-Z]{1,2}[0-9]?)?\Z"
    r"|(?<![^\W_])[A-Z]{4,6}[0-9]{2}[A-Z0-9]{8,14}\Z", re.IGNORECASE)
# After 12 digits, a further group that is no year belongs to a second number.
MORE_DIGITS_RE = re.compile(r"[ .-]{1,2}(?!(?:1[5-9]|20)[0-9]{2}(?![0-9]))[0-9]{3}")
TOUCHING_RE = re.compile(r"(?<![^\W_])(?:[^\W_]{1,40}|[^\W_]{1,3}-)\Z")
SHOWN_LABEL_RE = re.compile(r"[^\W\d_]{4}")
LABEL_SHIFT = 0xF0000
# "912345678. 2 filhos" and "912345678. 4.5.1872": a stop or a bracket ends the number before a count or a date.
NUMBER_STOP_RE = re.compile(
    r"(?<=[0-9])(?:\.\s|\s?\()(?=[0-9]{1,2}(?:\.?\s[^\W\d_]|([./-])[0-9]{1,2}\1(?:1[5-9]|20)[0-9]{2}(?![0-9])))")
ASTRAL_RE = re.compile(r"[\U00020000-\U0010FFFF]")
HIDDEN_LABEL_RE = re.compile(r"[\U000F0000-\U0010FFFF]+(?=\[number\])")
# What the family copy must not leave without a note: a run of six digits that is no date, or the rest of a path.
SOME_DATE_RE = re.compile(r"(?<!\d)(?:\d{1,2}[ ./-]\d{1,2}[ ./-](?:1[5-9]|20)\d\d|(?:1[5-9]|20)\d\d[ ./-]\d{1,2}[ ./-]\d{1,2}|(?:1[5-9]|20)\d\d)(?!\d)")
HIDDEN_MARK_RE = re.compile(r"\[(?:number|address|path)\]")
PATH_REST_RE = re.compile(r"(?<=\[path\])(?=[^\n|]{0,80}[\\/][^\W\d])")
# "eva@example.org:/home/eva/a.ged": the check for a home folder passes a path after a colon.
PATH_AFTER_COLON_RE = re.compile(r"(?<!\w):\x01{0,5}(?=/(?:Users|home)/[^\s/])")
# In the text that left_beside() reads, these signs stand for a tag inside a line, for <br> and for the end of a paragraph, row or list item.
TAG_MARK, BREAK_MARK, END_MARK = "\x01", "\x02", "\x03"
# A tag or a line end can cut a detail in two, so that only one part is hidden: "PESEL 855448<b>53944</b>".
CUT_DETAIL_RE = re.compile(
    r"(?<=\[number\])[ \u00a0().-]{0,3}\x01[\x01 \u00a0().-]{0,5}(?=[0-9])|[0-9][ \u00a0().-]{0,3}\x01[\x01 \u00a0().-]{0,5}(?=\[number\])|(?<=\[address\])\x01{1,5}(?=[\w-])|[\w.+-]\x01{1,5}(?=\[address\])"
    r"|(?<=\[path\])[ .,\u00a0-]{0,3}[\x01\x02\n][\x01\x02\n \u00a0-]{0,8}(?=[\w\\/])")
# A year on the next line is no part of a number.
CUT_NUMBER_RE = re.compile(r"(?<=\[number\])[\s\x01\x02().-]{0,3}[\n\x02][\s\x01\x02().-]{0,8}(?=[0-9])")
# A link that names a person by a phone number or an email address.
CONTACT_LINK_RE = re.compile(r"\s*(?:mailto|tel|sms):|//(?:www\.)?wa\.me/|[?&;](?:phone|tel|mobile|whatsapp|e-?mail|mail|to)=[^&]", re.IGNORECASE)
CSS_COMMENT_RE = re.compile(r"/\*.*?(?:\*/|\Z)", re.DOTALL)
# Prompts of the Markdown template that are left in the HTML report.
SQUARE_PROMPT_RE = re.compile(r"\[(?:Status|YYYY-MM-DD)\](?!\s?\[sic|[\[(])|\[List each independence_group [^\[\]]{1,200}\.\]")
# "The column reads [Status]" gives the words of a source.
SOURCE_SAYS_RE = re.compile(r"(?<![^\W_])(?:reads?|says?|headed|heading|labell?ed|titled|entitled|marked)\s{1,3}[\"'“„«‘]?\Z", re.IGNORECASE)
SQUARE_START_RE = re.compile(r"\[(?:[A-Z][^\[\]]{4}|parent-of\s/)")
# Each identity number has six digits near each other. A plain search for these words before them spares most reports the slow one.
LONG_NUMBER_RE = re.compile(r"\d(?:[ .-]?\d){5}")
IDENTITY_PARTS = ("pesel ssn social passport paszport reisepass personalausweis identity dowód паспорт снилс инн іпн рнокпп pasaporte passeport passaporto documento cédula identit"
                  " sécurité gedmatch 23andme dna днк adn kit").split()
# Tax, citizen and patient numbers of Portugal, Brazil, Poland and Mexico. The short names count in capitals only, and BI needs 8 digits. The last two forms need no name.
MORE_IDENTITY_RE = re.compile(
    r"(?<![\w/])(?:(?:NIF|CPF|NIP|NISS|C\.P\.F\.|N\.I\.F\.|(?i:cart(?:ã|a\u0303?)o de cidad(?:ã|a\u0303?)o|bilhete de identidade|n(?:ú|u\u0301?)mero de contribuinte|utente))"
    r"(?:[^\w\n]{0,4}(?:(?i:n|nr|no|num|núm|número|numer)(?![^\W_ºª])[^\w\n]{0,4}(?:[ºª][^\w\n]{0,4})?)?|[^\d\n:|]{1,40}:\s{0,3})" + _NO_PHONE.replace("{G}", "1") +
    r"[0-9](?:[ .-]?[0-9]){7,10}(?![0-9])|(?:BI|B\.I\.)[^\w\n]{0,4}(?:[nN](?![^\W_ºª])[^\w\n]{0,4}(?:[ºª][^\w\n]{0,4})?)?" + _NO_PHONE.replace("{G}", "2") +
    r"[0-9](?:[ .-]?[0-9]){7}(?:[ -][0-9])?(?![ .-]?[0-9])|[A-Z]{4}[0-9]{6}[HMX][A-Z]{5}[A-Z0-9][0-9](?![^\W_])|[0-9]{8}[ -]?[0-9][ -]?[A-Z]{2}[0-9](?![^\W_]))")
# Most texts hold none of these signs, which spares them the slow search.
MORE_IDENTITY_QUICK_RE = re.compile(r"[A-Z]{4}[0-9]{6}|[0-9][ -]?[A-Z]{2}[0-9]")
# "Paszport z 12.03.1912" gives the date of a passport.
DATE_END_RE = re.compile(r"(?<!\d)(?:\d{1,2}[ ./-]\d{1,2}[ ./-](?:1[5-9]|20)\d\d|(?:1[5-9]|20)\d\d[ ./-](?:\d{1,2}[ ./-]\d{1,2}|(?:1[5-9]|20)\d\d))\Z")
# Marks that an author leaves for the next session. Capitals only, because "todo" is a Spanish word.
MARK_RE = re.compile(r"(?<![\w/.<&#" + ESCAPED + r"-])(?:TODO|TBD|TBC|FIXME|XXX)(?![\w-])")
# XXX is also the number 30, so it needs a sign of open work after it. A Spanish heading can hold TODO.
OPEN_WORK = r"(?:check|fix|add|find|verify|ask|see|write|confirm|get|replace|sprawdz|проверить|перевірити|prüfen)"
MARK_XXX_RE = re.compile(rf"\s{{0,3}}(?:\?\?|:?\s{{0,3}}{OPEN_WORK}\b)", re.IGNORECASE)
SPANISH_AFTER_RE = re.compile(r"\s{1,3}(?:EL|LA|LO|LOS|LAS|UN|UNA|O|A|OS|AS|SOBRE|SU|MI|ES|EST[AEO]|ESO|QUE|DE|EN|Y|E|MUNDO|TIPO|TIEMPO|TEMPO)(?!\w)")
SPANISH_BEFORE_RE = re.compile(r"(?<!\w)(?:SOBRE|ANTE|CON|COM|DE|DEL|EL|EN|EM|LO|O|POR|PARA|Y|E|A)\s{1,3}$")
# TBC is also tuberculosis, but in "Death date: TBC" the author waits for an answer.
ILLNESS_CAUSE = (r"cause|illness|disease|diagnos|przyczyn|chorob|(?:todes|sterbe|krankheits)?ursache|krankheit|причин|болезн|заболеван|хвороб|захворюван|диагноз|діагноз")
ILLNESS_CAUSE_RE = re.compile(rf"\b(?:{ILLNESS_CAUSE})", re.IGNORECASE)
ILLNESS_RE = re.compile(
    rf"\b(?:{ILLNESS_CAUSE}|died|death|sick|ill\b|tuberc|tuberk|gruź|zmar|śmier|chorow|chory\b|chora\b|sanator|tod(?:es)?\b|gestorb|starb|verst|krank|lungs?\b|lunge|płuc"
    r"|туберк|чахот|умер|смерт|помер|болел|хвор|сухот)|\b(?:na|an|on|had|has|hatte|mia[lł]\w{0,2}|of|from|with|von|mit|на|от|від)\s{1,3}\Z", re.IGNORECASE)
FACT_WORD = (r"(?:dates?|year|places?|location|name|surname|age|act|number|data|daty|rok|miejsce|nazwisko|imię|akt|datum|jahr|ort|\w{1,20}(?:ort|datum|jahr)|name|дата|год|место|имя"
             r"|фамилия|акт|рік|місце|ім['’]я|прізвище)")
FACT_WORD_RE = re.compile(rf"\b{FACT_WORD}\b", re.IGNORECASE)
FACT_BEFORE_RE = re.compile(rf"\b{FACT_WORD}\s{{1,3}}\Z", re.IGNORECASE)
LABEL_BEFORE_RE = re.compile(r"([^:.;,|()\r]{1,80}):\s{0,5}\Z")
# A stop after a short word such as "zm." ends no sentence.
SENTENCE_END_RE = re.compile(r"(?<=\w{4})[.!?](?=\s)|[;|\r]")
QUOTED_RE = re.compile(
    '"[^"]{1,1000}"|„[^“”„]{1,1000}[”“]|“[^“”]{1,1000}”|«[^«»]{1,1000}»|»[^«»]{1,1000}«|‚[^‚‘’]{1,1000}[‘’]|‘[^‘]{1,1000}?’(?!\\w)|(?<!\\w)\'(?!\\d)[^\']{1,300}\'(?!\\w)'
)
# UTF-8 letters that a program read as cp1252, such as Ã³ for ó. The last sign of a pair can also be a quotation mark, a dash or
# a footnote number after an ordinary capital, as in CAFÉ… and “IRMÃ”. Such a pair needs a small letter before it, or a letter after it.
UTF8_TAIL = "".join(chr(b) if b in (0x81, 0x8D, 0x8F, 0x90, 0x9D) else bytes([b]).decode("cp1252") for b in range(0x80, 0xC0))
COMMON_TAIL = "‘’“”‹›«»…–—•·²³¹\xa0\xad"
CLEAR_TAIL = "".join(c for c in UTF8_TAIL if c not in COMMON_TAIL)
DAMAGED_RE = re.compile(
    rf"\ufffd|[ÃÄÅÎÏÐÑ][{CLEAR_TAIL}]|(?<=[a-zß-ÿ])[ÃÄÅÎÏÐÑ][{COMMON_TAIL}]|[ÃÄÅ][“”«»²³¹](?=[^\W\d_])|(?<![^\W_])Ã[‘’–—](?=[a-zß-ÿ])|Ã\xad(?=[a-zß-ÿ])"
    rf"|Â[°©®§½¼¾±]|â[€„‚][{UTF8_TAIL}]|á[ƒ‚][{UTF8_TAIL}]|ï¿½|ï»¿|×[{CLEAR_TAIL}]×[{UTF8_TAIL}]"
)
DAMAGED_START_RE = re.compile("[ÂÃÄÅÎÏÐÑ×âáï\ufffd]")  # Most reports lack these signs, so one quick search spares them the long one.
TAG_START_RE = re.compile(r"<(?:!--|[!?]|/?([a-z][^\s/>]*))", re.IGNORECASE)
TAG_END_RE = re.compile(r">|=\s*([\"'])")
RAW_TEXT_TAGS = {"style", "script", "title", "textarea"}


def other_calendar_day(before: str, number: str, after: str) -> bool:
    """Recognize 1 [13] January and January 1 [13], 1879, where the days differ by 10 to 13."""
    day = DAY_BEFORE_RE.search(before)
    return bool(day and max(int(day[1]), int(number)) <= 31 and 10 <= abs(int(day[1]) - int(number)) <= 13
                and re.match(r"\s+[^\W\d]|,?\s+[0-9]{4}\b", after))


def holds_login(url: str) -> bool:
    """Tell whether a web address may hold a login or key. No permanent link is as long as the limit, which keeps the check fast."""
    if len(url) > 4000:
        return True
    url = EMPTY_URL_FIELD_RE.sub("", re.sub("%5bhidden%5d", "[hidden]", url, flags=re.IGNORECASE))
    if SHARE_KEY_RE.search(unquote(unquote(url))):
        return True
    try:
        return _clean_url(url) != url
    except RecursionError:
        return False


# In [1, p. 2] the 2 is a page.
PLACE_IN_SOURCE_RE = re.compile(r"\b(?!źr|src|ист|джер)[^\W\d_]{1,4}\.?\s?[0-9]+\w{0,3}(?:\s?[-\u2010-\u2014]\s?[0-9]+)?", re.IGNORECASE)


@lru_cache(maxsize=1000)
def plain_grade(label: str) -> str:
    """Give the grade of a label such as "Probable (one record)", or nothing if the label has a doubt or a second grade."""
    words = re.findall(r"[^\W\d_]+", label.casefold())
    if words and words[0] in GRADE_CLASSES and "?" not in label and len(GRADE_CLASSES.keys() & words) == 1 and GRADE_END_RE.match(label):
        return words[0]
    translated = TRANSLATED_GRADES_RE.fullmatch(label)
    return translated.lastgroup or "" if translated else ""


@lru_cache(maxsize=1000)
def near_grade(word: str) -> str:
    """Give the grade that a misspelled word such as "provn" is nearest to, or nothing."""
    if not word.isascii() or len(word) > 15 or word in NOT_MISSPELLED:
        return ""
    # "Improbable" and "Resolved" say the opposite, so the first letter must fit.
    return "".join(difflib.get_close_matches(word, [grade for grade in GRADE_CLASSES if grade[0] == word[0]], 1, 0.8))


def name_words(text: str) -> set[str]:
    """Give the words of a name without accents."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.casefold().replace("ł", "l")) if not unicodedata.combining(c))
    return set(re.findall(r"[^\W\d_]+", plain))


def one_name(a: str, b: str) -> bool:
    """Tell whether two words differ in their ending only, as Kowalski and Kowalska do. Piotr and Piotrowski are two names."""
    same = len(os.path.commonprefix((a, b)))
    longest = max(len(a), len(b)) - same
    return longest <= 3 if same > 3 else same == 3 and longest <= 1


def scripts_of(text: str) -> set[str]:
    return {unicodedata.name(c, "?").split()[0] for c in set(text) if c.isalpha()}


def birth_year(text: str) -> int | None:
    """Give the year of birth on a family card. A bound such as "before 1880" is no year."""
    year = YEAR_RE.search(text)
    return int(year[0]) if year and BIRTH_BEFORE_RE.fullmatch(text[:year.start()][-60:]) else None


def may_be_living(text: str) -> bool:
    """Tell whether the years on a card hold a recent year and no death."""
    text = UNKNOWN_DEATH_RE.sub(" ", text[:300])  # More text than this is no life span.
    year = YEAR_RE.search(text)
    now = time.localtime().tm_year
    if not year or not now - LONG_LIFE <= int(year[0]) <= now or DIED_AFTER_RE.search(text) or STILLBORN_RE.search(text):
        return False
    before, after = text[:year.start()], text[year.end():]
    following = YEAR_RE.search(after)
    if following and LIFE_SPAN_RE.search(re.sub(r"-[0-9]{1,2}(?![0-9])", "", after[:following.start()])):
        return False
    died = re.search(r"(?<![^\W_])(?:f|fal)\.[^;\0]{0,20}?([0-9]{4})", after)
    if died and int(year[0]) <= int(died[1]) <= now:  # "n. 1920, f. 1990". Before the first year, "f." can be a Danish birth.
        return False
    # In "?-1995" the year is a death, and 1962-97 ends in 1997. In 12-03-1995 and 1995-03 the dash belongs to the date.
    short = re.match(r"\s?[-\u2010-\u2015]\s?([0-9]{2})(?![0-9])", after)
    return not (re.search(r"(?:\A|[^0-9\s])\s{0,3}[-\u2010-\u2015]\s{0,3}\Z", before) or short and int(short[1]) > 12)


def wrong_days(text: str) -> list[str]:
    """Give the written days that no calendar has or that lie in the future. A source can hold one, so [sic] after a date settles it."""
    wrong = []
    today = time.localtime()[:3]
    matches = [*WRITTEN_DAY_RE.finditer(text)]
    for found, following in zip(matches, [m.start() for m in matches[1:]] + [len(text)]):
        day, month, year = int(found[1]), MONTHS.index(found[2][:3].lower()) + 1, int(found[3])
        # The Julian calendar has 29 February 1900, and Sweden had 30 February 1712.
        last = 30 if month in {4, 6, 9, 11} else 31 if month != 2 else 30 if year == 1712 else 28 + (year % 4 == 0)
        if (not 1 <= day <= last or (year, month, day) > today) and not SIC_RE.search(text[found.end():following].partition(";")[0]):
            wrong.append(" ".join(found[0].split()))
    return wrong


def numbers_in_brackets(text: str) -> str:
    """Write raised citation numbers such as \u00b9 as [1]."""
    if re.search(f"[{RAISED}]", text):
        return RAISED_RE.sub(lambda m: m[0] if m[1] else f"[{m[0].translate(PLAIN_DIGITS)}]", text)
    return text


# The state of a report table that has no open row.
NO_ROW = {"row": "", "row_from": (0, 0, 0), "row_cited": False, "cell_cited": False, "cell": (0, 0), "row_span": 0, "spanned": 0}


class ReportInspector(html.parser.HTMLParser):
    """Collect visible text and images while rejecting active HTML and unknown tags."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.in_style = False
        self.chunks: list[str] = []
        self.chunk_lines: list[int] = []
        self.images: list[tuple[str, int]] = []
        self.style_files: list[tuple[str, int]] = []  # The files that a style names, such as a background.
        self.file_links: list[tuple[str, int]] = []
        self.login_links: list[int] = []
        self.share_lines: set[int] = set()
        self.chat_lines: set[int] = set()
        self.problems: list[str] = []
        self.notes: list[str] = []
        self.comments: list[int] = []
        self.escaped: list[tuple[str, int]] = []
        self.ids: dict[str, int] = {}
        self.named_anchors: set[str] = set()
        self.fragments: dict[str, int] = {}
        self.aria_refs: dict[tuple[str, str], int] = {}
        self.grade_links: list[tuple[str, str, str, int]] = []
        self.link_line = 0
        self.problem_lines: dict[int, str] = {}  # The lines that belong to a problem, by its place in the list.
        self.misspelled: dict[str, list[int]] = {}
        self.rows: dict[str, list[str]] = {}
        self.citation: tuple[str, int, int, str] | None = None
        self.superscripts: list[int] = []
        self.last_link = ("", 0)
        self.citation_numbers: list[tuple[str, str, int]] = []
        self.card = self.summary = self.row = self.label_tag = ""
        self.label_depth = self.label_start = 0
        self.badge: tuple[str, str, int, int] | None = None
        self.badge_depth = 0
        self.source_list = 0
        self.source_number = self.source_item = 1
        self.source_numbers: dict[str, int] = {}
        self.last_source: int | None = None
        self.plain_citations: list[tuple[str, bool, int, str, str, int]] = []
        self.in_link = False
        self.quotes = 0
        self.title: tuple[int, int, int] | None = None
        self.has_elements = self.has_text = False
        self.whole_page = False
        self.charset: tuple[str, int] | None = None
        self.comment_letters = 0
        self.contacts: list[int] = []
        self.typed_phone = self.typed_address = False
        self.breaks: dict[int, list[str]] = {}
        self.quoted: set[int] = set()
        self.hidden: list[int] = []
        self.hiding: tuple[str, int, int, int] | None = None
        self.source_entries: list[tuple[int, int, list[str]]] = []
        self.source_lists = 0
        self.number_lines: dict[int, list[tuple[int, int]]] = {}
        self.cited_text: list[str] = []
        self.entry_starts: list[tuple[int, int, int, int]] = []
        self.entries: list[tuple[int, int, int, str]] = []
        self.entry_chunks: list[tuple[int, int]] = []  # The first chunk of each entry, and the one after it.
        self.entry_filled = 0  # The images and problems before the open entry.
        self.empty_entries: list[tuple[int, int, bool]] = []
        self.cards: list[tuple[str, int, list[str]]] = []
        self.field: tuple[str, str, int, int, int] | None = None
        self.odd_years: list[tuple[int, str]] = []
        self.row_heads: dict[str, str] = {}
        self.row_from = (0, 0, 0)
        self.row_cited = self.cell_cited = False
        self.cell = (0, 0)  # The rows that a cell spans, and where its text starts.
        self.row_span = self.spanned = 0  # The rows that a cell with a source covers.
        self.outer_rows: list[dict[str, object]] = []  # The open rows around a table in a cell.
        self.uncited_rows: list[int] = []
        self.home_paths: list[int] = []
        self.identities: list[int] = []
        self.people: list[dict[str, object]] = []  # The family cards, also those without a link.
        self.person: tuple[str, int] | None = None  # The tag of the open card and its depth.
        self.recent_years: list[int] = []
        self.recent_births: list[int] = []
        self.for_family = False  # The check of a family copy names these years in one note with the births.
        self.labels: list[tuple[str, int]] = []
        self.long_lives: list[tuple[int, str]] = []
        self.tree_rows: list[int] = []  # The number of cards before each row of the tree.
        self.tree_lines: list[tuple[str, int, int, int]] = []
        self.card_colors = False
        self.quoted_prompts: list[tuple[str, int]] = []
        self.worded_rows: list[int] = []
        self.day_cell: tuple[int, int] | None = None
        self.wrong_days: list[tuple[int, str]] = []
        self.cited_places: list[tuple[int, bool, bool]] = []  # The line of each cited text, and whether it is a link or quotation, or raised.

    def collect_links(self, tag: str, attrs: dict[str, str | None]) -> None:
        line = self.getpos()[0]
        anchor = attrs.get("id") or ""
        if anchor:
            if anchor in self.ids:
                self.problems.append(f"duplicate id #{anchor} on lines {self.ids[anchor]} and {line}")
            else:
                self.ids[anchor] = line
        classes = (attrs.get("class") or "").split()
        for attr in ("aria-labelledby", "aria-describedby") if attrs else ():
            for target in (attrs.get(attr) or "").split():
                self.aria_refs.setdefault((attr, target), line)
        if tag in {"a", "area"}:
            href = (attrs.get("href") or "").strip()
            fragment = href[1:].partition(":~:")[0] if href.startswith("#") else ""
            if fragment:
                self.fragments.setdefault(fragment, line)
            if (self.row or self.outer_rows) and href not in {"", "#"} and not re.match(r"(?:mailto|tel):|#(?:relationship-|person-|tree-|[^0-9]*$)", href, re.IGNORECASE):
                if self.row:
                    self.row_cited = self.cell_cited = True
                for outer in self.outer_rows:
                    if outer["row"]:
                        outer["row_cited"] = outer["cell_cited"] = True
            if tag == "a":
                self.link_line = line
                if name := attrs.get("name"):
                    self.named_anchors.add(name)
                self.card = fragment if "person-card" in classes else ""
                if self.card:
                    self.cards.append((fragment, line, []))
                self.summary = fragment if "tag" in classes and not self.row else ""
                if fragment and unquote(fragment).startswith("source-"):
                    self.citation = (fragment, len(self.chunks), line, attrs.get("aria-label") or "")
        if self.person and self.person[0] == tag:
            self.person = (tag, self.person[1] + 1)
        elif "person-card" in classes:
            self.person = (tag, 1)
            self.people.append({"line": line, "name": "", "years": "", "years_line": line, "status": "", "role": "", "subject": "subject" in classes})
        if classes:
            self.follow_tree(classes, attrs.get("style") or "", line)
        if self.field and self.field[1] == tag:
            self.field = (*self.field[:2], self.field[2] + 1, *self.field[3:])
        elif classes and not self.field and (kind := next((c for c in classes if c in {"person-name", "person-years", "person-status", "person-role"}), "")):
            self.field = (kind, tag, 1, len(self.chunks), line)
        if tag == "table":
            self.outer_rows.append({name: getattr(self, name) for name in NO_ROW})
            vars(self).update(NO_ROW)
        elif tag in {"tr", "tbody"}:
            self.end_row()
            if tag == "tbody":
                self.spanned = 0
        if tag in {"td", "th"}:
            self.end_cell()
            span = (attrs.get("rowspan") or "").strip()
            self.cell = (min(int(span[:9]), 1000) if span.isdecimal() else 1, len(self.cited_text))
        if self.day_cell and tag in {"td", "th", "tr", "table"}:
            self.end_day()
        if tag == "td" and "d" in classes:
            self.day_cell = (len(self.chunks), line)
        if tag == "tr":
            self.row_from = (len(self.cited_text), len(self.chunks), line)
            self.row = anchor if anchor.startswith("relationship-") else ""
            if self.row:
                self.rows.setdefault(self.row, [])
        if self.source_list or tag in {"ol", "ul", "menu"}:
            self.count_sources(tag, attrs, anchor, classes)
        colors = [c for c in classes if c in {"ok", "maybe", "no"}] if classes else classes
        plain = classes and not colors and "style" not in attrs and not GRADE_CLASSES.keys() & classes
        if ("tag" in classes or "person-status" in classes and (colors or self.card_colors)) and (len(colors) == 1 or plain) and not (self.badge and self.badge[1]):
            self.badge = (tag, "".join(colors), len(self.chunks), line)
            self.badge_depth = 1
        elif self.badge and self.badge[0] == tag:
            self.badge_depth += 1
        if self.label_tag == tag:
            self.label_depth += 1
        elif not self.label_tag and (
            self.summary or (self.card and "person-status" in classes) or (self.row and "tag" in classes)
        ):
            self.label_tag = tag
            self.label_depth = 1
            self.label_start = len(self.chunks)

    def follow_tree(self, classes: list[str], style: str, line: int) -> None:
        """Remember each solid line of the family tree."""
        if "tree-row" in classes or "spouse-group" in classes:
            self.tree_rows.append(len(self.people))
        for kind in ("mother-branch", "tree-connectors", "spouse-group"):
            if kind in classes and "uncertain" not in classes and "dashed" not in style:
                self.tree_lines.append((kind, line, len(self.people), len(self.tree_rows)))

    def solid_lines(self) -> None:
        """Note a solid tree line beside a card with a weak grade."""
        found = []
        for kind, line, at, row in self.tree_lines:
            start = self.tree_rows[row - 1] if row else 0
            end = self.tree_rows[row] if row < len(self.tree_rows) else len(self.people)
            if kind == "mother-branch":  # It runs to the last card of the row above.
                cards = self.people[max(start, at - 1):at]
            elif kind == "spouse-group":  # The grade on the card of the spouse is the grade of the marriage.
                group = self.people[start:end]
                cards = [card for card in group if not card["subject"]] if any(card["subject"] for card in group) else []
            else:  # It joins the first cards of two rows. The subject holds no grade.
                above = self.people[start:at] if row else []
                cards = self.people[at:at + 1] if any(card["subject"] for card in above) else above[:1]
            if any(plain_grade(str(card["status"])) in {"possible", "unresolved", "disproven"} for card in cards):
                found.append(line)
        if found:
            many = len(set(found)) > 1
            self.notes.append(f"review the solid tree line{'s' if many else ''} {on_lines(found)}: the card beside {'each' if many else 'it'} is Possible, Unresolved or Disproven, "
                              "but a solid line looks proven. Add the class 'uncertain' to the element of the line")

    def end_day(self) -> None:
        """Check the date in a cell of the chronology."""
        if self.day_cell:
            start, line = self.day_cell
            self.day_cell = None
            self.wrong_days += [(line, day) for day in wrong_days("".join(self.chunks[start:]))]

    def count_sources(self, tag: str, attrs: dict[str, str | None], anchor: str, classes: list[str]) -> None:
        """Follow the numbers that a browser prints for the entries of <ol class="src">."""
        if tag in {"ol", "ul", "menu"}:
            if self.source_list:
                self.source_list += 1
            elif tag == "ol" and "src" in classes and "reversed" not in attrs:
                self.source_list = 1
                self.source_lists += 1
                start = attrs.get("start") or ""
                self.source_number = int(start) if re.fullmatch(r"-?[0-9]{1,9}", start) else 1
        elif tag == "li" and self.source_list == 1:
            self.end_entry()
            value = attrs.get("value") or ""
            if re.fullmatch(r"-?[0-9]{1,9}", value):
                self.source_number = int(value)
            self.source_item = self.source_number
            self.last_source = max(self.source_item, self.last_source or self.source_item)
            self.source_entries.append((self.source_item, self.getpos()[0], []))
            self.entry_starts = [(self.source_lists, self.source_item, self.getpos()[0], len(self.chunks))]
            self.entry_filled = len(self.images) + len(self.problems)
            self.number_lines.setdefault(self.source_item, []).append((self.source_lists, self.getpos()[0]))
            self.source_number += 1
        if self.source_list and anchor and tag != "ol":
            self.source_numbers[anchor] = self.source_item
            if self.source_entries:
                self.source_entries[-1][2].append(anchor)

    def end_entry(self) -> None:
        """Keep the text of the source entry that ends here."""
        for place, number, line, start in self.entry_starts:
            self.entries.append((place, number, line, " ".join("".join(self.chunks[start:]).split())))
            self.entry_chunks.append((start, len(self.chunks)))
            if not self.entries[-1][3] and len(self.images) + len(self.problems) == self.entry_filled:
                self.empty_entries.append((number, line, any(anchor.startswith("source-") for anchor in self.source_entries[-1][2])))
        self.entry_starts = []

    def repeated_entries(self) -> None:
        """Note the entries of one source list that a reader cannot tell apart."""
        same: dict[tuple[int, str], list[tuple[int, int]]] = {}
        for place, number, line, text in self.entries:
            if text := unicodedata.normalize("NFC", text).casefold().rstrip(" ."):
                same.setdefault((place, text), []).append((number, line))
        # A list without any text and without source IDs is an empty draft.
        if empty := [f"[{number}] on line {line}" for number, line, named in self.empty_entries if named or same]:
            more = f" and {len(empty) - 10} more" if len(empty) > 10 else ""
            self.notes.append(f"review the source{'s' if len(empty) > 1 else ''} {', '.join(empty[:10])}{more}: the entry holds no text, so a reader who follows the number finds nothing. "
                              "Write out the source, or remove the entry and its citations")
        again = [entry for (_, text), entries in same.items() if len(entries) > 1 and IBID_RE.match(text) for entry in entries]
        if again:
            named = ", ".join(f"[{number}] on line {line}" for number, line in again[:10])
            more = f" and {len(again) - 10} more" if len(again) > 10 else ""
            self.notes.append(f"review the sources {named}{more}: each only points to the entry before it, such as Ibid., so a reader cannot tell which record it means. "
                              "Write out the full source in each entry")
        found = [entries for (_, text), entries in same.items() if len(entries) > 1 and not IBID_RE.match(text)]
        if found:
            groups = "; ".join(" and ".join(f"[{number}] on line {line}" for number, line in entries[:10]) for entries in found[:10])
            more = f" and {len(found) - 10} more groups" if len(found) > 10 else ""
            self.notes.append(f"review the sources {groups}{more}: their entries have the same text, so a reader may count one record as two. If they are one record, "
                              "keep one entry and cite its number. If not, add what differs, such as the act or page number")

    def names_source(self, start: int) -> bool:
        """Tell whether the text from here on cites a source by its number."""
        text = numbers_in_brackets(" ".join(self.cited_text[start:]))
        return bool(CITED_NUMBERS_RE.search(text) or re.search(r"(?<![\w-])A-[0-9]{3,}(?![0-9])", text))

    def end_cell(self) -> None:
        """Remember how many rows a cell with a source covers."""
        span, start = self.cell
        if span > max(self.row_span, 1) and (self.cell_cited or self.names_source(start)):
            self.row_span = span
        self.cell, self.cell_cited = (0, 0), False

    def end_row(self) -> None:
        """Remember a kinship row with a strong grade that names no source. A cell can cite for the rows below it too."""
        start, _, line = self.row_from
        if not line:  # The end tag has closed this row.
            return
        spanned, self.spanned = self.spanned, max(0, self.spanned - 1)
        cited = self.row_cited
        strong = self.row and any(plain_grade(label) in {"proven", "probable"} for label in self.rows[self.row])
        self.end_cell()
        if strong and not cited and not spanned and not self.names_source(start):
            words = numbers_in_brackets(" ".join(self.cited_text[start:]))
            (self.worded_rows if NAMED_RECORD_RE.search(words) else self.uncited_rows).append(line)
        if self.row_span > 1:
            self.spanned = max(self.spanned, self.row_span - 1)
        self.row, self.row_from, self.row_cited, self.row_span = "", (0, 0, 0), False, 0

    def end_field(self) -> None:
        """Read the name or the life years of a family card."""
        kind, _, _, start, line = self.field or ("", "", 0, 0, 0)
        text = " ".join("".join(self.chunks[start:]).split())
        self.field = None
        if kind == "person-name":
            if self.card and self.cards:
                self.cards[-1][2].append(unicodedata.normalize("NFC", text).casefold())
            if self.person:
                self.people[-1]["name"] = f"{self.people[-1]['name']} {unicodedata.normalize('NFC', text).casefold()}".strip()
            return
        if kind == "person-role":
            if self.person:
                self.people[-1]["role"] = text
            return
        if kind == "person-status":
            if self.person:
                self.people[-1]["status"] = unicodedata.normalize("NFC", text)
            return
        if self.person:
            self.people[-1].update(years=text, years_line=line)
        if may_be_living(text):
            self.recent_years.append(line)
        years = list(YEAR_RE.finditer(text))
        if len(years) != 2 or not LIFE_SPAN_RE.search(re.sub(r"-[0-9]{1,2}(?![0-9])", "", text[years[0].end():years[1].start()])):
            return
        first, last = (int(year[0]) for year in years)
        now = time.localtime().tm_year
        # Two years that both lie ahead belong to another calendar.
        if last < first <= 2999 or first <= now < last:
            self.odd_years.append((line, f"{first}\u2013{last}"))
        elif first + LONG_LIFE < last <= 2999 and birth_year(text):
            self.long_lives.append((line, f"{first}\u2013{last}"))

    def shared_cards(self, resolved: dict[str, str]) -> None:
        """Note the cards of several relatives that open one evidence row, unless the row is about all of them."""
        opened: dict[str, list[tuple[int, str]]] = {}
        strangers: list[int] = []
        roles = {card["line"]: str(card["role"]) for card in self.people}
        for fragment, line, names in self.cards:
            if (target := resolved[fragment]) in self.rows:
                opened.setdefault(target, []).append((line, " ".join(names)))
        for target, cards in opened.items():
            names = {name for _, name in cards}
            # A row about a couple, Jan ↔ Ola, is about both of them.
            sides = re.split("[→←⇒]|(?<!<)->", self.row_heads.get(target, ""))
            if len(cards) < 2 or names != {""} and (len(names) == 1 or any(all(name and name in side for name in names) for side in sides)) or SHARED_ROW_RE.search(target):
                strangers += [line for line, name in cards if self.not_in_row(name, roles.get(line, ""), self.row_heads.get(target, ""))]
                continue
            self.notes.append(f"review the family cards {on_lines([line for line, _ in cards])}: they open the same evidence row #{target}, so a reader may see the "
                              "evidence for another relative. Link each card to the row of its own relative. Leave it if the row is about all of them")
        if strangers:
            many = len(set(strangers)) > 1
            self.notes.append(f"review the family card{'s' if many else ''} {on_lines(sorted(strangers))}: the evidence row that {'each' if many else 'it'} opens does not hold the name on the card. "
                              "Link the card to the row of its own relative, or correct the name")

    def not_in_row(self, name: str, role: str, head: str) -> bool:
        """Tell whether a row about two people lacks the name on the card. A row can also say "Father", as the card does."""
        if {*name.split()} & {*head.split()}:
            return False
        if not name or not PAIR_SIGN_RE.search(head) or NO_NAME_RE.search(name) or NO_NAME_RE.search(head) or not scripts_of(head) <= scripts_of(name):
            return False
        words, others = name_words(f"{name} {role}"), name_words(head)
        # A very long cell holds more than two names.
        return not words & others and len(words) * len(others) < 1000 and not any(one_name(a, b) for a in words for b in others)

    def compare_kin(self) -> None:
        """Note two grades for one pair of relatives, and a parent born after the child."""
        pairs: dict[tuple[str, ...], dict[str, list[str]]] = {}
        born: dict[str, dict[int | None, int]] = {}
        for card in self.people:
            born.setdefault(str(card["name"]), {}).setdefault(birth_year(str(card["years"])), int(str(card["years_line"])))
        late = []
        for target, head in self.row_heads.items():
            if not PAIR_SIGN_RE.search(head):
                continue
            # The number of a source belongs to no name.
            names = numbers_in_brackets(head)
            if "[" in names:
                names = re.sub(r"\[[^\[\]]{0,200}\]", " ", names)
            sides = [" ".join(side.split()) for side in PAIR_SIGN_RE.split(names)]
            if len(sides) < 2 or not all(sides):
                continue
            down, up = KIN_ARROW_RE.search(head), BACK_ARROW_RE.search(head)
            order = sides if down else sides[::-1] if up else sorted(sides)
            grades = {plain_grade(label) for label in self.rows[target]} - {""}
            if len(grades) == 1:
                pairs.setdefault((*order, "" if down or up else "="), {}).setdefault(grades.pop(), []).append(target)
            if len(sides) == 2 and (down or up) and not MARRIED_ROW_RE.search(target):
                parent, child = (born.get(side, {}) for side in order)
                # Two cards with one name can be two people.
                if len(parent) == len(child) == 1 and parent is not child:
                    (first, line), (second, below) = *parent.items(), *child.items()
                    if first and second and first > second:
                        late.append(f"lines {line} and {below}")
        if late := list(dict.fromkeys(late)):
            more = f" and {len(late) - 10} more pairs" if len(late) > 10 else ""
            self.notes.append(f"review the life years on {'; '.join(late[:10])}{more}: the parent has a later birth year than the child. Compare both years with the evidence. "
                              "If the evidence row names the child first, put the parent first")
        found = [grades for grades in pairs.values() if len(grades) > 1]
        if found:
            groups = "; ".join(" and ".join(f"{grade.capitalize()} {on_lines([self.ids[target] for target in targets])}" for grade, targets in grades.items()) for grades in found[:10])
            more = f" and {len(found) - 10} more pairs" if len(found) > 10 else ""
            self.notes.append(f"review the kinship rows {groups}{more}: they name the same two people with different grades. Keep one grade for one claim. "
                              "If the rows are about different claims or namesakes, say so in the first cell")

    def repeated_numbers(self) -> None:
        """Name the first number that two sources share. In two lists it can be correct, so that is a note."""
        same: list[tuple[int, list[int]]] = []
        apart: list[tuple[int, list[int]]] = []
        for number, places in self.number_lines.items():
            if len(places) > 1:
                (same if len({n for n, _ in places}) < len(places) else apart).append((number, [line for _, line in places]))
        for found, target, start, end in (
            (same, self.problems, "", "Give each source its own number"),
            (apart, self.notes, "review the source lists: ", 'If a citation can mean both, number the second list on, as in <ol class="src" start="5">'),
        ):
            if found:
                number, lines = found[0]
                more = f" {len(found) - 1} more number{'s repeat' if len(found) > 2 else ' repeats'}." if len(found) > 1 else ""
                target.append(f"{start}{len(lines)} sources have the number {number} {on_lines(lines)}, so [{number}] names no single source.{more} {end}")

    def uncited_sources(self, linked: set[str]) -> None:
        """Note the numbered sources with an ID that no link and no number in the text names."""
        cited: set[int] = set()
        whole = numbers_in_brackets(" ".join(self.cited_text))
        over: list[re.Match[str]] = []
        for match in CITED_NUMBERS_RE.finditer(whole):
            # In [source no. 2, p. 3] the 2 is a source.
            text = " ".join([PLACE_IN_SOURCE_RE.sub(" ", match[1]), *SOURCE_NUMBERS_RE.findall(match[1])]) if match[1] else match[2]
            for first, last in re.findall(r"([0-9]{1,3})(?![0-9])(?:\s?[-\u2010-\u2014]\s?([0-9]{1,3})(?![0-9]))?", text):
                cited.update(range(int(first), int(last or first) + 1))
                if self.last_source is not None and int(last or first) > self.last_source:
                    over.append(match)
        if over:
            self.note_beyond(whole, list(dict.fromkeys(over)))
        unused = [f"[{number}] on line {line}" for number, line, ids in self.source_entries if ids and number not in cited and not linked & {*ids}] if self.whole_page else []
        if unused:
            many = len(unused) > 1
            more = f" and {len(unused) - 10} more" if len(unused) > 10 else ""
            self.notes.append(
                f"review source{'s' if many else ''} {', '.join(unused[:10])}{more}: no link and no number in the text leads to "
                f"{'them. Cite each source' if many else 'it. Cite the source'} beside the claim that it supports, or remove the entry"
            )

    def beyond_list(self, whole: str, match: re.Match[str]) -> list[tuple[int, int]]:
        """Give the numbers after the end of the source list with their places. find_plain_citations() reads [7]."""
        last = self.last_source or 0
        if match[1]:
            start = match.start()
            numbers = SPACED_CITATION_RE.match(whole, start)
            if not numbers or not any(int(number) > last for number in re.findall("[0-9]+", numbers[1])):
                return []
            before, after = whole[max(0, start - 20):start], whole[match.end():match.end() + 20]
            if LOCATOR_BEFORE_RE.search(before) or other_calendar_day(before, re.findall("[0-9]+", numbers[1])[0], after):
                return []
            return [(int(number), start) for number in re.findall("[0-9]+", numbers[1]) if int(number) > last]
        found = []
        for number in re.finditer("(?<![0-9])[0-9]{1,3}(?![0-9])", match[2]):
            end = match.start(2) + number.end()
            after = whole[end:end + 20]
            if int(number[0]) > last and not (re.match(r"[/.,:]?\w", after) or COUNT_AFTER_RE.match(after) or SUPPLIED_NUMBER_RE.match(after)):
                found.append((int(number[0]), match.start(2) + number.start()))
            if ONE_SOURCE_RE.match(match[0]):
                break
        return found

    def cites_nothing(self, text: str, place: int, is_raised: bool, number: int) -> bool:
        """Recognize a unit, a power, a fraction or supplied text."""
        if text[place] == "[" and not is_raised:
            closed = text.find("]", place, place + 100) + 1
            if not text[place + 1].isspace() or not closed or COUNT_AFTER_RE.match(text[closed:closed + 20]) or SUPPLIED_NUMBER_RE.match(text[closed:closed + 20]):
                return True
        if is_raised:
            end = re.compile(rf"\[[^\]]*\]?|[{RAISED}⁻–-]+").match(text, place)
            # m³, 10⁶ and the year 18⁷⁹ are no citations, and ⁷/₁₉ is a fraction or a date in two calendars. ¹² can be ¹ and ².
            if UNIT_BEFORE_RE.search(text[max(0, place - 6):place]) or end and re.match(r"\s?[/⁄]", text[end.end():end.end() + 2]):
                return True
            if text[place] != "[" and number > 9 and all(0 < int(digit) <= (self.last_source or 0) for digit in str(number)):
                return True
        return False

    def note_beyond(self, whole: str, over: list[re.Match[str]]) -> None:
        """Note the numbers in words, raised digits or [ 7 ] that no source has."""
        text, raised = " ".join(self.cited_text), []
        if whole != text:  # Each raised number is two signs longer now.
            raised = [m.start() + 2 * n for n, m in enumerate(m for m in RAISED_RE.finditer(text) if not m[1])]
        starts, at = [], 0
        for part in self.cited_text:
            starts.append(at)
            at += len(part) + 1
        found: dict[str, None] = {}
        known: set[tuple[str, int]] = set()  # One text can repeat a number many times on a line.
        current, seen, line = -1, 0, 0

        def locate(place: int) -> tuple[int, bool]:
            """Follow the text to this place. Tell whether a raised number starts here."""
            nonlocal current, seen, line
            shift = bisect.bisect_left(raised, place)
            is_raised = shift < len(raised) and raised[shift] == place
            place -= 2 * shift
            index = bisect.bisect_right(starts, place) - 1
            if index != current:
                current, seen, line = index, starts[index], self.cited_places[index][0]
            line += text.count("\n", seen, place)
            seen = place
            return place, is_raised or self.cited_places[index][2] and place == starts[index]

        for match in over:
            locate(match.start())
            if (match[0], line) in known:
                continue
            before = len(found)
            for number, at in self.beyond_list(whole, match):
                place, is_raised = locate(at)
                if not self.cited_places[current][1] and not self.cites_nothing(text, place, is_raised, number):
                    found[f"{number} on line {line}"] = None
            if len(found) > before:
                known.add((match[0], line))
        if found:
            many = len(found) > 1
            more = f" and {len(found) - 10} more" if len(found) > 10 else ""
            self.notes.append(f"review the source number{'s' if many else ''} {', '.join([*found][:10])}{more}: the source list ends at {self.last_source}. If this is a "
                              "citation, correct the number or add the source. Leave a number that cites nothing, such as a generation")

    def track_hidden(self, tag: str, attrs: dict[str, str | None]) -> None:
        """Follow the outermost element that a browser does not show."""
        if self.hiding:
            name, depth, line, start = self.hiding
            if tag == "img":
                self.hidden.append(line)
            elif name == "p" and tag in ENDS_PARAGRAPH:
                self.end_hidden()
            elif tag == name:
                self.hiding = (name, depth + 1, line, start)
        if self.hiding or tag in {"style", "script"}:
            return
        # The last declaration counts, and one with !important beats the others.
        rules = STYLE_SHOW_RE.findall((attrs.get("style") or "").lower())
        style = {name: value for name, value, _ in sorted(rules, key=lambda rule: bool(rule[2]))}
        if style.get("visibility") != "hidden" and style.get("display", "none" if "hidden" in attrs else "") != "none":
            return
        if tag == "img":
            self.hidden.append(self.getpos()[0])
        elif tag not in {"br", "hr", "wbr", "col", "meta", "area"}:
            self.hiding = (tag, 1, self.getpos()[0], len(self.chunks))

    def end_hidden(self) -> None:
        if self.hiding and "".join(self.chunks[self.hiding[3]:]).strip():
            self.hidden.append(self.hiding[2])
        self.hiding = None

    def check_links(self) -> None:
        self.end_row()
        self.end_day()
        self.end_entry()
        # Resolve forward references after parsing, with literal targets before decoded ones.
        targets = self.ids.keys() | self.named_anchors
        for (attr, target), line in self.aria_refs.items():
            if target not in self.ids:
                self.problems.append(f"missing {attr} target #{target} on line {line}")
        resolved = {f: f if f in targets else unquote(f) for f in self.fragments}
        self.repeated_numbers()
        self.repeated_entries()
        self.shared_cards(resolved)
        self.compare_kin()
        self.solid_lines()
        if self.uncited_rows:
            many = len(set(self.uncited_rows)) > 1
            self.notes.append(f"review the kinship row{'s' if many else ''} {on_lines(self.uncited_rows)}: the grade is Proven or Probable, but the row names no source. "
                              "Add the link or number of the source, such as [1], or lower the grade")
        if self.worded_rows:
            many = len(set(self.worded_rows)) > 1
            self.notes.append(f"review the kinship row{'s' if many else ''} {on_lines(self.worded_rows)}: the grade is Proven or Probable, and the row names a record in words but not the number "
                              "of its source. Add the number of that record in the source list, such as [1]")
        if self.recent_years and not self.for_family:
            self.notes.append(f"review the life years {on_lines(self.recent_years)}: they hold a year of the last {LONG_LIFE} years and no death, so the person may be living. "
                              "Before you share the report, ask for consent or hide the details. If the person died, add the year of death")
        if self.long_lives:
            more = f" and {len(self.long_lives) - 10} more" if len(self.long_lives) > 10 else ""
            self.notes.append(f"review the life years {', '.join(f'{years} on line {line}' for line, years in self.long_lives[:10])}{more}: the life is longer than {LONG_LIFE} years. "
                              "Compare them with the evidence")
        if self.wrong_days:
            more = f" and {len(self.wrong_days) - 10} more" if len(self.wrong_days) > 10 else ""
            self.notes.append(f"review the date {', '.join(f'{day} on line {line}' for line, day in self.wrong_days[:10])}{more}: the calendar has no such day, or the day lies in the future. "
                              "Compare it with the source. If the source has this date, add [sic]")
        if self.odd_years:
            more = f" and {len(self.odd_years) - 10} more" if len(self.odd_years) > 10 else ""
            self.notes.append(f"review the life years {', '.join(f'{years} on line {line}' for line, years in self.odd_years[:10])}{more}: the last year is before the "
                              "first one or lies in the future. Compare them with the evidence")
        for grade, lines in self.misspelled.items():  # The word can be the surname of a living person, so do not repeat it.
            self.notes.append(f"review the grade {on_lines(lines)}: it is not one of the five grades. The nearest is {grade.capitalize()!r}, with the class "
                              f"{GRADE_CLASSES[grade]!r}. Correct the word, or leave it if the label is no grade")
        self.uncited_sources(set(resolved.values()))
        for fragment, target in resolved.items():
            if target not in targets and target.lower() != "top":
                self.problems.append(f"broken internal link #{fragment} on line {self.fragments[fragment]}")
        for fragment, number, line in self.citation_numbers:
            target = resolved[fragment]
            if re.fullmatch(r"source-[0-9]+", target) and target != f"source-{number}":
                self.problems.append(f"citation [{number}] links to #{target} on line {line}")
            elif self.source_numbers.get(target, int(number)) != int(number):
                self.problems.append(
                    f"citation [{number}] on line {line} opens #{target}, printed as number "
                    f"{self.source_numbers.pop(target)}. Put the source list in number order"
                )
        for number, located, line, before, after, chunk in self.plain_citations:
            after = (after + "".join(self.chunks[chunk:chunk + 3]))[:20]
            if self.last_source is not None and int(number) > self.last_source and not (
                LOCATOR_BEFORE_RE.search(before) or COUNT_AFTER_RE.match(after) or SUPPLIED_NUMBER_RE.match(after)
                or other_calendar_day(before, number, after)
            ):
                if located:
                    self.problems.append(
                        f"citation [{number}] on line {line} has no source, because the source list ends at "
                        f"{self.last_source}. Correct the number or add the source"
                    )
                else:
                    self.notes.append(
                        f"review [{number}] on line {line}: the source list ends at {self.last_source}. If this is a "
                        "citation, correct the number or add the source. Leave supplied text, such as a date or an age"
                    )
        checked = set()

        def problem(text: str, where: str) -> None:
            self.problem_lines[len(self.problems)] = where
            self.problems.append(text)

        for fragment, grade, origin, line in self.grade_links:
            target = resolved[fragment]
            if target not in targets or not target.startswith("relationship-"):
                continue
            labels = self.rows.get(target)
            if labels is None:
                if origin == "summary":
                    problem(f"summary target #{target} is not an evidence row", f"link on line {line}")
                continue
            if not labels and origin == "summary":
                problem(f"missing evidence grade for summary target #{target}", f"link on line {line}, evidence row on line {self.ids[target]}")
            elif len(labels) > 1 and target not in checked:
                problem(f"multiple evidence grades for #{target}", f"evidence row on line {self.ids[target]}")
            elif len(labels) == 1 and labels[0] and grade and grade.casefold() != labels[0].casefold() and not (
                    plain_grade(grade) and plain_grade(grade) == plain_grade(labels[0])):
                problem(
                    f"status mismatch for #{fragment}: {origin} says {without_private(grade)!r}, "
                    f"evidence row says {without_private(labels[0])!r}",
                    f"{origin} on line {line}, evidence row on line {self.ids[target]}"
                )
            checked.add(target)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # Markdown tables often hold <br>, so it does not make a file HTML.
        if tag not in {"br", "title"}:
            self.has_elements = True
        if tag in ACTIVE_TAGS:
            self.problems.append(f"active or external HTML tag is forbidden on line {self.getpos()[0]}: <{tag}>")
        elif tag not in STATIC_TAGS:
            raw = self.get_starttag_text() or f"<{tag}>"
            self.problems.append(f"unfilled placeholder or unsupported tag on line {self.getpos()[0]}: {without_private(raw)}")
            # Avoid spurious attribute errors on English words inside <placeholder text>
            return
        elif attrs and any(v is None and k not in BARE_ATTRS and not k.startswith("data-") for k, v in attrs):
            self.problems.append(
                f"unfilled placeholder or unknown attribute on line {self.getpos()[0]}: {without_private(self.get_starttag_text() or '')}"
            )
            return
        attr_map = dict(attrs)
        if tag in BLOCK_TAGS:
            self.breaks.setdefault(len(self.chunks), []).append(tag)
        for key in ("title", "alt", "aria-label", "content") if attrs else ():
            if (value := attr_map.get(key)) and (key != "content" or tag == "meta"):
                value = URL_RE.sub(" ", value)
                phone = bool(find_phones(value))
                if phone or EMAIL_RE.search(value):
                    self.contacts.append(self.getpos()[0])
                    self.typed_phone |= phone
                if HOME_PATH_RE.search(value):
                    self.home_paths.append(self.getpos()[0])
                if identity_places(value):
                    self.identities.append(self.getpos()[0])
                if birth_places(value):
                    self.recent_births.append(self.getpos()[0])
                self.labels.append((value, self.getpos()[0]))
        self.whole_page = self.whole_page or tag in {"html", "head", "body", "title"}
        if self.hiding or "style" in attr_map or "hidden" in attr_map:
            self.track_hidden(tag, attr_map)
        if tag == "meta" and not self.charset:
            declared = attr_map.get("charset") or ""
            if (attr_map.get("http-equiv") or "").strip().lower() == "content-type":
                declared = declared or "".join(CHARSET_RE.findall(attr_map.get("content") or "")[:1])
            if declared.strip():
                self.charset = (declared.strip(), self.getpos()[0])
        if tag == "title":
            self.title = (len(self.chunks), len(self.problems), self.getpos()[0])
        elif tag == "a":
            self.in_link = "href" in attr_map
            href = attr_map.get("href")
            if href is not None and href.strip() in {"", "#"}:
                self.notes.append(
                    f'review the link on line {self.getpos()[0]}: href="{href.strip()}" leads nowhere. Add the address, '
                    "use #top for the start of the report, or remove the link and keep its text"
                )
            elif href is None and not attr_map.keys() & {"id", "name", "aria-current", "aria-disabled"}:
                self.notes.append(f"review the link on line {self.getpos()[0]}: it has no href. Add the address, or remove the <a> tag and keep its text")
        elif tag in QUOTE_TAGS:
            self.quotes += 1
        elif tag == "sup":
            self.superscripts.append(len(self.chunks))
        self.collect_links(tag, attr_map)
        if tag == "meta" and (attr_map.get("http-equiv") or "").strip().lower() == "refresh":
            self.problems.append(f"meta refresh redirect is forbidden on line {self.getpos()[0]}")
        raw_prompt: bool | None = None  # One search serves all attributes of a tag.
        for key, value in attrs:
            if key.startswith("on") or key in {"srcdoc", "ping", "action", "formaction", "srcset"}:
                self.problems.append(f"active or unsupported attribute is forbidden on line {self.getpos()[0]}: {key}")
            if value and PLACEHOLDER_RE.search(value):
                if raw_prompt is None:
                    raw_prompt = bool(PLACEHOLDER_RE.search((self.get_starttag_text() or "")[1:]))
                if raw_prompt:
                    self.problems.append(f"unfilled placeholder in attribute {key} on line {self.getpos()[0]}: {without_private(value)}")
                else:
                    self.escaped += [(p[1:-1], self.getpos()[0]) for p in PLACEHOLDER_RE.findall(value)]
            if value and key == "style" and "url(" in value.lower():
                self.find_style_files(value)
            elif value and key == "background":
                self.style_files.append((value.strip(), self.getpos()[0]))
            if value and (key == "background" and REMOTE_URL_RE.match(value) or key == "style" and CSS_REMOTE_RE.search(value)):
                self.problems.append(
                    f"remote image in the {key} attribute on line {self.getpos()[0]}: {value.strip()[:80]}. "
                    "Save the image beside the report and use its local path"
                )
            if key == "href" and tag in {"a", "area"} and value:
                address = re.sub(r"[\x00-\x20\x7f]", "", value)
                try:
                    target = urlsplit(address)
                except ValueError:
                    self.problems.append(f"malformed href on line {self.getpos()[0]}: {without_private(value)}")
                    continue
                if target.scheme.lower() == "tel" or target.scheme.lower() == "mailto" and "@" in unquote(target.path):
                    self.contacts.append(self.getpos()[0])
                if target.scheme.lower() not in {"", "http", "https", "mailto", "file"}:
                    self.problems.append(f"unsafe link scheme on line {self.getpos()[0]}: {without_private(value)}")
                elif (not target.scheme or target.scheme == "file") and target.netloc not in {"", "localhost"}:
                    self.problems.append(f"network file link is forbidden on line {self.getpos()[0]}: {without_private(value)}")
                elif target.scheme in {"", "file"} and target.path and "<" not in value:
                    self.file_links.append((value.strip(), self.getpos()[0]))
                elif target.scheme in {"http", "https"} and holds_login(address):
                    self.login_links.append(self.getpos()[0])
                elif target.scheme in {"http", "https"} and SHARE_LINK_RE.search(unquote(unquote(address))):
                    self.login_links.append(self.getpos()[0])
                    self.share_lines.add(self.getpos()[0])
                elif target.scheme in {"http", "https"} and AI_CHAT_RE.search(unquote(address)):
                    self.login_links.append(self.getpos()[0])
                    self.chat_lines.add(self.getpos()[0])
        if tag == "style":
            self.in_style = True
        if tag in ("style", "script"):
            self.skip += 1
        if tag == "img":
            src = attr_map.get("src") or ""
            self.images.append((src, self.getpos()[0]))
            if not attr_map.keys() & {"alt", "aria-label", "aria-labelledby"}:
                self.problems.append(
                    f"image without alt text on line {self.getpos()[0]}: {src[:80]}. "
                    'Describe it, or use alt="" for decoration'
                )

    def handle_endtag(self, tag: str) -> None:
        if tag in BLOCK_TAGS:
            self.breaks.setdefault(len(self.chunks), []).append("/" + tag)
        if self.hiding and tag == self.hiding[0]:
            name, depth, line, start = self.hiding
            self.hiding = (name, depth - 1, line, start)
            if depth == 1:
                self.end_hidden()
        if tag == "title" and self.title:
            start, found, line = self.title
            # Older Python versions report a prompt here as a tag.
            if not "".join(self.chunks[start:]).strip() and len(self.problems) == found:
                self.problems.append(f"empty <title> on line {line}. Write the report title")
            self.title = None
        elif tag == "a":
            self.in_link = False
        elif tag in QUOTE_TAGS and self.quotes:
            self.quotes -= 1
        elif tag == "sup" and self.superscripts:
            self.superscripts.pop()
        if self.source_list and tag in {"ol", "ul", "menu"}:
            self.source_list -= 1
            if not self.source_list:
                self.end_entry()
        if self.field and tag == self.field[1]:
            self.field = (*self.field[:2], self.field[2] - 1, *self.field[3:])
            if not self.field[2]:
                self.end_field()
        if self.person and tag == self.person[0]:
            self.person = (tag, self.person[1] - 1) if self.person[1] > 1 else None
        if self.day_cell and tag in {"td", "tr", "table"}:
            self.end_day()
        if tag in {"td", "th"} and self.row and self.row not in self.row_heads:
            self.row_heads[self.row] = unicodedata.normalize("NFC", " ".join("".join(self.chunks[self.row_from[1]:]).split())).casefold()
        if self.badge and tag == self.badge[0]:
            self.badge_depth -= 1
            if not self.badge_depth:
                _, color, start, line = self.badge
                label = " ".join("".join(self.chunks[start:]).split())
                right = GRADE_CLASSES.get(label.casefold(), color)
                if not color and right:
                    self.notes.append(f"review the grade {without_private(label)!r} on line {line}: its tag has no color. Add the class {right!r}")
                elif right != color:
                    self.problems.append(f"grade {without_private(label)!r} on line {line} has the color class {color!r}; use {right!r}")
                elif color and label.casefold() not in GRADE_CLASSES:
                    self.check_worded_grade(label, color, line)
                self.badge = None
        if tag == self.label_tag:
            self.label_depth -= 1
            if not self.label_depth:
                text = "".join(self.chunks[self.label_start:])
                label = unicodedata.normalize("NFC", " ".join(text.split()))
                if not label:
                    fragment = self.summary or self.card or self.row
                    self.problems.append(f"empty grade for #{fragment} on line {self.getpos()[0]}")
                if self.summary:
                    self.grade_links.append((self.summary, label, "summary", self.link_line))
                elif self.card:
                    self.grade_links.append((self.card, label, "family card", self.link_line))
                elif self.row:
                    self.rows[self.row].append(label)
                self.label_tag = ""
        if tag == "a":
            if self.citation:
                fragment, start, line, spoken = self.citation
                label = "".join(self.chunks[start:]).strip()
                number = CITATION_RE.fullmatch(label)
                if not number and self.superscripts and re.fullmatch("[0-9]+", label):
                    # In [1, 14] and p. 14 the number is a page. A second link to the same source holds a page too.
                    before = "".join(self.chunks[max(0, start - 4):start])[-20:]
                    inside = self.chunks[start - 1][-20:] if start > self.superscripts[-1] else ""
                    source, end = self.last_link
                    again = source == fragment and start - end < 5 and not re.search(r"[^\s,;:\[\]()]", "".join(self.chunks[end:start]))
                    if not (again or LOCATOR_BEFORE_RE.search(before) or re.search(r"(?:[0-9]\]?\s*[,;]|:)\s*$", inside)):
                        number = re.match("([0-9]+)", label)
                self.last_link = (fragment, len(self.chunks))
                if number:
                    self.citation_numbers.append((fragment, number[1], line))
                    self.check_spoken(number[1], spoken, line)
                self.citation = None
            self.card = self.summary = ""
        if tag in {"tr", "tbody", "table"}:
            self.end_row()
            if tag == "tbody":
                self.spanned = 0
            elif tag == "table":
                vars(self).update(self.outer_rows.pop() if self.outer_rows else NO_ROW)
        if tag == "style":
            self.in_style = False
        if tag in ("style", "script") and self.skip:
            self.skip -= 1

    def check_worded_grade(self, label: str, color: str, line: int) -> None:
        """Compare the color of a label such as "Possible (one index)" with its first word."""
        label = EMAIL_RE.sub("[address]", unicodedata.normalize("NFC", label))
        words = re.findall(r"[^\W\d_]+", label.casefold())
        if translated := TRANSLATED_GRADES_RE.fullmatch(unicodedata.normalize("NFC", label)):
            grade = translated.lastgroup or ""
            if (right := GRADE_CLASSES[grade]) != color:
                self.notes.append(f"review the grade {label!r} on line {line}: its color class is {color!r}, but the word means {grade.capitalize()}, which has {right!r}")
            return
        denied = DENIED_GRADE_RE.match(label) if color == "ok" else None
        # In "Not proven in 2020, now Proven" the last grade counts.
        if denied and not re.search(r"(?<!not )\b(?:proven|probable)\b", label[denied.end():].casefold()):
            self.notes.append(f"review the grade {denied[0].strip()!r} on line {line}: it denies or doubts the claim, but its color class is 'ok', the color of Proven. "
                              f"Use {'maybe' if denied['open'] else 'no'!r}")
            return
        # In "Provens (living)" the word may be a surname, so a misspelled grade must stand alone.
        if re.fullmatch(r"\W*[^\W\d_]+\W*", label) and words[0] not in GRADE_CLASSES and (near := near_grade(words[0])):
            self.misspelled.setdefault(near, []).append(line)
            return
        right = GRADE_CLASSES.get(words[0], color) if words else color
        if right == color or len(GRADE_CLASSES.keys() & words) > 1:
            return
        order = ("ok", "maybe", "no")
        # "Proven?" and "Disproven?" may stay in the color of a hypothesis.
        if "?" in label and (order.index(color) > order.index(right) or (color, right) == ("maybe", "no")):
            return
        ended = GRADE_END_RE.match(label)
        if ended and order.index(color) < order.index(right):
            self.problems.append(f"grade {without_private(label)!r} on line {line} has the color class {color!r}; use {right!r}")
        else:
            self.notes.append(f"review the grade {without_private(label)[:80]!r} on line {line}: its color class is {color!r}, but {words[0]!r} alone has {right!r}")

    def check_spoken(self, number: str, spoken: str, line: int) -> None:
        """Compare the number that a screen reader says with the visible number."""
        several = SPOKEN_LIST_RE.search(spoken)  # In [2, 3] the second number is a source or a page.
        source = None if several else SPOKEN_SOURCE_RE.fullmatch(spoken)
        said = [source[1]] if source else SPOKEN_NUMBER_RE.findall(spoken)
        if several:
            said += re.findall("[0-9]+", " ".join(SPOKEN_LIST_RE.findall(spoken)))
        if not said or int(number) in map(int, said):
            return
        if source and not LOCATOR_BEFORE_RE.search(spoken[:source.start(1) - 1]):
            self.problems.append(
                f"citation [{number}] on line {line} has aria-label {without_private(spoken)!r}, so a screen reader names another source. "
                "Use the same number in both"
            )
        else:
            self.notes.append(f"review citation [{number}] on line {line}: its aria-label {without_private(spoken)[:80]!r} has another number")

    def handle_comment(self, data: str) -> None:
        self.comments.append(self.getpos()[0])
        self.comment_letters += len(data) - len(data.encode("ascii", "ignore"))

    def handle_decl(self, decl: str) -> None:
        self.whole_page = True

    def find_style_files(self, css: str) -> None:
        css = CSS_COMMENT_RE.sub(lambda m: "\n" * m[0].count("\n"), css)
        line, seen = self.getpos()[0], 0
        for found in CSS_FILE_RE.finditer(css):
            line += css.count("\n", seen, found.start())
            seen = found.start()
            self.style_files.append((found[1] or found[2] or found[3], line))

    def handle_data(self, data: str) -> None:
        if self.in_style and CSS_REMOTE_RE.search(data):
            self.problems.append("remote CSS @import or remote url(...) inside <style> is forbidden")
        if self.in_style and "url(" in data.lower():
            self.find_style_files(data)
        self.card_colors = self.card_colors or self.in_style and ".person-status.ok" in data
        if not self.skip:
            if self.quotes:
                self.quoted.add(len(self.chunks))
            if not self.title:
                self.has_text = self.has_text or bool(data.strip())
                if "[" in data and not (self.in_link or self.quotes or self.source_list):
                    self.find_plain_citations(data)
            self.chunks.append(data)
            self.chunk_lines.append(self.getpos()[0])
            if not self.source_list:
                self.cited_text.append(f"[{data}]" if self.superscripts else data)
                self.cited_places.append((self.chunk_lines[-1], self.in_link or bool(self.quotes), bool(self.superscripts)))

    def find_plain_citations(self, data: str) -> None:
        previous = "".join(self.chunks[-3:])[-20:]
        line, seen = self.getpos()[0], 0
        for match in PLAIN_CITATION_RE.finditer(data):
            start, end = match.span()
            line += data.count("\n", seen, start)
            seen = start
            before = data[start - 20:start] if start >= 20 else previous + data[:start]
            located = bool(LOCATOR_INSIDE_RE.match(match[2] or ""))
            for first, number in re.findall(r"(?:([0-9]+)\s?[-\u2013]\s?)?([0-9]+)", match[1]):
                # [05-12] is a month and a day.
                if first and (first[0] == "0" or int(first) >= int(number) or not re.search("[,;]", match[1]) and RANGE_OF_RECORD_RE.search(before[-20:])):
                    continue
                self.plain_citations.append((number, located and not first, line, before, data[end:end + 20], len(self.chunks) + 1))


def local_path(html_path: Path, target: SplitResult) -> Path:
    path = Path(url2pathname(target.path)) if target.scheme else Path(unquote(target.path))
    return html_path.parent / path


IMAGE_SIGNATURES = (
    b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF87a", b"GIF89a", b"BM", b"\0\0\1\0", b"\0\0\2\0",
    b"\xff\x0a", b"\0\0\0\x0cJXL ",
)
WEB_PAGE_RE = re.compile(rb"(?:\xef\xbb\xbf)?\s*(?:(?:<!--(?:(?!-->).)*--|<\?xml(?:(?!\?>).)*\?)>\s*)*<(?:!doctype\s+html|html|head|body)\b", re.I | re.S)
SVG_START_RE = re.compile(rb"(?:\xef\xbb\xbf|\xff\xfe|\xfe\xff)?\s*<(?:[\w.-]+:)?(?:svg\b|[?!].*?<(?:[\w.-]+:)?svg\b)", re.I | re.S)


def image_problem(path: Path) -> str:
    """Name a file that a browser cannot show as an image."""
    try:
        with path.open("rb") as src:
            head = src.read(65536)
    except OSError as exc:
        return f"cannot be read ({exc.strerror})"
    if not head:
        return "is empty. Download it again"
    if head.startswith((b"II*\0", b"MM\0*", b"II+\0", b"MM\0+")):
        kind = "TIFF"
    elif head.startswith((b"\0\0\0\x0cjP  ", b"\xff\x4f\xff\x51")):
        kind = "JPEG 2000"
    elif head[4:8] == b"ftyp" and (
        head[8:12] in (b"heic", b"heix", b"hevc", b"hevx") or head[8:12] in (b"mif1", b"msf1") and b"avif" not in head[:64]
    ):
        kind = "HEIC"
    elif head.startswith(b"%PDF-"):
        kind = "PDF"
    elif WEB_PAGE_RE.match(head):
        return "is a web page. Download the scan again"
    elif head.startswith(IMAGE_SIGNATURES) or head[4:8] == b"ftyp" or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"):
        if head.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")) and len(head) > 16:
            with path.open("rb") as src:
                if missing_end(src, "png" if head[:1] == b"\x89" else "jpeg"):
                    return "has no end marker, so the file looks incomplete. Download it again"
        return ""
    elif SVG_START_RE.match(head.replace(b"\0", b"")):  # UTF-16 text has zero bytes.
        return ""
    else:
        return "holds no image that this check knows. It may be a saved error message. Open the file to check, and download the scan again"
    return f"is {kind}, which most browsers cannot show. Convert a copy to JPEG or PNG and keep the original"


XMP_PLACE_RE = re.compile(rb"GPSL(?:at|ong)itude\s{0,9}(?:=\s{0,9}[\"']|>)[0-9,.\s]{0,30}?[1-9]")
EXIF_START_RE = re.compile(rb"(?:II\*\0|MM\0\*)(?:(?<=Exif\0\0.{4})|(?<=\0{4}.{4}))", re.S)  # A HEIC or AVIF block with the offset zero has no word Exif.
PHOTO_NAME_MARKS = (b"mwg-rs:Name", b":PersonDisplayName", b":PersonName", b":PersonInImage")
PHOTO_NAME_RE = re.compile(
    rb"(?:mwg-rs:Name|MPReg:PersonDisplayName|Iptc4xmpExt:PersonName)(?:\s{0,9}=\s{0,9}[\"']|(?:\sxml:lang=[^<>]{0,40}[^<>/])?>)\s{0,99}[^\s\"'<]|<Iptc4xmpExt:PersonName\b[^>]{0,99}>\s{0,99}<rdf:Alt>\s{0,99}<rdf:li[^>]{0,99}>\s{0,99}[^\s<]"
    rb"|<Iptc4xmpExt:PersonInImage>\s{0,99}<rdf:(?:Bag|Seq)>(?:\s{0,99}LI\s{0,99}</rdf:li>|\s{0,99}<rdf:li(?:\s[^<>]{0,99})?/>){0,20}\s{0,99}LI\s{0,99}[^\s<]".replace(b"LI", rb"<rdf:li(?:\s[^<>]{0,99}[^<>/])?>"))
PHOTO_BLOCK = 1 << 20  # The most bytes that one metadata block of a photo can fill here.
PACKED_TEXTS = {b"iTXt": re.compile(rb"XML:com\.adobe\.xmp\0\x01\0[^\0]*\0[^\0]*\0"), b"zTXt": re.compile(rb"(?:XML:com\.adobe\.xmp|Raw profile type (?:exif|app1|xmp))\0\0", re.I)}
# ImageMagick writes EXIF into a PNG as text: a name, the size and hexadecimal numbers.
RAW_PROFILE_RE = re.compile(rb"(?:Raw profile type \w{1,9}\0)?\s{0,9}[a-z][\w ]{0,20}\n\s{0,12}[0-9]{1,12}\n([0-9a-f\s]*)", re.I)


def photo_blocks(src: BinaryIO, kind: str) -> Iterator[bytes]:
    """Give the EXIF and XMP blocks of a photo. Each walk has a limit, because a broken file can name any size."""
    if kind == "jpeg":
        at = 2
        for _ in range(500):
            src.seek(at)
            mark = src.read(4)
            size = int.from_bytes(mark[2:], "big")
            if mark[:2] == b"\xff\xff":  # A filling byte.
                at += 1
                continue
            if len(mark) < 4 or mark[0] != 0xFF or mark[1] in (0xD9, 0xDA) or size < 2:  # The picture itself starts at DA.
                return
            if mark[1] == 0xE1:
                yield src.read(size - 2)
            at += 2 + size
    elif kind in {"png", "webp"}:
        at, names = (8, {b"eXIf", b"tEXt", *PACKED_TEXTS}) if kind == "png" else (12, {b"EXIF", b"XMP "})
        packed_texts = 8  # A photo has one. A small hostile file can unpack to gigabytes.
        for _ in range(50_000):
            src.seek(at)
            start = src.read(8)
            if len(start) < 8 or start[4:] == b"IEND":
                return
            name, size = (start[4:], int.from_bytes(start[:4], "big")) if kind == "png" else (start[:4], int.from_bytes(start[4:], "little"))
            if name in names:
                block = src.read(min(size, PHOTO_BLOCK))
                if name in PACKED_TEXTS and packed_texts and (packed := PACKED_TEXTS[name].match(block)):
                    packed_texts -= 1
                    with contextlib.suppress(zlib.error):
                        block = zlib.decompressobj().decompress(block[packed.end():], PHOTO_BLOCK)
                if name in (b"tEXt", b"zTXt") and (raw := RAW_PROFILE_RE.match(block)):
                    digits = raw[1].translate(None, b" \t\r\n\v\f")
                    block = bytes.fromhex(digits[:len(digits) // 2 * 2].decode())
                yield block
            at += 12 + size if kind == "png" else 8 + size + size % 2
    elif kind == "heif":  # The place of the block needs a long search in the index, so look for its start. Phone photos are small.
        src.seek(0)
        data = src.read(32 * PHOTO_BLOCK)
        for found in islice(EXIF_START_RE.finditer(data), 20):
            yield data[found.start():found.start() + PHOTO_BLOCK]


def exif_place(data: BinaryIO) -> bool:
    """Tell whether an EXIF block, which has the layout of a TIFF file, holds a latitude or longitude other than zero, also in its XMP part."""
    data.seek(0)
    start = data.read(8)
    order = "little" if start[:4] == b"II*\0" else "big"

    def number(part: bytes) -> int:
        return int.from_bytes(part, order)  # type: ignore[arg-type]

    def entries(at: int) -> list[bytes]:
        data.seek(at)
        table = data.read(12 * min(number(data.read(2)), 200))
        return [table[n:n + 12] for n in range(0, len(table) - 11, 12)]

    if len(start) < 8 or start[:4] not in (b"II*\0", b"MM\0*"):
        return False
    first = entries(number(start[4:]))
    for packet in [entry for entry in first if number(entry[:2]) == 700][:1]:
        data.seek(number(packet[8:]))
        if XMP_PLACE_RE.search(data.read(min(number(packet[4:8]), PHOTO_BLOCK))):
            return True
    for pointer in [entry for entry in first if number(entry[:2]) == 0x8825][:1]:
        for entry in [entry for entry in entries(number(pointer[8:])) if number(entry[:2]) in (2, 4)][:4]:
            data.seek(number(entry[8:]))
            value = data.read(24)
            # Degrees, minutes and seconds are fractions. A camera without a position writes 0/0 or 0/1.
            if any(number(value[n:n + 4]) and number(value[n + 4:n + 8]) for n in (0, 8, 16)):
                return True
    return False


def photo_place(photo: Path | BinaryIO) -> bool:
    """Tell whether a photo holds the GPS position of the place where someone took it."""
    try:
        with contextlib.closing(photo.open("rb", buffering=0) if isinstance(photo, Path) else photo) as src:
            kind = detect_kind(src.read(64))
            if kind == "tiff":
                return exif_place(src)
            for block in photo_blocks(src, kind):
                if XMP_PLACE_RE.search(block) or exif_place(io.BytesIO(block[6:] if block.startswith(b"Exif\0\0") else block)):
                    return True
    except (OSError, ValueError):
        pass
    return False


def photo_names(photo: Path | BinaryIO) -> bool:
    """Tell whether the XMP part of a photo names a person, as programs write it for the faces that a user marked."""
    try:
        with contextlib.closing(photo.open("rb", buffering=0) if isinstance(photo, Path) else photo) as src:
            kind = detect_kind(src.read(64))
            if kind in {"tiff", "heif"}:
                src.seek(0)
                blocks = iter([src.read(32 * PHOTO_BLOCK)])
            else:
                blocks = photo_blocks(src, kind)
            # A title can quote these words, so the block must be XMP.
            return any(b"rdf:RDF" in block and any(mark in block for mark in PHOTO_NAME_MARKS) and PHOTO_NAME_RE.search(block) for block in blocks)
    except (OSError, ValueError):
        return False


def embedded_photo(src: str) -> BinaryIO:
    """Give the photo in a data: address. The metadata can stand after the picture."""
    kind, _, text = src.partition(",")
    if not kind.lower().rstrip().endswith("base64"):
        return io.BytesIO(unquote_to_bytes(re.sub(r"[\t\r\n]", "", text)))  # A browser leaves out line breaks in an address.
    data = unquote(text).encode("ascii", "ignore").translate(None, b" \t\r\n\f")
    with contextlib.suppress(ValueError):
        return io.BytesIO(base64.b64decode(data[:len(data) // 4 * 4]))
    return io.BytesIO()


def turned(block: bytes) -> int:
    """Give the way an EXIF block turns the photo, from 1 to 8."""
    block = block[6:] if block.startswith(b"Exif\0\0") else block
    order = "little" if block[:2] == b"II" else "big"
    at = int.from_bytes(block[4:8], order)  # type: ignore[arg-type]
    for n in range(at + 2, at + 2 + 12 * min(int.from_bytes(block[at:at + 2], order), 200), 12):  # type: ignore[arg-type]
        if int.from_bytes(block[n:n + 2], order) == 0x112:  # type: ignore[arg-type]
            way = int.from_bytes(block[n + 8:n + 10], order)  # type: ignore[arg-type]
            return way if 1 <= way <= 8 else 1
    return 1


def only_turn(way: int) -> bytes:
    """Give an EXIF block that holds nothing but the way the photo is turned."""
    return b"II*\0\x08\0\0\0\x01\0\x12\x01\x03\0\x01\0\0\0" + bytes([way]) + b"\0" * 7


def clean_jpeg(data: bytes) -> bytes:
    """Keep the parts of a JPEG that draw the picture. Leave out comments, EXIF, XMP, previews and what follows the end.

    A part that is not as the format wants it can hide text, so such a file gives nothing.
    """
    out, at, way, drawn, end = [], 2, 1, False, re.compile(rb"\xff[^\0\xd0-\xd7\xff]")
    while fill := re.compile(rb"\xff+").match(data, at):
        at = fill.end() - 1
        mark = data[at + 1] if at + 1 < len(data) else 0
        if mark == 0xD9:
            turn = b"Exif\0\0" + only_turn(way)
            return b"\xff\xd8" + (b"\xff\xe1" + (len(turn) + 2).to_bytes(2, "big") + turn if way > 1 else b"") + b"".join(out) + b"\xff\xd9" if drawn else b""
        size = int.from_bytes(data[at + 2:at + 4], "big")
        part = data[at:at + 2 + size]
        if size < 2 or len(part) < size + 2:
            break
        at += len(part)
        if mark == 0xE1 and part[4:10] == b"Exif\0\0":
            way = turned(part[4:])
        elif mark == 0xE0 and part[4:9] == b"JFIF\0" and size >= 16:
            out.append(b"\xff\xe0\0\x10" + part[4:16] + b"\0\0")  # Without its small preview.
        elif mark == 0xE2 and part[4:16] == b"ICC_PROFILE\0" or mark == 0xEE and part[4:9] == b"Adobe" and size == 14:
            out.append(part)
        elif 0xE0 <= mark <= 0xEF or mark == 0xFE:
            continue
        elif jpeg_part(mark, part[4:]):
            out.append(part)
        else:
            break
        if mark == 0xDA:
            if not (following := end.search(data, at)):
                break
            out.append(data[at:following.start()])
            at, drawn = following.start(), True
    return b""


def jpeg_part(mark: int, body: bytes) -> bool:
    """Tell whether a part of a JPEG has the size that its own numbers give."""
    at = 0
    if mark == 0xDB:  # Tables of 64 numbers.
        while at < len(body) and body[at] & 15 < 4 and body[at] >> 4 < 2:
            at += 65 + 64 * (body[at] >> 4)
    elif mark == 0xC4:
        while at + 17 <= len(body) and body[at] & 15 < 4 and body[at] >> 4 < 2:
            at += 17 + sum(body[at + 1:at + 17])
    elif mark == 0xDA:
        at = 4 + 2 * body[0] if body else 0
    elif mark in {0xDD, 0xDC}:
        at = 2
    elif mark == 0xCC:
        at = len(body) // 2 * 2 if len(body) <= 64 else 0
    elif 0xC0 <= mark <= 0xCF and mark != 0xC8 and len(body) > 5:
        at = 6 + 3 * body[5]
    return 0 < at == len(body)


def clean_png(data: bytes) -> bytes:
    """Keep the parts of a PNG that draw the picture, up to its end. A part with a wrong check sum gives nothing."""
    out, at = [data[:8]], 8
    while at + 12 <= len(data):
        size, name = int.from_bytes(data[at:at + 4], "big"), data[at + 4:at + 8]
        part = data[at:at + 12 + size]
        if len(part) < size + 12 or zlib.crc32(part[4:-4]) != int.from_bytes(part[-4:], "big"):
            break
        at += len(part)
        if name == b"eXIf" and (way := turned(part[8:-4])) > 1:
            turn = name + only_turn(way)
            out.append((len(turn) - 4).to_bytes(4, "big") + turn + zlib.crc32(turn).to_bytes(4, "big"))
        elif name in {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"iCCP", b"cICP", b"sBIT", b"bKGD", b"pHYs", b"acTL", b"fcTL", b"fdAT"}:
            out.append(part)
        elif name[:1].isupper():
            break
        if name == b"IEND":
            return b"".join(out)
    return b""


def webp_parts(data: bytes, at: int, frame: bool = False) -> list[bytes]:
    """Give the parts of a WebP picture or of one of its frames, or nothing if they do not fill it."""
    parts = []
    while at + 8 <= len(data):
        size = int.from_bytes(data[at + 4:at + 8], "little")
        part = data[at:at + 8 + size + size % 2]
        name, body = part[:4], part[8:]
        if len(part) != 8 + size + size % 2 or name not in {b"VP8X", b"VP8 ", b"VP8L", b"ALPH", b"ANIM", b"ANMF", b"ICCP", b"EXIF", b"XMP "} \
                or name == b"VP8 " and body[3:6] != b"\x9d\x01\x2a" or name == b"VP8L" and body[:1] != b"\x2f" or name == b"VP8X" and size != 10 or name == b"ANIM" and size != 6 or name == b"ANMF" and frame:
            return []
        if name == b"ANMF":
            inner = [p for p in webp_parts(body, 16, True) if p[:4] in {b"VP8 ", b"VP8L", b"ALPH"}]
            if not inner:
                return []
            body = body[:16] + b"".join(inner)
            part = name + len(body).to_bytes(4, "little") + body
        parts.append(part)
        at += 8 + size + size % 2
    return parts if at == len(data) else []


def clean_webp(data: bytes) -> bytes:
    """Keep the parts of a WebP picture that draw it."""
    end = 8 + int.from_bytes(data[4:8], "little")
    parts = webp_parts(data[:end], 12) if end <= len(data) else []
    way = next((turned(part[8:]) for part in parts if part[:4] == b"EXIF"), 1)
    out = [part for part in parts if part[:4] not in {b"EXIF", b"XMP "}]
    if not any(part[:4] in {b"VP8 ", b"VP8L", b"ANMF"} for part in out):
        return b""
    if out[0][:4] == b"VP8X":  # Its first byte tells which parts follow: 8 is EXIF, 4 is XMP.
        out[0] = out[0][:8] + bytes([out[0][8] & ~12 | (8 if way > 1 else 0)]) + out[0][9:]
        if way > 1:
            out.append(b"EXIF" + len(only_turn(way)).to_bytes(4, "little") + only_turn(way))
    body = b"WEBP" + b"".join(out)
    return b"RIFF" + len(body).to_bytes(4, "little") + body


CLEANERS = {"jpeg": clean_jpeg, "png": clean_png, "webp": clean_webp}
# A picture inside a style or a list of pictures. That of an img can hold line breaks too.
DATA_PICTURE_RE = re.compile(r"data:image/[^\s,\"'()<>]{0,200},[^\s,\"'()<>]*", re.IGNORECASE)


def clean_raster(data: bytes) -> tuple[str, bytes]:
    """Return the kind of a photo and the photo without metadata, or nothing for a kind that this script cannot clean and for a damaged photo."""
    kind = detect_kind(data[:64])
    return kind, CLEANERS[kind](data) if kind in CLEANERS else b""


def document_problem(path: Path) -> str:
    """Name a linked PDF or office file that is empty, a saved web page or cut off."""
    try:
        with path.open("rb") as src:
            head = src.read(65536)
            if not head:
                return "is empty. Download it again"
            if WEB_PAGE_RE.match(head):
                return "is a web page, such as a login page. Download the document again"
            # A header without content is a stand-in, not a broken download.
            if path.suffix.lower() == ".pdf" and head.startswith(b"%PDF-") and len(head.strip()) > 8 and missing_end(src, "pdf"):
                return "has no end marker after its last part, so it looks incomplete. Download it again"
    except OSError as exc:
        return f"cannot be read ({exc.strerror})"
    return ""


def escaped_text(source: str) -> tuple[ReportInspector, list[tuple[str, int]]]:
    """Give a parser that holds the visible text with marked escaped brackets, and each &lt;prompt&gt; with its line."""
    parser = ReportInspector()
    found: list[tuple[str, int]] = []
    collect = parser.handle_data

    def handle_data(data: str) -> None:
        if not parser.skip:
            line, seen = parser.getpos()[0], 0
            for match in ESCAPED_PROMPT_RE.finditer(data):
                line += data.count("\n", seen, match.start())
                seen = match.start()
                found.append((match[1], line))
        collect(data)

    parser.handle_data = handle_data  # type: ignore[method-assign]
    parser.feed(ESCAPED_LT_RE.sub(ESCAPED, source))
    parser.close()
    text = "".join(parser.chunks)
    seen = {" ".join(raw.split()) for raw, _ in found}
    # Bold text can split a prompt into parts. The parts have no single line.
    split = dict.fromkeys(" ".join(match[1].split()) for match in ESCAPED_PROMPT_RE.finditer(text))
    return parser, found + [(raw, 0) for raw in split if raw and raw not in seen]


def judge_escaped(found: list[tuple[str, int]], problems: list[str], notes: list[str]) -> None:
    """Fail an escaped template prompt. Note other text that may be a prompt or a visible tag."""
    try:
        prompts = set(re.findall(r"<([A-Z0-9][^<>\n]*|domain)>", TEMPLATE.read_text(encoding="utf-8")))
    except OSError:
        prompts = set()
    for raw, line in found:
        text = " ".join(raw.split())
        where = f"on line {line}" if line else "in formatted text"
        if text in prompts:
            problems.append(f"unfilled placeholder {where}: <{without_private(text)}>")
        elif raw[0].isupper() or text.lstrip("/").lower() in STATIC_TAGS | ACTIVE_TAGS:
            notes.append(f"review <{without_private(text)[:60]}> {where}: it may be an unfilled prompt or a visible HTML tag. Leave it if the text is correct")


def prompt_lines(parser: ReportInspector) -> dict[str, list[int]]:
    """Give each <...> prompt in the visible text with its lines."""
    text = "".join(parser.chunks)
    parser.quoted_prompts = []
    square_marks = SQUARE_START_RE.search(text)
    if "<" not in text and not square_marks:  # Most finished reports have no prompt.
        return {}
    starts, at = [], 0
    for chunk in parser.chunks:
        starts.append(at)
        at += len(chunk)
    found: dict[str, list[int]] = {}
    current, seen, line = -1, 0, 0
    # A prompt may run over two lines, so each line break counts as a space.
    flat = re.sub(r"\s", " ", text)
    matches = [*PLACEHOLDER_RE.finditer(flat)]
    if square_marks:
        from evidence_audit import REPORT_PROMPT_RE  # Few reports need this large module.

        matches = sorted([*matches, *REPORT_PROMPT_RE.finditer(flat), *SQUARE_PROMPT_RE.finditer(flat)], key=lambda m: m.start())
    for match in matches:
        index = bisect.bisect_right(starts, match.start()) - 1
        square = match[0][0] == "["
        if square and SOURCE_SAYS_RE.search(flat[max(0, match.start() - 20):match.start()]):
            continue
        if index != current:
            current, seen, line = index, starts[index], parser.chunk_lines[index]
        line += text.count("\n", seen, match.start())
        seen = match.start()
        if square and (index in parser.quoted or flat[match.start() - 1:match.start()] in {*"\"'“„«‘"}):
            parser.quoted_prompts.append((re.sub(r"\s+", " ", match[0]), line))
            continue
        lines = found.setdefault(re.sub(r"\s+", " ", match[0]), [])
        if not lines or lines[-1] != line:
            lines.append(line)
    return found


def awaits_answer(before: str, after: str, cell: str) -> bool:
    """Tell whether TBC stands for "to be confirmed". Only a sentence about an illness gives it the other meaning."""
    # A line break after a label, as in "Cause of death:<br>TBC", ends no sentence.
    before = SENTENCE_END_RE.split(re.sub(r":\s+\Z", ":", before))[-1]
    label = LABEL_BEFORE_RE.search(before) if ":" in before[-6:] else None
    name = label[1] if label else "" if before.strip() else cell
    if name.strip():
        return not ILLNESS_CAUSE_RE.search(name) or bool(FACT_WORD_RE.search(name))
    return bool(FACT_BEFORE_RE.search(before[-40:])) or not (ILLNESS_RE.search(before) or ILLNESS_RE.search(SENTENCE_END_RE.split(after)[0]))


def working_marks(parser: ReportInspector) -> list[tuple[str, int]]:
    """Give the marks such as TODO with their lines, but not a number, a heading, an illness or a quotation."""
    if not re.search("TODO|TBD|TBC|FIXME|XXX", "".join(parser.chunks)):
        return []
    found: list[tuple[str, int]] = []
    starts: list[int] = []
    parts: list[str] = []
    first = at = 0
    cell = ""

    def end_block() -> None:
        nonlocal cell
        text = "".join(parts)
        if MARK_RE.search(text):
            text = QUOTED_RE.sub(lambda quoted: re.sub(r"[^\n\r]", " ", quoted[0]), text)
            current, seen, line = -1, 0, 0
            for match in MARK_RE.finditer(text):
                start, end = match.span()
                index = bisect.bisect_right(starts, start) - 1
                if index != current:
                    current, seen, line = index, starts[index], parser.chunk_lines[first + index]
                line += text.count("\n", seen, start)
                seen = start
                before, after = text[max(0, start - 200):start], text[end:end + 200]
                if match[0] == "XXX" and not MARK_XXX_RE.match(after):
                    continue
                if match[0] == "TODO" and (SPANISH_AFTER_RE.match(after) or SPANISH_BEFORE_RE.search(before)):
                    continue
                if match[0] == "TBC" and not awaits_answer(before, after, cell):
                    continue
                found.append((match[0], line))
        if text.strip():
            cell = text[:300]

    for number, chunk in enumerate(parser.chunks):
        tags = parser.breaks.get(number, [])
        if any(tag not in {"br", "/br"} for tag in tags):
            end_block()
            if not {"td", "th", "dd"} & {*tags} and {*tags} - {"/td", "/th", "/dt", "br", "/br"} or "tr" in tags:
                cell = ""
            starts, parts, first, at = [], [], number, 0
        starts.append(at)
        part = ("\r" if tags else "") + (re.sub(r"[^\n]", " ", chunk) if number in parser.quoted else chunk)
        parts.append(part)
        at += len(part)
    end_block()
    return found


def markdown_marks(parser: ReportInspector) -> list[tuple[str, list[int]]]:
    """Give the kinds of Markdown marks in the text with their lines. A quotation or code can hold them."""
    text = "".join(parser.chunks)
    if "**" not in text and "](" not in text and "[[" not in text:
        return []
    starts, at, parts = [], 0, []
    for number, chunk in enumerate(parser.chunks):
        starts.append(at)
        # A mark keeps two cells or paragraphs apart. Bold text can run over a <br>.
        apart = "\0" if {*parser.breaks.get(number, [])} - {"br", "/br"} else ""
        parts.append(apart + (re.sub(r"[^\n]", " ", chunk) if number in parser.quoted else chunk))
        at += len(parts[-1])
    text = "".join(parts)
    ends = [m.start() for m in re.finditer("\n", text)]
    found = []
    for name, pattern in (("**", MARK_BOLD_RE), ("[text](address)", MARK_LINK_RE), ("[[...]]", MARK_WIKI_RE)):
        lines = []
        for match in pattern.finditer(text):
            index = bisect.bisect_right(starts, match.start()) - 1
            lines.append(parser.chunk_lines[index] + bisect.bisect_left(ends, match.start()) - bisect.bisect_left(ends, starts[index]))
        if lines:
            found.append((name, lines))
    return found


def lines_in_text(parser: ReportInspector, find: Callable[[str], list[int]], quotes: bool = True, starts: list[int] | None = None) -> list[int]:
    """Give the lines of the places that `find` returns. A mark parts two blocks or cells, but not the two sides of a <br> or a <b>. `starts` gets the start of each chunk for `find`."""
    texts = parser.__dict__.setdefault("joined", {})  # Each check reads the same text, so the parser keeps it.
    key = quotes, len(parser.chunks)
    if key not in texts:
        parts, firsts, at = [], [], 0
        for number, chunk in enumerate(parser.chunks):
            tags = parser.breaks.get(number, ())
            firsts.append(at)
            apart = "" if not tags else "\0" if {*tags} - {"br", "/br"} else " "
            parts.append(apart + (re.sub(r"[^\n]", " ", chunk) if not quotes and number in parser.quoted else chunk))
            at += len(parts[-1])
        texts[key] = "".join(parts), firsts
    text, firsts = texts[key]
    if starts is not None:
        starts.extend(firsts)
    places, starts = find(text), firsts
    ends = [m.start() for m in re.finditer("\n", text)] if places else []
    lines = []
    for place in places:
        index = bisect.bisect_right(starts, place) - 1
        lines.append(parser.chunk_lines[index] + bisect.bisect_left(ends, place) - bisect.bisect_left(ends, starts[index]))
    return lines


def other_person(part: str) -> bool:
    """Tell whether a part of a sentence after a birth can have somebody else as its subject, as in "her father was ill"."""
    if CHILD_OF_RE.fullmatch(part):
        return False
    words = re.findall(r"[^\W_]+", re.sub(r"(?<![^\W_])za mąż(?![^\W_])", " ", part))  # "wyszła za mąż" is "she married".
    if any(word.casefold() in OTHER_PEOPLE for word in words):
        return True
    before = ""
    for number, word in enumerate(words):
        low, rest = word.casefold(), words[number + 1:]
        if low in DETERMINERS and (not before or before[0].isdigit()) and len(rest) > 1:
            return True  # "a friend was ill", but not "a miller"
        if not (word[0].isdigit() or low in OWN_DEATH_WORDS or low in PRONOUN_STARTS or word[0].isupper() and before in PLACE_BEFORE):
            # "Adam was ill", but not "Poland" or "Nowy Targ in Poland"
            return word[0].isupper() and not all(w[0].isupper() or w[0].isdigit() or w in PLACE_BEFORE for w in rest)
        before = low
    return False


def same_name(subject: str, after: str) -> str:
    """Put "then" for the name of the person who was born, where a sentence repeats it: "Jan was born in 1920. Jan died in 1980."."""
    names = subject.split()
    if not names:
        return after
    # A walk from word to word takes the same time for all names. A pattern of repeated names can need years for "Thomas Thomas".
    pieces, done = [], 0
    for stop in re.finditer(r"[.;,]\s{1,9}(?=[^\W\d_])", after):
        word = NAME_WORD_RE.match(after, stop.end())
        if stop.start() < done or word[0] != names[0]:
            continue
        end = word.end()
        while (word := NAME_WORD_RE.match(after, end + 1)) and after[end].isspace() and word[0] in names:
            end = word.end()
        if word and after[end].isspace() and not word[0][0].isupper():
            pieces += [after[done:stop.end()], "Then"]
            done = end
    turned = "".join(pieces) + after[done:]
    # "Jan was born in 1991, the son of Jan. Jan died in 2001." can be the death of the father.
    return after if re.search(rf"(?<![^\W_]){re.escape(names[0])}(?![^\W_])", turned) else turned


def own_death(between: str) -> bool:
    """Tell whether the text between a birth and a word for a death leaves the death to the same person."""
    if BORN_RE.search(between):
        return False
    for stop in re.finditer(r"[.!?;](?:\s?\[[0-9, -]{1,20}\])?\s{1,9}([^\W\d_]+)", between):
        if stop[1][0].isupper() and stop[1].casefold() not in PRONOUN_STARTS:
            return False  # A new sentence can be about somebody else.
    between = MONTH_IN_DATE_RE.sub(lambda m: m[1] or "", between)
    parts = [*PART_END_RE.finditer(between)]
    ends = [m.end() for m in parts]
    if any(other_person(between[start:part.start()]) for start, part in zip([0, *ends], parts)):
        return False
    words = {word.casefold() for word in re.findall(r"[^\W\d_]+", between)}
    if words & HE_WORDS - {"on", "il"} and words & SHE_WORDS:
        return False  # "She married Adam. He died in 2001."
    before = ""
    for word in re.findall(r"[^\W_]+", between[ends[-1] if ends else 0:]):
        if not word[0].isdigit() and word.casefold() not in OWN_DEATH_WORDS and not (word[0].isupper() and before in PLACE_BEFORE):
            return False
        before = word.casefold()
    return True


LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


def recent_dates(text: str) -> Iterator[re.Match[str]]:
    """Give each full date of the last 110 years. The search starts at the years, because a search for a date at each letter is slow."""
    now = time.localtime().tm_year
    done = 0
    for year in re.finditer(r"(?<![0-9])(?:19|20)[0-9]{2}(?![0-9])", text):
        if now - LONG_LIFE <= int(year[0]) <= now and year.start() >= done:
            # A word that is no month, as in "born 1961", spares the slow search.
            before = text[max(0, year.start() - 20):year.start()].rstrip().rstrip(",.")
            if before[-1:] in {"(", "\u2013"} and text[year.end():year.end() + 1] in {")", "\u2013"}:  # "(1872\u20131949)"
                continue
            word = before[len(before.rstrip(LETTERS)):]
            if word and text[year.end():year.end() + 1] != "-" and before[-len(word) - 1:-len(word)] in {" ", "\n", "\0", "("} and NO_MONTH_RE.match(word):
                continue
            # In "3 May 1961" the search can start at the day.
            day = len(before) - len(word) - 1
            lead = before[:max(0, day)].rstrip("0123456789")
            first = max(0, year.start() - 20) + len(lead) if word and before[day] in " \n\0" and 0 < day - len(lead) < 3 and lead[-1:] in {" ", "\n", "\0", "("} else year.start() - 45
            for date in FULL_DATE_RE.finditer(text, max(done, first), year.end() + 12):
                if year.start() in (date.start(1), date.start(2), date.start(4), date.start(5)):
                    done = date.end()
                    yield date
                    break


def names_nobody_else(text: str, names: list[str], pronouns: bool = False) -> bool:
    """Tell whether a text holds no pronoun, no relative and no name but these. A name after "in" is a place. `pronouns` permits "he" and "she"."""
    before = ""
    for word in re.findall(r"[^\W_]+", MONTH_IN_DATE_RE.sub(lambda m: m[1] or "", text)):
        low = word.casefold()
        if low in OTHER_PEOPLE or not pronouns and low in {*HE_WORDS, *SHE_WORDS, "they"} - {"on", "il"}:
            return False
        if word[0].isupper() and word not in names and low not in DETERMINERS and low not in PRONOUN_STARTS and before not in PLACE_BEFORE:
            return False
        before = low
    return True


def dead_before(earlier: str) -> bool:
    """Tell whether the sentence before "He was born" gives the sure death of the only person that the paragraph names so far."""
    end = PRONOUN_SUBJECT_RE.search(earlier)
    if not end:
        return False
    starts = [m.end() for m in SENTENCE_START_RE.finditer(earlier, 0, end.start())]
    sentence = earlier[starts[-1] if starts else 0:end.start()].lstrip()
    name = re.match(r"(?:[A-ZĄĆĘŁŃÓŚŹŻА-ЯЁІЇЄҐÀ-Þ][^\W\d_]{1,30}(?![^\W_])\s?){1,4}", sentence)
    if not name or name[0].split()[0].casefold() in DETERMINERS | PRONOUN_STARTS:
        return False
    died = DEATH_WORDS_RE.search(sentence, name.end())
    return bool(died) and own_death(sentence[name.end():died.start()]) and not DOUBT_RE.search(sentence) and not UNKNOWN_DEATH_RE.search(sentence) \
        and names_nobody_else(earlier[:end.start()], name[0].split())


def own_year_death(between: str) -> bool:
    """Judge like `own_death`, but leave a death after a relative or after "of Jan" to that person."""
    return own_death(between) and not RELATIVE_RE.search(between) and all(m[1] for m in OF_NAME_RE.finditer(between))


def buried_after(after: str, born: int = 0) -> bool:
    """Tell whether the sentence of a birth goes on with a burial in a known year and names nobody else. In each doubt the birth keeps its note."""
    if not BURIED_RE.search(after):
        return False
    sentence = re.sub(rf"(?<=\s)n[oa](?=\s{_CAPITAL})", "em", re.split(r"[;!?\0]|\.(?=\s|\Z)", after, maxsplit=1)[0])  # "no Porto" is no negation.
    died = BURIED_RE.search(sentence)
    if not died or re.search(r"[.:()]", sentence[:died.start()]) or not own_year_death(sentence[:died.start()]):
        return False
    rest = sentence[died.end():]
    years = [int(year[0]) for year in YEAR_OF_AGE_RE.finditer(sentence)]
    return bool(years) and born <= min(years) and max(years) <= time.localtime().tm_year and names_nobody_else(rest, []) and not RELATIVE_RE.search(rest) \
        and not DOUBT_RE.search(sentence) and not NO_DEATH_RE.search(sentence)


def another_died(text: str, died: re.Match[str], own: str = "") -> bool:
    """Tell whether the word for the death has another person beside it: "Foi sepultado o pai", "She buried her husband" and "Faleceu Manuel Lopes". `own` is the name of the person who was born."""
    words = DIED_DATE_RE.match(text, died.end())[1].split()
    article = words[0] if words and words[0].casefold() in DETERMINERS else ""
    while words and words[0].casefold() in DETERMINERS:
        words.pop(0)
    if not words or article in {"a", "an"} and words[0] in {"widow", "widower", "child"}:  # "She died a widow."
        return False
    if words[0].casefold() in OTHER_PEOPLE or RELATIVE_RE.fullmatch(words[0]):
        return True
    return words[0][0].isupper() and words[0] not in own.split() and bool(VERB_FIRST_RE.match(died[0])) and not MONTH_IN_DATE_RE.fullmatch(f"1 {words[0]}") \
        and bool(article or re.search(r"(?:\A|[.!?;])\s{0,9}(?:(?:Foi|Fue|Został[ay]?|Был[аи]?)\s)?\Z", text[:died.start()]))


def kills(text: str, died: re.Match[str]) -> bool:
    """Tell whether the word for the death has an object or does something to somebody, as in "He killed a wolf" and "She drowned a kitten"."""
    if not KILL_RE.fullmatch(died[0]) or PASSIVE_RE.search(text, max(0, died.start() - 30), died.start()):
        return False
    return bool(OBJECT_RE.match(text, died.end())) or died[0].casefold() != "drowned" and bool(re.search(r"(?<![^\W_])(?:he|she|they|who)\s\Z", text[max(0, died.start() - 8):died.start()], re.IGNORECASE))


def another_before(text: str, died: re.Match[str], own: str, gap: str) -> bool:
    """Tell whether the death after a birth belongs to the person named directly before it, as in "She inherited from Eva (d. 2010)", or can belong to the parent in "born in 1950 to Tom. He died"."""
    before = text[:died.start()]
    if (named := re.search(rf"(?<![^\W_])([^\W\d_]+)\s({_NAME})(?:\s?\(|,\s(?:who\s(?:was\s)?)?)\s?\Z", before[-120:])) and named[1].casefold() not in PLACE_BEFORE | NAME_PARTICLES and named[1][0].islower() \
            and not BORN_RE.search(before[-120:]) and not {*NAME_WORD_RE.findall(named[2])} & {*own.split()} and re.search(r"[.!?;]\s", before):
        return True
    return bool(re.search(r"[.!?;]\s", before)) and bool(PARENT_RE.match(gap) or PARENT_RE.match(before))


def taken_back(text: str, died: re.Match[str], own: str) -> bool:
    """Tell whether the text after the word for the death takes it back, as in "was lost at sea in 2010 but survived", puts it in the future, or gives "he" to a woman."""
    after = text[died.end():died.end() + 120]
    year = YEAR_OF_AGE_RE.search(after[:40])
    spoken = re.search(rf"(?<![^\W_])({_HE_OR_SHE})\s\Z", text[max(0, died.start() - 8):died.start()], re.IGNORECASE)
    return bool(SURVIVED_RE.search(after)) or died[0].casefold() == "dead" and bool(re.match(r"\s(?:tired|drunk|sure|certain|serious|set|against|keen|wrong|broke|asleep)(?![^\W_])", after)) or bool(year) and int(year[0]) > time.localtime().tm_year \
        or bool(own and spoken) and his_name(own) is not None and his_name(own) != (spoken[1].casefold() in HE_WORDS)


def his_name(name: str) -> bool | None:
    """Tell whether a first name is that of a man. None is a doubt."""
    first = NAME_WORD_RE.match(name)[0].casefold()
    if first in HIS_NAMES or first in HER_NAMES:
        return first in HIS_NAMES
    return {"a": False, "а": False, "я": False, "o": True, "о": True}.get(first[-1])


def names_other(text: str, names: list[str]) -> bool:
    """Tell whether a cell holds a relative or another name than these. One word beside a full name can be a place."""
    text = MONTH_IN_DATE_RE.sub(lambda m: m[1] or "", text)
    if RELATIVE_RE.search(text) or any(word.casefold() in OTHER_PEOPLE for word in NAME_WORD_RE.findall(text)):
        return True
    return any(not {*NAME_WORD_RE.findall(run[0])} <= {*names} and (sum(name[0].isupper() for name in names) < 2 or " " in run[0]) and text[:run.start()].split()[-1:] not in [[word] for word in PLACE_BEFORE]
               for run in NAME_RUN_RE.finditer(text))


def record_year(text: str, start: int, end: int) -> bool:
    """Tell whether a year of birth such as "ur. 1920, akt 5" belongs to a record, because no name stands before it."""
    if not ACT_AFTER_YEAR_RE.match(text, end) or text[max(0, start - 2):start].strip()[-1:] not in "\0.;:|(":
        return False
    *others, own = text[max(0, start - 80):start].split("\0")
    last = next((part for part in reversed(others) if part.strip()), "")
    return not NAME_RUN_RE.search(own) and not any(" " in run[0] for run in NAME_RUN_RE.finditer(last))


def birth_years(text: str, records: list[int]) -> Iterator[tuple[re.Match[str], re.Match[str] | None]]:
    """Give each bare year of the last 110 years that stands directly after a word for a birth, or before one as in "1988 r. urodził się". The word before it stands beside it. `records` gets the years of records."""
    now = time.localtime().tm_year
    born, words = None, BORN_RE.finditer(text)
    word = next(words, None)
    for year in RECENT_YEAR_RE.finditer(text):
        while word and word.end() <= year.start():
            born, word = word, next(words, None)
        if not now - LONG_LIFE <= int(year[0]) <= now or SOURCE_AFTER_YEAR_RE.match(text, year.end()):
            continue
        near = born if born and year.start() - born.end() < 80 and BEFORE_BIRTH_YEAR_RE.fullmatch(text, born.end(), year.start()) else None
        start = near.end() if near else max(0, year.start() - 45)
        if near:
            if text[near.start() - 1:near.start()] == " " and NO_PERSON_BORN_RE.search(text[max(0, near.start() - 40):near.start()].rpartition(",")[2]):
                continue
            if record_year(text, near.start(), year.end()):
                records.append(year.start())
                continue
        else:
            if not BORN_AFTER_DATE_RE.match(text, year.end(), year.end() + 250):
                continue
        # The year of a full date belongs to `recent_dates`. Such a date has a further digit near its year.
        if (DIGIT_RE.search(text, start, year.start()) or DIGIT_RE.search(text, year.end(), year.end() + 12)) \
                and any(year.start() in map(date.start, (1, 2, 4, 5)) for date in FULL_DATE_RE.finditer(text, max(0, year.start() - 45), year.end() + 12)):
            continue
        yield year, near


def birth_places(text: str, years: Iterator[tuple[re.Match[str], re.Match[str] | None]] | None = None) -> list[int]:
    """Give the place of each full birth date of the last 110 years whose person has no death beside it. `years` can give bare years to judge, each with its word for the birth."""
    found, deadly = [], DEATH_WORDS_RE if years is None else None
    for date, word in ((date, None) for date in recent_dates(text)) if years is None else years:
        deadly = deadly or (YEAR_DEATHS_RE if OTHER_DEATHS_RE.search(text) else DEATH_WORDS_RE)  # The short pattern is faster.
        first = max(0, date.start() - 100)
        window = text[first:date.end()]
        size = date.start() - first
        if years is None:
            words = [m.span() for m in BORN_RE.finditer(window)]
        else:
            words = [(max(0, word.start() - first), word.end() - first)] if word else []
        born = [(start, end) for start, end in words if end <= size and not STILLBORN_RE.search(window[max(0, start - 8):end + 8])]
        after = text[date.end():date.end() + 250].partition("\0")[0]
        subject = ""
        gap = window[born[-1][1]:size] if born else ""
        # Only words or other signs can give the date to another event.
        if born and not gap.startswith(". ") and not (gap.strip(" (,.:") and (OTHER_EVENT_RE.search(gap) or LATER_EVENT_RE.search(gap) or deadly.search(gap))):
            start = born[-1][0]
            subject = window[:start]
        elif turned := BORN_AFTER_DATE_RE.match(after):
            start, subject, after = size, window[:size] if turned[0].lstrip()[:1].islower() else re.sub(r"\s\S+\Z", " ", turned[0]).lstrip(), after[turned.end():]
        else:
            continue
        # "3 May 1920 - 4 June 1980" is a whole life.
        if LIFE_END_RE.match(after):
            continue
        if years is not None and (other := BORN_RE.search(after)):  # `own_death` gives a death after the next birth to somebody else.
            after = after[:other.start()]
        if buried_after(after, int(re.search("(?:19|20)[0-9]{2}", date[0])[0])):
            continue
        died = deadly.search(after)
        if died:
            name = SUBJECT_RE.search(subject)
            known = UNKNOWN_DEATH_RE.sub(lambda m: " unknown ", same_name(name[1] if name else "", after))
            died = next((m for m in deadly.finditer(known) if not kills(known, m)), None)
            if died and (another_before(known, died, name[1] if name else "", gap) or taken_back(known, died, name[1] if name else "")):
                died = None
        if died and (own_death if years is None else own_year_death)(known[:died.start()]) and not another_died(known, died, name[1] if name else "") and not DOUBT_RE.search(DEATH_END_RE.split(known[died.end():], maxsplit=1)[0]):
            continue
        # "Jan, who died in 1980, was born on 3 May 1920."
        earlier = window[:start].rpartition("\0")[2]
        deaths = [*deadly.finditer(earlier)]
        if deaths and re.fullmatch(r"\s?(?:(?:in|w|we|в|im|em|en)\s)?(?:[0-9]{1,2}\.?\s[^\W\d_]{3,12}\s)?(?:19|20)[0-9]{2}(?:\s(?:r\.|roku|году|г\.))?,?\s?(?:(?:and|und|i|и|e)\s)?(?:was\s|wurde\s)?", earlier[deaths[-1].end():]) \
                and not UNKNOWN_DEATH_RE.search(earlier) and (years is None or own_year_death(earlier[deaths[-1].end():]) and not relative_before(earlier[:deaths[-1].start()])):
            continue
        # "Jan (d. 1980) was born in 1920." and "Jan died in 1980; he was born in 1920." After "his aunt", "he" can be somebody else.
        if deaths and years is not None and (turned := DEATH_BEFORE_BIRTH_RE.fullmatch(earlier, deaths[-1].end())) and not UNKNOWN_DEATH_RE.search(earlier) \
                and not relative_before(earlier[:deaths[-1].start()], turned[1]):
            continue
        if late_before(text, first + start):
            continue
        # The paragraph before the birth. A longer one can name somebody whom this check does not see.
        paragraph = text[max(0, first + start - 400):first + start]
        if (first + start <= 400 or "\0" in paragraph) and dead_before(paragraph.rpartition("\0")[2]):
            continue
        found.append(date.start())
    return found


def late_before(text: str, at: int) -> bool:
    """Tell whether the sentence up to a birth is only "The late Tom Roe was" or "Tom Roe, deceased,"."""
    own = text.rfind("\0", max(0, at - 200), at) + 1
    if not own and at > 200:
        return False
    stops = [m.end() for m in STATEMENT_STOP_RE.finditer(text, own, at + 1)]
    return bool(LATE_BIRTH_RE.fullmatch(text, stops[-1] if stops else own, at))


def relative_before(earlier: str, pronoun: str | None = None) -> bool:
    """Tell whether the death after this text can be that of a relative: "granddaughter of Jan (d. 1985)", "his aunt Ewa died in 1985; he" and "Jan died in 1985; she"."""
    words = NAME_WORD_RE.findall(earlier)
    if RELATIVE_RE.search(earlier) or any(not m[1] for m in OF_NAME_RE.finditer(earlier)) or pronoun and OTHER_PEOPLE & {word.casefold() for word in words}:
        return True
    return bool(pronoun and words) and (pronoun.strip().casefold() in SHE_WORDS) != (words[0][-1] in "aeiyаяь")


def own_life(before: str, year: str, between: str) -> bool:
    """Tell whether a text such as "Jan Borek (1920–1985)" gives the whole life of the person whose birth year stands after `between`."""
    life = re.search(rf"(?<![0-9]){year}(?:\s(?:r|г|р)\.)?\s?[-\u2010-\u2015\u2212]\s?[^0-9()\0]{{0,12}}{BRACKET_DAY}(?:19|20)[0-9]{{2}}(?![0-9])(?!\s?\?)", before)
    if not life or not int(year) <= int(life[0][-4:]) <= time.localtime().tm_year or NO_DEATH_RE.search(life[0]) or DOUBT_RE.search(life[0]) \
            or re.match(rf"[\0\s]{{0,9}}(?:the\s|a\s|an\s)?(?:{RELATIVE_RE.pattern})\s(?:of|von|de|do|da)\s", before, re.IGNORECASE):
        return False
    return names_nobody_else(BORN_RE.sub(" ", before[life.end():] + " " + between), NAME_WORD_RE.findall(years_owner(before[:life.start()])), pronouns=True)


def years_owner(title: str) -> str:
    """Give the part of a title that names the person whose years follow: "Eva" in "Ana remembers Eva (1980\u20132000)" and in "Ana and Eva (1980\u20132000)"."""
    runs = [*NAME_RUN_RE.finditer(title)]
    for one, two in zip(runs[-2::-1], runs[:0:-1]):
        words = [word.casefold() for word in NAME_WORD_RE.findall(title[one.end():two.start()])]
        if words and (words[0] in JOIN_WORDS or not {*words} & (NAME_PARTICLES | PLACE_BEFORE | {"of", "from", "z", "ze", "из", "aus", "née", "nee", "born", "geb", "ur", "von"})):
            return title[two.start():]
    joined = [m.end() for m in re.finditer(rf"\s(?:{'|'.join(word.upper() for word in JOIN_WORDS if len(word) > 1)})\s", title)]
    return title[joined[-1]:] if joined else title


def death_cell(cell: str) -> bool:
    """Tell whether a cell such as "died 1985 in Radom" gives a sure death and no other person."""
    died = YEAR_DEATHS_RE.match(cell)
    return bool(died and DIGIT_RE.search(cell)) and not DOUBT_RE.search(cell) and not NO_DEATH_RE.search(cell) and names_nobody_else(cell[died.end():], [])


def dead_beside(text: str, at: int) -> bool:
    """Tell whether the block or the cell before a birth year gives the whole life, or the next one the death."""
    *others, own = text[max(0, at - 300):at].split("\0")
    last = next((part for part in reversed(others) if part.strip()), "")
    rest, *after = text[at + 4:at + 200].split("\0")
    return own_life(own, text[at:at + 4], "") or own_life(last, text[at:at + 4], own) \
        or death_cell(next(filter(None, map(str.strip, after)), "")) and not names_other(rest, NAME_WORD_RE.findall(BORN_RE.sub(" ", last + " " + own)))


def birth_year_places(text: str, records: list[int] | None = None) -> list[int]:
    """Give the place of each bare birth year that `birth_places` finds no death for. `records` gets the years such as "ur. 1920, akt 5" without a name."""
    if not RECENT_YEAR_RE.search(text):
        return []
    text = re.sub(r"(?<!\w)пом\.", " ум.", text, flags=re.IGNORECASE) if "пом." in text.lower() else text  # The Ukrainian short form has the same length.
    found = birth_places(text, birth_years(text, [] if records is None else records))
    now = time.localtime().tm_year
    for born in [*BORN_AFTER_RE.finditer(text), *LABELLED_BIRTH_YEAR_RE.finditer(text)]:  # "1961 г.р."
        after = UNKNOWN_DEATH_RE.sub(" unknown ", text[born.end():born.end() + 250].partition("\0")[0])
        died = DEATH_WORDS_RE.search(after)
        if now - LONG_LIFE <= int(born[1]) <= now and not (died and own_year_death(after[:died.start()]) and not another_died(after, died)) and not DEATH_YEAR_RE.search(after):
            found.append(born.start(1))
    for life in OPEN_LIFE_RE.finditer(text):
        before = text[max(0, life.start() - 60):life.start()]
        name = re.search(r"([^\W\d_]+)[.\"'”’»\]]{0,2}\s{0,3}\Z", before)
        if now - LONG_LIFE <= int(life[1]) <= now and name and name[1][0].isupper() and not LOCATOR_BEFORE_RE.search(before) and not paper_name(before):
            found.append(life.start(1))
    for life in BARE_LIFE_RE.finditer(text):
        if now - LONG_LIFE <= int(life[1]) <= now and named_person(text[max(0, life.start() - 80):life.start()]) and not dies_after(text, life.end()):
            found.append(life.start(1))
    found += listed_children(text)
    return [place for place in sorted({*found}) if not dead_beside(text, place)]


def named_person(before: str) -> bool:
    """Tell whether a name of a person stands at the end of a text, and no journal, book or street as in "Livro Lopes, n. 1950"."""
    *others, last = re.split(r"[.;:!?()\0]|[0-9]", before.rstrip(" ,(\n"))[-1].split(",")
    words = NAME_WORD_RE.findall(last)
    if not words or not words[-1][0].isupper():
        return False
    return not NO_PERSON_RE.search(last if len(words) > 1 else " ".join([*others[-1:], last]))


def dies_after(text: str, at: int) -> bool:
    """Tell whether the text after a statement gives the sure death of the same person."""
    after = UNKNOWN_DEATH_RE.sub(" unknown ", text[at:at + 250].partition("\0")[0])
    after = re.sub(r"\A,?\s(?:who|que|qui|der|die|który|która|который|которая|який|яка)\s", " ", after)
    died = YEAR_DEATHS_RE.search(after)
    return buried_after(after) or bool(died) and own_year_death(after[:died.start()]) and not another_died(after, died) and not DOUBT_RE.search(DEATH_END_RE.split(after[died.end():], maxsplit=1)[0])


def short_births(text: str) -> str:
    """Write "b." for "n." and "born" for "nasc." after a name, and "d." for "f." after such a birth. Each place in the text stays the same."""
    if "n." not in text and "nasc." not in text:
        return text
    parts, done = [], 0
    for born in SHORT_BORN_RE.finditer(text):
        if born.start() < done or not named_person(text[max(0, born.start() - 80):born.start()]):
            continue
        parts += [text[done:born.start()], "b." if born[0] == "n." else " born" if text[born.end()] == " " else "   b."]
        done = born.end()
        if (died := SHORT_DIED_RE.match(text, done)) and re.search(r"[0-9]{4}", died[0])[0] <= died[0][-4:] <= str(time.localtime().tm_year):
            parts += [text[done:died.start(1)], "d.".rjust(len(died[1]))]
            done = died.end(1)
    return "".join(parts) + text[done:]


def listed_children(text: str) -> list[int]:
    """Give the place of each bare recent year in a list such as "Children: Eva (1950), Tom (1952)". The names can stand in the blocks below the word."""
    found, at, now = [], 0, time.localtime().tm_year
    while head := CHILD_LIST_RE.search(text, at):
        at = head.end()
        if re.search(r"(?<![^\W_])(?:sources?|źródł\w?|fontes?|fuentes?|quellen?|see|siehe|vide|zob|cf|см)(?![^\W_])", text[max(0, head.start() - 20):at + 8], re.IGNORECASE):  # Years of books
            continue
        below = not text[at:at + 200].partition("\0")[0].strip()
        while at < len(text):
            end = text.find("\0", at)
            end = len(text) if end < 0 else end
            stop = STATEMENT_STOP_RE.search(text, at, end)
            last = stop.start() if stop else end
            if below and text[at:last].strip() and not re.compile(r"\([^()]{0,20}[12][0-9]{3}[^()]{0,20}\)").search(text, at, last):
                break
            for child in CHILD_YEAR_RE.finditer(text, at, last):
                if child[1][0].isupper() and now - LONG_LIFE <= int(child[2]) <= now and not dies_after(NEXT_CHILD_RE.split(text[child.end():child.end() + 250], maxsplit=1)[0], 0):
                    found.append(child.start(2))
            at = end + 1 if below else last
            if not below:
                break
    return found


def subject_before(text: str, first: int, at: int, beside: bool = False) -> tuple[list[str], int, int]:
    """Give the name that is the subject of the verb at `at`, with its start and end. The list is empty if a thing, a pronoun or nobody stands there. With `beside`, the name ends at `at`."""
    begin = max(first, at - 200)
    begin = max([begin, *(m.end() for m in STATEMENT_STOP_RE.finditer(text, begin, at))])
    part = text[begin:at]
    tail = None if beside else SUBJECT_TAIL_RE.search(part)
    limit = end = tail.start() if tail else len(part)
    names: list[re.Match[str]] = []
    before = ""
    for word in reversed([*NAME_TOKEN_RE.finditer(part, 0, limit)]):
        if part[word.end():limit].strip() or limit - word.end() > 2:
            break
        if not word[0][0].isupper() and (not names or word[0] not in NAME_PARTICLES):
            before = word[0]
            break
        names.insert(0, word)
        limit = word.start()
    no_names = NO_SUBJECTS | DETERMINERS | HE_WORDS | SHE_WORDS | OTHER_PEOPLE | PERSON_TITLES
    while names and (not names[0][0][0].isupper() or names[0][0].casefold().rstrip(".") in no_names or NOW_RE.fullmatch(names[0][0])):
        before = names.pop(0)[0]
    words = [name[0] for name in names]
    if not words or len(words) == 1 and before in {"der", "die", "das", "ein", "eine", "Der", "Die", "Das", "Ein", "Eine"} or re.search(r"['’]s\Z", words[-1]) or NO_PERSON_RE.search(" ".join(words)) or len(words) == 1 and THING_RE.fullmatch(words[0]) \
            or before and THING_RE.fullmatch(f"{before} {words[-1]}"):
        return [], 0, 0
    return words, begin + names[0].start(), begin + end


def time_told(text: str, start: int, name: int, verb: int, stop: int) -> list[int]:
    """Give the years that are the time of a statement: "In 1901, Ada lives" and "Ada lives in Mill in 1901". In "Rosa lives in the house that he built in 1901" the year tells of the house."""
    def plain(part: str) -> bool:
        return not re.search(r"[!?;:()]", part) and all(word[0].isupper() or word.casefold() in TIME_WORDS or word.casefold() in OTHER_PEOPLE or MONTH_IN_DATE_RE.fullmatch(f"1 {word}") for word in NAME_WORD_RE.findall(part))

    years = [int(y[0]) for y in YEAR_OF_AGE_RE.finditer(text, start, name) if not SINCE_RE.search(text, max(start, y.start() - 8), y.start())]  # "Since 1950 Rosa lives in Leeds" tells of today.
    years = years if years and plain(text[start:name]) else []
    if (year := next((y for y in YEAR_OF_AGE_RE.finditer(text, verb, stop) if not HOUSE_NUMBER_RE.match(text, y.start())), None)) and (plain(between := text[verb:year.start()]) or TIME_LINK_RE.search(between)):
        years.append(int(year[0]))
    return years


def ended_life(text: str, first: int, words: list[str], start: int, end: int) -> bool:
    """Tell whether the block gives the death of the person whose name stands from `start` to `end`, or a year beside the name that is too old for a living person."""
    beside = re.compile(r"\s?(?:\([^()\0]{0,60}\)|,[^()\0.;!?]{0,60},)").match(text, end)
    if beside and not RELATIVE_RE.search(beside[0]) and (years := YEAR_OF_AGE_RE.findall(beside[0])) and int(max(years)) < time.localtime().tm_year - LONG_LIFE:
        return True
    places, name = [(end, min(len(text), end + 80))], " ".join(words)
    if len(words) > 1 and (at := text.rfind(name, first, start)) >= 0:
        places.append((at + len(name), start))
    for begin, limit in places:
        life = LIFE_RE.search(text, begin, limit)
        if life and re.fullmatch(r"\s?[,(]\s?[^\W\d_]{0,10}\.?\s?", text[begin:life.start()]) and not NO_DEATH_RE.search(life[0]):
            return True
    return bool(re.search(r"(?<![^\W_])(?:late|falecid[oa]|difunt[oa]|verstorbene|покойн\w{2})\s\Z", text[max(first, start - 20):start], re.IGNORECASE)) or dies_after(text, end)


def present_places(text: str) -> list[int]:
    """Give the place of each named person whom the text speaks of as alive today: "Anna is 84" and "Rosa lives in Leeds".

    One rule serves all languages: the note stays away only if the statement itself has an old year as its time,
    stands after the year of a census, or belongs to a person whose death the same block gives. One place is enough for a line.
    """
    now, found, done = time.localtime().tm_year, [], -1
    for told in sorted([*AGE_TOLD_RE.finditer(text), *LIVES_RE.finditer(text)], key=lambda m: m.start()):
        if told.start() < done:
            continue
        at = told.start()
        first = max(text.rfind("\0", max(0, at - 400), at) + 1, at - 400, 0)
        words, start, end = subject_before(text, first, at)
        age = int(told[1] or told[2] or told[3]) if told.re is AGE_TOLD_RE else None
        if age is None and re.match(rf"\s{_CAPITAL}", text[told.end():told.end() + 2]):
            words = []
        if not words and age is None and (NOW_RE.search(text, max(first, at - 16), at) or SINCE_RE.search(text[max(first, at - 16):max(first, at - 5)])) and (name := NAME_RUN_RE.match(text, told.end() + 1)):  # "Heute lebt Eva in Berlin."
            words, start, end = name[0].split(), name.start(), name.end()
        if not words or age is not None and (age > LONG_LIFE or told[3] and words[-1][-1] not in "еиуюіїЕИУЮІЇ"):
            continue
        stops = [m.end() for m in STATEMENT_STOP_RE.finditer(text, first, start + 1)]
        own = stops[-1] if stops else first
        block = text.find("\0", told.end(), told.end() + 300)
        block = block if block >= 0 else min(len(text), told.end() + 300)
        stop = STATEMENT_STOP_RE.search(text, told.end(), block)
        today = TODAY_RE.search(text, min(start, at), stop.start() if stop else block)
        years = [] if today else time_told(text, own, min(start, at), told.end(), stop.start() if stop else block)
        if not years and not today and not NOW_RE.search(text, end if end < at else max(first, at - 16), told.end() + 16) and not LATER_KIN_RE.search(text, own, start):
            years = [int(y[0]) for census in CENSUS_RE.finditer(text, first, own) for y in YEAR_OF_AGE_RE.finditer(text, max(first, census.start() - 20), census.end() + 20)]
        if years and not any(0 <= now - (year - (age or 0)) <= (LONG_LIFE - 35 if age is None else LONG_LIFE) for year in years):
            continue
        if ended_life(text, first, words, start, end):
            continue
        found.append(start)
        done = text.find("\n", start)
        done = len(text) if done < 0 else done
    return found


def name_after(text: str, at: int) -> tuple[list[str], int, int]:
    """Give the name after "interview with" or "told by", with its start and end. Words such as "my aunt" can stand before it."""
    names: list[re.Match[str]] = []
    last = at
    for count, word in enumerate(NAME_TOKEN_RE.finditer(text, at, at + 120)):
        if not re.fullmatch(r"\s{1,2}" if names else r"[\s:,]{0,3}", text[last:word.start()]):
            break
        low = word[0].casefold().rstrip(".")
        if names and (word[0][0].isupper() or low in NAME_PARTICLES) or word[0][0].isupper() and low not in OTHER_PEOPLE | PERSON_TITLES | DETERMINERS:
            names.append(word)
        elif names or count > 3:
            break
        last = word.end()
    while names and not names[-1][0][0].isupper():
        names.pop()
    words = [name[0] for name in names]
    if not words or NO_PERSON_RE.search(" ".join(words)):
        return [], 0, 0
    return words, names[0].start(), names[-1].end()


def speaker_places(text: str) -> list[int]:
    """Give the place of each named person who gave an interview, a message or a scan in the last years. An archive or an office is no person."""
    now, found, done = time.localtime().tm_year, [], -1

    def recent(first: int, start: int, end: int) -> bool:
        stop = STATEMENT_STOP_RE.search(text, end, end + 300)
        limit = stop.start() if stop else min(len(text), end + 300)
        block = text.find("\0", end, limit)
        limit = block if block >= 0 else limit
        if not YEAR_OF_AGE_RE.search(text, start, limit):  # "Interview with Rosa Lopes. Porto, 12 March 2023." and the next cell.
            limit = min(len(text), limit + 60)
        if not YEAR_OF_AGE_RE.search(text, start, limit):  # "2025: Interview with Eva Roe", and the cell of the date before this one.
            stops = [m.end() for m in STATEMENT_STOP_RE.finditer(text, first, start + 1)]
            own, before = stops[-1] if stops else first, text[max(0, first - 60):first].strip("\0 \n\t").rpartition("\0")[2]
            if own == first and (date := date_cell(before)):
                return now - SPEAKER_YEARS <= date[0] <= now
            limit, start = start, own
        return any(now - SPEAKER_YEARS <= int(y[0]) <= now and not VISIT_YEAR_RE.search(text[max(start, y.start() - 50):y.start()]) for y in YEAR_OF_AGE_RE.finditer(text, start, limit))

    parts: list[list[int]] = []  # Only the text around a year of the last years counts, and it is small in most reports.
    for year in YEAR_OF_AGE_RE.finditer(text):
        if now - SPEAKER_YEARS <= int(year[0]) <= now:
            if parts and year.start() - 700 <= parts[-1][1]:
                parts[-1][1] = year.end() + 250
            else:
                parts.append([max(0, year.start() - 700), year.end() + 250])
    for told in sorted((m for pattern in (SPEAKER_RE, TOLD_RE) for part in parts for m in pattern.finditer(text, *part)), key=lambda m: m.start()):
        at = told.start()
        if at < done:
            continue
        first = max(text.rfind("\0", max(0, at - 400), at) + 1, at - 400, 0)
        leads = not text[first:at].strip() or STATEMENT_STOP_RE.search(text, max(first, at - 4), at + 1)  # "Contou Ana Silva", but not "Shared Matches Project"
        if leads and told.re is TOLD_RE and re.match(r"sent|told|gave|shared|showed|lent|provided|recall|remember|tells", told[0], re.IGNORECASE):
            continue
        words, start, end = name_after(text, told.end()) if told.re is SPEAKER_RE or leads else subject_before(text, first, at, told[0][0] in ", (")
        if len(words) < 2 or all(len(word.rstrip(".")) < 2 for word in words) or not recent(first, start, max(end, told.end())) or ended_life(text, first, words, start, end):
            continue
        found.append(start)
        done = text.find("\n", start)
        done = len(text) if done < 0 else done
    return found


def body_start(parser: ReportInspector, starts: list[int]) -> int:
    """Give the place where the text after <title> starts. The title in the browser tab stands beside no sentence."""
    return next((starts[number] for number, tags in parser.breaks.items() if "/title" in tags and number < len(starts)), 0)


def age_places(text: str, body: int = 0) -> list[int]:
    """Give the place of each birthday or age that puts a birth in the last 110 years, if the person has no death beside it. One place is enough for a line. The page starts at `body`."""
    low, now = text.replace("\u0130", "I").lower(), time.localtime().tm_year
    hits: dict[int, tuple[int, int, str, int]] = {}
    for stems, pattern, kind in AGE_FORMS:
        for stem in stems:
            at = low.find(stem)
            while at >= 0:
                if age := pattern.search(text, max(0, at - 20), at + 60):
                    hits[age.start()] = age.start(1), age.end(), kind, int(age[1])
                at = low.find(stem, at + len(stem))
    found: list[int] = []
    line, many = -1, 0
    for place in sorted(hits):
        if text.find("\n", line + 1, place) >= 0:
            line, many = text.rfind("\n", 0, place), 0
        many += 1
        if found and found[-1] > line:
            continue
        if many > 200:  # A reader has to look at such a line, and a check of each age would be slow.
            found.append(place)
            continue
        number, end, kind, years_old = hits[place]
        first, last = max(0, place - 300), end + 250
        if years_old > LONG_LIFE:
            continue
        # The sentence of the age, and the one before it. That can be the block before.
        own = text.rfind("\0", first, place) + 1 or first
        ends = [m.end() for m in AGE_SENTENCE_RE.finditer(text, own, place + 1)]
        start = ends[-1] if ends else own
        before = ends[-2] if len(ends) > 1 else own
        if not ends and own > first:
            shown = text[first:own].rstrip("\0 \n")
            before = first + shown.rfind("\0") + 1
        block = text.find("\0", end, last)
        stop = block if block >= 0 else min(last, len(text))
        after = AGE_SENTENCE_RE.search(text, end, stop)
        sentence = text[start:after.start() if after else stop]
        years = ages_years(sentence)
        if not years and (kind in "ba" or kind == "t" and not AGE_NOW_RE.match(text, place)):  # The year can stand in the next line, as on a title page.
            years = ages_years(text[max(0, place - 80):end + 80])
        if years and not any(0 <= now - (year - years_old) <= LONG_LIFE for year in years if year <= now + 5):
            continue
        if of_a_thing(text, start, place, end, kind):
            continue
        if kind == "b" and not years and not birthday_of(text, start, after.start() if after else stop, body):
            continue
        if kind == "s" and not AGE_OWNER_RE.search(text[max(start, place - 70):place]):
            continue
        if kind in "ns" and (NUMBERED_RE.search(text, max(start, place - 40), place) or LOCATOR_BEFORE_RE.search(text[first:place]) or after_record_word(text[first:place])):
            continue
        near = low[before:stop]
        deaths = [m.span() for words in (YEAR_DEATHS_RE, WAR_DEATH_RE) for m in words.finditer(text, before, stop)] if any(part in near for part in DEATH_PARTS) else []
        earlier = sorted((a - before, b - before) for a, b in deaths if b <= place)
        if not dead_at_age(text[before:place], start - before, text[end:stop], earlier, any(a >= end for a, _ in deaths), years_old, years):
            found.append(place)
    return found


def birthday_of(text: str, start: int, end: int, body: int) -> bool:
    """Tell whether the sentence of a birthday can belong to somebody. Only a greeting such as "For a 75th birthday" names nobody, if the block beside it names no person either."""
    if not BIRTHDAY_ALONE_RE.fullmatch(text[start:end]):
        return True
    beside = [next(filter(str.strip, parts), "").strip() for parts in (text[max(0, min(start, body), start - 200):start].split("\0")[::-1], text[end:end + 200].lstrip(" !.").split("\0"))]
    return any(not FAMILY_TITLE_RE.fullmatch(part) and (any(not word[0].islower() for word in words) or {word.casefold() for word in words} & (OTHER_PEOPLE | HE_WORDS | SHE_WORDS)) for part in beside if (words := NAME_WORD_RE.findall(part)))


def ages_years(text: str) -> list[int]:
    """Give the years of a text that do not belong to a life such as 1920–1990."""
    lives = [m.span() for m in LIFE_RE.finditer(text)]
    return [int(y[0]) for y in YEAR_OF_AGE_RE.finditer(text) if not any(a <= y.start() < b for a, b in lives)]


def of_a_thing(text: str, start: int, place: int, end: int, kind: str) -> bool:
    """Tell whether an age belongs to a parish, a firm or another thing: "The library turned 50" and "the 100th birthday of the school"."""
    while text[end:end + 1].isalpha():  # "urodzin" stands for "urodziny" too.
        end += 1
    if kind == "a" and not OWN_DAY_RE.match(text, end, end + 60) or THING_AFTER_RE.match(text, end, end + 90):
        return True
    for thing in THING_RE.finditer(text, max(start, place - 120), place):
        if THING_JOIN_RE.fullmatch(text, thing.end(), place) and not PERSON_OF_RE.search(text, max(start, thing.start() - 60), thing.start()):
            return True
    return kind == "t" and text[place:place + 3] == "Faz"  # "Faz 85 anos que" counts years, not a life.


def dead_at_age(before: str, own: int, after: str, earlier: list[tuple[int, int]], later: bool, years_old: int, years: list[int]) -> bool:
    """Tell whether the text before an age, which starts with the sentence before, or the text after it gives the death of the same person. The sentence of the age starts at `own`. `earlier` gives the words for a death before the age, and `later` tells of one after it."""
    if later:
        known = UNKNOWN_DEATH_RE.sub(" unknown ", after)
        died = min(filter(None, (YEAR_DEATHS_RE.search(known), WAR_DEATH_RE.search(known))), key=lambda m: m.start(), default=None)
        if died and own_year_death(known[:died.start()]) and not DOUBT_RE.search(DEATH_END_RE.split(known[died.end():], maxsplit=1)[0]) or dead_in_next(before[own:], known, years):
            return True
    if (name := NAMED_AFTER_RE.match(after)) and (life := LIFE_RE.match(after, name.end())) and not NO_DEATH_RE.search(life[0]):
        return True
    for life in [*LIFE_RE.finditer(before)][-1:]:
        if not NO_DEATH_RE.search(life[0]) and not all_later(years, life[0][-4:]) and same_person(before[:life.start()], before[life.end():], True):
            return True
    for life in [*LIFE_RE.finditer(after)][:1]:  # "Photo: the 60th birthday of Jan, 1980. Jan Mill (1920–1990)."
        names = [name for name in NAME_WORD_RE.findall(AT_PLACE_RE.sub(" ", before)) if name[0].isupper()]
        if any(abs(year - years_old - int(life[1])) < 2 for year in years) and not NO_DEATH_RE.search(life[0]) and names_nobody_else(OWN_RE.sub(" ", after[:life.start()]), names + NAME_WORD_RE.findall(after[:life.start()])) \
                and (not names or {*names} & {*NAME_WORD_RE.findall(after[:life.start()])}):
            return True
    if not earlier or UNKNOWN_DEATH_RE.search(before) or DOUBT_RE.search(before):
        return False
    between = before[earlier[-1][1]:]
    died = YEAR_OF_AGE_RE.search(between[:60])
    return not (died and all_later(years, died[0])) and same_person(before[:earlier[-1][0]], between)


def all_later(years: list[int], death: str) -> bool:
    """Tell whether each year that can belong to an age comes after a death. Then the age is that of another person."""
    return bool(years) and min(years) > int(death)


def same_name_of(one: str, two: str) -> bool:
    """Compare two names. Two forms of a name, such as Jan and Jana, differ by one letter at the end."""
    first, second = one.split(), two.split()
    return all(abs(len(a) - len(b)) < 2 and a[:max(3, min(len(a), len(b)) - 1)] == b[:max(3, min(len(a), len(b)) - 1)] for a, b in zip(first, second)) and (len(first) == len(second) or one in two or two in one)


def dead_in_next(own: str, after: str, years: list[int]) -> bool:
    """Tell whether the sentence after that of an age gives the death of the same person: "Photo of Jan Mill's 60th birthday, 1980. Jan Mill died in 1985."."""
    stop = AGE_SENTENCE_RE.search(after)
    name = NAME_RUN_RE.match(after, stop.end()) if stop else None
    if not name:
        return False
    at = re.compile(r"\s(?:(?:est|was|is|ist|wurde|został[ay]?|a été|был[аи]?|був|була)\s)?").match(after, name.end())
    died = at and (YEAR_DEATHS_RE.match(after, at.end()) or WAR_DEATH_RE.match(after, at.end()))
    if not died:
        return False
    following = AGE_SENTENCE_RE.search(after, died.end())
    told = after[died.end():following.start() if following else len(after)]
    year = YEAR_OF_AGE_RE.search(told)
    if DOUBT_RE.search(told) or year and all_later(years, year[0]):
        return False
    own = f"{own} \0 {after[:stop.start()]}"
    if RELATIVE_RE.search(own) or any(word.casefold() in OTHER_PEOPLE for word in NAME_WORD_RE.findall(OWN_RE.sub(" ", own))):
        return False
    runs = [run.strip() for run in NAME_RUN_RE.findall(MONTH_IN_DATE_RE.sub(lambda m: m[1] or "", NO_NAME_WORD_RE.sub(" , ", AT_PLACE_RE.sub(" , ", own))))]
    if runs:
        return all(same_name_of(run, name[0]) for run in runs)
    return bool(year) and same_person(name[0], own) and bool(OWN_RE.search(own))


def same_person(subject: str, between: str, life: bool = False) -> bool:
    """Tell whether the text between a death and an age leaves the age to the person who died: "Jan Mill died in 1990. He celebrated"."""
    subject = re.split(r"\0|(?<=[^\W_]{3})[.!?;]\s", subject)[-1]
    runs = NAME_RUN_RE.findall(AT_PLACE_RE.sub(" ", subject))
    names = NAME_WORD_RE.findall(runs[-1] if runs else subject)  # After "Anna and Jan Mill died in 1990", Anna can be another person.
    between = re.sub(r"(?<![^\W_])son\s{0,3}\Z", " ", between) if re.search(r"(?<![^\W_])(?:de|du|après|pour|avant)\sson\s{0,3}\Z", between) else between  # "la veille de son 22e anniversaire"
    between = NO_NAME_WORD_RE.sub(" ", AT_PLACE_RE.sub(" ", between))
    if RELATIVE_RE.search(between):
        return False
    # In "her brother Jan Mill (1920–1990) turned 60", the years and the age stand directly beside one name.
    direct = life and runs and re.match(r"\)?\s(?!(?:and|und|i|oraz|et|e|y|и|та|і)\s)(?:[^\W\d_]|\Z)", between) and not re.search(r"(?<![^\W_])(?:of|von|de|du|da|do|d['’]|married|and|und|i|et|e|y|и)\s\Z", subject[:subject.rfind(runs[-1])], re.IGNORECASE)
    subject = PICTURE_OF_RE.sub(" ", subject)
    if not direct and (RELATIVE_RE.search(subject) or any(not m[1] for m in OF_NAME_RE.finditer(subject)) or any(OWN_RE.sub("", name) and name.casefold() in OTHER_PEOPLE for name in NAME_WORD_RE.findall(subject))):
        return False
    words = {word.casefold() for word in NAME_WORD_RE.findall(between)}
    his = bool(words & HE_WORDS - {"on", "il"}) or any(m[1] for m in OWN_RE.finditer(between))
    hers = bool(words & SHE_WORDS) or any(m[2] for m in OWN_RE.finditer(between))
    named = next((name for name in names if name[0].isupper()), "")
    if named and (his or hers):  # "Jan died on her 85th birthday" tells of two people.
        first = named.casefold()
        if hers and his or hers != (first in SHE_WORDS or first not in HE_WORDS and first[-1] in "aeiyаяь"):
            return False
    return names_nobody_else(OWN_RE.sub(" ", between), names, pronouns=True)


def paper_name(before: str) -> bool:
    """Tell whether the name at the end of a text is one of a journal, a museum or a society, as in "Radom Gazette"."""
    joins, after = {"of", "the", "and", "i", "für", "de", "для", "и"}, ""
    for word in reversed(before.split()):
        if len(word) > 2 and word.endswith((".", ",", ";", ":")):
            return False
        if PERIODICAL_RE.match(word) and (word[0].isupper() or after in joins):  # Not "founder of the museum Ola Borek".
            return True
        if not word[0].isupper() and word not in joins:
            return False
        after = word
    return False


def date_cell(cell: str) -> tuple[int, bool] | None:
    """Give the year of a table cell that holds one date, such as "c. 4 May 1950 [2]", and tell whether it is a full date."""
    if len(cell) > 90 or not YEAR_OF_AGE_RE.search(cell):
        return None
    cell = CELL_NOTE_RE.sub(" ", cell)
    years, date = YEAR_OF_AGE_RE.findall(cell), FULL_DATE_RE.search(cell)
    if len(years) != 1:
        return None
    rest = cell.replace(date[0] if date else years[0], " ", 1).strip()
    return None if DIGIT_RE.search(rest) or len(rest) > 40 else (int(years[0]), bool(date))


def event_name(rest: str) -> list[str]:
    """Give the words of the name in "of Eva Roe, Mill". A name that no other row can repeat for sure, as in "of a son of Tom", is one empty word."""
    rest = rest.lstrip(" :,\u2013-")
    stop = NAME_STOP_RE.search(rest)
    rest = rest[:stop.start()] if stop else rest
    words: list[str] = []
    child = False
    for word in NAME_TOKEN_RE.findall(rest):
        low = word.casefold().rstrip(".")
        if child and low in {"of", "to", "de", "do", "da", "del"}:
            break
        if not words and low in {"son", "daughter", "child", "filho", "filha", "hijo", "hija", "fils", "fille"}:  # "her son Tom", but not "a son of Tom"
            child = True
            continue
        if low in OTHER_PEOPLE or RELATIVE_RE.fullmatch(low):
            break
        if re.search(r"['’]s\Z", low):
            return [""]
        if word[0].isupper():
            words.append(low)
        elif "’" in low or "'" in low:  # "d’Eva"
            words.append(re.split("['’]", low)[-1])
    return words or [""]


BIRTH_PAPER_RE = re.compile(r"\s(?:certificates?|certs?\.?|records?|entry|entries|acts?|index|indexes|notices?|announcements?|extracts?|registration|dates?|years?|places?)(?![^\W_])", re.IGNORECASE)
PAPER_ACTION_RE = re.compile(r"(?<![^\W_])(?:issued|ordered|requested|found|obtained|received|copied|seen|viewed|sent|searched|checked|lost|missing)(?![^\W_])", re.IGNORECASE)
BIRTH_PLACE_RE = re.compile(r"\s(?:in|at|near|em|no|na|en|à|au|w|we|в|во|у|bei|im|zu|am)\s", re.IGNORECASE)


def told_birth(cell: str) -> tuple[list[str], bool] | None:
    """Give the name in a cell such as "Birth of Eva Roe" or "Eva Roe is born in Mill", and tell whether it is a baptism. Another event, a thing and a person whose death the cell gives are nothing."""
    if STILLBORN_RE.search(cell) or BIRTH_AND_DEATH_RE.match(cell):
        return None
    if BORN_COLUMN_RE.fullmatch(cell):
        return [], False
    if event := BIRTH_EVENT_RE.match(cell):
        rest = cell[event.end():]
        part = re.split("[,(;]", rest, maxsplit=1)[0]
        if paper := BIRTH_PAPER_RE.match(part):  # "Birth record of Eva Roe" is the birth, and "Birth certificate issued" is not.
            if not NAME_RUN_RE.search(part, paper.end()) or PAPER_ACTION_RE.search(part, paper.end()):
                return None
            part = part[paper.end():]
        short = BIRTH_PLACE_RE.split(part, maxsplit=1)[0]  # "Birth of Eva in hospital"
        part = short if NAME_RUN_RE.search(short) else part
        if NO_PERSON_RE.search(part) or any(THING_RE.fullmatch(word) for word in NAME_WORD_RE.findall(part)):
            return None
        life, name = LIFE_RE.search(rest), NAME_RUN_RE.search(rest)
        if life and re.fullmatch(r"[^(]{0,80}\(\s?", rest[:life.start()]) and not RELATIVE_RE.search(rest[:life.start()]) and not NO_DEATH_RE.search(life[0]) or dies_after(rest, name.end() if name else 0):
            return None
        return event_name(rest), bool(event[1])
    born = BORN_NOW_RE.search(cell)
    if not born:
        return None
    before = STATEMENT_STOP_RE.split(cell[:born.start()])[-1]
    label, _, _ = before.rpartition(":")
    if OTHER_EVENT_RE.search(before) or YEAR_DEATHS_RE.search(before) or CENSUS_RE.search(before) or NO_PERSON_BORN_RE.search(before) or NO_PERSON_RE.search(label) \
            or YEAR_OF_AGE_RE.search(cell, born.end(), born.end() + 40) or dies_after(cell, born.end()) \
            or "," in before and not all(word[0].isupper() or word.casefold() in OTHER_PEOPLE or word in TIME_WORDS for word in NAME_WORD_RE.findall(before)):
        return None
    if not before.strip():  # "Urodził się Jan Nowak"
        return event_name(cell[born.end():]), False
    runs = NAME_RUN_RE.findall(before)
    return event_name(runs[-1]) if runs and "’s" not in before and "'s" not in before else [""], False


def told_death(cell: str) -> list[str] | None:
    """Give the name in a cell such as "Death of Tom Roe" or "Tom Roe died in Leeds". In doubt, the cell gives no death."""
    if DEATH_COLUMN_RE.fullmatch(cell):
        return []
    if DOUBT_RE.search(cell) or UNKNOWN_DEATH_RE.search(cell):
        return None
    if event := DEATH_EVENT_RE.match(cell):
        return event_name(cell[event.end():])
    died = DIES_RE.search(cell)
    before = STATEMENT_STOP_RE.split(cell[:died.start()])[-1] if died else ""
    if died and not before.strip():  # "Zmarł Jan Nowak"
        return event_name(cell[died.end():])
    words = [word for word in NAME_WORD_RE.findall(before) if word[0].isupper()]
    if not words or "," in before or NO_DEATH_RE.search(before) or RELATIVE_RE.search(before) or not names_nobody_else(before, words):
        return None
    return [word.casefold() for word in words]


def row_event(cells: list[str], head: list[str]) -> tuple[int, int, bool, list[str], bool, bool] | None:
    """Read a row that gives a birth or a death in one cell and its date in another: the year, the cell of the date, whether it is a full date, the name, and whether it tells of a death or of a baptism."""
    dates = [(n, found) for n, cell in enumerate(cells) if (found := date_cell(cell))]
    for at, cell in enumerate(cells) if dates else ():
        if at == dates[0][0] or not cell or len(cell) > 400:
            continue
        born, died = told_birth(cell), None
        if not born:
            died = told_death(cell)
            if died is None:
                continue
        names = born[0] if born else died or []
        if not names:  # "Birth" alone. The name can stand in another cell.
            others = [n for n in range(len(cells)) if n not in (at, dates[0][0]) and not (n < len(head) and NO_PERSON_COLUMN_RE.search(head[n])) and not plain_grade(cells[n])]
            named = [n for n in others if n < len(head) and PERSON_COLUMN_RE.search(head[n])] or others
            names = next((words for n in named if (words := event_name(cells[n])) != [""]), [])
        (year, full), n = dates[0][1], dates[0][0]
        return year, n, full, names, not born, bool(born and born[1])
    return None


def open_births(events: list[tuple[int, int, bool, list[str], bool, bool]]) -> list[tuple[int, int, bool, list[str], bool, bool]]:
    """Give the births among the events of one table whose person has no death there. One death ends the life of one person only."""
    people: list[tuple[list[str], list[tuple[int, int, bool, list[str], bool, bool]]]] = []
    dead: set[int] = set()
    known_by: dict[tuple[str, ...], list[int]] = {}  # The people by each pair of words in the name, so that a long table stays fast.
    for event in sorted((e for e in events if e[3]), key=lambda e: e[0]) + [e for e in events if not e[3]]:
        year, names, is_death = event[0], event[3], event[4]
        words = sorted({*names[:6]})
        keys = [(one, two) for n, one in enumerate(words) for two in words[n + 1:]] or [tuple(words)]
        same = [n for n in sorted({n for key in keys for n in known_by.get(key, ())}) if n not in dead and 0 <= year - people[n][1][0][0] <= LONG_LIFE and names != [""]
                and ({*people[n][0]} <= {*names} or {*names} <= {*people[n][0]})]
        if is_death:
            dead.update(same[:1] if names else [n for n in same if n == len(people) - 1])
        elif names and (near := [n for n in same if year - people[n][1][0][0] <= 2]):  # The baptism or a second record.
            people[near[0]][1].append(event)
        else:
            for key in keys:
                known_by.setdefault(key, []).append(len(people))
            people.append((names, [event]))
    return [birth for n, (_, births) in enumerate(people) if n not in dead for birth in births]


def birth_year_lines(parser: ReportInspector, dates_only: bool = False) -> list[int]:
    """Give the lines of the birth years without a death in the same sentence, table row or heading. With `dates_only`, give only the full birth dates in tables."""
    starts: list[int] = []

    def find(text: str) -> list[int]:
        records: list[int] = []
        text = text if dates_only else short_births(text)
        places = set() if dates_only else {*birth_year_places(text, records)}
        head: list[str] = []
        told: list[tuple[list[str], list[str], list[list[int]]]] = []
        rows, heads, row, columns = [], [], [], None  # A heading holds its start, its end, its level and the number of the heading above it.
        now = time.localtime().tm_year
        for number, tags in parser.breaks.items():
            at = starts[number] if number < len(starts) else len(text)
            for tag in tags:
                if tag in {"td", "th"}:
                    row.append([at, at])
                elif tag in {"/td", "/th"} and row:
                    row[-1][1] = at
                elif tag in {"tr", "/tr", "table", "/table"}:
                    if row:
                        row = [(start, end if end > start else following) for (start, end), following in zip(row, [*(start for start, _ in row[1:]), at])]
                        cells = [text[start:end].strip("\0 \n\t") for start, end in row]
                        if columns is None:
                            born, died = ([n for n, cell in enumerate(cells) if name.fullmatch(cell)] for name in (BORN_COLUMN_RE, DEATH_COLUMN_RE))
                            columns = born, died, [n for n, cell in enumerate(cells) if PLACE_COLUMN_RE.search(cell)]
                            head = cells
                        elif columns[0]:
                            for n in columns[0]:
                                date = date_cell(cells[n]) if n < len(cells) else None
                                year = date and date[1] and str(date[0]) or not dates_only and n < len(cells) and (found := YEAR_CELL_RE.fullmatch(cells[n])) and found[1]
                                if year and now - LONG_LIFE <= int(year) <= now:
                                    place = text.index(year, row[n][0])
                                    dead = dead_in_column(cells, n, *columns) or dead_by_name(cells, n, head)
                                    (places.discard if dead else places.add)(place)
                        told.append((cells, head, row))
                        for n, cell in enumerate(() if dates_only else cells):
                            if (life := OPEN_LIFE_CELL_RE.fullmatch(cell)) and now - LONG_LIFE <= int(life[1]) <= now and not any(NO_PERSON_RE.search(other) for other in cells):
                                places.add(text.index(life[1], row[n][0]))
                        rows.append((row[0][0], at, cells, [start for start, _ in row]))
                        row = []
                    if tag in {"table", "/table"}:
                        columns, head = None, []
                        # Without a full recent date, a table gives the plain check nothing.
                        if not dates_only or any((date := date_cell(cell)) and date[1] and date[0] >= now - LONG_LIFE for cells, *_ in told for cell in cells):
                            events = [(event[0], text.index(str(event[0]), row[event[1]][0]), *event[2:]) for cells, names, row in told if (event := row_event(cells, names))]
                            places |= {place for year, place, full, *_, baptism in open_births(events) if now - LONG_LIFE <= year <= now and (full and not baptism or not dates_only)}
                        told = []
                elif tag[0] == "h" and tag[1:].isdigit():
                    level, above = int(tag[1:]), len(heads) - 1
                    while above >= 0 and heads[above][2] >= level:
                        above = heads[above][3]
                    heads.append([at, at, level, above])
                elif tag[:2] == "/h" and tag[2:].isdigit() and heads:
                    heads[-1][1] = at
        row_starts, head_starts = [row[0] for row in rows], [head[0] for head in heads]
        for place in records:  # The name can stand in a cell before "ur. 1920, akt 5".
            index = bisect.bisect_right(row_starts, place) - 1
            if index >= 0 and place < rows[index][1] and NAME_RUN_RE.search(text, row_starts[index], place) and not YEAR_DEATHS_RE.search(text[place:place + 200].partition("\0")[0]) and not dead_beside(text, place):
                places.add(place)
        places = {place for place in places if not dead_in_row(text, place, rows, bisect.bisect_right(row_starts, place) - 1)
                  and not dead_in_heading(text, place, heads, bisect.bisect_right(head_starts, place) - 1)}
        if dates_only or not (places := places.union(birth_places(text))):
            return sorted(places)
        if not heads and not parser.people:
            return sorted(places)
        cards, known = {str(card["name"]) for card in parser.people}, {}
        return sorted(place for place in places if not ((year := RECENT_YEAR_RE.search(text, place, place + 45)) and life_above(text, year.start(), heads, bisect.bisect_right(head_starts, place) - 1, cards, known, now)))

    return lines_in_text(parser, find, starts=starts)


def dead_in_row(text: str, at: int, rows: list[tuple[int, int, list[str], list[int]]], index: int) -> bool:
    """Tell whether another cell of the table row gives the death."""
    if index < 0 or at >= rows[index][1]:
        return False
    _, _, cells, starts = rows[index]
    own = bisect.bisect_right(starts, at) - 1
    before = text[starts[own]:at]
    names, between = NAME_WORD_RE.findall(BORN_RE.sub(" ", " ".join([*cells[:own], before]))), [text[at + 4:starts[own] + len(cells[own]) + 1].partition("\0")[0]]
    for cell in cells[own + 1:]:
        if BORN_RE.search(cell) or names_other(between[-1], names):  # A death after another name belongs to that person.
            break
        if death_cell(cell):
            return True
        between.append(cell)
    return any(own_life(cell, text[at:at + 4], before) and not any(names_other(other, NAME_WORD_RE.findall(cell)) for other in cells[n + 1:own]) for n, cell in enumerate(cells[:own]))


def dead_by_name(cells: list[str], own: int, head: list[str]) -> bool:
    """Tell whether the cell under "Name" or "Child" says that this person is dead, as in "Tom Roe, deceased". A cell under "Father" or "Wife" says nothing, and two such columns are a doubt."""
    named = [k for k in range(min(own, len(head), len(cells))) if CHILD_COLUMN_RE.search(head[k]) or PERSON_COLUMN_RE.search(head[k]) and not any(word.casefold() in OTHER_PEOPLE for word in NAME_WORD_RE.findall(head[k]))]
    name = NAME_RUN_RE.match(cells[named[0]]) if len(named) == 1 else None
    return bool(name) and dies_after(cells[named[0]], name.end())


def dead_in_column(cells: list[str], own: int, born: list[int], died: list[int], places: list[int]) -> bool:
    """Tell whether the column for the death gives a year for the person whose birth year stands in the cell `own`."""
    following = min((n for n in born if n > own), default=len(cells))
    for n in (n for n in died if own < n < following or n < own and len(born) == len(died) == 1):
        if n < len(cells) and re.search(r"(?<![0-9])[12][0-9]{3}(?![0-9])", cells[n]) and not DOUBT_RE.search(cells[n]) and not NO_DEATH_RE.search(cells[n]):
            names = NAME_WORD_RE.findall(" ".join(cells[:min(n, own)]))
            return not any(names_other(cells[k], names) for k in range(min(n, own) + 1, max(n, own)) if k not in places)
    return False


def dead_in_heading(text: str, at: int, heads: list[list[int]], index: int) -> bool:
    """Tell whether a heading above gives the whole life of the person. Another name or a relative below it ends its reach."""
    while index >= 0:
        start, end, _, above = heads[index]
        if at - end > 600:
            return False  # A long text can name somebody whom this check does not see.
        if end <= at and own_life(text[start:end], text[at:at + 4], SECTION_WORD_RE.sub(" ", text[end:at])) and not RELATIVE_RE.search(text[end:at]):
            return True
        index = above
    return False


def fits_pronoun(name: str, pronoun: str, born: str = "") -> bool:
    """Tell whether "he" or "she" surely fits a name. The form of "urodził" or "родилась" tells it too. In doubt it does not."""
    his = his_name(name)
    if form := re.search(r"(?:urodzi(ła)?ł?|роди(лась)?(?:лся)?|народи(лася)?(?:вся)?)(?![^\W_])", born, re.IGNORECASE):
        told = not (form[1] or form[2] or form[3])
        if his is not None and his != told:
            return False
        his = told
    return his is not None and pronoun.casefold() in (HE_WORDS if his else SHE_WORDS)


def blocks_above(text: str, first: int, end: int) -> Iterator[str]:
    """Give the blocks before a place, the last one first. A block that starts before `first` is not whole."""
    while end > 0:
        at = text.rfind("\0", first, end)
        if at < 0 and first:
            return
        if part := text[at + 1:end].strip():
            yield part
        end = at


def life_above(text: str, place: int, heads: list[list[int]], index: int, cards: set[str], known: dict, now: int) -> bool:
    """Tell whether the nearest heading or card above a birth gives the whole life of the same person, and the text below it says nothing else. `index` is the number of that heading, `cards` holds the names on the cards, and `known` keeps the answer for each heading and its section."""
    born = int(text[place:place + 4])
    start, done = heads[index][:2] if index >= 0 else (0, 0)
    found = known.get(done, False) if index >= 0 else None
    if found is False:
        title = text[start:done].strip("\0 \n\t")
        life, at = TITLE_LIFE_RE.fullmatch(title), done
        name, years = (life[1], life.groups()[-2:]) if life else (title, None)
        if not life:  # The years can stand in the line below the name.
            line = STORY_LINE_RE.match(text, done)
            if (life := LIFE_ONLY_RE.fullmatch(line[1].strip("() "))) and re.fullmatch(_NAME, name):
                years, at = life.groups(), line.end()
        found = known[done] = (name, at, *map(int, years)) if years else None
    if not found and cards:
        end = text.rfind("\0", done, place)
        for part in blocks_above(text, max(done, place - 700), end):
            title = TITLE_LIFE_RE.fullmatch(part)
            if life := title or LIFE_ONLY_RE.fullmatch(part.strip("() ")):
                at = text.rindex(part, 0, end)
                name = title[1] if title else next(blocks_above(text, max(done, at - 200), at - 1), "")
                found = (name, at + len(part), *map(int, life.groups()[-2:])) if name.casefold() in cards and re.fullmatch(_NAME, name) else None
                break
    if not found or found[2] != born:
        return False
    name, at, _, died = found
    if (at, died) not in known:
        level = heads[index][2] if index >= 0 else 0
        following = index + 1
        while following < len(heads) and heads[following][2] > level > 0:
            following += 1
        known[at, died] = plain_story(text, at, heads[following][0] if following < len(heads) else len(text), name, died) if born <= died <= now else -1
    return 0 <= known[at, died] < place and "\0" not in text[known[at, died]:place]


def plain_story(text: str, at: int, end: int, name: str, died: int) -> int:
    """Give the place of the word for the birth if a text holds one birth, that of this person, and only plain words of the past up to the year of death. Else give -1."""
    names = NAME_WORD_RE.findall(name)
    if any(word.casefold() in JOIN_WORDS or word.casefold() in OTHER_PEOPLE for word in names) or SECTION_WORD_RE.search(name) or NO_PERSON_RE.search(name):
        return -1
    before, subject, born, dead = "", False, -1, False
    for part in STORY_PART_RE.finditer(text, at, end):
        kind, word = part.lastgroup, part[0]
        if kind == "word":
            low = word.casefold()
            spoken = (low in HE_WORDS or low in SHE_WORDS) and (low not in {"on", "il"} or word == "On" and not DIGIT_RE.match(text, part.end() + 1))
            if word in names or spoken:
                if dead or spoken and not fits_pronoun(name, low):
                    return -1
                subject = subject or spoken or word == names[0]
            elif low not in STORY_WORDS and word not in JOB_WORDS and not (word[0].isupper() and before in PLACE_BEFORE) or word == "I":
                return -1
            if low in BIRTH_TOLD:
                if born >= 0 or not subject:
                    return -1
                born = part.start()
            dead = dead or low in DEATH_TOLD
            before = low
        elif kind == "other" or kind == "year" and int(word) > died:
            return -1
    return born


def name_key(text: str) -> list[str]:
    return [word for word in NAME_WORD_RE.findall(unicodedata.normalize("NFC", text).casefold()) if word not in NAME_PARTICLES]


def life_conflicts(parser: ReportInspector) -> list[str]:
    """Give each dead person with two birth years or two death years, as in "Jan Mill: 1921 on line 8, 1922 on line 20". Two people of one name, a rough year and a text that compares two years give nothing."""
    told: list[tuple[str, int | None, int | None, int]] = []  # The name, the birth, the death and the place or the line.
    for card in parser.people:
        if (life := LIFE_RE.search(years := str(card["years"]))) and not ROUGH_YEAR_RE.search(years) and not NO_DEATH_RE.search(years) and "/" not in years:
            told.append((str(card["name"]), int(life[1]), int(life[0][-4:]), -int(str(card["years_line"]))))
    starts: list[int] = []
    groups: dict[str, list[tuple[list[str], str, int | None, int | None, int]]] = {}

    def find(text: str) -> list[int]:
        for bracket in LIFE_BRACKET_RE.finditer(text):
            opened = bracket.start()
            life, name = LIFE_RE.search(text, opened, opened + 90), re.search(rf"{_NAME}\s?\Z", text[max(0, opened - 90, text.rfind("\0", 0, opened) + 1):opened])
            if not life or ")" in text[opened:life.start()]:
                continue
            if name and not ROUGH_YEAR_RE.search(text[opened:life.end() + 2]) and "/" not in text[opened:life.end() + 1] and not NO_DEATH_RE.search(text[opened:life.end()]) \
                    and int(life[0][-4:]) <= time.localtime().tm_year and not COMPARED_RE.search(whole_statement(text, opened - len(name[0]), life.end())):
                told.append((name[0], int(life[1]), int(life[0][-4:]), life.start()))
        # Without one whole life, two years can belong to two people. Only these first names can have a second year.
        known = sorted({key[0] for name, *_ in told if (key := name_key(name))})
        if not known:
            return []
        # A pattern that starts with plain letters is the fastest one, so this loop checks the ends of the name.
        named = re.compile("|".join(sorted({re.escape(form) for name in known for form in (name.capitalize(), name.upper())}, key=len, reverse=True)))
        people = [m.start() for m in named.finditer(text) if not text[m.start() - 1:m.start()].isalnum() and not text[m.end():m.end() + 1].isalnum()]
        row_ends = [starts[number] for number, tags in parser.breaks.items() if number < len(starts) and ("tr" in tags or "/tr" in tags)]
        numbers = [*parser.breaks]
        edges = [starts[number] if number < len(starts) else len(text) for number in numbers]
        for index in sorted({index for at in people if 0 < (index := bisect.bisect_right(row_ends, at)) < len(row_ends)}):
            first, last = row_ends[index - 1], row_ends[index]
            if YEAR_OF_AGE_RE.search(text, first, last):
                cells = cells_between(text, parser, numbers, edges, first, last)
                row = [cell for cell, _ in cells]
                if not row or COMPARED_RE.search(" ".join(row)) or any(ROUGH_YEAR_RE.search(cell) for cell in row if len(cell) < 40 and DIGIT_RE.search(cell)):
                    continue
                if len({*YEAR_OF_AGE_RE.findall(" ".join(row))}) == 1 and (event := row_event(row, [])) and not event[5] and event[3] and event[3] != [""]:
                    year, n, _, words, death, _ = event
                    told.append((" ".join(words), None if death else year, year if death else None, text.index(str(year), cells[n][1])))
                for n, cell in enumerate(row[1:], 1):
                    if (life := LIFE_RE.fullmatch(cell)) and "/" not in cell and (name := re.fullmatch(_NAME, row[n - 1])):
                        told.append((name[0], int(life[1]), int(life[0][-4:]), cells[n][1] + 1))
        stories: list[tuple[int, re.Match[str], re.Match[str], bool, str]] = []
        for begin in people:
            if text[max(0, begin - 9):begin].rstrip()[-1:] not in {"", "\0", ".", "!", "?", ";", "]"}:
                continue
            died = None if (subject := STORY_BIRTH_RE.match(text, begin)) else STORY_DEATH_RE.match(text, begin)
            subject = subject or died
            year = YEAR_OF_AGE_RE.search(text, subject.end(), subject.end() + 60) if subject else None
            if year and (key := name_key(subject[1])):
                stories.append((begin, subject, year, bool(died), key[0]))
        # Only a name with two years needs the slow checks.
        years: dict[tuple[str, bool], set[int]] = {}
        for name, born, death, _ in told:
            if key := name_key(name):
                years.setdefault((key[0], False), set()).add(born)
                years.setdefault((key[0], True), set()).add(death)
        for _, _, year, died, first in stories:
            years.setdefault((first, died), set()).add(int(year[0]))
        doubled = {first for (first, _), numbers in years.items() if len(numbers - {None}) > 1}
        for begin, subject, year, died, first in stories:
            if first not in doubled:
                continue
            block = text.find("\0", begin)
            stop = STATEMENT_STOP_RE.search(text, subject.end(), block if block >= 0 else len(text))
            sentence, gap = text[begin:stop.start() if stop else block if block >= 0 else len(text)], text[subject.end():year.start()]
            if year.end() <= begin + len(sentence) and text[year.end():year.end() + 1] not in {"/", "?"} and names_nobody_else(gap, []) and not any(other.search(gap) for other in (ROUGH_YEAR_RE, YEAR_DEATHS_RE, OTHER_EVENT_RE)) \
                    and not COMPARED_RE.search(whole_statement(text, begin, year.end())) and not DOUBT_RE.search(sentence) and not any(0 < abs(int(other) - int(year[0])) < 6 for other in YEAR_OF_AGE_RE.findall(sentence)):
                told.append((subject[1], *((None, int(year[0])) if died else (int(year[0]), None)), year.start()))
        # A source gives the years of a record, and the part on conflicts compares them.
        away = [(starts[first], starts[last] if last < len(starts) else len(text)) for first, last in parser.entry_chunks if first < len(starts)]
        heads = [(at, int(tag[1:])) for at, tags in zip(edges, parser.breaks.values()) for tag in tags if tag[:1] == "h" and tag[1:].isdigit()]
        for n, (at, level) in enumerate(heads):
            if COMPARED_RE.search(text[at:at + 150].lstrip("\0").partition("\0")[0]):
                away.append((at, next((other for other, depth in heads[n + 1:] if depth <= level), len(text))))
        away.sort()
        for fact in told:
            index = bisect.bisect_right(away, (fact[3], len(text) + 1)) - 1
            if (fact[3] < 0 or index < 0 or not any(first <= fact[3] < last for first, last in away[max(0, index - 3):index + 1])) and (key := name_key(fact[0])):
                groups.setdefault(key[0], []).append((key, *fact))
        for first in [first for first, facts in groups.items() if len({fact[2] for fact in facts} - {None}) < 2 and len({fact[3] for fact in facts} - {None}) < 2]:
            del groups[first]
        one_name_run = re.compile(_NAME)
        for first, facts in groups.items():
            longest = {*max((fact[0] for fact in facts), key=len)}
            runs = (key for at in people if (key := name_key(one_name_run.match(text, at)[0])) and key[0] == first)
            if any(not {*fact[0]} <= longest for fact in facts) or any(not {*run} <= longest for run in runs):  # Two people have this first name.
                facts[:] = [fact for fact in facts if {*fact[0]} == longest and len(longest) > 1]
        return [fact[4] for facts in groups.values() for fact in facts if fact[4] >= 0]

    lines = iter(lines_in_text(parser, find, quotes=False, starts=starts))
    found = []
    for facts in groups.values():
        facts = [(*fact[:4], -fact[4] if fact[4] < 0 else next(lines)) for fact in facts]
        lives = {(birth, death) for _, _, birth, death, _ in facts if birth and death}
        if not lives or len({birth for birth, _ in lives}) > 1 and len({death for _, death in lives}) > 1 or any(GENERATION_RE.search(fact[1]) for fact in facts):
            continue
        longest = max((fact[0] for fact in facts), key=len)
        shown = next((fact[1] for fact in facts if fact[0] == longest and fact[1] != fact[1].casefold()), " ".join(word.capitalize() for word in longest))
        for n, kind, near in ((2, "birth", 13), (3, "death", 5)):
            sure = {life[n - 2] for life in lives}
            years: dict[int, set[int]] = {}
            for fact in facts:
                if fact[n] and (fact[2] and fact[3] or min(abs(fact[n] - year) for year in sure) <= near):
                    years.setdefault(fact[n], set()).add(fact[4])
            if len(years) > 1:
                found.append(f"the {kind} year of {without_private(shown.strip())}: " + ", ".join(f"{year} {on_lines(sorted(at))}" for year, at in sorted(years.items())))
    return found


def whole_statement(text: str, first: int, last: int) -> str:
    """Give the sentence around a place, with a short remark behind it, such as the grade of the paragraph."""
    start = max(text.rfind("\0", 0, first) + 1, first - 200)
    start = max([start, *(m.end() for m in STATEMENT_STOP_RE.finditer(text, start, first))])
    block = text.find("\0", last)
    block = min(block if block >= 0 else len(text), last + 300)
    stop = STATEMENT_STOP_RE.search(text, last, block)
    return text[start:block if not stop or block - stop.end() < 40 else stop.start()]


def cells_between(text: str, parser: ReportInspector, numbers: list[int], edges: list[int], first: int, last: int) -> list[tuple[str, int]]:
    """Give the text and the start of each table cell between two places."""
    cells, edge = [], -1
    for n in range(bisect.bisect_left(edges, first), bisect.bisect_right(edges, last)):
        for tag in parser.breaks[numbers[n]]:
            if edge >= 0 and tag in {"td", "th", "/td", "/th", "tr", "/tr"}:
                cells.append((text[edge:edges[n]].strip("\0 \n\t"), edge))
                edge = -1
            if tag in {"td", "th"} and edges[n] < last:
                edge = edges[n]
    return cells


def backward_lives(text: str) -> list[int]:
    """Give the place of each pair of life years in brackets, after a name, whose second year is the smaller one."""
    return [m.start() for m in BRACKET_LIFE_RE.finditer(text) if int(m[2]) < int(m[1])
            and (name := re.search(r"([^\W\d_]+)[.\"'”’»\]]{0,2}\s{0,3}\Z", text[max(0, m.start() - 60):m.start()]))
            and name[1][0].isupper() and not LOCATOR_BEFORE_RE.search(text[max(0, m.start() - 60):m.start()])]


def damaged_lines(parser: ReportInspector) -> list[int]:
    """Give the lines of letters that a program read with the wrong table or lost."""
    if not DAMAGED_START_RE.search("".join(parser.chunks)):
        return []
    lines = []
    for chunk, line in zip(parser.chunks, parser.chunk_lines):
        seen = 0
        for match in DAMAGED_RE.finditer(chunk):
            line += chunk.count("\n", seen, match.start())
            seen = match.start()
            lines.append(line)
    return lines


def find_phones(text: str) -> list[int]:
    if not SIX_DIGITS_RE.search(text):
        return []
    low = text.lower()
    more = (MORE_PHONES_RE,) if any(part in low for part in PHONE_PARTS) else ()
    if any(part in low for part in ("tel", "tél", "phone", "mobile", "тел")):
        more = (PHONE_AFTER_WORDS_RE, *more)
    parts: list[list[int]] = []
    for run in PHONE_RUN_RE.finditer(text):
        if run[1] and parts and run.start() - 100 <= parts[-1][1]:
            parts[-1][1] = run.end() + 80
        elif run[1]:
            parts.append([max(0, run.start() - 100), run.end() + 80])
    found = [m.start() for pattern in (PHONE_RE, *more) for part in parts for m in pattern.finditer(text, *part)]
    for run in NUMBER_RUN_RE.finditer(text):
        for pattern in (AMERICAN_PHONE_RE, LOOSE_PHONE_RE):
            found += [m.start() for m in pattern.finditer(text, run.start(), min(run.end() + 2, len(text))) if not after_record_word(text[max(0, m.start() - 80):m.start()])]
    return found


def after_record_word(before: str) -> bool:
    """Tell whether a number after this text belongs to a film, an act or another record, as in "films no. 12, 13 and"."""
    words = RECORD_TOKEN_RE.findall(before)
    while len(words) > 1 and words[-1].lower() in NUMBER_JOINS and words[-2][0].isdigit():
        del words[-2:]
    numbered = False
    if len(words) > 1 and words[-1].lower().rstrip(".") in NUMBER_WORDS:
        numbered = True
        words.pop()
    if not words:
        return False
    if words[-1] in ("MS", "MSS"):  # "Ms" is a person.
        return True
    word = words[-1].lower()
    if word[-1] == "." and word[:-1] not in SHORT_WORDS:
        return False
    return bool(RECORD_WORD_RE.fullmatch(word.rstrip("."))) or numbered and word == "call" or word == "line" and words[-2:-1] == ["manifest"] or word == "card" and words[-2:-1] in (["draft"], ["Draft"])


def words_before(text: str, at: int) -> tuple[str, str]:
    """Give the sentence, cell or paragraph up to a place, and the same with the titles directly before it, as a heading or the cell beside it gives them."""
    *others, own = PIECE_END_RE.split(text[max(0, at - 300):at])
    whole = own
    for piece in reversed(others):
        if piece.strip():
            if len(piece) > 120 or any(word[0].islower() for word in NAME_WORD_RE.findall(re.sub(rf"\s{TITLE_JOINS}", " ", piece))):
                break
            whole = f"{piece.strip()}, {whole}"
    return own, whole


def holds_person(text: str, place: str = "") -> bool:
    """Tell whether a text holds the name of a person beside that of an office. Two words with a capital are enough, if they name no street and not `place`, the town after a postal code."""
    for run in CAPITAL_RUN_RE.finditer(text):
        name = CONTACT_RE.sub(" ", run[0]).strip()
        if not name or OFFICE_RE.search(run[0]) or STREET_RE.search(run[0]) or place.startswith(name) or re.search(r"[0-9]\s?\Z", text[max(0, run.start() - 3):run.start()]) \
                or re.match(r"\.?\s[0-9]", text[run.end():run.end() + 3]) or STREET_RE.search(text[max(0, run.start() - 12):run.start()]):
            continue
        if all(word.casefold() in ROOM_WORDS for word in NAME_WORD_RE.findall(name)):
            continue
        if " " in name or CONTACT_RE.search(text[max(0, run.start() - 25):run.end()]):
            return True
    return False


def own_office(whole: str, place: str = "") -> bool:
    """Tell whether a phone number or an address after this text is that of an archive or office, with no person beside it. In doubt it is private."""
    return bool(OFFICE_RE.search(OFFICE_STREET_RE.sub(" ", whole))) and not holds_person(whole, place)


def named_phones(text: str, in_cell: Callable[[int], bool] = lambda at: True) -> list[int]:
    """Give the place of each phone number that only the name or the words such as "write to" before it show. `in_cell` tells whether a place lies in a table."""
    found = []
    text = text.replace("\u00a0", " ").replace("\n", " ")
    for quick in NAMED_PHONE_QUICK_RE.finditer(text):
        number = NAMED_PHONE_RE.match(text, quick.start())
        if not number:
            continue
        at, apart = number.start(), number[0][3:4] in " \u00a0.-"
        own, whole = words_before(text, at)
        alone = not own.strip(" \n(:,")
        if text[at - 1:at] == ":" and not CONTACT_RE.search(own[-20:]):
            continue
        # "Call Ana Page 912345678": after such a verb, a word with a capital is a surname.
        called = re.search(rf"\s{_CAPITAL}[\w'’-]*\s{_CAPITAL}[\w'’-]*[\s,:]{{1,3}}\Z", own[-60:]) and CONTACT_RE.search(own) and not OFFICE_RE.search(own)
        if after_record_word(own[-80:]) and not called or own_office(whole if alone or not PERSON_LAST_RE.search(own[-60:]) else own):
            continue
        if alone and not apart:  # A number alone in a cell of a table can be a record.
            above = whole.rstrip(" ,").rpartition(", ")[2]
            if not in_cell(at) and re.fullmatch(rf"{_CAPITAL}[\w'’-]+(?:\s{_CAPITAL}[\w'’-]+){{1,4}}", above) and holds_person(above):
                found.append(at)
            continue
        own = whole if alone else own
        last = re.search(rf"(?<![^\W_])({_CAPITAL}[\w'’-]{{0,40}})[\s,;:.()\u2013\u2014-]{{0,6}}\Z", own[-60:])
        if last and not last[1][0].islower() and not NO_NAME_BEFORE_RE.search(last[1]) and (apart or not last[1].isupper() or len(last[1]) > 4 or re.search(rf"(?<![^\W_]){_CAPITAL}{{2,}}\s{re.escape(last[1])}\W*\Z", own[-60:])):
            found.append(at)
            continue
        tail = own.rstrip(" \n(,:\u2013\u2014-")
        words = NAME_WORD_RE.findall(tail[-60:])
        counted = len(words) > 1 and words[-1].lower() in NUMBER_WORDS and words[-2][0].islower()  # "soldier number"
        if CONTACT_RE.search(own) or not counted and re.search(r"[,:()\u2013\u2014-]\s{0,3}\Z", own) and holds_person(own[-80:]):
            found.append(at)
    return found


def home_addresses(text: str) -> list[int]:
    """Give the place of the postal code in each street address of today that does not belong to an archive or office. Old records give no postal code."""
    found = []
    done = 0
    for quick in POSTCODE_QUICK_RE.finditer(text):
        first = quick.start()
        code = next(filter(None, (POSTCODE_RE.match(text, at) for at in (range(first, max(-1, first - 3), -1) if text[first - 1:first].isupper() else (first,)))), None) \
            or (next(filter(None, (LOW_CODE_RE.match(text, at) for at in (first - 1, first - 2) if at >= 0)), None) if text[first - 1:first].islower() else None)
        if not code or code.start() < done:
            continue
        at, done = code.start(), code.end()
        if text[at - 1:at] == "[" or not text[at].isalpha() and (word := WORD_BEFORE_RE.search(text, max(0, at - 20), at)) and not STREET_RE.fullmatch(word[1]):  # "[10001]", "livro 12345"
            continue
        own, whole = words_before(text, at)
        after = text[code.end():code.end() + 80].partition("\0")[0]
        street = STREET_RE.search(whole[-120:]) or STREET_RE.search(after[:60])
        town = re.match(rf",?\s{{1,2}}({_CAPITAL}[^,.;()\n]{{0,40}})", after)
        if not (street or code.re is POSTCODE_RE and (code[1] or code[2] and town)) or after_record_word(own[-80:]) or not text[at].isalpha() and (word := WORD_BEFORE_RE.search(own[-20:])) and not STREET_RE.fullmatch(word[1]):
            continue
        near = f"{whole[-120:]}\0{after[:60] if street else ''}"
        houses = (house for house in HOUSE_RE.finditer(near) if not after_record_word(near[:house.start()]) and not MONTH_IN_DATE_RE.match(near, house.start()))
        if not YEAR_HOUSE_RE.search(near) and not any(street or re.search(rf"{_CAPITAL}[\w'’-]{{0,40}}\s\Z", near[max(0, house.start() - 44):house.start()]) or re.match(rf"\s{_CAPITAL}", near[house.end():house.end() + 2]) for house in houses):
            continue
        rest = "" if after[:1] in {".", ";", "!", "?"} else PIECE_END_RE.split(after)[0]
        office = own_office(f"{whole}, {rest}", town[1] if town else "")
        if not office:
            found.append(at)
    return found


# Words in the place of a first name that name nobody.
NO_FIRST_NAMES = {"unknown", "living", "private", "nn", "infant", "child", "baby", "son", "daughter", "stillborn", "unnamed", "jr", "sr", "jun", "sen", "ii", "iii", "iv"}
SAINTS = {"sw", "sv", "св", "hl", "heiligen", "heilige", "saint", "sainte", "st", "santa", "santo", "sao", "san", "sankt", "swieta", "swietej", "swietego", "святои", "святого", "свята", "святая"}
PERSON_LAST_RE = re.compile(rf"(?<![^\W_]){_CAPITAL}[\w'’-]+[\s,:(]{{1,3}}\Z")
# The endings of a name in Polish, Russian, Ukrainian, Czech and German, without accents.
NAME_ENDINGS = "a e y i u owi em iem ie ow om ami ach а я у ю е и ы і ои еи ею ою ом ем ові еві".split()
LETTER_WORD_RE = re.compile("[^\\W\\d_](?:[^\\W\\d_]|[\u0300-\u036f])*")


def name_forms(name: str) -> set[str]:
    """Give a first name without accents in the forms that a sentence can use: Ewa, Ewy and Marek, Marka."""
    stem = name.rstrip("aeiouyаеиоуыяюі") if name[-1] in "aeiouyаеиоуыяюі" else name
    stems = {stem} if len(stem) > 1 else set()
    if re.search(r"[eе][^aeiouyаеиоуыяюі]\Z", name) and len(name) > 3:
        stems.add(name[:-2] + name[-1])
    forms = {stem + ending for stem in stems for ending in NAME_ENDINGS if len(stem) > 2 or ending not in ("e", "ie", "ow")} - {"any"}
    return forms | {name, *([name + "s"] if name[-1] in "aeiou" else [])}


def living_finder(html_path: Path, tree: Path | None) -> tuple[Callable[[str], list[int]] | None, str]:
    """Give a search for the names of the people whom family_tree.py would hide, from the one GEDCOM file beside the report or from `tree`. The second value says why there is no search."""
    try:
        trees = [tree] if tree else sorted(p for p in html_path.parent.iterdir() if p.suffix.lower() in {".ged", ".gedcom", ".uged"} and p.name[0] != "." and p.is_file())
    except OSError:
        trees = []
    if len(trees) != 1:
        return None, f"the folder of the report holds {len(trees)} GEDCOM files, so nobody looked up the living people of the family. Name the right file with --gedcom" if trees else ""
    from family_tree import BARE, plain, private, read_records  # Few reports have a GEDCOM file beside them.

    try:
        with contextlib.redirect_stderr(io.StringIO()):  # Its note on the character set belongs to the picture.
            records, families = read_records(trees[0])
    except (OSError, ValueError, RecursionError):
        return None, "this script could not read the GEDCOM file, so nobody looked up the living people of the family. Run gedcom_check.py on it, correct the lines that it names, and run this command again"

    def key(word: str) -> str:
        return plain(word).translate(BARE)

    def words(text: str) -> list[str]:
        return [word for word in LETTER_WORD_RE.findall(text) if not word[0].islower() or text.islower() and word not in NAME_PARTICLES]

    people: dict[str, tuple[set[str], set[str], bool]] = {}
    exact: tuple[set[str], set[str]] = set(), set()  # The first names with their accents: those of the dead, and those of the living.
    for ref, person in records.items():
        given, surnames, hidden = set(), set(), private(person)
        for name in person.find("NAME"):
            for node in (name, *(part for part in name.children if part.tag in {"FONE", "ROMN", "TRAN"})):
                first, slash, rest = node.value.partition("/")
                surname, _, last = rest.partition("/")
                first_words, surname_words = words(f"{first} {last}"), words(surname)
                if not slash and len(first_words) > 1:
                    surname_words = [first_words.pop()]
                given.update(first_words)
                surnames.update(map(key, surname_words))
            for part in name.children:
                if part.tag in {"GIVN", "NICK", "_RUFNAME"}:
                    given.update(words(part.value))
                elif part.tag in {"SURN", "_MARNM", "_MARNAME", "_AKA"}:
                    surnames.update(map(key, words(part.value)))
        surnames.update(key(word) for tag in ("_MARNM", "_MARNAME") for value in person.values(tag) for word in words(value))
        given = {word for word in given if len(word) > 1 and key(word) not in NO_FIRST_NAMES | NAME_PARTICLES | PERSON_TITLES}
        exact[hidden].update(unicodedata.normalize("NFC", word).casefold() for word in given)
        people[ref] = {*map(key, given)}, surnames, hidden
    own = {ref: {*surnames} for ref, (_, surnames, _) in people.items()}
    for family in families.values():  # A wife can use the surname of her husband, and a child one of each parent.
        couple = [link.value.strip() for tag in ("HUSB", "WIFE", "PART", "_PARTNER") for link in family.find(tag) if link.value.strip() in own]
        shared = {name for ref in couple for name in own[ref]}
        for ref in (*couple, *(link.value.strip() for link in family.find("CHIL"))):
            if ref in people:
                people[ref][1].update(shared)
    living: dict[str, list[str]] = {}
    dead: dict[str, list[str]] = {}
    for ref, (given, _, hidden) in people.items():
        for form in {form for name in given for form in name_forms(name)}:
            (living if hidden else dead).setdefault(form, []).append(ref)
    known = [{name for given, _, hidden in people.values() if hidden == wanted for name in given} for wanted in (False, True)]
    surnames_of_all = {name for names in own.values() for name in names}

    def unique(word: str) -> bool:
        """Tell whether no dead person bears this first name. Dead Anna Kalnina does not cover living Anna Kalniņa."""
        name, written = key(word), unicodedata.normalize("NFC", word).casefold()
        return written not in exact[False] and (written in exact[True] or name not in known[0] and (name in known[1] or name not in dead))

    @lru_cache(maxsize=None)
    def names_living(run: tuple[str, ...]) -> bool:
        """Tell whether a name of some words fits a living person by a first name and a surname, and no dead person better."""
        keys = [*map(key, run)]

        def fits(ref: str, whole: bool) -> bool:
            given, surnames, _ = people[ref]
            first = [word for word in keys if ref in (living if people[ref][2] else dead).get(word, ())]
            rest = [word for word in keys if word not in first]
            same = [word for word in rest if word in surnames or any(one_name(word, name) for name in surnames)]
            return bool(first) and (len(same) == len(rest) if whole else bool(same))

        found = [ref for ref in dict.fromkeys(ref for word in keys for ref in living.get(word, ())) if fits(ref, False)]
        if not found or any(fits(ref, True) for ref in found):
            return bool(found)
        return not any(fits(ref, True) for ref in dict.fromkeys(ref for word in keys for ref in dead.get(word, ())))

    def find(text: str) -> list[int]:
        places: list[int] = []
        run: list[re.Match[str]] = []

        def end_run() -> None:
            life = LIFE_RE.search(text, run[-1].end(), run[-1].end() + 40)
            if life and re.fullmatch(r"\s?[,(]\s?", text[run[-1].end():life.start()]) and not NO_DEATH_RE.search(life[0]) and not DOUBT_RE.search(life[0]) and int(life[1]) <= int(life[0][-4:]) <= time.localtime().tm_year:
                return  # "Rosa Silva (1870\u20131940)"
            names = [word[0] for word in run if not word[0].islower()]
            lone = [n for n, word in enumerate(run) if key(word[0]) in living and unique(word[0])]
            for n in lone:
                before, after = run[n - 1][0] if n else "", text[run[n].end():run[n].end() + 7]
                earlier = LETTER_WORD_RE.findall(text[max(0, run[n].start() - 12):run[n].start()])[-1:]
                if earlier and key(earlier[0]) in SAINTS or before and key(run[n][0]) in surnames_of_all and key(before) in known[0]:  # "Anna Martin", where Martin is the surname
                    continue
                if re.fullmatch(MONTH_START, run[n][0], re.IGNORECASE) and (re.search(r"[0-9](?:st|nd|rd|th|\.)?\s\Z", text[max(0, run[n].start() - 5):run[n].start()]) or re.match(r"\s(?:1[5-9]|20)[0-9]{2}(?!\s?[\u2013-])", after)):
                    continue
                places.append(run[n].start())
                return
            if len(names) > 1 and any(key(word) in living for word in names) and names_living(tuple(names)):
                places.append(run[0].start())

        edge = 0  # The end of the last word, also of the "de" in "Eva de Melo".
        for word in LETTER_WORD_RE.finditer(text):
            small = word[0][0].islower()
            if small and not run:
                continue
            if run and not re.fullmatch(r"\.?[ \n\u00a0-]{1,3}|, |\.? ?[\"“”„«»'’()]{1,2} ?" if not small else r"\s{1,2}", text[edge:word.start()]) or small and word[0] not in NAME_PARTICLES:
                end_run()
                run = []
            edge = word.end()
            if not small:
                run.append(word)
        if run:
            end_run()
        return places

    return (find if living else None), ""


def contact_lines(parser: ReportInspector) -> list[int]:
    """Give the lines of email addresses, phone numbers and street addresses in the text and of mailto: and tel: links."""
    lines = {*parser.contacts}
    for find, kind in ((named_phones, "typed_phone"), (home_addresses, "typed_address")):
        starts: list[int] = []

        def in_cell(at: int) -> bool:
            number = bisect.bisect_right(starts, at) - 1
            return any(tag in {"td", "th", "li", "dd"} for tag in parser.breaks.get(number, ()))

        def outside_sources(part: str) -> list[int]:
            """Leave out what stands in a source entry after the name of an archive."""
            entries = [(starts[first] if first < len(starts) else len(part), starts[last] if last < len(starts) else len(part)) for first, last in parser.entry_chunks]
            places = []
            for place in find(part) if find is home_addresses else named_phones(part, in_cell):
                index = bisect.bisect_right(entries, (place, len(part) + 1)) - 1
                if index < 0 or place >= entries[index][1] or not OFFICE_RE.search(part, entries[index][0], place):
                    places.append(place)
            return places

        found = {*lines_in_text(parser, outside_sources, starts=starts), *(line for label, line in parser.labels if find(label))}
        setattr(parser, kind, getattr(parser, kind) or bool(found))
        lines |= found
    text = "".join(parser.chunks)
    # The numbers of two table cells are no phone number, so a mark stands between them.
    marked = "".join("|" + chunk if number in parser.breaks else chunk for number, chunk in enumerate(parser.chunks))
    if phones := find_phones(URL_RE.sub(lambda url: " " * len(url[0]), marked)):
        parser.typed_phone = True
        starts, at = [], 0
        for number, chunk in enumerate(parser.chunks):
            starts.append(at)
            at += len(chunk) + (number in parser.breaks)
        current, seen, line = -1, 0, 0
        for place in sorted(phones):
            index = bisect.bisect_right(starts, place) - 1
            if index != current:
                current, seen, line = index, starts[index], parser.chunk_lines[index]
            line += marked.count("\n", seen, place)
            seen = place
            lines.add(line)
    if "@" in text or "at" in text and re.search(r"[\[(]\s?at\s?[\])]", text, re.IGNORECASE):
        lines.update(lines_in_text(parser, lambda part: [m.start() for m in WRITTEN_AT_RE.finditer(part)]))
    if "@" in text:
        def find(part: str) -> list[int]:
            return [m.start() + m[0].index("@") for m in EMAIL_RE.finditer(URL_RE.sub(lambda url: " " * len(url[0]), part))] if "@" in part else []

        starts, at = [], 0
        places = set()
        for chunk in parser.chunks:
            starts.append(at)
            places.update(at + place for place in find(chunk))
            at += len(chunk)
        # Bold text can split an address, and two table cells can join in the whole text.
        current, seen, line = -1, 0, 0
        for place in sorted(places | {*find(text)}):
            index = bisect.bisect_right(starts, place) - 1
            if index != current:
                current, seen, line = index, starts[index], parser.chunk_lines[index]
            line += text.count("\n", seen, place)
            seen = place
            lines.add(line)
    return sorted(lines)


def identity_places(text: str) -> list[int]:
    """Give the place where each identity number or DNA kit number ends."""
    low = text.lower()
    plain_text = URL_RE.sub(lambda url: " " * len(url[0]), text)
    signs = any(part in text for part in ("NIF", "CPF", "NIP", "NISS", "C.P.F", "N.I.F", "BI", "B.I.")) or any(part in low for part in ("cidad", "identidade", "contribuinte", "utente"))
    more = [m.end() - 1 for m in MORE_IDENTITY_RE.finditer(plain_text)] if signs or MORE_IDENTITY_QUICK_RE.search(text) else []
    parts: list[list[int]] = [[0, len(text)]] if "codice" in low else []
    for number in LONG_NUMBER_RE.finditer(text) if not parts else ():
        start, end = number.span()
        words = text[max(0, start - 70):start]
        if "DNI" in words or any(part in words.lower() for part in IDENTITY_PARTS):  # Only the text beside such a number needs the slow search.
            if parts and start - 150 <= parts[-1][1]:
                parts[-1][1] = end + 60
            else:
                parts.append([max(0, start - 150), end + 60])
    return more + [m.end() - 1 for part in parts for m in IDENTITY_RE.finditer(plain_text, *part) if not DATE_END_RE.search(m[0])]


def without_private(text: str, before: str = "") -> str:
    """Hide an address, a number or a folder of a person in the text that a message quotes. `before` is the text that stands in front of it."""
    text = URL_RE.sub(lambda url: "[address]" if holds_login(url[0]) else url[0], text)
    text = SHOWN_PATH_RE.sub("[path]", EMAIL_RE.sub("[address]", text))

    def own_part(m: re.Match) -> str:
        for stop in NUMBER_STOP_RE.finditer(m.string, m.start(), m.end() + 12):
            if stop.start() < m.end() and sum(map(str.isdigit, m.string[m.start():stop.start()])) > 7:
                return m.string[m.start():stop.start()]
        return m[0]

    shift = 0 if ASTRAL_RE.search(text) else LABEL_SHIFT  # Such a sign has no place above the others.

    def number(m: re.Match) -> str:  # The line ends stay, so that a later message names the correct line.
        alone = own_part(m)
        found = NUMBER_END_RE.search(alone)
        label = alone[:found.start()] if found else ""
        if found and found[0][0].isalnum():  # Letters that touch the digits belong to the number: N0123456 and X-123456.
            label = TOUCHING_RE.sub("", label)
        if ")" not in alone[len(label):] and alone[len(label):].startswith("("):
            label += "("
        # The label stands in other signs until the end, so that no later pattern reads it again. A short word goes with its number.
        label = "".join(chr(ord(sign) + shift) for sign in label.replace("\n", " ")) if SHOWN_LABEL_RE.search(label) else ""
        return label + "[number]" + "\n" * alone.count("\n") + m[0][len(alone):]

    def cut(m: re.Match) -> str:  # The patterns stop at 15 digits or before, which can be in the middle of a second number. ESCAPED marks that place.
        count = sum(map(str.isdigit, m[0]))
        return number(m) + ESCAPED * (own_part(m) == m[0]) * (count > 14 or count > 11 and bool(MORE_DIGITS_RE.match(m.string, m.end())))

    if LONG_NUMBER_RE.search(text) or SIX_DIGITS_RE.search(text) or "codice" in text.lower():
        text = MORE_IDENTITY_RE.sub(number, IDENTITY_RE.sub(lambda m: m[0] if DATE_END_RE.search(m[0]) else cut(m), text))
        for pattern in (None, PHONE_RE, PHONE_AFTER_WORDS_RE, MORE_PHONES_RE):
            text = pattern.sub(cut, text) if pattern else text
            if ESCAPED in text:  # Before the next pattern, which could take the sign into its label.
                text = re.sub(ESCAPED + r"(?:[\s().\-\u2013\u2011/]{0,3}[0-9]){0,14}", lambda m: "\n" * m[0].count("\n"), text)
        if AMERICAN_QUICK_RE.search(text):
            text = AMERICAN_PHONE_RE.sub(lambda m: m[0] if after_record_word((before + m.string[max(0, m.start() - 80):m.start()])[-80:]) else number(m), text)
        if "[number]" in text:
            text = NUMBER_LIST_RE.sub(lambda m: NEXT_NUMBER_RE.sub(number, m[0]), text)
            text = HIDDEN_LABEL_RE.sub(lambda m: "".join(chr(ord(sign) - shift) for sign in m[0]), text)
    return text


def identity_lines(parser: ReportInspector) -> list[int]:
    """Give the lines of identity numbers and DNA kit numbers in the text and in the attributes that a reader can see."""
    lines = {*parser.identities}
    text = "".join(parser.chunks)
    low = text.lower()
    if "DNI" not in text and "codice" not in low and not any(part in low for part in IDENTITY_PARTS) and not MORE_IDENTITY_RE.search(text):
        return sorted(lines)
    starts, at, parts = [], 0, []
    for number, chunk in enumerate(parser.chunks):
        starts.append(at)
        # A mark keeps the numbers of two cells apart. The space between two tags must not part a label from its number.
        parts.append(("|" if number in parser.breaks else "") + (chunk if chunk.strip() else chunk[:1]))
        at += len(parts[-1])
    text = "".join(parts)
    if places := identity_places(text):
        ends = [m.start() for m in re.finditer("\n", text)]
        for place in places:
            index = bisect.bisect_right(starts, place) - 1
            lines.add(parser.chunk_lines[index] + bisect.bisect_left(ends, place) - bisect.bisect_left(ends, starts[index]))
    return sorted(lines)


def home_path_lines(parser: ReportInspector) -> list[int]:
    """Give the lines of home folder paths in the text and in the attributes that a reader can see."""
    lines = {*parser.home_paths}
    text = "".join(parser.chunks)
    if re.search(r"/home/|[\\/](?:users|documents and settings)[\\/]", text, re.IGNORECASE):
        found = [m.start() for m in HOME_PATH_RE.finditer(URL_RE.sub(lambda url: " " * len(url[0]), text))]
        starts, at = [], 0
        for chunk in parser.chunks:
            starts.append(at)
            at += len(chunk)
        ends = [m.start() for m in re.finditer("\n", text)] if found else []
        for place in found:
            index = bisect.bisect_right(starts, place) - 1
            lines.add(parser.chunk_lines[index] + bisect.bisect_left(ends, place) - bisect.bisect_left(ends, starts[index]))
    return sorted(lines)


def on_lines(lines: list[int]) -> str:
    lines = list(dict.fromkeys(lines))
    more = f" and {len(lines) - 10} more" if len(lines) > 10 else ""
    return f"on line{'s' if len(lines) > 1 else ''} {', '.join(map(str, lines[:10]))}{more}"


def all_lines(lines: list[int]) -> str:
    return f"on line{'s' if len(lines) > 1 else ''} {', '.join(map(str, lines))}"


def case_copy(name: str) -> bool:
    """Recognize a register or another working file under the name of a copy, an export or a backup."""
    name = name.lower()
    plain = BACKUP_RE.sub("", name)
    ending = plain.rpartition(".")[2]
    return any((ending in endings or plain != name and pattern.search(ending)) and pattern.search(plain) for pattern, endings in CASE_COPIES)


def in_own_vault(path: Path, html_path: Path) -> bool:
    """Tell whether the report lies in a private folder of the case that holds this file too."""
    home = html_path.parent
    if not PRIVATE_FOLDERS & {part.lower() for part in home.parts}:
        return False
    try:
        file = os.path.realpath(path).lower()
    except (OSError, ValueError):
        return False
    start = os.path.realpath(home).lower()
    # The report, a page beside it and any PDF, often a scan, can go to the reader.
    if path.suffix.lower() == ".pdf" or (start + os.sep).startswith(file + os.sep) or file.startswith(start + os.sep) and path.suffix.lower() in {".html", ".htm"}:
        return False
    for folder in (home, *home.parents):
        if (folder / "person-register.csv").is_file():  # A whole case can lie in a folder with the name Vault.
            return False
        if folder.name.lower() in PRIVATE_FOLDERS and file.startswith(os.path.realpath(folder).lower() + os.sep):
            return True
    return False


def interview_file(path: Path, html_path: Path) -> bool:
    """Recognize a recording, or a file with "interview" in its name or folder."""
    parts = [path.name]
    with contextlib.suppress(ValueError):
        parts = os.path.relpath(path, html_path.parent).split(os.sep)
    return path.suffix.lower() in RECORDING_SUFFIXES or any(map(INTERVIEW_RE.search, parts))


def private_file(path: Path, html_path: Path) -> bool:
    """Recognize a working file of the case. A scan in a case folder may belong to the report."""
    if path.name.lower() in CASE_FILES or PRIVATE_NAME_RE.fullmatch(path.name) or case_copy(path.name):
        return True
    if DNA_SUFFIX_RE.search(path.name) and DNA_NAME_RE.search(path.name):
        return True
    parts: list[str] = []
    with contextlib.suppress(ValueError):  # Windows gives no relative path to another drive.
        parts = os.path.relpath(path, html_path.parent).lower().split(os.sep)
    if parts[-2:] == ["photos", "readme.md"]:  # The photo list can name living people.
        return True
    suffix = path.suffix.lower()
    return suffix not in IMAGE_SUFFIXES and (bool(PRIVATE_FOLDERS & {*parts}) or in_own_vault(path, html_path)) or suffix == ".json" and any(
        a == "sources" and b in IMPORT_FOLDERS for a, b in zip(parts, parts[1:]))


def full_report(path: Path, html_path: Path) -> bool:
    """Recognize the report that a family copy such as report-family.html came from, and its PDF, Markdown, text or word processor version, in the folder of the copy."""
    if path.suffix.lower() not in {".html", ".htm", ".pdf", ".md", ".docx", ".doc", ".odt", ".rtf", ".txt"} or not html_path.stem.lower().endswith("-family"):
        return False
    name, stem = (unicodedata.normalize("NFC", p.stem).casefold() for p in (path, html_path))
    stems = {"final-report"} if path.suffix.lower() == ".md" else set()  # The name of the Markdown report in a case folder.
    while stem.endswith("-family"):  # A copy of a copy has two originals.
        stem = stem[:-len("-family")]
        stems.add(stem)
    with contextlib.suppress(OSError, ValueError):
        return name in stems and os.path.realpath(path.parent) == os.path.realpath(html_path.parent)
    return False


def percent_name(folder: Path, address: str) -> str:
    """Suggest the address of an existing file whose name holds # or ?."""
    if not re.search("[#?]", address):
        return ""
    for name in (address, unquote(address)):
        if os.path.isfile(folder / name):
            written = re.sub(r"[^\w./-]", lambda mark: quote(mark[0]), name)
            return f". The file exists. In a link, # and ? end a file name, so write {written}"
    return ""


def one_computer(item: str, line: int) -> str:
    return f"the {item} on line {line} may work on this computer only. Keep the file beside the report and use a relative path"


def close_comments(source: str) -> tuple[str, str]:
    """Write each comment so that all Python versions end it where a browser does. Name a comment or <style> without an end."""
    parts, copied, at = [], 0, 0
    if "<!--" not in source and "<style" not in source.lower():
        return source, ""
    while start := TAG_START_RE.search(source, at):
        at = start.end()
        if start[0] == "<!--":
            early = re.compile("-?>").match(source, at)
            end = early or re.compile("--!?>").search(source, at)
            data = "" if early else source[at:end.start() if end else len(source)]
            parts += source[copied:start.start()], "<!--", data.replace(">", " "), "-->"
            copied = at = end.end() if end else len(source)
            if not end:
                line = source.count("\n", 0, start.start()) + 1
                return "".join(parts), f"the comment on line {line} has no end, so a browser hides the rest of the report. Add --> where the comment ends"
            continue
        while mark := TAG_END_RE.search(source, at):  # A quoted value can hold > and <!--.
            at = mark.end()
            if not mark[1]:
                break
            at = source.find(mark[1], at) + 1
            if not at:
                break
        if not mark or not at:
            break
        name = (start[1] or "").lower()
        if name in RAW_TEXT_TAGS and start[0][1] != "/":
            end = re.compile(rf"</{name}(?=[\s/>])", re.IGNORECASE).search(source, at)
            if not end:
                line = source.count("\n", 0, start.start()) + 1
                found = f"the <style> on line {line} has no end, so a browser hides the rest of the report. Add </style> after the last rule"
                return "".join(parts) + source[copied:], found if name == "style" else ""
            at = end.start()
    return "".join(parts) + source[copied:], ""


def inspect_html(
    source: str, html_path: Path, out_path: Path | None = None, notes: list[str] | None = None,
    places: list[str] | None = None, travel: list[str] | None = None, for_family: bool | None = False, tree: Path | None = None,
) -> tuple[list[str], list[str]]:
    """Return the problems and the missing files.

    Add review notes to the list `notes`, and each missing file with its line to `places`.
    With `places`, the problems with evidence grades name their lines too.
    Add the local files that the report needs to `travel`.
    With `for_family`, put each recent birth, age and present life without a death into one note, and note named speakers
    and the living people of the GEDCOM file `tree`, or of the only one beside the report. None leaves the births out.
    """
    notes = [] if notes is None else notes
    with_lines = places is not None
    places = [] if places is None else places
    travel = [] if travel is None else travel
    parser = ReportInspector()
    parser.for_family = for_family is not False
    source, unclosed = close_comments(source)
    parser.feed(source)
    parser.close()
    parser.check_links()
    prompts, escaped = prompt_lines(parser), parser.escaped
    quoted: dict[str, list[int]] = {}
    for prompt, line in parser.quoted_prompts:
        quoted.setdefault(prompt, []).append(line)
    if prompts and ESCAPED_LT_RE.search(source):
        marked, found = escaped_text(source)
        prompts, escaped = prompt_lines(marked), escaped + found
    problems = [unclosed] * bool(unclosed) + [
        f"{text} ({parser.problem_lines[n]})" if with_lines and n in parser.problem_lines else text for n, text in enumerate(parser.problems)]
    notes += parser.notes
    for prompt, lines in quoted.items():
        notes.append(f"review {without_private(prompt)} {on_lines(lines)}: it looks like a prompt of the template, but it stands in a quotation. Leave it if the source has these words, or fill it in")
    if escaped:
        judge_escaped(escaped, problems, notes)
    if parser.comments:
        count, first = len(parser.comments), parser.comments[0]
        remain = f"{count} HTML comments remain, the first on line {first}" if count > 1 else f"1 HTML comment remains, on line {first}"
        notes.append(f"{remain}. A reader can see comments in the HTML file. Remove private or working notes before you share it")
    for line, count in Counter(parser.login_links).items():
        what = f"the {count} links on line {line}: their addresses" if count > 1 else f"the link on line {line}: its address"
        advice = ("A share link opens the folder or file for each person who has the address. Check who can open it, or link the page of the archive"
                  if line in parser.share_lines else "" if line in parser.chat_lines else "Use a permanent link without it")
        if line in parser.chat_lines:
            advice += (". " if advice else "") + ("A shared AI chat or notebook can show names of living people, and it is no source. "
                                                  "Remove the link and cite the record that you saw")
        notes.append(f"review {what} may hold a login or key, which each reader could use. {advice}")
    # A fragment without <html>, <head>, <body> or <title> is no report to share yet.
    if parser.whole_page and (contacts := contact_lines(parser)):
        kinds = ["email address", *["phone number"] * parser.typed_phone, *["street address"] * parser.typed_address]
        what = f"{', '.join(kinds)} or phone link"
        notes.append(f"review the {what} {all_lines(contacts) if for_family else on_lines(contacts)}: each reader of the report can see and use it. "
                     "Remove the contact details of a living person before you share the report")
    if numbers := identity_lines(parser):
        notes.append(f"review the identity number or DNA kit number {on_lines(numbers)}: each reader of the report can see and use it. "
                     "Remove the number before you share the report")
    if paths := home_path_lines(parser):
        notes.append(f"review the text {on_lines(paths)}: it holds the path of a home folder, which shows a user name and helps no reader. "
                     "Write the file name or the archive reference instead")
    if marks := working_marks(parser):
        names = list(dict.fromkeys(name for name, _ in marks))
        notes.append(f"review the working mark{'s' if len(names) > 1 else ''} {', '.join(names)} {on_lines([line for _, line in marks])}: "
                     "finish the open work, or remove the mark before you share the report")
    if marks := markdown_marks(parser):
        notes.append(f"review the Markdown marks {' and '.join(f'{name} {on_lines(lines)}' for name, lines in marks)}: a browser shows them as typed text, "
                     'so words are not bold and links do not open. Write <b>...</b> and <a href="...">...</a>. Leave marks that belong to the source')
    if any("\u2020" in chunk or "turn" in chunk or "cite" in chunk for chunk in parser.chunks) and (
            marks := lines_in_text(parser, lambda text: [m.start() for m in AI_MARK_RE.finditer(text)], quotes=False)):
        notes.append(f"review the citation mark{'s' if len(marks) > 1 else ''} {on_lines(marks)}: an AI chat left {'them' if len(marks) > 1 else 'it'}, and a reader cannot open "
                     f"{'them' if len(marks) > 1 else 'it'}. Put the source that you saw there, or remove the statement")
    if lives := [line for line in lines_in_text(parser, backward_lives, quotes=False) if line not in {odd for odd, _ in parser.odd_years}]:
        notes.append(f"review the life years in brackets {on_lines(lives)}: the second year is before the first one. "
                     "Compare them with the source. If the source has them so, write [sic] after the bracket")
    if not for_family and (lives := life_conflicts(parser)):
        more = f"; and {len(lives) - 10} more" if len(lives) > 10 else ""
        notes.append(f"review {'; '.join(lives[:10])}{more}. The report gives one person two years. Compare them with the source and correct the wrong one. Leave them if they belong to two people")
    if for_family:
        def told(find: Callable[[str], list[int]]) -> set[int]:
            return {*(line for label, line in parser.labels if find(label)), *lines_in_text(parser, find)}

        starts: list[int] = []
        ages = {*(line for label, line in parser.labels if age_places(label)), *lines_in_text(parser, lambda text: age_places(text, body_start(parser, starts)), starts=starts)}
        present = told(present_places) - ages
        years = {*parser.recent_years, *birth_year_lines(parser),
                 *(line for label, line in parser.labels if birth_places(short_births(label)) or birth_year_places(short_births(label)))}
        if lines := sorted(years | ages | present):  # All of them, because nothing else names the lines.
            notes.append(f"review the birth year{'s' if len(lines) > 1 else ''}{', age or present life' if present else ' or age' if ages else ''} {all_lines(lines)}: "
                         "no death stands beside it, so the person may be living. "
                         f"Before you send the copy, remove {'the detail' if present else 'the year or the age' if ages else 'the year'} or ask the person. If the person is dead, add the death")
        if speakers := sorted(told(speaker_places)):
            notes.append(f"review the name {all_lines(speakers)}: somebody told or sent something in the last {SPEAKER_YEARS} years, and the speaker may be living. "
                         "Before you send the copy, write Informant 1 or the kinship, or ask for consent")
        living, unread = living_finder(html_path, tree)
        if living and (named := sorted(told(living))):
            notes.append(f"review the name {all_lines(named)}: it fits a person in the GEDCOM file who may be living. "
                         "Before you send the copy, write the kinship, such as a granddaughter, or ask the person. If the person is dead, add the death to the GEDCOM file")
        if unread:
            notes.append(unread)
    elif for_family is False and (births := sorted({*parser.recent_births, *lines_in_text(parser, birth_places), *birth_year_lines(parser, dates_only=True)} - {*parser.recent_years})):
        notes.append(f"review the full birth date{'s' if len(births) > 1 else ''} {on_lines(births)}: the birth lies in the last {LONG_LIFE} years and no death stands beside it, "
                     "so the person may be living. Before you share the report, remove the date or ask the person. If the person is dead, add the death")
    if damaged := damaged_lines(parser):
        notes.append(f"review the letters {on_lines(damaged)}: they look damaged, as when a program reads \u00f3 as \u00c3\u00b3 or puts \ufffd for a letter. "
                     "Compare them with the source and write them again")
    parser.end_hidden()
    if parser.hidden:
        notes.append(f"review the hidden content {on_lines(parser.hidden)}: the page does not show it, but each person who gets the "
                     "HTML file can read it. Remove private text before you share the file")
    if parser.whole_page and not source.startswith("\ufeff") and len(source) - len(source.encode("ascii", "ignore")) > parser.comment_letters:
        if not parser.charset:
            notes.append("the report does not declare its character encoding, so a browser may show letters such as \u00f3 or \u0436 "
                         'incorrectly. Add <meta charset="utf-8"> after <head>')
        elif parser.charset[0].lower() not in UTF8_NAMES:
            notes.append(f"line {parser.charset[1]} declares the encoding {parser.charset[0][:40]!r}, but the file is UTF-8, so a browser may show "
                         'broken letters. Write <meta charset="utf-8">')
    if prompts:
        kinds = "<...> or [...]" if any(prompt[0] == "[" for prompt in prompts) else "<...>"
        problems.append(f"unfilled {kinds} placeholder in text: " + ", ".join(
            f"{without_private(prompt)} on line{'s' if len(lines) > 1 else ''} {', '.join(map(str, lines[:10]))}"
            for prompt, lines in sorted(prompts.items())[:10]
        ))
    if not parser.has_elements or not (parser.has_text or parser.images):
        problems.append("no HTML content was found. Check that the file is the finished HTML report, not an empty or Markdown file")

    missing: list[str] = []
    outside: dict[str, list[int]] = {}

    def needs(name: str, line: int) -> None:
        travel.append(name)
        if os.path.normpath(name).split(os.sep)[0] == "..":
            outside.setdefault(os.path.normpath(name), []).append(line)

    shown_bad: set[str] = set()
    photos: dict[str, tuple[Path, list[int]]] = {}
    embedded: list[int] = []
    embedded_names: list[int] = []
    for src, line in parser.images:
        if not src or "<" in src:
            missing.append(src or "<empty src>")
            places.append(f"{missing[-1]} (image on line {line})")
            continue
        try:
            target = urlsplit(src)
        except ValueError:
            problems.append(f"malformed image path on line {line}: {src}")
            continue
        if target.scheme.lower() == "data" and src.lower().startswith("data:image/"):
            if photo_place(embedded_photo(src)):
                embedded.append(line)
            if photo_names(embedded_photo(src)):
                embedded_names.append(line)
            continue
        if target.scheme.lower() not in {"", "file"} or target.netloc not in {"", "localhost"}:
            problems.append(f"image on line {line} must be a local file or data:image URI: {src}")
            continue
        if target.path.startswith(("/", "\\")):
            notes.append(one_computer(f"image {src}", line))
        img_path = local_path(html_path, target)
        if not img_path.is_file():
            missing.append(src)
            places.append(f"{src} (image on line {line}{'' if target.scheme else percent_name(html_path.parent, src)})")
        else:
            needs(unquote(target.path), line)
            photos.setdefault(os.path.normpath(unquote(target.path)), (img_path, []))[1].append(line)
            if problem := image_problem(img_path):
                problems.append(f"image {src} on line {line} {problem}")
                shown_bad.add(os.path.normpath(img_path))
    private: dict[str, list[int]] = {}
    full: dict[str, list[int]] = {}
    folders: dict[str, list[int]] = {}
    scans: dict[str, tuple[Path, list[int]]] = {}
    linked: dict[str, tuple[Path, list[int]]] = {}
    for src, line in parser.style_files:
        with contextlib.suppress(ValueError, OSError):
            target = urlsplit(src)
            path = local_path(html_path, target)
            if target.path and target.scheme.lower() in {"", "file"} and target.netloc in {"", "localhost"} and path.is_file() and not private_file(path, html_path):
                needs(unquote(target.path), line)
                photos.setdefault(os.path.normpath(unquote(target.path)), (path, []))[1].append(line)
                linked.setdefault(unquote(target.path), (path, []))[1].append(line)
    for href, line in parser.file_links:
        target = urlsplit(href)
        path = local_path(html_path, target)
        is_full = full_report(path, html_path)
        in_case = is_full or private_file(path, html_path)
        if in_case:
            (full if is_full else private).setdefault(unquote(target.path), []).append(line)
        if target.path.startswith(("/", "\\")):
            notes.append(one_computer(f"link {href}", line))
        # The report may link to its own PDF before the first export.
        own_pdf = os.path.abspath(path) == os.path.abspath(out_path or html_path.with_suffix(".pdf"))
        if not own_pdf and not os.path.exists(path):
            web = WEB_ADDRESS_RE.match(href) and not (html_path.parent / unquote(target.path).split("/")[0]).is_dir()
            advice = ". If this is a web page, add https:// at the start" if web else "" if target.scheme else percent_name(html_path.parent, href)
            missing.append(f"{href} (link on line {line}{advice})")
            places.append(missing[-1])
        elif os.path.isfile(path) and not in_case and path.resolve() != html_path.resolve():
            needs(unquote(target.path), line)
            if own_pdf:  # The next export replaces this file.
                continue
            photos.setdefault(os.path.normpath(unquote(target.path)), (path, []))[1].append(line)
            if path.suffix.lower() in IMAGE_SUFFIXES and os.path.normpath(path) not in shown_bad:
                scans.setdefault(unquote(target.path), (path, []))[1].append(line)
            linked.setdefault(unquote(target.path), (path, []))[1].append(line)
        # A link to a folder that holds the report itself leads the reader back, not to a set of scans.
        elif os.path.isdir(path) and not in_case and not html_path.resolve().is_relative_to(path.resolve()):
            folders.setdefault(unquote(target.path), []).append(line)
    located = [f"{without_private(name)} {on_lines(lines)}" for name, (path, lines) in photos.items() if photo_place(path)]
    if embedded:
        located.append(f"the embedded image{'s' if len(set(embedded)) > 1 else ''} {on_lines(embedded)}")
    if located:
        many = len(located) > 1
        more = f" and {len(located) - 10} more" if len(located) > 10 else ""
        notes.append(f"review the photo{'s' if many else ''} {', '.join(located[:10])}{more}: {'each' if many else 'the'} file holds the GPS position of the place where someone took it, "
                     "such as a home, and each person who gets the file can read it. Remove the position from a copy, use the copy in the report, and keep the original in your case files")
    named = [f"{without_private(name)} {on_lines(lines)}" for name, (path, lines) in photos.items() if photo_names(path)]
    if embedded_names:
        named.append(f"the embedded image{'s' if len(set(embedded_names)) > 1 else ''} {on_lines(embedded_names)}")
    if named:
        many = len(named) > 1
        more = f" and {len(named) - 10} more" if len(named) > 10 else ""
        notes.append(f"review the photo{'s' if many else ''} {', '.join(named[:10])}{more}: {'each' if many else 'the'} file holds names of people in the picture, as a photo program "
                     "stores them, and each person who gets the file can read them. If one of them may be living, remove the names from a copy, use the copy in the report, and keep the original in your case files")
    for name, (path, lines) in scans.items():
        problem = image_problem(path)
        # A reader can download a TIFF, JPEG 2000 or HEIC file and open it in another program. One byte is a stand-in, not an error message.
        if problem and not re.match("is (?:TIFF|JPEG 2000|HEIC|PDF),", problem) and not (problem.startswith("holds no") and path.stat().st_size < 2):
            notes.append(f"review the link to {name} {on_lines(lines)}: the file {problem}")
    for name, (path, lines) in linked.items():
        if path.suffix.lower() in DOCUMENT_SUFFIXES and (problem := document_problem(path)):
            notes.append(f"review the link to {name} {on_lines(lines)}: the file {problem}")
        if interview_file(path, html_path):
            notes.append(f"review the link to {name} {on_lines(lines)}: it may hold an interview or a recording of a living person. Consent to record "
                         "covers your private notes only. Check that you have the consent to publish, or remove the link and do not send the file")
    for name, lines in folders.items():
        notes.append(f"the link to {name} {on_lines(lines)} opens a folder, which is not in the list of files to send. Link each scan that the "
                     "reader needs, or check what the folder holds and send it too. On a web server such a link may show nothing")
    for name, lines in outside.items():
        notes.append(f"the file {name} {on_lines(lines)} is outside the report folder, so a reader who gets that folder does not see it. "
                     "Copy the file beside the report and use the new path")
    for name, lines in private.items():
        notes.append(f"review the link to {'a case file' if re.search('[0-9]{9}', name) else name} {on_lines(lines)}: "
                     "this case file can hold living people whom the report leaves out. You can keep the link in your own copy. "
                     "Before you share the report, remove the link and do not send the file")
    if full:
        many = len(full) > 1
        notes.append(f"review the link{'s' if many else ''} to {', '.join(f'{without_private(name)} {on_lines(lines)}' for name, lines in full.items())}: "
                     f"{'these files look' if many else 'this file looks'} like the full report behind this family copy, with the private details. "
                     f"Remove the link{'s' if many else ''} and do not send the file{'s' if many else ''}")
    travel[:] = dict.fromkeys(os.path.normpath(name) for name in travel)
    return problems, missing


def check_html(
    html_path: Path, out_path: Path | None = None, notes: list[str] | None = None, places: list[str] | None = None,
    travel: list[str] | None = None, for_family: bool | None = False, tree: Path | None = None,
) -> tuple[list[str], list[str]]:
    return inspect_html(html_path.read_text(encoding="utf-8"), html_path, out_path, notes, places, travel, for_family, tree)


def wrong_encoding(html_path: Path) -> str:
    """Say where a report stops being UTF-8 text. UTF-16 text without a mark can look valid, but it starts with a zero byte in each pair."""
    raw = html_path.read_bytes()
    zero = raw[:2].find(b"\0")
    try:
        raw.decode("utf-8")
        if zero < 0:
            return ""
        at = zero
    except UnicodeDecodeError as exc:
        at = exc.start if zero < 0 else zero
    if zero >= 0 or raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        where, reason = "", "It looks like UTF-16"
    else:
        line = raw.count(b"\n", 0, at) + 1
        where = f", on line {line}"
        declared = CHARSET_RE.search(raw[:4096].decode("ascii", "replace"))
        if declared and declared[1].lower() not in UTF8_NAMES and len(declared[1]) <= 20:
            reason = f"It declares the encoding {declared[1]}"
        else:
            reason = "It may use an older encoding, such as Windows-1251 for Russian or Windows-1250 for Polish, or be damaged at this place"
    return (f"{html_path.name} is not UTF-8 text at byte {at + 1}{where}. {reason}. Open it in a text editor with the right encoding, "
            "check the letters, save it as UTF-8 and run this command again")


def total_size(html_path: Path, travel: list[str]) -> str:
    """Give the size of the report with its files. Files below 1 MB fit any email. A large total names the largest file."""
    sizes: dict[str, tuple[int, str]] = {}
    for name in (html_path.name, *travel):
        with contextlib.suppress(OSError):  # Two addresses can lead to one file.
            sizes.setdefault(os.path.realpath(html_path.parent / name), (os.path.getsize(html_path.parent / name), name))
    total = sum(size for size, _ in sizes.values())
    if total < MEGABYTE:
        return ""
    if not travel:
        large = " Some mail services refuse so much. Use smaller copies of the embedded images, or send a link to the report." if total > 20 * MEGABYTE else ""
        return f"Size of the report: {total / MEGABYTE:.1f} MB.{large}"
    size, name = max(sizes.values(), key=lambda entry: entry[0])
    large = (f" The largest file is {name} ({size / MEGABYTE:.1f} MB). Some mail services refuse so much. Make a smaller copy of it, or send the files in parts."
             if total > 20 * MEGABYTE else "")
    return f"Total with the report: {total / MEGABYTE:.1f} MB.{large}"


def old_file(html_path: Path, made_path: Path, moment: float = 2) -> str:
    """Say that the PDF or the family copy is older than the report. Files that one program copied can differ by a `moment`."""
    try:
        made, changed = made_path.stat().st_mtime, html_path.stat().st_mtime
    except OSError:
        return ""
    if changed - made <= moment or not made_path.is_file():
        return ""
    dates = [time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) for t in (made, changed)]
    paths = (Path(__file__).resolve(), html_path, made_path)
    script, source, target = (f'"{p}"' if os.name == "nt" else shlex.quote(str(p)) for p in paths)
    older = f"{made_path.name} ({dates[0]}) is older than {html_path.name} ({dates[1]}), so it "
    if made_path.suffix == ".html":
        pdf = made_path.with_suffix(".pdf")
        return f"{older}may lack your last correction. Before you send it{f' or {pdf.name}' if pdf.is_file() else ''}, make the copy again: `python3 {script} --html {source} --family-copy`"
    return (f"{older}can show old text and grades. "
            f"Before you share it, export it again: `python3 {script} --html {source} --out {target}`")


def find_chrome(explicit: str | None) -> str | None:
    for candidate in (explicit, os.environ.get("CHROME_PATH")):
        if candidate and Path(candidate).exists():
            return candidate
    for name in CHROME_NAMES:
        found = shutil.which(name)
        if found:
            return found
    for path in CHROME_PATHS:
        if Path(path).exists():
            return path
    return None


def count_pages(pdf_path: Path) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", pdf_path.read_bytes()))


def made_here(pdf_path: Path) -> bool:
    """Recognize the PDF of a headless browser. A PDF saved by hand in Chrome has another creator."""
    data = pdf_path.read_bytes()
    return not data or b"Skia/PDF" in data and re.search(rb"/Creator\s*\((?:[^()\\]|\\.|\([^()]*\)){0,300}?Headless|/Creator\s*\(Chromium\)", data) is not None


def open_details(source: str) -> str:
    """Open each <details>. A shared name lets only one stay open, so rename that attribute."""
    source = re.sub(r"(<details)(?=[\s/>])", r"\1 open", source, flags=re.IGNORECASE)
    return re.sub(r"(<details\s[^<>]*?\s)(name\s*=)", r"\1data-\2", source, flags=re.IGNORECASE)


class LocalLinks(html.parser.HTMLParser):
    """Find each <a> or <area> with a local address, and write its tag again without href."""

    def __init__(self, source: str) -> None:
        super().__init__(convert_charrefs=True)
        self.starts = [0, *(m.end() for m in re.finditer("\n", source))]
        self.found: list[tuple[int, int, str]] = []
        self.count = 0
        self.pictures: set[tuple[int, int]] = set()  # The links around the same picture.
        self.open: list | None = None  # The place and file of an open link, whether it holds its picture, and whether it holds more.
        self.feed(source)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self.end_link()
        elif tag == "img" and self.open:
            self.open[2 if shown_file(dict(attrs).get("src") or "") == self.open[1] else 3] = True
        href = re.sub(r"[\x00-\x20\x7f]", "", dict(attrs).get("href") or "")
        if tag not in {"a", "area"} or "href" not in dict(attrs) or re.match(r"https?:|mailto:|#.", href, re.IGNORECASE):
            return
        line, column = self.getpos()
        start = self.starts[line - 1] + column
        rest = "".join(f" {k}" if v is None else f' {k}="{html.escape(v)}"' for k, v in attrs if k != "href")
        self.found.append((start, start + len(self.get_starttag_text() or ""), f"<{tag}{rest}>"))
        self.count += href not in {"", "#"}
        if tag == "a" and (name := shown_file(dict(attrs)["href"] or "")):
            self.open = [(line, column), name, False, False]

    def handle_data(self, data: str) -> None:
        if self.open and data.strip():
            self.open[3] = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "a":
            self.end_link()

    def end_link(self) -> None:
        if self.open and self.open[2]:
            self.pictures.add(self.open[0])
            self.count -= not self.open[3]  # The reader has the whole picture, so nothing is lost.
        self.open = None


def shown_file(address: str) -> str:
    """Give the file that a local address names."""
    try:
        target = urlsplit(address.strip())
    except ValueError:
        return ""
    return os.path.normpath(unquote(target.path)) if target.path and target.scheme.lower() in {"", "file"} else ""


def drop_local_links(source: str) -> tuple[str, int]:
    """Remove the address of local file links, because a PDF stores the full folder path. Keep the text."""
    links, parts, at = LocalLinks(source), [], 0
    for start, end, tag in links.found:
        parts += source[at:start], tag
        at = end
    return "".join(parts) + source[at:], links.count


def private_link(address: str) -> bool:
    """Tell whether a link holds a login, a phone number, an email address or a home folder."""
    plain = unquote(unquote(address)) if "%" in address else address
    return bool(CONTACT_LINK_RE.search(plain)) or holds_login(address) or "@" in plain and bool(EMAIL_RE.search(plain)) or bool(HOME_PATH_RE.search(plain))


def left_beside(text: str) -> list[int]:
    """Give the places of long numbers and rests of paths beside a hidden detail, on its line or within 200 letters in its paragraph. They can belong to it."""
    if not (marks := [m.start() for m in HIDDEN_MARK_RE.finditer(text)]):
        return []
    plain = SOME_DATE_RE.sub(lambda m: "x" * len(m[0]), URL_RE.sub(lambda m: "x" * len(m[0]), text))
    found = [m.start() for m in PATH_REST_RE.finditer(plain)] if "[path]" in plain else []
    found += [m.end() for m in CUT_DETAIL_RE.finditer(text)] + [m.end() for m in CUT_NUMBER_RE.finditer(plain)]
    for number in re.finditer(r"\d(?:[\s().\-\u2010\u2011\u2013/\x01\x02]{0,5}\d){5,}", plain):
        at = bisect.bisect_left(marks, number.start())
        between = (text[min(mark, number.start()):max(mark, number.start())] for mark in marks[max(0, at - 1):at + 1])
        near = any("\n" not in part or len(part) < 200 and END_MARK not in part for part in between)
        if near and not after_record_word(plain[max(0, number.start() - 80):number.start()]):
            found.append(number.start())
    return found


class FamilyCopy(html.parser.HTMLParser):
    """Write the report again without contact details, identity numbers, home folders, logins and comments. The lines keep their numbers."""

    def __init__(self, source: str, copy: Path | None = None) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.copy = copy
        self.hidden = self.comments = 0
        self.hidden_lines: set[int] = set()
        self.link, self.before = "a", ""
        self.embedded: set[int] = set()  # The pictures inside the copy. The same picture counts once.
        self.addresses: dict[str, str] = {}
        self.kept_out: dict[str, list[int]] = {}  # Pictures that may show a private detail, and the lines where they stand.
        self.unclean: dict[str, list[int]] = {}  # Pictures with metadata that this script cannot remove.
        self.pictures = LocalLinks(source).pictures if copy and "<img" in source.lower() else set()
        self.styles = "".join(re.findall(r"<style\b.*?</style", source, re.IGNORECASE | re.DOTALL))
        self.left: set[int] = set()
        self.shown: list[str] = []
        self.starts: list[tuple[int, int]] = []
        self.size = 0
        self.feed(source)
        self.close()
        text = "".join(self.shown)
        for place in left_beside(text) + [m.end() for m in PATH_AFTER_COLON_RE.finditer(text)]:
            start, line = self.starts[bisect.bisect_right(self.starts, (place, len(source))) - 1]
            self.left.add(line + text.count("\n", start, place))

    def show(self, text: str) -> None:
        self.starts.append((self.size, self.getpos()[0]))
        self.shown.append(text)
        self.size += len(text)

    @staticmethod
    def sign(tag: str) -> str:
        return BREAK_MARK if tag == "br" else TAG_MARK if tag not in BLOCK_TAGS else "|" if tag in ("td", "th") else "|" + END_MARK

    def mask(self, text: str, before: str = "") -> str:
        if "://" in text:  # A web address stays whole or goes whole.
            clean, at = "", 0
            for url in URL_RE.finditer(text):
                clean += without_private(text[at:url.start()], before + text[:at][-80:]) + ("[address]" if private_link(url[0]) else url[0])
                at = url.end()
            clean += without_private(text[at:], before + text[:at][-80:])
        else:
            clean = without_private(text, before)
        if clean != text:
            marks = [len(HIDDEN_MARK_RE.findall(value)) for value in (text, clean)]
            self.hidden += marks[1] - marks[0]
            if marks[1] > marks[0]:  # Both texts have the same line ends.
                for number, (old, new) in enumerate(zip(text.split("\n"), clean.split("\n")), self.getpos()[0]):
                    if old != new and len(HIDDEN_MARK_RE.findall(new)) > len(HIDDEN_MARK_RE.findall(old)):
                        self.hidden_lines.add(number)
        return clean

    def opens_full_report(self, address: str) -> bool:
        """Tell whether a link opens the report that this copy hides details of."""
        try:
            target = urlsplit(address.strip())
        except ValueError:
            return False
        return bool(self.copy and target.path) and target.scheme.lower() in {"", "file"} and target.netloc in {"", "localhost"} \
            and full_report(local_path(self.copy, target), self.copy)

    def embed(self, address: str, line: int = 0) -> str:
        """Give the picture itself as an address, without its metadata. An unknown kind of picture keeps its address."""
        name = shown_file(address)
        if not self.copy or not name:
            return address
        if name not in self.addresses:
            self.addresses[name] = self.photo(name, local_path(self.copy, urlsplit(address.strip())))
        for lines in (self.kept_out.get(name), self.unclean.get(name)):
            if lines is not None:
                lines.append(line or self.getpos()[0])
        return self.addresses[name] or address

    def photo(self, name: str, path: Path) -> str:
        """Read a picture and give it as an address, or nothing for a picture that stays a file."""
        try:
            with path.open("rb") as photo:
                start = photo.read(64)
                if detect_kind(start) not in CLEANERS:
                    return ""
                if any(interview_file(real, self.copy) or private_file(real, self.copy) for real in (path, path.resolve())):  # A link can lead to an interview.
                    self.kept_out[name] = []
                    return ""
                address = self.cleaned(start + photo.read())
        except (OSError, ValueError):
            return ""
        if not address:
            self.unclean[name] = []
        return address

    def cleaned(self, data: bytes) -> str:
        """Give a photo without its metadata as an address, or nothing if this script cannot clean it."""
        kind, data = clean_raster(data)
        if not data:
            return ""
        self.embedded.add(hash(data))
        return f"data:image/{kind};base64,{base64.b64encode(data).decode()}"

    def clean_inside(self, text: str, line: int, whole: bool = False) -> str:
        """Clean the pictures that the report holds already."""
        def clean(address: str, at: int) -> str:
            made = self.cleaned(embedded_photo(address).getvalue())
            if not made:
                self.unclean.setdefault("data:", []).append(line + text.count("\n", 0, at))
            return made or address

        if "data:image" not in text[:20 if whole else None].lower():
            return text
        return clean(text, 0) if whole else DATA_PICTURE_RE.sub(lambda m: clean(m[0], m.start()), text)

    def style(self, css: str) -> str:
        """Drop the comments of a style, and take its pictures into the copy. Its other text can only get a note."""
        clean = CSS_COMMENT_RE.sub(lambda m: "\n" * m[0].count("\n"), css) if "/*" in css else css
        self.comments += len(CSS_COMMENT_RE.findall(css)) if clean != css else 0
        self.check(clean)
        if not self.copy or "url(" not in clean.lower():
            return clean
        line, seen = self.getpos()[0], 0

        def put(found: re.Match[str]) -> str:
            nonlocal line, seen
            line, seen = line + clean.count("\n", seen, found.start()), found.start()
            address = found[1] or found[2] or found[3]
            made = self.embed(address, line)
            return found[0] if made == address else f"url({made})"

        return CSS_FILE_RE.sub(put, clean)

    def check(self, value: str) -> None:
        hidden, lines, self.hidden_lines = self.hidden, self.hidden_lines, set()
        if not value.startswith("data:") and (self.mask(value, "file ") != value):
            self.hidden = hidden  # It stays, so it does not count.
            self.left.add(self.getpos()[0])
        self.hidden_lines = lines

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        kept, name, line, given = [], tag, self.getpos()[0], attrs
        if self.copy and "data:image" in (self.get_starttag_text() or "").lower():
            attrs = [(key, self.clean_inside(value, line, key == "src") if value else value) for key, value in attrs]
        attrs = [(key, self.embed(value) if value and (key == "background" or key == "src" and tag == "img") else value) for key, value in attrs]
        if tag == "a" and self.getpos() in self.pictures and self.embed(dict(attrs)["href"] or "").startswith("data:"):
            attrs, name = [(key, value) for key, value in attrs if key != "href"], "span"
        for key, value in attrs:
            if key.endswith("href") and value and (private_link(value) or self.opens_full_report(value)):
                self.hidden += 1
                self.hidden_lines.add(line)
                name = "span" if tag == "a" else tag  # A link without an address is plain text.
            elif key.startswith("data-") and key not in self.styles:
                if value is not None and without_private(value) != value:
                    self.hidden += 1
                    self.hidden_lines.add(line)
            elif not value:
                kept.append((key, value))
            elif key == "style":
                kept.append((key, self.style(value)))
            elif key.endswith("href") or key in {"src", "class", "id", "background"}:
                plain = unquote(value) if not value.startswith("data:") else ""
                if EMAIL_RE.search(plain) or find_phones(re.sub("[_-]", " ", URL_RE.sub(" ", plain))) or HOME_PATH_RE.search(plain):
                    self.left.add(line)
                kept.append((key, value))
            else:
                kept.append((key, self.mask(value)))
                clean = kept[-1][1]
                if clean != value and left_beside(clean) or not value.startswith("data:") and (find_phones(URL_RE.sub(" ", clean)) or WRITTEN_AT_RE.search(clean)):
                    self.left.add(line)
        if tag == "a":
            self.link = name
        if tag in BLOCK_TAGS:  # As in contact_lines(): two cells are no one word.
            self.before += "|"
        self.show(self.sign(tag))
        old = self.get_starttag_text() or ""
        rest = "".join(f" {k}" if v is None else f' {k}="{html.escape(v)}"' for k, v in kept)
        self.parts.append(old if kept == given else f"<{name}{rest}{chr(10) * (old.count(chr(10)) - rest.count(chr(10)))}>")

    handle_startendtag = handle_starttag

    def handle_endtag(self, tag: str) -> None:
        if tag in BLOCK_TAGS:
            self.before += "|"
        self.show(self.sign(tag))
        self.parts.append(f"</{self.link if tag == 'a' else tag}>")

    def handle_data(self, data: str) -> None:
        if self.cdata_elem == "style":
            self.parts.append(self.style(self.clean_inside(data, self.getpos()[0]) if self.copy else data))
            return
        clean = self.mask(data, self.before)
        self.parts.append(html.escape(clean, quote=False))
        self.show(clean)
        self.before = (self.before + data)[-80:]

    def handle_decl(self, decl: str) -> None:
        self.parts.append(f"<!{decl}>")

    def handle_comment(self, data: str) -> None:
        self.comments += 1
        self.parts.append("\n" * data.count("\n"))


# The mark in the <head> of a family copy: the name of this script and a hash of the rest of the file. Its letters a to p look like no record number.
COPY_MARK_RE = re.compile(r'<meta name="family-copy" content="build_pdf\.py ([a-p]{64})">')


def report_key(path: Path, text: str) -> str:
    """Identify a report by its full path and its title. Only the hash of both gets into the copy."""
    title = re.search(r"<title\b[^>]*>(.*?)</title>", text[:100_000], re.IGNORECASE | re.DOTALL)
    return f"{path.resolve()}\0{title[1] if title else ''}"


def copy_hash(text: str, source: str) -> str:
    """Hash a copy together with what `report_key` gives, so that the copy of another report never passes for this one."""
    return hashlib.sha256(f"{unicodedata.normalize('NFC', source)}\0{text}".encode("utf-8")).hexdigest().translate(str.maketrans("0123456789", "ghijklmnop"))


def marked_copy(text: str, source: str) -> str:
    """Put the mark of this script into a copy, on a line that exists. A page without a <head> gets none."""
    at = text.find("</head>")
    if at < 0 and (head := re.search(r"<head\b[^>]*>", text, re.IGNORECASE)):
        at = head.end()
    return f'{text[:at]}<meta name="family-copy" content="build_pdf.py {copy_hash(text, source)}">{text[at:]}' if at >= 0 else text


def untouched_copy(path: Path, source: str) -> bytes | None:
    """Give the bytes of a family copy that this script wrote from the report `source` and nobody changed. In each other case give nothing."""
    try:
        state = path.lstat()
        if not stat.S_ISREG(state.st_mode) or state.st_nlink != 1 or not os.access(path, os.W_OK):
            return None
        raw = path.read_bytes()
        text = raw.decode("utf-8").replace(os.linesep, "\n")
    except (OSError, UnicodeDecodeError):
        return None
    marks = COPY_MARK_RE.findall(text)
    if len(marks) != 1 or text.replace("\n", os.linesep).encode("utf-8") != raw or marks[0] != copy_hash(COPY_MARK_RE.sub("", text), source):
        return None
    return raw


def replace_copy(copy: Path, text: str, source: str) -> str:
    """Put a new family copy in the place of an untouched one. Give the reason if the old one stays."""
    old, new = untouched_copy(copy, source), text.replace("\n", os.linesep).encode("utf-8")
    if old is None:
        return "Rename or delete it first"
    if old == new:
        with contextlib.suppress(OSError):
            report = os.path.getmtime(source.partition("\0")[0])
            if report > os.path.getmtime(copy):
                os.utime(copy, (report, report))  # Otherwise --check-only calls it older than the report.
        return "It still fits the report, so there is nothing to replace"
    handle, name = tempfile.mkstemp(prefix=".family-", suffix=".tmp", dir=copy.parent)
    try:
        with open(handle, "wb") as out:
            out.write(new)
        os.chmod(name, stat.S_IMODE(copy.stat().st_mode))
        if untouched_copy(copy, source) != old:
            return "Rename or delete it first"
        os.replace(name, copy)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(name)
    return ""


def family_copy(html_path: Path, tree: Path | None = None) -> int:
    """Write the masked copy beside the report, and count what is left to review."""
    copy = html_path.with_name(f"{html_path.stem}-family.html")
    source = html_path.read_text(encoding="utf-8")
    made, key = FamilyCopy(COPY_MARK_RE.sub("", source), copy), report_key(html_path, source)
    text, replaced = marked_copy("".join(made.parts), key), False
    try:
        try:
            with copy.open("x", encoding="utf-8") as out:
                out.write(text)
        except FileExistsError:
            if kept := replace_copy(copy, text, key):
                if kept.startswith("It still fits"):  # A new GEDCOM file can tell more about the same copy.
                    told: list[str] = []
                    check_html(copy, None, told, for_family=True, tree=tree)
                    for note in told:
                        if "GEDCOM file" in note:
                            print(f"Note: {note}.", file=sys.stderr)
                print(f"Error: the family copy exists already: {copy}. {kept}.", file=sys.stderr)
                return 2
            replaced = True
    except OSError as exc:
        print(f"Error: cannot write the family copy {copy}: {exc.strerror}. Copy the report to a folder that you can change.", file=sys.stderr)
        return 2
    notes: list[str] = []
    travel: list[str] = []
    problems, missing = check_html(copy, None, notes, None, travel, for_family=True, tree=tree)
    if made.left:
        notes.append(f"review the copy {on_lines(sorted(made.left))}: a long number, an address or a part of a path is left beside a hidden detail or inside a tag. "
                     "Remove it by hand if it is private. Leave the number of a record")
    if made.kept_out:
        many = len(made.kept_out) > 1
        notes.append(f"review the picture{'s' if many else ''} {on_lines(sorted({*sum(made.kept_out.values(), [])}))}: {'they' if many else 'it'} may show a living person or a private detail, "
                     f"so the copy does not hold {'them' if many else 'it'}. Change the picture{'s' if many else ''} or remove {'them' if many else 'it'} from the report, and make the copy again")
    if made.unclean:
        lines = sorted({*sum(made.unclean.values(), [])})
        notes.append(f"review the picture{'s' if len(lines) > 1 else ''} {on_lines(lines)}: this script cannot remove {'their' if len(lines) > 1 else 'its'} metadata, which can hold a name or a place, "
                     "because the file is damaged or of another kind. Save the picture again as JPEG or PNG, and make the copy again")
    for note in problems + missing + notes:
        print(f"Note: {note}.", file=sys.stderr)
    left = len(problems + missing + notes)
    lines = sorted(made.hidden_lines)  # All of them, because a limit could leave out the record number that the user looks for.
    where = f"The details were on line{'s' * (len(lines) > 1)} {', '.join(map(str, lines))}. " if made.hidden and lines else ""
    print(f"Family copy: {copy}\n{'Replaced the earlier copy, which nobody had changed.' + chr(10) if replaced else ''}Hidden: {made.hidden} private detail{'s' * (made.hidden != 1)} and {made.comments} comment{'s' * (made.comments != 1)}. {where}"
          f"The report itself is unchanged; keep it private.\nStill to review: {left} note{'s' * (left != 1)}. This check cannot find all private details. "
          "Before you send the copy, read all of it for phone numbers, home addresses, names and dates of living people, links, file names and pictures.")
    if made.embedded:
        print(f"Inside the copy: {len(made.embedded)} picture{'s' * (len(made.embedded) != 1)}, without {'their' if len(made.embedded) != 1 else 'its'} metadata.")
    # A note asks for the consent to publish an interview, or for a look at a picture, so the list does not name it.
    if travel := [name for name in travel if name not in made.kept_out and not interview_file(copy.parent / name, copy)]:
        print("Send these files with the copy, in the same folders:")
        for name in travel:
            print(f"  {name}")
    if size := total_size(copy, travel):
        print(size)
    if old := old_file(copy, copy.with_suffix(".pdf"), 0):  # A script can write the PDF and this copy in one second.
        print(old)
    return 0


def complete_size(pdf_path: Path) -> int:
    """Give the size of a PDF that has its header and end marker, or 0."""
    try:
        with pdf_path.open("rb") as handle:
            if handle.read(5) != b"%PDF-":
                return 0
            size = handle.seek(0, os.SEEK_END)
            handle.seek(max(0, size - 1024))
            return size if handle.read().rstrip().endswith(b"%%EOF") else 0
    except OSError:
        return 0


def stop_browser(proc: subprocess.Popen) -> None:
    """End this browser and its children only. It leads its own process group."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
        proc.wait()
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        with contextlib.suppress(OSError):
            os.killpg(proc.pid, sig)
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(STOP_SECONDS)


def run_browser(command: list[str], pdf_path: Path, log_path: Path) -> str:
    """Run the browser until it exits or its PDF is complete and stable. Return its messages."""
    late = ""
    with log_path.open("wb") as log:
        proc = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log, start_new_session=os.name != "nt"
        )
        try:
            end = time.monotonic() + BROWSER_SECONDS
            size, since = 0, 0.0
            while proc.poll() is None:
                now, found = time.monotonic(), complete_size(pdf_path)
                if found != size:
                    size, since = found, now
                elif size and now - since >= STABLE_SECONDS:
                    break
                if now >= end:
                    late = f"The browser made no complete PDF within {BROWSER_SECONDS} seconds.\n"
                    break
                time.sleep(0.1)
        finally:
            if proc.poll() is None:
                stop_browser(proc)
            elif os.name != "nt":  # A closed browser can leave a helper in its group.
                with contextlib.suppress(OSError):
                    os.killpg(proc.pid, signal.SIGTERM)
    return log_path.read_bytes().decode("utf-8", "replace")[-2000:] + late


@contextlib.contextmanager
def staging_folder(parent: Path):
    """Keep a finished PDF when a slow browser still blocks the removal of its temporary folder."""
    staging = tempfile.TemporaryDirectory(prefix=".genealogy-pdf-", dir=parent)
    try:
        yield staging.name
    finally:
        try:
            staging.cleanup()
        except OSError:
            print(f"Note: the temporary folder {staging.name} could not be removed. Delete it by hand.", file=sys.stderr)


def print_pdf(chrome: str, html_path: Path, out_path: Path, report: bool = True) -> int:
    html_path, out_path = html_path.resolve(), out_path.resolve()
    if html_path == out_path or (out_path.exists() and html_path.samefile(out_path)):
        print("Error: input HTML and output PDF must be different files.", file=sys.stderr)
        return 2
    source = html_path.read_text(encoding="utf-8")
    problems, missing = inspect_html(source, html_path, out_path) if report else ([], [])
    if problems or missing:
        print("Error: HTML failed validation: " + "; ".join(problems + missing), file=sys.stderr)
        return 1
    linked, local = drop_local_links(source) if report else (source, 0)
    printable = (
        '<!doctype html>\n<meta charset="utf-8">\n'
        f'<meta http-equiv="Content-Security-Policy" content="{html.escape(PRINT_CSP, quote=True)}">\n'
        f'<base href="{html.escape(html_path.parent.as_uri() + "/", quote=True)}">\n'
        + open_details(linked)
    )
    diagnostics = ""
    with staging_folder(out_path.parent) as staging:
        stage = Path(staging)
        staged_html, staged_pdf = stage / "report.html", stage / "report.pdf"
        staged_html.write_text(printable, encoding="utf-8")
        base = [
            chrome,
            "--disable-gpu",
            "--disable-background-networking",
            "--disable-extensions",
            "--disable-sync",
            "--host-resolver-rules=MAP * ~NOTFOUND",
            "--no-first-run",
            "--no-default-browser-check",
            f"--user-data-dir={stage / 'profile'}",
            "--no-pdf-header-footer",
            f"--print-to-pdf={staged_pdf}",
            staged_html.as_uri(),
        ]
        for headless in ("--headless=new", "--headless"):
            staged_pdf.unlink(missing_ok=True)
            try:
                diagnostics = run_browser([base[0], headless, *base[1:]], staged_pdf, stage / "browser.log")
            except OSError as exc:
                diagnostics = str(exc)
                continue
            if complete_size(staged_pdf):
                staged_pdf.replace(out_path)
                if local:
                    what = "1 link to a local file was" if local == 1 else f"{local} links to local files were"
                    print(f"Note: {what} left out of the PDF, because such a link shows your folder names and works on this "
                          "computer only. The link text stays.", file=sys.stderr)
                return 0
        sys.stderr.write(diagnostics)
    return 3


def render_png(pdf_path: Path, png_dir: Path) -> None:
    try:
        import pypdfium2 as pdfium  # type: ignore
    except ImportError:
        print("pypdfium2 not installed: skipped PNG page rendering. Inspect the PDF directly.")
        return
    png_dir.mkdir(parents=True, exist_ok=True)
    pdf = pdfium.PdfDocument(str(pdf_path))
    for i in range(len(pdf)):
        pdf[i].render(scale=1.3).to_pil().save(png_dir / f"page{i + 1}.png")
    print(f"Rendered {len(pdf)} page(s) to {png_dir}")


def tree_helper(html_path: Path) -> str:
    """Name the helper that drew the whole page as a family tree picture, from the mark in its <head>. A report that shows a tree in its body has none."""
    head = re.split(r"<body\b", html_path.read_text(encoding="utf-8-sig", errors="replace"), maxsplit=1, flags=re.IGNORECASE)[0]
    mark = re.search(r'<meta name="generator" content="(family_tree|ancestor_fan)\.py">', re.sub(r"<!--.*?(?:-->|\Z)", "", head, flags=re.DOTALL))
    return f"{mark[1]}.py" if mark else ""


def main(argv: list[str] | None = None) -> int:
    # Escape letters that a legacy console cannot print.
    if hasattr(sys.stdout, "reconfigure") and sys.stdout.errors == "strict":
        sys.stdout.reconfigure(errors="backslashreplace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--html", required=True, type=Path, help="Input static HTML report, or a page of family_tree.py or ancestor_fan.py")
    ap.add_argument("--out", type=Path, help="Output file, ending in .pdf (default: alongside HTML)")
    ap.add_argument("--check-only", action="store_true", help="Validate HTML and images without printing PDF")
    ap.add_argument("--chrome", help="Path to Chrome/Chromium/Edge (or set CHROME_PATH)")
    ap.add_argument("--png-dir", type=Path, help="Optional directory to render PDF pages to PNG via pypdfium2")
    ap.add_argument("--family-copy", action="store_true", help="Write a copy without contact details and identity numbers beside the report, such as report-family.html, and count what is left to review")
    ap.add_argument("--gedcom", type=Path, help="GEDCOM file with the living people to look up in the family copy (default: the only one in the folder of the report)")
    args = ap.parse_args(argv)
    if args.family_copy and args.out:
        ap.error("--family-copy writes an HTML file beside the report. Leave out --out, read the copy, then make a PDF of it")
    if args.family_copy and args.check_only:
        ap.error("--check-only writes no file, but --family-copy does. Use one of them. --family-copy checks the report too")

    html_path = args.html.expanduser().resolve()
    if not html_path.is_file():
        print(f"Error: file not found: {html_path}", file=sys.stderr)
        return 2
    if problem := wrong_encoding(html_path):
        print(f"Error: {problem}.", file=sys.stderr)
        return 2
    helper = tree_helper(html_path)
    if helper and (args.check_only or args.family_copy):
        option = "--check-only" if args.check_only else "--family-copy"
        print(f"Error: {helper} made this page, and {option} is for reports only. Leave out {option} to make a PDF of the picture. See references/family-tree-pictures.md.", file=sys.stderr)
        return 2

    notes: list[str] = []
    places: list[str] = []
    travel: list[str] = []
    out_path = args.out.expanduser().resolve() if args.out else None
    # A copy under another name still has its mark.
    for_family = html_path.stem.casefold().endswith("-family") or bool(COPY_MARK_RE.search(html_path.read_text(encoding="utf-8")))
    if args.gedcom:
        args.gedcom = args.gedcom.expanduser().resolve()
        if not (args.family_copy or for_family):
            ap.error("--gedcom finds the living people in a family copy. Use it with --family-copy, or with the --html file of the copy")
        if not args.gedcom.is_file():
            print(f"Error: file not found: {args.gedcom}", file=sys.stderr)
            return 2
    # The copy gets its own notes on births. The notes on the report count only if the report has a problem, and no copy follows.
    problems, missing = ([], []) if helper else check_html(html_path, out_path, notes, places, travel, None if args.family_copy else for_family, args.gedcom)
    if args.family_copy and (problems or missing):
        notes, places, travel = [], [], []
        problems, missing = check_html(html_path, out_path, notes, places, travel)
    if args.check_only:
        copy = html_path.with_name(f"{html_path.stem}-family.html")
        notes += filter(None, (old_file(html_path, out_path or html_path.with_suffix(".pdf")), old_file(html_path, copy) or old_file(copy, copy.with_suffix(".pdf"))))
    if missing:
        print("Error: missing local file(s): " + ", ".join(places), file=sys.stderr)
    if problems:
        print("Error: HTML validation failed:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
    if args.family_copy and not problems and not missing:
        return family_copy(html_path, args.gedcom)
    for note in notes:
        print(f"Note: {note}.", file=sys.stderr)
    if problems or missing:
        return 1
    if args.check_only:
        print("HTML validation passed.")
        if travel:
            print("Send these files with the report, in the same folders:")
            for name in travel:
                print(f"  {name}")
        if size := total_size(html_path, travel):
            print(size)
        return 0

    out_path = (args.out.expanduser() if args.out else html_path.with_suffix(".pdf")).resolve()
    if out_path.is_dir():
        print(f"Error: the output path is a folder: {out_path}. Name a PDF file, such as {out_path / 'report.pdf'}", file=sys.stderr)
        return 2
    if out_path.suffix.lower() != ".pdf":
        name = out_path.with_suffix(".pdf").name if out_path.suffix[1:].isalnum() else out_path.name + ".pdf"
        print(f"Error: the output file must end in .pdf: {out_path}. Use a name such as {name}", file=sys.stderr)
        return 2
    if out_path.is_file() and out_path != html_path and not made_here(out_path):
        print(f"Error: another program made the existing PDF {out_path}. Use --out with another name, or move that file", file=sys.stderr)
        return 2

    chrome = find_chrome(args.chrome)
    if not chrome:
        print("Error: Chrome, Chromium, or Edge not found. Pass --chrome or set CHROME_PATH.", file=sys.stderr)
        return 2

    out_path.parent.mkdir(parents=True, exist_ok=True)
    rc = print_pdf(chrome, html_path, out_path, not helper)
    if rc:
        print("Error: headless browser failed to render PDF.", file=sys.stderr)
        return rc

    pages = count_pages(out_path)
    page_label = f"{pages} pages" if pages else "pages compressed"
    print(f"Built PDF: {out_path} ({page_label}, {out_path.stat().st_size // 1024} KB)")
    if args.png_dir:
        render_png(out_path, args.png_dir.expanduser().resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
