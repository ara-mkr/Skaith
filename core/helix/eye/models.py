from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

CallState = Literal["waiting", "open", "scored", "dropped"]


class Spotted(BaseModel):
    """What a model notes about one headline worth keeping."""

    item: int = Field(ge=1, description="Number of the headline")
    symbols: list[str] = Field(
        default_factory=list, max_length=4, description="Tickers it could touch, if sure"
    )
    theme: str = Field(
        max_length=40, description="Two or three plain words, e.g. data center power"
    )
    lean: int = Field(ge=-2, le=2, description="Bad to good for those tickers, 0 if unclear")
    note: str = Field(max_length=160)


class Sifted(BaseModel):
    clues: list[Spotted] = Field(default_factory=list, max_length=40)


class Guess(BaseModel):
    """One prediction, and the clues it stands on."""

    clues: list[int] = Field(min_length=1, max_length=8, description="Numbers of the clues used")
    pattern: str = Field(max_length=80, description="What the clues add up to, in a few words")
    symbol: str = Field(max_length=12, description="US stock or fund ticker, or BTC/USD")
    direction: Literal["up", "down"]
    days: int = Field(ge=1, le=20, description="Trading days until it should show")
    strength: int = Field(ge=1, le=5)
    why: str = Field(max_length=300)


class Reading(BaseModel):
    calls: list[Guess] = Field(default_factory=list, max_length=8)


class Clue(BaseModel):
    """A headline that may matter, kept for two weeks so that later ones can join it."""

    item_id: str
    source: str
    title: str
    url: str = ""
    symbols: list[str]
    theme: str
    lean: int
    note: str
    seen_at: datetime


class Proof(BaseModel):
    source: str
    title: str
    url: str = ""


class Call(BaseModel):
    """One prediction. Nothing in it is rewritten after the price it starts from is known."""

    id: str
    proof: list[Proof]
    pattern: str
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
    clues: int = 0


class State(BaseModel):
    on: bool = False
    trades: bool = True  # with simulated money; there is no other kind here
    last_thought: datetime | None = None
    sources: dict[str, SourceState] = Field(default_factory=dict)
