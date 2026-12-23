from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import numpy as np
import numpy.typing as npt
import polars as pl

from helix.domain.types import ensure_utc
from helix.features.panel import compute_indicator, forward_fill
from helix.research.ranker import walk_forward_scores

if TYPE_CHECKING:
    from helix.research.spec import LearnedRank


@dataclass(slots=True)
class _MarketMatrix:
    timestamps: list[datetime]
    symbols: list[str]
    sym_to_idx: dict[str, int]
    opens: npt.NDArray[np.float64]
    highs: npt.NDArray[np.float64]
    lows: npt.NDArray[np.float64]
    closes: npt.NDArray[np.float64]
    volumes: npt.NDArray[np.float64]
    sigmas: npt.NDArray[np.float64]
    advs: npt.NDArray[np.float64]
    bars_per_year: int = 252
    filled: dict[str, npt.NDArray[np.float64]] = field(default_factory=dict)
    cache: dict[tuple[object, ...], npt.NDArray[np.float64]] = field(default_factory=dict)

    def _fill(self, name: str) -> npt.NDArray[np.float64]:
        if name not in self.filled:
            self.filled[name] = forward_fill(getattr(self, name))
        return self.filled[name]

    def indicator(self, name: str, window: int) -> npt.NDArray[np.float64]:
        """Full causal indicator array, computed once per panel."""
        key = (name, window)
        if key not in self.cache:
            self.cache[key] = compute_indicator(
                name,
                window,
                highs=self._fill("highs"),
                lows=self._fill("lows"),
                closes=self._fill("closes"),
                volumes=self._fill("volumes"),
                bars_per_year=self.bars_per_year,
            )
        return self.cache[key]

    def ranker(self, params: LearnedRank, symbols: list[str]) -> npt.NDArray[np.float64]:
        """Walk-forward model scores for `symbols`, NaN elsewhere."""
        key = ("ranker", params.horizon, params.train_bars, params.retrain_every, *symbols)
        if key not in self.cache:
            cols = [self.sym_to_idx[s] for s in symbols if s in self.sym_to_idx]
            scores = np.full(self.closes.shape, np.nan)
            scores[:, cols] = walk_forward_scores(
                highs=self._fill("highs")[:, cols],
                lows=self._fill("lows")[:, cols],
                closes=self._fill("closes")[:, cols],
                volumes=self._fill("volumes")[:, cols],
                bars_per_year=self.bars_per_year,
                horizon=params.horizon,
                train_bars=params.train_bars,
                retrain_every=params.retrain_every,
            )
            self.cache[key] = scores
        return self.cache[key]


