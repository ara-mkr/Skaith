"""Market podcasts, turned into text on this computer.

A podcast feed is published so that programs download its episodes. The sound is read as it arrives
and never saved. Shows whose owners or hosts forbid this kind of use are not in the list; why is in
docs/DECISIONS.md.
"""

from __future__ import annotations

import importlib.util
import logging
import re
import threading
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from pydantic import BaseModel, Field, ValidationError

from helix.eye.reach import get, opened, read_rows
from helix.eye.sources import Source, clean
from helix.eye.spoken import Piece, Spoken, best, pieces_of_sound
from helix.fsio import atomic_write_text
from helix.voice.hear import RATE
from helix.voice.say import Samples

logger = logging.getLogger(__name__)
LOOK_EVERY = timedelta(minutes=30)
NEWEST = timedelta(hours=48)
FEED_START = 1_500_000  # bytes; the newest episodes come first
MOST_SOUND = 250_000_000  # bytes of one episode
MOST_EPISODE = 60 * 60  # seconds of one episode that are listened to
MOST_DAY = 3 * 60 * 60  # seconds of sound in one day
MOST_PIECES = 12  # from one episode, or one long talk would drown everything else
TRIES = 3
_OLD = re.compile(r"\b(replay|encore|re-?run|re-?release|archives?|best of)\b", re.I)
_PODCAST = "{https://podcastindex.org/namespace/1.0}"


@dataclass(frozen=True)
class Show:
    id: str
    name: str
    feed: str


SHOWS: tuple[Show, ...] = (
    Show("morgan_stanley", "Thoughts on the Market, Morgan Stanley",
         "https://rss.art19.com/thoughts-on-the-market"),
    Show("schwab", "Schwab Market Update", "https://feeds.schwab.com/schwabmarketupdate"),
    Show("trading_nut", "Trading Nut", "https://tradingnut.com/feed/tradingnut/"),
    Show("options_insider", "Options Insider Radio", "https://radionetwork.libsyn.com/rss"),
    Show("macro_voices", "Macro Voices", "https://feed.podbean.com/macrovoices/feed.xml"),
    Show("top_traders", "Top Traders Unplugged",
         "https://feeds.captivate.fm/top-traders-unplugged/"),
    Show("a16z_show", "The a16z Show", "https://feeds.simplecast.com/JGE3yC0V"),
    Show("yc_podcast", "Y Combinator Startup Podcast",
         "https://anchor.fm/s/8c1524bc/podcast/rss"),
    Show("all_in", "All-In", "https://rss.libsyn.com/shows/254861/destinations/1928300.xml"),
)  # fmt: skip


@dataclass(frozen=True)
class Episode:
    id: str
    title: str
    link: str
    sound: str
    published: datetime
    transcript: str = ""


def read_episodes(body: bytes) -> list[Episode]:
    """Episodes in the beginning of a feed. A feed cut off in the middle is fine."""
    if b"<!ENTITY" in body or b"<!DOCTYPE" in body[:2000]:
        raise ValueError("The feed has a document type, which is not read")
    parser = ET.XMLPullParser(["end"])
    parser.feed(body)
    out = []
    for event in parser.read_events():
        node = event[-1]
        if not isinstance(node, ET.Element) or node.tag != "item":
            continue
        sound = node.find("enclosure")
        address = sound.get("url", "") if sound is not None else ""
        try:
            published = parsedate_to_datetime(node.findtext("pubDate") or "")
        except ValueError:
            continue
        if published.tzinfo is None:
            published = published.replace(tzinfo=UTC)
        if not address.startswith(("https://", "http://")):
            continue
        link = (node.findtext("link") or "").strip()
        out.append(
            Episode(
                id=(node.findtext("guid") or address).strip()[:300],
                title=clean(node.findtext("title") or "", 200),
                link=link if link.startswith("https://") else "",
                sound=address,
                published=published,
                transcript=_transcript(node),
            )
        )
    return out


def _transcript(item: ET.Element) -> str:
    """A transcript the show publishes itself, which is better than anything heard here."""
    for t in item.iterfind(f"{_PODCAST}transcript"):
        if t.get("type") in {"application/srt", "application/x-subrip", "text/vtt"}:
            url = t.get("url", "")
            if url.startswith("https://"):
                return url
    return ""


_CUE = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,]\d+\s*-->")
_STAMP = re.compile(r"\[(\d+):(\d{2}):(\d{2})\]")


def _seconds(m: re.Match[str]) -> int:
    return int(m[1] or 0) * 3600 + int(m[2]) * 60 + int(m[3])


