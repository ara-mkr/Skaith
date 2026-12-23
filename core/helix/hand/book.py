"""The hand-run account: checks a ticket, fills it at a real later price, and watches the exits."""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from helix.audit.log import AuditLog
from helix.backtest.costs import ALPACA_EQUITY_COSTS, RETAIL_CRYPTO_COSTS
from helix.data.history import (
    DataUnavailableError,
    HistoryStore,
    Quote,
    is_crypto,
    market_is_open,
)
from helix.domain.trading import Order, OrderSide, OrderType
from helix.fsio import atomic_write_text
from helix.hand.models import (
    Exits,
    HandAccount,
    HandEvent,
    HandFill,
    HandOrder,
    Position,
    Reason,
    Ticket,
    Warning,
)
from helix.hand.rules import (
    RISK_CAUTION,
    MarketFacts,
    exit_problems,
    exit_warnings,
    market_facts,
    order_warnings,
    problems,
)
from helix.notify import NotificationCenter
from helix.risk.engine import RiskEngine
from helix.risk.kill_switch import KillSwitch
from helix.risk.limits import RiskLimits, RiskState
from helix.spaces.booking import book_fill
from helix.spaces.desk import EquityPoint, refusal_words, thin_points

logger = logging.getLogger(__name__)

# No borrowing, and nothing else in the way: it is the person's own simulated money to lose.
HAND_LIMITS = RiskLimits(
    max_position_pct=1.0,
    max_order_notional=10_000_000.0,
    max_gross_exposure_pct=1.01,
    max_net_exposure_pct=1.01,
    max_leverage=1.01,
    max_daily_loss_pct=1.0,
    max_drawdown_pct=1.0,
    max_orders_per_minute=30,
    max_data_age_seconds=1200.0,
)
_WATCHING = timedelta(seconds=8)
_LOOKING = timedelta(seconds=15)
_OLD_PRICE = timedelta(minutes=20)
_POINT_EVERY = timedelta(minutes=5)
_RETRY = {"stale_data", "order_rate_limit_exceeded", "kill_switch_halted"}


class NoAccountError(LookupError):
    """Trading by hand has not been started yet."""


class UnseenWarningsError(ValueError):
    """The order has warnings the person was not shown. Nothing was sent."""

    def __init__(self, warnings: list[Warning]) -> None:
        super().__init__("Read the warnings first")
        self.warnings = warnings


class Preview(BaseModel):
    """What an order would mean, before it is sent."""

    ticket: Ticket
    price: float
    value: float
    cost: float
    account_share: float
    loss_at_stop: float | None = None
    gain_at_target: float | None = None
    size_for_small_risk: float | None = None
    problems: list[str]
    warnings: list[Warning]
    market_open: bool


