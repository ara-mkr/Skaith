from __future__ import annotations

from typing import Annotated, Any

from fastapi import HTTPException, Query, Request
from pydantic import BaseModel, Field

from helix.api.routes.common import router, services
from helix.api.routes.mission_views import _mission_detail, _mission_row
from helix.api.routes.passcode import require_passcode
from helix.api.services import Services
from helix.execution.live_gate import LiveTradingLockedError
from helix.missions.models import STYLES, MarketId, NewMission, Team
from helix.missions.real import RealMoney, assess_account, open_real


class OpenMission(NewMission):
    """The last three are only read, and only needed, when `venue` is the real account."""

    accepts_risk: bool = False
    phrase: str = Field(default="", max_length=100)
    passcode: str = Field(default="", max_length=200)


class ResumeMission(BaseModel):
    passcode: str = Field(default="", max_length=200)


def _real_money(svc: Services, markets: list[MarketId]) -> RealMoney:
    return assess_account(
        svc.desk,
        helix_mode=svc.settings.helix_mode,
        passcode_set=svc.passcode.is_set,
        markets=markets,
    )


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
def create_mission(body: OpenMission, request: Request) -> dict[str, Any]:
    """Give a model, or a pair, money to grow: simulated, or real with the user's consent."""
    svc = services(request)
    if svc.is_spectator:
        raise HTTPException(status_code=409, detail="Another window is doing the trading")
    try:
        plain = NewMission.model_validate(body.model_dump(include=set(NewMission.model_fields)))
        if plain.venue == "broker_live":
            require_passcode(svc, body.passcode)
            made = open_real(
                svc.missions,
                plain,
                phrase=body.phrase,
                accepts_risk=body.accepts_risk,
                ready=_real_money(svc, plain.markets),
            )
        else:
            made = svc.missions.create(plain)
    except LiveTradingLockedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _mission_detail(svc, made)


@router.get("/missions/real-money", response_model=RealMoney, tags=["ai spaces"])
def real_money(request: Request, markets: Annotated[list[MarketId], Query()]) -> RealMoney:
    """What is still missing before an AI space may use the user's real account."""
    return _real_money(services(request), markets)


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
def resume_mission(
    mission_id: str, request: Request, body: ResumeMission | None = None
) -> dict[str, Any]:
    """Run again. With real money this needs the passcode, like starting it did."""
    svc = services(request)
    if _mission_call(request, "get", mission_id)["venue"] == "broker_live":
        require_passcode(svc, body.passcode if body else "")
    return _mission_call(request, "resume", mission_id)


@router.post("/missions/{mission_id}/cash-out", tags=["ai spaces"])
def cash_out_mission(mission_id: str, request: Request) -> dict[str, Any]:
    return _mission_call(request, "cash_out", mission_id)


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
