"""The watcher's extra sources: the SEC's contact address, podcasts and listening to a tab."""

from __future__ import annotations

import asyncio
import re
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from helix.api.routes import services
from helix.api.services import Services
from helix.api.voice_routes import _LONGEST_SOUND, _local
from helix.eye.more import More
from helix.voice.studio import VoiceNotReadyError

router = APIRouter(prefix="/api/v1", tags=["sources"])
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")


def _more(request: Request) -> More:
    more: More = request.app.state.more
    return more


def _mine(request: Request) -> Services:
    svc = services(request)
    if svc.is_spectator:
        raise HTTPException(status_code=409, detail="Another Skaith is running the watcher")
    return svc


@router.get("/sources")
def sources(request: Request) -> dict[str, Any]:
    svc, more = services(request), _more(request)
    return {
        "sec": more.edgar.ready,
        "voice": svc.voice.pack.state().status,
        "podcasts": more.podcasts.view(),
    }


class ContactBody(BaseModel):
    email: str = Field(max_length=120)


@router.put("/sources/sec")
def set_contact(body: ContactBody, request: Request) -> dict[str, Any]:
    """The address the SEC asks for. It is sent to the SEC only. Empty forgets it."""
    svc, email = _mine(request), body.email.strip()
    if email and not _EMAIL.fullmatch(email):
        raise HTTPException(status_code=400, detail="That does not look like an email address")
    svc.save_key("SEC_EDGAR_USER_AGENT", f"Skaith {email}" if email else "")
    _more(request).refresh()
    return sources(request)


class SwitchBody(BaseModel):
    on: bool


@router.put("/sources/podcasts")
def switch_podcasts(body: SwitchBody, request: Request) -> dict[str, Any]:
    svc, podcasts = _mine(request), _more(request).podcasts
    if body.on and not podcasts.possible:
        raise HTTPException(status_code=409, detail="This version of the app cannot read podcasts")
    if body.on and svc.voice.pack.state().status != "ready":
        raise HTTPException(status_code=409, detail="Set up voice first")
    podcasts.switch(body.on)
    return sources(request)


@router.get("/listen")
def listened(request: Request) -> dict[str, Any]:
    svc = services(request)
    return {"voice": svc.voice.pack.state().status, "pieces": _more(request).tabs.view()}


@router.post("/listen")
async def listen(
    request: Request, name: Annotated[str, Query(max_length=80)] = ""
) -> dict[str, Any]:
    """Up to half a minute of a tab's sound, 16 kHz and 16-bit. Only its text is kept."""
    _local(request)
    _mine(request)
    raw = await request.body()
    if len(raw) > _LONGEST_SOUND:
        raise HTTPException(status_code=413, detail="That piece of sound is too long")
    try:
        piece = await asyncio.to_thread(_more(request).tabs.take, name, raw)
    except VoiceNotReadyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"piece": piece.model_dump(mode="json") if piece else None}


@router.delete("/listen")
def forget(request: Request) -> dict[str, Any]:
    _mine(request)
    _more(request).tabs.forget()
    return listened(request)
