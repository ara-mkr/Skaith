"""The watcher's own account: simulated money, traded by fixed rules on the calls it makes.

The model says what it expects. This code alone decides whether and how much to buy, and there is no
way from here to a broker. Money that no call uses holds SPY, so the account starts level with just
holding, and every difference comes from the calls.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from pydantic import BaseModel, Field

from helix.data.history import Quote
from helix.eye.models import Call

CAPITAL = 10_000.0
HOME = "SPY"
COST = 0.0005  # of everything traded, each way
STEP = 0.01  # of the account for each point of strength
TRUSTED = 2.0  # times that when every source behind a call is proven
MOST_IN_ONE = 0.10
MOST_ACTIVE = 0.60
STOP = 0.08
BREAKER = 0.10  # behind holding SPY by this much, and it stops buying
FRESH = timedelta(minutes=20)
_POINT_EVERY = timedelta(minutes=30)


class Position(BaseModel):
    call_id: str
    symbol: str
    quantity: float
    paid: float  # price for one
    price: float
    opened_at: datetime


class Trade(BaseModel):
    at: datetime
    side: str
    symbol: str
    quantity: float
    price: float
    value: float
    why: str
    profit: float | None = None


class Point(BaseModel):
    at: datetime
    equity: float
    benchmark: float


class Book(BaseModel):
    started_at: datetime | None = None
    home_shares: float = 0.0
    home_price: float = 0.0
    yard_shares: float = 0.0  # what just holding SPY from the same moment would own
    positions: list[Position] = Field(default_factory=list)
    trades: list[Trade] = Field(default_factory=list)
    curve: list[Point] = Field(default_factory=list)
    stopped: str = ""

    def equity(self) -> float:
        if self.started_at is None:
            return CAPITAL
        held = sum(p.quantity * p.price for p in self.positions)
        return self.home_shares * self.home_price + held

    def benchmark(self) -> float:
        return self.yard_shares * self.home_price if self.started_at else CAPITAL

    def active(self) -> float:
        return sum(p.quantity * p.price for p in self.positions)

    def mark(self, quote: Callable[[str], Quote | None], now: datetime) -> bool:
        """Take in new prices. True while SPY can be traded, without which nothing else can."""
        home = quote(HOME)
        for p in self.positions:
            if q := quote(p.symbol):
                p.price = q.price
        if home is None:
            return False
        self.home_price = home.price
        open_now = now - home.as_of <= FRESH
        if self.started_at is None and open_now:
            self.started_at = now
            self.home_shares = CAPITAL * (1 - COST) / home.price
            self.yard_shares = self.home_shares
        if self.started_at and (not self.curve or now - self.curve[-1].at >= _POINT_EVERY):
            self.curve.append(
                Point(at=now, equity=round(self.equity(), 2), benchmark=round(self.benchmark(), 2))
            )
            self.curve = self.curve[-4000:]
        return open_now and self.started_at is not None

    def buy(self, call: Call, price: float, now: datetime, *, trusted: bool) -> Trade | None:
        """Money for a call that has just started. Falls are not bet on: nothing is sold short."""
        if self.stopped or call.direction != "up" or call.symbol == HOME:
            return None
        if any(p.symbol == call.symbol for p in self.positions):
            return None
        worth = self.equity()
        if worth / self.benchmark() - 1 <= -BREAKER:
            self.stopped = f"It fell {BREAKER:.0%} behind just holding SPY, so it stopped buying"
            return None
        size = min(MOST_IN_ONE, STEP * call.strength * (TRUSTED if trusted else 1.0)) * worth
        size = min(size, MOST_ACTIVE * worth - self.active(), self.home_shares * self.home_price)
        if size < 1:
            return None
        self.home_shares -= size / self.home_price
        quantity = size * (1 - 2 * COST) / price  # SPY is sold first, and both trades cost
        self.positions.append(
            Position(
                call_id=call.id, symbol=call.symbol, quantity=quantity, paid=price, price=price,
                opened_at=now,
            )
        )  # fmt: skip
        return self._note(now, "buy", call.symbol, quantity, price, call.why)

    def sell(self, p: Position, price: float, now: datetime, why: str) -> Trade:
        self.positions.remove(p)
        got = p.quantity * price
        self.home_shares += got * (1 - 2 * COST) / self.home_price
        profit = got * (1 - COST) - p.quantity * p.paid
        return self._note(now, "sell", p.symbol, p.quantity, price, why, round(profit, 2))

    def _note(
        self, at: datetime, side: str, symbol: str, quantity: float, price: float, why: str,
        profit: float | None = None,
    ) -> Trade:  # fmt: skip
        trade = Trade(
            at=at, side=side, symbol=symbol, quantity=quantity, price=price,
            value=round(quantity * price, 2), why=why, profit=profit,
        )  # fmt: skip
        self.trades.append(trade)
        return trade
