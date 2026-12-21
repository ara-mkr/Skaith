"""Tests for environment configuration loading and safe defaults."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from helix.config import Settings, get_settings


def test_defaults_are_safe_and_optional_features_disable_cleanly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing optional keys should disable features without crashing."""
    for key in [
        "HELIX_MODE",
        "HELIX_SECRET_KEY",
        "ALPACA_API_KEY",
        "ALPACA_SECRET_KEY",
        "ALPACA_PAPER",
        "CCXT_API_KEY",
        "CCXT_SECRET",
        "CCXT_SANDBOX",
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY",
        "GEMINI_API_KEY",
        "FRED_API_KEY",
        "SEC_EDGAR_USER_AGENT",
        "FINNHUB_API_KEY",
        "POLYGON_API_KEY",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
    ]:
        monkeypatch.delenv(key, raising=False)

    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.helix_mode == "paper"
    assert settings.alpaca_paper is True
    assert settings.ccxt_sandbox is True
    assert settings.llm_daily_budget_usd == 5.0
    flags = settings.feature_flags()
    assert flags["alpaca"] is False
    assert flags["ccxt"] is False
    assert flags["anthropic"] is False
    assert flags["openai"] is False
    assert flags["gemini"] is False
    assert flags["ollama"] is True
    assert flags["fred"] is False
    assert flags["sec_edgar"] is False
    assert flags["finnhub"] is False
    assert flags["polygon"] is False
    assert flags["telegram_alerts"] is False
    assert flags["secret_key_configured"] is False


def test_secret_values_are_redacted_and_feature_flags_turn_on() -> None:
    """Configured secrets enable features without leaking into repr or feature_flags."""
    dummy_secret = "unit-test-only-not-a-real-key-0123456789"
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        helix_mode=" paper ",  # type: ignore[arg-type]
        helix_log_level="debug",  # type: ignore[arg-type]
        helix_secret_key=dummy_secret,  # type: ignore[arg-type]
        alpaca_api_key="dummy-alpaca-key",  # type: ignore[arg-type]
        alpaca_secret_key="dummy-alpaca-secret",  # type: ignore[arg-type]
        anthropic_api_key="dummy-anthropic",  # type: ignore[arg-type]
        ccxt_exchange=" KRAKEN ",
        helix_api_cors_origins="http://localhost:3000, https://example.com ",
    )

    assert settings.helix_mode == "paper"
    assert settings.helix_log_level == "DEBUG"
    assert settings.ccxt_exchange == "kraken"
    assert settings.cors_origins == ["http://localhost:3000", "https://example.com"]
    assert settings.secret_key_configured is True
    assert settings.alpaca_enabled is True
    assert settings.anthropic_enabled is True
    assert dummy_secret not in repr(settings)
    assert "dummy-alpaca-secret" not in repr(settings)


def test_blank_exchange_and_invalid_budget_or_mode() -> None:
    """Invalid mode or negative budget raises ValidationError; blank exchange defaults."""
    settings = Settings(_env_file=None, ccxt_exchange="   ")  # type: ignore[call-arg]
    assert settings.ccxt_exchange == "binance"

    with pytest.raises(ValidationError):
        Settings(_env_file=None, helix_mode="yolo")  # type: ignore[call-arg]

    with pytest.raises(ValidationError):
        Settings(_env_file=None, llm_daily_budget_usd=-1.0)  # type: ignore[call-arg]


def test_get_settings_is_cached() -> None:
    """get_settings caches a Settings instance."""
    get_settings.cache_clear()
    first = get_settings()
    second = get_settings()
    assert first is second
