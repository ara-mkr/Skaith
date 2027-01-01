"""Application configuration loaded from environment variables and `.env`."""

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
    # Signing in at Alpaca instead of typing keys. The tokens are saved by the app, one per account.
    alpaca_oauth_client_id: SecretStr = SecretStr("")
    alpaca_oauth_client_secret: SecretStr = SecretStr("")
    alpaca_oauth_token: SecretStr = SecretStr("")
    alpaca_live_oauth_token: SecretStr = SecretStr("")

    ccxt_exchange: str = "binance"
    ccxt_api_key: SecretStr = SecretStr("")
    ccxt_secret: SecretStr = SecretStr("")
    ccxt_sandbox: bool = True

    # LLMs (bring your own key; any subset works)
    anthropic_api_key: SecretStr = SecretStr("")
    openai_api_key: SecretStr = SecretStr("")
    gemini_api_key: SecretStr = SecretStr("")
    openrouter_api_key: SecretStr = SecretStr("")
    kimi_api_key: SecretStr = SecretStr("")
    kimi_base_url: str = ""
    meta_api_key: SecretStr = SecretStr("")
    xai_api_key: SecretStr = SecretStr("")
    ollama_base_url: str = "http://localhost:11434"
    llm_daily_budget_usd: float = Field(default=5.0, ge=0.0)

    # Data sources
    fred_api_key: SecretStr = SecretStr("")
    sec_edgar_user_agent: str = ""
    finnhub_api_key: SecretStr = SecretStr("")
    polygon_api_key: SecretStr = SecretStr("")

    # Folders of live paper tests (see trials/forward.sh) to show on the phone page, with commas.
    helix_live_tests: str = ""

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
        return [
            origin.strip() for origin in self.helix_api_cors_origins.split(",") if origin.strip()
        ]

    @property
    def secret_key_configured(self) -> bool:
        """Whether a non-trivial secret key (>= 32 chars) is configured."""
        return len(self.helix_secret_key.get_secret_value().strip()) >= 32

    @property
    def alpaca_enabled(self) -> bool:
        """Paper keys are saved. Alpaca's prices and news need these, a sign-in is not enough."""
        return _is_set(self.alpaca_api_key) and _is_set(self.alpaca_secret_key)

    @property
    def alpaca_broker_enabled(self) -> bool:
        """The paper account can be traded, by keys or by a sign-in."""
        return self.alpaca_enabled or _is_set(self.alpaca_oauth_token)

    @property
    def alpaca_live_enabled(self) -> bool:
        keys = _is_set(self.alpaca_live_api_key) and _is_set(self.alpaca_live_secret_key)
        return keys or _is_set(self.alpaca_live_oauth_token)

    @property
    def alpaca_login_ready(self) -> bool:
        return _is_set(self.alpaca_oauth_client_id) and _is_set(self.alpaca_oauth_client_secret)

    @property
    def ccxt_enabled(self) -> bool:
        return _is_set(self.ccxt_api_key) and _is_set(self.ccxt_secret)

    @property
    def anthropic_enabled(self) -> bool:
        return _is_set(self.anthropic_api_key)

    @property
    def openai_enabled(self) -> bool:
        return _is_set(self.openai_api_key)

    @property
    def gemini_enabled(self) -> bool:
        return _is_set(self.gemini_api_key)

    @property
    def openrouter_enabled(self) -> bool:
        return _is_set(self.openrouter_api_key)

    @property
    def ollama_enabled(self) -> bool:
        return _is_set(self.ollama_base_url)

    @property
    def fred_enabled(self) -> bool:
        return _is_set(self.fred_api_key)

    @property
    def sec_edgar_enabled(self) -> bool:
        return _is_set(self.sec_edgar_user_agent)

    @property
    def finnhub_enabled(self) -> bool:
        return _is_set(self.finnhub_api_key)

    @property
    def polygon_enabled(self) -> bool:
        return _is_set(self.polygon_api_key)

    @property
    def telegram_alerts_enabled(self) -> bool:
        return _is_set(self.telegram_bot_token) and _is_set(self.telegram_chat_id)

    def feature_flags(self) -> dict[str, bool]:
        return {
            "alpaca": self.alpaca_enabled,
            "alpaca_broker": self.alpaca_broker_enabled,
            "alpaca_live": self.alpaca_live_enabled,
            "alpaca_login": self.alpaca_login_ready,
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
    return Settings()
