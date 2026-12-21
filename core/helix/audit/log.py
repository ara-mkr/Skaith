"""Append-only JSONL audit log for LLM calls, risk checks, and orders."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

AuditCategory = Literal["llm", "risk", "order", "kill_switch", "promotion", "reconciliation"]


def sha256_text(text: str) -> str:
    """Return full SHA-256 hex digest of text for non-reversible prompt auditing."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class AuditEvent(BaseModel):
    """Single immutable audit record."""

    timestamp: datetime
    category: AuditCategory
    action: str
    payload: dict[str, object]


class AuditLog:
    """Append-only JSONL audit logger."""

    def __init__(self, audit_dir: Path, filename: str = "audit.jsonl") -> None:
        self.audit_dir = Path(audit_dir)
        self.audit_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.audit_dir / filename

    def append(
        self,
        *,
        category: AuditCategory,
        action: str,
        payload: dict[str, object],
        timestamp: datetime | None = None,
    ) -> AuditEvent:
        event = AuditEvent(
            timestamp=timestamp or datetime.now(tz=UTC),
            category=category,
            action=action,
            payload=payload,
        )
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event.model_dump(mode="json")) + "\n")
        return event

    def read_all(self, *, category: AuditCategory | None = None) -> list[AuditEvent]:
        if not self.path.exists():
            return []
        events: list[AuditEvent] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            ev = AuditEvent.model_validate_json(line)
            if category is None or ev.category == category:
                events.append(ev)
        return events
