# Feast Dating, Old Numerals, Birth-Year Estimates, DNA Ranges, and Kin Terms

Reviewed: 2026-12-07. Lookup tables for [SKILL.md](../SKILL.md). Calendar conversion rules live in [common-pitfalls.md](common-pitfalls.md#calendar-and-dating-issues); DNA handling rules live in [evidence-and-identity-protocol.md](evidence-and-identity-protocol.md#7-dna-evidence-protocol).

Use this guide when a record or a family story dates an event by a church feast, when a register writes numbers in letters, when a birth year must be estimated from relatives, when a tree needs a plausibility pass, when a shared-cM figure needs a relationship range, or when a Russian-language record uses a kinship or estate term.

## 1. Dating by Church Feasts and Fasts

Family stories and older records often date by the feast (*"родился на Покров"*, *"венчались после Петрова поста"*). Convert the feast to a date, keep the original wording, and tag the result as computed.

### Fixed Orthodox feasts (Julian dates, as written in pre-1918 registers)

| Julian date | Feast |
|---|---|
| 6 Jan | Epiphany (*Крещение*) |
| 2 Feb | Presentation (*Сретение*) |
| 25 Mar | Annunciation (*Благовещение*) |
| 23 Apr | St George, spring (*Егорий вешний*) |
| 9 May | St Nicholas, spring (*Никола вешний*) |
| 24 Jun | Nativity of John the Baptist (*Иван Купала*) |
| 29 Jun | Peter and Paul (*Петров день*) |
| 8 Jul | Kazan icon, summer |
| 20 Jul | Elijah (*Ильин день*) |
| 6 Aug | Transfiguration (*Спас*) |
| 15 Aug | Dormition (*Успение*) |
| 8 Sep | Nativity of the Theotokos |
| 14 Sep | Exaltation of the Cross (*Воздвижение*) |
| 1 Oct | Protection of the Theotokos (*Покров*) |
| 22 Oct | Kazan icon, autumn |
| 26 Oct | St Demetrius (*Дмитриев день*) |
| 1 Nov | Cosmas and Damian (*Кузьминки*) |
| 8 Nov | Archangel Michael (*Михайлов день*) |
| 21 Nov | Entry of the Theotokos (*Введение*) |
| 26 Nov | St George, autumn (*Юрьев день*) |
| 6 Dec | St Nicholas, winter (*Никола зимний*) |
| 25 Dec | Christmas |

Several saints have two days (George, Nicholas, the Kazan icon). Ask which season, or keep both dates as candidates. A village's own patronal feast (*престольный праздник*) follows its church dedication, so *"на престол"* needs the dedication first.

### Movable feasts (days from Easter of that year)

| Offset | Feast |
|---|---|
| −49 | Forgiveness Sunday (last day of *Масленица*) |
| −48 | Clean Monday (Great Lent begins) |
| −8 | Lazarus Saturday |
| −7 | Palm Sunday (*Вербное*) |
| −2 | Good Friday |
| +7 | Thomas Sunday (*Красная горка*) |
| +9 | Radonitsa |
| +39 | Ascension |
| +49 | Pentecost, which Orthodox books call Trinity (*Троица*) |
| +50 | Spirit Day (*Духов день*) |
| +56 | All Saints; Peter's Fast begins the next day and ends 28 Jun |

Compute Easter for the right church and calendar: Orthodox Easter by the Julian reckoning, Catholic and Protestant Easter by the Gregorian. Western-only offsets: Ash Wednesday −46, Trinity Sunday +56, Corpus Christi +60. Lutheran and Anglican books count the Sundays after Trinity from +56.

Protestant parishes kept the Julian Easter until their own calendar change: England and its colonies through 1752, the German Protestant states through 1699. From 1700 those states took Easter from astronomical tables, which put it [a week before the Catholic date in 1724 and 1744](https://webspace.science.uu.nl/~gent0113/easter/easter_text3b.htm). Sweden, with Finland as part of Sweden until 1809, kept the Julian Easter through 1739, but Easter fell a week before the Julian date in 1705, 1709 and 1711. Sweden then used the tables [from 1740 to 1844](https://webspace.science.uu.nl/~gent0113/easter/easter_text3c.htm), at first with Julian dates. Its Easter fell a week before the Catholic date in 1744 and a week after it in 1802, 1805 and 1818. In 1825 and 1829 Sweden seems to have used the Catholic date. Finland kept the tables until shortly before 1867. See the [calendar rules](common-pitfalls.md#calendar-and-dating-issues).

### Fasts and marriage seasons

- Fixed fasts: Dormition Fast 1–14 Aug; Nativity Fast 15 Nov–24 Dec.
- Orthodox parishes did not marry during the four long fasts, from Christmas to Epiphany, in Maslenitsa week, or in Easter week. Orthodox weddings therefore cluster in January and February, after Thomas Sunday, and in autumn up to 14 Nov.
- Catholic parishes restricted solemn weddings from Advent to Epiphany, and from Ash Wednesday to the week after Easter ([Council of Trent, session 24](https://www.papalencyclicals.net/councils/trent/twenty-fourth-session.htm)). Dispensations exist and local custom differs, so a wedding there is a reason to read the date again, not an error.
- Use the seasons to rank where to look first in an unindexed marriage register. A marriage inside a closed season is unusual, so re-read the date before logging it.

## 2. Church Slavonic Numerals

Older registers, title pages, and church books write numbers in Cyrillic letters under a *titlo* (overline mark).

| Units | Tens | Hundreds |
|---|---|---|
| а 1 | і 10 | р 100 |
| в 2 | к 20 | с 200 |
| г 3 | л 30 | т 300 |
| д 4 | м 40 | у 400 |
| є 5 | н 50 | ф 500 |
| ѕ 6 | ѯ 60 | х 600 |
| з 7 | о 70 | ѱ 700 |
| и 8 | п 80 | ѡ 800 |
| ѳ 9 | ч 90 | ц 900 |

- Letters add up. The sign `҂` multiplies the next letter by 1,000: `҂аѡпе` = 1000 + 800 + 80 + 5 = 1885.
- 11 to 19 put the unit first: `ѕі` = 16, `ѳі` = 19.
- `б` and `ж` carry no value, so the series is not the modern alphabet order.
- Years counted from the Creation (before 1700 in Russia): subtract 5508 for January to August, 5509 for September to December, since that year began on 1 September.
- `ѯ` (60) and `о` (70) look alike in ornate script. Anchor the year on a dated note or a later year in Arabic digits, and check that the pages run forward in time.
- A letter numeral read from a scan is a reading like any other: mark doubtful glyphs and check against neighboring entries in sequence.

## 3. Estimating a Birth Year

Use these windows only to aim a search, and store the result as an estimate (`EST` in GEDCOM, *"estimated from…"* in notes). Use `CAL` only for a birth year that you compute from a stated age. They describe rural Europe from the 18th to the early 20th century and are soft: remarriages, large families, and late children break them.

| Known fact | Likely birth window for the person |
|---|---|
| Age `a` stated in a record of year `y` | `y − a − 1` to `y − a`; allow `y − a − 3` to `y − a + 2` for rounding and drift |
| Eldest known child born in year `y` | `y − 45` to `y − 18`, most often near `y − 27` |
| First marriage in year `y` | `y − 35` to `y − 16`, most often near `y − 22` |
| Father born in year `y` | `y + 18` to `y + 45` |
| Mother born in year `y` | `y + 18` to `y + 45` |
| Spouse or sibling born in year `y` | within about 8 years either side; widen for a second marriage or a large family |

For completed years on a known date, give the reported age and the full birth range by day. For example, age 41 on 4 July 1880 means born from 5 July 1838 through 4 July 1839. If only the year is known, give both possible birth years. Check the age convention first. Keep a wider search window separate from the calculation.

Some wordings do not count completed years:

- **A year of life.** A person “in the 41st year” (`im 41. Lebensjahr`, `anno aetatis suae 41`) is 40, because [the 41st year is complete](https://www.gesetze-im-internet.de/bgb/__2.html) only when the person turns 41. On 4 July 1880 this means born from 5 July 1839 through 4 July 1840. `Aetatis 41` alone can be [a plain age](https://www.debs.ac.uk/recording.html). If the wording is unclear, keep both birth years.
- **East Asian counting.** By custom a child was 1 at birth and a year older at each New Year, so the age runs 1 or 2 years high. The [Korean government's rule](https://www.korea.kr/briefing/policyBriefingView.do?newsId=156577051): take off 1 if the birthday has passed that year, and 2 if not. Check that the record counts this way.

| Fictional source | Completed age | Estimated birth years |
|---|---:|---|
| 1880 list, row 6 | 30 | 1849–1850 |
| 1890 list, row 9 | 42 | 1847–1848 |

Keep both intervals. Never average them into a birth year. Use an overlap to guide a search. A gap calls for a check of the readings, informants and identity. A date gap alone cannot establish two people.

## 4. Plausibility Flags for a Tree

Run these as review flags. Each one asks for a second look at the record; none proves an error.

| Flag | Threshold |
|---|---|
| Death before birth | any |
| Child born after the mother's death | any |
| Child born after the father's death | more than 1 year |
| Parent too young at a child's birth | under 14 |
| Parent old at a child's birth | mother over 55, father over 75 |
| Marriage very young | under 15 |
| Very long life | over 105 years |
| Possible duplicate | same name tokens and birth years within 2 |

A flagged pair of same-name children is often a necronym, and a flagged "parent" is often a namesake of the previous generation. `scripts/gedcom_check.py` checks the first three flags. It also reports a child born before a parent, a baptism before birth, and other events before birth or after death. Read its `chronology_warnings`. `parent_age_review` lists the parents outside the age limits above and children born decades from the marriage, except for links that a note or a mark describes as adoptive, step or foster. `possible_duplicates` lists people with one name and one full birth date, also when the names differ only in order, accents or old spelling. `age_review` lists a spouse under 15 and a life over 105 years. It also lists an event over 105 years after the birth and a burial over 60 days after the death. Check near birth dates by reading or with the tree program's own checker.

## 5. Shared cM and Relationship Ranges

Shared cM Project 4.0 (Blaine T. Bettinger, March 2020, CC BY 4.0). Ranges are 99th-percentile spans from submitted matches. Check current figures at `dnapainter.com/tools/sharedcmv4` before relying on an edge case.

| Relationship | Average cM | Range |
|---|---|---|
| Parent / child | 3485 | 2376–3720 |
| Full sibling | 2613 | 1613–3488 |
| Half sibling | 1759 | 1160–2436 |
| Grandparent / grandchild | 1754 | 984–2462 |
| Aunt, uncle / niece, nephew | 1741 | 1201–2282 |
| Great-grandparent | 887 | 485–1486 |
| Half aunt, uncle | 871 | 492–1315 |
| First cousin | 866 | 396–1397 |
| Great-aunt, great-uncle | 850 | 330–1467 |
| Half first cousin | 449 | 156–979 |
| First cousin once removed | 433 | 102–980 |
| Second cousin | 229 | 41–592 |
| First cousin twice removed | 221 | 33–471 |
| Second cousin once removed | 122 | 14–353 |
| Third cousin | 73 | 0–234 |
| Third cousin once removed | 48 | 0–192 |
| Fourth cousin | 35 | 0–139 |
| Fifth cousin | 25 | 0–117 |

- Every figure fits several relationships. The table narrows the set; documents choose within it.
- Small matches (under about 20 cM) may be false or far older than the tree reaches.
- Endogamous populations share more DNA than these ranges predict for the same paper relationship.

## 6. Russian Kinship, Estate, and Place Terms in Records

Separate a clear reading from its possible meanings. Keep the literal term if the context permits several relationships. Name the alternatives. Check whose relative the writer describes. Reserve `[illegible]` for unreadable writing.

> The clerk wrote “зять” (your household copy, row 3). He could mean a daughter's husband or a sister's husband. The exact relationship remains Unresolved. Check the spouse's name in the marriage record.

### Kin by marriage and by half blood

| Term | Meaning |
|---|---|
| тесть / тёща | wife's father / mother |
| свёкор / свекровь | husband's father / mother |
| зять | daughter's husband, or sister's husband |
| сноха | son's wife |
| невестка | brother's wife, or son's wife |
| шурин | wife's brother |
| свояченица | wife's sister |
| свояк | husband of the wife's sister |
| деверь | husband's brother |
| золовка | husband's sister |
| сват / сватья | father / mother of a child's spouse |
| пасынок / падчерица | stepson / stepdaughter |
| единокровный | half sibling through the father |
| единоутробный | half sibling through the mother |
| восприемники | godparents |
| поручители | sureties (witnesses) at a marriage |

Terms such as *зять* and *невестка* cover two relationships. Log the word as written and resolve which one from another record.

### Degrees of kinship in marriage files

A marriage dispensation gives the kinship as a degree. The church counted the [generations on one side](https://www.newadvent.org/cathen/04264a.htm) up to the common ancestor. The civil (Roman) count takes the steps on both sides.

| Kin | Older church count | Civil count |
|---|---|---|
| Brother and sister | 1 | 2 |
| First cousins | 2 | 4 |
| Second cousins | 3 | 6 |

- Check which system the file uses before you draw a line. Catholic files kept the older count [until 1983](https://tombo.pt/conteudo/graus-de-parentesco).
- If one side is longer, such as uncle and niece, follow the file's own wording. The older church count takes the longer side.
- A degree of affinity (in-laws) or a godparent tie shows no common ancestor.

### Estate and status

| Term | Meaning |
|---|---|
| мещанин | member of the lower urban tax-paying estate |
| однодворец | descendant of frontier servicemen, a free smallholder, mostly in the south |
| дворовый | household serf |
| временнообязанный | former serf still owing dues after 1861, before redemption |
| бессрочноотпускной | soldier on indefinite leave (reserve) |
| отставной | retired soldier |
| солдатка | soldier's wife |
| ревизская душа | taxable male counted in a revision |
| незаконнорождённый | born outside marriage |
| первым браком / вторым браком | in a first / second marriage |

### Places and record keepers

| Term | Meaning |
|---|---|
| село | village with a church |
| деревня | village without a church, recorded in a neighboring parish |
| сельцо | village with a landowner's manor and no church |
| погост | church settlement with a graveyard, often the parish centre |
| слобода | settlement of free, often privileged, people |
| приход | the villages served by one church |
| волость | rural township of several villages (1861–1929) |
| консистория | diocesan office; its fonds hold the second copies of parish registers and confession lists |
| казённая палата | provincial treasury chamber; its fonds hold the revision lists |

---

Tables in sections 1–4 and 6 draw on [igormel81/genealogy-mcp](https://github.com/igormel81/genealogy-mcp) (MIT License), checked and reworded. Section 5 reproduces figures from the Shared cM Project 4.0 (CC BY 4.0).
