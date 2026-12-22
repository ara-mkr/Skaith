from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from helix.domain.types.enums import AssetClass
from helix.domain.types.time import ensure_utc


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
