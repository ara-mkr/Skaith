"""A replay world: the shipped desk and keeper, a fake clock, and data behind a date wall."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import polars as pl
from helix.data.history import (
    DataUnavailableError,
    HistoryMeta,
    HistoryStore,
    last_closed_session,
    normalize_symbol,
)

logging.getLogger("helix").setLevel(logging.ERROR)
Frames = Callable[[str], pl.DataFrame]


class WalledHistory(HistoryStore):
    """Serves only sessions closed at `clock()`. Same rule as the app, without the web request."""

    def __init__(self, data_dir: Path, frames: Frames, clock: Callable[[], datetime]) -> None:
        super().__init__(data_dir, clock=clock)
        self._frames = frames
        self._cut: dict[str, tuple[datetime, tuple[pl.DataFrame, HistoryMeta]]] = {}

    def get(self, symbol: str) -> tuple[pl.DataFrame, HistoryMeta]:
        sym = normalize_symbol(symbol)
        wall = last_closed_session(sym, self._clock())
        hit = self._cut.get(sym)
        if hit is not None and hit[0] == wall:
            return hit[1]
        f = self._frames(sym)
        f = f.filter(pl.col("event_time") <= wall)
        if f.height < 30:
            raise DataUnavailableError(f"Not enough price history for {sym} ({f.height} bars)")
        meta = HistoryMeta(
            symbol=sym, source="frozen", fetched_at=self._clock(),
            first_bar=f["event_time"][0], last_bar=f["event_time"][-1], rows=f.height,
            fingerprint=f"{sym}-{wall:%Y%m%d}",
        )  # fmt: skip
        self._cut[sym] = (wall, (f, meta))
        return f, meta


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)