def _prepare_market_matrix(
    bars: pl.DataFrame,
    *,
    vol_lookback: int,
    adv_lookback: int,
    bars_per_year: int = 252,
) -> _MarketMatrix:
    if bars.is_empty():
        raise ValueError("Cannot backtest an empty bars DataFrame")

    required = {"symbol", "event_time", "open", "high", "low", "close", "volume"}
    missing = required - set(bars.columns)
    if missing:
        raise ValueError(f"Bars DataFrame missing columns: {sorted(missing)}")

    # Ensure UTC event_time and sorted order.
    ev_col = bars["event_time"]
    if isinstance(ev_col.dtype, pl.Datetime) and ev_col.dtype.time_zone is None:
        bars = bars.with_columns(pl.col("event_time").dt.replace_time_zone("UTC"))
    elif isinstance(ev_col.dtype, pl.Datetime):
        bars = bars.with_columns(pl.col("event_time").dt.convert_time_zone("UTC"))

    ordered = bars.sort(["event_time", "symbol"])
    raw_timestamps = ordered["event_time"].unique(maintain_order=True).to_list()
    timestamps = [
        ensure_utc(ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts) for ts in raw_timestamps
    ]
    symbols = sorted(str(s) for s in ordered["symbol"].unique().to_list())
    sym_to_idx = {s: i for i, s in enumerate(symbols)}
    ts_to_idx = {ts: i for i, ts in enumerate(raw_timestamps)}

    n_t = len(timestamps)
    n_s = len(symbols)
    opens = np.full((n_t, n_s), np.nan, dtype=np.float64)
    highs = np.full((n_t, n_s), np.nan, dtype=np.float64)
    lows = np.full((n_t, n_s), np.nan, dtype=np.float64)
    closes = np.full((n_t, n_s), np.nan, dtype=np.float64)
    volumes = np.full((n_t, n_s), np.nan, dtype=np.float64)

    sym_indices = ordered["symbol"].replace_strict(sym_to_idx).to_numpy()
    # Map timestamps via join-free lookup on integer epoch microseconds.
    ev_list = ordered["event_time"].to_list()
    t_indices = np.fromiter((ts_to_idx[ts] for ts in ev_list), dtype=np.int64, count=len(ev_list))

    opens[t_indices, sym_indices] = ordered["open"].to_numpy()
    highs[t_indices, sym_indices] = ordered["high"].to_numpy()
    lows[t_indices, sym_indices] = ordered["low"].to_numpy()
    closes[t_indices, sym_indices] = ordered["close"].to_numpy()
    volumes[t_indices, sym_indices] = ordered["volume"].to_numpy()

    # Trailing volatility & ADV computed strictly backward (shifted by 1 bar!).
    sigmas = np.zeros((n_t, n_s), dtype=np.float64)
    advs = np.zeros((n_t, n_s), dtype=np.float64)

    if n_t > 1:
        with np.errstate(divide="ignore", invalid="ignore"):
            prev_c = closes[:-1]
            curr_c = closes[1:]
            log_ret = np.where((prev_c > 0.0) & (curr_c > 0.0), np.log(curr_c / prev_c), np.nan)
        csum_r = np.vstack([np.zeros((1, n_s)), np.cumsum(np.nan_to_num(log_ret), axis=0)])
        csum_r2 = np.vstack([np.zeros((1, n_s)), np.cumsum(np.nan_to_num(log_ret) ** 2, axis=0)])
        cnt_r = np.vstack(
            [np.zeros((1, n_s)), np.cumsum(np.isfinite(log_ret).astype(np.float64), axis=0)]
        )
        for t in range(2, n_t):
            lo_idx = max(0, t - 1 - vol_lookback)
            hi_idx = t - 1  # strictly prior bar close
            n_obs = cnt_r[hi_idx] - cnt_r[lo_idx]
            mean_r = np.where(
                n_obs > 1, (csum_r[hi_idx] - csum_r[lo_idx]) / np.maximum(n_obs, 1.0), 0.0
            )
            var_r = np.where(
                n_obs > 1,
                np.maximum(
                    0.0, (csum_r2[hi_idx] - csum_r2[lo_idx]) / np.maximum(n_obs, 1.0) - mean_r**2
                ),
                0.0,
            )
            sigmas[t] = np.sqrt(var_r)

        vol_clean = np.nan_to_num(volumes, nan=0.0)
        csum_v = np.vstack([np.zeros((1, n_s)), np.cumsum(vol_clean, axis=0)])
        cnt_v = np.vstack(
            [np.zeros((1, n_s)), np.cumsum(np.isfinite(volumes).astype(np.float64), axis=0)]
        )
        for t in range(1, n_t):
            lo_idx = max(0, t - adv_lookback)
            hi_idx = t  # strictly prior bars [t-adv_lookback, t)
            n_obs = cnt_v[hi_idx] - cnt_v[lo_idx]
            advs[t] = np.where(
                n_obs > 0, (csum_v[hi_idx] - csum_v[lo_idx]) / np.maximum(n_obs, 1.0), 0.0
            )

    return _MarketMatrix(
        timestamps=timestamps,
        symbols=symbols,
        sym_to_idx=sym_to_idx,
        opens=opens,
        highs=highs,
        lows=lows,
        closes=closes,
        volumes=volumes,
        sigmas=sigmas,
        advs=advs,
        bars_per_year=bars_per_year,
    )
