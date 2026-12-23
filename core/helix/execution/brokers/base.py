from __future__ import annotations

from collections.abc import Iterator
from typing import Protocol

from pydantic import BaseModel

from helix.domain.trading import Fill, Order


class BrokerAccount(BaseModel):
    equity: float
    cash: float
    buying_power: float
    is_paper: bool


class BrokerPosition(BaseModel):
    symbol: str
    quantity: float
    avg_entry_price: float
    market_price: float


class Broker(Protocol):
    name: str
    is_paper: bool

    def submit(self, order: Order) -> Order: ...

    def cancel(self, order_id: str) -> bool: ...

    def positions(self) -> list[BrokerPosition]: ...

    def account(self) -> BrokerAccount: ...

    def stream_fills(self) -> Iterator[Fill]: ...
