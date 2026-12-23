"""Phase C, looked at AFTER the first results. None of this can change the verdict.

`python -m trials.c_extra` explains the gap; `... cash` re-runs the replays whose books dipped below zero.
"""

from __future__ import annotations

import json
import sys
from collections import Counter

import numpy as np

from trials.analyse import (
    average_space,
    bills,
    bootstrap,
    daily,
    fall,
    growth,
    measures,
    returns_of,
    sharpe,
)
from trials.c_replay import load
from trials.d_settings import arm
from trials.log import save
from trials.replay import Replay


def explain() -> None:
    runs = [r for r in map(load, arm("app", 60)) if r]
    paid = []
    for run in runs:  # the same runs, with idle cash earning T-bills
        first, r = returns_of(run)
        held = np.array([0.0, *run["invested"]])[: len(r)]
        held = np.concatenate([held, np.zeros(len(r) - len(held))])
        r2 = r + (1 - held) * bills()[first : first + len(r)]
        v = run["plan"]["capital"] * np.cumprod(1 + r2)
        paid.append({**run, "value": list(v)})
    days, r = average_space(runs)
    _, r2 = average_space(paid)
    b, rf = np.nan_to_num(daily("SPY")[days]), bills()[days]
    share = float((r.std() / b.std()))
    calm = share * b + (1 - share) * rf  # SPY and T-bills, mixed to the same daily risk
    both = np.column_stack([r2, b, rf])
    kinds: Counter[str] = Counter()
    ends: Counter[str] = Counter()
    for run in runs:
        for s in run["sleeves"]:
            kinds[s["name"].split(",")[0].split(":")[0]] += 1
            ends[s["reason"].split("(")[0].split(" to ")[0][:40] or "still running"] += 1
    out = {
        "as_shipped": measures(r, rf),
        "idle_cash_earns_bills": measures(r2, rf),
        "excess_sharpe_if_cash_earns": bootstrap(
            both, lambda m: sharpe(m[:, 0], m[:, 2]) - sharpe(m[:, 1], m[:, 2])
        ),
        "excess_growth_if_cash_earns": bootstrap(both, lambda m: growth(m[:, 0]) - growth(m[:, 1])),
        "spy_share_for_same_risk": share,
        "spy_and_bills_same_risk": {"growth": growth(calm), "fall": fall(calm)},
        "bills_alone": growth(rf),
        "funded_kinds": kinds.most_common(),
        "how_they_ended": ends.most_common(),
    }
    save("c_extra", out)
    print(json.dumps(out, indent=1))


def cash() -> None:
    lows = {}
    for plan in arm("app", 60):
        kept = load(plan)
        if not kept or not kept["books_broken"]:
            continue
        r = Replay(plan)
        low = {"pot": 0.0, "strategy": 0.0}
        tick = r.desk.tick

        def watched(r: Replay = r, low: dict[str, float] = low, tick: object = tick) -> None:
            tick()  # type: ignore[operator]
            for m in r.keeper._missions.values():
                low["pot"] = min(low["pot"], m.cash)
                for s in m.sleeves:
                    low["strategy"] = min(low["strategy"], r.desk._spaces[s.space_id].cash)

        r.desk.tick = watched  # type: ignore[method-assign]
        out = r.run()
        lows[str(plan.start)] = {**low, "same_result": out["value"] == kept["value"]}
        print(plan.start, lows[str(plan.start)], flush=True)
        save("c_lowest_cash", lows)


if __name__ == "__main__":
    cash() if sys.argv[1:] == ["cash"] else explain()
