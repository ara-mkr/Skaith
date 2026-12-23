from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime

from helix.domain.trading import Fill, Order, OrderSide, OrderStatus, OrderType
from helix.execution.brokers.base import BrokerAccount, BrokerPosition


class PaperSimBroker:
    """Deterministic in-process paper broker with idempotent client_order_id handling."""

    name = "paper_sim"
    is_paper = True

    def __init__(self, initial_cash: float = 100_000.0) -> None:
        self.cash = initial_cash
        self._prices: dict[str, float] = {}
        self._positions: dict[str, BrokerPosition] = {}
        self._orders: dict[str, Order] = {}
        self._by_cid: dict[str, Order] = {}
        self._fill_queue: list[Fill] = []
        self._fill_seq = 0

    def set_market_price(self, symbol: str, price: float) -> None:
        sym = symbol.upper()
        self._prices[sym] = float(price)
        if sym in self._positions:
            pos = self._positions[sym]
            self._positions[sym] = pos.model_copy(update={"market_price": float(price)})

    def submit(self, order: Order) -> Order:
        if order.client_order_id and order.client_order_id in self._by_cid:
            return self._by_cid[order.client_order_id]

        sym = order.symbol.upper()
        price = order.limit_price or self._prices.get(sym, 0.0)
        if price <= 0.0 or order.quantity <= 0.0:
            order.status = OrderStatus.REJECTED
            order.reject_reason = "missing_price_or_invalid_quantity"
            self._orders[order.order_id] = order
            return order

        notional = order.quantity * price
        if order.side is OrderSide.BUY:
            self.cash -= notional
            delta = order.quantity
        else:
            self.cash += notional
            delta = -order.quantity

        cur = self._positions.get(sym)
        old_qty = cur.quantity if cur else 0.0
        old_avg = cur.avg_entry_price if cur else 0.0
        new_qty = old_qty + delta
        if old_qty * delta > 0.0:  # adding to a position: quantity-weighted entry
            avg_entry = (abs(old_qty) * old_avg + abs(delta) * price) / abs(new_qty)
        elif old_qty * new_qty > 0.0:  # partial close keeps the original entry
            avg_entry = old_avg
        else:  # opened from flat, or crossed through zero
            avg_entry = price
        if abs(new_qty) <= 1e-12:
            self._positions.pop(sym, None)
        else:
            self._positions[sym] = BrokerPosition(
                symbol=sym,
                quantity=new_qty,
                avg_entry_price=avg_entry,
                market_price=price,
            )

        order.filled_quantity = order.quantity
        order.status = OrderStatus.FILLED
        self._orders[order.order_id] = order
        if order.client_order_id:
            self._by_cid[order.client_order_id] = order

        self._fill_seq += 1
        self._fill_queue.append(
            Fill(
                fill_id=f"pf-{self._fill_seq}",
                order_id=order.order_id,
                symbol=sym,
                side=order.side,
                quantity=order.quantity,
                price=price,
                timestamp=datetime.now(tz=UTC),
            )
        )
        return order

    def cancel(self, order_id: str) -> bool:
        order = self._orders.get(order_id)
        if order is None or order.status in {
            OrderStatus.FILLED,
            OrderStatus.CANCELED,
            OrderStatus.REJECTED,
        }:
            return False
        order.status = OrderStatus.CANCELED
        return True

    def cancel_all(self) -> int:
        canceled = 0
        for order in self._orders.values():
            if order.status in {OrderStatus.NEW, OrderStatus.ACCEPTED, OrderStatus.PARTIAL}:
                order.status = OrderStatus.CANCELED
                canceled += 1
        return canceled

    def flatten_all(self) -> int:
        flattened = 0
        for pos in list(self._positions.values()):
            side = OrderSide.SELL if pos.quantity > 0.0 else OrderSide.BUY
            close_order = Order(
                order_id=f"flat-{pos.symbol}-{self._fill_seq + 1}",
                client_order_id=f"flat-{pos.symbol}-{self._fill_seq + 1}",
                symbol=pos.symbol,
                side=side,
                order_type=OrderType.MARKET,
                quantity=abs(pos.quantity),
                created_at=datetime.now(tz=UTC),
            )
            self.submit(close_order)
            flattened += 1
        return flattened

    def positions(self) -> list[BrokerPosition]:
        return list(self._positions.values())

    def account(self) -> BrokerAccount:
        pos_val = sum(p.quantity * p.market_price for p in self._positions.values())
        eq = self.cash + pos_val
        return BrokerAccount(
            equity=eq, cash=self.cash, buying_power=max(0.0, self.cash), is_paper=True
        )

    def stream_fills(self) -> Iterator[Fill]:
        items = list(self._fill_queue)
        self._fill_queue.clear()
        yield from items
