"""Phase B: when the app's checks say yes, does the strategy then make money?

At the end of each year from 2004, strategies are judged exactly as the app would judge them that
day, then followed for the next one and three years on prices the judgement never saw.
"""

from __future__ import annotations

import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from helix.missions.authors import textbook
from helix.missions.keeper import BETTER_THAN_LUCK
from helix.research.evidence import EvidenceLab, compute_stats, make_config
from helix.research.search import propose
from helix.research.spec import StrategySpec
from trials import fast
from trials.data import COUNTRIES, FROZEN_AT, MARKETS, frame
from trials.log import record, save
from trials.pool import each, kept
from trials.replay import Panels, _install
from trials.world import WalledHistory

UNIVERSES = {**MARKETS, "countries": COUNTRIES}


def ideas(market: str, year: int, count: int) -> list[tuple[str, StrategySpec]]:
    bench = "BTC/USD" if market == "crypto" else "SPY"
    out = [] if market == "countries" else [("published", s) for s in textbook(market)]
    if market == "countries":  # the same published rules, on funds nobody picked with hindsight
        for s in textbook("sectors") + textbook("cross_asset"):
            if len(s.universe) >= 5 and s.signal.kind != "allocation":
                raw = s.model_dump(mode="json") | {"universe": COUNTRIES}
                raw["name"] = f"{s.name}, countries"
                out.append(("published", StrategySpec.model_validate(raw)))
    rng = np.random.default_rng([year, *market.encode()])
    seen = {s.fingerprint() for _, s in out}
    while len(out) < count:
        try:
            spec = propose(UNIVERSES[market], bench, rng)
        except ValueError:
            continue
        if spec.fingerprint() not in seen:
            seen.add(spec.fingerprint())
            out.append(("generated", spec))
    return out


def judge_year(job: tuple[str, int, int]) -> list[dict[str, Any]]:
    market, year, count = job
    now = datetime(year, 12, 31, 23, 0, tzinfo=UTC)
    panels = Panels(frame, "real")
    _install(panels, seed=year)
    return kept(  # type: ignore[no-any-return]
        f"b_{market}_{year}_{count}",
        lambda: judge(market, now, ideas(market, year, count), panels),
    )


def judge(
    market: str, now: datetime, specs: list[tuple[str, StrategySpec]], panels: Panels
) -> list[dict[str, Any]]:
    """Grade each strategy as the app would on that day, then follow it."""
    rows = []
    with tempfile.TemporaryDirectory(prefix="trial-") as folder:
        lab = EvidenceLab(Path(folder), WalledHistory(Path(folder), frame, lambda: now))
        for author, spec in specs:
            try:
                e = lab.evaluate(spec, save=False)
            except Exception as exc:
                if "history" not in str(exc) and "bars" not in str(exc):
                    raise
                continue  # the app would refuse this market on this date
            whole = pl.concat([frame(s) for s in spec.symbols()]).sort(["event_time", "symbol"])
            panel = panels(whole, make_config(spec))
            row: dict[str, Any] = {
                "market": market, "year": now.year, "author": author, "name": spec.name,
                "kind": spec.signal.kind, "fingerprint": spec.fingerprint(),
                "grade": e.verdict.grade, "dsr": round(e.dsr, 4),
                "passed": e.verdict.grade in {"promising", "strong"},
                "checks": {c.id: c.passed for c in e.checks},
                "judged_sharpe": round(e.strategy.sharpe, 3),
                "judged_cagr": round(e.strategy.cagr, 4), "sealed_from": e.holdout_start.date(),
            }  # fmt: skip
            row["funded"] = row["passed"] and (author == "published" or e.dsr >= BETTER_THAN_LUCK)
            run = fast.simulate(spec, panel, start=now)
            for label, years in (("1y", 1), ("3y", 3)):
                end = now + timedelta(days=365.25 * years)
                if end > FROZEN_AT:
                    continue
                n = sum(d <= end for d in run.dates)
                mine = compute_stats(run.returns[:n], run.dates[:n], panel.bars_per_year)
                other = compute_stats(run.benchmark[:n], run.dates[:n], panel.bars_per_year)
                row[label] = {
                    "return": round(mine.total_return, 4), "sharpe": round(mine.sharpe, 3),
                    "fall": round(mine.max_drawdown, 4), "bench": round(other.total_return, 4),
                    "bench_sharpe": round(other.sharpe, 3),
                    "bench_fall": round(other.max_drawdown, 4),
                }  # fmt: skip
            rows.append(row)
    return rows


if __name__ == "__main__":
    count, workers = int(sys.argv[1]), int(sys.argv[2])
    years = [int(y) for y in sys.argv[3].split("-")]
    t0 = time.perf_counter()
    jobs = [(m, y, count) for y in range(years[0], years[1] + 1) for m in UNIVERSES]
    rows = [r for part in each(judge_year, jobs, workers) for r in part]
    rows.sort(key=lambda r: (r["year"], r["market"], r["fingerprint"]))
    save(f"b_calibration_{sys.argv[3]}", rows)
    passed, took = sum(r["passed"] for r in rows), round(time.perf_counter() - t0)
    record("B", f"calibration {sys.argv[3]}", "done", judged=len(rows), passed=passed, seconds=took)
    print(len(rows), "judged,", passed, "passed", took, "seconds")
