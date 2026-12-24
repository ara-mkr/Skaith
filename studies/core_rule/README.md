# Can the core rule lag less in a long rise?

Nearly all the money in an AI space follows one rule: US stocks while they are above their 200-day average at a month end, otherwise US government
bonds. It fell behind the market in most rising years, and from 1928 to 1992 it grew 8.7% a year against 9.5% for holding (`studies/picking`). This
study asks whether a simple change makes it lag less without giving up most of its protection.

## Fixed before the new data was downloaded
**Candidates.** Five changes, one setting each, none fitted. All are reviewed at month ends, borrow nothing, and hold bonds when out of stocks.

| Name | Rule |
|---|---|
| `now` | The rule in the app |
| `half` | Half the money always in stocks, half follows `now` |
| `band` | Leave stocks only when they are more than 5% below the average. Return when they are above it |
| `confirm` | Leave only after two month ends in a row below the average. Return at once |
| `both` | Leave only when they are below the average **and** made less than T-bills over the last 12 months |
| `quick` | Also hold stocks when they are above their 50-day average, so as to be back sooner after a fall |
| `hold` | Always stocks. The benchmark |

**Data.**
- *Practice:* the US market, daily, 1928 to 1992. `studies/picking` has used it, also for `now`. Bonds are the 10-year government bond from 1962, with
  returns worked out from its daily yield (FRED, DGS10). T-bills before that.
- *Fresh:* monthly returns of every country in Kenneth French's international file, in dollars with dividends, **January 1976 to December 1995**. No
  study here has used a year before 1996 for them. A country joins after 12 months of data. None is left out. In monthly form 200 days are 10
  months, 50 days are 3 months, and the bond is worked out from month-end yields.
- Anything from 1996 on is dropped from the countries as the file is read, and anything from 2019 on is never read at all.

**Trading.** Daily: decided at a close, traded at the next close. Monthly: traded at the month end it is decided on, which is a day better than real
for every rule alike. 5 basis points on everything traded, bonds included.

**Question 0, decides nothing.** With real bonds as its refuge, did `now` beat holding from 1963 to 1992? The verdict table of `docs/TRIAL_PLAN.md` applies.

**Choosing, on practice.** A change qualifies if it
1. grew more than `now` in 1928 to 1959 **and** in 1960 to 1992, and
2. had a worst fall at least a quarter smaller than holding over the whole time.

Of those, the one with the highest growth over the whole time goes on. If none qualifies, the study ends and the rule stays.

**Passing, on the fresh countries, once.** One monthly series for each rule: the average of all countries. The change replaces `now` in the app only if
all of these hold:
1. It grew more than `now`, with the 95% range of the difference above 0 (12-month block bootstrap, 4,000 draws).
2. It still did at double costs.
3. It grew more than `now` in at least two thirds of the countries.
4. Its worst fall was at least a quarter smaller than holding.

Otherwise the rule in the app stays as it is. It is also compared with holding, by the trial's table, for the record.

**What this cannot show.** The countries share crises with each other and with the US, so 20 countries are far fewer than 20 separate tests. The
changes are well known, and known to have worked in some places. A pass allows building it for simulated money. It does not allow real money.

Whatever comes out is added below, good or bad.

## Result on practice (24 December 2026)
Files: countries as published on 13 February 2026 (SHA-256 starts `6041ff10`), yields as of 24 December 2026 (`d9484ed2`).

| Rule | Growth 1928 to 1959 | Growth 1960 to 1992 | Growth, whole time | Worst fall | Sharpe | Qualifies |
|---|---|---|---|---|---|---|
| `now` | 7.6% | 10.4% | 9.0% | 56.3% | 0.47 | |
| `half` | 8.5% | 10.5% | 9.5% | 67.7% | 0.48 | no, falls too far |
| `band` | 8.3% | 11.5% | 9.9% | 56.3% | 0.51 | yes |
| `confirm` | 8.1% | 10.1% | 9.1% | 58.5% | 0.45 | no |
| **`both`** | **9.2%** | **12.0%** | **10.6%** | **56.3%** | **0.57** | **yes, goes on** |
| `quick` | 7.4% | 10.3% | 8.9% | 56.8% | 0.44 | no |
| `hold` | 8.7% | 10.4% | 9.5% | 84.1% | 0.41 | |

**Question 0.** With real bonds as its refuge, from 1963 to 1992, `now` grew 11.0% a year and holding 10.9% (95% range of the difference -3.5 to +3.6
points). Its worst fall was 32.3% against 48.2% (-3.5 to +24.6 points smaller). By the trial's table: **"Unproven"**.

`both` goes on. Written down before the fresh countries were run.

## Result on the fresh countries (24 December 2026, one run): not passed, the rule stays
21 countries, January 1976 to December 1995, average of all of them:

| | `both` | `now` | `hold` |
|---|---|---|---|
| Growth a year | 18.7% | 18.6% | 15.9% |
| Growth at double costs | 18.5% | 18.4% | |
| Worst fall | 23.5% | 20.7% | 25.2% |
| Sharpe | 0.84 | 0.87 | 0.60 |

| Pass mark for `both` | Result | |
|---|---|---|
| More growth than `now`, range above 0 | +0.05 points, -0.9 to +1.1 | **fails** |
| Also at double costs | +0.1 points | holds |
| Ahead in at least two thirds of the countries | 10 of 21 | **fails** |
| Worst fall a quarter smaller than holding | 7% smaller | **fails** |

**Verdict:** the change does not replace the rule. On practice it had been 1.6 points a year ahead. That lead did not carry over at all, which is what
picking the best of five looks like. `band` was not tried on these countries: a second try on the same data would no longer be a fair one.

**What it says about `now`.** On 20 years that no study here had used, the rule in the app grew 2.7 points a year more than holding (95% range -1.0 to
+7.0), with a Sharpe that was 0.27 higher (+0.04 to +0.54) and a worst fall 4.5 points smaller (+1.8 to +19.2). It is the best support the rule has
had. It is still **"Unproven"** by the trial's table: the range for growth includes 0, the worst fall was not a third smaller, and the table's other
tests were not run. Three things flatter it: it traded at the very month end it decided on, returns are in dollars, so long swings of the dollar
help a trend rule, and bonds had one of their best stretches ever after 1981.

These countries before 1996 are now used up as well.
