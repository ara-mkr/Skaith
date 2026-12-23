from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

import numpy as np

from helix.backtest.costs import ALPACA_EQUITY_COSTS, RETAIL_CRYPTO_COSTS, CostModel
from helix.backtest.engine import BacktestConfig, BacktestEngine, BacktestResult
from helix.research.evidence.constants import INITIAL_CASH, Array
from helix.research.spec import LearnedRank, StrategySpec
from helix.research.strategy import SpecStrategy


@dataclass(frozen=True, slots=True)
class Run:
    """One simulation reduced to what the report needs, trimmed to its active period."""

    dates: list[datetime]
    returns: Array
    benchmark: Array
    weights: Array  # decided at the close of dates[i]
    symbols: list[str]
    result: BacktestResult


class _DelayedStrategy(SpecStrategy):
    """Trades one bar later than planned, to see how much depends on perfect punctuality."""

    def on_bar(self, ctx: Any, bars: Any) -> list[Any]:
        previous = dict(self.state.targets)
        self.decide(ctx.data, ctx.now)
        self.weight_log.append((ctx.now, previous))
        ctx.submit_targets(previous, min_trade=self.spec.min_trade, strategy_name=self.name)
        return []


def cost_model_for(spec: StrategySpec) -> CostModel:
    return RETAIL_CRYPTO_COSTS if spec.crypto else ALPACA_EQUITY_COSTS


def scale_costs(model: CostModel, factor: float) -> CostModel:
    return replace(
        model,
        name=f"{model.name} x{factor:g}",
        per_share_commission=model.per_share_commission * factor,
        taker_fee_bps=model.taker_fee_bps * factor,
        maker_fee_bps=model.maker_fee_bps * factor,
        sec_fee_rate=model.sec_fee_rate * factor,
        spread_bps=model.spread_bps * factor,
        impact_k=model.impact_k * factor,
    )


def make_config(spec: StrategySpec, costs: CostModel | None = None) -> BacktestConfig:
    return BacktestConfig(
        initial_cash=INITIAL_CASH,
        cost_model=costs or cost_model_for(spec),
        allow_short=False,
        clip_buys_to_cash=True,
    )


def simulate(
    spec: StrategySpec,
    panel: Any,
    *,
    costs: CostModel | None = None,
    delayed: bool = False,
    start: datetime | None = None,
) -> Run:
    """Backtest `spec`, keeping only bars from its first possible decision (or `start`) onward."""
    strategy = _DelayedStrategy(spec) if delayed else SpecStrategy(spec)
    result = BacktestEngine(make_config(spec, costs)).run(panel, strategy)
    dates = [p.timestamp for p in result.equity_curve]
    if not strategy.weight_log:
        raise ValueError("Not enough history for this strategy to make a single decision")
    symbols = [s for s in panel.symbols if s in spec.universe]
    cols = {s: i for i, s in enumerate(symbols)}
    weights = np.zeros((len(dates), len(symbols)))
    offset = len(dates) - len(strategy.weight_log)
    for i, (_, row) in enumerate(strategy.weight_log):
        for sym, w in row.items():
            weights[offset + i, cols[sym]] = w

    closes = panel._fill("closes")
    listed = np.all(np.isfinite(closes[:, [panel.sym_to_idx[s] for s in spec.symbols()]]), axis=1)
    first = max(offset, int(np.argmax(listed)) if listed.any() else len(dates))
    if isinstance(spec.signal, LearnedRank) and weights.any():
        first = max(first, int(np.argmax(weights.any(axis=1))))  # no model exists before this
    if start is not None:
        first = max(first, next((i for i, d in enumerate(dates) if d >= start), len(dates)) - 1)
    if len(dates) - first < 60:
        raise ValueError("Not enough history after the warm-up period to judge this strategy")
    equity = np.array([p.equity for p in result.equity_curve[first:]])
    bench = closes[first:, panel.sym_to_idx[spec.benchmark]]
    return Run(
        dates=dates[first + 1 :],
        returns=equity[1:] / equity[:-1] - 1.0,
        benchmark=bench[1:] / bench[:-1] - 1.0,
        weights=weights[first:-1],
        symbols=symbols,
        result=result,
    )
