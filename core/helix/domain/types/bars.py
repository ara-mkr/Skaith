from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from helix.domain.types.enums import AssetClass, Timeframe
from helix.domain.types.time import ensure_utc


class Bar(BaseModel):
    """Raw OHLCV bar with strict point-in-time event_time and known_time."""

    model_config = {"frozen": True}

    source: str = Field(min_length=1)
    symbol: str = Field(min_length=1)
    timeframe: Timeframe
    asset_class: AssetClass = AssetClass.EQUITY
    event_time: datetime
    known_time: datetime
    open: float = Field(gt=0.0)
    high: float = Field(gt=0.0)
    low: float = Field(gt=0.0)
    close: float = Field(gt=0.0)
    volume: float = Field(ge=0.0)
    vwap: float | None = Field(default=None, gt=0.0)
    trade_count: int | None = Field(default=None, ge=0)

    @field_validator("event_time", "known_time")
    @classmethod
    def _must_be_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @model_validator(mode="after")
    def _validate_bar(self) -> Bar:
        if self.known_time < self.event_time:
            raise ValueError("known_time cannot precede event_time")
        if self.high < max(self.open, self.close):
            raise ValueError("high must be >= max(open, close)")
        if self.low > min(self.open, self.close):
            raise ValueError("low must be <= min(open, close)")
        if self.low > self.high:
            raise ValueError("low cannot exceed high")
        return self
