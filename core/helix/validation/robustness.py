"""Monte Carlo bootstraps (trade & block) and +/-20% parameter perturbation checks."""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np
import numpy.typing as npt
from pydantic import BaseModel


class Percentiles(BaseModel):
    """Summary distribution percentiles."""

    p05: float
    p25: float
    p50: float
    p75: float
    p95: float


class MonteCarloResult(BaseModel):
    """Confidence bands from bootstrap resampling."""

    n_simulations: int
    total_return: Percentiles
    sharpe: Percentiles
    max_drawdown: Percentiles


def _percentiles(values: list[float]) -> Percentiles:
    arr = np.array(values, dtype=np.float64)
    p05, p25, p50, p75, p95 = np.percentile(arr, [5, 25, 50, 75, 95])
    return Percentiles(
        p05=float(p05), p25=float(p25), p50=float(p50), p75=float(p75), p95=float(p95)
    )


def _path_stats(rets: npt.NDArray[np.float64], bars_per_year: int) -> tuple[float, float, float]:
    equity = np.cumprod(1.0 + rets)
    total_ret = float(equity[-1] - 1.0) if equity.size else 0.0
    std = float(np.std(rets, ddof=1)) if rets.size > 1 else 0.0
    sharpe = (float(np.mean(rets)) / std) * math.sqrt(bars_per_year) if std > 1e-12 else 0.0
    peaks = np.maximum.accumulate(equity)
    max_dd = float(np.min(equity / peaks - 1.0)) if equity.size else 0.0
    return total_ret, sharpe, max_dd


def block_bootstrap_monte_carlo(
    returns: npt.NDArray[np.float64],
    *,
    block_size: int = 10,
    n_simulations: int = 500,
    bars_per_year: int = 252,
    seed: int = 42,
) -> MonteCarloResult:
    """Circular block bootstrap preserving serial correlation in returns."""
    n = int(returns.size)
    if n < 2:
        raise ValueError("Need at least 2 returns for bootstrap")
    bsize = max(1, min(block_size, n))
    rng = np.random.default_rng(seed)
    n_blocks = math.ceil(n / bsize)
    offsets = np.arange(bsize)

    tot_rets: list[float] = []
    sharpes: list[float] = []
    max_dds: list[float] = []
    for _ in range(n_simulations):
        starts = rng.integers(0, n, size=n_blocks)
        idx = (starts[:, None] + offsets[None, :]).ravel()[:n] % n
        tr, sr, dd = _path_stats(returns[idx], bars_per_year)
        tot_rets.append(tr)
        sharpes.append(sr)
        max_dds.append(dd)

    return MonteCarloResult(
        n_simulations=n_simulations,
        total_return=_percentiles(tot_rets),
        sharpe=_percentiles(sharpes),
        max_drawdown=_percentiles(max_dds),
    )


def trade_bootstrap_monte_carlo(
    trade_returns: npt.NDArray[np.float64],
    *,
    n_simulations: int = 500,
    trades_per_year: int = 50,
    seed: int = 42,
) -> MonteCarloResult:
    """IID trade-level bootstrap resampling closed trade percentage returns."""
    n = int(trade_returns.size)
    if n < 2:
        raise ValueError("Need at least 2 trades for bootstrap")
    rng = np.random.default_rng(seed)

    tot_rets: list[float] = []
    sharpes: list[float] = []
    max_dds: list[float] = []
    for _ in range(n_simulations):
        sampled = rng.choice(trade_returns, size=n, replace=True)
        tr, sr, dd = _path_stats(sampled, trades_per_year)
        tot_rets.append(tr)
        sharpes.append(sr)
        max_dds.append(dd)

    return MonteCarloResult(
        n_simulations=n_simulations,
        total_return=_percentiles(tot_rets),
        sharpe=_percentiles(sharpes),
        max_drawdown=_percentiles(max_dds),
    )


class PerturbationReport(BaseModel):
    """Parameter sensitivity result across +/-20% numeric perturbations."""

    baseline_sharpe: float
    perturbation_pct: float
    perturbed_sharpes: dict[str, float]
    median_perturbed_sharpe: float
    min_perturbed_sharpe: float
    passed: bool


def parameter_perturbation_check(
    params: dict[str, float | int],
    evaluator: Callable[[dict[str, float | int]], float],
    *,
    perturbation_pct: float = 0.20,
    min_retention_ratio: float = 0.50,
) -> PerturbationReport:
    """Perturb each numeric parameter by +/-`perturbation_pct` and verify stability."""
    baseline = float(evaluator(params))
    results: dict[str, float] = {}
    for key, val in params.items():
        if val == 0:
            continue
        for label, factor in (("minus", 1.0 - perturbation_pct), ("plus", 1.0 + perturbation_pct)):
            tweaked = dict(params)
            if isinstance(val, int):
                new_val = max(1, round(val * factor))
                if new_val == val:
                    new_val = max(1, val - 1 if label == "minus" else val + 1)
                tweaked[key] = new_val
            else:
                tweaked[key] = float(val * factor)
            results[f"{key}_{label}"] = float(evaluator(tweaked))

    if not results:
        return PerturbationReport(
            baseline_sharpe=baseline,
            perturbation_pct=perturbation_pct,
            perturbed_sharpes={},
            median_perturbed_sharpe=baseline,
            min_perturbed_sharpe=baseline,
            passed=baseline > 0.0,
        )

    vals = list(results.values())
    med = float(np.median(vals))
    mn = float(np.min(vals))
    passed = baseline > 0.0 and med >= baseline * min_retention_ratio and mn > 0.0
    return PerturbationReport(
        baseline_sharpe=baseline,
        perturbation_pct=perturbation_pct,
        perturbed_sharpes=results,
        median_perturbed_sharpe=med,
        min_perturbed_sharpe=mn,
        passed=passed,
    )
