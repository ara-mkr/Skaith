"""FastAPI application entrypoint for Helix Quant."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from helix import __version__
from helix.audit import AuditLog
from helix.config import HelixMode, Settings, get_settings
from helix.risk import KillSwitch, KillSwitchState

logger = logging.getLogger(__name__)


class DatabaseHealth(BaseModel):
    """Non-secret database health summary."""

    dialect: str
    status: Literal["ok", "unavailable"]


class HealthResponse(BaseModel):
    """Payload returned by GET /health."""

    status: Literal["ok"]
    version: str
    mode: HelixMode
    database: DatabaseHealth
    features: dict[str, bool]


class RootResponse(BaseModel):
    """Payload returned by GET /."""

    service: str
    version: str
    mode: HelixMode
    docs: str
    health: str


class KillRequest(BaseModel):
    """Request body for POST /api/v1/risk/kill."""

    reason: str = "api_manual_kill"
    flatten: bool = False


class KillResetRequest(BaseModel):
    """Request body for POST /api/v1/risk/reset."""

    confirmation: str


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
    resolved = settings or get_settings()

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

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.settings = resolved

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
        return KillSwitch(cfg.helix_data_dir, audit_log=AuditLog(cfg.helix_data_dir)).state()

    @app.post("/api/v1/risk/kill", tags=["risk"])
    def trigger_kill(body: KillRequest, request: Request) -> dict[str, object]:
        cfg: Settings = request.app.state.settings
        ks = KillSwitch(cfg.helix_data_dir, audit_log=AuditLog(cfg.helix_data_dir))
        return ks.trigger(body.reason, flatten=body.flatten)

    @app.post("/api/v1/risk/reset", response_model=KillSwitchState, tags=["risk"])
    def reset_kill(body: KillResetRequest, request: Request) -> KillSwitchState:
        cfg: Settings = request.app.state.settings
        ks = KillSwitch(cfg.helix_data_dir, audit_log=AuditLog(cfg.helix_data_dir))
        try:
            return ks.reset(body.confirmation)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return app


app = create_app()
