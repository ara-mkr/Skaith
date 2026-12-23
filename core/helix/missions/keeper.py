"""Runs every AI space: the money, the rounds of thinking, and the shutdown."""

from __future__ import annotations

import json
import logging
import math
import threading
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from helix.ai.budget import response_cost
from helix.ai.copilot import ProviderChoice, market_snapshot, summarise_report
from helix.ai.providers.base import LLMResponse
from helix.audit.log import AuditLog
from helix.data.history import CorporateAction, DataUnavailableError
from helix.execution.live_gate import LiveTradingLockedError
from helix.fsio import atomic_write_text
from helix.missions import authors, core
from helix.missions.authors import MARKETS, Written, judge, textbook, write_together
from helix.missions.models import (
    MAX_CAPITAL,
    SMALLEST_ORDER,
    STYLES,
    Cycle,
    Idea,
    MarketId,
    MarketResult,
    Mission,
    NewMission,
    Planned,
    Retired,
    Sleeve,
    Team,
)
from helix.missions.odds import Track, align, risk_weights, year_ahead
from helix.notify import NotificationCenter
from helix.research.catalog import CATALOG
from helix.research.evidence import EvidenceLab
from helix.research.search import Entry, SearchGoal, SearchResult, StrategySearch
from helix.research.spec import StrategySpec
from helix.risk.kill_switch import KillSwitch
from helix.spaces.desk import (
    SOLD_BY_USER,
    CreateSpace,
    EquityPoint,
    Ledger,
    PaperDesk,
    Space,
    thin_points,
)
from helix.spaces.venue import VenueError, VenueId

logger = logging.getLogger(__name__)
YARDSTICK = "SPY"
CADENCE = timedelta(days=7)
RETRY = timedelta(hours=1)  # after a round that could test nothing, usually for lack of prices
BETTER_THAN_LUCK = 0.5
RUNNERS_UP = 3
ATTEMPTS = 24  # per market and round
MIN_SLEEVE = 10.0
SMALL_POT = 50.0  # a pot below this may split into shares as small as two orders
_POINT_EVERY = timedelta(minutes=5)
_REVIEW_PATIENCE = timedelta(hours=1)
_KEEP_CYCLES = 40
_KEEP_IDEAS = 4  # rounds whose full idea list is kept
_PASSING = {"promising", "strong"}

Reporter = Callable[[float, str], None]


