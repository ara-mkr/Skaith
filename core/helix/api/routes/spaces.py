from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, Request
from pydantic import BaseModel

from helix import __version__
from helix.api.routes.common import router, services
from helix.api.routes.mission_views import _mission_row
from helix.api.routes.passcode import require_passcode
from helix.api.routes.space_views import _space_detail, _space_row
from helix.api.services import dump, spend_today
from helix.data.market_hours import us_session
from helix.research.catalog import CATALOG
from helix.research.jobs import Job
from helix.spaces import CreateSpace, Space
from helix.spaces.desk import NewName
from helix.spaces.live import in_cooldown
from helix.spaces.venue import VenueError


class NewSpaceBody(CreateSpace):
    run_id: str | None = None
    strategy_id: str | None = None


def _refuse_if_managed(space: Space) -> None:
    """A strategy inside an AI space shares its money, so only the AI space may move it."""
    if space.mission_id is not None:
        raise HTTPException(
            status_code=409, detail="An AI space runs this strategy. Use the controls there"
        )


def _space_call(request: Request, action: str, space_id: str, *args: Any) -> dict[str, Any]:
    svc = services(request)
    try:
        if action != "get":
            _refuse_if_managed(svc.desk.get(space_id))
        space: Space = getattr(svc.desk, action)(space_id, *args)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That space does not exist") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _space_detail(svc, space)


@router.get("/overview", tags=["desk"])
def overview(request: Request) -> dict[str, Any]:
    """Everything the home screen shows, from real recorded state."""
    svc = services(request)
    spaces = svc.desk.list_spaces()
    fills = sorted(
        ({**dump(f), "space": s.name, "space_id": s.id} for s in spaces for f in s.fills),
        key=lambda f: str(f["filled_at"]),
        reverse=True,
    )
    events = sorted(
        ({**dump(e), "space": s.name, "space_id": s.id} for s in spaces for e in s.events),
        key=lambda e: str(e["at"]),
        reverse=True,
    )
    halt = svc.kill_switch.state()
    market_open, changes_at = us_session(datetime.now(tz=UTC))
    return {
        "mode": svc.settings.helix_mode,
        "version": __version__,
        "market": {"open": market_open, "changes_at": changes_at.astimezone(UTC).isoformat()},
        "unread": svc.notices.unread(),
        "halted": halt.halted,
        "halt_reason": halt.reason if halt.halted else "",
        "desk": {
            "active": svc.desk.running,
            "primary": svc.is_primary,
            "last_update": svc.desk.last_tick.isoformat() if svc.desk.last_tick else None,
            "problem": svc.desk.last_error,
        },
        **svc.desk.summary(),
        "space_rows": [_space_row(svc, s) for s in spaces if s.mission_id is None],
        "ai_spaces": [_mission_row(svc, m) for m in svc.missions.list_missions()],
        "recent_fills": fills[:12],
        "recent_events": events[:20],
        "recent_runs": svc.lab.list_runs(6),
        "ai_spend_today": spend_today(svc.audit, datetime.now(tz=UTC).date().isoformat()),
    }


@router.get("/spaces", tags=["desk"])
def list_spaces(request: Request) -> dict[str, Any]:
    svc = services(request)
    rows = [_space_row(svc, s) for s in svc.desk.list_spaces() if s.mission_id is None]
    return {"spaces": rows}


@router.post("/spaces", status_code=201, tags=["desk"])
def create_space(body: NewSpaceBody, request: Request) -> dict[str, Any]:
    """Fund a paper space from a tested report or a built-in strategy."""
    svc = services(request)
    if body.capital < 100:
        raise HTTPException(status_code=400, detail="Start a space with at least $100")
    grade, spec, sid = "", None, body.strategy_id
    if body.run_id:
        try:
            report = svc.lab.get(body.run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="That report does not exist") from exc
        grade, spec, sid = report.verdict.grade, report.spec, report.strategy_id
    elif body.strategy_id in CATALOG:
        spec = CATALOG[body.strategy_id]
    if spec is None:
        raise HTTPException(status_code=400, detail="Choose a strategy to run")
    try:
        space = svc.desk.create(body, spec, strategy_id=sid, run_id=body.run_id, grade=grade)
    except (ValueError, VenueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _space_detail(svc, space)


@router.get("/spaces/{space_id}", tags=["desk"])
def get_space(space_id: str, request: Request) -> dict[str, Any]:
    return _space_call(request, "get", space_id)


@router.post("/spaces/{space_id}/pause", tags=["desk"])
def pause_space(space_id: str, request: Request) -> dict[str, Any]:
    return _space_call(request, "pause", space_id)


@router.put("/spaces/{space_id}/name", tags=["desk"])
def rename_space(space_id: str, body: NewName, request: Request) -> dict[str, Any]:
    return _space_call(request, "rename", space_id, body.name)


class ResumeBody(BaseModel):
    passcode: str = ""
    override: bool = False


@router.post("/spaces/{space_id}/resume", tags=["desk"])
def resume_space(space_id: str, request: Request, body: ResumeBody | None = None) -> dict[str, Any]:
    """Restart a space. After a halt this respects the review's verdict and cooling-off time."""
    svc, ask = services(request), body or ResumeBody()
    try:
        space = svc.desk.get(space_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That space does not exist") from exc
    if space.venue == "broker_live":
        require_passcode(svc, ask.passcode)
    if space.status == "halted" and space.review and not ask.override:
        if space.review["decision"] == "replace":
            raise HTTPException(
                status_code=409,
                detail="The review advises against restarting this strategy unchanged",
            )
        if left := in_cooldown(space, svc.desk.now()):
            hours = max(1, round(left.total_seconds() / 3600))
            raise HTTPException(status_code=409, detail=f"Cooling off for another {hours} hour(s)")
    return _space_call(request, "resume", space_id)


@router.post("/spaces/{space_id}/review", response_model=Job, status_code=202, tags=["desk"])
def review_space(space_id: str, request: Request) -> Job:
    """Run the loss review again, for example after the app was closed during one."""
    svc = services(request)
    try:
        if svc.desk.get(space_id).status != "halted":
            raise HTTPException(status_code=409, detail="Only stopped spaces need a review")
        return svc.jobs.get(svc.start_review(space_id))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That space does not exist") from exc


@router.get("/lessons", tags=["desk"])
def lessons(request: Request) -> dict[str, Any]:
    """What past losses taught, newest first."""
    return {"lessons": services(request).reviewer.lessons(50)}


@router.post("/spaces/{space_id}/liquidate", tags=["desk"])
def liquidate_space(space_id: str, request: Request) -> dict[str, Any]:
    return _space_call(request, "liquidate", space_id)


@router.delete("/spaces/{space_id}", tags=["desk"])
def delete_space(space_id: str, request: Request) -> dict[str, str]:
    svc = services(request)
    try:
        _refuse_if_managed(svc.desk.get(space_id))
        svc.desk.delete(space_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That space does not exist") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"deleted": space_id}
