from __future__ import annotations

import hashlib
from datetime import UTC, datetime


def ensure_utc(value: datetime) -> datetime:
    """Validate that a datetime is timezone-aware and normalize it to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamps must be timezone-aware UTC datetimes")
    return value.astimezone(UTC)


def compute_content_hash(*parts: str) -> str:
    """Compute a deterministic SHA-256 hex digest for deduplication and caching."""
    payload = "\x1f".join(parts).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
