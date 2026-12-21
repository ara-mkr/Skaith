"""Cross-sectional ranking and sector-neutralization utilities."""

from __future__ import annotations

import numpy as np


def cross_sectional_zscore(scores: dict[str, float]) -> dict[str, float]:
    """Normalize a cross-section of symbol scores to mean 0, std 1."""
    if len(scores) < 2:
        return dict.fromkeys(scores, 0.0)
    vals = np.array(list(scores.values()), dtype=np.float64)
    std = float(np.std(vals, ddof=1))
    if std <= 1e-12:
        return dict.fromkeys(scores, 0.0)
    mean = float(np.mean(vals))
    return {sym: float((val - mean) / std) for sym, val in scores.items()}


def cross_sectional_rank(scores: dict[str, float]) -> dict[str, float]:
    """Percentile rank in [0, 1] across symbols (higher score -> closer to 1)."""
    n = len(scores)
    if n == 0:
        return {}
    if n == 1:
        only_sym = next(iter(scores))
        return {only_sym: 0.5}
    ordered = sorted(scores.items(), key=lambda kv: kv[1])
    return {sym: idx / (n - 1) for idx, (sym, _) in enumerate(ordered)}


def sector_neutralize(
    scores: dict[str, float],
    sector_map: dict[str, str],
) -> dict[str, float]:
    """Demean scores within each sector so sector bets cancel out."""
    buckets: dict[str, list[tuple[str, float]]] = {}
    for sym, val in scores.items():
        sector = sector_map.get(sym, "UNKNOWN")
        buckets.setdefault(sector, []).append((sym, val))

    neutral: dict[str, float] = {}
    for members in buckets.values():
        mean = sum(val for _, val in members) / len(members)
        for sym, val in members:
            neutral[sym] = val - mean
    return neutral
