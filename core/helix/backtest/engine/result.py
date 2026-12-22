from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from helix.domain.trading import (
    EquityPoint,
    Fill,
    PDTWarning,
    Signal,
    TradeRecord,
)

if TYPE_CHECKING:
    pass
from helix.backtest.engine.config import BacktestConfig


@dataclass(slots=True)
class BacktestResult:
    strategy_name: str
    config: BacktestConfig
    equity_curve: list[EquityPoint]
    fills: list[Fill]
    trades: list[TradeRecord]
    signals: list[Signal]
    pdt_warnings: list[PDTWarning]
    cost_breakdown: dict[str, float]
    rejected_orders: int
    benchmark_curve: list[tuple[datetime, float]]
    elapsed_seconds: float
