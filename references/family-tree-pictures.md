# Family Tree Pictures

Use this guide when the user asks for a family tree as a picture, a web page, a poster or a print. Do not draw a large tree by hand in Mermaid, SVG or HTML. Two helpers draw it from a GEDCOM file and need only Python.

## Choose the picture

| The user wants | Helper |
|---|---|
| The whole family, with siblings, half-siblings, several marriages and side branches | `family_tree.py` |
| Only the direct ancestors of one person, on one wall poster | `ancestor_fan.py` |
| A report with sources and a small tree in it | [`assets/report.template.html`](../assets/report.template.html) |

Ask nothing if the request fits one row. If it says only “a big diagram”, make the whole family tree and offer the round poster.

## Get one GEDCOM file

Both helpers need one file with the whole family in it. Separate branches come from separate files, or from people without a family link.

1. If the user has a GEDCOM file, work on a copy.
2. If the family stands in notes, registers or a chat, write a new GEDCOM file from them. Give each person one `INDI` record and each couple one `FAM` record. A person with three marriages has three `FAM` records, and each child stands in the record of its own two parents. That is how half-siblings end up under the right couple. Leave out an unknown parent. Never invent one to join two branches.
3. Run `python3 scripts/gedcom_check.py family.ged`. `separate_family_groups` names each group without a link to the main tree. The last line of `family_tree.py` counts these groups and gives lines of the file where they stand. Ask the user how each belongs, or show it as an unlinked group.
4. A person without any date shows as “Private”, because the helper cannot tell whether they live. A note after the drawing gives the line of each of these people in the file. Look each one up in the sources. Add `1 DEAT Y` only if a source shows the death. An old date of a child is no such source. With a death date that can still be ahead, such as `BET 2020 AND 2090` or `05/07/26`, the person stays private, also with `DEAT Y`. Write the year with four digits.
5. Add a link only if the evidence allows it. A drawn line looks like a proven one. Mark a disputed parent with `2 STAT challenged` under `FAMC`, an adoption with `2 PEDI adopted` and a foster child with `2 PEDI foster`. The picture gives each its own sign. Never leave such a link unmarked, because it then looks like a birth. The pictures leave out a parent marked `2 STAT disproven`.

## Draw the whole family

```sh
python3 scripts/family_tree.py family.ged -o family-tree.html --lang en --title "Kalniņš family"
```

The page works without internet. Click a person to see parents, partners, children, and full, half and step-siblings by name. A number and a color mark each marriage, and the same color runs down to its children. If the dates do not settle the order of the marriages, the color stands without a number.

A person known only from parish books shows the baptism and burial years, such as “bap. 1761 – bur. 1820”. The helper uses them only where the birth or death has no date.

- **Language:** `--lang` takes `en`, `ru`, `uk`, `pl`, `lv`, `de`, `es` or `fr`. It changes the labels, not the names.
- **A large tree:** the helper draws up to 5,000 people. A sheet with hundreds of people is wide and low. For a print, take one part with `--person @I12@ --generations 3`. `--focus` means the same as `--person`, in both helpers.
- **Print:** press “Print poster” and save as PDF. `--paper` takes `A4` to `A0`. A note says if the names or years are too small to read on that paper, or if the sheet is larger than A0. Pass the advice on.
- **A file to send:** many phones open a PDF more easily than a web page. Make it yourself instead of asking the user to print.

  ```sh
  python3 scripts/build_pdf.py --html family-tree.html
  ```

  The PDF has the size of the sheet. On a Mac, `sips -s format png -Z 3000 family-tree.pdf --out family-tree.png` makes an image of it. `build_pdf.py` takes the pages of both helpers.

The last line of the output counts the people, the hidden people and what the page left out. Tell the user these numbers. The notes with lines or IDs are for you, not for the shared page.

## Draw the ancestors of one person

```sh
python3 scripts/ancestor_fan.py family.ged --person @I1@ -o ancestors.html --paper A2 --lang en
```

The person stands in the center, and each ring is one generation back. A wide sector has more known ancestors behind it. Siblings and second marriages do not appear. The poster holds up to ten generations of ancestors. If names do not fit, choose larger paper or fewer `--generations`.

**An image to send:** a messenger shows a PNG at once. On a Mac, draw the poster with `-o fan.html`. Then:

```sh
python3 scripts/build_pdf.py --html fan.html
sips -s format png -Z 2546 fan.pdf --out fan.png
```

On Linux or Windows, draw it with `--paper A2 -o fan.svg` and run the browser with full paths. The program is `google-chrome` or `chromium` on Linux, and `chrome.exe` or `msedge.exe` on Windows:

```sh
google-chrome --headless=new --disable-gpu --hide-scrollbars --user-data-dir=/full/path/chrome-temp --window-size=1587,2245 --force-device-scale-factor=1.134 --screenshot=/full/path/fan.png file:///full/path/fan.svg
```

This image has 1800 × 2546 pixels. The window fits A2 only: with larger paper the image loses people at the edge.

Look at the image before you send it.

## Put a picture in a report

The report template has a place for a picture. Draw the round poster as SVG, in the folder of the report:

```sh
python3 scripts/ancestor_fan.py family.ged --person @I1@ --paper A4 --generations 4 -o fan.svg
```

```html
<figure class="docfig"><a href="fan.svg"><img src="fan.svg" alt="Ancestors of Ada Roe, four generations"></a></figure>
```

If the center says “Private”, write `alt="Ancestors, four generations"`. Leave the name out of the caption and the file name too.

The link opens the full picture, which a reader needs on a phone. More generations are too small to read in a report: send that poster as its own file.

`family_tree.py` writes a web page, so make a PNG of it first (see “A file to send”). Keep the grades and sources in the evidence table, because the picture shows none. Then run `python3 scripts/build_pdf.py --html report.html --check-only`.

## Before the user shares it

- Both helpers write “Private” for a person who may be living, who has no dates, or whose record is marked confidential. The page source holds no name, date or place of these people.
- `--show-living` shows living people, but never confidential records. Use it only for the user's own screen, and say that the file then holds their data.
- Read a title that you choose yourself: it must not name a living person. A note warns if it holds the name of a hidden person, also without its accents, but it misses other name forms, such as Teresas. When you draw a picture again, a note names the older PDF or PNG with the same name: make that again too.
- A picture shows links, not proof. Give the grades and sources in the report, and name each disputed link in your answer.
- Open the page and look at it before you hand it over.
- In a report, a scan that must stay readable at full page height needs `class="docfig full"`. The family copy (`--family-copy`) holds JPEG, PNG and WebP pictures itself. Send an SVG, such as `fan.svg`, with it. After a correction, make the copy again: it replaces the earlier one if nobody changed that. `--check-only` on the report says if the copy is older, and on the copy it gives the privacy notes. The copy also looks up the living people of the GEDCOM file in the report's folder and gives the lines that name them. If the folder holds several trees, name yours with `--gedcom FILE`. A PDF of an older copy is out of date too: export it again.
