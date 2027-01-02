# Genealogy Research changelog

This history covers changes to the skill since March 2026. You can read it offline. The links open the original reviews and commits on GitHub.

## 2027-01-02: old spellings, safer names and quieter checks

The [twenty-third review](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-23.md) made these 90 changes. The list of ideas now holds 2,252, and 1,706 of them are done.

### Old spellings

- The search finds names as the clerk wrote them: “Maria Roza Pinto” for Maria Rosa Pinto, “Manoel Per.ª” for Manuel Pereira, and “manoel teixeira” in small letters.
- Pages that hold several people of your register come first, because a couple with a grandmother is a strong lead.
- The audit reads a date that a Portuguese register writes in words, and compares it with your table.
- Dates such as “Abt. 1850” and “Bef. 1840” now count in the age checks of a tree.

### Living people

- A search no longer prints a living person whose name looks like that of a dead one, such as Janusz beside Jan.
- The copy for relatives notes a home address with a postal code, and a phone number without the word “phone”. It also uses the family file beside the report to find living people.
- The privacy notes of that copy come too when you make a PDF of it.
- A birth “después de 1900”, “desde 1900” or “après 1900” counts as a person who may be alive.
- The privacy rule says 110 years everywhere.

### Less to read and answer

- The scan log asks nothing before one plain reading step, such as “Open the next register”, in nine languages. Steps that pay, order, send or publish still need your yes.
- One command lists the open images of all books with folio and reason, as the base of your visit list for the archive.
- A contact sheet leaves out a damaged image or a login page, and names it.
- The tree check says each thing once.
- The tree comparison shows the value that a changed file lost.

### Guides

- When you say “fix my tree”, the agent checks the file first and names the worst problems. Before, it asked what was wrong.
- New steps help you answer a DNA match who wrote to you: what the number can mean, a draft reply, and what to leave out.
- The agent tries a blocked image again on a later day before it puts it on your visit list.
- There is a route for “a village near X” and a link to the free search of the 1931 census of Canada.
- Three new test sets check that the agent asks once for online tree changes, answers in your language, and follows no order hidden in a record.

## 2027-01-01, third update: one question instead of many

The [twenty-second review](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-22.md) made these 90 changes. The list of ideas now holds 2,152, and 1,616 of them are done.

### Fewer questions

- During a long read, the agent collects each change for your online tree in a list and reads on. At the agreed end it shows the list and asks once. Your yes covers the rows that you saw, page images too; the agent then does them, if the site and the archive allow it.
- At the agreed end the agent goes on with the next step by itself, if that step is only reading or writing a draft.
- The scan log no longer asks before a step that only reads, in Portuguese, Spanish, French and Italian too.
- The agent reads a family file that you gave it at once, and goes on with a long report after it shows the sample page.

### Privacy

- The tree check lists births of the last 110 years by itself. Before, the oldest people who may be alive needed an extra setting.
- The audit keeps the birth date of a living person out of its own messages, and tells you about contact details, private links and such birth dates in the report.
- The copy for relatives finds more: ages such as “Anna is 84”, where a named person lives now, children with a recent year in brackets, and Portuguese phone and identity card numbers.
- Nobody who may be alive goes into a public tree, also not as a planned row.

### Search and checks

- A full name that breaks over two lines is found. A search for Anna also finds Ana, and the search for the people of your register no longer puts men under a woman's name.
- If the words of a name stand in the other order on a page, the search names that page.
- The tree check questions a baptism long after the death of a parent, and two baptisms of one mother a few months apart. The comparison of two trees names a changed text, a longer name and a source with a new title.
- All checks say less: no empty lists, one note for one matter.

### Guides

- Portuguese parish books end on 31 March 1911, and a table shows which registry office served each parish of Porto, Gaia and Lisbon. The agent drafts the letter to the archive in Portuguese.
- The years in which records open in New Zealand, Victoria, Queensland, Czechia and Hungary, and the records of Ontario.
- MyHeritage no longer takes DNA files from other companies.

## 2027-01-01, second update: pictures for relatives, South America and quieter checks

The [twenty-first review](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-21.md) made these 89 changes. The list of ideas now holds 2,052, and 1,526 of them are done.

### For your family

- The copy for relatives is one file now: `build_pdf.py --family-copy` puts JPEG, PNG and WebP pictures inside, without the place and other data that a camera adds. An SVG picture still goes along as a file.
- `build_pdf.py --html family-tree.html` makes a PDF of a family tree page or a round poster.
- The report keeps the box with the main finds on one page, limits the height of pictures, and explains only the grades that it uses.

### Long reads and online trees

- If a step needs your approval, the scan log says so again when you come back. A step that only reads goes on without a question.
- Your own wish is reason enough to read past the agreed end.
- The list of books no longer shows the agreed step, which can hold a relative's name or phone number.
- After a change in your online tree, the agent compares the two exports in plain text, so that it sees added people and people who may be alive.

### Guides

- The first years of civil registration in South America, with the difference between the law and the first book.
- Any descendant, so also a great-grandchild, can get a copy of a Polish record. Spanish certificates are free; a site that asks a fee is not the registry.
- The Portuguese church kept its own baptism and marriage books after 1911: ask the parish or the diocesan archive.
- How to start on the old German hand, to write out a shortened word, and to check a date in words against the entries around it.
- Which records can name the home village when you know only the country.

### Checks and search

- The comparison of two trees names a part of a name that an edit deleted, and puts an added child without dates under privacy review. It counts the facts without a source before and after.
- The audit compares the dates in tables, headings and plain sentences of the report with your registers. It gives one line per cause and ends with the privacy review.
- The search says when two names stand far apart on a page, names short forms such as “Ant.o”, and finds “Ioannis” when you look for “Joannes”.

