# Strategy Library, ML Meta-Model, and Ensemble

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
