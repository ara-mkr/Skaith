"""Phase A: is the price data sound? Gaps, splits, dividends, frozen days, dates, second source."""

from __future__ import annotations

import itertools
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import httpx
import numpy as np

from trials.data import COUNTRIES, CRYPTO, SYMBOLS, data_hash, frame, vendor
from trials.log import record, save


def audit(symbol: str) -> dict[str, object]:
    f, v = frame(symbol), vendor(symbol)
    days = f["event_time"].to_list()
    close, vol = f["close"].to_numpy(), f["volume"].to_numpy()
    crypto = "/" in symbol
    gaps = [(b - a).days for a, b in itertools.pairwise(days)]
    move = np.abs(close[1:] / close[:-1] - 1)
    events = v.get("events", {})
    splits = {
        datetime.fromtimestamp(int(s["date"]), UTC).date().isoformat(): s["splitRatio"]
        for s in events.get("splits", {}).values()
    }
    # A split that was not adjusted for shows up as a one-day jump near its ratio.
    index = {d.date().isoformat(): i for i, d in enumerate(days)}
    unadjusted = [d for d in splits if d in index and index[d] and move[index[d] - 1] > 0.25]
    spy = {d for d in frame("SPY")["event_time"].to_list()}
    mine = {d for d in days}
    missing = 0 if crypto else sum(d >= days[0] and d not in mine for d in spy)
    return {
        "bars": len(days), "first": days[0].date(), "last": days[-1].date(),
        "longest_gap_days": max(gaps), "missing_vs_spy": missing,
        "weekend_bars": 0 if crypto else sum(d.weekday() >= 5 for d in days),
        "unchanged_close_days": int((close[1:] == close[:-1]).sum()),
        "zero_volume_days": int((vol == 0).sum()),
        "largest_move": round(float(move.max()), 3),
        "largest_move_on": days[int(move.argmax()) + 1].date(),
        "dividends": len(events.get("dividends", {})), "splits": splits,
        "splits_not_adjusted": unadjusted,
    }  # fmt: skip


def raw_closes(symbol: str) -> dict[str, float]:
    v = vendor(symbol)
    tz = 0 if "/" in symbol else -5 * 3600
    return {
        datetime.fromtimestamp(t + tz, UTC).date().isoformat(): c
        for t, c in zip(v["timestamp"], v["indicators"]["quote"][0]["close"], strict=True)
        if c is not None
    }


def second_source(symbol: str) -> dict[str, object]:
    """Kraken for coins, Cboe for funds. Unadjusted closes on the days both have."""
    if "/" in symbol:
        pair = {"BTC/USD": "XBTUSD", "ETH/USD": "ETHUSD", "SOL/USD": "SOLUSD"}[symbol]
        body = httpx.get(
            "https://api.kraken.com/0/public/OHLC", params={"pair": pair, "interval": 1440},
            timeout=12,
        ).json()["result"]  # fmt: skip
        rows = next(v for k, v in body.items() if k != "last")[:-1]
        other = {datetime.fromtimestamp(r[0], UTC).date().isoformat(): float(r[4]) for r in rows}
        name = "kraken"
    else:
        body = httpx.get(
            f"https://cdn.cboe.com/api/global/delayed_quotes/charts/historical/{symbol}.json",
            follow_redirects=True,
            timeout=20,
        ).json()["data"]
        other = {r["date"]: float(r["close"]) for r in body if float(r["close"]) > 0}
        name = "cboe"
    mine = raw_closes(symbol)
    both = sorted(set(mine) & set(other))
    gap = np.array([mine[d] / other[d] - 1 for d in both])
    worst = int(np.abs(gap).argmax())
    return {
        "source": name, "days": len(both), "only_in_second": len(set(other) - set(mine)),
        "median_gap_bps": round(float(np.median(np.abs(gap))) * 1e4, 2),
        "days_off_by_1pct": int((np.abs(gap) > 0.01).sum()),
        "worst": [both[worst], round(float(gap[worst]), 4)],
    }  # fmt: skip


def attempt(symbol: str) -> dict[str, object]:
    try:
        return second_source(symbol)
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def main() -> None:
    table = {s: audit(s) for s in SYMBOLS}
    names = ["SPY", "XLE", "TLT", "GLD", "EEM", "DBC", "QQQ", "EWJ", *CRYPTO]
    with ThreadPoolExecutor(len(names)) as pool:
        compared = dict(zip(names, pool.map(attempt, names), strict=True))
    bad = [
        s for s, r in table.items()
        if r["splits_not_adjusted"] or r["weekend_bars"] or r["longest_gap_days"] > 12
        or r["missing_vs_spy"] > 5
    ]  # fmt: skip
    save("a_data_audit", {"data_hash": data_hash(), "symbols": table, "second_source": compared})
    record("A", "data audit", "fail" if bad else "pass", flagged=bad, data_hash=data_hash())
    for s, r in table.items():
        if s in COUNTRIES and s not in bad:
            continue
        print(s, {k: v for k, v in r.items() if v and k not in {"first", "last", "bars"}})
    print("flagged:", bad)
    for s, r in compared.items():
        print(s, r)


if __name__ == "__main__":
    main()
