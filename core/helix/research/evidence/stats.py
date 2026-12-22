from __future__ import annotations

import math
from datetime import datetime

import numpy as np

from helix.research.evidence.constants import Array
from helix.research.evidence.models import Stats


def compute_stats(returns: Array, dates: list[datetime], bars_per_year: int) -> Stats:
    """Summary statistics of simple per-bar returns; `dates[i]` is the date of `returns[i]`."""
    if returns.size < 2:
        zero = dict.fromkeys(Stats.model_fields, 0.0)
        return Stats.model_validate({**zero, "longest_drawdown_days": 0})
    equity = np.cumprod(1.0 + returns)
    years = max((dates[-1] - dates[0]).days / 365.25, 1 / 365.25)
    total = float(equity[-1] - 1.0)
    cagr = float(equity[-1] ** (1.0 / years) - 1.0) if equity[-1] > 0 else -1.0
    std = float(np.std(returns, ddof=1))
    mean = float(np.mean(returns))
    down = float(np.sqrt(np.mean(np.minimum(returns, 0.0) ** 2)))
    root = math.sqrt(bars_per_year)
    peak = np.maximum.accumulate(np.concatenate([[1.0], equity]))[1:]
    dd = equity / peak - 1.0
    longest, since = 0, dates[0]
    for i, d in enumerate(dates):
        if dd[i] >= -1e-12:
            since = d
        else:
            longest = max(longest, (d - since).days)
    max_dd = float(dd.min())
    return Stats(
        total_return=total,
        cagr=cagr,
        volatility=std * root,
        sharpe=mean / std * root if std > 1e-12 else 0.0,
        sortino=mean / down * root if down > 1e-12 else 0.0,
        max_drawdown=max_dd,
        calmar=cagr / abs(max_dd) if max_dd < -1e-12 else 0.0,
        worst_day=float(returns.min()),
        longest_drawdown_days=longest,
        years=years,
    )


def _compound(returns: Array) -> float:
    return float(np.prod(1.0 + returns) - 1.0)


def _regress(y: Array, x: Array, bars_per_year: int) -> tuple[float, float, float]:
    """Return (beta, annual alpha, alpha t-statistic) of y on x."""
    var = float(np.var(x, ddof=1))
    if var <= 1e-16 or y.size < 30:
        return 0.0, 0.0, 0.0
    beta = float(np.cov(y, x, ddof=1)[0, 1] / var)
    alpha = float(np.mean(y) - beta * np.mean(x))
    resid = y - alpha - beta * x
    se = math.sqrt(
        float(np.sum(resid**2))
        / (y.size - 2)
        * (1 / y.size + float(np.mean(x)) ** 2 / (var * (y.size - 1)))
    )
    return beta, alpha * bars_per_year, alpha / se if se > 1e-16 else 0.0
