from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from helix.api.services import Services, dump
from helix.spaces import Space


def _space_row(svc: Services, space: Space) -> dict[str, Any]:
    value = space.value()
    same_day = space.day == datetime.now(tz=UTC).date().isoformat()
    fallen, lost_today = space.fallen()  # what the loss limits compare
    return {
        "id": space.id,
        "name": space.name,
        "strategy": space.spec.name,
        "universe": space.spec.universe,
        "benchmark": space.spec.benchmark,
        "grade": space.grade,
        "source_run_id": space.source_run_id,
        "status": space.status,
        "status_reason": space.status_reason,
        "venue": space.venue,
        "capital": space.capital,
        "equity": value,
        "cash": space.cash,
        "total_return": value / space.capital - 1,
        "day_return": (value / space.day_start - 1 if same_day and space.day_start else 0.0),
        "drawdown": fallen,
        "limit_day": lost_today if same_day else 0.0,
        "limits_own_trades": space.idle is not None,
        "limits": space.limits.model_dump(),
        "waiting_orders": len(space.orders),
        "holdings": [
            {
                "symbol": s,
                "quantity": h.quantity,
                "average_price": h.average_price,
                "price": space.prices.get(s, h.average_price),
                "value": h.quantity * space.prices.get(s, h.average_price),
                "weight": h.quantity * space.prices.get(s, h.average_price) / value
                if value
                else 0.0,
                "pnl": (space.prices.get(s, h.average_price) - h.average_price) * h.quantity,
            }
            for s, h in sorted(space.holdings.items())
        ],
        "spark": [p.equity for p in space.equity[-60:]],
        "created_at": space.created_at.isoformat(),
        "mission_id": space.mission_id,
        "last_bar": space.last_bar.isoformat() if space.last_bar else None,
    }


def _space_detail(svc: Services, space: Space) -> dict[str, Any]:
    full = dump(space)
    return {
        **_space_row(svc, space),
        "rules": space.spec.describe(),
        "orders": full["orders"],
        "fills": full["fills"][::-1][:300],
        "events": full["events"][::-1][:150],
        "curve": full["equity"],
        "post_mortem": space.post_mortem,
        "review": space.review,
        "tracking": svc.desk.tracking(space),
    }
