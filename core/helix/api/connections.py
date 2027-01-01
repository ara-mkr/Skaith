"""Whether a saved key works, found out by asking the service it belongs to."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import httpx
from pydantic import BaseModel

from helix.config import Settings


class ConnectionResult(BaseModel):
    ok: bool
    message: str


@dataclass(frozen=True)
class _Service:
    label: str
    url: str
    keys: tuple[str, ...]
    headers: Callable[..., dict[str, str]]


def _bearer(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


# Each address only reads: a list of models, the key's own details or the paper account, all free.
# There is no entry for real-money broker keys, because nothing here may touch the live endpoint.
SERVICES: dict[str, _Service] = {
    "openrouter": _Service(
        "OpenRouter", "https://openrouter.ai/api/v1/key", ("openrouter_api_key",), _bearer
    ),
    "anthropic": _Service(
        "Anthropic",
        "https://api.anthropic.com/v1/models",
        ("anthropic_api_key",),
        lambda key: {"x-api-key": key, "anthropic-version": "2023-06-01"},
    ),
    "openai": _Service("OpenAI", "https://api.openai.com/v1/models", ("openai_api_key",), _bearer),
    "gemini": _Service(
        "Google",
        "https://generativelanguage.googleapis.com/v1beta/models",
        ("gemini_api_key",),
        lambda key: {"x-goog-api-key": key},
    ),
    "kimi": _Service("Kimi", "https://api.kimi.ai/coding/v1/models", ("kimi_api_key",), _bearer),
    "meta": _Service("Meta", "https://api.meta.ai/v1/models", ("meta_api_key",), _bearer),
    "xai": _Service("xAI", "https://api.x.ai/v1/models", ("xai_api_key",), _bearer),
    "alpaca": _Service(
        "Alpaca",
        "https://paper-api.alpaca.markets/v2/account",
        ("alpaca_api_key", "alpaca_secret_key"),
        lambda key, secret: {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret},
    ),
}


def check_connection(
    name: str, settings: Settings, *, client: httpx.Client | None = None
) -> ConnectionResult:
    """Ask the service once. Raises KeyError for a service that cannot be tested."""
    service = SERVICES[name]
    values = [getattr(settings, k).get_secret_value().strip() for k in service.keys]
    if not all(values):
        return ConnectionResult(ok=False, message="No key is saved.")
    http = client or httpx.Client(timeout=10.0)
    try:
        code = http.get(service.url, headers=service.headers(*values)).status_code
    except httpx.TimeoutException:
        return ConnectionResult(ok=False, message=f"{service.label} did not answer in time.")
    except (httpx.HTTPError, UnicodeEncodeError, ValueError):
        # Never quote the error: it can hold the request, and with it the key.
        return ConnectionResult(
            ok=False, message=f"Could not reach {service.label}. Check that you are online."
        )
    finally:
        if client is None:
            http.close()
    if code == 200:
        return ConnectionResult(ok=True, message=f"{service.label} accepted the key.")
    if code in {400, 401, 403}:
        return ConnectionResult(ok=False, message=f"{service.label} refused the key.")
    if code == 429:
        return ConnectionResult(
            ok=False, message=f"{service.label} is limiting requests or is out of credit."
        )
    return ConnectionResult(ok=False, message=f"{service.label} answered with an error ({code}).")
