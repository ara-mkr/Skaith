"""Paper desk: honest fills, working breakers, and state that survives restarts."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from helix.audit.log import AuditLog
from helix.backtest.engine import prepare_panel, view_at
from helix.data.history import DataUnavailableError, HistoryStore, Quote, RawHistory
from helix.research.catalog import CATALOG
from helix.research.evidence import EvidenceLab, make_config
from helix.research.spec import StrategySpec
from helix.research.strategy import SpecStrategy
from helix.risk.kill_switch import KillSwitch
from helix.risk.limits import RiskLimits
from helix.spaces import DESK_LIMITS, CreateSpace, PaperDesk, SpaceLimits
from tests.test_evidence import noise_fetcher

HOLD = StrategySpec.model_validate(
    {
        "name": "Always long",
        "universe": ["SPY"],
        "benchmark": "SPY",
        "signal": {"kind": "allocation"},
    }
)
SATURDAY = datetime(2026, 3, 7, 15, 0, tzinfo=UTC)
MONDAY = datetime(2026, 3, 9, 14, 0, tzinfo=UTC)  # 10:00 in New York


class World:
    """A controllable clock, quote feed and price history."""

    def __init__(self, path: Path, limits: RiskLimits = DESK_LIMITS) -> None:
        self.path, self.now, self.limits = path, SATURDAY, limits
        self.price: dict[str, float] = {}
        self.quoted_at: datetime | None = None
        self.alerts: list[str] = []
        self.audit = AuditLog(path)
        self.kill = KillSwitch(path, audit_log=self.audit)
        self.fetch: Callable[[str], RawHistory] = noise_fetcher()
        self.desk = self.boot()

    def boot(self) -> PaperDesk:
        history = HistoryStore(self.path, fetcher=lambda s: self.fetch(s), clock=lambda: self.now)

        def quote(symbol: str) -> Quote:
            if symbol not in self.price:
                raise DataUnavailableError("no price")
            return Quote(symbol, self.price[symbol], self.quoted_at or self.now, "test")

        class Alerts:
            send = staticmethod(self.alerts.append)

        return PaperDesk(
            self.path,
            history=history,
            lab=EvidenceLab(self.path, history),
            audit=self.audit,
            kill_switch=self.kill,
            limits=lambda: self.limits,
            alerts=lambda: Alerts(),  # type: ignore[arg-type,return-value]
            quote=quote,
            clock=lambda: self.now,
        )

    def tick(self, when: datetime | None = None, **prices: float) -> None:
        self.now = when or self.now + timedelta(minutes=1)
        self.price.update(prices)
        self.desk.tick()


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_orders_wait_for_the_open_and_pay_costs(world: World) -> None:
    sid = world.desk.create(CreateSpace(name="One", capital=10_000), HOLD).id
    world.price["SPY"], world.quoted_at = 100.0, SATURDAY - timedelta(hours=18)
    world.tick(SATURDAY)
    world.tick()
    space = world.desk.get(sid)
    assert space.fills == [] and len(space.orders) == 1
    assert "open" in space.orders[0].note

    # A market holiday: the clock says open, but the quote predates the decision.
    world.tick(MONDAY)
    assert world.desk.get(sid).fills == []

    world.quoted_at = None
    world.tick(MONDAY + timedelta(minutes=1), SPY=102.0)
    space = world.desk.get(sid)
    fill = space.fills[0]
    assert fill.price == 102.0 and fill.cost > 0
    assert fill.filled_at > fill.decided_at
    assert space.cash == pytest.approx(10_000 - fill.quantity * 102 - fill.cost)
    assert -0.01 <= space.cash < 50 and space.value() == pytest.approx(10_000 - fill.cost)


def run_until_invested(world: World, spec: StrategySpec = HOLD, **kw: Any) -> str:
    sid = world.desk.create(CreateSpace(name="One", capital=10_000, **kw), spec).id
    world.tick(MONDAY, SPY=100.0)
    world.tick()
    assert world.desk.get(sid).holdings
    return sid


def test_loss_limit_sells_everything_stops_and_explains(world: World) -> None:
    sid = run_until_invested(world, limits=SpaceLimits(max_drawdown=0.1, max_daily_loss=0.5))
    world.tick(SPY=88.0)
    space = world.desk.get(sid)
    assert space.status == "halted" and "peak" in space.status_reason
    world.tick()
    space = world.desk.get(sid)
    assert space.holdings == {} and space.fills[-1].side == "sell"
    assert space.fills[-1].realized_pnl is not None and space.fills[-1].realized_pnl < 0
    assert space.post_mortem and any("SPY lost" in f for f in space.post_mortem["findings"])
    assert len(world.alerts) == 1
    world.tick(MONDAY + timedelta(days=1), SPY=95.0)
    assert world.desk.get(sid).holdings == {}, "a stopped space must stay stopped"


def test_state_survives_a_restart_without_duplicate_orders(world: World) -> None:
    sid = run_until_invested(world)
    before = world.desk.get(sid)
    world.desk = world.boot()
    world.tick()
    after = world.desk.get(sid)
    assert len(after.fills) == len(before.fills) == 1
    assert after.holdings == before.holdings and after.cash == before.cash


def test_kill_switch_blocks_buys_but_flatten_still_sells(world: World) -> None:
    sid = run_until_invested(world)
    other = world.desk.create(CreateSpace(name="Two", capital=5_000), HOLD).id
    world.kill.trigger("test")
    world.tick()
    world.tick()
    assert world.desk.get(other).fills == []
    assert world.desk.get(sid).holdings, "halting must not silently sell"
    world.desk.liquidate_all()
    world.tick()
    assert world.desk.get(sid).holdings == {}


def test_desk_drawdown_trips_the_kill_switch_without_new_orders(world: World) -> None:
    run_until_invested(world, limits=SpaceLimits(max_drawdown=0.9, max_daily_loss=0.9))
    world.tick(SPY=70.0)
    assert world.kill.is_halted() and "Desk down" in world.kill.state().reason


def test_funding_and_closing_spaces_is_not_profit_or_loss(world: World) -> None:
    sid = run_until_invested(world)
    world.desk.create(CreateSpace(name="Big", capital=1_000_000), HOLD)
    equity, day_start, peak = world.desk._desk_marks()
    assert equity == pytest.approx(day_start, rel=1e-3) and equity == pytest.approx(peak, rel=1e-3)
    big = next(s.id for s in world.desk.list_spaces() if s.id != sid)
    world.desk.pause(big)
    world.desk.delete(big)
    equity, day_start, peak = world.desk._desk_marks()
    assert equity == pytest.approx(peak, rel=1e-3) and world.kill.is_halted() is False


def test_oversized_order_is_refused_by_the_risk_engine(tmp_path: Path) -> None:
    world = World(tmp_path, DESK_LIMITS.model_copy(update={"max_order_notional": 500.0}))
    sid = world.desk.create(CreateSpace(name="One", capital=10_000), HOLD).id
    world.tick(MONDAY, SPY=100.0)
    world.tick()
    space = world.desk.get(sid)
    assert space.fills == [] and space.orders == []
    assert any("larger than the desk allows" in e.text for e in space.events)


def test_missed_sessions_are_reported_and_not_backdated(world: World) -> None:
    sid = run_until_invested(world)
    world.fetch = _extended(5)
    world.tick(MONDAY + timedelta(days=5))
    space = world.desk.get(sid)
    assert any("app was off" in e.text for e in space.events)
    assert all(f.filled_at >= MONDAY for f in space.fills)


def _extended(days: int) -> Callable[[str], RawHistory]:
    base = noise_fetcher()

    def fetch(symbol: str) -> RawHistory:
        raw = base(symbol)
        extra = [raw.timestamps[-1] + 86_400 * (i + 1) for i in range(days)]
        last = raw.closes[-1]
        return RawHistory(
            timestamps=[*raw.timestamps, *extra],
            opens=[*raw.opens, *[last] * days],
            highs=[*raw.highs, *[last] * days],
            lows=[*raw.lows, *[last] * days],
            closes=[*raw.closes, *[last] * days],
            volumes=[*raw.volumes, *[1e7] * days],
            adj_closes=[*raw.adj_closes, *[last] * days],
            source="test",
        )

    return fetch


@pytest.mark.parametrize("strategy_id", ["rsi2_pullback", "breakout_55", "crypto_trend"])
def test_day_by_day_decisions_match_one_uninterrupted_run(tmp_path: Path, strategy_id: str) -> None:
    """The desk reloads its state from disk each day; that must not change a single decision."""
    world, spec = World(tmp_path), CATALOG[strategy_id]
    start = SATURDAY - timedelta(days=60)
    world.now = start
    sid = world.desk.create(CreateSpace(name="Live", capital=100_000), spec).id
    seen: dict[datetime, dict[str, float]] = {}
    for day in range(60):
        world.desk = world.boot()
        world.tick(start + timedelta(days=day, hours=9))
        space = world.desk.get(sid)
        assert space.last_bar is not None
        seen[space.last_bar] = space.strategy_state["targets"]

    panel = prepare_panel(world.desk.history.panel(spec.symbols())[0], make_config(spec))
    strategy, first = SpecStrategy(spec), min(seen)
    for i, at in enumerate(panel.timestamps):
        if first <= at <= max(seen):
            decision = strategy.decide(*view_at(panel, i), force_review=at == first)
            if at in seen:
                assert seen[at] == decision.targets, at
    assert any(seen.values()), "nothing was ever held, so nothing was compared"


def test_pause_resume_liquidate_and_remove(world: World) -> None:
    sid = run_until_invested(world)
    assert world.desk.pause(sid).status == "paused"
    assert world.desk.get(sid).holdings
    assert world.desk.resume(sid).status == "running"
    with pytest.raises(ValueError, match="Pause"):
        world.desk.delete(sid)
    world.desk.liquidate(sid)
    world.tick()
    assert world.desk.get(sid).holdings == {}
    world.desk.delete(sid)
    assert world.desk.list_spaces() == []
    assert (world.path / "spaces" / f"closed-{sid}.json").exists()


def test_summary_adds_up(world: World) -> None:
    run_until_invested(world)
    world.tick(SPY=110.0)
    total = world.desk.summary()
    assert total["equity"] == pytest.approx(total["capital"] + total["total_pnl"])
    assert total["total_pnl"] > 900 and total["day_pnl"] == pytest.approx(total["total_pnl"])
    assert total["allocations"][0]["symbol"] == "SPY"
    assert total["curve"][-1]["equity"] >= total["curve"][0]["equity"]
