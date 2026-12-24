# What should get money next to the core holding?

The study in `studies/idle_money` found that strategies cost a space about 1 point a year against simply holding the core rule, and that
passing the app's checks says little about the next year. Its replay dates have been used four times and can teach nothing more. This study
asks the same question on prices nothing in this project has touched: **US shares from 1926 to 1992**.

1. Does the core rule itself work there?
2. Does any kind of strategy add to it?
3. Which way of choosing strategies from their past record adds something in the year after?

## Fixed before the data was downloaded
**Data.** Kenneth French's library: daily returns of the whole US market, T-bills and 12 industries, dividends included.
- *First half:* 1928 to 1959. Used for choosing.
- *Second half:* 1960 to 1992. Run once, for what was chosen.
- Everything from 1993 is dropped while the file is read. 1993 to 2018 was used by earlier studies, and 2019 on is sealed.

**Trading.** Decided at a close, traded at the next close, earning from the day after. 5 basis points on everything traded. No borrowing, no short
sales. There are no daily bond returns for these years, so the core's refuge is T-bills: `trend` in the earlier study, not `trend_bond`.

**Edge.** The return of a space that has the strategy, with its unused money in the core, minus the return of the core alone. After costs.

### Question 1: the core
Market above its 200-day average at a month end: hold it, otherwise T-bills. Judged on both halves together with the table in
`docs/TRIAL_PLAN.md`, against holding the market. Nothing is chosen, so nothing needs a second half.

### Question 2: kinds of strategies
Ten candidates with textbook settings, none fitted here:

| Name | Rule |
|---|---|
| `momentum` | 4 strongest industries over 12 months, skipping the latest, while the market is above its 200-day average |
| `low_vol` | 4 calmest industries over 12 months, same market condition |
| `calm_momentum` | 4 best by the sum of both ranks, same condition |
| `industry_trend` | Each industry, one twelfth each, while above its own 200-day average |
| `graded_trend` | Market share = how many of its 50, 100, 150, 200 and 250-day averages it is above. The rest in T-bills |
| `trend_vol` | The core, shrunk when 60-day volatility is above 15% a year. The rest in T-bills |
| `dip` | Market, after RSI(2) below 10 in an uptrend, until above its 5-day average or 10 days |
| `month_turn` | Market on the last day and first 3 days of a month |
| `breakout` | Each industry, one twelfth each, from a 55-day high to a 20-day low |
| `reversal` | 4 weakest industries over 5 days, weekly, same market condition |

- **First half:** those whose daily edge has t >= 2 go on, at most the two highest. If there are none, the answer is "none".
- **Second half, once:** it **adds** if the 95% range of its yearly edge is above 0 (97.5% if two go on; 63-day block bootstrap, 4,000 draws) and
  the edge is still above 0 at double costs.

### Question 3: ways of choosing
About 100 settings of those ten kinds are the ideas. Each year end, a way of choosing sees only the past, picks ideas, gives them equal money for
the next year, and earns their average edge. A year without a pick earns 0.

| Name | Funds |
|---|---|
| `bar` | Every idea with t >= 2 over its whole past. The app's bar today |
| `best` | Only the highest t, if at least 2 |
| `high_bar` | Every idea with t >= 3 |
| `recent` | Every idea with t >= 2 over the last ten years |
| `steady` | t >= 2 over the whole past, and an edge above 0 in each half of it and in the last five years |
| `kind` | Every setting of a kind, if the average of all its settings has t >= 2. Trusts the kind, not one lucky setting |
| `all` | Everything, no choosing |

- **First half** (picks from the end of 1937 to the end of 1958): the way with the highest t of its yearly results goes on. If none is above 0,
  none does.
- **Second half, once** (picks from the end of 1959 to the end of 1991): it **works** if the 95% range of its average year is above 0 (years
  resampled).

