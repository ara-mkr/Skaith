"""Deterministic bar-level fill simulation engine.

Invariants:
- An order created on bar `t` (`order.created_at`) can fill only on a strictly
  later bar (`bar_time > order.created_at`), never at the close that generated it.
- Limit orders fill only when market price trades strictly *through* the limit
  (`low < limit_price` for buy, `high > limit_price` for sell).
- Fill quantities are capped at `max_participation_rate * bar_volume`.
- Maintained at 100% branch coverage.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from helix.domain.trading import Order, OrderSide, OrderStatus, OrderType, TimeInForce


@dataclass(frozen=True, slots=True)
class BarQuote:
    """Minimal OHLCV slice passed to the fill matcher."""

    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True, slots=True)
class FillCandidate:
    """Unsigned raw fill candidate before transaction cost adjustments."""

    quantity: float
    price: float
    is_maker: bool


def _limit_price_if_traded_through(order: Order, bar: BarQuote) -> float | None:
    limit_price = order.limit_price
    if limit_price is None:
        return None
    if order.side is OrderSide.BUY:
        if bar.low < limit_price:
            return bar.open if bar.open < limit_price else limit_price
        return None
    if bar.high > limit_price:
        return bar.open if bar.open > limit_price else limit_price
    return None


def _evaluate_stop(
    order: Order, bar: BarQuote, fill_qty: float, *, is_limit: bool
) -> FillCandidate | None:
    if not order.triggered:
        stop_price = order.stop_price
        if stop_price is None:
            return None
        triggered = bar.high >= stop_price if order.side is OrderSide.BUY else bar.low <= stop_price
        if not triggered:
            return None
        order.triggered = True

    if is_limit:
        limit_fill = _limit_price_if_traded_through(order, bar)
        if limit_fill is None:
            return None
        return FillCandidate(quantity=fill_qty, price=limit_fill, is_maker=True)

    stop_price = order.stop_price
    if stop_price is None:
        return None
    fill_price = (
        max(bar.open, stop_price) if order.side is OrderSide.BUY else min(bar.open, stop_price)
    )
    return FillCandidate(quantity=fill_qty, price=fill_price, is_maker=False)


def evaluate_order_fill(
    order: Order,
    bar: BarQuote,
    *,
    max_participation_rate: float = 0.05,
) -> FillCandidate | None:
    """Evaluate whether `order` fills on `bar` and return raw quantity/price or None."""
    if order.status in {OrderStatus.FILLED, OrderStatus.CANCELED, OrderStatus.REJECTED}:
        return None
    if bar.timestamp <= order.created_at:
        return None
    remaining = order.remaining_quantity
    if remaining <= 0.0 or bar.volume <= 0.0 or max_participation_rate <= 0.0:
        return None

    max_qty = bar.volume * max_participation_rate
    fill_qty = min(remaining, max_qty)
    if fill_qty <= 0.0:
        return None

    if order.order_type is OrderType.MARKET:
        return FillCandidate(quantity=fill_qty, price=bar.open, is_maker=False)

    if order.order_type is OrderType.LIMIT:
        limit_fill = _limit_price_if_traded_through(order, bar)
        if limit_fill is None:
            return None
        return FillCandidate(quantity=fill_qty, price=limit_fill, is_maker=True)

    if order.order_type is OrderType.STOP:
        return _evaluate_stop(order, bar, fill_qty, is_limit=False)

    # OrderType.STOP_LIMIT
    return _evaluate_stop(order, bar, fill_qty, is_limit=True)


def should_expire_order(order: Order, bar_timestamp: datetime) -> bool:
    """Return True if an unfilled active order expires at the end of `bar_timestamp`."""
    if order.status in {OrderStatus.FILLED, OrderStatus.CANCELED, OrderStatus.REJECTED}:
        return False
    if bar_timestamp <= order.created_at:
        return False
    if order.time_in_force is TimeInForce.IOC:
        return True
    if order.time_in_force is TimeInForce.DAY:
        return bar_timestamp.date() > order.created_at.date()
    return False


def build_bracket_children(
    parent_order: Order,
    fill_quantity: float,
    fill_timestamp: datetime,
    *,
    oco_group_id: str,
    tp_order_id: str,
    sl_order_id: str,
) -> list[Order]:
    """Create OCO take-profit and stop-loss child orders after a parent entry fills."""
    exit_side = OrderSide.SELL if parent_order.side is OrderSide.BUY else OrderSide.BUY
    children: list[Order] = []

    if parent_order.take_profit is not None:
        children.append(
            Order(
                order_id=tp_order_id,
                symbol=parent_order.symbol,
                side=exit_side,
                order_type=OrderType.LIMIT,
                quantity=fill_quantity,
                limit_price=parent_order.take_profit,
                time_in_force=TimeInForce.GTC,
                created_at=fill_timestamp,
                strategy_name=parent_order.strategy_name,
                parent_order_id=parent_order.order_id,
                oco_group_id=oco_group_id,
                status=OrderStatus.ACCEPTED,
            )
        )

    if parent_order.stop_loss is not None:
        children.append(
            Order(
                order_id=sl_order_id,
                symbol=parent_order.symbol,
                side=exit_side,
                order_type=OrderType.STOP,
                quantity=fill_quantity,
                stop_price=parent_order.stop_loss,
                time_in_force=TimeInForce.GTC,
                created_at=fill_timestamp,
                strategy_name=parent_order.strategy_name,
                parent_order_id=parent_order.order_id,
                oco_group_id=oco_group_id,
                status=OrderStatus.ACCEPTED,
            )
        )

    return children
