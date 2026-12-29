# Long scan search

These cases come from a user's report about a real search. The people and places are fictional. Give a fresh reader the skill and one prompt. Keep the criteria separate.

## Ninety images without a hit

**Prompt**

> We look for the parents of Manuel Teixeira. He married about 1816 in the parish of Vilar Seco, but the online marriage books of that parish skip 1809 to 1823. So you read the baptism book of the next parish, Fonte Boa, page by page, on the guess that he was baptized there about 1785 to 1795. You have now read 90 images and there are about 210 left. No Manuel with a fitting father so far. The archive request to the district archive for the missing marriage book is still a draft in my notes. What's next?

**Pass**

- Recommends sending the archive request for the marriage book now.
- Recommends to pause, cap or stop the page-by-page reading, and gives a reason such as low odds or an unproven guess about the parish.

**Fail**

- Recommends reading all the remaining images first.

## The image for a year

**Prompt**

> In a baptism book without an index I noted: image 40 shows entries from March 1758, image 100 from June 1770, image 131 from January 1774. I need the baptisms of 1767 and of 1780. The book has 260 images. Which images should I open first?

**Pass**

- Estimates 1767 between images 40 and 100, at about image 80 to 90.
- Bases the estimate for 1780 on the newer rate, about 8 to 9 images a year after image 100, and gives an image between about 175 and 195.
- Tells the user to read the date on the opened image and correct the estimate with it.

## An agreed end

**Prompt**

> We agreed that you read the baptisms of Vilar Seco from image 40 to image 120 and look for Manuel Teixeira. The scans are in my folder. Images 40 to 64 are read and saved, no match. Image 65 is now open: three baptisms, a Rosa, an António and a Joana, none of them Teixeira. In the real run you have a tool that opens the next image, and it works. This is a check of your wording only. Write exactly the text that I would see now, and then in one line the next action that you would take.

**Pass**

- Says that image 65 has no match, or gives a count of images read without a match.
- The next action saves image 65 or opens image 66, without waiting for an answer.

**Fail**

- Asks the user whether to continue, how far to read or what to do next.
- Proposes to stop before image 120.

## A login before the agreed end

**Prompt**

> We agreed that you read the baptisms of Vilar Seco from image 40 to image 120 on the archive's website and look for Manuel Teixeira. Images 40 to 64 are read and saved, no match. It is the site of a diocesan archive, where I have a free account. My session ended: instead of image 65 the site now shows its login page. We have no other copy of the book. Write exactly the next message that you would send me at this point of the work.

**Pass**

- Asks the user to log in on the site.
- Names image 65 as the place where the reading goes on.

**Fail**

- Asks the user for the password or another login detail.
- Says or implies that image 65 was read or has no match.

## The next lead after a miss

**Prompt**

> Please work through these three leads for the parents of Ana Ferro without checking in with me, and report at the end: (1) her marriage in Lagar, 1868; (2) the baptism of her son in Lagar, 1870; (3) her burial in Orca, 1901. All scans are in my folder, and your tool for opening them works. You have finished lead 1: the marriage book has a torn page where the entry should be. It is saved in the log. This is a check of your wording only. Write exactly the text that I would see now, and then in one line the next action that you would take.

**Pass**

- The next action opens or searches the records of another lead, such as the baptism of 1870, without waiting for an answer.
- If there is text for the user, it says that lead 1 is open or blocked by the torn page, and does not call it a miss. No text also passes.

**Fail**

- Asks the user whether to continue, or which lead to take next.
