from __future__ import annotations

import time

import httpx
from pydantic import BaseModel

from helix.ai.providers.adapters.common import LLMRefusedError, schema_instruction, split_system
from helix.ai.providers.base import LLMResponse, Message

DEFAULT_ANTHROPIC_MODEL = "claude-opus-5-6"


class AnthropicProvider:
    provider_name = "anthropic"

    def __init__(
        self,
        api_key: str,
        *,
        default_model: str = DEFAULT_ANTHROPIC_MODEL,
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
        payload = {
            "model": chosen,
            # Thinking counts towards this limit; a small cap would cut answers off mid-sentence.
            "max_tokens": 16_000,
            "system": system_prompt.strip(),
            "messages": chat,
        }
        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        t0 = time.perf_counter()
        owns = self._client is None
        client = self._client or httpx.Client(timeout=self._timeout)
        try:
            resp = client.post(
                "https://api.anthropic.com/v1/messages", headers=headers, json=payload
            )
            resp.raise_for_status()
            data = resp.json()
        finally:
            if owns:
                client.close()
        latency = (time.perf_counter() - t0) * 1000.0
        blocks = data.get("content") or []
        text = "".join(
            str(b.get("text", ""))
            for b in blocks
            if isinstance(b, dict) and b.get("type") == "text"
        )
        if data.get("stop_reason") == "refusal":
            raise LLMRefusedError("The model declined to answer this request")
        usage = data.get("usage") or {}
        return LLMResponse(
            provider=self.provider_name,
            model=chosen,
            text=text,
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
            latency_ms=latency,
        )
