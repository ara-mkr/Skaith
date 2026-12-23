from __future__ import annotations

import polars as pl


def _bars_schema() -> dict[str, pl.DataType]:
    return {
        "source": pl.String(),
        "symbol": pl.String(),
        "timeframe": pl.String(),
        "asset_class": pl.String(),
        "event_time": pl.Datetime("us", "UTC"),
        "known_time": pl.Datetime("us", "UTC"),
        "open": pl.Float64(),
        "high": pl.Float64(),
        "low": pl.Float64(),
        "close": pl.Float64(),
        "volume": pl.Float64(),
        "vwap": pl.Float64(),
        "trade_count": pl.Int64(),
    }


def _corporate_actions_schema() -> dict[str, pl.DataType]:
    return {
        "source": pl.String(),
        "symbol": pl.String(),
        "action_type": pl.String(),
        "ex_date": pl.Date(),
        "event_time": pl.Datetime("us", "UTC"),
        "known_time": pl.Datetime("us", "UTC"),
        "split_ratio": pl.Float64(),
        "cash_amount": pl.Float64(),
        "currency": pl.String(),
    }


def _order_books_schema() -> dict[str, pl.DataType]:
    return {
        "source": pl.String(),
        "symbol": pl.String(),
        "event_time": pl.Datetime("us", "UTC"),
        "known_time": pl.Datetime("us", "UTC"),
        "best_bid": pl.Float64(),
        "best_ask": pl.Float64(),
        "spread": pl.Float64(),
        "bids_json": pl.String(),
        "asks_json": pl.String(),
    }


def _news_schema() -> dict[str, pl.DataType]:
    return {
        "source": pl.String(),
        "article_id": pl.String(),
        "symbol": pl.String(),
        "event_time": pl.Datetime("us", "UTC"),
        "known_time": pl.Datetime("us", "UTC"),
        "headline": pl.String(),
        "summary": pl.String(),
        "url": pl.String(),
        "publisher": pl.String(),
        "content_hash": pl.String(),
    }


def _filings_schema() -> dict[str, pl.DataType]:
    return {
        "source": pl.String(),
        "symbol": pl.String(),
        "cik": pl.String(),
        "accession_number": pl.String(),
        "form_type": pl.String(),
        "event_time": pl.Datetime("us", "UTC"),
        "known_time": pl.Datetime("us", "UTC"),
        "filing_date": pl.Date(),
        "report_date": pl.Date(),
        "primary_document": pl.String(),
        "url": pl.String(),
    }


def _macro_schema() -> dict[str, pl.DataType]:
    return {
        "source": pl.String(),
        "series_id": pl.String(),
        "event_time": pl.Datetime("us", "UTC"),
        "known_time": pl.Datetime("us", "UTC"),
        "observation_date": pl.Date(),
        "value": pl.Float64(),
    }


def _universe_schema() -> dict[str, pl.DataType]:
    return {
        "universe": pl.String(),
        "symbol": pl.String(),
        "asset_class": pl.String(),
        "start_date": pl.Date(),
        "end_date": pl.Date(),
        "known_time": pl.Datetime("us", "UTC"),
        "source": pl.String(),
        "survivorship_bias_free": pl.Boolean(),
    }
