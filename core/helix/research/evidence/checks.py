from __future__ import annotations

from typing import Any

import numpy as np

from helix.research.evidence.models import Check, Stats
from helix.research.spec import StrategySpec
from helix.validation.robustness import MonteCarloResult


def _checks(
    *,
    spec: StrategySpec,
    overall: Stats,
    bench: Stats,
    in_sample: Stats,
    validation: Stats,
    trades: int,
    dsr: float,
    trials: int,
    pbo: float | None,
    timing: float | None,
    perturbed: list[dict[str, Any]],
    stressed: list[dict[str, Any]],
    monte: MonteCarloResult,
    alpha_t: float,
) -> list[Check]:
    min_years = 4.0 if spec.crypto else 8.0
    by_name = {row["scenario"]: row["sharpe"] for row in stressed}
    median = float(np.median([p["sharpe"] for p in perturbed])) if perturbed else overall.sharpe
    worst = min((p["sharpe"] for p in perturbed), default=overall.sharpe)
    drawdown = -monte.max_drawdown.p05
    checks = [
        Check(
            id="history",
            label="Enough history",
            passed=overall.years >= min_years,
            critical=False,
            value=f"{overall.years:.1f} years",
            threshold=f"at least {min_years:.0f} years",
            why="Short histories cover too few market conditions to mean much.",
        ),
        Check(
            id="trades",
            label="Enough trades",
            passed=trades >= 30,
            critical=False,
            value=f"{trades:,}",
            threshold="at least 30",
            why="A handful of trades can look brilliant by accident.",
        ),
        Check(
            id="sharpe",
            label="Return for the risk, after costs",
            passed=overall.sharpe >= 0.5,
            critical=True,
            value=f"Sharpe {overall.sharpe:.2f}",
            threshold="at least 0.50",
            why="Sharpe is yearly return divided by yearly volatility.",
        ),
        Check(
            id="benchmark",
            label=f"Better risk-adjusted than holding {spec.benchmark}",
            passed=overall.sharpe > bench.sharpe,
            critical=True,
            value=f"{overall.sharpe:.2f} vs {bench.sharpe:.2f}",
            threshold="higher than the benchmark",
            why="If simply holding the market does as well, the strategy adds nothing.",
        ),
        Check(
            id="alpha",
            label="The edge is statistically clear",
            passed=alpha_t >= 2.0,
            critical=False,
            value=f"t = {alpha_t:.1f}",
            threshold="2.0 or higher",
            why=(
                "Return left over after removing market exposure, in units of its own uncertainty. "
                "Below 2 it could easily be noise."
            ),
        ),
        Check(
            id="validation",
            label="Still works in the later period",
            passed=validation.sharpe > 0 and validation.sharpe >= 0.5 * in_sample.sharpe,
            critical=True,
            value=f"{validation.sharpe:.2f} later vs {in_sample.sharpe:.2f} earlier",
            threshold="keeps at least half",
            why="Edges found by accident usually fade as soon as the period changes.",
        ),
        Check(
            id="dsr",
            label="Not explained by trying many ideas",
            passed=dsr >= 0.95,
            critical=False,
            value=f"{dsr:.1%} after {trials} attempt{'s' if trials != 1 else ''}",
            threshold="at least 95%",
            why=(
                "The deflated Sharpe ratio is the chance the edge is real, given how many variants "
                "were tried on these symbols."
            ),
        ),
        Check(
            id="perturbation",
            label="Survives small parameter changes",
            passed=worst > 0 and median >= 0.7 * overall.sharpe,
            critical=True,
            value=f"worst {worst:.2f}, median {median:.2f}",
            threshold="median keeps 70%, none below 0",
            why="A real effect does not vanish when a setting moves by 20%.",
        ),
        Check(
            id="costs",
            label="Survives double trading costs",
            passed=by_name["Double costs"] > 0 and by_name["Double costs"] >= 0.7 * overall.sharpe,
            critical=True,
            value=f"Sharpe {by_name['Double costs']:.2f}",
            threshold="keeps at least 70%",
            why="Real fills are often worse than modelled ones.",
        ),
        Check(
            id="delay",
            label="Survives trading one day late",
            passed=by_name["One day late"] > 0 and by_name["One day late"] >= 0.5 * overall.sharpe,
            critical=False,
            value=f"Sharpe {by_name['One day late']:.2f}",
            threshold="keeps at least half",
            why="Missed or late orders happen. The idea should not depend on perfect timing.",
        ),
        Check(
            id="drawdown",
            label="Bearable worst case",
            passed=drawdown <= 0.35,
            critical=False,
            value=f"-{drawdown:.0%}",
            threshold="no worse than -35%",
            why="In 1 of 20 reshuffled histories the drop from the peak was at least this deep.",
        ),
    ]
    if timing is not None:
        checks.append(
            Check(
                id="timing",
                label="Timing beats luck",
                passed=timing <= 0.05,
                critical=False,
                value=f"p = {timing:.3f}",
                threshold="0.05 or lower",
                why=(
                    "How often the same positions, moved to random other dates, did at least as "
                    "well."
                ),
            )
        )
    if pbo is not None:
        checks.append(
            Check(
                id="pbo",
                label="Picking the winner was not overfitting",
                passed=pbo <= 0.30,
                critical=True,
                value=f"{pbo:.0%}",
                threshold="30% or lower",
                why=(
                    "How often the best candidate in one half of history was below average in "
                    "the other half."
                ),
            )
        )
    return checks
