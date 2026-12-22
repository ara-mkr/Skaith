"""DuckDB + Parquet point-in-time data store.

Every dataset stores both `event_time` and `known_time` in UTC. Every query
requires a timezone-aware `as_of` timestamp and filters `known_time <= as_of`
inside DuckDB SQL. Raw price history is never overwritten; corporate-action
adjustments are applied dynamically using only actions known as of `as_of`.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import polars as pl

from helix.domain.types import (
    AssetClass,
    Bar,
    CorporateAction,
    CorporateActionType,
    FilingRecord,
    MacroObservation,
    NewsItem,
    OrderBookSnapshot,
    Timeframe,
    UniverseMember,
    ensure_utc,
)

_SAFE_TOKEN_RE = re.compile(r"[^A-Za-z0-9._-]+")
_ALLOWED_SQL_COLS = frozenset(
    {
        "source",
        "symbol",
        "timeframe",
        "event_time",
        "known_time",
        "action_type",
        "ex_date",
        "content_hash",
        "accession_number",
        "series_id",
        "observation_date",
        "universe",
        "start_date",
    }
)


def _validate_col_list(expr: str) -> str:
    cols = [part.strip() for part in expr.split(",") if part.strip()]
    for col in cols:
        if col not in _ALLOWED_SQL_COLS:
            raise ValueError(f"Disallowed SQL column identifier: {col}")
    return ", ".join(cols)


def _safe_token(value: str) -> str:
    cleaned = _SAFE_TOKEN_RE.sub("_", value.strip().upper())
    return cleaned or "UNKNOWN"


def _safe_lower(value: str) -> str:
    cleaned = _SAFE_TOKEN_RE.sub("_", value.strip().lower())
    return cleaned or "unknown"


def _atomic_write_parquet(frame: pl.DataFrame, target: Path) -> None:
    """Write a Polars DataFrame to Parquet atomically via temp file + replace."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".helix_", suffix=".parquet", dir=target.parent)
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        frame.write_parquet(tmp_path)
        os.replace(tmp_path, target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _merge_and_write(
    target: Path,
    new_frame: pl.DataFrame,
    key_cols: list[str],
    sort_cols: list[str],
) -> int:
    """Append new rows to an existing Parquet partition, deduplicating on key_cols."""
    if new_frame.is_empty():
        return 0
    if target.exists():
        existing = pl.read_parquet(target)
        combined = pl.concat([existing, new_frame], how="diagonal_relaxed")
    else:
        combined = new_frame
    deduped = combined.unique(subset=key_cols, keep="last").sort(sort_cols)
    _atomic_write_parquet(deduped, target)
    return new_frame.height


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


def apply_point_in_time_adjustments(
    bars: pl.DataFrame,
    actions: pl.DataFrame,
) -> pl.DataFrame:
    """Compute backward-adjusted OHLCV columns using already PIT-filtered actions.

    Assumes both `bars` and `actions` have already been filtered to `known_time <= as_of`.
    Never removes or mutates raw price columns; appends `adj_factor`, `adj_open`,
    `adj_high`, `adj_low`, `adj_close`, and `adj_volume`.
    """
    if bars.is_empty():
        return bars.with_columns(
            pl.lit(1.0).cast(pl.Float64).alias("adj_factor"),
            pl.col("open").alias("adj_open"),
            pl.col("high").alias("adj_high"),
            pl.col("low").alias("adj_low"),
            pl.col("close").alias("adj_close"),
            pl.col("volume").alias("adj_volume"),
        )

    if actions.is_empty():
        return bars.with_columns(
            pl.lit(1.0).cast(pl.Float64).alias("adj_factor"),
            pl.col("open").alias("adj_open"),
            pl.col("high").alias("adj_high"),
            pl.col("low").alias("adj_low"),
            pl.col("close").alias("adj_close"),
            pl.col("volume").alias("adj_volume"),
        )

    parts: list[pl.DataFrame] = []
    for key, sym_bars in bars.group_by("symbol", maintain_order=True):
        sym = str(key[0])
        sym_actions = actions.filter(pl.col("symbol") == sym).sort("ex_date")
        ordered = sym_bars.sort("event_time")
        if sym_actions.is_empty():
            parts.append(
                ordered.with_columns(
                    pl.lit(1.0).cast(pl.Float64).alias("adj_factor"),
                    pl.col("open").alias("adj_open"),
                    pl.col("high").alias("adj_high"),
                    pl.col("low").alias("adj_low"),
                    pl.col("close").alias("adj_close"),
                    pl.col("volume").alias("adj_volume"),
                )
            )
            continue

        bar_dates = ordered["event_time"].dt.date().to_list()
        bar_closes = ordered["close"].to_list()
        price_factors = [1.0] * len(bar_dates)
        vol_factors = [1.0] * len(bar_dates)

        for action in sym_actions.iter_rows(named=True):
            ex_date = action["ex_date"]
            atype = action["action_type"]
            if atype in {CorporateActionType.SPLIT.value, CorporateActionType.REVERSE_SPLIT.value}:
                ratio = float(action["split_ratio"])
                if ratio <= 0.0:
                    continue
                for idx, bdate in enumerate(bar_dates):
                    if bdate < ex_date:
                        price_factors[idx] /= ratio
                        vol_factors[idx] *= ratio
            elif atype == CorporateActionType.DIVIDEND.value:
                cash = float(action["cash_amount"])
                prior_close: float | None = None
                for idx, bdate in enumerate(bar_dates):
                    if bdate < ex_date:
                        prior_close = float(bar_closes[idx])
                if prior_close is not None and prior_close > cash and cash > 0.0:
                    div_factor = (prior_close - cash) / prior_close
                    for idx, bdate in enumerate(bar_dates):
                        if bdate < ex_date:
                            price_factors[idx] *= div_factor

        enriched = (
            ordered.with_columns(
                pl.Series("adj_factor", price_factors, dtype=pl.Float64),
                pl.Series("_vol_factor", vol_factors, dtype=pl.Float64),
            )
            .with_columns(
                (pl.col("open") * pl.col("adj_factor")).alias("adj_open"),
                (pl.col("high") * pl.col("adj_factor")).alias("adj_high"),
                (pl.col("low") * pl.col("adj_factor")).alias("adj_low"),
                (pl.col("close") * pl.col("adj_factor")).alias("adj_close"),
                (pl.col("volume") * pl.col("_vol_factor")).alias("adj_volume"),
            )
            .drop("_vol_factor")
        )
        parts.append(enriched)

    return pl.concat(parts, how="vertical").sort(["symbol", "event_time"])


class DataStore:
    """Point-in-time DuckDB + Parquet store rooted at `data_dir`."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Partition path helpers
    # ------------------------------------------------------------------
    def _bars_path(self, source: str, timeframe: Timeframe | str, symbol: str) -> Path:
        tf_val = timeframe.value if isinstance(timeframe, Timeframe) else str(timeframe)
        return (
            self.data_dir
            / "bars"
            / _safe_lower(source)
            / _safe_lower(tf_val)
            / f"{_safe_token(symbol)}.parquet"
        )

    def _corporate_actions_path(self, source: str, symbol: str) -> Path:
        return (
            self.data_dir
            / "corporate_actions"
            / _safe_lower(source)
            / f"{_safe_token(symbol)}.parquet"
        )

    def _order_books_path(self, source: str, symbol: str) -> Path:
        return (
            self.data_dir / "order_books" / _safe_lower(source) / f"{_safe_token(symbol)}.parquet"
        )

    def _news_path(self, source: str, symbol: str) -> Path:
        return self.data_dir / "news" / _safe_lower(source) / f"{_safe_token(symbol)}.parquet"

    def _filings_path(self, source: str, symbol: str) -> Path:
        return self.data_dir / "filings" / _safe_lower(source) / f"{_safe_token(symbol)}.parquet"

    def _macro_path(self, source: str, series_id: str) -> Path:
        return self.data_dir / "macro" / _safe_lower(source) / f"{_safe_token(series_id)}.parquet"

    def _universe_path(self, universe: str) -> Path:
        return self.data_dir / "universe" / f"{_safe_lower(universe)}.parquet"

    # ------------------------------------------------------------------
    # Writers
    # ------------------------------------------------------------------
    def write_bars(self, bars: Sequence[Bar]) -> int:
        """Persist validated bars partitioned by source/timeframe/symbol."""
        if not bars:
            return 0
        rows = [
            {
                "source": b.source.lower(),
                "symbol": b.symbol.upper(),
                "timeframe": b.timeframe.value,
                "asset_class": b.asset_class.value,
                "event_time": b.event_time,
                "known_time": b.known_time,
                "open": float(b.open),
                "high": float(b.high),
                "low": float(b.low),
                "close": float(b.close),
                "volume": float(b.volume),
                "vwap": float(b.vwap) if b.vwap is not None else None,
                "trade_count": b.trade_count,
            }
            for b in bars
        ]
        frame = pl.DataFrame(rows, schema=_bars_schema())
        written = 0
        for keys, part in frame.group_by(["source", "timeframe", "symbol"]):
            src, tf, sym = str(keys[0]), str(keys[1]), str(keys[2])
            target = self._bars_path(src, tf, sym)
            written += _merge_and_write(
                target,
                part,
                key_cols=["source", "symbol", "timeframe", "event_time", "known_time"],
                sort_cols=["event_time", "known_time"],
            )
        return written

    def write_corporate_actions(self, actions: Sequence[CorporateAction]) -> int:
        """Persist corporate actions separately from raw price bars."""
        if not actions:
            return 0
        rows = [
            {
                "source": a.source.lower(),
                "symbol": a.symbol.upper(),
                "action_type": a.action_type.value,
                "ex_date": a.ex_date,
                "event_time": a.event_time,
                "known_time": a.known_time,
                "split_ratio": float(a.split_ratio) if a.split_ratio is not None else None,
                "cash_amount": float(a.cash_amount) if a.cash_amount is not None else None,
                "currency": a.currency,
            }
            for a in actions
        ]
        frame = pl.DataFrame(rows, schema=_corporate_actions_schema())
        written = 0
        for keys, part in frame.group_by(["source", "symbol"]):
            target = self._corporate_actions_path(str(keys[0]), str(keys[1]))
            written += _merge_and_write(
                target,
                part,
                key_cols=["source", "symbol", "action_type", "ex_date", "known_time"],
                sort_cols=["ex_date", "known_time"],
            )
        return written

    def write_order_books(self, snapshots: Sequence[OrderBookSnapshot]) -> int:
        """Persist order book snapshots."""
        if not snapshots:
            return 0
        rows = [
            {
                "source": s.source.lower(),
                "symbol": s.symbol.upper(),
                "event_time": s.event_time,
                "known_time": s.known_time,
                "best_bid": s.best_bid,
                "best_ask": s.best_ask,
                "spread": s.spread,
                "bids_json": json.dumps([lvl.model_dump() for lvl in s.bids]),
                "asks_json": json.dumps([lvl.model_dump() for lvl in s.asks]),
            }
            for s in snapshots
        ]
        frame = pl.DataFrame(rows, schema=_order_books_schema())
        written = 0
        for keys, part in frame.group_by(["source", "symbol"]):
            target = self._order_books_path(str(keys[0]), str(keys[1]))
            written += _merge_and_write(
                target,
                part,
                key_cols=["source", "symbol", "event_time", "known_time"],
                sort_cols=["event_time", "known_time"],
            )
        return written

    def write_news(self, items: Sequence[NewsItem]) -> int:
        """Persist news items deduplicated by source, symbol, content_hash, and known_time."""
        if not items:
            return 0
        rows = [
            {
                "source": item.source.lower(),
                "article_id": item.article_id,
                "symbol": item.symbol.upper(),
                "event_time": item.event_time,
                "known_time": item.known_time,
                "headline": item.headline,
                "summary": item.summary,
                "url": item.url,
                "publisher": item.publisher,
                "content_hash": item.content_hash,
            }
            for item in items
        ]
        frame = pl.DataFrame(rows, schema=_news_schema())
        written = 0
        for keys, part in frame.group_by(["source", "symbol"]):
            target = self._news_path(str(keys[0]), str(keys[1]))
            written += _merge_and_write(
                target,
                part,
                key_cols=["source", "symbol", "content_hash", "known_time"],
                sort_cols=["event_time", "known_time"],
            )
        return written

    def write_filings(self, filings: Sequence[FilingRecord]) -> int:
        """Persist SEC EDGAR filings."""
        if not filings:
            return 0
        rows = [
            {
                "source": f.source.lower(),
                "symbol": f.symbol.upper(),
                "cik": f.cik,
                "accession_number": f.accession_number,
                "form_type": f.form_type,
                "event_time": f.event_time,
                "known_time": f.known_time,
                "filing_date": f.filing_date,
                "report_date": f.report_date,
                "primary_document": f.primary_document,
                "url": f.url,
            }
            for f in filings
        ]
        frame = pl.DataFrame(rows, schema=_filings_schema())
        written = 0
        for keys, part in frame.group_by(["source", "symbol"]):
            target = self._filings_path(str(keys[0]), str(keys[1]))
            written += _merge_and_write(
                target,
                part,
                key_cols=["source", "symbol", "accession_number", "known_time"],
                sort_cols=["event_time", "known_time"],
            )
        return written

    def write_macro(self, observations: Sequence[MacroObservation]) -> int:
        """Persist FRED/ALFRED macro series observations preserving vintages."""
        if not observations:
            return 0
        rows = [
            {
                "source": o.source.lower(),
                "series_id": o.series_id.upper(),
                "event_time": o.event_time,
                "known_time": o.known_time,
                "observation_date": o.observation_date,
                "value": float(o.value),
            }
            for o in observations
        ]
        frame = pl.DataFrame(rows, schema=_macro_schema())
        written = 0
        for keys, part in frame.group_by(["source", "series_id"]):
            target = self._macro_path(str(keys[0]), str(keys[1]))
            written += _merge_and_write(
                target,
                part,
                key_cols=["source", "series_id", "observation_date", "known_time"],
                sort_cols=["observation_date", "known_time"],
            )
        return written

    def write_universe(self, members: Sequence[UniverseMember]) -> int:
        """Persist point-in-time universe membership intervals."""
        if not members:
            return 0
        rows = [
            {
                "universe": m.universe.lower(),
                "symbol": m.symbol.upper(),
                "asset_class": m.asset_class.value,
                "start_date": m.start_date,
                "end_date": m.end_date,
                "known_time": m.known_time,
                "source": m.source.lower(),
                "survivorship_bias_free": m.survivorship_bias_free,
            }
            for m in members
        ]
        frame = pl.DataFrame(rows, schema=_universe_schema())
        written = 0
        for keys, part in frame.group_by(["universe"]):
            target = self._universe_path(str(keys[0]))
            written += _merge_and_write(
                target,
                part,
                key_cols=["universe", "symbol", "start_date", "known_time"],
                sort_cols=["start_date", "symbol", "known_time"],
            )
        return written

    # ------------------------------------------------------------------
    # Internal DuckDB PIT query helper
    # ------------------------------------------------------------------
    def _query_parquet(
        self,
        files: list[Path],
        as_of: datetime,
        schema: dict[str, pl.DataType],
        extra_where: str = "",
        extra_params: Sequence[object] = (),
        order_by: str = "event_time, known_time",
        dedup_partition: str | None = None,
    ) -> pl.DataFrame:
        as_of_utc = ensure_utc(as_of)
        existing = [str(p) for p in files if p.exists()]
        if not existing:
            return pl.DataFrame(schema=schema)

        con = duckdb.connect(database=":memory:")
        try:
            con.execute("SET TimeZone = 'UTC'")
            where_clauses = ["known_time <= ?"]
            params: list[object] = [existing, as_of_utc]
            if extra_where:
                where_clauses.append(extra_where)
                params.extend(extra_params)
            where_sql = " AND ".join(where_clauses)
            safe_order_by = _validate_col_list(order_by)

            if dedup_partition:
                safe_partition = _validate_col_list(dedup_partition)
                sql = (
                    "SELECT * EXCLUDE (_rn) FROM ("  # noqa: S608 - identifiers validated above
                    "  SELECT *, ROW_NUMBER() OVER ("
                    f"    PARTITION BY {safe_partition} ORDER BY known_time DESC"
                    "  ) AS _rn "
                    "  FROM read_parquet(?, union_by_name=true) "
                    f"  WHERE {where_sql}"
                    f") WHERE _rn = 1 ORDER BY {safe_order_by}"
                )
            else:
                sql = (
                    "SELECT * FROM read_parquet(?, union_by_name=true) "  # noqa: S608 - validated
                    f"WHERE {where_sql} ORDER BY {safe_order_by}"
                )
            frame = con.execute(sql, params).pl()
        finally:
            con.close()

        # Normalize timestamp columns strictly to UTC microsecond dtype.
        casts = [
            pl.col(col).dt.convert_time_zone("UTC").cast(pl.Datetime("us", "UTC"))
            for col in ("event_time", "known_time")
            if col in frame.columns
        ]
        return frame.with_columns(casts) if casts else frame

    # ------------------------------------------------------------------
    # Point-in-time Readers
    # ------------------------------------------------------------------
    def get_bars(
        self,
        *,
        source: str,
        symbols: Sequence[str],
        timeframe: Timeframe | str,
        as_of: datetime,
        start: datetime | None = None,
        end: datetime | None = None,
        adjusted: bool = False,
        latest_only: bool = True,
    ) -> pl.DataFrame:
        """Query bars known at or before `as_of` (UTC). Never returns future rows."""
        tf_val = timeframe.value if isinstance(timeframe, Timeframe) else str(timeframe)
        files = [self._bars_path(source, tf_val, s) for s in symbols]
        clauses: list[str] = []
        params: list[object] = []
        if start is not None:
            clauses.append("event_time >= ?")
            params.append(ensure_utc(start))
        if end is not None:
            clauses.append("event_time <= ?")
            params.append(ensure_utc(end))

        bars = self._query_parquet(
            files=files,
            as_of=as_of,
            schema=_bars_schema(),
            extra_where=" AND ".join(clauses),
            extra_params=params,
            order_by="symbol, event_time, known_time",
            dedup_partition="source, symbol, timeframe, event_time" if latest_only else None,
        )
        if not adjusted:
            return bars
        actions = self.get_corporate_actions(source=source, symbols=symbols, as_of=as_of)
        return apply_point_in_time_adjustments(bars, actions)

    def get_corporate_actions(
        self,
        *,
        source: str,
        symbols: Sequence[str],
        as_of: datetime,
    ) -> pl.DataFrame:
        """Query corporate actions known at or before `as_of`."""
        files = [self._corporate_actions_path(source, s) for s in symbols]
        return self._query_parquet(
            files=files,
            as_of=as_of,
            schema=_corporate_actions_schema(),
            order_by="symbol, ex_date, known_time",
            dedup_partition="source, symbol, action_type, ex_date",
        )

    def get_order_books(
        self,
        *,
        source: str,
        symbols: Sequence[str],
        as_of: datetime,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> pl.DataFrame:
        """Query order book snapshots known at or before `as_of`."""
        files = [self._order_books_path(source, s) for s in symbols]
        clauses: list[str] = []
        params: list[object] = []
        if start is not None:
            clauses.append("event_time >= ?")
            params.append(ensure_utc(start))
        if end is not None:
            clauses.append("event_time <= ?")
            params.append(ensure_utc(end))
        return self._query_parquet(
            files=files,
            as_of=as_of,
            schema=_order_books_schema(),
            extra_where=" AND ".join(clauses),
            extra_params=params,
            order_by="symbol, event_time, known_time",
        )

    def get_news(
        self,
        *,
        source: str,
        symbols: Sequence[str],
        as_of: datetime,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> pl.DataFrame:
        """Query news items known at or before `as_of`."""
        files = [self._news_path(source, s) for s in symbols]
        clauses: list[str] = []
        params: list[object] = []
        if start is not None:
            clauses.append("event_time >= ?")
            params.append(ensure_utc(start))
        if end is not None:
            clauses.append("event_time <= ?")
            params.append(ensure_utc(end))
        return self._query_parquet(
            files=files,
            as_of=as_of,
            schema=_news_schema(),
            extra_where=" AND ".join(clauses),
            extra_params=params,
            order_by="event_time, known_time",
            dedup_partition="source, symbol, content_hash",
        )

    def get_filings(
        self,
        *,
        symbols: Sequence[str],
        as_of: datetime,
        source: str = "sec_edgar",
        form_types: Sequence[str] | None = None,
    ) -> pl.DataFrame:
        """Query SEC filings known at or before `as_of`."""
        files = [self._filings_path(source, s) for s in symbols]
        extra_where = ""
        extra_params: list[object] = []
        if form_types:
            placeholders = ", ".join("?" for _ in form_types)
            extra_where = f"form_type IN ({placeholders})"
            extra_params.extend(form_types)
        return self._query_parquet(
            files=files,
            as_of=as_of,
            schema=_filings_schema(),
            extra_where=extra_where,
            extra_params=extra_params,
            order_by="symbol, event_time, known_time",
            dedup_partition="source, symbol, accession_number",
        )

    def get_macro(
        self,
        *,
        series_ids: Sequence[str],
        as_of: datetime,
        source: str = "fred",
        latest_only: bool = True,
    ) -> pl.DataFrame:
        """Query macro observations (respecting vintage revisions) known at or before `as_of`."""
        files = [self._macro_path(source, sid) for sid in series_ids]
        return self._query_parquet(
            files=files,
            as_of=as_of,
            schema=_macro_schema(),
            order_by="series_id, observation_date, known_time",
            dedup_partition="source, series_id, observation_date" if latest_only else None,
        )

    def get_universe(
        self,
        *,
        universe: str,
        as_of: datetime,
    ) -> pl.DataFrame:
        """Return universe members active on `as_of.date()` and known at or before `as_of`."""
        as_of_utc = ensure_utc(as_of)
        path = self._universe_path(universe)
        if not path.exists():
            return pl.DataFrame(schema=_universe_schema())

        target_date = as_of_utc.date()
        return self._query_parquet(
            files=[path],
            as_of=as_of_utc,
            schema=_universe_schema(),
            extra_where="start_date <= ? AND (end_date IS NULL OR end_date >= ?)",
            extra_params=[target_date, target_date],
            order_by="symbol, start_date",
            dedup_partition="universe, symbol, start_date",
        )

    def summarize(self) -> dict[str, list[dict[str, object]]]:
        """Summarize stored Parquet partitions, row counts, and timestamp bounds."""
        summary: dict[str, list[dict[str, object]]] = {}
        for dataset in (
            "bars",
            "corporate_actions",
            "order_books",
            "news",
            "filings",
            "macro",
            "universe",
        ):
            root = self.data_dir / dataset
            if not root.exists():
                continue
            entries: list[dict[str, object]] = []
            for path in sorted(root.rglob("*.parquet")):
                df = pl.read_parquet(path)
                rel = path.relative_to(self.data_dir)
                item: dict[str, object] = {
                    "path": str(rel),
                    "rows": df.height,
                }
                if "event_time" in df.columns and df.height > 0:
                    min_ev = df["event_time"].min()
                    max_ev = df["event_time"].max()
                    item["min_event_time"] = (
                        min_ev.isoformat() if isinstance(min_ev, datetime) else str(min_ev)
                    )
                    item["max_event_time"] = (
                        max_ev.isoformat() if isinstance(max_ev, datetime) else str(max_ev)
                    )
                if "known_time" in df.columns and df.height > 0:
                    max_kn = df["known_time"].max()
                    item["max_known_time"] = (
                        max_kn.isoformat() if isinstance(max_kn, datetime) else str(max_kn)
                    )
                entries.append(item)
            if entries:
                summary[dataset] = entries
        return summary

    def default_now(self) -> datetime:
        """Convenience UTC clock helper."""
        return datetime.now(tz=UTC)


def asset_class_for_symbol(symbol: str, source: str) -> AssetClass:
    """Best-effort asset class classification for store metadata."""
    upper = symbol.upper()
    if source.lower() == "ccxt" or "/" in upper:
        return AssetClass.CRYPTO
    if upper in {
        "SPY",
        "QQQ",
        "IWM",
        "DIA",
        "TLT",
        "IEF",
        "GLD",
        "SLV",
        "XLF",
        "XLK",
        "XLE",
        "XLV",
        "XLI",
        "XLY",
        "XLP",
        "XLU",
        "XLB",
        "XLRE",
        "VTI",
        "EFA",
        "EEM",
    }:
        return AssetClass.ETF
    return AssetClass.EQUITY
