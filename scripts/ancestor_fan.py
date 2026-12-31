#!/usr/bin/env python3
"""Draw the direct ancestors of one person as a round poster.

    python3 ancestor_fan.py family.ged --person @I1@ -o fan.html
    python3 ancestor_fan.py family.ged --person @I1@ -o fan.svg --lang lv --paper A1

The output is one file: an HTML page that holds one SVG poster, or the plain SVG when the name ends in .svg.
It replaces an earlier poster of this script, but no file that another program made.
Standard library only. family_tree.py and gedcom_check.py must stand beside this script.

The chart
  - The person stands in the centre. Ring 1 holds the parents, the father on the left and the mother on the
    right. Each next ring holds the parents of the ring before it, in ahnentafel order, up to 10 rings.
  - A sector is as wide as the known ancestors behind it need. A parent who is not known, beside one who is,
    gets a small open space with a question mark. Two unknown parents get no space.
  - A person who stands in more than one place (relatives married) carries the same numbered mark in each place.
    The first person of a repeated line has the dark mark. The line behind that person carries the same number.
  - With more than one parent family the chart follows the birth family. PEDI, _FREL, _MREL, and ADOP with FAMC tell of
    each other link. If the file gives only an adoptive, foster, step or disputed family, the chart shows it with a
    dashed edge. It does not follow a disproven link.
    The summary that the script prints names each choice.

Privacy
  The rules are those of family_tree.py. A person is shown after a sure death, or with a birth or baptism more than
  110 years ago. Everyone else is "Private", also a person without dates: no name, date, place, sex, adoption or ID
  reaches the file. If the death is sure, add "1 DEAT Y". --show-living shows these people, and the poster says so.
  A record marked RESN confidential or privacy stays hidden in each case.

Text
  Names keep each letter. A name wraps, then gets smaller down to 5.5 pt on the chosen paper, then the middle
  names become initials, then the given names, then the surname stands alone. A name that still does not fit
  breaks inside a long word, with a hyphen. A sector with a long name asks for more width. A name that fits no
  way shows as a dot, and the summary counts these: choose a larger --paper. A name of more than 60 letters can
  end in "…", so that the other names of its ring stay large. Widths come from a table for
  Latin, Cyrillic and wide characters, so no browser is needed.

Exit codes: 0 poster written, 1 for a fault in this script, 2 for a problem with the file, the paths or the options.
"""
from __future__ import annotations

import argparse
import html
import itertools
import json
import math
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import date
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from family_tree import (  # noqa: E402
    CALENDAR, LANGUAGES, NOT_KIN, OTHER_CALENDAR, TIES, adoptions, asserted, buried, closing_links, denied, dual_years, family_label, find_person, in_loops, no_birth_links,
    other_year, output_problem, private, qualifier, read_records, restricted, tie_mark, tie_marks, title_note, write_page)

# ------------------------------------------------------------------------------------------------ page and paper

PAGE_W, PAGE_H = 1800.0, 2546.0  # the A series: 1 to the square root of 2
CX, CY = PAGE_W / 2, 1112.0
R_OUT = 826.0
R_CENTRE = {0: 190, 1: 190, 2: 180, 3: 170, 4: 150, 5: 136, 6: 124, 7: 114, 8: 106, 9: 100, 10: 94}
MAX_DEPTH = 236.0
RING_GAP = 2.6
CELL_GAP = 2.4
MAX_RINGS = 10
NARROW_GAIN = 0.5  # a ring of narrow sectors is this much deeper: its names run along the spoke
SPOKE_PAD = 3.6  # between a name along the spoke and the ring before or after it
PAPER = {"A4": (210, 297), "A3": (297, 420), "A2": (420, 594), "A1": (594, 841), "A0": (841, 1189)}
CHURCH = {"CHR": "bap", "BAPM": "bap", "BURI": "bur", "CREM": "crem"}  # The words of family_tree.py for a year that is not a birth or death.
MIN_POINTS = 5.5  # the smallest printed name
MARK = "ancestor_fan.py"  # stands at the start of each file that this script writes

BG = "#faf7f1"
INK = "#2c241d"
INK_SOFT = "#51463a"
RING_ONE = ("#f5ead6", "#e4ecef")
PALETTES = (
    ("#cfb896", "#d7c3a4", "#decbb0", "#e4d4bc", "#eadcc7", "#efe3d1", "#f2e8d9"),  # ochre
    ("#aec69e", "#bad0ab", "#c6d9b9", "#d1e1c6", "#dce8d3", "#e4eedd", "#eaf2e4"),  # sage
    ("#a2bad1", "#b0c5da", "#bed0e2", "#cbd9e8", "#d6e2ef", "#e0eaf4", "#e7eff8"),  # slate blue
    ("#d5aba9", "#ddb8b6", "#e4c4c2", "#eacfc9", "#efd9d7", "#f3e2e0", "#f6e9e7"),  # dusty rose
)
SWATCHES = ("#c6ae8b", "#9eb98d", "#93adc8", "#cc9c9a")
NAME_SIZES = (0, 50, 46, 40, 36, 32, 28, 24, 21, 18, 16)  # the largest name in each ring

SERIF = "Georgia,'Times New Roman','Liberation Serif','DejaVu Serif',serif"
SANS = "'Helvetica Neue',Helvetica,Arial,'Liberation Sans',sans-serif"

# ------------------------------------------------------------------------------------------------------- words

MONTHS = {
    "en": "January February March April May June July August September October November December",
    "ru": "январь февраль март апрель май июнь июль август сентябрь октябрь ноябрь декабрь",
    "uk": "січень лютий березень квітень травень червень липень серпень вересень жовтень листопад грудень",
    "pl": "styczeń luty marzec kwiecień maj czerwiec lipiec sierpień wrzesień październik listopad grudzień",
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
    "lv": "janvāris februāris marts aprīlis maijs jūnijs jūlijs augusts septembris oktobris novembris decembris",
    "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
}

