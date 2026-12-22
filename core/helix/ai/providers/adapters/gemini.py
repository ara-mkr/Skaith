from __future__ import annotations

import time

import httpx
from pydantic import BaseModel

from helix.ai.providers.adapters.common import schema_instruction, split_system
from helix.ai.providers.base import LLMResponse, Message

DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen"


class GeminiProvider:
    provider_name = "gemini"

    def __init__(
        self,
        api_key: str,
        *,
        default_model: str = DEFAULT_GEMINI_MODEL,
        client: httpx.Client | None = None,
        timeout_seconds: float = 180.0,
    ) -> None:
        self._api_key = api_key
        self.default_model = default_model
        self._client = client
        self._timeout = timeout_seconds

    def complete(
        self,
        messages: list[Message],
        schema: type[BaseModel] | None = None,
        *,
        model: str | None = None,
    ) -> LLMResponse:
        chosen = model or self.default_model
        system_prompt, chat = split_system(messages)
        system_prompt += schema_instruction(schema)
        contents = [
            {
                "role": "model" if msg["role"] == "assistant" else "user",
                "parts": [{"text": msg["content"]}],
            }
            for msg in chat
        ]
        payload: dict[str, object] = {"contents": contents}
        if system_prompt.strip():
            payload["system_instruction"] = {"parts": [{"text": system_prompt.strip()}]}
        if schema is not None:
            payload["generationConfig"] = {"responseMimeType": "application/json"}

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{chosen}:generateContent"
        t0 = time.perf_counter()
        owns = self._client is None
        client = self._client or httpx.Client(timeout=self._timeout)
        try:
            # Header, not query string: URLs end up in logs and proxies.
            resp = client.post(url, headers={"x-goog-api-key": self._api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
        finally:
            if owns:
                client.close()
        latency = (time.perf_counter() - t0) * 1000.0
        candidates = data.get("candidates") or [{}]
        parts = (candidates[0].get("content") or {}).get("parts") or []
        text = "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict))
        usage = data.get("usageMetadata") or {}
        return LLMResponse(
            provider=self.provider_name,
            model=chosen,
            text=text,
            input_tokens=int(usage.get("promptTokenCount", 0)),
            output_tokens=int(usage.get("candidatesTokenCount", 0)),
            latency_ms=latency,
        )
