"""Long-lived application services shared by all API routes."""

from __future__ import annotations

import contextlib
import json
import logging
import os
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import IO, Any, Literal

import httpx
from pydantic import BaseModel, Field, SecretStr, ValidationError

from helix.ai.copilot import Copilot, ProviderChoice, over_budget
from helix.ai.ensemble_router import EnsembleConfig
from helix.ai.fusion import FusedProvider
from helix.ai.local_discovery import discover_local_models
from helix.ai.names import assistant_name
from helix.ai.providers.adapters import (
    DEFAULT_ANTHROPIC_MODEL,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_OPENAI_MODEL,
    DEFAULT_OPENROUTER_MODEL,
    VENDORS,
    AnthropicProvider,
    GeminiProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
    OpenAIProvider,
    openrouter,
    openrouter_models,
    vendor,
)
from helix.ai.providers.base import LLMProvider
from helix.ai.providers.subscription import PLANS, model_label
from helix.api.broker_login import BrokerLogin
from helix.api.passcode import Passcode
from helix.audit.log import AuditLog
from helix.config import Settings
from helix.data.history import DataUnavailableError, HistoryStore
from helix.data.sources.free_market import fetch_free_bars
from helix.execution.alerts import AlertDispatcher
from helix.fsio import atomic_write_text
from helix.hand.book import HandBook
from helix.hand.coach import Coach, Scene, scene_of
from helix.hand.drawings import DrawingBoard
from helix.hand.models import Ticket, Warning
from helix.missions.keeper import MissionKeeper
from helix.missions.models import ModelRef, Team
from helix.notify import Notice, NotificationCenter, NotifyPreferences
from helix.phone import PhoneServer, snapshot
from helix.research.evidence import EvidenceLab
from helix.research.jobs import JobRunner
from helix.research.search import StrategySearch
from helix.risk.kill_switch import KillSwitch
from helix.risk.limits import RiskLimits
from helix.spaces.desk import DESK_LIMITS, PaperDesk
from helix.spaces.review import LossReviewer
from helix.spaces.venue import AlpacaVenue, Venue, VenueId
from helix.voice.studio import VoiceStudio

logger = logging.getLogger(__name__)
AIProviderId = Literal[
    "auto",
    "anthropic",
    "openai",
    "gemini",
    "openrouter",
    "kimi",
    "meta",
    "xai",
    "claude_plan",
    "chatgpt_plan",
    "grok_plan",
    "muse_plan",
    "openai_compat",
    "ollama",
    "builtin",
]
# Subscriptions are left out: using someone's plan limits should be their decision.
AUTO_ORDER = (
    "anthropic",
    "openai",
    "gemini",
    "xai",
    "meta",
    "kimi",
    "openrouter",
    "openai_compat",
    "ollama",
)


class AIChoice(BaseModel):
    """Which model the app uses."""

    provider: AIProviderId = "auto"
    model: str = Field(default="", max_length=120)
    partner: ModelRef | None = None


class Preferences(BaseModel):
    """User choices that must survive a restart. Secrets live in the encrypted store instead."""

    risk_limits: RiskLimits = Field(default_factory=lambda: DESK_LIMITS.model_copy())
    ai: AIChoice = Field(default_factory=AIChoice)
    ensemble: EnsembleConfig = Field(default_factory=EnsembleConfig)
    notify: NotifyPreferences = Field(default_factory=NotifyPreferences)
    assistant_name: str = ""  # empty means: follow the model


class PreferenceStore:
    """JSON-backed preferences."""

    def __init__(self, data_dir: Path) -> None:
        self.path = Path(data_dir) / "preferences.json"
        self._lock = threading.Lock()
        self.current = Preferences()
        if self.path.exists():
            try:
                self.current = Preferences.model_validate_json(
                    self.path.read_text(encoding="utf-8")
                )
            except (OSError, ValidationError):
                logger.warning("Preferences could not be read; using defaults")

    def update(self, **changes: Any) -> Preferences:
        with self._lock:
            self.current = self.current.model_copy(update=changes)
            atomic_write_text(self.path, self.current.model_dump_json(indent=2))
            return self.current


class DeskLock:
    """Lets only one process trade a data directory, so orders can never be doubled."""

    def __init__(self, data_dir: Path) -> None:
        self.path = Path(data_dir) / "desk.lock"
        self._handle: IO[str] | None = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.path.open("a+")
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        self._handle = handle
        return True

    def release(self) -> None:
        if self._handle is not None:
            self._handle.close()  # closing the file drops the lock
            self._handle = None


