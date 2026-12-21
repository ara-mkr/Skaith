"""Deterministic pre-trade risk engine (NO AI). Maintained at 100% branch coverage."""

from __future__ import annotations

from datetime import datetime, timedelta

from helix.audit.log import AuditLog
from helix.domain.trading import Order, OrderSide
from helix.risk.kill_switch import KillSwitch
from helix.risk.limits import RiskDecision, RiskLimits, RiskState


class RiskEngine:
    """Evaluates every order against all configured limits before broker submission."""

    def __init__(
        self,
        limits: RiskLimits,
        kill_switch: KillSwitch,
        *,
        audit_log: AuditLog | None = None,
    ) -> None:
        self.limits = limits
        self.kill_switch = kill_switch
        self.audit_log = audit_log

    def _reject(
        self,
        order: Order,
        reason: str,
        *,
        triggered_kill_switch: bool = False,
    ) -> RiskDecision:
        if self.audit_log is not None:
            self.audit_log.append(
                category="risk",
                action="reject",
                payload={
                    "order_id": order.order_id,
                    "client_order_id": order.client_order_id,
                    "symbol": order.symbol,
                    "reason": reason,
                    "triggered_kill_switch": triggered_kill_switch,
                },
            )
        return RiskDecision(
            approved=False,
            reason=reason,
            triggered_kill_switch=triggered_kill_switch,
        )

    def _approve(self, order: Order, state: RiskState, now: datetime) -> RiskDecision:
        state.recent_order_timestamps.append(now)
        if order.client_order_id:
            state.seen_client_order_ids.add(order.client_order_id)
        if self.audit_log is not None:
            self.audit_log.append(
                category="risk",
                action="approve",
                payload={
                    "order_id": order.order_id,
                    "client_order_id": order.client_order_id,
                    "symbol": order.symbol,
                },
            )
        return RiskDecision(approved=True, reason="approved")

    def evaluate(
        self,
        order: Order,
        state: RiskState,
        *,
        reference_price: float,
        data_timestamp: datetime,
        now: datetime,
    ) -> RiskDecision:
        """Check every risk rule deterministically; any failure rejects and logs."""
        lim = self.limits

        if self.kill_switch.is_halted():
            return self._reject(order, "kill_switch_halted")

        if state.reconciliation_mismatch:
            self.kill_switch.trigger("reconciliation_mismatch")
            return self._reject(order, "reconciliation_mismatch", triggered_kill_switch=True)

        if state.equity <= 0.0 or reference_price <= 0.0 or order.quantity <= 0.0:
            return self._reject(order, "invalid_equity_price_or_quantity")

        # Daily loss limit stops trading for the day.
        if state.day_start_equity > 0.0:
            daily_loss_pct = (state.day_start_equity - state.equity) / state.day_start_equity
            if daily_loss_pct >= lim.max_daily_loss_pct:
                return self._reject(order, "max_daily_loss_exceeded")

        # Max drawdown from peak triggers the persistent kill switch.
        if state.peak_equity > 0.0:
            drawdown_pct = (state.peak_equity - state.equity) / state.peak_equity
            if drawdown_pct >= lim.max_drawdown_pct:
                self.kill_switch.trigger(f"max_drawdown_exceeded:{drawdown_pct:.4f}")
                return self._reject(order, "max_drawdown_exceeded", triggered_kill_switch=True)

        if order.symbol.upper() in lim.restricted_symbols:
            return self._reject(order, "restricted_symbol")

        if lim.enforce_trading_hours and not (
            lim.market_open_utc_hour <= now.hour < lim.market_close_utc_hour
        ):
            return self._reject(order, "outside_trading_hours")

        if (now - data_timestamp).total_seconds() > lim.max_data_age_seconds:
            return self._reject(order, "stale_data")

        if order.client_order_id and order.client_order_id in state.seen_client_order_ids:
            return self._reject(order, "duplicate_client_order_id")

        cutoff = now - timedelta(minutes=1)
        state.recent_order_timestamps = [ts for ts in state.recent_order_timestamps if ts >= cutoff]
        if len(state.recent_order_timestamps) >= lim.max_orders_per_minute:
            return self._reject(order, "order_rate_limit_exceeded")

        # Fat-finger check against limit / stop prices.
        check_price = order.limit_price if order.limit_price is not None else order.stop_price
        if check_price is not None:
            dev = abs(check_price - reference_price) / reference_price
            if dev > lim.fat_finger_pct:
                return self._reject(order, "fat_finger_price_check")

        notional = order.quantity * reference_price
        if notional > lim.max_order_notional:
            return self._reject(order, "max_order_notional_exceeded")

        # Project post-trade position, gross exposure, net exposure, and leverage.
        cur_val = state.positions_value.get(order.symbol, 0.0)
        signed_delta = notional if order.side is OrderSide.BUY else -notional
        projected_val = cur_val + signed_delta

        if abs(projected_val) / state.equity > lim.max_position_pct:
            return self._reject(order, "max_position_pct_exceeded")

        other_gross = sum(abs(v) for s, v in state.positions_value.items() if s != order.symbol)
        projected_gross = other_gross + abs(projected_val)
        if projected_gross / state.equity > lim.max_gross_exposure_pct:
            return self._reject(order, "max_gross_exposure_exceeded")
        if projected_gross / state.equity > lim.max_leverage:
            return self._reject(order, "max_leverage_exceeded")

        other_net = sum(v for s, v in state.positions_value.items() if s != order.symbol)
        projected_net = other_net + projected_val
        if abs(projected_net) / state.equity > lim.max_net_exposure_pct:
            return self._reject(order, "max_net_exposure_exceeded")

        return self._approve(order, state, now)
