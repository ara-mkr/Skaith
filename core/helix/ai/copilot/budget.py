from __future__ import annotations

from datetime import UTC, datetime

from helix.ai.budget import estimate_cost_usd
from helix.audit.log import AuditLog


def over_budget(audit: AuditLog, provider: str, daily_usd: float) -> bool:
    """True when today's hosted AI spending has reached the cap. Free providers never are."""
    if estimate_cost_usd(provider, 1_000_000, 0) == 0.0:
        return False
    today = datetime.now(tz=UTC).date()
    spent = 0.0
    for ev in audit.read_all(category="llm"):
        cost = ev.payload.get("cost_usd", 0.0)
        if ev.timestamp.date() == today and isinstance(cost, int | float):
            spent += cost
    return spent >= daily_usd