class Services:
    """Wires the engine together once per process."""

    save_key: Callable[[str, str], None]  # set by create_app, which owns the settings

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        data_dir = Path(settings.helix_data_dir)
        self.preferences = PreferenceStore(data_dir)
        self.audit = AuditLog(data_dir)
        self.kill_switch = KillSwitch(data_dir, audit_log=self.audit)
        self.history = HistoryStore(data_dir)
        self.lab = EvidenceLab(data_dir, self.history)
        self.search = StrategySearch(data_dir, self.lab)
        self.jobs = JobRunner(data_dir)
        self.passcode = Passcode(data_dir)
        self.broker_login = BrokerLogin()
        self.notices = NotificationCenter(
            data_dir, preferences=lambda: self.preferences.current.notify
        )
        self.notices.channels.append(self._send_outside)
        self.desk = PaperDesk(
            data_dir,
            history=self.history,
            lab=self.lab,
            audit=self.audit,
            kill_switch=self.kill_switch,
            limits=lambda: self.preferences.current.risk_limits,
            notices=self.notices,
            venues=self.venue,
            on_halt=self._review_after_halt,
            live_allowed=lambda: self.settings.helix_mode == "live",
        )
        self.reviewer = LossReviewer(
            data_dir,
            desk=self.desk,
            lab=self.lab,
            audit=self.audit,
            notices=self.notices,
            choose_provider=self.choose_provider,
        )
        self.copilot = Copilot(
            data_dir=data_dir,
            lab=self.lab,
            search=self.search,
            jobs=self.jobs,
            audit=self.audit,
            choose_provider=self.choose_provider,
            daily_budget_usd=lambda: self.settings.llm_daily_budget_usd,
            lessons=lambda: self.reviewer.lessons(8),
            paper=self.paper_results,
        )
        self.missions = MissionKeeper(
            data_dir,
            desk=self.desk,
            lab=self.lab,
            search=self.search,
            audit=self.audit,
            notices=self.notices,
            kill_switch=self.kill_switch,
            assemble=self.assemble,
            within_budget=lambda c: (
                not over_budget(self.audit, c[0].provider_name, self.settings.llm_daily_budget_usd)
            ),
            lessons=lambda: self.reviewer.lessons(8),
            launch=self._launch_round,
        )
        self.desk.ledgers = self.missions.ledgers
        self.desk.after_tick.append(self.missions.tick)
        self.hand = HandBook(
            data_dir,
            history=self.history,
            quote=self.desk.recent_quote,
            audit=self.audit,
            kill_switch=self.kill_switch,
            notices=self.notices,
        )
        self.board = DrawingBoard(data_dir)
        self.coach = Coach(
            data_dir,
            board=self.board,
            audit=self.audit,
            choose_provider=self.choose_provider,
            over_budget=lambda p: over_budget(self.audit, p, self.settings.llm_daily_budget_usd),
            name=self.assistant,
        )
        self.voice = VoiceStudio(data_dir)
        self.hand.on_closed = lambda symbol: self.coach.after_trade(lambda: self.scene(symbol))
        self.phone = PhoneServer(data_dir, lambda: snapshot(self))
        self.lock = DeskLock(data_dir)
        self.is_primary = False
        self.is_spectator = False  # another process trades this folder; look, do not touch
        self._local: tuple[float, list[dict[str, Any]]] = (0.0, [])
        self._plans: tuple[float, dict[str, tuple[bool, bool]]] = (0.0, {})
        self._router_models: tuple[float, list[dict[str, str]]] = (0.0, [])

    def start(self) -> None:
        """Begin trading, unless another process already trades this data directory."""
        self.is_primary = self.lock.acquire()
        self.is_spectator = not self.is_primary
        if self.is_primary:
            self.missions.start()
            self.desk.start()
            self.hand.start()
            self.phone.start()
        else:
            logger.warning("Another process owns this data directory; the desk stays idle")

    def stop(self) -> None:
        self.phone.stop()
        self.desk.stop()
        self.hand.stop()
        self.coach.shutdown()
        self.jobs.shutdown()
        self.lock.release()

    def _send_outside(self, notice: Notice) -> None:
        AlertDispatcher.from_settings(self.settings).send(f"{notice.title}\n{notice.body}".strip())

    def _review_after_halt(self, space_id: str) -> None:
        self.start_review(space_id)

    def venue(self, where: VenueId) -> Venue:
        """Connect to the user's broker, by sign-in if there is one, else by keys.

        The live endpoint takes only what was given for the live account.
        """
        cfg = self.settings
        if where == "broker_live":
            if not cfg.alpaca_live_enabled:
                raise ValueError("Connect your real-money Alpaca account in Settings")
            # A space opened earlier must still be able to sell after live mode is switched off.
            opened = any(s.venue == "broker_live" for s in self.desk.list_spaces())
            return AlpacaVenue(
                cfg.alpaca_live_api_key.get_secret_value(),
                cfg.alpaca_live_secret_key.get_secret_value(),
                token=cfg.alpaca_live_oauth_token.get_secret_value(),
                live=True,
                gate_open=cfg.helix_mode == "live" or opened,
            )
        if not cfg.alpaca_broker_enabled:
            raise ValueError("Connect your Alpaca paper account in Settings")
        return AlpacaVenue(
            cfg.alpaca_api_key.get_secret_value(),
            cfg.alpaca_secret_key.get_secret_value(),
            token=cfg.alpaca_oauth_token.get_secret_value(),
        )

    def start_review(self, space_id: str) -> str:
        """Queue a loss review and return its job id."""
        name = self.desk.get(space_id).name
        job = self.jobs.submit(
            "review", f"Reviewing {name}", lambda report: self.reviewer.run(space_id, report)
        )
        return job.id

    def _launch_round(self, mission_id: str) -> Callable[[], bool]:
        """Queue one round of thinking and return a check for whether it is still alive."""
        name = self.missions.get(mission_id).name
        job = self.jobs.submit(
            "ai_space",
            f"{name} research round",
            lambda report: self.missions.run_cycle(mission_id, report),
            subject=mission_id,
        )

        def active() -> bool:
            try:
                return self.jobs.get(job.id).status in {"queued", "running"}
            except KeyError:
                return False

        return active

    # Trading by hand -----------------------------------------------------------------------

    def assistant(self) -> str:
        """What the person calls the AI: their own choice, or the model's everyday name."""
        choice = self.choose_provider()
        model = model_label(choice[0].provider_name, choice[1]) if choice else ""
        return assistant_name(model, self.preferences.current.assistant_name)

    def scene(self, symbol: str, timeframe: str = "1D", draft: Ticket | None = None) -> Scene:
        """What the coach may see: the chart, the account and the ticket being filled in."""
        found = fetch_free_bars(symbol, count=400, timeframe=timeframe)
        warnings: list[Warning] = []
        if draft is not None:
            with contextlib.suppress(DataUnavailableError):
                warnings = self.hand.preview(draft).warnings
        bars = found[0] if found else []
        return scene_of(self.hand.get(), symbol, timeframe, bars, draft, warnings)

    # AI connection -------------------------------------------------------------------------

    def local_models(self) -> list[dict[str, Any]]:
        """Installed Ollama chat models, best first. Cached briefly because the UI polls."""
        if os.environ.get("HELIX_ENABLE_LIVE_OLLAMA", "1") == "0":
            return []
        at, rows = self._local
        if time.monotonic() - at > 20 or not at:
            found = discover_local_models(self.settings.ollama_base_url)["models"]
            rows = [m for m in found if "embed" not in m["name"].lower()]
            rows = rank_local_models(rows, total_memory_gb())
            self._local = (time.monotonic(), rows)
        return rows

    def build_provider(self, provider: str, model: str) -> ProviderChoice | None:
        """Instantiate one provider if it is connected."""
        cfg = self.settings
        built: LLMProvider
        if provider == "anthropic" and cfg.anthropic_enabled:
            built = AnthropicProvider(cfg.anthropic_api_key.get_secret_value())
            return built, model or DEFAULT_ANTHROPIC_MODEL
        if provider == "openai" and cfg.openai_enabled:
            built = OpenAIProvider(cfg.openai_api_key.get_secret_value())
            return built, model or DEFAULT_OPENAI_MODEL
        if provider == "gemini" and cfg.gemini_enabled:
            built = GeminiProvider(cfg.gemini_api_key.get_secret_value())
            return built, model or DEFAULT_GEMINI_MODEL
        if provider == "openrouter" and cfg.openrouter_enabled:
            built = openrouter(cfg.openrouter_api_key.get_secret_value())
            return built, model or DEFAULT_OPENROUTER_MODEL
        if provider in VENDORS and (key := self._vendor_key(provider)):
            url = cfg.kimi_base_url if provider == "kimi" else ""
            built = vendor(provider, key, url)
            return built, model or built.default_model
        if provider in PLANS and self.plans()[provider][1]:
            plan = PLANS[provider]
            return plan(), model or plan.default_model
        if provider == "openai_compat" and (url := os.environ.get("LOCAL_LLM_BASE_URL", "")):
            built = OpenAICompatibleProvider(url, os.environ.get("LOCAL_LLM_API_KEY", ""))
            return built, model or built.default_model
        if provider == "ollama" and (local := self.local_models()):
            names = [m["name"] for m in local]
            return OllamaProvider(cfg.ollama_base_url), model if model in names else names[0]
        return None

    def paper_results(self) -> list[dict[str, Any]]:
        """What the assistant may know about the person's own spaces: results, never an order."""
        rows: list[dict[str, Any]] = []
        for s in self.desk.list_spaces():
            if s.mission_id is not None:
                continue
            tracking = self.desk.tracking(s)
            rows.append(
                {
                    "name": s.name,
                    "strategy": s.spec.name,
                    "money": "real" if s.venue == "broker_live" else "simulated",
                    "status": s.status,
                    "started": s.created_at.date().isoformat(),
                    "value": f"${s.value():,.2f}",
                    "started_with": f"${s.capital:,.2f}",
                    "return_since_start": f"{s.value() / s.capital - 1:+.2%}",
                    "holding_benchmark_instead": (
                        f"{s.equity[-1].benchmark / s.capital - 1:+.2%} in {s.spec.benchmark}"
                        if s.equity
                        else "not known yet"
                    ),
                    "holds": sorted(s.holdings) or ["cash"],
                    "against_its_backtest": tracking["summary"] if tracking else "no report",
                    "report_id": s.source_run_id,
                }
            )
        for m in self.missions.list_missions():
            rows.append(
                {
                    "name": m.name,
                    "strategy": "AI space: " + (", ".join(x.name for x in m.sleeves) or "none yet"),
                    "money": "simulated",
                    "status": m.status,
                    "started": m.created_at.date().isoformat(),
                    "value": f"${m.value:,.2f}",
                    "started_with": f"${m.capital:,.2f}",
                    "return_since_start": f"{m.value / m.capital - 1:+.2%}",
                }
            )
        return rows

    def _vendor_key(self, name: str) -> str:
        saved: SecretStr = getattr(self.settings, f"{name}_api_key")
        return saved.get_secret_value().strip()

    def plans(self) -> dict[str, tuple[bool, bool]]:
        """Per subscription: is the vendor's app installed, and is it signed in? Cached briefly."""
        if os.environ.get("HELIX_ENABLE_PLANS", "1") == "0":
            return dict.fromkeys(PLANS, (False, False))
        at, found = self._plans
        if time.monotonic() - at > 60 or not at:
            here = {k: p for k, p in PLANS.items() if p.path() is not None}
            # Asking an app takes a second or so, and there can be four of them.
            with ThreadPoolExecutor(max_workers=len(PLANS)) as pool:
                signed = dict(
                    zip(here, pool.map(lambda p: p.signed_in(), here.values()), strict=True)
                )
            found = {k: (k in here, signed.get(k, False)) for k in PLANS}
            self._plans = (time.monotonic(), found)
        return found

    def _lead(self) -> ProviderChoice | None:
        """The user's main model, or None for the built-in assistant."""
        want = self.preferences.current.ai
        if want.provider == "builtin":
            return None
        if want.provider != "auto":
            return self.build_provider(want.provider, want.model)
        for name in AUTO_ORDER:
            if choice := self.build_provider(name, ""):
                return choice
        return None

    def choose_provider(self) -> ProviderChoice | None:
        """What answers questions right now: one model, a fused pair, or None for the rules."""
        lead, ref = self._lead(), self.preferences.current.ai.partner
        partner = self.build_provider(ref.provider, ref.model) if ref else None
        if lead is None or partner is None:
            return lead or partner
        if (lead[0].provider_name, lead[1]) == (partner[0].provider_name, partner[1]):
            return lead  # a model agreeing with itself adds cost and nothing else
        fused = FusedProvider(lead, partner)
        return fused, fused.default_model

    def assemble(self, team: Team) -> list[ProviderChoice]:
        """The models of one AI space, each separate so that every one brings its own ideas."""
        own = self.preferences.current.ai
        lead = self.build_provider(team.lead.provider, team.lead.model) if team.lead else None
        if team.lead is None:
            lead = self._lead()
        ref = team.partner or (own.partner if team.lead is None else None)
        partner = self.build_provider(ref.provider, ref.model) if ref else None
        out: list[ProviderChoice] = []
        for choice in (lead, partner):
            if choice and all(
                (choice[0].provider_name, choice[1]) != (c[0].provider_name, c[1]) for c in out
            ):
                out.append(choice)
        return out

    def router_models(self) -> list[dict[str, str]]:
        """What OpenRouter offers, refreshed every hour. Empty when it cannot be reached."""
        at, rows = self._router_models
        if not at or time.monotonic() - at > 3600:
            try:
                rows = openrouter_models()
                self._router_models = (time.monotonic(), rows)
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                logger.info("OpenRouter list unavailable: %s", type(exc).__name__)
        return rows

    def ai_status(self) -> dict[str, Any]:
        """What the copilot will use right now, and what else could be connected."""
        cfg, choice = self.settings, self.choose_provider()
        local, plans = self.local_models(), self.plans()
        return {
            "preference": self.preferences.current.ai.model_dump(),
            "assistant": {
                "name": self.assistant(),
                "chosen": self.preferences.current.assistant_name,
            },
            "active": (
                {
                    "provider": choice[0].provider_name,
                    "model": model_label(choice[0].provider_name, choice[1]),
                }
                if choice
                else {"provider": "builtin", "model": "rules"}
            ),
            "providers": [
                _option("anthropic", "Claude", cfg.anthropic_enabled, DEFAULT_ANTHROPIC_MODEL),
                _option("openai", "OpenAI", cfg.openai_enabled, DEFAULT_OPENAI_MODEL),
                _option("gemini", "Gemini", cfg.gemini_enabled, DEFAULT_GEMINI_MODEL),
                _option(
                    "openrouter", "OpenRouter", cfg.openrouter_enabled, DEFAULT_OPENROUTER_MODEL
                ),
                *(
                    _option(k, v.label, bool(self._vendor_key(k)), v.model)
                    for k, v in VENDORS.items()
                ),
                *(
                    {
                        **_option(k, name, plans[k][1], PLANS[k].default_model),
                        "kind": "plan",
                        "installed": plans[k][0],
                        "help": PLANS[k].sign_in,
                    }
                    for k, name in (
                        ("claude_plan", "Claude subscription"),
                        ("chatgpt_plan", "ChatGPT subscription"),
                        ("grok_plan", "Grok subscription"),
                        ("muse_plan", "Muse subscription"),
                    )
                ),
                {
                    **_option("ollama", "On this computer (Ollama)", bool(local), ""),
                    "kind": "local",
                    "installed": bool(local),
                    "models": [m["name"] for m in local],
                },
            ],
            "daily_budget_usd": cfg.llm_daily_budget_usd,
        }