WORDS = {
    "en": {
        "kicker": "FAMILY TREE", "title": "Ancestors of {name}", "title_private": "Ancestors",
        "s_anc": "Known ancestors: {n}", "s_gen": "Generations: {n}", "s_year": "Earliest year: {n}",
        "s_sur": "Surnames: {n}", "s_priv": "Private: {n}",
        "how": "How to read",
        "how1": "Start with the person in the centre. Each ring is one generation back.",
        "how2": "The father's side is on the left, the mother's side on the right.",
        "how3": "A wide sector has many known ancestors behind it.",
        "how_q": "? marks a parent who is not known: the line ends there.",
        "how_dup": "A number in a circle marks an ancestor who stands in more than one place, with the line behind: "
                   "relatives married.",
        "how_priv": "Private: a living person, one without dates, or a record marked confidential. No details are printed.",
        "how_dash": "A dashed edge: adoptive parents, or a link that is disputed.",
        "how_ties": "A dashed edge: no birth link recorded (adoptive, foster or step-parent), or a link that is disputed.",
        "how_more": "A small arrow at the rim: the file knows earlier generations.",
        "how_dot": "A dot: the name does not fit at this paper size. Print larger, or read it on the screen.",
        "how_brief": "Where space is short, “c.” can be a baptism and the last year a burial or cremation.",
        "surnames": "Surnames", "more": "and {n} more",
        "private": "Private", "noname": "Name unknown", "unknown": "not known",
        "abt": "c. {y}", "bef": "bef. {y}", "aft": "aft. {y}", "between": "between {a} and {b}",
        "b": "b. {y}", "d": "d. {y}",
        "ev": {"BIRT": "Birth", "CHR": "Baptism", "BAPM": "Baptism", "DEAT": "Death", "BURI": "Burial",
               "CREM": "Cremation"},
        "colon": ":", "gen": "Generation {g}", "no": "No. {n}",
        "f": ("father", "father's"), "m": ("mother", "mother's"), "order": "possessive",
        "also": "Also stands as: {path}",
        "note_adopt": "Not a birth parent: the file gives an adoptive or foster family.",
        "note_disp": "The file marks the link to this parent as disputed.",
        "note_skip": "The file names other parents (adoptive or disputed). They are not drawn.",
        "note_more": "The file knows the parents of this person. They do not fit on the poster.",
        "centre": "Person in the centre", "print": "Print",
        "hint": "Hover or tap a sector. Keyboard: Tab, arrow keys, Esc.",
        "empty": "No parents are recorded for this person.",
        "disproven": "The file marks the recorded parents as disproven.",
        "date": "{month} {year}",
    },
    "ru": {
        "kicker": "РОДОСЛОВНОЕ ДРЕВО", "title": "Предки: {name}", "title_private": "Предки",
        "s_anc": "Известных предков: {n}", "s_gen": "Поколений: {n}", "s_year": "Самый ранний год: {n}",
        "s_sur": "Фамилий: {n}", "s_priv": "Скрыто: {n}",
        "how": "Как читать",
        "how1": "Начните с человека в центре. Каждое кольцо отступает на одно поколение назад.",
        "how2": "Линия отца слева, линия матери справа.",
        "how3": "Чем шире сектор, тем больше за ним известных предков.",
        "how_q": "Знак ? стоит там, где родитель неизвестен: здесь линия обрывается.",
        "how_dup": "Число в кружке отмечает предка, который стоит в нескольких местах вместе со своей линией: "
                   "в брак вступили родственники.",
        "how_priv": "«Скрыто»: живой человек, человек без дат или запись с пометкой «конфиденциально». Данные не печатаются.",
        "how_dash": "Пунктирный край: приёмные родители или спорная связь.",
        "how_ties": "Пунктирный край: кровное родство не указано (усыновители, приёмная семья, отчим, мачеха) или связь спорная.",
        "how_more": "Стрелка у края: в файле есть более ранние поколения.",
        "how_dot": "Точка: имя не помещается на этом формате. Напечатайте крупнее или прочтите на экране.",
        "how_brief": "Где мало места, «ок.» бывает у года крещения, а последний год бывает годом погребения или кремации.",
        "surnames": "Фамилии", "more": "и ещё {n}",
        "private": "Скрыто", "noname": "Имя неизвестно", "unknown": "неизвестно",
        "abt": "ок. {y}", "bef": "до {y}", "aft": "после {y}", "between": "между {a} и {b}",
        "b": "р. {y}", "d": "ум. {y}",
        "ev": {"BIRT": "Рождение", "CHR": "Крещение", "BAPM": "Крещение", "DEAT": "Смерть", "BURI": "Погребение",
               "CREM": "Кремация"},
        "colon": ":", "gen": "Поколение {g}", "no": "№ {n}",
        "f": ("отец", "отца"), "m": ("мать", "матери"), "order": "genitive",
        "also": "Стоит также как: {path}",
        "note_adopt": "Не кровный родитель: в файле это приёмная семья.",
        "note_disp": "Связь с этим родителем в файле отмечена как спорная.",
        "note_skip": "В файле названы другие родители (приёмные или спорные). Они не показаны.",
        "note_more": "В файле есть родители этого человека. На плакате они не помещаются.",
        "centre": "Человек в центре", "print": "Печать",
        "hint": "Наведите курсор или коснитесь сектора. Клавиши: Tab, стрелки, Esc.",
        "empty": "Родители этого человека в файле не записаны.",
        "disproven": "В файле связь с записанными родителями отмечена как опровергнутая.",
        "date": "{month} {year}",
    },
    "uk": {
        "kicker": "РОДИННЕ ДЕРЕВО", "title": "Предки: {name}", "title_private": "Предки",
        "s_anc": "Відомих предків: {n}", "s_gen": "Поколінь: {n}", "s_year": "Найраніший рік: {n}",
        "s_sur": "Прізвищ: {n}", "s_priv": "Приховано: {n}",
        "how": "Як читати",
        "how1": "Почніть з людини в центрі. Кожне кільце відступає на одне покоління назад.",
        "how2": "Лінія батька ліворуч, лінія матері праворуч.",
        "how3": "Що ширший сектор, то більше за ним відомих предків.",
        "how_q": "Знак ? стоїть там, де батько чи мати невідомі: тут лінія обривається.",
        "how_dup": "Число в кружечку позначає предка, який стоїть у кількох місцях разом зі своєю лінією: "
                   "одружилися родичі.",
        "how_priv": "«Приховано»: жива людина, людина без дат або запис із позначкою «конфіденційно». Дані не друкуються.",
        "how_dash": "Пунктирний край: усиновителі або спірний зв’язок.",
        "how_ties": "Пунктирний край: кровну спорідненість не вказано (усиновителі, прийомна сім’я, вітчим, мачуха) або зв’язок спірний.",
        "how_more": "Стрілка біля краю: у файлі є раніші покоління.",
        "how_dot": "Крапка: ім’я не вміщується на цьому форматі. Надрукуйте більшим або прочитайте на екрані.",
        "how_brief": "Де мало місця, «бл.» буває біля року хрещення, а останній рік буває роком поховання або кремації.",
        "surnames": "Прізвища", "more": "і ще {n}",
        "private": "Приховано", "noname": "Ім’я невідоме", "unknown": "невідомо",
        "abt": "бл. {y}", "bef": "до {y}", "aft": "після {y}", "between": "між {a} і {b}",
        "b": "нар. {y}", "d": "пом. {y}",
        "ev": {"BIRT": "Народження", "CHR": "Хрещення", "BAPM": "Хрещення", "DEAT": "Смерть", "BURI": "Поховання",
               "CREM": "Кремація"},
        "colon": ":", "gen": "Покоління {g}", "no": "№ {n}",
        "f": ("батько", "батька"), "m": ("мати", "матері"), "order": "genitive",
        "also": "Стоїть також як: {path}",
        "note_adopt": "Не кровний батько чи мати: у файлі це родина усиновителів.",
        "note_disp": "Зв’язок із цією людиною у файлі позначено як спірний.",
        "note_skip": "У файлі названо інших батьків (усиновителів або спірних). Їх не показано.",
        "note_more": "У файлі є батьки цієї людини. На плакаті вони не вміщуються.",
        "centre": "Людина в центрі", "print": "Друк",
        "hint": "Наведіть курсор або торкніться сектора. Клавіші: Tab, стрілки, Esc.",
        "empty": "Батьків цієї людини у файлі не записано.",
        "disproven": "У файлі зв’язок із записаними батьками позначено як спростований.",
        "date": "{month} {year}",
    },
    "pl": {
        "kicker": "DRZEWO GENEALOGICZNE", "title": "Przodkowie: {name}", "title_private": "Przodkowie",
        "s_anc": "Znani przodkowie: {n}", "s_gen": "Pokolenia: {n}", "s_year": "Najwcześniejszy rok: {n}",
        "s_sur": "Nazwiska: {n}", "s_priv": "Ukryte osoby: {n}",
        "how": "Jak czytać",
        "how1": "Zacznij od osoby w środku. Każdy pierścień to jedno pokolenie wstecz.",
        "how2": "Strona ojca jest po lewej, strona matki po prawej.",
        "how3": "Im szerszy wycinek, tym więcej znanych przodków za nim.",
        "how_q": "? oznacza nieznanego rodzica: tu linia się kończy.",
        "how_dup": "Liczba w kółku oznacza przodka, który stoi w kilku miejscach razem ze swoją linią: "
                   "pobrali się krewni.",
        "how_priv": "„Prywatne”: osoba żyjąca, osoba bez dat albo wpis oznaczony jako poufny. Danych nie drukujemy.",
        "how_dash": "Przerywana krawędź: rodzice adopcyjni albo sporne powiązanie.",
        "how_ties": "Przerywana krawędź: brak zapisu o więzi biologicznej (rodzina adopcyjna lub zastępcza, ojczym, macocha) albo sporne powiązanie.",
        "how_more": "Strzałka przy brzegu: plik zna wcześniejsze pokolenia.",
        "how_dot": "Kropka: imię nie mieści się na tym formacie. Wydrukuj większy albo przeczytaj na ekranie.",
        "how_brief": "Gdy brak miejsca, „ok.” może oznaczać chrzest, a ostatni rok pogrzeb lub kremację.",
        "surnames": "Nazwiska", "more": "i {n} innych",
        "private": "Prywatne", "noname": "Imię nieznane", "unknown": "nieznane",
        "abt": "ok. {y}", "bef": "przed {y}", "aft": "po {y}", "between": "między {a} a {b}",
        "b": "ur. {y}", "d": "zm. {y}",
        "ev": {"BIRT": "Urodzenie", "CHR": "Chrzest", "BAPM": "Chrzest", "DEAT": "Zgon", "BURI": "Pogrzeb",
               "CREM": "Kremacja"},
        "colon": ":", "gen": "Pokolenie {g}", "no": "nr {n}",
        "f": ("ojciec", "ojca"), "m": ("matka", "matki"), "order": "genitive",
        "also": "Stoi także jako: {path}",
        "note_adopt": "To nie rodzic biologiczny: plik podaje rodzinę adopcyjną lub zastępczą.",
        "note_disp": "Plik oznacza powiązanie z tym rodzicem jako sporne.",
        "note_skip": "Plik podaje innych rodziców (adopcyjnych lub spornych). Nie są narysowani.",
        "note_more": "Plik zna rodziców tej osoby. Nie mieszczą się na plakacie.",
        "centre": "Osoba w środku", "print": "Drukuj",
        "hint": "Najedź kursorem lub dotknij wycinka. Klawisze: Tab, strzałki, Esc.",
        "empty": "Plik nie podaje rodziców tej osoby.",
        "disproven": "Plik oznacza powiązanie z zapisanymi rodzicami jako obalone.",
        "date": "{month} {year}",
    },
    "de": {
        "kicker": "STAMMBAUM", "title": "Vorfahren von {name}", "title_private": "Vorfahren",
        "s_anc": "Bekannte Vorfahren: {n}", "s_gen": "Generationen: {n}", "s_year": "Frühestes Jahr: {n}",
        "s_sur": "Familiennamen: {n}", "s_priv": "Privat: {n}",
        "how": "Lesehilfe",
        "how1": "Beginnen Sie bei der Person in der Mitte. Jeder Ring liegt eine Generation weiter zurück.",
        "how2": "Die Seite des Vaters liegt links, die Seite der Mutter rechts.",
        "how3": "Je breiter ein Feld, desto mehr bekannte Vorfahren liegen dahinter.",
        "how_q": "? steht für einen unbekannten Elternteil: Hier endet die Linie.",
        "how_dup": "Eine Zahl im Kreis zeigt einen Vorfahren, der samt seiner Linie an mehreren Stellen steht: "
                   "Verwandte haben geheiratet.",
        "how_priv": "„Privat“: eine lebende Person, eine Person ohne Daten oder ein als vertraulich markierter Eintrag. "
                    "Daten werden nicht gedruckt.",
        "how_dash": "Gestrichelter Rand: Adoptiveltern oder eine strittige Verbindung.",
        "how_ties": "Gestrichelter Rand: nicht als leiblich angegeben (Adoptiv-, Pflege- oder Stiefeltern) oder eine strittige Verbindung.",
        "how_more": "Pfeil am Rand: Die Datei kennt frühere Generationen.",
        "how_dot": "Punkt: Der Name passt bei diesem Papierformat nicht. Größer drucken oder am Bildschirm lesen.",
        "how_brief": "Bei wenig Platz kann „ca.“ eine Taufe sein und das letzte Jahr ein Begräbnis oder eine Einäscherung.",
        "surnames": "Familiennamen", "more": "und {n} weitere",
        "private": "Privat", "noname": "Name unbekannt", "unknown": "unbekannt",
        "abt": "ca. {y}", "bef": "vor {y}", "aft": "nach {y}", "between": "zwischen {a} und {b}",
        "b": "geb. {y}", "d": "gest. {y}",
        "ev": {"BIRT": "Geburt", "CHR": "Taufe", "BAPM": "Taufe", "DEAT": "Tod", "BURI": "Begräbnis",
               "CREM": "Einäscherung"},
        "colon": ":", "gen": "Generation {g}", "no": "Nr. {n}",
        "f": ("Vater", "des Vaters"), "m": ("Mutter", "der Mutter"), "order": "genitive",
        "also": "Steht auch als: {path}",
        "note_adopt": "Kein leiblicher Elternteil: Die Datei nennt eine Adoptiv- oder Pflegefamilie.",
        "note_disp": "Die Datei markiert die Verbindung zu diesem Elternteil als strittig.",
        "note_skip": "Die Datei nennt andere Eltern (adoptiv oder strittig). Sie sind nicht gezeichnet.",
        "note_more": "Die Datei kennt die Eltern dieser Person. Sie passen nicht auf das Plakat.",
        "centre": "Person in der Mitte", "print": "Drucken",
        "hint": "Zeigen oder tippen Sie auf ein Feld. Tasten: Tab, Pfeiltasten, Esc.",
        "empty": "Für diese Person sind keine Eltern verzeichnet.",
        "disproven": "Die Datei markiert die Verbindung zu den eingetragenen Eltern als widerlegt.",
        "date": "{month} {year}",
    },
    "lv": {
        "kicker": "DZIMTAS KOKS", "title": "Senči: {name}", "title_private": "Senči",
        "s_anc": "Zināmi senči: {n}", "s_gen": "Paaudzes: {n}", "s_year": "Agrākais gads: {n}",
        "s_sur": "Uzvārdi: {n}", "s_priv": "Privāti: {n}",
        "how": "Kā lasīt",
        "how1": "Sāciet ar personu centrā. Katrs aplis ir vienu paaudzi senāks.",
        "how2": "Tēva puse ir pa kreisi, mātes puse pa labi.",
        "how3": "Jo platāks sektors, jo vairāk zināmu senču aiz tā.",
        "how_q": "? apzīmē nezināmu tēvu vai māti: šeit līnija beidzas.",
        "how_dup": "Skaitlis aplītī apzīmē senci, kas kopā ar savu līniju stāv vairākās vietās: "
                   "precējušies radinieki.",
        "how_priv": "„Privāts”: dzīva persona, persona bez datumiem vai ieraksts ar atzīmi „konfidenciāls”. Dati netiek drukāti.",
        "how_dash": "Raustīta mala: adoptētāji vai apstrīdēta saikne.",
        "how_ties": "Raustīta mala: asinsradniecība nav norādīta (adoptētāji, audžuģimene, patēvs, pamāte) vai apstrīdēta saikne.",
        "how_more": "Bultiņa pie malas: datnē ir senākas paaudzes.",
        "how_dot": "Punkts: vārds šajā formātā neietilpst. Drukājiet lielāku vai lasiet ekrānā.",
        "how_brief": "Kur maz vietas, „ap” var būt kristības, bet pēdējais gads apbedīšana vai kremācija.",
        "surnames": "Uzvārdi", "more": "un vēl {n}",
        "private": "Privāts", "noname": "Vārds nav zināms", "unknown": "nav zināms",
        "abt": "ap {y}", "bef": "pirms {y}", "aft": "pēc {y}", "between": "starp {a} un {b}",
        "b": "dz. {y}", "d": "m. {y}",
        "ev": {"BIRT": "Dzimšana", "CHR": "Kristības", "BAPM": "Kristības", "DEAT": "Nāve", "BURI": "Apbedīšana",
               "CREM": "Kremācija"},
        "colon": ":", "gen": "{g}. paaudze", "no": "Nr. {n}",
        "f": ("tēvs", "tēva"), "m": ("māte", "mātes"), "order": "possessive",
        "also": "Stāv arī kā: {path}",
        "note_adopt": "Nav miesīgs tēvs vai māte: datne norāda adoptētāju vai audžuģimeni.",
        "note_disp": "Datne šo saikni ar vecāku atzīmē kā apstrīdētu.",
        "note_skip": "Datne nosauc citus vecākus (adoptētājus vai apstrīdētus). Tie nav attēloti.",
        "note_more": "Datne zina šīs personas vecākus. Plakātā tie neietilpst.",
        "centre": "Persona centrā", "print": "Drukāt",
        "hint": "Novietojiet kursoru virs sektora vai pieskarieties tam. Taustiņi: Tab, bultiņas, Esc.",
        "empty": "Šai personai datnē vecāki nav ierakstīti.",
        "disproven": "Datne saikni ar ierakstītajiem vecākiem atzīmē kā atspēkotu.",
        "date": "{year}. gada {month}",
    },
    "es": {
        "kicker": "ÁRBOL GENEALÓGICO", "title": "Antepasados de {name}", "title_private": "Antepasados",
        "s_anc": "Antepasados conocidos: {n}", "s_gen": "Generaciones: {n}", "s_year": "Año más antiguo: {n}",
        "s_sur": "Apellidos: {n}", "s_priv": "Privados: {n}",
        "how": "Cómo leerlo",
        "how1": "Empiece por la persona del centro. Cada anillo retrocede una generación.",
        "how2": "El lado del padre está a la izquierda; el de la madre, a la derecha.",
        "how3": "Cuanto más ancho es un sector, más antepasados conocidos hay detrás.",
        "how_q": "? indica un progenitor desconocido: ahí termina la línea.",
        "how_dup": "Un número en un círculo señala a un antepasado que aparece en varios lugares, con su línea: "
                   "se casaron parientes.",
        "how_priv": "«Privado»: una persona viva, una persona sin fechas o un registro marcado como confidencial. No se imprimen datos.",
        "how_dash": "Borde discontinuo: padres adoptivos o un vínculo en disputa.",
        "how_ties": "Borde discontinuo: sin vínculo biológico indicado (padres adoptivos o de acogida, padrastro, madrastra) o un vínculo en disputa.",
        "how_more": "Flecha en el borde: el archivo conoce generaciones anteriores.",
        "how_dot": "Un punto: el nombre no cabe en este tamaño de papel. Imprima más grande o léalo en pantalla.",
        "how_brief": "Si falta espacio, «h.» puede ser un bautismo y el último año un entierro o una cremación.",
        "surnames": "Apellidos", "more": "y {n} más",
        "private": "Privado", "noname": "Nombre desconocido", "unknown": "desconocido",
        "abt": "h. {y}", "bef": "ant. {y}", "aft": "post. {y}", "between": "entre {a} y {b}",
        "b": "n. {y}", "d": "m. {y}",
        "ev": {"BIRT": "Nacimiento", "CHR": "Bautismo", "BAPM": "Bautismo", "DEAT": "Defunción", "BURI": "Entierro",
               "CREM": "Cremación"},
        "colon": ":", "gen": "Generación {g}", "no": "n.º {n}",
        "f": ("padre", "del padre"), "m": ("madre", "de la madre"), "order": "genitive",
        "also": "Aparece también como: {path}",
        "note_adopt": "No es progenitor biológico: el archivo indica una familia adoptiva o de acogida.",
        "note_disp": "El archivo marca el vínculo con este progenitor como disputado.",
        "note_skip": "El archivo nombra a otros padres (adoptivos o en disputa). No están dibujados.",
        "note_more": "El archivo conoce a los padres de esta persona. No caben en el póster.",
        "centre": "Persona del centro", "print": "Imprimir",
        "hint": "Pase el cursor o toque un sector. Teclas: Tab, flechas, Esc.",
        "empty": "El archivo no registra padres para esta persona.",
        "disproven": "El archivo marca el vínculo con los padres registrados como refutado.",
        "date": "{month} de {year}",
    },
    "fr": {
        "kicker": "ARBRE GÉNÉALOGIQUE", "title": "Ancêtres de {name}", "title_private": "Ancêtres",
        "s_anc": "Ancêtres connus\u00a0: {n}", "s_gen": "Générations\u00a0: {n}",
        "s_year": "Année la plus ancienne\u00a0: {n}", "s_sur": "Noms de famille\u00a0: {n}",
        "s_priv": "Privés\u00a0: {n}",
        "how": "Comment lire",
        "how1": "Partez de la personne au centre. Chaque anneau remonte d’une génération.",
        "how2": "Le côté du père est à gauche, celui de la mère à droite.",
        "how3": "Plus un secteur est large, plus il y a d’ancêtres connus derrière lui.",
        "how_q": "? marque un parent inconnu\u00a0: la lignée s’arrête là.",
        "how_dup": "Un nombre dans un cercle marque un ancêtre présent à plusieurs endroits, avec sa lignée\u00a0: "
                   "des parents se sont mariés entre eux.",
        "how_priv": "«\u00a0Privé\u00a0»\u00a0: une personne vivante, une personne sans dates ou une fiche marquée confidentielle. "
                    "Aucune donnée n’est imprimée.",
        "how_dash": "Bord en pointillés\u00a0: parents adoptifs ou lien contesté.",
        "how_ties": "Bord en pointillés\u00a0: aucun lien biologique indiqué (parents adoptifs ou d’accueil, beau-parent) ou lien contesté.",
        "how_more": "Flèche au bord\u00a0: le fichier connaît des générations plus anciennes.",
        "how_dot": "Un point\u00a0: le nom ne tient pas à ce format. Imprimez plus grand ou lisez-le à l’écran.",
        "how_brief": "Si la place manque, «\u00a0v.\u00a0» peut être un baptême et la dernière année une inhumation ou une crémation.",
        "surnames": "Noms de famille", "more": "et {n} autres",
        "private": "Privé", "noname": "Nom inconnu", "unknown": "inconnu",
        "abt": "v. {y}", "bef": "av. {y}", "aft": "ap. {y}", "between": "entre {a} et {b}",
        "b": "n. {y}", "d": "m. {y}",
        "ev": {"BIRT": "Naissance", "CHR": "Baptême", "BAPM": "Baptême", "DEAT": "Décès", "BURI": "Inhumation",
               "CREM": "Crémation"},
        "colon": "\u00a0:", "gen": "Génération {g}", "no": "n° {n}",
        "f": ("père", "du père"), "m": ("mère", "de la mère"), "order": "genitive",
        "also": "Figure aussi comme\u00a0: {path}",
        "note_adopt": "Pas un parent biologique\u00a0: le fichier indique une famille adoptive ou d’accueil.",
        "note_disp": "Le fichier marque le lien avec ce parent comme contesté.",
        "note_skip": "Le fichier nomme d’autres parents (adoptifs ou contestés). Ils ne sont pas dessinés.",
        "note_more": "Le fichier connaît les parents de cette personne. Ils ne tiennent pas sur l’affiche.",
        "centre": "Personne au centre", "print": "Imprimer",
        "hint": "Survolez ou touchez un secteur. Clavier\u00a0: Tab, flèches, Échap.",
        "empty": "Le fichier ne donne pas de parents pour cette personne.",
        "disproven": "Le fichier marque le lien avec les parents enregistrés comme réfuté.",
        "date": "{month} {year}",
    },
}

