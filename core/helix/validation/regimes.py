"""Market regime breakdown (bull/bear/sideways and high_vol/low_vol)."""

from __future__ import annotations

import math

import numpy as np
import numpy.typing as npt
from pydantic import BaseModel


class RegimeStats(BaseModel):
    """Performance statistics inside a single market regime."""

    regime: str
    bars: int
    annual_return: float
    annual_volatility: float
    sharpe: float
    max_drawdown: float


def _regime_metrics(
    regime: str,
    strat_returns: npt.NDArray[np.float64],
    bars_per_year: int,
) -> RegimeStats:
    n = int(strat_returns.size)
    if n == 0:
        return RegimeStats(
            regime=regime,
            bars=0,
            annual_return=0.0,
            annual_volatility=0.0,
            sharpe=0.0,
            max_drawdown=0.0,
        )
    mean_r = float(np.mean(strat_returns))
    std_r = float(np.std(strat_returns, ddof=1)) if n > 1 else 0.0
    sharpe = (mean_r / std_r) * math.sqrt(bars_per_year) if std_r > 1e-12 else 0.0
    eq = np.cumprod(1.0 + strat_returns)
    peaks = np.maximum.accumulate(eq)
    max_dd = float(np.min(eq / peaks - 1.0))
    return RegimeStats(
        regime=regime,
        bars=n,
        annual_return=mean_r * bars_per_year,
        annual_volatility=std_r * math.sqrt(bars_per_year),
        sharpe=sharpe,
        max_drawdown=max_dd,
    )


def analyze_regimes(
    strategy_returns: npt.NDArray[np.float64],
    benchmark_returns: npt.NDArray[np.float64],
    *,
    trend_window: int = 60,
    vol_window: int = 20,
    sideways_band_annual: float = 0.05,
    bars_per_year: int = 252,
) -> dict[str, RegimeStats]:
    """Break strategy returns down by backward-looking trend and volatility regimes."""
    n = min(int(strategy_returns.size), int(benchmark_returns.size))
    s_ret = strategy_returns[:n]
    b_ret = benchmark_returns[:n]
    if n < max(trend_window, vol_window) + 1:
        return {}

    band_bar = sideways_band_annual / bars_per_year
    trend_labels: list[str] = []
    rolling_vols: list[float] = []
    for t in range(n):
        t_lo = max(0, t - trend_window)
        v_lo = max(0, t - vol_window)
        avg_b = float(np.mean(b_ret[t_lo:t])) if t > t_lo else 0.0
        if avg_b > band_bar:
            trend_labels.append("bull")
        elif avg_b < -band_bar:
            trend_labels.append("bear")
        else:
            trend_labels.append("sideways")
        window_slice = b_ret[v_lo:t]
        rolling_vols.append(float(np.std(window_slice, ddof=1)) if window_slice.size > 1 else 0.0)

    median_vol = float(np.median(rolling_vols[vol_window:]))
    vol_labels = ["high_vol" if v >= median_vol else "low_vol" for v in rolling_vols]

    out: dict[str, RegimeStats] = {}
    for label in ("bull", "bear", "sideways"):
        mask = np.array([lbl == label for lbl in trend_labels], dtype=bool)
        out[label] = _regime_metrics(label, s_ret[mask], bars_per_year)
    for label in ("high_vol", "low_vol"):
        mask = np.array([lbl == label for lbl in vol_labels], dtype=bool)
        out[label] = _regime_metrics(label, s_ret[mask], bars_per_year)
    return out
