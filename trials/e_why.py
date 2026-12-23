"""Phase E, added after the scores were seen: is it skill, or only being more invested?

For the year after the question, each idea's return is split into its share of the market's own
move (beta) and what is left (alpha). It explains the scores and cannot change a rule or a verdict.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import polars as pl

from helix.research.evidence import make_config
from helix.research.spec import StrategySpec
from trials import fast
from trials.b_calibration import ideas
from trials.data import MARKETS, frame
from trials.e_models import YEARS, kept, whole
from trials.e_read import ahead
from trials.log import RESULTS, save
from trials.pool import each
from trials.replay import Panels, _install


def split(
    job: tuple[int, str, list[dict[str, Any]]],
) -> list[tuple[int, str, str, dict[str, float]]]:
    year, market, specs = job
    panels, now, out = Panels(frame, "real"), datetime(year, 12, 31, 23, 0, tzinfo=UTC), []
    _install(panels, seed=year)
    for raw in specs:
        spec = StrategySpec.model_validate(raw)
        bars = pl.concat([frame(s) for s in spec.symbols()]).sort(["event_time", "symbol"])
        panel = panels(bars, make_config(spec))
        run = fast.simulate(spec, panel, start=now)
        n = sum(d <= now + timedelta(days=365.25) for d in run.dates)
        mine, other = np.asarray(run.returns[:n]), np.asarray(run.benchmark[:n])
        beta = float(np.cov(mine, other)[0, 1] / np.var(other, ddof=1))
        alpha = float((mine.mean() - beta * other.mean()) * panel.bars_per_year)
        held = float(np.abs(np.asarray(run.weights)[:n]).sum(1).mean())
        out.append((year, market, spec.fingerprint(), {"beta": beta, "alpha": alpha, "held": held}))
    return out


def main() -> None:
    specs: dict[tuple[int, str], dict[str, dict[str, Any]]] = {}
    for r in kept():
        for market, raw in r["specs"]:
            if (s := whole(raw)) and s.signal.kind != "learned_rank":
                specs.setdefault((r["year"], market), {})[s.fingerprint()] = s.model_dump(
                    mode="json"
                )
    for year in YEARS:
        for market in MARKETS:
            for who, s in ideas(market, year, 24):
                if who == "generated":
                    specs.setdefault((year, market), {})[s.fingerprint()] = s.model_dump(
                        mode="json"
                    )
    rows = [r for r in json.loads((RESULTS / "e_judged.json").read_text()) if "1y" in r]
    judged = {(r["year"], r["market"], r["fingerprint"]) for r in rows}
    jobs = [(y, m, [s for f, s in b.items() if (y, m, f) in judged]) for (y, m), b in specs.items()]
    found = {
        (y, m, f): v for part in each(split, [j for j in jobs if j[2]], 2) for y, m, f, v in part
    }
    out: dict[str, Any] = {}
    for r in rows:
        r |= found[r["year"], r["market"], r["fingerprint"]]
        r["who"], r["mode"], _ = r["author"].split("|")
        r["over"] = r["1y"]["return"] - r["1y"]["bench"]
    for only in ("all", "passed", "rules only", "rotation only"):
        use = [r for r in rows if only == "all" or (only == "passed" and r["passed"])
               or r["kind"] == only.split()[0]]  # fmt: skip
        print("\n==", only)
        for who in ["generator", *sorted({r["who"] for r in rows} - {"generator"})]:
            mine = [r for r in use if r["who"] == who and r["mode"] in ("blind", "none")]
            if not mine:
                continue
            body: dict[str, Any] = {"n": len(mine)}
            for k in ("held", "beta", "alpha", "over"):
                body[k] = float(np.mean([r[k] for r in mine]))
            body["beat holding"] = float(np.mean([r["over"] > 0 for r in mine]))
            if who != "generator":
                for k in ("beta", "alpha", "over"):
                    a: dict[Any, list[float]] = {}
                    b: dict[Any, list[float]] = {}
                    for r in use:
                        book = a if r["who"] == who and r["mode"] == "blind" else b
                        if book is a or r["who"] == "generator":
                            book.setdefault((r["year"], r["market"]), []).append(r[k])
                    body[f"{k}, minus generator"] = ahead(a, b)
            out[f"{only} {who}"] = body
            print(who, {k: round(v, 3) for k, v in body.items() if not isinstance(v, dict)})
            for k, v in body.items():
                if isinstance(v, dict) and v:
                    by = {y: round(x, 3) for y, x in v["by_year"].items()}
                    print(f"    {k:24} {v['gap']:+.3f} [{v['low']:+.3f}, {v['high']:+.3f}] {by}")
    save("e_why", out)


if __name__ == "__main__":
    main()
