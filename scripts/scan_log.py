#!/usr/bin/env python3
"""Save one observation per image or resume a scan review from a private case.

A stop point (--stop-after with --then) stays in the log and speaks up when the search reaches it. Before that, each
save prints how many images are left. A save with --then done marks its step as done, so nobody takes it twice, and later
saves say nothing more about it. --unit with --then done alone is enough for that. --resume names a step that still waits, and its need for approval.
Years read on images (--year) let --find-year estimate where another year starts. --year unknown withdraws a year.
A save names skipped images and pages (13v), a --next far ahead, years that run backward or leap ahead, a unit label close to an
earlier one, an earlier read of the same book, a year far outside the years in the unit label, a read image that changes status, a page that is open
under another spelling (14v, f. 14V), a read image that --next names again and a year on an image label that is no plain number, which --find-year cannot use.
A contact sheet or a double page logged as 001-012 or 008-009 counts as 12 or 2 images, up to 50.
--resume with --find-image shows the last entry of one image. --resume with --list-notes prints all notes, one per line. Equal
notes on consecutive images share a line, and a note says when a later entry for its image has another one. A year stands between
status and note. --open keeps only the last note of each image that was opened and is not fully read.
If --next names an end, such as 'end of book', a save names the images still open and, before the stop point, the agreed step.
--resume and --list-units then say that the book ended. --next 'search finished' ends a search that found its answer, and the save does not ask for the agreed step.
An image logged as triaged with --year was opened only for its date. --resume lists it under 'dated_only' and not as open, unless it lies in --range.
Images that were only triaged before the stop point was set do not count toward it.
If online-changes.md in the case has planned rows, the end of a search or book and the stop point say so.
A save without --next goes on to the next number, or the next double page, if the last entry named this image and no image
between them lacks an entry, if the only other entry is the image beside this one, or if it is the first.
It also does so after a pause in words, such as 'stop for today'. An open image that is opened again returns to the image that was due.
Else it asks for --next.
--list-units also names the next image of the five units with the newest entries, newest first. Units with a finished step come last.
Its field 'skipped' counts the images that the log passed over. With --list-notes and --since it prints the new notes of all units."""
from __future__ import annotations

import argparse
import codecs
import difflib
import json
import os
import re
import shlex
import sys
import unicodedata
from bisect import bisect_left
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator
from datetime import datetime, timezone
from functools import lru_cache
from itertools import filterfalse, islice, takewhile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
LEAP = 30  # So many years between two near images are more often a typo than a sparse book.
FAR = 10  # A --next further away than this leaves images out, or returns from a detour.
LABEL_YEAR = re.compile(
    r"(?<!\d)(?<!\d[/.-])(1[5-9]\d\d|20[0-2]\d|2030)(?:(s|er|-?х|-?те|-?тих)(?!\w)|\s?[-–—/]\s?(1[5-9]\d\d|20[0-2]\d|2030|\d\d)(?!\d))?(?!\d)(?![/.-]\d)")
# A number after one of these words names a volume, a file or the date of a copy.
LABEL_NUMBER = re.compile(
    r"(?<!\w)(?:vol|volume|book|tom|t|nr|no|number|№|n°|sygn|sig|signatur|fond|fonds|f|фонд|ф|op|opis|оп|опис|опись|d|delo|д|дело|справа|спр|akc|band|bd|kniha|ks|"
    r"rep|item|roll|reel|box|file|film|microfilm|mikrofilm|fhl|dgs|inv|kart|carton|karton|(?:micro|mikro)?(?:filmed|filmowan\w{1,2})|scan|scanned|digiti[sz]ed|"
    r"photo|photographed|copied|copy|downloaded|accessed)[.:#]?\s?$", re.I)
LABEL_SINCE = re.compile(r"(?<!\w)(?:from|since|after|od|po|ab|seit|nach|von|с|з|від|от|после|після)\s$", re.I)
LABEL_UNTIL = re.compile(r"(?<!\w)(?:to|until|till|before|do|przed|bis|vor|до|по|перед)\s$", re.I)
LABEL_ABOUT = re.compile(r"(?<!\w)(?:ca|c|circa|about|around|około|ok|um|etwa|около|ок|близько)\.?\s$", re.I)
GROUP = re.compile(r"([0-9]{1,18})\s?[-–—]\s?([0-9]{1,18})")
LARGEST_GROUP = 50
# A leaf with its side, such as 14v or f. 14 recto. A leaf without a side can mean both pages, so it does not count.
SIDE = re.compile(r"(?:[^\W\d_]{1,6}\.?\s?)?([0-9]{1,9})\s?(?:(r|recto)|v|verso|об|зв)\.?", re.I)
LEAF_WORDS = {"f", "fl", "fls", "fol", "fols", "folio", "folios", "fólio", "fólios", "folha", "folhas", "л", "лист", "арк", "аркуш", "k", "karta", "bl", "blatt"}
# The first folio in a note: 'f. 4', 'fl. 38v', 'f. 3v-4r', or '4v' at its start.
FOLIO = (r"(?<!\w)(?:(?:ff|fo|" + "|".join(sorted(LEAF_WORDS, key=len, reverse=True)) + r")\.?\s?|^\W{0,3}(?=[0-9]{1,5}\s?(?:recto|verso|об|зв|r|v)(?!\w)))([0-9]{1,5}(?:\s?(?:recto|verso|об|зв|r|v)(?!\w))?)(?![\w/])"
         r"(?:\s?[-–/&]\s?((?:(?:ff|fo|" + "|".join(sorted(LEAF_WORDS, key=len, reverse=True)) + r")\.?\s?)?[0-9]{1,5}(?:\s?(?:recto|verso|об|зв|r|v)(?!\w))?)(?!\w))?")
# Steps that need the approval of the user.
APPROVAL = re.compile(r"(?:please\s)?(?:send|submit|mail|e-?mail|post|pay|buy|order|purchase|upload|publish|share|contact(?!\s+sheets?(?!\w))|message|"
                      r"write\sto|call|(?:tele)?phone|apply\s(?:for|to)|"
                      r"request\s(?:the|an?|my|our|this|these|access|permission|(?:\w{1,20}\s)?(?:cop(?:y|ies)|scans?|records?|certificates?|extracts?))(?!\s?:))(?![\w‐‑-])", re.I)
REQUEST = re.compile(r"(?:please\s)?request\s(?!(?:lists?|logs?|letters?|forms?|templates?|status|files?|folders?|drafts?)(?!\w)(?!\sfrom\s))", re.I)
# A question to a person or an office, such as 'Ask the cousin for the photo'.
ASKING = re.compile(r"(?:please\s)?(?:ask|ring|visit|invite|remind|text|tell)(?!\w)(?!\s(?:the\s)?user(?!\w))", re.I)
# A change in a tree on a website, such as 'Update Ancestry with the baptism' or 'Correct the name on WikiTree'.
TREE_SITE = (r"(?:(?:the|my|our|your|their)\s)?(?:ancestry|family\s?search|my\s?heritage|wiki\s?tree|geni|geneanet|find\s?a\s?grave|find\s?my\s?past|online\s(?:family\s)?tree|(?:public|shared)\stree)(?!\w)")
LOCAL_PLACE = r"(?:log|notes?|files?|folder|tracker|report|csv|disk|draft|vault|gedcom)"
TREE_CHANGE = re.compile(
    r"(?:please\s)?(?:(?:update|edit|change|correct|fix)\s" + TREE_SITE +
    # 'to Ancestry' is always the goal. 'on Ancestry' behind 'to the scan log' only says where the find came from.
    r"|(?:update|edit|change|correct|fix|add|attach|enter|merge|save|link|(?P<out>delete|remove)|put)\s(?:"
    r"(?:(?!" + LOCAL_PLACE + r"\swith\s)\w{1,40}\W{1,3}){1,16}(?:onto|(?(out)from|to))\s" + TREE_SITE +
    r"|(?:(?!" + LOCAL_PLACE + r"\swith\s|(?:to|in|into|on)\s(?:(?:the|an?|my|our|your|this)\s)?(?:(?:scan|search|research|case|person|source|evidence|task|open|new|local|private|family|obsidian)[\s-]){0,2}" + LOCAL_PLACE +
    r"(?!\w))\w{1,40}\W{1,3}){1,16}(?:in|into|on)\s" + TREE_SITE + r"))", re.I)
# Any other step that names such a site asks too, unless it starts with a word of plain reading or with the name of the source. The verbs above have the finer rule.
ON_TREE_SITE = re.compile(r"(?<![\w./-])" + TREE_SITE + r"(?!\s(?:of|chart|report)(?!\w))", re.I)
PLAIN_START = re.compile(
    r"(?:please\s)?(?:search|read|look|open|check|find|compare|view|browse|review|continue|go\s(?:on|back)|download|note|draft|(?:ask|tell)\s(?:the\s)?user|"
    r"update|edit|change|correct|fix|add|attach|enter|merge|save|link|delete|remove|put|"
    r"[0-9]+|films?|images?|pages?|frames?|books?|volumes?|records?|index|" + TREE_SITE + r"|"
    r"(?:po)?szukaj|znajdź|sprawdź|(?:prze)?czytaj|otwórz|zobacz|porównaj|искать|найти|проверить|(?:про)?читать|открыть|(?:по)?смотреть|сравнить|"
    r"(?:по)?шукати|знайти|перевірити|(?:про)?читати|відкрити|переглянути|порівняти|such(?:e|en)?|finden?|prüfen?|lies|lesen|öffnen?|vergleichen?)(?!\w)", re.I)
# More starts that only read. Behind them each later part must start with a reading word too: 'Go to Ancestry and set her father' asks.
# 'Prepare the rows for Ancestry' stays on this computer, 'Prepare the rows on Ancestry' does not. A trial or an account can cost money.
READING_START = (
    r"(?:please\s)?(?:locate|transcribe|translate|see|examine|inspect|consult|list|show\s(?:me|the\suser|(?:it|them)\sto\sthe\suser(?!\w)|(?:the|all|my)\s(?![^,;]{0,200}\sto\s(?!the\suser(?!\w))))|"
    r"(?:prepare|plan)(?![^,;]{0,200}\s(?:on|in|at|to|with)\s" + TREE_SITE + r")|"
    r"(?:use|try|switch\sto|go\sto|return\sto|usar|utilizar|utiliser|usare)(?![^,;]{0,80}\s(?:trials?|subscriptions?|memberships?|accounts?|credits?|payments?|checkout|messag\w{1,4}|inbox|conta|cuenta|compte|assinatura|suscripción|abonnement|abbonamento|créditos?|crédits?|crediti)(?!\w))|"
    r"procur(?:ar|a|e)|pesquis(?:ar|a|e)|busc(?:ar|a)|busque|ver|veja|ler|leia|abr(?:ir|e|a)|verific(?:ar|a)|verifique|consult(?:ar|a|e)|compar(?:ar|a|e)|conferir|encontr(?:ar|e)|localiz(?:ar|a)|localize|"
    r"continu(?:ar|a|e)|olhar|folhear|examin(?:ar|e)|percorrer|transcrev(?:er|e|a)|traduzir|anotar|anote|baixar|descarregar|mostrar|listar|ir\s(?:a|ao|à|para)|"
    r"leer|lee|lea|mir(?:ar|a)|revis(?:ar|a)|comprobar|comprueba|encuentra|seguir|hojear|transcrib(?:ir|e|a)|traducir|descargar|"
    r"(?:re)?cherch(?:er|e|ez)|(?:re)?lire|lis|lisez|voir|vois|voyez|ouvr(?:ir|e|ez)|vérifi(?:er|e|ez)|consult(?:er|ez)|compar(?:er|ez)|trouv(?:er|e|ez)|regard(?:er|e|ez)|parcour(?:ir|s|ez)|continu(?:er|ez)|examin(?:er|ez)|"
    r"transcri(?:re|s|vez)|traduire|not(?:er|ez)|localis(?:er|e|ez)|feuilleter|"
    r"cerc(?:are|a)|(?:ri)?legg(?:ere|i)|vedere|vedi|guardare|apr(?:ire|i)|controll(?:are|a)|verificare|consultare|confront(?:are|a)|trov(?:are|a)|sfogli(?:are|a)|continuare|esamin(?:are|a)|trascriv(?:ere|i)|tradurre|annot(?:are|a)|scaric(?:are|a)|"
    r"(?:po)?szukać|odszukaj|znaleźć|sprawdzić|(?:prze)?czytać|otworzyć|zobaczyć|porównać|przejrzyj|przejrzeć|obejrzyj|obejrzeć|"
    r"(?:по)?ищи|поискать|найди|проверь|(?:про)?читай|открой|(?:по|про)смотри|просмотреть|сравни|(?:по)?шукай|знайди|перевір|(?:про)?читай|відкрий|переглянь|подивитися|подивись|порівняй|"
    r"durchsuchen?|ansehen|schau|sieh)(?!\w)")
INVITE = re.compile(r"(?:please\s)?invite\s", re.I)
# One rule finds a change behind a start that only reads, as in 'Open image 9 in Ancestry and attach it': the words below.
# The words of other languages than English count in each place of the step, because few of them have a second meaning.
# An entry with (..) also stands for each ending between the bars.
CHANGE_WORDS = """
pt anex(ar|e|a|á|em) adicion(ar|e|a|á) acrescent(ar|e|a|á) carreg(ar|ue|a|á) atualiz(ar|e|a|á) actualiz(ar|e|a|á) corri(gir|ja|ge|gi) alter(ar|e|á) mud(ar|e|á) modifi(car|que|cá) apag(ar|ue|a|á) elimin(ar|e|a|á) remov(er|ê|a|e) exclu(ir|a|í)
   cri(ar|e|a|á) edit(ar|e|a|á) public(ar|á) junt(ar|e|á) associ(ar|e|á) vincul(ar|e|a|á) ligar fundir mescl(ar|e|a|á) substitu(ir|a|í) inser(ir|i) insira insere coloc(ar|ue|a|á) ponha sincroniz(ar|e|a|á) import(ar|á) submet(er|a|ê) preench(er|a|ê)
es adjunt(ar|e|a) añad(ir|e|a) agreg(ar|ue|a) sub(ir|e|a) carg(ar|ue) correg(ir) corri(ge|ja) cambi(ar|e|a) modific(ar) borr(ar|e|a) quit(ar|a) cre(ar|a) enlazar fusion(ar|e|a) combin(ar|a) unir reemplaz(ar|a) sustitu(ir|ye) introduc(ir|e) poner pon ponga rellen(ar|a)
fr ajout(er|e|ez) join(dre|gnez) attach(er|ez) rattach(er|e|ez) télévers(er|e|ez) charg(er|ez) publi(er|e|ez) corrig(er|e|ez) modifi(er|e|ez) mett(re|ez) mets chang(er|ez) supprim(er|e|ez) effac(er|e|ez) cré(er|e|ez) édit(er|ez) fusionn(er|e|ez) li(er|ez) reli(er|ez) associ(er|ez)
   insér(er|ez) remplac(er|ez) saisi(r|s|ssez) soumettre retir(er|ez) enlev(er|ez) dépos(er|ez) synchronis(er|ez)
it aggiung(ere|i) alleg(are|a) caricare pubblicare corregg(ere|i) modificare aggiorn(are|a) cambi(are|a) elimin(are|a) cancell(are|a) rimuov(ere|i) cre(are|a) un(ire|isci) collegare associare sincronizz(are|a) sostitu(ire|isci) inser(ire|isci) importare mettere metti
de hochladen hochzuladen anhängen anzuhängen hänge hinzu hinzufügen hinzuzufügen füge ergänz(en|e) eintragen einzutragen trage korrigier(en|e) änder(n|e) bearbeite(n|) aktualisier(en|e) lösch(en|e) entfern(en|e) verknüpf(en|e) verbinde(n|) zusammenführen zusammenzuführen führe
   anlegen anzulegen lege erstell(en|e) ersetz(en|e) umbenennen veröffentlich(en|e) importier(en|e) synchronisier(en|e) übertrag(en|e) einfügen einzufügen
pl doda(j|ć|wać|jcie) dołącz(|yć|ać) załącz(|yć) podepnij podpiąć przypnij wgra(j|ć) wrzu(ć|cić) załadu(j|ować) popraw(|ić|iać) zmie(ń|nić|niać) edyt(uj|ować) zaktualiz(uj|ować) aktualiz(uj|ować) usu(ń|nąć|wać) skasu(j|ować) utw(órz|orzyć) stw(órz|orzyć) załóż założyć połącz(|yć)
   scal(|ić) opublik(uj|ować) publik(uj|ować) wpisz wpisać wprowad(ź|zić) zastąp(|ić) umie(ść|ścić) zsynchroniz(uj|ować) zaimport(uj|ować) uzupełni(j|ć)
ru добав(ить|ь|ьте|лять) прикреп(ить|и|ите|лять) прилож(ить|и|ите) загруз(ить|и|ите) исправ(ить|ь|ьте|лять) измен(ить|и|ите|ять) поменя(ть|й) обнов(ить|и|ите|лять) удал(ить|и|ите|ять) созда(ть|й|йте|вать) объедин(ить|и|ите|ять) слить опублик(овать|уй|уйте) публик(овать|уй|уйте) связать связывать привяз(ать|ывать) внести внеси вносить вписать ввести
   замен(ить|и|ите) размест(ить|и|ите) выложи(ть|) редактировать отредактировать отредактируй залить дополн(ить|и)
uk дода(ти|й|йте|вати) прикріп(ити|и|іть|лювати) долуч(ити|и|іть) заванта(жити|ж|жте) виправ(ити||те|ляти) змін(ити|іть|ювати) онов(ити|и|іть|лювати) видал(ити|и|іть|яти) створ(ити|и|іть|ювати) єдна(ти|й|йте) опублік(увати|уй|уйте) публік(увати|уй|уйте) язати внести внеси вносити вписати ввести замін(ити|іть) розміст(ити|и|іть) викласти редагувати відредагувати доповн(ити|и)
"""
# These reach a person or a shop. A note on this computer does not make them local, but a message to the user is no question.
SEND_WORDS = """
pt envi(ar|e|á) mandar partilh(ar|e|á) compartilh(ar|e|á) pag(ar|ue|á) comprar encomend(ar|e|á) assinar subscrever convid(ar|e|a|á) contact(ar|e|á) contat(ar|e|á) telefon(ar|e|á) pedir aceitar liquid(ar|e|á) sald(ar|e) compre adquir(ir|a) requisit(ar|e|á) remet(er|a) expedir
es mand(e) compart(ir|e|a) compr(ar|e) encarg(ar|ue|a) ped(ir) invit(ar) contact(ar|a) suscribir llamar solicit(ar|a) acept(ar|a) abon(ar|e) sald(ar|e) liquid(ar|e) adquir(ir) remit(ir|e|a) reenvi(ar|e)
fr envo(yer|ie|yez) partag(er|ez) pay(er|ez) paie achet(er|ez) achète command(ez) invit(er|ez) contact(er|ez) abonner inscrire appel(er|ez) accept(er|ez) régl(er|ez) vers(er|ez) acquitt(er|ez) acquérir expédi(er|ez) transmett(re|ez)
it invi(are) sped(ire|isci) mand(are) condivid(ere|i) pag(are) comprare acquist(are|a) ordinare invit(are) contatt(are|a) iscrivere telefon(are|a) accettare paghi vers(are) sald(are) compri trasmett(ere|i) inoltr(are|a)
de send(en|e) schick(en|e) absenden verschicken zusenden mailen teilen bestell(en|e) kauf(en|e) bezahl(en|e) abonnier(en|e) einladen einzuladen kontaktier(en|e) anrufen beantrag(en|e) anfordern schreib(en|e) annehmen zahl(en|e) überweis(en|e) begleich(en|e) entricht(en|e) erwerben abschick(en|e) abzuschicken versend(en|e) übersend(en|e) weiterleiten
pl wy(ślij|słać) prześ(lij|łać) udostępni(j|ć) zapła(ć|cić) opła(ć|cić) kup(|ić) zam(ów|ówić|awiać) napi(sz|sać) zapro(ś|sić) zadzwo(ń|nić) wykup(|ić) odn(ów|owić) skontaktuj zaakcept(uj|ować) popro(ś|sić) płac(ić) płać opłacać uiś(cić|ć) ureguluj uregulować przelać przelej kup(ować|uj) zamawiaj wysył(ać|aj) przesył(ać|aj) posłać poślij
ru отправ(ить|ь|ьте|лять) послать пошли выслать вышли поделиться поделись оплат(ить|и|ите) заплат(ить|и|ите) куп(ить|и|ите) заказ(ать|ывать) закажи(|те) напи(сать|ши|шите) приглас(ить|и|ите) связаться позвон(ить|и) попрос(ить|и) запросить принять плат(ить|и|ите) уплат(ить|и|ите) выплат(ить|и|ите) оплачива(ть|й|йте) уплачива(ть|й) покупа(ть|й|йте) приобре(сти|ти) заказывай посыла(ть|й) отсыла(ть|й) отослать отошли переслать перешли высылать
uk надісла(ти) надішли надсилати відправ(ити||те|ляти) поділитися поділись оплат(ити|и|іть) заплат(ити|и|іть) куп(ити|и|іть) замов(ити||те|ляти) напи(сати|ши|шіть) запрос(ити|и|іть) зателефонувати подзвонити попрос(ити|и) прийняти плат(ити|и|іть) сплат(ити|и|іть) сплачу(вати|й|йте) оплачу(вати|й|йте) купу(вати|й|йте) придба(ти|й|йте) замовляй послати пошли пошліть переслати перешли вислати вишли
"""
# These count only behind a word or sign that joins two parts of a step, because they are nouns or other words too.
JOINED_CHANGES = set("add attach upload merge correct fix edit update change delete remove create enter link post publish share sync invite accept put insert import replace cancel renew submit subscribe reply comment donate forward rename modify amend detach unlink overwrite erase".split())
JOINED_SENDS = set("send mail email message pay buy order purchase contact call phone telephone write apply request ask ring visit remind text tell".split())
JOINED_ABROAD = set("publica publique pubblica carica collega junta enlace partage attache muda altera importa poster importer".split())
JOINED_ASKS = set("envia envía invia manda paga pide pida invita compra commande commander ordina posten".split())
ACTIONS = JOINED_CHANGES | set("send mail email message pay buy order purchase".split())
# 'uploading', 'erasing', 'submitting'
ADDING = {stem + "ing" for word in ACTIONS | {"place", "contact", "write", "phone", "apply", "request"} for stem in (word[:-1] if word.endswith("e") else word, word + word[-1])}
# These always leave this computer, so 'upload the scan in my folder' names a local source. The next ones do so with a folder or a disk.
LEAVING = {word for word in JOINED_CHANGES | ADDING if word.startswith(("upload", "post", "publish", "shar", "submit", "sync", "invit", "repl", "comment", "donat", "subscri", "renew", "cancel", "accept", "forward"))} - {"replace", "replacing"}
PLACING = set("add attach link merge enter insert import adding attaching linking merging entering inserting importing".split())
LOADING = {"lade", "lad", "ladet", "laden", "lädt"}  # 'lade es hoch' and 'lade Eva ein', but not 'lade es herunter'
CONDITIONS = {"if", "when", "once", "after", "unless", "until"}
# Words that change a site only with the next word. 'escrever ao primo' reaches a person, 'escrever a data' does not.
PAIRS = {"log": "in into", "sign": "in up", "escrever": "ao à aos às", "escreve": "ao à aos às", "escribir": "a al", "escribe": "a al", "écrire": "à au aux", "écris": "à au aux", "écrivez": "à au aux", "scrivere": "a al alla ai agli", "scrivi": "a al alla ai agli",
         "perguntar": "ao à aos às", "preguntar": "a al", "demander": "à au aux", "chiedere": "a al alla ai agli", "iniciar": "sessão sesión", "fazer": "login upload", "hacer": "login upload", "télécharger": "sur vers dans", "fare": "login upload"}
