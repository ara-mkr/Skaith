"""Step three: replay the AI spaces that funded a strategy, now with the `steady` bar. The rules are in README.md.

    PYTHONPATH=. python studies/picking/replay.py run <results of step five> <new results> <workers>
    PYTHONPATH=. python studies/picking/replay.py read <results of step five> <new results>
"""

from __future__ import annotations

import gzip
import json
import multiprocessing
import shutil
import sys
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "idle_money"))
import replay_core  # noqa: E402


def runs(folder: Path) -> dict[str, dict[str, Any]]:
    return {str(d): json.loads(gzip.decompress((folder / f"{d}-core.json.gz").read_bytes())) for _, d in replay_core.dates()}


def one(job: tuple[str, int, date]) -> str:
    from helix.missions import core

    folder, seed, start = job
    said: list[dict[str, Any]] = []
    shipped = core.edge

    def listen(*a: Any, **k: Any) -> core.Edge:
        seen = shipped(*a, **k)
        if seen.sure:
            said.append({"yearly": seen.yearly, "t": seen.t, "days": seen.days, "lasting": seen.lasting})
        return seen

    core.edge = listen
    line = replay_core.one((folder, seed, start, "core"))
    core.edge = shipped
    (Path(folder) / f"{start}-bar.json").write_text(json.dumps(said))
    return f"{line} | sure {len(said)}, refused as not lasting {sum(not s['lasting'] for s in said)}"


def run(before: Path, after: Path, workers: int) -> None:
    after.mkdir(parents=True, exist_ok=True)
    old, jobs = runs(before), []
    for seed, d in replay_core.dates():
        name = f"{d}-core.json.gz"
        if any(s["name"] != "Core holding" for s in old[str(d)]["sleeves"]):
            jobs.append((str(after), seed, d))
        else:
            shutil.copy(before / name, after / name)
    print(len(jobs), "spaces funded something", flush=True)
    with multiprocessing.get_context("spawn").Pool(workers, maxtasksperchild=2) as pool:
        for line in pool.imap_unordered(one, jobs, chunksize=1):
            print(line, flush=True)


def read(before: Path, after: Path) -> None:
    import numpy as np
    from trials.analyse import average_space, bills, bootstrap, daily, growth, measures

    a, b = runs(after), runs(before)
    days, new = average_space(list(a.values()))
    _, old = average_space(list(b.values()))
    spy, rf = np.nan_to_num(daily("SPY")[days]), bills()[days]
    m = np.column_stack([new, old, spy])
    for name, x in (("steady bar", new), ("step five", old), ("SPY", spy)):
        print(name, measures(x, rf))
    print("steady minus step five, growth", bootstrap(m, lambda x: growth(x[:, 0]) - growth(x[:, 1])))
    print("steady minus SPY, growth", bootstrap(m, lambda x: growth(x[:, 0]) - growth(x[:, 2])))
    print("books broken", sum(r["books_broken"] for r in a.values()))
    for d in a:
        bar = after / f"{d}-bar.json"
        refused = sum(not s["lasting"] for s in json.loads(bar.read_text())) if bar.exists() else 0
        same = a[d]["value"] == b[d]["value"]
        names = [[s["name"] for s in r[d]["sleeves"] if s["name"] != "Core holding"] for r in (b, a)]
        print(d, "refused", refused, "same" if same else f"{b[d]['value'][-1]:.0f} -> {a[d]['value'][-1]:.0f}  {names}")


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]))
    else:
        read(Path(sys.argv[2]), Path(sys.argv[3]))
