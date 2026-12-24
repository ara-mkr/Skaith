from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from helix.ai.copilot import Conversation
from helix.api.routes.common import router, services


class AskBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None
    replace: bool = False


@router.get("/copilot", tags=["copilot"])
def copilot_home(request: Request) -> dict[str, Any]:
    svc = services(request)
    return {"conversations": svc.copilot.list_conversations(), "ai": svc.ai_status()}


@router.post("/copilot/ask", response_model=Conversation, status_code=202, tags=["copilot"])
def copilot_ask(body: AskBody, request: Request) -> Conversation:
    if not body.text.strip():
        raise HTTPException(status_code=400, detail="Type a question first")
    try:
        return services(request).copilot.ask(body.text, body.conversation_id, replace=body.replace)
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


@router.post("/copilot/{conversation_id}/stop", response_model=Conversation, tags=["copilot"])
def copilot_stop(conversation_id: str, request: Request) -> Conversation:
    try:
        return services(request).copilot.stop(conversation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That conversation does not exist") from exc


@router.delete("/copilot/{conversation_id}", tags=["copilot"])
def copilot_delete(conversation_id: str, request: Request) -> dict[str, str]:
    try:
        services(request).copilot.delete(conversation_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"deleted": conversation_id}
