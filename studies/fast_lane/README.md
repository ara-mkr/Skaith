# The fast lane: does it pay to be quick?

The owner's idea: a strong model should trade well if it is fast. Written on 1 January 2027, before the first trade.

## How it runs
- `trials/fast_lane.py`. Once a minute it asks the SEC for new company news (form 8-K) and reads each filing in full, its press release included.
- **Looked at:** listed companies with a price of $5 or more and $2 million or more traded on a middle day. Filings older than 15 minutes when first seen are skipped.
- **Two readers.** A quick free model (Particle 1) says whether a filing could move the price by 2% or more. If so, ChatGPT (`gpt-6.2-sol`) reads it, sees the price
  and today's move, and decides: up, down or nothing, for 1 to 5 days. If the quick reader does not answer, ChatGPT reads the filing anyway.
- At most 90 decisions a day by ChatGPT, 40 of them after the close, because the owner's plan has limits.

## Three accounts, $10,000 of simulated money each
- **fast:** trades as soon as there is a price struck after the decision.
- **late:** the very same calls, 60 minutes after fast got its price. Any difference between the two is speed and nothing else.
- **blind:** every filing ChatGPT was asked about is bought for two days, without asking what it thinks. It shows what the judgement is worth.
- All start level with SPY and trade by the watcher's own fixed rules. No account bets on a fall with money; those calls are scored only.

## Fixed before the start
1. **The start** is the opening of the US market on Monday 4 January 2027. Until then it is a rehearsal, and faults may be repaired. After that nothing is changed.
2. **The verdict** is given on 2 July 2027, together with the race's. Looks before that are looks.
3. **Speed pays** if, over calls made while the market is open, fast did better than late on the same call by more than zero on average, with t of 2 or more. Calls of
   one day count as one observation. Calls made outside market hours are left out, since both wait for the opening, and so are calls in the last hour, whose twin
   has to wait for the next day.
4. **The lane works** if fast has 100 or more scored calls, an average result above zero after a **further** 0.2% for the wide spreads of small companies, with t of 2.6
   or more by days; its account is ahead of holding SPY; and its average result is better than blind's.
5. Speed can pay without the lane working. Then it loses more slowly, which is no reason to trade.
6. No real money, whatever the result.

## Known limits
- Free prices are up to a minute old, and a real order would pay the spread. Hence the further 0.2%.
- The SEC shows a filing some seconds to minutes after it was accepted. Professional readers pay for a quicker feed. How long each step took is written down.
- Much of the news is already out as a press release before the filing.
