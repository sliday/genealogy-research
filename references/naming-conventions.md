# Naming Conventions and Surname Variations in Genealogy

Reviewed: 2026-12-01.

## Table of Contents
- [General Principles](#general-principles)
- [Slavic Languages](#slavic-languages)
- [Pre-Reform Cyrillic, Patronymic Traps & Exact-Match Queries](#pre-reform-cyrillic-patronymic-traps--exact-match-queries)
- [Germanic Languages](#germanic-languages)
- [Romance Languages & Romanian (Bessarabia / Bukovina)](#romance-languages--romanian-bessarabia--bukovina)
- [Scandinavian Patronymics](#scandinavian-patronymics)
- [Jewish Naming](#jewish-naming)
- [Armenian, Turkic, and North Caucasian Naming](#armenian-turkic-and-north-caucasian-naming)
- [Latin in Church Records](#latin-in-church-records)
- [Transliteration, Russification, and Technical Encoding](#transliteration-russification-and-technical-encoding)
- [Common Traps](#common-traps)

---

## General Principles

1. **Spelling was not standardized** until the 19th–20th century. The same person may appear under 5+ spellings across documents
2. **Scribes wrote what they heard** — accent, dialect, and scribe's native language all affect spelling
3. **Always search variant spellings** — use wildcards when databases support them (e.g., `Kul*` to catch Kulesza, Kulesh, Kuleszanka)
4. **Women's surnames change** — maiden name, married name, and widow's form may all differ
5. **Indexes inherit scribe errors** — if the original says "Żobinca" instead of "z Sobisów," the index will too

---

## Slavic Languages

### Polish

| Form | Example | Usage |
|------|---------|-------|
| Male (base) | Kulesza | The man himself |
| Wife (-owa) | Kuleszowa | "wife of Kulesza" |
| Daughter (-anka/-ówna) | Kuleszanka | "daughter of Kulesza" |
| Wife (-ina/-yna) | Zarębina, from Zaręba | Many surnames in -a. The daughter is Zarębianka |
| Adjective male (-ski) | Dembski | The man |
| Adjective female (-ska) | Dembska | Wife or daughter |
| "z" + genitive | z Dembskich | "née Dembska" (maiden name) |

**Common Polish surname suffixes and their meanings:**
- -ski/-ska: locative (from a place)
- -wicz/-ewicz: patronymic ("son of")
- -czyk/-czak: diminutive/occupational
- -ek/-ak: diminutive

### Russian

| Form | Example | Usage |
|------|---------|-------|
| Male | Кулеш / Кулеша | The man |
| Female (wife) | Кулеш / Кулешова | Wife (may add -ова/-ева) |
| Patronymic (male) | Юлианович | "son of Julian" |
| Patronymic (female) | Юлиановна | "daughter of Julian" |

**Russian suffixes added to non-Russian surnames:**
- -юк/-чук: "descendant of" (Drab → Драбюк)
- -ов/-ев: possessive (Кулеш → Кулешов)
- -ский: adjectival (Каминский)

### Ukrainian / Belarusian

Similar to Russian but with distinct suffixes:
- -енко: patronymic (Петренко = "son of Peter")
- -ук/-юк/-чук: patronymic (Кулешук; in Polish/Galician Latin forms: *-czuk*, *Wasyl*, *Hryc*, *Iwan*)
- -ич/-евич: patronymic (Кулешевич)
- **Possessive father-name trap (Ukrainian / Galician):** Forms like «Іван Петрів» or «Марія Іванова» may mark the father's given name OR be a settled surname—determine role from column header, grammar, and adjacent entries rather than assuming paternity from the suffix alone.

---

## Pre-Reform Cyrillic, Patronymic Traps & Exact-Match Queries

### Pre-reform Russian orthography (pre-1918)
HTR/OCR engines (e.g., Yandex Archive Search) often preserve pre-reform letters; modern-spelling queries can miss records:
- **ѣ** → е (`Бѣловъ` / `Белов`)
- **і** → и (`Николай` / `Ніколай`, `Даніилъ`)
- **ѳ** → ф (`Ѳома`/`Фома`, `Ѳеодоръ`/`Фёдор`, `Тимоѳей`/`Тимофей`, `Марѳа`/`Марфа`)
- Final **ъ** (`Ивановъ` / `Иванов`)
- **е/ё** and `-ев`/`-ов`/`-ёв` alternation (`Фёдоров`/`Федоров`, `Ковалёв`/`Ковалев`)
- **Church vs. vernacular given names:** `Иоанн`/`Иван`, `Евдокия`/`Авдотья`, `Агриппина`/`Аграфена`, `Ксения`/`Аксинья`, `Пелагея`/`Полина`, `Мордух`/`Мордко`/`Марк`.

### High-frequency Slavic name & index traps
- **Non-equivalent lookalike names:** **Georgiy (Георгий)** and **Grigoriy (Григорий)** are *different* names (Romanian *Gheorghe* ≠ *Grigorie*). Historically **Yuriy (Юрий)** and **Yegor (Егор)** are variants of *Georgiy* (and *Grits* of *Grigoriy*), yet in 19th–20th c. records they can also function as distinct official names—treat cross-forms as search hypotheses, never automatic identity matches!
- **Genitive-plural `-ских` trap:** Phrases like *"вотчина графинь Ивановских"* (genitive plural of `-ский`) look like a surname ending in `-ских`; check grammar before treating `-ских` vs `-ский/-ская` as the base surname.
- **Patronymic in the surname column:** Some census and metric indexes place the patronymic in the surname field (e.g., `Иван | Петров Сидоренко` or without a surname at all). If exact surname searches fail, search by given name + patronymic + locality and filter locally.
- **Patronymic vs. ancestral byname (*родовое прозвание*):** When a recorded patronymic contradicts the known father's name but every other household detail fits, check whether the form is an ancestral byname derived from a grandfather or earlier forebear—keep `as_written` and verify via household/marriage records.
- **No fixed surname (pre-1850s peasants, Bashkir/Crimean Tatar/North Caucasian records):** Early revision lists and non-Russian records may record only `Given + Father's name` or `Given + Father-ogly`; the root of a later 20th-c. surname may appear as an ancestor's given name in 19th-c. lists.
- **Compound names & dual-parent patronymics:** If a parent used two given-name forms (e.g., Yiddish/Russian or compound given name), children's patronymics may derive from *either* form.

### Exact-match database query matrix (OBD Memorial, GWAR, FNP, Books of Memory)
When a database requires exact matches on every filled field, changing one field at a time misses records with two variants. Build a focused, logged query matrix:
1. Full `Surname + Given + Patronymic` (with/without `ё`, full vs. short patronymic `Данилович`/`Даниилович`)
2. `Surname + Given` (blank patronymic — note some portals like FNP treat blank patronymic as "no patronymic recorded")
3. `Given + Patronymic` **without surname** + year/locality (essential when a surname is heavily distorted or missing!)
4. Maiden + every married surname + masculine/feminine ending (`-ов`/`-ова`, `-ский`/`-ская`, `-ин`/`-ина`)
5. Pre-reform Cyrillic, local language, and justified Latin transliterations (`Evgeniy`/`Evgeny`, `Dmitriy`/`Dmitry`, German `-ow`/`-owa`/`sch`/`tsch`, Polish `sz`/`cz`/`rz`)
6. `Name + relative / historical locality / military unit / occupation`.

---

## Germanic Languages

### German

| Form | Example | Usage |
|------|---------|-------|
| Base | Müller | Standard |
| Wife ("geborene") | Maria geb. Schmidt | "née Schmidt" |
| Umlaut variants | Mueller, Muller | Without special characters |
| Regional | Möller, Miller | Dialect variants |

**Common issues:**
- Umlaut dropping: ü→u, ö→o, ä→a (or ue, oe, ae)
- ß → ss or s
- Regional dialects: Schmied/Schmidt/Schmitt all = "smith"
- Prefix "von" may be dropped or added inconsistently

---

## Romance Languages & Romanian (Bessarabia / Bukovina)

### Romanian / Moldovan (Bessarabia, Bukovina, Transnistria)
Records alternate between Russian Cyrillic (pre-1918, MSSR 1940–1989) and Romanian Latin (1918–1940, 1941–1944, MASSR 1932–1938, post-1989). Common search-hypothesis pairs (never automatic proof):
- `Иван` ↔ *Ion, Ioan*; `Георгий` ↔ *Gheorghe* (≠ *Grigore/Grigorie*); `Василий` ↔ *Vasile*; `Дмитрий` ↔ *Dumitru, Mitru*; `Константин` ↔ *Constantin, Costache*; `Степан` ↔ *Ștefan*; `Яков` ↔ *Iacob*; `Фёдор` ↔ *Teodor, Toader, Tudor*; `Афанасий` ↔ *Atanasie, Tănase*; `Параскева` ↔ *Paraschiva*.
- Kinship markers: *fiul lui X* (son of X), *fiica lui X* (daughter of X), *a lui X* (of X), *n.* / *născută* (née), *mort născut* (stillborn).
- Phonetic cues: `ă` → э/а/е, `â/î` → ы/и, `ș` → ш, `ț` → ц, `ce/ci` → че/чи, `ge/gi` → дже/джи, `che/chi` → ке/ки. Watch for double surnames/aliases (*«X, он же Y»*).

### French

- "dit" names: Pierre Boucher **dit** Belleville — alias used interchangeably with surname
- "de" particle: may be dropped in records or emigration
- Regional forms: Breton, Occitan, Alsatian variants of French names

### Italian

- `di` or `fu` before a given name names the father: `Mario Rossi di Giuseppe` is Mario Rossi, son of Giuseppe. `fu` means that the father was dead
- "di" / "de" / "del" / "della" inside a surname, as in `Di Napoli`: place or family prefixes, sometimes dropped
- Feminine endings: -a (Maria Rossi → sometimes Maria Rossa in older records)
- Regional dialect spellings vary significantly (Sicilian vs. Tuscan vs. Venetian)

### Spanish / Portuguese

- Double surnames: paternal + maternal (García López)
- "de" particle: María de los Santos
- Portuguese: modern names often put the mother's surname first, then the father's. The position of a surname does not prove which parent it came from. In older parish books, surnames can differ between brothers and sisters. See [names in Portuguese parish books](portugal-parish-records.md#names-and-spelling)

---

## Scandinavian Patronymics

Until 1800s–1900s, surnames were patronymic:

| Country | Pattern | Example |
|---------|---------|---------|
| Sweden | -son/-dotter | Erik Andersson = "Erik, son of Anders" |
| Norway | -sen/-datter | Erik Andersen |
| Denmark | -sen | same as Norway |
| Iceland | -son/-dóttir | still in use today |

**Farm names (Norway):** Often used as surnames — can change when a person moves to a different farm.

---

## Jewish Naming

### Ashkenazi

- **Secular name** (used in civil records) often differs from **Hebrew name** (used in synagogue records)
- **Patronymic**: Moshe ben Avraham ("Moses son of Abraham")
- **Forced surnames** (1787 Austria, 1804 Russia): often arbitrary — Goldberg, Rosenthal, Diamant
- **Matronymic** sometimes used: Rivkin ("of Rivka")

### Sephardic

- More stable surnames (often place-based: Toledo, Navarro)
- "ibn" patronymic in older records

**Reference:** [JewishGen Given Names Data Bases](https://www.jewishgen.org/databases/givennames/) lists regional Hebrew/Yiddish/secular equivalents as search leads (dictionary correspondence alone does not prove identity).

---

## Armenian, Turkic, and North Caucasian Naming

### Armenian (South Caucasus & diaspora)
- Surname endings alternate between `-ян` (`-yan`) and `-янц` (`-yants`), and may appear hyphenated or split across Russian and Armenian-language documents.
- Historical Russian↔Armenian search-hypothesis pairs include `Ованес`↔`Иван`, `Акоб`↔`Яков`, `Арутюн`↔`Артемий`, `Мкртыч`↔`Никита` (verify each family individually; never assume universal equivalence).

### Turkic & North Caucasian (e.g., Tatar, Bashkir, Kazakh, Chechen, Ingush)
- Surnames often stabilized late (late 19th–20th c.) from a father's or grandfather's given name—relatives with a shared recent ancestor can hold **different surnames**.
- Domestic vs. Russified/pan-Islamic forms: e.g., Chechen *Мохьмад* recorded as `Магомед`, `Магомад`, `Мухаммад`; diacritics/digraphs (`хь`, `Ӏ`, `аь`, `оь`) dropped in Russian forms; compound names written hyphenated, merged, or split (`Абдул-Керим` / `Абдулкерим`); `-хаджи-` / `-хажи-` / `-ходжа-`.
- Script shifts across the 20th century (Arabic → Latin → Cyrillic → Latin in several republics) create major spelling divergence.

---

## Latin in Church Records

Latin was used in Catholic records across Europe. Common patterns:

| Latin | Meaning | Example |
|-------|---------|---------|
| filius/filia | son/daughter | filius legitimus = legitimate son |
| uxor | wife | uxor eius = his wife |
| vidua | widow | vidua defuncti = widow of the deceased |
| honestus/honesta | respectable (social marker) | honesti Joannis = of respectable Jan |
| laboriosus | laborer / peasant | laboriosi Simonis = of laborer Szymon |
| de | from (place) | de Korzeniówka = from Korzeniówka |
| baptizatus est | was baptized | |
| natus est | was born | |
| obiit | died | |

**Latin name equivalents:**
| Latin | Polish | Russian | English | German |
|-------|--------|---------|---------|--------|
| Joannes | Jan | Иван | John | Johann |
| Adalbertus | Wojciech | Войцех | Adalbert | Adalbert |
| Franciscus | Franciszek | Франциск | Francis | Franz |
| Stanislaus | Stanisław | Станислав | Stanley | Stanislaus |
| Catharina | Katarzyna | Екатерина | Catherine | Katharina |
| Marianna | Marianna | Марианна | Mary Ann | Marianne |

After `filius` or `filia`, the parent's name stands in the genitive: `filius Joannis et Catharinae` is the son of Joannes and Catharina. Change `Joannis` to Joannes, `Adalberti` to Adalbertus, `Francisci` to Franciscus and `Stanislai` to Stanislaus before you search an index. For the text of a page, search the written form too: `python3 scripts/htr_search.py page.txt --term "Joannes|Ioannis"` finds `Filius Ioannis et Mariæ`, but `Joannes` alone does not. Use the `I` form only where the hand writes it. Keep the original spelling in the quotation.

---

## Transliteration, Russification, and Technical Encoding

When Polish/Lithuanian territories came under Russian rule (post-1795 partitions), names were systematically transliterated:

| Polish | Russian transliteration | Notes |
|--------|------------------------|-------|
| Kulesza | Кулеша / Кулеш | Terminal -a often dropped |
| Dąbrowski | Домбровский | ą → ом |
| Dębski | Дембский | ę → ем |
| Łukasiuk | Лукасюк | Ł → Л |
| Szerszeń | Шершень | sz → ш |
| Kondraciuk | Кондрацюк | c → ц |

**Reverse transliteration is not always unambiguous** — multiple Polish spellings can produce the same Russian form.

**Technical matching & encoding traps (when searching local files or databases):**
- **SQLite `lower()` / `LIKE` is ASCII-only:** Built-in SQLite `lower()` does **not** fold Cyrillic or accented Latin letters! Use Unicode-aware comparison such as Python `str.casefold()` on search keys while preserving `as_written` verbatim.
- **Mixed-script homoglyphs:** OCR and manual edits often mix Latin `a, e, o, p, c, x` with Cyrillic `а, е, о, р, с, х`; inspect raw characters if exact searches miss an apparently matching string.
- **Word order:** Test both `Last First` and `First Last` (especially in wartime German/Arolsen and passenger indexes where clerks frequently inverted columns).

---

## Common Traps

1. **Same person, multiple surnames**: A woman's maiden name, married name, and "z [maiden]" form may all appear as if they are different people
2. **Scribe errors perpetuated**: If a scribe misread "z Sobisów" as "Żobinca," the index preserves the error — search for both
3. **Patronymic ≠ surname**: In Russian records, "Юлианович" is a patronymic (father's name Julian), not a surname
4. **A godmother's surname:** without a word such as *devitsa* (maiden) or “daughter of”, it is most often her married name. Do not use it as her birth family. In Latin books of Polish lands, *de* before a surname marks the birth family: *Adam et Regina de Kalinskie Karlowskich* means Adam Karłowski and Regina, born Kalińska. In older entries both parents can stand under the husband's surname.
5. **"z" confusion**: Polish "z" means "from/née" — "Marianna z Dembskich" means "Marianna née Dembska," not "Marianna from Dembski"
6. **Mother's maiden name in birth records**: Usually recorded as "z [surname in genitive]" — crucial for connecting families
7. **Spelling stabilizes over time**: Earlier records have wilder variation. The same family's surname may only stabilize in the 1880s–1900s
8. **Different scripts**: Same record might exist in Latin script AND Cyrillic script (church + civil copies) — search both