class HandBook:
    """Owns the account. The coach is only ever given copies, so it cannot place an order."""

    def __init__(
        self,
        data_dir: Path,
        *,
        history: HistoryStore,
        quote: Callable[[str, timedelta], Quote | None],
        audit: AuditLog,
        kill_switch: KillSwitch,
        notices: NotificationCenter,
        clock: Callable[[], datetime] = lambda: datetime.now(tz=UTC),
    ) -> None:
        self.path = Path(data_dir) / "hand" / "account.json"
        self.history = history
        self._quote = quote
        self.audit = audit
        self.kill_switch = kill_switch
        self.notices = notices
        self._clock = clock
        self._lock = threading.RLock()
        self._recent: list[datetime] = []
        self._just_closed: list[str] = []
        self.on_closed: Callable[[str], None] | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._account: HandAccount | None = None
        if self.path.exists():
            try:
                text = self.path.read_text(encoding="utf-8")
                self._account = HandAccount.model_validate_json(text)
            except (OSError, ValueError):
                logger.exception("The hand-run account could not be read and was left alone")

    # Reading -------------------------------------------------------------------------------

    def _own(self) -> HandAccount:
        if self._account is None:
            raise NoAccountError("Start a practice account first")
        return self._account

    def _save(self) -> None:
        atomic_write_text(self.path, self._own().model_dump_json())

    @property
    def started(self) -> bool:
        return self._account is not None

    def get(self) -> HandAccount:
        with self._lock:
            return self._own().model_copy(deep=True)

    def price(self, symbol: str) -> Quote:
        found = self._quote(symbol, _LOOKING)
        if found is None:
            raise DataUnavailableError(f"No price for {symbol} right now")
        return found

    def facts(self, symbol: str) -> MarketFacts:
        """Never fails: a warning that cannot be worked out is left out, not guessed."""
        with self._lock:
            others = [s for s in (self._account.positions if self._account else {}) if s != symbol]
        try:
            frame = self.history.get(symbol)[0]
        except DataUnavailableError:
            return MarketFacts()
        held = {}
        for s in others:
            try:
                held[s] = self.history.get(s)[0]
            except DataUnavailableError:
                continue
        return market_facts(frame, held)

    # What a person can do ------------------------------------------------------------------

    def open(self, capital: float) -> HandAccount:
        """Start, or start again. An earlier account is kept on disk and out of sight."""
        now = self._clock()
        with self._lock:
            if self.path.exists():
                self.path.rename(self.path.with_name(f"closed-{now:%Y%m%d-%H%M%S-%f}.json"))
            self._account = HandAccount(
                capital=capital,
                cash=capital,
                created_at=now,
                day=now.date().isoformat(),
                day_start=capital,
            )
            self._say(now, f"Started with ${capital:,.2f} of simulated money")
            self._save()
            return self.get()

    def preview(self, ticket: Ticket) -> Preview:
        """Work out what an order would do. Sends nothing."""
        quote, facts = self.price(ticket.symbol), self.facts(ticket.symbol)
        now = self._clock()
        with self._lock:
            account = self._own()
            account.prices[ticket.symbol] = quote.price
            return self._preview(ticket, account, quote, facts, now)

    def _preview(
        self,
        ticket: Ticket,
        account: HandAccount,
        quote: Quote,
        facts: MarketFacts,
        now: datetime,
    ) -> Preview:
        price, equity = quote.price, account.value()
        side = OrderSide(ticket.side)
        cost = _costs(ticket.symbol).compute_fill_costs(
            side=side, quantity=ticket.quantity, price=price, is_maker=False
        )
        buying = ticket.side == "buy"
        below = price - ticket.stop if buying and ticket.stop else 0.0
        above = ticket.target - price if buying and ticket.target else 0.0
        found = problems(ticket, account, price)
        return Preview(
            ticket=ticket,
            price=price,
            value=ticket.quantity * price,
            cost=cost.total,
            account_share=ticket.quantity * price / equity if equity > 0 else 0.0,
            loss_at_stop=below * ticket.quantity if below > 0 else None,
            gain_at_target=above * ticket.quantity if above > 0 else None,
            size_for_small_risk=(
                min(RISK_CAUTION / 2 * equity / below, max(account.cash, 0.0) / price)
                if below > 0
                else None
            ),
            problems=found,
            warnings=[] if found else order_warnings(ticket, account, price, facts, now),
            market_open=market_is_open(ticket.symbol, now),
        )

    def place(self, ticket: Ticket, seen: list[str]) -> HandAccount:
        """Accept an order from the person. Every warning must have been shown to them."""
        quote, facts = self.price(ticket.symbol), self.facts(ticket.symbol)
        with self._lock:
            account, now = self._own(), self._clock()
            account.prices[ticket.symbol] = quote.price
            check = self._preview(ticket, account, quote, facts, now)
            if check.problems:
                raise ValueError(check.problems[0])
            if ticket.side == "buy" and self.kill_switch.is_halted():
                raise ValueError("Trading is stopped. Allow it again before buying")
            if any(w.id not in seen for w in check.warnings):
                raise UnseenWarningsError(check.warnings)
            order = HandOrder(
                id=uuid.uuid4().hex[:10],
                decided_at=now,
                decision_price=quote.price,
                warnings=[w.id for w in check.warnings],
                **ticket.model_dump(),
            )
            if not check.market_open:
                order.note = "Waiting for the market to open"
            account.orders.append(order)
            self._record("order", {**ticket.model_dump(), "warnings": order.warnings})
            self._save()
            return self.get()

    def cancel(self, order_id: str) -> HandAccount:
        with self._lock:
            account = self._own()
            left = [o for o in account.orders if o.id != order_id]
            if len(left) == len(account.orders):
                raise ValueError("That order has already been filled or cancelled")
            account.orders = left
            self._save()
            return self.get()

    def set_exits(self, symbol: str, exits: Exits, seen: list[str]) -> HandAccount:
        """Change the stop and target of an open position."""
        quote = self.price(symbol)
        with self._lock:
            account, now = self._own(), self._clock()
            position = account.positions.get(symbol)
            if position is None:
                raise ValueError(f"You hold no {symbol}")
            account.prices[symbol] = quote.price
            if wrong := exit_problems(exits, quote.price):
                raise ValueError(wrong[0])
            warnings = exit_warnings(position, exits, quote.price, account.value())
            if any(w.id not in seen for w in warnings):
                raise UnseenWarningsError(warnings)
            position.stop, position.target = exits.stop, exits.target
            position.exits_set_at = now
            self._say(
                now,
                f"{symbol}: stop {_at(exits.stop)}, target {_at(exits.target)}",
            )
            self._save()
            return self.get()

    def cancel_waiting(self) -> int:
        """Used by the kill switch: drop buys that have not filled."""
        with self._lock:
            if self._account is None:
                return 0
            left = [o for o in self._account.orders if o.side == "sell"]
            count = len(self._account.orders) - len(left)
            self._account.orders = left
            self._save()
            return count

    def sell_everything(self) -> int:
        """Used by the kill switch when the person asks for all holdings to be sold."""
        with self._lock:
            if self._account is None:
                return 0
            now, account = self._clock(), self._account
            account.orders = [
                HandOrder(
                    id=uuid.uuid4().hex[:10],
                    symbol=s,
                    side="sell",
                    quantity=p.quantity,
                    decided_at=now,
                    decision_price=account.prices.get(s, p.average_price),
                )
                for s, p in account.positions.items()
            ]
            self._save()
            return len(account.orders)

    # The loop ------------------------------------------------------------------------------

    def start(self, interval_seconds: float = 5.0) -> None:
        if self._thread is not None:
            return

        def loop() -> None:
            while not self._stop.is_set():
                try:
                    self.tick()
                except Exception:  # keep watching the stops whatever happens
                    logger.exception("The hand-run account could not be updated")
                self._stop.wait(interval_seconds)

        self._thread = threading.Thread(target=loop, name="helix-hand", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    def tick(self) -> None:
        """Refresh prices, sell what reached its stop or target, and fill waiting orders."""
        with self._lock:
            if self._account is None:
                return
            wanted = {*self._account.positions, *(o.symbol for o in self._account.orders)}
        if not wanted:
            return
        # Prices are fetched before taking the lock, so the page never waits on a vendor.
        quotes = {s: q for s in wanted if (q := self._quote(s, _WATCHING)) is not None}
        now = self._clock()
        with self._lock:
            account = self._own()
            for s, q in quotes.items():
                account.prices[s] = q.price
            today = now.date().isoformat()
            if account.day != today:
                account.day, account.day_start = today, account.value()
            for symbol in list(account.positions):
                self._check_exits(account, symbol, quotes.get(symbol), now)
            self._fill_waiting(account, quotes, now)
            self._mark(account, now)
            self._save()
            closed, self._just_closed = self._just_closed, []
        for symbol in closed:
            if self.on_closed is not None:
                self.on_closed(symbol)

    def _check_exits(
        self, account: HandAccount, symbol: str, quote: Quote | None, now: datetime
    ) -> None:
        position = account.positions[symbol]
        if (
            quote is None
            or not market_is_open(symbol, now)
            or now - quote.as_of > _OLD_PRICE
            or quote.as_of <= position.exits_set_at
        ):
            return
        reason: Reason
        if position.stop is not None and quote.price <= position.stop:
            reason, price = "stop", quote.price  # the price seen, which can be below the stop
        elif position.target is not None and quote.price >= position.target:
            reason, price = "target", position.target  # never better than what was asked for
        else:
            return
        order = HandOrder(
            id=uuid.uuid4().hex[:10],
            symbol=symbol,
            side="sell",
            quantity=position.quantity,
            decided_at=now,
            decision_price=position.stop if reason == "stop" else price,
        )
        self._execute(account, order, price, now, reason)

    def _fill_waiting(self, account: HandAccount, quotes: dict[str, Quote], now: datetime) -> None:
        waiting: list[HandOrder] = []
        for order in account.orders:
            quote = quotes.get(order.symbol)
            if quote is None:
                order.note = "Waiting for a price"
            elif not market_is_open(order.symbol, now):
                order.note = "Waiting for the market to open"
            elif quote.as_of <= order.decided_at:  # no trading on a price already seen
                order.note = "Waiting for the next price"
            elif now - quote.as_of > _OLD_PRICE:
                order.note = "Waiting for a current price"
            elif order.side == "sell":
                self._execute(account, order, quote.price, now, "you")
                continue
            else:
                order.quantity = min(order.quantity, max(account.cash, 0.0) / quote.price)
                if order.quantity * quote.price < 1.0:
                    self._say(now, f"{order.symbol} buy skipped: no cash left")
                    continue
                verdict = self._risk_check(account, order, quote, now)
                if verdict == "approved":
                    self._execute(account, order, quote.price, now, "you")
                    continue
                if verdict not in _RETRY:
                    self._say(now, f"{order.symbol} buy refused: {refusal_words(verdict)}")
                    continue
                order.note = f"Held back: {refusal_words(verdict)}"
            waiting.append(order)
        account.orders = waiting

    def _risk_check(
        self, account: HandAccount, order: HandOrder, quote: Quote, now: datetime
    ) -> str:
        equity = account.value()
        state = RiskState(
            equity=equity,
            day_start_equity=equity,
            peak_equity=equity,
            positions_value={
                s: p.quantity * account.prices.get(s, p.average_price)
                for s, p in account.positions.items()
            },
            recent_order_timestamps=self._recent,
        )
        decision = RiskEngine(HAND_LIMITS, self.kill_switch, audit_log=self.audit).evaluate(
            Order(
                order_id=order.id,
                symbol=order.symbol,
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                quantity=order.quantity,
                created_at=order.decided_at,
                client_order_id=f"hand-{order.id}",
                strategy_name="by hand",
            ),
            state,
            reference_price=quote.price,
            data_timestamp=quote.as_of,
            now=now,
        )
        self._recent = state.recent_order_timestamps
        return decision.reason

    def _execute(
        self, account: HandAccount, order: HandOrder, price: float, now: datetime, reason: Reason
    ) -> None:
        held = account.positions.get(order.symbol)
        before = account.value()
        booked = book_fill(
            OrderSide(order.side),
            order.quantity,
            price,
            cash=account.cash,
            held=held.quantity if held else 0.0,
            average=held.average_price if held else 0.0,
            costs=_costs(order.symbol),
        )
        if booked is None:
            self._say(now, f"{order.symbol} {order.side} skipped: nothing left to trade")
            return
        account.cash = booked.cash
        stop = order.stop if order.stop is not None else (held.stop if held else None)
        target = order.target if order.target is not None else (held.target if held else None)
        if booked.held > 0:
            changed = order.stop is not None or order.target is not None or held is None
            account.positions[order.symbol] = Position(
                quantity=booked.held,
                average_price=booked.average,
                opened_at=held.opened_at if held else now,
                stop=stop,
                target=target,
                exits_set_at=now if changed or held is None else held.exits_set_at,
            )
        else:
            account.positions.pop(order.symbol, None)
            self._just_closed.append(order.symbol)
        fill = HandFill(
            id=order.id,
            symbol=order.symbol,
            side=order.side,
            quantity=booked.quantity,
            price=price,
            cost=booked.cost,
            filled_at=now,
            decided_at=order.decided_at,
            decision_price=order.decision_price,
            reason=reason,
            stop=stop,
            target=target,
            warnings=order.warnings,
            equity=before,
        )
        account.fills.append(fill)
        why = {"you": "", "stop": " at your stop", "target": " at your target"}[reason]
        verb = "Bought" if order.side == "buy" else "Sold"
        text = f"{verb} {booked.quantity:,.6g} {order.symbol} at ${price:,.2f}{why}"
        self._say(now, text)
        if reason != "you":
            self.notices.send("trade", text, "Your practice account.")
        self._record("fill", fill.model_dump(mode="json"))

    # Records -------------------------------------------------------------------------------

    def _mark(self, account: HandAccount, now: datetime) -> None:
        value = round(account.value(), 2)
        if account.equity and (
            now - account.equity[-1].at < _POINT_EVERY or account.equity[-1].equity == value
        ):
            return
        point = EquityPoint(at=now, equity=value, benchmark=account.capital)
        account.equity = [*thin_points(account.equity, now), point]

    def _say(self, now: datetime, text: str) -> None:
        account = self._own()
        account.events = [*account.events, HandEvent(at=now, text=text)][-200:]

    def _record(self, action: str, payload: dict[str, Any]) -> None:
        self.audit.append(category="order", action=f"hand_{action}", payload=payload)


def _costs(symbol: str) -> Any:
    return RETAIL_CRYPTO_COSTS if is_crypto(symbol) else ALPACA_EQUITY_COSTS


def _at(price: float | None) -> str:
    return "none" if price is None else f"${price:,.2f}"
