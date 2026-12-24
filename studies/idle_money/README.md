# What should idle money do?

In the trial, AI spaces without AI had 32% of their money invested on average, and nothing invested on 43% of days. Cash earned nothing.
They grew 3.6% a year against 10.3% for holding SPY. Costs were 0.1% a year, so idle money is the main leak.

**Idea:** money that no strategy is using goes into a core holding instead of cash. This study picks the core.

## Fixed before any number was seen
**Candidates.** Six well-known rules, no fitted settings, no borrowing. `stock` is the stock fund, `bond` is IEF (T-bills before IEF existed).

| Name | Rule |
|---|---|
| `hold` | 100% stock. The benchmark, and a candidate |
| `sixty_forty` | 60% stock, 40% bond, rebalanced at each month end |
| `vol_sized` | Stock share = 15% / its volatility over the last 60 days, at most 100%. The rest in T-bills. Month end |
| `trend` | 100% stock while its month-end price is above its 200-day average, otherwise T-bills |
| `trend_bond` | As `trend`, but bond instead of T-bills |
| `trend_vol` | `trend` and `vol_sized` together |

**Trading.** Decided at a close, traded at the next close. 5 basis points on everything traded. Prices include dividends. T-bills earn ^IRX.

**Data.**
- *Practice:* SPY, IEF, ^IRX from 1994 to the end of 2018.
- *Fresh:* the same rules with each of 17 single-country funds as `stock`, to the end of 2018. Never used for these rules.
- *Sealed:* everything from 1 January 2019. The code refuses to load it. Opening it is the user's decision, and it happens once.

**Choosing.** On practice data, keep the rules with growth within 2 points a year of `hold` and a worst fall at least a third smaller. Of those,
the highest Sharpe over T-bills wins. If none qualifies, the study ends there. Only the winner is run on the fresh data.

**Passing on the fresh data.** One daily series: the average of the 17 countries under the rule, against the average of the 17 funds held. The
verdict table of `docs/TRIAL_PLAN.md` applies unchanged:
- *Works:* growth ahead after costs; 95% interval of the excess Sharpe above 0 (63-day block bootstrap); still ahead at double costs.
- *Protects:* growth within 2 points a year, a worst fall at least a third smaller, and the interval for that difference above 0.

Also required for either: a higher Sharpe than holding in at least 12 of the 17 countries.

**What this cannot show.** The rules are famous because they worked in the past, so practice results flatter them. The countries share the
same crises as the US, so they are fresh but not independent. A pass here allows building the core. It does not allow real money.

Whatever comes out is added below, good or bad.

## Results (22 December 2026, one run each)
**Practice**, SPY, November 1993 to December 2018:

| Rule | Growth a year | Worst fall | Sharpe | Qualifies |
|---|---|---|---|---|
| `hold` | 8.9% | 55.2% | 0.43 | |
| `sixty_forty` | 7.6% | 32.2% | 0.53 | yes |
| `vol_sized` | 8.5% | 39.0% | 0.49 | no |
| `trend` | 10.3% | 20.9% | 0.65 | yes |
| **`trend_bond`** | **11.6%** | **20.0%** | **0.72** | **yes, chosen** |
| `trend_vol` | 9.4% | 18.6% | 0.63 | yes |

**Fresh**, 17 countries, January 1997 to December 2018, `trend_bond` only:

| | `trend_bond` | `hold` | 95% range of the difference |
|---|---|---|---|
| Growth a year | 8.4% | 6.4% | -5.1 to +9.3 points |
| Worst fall | 23.1% | 61.9% | 6.5 to 54.7 points smaller |
| Sharpe | 0.55 | 0.30 | -0.10 to +0.61 |
| Growth at double costs | 8.2% | 6.4% | |

Higher Sharpe in 16 of 17 countries (not EWW, Mexico).

**Verdict: Protects.** Growth was not behind, the worst fall was much more than a third smaller, and that range is above 0. It is **not** "Works":
the ranges for growth and Sharpe include 0, so the extra return may be luck.

**Known weaknesses.** Bonds rose for most of these years as interest rates fell, which will not repeat. On practice data the same rule with
T-bills instead of bonds still grew 10.3%. Trend rules lag in long calm rises and lose a little every time a break turns out to be false.
The sealed years from 2019 have not been opened.

# Step two: whole AI spaces, with and without the core
`replay_core.py` runs the shipped keeper, desk and lab through the past on the trial's replay bench, twice per date: once with idle money in
the core holding, once in cash. Everything else is equal. No AI.

## Fixed before any number was seen
- **Dates:** every second one of the trial's 60 start dates that ends before 2019, which makes 19. Two years, $1,000, balanced, 10% floor, the
  three stock markets. (Coins never had enough history before 2019, so they could not take part.) Prices from 2019 on are cut off.
