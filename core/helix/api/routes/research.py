from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request
from pydantic import BaseModel, ValidationError

from helix.api.routes.common import router, services
from helix.api.services import dump
from helix.data.history import DataUnavailableError
from helix.research.catalog import CATALOG, UNIVERSES, survivorship_warning
from helix.research.evidence import EvidenceReport
from helix.research.jobs import Job
from helix.research.search import SearchGoal, SearchResult
from helix.research.spec import StrategySpec
from helix.validation.holdout import HoldoutAlreadyUsedError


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
