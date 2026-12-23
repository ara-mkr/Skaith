from __future__ import annotations

from typing import Any

import numpy as np

from helix.data.history import HistoryStore
from helix.research.evidence import EvidenceReport


def compare_with_holding(r: EvidenceReport) -> list[str]:
    """Spell out which side is better. Small models often get this backwards from raw figures."""
    mine, other, name = r.strategy, r.benchmark, r.spec.benchmark

    def verdict(better: bool, same: bool) -> str:
        return "about the same" if same else ("BETTER" if better else "WORSE")

    return [
        f"Return a year: {mine.cagr:.1%} against {other.cagr:.1%} for holding {name}. The strategy "
        f"is {verdict(mine.cagr > other.cagr, abs(mine.cagr - other.cagr) < 0.002)}.",
        f"Return for the risk (Sharpe): {mine.sharpe:.2f} against {other.sharpe:.2f}. The strategy "
        f"is {verdict(mine.sharpe > other.sharpe, abs(mine.sharpe - other.sharpe) < 0.02)}.",
        f"Worst fall: {mine.max_drawdown:.1%} against {other.max_drawdown:.1%}. The strategy is "
        + verdict(
            mine.max_drawdown > other.max_drawdown,
            abs(mine.max_drawdown - other.max_drawdown) < 0.005,
        )
        + ", because a smaller fall is better.",
    ]


def summarise_report(r: EvidenceReport) -> dict[str, Any]:
    """The facts a model needs to discuss a report, already rounded for display."""

    def stats(s: Any) -> dict[str, str]:
        return {
            "sharpe": f"{s.sharpe:.2f}",
            "yearly_return": f"{s.cagr:.1%}",
            "volatility": f"{s.volatility:.1%}",
            "max_drawdown": f"{s.max_drawdown:.1%}",
        }

    return {
        "run_id": r.id,
        "name": r.spec.name,
        "rules": r.rules,
        "period": f"{r.start:%b %Y} to {r.end:%b %Y}",
        "verdict": f"{r.verdict.headline}. {r.verdict.summary}",
        "strategy": stats(r.strategy),
        f"holding_{r.spec.benchmark}": stats(r.benchmark),
        "comparison": compare_with_holding(r),
        "trades": r.trade_count,
        "win_rate": f"{r.hit_rate:.0%}",
        "time_invested": f"{r.exposure:.0%}",
        "checks": [
            f"{'PASS' if c.passed else 'FAIL'} {c.label}: {c.value} (needs {c.threshold})"
            for c in r.checks
        ],
        "warnings": r.warnings,
        "sealed_data": r.holdout.summary if r.holdout else "not opened",
    }


def market_snapshot(history: HistoryStore, symbols: list[str]) -> list[dict[str, Any]]:
    """Descriptive statistics of recent closed bars."""
    rows: list[dict[str, Any]] = []
    for symbol in symbols[:10]:
        frame, meta = history.get(symbol)
        close = frame["close"].to_numpy()
        year = 365 if "/" in meta.symbol else 252

        def change(n: int, c: Any = close) -> str:
            return f"{c[-1] / c[-1 - n] - 1:+.1%}" if len(c) > n else "n/a"

        avg = float(close[-200:].mean())
        vol = float(np.diff(np.log(close[-21:])).std(ddof=1) * np.sqrt(year))
        rows.append(
            {
                "symbol": meta.symbol,
                "as_of": f"{meta.last_bar:%d %b %Y}",
                "close": f"{close[-1]:,.2f}",
                "1_day": change(1),
                "1_month": change(21),
                "3_months": change(63),
                "1_year": change(year),
                "vs_200_day_average": f"{close[-1] / avg - 1:+.1%}",
                "volatility_20_day": f"{vol:.1%}",
                "below_1_year_high": f"{close[-1] / close[-year:].max() - 1:.1%}",
            }
        )
    return rows
