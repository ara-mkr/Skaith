"""Strictly backward-looking technical features shared by backtest and live."""

from __future__ import annotations

import math

import numpy as np
import numpy.typing as npt


def rolling_return(closes: npt.NDArray[np.float64], window: int) -> float | None:
    """Simple trailing return over `window` bars."""
    if window <= 0 or closes.size <= window:
        return None
    prev = float(closes[-window - 1])
    if prev <= 0.0:
        return None
    return float(closes[-1] / prev - 1.0)


def rsi(closes: npt.NDArray[np.float64], period: int = 14) -> float | None:
    """Wilder-smoothed RSI computed strictly from trailing closes."""
    if period <= 0 or closes.size <= period:
        return None
    diffs = np.diff(closes[-(period + 1) :])
    gains = np.where(diffs > 0.0, diffs, 0.0)
    losses = np.where(diffs < 0.0, -diffs, 0.0)
    avg_gain = float(np.mean(gains))
    avg_loss = float(np.mean(losses))
    if avg_loss <= 1e-12:
        return 100.0 if avg_gain > 0.0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def bollinger_zscore(closes: npt.NDArray[np.float64], window: int = 20) -> float | None:
    """Current close z-score relative to trailing SMA and std dev."""
    if window < 2 or closes.size < window:
        return None
    sample = closes[-window:]
    std = float(np.std(sample, ddof=1))
    if std <= 1e-12:
        return 0.0
    return float((sample[-1] - float(np.mean(sample))) / std)


def sma(closes: npt.NDArray[np.float64], window: int) -> float | None:
    """Simple moving average over trailing `window` bars."""
    if window <= 0 or closes.size < window:
        return None
    return float(np.mean(closes[-window:]))


def realized_volatility(
    closes: npt.NDArray[np.float64],
    window: int = 20,
    *,
    bars_per_year: int = 252,
) -> float | None:
    """Annualized close-to-close log-return volatility."""
    if window < 2 or closes.size <= window:
        return None
    slice_c = closes[-(window + 1) :]
    if np.any(slice_c <= 0.0):
        return None
    log_rets = np.diff(np.log(slice_c))
    std = float(np.std(log_rets, ddof=1))
    return std * math.sqrt(bars_per_year)


def volume_zscore(volumes: npt.NDArray[np.float64], window: int = 20) -> float | None:
    """Z-score of latest volume relative to trailing window."""
    if window < 2 or volumes.size < window:
        return None
    sample = volumes[-window:]
    std = float(np.std(sample, ddof=1))
    if std <= 1e-12:
        return 0.0
    return float((sample[-1] - float(np.mean(sample))) / std)
