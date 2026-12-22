"""Time machine: runs a whole AI space through the past with the shipped keeper, desk and lab.

What is swapped: the clock, the price feed (closed sessions only), the quote feed, and the random
seed. What is sped up without changing results: the inner backtest loop (see fast.py), panel
preparation, and flushing files to disk. Everything that decides anything is the app's own code.

Ticks per trading day: the open, two points inside the day's range, just before the close, and after
the close when the app decides. The day's low comes first on a down day and second on an up day.
"""

from __future__ import annotations

import bisect
import os
import pickle
import shutil
import tempfile
import time
import uuid as real_uuid
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock_time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import polars as pl
from helix.audit.log import AuditLog
from helix.backtest import engine
from helix.data.history import MARKET_CLOSE, NEW_YORK, DataUnavailableError, Quote, is_crypto
from helix.features import panel as panel_module
from helix.missions import keeper as keeper_module
from helix.missions.keeper import MissionKeeper
from helix.missions.models import Cycle, MarketResult, Mission, NewMission, Team
from helix.missions.odds import Track
from helix.notify import NotificationCenter
from helix.research import evidence, search
from helix.research.evidence import EvidenceLab
from helix.research.search import SearchResult, StrategySearch
from helix.risk.kill_switch import KillSwitch
from helix.spaces import desk as desk_module
from helix.spaces import review as review_module
from helix.spaces.desk import DESK_LIMITS, PaperDesk
from helix.spaces.review import LossReviewer
from helix.validation import trials as trials_module
from pydantic import BaseModel

from trials import fast
from trials.data import MARKETS, frame
from trials.world import WalledHistory

Frames = Callable[[str], pl.DataFrame]
_full: OrderedDict[tuple[Any, ...], Any] = OrderedDict()
_cuts: OrderedDict[tuple[Any, ...], Any] = OrderedDict()
_runs: OrderedDict[tuple[Any, ...], Any] = OrderedDict()
_specs: dict[str, Any] = {}


# -- speed-ups that leave every number alone ------------------------------------------------------


def _keep(book: OrderedDict[Any, Any], key: Any, limit: int, make: Callable[[], Any]) -> Any:
    if key in book:
        book.move_to_end(key)
        return book[key]
    book[key] = make()
    while len(book) > limit:
        book.popitem(last=False)
    return book[key]


class Panels:
    """Prepares each symbol set once over all history, then hands out copies cut at a date.

    Indicators are always computed on the cut copy, so nothing after the cut can reach a decision.
    """

    def __init__(self, frames: Frames, token: str) -> None:
        self.frames, self.token = frames, token
        self.shipped = engine.prepare_panel

    def __call__(self, bars: pl.DataFrame, config: Any) -> Any:
        symbols = tuple(sorted(bars["symbol"].unique().to_list()))
        last = bars["event_time"].max()
        key = (self.token, symbols)

        def build() -> Any:
            whole = pl.concat([self.frames(s) for s in symbols]).sort(["event_time", "symbol"])
            return self.shipped(whole, config)

        full = _keep(_full, key, 40, build)
        n = bisect.bisect_right(full.timestamps, last)

        def cut() -> Any:
            return replace(
                full, timestamps=full.timestamps[:n], opens=full.opens[:n], highs=full.highs[:n],
                lows=full.lows[:n], closes=full.closes[:n], volumes=full.volumes[:n],
                sigmas=full.sigmas[:n], advs=full.advs[:n], filled={}, cache={},
            )  # fmt: skip

        return _keep(_cuts, (*key, n), 14, cut)


class MemoryTrials(trials_module.TrialRegistry):
    """The shipped registry re-reads its whole file for every idea. This one remembers it."""

    def __init__(self, audit_dir: Path) -> None:
        super().__init__(audit_dir)
        self._rows: list[Any] = []

    def log_trial(self, **kw: Any) -> Any:
        self._rows.append(super().log_trial(**kw))
        return self._rows[-1]

    def load_trials(self, strategy_family: str | None = None) -> list[Any]:
        return [r for r in self._rows if strategy_family in (None, r.strategy_family)]


def _once(name: str, fn: Callable[..., Any]) -> Callable[..., Any]:
    """Remember results per strategy and data cut."""

    def wrapped(run: Any, *args: Any, **kw: Any) -> Any:
        body = run.returns if hasattr(run, "returns") else run
        key = (name, body.tobytes(), run.weights.tobytes() if hasattr(run, "weights") else b"")
        return _keep(_runs, (name, hash(key), body.size), 40, lambda: fn(run, *args, **kw))

    return wrapped


