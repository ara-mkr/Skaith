"""Can the core rule lag less in a long rise? Rules and pass marks are in README.md.

    python studies/core_rule/study.py check
    python studies/core_rule/study.py <data> practice          choose, on US prices from 1928 to 1992
    python studies/core_rule/study.py <data> fresh <rule>      once, on 21 countries from 1976 to 1995

<data> holds `french/`, `countries/` and `fred/`, with the files as published.
"""

from __future__ import annotations

import sys
import zipfile
from datetime import date
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "picking"))
import study as old  # noqa: E402

COST = 0.0005
RULES = ["now", "half", "band", "confirm", "both", "quick", "hold"]


def stocks(rule: str, p: np.ndarray, bill: np.ndarray, review: np.ndarray, slow: int, fast: int, year: int) -> np.ndarray:
    """Share in stocks wanted at each close, from prices up to that close. `p` is an index with dividends."""
    if rule == "hold":
        return np.ones(len(p))
    x = p[:, None]
    mean = old.rolling(x, slow, "mean")[:, 0]
    known = np.isfinite(mean)
    up = known & (p > np.nan_to_num(mean, nan=np.inf))
    if rule == "now":
        want = up.astype(float)
    elif rule == "half":
        want = 0.5 + 0.5 * up
    elif rule == "both":
        cash = np.cumprod(1 + bill)
        weak = np.nan_to_num(old.change(x, year)[:, 0] - old.change(cash[:, None], year)[:, 0], nan=-1.0) < 0
        want = (known & (up | ~weak)).astype(float)
    elif rule == "quick":
        want = (up | (known & old.above(x, fast)[:, 0])).astype(float)
    elif rule in ("band", "confirm"):
        want, on, before = np.zeros(len(p)), False, False
        for i in np.flatnonzero(review):
            if up[i]:
                on = True
            elif not known[i] or (p[i] < 0.95 * mean[i] if rule == "band" else not before):
                on = False
            before = bool(up[i])
            want[i] = on
    else:
        raise ValueError(rule)
    return old.hold_from(want[:, None], review)[:, 0]


def bond(yields: np.ndarray, years: np.ndarray) -> np.ndarray:
    """Returns of a 10-year par bond, bought new each period. `years` is the time since the row before."""
    out = np.zeros(len(yields))
    for i in range(1, len(yields)):
        c, y = yields[i - 1], yields[i]
        k = np.arange(1, 21)
        price = (c / 2 / (1 + y / 2) ** k).sum() + 1 / (1 + y / 2) ** 20
        out[i] = price - 1 + c * years[i]
    return out


def daily(d: old.Data, rule: str, cost: float = COST) -> np.ndarray:
    """`d.bill` is what the refuge earns; the T-bill rate is in `d.cash`."""
    want = stocks(rule, d.p[:, 0], d.cash, d.month_end, 200, 50, 252)
    return old.trade(d, want[:, None], np.zeros(len(d.days), bool), cost)


def yields(folder: Path) -> dict[int, float]:
    """Daily 10-year yields. Nothing from 2019 on is kept."""
    out = {}
    for line in (folder / "fred" / "DGS10.csv").read_text().splitlines()[1:]:
        day, value = line.split(",")
        if day < "2019" and value not in ("", "."):
            out[int(day.replace("-", ""))] = float(value) / 100
    return out


