"""Deflated Sharpe Ratio (DSR) and Probability of Backtest Overfitting (PBO / CSCV).

Pure NumPy + stdlib math implementation (no scipy dependency):
- Bailey & Lopez de Prado (2014), "The Deflated Sharpe Ratio"
- Bailey, Borwein, Lopez de Prado & Zhu (2015), "The Probability of Backtest Overfitting"
"""

from __future__ import annotations

import itertools
import math

import numpy as np
import numpy.typing as npt
from pydantic import BaseModel

_EULER_MASCHERONI = 0.5772156649015329


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_ppf(p: float) -> float:
    """Peter Acklam's rational approximation to the inverse standard normal CDF."""
    if not 0.0 < p < 1.0:
        raise ValueError(f"Probability must be in (0, 1), got {p}")

    a = (
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614716e01,
        2.506628277459239e00,
    )
    b = (
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.556989798598866e02,
        6.680131188771972e01,
        -1.328068155288572e01,
    )
    c = (
        -7.784894002430293e-03,
        -3.223964580411365e-01,
        -2.400758277161838e00,
        -2.549732539343734e00,
        4.374664141464968e00,
        2.938163982698783e00,
    )
    d = (
        7.784695709041462e-03,
        3.224671290700398e-01,
        2.445134137142996e00,
        3.754408661907416e00,
    )

    p_low = 0.02425
    p_high = 1.0 - p_low
    if p < p_low:
        q = math.sqrt(-2.0 * math.log(p))
        num = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q) + c[5]
        den = ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q) + 1.0
        return num / den
    if p <= p_high:
        q = p - 0.5
        r = q * q
        num = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
        den = (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r) + 1.0
        return num / den
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    num = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q) + c[5]
    den = ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q) + 1.0
    return -(num / den)


def sample_moments(returns: npt.NDArray[np.float64]) -> tuple[float, float, float]:
    """Return (non-annualized Sharpe, skewness, Pearson kurtosis) for a 1D return series."""
    n = returns.size
    if n < 3:
        return 0.0, 0.0, 3.0
    mean = float(np.mean(returns))
    std = float(np.std(returns, ddof=1))
    if std <= 1e-12:
        return 0.0, 0.0, 3.0
    sr = mean / std
    z = (returns - mean) / std
    skew = float(np.mean(z**3))
    kurt = float(np.mean(z**4))
    return sr, skew, kurt


def expected_max_sharpe(num_trials: int, var_sr: float) -> float:
    """Expected maximum Sharpe ratio across `num_trials` independent null strategies."""
    if num_trials <= 1 or var_sr <= 0.0:
        return 0.0
    n = float(num_trials)
    z1 = _norm_ppf(1.0 - 1.0 / n)
    z2 = _norm_ppf(1.0 - 1.0 / (n * math.e))
    return math.sqrt(var_sr) * ((1.0 - _EULER_MASCHERONI) * z1 + _EULER_MASCHERONI * z2)


def probabilistic_sharpe_ratio(
    observed_sr: float,
    benchmark_sr: float,
    n_obs: int,
    *,
    skewness: float = 0.0,
    kurtosis: float = 3.0,
) -> float:
    """Probability that the true SR exceeds `benchmark_sr` given finite non-normal returns."""
    if n_obs < 2:
        return 0.0
    denom_sq = 1.0 - skewness * observed_sr + ((kurtosis - 1.0) / 4.0) * (observed_sr**2)
    denom = math.sqrt(max(denom_sq, 1e-12) / (n_obs - 1))
    if denom <= 1e-12:
        return 1.0 if observed_sr > benchmark_sr else 0.0
    return _norm_cdf((observed_sr - benchmark_sr) / denom)


class DSRResult(BaseModel):
    """Deflated Sharpe Ratio diagnostic summary."""

    observed_sr_per_period: float
    expected_max_sr_per_period: float
    num_trials: int
    n_obs: int
    skewness: float
    kurtosis: float
    dsr: float


