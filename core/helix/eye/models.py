from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

CallState = Literal["waiting", "open", "scored", "dropped"]


class Guess(BaseModel):
    """What a model may say about one headline."""

    item: int = Field(ge=1, description="Number of the headline it comes from")
    symbol: str = Field(max_length=12, description="US stock or fund ticker, or BTC/USD")
    direction: Literal["up", "down"]
    days: int = Field(ge=1, le=20, description="Trading days until it should show")
    strength: int = Field(ge=1, le=5)
    why: str = Field(max_length=300)


class Reading(BaseModel):
    calls: list[Guess] = Field(default_factory=list, max_length=8)


class Call(BaseModel):
    """One prediction. Nothing in it is rewritten after the price it starts from is known."""

    id: str
    source: str
    item_id: str
    title: str
    url: str = ""
    symbol: str
    benchmark: str
    direction: Literal["up", "down"]
    days: int
    strength: int
    why: str
    model: str
    made_at: datetime
    state: CallState = "waiting"
    started_at: datetime | None = None
    price: float | None = None
    benchmark_price: float | None = None
    due_at: datetime | None = None
    ended_at: datetime | None = None
    end_price: float | None = None
    end_benchmark_price: float | None = None
    edge: float | None = None  # what the call made over its benchmark, after costs
    note: str = ""


class SourceState(BaseModel):
    last_read: datetime | None = None
    problem: str = ""
    items: int = 0


class State(BaseModel):
    on: bool = False
    last_thought: datetime | None = None
    sources: dict[str, SourceState] = Field(default_factory=dict)
