from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request

from helix.api.routes.common import router, services
from helix.api.services import dump
from helix.research.jobs import Job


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
