"""Sources that need more than one plain request, and how they join the watcher."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from helix.config import Settings
from helix.eye.filings import FILINGS, Edgar
from helix.eye.listen import TabListener
from helix.eye.official import OFFICIAL, awards, openings
from helix.eye.podcasts import SPOKEN, Podcasts
from helix.eye.reach import get, pack
from helix.eye.sources import Source
from helix.eye.spoken import Spoken
from helix.eye.watcher import Watcher
from helix.voice.say import Samples

logger = logging.getLogger(__name__)
LOCAL = "skaith:"  # answered by this app itself
MORE_SOURCES: tuple[Source, ...] = (*FILINGS, *OFFICIAL, *SPOKEN)


class More:
    def __init__(
        self,
        data_dir: Path,
        *,
        settings: Callable[[], Settings],
        hear_sound: Callable[[Samples], str],
        hear_pcm: Callable[[bytes], str],
        can_hear: Callable[[], bool],
        plain: Callable[[str], bytes] = get,
    ) -> None:
        self._plain = plain
        self.edgar = Edgar(lambda: settings().sec_edgar_user_agent)
        self.spoken = Spoken(data_dir)
        self.podcasts = Podcasts(data_dir, self.spoken, hear=hear_sound, can_hear=can_hear)
        self.tabs = TabListener(self.spoken, hear=hear_pcm)
        self._watcher: Watcher | None = None
        self._local: dict[str, Callable[[], bytes]] = {
            "sec_news": lambda: pack(self.edgar.news()),
            "sec_ipo": lambda: pack(self.edgar.ipos()),
            "sec_stakes": lambda: pack(self.edgar.stakes()),
            "sec_insiders": lambda: pack(self.edgar.insiders()),
            "contracts": lambda: awards(datetime.now(tz=UTC).date()),
            "jobs": lambda: pack(openings(datetime.now(tz=UTC))),
            "podcasts": lambda: pack(self.spoken.rows("podcast")),
            "tabs": lambda: pack(self.spoken.rows("tab")),
        }

    def fetch(self, url: str) -> bytes:
        """What the watcher calls for every source, its own ones included."""
        if url.startswith(LOCAL):
            return self._local[url.removeprefix(LOCAL)]()
        return self._plain(url)

    def join(self, watcher: Watcher) -> None:
        """Add these sources to the watcher. Filings wait until the SEC can be given an address."""
        self._watcher = watcher
        watcher._fetch = self.fetch
        self.refresh()

    def refresh(self) -> None:
        if self._watcher is None:
            return
        mine = {s.id for s in MORE_SOURCES}
        ready = [s for s in MORE_SOURCES if s not in FILINGS or self.edgar.ready]
        others = [s for s in self._watcher.sources if s.id not in mine]
        self._watcher.sources = (*others, *ready)

    def start(self) -> None:
        """A thread of its own, since an episode takes minutes."""

        def loop() -> None:
            while not self.podcasts.stopping.wait(20):
                try:
                    while self.podcasts.tick():
                        pass
                except Exception:
                    logger.exception("Listening to podcasts failed")

        self.podcasts.stopping.clear()
        threading.Thread(target=loop, name="podcasts", daemon=True).start()

    def stop(self) -> None:
        self.podcasts.stopping.set()
