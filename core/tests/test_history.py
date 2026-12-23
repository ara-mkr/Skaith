"""Price-history store: adjustment, closed bars only, caching, and no silent fallbacks."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from helix.data.history import (
    DataUnavailableError,
    HistoryStore,
    RawHistory,
    last_closed_session,
    market_is_open,
    normalize_symbol,
    parse_actions,
)


def _raw(n: int, last_open: datetime, *, ratio: float = 1.0) -> RawHistory:
    stamps = [int((last_open - timedelta(days=n - 1 - i)).timestamp()) for i in range(n)]
    closes: list[float | None] = [100.0 + i for i in range(n)]
    return RawHistory(
        timestamps=stamps,
        opens=[float(c or 0) - 0.5 for c in closes],
        highs=[float(c or 0) + 1.0 for c in closes],
        lows=[float(c or 0) - 1.0 for c in closes],
        closes=closes,
        volumes=[1000.0] * n,
        adj_closes=[float(c or 0) * ratio for c in closes],
        source="test",
    )


def test_unclosed_bar_is_dropped_until_the_session_settles(tmp_path: Path) -> None:
    session_open = datetime(2026, 3, 4, 14, 30, tzinfo=UTC)  # Wednesday 09:30 New York
    clock = {"now": datetime(2026, 3, 4, 18, 0, tzinfo=UTC)}
    calls: list[str] = []

    def fetch(sym: str) -> RawHistory:
        calls.append(sym)
        return _raw(60, session_open)

    store = HistoryStore(tmp_path, fetcher=fetch, clock=lambda: clock["now"])
    frame, meta = store.get("spy")
    assert meta.last_bar == datetime(2026, 3, 3, tzinfo=UTC)
    assert frame.height == 59
    store.get("SPY")
    assert len(calls) == 1, "a current cache must not hit the network again"
    clock["now"] = datetime(2026, 3, 4, 21, 30, tzinfo=UTC)  # 16:30 New York
    assert store.get("SPY")[1].last_bar == datetime(2026, 3, 4, tzinfo=UTC)
    assert len(calls) == 2


def test_dividend_adjustment_scales_prices_and_keeps_dollar_volume(tmp_path: Path) -> None:
    now = datetime(2026, 3, 7, 12, 0, tzinfo=UTC)
    raw = _raw(60, datetime(2026, 3, 6, 14, 30, tzinfo=UTC), ratio=0.5)
    frame, _ = HistoryStore(tmp_path, fetcher=lambda _s: raw, clock=lambda: now).get("KO")
    assert frame["close"][0] == pytest.approx(50.0)
    assert frame["high"][0] == pytest.approx(50.5)
    assert frame["close"][0] * frame["volume"][0] == pytest.approx(100.0 * 1000.0)


def test_failed_refresh_serves_stale_cache_and_first_load_raises(tmp_path: Path) -> None:
    clock = {"now": datetime(2026, 3, 4, 22, 0, tzinfo=UTC)}
    online = {"ok": True}

    def fetch(_sym: str) -> RawHistory:
        if not online["ok"]:
            raise httpx.ConnectError("offline")
        return _raw(60, datetime(2026, 3, 4, 14, 30, tzinfo=UTC))

    store = HistoryStore(tmp_path, fetcher=fetch, clock=lambda: clock["now"])
    assert store.get("SPY")[1].stale is False
    online["ok"] = False
    clock["now"] += timedelta(days=2)
    assert store.get("SPY")[1].stale is True
    with pytest.raises(DataUnavailableError, match="Could not load"):
        store.get("QQQ")


def test_feeds_disabled_never_invents_prices(tmp_path: Path) -> None:
    with pytest.raises(DataUnavailableError):
        HistoryStore(tmp_path).get("SPY")


def test_damaged_cache_is_detected_and_refetched(tmp_path: Path) -> None:
    now = datetime(2026, 3, 7, 12, 0, tzinfo=UTC)
    raw = _raw(60, datetime(2026, 3, 6, 14, 30, tzinfo=UTC))
    HistoryStore(tmp_path, fetcher=lambda _s: raw, clock=lambda: now).get("SPY")
    (tmp_path / "history" / "SPY.parquet").write_bytes(b"garbage")
    again = HistoryStore(tmp_path, fetcher=lambda _s: raw, clock=lambda: now)
    assert again.get("SPY")[0].height == 60


def test_crypto_volume_converted_from_dollars_and_current_utc_day_dropped(tmp_path: Path) -> None:
    now = datetime(2026, 3, 7, 12, 0, tzinfo=UTC)
    raw = _raw(60, datetime(2026, 3, 7, 0, 0, tzinfo=UTC))
    frame, meta = HistoryStore(tmp_path, fetcher=lambda _s: raw, clock=lambda: now).get("BTC/USD")
    assert meta.last_bar == datetime(2026, 3, 6, tzinfo=UTC)
    assert frame["volume"][0] == pytest.approx(1000.0 / 100.0)


@pytest.mark.parametrize("bad", ["../etc/passwd", "", "SPY?x=1", "A" * 20, "BTC/EUR"])
def test_symbols_are_validated(bad: str) -> None:
    with pytest.raises(ValueError, match="valid symbol"):
        normalize_symbol(bad)


def test_session_calendar_helpers() -> None:
    monday_morning = datetime(2026, 3, 9, 13, 0, tzinfo=UTC)
    assert last_closed_session("SPY", monday_morning) == datetime(2026, 3, 6, tzinfo=UTC)
    assert market_is_open("SPY", datetime(2026, 3, 9, 15, 0, tzinfo=UTC)) is True
    assert market_is_open("SPY", datetime(2026, 3, 8, 15, 0, tzinfo=UTC)) is False
    assert market_is_open("BTC/USD", datetime(2026, 3, 8, 15, 0, tzinfo=UTC)) is True


def test_splits_and_dividends_are_read_in_the_units_of_their_day() -> None:
    result = {
        "events": {
            "dividends": {"1": {"date": 1764340200, "amount": 0.25}},
            "splits": {"2": {"date": 1764945000, "numerator": 2.0, "denominator": 1.0}},
        }
    }
    dividend, split = parse_actions("XLK", result)
    assert (split.kind, split.value) == ("split", 2.0)
    # The vendor restates old dividends after a split. Holders were paid 0.50 on the old shares.
    assert (dividend.kind, dividend.value) == ("dividend", 0.5)
    assert parse_actions("XLK", {}) == []
