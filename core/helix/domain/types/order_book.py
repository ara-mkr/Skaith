from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from helix.domain.types.time import ensure_utc


class OrderBookLevel(BaseModel):
    model_config = {"frozen": True}

    price: float = Field(gt=0.0)
    size: float = Field(ge=0.0)


class OrderBookSnapshot(BaseModel):
    model_config = {"frozen": True}

    source: str = Field(min_length=1)
    symbol: str = Field(min_length=1)
    event_time: datetime
    known_time: datetime
    bids: tuple[OrderBookLevel, ...]
    asks: tuple[OrderBookLevel, ...]

    @field_validator("event_time", "known_time")
    @classmethod
    def _must_be_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @model_validator(mode="after")
    def _validate_order_book(self) -> OrderBookSnapshot:
        if self.known_time < self.event_time:
            raise ValueError("known_time cannot precede event_time")
        return self

    @property
    def best_bid(self) -> float | None:
        return self.bids[0].price if self.bids else None

    @property
    def best_ask(self) -> float | None:
        return self.asks[0].price if self.asks else None

    @property
    def spread(self) -> float | None:
        if self.best_bid is None or self.best_ask is None:
            return None
        return self.best_ask - self.best_bid
