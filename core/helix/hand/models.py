"""What a hand-run account holds, and what a person can ask of it."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from helix.data.history import normalize_symbol
from helix.spaces.desk import EquityPoint

Side = Literal["buy", "sell"]
Reason = Literal["you", "stop", "target"]


class Ticket(BaseModel):
    """One order as the person filled it in. The same shape is checked, shown and sent."""

    symbol: str
    side: Side
    quantity: float = Field(gt=0.0, le=1e9, allow_inf_nan=False)
    stop: float | None = Field(default=None, gt=0.0, allow_inf_nan=False)
    target: float | None = Field(default=None, gt=0.0, allow_inf_nan=False)

    @field_validator("symbol")
    @classmethod
    def _symbol(cls, value: str) -> str:
        return normalize_symbol(value)


class Exits(BaseModel):
    """Where an open position should be sold. None takes the order away."""

    stop: float | None = Field(default=None, gt=0.0, allow_inf_nan=False)
    target: float | None = Field(default=None, gt=0.0, allow_inf_nan=False)


class Warning(BaseModel):
    """Something the person must see before going ahead. It never blocks them."""

    id: str
    level: Literal["caution", "high"]
    title: str
    text: str


class Position(BaseModel):
    quantity: float
    average_price: float
    opened_at: datetime
    stop: float | None = None
    target: float | None = None
    exits_set_at: datetime


class HandOrder(BaseModel):
    id: str
    symbol: str
    side: Side
    quantity: float
    stop: float | None = None
    target: float | None = None
    decided_at: datetime
    decision_price: float
    warnings: list[str] = Field(default_factory=list)
    note: str = "Waiting for the next price"


class HandFill(BaseModel):
    id: str
    symbol: str
    side: Side
    quantity: float
    price: float
    cost: float
    filled_at: datetime
    decided_at: datetime
    decision_price: float
    reason: Reason = "you"
    stop: float | None = None
    target: float | None = None
    warnings: list[str] = Field(default_factory=list)
    equity: float = Field(description="Account value just before this fill")


class HandEvent(BaseModel):
    at: datetime
    text: str


class HandAccount(BaseModel):
    """Everything needed to carry on after a restart."""

    capital: float
    cash: float
    created_at: datetime
    positions: dict[str, Position] = Field(default_factory=dict)
    orders: list[HandOrder] = Field(default_factory=list)
    fills: list[HandFill] = Field(default_factory=list)
    events: list[HandEvent] = Field(default_factory=list)
    prices: dict[str, float] = Field(default_factory=dict)
    equity: list[EquityPoint] = Field(default_factory=list)
    day: str = ""
    day_start: float = 0.0

    def value(self) -> float:
        return self.cash + sum(
            p.quantity * self.prices.get(s, p.average_price) for s, p in self.positions.items()
        )