def united_states(folder: Path) -> old.Data:
    a = old.load(folder / "french")
    y, last, first = yields(folder), np.nan, 0
    level = np.zeros(len(a.days))
    for i, day in enumerate(a.days):
        last = y.get(int(day), last)
        level[i] = last
        first = first or (i if np.isfinite(last) else 0)
    when = [date(int(x) // 10000, int(x) // 100 % 100, int(x) % 100) for x in a.days]
    apart = np.array([0.0] + [(b - a_).days / 365 for a_, b in zip(when, when[1:], strict=False)])
    refuge = a.bill.copy()
    refuge[first + 1 :] = bond(level[first:], apart[first:])[1:]
    return world(a, refuge)


def countries(folder: Path) -> dict[str, dict[int, float]]:
    """The first table of each file: monthly, in dollars, whole market. Rows from 1996 on are dropped here."""
    out = {}
    with zipfile.ZipFile(folder / "countries" / "F-F_International_Countries.zip") as z:
        for name in sorted(z.namelist()):
            rows: dict[int, float] = {}
            for line in z.read(name).decode("latin-1").splitlines():
                cells = line.split()
                if cells and len(cells[0]) == 6 and cells[0].isdigit():
                    if int(cells[0]) < 199601 and float(cells[1]) > -99:
                        rows[int(cells[0])] = float(cells[1]) / 100
                elif rows:
                    break
            if rows:
                out[name.removesuffix(".Dat")] = rows
    return out


def world(d: old.Data, refuge: np.ndarray) -> old.Data:
    out = old.Data(d.days, d.r[:, :1], refuge, 1.0)
    out.cash = d.bill
    return out


def monthly(p: np.ndarray, r: np.ndarray, bill: np.ndarray, refuge: np.ndarray, rule: str, cost: float) -> np.ndarray:
    """Row i of `r` is earned by the share decided at the end of row i-1."""
    want = stocks(rule, p, bill, np.ones(len(p), bool), 10, 3, 12)
    out, held = np.zeros(len(r)), 0.0
    for i in range(1, len(r)):
        trade = 2 * cost * abs(want[i - 1] - held)
        out[i] = want[i - 1] * r[i] + (1 - want[i - 1]) * refuge[i] - trade
        held = want[i - 1] * (1 + r[i]) / (1 + out[i] + trade)
    return out


def line(name: str, r: np.ndarray, bill: np.ndarray, y: float) -> str:
    return f"{name:22s} growth {old.growth(r, y):6.2%}  worst fall {old.fall(r):5.1%}  Sharpe {old.sharpe(r - bill, y):.2f}"


def ranges(a: np.ndarray, b: np.ndarray, bill: np.ndarray, y: float, block: int, draws: int) -> None:
    g, s, f = [], [], []
    for i in old.blocks(len(a), draws, block):
        g.append(old.growth(a[i], y) - old.growth(b[i], y))
        s.append(old.sharpe(a[i] - bill[i], y) - old.sharpe(b[i] - bill[i], y))
        f.append(old.fall(b[i]) - old.fall(a[i]))
    for label, v in (("growth", g), ("Sharpe", s), ("smaller fall", f)):
        print(f"    95% range, {label}: {np.percentile(v, 2.5):+.4f} to {np.percentile(v, 97.5):+.4f}")


def practice(folder: Path) -> None:
    d = united_states(folder)
    runs = {k: daily(d, k) for k in RULES}
    spans = {"1928-1959": old.FIRST, "1960-1992": old.SECOND, "1928-1992": (old.FIRST[0], old.SECOND[1])}
    grew: dict[str, dict[str, float]] = {}
    for name, span in spans.items():
        on = old.between(d, span)
        y = old.per_year(d.days[on])
        print(name)
        for k in RULES:
            print("  " + line(k, runs[k][on], d.cash[on], y))
        grew[name] = {k: old.growth(runs[k][on], y) for k in RULES}
    deep = {k: old.fall(runs[k][on]) for k in RULES}
    ok = [
        k for k in RULES[1:-1]
        if all(grew[s][k] > grew[s]["now"] for s in list(spans)[:2]) and deep[k] <= 0.75 * deep["hold"]
    ]  # fmt: skip
    print("qualify:", ok, " going on:", max(ok, key=lambda k: grew["1928-1992"][k]) if ok else "none")
    on = old.between(d, (19630101, 19921231))
    y = old.per_year(d.days[on])
    print("question 0, bonds as refuge, 1963-1992")
    for k in ("now", "hold"):
        print("  " + line(k, runs[k][on], d.cash[on], y))
    print("  " + line("now, double costs", daily(d, "now", 2 * COST)[on], d.cash[on], y))
    print("  " + line("the bond alone", d.bill[on], d.cash[on], y))
    ranges(runs["now"][on], runs["hold"][on], d.cash[on], y, 63, 2000)


def fresh(folder: Path, rule: str) -> None:
    rows, cash = countries(folder), bills(folder)
    months = sorted({m for v in rows.values() for m in v})
    last = {day // 100: v for day, v in sorted(yields(folder).items())}
    level = np.array([last[m] for m in months])
    refuge = bond(level, np.full(len(months), 1 / 12))
    bill = np.array([cash[m] for m in months])
    judged = np.array([197601 <= m <= 199512 for m in months])
    table: dict[str, list[np.ndarray]] = {}
    ahead = []
    for name, v in rows.items():
        on = np.array([m in v for m in months])
        r = np.array([v[m] for m in months if m in v])
        if (np.diff(np.flatnonzero(on)) != 1).any():
            raise ValueError(f"{name} has gaps")
        kept = {}
        for k, how, cost in ((rule, rule, COST), ("now", "now", COST), ("hold", "hold", COST),
                             (rule + " x2", rule, 2 * COST), ("now x2", "now", 2 * COST)):  # fmt: skip
            whole = np.full(len(months), np.nan)
            x = monthly(np.cumprod(1 + r), r, bill[on], refuge[on], how, cost)
            x[:12] = np.nan
            whole[on] = x
            kept[k] = whole[judged]
            table.setdefault(k, []).append(whole[judged])
        seen = np.isfinite(kept["now"])
        g = {k: old.growth(kept[k][seen], 12) for k in (rule, "now", "hold")}
        ahead.append(g[rule] > g["now"])
        print(f"  {name:10s} {int(seen.sum()):3d} months  " + "  ".join(f"{k} {x:6.2%}" for k, x in g.items()))
    mean = {k: np.nanmean(v, axis=0) for k, v in table.items()}
    b = bill[judged]
    print("average of", len(rows), "countries,", int(judged.sum()), "months")
    for k, x in mean.items():
        print("  " + line(k, x, b, 12))
    print(f"  {rule} grew more than now in {sum(ahead)} of {len(ahead)}")
    print(f"  {rule} against now")
    ranges(mean[rule], mean["now"], b, 12, 12, 4000)
    for k in (rule, "now"):
        print(f"  {k} against hold")
        ranges(mean[k], mean["hold"], b, 12, 12, 4000)


def bills(folder: Path) -> dict[int, float]:
    """T-bill return of each month to 1995. Only that column is read, not the shares next to it."""
    out: dict[int, float] = {}
    with zipfile.ZipFile(folder / "french" / old.FILES[0]) as z:
        for row in z.read(z.namelist()[0]).decode("latin-1").splitlines():
            cells = [c.strip() for c in row.split(",")]
            if len(cells[0]) == 8 and cells[0].isdigit() and cells[0] < "1996":
                month = int(cells[0]) // 100
                out[month] = (1 + out.get(month, 0.0)) * (1 + float(cells[4]) / 100) - 1
    return out


def check() -> None:
    a = old.invented()
    d = world(a, a.bill)
    r = a.r.copy()
    r[2000:] = np.random.default_rng(4).normal(0, 0.05, r[2000:].shape)
    bent = world(old.Data(a.days, r, a.bill), a.bill)
    for rule in RULES:
        x, y = daily(d, rule), daily(bent, rule)
        assert np.array_equal(x[:2000], y[:2000]), f"{rule} sees the future"
    want = {k: stocks(k, d.p[:, 0], d.cash, d.month_end, 200, 50, 252) for k in RULES}
    for k in ("half", "band", "confirm", "both", "quick", "hold"):
        assert (want[k][260:] >= want["now"][260:]).all(), f"{k} may only stay in longer"
    assert np.allclose(daily(d, "hold")[2:], d.r[2:, 0])
    rng = np.random.default_rng(6)
    m, cash = rng.normal(0.008, 0.05, 240), np.full(240, 0.004)
    other = np.append(m[:150], rng.normal(0, 0.1, 90))
    for rule in RULES:
        x, y = (monthly(np.cumprod(1 + v), v, cash, cash, rule, COST) for v in (m, other))
        assert np.array_equal(x[:150], y[:150]), f"{rule} sees the future, by month"
    assert np.allclose(monthly(np.cumprod(1 + m), m, cash, cash, "hold", COST)[2:], m[2:])
    flat = bond(np.full(5, 0.06), np.full(5, 0.5))
    assert np.allclose(flat[1:], 0.03), "an unchanged yield earns the coupon"
    assert bond(np.array([0.06, 0.05]), np.zeros(2))[1] > 0.07, "falling yields lift the price"
    print("no look-ahead, no borrowing, bond arithmetic holds; average share in stocks:", {k: round(float(v.mean()), 2) for k, v in want.items()})


if __name__ == "__main__":
    if sys.argv[1] == "check":
        check()
    elif sys.argv[2] == "practice":
        practice(Path(sys.argv[1]))
    else:
        fresh(Path(sys.argv[1]), sys.argv[3])
