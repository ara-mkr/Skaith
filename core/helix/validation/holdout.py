"""Locked holdout guard sealing the most recent 20% of history.

Research tools must use `research_slice(...)`. The holdout slice can be evaluated
strictly ONCE per `(strategy_id, version)` via `evaluate_holdout_once(...)`, and
every attempt/evaluation is appended to `holdout_access.jsonl`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import TypeVar

import polars as pl
from pydantic import BaseModel

T = TypeVar("T")


class HoldoutViolationError(RuntimeError):
    """Raised when research code attempts to touch locked holdout timestamps."""


class HoldoutAlreadyUsedError(HoldoutViolationError):
    """Raised when a strategy version attempts to evaluate the locked holdout twice."""


class HoldoutAccessRecord(BaseModel):
    """Append-only audit record of a single holdout gate evaluation."""

    timestamp: datetime
    strategy_id: str
    version: str
    holdout_start: datetime
    holdout_end: datetime
    summary: dict[str, object]


class HoldoutGuard:
    """Enforces sealed holdout isolation and single-use promotion gate access."""

    def __init__(self, audit_dir: Path, *, holdout_fraction: float = 0.20) -> None:
        if not 0.0 < holdout_fraction < 0.5:
            raise ValueError("holdout_fraction must be strictly between 0 and 0.5")
        self.audit_dir = Path(audit_dir)
        self.audit_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.audit_dir / "holdout_access.jsonl"
        self.holdout_fraction = holdout_fraction

    def split_cutoff(self, bars: pl.DataFrame) -> datetime:
        """Compute the UTC timestamp separating research (first 80%) and holdout (last 20%)."""
        if bars.is_empty():
            raise ValueError("Cannot compute holdout split on empty DataFrame")
        unique_ts = bars["event_time"].unique().sort().to_list()
        if len(unique_ts) < 5:
            raise ValueError("Need at least 5 distinct timestamps to seal a holdout window")
        cutoff_idx = max(1, int(len(unique_ts) * (1.0 - self.holdout_fraction)))
        cutoff = unique_ts[cutoff_idx]
        if not isinstance(cutoff, datetime):
            raise TypeError(f"Expected datetime event_time, got {type(cutoff).__name__}")
        if cutoff.tzinfo is None:
            return cutoff.replace(tzinfo=UTC)
        return cutoff.astimezone(UTC)

    def research_slice(self, bars: pl.DataFrame) -> pl.DataFrame:
        """Return only the unsealed research portion (`event_time < cutoff`)."""
        cutoff = self.split_cutoff(bars)
        return bars.filter(pl.col("event_time") < cutoff)

    def assert_no_holdout_leak(self, research_bars: pl.DataFrame, full_bars: pl.DataFrame) -> None:
        """Raise `HoldoutViolationError` if `research_bars` contains sealed timestamps."""
        cutoff = self.split_cutoff(full_bars)
        leaked = research_bars.filter(pl.col("event_time") >= cutoff)
        if not leaked.is_empty():
            raise HoldoutViolationError(
                f"Research dataset contains {leaked.height} rows inside sealed holdout "
                f"(>= {cutoff.isoformat()})"
            )

    def load_access_log(self) -> list[HoldoutAccessRecord]:
        """Read all logged holdout evaluations."""
        if not self.log_path.exists():
            return []
        records: list[HoldoutAccessRecord] = []
        for line in self.log_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                records.append(HoldoutAccessRecord.model_validate_json(line))
        return records

    def has_been_used(self, strategy_id: str, version: str) -> bool:
        return any(
            rec.strategy_id == strategy_id and rec.version == version
            for rec in self.load_access_log()
        )

    def evaluate_holdout_once(
        self,
        *,
        strategy_id: str,
        version: str,
        full_bars: pl.DataFrame,
        evaluator: Callable[[pl.DataFrame], tuple[T, dict[str, object]]],
        cutoff: datetime | None = None,
    ) -> T:
        """Run `evaluator` on the locked holdout slice strictly once per strategy version.

        Pass a pinned `cutoff` when the same idea is revisited over time; the computed split
        moves forward as new bars arrive and would slowly leak holdout data into research.
        """
        if self.has_been_used(strategy_id, version):
            raise HoldoutAlreadyUsedError(
                f"Holdout already consumed for {strategy_id}@{version}; "
                "bump version only with a genuinely new hypothesis."
            )
        cutoff = cutoff or self.split_cutoff(full_bars)
        holdout_bars = full_bars.filter(pl.col("event_time") >= cutoff)
        end_ts = holdout_bars["event_time"].max()
        assert isinstance(end_ts, datetime)  # noqa: S101 - non-empty guaranteed by split_cutoff
        if end_ts.tzinfo is None:
            end_ts = end_ts.replace(tzinfo=UTC)

        result, summary = evaluator(holdout_bars)
        record = HoldoutAccessRecord(
            timestamp=datetime.now(tz=UTC),
            strategy_id=strategy_id,
            version=version,
            holdout_start=cutoff,
            holdout_end=end_ts.astimezone(UTC),
            summary=summary,
        )
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record.model_dump(mode="json")) + "\n")
        return result
