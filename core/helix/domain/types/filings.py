from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from helix.domain.types.time import ensure_utc


class FilingRecord(BaseModel):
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
