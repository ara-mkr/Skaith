"""Strategy specs and interpreter: validation, causality, and accounting."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import polars as pl
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from helix.backtest import BacktestConfig, BacktestEngine
from helix.backtest.costs import ALPACA_EQUITY_COSTS, RETAIL_CRYPTO_COSTS, ZERO_COSTS
from helix.backtest.engine import prepare_panel
from helix.domain.trading import LookAheadError
from helix.features.panel import NEEDS_WINDOW, compute_indicator
from helix.research.catalog import CATALOG, survivorship_warning
from helix.research.spec import StrategySpec
from helix.research.strategy import SpecStrategy, StrategyState

START = datetime(2015, 1, 1, tzinfo=UTC)


def make_bars(symbols: list[str], n: int, *, seed: int = 1, vol: float = 0.012) -> pl.DataFrame:
    """Synthetic prices, used only to exercise code paths in tests."""
    rng = np.random.default_rng(seed)
    frames = []
    for k, sym in enumerate(symbols):
        rets = rng.normal(0.0003 + 0.0001 * k, vol, n)
        close = 100.0 * np.exp(np.cumsum(rets))
        open_ = np.concatenate([[100.0], close[:-1]]) * (1 + rng.normal(0, vol / 4, n))
        frames.append(
            pl.DataFrame(
                {
                    "symbol": [sym] * n,
                    "event_time": [START + timedelta(days=i) for i in range(n)],
                    "open": open_,
                    "high": np.maximum(open_, close) * 1.004,
                    "low": np.minimum(open_, close) * 0.996,
                    "close": close,
                    "volume": np.full(n, 5e6),
                }
            )
        )
    return pl.concat(frames)


def config(spec: StrategySpec, **over: Any) -> BacktestConfig:
    base: dict[str, Any] = {
        "allow_short": False,
        "clip_buys_to_cash": True,
        "cost_model": RETAIL_CRYPTO_COSTS if spec.crypto else ALPACA_EQUITY_COSTS,
    }
    return BacktestConfig(**{**base, **over})


def shrink(spec: StrategySpec) -> StrategySpec:
    """Shorter training window so the learned ranker can be exercised on small panels."""
    if spec.signal.kind != "learned_rank":
        return spec
    raw = spec.model_dump(mode="json")
    raw["signal"].update(train_bars=500, retrain_every=60)
    return StrategySpec.model_validate(raw)


@settings(max_examples=30, deadline=None)
@given(
    name=st.sampled_from([*sorted(NEEDS_WINDOW), "price", "ibs"]),
    window=st.integers(2, 40),
    cut=st.integers(45, 119),
    seed=st.integers(0, 1000),
)
def test_features_never_change_when_future_bars_are_removed(
    name: str, window: int, cut: int, seed: int
) -> None:
    rng = np.random.default_rng(seed)
    closes = 50 * np.exp(np.cumsum(rng.normal(0, 0.02, (120, 3)), axis=0))
    closes[:10, 1] = np.nan  # listed later
    highs, lows, vols = closes * 1.01, closes * 0.99, rng.uniform(1e3, 1e4, (120, 3))

    def calc(n: int) -> np.ndarray:  # type: ignore[type-arg]
        return compute_indicator(
            name,
            window,
            highs=highs[:n],
            lows=lows[:n],
            closes=closes[:n],
            volumes=vols[:n],
            bars_per_year=252,
        )

    np.testing.assert_allclose(calc(120)[:cut], calc(cut), rtol=1e-9, equal_nan=True)


@pytest.mark.parametrize("strategy_id", sorted(CATALOG))
def test_past_decisions_do_not_depend_on_the_future(strategy_id: str) -> None:
    spec = shrink(CATALOG[strategy_id])
    n, cut = (1100, 1000) if spec.signal.kind == "learned_rank" else (700, 560)
    bars = make_bars(spec.symbols(), n)
    cutoff = START + timedelta(days=cut)

    def decisions(frame: pl.DataFrame) -> list[tuple[datetime, dict[str, float]]]:
        strat = SpecStrategy(spec)
        BacktestEngine(config(spec)).run(frame, strat)
        return [row for row in strat.weight_log if row[0] < cutoff]

    full = decisions(bars)
    truncated = decisions(bars.filter(pl.col("event_time") < cutoff))
    assert full == truncated
    assert any(w for _, w in full), "the strategy must actually trade for this test to mean much"


def test_peeking_forward_raises() -> None:
    spec = CATALOG["trend_200"]

    class Peek(SpecStrategy):
        def on_bar(self, ctx: Any, bars: Any) -> list[Any]:
            with pytest.raises(LookAheadError):
                ctx.data.feature("price", 0, as_of=ctx.now, ago=-1)
            with pytest.raises(LookAheadError):
                ctx.data.feature("price", 0, as_of=ctx.now + timedelta(days=1))
            return []

    BacktestEngine(config(spec)).run(make_bars(["SPY"], 210), Peek(spec))


@pytest.mark.parametrize("strategy_id", ["dual_momentum", "rsi2_pullback", "crypto_trend"])
def test_account_is_never_leveraged_short_or_overdrawn(strategy_id: str) -> None:
    spec = CATALOG[strategy_id]
    res = BacktestEngine(config(spec)).run(
        make_bars(spec.symbols(), 700, vol=0.04), SpecStrategy(spec)
    )
    assert res.fills
    assert min(p.cash for p in res.equity_curve) > -1.0
    assert max(p.leverage for p in res.equity_curve) <= 1.0001
    assert min(p.net_exposure for p in res.equity_curve) >= -1e-6


def test_buy_and_hold_allocation_matches_hand_calculation() -> None:
    spec = StrategySpec.model_validate(
        {
            "name": "Hold one",
            "universe": ["SPY"],
            "benchmark": "SPY",
            "signal": {"kind": "allocation"},
            "min_trade": 0.2,
        }
    )
    bars = make_bars(["SPY"], 100)
    res = BacktestEngine(config(spec, cost_model=ZERO_COSTS)).run(bars, SpecStrategy(spec))
    first = res.fills[0]
    # Decided at the close of bar 2 (after warmup), filled at the open of bar 3.
    assert first.timestamp == START + timedelta(days=3)
    assert first.price == pytest.approx(bars["open"][3])
    expected = 100_000 + first.quantity * (bars["close"][99] - first.price)
    assert res.equity_curve[-1].equity == pytest.approx(expected)


def test_trading_waits_until_every_symbol_is_listed() -> None:
    spec = CATALOG["risk_parity"]
    late = START + timedelta(days=300)
    bars = make_bars(spec.symbols(), 600).filter(
        (pl.col("symbol") != "GLD") | (pl.col("event_time") >= late)
    )
    res = BacktestEngine(config(spec)).run(bars, SpecStrategy(spec))
    assert res.fills[0].timestamp > late


def test_stop_loss_exits_and_waits_for_a_fresh_signal() -> None:
    closes = [100.0] * 5 + [101, 102, 103, 104, 105, 95, 104, 105, 106, 107]
    n = len(closes)
    bars = pl.DataFrame(
        {
            "symbol": ["SPY"] * n,
            "event_time": [START + timedelta(days=i) for i in range(n)],
            "open": closes,
            "high": [c + 0.1 for c in closes],
            "low": [c - 0.1 for c in closes],
            "close": closes,
            "volume": [1e9] * n,
        }
    )
    spec = StrategySpec.model_validate(
        {
            "name": "Stops",
            "universe": ["SPY"],
            "benchmark": "SPY",
            "signal": {
                "kind": "rules",
                "entry": [
                    {"left": {"indicator": "roc", "window": 4}, "op": "above", "right": -0.5}
                ],
            },
            "exits": {"stop_loss": 0.04},
        }
    )
    strat = SpecStrategy(spec)
    BacktestEngine(config(spec)).run(bars, strat)
    weights = [w.get("SPY", 0.0) for _, w in strat.weight_log]
    assert weights[0] == 1.0
    assert weights[-1] == 0.0, "entry never turned off, so it must not re-buy after the stop"


def test_state_round_trips_through_json() -> None:
    spec = CATALOG["breakout_55"]
    strat = SpecStrategy(spec)
    BacktestEngine(config(spec)).run(make_bars(spec.symbols(), 400), strat)
    assert strat.state.holdings
    assert StrategyState.from_dict(strat.state.to_dict()) == strat.state


def _rule(left: dict[str, Any], right: Any) -> dict[str, Any]:
    return {
        "name": "Bad idea",
        "universe": ["SPY"],
        "benchmark": "SPY",
        "signal": {"kind": "rules", "entry": [{"left": left, "op": "above", "right": right}]},
    }


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (_rule({"indicator": "price"}, 100.0), "price level"),
        (_rule({"indicator": "price"}, {"indicator": "rsi", "window": 2}), "Cannot compare"),
        (_rule({"indicator": "sma"}, {"indicator": "price"}), "needs a window"),
        (_rule({"indicator": "ibs", "window": 3}, 0.5), "does not take"),
        ({**_rule({"indicator": "ibs"}, 0.5), "universe": ["SPY", "BTC/USD"]}, "calendars"),
        ({**_rule({"indicator": "ibs"}, 0.5), "leverage": 3}, "Extra inputs"),
        ({**_rule({"indicator": "ibs"}, 0.5), "sizing": {"max_gross": 2.0}}, "less than"),
    ],
)
def test_invalid_specs_are_rejected(raw: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        StrategySpec.model_validate(raw)


def test_identity_ignores_names_but_not_logic() -> None:
    spec = CATALOG["trend_200"]
    renamed = spec.model_copy(update={"name": "Something else"})
    changed = spec.model_copy(update={"rebalance": "weekly"})
    assert renamed.fingerprint() == spec.fingerprint() != changed.fingerprint()
    assert changed.family() == spec.family()


def test_every_catalog_strategy_explains_itself_and_biases_are_flagged() -> None:
    for spec in CATALOG.values():
        assert spec.thesis and len(spec.describe()) >= 3
    assert survivorship_warning(["SPY", "TLT"]) == ""
    assert "hindsight" in survivorship_warning(["AAPL", "NVDA"])
    assert "Dead coins" in survivorship_warning(["ETH/USD"])


def test_prepared_panel_gives_identical_results() -> None:
    spec = CATALOG["sector_momentum"]
    bars, cfg = make_bars(spec.symbols(), 500), config(spec)
    a = BacktestEngine(cfg).run(bars, SpecStrategy(spec))
    b = BacktestEngine(cfg).run(prepare_panel(bars, cfg), SpecStrategy(spec))
    assert [p.equity for p in a.equity_curve] == [p.equity for p in b.equity_curve]
