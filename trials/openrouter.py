"""The models reached through OpenRouter, and the key, which only the user's Keychain holds."""

from __future__ import annotations

import subprocess
import sys

from helix.ai.providers.adapters import OpenAICompatibleProvider, openrouter

KEYCHAIN = "skaith-trial-openrouter"
# Added on 23 December 2026, cheapest first. Checked against OpenRouter's public list that day.
ROUTED = {
    "nemotron-free": "nvidia/nemotron-3-ultra-550b-a55b:free",
    "claude-haiku": "anthropic/claude-haiku-5.5",
    "deepseek-flash": "deepseek/deepseek-v4.1-flash-1214",
    "deepseek-pro": "deepseek/deepseek-v4-pro-0813",
    "claude-sonnet": "anthropic/claude-sonnet-5.6",
    "claude-opus": "anthropic/claude-opus-5.6",
}


def key() -> str:
    """Never print or log what this returns."""
    found = subprocess.run(
        ["security", "find-generic-password", "-s", KEYCHAIN, "-w"], capture_output=True, text=True
    )
    if found.returncode or not found.stdout.strip():
        sys.exit("There is no OpenRouter key yet. See trials/README.md")
    return found.stdout.strip()


def router(timeout_seconds: float) -> OpenAICompatibleProvider:
    provider = openrouter(key())
    provider._timeout = timeout_seconds
    return provider
