"""Phase D and the stress runs, read with the same measures as phase C."""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from typing import Any

import numpy as np

from trials.analyse import (
    average_space,
    bills,
    bootstrap,
    calendar,
    daily,
    growth,
    measures,
    one_run,
    sharpe,
)
from trials.c_replay import load
from trials.d_settings import QUEUE, arm, matrix
from trials.log import save


def settings() -> dict[str, Any]:
    rows, missing = [], []
    for plan in matrix():
        run = load(plan)
        if run is None:
            missing.append(str(plan))
            continue
        x = one_run(run)
        yardstick = "BTC/USD" if plan.markets == ["crypto"] else "SPY"
        if yardstick == "BTC/USD":  # coins only: the plan's yardstick is Bitcoin
            at = calendar().index(run["days"][0])
            x["spy_growth"] = growth(np.nan_to_num(daily(yardstick)[at : at + len(run["days"])]))
        rows.append({
            **{k: x[k] for k in ("start", "status", "growth", "fall", "spy_growth", "spy_fall",
                                 "mix_growth", "in_cash", "funded", "refused", "cost_a_year",
                                 "sharpe")},
            "style": plan.style, "capital": plan.capital, "floor": plan.floor,
            "markets": "+".join(plan.markets), "yardstick": yardstick,
            "failed_rounds": len(run.get("failed_rounds", [])), "end_reason": run["end_reason"],
        })  # fmt: skip
    by: dict[str, Any] = {}
    for name in ("style", "capital", "floor", "markets"):
        groups = defaultdict(list)
        for r in rows:
            groups[str(r[name])].append(r)
        by[name] = {
            k: {"runs": len(g), "growth": float(np.median([r["growth"] for r in g])),
                "yardstick": float(np.median([r["spy_growth"] for r in g])),
                "behind": float(np.median([r["growth"] - r["spy_growth"] for r in g])),
                "won": sum(r["growth"] > r["spy_growth"] for r in g),
                "worst_fall": min(r["fall"] for r in g),
                "dead": sum(r["status"] == "dead" for r in g),
                "never_funded": sum(r["funded"] == 0 for r in g),
                "refused": sum(r["refused"] for r in g)}
            for k, g in groups.items()
        }  # fmt: skip
    return {"missing": missing, "runs": len(rows),
            "won": sum(r["growth"] > r["spy_growth"] for r in rows), "by": by, "rows": rows}  # fmt: skip


def against_app(name: str) -> dict[str, Any] | None:
    """A stress or comparison arm against the app on the same dates only."""
    plans = QUEUE[name]()[1]
    base = {p.start: p for p in arm("app", 60)}
    pairs = [(load(p), load(base[p.start])) for p in plans]
    pairs = [(a, b) for a, b in pairs if a and b]
    if len(pairs) < len(plans):
        return None
    days, other = average_space([a for a, _ in pairs])
    _, app = average_space([b for _, b in pairs])
    spy, rf = np.nan_to_num(daily("SPY")[days]), bills()[days]
    m = np.column_stack([other, app, spy, rf])
    return {
        "runs": len(pairs), name: measures(other, rf), "app": measures(app, rf),
        "spy": measures(spy, rf),
        "growth_minus_app": bootstrap(m, lambda x: growth(x[:, 0]) - growth(x[:, 1])),
        "sharpe_minus_app": bootstrap(
            m, lambda x: sharpe(x[:, 0], x[:, 3]) - sharpe(x[:, 1], x[:, 3])),
        "growth_minus_spy": bootstrap(m, lambda x: growth(x[:, 0]) - growth(x[:, 2])),
        "better_than_app": sum(a["value"][-1] > b["value"][-1] for a, b in pairs),
    }  # fmt: skip


if __name__ == "__main__":
    out = settings()
    save("d_settings", out)
    print("missing", out["missing"], "runs", out["runs"], "won", out["won"])
    for name, groups in out["by"].items():
        print("--", name)
        for k, g in groups.items():
            print(f"{k:38s}", {a: round(b, 3) for a, b in g.items()})
    for r in out["rows"]:
        print(r["start"], r["style"], r["capital"], r["floor"], r["markets"], r["status"],
              *(f"{r[k]:+.3f}" for k in ("growth", "spy_growth", "fall", "in_cash")),
              r["funded"], r["refused"], r["failed_rounds"], r["end_reason"])  # fmt: skip
    for name in sys.argv[1:] or ("costs2", "late", "costs4", "random", "no_checks"):
        res = against_app(name)
        print("==", name, "not finished" if res is None else json.dumps(res, indent=1))
        if res is not None:
            save(f"d_{name}", res)
