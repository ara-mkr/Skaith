"""Research, copilot and paper-desk endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError

from helix.ai.copilot import Conversation, market_snapshot
from helix.ai.providers.subscription import model_label
from helix.api.passcode import PasscodeError
from helix.api.services import AIChoice, Services, dump, spend_today
from helix.data.history import DataUnavailableError
from helix.execution.live_gate import LiveTradingLockedError
from helix.missions.authors import label
from helix.missions.models import STYLES, Mission, NewMission, Team
from helix.notify import NotifyPreferences
from helix.research.catalog import CATALOG, UNIVERSES, survivorship_warning
from helix.research.evidence import EvidenceReport
from helix.research.jobs import Job
from helix.research.search import SearchGoal, SearchResult
from helix.research.spec import StrategySpec
from helix.spaces import CreateSpace, Space
from helix.spaces.live import LiveReadiness, assess, in_cooldown, open_live_space
from helix.spaces.venue import VenueError
from helix.validation.holdout import HoldoutAlreadyUsedError

router = APIRouter(prefix="/api/v1")


def services(request: Request) -> Services:
    svc: Services = request.app.state.services
    return svc


class SpecBody(BaseModel):
    """Either a built-in strategy id or a full custom spec."""

    strategy_id: str | None = None
    spec: dict[str, Any] | None = None

    def resolve(self) -> tuple[str | None, StrategySpec]:
        if self.spec is not None:
            try:
                spec = StrategySpec.model_validate(self.spec)
            except ValidationError as exc:
                raise HTTPException(status_code=422, detail=spec_errors(exc)) from exc
            known = next((k for k, s in CATALOG.items() if s == spec), None)
            return known, spec
        if self.strategy_id in CATALOG:
            return self.strategy_id, CATALOG[self.strategy_id]
        raise HTTPException(status_code=404, detail="Unknown strategy")


def spec_errors(exc: ValidationError) -> list[dict[str, str]]:
    """Validation problems as field + sentence pairs the form can show in place."""
    return [
        {
            "field": ".".join(str(p) for p in e["loc"]),
            "message": e["msg"].removeprefix("Value error, "),
        }
        for e in exc.errors()
    ]


# -- research ------------------------------------------------------------------------------------


@router.get("/strategies", tags=["research"])
def strategies(request: Request) -> dict[str, Any]:
    """Built-in strategies with their most recent evidence, if any."""
    latest: dict[str, dict[str, Any]] = {}
    for row in services(request).lab.list_runs(500):
        latest.setdefault(row["spec_fingerprint"], row)
    return {
        "strategies": [
            {
                "id": sid,
                "spec": dump(spec),
                "rules": spec.describe(),
                "latest_run": latest.get(spec.fingerprint()),
            }
            for sid, spec in CATALOG.items()
        ]
    }


@router.get("/universes", tags=["research"])
def universes() -> dict[str, Any]:
    return {"universes": [u.model_dump() for u in UNIVERSES]}


@router.post("/research/validate", tags=["research"])
def validate_spec(body: SpecBody) -> dict[str, Any]:
    """Check a spec while it is being edited and explain it in words."""
    try:
        spec = StrategySpec.model_validate(body.spec or {})
    except ValidationError as exc:
        return {"valid": False, "errors": spec_errors(exc), "rules": [], "warning": ""}
    return {
        "valid": True,
        "errors": [],
        "rules": spec.describe(),
        "warning": survivorship_warning(spec.universe),
    }


@router.get("/research/runs", tags=["research"])
def list_runs(request: Request) -> dict[str, Any]:
    return {"runs": services(request).lab.list_runs()}


@router.post("/research/runs", response_model=Job, status_code=202, tags=["research"])
def start_run(body: SpecBody, request: Request) -> Job:
    """Queue a full evidence report."""
    svc = services(request)
    sid, spec = body.resolve()

    def work(report: Any) -> dict[str, Any]:
        return {"run_id": svc.lab.evaluate(spec, strategy_id=sid, progress=report).id}

    return svc.jobs.submit("backtest", spec.name, work)


@router.get("/research/runs/{run_id}", response_model=EvidenceReport, tags=["research"])
def get_run(run_id: str, request: Request) -> EvidenceReport:
    try:
        return services(request).lab.get(run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That report does not exist") from exc


@router.post("/research/runs/{run_id}/holdout", response_model=EvidenceReport, tags=["research"])
def open_holdout(run_id: str, request: Request) -> EvidenceReport:
    """Spend the one permitted look at the sealed data."""
    try:
        return services(request).lab.open_holdout(run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That report does not exist") from exc
    except HoldoutAlreadyUsedError as exc:
        raise HTTPException(
            status_code=409,
            detail="The sealed data was already used for this exact strategy. A second look "
            "would no longer be a fair test.",
        ) from exc
    except (DataUnavailableError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/research/searches", tags=["research"])
def list_searches(request: Request) -> dict[str, Any]:
    return {"searches": services(request).search.list_searches()}


@router.post("/research/searches", response_model=Job, status_code=202, tags=["research"])
def start_search(goal: SearchGoal, request: Request) -> Job:
    svc = services(request)
    try:
        symbols, _ = goal.resolve()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    def work(report: Any) -> dict[str, Any]:
        found = svc.search.run(goal, progress=report)
        return {"search_id": found.id, "run_id": found.winner_run_id}

    return svc.jobs.submit("search", f"Search across {len(symbols)} symbols", work)


@router.get("/research/searches/{search_id}", response_model=SearchResult, tags=["research"])
def get_search(search_id: str, request: Request) -> SearchResult:
    try:
        return services(request).search.get(search_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That search does not exist") from exc


@router.get("/jobs", tags=["jobs"])
def list_jobs(request: Request) -> dict[str, Any]:
    return {"jobs": [dump(j) for j in services(request).jobs.list_jobs()]}


@router.get("/jobs/{job_id}", response_model=Job, tags=["jobs"])
def get_job(job_id: str, request: Request) -> Job:
    try:
        return services(request).jobs.get(job_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That job does not exist") from exc


@router.post("/jobs/{job_id}/cancel", response_model=Job, tags=["jobs"])
def cancel_job(job_id: str, request: Request) -> Job:
    try:
        return services(request).jobs.cancel(job_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That job does not exist") from exc


# -- copilot -------------------------------------------------------------------------------------


class AskBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None


@router.get("/copilot", tags=["copilot"])
def copilot_home(request: Request) -> dict[str, Any]:
    svc = services(request)
    return {"conversations": svc.copilot.list_conversations(), "ai": svc.ai_status()}


@router.post("/copilot/ask", response_model=Conversation, status_code=202, tags=["copilot"])
def copilot_ask(body: AskBody, request: Request) -> Conversation:
    if not body.text.strip():
        raise HTTPException(status_code=400, detail="Type a question first")
    try:
        return services(request).copilot.ask(body.text, body.conversation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That conversation does not exist") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/copilot/{conversation_id}", response_model=Conversation, tags=["copilot"])
def copilot_get(conversation_id: str, request: Request) -> Conversation:
    try:
        return services(request).copilot.get(conversation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That conversation does not exist") from exc


@router.delete("/copilot/{conversation_id}", tags=["copilot"])
def copilot_delete(conversation_id: str, request: Request) -> dict[str, str]:
    try:
        services(request).copilot.delete(conversation_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"deleted": conversation_id}


@router.put("/settings/ai", tags=["settings"])
def set_ai(body: AIChoice, request: Request) -> dict[str, Any]:
    svc = services(request)
    svc.preferences.update(ai=body)
    return svc.ai_status()


# -- paper desk ----------------------------------------------------------------------------------


class NewSpaceBody(CreateSpace):
    run_id: str | None = None
    strategy_id: str | None = None


def _space_row(svc: Services, space: Space) -> dict[str, Any]:
    value = space.value()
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
        "day_return": (
            value / space.day_start - 1
            if space.day == datetime.now(tz=UTC).date().isoformat() and space.day_start
            else 0.0
        ),
        "drawdown": value / space.peak - 1 if space.peak else 0.0,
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


def _refuse_if_managed(space: Space) -> None:
    """A strategy inside an AI space shares its money, so only the AI space may move it."""
    if space.mission_id is not None:
        raise HTTPException(
            status_code=409, detail="An AI space runs this strategy. Use the controls there"
        )


def _space_call(request: Request, action: str, space_id: str) -> dict[str, Any]:
    svc = services(request)
    try:
        if action != "get":
            _refuse_if_managed(svc.desk.get(space_id))
        space: Space = getattr(svc.desk, action)(space_id)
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
    return {
        "mode": svc.settings.helix_mode,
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


def require_passcode(svc: Services, attempt: str) -> None:
    try:
        svc.passcode.check(attempt)
    except PasscodeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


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


# -- AI spaces -----------------------------------------------------------------------------------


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


@router.get("/ai/openrouter-models", tags=["copilot"])
def list_openrouter_models(request: Request) -> dict[str, Any]:
    return {"models": services(request).router_models()}


# -- notifications and passcode ------------------------------------------------------------------


@router.get("/notifications", tags=["notifications"])
def notifications(request: Request) -> dict[str, Any]:
    svc = services(request)
    return {
        "unread": svc.notices.unread(),
        "notices": [dump(n) for n in svc.notices.list_notices()],
        "preferences": svc.preferences.current.notify.model_dump(),
    }


@router.post("/notifications/read", tags=["notifications"])
def notifications_read(request: Request) -> dict[str, int]:
    services(request).notices.mark_all_read()
    return {"unread": 0}


@router.put("/settings/notifications", tags=["settings"])
def set_notifications(body: NotifyPreferences, request: Request) -> dict[str, Any]:
    return services(request).preferences.update(notify=body).notify.model_dump()


@router.get("/lessons", tags=["desk"])
def lessons(request: Request) -> dict[str, Any]:
    """What past losses taught, newest first."""
    return {"lessons": services(request).reviewer.lessons(50)}


class PasscodeBody(BaseModel):
    new: str = Field(max_length=200)
    current: str = Field(default="", max_length=200)


@router.put("/settings/passcode", tags=["settings"])
def set_passcode(body: PasscodeBody, request: Request) -> dict[str, bool]:
    try:
        services(request).passcode.set(body.new, body.current)
    except PasscodeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"set": True}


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


@router.get("/market/snapshot", tags=["market"])
def snapshot(symbols: str, request: Request) -> dict[str, Any]:
    """Return, trend and volatility of closed daily bars for a comma-separated symbol list."""
    names = [s for s in symbols.split(",") if s.strip()][:10]
    try:
        return {"markets": market_snapshot(services(request).history, names)}
    except (ValueError, DataUnavailableError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
