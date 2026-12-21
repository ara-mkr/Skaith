"""Isolated paper-only Quant Spaces engine.

Design invariants:
- Strictly paper mode (`mode = "paper"`). Real-money execution stays locked behind
  the Phase 7/9 three-gate lock.
- LLMs never place orders. Deterministic signals enter, hold, liquidate back to cash,
  and re-enter under hard cash/exposure caps (no margin, no martingale).
- Automatic circuit breaker: consistent losses, max drawdown, or capital-floor breach
  flattens positions to cash, enters `cooldown` or `depleted`, dispatches an alert,
  writes an audit entry, and creates a structured post-mortem diagnostic.
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from helix.api.state import generate_demo_bars
from helix.audit import AuditLog
from helix.execution.alerts import AlertDispatcher

SpaceStatus = Literal["running", "paused", "cooldown", "depleted"]
RiskProfile = Literal["conservative", "balanced", "aggressive"]

_RISK_PROFILES: dict[RiskProfile, dict[str, float]] = {
    "conservative": {
        "max_alloc_pct": 0.25,
        "stop_loss_pct": 0.03,
        "take_profit_pct": 0.06,
        "default_max_dd": 0.08,
    },
    "balanced": {
        "max_alloc_pct": 0.45,
        "stop_loss_pct": 0.05,
        "take_profit_pct": 0.10,
        "default_max_dd": 0.12,
    },
    "aggressive": {
        "max_alloc_pct": 0.75,
        "stop_loss_pct": 0.07,
        "take_profit_pct": 0.16,
        "default_max_dd": 0.18,
    },
}

_FEE_BPS = 5.0
_MIN_ORDER_USD = 25.0
_MAX_CURVE_POINTS = 240
_MAX_TRADES = 120
_MAX_ALERTS = 50
_MAX_POST_MORTEMS = 20


class SpacePosition(BaseModel):
    symbol: str
    qty: float
    avg_price: float
    last_price: float
    market_value: float
    unrealized_pnl: float


class SpaceTrade(BaseModel):
    trade_id: str
    timestamp: str
    symbol: str
    side: Literal["buy", "sell"]
    qty: float
    price: float
    fee: float
    realized_pnl: float
    reason: str


class SpaceAlert(BaseModel):
    alert_id: str
    timestamp: str
    severity: Literal["info", "warn", "critical"]
    title: str
    message: str


class SpacePostMortem(BaseModel):
    id: str
    timestamp: str
    trigger: str
    summary: str
    stats: dict[str, float | int | str]
    lessons: list[str]
    next_hypotheses: list[str]
    analyst_mode: Literal["deterministic_rules"] = "deterministic_rules"


class QuantSpace(BaseModel):
    id: str
    name: str
    mode: Literal["paper"] = "paper"
    strategy_id: str = "ts_momentum"
    symbols: list[str]
    risk_profile: RiskProfile = "balanced"
    starting_capital: float
    cash: float
    equity: float
    peak_equity: float
    realized_pnl: float = 0.0
    total_fees: float = 0.0
    max_loss_streak: int = 3
    consecutive_losses: int = 0
    max_drawdown_pct: float = 0.12
    min_equity_floor: float
    status: SpaceStatus = "running"
    cooldown_reason: str = ""
    cooldown_until: str | None = None
    bar_cursor: int = 60
    cycles_run: int = 0
    positions: dict[str, SpacePosition] = Field(default_factory=dict)
    equity_curve: list[dict[str, Any]] = Field(default_factory=list)
    trades: list[SpaceTrade] = Field(default_factory=list)
    alerts: list[SpaceAlert] = Field(default_factory=list)
    post_mortems: list[SpacePostMortem] = Field(default_factory=list)
    created_at: str
    updated_at: str
    last_step_at: str | None = None
    demo_data: bool = True


class CreateSpaceRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    symbols: list[str] = Field(default_factory=lambda: ["SPY", "QQQ"], min_length=1, max_length=10)
    strategy_id: str = "ts_momentum"
    starting_capital: float = Field(default=1_000.0, ge=50.0, le=1_000_000.0)
    risk_profile: RiskProfile = "balanced"
    max_loss_streak: int = Field(default=3, ge=1, le=20)
    max_drawdown_pct: float | None = Field(default=None, gt=0.01, le=0.50)
    min_equity_floor_pct: float = Field(default=0.25, ge=0.0, lt=1.0)


def _now_iso() -> str:
    return datetime.now(tz=UTC).isoformat()


def _sma(values: list[float], window: int) -> float:
    slice_vals = values[-window:]
    return sum(slice_vals) / len(slice_vals) if slice_vals else 0.0


def _rsi(closes: list[float], period: int = 14) -> float:
    if len(closes) <= period:
        return 50.0
    deltas = [closes[i] - closes[i - 1] for i in range(len(closes) - period, len(closes))]
    gains = sum(d for d in deltas if d > 0) / period
    losses = sum(-d for d in deltas if d < 0) / period
    if losses <= 1e-12:
        return 100.0 if gains > 0 else 50.0
    rs = gains / losses
    return 100.0 - (100.0 / (1.0 + rs))


def _signal_for_strategy(strategy_id: str, closes: list[float]) -> Literal["buy", "sell", "hold"]:
    """Deterministic point-in-time signal computed strictly from past closes <= cursor."""
    if len(closes) < 25:
        return "hold"
    if strategy_id == "mean_reversion_rsi2":
        rsi_val = _rsi(closes, 6)
        if rsi_val <= 30.0:
            return "buy"
        if rsi_val >= 68.0:
            return "sell"
        return "hold"
    if strategy_id == "vol_overlay":
        fast = _sma(closes, 8)
        slow = _sma(closes, 24)
        rets = [closes[i] / closes[i - 1] - 1.0 for i in range(len(closes) - 15, len(closes))]
        avg_abs = sum(abs(r) for r in rets) / len(rets)
        if fast > slow and avg_abs < 0.025:
            return "buy"
        if fast < slow or avg_abs >= 0.032:
            return "sell"
        return "hold"
    # Default momentum / cross-sectional / crypto trend signal
    fast = _sma(closes, 5)
    slow = _sma(closes, 18)
    if fast > slow * 1.002:
        return "buy"
    if fast < slow * 0.998:
        return "sell"
    return "hold"


def _build_post_mortem(space: QuantSpace, trigger: str, drawdown_pct: float) -> SpacePostMortem:
    closed = [t for t in space.trades if t.side == "sell"]
    wins = sum(1 for t in closed if t.realized_pnl > 0)
    losses = sum(1 for t in closed if t.realized_pnl < 0)
    win_rate = (wins / len(closed) * 100.0) if closed else 0.0
    fee_drag_pct = (
        (space.total_fees / space.starting_capital * 100.0) if space.starting_capital else 0.0
    )

    lessons: list[str] = []
    if space.consecutive_losses >= space.max_loss_streak:
        lessons.append(
            f"Hit {space.consecutive_losses} consecutive losing exits — "
            "strategy regime likely misaligned with recent price chop."
        )
    if drawdown_pct >= space.max_drawdown_pct:
        lessons.append(
            f"Drawdown reached {drawdown_pct * 100:.2f}% "
            f"(limit {space.max_drawdown_pct * 100:.2f}%); positions liquidated to protect cash."
        )
    if space.equity <= space.min_equity_floor:
        lessons.append(
            f"Equity fell to ${space.equity:.2f}, breaching the "
            f"${space.min_equity_floor:.2f} floor."
        )
    if fee_drag_pct >= 0.5:
        lessons.append(
            f"Turnover cost drag reached {fee_drag_pct:.2f}% of starting capital "
            f"(${space.total_fees:.2f} in fees)."
        )
    if not lessons:
        lessons.append("Circuit breaker paused entries cleanly; inspect trade log before resuming.")

    hypotheses = [
        "Widen trend filter / require higher timeframe confirmation to cut whipsaw exits.",
        "Add volatility targeting or reduce `max_alloc_pct` during elevated chop.",
        "Test out-of-sample walk-forward + DSR/PBO in /backtests before re-enabling this sleeve.",
    ]

    summary = (
        f"Space '{space.name}' paused automatically ({trigger}). "
        f"Closed trades: {len(closed)} (win rate {win_rate:.1f}%, "
        f"wins {wins} / losses {losses}), net realized PnL ${space.realized_pnl:+.2f}, "
        f"fees ${space.total_fees:.2f}, peak-to-trough drawdown {drawdown_pct * 100:.2f}%."
    )
    return SpacePostMortem(
        id=f"pm-{uuid.uuid4().hex[:8]}",
        timestamp=_now_iso(),
        trigger=trigger,
        summary=summary,
        stats={
            "closed_trades": len(closed),
            "wins": wins,
            "losses": losses,
            "win_rate_pct": round(win_rate, 1),
            "realized_pnl": round(space.realized_pnl, 2),
            "total_fees": round(space.total_fees, 2),
            "fee_drag_pct": round(fee_drag_pct, 2),
            "drawdown_pct": round(drawdown_pct * 100.0, 2),
            "equity": round(space.equity, 2),
        },
        lessons=lessons,
        next_hypotheses=hypotheses,
    )


class SpaceManager:
    """Thread-safe persisted registry and deterministic cycle engine for Quant Spaces."""

    def __init__(
        self,
        data_dir: Path,
        *,
        audit_log: AuditLog | None = None,
        alerts: AlertDispatcher | None = None,
        series_provider: dict[str, list[dict[str, Any]]] | None = None,
    ) -> None:
        self._data_dir = Path(data_dir)
        self._path = self._data_dir / "spaces.json"
        self._audit = audit_log
        self._alerts = alerts
        self._series_override = series_provider
        self._lock = threading.RLock()
        self._bar_cache: dict[str, list[dict[str, Any]]] = {}
        self._spaces: dict[str, QuantSpace] = {}
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                for entry in raw:
                    sp = QuantSpace.model_validate(entry)
                    self._spaces[sp.id] = sp
        except (OSError, ValueError):
            self._spaces = {}

    def _save(self) -> None:
        self._data_dir.mkdir(parents=True, exist_ok=True)
        payload = [sp.model_dump(mode="json") for sp in self._spaces.values()]
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(self._path)

    def _bars_for(self, symbol: str) -> list[dict[str, Any]]:
        sym = symbol.upper()
        if self._series_override is not None and sym in self._series_override:
            return self._series_override[sym]
        if sym not in self._bar_cache:
            self._bar_cache[sym] = generate_demo_bars(sym, count=1500, timeframe="1D")
        return self._bar_cache[sym]

    def _emit_alert(
        self, space: QuantSpace, severity: Literal["info", "warn", "critical"], title: str, msg: str
    ) -> None:
        alert = SpaceAlert(
            alert_id=f"al-{uuid.uuid4().hex[:8]}",
            timestamp=_now_iso(),
            severity=severity,
            title=title,
            message=msg,
        )
        space.alerts.insert(0, alert)
        space.alerts = space.alerts[:_MAX_ALERTS]
        if self._alerts is not None:
            self._alerts.send(f"[{space.name}] {title}: {msg}")
        if self._audit is not None:
            self._audit.append(
                category="risk" if severity != "info" else "order",
                action="space_alert",
                payload={
                    "space_id": space.id,
                    "severity": severity,
                    "title": title,
                    "message": msg,
                },
            )

    def list_spaces(self) -> list[QuantSpace]:
        with self._lock:
            return sorted(self._spaces.values(), key=lambda s: s.created_at, reverse=True)

    def get_space(self, space_id: str) -> QuantSpace:
        with self._lock:
            if space_id not in self._spaces:
                raise KeyError(f"Unknown space: {space_id}")
            return self._spaces[space_id]

    def create_space(self, req: CreateSpaceRequest) -> QuantSpace:
        with self._lock:
            symbols = list(dict.fromkeys(s.strip().upper() for s in req.symbols if s.strip()))
            if not symbols:
                raise ValueError("At least one valid symbol is required")
            prof = _RISK_PROFILES[req.risk_profile]
            max_dd = (
                req.max_drawdown_pct if req.max_drawdown_pct is not None else prof["default_max_dd"]
            )
            now = _now_iso()
            space = QuantSpace(
                id=f"sp-{uuid.uuid4().hex[:8]}",
                name=req.name.strip(),
                mode="paper",
                strategy_id=req.strategy_id,
                symbols=symbols,
                risk_profile=req.risk_profile,
                starting_capital=round(req.starting_capital, 2),
                cash=round(req.starting_capital, 2),
                equity=round(req.starting_capital, 2),
                peak_equity=round(req.starting_capital, 2),
                max_loss_streak=req.max_loss_streak,
                max_drawdown_pct=max_dd,
                min_equity_floor=round(req.starting_capital * req.min_equity_floor_pct, 2),
                equity_curve=[{"timestamp": now, "equity": round(req.starting_capital, 2)}],
                created_at=now,
                updated_at=now,
            )
            self._emit_alert(
                space,
                "info",
                "Space initialized (PAPER)",
                f"Allocated ${space.starting_capital:,.2f} across {', '.join(symbols)}.",
            )
            self._spaces[space.id] = space
            self._save()
            return space

    def _close_position(
        self, space: QuantSpace, sym: str, price: float, reason: str, ts: str
    ) -> None:
        pos = space.positions.pop(sym, None)
        if pos is None:
            return
        gross = pos.qty * price
        fee = gross * (_FEE_BPS / 10_000.0)
        proceeds = gross - fee
        realized = proceeds - (pos.qty * pos.avg_price)
        space.cash = round(space.cash + proceeds, 4)
        space.total_fees = round(space.total_fees + fee, 4)
        space.realized_pnl = round(space.realized_pnl + realized, 4)
        if realized < -1e-6:
            space.consecutive_losses += 1
        elif realized > 1e-6:
            space.consecutive_losses = 0

        trade = SpaceTrade(
            trade_id=f"tr-{uuid.uuid4().hex[:8]}",
            timestamp=ts,
            symbol=sym,
            side="sell",
            qty=round(pos.qty, 6),
            price=round(price, 4),
            fee=round(fee, 4),
            realized_pnl=round(realized, 4),
            reason=reason,
        )
        space.trades.insert(0, trade)
        space.trades = space.trades[:_MAX_TRADES]
        if self._audit is not None:
            self._audit.append(
                category="order",
                action="space_liquidate_position",
                payload={"space_id": space.id, **trade.model_dump(mode="json")},
            )

    def _liquidate_all_locked(self, space: QuantSpace, reason: str) -> None:
        ts = _now_iso()
        for sym in list(space.positions.keys()):
            bars = self._bars_for(sym)
            idx = min(space.bar_cursor, len(bars) - 1)
            px = float(bars[idx]["close"])
            self._close_position(space, sym, px, reason, ts)
        space.equity = round(space.cash, 2)
        space.updated_at = ts

    def liquidate_all(self, space_id: str, reason: str = "manual_liquidate") -> QuantSpace:
        with self._lock:
            space = self.get_space(space_id)
            self._liquidate_all_locked(space, reason)
            self._emit_alert(
                space,
                "info",
                "Positions liquidated",
                f"Returned to cash (${space.cash:,.2f}).",
            )
            self._save()
            return space

    def transfer_capital(self, space_id: str, amount: float) -> QuantSpace:
        """Deposit (`amount > 0`) or withdraw (`amount < 0`) paper cash inside a Space."""
        if abs(amount) < 1.0:
            raise ValueError("Transfer amount must be at least $1.00")
        with self._lock:
            space = self.get_space(space_id)
            if amount < 0 and abs(amount) > space.cash + 1e-6:
                raise ValueError(
                    f"Cannot withdraw ${abs(amount):,.2f}; only ${space.cash:,.2f} free cash "
                    "(liquidate positions first)."
                )
            space.cash = round(max(0.0, space.cash + amount), 2)
            space.starting_capital = round(max(0.0, space.starting_capital + amount), 2)
            pos_val = sum(p.market_value for p in space.positions.values())
            space.equity = round(space.cash + pos_val, 2)
            space.peak_equity = max(space.peak_equity, space.equity)
            if amount > 0 and space.status == "depleted" and space.equity > space.min_equity_floor:
                space.status = "paused"
                space.cooldown_reason = ""
            now = _now_iso()
            space.updated_at = now
            space.equity_curve.append({"timestamp": now, "equity": space.equity})
            space.equity_curve = space.equity_curve[-_MAX_CURVE_POINTS:]
            verb = "Deposited" if amount > 0 else "Withdrew"
            self._emit_alert(
                space,
                "info",
                f"Paper capital {verb.lower()}",
                f"{verb} ${abs(amount):,.2f} (virtual paper allocation; mode=paper).",
            )
            self._save()
            return space

    def toggle_status(self, space_id: str, desired: Literal["running", "paused"]) -> QuantSpace:
        with self._lock:
            space = self.get_space(space_id)
            if desired == "running" and space.status == "depleted":
                raise ValueError("Cannot resume a depleted space — reset or refund capital first.")
            space.status = desired
            if desired == "running":
                space.cooldown_reason = ""
                space.cooldown_until = None
                space.consecutive_losses = 0
                space.peak_equity = max(space.peak_equity, space.equity)
            space.updated_at = _now_iso()
            self._save()
            return space

    def reset_space(self, space_id: str) -> QuantSpace:
        with self._lock:
            space = self.get_space(space_id)
            now = _now_iso()
            space.positions.clear()
            space.cash = space.starting_capital
            space.equity = space.starting_capital
            space.peak_equity = space.starting_capital
            space.realized_pnl = 0.0
            space.total_fees = 0.0
            space.consecutive_losses = 0
            space.status = "running"
            space.cooldown_reason = ""
            space.cooldown_until = None
            space.bar_cursor = 60
            space.cycles_run = 0
            space.equity_curve = [{"timestamp": now, "equity": space.starting_capital}]
            space.trades = []
            space.updated_at = now
            self._emit_alert(
                space,
                "info",
                "Space reset",
                f"Restored paper allocation to ${space.starting_capital:,.2f}.",
            )
            self._save()
            return space

    def delete_space(self, space_id: str) -> None:
        with self._lock:
            if space_id not in self._spaces:
                raise KeyError(f"Unknown space: {space_id}")
            del self._spaces[space_id]
            self._save()

    def step_space(self, space_id: str, steps: int = 1) -> QuantSpace:
        """Advance a running paper space by `steps` bars (strictly causal, zero look-ahead)."""
        count = max(1, min(steps, 120))
        with self._lock:
            space = self.get_space(space_id)
            prof = _RISK_PROFILES[space.risk_profile]
            for _ in range(count):
                if space.status != "running":
                    break
                space.bar_cursor += 1
                space.cycles_run += 1
                step_ts = _now_iso()

                # 1) Mark & exit existing positions
                for sym in list(space.positions.keys()):
                    bars = self._bars_for(sym)
                    idx = space.bar_cursor % len(bars)
                    window_start = max(0, idx - 40)
                    closes = [float(b["close"]) for b in bars[window_start : idx + 1]]
                    px = closes[-1]
                    pos = space.positions[sym]
                    pos.last_price = round(px, 4)
                    pos.market_value = round(pos.qty * px, 4)
                    pos.unrealized_pnl = round(pos.qty * (px - pos.avg_price), 4)
                    ret = (px / pos.avg_price - 1.0) if pos.avg_price > 0 else 0.0
                    sig = _signal_for_strategy(space.strategy_id, closes)

                    if ret <= -prof["stop_loss_pct"]:
                        self._close_position(space, sym, px, "stop_loss", step_ts)
                    elif ret >= prof["take_profit_pct"]:
                        self._close_position(space, sym, px, "take_profit", step_ts)
                    elif sig == "sell":
                        self._close_position(space, sym, px, "exit_signal", step_ts)

                # 2) Mark current equity before entries
                pos_val = sum(p.market_value for p in space.positions.values())
                equity_now = space.cash + pos_val

                # 3) Deploy available cash on entry signals
                target_slot_usd = equity_now * (prof["max_alloc_pct"] / max(1, len(space.symbols)))
                for sym in space.symbols:
                    if sym in space.positions:
                        continue
                    bars = self._bars_for(sym)
                    idx = space.bar_cursor % len(bars)
                    window_start = max(0, idx - 40)
                    closes = [float(b["close"]) for b in bars[window_start : idx + 1]]
                    if _signal_for_strategy(space.strategy_id, closes) != "buy":
                        continue
                    px = closes[-1]
                    notional = min(target_slot_usd, space.cash * 0.98)
                    if notional < _MIN_ORDER_USD or px <= 0:
                        continue
                    fee = notional * (_FEE_BPS / 10_000.0)
                    total_debit = notional + fee
                    if total_debit > space.cash:
                        continue
                    qty = notional / px
                    space.cash = round(space.cash - total_debit, 4)
                    space.total_fees = round(space.total_fees + fee, 4)
                    space.positions[sym] = SpacePosition(
                        symbol=sym,
                        qty=round(qty, 6),
                        avg_price=round(px, 4),
                        last_price=round(px, 4),
                        market_value=round(notional, 4),
                        unrealized_pnl=0.0,
                    )
                    trade = SpaceTrade(
                        trade_id=f"tr-{uuid.uuid4().hex[:8]}",
                        timestamp=step_ts,
                        symbol=sym,
                        side="buy",
                        qty=round(qty, 6),
                        price=round(px, 4),
                        fee=round(fee, 4),
                        realized_pnl=0.0,
                        reason="entry_signal",
                    )
                    space.trades.insert(0, trade)
                    space.trades = space.trades[:_MAX_TRADES]

                # 4) Recompute equity & check circuit breakers
                pos_val = sum(p.market_value for p in space.positions.values())
                space.equity = round(space.cash + pos_val, 2)
                space.peak_equity = max(space.peak_equity, space.equity)
                dd = (1.0 - space.equity / space.peak_equity) if space.peak_equity > 0 else 0.0
                space.last_step_at = step_ts
                space.updated_at = step_ts
                # Timestamp curve point with synthetic advancing date offset for readable charts
                curve_ts = (datetime.now(tz=UTC) + timedelta(minutes=space.cycles_run)).isoformat()
                space.equity_curve.append({"timestamp": curve_ts, "equity": space.equity})
                if len(space.equity_curve) > _MAX_CURVE_POINTS:
                    space.equity_curve = space.equity_curve[-_MAX_CURVE_POINTS:]

                trigger = ""
                severity: Literal["warn", "critical"] = "warn"
                cooldown_hours = 6
                if space.equity <= space.min_equity_floor:
                    trigger = "capital_floor_depleted"
                    severity = "critical"
                elif dd >= space.max_drawdown_pct:
                    trigger = f"max_drawdown_{dd * 100:.1f}pct"
                    severity = "critical"
                    cooldown_hours = 24
                elif space.consecutive_losses >= space.max_loss_streak:
                    trigger = f"loss_streak_{space.consecutive_losses}"
                    severity = "warn"

                if trigger:
                    self._liquidate_all_locked(space, trigger)
                    dd_after = (
                        (1.0 - space.equity / space.peak_equity) if space.peak_equity > 0 else 0.0
                    )
                    pm = _build_post_mortem(space, trigger, dd_after)
                    space.post_mortems.insert(0, pm)
                    space.post_mortems = space.post_mortems[:_MAX_POST_MORTEMS]
                    space.cooldown_reason = trigger
                    if trigger == "capital_floor_depleted":
                        space.status = "depleted"
                        space.cooldown_until = None
                    else:
                        space.status = "cooldown"
                        space.cooldown_until = (
                            datetime.now(tz=UTC) + timedelta(hours=cooldown_hours)
                        ).isoformat()
                    self._emit_alert(space, severity, f"Auto-paused ({trigger})", pm.summary)
                    break

            self._save()
            return space
