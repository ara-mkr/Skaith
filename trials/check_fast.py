"""Prove the compiled `simulate` equals the shipped one on random strategies and real prices."""

from __future__ import annotations

import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import numpy as np
import polars as pl
from helix.backtest.engine import prepare_panel
from helix.research.catalog import CATALOG
from helix.research.evidence import cost_model_for, make_config, neighbours, scale_costs
from helix.research.search import propose
from helix.research.spec import StrategySpec

from trials import fast
from trials.data import MARKETS, frame
from trials.log import record


def variants(market: str, seed: int, count: int) -> list[StrategySpec]:
    """Generated ideas, their nudged neighbours, and exits the generator never uses."""
    rng = np.random.default_rng(seed)
    bench = "BTC/USD" if market == "crypto" else "SPY"
    specs = [
        s for s in CATALOG.values()
        if set(s.symbols()) <= {*MARKETS[market], bench} and s.signal.kind != "learned_rank"
    ]  # fmt: skip
    while len(specs) < count:
        try:
            spec = propose(MARKETS[market], bench, rng)
            near = neighbours(spec)
            if near and rng.random() < 0.4:
                spec = near[int(rng.integers(len(near)))][1]
            if rng.random() < 0.5:
                raw = spec.model_dump(mode="json")
                key, value = [("stop_loss", 0.04), ("trailing_stop", 0.07), ("take_profit", 0.1),
                              ("max_hold_bars", 15)][int(rng.integers(4))]  # fmt: skip
                raw["exits"][key] = value
                raw["rebalance"] = ["daily", "weekly", "monthly"][int(rng.integers(3))]
                raw["sizing"]["max_weight"] = float(rng.choice([1.0, 0.4]))
                spec = StrategySpec.model_validate(raw)
        except ValueError:
            continue
        specs.append(spec)
    return specs


def same_smoothing() -> float:
    from helix.features import panel as panel_module

    rng, worst = np.random.default_rng(0), 0.0
    for symbol in ("SPY", "GLD", "BTC/USD"):
        x = np.column_stack([frame(symbol)["close"].to_numpy()] * 3)
        x[: 500, 1] = np.nan
        x[rng.random(x.shape) < 0.02] = np.nan
        for alpha, window in ((2 / 21, 20), (0.5, 2), (1 / 14, 14)):
            a, b = panel_module._smooth(x, alpha, window), fast.smooth(x, alpha, window)
            assert np.array_equal(np.isnan(a), np.isnan(b))
            worst = max(worst, float(np.nanmax(np.abs(a - b) / a)))
    return worst


def compare(job: tuple[str, int, int]) -> tuple[int, float, list[str]]:
    market, seed, count = job
    worst, bad, n = 0.0, [], 0
    symbols = list(dict.fromkeys([*MARKETS[market], "BTC/USD" if market == "crypto" else "SPY"]))
    bars = pl.concat([frame(s) for s in symbols]).sort(["event_time", "symbol"])
    specs = variants(market, seed, count)
    panel = prepare_panel(bars, make_config(specs[0]))
    begin = panel.timestamps[len(panel.timestamps) // 3]
    for k, spec in enumerate(specs):
        base = cost_model_for(spec)
        kw: dict[str, Any] = [
            {}, {"start": begin}, {"costs": scale_costs(base, 3.0), "start": begin},
            {"delayed": True, "start": begin},
        ][k % 4]  # fmt: skip
        a, b = fast.SHIPPED(spec, panel, **kw), fast.simulate(spec, panel, **kw)
        n += 1
        gap = float(np.max(np.abs(a.returns - b.returns)))
        same = a.dates == b.dates and np.allclose(a.weights, b.weights, atol=1e-12)
        worst = max(worst, gap)
        if gap > 1e-9 or not same or not np.array_equal(a.benchmark, b.benchmark):
            bad.append(f"{market} {seed} #{k} {spec.name} {kw.keys()} gap {gap:.2e} same {same}")
    return n, worst, bad


if __name__ == "__main__":
    seed, count, workers = (int(x) for x in sys.argv[1:4])
    jobs = [(m, seed + i, count) for m in MARKETS for i in range(int(sys.argv[4]))]
    with ProcessPoolExecutor(workers) as pool:
        out = list(pool.map(compare, jobs))
    bad = [b for _, _, rows in out for b in rows]
    gap = same_smoothing()
    print(f"smoothing: worst relative gap {gap:.1e}")
    bad += ["smoothing"] if gap > 1e-12 else []
    n, worst = sum(o[0] for o in out), max(o[1] for o in out)
    record("A", "compiled backtest equals shipped", "fail" if bad else "pass",
           compared=n, worst_daily_gap=worst, different=len(bad))  # fmt: skip
    print(f"{n} compared, worst daily gap {worst:.1e}, {len(bad)} differ")
    print("\n".join(bad[:12]))
