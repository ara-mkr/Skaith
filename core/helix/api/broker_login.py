"""Signing in at Alpaca (OAuth): the person approves on Alpaca's own page and we keep a token.

The app never sees the broker password. A token only replaces typed keys. It opens no lock: a
real-money order still has to pass everything in `helix.spaces.live`.
"""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable
from typing import Literal
from urllib.parse import urlencode

import httpx

Account = Literal["paper", "live"]
AUTHORIZE_URL = "https://app.alpaca.markets/oauth/authorize"
TOKEN_URL = "https://api.alpaca.markets/oauth/token"  # noqa: S105 - an address, not a secret
CALLBACK_PATH = "/api/v1/broker/callback"
TOKEN_KEYS: dict[Account, str] = {
    "paper": "ALPACA_OAUTH_TOKEN",
    "live": "ALPACA_LIVE_OAUTH_TOKEN",
}
VALID_SECONDS = 600.0


class LoginError(RuntimeError):
    """The sign-in did not work. The message is safe to show."""


def _http() -> httpx.Client:
    return httpx.Client(timeout=15.0)


class BrokerLogin:
    """Sign-ins under way. Each works once, within ten minutes, for one account."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._pending: dict[str, tuple[Account, str, float]] = {}

    def begin(self, account: Account, client_id: str, redirect_uri: str) -> str:
        """The address of Alpaca's page that asks for permission to trade in one account."""
        state = secrets.token_urlsafe(32)
        now = self._clock()
        with self._lock:
            self._pending = {k: v for k, v in self._pending.items() if v[2] > now}
            self._pending[state] = (account, redirect_uri, now + VALID_SECONDS)
        query = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "scope": "trading",
            "env": account,
        }
        return f"{AUTHORIZE_URL}?{urlencode(query)}"

    def finish(
        self,
        state: str,
        code: str,
        client_id: str,
        client_secret: str,
        *,
        client: httpx.Client | None = None,
    ) -> tuple[Account, str]:
        """Swap the one-time code for a token. Returns the account it is for, and the token."""
        with self._lock:
            found = self._pending.pop(state, None)
        if found is None or found[2] <= self._clock():
            raise LoginError("This sign-in has expired. Start it again in Skaith.")
        account, redirect_uri, _ = found
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
        }
        # Errors are never quoted or chained: they can hold the request, and with it the secret.
        try:
            with client or _http() as http:
                answer = http.post(TOKEN_URL, data=form)
        except httpx.HTTPError:
            raise LoginError("Could not reach Alpaca. Check that you are online.") from None
        if answer.status_code != 200:
            raise LoginError("Alpaca refused the sign-in. Check the app ID and secret in Settings.")
        try:
            token = answer.json()["access_token"]
        except (ValueError, KeyError, TypeError):
            token = None
        if not isinstance(token, str) or not token:
            raise LoginError("Alpaca gave an answer that Skaith could not read.")
        return account, token