- **Measure:** one daily series per arm, the average of every space alive that day, as in the trial. 63-day block bootstrap.
- **The core helps** if growth with it is higher than without, with the 95% range of the paired difference above 0.
- **Against SPY:** the verdict table of the trial plan, unchanged.
- **The books must balance:** no space may ever hold negative cash or more than it is worth.

These dates overlap the practice data, so this shows that the app uses the core as intended. It is not independent proof of the rule.

## Result of step two (23 December 2026): not passed
19 dates, two years each, both arms:

| | With the core | Cash, as before | SPY |
|---|---|---|---|
| Growth a year | 4.5% | 3.1% | 8.6% |
| Worst fall | 8.9% | 8.9% | 55.2% |
| Sharpe | 0.49 | 0.39 | 0.48 |
| Money invested | 39% | 22% | 100% |

- The gain over cash was 1.4 points a year with a 95% range of -0.1 to +3.2, so it **fails** the mark, narrowly.
- 13 of 19 pairs ended exactly the same. A funded strategy takes its share of the pot, and that share then waits in cash inside the strategy,
  where this version does not reach it.
- **The books did not balance** in one run of each arm. Cause: a strategy's share was rounded to the nearest cent, so the pot could hand out up
  to half a cent more than it had. The trial's seven flagged spaces have the same cause (its lowest pot was -$0.005). Now rounded down.

# Step three: also the money that waits inside a strategy
Whatever part of its share a strategy does not want invested follows the core rule, inside the same space. Coins are left out, because they
trade on another calendar. A strategy is still judged on its own results, without the core's.

A rough estimate from step two's cash arm (its daily returns plus the core's return on the uninvested part) gives 8.6% a year and a worst
fall of 18%. It also gives 11.0% for holding the core alone, which suggests that the strategies themselves cost return. That is the next leak.

## Fixed before any run
Same 19 dates, same measures and same marks as step two, both arms run again:
- **It helps** if growth is higher than in the cash arm, with the 95% range of the paired difference above 0.
- **Against SPY:** the trial's verdict table, unchanged.
- **No** negative cash, and never more invested than the space is worth.

This is the third look at these dates for this idea (`hold` against rules, step two, step three). They can no longer count as evidence that
the idea works, only that the app carries it out.

## Result of step three (23 December 2026): it helps, and it is unproven against SPY
19 dates, two years each, both arms run again:

| | With the core, also inside strategies | Cash, as before | SPY |
|---|---|---|---|
| Growth a year | **9.1%** | 3.1% | 8.6% |
| Worst fall, all spaces averaged | 18.0% | 8.9% | 55.2% |
| Sharpe | 0.69 | 0.39 | 0.48 |
| Money invested | 99% | 22% | 100% |

- **It helps: passed.** The gain over cash is 6.0 points a year, with a 95% range of +2.2 to +10.2. It was ahead on 16 of 19 dates.
- **The books balance: passed** in all 38 runs.
- **Against SPY: "Unproven"** by the trial's table. It is ahead on growth, Sharpe and worst fall, but every range includes 0: growth -6.3 to
  +8.2 points, Sharpe -0.24 to +0.67, and the smaller fall -0.5 to +43.2 points, which misses "Protects" by half a point.
- **All of the lead over SPY comes from 2008,** when it made 15.5% and SPY lost 36.8%. Without that year it grew 8.6% a year against 13.0%.
  It was behind SPY in 9 of the 15 years, and only 7 of the 19 spaces beat SPY over their own two years. It protects in a long fall and lags
  in a long rise.
- 18 of 19 spaces made money, against 16 before. The worst single space fell 18.5%.
- These dates were used three times, and the rule was picked on US data that overlaps them.

# Step four: do the strategies add anything to the core?
With its idle money at work a space grew 9.1% a year. Holding the core alone was estimated at 11.0% on the same dates. If that is right, the
strategies cost money, whatever the checks say about them.

**Edge.** For a strategy on a given day: what it earned, plus the core's return on the part it left uninvested, minus the core's return. In
short, how much better off the space is for having the strategy at all. Costs are included on both sides.

## Fixed before any number was seen
- **Ideas:** for each year end from 2006 to 2016 and each of the three stock markets, 24 ideas made as in the trial's phase B (published ones
  first, then generated ones, same seeds).
- **Known then:** the t-value of the daily edge over the whole past up to that year end, at least 500 days.
- **What came next:** the edge over the following two years. Nothing from 2019 on is loaded.
- **Decision:**
  1. If ideas with a past t-value of at least 2 had a positive average edge afterwards, with a 95% range above 0 (whole years resampled), a
     strategy needs t >= 2 against the core to get money.
  2. Otherwise no past record is a reason to leave the core, and a strategy gets **no** money by default. An AI space then holds the core
     and keeps testing ideas without funding them.
