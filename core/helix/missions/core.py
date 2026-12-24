"""The core holding: where an AI space keeps money that no strategy is using.

New spaces hold US stocks. Older ones follow a rule that switches between stocks and bonds. It was
chosen in `studies/idle_money/README.md` and failed its final test, on prices from 2019 to 2026, in
`studies/final_test/README.md`. What a strategy must show to
get money next to it was tested on prices from 1926 to 1992 in `studies/picking/README.md`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import timedelta

import numpy as np

from helix.missions.models import Mission, StyleId
from helix.research.evidence import Run
from helix.research.spec import Allocation, Sizing, StrategySpec, TrendSwitch
from helix.spaces.desk import SpaceLimits

NAME = "Core holding"
STOCKS, BONDS = "SPY", "IEF"
# Only for a disaster. In the study its worst fall was 20% on US stocks and 23% abroad.
LIMITS = SpaceLimits(max_drawdown=0.40, max_daily_loss=0.15, auto_restart=False)
# Selling stocks after a fall is what the switching rule did badly. The space's own floor closes it.
HOLD_LIMITS = SpaceLimits(max_drawdown=0.90, max_daily_loss=0.90, auto_restart=False)
REST = timedelta(days=90)  # after such a disaster
SMALLEST = 10.0
WORTH_MOVING = 0.10  # idle share of the space at which the core is bought again at its new size


MIN_T = 2.0  # how sure the past must be that a strategy adds something to the core
MIN_DAYS = 500
LATELY = timedelta(days=5 * 365 + 1)


@dataclass(frozen=True, slots=True)
class Edge:
    """How much better off a space was for having a strategy next to the core."""

    yearly: float
    t: float
    days: int
    lasting: bool  # above zero in each half of the past and in the latest five years

    @property
    def sure(self) -> bool:
        return self.days >= MIN_DAYS and self.t >= MIN_T

    @property
    def enough(self) -> bool:
        return self.sure and self.lasting


def edge(run: Run, base: Run, *, idle_works: bool = True) -> Edge:
    """`idle_works`: what the strategy leaves uninvested follows the core, as in a real space."""
    core = dict(zip(base.dates, base.returns, strict=True))
    first, last = (base.dates[0], base.dates[-1]) if base.dates else (None, None)
    held = np.append(0.0, np.asarray(run.weights).sum(axis=1)[:-1])
    both = [
        (day, own + ((1 - part) * core.get(day, 0.0) if idle_works else 0.0) - core.get(day, 0.0))
        for day, own, part in zip(run.dates, run.returns, held, strict=True)
        if first is not None and last is not None and first <= day <= last
    ]
    x = np.array([gain for _, gain in both], dtype=float)
    spread = float(x.std(ddof=1)) if len(x) > 1 else 0.0
    if spread <= 1e-12:  # it never did anything
        return Edge(0.0, 0.0, len(x), lasting=False)
    mean = float(x.mean())
    half = len(x) // 2
    late = np.array([day > both[-1][0] - LATELY for day, _ in both])
    lasting = all(float(part.mean()) > 0 for part in (x[:half], x[half:], x[late]))
    return Edge(mean * 252, mean / spread * math.sqrt(len(x)), len(x), lasting)


def stocks(style: StyleId) -> StrategySpec:
    return StrategySpec(
        name=NAME,
        thesis="Holds the US stock market all the time, so it falls as far as the market does.",
        universe=[STOCKS],
        benchmark=STOCKS,
        signal=Allocation(),
        sizing=Sizing(max_gross=0.5 if style == "careful" else 1.0),
        rebalance="monthly",
    )


def spec(style: StyleId) -> StrategySpec:
    """The older rule."""
    return StrategySpec(
        name=NAME,
        thesis=(
            "Holds the US stock market while its long trend is up and government bonds while it is "
            "not. In its final test, from 2019 to 2026, it did much worse than holding stocks."
        ),
        universe=[STOCKS, BONDS],
        benchmark=STOCKS,
        signal=TrendSwitch(window=200),
        sizing=Sizing(max_gross=0.5 if style == "careful" else 1.0),
        rebalance="monthly",
    )


def rule_for(m: Mission) -> StrategySpec:
    return stocks(m.style) if m.idle_money == "stocks" else spec(m.style)


def limits_for(m: Mission) -> SpaceLimits:
    return HOLD_LIMITS if m.idle_money == "stocks" else LIMITS


def wanted(m: Mission) -> bool:
    """A space that was told to trade coins only is not given stocks."""
    return m.idle_money != "cash" and any(k != "crypto" for k in m.markets)
