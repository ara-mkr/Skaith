"""Runs the fixed rules found in open-source bots. See README.md, written before this was run.

  core/.venv/bin/python studies/open_bots/study.py check DATA
  core/.venv/bin/python studies/open_bots/study.py run DATA      (DATA holds Skaith's `history` files)

The rules are restated from jesse-ai/example-strategies (MIT), je-suis-tm/quant-trading (Apache-2.0)
and hummingbot/hummingbot (Apache-2.0). No code was copied.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import polars as pl

FUNDS = ["SPY", "QQQ", "IWM", "EFA", "EEM", "TLT", "GLD", "DBC", "VNQ"]
GROUPS = {
    "funds": (FUNDS, datetime(2007, 1, 1, tzinfo=UTC), datetime(2019, 1, 1, tzinfo=UTC), 5e-4, 252),
    "coins": (["BTC_USD", "ETH_USD"], datetime(2015, 1, 1, tzinfo=UTC),
              datetime(2022, 1, 1, tzinfo=UTC), 1e-3, 365),
}  # fmt: skip
NEEDED_T = 2.9
A = np.ndarray


@dataclass
class Bars:
    day: list[datetime]
    o: A
    h: A
    low: A
    c: A


def load(folder: Path, symbol: str, until: datetime) -> Bars:
    f = pl.read_parquet(folder / f"{symbol}.parquet").filter(pl.col("event_time") < until)
    return Bars(
        f["event_time"].to_list(), *(f[k].to_numpy() for k in ("open", "high", "low", "close"))
    )


# Indicators. Each value uses its own bar and earlier ones only; nan until there is enough history.
def roll(x: A, n: int, how: Callable[..., A]) -> A:
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1 :] = how(np.lib.stride_tricks.sliding_window_view(x, n), axis=1)
    return out


def sma(x: A, n: int) -> A:
    return roll(x, n, np.mean)


def smooth(x: A, k: float, warm: int) -> A:
    out, last = np.full(len(x), np.nan), np.nan
    for i, v in enumerate(x):
        if np.isnan(v):
            continue
        last = v if np.isnan(last) else last + k * (v - last)
        out[i] = last
    first = int(np.argmax(~np.isnan(x))) if (~np.isnan(x)).any() else 0
    out[: first + warm - 1] = np.nan
    return out


def ema(x: A, n: int) -> A:
    return smooth(x, 2 / (n + 1), n)


def rsi(c: A, n: int) -> A:
    d = np.diff(c, prepend=np.nan)
    up, down = (
        smooth(np.where(np.isnan(d), np.nan, np.maximum(d, 0)), 1 / n, n),
        smooth(np.where(np.isnan(d), np.nan, np.maximum(-d, 0)), 1 / n, n),
    )
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(down == 0, 100.0, 100 - 100 / (1 + up / down))


def atr(b: Bars, n: int) -> A:
    prev = np.roll(b.c, 1)
    prev[0] = b.c[0]
    return smooth(np.maximum(b.h, prev) - np.minimum(b.low, prev), 1 / n, n)


def macd(c: A, fast: int, slow: int, signal: int) -> tuple[A, A]:
    line = ema(c, fast) - ema(c, slow)
    return line, ema(line, signal)


def bands(x: A, n: int, width: float) -> tuple[A, A, A]:
    mid, dev = sma(x, n), roll(x, n, np.std)
    return mid - width * dev, mid, mid + width * dev


def before(x: A, by: int = 1) -> A:
    return np.concatenate([np.full(by, np.nan), x[:-by]])


def cloud(b: Bars, fast: int, base: int, slow: int, ahead: int) -> tuple[A, A]:
    def middle(n: int) -> A:
        return (roll(b.h, n, np.max) + roll(b.low, n, np.min)) / 2

    return before((middle(fast) + middle(base)) / 2, ahead), before(middle(slow), ahead)


def hold(enter: A, leave: A) -> A:
    """In from `enter` until `leave`. Leaving wins when both say so."""
    out, inside = np.zeros(len(enter)), False
    for i in range(len(enter)):
        inside = not leave[i] if inside else bool(enter[i] and not leave[i])
        out[i] = inside
    return out


def under(x: A, level: float) -> A:
    return (x < level) & (before(x) >= level)


def over(x: A, level: float) -> A:
    return (x > level) & (before(x) <= level)


# The rules: the share of the market's money that is invested, decided at each close.
def jesse_macd_ema(b: Bars) -> A:
    line, sig = macd(b.c, 12, 26, 9)
    trend = ema(b.c, 100)
    return hold((b.c > trend) & (line > sig), (line < sig) & (b.c < trend))


def jesse_rsi2(b: Bars) -> A:
    return hold((b.c > sma(b.c, 200)) & (rsi(b.c, 2) <= 10), b.c > sma(b.c, 5))


def jesse_turtle(b: Bars) -> A:
    enter = b.h >= roll(b.h, 20, np.max)
    leave, gap = b.low <= roll(b.low, 10, np.min), 2 * atr(b, 20)
    out, stop = np.zeros(len(b.c)), np.nan
    for i in range(1, len(b.c)):
        if out[i - 1]:
            out[i] = not (leave[i] or b.low[i] <= stop)
        elif enter[i] and not leave[i] and not np.isnan(gap[i]):
            out[i], stop = 1, b.c[i] - gap[i]
    return out


def jesse_donchian(b: Bars) -> A:
    top, floor = before(roll(b.h, 20, np.max)), before(roll(b.low, 20, np.min))
    return hold((b.c > top) & (b.c > sma(b.c, 200)), b.c < floor)


def jesse_golden_cross(b: Bars) -> A:
    return (sma(b.c, 50) > sma(b.c, 200)).astype(float)


def jesse_kdj(b: Bars) -> A:
    top, floor = roll(b.h, 9, np.max), roll(b.low, 9, np.min)
    with np.errstate(divide="ignore", invalid="ignore"):
        raw = np.where(top > floor, 100 * (b.c - floor) / (top - floor), 50.0)
    k = sma(np.where(np.isnan(top), np.nan, raw), 3)
    d = sma(k, 3)
    j = 3 * k - 2 * d
    out, paid = np.zeros(len(b.c)), np.nan
    for i in range(1, len(b.c)):
        if out[i - 1]:
            out[i] = not (j[i] < d[i] or (b.c[i] > paid and j[i] < j[i - 1]))
        elif j[i] > d[i]:
            out[i], paid = 1, b.c[i]
    return out


def jesse_rsi_trend(b: Bars) -> A:
    r = rsi(b.c, 5)
    enter, leave = over(r, 35), under(r, 75) | under(r, 10)
    out, paid = np.zeros(len(b.c)), np.nan
    for i in range(1, len(b.c)):
        if out[i - 1]:
            out[i] = not (leave[i] or b.low[i] <= 0.95 * paid or b.h[i] >= 1.1 * paid)
        elif enter[i]:
            out[i], paid = 1, b.c[i]
    return out


def jesse_bollinger(b: Bars) -> A:
    _, mid, top = bands((b.h + b.low) / 2, 20, 2)
    one, two = cloud(b, 9, 26, 52, 26)
    return hold((b.c > top) & (b.c > one) & (b.c > two), b.c < mid)


def jesse_ifr2(b: Bars) -> A:
    one, two = cloud(b, 20, 30, 120, 60)
    enter = (rsi(b.c, 2) < 10) & (b.c > one) & (b.c > two)
    return hold(enter, (b.c > before(b.h)) & (b.c > before(b.h, 2)))


def qt_macd(b: Bars) -> A:
    return (sma(b.c, 12) >= sma(b.c, 26)).astype(float)


def qt_awesome(b: Bars) -> A:
    mid = (b.h + b.low) / 2
    return (sma(mid, 5) > sma(mid, 34)).astype(float)


def qt_psar(b: Bars) -> A:
    n, out = len(b.c), np.zeros(len(b.c))
    rising = b.c[1] > b.c[0]
    sar, best, step = (b.low[0], b.h[1], 0.02) if rising else (b.h[0], b.low[1], 0.02)
    for i in range(2, n):
        sar += step * (best - sar)
        if rising:
            sar = min(sar, b.low[i - 1], b.low[i - 2])
            if b.low[i] < sar:
                rising, sar, best, step = False, best, b.low[i], 0.02
            elif b.h[i] > best:
                best, step = b.h[i], min(0.2, step + 0.02)
        else:
            sar = max(sar, b.h[i - 1], b.h[i - 2])
            if b.h[i] > sar:
                rising, sar, best, step = True, best, b.h[i], 0.02
            elif b.low[i] < best:
                best, step = b.low[i], min(0.2, step + 0.02)
        out[i] = sar < b.c[i]
    return out


def qt_rsi(b: Bars) -> A:
    return (rsi(b.c, 14) < 30).astype(float)


def qt_heikin(b: Bars) -> A:
    close = (b.o + b.h + b.low + b.c) / 4
    open_ = np.empty_like(close)
    open_[0] = b.o[0]
    for i in range(1, len(close)):
        open_[i] = (open_[i - 1] + close[i - 1]) / 2
    top, floor = (
        np.maximum(b.h, np.maximum(open_, close)),
        np.minimum(b.low, np.minimum(open_, close)),
    )
    body, red = np.abs(open_ - close), open_ > close
    out, units = np.zeros(len(close)), 0
    for i in range(1, len(close)):
        if red[i] and open_[i] == top[i] and body[i] > body[i - 1] and red[i - 1]:
            units = min(3, units + 1)
        elif not red[i] and open_[i] == floor[i] and not red[i - 1]:
            units = 0
        out[i] = units / 3
    return out


def hb_bollinger(b: Bars) -> A:
    floor, _, top = bands(b.c, 100, 2)
    return hold(b.c < floor, b.c > top)


def hb_macd_bb(b: Bars) -> A:
    floor, _, top = bands(b.c, 100, 2)
    line, sig = macd(b.c, 21, 42, 9)
    return hold((b.c < floor) & (line > sig) & (line < 0), (b.c > top) & (line < sig) & (line > 0))


def hb_supertrend(b: Bars) -> A:
    mid, gap = (b.h + b.low) / 2, 4 * atr(b, 20)
    top, floor = mid + gap, mid - gap
    up = np.ones(len(b.c), bool)
    for i in range(1, len(b.c)):
        if np.isnan(gap[i - 1]):
            continue
        if b.c[i] > top[i - 1]:
            up[i] = True
        elif b.c[i] < floor[i - 1]:
            up[i] = False
        else:
            up[i] = up[i - 1]
            if up[i]:
                floor[i] = max(floor[i], floor[i - 1])
            else:
                top[i] = min(top[i], top[i - 1])
    line = np.where(up, floor, top)
    return hold(up & (np.abs(b.c - line) / b.c < 0.01), ~up)


RULES: dict[str, Callable[[Bars], A]] = {
    f.__name__: f
    for f in (jesse_macd_ema, jesse_rsi2, jesse_turtle, jesse_donchian, jesse_golden_cross, jesse_kdj,
              jesse_rsi_trend, jesse_bollinger, jesse_ifr2, qt_macd, qt_awesome, qt_psar, qt_rsi,
              qt_heikin, hb_bollinger, hb_macd_bb, hb_supertrend)
}  # fmt: skip


def earn(b: Bars, want: A, cost: float) -> tuple[A, A, A]:
    """Daily return, the market's own, and the share held. Decided at a close, traded at the next."""
    move = np.diff(b.c, prepend=b.c[0]) / np.concatenate([[b.c[0]], b.c[:-1]])
    held = np.concatenate([[0, 0], want[:-2]])
    traded = np.abs(np.diff(np.concatenate([[0], want[:-1]]), prepend=0))
    return held * move - cost * traded, move, held


