"""The watcher's race: several models read the same news and trade simulated money, for months.

  python -m trials.watch_race run HOME      everything, until stopped
  python -m trials.watch_race status HOME   one line for each model
  python -m trials.watch_race address HOME  asks for the contact address the SEC wants

Every headline is read once and handed to all of them, so they differ in judgement only. Each has its
own $10,000 of simulated money and starts level with just holding SPY. A coin that picks at random runs
beside them: a model that does not beat the coin knows nothing. The rules are in
studies/watch_race/README.md, written before the start. There is no way from here to a broker.
"""

from __future__ import annotations

import json
import logging
import random
import re
import signal
import sys
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from helix.ai.providers.adapters import OllamaProvider
from helix.ai.providers.base import LLMProvider
from helix.ai.providers.subscription import ChatGPTPlanProvider, ClaudePlanProvider
from helix.api.secrets_store import EncryptedSettingsStore, ensure_secret_key, with_stored_secrets
from helix.api.services import DeskLock
from helix.audit.log import AuditLog
from helix.config import Settings
from helix.data.history import Quote, market_is_open
from helix.eye.book import CAPITAL
from helix.eye.models import Call
from helix.eye.more import More
from helix.eye.sources import Item
from helix.eye.watcher import Model, Watcher
from helix.voice.studio import VoiceStudio
from trials.forward import SharedQuotes
from trials.more_models import router

log = logging.getLogger("trial.watch_race")
OLLAMA = "http://localhost:11434"
# Fixed at the start and never edited. None of them costs money: two plans, free models, one local.
MODELS: dict[str, tuple[Callable[[], LLMProvider], str]] = {
    "chatgpt-sol": (ChatGPTPlanProvider, "gpt-6.2-sol"),
    "claude-sonnet": (ClaudePlanProvider, "claude-sonnet-5-6"),
    "nemotron-ultra": (lambda: router(240), "nvidia/nemotron-3-ultra-550b-a55b:free"),
    "particle": (lambda: router(240), "particle-ai/particle-1:free"),
    "flint": (lambda: router(240), "recursive/flint-v1.1:free"),
    "qwen-4b-local": (lambda: OllamaProvider(OLLAMA, timeout_seconds=900), "qwen3.5:4b"),
}
COIN = "coin"
LINE_UP = (*MODELS, COIN)
THINK_OPEN = timedelta(hours=1)
THINK_CLOSED = timedelta(hours=4)  # nights and weekends; the plans have limits
ENOUGH = 30  # scored calls before a model is judged at all
# What the coin picks from: large, heavily traded US stocks. Written down so that it cannot be tuned.
LARGE = [
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "AVGO", "TSLA", "LLY", "JPM", "V", "MA", "UNH",
    "XOM", "COST", "WMT", "PG", "HD", "JNJ", "NFLX", "BAC", "ABBV", "CRM", "ORCL", "CVX", "KO", "MRK",
    "AMD", "PEP", "TMO", "LIN", "ACN", "ADBE", "MCD", "CSCO", "ABT", "WFC", "GE", "IBM", "TXN", "QCOM",
    "PM", "CAT", "INTU", "VZ", "DIS", "NOW", "AMGN", "ISRG", "PFE", "CMCSA", "NEE", "GS", "RTX", "SPGI",
    "LOW", "UNP", "HON", "BKNG", "T", "UBER", "AXP", "ELV", "COP", "SYK", "BLK", "MDT", "LMT", "PLTR",
    "TEAM", "NET", "DDOG", "COIN", "HOOD", "SOFI", "RKLB", "F", "GM", "BA", "NKE", "SBUX", "INTC", "MU",
    "DE",
]  # fmt: skip


class Racer(Watcher):
    """A watcher that is handed its news instead of fetching it."""

    def __init__(self, home: Path, name: str, news: Watcher, quotes: Callable[[str], Quote]) -> None:
        make = MODELS.get(name)
        made: Model | None = (make[0](), make[1]) if make else None
        super().__init__(
            home / name,
            choose_model=lambda: made,
            quote=quotes,
            audit=AuditLog(home / name),
            sources=news.sources,
        )
        self.name, self._news = name, news
        if self.state.last_thought is None and not self.items:
            self.state.on = self.state.trades = True

    def _collect(self, force: bool) -> int:
        self.sources = self._news.sources
        known = {i.id for i in self.items}
        # Its clock starts when it is handed over. One that comes while the model thinks is for next time.
        mine = {"seen_at": self._clock()}
        with self._news._lock:
            new: list[Item] = [i.model_copy(update=mine) for i in self._news.items if i.id not in known]
        with self._lock:
            self.items = [*self.items, *new][-6000:]
        return 0  # nothing worth writing to disk for on its own

    def _think(self) -> int:
        now, last = self._clock(), self.state.last_thought
        pause = THINK_OPEN if market_is_open("SPY", now) else THINK_CLOSED
        if last is not None and now - last < pause:
            return 0
        if self.name == COIN:
            self.state.last_thought = now
            return self._toss()
        if not self._news.items:
            return 0
        made = super()._think()
        if self.problem:
            log.info("%s: %s", self.name, self.problem)
        return made

    def _toss(self, chance: random.Random | None = None) -> int:
        """Three calls a round, like a model on a normal hour, from nothing but chance."""
        dice = chance or random.Random()
        running = {(c.symbol, c.direction) for c in self.calls if c.state in {"waiting", "open"}}
        made = 0
        for symbol in dice.sample(LARGE, 3):
            direction = "up" if dice.random() < 0.7 else "down"
            if (symbol, direction) in running:
                continue
            self.calls.append(
                Call(
                    id=uuid.uuid4().hex[:12], proof=[], pattern="A coin", symbol=symbol, benchmark="SPY",
                    direction=direction, days=dice.randint(1, 10), strength=dice.randint(1, 5),
                    why="Picked by chance", model=COIN, made_at=self._clock(),
                )
            )  # fmt: skip
            made += 1
        return made


