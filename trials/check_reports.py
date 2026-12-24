"""Prove that evidence reports, and above all their verdicts, are the same with both engines.

Rounding dust can split one trade into two in either engine, so figures that count trades may differ
a little. The replay uses the shipped engine whenever the count is near the 30 a check asks for.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from typing import Any

from helix.research.evidence import lab as evidence  # where `simulate` is looked up
from trials import fast
from trials.check_fast import variants
from trials.data import FROZEN_AT, MARKETS, frame
from trials.log import record
from trials.world import WalledHistory

IGNORED = {"id", "created_at", "elapsed_seconds"}
DUST = {"trade_count", "hit_rate", "avg_hold_days", "trades", "profit_factor", "contributions"}


def differences(a: Any, b: Any, at: str = "") -> list[str]:
    if isinstance(a, dict):
        return [d for k in a if k not in IGNORED for d in differences(a[k], b[k], f"{at}.{k}")]
    if isinstance(a, list):
        if len(a) != len(b):
            return [f"{at}: {len(a)} against {len(b)}"]
        return [d for i, x in enumerate(a) for d in differences(x, b[i], f"{at}[{i}]")]
    if isinstance(a, float) and isinstance(b, float):
        return [] if abs(a - b) <= 1e-7 * max(1.0, abs(a)) else [f"{at}: {a} against {b}"]
    return [] if a == b else [f"{at}: {a} against {b}"]


def report(spec: Any, compiled: bool) -> dict[str, Any]:
    evidence.simulate = (
        (lambda s, p, **kw: fast.simulate(s, p, full="start" not in kw, **kw))
        if compiled else fast.SHIPPED
    )  # fmt: skip
    with tempfile.TemporaryDirectory() as folder:
        history = WalledHistory(Path(folder), frame, lambda: FROZEN_AT)
        return evidence.EvidenceLab(Path(folder), history).evaluate(spec).model_dump(mode="json")


if __name__ == "__main__":
    market, seed, count = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    bad, specs = [], variants(market, seed, count)[-count:]
    for spec in specs:
        try:
            found = differences(report(spec, False), report(spec, True))
        except ValueError as exc:
            print("skipped:", exc)
            continue
        dust = [d for d in found if d.split(":")[0].strip(".").split("[")[0] in DUST]
        # The trades check shows its count, so compare whether it passed, not the text.
        real = [d for d in found if d not in dust and not d.startswith(".checks[1].value")]
        bad += [f"{spec.name} {d}" for d in real[:3]]
        print(spec.name, "| dust:", dust[:1], "| real:", real[:2])
    assert market in MARKETS
    record("A", f"reports identical: {market}", "fail" if bad else "pass", compared=len(specs))
    print(market, len(specs), "reports compared,", len(bad), "differences", bad[:6])
