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

## Result of the first half (24 December 2026)
Files as published in December 2026 (SHA-256 of the US files starts `c1c0a2ed`, `5fe6dc4e`, `3e998f9a`; abroad `c35a327a`, `fdb422c4`, `8347e062`,
`1a332cb1`). US, July 1963 to December 1992. The market grew 10.7% a year, with a worst fall of 46.4%.

| Candidate | Growth a year | Lead | t | At double costs | Worst fall |
|---|---|---|---|---|---|
| `cheap` | 15.3% | +4.6 | 3.35 | +4.3 | 33.2% |
| `profitable` | 11.6% | +0.9 | 1.61 | +0.6 | 48.2% |
| `rising` | 14.6% | +4.0 | 3.33 | +2.6 | 41.6% |
| `cheap+profitable` | 13.5% | +2.9 | 4.63 | +2.5 | 39.1% |
| `cheap+rising` | 15.1% | +4.4 | 4.87 | +3.6 | 35.5% |
| `profitable+rising` | 13.1% | +2.5 | 3.38 | +1.6 | 45.0% |
| **`all three`** | **14.0%** | **+3.3** | **5.43** | **+2.6** | **39.9%** |

`all three` goes on. Written down before the later years and the other countries were run.

## Result of the later years and abroad (24 December 2026, one run): promising, not a pass
| `all three` after costs | US, 1993 to 2018 | Abroad, November 1990 to 2018 |
|---|---|---|
| Growth a year | 10.5% | 5.8% |
| The market | 9.1% | 5.4% |
| Lead, points a year | **+1.3** | **+0.5** |
| 95% range of the lead | -0.4 to +3.4 | -0.7 to +1.7 |
| Lead at double costs | +0.7 | -0.2 |
| Worst fall, against the market | 50.1%, 50.2% | 56.2%, 56.0% |

**Verdict: "Promising".** It was ahead in both places after costs and fell no further, but the US range includes 0. So nothing changes in the app.
The lead was less than half of the first half's 3.3 points, as expected for ideas that became famous.

Each group on its own, 1993 on, lead in points a year (US, then abroad): `cheap` +1.1 and +0.9, `profitable` +1.3 and +0.2, `rising` +1.2 and -0.0.
Every range includes 0.

**The warning in it.** This split was looked at afterwards and decides nothing:

| Lead, points a year | 1993 to 2007 | 2008 to 2018 |
|---|---|---|
| US | +2.9 | **-0.7** |
| Abroad | +1.6 | **-1.2** |

All of the lead was made before 2008. That is what an edge looks like once everybody knows it. Eleven years are also short enough for bad luck.

**What is left.** The years from 2019 on are still sealed for this idea and could show whether it is alive. Opening them is the user's decision.