KEEPING = set("save copy write guardar guarda salvar gravar grava copiar enregistrer enregistrez sauvegarder télécharger téléchargez copier salvare salva copiare speichern speichere kopieren zapisz zapisać skopiuj сохранить сохрани скопировать зберегти збережи скопіювати".split())
SAVING = KEEPING | set("make apply fazer faz hacer haz aplicar faire appliquer fare applicare machen vornehmen zrób сделать внести зробити".split())
CHANGES = (r"(?:changes?|edits?|corrections?|updates?|alteraç(?:ão|ões)|alterac(?:ao|oes)|mudanças?|correcç?(?:ão|ões)|correç(?:ão|ões)|cambios?|correcci(?:ón|ones)|modifica(?:tions?|ciones|ción)|modifiche|correzioni|änderung(?:en)?|korrekturen|zmian[ayęe]|poprawk[iaę]|изменени[яей]|правк[иу]|зміни|правки)")
JOINS = set(", ; . : ? ! & + ( – — → / - and then to or plus e y et und sowie i oraz и й і та а ou depois luego después despues puis ensuite poi dopo dann danach anschließend potem następnie потом затем потім далі "
            "para pour per żeby aby чтобы щоб".split()) | {"\n"}
NEW_SIGNS = set(": & + ( – — → / -".split())
# Behind a start of READING_START a later part can begin with one of these words, a name, a number, a kind of record or a reading word.
QUIET_WORDS = set("a an the my our your his her its this that these those all each every both other second first next another one two for from in on at of with by but if it when while which what who how why where as than again there not no only so is are "
                  "folio folios leaf leaves act acts their born names name dates date places parents children witnesses godparents ages zoom scroll stop wait count extract "
                  "o os as um uma na nos nas do da dos das de em com por que se mas não sem outro outra segundo segunda primeiro primeira cada todos todas seu sua imagem imagens página páginas folha folhas nomes datas locais pais filhos padrinhos testemunhas mãe pai assento assentos filme nascido nascida nascidos nascidas registar "
                  "el los la las un una del al en con si pero sin otro otra su sus imagen imágenes páginas hoja nombres fechas lugares padres hijos padrinos testigos madre padre acta actas asiento nacido nacida nacidos "
                  "le les l d une des du dans sur avec qui mais sans autre son sa ses image images page pages noms lieux enfants parrains témoins mère père acte actes né née nés "
                  "il lo gli della dei delle di che ma altro altra suo sua immagine pagina nomi luoghi genitori figli padrini testimoni madre padre atto atti nato nata nati "
                  "w z od dla nie czy в на с из для не ли з der die das den dem des ein eine im bei mit von für nicht".split())
FILLERS = set("also finally now please just later next you we can should must will maybe perhaps re quickly carefully directly immediately também también aussi anche auch też także также тоже також теж rien nada nulla niente etwas nichts nic ничего нічого zu".split())
NEGATIONS = set("não nao no sem sin non senza ne pas sans ohne nicht nichts nie bez не без not without rien".split())
NOTHING = set("nothing nada rien niente nulla nichts nic ничего нічого".split())
STEP_WORD = re.compile(r"[^\W\d_]+|[,;.:](?=\s)|[;,:](?=[^\W\d_])|[?!]|[&+(–—→\n]|(?<=\s)[-/](?=\s)")
# A place on this computer in one of the other languages. A profile, a tree or a site in the same part cancels it.
HOME_NAME = (r"(?:log|notas?|notes?|note|notizen|ficheiros?|ficheros?|fichiers?|file|pasta|carpeta|dossier|cartella|ordner|caderno|cuaderno|cahier|quaderno|diário|diario|journal|protokoll|relatório|informe|rapport|rapporto|bericht|gedcom|"
             r"registr?o d[ae] (?:pesquisa|busca|búsqueda)|tabelas?|tablas?|tableau|tabell[ae]|listas?|listes?|datei|[\w-]{1,60}\.(?:md|csv|jsonl?|txt|html|ged|xlsx))")
HOME_SLAVIC = r"(?:logu?|notat\w{1,4}|plik\w?|folder\w{0,2}|dziennik\w?|rapor\w{2,3}|tabel\w|list[ęy]|лог\w?|журнал\w?|замет\w{2,3}|файл\w?|папк\w|отч[её]т\w?|таблиц\w|списо?к\w?|нотат\w{2,3}|звіт\w?|[\w-]{1,60}\.(?:md|csv|jsonl?|txt|html|ged|xlsx))"
HOME_ABROAD = (r"(?<!\w)(?:(?:aos?|às?|a\sl[ao]s?|n[oa]s?|em|numa?|para|al|en|dans|aux?|sur|nell[aeo]|nel|nei|negli|sull?[ae]?|all[aeo]|ai|agli|ins?|im|zur?|zum)\s(?:\w{1,14}\s){0,2}" + HOME_NAME +
                         r"|(?:do|w|we|na|в|во|к|до|у|на)\s(?:\w{1,14}\s){0,2}" + HOME_SLAVIC + r"|(?:созда|створ|utw|stw)\w{1,5}\s" + HOME_SLAVIC +
                         # 'criar uma lista', 'eine Liste erstellen', 'atualizar as notas'
                         r"|(?:cri|cre|cré)\w{1,3}\s(?:uma|una|une)\s" + HOME_NAME + r"|eine\s(?:liste|tabelle|notiz)\serstellen|erstelle\seine\s(?:liste|tabelle|notiz)"
                         r"|(?:ac?tualizar|corrigir|corregir|editar|corriger|aggiornare|correggere|aktualisier\w{1,2}|korrigier\w{1,2})\s(?:\w{1,14}\s){0,2}" + HOME_NAME +
                         r"|(?:zaktualizuj|popraw|обновить|исправить|оновити|виправити)\s(?:\w{1,14}\s)?" + HOME_SLAVIC + r")(?!\w)")
REMOTE = (r"(?<!\w)(?:perfi(?:l|s|les)|profil\w{0,3}|[áa]rvores?|[áa]rbol(?:es)?|arbres?|alber[oi]|\w{0,6}baum|drzew\w{1,2}|дерев\w{1,2}|древ\w{1,2}|проф[иі]л\w{1,3})(?!\w)|" + ON_TREE_SITE.pattern)
INTO_TREE = (r"(?<!\w)(?:to|in|into|on|onto|ao?|à|no|na|al|en|sur|dans|au|nel|nell|sul|ins?|im|am|ans|an|do|w|в|на|до|у|к)\s(?:[\w’']{1,20}\s){0,3}(?:(?:profile|tree)(?!\w)|(?=\S)" + REMOTE.split("|" + ON_TREE_SITE.pattern)[0] + ")")
FROM_SITE = (r"(?:загруз|заванта)\w{1,5}\s[^,;]{0,80}?(?<!\w)(?:с|со|из|з|із|зі)\s")
# A plain result for the user stays in this conversation. Any other object asks.
OBJECT = (r"(?:it|them|(?:(?:the|an?|my|our|your|this|these|all)\s)?(?:[\w-]{1,20}\s)?(?:reports?|finds?|findings?|results?|lists?|summar(?:y|ies)|tables?|drafts?|pages?|questions?|links?|readings?|text|notes?|answers?|rows?))")
TO_USER = (r"(?:please\s)?(?:(?:send|e?mail|message|show|report|give|tell)\s(?:" + OBJECT + r"\sto\sthe\suser|the\suser(?:\s(?:with\s)?" + OBJECT + r")?)|(?:share|discuss)\s" + OBJECT + r"\swith\sthe\suser)\.?")
# A file in such a place is as a rule the source of an upload and not its goal.
SOURCE = r"\s(?:in|on)\s(?:(?:the|an?|my|our|your|this)\s)?(?:[a-z]{1,10}[\s-]){0,2}"
STORE = r"(?:folders?|files?|dis[ck]|vault|drafts?|case|drive|computer|desktop)(?!\w)"
STORE_ABROAD = r"(?<!\w)(?:pasta|carpeta|dossier|cartella|ordner|folder\w{0,2}|папк\w|ficheiros?|ficheros?|fichiers?|files?|datei|plik\w?|файл\w?)(?!\w)"
UPLOADS = r"carreg|sub(?:ir|e|a)|carg|télévers|charg|caric|hoch|lad|wgra|wrzu|publi|pubbl|veröff|opubli|anex|adjunt|attach|joi|alleg|anhäng|anzuh|dołącz|załącz|прикреп|прикріп"
# 'to the log and to the tree', 'to the log and Ancestry'
ALSO_TREE = r"(?:\s(?:and|plus|or)|\s?[&+,])\s(?:(?:also|then)\s)?(?:(?:to|in|into|on|onto)\s)?(?:(?:(?:the|an?|my|our|your|his|her|their)\s)(?:[\w’']{1,20}\s){0,2})?(?:(?:profile|tree)(?!\w)(?!\s(?:file|chart|report|notes?)(?!\w))|" + TREE_SITE + ")"
USER_ABROAD = (r"\w{1,20}\s(?:(?:\w{1,12}\s)?(?:ayuda|ajuda|aide|aiuto|resultados?|résultats?|risultat[oi]|ergebnis\w{0,3}|wyniki?|результаты?|list[aeę]|список|relatório|informe|rapporto?)\s)?"
               r"(?:(?:ao|al|à l['’]|all['’]|dem|den)\s?(?:utilizador|usuário|usuario|utilisateur|utente|nutzer|benutzer)|użytkownikowi|пользователю|користувач(?:у|еві))\.?")
WRITE_FILE = (r"(?:please\s)?write\s[^,;]{1,200}?\s(?:in|to|into)\s(?:the\s)?[\w./-]{1,80}\.(?:md|csv|jsonl?|txt|html|ged|xlsx)(?![\w-])")

# The same three outcomes in the other languages, for a step that names no tree site. Anything that these patterns do not know asks.
RESULT_ABROAD = (r"(?:ayuda|ajuda|aide|aiuto|pomoc|помощь|допомогу|resultados?|résultats?|risultat[oi]|ergebnis\w{0,3}|wyniki|результаты?|результати?|resumos?|resumen|résumé|riassunto|sommario|zusammenfassung|überblick|podsumowanie|итоги?|сводку|підсум(?:ок|ки)|"
                 r"relatórios?|informes?|rapporto?|bericht|raport|отч[её]т|звіт|listas?|listes?|elenco|list[eę]|список|tabelas?|tablas?|tableau|tabell[ae]|tabelę|таблиц[уы]|таблицю|achados?|descobertas?|conclus(?:ão|ões|ión|iones|ions?|ioni?)|hallazgos?|trouvailles?|funde?|"
                 r"notas?|notes?|note|notizen|notatki|заметки|нотатки|leituras?|lecturas?|lectures?|lettur[ae]|perguntas?|preguntas?|questions?|domand[ae]|fragen?|pytani[ea]|вопросы?|питання|rascunhos?|borrador|brouillon|bozza|entwurf|szkic|черновик|чернетку)(?!\w)")
SOME_RESULT = (r"(?:\w{1,12}\s){0,2}" + RESULT_ABROAD + r"(?:\s(?:de|" + "".join(f"(?<!{word} )" for word in ("wyniki", "podsumowanie", "raport", "listę", "tabelę", "notatki", "pytanie", "pytania", "szkic"))  # A Polish 'do' names a receiver.
               + r"do|da|dos|das|del|della|delle|dei|des|du|di|der|von|z|ze|о|об|про|з|из)(?:\s\w{1,14}){1,3})?")
THE_USER = (r"(?:(?:ao|à)\sutilizadora?|(?:ao|à|al|a\sla)\susu[áa]ri[oa]|à\sl['’]\s?utilisat(?:eur|rice)|all['’]\s?utente|(?:an\s)?(?:dem|den|der|die)\s(?:be)?nutzer(?:in)?|(?:do\s)?użytkownik(?:owi|a)|пользователю|користувач(?:у|еві))(?!\w)")
USER_NAMES = set("user utilizador utilizadora usuário usuária usuario usuaria utilisateur utilisatrice utente nutzer nutzerin benutzer benutzerin użytkownika użytkownikowi пользователя пользователю користувача користувачу користувачеві".split())
USER_ACTS = set("para que de di per a pour żeby aby чтобы щоб to".split())
COSTS = (r"(?:pag|compr|encom|encarg|pay|pai|achet|achèt|command|acquist|ordin|kauf|bestell|bezahl|abonn|assin|subscr|suscr|iscriv|inscr|zapł|opł|kup|zam|wykup|odn|liquid|sald|adquir|requisit|abon|régl|regl|vers[aeo]|acquitt|acquér|acquer|zahl|überw|uberw|begl|entricht|erwerb|płac|plac|uiś|uis|uregul|przel|"
         r"опла|запла|упла|выпла|спла|пла[тч]|куп|покуп|приобр|придб|заказ|закаж|замов)")
QUIET_ABROAD = (r"(?!" + COSTS + r")\w{1,20}\s(?:(?:" + SOME_RESULT + r"\s)?" + THE_USER + r"|" + THE_USER + r"\s" + SOME_RESULT + r")\.?"
                # 'pedir ao utilizador a data', but not 'pedir ao utilizador e ao arquivo'
                r"|(?:ped|pid|pergunt|pregunt|demand|chied|popro|попрос|запрос)\w{0,5}\s" + THE_USER + r"(?:(?!\s(?:e|y|et|i|и|та|й|und|ou|o)\s(?:ao?s?|à|al|all|an|do|у|в)(?!\w)).){0,300}"
                # A report for the case, such as 'napisz raport' or 'escribir a mano'. A letter to somebody has another form.
                r"|(?:schreib|napi|напи|escr[ei]|écri|scriv)\w{1,5}\s(?:(?:" + SOME_RESULT + r")?\s?(?:" + HOME_ABROAD + r")?|(?:a|à)\s(?:mano|mão|máquina|macchina|la\smain)(?!\w).{0,200})\.?"
                r"|régl(?:er|ez)\s(?:le\s(?:zoom|contraste)|la\sluminosité|l['’]\s?image)\.?"
                r"|(?:télécharger)\s(?:\w{1,14}\s){0,3}?" + HOME_ABROAD + r"\.?"
                r"|ordina(?:re)?(?:\s(?!e\s|cop\w{1,3}\s(?!local|salvat|scaricat))[^\s,;]{1,30}){0,8}\sper\s(?:data|nome|cognome|numero|anno|luogo|pagina)\.?")
