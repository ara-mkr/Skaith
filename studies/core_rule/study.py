"""Can the core rule lag less in a long rise? Rules and pass marks are in README.md.

    python studies/core_rule/study.py check
    python studies/core_rule/study.py <folder> practice
"""

from __future__ import annotations

import sys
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


def world(d: old.Data, refuge: np.ndarray) -> old.Data:
    out = old.Data(d.days, d.r[:, :1], refuge, 1.0)
    out.cash = d.bill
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
    flat = bond(np.full(5, 0.06), np.full(5, 0.5))
    assert np.allclose(flat[1:], 0.03), "an unchanged yield earns the coupon"
    assert bond(np.array([0.06, 0.05]), np.zeros(2))[1] > 0.07, "falling yields lift the price"
    print("no look-ahead, no borrowing, bond arithmetic holds; average share in stocks:", {k: round(float(v.mean()), 2) for k, v in want.items()})


if __name__ == "__main__":
    if sys.argv[1] == "check":
        check()
