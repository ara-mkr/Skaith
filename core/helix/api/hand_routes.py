"""Trading by hand: the account, the warnings, the drawings and the coach."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError

from helix.ai.names import MAX_NAME, clean_name
from helix.api.routes import services
from helix.api.services import Services, dump
from helix.api.state import TIMEFRAME_STEPS
from helix.data.history import DataUnavailableError, market_is_open, normalize_symbol
from helix.hand.book import NoAccountError, UnseenWarningsError
from helix.hand.feedback import give_feedback
from helix.hand.models import Exits, HandAccount, Ticket
from helix.hand.trades import finished_trades

router = APIRouter(prefix="/api/v1", tags=["by hand"])


@contextmanager
def _plain_errors() -> Iterator[None]:
    """Turn refusals into answers a person can act on."""
    try:
        yield
    except NoAccountError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except UnseenWarningsError as exc:
        words = " ".join(f"{w.title}. {w.text}" for w in exc.warnings)
        raise HTTPException(status_code=409, detail=words) from exc
    except DataUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="That is not a valid order") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _trader(request: Request) -> Services:
    """Only the process that owns the data folder may change the account."""
    svc = services(request)
    if svc.is_spectator:
        raise HTTPException(status_code=409, detail="Another window is doing the trading")
    return svc


def _view(svc: Services, account: HandAccount) -> dict[str, Any]:
    value, trades = account.value(), finished_trades(account.fills)
    positions = []
    for symbol, p in sorted(account.positions.items()):
        price = account.prices.get(symbol, p.average_price)
        worth = p.quantity * price
        positions.append(
            {
                "symbol": symbol,
                **dump(p),
                "price": price,
                "value": worth,
                "share": worth / value if value else 0.0,
                "pnl": (price - p.average_price) * p.quantity,
                "pnl_share": price / p.average_price - 1,
                "loss_at_stop": (p.average_price - p.stop) * p.quantity if p.stop else None,
            }
        )
    return {
        "started": True,
        "halted": svc.kill_switch.is_halted(),
        "capital": account.capital,
        "cash": account.cash,
        "value": value,
        "total_return": value / account.capital - 1,
        "day_pnl": (
            value - account.day_start
            if account.day == datetime.now(tz=UTC).date().isoformat()
            else 0.0  # nothing was held today, so nothing changed
        ),
        "positions": positions,
        "orders": [dump(o) for o in account.orders],
        "fills": [dump(f) for f in account.fills[::-1][:200]],
        "trades": [dump(t) for t in trades[::-1][:200]],
        "events": [dump(e) for e in account.events[::-1][:40]],
        "curve": [dump(p) for p in account.equity],
        "feedback": give_feedback(trades).model_dump(),
    }


@router.get("/hand")
def hand(request: Request) -> dict[str, Any]:
    svc = services(request)
    return _view(svc, svc.hand.get()) if svc.hand.started else {"started": False}


class OpenBody(BaseModel):
    capital: float = Field(default=10_000.0, ge=100.0, le=10_000_000.0)


@router.post("/hand/open", status_code=201)
def open_account(body: OpenBody, request: Request) -> dict[str, Any]:
    """Start with a new pot of simulated money. An earlier account is archived, not deleted."""
    svc = _trader(request)
    return _view(svc, svc.hand.open(body.capital))


@router.post("/hand/preview")
def preview(ticket: Ticket, request: Request) -> dict[str, Any]:
    """What an order would do, and every warning about it. Sends nothing."""
    with _plain_errors():
        return dump(services(request).hand.preview(ticket))


@router.get("/hand/quote")
def quote(symbol: str, request: Request) -> dict[str, Any]:
    with _plain_errors():
        sym = normalize_symbol(symbol)
        found = services(request).hand.price(sym)
    return {
        "symbol": sym,
        "price": found.price,
        "as_of": found.as_of.isoformat(),
        "market_open": market_is_open(sym, datetime.now(tz=UTC)),
    }


class OrderBody(BaseModel):
    ticket: Ticket
    seen: list[str] = Field(default_factory=list, max_length=30)


@router.post("/hand/orders", status_code=201)
def place(body: OrderBody, request: Request) -> dict[str, Any]:
    """Send an order the person confirmed. Refused while a warning has not been shown."""
    svc = _trader(request)
    with _plain_errors():
        return _view(svc, svc.hand.place(body.ticket, body.seen))


@router.delete("/hand/orders/{order_id}")
def cancel(order_id: str, request: Request) -> dict[str, Any]:
    svc = _trader(request)
    with _plain_errors():
        return _view(svc, svc.hand.cancel(order_id))


class ExitsBody(Exits):
    symbol: str
    seen: list[str] = Field(default_factory=list, max_length=30)


@router.put("/hand/exits")
def set_exits(body: ExitsBody, request: Request) -> dict[str, Any]:
    svc = _trader(request)
    with _plain_errors():
        exits = Exits(stop=body.stop, target=body.target)
        return _view(svc, svc.hand.set_exits(normalize_symbol(body.symbol), exits, body.seen))


# -- drawings ------------------------------------------------------------------------------------


def _drawings(svc: Services, symbol: str) -> dict[str, Any]:
    with _plain_errors():
        return {"drawings": [dump(d) for d in svc.board.on(symbol)]}


@router.get("/hand/drawings")
def drawings(symbol: str, request: Request) -> dict[str, Any]:
    return _drawings(services(request), symbol)


@router.delete("/hand/drawings")
def clear_drawings(symbol: str, request: Request) -> dict[str, Any]:
    svc = services(request)
    with _plain_errors():
        svc.board.clear(symbol)
    return _drawings(svc, symbol)


@router.delete("/hand/drawings/{drawing_id}")
def remove_drawing(drawing_id: str, request: Request) -> dict[str, str]:
    try:
        services(request).board.remove(drawing_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That drawing is already gone") from exc
    return {"removed": drawing_id}


# -- the coach -----------------------------------------------------------------------------------


@router.get("/hand/coach")
def coach(request: Request) -> dict[str, Any]:
    svc = services(request)
    choice = svc.choose_provider()
    return {
        "name": svc.assistant(),
        "has_ai": choice is not None,
        "messages": [dump(m) for m in svc.coach.messages()],
    }


class CoachAsk(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    symbol: str
    timeframe: str = "1D"
    draft: Ticket | None = None
    spoken: bool = False


@router.post("/hand/coach", status_code=202)
def ask_coach(body: CoachAsk, request: Request) -> dict[str, Any]:
    """Ask the coach. It can talk, draw, and suggest numbers for the ticket. It cannot trade."""
    svc = services(request)
    with _plain_errors():
        symbol = normalize_symbol(body.symbol)
        if not svc.hand.started:
            raise NoAccountError("Start a practice account first")
    if not body.text.strip():
        raise HTTPException(status_code=400, detail="Ask something first")
    frame = body.timeframe if body.timeframe in TIMEFRAME_STEPS else "1D"
    draft = body.draft if body.draft and body.draft.symbol == symbol else None
    reply = svc.coach.ask(
        body.text.strip(), lambda: svc.scene(symbol, frame, draft), spoken=body.spoken
    )
    return dump(reply)


@router.delete("/hand/coach")
def forget_conversation(request: Request) -> dict[str, bool]:
    with _plain_errors():
        services(request).coach.forget()
    return {"cleared": True}


class NameBody(BaseModel):
    name: str = Field(default="", max_length=MAX_NAME * 4)


@router.put("/settings/assistant")
def set_assistant(body: NameBody, request: Request) -> dict[str, str]:
    """Name the assistant. An empty name goes back to following the model."""
    svc = services(request)
    svc.preferences.update(assistant_name=clean_name(body.name))
    return {"name": svc.assistant(), "chosen": svc.preferences.current.assistant_name}
