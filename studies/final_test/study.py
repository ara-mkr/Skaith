"""The core rule on the sealed years. Rules and pass marks are in README.md.

    python studies/final_test/study.py <raw prices> rehearse     the same code on 2011 to 2018, which were seen before
    python studies/final_test/study.py <raw prices> open         breaks the seal
"""

from __future__ import annotations

import gzip
import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from helix.backtest.engine import prepare_panel
from helix.data.history import RawHistory, build_frame
from helix.missions import core
from helix.research.evidence import make_config, simulate
from helix.validation.statistics import deflated_sharpe_ratio

FROZEN = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
TRIED = 11
PLANS: dict[str, dict[str, Any]] = {
    "rehearse": {
        "seal": "2019-01-01", "first": "2011-01-01",
        "periods": [("2011 to 2012", "2012-12-31"), ("2013 to 2014", "2014-12-31"), ("2015 to 2016", "2016-12-31"), ("2017 to 2018", "2018-12-31")],
    },
    "open": {
        "seal": "2026-12-19", "first": "2019-01-01",
        "periods": [("rise to 19 February 2020", "2020-02-19"), ("crash and recovery to 2021", "2021-12-31"), ("2022", "2022-12-31"), ("2023 on", "2026-12-18")],
    },
}  # fmt: skip


def earlier() -> Any:
    """The code that chose the rule, unchanged."""
    where = Path(__file__).resolve().parent.parent / "idle_money" / "study.py"
    spec = importlib.util.spec_from_file_location("idle_money_study", where)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def shipped(folder: Path, seal: str) -> tuple[list[str], np.ndarray, np.ndarray]:
    """The app's own spec in the app's own engine."""
    rule = core.spec("balanced")
    frames = []
    for symbol in rule.symbols():
        r = json.loads(gzip.decompress((folder / f"{symbol}.json.gz").read_bytes()))["chart"]["result"][0]
        q = r["indicators"]["quote"][0]
        raw = RawHistory(
            timestamps=[int(t) for t in r["timestamp"]], opens=q["open"], highs=q["high"], lows=q["low"], closes=q["close"],
            volumes=q["volume"], adj_closes=r["indicators"]["adjclose"][0]["adjclose"], source="yahoo",
        )  # fmt: skip
        frames.append(build_frame(symbol, raw, FROZEN)[0].filter(pl.col("event_time") < datetime.fromisoformat(seal).replace(tzinfo=UTC)))
    run = simulate(rule, prepare_panel(pl.concat(frames).sort(["event_time", "symbol"]), make_config(rule)))
    return [d.date().isoformat() for d in run.dates], run.returns, run.weights[:, run.symbols.index("SPY")]


def verdict(s: Any, r: np.ndarray, twice: np.ndarray, h: np.ndarray, bill: np.ndarray, days: np.ndarray, periods: list[tuple[str, str]]) -> str:
    a, b = s.row(r, bill), s.row(h, bill)
    for name, x in (("rule", a), ("SPY", b), ("double costs", s.row(twice, bill))):
        print(f"  {name:14s} growth {x['growth']:6.2%}  worst fall {x['fall']:6.1%}  Sharpe {x['sharpe']:.2f}  1 becomes {np.prod(1 + (r if name == 'rule' else h if name == 'SPY' else twice)):.2f}")
    span = s.bootstrap(r, h, bill)
    for k, (lo, hi) in span.items():
        print(f"  95% range, {k}: {lo:+.4f} to {hi:+.4f}")
    dsr = deflated_sharpe_ratio(r - bill, num_trials=TRIED).dsr
    ahead, start = 0, days[0]
    for name, end in periods:
        on = (days >= start) & (days <= end)
        x, y = (float(np.prod(1 + v[on]) - 1) for v in (r, h))
        ahead += x > y
        print(f"  {name:28s} rule {x:+7.1%}  SPY {y:+7.1%}  worst fall {s.fall(r[on]):6.1%} against {s.fall(h[on]):6.1%}")
        start = np.array(days)[days > end][0] if (days > end).any() else end
    print(f"  deflated Sharpe {dsr:.3f}, periods ahead {ahead} of {len(periods)}")
    more = a["growth"] > b["growth"]
    if more and span["excess_sharpe"][0] > 0 and dsr >= 0.95 and s.growth(twice) > b["growth"] and ahead >= 3:
        return "Works"
    if a["growth"] >= b["growth"] - 0.02 and a["fall"] >= b["fall"] * 2 / 3 and span["smaller_fall"][0] > 0:
        return "Protects"
    return "Unproven" if more else "Does not work"


def main(folder: Path, plan: dict[str, Any]) -> None:
    s = earlier()
    s.SEAL = plan["seal"]
    d = s.load(folder, "SPY")
    days = d["days"][202:]
    on = days >= plan["first"]
    days, bill, hold = days[on], d["bill"][202:][on], d["stock"][202:][on]
    print("judged", days[0], "to", days[-1], len(days), "days")
    mine, twice = s.run(d, "trend_bond")[on], s.run(d, "trend_bond", 2 * s.COST)[on]
    print("the study's own calculation")
    first = verdict(s, mine, twice, hold, bill, days, plan["periods"])
    when, r, share = shipped(folder, plan["seal"])
    at = {x: i for i, x in enumerate(when)}
    pick = [at[x] for x in days]
    app = r[pick]
    print("the app's own calculation (double costs: less the study's own extra cost)")
    second = verdict(s, app, app - (mine - twice), hold, bill, days, plan["periods"])
    stocks = share[pick] > 0.5
    print(f"in stocks {stocks.mean():.0%} of days, {int(np.abs(np.diff(stocks.astype(int))).sum())} switches")
    for i in np.flatnonzero(np.diff(stocks.astype(int))) + 1:
        print("   ", days[i], "to stocks" if stocks[i] else "to bonds")
    for y in sorted({x[:4] for x in days}):
        k = np.array([x[:4] == y for x in days])
        print(f"  {y}  rule {np.prod(1 + mine[k]) - 1:+7.1%}  app {np.prod(1 + app[k]) - 1:+7.1%}  SPY {np.prod(1 + hold[k]) - 1:+7.1%}")
    order = ["Works", "Protects", "Unproven", "Does not work"]
    print("verdicts:", first, "|", second, "-> counts:", max(first, second, key=order.index))


if __name__ == "__main__":
    main(Path(sys.argv[1]), PLANS[sys.argv[2]])
