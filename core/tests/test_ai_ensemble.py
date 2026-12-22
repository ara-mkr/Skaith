"""Tests for multi-model Ensemble Router, OpenAI-compatible adapter, and local discovery."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from helix.ai.ensemble_router import EnsembleConfig, ModelSlot, run_ensemble
from helix.ai.local_discovery import detect_cli_subscriptions, discover_local_models
from helix.ai.providers.adapters import OpenAICompatibleProvider
from helix.ai.providers.base import LLMProvider, LLMResponse, Message
from helix.api.main import create_app
from helix.config import Settings


class _StubProvider:
    def __init__(self, name: str, reply: str, latency_ms: float = 20.0) -> None:
        self.provider_name = name
        self.default_model = f"{name}-default"
        self._reply = reply
        self._latency = latency_ms

    def complete(
        self,
        messages: list[Message],
        schema: type[BaseModel] | None = None,
        *,
        model: str | None = None,
    ) -> LLMResponse:
        return LLMResponse(
            provider=self.provider_name,
            model=model or self.default_model,
            text=self._reply,
            input_tokens=15,
            output_tokens=25,
            latency_ms=self._latency,
        )


def test_ensemble_cascade_blend_and_vote() -> None:
    providers: dict[str, LLMProvider] = {
        "fast": _StubProvider("fast", "short"),
        "deep": _StubProvider("deep", "Detailed risk-adjusted momentum hypothesis with DSR check."),
        "alt": _StubProvider(
            "alt", "Detailed momentum hypothesis with volatility targeting check."
        ),
    }
    resolver = providers.get

    # 1) Cascade escalates when primary reply is too short.
    casc = run_ensemble(
        "Propose momentum test",
        EnsembleConfig(
            strategy="cascade",
            primary=ModelSlot(provider="fast", model="m1"),
            secondary=ModelSlot(provider="deep", model="m2"),
            min_cascade_chars=40,
        ),
        resolver,
    )
    assert casc.escalated is True
    assert casc.mode == "live_llm"
    assert len(casc.steps) == 2
    assert "Detailed" in casc.final_reply

    # 2) Blend runs drafter -> red-team critic.
    blend = run_ensemble(
        "Review strategy",
        EnsembleConfig(
            strategy="blend",
            primary=ModelSlot(provider="deep", model="m1"),
            secondary=ModelSlot(provider="alt", model="m2"),
        ),
        resolver,
    )
    assert blend.mode == "live_llm"
    assert blend.steps[0].role == "analyst"
    assert blend.steps[1].role == "red_team_critic"
    assert blend.total_input_tokens == 30

    # 3) Vote computes agreement score across parallel responses.
    vote = run_ensemble(
        "Compare ideas",
        EnsembleConfig(
            strategy="vote",
            primary=ModelSlot(provider="deep", model="m1"),
            secondary=ModelSlot(provider="alt", model="m2"),
        ),
        resolver,
    )
    assert vote.agreement_score is not None and 0.0 < vote.agreement_score <= 1.0
    assert "[deep:m1]" in vote.final_reply and "[alt:m2]" in vote.final_reply

    # 4) Offline fallback when no providers resolve.
    off = run_ensemble(
        "How should I size with Kelly?",
        EnsembleConfig(strategy="blend"),
        lambda _name: None,
    )
    assert off.mode == "offline_playbook" and "Kelly" in off.final_reply


def test_openai_compat_and_local_discovery() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "/api/tags" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "name": "qwen3.5:4b",
                            "size": 3_400_000_000,
                            "details": {
                                "parameter_size": "4.7B",
                                "quantization_level": "Q4_K_M",
                                "family": "qwen35",
                            },
                        }
                    ]
                },
            )
        if "/models" in str(request.url):
            return httpx.Response(200, json={"data": [{"id": "deepseek-r1-local"}]})
        if "/chat/completions" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": "hello from compat"}}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5},
                },
            )
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        disc = discover_local_models(
            "http://localhost:11434", "http://localhost:1234/v1", client=client
        )
        names = [m["name"] for m in disc["models"]]
        assert "qwen3.5:4b" in names and "deepseek-r1-local" in names
        prov = OpenAICompatibleProvider(
            "http://localhost:1234/v1", default_model="deepseek-r1-local", client=client
        )
        resp = prov.complete([Message(role="user", content="ping")])
        assert resp.text == "hello from compat" and resp.input_tokens == 10

    subs = detect_cli_subscriptions()
    assert len(subs) == 4
    assert {s["id"] for s in subs} == {"claude_cli", "codex_cli", "gemini_cli", "ollama"}


def test_ensemble_rest_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HELIX_ENABLE_LIVE_OLLAMA", "0")
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        helix_data_dir=tmp_path,
        database_url="sqlite:///:memory:",
    )
    client = TestClient(create_app(settings))
    get_cfg = client.get("/api/v1/ai/ensemble").json()
    assert len(get_cfg["strategies"]) == 4

    upd = client.put(
        "/api/v1/ai/ensemble",
        json={
            "strategy": "cascade",
            "primary": {"provider": "ollama", "model": "qwen3.5:2b"},
            "secondary": {"provider": "anthropic", "model": "claude-sonnet-5-5"},
        },
    )
    assert upd.status_code == 200 and upd.json()["config"]["strategy"] == "cascade"

    run = client.post("/api/v1/ai/ensemble/run", json={"question": "explain DSR overfitting"})
    assert run.status_code == 200
    assert run.json()["mode"] == "offline_playbook"
    assert client.get("/api/v1/ai/subscriptions").status_code == 200
