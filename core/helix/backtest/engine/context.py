from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

import numpy as np
import numpy.typing as npt

from helix.backtest.accounting import PortfolioAccount
from helix.domain.trading import (
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
    TimeInForce,
)

if TYPE_CHECKING:
    pass
from helix.backtest.engine.matrix import _MarketMatrix
from helix.backtest.engine.views import BacktestDataView


class BacktestContext:
    def __init__(
        self,
        matrix: _MarketMatrix,
        account: PortfolioAccount,
        open_orders: dict[str, Order],
        last_price_vec: npt.NDArray[np.float64],
    ) -> None:
        self._matrix = matrix
        self._account = account
        self._open_orders = open_orders
        self._last_price_vec = last_price_vec
        self._t = 0
        self._now = matrix.timestamps[0]
        self._order_seq = 0
        self._rejected_orders = 0
        self._data = BacktestDataView(
            matrix=matrix,
            get_now=lambda: self._now,
            get_t=lambda: self._t,
        )

    def _advance(self, t: int) -> None:
        self._t = t
        self._now = self._matrix.timestamps[t]

    @property
    def now(self) -> datetime:
        return self._now

    @property
    def data(self) -> BacktestDataView:
        return self._data

    @property
    def cash(self) -> float:
        return self._account.cash

    @property
    def equity(self) -> float:
        return self._account.equity()

    def position_qty(self, symbol: str) -> float:
        pos = self._account.positions.get(symbol)
        return pos.quantity if pos is not None else 0.0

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
    ) -> str:
        self._order_seq += 1
        order_id = f"ord-{self._order_seq}"
        s_idx = self._matrix.sym_to_idx.get(symbol)
        last_px = float(self._last_price_vec[s_idx]) if s_idx is not None else 0.0
        est_price = limit_price or stop_price or last_px
        ok, reason = self._account.can_submit_order(
            symbol,
            side,
            quantity,
            est_price,
            hard_to_borrow=hard_to_borrow,
        )
        order = Order(
            order_id=order_id,
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            limit_price=limit_price,
            stop_price=stop_price,
            time_in_force=time_in_force,
            take_profit=take_profit,
            stop_loss=stop_loss,
            created_at=self._now,
            strategy_name=strategy_name,
            hard_to_borrow=hard_to_borrow,
            status=OrderStatus.ACCEPTED if ok else OrderStatus.REJECTED,
            reject_reason=reason,
        )
        if ok:
            self._open_orders[order_id] = order
        else:
            self._rejected_orders += 1
        return order_id

    def submit_targets(
        self, targets: dict[str, float], *, min_trade: float = 0.0, strategy_name: str = ""
    ) -> None:
        """Replace working orders with the trades that move the book to `targets` weights."""
        for oid in list(self._open_orders):
            self.cancel_order(oid)
        equity = self.equity
        if equity <= 0.0:
            return
        held = {s for s, p in self._account.positions.items() if abs(p.quantity) > 1e-12}
        plan: list[tuple[float, str, float]] = []
        for sym in sorted(held | set(targets)):
            price = float(self._last_price_vec[self._matrix.sym_to_idx[sym]])
            if price <= 0.0:
                continue
            want, have = targets.get(sym, 0.0), self.position_qty(sym)
            change = want - have * price / equity
            if want > 0.0 and abs(change) < min_trade:
                continue
            qty = -have if want <= 0.0 else change * equity / price
            if abs(qty) * price >= 1.0:
                plan.append((change, sym, qty))
        for _change, sym, qty in sorted(plan):
            self._order_seq += 1
            order = Order(
                order_id=f"ord-{self._order_seq}",
                symbol=sym,
                side=OrderSide.BUY if qty > 0.0 else OrderSide.SELL,
                order_type=OrderType.MARKET,
                quantity=abs(qty),
                time_in_force=TimeInForce.GTC,
                created_at=self._now,
                strategy_name=strategy_name,
                status=OrderStatus.ACCEPTED,
            )
            self._open_orders[order.order_id] = order

    def cancel_order(self, order_id: str) -> bool:
        order = self._open_orders.pop(order_id, None)
        if order is None:
            return False
        order.status = OrderStatus.CANCELED
        return True