def read_cues(text: str) -> list[tuple[int, str]]:
    """SRT and WebVTT, joined into pieces as long as the ones heard here.

    Times written into the words win, because some files have wrong ones around them. A file whose
    times run backwards is not used at all.
    """
    cues: list[tuple[int, str]] = []
    stamped = bool(_STAMP.search(text))
    now = 0
    for block in re.split(r"\r?\n\s*\r?\n", text):
        m = _CUE.search(block)
        if m is None:
            continue
        said = clean(block[m.end() :].partition("\n")[2], 900)
        if not stamped:
            now = _seconds(m)
        elif stamp := _STAMP.search(said):
            now = _seconds(stamp)
        cues.append((now, _STAMP.sub("", said).strip()))
    if [at for at, _ in cues] != sorted(at for at, _ in cues):
        return []
    out: list[tuple[int, str]] = []
    start, words = 0, ""
    for at, said in cues:
        start = start if words else at
        words = f"{words} {said}".strip()
        if len(words) >= 350:
            out.append((start, words))
            words = ""
    return [*out, (start, words)] if words else out


def decoded(body: Iterator[bytes]) -> Iterator[Samples]:
    """MP3 as it arrives, one second of 16 kHz sound at a time."""
    import miniaudio

    class Tap(miniaudio.StreamableSource):  # type: ignore[misc]
        def __init__(self) -> None:
            self.kept, self.total = b"", 0

        def read(self, num_bytes: int) -> bytes:
            while len(self.kept) < num_bytes and (part := next(body, None)) is not None:
                self.kept += part
                self.total += len(part)
            if self.total > MOST_SOUND:
                return b""
            out, self.kept = self.kept[:num_bytes], self.kept[num_bytes:]
            return out

    stream = miniaudio.stream_any(
        Tap(), miniaudio.FileFormat.MP3, miniaudio.SampleFormat.SIGNED16, 1, RATE, RATE
    )
    for block in stream:
        yield np.asarray(block, dtype=np.int16).astype(np.float32) / 32768.0


@contextmanager
def _sound(url: str) -> Iterator[Iterator[Samples]]:
    with opened(url, stranger=True) as resp:
        if not resp.headers.get("content-type", "").startswith(("audio/", "application/octet")):
            raise ValueError("That is not sound")
        yield decoded(resp.iter_bytes(1 << 16))


class ShowState(BaseModel):
    title: str = ""
    heard_at: datetime | None = None
    problem: str = ""


class State(BaseModel):
    on: bool = False
    looked_at: datetime | None = None
    done: dict[str, datetime] = Field(default_factory=dict)
    tries: dict[str, int] = Field(default_factory=dict)
    shows: dict[str, ShowState] = Field(default_factory=dict)
    day: str = ""
    seconds: int = 0


