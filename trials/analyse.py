"""Turns finished replays into the figures the verdict table asks for."""

from __future__ import annotations

import gzip
import json
import math
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np

from helix.validation.statistics import deflated_sharpe_ratio
from trials.data import MARKETS, TBILL, frame, vendor

RUNS = Path(__file__).resolve().parent / "runs"
YEAR = 252
BLOCK = 63
DRAWS = 4000


def load_all() -> list[dict[str, Any]]:
    return [json.loads(gzip.decompress(p.read_bytes())) for p in sorted(RUNS.glob("*.json.gz"))]


# -- benchmarks, on the days of the US market -----------------------------------------------------


@cache
def calendar() -> list[str]:
    return [d.date().isoformat() for d in frame("SPY")["event_time"].to_list()]


@cache
def closes(symbol: str) -> np.ndarray:
    """Adjusted closes on US trading days; NaN before the symbol existed."""
    f = frame(symbol)
    book = dict(zip((d.date().isoformat() for d in f["event_time"].to_list()),
                    f["close"].to_list(), strict=True))  # fmt: skip
    return np.array([book.get(d, np.nan) for d in calendar()])


@cache
def bills() -> np.ndarray:
    """Daily return of T-bills, from the 13-week yield known the day before."""
    r = vendor(TBILL)
    offset = r["meta"].get("gmtoffset", -18000)
    book = {
        date.fromtimestamp(t + offset + 18000).isoformat(): c
        for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"], strict=True)
        if c is not None
    }
    out, last = [], 0.0
    for d in calendar():
        out.append(max(last, 0.0) / 100 / YEAR)
        last = book.get(d, last)
    return np.array(out)


@cache
def daily(symbol: str) -> np.ndarray:
    c = closes(symbol)
    return np.concatenate([[np.nan], c[1:] / c[:-1] - 1])


def mix(markets: list[str], first: int, last: int) -> np.ndarray:
    """Equal parts of every symbol that exists, put back to equal each month, 1 bp per trade."""
    names = list(dict.fromkeys(s for m in markets for s in MARKETS[m]))
    rets = np.column_stack([daily(s)[first : last + 1] for s in names])
    alive = np.column_stack([np.isfinite(closes(s)[first - 1 : last]) for s in names])
    days, out = calendar()[first : last + 1], []
    w = np.zeros(len(names))
    for t in range(len(days)):
        if t == 0 or days[t][:7] != days[t - 1][:7]:
            want = alive[t] / max(alive[t].sum(), 1)
            cost = np.abs(want - w).sum() * 1e-4
            w = want
        else:
            cost = 0.0
        r = np.nan_to_num(rets[t])
        gain = float(w @ r) - cost
        out.append(gain)
        w = w * (1 + r) / (1 + float(w @ r))
    return np.array(out)


# -- measures -------------------------------------------------------------------------------------


def sharpe(r: np.ndarray, rf: np.ndarray | float = 0.0) -> float:
    x = r - rf
    s = x.std(ddof=1)
    return float(x.mean() / s * math.sqrt(YEAR)) if s > 1e-12 else 0.0


def growth(r: np.ndarray) -> float:
    return float(np.prod(1 + r) ** (YEAR / len(r)) - 1)


def fall(r: np.ndarray) -> float:
    e = np.concatenate([[1.0], np.cumprod(1 + r)])
    return float((e / np.maximum.accumulate(e) - 1).min())


def measures(r: np.ndarray, rf: np.ndarray) -> dict[str, float]:
    x = r - rf
    down = math.sqrt(float(np.mean(np.minimum(x, 0) ** 2)))
    return {
        "growth": growth(r), "fall": fall(r), "sharpe": sharpe(r, rf), "sharpe0": sharpe(r),
        "sortino": float(x.mean() / down * math.sqrt(YEAR)) if down > 1e-12 else 0.0,
        "volatility": float(r.std(ddof=1) * math.sqrt(YEAR)),
    }  # fmt: skip


def returns_of(run: dict[str, Any]) -> tuple[int, np.ndarray]:
    """Where the run starts in the calendar, and its daily returns. Dead spaces stay in cash."""
    first = calendar().index(run["days"][0])
    v = np.array([run["plan"]["capital"], *run["value"]])
    r = v[1:] / v[:-1] - 1
    want = int(round(run["plan"]["years"] * YEAR))
    room = len(calendar()) - first
    if len(r) < min(want, room) - 10:  # shut down early
        r = np.concatenate([r, np.zeros(min(want, room) - len(r))])
    return first, r


def average_space(runs: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray]:
    """Calendar index and mean daily return of all spaces alive that day."""
    total, count = np.zeros(len(calendar())), np.zeros(len(calendar()))
    for run in runs:
        first, r = returns_of(run)
        total[first : first + len(r)] += r
        count[first : first + len(r)] += 1
    days = np.flatnonzero(count)
    return days, total[days] / count[days]


