"""Phase B: read the calibration. Whole years are resampled, as a year's results move together."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import numpy as np

from trials.log import RESULTS, save

GRADES = ["strong", "promising", "weak", "fail"]


def per_year(rows: list[dict[str, Any]], span: str, value: Callable[[dict[str, Any]], float]
             ) -> dict[int, list[float]]:  # fmt: skip
    out: dict[int, list[float]] = {}
    for r in rows:
        if span in r:
            out.setdefault(r["year"], []).append(value(r[span]))
    return out


MEASURES: dict[str, Callable[[dict[str, Any]], float]] = {
    "made money": lambda x: float(x["return"] > 0),
    "beat holding": lambda x: float(x["return"] > x["bench"]),
    "return minus holding": lambda x: x["return"] - x["bench"],
    "Sharpe minus holding": lambda x: x["sharpe"] - x["bench_sharpe"],
    "worst fall less holding": lambda x: x["fall"] - x["bench_fall"],
}


def gap(a: dict[int, list[float]], b: dict[int, list[float]], seed: int = 4) -> list[float]:
    """Mean of a minus mean of b, with a 95% interval over resampled years."""
    years = sorted(set(a) | set(b))
    pick = np.random.default_rng(seed).integers(0, len(years), size=(4000, len(years)))

    def means(book: dict[int, list[float]]) -> tuple[float, Any]:
        total = np.array([sum(book.get(y, [])) for y in years])
        count = np.array([len(book.get(y, [])) for y in years], dtype=float)
        with np.errstate(invalid="ignore", divide="ignore"):
            return total.sum() / count.sum(), total[pick].sum(1) / count[pick].sum(1)

    (x, xs), (y, ys) = means(a), means(b)
    return [float(x - y), *np.nanpercentile(xs - ys, [2.5, 97.5]).tolist()]


def table(rows: list[dict[str, Any]], label: str) -> dict[str, Any]:
    yes, no = [r for r in rows if r["passed"]], [r for r in rows if not r["passed"]]
    body: dict[str, Any] = {"passed": len(yes), "failed": len(no)}
    print(f"\n{label}: {len(yes)} passed, {len(no)} did not")
    for span in ("1y", "3y"):
        for name, fn in MEASURES.items():
            a, b = per_year(yes, span, fn), per_year(no, span, fn)
            if not a or not b:
                continue
            means = [float(np.mean([x for v in k.values() for x in v])) for k in (a, b)]
            d = gap(a, b)
            body[f"{span} {name}"] = {"passed": means[0], "failed": means[1], "gap": d}
            print(f"  {span} {name:24} {means[0]:+.3f} vs {means[1]:+.3f}  "
                  f"gap {d[0]:+.3f} [{d[1]:+.3f}, {d[2]:+.3f}]")  # fmt: skip
    return body


def same_cell(rows: list[dict[str, Any]]) -> dict[str, list[float]]:
    """Passed minus failed inside the same market and year only. Added after the first reading."""
    out = {}
    for span in ("1y", "3y"):
        for name, fn in MEASURES.items():
            cells: dict[tuple[int, str], tuple[list[float], list[float]]] = {}
            for r in rows:
                if span in r:
                    book = cells.setdefault((r["year"], r["market"]), ([], []))
                    book[not r["passed"]].append(fn(r[span]))
            a: dict[int, list[float]] = {}
            for (year, _), (yes, no) in cells.items():
                if yes and no:
                    a.setdefault(year, []).extend(x - float(np.mean(no)) for x in yes)
            zero = {y: [0.0] for y in a}
            out[f"{span} {name}"] = gap(a, zero)
    return out


def main() -> None:
    rows = json.loads((RESULTS / "b_calibration_2005-2025.json").read_text())
    out = {"all": table(rows, "All markets")}
    for m in dict.fromkeys(r["market"] for r in rows):
        out[m] = table([r for r in rows if r["market"] == m], m)
    for author in ("published", "generated"):
        out[author] = table([r for r in rows if r["author"] == author], author)
    print("\nBy grade, next year:")
    for g in GRADES:
        hit = [r["1y"] for r in rows if r["grade"] == g and "1y" in r]
        if hit:
            out[f"grade {g}"] = {
                k: float(np.mean([f(x) for x in hit])) for k, f in MEASURES.items()
            }
            print(
                f"  {g:10} n={len(hit):5}", {k: round(v, 3) for k, v in out[f"grade {g}"].items()}
            )
    out["same market and year"] = same_cell(rows)
    print("\nInside the same market and year, passed minus failed:")
    for k, v in out["same market and year"].items():
        print(f"  {k:28} {v[0]:+.3f} [{v[1]:+.3f}, {v[2]:+.3f}]")
    checks = {}
    for c in rows[0]["checks"]:
        a = [r["1y"] for r in rows if r["checks"].get(c) and "1y" in r]
        b = [r["1y"] for r in rows if r["checks"].get(c) is False and "1y" in r]
        if a and b:
            f = MEASURES["Sharpe minus holding"]
            checks[c] = [
                len(a),
                len(b),
                float(np.mean([f(x) for x in a]) - np.mean([f(x) for x in b])),
            ]
    print("\nEach check, next year's Sharpe over holding, pass minus fail:", checks)
    same = [(r["judged_sharpe"], r["1y"]["sharpe"]) for r in rows if "1y" in r]
    print("correlation of backtest Sharpe with next year's:", np.corrcoef(np.array(same).T)[0, 1])
    save("b_reading", {**out, "checks": checks})


if __name__ == "__main__":
    main()
