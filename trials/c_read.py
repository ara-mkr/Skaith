"""Phase C: reads the 60 headline replays with the measures fixed in README.md."""

from __future__ import annotations

import json
from typing import Any

import numpy as np

from trials.analyse import compare, odds_check, one_run
from trials.c_replay import load
from trials.d_settings import arm, matrix
from trials.log import save

TRIALS = 3 + len(matrix())  # three arms and every setting of phase D


def read() -> dict[str, Any]:
    kept = [load(p) for p in arm("app", 60)]
    runs = [r for r in kept if r is not None]
    assert len(runs) == 60, len(runs)
    rows = sorted((one_run(r) for r in runs), key=lambda x: x["start"])

    def col(name: str) -> np.ndarray:
        return np.array([x[name] for x in rows], dtype=float)

    g = col("growth")
    return {
        "verdict_inputs": compare(runs, trials=TRIALS),
        "spaces": {
            "made_money": float((g > 0).mean()),
            "beat_spy": float((g > col("spy_growth")).mean()),
            "beat_mix": float((g > col("mix_growth")).mean()),
            "beat_bills": float((g > col("cash_growth")).mean()),
            "smaller_fall_than_spy": float((col("fall") > col("spy_fall")).mean()),
            "statuses": {s: sum(x["status"] == s for x in rows) for s in {x["status"] for x in rows}},
            "never_funded": sum(x["funded"] == 0 for x in rows),
            "books_broken": int(col("books_broken").sum()),
            "refused": int(col("refused").sum()),
            "medians": {
                n: float(np.median(col(n)))
                for n in ("growth", "spy_growth", "mix_growth", "cash_growth", "fall", "spy_fall",
                          "mix_fall", "sharpe", "volatility", "in_cash", "turnover",
                          "cost_a_year", "months_ahead", "funded")
            },
            "growth_range": [float(x) for x in np.percentile(g, [0, 10, 25, 50, 75, 90, 100])],
        },
        "odds": odds_check(runs),
        "rows": rows,
    }  # fmt: skip


if __name__ == "__main__":
    out = read()
    save("c_app", out)
    shown = {k: v for k, v in out.items() if k != "rows"}
    shown["odds"] = {k: v for k, v in out["odds"].items() if k != "rows"}
    print(json.dumps(shown, indent=1))
    for x in out["rows"]:
        print(x["start"], x["status"], *(f"{x[k]:+.3f}" for k in (
            "growth", "spy_growth", "mix_growth", "fall", "spy_fall", "in_cash", "turnover",
            "cost_a_year")), x["funded"], x["refused"], x["books_broken"])  # fmt: skip
