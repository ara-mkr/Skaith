"""Idle money: it goes to work, makes room when asked, and never goes missing."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from helix.backtest.engine import prepare_panel, view_at
from helix.data.history import HistoryStore, RawHistory
from helix.missions import core
from helix.missions.keeper import CADENCE
from helix.missions.models import Mission
from helix.research.evidence import make_config
from helix.research.spec import StrategySpec
from helix.research.strategy import SpecStrategy
from tests.test_missions import Pot, total
from tests.test_paper_desk import HOLD

FRIDAY = datetime(2026, 3, 6, 14, 30, tzinfo=UTC)


def moving(slope: dict[str, float], n: int = 1900) -> Callable[[str], RawHistory]:
    """Prices that rise or fall steadily, ending at 100."""

    def fetch(symbol: str) -> RawHistory:
        close = 100 * np.exp(slope.get(symbol, 0.0001) * (np.arange(n) - n + 1))
        first = FRIDAY - timedelta(days=n - 1)
        body = close.tolist()
        return RawHistory(
            timestamps=[int((first + timedelta(days=i)).timestamp()) for i in range(n)],
            opens=body, highs=(close * 1.002).tolist(), lows=(close * 0.998).tolist(),
            closes=body, volumes=[1e7] * n, adj_closes=body, source="test",
        )  # fmt: skip

    return fetch


@pytest.fixture
def pot(tmp_path: Path) -> Pot:
    made = Pot(tmp_path)
    made.world.fetch = moving({"SPY": 0.0005})
    made.world.price["IEF"] = 100.0
    return made


def idle(pot: Pot, **kw: object) -> str:
    """A space whose first round is over and found nothing."""
    mid = pot.open(idle_money="core", **kw)
    pot.keeper._finish_live(mid)
    pot.keeper._own(mid).next_cycle_at = pot.world.now + 10 * CADENCE
    return mid


def settle(pot: Pot, mid: str, ticks: int = 4) -> Mission:
    for _ in range(ticks):
        pot.world.tick()
        assert pot.keeper.get(mid).value == pytest.approx(total(pot, mid)), "money went missing"
    return pot.keeper.get(mid)


@pytest.mark.parametrize(("slope", "held"), [(0.0005, "SPY"), (-0.0005, "IEF")])
def test_the_rule_holds_stocks_in_a_rise_and_bonds_in_a_fall(
    tmp_path: Path, slope: float, held: str
) -> None:
    rule = core.spec("balanced")
    history = HistoryStore(tmp_path, fetcher=moving({"SPY": slope}), clock=lambda: FRIDAY)
    panel = prepare_panel(history.panel(rule.symbols())[0], make_config(rule))
    decision = SpecStrategy(rule).decide(
        *view_at(panel, len(panel.timestamps) - 1), force_review=True
    )
    assert decision.targets == {held: 1.0}
    assert "200-day average" in " ".join(rule.describe())
    assert core.spec("careful").sizing.max_gross == 0.5


def test_a_trend_switch_needs_exactly_two_symbols() -> None:
    body = core.spec("bold").model_dump(mode="json") | {"universe": ["SPY", "IEF", "GLD"]}
    with pytest.raises(ValueError, match="two symbols"):
        StrategySpec.model_validate(body)


def test_idle_money_is_put_to_work(pot: Pot) -> None:
    mid = idle(pot)
    m = settle(pot, mid)
    assert m.core is not None and m.strategies == [] and m.cash == pytest.approx(0.0, abs=0.01)
    child = pot.world.desk.get(m.core.space_id)
    assert set(child.holdings) == {"SPY"} and child.mission_id == mid
    pot.world.tick(SPY=110.0)
    assert pot.keeper.get(mid).value == pytest.approx(1100, rel=0.005)


def test_it_waits_while_a_round_is_thinking_and_respects_cash_and_coins(pot: Pot) -> None:
    thinking = pot.open(idle_money="core")
    cash = idle(pot)
    pot.keeper._own(cash).idle_money = "cash"
    coins = idle(pot, markets=["crypto"])
    for _ in range(3):
        pot.world.tick()
    assert all(pot.keeper.get(i).sleeves == [] for i in (thinking, cash, coins))


def test_it_makes_room_for_a_strategy_and_takes_the_rest_back(pot: Pot) -> None:
    mid = idle(pot)
    settle(pot, mid)
    report = pot.world.desk.lab.evaluate(HOLD)
    m = pot.fund(mid, report, 0.4)
    m = settle(pot, mid, 6)
    assert [s.name for s in m.strategies] == ["Always long"] and m.core is not None
    assert m.strategies[0].weight == 0.4 and m.cash < 1.0
    strategy = pot.world.desk.get(m.strategies[0].space_id)
    assert strategy.capital == pytest.approx(400, rel=0.01)
    assert m.retired == [], "moving idle money is not a strategy that failed"


def test_money_that_comes_home_is_added_to_it_but_small_change_is_not(pot: Pot) -> None:
    mid = idle(pot)
    first = settle(pot, mid).core
    pot.keeper._own(mid).cash += 50
    pot.world.tick(pot.world.now + timedelta(days=1))
    kept = settle(pot, mid).core
    assert first and kept and kept.space_id == first.space_id
    pot.keeper._own(mid).cash += 200
    m = settle(pot, mid, 6)
    assert m.core and m.core.space_id != first.space_id and m.cash < 1.0
    assert m.value == pytest.approx(1250, rel=0.01)


def test_after_a_disaster_it_rests(pot: Pot) -> None:
    mid = idle(pot)
    settle(pot, mid)
    pot.world.tick(SPY=55.0)
    pot.world.tick(pot.world.now + timedelta(hours=2))
    m = settle(pot, mid)
    assert m.core is None and m.core_rests_until and m.status == "alive"
    assert 500 < m.cash == m.value and any("rests until" in e.text for e in m.events)


def test_pause_cash_out_and_a_restart_leave_nothing_behind(pot: Pot) -> None:
    mid = idle(pot)
    settle(pot, mid)
    pot.reboot()
    m = settle(pot, mid)
    assert m.core and pot.world.desk.get(m.core.space_id).holdings
    pot.keeper.pause(mid)
    assert pot.world.desk.get(m.core.space_id).status == "paused"
    pot.keeper.resume(mid)
    pot.keeper.cash_out(mid)
    m = settle(pot, mid)
    assert m.sleeves == [] and m.cash == pytest.approx(m.value) and m.value > 990


def test_spaces_from_before_keep_their_cash() -> None:
    old = {
        "id": "ms-1", "name": "Old", "capital": 100, "cash": 100, "floor": 0.1, "style": "bold",
        "markets": ["us_index"], "team": {}, "created_at": FRIDAY.isoformat(), "peak": 100,
        "value": 100,
    }  # fmt: skip
    assert not core.wanted(Mission.model_validate(old))
