"""Thin REST adapters for Anthropic, OpenAI, Google Gemini, and Ollama."""

from helix.ai.providers.adapters.anthropic import DEFAULT_ANTHROPIC_MODEL, AnthropicProvider
from helix.ai.providers.adapters.common import LLMRefusedError, schema_instruction, split_system
from helix.ai.providers.adapters.compatible import OpenAICompatibleProvider
from helix.ai.providers.adapters.gemini import DEFAULT_GEMINI_MODEL, GeminiProvider
from helix.ai.providers.adapters.ollama import DEFAULT_OLLAMA_MODEL, OllamaProvider
from helix.ai.providers.adapters.openai import DEFAULT_OPENAI_MODEL, OpenAIProvider
from helix.ai.providers.adapters.openrouter import (
    DEFAULT_OPENROUTER_MODEL,
    OPENROUTER_URL,
    openrouter,
    openrouter_models,
)
from helix.ai.providers.adapters.vendors import VENDORS, vendor

__all__ = [
    "DEFAULT_ANTHROPIC_MODEL",
    "DEFAULT_GEMINI_MODEL",
    "DEFAULT_OLLAMA_MODEL",
    "DEFAULT_OPENAI_MODEL",
    "DEFAULT_OPENROUTER_MODEL",
    "OPENROUTER_URL",
    "VENDORS",
    "AnthropicProvider",
    "GeminiProvider",
    "LLMRefusedError",
    "OllamaProvider",
    "OpenAICompatibleProvider",
    "OpenAIProvider",
    "openrouter",
    "openrouter_models",
    "schema_instruction",
    "split_system",
    "vendor",
]