- These are practice years. The answer decides what to build, and proves nothing about the future.

## Result of step four (23 December 2026)
746 judgements, edge over the core in the two years that followed:

| Past record against the core | Ideas | Edge afterwards, a year | 95% range | Added something |
|---|---|---|---|---|
| All | 746 | **-1.1%** | -1.7 to -0.6 | 44% |
| t below 0 | 428 | -1.3% | | 42% |
| t 0 to 1 | 213 | -1.2% | -2.2 to -0.2 | 40% |
| t 1 to 2 | 93 | -0.6% | -2.3 to +0.9 | 58% |
| **t 2 or more** | **9** | **+0.7%** | +0.0 to +1.2 | 78% |

(3 ideas never traded and have no t-value.) The published strategies did worst, at -3.3% a year. Past and later edge hardly go together (rank
correlation 0.08).

**Decision, by the rule above:** a strategy needs t >= 2 against the core to get money.

**How little this rests on:** nine ideas, seven of them versions of "buy a short dip", never more than three in a year. The gain is small. The
solid finding is the other one: without such a record, a strategy costs money.

# Step five: replay with that bar
All other checks stay. A strategy also needs t >= 2 of its daily edge over the core, on the unsealed history the app may use, over at least 500 days.

## Fixed before any run
Same 19 dates and marks as step three.
- **It helps** if growth is higher than in step three (9.1%), with the 95% range of the paired difference above 0. If the range includes 0 it is
  kept only if growth is not lower.
- **Against SPY:** the trial's table, unchanged. The books must balance.

This is the fourth look at these dates.

## Result of step five (23 December 2026): kept, but not shown to help
19 dates, two years each:

| | With the bar | Step three | Before any of this | SPY |
|---|---|---|---|---|
| Growth a year | **10.6%** | 9.1% | 3.1% | 8.6% |
| Worst fall, all spaces averaged | 17.7% | 18.0% | 8.9% | 55.2% |
| Sharpe | 0.76 | 0.69 | 0.39 | 0.48 |

- **Against step three:** +1.5 points a year, 95% range -0.0 to +3.1. The range just includes 0, so the gain is **not shown**. Growth was not
  lower, so by the rule above the bar is **kept**. It was ahead on 8 of 19 dates.
- **Against SPY: "Unproven".** Growth +2.0 points (range -4.8 to +9.8), Sharpe +0.28 (-0.17 to +0.75), fall 37.5 points smaller (-1.7 to +41.9).
- **The lead over SPY is still 2008 alone.** Without that year: 10.2% against 13.0%. It was behind SPY in 8 of 15 years, and 8 of 19 spaces beat
  SPY over their own two years.
- **The core alone would have grown 11.0%** on paper. Strategies still cost a little, even with the bar. 14 of 19 spaces funded at least one, all of
  them "buy a dip" rules.
- All 19 spaces made money. The worst single one fell 18.7% on the way. The books balanced in every run.

This was the fourth look at these dates. Nothing further can be learned from them. The next evidence has to come from sealed prices or live paper.

# Step six: live, on prices nobody has seen
Pretend money on live prices, from 24 December 2026. `FORWARD_SET=core trials/forward.sh start` runs it from a frozen copy of the code in
`~/skaith-forward-trial-core`, apart from the older live tests.

## Fixed before it started
**Six accounts of $1,000**, all started together:

| Account | What it is | What it tells |
|---|---|---|
| `core-balanced` | The app as shipped, no AI | **The one that is judged** |
| `cash-balanced` | The same, but unused money stays in cash | What the core adds |
| `core-alone` | Only the core rule | What the strategies add or cost |
| `core-chatgpt` | As shipped, ChatGPT leading | Whether the AI helps |
| `core-bold` | As shipped, bold style | Whether the style matters |
| `hold-spy` | Holds SPY | The market |

- **Nothing is edited while it runs.** A change to the app means a new test with a new start date. This one is kept and reported.
- **Looked at** after 30 days (23 January 2027) and 90 days (24 March 2027). Not used to pick a winner in between.
- **Reported each time:** value, worst fall, rounds, trades, and every hour it was down (`outages.jsonl`).
- **Judged** by the trial plan's table. 90 days can show that something is broken. It is far too short to show that something works: with SPY's
  usual swings, a true lead of 5 points a year would need many years to stand out from luck.
- **It allows no real money**, whatever it shows.

On the start date SPY was below its 200-day average, so the core begins in bonds. If stocks jump back quickly it will miss the first part of that.
