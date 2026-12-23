from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from helix.domain.types.enums import CorporateActionType
from helix.domain.types.time import ensure_utc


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
