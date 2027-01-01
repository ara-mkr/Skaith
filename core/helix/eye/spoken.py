"""Spoken words as text, in short pieces. Only text is written down, and not for long."""

from __future__ import annotations

import json
import re
import threading
import uuid
from collections.abc import Callable, Iterable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import BaseModel, ValidationError

from helix.eye.sources import Found, Row, clean
from helix.fsio import atomic_write_text
from helix.voice.hear import RATE
from helix.voice.say import Samples

Kind = Literal["podcast", "tab"]
KEEP = timedelta(days=14)
MOST = 3000
_SHORTEST, _LONGEST = 18 * RATE, 28 * RATE  # samples in a piece; the model hears up to 30 seconds
_HUSH = RATE // 10
_SCRAP = 4 * RATE  # from less than this the speech model makes up a sentence
_MARKET = re.compile(
    r"\b(stocks?|shares?|equit(?:y|ies)|earnings|revenues?|margins?|guidance|profits?|sales|"
    r"demand|supply|orders?|tariffs?|inflation|recession|rates?|yields?|bonds?|treasur(?:y|ies)|"
    r"fed|dollar|oil|gold|copper|bitcoin|crypto|ipo|merger|acquisition|acquir\w+|buyback|dividend|"
    r"short|long|bullish|bearish|rally|sell-?off|valuation|upgrade\w*|downgrade\w*|chips?|"
    r"semiconductors?|data centers?|startups?|funding|regulat\w+|approval|contract)\b",
    re.I,
)
_NUMBER = re.compile(
    r"\$\s?\d|\d(?:[\d,.]*)\s?(?:%|percent|basis points|billion|million|trillion)", re.I
)
_ADVERT = re.compile(
    r"\b(promo code|sponsor\w*|free trial|sign up|subscribe|dot com slash|terms apply|"
    r"brought to you by|not (?:investment|financial) advice|past performance)\b",
    re.I,
)


class Piece(BaseModel):
    """About twenty seconds of talk."""

    id: str
    kind: Kind
    show: str
    at: str  # where in the show, or the time of day for something live
    text: str
    url: str = ""
    heard_at: datetime


def weight(text: str) -> int:
    """How much a piece seems to be about markets. Plain counting, so nobody can talk it round."""
    return (
        len(_MARKET.findall(text)) + 2 * len(_NUMBER.findall(text)) - 5 * len(_ADVERT.findall(text))
    )


def best(pieces: list[Piece], most: int) -> list[Piece]:
    """The pieces worth a model's time, in the order they were said."""
    good = [p for p in pieces if weight(p.text) >= 2]
    chosen = {p.id for p in sorted(good, key=lambda p: -weight(p.text))[:most]}
    return [p for p in good if p.id in chosen]


def pieces_of_sound(blocks: Iterable[Samples]) -> Iterator[tuple[int, Samples]]:
    """Cut endless sound where it is quietest, so that few words are cut in two."""
    kept: list[Samples] = []
    have = start = 0
    for block in blocks:
        kept.append(block)
        have += len(block)
        while have >= _LONGEST:
            sound = np.concatenate(kept)
            tail = np.abs(sound[_SHORTEST:_LONGEST])
            tail = tail[: len(tail) // _HUSH * _HUSH].reshape(-1, _HUSH)
            at = _SHORTEST + int(tail.mean(axis=1).argmin()) * _HUSH + _HUSH // 2
            yield start // RATE, sound[:at]
            kept, have, start = [sound[at:]], have - at, start + at
    if have >= _SCRAP:
        yield start // RATE, np.concatenate(kept)


class Spoken:
    """The text on disk, shared by podcasts and tabs."""

    def __init__(
        self, data_dir: Path, clock: Callable[[], datetime] = lambda: datetime.now(tz=UTC)
    ) -> None:
        self._path = Path(data_dir) / "eye" / "spoken.json"
        self._clock = clock
        self._lock = threading.Lock()
        try:
            rows = json.loads(self._path.read_text("utf-8"))
            self._all = [Piece.model_validate(r) for r in rows]
        except (OSError, ValueError, ValidationError):
            self._all = []

    def add(self, pieces: list[Piece]) -> None:
        with self._lock:
            self._keep([*self._all, *pieces])

    def piece(self, kind: Kind, show: str, at: str, text: str, url: str = "") -> Piece:
        return Piece(
            id=uuid.uuid4().hex[:12],
            kind=kind,
            show=clean(show, 80),
            at=at,
            text=clean(text, 900),
            url=url,
            heard_at=self._clock(),
        )

    def _keep(self, pieces: list[Piece]) -> None:
        oldest = self._clock() - KEEP
        self._all = [p for p in pieces if p.heard_at >= oldest][-MOST:]
        atomic_write_text(
            self._path, json.dumps([p.model_dump(mode="json") for p in self._all]), mode=0o600
        )

    def heard(self, kind: Kind) -> list[Piece]:
        with self._lock:
            return [p for p in self._all if p.kind == kind]

    def forget(self, kind: Kind) -> None:
        with self._lock:
            self._keep([p for p in self._all if p.kind != kind])

    def rows(self, kind: Kind) -> Found:
        """For the watcher. Its headline holds the beginning and its summary the rest."""
        since = self._clock() - timedelta(days=2)
        out: list[Row] = []
        for p in self.heard(kind):
            if p.heard_at < since or weight(p.text) < 2:
                continue
            head = f"{p.show}, {p.at}: "
            room = max(60, 235 - len(head))
            cut = len(p.text) if len(p.text) <= room else p.text.rfind(" ", 0, room)
            cut = cut if cut > 0 else room
            out.append((head + p.text[:cut], p.text[cut:].strip(), p.url))
        return out
