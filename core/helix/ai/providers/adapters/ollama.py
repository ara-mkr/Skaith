from __future__ import annotations

import time

import httpx
from pydantic import BaseModel

from helix.ai.providers.adapters.common import schema_instruction
from helix.ai.providers.base import LLMResponse, Message

DEFAULT_OLLAMA_MODEL = "llama3.2"


class OllamaProvider:
    """Self-hosted Ollama /api/chat adapter (free, no API key required)."""

    provider_name = "ollama"

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        *,
        default_model: str = DEFAULT_OLLAMA_MODEL,
        client: httpx.Client | None = None,
        timeout_seconds: float = 300.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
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
        payload: dict[str, object] = {
            "model": chosen,
            "messages": wire_msgs,
            "stream": False,
            # The default context window is small and Ollama truncates silently past it.
            "options": {"num_ctx": 16_384},
        }
        if schema is not None:
            payload["format"] = schema.model_json_schema()
            payload["think"] = False
            # Steady formatting, and a ceiling so a confused small model cannot ramble for minutes.
            payload["options"] = {"num_ctx": 16_384, "temperature": 0.2, "num_predict": 3_000}
        t0 = time.perf_counter()
        owns = self._client is None
        client = self._client or httpx.Client(timeout=self._timeout)
        try:
            resp = client.post(f"{self._base_url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
        finally:
            if owns:
                client.close()
        latency = (time.perf_counter() - t0) * 1000.0
        text = str((data.get("message") or {}).get("content", ""))
        return LLMResponse(
            provider=self.provider_name,
            model=chosen,
            text=text,
            input_tokens=int(data.get("prompt_eval_count", 0)),
            output_tokens=int(data.get("eval_count", 0)),
            latency_ms=latency,
        )