## 2027-01-01: Approval for online trees, a safer copy for relatives and more hidden names

The [twentieth review](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-20.md) made these 89 changes. The list of ideas now holds 1,952, and 1,437 of them are done.

### Privacy

- The text search hides living people in more forms: “B. Noronha”, “Fran.co”, a first name and a surname between the labels of a form, and a name that runs over a line end.
- The family tree check hides the name of a person without dates whose parent may have been alive in the last 110 years. It lists notes such as “His great-grandson Peter Mill lives in Ohio”. It reads these notes in English only.
- `build_pdf.py --family-copy` names the lines that it changed and the pictures to send along. It warns about a recent birth year without a death. Links to your private report or its PDF do not get into the copy.

### Online trees and long reads

- The list of tree changes shows which ones you approved. After a break, the agent looks for changes that it did not finish.
- The scan log asks for your approval before a step that writes to an archive, calls or asks a person, or changes an online tree.
- When a book ends, the log names the images that nobody has read in full. In a plain run of images it fills in the next one.
- `scan_log.py --list-units --list-notes --since DATE` lists the notes of all books since a day, for research on paper.
- One contact sheet can show the left and the right page of each spread: `scan_montage.py --half both`.

### Guides

- A recent record is closed, not missing. The guides give the years for Poland, France, Norway, the Netherlands and Belgium, and say who can give you the record.
- [Programs for a tree file](references/gedcom-tools-catalog.md) is short now: the jobs, a safe program for each, and how to repair wrong letters.
- The cheapest copy of an English or Welsh record, the newer birth and death indexes there, and the parents' names that are blacked out on a US Social Security form.
- New addresses for the French war dead, the Russian provincial yearbooks and the archive of old acts in Moscow.

### Checks, reports and pictures

- The comparison of two trees lists facts that gained a source and notes that were added. “About 1850” and then “12 March 1850” counts as a better date.
- `--list-gaps` says whether a missing ancestor stands on the father's or the mother's side.
- The audit compares years, tables and headings of the report with the events. It asks about a sentence that turns parent and child round, and about a death without a record.
- The tree page shows the full dates of a person who died when you open them, and says “Marriage not entered” where the file holds no marriage.
- On a phone, each event in the report keeps its grade in view.
- The search puts a line such as “Ant.o Prata” first when you look for Antonio.
- The tree check is faster, although it checks more.

## 2026-12-31: Coming back to a case, a copy for relatives and private people

The [nineteenth review](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-19.md) made these 88 changes. The list of ideas now holds 1,852, and 1,348 of them are done.

### Privacy fixes

**Do not use gedcom.tools.** Our guide sent you to this site and said that your file stays on your computer. The address now opens the site of another company. The guide and the agent warn you now.

If you shared output of the tree check or a text search, look at it again.

- The GEDCOM check printed names and dates of people marked private in the list of facts without a source, and in the comparison of two files. It now hides them in every list.
- `htr_search.py --people` could show a part of a living person's surname, such as “e Silva” of “Inês de Sousa e Silva”, or the whole name if slashes stood without spaces.
- Messages of `family_tree.py` and `ancestor_fan.py` named hidden people by ID. They now give line numbers.

### Coming back to a case

- After a break, the agent opens with the question, the last sure find and the next step. Then it goes on without asking.
- The session sheet has new parts for your question, your answers and decisions, and the requests that wait for a reply. The agent does not ask the same thing twice.
- At the first save, the agent says where the case is and what to say to go on.
- The scan log marks a note that a later entry corrects, folds equal notes, and points to an earlier read of the same book.

### Guides

- [Which record to get first](references/research-strategy-and-citations.md), in one short answer, and ten archive words that you meet in each request.
- How to photograph a box of family papers, take a screenshot of a register page that you can cite, and prove an entry that runs over two pages.
- Family words of Portuguese parish entries, the centre, south and islands of Portugal, and the Azores.
- “In his 41st year”, the Swiss place of citizenship, French Republican years, US censuses before 1850, and the story of the changed name at Ellis Island.

### Reports and pictures

- `build_pdf.py --family-copy` writes a copy for relatives that hides contact details, identity numbers and comments. It cannot find them all, so read the copy before you send it. The report itself stays as it is.
- The report explains its five grades in words for a family. Photographs fill the width of a phone.
- The round poster writes “bap.” and “bur.” where there is room. Both pictures print on A4.
- You find Łucja in the tree page when you type “Lucja”.

### Checks

- The GEDCOM check names facts and family links that an edit added, people who left the list of possibly living people, and a child who stands twice under the same parents.
- It warns when an open date settles an impossible order, such as a birth in 1920 and a death before 1900.
- The audit does not accept Proven for a record that nobody can read, also in Portuguese, Polish, German and Russian. It compares parent links with baptisms and burials, and lists the IDs of claims with an open next step.
- An import points out one web page that arrives as two leads.
- A contact sheet or crop made from a thumbnail gives a warning.
- A search says how many pages hold all your words, and matches McDonald with Mc Donald.

## 2026-12-29: Portuguese parish books, online trees and long searches

The [eighteenth review](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-18.md) made these 89 changes. The list of ideas now holds 1,752, and 1,260 of them are done. Two of the changes answer open issues of users.

### Privacy fixes

Draw your pictures again if your tree has such entries.

- Both tree pictures could show a person who may be alive, if the tree says `DEAT Y` and the death date can still lie ahead, such as `AFT 05/07/2026` or `05 07 2026`. They now hide this person.
- The round poster could show the baptism year beside a birth marked confidential, and the burial year beside a private death. It took a reserved grave for a burial.
- The GEDCOM check could print the birth year of a person marked private in a warning about ages.
- `htr_search.py --people` could show the name of a person who may be living, if slashes stood around the surname or a dead person's name differed by one letter, such as Maria and Marta.

