"""Rolling walk-forward validation stitching strictly out-of-sample segments."""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import datetime

import numpy as np
import polars as pl
from pydantic import BaseModel

from helix.backtest.engine import BacktestConfig, BacktestEngine, BacktestResult
from helix.backtest.metrics import compute_metrics
from helix.strategies.base import Strategy


class WalkForwardWindow(BaseModel):
    """Per-window train/test diagnostics."""

    window_index: int
    train_start: datetime
    train_end: datetime
    test_start: datetime
    test_end: datetime
    is_sharpe: float
    oos_sharpe: float
    oos_return: float
    selected_params: dict[str, object]


class WalkForwardResult(BaseModel):
    """Aggregated out-of-sample walk-forward validation report."""

    windows: list[WalkForwardWindow]
    oos_timestamps: list[datetime]
    oos_equity: list[float]
    oos_returns: list[float]
    oos_total_return: float
    oos_sharpe: float
    oos_max_drawdown: float
    avg_is_sharpe: float


def run_walk_forward(
    bars: pl.DataFrame,
    *,
    strategy_factory: Callable[[pl.DataFrame], tuple[Strategy, dict[str, object]]],
    train_bars: int,
    test_bars: int,
    step_bars: int | None = None,
    embargo_bars: int = 0,
    expanding: bool = False,
    config: BacktestConfig | None = None,
) -> WalkForwardResult:
    """Run rolling (or expanding) walk-forward validation.

    `strategy_factory(train_df)` fits/selects a strategy using ONLY the training
    slice and returns `(strategy, selected_params)`. Only out-of-sample test
    segments are stitched into the reported equity curve.
    """
    if train_bars < 2 or test_bars < 2:
        raise ValueError("train_bars and test_bars must both be >= 2")
    step = step_bars if step_bars is not None and step_bars > 0 else test_bars
    cfg = config or BacktestConfig()
    engine = BacktestEngine(cfg)

    unique_ts = bars["event_time"].unique().sort().to_list()
    n_t = len(unique_ts)
    if n_t < train_bars + embargo_bars + test_bars:
        raise ValueError("Not enough bars for a single walk-forward window")

    bars_per_year = (
        cfg.timeframe.bars_per_year_crypto
        if cfg.cost_model.is_crypto
        else cfg.timeframe.bars_per_year_equity
    )

    windows: list[WalkForwardWindow] = []
    oos_ts: list[datetime] = []
    oos_eq: list[float] = []
    oos_rets: list[float] = []
    running_equity = cfg.initial_cash

    window_idx = 0
    cursor = train_bars
    while cursor + embargo_bars + test_bars <= n_t:
        train_start_idx = 0 if expanding else cursor - train_bars
        train_start = unique_ts[train_start_idx]
        train_end = unique_ts[cursor - 1]
        test_start_idx = cursor + embargo_bars
        test_end_idx = test_start_idx + test_bars - 1
        test_start = unique_ts[test_start_idx]
        test_end = unique_ts[test_end_idx]

        train_df = bars.filter(
            (pl.col("event_time") >= train_start) & (pl.col("event_time") <= train_end)
        )
        test_df = bars.filter(
            (pl.col("event_time") >= test_start) & (pl.col("event_time") <= test_end)
        )

        strategy, params = strategy_factory(train_df)
        is_res: BacktestResult = engine.run(train_df, strategy)
        oos_strategy, _ = strategy_factory(train_df)
        oos_res: BacktestResult = engine.run(test_df, oos_strategy)
        is_m = compute_metrics(is_res)
        oos_m = compute_metrics(oos_res)

        seg_eq = [pt.equity for pt in oos_res.equity_curve]
        if seg_eq and seg_eq[0] > 0.0:
            scale = running_equity / seg_eq[0]
            for pt_i, pt in enumerate(oos_res.equity_curve):
                val = pt.equity * scale
                if pt_i > 0:
                    prev = seg_eq[pt_i - 1]
                    oos_rets.append(pt.equity / prev - 1.0 if prev > 0.0 else 0.0)
                oos_ts.append(pt.timestamp)
                oos_eq.append(val)
            running_equity = oos_eq[-1]

        windows.append(
            WalkForwardWindow(
                window_index=window_idx,
                train_start=train_start,
                train_end=train_end,
                test_start=test_start,
                test_end=test_end,
                is_sharpe=is_m.sharpe,
                oos_sharpe=oos_m.sharpe,
                oos_return=oos_m.total_return,
                selected_params=params,
            )
        )
        window_idx += 1
        cursor += step

    eq_arr = np.array(oos_eq, dtype=np.float64)
    ret_arr = np.array(oos_rets, dtype=np.float64)
    oos_total_return = float(eq_arr[-1] / cfg.initial_cash - 1.0) if eq_arr.size else 0.0
    std = float(np.std(ret_arr, ddof=1)) if ret_arr.size > 1 else 0.0
    oos_sharpe = (float(np.mean(ret_arr)) / std) * math.sqrt(bars_per_year) if std > 1e-12 else 0.0
    peaks = np.maximum.accumulate(eq_arr) if eq_arr.size else np.array([1.0])
    oos_max_dd = float(np.min(eq_arr / peaks - 1.0)) if eq_arr.size else 0.0
    avg_is_sharpe = float(np.mean([w.is_sharpe for w in windows])) if windows else 0.0

    return WalkForwardResult(
        windows=windows,
        oos_timestamps=oos_ts,
        oos_equity=oos_eq,
        oos_returns=oos_rets,
        oos_total_return=oos_total_return,
        oos_sharpe=oos_sharpe,
        oos_max_drawdown=oos_max_dd,
        avg_is_sharpe=avg_is_sharpe,
    )
