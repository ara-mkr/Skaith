# Do insiders who buy their own stock show the way?

**Result: no, not well enough.** It looked strong from 2006 to 2016 and did not hold from 2017 to 2026. It is not traded, also not with simulated money.

Written on 1 January 2027, before any return was computed. Officers and directors must report a purchase to the SEC within two business days, for everyone to
read. The question is whether somebody who buys after reading the report does better than an index fund, after costs.

## Data
- Purchases: the SEC's own data sets of Forms 3, 4 and 5, January 2006 to September 2026.
- Prices: Yahoo, daily. A price history is used only if the price the insider paid is within 25% of that day's price, with splits undone. Otherwise the ticker
  belongs to another company today and the purchase counts as missing.
- **The weak spot:** companies that later went broke or were bought are often missing from Yahoo. The share of missing purchases is reported, and so is how badly
  they would have to have done to bring the result to zero.

## Rules, fixed now
- **Event:** a Form 4, not an amendment, with open-market purchases (code P) by an officer or a director of at least $50,000 in all for one company on one
  filing day. Owners of 10% who are neither do not count.
- **Left out:** funds (by name, which also drops companies with "trust" in theirs), a price under $5, or less than $1 million traded on a middle day of the 60 before. All known before the purchase.
- **Bought** at the opening of the first trading day after the filing date. **Sold** at a close, 5, 20 or 60 trading days later. One position for a company at a time.
  A gain above 100% in one day is cut to 100%, because it is more often a wrong price.
- **Costs:** 0.25% each way, since many of these companies are small.
- **Four versions:** all events; the chief executive or finance chief bought; two or more different insiders within 30 days; $500,000 or more.
- **Return:** every day the average of all open positions, equally weighted, minus the index. Days with fewer than 10 positions count as zero. t comes from
  monthly sums, which allows for positions that overlap.
- **Index:** IWM, small companies, because that is where insiders buy. SPY is shown beside it.

## How it is judged
1. Filings of 2006 to 2016 are for choosing. Twelve combinations are tried: four versions times three lengths. The one with the highest t against IWM goes on.
2. If that t is below 2, the study ends there and the locked years stay locked.
3. Filings of 2017 to September 2026 are opened **once**, for that one combination. It passes if the return over IWM is above zero with t of 2 or more, the return
   over SPY is above zero, and it was ahead of IWM in at least 6 of the 10 calendar years.
4. All twelve are reported, whatever they show. A pass earns a place in the paper race and nothing more.

## Added after the early years, before the locked ones were opened
Of the purchases from 2006 to 2016, 59% have no price history, far more than expected, and another 9% have one that belongs to another company or is wrong.
What is left are mostly companies that survived, and those beat an index on any day one picks. So there is one more condition, which can only make it harder:

5. **Random survivors.** For every purchase, a random company with a price history that passes the same limits is bought on the same day and held as long. This is
   done 40 times. The insiders' version must beat the average of these by t of 2 or more, month by month, and also do better than 38 of the 40.
6. **Survivors in the same trouble.** The same again, but each random company must also have moved about as much in the 120 trading days before, within 10
   percentage points. Insiders buy after falls, and fallen companies that survived came back strongly, whoever bought. The same two bars apply.
7. **The cleaner years.** The share of purchases without prices falls from 69% in 2006 to 29% in 2022 and 3% in 2026. The sum from 2022 on must be above zero over IWM too.

## What came out
Best of twelve in the early years: the chief executive or finance chief bought, held for 60 trading days.

| | 2006 to 2016 | 2017 to September 2026 |
|---|---|---|
| Purchases followed | 1,716 | 3,222 |
| Over IWM, a year | +8.2% (t 3.1) | +1.9% (t 0.7) |
| Over SPY, a year | +8.9% | -1.9% |
| Each purchase over IWM, average | +2.0% | +0.5% |
| Each purchase over IWM, middle one | +0.4% | -0.7% |
| Better than random survivors, a year | +7.4% (t 3.2) | +2.4% (t 0.9) |
| Better than survivors in the same trouble, a year | +6.7% (t 3.4) | +3.1% (t 1.5) |

- Four of the seven conditions failed in the locked years. All seven were needed.
- What is left points the right way and is too small to tell from luck. It lost to simply holding SPY.
- The early years were flattered: 59% of those purchases have no price history. Everybody can also read these filings within minutes now.
- The other eleven versions were **not** tried on the locked years. Those years are used up for this idea. Only new filings can test it again.
- All numbers are in `chosen.json`, `luck.json` and `opened.json`.
