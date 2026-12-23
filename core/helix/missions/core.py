"""The core holding: where an AI space keeps money that no strategy is using.

The rule and the evidence for it are in `studies/idle_money/README.md`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import timedelta

import numpy as np

from helix.missions.models import SMALLEST_ORDER, Mission, StyleId
from helix.research.evidence import Run
from helix.research.spec import Sizing, StrategySpec, TrendSwitch
from helix.spaces.desk import SpaceLimits

NAME = "Core holding"
STOCKS, BONDS = "SPY", "IEF"
# Only for a disaster. In the study its worst fall was 20% on US stocks and 23% abroad.
LIMITS = SpaceLimits(max_drawdown=0.40, max_daily_loss=0.15, auto_restart=False)
REST = timedelta(days=90)  # after such a disaster
SMALLEST = 2 * SMALLEST_ORDER
WORTH_MOVING = 0.10  # idle share of the space at which the core is bought again at its new size


MIN_T = 2.0  # how sure the past must be that a strategy adds something to the core
MIN_DAYS = 500


@dataclass(frozen=True, slots=True)
class Edge:
    """How much better off a space was for having a strategy next to the core."""

    yearly: float
    t: float
    days: int

    @property
    def enough(self) -> bool:
        return self.days >= MIN_DAYS and self.t >= MIN_T


def edge(run: Run, base: Run, *, idle_works: bool = True) -> Edge:
    """`idle_works`: what the strategy leaves uninvested follows the core, as in a real space."""
    core = dict(zip(base.dates, base.returns, strict=True))
    first, last = (base.dates[0], base.dates[-1]) if base.dates else (None, None)
    held = np.append(0.0, np.asarray(run.weights).sum(axis=1)[:-1])
    gains = [
        own + ((1 - part) * core.get(day, 0.0) if idle_works else 0.0) - core.get(day, 0.0)
        for day, own, part in zip(run.dates, run.returns, held, strict=True)
        if first is not None and last is not None and first <= day <= last
    ]
    x = np.array(gains, dtype=float)
    spread = float(x.std(ddof=1)) if len(x) > 1 else 0.0
    if spread <= 1e-12:  # it never did anything
        return Edge(0.0, 0.0, len(x))
    mean = float(x.mean())
    return Edge(mean * 252, mean / spread * math.sqrt(len(x)), len(x))


def spec(style: StyleId) -> StrategySpec:
    return StrategySpec(
        name=NAME,
        thesis=(
            "Holds the US stock market while its long trend is up and government bonds while it is "
            "not. It aims to avoid the worst of long falls, not to beat every rise."
        ),
        universe=[STOCKS, BONDS],
        benchmark=STOCKS,
        signal=TrendSwitch(window=200),
        sizing=Sizing(max_gross=0.5 if style == "careful" else 1.0),
        rebalance="monthly",
    )


def wanted(m: Mission) -> bool:
    """Only simulated money, until the rule has passed on data it was not chosen with.

    A space that was told to trade coins only is not given stocks.
    """
    return (
        m.idle_money == "core" and m.venue == "simulated" and any(k != "crypto" for k in m.markets)
    )
