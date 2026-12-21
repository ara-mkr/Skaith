"""FRED/ALFRED macroeconomic series adapter preserving vintage known_time."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime

import httpx

from helix.config import Settings
from helix.data.sources import DataSourceConfigError
from helix.domain.types import MacroObservation

_FRED_OBSERVATIONS_URL = "https://api.stlouisfed.org/fred/series/observations"


class FredDataSource:
    """Fetch FRED macroeconomic observations stamped with ALFRED vintage dates."""

    def __init__(self, api_key: str, *, client: httpx.Client | None = None) -> None:
        self._api_key = api_key
        self._client = client

    @classmethod
    def from_settings(cls, settings: Settings) -> FredDataSource:
        if not settings.fred_enabled:
            raise DataSourceConfigError("FRED API key missing. Set FRED_API_KEY in .env.")
        return cls(api_key=settings.fred_api_key.get_secret_value())

    def fetch_series(
        self,
        series_ids: Sequence[str],
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        realtime_start: date | None = None,
        realtime_end: date | None = None,
    ) -> list[MacroObservation]:
        """Fetch macro series observations; skips '.' missing-value placeholders."""
        owns_client = self._client is None
        client = self._client or httpx.Client(timeout=30.0)
        observations: list[MacroObservation] = []
        try:
            for series_id in series_ids:
                sid = series_id.upper()
                params: dict[str, str] = {
                    "series_id": sid,
                    "api_key": self._api_key,
                    "file_type": "json",
                }
                if start_date is not None:
                    params["observation_start"] = start_date.isoformat()
                if end_date is not None:
                    params["observation_end"] = end_date.isoformat()
                if realtime_start is not None:
                    params["realtime_start"] = realtime_start.isoformat()
                if realtime_end is not None:
                    params["realtime_end"] = realtime_end.isoformat()

                resp = client.get(_FRED_OBSERVATIONS_URL, params=params)
                resp.raise_for_status()
                for row in resp.json().get("observations", []):
                    raw_val = str(row.get("value", ".")).strip()
                    if raw_val in {"", "."}:
                        continue
                    obs_date = date.fromisoformat(str(row["date"]))
                    rt_raw = row.get("realtime_start")
                    rt_date = date.fromisoformat(str(rt_raw)) if rt_raw else obs_date
                    event_time = datetime(obs_date.year, obs_date.month, obs_date.day, tzinfo=UTC)
                    # Conservative end-of-day vintage date so releases never leak early.
                    known_date = max(obs_date, rt_date)
                    known_time = datetime(
                        known_date.year,
                        known_date.month,
                        known_date.day,
                        23,
                        59,
                        59,
                        tzinfo=UTC,
                    )
                    observations.append(
                        MacroObservation(
                            source="fred",
                            series_id=sid,
                            event_time=event_time,
                            known_time=known_time,
                            observation_date=obs_date,
                            value=float(raw_val),
                        )
                    )
        finally:
            if owns_client:
                client.close()

        return observations