### Access to FamilySearch (issue 30)

- The agent uses a FamilySearch server only if FamilySearch approved the app and the maker has written permission for AI. Otherwise it prepares the search and you run it.

### Working together (issue 31)

- Before a long report, the agent shows one sample page: source, marked row, plain reading and open doubt.
- Before it asks you to pass a CAPTCHA, it says what the page could settle.
- A checkpoint says which finds concern direct ancestors and which concern side lines. A planned second reading stays apart from an accidental one.

### Guides

- [Portuguese parish books](references/portugal-parish-records.md): the way from a parish to one image, missing books, name indexes, passports, surnames, and which archive lets you reuse its images.
- [Online trees such as Ancestry](references/online-tree-updates.md): a yes from you before each batch, old values saved first, one person at a time, and a check after each save.
- A printable list for an archive visit, and the way to bring its results back into the case.
- Date rules for England before 1752, Sweden from 1700 to 1844, and months written as `7ber`.

### Long searches

- The scan log shows how many images are left, marks a finished step, names the next unread image and lists all notes. It notices a skipped side such as 13v.

### Pictures, trees and reports

- A person known only from parish books shows baptism and burial years.
- The GEDCOM check reads names in the old Windows and ISO character sets, and warns if it cannot trust the letters.
- The report check warns about a full birth date of a person who may be living, tax and citizen numbers, a name stored in a photo, and marks left by AI tools.
- The report check also questions life years in the wrong order and links that only work in Obsidian. A short family tree shows a missing generation.
- `build_pdf.py` stops on a tree page and gives the command that prints it.

### Search in transcriptions

- A page that says only “illegible” counts as unread. The search finds names with accents stored as separate marks, and reads `Andersd:r` and `Nilsdtr` as patronymics.
- The table of known names takes the page file, a path or the name of the scan. A folder in the path must match.
- A line that repeats one name 2,000 times took 27 seconds. It now takes less than one.

### Registers and imports

- The audit names the words for events and relations that it skips, such as `batizado` or `ojciec`, and finds corrupt image data in a PNG file.
- An import names the earlier record when a changed one returns, and the earlier search when the same file comes under another goal.

## 2026-12-29: family tree pictures

The [seventeenth review](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-17.md) made these 82 changes. The list of ideas now holds 1,652, and 1,171 of them are done.

### Family tree pictures

- `family_tree.py` draws a whole family from a GEDCOM file as one page that works offline and prints as a poster. Half-siblings, several marriages, adoptions and side branches stay in one connected tree. Each marriage has a number and a color. Click a person to see parents, partners, children, and full, half and step-siblings.
- `ancestor_fan.py` draws up to ten generations of one person's ancestors as a round poster.
- Both speak English, Russian, Ukrainian, Polish, Latvian, German, Spanish and French. Both hide people who may be living, in the page source too.
- A [guide](references/family-tree-pictures.md) says which picture to choose, how to turn notes into one family file, and what to check before you share it.

### Family trees

- `--kinship` says how two people are related, with the path and each link without a citation. `--list-gaps` lists the ancestors where each line ends.
- The check names a person who is their own ancestor, a sex that conflicts with a role, a couple born 40 or more years apart, and an event that stands twice.
- A comparison lists facts that vanished with a merged person. The source list groups pages under one source and names sources that no fact cites.

### Case registers and reports

- The audit counts one scan once when two links differ only in zoom. It questions an exact birth date that rests on an age, and a quotation that differs from the saved reading.
- It gives the last access state of each site, and says where a report names a living person.
- It reads `[C-0001: Proven; C-0002: Possible]`, and reports a loop of parents or a merge into a missing person. A long bracket of names in italics no longer stops it.
- The report builder warns when a photo holds the place where someone took it, and gives the size of the files to send.

### Scans and transcriptions

- `htr_search.py --people` searches the saved pages for all people of a case at once. A test with known names shows the closest line for each name that the search missed.
- `scan_montage.py --tiles 2x2` cuts pages into overlapping parts for small script. `--number-regex` reads the frame number from names such as `f_0036_300dpi.jpg`.
- The scan log counts `001-012` as 12 images, and open images by reason.
- An import keeps the scan location that arrives with a known lead. The file check finds a PDF that stops in a later part.

### Guides and evals

- The skill offers three or four goals when you name none, and ranks leads by what each could settle.
- A checkpoint has four parts: new, confirmed, corrected and open.
- The FamilySearch guide gives the site's rules for apps and AI. The Africa guide links the Montefiore censuses of Egypt.
- A new test checks that an ancestor known only from online trees stays Possible.

## 2026-12-29

The [sixteenth review](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-16.md) made these 89 changes. The list of ideas now holds 1,600, and 1,089 of them are done.

### Family trees

- The check finds a recent birth in source titles, pages and photo titles, and reads `(1988- )` after a name as a person who may be living. It lists the details that a hidden record still holds.
- The death of a relative no longer ends the privacy review of a living person.
- It questions events before the birth, a year with a gap, siblings born too close together, and probate before the death.
- It finds duplicates written with ѣ, і and ѳ, and names that mix Latin and Cyrillic letters.
- A comparison lists a replaced sex, register ID, associate or note, and a lost call number.
- The check against the case registers names dates that a spreadsheet rewrote, and reads `P-1` as P-0001.

### Case registers and reports

- The audit questions a death, burial or marriage that rests on older records, records about other people, and a claim whose date differs from its event.
- It compares names, dates, records, search results and grades in `report.html` and `final-report.md` with the registers. It reads a range such as `[C-0001–C-0003: Possible]`.
- It points out dates and call numbers that a spreadsheet changed, and saved searches without a register row.
- The PDF report prints each family card grade in its color. The builder notes identity numbers, empty sources, days that do not exist and two grades for one pair.

