"""FastAPI application entrypoint exposing health, risk, data, backtest, AI, audit, and WS."""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from helix import __version__
from helix.ai.ensemble_router import (
    EnsembleConfig,
    EnsembleResult,
    describe_strategies,
    run_ensemble,
)
from helix.ai.local_discovery import detect_cli_subscriptions, discover_local_models
from helix.ai.providers.adapters import (
    DEFAULT_ANTHROPIC_MODEL,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OPENAI_MODEL,
    AnthropicProvider,
    GeminiProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
    OpenAIProvider,
)
from helix.ai.providers.base import LLMProvider, Message
from helix.ai.quant_playbook import (
    build_quant_system_prompt,
    offline_playbook_response,
    serialize_playbook,
)
from helix.api.auth import create_session_token, verify_password, verify_totp
from helix.api.secrets_store import (
    EncryptedSettingsStore,
    ensure_secret_key,
    with_stored_secrets,
)
from helix.api.security import SecurityFirewallMiddleware
from helix.api.state import (
    MANAGED_SECRET_KEYS,
    TIMEFRAME_STEPS,
    DashboardState,
    build_demo_watchlist,
    generate_demo_bars,
    is_risk_loosened,
    run_demo_backtest,
)
from helix.audit import AuditCategory, AuditLog
from helix.config import HelixMode, Settings, get_settings
from helix.data.sources.free_market import fetch_free_bars, fetch_free_macro
from helix.execution import (
    PromotionInput,
    PromotionReport,
    evaluate_live_gate,
    evaluate_promotion_gate,
)
from helix.execution.alerts import AlertDispatcher
from helix.risk import KillSwitch, KillSwitchState, RiskLimits
from helix.spaces import CreateSpaceRequest, QuantSpace, SpaceManager

logger = logging.getLogger(__name__)


class DatabaseHealth(BaseModel):
    dialect: str
    status: Literal["ok", "unavailable"]


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str
    mode: HelixMode
    database: DatabaseHealth
    features: dict[str, bool]


class RootResponse(BaseModel):
    service: str
    version: str
    mode: HelixMode
    docs: str
    health: str


class KillRequest(BaseModel):
    reason: str = "api_manual_kill"
    flatten: bool = False


class KillResetRequest(BaseModel):
    confirmation: str


class BacktestRunRequest(BaseModel):
    strategy_id: str = "ts_momentum"
    symbol: str = "SPY"
    bars: int = 360


class StrategyToggleRequest(BaseModel):
    enabled: bool


class SecretUpdateRequest(BaseModel):
    key: str
    value: str


class RoleUpdateRequest(BaseModel):
    role: str
    provider: str


class RiskUpdateRequest(BaseModel):
    limits: RiskLimits
    confirm_loosen: bool = False


class AIChatRequest(BaseModel):
    question: str


class EnsembleRunRequest(BaseModel):
    question: str
    config: EnsembleConfig | None = None


class LoginRequest(BaseModel):
    password: str
    totp_code: str = ""


class LiveCheckRequest(BaseModel):
    promotion_passed: bool = False
    confirmation_text: str = ""


class SpaceStepRequest(BaseModel):
    steps: int = 10


class SpaceToggleRequest(BaseModel):
    status: Literal["running", "paused"]


class SpaceTransferRequest(BaseModel):
    amount: float


