"""Scheduled live/paper loop: data -> features -> signals -> portfolio -> risk -> orders."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from helix.domain.trading import Order
from helix.execution.alerts import AlertDispatcher
from helix.execution.brokers import Broker
from helix.execution.order_manager import OrderManager
from helix.execution.reconciliation import ReconciliationResult, reconcile_positions
from helix.risk.equity_marks import EquityMarks
from helix.risk.kill_switch import KillSwitch
from helix.risk.limits import RiskState


@dataclass(frozen=True, slots=True)
class TickSummary:
    """Result summary for a single live/paper scheduler tick."""

    timestamp: datetime
    halted: bool
    orders_processed: int
    orders_approved: int
    reconciliation: ReconciliationResult


class TradingLoop:
    """Single-tick & scheduled execution runner using the shared strategy/risk pipeline."""

    def __init__(
        self,
        *,
        broker: Broker,
        order_manager: OrderManager,
        kill_switch: KillSwitch,
        order_producer: Callable[[datetime], list[tuple[Order, float, datetime]]],
        ledger_positions_fn: Callable[[], dict[str, float]],
        equity_marks: EquityMarks | None = None,
        alerts: AlertDispatcher | None = None,
    ) -> None:
        self.broker = broker
        self.order_manager = order_manager
        self.kill_switch = kill_switch
        self.order_producer = order_producer
        self.ledger_positions_fn = ledger_positions_fn
        self.alerts = alerts
        # Without persisted marks, daily-loss and drawdown limits could never trigger.
        self.equity_marks = equity_marks or EquityMarks(
            order_manager.state_dir / "equity_marks.json"
        )

    def run_tick(self, now: datetime | None = None) -> TickSummary:
        ts = now or datetime.now(tz=UTC)
        rec = reconcile_positions(
            self.ledger_positions_fn(),
            self.broker,
            self.kill_switch,
            audit_log=self.order_manager.audit_log,
            alerts=self.alerts,
        )
        if self.kill_switch.is_halted() or not rec.matched:
            return TickSummary(
                timestamp=ts,
                halted=True,
                orders_processed=0,
                orders_approved=0,
                reconciliation=rec,
            )

        acct = self.broker.account()
        pos_vals = {p.symbol: p.quantity * p.market_price for p in self.broker.positions()}
        day_start, peak = self.equity_marks.update(acct.equity, ts)
        risk_state = RiskState(
            equity=acct.equity,
            day_start_equity=day_start,
            peak_equity=peak,
            positions_value=pos_vals,
        )

        proposals = self.order_producer(ts)
        approved = 0
        for order, ref_price, data_ts in proposals:
            out = self.order_manager.submit_order(
                order,
                risk_state,
                reference_price=ref_price,
                data_timestamp=data_ts,
                now=ts,
            )
            if out["status"] != "rejected":
                approved += 1

        return TickSummary(
            timestamp=ts,
            halted=self.kill_switch.is_halted(),
            orders_processed=len(proposals),
            orders_approved=approved,
            reconciliation=rec,
        )
