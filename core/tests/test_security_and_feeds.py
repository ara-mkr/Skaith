"""Tests for API security firewall, rate limiting, free public feeds, playbook, and funding."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from helix.ai.quant_playbook import (
    QUANT_PLAYBOOK,
    build_quant_system_prompt,
    offline_playbook_response,
)
from helix.api.auth import create_session_token
from helix.api.main import create_app
from helix.api.security import SecurityFirewallMiddleware
from helix.config import Settings
from helix.data.sources.free_market import (
    clear_free_feed_cache,
    fetch_free_bars,
    fetch_free_macro,
)
from helix.spaces import CreateSpaceRequest, SpaceManager


def test_security_headers_and_body_size_cap(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        helix_data_dir=tmp_path,
        database_url="sqlite:///:memory:",
    )
    client = TestClient(create_app(settings))
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["referrer-policy"] == "no-referrer"
    assert "camera=()" in resp.headers["permissions-policy"]

    # Oversized payload rejected with 413.
    big = client.post(
        "/api/v1/ai/chat",
        content="x" * (2 * 1024 * 1024 + 50),
        headers={"Content-Type": "application/json"},
    )
    assert big.status_code == 413


def test_firewall_ip_allowlist_rate_limit_and_auth_guard(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        helix_data_dir=tmp_path,
        helix_secret_key="a" * 32,  # type: ignore[arg-type]
        database_url="sqlite:///:memory:",
    )
    app = FastAPI()
    app.add_middleware(
        SecurityFirewallMiddleware,
        settings=settings,
        allowed_ips_raw="10.0.0.0/8",
        require_auth=True,
        rate_limit_per_min=3,
        trusted_proxies_raw="127.0.0.1/32",
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/v1/secret")
    def secret() -> dict[str, str]:
        return {"ok": "yes"}

    client = TestClient(app, client=("127.0.0.1", 5000))
    # Health remains reachable even outside IP allowlist.
    assert client.get("/health", headers={"X-Forwarded-For": "203.0.113.9"}).status_code == 200
    # Untrusted IP blocked with 403.
    assert (
        client.get("/api/v1/secret", headers={"X-Forwarded-For": "203.0.113.9"}).status_code == 403
    )
    # Trusted IP without token gets 401.
    assert client.get("/api/v1/secret", headers={"X-Forwarded-For": "10.1.2.3"}).status_code == 401
    # Trusted IP with valid token succeeds until rate limit trips (429).
    token = create_session_token("admin", "a" * 32)
    auth_hdr = {"X-Forwarded-For": "10.1.2.3", "Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/secret", headers=auth_hdr).status_code == 200
    assert client.get("/api/v1/secret", headers=auth_hdr).status_code == 200
    limited = client.get("/api/v1/secret", headers=auth_hdr)
    assert limited.status_code == 429
    assert "retry-after" in limited.headers


def test_free_market_parsers_with_mock_transport() -> None:
    clear_free_feed_cache()

    def handler(request: httpx.Request) -> httpx.Response:
        if "kraken.com" in str(request.url):
            rows = [
                [
                    1_700_000_000 + i * 86_400,
                    "90000",
                    "91000",
                    "89000",
                    "90500",
                    "90200",
                    "12.5",
                    100,
                ]
                for i in range(12)
            ]
            return httpx.Response(200, json={"error": [], "result": {"XXBTZUSD": rows}})
        if "yahoo.com" in str(request.url):
            ts = [1_700_000_000 + i * 86_400 for i in range(12)]
            vals = [500.0 + i for i in range(12)]
            return httpx.Response(
                200,
                json={
                    "chart": {
                        "result": [
                            {
                                "timestamp": ts,
                                "indicators": {
                                    "quote": [
                                        {
                                            "open": vals,
                                            "high": vals,
                                            "low": vals,
                                            "close": vals,
                                            "volume": [1000] * 12,
                                        }
                                    ]
                                },
                            }
                        ]
                    }
                },
            )
        if "alternative.me" in str(request.url):
            return httpx.Response(
                200,
                json={"data": [{"value": "22", "value_classification": "Fear", "timestamp": "1"}]},
            )
        if "frankfurter" in str(request.url):
            return httpx.Response(200, json={"rates": {"EUR": 0.92, "JPY": 152.1}})
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        btc = fetch_free_bars("BTC/USD", 12, "1D", client=client)
        assert btc is not None and btc[1] == "kraken_public" and len(btc[0]) == 12
        spy = fetch_free_bars("SPY", 12, "1D", client=client)
        assert spy is not None and spy[1] == "yahoo_public" and spy[0][-1]["close"] == 511.0
        macro = fetch_free_macro(client=client)
        assert macro["fear_greed"]["value"] == 22
        assert macro["fx_rates"]["EUR"] == 0.92


def test_playbook_funding_models_and_space_transfer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HELIX_ENABLE_FREE_FEEDS", "false")
    assert len(QUANT_PLAYBOOK) == 6
    prompt = build_quant_system_prompt("research_assistant")
    assert "Never place orders" in prompt
    ans = offline_playbook_response("How should I size with Kelly and avoid drawdown?")
    assert "Kelly" in ans

    # Space capital deposit / withdrawal
    mgr = SpaceManager(tmp_path)
    sp = mgr.create_space(
        CreateSpaceRequest(name="Funded", symbols=["SPY"], starting_capital=500.0)
    )
    topped = mgr.transfer_capital(sp.id, 250.0)
    assert topped.cash == 750.0 and topped.equity == 750.0
    drawn = mgr.transfer_capital(sp.id, -100.0)
    assert drawn.cash == 650.0 and drawn.equity == 650.0
    with pytest.raises(ValueError, match="free cash"):
        mgr.transfer_capital(sp.id, -9999.0)

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        helix_data_dir=tmp_path,
        database_url="sqlite:///:memory:",
    )
    client = TestClient(create_app(settings))
    assert len(client.get("/api/v1/ai/playbook").json()["chapters"]) == 6
    models = client.get("/api/v1/ai/models").json()
    assert len(models["providers"]) == 5
    chat = client.post("/api/v1/ai/chat", json={"question": "explain DSR overfitting"}).json()
    assert chat["mode"] == "offline_playbook" and "DSR" in chat["reply"]
    fund = client.get("/api/v1/funding/status").json()
    assert fund["custody"] == "zero_custody_broker_direct"
    assert fund["live_broker_locked"] is True
    assert json.loads(client.get("/api/v1/market/macro").text)["sources"] == []
