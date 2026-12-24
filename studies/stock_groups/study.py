"""Does leaning towards certain companies beat the whole market? Rules and pass marks are in README.md.

    python studies/stock_groups/study.py check
    python studies/stock_groups/study.py <folder> first
    python studies/stock_groups/study.py <folder> second <candidate>    once: the later US years, and abroad
"""

from __future__ import annotations

import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np

SEAL = 201901
FIRST, SECOND = (196307, 199212), (199301, 201812)
COST = {"cheap": 0.003, "profitable": 0.003, "rising": 0.012}
MARKET_COST = 0.0005
CANDIDATES = {
    "cheap": ("cheap",), "profitable": ("profitable",), "rising": ("rising",),
    "cheap+profitable": ("cheap", "profitable"), "cheap+rising": ("cheap", "rising"),
    "profitable+rising": ("profitable", "rising"), "all three": ("cheap", "profitable", "rising"),
}  # fmt: skip
Table = dict[str, dict[int, float]]


def table(path: Path) -> Table:
    """The first monthly table of a file, by column. Rows from 2019 on are dropped here."""
    with zipfile.ZipFile(path) as z:
        text = z.read(z.namelist()[0]).decode("latin-1")
    head: list[str] = []
    out: Table = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.split(",")]
        if len(cells) > 1 and len(cells[0]) == 6 and cells[0].isdigit():
            if int(cells[0]) >= SEAL:
                continue
            for name, x in zip(head, cells[1:], strict=True):
                if float(x) > -99:
                    out[name][int(cells[0])] = float(x) / 100
        elif out and any(out.values()):
            break
        elif len(cells) > 1 and not cells[0]:
            head = cells[1:]
            out = {name: {} for name in head}
    return out


def mean(t: Table, names: list[str]) -> dict[int, float]:
    months = sorted(set.intersection(*(set(t[n]) for n in names)))
    return {m: float(np.mean([t[n][m] for n in names])) for m in months}


def united_states(folder: Path) -> dict[str, dict[int, float]]:
    prior = table(folder / "10_Portfolios_Prior_12_2_CSV.zip")
    # The daily market file is already here from an earlier study.
    market: dict[int, float] = {}
    with zipfile.ZipFile(folder.parent / "french" / "F-F_Research_Data_Factors_daily_CSV.zip") as z:
        for line in z.read(z.namelist()[0]).decode("latin-1").splitlines():
            c = [x.strip() for x in line.split(",")]
            if len(c[0]) == 8 and c[0].isdigit() and int(c[0]) // 100 < SEAL:
                m = int(c[0]) // 100
                market[m] = (1 + market.get(m, 0.0)) * (1 + (float(c[1]) + float(c[4])) / 100) - 1
    return {
        "cheap": mean(table(folder / "Portfolios_Formed_on_BE-ME_CSV.zip"), ["Hi 30"]),
        "profitable": mean(table(folder / "Portfolios_Formed_on_OP_CSV.zip"), ["Hi 30"]),
        "rising": mean(prior, list(prior)[-3:]),
        "market": market,
    }


def abroad(folder: Path) -> dict[str, dict[int, float]]:
    out = {}
    for name, part in (("cheap", "ME_BE-ME"), ("profitable", "ME_OP"), ("rising", "ME_Prior_12_2")):
        t = table(folder / f"Developed_ex_US_25_Portfolios_{part}_CSV.zip")
        out[name] = mean(t, list(t)[-2:])  # the last row of the grid holds the largest companies
    f = table(folder / "Developed_ex_US_3_Factors_CSV.zip")
    out["market"] = {m: f["Mkt-RF"][m] + f["RF"][m] for m in f["RF"]}
    return out


def run(d: dict[str, dict[int, float]], parts: tuple[str, ...], months: list[int], times: float = 1.0) -> np.ndarray:
    return np.mean([[d[p][m] - times * COST[p] / 12 for m in months] for p in parts], axis=0)


def market(d: dict[str, dict[int, float]], months: list[int]) -> np.ndarray:
    return np.array([d["market"][m] - MARKET_COST / 12 for m in months])


