from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request

from helix.api.routes.common import router, services
from helix.api.routes.mission_views import _mission_detail, _mission_row
from helix.missions.models import STYLES, NewMission, Team
from helix.spaces.desk import NewName


def _mission_call(request: Request, action: str, mission_id: str, *args: Any) -> dict[str, Any]:
    svc = services(request)
    try:
        return _mission_detail(svc, getattr(svc.missions, action)(mission_id, *args))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That AI space does not exist") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/missions", tags=["ai spaces"])
def list_missions(request: Request) -> dict[str, Any]:
    svc = services(request)
    return {
        "missions": [_mission_row(svc, m) for m in svc.missions.list_missions()],
        "styles": {k: v.model_dump() for k, v in STYLES.items()},
    }


@router.post("/missions", status_code=201, tags=["ai spaces"])
def create_mission(body: NewMission, request: Request) -> dict[str, Any]:
    """Give a model, or a pair, a pot of simulated money to grow."""
    svc = services(request)
    if svc.is_spectator:
        raise HTTPException(status_code=409, detail="Another window is doing the trading")
    try:
        made = svc.missions.create(body)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _mission_detail(svc, made)


@router.get("/missions/{mission_id}", tags=["ai spaces"])
def get_mission(mission_id: str, request: Request) -> dict[str, Any]:
    return _mission_call(request, "get", mission_id)


@router.post("/missions/{mission_id}/think", tags=["ai spaces"])
def think_mission(mission_id: str, request: Request) -> dict[str, Any]:
    return _mission_call(request, "think_now", mission_id)


@router.post("/missions/{mission_id}/pause", tags=["ai spaces"])
def pause_mission(mission_id: str, request: Request) -> dict[str, Any]:
    return _mission_call(request, "pause", mission_id)


@router.post("/missions/{mission_id}/resume", tags=["ai spaces"])
def resume_mission(mission_id: str, request: Request) -> dict[str, Any]:
    return _mission_call(request, "resume", mission_id)


@router.post("/missions/{mission_id}/cash-out", tags=["ai spaces"])
def cash_out_mission(mission_id: str, request: Request) -> dict[str, Any]:
    return _mission_call(request, "cash_out", mission_id)


@router.put("/missions/{mission_id}/name", tags=["ai spaces"])
def rename_mission(mission_id: str, body: NewName, request: Request) -> dict[str, Any]:
    return _mission_call(request, "rename", mission_id, body.name)


@router.put("/missions/{mission_id}/team", tags=["ai spaces"])
def set_mission_team(mission_id: str, body: Team, request: Request) -> dict[str, Any]:
    return _mission_call(request, "set_team", mission_id, body)


@router.delete("/missions/{mission_id}", tags=["ai spaces"])
def delete_mission(mission_id: str, request: Request) -> dict[str, str]:
    try:
        services(request).missions.delete(mission_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That AI space does not exist") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"deleted": mission_id}
