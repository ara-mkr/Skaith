"""Persistent day-start and peak equity marks that daily-loss and drawdown limits depend on."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

from helix.fsio import atomic_write_text


class EquityMarks:
    """Remembers the UTC day's opening equity and the all-time peak across restarts."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._day: date | None = None
        self._day_start = 0.0
        self._peak = 0.0
        if self.path.exists():
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self._day = date.fromisoformat(raw["day"])
            self._day_start = float(raw["day_start_equity"])
            self._peak = float(raw["peak_equity"])

    def update(self, equity: float, now: datetime) -> tuple[float, float]:
        """Record `equity` and return `(day_start_equity, peak_equity)`."""
        today = now.astimezone(UTC).date()
        if self._day != today:
            self._day = today
            self._day_start = equity
        self._peak = max(self._peak, equity)
        payload = {
            "day": today.isoformat(),
            "day_start_equity": self._day_start,
            "peak_equity": self._peak,
        }
        atomic_write_text(self.path, json.dumps(payload))
        return self._day_start, self._peak
