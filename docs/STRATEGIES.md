# Strategies and results

## Built-in strategies, on real prices

Net of costs, on research data only. The sealed data (roughly 2020 or 2022 onward, depending on the symbols) has **not** been
opened for any of these, and textbook settings were used without tuning. Produced on 21 December 2026.

| Strategy | Sharpe | Benchmark Sharpe | Return a year | Worst fall | Checks | Verdict |
|---|---:|---:|---:|---:|---:|---|
| Crypto trend, volatility targeted | 1.26 | 0.87 | 42.3% | -40% | 11/12 | Promising, with open questions |
| Cross-asset dual momentum | 0.77 | 0.51 | 9.7% | -19% | 11/12 | Promising, with open questions |
| Balanced risk portfolio | 0.76 | 0.51 | 5.0% | -18% | 11/11 | Passes every check |
| Index trend filter | 0.64 | 0.58 | 7.5% | -27% | 9/12 | Weak evidence |
| Cross-asset breakout | 0.54 | 0.51 | 2.9% | -7% | 10/12 | Promising, with open questions |
| Sector rotation | 0.54 | 0.47 | 5.6% | -20% | 9/12 | Weak evidence |
| Short-term pullback | 0.54 | 0.48 | 3.1% | -16% | 11/12 | Promising, with open questions |
| Machine-learned sector ranking | 0.45 | 0.44 | 7.4% | -51% | 7/12 | Does not hold up |

Read this honestly:

- The benchmark is SPY, or BTC for crypto. Several "better" Sharpes come with lower returns than simply holding it.
- None reaches the Sharpe of 1.0 on sealed data that real money requires, except possibly crypto, which cannot be sent to
  the broker. That is the normal state of public strategies.
- The crypto result rests on seven years and on two coins picked because they survived.
- The learned model adds nothing over holding the market. It is kept because hiding failures is how people fool themselves.

Limits of the method: daily bars only, long only, cash earns nothing, prices come from a free source, and single-stock lists
are biased towards today's winners (the app warns about this).

## Tried on 1926 to 1992, and since

Ten published rules on US industries, each judged by what it adds to the core holding after costs. Chosen on 1928 to 1959, run once on 1960 to 1992,
then checked on the sector funds people could buy. All ten and the rules of the test are in `studies/picking/README.md`.

| Rule | Edge a year, 1960 to 1992 | Edge a year, sector funds 1999 to 2018 |
|---|---:|---:|
| 55-day breakout, each industry | +1.4% | **-1.3%** |
| 12-month momentum, 4 strongest industries | +1.4% | +0.2%, cannot be told from nothing |

Neither was added. Two more passed the mark on the first half, but only the best two went on. The other six did not pass it.

## Adding one

Use the editor in Research, describe it to the copilot, or add a spec to `core/helix/research/catalog.py`. Changing any
rule makes it a new attempt, and attempts on the same symbols raise the bar for all later ones.

---

# Earlier strategy modules

The classes below predate the spec-based engine. They are tested but not used by the interface.

Every strategy implements the shared `helix.strategies.base.Strategy` protocol and accesses market
data exclusively through `ctx.data.get(..., as_of=ctx.now)`. Backtesting and live trading run the
exact same strategy and feature code.

## Implemented Strategies

1. **Time-series momentum / trend (`ts_momentum.py`)** — Multi-lookback (21/63/126/252) sign ensemble scaled inversely by trailing realized volatility.
2. **Cross-sectional momentum (`xs_momentum.py`)** — 12-1 momentum (skips most recent month), sector-neutralized and z-score normalized across assets.
3. **Mean reversion (`mean_reversion.py`)** — RSI(2) + Bollinger z-score oversold entries gated by a long-term SMA(200) trend filter.
4. **Pairs / stat-arb (`pairs_stat_arb.py`)** — Engle-Granger-style residual Dickey-Fuller t-statistic entry gate paired with an online **Kalman filter** dynamic hedge ratio.
5. **Volatility overlay (`vol_overlay.py`)** — Annualized volatility targeting with an optional VIX / VIX3M term-structure backwardation throttle.
6. **Crypto funding/basis/momentum (`crypto_strategies.py`)** — Spot/perp trend signal blended with delta-neutral funding-rate carry and futures-spot basis helpers.
7. **ML meta-model (`ml/meta_model.py`, `strategies/ml_meta.py`)** — LightGBM binary classifier on engineered features trained strictly via purged + embargoed K-fold CV (`purged_kfold_splits`), triple-barrier labels (`helix/labels/`), native exact TreeSHAP (`pred_contrib=True`), and versioned `ModelRegistry`.
8. **Regime model (`strategies/regime_model.py`)** — `GaussianMixture` classifier on `[trend, realized_vol, breadth]` classifying `risk_on`, `transitional`, and `risk_off`.
9. **Ensemble combiner (`strategies/ensemble.py`)** — Weights strategies using positive out-of-sample Sharpe tilted by regime, iteratively capped at `max_strategy_weight` (default `0.35`).

## Honest Synthetic Walk-Forward Smoke Report

> **Important:** The table below uses a fixed synthetic multi-asset dataset (`seed=2026`, `n_days=950`,
> `train_bars=250`, `test_bars=200`, `ALPACA_EQUITY_COSTS`, **zero tuning**). These numbers verify
> pipeline plumbing only and are **not** claims of real-market profitability. Replace with real
> point-in-time market data after configuring API keys and passing the Phase 9 promotion gate.

| Strategy | Windows | OOS Return | OOS Sharpe | OOS Max Drawdown | Ensemble Weight (`transitional`) |
|---|---:|---:|---:|---:|---:|
| `ts_momentum` | 3 | +1.46% | +0.249 | -3.02% | 0.0536 |
| `xs_momentum_12_1` | 3 | +2.91% | +0.244 | -9.40% | 0.0526 |
| `mean_reversion_rsi2` | 3 | +5.12% | +1.245 | -0.98% | 0.3278 |
| `pairs_IVV_SPY` | 3 | +2.27% | +1.189 | -0.39% | 0.2847 |
| `vol_overlay` | 3 | +22.98% | +1.068 | -6.34% | 0.2813 |
| `crypto_momentum_carry` | 3 | **-5.24%** | **-0.700** | -5.24% | **0.0000** |
| **`ensemble_transitional`** | **3** | **+8.89%** | **+1.320** | **-2.04%** | — |

Note: `pairs_IVV_SPY` was run on a synthetically cointegrated pair, and `crypto_momentum_carry`
performed poorly (`-0.700` Sharpe) on non-crypto equity random walks as expected and was dropped to
`0.0` weight by the OOS ensemble allocator.
