"""What may be drawn on the chart. Checked data only: nothing a model writes is ever run."""

from __future__ import annotations

import logging
import threading
import uuid
from bisect import bisect_left
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, TypeAdapter, model_validator

from helix.data.history import normalize_symbol
from helix.fsio import atomic_write_text

logger = logging.getLogger(__name__)
MAX_DRAWINGS = 24
_REACH = 0.5  # how far outside the prices on the chart a drawing may go, as a part of their range


def _epoch(value: Any) -> Any:
    """Accept a date as people and models write it, and keep seconds since 1970."""
    if isinstance(value, str):
        if value.strip().isdigit():
            return int(value)
        at = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        return int((at if at.tzinfo else at.replace(tzinfo=UTC)).timestamp())
    return value


Time = Annotated[int, BeforeValidator(_epoch), Field(ge=0, le=4_102_444_800)]
Price = Annotated[float, Field(gt=0.0, allow_inf_nan=False)]


class _Shape(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(default="", max_length=40, description="A few words shown on the chart")
    why: str = Field(default="", max_length=240, description="One plain sentence of reason")


class Level(_Shape):
    kind: Literal["level"]
    price: Price
    role: Literal["support", "resistance", "other"] = "other"


class Zone(_Shape):
    kind: Literal["zone"]
    top: Price
    bottom: Price
    start: Time | None = None

    @model_validator(mode="after")
    def _order(self) -> Zone:
        if self.top <= self.bottom:
            raise ValueError("top must be above bottom")
        return self


class TrendLine(_Shape):
    kind: Literal["trend_line"]
    start: Time
    start_price: Price
    end: Time
    end_price: Price
    extend: bool = True

    @model_validator(mode="after")
    def _order(self) -> TrendLine:
        if self.end <= self.start:
            raise ValueError("end must be later than start")
        return self


class RiskReward(_Shape):
    kind: Literal["risk_reward"]
    entry: Price
    stop: Price
    target: Price

    @model_validator(mode="after")
    def _order(self) -> RiskReward:
        if not self.stop < self.entry < self.target:
            raise ValueError("stop must be below entry, and target above it")
        return self


class Marker(_Shape):
    kind: Literal["marker"]
    time: Time
    price: Price
    shape: Literal["up", "down", "dot"] = "dot"


class Note(_Shape):
    kind: Literal["note"]
    time: Time
    price: Price
    label: str = Field(min_length=1, max_length=40)


Shape = Annotated[
    Level | Zone | TrendLine | RiskReward | Marker | Note, Field(discriminator="kind")
]


class Drawing(BaseModel):
    """A shape on one symbol's chart, with who drew it and the same thing in words."""

    id: str
    symbol: str
    author: str
    created_at: datetime
    shape: Shape
    words: str


def describe(shape: Any) -> str:
    """The drawing as a sentence, for anyone who cannot see it."""
    if isinstance(shape, Level):
        name = {"support": "Support", "resistance": "Resistance", "other": "Line"}[shape.role]
        return f"{name} at {_p(shape.price)}"
    if isinstance(shape, Zone):
        since = f", from {_day(shape.start)}" if shape.start else ""
        return f"Zone between {_p(shape.bottom)} and {_p(shape.top)}{since}"
    if isinstance(shape, TrendLine):
        way = "Rising" if shape.end_price > shape.start_price else "Falling"
        return (
            f"{way} line from {_p(shape.start_price)} on {_day(shape.start)} "
            f"to {_p(shape.end_price)} on {_day(shape.end)}"
        )
    if isinstance(shape, RiskReward):
        ratio = (shape.target - shape.entry) / (shape.entry - shape.stop)
        return (
            f"Entry {_p(shape.entry)}, stop {_p(shape.stop)}, target {_p(shape.target)}: "
            f"{ratio:.1f} to gain for every 1 at risk"
        )
    if isinstance(shape, Marker):
        way = {"up": "Up arrow", "down": "Down arrow", "dot": "Dot"}[shape.shape]
        return f"{way} at {_p(shape.price)} on {_day(shape.time)}"
    return f"Note at {_p(shape.price)} on {_day(shape.time)}"


def fit(shape: Any, bars: list[dict[str, Any]]) -> Any:
    """Move times onto real bars and refuse prices that are nowhere near the chart."""
    if not bars:
        raise ValueError("There is no chart to draw on")
    low, high = min(b["low"] for b in bars), max(b["high"] for b in bars)
    room = (high - low) * _REACH
    times = [int(b["time"]) for b in bars]
    changes: dict[str, int] = {}
    for name in type(shape).model_fields:
        value = getattr(shape, name)
        if name in {
            "price",
            "top",
            "bottom",
            "start_price",
            "end_price",
            "entry",
            "stop",
            "target",
        }:
            if not max(0.0, low - room) <= value <= high + room:
                raise ValueError(f"{name} {value:g} is far from the prices on this chart")
        elif name in {"time", "start", "end"} and value is not None:
            changes[name] = _nearest(times, value)
    return type(shape).model_validate({**shape.model_dump(), **changes})


def _nearest(times: list[int], at: int) -> int:
    i = bisect_left(times, at)
    around = times[max(0, i - 1) : i + 1]
    return min(around, key=lambda t: abs(t - at))


class DrawingBoard:
    """Drawings by symbol, kept until the person removes them."""

    def __init__(self, data_dir: Path) -> None:
        self.path = Path(data_dir) / "hand" / "drawings.json"
        self._lock = threading.Lock()
        self._rows: list[Drawing] = []
        if self.path.exists():
            try:
                rows = TypeAdapter(list[Drawing])
                self._rows = rows.validate_json(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                logger.warning("Drawings could not be read; starting with a clean chart")

    def _save(self) -> None:
        atomic_write_text(self.path, TypeAdapter(list[Drawing]).dump_json(self._rows).decode())

    def on(self, symbol: str) -> list[Drawing]:
        sym = normalize_symbol(symbol)
        with self._lock:
            return [d for d in self._rows if d.symbol == sym]

    def add(
        self, symbol: str, shapes: list[Any], bars: list[dict[str, Any]], author: str
    ) -> tuple[list[Drawing], list[str]]:
        """Draw what fits. Returns the new drawings and what was wrong with the others."""
        sym, now = normalize_symbol(symbol), datetime.now(tz=UTC)
        made: list[Drawing] = []
        wrong: list[str] = []
        for shape in shapes:
            try:
                fitted = fit(shape, bars)
            except ValueError as exc:
                wrong.append(str(exc))
                continue
            made.append(
                Drawing(
                    id=uuid.uuid4().hex[:10],
                    symbol=sym,
                    author=author,
                    created_at=now,
                    shape=fitted,
                    words=describe(fitted),
                )
            )
        with self._lock:
            same = [d for d in self._rows if d.symbol == sym]
            known = {d.words for d in same}
            made = [d for d in made if d.words not in known]
            others = [d for d in self._rows if d.symbol != sym]
            self._rows = [*others, *[*same, *made][-MAX_DRAWINGS:]]
            self._save()
        return made, wrong

    def remove(self, drawing_id: str) -> None:
        with self._lock:
            left = [d for d in self._rows if d.id != drawing_id]
            if len(left) == len(self._rows):
                raise KeyError(drawing_id)
            self._rows = left
            self._save()

    def clear(self, symbol: str) -> int:
        sym = normalize_symbol(symbol)
        with self._lock:
            left = [d for d in self._rows if d.symbol != sym]
            gone = len(self._rows) - len(left)
            self._rows = left
            self._save()
            return gone


def _p(value: float) -> str:
    return f"${value:,.2f}" if value >= 1 else f"${value:,.5f}"


def _day(epoch: int) -> str:
    at = datetime.fromtimestamp(epoch, tz=UTC)
    return f"{at.day} {at:%b %Y}"
