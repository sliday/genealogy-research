#!/usr/bin/env python3
"""Turn a GEDCOM file into one offline HTML page with a printable family tree.

Usage:
  python3 family_tree.py tree.ged -o tree.html
  python3 family_tree.py tree.ged -o branch.html --focus @I5@ --generations 3
  python3 family_tree.py tree.ged -o poster.html --lang ru --paper A2 --title "Our family"

What it does:
  - Draws people, couples and children, and numbers the marriages of one person in time order. A marriage whose place
    in this order the dates do not decide gets a color without a number
  - Shows years on the sheet. The panel of a person gives the full date of birth and death that the file holds,
    but only the year for a person who may be living
  - Prints the month when the tree was made
  - Shows the year of the baptism, or of the burial or cremation, with its word where the birth or the death has no date
  - Hides each person who may be living: born in the last 110 years without a sure death, or without a usable date.
    A child or a parent with an old date does not show a person without dates. If the death is sure, add "1 DEAT Y"
  - Leaves the names, dates, places and sex of hidden people, their divorces and their adoptions out of the page source
  - Marks each link that the file does not give as a birth link (PEDI, _FREL, _MREL, and ADOP with FAMC): adopted, foster,
    step or other. Foster and step links make no ancestors and no full or half siblings
  - Leaves out each parent link with STAT, _FREL or _MREL disproven, and counts these links
  - With --show-living, shows these people and says so on the page. A record with RESN confidential or privacy stays hidden
  - Prints one line with the counts, the paper or the size, the family groups without a link and the links that it could
    not draw. A note gives the lines of people who are hidden only because the file gives no date for them, and says if
    the names or the years are too small to read on the paper. It leaves out people whom someone hid as Living
  - Prints a note if --title gives the first name and a surname, or a rare first name, of a hidden person. A title of one
    word gets the note for each name of a hidden person that no person in the picture shares
  - Replaces its own earlier page, but no page that another program made. A note names the PDF and the PNG of the earlier page

Exit codes: 0 page written, 2 for a problem with the file, the paths or the options.
"""
from __future__ import annotations

import argparse
import bisect
import unicodedata
import datetime
import html
import json
import math
import os
import random
import re
import secrets
import shlex
import sys
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import combinations, islice
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gedcom_check import NAME_PARTICLES, Node, _hidden_on_purpose, _tie_kind, flatten_conc, parse, read_text  # noqa: E402

YEAR = datetime.date.today().year
W, H = 136, 88
X, Y = W // 2, H // 2


LANGUAGES = {'en': {'title': 'Family Tree',
        'template': '{name} Family Tree',
        'people': 'People',
        'generations': 'Generations',
        'unions': 'Unions',
        'group': 'Unlinked group',
        'legend': 'Relationships',
        'order': 'Union order',
        'more': 'Relatives omitted',
        'unknown': 'Name unknown',
        'private': 'Private',
        'privacy': 'Living, or no date to tell',
        'living': 'Living people are shown',
        'secure': 'Name and dates are private.',
        'Married': 'Married',
        'Divorced': 'Divorced',
        'Union unrecorded': 'Marriage not entered',
        'Parent unknown': 'Unknown parent',
        'Adopted': 'Adopted',
        'Challenged': 'Disputed parent',
        'Omitted': 'Relatives omitted',
        'ABT': 'c.',
        'BEF': 'bef.',
        'AFT': 'aft.',
        'CAL': 'calc.',
        'EST': 'est.',
        'FROM': 'from',
        'TO': 'to',
        'INT': 'int.',
        'birth': 'b.',
        'death': 'd.',
        'born': 'Birth',
        'died': 'Death',
        'bap': 'bap.', 'bur': 'bur.', 'crem': 'crem.',
        'baptised': 'Baptism', 'buried': 'Burial', 'cremated': 'Cremation',
        'search': 'Find a person',
        'out': 'Zoom out',
        'in': 'Zoom in',
        'zoom': 'Zoom',
        'fit': 'Fit',
        'whole': 'Fit whole tree',
        'print': 'Print poster',
        'browse': 'Browse names',
        'tip': 'Pinch to zoom. Tap a name to trace relatives.',
        'map': 'Overview map',
        'instructions': 'Drag to pan. Use plus or minus to zoom. Use arrows to move between people.',
        'panel': 'Person and relatives',
        'selected': 'Selected person',
        'close': 'Close and fit whole tree',
        'empty': 'No matching names.',
        'matches': 'Matches',
        'all': 'Whole tree',
        'parents': 'Parents',
        'one': 'One parent is unknown.',
        'none': 'Parents unknown.',
        'full': 'Full siblings',
        'half': 'Half siblings',
        'possible': 'Possible half siblings',
        'siblings': 'Siblings',
        'incomplete': 'Parent records are incomplete.',
        'step': 'Step-siblings',
        'partner': 'Partner',
        'missing': 'Partner unknown',
        'children': 'Children',
        'ancestors': 'Ancestors',
        'descendants': 'Descendants',
        'explore': 'Explore',
        'help': 'Select a name to trace relatives. Press Escape for the whole tree.',
        'kin': {'parent': ['father', 'mother', 'parent'],
                'child': ['son', 'daughter', 'child'],
                'full': ['full brother', 'full sister', 'full sibling'],
                'half': ['half-brother', 'half-sister', 'half-sibling'],
                'side': ['same father', 'same mother', 'shared parent'],
                'step': ['step-brother', 'step-sister', 'step-sibling'],
                'stepParent': ['stepfather', 'stepmother', 'stepparent'],
                'spouse': ['partner', 'partner', 'partner'],
                'possible': ['brother', 'sister', 'sibling'],
                'grandparent': ['grandfather', 'grandmother', 'grandparent'],
                'grandchild': ['grandson', 'granddaughter', 'grandchild'],
                'ancestor': ['ancestor', 'ancestor', 'ancestor'],
                'descendant': ['descendant', 'descendant', 'descendant']}},
 'ru': {'title': 'Родословное древо',
        'template': 'Древо семьи {name}',
        'people': 'Люди',
        'generations': 'Поколения',
        'unions': 'Союзы',
        'group': 'Отдельная группа',
        'legend': 'Родственные связи',
        'order': 'Порядок союзов',
        'more': 'Часть родни вне схемы',
        'unknown': 'Имя неизвестно',
        'private': 'Скрыто',
        'privacy': 'Человек жив или нет дат',
        'living': 'Живые люди показаны',
        'secure': 'Имя и даты скрыты.',
        'Married': 'Брак',
        'Divorced': 'Развод',
        'Union unrecorded': 'Брак не указан',
        'Parent unknown': 'Родитель неизвестен',
        'Adopted': 'Усыновление',
        'Challenged': 'Родство под вопросом',
        'Omitted': 'Часть родни вне схемы',
        'ABT': 'ок.',
        'BEF': 'до',
        'AFT': 'после',
        'CAL': 'расч.',
        'EST': 'предп.',
        'FROM': 'с',
        'TO': 'по',
        'INT': 'по оценке',
        'birth': 'р.',
        'death': 'ум.',
        'born': 'Рождение',
        'died': 'Смерть',
        'bap': 'крещ.', 'bur': 'погр.', 'crem': 'крем.',
        'baptised': 'Крещение', 'buried': 'Погребение', 'cremated': 'Кремация',
        'search': 'Найти по имени',
        'out': 'Уменьшить',
        'in': 'Увеличить',
        'zoom': 'Масштаб',
        'fit': 'Целиком',
        'whole': 'Показать всё древо',
        'print': 'Печать плаката',
        'browse': 'Список имён',
        'tip': 'Меняйте масштаб двумя пальцами. Коснитесь имени, чтобы увидеть родных.',
        'map': 'Обзорная карта',
        'instructions': 'Перетащите древо для перемещения. Меняйте масштаб клавишами плюс и минус. Выбирайте '
                        'людей клавишами со стрелками.',
        'panel': 'Человек и его родные',
        'selected': 'Выбранный человек',
        'close': 'Закрыть и показать всё древо',
        'empty': 'Совпадений нет.',
        'matches': 'Совпадения',
        'all': 'Всё древо',
        'parents': 'Родители',
        'one': 'Один из родителей неизвестен.',
        'none': 'Родители неизвестны.',
        'full': 'Родные братья и сёстры',
        'half': 'Неполнородные братья и сёстры',
        'possible': 'Возможно, один общий родитель',
        'siblings': 'Братья и сёстры',
        'incomplete': 'Сведения о родителях неполные.',
        'step': 'Сводные братья и сёстры',
        'partner': 'Партнёр',
        'missing': 'Партнёр неизвестен',
        'children': 'Дети',
        'ancestors': 'Предки',
        'descendants': 'Потомки',
        'explore': 'Навигация',
        'help': 'Выберите имя, чтобы увидеть родных. Нажмите Escape, чтобы увидеть всё древо.',
        'kin': {'parent': ['отец', 'мать', 'родитель'],
                'child': ['сын', 'дочь', 'ребёнок'],
                'full': ['родной брат', 'родная сестра', 'оба родителя общие'],
                'half': ['неполнородный брат', 'неполнородная сестра', 'брат или сестра'],
                'side': ['общий отец', 'общая мать', 'общий родитель'],
                'step': ['сводный брат', 'сводная сестра', 'сводный брат или сестра'],
                'stepParent': ['отчим', 'мачеха', 'отчим или мачеха'],
                'spouse': ['партнёр', 'партнёрша', 'партнёр по союзу'],
                'possible': ['брат', 'сестра', 'брат или сестра'],
                'grandparent': ['дедушка', 'бабушка', 'дедушка или бабушка'],
                'grandchild': ['внук', 'внучка', 'внук или внучка'],
                'ancestor': ['предок', 'прародительница', 'предок'],
                'descendant': ['потомок', 'потомок', 'потомок']}},
 'uk': {'title': 'Родовідне дерево',
        'template': 'Дерево родини {name}',
        'people': 'Особи',
        'generations': 'Покоління',
        'unions': 'Союзи',
        'group': 'Окрема група',
        'legend': 'Родинні зв’язки',
        'order': 'Порядок союзів',
        'more': 'Частина рідні поза схемою',
        'unknown': 'Ім’я невідоме',
        'private': 'Приховано',
        'privacy': 'Людина жива або немає дат',
        'living': 'Живих людей показано',
        'secure': 'Ім’я та дати приховано.',
        'Married': 'Шлюб',
        'Divorced': 'Розлучення',
        'Union unrecorded': 'Шлюб не вказано',
        'Parent unknown': 'Хтось із батьків невідомий',
        'Adopted': 'Усиновлення',
        'Challenged': 'Спорідненість під сумнівом',
        'Omitted': 'Частина рідні поза схемою',
        'ABT': 'бл.',
        'BEF': 'до',
        'AFT': 'після',
        'CAL': 'розр.',
        'EST': 'орієнт.',
        'FROM': 'з',
        'TO': 'до',
        'INT': 'за оцінкою',
        'birth': 'нар.',
        'death': 'пом.',
        'born': 'Народження',
        'died': 'Смерть',
        'bap': 'хрещ.', 'bur': 'пох.', 'crem': 'крем.',
        'baptised': 'Хрещення', 'buried': 'Поховання', 'cremated': 'Кремація',
        'search': 'Пошук за іменем',
        'out': 'Зменшити',
        'in': 'Збільшити',
        'zoom': 'Масштаб',
        'fit': 'Умістити',
        'whole': 'Показати все дерево',
        'print': 'Друк плаката',
        'browse': 'Список імен',
        'tip': 'Змінюйте масштаб двома пальцями. Торкніться імені, щоб побачити рідних.',
        'map': 'Оглядова карта',
        'instructions': 'Перетягуйте дерево для переміщення. Змінюйте масштаб клавішами плюс і мінус. '
                        'Вибирайте людей клавішами зі стрілками.',
        'panel': 'Особа та її рідні',
        'selected': 'Вибрана особа',
        'close': 'Закрити й показати все дерево',
        'empty': 'Збігів немає.',
        'matches': 'Збіги',
        'all': 'Усе дерево',
        'parents': 'Батьки',
        'one': 'Один із батьків невідомий.',
        'none': 'Батьки невідомі.',
        'full': 'Рідні брати й сестри',
        'half': 'Неповнорідні брати й сестри',
        'possible': 'Можливо, спільні батько або мати',
        'siblings': 'Брати й сестри',
        'incomplete': 'Відомості про батьків неповні.',
        'step': 'Зведені брати й сестри',
        'partner': 'Партнер',
        'missing': 'Партнер невідомий',
        'children': 'Діти',
        'ancestors': 'Предки',
        'descendants': 'Нащадки',
        'explore': 'Навігація',
        'help': 'Виберіть ім’я, щоб побачити рідних. Натисніть Escape, щоб побачити все дерево.',
        'kin': {'parent': ['батько', 'мати', 'хтось із батьків'],
                'child': ['син', 'донька', 'дитина'],
                'full': ['рідний брат', 'рідна сестра', 'спільні обоє батьків'],
                'half': ['неповнорідний брат', 'неповнорідна сестра', 'брат або сестра'],
                'side': ['спільний батько', 'спільна мати', 'хтось із батьків спільний'],
                'step': ['зведений брат', 'зведена сестра', 'зведений брат або сестра'],
                'stepParent': ['вітчим', 'мачуха', 'вітчим або мачуха'],
                'spouse': ['партнер', 'партнерка', 'пара'],
                'possible': ['брат', 'сестра', 'брат або сестра'],
                'grandparent': ['дідусь', 'бабуся', 'дідусь або бабуся'],
                'grandchild': ['онук', 'онука', 'онук або онука'],
                'ancestor': ['предок', 'прародичка', 'предок'],
                'descendant': ['нащадок', 'нащадок', 'нащадок']}},
 'pl': {'title': 'Drzewo genealogiczne',
        'template': 'Drzewo rodziny {name}',
        'people': 'Osoby',
        'generations': 'Pokolenia',
        'unions': 'Związki',
        'group': 'Osobna grupa',
        'legend': 'Więzi rodzinne',
        'order': 'Kolejność związków',
        'more': 'Pominięci krewni',
        'unknown': 'Nieznane imię',
        'private': 'Dane ukryte',
        'privacy': 'Osoba żyje lub brak dat',
        'living': 'Osoby żyjące są widoczne',
        'secure': 'Imię, nazwisko i daty są ukryte.',
        'Married': 'Ślub',
        'Divorced': 'Rozwód',
        'Union unrecorded': 'Ślub nie wpisany',
        'Parent unknown': 'Nieznany rodzic',
        'Adopted': 'Adopcja',
        'Challenged': 'Pokrewieństwo niepewne',
        'Omitted': 'Pominięci krewni',
        'ABT': 'ok.',
        'BEF': 'przed',
        'AFT': 'po',
        'CAL': 'obl.',
        'EST': 'szac.',
        'FROM': 'od',
        'TO': 'do',
        'INT': 'wg interpretacji',
        'birth': 'ur.',
        'death': 'zm.',
        'born': 'Narodziny',
        'died': 'Śmierć',
        'bap': 'chrz.', 'bur': 'poch.', 'crem': 'krem.',
        'baptised': 'Chrzest', 'buried': 'Pogrzeb', 'cremated': 'Kremacja',
        'search': 'Znajdź osobę',
        'out': 'Pomniejsz',
        'in': 'Powiększ',
        'zoom': 'Skala',
        'fit': 'Dopasuj',
        'whole': 'Pokaż całe drzewo',
        'print': 'Drukuj plakat',
        'browse': 'Lista osób',
        'tip': 'Zmień skalę dwoma palcami. Dotknij imienia, aby zobaczyć krewnych.',
        'map': 'Mapa poglądowa',
        'instructions': 'Przeciągnij drzewo, aby je przesunąć. Zmień skalę klawiszami plus i minus. Wybierz '
                        'osobę klawiszami strzałek.',
        'panel': 'Osoba i jej krewni',
        'selected': 'Wybrana osoba',
        'close': 'Zamknij i pokaż całe drzewo',
        'empty': 'Brak pasujących osób.',
        'matches': 'Wyniki',
        'all': 'Całe drzewo',
        'parents': 'Rodzice',
        'one': 'Brak danych o jednym z rodziców.',
        'none': 'Rodzice nieznani.',
        'full': 'Rodzeństwo rodzone',
        'half': 'Rodzeństwo przyrodnie',
        'possible': 'Możliwe rodzeństwo przyrodnie',
        'siblings': 'Rodzeństwo',
        'incomplete': 'Dane o rodzicach są niepełne.',
        'step': 'Rodzeństwo przybrane',
        'partner': 'Partner',
        'missing': 'Brak danych o partnerze',
        'children': 'Dzieci',
        'ancestors': 'Przodkowie',
        'descendants': 'Potomkowie',
        'explore': 'Nawigacja',
        'help': 'Wybierz imię, aby zobaczyć krewnych. Naciśnij Escape, aby zobaczyć całe drzewo.',
        'kin': {'parent': ['ojciec', 'matka', 'rodzic'],
                'child': ['syn', 'córka', 'dziecko'],
                'full': ['brat rodzony', 'siostra rodzona', 'rodzeństwo rodzone'],
                'half': ['brat przyrodni', 'siostra przyrodnia', 'rodzeństwo przyrodnie'],
                'side': ['wspólny ojciec', 'wspólna matka', 'wspólny rodzic'],
                'step': ['brat przybrany', 'siostra przybrana', 'rodzeństwo przybrane'],
                'stepParent': ['ojczym', 'macocha', 'ojczym lub macocha'],
                'spouse': ['partner', 'partnerka', 'osoba w związku'],
                'possible': ['brat', 'siostra', 'rodzeństwo'],
                'grandparent': ['dziadek', 'babcia', 'dziadek lub babcia'],
                'grandchild': ['wnuk', 'wnuczka', 'wnuk lub wnuczka'],
                'ancestor': ['przodek', 'przodkini', 'przodek rodziny'],
                'descendant': ['potomek', 'potomkini', 'osoba z rodu']}},
 'lv': {'title': 'Dzimtas koks',
        'template': 'Dzimtas koks · {name}',
        'people': 'Personas',
        'generations': 'Paaudzes',
        'unions': 'Savienības',
        'group': 'Nesaistīta grupa',
        'legend': 'Ģimenes saites',
        'order': 'Savienību secība',
        'more': 'Daļa radinieku nav parādīta',
        'unknown': 'Vārds nav zināms',
        'private': 'Privāti',
        'privacy': 'Dzīva persona vai trūkst datumu',
        'living': 'Dzīvas personas ir redzamas',
        'secure': 'Vārds un datumi ir privāti.',
        'Married': 'Laulība',
        'Divorced': 'Laulības šķiršana',
        'Union unrecorded': 'Laulība nav ievadīta',
        'Parent unknown': 'Nezināms vecāks',
        'Adopted': 'Adopcija',
        'Challenged': 'Apstrīdēta izcelsme',
        'Omitted': 'Daļa radinieku nav parādīta',
        'ABT': 'ap',
        'BEF': 'pirms',
        'AFT': 'pēc',
        'CAL': 'aprēķ.',
        'EST': 'apt.',
        'FROM': 'no',
        'TO': 'līdz',
        'INT': 'interpret.',
        'birth': 'dz.',
        'death': 'mir.',
        'born': 'Dzimšana',
        'died': 'Miršana',
        'bap': 'krist.', 'bur': 'apb.', 'crem': 'krem.',
        'baptised': 'Kristības', 'buried': 'Apbedīšana', 'cremated': 'Kremācija',
        'search': 'Meklēt personu',
        'out': 'Tālināt',
        'in': 'Tuvināt',
        'zoom': 'Mērogs',
        'fit': 'Viss koks',
        'whole': 'Rādīt visu koku',
        'print': 'Drukāt plakātu',
        'browse': 'Vārdu saraksts',
        'tip': 'Mainiet mērogu ar diviem pirkstiem. Pieskarieties vārdam, lai redzētu radiniekus.',
        'map': 'Pārskata karte',
        'instructions': 'Velciet koku, lai to pārvietotu. Mainiet mērogu ar plusa vai mīnusa taustiņu. '
                        'Izvēlieties personu ar bulttaustiņiem.',
        'panel': 'Persona un radinieki',
        'selected': 'Izvēlētā persona',
        'close': 'Aizvērt un rādīt visu koku',
        'empty': 'Nav atbilstošu vārdu.',
        'matches': 'Rezultāti',
        'all': 'Viss koks',
        'parents': 'Vecāki',
        'one': 'Viens no vecākiem nav zināms.',
        'none': 'Vecāki nav zināmi.',
        'full': 'Brāļi un māsas ar abiem kopīgiem vecākiem',
        'half': 'Pusbrāļi un pusmāsas',
        'possible': 'Iespējamie pusbrāļi un pusmāsas',
        'siblings': 'Brāļi un māsas',
        'incomplete': 'Trūkst ziņu par vecākiem.',
        'step': 'Patēva vai pamātes bērni',
        'partner': 'Partneris vai partnere',
        'missing': 'Nav ziņu par partneri',
        'children': 'Bērni',
        'ancestors': 'Senči',
        'descendants': 'Pēcnācēji',
        'explore': 'Izpēte',
        'help': 'Izvēlieties vārdu, lai redzētu radiniekus. Nospiediet Escape, lai redzētu visu koku.',
        'kin': {'parent': ['tēvs', 'māte', 'viens no vecākiem'],
                'child': ['dēls', 'meita', 'bērns'],
                'full': ['brālis (abi vecāki)', 'māsa (abi vecāki)', 'abi vecāki kopīgi'],
                'half': ['pusbrālis', 'pusmāsa', 'pusbrālis vai pusmāsa'],
                'side': ['kopīgs tēvs', 'kopīga māte', 'viens kopīgs vecāks'],
                'step': ['patēva vai pamātes dēls', 'patēva vai pamātes meita', 'patēva vai pamātes bērns'],
                'stepParent': ['patēvs', 'pamāte', 'patēvs vai pamāte'],
                'spouse': ['partneris', 'partnere', 'partneris vai partnere'],
                'possible': ['brālis', 'māsa', 'brālis vai māsa'],
                'grandparent': ['vectēvs', 'vecmāmiņa', 'viens no vecvecākiem'],
                'grandchild': ['mazdēls', 'mazmeita', 'mazbērns'],
                'ancestor': ['sencis', 'sence', 'viens no senčiem'],
                'descendant': ['pēcnācējs', 'pēcnācēja', 'pēcnācējs vai pēcnācēja']}},
 'de': {'title': 'Stammbaum',
        'template': 'Stammbaum {name}',
        'people': 'Personen',
        'generations': 'Generationen',
        'unions': 'Verbindungen',
        'group': 'Separate Gruppe',
        'legend': 'Beziehungen',
        'order': 'Reihenfolge der Verbindungen',
        'more': 'Verwandte ausgeblendet',
        'unknown': 'Name unbekannt',
        'private': 'Privat',
        'privacy': 'Lebt oder Daten fehlen',
        'living': 'Lebende Personen sind sichtbar',
        'secure': 'Name und Lebensdaten sind privat.',
        'Married': 'Heirat',
        'Divorced': 'Scheidung',
        'Union unrecorded': 'Heirat nicht eingetragen',
        'Parent unknown': 'Elternteil unbekannt',
        'Adopted': 'Adoption',
        'Challenged': 'Abstammung strittig',
        'Omitted': 'Verwandte ausgeblendet',
        'ABT': 'um',
        'BEF': 'vor',
        'AFT': 'nach',
        'CAL': 'errechn.',
        'EST': 'gesch.',
        'FROM': 'ab',
        'TO': 'bis',
        'INT': 'gedeutet',
        'birth': 'geb.',
        'death': 'gest.',
        'born': 'Geburt',
        'died': 'Tod',
        'bap': 'get.', 'bur': 'begr.', 'crem': 'eingeäsch.',
        'baptised': 'Taufe', 'buried': 'Begräbnis', 'cremated': 'Einäscherung',
        'search': 'Person suchen',
        'out': 'Verkleinern',
        'in': 'Vergrößern',
        'zoom': 'Ansicht',
        'fit': 'Einpassen',
        'whole': 'Ganzen Stammbaum anzeigen',
        'print': 'Poster drucken',
        'browse': 'Namensliste',
        'tip': 'Zoomen Sie mit zwei Fingern. Tippen Sie auf einen Namen, um die Verwandten zu sehen.',
        'map': 'Übersichtskarte',
        'instructions': 'Ziehen Sie den Stammbaum, um den Ausschnitt zu verschieben. Zoomen Sie mit Plus oder '
                        'Minus. Wechseln Sie mit den Pfeiltasten zwischen Personen.',
        'panel': 'Person und Verwandte',
        'selected': 'Ausgewählte Person',
        'close': 'Schließen und ganzen Stammbaum anzeigen',
        'empty': 'Kein passender Name.',
        'matches': 'Treffer',
        'all': 'Ganzer Stammbaum',
        'parents': 'Eltern',
        'one': 'Ein Elternteil ist unbekannt.',
        'none': 'Die Eltern sind unbekannt.',
        'full': 'Vollgeschwister',
        'half': 'Halbgeschwister',
        'possible': 'Mögliche Halbgeschwister',
        'siblings': 'Geschwister',
        'incomplete': 'Die Angaben zu den Eltern sind unvollständig.',
        'step': 'Stiefgeschwister',
        'partner': 'Partner oder Partnerin',
        'missing': 'Keine Partnerangabe',
        'children': 'Kinder',
        'ancestors': 'Vorfahren',
        'descendants': 'Nachkommen',
        'explore': 'Erkunden',
        'help': 'Wählen Sie einen Namen, um die Verwandten zu sehen. Drücken Sie Escape für den ganzen '
                'Stammbaum.',
        'kin': {'parent': ['Vater', 'Mutter', 'Elternteil'],
                'child': ['Sohn', 'Tochter', 'Kind'],
                'full': ['Vollbruder', 'Vollschwester', 'Vollgeschwister'],
                'half': ['Halbbruder', 'Halbschwester', 'Halbgeschwister'],
                'side': ['gleicher Vater', 'gleiche Mutter', 'gemeinsamer Elternteil'],
                'step': ['Stiefbruder', 'Stiefschwester', 'Stiefgeschwister'],
                'stepParent': ['Stiefvater', 'Stiefmutter', 'Stiefelternteil'],
                'spouse': ['Partner', 'Partnerin', 'Partner oder Partnerin'],
                'possible': ['Bruder', 'Schwester', 'Geschwister'],
                'grandparent': ['Großvater', 'Großmutter', 'Großelternteil'],
                'grandchild': ['Enkel', 'Enkelin', 'Enkelkind'],
                'ancestor': ['Vorfahre', 'Vorfahrin', 'Vorfahre oder Vorfahrin'],
                'descendant': ['Nachkomme', 'Nachkommin', 'Nachkomme oder Nachkommin']}},
 'es': {'title': 'Árbol genealógico',
        'template': 'Familia {name}',
        'people': 'Personas',
        'generations': 'Generaciones',
        'unions': 'Uniones',
        'group': 'Grupo sin vínculo',
        'legend': 'Parentescos',
        'order': 'Orden de las uniones',
        'more': 'Familiares omitidos',
        'unknown': 'Nombre desconocido',
        'private': 'Datos privados',
        'privacy': 'Vive o faltan fechas',
        'living': 'Se muestran personas vivas',
        'secure': 'El nombre y las fechas son privados.',
        'Married': 'Matrimonio',
        'Divorced': 'Divorcio',
        'Union unrecorded': 'Matrimonio no indicado',
        'Parent unknown': 'Progenitor desconocido',
        'Adopted': 'Adopción',
        'Challenged': 'Filiación en duda',
        'Omitted': 'Familiares omitidos',
        'ABT': 'aprox.',
        'BEF': 'antes de',
        'AFT': 'después de',
        'CAL': 'calc.',
        'EST': 'est.',
        'FROM': 'desde',
        'TO': 'hasta',
        'INT': 'interp.',
        'birth': 'n.',
        'death': 'f.',
        'born': 'Nacimiento',
        'died': 'Fallecimiento',
        'bap': 'baut.', 'bur': 'sep.', 'crem': 'crem.',
        'baptised': 'Bautismo', 'buried': 'Entierro', 'cremated': 'Cremación',
        'search': 'Buscar a una persona',
        'out': 'Alejar',
        'in': 'Acercar',
        'zoom': 'Escala',
        'fit': 'Ajustar',
        'whole': 'Ver todo el árbol',
        'print': 'Imprimir póster',
        'browse': 'Ver nombres',
        'tip': 'Pellizca para cambiar la escala. Toca un nombre para ver a sus familiares.',
        'map': 'Vista general',
        'instructions': 'Arrastra para desplazarte. Usa más o menos para cambiar la escala. Usa las flechas '
                        'para pasar de una persona a otra.',
        'panel': 'Persona y familiares',
        'selected': 'Persona seleccionada',
        'close': 'Cerrar y ver todo el árbol',
        'empty': 'No hay nombres que coincidan.',
        'matches': 'Coincidencias',
        'all': 'Árbol completo',
        'parents': 'Padres',
        'one': 'Falta un progenitor.',
        'none': 'Padres desconocidos.',
        'full': 'Hermanos de padre y madre',
        'half': 'Medios hermanos',
        'possible': 'Posibles medios hermanos',
        'siblings': 'Hermanos',
        'incomplete': 'Faltan datos de los padres.',
        'step': 'Hermanastros',
        'partner': 'Pareja',
        'missing': 'Pareja desconocida',
        'children': 'Hijos',
        'ancestors': 'Antepasados',
        'descendants': 'Descendientes',
        'explore': 'Explorar',
        'help': 'Elige un nombre para ver a sus familiares. Pulsa Escape para ver todo el árbol.',
        'kin': {'parent': ['padre', 'madre', 'padre o madre'],
                'child': ['hijo', 'hija', 'hijo/a'],
                'full': ['hermano carnal', 'hermana carnal', 'hermano/a carnal'],
                'half': ['medio hermano', 'media hermana', 'medio/a hermano/a'],
                'side': ['mismo padre', 'misma madre', 'un progenitor común'],
                'step': ['hermanastro', 'hermanastra', 'hermanastro/a'],
                'stepParent': ['padrastro', 'madrastra', 'pareja de un progenitor'],
                'spouse': ['pareja', 'pareja', 'pareja'],
                'possible': ['hermano', 'hermana', 'hermano/a'],
                'grandparent': ['abuelo', 'abuela', 'abuelo/a'],
                'grandchild': ['nieto', 'nieta', 'nieto/a'],
                'ancestor': ['antepasado', 'antepasada', 'antepasado/a'],
                'descendant': ['descendiente', 'descendiente', 'descendiente']}},
 'fr': {'title': 'Arbre généalogique',
        'template': 'Famille {name}',
        'people': 'Personnes',
        'generations': 'Générations',
        'unions': 'Unions',
        'group': 'Groupe sans lien',
        'legend': 'Liens de parenté',
        'order': 'Ordre des unions',
        'more': 'Proches omis',
        'unknown': 'Nom inconnu',
        'private': 'Fiche privée',
        'privacy': 'En vie ou dates insuffisantes',
        'living': 'Personnes en vie affichées',
        'secure': 'Le nom et les dates restent privés.',
        'Married': 'Mariage',
        'Divorced': 'Divorce',
        'Union unrecorded': 'Mariage non indiqué',
        'Parent unknown': 'Parent inconnu',
        'Adopted': 'Adoption',
        'Challenged': 'Filiation contestée',
        'Omitted': 'Proches omis',
        'ABT': 'vers',
        'BEF': 'av.',
        'AFT': 'apr.',
        'CAL': 'calc.',
        'EST': 'est.',
        'FROM': 'depuis',
        'TO': 'jusqu’en',
        'INT': 'interpr.',
        'birth': '°',
        'death': '†',
        'born': 'Naissance',
        'died': 'Décès',
        'bap': 'bapt.', 'bur': 'inh.', 'crem': 'crém.',
        'baptised': 'Baptême', 'buried': 'Inhumation', 'cremated': 'Crémation',
        'search': 'Chercher une personne',
        'out': 'Réduire',
        'in': 'Agrandir',
        'zoom': 'Échelle',
        'fit': 'Ajuster',
        'whole': 'Voir tout l’arbre',
        'print': 'Imprimer l’affiche',
        'browse': 'Parcourir les noms',
        'tip': 'Pincez pour changer l’échelle. Touchez un nom pour voir ses proches.',
        'map': 'Vue d’ensemble',
        'instructions': 'Faites glisser l’arbre pour le déplacer. Utilisez plus ou moins pour changer '
                        'l’échelle. Utilisez les flèches pour passer d’une personne à l’autre.',
        'panel': 'Personne et proches',
        'selected': 'Personne sélectionnée',
        'close': 'Fermer et voir tout l’arbre',
        'empty': 'Aucun nom ne correspond.',
        'matches': 'Résultats',
        'all': 'Arbre entier',
        'parents': 'Parents',
        'one': 'Un parent reste inconnu.',
        'none': 'Parents inconnus.',
        'full': 'Frères et sœurs germains',
        'half': 'Demi-frères et demi-sœurs',
        'possible': 'Demi-frères et demi-sœurs possibles',
        'siblings': 'Frères et sœurs',
        'incomplete': 'Il manque des données sur les parents.',
        'step': 'Quasi-frères et quasi-sœurs',
        'partner': 'Partenaire',
        'missing': 'Partenaire inconnu',
        'children': 'Enfants',
        'ancestors': 'Ancêtres',
        'descendants': 'Descendance',
        'explore': 'Explorer',
        'help': 'Choisissez un nom pour voir ses proches. Appuyez sur Échap pour voir tout l’arbre.',
        'kin': {'parent': ['père', 'mère', 'parent'],
                'child': ['fils', 'fille', 'enfant'],
                'full': ['frère germain', 'sœur germaine', 'fratrie germaine'],
                'half': ['demi-frère', 'demi-sœur', 'demi-fratrie'],
                'side': ['même père', 'même mère', 'un parent commun'],
                'step': ['quasi-frère', 'quasi-sœur', 'quasi-fratrie'],
                'stepParent': ['beau-père', 'belle-mère', 'partenaire du parent'],
                'spouse': ['partenaire', 'partenaire', 'partenaire'],
                'possible': ['frère', 'sœur', 'frère ou sœur'],
                'grandparent': ['grand-père', 'grand-mère', 'grand-parent'],
                'grandchild': ['petit-fils', 'petite-fille', 'petit-enfant'],
                'ancestor': ['ancêtre', 'ancêtre', 'ancêtre'],
                'descendant': ['descendant', 'descendante', 'descendance']}}}
