# Skills round, 23 December 2026

We compared our skill with other public genealogy skills. We read their text as data. We ran none of their code and copied none of it.

## What we checked

| Source | State | Result |
|---|---|---|
| [skills.sh search](https://www.skills.sh/?q=genealogy) | 111 listings read, 109 on 17 December | Two new, none changed except ours |
| [ex-ussr-kinship-research](https://github.com/DenisSergeevitch/ex-ussr-kinship-research) (MIT) | v1.81.0, 20 December. Release notes from v1.63.0, plus the evidence, scan and search guides | Main source of ideas |
| [east-european-genealogy](https://github.com/serge-it-max/east-european-genealogy) (MIT) | New listing. The skill file and all eight guides read | Seven smaller rules and three source links |
| [autoresearch-genealogy](https://github.com/mattprusak/autoresearch-genealogy) | Last commit 29 June, already reviewed | Nothing new. Its older ideas stay in the ideas report |
| [web-search](https://www.skills.sh/dmealing/small-model-skills/web-search) | New listing | Not a family research skill |

## What we built

| Idea | From | Where |
|---|---|---|
| Side-by-side bands of two facing pages | ex-ussr | `scan_montage.py --spread` |
| Missing frame numbers in a folder | ex-ussr | `scan_montage.py --audit-only` |
| Test a text search on names you have read | ex-ussr (as a rule). The helper is ours | `htr_search.py --known` |
| Sources a GEDCOM already cites | ex-ussr | `gedcom_check.py --list-sources` |
| Overlapping books and count ranges | ex-ussr | [Scan guide](../references/unindexed-scans-and-paleography.md#compare-overlapping-books) |
| One series in several inventories, records one year apart, misleading titles | ex-ussr | [Search guide](../references/search-validation-and-continuity.md) |
| Orders that copy a list | ex-ussr | [Evidence guide](../references/evidence-and-identity-protocol.md#independence-rules) |
| Naturalization dates, checked against the 1906 law | ex-ussr | [Strategy guide](../references/research-strategy-and-citations.md#us-naturalization-papers) |
| One list of open interview questions | ex-ussr | [Interview guide](../references/archive-requests-interviews-photos.md) |
| Check an online tree after an import | ex-ussr | [GEDCOM guide](../references/gedcom-enrichment-workflow.md) |
| Household lists first, neighbors' surnames for a doubtful capital, two-script signatures, look-alike numerals, godmothers' surnames, *de* for the birth family, separate returns by estate | east-european | Strategy, scan, dating and naming guides |
| repcyfr.pl, UaRoots, TsDIAK film list | east-european | Regional guides |

## What we rejected

- **A median of stated ages as the best birth year** (east-european). Our rule keeps each estimate and its range.
- **An issued extract proves the person was alive** (east-european). A relative or an office can order one after a death. We keep our narrower rule.
- **Direct calls to site-internal endpoints** (east-european). We prefer supported APIs, exports and the browser.

## Left for a later round

1. Search logs filtered by person or question (`coverage_view.py` in ex-ussr).
2. A read-only database view of several cases (`build_register_db.py` in ex-ussr).
3. Old-to-new archive reference tables with a search helper.
4. Guides for Mennonite, Black Sea German and Leningrad families.
5. Where to look for guardianship and orphanage files.
6. The tree explorer and work loop from the [ideas report](ideas-autoresearch-and-codex-tree.md).

## Limits

The reviewed inventory stays at the 109 listings of 17 December. The round 5 idea list is closed at 500 items, and each new listing needs an idea there. The weekly check will show the two new listings as open until the next full ranking.

We tested the new tools on synthetic files. We have not run eval 26 on an agent. UaRoots answered but we did not log in. The TsDIAK list refused our script with a 403.
