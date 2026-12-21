"""Unified broker adapters: PaperSimBroker, AlpacaBroker (paper default), CcxtBroker (sandbox)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any, Protocol

from pydantic import BaseModel

from helix.domain.trading import Fill, Order, OrderSide, OrderStatus, OrderType
from helix.execution.live_gate import LiveTradingLockedError


class BrokerAccount(BaseModel):
    """Normalized broker account valuation snapshot."""

    equity: float
    cash: float
    buying_power: float
    is_paper: bool


class BrokerPosition(BaseModel):
    """Normalized broker position snapshot."""

    symbol: str
    quantity: float
    avg_entry_price: float
    market_price: float


class Broker(Protocol):
    """Shared execution adapter interface."""

    name: str
    is_paper: bool

    def submit(self, order: Order) -> Order: ...

    def cancel(self, order_id: str) -> bool: ...

    def positions(self) -> list[BrokerPosition]: ...

    def account(self) -> BrokerAccount: ...

    def stream_fills(self) -> Iterator[Fill]: ...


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


class AlpacaBroker:
    """Alpaca TradingClient adapter — paper endpoint by default."""

    name = "alpaca"

    def __init__(
        self,
        api_key: str,
        secret_key: str,
        *,
        paper: bool = True,
        live_gate_unlocked: bool = False,
        client: Any | None = None,
    ) -> None:
        if not paper and not live_gate_unlocked:
            raise LiveTradingLockedError(
                "Refusing to initialize live AlpacaBroker without unlocked live gate"
            )
        self._api_key = api_key
        self._secret_key = secret_key
        self.is_paper = paper
        self._client = client

    def _get_client(self) -> Any:
        if self._client is None:
            from alpaca.trading.client import TradingClient

            self._client = TradingClient(
                api_key=self._api_key,
                secret_key=self._secret_key,
                paper=self.is_paper,
            )
        return self._client

    def submit(self, order: Order) -> Order:
        from alpaca.trading.enums import OrderSide as AlpacaSide
        from alpaca.trading.enums import TimeInForce as AlpacaTIF
        from alpaca.trading.requests import MarketOrderRequest

        req = MarketOrderRequest(
            symbol=order.symbol.upper(),
            qty=order.quantity,
            side=AlpacaSide.BUY if order.side is OrderSide.BUY else AlpacaSide.SELL,
            time_in_force=AlpacaTIF.DAY,
            client_order_id=order.client_order_id or order.order_id,
        )
        resp = self._get_client().submit_order(req)
        order.order_id = str(getattr(resp, "id", order.order_id))
        order.status = OrderStatus.ACCEPTED
        return order

    def cancel(self, order_id: str) -> bool:
        self._get_client().cancel_order_by_id(order_id)
        return True

    def positions(self) -> list[BrokerPosition]:
        raw = self._get_client().get_all_positions()
        return [
            BrokerPosition(
                symbol=str(p.symbol).upper(),
                quantity=float(p.qty),
                avg_entry_price=float(p.avg_entry_price),
                market_price=float(p.current_price),
            )
            for p in raw
        ]

    def account(self) -> BrokerAccount:
        acct = self._get_client().get_account()
        return BrokerAccount(
            equity=float(acct.equity),
            cash=float(acct.cash),
            buying_power=float(acct.buying_power),
            is_paper=self.is_paper,
        )

    def stream_fills(self) -> Iterator[Fill]:
        return iter(())


class CcxtBroker:
    """ccxt exchange execution adapter — sandbox mode by default."""

    name = "ccxt"

    def __init__(
        self,
        exchange_id: str = "binance",
        *,
        api_key: str = "",
        secret: str = "",
        sandbox: bool = True,
        live_gate_unlocked: bool = False,
        exchange: Any | None = None,
    ) -> None:
        if not sandbox and not live_gate_unlocked:
            raise LiveTradingLockedError(
                "Refusing to initialize live CcxtBroker without unlocked live gate"
            )
        self.exchange_id = exchange_id.lower()
        self.is_paper = sandbox
        self._api_key = api_key
        self._secret = secret
        self._exchange = exchange

    def _get_exchange(self) -> Any:
        if self._exchange is None:
            import ccxt

            cls = getattr(ccxt, self.exchange_id)
            ex = cls(
                {
                    "apiKey": self._api_key,
                    "secret": self._secret,
                    "enableRateLimit": True,
                }
            )
            if self.is_paper and hasattr(ex, "set_sandbox_mode"):
                ex.set_sandbox_mode(True)
            self._exchange = ex
        return self._exchange

    def submit(self, order: Order) -> Order:
        ex = self._get_exchange()
        params = {"clientOrderId": order.client_order_id} if order.client_order_id else {}
        resp = ex.create_order(
            symbol=order.symbol.upper(),
            type=order.order_type.value,
            side=order.side.value,
            amount=order.quantity,
            price=order.limit_price,
            params=params,
        )
        order.order_id = str(resp.get("id", order.order_id))
        order.status = OrderStatus.ACCEPTED
        return order

    def cancel(self, order_id: str) -> bool:
        self._get_exchange().cancel_order(order_id)
        return True

    def positions(self) -> list[BrokerPosition]:
        bal = self._get_exchange().fetch_balance()
        totals = bal.get("total") or {}
        return [
            BrokerPosition(
                symbol=str(sym).upper(),
                quantity=float(qty),
                avg_entry_price=0.0,
                market_price=0.0,
            )
            for sym, qty in totals.items()
            if float(qty) > 0.0
        ]

    def account(self) -> BrokerAccount:
        bal = self._get_exchange().fetch_balance()
        usdt = float((bal.get("free") or {}).get("USDT", 0.0))
        return BrokerAccount(equity=usdt, cash=usdt, buying_power=usdt, is_paper=self.is_paper)

    def stream_fills(self) -> Iterator[Fill]:
        return iter(())
