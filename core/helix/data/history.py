"""Real daily price history: dividend-adjusted, closed bars only, cached and fingerprinted."""

from __future__ import annotations

import hashlib
import io
import json
import logging
import re
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

import httpx
import numpy as np
import polars as pl
from pydantic import BaseModel

from helix.data.sources.free_market import free_feeds_enabled
from helix.fsio import atomic_write_bytes, atomic_write_text

logger = logging.getLogger(__name__)

NEW_YORK = ZoneInfo("America/New_York")
MARKET_OPEN = time(9, 30)
MARKET_CLOSE = time(16, 0)
_SETTLE = timedelta(minutes=20)  # closing auction prints and vendor lag
_RETRY_AFTER = timedelta(minutes=15)
_SYMBOL_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,11}(/USD)?$")
_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; research)"}


class DataUnavailableError(RuntimeError):
    """Raised instead of silently falling back to made-up prices."""


class HistoryMeta(BaseModel):
    """Provenance and quality facts for one cached series."""

    symbol: str
    source: str
    fetched_at: datetime
    first_bar: datetime
    last_bar: datetime
    rows: int
    fingerprint: str
    repaired_rows: int = 0
    largest_gap_days: int = 0
    largest_move_pct: float = 0.0
    stale: bool = False


@dataclass(frozen=True, slots=True)
class RawHistory:
    """Vendor rows before adjustment. `timestamps` are bar-open epoch seconds."""

    timestamps: list[int]
    opens: list[float | None]
    highs: list[float | None]
    lows: list[float | None]
    closes: list[float | None]
    volumes: list[float | None]
    adj_closes: list[float | None]
    source: str


@dataclass(frozen=True, slots=True)
class Quote:
    """Latest traded price with the exchange timestamp it was struck at."""

    symbol: str
    price: float
    as_of: datetime
    source: str


@dataclass(frozen=True, slots=True)
class CorporateAction:
    """A split (new shares per old share) or a dividend (dollars per share, as paid that day)."""

    symbol: str
    ex_at: datetime  # the opening bell of the first day without the right to it
    kind: Literal["split", "dividend"]
    value: float


def normalize_symbol(symbol: str) -> str:
    """Upper-case and validate a ticker; also keeps it safe to use in a path or URL."""
    sym = symbol.strip().upper()
    if not _SYMBOL_RE.match(sym):
        raise ValueError(f"Not a valid symbol: {symbol!r}")
    return sym


def is_crypto(symbol: str) -> bool:
    return symbol.endswith("/USD")


def _vendor_symbol(symbol: str) -> str:
    return symbol.replace("/", "-") if is_crypto(symbol) else symbol.replace(".", "-")


def market_is_open(symbol: str, now: datetime) -> bool:
    """Regular US session check. Holidays are caught by the quote's own timestamp."""
    if is_crypto(symbol):
        return True
    local = now.astimezone(NEW_YORK)
    return local.weekday() < 5 and MARKET_OPEN <= local.time() < MARKET_CLOSE


def last_closed_session(symbol: str, now: datetime) -> datetime:
    """Session date (as UTC midnight) of the newest daily bar that can be complete at `now`."""
    if is_crypto(symbol):
        day = now.astimezone(UTC).date() - timedelta(days=1)
    else:
        local = (now - _SETTLE).astimezone(NEW_YORK)
        day = local.date() if local.time() >= MARKET_CLOSE else local.date() - timedelta(days=1)
        while day.weekday() >= 5:
            day -= timedelta(days=1)
    return datetime(day.year, day.month, day.day, tzinfo=UTC)


def _fetch_yahoo(symbol: str) -> RawHistory:
    params: dict[str, str | int] = {"period1": 0, "period2": 4_102_444_800, "interval": "1d"}
    with httpx.Client(timeout=20.0, follow_redirects=True, headers=_HEADERS) as client:
        resp = client.get(_CHART_URL.format(symbol=_vendor_symbol(symbol)), params=params)
        resp.raise_for_status()
        payload = resp.json()
    result = ((payload.get("chart") or {}).get("result") or [None])[0]
    if not result or not result.get("timestamp"):
        raise DataUnavailableError(f"No price history found for {symbol}")
    quote = result["indicators"]["quote"][0]
    adj = (result["indicators"].get("adjclose") or [{}])[0].get("adjclose") or quote["close"]
    return RawHistory(
        timestamps=[int(t) for t in result["timestamp"]],
        opens=quote["open"],
        highs=quote["high"],
        lows=quote["low"],
        closes=quote["close"],
        volumes=quote["volume"],
        adj_closes=adj,
        source="yahoo",
    )


