"""Shared LLM provider interface and response types."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True, slots=True)
class Message:
    """Single chat message sent to an LLM provider."""

    role: Role
    content: str


@dataclass(frozen=True, slots=True)
class LLMResponse:
    """Structured response metadata returned by any provider adapter."""

    provider: str
    model: str
    text: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    cost_usd: float | None = None  # what the provider says it charged, when it says


class LLMProvider(Protocol):
    """Thin provider interface implemented by Anthropic, OpenAI, Gemini, and Ollama."""

    provider_name: str
    default_model: str

    def complete(
        self,
        messages: list[Message],
        schema: type[BaseModel] | None = None,
        *,
        model: str | None = None,
    ) -> LLMResponse: ...
