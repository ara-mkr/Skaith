from __future__ import annotations

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from helix.api.broker_login import CALLBACK_PATH, TOKEN_KEYS, Account, LoginError
from helix.api.routes.common import router, services
from helix.api.routes.passcode import require_passcode
from helix.execution.live_gate import LiveTradingLockedError
from helix.spaces.venue import VenueError

_PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>Skaith</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;margin:15vh auto;max-width:26rem;padding:0 1.5rem;
background:#0d0f0e;color:#e8ebe9}}h1{{font-size:20px}}</style><h1>{title}</h1><p>{text}</p></html>"""


def callback_address(request: Request) -> str:
    """Where Alpaca sends the person back to. It has to be entered in the Alpaca app as well."""
    return str(request.base_url).rstrip("/") + CALLBACK_PATH


class LoginBody(BaseModel):
    passcode: str = Field(default="", max_length=200)


@router.post("/broker/{account}/login", tags=["broker"])
def begin_login(account: Account, body: LoginBody, request: Request) -> dict[str, str]:
    """Start a sign-in and return the address of Alpaca's own page."""
    svc = services(request)
    if account == "live":
        require_passcode(svc, body.passcode)
    if not svc.settings.alpaca_login_ready:
        raise HTTPException(status_code=409, detail="Add your Alpaca app ID and secret first")
    client_id = svc.settings.alpaca_oauth_client_id.get_secret_value().strip()
    return {"url": svc.broker_login.begin(account, client_id, callback_address(request))}


@router.get("/broker/callback", response_class=HTMLResponse, tags=["broker"])
def finish_login(request: Request, state: str = "", code: str = "") -> HTMLResponse:
    """Alpaca sends the browser here. Nothing from the address is ever put on the page."""

    def page(title: str, text: str, status: int = 200) -> HTMLResponse:
        return HTMLResponse(_PAGE.format(title=title, text=text), status_code=status)

    svc = services(request)
    if not code:
        return page("Not connected", "Alpaca did not give permission. Nothing was changed.", 400)
    cfg = svc.settings
    try:
        account, token = svc.broker_login.finish(
            state,
            code,
            cfg.alpaca_oauth_client_id.get_secret_value().strip(),
            cfg.alpaca_oauth_client_secret.get_secret_value().strip(),
        )
    except LoginError as exc:
        return page("Not connected", str(exc), 400)
    svc.save_key(TOKEN_KEYS[account], token)
    svc.audit.append(category="risk", action="broker_connected", payload={"account": account})
    which = "real-money" if account == "live" else "paper"
    return page(
        f"Your Alpaca {which} account is connected", "You can close this page and return to Skaith."
    )


class BrokerView(BaseModel):
    """`equity` is empty when the account could not be read. `message` then says why."""

    connected: bool
    equity: float | None = None
    cash: float | None = None
    blocked: bool = False
    message: str = ""


@router.get("/broker/{account}/account", response_model=BrokerView, tags=["broker"])
def broker_account(account: Account, request: Request) -> BrokerView:
    """What is in the connected account. Reading it goes through the same lock as trading."""
    svc = services(request)
    live = account == "live"
    if not (svc.settings.alpaca_live_enabled if live else svc.settings.alpaca_broker_enabled):
        return BrokerView(connected=False)
    try:
        found = svc.venue("broker_live" if live else "broker_paper").account()
    except (VenueError, ValueError, LiveTradingLockedError) as exc:
        return BrokerView(connected=True, message=str(exc))
    return BrokerView(connected=True, equity=found.equity, cash=found.cash, blocked=found.blocked)
