"""Acceptance, cross-check, look-ahead canary, report, and speed tests for Phase 2."""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime, timedelta

import numpy as np
import polars as pl
import pytest

from helix.backtest import (
    ZERO_COSTS,
    BacktestConfig,
    BacktestEngine,
    CostModel,
    compute_metrics,
    render_report_html,
    render_report_json,
)
from helix.domain.trading import LookAheadError, OrderSide, Signal
from helix.domain.types import Timeframe
from helix.strategies.base import BarSlice, Context


def _make_daily_series(
    symbols: list[str],
    n_days: int,
    *,
    seed: int = 42,
    volume: float = 1_000_000.0,
) -> pl.DataFrame:
    rng = np.random.default_rng(seed)
    start = datetime(2015, 1, 2, tzinfo=UTC)
    times = [start + timedelta(days=i) for i in range(n_days)]
    frames = []
    for sym in symbols:
        rets = rng.normal(0.0004, 0.012, size=n_days)
        closes = 100.0 * np.exp(np.cumsum(rets))
        opens = np.concatenate([[100.0], closes[:-1]])
        highs = np.maximum(opens, closes) * (1.0 + np.abs(rng.normal(0.0, 0.004, size=n_days)))
        lows = np.minimum(opens, closes) * (1.0 - np.abs(rng.normal(0.0, 0.004, size=n_days)))
        frames.append(
            pl.DataFrame(
                {
                    "symbol": [sym] * n_days,
                    "event_time": times,
                    "open": opens,
                    "high": highs,
                    "low": lows,
                    "close": closes,
                    "volume": np.full(n_days, volume),
                }
            )
        )
    return pl.concat(frames, how="vertical")


class _PeekingStrategy:
    name = "lookahead_canary"

    def warmup_bars(self) -> int:
        return 0

    def on_bar(self, ctx: Context, bars: BarSlice) -> list[Signal]:
        future = ctx.now + timedelta(days=1)
        ctx.data.get(["SPY"], as_of=future)
        return []


class _BuyAndHoldStrategy:
    def __init__(self, symbol: str = "SPY", qty: float = 1000.0) -> None:
        self.name = f"buy_hold_{symbol}"
        self._symbol = symbol
        self._qty = qty
        self._entered = False

    def warmup_bars(self) -> int:
        return 0

    def on_bar(self, ctx: Context, bars: BarSlice) -> list[Signal]:
        if not self._entered:
            self._entered = True
            ctx.submit_order(self._symbol, OrderSide.BUY, self._qty, strategy_name=self.name)
            return [Signal(self._symbol, ctx.now, 1.0, self.name)]
        return []


class _SmaCrossStrategy:
    name = "sma_cross"

    def __init__(self, fast: int = 5, slow: int = 20, symbol: str = "SPY") -> None:
        self._fast = fast
        self._slow = slow
        self._symbol = symbol

    def warmup_bars(self) -> int:
        return self._slow

    def on_bar(self, ctx: Context, bars: BarSlice) -> list[Signal]:
        hist = ctx.data.get([self._symbol], as_of=ctx.now, lookback=self._slow)
        closes = hist["close"].to_numpy()
        if closes.size < self._slow:
            return []
        fast_ma = float(np.mean(closes[-self._fast :]))
        slow_ma = float(np.mean(closes[-self._slow :]))
        pos = ctx.position_qty(self._symbol)
        if fast_ma > slow_ma and pos == 0.0:
            price = float(closes[-1])
            qty = math.floor(ctx.cash / price)
            if qty > 0:
                ctx.submit_order(self._symbol, OrderSide.BUY, qty, strategy_name=self.name)
                return [Signal(self._symbol, ctx.now, 1.0, self.name)]
        elif fast_ma < slow_ma and pos > 0.0:
            ctx.submit_order(self._symbol, OrderSide.SELL, pos, strategy_name=self.name)
            return [Signal(self._symbol, ctx.now, -1.0, self.name)]
        return []