def tstat(x: A, lags: int = 21) -> float:
    """Of the mean, allowing for days that resemble their neighbours (Newey and West)."""
    d = x - x.mean()
    var = d @ d
    for k in range(1, lags + 1):
        var += 2 * (1 - k / (lags + 1)) * (d[k:] @ d[:-k])
    return float(x.mean() * len(x) / np.sqrt(var)) if var > 0 else 0.0


def growth(x: A, year: int) -> float:
    return float(np.prod(1 + x) ** (year / len(x)) - 1)


def judge(
    markets: dict[str, Bars], rule: Callable[[Bars], A], start: datetime, cost: float, year: int
) -> dict[str, float]:
    days = sorted({d for b in markets.values() for d in b.day if d >= start})
    at = {d: i for i, d in enumerate(days)}
    mine, twice, market, timing, timing2 = (
        np.full((len(markets), len(days)), np.nan) for _ in range(5)
    )
    shares = []
    for m, b in enumerate(markets.values()):
        want = rule(b)
        keep = [i for i, d in enumerate(b.day) if d >= start and i >= 250]
        to = [at[b.day[i]] for i in keep]
        r, move, held = earn(b, want, cost)
        r2, _, _ = earn(b, want, 2 * cost)
        share = held[keep].mean()
        shares.append(share)
        mine[m, to], twice[m, to], market[m, to] = r[keep], r2[keep], move[keep]
        timing[m, to], timing2[m, to] = (r - share * move)[keep], (r2 - share * move)[keep]
    live = ~np.isnan(market).all(axis=0)
    mine, twice, market, timing, timing2 = (
        np.nanmean(x[:, live], axis=0) for x in (mine, twice, market, timing, timing2)
    )
    half = len(mine) // 2
    worst = lambda x: float(
        (np.cumprod(1 + x) / np.maximum.accumulate(np.cumprod(1 + x)) - 1).min()
    )  # noqa: E731
    out = {
        "growth": growth(mine, year), "holding": growth(market, year), "share": float(np.mean(shares)),
        "fall": worst(mine), "holding_fall": worst(market),
        "edge": float(timing.mean() * year), "t": tstat(timing),
        "edge_first": float(timing[:half].mean() * year), "edge_second": float(timing[half:].mean() * year),
        "edge_double_costs": float(timing2.mean() * year),
    }  # fmt: skip
    out["beats_holding"] = out["growth"] > out["holding"]
    out["has_edge"] = out["t"] >= NEEDED_T
    out["works"] = bool(
        out["beats_holding"]
        and out["has_edge"]
        and min(out["edge_first"], out["edge_second"], out["edge_double_costs"]) > 0
    )
    return out


