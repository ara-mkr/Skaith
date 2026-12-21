# Backtesting

_To be implemented and documented in Phases 2–3._

Design invariants:
- No look-ahead: strategies only see data where `known_time <= ctx.now`.
- Next-bar fills: a signal on bar `t` fills at bar `t+1` open or later.
- Realistic costs: commissions, regulatory/exchange fees, spread, square-root market impact slippage, borrow and funding costs.
- Anti-overfitting: locked 20% holdout, walk-forward OOS equity curves, purged + embargoed K-fold / CPCV, Deflated Sharpe Ratio, PBO, and Monte Carlo bootstrap bands.
