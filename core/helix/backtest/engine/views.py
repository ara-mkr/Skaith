from __future__ import annotations

import math
from datetime import datetime
from typing import TYPE_CHECKING

import numpy as np
import numpy.typing as npt
import polars as pl

from helix.domain.trading import (
    LookAheadError,
)
from helix.domain.types import ensure_utc

if TYPE_CHECKING:
    from helix.research.spec import LearnedRank
from helix.backtest.engine.matrix import _MarketMatrix


class BacktestBarSlice:
    """Fast read-only snapshot of bar `t` with look-ahead guard."""

    __slots__ = ("_matrix", "_t", "timestamp")

    def __init__(self, matrix: _MarketMatrix, t: int) -> None:
        self._matrix = matrix
        self._t = t
        self.timestamp = matrix.timestamps[t]

    def symbols(self) -> list[str]:
        row = self._matrix.closes[self._t]
        return [self._matrix.symbols[i] for i in np.flatnonzero(np.isfinite(row))]

    def open(self, symbol: str) -> float | None:
        idx = self._matrix.sym_to_idx.get(symbol)
        if idx is None:
            return None
        val = float(self._matrix.opens[self._t, idx])
        return val if math.isfinite(val) else None

    def close(self, symbol: str) -> float | None:
        idx = self._matrix.sym_to_idx.get(symbol)
        if idx is None:
            return None
        val = float(self._matrix.closes[self._t, idx])
        return val if math.isfinite(val) else None

    def volume(self, symbol: str) -> float | None:
        idx = self._matrix.sym_to_idx.get(symbol)
        if idx is None:
            return None
        val = float(self._matrix.volumes[self._t, idx])
        return val if math.isfinite(val) else None

    def bar_at_offset(self, symbol: str, offset: int) -> float | None:
        """Read historical close at `t + offset`; raises `LookAheadError` if `offset > 0`."""
        if offset > 0:
            raise LookAheadError(f"Look-ahead blocked: offset {offset} > 0 peeks into the future")
        target_t = self._t + offset
        if target_t < 0:
            return None
        idx = self._matrix.sym_to_idx.get(symbol)
        if idx is None:
            return None
        val = float(self._matrix.closes[target_t, idx])
        return val if math.isfinite(val) else None


class BacktestDataView:
    """Strict point-in-time data view backing `ctx.data.get(..., as_of=ctx.now)`."""

    __slots__ = ("_get_now", "_get_t", "_matrix")

    def __init__(
        self,
        matrix: _MarketMatrix,
        get_now: object,
        get_t: object,
    ) -> None:
        self._matrix = matrix
        self._get_now = get_now
        self._get_t = get_t

    @property
    def symbols(self) -> list[str]:
        return self._matrix.symbols

    def _row(self, as_of: datetime, ago: int) -> int:
        """Bar index for `as_of` minus `ago` closed bars, refusing anything in the future."""
        now: datetime = self._get_now()  # type: ignore[operator]
        t_idx: int = self._get_t()  # type: ignore[operator]
        if ensure_utc(as_of) > now or ago < 0:
            raise LookAheadError(
                f"Look-ahead blocked: as_of={as_of.isoformat()} ago={ago} ctx.now={now.isoformat()}"
            )
        while t_idx >= 0 and self._matrix.timestamps[t_idx] > ensure_utc(as_of):
            t_idx -= 1
        return t_idx - ago

    def feature(
        self, name: str, window: int, *, as_of: datetime, ago: int = 0
    ) -> npt.NDArray[np.float64]:
        """One row of a causal indicator, one value per symbol, as known at `as_of`."""
        row = self._row(as_of, ago)
        if row < 0:
            return np.full(len(self._matrix.symbols), np.nan)
        values: npt.NDArray[np.float64] = self._matrix.indicator(name, window)[row].copy()
        return values

    def learned_scores(
        self, params: LearnedRank, symbols: list[str], *, as_of: datetime
    ) -> npt.NDArray[np.float64]:
        """Walk-forward model scores as known at `as_of`."""
        row = self._row(as_of, 0)
        values: npt.NDArray[np.float64] = self._matrix.ranker(params, symbols)[row].copy()
        return values

    def previous_time(self) -> datetime | None:
        t_idx: int = self._get_t()  # type: ignore[operator]
        return self._matrix.timestamps[t_idx - 1] if t_idx > 0 else None

    def get(
        self,
        symbols: list[str],
        *,
        as_of: datetime,
        lookback: int | None = None,
    ) -> pl.DataFrame:
        now: datetime = self._get_now()  # type: ignore[operator]
        t_idx: int = self._get_t()  # type: ignore[operator]
        as_of_utc = ensure_utc(as_of)
        if as_of_utc > now:
            raise LookAheadError(
                f"Look-ahead blocked: as_of={as_of_utc.isoformat()} > ctx.now={now.isoformat()}"
            )

        # Find highest bar index whose timestamp <= as_of_utc and <= current t_idx.
        end_idx = t_idx
        while end_idx >= 0 and self._matrix.timestamps[end_idx] > as_of_utc:
            end_idx -= 1
        if end_idx < 0:
            return pl.DataFrame(
                schema={
                    "symbol": pl.String(),
                    "event_time": pl.Datetime("us", "UTC"),
                    "open": pl.Float64(),
                    "high": pl.Float64(),
                    "low": pl.Float64(),
                    "close": pl.Float64(),
                    "volume": pl.Float64(),
                }
            )

        start_idx = max(0, end_idx - lookback + 1) if lookback is not None and lookback > 0 else 0
        ts_slice = self._matrix.timestamps[start_idx : end_idx + 1]

        chunks: list[pl.DataFrame] = []
        for sym in symbols:
            idx = self._matrix.sym_to_idx.get(sym)
            if idx is None:
                continue
            c_col = self._matrix.closes[start_idx : end_idx + 1, idx]
            valid = np.flatnonzero(np.isfinite(c_col))
            if valid.size == 0:
                continue
            chunks.append(
                pl.DataFrame(
                    {
                        "symbol": [sym] * int(valid.size),
                        "event_time": [ts_slice[int(i)] for i in valid],
                        "open": self._matrix.opens[start_idx : end_idx + 1, idx][valid],
                        "high": self._matrix.highs[start_idx : end_idx + 1, idx][valid],
                        "low": self._matrix.lows[start_idx : end_idx + 1, idx][valid],
                        "close": c_col[valid],
                        "volume": self._matrix.volumes[start_idx : end_idx + 1, idx][valid],
                    }
                )
            )
        if not chunks:
            return pl.DataFrame(
                schema={
                    "symbol": pl.String(),
                    "event_time": pl.Datetime("us", "UTC"),
                    "open": pl.Float64(),
                    "high": pl.Float64(),
                    "low": pl.Float64(),
                    "close": pl.Float64(),
                    "volume": pl.Float64(),
                }
            )
        return pl.concat(chunks, how="vertical").sort(["event_time", "symbol"])