# ---------------------------------------------------------------------------------------------- width of text
# Advance widths in thousandths of an em, measured in Georgia Bold and in Arial. The other fonts of the two
# stacks are as wide or narrower, except DejaVu Serif, which the safety factor covers.

_GB_ASCII = (
    254, 376, 510, 703, 641, 879, 799, 269, 447, 447, 482, 703, 328, 379, 328, 472, 701, 490, 626, 625, 649, 599,
    648, 554, 676, 648, 367, 367, 703, 703, 703, 548, 967, 758, 757, 715, 834, 721, 671, 807, 913, 446, 595, 817,
    686, 1023, 839, 820, 701, 820, 797, 649, 684, 833, 762, 1126, 809, 732, 689, 447, 472, 447, 703, 703, 500, 596,
    646, 531, 663, 572, 393, 577, 680, 354, 346, 632, 344, 1016, 690, 636, 658, 648, 520, 513, 397, 677, 567, 863,
    588, 562, 525, 500, 388, 500, 703)
_GB_CYR = (
    758, 748, 757, 658, 801, 721, 1129, 677, 921, 921, 799, 835, 1023, 913, 820, 900, 701, 715, 684, 728, 912, 809,
    901, 832, 1289, 1289, 864, 1104, 734, 730, 1181, 792, 596, 625, 619, 498, 615, 572, 891, 540, 717, 717, 640,
    657, 803, 710, 636, 699, 658, 531, 546, 562, 875, 588, 702, 667, 989, 992, 681, 915, 593, 546, 937, 639)
_AR_ASCII = (
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556,
    556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667,
    556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556,
    556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722,
    500, 500, 500, 334, 260, 334, 584)
_AR_CYR = (
    667, 656, 667, 542, 677, 667, 923, 604, 719, 719, 583, 656, 833, 722, 778, 719, 667, 722, 611, 635, 760, 667,
    740, 667, 917, 938, 792, 885, 656, 719, 1010, 722, 556, 573, 531, 365, 583, 556, 669, 458, 559, 559, 438, 583,
    688, 552, 556, 542, 556, 500, 458, 500, 823, 500, 573, 521, 802, 823, 625, 719, 521, 510, 750, 542)
_GB_MORE = {
    "Ł": 686, "ł": 344, "Ø": 820, "ø": 636, "Đ": 834, "đ": 663, "ß": 658, "Æ": 1070, "æ": 857, "Œ": 1101, "œ": 938,
    "Þ": 708, "þ": 645, "ð": 638, "ı": 354, "ď": 826, "ľ": 507, "Ħ": 913, "ħ": 680, "Ŋ": 839, "ŋ": 681, "–": 703,
    "—": 928, "‘": 269, "’": 269, "“": 519, "”": 519, "„": 519, "…": 942, "†": 482, "№": 1279, "«": 610, "»": 610,
    "·": 338, "°": 420, "Ё": 721, "ё": 572, "Є": 733, "є": 559, "І": 446, "і": 354, "Ї": 446, "ї": 354, "Ґ": 650,
    "ґ": 496, "Ў": 728, "ў": 562, "Љ": 1124, "љ": 882, "Њ": 1197, "њ": 932, "Ћ": 936, "ћ": 680, "Ђ": 884, "ђ": 670,
    "Џ": 901, "џ": 699, "Ѣ": 734, "ѣ": 593}
_AR_MORE = {
    "Ł": 556, "ł": 222, "Ø": 778, "ø": 611, "Đ": 722, "đ": 556, "ß": 611, "Æ": 1000, "æ": 889, "Œ": 1000, "œ": 944,
    "Þ": 667, "þ": 556, "ð": 556, "ı": 278, "ď": 615, "ľ": 292, "Ħ": 722, "ħ": 556, "Ŋ": 723, "ŋ": 556, "–": 556,
    "—": 1000, "‘": 222, "’": 222, "“": 333, "”": 333, "„": 333, "…": 1000, "†": 556, "№": 1073, "«": 556, "»": 556,
    "·": 333, "°": 400, "Ё": 667, "ё": 556, "Є": 719, "є": 510, "І": 278, "і": 222, "Ї": 278, "ї": 278, "Ґ": 489,
    "ґ": 411, "Ў": 635, "ў": 500, "Љ": 1057, "љ": 906, "Њ": 1010, "њ": 813, "Ћ": 854, "ћ": 556, "Ђ": 865, "ђ": 556,
    "Џ": 719, "џ": 552, "Ѣ": 778, "ѣ": 613}
SAFE = 1.04  # room for a font of the stack that runs wider than the table


@lru_cache(maxsize=None)
def _advance(ch: str, serif: bool) -> int:
    code = ord(ch)
    ascii_, cyrillic, more = (_GB_ASCII, _GB_CYR, _GB_MORE) if serif else (_AR_ASCII, _AR_CYR, _AR_MORE)
    if 32 <= code < 127:
        return ascii_[code - 32]
    if 0x410 <= code < 0x450:
        return cyrillic[code - 0x410]
    if ch in more:
        return more[ch]
    kind = unicodedata.category(ch)
    if kind in ("Mn", "Me", "Cf"):
        return 0  # an accent on the letter before it, or a mark without width
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 1000  # Chinese, Japanese, Korean and full-width forms
    base = unicodedata.normalize("NFD", ch)[0]
    if base != ch:
        return _advance(base, serif)  # an accent does not widen a letter
    if kind.startswith("Z"):
        return ascii_[0]
    if kind == "Lu":
        return 900 if serif else 780
    if kind.startswith("L") or kind == "Nd":
        return 720 if serif else 600
    return 800


@lru_cache(maxsize=None)
def em(text: str, face: str = "b") -> float:
    """Width of a text in em: b Georgia Bold, i Georgia Italic, s the sans face."""
    if face == "s":
        return sum(_advance(ch, False) for ch in text) / 1000
    width = sum(_advance(ch, True) for ch in text) / 1000
    return width * 0.92 if face == "i" else width


_BAD_CHARS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff\ufffe\uffff]")


def clean(text) -> str:
    """Drop the characters that XML does not take, and join the white space."""
    return " ".join(_BAD_CHARS.sub("", unicodedata.normalize("NFC", str(text))).split())


def esc(text) -> str:
    return html.escape(clean(text), quote=True)


def cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def mix(first: str, second: str, share: float) -> str:
    one, two = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (first, second))
    return "#" + "".join(f"{round(a + (b - a) * share):02x}" for a, b in zip(one, two))


def short(text: str, limit: int = 60) -> str:
    """Cut a very long name, so a line of the poster stays on the paper. The sector itself still tells the whole name."""
    return text if len(text) <= limit else text[:limit - 1] + "…"


# ------------------------------------------------------------------------------------------------ GEDCOM facts

_RANGE = re.compile(r"(?:BET|BETWEEN)\b(.*?)\bAND\b(.*)|FROM\b(.*?)\bTO\b(.*)", re.I | re.S)
_YEAR = re.compile(r"(?<![\d/])(\d{3,4})(?:/\d{1,4})?(?!\d)")
_PAIR = re.compile(r"(\d{4})\s*[-–/]\s*(\d{4})\b")


def read_date(value: str):
    """Return (qualifier, year, second year) of a DATE. The qualifier is '', abt, bef, aft, from, to or bet."""
    text = re.sub(r"(?<!\d)0{2,3}\d(?!\d)", "", CALENDAR.sub(" ", clean(value))).strip()  # 0000 is no year
    if not text or re.search(r"\bB\.?\s?C\b", text, re.I) or OTHER_CALENDAR.search(value.upper()):
        return None
    span = _RANGE.match(text)
    if span:
        first, second = (_YEAR.search(part or "") for part in (span.group(1) or span.group(3),
                                                               span.group(2) or span.group(4)))
        if first and second and first.group(1) != second.group(1):
            return "bet", int(first.group(1)), int(second.group(1))
        year = first or second
        return ("abt", int(year.group(1)), None) if year else None
    pair = _PAIR.match(text)
    if pair and pair.group(1) != pair.group(2):
        return "bet", int(pair.group(1)), int(pair.group(2))
    year = _YEAR.search(text)
    if not year:
        return None
    word = qualifier(value)
    return "abt" if word in ("CAL", "EST", "INT") else word.lower(), int(year.group(1)), None


def _place(event) -> str:
    place = event.first("PLAC")
    parts = [part.strip() for part in clean(place.value).split(",")] if place else []
    return ", ".join(part for part in parts if part)


def life_event(person, tags, death=False):
    """Return the first event with a year, else the first with a place or a year of another calendar."""
    spare = None
    # A baptism would tell the year of a birth that the file marks as private. The same holds for a burial and a death.
    alone = any(restricted(event) or denied(event) for event in person.find(tags[0]))
    for tag in tags[:1] if alone else tags:
        for event in person.find(tag):
            if restricted(event) or (death or tag != tags[0]) and denied(event) or death and tag != tags[0] and not buried(person, event):
                continue
            when = next((got for got in (read_date(line.value) for line in event.find("DATE")) if got), None)
            other = next((line.value for line in event.find("DATE") if other_year(line.value, "en")), "")
            dual = dual_years(" ".join(line.value for line in event.find("DATE")))
            found = {"tag": tag, "when": when, "place": _place(event), "other": other, "dual": dual}
            if when:
                return found
            if (found["place"] or other) and spare is None:
                spare = found
    return spare


def name_parts(person) -> list:
    """Return the words of the first name line with their part: g given, s surname, x suffix."""
    line = person.first("NAME")
    if line is None:
        return []
    value = clean(line.value)
    cut = re.match(r"([^/]*)/([^/]*)/?(.*)", value)
    given, surname, rest = cut.groups() if cut else (value, "", "")
    if not (given.strip() or surname.strip() or rest.strip()):
        given, surname = " ".join(map(clean, line.values("GIVN"))), " ".join(map(clean, line.values("SURN")))
        rest = " ".join(map(clean, line.values("NSFX")))
    after = "g" if not given.strip() else "x"  # "/Surname/ Given" keeps its order
    words = [(w, "g") for w in given.split()] + [(w, "s") for w in surname.split()] + [
        (w.strip("/"), after) for w in rest.split() if w.strip("/")]
    return words if any(ch.isalnum() for word, _ in words for ch in word) else []


class Person:
    __slots__ = ("words", "name", "surname", "sex", "birth", "death", "hidden")


# What the summary calls a link that is no birth link.
KINDS = {"Adopted": "adopted", "Foster": "foster", "Stepparent": "step", "Nonbirth": "no birth link recorded", "Challenged": "challenged"}

# The marks of a parent whom the chart leaves out, each with the words for the summary.
OUT = {"Disproven": "disproven", "Loop": "no birth link and makes a loop"}