class _RoundTripTrader:
    name = "known_trades"

    def warmup_bars(self) -> int:
        return 0

    def on_bar(self, ctx: Context, bars: BarSlice) -> list[Signal]:
        # Bar 0 -> buy 100 filled at bar 1 open; bar 2 -> sell 100 filled at bar 3 open.
        if ctx.now == datetime(2024, 1, 1, tzinfo=UTC):
            ctx.submit_order("SPY", OrderSide.BUY, 100.0, strategy_name=self.name)
        elif ctx.now == datetime(2024, 1, 3, tzinfo=UTC):
            ctx.submit_order("SPY", OrderSide.SELL, 100.0, strategy_name=self.name)
        return []


def test_lookahead_canary_raises_error() -> None:
    bars = _make_daily_series(["SPY"], 10)
    engine = BacktestEngine(BacktestConfig(initial_cash=100_000.0, cost_model=ZERO_COSTS))
    with pytest.raises(LookAheadError, match="Look-ahead blocked"):
        engine.run(bars, _PeekingStrategy())


def test_zero_cost_buy_and_hold_matches_spy_return_within_0_05_pct() -> None:
    bars = _make_daily_series(["SPY"], 500, seed=7, volume=10_000_000.0)
    # Use exact open[0] == close[0] so entry at bar 1 open equals bar 0 close.
    first_close = float(bars["close"][0])
    last_close = float(bars["close"][-1])
    qty = 100_000.0 / first_close

    engine = BacktestEngine(
        BacktestConfig(
            initial_cash=100_000.0,
            cost_model=ZERO_COSTS,
            max_participation_rate=1.0,
        )
    )
    res = engine.run(bars, _BuyAndHoldStrategy("SPY", qty=qty), benchmark_symbol="SPY")
    metrics = compute_metrics(res)
    spy_total_return = last_close / first_close - 1.0
    assert abs(metrics.total_return - spy_total_return) < 0.0005  # < 0.05%


def test_costs_lower_returns_by_exact_expected_amount() -> None:
    start = datetime(2024, 1, 1, tzinfo=UTC)
    bars = pl.DataFrame(
        {
            "symbol": ["SPY"] * 5,
            "event_time": [start + timedelta(days=i) for i in range(5)],
            "open": [100.0, 100.0, 105.0, 110.0, 110.0],
            "high": [101.0, 106.0, 111.0, 111.0, 111.0],
            "low": [99.0, 99.0, 104.0, 109.0, 109.0],
            "close": [100.0, 105.0, 110.0, 110.0, 110.0],
            "volume": [100_000.0] * 5,
        }
    )
    cost_model = CostModel(
        name="fixed_test",
        per_share_commission=0.01,
        sec_fee_rate=0.0001,
        finra_taf_per_share=0.0,
        spread_bps=10.0,  # 5 bps half-spread
        impact_k=0.0,
        short_borrow_rate_annual=0.0,
    )
    gross_res = BacktestEngine(BacktestConfig(initial_cash=50_000.0, cost_model=ZERO_COSTS)).run(
        bars, _RoundTripTrader()
    )
    net_res = BacktestEngine(BacktestConfig(initial_cash=50_000.0, cost_model=cost_model)).run(
        bars, _RoundTripTrader()
    )

    # Buy 100 @ 100: comm $1 + half-spread $5 = $6
    # Sell 100 @ 110: comm $1 + SEC $1.10 + half-spread $5.50 = $7.60
    expected_cost = 6.0 + 7.60
    assert gross_res.equity_curve[-1].equity == pytest.approx(51_000.0)
    assert net_res.cost_breakdown["total"] == pytest.approx(expected_cost)
    assert net_res.equity_curve[-1].equity == pytest.approx(51_000.0 - expected_cost)

    # Verify JSON and HTML report outputs.
    report_json = json.loads(render_report_json(net_res))
    assert report_json["strategy_name"] == "known_trades"
    assert len(report_json["trades"]) == 1
    html_out = render_report_html(net_res)
    assert "<svg" in html_out and "known_trades" in html_out