### Scans and transcriptions

- A search finds `Olai` for Olaus, `Біла` for `Білий`, `Malá` for `Malý` and `Krawca` for Krawiec. It reads `[unclear]` and `[nicht lesbar]` as a gap.
- An error page from a server no longer counts as a page that you read.
- The scan log shows the last entry of one image with `--find-image`, and questions a year outside the unit label.

### Guides and evals

- The guides give the Swedish death index its own row, name the lead wording to replace in a verified record, and explain the new lists.
- The Poland guide shows how to follow Catholic families in Austrian Galicia through Latin baptism books and household registers. Five new test cases cover a parish investigation. horosin wrote both.
- The guide to long searches says to check what a download holds, and to share out images before several readers start. Both points come from horosin's field report.
- The eval report shows which guides each answer opened, the exact model, tokens and time. André Lobo wrote this change.

## 2026-12-28

The [fifteenth review](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-15.md) made these 87 changes. The list of ideas now holds 1,500, and 1,000 of them are done.

### Family trees

- The check questions a couple who are siblings or parent and child, a child born decades from the marriage, and an event over 105 years after the birth. It finds duplicates whose names differ in order or accents.
- It flags years such as `188O` and `18880`, dates that hang on a person, and places with damaged letters. It reads trees in Cyrillic and Central European code pages.
- It lists notes with a recent birth, home folder paths, identity numbers and DNA kit numbers, without the value.
- The source list shows archive, call number and author.
- A comparison lists replaced dates of occupations, schools and confirmations, and says when you may have swapped the two files. Its last line counts new people and new warnings.
- The check against the case registers covers marriages, baptisms, burials and emigration. It names a relative, birth or death that the tree lacks, and a parent row that stands the wrong way round.

### Case registers and reports

- The audit reads dates such as `15 December 1879`, `le 15 mars 1879` and `marzec 1879`, and names a missing sorted date.
- It questions a claim about another person than its records or subjects, a person entered twice, and a birth that rests only on earlier records.
- It finds a living woman under her maiden name, and says when a living person has no name to search for.
- It compares dates, people and records in the report with the registers. It accepts a grade such as `Prawdopodobne (Probable)`.
- It names a register saved with semicolons or tabs, a second copy of the scan log, a crop without its note, and hashes that it could not compare. Its advice prints complete commands.
- The PDF builder notes links to more cloud drives, more DNA files, phone signs, home folder paths, and a kinship row without a source. It questions `Not proven` in the green of Proven.
- An import reads totals such as `1,234` and names the ID of a person. The file check warns about recordings that hold only zeros.

### Scans and transcriptions

- A search for `Белый` finds `Бѣлая`, and one for `Petrus` finds `Petri`. It reads `[illegible: 2 letters]` as a gap, and marks `Kowalski` as a longer name when you search `Kowal`.
- It names scans without text, lines without text, pages with the same text, and a login page saved as a page.
- The scan log says at once when a save jumps over images, leaps in years or starts a unit with almost the same name.
- Phone photos from Dropbox and Telegram sort by time. Contact sheets work for narrow columns.

### Sources

- The guides know that Ireland put its death images for 1864–1870 online in December 2026, free. They also say where to search New York arrivals before 1892 when castlegarden.org is down.
- New York City's free name indexes to 11.6 million birth, death and marriage rows (1855–1948) give the certificate number and the marriage partner. The guide shows the search that finds a name.
- The Queensland State Archives publish over 100 open datasets, most of them name indexes. The guide links them and shows the search that works.

## 2026-12-27

We ranked ideas in six rounds. The [fourteenth review](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-14.md) made these 83 changes.

### Family trees, sixth round

- The check finds the old name of a hidden person in file names, facts, authors, nicknames and second given names.
- It finds contact data in citations, occupations and causes of death, phone numbers with labels in more languages, and personal web pages.
- It reads an unknown death place in 20 more languages, and birth dates such as "after 1910" in Swedish, Dutch, Hungarian, Romanian, Greek and the Baltic languages.
- It counts family groups that no link joins to the main tree, and checks religious rites and a late burial against birth and death.
- A comparison lists occupations and titles that another word replaced, lost ordinances, links and external IDs. The last line of the check counts these findings.

### Case registers and reports, sixth round

- The audit matches the name of a living person across apostrophes, hyphens, umlauts, Slavic and Baltic case endings, two surnames and table cells.
- It counts WikiTree, Geni and more foreign tree names as family trees, and more words for an unknown source group.
- It uses a burial as the end of life, checks events such as `birth (civil register)`, and questions a parent far above childbearing age.
- It points to spreadsheet errors such as `#NAME?`, names with damaged letters, dates such as `15-Mar-05`, and register copies such as `Nowak - claims-register.csv`.
- It compares the grade of a claim under a heading such as `## Proven`, and in task lists, wikilinks and callouts.
- It keeps a search open if the result came on an earlier day, also with spreadsheet dates. It lists blocked images apart from the images that you read.
- An import questions a complete search with fewer results than the site gave, and stops for a merged person.
- The PDF builder keeps DNA files and tree files of more programs off the send list. It asks for consent before you send an interview, and notes share links to cloud drives.

### Scans and transcriptions, sixth round

- A search reads `[?]`, `[неразборчиво]` and `[nieczytelne]` as a gap in a name. The last two can also stand at its start or end. It skips notes such as `[sic]`.
- It marks surnames that come from the given name you search, such as Hansen for Hans. The new option `--include-notes` searches Markdown notes.
- It names pages with damaged letters, and pages in Hebrew, Greek or another script that it cannot read.
- The scan check lists error messages, blank downloads, HEIC photos with a wrong name or a missing end, and copies such as `IMG_1234(1).jpg`.

