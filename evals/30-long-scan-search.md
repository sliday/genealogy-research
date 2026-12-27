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
