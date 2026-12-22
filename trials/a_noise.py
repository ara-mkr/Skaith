"""Phase A: markets with nothing to find. How often do the checks still say yes?

Two kinds of noise, both keeping real fat tails and links between assets:
  flat   real daily moves, days shuffled, average move removed: no strategy can truly profit
  drift  the same but each asset keeps its real average: holding pays, timing cannot
"""

from __future__ import annotations

import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from helix.missions.authors import textbook
from helix.missions.keeper import BETTER_THAN_LUCK
from helix.research.evidence import EvidenceLab
from helix.research.search import Entry, SearchGoal, StrategySearch
from trials import fast
from trials.data import FROZEN_AT, MARKETS, frame
from trials.log import record, save
from trials.world import WalledHistory


def noise_frames(market: str, seed: int, kind: str) -> dict[str, pl.DataFrame]:
    real = {s: frame(s) for s in dict.fromkeys([*MARKETS[market], _bench(market)])}
    start = max(f["event_time"][0] for f in real.values())
    cut = {s: f.filter(pl.col("event_time") >= start) for s, f in real.items()}
    days = sorted(set.intersection(*(set(f["event_time"].to_list()) for f in cut.values())))
    rng = np.random.default_rng([seed, *market.encode()])
    order = rng.permutation(len(days) - 1)  # one shuffle for all, so links between assets stay
    out = {}
    for s, f in cut.items():
        f = f.filter(pl.col("event_time").is_in(days))
        o, h, lo, c, v = (f[k].to_numpy() for k in ("open", "high", "low", "close", "volume"))
        move = np.log(c[1:] / c[:-1])
        gap, up, down = np.log(o[1:] / c[:-1]), np.log(h[1:] / c[:-1]), np.log(lo[1:] / c[:-1])
        shift = move.mean() if kind == "flat" else 0.0
        move, gap = move[order] - shift, gap[order] - shift / 2
        up, down = up[order], down[order]
        close = c[0] * np.exp(np.concatenate([[0.0], np.cumsum(move)]))
        prev = close[:-1]
        op, hi, low = prev * np.exp(gap), prev * np.exp(up), prev * np.exp(down)
        out[s] = pl.DataFrame({
            "symbol": [s] * len(days), "event_time": days,
            "open": np.concatenate([[o[0]], op]),
            "high": np.concatenate([[h[0]], np.maximum.reduce([hi, op, close[1:]])]),
            "low": np.concatenate([[lo[0]], np.minimum.reduce([low, op, close[1:]])]),
            "close": close, "volume": np.concatenate([[v[0]], v[1:][order]]),
        }, schema_overrides={"event_time": pl.Datetime("us", "UTC")})  # fmt: skip
    return out


def _bench(market: str) -> str:
    return "BTC/USD" if market == "crypto" else "SPY"


def one(job: tuple[str, int, str]) -> dict[str, Any]:
    """What the app does each round, on a market where every pattern is an accident."""
    fast.install()
    market, seed, kind = job
    frames, t0 = noise_frames(market, seed, kind), time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="trial-") as folder:
        history = WalledHistory(Path(folder), frames.__getitem__, lambda: FROZEN_AT)
        lab = EvidenceLab(Path(folder), history)
        goal = SearchGoal(
            universe_id=market, objective="growth", max_drawdown=0.25, attempts=24, seed=seed
        )
        entries = [Entry(s, "textbook") for s in textbook(market)]  # type: ignore[arg-type]
        result = StrategySearch(Path(folder), lab).run(goal, entries=entries)
        row: dict[str, Any] = {"market": market, "seed": seed, "kind": kind, "grade": "none"}
        if result.winner_run_id:
            e = lab.get(result.winner_run_id)
            row |= {
                "grade": e.verdict.grade, "dsr": round(e.dsr, 3), "pbo": e.pbo,
                "sharpe": round(e.strategy.sharpe, 2), "bench": round(e.benchmark.sharpe, 2),
                "funded": e.verdict.grade in {"promising", "strong"}
                and e.dsr >= BETTER_THAN_LUCK and result.attempts[0]["in_bounds"]
                and result.rehearsal is not None and result.rehearsal.growth > 0,
            }  # fmt: skip
    row["seconds"] = round(time.perf_counter() - t0, 1)
    return row


if __name__ == "__main__":
    first, count, workers = (int(x) for x in sys.argv[1:4])
    jobs = [
        (m, s, k) for s in range(first, first + count)
        for m in MARKETS for k in sys.argv[4].split(",")
    ]  # fmt: skip
    with ProcessPoolExecutor(workers) as pool:
        rows = list(pool.map(one, jobs, chunksize=4))
    save(f"a_noise_{sys.argv[4]}_{first}", rows)
    for r in rows:
        record("A", "noise market", "done", **r)
    print(len(rows), "markets", sum(r["seconds"] for r in rows), "cpu seconds")
    for m in [*MARKETS, "all"]:
        part = [r for r in rows if m in (r["market"], "all")]
        for kind in dict.fromkeys(r["kind"] for r in part):
            hit = [r for r in part if r["kind"] == kind]
            tally = {
                g: sum(r["grade"] == g for r in hit)
                for g in ("none", "fail", "weak", "promising", "strong")
            }
            print(
                f"{m:12} {kind:6} n={len(hit)} {tally} funded={sum(r.get('funded', 0) for r in hit)}"
            )
