# Do the strategies inside popular open-source bots work?

Written on 31 December 2026, and committed before any of them was run.

## Which bots
19 well-known projects were looked up on GitHub. Ten have a licence that allows copying here: Jesse and its example strategies, TradingAgents and
Hummingbot, ai-hedge-fund, FinRL, Qlib, bt, zipline-reloaded, quant-trading and AI-Trader. Freqtrade, its strategies, OctoBot, Lumibot, Backtrader,
backtesting.py, pysystemtrade (GPL or AGPL) and NautilusTrader (LGPL) cannot be copied from.

Most of these are tools without a trading rule of their own, or agents that ask a language model what to do. Asking models was already tested here
(`docs/TRIAL_REPORT.md`): no sign that they pick better. What is left to test is **fixed rules**. Seventeen were found, in three projects:

| Name | From | Rule, long side only |
|---|---|---|
| `jesse_macd_ema` | jesse-ai/example-strategies (MIT) | MACD(12,26,9) above its signal and close above EMA 100. Out when both are reversed |
| `jesse_rsi2` | same | RSI(2) at most 10 above the 200-day average. Out above the 5-day average |
| `jesse_turtle` | same | New 20-day high. Out at a 10-day low or 2 ATR under the entry. One unit, no adding |
| `jesse_donchian` | same | Close above the earlier 20-day high and the 200-day average. Out below the 20-day low |
| `jesse_golden_cross` | same | 50-day above 200-day average |
| `jesse_kdj` | same | J above D (9,3,3). Out below it, or when J turns down at a profit |
| `jesse_rsi_trend` | same | RSI(5) crosses over 35. Out when it crosses under 75 or 10, at -5% or at +10% |
| `jesse_bollinger` | same | Close above the upper band (20, 2, of the day's middle) and above the cloud (9,26,52,26). Out below the middle band |
| `jesse_ifr2` | same | RSI(2) under 10 above the cloud (20,30,120,60). Out above the highs of the two days before. Its Hilbert filter is left out |
| `qt_macd` | je-suis-tm/quant-trading (Apache-2.0) | 12-day above 26-day average. The author leaves the numbers open; these are the usual ones |
| `qt_awesome` | same | 5-day above 34-day average of the day's middle. Its rare "saucer" signal is left out |
| `qt_psar` | same | Close above the parabolic SAR (0.02, 0.02, 0.2) |
| `qt_rsi` | same | In while RSI(14) is under 30 |
| `qt_heikin` | same | A third more at each falling Heikin-Ashi bar without an upper wick that is longer than the last, up to three. All out at a rising one without a lower wick |
| `hb_bollinger` | hummingbot (Apache-2.0) | Close under the lower band (100, 2). Out over the upper one |
| `hb_macd_bb` | same | The same with MACD(21,42,9) under zero and rising over its signal. Out at the mirror image |
| `hb_supertrend` | same | Supertrend (20, 4) up and within 1% of its line. Out when it turns down |

Hummingbot's run on 3-minute bars and some of Jesse's on hours. Daily bars are what Skaith trades, so this does not test them at their own speed.
Short sales become cash, because Skaith does not sell short.

## How
- **Markets.** Nine funds: SPY, QQQ, IWM, EFA, EEM, TLT, GLD, DBC, VNQ, from 2007. Two coins: BTC from 2015 and ETH from 2018. Dividends included.
- **Kept away.** Fund prices from 2019 and coin prices from 2022 are dropped while the file is read.
- **Trading.** Decided at a close and traded at the next one. 5 basis points on funds and 10 on coins, on everything traded. No borrowing. Cash earns nothing.
- Each market gets its own equal share. A rule is judged on the nine funds together and on the two coins together.

## What counts
For each group, against holding the same markets in equal parts:

- **Beats holding:** grew more a year after costs.
- **Has an edge:** did better than holding the same markets with the rule's own average share invested. This separates good timing from just
  holding less. It needs t >= 2.9, which allows for 34 tries (17 rules, two groups).
- **Works:** both, and the edge is above 0 in each half of the years and still above 0 at double costs.

**What happens next.** A rule that works on funds goes into Skaith's catalogue as an idea and has to pass the app's own checks like any other. One that does
not is reported here and left out. No setting is changed after the first run.

## Result: none works

Run once on 31 December 2026, after the code was committed. All figures are after costs; `results.json` has the rest.

**Funds, 2007 to 2018.** Holding all nine grew 6.0% a year with a worst fall of 43%. **No rule grew more.** The best, `jesse_macd_ema` and
`jesse_golden_cross`, grew 4.7%. The highest t of any edge was 1.5, where 2.9 was needed.

**Coins, 2015 to 2021.** Holding both grew 128% a year with a worst fall of 90%. **No rule grew more.** Trend rules came closest: `qt_macd` grew 124%, and
`jesse_bollinger` 109% with a worst fall of 40%. Its edge over holding less was the strongest found, with t = 2.8, and it still misses the bar.
Two coins chosen because they survived say little.

| | Beat holding | Had an edge | Work |
|---|---|---|---|
| Funds, 17 rules | 0 | 0 | 0 |
| Coins, 17 rules | 0 | 0 | 0 |

- Milder falls mostly come from being out of the market: the average rule was invested about 40% of the time.
- Buying dips (`jesse_rsi2`, `jesse_ifr2`, `qt_heikin`) had its edge in the first half of the years and little of it in the second.
- Skaith already has a trend rule for coins (`crypto_trend`), which is the one kind here that looked useful. Nothing is added.

**Not shown.** These rules at their own speed of minutes or hours, short selling, other settings, and what the projects do well as software.
