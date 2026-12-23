from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from helix.domain.types.time import ensure_utc


class MacroObservation(BaseModel):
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