def total_memory_gb() -> float:
    """Installed memory, or 16 when it cannot be read."""
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
    except (AttributeError, ValueError, OSError):  # Windows has no sysconf
        return 16.0


def rank_local_models(rows: list[dict[str, Any]], memory_gb: float) -> list[dict[str, Any]]:
    """Largest comfortable model first; ones that would push the computer into swapping go last."""
    fits = [m for m in rows if m["size_gb"] <= memory_gb / 4]
    heavy = [m for m in rows if m["size_gb"] > memory_gb / 4]
    return [
        *sorted(fits, key=lambda m: (-m["size_gb"], m["name"])),
        *sorted(heavy, key=lambda m: (m["size_gb"], m["name"])),
    ]


def _option(pid: str, label: str, ready: bool, model: str) -> dict[str, Any]:
    return {
        "id": pid,
        "label": label,
        "ready": ready,
        "default_model": model,
        "kind": "key",
        "installed": True,
        "help": "",
        "models": [],
    }


def spend_today(audit: AuditLog, day: str) -> float:
    """Dollars spent on AI calls on an ISO date (UTC)."""
    total = 0.0
    for ev in audit.read_all(category="llm"):
        cost = ev.payload.get("cost_usd", 0.0)
        if ev.timestamp.date().isoformat() == day and isinstance(cost, int | float):
            total += cost
    return total


def dump(model: BaseModel) -> dict[str, Any]:
    out: dict[str, Any] = json.loads(model.model_dump_json())
    return out
