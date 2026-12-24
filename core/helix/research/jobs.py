"""Background jobs with live progress, cancellation, and a record that survives restarts."""

from __future__ import annotations

import json
import logging
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from helix.data.history import DataUnavailableError
from helix.fsio import atomic_write_text

logger = logging.getLogger(__name__)
JobStatus = Literal["queued", "running", "done", "failed", "cancelled"]
_KEEP = 200


class JobCancelledError(RuntimeError):
    """Raised inside a job at its next progress report after the user cancels it."""


class Job(BaseModel):
    id: str
    kind: str
    title: str
    subject: str = ""  # id of what it works on, since a name can change meanwhile
    status: JobStatus = "queued"
    progress: float = 0.0
    message: str = "Waiting to start"
    result: dict[str, Any] | None = None
    error: str = ""
    created_at: datetime
    finished_at: datetime | None = None


Reporter = Callable[[float, str], None]


class JobRunner:
    """Runs jobs on a small thread pool. Progress calls double as cancellation points."""

    def __init__(self, data_dir: Path, *, workers: int = 3) -> None:
        self._path = Path(data_dir) / "jobs.json"
        self._lock = threading.RLock()
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="helix-job")
        self._cancel: set[str] = set()
        self._jobs: dict[str, Job] = {}
        if self._path.exists():
            try:
                rows = json.loads(self._path.read_text(encoding="utf-8"))
                self._jobs = {r["id"]: Job.model_validate(r) for r in rows}
            except (OSError, ValueError, KeyError, TypeError):
                logger.warning("Job history could not be read; starting a new one")
        for job in self._jobs.values():
            if job.status in {"queued", "running"}:
                job.status, job.error = "failed", "The app was closed before this finished."

    def _save(self) -> None:
        newest = sorted(self._jobs.values(), key=lambda j: j.created_at)[-_KEEP:]
        self._jobs = {j.id: j for j in newest}
        atomic_write_text(self._path, json.dumps([j.model_dump(mode="json") for j in newest]))

    def submit(
        self,
        kind: str,
        title: str,
        work: Callable[[Reporter], dict[str, Any]],
        subject: str = "",
    ) -> Job:
        """Queue `work`; it receives a progress reporter and returns a JSON-safe result."""
        job = Job(
            id=uuid.uuid4().hex[:12],
            kind=kind,
            title=title,
            subject=subject,
            created_at=datetime.now(tz=UTC),
        )
        with self._lock:
            self._jobs[job.id] = job
            self._save()
        self._pool.submit(self._run, job, work)
        return job.model_copy()

    def _run(self, job: Job, work: Callable[[Reporter], dict[str, Any]]) -> None:
        def report(fraction: float, message: str) -> None:
            with self._lock:
                if job.id in self._cancel:
                    raise JobCancelledError
                job.progress, job.message = min(max(fraction, 0.0), 1.0), message

        try:
            report(0.0, "Starting")
            with self._lock:
                job.status = "running"
            result = work(report)
            with self._lock:
                job.status, job.progress, job.message, job.result = "done", 1.0, "Done", result
        except JobCancelledError:
            with self._lock:
                job.status, job.message = "cancelled", "Cancelled"
        except (ValueError, KeyError, DataUnavailableError) as exc:
            with self._lock:  # expected problems: the message is written for the user
                job.status, job.error = "failed", str(exc.args[0] if exc.args else exc)
        except Exception as exc:
            logger.exception("Job %s failed", job.kind)
            with self._lock:
                job.status = "failed"
                job.error = f"Unexpected error ({type(exc).__name__}). Details are in the log."
        finally:
            with self._lock:
                job.finished_at = datetime.now(tz=UTC)
                self._cancel.discard(job.id)
                self._save()

    def cancel(self, job_id: str) -> Job:
        with self._lock:
            job = self._jobs[job_id]
            if job.status in {"queued", "running"}:
                self._cancel.add(job_id)
                job.message = "Cancelling"
            return job.model_copy()

    def get(self, job_id: str) -> Job:
        with self._lock:
            return self._jobs[job_id].model_copy()

    def list_jobs(self, limit: int = 50) -> list[Job]:
        with self._lock:
            rows = sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)
            return [j.model_copy() for j in rows[:limit]]

    def shutdown(self) -> None:
        with self._lock:
            self._cancel |= {j.id for j in self._jobs.values() if j.status in {"queued", "running"}}
        self._pool.shutdown(wait=False, cancel_futures=True)
