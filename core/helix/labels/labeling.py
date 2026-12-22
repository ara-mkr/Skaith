"""Forward return, triple-barrier, and meta-labeling (Lopez de Prado)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt


@dataclass(frozen=True, slots=True)
class BarrierEvent:
    """Single triple-barrier labeling outcome."""

    entry_index: int
    touch_index: int
    label: int  # +1 upper hit, -1 lower hit, 0 vertical barrier
    realized_return: float


def forward_returns(closes: npt.NDArray[np.float64], horizon: int) -> npt.NDArray[np.float64]:
    """Compute forward returns `closes[t + horizon] / closes[t] - 1` (NaN at tail)."""
    n = closes.size
    out = np.full(n, np.nan, dtype=np.float64)
    if horizon <= 0 or horizon >= n:
        return out
    out[:-horizon] = closes[horizon:] / closes[:-horizon] - 1.0
    return out


def triple_barrier_labels(
    closes: npt.NDArray[np.float64],
    *,
    max_holding_bars: int = 10,
    pt_mult: float = 2.0,
    sl_mult: float = 2.0,
    vol_window: int = 20,
    min_vol: float = 0.005,
) -> list[BarrierEvent]:
    """Label each bar using dynamic volatility-scaled upper, lower, and vertical barriers."""
    n = int(closes.size)
    events: list[BarrierEvent] = []
    if n <= max(vol_window, 2) + 1:
        return events

    log_rets = np.diff(np.log(np.maximum(closes, 1e-12)))
    for t in range(vol_window, n - 1):
        entry = float(closes[t])
        if entry <= 0.0:
            continue
        vol = max(min_vol, float(np.std(log_rets[t - vol_window : t], ddof=1)))
        upper = entry * (1.0 + pt_mult * vol)
        lower = entry * (1.0 - sl_mult * vol)
        end_t = min(n - 1, t + max_holding_bars)

        label = 0
        touch_t = end_t
        for step in range(t + 1, end_t + 1):
            px = float(closes[step])
            if px >= upper:
                label = 1
                touch_t = step
                break
            if px <= lower:
                label = -1
                touch_t = step
                break
        realized = float(closes[touch_t] / entry - 1.0)
        events.append(
            BarrierEvent(
                entry_index=t,
                touch_index=touch_t,
                label=label,
                realized_return=realized,
            )
        )
    return events


def meta_labels(
    events: list[BarrierEvent],
    primary_sides: dict[int, int],
) -> list[tuple[BarrierEvent, int]]:
    """Convert triple-barrier events + primary signal side (+1/-1) into binary meta-labels.

    Returns 1 if taking the primary signal earned positive return, else 0.
    """
    out: list[tuple[BarrierEvent, int]] = []
    for ev in events:
        side = primary_sides.get(ev.entry_index, 0)
        if side == 0:
            continue
        y = 1 if (side * ev.realized_return) > 0.0 else 0
        out.append((ev, y))
    return out
