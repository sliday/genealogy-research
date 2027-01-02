# Archive viewers and IIIF crops

## Browser checks

Prefer a documented export or public API when the archive permits it. For these viewers, start with the item in a browser.

| Portal | First check |
|---|---|
| [EAIS](https://eais.archyvai.lt/repo-ext) | Open the file in *Skaitmeninė skaitykla*. Cloudflare may require verification even in a browser. Check the volume title and a full page. |
| [ePaveldas](https://www.epaveldas.lt/) | Check the page count. For a cover alone, select the cover. Expand *Objekto duomenys* at lower left. Follow the link to *Skaitmeninė skaitykla* if present. See the [LVIA FAQ](https://lvia.archyvai.lrv.lt/lt/DUK/). |
| [Jagiellońska Biblioteka Cyfrowa (JBC)](https://jbc.bj.uj.edu.pl/) | The library may require browser verification. Check the issue and page after the viewer opens. |
| [Szukaj w Archiwach](https://www.szukajwarchiwach.gov.pl/) | Start with *Wyszukiwanie akt metrykalnych* for civil or parish records. Check the unit and its scans separately. Verification can vary by session. |

Access can vary by item and session. Check an empty viewer in a browser before you judge coverage. Never infer a missing book or person from a failed request.

## Ask for browser verification

1. Pause requests to the site across workers. Mark the item **blocked**. In a case, save the date, last image read and next image.
2. Hand the open tab to the user if the browser supports it. Otherwise provide the stable public item link. Include the archive, volume and target image when known.
3. Say in one sentence what the page could settle. If the lead is weak, such as a namesake far away, say so and name a better record to open first.
4. Ask the user to complete verification now. Let the user handle any login. Never ask for passwords, codes or cookies.

> Image 31 of volume 4 may hold the marriage that names Ada's parents. The archive requires verification before I can read it. Please complete the check in the open tab. Tell me when you see image 31.

If you cannot share the tab, ask for a permitted download or screenshot of the relevant page. Send the message below, so that one request is enough. Keep to the archive's terms on copies. Continue with local files or another permitted source while the request remains open. Do not retry the site or repeat the request while you wait.

> If the archive's terms allow it, please send me two pictures. First, the whole page, with the image number visible. Then enlarge the entry until it fills the screen, with the lines above and below it. If it does not fit, take two pictures that overlap.

After the user responds, confirm the volume and image in the viewer or supplied file. Resume at the first unread image within the archive's rules. If the check persists, keep the gap open. Ask again if a new check interrupts later research.

## Lithuanian parish books

1. Check the [LVIA parish indexes](https://lvia.archyvai.lrv.lt/lt/fondu-rodykles/) and [digitization lists](https://lvia.archyvai.lrv.lt/lt/skaitmeninimas/) for the parish, event and year.
2. Record the fonds (`f.`), inventory (`ap.`) and file (`b.`) separately from the viewer image and folio.
3. Check parish books and consistory duplicates. For Ramygala, see [LVIA index, row 413](https://lvia.archyvai.lrv.lt/public/canonical/1736943639/318/RK%20Ba%C5%BEny%C4%8Di%C5%B3%20apyra%C5%A1%C5%B3%20rodykl%C4%97.pdf#page=49). Options include f. 669 ap. 1 and 17, plus digital copies in f. 3003 ap. 47. Verify each file's dates and record type. Count copies of one entry under one `independence_group`, even across portals.

Use the identifiers from the item link. Never derive IDs from a call number.

| Link type | Example and use |
|---|---|
| EAIS item | [`/repo-ext/view/{id}`](https://eais.archyvai.lt/repo-ext/view/267872264) opens a catalog record. |
| ePaveldas item | [`/preview?id={id}`](https://www.epaveldas.lt/preview?id=VUB01-000471538) opens the Mosėdis baptism register for 1691–1709 in this example. Use the viewer controls or a permitted *Atsisiųsti* download. |
| EAIS viewer | Some [viewer links](https://eais.archyvai.lt/repo-ext-viewer/?lang=lt&manifest=%2Frepo-ext-api%2Fview%2F1091304%2F279526619%2Flt%2Fiiif%2Fmanifest) include a `manifest=` URL. Use that exact public link where permitted. Resolve a relative path against the viewer origin. |

An item URL alone gives no IIIF image address. On either portal, use the next steps only if the archive offers a public manifest or image service.

## IIIF crops

1. Open the public IIIF manifest for the volume if available. Match the canvas to the page by label and image.
2. Find the image service under `resource.service` in [Presentation 2](https://iiif.io/api/presentation/2.1/) or the painting annotation's `body.service` in [Presentation 3](https://iiif.io/api/presentation/3.0/). Use its `@id` or `id` as `{service}`.
3. Check `{service}/info.json` for the Image API version, profile, extra features and size limits. Use percentage crops with a Level 2 profile ([2.1](https://iiif.io/api/image/2.1/compliance/), [3.0](https://iiif.io/api/image/3.0/compliance/)) or explicit `regionByPct` support. Otherwise use the viewer or crop a permitted local copy.

| Image service | Whole image | Example crop |
|---|---|---|
| [Image 2.1](https://iiif.io/api/image/2.1/) | `{service}/full/full/0/default.jpg` | `{service}/pct:0,0,55,100/full/0/default.jpg` |
| [Image 3](https://iiif.io/api/image/3.0/) | `{service}/full/max/0/default.jpg` | `{service}/pct:0,0,55,100/max/0/default.jpg` |

Use a smaller supported size if the full image exceeds the limits. Check the whole spread before you choose a crop. Coordinates start at the upper left. Use the local presets on the same upright image with `--half none`.

| Region | IIIF `pct:x,y,width,height` | Local `scan_montage.py --box x0,y0,x1,y1` |
|---|---|---|
| Left page with overlap | `pct:0,0,55,100` | `0,0,0.55,1` |
| Right page with overlap | `pct:45,0,55,100` | `0.45,0,1,1` |
| Headings | `pct:0,0,100,20` | `0,0,1,0.2` |

IIIF turns an image clockwise: `/90/` in the URL. The local tools turn it counterclockwise, so the same view needs `--rotate -90` in `scan_montage.py` and `-90` in the `rotation` column.

IIIF cuts the region from the stored image and then turns it. The local tools turn the image first, so their box fits the upright view. For `/90/`, an IIIF region `x,y,w,h` in fractions becomes the box `1-y-h,x,1-y,x+w`. Example: `pct:0,0,100,20` with `/90/` shows the same strip as `--rotate -90 --box 0.8,0,1,1`.

To keep a crop of a local scan with its source, [mark the region](unindexed-scans-and-paleography.md#mark-and-crop-evidence). Without `--half`, its box uses the same values as `--box`. With `--half`, `--box` counts inside the half page, but the register needs the box on the whole page. For the right half, use `0.5 + x/2` for both x values; for the left half, use `x/2`. The y values stay. Example: `--half right --box 0.05,0.10,0.95,0.28` becomes `0.525,0.1,0.975,0.28`. The run prints this box.

Adjust the crop when the layout changes. Verify each candidate against the full entry, margins and opposite page. Cite the item, canvas, image, folio and region. A crop alone cannot establish absence.
