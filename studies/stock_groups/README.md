# Does leaning towards certain companies beat the whole market?

Every rule tried so far timed large funds by their daily prices, and none held up. This is a different idea: always stay in shares, but hold more of
some kinds of companies. Nothing in this project has used these data.

## Fixed before the data was downloaded
**Groups,** from Kenneth French's library, weighted by company size, with dividends, and with companies that later failed included:

| Name | US | Abroad (rich countries without the US, in dollars) |
|---|---|---|
| `cheap` | The 30% with the highest book value for their price | Largest companies, the top two of five groups by the same measure |
| `profitable` | The 30% with the highest operating profit for their book value | The same, by that measure |
| `rising` | The three best of ten groups by return over the past year, without the latest month | The top two of five, by that measure |

**Candidates:** the three groups, the three pairs and all three together, in equal parts, rebalanced monthly. Seven in all, no settings fitted.

**Costs a year,** taken off monthly: 0.3% for `cheap` and `profitable`, 1.2% for `rising`, which changes its companies every month. Mixes pay their share
of each. The market pays 0.05%. "Double costs" doubles the groups' costs and not the market's.

**Years.**
- *First half:* July 1963 to December 1992, US. For choosing.
- *Second half:* January 1993 to December 2018, US. Run once.
- *Abroad:* from the first month that all needed groups have, to December 2018. Run once, with the second half.
- *Sealed:* everything from 2019 on is dropped as the files are read. Opening it is the user's decision.

**Why the second half matters more.** Cheap companies became famous in 1992, rising ones in 1993 and profitable ones in 2013, because of how they did in
the first half. A good first half is therefore expected, and proves nothing.

**Choosing.** Candidates whose monthly lead over the market, after costs, has t >= 2 in the first half. The one with the highest t goes on. If there is
none, the study ends.

**Verdict,** on the second half and abroad:

| Verdict | All of these must hold |
|---|---|
| **Adds** | US: more growth than the market with the 95% range of the yearly lead above 0 (12-month blocks, 4,000 draws), still ahead at double costs, and a worst fall at most 5 points deeper. Abroad: more growth than its market after costs |
| **Promising** | As above, except that the US range includes 0 |
| **Faded** | Anything else |

**What follows.**
- **Adds:** real funds that hold such companies become an idea that AI spaces may consider. It has to pass the bar on those funds' own past like any
  other. A final test on the sealed years needs the user's decision.
- **Promising:** nothing changes in the app. It may get an account in a live paper test, if the user wants one.
- **Faded:** reported and left out.
- In no case does it allow real money.

**What this cannot show.** The groups are calculated from university records, not bought: real funds hold somewhat different companies and charge fees.
Book values were not all public on the day. Costs are a guess, and were higher in earlier decades.

Whatever comes out is added below, good or bad.
