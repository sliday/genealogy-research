# How precise is the ranking?

[Full ranking](qol-rice.csv) · [Ratings](qol-ratings.csv) · [Cases](qol-cases.json) · [Scoring scale](qol-review.md#scoring) · [Ninth review](qol-round-9.md)

After nine reviews we stopped adding ideas and tested the ranking itself. The old order of the open ideas was hardly better than chance. We rated all 341 open ideas again, tested 253 of them on the current skill and closed 147 that the skill already covers. The list now holds 551 completed changes, 155 covered ideas and 194 open ideas.

## What was wrong

- **Ties.** The 341 open ideas shared 40 scores. The next cut fell inside a group of 35 ideas at 6.00, so the age of an idea decided.
- **Old guesses.** 154 open ideas carried an estimate of two hours. Most of them came from the first reviews, and nobody had checked them since.
- **Little agreement.** We drew 60 open ideas at random. Four raters scored them without the old scores. Their order had no visible link with the old order: the rank correlation was between -0.14 and 0.18. Two raters who used the same scale reached 0.55.
- **Opinion as confidence.** An idea about a guide got 80% because the guide lacked a sentence. Nobody had asked whether answers go wrong without it.

The comparison is hard on the old ranking. Earlier rounds had already taken the best ideas, and similar ideas are difficult to order.

## What we tried

| Change | Result | Decision |
|---|---|---|
| Fixed questions about the task group and how often the case occurs | Two raters agreed at 0.48, against 0.55 on the old scale | Dropped |
| Mean of several raters | One rater against one: 0.55. Two against two: 0.59 to 0.68 | Kept |
| Raters from two model families | Claude and GPT alone each favored different ideas | Kept |
| Run the case first | All 90 tool cases that we ran showed a real gap | Kept |
| Test an idea about a guide on the current skill | 148 of 161 cases already passed | Kept |

The last test mattered most. Three of the first four ideas on the new paper ranking failed it: the skill already leaves an ambiguous month open and doesn't declare a register lost from an old inventory.

We took parts of the method from others. [Intercom](https://www.intercom.com/blog/rice-simple-prioritization-for-product-managers/) bases confidence on evidence and treats the score as a guide. [CXL](https://cxl.com/blog/better-way-prioritize-ab-tests/) replaces ratings with fixed questions, which did not help here. [GiveWell](https://www.givewell.org/how-we-work/our-criteria/cost-effectiveness/uncertainty-optimizers-curse) describes how a cut on noisy estimates favors lucky ones. We read GiveWell and CXL through search summaries.

## The new method

1. **Test first.** For an idea about a guide, write a case whose prompt does not name the wanted behavior. Run it with `maintenance/try_ideas.py`. Two good answers of up to three mark the idea `passes`. For a tool, run the acceptance case on the script.
2. **Let the test set the confidence.** A failing case (`reproduced`) gives 100%. Good answers without the change close an idea as covered. If the guide text itself is wrong or absent, the idea stays open at 50%. An idea without a test keeps the raters' mean (`rated`).
3. **Ask at least two raters** from different model families. They see the idea and the current skill, never an old score. The geometric mean of their numbers goes into the ranking.
4. **Look again near the cut.** `python3 maintenance/rank_qol.py --close` lists open ideas with a 20% to 80% chance of a place in the top fifth. Give these another rater before you choose.
5. **Break ties by impact**, then by ID.

The chance comes from a simulation. It uses the spread between raters, so it says nothing about a mistake that all raters share.

## Effect

| | Before | Now |
|---|---:|---:|
| Open ideas | 341 | 194 |
| Different scores among them | 40 | 127 |
| Open ideas with a run case | not recorded | 106 |
| Next selection | 69 | 39 |

The next selection keeps 22 of the 69 ideas from the old preview. We moved four others to covered. The new list starts with [Q900](qol-rice.csv), Q270, Q733, Q853 and Q318. Q270 rises from 0.67 to 12.00: three of three answers took the manager of a DNA kit for a clear contact and did not ask who took the test.

## Limits

- Raters and judge are AI models. They can share a wrong view of what families need. We still have no usage data, so reach stays an estimate.
- The order inside the list remains rough. For 90 similar tool ideas, two pairs of raters shared 7 to 9 of their top 18. Chance gives 3.6. We expect about 0.73 agreement for the mean of all four.
- One model answered the guide cases. A second answer agreed with a first pass in 36 of the first 40 checks, which is why we ask for two. In this first run a failed first answer always got two more, so some saved cases show three equal answers. The script now stops at two.
- We ran the cases of the 90 best tool ideas only. The other 88 keep rated confidence, and none of them reaches the cut at full confidence.
- Scores of open ideas come from new ratings. Do not compare them with the scores of completed ideas. `round_9_score` keeps the old values.

The answers and grades took 676 model calls at an estimated $40. The raters came on top of that.
