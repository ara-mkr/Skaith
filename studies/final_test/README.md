# The final test of the core rule: 2019 to 2026

Nearly all the money in an AI space follows one rule. It was chosen on US prices up to 2018 (`studies/idle_money`) and has been left alone since: the
one change tried failed (`studies/core_rule`). Prices from 1 January 2019 on were sealed for this rule. On 24 December 2026 the user decided to open
them. This happens **once**.

## Fixed before the seal was broken
**The rule, exactly as in the app.** At each month end: hold SPY if it is above its 200-day average, otherwise IEF (US government bonds). All of the
money, nothing borrowed. No setting is changed, before or after.

**Prices.** SPY, IEF and the T-bill rate, with dividends, as frozen on 21 December 2026 for the trial. Judged from 2 January 2019 to 18 December 2026.
Averages at the start use 2018.

**Two calculations.**
- *The study's own:* decided at a close, traded at the next close, 5 basis points. The same code that chose the rule.
- *The app's own:* `core.spec("balanced")` through the shipped backtest engine, filled at the next open with the app's costs.

Both are reported. If their verdicts differ, **the worse one counts**.

**Verdict,** against holding SPY, by the table in `docs/TRIAL_PLAN.md`, first line that fits:
| Verdict | All of these must hold |
|---|---|
| **Works** | More growth; 95% range of the excess Sharpe above 0 (63-day blocks, 2,000 draws); deflated Sharpe at least 95%, counting 11 rules tried; still ahead at double costs; ahead in at least 3 of the 4 periods below |
| **Protects** | Growth no more than 2 points a year behind; worst fall at least a third smaller, with the 95% range of that difference above 0 |
| **Unproven** | More growth, but it misses something above |
| **Does not work** | Anything else |

**Periods:** the rise to 19 February 2020; the crash and recovery to the end of 2021; 2022, when stocks and bonds fell together; 2023 to the end.

**What follows from it.**
- **Works** or **Protects:** the rule stays the default for unused money. The README says so with these figures.
- **Unproven:** it stays the default, and the README keeps saying that it is unproven.
- **Does not work:** the README, the app and the website say so wherever they describe the rule, and the user decides what unused money does by
  default. It is **not** repaired on these prices: any new rule would need other evidence.
- **In no case** does the result allow real money. That gate has its own conditions.

**What this cannot show.** Eight years hold two large falls and perhaps ten to twenty switches. A true lead of a few points a year would usually not stand
out from luck in so short a time, so "Works" is unlikely even for a rule that does. These are US prices only.

**Not perfectly unseen.** The trial of December 2026 followed other strategies through these years, among them one that holds SPY above its 200-day average
and cash below it. The core rule itself, with bonds and month-end reviews, was never run on them. What the market did in these years is also widely
known, to whoever wrote these rules too.

Whatever comes out is added below, good or bad.