_shipped = SimpleNamespace(
    timing=evidence.timing_test, monte=evidence.block_bootstrap_monte_carlo, propose=search.propose
)


def _simulate(spec: Any, panel: Any, **kw: Any) -> Any:
    if kw.get("start") is not None:
        return fast.simulate(spec, panel, **kw)
    key = ("run", spec.fingerprint(), id(panel), str(sorted(kw)))
    return _keep(_runs, key, 40, lambda: (panel, fast.SHIPPED(spec, panel, **kw)))[1]


def _propose(symbols: list[str], benchmark: str, rng: Any) -> Any:
    spec = _shipped.propose(symbols, benchmark, rng)
    _specs[spec.fingerprint()] = spec
    return spec


def _copy(self: Any, *, update: Any = None, deep: bool = False) -> Any:
    """Deep copies through pickle: the same independent copy, several times faster."""
    if deep and not update:
        return pickle.loads(pickle.dumps(self, -1))
    return BaseModel.model_copy(self, update=update, deep=deep)


def _install(panels: Panels, seed: int) -> None:
    os.fsync = lambda _fd: None  # type: ignore[assignment]
    for module in (evidence, search, desk_module, review_module):
        module.prepare_panel = panels  # type: ignore[attr-defined]
    for module in (evidence, search, review_module):
        module.simulate = _simulate  # type: ignore[attr-defined]
    evidence.timing_test = _once("timing", _shipped.timing)
    evidence.block_bootstrap_monte_carlo = _once("monte", _shipped.monte)
    evidence.TrialRegistry = MemoryTrials
    search.propose = _propose
    panel_module._smooth = fast.smooth
    for model in (desk_module.Space, Mission, Cycle):
        model.model_copy = _copy  # type: ignore[method-assign]
    rng = np.random.default_rng(seed)
    keeper_module.uuid = SimpleNamespace(  # type: ignore[assignment]
        uuid4=lambda: real_uuid.UUID(bytes=rng.bytes(16), version=4)
    )


# -- the comparison arms --------------------------------------------------------------------------


class NoChecks(MissionKeeper):
    """Always funds the first-placed idea."""

    def _verdict(self, m: Mission, market: Any, result: SearchResult) -> MarketResult:
        out = super()._verdict(m, market, result)
        if out.passed or out.run_id is None:
            return out
        trial = result.rehearsal
        if trial is None:
            return out
        self._store_track(str(out.run_id), Track(trial.dates, trial.returns))
        return out.model_copy(update={"passed": True, "reason": "No checks"})


class RandomPick(MissionKeeper):
    """Funds one of the tried ideas at random, whatever the search or the checks say."""

    draw = np.random.default_rng(0)

    def _verdict(self, m: Mission, market: Any, result: SearchResult) -> MarketResult:
        out = super()._verdict(m, market, result)
        books = {s.fingerprint(): s for s in keeper_module.textbook(market)}
        row = result.attempts[int(self.draw.integers(len(result.attempts)))]
        spec = _specs.get(row["fingerprint"]) or books[row["fingerprint"]]
        report, run = self.lab.evaluate(spec), self.lab.returns_of(spec)
        self._store_track(report.id, Track(run.dates, [float(x) for x in run.returns]))
        return out.model_copy(update={
            "winner": row["name"], "author": row["author"], "fingerprint": row["fingerprint"],
            "run_id": report.id, "grade": report.verdict.grade, "passed": True,
            "reason": "Picked at random",
        })  # fmt: skip


ARMS: dict[str, type[MissionKeeper]] = {
    "app": MissionKeeper, "no_checks": NoChecks, "random": RandomPick,
}  # fmt: skip


# -- the replay -----------------------------------------------------------------------------------


@dataclass
class Plan:
    """One run. Everything needed to repeat it."""

    start: date
    years: float = 2.0
    arm: str = "app"
    style: str = "balanced"
    capital: float = 1000.0
    floor: float = 0.10
    markets: list[str] = field(default_factory=lambda: list(MARKETS))
    seed: int = 1
    inside_day: bool = True  # visit the day's high and low, not only the open and close
    cost_factor: float = 1.0  # what trades really cost, against what the app expects
    late_days: int = 0  # decide on prices this many days old
    team: str = "none"


