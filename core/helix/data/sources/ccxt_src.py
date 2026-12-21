"""ccxt cryptocurrency OHLCV and order book snapshot adapter.

Public market endpoints do not require API keys. OHLCV bars are stamped with
`known_time = event_time + timeframe.duration`, and still-open trailing bars
are dropped so strategies never see partial candles as finalized data.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from helix.domain.types import (
    AssetClass,
    Bar,
    OrderBookLevel,
    OrderBookSnapshot,
    Timeframe,
    ensure_utc,
)


def _create_exchange(exchange_id: str, sandbox: bool) -> Any:
    import ccxt

    exchange_cls = getattr(ccxt, exchange_id.lower(), None)
    if exchange_cls is None:
        raise ValueError(f"Unsupported ccxt exchange: {exchange_id}")
    exchange = exchange_cls({"enableRateLimit": True})
    if sandbox and hasattr(exchange, "set_sandbox_mode"):
        exchange.set_sandbox_mode(True)
    return exchange


class CcxtDataSource:
    """Adapter around `ccxt` for crypto OHLCV bars and order book snapshots."""

    def __init__(
        self,
        exchange_id: str = "binance",
        *,
        sandbox: bool = False,
        exchange: Any | None = None,
        page_limit: int = 1000,
    ) -> None:
        self.exchange_id = exchange_id.lower()
        self.sandbox = sandbox
        self._exchange = exchange
        self._page_limit = page_limit

    def _get_exchange(self) -> Any:
        if self._exchange is None:
            self._exchange = _create_exchange(self.exchange_id, self.sandbox)
        return self._exchange

    def fetch_bars(
        self,
        symbols: Sequence[str],
        timeframe: Timeframe,
        start: datetime,
        end: datetime | None = None,
        *,
        max_pages: int = 500,
    ) -> list[Bar]:
        """Fetch closed OHLCV bars with pagination."""
        exchange = self._get_exchange()
        start_utc = ensure_utc(start)
        now_utc = datetime.now(tz=UTC)
        end_utc = ensure_utc(end) if end is not None else now_utc
        step_ms = int(timeframe.duration.total_seconds() * 1000)
        end_ms = int(end_utc.timestamp() * 1000)
        results: list[Bar] = []

        for symbol in symbols:
            since_ms = int(start_utc.timestamp() * 1000)
            pages = 0
            while since_ms < end_ms and pages < max_pages:
                batch = exchange.fetch_ohlcv(
                    symbol.upper(),
                    timeframe=timeframe.value,
                    since=since_ms,
                    limit=self._page_limit,
                )
                pages += 1
                if not batch:
                    break
                last_ts = since_ms
                for row in batch:
                    ts_ms = int(row[0])
                    if ts_ms > end_ms:
                        break
                    last_ts = max(last_ts, ts_ms)
                    event_time = datetime.fromtimestamp(ts_ms / 1000.0, tz=UTC)
                    known_time = event_time + timeframe.duration
                    # Drop unclosed trailing candles when pulling live.
                    if known_time > now_utc:
                        continue
                    op, hi, lo, cl, vol = (
                        float(row[1]),
                        float(row[2]),
                        float(row[3]),
                        float(row[4]),
                        float(row[5]),
                    )
                    if min(op, hi, lo, cl) <= 0.0:
                        continue
                    results.append(
                        Bar(
                            source="ccxt",
                            symbol=symbol.upper(),
                            timeframe=timeframe,
                            asset_class=AssetClass.CRYPTO,
                            event_time=event_time,
                            known_time=known_time,
                            open=op,
                            high=hi,
                            low=lo,
                            close=cl,
                            volume=max(vol, 0.0),
                        )
                    )
                next_since = last_ts + step_ms
                if next_since <= since_ms:
                    break
                since_ms = next_since
                if len(batch) < self._page_limit:
                    break

        return results

    def fetch_order_book(self, symbol: str, *, limit: int = 20) -> OrderBookSnapshot:
        """Fetch a point-in-time order book snapshot."""
        exchange = self._get_exchange()
        raw = exchange.fetch_order_book(symbol.upper(), limit=limit)
        now_utc = datetime.now(tz=UTC)
        ts_ms = raw.get("timestamp")
        event_time = (
            datetime.fromtimestamp(float(ts_ms) / 1000.0, tz=UTC) if ts_ms is not None else now_utc
        )
        known_time = max(event_time, now_utc)
        bids = tuple(
            OrderBookLevel(price=float(lvl[0]), size=float(lvl[1]))
            for lvl in raw.get("bids", [])[:limit]
            if float(lvl[0]) > 0.0 and float(lvl[1]) >= 0.0
        )
        asks = tuple(
            OrderBookLevel(price=float(lvl[0]), size=float(lvl[1]))
            for lvl in raw.get("asks", [])[:limit]
            if float(lvl[0]) > 0.0 and float(lvl[1]) >= 0.0
        )
        return OrderBookSnapshot(
            source="ccxt",
            symbol=symbol.upper(),
            event_time=event_time,
            known_time=known_time,
            bids=bids,
            asks=asks,
        )