def line(name: str, w: Watcher) -> dict[str, Any]:
    worth, yard = w.book.equity(), w.book.benchmark()
    r = w.record(w.calls)
    dropped = sum(c.state == "dropped" for c in w.calls)
    return {
        "name": name, "value": round(worth, 2), "against_spy": round(worth / yard - 1, 5),
        "calls": r["calls"], "scored": r["scored"], "right": r["right"], "edge": round(r["edge"], 5),
        "t": r["t"], "dropped": dropped, "holding": [p.symbol for p in w.book.positions],
        "trades": len(w.book.trades), "clues": len(w.clues), "stopped": w.book.stopped, "problem": w.problem,
    }  # fmt: skip


def saved_settings(home: Path) -> Settings:
    settings = with_stored_secrets(
        ensure_secret_key(Settings(_env_file=None, helix_data_dir=home / "news", helix_mode="paper")),
        ["SEC_EDGAR_USER_AGENT"],
    )
    assert settings.helix_mode == "paper" and not settings.alpaca_live_enabled
    return settings


def address(home: Path) -> None:
    """The SEC wants to know whom to write to. The person types it; it is encrypted and sent to the SEC only."""
    given = input("Email address for the SEC: ").strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", given):
        raise SystemExit("That does not look like an email address")
    settings = saved_settings(home)
    store = EncryptedSettingsStore(home / "news", settings.helix_secret_key.get_secret_value())
    store.set_secret("SEC_EDGAR_USER_AGENT", f"Skaith {given}")
    print("Saved. The race starts reading SEC filings within a minute or two.")


def build(home: Path) -> tuple[Watcher, More, dict[str, Racer]]:
    quotes = SharedQuotes()
    news = Watcher(home / "news", choose_model=lambda: None, quote=quotes, audit=AuditLog(home / "news"))
    voice = VoiceStudio(home)
    more = More(
        home / "news",
        settings=lambda: saved_settings(home),
        hear_sound=voice.hear_sound,
        hear_pcm=voice.hear,
        can_hear=lambda: voice.possible and voice.pack.state().status == "ready",
    )
    more.join(news)
    return news, more, {name: Racer(home, name, news, quotes) for name in LINE_UP}


def run(home: Path) -> None:
    stop = threading.Event()
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_: stop.set())
    home.mkdir(parents=True, exist_ok=True)
    lock = DeskLock(home)
    if not lock.acquire():
        raise SystemExit("This race is already running")
    news, more, racers = build(home)
    start = home / "START.json"
    if not start.exists():
        start.write_text(json.dumps({"at": datetime.now(UTC).isoformat(), "line_up": LINE_UP}))
        more.podcasts.switch(True)
    if json.loads(start.read_text())["line_up"] != list(LINE_UP):
        raise SystemExit("The line-up is not the one this race started with")
    more.start()
    first = threading.Event()

    def read() -> None:
        while not stop.is_set():
            try:
                more.refresh()  # the address may have been saved since
                if news._collect(False):
                    news._save()
            except Exception:
                log.exception("Reading failed")
            first.set()
            stop.wait(60)

    def race(w: Racer) -> None:
        first.wait()
        while not stop.is_set():
            try:
                w.round()
            except Exception:
                log.exception("%s failed", w.name)
            stop.wait(60 if market_is_open("SPY", datetime.now(UTC)) else 300)

    threads = [threading.Thread(target=read, name="news", daemon=True)]
    threads += [threading.Thread(target=race, args=(w,), name=n, daemon=True) for n, w in racers.items()]
    for t in threads:
        t.start()
    log.info("Racing: %s, %s sources", ", ".join(LINE_UP), len(news.sources))
    while not stop.wait(3600):
        with (home / "hourly.jsonl").open("a") as out:
            for name, w in racers.items():
                out.write(json.dumps({"at": datetime.now(UTC).isoformat(), **line(name, w)}) + "\n")
    more.stop()
    for w in racers.values():  # a model may be in the middle of an answer; what is done is kept
        w._save()
    lock.release()


def one(home: Path, name: str) -> Watcher:
    """A racer as it is on disk, to look at."""
    return Watcher(home / name, choose_model=lambda: None, quote=SharedQuotes(), audit=AuditLog(home))


def status(home: Path) -> None:
    began = json.loads((home / "START.json").read_text())["at"]
    news = one(home, "news")
    failing = [k for k, s in news.state.sources.items() if s.problem]
    print(f"Since {began[:16]} UTC. {len(news.items)} headlines from {len(news.state.sources)} sources, "
          f"{len(failing)} not answering. Simulated money, ${CAPITAL:,.0f} each.")  # fmt: skip
    print(f"{'':16}{'worth':>11}{'vs SPY':>9}{'calls':>7}{'scored':>8}{'right':>7}{'edge':>8}{'t':>7}  holds")
    for name in LINE_UP:
        r = line(name, one(home, name))
        print(f"{name:16}{r['value']:>11,.2f}{r['against_spy']:>+9.2%}{r['calls']:>7}{r['scored']:>8}{r['right']:>7}"
              f"{r['edge']:>+8.2%}{r['t']:>7}  {' '.join(r['holding'])}"
              + ("" if r["scored"] >= ENOUGH else f"  (judged from {ENOUGH} scored)"))  # fmt: skip


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    {"run": run, "status": status, "address": address}[sys.argv[1]](Path(sys.argv[2]).expanduser())
