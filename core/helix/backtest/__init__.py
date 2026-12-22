"""Event-driven backtesting engine exported by `helix.backtest`."""

from helix.backtest.accounting import PortfolioAccount
from helix.backtest.costs import (
    ALPACA_EQUITY_COSTS,
    CCXT_CRYPTO_COSTS,
    IBKR_EQUITY_COSTS,
    ZERO_COSTS,
    CostBreakdown,
    CostModel,
)
from helix.backtest.engine import (
    BacktestBarSlice,
    BacktestConfig,
    BacktestContext,
    BacktestDataView,
    BacktestEngine,
    BacktestResult,
)
from helix.backtest.fills import (
    BarQuote,
    FillCandidate,
    build_bracket_children,
    evaluate_order_fill,
    should_expire_order,
)
from helix.backtest.metrics import BacktestMetrics, compute_metrics
from helix.backtest.report import build_report_dict, render_report_html, render_report_json

__all__ = [
    "ALPACA_EQUITY_COSTS",
    "CCXT_CRYPTO_COSTS",
    "IBKR_EQUITY_COSTS",
    "ZERO_COSTS",
    "BacktestBarSlice",
    "BacktestConfig",
    "BacktestContext",
    "BacktestDataView",
    "BacktestEngine",
    "BacktestMetrics",
    "BacktestResult",
    "BarQuote",
    "CostBreakdown",
    "CostModel",
    "FillCandidate",
    "PortfolioAccount",
    "build_bracket_children",
    "build_report_dict",
    "compute_metrics",
    "evaluate_order_fill",
    "render_report_html",
    "render_report_json",
    "should_expire_order",
]
