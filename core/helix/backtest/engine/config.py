from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from helix.backtest.costs import ALPACA_EQUITY_COSTS, CostModel
from helix.domain.types import Timeframe

if TYPE_CHECKING:
    pass


@dataclass(frozen=True, slots=True)
class BacktestConfig:
    initial_cash: float = 100_000.0
    timeframe: Timeframe = Timeframe.D1
    cost_model: CostModel = field(default_factory=lambda: ALPACA_EQUITY_COSTS)
    max_participation_rate: float = 0.05
    allow_short: bool = True
    margin_enabled: bool = False
    max_leverage: float = 1.0
    vol_lookback: int = 20
    adv_lookback: int = 20
    risk_free_rate_annual: float = 0.0
    pdt_equity_threshold: float = 25_000.0
    # Shrink a buy to the cash actually available at the fill (an overnight gap can make the planned
    # size unaffordable).
    clip_buys_to_cash: bool = False