# German puts the verb last: 'den Bericht schreiben', 'dem Nutzer die Liste schicken'.
QUIET_VERB_LAST = (r"(?:" + THE_USER + r"\s" + SOME_RESULT + r"|" + SOME_RESULT + r"\s" + THE_USER + r")\s(?!" + COSTS + r")\w{1,20}\.?|(?:" + SOME_RESULT + r"|" + HOME_ABROAD + r")\s(?:auf)?schreiben\.?")
ACCEPTING = r"(?:aceit|acept|accept|accett|annehm|zaakcept|приня|прийня)"  # 'Aceitar a leitura' is a decision about the case.
# These words always leave this computer. Another change needs a profile or a tree in its part of the step.
PUBLISHING = r"carreg|sub(?:ir|e|a)(?:l[aeo]s?|me|se)?(?!\w)|carg|télévers|charg|caric|hoch|wgra|wrzu|publi|pubbl|veröff|opubli|опубл|публ|залить|вылож|викласт"
VILLAGE = r"дерев(?:н|ен)\w{0,4}"
# A capital word behind one of these names a place, as in 'births in SENDEN'.
IN_PLACE = set("in at from near of em en no na w we z ze von aus bei в во у из з із".split())
GERMAN_NOUNS = {"schreiben", "teilen", "zahlen"}  # 'Das Schreiben' is a letter and 'die Zahlen' are numbers.

LISTING = (r"make\s(?:(?:a|an|the)\s)?(?:\w{1,20}\s)?(?:lists?|notes?|tables?|cop(?:y|ies))(?!\w)|(?:fazer|hacer|faire|fare)\s(?:um|uma|una|une)\s(?:lista|liste|nota|note|tabela|tabla|tabella|cópia|copia|copie)(?!\w)"
                     r"|(?:dizer|contar|mostrar|decir|dire|montrer)\s(?:ao|al|à\sl['’]|all['’])\s?(?:utilizador|usuário|usuario|utilisateur|utente)(?!\w)|[\w./-]{1,80}\.(?:md|csv|jsonl?|txt|html|ged|xlsx)(?!\w)")

# A step that starts with one of these words reads here or reports to the user. Any other start keeps the word about approval.
SHOWING = (r"(?:please\s)?(?:show|list|report|recommend|suggest|recomendar|recommander|raccomandare|empfehlen?|mostr(?:ar|are|a)|montrer|montrez|listar|zeigen?|pokaż|pokazać|показать|покажи|показати)(?!\w)")
LOCAL_START = (SHOWING + r"|(?:please\s)?(?:re-?read|retry|repeat|count|sort|draft|ordina(?:re)?(?=(?:\s(?!e\s|cop\w{1,3}\s(?!local|salvat|scaricat))[^\s,;]{1,30}){0,8}\sper\s(?:data|nome|cognome|numero|anno|luogo|pagina)(?!\w))|summari[sz]e|resumir|résumer|riassumere|reler|releer|relire|wiederholen?|powtórz|повторить|повторити)(?!\w)|"
               r"(?:please\s)?make\s(?:(?:a|an|the)\s)?(?:\w{1,20}\s){0,3}(?:lists?|notes?|tables?|summary|overview)(?!\w)|"
               r"(?!(?:please\s)?(?:download|prepare|plan|use|try|switch|go\sto|return|usar\w?|utili[zs]\w{1,3}|baixar|descar\w{1,7}|scaric\w{1,3}|ir)(?!\w))(?:" + PLAIN_START.pattern + r"|" + READING_START + r")")
COSTLY = (r"(?<!\w)(?:accounts?|subscriptions?|memberships?|trials?|credits?|payments?|fees?|checkout|cart|basket|shop|conta|cuenta|compte|konto|assinatura|suscripción|abonnement|abbonamento|abonament|подписк\w|аккаунт\w?|taxas?|tasas?|frais|gebühr(?:en)?|opłat\w)(?!\w)")


@lru_cache(maxsize=None)
def compiled(pattern: str) -> re.Pattern[str]:
    """Compile a pattern of the approval rule on its first use, because most saves need none."""
    return re.compile(pattern, re.I)


def word_forms(text: str) -> set[str]:
    """Spell out a list such as 'anex(ar|e)'. Add the forms with a pronoun (aggiungerla, adjuntarlo) and, except in German, without accents."""
    forms: set[str] = set()
    for line in text.replace("\n   ", " ").strip().splitlines():
        language, *entries = line.split()
        for entry in entries:
            stem, _, ends = entry.rstrip(")").partition("(")
            words = [stem + end for end in ends.split("|")]
            if language == "es":
                words += [word + tail for word in words if word.endswith("r") for tail in ("la", "lo", "las", "los", "le", "les", "me", "se")]
            elif language == "it":
                words += [word[:-1] + tail for word in words if word.endswith("re") for tail in ("la", "lo", "le", "li", "gli", "si", "ci", "ne")]
            if language != "de":
                words += ["".join(c for c in unicodedata.normalize("NFD", word) if not unicodedata.combining(c)) for word in words if not word.isascii() and word[-1] not in "áêí"]
            forms.update(words)
    return forms


@lru_cache(maxsize=None)
def step_forms() -> tuple[set[str], set[str], set[str]]:
    """Return the forms that change a site, the forms that reach a person, and each word of the rule."""
    change, send = word_forms(CHANGE_WORDS), word_forms(SEND_WORDS)
    return change, send, change | send | JOINED_CHANGES | JOINED_SENDS | JOINED_ABROAD | JOINED_ASKS | ADDING | PAIRS.keys() | SAVING | LOADING | {"set"}
AT_HOME = re.compile(r"(?<!\w)(?:to|in|into|on|onto|update|edit|create|change|correct|fix)\s(?:(?:the|an?|my|our|your|this)\s)?(?:(?:scan|search|research|case|person|source|evidence|task|open|new|local|private|family|obsidian)[\s-]){0,2}(?:"
                     + LOCAL_PLACE + r"|case|register|folders|table|list|summary|timeline|notebook|scan-log)(?!\w)", re.I)
# The same words can start a step that stays on this computer, such as 'Write to the log' or 'Call number: note it'.
LOCAL_STEP = re.compile(
    r"(?:please\s)?(?:write\sto\s(?:(?:the|an?|my|your|our|this)\s)?(?:(?:scan|search|research|case|person|claim|source|artifact|evidence|task|open|new|local|private|final|family|gedcom|obsidian)[\s-]){0,2}"
    r"(?:log|notes?|files?|folder|tracker|report|summary|register|table|csv|disk|draft|user|resume point|gedcom|timeline|spreadsheet|vault|database|[\w./-]{1,80}\.(?:md|csv|jsonl?|txt|html|ged|xlsx))(?![\w-])"
    r"|call(?:\s?:|\s(?:numbers?|lists?|slips?|log|up\s(?:the|an?)|it)(?!\w)|\sthe\s(?:match|claim|link|result|hit|find|finding|reading|entry|record|theory|relationship|identity)(?!\w)"
    r"|\s(?:the\s)?(?:script|helper|tool|command|function|\w{1,40}\.(?:py|sh))(?!\w))"
    r"|(?:tele)?phone(?:\s?:|\s(?:books?|director(?:y|ies)|numbers?|lists?|log|photos?|pictures?|images?|scans?|shots?)(?!\w))"
    r"|apply\s(?:for|to)\s(?:(?:the|each|every|all|both|other|remaining|next)\s){0,3}(?:rest|others|images?|pages?|scans?|strips?|sheets?|rows?|notes?|files?|log|table)(?!\w)"
    r"|request\sthe\s(?:next|previous|following)\s(?:image|page|frame|tile|scan)s?(?!\w))", re.I)
# A person or office in the same clause makes it a step to the outside.
OUTSIDE = re.compile(
    r"(?<!\w)(?:offices?|archiv\w{0,6}|registr(?:y|ies|ars?)|parish(?:es)?|church(?:es)?|deeds|courts?|librar(?:y|ies|ians?)|museums?|consulates?|embass(?:y|ies)|clerks?|priests?|pastors?|societ(?:y|ies)|"
    r"cousins?|aunts?|uncles?|(?:grand)?(?:mother|father|parents?|son|daughter)|brothers?|sisters?|relatives?|nephews?|nieces?|urz[ęa]d\w{0,4}|parafi\w{1,3}|usc|standesamt|pfarramt|архив\w{0,3}|архів\w{0,3}|загс\w{0,2}|рацс\w{0,2})(?!\w)", re.I)
CLAUSE_END = re.compile(r"[:;,(]|\s(?:that|what|about|how|why)\s", re.I)
# "Order the scans by number" sorts files. Any other order may cost money.
SORTING = re.compile(r"(?:please\s)?order\s(?:(?:(?:the|all|these|my|your)\s)?(?:(?:local|saved|downloaded)\s)?(?:scans|images|pages|files|frames|photos|notes|rows|entries|results|hits)\s)?"
                     r"by\s(?:(?:image|page|frame|file|folio|act)\s)?(?:number|name|surname|forename|date|year|place|parish|folio|size)\.?", re.I)
# A blind second reading stands beside the first one and does not correct it. Its note starts with these words.
SECOND_READING = re.compile(r"\W{0,3}(?:second reading|drugie (?:czytanie|odczytanie)|zweite lesung|второе (?:чтение|прочтение)|друге (?:читання|прочитання))(?!\w)", re.I)
# A --next that says the pages are over, such as 'end of book'.
ENDING = re.compile(
    r"(?:stop\W{1,2})?(?:"
    r"(?P<search>(?:(?:the|this)\s)?search\s(?:(?:is|has)\s)?(?:ends?|ended|finished|complete)(?:\shere)?|(?:the\s)?end of (?:the |this )?search)"
    r"|(?:(?:the|this)\s)?(?:(?:book|volume|register|film|roll|reel|series|section|scans|images|pages)\s)?(?:(?:is|are)\s)?(?:ends?|ended|finished|complete)(?:\shere)?"
    r"|(?:the\s)?end of (?:the |this )?(?P<kind>(?:birth|baptism|christening|marriage|death|burial|confirmation)s|banns)"
    r"|(?:the\s)?end of (?:the |this )?(?:book|volume|vol|register|film|roll|reel|series|section)(?:\.?\s(?:[0-9]{1,4}|[ivxlc]{1,7}))?"
    r"|(?:the\s)?(?:last|no more|no further) (?:page|image|frame|scan)s?(?:\s(?:of|in) (?:the |this )?(?:book|volume|register|film|roll|reel|series|section))?"
    r"|(?P<kind_pl>(?:koniec|konec) (?:urodze[nń]|chrzt[oó]w|[sś]lub[oó]w|ma[lł]że[nń]stw|zgon[oó]w|pogrzeb[oó]w|zapowiedzi|narozených|oddaných|zemřelých))"
    r"|(?:koniec|konec)(?:\s(?:księgi|tomu|rejestru|filmu|rolki|serii|sekcji|knihy|svazku|rejstříku|matriky))?|ostatnia strona|ostatni (?:skan|obraz)|ostatnie zdjęcie"
    r"|(?P<kind_de>ende der (?:geburten|taufen|heiraten|trauungen|ehen|sterbefälle|toten|begräbnisse))"
    r"|ende(?:\s(?:des|der) (?:buch(?:e?s)|band(?:e?s)|registers|films|rolle|serie|abschnitts))?|letzte (?:seite|aufnahme)|letztes bild"
    r"|(?P<kind_ru>конец (?:рождений|родившихся|крещений|браков|бракосочетаний|смертей|умерших)|кінець (?:народжень|народжених|хрещень|шлюбів|смертей|померлих))"
    r"|конец(?:\s(?:книги|тома|реестра|фильма|пл[её]нки|серии|раздела|дела))?|последн(?:яя страница|ий (?:кадр|скан))"
    r"|кінець(?:\s(?:книги|тому|реєстру|фільму|плівки|серії|розділу|справи))?|остан(?:ня сторінка|ній (?:кадр|скан))"
    r"|(?P<kind_fr>(?:fin|fine|fim) (?:des|de los|de las|dei|delle|dos|das) (?:naissances|baptêmes|mariages|décès|sépultures|nacimientos|bautismos|matrimonios|defunciones|"
    r"nascite|battesimi|matrimoni|morti|nascimentos|bap?tismos|casamentos|óbitos))"
    r"|(?:fin|fine|fim|final)(?:\s(?:du|de la|del|della|do|da) (?:livre|volume|registre|film|rouleau|série|section|libro|tomo|registro|rollo|serie|sección|sezione|livro|filme|rolo|secção|seção))?"
    r"|(?:(?:a|la|l['’])\s?)?(?:[uú]ltim[ao] (?:p[aá]gina|imagem|imagen|immagine|folha|hoja)|derni[eè]re (?:page|image|vue))"
    r"(?:\s(?:du|de la|del|della|do|da) (?:livre|volume|registre|film|rouleau|série|section|libro|tomo|registro|rollo|serie|sección|sezione|livro|filme|rolo|secção|seção))?"
    r")\s?(?:\.|[,(](?P<rest>.*))?", re.I | re.S)
# Words behind the end that name a further step, as in 'end of book, then book 4'.
GOING_ON = re.compile(
    r"(?<!\w)(?:then|next|go|going|continue|start|begin|open|read|turn|return|back to|again|now|dalej|potem|następn\w{1,4}|przejdź|czytaj|zacznij|wróć|pak|dále|další|dann|danach|weiter|nächst\w{1,2}|zurück|lies|"
    r"затем|потом|далее|дальше|следующ\w{1,3}|продолж\w{1,5}|перейти|читать|начать|потім|далі|наступн\w{1,3}|читати|почати|puis|ensuite|suivant\w{0,2}|continuer|poi|avanti|prossim[aoie]|continuare|"
    r"luego|después|siguiente|seguir|continuar|depois|próxim[ao]|seguinte)(?!\w)", re.I)
# Words for a break in the work. Any other step in words, such as 'Review', is a plan of its own.
PAUSE = (r"(?<!\w)(?:stop(?:ped)?|paused?|break|tomorrow|later|for\s(?:today|now)|tonight|amanhã|parar|parei|hoje|mais\starde|mañana|hoy|más\starde|demain|arrêt\w{0,3}|plus\stard|aujourd['’]hui|domani|oggi|più\stardi|fermar\w{1,2}|pausa|"
         r"morgen|heute|später|pausieren|jutro|dzi(?:ś|siaj)|później|przerwa|koniec\sna\sdzi(?:ś|siaj)|завтра|сегодня|позже|пауза|перерыв|сьогодні|пізніше|перерва)(?!\w)")
NEW_BOOK = r"(?<!\w)(?:books?|volumes?|registers?|films?|rolls?|reels?|index|livros?|libros?|livres?|libr[io]|registr\w{1,2}|registos?|registres?|tom\w?|bücher|buch\w{0,2}|band|księg\w|книг\w|том\w?)(?!\w)"
WITH_USER = (r"\s(?:to|with)\sthe\suser(?!\w)(?!['’])|\s" + THE_USER + r"(?!['’])|(?:(?:\sand|,|;)\s)?(?:(?:ask|tell)\sthe\suser(?!\w)(?!['’])(?:\s(?:which|what|whether|how|if)\s(?:\w{1,20}\s){0,3}to\s(?:read|follow|open|take|check)(?!\w))?|ask(?=\s(?:which|whether|what)\s))")
RECEIVER = r"(?<!\w)(?:(?:to|ao|aos|à|às|al|alla|allo|agli|au|aux|an|к|ко)\s|all['’]|a\s(?:la|las|los|mi|mia|sua?|tu)\s)(?!\s?[0-9])|(?<!\w)(?:her|each)\s(?:the|an?|my|our|your|this|these|all)(?!\w)"
TOGETHER = r"(?<!\w)(?:with|com|con|avec|mit)\s(?![0-9])"
# Noting, sorting and drafting in the other languages.
NOTING = (r"(?:notier(?:en|e)|(?:za)?notuj|zanotować|записать|запиши|отметить|отметь|записати|занотувати|занотуй|ordenar|ordena|trier|triez|sortier(?:en|e)|(?:po)?sortuj|(?:po)?sortować|(?:от)?сортировать|(?:від)?сортувати|"
          r"redigir|redactar|rédiger|preparar|préparer|preparare|entwerfen|przygotuj|przygotować|подготовить|підготувати)(?!\w)")
# What a local step can name. With any other word, the word about approval stays.
LOCAL_THINGS = (RESULT_ABROAD + "|(?:" + HOME_NAME + "|" + HOME_SLAVIC + r")(?!\w)|" + NEW_BOOK + "|" + GOING_ON.pattern +
                r"|(?:images?|pages?|frames?|scans?|sheets?|folios?|lines?|rows?|entry|entries|finds?|findings?|results?|answers?|readings?|surnames?|years?|records?|sources?|letters?|photos?|pictures?|text|handwriting|columns?|series|"
                r"parish|church|civil|county|town|village|planned|blocked|partial|unreadable|skipped|unread|open|same|comes?|follows?|aloud|by|"
                r"strona|strony|stronę|страниц\w|сторінк\w|seiten?|bild(?:er)?|imágenes|immagini|foto|data|nome|cognome|numero|luogo|pagina|cartas?|lettres?|lettere|briefe?|listy|письм\w|лист\w?|anos?|años?|années?|anni|jahre?)(?!\w)")
PERSONS = set("parents children witnesses godparents pais filhos padrinhos testemunhas mãe pai hijos padres padrinos testigos madre padre enfants parrains témoins mère père genitori figli padrini testimoni".split())
SENTENCE = set(". ; ? ! \n".split(" "))
THEN = set("then depois luego después despues puis ensuite poi dopo dann danach anschließend potem następnie потом затем потім далі".split())
# A part that starts with one of these words belongs to the part before it.
CLAUSES = set("como quando que onde se cómo cuando donde dónde comment quand où come quando dove wie wann wo dass ob wer was jak kiedy gdzie że czy как когда где что кто як коли де що хто which who when where how what".split())
OF_PLACE = set("of de do da di du del della von parish parafii".split())
PURPOSE = set("para pour per um zu żeby aby чтобы щоб".split())
# Here the first word is a noun, as in 'Note names and contact details'.
NOUN_PAIR = re.compile(r"(?:post\s(?:office|address(?:es)?)|(?:e-?mail|mail|message|order|purchase|contact|call|(?:tele)?phone|request)\s(?:details|info|information|address(?:es)?|numbers?|templates?|dates?|prices?|office|texts?)|"
                       r"(?:post|e-?mail|mail|message|order|purchase|share|contact|call|(?:tele)?phone|request)(?=\.?$|[.,;]\s|\s(?:and|or|of)\s))(?![\w-])(?!\s(?:[0-9$€£]|(?-i:[^\W\d_a-zà-öø-ÿ]))|[^.;?!\n]{0,200}\sto\s)", re.I)
