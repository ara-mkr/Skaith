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
