"""Background worker entrypoint using APScheduler (v1).

Later phases register data ingestion, reconciliation, and paper/live loop jobs here.
"""

from __future__ import annotations

import logging
import signal
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from types import FrameType

from apscheduler.schedulers.blocking import BlockingScheduler

from helix import __version__
from helix.config import Settings, get_settings

logger = logging.getLogger(__name__)


def default_heartbeat_path() -> Path:
    """Return the platform temp path used for worker liveness heartbeats."""
    return Path(tempfile.gettempdir()) / "helix_worker.heartbeat"


def write_heartbeat(path: Path | None = None, now: datetime | None = None) -> Path:
    """Write an ISO-8601 UTC timestamp to the heartbeat file."""
    target = path or default_heartbeat_path()
    timestamp = (now or datetime.now(tz=UTC)).isoformat()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"{timestamp}\n", encoding="utf-8")
    logger.debug("Worker heartbeat written path=%s timestamp=%s", target, timestamp)
    return target


def build_scheduler(settings: Settings, heartbeat_path: Path | None = None) -> BlockingScheduler:
    """Create the APScheduler instance with the baseline heartbeat job."""
    scheduler = BlockingScheduler(timezone="UTC")
    scheduler.add_job(
        write_heartbeat,
        trigger="interval",
        seconds=settings.helix_worker_heartbeat_seconds,
        kwargs={"path": heartbeat_path},
        id="heartbeat",
        name="Worker liveness heartbeat",
        replace_existing=True,
        next_run_time=datetime.now(tz=UTC),
    )
    return scheduler


def run_worker(settings: Settings | None = None, heartbeat_path: Path | None = None) -> None:
    """Start the blocking scheduler and exit cleanly on SIGINT/SIGTERM."""
    cfg = settings or get_settings()
    logging.basicConfig(level=getattr(logging, cfg.helix_log_level, logging.INFO))
    logger.info(
        "Starting quAIntitative worker version=%s mode=%s heartbeat_s=%s",
        __version__,
        cfg.helix_mode,
        cfg.helix_worker_heartbeat_seconds,
    )
    write_heartbeat(path=heartbeat_path)
    scheduler = build_scheduler(cfg, heartbeat_path=heartbeat_path)

    def _handle_stop(signum: int, _frame: FrameType | None) -> None:
        logger.info("Received signal %s; stopping worker scheduler", signum)
        if scheduler.running:
            scheduler.shutdown(wait=False)

    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("quAIntitative worker stopped")


if __name__ == "__main__":
    run_worker()