class Source:
    """The people and families of one file."""

    def __init__(self, people: dict, families: dict, show_living: bool, typed: str = ""):
        self.people, self.families, self.show_living = people, families, show_living
        self.typed = typed  # the ID from the command line, which a message can repeat
        # A program can name a link in the family, in the person, or in both.
        self.child_in, self.partner_in = defaultdict(dict), defaultdict(list)
        for family in families.values():
            for ref in family.values("CHIL"):
                self.child_in[ref][family.xref] = family
        for ref, record in people.items():
            for value in record.values("FAMS"):
                self.partner_in[value].append(ref)
        self._facts, self._choice = {}, {}
        self.closing = set()  # the (parent, child, family) links that are no birth links and make a loop
        self.notes = []  # what the printed summary says about parent families and loops

    def facts(self, ref: str) -> Person:
        """What the poster may say about a person. A hidden person carries no fact at all."""
        if ref in self._facts:
            return self._facts[ref]
        record, person = self.people[ref], Person()
        person.hidden = private(record, self.show_living)
        person.words, person.name, person.surname, person.sex, person.birth, person.death = [], None, None, "", None, None
        if not person.hidden:
            sex = record.first("SEX")
            person.sex = sex.value.strip().upper()[:1] if sex else ""
            person.words = name_parts(record)
            person.name = " ".join(word for word, _ in person.words) or None
            person.surname = " ".join(word for word, part in person.words if part == "s") or None
            person.birth = life_event(record, ("BIRT", "CHR", "BAPM"))
            person.death = life_event(record, ("DEAT", "BURI", "CREM"), death=True)
        self._facts[ref] = person
        return person

    def label(self, ref: str) -> str:
        """The ID, with the name when the person may be shown. For the printed summary only."""
        person = self.facts(ref)
        return f"{self.sign(ref)} (private)" if person.hidden else f"{ref} {person.name or '(no name)'}"

    def sign(self, ref: str) -> str:
        """The ID, or the line of a hidden person: an ID can hold a name."""
        return f"line {self.people[ref].line_no}" if self.facts(ref).hidden and ref != self.typed else ref

    def home(self, family, more: str = "") -> str:
        """The ID of a family, or its line when somebody in it is hidden."""
        members = {link.value.strip() for tag in ("CHIL", "HUSB", "WIFE", "PART", "_PARTNER") for link in family.find(tag)}
        members.update(self.partner_in.get(family.xref, ()))
        return family_label(family, any(ref not in self.people or ref != self.typed and self.facts(ref).hidden for ref in members), more)

    # -- parent families

    def homes(self, ref: str) -> dict:
        """Return the parent families that the file names for a person."""
        # Some programs name the adoptive family in the event only.
        events = {} if self.facts(ref).hidden else adoptions(self.people[ref])
        return {family.xref: family for family in [
            *(self.families.get(value) for value in self.people[ref].values("FAMC")), *self.child_in.get(ref, {}).values(),
            *map(self.families.get, events)] if family is not None}

    def cut_loops(self) -> bool:
        """Find the foster, adoptive and step links that make a loop. Return True if the chart has to leave some out."""
        homes = {ref: {key: (family, list(self.partners(family, ref)), self._lines(ref, family) or [])
                       for key, family in self.homes(ref).items() if self._links(ref, family)[1] != "disproven"} for ref in self.people}
        links = [(parent, ref, key) for ref, found in homes.items() for key, (_, parents, _) in found.items() for parent in parents]
        loose = set().union(*(no_birth_links(self.people[ref], homes[ref], self.people) for ref in in_loops(links)))
        self.closing = set(closing_links(links, loose))
        if self.closing:
            self._choice, self.notes = {}, []
        return bool(self.closing)

    def _lines(self, ref: str, family):
        return asserted([line for line in family.find("CHIL") if line.value.strip() == ref]
                        + [link for link in self.people[ref].find("FAMC") if link.value.strip() == family.xref])

    def _links(self, ref: str, family):
        """Return the mark of the link to each parent, what the summary calls these links, and whether PEDI says birth."""
        record = self.people[ref]
        links = self._lines(ref, family)
        if links is None:
            return {}, "disproven", False
        birth = any(line.value.strip() and not tie_mark(line) for link in links for line in link.find("PEDI"))
        # A confidential adoption helps to choose the family, and the poster does not tell it.
        marks, known = (tie_marks(links, family, self.partners(family, ref), self.people, adoptions(record, secret).get(family.xref, ()))
                        for secret in (False, True))
        if all(mark == "Disproven" for mark in marks.values()):
            return {}, "disproven", False
        closing = [parent for parent in marks if (parent, ref, family.xref) in self.closing]
        if closing and all(marks[parent] == "Disproven" or parent in closing for parent in marks):
            return {}, "no birth link, makes a loop", False
        for parent in closing:
            marks[parent] = known[parent] = "Loop"
        kinds = [", ".join(KINDS[key] for key in mark.split(", ")) for mark in dict.fromkeys(known.values()) if mark not in ("", *OUT)]
        return marks, " and ".join(kinds) or "birth", birth

    def parents(self, ref: str):
        """Return father, mother, flags and skipped for the family that the chart follows. The flags give the mark of each
        parent whom the file does not call a birth parent."""
        if ref in self._choice:
            return self._choice[ref]
        found = {key: (family, *self._links(ref, family)) for key, family in self.homes(ref).items()}
        births = [item for item in found.values() if item[2] == "birth"]
        others = [item for item in found.values() if item[2] not in ("birth", "disproven", "no birth link, makes a loop")]
        # A family with one birth parent comes before a disputed one, and that before the rest.
        others.sort(key=lambda item: (all(item[1].values()), item[2] != "challenged"))
        chosen = next((item for item in births if item[3]), births[0] if births else others[0] if others else None)
        flags = {parent: mark for parent, mark in chosen[1].items() if mark not in ("", *OUT)} if chosen is not None else {}
        who = self.label(ref)
        rest = [f"{self.home(family)} ({kind})" for family, _, kind, _ in found.values() if chosen is None or family is not chosen[0]]
        also = f" Not followed: {', '.join(rest)}." if rest else ""
        if self.facts(ref).hidden:  # An adoption or a foster home is a private fact.
            if rest and chosen is not None:
                self.notes.append(f"{who}: the file names more than one parent family. The chart follows {self.home(chosen[0])}.")
        elif chosen is None and found:
            self.notes.append(f"{who}: no parent family is followed. The file gives {', '.join(rest)}.")
        elif flags and all(chosen[1].values()):
            self.notes.append(f"{who}: no birth family. The chart follows {self.home(chosen[0])} ({chosen[2]}) "
                              f"with a dashed edge.{also}")
        elif flags:
            self.notes.append(f"{who}: one parent in {self.home(chosen[0])} is no birth parent ({chosen[2]}), and has a dashed edge.{also}")
        elif rest:
            twice = sum(1 for item in births if item[3] == chosen[3]) > 1
            why = "the first of the birth families" if twice else "PEDI birth" if chosen[3] else "the birth family"
            self.notes.append(f"{who}: the chart follows {self.home(chosen[0])} ({why}).{also}")
        father, mother = self.couple(chosen[0], ref) if chosen is not None else (None, None)
        for reason in OUT if chosen is not None else ():
            if reason in chosen[1].values():
                father, mother = (None if chosen[1].get(parent) == reason else parent for parent in (father, mother))
                if not self.facts(ref).hidden:
                    self.notes.append(f"{who}: the link to one parent in {self.home(chosen[0])} is {OUT[reason]}. The chart leaves this parent out.")
        skipped = "disproven" if found and all(item[2] == "disproven" for item in found.values()) else bool(rest)
        if self.facts(ref).hidden:
            flags, skipped = {}, False
        self._choice[ref] = (father, mother, flags, skipped)
        return self._choice[ref]

    def partners(self, family, child: str) -> dict:
        """Return the parents that a family or the people name, each with the sex that the word HUSB or WIFE gives."""
        named = {}
        for tag, sex in (("HUSB", "M"), ("WIFE", "F"), ("PART", ""), ("_PARTNER", "")):
            for ref in family.values(tag):
                named.setdefault(ref, sex)
        for ref in self.partner_in.get(family.xref, ()):
            named.setdefault(ref, "")
        return {ref: sex for ref, sex in named.items() if ref in self.people and ref != child}

    def couple(self, family, child: str):
        """Return the father and the mother of a family. The sex decides, then the word of the file, HUSB or WIFE."""
        named = self.partners(family, child)
        couple = list(named)
        if len(couple) > 2:
            raise ValueError(f"{self.home(family, f' (line {family.line_no})')} has more than two partners. Give each couple a family of its own.")
        sexes = [self.facts(ref).sex if self.facts(ref).sex in ("M", "F") else named[ref] for ref in couple]
        if len(couple) == 1:
            couple.insert(0 if sexes[0] == "F" else 1, None)
        elif sexes and sexes[0] != sexes[1] and (sexes[0] == "F" or sexes[1] == "M"):
            couple.reverse()
        return tuple(couple) or (None, None)


# -------------------------------------------------------------------------------------------------- the chart

class Cell:
    """One place of the chart: a person, or the open space of a parent who is not known."""

    __slots__ = ("ahn", "gen", "ref", "father", "mother", "a0", "a1", "leaves", "more", "link", "mark", "twins",
                 "label", "fill", "skipped", "head")

    def __init__(self, ahn: int, gen: int, ref):
        self.ahn, self.gen, self.ref = ahn, gen, ref
        self.father = self.mother = None
        self.a0 = self.a1 = 0.0
        self.leaves, self.more, self.link, self.mark, self.twins = 1, False, None, 0, []
        self.label, self.fill, self.skipped, self.head = None, BG, False, False

    @property
    def known(self) -> bool:
        return self.ref is not None

    @property
    def parents(self) -> list:
        return [cell for cell in (self.father, self.mother) if cell is not None]


class Label:
    __slots__ = ("mode", "size", "lines", "years", "year_size", "level", "centre", "flip", "face", "box", "corner")


ASCENT, DESCENT, LEAD, YEAR_SCALE = 0.80, 0.22, 1.14, 0.74


def stack(count: int, size: float, year_size: float):
    """Baselines of the name lines and of the year line, measured from the top of the block, and its height."""
    lines = [ASCENT * size + i * LEAD * size for i in range(count)]
    if not year_size:
        return lines, None, lines[-1] + DESCENT * size
    year_line = lines[-1] + 0.36 * size + 0.72 * year_size
    return lines, year_line, year_line + 0.14 * year_size


def largest(fits, top: float, bottom: float) -> float:
    """The largest size between bottom and top that fits, or 0."""
    if fits(top):
        return top
    if top <= bottom or not fits(bottom):
        return 0.0
    for _ in range(13):
        middle = (top + bottom) / 2
        if fits(middle):
            bottom = middle
        else:
            top = middle
    return bottom


_VOWELS = frozenset("aeiouyаеёиоуыэюяіїєαεηιουω")
_PAIRS = ("ch", "cz", "sz", "rz", "dz", "dž", "dź", "dż", "sh", "th", "ph", "ck", "qu", "gh", "tz")


def _sounds(word: str) -> list:
    """The sounds of a word as (place of the first letter, is a vowel). Two letters for one sound stay whole."""
    sounds, index = [], 0
    while index < len(word):
        letter = word[index].lower()
        if letter in "ьъ'’" and sounds:  # belongs to the letter before
            index += 1
            continue
        pair = word[index:index + 2].lower() in _PAIRS
        vowel = not pair and letter not in "йў" and unicodedata.normalize("NFD", letter)[0] in _VOWELS
        sounds.append((index, vowel))
        index += 2 if pair else 1
    return sounds


@lru_cache(maxsize=None)
def syllables(word: str) -> tuple:
    """A long word in two or three parts, cut between syllables: for a line that must break inside the word."""
    letters = len(word)
    if letters < 8:
        return (word,)
    sounds, breaks = _sounds(word), []
    for index in range(1, len(sounds)):
        at = sounds[index][0]
        if at < 3 or letters - at < 3 or not (word[at - 1].isalpha() and word[at].isalpha()):
            continue
        before, here = sounds[index - 1][1], sounds[index][1]
        after = index + 1 < len(sounds) and sounds[index + 1][1]
        open_end = before and not here and after  # ma|ri
        closed_end = not before and not here and index >= 2 and sounds[index - 2][1]  # mar|ta
        if (open_end or closed_end) and any(vowel for _, vowel in sounds[index:]):
            breaks.append(at)
    if not breaks:
        return (word,)
    goals = (letters / 2,) if letters < 14 else (letters / 3, 2 * letters / 3)
    edges = [0] + sorted({min(breaks, key=lambda at: abs(at - goal)) for goal in goals}) + [letters]
    return tuple(word[a:b] for a, b in zip(edges, edges[1:]))


def pieces_of(words, soft: bool = False) -> list:
    """Split names into the pieces where a line may break: at spaces, and after a hyphen inside a long word.
    Each piece says how it joins the piece before: 0 with a space, 1 with nothing, 2 with nothing and with a
    hyphen when a line ends there. soft allows breaks inside long words, for a name that fits no other way."""
    pieces = []
    for word in words:
        parts = re.split(r"(?<=[-‐‑])", word) if len(word) > 9 else [word]
        parts = [part for part in parts if part]
        if any(len(part.strip("-‐‑")) < 3 for part in parts):
            parts = [word]
        glue = 0
        for part in parts:
            for index, chunk in enumerate(syllables(part) if soft else (part,)):
                pieces.append((chunk, 2 if index else glue))
            glue = 1
    return pieces


@lru_cache(maxsize=None)
def wrap(pieces: tuple, count: int, face: str):
    """Break the pieces into this many lines, with the widest line as narrow as it can be."""
    def join(first, last):
        line = "".join(("" if glue or not index else " ") + text for index, (text, glue) in enumerate(pieces[first:last]))
        return line + "-" if last < len(pieces) and pieces[last][1] == 2 else line
    if count > len(pieces) or math.comb(len(pieces) - 1, count - 1) * len(pieces) > 200_000:  # A name of hundreds of words.
        return None
    best, best_score = None, None
    for cuts in itertools.combinations(range(1, len(pieces)), count - 1):
        edges = (0, *cuts, len(pieces))
        lines = tuple(join(a, b) for a, b in zip(edges, edges[1:]))
        widths = [em(line, face) for line in lines]
        score = (round(max(widths), 3), sum(1 for cut in cuts if pieces[cut][1] == 2), round(sum(w * w for w in widths), 3))
        if best_score is None or score < best_score:
            best, best_score = lines, score
    return best


def initial(word: str) -> str:
    """Jean-Pierre becomes J.-P."""
    parts = [part for part in re.split(r"[-‐‑]", word) if part]
    letters = [next((ch for ch in part if ch.isalpha()), "") for part in parts]
    return "-".join(letter + "." for letter in letters if letter)


def name_forms(words) -> list:
    """The forms of a name from whole to short: all words, middle names as initials, given names as initials,
    the surname alone."""
    plain = [(word, part) for word, part in words if not re.fullmatch(r"[(\"“„«'‘].*[)\"”»'’]", word)]
    given = [index for index, (_, part) in enumerate(plain) if part == "g"]
    forms = [tuple(word for word, _ in words)]
    if len(given) > 1:
        forms.append(tuple(initial(word) if index in given[1:] else word for index, (word, _) in enumerate(plain)))
    if given and any(part == "s" for _, part in plain):
        forms.append(tuple(initial(word) if part == "g" else word for word, part in plain if part != "x"))
        forms.append(tuple(word for word, part in plain if part == "s"))
    elif len(given) > 1:
        forms.append((plain[given[0]][0],))
    unique = []
    for form in forms:
        form = tuple(word for word in form if word)
        if form and form not in unique:
            unique.append(form)
    return unique


