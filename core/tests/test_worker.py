"""Tests for the APScheduler worker heartbeat scaffolding."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from helix.config import Settings
from helix.worker import build_scheduler, write_heartbeat


def test_write_heartbeat_creates_timestamp_file(tmp_path: Path) -> None:
    """write_heartbeat writes an ISO-8601 UTC timestamp to the requested path."""
    target = tmp_path / "hb" / "worker.heartbeat"
    fixed_time = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)

    written = write_heartbeat(path=target, now=fixed_time)

    assert written == target
    assert target.read_text(encoding="utf-8").strip() == fixed_time.isoformat()


def test_build_scheduler_registers_heartbeat_job(tmp_path: Path) -> None:
    """Scheduler includes the baseline heartbeat job with configured interval."""
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        helix_worker_heartbeat_seconds=15.0,
    )
    scheduler = build_scheduler(settings, heartbeat_path=tmp_path / "worker.heartbeat")
    job = scheduler.get_job("heartbeat")
    assert job is not None
    assert job.name == "Worker liveness heartbeat"
