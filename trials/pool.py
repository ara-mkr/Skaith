"""Run jobs in fresh worker processes, a few at a time, keeping every finished result on disk."""

from __future__ import annotations

import json
import multiprocessing
import time
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

RUNS = Path(__file__).resolve().parent / "runs"


def each(fn: Callable[[Any], Any], jobs: Iterable[Any], workers: int) -> Iterator[Any]:
    """Results as they finish. Workers are replaced every few jobs, which keeps memory flat.

    `ProcessPoolExecutor` can hang when it replaces workers, so this uses `multiprocessing.Pool`.
    """
    with multiprocessing.get_context("spawn").Pool(workers, maxtasksperchild=4) as pool:
        yield from pool.imap_unordered(fn, jobs, chunksize=1)


def kept(name: str, make: Callable[[], Any]) -> Any:
    """The saved result of a named job, computed once."""
    path = RUNS / f"{name}.json"
    if path.exists():
        return json.loads(path.read_text())
    t0 = time.perf_counter()
    body = json.loads(json.dumps(make(), default=str))
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(body))
    print(name, round(time.perf_counter() - t0), "s", flush=True)
    return body
