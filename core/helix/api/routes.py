"""Research, copilot and paper-desk endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError

from helix.ai.copilot import Conversation, market_snapshot
from helix.api.services import AIChoice, Services, dump, spend_today
from helix.data.history import DataUnavailableError
from helix.research.catalog import CATALOG, UNIVERSES, survivorship_warning
from helix.research.evidence import EvidenceReport
from helix.research.jobs import Job
from helix.research.search import SearchGoal, SearchResult
from helix.research.spec import StrategySpec
from helix.spaces import CreateSpace, Space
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
        "tracking": svc.desk.tracking(space),
    }


def _space_call(request: Request, action: str, space_id: str) -> dict[str, Any]:
    svc = services(request)
    try:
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
        "halted": halt.halted,
        "halt_reason": halt.reason if halt.halted else "",
        "desk": {
            "active": svc.desk.running,
            "primary": svc.is_primary,
            "last_update": svc.desk.last_tick.isoformat() if svc.desk.last_tick else None,
            "problem": svc.desk.last_error,
        },
        **svc.desk.summary(),
        "space_rows": [_space_row(svc, s) for s in spaces],
        "recent_fills": fills[:12],
        "recent_events": events[:20],
        "recent_runs": svc.lab.list_runs(6),
        "ai_spend_today": spend_today(svc.audit, datetime.now(tz=UTC).date().isoformat()),
    }


@router.get("/spaces", tags=["desk"])
def list_spaces(request: Request) -> dict[str, Any]:
    svc = services(request)
    return {"spaces": [_space_row(svc, s) for s in svc.desk.list_spaces()]}


@router.post("/spaces", status_code=201, tags=["desk"])
def create_space(body: NewSpaceBody, request: Request) -> dict[str, Any]:
    """Fund a paper space from a tested report or a built-in strategy."""
    svc = services(request)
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
    space = svc.desk.create(body, spec, strategy_id=sid, run_id=body.run_id, grade=grade)
    return _space_detail(svc, space)


@router.get("/spaces/{space_id}", tags=["desk"])
def get_space(space_id: str, request: Request) -> dict[str, Any]:
    return _space_call(request, "get", space_id)


@router.post("/spaces/{space_id}/pause", tags=["desk"])
def pause_space(space_id: str, request: Request) -> dict[str, Any]:
    return _space_call(request, "pause", space_id)


@router.post("/spaces/{space_id}/resume", tags=["desk"])
def resume_space(space_id: str, request: Request) -> dict[str, Any]:
    return _space_call(request, "resume", space_id)


@router.post("/spaces/{space_id}/liquidate", tags=["desk"])
def liquidate_space(space_id: str, request: Request) -> dict[str, Any]:
    return _space_call(request, "liquidate", space_id)


@router.delete("/spaces/{space_id}", tags=["desk"])
def delete_space(space_id: str, request: Request) -> dict[str, str]:
    svc = services(request)
    try:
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
