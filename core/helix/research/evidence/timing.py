from __future__ import annotations

from typing import Any

import numpy as np

from helix.research.evidence.constants import Array
from helix.research.evidence.simulate import Run


def timing_test(run: Run, panel: Any, *, draws: int = 1000, seed: int = 11) -> float:
    """P-value for "the same positions, held at random other times, would have done as well"."""
    closes = panel._fill("closes")[:, [panel.sym_to_idx[s] for s in run.symbols]]
    n = len(run.returns)
    rets = closes[-n:] / closes[-n - 1 : -1] - 1.0
    if n < 260 or not np.any(run.weights):
        return 1.0

    def score(weights: Array) -> float:
        pnl = np.einsum("ij,ij->i", weights, rets)
        std = pnl.std()
        return float(pnl.mean() / std) if std > 1e-12 else 0.0

    actual = score(run.weights)
    shifts = np.random.default_rng(seed).integers(21, n - 21, size=draws)
    better = sum(score(np.roll(run.weights, int(k), axis=0)) >= actual for k in shifts)
    return (better + 1) / (draws + 1)