# Each of these signs and words ends a part of a step. A name, an apostrophe and a hyphen inside a word do not.
PART_SIGN = re.compile(r"(?<![0-9])[^\w\s'’-]|[^\w\s'’-](?![0-9])|[^\S \u00a0\u202f]|(?<!\w)[-'’]+|[-'’]+(?!\w)|(?<!\w)(?:" + "|".join(sorted(map(re.escape, (word for word in JOINS | THEN | {"or", "but"} if word.isalpha() and word not in ("to", "per"))))) + r")(?!\w)", re.I)
ONLINE_CHANGE = re.compile(r"(?:please\s)?(?:update|edit|change|correct|fix|add|attach|enter|merge|link|delete|remove|put)\s[^.;?!\n]{1,200}\sonline(?!\w)", re.I)
# The kinds of records in a book. Each group is one kind.
RECORD_KIND = re.compile(
    r"(?<!\w)(?:(?P<birth>birth|bapti|christen|urodz|chrz[tec]|naroz|geburt|tauf|рожд|родив|крещ|народж|хрещ|naissance|baptême|nacimiento|bauti|nascit|batt|nasciment|bati)"
    r"|(?P<marriage>marriage|[sś]lub|ma[lł]ż|oddan|heirat|trauung|ehen|брак|бракос|шлюб|mariage|matrimoni|casament)"
    r"|(?P<death>death|burial|zgon|pogrz|zemř|sterbe|tote|begr|смерт|умерш|помер|décès|sépulture|defunci|morti|óbito)"
    r"|(?P<banns>banns|zapow)|(?P<confirmation>confirmation)|(?P<other>index|indeks|skorowidz|divorc))", re.I)
# Behind the kind, a label may hold years only. 'births and marriages' and 'births, divorces' leave open where the book ends.
AFTER_KIND = re.compile(r"\w*[\W0-9_]*")
JOINED_KIND = re.compile(r"(?:[&+]|(?<!\w)(?:and|und|et|i|e|y|и|й|та))\s*$", re.I)
# A step that only reads on, such as 'Go on with image 9' or 'Read the marriages 1801-1820 in Mill'. It needs no word about approval.
NUMBERS = r"[0-9]{1,9}[rv]?(?:\s?(?:-|–|to|and|a|e)\s?[0-9]{1,9}[rv]?)?"
PLACE_NAME = r"(?-i:[A-ZÀ-ÖØ-ÞŁŚŻŹĆČŠŽ])[\w’'.]{1,30}"
READING_ON = (r"(?:(?:please\s)?(?:read|open|check|(?:continue|go on)\s(?:at|with|from))\s(?:the\s)?(?:next\s)?(?:image|page|frame|scan|folio|leaf)s?|(?:ler|abrir|ver|continuar\s(?:na|com a))\s(?:as?\s)?(?:imagem|imagens|páginas?|folhas?))"
                        r"(?:\s" + NUMBERS + r")?\.?"
                        r"|(?:(?:please\s)?(?:read|open|check|(?:continue|go on)\s(?:at|with|from))\s(?:the\s)?(?:(?:births|baptisms|marriages|banns|deaths|burials)(?:,\s|\sand\s)?)+"
                        r"|(?:ler|abrir|ver|continuar\scom)\s(?:os\s)?(?:nascimentos|bap?tismos|casamentos|óbitos)(?:\se\s(?:nascimentos|bap?tismos|casamentos|óbitos))?)"
                        r"(?:\s(?:(?:of|from|de)\s)?[0-9]{4}(?:\s?(?:-|–|to|and|a)\s?[0-9]{4})?|\s(?:in|of|at|de|do|da|em|no|na)\s" + PLACE_NAME + r"(?:[\s-](?:(?:de|do|da|of|upon|on)\s)?" + PLACE_NAME + r"){0,3}){0,2}"
                        r"(?:,?\s(?:images|pages|imagens|páginas)\s" + NUMBERS + r")?\.?")
# The question at the end of a unit label, such as ', search Lee'.
QUESTION = re.compile(r"[\s,;:(–—-](?:search|suche|szukam|szukanie|поиск|пошук|recherche|ricerca|busca|pesquisa|procura|b[úu]squeda)(?!\w)")
# Words and signs that name another volume, series or parish behind an equal start.
OTHER_BOOK = re.compile(
    r"[0-9]|(?<!\w)(?:\w|[ivxlc]{2,}|bis|ter|dupl\w*|дубл\w*|cop(?:y|ies)|kopia|kopie|копия|копія|suppl\w*|part|parts|część|teil|часть|частина|index|indeks|skorowidz|register|"
    r"section|births?|baptisms?|christenings?|marriages?|banns|deaths?|burials?|confirmations?|urodzenia|chrzty|śluby|małżeństwa|zgony|pogrzeby|geburten|taufen|"
    r"heiraten|trauungen|ehen|tote|sterbe\w*|рожд\w*|крещ\w*|брак\w*|смерт\w*|народж\w*|шлюб\w*|naissances|baptêmes|mariages|décès|nascimentos|bap?tismos|casamentos|[óo]bitos|nacimientos|bautismos|matrimonios|defunciones|nascite|battesimi|matrimoni|morti|"
    r"parish|church|village|town|district|parafia|pfarrei|kirche|приход|парафія|церковь|церква)(?!\w)")
STATUSES = ("read", "partial", "unreadable", "blocked", "triaged", "skipped")