def clock_time(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


class Podcasts:
    """Listens to one new episode at a time, within a daily limit."""

    def __init__(
        self,
        data_dir: Path,
        spoken: Spoken,
        *,
        hear: Callable[[Samples], str],
        can_hear: Callable[[], bool],
        feed: Callable[[str], bytes] = lambda url: get(url, limit=FEED_START, cut=True),
        page: Callable[[str], bytes] = lambda url: get(url, stranger=True),
        sound: Callable[[str], AbstractContextManager[Iterator[Samples]]] = _sound,
        shows: tuple[Show, ...] = SHOWS,
        clock: Callable[[], datetime] = lambda: datetime.now(tz=UTC),
    ) -> None:
        self._path = Path(data_dir) / "eye" / "podcasts.json"
        self._spoken, self._hear, self._can_hear = spoken, hear, can_hear
        self._feed, self._page, self._sound, self._clock = feed, page, sound, clock
        self.shows = shows
        self._waiting: list[tuple[Show, Episode]] = []
        self._busy = threading.Lock()
        self.now = ""
        self.stopping = threading.Event()
        try:
            self.state = State.model_validate_json(self._path.read_text("utf-8"))
        except (OSError, ValidationError):
            self.state = State()
        self.state.looked_at = None  # what was waiting is not written down, so look again at once

    @property
    def possible(self) -> bool:
        """Whether this build can read MP3 at all."""
        return importlib.util.find_spec("miniaudio") is not None

    def switch(self, on: bool) -> None:
        self.state.on = on
        self._waiting = []
        self.state.looked_at = None
        self._save()

    def _save(self) -> None:
        atomic_write_text(self._path, self.state.model_dump_json())

    def _listening(self) -> bool:
        return self.state.on and not self.stopping.is_set()

    def tick(self) -> bool:
        """Listen to at most one episode. True when there was one."""
        if not self._listening() or not self.possible or not self._can_hear():
            return False
        if not self._busy.acquire(blocking=False):
            return False
        try:
            now = self._clock()
            if self.state.day != now.date().isoformat():
                self.state.day, self.state.seconds = now.date().isoformat(), 0
            if self.state.looked_at is None or now - self.state.looked_at >= LOOK_EVERY:
                self._look(now)
            if not self._waiting or self.state.seconds >= MOST_DAY:
                return False
            self._listen(*self._waiting.pop(0))
            return True
        finally:
            self.now = ""
            self._busy.release()

    def _look(self, now: datetime) -> None:
        found: list[tuple[Show, Episode]] = []
        for show in self.shows:
            seen = self.state.shows.setdefault(show.id, ShowState())
            try:
                episodes = read_episodes(self._feed(show.feed))
                seen.problem = ""
            except Exception as exc:  # one broken feed must not stop the others
                seen.problem = _why(exc)
                continue
            found += [
                (show, e)
                for e in episodes
                if timedelta(0) <= now - e.published <= NEWEST
                and not _OLD.search(e.title)  # old talk published again is no news
                and e.id not in self.state.done
                and self.state.tries.get(e.id, 0) < TRIES
            ][:2]
        # A turn for every show before any gets a second one, the newest first.
        turns: dict[str, int] = {}
        order = []
        for show, e in sorted(found, key=lambda f: f[1].published, reverse=True):
            turns[show.id] = turns.get(show.id, 0) + 1
            order.append((turns[show.id], show, e))
        self._waiting = [(show, e) for _, show, e in sorted(order, key=lambda o: o[0])]
        self.state.looked_at = now
        old = now - timedelta(days=30)
        self.state.done = {k: at for k, at in self.state.done.items() if at > old}
        self._save()

    def _listen(self, show: Show, e: Episode) -> None:
        self.now = f"{show.name}: {e.title}"
        seen = self.state.shows.setdefault(show.id, ShowState())
        try:
            pieces = self._published(show, e) or self._heard(show, e)
            if pieces is None:  # switched off half way: start again another time
                return
            self._spoken.add(best(pieces, MOST_PIECES))
            self.state.done[e.id] = self._clock()
            self.state.tries.pop(e.id, None)
            seen.title, seen.heard_at, seen.problem = e.title, self._clock(), ""
        except Exception as exc:
            logger.info("Could not listen to %s: %s", show.id, type(exc).__name__)
            self.state.tries[e.id] = self.state.tries.get(e.id, 0) + 1
            seen.problem = _why(exc)
        self._save()

    def _published(self, show: Show, e: Episode) -> list[Piece]:
        if not e.transcript:
            return []
        try:
            cues = read_cues(self._page(e.transcript).decode("utf-8", errors="replace"))
        except (httpx.HTTPError, ValueError, OSError):
            return []
        return [self._piece(show, e, at, text) for at, text in cues]

    def _heard(self, show: Show, e: Episode) -> list[Piece] | None:
        out = []
        with self._sound(e.sound) as blocks:
            for at, part in pieces_of_sound(blocks):
                if not self._listening():
                    return None
                if text := self._hear(part):
                    out.append(self._piece(show, e, at, text))
                self.state.seconds += round(len(part) / RATE)
                if at >= MOST_EPISODE or self.state.seconds >= MOST_DAY:
                    break
        return out

    def _piece(self, show: Show, e: Episode, at: int, text: str) -> Piece:
        return self._spoken.piece("podcast", show.name, clock_time(at), text, e.link)

    def view(self) -> dict[str, Any]:
        blank = ShowState()
        return {
            "on": self.state.on,
            "possible": self.possible,
            "now": self.now,
            "minutes_today": self.state.seconds // 60,
            "minutes_limit": MOST_DAY // 60,
            "shows": [
                {
                    "id": s.id,
                    "name": s.name,
                    **self.state.shows.get(s.id, blank).model_dump(mode="json"),
                }
                for s in self.shows
            ],
        }


def _why(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        return f"Answered with {exc.response.status_code}"
    if isinstance(exc, (httpx.HTTPError, OSError)):
        return "Could not be reached"
    return "Gave something that could not be read"


SPOKEN: tuple[Source, ...] = (
    Source("podcasts", "Podcasts", "Spoken", "skaith:podcasts", read_rows, 5),
    Source("tabs", "Tabs you listened to", "Spoken", "skaith:tabs", read_rows, 1),
)
