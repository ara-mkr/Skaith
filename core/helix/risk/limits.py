"""Deterministic risk limit configuration, state snapshot, and decision models."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from pydantic import BaseModel, Field


class RiskLimits(BaseModel):
    """Hard deterministic risk limits enforced before every order."""

    max_position_pct: float = Field(default=0.20, gt=0.0, le=1.0)
    max_order_notional: float = Field(default=25_000.0, gt=0.0)
    max_gross_exposure_pct: float = Field(default=1.0, gt=0.0)
    max_net_exposure_pct: float = Field(default=1.0, gt=0.0)
    max_leverage: float = Field(default=1.0, gt=0.0)
    max_daily_loss_pct: float = Field(default=0.02, gt=0.0, le=1.0)
    max_drawdown_pct: float = Field(default=0.10, gt=0.0, le=1.0)
    max_orders_per_minute: int = Field(default=20, ge=1)
    fat_finger_pct: float = Field(default=0.05, gt=0.0, le=1.0)
    max_data_age_seconds: float = Field(default=300.0, gt=0.0)
    restricted_symbols: frozenset[str] = Field(default_factory=frozenset)
    enforce_trading_hours: bool = False
    market_open_utc_hour: int = Field(default=14, ge=0, le=23)
    market_close_utc_hour: int = Field(default=21, ge=1, le=24)


@dataclass(slots=True)
class RiskState:
    """Current portfolio and operational state evaluated by `RiskEngine`."""

    equity: float
    day_start_equity: float
    peak_equity: float
    positions_value: dict[str, float] = field(default_factory=dict)
    recent_order_timestamps: list[datetime] = field(default_factory=list)
    seen_client_order_ids: set[str] = field(default_factory=set)
    reconciliation_mismatch: bool = False


@dataclass(frozen=True, slots=True)
class RiskDecision:
    """Deterministic approval or rejection outcome for a single order."""

    approved: bool
    reason: str
    triggered_kill_switch: bool = False
