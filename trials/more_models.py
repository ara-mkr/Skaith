"""Models added on 23 December 2026: free ones, and those the user's own plans cover.

Names were checked that day against OpenRouter's public list and the two plans. The OpenRouter key
stays in the user's Keychain.
"""

from __future__ import annotations

import subprocess
import sys

from helix.ai.providers.adapters import OpenAICompatibleProvider, openrouter

KEYCHAIN = "skaith-trial-openrouter"
CHATGPT = {"chatgpt-sol": "gpt-6.2-sol", "chatgpt-terra": "gpt-6.1-terra"}
CLAUDE = {
    "claude-haiku": "claude-haiku-5-5",
    "claude-sonnet": "claude-sonnet-5-6",
    "claude-opus": "claude-opus-5-6",
}  # Fable 5.2 only answers for paid usage credits, so it is not tested
FREE = {
    "nemotron-ultra": "nvidia/nemotron-3-ultra-550b-a55b:free",
    "nemotron-super": "nvidia/nemotron-3.5-super-vl:free",
    "glm": "z-ai/glm-5.3:free",
}
assert all(m.endswith(":free") for m in FREE.values())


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
