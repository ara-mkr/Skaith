"""Thin REST adapters for Anthropic, OpenAI, Google Gemini, and Ollama.

Uses `httpx` directly (no heavy SDK lock-in) so every adapter supports strict typing,
exact token/latency accounting, and zero-network `httpx.MockTransport` unit tests.
Untrusted-text analysts never pass tool definitions to any provider.
"""

from __future__ import annotations

import json
import time

import httpx
from pydantic import BaseModel

from helix.ai.providers.base import LLMResponse, Message

DEFAULT_ANTHROPIC_MODEL = "claude-opus-5-6"
DEFAULT_OPENAI_MODEL = "gpt-6.2-sol"
DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen"
DEFAULT_OLLAMA_MODEL = "llama3.2"


class LLMRefusedError(RuntimeError):
    """The provider answered, but declined the request for policy reasons."""


def schema_instruction(schema: type[BaseModel] | None) -> str:
    if schema is None:
        return ""
    return (
        "\n\nRespond ONLY with a valid JSON object matching this JSON Schema "
        "(no markdown fences, no commentary):\n" + json.dumps(schema.model_json_schema())
    )


def split_system(messages: list[Message]) -> tuple[str, list[dict[str, str]]]:
    system_parts: list[str] = []
    chat: list[dict[str, str]] = []
    for msg in messages:
        if msg.role == "system":
            system_parts.append(msg.content)
        else:
            chat.append({"role": msg.role, "content": msg.content})
    return "\n\n".join(system_parts), chat


class AnthropicProvider:
    """Anthropic Messages API adapter."""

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


class OpenAIProvider:
    """OpenAI Chat Completions API adapter."""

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


class GeminiProvider:
    """Google Gemini generateContent API adapter."""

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
        headers = {"Content-Type": "application/json"}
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
    """Text models OpenRouter offers right now. Needs no key."""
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
        and ":" not in str(m["id"])
    ]
