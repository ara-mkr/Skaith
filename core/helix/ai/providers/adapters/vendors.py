"""Vendors whose own service speaks the OpenAI format. Addresses checked on 31 December 2026."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from helix.ai.providers.adapters.compatible import OpenAICompatibleProvider


@dataclass(frozen=True)
class Vendor:
    label: str
    url: str
    model: str


VENDORS: dict[str, Vendor] = {
    # A Kimi membership comes with a key that Moonshot allows in other tools. Members in China
    # have another address, which KIMI_BASE_URL sets.
    "kimi": Vendor("Kimi", "https://api.kimi.ai/coding/v1", "k3.2-flash"),
    "meta": Vendor("Meta Muse", "https://api.meta.ai/v1", "muse-spark-1.3"),
    "xai": Vendor("Grok", "https://api.x.ai/v1", "grok-4.6"),
}


def vendor(
    name: str, api_key: str, url: str = "", *, client: httpx.Client | None = None
) -> OpenAICompatibleProvider:
    v = VENDORS[name]
    return OpenAICompatibleProvider(
        url or v.url, api_key, default_model=v.model, provider_name=name, client=client
    )
