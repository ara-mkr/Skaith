# Live test: do strategies or the AI add anything to holding US stocks?

Since 24 December 2026 unused money in an AI space simply holds SPY, and a strategy must add to that to get money (`docs/DECISIONS.md`). Without
strategies an AI space **is** SPY. So the question is narrow: is it better off for having strategies, and for having an AI that writes them?

Pretend money on live prices, from a frozen copy of the app in `~/skaith-forward-trial-stocks`. The older live tests go on next to it, unchanged.

    FORWARD_SET=stocks trials/forward.sh start | status | stop

## Fixed before it started
**Four accounts of $1,000**, balanced style, 10% floor, all four markets:

| Account | What it is | What it tells |
|---|---|---|
| `stocks-no-ai` | The app without AI | **Judged:** do strategies add to holding? |
| `stocks-chatgpt` | The same, with ChatGPT leading | **Judged:** does the AI add to holding, and to the app without AI? |
| `stocks-random` | The same, but it funds an idea drawn at random, whatever the checks say | Whether choosing and checking are worth anything |
| `hold-spy` | Holds SPY | The market |

- **Nothing is edited while it runs.** A change to the app means a new test with a new start date. This one is kept and reported.
- **Compared** by daily values, each account against `hold-spy` over the days both were running. Costs are in every account.
- **No account is dropped,** whatever it does, and outages are listed (`outages.jsonl`). The app does not trade while the computer sleeps.

**When it is read, and what each reading may say**

| Reading | What may be said |
|---|---|
| 30 days, 23 January 2027 | Only whether it is broken |
| 90 days, 24 March 2027 | Only whether it is broken, and the difference with its 95% range |
| One year, 24 December 2027 | The verdict below |

**Broken** means any of these: money goes missing or below zero; an account without a strategy ends a day more than 1% away from `hold-spy` since that
strategy-free stretch began; no round finishes for two weeks; or the app was off for more than a fifth of the market's hours.

**Verdict after a year,** for each judged account against `hold-spy`:
- **Adds something:** more growth, with the 95% range of the yearly difference above 0 (21-day blocks, 4,000 draws).
- **Costs something:** less growth, with that range below 0.
- **Cannot be told:** the range includes 0. Also if no strategy got money, since nothing was then tested.

For the AI to be called useful, `stocks-chatgpt` must also be ahead of `stocks-no-ai` with a range above 0.

**What this cannot show.** One account of each kind is one draw of luck. A year is short: with strategies on part of the money, a true lead of 2 points
a year would usually not stand out. "Cannot be told" is the likeliest answer, and it does not mean "works". The result allows **no real money**.

Readings are added below, good or bad.