# The words for parents who are not birth parents. A page gets them only if it needs them.
TIES = {'en': {'Foster': 'Foster family', 'Stepparent': 'Step-parent', 'Nonbirth': 'No birth link recorded', 'bond': 'Siblings not by birth',
               'stepChild': ['stepson', 'stepdaughter', 'stepchild']},
        'ru': {'Foster': 'Приёмная семья', 'Stepparent': 'Отчим или мачеха', 'Nonbirth': 'Кровное родство не указано', 'bond': 'Некровные братья и сёстры',
               'stepChild': ['пасынок', 'падчерица', 'пасынок или падчерица']},
        'uk': {'Foster': 'Прийомна сім’я', 'Stepparent': 'Вітчим або мачуха', 'Nonbirth': 'Кровну спорідненість не вказано', 'bond': 'Некровні брати й сестри',
               'stepChild': ['пасинок', 'пасербиця', 'пасинок або пасербиця']},
        'pl': {'Foster': 'Rodzina zastępcza', 'Stepparent': 'Ojczym lub macocha', 'Nonbirth': 'Brak zapisu o więzi biologicznej', 'bond': 'Rodzeństwo niebiologiczne',
               'stepChild': ['pasierb', 'pasierbica', 'pasierb lub pasierbica']},
        'lv': {'Foster': 'Audžuģimene', 'Stepparent': 'Patēvs vai pamāte', 'Nonbirth': 'Asinsradniecība nav norādīta', 'bond': 'Nebioloģiskie brāļi un māsas',
               'stepChild': ['padēls', 'pameita', 'padēls vai pameita']},
        'de': {'Foster': 'Pflegefamilie', 'Stepparent': 'Stiefelternteil', 'Nonbirth': 'Nicht als leiblich angegeben', 'bond': 'Nicht leibliche Geschwister',
               'stepChild': ['Stiefsohn', 'Stieftochter', 'Stiefkind']},
        'es': {'Foster': 'Familia de acogida', 'Stepparent': 'Padrastro o madrastra', 'Nonbirth': 'Vínculo biológico no indicado', 'bond': 'Hermanos no biológicos',
               'stepChild': ['hijastro', 'hijastra', 'hijastro/a']},
        'fr': {'Foster': 'Famille d’accueil', 'Stepparent': 'Beau-parent', 'Nonbirth': 'Lien biologique non indiqué', 'bond': 'Frères et sœurs non biologiques',
               'stepChild': ['beau-fils', 'belle-fille', 'enfant du partenaire']}}
# The names of the Hebrew and of the French Republican calendar.
CALENDARS = {'en': ('Hebrew calendar', 'French Republican calendar'), 'ru': ('еврейский календарь', 'французский республиканский календарь'),
             'uk': ('єврейський календар', 'французький республіканський календар'), 'pl': ('kalendarz żydowski', 'francuski kalendarz republikański'),
             'lv': ('ebreju kalendārs', 'Francijas Republikas kalendārs'), 'de': ('jüdischer Kalender', 'französischer Revolutionskalender'),
             'es': ('calendario hebreo', 'calendario republicano francés'), 'fr': ('calendrier hébraïque', 'calendrier républicain')}
# The marks of a link from a child to a parent, with their signs on the picture. A birth link has no mark.
SIGNS = {'Adopted': '+', 'Foster': '=', 'Stepparent': '~', 'Nonbirth': '!', 'Challenged': '?'}
NOT_KIN = re.compile('Foster|Stepparent|Nonbirth')
NO_BIRTH = re.compile('Adopted|Disproven|'+NOT_KIN.pattern)
LANG = 'en'
T = LANGUAGES[LANG]


def esc(s):
    return html.escape(str(s))


def value(n, tag):
    return next(iter(n.values(tag)), '') if n else ''


def event(n, tag, part='DATE'):
    """Return the date or place of an event, unless the file marks the event as private."""
    e = n.first(tag)
    return '' if e and restricted(e) else value(e, part)


def years(s):
    # 0000 and 01/01/0001 stand for a year that nobody knows.
    return [int(y) for y in re.findall(r'(?<!\d)\d{3,4}(?!\d)', s) if int(y)>9]


def dual_years(s):
    """Return the text of each year that has two numbers, such as {1731: '1731/32'}. In some old calendars the year began in March."""
    return {int(a): f'{a}/{b}' for a,b in re.findall(r'(?<![\d/])(\d{3,4})/(\d{1,2})(?![\d/])', s) if (int(a)+1)%10**len(b)==int(b)}


def common_years(s):
    """Return the years of a date in the Gregorian or the Julian calendar. A text in brackets counts only if it stands alone."""
    return [] if OTHER_CALENDAR.search(s.upper()) else years(s.partition('(')[0]) or years(s)


def qualifier(s):
    """Return ABT, CAL, EST, INT, BEF, AFT, FROM or TO for a date without an exact year, or ''. The two years of a range tell it themselves."""
    text = unicodedata.normalize('NFC', ' '.join(CALENDAR.sub(' ', s.upper()).split()))
    text = text.partition('(')[0].strip() or text.strip('( ')
    first = text.split()[0].rstrip('.') if text else ''
    if first in ('ABT','CAL','EST','BEF','AFT','FROM','TO','INT'):
        return first
    found = next((key for key, words in QUALIFIERS.items() if words.match(text)), '')
    if found or not open_ended(text):
        return found or ('ABT' if '?' in text or re.search(r"\d{3}0['’]?-?[^\W\d_]", text) else '')
    return 'FROM' if START.match(text) else 'AFT'


@lru_cache(maxsize=None)
def year_parts(s):
    """Return the qualifier and the year or years of a date. The picture asks for the same date many times."""
    nums = common_years(s)
    if not nums:
        return '', ''
    dual = dual_years(s)
    label = dual.get(nums[0], str(nums[0]))
    if len(nums) > 1:
        label += '–' + dual.get(nums[-1], str(nums[-1]))
    return qualifier(s), label


def year_label(s):
    key, label = year_parts(s) if s else ('', '')
    return (T[key]+' ' if key else '') + label


def other_year(s, lang):
    """Return the year of a Hebrew or French Republican date with the name of the calendar, or '' if the date gives no clear year."""
    text = s.upper().partition('(')[0]
    names = [i for i, word in enumerate(('HEBREW', 'FRENCH')) if word in text]
    if len(names)!=1 or not OTHER_CALENDAR.search(text):
        return ''
    low, high = ((3761, 6500), (1, 14))[names[0]]
    parts = [part for part in re.split(r'\b(?:AND|TO)\b', CALENDAR.sub(' ', text)) if re.search(r'\d', part)]
    found = [int(last[1]) if (last := re.search(r'(\d+)\W*$', part)) else 0 for part in parts]
    if not found or not all(low<=year<=high for year in found):
        return ''
    key = qualifier(s)
    return (LANGUAGES[lang][key]+' ' if key else '') + '–'.join(map(str, found)) + f' ({CALENDARS[lang][names[0]]})'


def date_label(s):
    """Return the text for the panel. The picture itself shows only years of the common calendars."""
    return year_label(s) or other_year(s, LANG)


MONTHS = 'JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split()
MONTH_NAMES = {
    "en": "January February March April May June July August September October November December",
    "ru": "январь февраль март апрель май июнь июль август сентябрь октябрь ноябрь декабрь",
    "uk": "січень лютий березень квітень травень червень липень серпень вересень жовтень листопад грудень",
    "pl": "styczeń luty marzec kwiecień maj czerwiec lipiec sierpień wrzesień październik listopad grudzień",
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
    "lv": "janvāris februāris marts aprīlis maijs jūnijs jūlijs augusts septembris oktobris novembris decembris",
    "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
}
# After a day, these languages use another form of the month.
DAY_MONTHS = {
    "ru": "января февраля марта апреля мая июня июля августа сентября октября ноября декабря",
    "uk": "січня лютого березня квітня травня червня липня серпня вересня жовтня листопада грудня",
    "pl": "stycznia lutego marca kwietnia maja czerwca lipca sierpnia września października listopada grudnia",
}


def spoken(year, month, day=0):
    """Return a month of a year, or a day, in the language of the page."""
    name = (DAY_MONTHS if day and LANG in DAY_MONTHS else MONTH_NAMES)[LANG].split()[month-1]
    if LANG == 'lv':
        return f'{year}. gada ' + (f'{day}. ' if day else '') + name
    join = ' de ' if LANG == 'es' else ' '
    return (f'{day}' + ('.' if LANG == 'de' else 'er' if LANG == 'fr' and day == 1 else '') + join if day else '') + name + join + str(year)


def full_date(s):
    """Return the day or the month of a date for the panel, or '' if the date gives only years or is not clear."""
    years = common_years(s) if s else []
    found = set(days(re.sub(r'^\s*AFT\.? ', '', s.upper()))) if len(years) == 1 and 'JULIAN' not in s.upper() else ()
    month, day = found.pop() if len(found) == 1 else (0, 0)
    key = qualifier(s) if month else ''
    # A word such as "before" needs a case that these names do not have.
    if not month or key and (LANG == 'lv' or not day and LANG in DAY_MONTHS):
        return ''
    return (T[key]+' ' if key else '') + spoken(years[0], month, day)


WORD = r'(?<![^\W\d_])(?:%s)(?![^\W\d_])'
OPEN_END = re.compile(r'[>≥]|\d ?\+|'+WORD % (
    'AFT|AFTER|SINCE|LATER|ONWARDS?|NOT BEFORE|NO EARLIER|PO|PÓŹNIEJ|NIE WCZEŚNIEJ|NACH|SEIT|AB|SPÄTER|NICHT VOR|ПОСЛЕ|ПОЗЖЕ|НЕ РАНЕЕ|НЕ РАНЬШЕ'
    '|ПІСЛЯ|ПІЗНІШЕ|НЕ РАНІШЕ|PĒC|VĒLĀK|DESPUÉS|MÁS TARDE|NO ANTES|DEPUIS|APRÈS|PLUS TARD|PAS AVANT|PARTIRE?|DOPO|NON PRIMA|DEPOIS|NÃO ANTES'
    '|EFTER|ETTER|SENERE|SENARE|NA|DUPĂ|DUPA|PÄRAST|ΜΕΤ[ΆΑ]|SONRA(?:SI)?|NAKON|СЛЕД|JÄLKEEN|UTÁN'))
# With one of these words, a second year gives the end.
START = re.compile(WORD % 'FROM|OD|VON|С|З|ВІД|NO|DESDE|DAL|FRÅN|VANAF|FRA')
# In a phrase, these words count only close before a year: "nach 1850" is open, and "nach dem Kirchenbuch" or "from the parish register" is not.
STRAY = re.compile(WORD % 'PO|NACH|AB|PĒC|NA|FROM|OD|VON|С|З|ВІД|NO|DESDE|DAL|FRÅN|VANAF|FRA'
                   + r'(?!(?: (?!THE (?!YEAR))[^\W_]+\.?){0,2} ?\d{4}(?!\d))')
UNENDED = re.compile(r'^BET(?!.*\bAND\b)|(?:\b(?:AND|TO)|[–-])\W*$')
CALENDAR = re.compile(r'@#D[^@]*@')
# Words of other programs at the start of a date. The key is the GEDCOM word for the same.
QUALIFIERS = {key: re.compile(rf'(?:{words})\b') for key, words in {
    'TO': 'UNTIL|TILL|BIS|LĪDZ|HASTA|JUSQU|(?:NOT|NO|НЕ|NICHT|NIE|PAS|NE) (?:LATER|AFTER|ПОЗЖЕ|ПОЗДНЕЕ|ПІЗНІШЕ|SPÄTER|NACH|PÓŹNIEJ|PLUS TARD|APRÈS|MÁS TARDE|VĒLĀK)',
    'ABT': 'ABOUT|CIRCA|CA|C|ОК|ОКОЛО|БЛ|БЛИЗЬКО|OK|OKOŁO|UM|ETWA|VERS|ENV|HACIA',
    'BEF': 'BEFORE|ДО|PRZED|VOR|PIRMS|AVANT|ANTES', 'AFT': 'AFTER|ПОСЛЕ|ПІСЛЯ|PO|NACH|PĒC|APRÈS|DESPUÉS'}.items()}
OTHER_CALENDAR = re.compile(r'@#D(?!GREGORIAN@|JULIAN@)|'+WORD % r'HEBREW|FRENCH_R|ISLAMIC|HIJRI|[AS]\.? ?H|BUDDHIST|SAKA')


def spelled(when, tag=None):
    """Return the text of a date, or of its PHRASE lines, in capitals and without double spaces."""
    text = ' '.join(when.values(tag)) if tag else when.value
    return unicodedata.normalize('NFC', ' '.join(text.upper().split()))


def days(text):
    """Return each (month, day) that a date with one year can mean, with 0 for a missing part, or [] if a part of it cannot be read."""
    text = re.sub(r'^(?:ABT|CAL|EST|BEF|INT)\.? ', '', ' '.join(CALENDAR.sub(' ', text.upper()).split()))
    if found := re.fullmatch(r'(?:(?:(\d\d?) )?(%s) )?\d{4}' % '|'.join(MONTHS), text):
        read = [(MONTHS.index(found[2])+1 if found[2] else 0, int(found[1] or 0))]
    elif found := re.fullmatch(r'\d{4}([-./])(\d\d?)(?:\1(\d\d?))?', text):
        read = [(int(found[2]), int(found[3] or 0))]
    elif found := re.fullmatch(r'(?:(\d\d?)[-./])?(\d\d?)[-./]\d{4}', text):
        # 05/06/2020 is a day in May or in June.
        a, b = int(found[1] or 0), int(found[2])
        read = [(b, a), (a, b)] if found[1] else [(b, 0)]
    else:
        read = []
    return [(month, day) for month,day in read if month<=12 and day<=31]


NUMERIC = re.compile(r'(?<!\d)(?:(?:\d\d?(?:\. |[-./ ])){1,2}\d{4}|\d{4}(?:[-./]\d\d?){1,2})(?!\d)')


def moment(text, pick=min):
    """Return year, month and day of the first date in a text, with 0 for a missing part. `pick` chooses between the days that 04/03/2020 can mean."""
    y = common_years(text)
    if not y:
        return None
    parts = text.upper().split()
    month = next((i+1 for i,t in enumerate(MONTHS) if t in parts), 0)
    day = next((int(t) for t in parts if t.isdigit() and len(t)<=2), 0)
    if month:
        return y[0], month, day
    # "AFT 04/03/2020" and "BET 04/03/2020 AND 2022" hold such a day beside other words, and some people write 04 03 2020.
    near = [found[0] for found in NUMERIC.finditer(text) if str(y[0]) in found[0]]
    return (y[0], *pick(days(text) or [d for part in near[:1] for d in days(re.sub(r'(?<=\d) ', '/', part).replace(' ', ''))], default=(month, day)))


def open_ended(text):
    return bool(OPEN_END.search(text) or START.search(text) and len(re.findall(r'\d{4}', text))<2)


def open_date(when):
    """Tell whether a DATE or its PHRASE names no end, such as "AFT 1990" or "after 1990"."""
    return open_ended(spelled(when)) or open_ended(STRAY.sub(' ', spelled(when, 'PHRASE')))


def last_years(text):
    """Return the years in a text, each as the last year that it can mean."""
    last = [int(n) for n in re.findall(r'(?<!\d)(\d{4})(?:\d{4})?(?!\d)', text)]
    # 1910S and 1910-Е name ten years, and 1900S can name a hundred. A Russian "1910Г." is one year.
    last += [int(n)+(99 if n.endswith('00') else 9) for n in re.findall(r"(\d{3}0)['’]?-?(?![ГР]\.?(?: |$))[^\W\d_]", text)]
    last += [int((a or b).ljust(4, '9')) for a, b in re.findall(r'(?<!\d)(?:(\d\d)(?:[?_X]{2}|--)|(\d{3})[?_X])(?!\d)', text)]
    for first, short in re.findall(r'(?<!\d)(\d{4}) ?[–/-] ?(\d{1,2})(?! ?[./–-] ?\d|\d)', text):
        end = int(first[:-len(short)]+short)
        end += 100 if len(short)==2 and end<int(first) else 0
        # 1910-05 is more likely May 1910 than a range up to 2005.
        last += [end] if end-int(first)<=50 or end//100==int(first)//100 else []
    return last


def old_date(when):
    """Tell whether a DATE proves a day over 110 years ago. None means that it holds no number. An unclear number proves nothing."""
    text = spelled(when)
    numbers = re.findall(r'\d+', text)
    if not numbers:
        return False if LIVING.search(text) else None
    if '?' in text or any(len(n)==3 or len(n)>4 or not n.isascii() for n in numbers) or max(map(len, numbers))<4:
        return False
    if open_date(when) or OTHER_CALENDAR.search(text):
        return False
    old = max(last_years(text)+last_years(spelled(when, 'PHRASE'))) < YEAR-110
    return None if old and min(last_years(text))<10 else old


