"""News ingestion adapters (Alpaca News primary; optional Finnhub and Polygon)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

import httpx

from helix.config import Settings
from helix.data.sources import DataSourceConfigError
from helix.domain.types import NewsItem, ensure_utc


def _parse_iso_utc(raw: str) -> datetime:
    normalized = raw.replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return ensure_utc(dt)


class AlpacaNewsSource:
    """Alpaca News API v1beta1 client."""

    def __init__(
        self,
        api_key: str,
        secret_key: str,
        *,
        client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key
        self._secret_key = secret_key
        self._client = client

    @classmethod
    def from_settings(cls, settings: Settings) -> AlpacaNewsSource:
        if not settings.alpaca_enabled:
            raise DataSourceConfigError(
                "Alpaca credentials missing. Set ALPACA_API_KEY and ALPACA_SECRET_KEY in .env."
            )
        return cls(
            api_key=settings.alpaca_api_key.get_secret_value(),
            secret_key=settings.alpaca_secret_key.get_secret_value(),
        )

    def fetch_news(
        self,
        symbols: Sequence[str],
        start: datetime,
        end: datetime | None = None,
        *,
        limit: int = 50,
    ) -> list[NewsItem]:
        start_utc = ensure_utc(start)
        end_utc = ensure_utc(end) if end is not None else datetime.now(tz=UTC)
        owns_client = self._client is None
        client = self._client or httpx.Client(timeout=30.0)
        items: list[NewsItem] = []
        headers = {
            "APCA-API-KEY-ID": self._api_key,
            "APCA-API-SECRET-KEY": self._secret_key,
        }
        try:
            page_token: str | None = None
            while True:
                params: dict[str, str | int] = {
                    "symbols": ",".join(s.upper() for s in symbols),
                    "start": start_utc.isoformat(),
                    "end": end_utc.isoformat(),
                    "limit": min(limit, 50),
                    "sort": "asc",
                }
                if page_token:
                    params["page_token"] = page_token
                resp = client.get(
                    "https://data.alpaca.markets/v1beta1/news",
                    headers=headers,
                    params=params,
                )
                resp.raise_for_status()
                payload = resp.json()
                for row in payload.get("news", []):
                    event_time = _parse_iso_utc(str(row["created_at"]))
                    updated_raw = row.get("updated_at")
                    known_time = (
                        max(event_time, _parse_iso_utc(str(updated_raw)))
                        if updated_raw
                        else event_time
                    )
                    headline = str(row.get("headline", "")).strip()
                    if not headline:
                        continue
                    article_symbols = row.get("symbols") or list(symbols)
                    for sym in article_symbols:
                        items.append(
                            NewsItem(
                                source="alpaca_news",
                                article_id=str(row["id"]),
                                symbol=str(sym).upper(),
                                event_time=event_time,
                                known_time=known_time,
                                headline=headline,
                                summary=str(row.get("summary") or ""),
                                url=str(row.get("url") or ""),
                                publisher=str(row.get("source") or ""),
                            )
                        )
                page_token = payload.get("next_page_token")
                if not page_token:
                    break
        finally:
            if owns_client:
                client.close()
        return items


class FinnhubNewsSource:
    """Optional Finnhub company news adapter."""

    def __init__(self, api_key: str, *, client: httpx.Client | None = None) -> None:
        self._api_key = api_key
        self._client = client

    @classmethod
    def from_settings(cls, settings: Settings) -> FinnhubNewsSource:
        if not settings.finnhub_enabled:
            raise DataSourceConfigError("Finnhub API key missing. Set FINNHUB_API_KEY in .env.")
        return cls(api_key=settings.finnhub_api_key.get_secret_value())

    def fetch_news(
        self,
        symbols: Sequence[str],
        start: datetime,
        end: datetime | None = None,
    ) -> list[NewsItem]:
        start_utc = ensure_utc(start)
        end_utc = ensure_utc(end) if end is not None else datetime.now(tz=UTC)
        owns_client = self._client is None
        client = self._client or httpx.Client(timeout=30.0)
        items: list[NewsItem] = []
        try:
            for symbol in symbols:
                sym = symbol.upper()
                resp = client.get(
                    "https://finnhub.io/api/v1/company-news",
                    params={
                        "symbol": sym,
                        "from": start_utc.date().isoformat(),
                        "to": end_utc.date().isoformat(),
                        "token": self._api_key,
                    },
                )
                resp.raise_for_status()
                for row in resp.json():
                    headline = str(row.get("headline", "")).strip()
                    if not headline:
                        continue
                    event_time = datetime.fromtimestamp(float(row["datetime"]), tz=UTC)
                    items.append(
                        NewsItem(
                            source="finnhub_news",
                            article_id=str(row.get("id", f"{sym}-{row['datetime']}")),
                            symbol=sym,
                            event_time=event_time,
                            known_time=event_time,
                            headline=headline,
                            summary=str(row.get("summary") or ""),
                            url=str(row.get("url") or ""),
                            publisher=str(row.get("source") or ""),
                        )
                    )
        finally:
            if owns_client:
                client.close()
        return items


class PolygonNewsSource:
    """Optional Polygon.io reference news adapter."""

    def __init__(self, api_key: str, *, client: httpx.Client | None = None) -> None:
        self._api_key = api_key
        self._client = client

    @classmethod
    def from_settings(cls, settings: Settings) -> PolygonNewsSource:
        if not settings.polygon_enabled:
            raise DataSourceConfigError("Polygon API key missing. Set POLYGON_API_KEY in .env.")
        return cls(api_key=settings.polygon_api_key.get_secret_value())

    def fetch_news(
        self,
        symbols: Sequence[str],
        start: datetime,
        end: datetime | None = None,
    ) -> list[NewsItem]:
        start_utc = ensure_utc(start)
        end_utc = ensure_utc(end) if end is not None else datetime.now(tz=UTC)
        owns_client = self._client is None
        client = self._client or httpx.Client(timeout=30.0)
        items: list[NewsItem] = []
        try:
            for symbol in symbols:
                sym = symbol.upper()
                resp = client.get(
                    "https://api.polygon.io/v2/reference/news",
                    params={
                        "ticker": sym,
                        "published_utc.gte": start_utc.isoformat(),
                        "published_utc.lte": end_utc.isoformat(),
                        "order": "asc",
                        "limit": 100,
                        "apiKey": self._api_key,
                    },
                )
                resp.raise_for_status()
                for row in resp.json().get("results", []):
                    headline = str(row.get("title", "")).strip()
                    if not headline:
                        continue
                    event_time = _parse_iso_utc(str(row["published_utc"]))
                    publisher = row.get("publisher") or {}
                    items.append(
                        NewsItem(
                            source="polygon_news",
                            article_id=str(row["id"]),
                            symbol=sym,
                            event_time=event_time,
                            known_time=event_time,
                            headline=headline,
                            summary=str(row.get("description") or ""),
                            url=str(row.get("article_url") or ""),
                            publisher=str(publisher.get("name") or ""),
                        )
                    )
        finally:
            if owns_client:
                client.close()
        return items
