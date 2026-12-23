from __future__ import annotations

import time

import httpx
from pydantic import BaseModel

from helix.ai.providers.adapters.common import schema_instruction
from helix.ai.providers.base import LLMResponse, Message

DEFAULT_OPENAI_MODEL = "gpt-6.2-sol"


class OpenAIProvider:
    provider_name = "openai"

    def __init__(
        self,
        api_key: str,
        *,
        default_model: str = DEFAULT_OPENAI_MODEL,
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
        wire_msgs = [{"role": m.role, "content": m.content} for m in messages]
        if schema is not None:
            wire_msgs.insert(
                0,
                {"role": "system", "content": schema_instruction(schema).strip()},
            )
        payload: dict[str, object] = {"model": chosen, "messages": wire_msgs}
        if schema is not None:
            payload["response_format"] = {"type": "json_object"}
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        t0 = time.perf_counter()
        owns = self._client is None
        client = self._client or httpx.Client(timeout=self._timeout)
        try:
            resp = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        finally:
            if owns:
                client.close()
        latency = (time.perf_counter() - t0) * 1000.0
        choices = data.get("choices") or [{}]
        text = str((choices[0].get("message") or {}).get("content", ""))
        usage = data.get("usage") or {}
        return LLMResponse(
            provider=self.provider_name,
            model=chosen,
            text=text,
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            latency_ms=latency,
        )
