"""Volatility scaling and term-structure regime features."""

from __future__ import annotations


def vol_target_scale(
    realized_vol: float,
    *,
    target_vol: float = 0.12,
    max_scale: float = 2.0,
    min_vol_floor: float = 0.02,
) -> float:
    """Inverse-volatility position scaler capped at `max_scale`."""
    denom = max(realized_vol, min_vol_floor)
    return min(max_scale, max(0.0, target_vol / denom))


def vix_term_structure_scale(
    vix_front: float,
    vix_3m: float,
    *,
    backwardation_scale: float = 0.4,
    threshold: float = 1.0,
) -> float:
    """Scale down exposure when front-month VIX trades above 3-month VIX (backwardation)."""
    if vix_3m <= 0.0 or vix_front <= 0.0:
        return 1.0
    ratio = vix_front / vix_3m
    if ratio <= threshold:
        return 1.0
    excess = min(1.0, (ratio - threshold) / 0.25)
    return 1.0 - excess * (1.0 - backwardation_scale)
