from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request
from pydantic import BaseModel

from helix.api.routes.common import router, services
from helix.phone import PhoneServer


class PhoneBody(BaseModel):
    on: bool


def _phone(request: Request) -> PhoneServer:
    svc = services(request)
    if svc.is_spectator:
        raise HTTPException(
            status_code=409,
            detail="Another Skaith is doing the trading. Change the phone page there",
        )
    return svc.phone


@router.get("/settings/phone", tags=["settings"])
def phone_page(request: Request) -> dict[str, Any]:
    """Whether the phone page is on, with its link and the same link as a QR code."""
    return services(request).phone.view()


@router.put("/settings/phone", tags=["settings"])
def switch_phone_page(body: PhoneBody, request: Request) -> dict[str, Any]:
    phone = _phone(request)
    phone.switch(body.on)
    return phone.view()


@router.post("/settings/phone/renew", tags=["settings"])
def renew_phone_link(request: Request) -> dict[str, Any]:
    """Make a new link and cut off every phone that has the old one."""
    phone = _phone(request)
    phone.renew()
    return phone.view()
