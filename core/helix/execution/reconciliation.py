"""Ledger-vs-broker reconciliation halting and alerting on any position drift."""

from __future__ import annotations

from pydantic import BaseModel

from helix.audit.log import AuditLog
from helix.execution.alerts import AlertDispatcher
from helix.execution.brokers import Broker
from helix.risk.kill_switch import KillSwitch


class ReconciliationResult(BaseModel):
    """Comparison summary between internal ledger and broker positions."""

    matched: bool
    drift: dict[str, float]


def reconcile_positions(
    ledger_positions: dict[str, float],
    broker: Broker,
    kill_switch: KillSwitch,
    *,
    tolerance: float = 1e-6,
    audit_log: AuditLog | None = None,
    alerts: AlertDispatcher | None = None,
) -> ReconciliationResult:
    """Compare ledger quantities against broker positions; halt and alert on mismatch."""
    broker_map = {pos.symbol.upper(): pos.quantity for pos in broker.positions()}
    ledger_map = {sym.upper(): qty for sym, qty in ledger_positions.items()}
    symbols = sorted(set(broker_map.keys()) | set(ledger_map.keys()))

    drift: dict[str, float] = {}
    for sym in symbols:
        diff = broker_map.get(sym, 0.0) - ledger_map.get(sym, 0.0)
        if abs(diff) > tolerance:
            drift[sym] = diff

    matched = len(drift) == 0
    result = ReconciliationResult(matched=matched, drift=drift)
    if audit_log is not None:
        audit_log.append(
            category="reconciliation",
            action="matched" if matched else "mismatch",
            payload=result.model_dump(),
        )
    if not matched:
        kill_switch.trigger(f"reconciliation_mismatch:{drift}")
        if alerts is not None:
            alerts.send(f"HELIX HALT: Reconciliation drift detected: {drift}")
    return result
