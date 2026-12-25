"""Phase G: forward paper trading on live prices. Simulated money only; nobody can peek ahead.

  python -m trials.forward run HOME      host every space until stopped
  python -m trials.forward status HOME   one line per space

Each space has its own data folder and its own count of attempts, as if it were the only one in the
app. They share one price feed, so ten spaces ask the vendor no more often than one would.
"""

from __future__ import annotations

import json
import logging
import os
import signal
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from helix.api import services as services_module
from helix.api.services import AIChoice, DeskLock, Services
from helix.config import Settings
from helix.data.history import DataUnavailableError, HistoryStore, Quote, fetch_quote
from helix.missions.keeper import MissionKeeper
from helix.missions.models import ModelRef, NewMission, Team
from helix.research import search
from helix.research.spec import StrategySpec
from helix.spaces.desk import CreateSpace, SpaceLimits
from trials.arms import RandomPick, remember_ideas
from trials.more_models import CHATGPT, CLAUDE, FREE, key

GPT = ModelRef(provider="chatgpt_plan")
QWEN = ModelRef(provider="ollama", model="qwen3.5:4b")
SMALL = ModelRef(provider="ollama", model="qwen3.5:2b")
# name: (arm, style, lead, partner). Fixed at the start and never edited.
SPACES: dict[str, tuple[str, str, ModelRef | None, ModelRef | None]] = {
    "chatgpt-balanced": ("app", "balanced", GPT, None),
    "chatgpt-bold": ("app", "bold", GPT, None),
    "qwen4b-balanced": ("app", "balanced", QWEN, None),
    "qwen2b-balanced": ("app", "balanced", SMALL, None),
    "pair-balanced": ("app", "balanced", GPT, QWEN),
    "no-ai-balanced": ("app", "balanced", None, None),
    "no-ai-bold": ("app", "bold", None, None),
    "random-balanced": ("random", "balanced", None, None),
    "random-bold": ("random", "bold", None, None),
}
HOLDERS = {"hold-spy": "SPY", "hold-btc": "BTC/USD"}
GROUPS = {
    "chatgpt": ("chatgpt_plan", CHATGPT), "free": ("openrouter", FREE),
    "claude": ("claude_plan", CLAUDE),
}  # fmt: skip
if (chosen := os.environ.get("FORWARD_SET", "")) in GROUPS:  # own folder, start day, controls
    where, models = GROUPS[chosen]
    SPACES = {
        f"{name}-balanced": ("app", "balanced", ModelRef(provider=where, model=model), None)  # type: ignore[arg-type]
        for name, model in models.items()
        if name in os.environ.get("FORWARD_ONLY", name).split(",")
    }
    SPACES["no-ai-balanced"] = ("app", "balanced", None, None)
    HOLDERS = {"hold-spy": "SPY"}
IDLE: dict[str, str] = {}  # what unused money does; the app's own default otherwise
if os.environ.get("FORWARD_SET") == "core":  # idle money at work; rules in studies/idle_money
    SPACES = {
        "core-balanced": ("app", "balanced", None, None),
        "core-bold": ("app", "bold", None, None),
        "core-chatgpt": ("app", "balanced", GPT, None),
        "cash-balanced": ("app", "balanced", None, None),
    }
    IDLE = {**dict.fromkeys(SPACES, "core"), "cash-balanced": "cash"}
    HOLDERS = {"hold-spy": "SPY", "core-alone": "core"}
if os.environ.get("FORWARD_SET") == "stocks":  # rules in studies/forward_stocks
    SPACES = {
        "stocks-no-ai": ("app", "balanced", None, None),
        "stocks-random": ("random", "balanced", None, None),
        "stocks-chatgpt": ("app", "balanced", GPT, None),
    }
    IDLE = dict.fromkeys(SPACES, "stocks")
    HOLDERS = {"hold-spy": "SPY"}
CAPITAL = 1000.0
TICK_SECONDS = 60.0
log = logging.getLogger("trial.forward")