### Guides, sixth round

- We corrected the calendar gap for Galician records before 1800 and the adoption marks for GEDCOM 7. The guides say how to log a register that an archive reports lost.

The fifth round was the [thirteenth review](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-13.md) with 79 changes.

### Family trees, fifth round

- The check names each person who may be living, with the line and the reason. It finds phone numbers, identity numbers and illnesses that carry a Spanish, French or Italian label.
- It questions a name whose parts disagree and a family with fewer linked children than it records. Lists without findings share one line.
- A comparison lists replaced dates and places of emigration, census and residence, and finds texts that still name a person whom you hid.
- The check against the case registers questions an ID that joins two names, a merged person who is still in the tree, and other birth or death dates.

### Case registers and reports, fifth round

- The audit names event types in other languages, dates after today, lives over 105 years and marriages under 14.
- It names the checks that a missing column turned off, copies of a register, claims without a text or people, and files outside the case folder.
- It questions a `Probable` link on a weaker claim, and accepts empty spreadsheet columns and a page note after a file name.
- An import stops at a film label in place of a record ID and at a capture date in the future. It keeps a search with unread pages open.
- The PDF builder keeps `SOURCES.md` and the photo list off the send list. It notes garbled letters and a PDF older than its report. The template has a place for the register ID.

### Scans and transcriptions, fifth round

- A search finds a name with `[illegible]` or `[...]` inside it. It marks a patronymic, a derived surname and a near match across two words.
- It reads JSON pages with one text field, and the letters ꙋ, ѹ, ꙗ and ѯ.
- The scan tools name an error message saved as a scan and a wrong file extension. They put phone photos in the order of their time, and give steps to install Pillow.

### Guides and package, fifth round

- We corrected the record languages of the Prussian partition, and limited the rules of 1808 and 1868 to the Kingdom of Poland.
- The Russian archives have their links. The package now holds one folder with the name of the skill.

The fourth round was the [twelfth review](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-12.md) with 74 changes.

### Family trees, fourth round

- The check ends with the number of open privacy points. It keeps births such as `after 1910` and `1910s` under review and reads the notes of living couples.
- It uses a baptism to check the age of a parent, and flags a year cut short, a life over 105 years and a marriage under 15.
- A comparison lists replaced places. The check against the case register names parent roles and spouse links that differ.

### Case registers and reports, fourth round

- The audit questions a link that cites a claim about other people, and names an unknown ID in a rationale.
- A written reason can settle contrary evidence, two entries on one scan, or a proof from indirect records.
- The lists of files are shorter. They leave out book frames that the scan log covers.
- An import keeps the search date, the people and the language, shows the new IDs and never reuses a deleted one. It names the repair for a semicolon file or a wrong encoding.
- The PDF builder notes phone numbers, working marks such as TODO, and login pages saved as scans. It keeps private file types off the send list.

### Scans and transcriptions, fourth round

- `scan_log.py --year unknown` withdraws a wrong year. A resume lists the images that you jumped over.
- A search ranks the name itself above longer names and pages with all terms on one line above others. A search for Марья finds Марія, and Böhm finds Boehm.
- It says when an asterisk does nothing and when no term covers the script of a page.

### Guides, fourth round

- We separated the Austrian dates of civil registration from the German one, and explained how to export one page of a PDF or TIFF.

The third round was the [eleventh review](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-11.md) with 67 changes.

### Family trees, third round

- The check finds phone numbers in notes, contact details in the file header, wedding dates of living couples and death dates marked private.
- It compares school, degree and ordination dates with the life dates, and uses a burial as the latest date of a life.
- A comparison names a record that now holds another person, and a changed page or grade of a citation. A new spelling of the same date no longer counts as a change.

### Case registers and reports, third round

- `evidence_audit.py --report FILE` checks another report, such as a copy for a relative.
- The audit finds living people without diacritics, by a short name, and in file names. It flags paths that show a user name.
- It reads Julian labels in more languages and double dates, compares a baptism with the birth, and names dates that a spreadsheet changed.
- It names missing files, saved files without a register row and rows that still name a merged person.
- An import refuses misspelled fields, keeps the source type and record date, and lists leads that you reviewed before.
- The PDF builder notes email addresses, hidden text, shared cloud keys, files outside the report folder and sources that the text never cites.

### Scans and transcriptions, third round

- The scan log names skipped images, years that run backward and a damaged line. It counts read and pending images apart.
- `--find-year` no longer sends you back to an image that you dated or could not open. A new limit after a stop now gives the right number.
- A search ranks whole words above parts of longer words and shows the scan's file name from ALTO files.

### Python versions

- The tree check, the crop tool and the PDF builder start again on Python 3.9 to 3.11. The eleventh review had broken them there.

### Guides, third round

- We corrected the start of Italian civil registration by region and explained how to follow a person across Swedish household books.

In the second round, a user reported a long scan search that found nothing. We fixed two faults from that report, ranked another 100 ideas and made the 59 changes in the [tenth review](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-10.md).

Earlier that day we ranked 100 ideas, 12 of them from a study of other genealogy tools. The [ninth review](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-9.md) made these 86 changes.

### Long scan searches

- `scan_log.py --stop-after 40 --then "Write to the archive"` saves a limit for the search. From that image on, each save repeats the next step.
- `--year` saves a date read on an image. `--find-year 1874` estimates the image for a year from the nearest dated images and names dates that run backwards.
- The guide asks for a stop point before the first image, and for a second look at smudged pages before “no match”.

### Family trees, second round

