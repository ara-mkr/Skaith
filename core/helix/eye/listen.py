"""A browser tab the person is watching, as text. They share its sound, piece by piece."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from helix.eye.spoken import Piece, Spoken

SHOWN = 200


class TabListener:
    def __init__(
        self,
        spoken: Spoken,
        *,
        hear: Callable[[bytes], str],
        clock: Callable[[], datetime] = lambda: datetime.now(tz=UTC),
    ) -> None:
        self._spoken, self._hear, self._clock = spoken, hear, clock

    def take(self, name: str, pcm: bytes) -> Piece | None:
        """Turn up to half a minute of sound into text. The sound is gone when this returns."""
        text = self._hear(pcm)
        if not any(c.isalpha() for c in text):
            return None
        time = self._clock().astimezone().strftime("%H:%M")
        piece = self._spoken.piece("tab", name.strip() or "A live stream", time, text)
        self._spoken.add([piece])
        return piece

    def view(self) -> list[dict[str, Any]]:
        heard = self._spoken.heard("tab")[-SHOWN:]
        return [p.model_dump(mode="json") for p in reversed(heard)]

    def forget(self) -> None:
        self._spoken.forget("tab")
