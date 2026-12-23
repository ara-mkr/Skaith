"""Phase E: read the scores. An AI's ideas against the generator's, same year and same market."""

from __future__ import annotations

import itertools
import json
from collections import Counter
from typing import Any

import numpy as np

from trials.b_read import MEASURES
from trials.e_models import kept, whole
from trials.log import RESULTS, save

Cells = dict[tuple[int, str], list[float]]


def cells(rows: list[dict[str, Any]], span: str, name: str) -> Cells:
    out: Cells = {}
    for r in rows:
        if span in r:
            out.setdefault((r["year"], r["market"]), []).append(MEASURES[name](r[span]))
    return out


def ahead(a: Cells, b: Cells) -> dict[str, Any]:
    """Mean of a minus b inside each shared cell, each cell weighted by how many ideas a had."""
    shared = sorted(set(a) & set(b))
    if not shared:
        return {}
    gaps = np.array([np.mean(a[c]) - np.mean(b[c]) for c in shared])
    size = np.array([len(a[c]) for c in shared], dtype=float)
    pick = np.random.default_rng(6).integers(0, len(shared), size=(4000, len(shared)))
    spread = (gaps[pick] * size[pick]).sum(1) / size[pick].sum(1)
    years = {}
    for y in sorted({c[0] for c in shared}):
        here = [i for i, c in enumerate(shared) if c[0] == y]
        years[y] = float(np.average(gaps[here], weights=size[here]))
    return {
        "gap": float(np.average(gaps, weights=size)),
        "low": float(np.percentile(spread, 2.5)), "high": float(np.percentile(spread, 97.5)),
        "cells": len(shared), "by_year": years,
    }  # fmt: skip


def agreement(model: str) -> dict[str, float]:
    """How alike two blind answers to the same question are: 1 is the same, 0 shares nothing."""
    books: dict[int, list[set[Any]]] = {}
    for r in kept():
        if r["model"] == model and r["mode"] == "blind" and not r["problem"]:
            specs = [s for _, raw in r["specs"] if (s := whole(raw))]
            books.setdefault(r["year"], []).append(
                {(s.signal.kind, tuple(sorted(s.universe))) for s in specs}
                | {s.fingerprint() for s in specs}
            )
    alike, same = [], []
    for answers in books.values():
        for a, b in itertools.combinations(answers, 2):
            for out, kind in ((alike, tuple), (same, str)):
                x, y = ({i for i in s if isinstance(i, kind)} for s in (a, b))
                if x | y:
                    out.append(len(x & y) / len(x | y))
    return {"same kind and symbols": float(np.mean(alike)), "identical": float(np.mean(same))}


def main() -> None:
    rows = json.loads((RESULTS / "e_judged.json").read_text())
    for r in rows:
        r["who"], r["mode"], _ = r["author"].split("|")
    base = [r for r in rows if r["who"] == "generator"]
    out: dict[str, Any] = {}
    groups = {("generator", "none"): base}
    for who, mode in sorted({(r["who"], r["mode"]) for r in rows if r["who"] != "generator"}):
        groups[who, mode] = [r for r in rows if (r["who"], r["mode"]) == (who, mode)]
    for (who, mode), mine in groups.items():
        year = [r["1y"] for r in mine if "1y" in r]
        body: dict[str, Any] = {
            "judged": len(mine), "passed": float(np.mean([r["passed"] for r in mine])),
            "kinds": Counter(r["kind"] for r in mine),
            **{k: float(np.mean([f(x) for x in year])) for k, f in MEASURES.items()},
        }  # fmt: skip
        print(f"\n{who} {mode}:", {k: round(v, 3) if isinstance(v, float) else v
                                   for k, v in body.items()})  # fmt: skip
        if who != "generator":
            for span, name in itertools.product(("1y", "3y"), MEASURES):
                d = ahead(cells(mine, span, name), cells(base, span, name))
                body[f"{span} {name}, minus generator"] = d
                if d:
                    by = {y: round(v, 3) for y, v in d["by_year"].items()}
                    size = f"{d['gap']:+.3f} [{d['low']:+.3f}, {d['high']:+.3f}]"
                    print(f"  {span} {name:24} {size} {by}")
            d = body["1y return minus holding, minus generator"]
            body["adds something"] = (
                bool(d) and d["low"] > 0 and sum(v > 0 for v in d["by_year"].values()) >= 3
            )
            print("  adds something:", body["adds something"])
        out[f"{who} {mode}"] = body
    for who in sorted({w for w, m in groups if m == "blind"}):
        seen, hid = groups.get((who, "open"), []), groups[who, "blind"]
        name = "return minus holding"
        d = ahead(cells(seen, "1y", name), cells(hid, "1y", name))
        out[f"{who} open minus blind"], out[f"{who} agreement"] = d, agreement(who)
        print(
            f"\n{who}: told the names and dates, minus blind:",
            d,
            "| agreement",
            out[f"{who} agreement"],
        )
    save("e_reading", out)


if __name__ == "__main__":
    main()
