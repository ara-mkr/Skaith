from __future__ import annotations

_ALLOWED_SQL_COLS = frozenset(
    {
        "source",
        "symbol",
        "timeframe",
        "event_time",
        "known_time",
        "action_type",
        "ex_date",
        "content_hash",
        "accession_number",
        "series_id",
        "observation_date",
        "universe",
        "start_date",
    }
)


def _validate_col_list(expr: str) -> str:
    cols = [part.strip() for part in expr.split(",") if part.strip()]
    for col in cols:
        if col not in _ALLOWED_SQL_COLS:
            raise ValueError(f"Disallowed SQL column identifier: {col}")
    return ", ".join(cols)
