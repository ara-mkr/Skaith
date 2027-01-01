# Do stocks that jump on their results keep rising?

**Result: not any more.** A small edge from 2005 to 2016 was gone from 2017 to 2026. It is not traded, also not with simulated money.

Written on 1 January 2027, before any return was computed. When a company reports and its price jumps, older research finds that it goes on rising for weeks. The
question is whether somebody who buys after the jump does better than an index fund, after costs, and whether that is still so.

## Data
- Dates: every 8-K with item 2.02 (results) at the SEC, with the minute it was accepted, from January 2005 to December 2026.
- Companies: those listed on an exchange in the SEC's own list today, and those of the insider study. Prices: Yahoo, daily.
- **The weak spot:** companies that are gone are mostly missing, as in the insider study. So the comparison that counts is with other companies from the same list.

## Rules, fixed now
- **The jump:** the close of the first session that could react, over the close before, minus IWM. A report accepted before 09:30 in New York counts for that day, any
  other for the next session. Reports less than 45 days after the last one counted are skipped.
- **Bought** at the opening of the session after the jump, so nothing of the jump is earned. **Sold** at a close, 5, 20 or 60 sessions later.
- **Left out:** funds, a price under $5, or less than $1 million traded on a middle day of the 60 before the report. One position for a company at a time.
- **Costs:** 0.25% each way. A gain above 100% in one day is cut to 100%.
- **Four versions:** a jump of 5% or more; of 10% or more; of 5% or more on three times the usual trading; of 5% or more after a rise on the report before as well.
- **Return:** every day the average of all open positions minus the index. Days with fewer than 10 positions count as zero. t comes from monthly sums.

## How it is judged
1. Reports of 2005 to 2016 are for choosing among the twelve. The highest t over IWM goes on, if it is 2 or more.
2. It must also beat **other companies that reported in the same ten days**, whatever their price did, drawn at random 40 times: by t of 2 or more, and better than
   38 of the 40. And the same again with companies that had moved as much in the 120 sessions before, within 10 points. If either fails, the locked years stay locked.
3. Reports of 2017 to 2026 are opened **once**, for that one version. It passes if all hold: over IWM with t of 2 or more; over SPY; ahead of IWM in 6 of the 10
   years; both comparisons of point 2; above zero over IWM from 2022 on, when few companies are missing.
4. This is the second idea tested this way. Each has its own small chance to pass by luck, so a pass earns simulated money and nothing more.

## What came out
Best of twelve in the early years: a jump of 5% or more, after a rise on the report before as well, held for 60 sessions.

| | 2005 to 2016 | 2017 to 2026 |
|---|---|---|
| Bought | 3,998 | 7,586 |
| Over IWM, a year | +3.7% (t 2.7) | +0.6% (t 0.4) |
| Over SPY, a year | +4.9% | -4.0% |
| Each purchase over IWM, average | +0.5% | -0.2% |
| Better than others that reported, a year | +3.5% (t 2.7) | +1.6% (t 1.1) |
| Better than others in the same trouble, a year | +3.4% (t 2.9) | +0.8% (t 0.6) |

- All six conditions failed in the locked years. It was behind IWM in every year from 2022 on, when few companies are missing from the data.
- The other eleven versions were not tried on the locked years. All numbers are in `chosen.json` and `opened.json`.