LONG = 60  # A name with more letters can end in "…", so that it takes no room from the other names of its ring.


def ring_forms(person: Person) -> list:
    """The forms of a name in a sector. A very long name gets one more: its first letters."""
    forms = name_forms(person.words)
    if len(person.name) > LONG and len(" ".join(forms[-1])) > 20:
        forms.append(tuple(short(person.surname or person.name, 20).split()))
    return forms


class Chart:
    def __init__(self, source: Source, root: str, words: dict, paper: str, rings: int):
        self.source, self.root, self.T, self.paper = source, root, words, paper
        self.min_size = MIN_POINTS * 0.3528 / (PAPER[paper][0] / PAGE_W)
        self.cells = {}
        self.loops = set()
        self.limit = rings
        self.cells[1] = self.grow(root, 1, 0, frozenset([root]))
        if self.loops and source.cut_loops():
            self.cells, self.loops = {}, set()
            self.cells[1] = self.grow(root, 1, 0, frozenset([root]))
        self.people = [cell for cell in self.cells.values() if cell.known]
        self.rings = max(cell.gen for cell in self.cells.values())
        self.count_leaves(self.cells[1])
        self.find_twins()
        self.layout()
        self.colour()
        self.short = defaultdict(int)
        self.brief = False  # A sector shows its years without the words for a baptism or a burial.
        self.fit_labels()

    # -- the tree

    def grow(self, ref: str, ahn: int, gen: int, path: frozenset) -> Cell:
        cell = self.cells[ahn] = Cell(ahn, gen, ref)
        father, mother, flags, skipped = self.source.parents(ref)
        cell.skipped = not (father or mother) and skipped
        for parent in (father, mother):
            if parent in path and (ref, parent) not in self.loops:
                self.loops.add((ref, parent))
                self.source.notes.append(f"{self.source.label(parent)} is an ancestor of itself in the file, through "
                                         f"{self.source.sign(ref)}. The line stops there.")
        father, mother = (None if parent in path else parent for parent in (father, mother))
        if gen >= self.limit:
            cell.more = bool(father or mother)
            return cell
        if father or mother:
            for name, parent, number in (("father", father, 2 * ahn), ("mother", mother, 2 * ahn + 1)):
                if parent:
                    child = self.grow(parent, number, gen + 1, path | {parent})
                    child.link = flags.get(parent)
                else:
                    child = self.cells[number] = Cell(number, gen + 1, None)
                setattr(cell, name, child)
        return cell

    def alone(self) -> str:
        """The key of the words that tell why the centre has no parents."""
        skipped = self.cells[1].skipped
        return "disproven" if skipped == "disproven" else "note_skip" if skipped else "empty"

    def count_leaves(self, cell: Cell) -> int:
        if cell.parents:
            cell.leaves = max(1, sum(self.count_leaves(parent) for parent in cell.parents))
        else:
            cell.leaves = 1 if cell.known else 0
        return cell.leaves

    def find_twins(self) -> None:
        """Give one number to a person who stands in more than one place. The ancestors behind such a person
        repeat too, and they carry the number of the person who brought them."""
        places = defaultdict(list)
        for cell in sorted(self.people, key=lambda c: c.ahn):
            places[cell.ref].append(cell)
        self.marks = []  # (number, ref, places)
        for ref, cells in places.items():
            if len(cells) < 2:
                continue
            children = {self.cells[cell.ahn // 2].ref for cell in cells}
            child = self.cells[cells[0].ahn // 2]
            if len(children) == 1 and child.mark and len(places[child.ref]) == len(cells):
                number = child.mark
            else:
                number = len(self.marks) + 1
                self.marks.append((number, ref, len(cells)))
                for cell in cells:
                    cell.head = True
            for cell in cells:
                cell.mark, cell.twins = number, [other.ahn for other in cells if other is not cell]

    # -- rings and angles

    def set_radii(self, weights) -> None:
        centre = R_CENTRE[min(self.rings, 10)]
        room = R_OUT - centre - 4 - RING_GAP * max(0, self.rings - 1)
        unit = min(MAX_DEPTH, room / max(1e-9, sum(weights[1:])))
        self.r_centre, self.r_in, self.r_out = centre, [0.0], [centre]
        inner = centre + 4.0
        for ring in range(1, self.rings + 1):
            self.r_in.append(inner)
            self.r_out.append(inner + unit * weights[ring])
            inner = self.r_out[-1] + RING_GAP
        self.r_mid = [(a + b) / 2 for a, b in zip(self.r_in, self.r_out)]
        self.need = [(0.0, 0.0, 0.0, 0.0)]
        for ring in range(1, self.rings + 1):
            depth = self.r_out[ring] - self.r_in[ring]
            # One line along the spoke, with its padding, at the inner end of the sector.
            line = (1.02 * self.min_size + CELL_GAP + 3.2) * self.r_mid[ring] / (self.r_in[ring] + SPOKE_PAD) + 0.4
            hard = line if depth >= 66 else 58.0
            easy = 0.18 * 2 * math.pi * self.r_mid[ring] if ring == 1 else {2: 150.0, 3: 110.0, 4: 80.0}.get(
                ring, max(46.0, 4 * self.min_size + 6))
            self.need.append((hard, max(hard, easy), max(10.0, self.min_size + 3), 30.0))
        self.wide = {}
        for cell in self.people:
            if cell.gen:
                width = self.least(cell)
                if width is not None and width > self.need[cell.gen][0] + 0.5:
                    self.wide[cell.ahn] = width
        self.order = sorted(self.wide, key=lambda ahn: (self.cells[ahn].gen, ahn))
        self.floor = self.wide

    def least(self, cell: Cell):
        """The least width, at the middle radius, that shows the shortest form of a name in the smallest size:
        on arcs or along the spoke, in one to four lines. None when no width can."""
        ring, size = cell.gen, self.min_size
        r_in, r_out, r_mid = self.r_in[ring], self.r_out[ring], self.r_mid[ring]
        pad = min(9.0, max(2.0, 0.07 * (r_out - r_in)))
        reserve = 2 * (7.6 if cell.head else 4.6) + 1.5 if cell.mark else 0.0
        person = self.source.facts(cell.ref)
        if person.hidden or not person.words:
            form, face = (self.T["private"] if person.hidden else "N. N.",), "i"
        else:
            form, face = ring_forms(person)[-1], "b"
        pieces = tuple(pieces_of(form, True))
        best = None
        for count in (1, 2, 3, 4):
            lines = wrap(pieces, count, face)
            if lines is None:
                break
            long = max(em(line, face) for line in lines) * size * SAFE
            height = stack(count, size, 0.0)[2]
            start, end = r_in + min(pad, SPOKE_PAD), r_out - min(pad, SPOKE_PAD) - reserve
            widths = []
            if end > height / 2 and long <= math.sqrt(end * end - height * height / 4) - start:
                width = height + CELL_GAP + 3.2
                for _ in range(4):
                    width = (height + CELL_GAP + 2 * min(12.0, max(1.6, 0.045 * width))) * r_mid / start
                widths.append(width)
            if height <= r_out - r_in - 2 * pad - reserve:
                width = long + CELL_GAP + 3.2
                for _ in range(4):
                    width = (long + CELL_GAP + 2 * min(12.0, max(1.6, 0.045 * width))) * r_mid / (r_in + pad)
                widths.append(width)
            for width in widths:
                if best is None or width < best:
                    best = width
        return None if best is None else best * 1.03 + 0.6

    def demand(self, cell: Cell, ease: float, memo: dict) -> float:
        """The angle that a cell and the cells behind it ask for. ease runs from 0, the least that can be read,
        to 1, comfortable."""
        if cell.ahn in memo:
            return memo[cell.ahn]
        hard, easy, slot_hard, slot_easy = self.need[cell.gen]
        low, high = (hard, easy) if cell.known else (slot_hard, slot_easy)
        own = max(low + ease * (high - low), self.floor.get(cell.ahn, 0.0)) / self.r_mid[cell.gen]
        memo[cell.ahn] = max(own, sum(self.demand(parent, ease, memo) for parent in cell.parents))
        return memo[cell.ahn]

    def split(self, first: Cell, second: Cell, span: float, floor: float, memo: dict) -> float:
        """The share of a span for the first of two cells."""
        need_first, need_second = self.demand(first, self.ease, memo), self.demand(second, self.ease, memo)
        if not first.known or not second.known:
            slot, person_need = (first, need_second) if not first.known else (second, need_first)
            want = min(44.0 / self.r_mid[slot.gen], 0.3 * span)
            width = min(max(min(want, span - person_need), min(self.demand(slot, self.ease, memo), want)), span / 2)
            return width if slot is first else span - width
        one, two = first.leaves ** 0.78, second.leaves ** 0.78
        share = min(1 - floor, max(floor, one / (one + two))) * span
        if need_first + need_second <= span:
            return min(max(share, need_first), span - need_second)
        return span * need_first / (need_first + need_second)

    def place(self, cell: Cell, memo: dict) -> None:
        if not cell.parents:
            return
        span = cell.a1 - cell.a0
        width = self.split(cell.father, cell.mother, span, 0.16 if cell.gen <= 2 else 0.22, memo)
        cell.father.a0, cell.father.a1 = cell.a0, cell.a0 + width
        cell.mother.a0, cell.mother.a1 = cell.a0 + width, cell.a1
        for parent in cell.parents:
            self.place(parent, memo)

    def spread(self) -> None:
        root = self.cells[1]
        if not root.parents:
            return
        total = lambda ease: sum(self.demand(parent, ease, {}) for parent in root.parents)  # noqa: E731
        # Long names ask for more than the least width. When the circle cannot give that to all of them, the
        # rings near the centre come first.
        self.floor = self.wide
        if total(0.0) > 2 * math.pi:
            low, high = 0, len(self.order)
            while high - low > 1:
                middle = (low + high) // 2
                self.floor = {ahn: self.wide[ahn] for ahn in self.order[:middle]}
                low, high = (middle, high) if total(0.0) <= 2 * math.pi else (low, middle)
            self.floor = {ahn: self.wide[ahn] for ahn in self.order[:low]}
        self.ease = 1.0
        if total(1.0) > 2 * math.pi:
            low, high = 0.0, 1.0
            for _ in range(24):
                middle = (low + high) / 2
                low, high = (middle, high) if total(middle) <= 2 * math.pi else (low, middle)
            self.ease = low
        memo = {}
        self.dense = total(self.ease) > 2 * math.pi + 1e-6
        width = self.split(root.father, root.mother, 2 * math.pi, 0.18, memo)
        # Angles run clockwise from the bottom. The father is centred on the left, the mother on the right.
        root.father.a0, root.father.a1 = math.pi / 2 - width / 2, math.pi / 2 + width / 2
        root.mother.a0, root.mother.a1 = root.father.a1, root.father.a0 + 2 * math.pi
        for parent in root.parents:
            self.place(parent, memo)

    def layout(self) -> None:
        """Two rounds: rings of one depth first, then deeper rings where most sectors are narrow, because a
        narrow sector holds its name along the spoke."""
        weights = [1.0] * (self.rings + 1)
        self.dense, self.ease = False, 1.0
        for _ in range(2):
            self.set_radii(weights)
            self.spread()
            for ring in range(1, self.rings + 1):
                widths = [(c.a1 - c.a0) * self.r_mid[ring] for c in self.people if c.gen == ring]
                narrow = sum(1 for width in widths if width < 80) / max(1, len(widths))
                weights[ring] = 1.0 + NARROW_GAIN * narrow
        self.set_radii(weights)
        self.spread()

    # -- colour

    def colour(self) -> None:
        branch = {}
        for cell in self.cells.values():
            if cell.gen >= 2:
                branch[cell.ahn] = (cell.ahn >> (cell.gen - 2)) & 3
        self.legend = []  # (palette, ahn of the person who heads the branch)
        heads = [self.cells[n] for n in (4, 5, 6, 7) if n in self.cells and self.cells[n].known]
        for head in heads:
            self.legend.append((head.ahn - 4, head.ahn))
        deep = [head for head in heads if head.parents]
        if len(deep) == 1 and len(self.people) >= 10:
            # One grandparent holds nearly the whole chart: lend the palettes that stand free to the lines of
            # that grandparent's mother and of the father's mother.
            free = [n for n in range(4) if n not in {head.ahn - 4 for head in heads}]
            for number in (2 * deep[0].ahn + 1, 4 * deep[0].ahn + 1):
                head = self.cells.get(number)
                if head is not None and head.known and free:
                    palette = free.pop(0)
                    self.legend.append((palette, number))
                    for cell in self.cells.values():
                        if cell.gen >= head.gen and cell.ahn >> (cell.gen - head.gen) == number:
                            branch[cell.ahn] = palette
        self.legend.sort()
        for cell in self.cells.values():
            if cell.gen == 0:
                continue
            if cell.gen == 1:
                cell.fill = RING_ONE[cell.ahn - 2]
            else:
                palette = PALETTES[branch[cell.ahn]]
                step = (cell.gen - 2) * (6 / (self.rings - 2) if self.rings > 8 else 1.0)
                low = min(6, int(step))
                cell.fill = mix(palette[low], palette[min(6, low + 1)], step - low)
            if cell.known and self.source.facts(cell.ref).hidden:
                cell.fill = mix(cell.fill, BG, 0.5)

    # -- words

    def side(self, ahn: int) -> str:
        cell = self.cells.get(ahn)
        sex = self.source.facts(cell.ref).sex if cell is not None and cell.known else ""
        return {"M": "f", "F": "m"}.get(sex, "m" if ahn % 2 else "f")

    def path(self, ahn: int) -> str:
        """The way from the centre in words: mother's father's mother."""
        steps = []
        while ahn > 1:
            steps.append(self.side(ahn))
            ahn //= 2
        steps.reverse()
        if not steps:
            return self.T["centre"]
        if self.T["order"] == "possessive":
            return " ".join([self.T[step][1] for step in steps[:-1]] + [self.T[steps[-1]][0]])
        return " ".join([self.T[steps[-1]][0]] + [self.T[step][1] for step in reversed(steps[:-1])])

    def year(self, event, short: bool, words: bool = True):
        if not event or not event["when"]:
            return other_year(event["other"], self.T["lang"]) if event and not short else None
        qualifier, first, second = event["when"]
        if qualifier == "bet":
            if not short:
                return self.T["between"].format(a=event["dual"].get(first, first), b=event["dual"].get(second, second))
            qualifier, first = "abt", (first + second) // 2
        church = CHURCH.get(event["tag"]) if short else None
        if church == "bap" and not words:
            qualifier = qualifier or "abt"
        first = event["dual"].get(first, str(first))
        text = self.T[qualifier].format(y=first) if qualifier else first
        return f'{LANGUAGES[self.T["lang"]][church]} {text}' if church and words else text

    def lifespan(self, person: Person, words: bool = True):
        """The years under a name. Without `words` a baptism is "c." and a burial a plain last year: this form is shorter."""
        born, died = self.year(person.birth, True, words), self.year(person.death, True, words)
        if born and died:
            return f"{born}–{died}"
        event, year, key = (person.birth, born, "b") if born else (person.death, died, "d")
        if year and event["tag"] in CHURCH and (words or event is person.death):
            return year if words else f"–{year}"
        return self.T[key].format(y=year) if year else None

    def tip(self, cell: Cell):
        """The heading and the lines that the reader sees for one place."""
        T, lines = self.T, []
        way = cap(self.path(cell.ahn))
        if not cell.known:
            return "?", [f"{way}{T['colon']} {T['unknown']}"]
        person = self.source.facts(cell.ref)
        head = T["private"] if person.hidden else person.name or T["noname"]
        for event in (person.birth, person.death):
            if event:
                text = ", ".join(part for part in (self.year(event, False), event["place"]) if part)
                lines.append(f"{T['ev'][event['tag']]}{T['colon']} {text}")
        lines.append(way)
        if cell.gen:
            lines.append(f"{T['gen'].format(g=cell.gen)} · {T['no'].format(n=cell.ahn)}")
        for other in cell.twins:
            lines.append(T["also"].format(path=self.path(other)))
        for key in cell.link.split(", ") if cell.link else ():
            if key in ("Foster", "Stepparent"):
                lines.append(f"{T['note_adopt'].partition(':')[0]}: {T[key]}.")
            else:
                lines.append({"Challenged": T["note_disp"], "Nonbirth": T["Nonbirth"] + "."}.get(key, T["note_adopt"]))
        if cell.skipped:
            lines.append(T["disproven" if cell.skipped == "disproven" else "note_skip"])
        if cell.more:
            lines.append(T["note_more"])
        return head, lines

    # -- names in sectors

    def box(self, cell: Cell):
        """The room for text in a sector: inner and outer radius, the angle and the padding at the sides."""
        r_in, r_out = self.r_in[cell.gen], self.r_out[cell.gen]
        span, depth = cell.a1 - cell.a0, r_out - r_in
        gap = min(CELL_GAP / 2, 0.22 * r_in * span)
        width = (r_in + r_out) / 2 * span
        side = gap + min(12.0, max(1.6, 0.045 * width))
        pad = min(9.0, max(2.0, 0.07 * depth))
        badge = 0.0
        if cell.mark:  # the first person of a repeated line carries the larger mark
            badge = min(7.6 if cell.head else 4.6, max(3.4, min(depth * 0.11, (width - 2 * gap) * 0.36)))
        return r_in, r_out, pad, span, side, gap, badge

    def target(self, cell: Cell) -> float:
        """The angle where a name on an arc wants its centre: the middle of the sector. In a very wide sector it
        is the top or the bottom of the circle, where the letters stand upright. The drawing keeps it inside."""
        middle = (cell.a0 + cell.a1) / 2
        if cell.a1 - cell.a0 < math.radians(120):
            return middle
        turns = round((middle - math.pi) / (2 * math.pi))
        top = math.pi + 2 * math.pi * turns
        bottom = top + math.pi if middle > top else top - math.pi
        return top if abs(middle - top) <= abs(middle - bottom) + 0.35 else bottom

    def try_name(self, cell: Cell, lines, years, face: str, top: float):
        """The best way to set these lines in the sector: on arcs or along the spoke. Returns a Label or None."""
        r_in, r_out, pad, span, side, _gap, badge = self.box(cell)
        reserve = 2 * badge + 1.5 if badge else 0.0  # the mark stands above the name, or in a corner
        r0 = r_in + pad
        s0, s1 = r_in + min(pad, SPOKE_PAD), r_out - min(pad, SPOKE_PAD) - reserve
        if r_out - pad - reserve <= r0:
            return None
        widths = [em(line, face) for line in lines]
        year_width = em(years, "s") if years else 0.0
        year_floor = 0.86 * self.min_size
        centre = self.target(cell)
        flip = math.cos(centre) > 1e-9  # the lower half: letters turn so that they stay upright
        arc = min(span, 0.9 * math.pi)

        def sizes(size):
            year_size = max(YEAR_SCALE * size, year_floor) if years else 0.0
            return year_size, stack(len(lines), size, year_size)

        def on_arc(size, corner=False):
            r1 = r_out - pad - (0.0 if corner else reserve)
            year_size, (bases, year_base, height) = sizes(size)
            if height > r1 - r0:
                return False
            middle = (r0 + r1) / 2
            rows = list(zip(bases, widths, [size] * len(bases))) + ([(year_base, year_width, year_size)] if years else [])
            for base, width, font in rows:
                radius = middle - height / 2 + base if flip else middle + height / 2 - base
                room = radius * arc - 2 * side
                if corner and radius + (DESCENT if flip else ASCENT) * font > r_out - 3.4 - 2 * badge:
                    room -= 2 * (2 * badge + 2.6)  # this line passes the mark
                if width * font * SAFE > room:
                    return False
            return True

        def on_spoke(size):
            year_size, (_bases, _year_base, height) = sizes(size)
            half = span / 2
            start = s0
            if half < 1.45:
                start = max(s0, (height / 2 + side / math.cos(half)) / math.tan(half))
            if s1 <= height / 2:
                return False
            room = math.sqrt(s1 * s1 - height * height / 4) - start
            rows = [(width, size) for width in widths] + ([(year_width, year_size)] if years else [])
            return all(width * font * SAFE <= room for width, font in rows)

        floor = self.min_size
        curved, radial, corner = largest(on_arc, top, floor), largest(on_spoke, top, floor), False
        if badge and abs(centre - (cell.a0 + cell.a1) / 2) < 1e-9:
            cornered = largest(lambda size: on_arc(size, True), top, floor)
            if cornered >= curved and cornered:
                curved, corner = cornered, True
        if not curved and not radial:
            return None
        depth = r_out - r_in - 2 * pad
        wide = (r_in + r_out) / 2 * span >= depth
        label = Label()
        label.mode = "arc" if curved > radial + 0.05 or (abs(curved - radial) <= 0.05 and wide) else "spoke"
        label.size = curved if label.mode == "arc" else radial
        label.lines, label.years, label.face = list(lines), years, face
        label.year_size = max(YEAR_SCALE * label.size, year_floor) if years else 0.0
        label.corner = corner and label.mode == "arc"
        label.centre, label.flip = centre, flip
        label.box = (r0, r_out - pad - (0.0 if label.corner else reserve), span, side) if label.mode == "arc" else (
            s0, s1, span, side)
        return label

    def best_name(self, cell: Cell, form, years, face: str, top: float, soft: bool = False):
        pieces = tuple(pieces_of(form, soft))
        best = None
        for count in ((2, 3, 4) if soft else (1, 2, 3)):
            lines = wrap(pieces, count, face)
            if lines is None:
                break
            label = self.try_name(cell, lines, years, face, top)
            if label is not None and (best is None or label.size > best.size + 0.05):
                best = label
        return best

    def name_label(self, cell: Cell, top: float, words: bool = True):
        """Whole name first: wrap, then smaller, then initials. The years stay when they cost little. A name
        that still does not fit may break inside a long word, with a hyphen."""
        person = self.source.facts(cell.ref)
        if person.hidden or not person.words:
            for form in [(self.T["private"],)] if person.hidden else [(self.T["noname"],), ("N. N.",)]:
                label = self.best_name(cell, form, None, "i", top)
                if label is not None:
                    label.level = 0
                    return label
            return None
        years, church = self.lifespan(person, False), self.lifespan(person) if words else None
        forms = ring_forms(person)
        for level, form in enumerate(forms):
            plain = self.best_name(cell, form, None, "b", top)
            if plain is None or len(person.name) > LONG and plain.size < 0.6 * top and level < len(forms) - 1:
                continue
            label = plain
            for text in dict.fromkeys((church, years)):
                dated = self.best_name(cell, form, text, "b", top) if text else None
                if dated is not None and dated.size >= 0.8 * plain.size:
                    label = dated
                    break
            label.level = 4 if form[-1].endswith("…") else level
            return label
        for level, form in enumerate(forms):
            label = self.best_name(cell, form, None, "b", top, True)
            if label is not None:
                label.level = 4 if form[-1].endswith("…") else level
                return label
        return None

    def fit_labels(self) -> None:
        cells = [cell for cell in self.people if cell.gen]
        tops = {}
        for ring in range(1, self.rings + 1):
            depth = self.r_out[ring] - self.r_in[ring]
            tops[ring] = min(NAME_SIZES[ring], 0.42 * depth)
        first = {cell.ahn: self.name_label(cell, tops[cell.gen], False) for cell in cells}
        # One size for a ring looks calm: take the size that six sectors in ten can reach.
        limit = None
        for ring in range(1, self.rings + 1):
            sizes = sorted(label.size for cell in cells if cell.gen == ring
                           for label in [first[cell.ahn]] if label is not None and len(self.source.facts(cell.ref).name or "") <= LONG)
            if sizes:
                tops[ring] = min(tops[ring], sizes[int(0.4 * (len(sizes) - 1))])
            if limit is not None:
                tops[ring] = min(tops[ring], limit)
            limit = tops[ring]
        for cell in cells:
            cell.label = self.name_label(cell, tops[cell.gen])
            person = self.source.facts(cell.ref)
            if cell.label is not None and cell.label.years and cell.label.years != self.lifespan(person):
                self.brief = True
            if cell.label is None:
                self.short["left out" if not person.hidden else "private left out"] += 1
            elif cell.label.level:
                self.short[("", "middle names as initials", "given names as initials", "surname only", "cut short")[
                    cell.label.level]] += 1


# ------------------------------------------------------------------------------------------------- drawing

def polar(radius: float, angle: float):
    """A point at this angle, clockwise from the bottom of the circle."""
    return CX - radius * math.sin(angle), CY + radius * math.cos(angle)


def sector(r_in: float, r_out: float, a0: float, a1: float, gap: float) -> str:
    o0, o1, i0, i1 = a0 + gap / r_out, a1 - gap / r_out, a0 + gap / r_in, a1 - gap / r_in
    if i1 <= i0:
        i0 = i1 = (a0 + a1) / 2
    (x1, y1), (x2, y2), (x3, y3), (x4, y4) = polar(r_out, o0), polar(r_out, o1), polar(r_in, i1), polar(r_in, i0)
    return (f"M{x1:.2f} {y1:.2f}A{r_out:.2f} {r_out:.2f} 0 {int(o1 - o0 > math.pi)} 1 {x2:.2f} {y2:.2f}"
            f"L{x3:.2f} {y3:.2f}A{r_in:.2f} {r_in:.2f} 0 {int(i1 - i0 > math.pi)} 0 {x4:.2f} {y4:.2f}Z")


def wrap_text(text: str, width: float, size: float, face: str = "s") -> list:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}" if line else word
        if line and em(trial, face) * size * SAFE > width:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line] if line else lines


class Poster:
    def __init__(self, chart: Chart, title, lang: str, interactive: bool, today: date):
        self.chart, self.T, self.lang, self.interactive, self.today = chart, chart.T, lang, interactive, today
        self.defs, self.out, self.tips = [], [], {}
        self.arcs = 0
        self.dots = 0
        root = chart.source.facts(chart.root)
        self.root_name = None if root.hidden else root.name
        if title and em(clean(title)):
            self.title = short(clean(title), 150)
        elif self.root_name:
            self.title = self.T["title"].format(name=short(self.root_name, 100))
            if lang == "fr" and unicodedata.normalize("NFD", self.root_name)[0].lower() in "aeiouy":
                self.title = f"Ancêtres d’{short(self.root_name, 100)}"
        else:
            self.title = self.T["title_private"]

    # -- parts

    def text(self, x, y, text, cls, size, anchor="middle", extra="") -> str:
        return (f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" font-size="{size:.1f}" text-anchor="{anchor}"{extra}>'
                f"{esc(text)}</text>")

    def header(self) -> None:
        chart, T = self.chart, self.T
        kicker = T["kicker"]
        self.out.append(self.text(CX, 100, kicker, "fk", 26, extra=' letter-spacing="7"'))
        size = min(66.0, 1540 / (em(self.title) * SAFE))
        self.out.append(self.text(CX, 150 + size * 0.42, self.title, "fh", size))
        visible = [chart.source.facts(cell.ref) for cell in chart.cells.values() if cell.known]
        refs = {cell.ref for cell in chart.people if cell.gen}
        years = [event["when"][1] for person in visible for event in (person.birth, person.death)
                 if event and event["when"]]
        self.surnames = sorted({person.surname for person in visible if person.surname and
                                any(ch.isalnum() for ch in person.surname)},
                               key=lambda name: (unicodedata.normalize("NFD", name.casefold()), name))
        hidden = sum(1 for ref in refs if chart.source.facts(ref).hidden)
        stats = [T["s_anc"].format(n=len(refs)), T["s_gen"].format(n=chart.rings)]
        if years:
            stats.append(T["s_year"].format(n=min(years)))
        if self.surnames:
            stats.append(T["s_sur"].format(n=len(self.surnames)))
        if hidden:
            stats.append(T["s_priv"].format(n=hidden))
        line = "  ·  ".join(stats) if refs else T[chart.alone()]
        size = min(28.0, 1540 / (em(line, "s") * SAFE))
        self.out.append(self.text(CX, 232, line, "fs", size))

    def arc(self, radius: float, centre: float, half: float, flip: bool) -> str:
        """An arc for a line of text: clockwise over the top, the other way under the centre."""
        self.arcs += 1
        name = f"a{self.arcs}"
        start, end = (centre + half, centre - half) if flip else (centre - half, centre + half)
        (x1, y1), (x2, y2) = polar(radius, start), polar(radius, end)
        self.defs.append(f'<path id="{name}" d="M{x1:.2f} {y1:.2f}A{radius:.2f} {radius:.2f} 0 0 {0 if flip else 1} '
                         f'{x2:.2f} {y2:.2f}"/>')
        return name

    def draw_label(self, cell: Cell, label: Label) -> list:
        r0, r1, span, side = label.box
        middle = (r0 + r1) / 2
        bases, year_base, height = stack(len(label.lines), label.size, label.year_size)
        cls = "fn" if label.face == "b" else "fp"
        rows = [(base, line, label.size, cls, label.face) for base, line in zip(bases, label.lines)]
        if label.years:
            rows.append((year_base, label.years, label.year_size, "fy", "s"))
        parts = []
        if label.mode == "arc":
            radii = [middle - height / 2 + base if label.flip else middle + height / 2 - base for base, *_ in rows]
            reach = max(em(text, face) * size * SAFE / (2 * radius) + side / radius
                        for (_, text, size, _, face), radius in zip(rows, radii))
            edge = reach + (0.035 if cell.a1 - cell.a0 >= math.radians(120) else 0.0)
            low, high = cell.a0 + edge, cell.a1 - edge
            centre = (cell.a0 + cell.a1) / 2 if low > high else min(high, max(low, label.centre))
            label.centre = centre
            for (_, text, size, style, face), radius in zip(rows, radii):
                half = min(1.5, em(text, face) * size / (2 * radius) * 1.5 + 0.12)
                name = self.arc(radius, centre, half, label.flip)
                parts.append(f'<text class="{style}" font-size="{size:.1f}" text-anchor="middle"><textPath href="#{name}" '
                             f'xlink:href="#{name}" startOffset="50%">{esc(text)}</textPath></text>')
            return parts
        angle = (cell.a0 + cell.a1) / 2
        half = span / 2
        start = r0 if half >= 1.45 else max(r0, (height / 2 + side / math.cos(half)) / math.tan(half))
        end = math.sqrt(max(0.0, r1 * r1 - height * height / 4))
        x, y = polar((start + end) / 2, angle)
        turn = math.degrees(math.atan2(math.cos(angle), -math.sin(angle)))
        if math.sin(angle) > 1e-9:  # the left half reads towards the centre
            turn += 180
        lines = "".join(f'<text y="{base - height / 2:.1f}" class="{style}" font-size="{size:.1f}" '
                        f'text-anchor="middle">{esc(text)}</text>' for base, text, size, style, _ in rows)
        return [f'<g transform="translate({x:.1f} {y:.1f}) rotate({turn:.1f})">{lines}</g>']

    def draw_cell(self, cell: Cell) -> None:
        chart = self.chart
        r_in, r_out = chart.r_in[cell.gen], chart.r_out[cell.gen]
        _r_in, _r_out, _pad, span, _side, gap, badge = chart.box(cell)
        middle, depth = (cell.a0 + cell.a1) / 2, r_out - r_in
        width = (r_in + r_out) / 2 * span
        head, lines = chart.tip(cell)
        shape = sector(r_in, r_out, cell.a0, cell.a1, gap)
        parts = []
        if not cell.known:
            parts.append(f'<path class="fw fo" d="{shape}"/>')
            size = min(24.0, 0.62 * depth, 0.9 * (width - 2 * gap - 2))
            if size >= 6:
                x, y = polar((r_in + r_out) / 2, middle)
                parts.append(self.text(x, y + 0.34 * size, "?", "fq", size))
        else:
            dash = ' stroke="#5d4c38" stroke-width="1.5" stroke-dasharray="7 4"' if cell.link else ""
            parts.append(f'<path class="fw" d="{shape}" fill="{cell.fill}"{dash}/>')
            anchor = middle
            if cell.label is not None:
                parts.extend(self.draw_label(cell, cell.label))
                if cell.label.mode == "arc":
                    anchor = cell.label.centre
            else:
                x, y = polar((r_in + r_out) / 2, middle)
                parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{min(1.8, max(0.9, width * 0.16)):.1f}" fill="#6b5a45"/>')
                if not chart.source.facts(cell.ref).hidden:
                    self.dots += 1
            if cell.mark:
                radius = r_out - 2.2 - badge
                if cell.label is not None and cell.label.corner:  # the corner where the reading starts
                    shift = (gap + 2.4 + badge) / radius
                    anchor = cell.a1 - shift if cell.label.flip else cell.a0 + shift
                x, y = polar(radius, anchor)
                digits = len(str(cell.mark))
                size = badge * (1.3, 1.05, 0.82)[min(2, digits - 1)]
                fill, edge, face = ("#5d4c38", "#5d4c38", "fm fb") if cell.head else (BG, "#6b5a45", "fm")
                parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{badge:.1f}" fill="{fill}" stroke="{edge}" '
                             f'stroke-width="{max(0.6, badge * 0.13):.1f}"/>')
                parts.append(self.text(x, y + 0.36 * size, str(cell.mark), face, size))
            if cell.more:
                (x1, y1), (x2, y2) = polar(r_out + 3.5, middle - min(3.2, width * 0.3) / r_out), polar(
                    r_out + 3.5, middle + min(3.2, width * 0.3) / r_out)
                x3, y3 = polar(r_out + 9.5, middle)
                parts.append(f'<path d="M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}L{x3:.1f} {y3:.1f}Z" fill="#8b7a62"/>')
        x, y = polar((r_in + r_out) / 2, middle)
        self.wrap_cell(cell, head, lines, parts, x, y)

    def wrap_cell(self, cell: Cell, head: str, lines: list, parts: list, x: float, y: float) -> None:
        spoken = esc("; ".join([head] + lines))
        if self.interactive:
            self.tips[str(cell.ahn)] = [clean(head)] + [clean(line) for line in lines]
            twin = f' data-t="{" ".join(str(other) for other in cell.twins)}"' if cell.twins else ""
            self.out.append(f'<g class="fc" tabindex="0" role="img" aria-label="{spoken}" data-a="{cell.ahn}" '
                            f'data-g="{cell.gen}" data-p="{x:.0f},{y:.0f}"{twin}>{"".join(parts)}</g>')
        else:
            title = esc(head) + "".join("&#10;" + esc(line) for line in lines)
            self.out.append(f'<g class="fc"><title>{title}</title>{"".join(parts)}</g>')

    def centre(self) -> None:
        chart = self.chart
        radius = chart.r_centre
        cell = chart.cells[1]
        person = chart.source.facts(chart.root)
        head, lines = chart.tip(cell)
        parts = [f'<circle class="fw" cx="{CX}" cy="{CY}" r="{radius - 5}" fill="url(#fg)" stroke="{BG}" stroke-width="5"/>',
                 f'<circle cx="{CX}" cy="{CY}" r="{radius - 15}" fill="none" stroke="#cdb687" stroke-width="2"/>']
        church = None if person.hidden else chart.lifespan(person)
        years = None if person.hidden else chart.lifespan(person, False)
        forms = name_forms(person.words) if person.words and not person.hidden else [
            (self.T["private"] if person.hidden else self.T["noname"],)]
        if person.words and not person.hidden:
            forms.append((short(person.name, 20),))
        face = "b" if person.words and not person.hidden else "i"
        inner = radius - 24

        def search(years, part=0.72):
            best = None
            for level, form in enumerate(forms):
                pieces = tuple(pieces_of(form))
                for count in (1, 2, 3, 4):
                    rows = wrap(pieces, count, face)
                    if rows is None:
                        break
                    widths = [em(row, face) for row in rows]

                    def fits(size, rows=rows, widths=widths):
                        year_size = max(part * size, 0.86 * chart.min_size) if years else 0.0
                        bases, year_base, height = stack(len(rows), size, year_size)
                        lines_ = list(zip(bases, widths, [size] * len(rows)))
                        if years:
                            lines_.append((year_base, em(years, "s"), year_size))
                        for base, width, font in lines_:
                            edge = max(abs(base - height / 2 - ASCENT * font), abs(base - height / 2 + DESCENT * font))
                            if edge >= inner or width * font * SAFE > 2 * math.sqrt(inner * inner - edge * edge) - 8:
                                return False
                        return True

                    size = largest(fits, radius * 0.27, chart.min_size)
                    if size and (best is None or size > best[0] + 0.05):
                        best = (size, rows, level)
                if best is not None:
                    break
            return best

        best, part = search(years), 0.72
        if church != years:
            # The words for a baptism or a burial stay when they cost little. Their line may be smaller, so that the name is not.
            for smaller in (0.72, 0.62, 0.54):
                wide = search(church, smaller)
                if best is None or wide is not None and wide[2] == best[2] and wide[0] >= 0.8 * best[0]:
                    best, years, part = wide, church, smaller
                    break
            else:
                chart.brief = True
        if best is not None:
            size, rows, level = best
            if level:
                chart.short[("", "middle names as initials", "given names as initials", "surname only")[min(3, level)]] += 1
            year_size = max(part * size, 0.86 * chart.min_size) if years else 0.0
            bases, year_base, height = stack(len(rows), size, year_size)
            for base, row in zip(bases, rows):
                parts.append(self.text(CX, CY + base - height / 2, row, "fr" if face == "b" else "fr fi", size))
            if years:
                parts.append(self.text(CX, CY + year_base - height / 2, years, "fz", year_size))
        self.wrap_cell(cell, head, lines, parts, CX, CY - radius)

    def legend(self) -> None:
        chart = self.chart
        items = []
        for palette, ahn in chart.legend:
            person = chart.source.facts(chart.cells[ahn].ref)
            name = self.T["private"] if person.hidden else short(person.surname or person.name or self.T["noname"])
            items.append((palette, name, cap(chart.path(ahn))))
        if not items:
            return
        room = (PAGE_W - 240) / len(items)
        for index, (palette, name, role) in enumerate(items):
            x = 120 + index * room
            size = min(27.0, (room - 70) / max(0.1, em(name) * SAFE))
            small = min(19.0, (room - 70) / (em(role, "s") * SAFE))
            self.out.append(f'<circle cx="{x + 15:.1f}" cy="2006" r="14" fill="{SWATCHES[palette]}"/>')
            self.out.append(self.text(x + 44, 2003, name, "fh", size, "start"))
            self.out.append(self.text(x + 44, 2003 + 9 + small, role, "fs", small, "start"))

    def footer(self) -> None:
        chart, T = self.chart, self.T
        self.out.append(f'<line x1="120" y1="2066" x2="{PAGE_W - 120:.0f}" y2="2066" stroke="#e2dacd" stroke-width="1"/>')
        cells = chart.cells.values()
        lines = [T["how1"], T["how2"]]
        if chart.rings >= 2:
            lines.append(T["how3"])
        if any(not cell.known for cell in cells):
            lines.append(T["how_q"])
        if chart.marks:
            names = []
            for number, ref, _count in chart.marks[:8]:
                person = chart.source.facts(ref)
                names.append(f"{number} = {T['private'] if person.hidden else short(person.name or T['noname'])}")
            more = len(chart.marks) - 8
            tail = f"; {T['more'].format(n=more)}" if more > 0 else ""
            lines.append(f"{T['how_dup']} {'; '.join(names)}{tail}.")
        if any(cell.known and chart.source.facts(cell.ref).hidden for cell in cells):
            lines.append(T["how_priv"])
        if any(cell.link for cell in cells):
            lines.append(T["how_ties" if any(cell.link and NOT_KIN.search(cell.link) for cell in cells) else "how_dash"])
        if any(cell.more for cell in cells):
            lines.append(T["how_more"])
        if self.dots:
            lines.append(T["how_dot"])
        if chart.brief:
            lines.append(T["how_brief"])
        left, top, width, room = 120.0, 2118.0, 760.0, 296.0
        names = [short(name, 40) for name in self.surnames]
        self.out.append(self.text(left, top, T["how"], "fh", 32, "start"))
        # A guide in smaller letters than the smallest name takes room from a short list of surnames.
        least = max(14.0, chart.min_size)
        for wide in (760.0, 880.0, 1000.0, 1120.0, 1200.0):
            if wide > width and len(wrap_text(", ".join(names), 1500 - wide, least)) * least * 1.36 > room:
                break
            width = wide
            for size in (24, 22, 20, 18, 17, 16, 15, 14, 13, 12):
                rows = [wrap_text(line, width, size) for line in lines]
                height = sum(len(row) * size * 1.34 + size * 0.42 for row in rows)
                if height <= room or size == 12:
                    break
            if size >= chart.min_size:
                break
        y = top + 16 + size
        for row in rows:
            for line in row:
                self.out.append(self.text(left, y, line, "fs", size, "start"))
                y += size * 1.34
            y += size * 0.42
        left, width = left + width + 60, 1500 - width
        self.out.append(self.text(left, top, T["surnames"], "fh", 32, "start"))
        for size in (25, 22, 20, 18, 17, 16, 15, 14):
            rows = wrap_text(", ".join(names), width, size)
            if len(rows) * size * 1.36 <= room:
                break
        dropped = 0
        while names and len(rows) * size * 1.36 > room:
            names.pop()
            dropped += 1
            rows = wrap_text(", ".join(names) + " … " + T["more"].format(n=dropped), width, size)
        y = top + 16 + size
        for row in rows:
            self.out.append(self.text(left, y, row, "fs", size, "start"))
            y += size * 1.36
        month = MONTHS[self.lang].split()[self.today.month - 1]
        self.out.append(self.text(CX, 2474 if chart.source.show_living else 2462, T["date"].format(month=month, year=self.today.year), "fs fd", 21))
        if chart.source.show_living:
            self.out.append(self.text(CX, 2446, LANGUAGES[self.lang]["living"], "fh", 24))

    # -- the whole

    def svg(self) -> str:
        chart = self.chart
        self.header()
        self.out.append(f'<circle cx="{CX}" cy="{CY}" r="{chart.r_out[-1] + 8 if chart.rings else 300:.1f}" fill="none" '
                        f'stroke="#e3dbcd" stroke-width="1" stroke-dasharray="3 6"/>')
        self.centre()
        for cell in sorted(chart.cells.values(), key=lambda c: c.ahn):
            if cell.gen:
                self.draw_cell(cell)
        self.legend()
        self.footer()
        millimetres = PAPER[chart.paper]
        size = "" if self.interactive else f' width="{millimetres[0]}mm" height="{millimetres[1]}mm"'
        role = ' class="poster" role="group"' if self.interactive else ' role="img"'
        style = (
            f".fn{{font-family:{SERIF};font-weight:700;fill:{INK}}}"
            f".fp{{font-family:{SERIF};font-style:italic;fill:#5a4f43}}"
            f".fy{{font-family:{SANS};fill:{INK_SOFT}}}"
            f".fq{{font-family:{SERIF};font-style:italic;fill:#8a7860}}"
            f".fm{{font-family:{SANS};font-weight:700;fill:#4d4135}}.fb{{fill:{BG}}}"
            f".fh{{font-family:{SERIF};font-weight:700;fill:#30281e}}"
            f".fk{{font-family:{SERIF};font-weight:700;fill:#7b6244}}"
            f".fs{{font-family:{SANS};fill:#5b5044}}.fd{{fill:#725f4d}}"
            f".fr{{font-family:{SERIF};font-weight:700;fill:#fff}}.fi{{font-style:italic;font-weight:400}}"
            f".fz{{font-family:{SANS};fill:#f2e7d2}}"
            ".fo{fill:#fdfbf7;stroke:#b9aa91;stroke-width:1.1;stroke-dasharray:1.2 3;stroke-linecap:round}"
            ".fc{outline:none}.fc:hover>.fw,.fc:focus>.fw,.fc.ft>.fw{stroke:#2c241d;stroke-width:2;stroke-dasharray:none}"
        )
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'viewBox="0 0 {PAGE_W:.0f} {PAGE_H:.0f}"{size}{role} xml:lang="{self.lang}" aria-label="{esc(self.title)}">\n'
            f"<title>{esc(self.title)}</title>\n<style>{style}</style>\n"
            '<defs><radialGradient id="fg" cx="42%" cy="35%" r="65%"><stop offset="0" stop-color="#5a4f44"/>'
            f'<stop offset="1" stop-color="#3c342c"/></radialGradient>{"".join(self.defs)}</defs>\n'
            f'<rect width="{PAGE_W:.0f}" height="{PAGE_H:.0f}" fill="{BG}"/>\n'
            f'<rect x="34" y="34" width="{PAGE_W - 68:.0f}" height="{PAGE_H - 68:.0f}" fill="none" stroke="#e0d8c9" '
            'stroke-width="1.6"/>\n'
            f'<rect x="44" y="44" width="{PAGE_W - 88:.0f}" height="{PAGE_H - 88:.0f}" fill="none" stroke="#e9e2d6" '
            'stroke-width="0.9"/>\n' + "\n".join(self.out) + "\n</svg>\n")


