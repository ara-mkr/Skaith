"""Rule 19: what did the buy-back bug (PR 42) cost? The same 30 dates with and without the fix."""

from __future__ import annotations

import gzip
import json

import numpy as np

from trials.analyse import average_space, bills, bootstrap, daily, growth, measures, one_run, sharpe
from trials.c_replay import key, load
from trials.d_settings import arm
from trials.log import save
from trials.pool import RUNS


def main() -> None:
    plans = arm("app", 30)
    old = [load(p) for p in plans]
    new = [
        json.loads(gzip.decompress((RUNS / "fix42" / f"{key(p)}.json.gz").read_bytes()))
        for p in plans
    ]
    assert all(old)
    days, a = average_space(new)
    _, b = average_space([r for r in old if r])
    spy, rf = np.nan_to_num(daily("SPY")[days]), bills()[days]
    m = np.column_stack([a, b, spy, rf])
    x, y = [one_run(r) for r in new], [one_run(r) for r in old if r]
    gaps = [i["growth"] - j["growth"] for i, j in zip(x, y, strict=True)]
    out = {
        "runs": len(new), "fixed": measures(a, rf), "app": measures(b, rf), "spy": measures(spy, rf),
        "growth_minus_app": bootstrap(m, lambda z: growth(z[:, 0]) - growth(z[:, 1])),
        "sharpe_minus_app": bootstrap(
            m, lambda z: sharpe(z[:, 0], z[:, 3]) - sharpe(z[:, 1], z[:, 3])),
        "growth_minus_spy": bootstrap(m, lambda z: growth(z[:, 0]) - growth(z[:, 2])),
        "sharpe_minus_spy": bootstrap(
            m, lambda z: sharpe(z[:, 0], z[:, 3]) - sharpe(z[:, 2], z[:, 3])),
        "changed": sum(abs(g) > 1e-6 for g in gaps), "better": sum(g > 1e-6 for g in gaps),
        "worse": sum(g < -1e-6 for g in gaps), "gaps": gaps,
        "beat_spy": [sum(r["growth"] > r["spy_growth"] for r in s) for s in (x, y)],
    }  # fmt: skip
    save("c_fixed", out)
    print(json.dumps({k: v for k, v in out.items() if k != "gaps"}, indent=1))
    print("gaps in points a year:", np.round(np.array(sorted(gaps)) * 100, 1))


if __name__ == "__main__":
    main()
