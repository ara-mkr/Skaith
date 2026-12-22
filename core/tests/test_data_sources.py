"""Tests for data source adapters and the `helix data` CLI."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from helix.cli import main
from helix.config import Settings
from helix.data.sources import DataSourceConfigError
from helix.data.sources.alpaca import AlpacaDataSource
from helix.data.sources.ccxt_src import CcxtDataSource
from helix.data.sources.fred import FredDataSource
from helix.data.sources.news import AlpacaNewsSource, FinnhubNewsSource, PolygonNewsSource
from helix.data.sources.polygon import PolygonDataSource
from helix.data.sources.sec_edgar import SecEdgarSource
from helix.domain.types import AssetClass, Timeframe


def test_missing_credentials_raise_config_error() -> None:
    empty = Settings(_env_file=None)  # type: ignore[call-arg]
    with pytest.raises(DataSourceConfigError):
        AlpacaDataSource.from_settings(empty)
    with pytest.raises(DataSourceConfigError):
        PolygonDataSource.from_settings(empty)
    with pytest.raises(DataSourceConfigError):
        AlpacaNewsSource.from_settings(empty)
    with pytest.raises(DataSourceConfigError):
        FinnhubNewsSource.from_settings(empty)
    with pytest.raises(DataSourceConfigError):
        PolygonNewsSource.from_settings(empty)
    with pytest.raises(DataSourceConfigError):
        SecEdgarSource.from_settings(empty)
    with pytest.raises(DataSourceConfigError):
        FredDataSource.from_settings(empty)


def test_alpaca_source_routes_stocks_and_crypto_raw() -> None:
    captured_requests: list[Any] = []

    class FakeStockClient:
        def get_stock_bars(self, req: object) -> SimpleNamespace:
            captured_requests.append(req)
            return SimpleNamespace(
                data={
                    "SPY": [
                        SimpleNamespace(
                            timestamp=datetime(2024, 1, 2, tzinfo=UTC),
                            open=470.0,
                            high=473.0,
                            low=469.0,
                            close=472.0,
                            volume=1000.0,
                            vwap=471.5,
                            trade_count=42,
                        )
                    ]
                }
            )

    class FakeCryptoClient:
        def get_crypto_bars(self, req: object) -> SimpleNamespace:
            captured_requests.append(req)
            return SimpleNamespace(
                data={
                    "BTC/USD": [
                        SimpleNamespace(
                            timestamp=datetime(2024, 1, 2, tzinfo=UTC),
                            open=42000.0,
                            high=43000.0,
                            low=41800.0,
                            close=42500.0,
                            volume=50.0,
                            vwap=None,
                            trade_count=None,
                        )
                    ]
                }
            )

    src = AlpacaDataSource(
        "dummy",
        "dummy",
        stock_client=FakeStockClient(),
        crypto_client=FakeCryptoClient(),
    )
    bars = src.fetch_bars(
        ["SPY", "BTC/USD"],
        Timeframe.D1,
        datetime(2024, 1, 1, tzinfo=UTC),
        datetime(2024, 1, 5, tzinfo=UTC),
    )
    assert len(bars) == 2
    assert bars[0].symbol == "SPY"
    assert bars[0].known_time == datetime(2024, 1, 3, tzinfo=UTC)
    assert bars[1].symbol == "BTC/USD"
    assert bars[1].asset_class is AssetClass.CRYPTO
    assert captured_requests[0].adjustment.value == "raw"


def test_ccxt_source_pagination_drops_open_candle_and_fetches_book() -> None:
    past_ms = int(datetime(2024, 1, 1, tzinfo=UTC).timestamp() * 1000)
    future_ms = int(datetime(2099, 1, 1, tzinfo=UTC).timestamp() * 1000)

    class FakeExchange:
        def fetch_ohlcv(
            self, symbol: str, timeframe: str, since: int, limit: int
        ) -> list[list[float]]:
            assert symbol == "BTC/USDT"
            assert timeframe == "1d"
            if since == past_ms:
                return [
                    [past_ms, 42000.0, 42500.0, 41900.0, 42200.0, 100.0],
                    [future_ms, 50000.0, 50100.0, 49900.0, 50050.0, 50.0],
                ]
            return []

        def fetch_order_book(self, symbol: str, limit: int) -> dict[str, object]:
            return {
                "timestamp": past_ms,
                "bids": [[42199.0, 1.2]],
                "asks": [[42201.0, 0.8]],
            }

    src = CcxtDataSource("binance", exchange=FakeExchange(), page_limit=10)
    bars = src.fetch_bars(
        ["BTC/USDT"],
        Timeframe.D1,
        datetime(2024, 1, 1, tzinfo=UTC),
        datetime(2099, 1, 5, tzinfo=UTC),
    )
    assert len(bars) == 1
    assert bars[0].known_time == datetime(2024, 1, 2, tzinfo=UTC)

    book = src.fetch_order_book("BTC/USDT", limit=5)
    assert book.spread == 2.0
    assert book.known_time >= book.event_time


def test_polygon_news_edgar_and_fred_adapters() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "v2/aggs/ticker/SPY" in url:
            assert "adjusted=false" in url
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "t": int(datetime(2024, 1, 2, tzinfo=UTC).timestamp() * 1000),
                            "o": 470.0,
                            "h": 472.0,
                            "l": 469.0,
                            "c": 471.0,
                            "v": 10000.0,
                            "vw": 470.5,
                            "n": 100,
                        }
                    ]
                },
            )
        if "data.alpaca.markets/v1beta1/news" in url:
            return httpx.Response(
                200,
                json={
                    "news": [
                        {
                            "id": "123",
                            "headline": "SPY hits record high",
                            "summary": "Broad rally.",
                            "url": "https://example.com/1",
                            "source": "wire",
                            "symbols": ["SPY"],
                            "created_at": "2024-01-02T14:00:00Z",
                            "updated_at": "2024-01-02T14:05:00Z",
                        }
                    ]
                },
            )
        if "finnhub.io" in url:
            return httpx.Response(
                200,
                json=[
                    {
                        "id": 9,
                        "headline": "Finnhub headline",
                        "summary": "Detail",
                        "url": "https://example.com/2",
                        "source": "fh",
                        "datetime": int(datetime(2024, 1, 2, 15, 0, tzinfo=UTC).timestamp()),
                    }
                ],
            )
        if "v2/reference/news" in url:
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": "poly-1",
                            "title": "Polygon headline",
                            "description": "Desc",
                            "article_url": "https://example.com/3",
                            "published_utc": "2024-01-02T16:00:00Z",
                            "publisher": {"name": "poly"},
                        }
                    ]
                },
            )
        if "company_tickers.json" in url:
            assert request.headers["User-Agent"] == "HelixQuant test@example.com"
            return httpx.Response(200, json={"0": {"cik_str": 320193, "ticker": "AAPL"}})
        if "CIK0000320193.json" in url:
            return httpx.Response(
                200,
                json={
                    "filings": {
                        "recent": {
                            "form": ["10-Q", "4"],
                            "accessionNumber": ["0000320193-24-000010", "0000320193-24-000011"],
                            "filingDate": ["2024-05-02", "2024-05-03"],
                            "reportDate": ["2024-03-30", "2024-05-03"],
                            "acceptanceDateTime": ["2024-05-02T20:30:00.000Z", ""],
                            "primaryDocument": ["aapl.htm", "form4.xml"],
                        }
                    }
                },
            )
        if "api.stlouisfed.org" in url:
            return httpx.Response(
                200,
                json={
                    "observations": [
                        {"date": "2024-01-01", "realtime_start": "2024-02-13", "value": "308.4"},
                        {"date": "2024-02-01", "realtime_start": "2024-03-12", "value": "."},
                    ]
                },
            )
        raise AssertionError(f"Unexpected URL: {url}")

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        poly_bars = PolygonDataSource("dummy", client=client).fetch_bars(
            ["SPY"], Timeframe.D1, datetime(2024, 1, 1, tzinfo=UTC)
        )
        assert len(poly_bars) == 1
        assert poly_bars[0].source == "polygon"

        alp_news = AlpacaNewsSource("k", "s", client=client).fetch_news(
            ["SPY"], datetime(2024, 1, 1, tzinfo=UTC)
        )
        assert len(alp_news) == 1
        assert alp_news[0].known_time == datetime(2024, 1, 2, 14, 5, tzinfo=UTC)
        assert len(alp_news[0].content_hash) == 64

        assert (
            len(
                FinnhubNewsSource("k", client=client).fetch_news(
                    ["SPY"], datetime(2024, 1, 1, tzinfo=UTC)
                )
            )
            == 1
        )
        assert (
            len(
                PolygonNewsSource("k", client=client).fetch_news(
                    ["SPY"], datetime(2024, 1, 1, tzinfo=UTC)
                )
            )
            == 1
        )

        sleeps: list[float] = []
        edgar = SecEdgarSource(
            "HelixQuant test@example.com",
            client=client,
            min_interval_seconds=0.1,
            sleep_fn=sleeps.append,
            clock_fn=lambda: 100.0,
        )
        filings = edgar.fetch_filings(["AAPL"], start_date=date(2024, 1, 1))
        assert len(filings) == 1
        assert filings[0].form_type == "10-Q"
        assert sleeps == [0.1]

        macro = FredDataSource("k", client=client).fetch_series(["CPIAUCSL"])
        assert len(macro) == 1
        assert macro[0].value == 308.4
        assert macro[0].known_time.date() == date(2024, 2, 13)


def test_cli_data_commands(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("ALPACA_API_KEY", raising=False)
    monkeypatch.delenv("ALPACA_SECRET_KEY", raising=False)

    assert main(["data", "seed-universe", "--name", "us_core_20", "--data-dir", str(tmp_path)]) == 0
    seeded = json.loads(capsys.readouterr().out)
    assert seeded["written"] == 20
    assert seeded["survivorship_bias_free"] is False

    assert main(["data", "status", "--data-dir", str(tmp_path)]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert "universe" in summary

    assert (
        main(
            [
                "data",
                "pull",
                "--source",
                "alpaca",
                "--symbols",
                "SPY",
                "--tf",
                "1d",
                "--start",
                "2024-01-01",
                "--data-dir",
                str(tmp_path),
            ]
        )
        == 1
    )
    err = json.loads(capsys.readouterr().out)
    assert "Alpaca credentials missing" in err["error"]
