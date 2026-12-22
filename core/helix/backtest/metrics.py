"""Comprehensive honest performance and risk metrics for backtest results."""

from __future__ import annotations

import math

import numpy as np
from pydantic import BaseModel

from helix.backtest.engine import BacktestResult


class BacktestMetrics(BaseModel):
    """Summary metrics computed from an event-driven `BacktestResult`."""

    total_return: float
    cagr: float
    annual_volatility: float
    sharpe: float
    sortino: float
    calmar: float
    max_drawdown: float
    max_drawdown_duration_bars: int
    max_drawdown_duration_days: float
    hit_rate: float
    profit_factor: float
    turnover_annual: float
    avg_holding_days: float
    avg_gross_exposure: float
    beta: float | None
    alpha_annual: float | None
    alpha_t_stat: float | None
    tail_ratio: float
    capacity_estimate_usd: float
    total_trades: int
    total_fills: int
    total_costs: float
    cost_breakdown: dict[str, float]
    pdt_warning_count: int


def compute_metrics(result: BacktestResult) -> BacktestMetrics:
    """Compute return, risk, trading, attribution, and capacity metrics."""
    curve = result.equity_curve
    cfg = result.config
    bars_per_year = (
        cfg.timeframe.bars_per_year_crypto
        if cfg.cost_model.is_crypto
        else cfg.timeframe.bars_per_year_equity
    )

    if len(curve) < 2:
        return BacktestMetrics(
            total_return=0.0,
            cagr=0.0,
            annual_volatility=0.0,
            sharpe=0.0,
            sortino=0.0,
            calmar=0.0,
            max_drawdown=0.0,
            max_drawdown_duration_bars=0,
            max_drawdown_duration_days=0.0,
            hit_rate=0.0,
            profit_factor=0.0,
            turnover_annual=0.0,
            avg_holding_days=0.0,
            avg_gross_exposure=0.0,
            beta=None,
            alpha_annual=None,
            alpha_t_stat=None,
            tail_ratio=0.0,
            capacity_estimate_usd=0.0,
            total_trades=len(result.trades),
            total_fills=len(result.fills),
            total_costs=result.cost_breakdown["total"],
            cost_breakdown=result.cost_breakdown,
            pdt_warning_count=len(result.pdt_warnings),
        )

    equities = np.array([pt.equity for pt in curve], dtype=np.float64)
    total_return = float(equities[-1] / equities[0] - 1.0) if equities[0] > 0.0 else 0.0
    elapsed_days = max((curve[-1].timestamp - curve[0].timestamp).total_seconds() / 86_400.0, 1.0)
    years = elapsed_days / 365.25
    cagr = (
        float((equities[-1] / equities[0]) ** (1.0 / years) - 1.0)
        if equities[0] > 0.0 and equities[-1] > 0.0 and years > 0.0
        else -1.0
    )

    prev_eq = equities[:-1]
    returns = np.where(prev_eq > 0.0, equities[1:] / prev_eq - 1.0, 0.0)
    rf_per_bar = cfg.risk_free_rate_annual / bars_per_year
    excess = returns - rf_per_bar

    mean_exc = float(np.mean(excess))
    std_ret = float(np.std(returns, ddof=1)) if returns.size > 1 else 0.0
    ann_vol = std_ret * math.sqrt(bars_per_year)
    sharpe = (mean_exc / std_ret) * math.sqrt(bars_per_year) if std_ret > 1e-12 else 0.0

    downside = excess[excess < 0.0]
    down_std = float(np.sqrt(np.mean(downside**2))) if downside.size > 0 else 0.0
    sortino = (mean_exc / down_std) * math.sqrt(bars_per_year) if down_std > 1e-12 else 0.0

    # Max drawdown & duration.
    peaks = np.maximum.accumulate(equities)
    drawdowns = np.where(peaks > 0.0, equities / peaks - 1.0, 0.0)
    max_dd = float(np.min(drawdowns))  # negative or zero

    max_dur_bars = 0
    max_dur_days = 0.0
    peak_idx = 0
    for i in range(1, len(equities)):
        if equities[i] >= equities[peak_idx]:
            peak_idx = i
        else:
            dur_bars = i - peak_idx
            dur_days = (curve[i].timestamp - curve[peak_idx].timestamp).total_seconds() / 86_400.0
            if dur_bars > max_dur_bars:
                max_dur_bars = dur_bars
            if dur_days > max_dur_days:
                max_dur_days = dur_days

    calmar = cagr / abs(max_dd) if abs(max_dd) > 1e-12 else 0.0

    # Trade stats.
    trades = result.trades
    if trades:
        wins = [t.net_pnl for t in trades if t.net_pnl > 0.0]
        losses = [abs(t.net_pnl) for t in trades if t.net_pnl < 0.0]
        hit_rate = len(wins) / len(trades)
        gross_win = sum(wins)
        gross_loss = sum(losses)
        profit_factor = (
            gross_win / gross_loss if gross_loss > 1e-12 else (math.inf if gross_win > 0 else 0.0)
        )
        avg_holding_days = sum(t.holding_seconds for t in trades) / (len(trades) * 86_400.0)
    else:
        hit_rate = 0.0
        profit_factor = 0.0
        avg_holding_days = 0.0

    # Cap infinite profit factor for JSON safety.
    if not math.isfinite(profit_factor):
        profit_factor = 999.99

    avg_equity = float(np.mean(equities))
    total_traded = sum(f.notional for f in result.fills)
    turnover_annual = (
        (total_traded / avg_equity) / years if avg_equity > 0.0 and years > 0.0 else 0.0
    )
    avg_gross_exposure = float(
        np.mean([pt.gross_exposure / pt.equity if pt.equity > 0.0 else 0.0 for pt in curve])
    )

    # Tail ratio: |P95| / |P5|.
    p95 = float(np.percentile(returns, 95))
    p05 = float(np.percentile(returns, 5))
    tail_ratio = abs(p95 / p05) if abs(p05) > 1e-12 else 0.0

    # Beta, annualized alpha, and alpha t-stat vs benchmark if provided.
    beta: float | None = None
    alpha_annual: float | None = None
    alpha_t_stat: float | None = None
    if len(result.benchmark_curve) == len(curve):
        b_eq = np.array([v for _, v in result.benchmark_curve], dtype=np.float64)
        b_ret = np.where(b_eq[:-1] > 0.0, b_eq[1:] / b_eq[:-1] - 1.0, 0.0)
        b_var = float(np.var(b_ret, ddof=1)) if b_ret.size > 1 else 0.0
        if b_var > 1e-12:
            cov = float(np.cov(returns, b_ret, ddof=1)[0, 1])
            beta = cov / b_var
            alpha_bar = float(np.mean(returns) - beta * np.mean(b_ret))
            alpha_annual = alpha_bar * bars_per_year
            residuals = returns - (alpha_bar + beta * b_ret)
            resid_std = float(np.std(residuals, ddof=2)) if residuals.size > 2 else 0.0
            if resid_std > 1e-12:
                alpha_t_stat = alpha_bar / (resid_std / math.sqrt(residuals.size))

    # Rough capacity estimate: initial capital scaled inversely by turnover pressure.
    cost_drag = (result.cost_breakdown["total"] / avg_equity) if avg_equity > 0.0 else 0.0
    capacity = (
        cfg.initial_cash * min(1000.0, 0.01 / max(cost_drag / max(years, 1e-6), 1e-5))
        if total_traded > 0.0
        else 0.0
    )

    return BacktestMetrics(
        total_return=total_return,
        cagr=cagr,
        annual_volatility=ann_vol,
        sharpe=sharpe,
        sortino=sortino,
        calmar=calmar,
        max_drawdown=max_dd,
        max_drawdown_duration_bars=max_dur_bars,
        max_drawdown_duration_days=max_dur_days,
        hit_rate=hit_rate,
        profit_factor=profit_factor,
        turnover_annual=turnover_annual,
        avg_holding_days=avg_holding_days,
        avg_gross_exposure=avg_gross_exposure,
        beta=beta,
        alpha_annual=alpha_annual,
        alpha_t_stat=alpha_t_stat,
        tail_ratio=tail_ratio,
        capacity_estimate_usd=capacity,
        total_trades=len(trades),
        total_fills=len(result.fills),
        total_costs=result.cost_breakdown["total"],
        cost_breakdown=result.cost_breakdown,
        pdt_warning_count=len(result.pdt_warnings),
    )