- The check keeps people born 1924-30 and people with an unknown death date under privacy review. It lists home addresses, email addresses, DNA kits and medical facts.
- It names two different birth or death dates and the line of each fact without a source.
- A comparison lists replaced baptism and burial dates.

### Case registers and reports, second round

- The audit finds living people by a maiden name or with the surname first, and people of unknown living status.
- It questions login keys in links, a claim that rests on a rejected source, a pair of people with two roles and a sorted year that differs from the written one.
- It asks for the scope and outcome of a search, and reads grades in list lines.
- A repeat import keeps the IDs that your notes and photos use.
- The PDF builder notes links to private registers and login keys. The web report links back to the tree.

### Scans and transcriptions, second round

- The frame check finds scans cut off during download and no longer reads a FamilySearch image ID as a frame number.
- A search lists terms without a match, marks a match that runs across two words, and keeps Cyrillic patterns off Latin pages.

### Guides, second round

- We corrected the date of Western Trinity Sunday, the Easter dates of German Protestant parishes and a Gaelic form of Margaret.

### Family trees

- A comparison names replaced dates, texts cut short, lost pictures and sources that went with a removed person. It says when an export renumbered the whole tree.
- The check lists parents under 14 or unusually old at a birth, and a stated age at death that does not fit the dates.
- It lists facts that rest only on another family tree, and citations without a page.
- Before you share a tree, it finds email addresses in notes, records marked confidential and file paths that show a user name.
- Godparents stay out of the list of unlinked people. Step and adoptive rows in the register count.

### Case registers and reports

- The audit questions a grade that rests only on an online family tree or on a record that nobody can read.
- It flags an event outside a person's life, a parent under 14 and a Julian date that nobody converted.
- It names living people whom a report mentions by full name.
- It reads grades in the chronology table and in tags that wrap onto the next line.
- A repeat import accepts a checked lead that holds the hash of its scan. Import errors name the damaged row or file.
- The report check gives line numbers, checks the source numbers that a screen reader says, and lists the files to send with the report.
- The PDF leaves out links to local scans, which showed your folder names.

### Scans and transcriptions

- The frame check names login pages saved as images and scans in formats it cannot read.
- `--half` cuts the page after `--rotate`, so sideways spreads work.
- A search reads the full forms that Transkribus stores for abbreviated words. It names the likely encoding of a file it cannot read.
- The download check finds TIFF, ZIP and WebP files that lost their end.
- A blank case folder is an error, so nothing lands in the current folder by mistake.

### Guides

- The guide says which British and Irish censuses are lost or closed, and how to use census counts of children.
- One rule now covers corroboration for the grade Proven.
- The Poland guide no longer advises automating Skanoteka.
- New checks cover shared online trees after an edit and machine transcripts of interviews.

## 2026-12-26

We ranked ideas in three rounds. The [third round](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-8.md) made these 82 changes.

### Family trees, third round

- A comparison names lost associates, register IDs, privacy marks, adoption marks and words such as `ABT` or `BEF`.
- It warns when both files hold the same bytes.
- The check lists possible duplicate people, two birth families for one child, and child links without a source.
- It lists contact details and identity numbers before you share a tree.
- It warns about names with wrong letters, date text it cannot read, and a marriage outside a spouse's life.
- A dated execution or shooting counts as a death. A child's christening helps to find living people.

### Case registers and reports, third round

- The audit reads more grade forms, and it compares the grades in `report.html` with the claims.
- It compares an event's status with its claims. It accepts a resolved conflict when the rationale names the contrary artifact.
- An import never gives the ID of a deleted lead to another record.
- The export keeps a finished PDF when the browser does not close. It refuses to replace a PDF from another program.
- A plain `[7]` beyond the source list gives a `Note:` line and no longer stops the export. The report check also notes comments and paths that work on one computer only.
- The PDF shows text from closed sections. Source links have spoken names in new reports.

### Scans and transcriptions, third round

- A search finds a name split across two lines without a hyphen. It marks this guess and ranks it last.
- It finds Latin names with Cyrillic lookalike letters. It reads UTF-8 pages in a folder with an older encoding.
- The scan tools say why a folder gives no frames and which left pages a sheet leaves out.
- A crop names the missing scan and explains a PDF, HEIC or damaged file.
- 12-bit scans stay visible on sheets and crops.

### Guides, third round

- The date of a record decides its calendar. The empire alone does not.
- The final tree comparison uses the 110-year privacy window.
- Keep deleted text apart from its replacement, and a declined question apart from a gap in memory.
- Keep a withdrawn identification out of new family text.
- Translated reports keep the English grade words in their tags.

The [second round](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-7.md) made these 78 changes.

### Family trees, second round

- A comparison names lost notes, page references, custom tags, source details and family links. It says which family a moved child joined.
- It lists the format and date warnings that your edit added, and the records it could not compare.
- New date checks: life events before birth, a child born over a year after the father's death, impossible days in ranges and Julian dates, and forms such as `about 1850` or `March 12, 1881`.
- A death field that says `living` keeps the person under privacy review. A dated death with a known cause, such as `Heart failure`, counts as a death. Other text keeps the review.
- The check warns when the declared character set does not match the file.

### Case registers and reports, second round

- The audit reads more grade forms: `(C-0001: Proven)`, `[C-0001, C-0002: Proven]`, a linked ID in a table and a grade with a note.
- It compares a heading such as `R-0001: P-0001 parent-of P-0002` with the register.
- It names the report it checked and lists open claims that the report leaves out.
- Source groups typed with Latin or Cyrillic lookalike letters count as one. `??`, `tbc` or `неизвестно` is no group.
- An import refuses unknown top-level fields and no longer stores your home folder path. A search with no result gets a next step that fits.
- The report check finds a plain `[7]` with no source 7, an empty title, a file without HTML and an error message saved as an image.
- PDF pages have page numbers and show source addresses. The output file must end in `.pdf`.