class Tape:
    """Quotes as they would have looked at a moment of the day."""

    def __init__(self, frames: Frames, symbols: list[str], inside_day: bool) -> None:
        self.rows: dict[str, dict[date, tuple[float, ...]]] = {}
        self.inside = inside_day
        for s in symbols:
            f = frames(s)
            cols = [f[c].to_list() for c in ("open", "high", "low", "close")]
            days = [d.date() for d in f["event_time"].to_list()]
            self.rows[s] = dict(zip(days, zip(*cols, strict=True), strict=True))

    def at(self, symbol: str, now: datetime) -> Quote:
        coin = is_crypto(symbol)
        local = now if coin else now.astimezone(NEW_YORK)
        day = local.date()
        if coin:
            part = (local.hour * 60 + local.minute) / 1439
        else:
            minutes = (local.hour - 9) * 60 + local.minute - 30
            part = minutes / 389
        rows = self.rows[symbol]
        if part < 0 or day not in rows:  # before the open, or a holiday: the last close stands
            for back in range(0 if part >= 0 and day in rows else 1, 12):
                past = day - timedelta(days=back)
                if past in rows:
                    end = datetime.combine(past, MARKET_CLOSE, NEW_YORK).astimezone(UTC)
                    return Quote(symbol, rows[past][3], end, "replay")
            raise DataUnavailableError(f"No quote for {symbol}")
        o, h, lo, c = rows[day]
        if part >= 1:
            end = datetime.combine(day, MARKET_CLOSE, NEW_YORK).astimezone(UTC)
            return Quote(symbol, c, now if coin else end, "replay")
        path = [o, lo, h, c] if c >= o else [o, h, lo, c]
        if not self.inside:
            path = [o, o + (c - o) / 3, o + (c - o) * 2 / 3, c]
        price = float(np.interp(part, [0, 1 / 3, 2 / 3, 1], path))
        return Quote(symbol, price, now, "replay")


