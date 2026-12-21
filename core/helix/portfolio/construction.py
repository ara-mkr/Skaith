"""Portfolio construction: vol targeting, risk parity, Kelly cap, exposure caps, rebalance bands."""

from __future__ import annotations


def vol_target_weights(
    weights: dict[str, float],
    portfolio_vol: float,
    *,
    target_vol: float = 0.12,
    max_leverage: float = 1.0,
    min_vol_floor: float = 0.02,
) -> dict[str, float]:
    """Scale portfolio weights to hit `target_vol` annual volatility without exceeding leverage."""
    if not weights:
        return {}
    scale = target_vol / max(portfolio_vol, min_vol_floor)
    gross = sum(abs(w) for w in weights.values())
    if gross <= 1e-12:
        return dict.fromkeys(weights, 0.0)
    capped_scale = min(scale, max_leverage / gross)
    return {sym: w * capped_scale for sym, w in weights.items()}


def risk_parity_weights(strategy_vols: dict[str, float]) -> dict[str, float]:
    """Inverse-volatility risk parity weights summing to 1.0 across strategies."""
    if not strategy_vols:
        return {}
    inv = {name: 1.0 / max(vol, 1e-6) for name, vol in strategy_vols.items()}
    total = sum(inv.values())
    return {name: val / total for name, val in inv.items()}


def fractional_kelly_cap(
    win_prob: float,
    win_loss_ratio: float,
    *,
    fraction: float = 0.25,
) -> float:
    """Fractional Kelly allocation strictly capped at `<= 0.25` (quarter-Kelly max)."""
    if win_prob <= 0.0 or win_prob >= 1.0 or win_loss_ratio <= 0.0:
        return 0.0
    full_kelly = win_prob - (1.0 - win_prob) / win_loss_ratio
    if full_kelly <= 0.0:
        return 0.0
    safe_fraction = min(0.25, max(0.0, fraction))
    return min(0.25, full_kelly * safe_fraction)


def apply_exposure_caps(
    weights: dict[str, float],
    *,
    sector_map: dict[str, str] | None = None,
    max_asset_weight: float = 0.20,
    max_sector_weight: float = 0.40,
) -> dict[str, float]:
    """Enforce per-asset and per-sector absolute gross weight caps."""
    capped = {sym: max(-max_asset_weight, min(max_asset_weight, w)) for sym, w in weights.items()}
    if not sector_map:
        return capped

    buckets: dict[str, list[str]] = {}
    for sym in capped:
        sector = sector_map.get(sym, "UNKNOWN")
        buckets.setdefault(sector, []).append(sym)

    for syms in buckets.values():
        sec_gross = sum(abs(capped[s]) for s in syms)
        if sec_gross > max_sector_weight and sec_gross > 0.0:
            scale = max_sector_weight / sec_gross
            for s in syms:
                capped[s] *= scale
    return capped


def apply_rebalance_band(
    current_weights: dict[str, float],
    target_weights: dict[str, float],
    *,
    band: float = 0.02,
) -> dict[str, float]:
    """Keep current weight when `|target - current| < band` to suppress noisy turnover."""
    symbols = set(current_weights.keys()) | set(target_weights.keys())
    out: dict[str, float] = {}
    for sym in symbols:
        cur = current_weights.get(sym, 0.0)
        tgt = target_weights.get(sym, 0.0)
        out[sym] = cur if abs(tgt - cur) < band else tgt
    return out
