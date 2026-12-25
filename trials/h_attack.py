"""Phase H: try to break the headline of phase C, in both directions. Uses the 60 finished replays."""

from __future__ import annotations

from typing import Any

import numpy as np

from trials.analyse import (
    average_space,
    bills,
    bootstrap,
    calendar,
    daily,
    fall,
    growth,
    mix,
    sharpe,
)
from trials.c_replay import load
from trials.d_settings import arm
from trials.data import MARKETS
from trials.log import save


def figures(m: np.ndarray) -> dict[str, Any]:
    """Columns: spaces, benchmark, T-bills."""
    g = bootstrap(m, lambda z: growth(z[:, 0]) - growth(z[:, 1]))
    s = bootstrap(m, lambda z: sharpe(z[:, 0], z[:, 2]) - sharpe(z[:, 1], z[:, 2]))
    return {
        "space": growth(m[:, 0]), "bench": growth(m[:, 1]), "growth_gap": g, "sharpe_gap": s,
        "space_fall": fall(m[:, 0]), "bench_fall": fall(m[:, 1]),
    }  # fmt: skip


def main() -> None:
    runs = [r for p in arm("app", 60) if (r := load(p))]
    assert len(runs) == 60
    days, r = average_space(runs)
    spy, rf = np.nan_to_num(daily("SPY")[days]), bills()[days]
    base = np.column_stack([r, spy, rf])
    years = np.array([calendar()[d][:4] for d in days])
    every = [s for m in MARKETS.values() for s in m]
    even = np.nan_to_num(mix(list(MARKETS), int(days[0]), int(days[-1])))[days - days[0]]
    out = {"as reported": figures(base)}
    for n in (5, 20):
        out[f"without SPY's best {n} days"] = figures(base[np.sort(np.argsort(spy)[:-n])])
        out[f"without SPY's worst {n} days"] = figures(base[np.sort(np.argsort(spy)[n:])])
        out[f"without the spaces' best {n} days"] = figures(base[np.sort(np.argsort(r)[:-n])])
    out["against an equal mix of everything"] = figures(np.column_stack([r, even, rf]))
    out["against T-bills"] = figures(np.column_stack([r, rf, rf]))
    out["against 30% SPY and 70% T-bills"] = figures(np.column_stack([r, 0.3 * spy + 0.7 * rf, rf]))
    for name, part in (("even", runs[::2]), ("odd", runs[1::2])):
        at, half = average_space(part)
        out[f"only {name} start dates"] = figures(
            np.column_stack([half, np.nan_to_num(daily("SPY")[at]), bills()[at]]))  # fmt: skip
    skipped = {y: figures(base[years != y]) for y in sorted(set(years))}
    gaps = {y: f["growth_gap"]["value"] for y, f in skipped.items()}
    falls = {y: f["space_fall"] - f["bench_fall"] for y, f in skipped.items()}
    out["leaving out one year"] = {"growth_gap": gaps, "smaller_fall": falls}
    save("h_attack", out)
    print(len(days), "days,", len(set(every)), "symbols")
    for k, f in out.items():
        if "space" not in f:
            continue
        g, s = f["growth_gap"], f["sharpe_gap"]
        print(f"{k:38} {f['space']:+.1%} vs {f['bench']:+.1%} | gap {g['value'] * 100:+.1f} "
              f"[{g['low'] * 100:+.1f}, {g['high'] * 100:+.1f}] | Sharpe {s['value']:+.2f} "
              f"[{s['low']:+.2f}, {s['high']:+.2f}] | falls {f['space_fall']:.0%} "
              f"{f['bench_fall']:.0%}")  # fmt: skip
    print("leaving out one year: gap from", min(gaps, key=gaps.get), round(min(gaps.values()) * 100, 1),
          "to", max(gaps, key=gaps.get), round(max(gaps.values()) * 100, 1), "| smaller fall from",
          min(falls, key=falls.get), round(min(falls.values()) * 100, 1), "to",
          round(max(falls.values()) * 100, 1))  # fmt: skip


if __name__ == "__main__":
    main()