def test_sma_crossover_matches_hand_calculation_within_0_1_pct() -> None:
    bars = _make_daily_series(["SPY"], 250, seed=123, volume=10_000_000.0)
    fast, slow = 5, 20
    engine = BacktestEngine(
        BacktestConfig(
            initial_cash=100_000.0,
            cost_model=ZERO_COSTS,
            max_participation_rate=1.0,
        )
    )
    res = engine.run(bars, _SmaCrossStrategy(fast=fast, slow=slow), benchmark_symbol="SPY")
    metrics = compute_metrics(res)

    # Independent hand-calculation loop matching next-bar open fills.
    opens = bars["open"].to_numpy()
    closes = bars["close"].to_numpy()
    cash = 100_000.0
    shares = 0.0
    pending: tuple[str, float] | None = None
    for t in range(len(closes)):
        if pending is not None:
            side, qty = pending
            if side == "buy":
                cash -= qty * opens[t]
                shares += qty
            else:
                cash += qty * opens[t]
                shares -= qty
            pending = None
        if t >= slow:
            fast_ma = float(np.mean(closes[t - fast + 1 : t + 1]))
            slow_ma = float(np.mean(closes[t - slow + 1 : t + 1]))
            if fast_ma > slow_ma and shares == 0.0:
                pending = ("buy", float(math.floor(cash / closes[t])))
            elif fast_ma < slow_ma and shares > 0.0:
                pending = ("sell", shares)
    hand_return = (cash + shares * closes[-1]) / 100_000.0 - 1.0
    assert abs(metrics.total_return - hand_return) < 0.001  # < 0.1%


def test_bracket_oco_and_pdt_warning() -> None:
    start = datetime(2024, 1, 2, 14, 0, tzinfo=UTC)
    rows = []
    # 5 same-day round trips on a $10k account trigger PDT warning on 4th & 5th.
    for d in range(5):
        day = start + timedelta(days=d)
        rows.append(
            {
                "symbol": "SPY",
                "event_time": day,
                "open": 100.0,
                "high": 101.0,
                "low": 99.0,
                "close": 100.0,
                "volume": 100_000.0,
            }
        )
        rows.append(
            {
                "symbol": "SPY",
                "event_time": day + timedelta(minutes=1),
                "open": 100.0,
                "high": 101.0,
                "low": 99.0,
                "close": 100.0,
                "volume": 100_000.0,
            }
        )
        rows.append(
            {
                "symbol": "SPY",
                "event_time": day + timedelta(minutes=2),
                "open": 100.0,
                "high": 106.0,
                "low": 99.5,
                "close": 105.0,
                "volume": 100_000.0,
            }
        )
    bars = pl.DataFrame(rows)

    class _BracketDayTrader:
        name = "bracket_pdt"

        def warmup_bars(self) -> int:
            return 0

        def on_bar(self, ctx: Context, bar_slice: BarSlice) -> list[Signal]:
            if ctx.now.minute == 0 and ctx.position_qty("SPY") == 0.0:
                ctx.submit_order(
                    "SPY",
                    OrderSide.BUY,
                    10.0,
                    take_profit=105.0,
                    stop_loss=95.0,
                    strategy_name=self.name,
                )
            return []

    res = BacktestEngine(
        BacktestConfig(
            initial_cash=10_000.0,
            timeframe=Timeframe.M1,
            cost_model=ZERO_COSTS,
        )
    ).run(bars, _BracketDayTrader())
    assert len(res.trades) == 5
    assert len(res.pdt_warnings) >= 1


def test_10_years_x_500_symbols_under_60s() -> None:
    symbols = [f"SYM{i:03d}" for i in range(500)]
    bars = _make_daily_series(symbols, n_days=2520, seed=99)

    class _NoopEqualWeight:
        name = "perf_500"

        def warmup_bars(self) -> int:
            return 20

        def on_bar(self, ctx: Context, bar_slice: BarSlice) -> list[Signal]:
            if (
                ctx.now == bar_slice.timestamp
                and len(ctx.data._matrix.symbols) == 500
                and not getattr(self, "_done", False)
            ):
                self._done = True
                ctx.submit_order("SYM000", OrderSide.BUY, 100.0, strategy_name=self.name)
            return []

    res = BacktestEngine(BacktestConfig(initial_cash=1_000_000.0, cost_model=ZERO_COSTS)).run(
        bars, _NoopEqualWeight()
    )
    assert res.elapsed_seconds < 60.0
    assert len(res.equity_curve) == 2520
