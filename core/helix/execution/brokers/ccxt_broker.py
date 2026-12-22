from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from helix.domain.trading import Fill, Order, OrderStatus
from helix.execution.brokers.base import BrokerAccount, BrokerPosition
from helix.execution.live_gate import LiveTradingLockedError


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