### What gets built
- A kind that **adds** becomes a built-in strategy. One that does not is reported and left out.
- A way of choosing that **works** replaces the bar in the app.
- If none works, the bar stays only if `bar` itself averaged 0 or more in the second half. If it cost money there too, strategies get **no** money
  by default: a space holds the core and keeps testing ideas without funding them.

**What this cannot show.** Nobody could buy industries this cheaply before the 1990s, so this tests whether an effect exists, not what an
investor then would have earned. Several of these rules were published after people had looked at parts of this data, which flatters them. A pass
allows building. It does not allow real money.

Whatever comes out is added below, good or bad.

## Result of the first half (23 December 2026)
Files as published on 8 December 2026 (SHA-256 starts `22ddbe90` for the factors and `0c26ec29` for the industries).

| Kind, 1928 to 1959 | t | Edge a year | 95% range | At double costs |
|---|---|---|---|---|
| **`breakout`** | **+3.70** | **+3.2%** | +0.8 to +6.5 | +2.7% |
| **`momentum`** | **+2.89** | **+2.2%** | +0.7 to +3.9 | +2.1% |
| `calm_momentum` | +2.15 | +1.6% | +0.1 to +3.2 | +1.5% |
| `month_turn` | +2.06 | +2.3% | +0.1 to +4.5 | +2.0% |
| `industry_trend` | +1.93 | +0.8% | -0.1 to +1.7 | +0.8% |
| `dip` | +0.23 | +0.0% | -0.1 to +0.2 | +0.0% |
| `trend_vol` | -0.38 | -0.4% | -2.1 to +1.2 | -0.4% |
| `graded_trend` | -0.64 | -0.5% | -2.1 to +1.3 | -0.5% |
| `low_vol` | -1.11 | -1.1% | -3.1 to +0.9 | -1.2% |
| `reversal` | -2.89 | -2.9% | -5.1 to -0.4 | -5.5% |

| Way of choosing, 1938 to 1959 | Average year | 95% range | t |
|---|---|---|---|
| **`steady`** | +2.0% | +1.4 to +2.8 | **+5.43** |
| `bar` | +2.0% | +1.3 to +2.8 | +5.38 |
| `recent` | +2.8% | +1.8 to +3.9 | +5.12 |
| `kind` | +2.6% | +1.7 to +3.8 | +4.80 |
| `best` | +2.1% | +1.2 to +3.1 | +4.35 |
| `high_bar` | +1.5% | +0.8 to +2.2 | +4.27 |
| `all` | +1.5% | -0.2 to +3.3 | +1.65 |

**Going on, by the rules above:** the kinds `breakout` and `momentum`, and the way `steady`. Written down before the second half was run.

## Result of the second half (23 December 2026, one run)
| Kind, 1960 to 1992 | t | Edge a year | 97.5% range | At double costs | Adds? |
|---|---|---|---|---|---|
| `breakout` | +3.08 | +1.4% | +0.1 to +2.6 | +0.9% | **yes** |
| `momentum` | +2.87 | +1.4% | +0.0 to +2.8 | +1.3% | **yes** |

| Way of choosing, 1960 to 1992 | Average year | 95% range |
|---|---|---|
| **`steady`, the chosen one** | **+1.6%** | **+0.2 to +2.8** |
| `bar` | +1.9% | +0.3 to +3.1 |
| `high_bar` | +1.8% | +0.9 to +2.6 |
| `kind` | +1.7% | -0.1 to +3.1 |
| `recent` | +1.6% | +0.3 to +2.9 |
| `best` | +1.4% | +0.2 to +2.4 |
| `all` | +0.3% | -1.3 to +1.6 |

**Verdict:** both kinds **add**, and `steady` **works**. `steady` was no better than `bar`, though: what these years show is that choosing by the
past record against the core helps at all (every such way did, and `all` did not), not that `steady` is the best way to do it.

