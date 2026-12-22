"""Frozen price data. Downloaded once from the app's own feed, hashed, and never refreshed."""

from __future__ import annotations

import gzip
import hashlib
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx
import polars as pl
from helix.data.history import _CHART_URL, _HEADERS, RawHistory, _vendor_symbol, build_frame

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
FROZEN_AT = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)  # last bar used: Friday 18 December 2026

US_INDEX = ["SPY", "QQQ", "IWM"]
SECTORS = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
CROSS_ASSET = ["SPY", "EFA", "EEM", "TLT", "IEF", "GLD", "DBC", "VNQ"]
CRYPTO = ["BTC/USD", "ETH/USD", "SOL/USD"]
MARKETS = {
    "us_index": US_INDEX,
    "sectors": SECTORS,
    "cross_asset": CROSS_ASSET,
    "crypto": CRYPTO,
}
# Every country fund iShares launched on 18 March 1996. Nobody picked these with hindsight.
COUNTRIES = [
    "EWA", "EWC", "EWD", "EWG", "EWH", "EWI", "EWJ", "EWK", "EWL", "EWM", "EWN", "EWO", "EWP",
    "EWQ", "EWS", "EWU", "EWW",
]  # fmt: skip
SYMBOLS = list(dict.fromkeys([*US_INDEX, *SECTORS, *CROSS_ASSET, *CRYPTO, *COUNTRIES]))
TBILL = "^IRX"


def _path(symbol: str) -> Path:
    return RAW / f"{symbol.replace('/', '_').replace('^', '')}.json.gz"


def download(symbol: str) -> None:
    if _path(symbol).exists():
        return
    params = {
        "period1": 0, "period2": 4_102_444_800, "interval": "1d", "events": "div,splits",
    }  # fmt: skip
    vendor = symbol if symbol.startswith("^") else _vendor_symbol(symbol)
    for attempt in range(4):
        resp = httpx.get(
            _CHART_URL.format(symbol=vendor),
            params=params, headers=_HEADERS, timeout=30, follow_redirects=True,
        )  # fmt: skip
        if resp.status_code == 200:
            _path(symbol).write_bytes(gzip.compress(resp.content, mtime=0))
            return
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"{symbol}: HTTP {resp.status_code}")


@lru_cache(maxsize=None)
def vendor(symbol: str) -> dict[str, Any]:
    result: dict[str, Any] = json.loads(gzip.decompress(_path(symbol).read_bytes()))
    return result["chart"]["result"][0]


@lru_cache(maxsize=None)
def raw_history(symbol: str) -> RawHistory:
    r = vendor(symbol)
    q = r["indicators"]["quote"][0]
    adj = (r["indicators"].get("adjclose") or [{}])[0].get("adjclose") or q["close"]
    return RawHistory(
        timestamps=[int(t) for t in r["timestamp"]],
        opens=q["open"], highs=q["high"], lows=q["low"], closes=q["close"],
        volumes=q["volume"], adj_closes=adj, source="yahoo",
    )  # fmt: skip


@lru_cache(maxsize=None)
def frame(symbol: str) -> pl.DataFrame:
    """The bars exactly as the shipped `build_frame` makes them, up to the freeze date."""
    return build_frame(symbol, raw_history(symbol), FROZEN_AT)[0]


def data_hash() -> str:
    digest = hashlib.sha256()
    for symbol in sorted([*SYMBOLS, TBILL]):
        digest.update(symbol.encode() + hashlib.sha256(_path(symbol).read_bytes()).digest())
    return digest.hexdigest()[:16]


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(download, [*SYMBOLS, TBILL]))
    print("data hash", data_hash())
    for s in SYMBOLS:
        f = frame(s)
        print(f"{s:8} {f.height:6} {f['event_time'][0]:%Y-%m-%d} {f['event_time'][-1]:%Y-%m-%d}")
    sys.exit(0)