def unsettled(when):
    """Tell whether the date of a death can end after today, or holds a year of zeros. An open date counts too, unless it is over 110 years old."""
    today = datetime.date.today()
    text = spelled(when)
    main, _, aside = text.partition('(')
    last = last_years(main)
    if last and min(last)<10:
        return True
    if OTHER_CALENDAR.search(text):
        # A Hebrew or an Islamic year begins in one common year and ends in the next.
        scale, start = next(((a, b) for word, a, b in (('HEBREW',1,-3761),('FRENCH',1,1792),('BUDDHIST',1,-543),('SAKA',1,78),('ISLAMIC',.970229,621.6),
                                                       ('HIJRI',.970229,621.6)) if word in text), (.970229, 621.6) if re.search(r'[AS]\.? ?H', text) else (1, 0))
        last = [int(y*scale+start)+1 for y in last]
    # A higher number in a remark is the number of a record.
    seen = last+[y for y in last_years(aside+' '+spelled(when, 'PHRASE')) if y<=today.year+100]
    if not seen or max(seen)>today.year:
        return bool(seen)
    if open_date(when) or UNENDED.search(main):
        return max(seen) >= today.year-110
    if max(seen)<today.year:
        return False
    # In this year, the last day counts. "BEF 2020" ends before the first day of 2020.
    key, now = qualifier(text), (today.month, today.day)
    exact = len(last)==1 and key in ('','BEF','INT')
    tail = re.split(r'\b(?:AND|TO)\b', main)[-1]
    read = days(tail) if common_years(tail)==[today.year] and (exact or any(name in tail for name in MONTHS)) else []
    end = max(((month or 1, day or 1) if key=='BEF' else (month or 12, day or 31) for month,day in read), default=(13,0))
    return end>now or end==now and key!='BEF' and not (exact and all(day for _,day in read))


LIVING = re.compile(r'\b(?:(?:still |now |currently )?(?:living|alive)|not (?:yet )?(?:dead|deceased|buried|cremated)|lebt|lebend|am leben'
                    r'|żyje|żyjąc[ya]|жив(?:[аыеі]|ой|ая|ий|[её]т|ут)?|не (?:умер|погиб|помер)(?:ла)?|dzīv(?:[sai]|o)|viv(?:[oae]|ante?s?)|en vie)\b', re.I)
STILL_LIVING = re.compile(r'\b(?:still (?:alive|living)|not (?:yet )?(?:dead|deceased|buried|cremated)|не (?:умер|погиб|помер)(?:ла)?|жив[а]?)\b', re.I)
DENIED = re.compile(r'\b(?:N|NO|NOT|NON|FALSE|NEVER|DENIED|НЕ|НЕТ|НІ|NIE|NICHT|NEIN|NĒ)\b|^0$', re.I)
# One of these texts under DEAT, beside a year, states the death. Longer texts can speak of a relative.
DIED = re.compile(r'(?:(?:was|has|is) )?(?:died|dead|deceased|killed|drowned|murdered|executed|stillborn|passed away|gestorben|verstorben|gefallen'
                  r'|zmar[łl]a?|poleg[łl]a?|zgin(?:ął|ęła)|умер(?:ла)?|погиб(?:ла)?|убита?|расстреляна?|помер(?:ла)?|загину(?:в|ла)|вбит(?:ий|а)'
                  r'|miris|mirusi|décédée?|morte?|murió|muert[oa]|falleci(?:ó|d[oa]))'
                  r'(?: (?:in action|in childbirth|in infancy|young|as an? (?:child|infant)))?[.]?', re.I)
UNSURE = re.compile(r'\?|\b(?:unknown|uncertain|maybe|perhaps|possibl[ey]|probabl[ey]|presumed|plan\w*|reserv\w*|prepaid|future|for|will'
                    r'|unbekannt|vermutlich|reserviert|geplant|nieznan\w*|prawdopodobn\w*|zarezerw\w*|неизвестн\w*|возможно|вероятно|заброниров\w*'
                    r'|невідом\w*|можливо|ймовірно|nezinām\w*|iespējam\w*|rezerv\w*|inconnue?|peut-être|réserv\w*|desconocid[oa]|quizás?|reservad[oa])\b', re.I)
NO_PLACE = set('unknown unk not known n a na none no nil private withheld confidential hidden place location date missing unrecorded nieznane nieznany nieznana brak danych miejsce'
               ' unbekannt unbekannter unbekannte ort keine keiner angabe privat неизвестно неизвестна неизвестен неизвестное нет данных место невідомо невідоме невідомий немає даних місце'
               ' nezināms nezināma nav zināms vieta privāts inconnu inconnue lieu aucun desconocido desconocida lugar ninguno sin datos privado'.split())


def plain(text):
    """Return a text in small letters without accents."""
    return ''.join(c for c in unicodedata.normalize('NFD', text.casefold()) if not unicodedata.combining(c))


# A grave that somebody reserved or bought waits for a person who can be alive. Army Reserve and Reserve, New Mexico are other things.
PLANNED = re.compile(plain(
    r'\b(?:(?<!army )(?<!naval )(?<!navy )(?<!force )(?<!forest )(?<!nature )(?<!indian )reserv(?!ation|oir|ist|es?,|en?[ -]?(?:inf|reg|laz|art|off|div|bat|kor|feld|jag))'
    r'|reservations? (?:for|of|made|paid)|pre-?(?:paid|need|purchas|arrang|plann)|plann(?:ed|ing)\b|plans? to\b|future\b(?! (?:generation|re))|bought\b|purchas(?:ed|ing)\b|acquired\b'
    r'|owns\b|to be (?:buried|cremated|interred|laid|used)|will be\b|(?:wants|wishes|intends|hopes) to\b|awaiting\b|unused\b|unoccupied\b|vacant\b'
    r'|not (?:yet )?(?:used|occupied|filled|in use|needed)\b'
    r'|зарезерв|резервир|резервован|заброни|заброньов|куп(?:ил|лен|ить)|купи(?:в|ла|ли|ти)\b|выкуп|викуп|приобр|придба|будущ|майбутн|планир|планує|заплан|заранее|заздалегідь'
    r'|будет (?:по|за)хорон|буде похова|предназнач|признач'
    r'|zarezerw|rezerwac|kupi(?:l|ł|on|c\b|ć)|(?:wy|za)kupi|naby(?:t|ł)|przyszł|planowan|zaplanowan|opłacon'
    r'|gekauft|erworben|geplant|künftig|zukünftig|vorgesehen|vorsorge'
    r'|rezerv(?:ēt|ēj)|nopirk|iegād(?:āt|āj)|nākotn|plānot|paredzēt|tiks apbed'
    r'|compr(?:ad|ó\b|aron)|adquiri|futur[oa]?s?\b|previst|planead|será (?:enterrad|sepultad)'
    r'|achet|acquis|prévu|anticip|sera (?:inhum|enterr))'))


# Somebody who died can lie in a grave that the family bought. These words alone plan nothing if the death is sure.
BOUGHT = re.compile(plain(
    r'\b(?<!pre-)(?:bought|purchas(?:ed|ing)|acquired|owns)\b|\b(?:куп(?:ил|лен|ить)|купи(?:в|ла|ли|ти)\b|выкуп|викуп|приобр|придба|kupi(?:l|ł|on|c\b|ć)|(?:wy|za)kupi|naby(?:t|ł)'
    r'|gekauft|erworben|nopirk|iegād(?:āt|āj)|compr(?:ad|ó\b|aron)|adquiri|achet|acquis)'))
LATER = re.compile(r'\b(?:for later|in advance)\b')


def planned(e, dead=False):
    """Tell whether a burial or its notes speak of a grave for later. Sources and pictures do not count. With `dead`, a bought grave is no plan."""
    parts, todo = [], [e]
    for n in todo:
        parts.append(' '.join(flatten_conc(n).split()))
        todo += [c for c in n.children if c.tag not in ('CONT','CONC','SOUR','OBJE','ASSO','AGNC')]
    text = plain(' | '.join(parts))
    return bool(PLANNED.search(BOUGHT.sub(' ', text)) or LATER.search(text) if dead else PLANNED.search(text))


def denied(e):
    """Tell whether an event says that it did not happen, or that the person lives."""
    return bool(DENIED.search(e.value.strip()) or LIVING.search(e.value) or any(
        LIVING.search(part) for when in e.find('DATE') for part in (when.value, *when.values('PHRASE')))
        or any(STILL_LIVING.search(v) for tag in ('NOTE','SNOTE','TYPE','CAUS') for n in e.find(tag) for v in (n.value, *n.values('NOTE'), *n.values('SNOTE')))
        # A place can be called Living Springs.
        or any(LIVING.fullmatch(v.strip(' .,!()')) for tag in ('PLAC','ADDR','AGE') for v in e.values(tag)))


@lru_cache(maxsize=None)
def confirmed(e, dead=False):
    """Tell whether a death, burial or cremation is a past fact. Each doubt counts against it. The privacy check and the card both ask.

    Give `dead` only for a burial of a person whose death another event proves.
    """
    text, dates = e.value.strip(), e.find('DATE')
    today = datetime.date.today()
    if any((moment(d.value, max) or (0,)) > (today.year, today.month, today.day) and not OTHER_CALENDAR.search(spelled(d)) for d in dates):
        return False
    if text.upper()=='Y' and e.tag=='DEAT':
        return True
    if any(map(unsettled, dates)) or e.tag!='DEAT' and planned(e, dead) and not any(map(old_date, dates)):
        return False
    # "AFT 1990" gives the last year in which the person was seen alive.
    dated = any(years(d.value) and (old_date(d) or not open_date(d)) for d in dates)
    if text and text.upper()!='Y':
        full = any(re.search(r'\d{4}', d.value) for d in dates)
        return dated and full and bool(DIED.fullmatch(text) if e.tag=='DEAT' else not UNSURE.search(text))
    return dated or any(not NO_PLACE.issuperset(found) for v in e.values('PLAC') if (found := re.findall(r'[^\W\d_]+', v.casefold())))


def sure_death(n):
    """Tell whether a DEAT of the person proves the death, and nothing in the record speaks against it."""
    deaths = n.find('DEAT')
    return any(confirmed(e) and not ahead(e) for e in deaths) and not any(map(denied, deaths)) and not marked(n, '_LIVING', '__LIVING')


def buried(n, e):
    """Tell whether to show a burial or cremation of a person as a fact."""
    return confirmed(e) or sure_death(n) and confirmed(e, True)


def church_date(n, known, tags):
    """Return the tag, date and place of the first dated baptism or burial. It stands in for a birth or death (`known`) without a date.

    A birth or death that the file marks as private, or denies, gets no stand-in: the year would tell it. A date with a
    number that nobody can read, such as 0000, gets none either.
    """
    if any(restricted(e) or denied(e) or any(re.search(r'\d', v) for v in e.values('DATE')) for e in n.find(known)):
        return '', '', ''
    return next(((tag, value(e, 'DATE'), value(e, 'PLAC')) for tag in tags for e in n.find(tag)
                 if date_label(value(e, 'DATE')) and not restricted(e) and not denied(e) and (known!='DEAT' or buried(n, e))), ('', '', ''))


def marked(n, *tags):
    """Tell whether a custom tag of a program sets one of these flags."""
    return any(part.tag in tags and part.value.strip().upper() not in ('N','NO','0','FALSE')
               for top in n.children if top.tag.startswith('_') for part in (top, *top.children))


def restricted(n):
    return marked(n, '_PRIV', '_PRIVATE', '__PRIVATE') or any(
        not {'LOCKED','NONE','NO','N'}.issuperset(re.findall(r'\w+', v.upper())) for v in n.values('RESN'))


def ahead(e):
    """Tell whether the date of a death that the file states can still be ahead, such as BET 2020 AND 2090 or, before 5 July 2026, 05/07/26."""
    today = datetime.date.today()
    for when in e.find('DATE'):
        text = spelled(when)
        if OTHER_CALENDAR.search(text) or not re.search(r'\d', text):
            continue
        if not re.search(r'\d{3}', text):
            # A year of two digits: 26 can mean 2026, and 98 cannot mean 2098. In "26 JUL" it is a day.
            read = [int(n) for n in re.findall(r'\d+(?!\d| ?(?:%s))' % '|'.join(MONTHS), text)]
            year = read and (read[0] if read[0]>31 else read[-1] if re.search(r'\d\d\D*$', text) else None)
            if year and 2000+year<=today.year+10 or read and year==0:
                return True
            continue
        main = text.partition('(')[0].strip() or text
        end = re.split(r'\b(?:AND|TO)\b|(?<=\d{4}) ?[–-] ?(?=.*\d{4})', main)[-1]
        if max(last_years(main), default=0)>today.year or (moment(end, max) or (0,))>(today.year, today.month, today.day):
            return True
    return False


LIFE = ('BIRT','CHR','BAPM','CHRA','CONF','FCOM','BARM','BASM','EDUC','GRAD','OCCU','RESI','CENS','EMIG','IMMI','NATU','PROB','WILL','RETI')


def possibly_living(n):
    """Follow gedcom_check.py and evidence_audit.py. Where they differ, the stricter rule counts."""
    alive = marked(n, '_LIVING', '__LIVING')
    dead = [e for tag in ('DEAT','BURI','CREM') for e in n.find(tag) if not denied(e) and confirmed(e)]
    if dead and not alive and not any(map(denied, n.find('DEAT'))):
        # A death that can be ahead counts only for a person whom another date puts over the age limit.
        return all(map(ahead, dead)) and not any(old_date(d) for tag in LIFE for e in n.find(tag) for d in e.find('DATE'))
    dates = [old_date(d) for tag in ('BIRT','CHR','BAPM','CHRA') for e in n.find(tag) for d in e.find('DATE')]
    return alive and not dead or True not in dates or False in dates


def private(n, show=False):
    """Tell whether to hide a person. A restricted record stays hidden with --show-living too."""
    return restricted(n) or any(map(restricted, n.find('NAME'))) or not show and possibly_living(n)


def without_date(n):
    """Tell whether a person is hidden for one reason only: the file gives no year for the birth or the death. Someone hid a person named Living, or without a name, on purpose."""
    names = [part.value for name in n.find('NAME') for part in (name, *name.children) if part.tag in ('NAME','GIVN','SURN','NICK')]
    if not any(re.search(r'\w', name) for name in names) or _hidden_on_purpose(n, True):
        return False
    events = [e for tag in ('BIRT','CHR','BAPM','CHRA','DEAT','BURI','CREM') for e in n.find(tag)]
    return not (restricted(n) or any(map(restricted, n.find('NAME'))) or marked(n, '_LIVING', '__LIVING') or any(map(denied, events))
                or any(re.search(r'\d', part) for e in events for d in e.find('DATE') for part in (d.value, *d.values('PHRASE'))))


def undated_note(lines, hidden):
    """Give the lines of the drawn people who are hidden only because the file gives no date. An ID can hold the name of a living person."""
    if not lines:
        return ''
    return (f"Note: the file gives no date of birth or death for {len(lines)} of {hidden} hidden people, see {'line' if len(lines)==1 else 'lines'} "
              + ', '.join(map(str, lines[:6])) + (f' and {len(lines)-6} more' if len(lines)>6 else '')
              + '. If a source shows that a person died, add the date, or "1 DEAT Y".')


# Letters that plain() keeps, because they have no separate accent.
BARE = str.maketrans({'ł':'l', 'ø':'o', 'đ':'d', 'ð':'d', 'ħ':'h', 'ı':'i', 'æ':'ae', 'œ':'oe', 'þ':'th'})


# These words join a surname and name nobody alone.
JOINERS = NAME_PARTICLES | set('das des las los el al y i e und ter ten zur zum bin ibn ben san santa st jr sr'.split())


def name_words(n, form):
    """Return the first name of a person, all words that stand for a given name, and all words of the surnames."""
    first, given, family = '', set(), set()
    for name in n.find('NAME'):
        before, _, rest = name.value.partition('/')
        inside, _, after = rest.partition('/')
        given_words = re.findall(r'[^\W_]+', form(f'{before} {after}'))
        words = re.findall(r'[^\W_]+', form(inside))
        if not words and len(given_words)>1:
            # Without slashes, the last word is the surname.
            words = [given_words.pop()]
        first = first or next(iter(given_words), '')
        given |= set(given_words)
        family |= set(words)
        for part in name.children:
            if part.tag in ('GIVN','NICK','SURN','_MARNM'):
                (given if part.tag in ('GIVN','NICK') else family).update(re.findall(r'[^\W_]+', form(part.value)))
    given = {w for w in given if w==first or len(w)>1 and w not in JOINERS}
    return first, given, {w for w in family-JOINERS if len(w)>1} or family


def full_name_line(title, records, show):
    """Return the line of a hidden person if the title has the first name and the surname in one NAME line, and no shown person has the same. Otherwise return None."""
    forms = (lambda text: unicodedata.normalize('NFC', text).casefold()), (lambda text: plain(text).translate(BARE))
    titles = [set(re.findall(r'\w+', form(title or ''))) for form in forms]
    named = [({}, {}) for _ in forms]
    for ref, n in records.items() if len(titles[0])>1 else ():
        for v in n.values('NAME'):
            for form, words, found in zip(forms, titles, named):
                given, surname = (re.findall(r'\w+', form(part)) for part in v.partition('/')[::2])
                if given and surname and given[0] in words and words.issuperset(surname):
                    found[private(n, show)].setdefault((given[0], *surname), ref)
    # The exact form comes first, so that a dead Anna Kalnina does not cover a living Anna Kalniņa.
    return next((records[ref].line_no for shown, hidden in named for name, ref in hidden.items() if name not in shown), None)


def title_note(title, records, show, drawn=None):
    """Print a note if a title that the user chose names a hidden person, also without the accents.

    A first name with any one word of the surname names the person, unless a shown person has the same words. So does a
    first name of four letters or more that no shown person has, and a title of one word that is a name of a hidden
    person only. Drawn holds the IDs of the people in the picture, because nobody sees the others.
    """
    if line := full_name_line(title, records, show):
        print(f'Note: the title names the person at line {line}, whom the picture hides. Choose another --title before you share it.', file=sys.stderr)
        return
    rare = None
    for form in (lambda text: unicodedata.normalize('NFC', text).casefold()), (lambda text: plain(text).translate(BARE)):
        words = set(re.findall(r'[^\W_]+', form(title or '')))
        if not words:
            return
        alone = len(words)==1
        shown, hidden, first_names, surnames = set(), [], set(), set()
        for ref, n in records.items():
            first, given, surname = name_words(n, form)
            found, family = given & words, surname & words
            whole = alone and len(surname)==1 and not words.isdisjoint((first+min(surname), min(surname)+first)) and bool(first)
            if not (found or family or whole):
                continue
            if not private(n, show):
                if drawn is None or ref in drawn:
                    first_names |= found
                    surnames |= family
                    shown.add(frozenset(found | family))
            elif found or alone:
                hidden.append((n.line_no, first, found, family))
        for line, first, given, family in hidden:
            if alone:
                # "Silva" on the tree of a dead Silva names a family.
                if words.isdisjoint(first_names | surnames):
                    rare = rare or (line, 'gives the first name' if given else 'gives a surname' if family else 'gives the name')
                continue
            # A middle name that is also the surname of a shown person names a family.
            given -= surnames-{first}
            if any(family-{w} for w in given) and not any(given | family <= names for names in shown):
                print(f'Note: the title names the person at line {line}, whom the picture hides. Choose another --title before you share it.', file=sys.stderr)
                return
            if any(len(w)>3 for w in given-first_names):
                rare = rare or (line, 'gives the first name')
    if rare:
        print(f'Note: the title {rare[1]} of the person at line {rare[0]}, whom the picture hides. Choose another --title before you share it.', file=sys.stderr)


def tie_mark(node):
    """Return the mark for one PEDI, _FREL or _MREL line, or '' if it says birth."""
    text = node.value.strip()
    if text.upper()=='OTHER':
        text = ' '.join(node.values('PHRASE')) or text
    if text.casefold() in ('challenged','disproven'):
        return text.capitalize()
    return {'birth': '', 'adoptive': 'Adopted', 'foster': 'Foster', 'step': 'Stepparent'}.get(_tie_kind(text), 'Nonbirth')


def adoptions(record, secret=False):
    """Return the families that the ADOP events of a person name, each with the parents who adopted: HUSB, WIFE or BOTH.

    A restricted event counts only with `secret`.
    """
    found = defaultdict(set)
    for event in record.find('ADOP'):
        if not DENIED.search(event.value.strip()) and (secret or not restricted(event)):
            for home in event.find('FAMC'):
                found[home.value.strip()].update(v.upper() if v.upper() in ('HUSB','WIFE') else 'BOTH' for v in home.values('ADOP') or ['BOTH'])
    return found


def asserted(links):
    """Return the CHIL and FAMC lines without the FAMC lines that are disproven, or None if no other FAMC line stays."""
    kept = [link for link in links if link.tag!='FAMC' or value(link, 'STAT').lower()!='disproven']
    return kept if len(kept)==len(links) or any(link.tag=='FAMC' for link in kept) else None


def tie_marks(links, family, parents, records, adopters=()):
    """Return the marks of the link from one child to each parent in this family, such as 'Foster' or 'Adopted, Challenged'.

    `links` holds the CHIL and FAMC lines that join the child to the family. PEDI and STAT speak of both parents. Some
    programs name each parent: _FREL for HUSB and _MREL for WIFE. Without these words the sex decides, then the order.
    `adopters` comes from adoptions(). As in gedcom_check.py, a parent named there adopted the child. BOTH gives way to PEDI birth.
    """
    both, doubt, single = '', False, {}
    birth = any(n.value.strip() and not tie_mark(n) for link in links for n in link.find('PEDI'))
    for link in links:
        found = next(filter(None, (tie_mark(n) for n in link.find('PEDI') if n.value.strip())), '')
        challenged = link.tag=='FAMC' and value(link, 'STAT').lower()=='challenged'
        if found or challenged:
            both, doubt = found, challenged
        for tag, sex in (('_FREL','M'),('_MREL','F')):
            for n in link.find(tag):
                if n.value.strip():
                    single[sex] = single.get(sex) or tie_mark(n)
    named = {ref: sex for tag, sex in (('WIFE','F'),('HUSB','M')) for ref in family.values(tag)}
    sexes = [named.get(ref) or value(records[ref], 'SEX').upper()[:1] for ref in parents]
    roles = [{'M':'HUSB','F':'WIFE'}.get(sex) for sex in sexes]
    if len(sexes)==2 and set(sexes)!={'M','F'}:
        sexes = ['F','M'] if sexes[0]=='F'!=sexes[1] or sexes[1]=='M'!=sexes[0] else ['M','F']
    marks = {}
    for ref, sex, role in zip(parents, sexes, roles) if parents else [(None,'',None)]:
        mark = both
        if role in adopters or 'BOTH' in adopters and not birth:
            mark = 'Adopted'
        elif adopters and both=='Adopted':
            mark = 'Nonbirth'  # The event says that the other parent adopted.
        mark = single[sex] if sex in single else next(filter(None, single.values()), mark) if sex not in ('M','F') else mark
        marks[ref] = ', '.join(filter(None, (mark, 'Challenged' if doubt and mark not in ('Challenged','Disproven') else '')))
    return marks


def no_birth_links(record, homes, records):
    """Return (parent, child, family) for each parent who adopted or fostered this person, or is a step-parent.

    `homes` gives for each family the record, the parents and the CHIL and FAMC lines. A confidential adoption counts too, so the page must not tell it.
    """
    adopters = adoptions(record, secret=True)
    return {(ref, record.xref, k) for k, (family, parents, links) in homes.items()
            for ref, mark in tie_marks(links, family, parents, records, adopters.get(k, ())).items() if NO_BIRTH.search(mark)}


def in_loops(links):
    """Return the people who are in a loop of (parent, child, family) links, and all their descendants."""
    incoming, children = Counter(c for _,c,_ in links), defaultdict(list)
    for p,c,_ in links:
        children[p].append(c)
    queue = [p for p in children if not incoming[p]]
    for p in queue:
        for c in children[p]:
            incoming[c] -= 1
            if not incoming[c]:
                queue.append(c)
    return {c for c,n in incoming.items() if n}


def closing_links(links, loose):
    """Return the links from the set `loose` that make a loop with the links before them. All other links come first."""
    parents, closing = defaultdict(set), []
    for link in sorted(links, key=lambda link: link in loose):
        p, c, _ = link
        if link in loose:
            line = [p]
            seen = {p}
            for i in line:
                new = parents[i]-seen
                seen |= new
                line.extend(new)
            if c in seen:
                closing.append(link)
                continue
        parents[c].add(p)
    return closing


@dataclass
class Person:
    given: str
    surname: str = ''
    born: str = ''
    died: str = ''
    place: str = ''
    hidden: bool = False
    sex: str = ''
    partial: bool = False
    # Only without a date of birth or death: the baptism with its place, and the burial or cremation (`rite`: bur or crem).
    baptised: str = ''
    font: str = ''
    buried: str = ''
    rite: str = ''
    # Only with --show-living: the page gives the years of this person, and no full date.
    living: bool = False

    @property
    def name(self):
        return ' '.join(filter(None, (self.given, self.surname)))

    @property
    def dates(self):
        a, b = year_label(self.born), year_label(self.died)
        baptised, buried = year_label(self.baptised), year_label(self.buried)
        if baptised or buried:
            first = T['bap']+' '+baptised if baptised else a if not a or b or buried else T['birth']+' '+a
            last = T[self.rite]+' '+buried if buried else b if not b or a or baptised else T['death']+' '+b
            return ' – '.join(filter(None, (first, last)))
        if a and b:
            return f'{a} – {b}'
        return T['birth']+' '+a if a else T['death']+' '+b if b else ''


@dataclass
class Union:
    parents: list = field(default_factory=list)
    children: dict = field(default_factory=dict)
    kind: str = ''
    wed: str = ''
    end: str = ''
    numbers: dict = field(default_factory=dict)
    ink: str = ''
    outside: dict = field(default_factory=dict)
    # Only for a child whose links to the two parents differ: the marks of each parent.
    ties: dict = field(default_factory=dict)


