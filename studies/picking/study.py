"""What should get money next to the core holding? Rules and pass marks are in README.md.

    python studies/picking/study.py check                     look-ahead and accounting, on invented prices
    python studies/picking/study.py <folder> first            core, kinds and ways of choosing, 1928 to 1959
    python studies/picking/study.py <folder> second <kinds> <way>    once, for what the first half chose
    python studies/picking/study.py <raw prices> funds        step two, on funds from 1997 to 2018
"""

from __future__ import annotations

import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import repeat
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

END = 19930101
FILES = ("F-F_Research_Data_Factors_daily_CSV.zip", "12_Industry_Portfolios_daily_CSV.zip")
COST = 0.0005
FIRST, SECOND = (19280101, 19591231), (19600101, 19921231)
TEXTBOOK = {
    "momentum": (252, 21, 4, True), "low_vol": (252, 4, True), "calm_momentum": (252, 4, True),
    "industry_trend": (200,), "graded_trend": ((50, 100, 150, 200, 250),), "trend_vol": (0.15,),
    "dip": (10, True), "month_turn": (1, 3), "breakout": (55, 20), "reversal": (5, 4, True),
}  # fmt: skip


def table(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """The first table of a file. Rows from 1993 on never enter memory as numbers."""
    with zipfile.ZipFile(path) as z:
        text = z.read(z.namelist()[0]).decode("latin-1")
    days, rows = [], []
    for line in text.splitlines():
        cells = [c.strip() for c in line.split(",")]
        if len(cells[0]) == 8 and cells[0].isdigit():
            if int(cells[0]) < END:
                days.append(int(cells[0]))
                rows.append([float(c) for c in cells[1:]])
        elif days:
            break
    out = np.array(rows)
    if (out <= -99).any():
        raise ValueError(f"{path.name} has gaps")
    return np.array(days), out / 100


@dataclass
class Data:
    days: np.ndarray
    r: np.ndarray  # market first, then the industries
    bill: np.ndarray  # what unused money earns while the core is out of the market
    refuge_cost: float = 0.0

    def __post_init__(self) -> None:
        self.p = np.cumprod(1 + self.r, axis=0)
        month = self.days // 100
        self.month_end = np.append(month[1:] != month[:-1], False)
        self.up = above(self.p[:, :1], 200)[:, 0]
        self.core = hold_from(self.up.astype(float)[:, None], self.month_end)[:, 0]


def load(folder: Path) -> Data:
    d1, f = table(folder / FILES[0])
    d2, ind = table(folder / FILES[1])
    if not np.array_equal(d1, d2):
        raise ValueError("The two files have different days")
    return Data(d1, np.column_stack([f[:, 0] + f[:, 3], ind]), f[:, 3])


def funds(folder: Path, names: list[str], start: str) -> Data:
    """Step two: real funds to the end of 2018, with the bond fund as the core's refuge."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "idle_money"))
    import study as old

    spy = old.load(folder, "SPY")
    closes = {s: old.closes(folder, s) for s in names}
    days = [x for x in spy["days"] if x >= start]
    if gaps := {s: sum(x not in c for x in days) for s, c in closes.items() if any(x not in c for x in days)}:
        print("days without a price, carried forward:", gaps)
    p = np.array([[c.get(x, np.nan) for c in closes.values()] for x in days])
    for i in range(1, len(p)):
        p[i] = np.where(np.isnan(p[i]), p[i - 1], p[i])
    r = np.vstack([np.zeros((1, len(names))), p[1:] / p[:-1] - 1])
    at = np.isin(spy["days"], days)
    whole = np.array([int(x.replace("-", "")) for x in days])
    return Data(whole, np.column_stack([spy["stock"][at], r]), spy["bond"][at], 1.0)


# Signals. Row i uses closes up to and including day i.
def rolling(x: np.ndarray, w: int, how: str) -> np.ndarray:
    out = np.full(x.shape, np.nan)
    if len(x) >= w:
        out[w - 1 :] = getattr(sliding_window_view(x, w, axis=0), how)(axis=-1)
    return out


def above(p: np.ndarray, w: int) -> np.ndarray:
    return np.nan_to_num(p - rolling(p, w, "mean"), nan=-1.0) > 0


def change(p: np.ndarray, w: int, skip: int = 0) -> np.ndarray:
    out = np.full(p.shape, np.nan)
    out[w:] = p[w - skip : len(p) - skip] / p[: len(p) - w] - 1
    return out


def hold_from(x: np.ndarray, when: np.ndarray) -> np.ndarray:
    """Keep the value of the latest review day."""
    last = np.maximum.accumulate(np.where(when, np.arange(len(x)), -1))
    return np.where((last >= 0)[:, None], x[np.maximum(last, 0)], 0.0)


def top(score: np.ndarray, k: int) -> np.ndarray:
    ok = np.isfinite(score).all(axis=1)
    rank = (-np.where(ok[:, None], score, 0.0)).argsort(axis=1, kind="stable").argsort(axis=1)
    return np.where(ok[:, None] & (rank < k), 1.0 / k, 0.0)


def ranks(x: np.ndarray) -> np.ndarray:
    out = x.argsort(axis=1, kind="stable").argsort(axis=1).astype(float)
    out[~np.isfinite(x).all(axis=1)] = np.nan
    return out


def rsi2(p: np.ndarray) -> np.ndarray:
    move = np.diff(p, axis=0, prepend=p[:1])
    gain, loss = np.zeros(p.shape[1]), np.zeros(p.shape[1])
    out = np.zeros(p.shape)
    for i, m in enumerate(move):
        gain, loss = (gain + np.maximum(m, 0)) / 2, (loss + np.maximum(-m, 0)) / 2
        out[i] = 100 * gain / np.maximum(gain + loss, 1e-15)
    return out


def in_out(enter: np.ndarray, leave: np.ndarray, longest: int = 10**9) -> np.ndarray:
    out, on, age = np.zeros(enter.shape), np.zeros(enter.shape[1], bool), np.zeros(enter.shape[1])
    for i in range(len(enter)):
        age = np.where(on, age + 1, 0)
        on = np.where(on, ~(leave[i] | (age >= longest)), enter[i])
        out[i] = on
    return out


def wish(d: Data, kind: str, a: tuple) -> tuple[np.ndarray, np.ndarray, bool]:
    """Target share of each asset, the days it is reviewed, and whether unused money goes to T-bills by design."""
    n, p, ind = len(d.days), d.p, d.p[:, 1:]
    out, daily = np.zeros(d.r.shape), np.ones(n, bool)
    gate = np.ones(n, bool)
    if kind in ("momentum", "low_vol", "calm_momentum", "reversal"):
        *a, gated = a
        gate = d.up if gated else gate
    vol = lambda w: rolling(d.r[:, 1:], w, "std")  # noqa: E731
    if kind == "momentum":
        out[:, 1:] = top(change(ind, a[0], a[1]), a[2]) * gate[:, None]
        return hold_from(out, d.month_end), d.month_end, False
    if kind == "low_vol":
        out[:, 1:] = top(-vol(a[0]), a[1]) * gate[:, None]
        return hold_from(out, d.month_end), d.month_end, False
    if kind == "calm_momentum":
        out[:, 1:] = top(ranks(change(ind, a[0], 21)) + ranks(-vol(a[0])), a[1]) * gate[:, None]
        return hold_from(out, d.month_end), d.month_end, False
    if kind == "reversal":
        week = np.arange(n) % 5 == 4
        out[:, 1:] = top(-change(ind, a[0]), a[1]) * gate[:, None]
        return hold_from(out, week), week, False
    if kind == "industry_trend":
        out[:, 1:] = above(ind, a[0]) / ind.shape[1]
        return hold_from(out, d.month_end), d.month_end, False
    if kind == "graded_trend":
        out[:, 0] = np.mean([above(p[:, :1], w)[:, 0] for w in a[0]], axis=0)
        return hold_from(out, d.month_end), d.month_end, True
    if kind == "trend_vol":
        calm = a[0] / (rolling(d.r[:, :1], 60, "std")[:, 0] * 252**0.5)
        out[:, 0] = d.up * np.nan_to_num(np.minimum(1.0, calm))
        return hold_from(out, d.month_end), d.month_end, True
    if kind == "dip":
        cols = slice(0, 1) if a[1] else slice(1, None)
        x = p[:, cols]
        on = in_out(above(x, 200) & (rsi2(x) < a[0]), above(x, 5), 10)
        out[:, cols] = on / np.maximum(on.sum(axis=1, keepdims=True), 1 if a[1] else 3)
        return out, np.zeros(n, bool), False
    if kind == "breakout":
        high, low = rolling(ind, a[0], "max"), rolling(ind, a[1], "min")
        before = lambda x: np.vstack([np.full((1, ind.shape[1]), np.nan), x[:-1]])  # noqa: E731
        out[:, 1:] = in_out(ind > before(high), ind < before(low)) / ind.shape[1]
        return out, np.zeros(n, bool), False
    if kind == "month_turn":
        # Orders go out a day early, so today's wish is about the day after tomorrow's open position.
        out[:, 0] = turn(d.days, a[0], a[1])
        return out, np.zeros(n, bool), False
    raise ValueError(kind)


def turn(days: np.ndarray, before: int, after: int) -> np.ndarray:
    """1 when the position that an order from day i leads to, first earning on day i+2, falls in the window.

    Works from the calendar alone: weekdays after day i, not later rows of the data.
    """
    out = np.zeros(len(days))
    for i, x in enumerate(days):
        t = date(int(x) // 10000, int(x) // 100 % 100, int(x) % 100)
        left = 2
        while left:
            t += timedelta(1)
            left -= t.weekday() < 5
        first = t.replace(day=1)
        done = sum((first + timedelta(k)).weekday() < 5 for k in range(t.day))
        nxt = (first + timedelta(32)).replace(day=1)
        still = sum((t + timedelta(k)).weekday() < 5 for k in range((nxt - t).days))
        out[i] = done <= after or still <= before
    return out


def trade(d: Data, target: np.ndarray, review: np.ndarray, cost: float = COST) -> np.ndarray:
    """Daily returns. Shares drift between reviews; an order from day i-1 fills at the close of day i."""
    changed = np.append(True, np.abs(np.diff(target, axis=0)).sum(axis=1) > 1e-9) | review
    held, out = np.zeros(d.r.shape[1]), np.zeros(len(d.days))
    for i in range(len(d.days)):
        gain = held @ d.r[i] + (1 - held.sum()) * d.bill[i]
        held = held * (1 + d.r[i]) / (1 + gain)
        if i and changed[i - 1]:
            gain -= cost * np.abs(target[i - 1] - held).sum()
            gain -= cost * d.refuge_cost * abs(target[i - 1].sum() - held.sum())
            held = target[i - 1]
        out[i] = gain
    return out


def core(d: Data, cost: float = COST) -> np.ndarray:
    only = np.zeros(d.r.shape)
    only[:, 0] = d.core
    return trade(d, only, np.zeros(len(d.days), bool), cost)


def space(d: Data, kind: str, a: tuple, cost: float = COST) -> np.ndarray:
    target, review, bills = wish(d, kind, a)
    target = target.copy()
    if not bills:
        target[:, 0] += np.maximum(1 - target.sum(axis=1), 0) * d.core
    return trade(d, target, review, cost)


def ideas() -> list[tuple[str, tuple]]:
    out: list[tuple[str, tuple]] = []
    gates = (True, False)
    out += [("momentum", (w, s, k, g)) for w in (63, 126, 252) for s in (0, 21) for k in (2, 4, 6) for g in gates]
    out += [("low_vol", (w, k, g)) for w in (63, 126, 252) for k in (2, 4, 6) for g in gates]
    out += [("calm_momentum", (w, k, g)) for w in (126, 252) for k in (2, 4, 6) for g in gates]
    out += [("industry_trend", (w,)) for w in (50, 100, 150, 200, 250)]
    out += [("graded_trend", (w,)) for w in ((50, 100, 150, 200, 250), (20, 60, 120), (100, 200, 300))]
    out += [("trend_vol", (v,)) for v in (0.10, 0.15, 0.20)]
    out += [("dip", (x, m)) for x in (5, 10, 20) for m in (True, False)]
    out += [("month_turn", w) for w in ((1, 3), (2, 3), (4, 3))]
    out += [("breakout", w) for w in ((20, 10), (55, 20), (100, 50))]
    out += [("reversal", (w, k, g)) for w in (5, 10, 21) for k in (2, 4) for g in gates]
    return out


# Reading
def per_year(days: np.ndarray) -> float:
    return len(days) / len(np.unique(days // 10000))


def growth(r: np.ndarray, y: float) -> float:
    return float(np.exp(np.log1p(r).mean() * y) - 1)


def fall(r: np.ndarray) -> float:
    v = np.append(1.0, np.cumprod(1 + r))
    return float(-(v / np.maximum.accumulate(v) - 1).min())


def sharpe(x: np.ndarray, y: float) -> float:
    return float(x.mean() / x.std(ddof=1) * y**0.5)


def t_of(x: np.ndarray) -> float:
    s = x.std(ddof=1) if len(x) > 1 else 0.0
    return float(x.mean() / s * len(x) ** 0.5) if s > 1e-12 else 0.0


def blocks(n: int, draws: int, block: int = 63) -> np.ndarray:
    rng = np.random.default_rng(7)
    start = rng.integers(0, n, (draws, n // block + 1))
    return ((start[:, :, None] + np.arange(block)) % n).reshape(draws, -1)[:, :n]


def between(d: Data, span: tuple[int, int]) -> np.ndarray:
    return (d.days >= span[0]) & (d.days <= span[1])


def judge_core(d: Data) -> None:
    for name, span in (("first", FIRST), ("second", SECOND), ("both", (FIRST[0], SECOND[1]))):
        on = between(d, span)
        y, bill = per_year(d.days[on]), d.bill[on]
        c, twice, m = core(d)[on], core(d, 2 * COST)[on], d.r[on, 0]
        for label, r in (("core", c), ("core, double costs", twice), ("market", m)):
            print(f"{name:7s}{label:20s} growth {growth(r, y):6.2%}  worst fall {fall(r):5.1%}  Sharpe {sharpe(r - bill, y):.2f}")
        if name != "both":
            continue
        g, s, f = [], [], []
        for idx in blocks(len(c), 2000):
            g.append(growth(c[idx], y) - growth(m[idx], y))
            s.append(sharpe(c[idx] - bill[idx], y) - sharpe(m[idx] - bill[idx], y))
            f.append(fall(m[idx]) - fall(c[idx]))
        for label, v in (("growth", g), ("Sharpe", s), ("smaller fall", f)):
            print(f"  95% range, {label}: {np.percentile(v, 2.5):+.3f} to {np.percentile(v, 97.5):+.3f}")


def judge_kinds(d: Data, span: tuple[int, int], names: list[str], level: float) -> None:
    on = between(d, span)
    y = per_year(d.days[on])
    base, base2 = core(d)[on], core(d, 2 * COST)[on]
    draw = blocks(int(on.sum()), 4000)
    for k in names:
        r = space(d, k, TEXTBOOK[k])[on]
        e, e2 = r - base, space(d, k, TEXTBOOK[k], 2 * COST)[on] - base2
        lo, hi = np.percentile([e[i].mean() * y for i in draw], [50 - level / 2, 50 + level / 2])
        print(
            f"{k:15s} t {t_of(e):+.2f}  edge {e.mean() * y:+.2%} a year ({level:g}% {lo:+.2%} to {hi:+.2%})  double costs {e2.mean() * y:+.2%}"
            f"  growth {growth(r, y):.2%}  worst fall {fall(r):.1%}"
        )


def ways(edge: np.ndarray, kinds: np.ndarray, days: np.ndarray, first_pick: int, last_pick: int) -> dict[str, np.ndarray]:
    """Result of each following year for each way of choosing. `edge` is ideas by days."""
    names = ["bar", "best", "high_bar", "recent", "steady", "kind", "all"]
    out: dict[str, list[float]] = {k: [] for k in names}
    picked: dict[str, list[int]] = {k: [] for k in names}
    year = days // 10000
    start = int(np.argmax(days >= FIRST[0]))
    for now in range(first_pick, last_pick + 1):
        past = edge[:, start:][:, year[start:] <= now]
        t = np.array([t_of(x) for x in past])
        ten = np.array([t_of(x) for x in edge[:, (year > now - 10) & (year <= now)]])
        five = edge[:, (year > now - 5) & (year <= now)].mean(axis=1)
        half = past.shape[1] // 2
        firm = (past[:, :half].mean(axis=1) > 0) & (past[:, half:].mean(axis=1) > 0) & (five > 0)
        by_kind = {k: t_of(past[kinds == k].mean(axis=0)) for k in np.unique(kinds)}
        pick = {
            "bar": t >= 2,
            "best": (t >= 2) & (np.arange(len(t)) == t.argmax()),
            "high_bar": t >= 3,
            "recent": ten >= 2,
            "steady": (t >= 2) & firm,
            "kind": np.array([by_kind[k] >= 2 for k in kinds]),
            "all": np.ones(len(t), bool),
        }
        later = edge[:, year == now + 1].sum(axis=1)
        for k, on in pick.items():
            out[k].append(float(later[on].mean()) if on.any() else 0.0)
            picked[k].append(int(on.sum()))
    for k in names:
        x = np.array(out[k])
        rng = np.random.default_rng(3)
        lo, hi = np.percentile(rng.choice(x, (10000, len(x))).mean(axis=1), [2.5, 97.5])
        print(
            f"{k:9s} average year {x.mean():+.2%} (95% {lo:+.2%} to {hi:+.2%})  t {t_of(x):+.2f}  years with a pick "
            f"{np.count_nonzero(picked[k])}/{len(x)}  ideas picked {np.mean(picked[k]):.1f}  years above 0 {np.mean(x > 0):.0%}"
        )
    return {k: np.array(v) for k, v in out.items()}


def edges(d: Data) -> tuple[np.ndarray, np.ndarray]:
    base, all_ideas = core(d), ideas()
    with ProcessPoolExecutor(4) as pool:
        runs = list(pool.map(space, repeat(d), *zip(*all_ideas, strict=True), chunksize=4))
    return np.array(runs) - base, np.array([k for k, _ in all_ideas])


def invented(n: int = 3000, seed: int = 5) -> Data:
    rng = np.random.default_rng(seed)
    day, days = date(1928, 1, 2), []
    while len(days) < n:
        if day.weekday() < 5:
            days.append(int(f"{day:%Y%m%d}"))
        day += timedelta(1)
    m = rng.normal(0.0004, 0.01, n)
    return Data(np.array(days), np.column_stack([m, m[:, None] * 0.8 + rng.normal(0, 0.008, (n, 12))]), np.full(n, 0.0001))


def check() -> None:
    d = invented()
    cut = 2000
    r = d.r.copy()
    r[cut:] = np.random.default_rng(9).normal(0, 0.05, r[cut:].shape)
    bent = Data(d.days, r, d.bill)
    for kind, a in ideas():
        x, y = wish(d, kind, a)[0], wish(bent, kind, a)[0]
        assert np.array_equal(x[:cut], y[:cut]), f"{kind} {a} sees the future"
        assert x.min() >= 0 and x.sum(axis=1).max() <= 1 + 1e-9, f"{kind} {a} borrows"
        assert np.array_equal(space(d, kind, a)[:cut], space(bent, kind, a)[:cut]), kind
    full = np.zeros(d.r.shape)
    full[:, 0] = 1.0
    out = trade(d, full, np.zeros(len(d.days), bool))
    assert np.allclose(out[2:], d.r[2:, 0]) and np.isclose(out[1], d.bill[1] - COST)
    _, kinds = edges(d)
    print("no look-ahead, no borrowing, holding equals the index:", len(kinds), "ideas")


def main() -> None:
    if sys.argv[1] == "check":
        check()
        return
    if sys.argv[2] == "funds":
        sectors = "XLB XLE XLF XLI XLK XLP XLU XLV XLY".split()
        countries = "EWA EWC EWD EWG EWH EWI EWJ EWK EWL EWM EWN EWO EWP EWQ EWS EWU EWW".split()
        for name, group, start in (("sectors", sectors, "1998-12-22"), ("countries", countries, "1996-04-01")):
            d = funds(Path(sys.argv[1]), group, start)
            span = (int(d.days[252]), 20181231)
            on, y = between(d, span), per_year(d.days[between(d, span)])
            base, spy = core(d)[on], d.r[on, 0]
            print(f"{name}, {span[0]} on. Core {growth(base, y):.2%}, worst fall {fall(base):.1%}. SPY {growth(spy, y):.2%}, {fall(spy):.1%}")
            judge_kinds(d, span, ["breakout", "momentum"], 95)
        return
    d = load(Path(sys.argv[1]))
    print("days", d.days[0], "to", d.days[-1], len(d.days))
    if sys.argv[2] == "first":
        early = Data(*(x[d.days <= FIRST[1]] for x in (d.days, d.r, d.bill)))
        judge_core(d)
        judge_kinds(early, FIRST, list(TEXTBOOK), 95)
        ways(*edges(early), early.days, 1937, 1958)
    else:
        kinds = [k for k in sys.argv[3].split(",") if k != "none"]
        judge_kinds(d, SECOND, kinds, 95 if len(kinds) < 2 else 97.5)
        print("chosen way:", sys.argv[4], "(the others are shown for the record)")
        ways(*edges(d), d.days, 1959, 1991)


if __name__ == "__main__":
    main()
