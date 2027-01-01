"""Paper desk: honest fills, working breakers, and state that survives restarts."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from helix.audit.log import AuditLog
from helix.backtest.engine import prepare_panel, view_at
from helix.data.history import (
    CorporateAction,
    DataUnavailableError,
    HistoryStore,
    Quote,
    RawHistory,
)
from helix.execution.live_gate import LiveTradingLockedError
from helix.notify import NotificationCenter, NotifyPreferences
from helix.research.catalog import CATALOG
from helix.research.evidence import EvidenceLab, make_config
from helix.research.spec import StrategySpec
from helix.research.strategy import SpecStrategy
from helix.risk.kill_switch import KillSwitch
from helix.risk.limits import RiskLimits
from helix.spaces import DESK_LIMITS, CreateSpace, PaperDesk, SpaceLimits
from helix.spaces.live import LiveReadiness, assess, open_live_space
from helix.spaces.review import LossReviewer, argues_for_more_risk
from helix.spaces.venue import AccountState, AlpacaVenue, OrderState, VenueError
from tests.test_copilot_and_search import ScriptedModel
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


class FakeBroker:
    """In-memory broker. Fills orders on the first status check after they are accepted."""

    is_live = False

    def __init__(self, world: World) -> None:
        self.world, self.offline, self.lose_reply = world, False, False
        self.orders: dict[str, OrderState] = {}
        self.sent: list[tuple[str, str, str, float]] = []
        self.book: dict[str, float] = {}

    def submit(self, *, client_id: str, symbol: str, side: str, quantity: float) -> OrderState:
        assert client_id not in self.orders, "the same order was sent twice"
        self.sent.append((client_id, symbol, side, quantity))
        self.orders[client_id] = OrderState(client_id, "working", 0.0, 0.0)
        if self.lose_reply:
            self.lose_reply = False
            raise VenueError("The broker could not be reached")
        return self.orders[client_id]

    def lookup(self, client_id: str) -> OrderState | None:
        if self.offline:
            raise VenueError("The broker could not be reached")
        state = self.orders.get(client_id)
        if state is None or state.status == "filled":
            return state
        _, symbol, side, quantity = next(o for o in self.sent if o[0] == client_id)
        price = self.world.price[symbol] * (1.001 if side == "buy" else 0.999)
        self.book[symbol] = self.book.get(symbol, 0.0) + quantity * (1 if side == "buy" else -1)
        self.orders[client_id] = OrderState(client_id, "filled", quantity, price, "filled")
        return self.orders[client_id]

    def cancel(self, external_id: str) -> None:
        raise AssertionError("not used")

    def positions(self) -> dict[str, float]:
        return dict(self.book)

    def account(self) -> AccountState:
        return AccountState(equity=50_000.0, cash=50_000.0, blocked=False)


class World:
    """A controllable clock, quote feed and price history."""

    def __init__(self, path: Path, limits: RiskLimits = DESK_LIMITS) -> None:
        self.path, self.now, self.limits = path, SATURDAY, limits
        self.price: dict[str, float] = {}
        self.quoted_at: datetime | None = None
        self.notices = NotificationCenter(path, clock=lambda: self.now)
        self.broker, self.live_on = FakeBroker(self), True
        self.audit = AuditLog(path)
        self.kill = KillSwitch(path, audit_log=self.audit)
        self.fetch: Callable[[str], RawHistory] = noise_fetcher()
        self.actions: list[CorporateAction] = []
        self.desk = self.boot()

    def boot(self) -> PaperDesk:
        history = HistoryStore(self.path, fetcher=lambda s: self.fetch(s), clock=lambda: self.now)

        def quote(symbol: str) -> Quote:
            if symbol not in self.price:
                raise DataUnavailableError("no price")
            return Quote(symbol, self.price[symbol], self.quoted_at or self.now, "test")

        return PaperDesk(
            self.path,
            history=history,
            lab=EvidenceLab(self.path, history),
            audit=self.audit,
            kill_switch=self.kill,
            limits=lambda: self.limits,
            notices=self.notices,
            venues=lambda where: self.broker,
            live_allowed=lambda: self.live_on,
            quote=quote,
            actions=lambda symbol: [a for a in self.actions if a.symbol == symbol],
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
    assert [n.kind for n in world.notices.list_notices()].count("halt") == 1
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
    world.tick(SPY=80.0)  # in steps: one fall to 70 could be a 3-for-2 split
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


def _ending_at(price: float) -> Callable[[str], RawHistory]:
    """The usual made-up history, scaled so its last close is exactly `price`."""
    plain = noise_fetcher()

    def fetch(symbol: str) -> RawHistory:
        raw = plain(symbol)
        last = raw.closes[-1]
        assert last
        columns = ("opens", "highs", "lows", "closes", "adj_closes")
        scaled = {
            c: [None if v is None else v / last * price for v in getattr(raw, c)] for c in columns
        }
        return replace(raw, **scaled)

    return fetch


@pytest.mark.parametrize("price", [39.28, 100.0, 176.99, 217.05])
def test_a_buy_of_exactly_the_largest_order_is_not_refused_by_rounding(
    world: World, price: float
) -> None:
    most = DESK_LIMITS.max_order_notional
    world.fetch = _ending_at(price)  # a first buy is sized on the last close
    sid = world.desk.create(CreateSpace(name="Full", capital=most), HOLD, mission_id="ms-1").id
    world.tick(MONDAY, SPY=price)
    world.tick(SPY=price)
    space = world.desk.get(sid)
    assert len(space.fills) == 1, [e.text for e in space.events]
    assert space.fills[0].quantity * price == pytest.approx(most, rel=1e-3)


def test_missed_sessions_are_reported_and_not_backdated(world: World) -> None:
    sid = run_until_invested(world)
    world.fetch = _extended(5)
    world.tick(MONDAY + timedelta(days=5))
    space = world.desk.get(sid)
    assert any("Skaith was closed for" in e.text for e in space.events)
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


def kinds(world: World) -> list[str]:
    return [n.kind for n in reversed(world.notices.list_notices())]


def test_user_hears_about_gains_losses_and_nothing_in_between(world: World) -> None:
    run_until_invested(world, limits=SpaceLimits(max_drawdown=0.5, max_daily_loss=0.5))
    world.tick(SPY=101.0)
    assert kinds(world) == [], "a 1% move is below the 2% step"
    world.tick(SPY=103.0)
    world.tick(SPY=103.2)
    world.tick(SPY=98.0)
    assert kinds(world) == ["gain", "loss"]
    gain = world.notices.list_notices()[1]
    assert "up $" in gain.title and "Now worth $10,2" in gain.body


def test_muted_kinds_stay_silent_but_halts_never_do(world: World, tmp_path: Path) -> None:
    quiet = NotifyPreferences(moves=False, trades=False, daily=False)
    center = NotificationCenter(tmp_path / "n", preferences=lambda: quiet)
    assert center.send("gain", "x") is None and center.send("trade", "x") is None
    assert center.send("halt", "x") is not None
    assert NotificationCenter(tmp_path / "n").unread() == 1


def broker_space(world: World) -> str:
    body = CreateSpace(name="B", capital=10_000, venue="broker_paper")
    sid = world.desk.create(body, HOLD).id
    world.tick(MONDAY, SPY=100.0)
    world.tick()
    return sid


def test_broker_orders_use_the_real_fill_price_and_reconcile(world: World) -> None:
    sid = broker_space(world)
    assert world.desk.get(sid).orders[0].note == "Working at the broker"
    world.tick()
    space = world.desk.get(sid)
    assert space.fills[0].price == pytest.approx(100.1) and space.fills[0].cost == 0
    assert world.broker.book["SPY"] == pytest.approx(space.holdings["SPY"].quantity)
    assert world.kill.is_halted() is False


def test_lost_reply_and_crash_never_send_an_order_twice(world: World) -> None:
    world.broker.lose_reply = True
    sid = broker_space(world)
    world.desk = world.boot()  # crash right after the broker accepted the order
    world.tick()
    world.tick()
    assert len(world.broker.sent) == 1, "the fake broker also asserts on duplicates"
    assert world.desk.get(sid).holdings["SPY"].quantity == pytest.approx(world.broker.sent[0][3])


def test_position_changed_outside_the_app_stops_trading(world: World) -> None:
    broker_space(world)
    world.tick()
    world.broker.book["SPY"] = 1.0
    world.tick()
    assert world.kill.is_halted() and "do not match" in world.kill.state().reason


def test_broker_capital_cannot_exceed_free_cash_and_crypto_is_refused(world: World) -> None:
    with pytest.raises(ValueError, match="free"):
        world.desk.create(CreateSpace(name="B", capital=60_000, venue="broker_paper"), HOLD)
    with pytest.raises(ValueError, match="stock and ETF"):
        world.desk.create(
            CreateSpace(name="B", capital=100, venue="broker_paper"), CATALOG["crypto_trend"]
        )


def test_switching_live_mode_off_blocks_buys_but_not_exits(world: World) -> None:
    space = world.desk.create(CreateSpace(name="L", capital=5_000), HOLD, venue="broker_live")
    world.tick(MONDAY, SPY=100.0)
    world.live_on = False
    world.tick()
    assert world.broker.sent == []
    world.live_on = True
    world.tick()
    world.tick()
    assert world.desk.get(space.id).holdings
    world.live_on = False
    world.desk.liquidate(space.id)
    world.tick()
    world.tick()
    assert world.desk.get(space.id).holdings == {}


def halted_space(world: World, **kw: Any) -> str:
    limits = SpaceLimits(max_drawdown=0.1, max_daily_loss=0.5, **kw)
    sid = run_until_invested(world, limits=limits)
    world.tick(SPY=88.0)
    world.tick()
    return sid


def reviewer(world: World, model: Any = None) -> LossReviewer:
    return LossReviewer(
        world.path,
        desk=world.desk,
        lab=world.desk.lab,
        audit=world.audit,
        notices=world.notices,
        choose_provider=lambda: (model, "scripted") if model else None,
    )


def test_stopped_space_cannot_restart_before_its_review(world: World) -> None:
    sid = halted_space(world)
    with pytest.raises(ValueError, match="reviewed"):
        world.desk.resume(sid)
    out = reviewer(world).run(sid, lambda _f, _m: None)
    assert out["decision"] == "replace", "an untested strategy must not be waved through"
    review = world.desk.get(sid).review
    assert review and review["causes"] and review["lesson"]
    assert reviewer(world).lessons()[0]["lesson"] == review["lesson"]
    assert "review" in kinds(world)
    assert world.desk.resume(sid).status == "running"


def test_model_may_explain_a_loss_but_not_invent_figures_or_decide(world: World) -> None:
    sid = halted_space(world)
    honest = ScriptedModel(
        {"mistakes": ["Held through a falling market."], "lesson": "Add a market filter first."}
    )
    reviewer(world, honest).run(sid, lambda _f, _m: None)
    told = world.desk.get(sid).review
    assert told and told["lesson"] == "Add a market filter first." and told["decision"] == "replace"
    liar = ScriptedModel({"mistakes": ["It lost 73.4% overnight."], "lesson": "Never trade again."})
    reviewer(world, liar).run(sid, lambda _f, _m: None)
    caught = world.desk.get(sid).review
    assert caught and "invented" in caught["written_by"] and "73.4" not in str(caught["mistakes"])


@pytest.mark.parametrize(
    ("advice", "bad"),
    [
        # The first two are what a real local model wrote during a staged crash.
        ("Exits occurred before the stop limit (15%) was technically breached.", True),
        ("Trust the backtested drawdown tolerance over emotional early exits.", True),
        ("Widen the stop to 25% next time.", True),
        ("The drawdown limit was too tight for this strategy.", True),
        ("Hold fewer assets that fall together.", False),
        ("Add a market filter so it moves to cash when the index is falling.", False),
        ("Most of the loss came from VNQ; cap any single holding.", False),
    ],
)
def test_lessons_that_argue_for_more_risk_are_rejected(advice: str, bad: bool) -> None:
    assert argues_for_more_risk(advice) is bad


def test_cleared_space_restarts_after_cooling_off_but_real_money_never_does(world: World) -> None:
    for venue, expected in (("simulated", "running"), ("broker_live", "halted")):
        body = CreateSpace(name=venue, capital=1_000)
        sid = world.desk.create(body, HOLD, venue=venue).id  # type: ignore[arg-type]
        with world.desk._lock:
            space = world.desk._spaces[sid]
            space.status, space.halted_at = "halted", world.now
            space.review = {
                "status": "done",
                "headline": "ok",
                "decision": "restart",
                "restart_after": (world.now + timedelta(hours=20)).isoformat(),
            }
        world.tick(world.now + timedelta(hours=1))
        assert world.desk.get(sid).status == "halted"
        world.tick(world.now + timedelta(hours=30))
        assert world.desk.get(sid).status == expected


def test_real_money_needs_every_condition(world: World) -> None:
    sid = run_until_invested(world)
    space = world.desk.get(sid)

    def look(**kw: Any) -> LiveReadiness:
        base: dict[str, Any] = {
            "desk": world.desk,
            "lab": world.desk.lab,
            "helix_mode": "live",
            "passcode_set": True,
            "venue": lambda: world.broker,
        }
        return assess(space, **{**base, **kw})

    verdict = look()
    assert verdict.ready is False and verdict.max_capital == 5_000.0
    failed = {c.id for c in look(helix_mode="paper", passcode_set=False).checks if not c.passed}
    assert {"evidence", "mode", "passcode"} <= failed
    with pytest.raises(LiveTradingLockedError, match="Not ready"):
        open_live_space(space, 100, verdict.phrase, verdict, world.desk)
    ready = verdict.model_copy(update={"ready": True})
    with pytest.raises(LiveTradingLockedError, match="exactly"):
        open_live_space(space, 100, "yes", ready, world.desk)
    with pytest.raises(LiveTradingLockedError, match="most this space"):
        open_live_space(space, 5_001, ready.phrase, ready, world.desk)
    made = open_live_space(space, 500, ready.phrase, ready, world.desk)
    assert made.venue == "broker_live" and made.limits.auto_restart is False
    assert made.limits.max_drawdown <= 0.15


def test_live_endpoint_refuses_to_exist_without_the_gate() -> None:
    with pytest.raises(LiveTradingLockedError):
        AlpacaVenue("k", "s", live=True)


TUESDAY_OPEN = datetime(2026, 3, 10, 13, 30, tzinfo=UTC)


def test_a_split_is_not_a_loss(world: World) -> None:
    sid = world.desk.create(CreateSpace(name="One", capital=1000), HOLD).id
    world.tick(MONDAY, SPY=100.0)
    world.tick()
    before = world.desk.get(sid)
    world.actions = [CorporateAction("SPY", TUESDAY_OPEN, "split", 2.0)]
    for _ in range(3):  # applied once, however often the feed repeats it
        world.tick(max(world.now, TUESDAY_OPEN) + timedelta(minutes=1), SPY=50.0)
    after = world.desk.get(sid)
    assert after.status == "running"
    assert after.value() == pytest.approx(before.value())
    assert after.holdings["SPY"].quantity == pytest.approx(2 * before.holdings["SPY"].quantity)
    assert after.holdings["SPY"].average_price == pytest.approx(50.0)
    assert after.equity[-1].benchmark == pytest.approx(1000.0)
    assert after.strategy_state["holdings"]["SPY"]["entry_close"] == pytest.approx(
        before.strategy_state["holdings"]["SPY"]["entry_close"] / 2
    )
    assert any("split 2 for 1" in e.text for e in after.events)


def test_dividends_are_paid_once_and_only_to_holders(world: World) -> None:
    sid = world.desk.create(CreateSpace(name="One", capital=1000), HOLD).id
    world.actions = [CorporateAction("SPY", MONDAY - timedelta(days=3), "dividend", 9.0)]
    world.tick(MONDAY, SPY=100.0)
    world.tick()
    before = world.desk.get(sid)
    world.actions.append(CorporateAction("SPY", TUESDAY_OPEN, "dividend", 1.5))
    for _ in range(3):
        world.tick(max(world.now, TUESDAY_OPEN) + timedelta(minutes=1), SPY=98.5)
    after = world.desk.get(sid)
    owed = 1.5 * before.holdings["SPY"].quantity
    assert after.cash == pytest.approx(before.cash + owed)
    # The benchmark is paid too, or every strategy would look better than it is.
    assert after.equity[-1].benchmark == pytest.approx(1000.0, rel=1e-4)


def test_a_waiting_order_is_resized_by_a_split(world: World) -> None:
    sid = world.desk.create(CreateSpace(name="One", capital=1000), HOLD).id
    world.tick(MONDAY + timedelta(hours=8), SPY=100.0)  # decides after the close
    planned = world.desk.get(sid).orders[0].quantity
    world.actions = [CorporateAction("SPY", TUESDAY_OPEN, "split", 2.0)]
    world.tick(TUESDAY_OPEN + timedelta(minutes=1), SPY=50.0)
    space = world.desk.get(sid)
    assert space.fills[0].quantity == pytest.approx(2 * planned, rel=1e-3)


def test_an_unreachable_feed_of_splits_does_not_stop_trading(world: World) -> None:
    def broken(symbol: str) -> list[CorporateAction]:
        raise DataUnavailableError("offline")

    world.desk._actions = broken
    sid = world.desk.create(CreateSpace(name="One", capital=1000), HOLD).id
    world.tick(MONDAY, SPY=100.0)
    world.tick()
    assert world.desk.get(sid).holdings


def test_an_order_placed_after_a_split_is_left_alone(world: World) -> None:
    xlk = HOLD.model_copy(update={"universe": ["XLK"]})
    sid = world.desk.create(CreateSpace(name="One", capital=1000), xlk).id
    world.desk._spaces[sid].created_at = MONDAY - timedelta(days=1)
    world.actions = [CorporateAction("XLK", MONDAY - timedelta(minutes=30), "split", 2.0)]
    world.tick(MONDAY + timedelta(hours=8), SPY=100.0)  # decides after the close
    before = world.desk.get(sid)
    entry = before.strategy_state["holdings"]["XLK"]["entry_close"]
    world.price["XLK"] = before.orders[0].decision_price
    world.tick(TUESDAY_OPEN + timedelta(minutes=1))
    after = world.desk.get(sid)
    assert after.fills[0].quantity == pytest.approx(before.orders[0].quantity, rel=1e-3)
    assert after.strategy_state["holdings"]["XLK"]["entry_close"] == entry


def test_a_late_split_list_does_not_halt_the_space(world: World) -> None:
    sid = world.desk.create(CreateSpace(name="One", capital=1000), HOLD).id
    world.tick(MONDAY, SPY=100.0)
    world.tick()
    worth = world.desk.get(sid).value()
    world.tick(TUESDAY_OPEN + timedelta(minutes=1), SPY=50.0)
    waiting = world.desk.get(sid)
    assert (waiting.status, waiting.value()) == ("running", worth)
    assert any("none is listed" in e.text for e in waiting.events)
    world.actions = [CorporateAction("SPY", TUESDAY_OPEN, "split", 2.0)]
    world.tick(TUESDAY_OPEN + timedelta(minutes=6), SPY=50.0)
    after = world.desk.get(sid)
    assert after.status == "running" and after.value() == pytest.approx(worth)
    assert after.puzzles == {}


def test_a_real_crash_is_acted_on_after_the_wait(world: World) -> None:
    sid = world.desk.create(CreateSpace(name="One", capital=1000), HOLD).id
    world.tick(MONDAY, SPY=100.0)
    world.tick()
    for minutes in (1, 15, 30):
        world.tick(TUESDAY_OPEN + timedelta(minutes=minutes), SPY=50.0)
        assert world.desk.get(sid).status == "running"
    world.tick(TUESDAY_OPEN + timedelta(minutes=31), SPY=50.0)
    world.tick()  # and the sale fills on the next price
    after = world.desk.get(sid)
    assert after.status == "halted" and not after.holdings
    assert any("no split was found" in e.text for e in after.events)


def test_a_split_and_a_dividend_on_one_day_both_count(world: World) -> None:
    sid = world.desk.create(CreateSpace(name="One", capital=1000), HOLD).id
    world.tick(MONDAY, SPY=100.0)
    world.tick()
    before = world.desk.get(sid)
    world.actions = [
        CorporateAction("SPY", TUESDAY_OPEN, "dividend", 1.0),
        CorporateAction("SPY", TUESDAY_OPEN, "split", 2.0),
    ]
    world.tick(TUESDAY_OPEN + timedelta(minutes=6), SPY=49.0)
    after = world.desk.get(sid)
    assert after.holdings["SPY"].quantity == pytest.approx(2 * before.holdings["SPY"].quantity)
    assert after.value() == pytest.approx(before.value())
    assert after.equity[-1].benchmark == pytest.approx(1000.0)


@pytest.mark.parametrize(
    ("price", "waits"),
    [(72.0, False), (79.0, False), (58.0, False), (66.0, True), (49.0, True), (10.2, True),
     (150.0, True), (130.0, False)],
)  # fmt: skip
def test_only_a_move_that_looks_like_a_split_waits(world: World, price: float, waits: bool) -> None:
    sid = world.desk.create(CreateSpace(name="One", capital=1000), HOLD).id
    world.tick(MONDAY, SPY=100.0)
    world.tick()
    world.tick(TUESDAY_OPEN + timedelta(minutes=1), SPY=price)
    space = world.desk.get(sid)
    assert bool(space.puzzles) is waits
    assert (space.status == "halted") is (price < 100 and not waits)


def test_a_sale_you_ask_for_waits_only_with_simulated_money(world: World) -> None:
    paper = world.desk.create(CreateSpace(name="Paper", capital=1000), HOLD).id
    broker = world.desk.create(CreateSpace(name="Broker", capital=1000), HOLD, venue="broker_paper")
    world.tick(MONDAY, SPY=100.0)
    world.tick()
    world.tick()
    world.tick(TUESDAY_OPEN + timedelta(minutes=1), SPY=50.0)
    for sid in (paper, broker.id):
        assert world.desk.get(sid).puzzles
        world.desk.liquidate(sid)
    world.tick()
    world.tick()
    assert world.desk.get(paper).orders[0].note == "Checking for a split"
    assert world.desk.get(broker.id).holdings == {}
    world.tick(world.now + timedelta(minutes=30))
    assert world.desk.get(paper).holdings == {}


def test_buying_back_uses_todays_price_and_not_the_last_sale(world: World) -> None:
    half = HOLD.model_copy(
        update={"universe": ["XLK"], "sizing": HOLD.sizing.model_copy(update={"max_weight": 0.5})}
    )
    sid = world.desk.create(CreateSpace(name="One", capital=1000), half).id
    world.desk._spaces[sid].prices["XLK"] = 20.0  # what it fetched when it was last sold
    world.tick(MONDAY, SPY=100.0)
    order = world.desk.get(sid).orders[0]
    bars, _ = world.desk.history.get("XLK")
    close = float(bars["close"][-1])
    assert order.decision_price == close
    assert order.quantity * close == pytest.approx(500.0)


def test_a_space_can_be_renamed(world: World) -> None:
    sid = world.desk.create(CreateSpace(name="One", capital=10_000), HOLD).id
    assert world.desk.rename(sid, "Two").name == "Two"
    assert world.boot().get(sid).name == "Two"  # kept across a restart
    world.desk.rename(sid, "Two")
    assert sum("Renamed" in e.text for e in world.desk.get(sid).events) == 1


def test_system_notices_leave_amounts_out_only_when_asked(tmp_path: Path) -> None:
    wants = NotifyPreferences()
    center = NotificationCenter(tmp_path, preferences=lambda: wants)
    notice = center.send(
        "gain", "Core is up $1,204.50", "Now worth $11,204.50. Since: +$9 (+3.1%)."
    )
    assert notice is not None
    assert center.on_screen(notice) == (notice.title, notice.body)
    wants = NotifyPreferences(hide_amounts=True)
    assert center.on_screen(notice) == (
        "Core is up $••••",
        "Now worth $••••. Since: $•••• (+3.1%).",
    )
    # With the price of a share beside it, a quantity gives the money away.
    fill = center.send("review", "Bought 12.5 SPY at $500.10", "Core: 12.5 at $500.10. Rebalance.")
    assert fill is not None
    assert center.on_screen(fill) == ("Bought •••• SPY at $••••", "Core: •••• at $••••. Rebalance.")
    assert center.list_notices()[0].title == fill.title  # the record itself keeps everything
