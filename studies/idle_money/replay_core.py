"""Whole AI spaces with and without the core holding. The rules are in README.md.

Needs the trial's bench (`trials/` on the trial branch) on the import path:
    python studies/idle_money/replay_core.py run <folder for results> <workers>
    python studies/idle_money/replay_core.py read <folder for results>
"""

from __future__ import annotations

import gzip
import json
import multiprocessing
import sys
import traceback
from datetime import UTC, date, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

SEAL = datetime(2019, 1, 1, tzinfo=UTC)
MARKETS = ["cross_asset", "sectors", "us_index"]


def dates() -> list[tuple[int, date]]:
    first, last = date(2004, 1, 5), date(2024, 12, 16)
    step = (last - first).days / 59
    every = [(i + 1, first + timedelta(days=round(step * i))) for i in range(60)]
    return [(n, d) for n, d in every if d + timedelta(days=731) < SEAL.date()][::2]


def one(job: tuple[str, int, date, str]) -> str:
    folder, seed, start, idle = job
    path = Path(folder) / f"{start}-{idle}.json.gz"
    if path.exists():
        return f"{path.name} kept"
    import polars as pl
    from trials import replay
    from trials.data import frame

    from helix.missions.models import NewMission

    replay.NewMission = partial(NewMission, idle_money=idle)  # type: ignore[misc,assignment]
    try:
        out = replay.Replay(
            replay.Plan(start=start, seed=seed, markets=MARKETS),
            frames=lambda s: frame(s).filter(pl.col("event_time") < SEAL),
        ).run()
    except Exception:
        return f"ERROR {path.name}\n{traceback.format_exc()[-1500:]}"
    path.write_bytes(gzip.compress(json.dumps(out, default=str).encode()))
    return (
        f"{path.name} worth {out['value'][-1]:.0f} invested "
        f"{sum(out['invested']) / len(out['invested']):.0%} broken {out['books_broken']} {out['seconds']}s"
    )


def run(folder: str, workers: int) -> None:
    Path(folder).mkdir(parents=True, exist_ok=True)
    jobs = [(folder, n, d, idle) for n, d in dates() for idle in ("core", "cash")]
    with multiprocessing.get_context("spawn").Pool(workers, maxtasksperchild=2) as pool:
        for line in pool.imap_unordered(one, jobs, chunksize=1):
            print(line, flush=True)


def read(folder: str) -> dict[str, Any]:
    import numpy as np
    from trials.analyse import average_space, bills, bootstrap, daily, growth, measures, sharpe

    def runs(idle: str) -> list[dict[str, Any]]:
        paths = [Path(folder) / f"{d}-{idle}.json.gz" for _, d in dates()]
        return [json.loads(gzip.decompress(p.read_bytes())) for p in paths]

    core, cash = runs("core"), runs("cash")
    days, a = average_space(core)
    _, b = average_space(cash)
    spy, rf = np.nan_to_num(daily("SPY")[days]), bills()[days]
    m = np.column_stack([a, b, spy, rf])
    worst = lambda r: float((np.cumprod(1 + r) / np.maximum.accumulate(np.cumprod(1 + r)) - 1).min())  # noqa: E731
    return {
        "spaces": len(core),
        "core": measures(a, rf), "cash": measures(b, rf), "spy": measures(spy, rf),
        "core minus cash, growth": bootstrap(m, lambda x: growth(x[:, 0]) - growth(x[:, 1])),
        "core minus SPY, growth": bootstrap(m, lambda x: growth(x[:, 0]) - growth(x[:, 2])),
        "core minus SPY, Sharpe": bootstrap(m, lambda x: sharpe(x[:, 0], x[:, 3]) - sharpe(x[:, 2], x[:, 3])),
        "core minus SPY, fall": bootstrap(m, lambda x: worst(x[:, 0]) - worst(x[:, 2])),
        "ahead of cash": sum(x["value"][-1] > y["value"][-1] for x, y in zip(core, cash, strict=True)),
        "invested": {k: float(np.mean([np.mean(r["invested"]) for r in g])) for k, g in (("core", core), ("cash", cash))},
        "books broken": {"core": sum(r["books_broken"] for r in core), "cash": sum(r["books_broken"] for r in cash)},
    }  # fmt: skip


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(sys.argv[2], int(sys.argv[3]))
    else:
        print(json.dumps(read(sys.argv[2]), indent=1))
