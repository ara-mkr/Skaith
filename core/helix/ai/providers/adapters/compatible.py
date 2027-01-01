from __future__ import annotations

import time

import httpx
from pydantic import BaseModel

from helix import __version__
from helix.ai.providers.adapters.common import schema_instruction
from helix.ai.providers.base import LLMResponse, Message


class OpenAICompatibleProvider:
    """Adapter for any OpenAI-compatible endpoint (LM Studio, vLLM, llama.cpp, OpenRouter)."""

    provider_name = "openai_compat"

    def __init__(
        self,
        base_url: str,
        api_key: str = "",
        *,
        default_model: str = "local-model",
        provider_name: str = "openai_compat",
        client: httpx.Client | None = None,
        timeout_seconds: float = 300.0,
    ) -> None:
        self.provider_name = provider_name
        self._base_url = base_url.rstrip("/")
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
        # Kimi requires a tool to call itself by its real name.
        headers = {"Content-Type": "application/json", "User-Agent": f"Skaith/{__version__}"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        t0 = time.perf_counter()
        owns = self._client is None
        client = self._client or httpx.Client(timeout=self._timeout)
        try:
            resp = client.post(
                f"{self._base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            if problem := data.get("error"):  # some gateways report failures with status 200
                raise ValueError(f"The AI provider reported: {str(problem.get('message'))[:160]}")
        finally:
            if owns:
                client.close()
        latency = (time.perf_counter() - t0) * 1000.0
        choices = data.get("choices") or [{}]
        text = str((choices[0].get("message") or {}).get("content") or "")
        usage = data.get("usage") or {}
        return LLMResponse(
            provider=self.provider_name,
            model=chosen,
            text=text,
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            latency_ms=latency,
            cost_usd=float(usage["cost"]) if usage.get("cost") is not None else None,
        )