def check(folder: Path) -> None:
    b = load(folder, "SPY", GROUPS["funds"][2])
    assert max(b.day) < GROUPS["funds"][2]
    cut = 2500
    bent = Bars(
        b.day,
        *(
            np.concatenate([x[:cut], x[cut:] * np.linspace(1, 3, len(x) - cut)])
            for x in (b.o, b.h, b.low, b.c)
        ),
    )
    for name, rule in RULES.items():
        a, c = rule(b), rule(bent)
        assert np.array_equal(a[:cut], c[:cut]), f"{name} looks ahead"
        assert a.min() >= 0 and a.max() <= 1 and 0 < a.mean() < 1, name
    future = np.append(np.diff(b.c)[1:] > 0, [False, False]).astype(float)
    spy = {"SPY": b}
    start = GROUPS["funds"][1]
    assert judge(spy, lambda _: future, start, 5e-4, 252)["works"], "knowing the future must work"
    always = judge(spy, lambda x: np.ones(len(x.c)), start, 0.0, 252)
    assert abs(always["edge"]) < 1e-9 and abs(always["growth"] - always["holding"]) < 1e-9
    luck = np.random.default_rng(1)
    passed = sum(
        judge(spy, lambda x: (luck.random(len(x.c)) < 0.5).astype(float), start, 5e-4, 252)["works"]
        for _ in range(50)
    )
    assert passed == 0, passed
    print(
        "ok: no rule looks ahead, the future works, holding is holding, and 50 coin tosses do not pass"
    )


def run(folder: Path) -> None:
    out: dict[str, dict[str, dict[str, float]]] = {}
    for group, (symbols, start, until, cost, year) in GROUPS.items():
        markets = {s: load(folder, s, until) for s in symbols}
        out[group] = {n: judge(markets, r, start, cost, year) for n, r in RULES.items()}
        some = next(iter(out[group].values()))
        print(
            f"\n{group}: holding grew {some['holding']:.1%} a year, worst fall {some['holding_fall']:.0%}"
        )
        print(
            f"{'rule':20}{'growth':>8}{'fall':>7}{'in':>6}{'edge':>7}{'t':>6}{'1st':>7}{'2nd':>7}{'2xcost':>8}  works"
        )
        for n, r in sorted(out[group].items(), key=lambda kv: -kv[1]["t"]):
            print(
                f"{n:20}{r['growth']:>8.1%}{r['fall']:>7.0%}{r['share']:>6.0%}{r['edge']:>7.1%}{r['t']:>6.1f}{r['edge_first']:>7.1%}{r['edge_second']:>7.1%}{r['edge_double_costs']:>8.1%}  {r['works']}"
            )
    (Path(__file__).parent / "results.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    {"check": check, "run": run}[sys.argv[1]](Path(sys.argv[2]))
