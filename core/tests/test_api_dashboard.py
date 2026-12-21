"""Tests for Phase 8 dashboard API endpoints, auth, encrypted secrets, and WebSocket."""

from __future__ import annotations

from pathlib import Path

import pyotp
import pytest
from fastapi.testclient import TestClient

from helix.api.auth import (
    create_session_token,
    hash_password,
    verify_password,
    verify_session_token,
    verify_totp,
)
from helix.api.main import create_app
from helix.api.secrets_store import EncryptedSettingsStore
from helix.audit import AuditLog
from helix.config import Settings


def test_argon2_totp_and_session_tokens() -> None:
    pw_hash = hash_password("hunter2-strong-pass")
    assert verify_password("hunter2-strong-pass", pw_hash) is True
    assert verify_password("wrong", pw_hash) is False

    secret = pyotp.random_base32()
    assert verify_totp(secret, pyotp.TOTP(secret).now()) is True
    assert verify_totp(secret, "000000") is False

    token = create_session_token("admin", "super-secret-signing-key-32-chars")
    assert verify_session_token(token, "super-secret-signing-key-32-chars") == "admin"
    assert verify_session_token(token, "wrong-key") is None


def test_encrypted_settings_store_never_exposes_plaintext(tmp_path: Path) -> None:
    store = EncryptedSettingsStore(tmp_path, "test-master-key-1234567890")
    store.set_secret("ANTHROPIC_API_KEY", "sk-dummy-unit-test-only")
    raw_disk = store.path.read_text(encoding="utf-8")
    assert "sk-dummy-unit-test-only" not in raw_disk
    assert store.configured_flags(["ANTHROPIC_API_KEY", "OPENAI_API_KEY"]) == {
        "ANTHROPIC_API_KEY": True,
        "OPENAI_API_KEY": False,
    }


def test_dashboard_rest_and_websocket_endpoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HELIX_ENABLE_FREE_FEEDS", "false")
    pw_hash = hash_password("correct-horse-battery-staple")
    monkeypatch.setenv("HELIX_AUTH_PASSWORD_HASH", pw_hash)
    AuditLog(tmp_path).append(
        category="llm",
        action="news_analyst",
        payload={"provider": "openai", "cost_usd": 0.012, "status": "ok"},
    )
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        helix_data_dir=tmp_path,
        helix_secret_key="0" * 32,  # type: ignore[arg-type]
        database_url="sqlite:///:memory:",
    )
    client = TestClient(create_app(settings))

    assert client.get("/api/v1/overview").status_code == 200
    bars_res = client.get("/api/v1/bars?symbol=SPY&count=50&timeframe=15m").json()
    assert bars_res["count"] == 50 and bars_res["timeframe"] == "15m"
    wl_res = client.get("/api/v1/watchlist").json()
    assert len(wl_res["items"]) == 12 and wl_res["demo"] is True

    run = client.post(
        "/api/v1/backtests/run",
        json={"strategy_id": "ts_momentum", "symbol": "SPY", "bars": 280},
    )
    assert run.status_code == 200
    run_body = run.json()
    assert "metrics" in run_body
    assert "benchmark_curve" in run_body
    assert "drawdown_curve" in run_body
    assert "monthly_returns" in run_body
    assert "trades" in run_body
    assert len(client.get("/api/v1/backtests").json()["runs"]) == 1

    assert len(client.get("/api/v1/strategies").json()["strategies"]) == 8
    toggled = client.patch("/api/v1/strategies/pairs_stat_arb", json={"enabled": True})
    assert toggled.status_code == 200 and toggled.json()["enabled"] is True

    assert len(client.get("/api/v1/ai/outputs").json()["outputs"]) == 1
    assert client.get("/api/v1/ai/spend").json()["spend_by_provider"]["openai"] == pytest.approx(
        0.012
    )
    assert client.post("/api/v1/ai/chat", json={"question": "test"}).status_code == 200
    assert len(client.get("/api/v1/audit").json()["events"]) == 1

    # Encrypted secret update never echoes value back.
    upd = client.put("/api/v1/settings/keys", json={"key": "OPENAI_API_KEY", "value": "dummy-val"})
    assert upd.status_code == 200 and "dummy-val" not in upd.text
    settings_body = client.get("/api/v1/settings").json()
    assert settings_body["encrypted_keys"]["OPENAI_API_KEY"] is True
    assert "dummy-val" not in str(settings_body)

    # Role switch
    assert (
        client.put(
            "/api/v1/settings/roles", json={"role": "news_analyst", "provider": "anthropic"}
        ).status_code
        == 200
    )

    # Loosening risk limits requires confirm_loosen=True.
    current_limits = settings_body["risk_limits"]
    looser = {**current_limits, "max_daily_loss_pct": 0.05}
    assert (
        client.put(
            "/api/v1/settings/risk", json={"limits": looser, "confirm_loosen": False}
        ).status_code
        == 400
    )
    assert (
        client.put(
            "/api/v1/settings/risk", json={"limits": looser, "confirm_loosen": True}
        ).status_code
        == 200
    )

    # Live gate stays paper by default.
    gate = client.post(
        "/api/v1/promotion/live-check",
        json={"promotion_passed": True, "confirmation_text": "I UNDERSTAND THIS USES REAL MONEY"},
    ).json()
    assert gate["allowed"] is False and gate["effective_mode"] == "paper"

    # Auth login succeeds with right password, rejects wrong password.
    assert client.post("/api/v1/auth/login", json={"password": "bad"}).status_code == 401
    assert (
        client.post(
            "/api/v1/auth/login", json={"password": "correct-horse-battery-staple"}
        ).status_code
        == 200
    )

    # WebSocket live hub echoes status and pong.
    with client.websocket_connect("/ws/live") as ws:
        hello = ws.receive_json()
        assert hello["type"] == "status" and hello["mode"] == "paper"
        ws.send_text("ping")
        assert ws.receive_json()["type"] == "pong"


def test_cors_allows_loopback_127_0_0_1(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        helix_data_dir=tmp_path,
        database_url="sqlite:///:memory:",
    )
    client = TestClient(create_app(settings))
    resp = client.options(
        "/health",
        headers={
            "Origin": "http://127.0.0.1:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://127.0.0.1:3000"