### Question 1: the core rule, with T-bills as its refuge
| 1928 to 1992 | Core | Holding the market | 95% range of the difference |
|---|---|---|---|
| Growth a year | 8.7% | 9.5% | -4.7 to +3.1 points |
| Worst fall | 56.2% | 84.1% | 2.0 points deeper to 36.3 smaller |
| Sharpe | 0.46 | 0.41 | -0.18 to +0.29 |
| Growth at double costs | 8.6% | 9.5% | |

It was behind in both halves: 7.7% against 8.7%, then 9.6% against 10.4%.

**Verdict by the trial's table: "Does not work".** It did not grow more. It misses "Protects" too: its worst fall was 33.1% smaller, just under the
third that is needed, and that range includes 0. The lead that the rule shows on US prices after 1993 is not there in the 65 years before. What is
there is about 1 point a year less growth, for falls that were roughly a third smaller. The app's version holds bonds instead of T-bills, which this
data cannot test.

# Step two: is the effect still alive?
Trends and momentum were stronger before computers, and industry returns from before the 1970s look smoother than anyone could have traded. So the
two kinds are run on funds people could really buy, against the core as the app ships it (US stocks, or IEF while they are below their average).

## Fixed before the run
- **Sectors:** the 9 US sector funds, from 1999 to 2018. **Countries:** the 17 country funds, from 1997 to 2018. Same textbook settings, one share for
  each fund (1/9 or 1/17), 4 held for `momentum`, same costs, also charged on the bond fund.
- Earlier studies used these prices, also for strategies much like these. This can show that an effect **died**. It cannot prove that it lives.
- **Edge above 0 on the sectors:** the kind joins the ideas an AI space considers for US sectors, with exactly these rules. It still has to pass the bar
  on its own past to get money.
- **Edge at or below 0 on the sectors:** the kind is reported as faded. It gets no place in the app because of this study.
- The countries are reported and decide nothing.

## Result of step two (23 December 2026)
| | Core alone | `breakout`, edge a year | `momentum`, edge a year |
|---|---|---|---|
| Sectors, December 1999 to 2018 | 9.0% | **-1.3%** (-2.9 to +0.4) | **+0.2%** (-1.6 to +2.1) |
| Countries, April 1997 to 2018 | 10.8% | +0.5% (-2.3 to +3.5) | +0.8% (-3.2 to +5.0) |

- **`breakout` has faded** on US sectors. It gets no place in the app because of this study.
- **`momentum` is above 0, by an amount that cannot be told from nothing** (t 0.2). By the rule it joins the ideas for US sectors. The app already has
  it there: "Sector rotation" has the same score and the same market condition, holds 3 funds instead of 4 and checks the market daily. A near copy
  would add an attempt that raises the bar for every other idea, so none was added. This departs from the wording above and is recorded here.

# Step three: whole AI spaces with the `steady` bar
The bar is in the app now (`core.edge`). It only ever refuses more than the old one, so a space that funded nothing in step five of
`studies/idle_money` cannot change. The 14 that funded something are replayed.

## Fixed before the run
- Same dates, prices and bench as that step five. It is the fifth look at these dates, so the result is **not evidence** for or against the bar. That
  came from 1926 to 1992, and the bar stays whatever comes out here.
- It checks that the app does what it should: the books balance in every run, and a run without a refusal by the new part of the bar ends exactly
  as before. Growth is reported next to step five and SPY.

## Result of step three (23 December 2026): the new part of the bar changed nothing
All 19 spaces ended exactly as in step five, day by day: 10.6% a year, worst fall 17.7%, SPY 8.6%. In the 14 replayed ones a strategy reached t >= 2
against the core 26 times, and its edge had lasted every time, so nothing was refused. The books balanced in every run.

**So the app is not shown to earn more because of this study.** The new part guards against an edge that has died, which did not come up in these
years. What the study did give: a reason, from prices never used here, to keep choosing by the record against the core, and two tempting strategies
kept out.

The bench had stopped working when the evidence module was split into a package. It is repaired, and compared reports are identical again.
