"""Optional alert dispatchers (Telegram, Discord/Slack webhook, local log)."""

from __future__ import annotations

import logging
from collections.abc import Callable

import httpx

from helix.config import Settings

logger = logging.getLogger(__name__)


class AlertDispatcher:
    """Sends operational alerts without crashing if external channels are unconfigured."""

    def __init__(
        self,
        *,
        telegram_bot_token: str = "",
        telegram_chat_id: str = "",
        webhook_url: str = "",
        sink: Callable[[str], None] | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self._tg_token = telegram_bot_token
        self._tg_chat_id = telegram_chat_id
        self._webhook_url = webhook_url
        self._sink = sink
        self._client = client

    @classmethod
    def from_settings(cls, settings: Settings) -> AlertDispatcher:
        return cls(
            telegram_bot_token=settings.telegram_bot_token.get_secret_value(),
            telegram_chat_id=settings.telegram_chat_id,
        )

    def send(self, message: str) -> list[str]:
        """Deliver `message` to configured channels and return list of channels notified."""
        delivered: list[str] = []
        logger.warning("HELIX ALERT: %s", message)
        if self._sink is not None:
            self._sink(message)
            delivered.append("sink")

        owns = self._client is None
        client = self._client or httpx.Client(timeout=10.0)
        try:
            if self._tg_token and self._tg_chat_id:
                resp = client.post(
                    f"https://api.telegram.org/bot{self._tg_token}/sendMessage",
                    json={"chat_id": self._tg_chat_id, "text": message},
                )
                resp.raise_for_status()
                delivered.append("telegram")
            if self._webhook_url:
                resp = client.post(self._webhook_url, json={"text": message, "content": message})
                resp.raise_for_status()
                delivered.append("webhook")
        except httpx.HTTPError:
            logger.exception("Failed to deliver alert to remote channel")
        finally:
            if owns:
                client.close()
        return delivered
