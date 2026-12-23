"""Turns one simulated trade into money: shared by the desk and by trading by hand."""

from __future__ import annotations

from dataclasses import dataclass

from helix.backtest.costs import CostModel
from helix.domain.trading import OrderSide


@dataclass(frozen=True, slots=True)
class Booked:
    """The book after a fill. `average` is zero when nothing is left."""

    quantity: float
    cost: float
    cash: float
    held: float
    average: float
    realized: float | None


def book_fill(
    side: OrderSide,
    quantity: float,
    price: float,
    *,
    cash: float,
    held: float,
    average: float,
    costs: CostModel | None,
) -> Booked | None:
    """Buy with the cash there is, or sell what is held. None means nothing could be traded.

    Pass `costs=None` for broker fills, whose price already includes the spread.
    """

    def cost_of(size: float) -> float:
        if costs is None:
            return 0.0
        return costs.compute_fill_costs(side=side, quantity=size, price=price, is_maker=False).total

    if side is OrderSide.BUY:
        needed = quantity * price + cost_of(quantity)
        if needed > cash and costs is not None:
            quantity *= max(cash, 0.0) / needed
        if quantity * price < 1.0:
            return None
        cost = cost_of(quantity)
        total = held + quantity
        return Booked(
            quantity=quantity,
            cost=cost,
            cash=cash - (quantity * price + cost),
            held=total,
            average=(held * average + quantity * price) / total,
            realized=None,
        )
    if held <= 0.0:
        return None
    quantity = min(quantity, held)
    cost = cost_of(quantity)
    left = held - quantity
    gone = left * price < 0.01
    return Booked(
        quantity=quantity,
        cost=cost,
        cash=cash + quantity * price - cost,
        held=0.0 if gone else left,
        average=0.0 if gone else average,
        realized=(price - average) * quantity - cost,
    )
