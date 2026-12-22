"""Persistent kill switch that halts trading and requires explicit manual reset."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from helix.audit.log import AuditLog

MANUAL_RESET_PHRASE = "RESET"


class KillSwitchState(BaseModel):
    """Persisted kill-switch flag stored on disk."""

    halted: bool
    reason: str = ""
    triggered_at: datetime | None = None
    reset_at: datetime | None = None


class KillSwitch:
    """Persistent HALT flag surviving process restarts."""

    def __init__(
        self,
        state_dir: Path,
        *,
        audit_log: AuditLog | None = None,
        filename: str = "kill_switch.json",
    ) -> None:
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.state_dir / filename
        self.audit_log = audit_log

    def state(self) -> KillSwitchState:
        if not self.path.exists():
            return KillSwitchState(halted=False)
        return KillSwitchState.model_validate_json(self.path.read_text(encoding="utf-8"))

    def is_halted(self) -> bool:
        return self.state().halted

    def trigger(
        self,
        reason: str,
        *,
        cancel_all_fn: Callable[[], int] | None = None,
        flatten_fn: Callable[[], int] | None = None,
        flatten: bool = False,
    ) -> dict[str, object]:
        now = datetime.now(tz=UTC)
        canceled = cancel_all_fn() if cancel_all_fn is not None else 0
        flattened = flatten_fn() if (flatten and flatten_fn is not None) else 0
        state = KillSwitchState(halted=True, reason=reason, triggered_at=now)
        self.path.write_text(json.dumps(state.model_dump(mode="json"), indent=2), encoding="utf-8")
        summary: dict[str, object] = {
            "halted": True,
            "reason": reason,
            "orders_canceled": canceled,
            "positions_flattened": flattened,
            "triggered_at": now.isoformat(),
        }
        if self.audit_log is not None:
            self.audit_log.append(category="kill_switch", action="trigger", payload=summary)
        return summary

    def reset(self, confirmation: str) -> KillSwitchState:
        if confirmation.strip() != MANUAL_RESET_PHRASE:
            raise ValueError(f"Manual reset requires exact confirmation '{MANUAL_RESET_PHRASE}'")
        now = datetime.now(tz=UTC)
        state = KillSwitchState(halted=False, reason="manual_reset", reset_at=now)
        self.path.write_text(json.dumps(state.model_dump(mode="json"), indent=2), encoding="utf-8")
        if self.audit_log is not None:
            self.audit_log.append(
                category="kill_switch",
                action="reset",
                payload={"halted": False, "reset_at": now.isoformat()},
            )
        return state