PAGE = """<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="generator" content="ancestor_fan.py">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
@page {{ size: {w}mm {h}mm; margin: 0; }}
html, body {{ margin: 0; background: #e7e1d6; color: #2c241d; font-family: {sans}; }}
.bar {{ display: flex; gap: 16px; align-items: center; padding: 10px 18px; font-size: 14px; }}
.bar b {{ font-family: {serif}; font-size: 16px; }}
.bar span {{ color: #6b5f52; flex: 1; }}
.bar button {{ font: inherit; padding: 7px 16px; border: 1px solid #b9ab95; border-radius: 6px; background: #faf7f1;
  color: #2c241d; cursor: pointer; }}
.bar button:hover, .bar button:focus-visible {{ background: #fff; border-color: #2c241d; }}
.sheet {{ margin: 0 auto 28px; width: min(calc(100vw - 24px), max(calc((100vh - 86px) / 1.4144), 960px));
  box-shadow: 0 2px 18px rgba(60, 45, 25, .22); line-height: 0; }}
.sheet svg {{ display: block; width: 100%; height: auto; }}
#tip {{ position: fixed; z-index: 5; max-width: 340px; padding: 10px 13px; background: #fffdf9; border: 1px solid #c9bca6;
  border-radius: 8px; box-shadow: 0 6px 22px rgba(60, 45, 25, .25); font-size: 13.5px; line-height: 1.4;
  pointer-events: none; }}
#tip strong {{ display: block; font-family: {serif}; font-size: 16px; margin-bottom: 3px; }}
#tip span {{ display: block; color: #51463a; }}
#tip[hidden] {{ display: none; }}
@media print {{
  html, body {{ background: #fff; }}
  .bar, #tip {{ display: none !important; }}
  .sheet {{ margin: 0; width: {w}mm; height: {h}mm; box-shadow: none; overflow: hidden; }}
  .sheet svg {{ width: {w}mm; height: {h}mm; }}
}}
</style>
</head>
<body>
<div class="bar"><b>{title}</b>{living}<span>{hint}</span><button type="button" id="print">{print} · {paper}</button></div>
<div class="sheet">
{svg}</div>
<div id="tip" role="tooltip" hidden></div>
<script type="application/json" id="fan-data">{data}</script>
<script>
(function () {{
  var data = JSON.parse(document.getElementById("fan-data").textContent);
  var svg = document.querySelector("svg.poster"), tip = document.getElementById("tip");
  var cells = {{}}, rings = {{}}, shown = null, pinned = false;
  Array.prototype.forEach.call(svg.querySelectorAll(".fc"), function (el) {{
    var a = +el.getAttribute("data-a"), g = el.getAttribute("data-g");
    cells[a] = el;
    (rings[g] = rings[g] || []).push(a);
  }});
  function twins(el, on) {{
    var others = el.getAttribute("data-t");
    if (!others) return;
    others.split(" ").forEach(function (a) {{ if (cells[a]) cells[a].classList.toggle("ft", on); }});
  }}
  function hide() {{
    if (shown) twins(shown, false);
    shown = null; pinned = false; tip.hidden = true;
  }}
  function move(x, y) {{
    var box = tip.getBoundingClientRect(), left = x + 16, top = y + 18;
    if (left + box.width > window.innerWidth - 8) left = Math.max(8, x - box.width - 16);
    if (top + box.height > window.innerHeight - 8) top = Math.max(8, y - box.height - 14);
    tip.style.left = left + "px"; tip.style.top = top + "px";
  }}
  function show(el, x, y) {{
    var lines = data[el.getAttribute("data-a")];
    if (!lines) return;
    if (shown !== el) {{
      if (shown) twins(shown, false);
      tip.textContent = "";
      lines.forEach(function (line, i) {{
        var part = document.createElement(i ? "span" : "strong");
        part.textContent = line;
        tip.appendChild(part);
      }});
      shown = el; twins(el, true);
    }}
    tip.hidden = false;
    move(x, y);
  }}
  function at(el) {{
    var p = el.getAttribute("data-p").split(","), point = svg.createSVGPoint();
    point.x = +p[0]; point.y = +p[1];
    point = point.matrixTransform(svg.getScreenCTM());
    return [point.x, point.y];
  }}
  function cell(target) {{ return target.closest ? target.closest(".fc") : null; }}
  svg.addEventListener("mousemove", function (event) {{
    var el = cell(event.target);
    if (pinned) return;
    if (el) show(el, event.clientX, event.clientY); else hide();
  }});
  svg.addEventListener("mouseleave", function () {{ if (!pinned) hide(); }});
  svg.addEventListener("focusin", function (event) {{
    var el = cell(event.target), p;
    if (el) {{ p = at(el); show(el, p[0], p[1]); pinned = true; }}
  }});
  svg.addEventListener("focusout", hide);
  document.addEventListener("click", function (event) {{
    var el = cell(event.target), p;
    if (!el) {{ hide(); return; }}
    if (pinned && shown === el && event.detail) {{ hide(); el.blur(); return; }}
    p = at(el); show(el, p[0], p[1]); pinned = true;
  }});
  document.addEventListener("keydown", function (event) {{
    var el = cell(document.activeElement || document.body), a, ring, next;
    if (event.key === "Escape") {{ hide(); if (el) el.blur(); return; }}
    if (!el) return;
    a = +el.getAttribute("data-a"); ring = rings[el.getAttribute("data-g")] || [];
    if (event.key === "ArrowUp") next = cells[2 * a] || cells[2 * a + 1];
    else if (event.key === "ArrowDown") next = cells[a >> 1];
    else if (event.key === "ArrowRight") next = cells[ring[(ring.indexOf(a) + 1) % ring.length]];
    else if (event.key === "ArrowLeft") next = cells[ring[(ring.indexOf(a) + ring.length - 1) % ring.length]];
    else return;
    event.preventDefault();
    if (next && next !== el) next.focus();
  }});
  window.addEventListener("scroll", function () {{ if (!pinned) hide(); }}, true);
  document.getElementById("print").addEventListener("click", function () {{ hide(); window.print(); }});
}})();
</script>
</body>
</html>
"""


