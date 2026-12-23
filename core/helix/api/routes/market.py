from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request

from helix.ai.copilot import market_snapshot
from helix.api.routes.common import router, services
from helix.data.history import DataUnavailableError


@router.get("/market/snapshot", tags=["market"])
def snapshot(symbols: str, request: Request) -> dict[str, Any]:
    """Return, trend and volatility of closed daily bars for a comma-separated symbol list."""
    names = [s for s in symbols.split(",") if s.strip()][:10]
    try:
        return {"markets": market_snapshot(services(request).history, names)}
    except (ValueError, DataUnavailableError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
