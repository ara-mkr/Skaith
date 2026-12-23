"""Phase D and the stress runs, as lists of replays."""

from __future__ import annotations

import itertools
import sys
from datetime import date
from typing import Any

import numpy as np

from trials.c_replay import run_all, starts
from trials.replay import Plan

ALL = ["us_index", "sectors", "cross_asset", "crypto"]
FACTORS: dict[str, list[Any]] = {
    "capital": [50.0, 100.0, 1000.0, 25_000.0, 1_000_000.0],
    "style": ["careful", "balanced", "bold"],
    "floor": [0.10, 0.50, 0.25],
    "markets": [["crypto"], ["cross_asset"], ["sectors"], ["us_index"],
                ["crypto", "cross_asset"], ["sectors", "us_index"], ALL],
}  # fmt: skip


def spread(count: int) -> list[int]:
    """Start dates in an order where any part of the list spans all years."""
    return sorted(range(60), key=lambda i: int(f"{i:06b}"[::-1], 2))[:count]


def covering(seed: int = 3) -> list[dict[str, Any]]:
    """Settings in which every pair of values meets at least once (greedy)."""
    names = list(FACTORS)
    sizes = [len(FACTORS[n]) for n in names]
    open_pairs = {
        (a, i, b, j) for a, b in itertools.combinations(range(len(names)), 2)
        for i in range(sizes[a]) for j in range(sizes[b])
    }  # fmt: skip
    rng, rows = np.random.default_rng(seed), []
    while open_pairs:
        best, gain = None, -1
        for _ in range(400):
            row = [int(rng.integers(n)) for n in sizes]
            new = sum(
                (a, row[a], b, row[b]) in open_pairs
                for a, b in itertools.combinations(range(len(names)), 2)
            )
            if new > gain:
                best, gain = row, new
        assert best is not None
        open_pairs -= {
            (a, best[a], b, best[b]) for a, b in itertools.combinations(range(len(names)), 2)
        }
        rows.append({n: FACTORS[n][best[k]] for k, n in enumerate(names)})
    return rows


def matrix() -> list[Plan]:
    """Coins need a start after mid 2022, when the app first accepts their history."""
    late = [date(2022, 8, 1), date(2023, 2, 1), date(2023, 8, 1), date(2024, 2, 1),
            date(2024, 8, 1)]  # fmt: skip
    old = [starts()[i] for i in spread(32) if starts()[i].year >= 2010]
    out = []
    for k, row in enumerate(covering()):
        pool = late if "crypto" in row["markets"] else old
        out.append(Plan(start=pool[k % len(pool)], seed=1000 + k, **row))
    return out


def stress(kind: str, count: int = 20) -> list[Plan]:
    change = {"costs2": {"cost_factor": 2.0}, "costs4": {"cost_factor": 4.0},
              "late": {"late_days": 1}, "smooth": {"inside_day": False}}[kind]  # fmt: skip
    return [Plan(start=starts()[i], seed=i + 1, **change) for i in spread(count)]


def arm(name: str, count: int) -> list[Plan]:
    return [Plan(start=starts()[i], arm=name, seed=i + 1) for i in spread(count)]


QUEUE = {
    "app": lambda: ("C", arm("app", 60)),
    "matrix": lambda: ("D", matrix()),
    "costs2": lambda: ("H", stress("costs2")),
    "late": lambda: ("H", stress("late")),
    "random": lambda: ("C", arm("random", 30)),
    "no_checks": lambda: ("C", arm("no_checks", 30)),
    "costs4": lambda: ("H", stress("costs4", 10)),
}

if __name__ == "__main__":
    workers = int(sys.argv[1])
    for name in sys.argv[2:] or QUEUE:
        phase, plans = QUEUE[name]()
        print("==", name, len(plans), flush=True)
        run_all(phase, plans, workers)
