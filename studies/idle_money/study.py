"""Which core holding should idle money sit in? Rules and pass marks are in README.md.

    python studies/idle_money/study.py <folder with raw prices> practice
    python studies/idle_money/study.py <folder with raw prices> fresh <rule>
"""

from __future__ import annotations

import gzip
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

SEAL = "2019-01-01"
COST = 0.0005
YEAR = 252
COUNTRIES = "EWA EWC EWD EWG EWH EWI EWJ EWK EWL EWM EWN EWO EWP EWQ EWS EWU EWW".split()
RULES = ["hold", "sixty_forty", "vol_sized", "trend", "trend_bond", "trend_vol"]


def closes(folder: Path, symbol: str, *, adjusted: bool = True) -> dict[str, float]:
    raw = json.loads(gzip.decompress((folder / f"{symbol}.json.gz").read_bytes()))
    r = raw["chart"]["result"][0]
    kind = r["indicators"]["adjclose"][0]["adjclose"] if adjusted else r["indicators"]["quote"][0]["close"]
    out = {}
    for t, p in zip(r["timestamp"], kind, strict=True):
        day = datetime.fromtimestamp(t, tz=UTC).date().isoformat()
        if p is not None and day < SEAL:  # the sealed years never enter memory
            out[day] = float(p)
    return out


def load(folder: Path, stock: str) -> dict[str, np.ndarray]:
    s, bond, irx = closes(folder, stock), closes(folder, "IEF"), closes(folder, "IRX", adjusted=False)
    days = sorted(s)
    bill, last = [], 0.0
    for d in days:
        last = irx.get(d, last)
        bill.append(last / 100 / YEAR)
    bills = np.array(bill)
    price = np.array([s[d] for d in days])
    stock_r = np.append(0.0, price[1:] / price[:-1] - 1)
    bond_r = bills.copy()
    for i in range(1, len(days)):
        if days[i] in bond and days[i - 1] in bond:
            bond_r[i] = bond[days[i]] / bond[days[i - 1]] - 1
    return {"days": np.array(days), "price": price, "stock": stock_r, "bond": bond_r, "bill": bills}


def run(d: dict[str, np.ndarray], rule: str, cost: float = COST) -> np.ndarray:
    """Daily returns. A target decided at close i is traded at close i+1 and earns from i+2."""
    n, days, price = len(d["days"]), d["days"], d["price"]
    held = np.array([0.0, 0.0])  # share in stock, share in bond
    pending: np.ndarray | None = None
    out = np.zeros(n)
    for i in range(n):
        gain = held @ [d["stock"][i], d["bond"][i]] + (1 - held.sum()) * d["bill"][i]
        held = held * (1 + np.array([d["stock"][i], d["bond"][i]])) / (1 + gain)
        if pending is not None:
            gain -= cost * np.abs(pending - held).sum()
            held, pending = pending, None
        out[i] = gain
        month_end = i + 1 < n and days[i][:7] != days[i + 1][:7]
        if i >= 200 and (month_end or i == 200):
            up = price[i] > price[i - 199 : i + 1].mean()
            calm = min(1.0, 0.15 / max(d["stock"][i - 59 : i + 1].std(ddof=1) * YEAR**0.5, 1e-9))
            pending = np.array(
                {
                    "hold": [1.0, 0.0],
                    "sixty_forty": [0.6, 0.4],
                    "vol_sized": [calm, 0.0],
                    "trend": [float(up), 0.0],
                    "trend_bond": [float(up), float(not up)],
                    "trend_vol": [float(up) * calm, 0.0],
                }[rule]
            )
            if rule == "hold" and i > 200:
                pending = None
    return out[202:]


def growth(r: np.ndarray) -> float:
    return float(np.prod(1 + r) ** (YEAR / len(r)) - 1)


def fall(r: np.ndarray) -> float:
    v = np.append(1.0, np.cumprod(1 + r))
    return float((v / np.maximum.accumulate(v) - 1).min())


def sharpe(r: np.ndarray, bill: np.ndarray) -> float:
    x = r - bill
    return float(x.mean() / x.std(ddof=1) * YEAR**0.5)


def row(r: np.ndarray, bill: np.ndarray) -> dict[str, float]:
    return {"growth": growth(r), "fall": fall(r), "sharpe": sharpe(r, bill)}


def bootstrap(r: np.ndarray, h: np.ndarray, bill: np.ndarray, block: int = 63) -> dict[str, list[float]]:
    rng, n = np.random.default_rng(7), len(r)
    ex, pr, gr = [], [], []
    for _ in range(2000):
        idx = np.concatenate([np.arange(s, s + block) % n for s in rng.integers(0, n, n // block + 1)])[:n]
        ex.append(sharpe(r[idx], bill[idx]) - sharpe(h[idx], bill[idx]))
        pr.append(fall(r[idx]) - fall(h[idx]))
        gr.append(growth(r[idx]) - growth(h[idx]))
    return {k: np.percentile(v, [2.5, 97.5]).tolist() for k, v in (("excess_sharpe", ex), ("smaller_fall", pr), ("excess_growth", gr))}


def practice(folder: Path) -> None:
    d = load(folder, "SPY")
    bill = d["bill"][202:]
    rows = {rule: row(run(d, rule), bill) for rule in RULES}
    base = rows["hold"]
    ok = [k for k, v in rows.items() if v["growth"] >= base["growth"] - 0.02 and v["fall"] >= base["fall"] * 2 / 3]
    print("practice", d["days"][202], "to", d["days"][-1])
    for k, v in rows.items():
        print(f"{k:12s} growth {v['growth']:6.1%}  worst fall {v['fall']:6.1%}  Sharpe {v['sharpe']:.2f}  {'qualifies' if k in ok else ''}")
    print("chosen:", max(ok, key=lambda k: rows[k]["sharpe"]) if ok else "none")


def fresh(folder: Path, rule: str) -> None:
    sets = {c: load(folder, c) for c in COUNTRIES}
    days = sorted(set.intersection(*(set(d["days"][202:]) for d in sets.values())))

    def average(name: str, cost: float = COST) -> np.ndarray:
        cols = []
        for d in sets.values():
            at = {day: i for i, day in enumerate(d["days"][202:])}
            cols.append(run(d, name, cost)[[at[x] for x in days]])
        return np.mean(cols, axis=0)

    first = sets["EWA"]
    at = {day: i for i, day in enumerate(first["days"])}
    bill = first["bill"][[at[x] for x in days]]
    r, h = average(rule), average("hold")
    ahead = [c for c, d in sets.items() if sharpe(run(d, rule), d["bill"][202:]) > sharpe(run(d, "hold"), d["bill"][202:])]
    print("fresh", days[0], "to", days[-1], len(days), "days")
    print(rule, row(r, bill), "\nhold", row(h, bill), "\ndouble costs", row(average(rule, 2 * COST), bill))
    print("95% ranges", json.dumps(bootstrap(r, h, bill)))
    print("higher Sharpe in", len(ahead), "of", len(sets), ahead)


if __name__ == "__main__":
    where = Path(sys.argv[1])
    practice(where) if sys.argv[2] == "practice" else fresh(where, sys.argv[3])
