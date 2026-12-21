"""Tests (including Hypothesis property tests) for the DuckDB/Parquet point-in-time store."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from helix.data.store import DataStore
from helix.data.universe import BUILTIN_UNIVERSES, get_universe_symbols, seed_builtin_universe
from helix.domain.types import (
    AssetClass,
    Bar,
    CorporateAction,
    CorporateActionType,
    FilingRecord,
    MacroObservation,
    NewsItem,
    OrderBookLevel,
    OrderBookSnapshot,
    Timeframe,
    UniverseMember,
)

BASE_TIME = datetime(2024, 1, 1, tzinfo=UTC)


@st.composite
def _pit_timestamps(draw: st.DrawFn) -> tuple[datetime, datetime]:
    ev_offset = draw(st.integers(min_value=0, max_value=365 * 24))
    delay = draw(st.integers(min_value=0, max_value=72))
    ev = BASE_TIME + timedelta(hours=ev_offset)
    kn = ev + timedelta(hours=delay)
    return ev, kn


@settings(max_examples=40, deadline=None)
@given(
    bar_specs=st.lists(
        st.tuples(_pit_timestamps(), st.floats(min_value=10.0, max_value=500.0)),
        min_size=1,
        max_size=25,
    ),
    news_specs=st.lists(_pit_timestamps(), min_size=0, max_size=10),
    macro_specs=st.lists(_pit_timestamps(), min_size=0, max_size=10),
    as_of_offset=st.integers(min_value=-24, max_value=365 * 24 + 96),
)
def test_property_no_query_returns_rows_after_as_of(
    tmp_path_factory: pytest.TempPathFactory,
    bar_specs: list[tuple[tuple[datetime, datetime], float]],
    news_specs: list[tuple[datetime, datetime]],
    macro_specs: list[tuple[datetime, datetime]],
    as_of_offset: int,
) -> None:
    """Property: no PIT query with `as_of=T` ever returns rows with `known_time > T`."""
    store = DataStore(tmp_path_factory.mktemp("pit"))
    as_of = BASE_TIME + timedelta(hours=as_of_offset)

    bars = [
        Bar(
            source="alpaca",
            symbol="SPY",
            timeframe=Timeframe.H1,
            event_time=ev,
            known_time=kn,
            open=price,
            high=price + 1.0,
            low=max(price - 1.0, 0.01),
            close=price + 0.2,
            volume=1000.0,
        )
        for (ev, kn), price in bar_specs
    ]
    store.write_bars(bars)

    news_items = [
        NewsItem(
            source="alpaca_news",
            article_id=f"n-{idx}",
            symbol="SPY",
            event_time=ev,
            known_time=kn,
            headline=f"Headline {idx}",
        )
        for idx, (ev, kn) in enumerate(news_specs)
    ]
    store.write_news(news_items)

    macros = [
        MacroObservation(
            series_id="CPIAUCSL",
            event_time=ev,
            known_time=kn,
            observation_date=ev.date(),
            value=300.0 + idx,
        )
        for idx, (ev, kn) in enumerate(macro_specs)
    ]
    store.write_macro(macros)

    for df in (
        store.get_bars(
            source="alpaca",
            symbols=["SPY"],
            timeframe=Timeframe.H1,
            as_of=as_of,
            latest_only=False,
        ),
        store.get_bars(
            source="alpaca",
            symbols=["SPY"],
            timeframe=Timeframe.H1,
            as_of=as_of,
            latest_only=True,
        ),
        store.get_news(source="alpaca_news", symbols=["SPY"], as_of=as_of),
        store.get_macro(series_ids=["CPIAUCSL"], as_of=as_of, latest_only=False),
    ):
        if not df.is_empty():
            max_known = df["known_time"].max()
            assert isinstance(max_known, datetime)
            assert max_known <= as_of


def test_naive_as_of_rejected(tmp_path: Path) -> None:
    """Queries require timezone-aware UTC `as_of` timestamps."""
    store = DataStore(tmp_path)
    with pytest.raises(ValueError, match="timezone-aware"):
        store.get_bars(
            source="alpaca",
            symbols=["SPY"],
            timeframe=Timeframe.D1,
            as_of=datetime(2024, 1, 1),
        )


def test_raw_history_preserved_and_pit_split_dividend_adjustment(tmp_path: Path) -> None:
    """Corporate actions adjust dynamically without overwriting raw stored bars."""
    store = DataStore(tmp_path)
    bars = [
        Bar(
            source="alpaca",
            symbol="NVDA",
            timeframe=Timeframe.D1,
            event_time=datetime(2024, 6, 7, tzinfo=UTC),
            known_time=datetime(2024, 6, 8, tzinfo=UTC),
            open=1000.0,
            high=1020.0,
            low=990.0,
            close=1000.0,
            volume=100.0,
        ),
        Bar(
            source="alpaca",
            symbol="NVDA",
            timeframe=Timeframe.D1,
            event_time=datetime(2024, 6, 10, tzinfo=UTC),
            known_time=datetime(2024, 6, 11, tzinfo=UTC),
            open=100.0,
            high=105.0,
            low=99.0,
            close=102.0,
            volume=1000.0,
        ),
    ]
    store.write_bars(bars)
    store.write_corporate_actions(
        [
            CorporateAction(
                source="alpaca",
                symbol="NVDA",
                action_type=CorporateActionType.SPLIT,
                ex_date=date(2024, 6, 10),
                event_time=datetime(2024, 6, 10, tzinfo=UTC),
                known_time=datetime(2024, 6, 10, 12, tzinfo=UTC),
                split_ratio=10.0,
            ),
            CorporateAction(
                source="alpaca",
                symbol="NVDA",
                action_type=CorporateActionType.DIVIDEND,
                ex_date=date(2024, 6, 12),
                event_time=datetime(2024, 6, 12, tzinfo=UTC),
                known_time=datetime(2024, 6, 12, 12, tzinfo=UTC),
                cash_amount=1.02,
            ),
        ]
    )

    # Before split is known: even adjusted=True leaves raw prices untouched.
    before = store.get_bars(
        source="alpaca",
        symbols=["NVDA"],
        timeframe=Timeframe.D1,
        as_of=datetime(2024, 6, 9, tzinfo=UTC),
        adjusted=True,
    )
    assert before["adj_close"].to_list() == [1000.0]

    # After split is known (before dividend): pre-split bar divided by 10, vol * 10.
    after_split = store.get_bars(
        source="alpaca",
        symbols=["NVDA"],
        timeframe=Timeframe.D1,
        as_of=datetime(2024, 6, 11, 12, tzinfo=UTC),
        adjusted=True,
    )
    assert after_split["close"].to_list() == [1000.0, 102.0]  # raw untouched!
    assert after_split["adj_close"].to_list() == pytest.approx([100.0, 102.0])
    assert after_split["adj_volume"].to_list() == pytest.approx([1000.0, 1000.0])

    # After dividend (1.02 on 102 close -> factor 0.99): applies backward to both bars.
    after_div = store.get_bars(
        source="alpaca",
        symbols=["NVDA"],
        timeframe=Timeframe.D1,
        as_of=datetime(2024, 6, 13, tzinfo=UTC),
        adjusted=True,
    )
    assert after_div["adj_close"].to_list() == pytest.approx([99.0, 100.98])


def test_revisions_order_books_filings_universe_and_summarize(tmp_path: Path) -> None:
    """Revisions, filings, order books, universes, and summary all respect PIT."""
    store = DataStore(tmp_path)
    store.write_macro(
        [
            MacroObservation(
                series_id="UNRATE",
                event_time=datetime(2024, 1, 1, tzinfo=UTC),
                known_time=datetime(2024, 2, 2, tzinfo=UTC),
                observation_date=date(2024, 1, 1),
                value=3.7,
            ),
            MacroObservation(
                series_id="UNRATE",
                event_time=datetime(2024, 1, 1, tzinfo=UTC),
                known_time=datetime(2024, 3, 1, tzinfo=UTC),
                observation_date=date(2024, 1, 1),
                value=3.8,
            ),
        ]
    )
    assert store.get_macro(series_ids=["UNRATE"], as_of=datetime(2024, 2, 15, tzinfo=UTC))[
        "value"
    ].to_list() == [3.7]
    assert store.get_macro(series_ids=["UNRATE"], as_of=datetime(2024, 3, 15, tzinfo=UTC))[
        "value"
    ].to_list() == [3.8]

    store.write_order_books(
        [
            OrderBookSnapshot(
                source="ccxt",
                symbol="BTC/USDT",
                event_time=datetime(2024, 5, 1, 12, 0, tzinfo=UTC),
                known_time=datetime(2024, 5, 1, 12, 0, 1, tzinfo=UTC),
                bids=(OrderBookLevel(price=60000.0, size=1.5),),
                asks=(OrderBookLevel(price=60001.0, size=2.0),),
            )
        ]
    )
    assert store.get_order_books(
        source="ccxt", symbols=["BTC/USDT"], as_of=datetime(2024, 5, 1, 12, 0, tzinfo=UTC)
    ).is_empty()
    ob = store.get_order_books(
        source="ccxt", symbols=["BTC/USDT"], as_of=datetime(2024, 5, 1, 12, 0, 2, tzinfo=UTC)
    )
    assert ob["spread"].to_list() == [1.0]

    store.write_filings(
        [
            FilingRecord(
                symbol="AAPL",
                cik="0000320193",
                accession_number="0000320193-24-000001",
                form_type="10-Q",
                event_time=datetime(2024, 5, 2, tzinfo=UTC),
                known_time=datetime(2024, 5, 2, 20, 30, tzinfo=UTC),
                filing_date=date(2024, 5, 2),
                report_date=date(2024, 3, 30),
                primary_document="aapl-20240330.htm",
            )
        ]
    )
    assert store.get_filings(
        symbols=["AAPL"], as_of=datetime(2024, 5, 2, 18, 0, tzinfo=UTC)
    ).is_empty()
    assert (
        store.get_filings(
            symbols=["AAPL"],
            as_of=datetime(2024, 5, 2, 21, 0, tzinfo=UTC),
            form_types=["10-Q"],
        ).height
        == 1
    )

    seeded = seed_builtin_universe(store, "us_core_20")
    assert seeded == len(BUILTIN_UNIVERSES["us_core_20"].symbols) == 20
    assert not BUILTIN_UNIVERSES["us_core_20"].survivorship_bias_free
    assert "SPY" in get_universe_symbols(
        store, "us_core_20", as_of=datetime(2024, 6, 1, tzinfo=UTC)
    )

    store.write_universe(
        [
            UniverseMember(
                universe="custom",
                symbol="DELISTED",
                asset_class=AssetClass.EQUITY,
                start_date=date(2020, 1, 1),
                end_date=date(2021, 12, 31),
                known_time=datetime(2020, 1, 1, tzinfo=UTC),
                source="test",
                survivorship_bias_free=True,
            )
        ]
    )
    assert get_universe_symbols(store, "custom", as_of=datetime(2021, 6, 1, tzinfo=UTC)) == [
        "DELISTED"
    ]
    assert get_universe_symbols(store, "custom", as_of=datetime(2022, 6, 1, tzinfo=UTC)) == []

    summary = store.summarize()
    assert {"macro", "order_books", "filings", "universe"}.issubset(summary.keys())
