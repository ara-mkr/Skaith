"""Shared Strategy protocol used identically by backtest and live execution."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

import polars as pl

from helix.domain.trading import OrderSide, OrderType, Signal, TimeInForce


class BarSlice(Protocol):
    """Read-only current-bar market snapshot keyed by symbol."""

    timestamp: datetime

    def symbols(self) -> list[str]: ...

    def close(self, symbol: str) -> float | None: ...

    def open(self, symbol: str) -> float | None: ...

    def volume(self, symbol: str) -> float | None: ...


class DataView(Protocol):
    """Point-in-time data accessor enforcing `as_of <= ctx.now`."""

    def get(
        self,
        symbols: list[str],
        *,
        as_of: datetime,
        lookback: int | None = None,
    ) -> pl.DataFrame: ...


class Context(Protocol):
    """Execution context shared between backtesting and live trading."""

    @property
    def now(self) -> datetime: ...

    @property
    def data(self) -> DataView: ...

    @property
    def cash(self) -> float: ...

    @property
    def equity(self) -> float: ...

    def position_qty(self, symbol: str) -> float: ...

    def submit_order(
        self,
        symbol: str,
        side: OrderSide,
        quantity: float,
        *,
        order_type: OrderType = OrderType.MARKET,
        limit_price: float | None = None,
        stop_price: float | None = None,
        time_in_force: TimeInForce = TimeInForce.GTC,
        take_profit: float | None = None,
        stop_loss: float | None = None,
        strategy_name: str = "",
        hard_to_borrow: bool = False,
    ) -> str: ...

    def cancel_order(self, order_id: str) -> bool: ...


class Strategy(Protocol):
    """Strategy interface implemented by all rule, ML, and ensemble strategies."""

    name: str

    def warmup_bars(self) -> int: ...

    def on_bar(self, ctx: Context, bars: BarSlice) -> list[Signal]: ...
