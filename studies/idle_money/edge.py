"""Do strategies add anything to the core holding? The rules are in README.md, step four.

    python studies/idle_money/edge.py <folder with raw prices> <file for results>
"""

from __future__ import annotations

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import study  # noqa: E402

SEAL = datetime(2019, 1, 1, tzinfo=UTC)
MARKETS = ["us_index", "sectors", "cross_asset"]
YEARS = range(2006, 2017)


def main(raw: Path, out: Path) -> None:
    from trials import fast
    from trials.b_calibration import ideas
    from trials.data import frame
    from trials.replay import Panels, _install

    from helix.research.evidence import make_config

    d = study.load(raw, "SPY")
    core = dict(zip(d["days"][202:], study.run(d, "trend_bond"), strict=True))
    panels = Panels(lambda s: frame(s).filter(pl.col("event_time") < SEAL), "sealed")
    _install(panels, seed=1)
    streams: dict[str, tuple[list[str], np.ndarray]] = {}
    rows, t0 = [], time.perf_counter()
    for year in YEARS:
        for market in MARKETS:
            for author, spec in ideas(market, year, 24):
                key = spec.fingerprint()
                if key not in streams:
                    bars = pl.concat([panels.frames(s) for s in spec.symbols()]).sort(["event_time", "symbol"])
                    try:
                        run = fast.simulate(spec, panels(bars, make_config(spec)))
                    except Exception as exc:  # an idea that needs more history than there is
                        print("skipped", spec.name, repr(exc)[:80])
                        streams[key] = ([], np.array([]))
                        continue
                    days = [x.date().isoformat() for x in run.dates]
                    gross = np.append(0.0, np.asarray(run.weights).sum(axis=1)[:-1])
                    c = np.array([core.get(x, 0.0) for x in days])
                    streams[key] = (days, np.asarray(run.returns) - gross * c)
                days, edge = streams[key]
                if not days:
                    continue
                now = np.array([x <= f"{year}-12-31" for x in days])
                later = np.array([f"{year}-12-31" < x <= f"{year + 2}-12-31" for x in days])
                if now.sum() < 500 or later.sum() < 400:
                    continue
                past = edge[now]
                rows.append({
                    "year": year, "market": market, "author": author, "name": spec.name, "kind": spec.signal.kind,
                    "t": float(past.mean() / past.std(ddof=1) * len(past) ** 0.5),
                    "past": float(past.mean() * 252), "next": float(edge[later].mean() * 252),
                })  # fmt: skip
        print(year, len(rows), round(time.perf_counter() - t0), "s", flush=True)
        out.write_text(json.dumps(rows))
    read(rows)


def read(rows: list[dict[str, object]]) -> None:
    rng = np.random.default_rng(3)
    years = sorted({r["year"] for r in rows})

    def line(name: str, g: list[dict[str, object]]) -> None:
        if not g:
            print(f"{name:26s} none")
            return
        by = {y: [float(r["next"]) for r in g if r["year"] == y] for y in years}
        draws = []
        for _ in range(4000):
            pool = [x for y in rng.choice(years, len(years)) for x in by[y]]
            if pool:
                draws.append(np.mean(pool))
        low, high = np.percentile(draws, [2.5, 97.5])
        nxt = [float(r["next"]) for r in g]
        print(f"{name:26s} {len(g):4d} ideas  next edge {np.mean(nxt):+.2%} a year  range {low:+.2%} to {high:+.2%}  positive {np.mean(np.array(nxt) > 0):.0%}")

    line("all", rows)
    for low, high in ((-99, -2), (-2, 0), (0, 1), (1, 2), (2, 99)):
        line(f"past t {low} to {high}", [r for r in rows if low <= float(r["t"]) < high])
    for author in ("published", "generated"):
        line(author, [r for r in rows if r["author"] == author])
    a, b = np.array([r["t"] for r in rows], dtype=float), np.array([r["next"] for r in rows], dtype=float)
    ra, rb = a.argsort().argsort(), b.argsort().argsort()
    print("rank correlation of past t and next edge", round(float(np.corrcoef(ra, rb)[0, 1]), 3))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
