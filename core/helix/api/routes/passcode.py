from __future__ import annotations

from fastapi import HTTPException

from helix.api.passcode import PasscodeError
from helix.api.services import Services


def require_passcode(svc: Services, attempt: str) -> None:
    try:
        svc.passcode.check(attempt)
    except PasscodeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