def check_database(database_url: str) -> DatabaseHealth:
    """Ping the configured database without exposing connection credentials."""
    try:
        url = make_url(database_url)
        dialect = url.get_backend_name()
    except Exception:
        return DatabaseHealth(dialect="unknown", status="unavailable")

    connect_args: dict[str, object] = {}
    if dialect == "sqlite" and url.database and url.database != ":memory:":
        try:
            Path(url.database).parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return DatabaseHealth(dialect=dialect, status="unavailable")
        connect_args = {"timeout": 2}
    elif dialect == "postgresql":
        connect_args = {"connect_timeout": 2}

    engine = None
    try:
        engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return DatabaseHealth(dialect=dialect, status="ok")
    except (SQLAlchemyError, OSError, ModuleNotFoundError):
        return DatabaseHealth(dialect=dialect, status="unavailable")
    finally:
        if engine is not None:
            engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct the FastAPI app using provided or environment-loaded settings."""
    base = ensure_secret_key(settings or get_settings())
    resolved = with_stored_secrets(base, MANAGED_SECRET_KEYS)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        logging.basicConfig(level=getattr(logging, resolved.helix_log_level, logging.INFO))
        logger.info(
            "Starting Helix Quant API version=%s mode=%s features=%s",
            __version__,
            resolved.helix_mode,
            resolved.feature_flags(),
        )
        yield
        logger.info("Shutting down Helix Quant API")

    app = FastAPI(
        title="Helix Quant API",
        version=__version__,
        description=(
            "Self-hosted AI quant trading system. Default mode is paper; "
            "live orders require promotion gate approval and explicit confirmation."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(SecurityFirewallMiddleware, settings=resolved)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.settings = resolved
    app.state.dashboard = DashboardState()

    def _audit(cfg: Settings) -> AuditLog:
        return AuditLog(cfg.helix_data_dir)

    def _ks(cfg: Settings) -> KillSwitch:
        return KillSwitch(cfg.helix_data_dir, audit_log=_audit(cfg))

    def _spaces(cfg: Settings) -> SpaceManager:
        return SpaceManager(
            cfg.helix_data_dir,
            audit_log=_audit(cfg),
            alerts=AlertDispatcher.from_settings(cfg),
        )

    @app.get("/", response_model=RootResponse, tags=["meta"])
    def root(request: Request) -> RootResponse:
        cfg: Settings = request.app.state.settings
        return RootResponse(
            service="helix-quant-api",
            version=__version__,
            mode=cfg.helix_mode,
            docs="/docs",
            health="/health",
        )

    @app.get("/health", response_model=HealthResponse, tags=["meta"])
    def health(request: Request) -> HealthResponse:
        cfg: Settings = request.app.state.settings
        return HealthResponse(
            status="ok",
            version=__version__,
            mode=cfg.helix_mode,
            database=check_database(cfg.database_url),
            features=cfg.feature_flags(),
        )

    @app.get("/api/v1/risk/status", response_model=KillSwitchState, tags=["risk"])
    def risk_status(request: Request) -> KillSwitchState:
        cfg: Settings = request.app.state.settings
        return _ks(cfg).state()

    @app.post("/api/v1/risk/kill", tags=["risk"])
    def trigger_kill(body: KillRequest, request: Request) -> dict[str, object]:
        cfg: Settings = request.app.state.settings
        return _ks(cfg).trigger(body.reason, flatten=body.flatten)

    @app.post("/api/v1/risk/reset", response_model=KillSwitchState, tags=["risk"])
    def reset_kill(body: KillResetRequest, request: Request) -> KillSwitchState:
        cfg: Settings = request.app.state.settings
        try:
            return _ks(cfg).reset(body.confirmation)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/v1/overview", tags=["dashboard"])
    def overview(request: Request) -> dict[str, Any]:
        cfg: Settings = request.app.state.settings
        dash: DashboardState = request.app.state.dashboard
        ks_state = _ks(cfg).state()
        return {
            "mode": cfg.helix_mode,
            "halted": ks_state.halted,
            "equity": 100_000.0,
            "today_pnl": 0.0,
            "gross_exposure_pct": 0.0,
            "positions": [],
            "recent_fills": [],
            "risk_limits": dash.risk_limits.model_dump(mode="json"),
            "briefing": (
                "No live broker connected yet. Configure Alpaca paper or ccxt sandbox keys "
                "in .env or Settings to stream live positions and fills."
            ),
            "demo_mode": True,
        }

    @app.get("/api/v1/bars", tags=["dashboard"])
    def bars(symbol: str = "SPY", count: int = 500, timeframe: str = "1D") -> dict[str, Any]:
        tf = timeframe if timeframe in TIMEFRAME_STEPS else "1D"
        live = fetch_free_bars(symbol, count=count, timeframe=tf)
        if live is not None:
            items, source = live
            return {
                "symbol": symbol.upper(),
                "timeframe": tf,
                "count": len(items),
                "demo": False,
                "source": source,
                "bars": items,
            }
        items = generate_demo_bars(symbol, count=count, timeframe=tf)
        return {
            "symbol": symbol.upper(),
            "timeframe": tf,
            "count": len(items),
            "demo": True,
            "source": "demo",
            "bars": items,
        }

    @app.get("/api/v1/watchlist", tags=["dashboard"])
    def watchlist() -> dict[str, Any]:
        items = build_demo_watchlist(allow_live_free=True)
        any_live = any(not row["demo"] for row in items)
        return {"items": items, "demo": not any_live}

    @app.get("/api/v1/market/macro", tags=["dashboard"])
    def market_macro() -> dict[str, Any]:
        return fetch_free_macro()

    @app.get("/api/v1/backtests", tags=["backtests"])
    def list_backtests(request: Request) -> dict[str, Any]:
        dash: DashboardState = request.app.state.dashboard
        return {"runs": dash.backtest_runs}

    @app.post("/api/v1/backtests/run", tags=["backtests"])
    def run_backtest(body: BacktestRunRequest, request: Request) -> dict[str, Any]:
        dash: DashboardState = request.app.state.dashboard
        result = run_demo_backtest(body.strategy_id, body.symbol, body.bars)
        dash.backtest_runs.insert(0, result)
        return result

    @app.get("/api/v1/strategies", tags=["strategies"])
    def list_strategies(request: Request) -> dict[str, Any]:
        dash: DashboardState = request.app.state.dashboard
        return {"strategies": dash.strategies}

    @app.patch("/api/v1/strategies/{strategy_id}", tags=["strategies"])
    def toggle_strategy(
        strategy_id: str,
        body: StrategyToggleRequest,
        request: Request,
    ) -> dict[str, Any]:
        dash: DashboardState = request.app.state.dashboard
        for strat in dash.strategies:
            if strat["id"] == strategy_id:
                strat["enabled"] = body.enabled
                return strat
        raise HTTPException(status_code=404, detail=f"Unknown strategy: {strategy_id}")

    @app.get("/api/v1/ai/outputs", tags=["ai"])
    def ai_outputs(request: Request) -> dict[str, Any]:
        cfg: Settings = request.app.state.settings
        events = _audit(cfg).read_all(category="llm")
        return {"outputs": [ev.model_dump(mode="json") for ev in reversed(events[-100:])]}

    @app.get("/api/v1/ai/spend", tags=["ai"])
    def ai_spend(request: Request) -> dict[str, Any]:
        cfg: Settings = request.app.state.settings
        events = _audit(cfg).read_all(category="llm")
        by_provider: dict[str, float] = {}
        for ev in events:
            prov = str(ev.payload.get("provider", "unknown"))
            cost = ev.payload.get("cost_usd", 0.0)
            by_provider[prov] = by_provider.get(prov, 0.0) + (
                float(cost) if isinstance(cost, (int, float)) else 0.0
            )
        return {
            "daily_budget_usd": cfg.llm_daily_budget_usd,
            "spend_by_provider": by_provider,
            "total_usd": sum(by_provider.values()),
        }

    @app.get("/api/v1/ai/playbook", tags=["ai"])
    def ai_playbook() -> dict[str, Any]:
        return {"chapters": serialize_playbook()}

    @app.get("/api/v1/ai/local-models", tags=["ai"])
    def ai_local_models(request: Request) -> dict[str, Any]:
        cfg: Settings = request.app.state.settings
        compat = os.environ.get("LOCAL_LLM_BASE_URL", "")
        return discover_local_models(cfg.ollama_base_url, compat)

    @app.get("/api/v1/ai/subscriptions", tags=["ai"])
    def ai_subscriptions() -> dict[str, Any]:
        return {
            "items": detect_cli_subscriptions(),
            "local_cli_exec_enabled": os.environ.get("HELIX_ENABLE_LOCAL_CLI") == "1",
        }

    @app.get("/api/v1/ai/ensemble", tags=["ai"])
    def get_ensemble_config(request: Request) -> dict[str, Any]:
        dash: DashboardState = request.app.state.dashboard
        return {
            "config": dash.ensemble_config.model_dump(mode="json"),
            "strategies": describe_strategies(),
        }

    @app.put("/api/v1/ai/ensemble", tags=["ai"])
    def update_ensemble_config(body: EnsembleConfig, request: Request) -> dict[str, Any]:
        dash: DashboardState = request.app.state.dashboard
        dash.ensemble_config = body
        return {"config": dash.ensemble_config.model_dump(mode="json")}

    @app.post("/api/v1/ai/ensemble/run", response_model=EnsembleResult, tags=["ai"])
    def run_ai_ensemble(body: EnsembleRunRequest, request: Request) -> EnsembleResult:
        cfg: Settings = request.app.state.settings
        dash: DashboardState = request.app.state.dashboard
        active_cfg = body.config or dash.ensemble_config
        compat_url = os.environ.get("LOCAL_LLM_BASE_URL", "").strip()
        compat_key = os.environ.get("LOCAL_LLM_API_KEY", "").strip()
        allow_ollama = os.environ.get("HELIX_ENABLE_LIVE_OLLAMA", "1") != "0"

        def _resolve(name: str) -> LLMProvider | None:
            if name == "anthropic" and cfg.anthropic_enabled:
                return AnthropicProvider(cfg.anthropic_api_key.get_secret_value())
            if name == "openai" and cfg.openai_enabled:
                return OpenAIProvider(cfg.openai_api_key.get_secret_value())
            if name == "gemini" and cfg.gemini_enabled:
                return GeminiProvider(cfg.gemini_api_key.get_secret_value())
            if name == "ollama" and allow_ollama and cfg.ollama_enabled:
                return OllamaProvider(cfg.ollama_base_url)
            if name == "openai_compat" and compat_url:
                return OpenAICompatibleProvider(compat_url, compat_key)
            return None

        result = run_ensemble(
            body.question,
            active_cfg,
            _resolve,
            context=f"{len(dash.backtest_runs)} backtest runs loaded",
        )
        _audit(cfg).append(
            category="llm",
            action=f"ensemble_{active_cfg.strategy}",
            payload={
                "strategy": result.strategy,
                "mode": result.mode,
                "escalated": result.escalated,
                "agreement_score": result.agreement_score,
                "total_tokens": result.total_input_tokens + result.total_output_tokens,
                "total_latency_ms": result.total_latency_ms,
                "models": [f"{s.provider}:{s.model}" for s in result.steps],
            },
        )
        return result

    @app.get("/api/v1/ai/models", tags=["ai"])
    def ai_models(request: Request) -> dict[str, Any]:
        cfg: Settings = request.app.state.settings
        dash: DashboardState = request.app.state.dashboard
        return {
            "role_providers": dash.role_providers,
            "providers": [
                {
                    "id": "ollama",
                    "label": "Ollama (Local / Free)",
                    "configured": cfg.ollama_enabled,
                    "default_model": DEFAULT_OLLAMA_MODEL,
                    "requires_key": False,
                },
                {
                    "id": "anthropic",
                    "label": "Anthropic (Claude API)",
                    "configured": cfg.anthropic_enabled,
                    "default_model": DEFAULT_ANTHROPIC_MODEL,
                    "requires_key": True,
                },
                {
                    "id": "openai",
                    "label": "OpenAI (GPT API)",
                    "configured": cfg.openai_enabled,
                    "default_model": DEFAULT_OPENAI_MODEL,
                    "requires_key": True,
                },
                {
                    "id": "gemini",
                    "label": "Google Gemini API",
                    "configured": cfg.gemini_enabled,
                    "default_model": DEFAULT_GEMINI_MODEL,
                    "requires_key": True,
                },
                {
                    "id": "openai_compat",
                    "label": "OpenAI-Compatible (LM Studio / OpenRouter / vLLM)",
                    "configured": bool(os.environ.get("LOCAL_LLM_BASE_URL", "").strip()),
                    "default_model": "local-model",
                    "requires_key": False,
                },
            ],
        }

    @app.post("/api/v1/ai/chat", tags=["ai"])
    def ai_chat(body: AIChatRequest, request: Request) -> dict[str, Any]:
        cfg: Settings = request.app.state.settings
        dash: DashboardState = request.app.state.dashboard
        role_provider = dash.role_providers.get("research_assistant", "ollama")
        keys_configured = any([cfg.anthropic_enabled, cfg.openai_enabled, cfg.gemini_enabled])
        sys_prompt = build_quant_system_prompt("research_assistant")
        messages = [
            Message(role="system", content=sys_prompt),
            Message(
                role="user",
                content=(
                    f"Backtest runs in memory: {len(dash.backtest_runs)}.\n"
                    f"Question: {body.question}"
                ),
            ),
        ]
        try:
            if role_provider == "anthropic" and cfg.anthropic_enabled:
                resp = AnthropicProvider(cfg.anthropic_api_key.get_secret_value()).complete(
                    messages
                )
                return {
                    "role": "research_assistant",
                    "provider": resp.provider,
                    "model": resp.model,
                    "mode": "live_llm",
                    "reply": resp.text,
                    "question": body.question,
                    "keys_configured": keys_configured,
                }
            if role_provider == "openai" and cfg.openai_enabled:
                resp = OpenAIProvider(cfg.openai_api_key.get_secret_value()).complete(messages)
                return {
                    "role": "research_assistant",
                    "provider": resp.provider,
                    "model": resp.model,
                    "mode": "live_llm",
                    "reply": resp.text,
                    "question": body.question,
                    "keys_configured": keys_configured,
                }
            if role_provider == "gemini" and cfg.gemini_enabled:
                resp = GeminiProvider(cfg.gemini_api_key.get_secret_value()).complete(messages)
                return {
                    "role": "research_assistant",
                    "provider": resp.provider,
                    "model": resp.model,
                    "mode": "live_llm",
                    "reply": resp.text,
                    "question": body.question,
                    "keys_configured": keys_configured,
                }
            if role_provider == "ollama" and os.environ.get("HELIX_ENABLE_LIVE_OLLAMA") == "1":
                resp = OllamaProvider(cfg.ollama_base_url).complete(messages)
                return {
                    "role": "research_assistant",
                    "provider": resp.provider,
                    "model": resp.model,
                    "mode": "live_llm",
                    "reply": resp.text,
                    "question": body.question,
                    "keys_configured": keys_configured,
                }
        except Exception as exc:
            logger.debug("Live LLM chat failed, falling back to offline playbook: %s", exc)

        return {
            "role": "research_assistant",
            "provider": role_provider,
            "model": "quant-playbook-rules",
            "mode": "offline_playbook",
            "reply": offline_playbook_response(
                body.question, context=f"{len(dash.backtest_runs)} backtest runs loaded"
            ),
            "question": body.question,
            "keys_configured": keys_configured,
        }

    @app.get("/api/v1/audit", tags=["audit"])
    def list_audit(
        request: Request,
        category: AuditCategory | None = None,
    ) -> dict[str, Any]:
        cfg: Settings = request.app.state.settings
        events = _audit(cfg).read_all(category=category)
        return {"events": [ev.model_dump(mode="json") for ev in reversed(events[-200:])]}

    @app.get("/api/v1/settings", tags=["settings"])
    def get_dashboard_settings(request: Request) -> dict[str, Any]:
        cfg: Settings = request.app.state.settings
        dash: DashboardState = request.app.state.dashboard
        store = EncryptedSettingsStore(cfg.helix_data_dir, cfg.helix_secret_key.get_secret_value())
        return {
            "mode": cfg.helix_mode,
            "features": cfg.feature_flags(),
            "encrypted_keys": store.configured_flags(MANAGED_SECRET_KEYS),
            "role_providers": dash.role_providers,
            "risk_limits": dash.risk_limits.model_dump(mode="json"),
            "auth_enabled": bool(os.environ.get("HELIX_AUTH_PASSWORD_HASH", "").strip()),
        }

    @app.put("/api/v1/settings/keys", tags=["settings"])
    def update_secret_key(body: SecretUpdateRequest, request: Request) -> dict[str, Any]:
        cfg: Settings = request.app.state.settings
        if body.key.upper() not in MANAGED_SECRET_KEYS:
            raise HTTPException(status_code=400, detail=f"Unsupported secret key: {body.key}")
        store = EncryptedSettingsStore(cfg.helix_data_dir, cfg.helix_secret_key.get_secret_value())
        try:
            store.set_secret(body.key, body.value)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        # Use the new key immediately: recompute from the base settings so clearing works too.
        request.app.state.settings = with_stored_secrets(base, MANAGED_SECRET_KEYS)
        return {"updated": body.key.upper(), "configured": bool(body.value.strip())}

    @app.put("/api/v1/settings/roles", tags=["settings"])
    def update_role(body: RoleUpdateRequest, request: Request) -> dict[str, Any]:
        dash: DashboardState = request.app.state.dashboard
        if body.provider not in {"anthropic", "openai", "gemini", "ollama"}:
            raise HTTPException(status_code=400, detail=f"Unsupported provider: {body.provider}")
        dash.role_providers[body.role] = body.provider
        return {"role_providers": dash.role_providers}

    @app.put("/api/v1/settings/risk", tags=["settings"])
    def update_risk_limits(body: RiskUpdateRequest, request: Request) -> dict[str, Any]:
        dash: DashboardState = request.app.state.dashboard
        if is_risk_loosened(dash.risk_limits, body.limits) and not body.confirm_loosen:
            raise HTTPException(
                status_code=400,
                detail="Loosening risk limits requires confirm_loosen=true",
            )
        dash.risk_limits = body.limits
        return {"risk_limits": dash.risk_limits.model_dump(mode="json")}

    @app.post("/api/v1/promotion/live-check", tags=["promotion"])
    def check_live_gate(body: LiveCheckRequest, request: Request) -> dict[str, Any]:
        cfg: Settings = request.app.state.settings
        status = evaluate_live_gate(
            helix_mode=cfg.helix_mode,
            promotion_passed=body.promotion_passed,
            confirmation_text=body.confirmation_text,
        )
        return {
            **status.model_dump(),
            "allowed": status.allowed,
            "effective_mode": status.effective_mode,
        }

    @app.post("/api/v1/promotion/evaluate", response_model=PromotionReport, tags=["promotion"])
    def evaluate_promotion(body: PromotionInput, request: Request) -> PromotionReport:
        cfg: Settings = request.app.state.settings
        return evaluate_promotion_gate(body, audit_log=_audit(cfg))

    @app.get("/api/v1/spaces", tags=["spaces"])
    def list_spaces(request: Request) -> dict[str, Any]:
        cfg: Settings = request.app.state.settings
        items = _spaces(cfg).list_spaces()
        return {
            "spaces": [s.model_dump(mode="json") for s in items],
            "total_equity": round(sum(s.equity for s in items), 2),
            "running_count": sum(1 for s in items if s.status == "running"),
            "cooldown_count": sum(1 for s in items if s.status in {"cooldown", "depleted"}),
        }

    @app.post("/api/v1/spaces", response_model=QuantSpace, tags=["spaces"])
    def create_space(body: CreateSpaceRequest, request: Request) -> QuantSpace:
        cfg: Settings = request.app.state.settings
        try:
            return _spaces(cfg).create_space(body)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/v1/spaces/{space_id}", response_model=QuantSpace, tags=["spaces"])
    def get_space(space_id: str, request: Request) -> QuantSpace:
        cfg: Settings = request.app.state.settings
        try:
            return _spaces(cfg).get_space(space_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/spaces/{space_id}/step", response_model=QuantSpace, tags=["spaces"])
    def step_space(space_id: str, body: SpaceStepRequest, request: Request) -> QuantSpace:
        cfg: Settings = request.app.state.settings
        try:
            return _spaces(cfg).step_space(space_id, steps=body.steps)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/spaces/{space_id}/toggle", response_model=QuantSpace, tags=["spaces"])
    def toggle_space(space_id: str, body: SpaceToggleRequest, request: Request) -> QuantSpace:
        cfg: Settings = request.app.state.settings
        try:
            return _spaces(cfg).toggle_status(space_id, body.status)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/spaces/{space_id}/liquidate", response_model=QuantSpace, tags=["spaces"])
    def liquidate_space(space_id: str, request: Request) -> QuantSpace:
        cfg: Settings = request.app.state.settings
        try:
            return _spaces(cfg).liquidate_all(space_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/spaces/{space_id}/reset", response_model=QuantSpace, tags=["spaces"])
    def reset_space(space_id: str, request: Request) -> QuantSpace:
        cfg: Settings = request.app.state.settings
        try:
            return _spaces(cfg).reset_space(space_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/spaces/{space_id}/transfer", response_model=QuantSpace, tags=["spaces"])
    def transfer_space(
        space_id: str,
        body: SpaceTransferRequest,
        request: Request,
    ) -> QuantSpace:
        cfg: Settings = request.app.state.settings
        try:
            return _spaces(cfg).transfer_capital(space_id, body.amount)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/v1/funding/status", tags=["funding"])
    def funding_status(request: Request) -> dict[str, Any]:
        cfg: Settings = request.app.state.settings
        spaces = _spaces(cfg).list_spaces()
        return {
            "mode": cfg.helix_mode,
            "custody": "zero_custody_broker_direct",
            "live_broker_locked": cfg.helix_mode != "live",
            "paper_spaces_equity": round(sum(s.equity for s in spaces), 2),
            "paper_spaces_count": len(spaces),
            "brokers": [
                {
                    "id": "alpaca_paper",
                    "name": "Alpaca Paper (Free)",
                    "asset_classes": ["US Stocks", "ETFs", "Crypto"],
                    "configured": cfg.alpaca_enabled,
                    "paper_default": cfg.alpaca_paper,
                    "funding_url": "https://app.alpaca.markets/",
                    "funding_method": (
                        "Free $100k virtual balance (ACH/Wire only for live accounts)"
                    ),
                },
                {
                    "id": "ccxt_sandbox",
                    "name": f"{cfg.ccxt_exchange.title()} / ccxt Sandbox",
                    "asset_classes": ["Crypto Spot"],
                    "configured": cfg.ccxt_enabled,
                    "paper_default": cfg.ccxt_sandbox,
                    "funding_url": "https://www.kraken.com/",
                    "funding_method": "Use trade-only API keys — NEVER enable withdrawal scope",
                },
            ],
            "security_checklist": [
                (
                    "Deposit real money only at regulated brokerages — "
                    "never enter bank/card info here."
                ),
                "Create trade-only API keys with withdrawal permissions disabled.",
                "Whitelist your server IP at the broker and set HELIX_ALLOWED_IPS on the API.",
                "Live orders stay blocked until HELIX_MODE=live + Phase 9 gate + typed phrase.",
            ],
        }

    @app.delete("/api/v1/spaces/{space_id}", tags=["spaces"])
    def delete_space(space_id: str, request: Request) -> dict[str, str]:
        cfg: Settings = request.app.state.settings
        try:
            _spaces(cfg).delete_space(space_id)
            return {"deleted": space_id}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/auth/login", tags=["auth"])
    def auth_login(body: LoginRequest, request: Request) -> dict[str, Any]:
        cfg: Settings = request.app.state.settings
        pw_hash = os.environ.get("HELIX_AUTH_PASSWORD_HASH", "").strip()
        if not pw_hash:
            raise HTTPException(
                status_code=400, detail="Auth not configured (HELIX_AUTH_PASSWORD_HASH unset)"
            )
        if not verify_password(body.password, pw_hash):
            raise HTTPException(status_code=401, detail="Invalid credentials")
        totp_secret = os.environ.get("HELIX_AUTH_TOTP_SECRET", "").strip()
        if not verify_totp(totp_secret, body.totp_code):
            raise HTTPException(status_code=401, detail="Invalid TOTP code")
        token = create_session_token("admin", cfg.helix_secret_key.get_secret_value())
        return {"token": token, "subject": "admin"}

    @app.websocket("/ws/live")
    async def ws_live(websocket: WebSocket) -> None:
        await websocket.accept()
        dash: DashboardState = app.state.dashboard
        dash.ws_clients.append(websocket)
        cfg: Settings = app.state.settings
        try:
            await websocket.send_json(
                {
                    "type": "status",
                    "mode": cfg.helix_mode,
                    "halted": _ks(cfg).is_halted(),
                    "version": __version__,
                }
            )
            while True:
                msg = await websocket.receive_text()
                await websocket.send_json({"type": "pong", "echo": msg})
        except WebSocketDisconnect:
            if websocket in dash.ws_clients:
                dash.ws_clients.remove(websocket)

    return app


def __getattr__(name: str) -> FastAPI:
    """Build `app` on first use, so importing this module never touches the data directory."""
    if name == "app":
        instance = create_app()
        globals()["app"] = instance
        return instance
    raise AttributeError(name)
