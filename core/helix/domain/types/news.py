from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from helix.domain.types.time import compute_content_hash, ensure_utc


class NewsItem(BaseModel):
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
