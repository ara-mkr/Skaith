"""Zero-key public market data adapters (Kraken, Yahoo Finance, Alternative.me, Frankfurter).

All endpoints require NO API keys and gracefully degrade to `None` on network errors
or rate limits so callers can fall back cleanly to deterministic demo series labeled `demo: true`.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_KRAKEN_PAIRS: dict[str, str] = {
    "BTC/USD": "XBTUSD",
    "ETH/USD": "ETHUSD",
    "SOL/USD": "SOLUSD",
}

_KRAKEN_INTERVAL_MIN: dict[str, int] = {
    "1m": 1,
    "5m": 5,
    "15m": 15,
    "1h": 60,
    "4h": 240,
    "1D": 1440,
    "1W": 10080,
}

_YAHOO_INTERVAL: dict[str, tuple[str, str]] = {
    "1m": ("1m", "5d"),
    "5m": ("5m", "1mo"),
    "15m": ("15m", "1mo"),
    "1h": ("60m", "6mo"),
    "4h": ("60m", "1y"),
    "1D": ("1d", "5y"),
    "1W": ("1wk", "10y"),
}

_TTL_BARS_SECONDS = 60.0
_TTL_MACRO_SECONDS = 300.0
_CACHE_LOCK = threading.RLock()
_BARS_CACHE: dict[tuple[str, str], tuple[float, list[dict[str, Any]], str]] = {}
_MACRO_CACHE: tuple[float, dict[str, Any]] | None = None


def free_feeds_enabled() -> bool:
    """Return False when explicitly disabled via `HELIX_ENABLE_FREE_FEEDS=false`."""
    raw = os.environ.get("HELIX_ENABLE_FREE_FEEDS", "true").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def clear_free_feed_cache() -> None:
    """Clear in-memory free-feed caches (used by tests)."""
    global _MACRO_CACHE
    with _CACHE_LOCK:
        _BARS_CACHE.clear()
        _MACRO_CACHE = None


def _parse_kraken_ohlc(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if payload.get("error"):
        return []
    result = payload.get("result")
    if not isinstance(result, dict):
        return []
    series = next((v for k, v in result.items() if k != "last" and isinstance(v, list)), None)
    if not series:
        return []
    bars: list[dict[str, Any]] = []
    for row in series:
        if not isinstance(row, list) or len(row) < 7:
            continue
        bars.append(
            {
                "time": int(row[0]),
                "open": round(float(row[1]), 4),
                "high": round(float(row[2]), 4),
                "low": round(float(row[3]), 4),
                "close": round(float(row[4]), 4),
                "volume": int(float(row[6])),
            }
        )
    return bars


def _parse_yahoo_chart(payload: dict[str, Any]) -> list[dict[str, Any]]:
    chart = payload.get("chart")
    if not isinstance(chart, dict):
        return []
    results = chart.get("result")
    if not isinstance(results, list) or not results:
        return []
    first = results[0]
    timestamps = first.get("timestamp")
    quote_list = (first.get("indicators") or {}).get("quote") or []
    if not isinstance(timestamps, list) or not quote_list:
        return []
    q = quote_list[0]
    opens = q.get("open") or []
    highs = q.get("high") or []
    lows = q.get("low") or []
    closes = q.get("close") or []
    volumes = q.get("volume") or []

    bars: list[dict[str, Any]] = []
    for i, ts in enumerate(timestamps):
        if i >= len(closes) or closes[i] is None:
            continue
        o = opens[i] if i < len(opens) and opens[i] is not None else closes[i]
        h = highs[i] if i < len(highs) and highs[i] is not None else closes[i]
        lo = lows[i] if i < len(lows) and lows[i] is not None else closes[i]
        v = volumes[i] if i < len(volumes) and volumes[i] is not None else 0
        bars.append(
            {
                "time": int(ts),
                "open": round(float(o), 4),
                "high": round(float(h), 4),
                "low": round(float(lo), 4),
                "close": round(float(closes[i]), 4),
                "volume": int(float(v)),
            }
        )
    return bars


def fetch_free_bars(
    symbol: str,
    count: int = 500,
    timeframe: str = "1D",
    *,
    client: httpx.Client | None = None,
    timeout_seconds: float = 6.0,
) -> tuple[list[dict[str, Any]], str] | None:
    """Fetch real public OHLCV bars without API keys. Returns `(bars, source)` or `None`."""
    if not free_feeds_enabled() and client is None:
        return None
    sym = symbol.upper()
    tf = timeframe if timeframe in _YAHOO_INTERVAL else "1D"
    # Stress-test counts (> 5000) intentionally use the local generator.
    if count > 5000:
        return None

    cache_key = (sym, tf)
    now = time.monotonic()
    if client is None:
        with _CACHE_LOCK:
            cached = _BARS_CACHE.get(cache_key)
            if cached and (now - cached[0]) < _TTL_BARS_SECONDS:
                return cached[1][-count:], cached[2]

    owns = client is None
    http = client or httpx.Client(
        timeout=timeout_seconds,
        follow_redirects=True,
        headers={"User-Agent": "HelixQuant/0.1 (self-hosted research terminal)"},
    )
    try:
        if sym in _KRAKEN_PAIRS:
            interval_min = _KRAKEN_INTERVAL_MIN.get(tf, 1440)
            resp = http.get(
                "https://api.kraken.com/0/public/OHLC",
                params={"pair": _KRAKEN_PAIRS[sym], "interval": interval_min},
            )
            resp.raise_for_status()
            bars = _parse_kraken_ohlc(resp.json())
            source = "kraken_public"
        elif "/" in sym:
            return None
        else:
            interval, range_str = _YAHOO_INTERVAL.get(tf, ("1d", "5y"))
            resp = http.get(
                f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}",
                params={"range": range_str, "interval": interval},
            )
            resp.raise_for_status()
            bars = _parse_yahoo_chart(resp.json())
            source = "yahoo_public"
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        logger.debug("Free feed lookup failed for %s %s: %s", sym, tf, exc)
        return None
    finally:
        if owns:
            http.close()

    if len(bars) < 10:
        return None
    if client is None:
        with _CACHE_LOCK:
            _BARS_CACHE[cache_key] = (now, bars, source)
    return bars[-count:], source


def fetch_free_macro(
    *,
    client: httpx.Client | None = None,
    timeout_seconds: float = 6.0,
) -> dict[str, Any]:
    """Fetch zero-key macro sentiment (Fear & Greed + FX) with graceful fallback."""
    global _MACRO_CACHE
    now = time.monotonic()
    if client is None and not free_feeds_enabled():
        return {"fear_greed": None, "fx_rates": {}, "sources": []}
    if client is None:
        with _CACHE_LOCK:
            if _MACRO_CACHE is not None and (now - _MACRO_CACHE[0]) < _TTL_MACRO_SECONDS:
                return _MACRO_CACHE[1]

    owns = client is None
    http = client or httpx.Client(
        timeout=timeout_seconds,
        follow_redirects=True,
        headers={"User-Agent": "HelixQuant/0.1 (self-hosted research terminal)"},
    )
    fear_greed: dict[str, Any] | None = None
    fx_rates: dict[str, float] = {}
    sources: list[str] = []
    try:
        try:
            r_fg = http.get("https://api.alternative.me/fng/", params={"limit": 1})
            r_fg.raise_for_status()
            rows = r_fg.json().get("data") or []
            if rows:
                fear_greed = {
                    "value": int(rows[0]["value"]),
                    "classification": str(rows[0].get("value_classification", "")),
                    "timestamp": int(rows[0].get("timestamp", 0)),
                }
                sources.append("alternative_me")
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            pass

        try:
            r_fx = http.get(
                "https://api.frankfurter.dev/v1/latest",
                params={"base": "USD", "symbols": "EUR,GBP,JPY,CAD,CHF"},
            )
            r_fx.raise_for_status()
            rates = r_fx.json().get("rates") or {}
            if isinstance(rates, dict):
                fx_rates = {str(k): float(v) for k, v in rates.items()}
                sources.append("frankfurter_ecb")
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            pass
    finally:
        if owns:
            http.close()

    payload = {"fear_greed": fear_greed, "fx_rates": fx_rates, "sources": sources}
    if client is None:
        with _CACHE_LOCK:
            _MACRO_CACHE = (now, payload)
    return payload
