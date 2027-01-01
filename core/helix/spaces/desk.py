"""The desk: runs strategies forward in time on real prices, inside hard limits."""

from __future__ import annotations

import json
import logging
import math
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from helix.audit.log import AuditLog
from helix.backtest.engine import prepare_panel, view_at
from helix.data.history import (
    CorporateAction,
    DataUnavailableError,
    HistoryStore,
    Quote,
    fetch_actions,
    fetch_quote,
    is_crypto,
    last_closed_session,
    market_is_open,
)
from helix.domain.trading import Order, OrderSide, OrderType
from helix.fsio import atomic_write_text
from helix.notify import NotificationCenter
from helix.research.evidence import EvidenceLab, cost_model_for, make_config
from helix.research.spec import StrategySpec
from helix.research.strategy import Decision, SpecStrategy, StrategyState
from helix.risk.engine import RiskEngine
from helix.risk.kill_switch import KillSwitch
from helix.risk.limits import RiskLimits, RiskState
from helix.spaces.booking import book_fill
from helix.spaces.venue import OrderState, Venue, VenueError, VenueId

logger = logging.getLogger(__name__)

# Desk-wide limits on the combined book. Individual spaces have their own, tighter breakers.
DESK_LIMITS = RiskLimits(
    max_position_pct=1.0,
    max_order_notional=250_000.0,
    max_gross_exposure_pct=1.01,
    max_net_exposure_pct=1.01,
    max_leverage=1.01,
    max_daily_loss_pct=0.04,
    max_drawdown_pct=0.25,
    max_orders_per_minute=60,
    max_data_age_seconds=1200.0,
)
_QUOTE_TTL = timedelta(seconds=45)
_ACTIONS_TTL = timedelta(hours=1)
_JUMP = 0.15  # a move this large asks at once whether the shares were split
# New shares per old one. 5 for 4 and 4 for 3 are left out: they are very rare, and a plain fall of
# 20 to 29 percent looks the same and must be acted on at once.
_SPLIT_RATIOS = (1.5, 2, 3, 4, 5, 8, 10, 15, 20, 25, 50)
_SPLIT_TOLERANCE = 0.05  # the market's own move comes on top of the ratio
_ASK_AGAIN = timedelta(minutes=1)
_JUMP_PATIENCE = timedelta(minutes=30)  # how long a move that looks like a split waits for the list
_POINT_EVERY = timedelta(minutes=5)
SOLD_BY_USER = "Sold to cash by you"
_MAX_FILLS = 1000
_MAX_EVENTS = 300
_RETRYABLE = {"stale_data", "order_rate_limit_exceeded", "max_daily_loss_exceeded"}


class SpaceLimits(BaseModel):
    """Circuit breakers of one space. Tripping either one sells everything and stops the space."""

    max_drawdown: float = Field(default=0.20, gt=0.0, le=0.9)
    max_daily_loss: float = Field(default=0.06, gt=0.0, le=0.9)
    auto_restart: bool = Field(
        default=True, description="Restart by itself after a review clears it. Never for real money"
    )


