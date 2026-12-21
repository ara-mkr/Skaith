"""Sizing and probabilities, computed from rehearsals rather than from the winning backtest.

A winner's own backtest is the most flattering number available, because it was picked for being the
best. The rehearsal's returns were earned by picks made without knowing what came next, so they are
the fairer base. Even those get half their average gain removed here: ideas written by a model that
has read about the past, and prices of assets known to have survived, both flatter history.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np
import numpy.typing as npt

from helix.missions.models import Odds

Array = npt.NDArray[np.float64]
HAIRCUT = 0.5
DAYS = 252
_PATHS = 4000
_BLOCK = 21


@dataclass(frozen=True, slots=True)
class Track:
    """Daily returns of one strategy's rehearsal."""

    dates: list[datetime]
    returns: list[float]


def align(tracks: list[Track]) -> Array:
    """Rows are trading days every track shares; weekend crypto moves fold into the next one."""
    if not tracks:
        return np.zeros((0, 0))
    shared = sorted(set.intersection(*({d.date() for d in t.dates} for t in tracks)))
    if len(shared) < 2:
        return np.zeros((0, len(tracks)))
    columns = []
    for t in tracks:
        value = np.cumprod(1.0 + np.asarray(t.returns, dtype=np.float64))
        by_day = {d.date(): v for d, v in zip(t.dates, value, strict=True)}
        level = np.array([by_day[d] for d in shared])
        columns.append(level[1:] / level[:-1] - 1.0)
    return np.column_stack(columns)


def risk_weights(returns: Array, target_volatility: float | None) -> Array:
    """Share of the pot per strategy: equal risk each, scaled down to the target. No borrowing."""
    count = returns.shape[1]
    if count == 0:
        return np.zeros(0)
    if returns.shape[0] < 60:
        weights = np.full(count, 1.0 / count)
    else:
        vol = np.maximum(returns.std(axis=0, ddof=1), 1e-4)  # a strategy that sat in cash has none
        weights = (1.0 / vol) / (1.0 / vol).sum()
    if target_volatility is not None and returns.shape[0] >= 60:
        mix = float((returns @ weights).std(ddof=1) * np.sqrt(DAYS))
        if mix > 0:
            weights = weights * min(1.0, target_volatility / mix)
    return np.asarray(weights, dtype=np.float64)


def year_ahead(
    returns: Array, weights: Array, *, value: float, floor_value: float, seed: int = 7
) -> Odds | None:
    """Reshuffle history in month-long blocks into thousands of possible next years."""
    if returns.shape[0] < DAYS or weights.size == 0 or value <= 0:
        return None
    mix = returns @ weights
    mix = mix - HAIRCUT * max(float(mix.mean()), 0.0)
    n = mix.size
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, n, size=(_PATHS, DAYS // _BLOCK))
    index = (starts[:, :, None] + np.arange(_BLOCK)) % n
    paths = np.cumprod(1.0 + mix[index.reshape(_PATHS, DAYS)], axis=1)
    dead = (paths * value <= floor_value).any(axis=1)
    # A space that is shut down stays where it stopped; it does not get to recover on paper.
    first = np.argmax(paths * value <= floor_value, axis=1)
    for row in np.flatnonzero(dead):
        paths[row, first[row] :] = paths[row, first[row]]
    end = paths[:, -1]
    months = np.arange(_BLOCK - 1, DAYS, _BLOCK)
    bands = np.percentile(paths[:, months], [5, 25, 50, 75, 95], axis=0)
    fan = [{"month": 0.0, "p05": 1.0, "p25": 1.0, "p50": 1.0, "p75": 1.0, "p95": 1.0}] + [
        {
            "month": float(i + 1),
            **{
                k: round(float(bands[j, i]), 4)
                for j, k in enumerate(("p05", "p25", "p50", "p75", "p95"))
            },
        }
        for i in range(months.size)
    ]
    low, middle, high = np.percentile(end, [5, 50, 95])
    return Odds(
        shut_down=float(dead.mean()),
        lose_money=float((end < 1.0).mean()),
        double=float((paths >= 2.0).any(axis=1).mean()),
        low=float(low),
        middle=float(middle),
        high=float(high),
        fan=fan,
        exposure=float(weights.sum()),
        years_of_data=round(n / DAYS, 1),
    )