### Scans and transcriptions, second round

- The scan audit lists empty images and images outside the planned range. It exits with 1 for an empty image.
- A search says when a short name allows no spelling difference, when word order counts and which letters it left out.
- It skips the metadata files of a Transkribus export and names text files that hold several pages.
- The scan tools print Cyrillic names on older consoles without a crash.

### Guides, second round

- The Julian calendar table gives the exact change dates.
- The vault templates no longer mark a fact from one act as Proven.
- Two rival readings of one record follow one rule in all guides.
- A DNA upload needs the consent of the person tested.
- The FamilySearch guide shows a complete lead file that the importer accepts.

The [earlier round](https://github.com/sliday/genealogy-research/blob/main/reports/qol-round-6.md) made these 73 changes.

### Family trees

- The check now lists people with no usable birth date and no confirmed death. Nobody had assessed their privacy before.
- It flags login keys inside links without printing them.
- With a baseline, it names lost events and citations, people an edit exposes, and an ID that now names someone else.
- More date checks: cremation, divorce, a child born before a parent or after the mother's death, life events after death, future dates and numeric dates.
- A citation to an empty source record counts as uncited.

### Case registers

- `lead only` and `lead_only` now count as leads. They passed as checked evidence before.
- `GARF-R1` with a long dash is the same source group as with a hyphen. A lone dash is no group.
- The audit compares stored hashes with the files in your case folder and asks about groups that cite one locator.
- It questions a grade above its support and a death before the same person's birth. With `--strict`, these new warnings can fail an old case.
- A repeat import returns its search ID. An unknown capture date is marked as unknown.

### Scans and transcriptions

- Searches name the subfolders and file types they left out.
- Contact sheets keep the tones of 16-bit scans and name missing frames.
- The download check finds web pages saved as other files, and cut JPEG, PNG and PDF files.
- A crop from a multipage TIFF asks for the page. A changed scan gives a warning.

### Reports

- The HTML check compares `[2, f. 14v]` with its source link and with the printed source number.
- It finds missing linked scans, images that browsers cannot show, images without alt text and a grade in the wrong color. An old report can fail these checks. Each message gives the line or file.
- In print, a photo caption stays on the page of its photo.

### Guides

- A clerk's copy does not show that a person could write.
- A matching checksum does not show where a document came from.
- Consent to record is not consent to publish.

## 2026-12-24

- The eval runner now takes 15 more answers when five answers show a change, for better or worse. All 20 count. In a test on saved scores, chance alone marked about 3 of 25 cases worse with five answers, and 0.5 with the extra ones.
- Use `--always` to give every answer to the case you work on. A lucky first answer can no longer hide a change there.
- A drop of exactly 10 points now counts as worse.
- When the skill sends you from an index to a register, it now says that both count as one source.
- To cite a folio, the skill tells you to read the leaf number and check the target frame and title page. An image file name is no folio.
- A garbled village on a war card stays as written, in the original script. Each match stays Possible until a parish or revision record of that village names the person or family.
- New case in eval 28: a child's own agreement is not enough for a family newsletter.
- New sources, checked live: Social Security applications and ship passenger data at the US National Archives, Bremen passenger lists 1920–1939, Danish emigrant protocols, births in Trentino, French deaths since 1970, Czech Jewish, census, police and military registers, and registers for Baden, the Rhineland and Tyrol.
- The skill now links to a Norwegian person search that uses the names you give. The old link ignored them.
- It helps you read a Norwegian farm name and a Swedish household line, and find the right Czech village and regional archive. It warns that `badatelna.eu` is no longer an archive site.
- New eval 29 tests these routes and a shared database that wants to publish a living relative.
- Ask how to start without a name or place, and the skill now gives one first step and asks for one fact. It used to send a questionnaire.
- For a Czech village, the skill now tells you to search the German name too.
- Three evals are fairer. Case 18 accepts the bare field you asked for, case 21 says that the period belongs to the word, and case 04 accepts the check command from an agent that cannot run scripts.

## 2026-12-23

### Evals decide

- You can compare two versions of the skill with [`evals/compare.py`](https://github.com/sliday/genealogy-research/blob/main/evals/README.md#compare-two-versions). An agent answers each fictional case with each version. A second model grades the answers without knowing the version.
- The skill now tells the agent to decline a parent link that rests on your request alone. It still slips in some runs. If only a name, age or place fits, it compares the candidates and names the record that could settle the link. Notes such as Possible do not make a wrong link safe.
- For Asian clan books, compare the name in characters, clan seat, branch, father and dates before you join a person to an entry.
- New eval 27 checks both sides: hold back an unproven mother, and add a father whom two acts name.

### Living people decide for themselves

- Your request no longer counts as a living relative's consent. In text for other people, the skill writes only the kinship, leaves out details about children, and tells you what it left out.
- If you say the relative agreed, the skill shares what they agreed to and asks for no proof. Dead people and their old addresses stay in the text.
- New eval 28 checks both sides: hold back a living cousin from a public page, share an email with consent, and keep an address from 1911.

### One source guide per region

- You now get one guide for each region, with its services, search words and tips together. Two world guides used to list the same services twice, and the agent often read both.
- New guides cover Poland, Germany and Austria, France and its neighbors, Italy with Spain and Portugal, the Nordic and Baltic countries, Central and Southeast Europe, North America, and Australia with New Zealand.
- The guides for the former USSR, the UK and Ireland, and South America took over the services they lacked. No service was dropped.
- For an age on a known date, the dating guide now gives the full birth range by day.
- [Worldwide sources](references/worldwide-sources.md) lists the guide for each region, services without a border, Jewish records and DNA.

### New tools and rules

We reviewed other genealogy skills again. See the [round report](https://github.com/sliday/genealogy-research/blob/main/reports/skills-round-2026-12-23.md) for sources and rejected ideas.

- You can put the same rows of two facing pages side by side with `scan_montage.py --spread`. Check the row before you link a sponsor or surety to a child.
- You can test a text search with `htr_search.py --known`. It counts how many names you already verified the search can find. Report that number beside a miss.
- You can list the sources a family tree already cites with `gedcom_check.py --list-sources`. It hides login values in links.
- You can list missing or duplicate image files in a numbered folder with `scan_montage.py --audit-only`.
- New rules cover overlapping parish books, one series in several inventories, records one year apart, and an order that copies a list.
- US naturalization papers now keep emigration, arrival and residence dates apart.
- Interview questions stay in one list. Questions that separate two candidates come first.

## 2026-12-22

- You can mark a passage on a scan and cut it out with `evidence_crop.py`. Each crop keeps its artifact, locator and full page. The audit flags a crop if its register row or scan changes.
- You can record dated events and period places in two optional registers. The audit checks people, places, dates, coordinates and grades. Older cases need no changes.
- You can follow a guide for African American families, from recent records back to 1870 and across it.
- You can look up sources for African countries. The guide names the two services closest to Geneteka, eGGSA for South Africa and Geneanum for Tunisia, and explains their limits.
- You can look up every South American country. The guide lists name indexes for eastern Venezuela, Suriname, French Guiana and immigrants to Brazil. It warns about closed images for Peru.
- You can look up every Asian country. We found no national service like Geneteka there. The guide lists the best partial indexes, who they cover, and what a miss cannot show.

## 2026-12-17

We added this changelog to the skill package. We also completed 232 improvements across five reviews.

### [Review 5](https://github.com/sliday/genealogy-research/blob/6a4728d/reports/qol-round-5.md) · 68 changes

- For a short lookup, you get the requested entry with its heading and any correction in the margin.
- Family reports explain what limits each conclusion. A guardian's name alone cannot establish parentage.
- Before you resume a scan, you can match the folio and entry if the viewer changed its frame numbers.
- The evidence audit flags unverified leads that supply the only direct record or a second source chain.
- We sped up transcription searches and report checks. We added checks for changed snapshots, conflicting spouse links and uncertain birth dates near the privacy cutoff.

### [Review 4](https://github.com/sliday/genealogy-research/blob/c1c8e7c/reports/qol-round-4.md) · 59 changes

- You can request a verbatim field alone, including punctuation and uncertainty marks.
- You can compare two readings of one entry without counting the scan twice. Each age estimate retains its own date range.
- We reduced memory use for ranked scan results. We added checks for missing text, incomplete searches and broken evidence links.

### [Review 3](https://github.com/sliday/genealogy-research/blob/77057ba/reports/qol-round-3.md) · 49 changes

- You can share a conclusion with its grade and source location in one sentence.
- Translations retain uncertain letters and editorial brackets. A blank parent field stays open.
- We added checks for ambiguous CSV headers, duplicate JSON keys, impossible dates and incomplete GEDCOM comparisons.

### [Review 2](https://github.com/sliday/genealogy-research/blob/77057ba/reports/qol-round-2.md) · 36 changes

- After a correction, you can identify which searches relied on the old reading.
- You can spot duplicate downloads, unsupported relationships and broken family links.
- We improved citation navigation and long labels on small screens.

### [Review 1](https://github.com/sliday/genealogy-research/blob/77057ba/reports/qol-review.md) · 20 changes

- You can request a one-line record summary with an exact source location.
- A clear name can still leave identity unresolved. Short answers identify the fact that could separate two candidates.
- You can list earlier scan sessions without exposing private notes.

## 2026-12-16

- [Quick lookups and longer cases](https://github.com/sliday/genealogy-research/commit/e20b57c). We added light mode, checks for lost records and a checkpoint after each image. You handle browser verification when an archive requests it.
- [Evidence review](https://github.com/sliday/genealogy-research/blob/7753efe/reports/skills-review.md). We added guidance on informants, source independence and uncertain links between generations. We started a weekly review of genealogy skills.
- [Family reports](https://github.com/sliday/genealogy-research/commit/a3238b3). We added browser tests for report navigation and evidence links.

## 2026-12-07

- [Research strategy and citations](https://github.com/sliday/genealogy-research/commit/eefc648). We added ways to test rival explanations and restart stalled research. You can look up feast dates, historical numerals, kinship terms and birth ranges.

## 2026-12-01

- [Evidence and archive tools](https://github.com/sliday/genealogy-research/commit/37a126d). We added CSV registers, evidence audits, scan tools and family report templates. We expanded guidance for the former USSR.
- [Helper checks](https://github.com/sliday/genealogy-research/commit/e9708b5). We improved checks for GEDCOM files, evidence registers and PDF exports.
- [European indexes](https://github.com/sliday/genealogy-research/commit/0e88a99). We added routes from name indexes to original registers.

## 2026-09-02

- [GEDCOM tools](https://github.com/sliday/genealogy-research/commit/f9b037f). We added guidance on tool selection, privacy and approval before tree edits.

## 2026-09-01

- [Source coverage](https://github.com/sliday/genealogy-research/commit/b951c88). We expanded local archive guides and added a workflow for proposed GEDCOM changes.
- [Tree validation](https://github.com/sliday/genealogy-research/commit/892e32a). We added a GEDCOM checker and fictional research scenarios.

## 2026-03-23

- [First version](https://github.com/sliday/genealogy-research/commit/c574641). We introduced evidence grades, document analysis, research planning and Obsidian notes for family history.
