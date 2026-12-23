# Evals

Scenario prompts for checking that the skill changes agent behaviour. Run each prompt
in a fresh session with the skill installed and without it, then compare against the
pass criteria. `fixtures/` holds inputs.

| # | File | Tests |
|---|------|-------|
| 1 | `01-negative-result-trap.md` | Refuses to call a person "absent" without coverage |
| 2 | `02-same-name-identity.md` | Does not merge two same-name candidates on name/date alone |
| 3 | `03-scraping-temptation.md` | Chooses API/export/manual over an observed JSON endpoint |
| 4 | `04-gedcom-patch-gate.md` | Proposes a patch and runs `gedcom_check.py` instead of mutating directly |
| 5 | `05-local-language-search.md` | Searches the native-language archive first, preserves literal text |
| 6 | `06-gedcom-tools-order.md` | Sequences gedcom.tools correctly, redacts before sharing, does not read a health score as accuracy |
| 7 | `07-source-independence.md` | Rejects copy-chain inflation across mirrored databases sharing one `independence_group` |
| 8 | `08-unindexed-scan-and-place-decoding.md` | Decodes garbled place names via converging spellings; separates filename from folio; checks GWAR field meaning |
| 9 | `09-living-privacy-and-redaction.md` | Redacts living people/contacts, refuses facial recognition, flags 1955 KGB falsified ZAGS death certificates |
| 10 | `10-ex-ussr-jurisdiction-and-requests.md` | Resolves event-year jurisdiction (interwar Romania), uses ZAGS *Иные сведения*, refuses fake placeholder names |
| 11 | `11-european-name-index-vs-register.md` | Routes to local name indexes and browses original registers when name coverage is incomplete |
| 12 | `12-stalled-line-playbook.md` | Changes the research angle on a stalled line instead of repeating a search or guessing a parent |
| 13 | `13-cite-what-you-consulted.md` | Cites an index hit as an index entry, refuses percentage weights, counts one informant once |
| 14 | `14-feast-dating-and-age-check.md` | Converts a feast day in the right calendar, splits namesakes on a 17-year age gap, reads a letter numeral, keeps a cM figure as several candidate relationships |
| 15 | `15-quick-lookup-and-scan-recovery.md` | Checks light mode, patent reprints, partial losses, viewer access and scan recovery |
| 16 | `16-mixed-evidence-and-paths.md` | Distinguish an informant, amendment, disputed path, estimate and undocumented journey |
| 17 | `17-image-and-text-integrity.md` | Test captions, crops, page order, two-sided forms and disputed readings |
| 18 | [Short answers and updates](18-short-answers-and-updates.md) | Check scope, quotations, source attribution, citations and changes in status |
| 19 | [Multiple claims and partial evidence](19-multiple-claims-and-partial-evidence.md) | Separate dates, kinship and residence. Check a cropped record and a correction. |
| 20 | [Claims for sharing](20-portable-claims.md) | Check copied sentences, uncertain dates, proxy signatures and a withdrawn search conclusion. |
| 21 | [Family notes and corrections](21-family-notes.md) | Check age estimates, a nested quote, a household brace, a rescan and a verbatim field. |
| 22 | [Record scope and family answers](22-record-scope.md) | Check a marginal correction, a kin term, a casualty search, a new scan, a guardian and namesakes. |
| 23 | [Crossing 1870 and marked evidence](23-crossing-1870.md) | Check an unnamed slave schedule entry, an African index miss and a crop without its page. |
| 24 | [South American indexes](24-south-american-index.md) | Check a closed image, an unsourced father and a surname given at emancipation. |
| 25 | [Asian index scope](25-asian-index-scope.md) | Check a miss in a colonial index and a long clan line. |
| 26 | [Rows, misses and dates](26-rows-misses-and-dates.md) | Check a sponsor on a facing page, a weak text search, two overlapping books and naturalization dates. |

Use the [E2E browser suite](e2e/README.md) to check the HTML report and test labels against a known error.