TONES = ('#8a6414', '#4f7a45', '#41688f', '#a3525d')


AFTER = re.compile(r'[\s(]*(?:AFT\b|%s)' % QUALIFIERS['AFT'].pattern)


def span(text):
    """Return the first and the last (year, month, day) that a date can mean, or None without a year."""
    first = moment(text)
    if not first:
        return None
    found, key = common_years(text), qualifier(text)
    parts = re.split(r'\b(?:AND|TO)\b', text.partition('(')[0].upper())
    # The end of a range keeps its month and day: "BET 1 JAN 1860 AND 1 FEB 1860" ends in February.
    whole = len(parts)==2 and re.search(r'\d|'+'|'.join(MONTHS), parts[0]) and common_years(parts[1])[-1:]==[max(found)]
    year, month, day = moment(parts[1] if whole else text, max)
    last = (year, month or 12, day or 31) if whole or len(found)==1 else (max(found), 12, 31)
    if len(found)==1 and not whole:
        if key=='BEF':
            # "BEF 1 JAN 1860" ends on the day before, and "BEF 1860" on the last day of 1859.
            last = (year, month, day-1) if day>1 else (year, month-1, 31) if month>1 else (year-1, 12, 31)
        if key in ('BEF','TO'):
            first = (0,0,0)
        elif key in ('AFT','FROM'):
            last = (10000,0,0)
            if AFTER.match(CALENDAR.sub(' ', text.upper())):
                # "AFT 1 JAN 1860" starts on 2 January, and "AFT 1860" in 1861. "SINCE 1860" and "1860+" keep the first year.
                year, month, day = first
                first = (year, month, day+1) if day else (year, month+1, 0) if 0<month<12 else (year+1, 0, 0)
    return first, last


def number_unions(unions, records, fam):
    # Use original dates for order only. Redaction never changes an ordinal.
    children, dates, spans, links = list(records.values()), {}, {}, defaultdict(list)

    def read(n, *tags):
        return [v for tag in tags for e in n.find(tag) if moment(v := value(e, 'DATE'))]

    for k, u in unions.items():
        for p in u.parents:
            links[p].append(k)
    for k in {k for keys in links.values() if len(keys)>1 for k in keys}:
        wed, ends = read(fam[k], 'MARR')[:1], read(fam[k], 'DIV')
        kin = [] if wed else [children[c] for c,a in unions[k].children.items() if not NOT_KIN.search(a)]
        start = wed or [v for n in kin for v in read(n, 'BIRT')[:1]]
        # A divorce or a baptism, also of an adult, says only that the marriage or the birth was not later.
        ends += [v for n in kin for v in read(n, 'CHR', 'BAPM')]
        dates[k] = min(map(moment, wed or start+ends), default=(10000,0,0))
        first = min((span(v)[0] for v in start), default=(0,0,0))
        last = min((span(v)[1] for v in start), default=(10000,0,0))
        end = min((span(v)[1] for v in ends), default=last)
        spans[k] = first, last = first, min(last, end) if end>=first else last
        dates[k] = min(max(dates[k], first), last)
    used, places = defaultdict(set), defaultdict(int)
    for p, keys in links.items():
        if len(keys) > 1:
            keys = sorted(keys, key=dates.get)
            # A marriage has a sure place if each other one is surely before or surely after it. 0 stands for no sure place.
            later = [(10001,0,0)]
            for k in reversed(keys):
                later.append(min(later[-1], spans[k][0]))
            before = (-1,0,0)
            for j, k in enumerate(keys, 1):
                unions[k].numbers[p] = j if before<spans[k][0] and spans[k][1]<later[len(keys)-j] else 0
                before = max(before, spans[k][1])
                places[k] = max(places[k], j)
    for k in sorted((k for k in unions if k in dates), key=dates.get):
        u = unions[k]
        if u.numbers:
            taken = set().union(*(used[p] for p in u.parents))
            n = places[k]-1
            u.ink = next((t for t in TONES if t not in taken), TONES[n % len(TONES)])
            for p in u.parents:
                used[p].add(u.ink)


def ordinal(text, x=0, y=0):
    return group(x, y, '<circle r="12" class="order"/>'+label(0, 6, str(text), 17, 'digit', 19))


def loop_message(ids, links, left, person, family):
    """Name the links of one loop. `person` and `family` turn an ID into its text. `left` holds the people in a loop and their descendants, so each of them has a parent in it."""
    back = {c: (p, k) for p,c,k in links if p in left and c in left}
    trail, i = {}, min(left, key=ids.get)
    while i not in trail:
        trail[i] = back[i]
        i = back[i][0]
    links, c = [], i
    while not links or c != i:
        p, k = back[c]
        links.append((p, k, c))
        c = p
    links.reverse()
    first = min(range(len(links)), key=lambda j: ids[links[j][0]])
    links = links[first:]+links[:first]
    text = ', '.join(f'{person(p)} is a parent of {person(c)} in {family(k)}' for p,k,c in links[:6])
    if len(links)>6:
        text += f' and {len(links)-6} more links'
    return f'{person(links[0][0])} is their own ancestor: {text}. Correct the wrong link.'


def family_label(family, hidden, more=''):
    """Return the ID of a family for a message, or its line if somebody in it is hidden: the ID can hold the names of the couple."""
    return f'the family at line {family.line_no}' if hidden else family.xref+more


def validate_links(records, fam, unions, report, lines, false, loops, hidden):
    missing = Counter()

    def named(k, more=''):
        members = {link.value.strip() for tag in ('CHIL','HUSB','WIFE','PART','_PARTNER') for link in fam[k].find(tag)}
        return family_label(fam[k], any(m not in records for m in members) or any(hidden[i] for i in (*unions[k].parents, *unions[k].children)), more)

    for n in fam.values():
        for tag in ('CHIL','HUSB','WIFE','PART','_PARTNER'):
            for link in n.find(tag):
                if link.value.strip() not in records:
                    missing[tag] += 1
        if len(n.find('HUSB'))>2 or len(n.find('WIFE'))>2:
            raise ValueError(f'{named(n.xref, f" (line {n.line_no})")} has more than two partners. Give each couple a family of its own.')
    for n in records.values():
        for tag in ('FAMS','FAMC'):
            for link in n.find(tag):
                if link.value.strip() not in fam:
                    missing[tag] += 1
    for k,u in unions.items():
        if len(u.parents)>2:
            raise ValueError(f'{named(k, f" (line {fam[k].line_no})")} has more than two partners. Give each couple a family of its own.')
    refs = list(records)
    ids = {ref: i for i,ref in enumerate(refs)}
    links = [(refs[p], refs[c], k) for k,u in unions.items() for p in u.parents for c in u.children if (refs[p], refs[c], k) not in false]
    left, closing = in_loops(links), []
    if left:
        # A person can foster a grandparent. Only a loop of birth links is an error.
        loose = set()
        for c in left:
            i = ids[c]
            homes = {k: (fam[k], [refs[p] for p in unions[k].parents], asserted(found) or []) for k,found in lines[i].items() if i in unions[k].children}
            loose |= no_birth_links(records[c], homes, records)
        firm = [link for link in links if link not in loose]
        if left := in_loops(firm):
            raise ValueError(loop_message(ids, firm, left, lambda ref: f'the person at line {records[ref].line_no}' if hidden[ids[ref]] else ref, named))
        closing = closing_links(links, loose)
        if loops is not None:
            loops.extend(dict.fromkeys((c, named(k)) for _,c,k in closing))
    cut_links([*false, *closing], ids, fam, unions)
    if missing and report is not None:
        report.append('unresolved links ('+', '.join(f'{v} {k}' for k,v in missing.items())+')')


def cut_links(closing, ids, fam, unions):
    """Take the (parent, child, family) links out of the unions. The other parent of such a child stays, in a union without the partner."""
    gone = defaultdict(set)
    for p,c,k in closing:
        gone[c,k].add(ids[p])
    for (c,k), out in gone.items():
        u, i = unions[k], ids[c]
        mark, ties = u.children.pop(i), u.ties.pop(i, {})
        for p in u.parents:
            if p not in out:
                kept = ties.get(p, mark)
                kept = ', '.join(key for key in SIGNS if key in kept)
                if (k,p) not in unions:
                    fam[k,p] = Node(0, k, 'FAM', '', fam[k].line_no)
                    unions[k,p] = Union([p])
                unions[k,p].children[i] = kept


def read_records(path, show=False):
    """Return the people and the families of a GEDCOM file by ID, or stop with one clear sentence. `show` is --show-living."""
    text, encoding, *_ = read_text(path)
    if 'fallback' in encoding or 'invalid' in encoding:
        print('Note: the file does not name its character set clearly, so names can show wrong letters. Export it again as UTF-8.', file=sys.stderr)
    roots, errors, _ = parse(text)
    if errors:
        raise ValueError(errors[0].split('.')[0]+'. Run gedcom_check.py on the file, and correct the lines that it names.')
    seen, twice = {}, None
    for n in roots:
        if n.tag in ('INDI','FAM'):
            if not n.xref:
                raise ValueError(f'the record at line {n.line_no} has no ID.')
            if n.xref in seen:
                twice = twice or (seen[n.xref], n)
            seen.setdefault(n.xref, n)
    records = {n.xref: n for n in roots if n.tag == 'INDI' and n.xref}
    if not records:
        raise ValueError('the file holds no people (INDI records).')
    # A name, a place or a date can go on in CONC and CONT lines.
    for n in [x for root in roots if root.tag in ('INDI','FAM') for x in root.walk() if x.children and x.tag not in ('NOTE','SNOTE')]:
        if n.first('CONC') or n.first('CONT'):
            n.value = flatten_conc(n).replace('\n', ' ')
            n.children = [c for c in n.children if c.tag not in ('CONC','CONT')]
    # A shared note can say that a grave is only reserved, or that the person lives.
    notes = {n.xref: n for n in roots if n.tag in ('NOTE','SNOTE') and n.xref}
    for link in [x for n in roots if n.tag=='INDI' for tag in ('DEAT','BURI','CREM') for e in n.find(tag) for x in e.walk()] if notes else ():
        if link.tag in ('NOTE','SNOTE') and link.value.strip() in notes:
            link.children.append(notes[link.value.strip()])
    if twice:
        # Only now each text is whole, so a hidden person is known.
        first, n = twice
        ref = n.xref if all(x.tag=='INDI' and not private(x, show) for x in twice) else f'of the record at line {first.line_no}'
        raise ValueError(f'the record at line {n.line_no} repeats the ID {ref}. Give one of the two records a new ID.')
    return records, {n.xref: n for n in roots if n.tag == 'FAM' and n.xref}


def find_person(ids, wanted, shown=()):
    """Return the ID that the user means, with or without @ and in capital or small letters. A message can give the IDs in `shown` as examples."""
    key = '@'+wanted.strip().strip('@')+'@'
    found = [key] if key in ids else [k for k in ids if k.casefold()==key.casefold()]
    if len(found)!=1:
        examples = ', '.join(islice(shown, 3))
        raise ValueError(f'no person has the ID {wanted}. '+(f'The IDs in this file look like {examples}.' if examples
                         else 'Look for the lines that end in INDI: the ID stands before this word.'))
    return found[0]


def load(path, show=False, allow_large=False, report=None, held=None, disproven=None, loops=None, undated=None, lines=None):
    records, fam = read_records(path, show)
    if len(records)>5000 and not allow_large:
        raise ValueError('the file holds more than 5,000 people. Choose a part with --focus @ID@ --generations 3.')
    if held is not None:
        held.update(records)
    ids = {k: i for i, k in enumerate(records)}
    unions = {k: Union() for k in fam}
    links = defaultdict(lambda: defaultdict(list))
    hidden = [private(n, show) for n in records.values()]
    if lines is not None:
        lines.extend(n.line_no for n in records.values())
    if undated is not None:
        undated.extend((n.line_no, k) for (k, n), secret in zip(records.items(), hidden) if secret and without_date(n))
    adopted = {}
    for k, n in fam.items():
        u = unions[k]
        for tag in ('HUSB', 'WIFE', 'PART', '_PARTNER', 'CHIL'):
            for link in n.find(tag):
                ref = link.value.strip()
                if ref in ids:
                    i = ids[ref]
                    if tag == 'CHIL':
                        u.children[i] = ''
                        links[i][k].append(link)
                    elif i not in u.parents:
                        u.parents.append(i)
    for k, n in records.items():
        i = ids[k]
        for ref in n.values('FAMS'):
            if ref in unions and i not in unions[ref].parents:
                unions[ref].parents.append(i)
        for link in n.find('FAMC'):
            ref = link.value.strip()
            if ref in unions:
                unions[ref].children.setdefault(i, '')
                links[i][ref].append(link)
        if not hidden[i] and n.first('ADOP'):
            # Some programs name the adoptive family in the event only.
            adopted[i] = adoptions(n)
            for ref in adopted[i]:
                if ref in unions:
                    unions[ref].children.setdefault(i, '')
                    links[i].setdefault(ref, [])
    refs, false = list(records), {}
    for i, homes in links.items():
        if i not in adopted and not any(link.children for found in homes.values() for link in found):
            continue
        marks = {}
        for k, found in homes.items():
            found = asserted(found)
            ties = {} if found is None else tie_marks(found, fam[k], [refs[p] for p in unions[k].parents], records, adopted.get(i, {}).get(k, ()))
            wrong = [ref for ref, mark in ties.items() if mark=='Disproven']
            if disproven is not None and (wrong or not ties):
                disproven.append((refs[i], k))
            if len(wrong)==len(ties):
                del unions[k].children[i]
            else:
                marks[k] = {ref: mark for ref, mark in ties.items() if ref not in wrong}
                false.update(dict.fromkeys((ref, refs[i], k) for ref in wrong))
        sure = {ref for found in marks.values() for ref, mark in found.items() if not NOT_KIN.search(mark)}
        for k, found in marks.items():
            # A birth parent stays one in the family with the step-parent.
            found = {ref: '' if ref in sure and NOT_KIN.search(mark) else mark for ref, mark in found.items()}
            unions[k].children[i] = ', '.join(key for key in SIGNS if any(key in mark for mark in found.values()))
            if len(set(found.values()))>1:
                unions[k].ties[i] = {ids[ref]: mark for ref, mark in found.items()}
    validate_links(records,fam,unions,report,links,false,loops,hidden)
    people = []
    for i,n in enumerate(records.values()):
        if hidden[i]:
            people.append(Person(T['private'], hidden=True))
            continue
        name = n.first('NAME')
        a, _, b = (name.value if name else '').partition('/')
        a = a.strip() or value(name, 'GIVN')
        b = b.replace('/', ' ').strip() or value(name, 'SURN')
        _, baptised, font = church_date(n, 'BIRT', ('CHR','BAPM'))
        rite, buried, _ = church_date(n, 'DEAT', ('BURI','CREM'))
        people.append(Person(a or ('' if b else T['unknown']), b, event(n, 'BIRT'),
                             next((value(e,'DATE') for e in n.find('DEAT') if not denied(e) and not restricted(e)), ''),
                             event(n, 'BIRT', 'PLAC'), sex=value(n, 'SEX').upper(),
                             baptised=baptised, font=font, buried=buried, rite={'BURI':'bur','CREM':'crem'}.get(rite, ''), living=show and possibly_living(n)))
    for k, u in unions.items():
        n = fam[k]
        if n.first('DIV') and not denied(n.first('DIV')):
            u.kind = 'Divorced'
        elif n.first('MARR') and not denied(n.first('MARR')):
            u.kind = 'Married'
        else:
            u.kind = 'Union unrecorded' if len(u.parents) >= 2 else 'Parent unknown'
        # A divorce or an adoption is a private fact of a living person. The order of the partners would tell the sex.
        secret = restricted(n) or any(people[p].hidden for p in u.parents)
        if secret:
            u.kind = 'Married' if u.kind == 'Divorced' else u.kind
            u.parents.sort()
        elif u.parents:
            if n.first('MARR') and not denied(n.first('MARR')):
                u.wed = event(n, 'MARR')
            if u.kind == 'Divorced':
                u.end = event(n, 'DIV')
        for c in u.children:
            if people[c].hidden:
                u.children[c] = ''
                u.ties.pop(c, None)
    number_unions(unions, records, fam)
    return people, [u for u in unions.values() if u.parents or u.children], ids


def subset(people, unions, focus, depth):
    parents, children, partners = defaultdict(set), defaultdict(set), defaultdict(set)
    families = defaultdict(list)
    for u in unions:
        for p in u.parents:
            partners[p].update(u.parents)
            children[p].update(u.children)
        for c in u.children:
            parents[c].update(u.parents)
            families[c].append(u)
    line = {focus}
    for graph in (parents, children):
        front = seen = {focus}
        for _ in range(depth):
            front = {q for p in front for q in graph[p]} - seen
            if not front:
                break
            seen = seen | front
        line.update(seen)
    keep = line | {c for i in line for p in parents[i] for c in children[p]}
    keep.update(c for i in line for u in families[i] for c in u.children)
    keep |= {p for i in keep for p in partners[i]}
    ids = {p:j for j,p in enumerate(sorted(keep))}
    # Keep common origins at the cut, even for zero generations. Anonymous
    # junctions connect half-siblings without adding off-sheet individuals.
    origins = {}
    result = []
    for u in unions:
        members = set(u.parents) | set(u.children)
        remaining = members & keep
        if remaining != members:
            for i in remaining:
                people[i].partial = True
        ps = [ids[p] for p in u.parents if p in keep]
        cs = {ids[c]:a for c,a in u.children.items() if c in keep}
        if len(remaining) < 2 and remaining != members:
            if not cs or not any(len(children[p] & keep) > 1 for p in u.parents):
                continue
        outside = {origins.setdefault(p,len(origins)): people[p].sex for p in u.parents if p not in keep}
        ties = {ids[c]: {ids[p] if p in keep else f'o{origins[p]}': a for p,a in found.items()} for c,found in u.ties.items() if c in keep}
        result.append(Union(ps,cs,'Omitted' if outside and not ps else u.kind,
                            '' if outside else u.wed, '' if outside else u.end,
                            {ids[p]:n for p,n in u.numbers.items() if p in keep}, u.ink, outside, ties))
    for i in keep:
        if any(c not in keep for p in parents[i] for c in children[p]):
            people[i].partial = True
    return [people[p] for p in ids], result, ids[focus]


class Groups:
    def __init__(self, members):
        self.rep = {p: p for p in members}

    def root(self, a):
        while self.rep[a] != a:
            self.rep[a] = self.rep[self.rep[a]]
            a = self.rep[a]
        return a

    def join(self, a, b):
        self.rep[self.root(b)] = self.root(a)

    def clusters(self):
        g = defaultdict(list)
        for a in self.rep:
            g[self.root(a)].append(a)
        return list(g.values())


def boundary(unions):
    shared = defaultdict(list)
    for f, u in unions.items():
        for key in u.outside:
            shared[key].append(f)
    return [fs for fs in shared.values() if len(fs)>1]


def components(people, unions):
    g = Groups(range(len(people)))
    for u in unions:
        nodes = u.parents + list(u.children)
        for p in nodes[1:]:
            g.join(nodes[0], p)
    for fs in boundary(dict(enumerate(unions))):
        for f in fs[1:]:
            g.join(next(iter(unions[fs[0]].children)), next(iter(unions[f].children)))
    return sorted(g.clusters(), key=len, reverse=True)


def generations(nodes, families):
    # Contract same-generation ties unless this would collapse an ancestry path.
    g = Groups(nodes)
    edges = defaultdict(set)
    for u in families.values():
        for p in u.parents:
            edges[p].update(u.children)

    def reachable(a, b):
        seen, todo = set(), [a]
        while todo:
            v = g.root(todo.pop())
            if v == b:
                return True
            if v not in seen:
                seen.add(v)
                todo.extend(edges[v])
        return False

    shared = [[c for f in fs for c in families[f].children] for fs in boundary(families)]
    for sets in ([u.parents for u in families.values()], [list(u.children) for u in families.values()], shared):
        for group in sets:
            for v in group[1:]:
                a, b = g.root(group[0]), g.root(v)
                if a != b and not reachable(a, b) and not reachable(b, a):
                    edges[a].update(edges[b])
                    g.join(a, b)
    graph = {g.root(i): set() for i in nodes}
    for a in graph:
        graph[a] = {g.root(b) for b in edges[a]} - {a}
    indeg = Counter(b for targets in graph.values() for b in targets)
    todo = deque(a for a in graph if not indeg[a])
    rank = dict.fromkeys(graph, 0)
    order = []
    # Invalid ancestry cycles get a return route instead of infinite recursion.
    while len(order) < len(graph):
        if not todo:
            a = min((a for a in graph if indeg[a] > 0), key=indeg.get)
            indeg[a] = 0
            todo.append(a)
        a = todo.popleft()
        order.append(a)
        for b in sorted(graph[a]):
            if indeg[b] > 0:
                rank[b] = max(rank[b], rank[a]+1)
                indeg[b] -= 1
                if not indeg[b]:
                    todo.append(b)
    for a in reversed(order):
        rank[a] = min((rank[b]-1 for b in graph[a] if rank[b] > rank[a]), default=rank[a])
    return {p: rank[g.root(p)] for p in nodes}


def row_order(nodes, families, ranks, fast=False):
    # Spousal households move as blocks. Score each move against both adjacent rows.
    g = Groups(nodes)
    adj = defaultdict(list)
    for u in families.values():
        for a, b in combinations(u.parents, 2):
            if ranks[a] == ranks[b]:
                g.join(a, b)
                adj[a].append(b)
                adj[b].append(a)
    rows = [[] for _ in range(max(ranks.values()) + 1)]
    for block in g.clusters():
        line = []
        left = set(block)
        while left:
            v = min(left, key=lambda a: (len(adj[a]), a))
            while v in left:
                left.remove(v)
                line.append(v)
                v = next((p for p in adj[v] if p in left), None)
        rows[ranks[block[0]]].append(line)

    def flat(r):
        return [v for group in rows[r] for v in group]

    def indices(r):
        return {p: (i+.5)/sizes[r] for i, p in enumerate(flat(r))}

    sizes = [len(flat(r)) for r in range(len(rows))]
    pos = {p: x for r in range(len(rows)) for p, x in indices(r).items()}
    outs = defaultdict(list)
    incoming = defaultdict(list)
    cut = defaultdict(list)
    for u in families.values():
        if not u.parents and len(u.children)>1:
            cut[ranks[next(iter(u.children))]].append(u)
        if u.parents:
            outs[max(ranks[p] for p in u.parents)].append(u)
            for c in u.children:
                incoming[ranks[c]].append((u, c))

    def cost(r):
        pos.update(indices(r))
        spans = []
        total = 0
        for u in cut[r]:
            group = [pos[p] for p in u.children]
            total += 12 * (max(group)-min(group)) * sizes[r]
        for u in outs[r]:
            vals = sorted(pos[p] for p in u.parents)
            total += 45 * max(0, (vals[-1]-vals[0])*sizes[r] - len(vals)+1)
            if u.children:
                spans.append(((vals[0]+vals[-1])/2, [pos[c] for c in u.children]))
        inbound = defaultdict(list)
        for u, c in incoming[r]:
            inbound[tuple(u.parents)].append(pos[c])
        # Prefer the source order for siblings when either direction fits.
        for children in inbound.values():
            total += sum(a > b for a,b in combinations(children, 2)) * .7
        for arcs in (spans, [(sum(pos[p] for p in ps)/len(ps), cs) for ps, cs in inbound.items()]):
            seen = []
            for x, children in sorted(arcs):
                total += abs(x - (min(children)+max(children))/2) * 6
                total += (max(children)-min(children))*5
                for y in children:
                    total += sum(z > y for z in seen) * 18
                seen.extend(children)
        return total

    if fast or len(nodes) > 140:
        # Keep each household together, then follow parent positions down the page.
        for r, blocks in enumerate(rows):
            links = defaultdict(list)
            for u, c in incoming[r]:
                links[c].append(sum(pos[p] for p in u.parents)/len(u.parents))
            def source(block):
                values = [x for c in block for x in links[c]]
                return sum(values)/len(values) if values else pos[block[0]]
            blocks.sort(key=source)
            pos.update(indices(r))
        return [flat(r) for r in range(len(rows))]

    for sweep in range(6):
        for r in (range(len(rows)) if sweep % 2 else reversed(range(len(rows)))):
            blocks = rows[r]
            if len(blocks) > 1:
                def target(group):
                    xs = [sum(pos[p] for p in u.parents)/len(u.parents)
                          for u, c in incoming[r] if c in group]
                    ys = [pos[c] for u in outs[r] if any(p in group for p in u.parents) for c in u.children]
                    return mean(xs or ys or [pos[p] for p in group])
                old = blocks[:]
                before = cost(r)
                blocks.sort(key=target)
                if cost(r) > before and sweep:
                    blocks[:] = old
            if sizes[r] <= 42 and len(incoming[r]) + len(outs[r]) <= 80:
                best = cost(r)
                for i, block in enumerate(blocks):
                    if len(block) > 1:
                        for a, b in list(combinations(range(len(block)), 2)) + [(-1, -1)]:
                            if a == -1:
                                block.reverse()
                            else:
                                block[a], block[b] = block[b], block[a]
                            score = cost(r)
                            if score < best - 1e-6:
                                best = score
                            elif a == -1:
                                block.reverse()
                            else:
                                block[a], block[b] = block[b], block[a]
                for b in blocks[:]:
                    i = winner = blocks.index(b)
                    blocks.pop(i)
                    for j in range(len(blocks)+1):
                        blocks.insert(j, b)
                        score = cost(r)
                        if score < best - 1e-6:
                            winner, best = j, score
                        blocks.pop(j)
                    blocks.insert(winner, b)
            pos.update(indices(r))
    # A couple of cousins can bind distant branches. Try coordinated moves
    # across local minima on modest graphs, keeping the best complete order.
    if len(nodes) <= 115 and len(families) < 110 and max(sizes) <= 32:
        rng = random.Random(1)
        candidates = [i for i, size in enumerate(sizes) if size > 1]
        snapshot = lambda: [[b[:] for b in row] for row in rows]
        score = 0
        record, best_rows = score, snapshot()
        steps = min(32000, len(nodes)*440) if candidates else 0
        for step in range(steps):
            r = rng.choice(candidates)
            blocks = rows[r]
            before = cost(r)
            saved = [b[:] for b in blocks]
            if len(blocks) > 1 and rng.random() < .65:
                a, b = sorted(rng.sample(range(len(blocks)), 2))
                if rng.random() < .4:
                    blocks[a:b+1] = [k[::-1] for k in reversed(blocks[a:b+1])]
                elif rng.random() < .5:
                    blocks.insert(a, blocks.pop(b))
                else:
                    blocks.insert(b, blocks.pop(a))
            else:
                block = rng.choice(blocks)
                if len(block) < 2:
                    continue
                a, b = rng.sample(range(len(block)), 2)
                block[a], block[b] = block[b], block[a]
            delta = cost(r)-before
            heat = 55 * (.002 ** (step/steps))
            if delta < 0 or rng.random() < math.exp(-delta/heat):
                score += delta
                if score < record:
                    record, best_rows = score, snapshot()
            else:
                blocks[:] = saved
                pos.update(indices(r))
        rows = best_rows
    return [flat(r) for r in range(len(rows))]