class CreateSpace(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    capital: float = Field(default=10_000.0, ge=10.0, le=10_000_000.0)
    limits: SpaceLimits = Field(default_factory=SpaceLimits)
    venue: Literal["simulated", "broker_paper"] = "simulated"


class NewName(BaseModel):
    """What a space is renamed to."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=60)


class Holding(BaseModel):
    quantity: float
    average_price: float
    opened_at: datetime


class PendingOrder(BaseModel):
    id: str
    symbol: str
    side: Literal["buy", "sell"]
    quantity: float
    decided_at: datetime
    decision_price: float
    reason: str
    note: str = "Waiting for the market to open"
    protective: bool = False
    submitted: bool = False  # written to disk before the broker is called


class SpaceFill(BaseModel):
    id: str
    symbol: str
    side: Literal["buy", "sell"]
    quantity: float
    price: float
    cost: float
    filled_at: datetime
    decided_at: datetime
    decision_price: float
    reason: str
    realized_pnl: float | None = None


class Event(BaseModel):
    at: datetime
    kind: Literal["info", "decision", "fill", "warning", "halt"]
    text: str


class EquityPoint(BaseModel):
    at: datetime
    equity: float
    benchmark: float


class Space(BaseModel):
    """One funded sleeve and everything needed to resume it after a restart."""

    id: str
    name: str
    spec: StrategySpec
    strategy_id: str | None = None
    source_run_id: str | None = None
    grade: str = ""
    status: Literal["running", "paused", "halted"] = "running"
    status_reason: str = ""
    capital: float
    cash: float
    limits: SpaceLimits
    created_at: datetime
    holdings: dict[str, Holding] = Field(default_factory=dict)
    orders: list[PendingOrder] = Field(default_factory=list)
    fills: list[SpaceFill] = Field(default_factory=list)
    events: list[Event] = Field(default_factory=list)
    equity: list[EquityPoint] = Field(default_factory=list)
    prices: dict[str, float] = Field(default_factory=dict)
    strategy_state: dict[str, Any] = Field(default_factory=dict)
    idle: StrategySpec | None = Field(
        default=None, description="The rule for money that the strategy leaves uninvested"
    )
    idle_state: dict[str, Any] = Field(default_factory=dict)
    idle_bar: datetime | None = Field(
        default=None, description="Newest bar the idle rule saw, when it keeps its own calendar"
    )
    own_growth: float = Field(
        default=1.0, description="What the strategy's own picks made, without the idle money"
    )
    own_marks: dict[str, float] = Field(
        default_factory=dict, description="Closes up to which `own_growth` is counted"
    )
    own_peak: float = 1.0
    own_day_start: float = 0.0
    last_bar: datetime | None = None
    benchmark_start: float | None = None
    actions_booked: list[str] = Field(
        default_factory=list, description="Splits and dividends already counted"
    )
    puzzles: dict[str, datetime] = Field(
        default_factory=dict, description="Jumps waiting for an explanation, and since when"
    )
    peak: float = 0.0
    day: str = ""
    day_start: float = 0.0
    post_mortem: dict[str, Any] | None = None
    venue: VenueId = "simulated"
    review: dict[str, Any] | None = None
    halted_at: datetime | None = None
    halts: int = 0
    notified_return: float = 0.0
    mission_id: str | None = Field(default=None, description="The AI space that owns this one")

    def value(self) -> float:
        return self.cash + sum(
            h.quantity * self.prices.get(s, h.average_price) for s, h in self.holdings.items()
        )

    def own_value(self) -> float:
        """What $1 in the strategy's own picks is worth at the latest prices."""
        return self.own_growth * (1 + self._since_marks(self.prices))

    def _since_marks(self, prices: dict[str, float]) -> float:
        wanted: dict[str, float] = self.strategy_state.get("targets") or {}
        return sum(
            w * (prices[s] / self.own_marks[s] - 1)
            for s, w in wanted.items()
            if s in self.holdings and s in prices and self.own_marks.get(s, 0.0) > 0
        )

    def book_own(self, prices: dict[str, float]) -> None:
        """Count the own picks up to these prices, before the marks or the targets change."""
        self.own_growth *= 1 + self._since_marks(prices)
        self.own_marks = {}

    def fallen(self) -> tuple[float, float]:
        """`(from the peak, today)`, as the loss limits see it.

        Unused money that follows the idle rule is not the strategy's doing, so it does not count.
        """
        now, peak, start = self.value(), self.peak, self.day_start
        if self.idle is not None:
            now, peak, start = self.own_value(), self.own_peak, self.own_day_start
        return now / peak - 1 if peak else 0.0, now / start - 1 if start else 0.0

    def log(self, now: datetime, kind: Any, text: str) -> None:
        self.events = [*self.events, Event(at=now, kind=kind, text=text)][-_MAX_EVENTS:]


@dataclass(frozen=True, slots=True)
class Ledger:
    """One pot in the combined totals. AI spaces report theirs, since they also hold idle cash."""

    capital: float
    value: float
    cash: float
    day_pnl: float
    equity: list[EquityPoint]
    running: bool


class PaperDesk:
    """Owns every space, the shared risk engine and the background loop."""

    def __init__(
        self,
        data_dir: Path,
        *,
        history: HistoryStore,
        lab: EvidenceLab,
        audit: AuditLog,
        kill_switch: KillSwitch,
        limits: Callable[[], RiskLimits] = lambda: DESK_LIMITS,
        notices: NotificationCenter | None = None,
        venues: Callable[[VenueId], Venue] | None = None,
        on_halt: Callable[[str], None] | None = None,
        live_allowed: Callable[[], bool] = lambda: False,
        quote: Callable[[str], Quote] = fetch_quote,
        actions: Callable[[str], list[CorporateAction]] = fetch_actions,
        clock: Callable[[], datetime] = lambda: datetime.now(tz=UTC),
    ) -> None:
        self.dir = Path(data_dir) / "spaces"
        self.history = history
        self.lab = lab
        self.audit = audit
        self.kill_switch = kill_switch
        self._limits = limits
        self.notices = notices or NotificationCenter(data_dir, clock=clock)
        self._venues = venues
        self.on_halt = on_halt
        self._live_allowed = live_allowed
        self._daily_sent = ""
        self._quote = quote
        self._actions = actions
        self._known_actions: dict[str, tuple[datetime, list[CorporateAction]]] = {}
        self._clock = clock
        self._lock = threading.RLock()
        totals = self.dir / "desk.json"
        saved = json.loads(totals.read_text(encoding="utf-8")) if totals.exists() else {}
        self._closed_profit = float(saved.get("closed_profit", 0.0))
        self._peak_profit = float(saved.get("peak_profit", 0.0))
        self._quotes: dict[str, tuple[datetime, Quote]] = {}
        self._recent_orders: list[datetime] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.ledgers: Callable[[], list[Ledger]] = list
        self.after_tick: list[Callable[[datetime], None]] = []
        self.last_tick: datetime | None = None
        self.last_error = ""
        self._spaces: dict[str, Space] = {}
        if self.dir.exists():
            for path in self.dir.glob("sp-*.json"):
                try:
                    space = Space.model_validate_json(path.read_text(encoding="utf-8"))
                    self._spaces[space.id] = space
                except (OSError, ValueError):
                    logger.exception("Space file %s could not be read and was left alone", path)

    def _save(self, space: Space) -> None:
        atomic_write_text(self.dir / f"{space.id}.json", space.model_dump_json())

    def _own(self, space_id: str) -> Space:
        if space_id not in self._spaces:
            raise KeyError(f"No such space: {space_id}")
        return self._spaces[space_id]

    def get(self, space_id: str) -> Space:
        with self._lock:
            return self._own(space_id).model_copy(deep=True)

    def list_spaces(self) -> list[Space]:
        with self._lock:
            rows = sorted(self._spaces.values(), key=lambda s: s.created_at)
            return [s.model_copy(deep=True) for s in rows]

    def create(
        self,
        body: CreateSpace,
        spec: StrategySpec,
        *,
        strategy_id: str | None = None,
        run_id: str | None = None,
        grade: str = "",
        venue: VenueId | None = None,
        mission_id: str | None = None,
        idle: StrategySpec | None = None,
    ) -> Space:
        """Fund a new space. It makes its first decision on the next tick."""
        now = self._clock()
        where: VenueId = venue or body.venue
        if where != "simulated":
            if spec.crypto:
                raise ValueError("Only stock and ETF strategies can use the broker account for now")
            free = self._venue(where).account().cash - self._reserved(where)
            if body.capital > free:
                raise ValueError(f"The broker account has ${max(free, 0):,.0f} free")
        space = Space(
            id=f"sp-{uuid.uuid4().hex[:10]}",
            name=body.name.strip(),
            spec=spec,
            strategy_id=strategy_id,
            source_run_id=run_id,
            grade=grade,
            capital=body.capital,
            cash=body.capital,
            limits=body.limits,
            venue=where,
            created_at=now,
            peak=body.capital,
            day=now.date().isoformat(),
            day_start=body.capital,
            mission_id=mission_id,
            idle=idle,
        )
        money = {
            "simulated": "simulated money",
            "broker_paper": "paper money at your broker",
            "broker_live": "REAL money at your broker",
        }[where]
        space.log(now, "info", f"Funded with ${body.capital:,.0f} of {money}")
        with self._lock:
            self._spaces[space.id] = space
            self._save(space)
        self._record("space_created", space, {"capital": body.capital})
        return space.model_copy(deep=True)

    def _venue(self, where: VenueId) -> Venue:
        if self._venues is None:
            raise ValueError("No broker account is connected")
        return self._venues(where)

    def _reserved(self, where: VenueId) -> float:
        """Broker cash already promised to other spaces."""
        with self._lock:
            return sum(s.cash for s in self._spaces.values() if s.venue == where)

    def rename(self, space_id: str, name: str) -> Space:
        with self._lock:
            space = self._own(space_id)
            if name != space.name:
                space.log(self._clock(), "info", f"Renamed from {space.name} to {name}")
                self._record("space_renamed", space, {"name": name, "was": space.name})
                space.name = name
                self._save(space)
            return space.model_copy(deep=True)

    def pause(self, space_id: str) -> Space:
        """Stop making decisions. Holdings stay, and waiting orders are cancelled."""
        with self._lock:
            space, now = self._own(space_id), self._clock()
            if space.status == "running":
                space.status, space.status_reason = "paused", "Paused by you"
                space.orders = [o for o in space.orders if o.protective or o.submitted]
                space.log(now, "info", "Paused. Holdings are unchanged")
                self._save(space)
            return space.model_copy(deep=True)

    def resume(self, space_id: str) -> Space:
        """Start again. After a halt the loss breakers restart from the current value."""
        with self._lock:
            space, now = self._own(space_id), self._clock()
            if space.status == "halted":
                if space.orders:
                    raise ValueError("Still selling holdings. Restart when that is done")
                if not space.review or space.review.get("status") != "done":
                    raise ValueError(
                        "This space lost too much. Its losses must be reviewed before it restarts"
                    )
            if space.status != "running":
                if space.status == "halted":
                    space.peak = space.day_start = space.value()
                    space.book_own(space.prices)
                    space.own_peak = space.own_day_start = space.own_growth
                    space.strategy_state, space.idle_state = {}, {}
                    space.notified_return = space.value() / space.capital - 1
                space.status, space.status_reason = "running", ""
                space.last_bar = space.idle_bar = None  # decide again on the next tick
                space.log(now, "info", "Running")
                self._save(space)
            return space.model_copy(deep=True)

    def now(self) -> datetime:
        return self._clock()

    def largest_order(self) -> float:
        return self._limits().max_order_notional

    def set_review(self, space_id: str, review: dict[str, Any]) -> None:
        """Attach a finished loss review, which is what makes a restart possible."""
        with self._lock:
            space = self._own(space_id)
            space.review = review
            space.log(self._clock(), "info", f"Loss review finished: {review['headline']}")
            self._save(space)

    def _auto_restart(self, space: Space, now: datetime) -> None:
        """Bring a cleared space back after its cooling-off time. Never with real money."""
        review = space.review or {}
        if (
            space.status != "halted"
            or space.orders
            or space.venue == "broker_live"
            or not space.limits.auto_restart
            or review.get("decision") != "restart"
            or now < datetime.fromisoformat(review["restart_after"])
        ):
            return
        self.resume(space.id)
        self.notices.send(
            "system",
            f"{space.name} is trading again",
            "Its review found a normal loss, and the cooling-off time has passed.",
            space_id=space.id,
        )

    def liquidate(self, space_id: str, reason: str = SOLD_BY_USER) -> Space:
        """Sell everything at the next available price and pause."""
        with self._lock:
            space, now = self._own(space_id), self._clock()
            space.status, space.status_reason = "paused", reason
            self._queue_exit(space, now, reason[0].lower() + reason[1:])
            space.book_own(space.prices)
            space.strategy_state, space.idle_state = {}, {}
            space.log(now, "info", "Selling all holdings")
            self._save(space)
            return space.model_copy(deep=True)

    def liquidate_all(self) -> int:
        """Queue an exit for every space. Used by the kill switch when asked to flatten."""
        count = 0
        for space in self.list_spaces():
            if space.holdings:
                self.liquidate(space.id)
                count += 1
        return count

    def cancel_waiting(self) -> int:
        """Drop every order that has not filled, except protective exits."""
        with self._lock:
            count = 0
            for space in self._spaces.values():
                keep = [o for o in space.orders if o.protective or o.submitted]
                if len(keep) != len(space.orders):
                    count += len(space.orders) - len(keep)
                    space.orders = keep
                    self._save(space)
            return count

    def delete(self, space_id: str) -> None:
        """Remove a space. Its history stays on disk with a `closed-` prefix."""
        with self._lock:
            space = self._own(space_id)
            if space.status == "running":
                raise ValueError("Pause the space before removing it")
            path = self.dir / f"{space_id}.json"
            if path.exists():
                path.rename(self.dir / f"closed-{space_id}.json")
            del self._spaces[space_id]
            if space.mission_id is None:
                self._closed_profit += space.value() - space.capital
                self._save_totals()
        self._record("space_removed", space, {"final_equity": round(space.value(), 2)})

    def start(self, interval_seconds: float = 30.0) -> None:
        """Run `tick` in the background until `stop`."""
        if self._thread is not None:
            return

        def loop() -> None:
            while not self._stop.is_set():
                try:
                    self.tick()
                except Exception as exc:  # keep the desk alive; the error is surfaced in the UI
                    self.last_error = f"{type(exc).__name__} during the last update"
                    logger.exception("Desk update failed")
                self._stop.wait(interval_seconds)

        self._thread = threading.Thread(target=loop, name="helix-desk", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    @property
    def running(self) -> bool:
        return self._thread is not None

    def tick(self) -> None:
        """One pass: refresh prices, check breakers, fill waiting orders, decide on new bars."""
        now, problems = self._clock(), []
        for space_id in [s.id for s in self.list_spaces()]:
            try:
                self._tick_space(space_id, now)
            except KeyError:
                continue  # removed while this pass was running
            except (DataUnavailableError, ValueError, VenueError) as exc:
                problems.append(str(exc))
        self._check_desk()
        try:
            self._reconcile()
        except VenueError as exc:
            problems.append(str(exc))
        for hook in self.after_tick:
            hook(now)
        self._send_daily(now)
        self.last_tick = now
        self.last_error = problems[0] if problems else ""

    def _tick_space(self, space_id: str, now: datetime) -> None:
        with self._lock:
            space = self._own(space_id)
            self._auto_restart(space, now)
            busy = space.status == "running" or space.orders or space.holdings
        if not busy:
            return
        # Slow network calls happen before taking the lock, so the UI never waits on a vendor.
        extra = space.idle.symbols() if space.idle else []
        bars, _ = self.history.panel(list(dict.fromkeys([*space.spec.symbols(), *extra])))
        # Coins trade every day and stocks do not, so each side then reads its own calendar.
        apart = space.idle is not None and space.idle.crypto != space.spec.crypto
        own = bars.filter(bars["symbol"].is_in(space.spec.symbols())) if apart else bars
        newest: datetime = own["event_time"].max()  # type: ignore[assignment]
        wanted = {*space.holdings, *(o.symbol for o in space.orders), space.spec.benchmark}
        quotes = {s: q for s in wanted if (q := self._fresh_quote(s, now)) is not None}
        last = {s: _last_price(space, s, bars) for s in quotes}
        news = {s: self.actions_of(s, now, q.price, last[s]) for s, q in quotes.items()}
        panel = None
        if space.status == "running" and (space.last_bar is None or newest > space.last_bar):
            panel = prepare_panel(own, make_config(space.spec))
        idle_panel = None
        if apart and space.idle and space.status == "running":
            other = bars.filter(bars["symbol"].is_in(extra))
            latest: datetime = other["event_time"].max()  # type: ignore[assignment]
            if panel is not None or space.idle_bar is None or latest > space.idle_bar:
                idle_panel = prepare_panel(other, make_config(space.idle))
        due = panel is not None or idle_panel is not None

        with self._lock:
            space = self._own(space_id)
            for symbol, actions in news.items():
                self._book_actions(space, actions, quotes[symbol], now)
            quotes = self._set_aside_jumps(space, quotes, bars, now)
            self._mark(space, quotes, bars, now)
            self._check_breakers(space, now)
            self._fill_orders(space, quotes, now)
            if due and space.status == "running" and not self.kill_switch.is_halted():
                self._decide(space, panel, now, idle_panel)
            self._record_equity(space, now)
            self._notify_move(space)
            self._save(space)

    def latest_price(self, symbol: str) -> float | None:
        """Newest known price, or None when the feed has nothing."""
        quote = self._fresh_quote(symbol, self._clock())
        return quote.price if quote else None

    def recent_quote(self, symbol: str, max_age: timedelta) -> Quote | None:
        """Newest quote, asking the feed again when the last answer is older than `max_age`."""
        return self._fresh_quote(symbol, self._clock(), max_age)

    def _fresh_quote(
        self, symbol: str, now: datetime, max_age: timedelta = _QUOTE_TTL
    ) -> Quote | None:
        cached = self._quotes.get(symbol)
        if cached and now - cached[0] < max_age:
            return cached[1]
        if cached and not market_is_open(symbol, now) and not market_is_open(symbol, cached[0]):
            return cached[1]  # closed then and closed now: nothing to refetch
        try:
            quote = self._quote(symbol)
        except DataUnavailableError as exc:
            logger.info("No quote for %s: %s", symbol, exc)
            return None
        self._quotes[symbol] = (now, quote)
        return quote

    def actions_of(
        self, symbol: str, now: datetime, price: float, last: float | None
    ) -> list[CorporateAction]:
        """The past year's splits and dividends, asked for hourly and after any sudden jump."""
        if is_crypto(symbol):
            return []
        at, known = self._known_actions.get(symbol, (None, []))
        jumped = last is not None and last > 0 and abs(price / last - 1) > _JUMP
        if at is None or now - at > (_ASK_AGAIN if jumped else _ACTIONS_TTL):
            try:
                known = self._actions(symbol)
            except DataUnavailableError as exc:
                logger.info("%s", exc)
            self._known_actions[symbol] = (now, known)
        return known

    def _book_actions(
        self, space: Space, actions: list[CorporateAction], quote: Quote, now: datetime
    ) -> None:
        """Without this a 2-for-1 split looks like losing half the money overnight."""
        # On a shared day the split comes first: the vendor gives that dividend per new share.
        for a in sorted(actions, key=lambda a: (a.ex_at, a.kind != "split")):
            key = f"{a.symbol} {a.kind} {a.ex_at.isoformat()}"
            if key in space.actions_booked or not space.created_at < a.ex_at <= quote.as_of:
                continue
            space.actions_booked = [*space.actions_booked, key][-200:]
            held = space.holdings.get(a.symbol)
            owned = held is not None and held.opened_at < a.ex_at
            # Whatever was decided or bought after the event is already in the new shares.
            orders = [
                o
                for o in space.orders
                if o.symbol == a.symbol and o.decided_at < a.ex_at and not o.submitted
            ]
            before = space.prices.get(a.symbol, quote.price)
            # A dividend lowers the price by its size, so past prices shrink by the same share.
            factor = 1 / a.value if a.kind == "split" else max(1 - a.value / before, 0.01)
            benchmark = a.symbol == space.spec.benchmark
            if benchmark and space.benchmark_start:
                space.benchmark_start *= factor
            memory = (space.strategy_state.get("holdings") or {}).get(a.symbol)
            if memory and (owned or orders):  # stops compare these with adjusted closes
                memory["entry_close"] *= factor
                memory["peak_close"] *= factor
            if a.symbol in space.own_marks and (
                space.last_bar is None or a.ex_at.date() > space.last_bar.date()
            ):  # a bar from that day on already has it in its close
                space.own_marks[a.symbol] *= factor
            if a.kind == "split":
                if owned or orders or benchmark:
                    space.prices[a.symbol] = before * factor
                for order in orders:
                    order.quantity *= a.value
                    order.decision_price *= factor
                if held and owned:
                    held.quantity *= a.value
                    held.average_price *= factor
                    space.log(now, "info", f"{a.symbol} split {a.value:g} for 1")
            elif held and owned and space.venue == "simulated":  # a broker pays its own
                paid = held.quantity * a.value
                space.cash += paid
                space.log(now, "info", f"{a.symbol} paid a dividend of ${paid:,.2f}")

    def _set_aside_jumps(
        self, space: Space, quotes: dict[str, Quote], bars: Any, now: datetime
    ) -> dict[str, Quote]:
        """Hold a price that looks like a split nobody has listed yet: the list can come late.

        Nothing is marked, sold or bought on it meanwhile, and both the wait and its end are logged.
        A sale the user asked for at a real broker never waits: the broker knows the right shares.
        """
        out = {}
        asked = space.venue != "simulated" and space.status_reason == SOLD_BY_USER
        for symbol, quote in quotes.items():
            last = _last_price(space, symbol, bars)
            if asked or is_crypto(symbol) or not last or not _like_a_split(quote.price / last):
                space.puzzles.pop(symbol, None)
                out[symbol] = quote
                continue
            move, minutes = quote.price / last - 1, int(_JUMP_PATIENCE.total_seconds() / 60)
            if symbol not in space.puzzles:
                space.puzzles[symbol] = now
                space.log(
                    now,
                    "warning",
                    f"{symbol} moved {move:+.0%}, which looks like a split, but none is listed. "
                    f"Waiting up to {minutes} minutes for the list before acting on it",
                )
            elif now - space.puzzles[symbol] >= _JUMP_PATIENCE:
                del space.puzzles[symbol]
                space.log(now, "warning", f"{symbol}: no split was found, so {move:+.0%} is real")
                out[symbol] = quote
        return out

    def _mark(self, space: Space, quotes: dict[str, Quote], bars: Any, now: datetime) -> None:
        for symbol in {*space.holdings, space.spec.benchmark}:
            if symbol in quotes:
                space.prices[symbol] = quotes[symbol].price
            elif symbol not in space.prices:
                rows = bars.filter(bars["symbol"] == symbol)
                if rows.height:
                    space.prices[symbol] = float(rows["close"][-1])
        if space.benchmark_start is None:
            space.benchmark_start = space.prices.get(space.spec.benchmark)
        value, today = space.value(), now.date().isoformat()
        if space.day != today:
            space.day, space.day_start = today, value
            space.own_day_start = space.own_value()
        space.peak = max(space.peak, value)
        space.own_peak = max(space.own_peak, space.own_value())

    def _check_breakers(self, space: Space, now: datetime) -> None:
        if space.status != "running" or not space.holdings:
            return
        value, (drawdown, today) = space.value(), space.fallen()
        whose, reason = "" if space.idle is None else "Its own trades are down", ""
        if drawdown <= -space.limits.max_drawdown:
            limit = f"(limit {space.limits.max_drawdown:.0%})"
            reason = (
                f"{whose or 'Down'} {-drawdown:.1%} from {'their' if whose else 'its'} peak {limit}"
            )
        elif today <= -space.limits.max_daily_loss:
            reason = (
                f"{whose or 'Down'} {-today:.1%} today (limit {space.limits.max_daily_loss:.0%})"
            )
        if not reason:
            return
        space.status, space.status_reason = "halted", reason
        space.halted_at, space.halts, space.review = now, space.halts + 1, None
        space.post_mortem = self._post_mortem(space, now, reason)
        self._queue_exit(space, now, "loss limit reached")
        space.log(now, "halt", f"Stopped. {reason}. Selling everything")
        self._record("space_halted", space, {"reason": reason, "equity": round(value, 2)})
        self.notices.send(
            "halt",
            f"{space.name} stopped itself",
            f"{reason}. Holdings are being sold and the losses are under review.",
            space_id=space.id,
        )
        if self.on_halt is not None:
            self.on_halt(space.id)

    def _post_mortem(self, space: Space, now: datetime, reason: str) -> dict[str, Any]:
        """Explain a halt from recorded facts only."""
        open_pnl = {
            s: (space.prices.get(s, h.average_price) - h.average_price) * h.quantity
            for s, h in space.holdings.items()
        }
        closed: dict[str, float] = {}
        for f in space.fills:
            if f.realized_pnl is not None:
                closed[f.symbol] = closed.get(f.symbol, 0.0) + f.realized_pnl
        total = {s: open_pnl.get(s, 0.0) + closed.get(s, 0.0) for s in {*open_pnl, *closed}}
        worst = sorted(total.items(), key=lambda kv: kv[1])[:3]
        start = space.benchmark_start or 0.0
        bench = space.prices.get(space.spec.benchmark, start) / start - 1 if start else 0.0
        mine = (space.own_value() if space.idle else space.value() / space.capital) - 1
        findings = [
            f"{s} lost ${-pnl:,.0f}, {-pnl / space.capital:.1%} of the starting money"
            for s, pnl in worst
            if pnl < 0
        ]
        name = space.spec.benchmark
        if bench < 0:
            blame = "Mostly a market fall." if mine > 1.5 * bench else "Worse than the market."
            findings.append(
                f"{name} moved {bench:+.1%} meanwhile, against {mine:+.1%} here. {blame}"
            )
        else:
            findings.append(
                f"{name} rose {bench:+.1%} while this returned {mine:+.1%}. "
                "The strategy was wrong, not the market."
            )
        costs = sum(f.cost for f in space.fills)
        if costs > 0.01 * space.capital:
            findings.append(f"Trading costs took ${costs:,.0f}, {costs / space.capital:.1%}.")
        tracking = self.tracking(space)
        if tracking:
            findings.append(tracking["summary"])
        return {"at": now.isoformat(), "reason": reason, "findings": findings}

    def _queue_exit(self, space: Space, now: datetime, reason: str) -> None:
        working = [o for o in space.orders if o.submitted]
        space.orders = working + [
            PendingOrder(
                id=uuid.uuid4().hex[:10],
                symbol=s,
                side="sell",
                quantity=h.quantity,
                decided_at=now,
                decision_price=space.prices.get(s, h.average_price),
                reason=reason,
                protective=True,
            )
            for s, h in space.holdings.items()
            if not any(o.symbol == s and o.side == "sell" for o in working)
        ]

    def _decide(self, space: Space, panel: Any, now: datetime, idle_panel: Any = None) -> None:
        """Run the strategy over every bar closed since the last look, then queue trades.

        `idle_panel` is given when the idle rule keeps another calendar. `panel` is then None on
        occasions when only the idle rule has a new bar.
        """
        times: list[datetime] = panel.timestamps if panel is not None else []
        first = space.last_bar is None
        strategy = SpecStrategy(space.spec)
        if space.strategy_state:
            strategy.state = StrategyState.from_dict(space.strategy_state)
        unseen = (
            [len(times) - 1]
            if space.last_bar is None
            else [i for i, t in enumerate(times) if t > space.last_bar]
        )
        if (missed := len(unseen) - 1) > 0:
            days = "1 trading day" if missed == 1 else f"{missed} trading days"
            space.log(now, "warning", f"Skaith was closed for {days}, so nothing was traded then")
        idle = SpecStrategy(space.idle) if space.idle else None
        if idle and space.idle_state:
            idle.state = StrategyState.from_dict(space.idle_state)
        decision, spare = None, None
        newest = panel._fill("closes")[-1] if panel is not None else []
        if idle and first and panel is not None:  # after a pause: the days since the last look
            space.book_own({s: float(newest[k]) for s, k in panel.sym_to_idx.items()})
        for i in unseen:
            view, at = view_at(panel, i)
            if idle and not first:
                space.own_growth *= 1 + _moved(panel, i, strategy.state.targets)
            decision = strategy.decide(view, at, force_review=first)
            if idle and idle_panel is None:
                spare = idle.decide(view, at, force_review=first)
        if idle and idle_panel is not None:
            spare = self._decide_idle(space, idle, idle_panel)
            if decision is None:  # nothing new for the strategy, so it wants what it wanted
                decision = Decision(dict(strategy.state.targets), {}, rebalanced=False)
        if decision is None:
            return
        space.last_bar = times[-1] if times else space.last_bar
        space.strategy_state = strategy.state.to_dict()
        if idle and panel is not None:
            space.own_marks = {
                s: float(newest[panel.sym_to_idx[s]]) for s in strategy.state.targets
            }
        if idle and spare:
            space.idle_state = idle.state.to_dict()
            decision = _fill_up(decision, spare)

        closes = {
            s: float(p._fill("closes")[-1, i])
            for p in (panel, idle_panel)
            if p is not None
            for s, i in p.sym_to_idx.items()
        }
        for s in decision.targets:
            if s not in space.holdings:  # nobody kept its price up to date since the last sale
                space.prices[s] = closes[s]
        value = space.value()
        plan: list[PendingOrder] = []
        for s in sorted({*space.holdings, *decision.targets}):
            price = space.prices.get(s, closes.get(s, 0.0))
            held = space.holdings[s].quantity if s in space.holdings else 0.0
            target = decision.targets.get(s, 0.0)
            change = target - held * price / value if value > 0 else 0.0
            if price <= 0 or (target > 0 and abs(change) < space.spec.min_trade):
                continue
            quantity = -held if target <= 0 else change * value / price
            if abs(quantity) * price < 1.0:
                continue
            plan.append(
                PendingOrder(
                    id=uuid.uuid4().hex[:10],
                    symbol=s,
                    side="buy" if quantity > 0 else "sell",
                    quantity=abs(quantity),
                    decided_at=now,
                    decision_price=price,
                    reason=decision.reasons.get(s, "rebalance"),
                )
            )
        space.orders = [o for o in space.orders if o.submitted] + plan
        book = ", ".join(f"{s} {w:.0%}" for s, w in sorted(decision.targets.items())) or "all cash"
        bar = max(t for t in (space.last_bar, space.idle_bar) if t is not None)
        space.log(now, "decision", f"{bar:%d %b} close: target {book}")
        self._record(
            "decision",
            space,
            {
                "bar": bar.isoformat(),
                "targets": {s: round(w, 4) for s, w in decision.targets.items()},
                "orders": len(plan),
            },
        )

    def _decide_idle(self, space: Space, idle: SpecStrategy, panel: Any) -> Decision:
        """The idle rule on its own calendar. Between its bars it wants what it wanted before."""
        times: list[datetime] = panel.timestamps
        seen = space.idle_bar
        unseen = [len(times) - 1] if seen is None else [i for i, t in enumerate(times) if t > seen]
        out = Decision(dict(idle.state.targets), {}, rebalanced=False)
        for i in unseen:
            view, at = view_at(panel, i)
            out = idle.decide(view, at, force_review=seen is None)
        space.idle_bar = times[-1]
        return out

    def _fill_orders(self, space: Space, quotes: dict[str, Quote], now: datetime) -> None:
        halted = self.kill_switch.is_halted()
        waiting: list[PendingOrder] = []
        for order in sorted(space.orders, key=lambda o: o.side == "buy"):  # sells fund buys
            quote = quotes.get(order.symbol)
            if order.submitted:  # already at the broker: ask what happened, never send it twice
                if not self._settle(space, order, now):
                    waiting.append(order)
                continue
            if halted and not order.protective:
                order.note = "Held back by the kill switch"
            elif quote is None:
                puzzled = order.symbol in space.puzzles
                order.note = "Checking for a split" if puzzled else "Waiting for a price"
            elif not market_is_open(order.symbol, now) or quote.as_of <= order.decided_at:
                order.note = "Waiting for the market to open"
            elif now - quote.as_of > timedelta(minutes=20):
                order.note = "Waiting for a current price"
            elif order.side == "buy" and space.venue == "broker_live" and not self._live_allowed():
                order.note = "Real-money buying is switched off"
            elif order.side == "sell":
                if not self._route(space, order, quote, now):
                    waiting.append(order)
                continue
            else:
                # An overnight gap can make the planned size unaffordable; trim before judging it.
                # The hair less keeps rounding from pushing it over the largest order.
                affordable = max(space.cash, 0.0) / quote.price * (1 - 1e-12)
                if order.quantity > affordable * 1.02 and _sale_is_coming(space, waiting):
                    order.note = "Waiting for a sale to pay for it"
                    waiting.append(order)
                    continue
                order.quantity = min(order.quantity, affordable)
                if order.quantity * quote.price < 1.0:
                    space.log(now, "warning", f"{order.symbol} buy skipped: no cash left")
                    continue
                verdict = self._risk_check(space, order, quote, now)
                if verdict == "approved":
                    if not self._route(space, order, quote, now):
                        waiting.append(order)
                    continue
                if verdict not in _RETRYABLE:
                    space.log(
                        now, "warning", f"{order.symbol} buy refused: {refusal_words(verdict)}"
                    )
                    continue
                order.note = f"Held back: {refusal_words(verdict)}"
            waiting.append(order)
        space.orders = waiting

    def _risk_check(self, space: Space, order: PendingOrder, quote: Quote, now: datetime) -> str:
        """Check a buy against the limits. Each AI space is judged on its own book."""
        book: dict[str, float] = {}
        for s in self._spaces.values():
            if s.mission_id != space.mission_id:
                continue
            for symbol, h in s.holdings.items():
                price = s.prices.get(symbol, h.average_price)
                book[symbol] = book.get(symbol, 0.0) + h.quantity * price
        if space.mission_id is None:
            equity, day_start, peak = self._desk_marks()
        else:  # its own breakers and the AI space's floor limit the losses
            family = [s for s in self._spaces.values() if s.mission_id == space.mission_id]
            equity = day_start = peak = sum(s.value() for s in family)
        state = RiskState(
            equity=equity,
            day_start_equity=day_start,
            peak_equity=peak,
            positions_value=book,
            recent_order_timestamps=self._recent_orders,
        )
        engine = RiskEngine(self._limits(), self.kill_switch, audit_log=self.audit)
        decision = engine.evaluate(
            Order(
                order_id=order.id,
                symbol=order.symbol,
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                quantity=order.quantity,
                created_at=order.decided_at,
                client_order_id=f"{space.id}-{order.id}",
                strategy_name=space.spec.name,
            ),
            state,
            reference_price=quote.price,
            data_timestamp=quote.as_of,
            now=now,
        )
        self._recent_orders = state.recent_order_timestamps
        return decision.reason

    def _desk_marks(self) -> tuple[float, float, float]:
        """Combined `(equity, day-start equity, peak equity)`, net of money moved in or out."""
        spaces = [s for s in self._spaces.values() if s.mission_id is None]
        equity = sum(s.value() for s in spaces)
        profit = self._closed_profit + sum(s.value() - s.capital for s in spaces)
        today = self._clock().date().isoformat()
        day_profit = sum(s.value() - s.day_start for s in spaces if s.day == today)
        if profit > self._peak_profit:
            self._peak_profit = profit
            self._save_totals()
        return equity, equity - day_profit, equity + self._peak_profit - profit

    def _save_totals(self) -> None:
        totals = {"closed_profit": self._closed_profit, "peak_profit": self._peak_profit}
        atomic_write_text(self.dir / "desk.json", json.dumps(totals))

    def _check_desk(self) -> None:
        """Trip the kill switch when the combined book breaches its drawdown limit."""
        with self._lock:
            equity, _, peak = self._desk_marks()
            limit = self._limits().max_drawdown_pct
            if self.kill_switch.is_halted() or peak <= 0 or 1 - equity / peak < limit:
                return
            text = f"Desk down {1 - equity / peak:.1%} from its peak (limit {limit:.0%})"
            self.kill_switch.trigger(text)
        self.cancel_waiting()
        self.notices.send("halt", "All trading stopped", f"{text}. No new orders will be sent.")

    def _route(self, space: Space, order: PendingOrder, quote: Quote, now: datetime) -> bool:
        """Send an approved order to its venue. Returns True once it is fully dealt with."""
        if space.venue == "simulated":
            self._execute(space, order, quote.price, now)
            return True
        # Saved before the call, so a restart asks about this order instead of repeating it.
        order.submitted, order.note = True, "Sent to the broker"
        space.orders = [o if o.id != order.id else order for o in space.orders]
        self._save(space)
        state = self._venue(space.venue).submit(
            client_id=f"{space.id}-{order.id}",
            symbol=order.symbol,
            side=order.side,
            quantity=order.quantity,
        )
        return self._apply_state(space, order, state, now)

    def _settle(self, space: Space, order: PendingOrder, now: datetime) -> bool:
        """Check a submitted order. Returns True when nothing is left to wait for."""
        client_id = f"{space.id}-{order.id}"
        state = self._venue(space.venue).lookup(client_id)
        if state is None:
            # The broker never received it.
            order.submitted, order.note = False, "Not received by the broker; checking again"
            return False
        return self._apply_state(space, order, state, now)

    def _apply_state(
        self, space: Space, order: PendingOrder, state: OrderState, now: datetime
    ) -> bool:
        if state.status == "working":
            order.note = "Working at the broker"
            return False
        if state.filled_quantity > 0 and state.average_price > 0:
            order.quantity = state.filled_quantity
            self._execute(space, order, state.average_price, now, at_broker=True)
        if state.status != "filled":
            space.log(
                now, "warning", f"{order.symbol} {order.side} was {state.detail} by the broker"
            )
        return True

    def _reconcile(self) -> None:
        """Halt everything if the broker's positions differ from what the spaces believe."""
        with self._lock:
            by_venue: dict[VenueId, dict[str, float]] = {}
            for s in self._spaces.values():
                if s.venue == "simulated":
                    continue
                book = by_venue.setdefault(s.venue, {})
                if any(o.submitted for o in s.orders):
                    return  # an order is in flight; quantities are expected to differ
                for symbol, h in s.holdings.items():
                    book[symbol] = book.get(symbol, 0.0) + h.quantity
        for where, book in by_venue.items():
            actual = self._venue(where).positions()
            drift = {
                sym: actual.get(sym, 0.0) - book.get(sym, 0.0)
                for sym in book
                if abs(actual.get(sym, 0.0) - book.get(sym, 0.0)) > 1e-4
            }
            if drift and not self.kill_switch.is_halted():
                names = ", ".join(sorted(drift))
                self.kill_switch.trigger(f"Broker positions do not match for {names}")
                self.notices.send(
                    "halt",
                    "All trading stopped",
                    f"Your broker's {names} position differs from the records here. Check for "
                    "trades made outside this app.",
                )

    def _notify_move(self, space: Space) -> None:
        """Tell the user each time a space gains or loses another step of its starting money."""
        now_at = space.value() / space.capital - 1
        change = now_at - space.notified_return
        if space.mission_id is not None:
            return  # the AI space reports its own total
        if abs(change) < self.notices.preferences.move_step or space.status == "halted":
            return
        dollars = space.value() - space.capital
        up = change > 0
        self.notices.send(
            "gain" if up else "loss",
            f"{space.name} is {'up' if up else 'down'} ${abs(change) * space.capital:,.2f}",
            f"Now worth ${space.value():,.2f}. Since the start: "
            f"{'+' if dollars >= 0 else '-'}${abs(dollars):,.2f} ({now_at:+.1%}).",
            space_id=space.id,
        )
        space.notified_return = now_at

    def _send_daily(self, now: datetime) -> None:
        """One summary after each US close, only if anything is funded."""
        session = last_closed_session("SPY", now).date().isoformat()
        if session == self._daily_sent:
            return
        first, self._daily_sent = self._daily_sent == "", session
        total = self.summary()
        if first or not total["spaces"]:
            return
        pnl = total["day_pnl"]
        self.notices.send(
            "daily",
            f"Today: {'+' if pnl >= 0 else '-'}${abs(pnl):,.2f}",
            f"All spaces are worth ${total['equity']:,.2f}, "
            f"{total['total_pnl'] / total['capital']:+.1%} since they were funded.",
        )

    def _execute(
        self,
        space: Space,
        order: PendingOrder,
        price: float,
        now: datetime,
        *,
        at_broker: bool = False,
    ) -> None:
        """Book a fill. Broker fills already include the spread in their price."""
        space.prices[order.symbol] = price
        held = space.holdings.get(order.symbol)
        booked = book_fill(
            OrderSide.BUY if order.side == "buy" else OrderSide.SELL,
            order.quantity,
            price,
            cash=space.cash,
            held=held.quantity if held else 0.0,
            average=held.average_price if held else 0.0,
            costs=None if at_broker else cost_model_for(space.spec),
        )
        if booked is None:
            if order.side == "buy":
                space.log(now, "warning", f"{order.symbol} buy skipped: no cash left")
            return
        quantity, cost, realized = booked.quantity, booked.cost, booked.realized
        space.cash = booked.cash
        if booked.held > 0:
            space.holdings[order.symbol] = Holding(
                quantity=booked.held,
                average_price=booked.average,
                opened_at=held.opened_at if held else now,
            )
        else:
            space.holdings.pop(order.symbol, None)
        fill = SpaceFill(
            id=order.id,
            symbol=order.symbol,
            side=order.side,
            quantity=quantity,
            price=price,
            cost=cost,
            filled_at=now,
            decided_at=order.decided_at,
            decision_price=order.decision_price,
            reason=order.reason,
            realized_pnl=realized,
        )
        space.fills = [*space.fills, fill][-_MAX_FILLS:]
        verb = "Bought" if order.side == "buy" else "Sold"
        space.log(now, "fill", f"{verb} {quantity:,.4g} {order.symbol} at {price:,.2f}")
        gain = (
            f", {'+' if realized >= 0 else '-'}${abs(realized):,.2f}"
            if realized is not None
            else ""
        )
        self.notices.send(
            "trade",
            f"{verb} {order.symbol}{gain}",
            f"{space.name}: {quantity:,.4g} at ${price:,.2f}. {order.reason.capitalize()}.",
            space_id=space.id,
        )
        self._record(
            "fill",
            space,
            {
                "symbol": order.symbol,
                "side": order.side,
                "quantity": round(quantity, 8),
                "price": price,
                "cost": round(cost, 4),
                "reason": order.reason,
                "venue": space.venue,
            },
        )

    def _record(self, action: str, space: Space, payload: dict[str, object]) -> None:
        self.audit.append(
            category="order",
            action=action,
            payload={"space": space.id, "name": space.name, **payload},
        )

    def _record_equity(self, space: Space, now: datetime) -> None:
        start = space.benchmark_start or 0.0
        bench = space.prices.get(space.spec.benchmark, start)
        point = EquityPoint(
            at=now,
            equity=round(space.value(), 4),
            benchmark=round(space.capital * bench / start, 4) if start else space.capital,
        )
        if space.equity and now - space.equity[-1].at < _POINT_EVERY:
            return
        unchanged = space.equity and (space.equity[-1].equity, space.equity[-1].benchmark) == (
            point.equity,
            point.benchmark,
        )
        if unchanged:
            return
        space.equity = [*thin_points(space.equity, now), point]

    def tracking(self, space: Space) -> dict[str, Any] | None:
        """Compare live paper results with what the backtest said to expect."""
        if space.source_run_id is None:
            return None
        try:
            report = self.lab.get(space.source_run_id)
        except (KeyError, ValueError):
            return None
        days = (self._clock() - space.created_at).total_seconds() / 86_400
        if days < 1 or not space.fills:
            return {
                "days": int(days),
                "z": None,
                "in_range": None,
                "summary": "Too early to compare",
            }
        years = days / 365.25
        expected = report.strategy.cagr * years
        spread = report.strategy.volatility * math.sqrt(years)
        # A strategy is judged on its own picks, not on what its idle money did meanwhile.
        actual = (space.own_value() if space.idle else space.value() / space.capital) - 1
        z = (actual - expected) / spread if spread > 0 else 0.0
        inside = abs(z) <= 2.0
        return {
            "days": int(days),
            "actual": actual,
            "expected_low": expected - 2 * spread,
            "expected_high": expected + 2 * spread,
            "z": round(z, 2),
            "in_range": inside,
            "summary": (
                f"{actual:+.1%} after {int(days)} days. The backtest implies between "
                f"{expected - 2 * spread:+.1%} and {expected + 2 * spread:+.1%}, so this is "
                + ("within the normal range." if inside else "outside the normal range.")
            ),
        }

    def summary(self) -> dict[str, Any]:
        """Combined book for the overview: single-strategy spaces plus every AI space's pot."""
        spaces = self.list_spaces()
        today = self._clock().date().isoformat()
        books = [
            Ledger(
                capital=s.capital,
                value=s.value(),
                cash=s.cash,
                day_pnl=s.value() - s.day_start if s.day == today else 0.0,
                equity=s.equity,
                running=s.status == "running",
            )
            for s in spaces
            if s.mission_id is None
        ] + self.ledgers()
        equity = sum(b.value for b in books)
        capital = sum(b.capital for b in books)
        invested: dict[str, float] = {}
        for s in spaces:
            for symbol, h in s.holdings.items():
                price = s.prices.get(symbol, h.average_price)
                invested[symbol] = invested.get(symbol, 0.0) + h.quantity * price
        return {
            "equity": equity,
            "capital": capital,
            "cash": equity - sum(invested.values()),
            "day_pnl": sum(b.day_pnl for b in books),
            "total_pnl": equity - capital,
            "exposure": sum(invested.values()) / equity if equity else 0.0,
            "allocations": [
                {"symbol": k, "value": v, "weight": v / equity}
                for k, v in sorted(invested.items(), key=lambda kv: -kv[1])
            ],
            "curve": _combine([b for b in books if b.equity]),
            "spaces": len(books),
            "running": sum(b.running for b in books),
        }


def _like_a_split(change: float) -> bool:
    """Is a new price over an old one close to a usual split, or to a reverse split?"""
    shares = max(change, 1 / change) if change > 0 else 0.0
    return any(abs(shares / ratio - 1) <= _SPLIT_TOLERANCE for ratio in _SPLIT_RATIOS)


def _sale_is_coming(space: Space, waiting: list[PendingOrder]) -> bool:
    """A coin signal can come at a weekend, when the stocks that pay for it cannot be sold yet."""
    if space.idle is None or space.idle.crypto == space.spec.crypto:
        return False
    return any(o.side == "sell" for o in waiting)


def _moved(panel: Any, i: int, weights: dict[str, float]) -> float:
    """What these weights earned on bar `i`."""
    closes = panel._fill("closes")
    out = 0.0
    for symbol, weight in weights.items():
        before, after = closes[i - 1, panel.sym_to_idx[symbol]], closes[i, panel.sym_to_idx[symbol]]
        if math.isfinite(before) and math.isfinite(after) and before > 0:
            out += weight * (after / before - 1)
    return float(out)


def _fill_up(decision: Decision, spare: Decision) -> Decision:
    """The strategy comes first. Only what it leaves uninvested follows the idle rule."""
    left = max(0.0, 1.0 - sum(decision.targets.values()))
    targets, reasons = dict(decision.targets), dict(decision.reasons)
    for symbol, weight in spare.targets.items():
        if weight * left > 0.001:
            targets[symbol] = targets.get(symbol, 0.0) + weight * left
            reasons.setdefault(symbol, "idle money: " + spare.reasons.get(symbol, "no change"))
    return Decision(targets=targets, reasons=reasons, rebalanced=decision.rebalanced)


def _last_price(space: Space, symbol: str, bars: Any) -> float | None:
    """What the symbol was worth before the newest quote, in the shares of that time."""
    if (symbol in space.holdings or symbol == space.spec.benchmark) and symbol in space.prices:
        return space.prices[symbol]
    rows = bars.filter(bars["symbol"] == symbol)  # not held, so nobody kept its price up to date
    return float(rows["close"][-1]) if rows.height else None


def thin_points(points: list[EquityPoint], now: datetime) -> list[EquityPoint]:
    """Full detail for a week, then one closing point per day."""
    cutoff = now - timedelta(days=7)
    daily = {p.at.date().isoformat(): p for p in points if p.at < cutoff}
    return [*daily.values(), *(p for p in points if p.at >= cutoff)]


def _combine(spaces: list[Ledger]) -> list[dict[str, Any]]:
    """Sum equity across spaces, counting each one as its starting cash before it existed."""
    stamps = sorted({p.at for s in spaces for p in s.equity})
    if len(stamps) > 600:
        stamps = [*stamps[:: math.ceil(len(stamps) / 600)], stamps[-1]]
    out, cursors = [], [0] * len(spaces)
    for at in stamps:
        total = bench = 0.0
        for i, s in enumerate(spaces):
            while cursors[i] < len(s.equity) and s.equity[cursors[i]].at <= at:
                cursors[i] += 1
            point = s.equity[cursors[i] - 1] if cursors[i] else None
            total += point.equity if point else s.capital
            bench += point.benchmark if point else s.capital
        out.append({"at": at.isoformat(), "equity": round(total, 2), "benchmark": round(bench, 2)})
    return out


def refusal_words(code: str) -> str:
    """A risk-engine code in plain words."""
    return {
        "max_daily_loss_exceeded": "the desk has hit its daily loss limit",
        "max_drawdown_exceeded": "the desk has hit its drawdown limit",
        "max_order_notional_exceeded": "the order is larger than the desk allows",
        "max_position_pct_exceeded": "the position would be too large",
        "max_gross_exposure_exceeded": "the desk would be over-invested",
        "max_leverage_exceeded": "the desk would be leveraged",
        "stale_data": "the latest price is too old",
        "order_rate_limit_exceeded": "too many orders in the last minute",
        "kill_switch_halted": "the kill switch is on",
        "restricted_symbol": "the symbol is on the restricted list",
    }.get(code, code.replace("_", " "))
