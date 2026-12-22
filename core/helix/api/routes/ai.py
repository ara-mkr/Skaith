from __future__ import annotations

from typing import Any

from fastapi import Request

from helix.api.routes.common import router, services
from helix.api.services import AIChoice


@router.put("/settings/ai", tags=["settings"])
def set_ai(body: AIChoice, request: Request) -> dict[str, Any]:
    svc = services(request)
    svc.preferences.update(ai=body)
    return svc.ai_status()


@router.get("/ai/openrouter-models", tags=["copilot"])
def list_openrouter_models(request: Request) -> dict[str, Any]:
    return {"models": services(request).router_models()}
