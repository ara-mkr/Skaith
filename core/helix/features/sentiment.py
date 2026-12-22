"""Point-in-time AI sentiment feature join helpers (fed by Phase 5 analysts)."""

from __future__ import annotations

from datetime import datetime

import polars as pl


def latest_sentiment_as_of(
    sentiment_df: pl.DataFrame | None,
    symbol: str,
    *,
    as_of: datetime,
) -> float:
    """Return latest relevance-weighted sentiment score known at or before `as_of`."""
    if sentiment_df is None or sentiment_df.is_empty():
        return 0.0
    sub = sentiment_df.filter((pl.col("symbol") == symbol) & (pl.col("known_time") <= as_of)).sort(
        "known_time"
    )
    if sub.is_empty():
        return 0.0
    row = sub.tail(1).to_dicts()[0]
    score = float(row.get("sentiment", 0.0))
    relevance = float(row.get("relevance", 1.0))
    return max(-1.0, min(1.0, score * max(0.0, min(1.0, relevance))))
