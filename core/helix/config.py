"""Application configuration loaded from environment variables and `.env`.

Missing optional keys cleanly disable the corresponding integration instead of crashing.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

HelixMode = Literal["paper", "live"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


def _is_set(value: SecretStr | str | None) -> bool:
    if value is None:
        return False
    raw = value.get_secret_value() if isinstance(value, SecretStr) else value
    return bool(raw.strip())


class Settings(BaseSettings):
    """Validated settings matching `.env.example`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Core runtime
    helix_mode: HelixMode = "paper"
    helix_secret_key: SecretStr = SecretStr("")
    helix_data_dir: Path = Path("data")
    helix_log_level: LogLevel = "INFO"
    helix_api_cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    helix_worker_heartbeat_seconds: float = Field(default=30.0, gt=0.0)
    database_url: str = "sqlite:///./data/helix.db"

    # Brokers (paper / sandbox by default)
    alpaca_api_key: SecretStr = SecretStr("")
    alpaca_secret_key: SecretStr = SecretStr("")
    alpaca_paper: bool = True
    # Separate keys for real money, so a paper key can never reach the live endpoint.
    alpaca_live_api_key: SecretStr = SecretStr("")
    alpaca_live_secret_key: SecretStr = SecretStr("")

    ccxt_exchange: str = "binance"
    ccxt_api_key: SecretStr = SecretStr("")
    ccxt_secret: SecretStr = SecretStr("")
    ccxt_sandbox: bool = True

    # LLMs (bring your own key; any subset works)
    anthropic_api_key: SecretStr = SecretStr("")
    openai_api_key: SecretStr = SecretStr("")
    gemini_api_key: SecretStr = SecretStr("")
    openrouter_api_key: SecretStr = SecretStr("")
    ollama_base_url: str = "http://localhost:11434"
    llm_daily_budget_usd: float = Field(default=5.0, ge=0.0)

    # Data sources
    fred_api_key: SecretStr = SecretStr("")
    sec_edgar_user_agent: str = ""
    finnhub_api_key: SecretStr = SecretStr("")
    polygon_api_key: SecretStr = SecretStr("")

    # Alerts (optional)
    telegram_bot_token: SecretStr = SecretStr("")
    telegram_chat_id: str = ""

    @field_validator("helix_mode", mode="before")
    @classmethod
    def _normalize_mode(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("helix_log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("ccxt_exchange", mode="before")
    @classmethod
    def _normalize_exchange(cls, value: object) -> object:
        if isinstance(value, str):
            normalized = value.strip().lower()
            return normalized or "binance"
        return value

    @property
    def cors_origins(self) -> list[str]:
        """Return configured CORS origins as a cleaned list."""
        return [
            origin.strip() for origin in self.helix_api_cors_origins.split(",") if origin.strip()
        ]

    @property
    def secret_key_configured(self) -> bool:
        """Whether a non-trivial secret key (>= 32 chars) is configured."""
        return len(self.helix_secret_key.get_secret_value().strip()) >= 32

    @property
    def alpaca_enabled(self) -> bool:
        """Whether Alpaca credentials are configured."""
        return _is_set(self.alpaca_api_key) and _is_set(self.alpaca_secret_key)

    @property
    def alpaca_live_enabled(self) -> bool:
        """Whether real-money Alpaca credentials are configured."""
        return _is_set(self.alpaca_live_api_key) and _is_set(self.alpaca_live_secret_key)

    @property
    def ccxt_enabled(self) -> bool:
        """Whether ccxt exchange credentials are configured."""
        return _is_set(self.ccxt_api_key) and _is_set(self.ccxt_secret)

    @property
    def anthropic_enabled(self) -> bool:
        """Whether Anthropic API access is configured."""
        return _is_set(self.anthropic_api_key)

    @property
    def openai_enabled(self) -> bool:
        """Whether OpenAI API access is configured."""
        return _is_set(self.openai_api_key)

    @property
    def gemini_enabled(self) -> bool:
        """Whether Google Gemini API access is configured."""
        return _is_set(self.gemini_api_key)

    @property
    def openrouter_enabled(self) -> bool:
        """Whether OpenRouter access is configured."""
        return _is_set(self.openrouter_api_key)

    @property
    def ollama_enabled(self) -> bool:
        """Whether an Ollama base URL is configured."""
        return _is_set(self.ollama_base_url)

    @property
    def fred_enabled(self) -> bool:
        """Whether FRED macro data API access is configured."""
        return _is_set(self.fred_api_key)

    @property
    def sec_edgar_enabled(self) -> bool:
        """Whether a SEC EDGAR User-Agent string is configured."""
        return _is_set(self.sec_edgar_user_agent)

    @property
    def finnhub_enabled(self) -> bool:
        """Whether Finnhub API access is configured."""
        return _is_set(self.finnhub_api_key)

    @property
    def polygon_enabled(self) -> bool:
        """Whether Polygon.io API access is configured."""
        return _is_set(self.polygon_api_key)

    @property
    def telegram_alerts_enabled(self) -> bool:
        """Whether Telegram alert delivery is configured."""
        return _is_set(self.telegram_bot_token) and _is_set(self.telegram_chat_id)

    def feature_flags(self) -> dict[str, bool]:
        """Return non-secret boolean flags describing enabled integrations."""
        return {
            "alpaca": self.alpaca_enabled,
            "alpaca_live": self.alpaca_live_enabled,
            "ccxt": self.ccxt_enabled,
            "anthropic": self.anthropic_enabled,
            "openai": self.openai_enabled,
            "gemini": self.gemini_enabled,
            "openrouter": self.openrouter_enabled,
            "ollama": self.ollama_enabled,
            "fred": self.fred_enabled,
            "sec_edgar": self.sec_edgar_enabled,
            "finnhub": self.finnhub_enabled,
            "polygon": self.polygon_enabled,
            "telegram_alerts": self.telegram_alerts_enabled,
            "secret_key_configured": self.secret_key_configured,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