def bootstrap(columns: np.ndarray, fn: Any, *, seed: int = 5) -> dict[str, float]:
    """95% interval of a figure under resampling 63-day blocks of all columns together."""
    n = len(columns)
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, n, size=(DRAWS, math.ceil(n / BLOCK)))
    offsets = np.arange(BLOCK)
    out = np.array([fn(columns[((s[:, None] + offsets) % n).ravel()[:n]]) for s in starts])
    low, high = np.percentile(out, [2.5, 97.5])
    return {"value": float(fn(columns)), "low": float(low), "high": float(high)}


def regimes(days: np.ndarray) -> np.ndarray:
    """0 calm rise, 1 wild rise, 2 calm fall, 3 wild fall, from what was known the day before."""
    c, r = closes("SPY"), np.nan_to_num(daily("SPY"))
    out = np.zeros(len(c), dtype=int)
    vols = np.array([r[max(0, t - 20) : t].std() if t > 20 else np.nan for t in range(len(c))])
    for t in range(201, len(c)):
        up = c[t - 1] > c[t - 200 : t].mean()
        wild = vols[t] > np.nanmedian(vols[: t + 1])
        out[t] = (0 if up else 2) + int(wild)
    return out[days]


def compare(runs: list[dict[str, Any]], *, trials: int, bench: str = "SPY") -> dict[str, Any]:
    days, r = average_space(runs)
    b, rf = np.nan_to_num(daily(bench)[days]), bills()[days]
    both = np.column_stack([r, b, rf])
    kinds = regimes(days)
    names = ["calm rise", "wild rise", "calm fall", "wild fall"]
    per = {
        n: {"days": int((kinds == k).sum()), "space": growth(r[kinds == k]),
            "bench": growth(b[kinds == k])}
        for k, n in enumerate(names) if (kinds == k).sum() > 60
    }  # fmt: skip
    return {
        "runs": len(runs), "days": len(days),
        "space": measures(r, rf), "bench": measures(b, rf),
        "excess_sharpe": bootstrap(both, lambda m: sharpe(m[:, 0], m[:, 2])
                                   - sharpe(m[:, 1], m[:, 2])),
        "excess_sharpe_zero_rate": sharpe(r) - sharpe(b),
        "excess_growth": bootstrap(both, lambda m: growth(m[:, 0]) - growth(m[:, 1])),
        "smaller_fall": bootstrap(both, lambda m: fall(m[:, 0]) - fall(m[:, 1])),
        "deflated_sharpe": deflated_sharpe_ratio(r - b, num_trials=trials).dsr,
        "trials_counted": trials,
        "regimes": per, "regimes_ahead": sum(v["space"] > v["bench"] for v in per.values()),
    }  # fmt: skip


def one_run(run: dict[str, Any]) -> dict[str, Any]:
    first, r = returns_of(run)
    idx = np.arange(first, first + len(r))
    rf, spy = bills()[idx], np.nan_to_num(daily("SPY")[idx])
    even = mix(run["plan"]["markets"], first, first + len(r) - 1)
    months = np.array([calendar()[i][:7] for i in idx])
    ahead = [np.prod(1 + r[months == m]) > np.prod(1 + spy[months == m]) for m in np.unique(months)]
    held = np.array(run["invested"])
    average = float(np.mean(run["value"])) or 1.0
    years = len(run["days"]) / YEAR
    return {
        "start": run["plan"]["start"], "arm": run["plan"]["arm"], "status": run["status"],
        **measures(r, rf), "spy_growth": growth(spy), "spy_fall": fall(spy),
        "mix_growth": growth(even), "mix_fall": fall(even), "cash_growth": growth(rf),
        "months_ahead": float(np.mean(ahead)), "in_cash": float(1 - held.mean()),
        "cost_a_year": run["costs"] / average / years,
        "turnover": run["traded"] / 2 / average / years,
        "funded": len(run["sleeves"]), "rounds": run["rounds"], "refused": run["refused"],
        "books_broken": run["books_broken"], "odds": run["odds"],
        "first_funded": run["first_funded"],
    }  # fmt: skip


def odds_check(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Where did the first year after the first funding land inside the app's own forecast?"""
    rows = []
    for run in runs:
        if not run["odds"] or not run["first_funded"]:
            continue
        at = next(i for i, d in enumerate(run["days"]) if d >= run["first_funded"])
        if at + YEAR >= len(run["value"]) and run["status"] != "dead":
            continue
        end = run["value"][min(at + YEAR, len(run["value"]) - 1)] / run["value"][at]
        o = run["odds"]
        rows.append({"start": run["plan"]["start"], "end": end, "low": o["low"],
                     "middle": o["middle"], "high": o["high"]})  # fmt: skip
    n = len(rows)
    return {
        "years": n, "rows": rows,
        "below_low": sum(x["end"] < x["low"] for x in rows) / n if n else None,
        "below_middle": sum(x["end"] < x["middle"] for x in rows) / n if n else None,
        "above_high": sum(x["end"] > x["high"] for x in rows) / n if n else None,
    }  # fmt: skip
