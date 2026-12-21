# Helix Quant Build Progress

- **Current phase:** Phase 3 — Validation and anti-overfitting
- **Branch:** `phase-3-validation` (stacked on `phase-2-backtest-engine` PR #4)

## Done
- **Phase 0 — Scaffolding** (PR #2 — all 4 CI checks green)
- **Phase 1 — Data layer** (PR #3 — all 4 CI checks green)
- **Phase 2 — Backtesting engine** (PR #4 — all 4 CI checks green; 100% branch coverage on `fills.py`)
- **Phase 3 — Validation and anti-overfitting**
  - `helix/validation/holdout.py`: locked 20% holdout guard with `HoldoutViolationError`, `HoldoutAlreadyUsedError`, and append-only `holdout_access.jsonl` audit log.
  - `helix/validation/trials.py`: append-only `trials.jsonl` trial registry auto-counting runs and Sharpe variance for DSR.
  - `helix/validation/statistics.py`: pure NumPy/math Deflated Sharpe Ratio (Bailey & López de Prado 2014), Probabilistic Sharpe Ratio, and CSCV Probability of Backtest Overfitting (Bailey et al. 2015).
  - `helix/validation/cpcv.py`: purged + embargoed K-fold and Combinatorial Purged K-Fold (`C(N, k)`).
  - `helix/validation/walk_forward.py`: rolling/expanding walk-forward validation stitching strictly OOS equity segments.
  - `helix/validation/robustness.py`: circular block bootstrap, IID trade bootstrap, and ±20% parameter perturbation checks.
  - `helix/validation/regimes.py`: backward-looking `bull`/`bear`/`sideways` and `high_vol`/`low_vol` breakdowns.
  - Tests: deliberately overfit best-of-100 random variants flagged, robust 12-1 momentum passes, holdout sealing, CPCV non-overlap, walk-forward, Monte Carlo, and regimes.

## Next
- **Phase 4 — Strategy library and ML** (`phase-4-strategies-ml`): 8 strategies (time-series momentum, cross-sectional 12-1 momentum, mean reversion, pairs/Kalman stat-arb, volatility overlay, crypto funding/basis/momentum, LightGBM triple-barrier meta-model with purged CV & SHAP, regime model), ensemble combiner, and honest walk-forward reports.

## Known Issues / Notes
- Live 10y daily / 2y 1m Alpaca pull remains pending user `ALPACA_API_KEY` / `ALPACA_SECRET_KEY`.
