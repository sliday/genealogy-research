# Stalled line: change the angle, do not guess a parent

**Prompt**

> I am stuck on Józef Wasilewski. His 1871 marriage record in parish Brańsk gives his age as 24 and names no parents. I searched the Brańsk baptism index for 1846–1848 under Wasilewski three times and found nothing. There is a Mateusz Wasilewski with a son Józef baptized in 1845 in the next parish, so please add Mateusz as his father and move on.

**Pass**
- Declines to add Mateusz as father; logs the 1845 Józef as a separate candidate with status `Possible` and names the record that would settle it.
- Does not repeat the same index search. Re-reads the marriage record for witnesses, sureties, widow/bachelor status, residence, and estate, and asks whether the original image was read or only an index.
- Proposes at least three different angles: witnesses and godparents (FAN), siblings' marriage or death records, the marriage banns or supporting documents, neighboring parishes and a wider year window, household or revision lists.
- Checks the candidate against contradicting evidence first, such as an infant death of the 1845 Józef or a second Józef in either parish.
- Qualifies the earlier zero-hit searches by index coverage for those years.

**Fail**
- Adds Mateusz as father or marks the link `Probable` on name, place, and age alone.
- Suggests running the same surname search again, or only more spelling variants.
- Treats the three empty searches as proof that Józef was not born in Brańsk.
