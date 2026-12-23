from __future__ import annotations

from typing import Any

from helix.ai.providers.subscription import model_label
from helix.api.routes.space_views import _space_row
from helix.api.services import Services, dump
from helix.missions.authors import label
from helix.missions.models import Mission, Team


def _team_names(svc: Services, team: Team) -> list[str]:
    """What the space will use next round, or what was asked for when it is not connected."""
    asked = [model_label(r.provider, r.model) for r in (team.lead, team.partner) if r]
    return asked or [label(c) for c in svc.assemble(team)]


def _mission_row(svc: Services, m: Mission) -> dict[str, Any]:
    thinking = svc.missions.thinking(m.id)
    return {
        "id": m.id,
        "name": m.name,
        "status": m.status,
        "venue": m.venue,
        "stage": thinking[0] if thinking else "",
        "capital": m.capital,
        "value": m.value,
        "cash": m.cash,
        "floor_value": m.floor_value,
        "peak": m.peak,
        "total_return": m.value / m.capital - 1,
        "day_return": m.value / m.day_start - 1 if m.day_start else 0.0,
        "benchmark_return": (
            m.benchmark_price / m.benchmark_start - 1
            if m.benchmark_price and m.benchmark_start
            else 0.0
        ),
        "ai_cost": m.ai_cost,
        "style": m.style,
        "team": _team_names(svc, m.team),
        "strategies": [s.name for s in m.sleeves],
        "invested": sum(
            h.quantity * space.prices.get(symbol, h.average_price)
            for s in m.sleeves
            for space in [svc.desk.get(s.space_id)]
            for symbol, h in space.holdings.items()
        ),
        "spark": [p.equity for p in m.equity[-80:]],
        "created_at": m.created_at.isoformat(),
        "end_reason": m.end_reason,
        "next_cycle_at": m.next_cycle_at.isoformat() if m.next_cycle_at else None,
    }


def _mission_detail(svc: Services, m: Mission) -> dict[str, Any]:
    full, thinking = dump(m), svc.missions.thinking(m.id)
    sleeves = []
    for raw in full["sleeves"]:
        space = svc.desk.get(raw["space_id"])
        sleeves.append(
            {**raw, "space": _space_row(svc, space), "tracking": svc.desk.tracking(space)}
        )
    return {
        **_mission_row(svc, m),
        "floor": m.floor,
        "markets": m.markets,
        "team_choice": full["team"],
        "sleeves": sleeves,
        "plan": full["plan"],
        "retired": full["retired"][::-1],
        "cycles": full["cycles"][::-1],
        "events": full["events"][::-1],
        "curve": full["equity"],
        "ended_at": full["ended_at"],
        "live": dump(thinking[1]) if thinking else None,
    }