def fetch_quote(symbol: str) -> Quote:
    """Latest regular-session price. Raises `DataUnavailableError` when it cannot be read."""
    sym = normalize_symbol(symbol)
    if not free_feeds_enabled():
        raise DataUnavailableError("Market data feeds are turned off")
    try:
        with httpx.Client(timeout=10.0, follow_redirects=True, headers=_HEADERS) as client:
            resp = client.get(
                _CHART_URL.format(symbol=_vendor_symbol(sym)),
                params={"range": "1d", "interval": "1m"},
            )
            resp.raise_for_status()
            meta = resp.json()["chart"]["result"][0]["meta"]
        price = float(meta["regularMarketPrice"])
        as_of = datetime.fromtimestamp(int(meta["regularMarketTime"]), tz=UTC)
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise DataUnavailableError(f"No quote for {sym}: {type(exc).__name__}") from exc
    if price <= 0.0:
        raise DataUnavailableError(f"No quote for {sym}")
    return Quote(symbol=sym, price=price, as_of=as_of, source="yahoo")


def parse_actions(symbol: str, result: dict[str, Any]) -> list[CorporateAction]:
    """Read the vendor's events, oldest first."""
    events = result.get("events") or {}
    splits = [
        CorporateAction(
            symbol,
            datetime.fromtimestamp(int(e["date"]), tz=UTC),
            "split",
            float(e["numerator"]) / float(e["denominator"]),
        )
        for e in (events.get("splits") or {}).values()
    ]
    out = list(splits)
    for e in (events.get("dividends") or {}).values():
        at, amount = datetime.fromtimestamp(int(e["date"]), tz=UTC), float(e["amount"])
        for split in splits:  # the vendor restates old dividends in today's shares
            if split.ex_at > at:
                amount *= split.value
        out.append(CorporateAction(symbol, at, "dividend", amount))
    return sorted((a for a in out if a.value > 0), key=lambda a: a.ex_at)


def fetch_actions(symbol: str) -> list[CorporateAction]:
    """Splits and dividends of the past year."""
    sym = normalize_symbol(symbol)
    if is_crypto(sym):
        return []
    if not free_feeds_enabled():
        raise DataUnavailableError("Market data feeds are turned off")
    try:
        with httpx.Client(timeout=10.0, follow_redirects=True, headers=_HEADERS) as client:
            resp = client.get(
                _CHART_URL.format(symbol=_vendor_symbol(sym)),
                params={"range": "1y", "interval": "1d", "events": "div,splits"},
            )
            resp.raise_for_status()
            return parse_actions(sym, resp.json()["chart"]["result"][0])
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise DataUnavailableError(
            f"No split or dividend list for {sym}: {type(exc).__name__}"
        ) from exc


def _session_date(symbol: str, epoch: int) -> datetime:
    tz = UTC if is_crypto(symbol) else NEW_YORK
    d = datetime.fromtimestamp(epoch, tz=tz).date()
    return datetime(d.year, d.month, d.day, tzinfo=UTC)


def build_frame(symbol: str, raw: RawHistory, now: datetime) -> tuple[pl.DataFrame, int]:
    """Adjust, clean and de-duplicate vendor rows. Returns the frame and the repaired-row count."""
    cutoff = last_closed_session(symbol, now)
    rows: dict[datetime, tuple[float, float, float, float, float]] = {}
    repaired = 0
    for i, epoch in enumerate(raw.timestamps):
        close, adj = raw.closes[i], raw.adj_closes[i]
        if close is None or adj is None or close <= 0.0 or adj <= 0.0:
            continue
        day = _session_date(symbol, epoch)
        if day > cutoff:
            continue
        ratio = adj / close
        o = (raw.opens[i] or close) * ratio
        h = (raw.highs[i] or close) * ratio
        lo = (raw.lows[i] or close) * ratio
        fixed_h, fixed_l = max(o, h, lo, adj), min(o, h, lo, adj)
        if fixed_h > h * (1 + 1e-9) or fixed_l < lo * (1 - 1e-9):
            repaired += 1
        volume = float(raw.volumes[i] or 0.0)
        # The vendor quotes crypto volume in dollars; the engine expects units.
        units = volume / close if is_crypto(symbol) else volume / ratio
        rows[day] = (o, fixed_h, fixed_l, adj, units)
    if len(rows) < 30:
        raise DataUnavailableError(f"Not enough price history for {symbol} ({len(rows)} bars)")
    days = sorted(rows)
    frame = pl.DataFrame(
        {
            "symbol": [symbol] * len(days),
            "event_time": days,
            "open": [rows[d][0] for d in days],
            "high": [rows[d][1] for d in days],
            "low": [rows[d][2] for d in days],
            "close": [rows[d][3] for d in days],
            "volume": [rows[d][4] for d in days],
        },
        schema_overrides={"event_time": pl.Datetime("us", "UTC")},
    )
    return frame, repaired


def fingerprint(frame: pl.DataFrame) -> str:
    """Content hash of the price data, independent of file format or library version."""
    digest = hashlib.sha256()
    ordered = frame.sort(["symbol", "event_time"])
    digest.update("\x1f".join(ordered["symbol"].to_list()).encode())
    digest.update(ordered["event_time"].dt.epoch("s").to_numpy().astype("<i8").tobytes())
    for col in ("open", "high", "low", "close", "volume"):
        digest.update(ordered[col].to_numpy().astype("<f8").tobytes())
    return digest.hexdigest()[:16]


