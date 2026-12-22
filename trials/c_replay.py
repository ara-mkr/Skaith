"""Phases C and D: many replays in parallel. Finished runs are kept, so it can be stopped."""

from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import sys
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from trials.log import record
from trials.replay import Plan, Replay

RUNS = Path(__file__).resolve().parent / "runs"


def starts(count: int = 60) -> list[date]:
    first, last = date(2004, 1, 5), date(2024, 12, 16)
    step = (last - first).days / (count - 1)
    return [first + timedelta(days=round(step * i)) for i in range(count)]


def key(plan: Plan) -> str:
    body = json.dumps({**asdict(plan), "start": plan.start.isoformat()}, sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()[:12]


def load(plan: Plan) -> dict[str, Any] | None:
    path = RUNS / f"{key(plan)}.json.gz"
    return json.loads(gzip.decompress(path.read_bytes())) if path.exists() else None


def one(phase: str, plan: Plan) -> str:
    if load(plan) is not None:
        return "kept"
    if shutil.disk_usage(RUNS.parent).free < 1.2e9:
        return "SKIPPED: the disk is nearly full"
    label = f"{plan.arm} {plan.start} {plan.style} ${plan.capital:g} x{plan.cost_factor:g}"
    try:
        out = Replay(plan).run()
    except Exception as exc:
        record(phase, label, "error", key=key(plan), error=repr(exc)[:300])
        traceback.print_exc()
        return f"ERROR {label} {exc!r}"
    RUNS.mkdir(exist_ok=True)
    (RUNS / f"{key(plan)}.json.gz").write_bytes(gzip.compress(json.dumps(out).encode(), mtime=0))
    settings = {k: v for k, v in asdict(plan).items() if k not in {"start", "arm"}}
    record(
        phase, label, "done", key=key(plan), arm=plan.arm, start=plan.start, settings=settings,
        growth=round(out["value"][-1] / plan.capital - 1, 4), status=out["status"],
        funded=len(out["sleeves"]), rounds=out["rounds"], fills=out["fills"],
        books_broken=out["books_broken"], seconds=out["seconds"],
    )  # fmt: skip
    return f"{label} {out['seconds']}s"


def run_all(phase: str, plans: list[Plan], workers: int) -> None:
    with ProcessPoolExecutor(workers, max_tasks_per_child=4) as pool:
        jobs = [pool.submit(one, phase, p) for p in plans]
        for i, job in enumerate(as_completed(jobs), start=1):
            print(f"{i}/{len(jobs)} {job.result()}", flush=True)


if __name__ == "__main__":
    arms, workers = sys.argv[1].split(","), int(sys.argv[2])
    some = [int(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else range(60)
    dates = starts()
    spread = sorted(some, key=lambda i: int(f"{i:06b}"[::-1], 2))  # any part of it spans all years
    run_all("C", [Plan(start=dates[i], arm=a, seed=i + 1) for a in arms for i in spread], workers)