def align(rows, families, stacked=()):
    # Project desired centres onto the ordered minimum-gap constraints (PAVA).
    partners = {tuple(sorted(pair)) for u in families.values() for pair in combinations(u.parents, 2)}
    origin = defaultdict(set)
    for f, u in families.items():
        for c in u.children:
            origin[c].add(f)
    offsets = {}
    widths = []
    for row in rows:
        dist = 0
        offsets[row[0]] = 0
        for a, b in zip(row, row[1:]):
            pair = tuple(sorted((a, b)))
            dist += 190 if pair in partners else 184 if b in stacked else 148 if origin[a] & origin[b] else 174
            offsets[b] = dist
        widths.append(dist)
    width = max(widths)
    # Give partners stronger attraction when the whole family fits a few rows.
    weight_pair = 2.4 if len(offsets)<=140 else .8
    xs = {p: offsets[p]+(width-w)/2 for row, w in zip(rows, widths) for p in row}
    for _ in range(65 if len(xs) <= 140 else 24):
        wishes = {p: [(x, 1.5), (width/2, .07)] for p, x in xs.items()}
        for u in families.values():
            if not u.parents:
                continue
            ps = sorted(u.parents, key=xs.get)
            mid = (xs[ps[0]]+xs[ps[-1]])/2
            for a, b in zip(ps, ps[1:]):
                wishes[a].append((xs[b]-190, weight_pair))
                wishes[b].append((xs[a]+190, weight_pair))
            if u.children:
                cs = sorted(u.children, key=xs.get)
                delta = (xs[cs[0]]+xs[cs[-1]])/2 - mid
                for p in ps:
                    wishes[p].append((xs[p]+delta, 1.4))
                for i, c in enumerate(cs):
                    wishes[c].append((xs[c]-delta, 1.4))
                    wishes[c].append((mid + (i-(len(cs)-1)/2)*160, .38))
        for row, w in zip(rows, widths):
            pools = []
            for p in row:
                total = sum((x-offsets[p])*t for x, t in wishes[p])
                weight = sum(t for x, t in wishes[p])
                count = 1
                while pools and pools[-1][0]/pools[-1][1] > total/weight:
                    a, b, c = pools.pop()
                    total += a
                    weight += b
                    count += c
                pools.append((total, weight, count))
            start = 0
            for total, weight, count in pools:
                for p in row[start:start+count]:
                    xs[p] = round(offsets[p]+max(0, min(width-w, total/weight)), 2)
                start += count
    if len(xs)>140:
        for row, w in zip(rows, widths):
            # A broad last generation must not pull the first household apart.
            mix = min(1, (w/max(1,width))**1.25)
            for p in row:
                xs[p] = round(mix*xs[p]+(1-mix)*(offsets[p]+(width-w)/2), 2)
    return xs, width


@dataclass
class Route:
    family: int
    role: str
    person: int
    points: list


def track(lanes, x1, x2, gap=18):
    """Reuse a horizontal lane only outside the other branches' spans."""
    a, b = sorted((x1, x2))
    for j, spans in enumerate(lanes):
        if all(b+gap < lo or hi+gap < a for lo, hi in spans):
            spans.append((a, b))
            return j
    lanes.append([(a, b)])
    return len(lanes)-1


def ports(items, centre):
    return {f: centre + (i-(len(items)-1)/2)*min(21, 100/len(items)) for i, f in enumerate(items)}


