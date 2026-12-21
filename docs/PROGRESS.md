# Helix Quant Build Progress

- **Current phase:** Phase 2 — Backtesting engine
- **Branch:** `phase-2-backtest-engine` (stacked on `phase-1-data-layer` PR #3)

## Done
- **Phase 0 — Scaffolding** (PR #2 — all 4 CI checks green)
- **Phase 1 — Data layer** (PR #3 — all 4 CI checks green)
- **Phase 2 — Backtesting engine**
  - `helix/domain/trading.py`: `LookAheadError`, `OrderSide`, `OrderType`, `TimeInForce`, `OrderStatus`, `Order`, `Fill`, `Position`, `Signal`, `EquityPoint`, `TradeRecord`, `PDTWarning`.
  - `helix/strategies/base.py`: shared `Strategy`, `Context`, `DataView`, `BarSlice` protocols used by both backtest and live execution.
  - `helix/backtest/fills.py`: market, limit (strict trade-through), stop, stop-limit, bracket OCO children, partial fills capped at 5% bar volume, DAY/GTC/IOC expiration (100% branch coverage).
  - `helix/backtest/costs.py`: `zero`, `alpaca_equity`, `ibkr_equity`, `ccxt_crypto` schedules, SEC/FINRA fees, half-spread, square-root impact slippage, short borrow, and perp funding accruals.
  - `helix/backtest/accounting.py`: cash/margin ledger, short/HTB checks, FIFO round-trip trade records, PDT warnings (< \$25k, >= 4 day trades in 5 business days).
  - `helix/backtest/engine.py`: fast NumPy `(T, S)` event-driven engine with look-ahead canary, next-bar-only fills, OCO cancellation, and vectorized mark-to-market.
  - `helix/backtest/metrics.py` & `report.py`: full metrics suite plus JSON and standalone dark-mode HTML reports (inline SVG charts, monthly heatmap, cost breakdown, trade list).
  - Tests: 100% branch coverage on `fills.py`, cost formula tests, look-ahead canary, buy-and-hold < 0.05%, known trade cost drag, SMA crossover hand-calc < 0.1%, bracket OCO + PDT warning, 10y × 500 symbols `< 60 s` benchmark.

## Next
- **Phase 3 — Validation and anti-overfitting** (`phase-3-validation`): locked 20% holdout, walk-forward OOS equity curves, purged + embargoed K-fold and CPCV, Deflated Sharpe Ratio, PBO, Monte Carlo bootstrap + ±20% parameter perturbation, regime breakdown.

## Known Issues / Notes
- Live 10y daily / 2y 1m Alpaca pull remains pending user `ALPACA_API_KEY` / `ALPACA_SECRET_KEY`.
- `vectorbt` cross-check was substituted with an independent hand-calculation reference loop to avoid pulling Commons-Clause-licensed `vectorbt` into core dependencies (documented in `docs/DECISIONS.md`).