def nonblank(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError("Supply a nonblank value.")
    return value.strip()


def case_folder(value: str) -> Path:
    # Path("") is the current folder, so an unset $CASE would log there.
    if not value.strip():
        raise argparse.ArgumentTypeError("The case folder is blank. Set the path, such as ~/family-cases/my-case. "
                                         "Use . for the current folder.")
    return Path(value)


def whole_number(value: str) -> int:
    if not (value.isascii() and value.isdigit() and int(value)):
        raise argparse.ArgumentTypeError("Use a whole number above zero.")
    return int(value)


def full_year(value: str) -> int:
    if not (value.isascii() and value.isdigit() and len(value) == 4 and value > "0999"):
        raise argparse.ArgumentTypeError("Give the year with four digits, such as 1770.")
    if int(value) > datetime.now().year:
        raise argparse.ArgumentTypeError("This year lies in the future. Read the date again.")
    return int(value)


def image_year(value: str) -> int | str:
    return "unknown" if value.casefold() == "unknown" else full_year(value)


def moment(value: str) -> datetime:
    """Read a date or time. Without a time zone, it is local time."""
    try:
        return datetime.fromisoformat(re.sub(r"[Zz]$", "+00:00", value.strip())).astimezone()
    except (ValueError, OverflowError, OSError):
        raise argparse.ArgumentTypeError("Give a date such as 2026-05-02, or the time of an entry from the log.") from None


def local_time(value: str) -> str:
    """Show the time of an entry in the time zone of this computer. Text without a time zone stays as it is."""
    if not re.search(r":[0-9.]{2,12}(?:[Zz]|[+-][0-9]{2}:[0-9]{2})$", value):
        return value
    try:
        return moment(value).isoformat(timespec="seconds")
    except argparse.ArgumentTypeError:
        return value


class Parser(argparse.ArgumentParser):
    def error(self, message: str):
        self.exit(2, f"{self.prog}: error: {message.rstrip('.')}. Run {self.prog} --help for all options.\n")


def composed(label: str) -> str:
    """Give one form to a label that a Mac file name spells with separate accents."""
    return unicodedata.normalize("NFC", label)


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            raise argparse.ArgumentError(self, f"Use this option once. Run one command per {'unit' if self.dest == 'unit' else 'image'}.")
        setattr(namespace, self.dest, values)


def append_image(path: Path, entry: dict[str, str]) -> None:
    data = (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8")
    if not path.parent.is_dir():
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        print(f"Created case folder {path.parent}. Check the path if the case already exists.", file=sys.stderr)
    with open(path, "a+b", opener=lambda name, flags: os.open(name, flags, 0o600)) as log:
        if log.tell():
            log.seek(-1, os.SEEK_END)
            if log.read(1) != b"\n":
                raise ValueError("Incomplete last line. Check the log before you append more images.")
        log.write(data)
        log.flush()
        os.fsync(log.fileno())


def frame_bounds(first: str, last: str) -> tuple[int, int, int]:
    if not all(s.isascii() and s.isdigit() for s in (first, last)):
        raise ValueError("Use nonnegative frame numbers for --range.")
    start, end = int(first), int(last)
    if start > end:
        raise ValueError("The first frame must precede or equal the last frame.")
    width = len(first) if first != str(start) else 0
    if str(end).zfill(width) != last:
        raise ValueError("Use consistent zero padding for --range.")
    return start, end, width


def unlogged_ranges(bounds: tuple[int, int, int], seen: set[int]) -> list[list[str]]:
    """Return inclusive gaps without enumerating a potentially large range."""
    cursor, end, width = bounds
    gaps = []
    for frame in sorted(seen) + [end + 1]:
        if cursor < frame:
            gaps.append([str(cursor).zfill(width), str(frame - 1).zfill(width)])
        cursor = frame + 1
    return gaps


def _observation_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate observation field")
    return fields


def observations(path: Path) -> Iterator[dict[str, str]]:
    with path.open("rb") as log:
        for number, line in enumerate(log, 1):
            try:
                row = json.loads(line.decode("utf-8-sig"), object_pairs_hook=_observation_fields)
                if not line.endswith(b"\n") or not isinstance(row, dict):
                    raise ValueError
                if b"\\u" in line:
                    # Check escaped surrogates, including those in optional fields.
                    json.dumps(row, ensure_ascii=False).encode("utf-8")
                for key in ("unit", "image", "status", "note", "next", "timestamp"):
                    if not isinstance(row.get(key), str) or not row[key].strip():
                        raise ValueError
                if row["status"] not in STATUSES:
                    raise ValueError
            except ValueError:
                raise ValueError(f"Check incomplete or invalid line {number} in {path}.") from None
            for key in ("unit", "image"):
                if row[key] != row[key].strip():
                    raise ValueError(f"Check whitespace around {key} on line {number} in {path}.")
            yield row


def saved_rows(path: Path, unit: str) -> tuple[bool, list[dict], int | None, dict[str, str]]:
    """Tell whether this unit label is new in a log with entries. Return its rows, the first line that looks damaged
    and the last image under each other label."""
    others: dict[str, str] = {}
    if not path.is_file():
        return False, [], None, others
    unit = composed(unit)
    entries, found, rows, damaged = False, False, [], None
    with path.open("rb") as log:
        for number, line in enumerate(log, 1):
            entries = entries or bool(line.strip())
            try:
                text = line.decode("utf-8").removeprefix("\ufeff")
                row = json.loads(text)
                if isinstance(row, dict) and text.count('":') != len(row):  # A field can stand there twice.
                    json.loads(text, object_pairs_hook=_observation_fields)
            except ValueError:
                damaged = damaged or number
                continue
            if not isinstance(row, dict):
                damaged = damaged or number
            elif isinstance(row.get("unit"), str) and composed(row["unit"]) == unit:
                found = True
                if all(isinstance(row.get(key), str) for key in ("image", "status", "next")):
                    rows.append(row)
            elif isinstance(row.get("unit"), str) and isinstance(row.get("image"), str):
                others[row["unit"]] = row["image"]
    return entries and not found, rows, damaged, others


def close_label(unit: str, others: dict[str, str]) -> str | None:
    """Find an earlier label that may be the same one with a typo. Other numbers name another volume or year."""
    def numbers(label: str) -> list[str]:
        return re.findall(r"[0-9]+", label)

    asked = split_question(unit)[1]
    folded = {composed(label).casefold(): label for label in others if numbers(label) == numbers(unit) and split_question(label)[1] == asked}
    close = difflib.get_close_matches(composed(unit).casefold(), folded, 1, 0.9)
    return folded[close[0]] if close else None


def split_question(label: str) -> tuple[str, str]:
    """Split a label such as 'Mill, births 1872, search Lee' into the book and the question."""
    label = composed(label).casefold()
    starts = [match.start() for match in QUESTION.finditer(label)]
    return (label[:starts[-1]].rstrip(" ,;:(–—-"), label[starts[-1]:].strip(" ,;:()–—-")) if starts else (label, "")


def same_book(unit: str, others: dict[str, str]) -> tuple[str, bool, bool] | None:
    """Find an earlier label for the same book. Tell whether that is in doubt and whether several labels fit."""
    (book, question), found = split_question(unit), []
    for label in others:
        other, asked = split_question(label)
        if book and book == other and question != asked:
            # Roe and Rowe can be one question with a typo.
            doubt = bool(question and asked) and difflib.SequenceMatcher(None, question, asked).ratio() >= 0.9
            found.append((doubt, bool(asked), label))
        elif not question and not asked:
            short, long = sorted((book, other), key=len)
            rest = long[len(short):]
            # Without a number, 'Mill' is a place and no book. A number or a word such as 'bis' names another volume.
            if long.startswith(short) and rest[:1] in tuple(" ,;:(") and re.search(r"[0-9]", short) and not OTHER_BOOK.search(rest):
                found.append((True, False, label))
    if not found:
        return None
    doubt, _, label = min(found, key=lambda item: item[:2])
    return label, doubt, len(found) > 1


def other_logs(case: Path) -> list[str]:
    """Name files that look like a second copy of the scan log, as a sync service writes them."""
    try:
        names = sorted(p.name for p in case.iterdir() if p.suffix.lower() == ".jsonl" and "scan-log" in p.name.lower() and p.name != "scan-log.jsonl")
    except OSError:
        return []
    return [re.sub(r"[^\s()@]+@[^\s()@]+", "[hidden]", name) for name in names]


def frame_number(image: str) -> int | None:
    # Python refuses to read a number of thousands of digits.
    digits = image.lstrip("0") if image.isascii() and image.isdigit() else "x"
    return int(digits or 0) if len(digits) <= 18 and digits != "x" else None


def frames(image: str) -> list[str]:
    """Return the images that a label names: twelve for a contact sheet 001-012, two for a double page 008-009 or 9-10.

    Other numbers of unequal length name one image, because 3-12 may be image 12 of volume 3.
    """
    pair = GROUP.fullmatch(image)
    if pair and 0 < (more := int(pair[2]) - int(pair[1])) < LARGEST_GROUP and (
            len(pair[1]) == len(pair[2]) or more == 1 and not pair[1].startswith("0")):
        return [str(number).zfill(len(pair[1])) for number in range(int(pair[1]), int(pair[2]) + 1)]
    return [image]


def due_frame(row: dict, start: int | None = None, end: int | None = None, following: int | None = None) -> int | None:
    """Return the image that an entry names as the next one.

    A review from the last image to the first enters a group such as 011-020 at image 20. If images start to end came
    next, count from the side they came from. Inside the group, their own next image shows the direction.
    """
    group, own = frames(row["next"]), frame_number(frames(row["image"])[0])
    first, last = frame_number(group[0]), frame_number(group[-1])
    if first == last:
        return first
    if start is not None and start > last:
        return first
    if start is not None and end < first:
        return last
    if start is not None and following is not None:
        return last if following < start else first
    return last if own is not None and own > last else first


def single_images(rows: list[dict]) -> list[dict]:
    """Split each entry for a group into one entry per image, without its year, because that belongs to one unknown image."""
    split = []
    for row in rows:
        images, due = frames(row["image"]), due_frame(row)
        if len(images) == 1:
            split.append(row)
            continue
        if due is not None and due < int(images[0]):  # A review from the last image to the first.
            images.reverse()
        shared = {key: value for key, value in row.items() if key != "year"}
        split += [{**shared, "image": image, "next": then} for image, then in zip(images, [*images[1:], row["next"]])]
    return split


def group_note(rows: list[dict], image: str) -> str:
    """Tell once per unit how a label such as 001-012 counts."""
    pair, images = GROUP.fullmatch(image), frames(image)
    if not pair or int(pair[1]) >= int(pair[2]) or any(
            GROUP.fullmatch(row["image"]) and (len(frames(row["image"])) > 1) == (len(images) > 1) for row in rows):
        return ""
    if len(images) > 1:
        return (f"Image {image} counts as {len(images)} images, {images[0]} to {images[-1]}. If it names one image, "
                f"correct its label in the log, such as img {image}.")
    return (f"Image {image} counts as one image. If it names a group, log it in groups of at most {LARGEST_GROUP} images "
            "whose first and last number have the same length, such as 001-012.")


def year_label_note(labels: list[str]) -> str:
    names = ", ".join(labels[:3]) + (", ..." if len(labels) > 3 else "")
    several = len(labels) > 1
    return (f"{'These labels are no plain numbers' if several else 'This label is no plain number'}, so --find-year cannot use "
            f"{'their years' if several else 'its year'}: {names}. For --find-year, log images under the viewer's image number alone, such as 12.")


def page_key(label: str) -> list[str]:
    """Give one key to 14v, 14 V, f. 14v and fólio 14 verso."""
    parts = re.findall(r"\d+|[^\W\d_]+|[^\w\s.]|_", composed(label).casefold())
    if len(parts) > 1 and parts[0] in LEAF_WORDS and parts[1].isdigit():
        del parts[0]
    return [*parts[:-1], parts[-1][0]] if len(parts) == 2 and parts[0].isdigit() and parts[1] in ("recto", "verso") else parts


def page_place(label: str) -> int | None:
    """Return the place of a page such as 14v in the order of the leaves: 14r is 28 and 14v is 29."""
    side = SIDE.fullmatch(label)
    return 2 * int(side[1]) + (not side[2]) if side else None


def folio_notes(rows: list[dict], entry: dict, check_year: bool) -> list[str]:
    """Compare a page such as 14v with the earlier pages of its unit. Return nothing if the last entry has another form."""
    place, own, due = page_place(entry["image"]), page_place(rows[-1]["image"]), page_place(rows[-1]["next"])
    if None in (place, own, due):
        return []
    notes = []
    following = page_place(entry["next"])
    if own < due < place and not (entry.get("year") and entry["status"] == "triaged") and not (following is not None and following <= due):
        seen = {page for row in rows if (page := page_place(row["image"])) is not None and due <= page < place}
        if due not in seen:
            gaps = [[f"{int(page) // 2}{'rv'[int(page) % 2]}" for page in gap] for gap in unlogged_ranges((due, place - 1, 0), seen)]
            names = ", ".join(first if first == last else f"{first} to {last}" for first, last in gaps[:3]) + (", ..." if len(gaps) > 3 else "")
            notes.append(f"No entry yet for page{'s' if gaps[0][0] != gaps[-1][1] else ''} {names}. The last entry named {rows[-1]['next']} "
                         "as the next page. Log what you skipped, or go back to it.")
    if check_year:
        notes += year_notes(rows[-200:], entry, place, page_place)  # Reading all labels of a long log would slow each save.
    return notes


def other_spelling(image: str, latest: dict[str, str]) -> str | None:
    """Find an earlier label that may name the same page as a new one, an open page first."""
    key = page_key(image)
    # The number alone is an image of the viewer, but 'f. 14' is a leaf of the book.
    if composed(image) in latest or frame_number(image) is not None or not key:
        return None
    same = [label for label in latest if frame_number(label) is None and page_key(label) == key]
    return next((label for label in same if latest[label] != "read"), same[-1] if same else None)


def folio_note(rows: list[dict], image: str) -> str:
    """Find an open image whose last note starts its locator with the folio that a new label names, such as f. 4."""
    key = page_key(image)
    if frame_number(image) is not None or not key or not key[0].isdigit() or len(key) > 2:
        return ""
    latest = {composed(frame): row for row in rows for frame in frames(row["image"])}
    for row in latest.values():
        if row["status"] != "read" and all(latest[composed(frame)] is row for frame in frames(row["image"])) and isinstance(row.get("note"), str) and (named := compiled(FOLIO).search(row["note"][:200])):
            # The second leaf of 'f. 3v-4r' belongs to the same image.
            leaves = [named[1], re.sub(r"^\D+", "", named[2] or "")]
            if any(page_key(leaf) == key for leaf in leaves) and frame_number(frames(row["image"])[0]) is not None:
                return "" if any(page_key(other["image"]) == key for other in rows) else (f"Image {row['image']} is still open ({row['status']}) and its note names {image}. If it is the same page, "
                        f"log the result under {row['image']}.")
    return ""


def same_image(first: str, second: str) -> bool:
    """Tell whether two labels name one image or page, such as 003 and 3, or 14v and f. 14V. Leaf f. 14 is not image 14."""
    if composed(first) == composed(second):
        return True
    numbers = frame_number(first), frame_number(second)
    if None in numbers:
        return numbers == (None, None) and bool(page_key(first)) and page_key(first) == page_key(second)
    return numbers[0] == numbers[1]


def only_to_user(text: str) -> bool:
    """Tell whether the text gives the user a plain result and does nothing else."""
    return bool(compiled(TO_USER).fullmatch(text))


def changes_later(step: str, strict: bool, site: bool = True) -> bool:
    """Tell whether a step that starts with reading goes on to change a site, to reach a person or to pay. A strict check also asks about a later part with an unknown start.

    Without a tree site in the step, only the words of other languages than English count, but from the first word on.
    """
    change_forms, send_forms, step_words = step_forms()
    if not strict and step_words.isdisjoint(re.findall(r"[^\W\d_]+", step.casefold())):
        return False
    places = list(STEP_WORD.finditer(step))
    words = [place[0].casefold() for place in places]
    trying = bool(re.match(r"(?:please\s)?(?:use|try|go|switch|return|usar|utilizar|utiliser|usare)\s", step, re.I))  # Such a start says little, so each word of change asks.
    listing = bool(re.match(r"(?:please\s)?(?:show|list)\s", step, re.I))  # 'List the facts to add' adds nothing.

    def asks(change: tuple[str, int, int], following: int, other: int) -> bool:
        kind, begin, at = change
        stop = following if following > at else other
        while stop - 1 > at and words[stop - 1] in JOINS:
            stop -= 1
        stop = next((place for place in range(at + 1, min(stop, at + 60)) if words[place] in (",", ";")), min(stop, at + 60))
        start, end = places[at].start(), places[stop].start() if stop < len(words) else len(step)
        part = step[start:min(end, start + 300)].rstrip()
        clause = step[max(places[begin].start(), start - 300):start].casefold() + part.casefold()
        if kind == "send":
            quiet = compiled(USER_ABROAD).fullmatch(part) and (site or not compiled(COSTS).match(part)) or words[at] == "log" and AT_HOME.search(part) or compiled(QUIET_ABROAD).fullmatch(part) or (
                at + 1 == stop and compiled(QUIET_VERB_LAST).fullmatch(clause.strip()))
            if quiet and stop < len(words) and words[stop] in JOINS:  # 'ao utilizador, à prima' has a second receiver.
                then = next((place for place in range(stop, len(words)) if words[place] not in JOINS and words[place] not in FILLERS), None)
                quiet = then is None or words[then] in step_words or any(compiled(start).match(step, places[then].start()) for start in (LOCAL_START, PLAIN_START.pattern, READING_START, LISTING))
        elif kind == "change" and not site:
            clause = compiled(VILLAGE + r"|(?<!\w)a\s(?=[áa]rvore)").sub("", clause)  # 'a árvore' has an article and no preposition.
            home = compiled(HOME_ABROAD).search(clause)
            online = compiled(r"(?<!\w)perfi(?:l|s|les)(?!\w)|(?<!\w)profil\w{0,3}(?!\w)").search(clause) or compiled(INTO_TREE).search(clause)
            quiet = compiled(FROM_SITE).match(part.casefold()) or (
                home and not online and not compiled(STORE_ABROAD).search(clause) if compiled(PUBLISHING).match(words[at]) or "hoch" in words[at:stop]
                else not online and (home or not compiled(REMOTE).search(clause)))
        elif kind == "change":
            quiet = compiled(HOME_ABROAD).search(clause) and not compiled(REMOTE).search(clause) and not (
                compiled(UPLOADS).match(words[at]) and compiled(STORE_ABROAD).search(clause)) or compiled(FROM_SITE).match(part.casefold())
        elif kind == "keep" or words[at] == "write" and compiled(INTO_TREE).search(part):
            quiet = AT_HOME.search(part) or compiled(HOME_ABROAD).search(clause) or not (
                compiled(INTO_TREE).search(clause) or re.search(r"\s(?:it|them|these|those|all|everything|changes)\s(?:online|there)(?!\w)", part, re.I) or strict and re.search(r"\sto\s(?!GEDCOM|Obsidian|Downloads|Documents|Desktop)[^\W\d_a-zа-я]", part))
        elif kind == "add":
            goal = compiled(SOURCE + (r"\w{1,20}" if words[at] in LEAVING else STORE)).sub(" ", part) if words[at] in LEAVING or words[at] in PLACING else part
            quiet = AT_HOME.search(goal) and not (words[at] in LEAVING and ON_TREE_SITE.search(part)) or only_to_user(part) or compiled(WRITE_FILE).match(part)
        else:
            person = OUTSIDE.search(part) or part[len(words[at]):].lstrip()[:1].isupper()
            quiet = only_to_user(part) or SORTING.match(part) or not person and LOCAL_STEP.match(part) or not (
                APPROVAL.match(part) or person and (ASKING.match(part) or REQUEST.match(part)))
        return not quiet or kind in ("add", "keep") and bool(compiled(ALSO_TREE).match(step, home.end()) if (home := AT_HOME.search(step, start, start + 300)) else False)

    def starts_quietly(at: int, word: str) -> bool:
        joint, start = words[at - 1], places[at].start()
        # A sentence starts with a capital, also if its first word is a verb. 'St. Mary' starts none.
        sentence = joint in (".", ";", "?", "!", "\n") and not (joint == "." and re.search(r"(?<![^\W_])(?:[A-ZÀ-Ž]\w{0,2}|no|nr|vol|fol|pp?|f|ca?)$", step[max(0, start - 8):places[at - 1].start()]))
        return bool(
            word in JOINS or word in FILLERS or word in QUIET_WORDS or word in NEGATIONS or not sentence and step[start].isupper() and not places[at][0][1:].isupper()
            or word in step_words and word != "set" and (word not in SAVING or word in KEEPING)  # The rest of the rule judges it.
            or joint == "i" and word.endswith("i")  # 'i matrimoni' in Italian
            or joint == "to" and words[max(0, at - 2)] in ("user", "which", "what", "how")
            or RECORD_KIND.match(word) or PLAIN_START.match(step, start) or compiled(READING_START).match(step, start) or compiled(LISTING).match(step, start))

    counted = acting_words(step, places, words, change_forms | send_forms) if not site else None
    acts = 0
    found = None  # The last change: its kind, the first word of its part of the step, and its own word.
    for at, word in enumerate(words):
        if strict and at and (words[at - 1] in JOINS or words[at - 1] in FILLERS) and not starts_quietly(at, word):
            return True
        if word not in step_words or counted is not None and at not in counted:
            continue
        acts += 1
        if acts > 100:  # No plain reading step has so many, and each one takes time.
            return True
        before = at - 1
        while before > max(0, at - 4) and words[before] in FILLERS:
            before -= 1
        last, then = words[before] if at else "", words[at + 1] if at + 1 < len(words) else ""
        if last in NEGATIONS or at and words[at - 1] in NEGATIONS or then in NOTHING:
            continue
        if trying and (word in ACTIONS and last != "the" or word in ADDING):
            return True
        begin = at
        while begin and at - begin < 40 and words[begin - 1] not in JOINS:
            begin -= 1
        joined = last in JOINS and not (last in NEW_SIGNS and last != ":" and then == "of") and not (listing and last == "to")
        opening = next((near for near in words[begin:at] if near not in FILLERS), "") if begin else ""
        if opening in CONDITIONS and last not in QUIET_WORDS:  # 'and if found attach it'
            joined = True
        near = [*words[max(begin, at - 4):at], *takewhile(lambda near: near not in JOINS, words[at + 1:at + 5])]
        if word in GERMAN_NOUNS and places[at][0][0].isupper() and not places[at][0].isupper() and (
                site or at or len(places) > 1 and (compiled(LOCAL_START).match(step, places[1].start()) or re.match(r"[a-zäöüß]+en\.?$", places[-1][0]))):  # 'Schreiben lesen' reads a letter.
            continue
        if word.startswith("ordina") and compiled(LOCAL_START).match(step, places[at].start()):  # 'Ordina le foto per data' sorts.
            continue
        if word == "вышли" and at and words[at - 1] not in JOINS:  # 'когда дочери вышли замуж'
            continue
        name = at > 0 and places[at][0][0].isupper() and (words[at - 1] in IN_PLACE or words[at - 1] in OF_PLACE) and not step.isupper()
        if not site:
            if compiled(ACCEPTING).match(word) or any(words[place] in USER_NAMES and words[place + 1] in USER_ACTS for place in range(max(0, at - 4), at - 1)):
                continue  # 'pedir ao utilizador para enviar' leaves the act to the user.
            joined = joined or not at and then not in ("de", "d", "di", "del", "do", "da", "des", "du")  # 'Paga la tasa', but not 'Compra de 1850'
        ahead = words[at + 1:at + 41] if word in LOADING else []
        ahead = ahead[:next((place for place, near in enumerate(ahead) if near in (",", ";", ".")), len(ahead))]
        if name and (word in send_forms or word in change_forms):
            continue
        if any(near == "ein" and (place + 1 == len(ahead) or ahead[place + 1] in JOINS) for place, near in enumerate(ahead)) or word in send_forms or word in JOINED_ASKS and joined or word in PAIRS and then in PAIRS[word].split() and (joined or word not in ("log", "sign")):
            kind = "send"
        elif "hoch" in ahead or word == "laden" and last == "hoch" or word in change_forms or word in JOINED_ABROAD and joined:
            kind = "change"
        elif not site:
            continue
        elif word in JOINED_CHANGES and joined or word == "set" and joined and "as" in near or word in ADDING and last not in ("the", "a", "an", "of") or (
                word in SAVING and "list" not in near and any(map(compiled(CHANGES).fullmatch, near))):
            kind = "add"
        elif word in JOINED_SENDS and joined and not (last == "to" and words[before - 1] == "user"):  # 'Ask the user to send it'
            kind = "ask"
        elif word in KEEPING:
            kind = "keep"
        else:
            continue
        if found and asks(found, begin, at):
            return True
        found = kind, begin, at
    return bool(found) and asks(found, len(words), len(words))


def needs_approval(step: str) -> bool:
    step = composed(step)
    if only_to_user(step) and not OUTSIDE.search(step) and not ON_TREE_SITE.search(step):
        return False
    if TREE_CHANGE.match(step):
        return True
    if (invited := INVITE.match(step)) and step[invited.end():][:1].isupper():
        return True
    if ON_TREE_SITE.search(step):
        written = compiled(WRITE_FILE).match(step)
        plain = PLAIN_START.match(step) or LOCAL_STEP.match(step)
        if not (plain or compiled(READING_START).match(step) or written and not ON_TREE_SITE.search(step, written.end())) or changes_later(step, not plain):
            return True
    elif changes_later(step, False, site=False) or sends_later(step):
        return True
    acts = APPROVAL.match(step)
    if not (acts or REQUEST.match(step) or ASKING.match(step)):
        return False
    outside = OUTSIDE.search(CLAUSE_END.split(step, maxsplit=1)[0])
    return bool((acts or outside) and not SORTING.fullmatch(step) and (outside or not LOCAL_STEP.match(step)))


def plain_by_form(step: str) -> bool:
    """Tell whether the whole step has one of the fixed plain forms."""
    return bool(compiled(READING_ON).fullmatch(composed(step)) or LOCAL_STEP.fullmatch(step) or only_to_user(composed(step)))


def stays_plain(step: str) -> bool:
    """Tell whether each sentence and clause of a step is plain by itself. One other part keeps the word about approval."""
    if len(step) > 600:
        return False
    parts = [part for text in PART_SIGN.split(step) if (part := text.strip())]
    return bool(parts) and all((len(parts) == 1 or part[0].isalpha()) and (plain_by_form(part) or stays_local(part)) for part in parts)


def stays_local(step: str) -> bool:
    """Tell whether one clause only reads here or reports to the user. It must start with a known word for that and hold known words alone, without an act, a cost, a site or a receiver."""
    if len(step) > 600 or ON_TREE_SITE.search(step) or compiled(COSTLY).search(step):
        return False
    step = compiled(WITH_USER).sub(" ", compiled(r"(?<!\w)(?:archive\s)?visit\slists?(?!\w)").sub("list", step))
    if not step[:1].isalnum() or not compiled(LOCAL_START).match(step) or compiled(RECEIVER).search(step) or (
            compiled(TOGETHER).search(step) and not re.match(r"(?:please\s)?(?:compar|confront|vergleich)", step, re.I)):
        return False
    places = list(STEP_WORD.finditer(step))
    words = [place[0].casefold() for place in places]
    if compiled(SHOWING).match(step) and (OUTSIDE.search(step) or not PERSONS.isdisjoint(words)):  # 'Show the parents the list'
        return False
    acts, start, named = step_forms()[2] - {"make"}, 0, False
    for at, (word, place) in enumerate(zip(words, places)):
        name = at > 0 and place[0][0].isupper() and (words[at - 1] in IN_PLACE or words[at - 1] in OF_PLACE or words[at - 1] == "for" and re.match(r"(?:please\s)?(?:search|look|check)\s", step, re.I))
        # 'Search for Rosa Mill': a second name may end the clause, but no verb may.
        name = name or named and at == len(words) - 1 and place[0][0].isupper() and word not in acts and not re.match(APPROVAL.pattern + r"|(?:ask|ring|fax|text|tell|give|write|update|request)(?!\w)", word, re.I)
        named = bool(name)
        if name and (words[at - 1] not in ("no", "na") or word not in acts):
            continue
        if word in acts and not word.startswith("ordina"):
            return False
        if place.start() < start or word in JOINS or word in FILLERS or word in QUIET_WORDS:
            continue
        if known := compiled(LOCAL_START).match(step, place.start()):
            start = known.end() if word != "make" else place.end()
        elif not RECORD_KIND.match(word) and not ((known := compiled(LOCAL_THINGS).match(step, place.start())) and known.end() >= place.end()):
            return False
    return True


def acting_words(step: str, places: list[re.Match[str]], words: list[str], forms: set[str]) -> set[int]:
    """Return the places of the words that can be the verb of their part of the step.

    In a part that starts with a reading or noting verb, each other word is an object or a place. A part without such a start
    can hold its verb anywhere, as in 'die Gebühr bezahlen', unless it only goes on with the list of a reading part.
    """
    counted: set[int] = set()
    at, reading = 0, False
    while at < len(words):
        signs = set()
        while at < len(words) and (words[at] in JOINS or words[at] in FILLERS):
            signs.add(words[at])
            at += 1
        end = next((place for place in range(at, len(words)) if words[place] in JOINS), len(words))
        if at == end:
            continue
        word, start = words[at], places[at].start()
        # 'Zahlen sortieren' sorts numbers.
        if not (word in GERMAN_NOUNS and end - at > 1 and any(compiled(verbs).match(step, places[end - 1].start()) for verbs in (LOCAL_START, NOTING))):
            counted.add(at)
        known = compiled(LOCAL_START).match(step, start) or compiled(NOTING).match(step, start)
        # German puts the verb last: 'das Kirchenbuch Senden lesen'.
        known = known or words[end - 1].endswith("en") and (compiled(LOCAL_START).match(step, places[end - 1].start()) or compiled(NOTING).match(step, places[end - 1].start()))
        goes_on = reading and word not in forms and word not in ("a", "à", "al", "ao", "au", "alla") and (word not in ("quando", "cuando", "quand", "wenn", "wann", "когда", "коли", "kiedy") or signs <= {","}) and signs.isdisjoint(SENTENCE | THEN) and (
            word in QUIET_WORDS or word in CLAUSES or places[at][0][0].isupper() or RECORD_KIND.match(word) or compiled(LOCAL_THINGS).match(step, start))
        if goes_on:
            # 'Lesen und die Gebühr bezahlen'
            if word not in CLAUSES and words[end - 1].endswith("en") and words[end - 2] not in IN_PLACE and (places[end - 1][0][0].islower() or word in ("die", "das", "den", "dem", "der", "ein", "eine", "einen")):
                counted.add(end - 1)
        elif not known:
            counted.update(range(at, end))
        counted.update(place for place in range(at + 1, end) if words[place - 1] in PURPOSE)  # 'Abrir a página para pagar'
        reading = bool(known or goes_on)
        at = end
    return counted


def sends_later(step: str) -> bool:
    """Tell whether a later part of an English step pays, orders, sends or publishes, as in 'Read the book, then pay the fee'."""
    places = list(STEP_WORD.finditer(step[:20_000]))
    begins = False
    for place in places:
        word = place[0].casefold()
        if word in JOINS:
            begins = word != "to"
        elif word not in FILLERS:
            part = step[place.start():place.start() + 400]
            if begins and (ONLINE_CHANGE.match(part) or APPROVAL.match(part) and not (
                    NOUN_PAIR.match(part) or LOCAL_STEP.match(part) or SORTING.match(part) or only_to_user(CLAUSE_END.split(part, maxsplit=1)[0].strip()))):
                return True
            begins = False
    return False


def approval_advice(step: str) -> str:
    """Return the word about approval for a step that is neither a clear request to others nor plain local reading. Where needs_approval() holds, the question to the user replaces it."""
    if is_image_label(step) or plain_by_form(step) or (
            (SORTING.fullmatch(composed(step)) or stays_plain(composed(step))) and not needs_approval(step)):
        return ""
    return "Get the user's approval before you send, pay or upload."


def book_label(unit: str) -> str:
    """Return a unit label without the question at its end."""
    return QUESTION.split(re.sub(r"family\ssearch", "familysearch", composed(unit).casefold()), maxsplit=1)[0]


def names_end(step: str, unit: str = "") -> bool:
    """Tell whether a step says that the pages, or the search, are over. The end of one kind of record counts only if the unit label names that kind alone."""
    end = ENDING.fullmatch(composed(step.strip()))
    if not end or GOING_ON.search(end["rest"] or ""):
        return False
    if not any(value for name, value in end.groupdict().items() if name not in ("rest", "search")):
        return True
    label = book_label(unit)
    kinds = list(islice(RECORD_KIND.finditer(label), 2))
    if end["rest"] or len(kinds) != 1 or RECORD_KIND.search(step).lastgroup != kinds[0].lastgroup:
        return False
    return bool(AFTER_KIND.fullmatch(label, kinds[0].end())) and not JOINED_KIND.search(label[:kinds[0].start()][-20:])


def step_done(row: dict) -> bool:
    return "then" in row and "stop_after" not in row and str(row["then"]).casefold() == "done"


def ending(rows: list[dict]) -> str:
    """Return the next step of the newest entry if it says that the pages are over. An entry that only marks a step as done can name any next step."""
    for row in reversed(rows):
        if names_end(row["next"], row["unit"]):
            return row["next"]
        if not step_done(row) or due_frame(row) is not None:
            return ""
    return ""


def search_ended(step: str) -> bool:
    """Tell a search that is over, as in 'search finished', from a book without more pages."""
    return bool((end := ENDING.fullmatch(composed(step.strip()))) and end["search"])


def planned_note(case: Path) -> str:
    """Count the rows of online-changes.md that wait for a yes, without their content. The last cell of a row holds its state."""
    try:
        text = (case / "online-changes.md").read_text(encoding="utf-8-sig", errors="replace")
    except FileNotFoundError:
        return ""
    except (OSError, ValueError):
        return "online-changes.md cannot be read. Open it and look for planned rows."
    count, fence = 0, ""
    parts = text.split("<!--")  # A comment shows nothing to the user.
    for line in "".join([parts[0], *(part.split("-->", 1)[-1] for part in parts[1:])]).splitlines():
        line = line.strip()
        if mark := re.match(r"`{3,}|~{3,}", line):
            if not fence or mark[0].startswith(fence):
                fence = "" if fence else mark[0]
        elif not fence and (line.startswith("|") or line.count("|") > 1):
            state = re.split(r"(?<!\\)\|", re.sub(r"(?<!\\)\|$", "", line))[-1].strip(" \t*_`").casefold()
            # 'planned, approved 3 May' has its answer.
            count += bool(re.match(r"planned(?!\w)", state)) and not re.search(r"(?<!\w)(?<!not )(?<!not yet )(?:approved|refused|saved|read back)(?!\w)", state)
    return f"online-changes.md has {count} planned row{'s' if count > 1 else ''}: show {'them' if count > 1 else 'it'} and ask once." if count else ""


def end_text(point: dict) -> str:
    """Say that the book or the search ended or that the stop point is reached, and name the step to take."""
    searched = point.get("search_ended")
    text = f"{'The search ended' if searched else 'The book ended' if point.get('ended') else 'Stop point reached'} after {point['logged']} image{'s' if point['logged'] > 1 else ''}"
    if point.get("done"):
        return f"{text}{'.' if searched else ', and the agreed step is done.'}"
    if searched:
        return f"{text}. If it found no answer, see the agreed step under 'stop_point' in --resume. Else close it with --then done."
    step = str(point["then"])
    if needs_approval(step):
        return f"{text}. Ask the user to approve this step now: {step}"
    return f"{text}. Do this now: {step}\n{approval_advice(step)}".rstrip("\n")


def after_pause(row: dict) -> int | None:
    """Return the number behind the last image if its next step is a pause in words, such as 'stop for today'. A number, an end or another book is another plan."""
    step = composed(row["next"]).strip()
    if row["status"] == "triaged" or any(map(str.isdigit, step)) or ENDING.fullmatch(step) or len(step) > 200 or not compiled(PAUSE).search(step) or compiled(NEW_BOOK).search(step) or needs_approval(step):
        return None
    last = frame_number(frames(row["image"])[-1])
    return None if last is None or last >= 999_999 else last + 1


def next_image(rows: list[dict], image: str, status: str) -> str | None:
    """Name the image after this one for a save without --next.

    An open image that is opened again returns to the place where the reading stands. For an image that is read, a triaged
    image counts as not opened yet. The first image read after a date search goes on upward.
    """
    if status == "triaged" or not rows:
        return following_image(rows, image)
    images, last, latest = frames(image), rows[-1], {}
    # A plain run needs no look at the other entries.
    if last["status"] != "triaged" and last["next"] == image and (plain := following_image(rows, image)):
        return plain
    for row in rows:
        latest.update(dict.fromkeys(map(frame_number, frames(row["image"])), row["status"]))
    if all(latest.get(frame_number(frame)) in ("partial", "unreadable", "blocked", "skipped") for frame in images):
        due = [frame_number(frame) for frame in frames(last["next"])]
        if None not in due and all(latest.get(number, "triaged") == "triaged" for number in due):
            return last["next"]
    number, group = frame_number(image), frames(last["image"])
    opened = [row for row in rows if row["status"] != "triaged"]
    if len(rows) > 1 and due_frame(last) not in (None, frame_number(images[0])):
        return None
    if last["status"] != "triaged":
        if due_frame(last) is None:
            if (due := after_pause(last)) is None or due != frame_number(images[0]):
                return None
            opened = [*opened[:-1], {**last, "next": images[0]}]
        return following_image(opened, image, passed=latest.keys())
    first, end = frame_number(group[0]), frame_number(group[-1])
    # The page before the last one can lead up or down, and so can the last page of a sheet.
    if number is None or due_frame(last) != number or first is None or number == first - 1 or number == end + 1 and number + 1 in latest or len(group) > 1 and number == end or any(
            frame_number(row["image"]) == number for row in rows):
        return None
    return following_image([], image, taken={frame_number(frame) for row in opened for frame in frames(row["image"])})


def following_image(rows: list[dict], image: str, passed: Collection[int] = (), taken: Collection[int] = ()) -> str | None:
    """Name the image, or the double page, after this one. Return None if it is a guess, or if one of the two has an entry.

    The last entry must have named this image, without an unlogged image between them, or must be its only neighbour so far. The images in `passed` and `taken` have an entry too.
    """
    images, before, step = frames(image), image, 1
    number, size = frame_number(images[0]), len(images)
    logged = {frame_number(frame) for row in rows for frame in frames(row["image"])}.union(taken)
    if rows:
        group = frames(rows[-1]["image"])
        before = group[-1]
        last, due = frame_number(before), due_frame(rows[-1])
        if None in (number, last, due) or number == last or rows[-1]["status"] == "triaged":
            return None
        step = 1 if number > last else -1
        if step < 0 and size + len(group) > 2:
            return None
        if due == number:
            if any(between not in logged and between not in passed for between in range(last + step, number, step)):
                return None
        elif size + len(group) > 2 or len(rows) > 1 or abs(number - last) != 1 or abs(due - last) != 1:  # A turn against the plan. Only the second entry can still set the direction.
            return None
    elif size > 1:
        return None
    if number is None or number > 999_999:  # A longer number is the time of a photo or an ID.
        return None
    then = number + step * size
    width = len(images[0]) if "0" in (image[0], before[0]) else 0
    label = str(then).zfill(width)
    # Without a zero in sight, nobody knows whether 99 or 099 stands before 100.
    if then < 1 or width and len(before) != width or len(label) < len(images[0]) or not logged.isdisjoint((*range(number, number + size), *range(then, then + size))):
        return None
    if size > 1:
        pair = GROUP.fullmatch(image)
        label += image[pair.end(1):pair.start(2)] + str(then + size - 1).zfill(width)
    return label


def dated_only(rows: list[dict]) -> dict[str, str]:
    """Return the images that were opened only to read their date, for --find-year. Any other status keeps an image open."""
    dated: dict[str, str] = {}
    for row in rows:
        if row["status"] == "triaged":
            if type(row.get("year")) is int and len(frames(row["image"])) == 1:
                dated[composed(row["image"])] = row["image"]
            elif "year" in row or not step_done(row):  # A mark on a finished step repeats the entry without its year.
                for image in frames(row["image"]):
                    dated.pop(composed(image), None)
    others = {row["image"] for row in rows if row["status"] != "triaged"} if dated else set()
    for label in [*(dated.keys() & others), *filterfalse(str.isdigit, others)]:
        for image in frames(label):
            dated.pop(composed(image), None)
    return dated


def lowest_open(rows: list[dict], image: str) -> str:
    """Name the first numbered image, other than this one, that is not fully read or that the log passed over."""
    own, dated = {frame_number(frame) for frame in frames(image)}, dated_only(rows)
    latest = {frame_number(frame): (frame, row["status"]) for row in rows for frame in frames(row["image"])}
    left = [frame for number, (frame, status) in latest.items() if number is not None and status != "read" and composed(frame) not in dated] + [
        first for first, _ in skipped_ranges(rows)]
    return min((frame for frame in left if frame_number(frame) not in own), key=int, default="")


def triaged_before(rows: list[dict], limit: int) -> set[str]:
    """Return the images that were only triaged before the entry with the limit. They count once somebody opens them for reading."""
    early = {composed(image) for row in rows[:limit] if row["status"] == "triaged" for image in frames(row["image"])}
    if early:
        counted = {row["image"] for row in rows[:limit] if row["status"] != "triaged"}.union([row["image"] for row in rows[limit:]])
        early -= counted  # Most labels are plain numbers, which name themselves.
        if early and not "".join(counted).isdecimal():
            early.difference_update(composed(image) for label in counted if not label.isdecimal() for image in frames(label))
    return early


def stop_point(rows: list[dict]) -> tuple[dict, dict] | None:
    """Count the images of one unit against its latest limit. Return the stop point and the counts by last status."""
    limit, done = None, False
    for at, row in zip(range(len(rows) - 1, -1, -1), reversed(rows)):
        if type(row.get("stop_after")) is int:
            limit = row
            break
        done = done or step_done(row)
    if limit is None:
        return None
    images = {composed(image): row["status"] == "read" for row in rows for image in frames(row["image"])}
    if early := triaged_before(rows, at):
        images = {image: read for image, read in images.items() if image not in early}
    read, dated, end = sum(images.values()), len(dated_only(rows).keys() - early), ending(rows)
    return ({"after": limit["stop_after"], "logged": len(images), "reached": len(images) >= limit["stop_after"],
             "then": limit.get("then"), **({"done": True} if done else {}),
             **({"ended": True} if len(images) < limit["stop_after"] and end else {}), **({"search_ended": True} if search_ended(end) else {})},
            {"read": read, "pending": len(images) - read - dated, **({"dated_only": dated} if dated else {}), **({"triaged_before": len(early)} if early else {})})


def open_images(rows: list[dict], counted: bool = False) -> str:
    """Name up to five images that are not fully read, each with its last status. With `counted`, leave out those that do not count toward the limit."""
    dated = dated_only(rows).keys() | (triaged_before(rows, max(at for at, row in enumerate(rows) if type(row.get("stop_after")) is int)) if counted else set())
    latest = {composed(image): (image, row["status"]) for row in rows for image in frames(row["image"])}
    left = [f"{image} ({status})" for key, (image, status) in latest.items() if status != "read" and key not in dated]
    return ", ".join(left[:5]) + (", ..." if len(left) > 5 else "")


def image_gaps(rows: list[dict], start: int, end: int, image: str) -> tuple[str, bool]:
    """List the images without an entry from start to end, padded like the given one, and tell whether there are several."""
    seen = {frame for row in rows if (frame := frame_number(row["image"])) is not None and start <= frame <= end}
    gaps = unlogged_ranges((start, end, len(image) if image.startswith("0") else 0), seen)
    names = ", ".join(first if first == last else f"{first} to {last}" for first, last in gaps[:3])
    return names + (", ..." if len(gaps) > 3 else ""), bool(gaps) and gaps[0][0] != gaps[-1][1]


def runs_backward(row: dict) -> bool:
    """Tell whether an entry names an image shortly before its own as the next one. A longer way back ends a detour."""
    number, due = frame_number(row["image"]), due_frame(row)
    return number is not None and due is not None and 0 < number - due <= FAR


def fills_gap(earlier: dict | None, row: dict, number: int, top: int) -> bool:
    """Tell whether an image after this entry goes back up to a gap, in a review from the last image to the first.

    An image above `top`, the highest one so far, fills no gap.
    """
    last, before = frame_number(row["image"]), frame_number(earlier["image"]) if earlier else None
    return before is not None and runs_backward(row) and before > last and last < number <= top


def label_years(unit: str) -> tuple[float, float] | None:
    """Return the first and last year that a unit label names. An open side is infinite. Return None in doubt."""
    low, high = [], []
    for match in LABEL_YEAR.finditer(unit[:500]):
        before = unit[max(0, match.start() - 20):match.start()]
        if not match[3] and LABEL_NUMBER.search(before):
            continue
        if LABEL_ABOUT.search(before):
            return None
        start = end = int(match[1])
        if match[2]:
            end += 9
        elif match[3]:
            end = int(match[3] if len(match[3]) == 4 else match[1][:2] + match[3])
            if end < start:
                return None
        elif LABEL_SINCE.search(before) or re.match(r"\s?[-–—](?!\s?\w)", unit[match.end():match.end() + 3]):
            end = float("inf")
        elif LABEL_UNTIL.search(before):
            if not low:
                start = float("-inf")
            high = [min(value, end) if value == float("inf") else value for value in high]  # As in 'from 1870 to 1875'.
        low.append(start)
        high.append(end)
    return (min(low), max(high)) if low else None


def label_note(rows: list[dict], entry: dict) -> str:
    """Question a year that lies outside the years in the unit label. Years in its question can belong to a person."""
    span, year = label_years(book_label(entry["unit"])), entry["year"]

    def outside(value: object) -> bool:
        return type(value) is int and not span[0] - 2 <= value <= span[1] + 2

    if span is None or not outside(year):
        return ""
    low, high = span
    if low == high and any(outside(row.get("year")) for row in rows):
        return ""  # A single number may be no year of the records, so say it once.
    names = f"{low} to {high}" if float("-inf") < low < high < float("inf") else f"{high if low == float('-inf') else low}"
    return f"Image {entry['image']} is dated {year}, but the unit label names {names}. Read the date again."


def year_notes(rows: list[dict], entry: dict, number: int, place: Callable[[str], int | None]) -> list[str]:
    """Compare the year of an entry with the nearest dated images before and after it."""
    image, year = entry["image"], entry["year"]
    years = {frame: (row["image"], row["year"]) for row in rows
             if "year" in row and (frame := place(row["image"])) is not None}
    years = {frame: dated for frame, dated in years.items() if type(dated[1]) is int}
    below = max((frame for frame in years if frame < number), default=None)
    above = min((frame for frame in years if frame > number), default=None)
    against = [f"image {years[frame][0]} is dated {years[frame][1]}" for frame, wrong in (
        (below, below is not None and years[below][1] > year),
        (above, above is not None and years[above][1] < year)) if wrong]
    if against:
        return [f"Years run backward: image {image} is dated {year}, but {' and '.join(against)}. "
                "Read the dates again. A new section may start there."]
    if below is not None and year - years[below][1] >= LEAP and number - below < year - years[below][1]:
        return [f"Years leap ahead: image {image} is dated {year}, but image {years[below][0]} is dated {years[below][1]}. "
                "Read both dates again. A new section may start there."]
    return []


def save_notes(rows: list[dict], entry: dict) -> list[str]:
    """Compare a new entry with the earlier ones of its unit."""
    notes = []
    outside_label = label_note(rows, entry) if entry.get("year") else ""
    if outside_label:
        notes.append(outside_label)
    image, group = entry["image"], frames(entry["image"])
    number, end = frame_number(group[0]), frame_number(group[-1])
    if counted := group_note(rows, image):
        notes.append(counted)
    if entry.get("year") and frame_number(image) is None:
        dated = {composed(row["image"]) for row in rows if type(row.get("year")) is int}
        if len(dated - {composed(image)}) < 2:  # From two dates on, --find-year has an answer or names these labels.
            notes.append(year_label_note([image]))
    if entry["status"] == "read" and same_image(image, entry["next"]):
        notes.append(f"Image {image} is logged as read, but --next names the same image. Log it again with the right next image or step.")
    logged, rows = rows, single_images(rows)
    latest = {composed(row["image"]): row["status"] for row in rows}
    changed = [frame for frame in group if latest.get(composed(frame)) == "read" != entry["status"]]
    if changed:
        names, plural = ", ".join(changed[:3]) + (", ..." if len(changed) > 3 else ""), len(changed) > 1
        notes.append(f"Image{'s' if plural else ''} {names} {'were' if plural else 'was'} logged as read. "
                     f"{'They are' if plural else 'It is'} now {entry['status']}. Check the image number{'s' if plural else ''}.")
    if earlier := other_spelling(image, latest):
        notes.append(f"Image {image} is a new label. {earlier} is already logged as {latest[earlier]}. If it is the same page, "
                     + ("use that label from now on." if latest[earlier] == "read" else f"log it again as {earlier}. Until then, {earlier} stays pending."))
    elif leaf := folio_note(logged, image):
        notes.append(leaf)
    following, going_on = due_frame(entry), frames(entry["next"])
    # After a next step in words, such as 'folio 5', the user follows another plan.
    if number is not None and following is not None and following - end > FAR and entry["status"] != "triaged" and (
            not rows or due_frame(rows[-1]) is not None):
        left_out, several = image_gaps(rows, end + 1, following - 1, group[-1])
        if left_out:
            notes.append(f"--next {entry['next']} would leave out image{'s' if several else ''} {left_out}. Check --next. "
                         "If it is wrong, log this image again with the right one.")
    if number is None and rows:
        return notes + folio_notes(rows, entry, bool(entry.get("year")) and not outside_label)
    if not rows:
        return notes
    due = due_frame(rows[-1], number, end, following)
    # A year search jumps ahead to date one image, or names the way back.
    year_search = entry.get("year") and entry["status"] == "triaged"
    passed = None
    if due is not None and not number <= due <= end and not year_search and all(frame_number(row["image"]) != due for row in rows):
        filling = fills_gap(rows[-2] if len(rows) > 1 else None, rows[-1], number, max((n for row in rows if (n := frame_number(row["image"])) is not None), default=0))
        if due < number and not filling and not (following is not None and frame_number(going_on[0]) <= due):
            passed = due, number - 1
        elif number < due and runs_backward(rows[-1]) and not (following is not None and frame_number(going_on[-1]) >= due):
            passed = end + 1, due
    if passed:
        names, several = image_gaps(rows, *passed, group[0])
        notes.append(f"No entry yet for image{'s' if several else ''} {names}. The last entry named {rows[-1]['next']} as the next image. "
                     "Log what you skipped, or go back to it.")
    if entry.get("year") and not outside_label and len(group) == 1:
        notes += year_notes(rows, entry, number, frame_number)
    return notes


def skipped_ranges(rows: list[dict]) -> list[list[str]]:
    """List images without an entry that the log passed over: an entry named one of them next, but a later image came.

    A review that runs backward passes over images in the same way. In a run of images, a --next far ahead counts too.
    Images from the current next one onward may still follow, so they do not count.
    """
    rows = single_images(rows)
    seen = sorted({frame for row in rows if (frame := frame_number(row["image"])) is not None})
    current = due_frame(rows[-1])
    downward = runs_backward(rows[-1])
    passed = []

    def leave_out(start: int, end: int, label: str, backward: bool = False) -> None:
        if current is not None:
            start, end = (max(start, current + 1), end) if backward and downward else (start, min(end, current - 1))
        passed.append((start, end, len(label) if label.startswith("0") else 0))

    top = 0
    for earlier, row, later in zip([None, *rows], rows, rows[1:]):
        top = max(top, frame_number(row["image"]) or 0)
        number, following = frame_number(later["image"]), due_frame(later)
        due, padded = due_frame(row, number, number, following), frames(row["next"])[0]
        if due is None or number is None:
            continue
        if due < number and not fills_gap(earlier, row, number, top):
            leave_out(due, number - 1, padded)
        elif number < due and runs_backward(row):
            leave_out(number + 1, due, padded, backward=True)
        own = frame_number(row["image"])
        if own is not None and due == number and 0 < number - own <= FAR and following is not None and following - number > FAR \
                and later["status"] != "triaged" and "year" not in later:
            leave_out(number + 1, following - 1, later["image"])
    gaps, reached = [], -1
    for start, end, width in sorted(passed):
        start = max(start, reached + 1)
        if start <= end:
            gaps += unlogged_ranges((start, end, width), set(seen[bisect_left(seen, start):bisect_left(seen, end + 1)]))
            reached = end
    return gaps


def nearest_open(guess: int, low: int, high: int | None, closed: set[int]) -> int | None:
    """Return the image nearest to the guess that the viewer can show, or None."""
    for step in range(len(closed) + 1):
        for image in (guess + step, guess - step):
            if low <= image and (high is None or image <= high) and image not in closed:
                return image
        if guess - step < low and high is not None and guess + step > high:
            return None
    return None


def find_year(years: dict[str, int], target: int, pending: dict[str, str] | None = None,
              bounds: tuple[int, int, int] | None = None, unused: str = "") -> dict:
    """Estimate where a year starts from the nearest dated images. An error adds `unused`, the note on years without a place."""
    dated = sorted((int(image), image, year) for image, year in years.items())
    backward = [{a[1]: a[2], b[1]: b[2]} for a, b in zip(dated, dated[1:]) if b[2] < a[2]]
    if backward:
        return {"year": target, "image": None, "out_of_order": backward,
                "check": "Read these dates again. If a new section starts there, set --range to one section."}
    first, last = {}, {}
    for number, image, year in dated:
        first.setdefault(year, (number, image))
        last[year] = number
    if len(first) < 2:
        raise ValueError(f"Log --year on at least two images with different years first. {unused}".rstrip())
    known = sorted(first)
    after = next((i for i, year in enumerate(known) if year >= target), len(known) - 1)
    low, high = known[max(after, 1) - 1], known[max(after, 1)]
    start, end = first[low][0], first[high][0]
    guess = round(start + (target - low) * (end - start) / (high - low))
    floor = min(1, dated[0][0])
    # The undated images where the year can start, from bottom to top.
    bottom, top = floor, None
    if target > known[0]:
        bottom = last[max(year for year in known if year < target)] + 1
    if target <= known[-1]:
        top = first[known[after]][0] - 1
    if target in first:
        guess = first[target][0]
    elif target > low:
        guess = max(guess, bottom)
    if target not in first and top is not None:
        guess = min(guess, top) if bottom <= top else top + 1
    guess = max(guess, floor)
    width = max(len(image) if image.startswith("0") else 0 for _, image, _ in dated)

    def label(number: int) -> str:
        return str(number).zfill(width)

    closed = {frame: status for image, status in (pending or {}).items()
              if status in ("blocked", "unreadable") and (frame := frame_number(image)) is not None}
    low_end, high_end = bottom, top
    if bounds:
        low_end, high_end = max(bottom, bounds[0]), bounds[1] if top is None else top
    open_image = nearest_open(guess if target not in first else (bottom + top) // 2, low_end, high_end, set(closed))
    unopened = (f"Images {label(low_end)} to {label(high_end)} are" if high_end is not None and high_end > low_end
                else f"Image {label(low_end)} is")
    unopened += " logged as blocked or unreadable. Try another copy."
    extra = {}
    if target in first:
        dates = f"Image {first[target][1]} is already dated {target}."
        if target == known[0]:
            check = f"{dates} No earlier year is logged, so the year starts on that image or before it."
        elif bottom > top:
            check = f"{dates} The image before it has an earlier year, so the year starts on image {label(guess)}."
        else:
            extra["starts_in"] = [label(bottom), label(guess)]
            check = f"{dates} The year starts in images {label(bottom)} to {label(guess)}. " + (
                f"To narrow it, read the date on an image between them, such as {label(open_image)}, and log it with --year."
                if open_image is not None else unopened)
    elif top is not None and bottom > top:
        check = f"Image {first[known[after]][1]} is already dated {known[after]}, and "
        if target < known[0]:
            check += f"it seems to be the first image. {target} may stand in an earlier volume."
        else:
            check += (f"no image lies between it and image {label(bottom - 1)}, dated {known[after - 1]}. "
                      f"Look for {target} on these two images, or in another section or volume, or read both dates again.")
    elif bounds and not bounds[0] <= guess <= bounds[1]:
        side, limit = ("past the range end", bounds[1]) if guess > bounds[1] else ("before the range start", bounds[0])
        extra["outside_range"] = str(limit).zfill(bounds[2])
        check = (f"This is an estimate. Image {label(guess)} lies {side} {extra['outside_range']}. "
                 "The year may lie in another section or book.")
    elif guess in closed:
        check = f"This is an estimate. Image {label(guess)} is logged as {closed[guess]}. " + (
            f"Read the date on image {label(open_image)} and log it with --year." if open_image is not None else unopened)
    else:
        check = "This is an estimate. Read the date on that image and log it with --year."
    return {"year": target, "image": label(guess),
            "from": {first[low][1]: low, first[high][1]: high},
            "beyond_dated_images": not known[0] <= target <= known[-1], **extra,
            "check": check}


def range_advice(images: Iterable[str], bounds: tuple[int, int, int]) -> str:
    """Give the range in the padding of the log if all its plain numbers have one."""
    numbers = [image for image in images if frame_number(image) is not None]
    width = max((len(image) for image in numbers if image.startswith("0")), default=0)
    if len(numbers) < 2 or any(str(int(image)).zfill(width) != image for image in numbers):  # One label can be a typo.
        return ""
    first, last = (str(number).zfill(width) for number in bounds[:2])
    return f" The log writes these numbers {f'with {width} digits' if width else 'without leading zeros'}. Use --range {first} {last}."


def is_image_label(text: str) -> bool:
    """Tell whether a text is only the number of an image or leaf, such as 031, 013-024 or f. 14v. Words can name a person."""
    parts = page_key(text) if len(text) <= 30 else []
    return bool(GROUP.fullmatch(text) and len(text) <= 13) or bool(parts) and parts[0].isdigit() and len(parts[0]) <= 6 and (
        len(parts) == 1 or len(parts) == 2 and (len(parts[1]) == 1 or parts[1] in ("recto", "verso", "об", "зв")))


def instant(row: dict) -> tuple[bool, datetime]:
    """Return a sort key for the time of an entry. An unreadable time counts as the oldest."""
    try:
        return True, moment(row["timestamp"])
    except argparse.ArgumentTypeError:
        return False, datetime.min.replace(tzinfo=timezone.utc)


def next_text(text: str) -> str:
    return text if is_image_label(text) else "next step in words, see --resume"


def next_of_unit(row: dict, point: dict | None, agreed: str) -> str:
    """Name the last image and the next step of a unit without the words of the user."""
    if search_ended(ending([row])):
        step = "none, the search ended"
    elif point and (point["reached"] or point.get("ended")) and (step_done(row) or not point.get("done")):
        step = "step of the stop point is done, see --resume" if point.get("done") else (
            ("stop point reached" if point["reached"] else f"the book ended after {point['logged']} image{'s' if point['logged'] > 1 else ''}")
            + (", its step needs approval" if needs_approval(agreed) else "") + ", see --resume")
    else:
        step = next_text(row["next"])
    image = f", image {row['image']}" if is_image_label(row["image"]) else ""
    return f"{row['unit']!r}{image}. Next: {step}"


def list_units(path: Path) -> dict:
    latest: dict[str, dict[str, bool]] = {}
    labels: dict[str, str] = {}  # Show the spelling that came first.
    limits: dict[str, dict] = {}
    done: dict[str, bool] = {}
    last: dict[str, dict] = {}  # In the order of the last entries.
    rows: dict[str, list[dict]] = {}
    broken, dated, triaged = set(), set(), set()
    newest = None
    for row in observations(path):
        unit = labels.setdefault(composed(row["unit"]), row["unit"])
        latest.setdefault(unit, {}).update(dict.fromkeys(map(composed, frames(row["image"])), row["status"] == "read"))
        if row["status"] == "triaged":
            triaged.add(unit)
            if row.get("year"):
                dated.add(unit)
        if unit != newest:
            last.pop(unit, None)
            newest = unit
        last[unit] = row
        image, following, earlier = row["image"], row["next"], rows.setdefault(unit, [])
        # Only a break in a plain run of numbers can pass over images. Most books have none, so they skip the slow count.
        if unit not in broken and (earlier and earlier[-1]["next"] != image or not image.isdecimal() or len(image) > 9 or
                                   following.isdecimal() and (len(following) > 9 or int(following) - int(image) > FAR)):
            broken.add(unit)
        earlier.append(row)
        if type(row.get("stop_after")) is int:
            limits[unit], done[unit] = {**row, "at": len(earlier) - 1}, False
        elif "then" in row and step_done(row):
            done[unit] = True
    units = []
    for unit, images in sorted(latest.items()):
        read = sum(images.values())
        only = len(dated_only(rows[unit])) if unit in dated else 0
        units.append({"unit": unit, "read": read, "pending": len(images) - read - only, **({"dated_only": only} if only else {}),
                      "last_entry": local_time(last[unit]["timestamp"])})
        if unit in broken and (skipped := sum(int(end) - int(start) + 1 for start, end in skipped_ranges(rows[unit]))):
            units[-1]["skipped"] = skipped
        if limit := limits.get(unit):
            logged = len(images) - (len(triaged_before(rows[unit], limit["at"])) if unit in triaged else 0)
            reached = logged >= limit["stop_after"]
            end = ending(rows[unit])
            ended, searched = not reached and bool(end), search_ended(end)
            units[-1]["stop_point"] = {"after": limit["stop_after"], "logged": logged, "reached": reached,
                                       **({"then": "see --resume"} if reached or ended else {}),
                                       **({"done": True} if done[unit] else {}), **({"ended": True} if ended else {}), **({"search_ended": True} if searched else {})}
    if len(units) > 1:
        points = {unit["unit"]: unit.get("stop_point") for unit in units}
        recent = sorted(reversed(list(last)), key=lambda name: instant(last[name]), reverse=True)
        # A newer image after the finished step means that the work goes on.
        over = {name: done.get(name, False) and step_done(last[name]) or search_ended(ending([last[name]])) for name in recent}
        recent.sort(key=over.get)
        finished = [over[name] for name in (recent[0], recent[-1])] == [False, True]
        print(f"Newest entries first{', finished units last' if finished else ''}:", file=sys.stderr)
        for unit in recent[:5]:
            print(next_of_unit({**last[unit], "unit": unit}, points[unit], str(limits.get(unit, {}).get("then"))), file=sys.stderr)
    return {"units": units}


def resume(path: Path, unit: str, bounds: tuple[int, int, int] | None = None, *, summary: bool = False,
           year: int | None = None) -> dict:
    if summary and not bounds:
        raise ValueError("Use --summary with --resume and --range.")
    rows = []
    pending = {}
    seen = set()
    outside = {}  # True marks a label that may be wrong.
    units: dict[str, str] = {}
    images: dict[str, str] = {}
    years: dict[str, int] = {}
    unplaced: dict[str, str] = {}  # Labels with a year that are no plain number.
    groups: dict[str, str] = {}  # The label of the group that names an image.
    for row in observations(path):
        label = composed(row["unit"])
        if label != composed(unit):
            units.setdefault(label, row["unit"])
            continue
        rows.append(row)
        image = images.setdefault(composed(row["image"]), row["image"])
        if type(row.get("year")) is int and image.isascii() and image.isdigit() and (
                not bounds or bounds[0] <= int(image) <= bounds[1]):
            years[image] = row["year"]
        elif "year" in row and row["year"] is None:
            years.pop(image, None)
        if "year" in row and not (image.isascii() and image.isdigit()):
            unplaced.pop(image, None)
            if type(row["year"]) is int:
                unplaced[image] = image
        label = image
        for image in frames(label):
            groups.pop(image, None)
            if image != label:
                groups[image] = label
            if bounds:
                start, end, width = bounds
                frame = int(image) if image.isascii() and image.isdigit() else None
                if frame is not None and start <= frame <= end and str(frame).zfill(width) == image:
                    seen.add(frame)
                else:
                    outside[image] = frame is None or start <= frame <= end
                    if summary:
                        continue
            if row["status"] == "read":
                pending.pop(image, None)
            else:
                pending[image] = row["status"]
    if not rows:
        advice = ""
        if units:
            folded = {label.casefold(): saved for label, saved in units.items()}
            if close := difflib.get_close_matches(composed(unit).casefold(), folded, 1):
                advice = f" The closest logged label is {folded[close[0]]!r}. Check that it names the same source."
            advice += " Use --list-units to see all labels."
        raise ValueError(f"No entries for {unit} in {path}.{advice}")
    if outside:
        doubtful = list(dict.fromkeys(groups.get(image, image) for image, wrong in outside.items() if wrong))
        advice = ""
        if doubtful and not any(image.isdigit() or GROUP.fullmatch(image) for image in doubtful):
            names = ", ".join(doubtful[:3]) + (", ..." if len(doubtful) > 3 else "")
            advice = f" --range counts plain image numbers only, so it leaves out {names}. Check by hand."
        elif bounds and any(map(str.isdigit, doubtful)) and (fitting := range_advice([*images, *groups], bounds)):
            advice = fitting
        elif doubtful:
            names = ", ".join(doubtful[:3]) + (", ..." if len(doubtful) > 3 else "")
            advice = f" Check the label{'s' if len(doubtful) > 1 else ''} and zero padding of: {names}."
        noun = "image falls" if len(outside) == 1 else "images fall"
        print(f"{len(outside)} logged {noun} outside --range.{advice}", file=sys.stderr)
    extra, stopped = {}, False
    if limit := stop_point(rows):
        extra["stop_point"], extra["stop_point_images"] = limit
        if limit[0].get("ended") or limit[0].get("search_ended") or limit[0]["reached"] and limit[0]["then"] and not limit[0].get("done"):
            print(end_text(limit[0]), file=sys.stderr)
            stopped = True
        elif not limit[0]["reached"]:
            extra["stop_point_left"] = limit[0]["after"] - limit[0]["logged"]
    if (stopped or ending(rows)) and (planned := planned_note(path.parent)):
        print(planned, file=sys.stderr)
    if year:
        unused = year_label_note(list(unplaced)) if unplaced else ""
        extra["find_year"] = find_year(years, year, pending, bounds, unused)
        if unused:
            print(unused, file=sys.stderr)
    if summary and bounds:
        start, end, width = bounds
        planned = end - start + 1
        cursor = start
        while cursor in seen:
            cursor += 1
        count = Counter(pending.values())
        return {
            "planned": planned, "read": len(seen) - len(pending),
            "pending": len(pending), "unlogged": planned - len(seen),
            "first_unlogged": str(cursor).zfill(width) if cursor <= end else None,
            "first_incomplete": min(pending, key=int, default=None),
            "pending_by_status": {status: count[status] for status in STATUSES if count[status]},
            **extra,
        }
    # An image of the planned range still waits for its reading, also if its date is known.
    dated = {image: label for image, label in dated_only(rows).items() if image in pending and (not bounds or image in outside)}
    # Show a group under its own label while all its images are open.
    left = Counter(groups[image] for image in pending if image in groups)
    shown = {groups[image] if image in groups and left[groups[image]] == len(frames(groups[image])) else image: status
             for image, status in pending.items() if image not in dated}
    result = {"last": rows[-1], "pending": shown, **({"dated_only": list(dated.values())} if dated else {}), **extra}
    if bounds:
        result["unlogged"] = unlogged_ranges(bounds, seen)
    else:
        if skipped := skipped_ranges(rows):
            result["skipped"] = skipped[:10]
            if len(skipped) > 10:
                result["skipped_ranges"] = len(skipped)
        # After a second look at an earlier page, its next image is already read.
        then = frames(rows[-1]["next"])[0]
        due, paused = None if then in pending else frame_number(then), None
        if due is None and then not in pending and not (limit and (limit[0]["reached"] or limit[0].get("ended"))) and (paused := after_pause(rows[-1])) is not None:
            own = frames(rows[-1]["image"])[-1]
            then = str(paused).zfill(len(own) if own.startswith("0") else 0)
            if then not in pending:
                due = paused
                if then not in images and then not in groups:
                    result["next_unlogged"] = then
        if due is not None and (then in images or then in groups):
            latest = {composed(image): row for row in rows for image in frames(row["image"])}
            following = due
            while following is not None and following >= due and then in latest:
                while then in latest:
                    row, due = latest[then], due + 1
                    then = str(due).zfill(len(then))
                # The last page of the run tells where the read went on: up, down, or to a step in words.
                following = due_frame(row)
                if following is not None and following >= due:
                    due, then = following, frames(row["next"])[0]
            if following is None:
                if paused is None:  # After a pause, the step of an earlier entry may be done and can hold private words.
                    result["next_step"] = row["next"]
            elif following >= due:
                result["next_unlogged"] = then
    return result


def folded_images(images: dict[str, str]) -> dict[str, str]:
    """Join neighbouring numbers with one status under a key such as '0017 to 0030'. Other labels stay as they are."""
    runs: dict[str, list[str]] = {}
    run: list[str] = []
    for label in sorted((label for label in images if frame_number(label) is not None), key=frame_number):
        if run and images[label] == images[run[-1]] and frame_number(label) == frame_number(run[-1]) + 1 and (
                label == str(frame_number(label)).zfill(len(run[-1]) if "0" in (run[-1][0], label[0]) else 0)):
            run.append(label)
        else:
            run = [label]
        runs[label] = run
    shown: dict[str, str] = {}
    for label, status in images.items():
        run = runs.get(label, [label])
        folded = f"{run[0]} to {run[-1]}"
        shown[label if len(run) == 1 or folded in images else folded] = status
    return shown


def last_entry(path: Path, unit: str, image: str) -> dict:
    """Return the last entry of one image and the number of its entries."""
    number, found, labels = frame_number(image), [], {}
    for row in observations(path):
        if composed(row["unit"]) != composed(unit):
            continue
        group = frames(row["image"])
        if composed(row["image"]) == composed(image) or image in group or number is not None and number in map(frame_number, group):
            found.append(row)
            if len(group) == 1:
                labels[row["image"]] = None
    if not found or len(labels) > 1 and image not in labels:  # With 012 and 0012 alone, 12 can be either one.
        advice = f" The log has it as {', '.join(list(labels)[:3])}." if found else " Use --resume alone to see the last entry of the unit."
        raise ValueError(f"No entry for image {image} in {unit}.{advice}")
    if image in labels:  # Another single label, such as 012 beside 12, is another image. A group covers both.
        found = [row for row in found if row["image"] == image or len(frames(row["image"])) > 1]
    last, count = found[-1], len(found)
    return {"last": last, "entries": count}


def open_rows(rows: list[dict]) -> tuple[list[dict], int]:
    """Return the last entry of each image that was opened and is not fully read, and the number of images that were only triaged."""
    latest = {composed(frame): (frame, row) for row in rows for frame in frames(row["image"])}
    found: list[dict] = []
    whole_groups = set()
    for frame, row in latest.values():
        if row["status"] not in ("read", "triaged"):
            whole = all(latest[composed(one)][1] is row for one in frames(row["image"]))  # A page of a group can have its own later entry.
            if not whole:
                found.append({**row, "image": frame})
            elif id(row) not in whole_groups:
                whole_groups.add(id(row))
                found.append(row)
    return found, sum(row["status"] == "triaged" for _, row in latest.values()) - len(dated_only(rows))


def open_notes(path: Path, unit: str | None = None) -> tuple[list[str], int]:
    """Return the last note of each open image, below the label of its unit, and the number of images that were only triaged."""
    units: dict[str, list[dict]] = {}
    for row in observations(path):
        if unit is None or composed(row["unit"]) == composed(unit):
            units.setdefault(composed(row["unit"]), []).append(row)
    if unit is not None and not units:
        resume(path, unit)  # This names the closest label in its error.
    lines, triaged = [], 0
    for rows in units.values():
        found, count = open_rows(rows)
        triaged += count
        if found:
            lines += [*([""] if lines else []), *([heading(rows[0]["unit"])] if unit is None else []), *note_lines(found)]
    return lines, triaged


def heading(unit: str) -> str:
    return "".join(c if c.isprintable() else " " for c in unit) + ":"


def list_all_notes(path: Path, since: datetime) -> list[str]:
    """Return the notes of each unit from a time on, below its label. Leave out units without a new entry."""
    units: dict[str, list[dict]] = {}
    for row in observations(path):
        units.setdefault(composed(row["unit"]), []).append(row)
    lines = []
    for rows in units.values():
        if notes := note_lines(rows, since):
            lines += ["" if lines else None, heading(rows[0]["unit"]), *notes]
    return [line for line in lines if line is not None]


def list_notes(path: Path, unit: str, since: datetime | None = None) -> list[str]:
    """Return the notes of one unit."""
    rows = [row for row in observations(path) if composed(row["unit"]) == composed(unit)]
    if not rows:
        resume(path, unit)  # This names the closest label in its error.
    return note_lines(rows, since)


def note_lines(rows: list[dict], since: datetime | None = None) -> list[str]:
    """Return image, status, year and note of each entry of a unit in the order of the log.

    Equal notes on consecutive images share a line. A note says when a later entry for its image has another one.
    An entry that marks a step as done corrects no note, unless it changes the status.
    """
    later: dict[str, set] = {}  # Three later entries of an image are enough to find one that differs.
    dates: dict[str, int | None] = {}  # The year in the last entry that names or withdraws one.
    replaced = []
    for row in reversed(rows):
        own, images = (row["status"], row["note"]), [composed(image) for image in frames(row["image"])]
        label, year = composed(row["image"]), row.get("year")
        replaced.append(all(later.get(image, set()) - {own, (row["status"], None)} for image in images) or type(year) is int and dates.get(label, year) != year)
        if "year" in row:
            dates.setdefault(label, year)
        if step_done(row):
            own = row["status"], None
        if not SECOND_READING.match(row["note"]):
            for image in images:
                if len(later.setdefault(image, set())) < 3:
                    later[image].add(own)
    replaced.reverse()
    runs: list[dict] = []
    shown: dict[str, tuple[str, str, int | None]] = {}
    for row, corrected in zip(rows, replaced):
        # A note can look like a year, and an entry without a year leaves the year before it as it was.
        label = composed(row["image"])
        own = row["status"], row["note"], row["year"] if "year" in row else shown.get(label, (None,) * 3)[2]
        if since:
            try:
                if moment(row["timestamp"]) < since:
                    shown[label] = own
                    continue
            except argparse.ArgumentTypeError:
                pass  # Show an entry without a readable time.
        if step_done(row) and shown.get(label) == own:
            continue
        shown[label] = own
        year = f"{row['year']} | " if type(row.get("year")) is int else ""
        text = f"{row['status']} | {year}{row['note']}", year, " (see also the later entry)" if corrected else ""
        number, run = frame_number(row["image"]), runs[-1] if runs else None
        if run and number is not None and run["number"] is not None and run["text"] == text and (
                abs(step := number - run["number"]) == 1 and run["step"] in (0, step)) and (
                row["image"] == str(number).zfill(len(run["last"]) if "0" in (run["last"][0], row["image"][0]) else 0)):
            run.update(number=number, step=step, last=row["image"], count=run["count"] + 1)
        else:
            runs.append({"number": number, "step": 0, "first": row["image"], "last": row["image"], "count": 1, "text": text})
    lines = []
    for run in runs:
        images, count = (f"{run['first']} to {run['last']}", f" ({run['count']} images)") if run["count"] > 1 else (run["first"], "")
        text = f"{images} | {run['text'][0]}{count}{run['text'][2]}"
        lines.append(" ".join("".join(c if c.isprintable() else " " for c in text).split()))
    return lines


def main(argv: list[str] | None = None) -> int:
    # Escape letters that a legacy console cannot print. This form is also valid in JSON.
    if hasattr(sys.stdout, "reconfigure") and sys.stdout.errors == "strict":
        codecs.register_error("jsonescape", lambda exc: (json.dumps(exc.object[exc.start:exc.end])[1:-1], exc.end))
        sys.stdout.reconfigure(errors="jsonescape")
    parser = Parser(description=__doc__)
    parser.add_argument("--case-dir", type=case_folder, required=True)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--unit", type=nonblank, action=Once, help="Stable source, volume and search scope")
    scope.add_argument("--list-units", action="store_true", help="List unit labels, counts, passed-over images and stop points without notes")
    parser.add_argument("--resume", action="store_true", help="Show the last entry and images still open. Without --range, "
                        "'skipped' lists images that the log passed over, as first and last number")
    parser.add_argument("--range", nargs=2, metavar=("FIRST", "LAST"),
                        help="With --resume, list inclusive gaps in a numeric frame plan. Match the log's zero padding.")
    parser.add_argument("--summary", action="store_true",
                        help="With --resume and --range, show counts, the first missing and pending frames, and the pending frames by status")
    parser.add_argument("--image", type=nonblank, action=Once, help="Viewer frame or stable image ID. 001-012 counts as 12 images.")
    parser.add_argument("--status", choices=STATUSES, action=Once)
    parser.add_argument("--note", type=nonblank, action=Once, help="Locator, finding or reason for a gap")
    parser.add_argument("--next", type=nonblank, action=Once, help="Next frame or action (default: the next number in a plain run of images)")
    parser.add_argument("--year", type=image_year, action=Once,
                        help="With --image, the year you read on that image, or 'unknown' to withdraw a wrong year. "
                             "--find-year uses it only if the image label is a plain number")
    parser.add_argument("--find-image", type=nonblank, action=Once, metavar="IMAGE",
                        help="With --resume, show the last entry of this image and the number of its entries")
    parser.add_argument("--list-notes", action="store_true",
                        help="With --resume, print image, status, year and note of each entry, one per line. Equal notes on "
                             "consecutive images share a line. With --list-units and --since, print the new notes of all units. Notes can be private")
    parser.add_argument("--since", type=moment, action=Once, metavar="DATE",
                        help="With --list-notes, show only entries from this date or time on")
    parser.add_argument("--open", action="store_true",
                        help="With --list-notes, show only images whose last status is partial, unreadable, blocked or skipped, each with its last note. "
                             "--list-units --list-notes --open does so for all units")
    parser.add_argument("--find-year", type=full_year, action=Once,
                        help="With --resume, estimate the image where a year starts from the logged --year values")
    parser.add_argument("--stop-after", type=whole_number, action=Once, metavar="N",
                        help="With --image and --then, set the number of images after which this search stops, in total "
                             "with the images of this unit logged so far. Images only triaged before do not count")
    parser.add_argument("--then", type=nonblank, action=Once, help="Step to take at the stop point. Without --stop-after, 'done' marks that step as done. "
                        "With --unit alone it repeats the last entry with that mark")
    args = parser.parse_args(argv)
    fields = (args.image, args.status, args.note, args.next)
    optional = {"year": args.year, "stop_after": args.stop_after, "then": args.then}
    if args.list_units and (args.resume or args.list_notes and not (args.since or args.open) or any(fields) or any(optional.values())):
        parser.error("Use --list-units with --case-dir alone, or with --list-notes and --since or --open.")
    if args.resume and (any(fields) or any(optional.values())):
        parser.error("Use --resume without image details. To see the last entry of one image, use --resume --find-image IMAGE")
    if args.find_image and (not args.resume or args.range or args.find_year):
        parser.error("Use --find-image with --resume alone.")
    if args.range and not args.resume:
        parser.error("Use --range with --resume.")
    if args.find_year and not args.resume:
        parser.error("Use --find-year with --resume.")
    if args.list_notes and (not (args.resume or args.list_units) or args.range or args.find_year or args.find_image):
        parser.error("Use --list-notes with --resume alone, or with --since.")
    if args.since and not args.list_notes:
        parser.error("Use --since with --list-notes.")
    if args.open and (not args.list_notes or args.since):
        parser.error("Use --open with --list-notes and without --since.")
    marks_done = not args.stop_after and args.then is not None and args.then.casefold() == "done"
    if bool(args.stop_after) != bool(args.then) and not marks_done:
        parser.error("Use --stop-after and --then together. To mark the step of a stop point as done, use --then done alone.")
    if args.summary and not args.range:
        parser.error("Use --summary with --resume and --range.")
    if fills := bool(args.image and args.status and args.note and not args.next and (args.image.isascii() and args.image.isdigit() or len(frames(args.image)) > 1)
                     and not (args.status == "triaged" and args.year)):  # A year search jumps to another image.
        fields = fields[:3]
    done_alone = marks_done and not any(fields) and not args.year
    if not (args.resume or args.list_units or done_alone) and not all(fields):
        needs = {"--image": "the frame or image ID", "--status": f"one of {', '.join(STATUSES)}", "--note": "the locator, finding or reason",
                 "--next": "the next frame or action"}
        missing = "; ".join(f"{option}: {what}" for (option, what), value in zip(needs.items(), fields) if not value)
        parser.error(f"This save lacks {missing}{'' if any(fields) else '. To see earlier entries, add --resume'}"
                     f"{'. To mark the step only, use --unit and --then done alone' if marks_done else ''}")

    try:
        case = args.case_dir.expanduser().resolve()
        path = case / "scan-log.jsonl"
        if SKILL_ROOT in path.parents or path.is_symlink():
            raise ValueError("Use a private case outside the skill and a log file without a symlink.")
        if args.list_units or args.resume:
            if copies := other_logs(case):
                print(f"Other scan logs beside scan-log.jsonl: {', '.join(copies[:5])}{f' and {len(copies) - 5} more' if len(copies) > 5 else ''}. "
                      "Images logged there do not count here. If two computers logged this case, compare the files and add the missing lines.", file=sys.stderr)
            try:
                path.stat()
            except FileNotFoundError:
                if not case.exists():
                    raise ValueError(f"No scan log exists yet, because the folder {case} does not exist. "
                                     "Check --case-dir.") from None
                raise ValueError(f"No scan log exists yet in {case}. Check --case-dir, or log a first image with "
                                 "--unit, --image, --status, --note and --next.") from None
        if args.list_units and not args.list_notes:
            print(json.dumps(list_units(path), ensure_ascii=False))
        elif args.open:
            lines, triaged = open_notes(path, args.unit)
            print("\n".join(lines) if lines else "No image has partial, unreadable, blocked or skipped as its last status.")
            if triaged:
                print(f"{triaged} image{' was' if triaged == 1 else 's were'} only triaged and {'is' if triaged == 1 else 'are'} not in this list. See --resume.", file=sys.stderr)
            if lines:
                print("Notes can hold private details. Check them before you share this list.", file=sys.stderr)
        elif args.list_notes:
            lines = list_all_notes(path, args.since) if args.list_units else list_notes(path, args.unit, args.since)
            print("\n".join(lines) if lines else "No entries since then.")
            print("Notes can hold private details. Check them before you share this list.", file=sys.stderr)
        elif args.resume:
            bounds = frame_bounds(*args.range) if args.range else None
            result = last_entry(path, args.unit, args.find_image) if args.find_image else resume(path, args.unit, bounds, summary=args.summary, year=args.find_year)
            if isinstance(result.get("pending"), dict):
                result["pending"] = folded_images(result["pending"])
            print(json.dumps(result, ensure_ascii=False))
        else:
            new_unit, rows, damaged, others = saved_rows(path, args.unit)
            if done_alone:
                if stop_point(rows) is None:
                    raise ValueError("Not saved. This unit has no stop point, so no step can be done. Check --unit with --list-units.")
                args.image, args.status, args.note, args.next = (rows[-1].get(key) for key in ("image", "status", "note", "next"))
            entry = {
                "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "unit": args.unit, "image": args.image, "status": args.status,
                "note": args.note, "next": args.next,
                **{key: None if value == "unknown" and key == "year" else value for key, value in optional.items() if value},
            }
            if fills:
                limit = stop_point([*rows, {**entry, "next": args.image}])
                finished = bool(limit and limit[0].get("done") and not marks_done)
                run = rows
                if finished and step_done(rows[-1]) and due_frame(rows[-1]) is None and not names_end(rows[-1]["next"], args.unit):
                    run = [*rows[:-1], {**rows[-1], "next": args.image}]  # Its next step in words belongs to the finished step.
                entry["next"] = next_image(run, args.image, args.status)
                if not entry["next"]:
                    left = lowest_open([*rows, {**entry, "next": "?"}], args.image)
                    parser.error(f"This save lacks --next: the next frame or action{f'. The lowest image still open is {left}' if left else ''}")
            if marks_done and stop_point(rows) is None:
                raise ValueError("Not saved. This unit has no stop point, so no step can be done. Save the image without --then.")
            append_image(path, entry)
            notes = []
            if damaged:
                notes.append(f"Line {damaged} of {path} is damaged. This image is saved, but --resume stops there. Correct that line.")
            if new_unit and (book := same_book(args.unit, others)):
                label, doubt, several = book
                notes.append(f"New unit label in this log: {args.unit!r}. {label!r} {'may' if doubt else 'seems to'} be the same book. Its notes may already help: "
                             f"--unit {shlex.quote(label)} --resume --list-notes. " + (
                                 "For the same question, log this image again under the earlier label. If it is another volume or series, ignore this."
                                 if doubt else "Its pages do not count as read for the new question.")
                             + (" Other labels fit too, see --list-units." if several else ""))
            elif new_unit and (close := close_label(args.unit, others)):
                notes.append(f"New unit label in this log: {args.unit!r}. It is close to {close!r}, with image {others[close]} as its last entry. "
                             "If it is the same source, log this image again under that label. Use --list-units to see all labels.")
            elif new_unit:
                notes.append(f"New unit label in this log: {args.unit!r}. Use --list-units to compare it with earlier labels.")
            notes += save_notes(rows, entry)
            limit = stop_point([*rows, entry])
            if limit and limit[0].get("done") and not marks_done:
                before = stop_point(rows)[0]
                if before["reached"] or not limit[0]["reached"] and (before.get("ended") or not limit[0].get("ended")):
                    limit = None  # A finished step speaks once more when the search reaches the stop point, then never again.
            if limit and not limit[0]["reached"]:
                left = limit[0]["after"] - limit[0]["logged"]
                if limit[0].get("ended"):
                    if limit[0].get("done"):
                        print(end_text(limit[0]))
                else:
                    print(f"{left} image{'s' if left > 1 else ''} left before the stop point. Next: {next_text(entry['next'])}")
                step = limit[0]["then"]
                if limit[0].get("search_ended"):
                    if not limit[0].get("done"):
                        notes.append(end_text(limit[0]))
                elif step and not limit[0].get("done") and names_end(entry["next"], args.unit):
                    count = limit[0]["logged"]
                    ended = f"The book ended before the stop point, after {count} image{'s' if count > 1 else ''}. "
                    notes.append(f"{ended}If the search ends here, ask the user to approve the agreed step: {step}" if needs_approval(str(step)) else
                                 f"{ended}If the search ends here, take the agreed step: {step}\n{approval_advice(str(step))}".rstrip("\n"))
            elif limit and limit[0].get("search_ended"):
                notes.append(end_text(limit[0]))
            elif limit:
                (point, counts), step = limit, "Do this now"
                logged = point["logged"]
                advice = f" {approval_advice(str(point['then']))}".rstrip()
                if needs_approval(str(point["then"])):
                    step, advice = "Ask the user to approve this step now", ""
                text = f"Stop point reached: {logged} images logged, limit {point['after']}."
                looked = f"{dated} {'was' if dated == 1 else 'were'} opened only for {'its' if dated == 1 else 'their'} date" if (dated := counts.get("dated_only")) else ""
                if looked and not counts["pending"]:
                    text += f" Of these, {counts['read']} are read and {looked}."
                elif counts["pending"]:
                    text += (f" Of these, {counts['read']} are read{f', {looked}' if looked else ''} and {counts['pending']} pending"
                             f"{': ' if counts['pending'] <= 5 else '. The first are '}{open_images([*rows, entry], counted=True)}".rstrip(".") + ("..." if counts['pending'] > 5 else "."))
                if early := counts.get("triaged_before"):
                    text += f" {early} more {'was' if early == 1 else 'were'} only triaged before the limit was set and {'does' if early == 1 else 'do'} not count."
                if args.stop_after:
                    # A new limit leaves out the images that are only triaged so far.
                    known = [*rows, entry]
                    counted = len({composed(frame) for row in known for frame in frames(row["image"])}) - len(triaged_before(known, len(known)))
                    text += (f" The limit counts all {'other ' if early else ''}images of this unit logged so far. For {args.stop_after} more, "
                             f"use --stop-after {counted + args.stop_after}.")
                    step = f"If you meant the total, {step[0].lower()}{step[1:]}"
                if point.get("done"):
                    step, advice = "This step is done", ""
                notes.append(f"{text} {step}: {point['then']}\n"
                             f"Set a new --stop-after only if a finding gives a reason to go on or the user asks for it.{advice}")
            if fills and not (limit and not limit[0]["reached"]):
                print(f"Next image filled in: {entry['next']}")
            if names_end(entry["next"], args.unit):
                # A stop message has named the open images.
                unread = "" if limit and limit[0]["reached"] and not limit[0].get("search_ended") else open_images([*rows, entry])
                gaps = [first if first == last else f"{first} to {last}" for first, last in skipped_ranges([*rows, entry])]
                if left_open := [*([f"not fully read: {unread}"] if unread else []),
                                 *([f"no entry: {', '.join(gaps[:5])}{', ...' if len(gaps) > 5 else ''}"] if gaps else [])]:
                    notes.append(f"Images still open in this unit: {'; '.join(left_open)}")
            if (limit and limit[0]["reached"] or names_end(entry["next"], args.unit)) and (planned := planned_note(case)):
                notes.append(planned)
            for note in notes:
                print(note, file=sys.stderr)
        return 0
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
