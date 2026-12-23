"""Support, resistance and trend lines found by arithmetic, so drawing works without an AI."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from helix.hand.drawings import Level, TrendLine

Bars = list[dict[str, Any]]


@dataclass(frozen=True, slots=True)
class Turn:
    """A bar whose high or low stands out from the bars around it."""

    index: int
    time: int
    price: float
    top: bool


def turning_points(bars: Bars, reach: int = 4) -> list[Turn]:
    """Highs and lows that no neighbour within `reach` bars beats."""
    out: list[Turn] = []
    for i in range(reach, len(bars) - reach):
        around = bars[i - reach : i + reach + 1]
        bar = bars[i]
        if bar["high"] >= max(b["high"] for b in around):
            out.append(Turn(i, int(bar["time"]), float(bar["high"]), True))
        if bar["low"] <= min(b["low"] for b in around):
            out.append(Turn(i, int(bar["time"]), float(bar["low"]), False))
    return out


def normal_range(bars: Bars) -> float:
    recent = bars[-20:]
    return sum(b["high"] - b["low"] for b in recent) / len(recent) if recent else 0.0


def key_levels(bars: Bars, each_side: int = 2) -> list[Level]:
    """Prices where the market turned more than once, nearest to today's price first."""
    recent = bars[-250:]
    if len(recent) < 30:
        return []
    last, slack = float(recent[-1]["close"]), normal_range(recent) * 0.75
    groups: list[list[Turn]] = []
    for turn in sorted(turning_points(recent), key=lambda t: t.price):
        if groups and turn.price - groups[-1][0].price <= slack:
            groups[-1].append(turn)
        else:
            groups.append([turn])
    found: list[tuple[float, int]] = []
    for g in groups:
        # Turns next to each other are one visit, not several.
        visits = 1 + sum(b - a > 5 for a, b in pairwise(sorted(t.index for t in g)))
        if visits >= 2:
            found.append((sum(t.price for t in g) / len(g), visits))
    below = sorted((f for f in found if f[0] < last), reverse=True)[:each_side]
    above = sorted(f for f in found if f[0] >= last)[:each_side]
    return [
        Level(
            kind="level",
            price=round(price, 2 if price >= 1 else 5),
            role=role,
            label=role.capitalize(),
            why=f"The price turned here {visits} times in the last {len(recent)} bars.",
        )
        for role, rows in (("support", below), ("resistance", above))
        for price, visits in rows
    ]


def trend_line(bars: Bars) -> TrendLine | None:
    """A line under rising lows or over falling highs that no later close has broken."""
    recent = bars[-120:]
    if len(recent) < 30:
        return None
    rising = recent[-1]["close"] >= sum(b["close"] for b in recent[-50:]) / len(recent[-50:])
    turns = [t for t in turning_points(recent) if t.top != rising]
    best: tuple[float, Turn, Turn] | None = None
    for i, a in enumerate(turns):
        for b in turns[i + 1 :]:
            slope = (b.price - a.price) / (b.index - a.index)
            if b.index - a.index < 8 or (slope > 0) != rising:
                continue
            if any(
                (recent[k]["close"] < a.price + slope * (k - a.index)) == rising
                for k in range(a.index + 1, len(recent))
            ):
                continue
            # Of the unbroken lines, the one closest to today's price is the one that matters.
            gap = abs(recent[-1]["close"] - (a.price + slope * (len(recent) - 1 - a.index)))
            if best is None or gap < best[0]:
                best = (gap, a, b)
    if best is None:
        return None
    _, a, b = best
    return TrendLine(
        kind="trend_line",
        start=a.time,
        start_price=a.price,
        end=b.time,
        end_price=b.price,
        label="Rising lows" if rising else "Falling highs",
        why=(
            "Each dip stopped higher than the last, and no bar has closed below this line since."
            if rising
            else "Each bounce stopped lower than the last, and no bar has closed above this line "
            "since."
        ),
    )