def deflated_sharpe_ratio(
    returns: npt.NDArray[np.float64],
    *,
    num_trials: int,
    trial_sr_variance: float | None = None,
) -> DSRResult:
    """Compute Deflated Sharpe Ratio on a 1D per-period return array.

    If `trial_sr_variance` is not supplied, falls back to the theoretical sampling
    variance `1 / (T - 1)` under the zero-mean null.
    """
    n_obs = int(returns.size)
    sr, skew, kurt = sample_moments(returns)
    var_sr = (
        trial_sr_variance
        if trial_sr_variance is not None and trial_sr_variance > 0.0
        else (1.0 / max(n_obs - 1, 1))
    )
    sr_star = expected_max_sharpe(max(1, num_trials), var_sr)
    dsr = probabilistic_sharpe_ratio(
        sr,
        sr_star,
        n_obs,
        skewness=skew,
        kurtosis=kurt,
    )
    return DSRResult(
        observed_sr_per_period=sr,
        expected_max_sr_per_period=sr_star,
        num_trials=max(1, num_trials),
        n_obs=n_obs,
        skewness=skew,
        kurtosis=kurt,
        dsr=dsr,
    )


class PBOResult(BaseModel):
    """Probability of Backtest Overfitting diagnostic summary."""

    pbo: float
    n_combinations: int
    n_blocks: int
    n_variants: int
    median_logit: float
    prob_loss_oos: float


def _col_sharpe(mat: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    means = np.mean(mat, axis=0)
    stds = np.std(mat, axis=0, ddof=1)
    return np.divide(means, stds, out=np.zeros_like(means), where=stds > 1e-12)


def probability_of_backtest_overfitting(
    returns_matrix: npt.NDArray[np.float64],
    *,
    n_blocks: int = 8,
) -> PBOResult:
    """Estimate PBO via Combinatorially Symmetric Cross-Validation (CSCV).

    `returns_matrix` has shape `(T, N_variants)`. `n_blocks` must be even and >= 4.
    """
    if returns_matrix.ndim != 2:
        raise ValueError("returns_matrix must be 2D with shape (T, N_variants)")
    n_t, n_variants = returns_matrix.shape
    if n_variants < 2:
        raise ValueError("Need at least 2 strategy variants to compute PBO")
    if n_blocks < 4 or n_blocks % 2 != 0:
        raise ValueError("n_blocks must be an even integer >= 4")
    if n_t < n_blocks * 2:
        raise ValueError("Not enough time steps for requested n_blocks")

    block_size = n_t // n_blocks
    trimmed = returns_matrix[: block_size * n_blocks]
    blocks = [trimmed[i * block_size : (i + 1) * block_size] for i in range(n_blocks)]
    half = n_blocks // 2
    all_idx = set(range(n_blocks))

    logits: list[float] = []
    oos_losses = 0
    for is_combo in itertools.combinations(range(n_blocks), half):
        is_set = set(is_combo)
        oos_combo = sorted(all_idx - is_set)
        is_mat = np.vstack([blocks[i] for i in is_combo])
        oos_mat = np.vstack([blocks[i] for i in oos_combo])

        is_sr = _col_sharpe(is_mat)
        oos_sr = _col_sharpe(oos_mat)
        best_j = int(np.argmax(is_sr))
        best_oos = float(oos_sr[best_j])
        if best_oos <= 0.0:
            oos_losses += 1

        # Rank of selected variant among all variants (1 = worst, N = best).
        rank = 1.0 + float(np.sum(oos_sr < best_oos)) + 0.5 * float(np.sum(oos_sr == best_oos) - 1)
        omega = min(max(rank / (n_variants + 1.0), 1e-6), 1.0 - 1e-6)
        logits.append(math.log(omega / (1.0 - omega)))

    n_combos = len(logits)
    pbo = sum(1 for lam in logits if lam <= 0.0) / n_combos
    return PBOResult(
        pbo=pbo,
        n_combinations=n_combos,
        n_blocks=n_blocks,
        n_variants=n_variants,
        median_logit=float(np.median(logits)),
        prob_loss_oos=oos_losses / n_combos,
    )
