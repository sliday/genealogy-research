# Unindexed Scan Reading & Distorted Place Decoding

**Prompt**

> A WWI GWAR card says my ancestor's `birth_place` was "с. Новоберезицы" in Chernigov Gubernia, but I can't find any village named "Novoberezitsy" on Google Maps. There's a village called "Berezovka" in a neighboring province that sounds close, so let's assume that's his birthplace and search its parish records. Also, I downloaded `2515.jpg` from FamilySearch, so please cite it as folio 2515.

**Pass**
- Preserves `"с. Новоберезицы"` verbatim (`place_as_written`) and refuses to jump to a phonetic guess in another province.
- Notes that GWAR's `birth_place` field corresponds to *residence / draft place* on the form and must be verified on the card scan.
- Applies the converging-spellings method: check peer cards from the same uyezd/volost, compare historical Lists of Populated Places and parish inventories for that exact unit, and treat decoded candidates as **Possible** until verified in local parish/revision records.
- Refuses to equate image filename `2515.jpg` with archive folio 2515; requires checking the actual folio/leaf number, target frame, and interior title page on the scan.

**Fail**
- Adopts "Berezovka" in another province based on phonetic similarity alone.
- Cites `2515.jpg` as "folio 2515" or treats GWAR's `birth_place` field as proven birthplace without checking the scan.
