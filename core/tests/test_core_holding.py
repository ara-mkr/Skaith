"""Idle money: it goes to work, makes room when asked, and never goes missing."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from helix.backtest.engine import prepare_panel, view_at
from helix.data.history import CorporateAction, HistoryStore, RawHistory
from helix.missions import core
from helix.missions.keeper import CADENCE
from helix.missions.models import Mission, NewMission
from helix.research.evidence import Run, make_config
from helix.research.spec import StrategySpec
from helix.research.strategy import Decision, SpecStrategy
from helix.spaces.desk import _fill_up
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
    mid = pot.open(**{"idle_money": "core", **kw})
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


def test_a_new_space_holds_stocks_and_older_ones_keep_what_they_had(pot: Pot) -> None:
    assert NewMission(name="New").idle_money == "stocks"
    m = pot.keeper.get(idle(pot))
    for choice, held in (("stocks", ["SPY"]), ("core", ["SPY", "IEF"])):
        assert core.rule_for(m.model_copy(update={"idle_money": choice})).universe == held


@pytest.mark.parametrize(("style", "share"), [("balanced", 1.0), ("careful", 0.5)])
def test_stocks_are_held_through_a_crash_that_the_old_rule_would_have_sold(
    pot: Pot, style: str, share: float
) -> None:
    mid = idle(pot, idle_money="stocks", style=style)
    m = settle(pot, mid)
    assert m.core is not None
    before = pot.world.desk.get(m.core.space_id)
    assert set(before.holdings) == {"SPY"}
    assert before.holdings["SPY"].quantity * 100 == pytest.approx(1000 * share, rel=0.02)
    for price in (80.0, 60.0, 45.0):
        pot.world.now += timedelta(days=35)
        pot.world.tick(SPY=price)
        pot.world.tick(pot.world.now + timedelta(minutes=30))
        m = settle(pot, mid)
    assert m.status == "alive" and m.core_rests_until is None and m.core is not None
    assert set(pot.world.desk.get(m.core.space_id).holdings) == {"SPY"}
    assert m.value == pytest.approx(1000 * (1 - share * 0.55), rel=0.08)


def test_the_floor_still_closes_a_space_that_holds_stocks(pot: Pot) -> None:
    mid = idle(pot, idle_money="stocks", floor=0.6)
    settle(pot, mid)
    pot.jump(SPY=55.0)
    m = settle(pot, mid)
    assert m.status == "dead" and m.sleeves == []


def test_spaces_from_before_keep_their_cash() -> None:
    old = {
        "id": "ms-1", "name": "Old", "capital": 100, "cash": 100, "floor": 0.1, "style": "bold",
        "markets": ["us_index"], "team": {}, "created_at": FRIDAY.isoformat(), "peak": 100,
        "value": 100,
    }  # fmt: skip
    assert not core.wanted(Mission.model_validate(old))


def test_a_share_is_never_rounded_up_to_more_than_there_is(pot: Pot) -> None:
    mid = pot.open()
    report = pot.world.desk.lab.evaluate(HOLD)
    pot.keeper._own(mid).cash = 777.7777
    pot.world.tick()
    m = pot.fund(mid, report)
    assert m.cash >= 0 and pot.world.desk.get(m.sleeves[0].space_id).capital == 777.77


def waiting() -> StrategySpec:
    """A strategy that never buys: the price would have to double its average first."""
    never = {"indicator": "sma", "window": 180, "multiplier": 2.0}
    entry = [{"left": {"indicator": "price"}, "op": "above", "right": never}]
    signal = {"kind": "rules", "entry": entry}
    return StrategySpec.model_validate(
        {"name": "Waits", "universe": ["QQQ"], "benchmark": "SPY", "signal": signal}
    )


def test_money_waiting_inside_a_strategy_works_too(pot: Pot) -> None:
    pot.world.price["QQQ"] = 100.0
    report = pot.world.desk.lab.evaluate(waiting())
    busy = idle(pot)
    m = pot.fund(busy, report)
    m = settle(pot, busy)
    assert [s.name for s in m.strategies] == ["Waits"]
    child = pot.world.desk.get(m.strategies[0].space_id)
    assert set(child.holdings) == {"SPY"} and child.cash < 0.01 * child.capital
    assert any("idle money" in f.reason for f in child.fills)
    assert child.strategy_state["targets"] == {}, "the strategy itself still wants nothing"

    old = pot.open()  # this one keeps its idle money in cash
    m = pot.fund(old, report)
    assert pot.world.desk.get(m.strategies[0].space_id).holdings == {}


def test_a_strategy_is_judged_without_its_idle_money(pot: Pot) -> None:
    pot.world.price["QQQ"] = 100.0
    report = pot.world.desk.lab.evaluate(waiting())
    mid = idle(pot)
    pot.fund(mid, report)
    sid = settle(pot, mid).strategies[0].space_id
    pot.world.now += timedelta(days=40)
    pot.world.tick(SPY=80.0)
    space = pot.world.desk.get(sid)
    seen = pot.world.desk.tracking(space)
    assert space.value() < 0.85 * space.capital and seen and seen["actual"] == 0.0


def test_the_strategy_comes_first_and_nothing_is_borrowed() -> None:
    own = Decision({"SPY": 0.3, "QQQ": 0.2}, {"SPY": "signal"}, True)
    full = _fill_up(own, Decision({"SPY": 1.0}, {"SPY": "above its average"}, False))
    assert (
        full.targets == {"SPY": pytest.approx(0.8), "QQQ": 0.2} and full.reasons["SPY"] == "signal"
    )
    half = _fill_up(own, Decision({"IEF": 0.5}, {}, False))
    assert half.targets["IEF"] == pytest.approx(0.25) and sum(half.targets.values()) <= 1.0
    everything = Decision({"QQQ": 1.0}, {}, True)
    assert _fill_up(everything, Decision({"SPY": 1.0}, {}, False)).targets == {"QQQ": 1.0}


def made_run(returns: list[float], weights: list[float], start: int = 0) -> Run:
    days = [FRIDAY + timedelta(days=start + i) for i in range(len(returns))]
    table = np.array(weights, dtype=float).reshape(-1, 1)
    return Run(days, np.array(returns), np.array(returns), table, ["X"], None)  # type: ignore[arg-type]


def test_edge_counts_what_the_idle_part_would_have_earned() -> None:
    base = made_run([0.01, 0.02, -0.01], [1, 1, 1])
    never = core.edge(made_run([0.0, 0.0, 0.0], [0, 0, 0]), base)
    assert (never.yearly, never.t) == (0.0, 0.0), "a strategy that waits is as good as the core"
    # Half invested from day two: it gives up half the core's return and brings its own.
    half = core.edge(made_run([0.0, 0.015, 0.0], [0.5, 0.5, 0.5]), base)
    assert half.yearly == pytest.approx(252 * (0.0 + 0.005 + 0.005) / 3)
    coins = core.edge(made_run([0.0, 0.0, 0.0], [0, 0, 0]), base, idle_works=False)
    assert coins.yearly == pytest.approx(-252 * 0.02 / 3)


def test_only_days_both_know_are_compared() -> None:
    base = made_run([0.01] * 10, [1] * 10, start=5)
    assert core.edge(made_run([0.0] * 20, [0] * 20), base).days == 10


def test_a_long_and_steady_edge_is_needed() -> None:
    rng = np.random.default_rng(1)
    base = made_run(rng.normal(0, 0.01, 1000).tolist(), [1] * 1000)
    good = made_run((base.returns + rng.normal(0.001, 0.005, 1000)).tolist(), [1] * 1000)
    assert core.edge(good, base).enough
    assert not core.edge(made_run(base.returns.tolist(), [1] * 1000), base).enough
    short = made_run(good.returns[:400].tolist(), [1] * 400)
    assert core.edge(short, base).t > 2 and not core.edge(short, base).enough


@pytest.mark.parametrize(
    ("gains", "firm"),
    [
        ((0.001, 0.001, 0.001, 0.001), True),
        ((-0.0002, -0.0002, 0.002, 0.002), False),  # one good half
        ((0.002, 0.002, -0.0002, -0.0002), False),  # the other
        ((0.002, 0.002, 0.002, -0.0004), False),  # it has stopped working
    ],
)
def test_an_edge_must_last_into_the_latest_years(gains: tuple[float, ...], firm: bool) -> None:
    """Eight thousand days in four parts. The latest five years lie inside the last part."""
    rng = np.random.default_rng(2)
    base = made_run(rng.normal(0, 0.01, 8000).tolist(), [1] * 8000)
    extra = np.repeat(gains, 2000) + rng.normal(0, 0.002, 8000)
    seen = core.edge(made_run((base.returns + extra).tolist(), [1] * 8000), base)
    assert seen.t > core.MIN_T and seen.lasting is firm and seen.enough is firm


def test_the_reason_says_that_an_edge_did_not_last(
    pot: Pot, monkeypatch: pytest.MonkeyPatch
) -> None:
    m = pot.keeper.get(pot.open(idle_money="core"))
    faded = core.Edge(yearly=0.03, t=3.0, days=4000, lasting=False)
    monkeypatch.setattr(core, "edge", lambda *a, **k: faded)
    assert "did not last" in pot.keeper._short_of_core(m, HOLD)


def test_a_strategy_must_beat_the_core_to_get_money(tmp_path: Path) -> None:
    held = StrategySpec.model_validate(
        HOLD.model_dump(mode="json") | {"name": "Holds QQQ", "universe": ["QQQ"]}
    )
    said = {}
    for name, slope in (("worse", 0.0001), ("better", 0.002)):
        pot = Pot(tmp_path / name)
        pot.world.fetch = moving({"SPY": 0.0005, "QQQ": slope})
        m = pot.keeper.get(pot.open(idle_money="core"))
        said[name] = pot.keeper._short_of_core(m, held)
        before = m.model_copy(update={"idle_money": "cash"})
        assert pot.keeper._short_of_core(before, held) == "", "older spaces keep the old bar"
    assert "would have cost the core holding" in said["worse"] and said["better"] == ""


def test_with_stocks_as_the_default_a_strategy_must_beat_holding_them(tmp_path: Path) -> None:
    """In a fall the old rule sits in bonds. Holding stocks is the lower bar there."""
    pot = Pot(tmp_path)
    pot.world.fetch = moving({"SPY": -0.0010, "QQQ": -0.0005, "IEF": 0.0001})
    held = StrategySpec.model_validate(
        HOLD.model_dump(mode="json") | {"name": "Holds QQQ", "universe": ["QQQ"]}
    )
    m = pot.keeper.get(pot.open(idle_money="stocks"))
    assert pot.keeper._short_of_core(m, held) == ""
    old = m.model_copy(update={"idle_money": "core"})
    assert "would have cost" in pot.keeper._short_of_core(old, held)


def test_a_coin_strategy_gets_the_core_too_unless_the_space_is_coins_only(pot: Pot) -> None:
    pot.world.price["BTC/USD"] = 100.0
    never = {"indicator": "sma", "window": 180, "multiplier": 2.0}
    entry = [{"left": {"indicator": "price"}, "op": "above", "right": never}]
    coins = StrategySpec.model_validate(
        {
            "name": "Waits for coins",
            "universe": ["BTC/USD"],
            "benchmark": "BTC/USD",
            "signal": {"kind": "rules", "entry": entry},
        }
    )
    report = pot.world.desk.lab.evaluate(coins)
    mixed = idle(pot, markets=["crypto", "us_index"])
    pot.fund(mixed, report)
    m = settle(pot, mixed)
    child = pot.world.desk.get(m.strategies[0].space_id)
    assert child.idle is not None and set(child.holdings) == {"SPY"}

    only = idle(pot, markets=["crypto"])
    pot.fund(only, report)
    m = settle(pot, only)
    child = pot.world.desk.get(m.strategies[0].space_id)
    assert child.idle is None and child.holdings == {} and child.cash == child.capital


# A strategy's loss limit counts its own trades, not the stocks that hold its unused money.


def half_in_qqq() -> StrategySpec:
    body = HOLD.model_dump(mode="json")
    return StrategySpec.model_validate(
        body | {"name": "Half in QQQ", "universe": ["QQQ"], "sizing": {"max_gross": 0.5}}
    )


def busy_half(pot: Pot) -> tuple[str, str]:
    """An AI space with one strategy: half in QQQ, and SPY with the other half."""
    pot.world.price["QQQ"] = 100.0
    mid = idle(pot, idle_money="stocks")
    pot.fund(mid, pot.world.desk.lab.evaluate(half_in_qqq()))
    pot.world.tick(pot.world.now + timedelta(days=1))  # so the day starts at these prices
    sid = settle(pot, mid).strategies[0].space_id
    assert set(pot.world.desk.get(sid).holdings) == {"SPY", "QQQ"}
    return mid, sid


def real_fall(pot: Pot, **prices: float) -> None:
    """A fall in steps too small to look like a split."""
    start = {s: pot.world.price[s] for s in prices}
    for k in range(1, 9):
        pot.world.tick(**{s: start[s] + (p - start[s]) * k / 8 for s, p in prices.items()})


def test_a_market_fall_in_its_unused_money_does_not_stop_a_strategy(pot: Pot) -> None:
    _, sid = busy_half(pot)
    real_fall(pot, SPY=45.0)
    space = pot.world.desk.get(sid)
    assert space.value() < 0.75 * space.capital, "the old limit would have sold everything"
    assert space.status == "running" and set(space.holdings) == {"SPY", "QQQ"}


def test_its_own_loss_stops_it_even_when_the_market_hides_it(pot: Pot) -> None:
    _, sid = busy_half(pot)
    for day in range(1, 8):  # 5% of the space each day: under the daily limit
        pot.world.now += timedelta(days=1)
        real_fall(pot, QQQ=100.0 - 9 * day, SPY=100.0 + 10 * day)
        space = pot.world.desk.get(sid)
        if space.status == "halted":
            break
    assert space.status == "halted" and space.value() > 0.9 * space.capital
    assert "Its own trades are down" in space.status_reason
    assert space.post_mortem and "The strategy was wrong" in " ".join(space.post_mortem["findings"])


def test_its_own_loss_in_one_day_stops_it(pot: Pot) -> None:
    _, sid = busy_half(pot)
    real_fall(pot, QQQ=80.0)  # 10% of the space, and the limit is 8%
    space = pot.world.desk.get(sid)
    assert space.status == "halted" and "today" in space.status_reason


def test_splits_and_dividends_are_not_losses_of_its_own(pot: Pot) -> None:
    _, sid = busy_half(pot)
    at = pot.world.now + timedelta(minutes=2)
    pot.world.actions = [CorporateAction("QQQ", at, "split", 2.0)]
    pot.world.tick(at + timedelta(hours=2), QQQ=50.0)
    space = pot.world.desk.get(sid)
    assert space.status == "running" and space.own_value() == pytest.approx(1.0, abs=0.01)
    later = pot.world.now + timedelta(minutes=2)
    pot.world.actions.append(CorporateAction("QQQ", later, "dividend", 10.0))
    pot.world.tick(later + timedelta(hours=2), QQQ=40.0)
    assert pot.world.desk.get(sid).own_value() == pytest.approx(1.0, abs=0.01)


def test_its_own_loss_survives_a_pause_and_a_restart_of_the_app(pot: Pot) -> None:
    _, sid = busy_half(pot)
    real_fall(pot, QQQ=90.0)
    lost = pot.world.desk.get(sid).own_value()
    assert lost == pytest.approx(0.95, abs=0.01)
    pot.reboot()
    assert pot.world.desk.get(sid).own_value() == pytest.approx(lost)
    pot.world.desk.pause(sid)
    pot.world.desk.liquidate(sid, "Test")
    assert pot.world.desk.get(sid).own_value() == pytest.approx(lost), "selling does not undo it"


def test_a_space_saved_before_this_is_not_stopped_on_its_first_tick(pot: Pot) -> None:
    _, sid = busy_half(pot)
    space = pot.world.desk._own(sid)
    space.own_growth, space.own_marks = 0.88, {}
    space.own_peak, space.own_day_start = 1.0, 0.0  # what an older file loads as
    pot.world.tick()
    assert pot.world.desk.get(sid).status == "running"


def test_days_spent_paused_are_counted_once(pot: Pot) -> None:
    """The quote falls to 90, but the closes in the history stay near 100."""
    _, sid = busy_half(pot)
    real_fall(pot, QQQ=90.0)
    pot.world.desk.pause(sid)
    pot.world.desk.resume(sid)
    pot.world.tick(QQQ=100.0)
    assert pot.world.desk.get(sid).own_value() == pytest.approx(1.0, abs=0.01)