class Replay:
    """The app's own services, wired as `helix.api.services` does it, on a fake clock."""

    def __init__(
        self, plan: Plan, *, frames: Frames = frame, token: str = "real",
        team: list[Any] | None = None,
    ) -> None:  # fmt: skip
        self.plan, self.now = plan, datetime.combine(plan.start, clock_time(14, 0), UTC)
        self.dir = Path(tempfile.mkdtemp(prefix="trial-"))
        _install(Panels(frames, token), plan.seed)
        RandomPick.draw = np.random.default_rng([plan.seed, 77])
        self.models = team or []
        wanted = [s for m in plan.markets for s in MARKETS[m]]
        first = {s: frames(s)["event_time"][0] for s in dict.fromkeys(["SPY", "BTC/USD", *wanted])}
        self.tape = Tape(frames, list(first), plan.inside_day)
        self.coins = "crypto" in plan.markets and all(
            first[s] < self.now + timedelta(days=365 * plan.years) for s in MARKETS["crypto"]
        )
        self.sessions = {d for d in self.tape.rows["SPY"]}
        clock = lambda: self.now  # noqa: E731
        late = timedelta(days=plan.late_days)
        history = WalledHistory(self.dir, frames, lambda: self.now - late)
        desk_module.cost_model_for = lambda spec: evidence.scale_costs(  # type: ignore[assignment]
            evidence.cost_model_for(spec), plan.cost_factor
        )
        audit = AuditLog(self.dir)
        kill = KillSwitch(self.dir, audit_log=audit)
        notices = NotificationCenter(self.dir, clock=clock)
        self.lab = EvidenceLab(self.dir, history)
        self.reviews: list[str] = []
        self.desk = PaperDesk(
            self.dir, history=history, lab=self.lab, audit=audit, kill_switch=kill,
            limits=lambda: DESK_LIMITS, notices=notices, on_halt=self.reviews.append,
            quote=lambda s: self.tape.at(s, self.now), clock=clock,
        )  # fmt: skip
        self.reviewer = LossReviewer(
            self.dir, desk=self.desk, lab=self.lab, audit=audit, notices=notices,
            choose_provider=lambda: self.models[0] if self.models else None,
        )  # fmt: skip
        self.rounds: list[str] = []
        self.keeper = ARMS[plan.arm](
            self.dir, desk=self.desk, lab=self.lab, search=StrategySearch(self.dir, self.lab),
            audit=audit, notices=notices, kill_switch=kill, assemble=lambda _t: self.models,
            lessons=lambda: self.reviewer.lessons(8), launch=self._launch,
        )  # fmt: skip
        self.desk.ledgers = self.keeper.ledgers
        self.desk.after_tick.append(self.keeper.tick)
        self.history = history

    def _launch(self, mission_id: str) -> Callable[[], bool]:
        self.rounds.append(mission_id)
        return lambda: True

    def _tick(self, when: datetime) -> None:
        self.now = when
        self.desk.tick()
        while self.reviews:
            try:
                self.reviewer.run(self.reviews.pop(0), lambda _f, _t: None)
            except (KeyError, ValueError):
                continue
        while self.rounds:
            self.keeper.run_cycle(self.rounds.pop(0), lambda _f, _t: None)

    def _moments(self, day: date) -> list[datetime]:
        def ny(h: int, m: int) -> datetime:
            return datetime.combine(day, clock_time(h, m), NEW_YORK).astimezone(UTC)

        def z(h: int, m: int) -> datetime:
            return datetime.combine(day, clock_time(h, m), UTC)

        out = [z(0, 6), z(0, 8), z(8, 0)] if self.coins else []
        if day in self.sessions:
            out += [ny(9, 31), ny(11, 40), ny(13, 50), ny(15, 59), ny(16, 25)]
        elif self.coins:
            out += [z(16, 0)]
        return sorted(out)

    def run(self) -> dict[str, Any]:
        p, t0 = self.plan, time.perf_counter()
        body = NewMission(
            name="Trial", capital=p.capital, style=p.style, markets=p.markets, floor=p.floor,
            team=Team(),
        )  # type: ignore[arg-type]  # fmt: skip
        mid = self.keeper.create(body).id
        while self.rounds:
            self.keeper.run_cycle(self.rounds.pop(0), lambda _f, _t: None)
        days: list[str] = []
        value: list[float] = []
        invested: list[float] = []
        broken = 0
        seen: dict[str, Any] = {}
        day, last = p.start, p.start + timedelta(days=round(365.25 * p.years))
        end = max(self.sessions)
        while day <= min(last, end):
            for when in self._moments(day):
                if when <= self.now and day == p.start:
                    continue
                m = self.keeper._missions[mid]
                idle = not m.sleeves and not m.plan and mid not in self.keeper._live
                if idle and m.next_cycle_at and when < m.next_cycle_at and when.hour != 21:
                    continue  # all cash and nothing due: a tick would change nothing
                self._tick(when)
            if day in self.sessions:
                m = self.keeper._missions[mid]
                spaces = [self.desk._spaces[s.space_id] for s in m.sleeves]
                worth = m.cash + sum(s.value() for s in spaces)
                held = sum(
                    h.quantity * s.prices.get(k, h.average_price)
                    for s in spaces for k, h in s.holdings.items()
                )  # fmt: skip
                broken += (
                    m.cash < -1e-6 or any(s.cash < -1e-6 for s in spaces)
                    or held > worth * 1.0001
                    or any(h.quantity <= 0 for s in spaces for h in s.holdings.values())
                )  # fmt: skip
                days.append(day.isoformat())
                value.append(round(worth, 4))
                invested.append(round(held / worth, 4) if worth > 0 else 0.0)
                for s in spaces:
                    seen[s.id] = s
                if m.status == "dead" and not m.sleeves:
                    break
            day += timedelta(days=1)
        m = self.keeper.get(mid)
        fills = [f for s in seen.values() for f in s.fills]
        odds = next((c.odds for c in m.cycles if c.odds), None)
        first_funded = min((s.created_at for s in seen.values()), default=None)
        out = {
            "plan": {**p.__dict__, "start": p.start.isoformat()},
            "days": days, "value": value, "invested": invested,
            "status": m.status, "end_reason": m.end_reason,
            "rounds": sum(1 for e in m.events if e.kind == "decision" and "Put $" not in e.text),
            "first_funded": first_funded.date().isoformat() if first_funded else None,
            "sleeves": [
                {"name": s.spec.name, "market": s.name.split(":")[0], "grade": s.grade,
                 "capital": s.capital, "opened": s.created_at.date().isoformat(),
                 "symbols": s.spec.universe, "worth": round(s.value(), 2),
                 "status": s.status, "reason": s.status_reason}
                for s in seen.values()
            ],
            "costs": round(sum(f.cost for f in fills), 4),
            "traded": round(sum(f.quantity * f.price for f in fills), 2), "fills": len(fills),
            "refused": sum("refused" in e.text for s in seen.values() for e in s.events),
            "books_broken": broken,
            "odds": odds.model_dump(exclude={"fan"}) if odds else None,
            "notes": [n for c in m.cycles[:2] for n in c.notes][:6],
            "ai_cost": m.ai_cost, "desk_error": self.desk.last_error,
            "seconds": round(time.perf_counter() - t0, 1),
        }  # fmt: skip
        shutil.rmtree(self.dir, ignore_errors=True)
        return out
