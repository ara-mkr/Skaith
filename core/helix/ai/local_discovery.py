"""Read-only discovery for installed local models (Ollama/LM Studio) and official AI CLIs.

Security & ToS invariants:
- Never reads browser cookies, session files, keychains, or CLI credential stores.
- Only probes loopback model listings (`/api/tags`, `/v1/models`) and binary presence
  via `shutil.which`.
"""

from __future__ import annotations

import shutil
from typing import Any

import httpx


def discover_local_models(
    ollama_base_url: str = "http://localhost:11434",
    compat_base_url: str = "",
    *,
    client: httpx.Client | None = None,
    timeout_seconds: float = 1.5,
) -> dict[str, Any]:
    """Probe Ollama (and optional OpenAI-compatible local server) for installed models."""
    models: list[dict[str, Any]] = []
    sources: list[dict[str, Any]] = []
    owns = client is None
    http = client or httpx.Client(timeout=timeout_seconds)
    try:
        # 1) Ollama /api/tags
        ollama_ok = False
        try:
            resp = http.get(f"{ollama_base_url.rstrip('/')}/api/tags")
            resp.raise_for_status()
            data = resp.json()
            ollama_ok = True
            for raw in data.get("models") or []:
                if not isinstance(raw, dict) or not raw.get("name"):
                    continue
                details = raw.get("details") or {}
                size_bytes = int(raw.get("size") or 0)
                models.append(
                    {
                        "provider": "ollama",
                        "name": str(raw["name"]),
                        "parameter_size": str(details.get("parameter_size") or ""),
                        "quantization": str(details.get("quantization_level") or ""),
                        "family": str(details.get("family") or ""),
                        "size_gb": round(size_bytes / (1024**3), 2) if size_bytes else 0.0,
                        "free_local": True,
                    }
                )
        except (httpx.HTTPError, ValueError, TypeError):
            ollama_ok = False
        sources.append(
            {
                "id": "ollama",
                "base_url": ollama_base_url,
                "online": ollama_ok,
                "install_hint": "ollama pull qwen3.5:9b",
            }
        )

        # 2) Optional OpenAI-compatible server (LM Studio / vLLM / llama.cpp)
        if compat_base_url.strip():
            compat_ok = False
            try:
                resp = http.get(f"{compat_base_url.rstrip('/')}/models")
                resp.raise_for_status()
                data = resp.json()
                compat_ok = True
                for raw in data.get("data") or []:
                    if isinstance(raw, dict) and raw.get("id"):
                        models.append(
                            {
                                "provider": "openai_compat",
                                "name": str(raw["id"]),
                                "parameter_size": "",
                                "quantization": "",
                                "family": "openai_compat",
                                "size_gb": 0.0,
                                "free_local": True,
                            }
                        )
            except (httpx.HTTPError, ValueError, TypeError):
                compat_ok = False
            sources.append(
                {
                    "id": "openai_compat",
                    "base_url": compat_base_url,
                    "online": compat_ok,
                    "install_hint": "Start LM Studio / vLLM / llama.cpp server",
                }
            )
    finally:
        if owns:
            http.close()

    return {"models": models, "sources": sources}


def detect_cli_subscriptions() -> list[dict[str, Any]]:
    """Detect installed official AI CLIs without inspecting any credential or session files."""
    specs = [
        (
            "claude_cli",
            "Claude Code / Pro / Max",
            "claude",
            "Official local CLI uses your Anthropic subscription interactively. "
            "For 24/7 headless VPS automation, configure ANTHROPIC_API_KEY.",
            "https://docs.anthropic.com/",
        ),
        (
            "codex_cli",
            "OpenAI Codex / ChatGPT Plus / Pro",
            "codex",
            "Official local CLI uses your OpenAI/ChatGPT subscription interactively. "
            "For 24/7 headless VPS automation, configure OPENAI_API_KEY.",
            "https://platform.openai.com/",
        ),
        (
            "gemini_cli",
            "Google Gemini CLI",
            "gemini",
            "Official local CLI uses your Google account interactively. "
            "For 24/7 headless VPS automation, configure GEMINI_API_KEY.",
            "https://ai.google.dev/",
        ),
        (
            "ollama",
            "Ollama (100% Free Local Models)",
            "ollama",
            "Runs open-weight models locally on your machine with zero API cost, "
            "zero keys, and full privacy. Directly callable by the Multi-Model Router.",
            "https://ollama.com/",
        ),
    ]
    out: list[dict[str, Any]] = []
    for item_id, label, binary, note, docs_url in specs:
        found = shutil.which(binary)
        out.append(
            {
                "id": item_id,
                "label": label,
                "binary": binary,
                "installed": found is not None,
                "path": found or "",
                "auth_mode": "local_free_api" if item_id == "ollama" else "official_cli_only",
                "direct_http_callable": item_id == "ollama",
                "note": note,
                "docs_url": docs_url,
            }
        )
    return out
