from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

import polars as pl

_SAFE_TOKEN_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_token(value: str) -> str:
    cleaned = _SAFE_TOKEN_RE.sub("_", value.strip().upper())
    return cleaned or "UNKNOWN"


def _safe_lower(value: str) -> str:
    cleaned = _SAFE_TOKEN_RE.sub("_", value.strip().lower())
    return cleaned or "unknown"


def _atomic_write_parquet(frame: pl.DataFrame, target: Path) -> None:
    """Write a Polars DataFrame to Parquet atomically via temp file + replace."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".helix_", suffix=".parquet", dir=target.parent)
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        frame.write_parquet(tmp_path)
        os.replace(tmp_path, target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _merge_and_write(
    target: Path,
    new_frame: pl.DataFrame,
    key_cols: list[str],
    sort_cols: list[str],
) -> int:
    """Append new rows to an existing Parquet partition, deduplicating on key_cols."""
    if new_frame.is_empty():
        return 0
    if target.exists():
        existing = pl.read_parquet(target)
        combined = pl.concat([existing, new_frame], how="diagonal_relaxed")
    else:
        combined = new_frame
    deduped = combined.unique(subset=key_cols, keep="last").sort(sort_cols)
    _atomic_write_parquet(deduped, target)
    return new_frame.height
