"""FastAPI application entrypoint exposing health, risk, data, backtest, AI, audit, and WS."""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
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
from helix.ai.providers.base import LLMProvider
from helix.ai.quant_playbook import serialize_playbook
from helix.api.auth import create_session_token, verify_password, verify_totp
from helix.api.hand_routes import router as hand_router
from helix.api.more_routes import router as more_router
from helix.api.routes import require_passcode, router
from helix.api.routes.broker import callback_address
from helix.api.secrets_store import (
    EncryptedSettingsStore,
    ensure_secret_key,
    with_stored_secrets,
)
from helix.api.security import SecurityFirewallMiddleware
from helix.api.services import Services
from helix.api.state import (
    MANAGED_SECRET_KEYS,
    TIMEFRAME_STEPS,
    build_watchlist,
    is_risk_loosened,
)
from helix.api.voice_routes import router as voice_router
from helix.audit import AuditCategory, AuditLog
from helix.config import HelixMode, Settings, get_settings
from helix.data.history import normalize_symbol
from helix.data.sources.free_market import fetch_free_bars, fetch_free_macro
from helix.execution import (
    PromotionInput,
    PromotionReport,
    evaluate_live_gate,
    evaluate_promotion_gate,
)
from helix.eye.more import More
from helix.risk import KillSwitch, KillSwitchState, RiskLimits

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


class SecretUpdateRequest(BaseModel):
    key: str
    value: str
    passcode: str = ""


class RiskUpdateRequest(BaseModel):
    limits: RiskLimits
    confirm_loosen: bool = False
    passcode: str = ""


class EnsembleRunRequest(BaseModel):
    question: str
    config: EnsembleConfig | None = None


class LoginRequest(BaseModel):
    password: str
    totp_code: str = ""


