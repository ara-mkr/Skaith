"""Tests for OHLCV data quality checks."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import polars as pl

from helix.data.quality import IssueKind, check_bars_quality
from helix.domain.types import AssetClass, Timeframe


def _make_clean_frame(n: int = 30) -> pl.DataFrame:
    base = datetime(2024, 1, 1, tzinfo=UTC)
    rows = []
    for i in range(n):
        ts = base + timedelta(days=i)
        price = 100.0 + i * 0.5
        rows.append(
            {
                "symbol": "SPY",
                "timeframe": "1d",
                "event_time": ts,
                "known_time": ts + timedelta(days=1),
                "open": price,
                "high": price + 1.0,
                "low": price - 1.0,
                "close": price + 0.25,
                "volume": 1000.0 + i,
            }
        )
    if n == 0:
        return pl.DataFrame(
            schema={
                "symbol": pl.String(),
                "timeframe": pl.String(),
                "event_time": pl.Datetime("us", "UTC"),
                "known_time": pl.Datetime("us", "UTC"),
                "open": pl.Float64(),
                "high": pl.Float64(),
                "low": pl.Float64(),
                "close": pl.Float64(),
                "volume": pl.Float64(),
            }
        )
    return pl.DataFrame(rows)


def test_clean_series_passes_with_zero_issues() -> None:
    report = check_bars_quality(
        _make_clean_frame(),
        timeframe=Timeframe.D1,
        asset_class=AssetClass.CRYPTO,
    )
    assert report.passed is True
    assert report.unhandled_count == 0
    assert report.rows_checked == 30


def test_missing_columns_and_empty_frame() -> None:
    missing = check_bars_quality(pl.DataFrame({"symbol": ["SPY"]}), timeframe=Timeframe.D1)
    assert missing.passed is False
    assert any(i.kind is IssueKind.MISSING_COLUMN for i in missing.issues)

    empty = check_bars_quality(_make_clean_frame(0), timeframe=Timeframe.D1)
    assert empty.passed is True


def test_detects_duplicates_bad_prices_volume_gaps_stale_and_flatline() -> None:
    base = datetime(2024, 1, 1, tzinfo=UTC)
    rows = [
        # valid base
        {
            "symbol": "BTC/USDT",
            "timeframe": "1d",
            "event_time": base,
            "known_time": base + timedelta(hours=1),
            "open": 100.0,
            "high": 102.0,
            "low": 99.0,
            "close": 101.0,
            "volume": 10.0,
        },
        # duplicate timestamp + known_time < event_time
        {
            "symbol": "BTC/USDT",
            "timeframe": "1d",
            "event_time": base,
            "known_time": base - timedelta(hours=1),
            "open": 100.0,
            "high": 102.0,
            "low": 99.0,
            "close": 101.0,
            "volume": 10.0,
        },
        # gap + bad OHLC envelope + negative volume
        {
            "symbol": "BTC/USDT",
            "timeframe": "1d",
            "event_time": base + timedelta(days=5),
            "known_time": base + timedelta(days=6),
            "open": 100.0,
            "high": 95.0,
            "low": 99.0,
            "close": 101.0,
            "volume": -5.0,
        },
    ]
    # Add flatline bars
    for i in range(6, 18):
        ts = base + timedelta(days=i)
        rows.append(
            {
                "symbol": "BTC/USDT",
                "timeframe": "1d",
                "event_time": ts,
                "known_time": ts + timedelta(hours=1),
                "open": 100.0,
                "high": 100.0,
                "low": 100.0,
                "close": 100.0,
                "volume": 1.0,
            }
        )

    report = check_bars_quality(
        pl.DataFrame(rows),
        timeframe=Timeframe.D1,
        asset_class=AssetClass.CRYPTO,
        as_of=base + timedelta(days=30),
        max_staleness=timedelta(days=2),
        flatline_bars=5,
    )
    kinds = {issue.kind for issue in report.issues}
    assert IssueKind.DUPLICATE_BAR in kinds
    assert IssueKind.TIMESTAMP_ORDER in kinds
    assert IssueKind.GAP in kinds
    assert IssueKind.BAD_PRICE in kinds
    assert IssueKind.BAD_VOLUME in kinds
    assert IssueKind.FLATLINE in kinds
    assert IssueKind.STALE_FEED in kinds
    assert report.passed is False


def test_jump_outlier_marked_handled_with_corporate_action() -> None:
    df = _make_clean_frame(30)
    # Introduce a sharp 50% drop on day 20 (simulating unadjusted 2:1 split).
    split_ts = datetime(2024, 1, 21, tzinfo=UTC)
    adjusted_rows = []
    for row in df.iter_rows(named=True):
        if row["event_time"] >= split_ts:
            row = {
                **row,
                "open": row["open"] * 0.5,
                "high": row["high"] * 0.5,
                "low": row["low"] * 0.5,
                "close": row["close"] * 0.5,
            }
        adjusted_rows.append(row)
    jump_df = pl.DataFrame(adjusted_rows)

    unhandled = check_bars_quality(jump_df, timeframe=Timeframe.D1, jump_sigma=8.0)
    assert any(i.kind is IssueKind.OUTLIER_JUMP and not i.handled for i in unhandled.issues)
    assert unhandled.passed is False

    handled = check_bars_quality(
        jump_df,
        timeframe=Timeframe.D1,
        jump_sigma=8.0,
        known_corporate_action_dates={"SPY": {"2024-01-21"}},
    )
    assert handled.passed is True
    assert any(i.kind is IssueKind.OUTLIER_JUMP and i.handled for i in handled.issues)