class HistoryStore:
    """Disk-cached daily history shared by research, the paper desk and the API."""

    def __init__(
        self,
        data_dir: Path,
        *,
        fetcher: Callable[[str], RawHistory] | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.dir = Path(data_dir) / "history"
        self._fetcher = fetcher
        self._clock = clock or (lambda: datetime.now(tz=UTC))
        self._guard = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}
        self._memory: dict[str, tuple[pl.DataFrame, HistoryMeta]] = {}
        self._attempts: dict[str, datetime] = {}

    def _paths(self, symbol: str) -> tuple[Path, Path]:
        stem = symbol.replace("/", "_")
        return self.dir / f"{stem}.parquet", self.dir / f"{stem}.json"

    def _load_cached(self, symbol: str) -> tuple[pl.DataFrame, HistoryMeta] | None:
        if symbol in self._memory:
            return self._memory[symbol]
        parquet, meta_path = self._paths(symbol)
        if not parquet.exists() or not meta_path.exists():
            return None
        try:
            frame = pl.read_parquet(parquet)
            meta = HistoryMeta.model_validate_json(meta_path.read_text(encoding="utf-8"))
            if fingerprint(frame) != meta.fingerprint:
                raise ValueError("fingerprint mismatch")
        except (OSError, ValueError, pl.exceptions.PolarsError) as exc:
            logger.warning("Ignoring damaged price cache for %s: %s", symbol, exc)
            return None
        self._memory[symbol] = (frame, meta)
        return frame, meta

    def get(self, symbol: str) -> tuple[pl.DataFrame, HistoryMeta]:
        """Return adjusted closed daily bars, refreshing when a newer session has closed."""
        sym = normalize_symbol(symbol)
        with self._guard:
            lock = self._locks.setdefault(sym, threading.Lock())
        with lock:
            now = self._clock()
            cached = self._load_cached(sym)
            if cached is not None:
                current = cached[1].last_bar >= last_closed_session(sym, now)
                last_try = self._attempts.get(sym, cached[1].fetched_at)
                if current or now - last_try < _RETRY_AFTER:
                    return cached
            try:
                self._attempts[sym] = now
                return self._refresh(sym, now)
            except (httpx.HTTPError, DataUnavailableError, KeyError, TypeError, ValueError) as exc:
                if cached is not None:
                    logger.warning("Refresh failed for %s, using cached bars: %s", sym, exc)
                    return cached[0], cached[1].model_copy(update={"stale": True})
                if isinstance(exc, DataUnavailableError):
                    raise
                raise DataUnavailableError(
                    f"Could not load price history for {sym} ({type(exc).__name__}). "
                    "Check the symbol and your internet connection."
                ) from exc

    def _refresh(self, sym: str, now: datetime) -> tuple[pl.DataFrame, HistoryMeta]:
        if self._fetcher is None and not free_feeds_enabled():
            raise DataUnavailableError("Market data feeds are turned off and nothing is cached")
        raw = (self._fetcher or _fetch_yahoo)(sym)
        frame, repaired = build_frame(sym, raw, now)
        closes = frame["close"].to_numpy()
        gaps = frame["event_time"].diff().dt.total_days().drop_nulls()
        meta = HistoryMeta(
            symbol=sym,
            source=raw.source,
            fetched_at=now,
            first_bar=frame["event_time"][0],
            last_bar=frame["event_time"][-1],
            rows=frame.height,
            fingerprint=fingerprint(frame),
            repaired_rows=repaired,
            largest_gap_days=int(gaps.max() or 0),  # type: ignore[arg-type]
            largest_move_pct=float(np.max(np.abs(closes[1:] / closes[:-1] - 1.0)) * 100.0),
        )
        buf = io.BytesIO()
        frame.write_parquet(buf)
        parquet, meta_path = self._paths(sym)
        atomic_write_bytes(parquet, buf.getvalue())
        atomic_write_text(meta_path, meta.model_dump_json(indent=2))
        self._memory[sym] = (frame, meta)
        return frame, meta

    def panel(self, symbols: list[str]) -> tuple[pl.DataFrame, list[HistoryMeta]]:
        """Load many symbols in parallel and stack them. Fails loudly if any is missing."""
        unique = list(dict.fromkeys(normalize_symbol(s) for s in symbols))
        if not unique:
            raise ValueError("At least one symbol is required")
        with ThreadPoolExecutor(max_workers=min(8, len(unique))) as pool:
            loaded = list(pool.map(self.get, unique))
        frame = pl.concat([f for f, _ in loaded]).sort(["event_time", "symbol"])
        return frame, [m for _, m in loaded]

    def inventory(self) -> list[dict[str, Any]]:
        """Metadata of everything cached on disk."""
        if not self.dir.exists():
            return []
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(self.dir.glob("*.json"))]
