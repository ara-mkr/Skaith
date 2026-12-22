from __future__ import annotations

from typing import Any

from fastapi import Request

from helix.api.routes.common import router, services
from helix.api.services import dump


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
