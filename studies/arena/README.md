# The arena: can an AI trade well for hours on end?

The other live tests decide once a day. Here an AI looks at live prices every few minutes, for hours and days, and every call it makes is scored. Pretend
money only.

    sh trials/arena.sh start | status | read | stop

## Fixed before it started
**Who trades.** Each starts with $1,000 in each of two books.

| Trader | What it is |
|---|---|
| `chatgpt` | ChatGPT through the user's plan, its default model |
| `qwen` | Qwen3 8B, free, on this computer |
| `chatgpt-shadow`, `qwen-shadow` | The same scores at the same moments, but dealt to the **wrong** symbols. A new mix-up is drawn every day |
| `hold` | Buys every symbol in equal parts at the start and never trades |

A shadow holds as much, as often and as long as its AI. All that it lacks is the right symbol. An AI that does not beat its shadow has no skill at choosing.

**What they trade.**
- *Coins,* every 30 minutes, day and night: BTC, ETH, SOL, XRP, DOGE, ADA, LINK, AVAX, LTC, BCH.
- *Stocks,* every 15 minutes while the US market is open: AAPL, MSFT, NVDA, AMZN, GOOGL, META, TSLA, AVGO, AMD, NFLX, JPM, BAC, XOM, JNJ, UNH, WMT, KO, PG, HD, DIS.

**How.** The AI sees prices, recent moves, how rough each symbol is, what it holds, what trading costs and how its calls of an hour ago turned out. It gives
every symbol a score from -5 to +5 for the next hour, with a reason. **It never places an order.** Fixed code turns the scores into holdings: only
scores above 0 are held, a +5 gets half the book, the parts shrink together when they add up to more than everything, and changes under 3% of the book
are skipped. No borrowing and no short sales.

**Prices and costs.** After the AI has answered, prices are asked for again, and the trade is done at those. Costs are the app's own: 0.275% of every coin trade
and about 0.005% of every stock trade, plus the fees on sales. A symbol whose price is older than 10 minutes is not traded.

**When.** Coins start on 24 December 2026, stocks on Monday 28 December. It stops by itself after the close of 4 January 2027, which makes five days of stocks. Nothing is edited in between. No answer, or one that cannot be read, means that everything stays as it is, and is counted.

## How it is judged
For each AI and each book:
- **Skill:** at every call, do the higher scores go to the symbols that then do better over the next hour? This is the rank correlation of scores and moves.
  0 is guessing, 1 is perfect. Averaged over all calls, with a 95% range from blocks of four hours.
- **Money before costs,** against its shadow.
- **Money after costs,** against `hold`.

| Verdict | Must hold |
|---|---|
| **Skilled** | The range of the skill is above 0, and it made more than its shadow before costs |
| **Useful** | Skilled, and it also made more than `hold` after costs |
| **Harmful** | The range of the skill is below 0 |
| **Cannot be told** | Anything else |

Strong calls (+4 and +5, -4 and -5) are also shown on their own, with how often they were right against the average symbol. They decide nothing.

**What this cannot show.** Five days of stocks and eleven of coins find only large skill. Coins mostly move together, so ten coins are far fewer than ten
separate chances. Money over so few days is mostly luck, which is why skill is judged by the calls. One good result is a reason for a longer test,
not for real money.

Whatever comes out is added below, good or bad.
