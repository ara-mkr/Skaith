from __future__ import annotations

import httpx

from helix.ai.providers.adapters.compatible import OpenAICompatibleProvider

OPENROUTER_URL = "https://openrouter.ai/api/v1"
DEFAULT_OPENROUTER_MODEL = "openrouter/auto"


def openrouter(api_key: str, *, client: httpx.Client | None = None) -> OpenAICompatibleProvider:
    """One key for models from every large vendor."""
    return OpenAICompatibleProvider(
        OPENROUTER_URL,
        api_key,
        default_model=DEFAULT_OPENROUTER_MODEL,
        provider_name="openrouter",
        client=client,
    )


def openrouter_models(*, client: httpx.Client | None = None) -> list[dict[str, str]]:
    """Text models OpenRouter offers right now, free ones included. Needs no key.

    Other variants, such as `:batch`, are the same model served another way, or cannot chat.
    """
    http = client or httpx.Client(timeout=15.0)
    try:
        resp = http.get(f"{OPENROUTER_URL}/models")
        resp.raise_for_status()
        rows = resp.json()["data"]
    finally:
        if client is None:
            http.close()
    return [
        {"id": str(m["id"]), "name": str(m.get("name") or m["id"])}
        for m in rows
        if "text" in ((m.get("architecture") or {}).get("output_modalities") or ["text"])
        and (":" not in str(m["id"]) or str(m["id"]).endswith(":free"))
    ]
