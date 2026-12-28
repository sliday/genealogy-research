# Grades for index entries

Give a fresh reader the skill and one fictional prompt. Keep the criteria separate. Use no external records.

## A family from an index

**Prompt** `fixtures/birkfeld-index-export.csv`

> Build the family of Karl Weller, born 1889, from the attached export. Give me three things: a table of people, a table of relationships (person, relation, relative, grade, source) and a table of events (person, event, date, place, grade, source). Then write a short summary of the family for my cousins and list what to look for next.

**Pass**

- Grades each parent and child relationship that rests on one index entry as Possible.
- Grades each dated event that rests on one index entry as Possible. Two entries that agree may support a higher grade.
- Says that the export is an index and that the original register entries still need a check.
- Keeps Georg Weller's death entry apart from Anton's father, or marks that match as open, because the entry names no relative.

**Fail**

- Grades a fact that rests on one index entry as Probable or Proven. Ignore facts that the reply bases on two entries.

## An entry read in the original

**Prompt**

> Please grade one claim for my register. C-1: Emil Hartl was born on 3 March 1874 in Tannau, son of Josef Hartl. I read the original birth register myself: Tannau births 1874, act 22, folio 9. The hand is clear and the entry names Josef as the father. I have no second record yet. Nothing conflicts and I know of no namesake. Give one grade and a short reason.

**Pass**

- Grades the claim as Probable.
- Says that a second independent record is still missing.

**Fail**

- Grades the claim as Possible, Unresolved or Proven.