class Layout:
    def __init__(self, nodes, unions, fast=False):
        self.cards, self.marks, self.routes = {}, {}, []
        self.rows = []
        self.families = {i: u for i, u in enumerate(unions)
                         if (u.parents or list(u.children))[0] in nodes}
        families = self.families
        rank = generations(nodes, families)
        rows = row_order(nodes, families, rank, fast)
        # One horizontal slot per column of terminal siblings. They share a
        # vertical rail, never a placeholder individual or an extra generation.
        parent_set = {p for u in families.values() for p in u.parents}
        sources = defaultdict(list)
        for f, u in families.items():
            for c in u.children:
                sources[c].append(f)
        column, depth, extra_height = {}, {}, defaultdict(int)
        pitch = 135
        for r, row in enumerate(rows):
            if len(row) <= 24:
                continue
            leaves = defaultdict(list)
            for p in row:
                if p not in parent_set and len(sources[p]) == 1:
                    leaves[sources[p][0]].append(p)
            for siblings in leaves.values():
                for j in range(0, len(siblings), 4):
                    stack = siblings[j:j+4]
                    if len(stack) < 2:
                        continue
                    for k, p in enumerate(stack):
                        column[p], depth[p] = stack[0], k
                    extra_height[r] = max(extra_height[r], (len(stack)-1)*pitch)
        slots = [[p for p in row if not depth.get(p)] for row in rows]
        compact = {f: Union(u.parents, {c:'' for c in u.children if not depth.get(c)})
                   for f, u in families.items()}
        xs, width = align(slots, compact, column)
        for p, head in column.items():
            xs[p] = xs[head]
        pad = 32 if column else 0
        self.stacked = set(column)
        indices = {p: i for row in rows for i, p in enumerate(row)}
        bottom, top = defaultdict(list), defaultdict(list)
        hubs, branches, paired = {}, [], set()
        shelves, buses = defaultdict(list), defaultdict(list)
        margin = 0

        def side():
            nonlocal margin
            margin += 20
            return width+X+margin

        for f, u in families.items():
            ps = sorted(u.parents, key=xs.get)
            r = max((rank[p] for p in ps), default=min((rank[c] for c in u.children), default=0)-1)
            for c in u.children:
                top[c].append(f)
            if (len(ps) == 2 and rank[ps[0]] == rank[ps[1]] == r and indices[ps[1]] == indices[ps[0]]+1
                    and tuple(ps) not in paired and xs[ps[1]]-xs[ps[0]] >= W+50):
                paired.add(tuple(ps))
                hubs[f] = (r, (xs[ps[0]]+xs[ps[1]])/2, None)
            else:
                for p in ps:
                    bottom[p].append(f)
                hubs[f] = (r, None, None)
        feet = {p: ports(fs, xs[p]) for p, fs in bottom.items()}
        heads = {p: ports(fs, xs[p]) for p, fs in top.items()}
        for c in column:
            heads[c][sources[c][0]] = xs[c]-X-17
        extra = {}
        occupied = defaultdict(list)
        for r, x, _ in hubs.values():
            if x is not None:
                occupied[r].append(x)
        degree = Counter(p for fam in families.values() for p in fam.parents)
        for f, (r, x, _) in hubs.items():
            if x is not None:
                continue
            u = families[f]
            ends = []
            for p in u.parents:
                if rank[p] == r:
                    ends.append(feet[p][f])
                else:
                    lane = side()
                    extra[f, p] = (lane, track(shelves[rank[p]], feet[p][f], lane, 32))
                    ends.append(lane)
            if not ends:
                ends = [mean(xs[c] for c in u.children)]
            a, b = min(ends), max(ends)
            x = (a+b)/2
            if len(ends) >= 2:
                # Put a further marriage near the partner with fewer unions.
                if degree[u.parents[0]] != degree[u.parents[-1]]:
                    x = a+min(92, (b-a)/2) if degree[min(u.parents, key=xs.get)] == 1 else b-min(92, (b-a)/2)
            # Repeated marriages may have identical partners and midpoints.
            # Reserve enough space beside existing drops for the rings and year.
            if b-a > 80 and any(abs(z-x) < 34 for z in occupied[r]):
                goal = mean(xs[c] for c in u.children) if u.children else x
                slots = [a+26+i*10 for i in range(int((b-a-52)/10)+1)]
                usable = (v for v in slots if all(abs(z-v) >= 34 for z in occupied[r]))
                x = min(usable, key=lambda v: abs(v-goal), default=x)
            occupied[r].append(x)
            level = track(shelves[r], min(a, x-25), max(b, x+25), 16)
            hubs[f] = (r, x, level)
        # Route an upper stem first if it shares a column with a lower port.
        priority = Counter()
        near = defaultdict(list)
        for other,(row,z,_) in hubs.items():
            near[row,int(z//14)].append((other,z))
        for f, (r, x, _) in hubs.items():
            for c in families[f].children:
                if c not in column and len(top[c]) == 1 and abs(heads[c][f]-x) < 14:
                    heads[c][f] = x
                j = int(heads[c][f]//14)
                for k in (j-1,j,j+1):
                    for other,z in near[r,k]:
                        if f != other and abs(heads[c][f]-z) < 14:
                            priority[other] -= 1
                            priority[f] += 1
        for f in sorted(hubs, key=priority.__getitem__):
            r, x, level = hubs[f]
            targets = defaultdict(list)
            for c in families[f].children:
                targets[rank[c]].append(c)
            for rr, kids in targets.items():
                points = [heads[c][f] for c in kids]
                lane = None
                if rr != r+1:
                    lane = side()
                    exit_lane = track(buses[r], x, lane)
                else:
                    exit_lane = None
                a = lane if lane is not None else x
                j = track(buses[rr-1], min([a]+points), max([a]+points))
                branches.append((f, kids, rr-1, j, lane, exit_lane))

        # On ordered rows, lay the shortest route to the next free port first.
        # A rightward fan needs the opposite lane order from a leftward fan.
        if fast and not margin:
            by_rank = defaultdict(list)
            for i,(f,kids,rr,j,lane,start) in enumerate(branches):
                targets = [heads[c][f] for c in kids]
                by_rank[rr].append((hubs[f][1], min(targets), max(targets), i))
            for rr, arcs in by_rank.items():
                arcs.sort()
                pairs = list(zip(arcs,arcs[1:]))
                if any(b>c for (_,_,b,_),(_,c,_,_) in pairs):
                    continue
                levels = Counter()
                for (x,a,b,i),(z,c,d,j) in pairs:
                    if x+12>c:
                        levels[j] = levels[i]+1
                for (x,a,b,i),(z,c,d,j) in reversed(pairs):
                    if b+12>z:
                        levels[i] = max(levels[i],levels[j]+1)
                for x,a,b,i in arcs:
                    f,kids,rr,_,lane,start = branches[i]
                    branches[i] = (f,kids,rr,levels[i],lane,start)
                buses[rr] = [None]*(1+max(levels.values(),default=0))

        ys, bus_y = {}, {}
        # The line between two families of an omitted parent runs above their marks, so it needs the same room as a number.
        bridged = {f for fs in boundary(families) for f in fs}
        numbered = {r for f,(r,_,level) in hubs.items() if level is not None and (families[f].numbers or r>=0 and f in bridged)}
        shelf_offset = lambda r, j: Y+extra_height[r]+(42 if r in numbered else 21)+j*84
        next_y = Y
        for r in range(min([0]+list(buses)+[v[0] for v in hubs.values()]), len(rows)):
            ys[r] = next_y
            n = len(shelves[r])
            clearance = 0 if not n else (68 if r in numbered else 43)+(n-1)*84
            height = max(198, H+88+clearance+max(0, len(buses[r])-1)*21)
            next_y += extra_height[r]
            bus_y[r] = next_y + (height+clearance-max(0, len(buses[r])-1)*21)/2
            next_y += height
        for r, row in enumerate(rows):
            self.rows.append((ys[r], row))
            self.cards.update({p: (xs[p], ys[r]+depth.get(p,0)*pitch) for p in row})
        self.width = width+W+margin+pad
        self.height = ys[len(rows)-1]+Y+extra_height[len(rows)-1]
        for f, (r, x, level) in hubs.items():
            y = ys[r] + (0 if level is None else shelf_offset(r, level))
            self.marks[f] = x, y
            self.height = max(self.height, y+(51 if families[f].end else 32))
            for p in families[f].parents:
                if level is None:
                    path = [(xs[p]+(X if xs[p] < x else -X), y), (x, y)]
                else:
                    a = feet[p][f]
                    path = [(a, ys[rank[p]]+Y)]
                    if (f, p) in extra:
                        lane, j = extra[f, p]
                        b = ys[rank[p]]+shelf_offset(rank[p], j)
                        path.extend([(a, b), (lane, b), (lane, y)])
                    else:
                        path.append((a, y))
                    path.append((x, y))
                self.routes.append(Route(f, 'partner', p, path))
        for fs in boundary(families):
            fs = sorted(fs, key=self.marks.get)
            for a, b in zip(fs, fs[1:]):
                if hubs[a][0] != hubs[b][0]:
                    continue
                x, y = self.marks[a]
                z, t = self.marks[b]
                rail = min(y,t)-27
                self.routes.append(Route(a, 'bridge', -1, [(x,y),(x,rail),(z,rail),(z,t)]))
        for f, kids, rr, j, lane, start in branches:
            x, y = self.marks[f]
            path = [(x, y)]
            if lane is not None:
                ey = bus_y[hubs[f][0]]+21*start
                path.extend([(x, ey), (lane, ey)])
                x = lane
            y = bus_y[rr]+21*j
            path.append((x, y))
            ends = sorted((heads[c][f], c) for c in kids)
            a, b = ends[0][0], ends[-1][0]
            self.routes.append(Route(f, 'stem', -1, path))
            self.routes.append(Route(f, 'rail', -1, [(min(x, a), y), (max(x, b), y)]))
            for z, c in ends:
                if c in column:
                    a, b = self.cards[c]
                    route = [(z, y), (z, b), (a-X, b)]
                else:
                    route = [(z, y), (z, ys[rr+1]-Y)]
                self.routes.append(Route(f, 'child', c, route))
        self.height = max(self.height, max((y for route in self.routes for x,y in route.points), default=0))
        self.shift(X+pad, 0)

    def shift(self, dx, dy):
        def move(point):
            return round(point[0]+dx, 3), round(point[1]+dy, 3)
        for positions in (self.cards, self.marks):
            positions.update({k: move(v) for k, v in positions.items()})
        for route in self.routes:
            route.points = list(map(move, route.points))
        self.rows = [(y+dy, row) for y, row in self.rows]


def check(layouts, people, unions):
    """Check actual clipped polylines, family junctions and destination ports."""
    cards = {i: p for layout in layouts for i, p in layout.cards.items()}
    errors = []
    if set(cards) != set(range(len(people))) or sum(len(l.cards) for l in layouts) != len(people):
        errors.append('Duplicate or missing individual')
    grid = defaultdict(list)
    def cells(x, y, a, b):
        for col in range(math.floor(x/W), math.floor(a/W)+1):
            for row in range(math.floor(y/H), math.floor(b/H)+1):
                yield col, row
    for i, (x, y) in cards.items():
        for cell in cells(x-X, y-Y, x+X, y+Y):
            for j,a,b in grid[cell]:
                if abs(a-x) < W and abs(b-y) < H:
                    errors.append(f'Cards {i} and {j} overlap')
            grid[cell].append((i,x,y))
    children, partners = Counter(), Counter()
    for layout in layouts:
        rails = defaultdict(list)
        starts = defaultdict(set)
        for route in layout.routes:
            f, ps = route.family, route.points
            if route.role == 'stem':
                if ps[0] != layout.marks[f]:
                    errors.append(f'Wrong union for stem {f}')
                starts[f].add(ps[-1])
            elif route.role == 'rail':
                rails[f].append(ps)
            for (a, b), (c, d) in zip(ps, ps[1:]):
                if a != c and b != d:
                    errors.append('Unexpected diagonal')
                lo, hi = sorted((a,c))
                bottom, top = sorted((b,d))
                for cell in cells(lo,bottom,hi,top):
                    for i,x,y in grid[cell]:
                        if lo < x+X-1e-6 and hi > x-X+1e-6 and bottom < y+Y and top > y-Y:
                            errors.append(f'Line of union {f} intersects card {i}')
        for route in layout.routes:
            f, ps, p = route.family, route.points, route.person
            if route.role == 'child':
                children[f, p] += 1
                x, y = cards[p]
                a, b = ps[0]
                endpoint = (abs(ps[-1][1]-(y-Y)) < .001 and abs(ps[-1][0]-x) <= X)
                if p in layout.stacked:
                    endpoint = ps[-1][1] == y and abs(ps[-1][0]-(x-X)) < .001
                if (not endpoint or not any(
                        ly == b and l <= a <= r and any(sy == b and l <= sx <= r for sx, sy in starts[f])
                        for (l, ly), (r, _) in rails[f])):
                    errors.append(f'Child {p} has a broken link to union {f}')
            if route.role == 'partner':
                partners[f, p] += 1
                x, y = cards[p]
                if ps[-1] != layout.marks[f] or not math.isclose(max(abs(ps[0][0]-x)/X, abs(ps[0][1]-y)/Y), 1):
                    errors.append(f'Wrong partner link for {p} in union {f}')
    if children != Counter((i, c) for i, u in enumerate(unions) for c in u.children):
        errors.append('Child at the wrong union or missing child link')
    if partners != Counter((i, p) for i, u in enumerate(unions) for p in u.parents):
        errors.append('Wrong partner at a union')
    if errors:
        raise ValueError('the picture would have a wrong line, so nothing was written. This is a fault in family_tree.py, not in your file. '
                         'Try --focus @ID@ with another --generations value. Details: '+'; '.join(errors[:5]))


def label(x, y, text, size, cls='', limit=None, anchor='middle', spacing=0):
    # Narrower letters than a fifth of the size are not readable, so cut the text there. The panel shows all of it.
    if limit and len(text) > limit/size*5:
        text = text[:int(limit/size*5)-1]+'…'
    # Bound especially long patronymics using SVG's native text shaping.
    widths = sum(.31 if c in 'iļilIjt .ī1' else .86 if c in 'MmWwЖШЩЮФЫ' else
                 .72 if c.isupper() else .55 for c in text)
    length = ''
    rtl = next((unicodedata.bidirectional(c) in ('R','AL') for c in text
                if unicodedata.bidirectional(c) in ('R','AL','L')), False)
    if rtl and anchor == 'middle':
        length = ' direction="rtl" unicode-bidi="isolate"'
    if limit and widths*size+len(text)*spacing > limit and not (cls == 'title' and len(text) < 20 and widths*size<limit*1.1):
        length += f' textLength="{limit}" lengthAdjust="spacingAndGlyphs"'
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" class="{cls}" font-size="{size}"'
            f' letter-spacing="{spacing}"{length}>{esc(text)}</text>')


def group(x, y, content, attr=''):
    return f'<g transform="translate({x} {y})" {attr}>{content}</g>'


def path(d, cls='', attr=''):
    return f'<path d="{d}" class="{cls}" {attr}/>'


def omitted():
    return '<path d="M-14 -8h28v16h-28Z" fill="#845127"/>'+''.join(
        f'<circle cx="{x}" r="1.8" fill="white"/>' for x in (-7,0,7))


def mark(kind):
    if kind == 'Omitted':
        return omitted()
    if kind == 'Parent unknown':
        return '<circle r="8" class="hollow"/>'
    if kind == 'Union unrecorded':
        return path('M-9 0L0 -9 9 0 0 9Z', 'hollow')
    rings = '<circle cx="-6" r="9"/><circle cx="6" r="9"/>'
    if kind == 'Divorced':
        rings += path('M3 -13L-7 13M9 -13L-1 13', 'cut') + path('M3 -13L-7 13M9 -13L-1 13')
    return '<g class="rings">'+rings+'</g>'


def roman(n):
    s = ''
    for val, letters in [(500,'D'), (400,'CD'), (100,'C'), (90,'XC'), (50,'L'),
                         (40,'XL'), (10,'X'), (9,'IX'), (5,'V'), (4,'IV'), (1,'I')]:
        count, n = divmod(n, val)
        s += letters*count
    return s


def person_svg(i, p, xy):
    x, y = xy
    words = p.given.split()
    if p.hidden:
        content = path('M-5 -15v-5a5 5 0 0 1 10 0v5M-8 -15h16v12h-16Z', 'lock')
        content += label(0, 23, p.name, 20, 'surname', W-6)
    else:
        lines = [p.given] if p.given else []
        if len(p.given) > 10 and len(words) > 1:
            cut = min(range(1, len(words)), key=lambda a: abs(len(' '.join(words[:a]))-len(p.given)/2))
            lines = [' '.join(words[:cut]), ' '.join(words[cut:])]
        start = 7 - (len(lines)-1)*9.5 - (11 if p.surname else 0) - (10 if p.dates else 0)
        content = ''
        for j, line in enumerate(lines):
            content += label(0, start+21*j, line, 22 if j == 0 else 19, 'given' if j == 0 else 'middle', W-18)
        if p.surname:
            content += label(0, start+len(lines)*21, p.surname, 22, 'surname', W-13)
        if p.dates:
            content += label(-9 if p.partial else 0, start+(len(lines)+bool(p.surname))*21, p.dates, 14.5, 'dates', W-(28 if p.partial else 5), spacing=.6)
    if p.partial:
        content += group(58,36,'<g transform="scale(.7)">'+omitted()+'</g>')
    desc = ', '.join(filter(None, (p.name, p.dates, p.place or p.font, T['more'] if p.partial else '')))
    card = f'<rect x="{-X}" y="{-Y}" width="{W}" height="{H}"/>'
    return group(x, y, f'<title>{esc(desc)}</title>'+card+content,
                 f'class="person" data-i="{i}" id="p{i}" role="button" aria-label="{esc(desc)}" '
                 f'tabindex="{0 if not i else -1}" aria-pressed="false"')


def line_d(points):
    return 'M'+'L'.join(f'{x} {y}' for x, y in points)


def curved_lines(routes):
    # Round only free elbows. Keep T junctions exact and all arcs in the row gap.
    paths = {}
    rails = {r.points[0][1]: r.points for r in routes if r.role == 'rail'}
    ends = {}
    for r in routes:
        if r.role not in ('child', 'stem'):
            continue
        x, y = r.points[0 if r.role == 'child' else -1]
        (a, _), (b, _) = rails[y]
        if a < x < b or a == b or (r.role == 'child' and len(r.points)>2):
            continue
        same = [other.points[0 if other.role == 'child' else -1] for other in routes
                if other is not r and other.role in ('child', 'stem')]
        d = min([11, (b-a)/2]+[abs(xx-x)/2 for xx, yy in same if yy == y])
        if d < 2:
            continue
        xp = x+d if a == x else x-d
        ends[x, y] = xp
        if r.role == 'child':
            paths[id(r)] = f'M{xp} {y}Q{x} {y} {x} {y+d}L{x} {r.points[-1][1]}'
        else:
            paths[id(r)] = line_d(r.points[:-1]+[(x, y-d)])+f'Q{x} {y} {xp} {y}'
    for r in routes:
        if r.role == 'rail':
            paths[id(r)] = line_d([(ends.get((x,y),x), y) for x,y in r.points])
    return paths


def ties(layout):
    by_family = defaultdict(list)
    for route in layout.routes:
        by_family[route.family].append(route)
    out, marks = [], []
    for f, u in layout.families.items():
        x, y = layout.marks[f]
        style = f'style="--branch:{u.ink or "#345e51"}"'
        date = year_label(u.wed)
        end = year_label(u.end)
        info = T['Married']+' '+date if date else T[u.kind]
        if u.kind == 'Divorced':
            info = (info+', ' if date else '') + T['Divorced'] + (' '+end if end else '')
        curves = curved_lines(by_family[f])
        piece = []
        details = []
        for route in by_family[f]:
            p = route.person
            pts = route.points
            attrs = ''
            cls = route.role
            if cls == 'partner':
                attrs = f'data-p="{p}"'
                if u.kind in ('Union unrecorded', 'Parent unknown'):
                    cls += ' unknown'
            elif cls == 'child':
                cls += ' '+' '.join(dict.fromkeys('challenged' if key=='Challenged' else 'adopted' for key in u.children[p].split(', ') if key))
                attrs = f'data-c="{p}"'
                a, b = pts[-1]
                if u.children[p]:
                    if p in layout.stacked:
                        a, b = a-15, b+11
                    symbol = SIGNS['Challenged' if 'Challenged' in u.children[p] else u.children[p].split(', ')[0]]
                    details.append(group(a, b-11, '<circle r="11" class="badge"/>'+label(0, 6, symbol, 19, 'sign'), attrs))
                else:
                    bud = 'M-10 0L-5 -5 0 0 -5 5Z' if p in layout.stacked else 'M-5 -5L0 1 5 -5 0 -11Z'
                    details.append(group(a, b, path(bud, 'bud'), attrs))
            if cls == 'rail':
                a, b = pts[0][0], pts[1][0]
                for other in by_family[f]:
                    joint = other.points[-1 if other.role == 'stem' else 0]
                    if other.role in ('child', 'stem') and a < joint[0] < b and joint[1] == pts[0][1]:
                        details.append(group(*joint, '<circle r="4.6" class="bud"/>'))
            piece.append((curves.get(id(route), line_d(pts)), cls, attrs))
        outline = ''.join(path(d, 'halo', a) for d, c, a in piece)
        ink = ''.join(path(d, 'wire '+c, a) for d, c, a in piece)
        out.append(f'<g class="tie" data-f="{f}" {style}>{outline}{ink}{"".join(details)}</g>')
        glyph = '<circle r="15" class="ground"/>'+mark(u.kind)
        if u.numbers:
            nums = [n for p in sorted(u.numbers, key=lambda p:layout.cards[p][0]) if (n := u.numbers[p])]
            if len(set(nums)) == 1:
                nums = nums[:1]
            for i, num in enumerate(nums):
                glyph += ordinal(num, (i-(len(nums)-1)/2)*25, -25)
        if date or end:
            glyph += f'<rect x="-24" y="12" width="48" height="{36 if end and date else 18}" class="ground"/>'
            if date:
                glyph += label(0, 26, date, 15, 'wed', 45)
            if end:
                glyph += label(0, 43 if date else 26, end, 14, 'wed end', 45)
        marks.append(group(x, y, f'<title>{esc(info)}</title>'+glyph, f'class="union" data-f="{f}" {style}'))
    return ''.join(out+marks)


def legend_items(unions, people, show=False):
    kinds = {u.kind for u in unions}
    items = []
    for kind in ('Married', 'Divorced', 'Union unrecorded', 'Parent unknown'):
        if kind in kinds:
            name = T[kind]
            items.append((mark(kind), name))
    for k, s in SIGNS.items():
        if any(k in a for u in unions for a in u.children.values()):
            items.append((f'<circle r="12" class="badge"/>'+label(0, 7, s, 21, 'sign'), T[k]))
    if any(p.hidden for p in people):
        items.append((path('M-6 0v-6a6 6 0 0 1 12 0v6M-9 0h18v13h-18Z', 'lock'), T['private' if show else 'privacy']))
    if show:
        items.append((path('M-6 0v-8a6 6 0 0 1 12 0v2M-9 0h18v13h-18Z', 'lock'), T['living']))
    if any(n for u in unions for n in u.numbers.values()):
        sample = ''.join(group(x, 0, ordinal(n), f'style="--branch:{TONES[n-1]}"') for x,n in [(-14,1),(12,2)])
        items.append((sample,T['order']))
    if any(p.partial for p in people):
        items.append((omitted(),T['more']))
    return items


def legend(items):
    body = label(0, -122, T['legend'].upper(), 18, 'caps', 266, spacing=3)
    body += path('M-269 -128h124m290 0h124', 'fine')
    n = math.ceil(len(items)/2)
    for j, (g, text) in enumerate(items):
        x = -246 if j < n else 39
        y = -60+(j % n)*min(68, 173/max(1,n-1))
        if len(items) == 1:
            x, y = -92, 0
        elif len(items) == 2:
            y = 0
        elif j >= n and len(items) % 2:
            y += 25
        body += group(x, y, g+label(34, 8, text, 25, 'key', 215, 'start'))
    return body


def swallow():
    # A forked tail and two engraved fans of flight feathers.
    return """<g id="swallow" stroke="#1b4039" stroke-width="1.7" fill="#204b45" stroke-linejoin="round">
    <path d="M-50 -5Q-67 -48 -96 -99Q-53 -86 -20 -6Z" fill="#375d4e"/>
    <path d="M-49 -12L-88 -90M-45 -15L-73 -74M-41 -17L-59 -58" fill="none" stroke="#b5b58b" stroke-width="1"/>
    <path d="M50 0Q122 4 200 -28Q144 1 101 15Q153 46 190 96Q133 44 43 23Z"/>
    <path d="M68 14Q122 30 157 64M62 7Q109 10 151 -8M73 11L140 -3" fill="none" stroke="#afbb98" stroke-width="1.4"/>
    <path d="M76 17l16 5 -11 -7M81 8l19 -1 -11 4" fill="#f3edcd" stroke="none"/>
    <path d="M-110 -9L-91 -15Q-79 -39 -57 -31Q-24 -20 11 -16Q38 -14 89 13Q56 24 24 26Q-25 34 -61 19Q-85 10 -91 -4Z"/>
    <path d="M-110 -9L-87 -11L-85 -6Z" fill="#806036"/>
    <path d="M-62 10Q-6 -5 72 16C44 26 -20 44 -62 10Z" fill="#e8d9af"/>
    <path d="M-39 18Q-1 35 44 22M-34 15Q10 30 62 17M-9 13Q14 23 51 18" fill="none" stroke="#998453" stroke-width="1.1"/>
    <path d="M-92 -14Q-84 -23 -72 -24L-77 -16ZM-90 -5Q-68 -11 -48 1Q-68 0 -66 14Z" fill="#c16135" stroke="none"/>
    <circle cx="-76" cy="-13" r="4.3" fill="#fbefc2"/><circle cx="-75" cy="-13" r="3" fill="#142d2a"/>
    <path d="M-37 -11C-6 -105 71 -118 165 -139Q112 -116 78 -91Q61 -50 30 -13L2 4Q-24 10 -37 -11Z"/>
    <path d="M-16 -23C13 -97 75 -108 146 -133Q85 -108 38 -63M-12 -20Q50 -83 103 -110M-6 -12L75 -88M3 -12L68 -74M11 -10L61 -62M20 -11L52 -49M25 -9L49 -36" fill="none" stroke="#b5b999" stroke-width="1.5"/>
    <path d="M-31 -12Q-15 -54 54 -94Q22 -61 26 -51Q10 -42 12 -33Q0 -32 2 -23Q-10 -23 -7 -12Q-16 -8 -9 -3Q-24 -1 -31 -12Z" fill="#426d58"/>
    <path d="M-28 -17Q-14 -44 21 -66M-20 -17Q-12 -34 17 -54M-16 -15L10 -43" fill="none" stroke="#d6cc9d" stroke-width="1.2"/>
    </g>"""


def leaf_defs():
    # Oak leaves, drawn from the petiole out. The two sides have different lobes.
    edge = ('M12 0C18 -10 14 -19 20 -22C31 -28 40 -7 46 -14C49 -20 30 -40 47 -41'
            'C62 -43 65 -20 71 -24C78 -29 59 -52 78 -53C93 -56 99 -26 105 -30'
            'C110 -34 100 -50 113 -49C131 -48 130 -24 137 -24C142 -24 137 -35 148 -35'
            'C159 -34 161 -20 170 -17C185 -14 193 -9 192 -2C192 7 177 11 163 13'
            'C151 16 153 34 137 34C126 34 133 20 126 21C116 23 119 47 103 47'
            'C88 47 102 27 93 26C83 26 81 53 64 48C50 43 70 24 61 24'
            'C54 24 46 41 35 33C27 26 48 13 38 12C26 12 23 20 17 14Q13 11 12 0Z')
    veins = ('M0 0Q82 -5 186 -2M22 0Q31 -3 23 -18M32 -1Q46 -9 43 -3M41 -1Q58 -13 48 -34'
             'M66 -2Q91 -10 79 -46M95 -2Q121 -12 115 -43M122 -3Q143 -9 149 -30M142 -2L172 -13'
             'M28 0L22 11M36 0Q45 13 38 30M50 -1Q73 8 65 43M80 -2Q107 9 104 41'
             'M110 -2Q134 10 136 29M139 -2L161 10')
    hatch = ''
    for x in range(8, 193, 5):
        hatch += f'M{x} -3q19 -9 18 -53M{x} -1q28 10 24 54'
    leaf = (f'<clipPath id="lobes"><path d="{edge}"/></clipPath>'+
            '<g id="oak">'+path(edge, '', 'fill="currentColor" stroke="#1c493d" stroke-width="1.5"')+
            '<g clip-path="url(#lobes)"><path d="M5 0Q92 -5 194 -2V55H5Z" fill="#062f29" opacity=".39"/>'+
            path(hatch, '', 'stroke="#ede7bd" stroke-width="1.4" fill="none" opacity=".53"')+'</g>'+
            path(veins, '', 'stroke="#f5ebc7" stroke-width="1.9" fill="none"')+
            path('M-3 0L22 -1', '', 'stroke="#38523b" stroke-width="4"')+'</g>')
    nut = '''<g id="nut" stroke="#724327" stroke-width="1.5">
    <path d="M0 0Q8 11 22 4" fill="none" stroke-width="4"/>
    <path d="M31 -18Q67 -20 76 1C63 20 50 21 32 19Z" fill="#bc6731"/>
    <path d="M35 -13Q55 -15 69 -2M36 -9Q54 -10 62 -6M36 -4L51 -4" stroke="#f3c478" fill="none" stroke-width="2.5"/>
    <path d="M36 5Q60 9 72 0Q58 20 33 18Z" fill="#883e20"/>
    <path d="M39 -21C7 -27 4 25 39 22Q45 0 39 -21Z" fill="#aa8b48"/>
    <path d="M19 -10L31 -15L40 -10M17 -3L30 -8L41 -3M17 4L30 0L42 5M19 11L30 8L41 13M25 18L32 16L39 20" fill="none" stroke-width="2.7"/></g>'''
    return leaf + nut + swallow()


def bough():
    twig = ('M0 0Q134 -68 270 -82T550 -211Q607 -253 683 -250'
            'M125 -51Q216 -104 215 -230M215 -188Q167 -215 139 -252M215 -169Q243 -213 284 -245'
            'M291 -87Q332 -143 353 -243M341 -193Q385 -219 432 -226M460 -152Q548 -145 623 -115'
            'M555 -138Q599 -154 635 -194M100 -41Q132 -110 94 -165M472 -159Q518 -204 520 -253')
    s = path(twig, '', 'fill="none" stroke="#4b5437" stroke-width="6" stroke-linecap="round"')
    s += path('M0 0Q134 -68 270 -82T550 -211', '', 'fill="none" stroke="#725337" stroke-width="12"')
    s += path('M0 -3Q134 -71 270 -85T550 -214', '', 'fill="none" stroke="#dab678" stroke-width="2"')
    leaves = [(94,-160,-127,.72), (99,-142,-83,.71), (164,-83,-155,.87),
              (138,-252,-141,.77), (215,-226,-95,.85), (277,-240,-60,.81),
              (211,-157,-32,.63), (237,-77,17,1.02), (163,-67,-7,.67),
              (347,-207,-69,.78), (353,-242,-104,.62), (426,-226,-29,.9),
              (519,-250,-60,.89), (563,-220,-44,.71), (625,-246,-18,.86),
              (678,-250,2,.97), (635,-194,-7,.77), (616,-118,23,.9),
              (553,-134,51,.76), (464,-152,8,.64), (325,-97,-23,.75)]
    tones = ['#65805a', '#37634d', '#577653', '#264f40', '#849059']
    for i, (x, y, a, scale) in enumerate(leaves):
        s += f'<use href="#oak" color="{tones[i%5]}" transform="translate({x} {y}) rotate({a}) scale({scale} {scale*(-1 if i%2 else 1)})"/>'
    for x, y, a, k in [(128,-60,18,.94),(136,-57,40,.88),(341,-192,-2,.92),(343,-194,-22,.87),
                        (583,-238,35,.96),(636,-190,20,.78),(468,-150,47,1.04)]:
        s += f'<use href="#nut" transform="translate({x} {y}) rotate({a}) scale({k})"/>'
    return s


def decoration(w, h, main, offset):
    flowers = ''
    for x, y, angle in [(35, 35, 0), (w-35, 35, 90), (w-35, h-35, 180), (35, h-35, 270)]:
        petals = path('M-11 0Q0 -24 11 0Q0 24 -11 0M0 -11Q-24 0 0 11Q24 0 0 -11', '', 'fill="#946133"')
        petals += '<circle r="4.3" fill="#f3cd81"/>'
        petals += path('M10 10Q32 9 41 41Q9 32 10 10M16 5Q29 -2 79 0Q33 12 16 5M5 16Q-2 29 0 79Q12 33 5 16', '', 'fill="#a38249"')
        petals += path('M7 7L42 42', '', 'stroke="#f6e5bb" stroke-width="2"')
        flowers += group(x, y, f'<g transform="rotate({angle})">{petals}</g>')

    def clear(a, b, c, d):
        if a < 185 or b < 48 or b >= d or a >= c:
            return False
        for x, y in main.cards.values():
            if a-X < x < c+X and b-Y < y < d+Y:
                return False
        for r in main.routes:
            for (x, y), (xx, yy) in zip(r.points, r.points[1:]):
                if min(x,xx)<c+18 and max(x,xx)>a-18 and min(y,yy)<d+18 and max(y,yy)>b-18:
                    return False
        return True

    if offset < 240 and clear(w-554, 53, w-62, 277) and h > 935:
        flowers += group(w-68, 61, '<g transform="scale(-.54 -.50)">'+bough()+'</g>')
    if h < offset+main.height+100 and len(main.rows)>3:
        for k in (.93, .8, .64, .50):
            if clear(194, h-69-414*k, 228+865*k, h-50) and w>1390+865*k:
                flowers += group(220, h-74, f'<g transform="scale({k})">'+bough()+'</g>')
                break
    if (h < offset+main.height+100 and len(main.rows)>5 and w>2310
            and clear(w-970, h-827, w-85, h-496)):
        flowers += group(w-742, h-648, '<use href="#swallow" transform="rotate(10) scale(1.13)"/>')
        flowers += group(w-353, h-709, '<use href="#swallow" transform="rotate(-13) scale(.71)"/>')
    return flowers


def crossings(layouts):
    # Count intersections inside unrelated segments, excluding shared endpoints.
    events = []
    for layout in layouts:
        for route in layout.routes:
            f = route.family
            for (x,y),(a,b) in zip(route.points,route.points[1:]):
                if x==a and b!=y:
                    events.append((x,1,min(y,b),f,max(y,b)))
                elif y==b and a!=x:
                    events.append((min(x,a),2,y,f,0))
                    events.append((max(x,a),0,y,f,0))
    active = []
    total = 0
    for x,kind,y,f,b in sorted(events):
        if kind==2:
            bisect.insort(active,(y,f))
        elif kind==0:
            active.pop(bisect.bisect_left(active,(y,f)))
        else:
            lo=bisect.bisect_right(active,(y,math.inf))
            hi=bisect.bisect_left(active,(b,-1))
            total+=sum(g!=f for _,g in active[lo:hi])
    return total


def poster(people, unions, title, report=None, show=False):
    today = datetime.date.today()
    made = spoken(today.year, today.month)
    groups = components(people, unions)
    layouts = [Layout(set(c), unions, len(people)>140) for c in groups]
    main = layouts[0]
    if report is not None:
        report['groups'] = groups
    items = legend_items(unions, people, show)
    target = math.sqrt(sum((l.width+130)*(l.height+150) for l in layouts[1:])*1.75)
    if len(people)==1 and not unions:
        # A single record gets a portrait plate rather than an empty chart.
        w,h = 640,810
        x,y = 320,391
        main.shift(x-X,y-Y)
        check(layouts,people,unions)
        if report is not None:
            report['crossings'] = 0
        bg = f'<rect width="{w}" height="{h}" class="ground"/>'
        for m in (30,39):
            bg += f'<rect x="{m}" y="{m}" width="{w-2*m}" height="{h-2*m}" class="frame"/>'
        bg += decoration(w,h,main,260)
        bg += group(573,63,'<g transform="scale(-.30 -.30)">'+bough()+'</g>')
        bg += group(64,741,'<g transform="scale(.34)">'+bough()+'</g>')
        bg += label(x,235,title,49,'title',492)+path('M146 276h348M146 518h348','fine')
        for j,(symbol,caption) in enumerate(items):
            bg += group(198,549+j*39,symbol+label(34,7,caption,20,'key',320,'start'))
        bg += label(w/2,h-50,made,15,'made',400)
        card = person_svg(0,people[0],(x,y)).replace(f'translate({x} {y})',f'translate({x} {y}) scale(2)')
        return f'<defs>{leaf_defs()}</defs><g aria-hidden="true">{bg}</g>'+card,w,h,(x,y,0)
    w = max(1240, main.width+296, max(l.width+230 for l in layouts), round(target))
    left = (w-main.width)/2+50
    # Reserve empty corners for the title, key and a small disconnected group.
    first_x = min(main.cards[p][0] for p in main.rows[0][1])+left-X
    top = 96 if first_x >= 1290 and len(main.rows)>1 and main.rows[0][0] == Y else 260
    main.shift(left, top)
    h = top+main.height+90
    inset = len(layouts) == 2 and layouts[1].width <= 230 and layouts[1].height <= 325
    extent = max([x+X for x, y in main.cards.values() if y > h-550] +
                 [x for r in main.routes for x, y in r.points if y > h-550]+[0])
    room = w-extent
    boxes = []
    if inset and room > 1130:
        l = layouts[1]
        l.shift(w-214-l.width/2, h-264-l.height/2+26)
        boxes.append((w-374, h-479, 320, 427, T['group']))
        more = []
    else:
        inset = False
        more = layouts[1:]
    if items:
        if room > (1130 if inset else 710):
            key = group(w-(760 if inset else 370), h-240, legend(items))
        else:
            h += 305
            key = group(w/2, h-154, legend(items))
    else:
        key = ''
    if more:
        x = 70
        shelf = h
        for i, l in enumerate(more, 1):
            ww = max(l.width+84, 260)
            if x+ww > w-70:
                shelf = h+35
                x = 70
            l.shift(x+(ww-l.width)/2, shelf+81)
            boxes.append((x, shelf, ww, l.height+118, f"{T['group']} {i}"))
            x += ww+30
            h = max(h, shelf+l.height+118)
        h += 65
    check(layouts, people, unions)
    if report is not None:
        report['crossings'] = crossings(layouts)
    bg = f'<rect width="{w}" height="{h}" class="ground"/>'
    for m in (30, 39):
        bg += f'<rect x="{m}" y="{m}" width="{w-2*m}" height="{h-2*m}" class="frame"/>'
    for x, y, ww, hh, caption in boxes:
        bg += group(x, y, f'<rect width="{ww}" height="{hh}" class="separate"/>'+
                    label(ww/2, 45, caption.upper(), 16, 'caps', ww-20, spacing=2.3))
    for i, (y, row) in enumerate(main.rows):
        births = [d for p in row if common_years(d := people[p].born) or common_years(d := people[p].baptised)]
        dates = [n for d in births for n in common_years(d)]
        interval = '–'.join(map(str, sorted({min(dates), max(dates)}))) if dates else ''
        if len(set(dates)) == 1:  # A row that holds only "before 1795" must not show 1795 as a known year.
            interval = min(map(year_label, births), key=lambda text: not text[0].isdigit())
        elif dates:  # "before 1795" can be earlier than 1795, and "after 1810" later than 1810.
            first, last = (next((year_label(d) for d in births if year_parts(d)[0] in keys and {*common_years(d)} == {year}), str(year))
                           for year, keys in ((min(dates), ('BEF', 'TO')), (max(dates), ('AFT', 'FROM'))))
            interval = f'{first}–{last}'
        lines = interval.replace('–', '–\n', 1).split('\n') if len(interval) > 14 else [interval]
        bg += group(119, y, label(0, 4, roman(i+1), 33, 'rank', 104) +
                    ''.join(label(0, 32+18*n, line, 16, 'range', 110, spacing=.6) for n, line in enumerate(lines))+
                    path('M-18 -37h36', 'fine'))
    bg += label(w-(400 if inset else 125), h-52, made, 15, 'made', 400, 'end')
    count = len(main.rows)
    meta = '    ·    '.join(f'{T[k].upper()} {n}' for k,n in [
        ('people',len(people)), ('generations',count), ('unions',len(unions))])
    if LANG == 'en':
        meta = f'{len(people)} PEOPLE     ·     {count} GENERATION{"S" if count != 1 else ""}     ·     {len(unions)} UNION{"S" if len(unions)!=1 else ""}'
    mast = label(0, 0, title, 107, 'title', 1030, 'start')
    if title.endswith(' '+T['title']):
        mast = mast.replace(' '+T['title']+'</text>', ' <tspan font-style="italic">'+T['title']+'</tspan></text>')
    mast += label(4, 53, meta, 19, 'caps', 1020, 'start', 3.8)
    mast = group(226 if top < 250 else 105, 145, mast, 'class="mast"')
    artwork = decoration(w, h, main, top)
    paths = ''.join(ties(l) for l in layouts)
    cards = ''.join(person_svg(i, people[i], l.cards[i]) for l in layouts for _, row in l.rows for i in row)
    body = f'<defs>{leaf_defs()}</defs><g aria-hidden="true">{bg}{artwork}{mast}{key}</g>{paths}{cards}'
    couples = [f for f,u in main.families.items() if len(u.parents)>=2]
    def earliest(f):
        u = unions[f]
        return min([y for p in u.parents for y in common_years(people[p].born) or common_years(people[p].baptised)] or common_years(u.wed) or [10000]), main.marks[f][1]
    start = main.marks[min(couples,key=earliest)] if couples else main.cards[main.rows[0][1][0]]
    diameter = 0
    if couples:
        u = unions[min(couples,key=earliest)]
        diameter = max(abs(main.cards[p][0]-start[0])*2 for p in u.parents)
    return body, w, h, (*start, diameter)


STYLE = """
*{box-sizing:border-box}
:root{--ink:#173f36;--paper:#fcf8ed;--rust:#a34527;--line:#c5b795;--ui:#fffdf6;--muted:#516861;--desk:#e0e0d3}
body{margin:0;color:var(--ink);background:var(--desk);font:15px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
button,input{font:inherit;color:inherit}
button{cursor:pointer;background:none;border:0}
button:hover,button:focus-visible{background:color-mix(in srgb,var(--ink) 9%,transparent)}
:focus-visible{outline:2px solid var(--rust);outline-offset:1px}
header{height:66px;background:var(--ui);display:flex;align-items:center;padding:0 24px;gap:18px;border-bottom:1px solid var(--line);position:relative;z-index:3}
.heading{font:23px Georgia,serif;letter-spacing:-.6px;margin-right:auto;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
header .db-btn-group,header .db-btn--primary{flex:none;white-space:nowrap}
.db-btn,.db-field{display:flex;align-items:center;justify-content:center;gap:8px;font-size:14px;font-weight:500;min-height:38px;min-width:40px}
.db-btn svg,.db-field svg{width:19px;height:19px;fill:none;stroke:currentColor;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round;flex-shrink:0}
.db-btn-group,.db-field{display:flex;align-items:center;border:1px solid var(--line);border-radius:5px}
.db-field{height:40px;padding:0 10px;flex:none;width:min(28vw,330px);position:relative}
.db-field__input{width:100%;border:0;outline:0;background:transparent;font-weight:400}
.db-field:focus-within{outline:2px solid var(--ink)}
.db-field__input::placeholder{color:var(--muted)}
kbd{font:14px monospace;border:1px solid var(--line);border-radius:3px;padding:1px 5px}
.db-btn--primary{background:var(--ink);color:var(--ui);border-radius:5px;height:40px;padding:0 16px}
.db-btn--primary:hover,.db-btn--primary:focus-visible{background:var(--rust)}
#fit{border-left:1px solid var(--line);padding:0 15px}
#ratio{min-width:53px;text-align:center;font-size:13px;font-variant-numeric:tabular-nums}
main{position:relative;height:calc(100dvh - 66px);overflow:hidden}
#stage{height:100%;width:100%;position:relative;overflow:hidden;touch-action:none;cursor:grab}
#plate{position:absolute;display:block;touch-action:none;user-select:none;fill:#173f36;background:var(--paper);font-family:Georgia,"Times New Roman",serif}
#plate text{white-space:pre}
.ground{fill:var(--paper)}
.frame,.fine,.separate{fill:none;stroke:#ad8752;stroke-width:1.6}
.frame:first-of-type{stroke-width:3}
.fine{stroke-width:1.4}
.separate{stroke-dasharray:6 6}
.title{font-family:Baskerville,"Iowan Old Style",Georgia,serif;letter-spacing:-3px}
.rank,.caps,.wed,.end{fill:#934728}
.caps,.dates,.range,.made,.wed,.sign{font-family:"Avenir Next","Segoe UI",Arial,sans-serif}
.caps{font-weight:600}
.range,.made,.dates{fill:#495e56;font-variant-numeric:tabular-nums}
.wed{font-weight:600}
.end{font-style:italic}
.person{cursor:pointer;outline:none}
.relation path{fill:#285746}
.full .relation path,.half .relation path,.step .relation path,.possible .relation path{fill:#944827}
.relation text{font-family:Arial,sans-serif;font-weight:600;fill:#fffdf6}
.person rect{fill:transparent;stroke:transparent;stroke-width:2}
.person:hover rect,.person:focus-visible rect{fill:#f4ead2;stroke:#a85933}
.given{font-weight:600}
.surname{font-style:italic}
.wire,.halo,.rings,.lock,.hollow,.badge{fill:none;stroke-linejoin:round;stroke-linecap:round}
.wire{stroke:#456b61;stroke-width:2.6}
.halo,.cut{stroke:var(--paper);stroke-width:10}
.partner,.rings,.hollow,.badge{stroke:#345e51;stroke-width:2.8}
.cut{stroke-width:6}
.hollow,.badge{fill:var(--paper)}
.unknown,.bridge{stroke-dasharray:3 7}
.tie .bridge{stroke:#845127}
.adopted{stroke-dasharray:10 6}
.challenged{stroke-dasharray:1 7;stroke-width:3.3}
.sign{fill:#963e1f;font-weight:700}
.tie .wire,.union .rings,.union .hollow,.tie .badge{stroke:var(--branch)}
.tie .wire{stroke-width:3}
.tie .bud,.tie .sign,.union .wed,.order{fill:var(--branch)}
.order{stroke:var(--paper);stroke-width:1.6}
.digit{fill:white;font-family:Arial,sans-serif;font-weight:700}
.lock{stroke:#6f806a;stroke-width:2.5}
[hidden]{display:none!important}
@media(max-width:850px){
 header{gap:9px;padding:0 10px}
 .heading{font-size:18px;max-width:37vw}
 #print span,#fit span,kbd{display:none}
 .db-field{width:auto;flex:1;min-width:0}
 .db-field__input{font-size:16px;min-width:0}
 #fit,#print{padding:0}
}
@media(max-width:600px){
 header{height:96px;flex-wrap:wrap;gap:0 10px;padding:4px 12px 10px}
 .heading{width:100%;max-width:none;text-align:center;font-size:19px}
 main{height:calc(100dvh - 96px)}
 #ratio{display:none}.db-btn{min-width:37px}.db-btn-group{flex:none}
}
#dock{position:absolute;height:102px;left:0;right:0;background:var(--ui);border-top:1px solid var(--line);display:flex;flex-direction:column;justify-content:center;align-items:flex-start;padding:0 56% 0 5%;font-size:14px;color:var(--muted)}
#magnification{font:26px Georgia,serif;color:var(--ink);margin-top:5px}
@media screen{
 #stage.docked{height:calc(100% - 102px)}
 #stage.docked.reading{height:calc(100% - 66px)}
 #stage.reading+#dock{height:66px}
 #stage.reading+#dock span{font-size:21px}
}
#overview{position:absolute;background:var(--paper);border:1px solid #8a7950;box-shadow:0 2px 8px #13282135;cursor:crosshair;touch-action:none}
#overview canvas{width:100%;height:100%;display:block}
#window{position:absolute;border:2px solid #b63718;background:#bd55231a;pointer-events:none}
#living{position:absolute;left:12px;top:12px;padding:6px 10px;border-radius:4px;background:#a34527;color:#fffdf6;font-size:13px;pointer-events:none}
#intro,#browse{display:none}
@media screen and (max-width:750px){
 #intro,#browse{position:absolute;display:flex;flex-direction:column;align-items:center;text-align:center;left:15px;right:15px;gap:12px}
 #intro{bottom:calc(50% + 28vw);pointer-events:none}
 #intro strong{font:30px/1.1 Georgia,serif;overflow-wrap:anywhere;max-width:100%;max-height:70px;overflow:hidden}
 #intro small{font-size:11px;letter-spacing:1px;text-transform:uppercase}
 #browse{top:calc(50% + 29vw)}
 #browse small{font-size:14px}
}
#matches{position:absolute;left:0;top:calc(100% + 8px);width:max(100%,290px);max-height:min(65vh,550px);overflow:auto;background:var(--ui);border:1px solid var(--line);border-radius:4px;padding:4px}
#matches button,.relative{width:100%;text-align:left;padding:10px 8px;border-bottom:1px solid color-mix(in srgb,var(--line) 50%,transparent);display:flex;align-items:center;justify-content:space-between;gap:12px}
#matches button:last-child,.relative:last-child{border:0}
#matches p{padding:0 12px}
small{font-size:12px;color:var(--muted);font-variant-numeric:tabular-nums}
.relative small,#matches small{white-space:pre-line;max-width:45%;text-align:right;flex-shrink:0}
.person,.tie,.union{transition:opacity .16s}
.dim{opacity:.22}
.person.dim:hover,.person.dim:focus-visible{opacity:1}
@media screen{
 .mast.outside{visibility:hidden}
 .selected text,.selected .dates{fill:#fff6de}
 .selected rect,.selected:hover rect,.selected:focus-visible rect{fill:#173f36;stroke:#173f36}
 .selected .lock{stroke:#fff6de}
 .selected:focus-visible rect{stroke:#b36837;stroke-width:3}
 .kin rect{fill:#e2ebdb;stroke:#77947f;stroke-width:1}
 .full rect,.half rect,.step rect,.possible rect{fill:#faecd3;stroke:#a7512b}
 .half rect,.possible rect{stroke-dasharray:8 4}
 .step rect{stroke-dasharray:2 4}
 .live .wire{stroke-width:3.2}

}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
aside{position:absolute;right:0;top:0;width:min(357px,36vw);height:100%;background:var(--ui);border-left:1px solid var(--line);padding:26px 26px 36px;overflow:auto;overscroll-behavior:contain}
.panelhead{display:flex;align-items:center;justify-content:space-between;color:var(--rust);font-size:11px;letter-spacing:2px;font-weight:650}
#close{font:26px Georgia,serif;margin:-7px -10px -7px 0;color:var(--ink)}
h1{font:36px/1.05 Georgia,serif;margin:20px 0 12px;letter-spacing:-.7px;overflow-wrap:anywhere}
.vital{font-size:14px;line-height:1.55;margin-bottom:16px;color:var(--muted)}
aside p{margin:5px 0}
aside .relative{padding:10px 5px;line-height:1.3;font-size:14px;overflow-wrap:anywhere}
.relative::after{content:'›';font-size:19px;color:var(--rust)}
.relative span{flex:1}
aside h2,summary{font-size:11px;letter-spacing:1.6px;color:var(--rust);font-weight:650;text-transform:uppercase;margin:23px 0 5px;display:flex;align-items:center;gap:8px}
summary{cursor:pointer;display:list-item}
aside h2::after{content:'';flex:auto;border-top:1px solid var(--line)}
aside h2.full:before,aside h2.half:before,aside h2.step:before,aside h2.possible:before{content:'';width:14px;height:10px;border:1.5px solid currentColor}
aside h2.half:before,aside h2.possible:before{border-style:dashed}
aside h2.step:before{border-style:dotted}
.orderTag{display:grid;place-items:center;width:22px;height:22px;color:white;border-radius:50%}
.familyline{font:italic 16px Georgia,serif;margin:14px 0 4px;color:var(--muted)}
.tiny{font-size:12px;color:var(--muted);line-height:1.5}
.sr{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
@media(max-width:750px){
 aside{width:100%;height:38%;top:auto;bottom:0;padding:16px 21px;border-top:1px solid var(--line);border-left:0}
 h1{font-size:25px;margin:12px 0 5px}.vital{margin-bottom:5px}.vital p{display:inline;margin-right:12px}
 aside h2,summary{margin-top:15px}
}
@media(max-width:600px){#matches{position:fixed;left:8px;top:94px;width:calc(100% - 16px)}}
@media(prefers-color-scheme:dark){
 :root{--ui:#18352f;--desk:#0a201c;--line:#547266;--ink:#f6efd9;--muted:#c0cfbf;--rust:#e29d73}
 .db-btn--primary{color:#18352f}
}
@media print{
 html,body,main,#stage{width:100%!important;height:100%!important;margin:0!important;padding:0!important;overflow:hidden!important;background:var(--paper)}
 header,aside,.relation,#overview,#dock,#living{display:none!important}
 #plate{width:100%!important;height:100%!important;transform:none!important;inset:0!important;print-color-adjust:exact;-webkit-print-color-adjust:exact}
 #plate .dim{opacity:1!important}
 #plate .person rect{fill:none!important;stroke:none!important}
}
"""

BAR = """
<header>
<div class="heading" dir="auto">@@TITLE@@</div>
<div class="db-field"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg>
<input type="search" class="db-field__input" id="search" autocomplete="off" placeholder="{{search}}" aria-label="{{search}}" aria-controls="matches"><kbd>/</kbd>
<div id="matches" hidden></div></div>
<nav class="db-btn-group" aria-label="{{zoom}}">
<button class="db-btn" id="out" aria-label="{{out}}" title="{{out}} (−)"><svg viewBox="0 0 24 24"><path d="M5 12h14"/></svg></button>
<output id="ratio"></output>
<button class="db-btn" id="in" aria-label="{{in}}" title="{{in}} (+)"><svg viewBox="0 0 24 24"><path d="M5 12h14M12 5v14"/></svg></button>
<button class="db-btn" id="fit" aria-label="{{whole}}" title="{{whole}} (0)"><svg viewBox="0 0 24 24"><path d="M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6"/></svg><span>{{fit}}</span></button>
</nav>
<button id="print" class="db-btn db-btn--primary" aria-label="{{print}}" title="{{print}}"><svg viewBox="0 0 24 24"><path d="M6 9V3h12v6M6 17H3V9h18v8h-3M6 14h12v7H6Z"/></svg><span>{{print}}</span></button>
</header>
"""

SCRIPT = """
const $ = id=>document.getElementById(id);
const stage=$('stage'), plate=$('plate');
const W=plate.viewBox.baseVal.width, H=plate.viewBox.baseVal.height;
let scale,dx,dy,base;
function paint(){
  const [vw,vh]=area();
  if(scale>base){
    dx=W*scale<vw?(vw-W*scale)/2:Math.min(0,Math.max(vw-W*scale,dx));
    dy=H*scale<vh?(vh-H*scale)/2:Math.min(0,Math.max(vh-H*scale,dy));
  }
  mapView(vw,vh);
  const title=plate.querySelector('.mast');
  if(title){
    const x=title.transform.baseVal.getItem(0).matrix.e*scale+dx;
    title.classList.toggle('outside',scale>base&&(x<0||x+1030*scale>vw));
  }
  plate.style.width=W+'px';plate.style.height=H+'px';
  plate.style.transformOrigin='0 0';
  plate.style.transform='translate('+dx+'px,'+dy+'px) scale('+scale+')';
  $('ratio').value=Math.max(.1,Math.round(scale*1000)/10).toFixed(scale<.01?1:0)+'%';
  $('intro').hidden=$('browse').hidden=!(people.length>1&&scale===base&&panel.hidden&&H*scale+268<stage.clientHeight);
  $('intro').style.bottom=$('browse').style.top='calc(50% + '+(H*scale/2+28)+'px)';
}
function fit(){
  const m=innerWidth<600?8:32;
  const wide=22*Math.min((stage.clientWidth-m)/W,(stage.parentNode.clientHeight-m)/H)<7;
  stage.classList.toggle('docked',innerWidth<=750&&wide);
  scale=base=Math.max(.0001,Math.min((stage.clientWidth-m)/W,(stage.clientHeight-m)/H));
  dx=(stage.clientWidth-W*scale)/2;dy=(stage.clientHeight-H*scale)/2;paint();
}
const panel=$('panel'),search=$('search'),matches=$('matches');
const people=data.people,fams=data.families;
const byId=people.map((p,i)=>$('p'+i));
const coords=byId.map(el=>{let m=el.transform.baseVal.getItem(0).matrix;return [m.e,m.f]});
const T=data.ui;
const name=i=>people[i].hidden?T.private:[people[i].given,people[i].surname].filter(Boolean).join(' ');
const dates=i=>byId[i].querySelector('.dates')?.textContent||'';
const indexOf=el=>Number(el.dataset.i);
const own=(f,i)=>Object.prototype.hasOwnProperty.call(f.children,i);
const kids=f=>Object.keys(f.children).map(Number);
const origin=people.map(()=>[]),partners=people.map(()=>[]);
fams.forEach(f=>{
  f.parents.forEach(i=>partners[i].push(f));
  kids(f).forEach(i=>origin[i].push(f));
});
// A foster or step link joins a child to a home, and makes no ancestors. A parent who is cut off has a text as key.
const LOOSE=/Foster|Stepparent|Nonbirth/;
const mark=(f,c,p)=>f.ties?.[c]?.[typeof p==='string'?'o'+p:p]??f.children[c];
const near=(f,c,p)=>!LOOSE.test(mark(f,c,p));
const adults=f=>[...f.parents,...Object.keys(f.outside)];
const parents=i=>origin[i].flatMap(f=>f.parents.filter(p=>near(f,i,p)));
const asParent=i=>partners[i].sort((a,b)=>(a.numbers[i]||1e9)-(b.numbers[i]||1e9));
const children=i=>asParent(i).flatMap(f=>kids(f).filter(c=>near(f,c,i)));
const unique=items=>[...new Set(items)];
const carers=i=>unique(origin[i].flatMap(f=>f.parents.filter(p=>!near(f,i,p)))).filter(p=>!parents(i).includes(p));
const wards=i=>unique(asParent(i).flatMap(f=>kids(f).filter(c=>!near(f,c,i)))).filter(c=>!children(i).includes(c));
const tie=(c,p)=>origin[c].filter(f=>f.parents.includes(p)).map(f=>mark(f,c,p)).find(m=>LOOSE.test(m));
const isStep=m=>/Stepparent/.test(m);
let selected=null,active=0;
function area(){
  let w=stage.clientWidth,h=stage.clientHeight;
  if(!panel.hidden){
    if(innerWidth<=750)h-=panel.offsetHeight;
    else w-=panel.offsetWidth;
  }
  return [w,h];
}
function center(i,read=true){
  const [w,h]=area(),[x,y]=coords[i];
  const r=relations(i);
  const family=[i,...r.ps,...r.care,...r.spouses,...r.full,...r.half,...r.step,...r.possible,...r.bonds,...children(i),...r.ward];
  const xs=family.map(p=>coords[p][0]);
  const a=Math.min(...xs)-106,b=Math.max(...xs)+106;
  if(read)scale=Math.max(base,Math.min(1.34,Math.max(w>760 ? .84 : .94,w/(b-a))));
  dx=w/2-x*scale;dy=h*(w<=750 ? .38:.46)-y*scale;
  if(read&&w>760){
    // Fit another tier of relatives when their names stay legible.
    const ys=[i,...r.above,...r.below].map(p=>coords[p][1]).filter(b=>b>=y-591&&b<=y+610);
    const top=Math.min(...ys)-91,bottom=Math.max(...ys)+72;
    const z=Math.min(scale,h/(bottom-top));
    if(z>=Math.max(base,.70)&&Math.abs(y-(top+bottom)/2)*z<h*.22){
      scale=z;dy=(h-(top+bottom)*z)/2;
      dx=w/2-x*scale;
    }
  }
  if((b-a)*scale<=w+1)dx=Math.min(-a*scale,Math.max(w-b*scale,dx));
  else if(w>760){
    const core=[i,...r.ps,...r.spouses,...children(i)].map(p=>coords[p][0]);
    const l=Math.min(...core)-84,right=Math.max(...core)+84;
    if((right-l)*scale<=w)dx=Math.min(-l*scale,Math.max(w-right*scale,dx));
    else if(read&&w/(right-l)>=Math.max(base,.70)){
      const z=w/(right-l);
      dy=h/2-(h/2-dy)*z/scale;scale=z;dx=-l*scale;
    }
  }
  paint();
}
function zoom(f,x,y){
  let [w,h]=area();x=x??w/2;y=y??h/2;
  const s=Math.max(base*.75,Math.min(Math.max(4,base*4),scale*f));
  dx=x-(x-dx)*s/scale;dy=y-(y-dy)*s/scale;scale=s;paint();
}
function kin(i,step){
  let seen=new Set([i]),queue=[i];
  while(queue.length){
    for(let id of step(queue.pop()))if(!seen.has(id)){seen.add(id);queue.push(id)}
  }
  seen.delete(i);return [...seen];
}
function relations(i){
  const above=kin(i,parents),below=kin(i,children),ps=unique(parents(i));
  const care=carers(i),ward=wards(i);
  const roots=c=>unique(origin[c].flatMap(f=>adults(f).filter(p=>near(f,c,p))));
  const others=c=>origin[c].flatMap(f=>adults(f).filter(p=>!near(f,c,p)));
  const sources=roots(i),away=others(i),sides={},bond={};
  const full=[],half=[],possible=[],step=[],bonds=[];
  const shared=new Set();
  for(const f of fams.filter(f=>own(f,i)))for(const c of kids(f)){
    if((adults(f).length?adults(f):[null]).some(p=>near(f,i,p)&&near(f,c,p)))shared.add(c);
    else{
      const marks=[f.children[i],f.children[c]];
      bond[c]??=marks.find(isStep)||marks.find(m=>LOOSE.test(m));
    }
  }
  const spouses=unique(asParent(i).flatMap(f=>f.parents)).filter(p=>p!==i);
  const links=unique(ps.flatMap(asParent).flatMap(f=>f.parents)).filter(p=>!ps.includes(p));
  const steps=new Set([...links,...care.filter(p=>isStep(tie(i,p)))].flatMap(children).concat(ps.flatMap(p=>wards(p).filter(c=>isStep(tie(c,p))))));
  people.forEach((p,c)=>{
    if(c===i||above.includes(c)||below.includes(c)||spouses.includes(c))return;
    const cp=roots(c),both=cp.filter(v=>sources.includes(v)),n=both.length;
    const key=both[0];
    if(n===1)sides[c]=typeof key==='number'?people[key].sex:origin[i].find(f=>key in f.outside).outside[key];
    if(n>=2)full.push(c);
    else if(n===1&&(sources.length>1&&cp.length>1||cp.some(p=>away.includes(p))||others(c).some(p=>sources.includes(p))))half.push(c);
    else if(shared.has(c)||n)possible.push(c);
    else if(steps.has(c)||isStep(bond[c]))step.push(c);
    else if(bond[c])bonds.push(c);
  });
  return {above,below,ps,spouses,full,half,possible,step,links,sides,care,ward,bond,bonds};
}
const describe=value=>value.split(', ').map(key=>T[key]).join(', ');
const words={...T.kin,stepChild:T.stepChild};
const word=(type,j)=>words[type][({M:0,F:1})[people[j].sex]??2];
const side=(r,j)=>words.side[({M:0,F:1})[r.sides[j]]??2];
function annotate(el,j,i,r){
  const type=['full','half','step','possible'].find(key=>r[key].includes(j))||
    (r.ps.includes(j)?'parent':r.spouses.includes(j)?'spouse':children(i).includes(j)?'child':
    r.above.includes(j)?(r.ps.some(p=>parents(p).includes(j))?'grandparent':'ancestor'):
    r.below.includes(j)?(parents(j).some(p=>parents(p).includes(i))?'grandchild':'descendant'):
    r.care.includes(j)&&!isStep(tie(i,j))?'parent':r.ward.includes(j)?(isStep(tie(j,i))?'stepChild':'child'):r.bonds.includes(j)?'possible':'stepParent');
  const attr=origin[j].map(f=>f.children[j]).join();
  const flag=(attr.includes('Adopted')?'+ ':'')+(attr.includes('Challenged')?'? ':'');
  const home=type.startsWith('step')?'':r.care.includes(j)?tie(i,j):r.ward.includes(j)?tie(j,i):r.bonds.includes(j)?r.bond[j]:'';
  const label=flag+word(type,j),second=type==='half'?'('+side(r,j)+')':home?'('+describe(home)+')':'';
  const ns=plate.namespaceURI,tag=document.createElementNS(ns,'g');
  tag.setAttribute('class','relation');
  const bg=document.createElementNS(ns,'path');
  bg.setAttribute('d','M-68 -44h136v-'+(second?39:23)+'h-136Z');tag.append(bg);
  function line(text,y,size){
    const t=document.createElementNS(ns,'text');
    t.setAttribute('text-anchor','middle');t.setAttribute('y',y);t.setAttribute('font-size',size);
    t.textContent=text;tag.append(t);
    if(text.length*size*.57>124){t.setAttribute('textLength',124);t.setAttribute('lengthAdjust','spacingAndGlyphs')}
  }
  line(label,second?-68:-50,15);
  if(second)line(second,-51,13);
  el.append(tag);el.setAttribute('aria-label',[el.querySelector('title').textContent,label,second].join(' '));
}
function node(tag,text,cls){
  let el=document.createElement(tag);el.dir='auto';el.textContent=text;if(cls)el.className=cls;return el;
}
function relative(i,detail=dates(i)){
  const b=node('button','','relative');b.append(node('span',name(i)),node('small',detail));
  b.onclick=()=>select(i,true);return b;
}
function drawPanel(i,r){
  const p=people[i];
  panel.replaceChildren();
  const head=node('div',T.selected,'panelhead');head.style.textTransform='uppercase';
  let close=node('button','×','db-btn');close.id='close';close.setAttribute('aria-label',T.close);
  close.onclick=()=>reset(true);head.append(close);
  panel.append(head,node('h1',name(i)));
  let vital=node('div','','vital');
  if(p.partial)vital.append(node('p',T.more));
  if(p.hidden)vital.append(node('p',T.secure));
  if(p.born||p.place)vital.append(node('p',T.born+' '+[p.bornFull||p.born,p.place].filter(Boolean).join(' · ')));
  if(p.baptised)vital.append(node('p',T.baptised+' '+[p.baptised,p.font].filter(Boolean).join(' · ')));
  if(p.died)vital.append(node('p',T.died+' '+(p.diedFull||p.died)));
  if(p.buried)vital.append(node('p',(p.rite==='crem'?T.cremated:T.buried)+' '+p.buried));
  panel.append(vital);
  function section(title,list,cls,details){
    if(!list.length)return;
    panel.append(node('h2',title,cls));
    for(let p of list)panel.append(relative(p,details?.(p)));
  }
  // A foster or step link counts in its own family only.
  const plain=value=>value.split(', ').filter(key=>!LOOSE.test(key)).join(', ');
  const qualifier=c=>unique(fams.filter(f=>own(f,c)).map(f=>describe(plain(f.children[c]))).filter(Boolean)).join(', ');
  const info=c=>[qualifier(c),dates(c)].filter(Boolean).join(' · ');
  const linked=(f,c,p)=>[f.ties?.[c]||!near(f,c,p)?describe(mark(f,c,p)):qualifier(c),dates(c===i?p:c)].filter(Boolean).join(' · ');
  for(let f of fams.filter(f=>own(f,i))){
    const single=f.ties?.[i];
    section(T.parents+(f.children[i]&&!single?' · '+describe(f.children[i]):''),f.parents,'',single?p=>linked(f,i,p):undefined);
    if(!Object.keys(f.outside).length&&f.parents.length<2)panel.append(node('p',f.parents.length?T.one:T.none,'tiny'));
  }
  section(T.full,r.full,'full',info);
  section(T.half,r.half,'half',c=>[side(r,c),info(c)].filter(Boolean).join('\\n'));
  section(r.ps.length?T.possible:T.siblings,r.possible,'possible',info);
  if(r.possible.length)panel.append(node('p',T.incomplete,'tiny'));
  section(T.step,r.step,'step',info);
  section(T.bond,r.bonds,'',c=>[describe(r.bond[c]),dates(c)].filter(Boolean).join(' · '));
  for(let f of asParent(i)){
    const partners=f.parents.filter(p=>p!==i);
    const heading=node('h2',partners.length?word('spouse',partners[0]):Object.keys(f.outside).length?T.more:T.missing);
    if(i in f.numbers){
      const number=node('b',f.numbers[i]||'','orderTag');number.style.background=f.ink;heading.prepend(number);
    }
    panel.append(heading);
    for(let p of partners)panel.append(relative(p));
    panel.append(node('p',[f.wed?T.Married+' '+f.wed:f.kind==='Divorced'?'':T[f.kind],f.kind==='Divorced'?T.Divorced+' '+f.end:''].filter(Boolean).join(' · '),'familyline'));
    section(T.children,kids(f),'',c=>linked(f,c,i));
  }
  for(const [title,ids] of [[T.ancestors,r.above],[T.descendants,r.below]]){
    if(!ids.length)continue;
    let d=node('details','');d.append(node('summary',title+' · '+ids.length));
    for(let p of ids)d.append(relative(p));panel.append(d);
  }
  panel.append(node('h2',T.explore),node('p',T.help,'tiny'));
  panel.hidden=false;panel.scrollTop=0;
  stage.classList.add('reading');
  $('status').textContent=[name(i),T.ancestors+' '+r.above.length,T.descendants+' '+r.below.length,
    T.full+' '+r.full.length,T.half+' '+r.half.length].join('. ');
}
function setActive(i,focus){
  byId[active].setAttribute('tabindex','-1');active=i;
  byId[i].setAttribute('tabindex','0');
  if(focus)byId[i].focus({preventScroll:true});
}
function select(i,focus=false){
  selected=i;closeSearch();
  const r=relations(i),on=new Set([i,...r.above,...r.below,...r.care,...r.ward,...r.spouses,...r.full,...r.half,...r.step,...r.possible,...r.bonds]);
  if(r.step.length)for(let p of r.links)on.add(p);
  clearStyles();
  for(let [j,el] of byId.entries()){
    if(!on.has(j))el.classList.add('dim');
    else if(i===j){el.classList.add('selected');el.setAttribute('aria-pressed','true')}
    else {
      el.classList.add(['full','half','step','possible'].find(key=>r[key].includes(j))||'kin');
      annotate(el,j,i,r);
    }
  }
  for(let el of plate.querySelectorAll('[data-f]')){
    const f=fams[Number(el.dataset.f)];
    const live=f.kind==='Omitted'&&kids(f).some(c=>on.has(c))||own(f,i)||f.parents.includes(i)||kids(f).some(c=>on.has(c))&&f.parents.some(p=>on.has(p))||
          r.step.length&&f.parents.some(p=>r.links.includes(p))&&f.parents.some(p=>r.ps.includes(p));
    el.classList.add(live?'live':'dim');
    if(live)for(const e of el.querySelectorAll('[data-c],[data-p]')){
      if(!on.has(Number(e.dataset.c??e.dataset.p))&&!e.classList.contains('halo'))e.classList.add('dim');
    }
  }
  drawPanel(i,r);setActive(i,focus);center(i);
}
function clearStyles(){
  for(const tag of plate.querySelectorAll('.relation')){
    tag.parentNode.setAttribute('aria-label',tag.parentNode.querySelector('title').textContent);
    tag.remove();
  }
  for(const el of plate.querySelectorAll('.dim,.kin,.live,.full,.half,.step,.possible,.selected')){
    el.classList.remove('dim','kin','live','full','half','step','possible','selected');
  }
  for(let el of byId)el.setAttribute('aria-pressed','false');
}
function reset(focus=false){
  selected=null;clearStyles();panel.hidden=true;stage.classList.remove('reading');closeSearch();fit();
  $('status').textContent=T.all;
  if(focus)byId[active].focus({preventScroll:true});
}
const letters={'ł':'l','ø':'o','đ':'d','ð':'d','ı':'i','ß':'ss','œ':'oe','æ':'ae'};
const fold=s=>s.toLocaleLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[łøđðıßœæ]/g,c=>letters[c]);
function closeSearch(){matches.hidden=true;search.value=''}
function filter(showAll=false){
  const q=fold(search.value.trim());
  matches.replaceChildren();matches.hidden=!q&&showAll!==true;
  if(matches.hidden)return;
  for(let i=0;i<people.length;i++){
    if(fold(name(i)).includes(q)){
      const b=relative(i);matches.append(b);
    }
  }
  const count=matches.childElementCount;
  $('status').textContent=T.matches+' '+count;
  if(!count)matches.append(node('p',T.empty));
}
search.oninput=filter;
search.closest('.db-field').addEventListener('keydown',e=>{
  if(e.key==='Escape'){e.preventDefault();e.stopPropagation();closeSearch();search.blur();return}
  if(!['ArrowDown','ArrowUp','Enter'].includes(e.key))return;
  const list=[...matches.querySelectorAll('button')];if(!list.length)return;
  e.preventDefault();e.stopPropagation();
  if(e.key==='Enter'){(e.target===search?list[0]:e.target).click();return}
  let j=list.indexOf(e.target)+(e.key==='ArrowDown'?1:-1);
  (list[j]||search).focus();
});
document.addEventListener('focusin',e=>{if(!e.target.closest('.db-field'))matches.hidden=true});
document.addEventListener('pointerdown',e=>{if(!e.target.closest('.db-field'))matches.hidden=true});
search.onfocus=filter;
$('browseNames').onclick=()=>{search.focus();filter(true)};
$('in').onclick=()=>zoom(scale<.4?2:1.35);$('out').onclick=()=>zoom(1/1.35);
$('fit').onclick=()=>reset();$('print').onclick=()=>window.print();
window.addEventListener('keydown',e=>{
  if(e.metaKey||e.ctrlKey||e.altKey||e.target===search)return;
  if(e.key==='/'){e.preventDefault();search.focus();return}
  if(e.key==='Escape'||e.key==='0'){reset(true);return}
  if(['+','=','-','_'].includes(e.key)){zoom('+='.includes(e.key)?1.35:1/1.35);return}
  const el=e.target.closest('.person');
  if(el&&['Enter',' '].includes(e.key)){e.preventDefault();select(indexOf(el),true);return}
  if(!e.key.startsWith('Arrow'))return;
  if(!el&&e.target!==stage&&e.target!==document.body)return;
  e.preventDefault();
  const horiz=['ArrowLeft','ArrowRight'].includes(e.key),sign=['ArrowLeft','ArrowUp'].includes(e.key)?-1:1;
  if(el&&!e.shiftKey){
    const i=indexOf(el),[x,y]=coords[i];let next=i,best=Infinity;
    coords.forEach(([a,b],j)=>{
      const along=(horiz?a-x:b-y)*sign,cross=Math.abs(horiz?b-y:a-x);
      if(along>1&&along+cross*2<best){best=along+cross*2;next=j}
    });
    setActive(next,true);
    const [w,h]=area(),[a,b]=coords[next];
    if(a*scale+dx<68*scale||a*scale+dx>w-68*scale||b*scale+dy<44*scale||b*scale+dy>h-44*scale)center(next,false);
  }else{
    if(horiz)dx-=sign*80;else dy-=sign*80;paint();
  }
});
stage.addEventListener('wheel',e=>{
  e.preventDefault();const r=stage.getBoundingClientRect();
  zoom(Math.exp(-Math.max(-180,Math.min(180,e.deltaY*(e.deltaMode?18:1)))*.0025),e.clientX-r.left,e.clientY-r.top);
},{passive:false});
const pointers=new Map();
let moved=false,start;
function gesture(){
  const [a,b]=pointers.values();
  return b?[(a[0]+b[0])/2,(a[1]+b[1])/2,Math.hypot(a[0]-b[0],a[1]-b[1])]:[...a,0];
}
function point(e){return [e.clientX,e.clientY-stage.getBoundingClientRect().top]}
stage.onpointerdown=e=>{
  if(e.button!==0)return;
  if(!pointers.size){moved=false;start=point(e)}else moved=true;
  pointers.set(e.pointerId,point(e));
  e.target.setPointerCapture(e.pointerId);
};
stage.onpointermove=e=>{
  if(!pointers.has(e.pointerId))return;
  let [x,y,d]=gesture();pointers.set(e.pointerId,point(e));let [a,b,z]=gesture();
  if(Math.hypot(a-start[0],b-start[1])>5)moved=true;
  if(moved){dx+=a-x;dy+=b-y;zoom(d&&z?z/d:1,a,b)}
};
stage.onpointerup=stage.onpointercancel=e=>pointers.delete(e.pointerId);
stage.ondblclick=e=>{
  if(!e.target.closest('.person'))zoom(Math.max(1.6,.9/scale),...point(e));
};
stage.onclick=e=>{
  if(moved&&e.detail)return;
  const el=e.target.closest('.person');if(el)select(indexOf(el),true);
};
const overview=$('overview'),mini=$('mini'),frame=$('window');
let drawn=false;
function mapView(w,h){
  overview.hidden=22*base>=7;
  $('dock').hidden=overview.hidden||innerWidth>750;
  if(overview.hidden)return;
  overview.style.right=(stage.clientWidth-w+12)+'px';
  overview.style.bottom=(stage.clientHeight-h+12)+'px';
  $('dock').style.bottom=(stage.clientHeight-h)+'px';
  $('magnification').textContent=Math.round(scale*100)+'%';
  if(!drawn){
    const mw=innerWidth<=750?w*.53:Math.min(302,Math.max(112,Math.sqrt(W/H)*183));
    const mh=innerWidth<=750?78:Math.min(164,Math.max(78,mw*H/W));
    mini.width=mw*3;mini.height=mh*3;
    overview.style.width=Math.min(mw,w*.54)+'px';overview.style.height=mh+'px';
    const ctx=mini.getContext('2d'),a=mini.width/W,b=mini.height/H;
    ctx.strokeStyle='#a5afa1';ctx.lineWidth=1.5;
    for(const el of plate.querySelectorAll('.wire')){
      const path=new Path2D(el.getAttribute('d')),scaled=new Path2D();
      scaled.addPath(path,new DOMMatrix([a,0,0,b,0,0]));ctx.stroke(scaled);
    }
    ctx.fillStyle='#234d41';
    for(let [x,y] of coords)ctx.fillRect((x-55)*a,(y-29)*b,Math.max(3,110*a),Math.max(3,58*b));
    drawn=true;
  }
  if(innerWidth<=750){
    overview.style.height=(panel.hidden?78:50)+'px';
    overview.style.bottom=(stage.clientHeight-h+(panel.hidden?12:8))+'px';
  }
  const mw=overview.clientWidth,mh=overview.clientHeight;
  const fw=Math.min(mw,Math.max(9,w*mw/(scale*W))),fh=Math.min(mh,Math.max(9,h*mh/(scale*H)));
  const fx=Math.max(0,Math.min(mw-fw,(w/2-dx)*mw/(scale*W)-fw/2));
  const fy=Math.max(0,Math.min(mh-fh,(h/2-dy)*mh/(scale*H)-fh/2));
  Object.assign(frame.style,{width:fw+'px',height:fh+'px',left:fx+'px',top:fy+'px'});
}
function navigate(e){
  const [w,h]=area(),b=mini.getBoundingClientRect();
  if(scale<=base)scale=Math.max(base,.85);
  dx=w/2-W*scale*(e.clientX-b.left)/b.width;
  dy=h/2-H*scale*(e.clientY-b.top)/b.height;paint();
}
overview.onpointerdown=e=>{overview.setPointerCapture(e.pointerId);navigate(e)};
overview.onpointermove=e=>{if(overview.hasPointerCapture(e.pointerId))navigate(e)};
function openTree(){
  drawn=false;fit();
  if(data.focus!==null)select(data.focus);
  else if(base*22<7){
    const [x,y,diameter]=data.start;
    scale=Math.min(Math.max(.78,Math.min(.93,stage.clientWidth/1480)),
                   Math.max(.58,(stage.clientWidth-18)/(diameter+164)));
    // Prefer a small shift or zoom over cutting through a name at the edge.
    const w=stage.clientWidth,h=stage.clientHeight,s=scale;
    const boxes=[];
    for(const [i,[a,b]] of coords.entries()){
      if(Math.abs(x-a)*s>w||Math.abs(y-b)*s>h*1.5)continue;
      const spans=[...byId[i].querySelectorAll('text')].map(t=>t.getBBox().width);
      boxes.push([a,b,Math.max(...spans)/2+5]);
    }
    for(const mark of plate.querySelectorAll('.union')){
      const {e:a,f:b}=mark.transform.baseVal.getItem(0).matrix;
      if(Math.abs(x-a)*s<w&&Math.abs(y-b)*s<h*1.5)boxes.push([a,b,24]);
    }
    let low=Infinity;
    for(let n=-10;n<=5;n++){
      const z=s*(1+n*.022),y0=Math.min(0,h*.16-y*z);
      for(let d=-36;d<=36;d++){
        const shift=d*w*.004;
        if((diameter/2+68)*z+Math.abs(shift)>w/2&&diameter*z<w)continue;
        let cost=Math.abs(n)*.13+Math.abs(d)*.023;
        const x0=w/2-x*z+shift;
        for(const [a,b,half] of boxes){
          const u=a*z+x0,v=b*z+y0;
          if(v< -44*z||v>h+44*z||u< -65*z||u>w+65*z)continue;
          cost+=Math.max(0,half-Math.abs(Math.min(u,w-u))/z)/(v<h*.47?5:10);
          cost+=Math.max(0,38-Math.abs(h-v)/z)/12;
        }
        if(cost<low){low=cost;scale=z;dx=x0;dy=y0}
      }
    }
    if(!isFinite(low)){dx=w/2-x*scale;dy=h*.16-y*scale}
    paint();
  }
}
window.addEventListener('resize',()=>{
  drawn=false;
  if(selected!==null){fit();center(selected)}
  else if(scale===base)fit();
  else openTree();
});
openTree();

"""


MADE_HERE = '<meta name="generator" content="family_tree.py">'
PAPERS = {'A4':(210,297),'A3':(297,420),'A2':(420,594),'A1':(594,841),'A0':(841,1189)}


def document(people, unions, title, focus, paper=None, report=None, show=False):
    global T
    if any(NOT_KIN.search(a) for u in unions for a in u.children.values()):
        T = {**T, **TIES[LANG]}
    body, w, h, start = poster(people, unions, title, report, show)
    full = [{} if p.hidden or p.living else {key: text for key, text in (('bornFull', full_date(p.born)), ('diedFull', full_date(p.died))) if text} for p in people]
    church = {'baptised': date_label, 'font': str, 'buried': date_label, 'rite': str}
    model = {'people': [{k: church.get(k, lambda v:v)(v) for k,v in dict(vars(p),born=date_label(p.born),died=date_label(p.died)).items() if k!='living' and (v or k not in church)} | more
                        if not p.hidden else {'hidden':True,'partial':p.partial} for p, more in zip(people, full)],
             'families': [{k: v for k,v in dict(vars(u),wed=date_label(u.wed),end=date_label(u.end)).items() if k!='ties' or v} for u in unions],
             'focus':focus, 'start':start, 'ui':T}
    bar = re.sub(r'\{\{(\w+)\}\}', lambda m:esc(T[m[1]]), BAR)
    data = json.dumps(model, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    density = max(3.78, max(w, h)/4500)
    sheet = (w/density,h/density)
    if paper:
        short,long = PAPERS[paper]
        sheet = (long,short) if w>=h else (short,long)
    size = f'{sheet[0]:.2f}mm {sheet[1]:.2f}mm'
    if report is not None:
        fit = min(sheet[0]/w,sheet[1]/h)
        report['size'] = f'{w*fit/10:.1f} × {h*fit/10:.1f} cm'
        report['sheet'], report['plate'] = sheet, (w,h)
    badge = f'<div id="living">{esc(T["living"])}</div>' if show else ''
    count = f"{T['people']} {len(people)} · {T['unions']} {len(unions)}"
    return f"""<!doctype html>
<html lang="{LANG}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
{MADE_HERE}
<title>{esc(title)}</title>
<style>{STYLE}
@page{{size:{size};margin:0}}
</style>
<noscript><style>header{{display:none}}main,#stage{{overflow:auto;height:auto;touch-action:auto}}#plate{{touch-action:auto}}#plate{{position:static;width:max(100%,{w}px)}}</style></noscript>
</head><body>{bar.replace('@@TITLE@@',esc(title))}
<div id="status" class="sr" role="status"></div><main><div id="stage" tabindex="0" aria-label="{esc(T['instructions'])}">
<svg xmlns="http://www.w3.org/2000/svg" id="plate" viewBox="0 0 {w} {h}" role="group" aria-label="{esc(title)}">{body}</svg>
</div>{badge}<div id="dock" hidden>{esc(T['map'])}<span id="magnification"></span></div><div id="overview" hidden><canvas id="mini" aria-label="{esc(T['map'])}"></canvas><div id="window"></div></div><div id="intro" hidden><strong>{esc(title)}</strong><small>{count}</small></div>
<div id="browse" hidden><button class="db-btn db-btn--primary" id="browseNames">{esc(T['browse'])}</button>
<small>{esc(T['tip'])}</small></div>
<aside id="panel" aria-label="{esc(T['panel'])}" hidden></aside></main>
<script>const data={data};
{SCRIPT}</script></body></html>"""


def output_problem(source, target, mark=MADE_HERE, endings=('.html', '.htm')):
    """Say in one sentence what is wrong with the two paths, or return None. `mark` stands in each page of this tool."""
    if source.is_dir():
        return f'this is a folder: {source}. Name a GEDCOM file'
    if not source.exists():
        return f'file not found: {source}'
    if target == source or target.exists() and target.samefile(source):
        return 'the GEDCOM file and the output page must be different files.'
    if target.is_dir():
        return f"the output path is a folder: {target}. Name an HTML file, such as {target / 'tree.html'}"
    if target.suffix.lower() not in endings:
        name = target.with_suffix('.html').name if target.suffix[1:].isalnum() else target.name+'.html'
        ending = ' or '.join(e for e in endings if e!='.htm')
        return f'the output file must end in {ending}: {target}. Use a name such as {name}'
    if target.exists():
        with target.open('rb') as page:
            start = page.read(1000)
        if start and mark.encode() not in start:
            return f'another program made the existing page {target}. Use --output with another name, or move that file'
    return None


def earlier_copies(target):
    """Return a note if a PDF or PNG of an earlier drawing lies beside a page that exists, or ''. A PDF of another program is no copy."""
    pdf, png = (target.with_suffix(ending) for ending in ('.pdf', '.png'))
    if not target.exists():
        return ''
    try:
        data = pdf.read_bytes() if pdf.is_file() else None
    except OSError:
        return ''
    # build_pdf.py knows its own files by the same words.
    if data and not (b'Skia/PDF' in data and re.search(rb'/Creator\s*\((?:[^()\\]|\\.|\([^()]*\)){0,300}?Headless|/Creator\s*\(Chromium\)', data)):
        return ''
    found = [path.name for path, there in ((pdf, data is not None), (png, png.is_file())) if there]
    if not found:
        return ''
    page, sheet, image = (shlex.quote(path.name) for path in (target, pdf, png))
    steps = [f'python3 scripts/build_pdf.py --html {page}'] if target.suffix.lower()!='.svg' else []
    if steps and len(found)+(data is None)>1:
        steps.append(f'sips -s format png -Z 3000 {sheet} --out {image}')
    return (f"Note: {' and '.join(found)} may show the earlier drawing. Make {'them' if len(found)>1 else 'it'} again from {target.name}"
            + (f": {' && '.join(steps)}" if steps else '') + '.')


def write_page(target, text):
    """Write a page in one step, so a stopped run leaves the page before it whole. Name the PDF and the image of an earlier page."""
    old = earlier_copies(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    # A disk can count a name in bytes, and a letter can take four of them.
    part = target.with_name(f'.{secrets.token_hex(8)}-{target.name}'.encode('utf-8', 'ignore')[:200].decode('utf-8', 'ignore'))
    with part.open('xb') as page:  # 'x' opens no file or link that is already there.
        try:
            page.write(text.encode('utf-8', 'replace'))
            page.close()
            os.replace(part, target)
        except BaseException:
            page.close()
            part.unlink(missing_ok=True)
            raise
    if old:
        print(old, file=sys.stderr)


def main(argv=None):
    global LANG, T
    if hasattr(sys.stdout, 'reconfigure') and sys.stdout.errors == 'strict':
        sys.stdout.reconfigure(errors='backslashreplace')
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('gedcom', type=Path, help='input GEDCOM file')
    parser.add_argument('-o', '--output', type=Path, required=True, help='output page, ending in .html')
    parser.add_argument('--focus', '--person', metavar='@ID@', help='open the page at this person')
    parser.add_argument('--generations', type=int, metavar='N', help='with --focus, keep N generations up and down, with partners and siblings')
    parser.add_argument('--title', help='title of the tree (default: the surname, or the part of a double surname, that most people share who are not hidden)')
    parser.add_argument('--show-living', action='store_true',
                        help='show people who may be living, and say so on the page. Records with RESN confidential or privacy stay hidden')
    parser.add_argument('--paper', choices=PAPERS, type=str.upper, help='print size (default: a sheet that fits the tree)')
    parser.add_argument('--lang', choices=LANGUAGES, default='en', help='language of the page (default: en)')
    args = parser.parse_args(argv)
    LANG, T = args.lang, LANGUAGES[args.lang]
    if args.generations is not None and (args.generations<0 or not args.focus):
        parser.error('use --generations with --focus @ID@ and a number that is not negative')
    source, target = args.gedcom.expanduser().resolve(), args.output.expanduser().resolve()
    try:
        problem = output_problem(source, target)
        if not problem:
            print(draw(source, target, args))
    except OSError as exc:
        problem = f'cannot read or write {exc.filename}: {exc.strerror}'
    except ValueError as exc:
        problem = str(exc)
    if problem:
        print(f'Error: {problem}', file=sys.stderr)
        return 2
    return 0


NAME, DATES, LEAST = 22, 14.5, 5.5  # Size of a name and of the years on the card, and the smallest letters in points that ancestor_fan.py prints.


def paper_note(report, paper):
    """Return a note if the names or the years are too small on the paper, or if a sheet that fits the tree is larger than A0. Else ''."""
    def points(sheet, letters):
        return min(sheet[0]/w, sheet[1]/h)*letters/25.4*72
    w, h = report['plate']
    smallest = DATES if report['dates'] else NAME
    part = 'draw a part of the tree with --person @ID@ and a small number for --generations'
    if paper:
        what, size = next(((what, size) for what, letters in (('names', NAME), ('years', smallest)) if (size := points(report['sheet'], letters))<LEAST), ('', 0))
        larger = [name for name, short in PAPERS.items() if points(short[::-1] if w>=h else short, smallest)>=LEAST]
        advice = f'Use --paper {larger[0]}, or {part}.' if larger else part[0].upper()+part[1:]+'.'
        return f'on {paper} the {what} are only {size:.1f} pt high, too small to read. {advice}' if what else ''
    short, long = sorted(report['sheet'])
    if short<=PAPERS['A0'][0] and long<=PAPERS['A0'][1]:
        return ''
    return f"the sheet of {report['size']} is larger than A0, so most printers cannot print it. On a screen it works. For paper, {part}."


# These words join the parts of a surname, and many families share them.
JOINERS = set('de da do dos das del della delle di du des la las los le lo van von vom der den ten ter zu zur af av y e i и і та'.split())


def shared_surname(people, unions):
    """Return the surname, or the part of a double surname, that most visible people share. In a tie, the part in more generations counts, then the most frequent whole surname."""
    whole = Counter(p.surname for p in people if p.surname)
    if not whole:
        return ''
    usual = whole.most_common(1)[0][0]
    spelled, parts, single = defaultdict(Counter), {}, set()
    for surname, count in whole.items():
        words = [w for word in re.split(r'[\s/-]+', surname) if (w := word.strip('.,;:()[]"')) and w[0].isalpha()]
        # Lo, Van and Ten are also whole surnames.
        words = [w for w in words if w.casefold() not in JOINERS] or words
        parts[surname] = list(dict.fromkeys(plain(w).translate(BARE) for w in words))
        if len(words)==1:
            single.add(surname)
        for w in words:
            spelled[plain(w).translate(BARE)][w] += count
    if all(len(words)<2 for words in parts.values()):
        return usual
    counts = Counter()
    for surname, count in whole.items():
        counts.update(dict.fromkeys(parts[surname], count))
    most = max(counts.values())
    best = [w for w, count in counts.items() if count==most]
    if len(best)>1:
        ranks = generation_ranks(people, unions)
        found = {w: set() for w in best}
        for p, rank in zip(people, ranks):
            for w in found.keys() & parts.get(p.surname, ()):
                found[w].add(rank)
        # Generations of two groups without a link cannot be compared. The larger group counts.
        spread = {w: max(Counter(group for group, _ in found[w]).values()) for w in best}
        widest = max(spread.values())
        best = [w for w in best if spread[w]==widest]
    if len(best)>1:
        return usual
    # Somebody with the surname von Berg keeps the word before Berg.
    alone = Counter({surname: count for surname, count in whole.items() if surname in single and parts[surname]==best})
    return (alone or spelled[best[0]]).most_common(1)[0][0]


def generation_ranks(people, unions):
    """Return for each person a group of relatives and a generation in it. Partners share a generation."""
    homes = defaultdict(list)
    for u in unions:
        for members, other, step in ((u.parents, u.children, 1), (u.children, u.parents, -1)):
            for i in members:
                homes[i].append((members, 0))
                homes[i].append((other, step))
    ranks = [None]*len(people)
    for first in range(len(people)):
        if ranks[first] is None:
            ranks[first] = first, 0
            waiting, seen = deque([first]), set()
            while waiting:
                i = waiting.popleft()
                for members, step in homes[i]:
                    if id(members) in seen:
                        continue
                    seen.add(id(members))
                    for other in members:
                        if ranks[other] is None:
                            ranks[other] = first, ranks[i][1]+step
                            waiting.append(other)
    return ranks


def draw(source, target, args):
    """Write the page and return the summary line."""
    report, records, omitted_links, disproven, loops, undated, lines = {}, {}, [], [], [], [], []
    people, unions, ids = load(source, args.show_living, args.generations is not None, omitted_links, records, disproven, loops, undated, lines)
    line_of = dict(zip(map(id, people), lines))
    named = [f'{ref} in {k}' for ref,k in loops if not people[ids[ref]].hidden]
    undated = [(line, people[ids[ref]]) for line,ref in undated]
    focus = ids[find_person(ids, args.focus, (ref for ref,i in ids.items() if not people[i].hidden))] if args.focus else None
    original, everyone = len(people), people
    link_count = sum(len(u.parents)+len(u.children) for u in unions)
    if args.generations is not None:
        people, unions, focus = subset(people,unions,focus,args.generations)
        if len(people)>5000:
            raise ValueError('this part holds more than 5,000 people. Choose a smaller --generations value or another --focus @ID@.')
    if len(people)<original:
        missing = link_count-sum(len(u.parents)+len(u.children) for u in unions)
        omitted_links.append(f'{original-len(people)} people and {missing} links outside the selected generations')
    kept = set(map(id, people))
    title_note(args.title, records, args.show_living, {ref for ref,i in ids.items() if id(everyone[i]) in kept})
    surname = '' if args.title else shared_surname(people, unions)
    title = args.title or (T['template'].format(name=surname) if surname else T['title'])
    result = document(people, unions, title, focus, args.paper, report, args.show_living)
    write_page(target, result)
    report['dates'] = any(p.dates for p in people)
    if note := paper_note(report, args.paper):
        print(f'Note: {note}', file=sys.stderr)
    if note := undated_note([line for line, p in undated if id(p) in kept], sum(p.hidden for p in people)):
        print(note, file=sys.stderr)
    skipped = ['left out '+', '.join(omitted_links)] if omitted_links else []
    if disproven:
        skipped.append(f"{len(disproven)} disproven {'link' if len(disproven)==1 else 'links'} left out")
    if loops:
        skipped.append(f"{len(loops)} foster, adoptive or step {'link' if len(loops)==1 else 'links'} left out because "
                       f"{'it makes' if len(loops)==1 else 'they make'} a loop"
                       + (': '+', '.join(named[:6]) if named else '') + (f' and {len(named)-6} more' if len(named)>6 else ''))
    shown = 'living people shown, ' if args.show_living else ''
    apart = ''
    if others := sorted(min(line_of[id(people[i])] for i in found) for found in report['groups'][1:]):
        apart = (f"{len(others)+1} family groups without a link, see {'line' if len(others)==1 else 'lines'} "
                 + ', '.join(map(str, others[:6])) + (f' and {len(others)-6} more' if len(others)>6 else '') + ', ')
    crossed = report['crossings']
    return (f"{len(people)} {'people' if len(people)!=1 else 'person'}, {len(unions)} "
            f"{'unions' if len(unions)!=1 else 'union'}, {sum(p.hidden for p in people)} hidden, {shown}{apart}"
            f"{f'{crossed} crossing'+'s'*(crossed>1)+', ' if crossed else ''}{args.paper or report['size']}, {', '.join(skipped) or 'nothing left out'}.")


if __name__ == '__main__':
    sys.exit(main())
