"""Pure domain models for market, news, filing, macro, and universe data."""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator, model_validator


def ensure_utc(value: datetime) -> datetime:
    """Validate that a datetime is timezone-aware and normalize it to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamps must be timezone-aware UTC datetimes")
    return value.astimezone(UTC)


def compute_content_hash(*parts: str) -> str:
    """Compute a deterministic SHA-256 hex digest for deduplication and caching."""
    payload = "\x1f".join(parts).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


class AssetClass(StrEnum):
    """Supported asset classes."""

    EQUITY = "equity"
    ETF = "etf"
    CRYPTO = "crypto"
    MACRO = "macro"


class Timeframe(StrEnum):
    """Supported OHLCV bar timeframes."""

    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    M30 = "30m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"

    @property
    def duration(self) -> timedelta:
        """Exact bar duration used to derive conservative default known_time."""
        mapping: dict[Timeframe, timedelta] = {
            Timeframe.M1: timedelta(minutes=1),
            Timeframe.M5: timedelta(minutes=5),
            Timeframe.M15: timedelta(minutes=15),
            Timeframe.M30: timedelta(minutes=30),
            Timeframe.H1: timedelta(hours=1),
            Timeframe.H4: timedelta(hours=4),
            Timeframe.D1: timedelta(days=1),
        }
        return mapping[self]

    @property
    def bars_per_year_equity(self) -> int:
        """Approximate regular-session US equity bars per trading year."""
        mapping: dict[Timeframe, int] = {
            Timeframe.M1: 252 * 390,
            Timeframe.M5: 252 * 78,
            Timeframe.M15: 252 * 26,
            Timeframe.M30: 252 * 13,
            Timeframe.H1: 252 * 7,
            Timeframe.H4: 252 * 2,
            Timeframe.D1: 252,
        }
        return mapping[self]

    @property
    def bars_per_year_crypto(self) -> int:
        """Approximate 24/7 crypto bars per calendar year."""
        return int(timedelta(days=365) / self.duration)


class CorporateActionType(StrEnum):
    """Corporate action types affecting raw historical prices."""

    SPLIT = "split"
    REVERSE_SPLIT = "reverse_split"
    DIVIDEND = "dividend"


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


class CorporateAction(BaseModel):
    """Corporate action stored separately so raw bar history is never overwritten."""

    model_config = {"frozen": True}

    source: str = Field(min_length=1)
    symbol: str = Field(min_length=1)
    action_type: CorporateActionType
    ex_date: date
    event_time: datetime
    known_time: datetime
    split_ratio: float | None = Field(default=None, gt=0.0)
    cash_amount: float | None = Field(default=None, ge=0.0)
    currency: str = "USD"

    @field_validator("event_time", "known_time")
    @classmethod
    def _must_be_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @model_validator(mode="after")
    def _validate_action(self) -> CorporateAction:
        if self.known_time < self.event_time:
            raise ValueError("known_time cannot precede event_time")
        if (
            self.action_type in {CorporateActionType.SPLIT, CorporateActionType.REVERSE_SPLIT}
            and self.split_ratio is None
        ):
            raise ValueError("split_ratio is required for split/reverse_split actions")
        if self.action_type is CorporateActionType.DIVIDEND and self.cash_amount is None:
            raise ValueError("cash_amount is required for dividend actions")
        return self


class OrderBookLevel(BaseModel):
    """Single bid or ask level in a point-in-time order book snapshot."""

    model_config = {"frozen": True}

    price: float = Field(gt=0.0)
    size: float = Field(ge=0.0)


class OrderBookSnapshot(BaseModel):
    """Crypto or equity order book snapshot."""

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


class NewsItem(BaseModel):
    """Point-in-time news article linked to zero or more symbols."""

    model_config = {"frozen": True}

    source: str = Field(min_length=1)
    article_id: str = Field(min_length=1)
    symbol: str = Field(min_length=1)
    event_time: datetime
    known_time: datetime
    headline: str = Field(min_length=1)
    summary: str = ""
    url: str = ""
    publisher: str = ""
    content_hash: str = ""

    @field_validator("event_time", "known_time")
    @classmethod
    def _must_be_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @model_validator(mode="after")
    def _finalize(self) -> NewsItem:
        if self.known_time < self.event_time:
            raise ValueError("known_time cannot precede event_time")
        if not self.content_hash:
            digest = compute_content_hash(self.symbol, self.headline, self.summary, self.url)
            object.__setattr__(self, "content_hash", digest)
        return self


class FilingRecord(BaseModel):
    """SEC EDGAR filing metadata stamped with acceptance known_time."""

    model_config = {"frozen": True}

    source: str = "sec_edgar"
    symbol: str = Field(min_length=1)
    cik: str = Field(min_length=1)
    accession_number: str = Field(min_length=1)
    form_type: str = Field(min_length=1)
    event_time: datetime
    known_time: datetime
    filing_date: date
    report_date: date | None = None
    primary_document: str = ""
    url: str = ""

    @field_validator("event_time", "known_time")
    @classmethod
    def _must_be_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @model_validator(mode="after")
    def _validate_filing(self) -> FilingRecord:
        if self.known_time < self.event_time:
            raise ValueError("known_time cannot precede event_time")
        return self


class MacroObservation(BaseModel):
    """Point-in-time FRED/ALFRED macroeconomic observation."""

    model_config = {"frozen": True}

    source: str = "fred"
    series_id: str = Field(min_length=1)
    event_time: datetime
    known_time: datetime
    observation_date: date
    value: float

    @field_validator("event_time", "known_time")
    @classmethod
    def _must_be_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @model_validator(mode="after")
    def _validate_macro(self) -> MacroObservation:
        if self.known_time < self.event_time:
            raise ValueError("known_time cannot precede event_time")
        return self


class UniverseMember(BaseModel):
    """Historical index/universe membership interval stamped with known_time."""

    model_config = {"frozen": True}

    universe: str = Field(min_length=1)
    symbol: str = Field(min_length=1)
    asset_class: AssetClass
    start_date: date
    end_date: date | None = None
    known_time: datetime
    source: str = Field(min_length=1)
    survivorship_bias_free: bool = False

    @field_validator("known_time")
    @classmethod
    def _must_be_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @model_validator(mode="after")
    def _validate_dates(self) -> UniverseMember:
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date cannot precede start_date")
        return self