def run(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("gedcom", type=Path, help="the GEDCOM file")
    parser.add_argument("--person", "--focus", metavar="@ID@", help="ID of the person in the centre")
    parser.add_argument("-o", "--output", type=Path, help="the file to write, ending in .html or .svg (default: the name of the GEDCOM file with -fan.html)")
    parser.add_argument("--lang", choices=sorted(WORDS), default="en", help="language of the words on the poster")
    parser.add_argument("--paper", choices=list(PAPER), default="A2", type=str.upper,
                        help="paper size, portrait. Small names get no smaller than 5.5 pt on this paper")
    parser.add_argument("--title", help="a title of your own, in place of “Ancestors of …”")
    parser.add_argument("--generations", type=int, default=MAX_RINGS, metavar="N",
                        help=f"rings to draw, 1 to {MAX_RINGS} (default {MAX_RINGS})")
    parser.add_argument("--show-living", action="store_true",
                        help="show people who may be living, and say so on the poster. Records marked confidential or privacy stay hidden")
    args = parser.parse_args(argv)
    if args.generations < 1:
        parser.error("use --generations with a number from 1 to 10")
    path = args.gedcom.expanduser().resolve()
    out = args.output.expanduser().resolve() if args.output else path.with_name(path.stem + "-fan.html")
    if problem := output_problem(path, out, MARK, (".html", ".htm", ".svg")):
        raise ValueError(problem)
    people, families = read_records(path, args.show_living)
    shown = (ref for ref, record in people.items() if not private(record, args.show_living))
    if not args.person:
        example = next(shown, "")
        raise ValueError(f"name the person in the centre with --person, for example --person {example}." if example
                         else "name the person in the centre with --person @ID@. The ID stands before INDI in the file.")
    root = find_person(people, args.person, shown)
    title_note(args.title, people, args.show_living)
    source = Source(people, families, args.show_living, root)
    rings = min(MAX_RINGS, args.generations)
    words = LANGUAGES[args.lang]
    texts = {**WORDS[args.lang], **TIES[args.lang], "lang": args.lang, "from": words["FROM"] + " {y}", "to": words["TO"] + " {y}"}
    chart = Chart(source, root, texts, args.paper, rings)
    plain = out.suffix.lower() == ".svg"
    poster = Poster(chart, args.title, args.lang, not plain, date.today())
    picture = poster.svg()
    if plain:
        result = f'<?xml version="1.0" encoding="UTF-8"?>\n<!-- {MARK} -->\n' + picture
    else:
        data = json.dumps(poster.tips, ensure_ascii=False, separators=(",", ":"))
        for sign, code in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026"), ("\u2028", "\\u2028"),
                           ("\u2029", "\\u2029")):
            data = data.replace(sign, code)
        living = f"<b>{esc(LANGUAGES[args.lang]['living'])}</b>" if args.show_living else ""
        width, height = PAPER[args.paper]
        result = PAGE.format(lang=args.lang, title=esc(poster.title), w=width, h=height, sans=SANS, serif=SERIF,
                             hint=esc(poster.T["hint"]), print=esc(poster.T["print"]), paper=args.paper, svg=picture,
                             data=data, living=living)
    write_page(out, result)

    refs = {cell.ref for cell in chart.people if cell.gen}
    hidden = sum(1 for ref in refs if source.facts(ref).hidden)
    print(f"{args.output or out.name}: {len(refs)} ancestor{'' if len(refs) == 1 else 's'} of {source.label(root)} in {chart.rings} "
          f"ring{'' if chart.rings == 1 else 's'}, paper {args.paper}, language {args.lang}{', living people shown' if args.show_living else ''}.")
    for note in source.notes:
        print(f"  Parent family: {note}" if not note.startswith(("@", "line ")) or "ancestor of itself" not in note else f"  Loop: {note}")
    for number, ref, count in chart.marks:
        print(f"  Mark {number}: {source.label(ref)} stands in {count} places.")
    if hidden:
        print(f"  Private: {hidden} of the ancestors{', and the person in the centre' if source.facts(root).hidden else ''}."
              " Their names, dates, places and IDs are not in the file.")
    elif source.facts(root).hidden:
        print("  Private: the person in the centre. The name, dates, places and ID are not in the file.")
    short = {kind: count for kind, count in chart.short.items() if kind and "private" not in kind}
    if short:
        print("  Names made shorter: " + ", ".join(f"{count} {kind}" for kind, count in sorted(short.items())) + ".")
    if chart.short.get("left out"):
        print(f"  {chart.short['left out']} names do not fit at {args.paper} and show as a dot. Choose a larger --paper.")
    if any(cell.more for cell in chart.cells.values()):
        print(f"  The file knows ancestors beyond ring {chart.rings}. They are not drawn.")
    if not refs:
        print(f"  {WORDS['en'][chart.alone()]} The poster shows the centre alone.")
    return 0


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure") and sys.stdout.errors == "strict":
        sys.stdout.reconfigure(errors="backslashreplace")
    try:
        return run(argv)
    except OSError as exc:
        problem, code = f"cannot read or write {exc.filename}: {exc.strerror}", 2
    except ValueError as exc:
        problem, code = str(exc), 2
    except Exception as exc:  # A poster or one sentence, never a traceback.
        problem, code = f"the poster could not be drawn ({type(exc).__name__}: {exc}). This is a fault in ancestor_fan.py, not in your file.", 1
    print(f"Error: {problem}", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
