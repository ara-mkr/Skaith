"""Every run is written down, failures included. `trials.jsonl` is committed."""

from __future__ import annotations

import fcntl
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
LOG = ROOT / "trials.jsonl"
RESULTS = ROOT / "results"


def commit() -> str:
    if frozen := os.environ.get("TRIAL_COMMIT"):
        return frozen
    out = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT
    )
    return out.stdout.strip()


def record(phase: str, name: str, outcome: str, **facts: Any) -> None:
    """Append one line. `outcome` is pass, fail, done or error."""
    row = {
        "at": datetime.now(tz=UTC).isoformat(timespec="seconds"), "commit": commit(),
        "phase": phase, "name": name, "outcome": outcome, **facts,
    }  # fmt: skip
    with LOG.open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.write(json.dumps(row, default=str) + "\n")


def save(name: str, body: Any) -> None:
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{name}.json").write_text(json.dumps(body, indent=1, default=str) + "\n")
