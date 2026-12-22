from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from helix.api.routes.common import router, services
from helix.api.routes.passcode import require_passcode
from helix.api.routes.space_views import _space_detail
from helix.api.services import Services
from helix.execution.live_gate import LiveTradingLockedError
from helix.spaces.live import LiveReadiness, assess, open_live_space
from helix.spaces.venue import VenueError


def _readiness(svc: Services, space_id: str, *, signed_off: bool = False) -> LiveReadiness:
    try:
        space = svc.desk.get(space_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That space does not exist") from exc
    return assess(
        space,
        desk=svc.desk,
        lab=svc.lab,
        helix_mode=svc.settings.helix_mode,
        passcode_set=svc.passcode.is_set,
        venue=lambda: svc.venue("broker_live"),
        signed_off=signed_off,
        audit=svc.audit if signed_off else None,
    )


@router.get("/spaces/{space_id}/live", response_model=LiveReadiness, tags=["live"])
def live_readiness(space_id: str, request: Request) -> LiveReadiness:
    """Checklist between this paper space and real money."""
    return _readiness(services(request), space_id)


class GoLiveBody(BaseModel):
    capital: float = Field(ge=1.0)
    phrase: str
    passcode: str


@router.post("/spaces/{space_id}/live", status_code=201, tags=["live"])
def go_live(space_id: str, body: GoLiveBody, request: Request) -> dict[str, Any]:
    """Open a real-money twin. Needs every check, the passcode and the typed sentence."""
    svc = services(request)
    require_passcode(svc, body.passcode)
    ready = _readiness(svc, space_id, signed_off=True)
    try:
        made = open_live_space(svc.desk.get(space_id), body.capital, body.phrase, ready, svc.desk)
    except (LiveTradingLockedError, ValueError, VenueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _space_detail(svc, made)
