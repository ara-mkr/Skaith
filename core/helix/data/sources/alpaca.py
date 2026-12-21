"""Alpaca historical market data adapter (US stocks, ETFs, and crypto).

Always requests raw (unadjusted) prices so corporate actions are stored separately
and applied point-in-time by `helix.data.store`.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from helix.config import Settings
from helix.data.sources import DataSourceConfigError
from helix.data.store import asset_class_for_symbol
from helix.domain.types import AssetClass, Bar, Timeframe, ensure_utc


def _to_alpaca_timeframe(tf: Timeframe) -> Any:
    from alpaca.data.timeframe import TimeFrame, TimeFrameUnit

    mapping = {
        Timeframe.M1: TimeFrame(1, TimeFrameUnit.Minute),
        Timeframe.M5: TimeFrame(5, TimeFrameUnit.Minute),
        Timeframe.M15: TimeFrame(15, TimeFrameUnit.Minute),
        Timeframe.M30: TimeFrame(30, TimeFrameUnit.Minute),
        Timeframe.H1: TimeFrame(1, TimeFrameUnit.Hour),
        Timeframe.H4: TimeFrame(4, TimeFrameUnit.Hour),
        Timeframe.D1: TimeFrame(1, TimeFrameUnit.Day),
    }
    return mapping[tf]


def _parse_alpaca_bars(
    raw_data: dict[str, Sequence[Any]],
    *,
    timeframe: Timeframe,
    asset_class_override: AssetClass | None = None,
) -> list[Bar]:
    bars: list[Bar] = []
    for symbol, items in raw_data.items():
        asset_class = asset_class_override or asset_class_for_symbol(symbol, "alpaca")
        for item in items:
            ts = item.timestamp
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=UTC)
            event_time = ensure_utc(ts)
            known_time = event_time + timeframe.duration
            bars.append(
                Bar(
                    source="alpaca",
                    symbol=symbol.upper(),
                    timeframe=timeframe,
                    asset_class=asset_class,
                    event_time=event_time,
                    known_time=known_time,
                    open=float(item.open),
                    high=float(item.high),
                    low=float(item.low),
                    close=float(item.close),
                    volume=float(item.volume),
                    vwap=float(item.vwap) if getattr(item, "vwap", None) is not None else None,
                    trade_count=(
                        int(item.trade_count)
                        if getattr(item, "trade_count", None) is not None
                        else None
                    ),
                )
            )
    return bars


class AlpacaDataSource:
    """Adapter around `alpaca-py` historical stock and crypto bar clients."""

    def __init__(
        self,
        api_key: str,
        secret_key: str,
        *,
        stock_client: Any | None = None,
        crypto_client: Any | None = None,
    ) -> None:
        self._api_key = api_key
        self._secret_key = secret_key
        self._stock_client = stock_client
        self._crypto_client = crypto_client

    @classmethod
    def from_settings(cls, settings: Settings) -> AlpacaDataSource:
        if not settings.alpaca_enabled:
            raise DataSourceConfigError(
                "Alpaca credentials missing. Set ALPACA_API_KEY and ALPACA_SECRET_KEY in .env."
            )
        return cls(
            api_key=settings.alpaca_api_key.get_secret_value(),
            secret_key=settings.alpaca_secret_key.get_secret_value(),
        )

    def _get_stock_client(self) -> Any:
        if self._stock_client is None:
            from alpaca.data.historical import StockHistoricalDataClient

            self._stock_client = StockHistoricalDataClient(
                api_key=self._api_key,
                secret_key=self._secret_key,
            )
        return self._stock_client

    def _get_crypto_client(self) -> Any:
        if self._crypto_client is None:
            from alpaca.data.historical import CryptoHistoricalDataClient

            self._crypto_client = CryptoHistoricalDataClient(
                api_key=self._api_key,
                secret_key=self._secret_key,
            )
        return self._crypto_client

    def fetch_bars(
        self,
        symbols: Sequence[str],
        timeframe: Timeframe,
        start: datetime,
        end: datetime | None = None,
    ) -> list[Bar]:
        """Fetch raw OHLCV bars from Alpaca, routing crypto pairs automatically."""
        from alpaca.data.enums import Adjustment
        from alpaca.data.requests import CryptoBarsRequest, StockBarsRequest

        start_utc = ensure_utc(start)
        end_utc = ensure_utc(end) if end is not None else datetime.now(tz=UTC)
        alpaca_tf = _to_alpaca_timeframe(timeframe)

        stock_syms = [s.upper() for s in symbols if "/" not in s]
        crypto_syms = [s.upper() for s in symbols if "/" in s]
        results: list[Bar] = []

        if stock_syms:
            req = StockBarsRequest(
                symbol_or_symbols=stock_syms,
                timeframe=alpaca_tf,
                start=start_utc,
                end=end_utc,
                adjustment=Adjustment.RAW,
            )
            resp = self._get_stock_client().get_stock_bars(req)
            results.extend(_parse_alpaca_bars(resp.data, timeframe=timeframe))

        if crypto_syms:
            crypto_req = CryptoBarsRequest(
                symbol_or_symbols=crypto_syms,
                timeframe=alpaca_tf,
                start=start_utc,
                end=end_utc,
            )
            crypto_resp = self._get_crypto_client().get_crypto_bars(crypto_req)
            results.extend(
                _parse_alpaca_bars(
                    crypto_resp.data,
                    timeframe=timeframe,
                    asset_class_override=AssetClass.CRYPTO,
                )
            )

        return results
