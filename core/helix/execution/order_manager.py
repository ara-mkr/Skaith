"""Idempotent order manager with retries, risk gate, and persisted state machine."""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from helix.audit.log import AuditLog
from helix.domain.trading import Order, OrderStatus
from helix.execution.brokers import Broker
from helix.risk.engine import RiskEngine
from helix.risk.limits import RiskState

ALLOWED_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.NEW: frozenset(
        {
            OrderStatus.ACCEPTED,
            OrderStatus.PARTIAL,
            OrderStatus.FILLED,
            OrderStatus.CANCELED,
            OrderStatus.REJECTED,
        }
    ),
    OrderStatus.ACCEPTED: frozenset(
        {OrderStatus.PARTIAL, OrderStatus.FILLED, OrderStatus.CANCELED, OrderStatus.REJECTED}
    ),
    OrderStatus.PARTIAL: frozenset({OrderStatus.PARTIAL, OrderStatus.FILLED, OrderStatus.CANCELED}),
    OrderStatus.FILLED: frozenset(),
    OrderStatus.CANCELED: frozenset(),
    OrderStatus.REJECTED: frozenset(),
}


def make_client_order_id(
    strategy_name: str,
    symbol: str,
    side: str,
    timestamp: datetime,
    nonce: str = "0",
) -> str:
    """Deterministic idempotent client order ID preventing duplicates on restart."""
    raw = f"{strategy_name}|{symbol.upper()}|{side.lower()}|{timestamp.isoformat()}|{nonce}"
    return "hx-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


class OrderManager:
    """Persists order lifecycle state and enforces risk checks before broker submission."""

    def __init__(
        self,
        state_dir: Path,
        broker: Broker,
        risk_engine: RiskEngine,
        *,
        audit_log: AuditLog | None = None,
        max_retries: int = 3,
        base_backoff_seconds: float = 0.25,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.state_dir / "orders_state.json"
        self.broker = broker
        self.risk_engine = risk_engine
        self.audit_log = audit_log
        self.max_retries = max_retries
        self.base_backoff = base_backoff_seconds
        self._sleep = sleep_fn
        self._orders: dict[str, dict[str, object]] = {}
        self._load()

    def _load(self) -> None:
        if self.state_path.exists():
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self._orders = data

    def _save(self) -> None:
        self.state_path.write_text(
            json.dumps(self._orders, indent=2, sort_keys=True), encoding="utf-8"
        )

    def get_record(self, client_order_id: str) -> dict[str, object] | None:
        return self._orders.get(client_order_id)

    def transition(self, client_order_id: str, new_status: OrderStatus) -> None:
        rec = self._orders[client_order_id]
        current = OrderStatus(str(rec["status"]))
        if new_status not in ALLOWED_TRANSITIONS[current]:
            raise ValueError(f"Illegal order transition {current.value} -> {new_status.value}")
        rec["status"] = new_status.value
        self._save()

    def submit_order(
        self,
        order: Order,
        risk_state: RiskState,
        *,
        reference_price: float,
        data_timestamp: datetime,
        now: datetime,
    ) -> dict[str, object]:
        """Submit idempotently through the deterministic risk engine with retries."""
        cid = order.client_order_id or make_client_order_id(
            order.strategy_name or "manual",
            order.symbol,
            order.side.value,
            order.created_at,
        )
        order.client_order_id = cid

        # Idempotent restart recovery: never submit the same client_order_id twice!
        existing = self._orders.get(cid)
        if existing is not None:
            return existing

        decision = self.risk_engine.evaluate(
            order,
            risk_state,
            reference_price=reference_price,
            data_timestamp=data_timestamp,
            now=now,
        )
        if not decision.approved:
            record: dict[str, object] = {
                "client_order_id": cid,
                "order_id": order.order_id,
                "symbol": order.symbol,
                "side": order.side.value,
                "quantity": order.quantity,
                "status": OrderStatus.REJECTED.value,
                "reason": decision.reason,
            }
            self._orders[cid] = record
            self._save()
            self._audit("reject", record)
            return record

        last_err: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                submitted = self.broker.submit(order)
                record = {
                    "client_order_id": cid,
                    "order_id": submitted.order_id,
                    "symbol": submitted.symbol,
                    "side": submitted.side.value,
                    "quantity": submitted.quantity,
                    "filled_quantity": submitted.filled_quantity,
                    "status": submitted.status.value,
                    "reason": submitted.reject_reason,
                }
                self._orders[cid] = record
                self._save()
                self._audit("submit", record)
                return record
            except Exception as exc:
                last_err = exc
                if attempt + 1 < self.max_retries:
                    self._sleep(self.base_backoff * (2**attempt))

        failed: dict[str, object] = {
            "client_order_id": cid,
            "order_id": order.order_id,
            "symbol": order.symbol,
            "side": order.side.value,
            "quantity": order.quantity,
            "status": OrderStatus.REJECTED.value,
            "reason": f"broker_error:{type(last_err).__name__}",
        }
        self._orders[cid] = failed
        self._save()
        self._audit("broker_error", failed)
        return failed

    def _audit(self, action: str, payload: dict[str, object]) -> None:
        if self.audit_log is not None:
            self.audit_log.append(category="order", action=action, payload=payload)