class MissionKeeper:
    """Owns all AI spaces. `tick` is called by the desk after each of its own updates."""

    def __init__(
        self,
        data_dir: Path,
        *,
        desk: PaperDesk,
        lab: EvidenceLab,
        search: StrategySearch,
        audit: AuditLog,
        notices: NotificationCenter,
        kill_switch: KillSwitch,
        assemble: Callable[[Team], list[ProviderChoice]],
        within_budget: Callable[[ProviderChoice], bool] = lambda _c: True,
        lessons: Callable[[], list[dict[str, Any]]] = list,
        launch: Callable[[str], Callable[[], bool]] | None = None,
        attempts: int = ATTEMPTS,
    ) -> None:
        self.dir = Path(data_dir) / "missions"
        self.desk = desk
        self.lab = lab
        self.search = search
        self.audit = audit
        self.notices = notices
        self.kill_switch = kill_switch
        self._assemble = assemble
        self._within_budget = within_budget
        self._lessons = lessons
        self._launch = launch
        self._attempts = attempts
        self._lock = threading.RLock()
        self._live: dict[str, Cycle] = {}  # rounds in progress, for the screen
        self._stage: dict[str, str] = {}
        self._active: dict[str, Callable[[], bool]] = {}  # is the background job still there?
        self._missions: dict[str, Mission] = {}
        if self.dir.exists():
            for path in self.dir.glob("ms-*.json"):
                try:
                    m = Mission.model_validate_json(path.read_text(encoding="utf-8"))
                    self._missions[m.id] = m
                except (OSError, ValueError):
                    logger.exception("AI space file %s could not be read and was left alone", path)

    def _save(self, m: Mission) -> None:
        atomic_write_text(self.dir / f"{m.id}.json", m.model_dump_json())

    def _own(self, mission_id: str) -> Mission:
        if mission_id not in self._missions:
            raise KeyError(f"No such AI space: {mission_id}")
        return self._missions[mission_id]

    def start(self) -> None:
        """Tidy up after a crash. Only the process that owns the data folder may call this."""
        self._drop_orphans()

    def _drop_orphans(self) -> None:
        """Remove sleeves the pot does not know about: the app died before their money left it."""
        if len(self._missions) != len(list(self.dir.glob("ms-*.json"))):
            return
        known = {s.space_id for m in self._missions.values() for s in m.sleeves}
        for space in self.desk.list_spaces():
            if space.mission_id is not None and space.id not in known:
                self.desk.pause(space.id)
                self.desk.delete(space.id)

    def get(self, mission_id: str) -> Mission:
        with self._lock:
            return self._own(mission_id).model_copy(deep=True)

    def list_missions(self) -> list[Mission]:
        with self._lock:
            rows = sorted(self._missions.values(), key=lambda m: m.created_at, reverse=True)
            return [m.model_copy(deep=True) for m in rows]

    def thinking(self, mission_id: str) -> tuple[str, Cycle] | None:
        """The round in progress, if there is one."""
        with self._lock:
            cycle = self._live.get(mission_id)
            if cycle is None:
                return None
            return self._stage.get(mission_id, "Starting"), cycle.model_copy(deep=True)

    def ledgers(self) -> list[Ledger]:
        """Books of all AI spaces, for the desk's combined totals."""
        today = self.desk.now().date().isoformat()
        return [
            Ledger(
                capital=m.capital,
                value=m.value,
                cash=m.cash,
                day_pnl=m.value - m.day_start if m.day == today else 0.0,
                equity=m.equity,
                running=m.status == "alive",
            )
            for m in self.list_missions()
        ]

    def promised(self, venue: VenueId) -> float:
        """Broker cash that running AI spaces hold but have not put to work yet."""
        with self._lock:
            return sum(
                m.cash
                for m in self._missions.values()
                if m.venue == venue and m.status in {"alive", "paused"}
            )

    def _check_cash(self, venue: VenueId, needed: float) -> None:
        """Refuse to count on money that is not in the broker account."""
        try:
            free = self.desk.free_cash(venue)
        except (VenueError, LiveTradingLockedError) as exc:
            raise ValueError(str(exc)) from exc
        if needed > free + 0.005:
            raise ValueError(f"The broker account has ${max(free, 0):,.2f} free")

    def create(self, body: NewMission, *, consented: bool = False) -> Mission:
        """Start an AI space. `consented` is set only by `helix.missions.real.open_real`."""
        real = body.venue == "broker_live"
        if real and not consented:
            raise LiveTradingLockedError("Real money needs your consent first")
        most = min(MAX_CAPITAL, self.desk.largest_order())
        if body.capital > most:
            raise ValueError(
                f"An AI space can start with at most ${f'{most:,.2f}'.removesuffix('.00')}. "
                "The app refuses any single order above that."
            )
        if body.venue != "simulated":
            self._check_cash(body.venue, body.capital)
        now = self.desk.now()
        m = Mission(
            id=f"ms-{uuid.uuid4().hex[:10]}",
            name=body.name,
            capital=body.capital,
            cash=body.capital,
            floor=body.floor,
            style=body.style,
            markets=body.markets,
            team=body.team,
            idle_money=body.idle_money,
            venue=body.venue,
            created_at=now,
            next_cycle_at=now,
            peak=body.capital,
            value=body.capital,
            day=now.date().isoformat(),
            day_start=body.capital,
        )
        m.log(
            now,
            "info",
            f"Started with ${body.capital:,.2f}{' of REAL money at your broker' if real else ''}. "
            f"Shuts down for good at ${m.floor_value:,.2f}",
        )
        with self._lock:
            self._missions[m.id] = m
            self._save(m)
        self._record(
            "ai_space_created",
            m,
            {"capital": m.capital, "style": m.style, "venue": m.venue, "accepted_risk": consented},
        )
        self._begin(m.id)
        return self.get(m.id)

    def _begin(self, mission_id: str) -> bool:
        """Start a round in the background unless one is already running."""
        with self._lock:
            m = self._own(mission_id)
            if mission_id in self._live or m.status != "alive" or self._launch is None:
                return False
            self._live[mission_id] = Cycle(
                id=uuid.uuid4().hex[:8], at=self.desk.now(), trigger=m.next_trigger, models=[]
            )
            self._stage[mission_id] = "Waiting for its turn"
        try:
            active = self._launch(mission_id)
        except Exception:
            self._finish_live(mission_id)
            raise
        with self._lock:
            self._active[mission_id] = active
        return True

    def _clear_lost(self, m: Mission, now: datetime) -> None:
        """Forget a round whose job was cancelled before it could start."""
        active = self._active.get(m.id)
        if m.id in self._live and active is not None and not active():
            self._finish_live(m.id)
            m.next_cycle_at = now + timedelta(hours=1)

    def think_now(self, mission_id: str) -> Mission:
        with self._lock:
            m = self._own(mission_id)
            if m.status != "alive":
                raise ValueError("This space is not running")
            if mission_id in self._live:
                raise ValueError("It is already thinking")
            m.next_trigger = "asked"
        self._begin(mission_id)
        return self.get(mission_id)

    def pause(self, mission_id: str) -> Mission:
        with self._lock:
            m = self._own(mission_id)
            if m.status == "alive":
                m.status, m.plan = "paused", []
                for s in m.sleeves:
                    self.desk.pause(s.space_id)
                m.log(self.desk.now(), "info", "Paused by you. Holdings are unchanged")
                self._save(m)
            return m.model_copy(deep=True)

    def resume(self, mission_id: str) -> Mission:
        with self._lock:
            m = self._own(mission_id)
            if m.status == "dead":
                raise ValueError("This space was shut down for good. Start a new one instead")
            if m.status == "cashed_out" and m.venue != "simulated":
                self._check_cash(m.venue, m.cash)  # the user may have spent it meanwhile
            if m.status != "alive":
                now = self.desk.now()
                if m.status == "paused":
                    for s in m.sleeves:
                        if self.desk.get(s.space_id).status == "paused":
                            self.desk.resume(s.space_id)
                if m.status == "cashed_out" or not m.strategies:
                    m.next_cycle_at = now  # its strategies are gone or being sold: start afresh
                m.status, m.next_cycle_at = "alive", m.next_cycle_at or now
                m.log(now, "info", "Running again")
                self._save(m)
            return m.model_copy(deep=True)

    def cash_out(self, mission_id: str) -> Mission:
        """Sell everything and stop. Unlike a shutdown this can be undone."""
        with self._lock:
            m = self._own(mission_id)
            if m.status != "dead":
                m.status, m.plan = "cashed_out", []
                self._sell_all(m, SOLD_BY_USER)
                m.log(self.desk.now(), "info", "Selling everything, as you asked")
                self._save(m)
            return m.model_copy(deep=True)

    def set_team(self, mission_id: str, team: Team) -> Mission:
        with self._lock:
            m = self._own(mission_id)
            m.team = team
            m.log(self.desk.now(), "info", "Its models were changed. They take over next round")
            self._save(m)
            return m.model_copy(deep=True)

    def delete(self, mission_id: str) -> None:
        with self._lock:
            m = self._own(mission_id)
            if m.status == "alive":
                raise ValueError("Cash it out before removing it")
            if m.sleeves:
                raise ValueError("It is still selling its holdings. Remove it when that is done")
            path = self.dir / f"{mission_id}.json"
            if path.exists():
                path.rename(self.dir / f"closed-{mission_id}.json")
            del self._missions[mission_id]
        self._record("ai_space_removed", m, {"value": round(m.value, 2)})

    def _sell_all(self, m: Mission, reason: str) -> None:
        for s in m.sleeves:
            space = self.desk.get(s.space_id)
            if space.status != "halted" or (space.holdings and not space.orders):
                self.desk.liquidate(s.space_id, reason)

    def tick(self, now: datetime) -> None:
        """Update values, collect cash from closed sleeves, fund decisions, end what is over."""
        ids = [m.id for m in self.list_missions()]
        if not ids:
            return
        benchmark = self.desk.latest_price(YARDSTICK)
        actions = self.desk.actions_of(YARDSTICK, now, benchmark, None) if benchmark else []
        for mission_id in ids:
            try:
                due = self._tick_one(mission_id, now, benchmark, actions)
            except KeyError:
                continue  # removed while this pass was running
            if due:
                self._begin(mission_id)

    def _tick_one(
        self,
        mission_id: str,
        now: datetime,
        benchmark: float | None,
        actions: list[CorporateAction],
    ) -> bool:
        """Advance one space. Returns True when it should start thinking."""
        with self._lock:
            m = self._own(mission_id)
            self._book_benchmark(m, actions, now)
            self._mark(m, now, benchmark)
            self._clear_lost(m, now)
            if m.status in {"alive", "paused"} and m.value <= m.floor_value:
                self._shut_down(m, now)
            self._collect_cash(m, now)
            stopped = self.kill_switch.is_halted()
            if m.status == "alive" and not stopped:
                self._fund(m, now)
                self._park(m, now)
            self._announce(m, now)
            self._save(m)
            return (
                m.status == "alive"
                and not stopped
                and mission_id not in self._live
                and not m.plan
                and m.next_cycle_at is not None
                and now >= m.next_cycle_at
            )

    @staticmethod
    def _book_benchmark(m: Mission, actions: list[CorporateAction], now: datetime) -> None:
        """Holding the market means keeping its dividends too."""
        since = m.benchmark_seen or m.created_at
        fresh = [a for a in actions if since < a.ex_at <= now]
        before = m.benchmark_price or m.benchmark_start
        if not before or not m.benchmark_start:
            return
        for a in sorted(fresh, key=lambda a: (a.ex_at, a.kind != "split")):
            factor = 1 / a.value if a.kind == "split" else max(1 - a.value / before, 0.01)
            m.benchmark_start *= factor
            before *= factor
            m.benchmark_seen = a.ex_at

    def _mark(self, m: Mission, now: datetime, benchmark: float | None) -> None:
        m.value = m.cash + sum(self.desk.get(s.space_id).value() for s in m.sleeves)
        m.peak = max(m.peak, m.value)
        today = now.date().isoformat()
        if m.day != today:
            m.day, m.day_start = today, m.value
        if benchmark is not None:
            m.benchmark_price = benchmark
            m.benchmark_start = m.benchmark_start or benchmark
        held = (
            m.capital * m.benchmark_price / m.benchmark_start
            if m.benchmark_price and m.benchmark_start
            else m.capital
        )
        last = m.equity[-1] if m.equity else None
        point = EquityPoint(at=now, equity=round(m.value, 4), benchmark=round(held, 4))
        if last and (
            now - last.at < _POINT_EVERY
            or (last.equity, last.benchmark) == (point.equity, point.benchmark)
        ):
            return
        m.equity = [*thin_points(m.equity, now), point]

    def _shut_down(self, m: Mission, now: datetime) -> None:
        """The end. There is no debt to settle, because nothing was ever borrowed."""
        lived = max(1, (now - m.created_at).days)
        m.status, m.ended_at, m.plan, m.next_cycle_at = "dead", now, [], None
        m.end_reason = (
            f"Fell to ${m.value:,.2f}, at or below its floor of ${m.floor_value:,.2f}, "
            f"after {lived} day{'s' if lived != 1 else ''}"
        )
        self._sell_all(m, "The AI space was shut down")
        m.log(now, "end", f"Shut down for good. {m.end_reason}")
        self._record("ai_space_shut_down", m, {"value": round(m.value, 2)})
        self.notices.send("halt", f"{m.name} was shut down", f"{m.end_reason}. It cannot restart.")

    def _collect_cash(self, m: Mission, now: datetime) -> None:
        """Bring money home from strategies that have stopped and finished selling."""
        for sleeve in list(m.sleeves):
            space = self.desk.get(sleeve.space_id)
            if space.status == "running" or (space.status == "paused" and m.status == "paused"):
                continue
            if space.holdings or space.orders:
                if space.holdings and not space.orders:
                    self.desk.liquidate(space.id)  # nothing is selling it any more, so sell it
                continue
            if space.status == "halted" and m.status == "alive":
                waited = now - (space.halted_at or now)
                if space.review is None and waited < _REVIEW_PATIENCE:
                    continue  # its lesson is being written, and the next round should read it
            home = space.value()
            m.cash += home
            m.sleeves = [s for s in m.sleeves if s.space_id != sleeve.space_id]
            why = space.status_reason or "Replaced"
            if sleeve.market == "core":
                self._core_ended(m, now, space, home)
                continue
            m.retired = [
                *m.retired,
                Retired(
                    name=sleeve.name,
                    author=sleeve.author,
                    market=sleeve.market,
                    fingerprint=sleeve.fingerprint,
                    opened_at=sleeve.opened_at,
                    closed_at=now,
                    put_in=space.capital,
                    came_out=home,
                    reason=why,
                ),
            ][-200:]
            m.log(
                now,
                "good" if home >= space.capital else "warning",
                f"{sleeve.name} ended with ${home:,.2f} from ${space.capital:,.2f}. {why}",
            )
            # Saved first, so a crash in between cannot lose the money.
            self._save(m)
            self.desk.delete(space.id)
            if m.status == "alive" and (space.status == "halted" or why == SOLD_BY_USER):
                m.next_cycle_at, m.next_trigger = now, "stop"

    def _fund(self, m: Mission, now: datetime) -> None:
        """Start the planned strategies once older ones have handed their money back."""
        if not m.plan:
            return
        if any(self.desk.get(s.space_id).status != "running" for s in m.sleeves):
            return
        wanted = [p.weight * m.value for p in m.plan]
        if (held := m.core) and m.cash < sum(wanted) * 0.999:
            self.desk.liquidate(held.space_id, "Making room for a strategy")
            return
        scale = min(1.0, m.cash / sum(wanted)) if sum(wanted) > 0 else 0.0
        least = MIN_SLEEVE if m.capital >= SMALL_POT else 2 * SMALLEST_ORDER
        if len(wanted) > 1 and max(wanted) * scale < least:  # too little to split: back the largest
            first = wanted.index(max(wanted))
            wanted = [sum(wanted) if i == first else 0.0 for i in range(len(wanted))]
        waiting: list[Planned] = []
        for plan, amount in zip(m.plan, wanted, strict=True):
            # Down to the cent: rounding up would hand out money the pot does not have.
            money = math.floor(min(amount * scale, m.cash) * 100) / 100
            if money < least:
                m.log(now, "info", f"{plan.name} skipped: its share would be under ${least:.0f}")
                continue
            report = self.lab.get(plan.run_id)
            m.cash -= money  # first, so that the broker's cash is not promised twice
            try:
                space = self.desk.create(
                    CreateSpace(
                        name=f"{m.name}: {plan.name}"[:60], capital=money, limits=m.limits()
                    ),
                    report.spec,
                    strategy_id=report.strategy_id,
                    run_id=report.id,
                    grade=report.verdict.grade,
                    venue=m.venue,
                    mission_id=m.id,
                    idle=None if report.spec.crypto or not core.wanted(m) else core.spec(m.style),
                )
            except (VenueError, LiveTradingLockedError) as exc:
                m.cash += money
                waiting.append(plan)  # try again on the next update
                self._warn_once(m, now, f"{plan.name} is waiting for money. {exc}")
                continue
            except ValueError as exc:
                m.cash += money
                m.log(now, "warning", f"{plan.name} skipped. {exc}")
                continue
            m.sleeves.append(
                Sleeve(**plan.model_dump(), space_id=space.id, opened_at=now)  # same fields, funded
            )
            m.log(now, "decision", f"Put ${money:,.2f} into {plan.name}")
            self._save(m)
        m.plan = waiting

    @staticmethod
    def _warn_once(m: Mission, now: datetime, text: str) -> None:
        if not m.events or m.events[-1].text != text:
            m.log(now, "warning", text)

    def _park(self, m: Mission, now: datetime) -> None:
        """Put money that nothing is using into the core holding."""
        idle = m.cash / m.value if m.value > 0 else 0.0
        if (
            not core.wanted(m)
            or m.plan
            or m.id in self._live  # a round is about to decide what the money is for
            or m.cash < core.SMALLEST
            or idle < core.WORTH_MOVING
            or (m.core_rests_until is not None and now < m.core_rests_until)
        ):
            return
        if held := m.core:
            space = self.desk.get(held.space_id)
            if space.status == "running" and now - held.opened_at >= timedelta(days=1):
                self.desk.liquidate(held.space_id, "Adding idle money")  # bought again, larger
            return
        money, rule = math.floor(m.cash * 100) / 100, core.spec(m.style)
        space = self.desk.create(
            CreateSpace(name=f"{m.name}: {core.NAME}"[:60], capital=money, limits=core.LIMITS),
            rule,
            mission_id=m.id,
        )
        m.cash -= money
        m.sleeves.append(
            Sleeve(
                space_id=space.id,
                market="core",
                name=core.NAME,
                author="textbook",
                run_id="",
                fingerprint=rule.fingerprint(),
                weight=money / m.value,
                opened_at=now,
            )
        )
        m.log(now, "decision", f"Put ${money:,.2f} that no strategy is using into the core holding")
        self._save(m)

    def _core_ended(self, m: Mission, now: datetime, space: Space, home: float) -> None:
        if space.status == "halted":
            m.core_rests_until = now + core.REST
            m.log(
                now,
                "warning",
                f"The core holding stopped itself with ${home:,.2f} left. "
                f"{space.status_reason}. It rests until {m.core_rests_until:%d %b %Y}",
            )
        self._save(m)  # first, so a crash in between cannot lose the money
        self.desk.delete(space.id)

    def _announce(self, m: Mission, now: datetime) -> None:
        change = m.value / m.capital - 1
        while m.value >= m.capital * 2 ** (m.milestones + 1):
            m.milestones += 1
            times = 2**m.milestones
            m.log(now, "good", f"Reached {times} times its starting money")
            self.notices.send("gain", f"{m.name} is now {times}x", f"Worth ${m.value:,.2f}.")
            m.notified_return = change
        moved = change - m.notified_return
        if m.status != "alive" or abs(moved) < self.notices.preferences.move_step:
            return
        up = moved > 0
        self.notices.send(
            "gain" if up else "loss",
            f"{m.name} is {'up' if up else 'down'} ${abs(moved) * m.capital:,.2f}",
            f"Now worth ${m.value:,.2f}, {change:+.1%} since it started.",
        )
        m.notified_return = change

    def run_cycle(self, mission_id: str, report: Reporter) -> dict[str, Any]:
        """One round: write ideas, let them compete, judge the survivors, decide."""
        t0 = time.perf_counter()
        with self._lock:
            m = self._own(mission_id).model_copy(deep=True)
            if mission_id not in self._live:
                self._live[mission_id] = Cycle(
                    id=uuid.uuid4().hex[:8], at=self.desk.now(), trigger=m.next_trigger, models=[]
                )
        try:
            plan = self._think(m, report)
            with self._lock:
                return self._decide(mission_id, plan, time.perf_counter() - t0)
        except BaseException:
            with self._lock:
                if mission_id in self._missions:  # try again later instead of in a tight loop
                    kept = self._missions[mission_id]
                    kept.next_cycle_at = self.desk.now() + timedelta(hours=1)
                    kept.log(
                        self.desk.now(), "warning", "A round did not finish. Trying again soon"
                    )
                    self._save(kept)
            raise
        finally:
            self._finish_live(mission_id)

    def _finish_live(self, mission_id: str) -> None:
        with self._lock:
            for book in (self._live, self._stage, self._active):
                book.pop(mission_id, None)

    def _tell(self, mission_id: str, report: Reporter, fraction: float, text: str) -> None:
        report(fraction, text)  # raises when the user cancelled
        with self._lock:
            self._stage[mission_id] = text

    def _edit(self, mission_id: str, change: Callable[[Cycle], None]) -> None:
        """Update the round on screen."""
        with self._lock:
            if mission_id in self._live:
                change(self._live[mission_id])

    def _failing(self, m: Mission) -> list[tuple[Sleeve, str]]:
        """Running strategies doing much worse than their own backtest said they could."""
        out = []
        for sleeve in m.sleeves:
            space: Space = self.desk.get(sleeve.space_id)
            seen = self.desk.tracking(space) or {}
            if (seen.get("days") or 0) >= 30 and (seen.get("z") or 0.0) < -2.0:
                out.append((sleeve, str(seen["summary"])))
        return out

    def _think(self, m: Mission, report: Reporter) -> tuple[list[Planned], list[str]]:
        """The slow part, done without holding any lock."""
        failing = self._failing(m)
        drop = [s.space_id for s, _ in failing]
        busy = {s.market for s in m.strategies if s.space_id not in drop}
        open_markets: list[MarketId] = [k for k in m.markets if k not in busy]
        for sleeve, why in failing:
            text = f"Dropping {sleeve.name}. {why}"
            self._edit(m.id, lambda c, t=text: c.notes.append(t))  # type: ignore[misc]
        if not open_markets:
            self._edit(
                m.id,
                lambda c: c.notes.append("Every market has a strategy that is working as expected"),
            )
            return [], drop

        written = self._write(m, open_markets, report)
        burned = {r.fingerprint for r in m.retired} | {
            s.fingerprint for s in m.sleeves if s.space_id in drop
        }
        found: list[MarketResult] = []
        for i, market in enumerate(open_markets):
            base, span = 0.2 + 0.6 * i / len(open_markets), 0.6 / len(open_markets)
            outcome = self._compete(m, market, written, burned, report, base, span)
            if outcome is not None:
                found.append(outcome)
        return self._choose(m, found, set(drop), report), drop

    def _write(self, m: Mission, markets: list[MarketId], report: Reporter) -> list[Written]:
        self._tell(m.id, report, 0.02, "Reading the markets")
        team = self._assemble(m.team)
        rich = [c for c in team if self._within_budget(c)]
        if len(rich) < len(team):
            self._edit(m.id, lambda c: c.notes.append("The daily AI budget is used up"))
        names = [authors.label(c) for c in rich]
        self._edit(m.id, lambda c: c.models.extend(names))
        if not rich:
            self._edit(m.id, lambda c: c.notes.append("No model took part, so rules did the work"))
            return []
        facts: dict[str, Any] = {
            "pot": {
                "worth": f"${m.value:,.2f}",
                "started_with": f"${m.capital:,.2f}",
                "change": f"{m.value / m.capital - 1:+.1%}",
            },
            "already_running": [s.name for s in m.strategies],
            "ended_here": [
                {"name": r.name, "result": f"{r.came_out / r.put_in - 1:+.1%}", "why": r.reason}
                for r in m.retired[-10:]
            ],
            "tried_before": _memory(m),
            "lessons": [row["lesson"] for row in self._lessons()],
        }
        if core.wanted(m):
            facts["to_beat"] = {
                "rule": core.spec(m.style).describe(),
                "note": (
                    "Unused money already follows this rule. A strategy only gets money if its "
                    "past shows, beyond luck, that it adds return on top of it. One that is "
                    "invested part of the time gives up the rule's return only on that part."
                ),
            }
        try:
            wanted = [s for k in markets for s in MARKETS[k].symbols][:10]
            facts["prices"] = market_snapshot(self.lab.history, wanted)
        except (DataUnavailableError, ValueError) as exc:
            logger.info("No market snapshot for the models: %s", exc)
        self._tell(m.id, report, 0.05, f"{' and '.join(names)} writing strategies")
        written = write_together(
            rich,
            markets=markets,
            floor=m.floor,
            facts=facts,
            charge=lambda r: self._charge(m.id, r),
        )

        def show(c: Cycle) -> None:
            for w in written:
                if w.view:
                    c.views.append({"author": w.author, "text": w.view})
                if w.problem:
                    c.notes.append(f"{w.author}: {w.problem}")
                for market, spec in w.specs:
                    if all(spec.fingerprint() != i.fingerprint for i in c.ideas):
                        c.ideas.append(
                            Idea(
                                name=spec.name,
                                author=w.author,
                                market=market,
                                fingerprint=spec.fingerprint(),
                                rules=spec.describe(),
                                code=spec.model_dump(mode="json", exclude_defaults=True),
                            )
                        )
                for name, problem in w.refused:
                    c.ideas.append(
                        Idea(
                            name=name,
                            author=w.author,
                            market=markets[0],
                            fingerprint="",
                            status="rejected",
                            problem=problem,
                        )
                    )

        self._edit(m.id, show)
        return written

    def _charge(self, mission_id: str, resp: LLMResponse) -> None:
        cost = response_cost(resp)
        self._edit(mission_id, lambda c: setattr(c, "cost_usd", c.cost_usd + cost))
        self.audit.append(
            category="llm",
            action="ai_space",
            payload={
                "provider": resp.provider,
                "model": resp.model,
                "input_tokens": resp.input_tokens,
                "output_tokens": resp.output_tokens,
                "latency_ms": round(resp.latency_ms),
                "cost_usd": cost,
                "space": mission_id,
            },
        )

    def _compete(
        self,
        m: Mission,
        market: MarketId,
        written: list[Written],
        burned: set[str],
        report: Reporter,
        base: float,
        span: float,
    ) -> MarketResult | None:
        """Run one market's competition and judge its winner by fixed rules."""
        title = MARKETS[market].name
        entries = [Entry(s, "textbook") for s in textbook(market)]
        entries += [Entry(s, w.author) for w in written for k, s in w.specs if k == market]
        entries = [e for e in entries if e.spec.fingerprint() not in burned]

        def seen(row: dict[str, Any]) -> None:
            def change(c: Cycle) -> None:
                hit = next((i for i in c.ideas if i.fingerprint == row["fingerprint"]), None)
                if hit is None:
                    hit = Idea(
                        name=row["name"],
                        author=row["author"],
                        market=market,
                        fingerprint=row["fingerprint"],
                    )
                    c.ideas.append(hit)
                hit.status = "tested"
                hit.sharpe, hit.cagr = row["sharpe"], row["cagr"]
                hit.max_drawdown, hit.score = row["max_drawdown"], row["score"]

            self._edit(m.id, change)

        goal = SearchGoal(
            universe_id=market,
            objective="growth",
            max_drawdown=STYLES[m.style].max_drawdown,
            attempts=max(self._attempts, len(entries)),
            seed=int(uuid.uuid4().int % 2**31),
        )
        try:
            result = self.search.run(
                goal,
                entries=entries,
                progress=lambda f, t: self._tell(
                    m.id, report, base + span * f, f"{title}: {t[0].lower()}{t[1:]}"
                ),
                on_idea=seen,
                exclude=burned,
            )
        except (DataUnavailableError, ValueError) as exc:
            note = f"{title} was skipped: {exc}"
            self._edit(m.id, lambda c: c.notes.append(note))
            return None
        summary = self._verdict(m, market, result)
        if not summary.passed:
            hopefuls = [(s, "textbook") for s in textbook(market)]
            hopefuls += [(s, w.author) for w in written for k, s in w.specs if k == market]
            summary = self._runner_up(m, result, summary, hopefuls, burned, report, base + span)

        def close(c: Cycle) -> None:
            c.markets.append(summary)
            for i in c.ideas:
                i.winner = i.winner or i.fingerprint == summary.fingerprint

        self._edit(m.id, close)
        return summary

    def _verdict(self, m: Mission, market: MarketId, result: SearchResult) -> MarketResult:
        top, trial = result.attempts[0], result.rehearsal
        out = MarketResult(
            market=market,
            tried=len(result.attempts),
            luck_sharpe=result.luck_sharpe,
            winner=top["name"],
            fingerprint=top["fingerprint"],
            author=top["author"],
            run_id=result.winner_run_id,
            search_id=result.id,
            rehearsal_growth=trial.growth if trial else None,
            rehearsal_benchmark=trial.benchmark_growth if trial else None,
            rehearsal_sharpe=trial.sharpe if trial else None,
        )
        if result.winner_run_id is None:
            out.reason = "Nothing made money after fees"
            return out
        evidence = self.lab.get(result.winner_run_id)
        verdict = evidence.verdict
        out.grade = verdict.grade
        if not top["in_bounds"]:
            limit = STYLES[m.style].max_drawdown
            out.reason = f"Every idea fell more than {limit:.0%} at some point"
        elif verdict.grade not in _PASSING:
            out.reason = verdict.summary
        elif evidence.dsr < BETTER_THAN_LUCK:
            # The history is fixed, so every further round makes a lucky winner more likely.
            out.reason = (
                f"After {evidence.trials} ideas tried on these symbols, luck alone would be "
                "expected to do this well"
            )
        elif trial is None or trial.growth <= 0:
            out.reason = "Following this search through the past would not have made money"
        elif short := self._short_of_core(m, evidence.spec):
            out.reason = short
        else:
            self._store_track(evidence.id, Track(trial.dates, trial.returns))
            out.passed, out.reason = True, verdict.summary
        return out

    def _short_of_core(self, m: Mission, spec: StrategySpec) -> str:
        """Why a strategy does not earn a place next to the core holding, or "" when it does."""
        if not core.wanted(m):
            return ""
        rule = core.spec(m.style)
        try:
            seen = core.edge(
                self.lab.returns_of(spec), self.lab.returns_of(rule), idle_works=not spec.crypto
            )
        except (DataUnavailableError, ValueError) as exc:
            return f"It could not be compared with the core holding. {exc}"
        if seen.enough:
            return ""
        if seen.yearly <= 0:
            return f"It would have cost the core holding {-seen.yearly:.1%} a year"
        return (
            f"It would have added {seen.yearly:.1%} a year to the core holding, "
            "which is too little to tell from luck"
        )

    def _runner_up(
        self,
        m: Mission,
        result: SearchResult,
        failed: MarketResult,
        hopefuls: list[tuple[StrategySpec, str]],
        burned: set[str],
        report: Reporter,
        at: float,
    ) -> MarketResult:
        """When first place fails its checks, give up to three reasoned ideas a full check."""
        ranks = {row["fingerprint"]: row for row in result.attempts}
        options = [
            (spec, author)
            for spec, author in hopefuls
            if spec.fingerprint() not in burned | {failed.fingerprint}
            and (row := ranks.get(spec.fingerprint())) is not None
            and row["in_bounds"]
            and row["score"] > 0
        ]
        options.sort(key=lambda o: ranks[o[0].fingerprint()]["rank"])
        for spec, author in options[:RUNNERS_UP]:
            self._tell(m.id, report, min(at, 0.84), f"Checking a runner-up: {spec.name}")
            evidence = self.lab.evaluate(
                spec, strategy_id=next((k for k, c in CATALOG.items() if c == spec), None)
            )
            if evidence.verdict.grade not in _PASSING:
                continue
            if author != "textbook" and evidence.dsr < BETTER_THAN_LUCK:
                continue
            if self._short_of_core(m, spec):
                continue
            run = self.lab.returns_of(spec)
            self._store_track(evidence.id, Track(run.dates, [float(x) for x in run.returns]))
            return failed.model_copy(
                update={
                    "winner": spec.name,
                    "author": author,
                    "fingerprint": spec.fingerprint(),
                    "run_id": evidence.id,
                    "grade": evidence.verdict.grade,
                    "passed": True,
                    "beaten": failed.winner,
                    "reason": evidence.verdict.summary,
                }
            )
        return failed

    def _choose(
        self,
        m: Mission,
        found: list[MarketResult],
        dropped: set[str],
        report: Reporter,
    ) -> list[Planned]:
        """Models may veto; sizes come from risk alone."""
        passing = [r for r in found if r.passed and r.run_id]
        if not passing:
            return []
        self._tell(m.id, report, 0.85, "Judging the strategies that passed")
        facts = {
            "passed": [
                {
                    **summarise_report(self.lab.get(str(r.run_id))),
                    "market": MARKETS[r.market].name,
                    "written_by": r.author,
                    "rehearsal_yearly_growth": f"{r.rehearsal_growth or 0.0:.1%}",
                }
                for r in passing
            ],
            "already_running": [s.name for s in m.strategies if s.space_id not in dropped],
        }
        team = [c for c in self._assemble(m.team) if self._within_budget(c)]
        vetoes, summary, by = judge(
            team, facts, [r.winner for r in passing], charge=lambda r: self._charge(m.id, r)
        )
        out = {v["name"] for v in vetoes}
        kept = [r for r in passing if r.winner not in out]

        def note(c: Cycle) -> None:
            c.vetoed, c.decision, c.decided_by = vetoes, summary, by

        self._edit(m.id, note)
        if not kept:
            return []
        self._tell(m.id, report, 0.95, "Working out sizes and odds")
        staying = [s for s in m.strategies if s.space_id not in dropped]
        share = {s.space_id: self.desk.get(s.space_id).value() / m.value for s in staying}
        tracks: list[Track] = []
        held: list[float] = []
        for sleeve in staying:
            if (track := self._track(sleeve.run_id)) is not None:
                tracks.append(track)
                held.append(share[sleeve.space_id])
        ready = [(r, track) for r in kept if (track := self._track(str(r.run_id))) is not None]
        old = len(tracks)
        moves = align([*tracks, *(track for _, track in ready)])
        actual = risk_weights(moves, STYLES[m.style].target_volatility)
        actual[:old] = held  # money already at work stays there
        room, fresh = max(0.0, 1.0 - sum(share.values())), float(actual[old:].sum())
        if fresh > room:
            actual[old:] *= room / fresh
        odds = year_ahead(moves, actual, value=m.value, floor_value=m.floor_value)
        self._edit(m.id, lambda c: setattr(c, "odds", odds))
        return [
            Planned(
                market=r.market,
                name=r.winner,
                author=r.author,
                run_id=str(r.run_id),
                fingerprint=r.fingerprint,
                weight=float(w),
            )
            for (r, _), w in zip(ready, actual[old:], strict=True)
        ]

    def _store_track(self, run_id: str, track: Track) -> None:
        body = {"dates": [d.isoformat() for d in track.dates], "returns": track.returns}
        atomic_write_text(self.dir / "tracks" / f"{run_id}.json", json.dumps(body))

    def _track(self, run_id: str) -> Track | None:
        try:
            raw = json.loads((self.dir / "tracks" / f"{run_id}.json").read_text(encoding="utf-8"))
            return Track([datetime.fromisoformat(d) for d in raw["dates"]], raw["returns"])
        except (OSError, ValueError, KeyError):
            return None

    def _decide(
        self, mission_id: str, outcome: tuple[list[Planned], list[str]], seconds: float
    ) -> dict[str, Any]:
        """Write the round down and act on it, unless the space ended or paused meanwhile."""
        plan, dropped = outcome
        m, cycle, now = self._own(mission_id), self._live[mission_id], self.desk.now()
        cycle.seconds, cycle.chosen = round(seconds, 1), [p.name for p in plan]
        if not cycle.decision:
            cycle.decision, cycle.decided_by = _plain_decision(cycle, plan, m), "fixed rules"
        m.ai_cost += cycle.cost_usd
        older = [
            c.model_copy(update={"ideas": []}) if i < len(m.cycles) - (_KEEP_IDEAS - 1) else c
            for i, c in enumerate(m.cycles)
        ]
        m.cycles = [*older, cycle.model_copy(deep=True)][-_KEEP_CYCLES:]
        if m.status == "alive":
            for sleeve in m.sleeves:
                if sleeve.space_id in dropped:
                    self.desk.liquidate(sleeve.space_id, "Did much worse than its backtest")
            taken = {s.market for s in m.strategies if s.space_id not in dropped}
            m.plan = [p for p in plan if p.market not in taken]
            wait = CADENCE if cycle.markets or len(taken) == len(m.markets) else RETRY
            m.next_cycle_at, m.next_trigger = now + wait, "schedule"
            names = ", ".join(p.name for p in m.plan)
            m.log(now, "decision", f"Chose {names}" if names else "Nothing new was good enough")
        self._save(m)
        self._record(
            "ai_space_decision",
            m,
            {"chosen": cycle.chosen, "ideas": len(cycle.ideas), "cost_usd": cycle.cost_usd},
        )
        return {"mission_id": mission_id, "chosen": ", ".join(cycle.chosen)}

    def _record(self, action: str, m: Mission, payload: dict[str, object]) -> None:
        self.audit.append(
            category="order", action=action, payload={"space": m.id, "name": m.name, **payload}
        )


def _memory(m: Mission) -> list[str]:
    """Earlier results in a few words, so a model does not repeat itself."""
    rows = [
        f"{i.name} ({MARKETS[i.market].name}): Sharpe {i.sharpe:.2f}"
        for c in m.cycles
        for i in c.ideas
        if i.sharpe is not None and i.author not in {"generator", "textbook"}
    ]
    return rows[-20:]


def _plain_decision(cycle: Cycle, plan: list[Planned], m: Mission) -> str:
    """The decision in words, without a model."""
    if plan:
        by = {r.market: r for r in cycle.markets}
        parts = [f"{p.name} ({by[p.market].grade} evidence)" for p in plan]
        return f"Funding {', '.join(parts)}. Sizes follow risk, not enthusiasm."
    if cycle.vetoed:
        return "The strategies that passed were vetoed, so nothing new was funded."
    if not cycle.markets:
        return "Nothing needed changing." if m.strategies else "No market could be tested."
    return (
        f"None of {sum(r.tried for r in cycle.markets)} ideas was good enough to trust with money. "
        + (
            "The money stays in the core holding."
            if core.wanted(m)
            else "Staying in cash is better than a bad bet."
        )
    )