class LiveCheckRequest(BaseModel):
    promotion_passed: bool = False
    confirmation_text: str = ""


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
    base = ensure_secret_key(settings or get_settings())
    resolved = with_stored_secrets(base, MANAGED_SECRET_KEYS)
    svc = Services(resolved)
    more = More(
        resolved.helix_data_dir,
        settings=lambda: svc.settings,
        hear_sound=svc.voice.hear_sound,
        hear_pcm=svc.voice.hear,
        can_hear=lambda: svc.voice.possible and svc.voice.pack.state().status == "ready",
    )
    more.join(svc.watcher)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        logging.basicConfig(level=getattr(logging, resolved.helix_log_level, logging.INFO))
        logger.info(
            "Starting Skaith API version=%s mode=%s features=%s",
            __version__,
            resolved.helix_mode,
            resolved.feature_flags(),
        )
        svc.start()
        if svc.is_primary:
            more.start()
        try:
            yield
        finally:
            more.stop()
            svc.stop()
        logger.info("Shutting down Skaith API")

    app = FastAPI(
        title="Skaith API",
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
    app.state.services = svc
    app.state.more = more
    app.include_router(router)
    app.include_router(hand_router)
    app.include_router(voice_router)
    app.include_router(more_router)

    def _audit(cfg: Settings) -> AuditLog:
        return AuditLog(cfg.helix_data_dir)

    def _ks(cfg: Settings) -> KillSwitch:
        return KillSwitch(cfg.helix_data_dir, audit_log=_audit(cfg))

    def save_key(name: str, value: str) -> None:
        """Keep a key encrypted and use it at once. An empty value forgets it."""
        EncryptedSettingsStore(
            base.helix_data_dir, base.helix_secret_key.get_secret_value()
        ).set_secret(name, value)
        # Recompute from the base settings, so clearing works too.
        app.state.settings = with_stored_secrets(base, MANAGED_SECRET_KEYS)
        svc.settings = app.state.settings

    svc.save_key = save_key

    web_dir = os.environ.get("HELIX_WEB_DIR", "").strip()

    @app.get("/api", response_model=RootResponse, tags=["meta"])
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
    def trigger_kill(body: KillRequest) -> dict[str, object]:
        """Halt all new trading. With `flatten`, also queue the sale of every holding."""
        return svc.kill_switch.trigger(
            body.reason,
            cancel_all_fn=lambda: svc.desk.cancel_waiting() + svc.hand.cancel_waiting(),
            flatten_fn=lambda: svc.desk.liquidate_all() + svc.hand.sell_everything(),
            flatten=body.flatten,
        )

    @app.post("/api/v1/risk/reset", response_model=KillSwitchState, tags=["risk"])
    def reset_kill(body: KillResetRequest, request: Request) -> KillSwitchState:
        cfg: Settings = request.app.state.settings
        try:
            return _ks(cfg).reset(body.confirmation)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/v1/bars", tags=["market"])
    def bars(symbol: str = "SPY", count: int = 500, timeframe: str = "1D") -> dict[str, Any]:
        """Real chart bars. When none can be loaded this fails; it never invents prices."""
        try:
            sym = normalize_symbol(symbol)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        tf = timeframe if timeframe in TIMEFRAME_STEPS else "1D"
        live = fetch_free_bars(sym, count=max(10, min(count, 5000)), timeframe=tf)
        if live is None:
            raise HTTPException(status_code=503, detail=f"No prices available for {sym} right now")
        items, source = live
        return {
            "symbol": sym,
            "timeframe": tf,
            "count": len(items),
            "source": source,
            "bars": items,
        }

    @app.get("/api/v1/watchlist", tags=["market"])
    def watchlist() -> dict[str, Any]:
        return {"items": build_watchlist()}

    @app.get("/api/v1/market/macro", tags=["dashboard"])
    def market_macro() -> dict[str, Any]:
        return fetch_free_macro()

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
        return {
            "config": svc.preferences.current.ensemble.model_dump(mode="json"),
            "strategies": describe_strategies(),
        }

    @app.put("/api/v1/ai/ensemble", tags=["ai"])
    def update_ensemble_config(body: EnsembleConfig, request: Request) -> dict[str, Any]:
        return {"config": svc.preferences.update(ensemble=body).ensemble.model_dump(mode="json")}

    @app.post("/api/v1/ai/ensemble/run", response_model=EnsembleResult, tags=["ai"])
    def run_ai_ensemble(body: EnsembleRunRequest, request: Request) -> EnsembleResult:
        cfg: Settings = request.app.state.settings
        active_cfg = body.config or svc.preferences.current.ensemble

        def _resolve(name: str) -> LLMProvider | None:
            choice = svc.build_provider(name, "")
            return choice[0] if choice else None

        result = run_ensemble(
            body.question,
            active_cfg,
            _resolve,
            context=f"{len(svc.lab.list_runs())} evidence reports on file",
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

    @app.get("/api/v1/audit", tags=["audit"])
    def list_audit(
        request: Request,
        category: AuditCategory | None = None,
        limit: Annotated[int, Query(ge=1, le=5000)] = 200,
    ) -> dict[str, Any]:
        cfg: Settings = request.app.state.settings
        events = _audit(cfg).read_all(category=category)
        return {
            "events": [ev.model_dump(mode="json") for ev in reversed(events[-limit:])],
            "total": len(events),
        }

    @app.get("/api/v1/settings", tags=["settings"])
    def get_dashboard_settings(request: Request) -> dict[str, Any]:
        cfg: Settings = request.app.state.settings
        store = EncryptedSettingsStore(cfg.helix_data_dir, cfg.helix_secret_key.get_secret_value())
        return {
            "mode": cfg.helix_mode,
            "features": cfg.feature_flags(),
            "encrypted_keys": store.configured_flags(MANAGED_SECRET_KEYS),
            "key_endings": store.endings(MANAGED_SECRET_KEYS),
            "ai": svc.ai_status(),
            "notify": svc.preferences.current.notify.model_dump(),
            "broker_callback": callback_address(request),
            "passcode_set": svc.passcode.is_set,
            "risk_limits": svc.preferences.current.risk_limits.model_dump(mode="json"),
            "data_dir": str(Path(cfg.helix_data_dir).resolve()),
            "price_files": len(svc.history.inventory()),
            "auth_enabled": bool(os.environ.get("HELIX_AUTH_PASSWORD_HASH", "").strip()),
        }

    @app.put("/api/v1/settings/keys", tags=["settings"])
    def update_secret_key(body: SecretUpdateRequest) -> dict[str, Any]:
        if body.key.upper() not in MANAGED_SECRET_KEYS:
            raise HTTPException(status_code=400, detail=f"Unsupported secret key: {body.key}")
        if body.key.upper().startswith("ALPACA_LIVE"):
            require_passcode(svc, body.passcode)
        try:
            save_key(body.key, body.value)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"updated": body.key.upper(), "configured": bool(body.value.strip())}

    @app.put("/api/v1/settings/risk", tags=["settings"])
    def update_risk_limits(body: RiskUpdateRequest, request: Request) -> dict[str, Any]:
        if is_risk_loosened(svc.preferences.current.risk_limits, body.limits):
            if not body.confirm_loosen:
                raise HTTPException(
                    status_code=400,
                    detail="Loosening risk limits requires confirm_loosen=true",
                )
            if svc.passcode.is_set:
                require_passcode(svc, body.passcode)
        svc.preferences.update(risk_limits=body.limits)
        svc.audit.append(
            category="risk", action="limits_changed", payload=body.limits.model_dump(mode="json")
        )
        return {"risk_limits": body.limits.model_dump(mode="json")}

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
            return

    if web_dir:
        # Mounted last so that every API route above wins. Used by the desktop app.
        app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")
    else:
        app.add_api_route("/", root, response_model=RootResponse, tags=["meta"])
    return app


def __getattr__(name: str) -> FastAPI:
    """Build `app` on first use, so importing this module never touches the data directory."""
    if name == "app":
        instance = create_app()
        globals()["app"] = instance
        return instance
    raise AttributeError(name)
