from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from helix.api.connections import ConnectionResult, check_connection
from helix.api.passcode import PasscodeError
from helix.api.routes.common import router, services
from helix.notify import NotifyPreferences


@router.put("/settings/notifications", tags=["settings"])
def set_notifications(body: NotifyPreferences, request: Request) -> dict[str, Any]:
    return services(request).preferences.update(notify=body).notify.model_dump()


class AmountsBody(BaseModel):
    hidden: bool


@router.put("/settings/notifications/amounts", tags=["settings"])
def set_notice_amounts(body: AmountsBody, request: Request) -> dict[str, Any]:
    """Follows "Hide balances", so the computer's own notices hide them too."""
    store = services(request).preferences
    wanted = store.current.notify.model_copy(update={"hide_amounts": body.hidden})
    return store.update(notify=wanted).notify.model_dump()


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


@router.post(
    "/settings/connections/{name}/test", response_model=ConnectionResult, tags=["settings"]
)
def try_connection(name: str, request: Request) -> ConnectionResult:
    """Ask a service whether it accepts the saved key."""
    try:
        return check_connection(name, services(request).settings)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That connection cannot be tested") from exc