class SharedQuotes:
    """One request per symbol and 40 seconds, whoever asks."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seen: dict[str, tuple[float, Quote | None]] = {}

    def __call__(self, symbol: str) -> Quote:
        with self._lock:
            at, quote = self._seen.get(symbol, (0.0, None))
            if time.monotonic() - at > 40 or not at:
                try:
                    quote = fetch_quote(symbol)
                except DataUnavailableError:
                    quote = None
                self._seen[symbol] = (time.monotonic(), quote)
        if quote is None:
            raise DataUnavailableError(f"No quote for {symbol}")
        return quote


def boot(home: Path, name: str, history: HistoryStore, quotes: SharedQuotes) -> Services:
    arm = SPACES[name][0] if name in SPACES else "app"
    services_module.MissionKeeper = {"app": MissionKeeper, "random": RandomPick}[arm]
    needs_key = name in SPACES and SPACES[name][2] and SPACES[name][2].provider == "openrouter"
    extra: dict[str, Any] = {}
    if needs_key:
        extra = {"openrouter_api_key": key(), "llm_daily_budget_usd": 1.0}
    svc = Services(
        Settings(_env_file=None, helix_data_dir=home / name, helix_mode="paper", **extra)
    )
    assert svc.settings.helix_mode == "paper" and not svc.settings.alpaca_live_enabled
    svc.history = svc.lab.history = svc.desk.history = history
    svc.desk._quote = quotes
    if name in SPACES and SPACES[name][2] is None:
        svc.preferences.update(ai=AIChoice(provider="builtin"))
    return svc


def open_space(name: str, svc: Services) -> None:
    if name in HOLDERS:
        if not svc.desk.list_spaces():
            symbol = HOLDERS[name]
            if symbol == "core":
                from helix.missions import core  # not in the versions that older sets froze

                spec = core.spec("balanced")
            else:
                spec = StrategySpec.model_validate({
                    "name": f"Hold {symbol}", "universe": [symbol], "benchmark": symbol,
                    "signal": {"kind": "allocation"},
                })  # fmt: skip
            limits = SpaceLimits(max_drawdown=0.9, max_daily_loss=0.9, auto_restart=False)
            svc.desk.create(CreateSpace(name=name, capital=CAPITAL, limits=limits), spec)
        return
    if not svc.missions.list_missions():
        _, style, lead, partner = SPACES[name]
        idle = {"idle_money": IDLE[name]} if name in IDLE else {}
        svc.missions.create(NewMission(
            name=name, capital=CAPITAL, style=style, team=Team(lead=lead, partner=partner), **idle,
        ))  # type: ignore[arg-type]  # fmt: skip


def look(name: str, svc: Services) -> dict[str, Any]:
    if name in HOLDERS:
        s = svc.desk.list_spaces()[0]
        return {"space": name, "value": round(s.value(), 4), "status": s.status,
                "holds": {k: h.quantity for k, h in s.holdings.items()}}  # fmt: skip
    m = svc.missions.list_missions()[0]
    spaces = [svc.desk.get(s.space_id) for s in m.sleeves]
    return {
        "space": name, "value": round(m.cash + sum(s.value() for s in spaces), 4),
        "status": m.status, "cash": round(m.cash + sum(s.cash for s in spaces), 4),
        "rounds": len(m.cycles), "strategies": [s.name for s in m.sleeves],
        "ai_cost": m.ai_cost, "error": svc.desk.last_error,
    }  # fmt: skip


def write(home: Path, file: str, row: dict[str, Any]) -> None:
    stamp = datetime.now(tz=UTC).isoformat(timespec="seconds")
    with (home / file).open("a") as f:
        f.write(json.dumps({"at": stamp, **row}, default=str) + "\n")


def run(home: Path) -> None:
    home.mkdir(parents=True, exist_ok=True)
    lock = DeskLock(home)
    if not lock.acquire():
        sys.exit("The forward test is already running")
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(name)s %(message)s")
    search.propose = remember_ideas(search.propose)
    RandomPick.draw = np.random.default_rng(20261222)
    beat = home / "heartbeat"
    if beat.exists():
        away = datetime.now(tz=UTC) - datetime.fromisoformat(beat.read_text())
        write(home, "outages.jsonl", {"minutes": round(away / timedelta(minutes=1), 1)})
    history, quotes = HistoryStore(home / "shared"), SharedQuotes()
    names = [*SPACES, *HOLDERS]
    running = {n: boot(home, n, history, quotes) for n in names}
    for svc in running.values():
        svc.missions.start()
    write(home, "events.jsonl", {"event": "started", "pid": os.getpid(), "spaces": names})
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    waiting = list(HOLDERS) + list(SPACES)
    last_hour, last = "", datetime.now(tz=UTC)
    while not stop.is_set():
        now = datetime.now(tz=UTC)
        if now - last > timedelta(minutes=5):  # the computer slept
            minutes = round((now - last) / timedelta(minutes=1), 1)
            write(home, "outages.jsonl", {"minutes": minutes, "asleep": True})
        last = now
        # One newcomer at a time: nine first rounds at once would starve the local models.
        if waiting and not any(
            j.status in {"queued", "running"} for v in running.values() for j in v.jobs.list_jobs()
        ):
            open_space(waiting[0], running[waiting.pop(0)])
        for name, svc in running.items():
            try:
                svc.desk.tick()
            except Exception as exc:
                log.exception("%s", name)
                write(home, "events.jsonl", {"event": "error", "space": name, "what": repr(exc)})
        beat.write_text(datetime.now(tz=UTC).isoformat())
        if (hour := now.strftime("%Y-%m-%dT%H")) != last_hour:
            last_hour = hour
            for name, svc in running.items():
                if name not in waiting:
                    write(home, "snapshots.jsonl", look(name, svc))
        stop.wait(TICK_SECONDS)
    for name, svc in running.items():
        if name not in waiting:
            write(home, "snapshots.jsonl", look(name, svc))
        svc.jobs.shutdown()
    write(home, "events.jsonl", {"event": "stopped"})


def status(home: Path) -> None:
    latest: dict[str, dict[str, Any]] = {}
    for line in (home / "snapshots.jsonl").read_text().splitlines():
        row = json.loads(line)
        latest[row["space"]] = row
    print("heartbeat", (home / "heartbeat").read_text())
    for name, row in latest.items():
        print(f"{name:18} ${row['value']:>9,.2f} {row['status']:8} {row.get('strategies', '')}")


if __name__ == "__main__":
    {"run": run, "status": status}[sys.argv[1]](Path(sys.argv[2]).expanduser())
