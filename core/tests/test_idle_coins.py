"""Money that waits inside a coin strategy: stocks and coins keep different calendars."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from helix.data.history import RawHistory, is_crypto
from helix.missions import core
from helix.research.spec import StrategySpec
from helix.spaces.desk import CreateSpace, Space, SpaceLimits
from tests.test_paper_desk import World

LAST = datetime(2026, 4, 30, tzinfo=UTC)
# Coins fall, then jump on Saturday 14 March 2026 and keep rising.
JUMP = datetime(2026, 3, 14, tzinfo=UTC)
MONDAY_OPEN = datetime(2026, 3, 16, 13, 31, tzinfo=UTC)
WIDE = SpaceLimits(max_drawdown=0.9, max_daily_loss=0.9, auto_restart=False)

COINS = StrategySpec.model_validate(
    {
        "name": "Coin trend",
        "universe": ["BTC/USD"],
        "benchmark": "BTC/USD",
        "signal": {
            "kind": "rules",
            "entry": [
                {
                    "left": {"indicator": "price"},
                    "op": "above",
                    "right": {"indicator": "sma", "window": 20},
                }
            ],
        },
    }
)


def prices(symbol: str) -> RawHistory:
    """Coins every day, stocks on weekdays only. Stocks rise steadily."""
    days = [LAST - timedelta(days=i) for i in range(1500)][::-1]
    if not is_crypto(symbol):
        days = [d for d in days if d.weekday() < 5]
        close = 100 * np.exp(0.0005 * np.arange(len(days)))
    else:
        close = np.array(
            [100 * np.exp(-0.002 * (d - LAST).days) * (2.0 if d >= JUMP else 1.0) for d in days]
        )
    at = 0 if is_crypto(symbol) else 14.5
    body = close.tolist()
    return RawHistory(
        timestamps=[int((d + timedelta(hours=at)).timestamp()) for d in days],
        opens=body, highs=(close * 1.001).tolist(), lows=(close * 0.999).tolist(), closes=body,
        volumes=[1e7] * len(days), adj_closes=body, source="test",
    )  # fmt: skip


@pytest.fixture
def world(tmp_path: Path) -> World:
    made = World(tmp_path)
    made.fetch = prices
    made.price.update({"BTC/USD": 100.0, "SPY": 100.0, "IEF": 100.0})
    return made


def visit(world: World, sid: str, when: datetime, times: int = 3) -> Space:
    """Open the app at `when`: it reads the newest closed bars, then ticks a few times."""
    world.now = when
    for symbol in ("BTC/USD", "SPY", "IEF"):  # quotes agree with the newest bar
        raw = prices(symbol)
        world.price[symbol] = next(
            c
            for t, c in zip(raw.timestamps[::-1], raw.closes[::-1], strict=True)
            if t <= when.timestamp()
        )
    world.desk = world.boot()
    for _ in range(times):
        world.tick()
        space = world.desk.get(sid)
        assert space.cash >= -1e-9
    return space


def fund(world: World, idle: bool = True) -> str:
    world.now = datetime(2026, 3, 11, 14, 0, tzinfo=UTC)  # a Wednesday, market open
    world.desk = world.boot()
    rule = core.spec("balanced") if idle else None
    body = CreateSpace(name="Coins", capital=1000, limits=WIDE)
    return world.desk.create(body, COINS, idle=rule).id


def test_money_waiting_in_a_coin_strategy_follows_the_core(world: World) -> None:
    space = visit(world, fund(world), datetime(2026, 3, 11, 14, 5, tzinfo=UTC))
    assert set(space.holdings) == {"SPY"} and space.cash < 10
    assert space.strategy_state["targets"] == {}, "the coin strategy itself still waits"


def test_a_weekend_signal_waits_for_the_stock_market_to_pay_for_it(world: World) -> None:
    sid = fund(world)
    visit(world, sid, datetime(2026, 3, 11, 14, 5, tzinfo=UTC))
    sunday = visit(world, sid, datetime(2026, 3, 15, 0, 30, tzinfo=UTC))
    assert set(sunday.holdings) == {"SPY"}
    notes = {(o.side, o.symbol): o.note for o in sunday.orders}
    assert notes[("sell", "SPY")] == "Waiting for the market to open"
    assert "sale" in notes[("buy", "BTC/USD")]
    assert not any("no cash left" in e.text for e in sunday.events)
    monday = visit(world, sid, MONDAY_OPEN)
    assert set(monday.holdings) == {"BTC/USD"} and monday.cash < 10 and not monday.orders


def test_when_the_coins_are_sold_the_money_goes_back(world: World) -> None:
    sid = fund(world)
    for when in (
        datetime(2026, 3, 11, 14, 5, tzinfo=UTC),
        datetime(2026, 3, 15, 0, 30, tzinfo=UTC),
    ):
        visit(world, sid, when)
    held = visit(world, sid, MONDAY_OPEN)
    assert set(held.holdings) == {"BTC/USD"}
    # The jump leaves the 20-day average behind until it catches up; then the coins are sold.
    for day in range(17, 45):
        when = datetime(2026, 3, 1, 14, 0, tzinfo=UTC) + timedelta(days=day)
        space = visit(world, sid, when)
        if "BTC/USD" not in space.holdings and when.weekday() < 5:
            break
    assert set(space.holdings) == {"SPY"} and space.cash < 0.03 * space.value()


def test_the_coin_strategy_decides_exactly_as_without_the_core(world: World) -> None:
    both = [fund(world), fund(world, idle=False)]
    for day in range(20):
        when = datetime(2026, 3, 11, 15, 0, tzinfo=UTC) + timedelta(days=day)
        for sid in both:
            visit(world, sid, when, times=1)
        a, b = (world.desk.get(s) for s in both)
        assert a.strategy_state["targets"] == b.strategy_state["targets"], when
        assert a.last_bar == b.last_bar


def test_the_core_rule_is_not_bent_by_weekends(world: World) -> None:
    """Its 200-day average means 200 stock days, whoever it shares a space with."""
    alone = world.desk.create(
        CreateSpace(name="Core", capital=1000, limits=WIDE), core.spec("balanced")
    )
    sid = fund(world)
    alone = world.desk.create(
        CreateSpace(name="Core", capital=1000, limits=WIDE), core.spec("balanced")
    )
    space = visit(world, sid, datetime(2026, 3, 11, 14, 5, tzinfo=UTC))
    assert space.idle_state["targets"] == world.desk.get(alone.id).strategy_state["targets"]


def test_it_does_not_think_again_on_every_tick(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After the stock close and before midnight the two calendars disagree for hours."""
    sid = fund(world)
    evening = datetime(2026, 3, 11, 21, 0, tzinfo=UTC)
    visit(world, sid, evening, times=2)
    from helix.spaces import desk

    calls: list[int] = []
    real = desk.prepare_panel
    monkeypatch.setattr(desk, "prepare_panel", lambda *a: calls.append(1) or real(*a))
    for _ in range(5):
        world.tick()
    assert calls == []
