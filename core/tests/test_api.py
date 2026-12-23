"""Tests for the FastAPI health and metadata endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from helix import __version__
from helix.api.main import check_database, create_app
from helix.config import Settings


def test_health_endpoint_ok_with_sqlite_and_no_secret_leak(tmp_path: Path) -> None:
    """GET /health returns ok, mode, db status, and non-secret feature flags."""
    db_file = tmp_path / "nested" / "helix.db"
    dummy_key = "not-a-real-secret-value-1234567890abcdef"
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url=f"sqlite:///{db_file}",
        helix_secret_key=dummy_key,  # type: ignore[arg-type]
        openai_api_key="dummy-openai",  # type: ignore[arg-type]
    )
    client = TestClient(create_app(settings))

    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == __version__
    assert body["mode"] == "paper"
    assert body["database"] == {"dialect": "sqlite", "status": "ok"}
    assert body["features"]["openai"] is True
    assert body["features"]["anthropic"] is False
    assert body["features"]["secret_key_configured"] is True
    assert dummy_key not in response.text
    assert "dummy-openai" not in response.text


def test_root_endpoint() -> None:
    """GET / exposes API metadata and links to /docs and /health."""
    settings = Settings(_env_file=None, database_url="sqlite:///:memory:")  # type: ignore[call-arg]
    client = TestClient(create_app(settings))

    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {
        "service": "helix-quant-api",
        "version": __version__,
        "mode": "paper",
        "docs": "/docs",
        "health": "/health",
    }


def test_check_database_handles_bad_urls_gracefully(tmp_path: Path) -> None:
    """Malformed or unreachable database URLs return unavailable without leaking secrets."""
    assert check_database("not-a-valid-url").status == "unavailable"
    blocked = tmp_path / "a-file"
    blocked.touch()
    unwritable = check_database(f"sqlite:///{blocked.as_posix()}/impossible/helix.db")
    assert unwritable.dialect == "sqlite"
    assert unwritable.status == "unavailable"
