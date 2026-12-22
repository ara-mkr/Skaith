"""Causal indicator arrays over a (time, symbol) panel.

Every function here may only use rows `<= t` to produce row `t`. The backtest engine computes each
array once and hands strategies a single row through a guarded accessor. The property test
`test_features_never_change_when_future_bars_are_removed` checks causality for every indicator.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Literal

import numpy as np
import numpy.typing as npt

Array = npt.NDArray[np.float64]
IndicatorName = Literal[
    "price",
    "sma",
    "ema",
    "highest",
    "lowest",
    "rsi",
    "zscore",
    "roc",
    "volatility",
    "atr_pct",
    "ibs",
    "drawdown",
    "volume_ratio",
]

# Indicators measured in price units can only be compared with each other; everything else is a
# pure number. Keeping the two apart makes rules immune to dividend and split adjustment.
PRICE_LEVEL: frozenset[str] = frozenset({"price", "sma", "ema", "highest", "lowest"})
NEEDS_WINDOW: frozenset[str] = frozenset(
    {
        "sma",
        "ema",
        "highest",
        "lowest",
        "rsi",
        "zscore",
        "roc",
        "volatility",
        "atr_pct",
        "drawdown",
        "volume_ratio",
    }
)


def forward_fill(values: Array) -> Array:
    """Carry the last known value forward down each column (leading NaNs stay NaN)."""
    idx = np.where(np.isfinite(values), np.arange(values.shape[0])[:, None], 0)
    np.maximum.accumulate(idx, axis=0, out=idx)
    return np.asarray(np.take_along_axis(values, idx, axis=0), dtype=np.float64)


def _windows(values: Array, window: int) -> Array:
    return np.lib.stride_tricks.sliding_window_view(values, window, axis=0)


def _pad(core: Array, n_rows: int) -> Array:
    out = np.full((n_rows, core.shape[1]), np.nan)
    if core.shape[0]:
        out[n_rows - core.shape[0] :] = core
    return out


def _rolling(values: Array, window: int, fn: Callable[[Array], Array]) -> Array:
    if values.shape[0] < window:
        return np.full(values.shape, np.nan)
    return _pad(fn(_windows(values, window)), values.shape[0])


def _smooth(values: Array, alpha: float, seed_window: int) -> Array:
    """Exponential smoothing seeded with the simple mean of the first full window per column."""
    n_t, n_s = values.shape
    out = np.full((n_t, n_s), np.nan)
    state = np.full(n_s, np.nan)
    seen = np.zeros(n_s)
    acc = np.zeros(n_s)
    for t in range(n_t):
        row = values[t]
        ok = np.isfinite(row)
        started = np.isfinite(state)
        state = np.where(started & ok, state + alpha * (row - state), state)
        filling = ok & ~started
        acc = np.where(filling, acc + row, acc)
        seen = np.where(filling, seen + 1, seen)
        state = np.where(filling & (seen >= seed_window), acc / np.maximum(seen, 1), state)
        out[t] = state
    return out


def compute_indicator(
    name: str,
    window: int,
    *,
    highs: Array,
    lows: Array,
    closes: Array,
    volumes: Array,
    bars_per_year: int,
) -> Array:
    """Return the `(time, symbol)` array for one indicator. NaN means "not known yet"."""
    n_t = closes.shape[0]
    with np.errstate(divide="ignore", invalid="ignore"):
        if name == "price":
            return closes
        if name == "sma":
            return _rolling(closes, window, lambda w: w.mean(axis=-1))
        if name == "ema":
            return _smooth(closes, 2.0 / (window + 1.0), window)
        if name in {"highest", "lowest"}:
            # Prior `window` bars, excluding the current one, so a breakout is `price > highest`.
            src = highs if name == "highest" else lows
            core = _rolling(
                src, window, (lambda w: w.max(-1)) if name == "highest" else (lambda w: w.min(-1))
            )
            return np.vstack([np.full((1, closes.shape[1]), np.nan), core[:-1]])
        if name == "roc":
            out = np.full(closes.shape, np.nan)
            if n_t > window:
                out[window:] = closes[window:] / closes[:-window] - 1.0
            return out
        if name == "rsi":
            diff = np.vstack([np.full((1, closes.shape[1]), np.nan), np.diff(closes, axis=0)])
            up = _smooth(
                np.where(np.isfinite(diff), np.maximum(diff, 0), np.nan), 1 / window, window
            )
            dn = _smooth(
                np.where(np.isfinite(diff), np.maximum(-diff, 0), np.nan), 1 / window, window
            )
            total = up + dn
            return np.where(
                total > 1e-12, 100.0 * up / total, np.where(np.isfinite(total), 50.0, np.nan)
            )
        if name == "zscore":
            mean = _rolling(closes, window, lambda w: w.mean(axis=-1))
            std = _rolling(closes, window, lambda w: w.std(axis=-1, ddof=1))
            return np.where(
                std > 1e-12 * np.abs(mean),
                (closes - mean) / std,
                np.where(np.isfinite(std), 0.0, np.nan),
            )
        if name == "volatility":
            rets = np.vstack(
                [np.full((1, closes.shape[1]), np.nan), np.diff(np.log(closes), axis=0)]
            )
            return _rolling(rets, window, lambda w: w.std(axis=-1, ddof=1)) * math.sqrt(
                bars_per_year
            )
        if name == "atr_pct":
            prev = np.vstack([np.full((1, closes.shape[1]), np.nan), closes[:-1]])
            tr = np.maximum(highs - lows, np.maximum(np.abs(highs - prev), np.abs(lows - prev)))
            return _rolling(tr, window, lambda w: w.mean(axis=-1)) / closes
        if name == "ibs":
            rng = highs - lows
            return np.where(
                rng > 1e-12, (closes - lows) / rng, np.where(np.isfinite(rng), 0.5, np.nan)
            )
        if name == "drawdown":
            return closes / _rolling(closes, window, lambda w: w.max(axis=-1)) - 1.0
        if name == "volume_ratio":
            avg = _rolling(volumes, window, lambda w: w.mean(axis=-1))
            return np.where(avg > 0.0, volumes / avg, np.nan)
    raise ValueError(f"Unknown indicator: {name}")
