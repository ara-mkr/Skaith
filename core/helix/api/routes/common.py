from __future__ import annotations

from fastapi import APIRouter, Request

from helix.api.services import Services

router = APIRouter(prefix="/api/v1")


def services(request: Request) -> Services:
    svc: Services = request.app.state.services
    return svc
