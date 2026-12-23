"""Voice, for the person at this computer only. Sound is used once and never written down."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from helix.api.routes import services
from helix.api.services import Services, dump
from helix.voice.studio import VoiceNotReadyError, on_this_computer
from helix.voice.wake import after_wake

router = APIRouter(prefix="/api/v1/voice", tags=["voice"])
_LONGEST_SOUND = 2 * 16_000 * 30  # half a minute of 16-bit samples


def _here(request: Request) -> bool:
    return on_this_computer(
        request.client.host if request.client else "",
        request.headers.get("host", ""),
        "x-forwarded-for" in request.headers or "forwarded" in request.headers,
    )


def _local(request: Request) -> Services:
    if not _here(request):
        raise HTTPException(
            status_code=403, detail="Voice works only on the computer that runs the app"
        )
    return services(request)


def _state(request: Request) -> dict[str, Any]:
    svc = services(request)
    return {
        **dump(svc.voice.pack.state()),
        "possible": svc.voice.possible and _here(request),
        "name": svc.assistant(),
    }


@router.get("")
def state(request: Request) -> dict[str, Any]:
    return _state(request)


@router.post("/download", status_code=202)
def download(request: Request) -> dict[str, Any]:
    """Fetch the voice files. Called only after the person has seen the size and agreed."""
    svc = _local(request)
    if not svc.voice.possible:
        raise HTTPException(status_code=409, detail="This version of the app cannot use voice")
    svc.voice.pack.start()
    return _state(request)


@router.delete("/files")
def remove(request: Request) -> dict[str, Any]:
    svc = _local(request)
    try:
        svc.voice.remove()
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _state(request)


@router.post("/warm")
def warm(request: Request) -> dict[str, bool]:
    svc = _local(request)
    try:
        svc.voice.warm()
    except VoiceNotReadyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ready": True}


@router.post("/hear")
async def hear(request: Request) -> dict[str, Any]:
    """Words in up to half a minute of 16 kHz, 16-bit sound, and whether the name was called."""
    svc = _local(request)
    raw = await request.body()
    if len(raw) > _LONGEST_SOUND:
        raise HTTPException(status_code=413, detail="That is too long. Try a shorter question")
    try:
        text = await asyncio.to_thread(svc.voice.hear, raw)
    except VoiceNotReadyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    rest = after_wake(text, svc.assistant())
    return {"text": text, "called": rest is not None, "rest": rest or ""}


class SayBody(BaseModel):
    text: str = Field(min_length=1, max_length=600)


@router.post("/say")
def say(body: SayBody, request: Request) -> Response:
    """One sentence as a WAV file, in the one voice there is."""
    svc = _local(request)
    try:
        return Response(
            svc.voice.say(body.text),
            media_type="audio/wav",
            headers={"Cache-Control": "no-store"},
        )
    except VoiceNotReadyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
