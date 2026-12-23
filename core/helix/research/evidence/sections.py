from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import numpy as np

from helix.research.evidence.constants import _CURVE_POINTS, STRESS_PERIODS
from helix.research.evidence.simulate import Run
from helix.research.evidence.stats import _compound
from helix.research.spec import StrategySpec


def _curve(run: Run) -> list[dict[str, Any]]:
    mine, other = np.cumprod(1 + run.returns), np.cumprod(1 + run.benchmark)
    dd = mine / np.maximum.accumulate(np.maximum(mine, 1.0)) - 1
    dd_other = other / np.maximum.accumulate(np.maximum(other, 1.0)) - 1
    gross = run.weights.sum(axis=1)
    keep = sorted({*range(0, mine.size, max(1, mine.size // _CURVE_POINTS)), mine.size - 1})
    return [
        {
            "date": run.dates[i].date().isoformat(),
            "strategy": round(float(mine[i]), 5),
            "benchmark": round(float(other[i]), 5),
            "drawdown": round(float(dd[i]), 5),
            "benchmark_drawdown": round(float(dd_other[i]), 5),
            "exposure": round(float(gross[i]), 4),
        }
        for i in keep
    ]


def _by_period(run: Run, key: Callable[[datetime], tuple[int, int]]) -> list[dict[str, Any]]:
    groups: dict[tuple[int, int], list[int]] = {}
    for i, d in enumerate(run.dates):
        groups.setdefault(key(d), []).append(i)
    return [
        {
            "year": year,
            "month": month or None,
            "strategy": round(_compound(run.returns[idx]), 5),
            "benchmark": round(_compound(run.benchmark[idx]), 5),
        }
        for (year, month), idx in sorted(groups.items())
    ]


def _stress(run: Run) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for name, start, end in STRESS_PERIODS:
        lo, hi = (datetime.fromisoformat(x).replace(tzinfo=UTC) for x in (start, end))
        idx = [i for i, d in enumerate(run.dates) if lo < d <= hi]
        if len(idx) >= 15 and run.dates[0] <= lo:
            out.append(
                {
                    "name": name,
                    "start": start,
                    "end": end,
                    "strategy": _compound(run.returns[idx]),
                    "benchmark": _compound(run.benchmark[idx]),
                }
            )
    return out


def _trade_details(run: Run, spec: StrategySpec) -> dict[str, Any]:
    trades = [t for t in run.result.trades if t.exit_time >= run.dates[0]]
    wins = sum(t.net_pnl for t in trades if t.net_pnl > 0)
    losses = -sum(t.net_pnl for t in trades if t.net_pnl < 0)
    pnl: dict[str, float] = dict.fromkeys(run.symbols, 0.0)
    counts: dict[str, int] = dict.fromkeys(run.symbols, 0)
    for t in trades:
        pnl[t.symbol] += t.net_pnl
        counts[t.symbol] += 1
    years = max((run.dates[-1] - run.dates[0]).days / 365.25, 0.01)
    equity = {p.timestamp: p.equity for p in run.result.equity_curve}
    traded = sum(
        f.notional / equity[f.timestamp] for f in run.result.fills if f.timestamp >= run.dates[0]
    )
    return {
        "exposure": float(run.weights.sum(axis=1).mean()),
        "turnover_annual": traded / 2 / years,
        "total_costs": run.result.cost_breakdown["total"],
        "trade_count": len(trades),
        "hit_rate": sum(t.net_pnl > 0 for t in trades) / len(trades) if trades else 0.0,
        "profit_factor": min(wins / losses, 999.0) if losses > 0 else (999.0 if wins else 0.0),
        "avg_hold_days": (
            sum(t.holding_seconds for t in trades) / len(trades) / 86_400 if trades else 0.0
        ),
        "contributions": [
            {"symbol": s, "pnl": round(pnl[s], 2), "trades": counts[s]}
            for s in sorted(run.symbols, key=lambda s: -pnl[s])
        ],
        "trades": [
            {
                "symbol": t.symbol,
                "entry_date": t.entry_time.date().isoformat(),
                "exit_date": t.exit_time.date().isoformat(),
                "entry_price": round(t.entry_price, 4),
                "exit_price": round(t.exit_price, 4),
                "quantity": round(t.quantity, 6),
                "net_pnl": round(t.net_pnl, 2),
                "return": round(t.exit_price / t.entry_price - 1, 5),
                "days": round(t.holding_seconds / 86_400),
            }
            for t in trades[-250:][::-1]
        ],
    }
