# Backtesting

quAIntitative uses a fast, event-driven backtesting engine (`helix.backtest`) built on contiguous NumPy `(T, S)` matrices.

## Guarantees
- **No look-ahead:** strategies receive data only through `ctx.data.get(..., as_of=ctx.now)`. Requesting `as_of > ctx.now` (or `bar_at_offset(sym, offset > 0)`) raises `LookAheadError`.
- **Next-bar fills:** orders created on bar `t` are stamped `created_at = timestamps[t]` and match strictly on bar `t+1` or later (`bar.timestamp > order.created_at`).
- **Trade-through limits:** buy limits fill only when `low < limit_price`; sell limits fill only when `high > limit_price`. Touching the limit does not fill.
- **Volume cap:** partial fills are capped at `max_participation_rate * bar.volume` (default 5%).
- **Realistic costs:** broker commission schedules (`zero`, `alpaca_equity`, `ibkr_equity`, `ccxt_crypto`), SEC/FINRA regulatory fees, half-spread, square-root market impact slippage (`k * sigma * sqrt(size / ADV)`), short borrow accruals, and perpetual funding payments.
- **Account constraints:** cash vs margin buying power, hard-to-borrow short rejection, and PDT warnings for equity accounts under \$25k.
- **100% branch coverage** enforced on `helix/backtest/fills.py`.

## Outputs
- `compute_metrics(result)`: total return, CAGR, volatility, Sharpe, Sortino, Calmar, max drawdown & duration, hit rate, profit factor, annual turnover, avg holding days, gross exposure, beta, annualized alpha & t-stat, tail ratio, rough capacity estimate, cost breakdown, PDT warning count.
- `render_report_json(result)` & `render_report_html(result)`: JSON payload and standalone dark-mode HTML report with inline SVG equity/benchmark curves, drawdowns, monthly return heatmap, cost breakdown, and trade list.

## Cross-checks
See `core/tests/test_backtest_engine.py`:
- Look-ahead canary raises `LookAheadError`.
- Zero-cost buy-and-hold matches total return within `< 0.05%`.
- Known round-trip trade list matches exact commission, SEC fee, and half-spread drag.
- SMA(5, 20) crossover matches an independent hand-calculation loop within `< 0.1%`.
- 10 years daily (2,520 bars) × 500 symbols (~1.26M rows) runs well under 60 s.
