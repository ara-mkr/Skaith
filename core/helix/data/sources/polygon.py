"""Optional Polygon.io historical aggregates adapter (raw/unadjusted prices)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

import httpx

from helix.config import Settings
from helix.data.sources import DataSourceConfigError
from helix.data.store import asset_class_for_symbol
from helix.domain.types import Bar, Timeframe, ensure_utc

_POLYGON_BASE_URL = "https://api.polygon.io"

_TF_MULTIPLIER_SPAN: dict[Timeframe, tuple[int, str]] = {
    Timeframe.M1: (1, "minute"),
    Timeframe.M5: (5, "minute"),
    Timeframe.M15: (15, "minute"),
    Timeframe.M30: (30, "minute"),
    Timeframe.H1: (1, "hour"),
    Timeframe.H4: (4, "hour"),
    Timeframe.D1: (1, "day"),
}


class PolygonDataSource:
    """REST client for Polygon.io raw aggregate bars."""

    def __init__(self, api_key: str, *, client: httpx.Client | None = None) -> None:
        self._api_key = api_key
        self._client = client

    @classmethod
    def from_settings(cls, settings: Settings) -> PolygonDataSource:
        if not settings.polygon_enabled:
            raise DataSourceConfigError("Polygon API key missing. Set POLYGON_API_KEY in .env.")
        return cls(api_key=settings.polygon_api_key.get_secret_value())

    def fetch_bars(
        self,
        symbols: Sequence[str],
        timeframe: Timeframe,
        start: datetime,
        end: datetime | None = None,
    ) -> list[Bar]:
        start_utc = ensure_utc(start)
        end_utc = ensure_utc(end) if end is not None else datetime.now(tz=UTC)
        multiplier, span = _TF_MULTIPLIER_SPAN[timeframe]
        owns_client = self._client is None
        client = self._client or httpx.Client(timeout=30.0)
        bars: list[Bar] = []

        try:
            for symbol in symbols:
                sym = symbol.upper()
                url: str | None = (
                    f"{_POLYGON_BASE_URL}/v2/aggs/ticker/{sym}/range/"
                    f"{multiplier}/{span}/{start_utc.date().isoformat()}/{end_utc.date().isoformat()}"
                )
                params: dict[str, str | int] | None = {
                    "adjusted": "false",
                    "sort": "asc",
                    "limit": 50000,
                    "apiKey": self._api_key,
                }
                while url:
                    resp = client.get(url, params=params)
                    resp.raise_for_status()
                    payload = resp.json()
                    for row in payload.get("results", []):
                        event_time = datetime.fromtimestamp(float(row["t"]) / 1000.0, tz=UTC)
                        known_time = event_time + timeframe.duration
                        bars.append(
                            Bar(
                                source="polygon",
                                symbol=sym,
                                timeframe=timeframe,
                                asset_class=asset_class_for_symbol(sym, "polygon"),
                                event_time=event_time,
                                known_time=known_time,
                                open=float(row["o"]),
                                high=float(row["h"]),
                                low=float(row["l"]),
                                close=float(row["c"]),
                                volume=float(row["v"]),
                                vwap=float(row["vw"]) if row.get("vw") is not None else None,
                                trade_count=int(row["n"]) if row.get("n") is not None else None,
                            )
                        )
                    next_url = payload.get("next_url")
                    if next_url:
                        url = f"{next_url}&apiKey={self._api_key}"
                        params = None
                    else:
                        url = None
        finally:
            if owns_client:
                client.close()

        return bars
