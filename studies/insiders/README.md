# Do insiders who buy their own stock show the way?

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
