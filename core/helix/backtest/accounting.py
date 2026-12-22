"""Cash and margin portfolio accounting, FIFO trade ledger, and PDT tracking."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import date, datetime

from helix.domain.trading import Fill, OrderSide, PDTWarning, Position, TradeRecord


@dataclass(slots=True)
class _OpenLot:
    side: OrderSide
    quantity: float
    price: float
    timestamp: datetime
    entry_cost: float
    strategy_name: str


def _business_day_diff(start: date, end: date) -> int:
    if end <= start:
        return 0
    days = 0
    current = start.toordinal()
    target = end.toordinal()
    for ordinal in range(current + 1, target + 1):
        if date.fromordinal(ordinal).weekday() < 5:
            days += 1
    return days


class PortfolioAccount:
    """Tracks cash, positions, buying power, FIFO round-trip trades, and PDT warnings."""

    def __init__(
        self,
        initial_cash: float,
        *,
        allow_short: bool = True,
        margin_enabled: bool = False,
        max_leverage: float = 1.0,
        is_crypto: bool = False,
        pdt_equity_threshold: float = 25_000.0,
    ) -> None:
        self.initial_cash = initial_cash
        self.cash = initial_cash
        self.allow_short = allow_short
        self.margin_enabled = margin_enabled
        self.max_leverage = max(1.0, max_leverage) if margin_enabled else 1.0
        self.is_crypto = is_crypto
        self.pdt_equity_threshold = pdt_equity_threshold

        self.positions: dict[str, Position] = {}
        self.trades: list[TradeRecord] = []
        self.fills: list[Fill] = []
        self.pdt_warnings: list[PDTWarning] = []
        self.total_commission = 0.0
        self.total_regulatory_fee = 0.0
        self.total_spread_cost = 0.0
        self.total_slippage_cost = 0.0
        self.total_borrow_paid = 0.0
        self.total_funding_paid = 0.0

        self._lots: dict[str, deque[_OpenLot]] = {}
        self._day_trades: deque[date] = deque()

    def total_market_value(self) -> float:
        return sum(p.market_value for p in self.positions.values())

    def gross_exposure(self) -> float:
        return sum(abs(p.market_value) for p in self.positions.values())

    def equity(self) -> float:
        return self.cash + self.total_market_value()

    def available_buying_power(self) -> float:
        eq = self.equity()
        return max(0.0, eq * self.max_leverage - self.gross_exposure())

    def can_submit_order(
        self,
        symbol: str,
        side: OrderSide,
        quantity: float,
        estimated_price: float,
        *,
        hard_to_borrow: bool = False,
    ) -> tuple[bool, str]:
        """Basic cash/margin/short pre-check inside the simulation ledger."""
        if quantity <= 0.0 or estimated_price <= 0.0:
            return False, "invalid_quantity_or_price"

        current_qty = self.positions[symbol].quantity if symbol in self.positions else 0.0
        signed_delta = quantity if side is OrderSide.BUY else -quantity
        projected_qty = current_qty + signed_delta

        # Reject opening or increasing a short if shorting is disallowed or HTB.
        if projected_qty < -1e-12 and abs(projected_qty) > abs(min(current_qty, 0.0)) + 1e-12:
            if not self.allow_short:
                return False, "short_selling_disabled"
            if hard_to_borrow:
                return False, "hard_to_borrow"

        # Allow position-reducing orders even when buying power is tight.
        is_reducing = abs(projected_qty) < abs(current_qty) - 1e-12
        if is_reducing:
            return True, ""

        incremental_notional = (abs(projected_qty) - abs(current_qty)) * estimated_price
        if not self.margin_enabled:
            if side is OrderSide.BUY and incremental_notional > self.cash + 1e-6:
                return False, "insufficient_cash"
        elif incremental_notional > self.available_buying_power() + 1e-6:
            return False, "insufficient_buying_power"

        return True, ""

    def apply_fill(self, fill: Fill, *, strategy_name: str = "") -> None:
        """Apply a fill to cash, positions, cost accumulators, and FIFO trade ledger."""
        self.fills.append(fill)
        self.total_commission += fill.commission
        self.total_regulatory_fee += fill.regulatory_fee
        self.total_spread_cost += fill.spread_cost
        self.total_slippage_cost += fill.slippage_cost

        pos = self.positions.get(fill.symbol)
        if pos is None:
            pos = Position(symbol=fill.symbol, market_price=fill.price)
            self.positions[fill.symbol] = pos
        pos.market_price = fill.price

        # Update cash: buys spend notional + costs; sells receive notional - costs.
        if fill.side is OrderSide.BUY:
            self.cash -= fill.notional + fill.total_cost
            signed_qty = fill.quantity
        else:
            self.cash += fill.notional - fill.total_cost
            signed_qty = -fill.quantity

        lots = self._lots.setdefault(fill.symbol, deque())
        remaining_to_match = fill.quantity
        cost_per_unit = fill.total_cost / fill.quantity if fill.quantity > 0.0 else 0.0

        while remaining_to_match > 1e-12 and lots and lots[0].side is not fill.side:
            lot = lots[0]
            matched = min(remaining_to_match, lot.quantity)
            entry_cost_share = lot.entry_cost * (matched / lot.quantity)
            exit_cost_share = cost_per_unit * matched
            if lot.side is OrderSide.BUY:
                gross_pnl = matched * (fill.price - lot.price)
            else:
                gross_pnl = matched * (lot.price - fill.price)
            total_trade_costs = entry_cost_share + exit_cost_share
            net_pnl = gross_pnl - total_trade_costs
            pos.realized_pnl += gross_pnl

            self.trades.append(
                TradeRecord(
                    symbol=fill.symbol,
                    side=lot.side,
                    quantity=matched,
                    entry_time=lot.timestamp,
                    exit_time=fill.timestamp,
                    entry_price=lot.price,
                    exit_price=fill.price,
                    gross_pnl=gross_pnl,
                    costs=total_trade_costs,
                    net_pnl=net_pnl,
                    strategy_name=lot.strategy_name or strategy_name,
                )
            )

            if not self.is_crypto and lot.timestamp.date() == fill.timestamp.date():
                self._record_day_trade(fill.timestamp, fill.symbol)

            lot.quantity -= matched
            lot.entry_cost -= entry_cost_share
            if lot.quantity <= 1e-12:
                lots.popleft()
            remaining_to_match -= matched

        if remaining_to_match > 1e-12:
            lots.append(
                _OpenLot(
                    side=fill.side,
                    quantity=remaining_to_match,
                    price=fill.price,
                    timestamp=fill.timestamp,
                    entry_cost=cost_per_unit * remaining_to_match,
                    strategy_name=strategy_name,
                )
            )

        # Recompute position signed quantity and average entry price from remaining lots.
        new_qty = pos.quantity + signed_qty
        if abs(new_qty) <= 1e-12:
            pos.quantity = 0.0
            pos.avg_price = 0.0
        else:
            total_lot_qty = sum(lot.quantity for lot in lots)
            weighted = sum(lot.quantity * lot.price for lot in lots)
            pos.quantity = new_qty
            pos.avg_price = weighted / total_lot_qty if total_lot_qty > 0.0 else fill.price

    def apply_borrow_charge(self, symbol: str, charge: float) -> None:
        if charge <= 0.0:
            return
        self.cash -= charge
        self.total_borrow_paid += charge
        if symbol in self.positions:
            self.positions[symbol].borrow_accrued += charge

    def apply_funding_payment(self, symbol: str, payment: float) -> None:
        if payment == 0.0:
            return
        self.cash -= payment
        self.total_funding_paid += payment
        if symbol in self.positions:
            self.positions[symbol].funding_accrued += payment

    def _record_day_trade(self, timestamp: datetime, symbol: str) -> None:
        trade_date = timestamp.date()
        self._day_trades.append(trade_date)
        while self._day_trades and _business_day_diff(self._day_trades[0], trade_date) >= 5:
            self._day_trades.popleft()
        eq = self.equity()
        if eq < self.pdt_equity_threshold and len(self._day_trades) >= 4:
            self.pdt_warnings.append(
                PDTWarning(
                    timestamp=timestamp,
                    equity=eq,
                    day_trades_in_window=len(self._day_trades),
                    symbol=symbol,
                )
            )
