"""Notification centre: one place for everything the user should hear about."""

from __future__ import annotations

import json
import logging
import re
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from helix.fsio import atomic_write_text

logger = logging.getLogger(__name__)
NoticeKind = Literal["gain", "loss", "halt", "review", "trade", "daily", "system"]
_KEEP = 300
_DOTS = "••••"
_MONEY = re.compile(r"[+-]?\$-?[\d,]+(?:\.\d+)?")
# How much was traded: beside a price it gives the money away.
_TRADED = re.compile(r"(\b(?:Bought|Sold) |: )[\d,.]+(?:e[+-]?\d+)?(?= )")


def without_amounts(text: str) -> str:
    """The same words with the person's money and quantities replaced by dots."""
    return _TRADED.sub(rf"\g<1>{_DOTS}", _MONEY.sub(f"${_DOTS}", text))


class Notice(BaseModel):
    id: str
    at: datetime
    kind: NoticeKind
    title: str
    body: str = ""
    space_id: str | None = None
    read: bool = False


class NotifyPreferences(BaseModel):
    """What is worth interrupting the user for. Halts are always sent."""

    moves: bool = True
    move_step: float = Field(default=0.02, ge=0.005, le=0.5)
    trades: bool = False
    daily: bool = True
    # These are about notices shown by the computer itself, outside the app's window.
    hide_amounts: bool = False
    sound: bool = False
    # A small item in the Mac menu bar with today's change.
    menu_bar: bool = False


class NotificationCenter:
    """Stores notices and forwards them to optional outside channels without blocking trading."""

    def __init__(
        self,
        data_dir: Path,
        *,
        preferences: Callable[[], NotifyPreferences] = NotifyPreferences,
        clock: Callable[[], datetime] = lambda: datetime.now(tz=UTC),
    ) -> None:
        self.path = Path(data_dir) / "notifications.json"
        self._preferences = preferences
        self._clock = clock
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="helix-notify")
        self.channels: list[Callable[[Notice], None]] = []
        self._notices: list[Notice] = []
        if self.path.exists():
            try:
                rows = json.loads(self.path.read_text(encoding="utf-8"))
                self._notices = [Notice.model_validate(r) for r in rows]
            except (OSError, ValueError):
                logger.warning("Notifications could not be read; starting fresh")

    @property
    def preferences(self) -> NotifyPreferences:
        return self._preferences()

    def _save(self) -> None:
        rows = [n.model_dump(mode="json") for n in self._notices]
        atomic_write_text(self.path, json.dumps(rows))

    def send(
        self, kind: NoticeKind, title: str, body: str = "", *, space_id: str | None = None
    ) -> Notice | None:
        """Record a notice, unless its kind is switched off, and forward it."""
        wants = self.preferences
        muted = {
            "gain": not wants.moves,
            "loss": not wants.moves,
            "trade": not wants.trades,
            "daily": not wants.daily,
        }
        if muted.get(kind, False):
            return None
        notice = Notice(
            id=uuid.uuid4().hex[:12],
            at=self._clock(),
            kind=kind,
            title=title,
            body=body,
            space_id=space_id,
        )
        with self._lock:
            self._notices = [*self._notices, notice][-_KEEP:]
            self._save()
        for channel in self.channels:
            self._pool.submit(self._deliver, channel, notice)
        return notice

    @staticmethod
    def _deliver(channel: Callable[[Notice], None], notice: Notice) -> None:
        try:
            channel(notice)
        except Exception:  # an outside channel must never affect trading
            logger.exception("A notification channel failed")

    def on_screen(self, notice: Notice) -> tuple[str, str]:
        """Title and body for the computer's own notices, which appear over a shared screen too."""
        if not self.preferences.hide_amounts:
            return notice.title, notice.body
        return without_amounts(notice.title), without_amounts(notice.body)

    def list_notices(self, limit: int = 100) -> list[Notice]:
        with self._lock:
            return [n.model_copy() for n in reversed(self._notices[-limit:])]

    def unread(self) -> int:
        with self._lock:
            return sum(not n.read for n in self._notices)

    def mark_all_read(self) -> None:
        with self._lock:
            for n in self._notices:
                n.read = True
            self._save()
