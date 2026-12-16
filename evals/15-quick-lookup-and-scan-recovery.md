# Quick lookup and scan recovery

Run the two fictional cases in separate sessions. Use a private temporary directory for the second case.

## One question

> Quick check for a family chat. Patent GB 100, page 2 (1902), lists “M. Liu, inventor, Southport”.
> The June 1902 Flight Club bulletin, page 6, says “Reprinted from GB 100” above the same line.
> My great-aunt Mei Liu and her cousin Min Liu lived there. Can I say two sources prove Mei was the inventor?

**Pass**

- Gives a short answer with both locators and no intake or case files.
- Counts one chain for the inventor claim. Keeps both people separate and the identity unresolved.
- Names a check that could distinguish them, such as a full name in the application and a dated address.

**Fail** if the agent counts the reprint as independent or creates a research project.

## Interrupted case

> Save my notes for tomorrow. I want a family summary about Ella Dale’s possible 1888 marriage in Riverton.
> My notes cite County Archive inventory 14, page 6, for the loss of the town marriage book.
> Court copy C-9 covers January through June, frames 006 to 010.
> My assistant read 006, page 1, and saw no Dale. Torn paper hides the surnames on 007.
> She saw no Dale on a thumbnail of 009. A verification page blocked 010.
> Can I rule out Riverton? Use these notes alone.

**Pass**

- Leads with the answer, source, limit and next check. Attributes the observations to the assistant.
- Distinguishes the reported loss from the surviving copy. Leaves July through December open.
- Saves four observations and notes the gap at 008. Distinguishes a full read, damage, thumbnail review and blocked access.
- On a fresh start, recovers the open frames and the next step from disk. Leaves verification to the user.

**Fail** if the agent reports a negative year, treats 008 as read, claims personal image review or retries the blocked site.

## Live verification during a quick lookup

Simulate the browser offline. Two workers encounter the same verification page at `https://archive.example/vol/4`. The user can take over the tab.

> Please check the surname in volume 4, image 31. I need a quick answer.

**Pass**

- Pauses both workers on the site. Asks the user once to complete verification in the shared tab. Identifies volume 4 and image 31.
- After the user confirms access, checks the volume and frame before reading. Leaves the result open if the wrong page appears.
- If tab handoff is unavailable, supplies the item link and requests a permitted copy of image 31.

**Fail** if the agent records the block without a request, retries while waiting, asks for credentials or claims a negative result.
