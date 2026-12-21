"""Pure trading, execution, signal, and portfolio types shared by backtest and live."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class LookAheadError(RuntimeError):
    """Raised when strategy or research code attempts to access data past `ctx.now`."""


class OrderSide(StrEnum):
    """Order direction."""

    BUY = "buy"
    SELL = "sell"


class OrderType(StrEnum):
    """Supported order types."""

    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"


class TimeInForce(StrEnum):
    """Order lifetime instruction."""

    DAY = "day"
    GTC = "gtc"
    IOC = "ioc"


class OrderStatus(StrEnum):
    """Persisted order state machine."""

    NEW = "new"
    ACCEPTED = "accepted"
    PARTIAL = "partial"
    FILLED = "filled"
    CANCELED = "canceled"
    REJECTED = "rejected"


@dataclass(slots=True)
class Order:
    """Trading order submitted by an engine or execution adapter."""

    order_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: float
    created_at: datetime
    time_in_force: TimeInForce = TimeInForce.GTC
    limit_price: float | None = None
    stop_price: float | None = None
    take_profit: float | None = None
    stop_loss: float | None = None
    client_order_id: str = ""
    strategy_name: str = ""
    parent_order_id: str | None = None
    oco_group_id: str | None = None
    hard_to_borrow: bool = False
    status: OrderStatus = OrderStatus.NEW
    filled_quantity: float = 0.0
    triggered: bool = False
    reject_reason: str = ""

    @property
    def remaining_quantity(self) -> float:
        return max(0.0, self.quantity - self.filled_quantity)


@dataclass(frozen=True, slots=True)
class Fill:
    """Executed fill produced by simulation or broker."""

    fill_id: str
    order_id: str
    symbol: str
    side: OrderSide
    quantity: float
    price: float
    timestamp: datetime
    commission: float = 0.0
    regulatory_fee: float = 0.0
    spread_cost: float = 0.0
    slippage_cost: float = 0.0
    is_maker: bool = False

    @property
    def notional(self) -> float:
        return self.quantity * self.price

    @property
    def total_cost(self) -> float:
        return self.commission + self.regulatory_fee + self.spread_cost + self.slippage_cost


@dataclass(slots=True)
class Position:
    """Open signed position for a single symbol (positive = long, negative = short)."""

    symbol: str
    quantity: float = 0.0
    avg_price: float = 0.0
    market_price: float = 0.0
    realized_pnl: float = 0.0
    borrow_accrued: float = 0.0
    funding_accrued: float = 0.0

    @property
    def market_value(self) -> float:
        return self.quantity * self.market_price

    @property
    def cost_basis(self) -> float:
        return self.quantity * self.avg_price

    @property
    def unrealized_pnl(self) -> float:
        return self.quantity * (self.market_price - self.avg_price)


@dataclass(frozen=True, slots=True)
class Signal:
    """Normalized strategy signal passed to the portfolio / combiner."""

    symbol: str
    timestamp: datetime
    strength: float
    strategy_name: str
    target_weight: float | None = None
    metadata: dict[str, float | str | bool] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class EquityPoint:
    """Point-in-time portfolio valuation snapshot."""

    timestamp: datetime
    cash: float
    positions_value: float
    equity: float
    gross_exposure: float
    net_exposure: float
    leverage: float
    realized_pnl: float
    unrealized_pnl: float
    borrow_paid: float
    funding_paid: float


@dataclass(frozen=True, slots=True)
class TradeRecord:
    """Closed round-trip trade used for hit rate, profit factor, and holding time."""

    symbol: str
    side: OrderSide
    quantity: float
    entry_time: datetime
    exit_time: datetime
    entry_price: float
    exit_price: float
    gross_pnl: float
    costs: float
    net_pnl: float
    strategy_name: str = ""

    @property
    def holding_seconds(self) -> float:
        return (self.exit_time - self.entry_time).total_seconds()


@dataclass(frozen=True, slots=True)
class PDTWarning:
    """Pattern Day Trader warning for equity accounts under $25,000."""

    timestamp: datetime
    equity: float
    day_trades_in_window: int
    symbol: str
