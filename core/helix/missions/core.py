"""The core holding: where an AI space keeps money that no strategy is using.

The rule and the evidence for it are in `studies/idle_money/README.md`.
"""

from __future__ import annotations

from datetime import timedelta

from helix.missions.models import SMALLEST_ORDER, Mission, StyleId
from helix.research.spec import Sizing, StrategySpec, TrendSwitch
from helix.spaces.desk import SpaceLimits

NAME = "Core holding"
STOCKS, BONDS = "SPY", "IEF"
# Only for a disaster. In the study its worst fall was 20% on US stocks and 23% abroad.
LIMITS = SpaceLimits(max_drawdown=0.40, max_daily_loss=0.15, auto_restart=False)
REST = timedelta(days=90)  # after such a disaster
SMALLEST = 2 * SMALLEST_ORDER
WORTH_MOVING = 0.10  # idle share of the space at which the core is bought again at its new size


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
