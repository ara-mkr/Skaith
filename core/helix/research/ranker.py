"""Walk-forward gradient-boosted ranking of symbols by expected relative return.

Leakage rules, enforced by construction:
- A model used at bar `t` is trained only on labels that were fully realised by its training date
  (`label end <= training date`), so the last `horizon` rows are purged.
- Retraining dates are anchored to the start of the data, never to its end, so adding or removing
  future bars cannot change any past score.
"""

from __future__ import annotations

from typing import Any

import lightgbm as lgb
import numpy as np
import numpy.typing as npt

from helix.features.panel import compute_indicator

Array = npt.NDArray[np.float64]

FEATURES: tuple[tuple[str, int], ...] = (
    ("roc", 5),
    ("roc", 21),
    ("roc", 63),
    ("roc", 126),
    ("roc", 252),
    ("volatility", 20),
    ("volatility", 60),
    ("rsi", 14),
    ("zscore", 20),
    ("drawdown", 252),
    ("volume_ratio", 20),
)
_PARAMS: dict[str, Any] = {
    "objective": "regression",
    "learning_rate": 0.05,
    "num_leaves": 7,
    "min_data_in_leaf": 200,
    "feature_fraction": 0.7,
    "bagging_fraction": 0.7,
    "bagging_freq": 1,
    "lambda_l2": 5.0,
    "seed": 7,
    "deterministic": True,
    "force_row_wise": True,
    "num_threads": 1,
    "verbose": -1,
}
_ROUNDS = 80


def _demean(values: Array) -> Array:
    """Subtract the cross-sectional mean: the model learns who beats whom, not market direction."""
    count = np.isfinite(values).sum(axis=1, keepdims=True)
    total = np.nansum(values, axis=1, keepdims=True)
    return np.asarray(values - np.where(count > 0, total / np.maximum(count, 1), np.nan))


def walk_forward_scores(
    *,
    highs: Array,
    lows: Array,
    closes: Array,
    volumes: Array,
    bars_per_year: int,
    horizon: int,
    train_bars: int,
    retrain_every: int,
) -> Array:
    """Return `(time, symbol)` scores. Rows before the first trained model are NaN."""
    n_t, n_s = closes.shape
    layers = [
        compute_indicator(
            name,
            window,
            highs=highs,
            lows=lows,
            closes=closes,
            volumes=volumes,
            bars_per_year=bars_per_year,
        )
        for name, window in FEATURES
    ]
    # Raw value plus its cross-sectional deviation on the same day.
    cube = np.stack([*layers, *(_demean(x) for x in layers)], axis=-1)
    forward = np.full((n_t, n_s), np.nan)
    if n_t > horizon:
        forward[:-horizon] = closes[horizon:] / closes[:-horizon] - 1.0
    label = _demean(forward)
    ready = np.isfinite(cube[..., 4])  # the longest momentum feature exists

    scores = np.full((n_t, n_s), np.nan)
    first = train_bars + horizon + 252
    for start in range(first, n_t, retrain_every):
        last_label_row = start - horizon  # label for this row ends exactly at `start`
        rows = slice(max(0, last_label_row - train_bars + 1), last_label_row + 1)
        x, y = cube[rows], label[rows]
        mask = ready[rows] & np.isfinite(y)
        if mask.sum() < 1000:
            continue
        low, high = np.quantile(y[mask], [0.01, 0.99])
        data = lgb.Dataset(x[mask], label=np.clip(y[mask], low, high), free_raw_data=True)
        model = lgb.train(_PARAMS, data, num_boost_round=_ROUNDS)
        out = slice(start, min(start + retrain_every, n_t))
        usable = ready[out]
        if usable.any():
            block = scores[out]
            block[usable] = np.asarray(model.predict(cube[out][usable], num_threads=1))
            scores[out] = block
    return scores
