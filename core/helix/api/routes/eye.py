from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request
from pydantic import BaseModel

from helix.api.routes.common import router, services


class WatcherBody(BaseModel):
    on: bool | None = None
    trades: bool | None = None


@router.get("/watcher", tags=["watcher"])
def watcher_view(request: Request) -> dict[str, Any]:
    """The news it read, the calls it made and how each source has done so far."""
    return services(request).watcher.view()


@router.get("/watcher/brief", tags=["watcher"])
def watcher_brief(request: Request) -> dict[str, Any]:
    return services(request).watcher.brief()


@router.put("/watcher", tags=["watcher"])
def switch_watcher(body: WatcherBody, request: Request) -> dict[str, Any]:
    svc = services(request)
    if svc.is_spectator:
        raise HTTPException(status_code=409, detail="Another Skaith is running the watcher")
    if body.on is not None:
        svc.watcher.switch(body.on)
    if body.trades is not None:
        svc.watcher.let_trade(body.trades)
    return svc.watcher.brief()


@router.post("/watcher/look", status_code=202, tags=["watcher"])
def look_now(request: Request) -> dict[str, str]:
    """Read everything and judge it now, without waiting for the timer."""
    svc = services(request)
    if svc.is_spectator:
        raise HTTPException(status_code=409, detail="Another Skaith is running the watcher")

    def work(report: Any) -> dict[str, Any]:
        report(0.1, "Reading the sources")
        return dict(svc.watcher.round(force=True))

    return {"job_id": svc.jobs.submit("watcher", "Reading the news", work).id}
