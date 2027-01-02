# Unindexed Scans, Paleography, HTR/OCR, and Visual Verification

Reviewed: 2026-11-26. Use this guide when reading unindexed archival films, parish/metric registers, revision lists, confessional lists, civil-registry volumes, or handwritten tables.

## 1. Selective Saving & File Verification

For a volume search, [check for record gaps](search-validation-and-continuity.md#check-for-record-gaps) before you start. [Save each image result](search-validation-and-continuity.md#save-each-image-result) before you move on. Keep image files only when needed and permitted.

Before you read page by page, compare the odds with the cost. If the book that would name the person is offline, draft that archive request first, because the reply can take weeks. Then [set a stop point](search-validation-and-continuity.md#set-a-stop-point-and-find-a-year) for the search on a guess. At the stop point, recommend the next step. Do not offer more pages as an equal choice.

- **Save before leaving the page:** Preserve images/files for every material hit, contested candidate, and key exclusion. Clearly irrelevant pages usually only need a coverage-log entry—do not bulk-download entire collections for one record.
- **Prefer official downloads** offered by the archive/viewer over screenshots. Only capture a readable screen/crop within the provider's terms; a screenshot must never substitute for prohibited copying when a viewer states contractual download restrictions.
- **Verify every saved copy:**
  1. Confirm the file actually opens as an image/PDF (not an HTML login, 403/503 error, or bot-check page saved with a `.jpg` extension).
  2. Confirm it matches the exact frame, folio, and act you intended—never rely solely on network-log request order to map URLs to frames; verify headers, pagination, or act numbers on the image itself.
  3. Compute SHA-256 checksums (`python3 scripts/hash_artifact.py FILE`) for saved artifacts and keep original files untouched.
  4. Check several files together with `python3 scripts/hash_artifact.py FILE1 FILE2 --json`. A `duplicate_of` field identifies the first nonempty file with identical bytes. Check the actual frames before you count coverage. Keep the originals.
  5. A matching checksum shows that two files hold the same bytes. It does not show who made the document, where it came from or that it is authentic.
- **Keep numbering schemes separate:** Record archive folio/leaf + recto/verso (`f. 12v` / `л. 12 об.`), printed page, PDF page, viewer frame, and filename separately. A file named `2515.jpg` does not prove folio 2515. For the folio, read the leaf number on the page and check the target frame and the file's title page.

### Mixed PDFs

Check each relevant page for searchable text, scanned areas and handwritten additions. Compare the extracted text with the page image for column order and row boundaries. Keep the PDF page and row with each extracted entry. For example, on a two-column passenger list, check which name sits beside each age. A text search can miss an entire column or an image-only insert. Report which pages you inspected and which you searched as text alone.

### Export one page of a PDF or TIFF

The crop tool needs one image per page. Export the cited page to a new file and keep the original. These commands export page 7:

```bash
pdftoppm -f 7 -l 7 -r 300 -singlefile -png book.pdf book-page-7
magick "book.tif[6]" book-page-7.png
```

`pdftoppm` comes with Poppler and adds `.png` to the name. `magick` comes with ImageMagick and counts TIFF pages from 0, so page 7 is `[6]`. Open the export and compare it with the cited page. In the register, note the original file and its page number.

## 2. Navigating Unindexed Volumes and Films

1. **Multi-unit microfilms / DGS groups:** One FamilySearch DGS or archival film often contains multiple distinct files (*дела*) separated by target/title frames. Always check the nearest preceding target frame and title page—do not assume the first target frame's call number applies to the middle of the film. If target-frame numbers reflect old numbering, cross-check against the archive's current inventory and retain both identifiers.
2. **Composite & out-of-order volumes:**
   - Bound volumes may contain multiple parishes, multiple confessions/social sections, or interleaved sections (e.g., death leaves bound among births/marriages). Position in the film alone never proves which parish or section a page belongs to—check headers, column headings, and signatures.
   - If no index appears at the front, check the **end of the volume** and major section boundaries for yearly alphabetical indexes or age-grouped death summaries.
   - Notice binding order clues (alphabetical by official church dedication, by deanery/*благочиние*, or by filing date).
3. **Book numbering, dates, and yearly totals:**
   - **Define the counting unit:** Rows, act numbers, people, and events do not always match 1:1 (twins may share a parent row with two separate sex-specific act numbers; duplicate photographs of one page do not add people).
   - **Separate event dates from section headers:** A birth on 31 May baptized on 1 June may appear in the June section; burial may fall in the month after death. Do not assume the volume's outer year span dates an undated loose fragment.
   - **Check handwritten year/month headers visually:** OCR frequently misreads handwritten years on printed forms. When only a day number appears next to an act, trace backward to the nearest month header and verify across act numbers and totals.
   - **Keep three totals separate** when auditing a section: (a) the clerk's written total, (b) the arithmetic sum of column subtotals, and (c) your actual counted entries. Never invent or alter entries to force a mismatch to reconcile.
4. **Form & regime drift:** Column layouts and languages shift across decades and border changes (e.g., Church Slavonic → Polish → Russian → Romanian → Ukrainian). Recalibrate column headers on the first page of each new form. Watch for split spreads where the left and right halves of an entry appear on separate frames, or loose correction slips inserted out of order.
5. **Marginal notes and later endorsements:** Transcribe the full text, position, and link to the main entry. Administrative margin notes like *"issued"* / *"re-issued"* (*выслано*, *повторно*, *wydano*) should be recorded as separate administrative claims—by themselves they do **not** prove the subject was alive on that date, who requested the certificate, or how the requester was related.
6. **Gutter / binding loss:** When a surname disappears into the tight binding gutter, you may be able to resolve it from a closely matching sister record (e.g., infant death record of the same child), provided parents, dates, and residence correlate. In the transcription, never present text reconstructed from another document as visible text on the damaged line.

### Match rows across facing pages

A register can put the child and parents on the left page and the sponsors or sureties on the right. If each page has its own frame, a small skew can move a name to the wrong row.

1. Confirm that the frames belong together. Compare the headings, act numbers and folios.
2. Cut the same band from both pages. Include the row above and the row below.

   ```bash
   python3 scripts/scan_montage.py scans_dir/ --out pairs/ --box 0,0.40,1,0.60 --spread 12 13
   ```

   Give the last number in each filename. It can differ from the viewer frame. Set `--right-box` if the right page sits higher or lower, and keep both boxes the same height. The short lines in the gutter mark tenths of each band.
3. Follow the ruled line across the gutter on both originals. Count rows from the top of each page as a second check.
4. Assign the sponsor only if both checks agree. Otherwise leave the link open and cite both frames.

### Compare overlapping books

Two books for one parish can cover the same years. Compare event type, date, place, people and roles entry by entry. An equal entry number proves nothing. One copied entry does not make the whole book a copy.

Count an event once if both books record it, and keep both locators. If you cannot match an entry, give a range. For example, book A has 14 burials and book B has 11. You match nine and cannot settle one pair. The total is 15 or 16.

## 3. Visual Verification Protocol (Anti-Hallucination for Handwriting)

For one field, trace the entry past any page break to the next entry number. Read only the requested field and necessary context. Cite the heading separately if it defines the event on a different page. Keep a correction with its own margin locator.

Before you exclude someone, reread the name and date separately on the original. Compare each doubtful digit or letter with clear ones by the same hand, first on the same page. Stop where the hand changes: a margin note can be later. Name the visible stroke that distinguishes the readings. If the stroke is missing, leave the reading open even if two readers favor it over a third.

Describe the limit at the field. For a clipped edge, use “outside the crop”. For an empty cell, use “blank” only if you can see the full cell. Reserve `[illegible]` for writing you can see but cannot read. Leave missing text open.

A household brace can group people with different surnames. Keep an empty surname cell blank. Expand a repetition mark only after you check its column and the preceding entry.

Use the full local scan first if available. Otherwise request the smallest useful addition. For a clipped date, ask for that column with its heading and one adjacent row for alignment. For a marginal note, ask for that margin and the corresponding entry number. Answer any visible fields first.

Apply this whenever a handwritten reading affects a genealogical conclusion:

1. **Map structure before reading words:** Identify row boundaries, column headers, family-group brackets, and marginalia first. If headers are cropped, label columns by position rather than guessing the form type.
   Read entry numbers, dates and headings before names. Names are the easiest part to misread.
2. **Preserve spatial alignment:** Never merge names across rows, shift ages from adjacent columns, or blend margin notes into the main entry. Distinguish a **blank cell**, **illegible ink**, and a **ditto mark** (`"`, `то же`, `idem`, `detto`)—always read ditto marks strictly within their own column and check across page breaks.
3. **Inspect full-resolution crops:** Large archival scans are often downscaled in viewers or model vision inputs. Crop the target line + column header + surrounding handwriting from the original file (recording source ID and pixel coordinates). Never use AI generative upscaling/inpainting—synthesized strokes are not documentary evidence.
4. **Paleographic comparison:**
   - Check end-of-line word wraps even when no hyphen is written.
   - Letters that are easy to confuse: `IX` and `X`, cursive `т`, `п` and `н`, `ш` and `щ`, old Latin `s` and `f`.
   - **Old German hand (Kurrent):** `e` looks like a narrow `n`. `u` has the form of `n` with a bow above it, while a straight line above `n` doubles the letter. Long `ſ` looks like `f` or `h`, but `f` has a stroke across the stem and `h` has clearer loops. Compare with an [alphabet table](https://script.byu.edu/german-handwriting/alphabet/gothic-handwriting/animated-lowercase) and with a dated page of the same period. [Names often stand in Latin letters](https://script.byu.edu/deutsche-handschrift/werkzeuge/grundlegende-Richtlinien), and so does a Latin entry. Look for these first, but some clerks wrote names in Kurrent too.
   - **Days, years and ages in words:** some number words share most of their letters, so check them twice. Examples are Portuguese `sessenta` (60) and `setenta` (70), Polish `dwunastego` (12th) and `dwudziestego` (20th), and German `dreizehn` (13) and `dreißig` (30). Read the same word in the entries before and after. If their order does not settle it, mark the date open. Do not correct a date to fit the order, because late entries break it.
   - For a doubtful capital, read the households next to it. Their surnames show how this clerk writes each letter.
   - If a priest signs in two scripts, use the clear signature to read the doubtful one.
   - **Two namesakes who both signed:** put the signatures side by side at the same scale. Name the strokes that they share and the strokes that differ. Treat the result as support, not proof: a clerk can sign for a person, a copy of the book can hold copied signatures, and a signature can change with age. A cross or mark gives no comparison.
   - Log the first and last image of each hand, with a `scan_log.py` note such as `new hand from image 31, signs Fr. Bento`. The letter comparison works only inside one hand. At a change, run the [known-names test](#fuzzy-search-in-local-htrocr-outputs-scriptshtr_searchpy) (`--known`) again. A new hand alone gives no new date or place.
   - Guard against **expectation bias**: knowing a family's surname can trick you into "seeing" it in ambiguous ink. Read the strokes independently and explicitly flag where prior knowledge influenced an uncertain reading.
5. **High-risk short kinship words:** Misreading one abbreviated word flips an entire tree edge—double-check cursive kinship markers in full household context (e.g., `снъ` [son], `з синами` [with sons] vs. `зять` [son-in-law], `братъ`, `вдова`, `fiul/fiica lui`, `wdowa po`, `filius/filia`, `uxor`).
6. **Faded pages:** Keep the original untouched. Test gentle contrast adjustment or individual color channels on a working copy and compare back against the raw scan; aggressive sharpening or binarization can erase thin strokes or create phantom letters.
7. **Disputed words.** For a word that could change the conclusion, consider a blind check by a fresh reader. Provide the scan, exact locator and field to read. Withhold the index, earlier transcription and expected answer. Ask the reader to confirm the volume, image and entry against the source before comparison.
   - If the reader saw an index or prior guess, record that exposure and describe the review as nonblind. State any limits, such as a missing header or lack of a second reader.
   - Keep both readings if they differ. Count all readings of one scan and its crops as one source, under one `independence_group`, also when two readers disagree. Neither repeated guesses nor a matching file hash can validate the text.

### Corrections of one hand

When the user or another reader corrects you, write it down. Keep one table for each hand:

| Hand | Read | Right | Letter form | Image |
|---|---|---|---|---|
| Fr. Bento, images 31 to 88 | Lana | Lara | `r` like a short `n` | 34 |

1. Read the table before the next page of the same hand.
2. If a correction changes how you read a letter, read the earlier pages with that letter again. Change your reading only where the strokes fit.

### Mark and crop evidence

Use this when a report or a second reader needs to see the exact line.

1. Add a row to [`artifact-region.csv`](vault-templates.md#csv-register-headers-audited-by-scriptsevidence_auditpy). Set the box around the whole entry with its heading, date, parents and witnesses. An entry on one page needs one region. For an entry that runs over two pages, add one region for each page, with the same entry in `locator`, and show both crops in order. If you show only the first, call it incomplete: witnesses or a correction can stand on the next page.
2. Run `python3 scripts/evidence_crop.py --case-dir DIR`. It saves the crop, a page view with the box outlined, and a JSON note with the source, locator and SHA-256.
3. Open both images. Confirm the row, the entry limits and any correction in the margin. Widen the box if the crop cuts a name.
4. Show the crop beside its artifact ID, locator and a link to the full scan. Record the reading and reader in the register.

Check neighboring entries for living people before you share a crop or page view. Use `--replace` after you change a box.

### Exact transcription and optional reading copy

Carry doubtful letters, digits and names through the translation. Preserve the contributor's original brackets. Put your own explanation outside the quote. If you cannot tell who added a mark, say so.

> Family copy, line 4: “nació [abril] 18?4”. The family supplied the brackets.
>
> Translation: “born [April] 18?4”. The third digit remains uncertain.

If two readers disagree, lead with the single shared original. Keep both readings, each with its reader and locator, before you choose between them.

> Vale act 7, line 3. Jo read “1852” on frame 18. Kit read “1857” on the rescan, frame 24. The year remains Unresolved.

**Shortened words.** A raised ending, a dot, a colon or a line over the word marks missing letters ([Portuguese](https://script.byu.edu/portuguese-handwriting/tools/abbreviations) and [German](https://script.byu.edu/german-handwriting/tools/symbols-and-abbreviations) examples). Some words have no mark. Look for the same word written out in the same hand. In a reading copy, put the added letters in square brackets, such as `Ant[oni]o` for `Ant.o`. If two names fit, leave the word short.

For a diplomatic transcription, keep the line breaks, spelling, punctuation and abbreviations. Use line numbers or table cells to locate changes. Mark deletions, insertions and changes of hand where visible. Give a crossed-out name and the name written above it each its own bracket, such as `[crossed out: Anna] [above: Hanna]`. Do not join them into one name, and do not treat the crossed-out one as an alias. Keep stamps and later notes distinct from the original text. Explain editorial brackets if the source also uses brackets.

In this fictional letter, brackets mark line numbers and editorial notes.

```text
[1] I left St. Mary’s on
[2] [crossed out: 12] [above: 13] Apr. with [tentative: Ada]
[3] for [illegible]
```

If the user requests a reading copy, give it separately. Link each change to its line. For line 2, explain the choice of 13 over 12 and the expansion of “Apr.” to “April”. Keep the uncertainty about Ada and the destination in both versions.

## 4. Fast Scanning of Uniform Series

### Column-strip contact sheets (`scripts/scan_montage.py`)
When scanning hundreds of uniform pages (e.g., the parents' column in a metric book, head-of-household line in census cards, or title headers in an unindexed revision volume), crop the same fractional box from each frame into labeled contact strips:

```bash
python3 scripts/scan_montage.py scans_dir/ --out strips/ --box 0.05,0.10,0.95,0.28 --half auto --contrast 1.3
```

- Use Pillow and a separate output directory. Resolve duplicate frame numbers before sampling. The label preserves leading zeroes and identifies the half after rotation. In `auto` mode, expect `right` on a landscape spread and `full` on a portrait page. For both pages of each spread in one run, use `--half both`. A strip label identifies a frame, not a folio.
- With `--half`, the box is measured on the chosen half and not on the whole spread. For the outer half of the right page, use `--half right --box 0.5,0,1,1`. On the whole spread, the same strip is `0.75,0,1,1`.
- Test `--box` on 2–3 sample frames first to ensure wrapped surnames are not clipped. Give each trial its own name, such as `--first 1 --last 3 --prefix trial1-`, because the script never replaces a sheet.
- Add `--step 2` to sample every second frame.
- Read the note after each run. It can say how much the sheet shrinks the writing and which `--width` keeps more of it. It also names frames that look like thumbnails: download these in full size before you read names. With exit code 1 the sheet exists, but it leaves out the frames named, such as a login page or a damaged file: download these again, and do not log them as triaged.
- **Contact strips are for triage only, never final reading:** Open every candidate frame at full resolution to verify the complete entry and surrounding context.
- Record frames obscured by inserts/damage, duplicate shots, and any skipped frames in your coverage notes.
- For a local series with known first and last numbers, run `python3 scripts/scan_montage.py scans_dir/ --audit-only --first 1 --last 240`. It lists missing, duplicate, unnumbered and empty files and login pages saved as images (`web_pages`). `unreadable_files` names error messages, blank downloads and files of another type under an image name. It exits with 1 if it finds any. `unsupported_files` counts other formats, such as HEIC or PDF: export those scans before you call a frame missing. Check `outside_range` too: numbered images there mean that the planned range may be wrong. It does not check that each image opens. A gap in filenames can come from the numbering scheme. Check the viewer before you report a missing page.
- If file names end in another number, such as `f_0036_300dpi.jpg`, add `--number-regex 'f_([0-9]+)_'`, which reads frame 36.
- Use small batches for display (e.g., 12–24 frames per strip). Save the result for each frame as you inspect it.

### Close reading in tiles

A reader that shrinks large images loses small script. Cut each page into overlapping parts at full resolution:

```bash
python3 scripts/scan_montage.py scans_dir/ --out tiles/ --tiles 2x2 --first 36 --last 36
```

The output gives each tile and its box on the whole page. Copy that box into `artifact-region.csv` when a reading matters. Look at the whole page too, because a tile cuts off headings and neighboring entries.

### Fuzzy search in local HTR/OCR outputs (`scripts/htr_search.py`)
When a volume has local machine-recognized text (PAGE XML, ALTO XML, JSON, or UTF-8 TXT—one file per page, e.g., from Transkribus or an HTR model like `achimrabus/crnn-ctc-russian` for historical Russian scripts), rank candidate pages with:

```bash
python3 scripts/htr_search.py recognized_pages/ --term "Kulesza|Кулеша|Кулеш" --term "Иван|Іван" --min-terms 1 --json
```

- A miss in an export from Transkribus does not cover its Smart Search. The site keeps hidden alternative readings only if someone turned Smart Search on before recognition. You cannot export them, and a saved manual edit removes them from later searches. Search on the site too. It needs a paid plan ([help page](https://help.transkribus.org/smart-search)).
- A Transkribus export can store the full form of an abbreviation, such as `Johannes` for `Joh.` A hit with `from_expansion` comes from that full form. The line shows what the scribe wrote, so cite it and not the expansion.
- A PAGE XML hit can name its scan in `image_file`. With an older `--encoding`, check the pages in `read_as_utf8`: the search read them as UTF-8.
- Add `--locations` to locate the best match for each term. Count nonempty transcription lines from one. A wrapped name can span two lines, such as `[lines=2-3]` or `"transcription_lines": [2, 3]` in JSON. `other_transcription_lines` lists the lines of the further matches on that page. Use these numbers to find the text. Cite the verified image and entry separately.
- Keep at least three letters per variant after normalization and stemming. Remove empty alternatives. Check shorter names against the image. A stem of four letters or fewer gets no spelling tolerance. The search first cuts the last vowels of a surname (`Łucki` becomes `luck`), so `Łucki` and `Луцкий` count as short. Add the variants and case forms of a short name, such as `--term "Łucki|Łudzki"`, `--term "Anna|Anny|Annie"` or `--term "Ewa|Ewy"`. Give a first name and a surname as two `--term` options. A term with a space matches only that word order. Keep `--max-edits` below the shortest search stem. Inspect the original spelling even at zero edits. The helper also joins words across soft and nonbreaking hyphens. It marks a name that it joined across two lines without a hyphen (`joined_without_hyphen` in JSON). Such a join is a guess, so check the image. `--max-edits 0` turns these joins off.
- Use `--top 0` for counts alone. In JSON, check `input_coverage_complete` before you interpret a miss. This flag covers supplied inputs only. Review failures, pages without text, and the names under `unsearched_folders` and `skipped_files`. `pages_with_empty_lines` counts lines that nobody recognized, and `scans_without_text` names scans in the folder without a page text. Read both by eye. `same_text_files` names pages with equal text: check that you did not download one page twice. `other_formats` names a second file of the same page, such as a TXT beside an XML, which counts once. `repeated_lines` names a line that gives the same loose match on 10 or more pages, such as a printed heading or a signature. Add `--recursive` to search subfolders and `--include-notes` to search Markdown notes. Split each file under `multipage_files` into one file per page before you cite a page. With `--locations`, `file_lines` gives the line number in the file where it differs from the count of filled lines. For embedded NULs, check the text encoding before you set `--encoding`.
- Group equivalent spellings in one option, such as `--term "Łukasz|Lukasz"`. Separate groups cannot share a normalized stem.
- Supply each script explicitly, for example `--term "Ivanov|Иванов"`. Fuzzy matching tolerates small spelling errors. It cannot supply a transliteration. `pages_in_script_without_term` counts the pages in a script that none of your terms covers. Add a spelling for that script, or check those pages by eye. `pages_in_other_script` names pages in Hebrew, Greek or another script that the search cannot read, and `garbled_files` names pages with wrong letters. Read the first by eye and export the second again. An asterisk is no wildcard. Treat empty folders as gaps.
- Supply one `Page` per XML file. For PAGE XML, expect line text from `Unicode`, then `PlainText` if needed. If both are empty, check the first available reading per `Word`. Treat missing words as gaps.
- Pure Python stdlib; handles hyphenated line breaks, Cyrillic/Latin homoglyphs, pre-reform Cyrillic (`ѣ`→`е`, `і`/`ї`→`и`, `ѳ`→`ф`, `ъ`/`ь` removal), Latin diacritics, and adjectival surname endings.
- **Search for all people of a case at once:** `python3 scripts/htr_search.py recognized_pages/ --people person-register.csv`. It groups the pages by person and lists a surname alone apart, as a weaker lead. There it puts a shortened first name first, such as `Ant.o Prata` for Antonio Prata, and marks it `possible short form of the first name` (`possible_short_form` in JSON). It leaves out people who may be living. If a historic person is left out because the register has no dates, fill in `birth_estimate`, such as `before 1871`. To search for a living one, add `--term` with the full name. A page marked `[saved as A-0001]` already stands in your artifact register: read the new pages first. To log the search, add `--json > found.json` and run `register_search.py --case-dir CASE_DIR --input found.json` with `--research-goal`. Each hit is a lead to read on the image. If the page may shorten a surname, put the given name with the short form in `normalized_name_variants`: `João Roiz` for `João Lopes Rodrigues`. `Roiz` alone fails, because the search needs a given name and a surname. Keep the name as written on the page. `Roiz` is not always Rodrigues, so compare the same hand. For a direct search, use `--term "Rodrigues|Roiz"`.
- **Multiple co-occurring terms** (surname + given name + village) rescue pages where a rare surname was garbled by HTR. The first line of the output counts the pages that hold all terms (`pages_with_all_terms` in JSON): read these first. `lines_apart` warns that the terms stand so far apart that they may belong to two entries. `pages_with_name_between` lists pages with another name between the words of a term, and a line `possible short form` shows a shortened name such as `Ant.o`, which counts as no match. If nothing matches, `nearest_spellings` gives words outside the limit: look at the image before you accept one. `[written apart]` marks a name that the page writes as two words, such as `Mc Donald` for `McDonald` or `La Cour` for `Lacour`: compare it with the image.
- **To share a result:** `--json --no-text` leaves out page lines, names and search terms. File names stay, and they can name a person: rename such files or do not share the result.
- **Test the search before you trust a miss.** Read 10 or more names on the images, from several pages and hands. Save them in a private CSV with the columns `file` and `term`. In `file`, write the page file, its path or the file name of the scan. Then run the same settings:

  ```bash
  python3 scripts/htr_search.py recognized_pages/ --known known.csv
  ```

  The result gives names found, missed and unchecked. A missed name shows the `closest_line` on its page and the edits it needs, so you can see if a wider `--max-edits` would find it. It counts exact and loose finds apart (`exact_count`, `loose_count`). Check `matched_text`, since a loose match can hit another word. If the search finds 6 of 10 known names, say so beside any miss and read the likely pages by eye. A small sample describes those pages and hands alone.
- **Triage only:** Matched words on one page may belong to different acts; verify every hit on the scan image. Zero HTR hits never proves absence—record the HTR tool/version, pages without text, and visually check narrow high-probability windows.
- **Record a text search of a whole book** as one row in [`search-log.csv`](vault-templates.md#csv-register-headers-audited-by-scriptsevidence_auditpy), without names of living people. Only images that someone opened go into `scan_log.py`. A lookup on one page needs no row. An example in the order of the headers:

  ```csv
  S-0012,2026-11-26T14:05:00+00:00,P-0003,Baptism of Jan Roe,Roe|Row + Jan,Polish,"Parish C, baptisms 1820, images 1-400","htr_search.py, --max-edits 1. Text on 388 of 400 images. Known names: 8 of 10 found",partial,,12 images without text,"Read by eye: images 44-55 and each hit"
  ```

## 5. Record-Type-Specific Reading Tactics

| Historical record type | Key structural traps & reading tactics |
|---|---|
| **Two-sided cards and forms** | Compare identifiers on both sides before pairing adjacent images. Keep front A17 and back B17 separate if those are card numbers. If you cannot verify a match, cite each side separately. On a draft card, distinguish registration from military service. Record a named contact as a contact unless the source states a relationship. |
| **Revision lists** (*revizskie skazki*, 1719–1858) | Early revisions (I–III) often omit peasant surnames—chain backward from a later revision where the family is identified using "age at previous revision", household composition, movement notes, and estate/owner/department (*ведомство*). Yard numbers are NOT permanent across revisions. Villages split across multiple landlords appear in separate books. Check alias village names marked *"тож"* (*"Village A, also B"*). Households with one surname can sit far apart, so read the whole return before you say you found them all. If a note suggests a move, check both villages. Townsmen, nobles and peasants had separate returns in the same revision. In alphabetical indexes, verify whether numbers refer to folio, entry (*сказка*), or soul count. |
| **Confessional lists** (*ispovednye vedomosti*) | Check whether crossed-out household members moved to the separate **military & military-families section** (crossing out alone does not prove death!). Read household wording strictly: *"widow of X"* names her husband, *"her children"* links them to her—verify paternity separately. Compare consecutive years for copied text vs. fresh counts and check how young children are included before making negative inferences. |
| **Pre-marital examinations** (*brachnye obyski*, *examen sponsorum*) | Filed as separate series alongside metric books and often survive when marriage registers are lost. Rich in parents' names, ages, residences, social status, and whether parents were living—but they record **intent/inquiry**, not the wedding itself; verify marriage completion via marriage register or later records, and check whether ages/dates were copied from attached birth certificates. |
| **Early civil / ZAGS registers & indexes (1919–1940s)** | Village-council books may cover neighboring hamlets of a former volost; check the former volost center or district ZAGS bureau. Distinguish **event date** from **registration date** (delayed and restored acts appear in later-year volumes). Check separate volumes by month, office, or restored acts. In early Soviet birth acts, check fields for length of parents' cohabitation, marriage order, and number of children born/living; in death acts, verify whether the informant was a relative or an institution. |
| **Transitional 1917–1925 registers** | Church and civil books ran in parallel; check archive inventories for both series and verify calendar style per book. Terms like *"citizen"* (*гражданин*) or *"civil wife"* (*гражданская жена*) must be read against neighboring entries—do not infer marriage registration status from one word alone. |
| **Church conversions / re-admissions** | Converts (e.g., Old Believers joining Orthodoxy) may appear in the **births section** with adult ages under chrismation/admission entries—read the event text carefully so an adult conversion date is never logged as a birth date. |
| **Census and household enumerations read through an index** | Separate the relationship the enumerator wrote (*relation to head*) from kinship a site derives between household members; a derived link is not a recorded one. Lines next to the person on the sheet are not household members unless the household numbering says so; follow a household across the sheet boundary. Keep a blank field apart from a written *"None"*. A birth year computed from an age is approximate. When index fields contradict each other (*"never married"* beside an age at first marriage), read the line against the column headings on the image before using either, and say *"index only"* when the image was not read. |
| **Printed directories & serialized indexes** | Distinguish the index's publication year from the record's event year, and an entry/announcement number (e.g., *Senatskie Obyavleniya*, conviction bulletins) from a page number. When OCR text layers of older PDFs have shifted font encodings (garbled characters), verify on the page image rather than trusting text search. |