def span(d: dict[str, dict[int, float]], first: int, last: int, parts: tuple[str, ...]) -> list[int]:
    months = sorted(m for m in set.intersection(*(set(d[p]) for p in (*parts, "market"))) if first <= m <= last)
    at = [m // 100 * 12 + m % 100 for m in months]
    if any(b - a != 1 for a, b in zip(at, at[1:], strict=False)):
        raise ValueError("a month is missing")
    return months


def growth(r: np.ndarray) -> float:
    return float(np.exp(np.log1p(r).mean() * 12) - 1)


def fall(r: np.ndarray) -> float:
    v = np.append(1.0, np.cumprod(1 + r))
    return float(-(v / np.maximum.accumulate(v) - 1).min())


def t_of(x: np.ndarray) -> float:
    return float(x.mean() / x.std(ddof=1) * len(x) ** 0.5)


def lead_range(r: np.ndarray, m: np.ndarray) -> tuple[float, float]:
    rng, n = np.random.default_rng(7), len(r)
    start = rng.integers(0, n, (4000, n // 12 + 1))
    idx = ((start[:, :, None] + np.arange(12)) % n).reshape(4000, -1)[:, :n]
    lead = np.exp(np.log1p(r)[idx].mean(axis=1) * 12) - np.exp(np.log1p(m)[idx].mean(axis=1) * 12)
    low, high = np.percentile(lead, [2.5, 97.5])
    return float(low), float(high)


def show(name: str, r: np.ndarray, twice: np.ndarray, m: np.ndarray) -> dict[str, float]:
    low, high = lead_range(r, m)
    out = {"lead": growth(r) - growth(m), "twice": growth(twice) - growth(m), "low": low, "deeper": fall(r) - fall(m), "t": t_of(r - m)}
    print(
        f"{name:18s} growth {growth(r):6.2%}  market {growth(m):6.2%}  lead {out['lead']:+.2%} ({low:+.2%} to {high:+.2%})  t {out['t']:+.2f}"
        f"  double costs {out['twice']:+.2%}  worst fall {fall(r):.1%} against {fall(m):.1%}"
    )
    return out


def first(folder: Path) -> None:
    d = united_states(folder)
    every = ("cheap", "profitable", "rising")
    months = span(d, *FIRST, every)
    print("first half", months[0], "to", months[-1], len(months), "months")
    seen = {k: show(k, run(d, p, months), run(d, p, months, 2), market(d, months)) for k, p in CANDIDATES.items()}
    ok = [k for k, v in seen.items() if v["t"] >= 2]
    print("goes on:", max(ok, key=lambda k: seen[k]["t"]) if ok else "none")


def second(folder: Path, name: str) -> None:
    parts, said = CANDIDATES[name], []
    for place, d, since in (("US", united_states(folder), SECOND[0]), ("abroad", abroad(folder), 0)):
        months = span(d, since, SECOND[1], parts)
        print(place, months[0], "to", months[-1], len(months), "months")
        r, m = run(d, parts, months), market(d, months)
        said.append(show(name, r, run(d, parts, months, 2), m))
        for k in range(0, len(months), 60):
            print(f"    {months[k]} on, five years: {growth(r[k : k + 60]):+.1%} against {growth(m[k : k + 60]):+.1%}")
        if len(parts) > 1:
            for p in parts:
                show("  " + p, run(d, (p,), months), run(d, (p,), months, 2), m)
    us, other = said
    fine = us["lead"] > 0 and us["twice"] > 0 and us["deeper"] <= 0.05 and other["lead"] > 0
    print("verdict:", "Faded" if not fine else "Adds" if us["low"] > 0 else "Promising")


def check() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "x.zip"
        text = "Words, with a comma\n\n  Title -- Monthly\n,Lo,Hi 30\n201811, 1.0, 2.0\n201812,-99.99,4.0\n201901,9,9\n\n  Next\n,Lo,Hi 30\n201811,7,7\n"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("x.csv", text)
        assert table(path) == {"Lo": {201811: 0.01}, "Hi 30": {201811: 0.02, 201812: 0.04}}, table(path)
    months = [2000 * 100 + k for k in range(1, 13)]
    d = {k: dict.fromkeys(months, 0.01) for k in (*COST, "market")}
    assert np.isclose(run(d, ("cheap", "rising"), months).mean() * 12, 0.12 - 0.0075)
    assert np.isclose(growth(np.full(24, 0.01)), 1.01**12 - 1) and np.isclose(fall(np.array([0.1, -0.5, 0.2])), 0.5)
    try:
        span({k: {m: 0.0 for m in months if m != 200005} for k in d}, 0, 999999, ("cheap",))
        raise AssertionError("a gap went unnoticed")
    except ValueError:
        pass
    print("sealed rows are dropped, only the first table is read, costs and gaps are handled")


if __name__ == "__main__":
    if sys.argv[1] == "check":
        check()
    elif sys.argv[2] == "first":
        first(Path(sys.argv[1]))
    else:
        second(Path(sys.argv[1]), sys.argv[3])
