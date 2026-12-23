from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from helix.research.spec import LearnedRank, StrategySpec

_TUNABLE = {
    "window", "lookback", "skip", "top_k", "stop_loss", "take_profit", "trailing_stop",
    "max_hold_bars", "target_volatility", "vol_window", "multiplier", "min_score", "right",
    "horizon",
}  # fmt: skip


def neighbours(spec: StrategySpec, pct: float = 0.20) -> list[tuple[str, StrategySpec]]:
    """Every valid spec that differs from `spec` by moving one numeric parameter by +/-pct."""
    raw = spec.model_dump(mode="json")
    slow = isinstance(spec.signal, LearnedRank)
    found: list[tuple[str, StrategySpec]] = []

    def visit(node: Any, path: tuple[str | int, ...]) -> None:
        items = node.items() if isinstance(node, dict) else enumerate(node)
        for key, value in items:
            here = (*path, key)
            if isinstance(value, dict | list):
                visit(value, here)
            elif (
                key in _TUNABLE
                and isinstance(value, int | float)
                and not isinstance(value, bool)
                and value != 0
                and not (key == "multiplier" and value == 1.0)
                and not (key == "vol_window" and not _uses_vol(spec))
                and not (slow and key not in {"horizon", "top_k"})
            ):
                for sign in (-1, 1):
                    moved: float
                    if key == "multiplier":  # 0.98 means "2% below": perturb the 2%, not the 98%
                        moved = 1.0 + (value - 1.0) * (1 + sign * pct)
                    elif isinstance(value, int):
                        step = max(1, round(abs(value) * pct))
                        moved = value + sign * step
                    else:
                        moved = value * (1 + sign * pct)
                    clone = json.loads(json.dumps(raw))
                    target = clone
                    for part in here[:-1]:
                        target = target[part]
                    target[here[-1]] = moved
                    try:
                        candidate = StrategySpec.model_validate(clone)
                    except ValidationError:
                        continue
                    label = f"{_label(here)}: {value:g} to {moved:.4g}"
                    found.append((label, candidate))

    visit(raw, ())
    return found


def _uses_vol(spec: StrategySpec) -> bool:
    return spec.sizing.method == "inverse_vol" or spec.sizing.target_volatility is not None


_NAMES = {
    "top_k": "number held",
    "lookback": "look-back days",
    "window": "days",
    "skip": "skipped days",
    "vol_window": "volatility days",
    "multiplier": "buffer",
    "right": "threshold",
    "min_score": "minimum score",
    "max_hold_bars": "longest hold",
}


def _label(path: tuple[str | int, ...]) -> str:
    """Name a setting the way a person would: "sell rule 1 days", "number held"."""
    section = {"entry": "buy rule", "exit": "sell rule", "scores": "momentum", "regime": "filter"}
    prefix = " ".join(section[str(p)] for p in path if str(p) in section)
    number = next((f" {int(p) + 1}" for p in reversed(path) if isinstance(p, int)), "")
    name = _NAMES.get(str(path[-1]), str(path[-1]).replace("_", " "))
    text = f"{prefix}{number} {name}" if prefix else name
    return text[0].upper() + text[1:]
