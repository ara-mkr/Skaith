from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from helix.domain.trading import Fill, Order, OrderSide, OrderStatus
from helix.execution.brokers.base import BrokerAccount, BrokerPosition
from helix.execution.live_gate import LiveTradingLockedError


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
