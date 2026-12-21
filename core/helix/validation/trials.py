"""Append-only trial registry tracking total experiments automatically for DSR."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from pydantic import BaseModel


def hash_params(params: dict[str, object]) -> str:
    """Stable SHA-256 hash of a strategy parameter dict."""
    canonical = json.dumps(params, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()[:16]


class TrialRecord(BaseModel):
    """Single logged research trial."""

    timestamp: datetime
    strategy_family: str
    params_hash: str
    sharpe: float
    bars: int
    params: dict[str, object]


class TrialRegistry:
    """Append-only JSONL registry counting every tested variant for multiple-testing correction."""

    def __init__(self, audit_dir: Path) -> None:
        self.audit_dir = Path(audit_dir)
        self.audit_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.audit_dir / "trials.jsonl"

    def log_trial(
        self,
        *,
        strategy_family: str,
        params: dict[str, object],
        sharpe: float,
        bars: int,
    ) -> TrialRecord:
        record = TrialRecord(
            timestamp=datetime.now(tz=UTC),
            strategy_family=strategy_family,
            params_hash=hash_params(params),
            sharpe=float(sharpe),
            bars=int(bars),
            params=params,
        )
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record.model_dump(mode="json")) + "\n")
        return record

    def load_trials(self, strategy_family: str | None = None) -> list[TrialRecord]:
        if not self.path.exists():
            return []
        rows: list[TrialRecord] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = TrialRecord.model_validate_json(line)
            if strategy_family is None or rec.strategy_family == strategy_family:
                rows.append(rec)
        return rows

    def trial_count(self, strategy_family: str | None = None) -> int:
        return len(self.load_trials(strategy_family=strategy_family))

    def sharpe_variance(self, strategy_family: str | None = None) -> float:
        trials = self.load_trials(strategy_family=strategy_family)
        if len(trials) < 2:
            return 0.0
        vals = np.array([t.sharpe for t in trials], dtype=np.float64)
        return float(np.var(vals, ddof=1))
