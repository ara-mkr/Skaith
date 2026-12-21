"""Ensemble combiner weighting strategies by OOS Sharpe + regime tilt, capped per strategy."""

from __future__ import annotations

from helix.domain.trading import Signal

DEFAULT_REGIME_TILTS: dict[str, dict[str, float]] = {
    "risk_on": {
        "ts_momentum": 1.2,
        "xs_momentum_12_1": 1.2,
        "crypto_momentum_carry": 1.1,
        "mean_reversion_rsi2": 1.0,
        "pairs_stat_arb": 0.9,
        "vol_overlay": 0.8,
    },
    "transitional": {
        "ts_momentum": 0.9,
        "xs_momentum_12_1": 0.9,
        "mean_reversion_rsi2": 1.1,
        "pairs_stat_arb": 1.2,
        "vol_overlay": 1.1,
        "crypto_momentum_carry": 0.6,
    },
    "risk_off": {
        "ts_momentum": 0.5,
        "xs_momentum_12_1": 0.4,
        "crypto_momentum_carry": 0.2,
        "mean_reversion_rsi2": 0.5,
        "pairs_stat_arb": 1.3,
        "vol_overlay": 1.4,
    },
}


def compute_ensemble_weights(
    oos_sharpes: dict[str, float],
    *,
    regime: str = "transitional",
    max_strategy_weight: float = 0.35,
    regime_tilts: dict[str, dict[str, float]] | None = None,
) -> dict[str, float]:
    """Compute normalized strategy weights from positive OOS Sharpe and regime tilt."""
    if not oos_sharpes:
        return {}
    tilts = (regime_tilts or DEFAULT_REGIME_TILTS).get(regime, {})
    raw: dict[str, float] = {}
    for name, sr in oos_sharpes.items():
        base = max(0.0, sr)
        tilt = tilts.get(name, 1.0)
        raw[name] = base * tilt

    total = sum(raw.values())
    if total <= 1e-12:
        # Equal-weight fallback if no strategy has positive OOS Sharpe yet.
        eq = min(max_strategy_weight, 1.0 / len(oos_sharpes))
        return dict.fromkeys(oos_sharpes, eq)

    # Iterative cap-and-renormalize so no strategy exceeds `max_strategy_weight`.
    weights = {k: v / total for k, v in raw.items()}
    for _ in range(len(weights) + 1):
        excess = 0.0
        uncapped: list[str] = []
        for k, w in weights.items():
            if w > max_strategy_weight:
                excess += w - max_strategy_weight
                weights[k] = max_strategy_weight
            elif w > 0.0:
                uncapped.append(k)
        if excess <= 1e-12 or not uncapped:
            break
        uncapped_sum = sum(weights[k] for k in uncapped)
        for k in uncapped:
            weights[k] += excess * (
                weights[k] / uncapped_sum if uncapped_sum > 0 else 1.0 / len(uncapped)
            )
    return weights


def combine_signals(
    signals_by_strategy: dict[str, list[Signal]],
    weights: dict[str, float],
) -> dict[str, float]:
    """Combine per-strategy signals into a weighted composite strength per symbol in [-1, 1]."""
    totals: dict[str, float] = {}
    for strat_name, sigs in signals_by_strategy.items():
        w = weights.get(strat_name, 0.0)
        if w <= 0.0:
            continue
        for sig in sigs:
            totals[sig.symbol] = totals.get(sig.symbol, 0.0) + w * sig.strength
    return {sym: max(-1.0, min(1.0, val)) for sym, val in totals.items()}
