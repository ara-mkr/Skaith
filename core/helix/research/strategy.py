"""Interpreter turning a `StrategySpec` into target weights, one closed bar at a time."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

from helix.domain.trading import Signal
from helix.research.spec import (
    Allocation,
    Condition,
    LearnedRank,
    Operand,
    Rotation,
    Rules,
    StrategySpec,
    TrendSwitch,
)

Array = npt.NDArray[np.float64]


class FeatureView(Protocol):
    """Point-in-time view. `ago` counts closed bars back from `as_of` and can never be negative."""

    @property
    def symbols(self) -> list[str]: ...

    def feature(self, name: str, window: int, *, as_of: datetime, ago: int = 0) -> Array: ...

    def learned_scores(
        self, params: LearnedRank, symbols: list[str], *, as_of: datetime
    ) -> Array: ...

    def previous_time(self) -> datetime | None: ...


@dataclass(slots=True)
class Holding:
    """What the exit rules need to remember about an open position."""

    entry_close: float
    peak_close: float
    bars_held: int = 0


@dataclass(slots=True)
class StrategyState:
    """Serializable memory carried between bars (and across app restarts on the paper desk)."""

    holdings: dict[str, Holding] = field(default_factory=dict)
    targets: dict[str, float] = field(default_factory=dict)
    blocked: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> StrategyState:
        return cls(
            holdings={k: Holding(**v) for k, v in raw.get("holdings", {}).items()},
            targets={k: float(v) for k, v in raw.get("targets", {}).items()},
            blocked=list(raw.get("blocked", [])),
        )


@dataclass(frozen=True, slots=True)
class Decision:
    """Target weights for the next open, with the reason for every change."""

    targets: dict[str, float]
    reasons: dict[str, str]
    rebalanced: bool


class SpecStrategy:
    """Runs a validated spec. Implements the shared `Strategy` protocol."""

    def __init__(self, spec: StrategySpec) -> None:
        self.spec = spec
        self.name = spec.name
        self.state = StrategyState()
        self.weight_log: list[tuple[datetime, dict[str, float]]] = []

    def warmup_bars(self) -> int:
        """Longest history any rule needs before its first decision."""
        spec, need = self.spec, [2]

        def add(cond: Condition) -> None:
            for side in (cond.left, cond.right):
                if isinstance(side, Operand):
                    # Recursive averages need extra bars before the seed stops mattering.
                    factor = 4 if side.indicator in {"ema", "rsi"} else 1
                    need.append((side.window or 1) * factor + 2)

        sig = spec.signal
        if isinstance(sig, Rules):
            for c in [*sig.entry, *sig.exit]:
                add(c)
        elif isinstance(sig, Rotation):
            need.append(max(m.lookback for m in sig.scores) + sig.skip + 1)
        elif isinstance(sig, TrendSwitch):
            need.append(sig.window + 2)
        elif isinstance(sig, LearnedRank):
            need.append(sig.train_bars + sig.horizon + 253)
        if spec.regime:
            for c in spec.regime.conditions:
                add(c)
        if spec.sizing.method == "inverse_vol" or spec.sizing.target_volatility is not None:
            need.append(spec.sizing.vol_window + 2)
        return max(need)

    # -- signal evaluation -------------------------------------------------------------------

    @staticmethod
    def _operand(view: FeatureView, side: Operand | float, now: datetime, ago: int) -> Array:
        if isinstance(side, Operand):
            row = view.feature(side.indicator, side.window or 0, as_of=now, ago=ago)
            return row * side.multiplier
        return np.full(len(view.symbols), side)

    def _holds(self, view: FeatureView, cond: Condition, now: datetime) -> npt.NDArray[np.bool_]:
        """Vectorized truth value per symbol. Unknown (NaN) inputs are never true."""
        left, right = (
            self._operand(view, cond.left, now, 0),
            self._operand(view, cond.right, now, 0),
        )
        with np.errstate(invalid="ignore"):
            up, down = left > right, left < right
            if cond.op == "above":
                return up
            if cond.op == "below":
                return down
            p_left = self._operand(view, cond.left, now, 1)
            p_right = self._operand(view, cond.right, now, 1)
            if cond.op == "crosses_above":
                return up & (p_left <= p_right)
            return down & (p_left >= p_right)

    def _selected(self, view: FeatureView, now: datetime) -> tuple[list[str], dict[str, str]]:
        """Symbols the signal wants to hold right now, best first."""
        spec, sig = self.spec, self.spec.signal
        pos = {s: i for i, s in enumerate(view.symbols)}
        price = view.feature("price", 0, as_of=now)
        live = [s for s in spec.universe if s in pos and np.isfinite(price[pos[s]])]
        reasons: dict[str, str] = {}

        if isinstance(sig, Allocation):
            return live, {s: "always held" for s in live}

        if isinstance(sig, TrendSwitch):
            hold, refuge = spec.universe
            line = view.feature("sma", sig.window, as_of=now)[pos[hold]]
            if not np.isfinite(line):
                return [], {}
            up = bool(price[pos[hold]] > line)
            why = f"{hold} is {'above' if up else 'below'} its {sig.window}-day average"
            return [s for s in live if s == (hold if up else refuge)], {hold: why, refuge: why}

        if isinstance(sig, Rules):
            enter = np.logical_and.reduce([self._holds(view, c, now) for c in sig.entry])
            leave_rows = [self._holds(view, c, now) for c in sig.exit]
            leave = np.logical_or.reduce(leave_rows) if leave_rows else ~enter
            chosen: list[str] = []
            for s in live:
                i = pos[s]
                held = s in self.state.holdings
                if s in self.state.blocked and not enter[i]:
                    self.state.blocked.remove(s)
                if held and leave[i]:
                    hit = [
                        c.describe() for c, row in zip(sig.exit, leave_rows, strict=True) if row[i]
                    ]
                    reasons[s] = " or ".join(hit) or "buy conditions no longer hold"
                elif held or (enter[i] and not leave[i] and s not in self.state.blocked):
                    chosen.append(s)
                    if not held:
                        reasons[s] = " and ".join(c.describe() for c in sig.entry)
            return chosen, reasons

        if isinstance(sig, Rotation):
            score = np.zeros(len(view.symbols))
            for m in sig.scores:
                score = score + m.weight * view.feature("roc", m.lookback, as_of=now, ago=sig.skip)
            score = score / sum(m.weight for m in sig.scores)
            floor = -np.inf if sig.min_score is None else sig.min_score
            top_k, label = sig.top_k, "momentum"
        else:
            score = view.learned_scores(sig, spec.universe, as_of=now)
            floor, top_k, label = -np.inf, sig.top_k, "model score"

        ranked = sorted(
            (s for s in live if np.isfinite(score[pos[s]])), key=lambda s: (-score[pos[s]], s)
        )
        picks = [s for s in ranked[:top_k] if score[pos[s]] > floor]
        for rank, s in enumerate(ranked, start=1):
            fmt = f"{score[pos[s]]:+.1%}" if label == "momentum" else f"{score[pos[s]]:+.3f}"
            reasons[s] = f"ranked {rank} of {len(ranked)} by {label} ({fmt})"
        return picks, reasons

    def _sized(self, view: FeatureView, now: datetime, chosen: list[str]) -> dict[str, float]:
        """Turn selected symbols into weights that respect every cap. Never exceeds max_gross."""
        if not chosen:
            return {}
        sz, sig = self.spec.sizing, self.spec.signal
        pos = {s: i for i, s in enumerate(view.symbols)}
        vol = view.feature("volatility", sz.vol_window, as_of=now)
        # Rules get one slot per universe member, so one lone signal does not take the whole book.
        slots = (
            len(self.spec.universe)
            if isinstance(sig, Rules)
            else sig.top_k
            if isinstance(sig, Rotation | LearnedRank)
            else len(chosen)
        )
        if sz.method == "inverse_vol":
            usable = [s for s in chosen if np.isfinite(vol[pos[s]]) and vol[pos[s]] > 1e-6]
            inv = {s: 1.0 / vol[pos[s]] for s in usable}
            total = sum(inv.values())
            share = len(usable) / max(slots, len(usable), 1)
            weights = {s: share * v / total for s, v in inv.items()} if total else {}
        else:
            weights = {s: 1.0 / max(slots, len(chosen)) for s in chosen}
        weights = {s: min(w * sz.max_gross, sz.max_weight) for s, w in weights.items()}
        if sz.target_volatility is not None:
            # Assumes perfect correlation, which overstates risk and so errs towards smaller size.
            est = sum(w * vol[pos[s]] for s, w in weights.items())
            if np.isfinite(est) and est > sz.target_volatility:
                weights = {s: w * sz.target_volatility / est for s, w in weights.items()}
            elif not np.isfinite(est):
                return {}
        return {s: float(w) for s, w in weights.items() if w > 1e-4}

    def _is_review_bar(self, now: datetime, previous: datetime | None) -> bool:
        if previous is None or self.spec.rebalance == "daily":
            return True
        if self.spec.rebalance == "weekly":
            return now.isocalendar()[:2] != previous.isocalendar()[:2]
        return (now.year, now.month) != (previous.year, previous.month)

    def decide(self, view: FeatureView, now: datetime, *, force_review: bool = False) -> Decision:
        """Decide target weights from bars closed at or before `now`, and update the state."""
        spec, state = self.spec, self.state
        pos = {s: i for i, s in enumerate(view.symbols)}
        price = view.feature("price", 0, as_of=now)
        # Start only once the whole universe is listed.
        if not all(np.isfinite(price[pos[s]]) for s in spec.symbols()):
            return Decision(targets={}, reasons={}, rebalanced=False)
        targets = dict(state.targets)
        reasons: dict[str, str] = {}

        # 1) Protective exits run on every bar, whatever the review schedule.
        for sym, h in list(state.holdings.items()):
            px = float(price[pos[sym]])
            if not np.isfinite(px):
                continue
            h.bars_held += 1
            h.peak_close = max(h.peak_close, px)
            ex, why = spec.exits, ""
            if ex.stop_loss is not None and px <= h.entry_close * (1 - ex.stop_loss):
                why = f"stop loss: {px / h.entry_close - 1:+.1%} from entry"
            elif ex.trailing_stop is not None and px <= h.peak_close * (1 - ex.trailing_stop):
                why = f"trailing stop: {px / h.peak_close - 1:+.1%} from peak"
            elif ex.take_profit is not None and px >= h.entry_close * (1 + ex.take_profit):
                why = f"take profit: {px / h.entry_close - 1:+.1%}"
            elif ex.max_hold_bars is not None and h.bars_held >= ex.max_hold_bars:
                why = f"held {h.bars_held} bars"
            if why:
                targets.pop(sym, None)
                reasons[sym] = why
                # Wait for the entry signal to reset before buying the same thing straight back.
                if sym not in state.blocked:
                    state.blocked.append(sym)

        # 2) Regime filter overrides everything.
        risk_on = True
        if spec.regime:
            i = pos[spec.regime.symbol]
            risk_on = all(bool(self._holds(view, c, now)[i]) for c in spec.regime.conditions)

        review = force_review or self._is_review_bar(now, view.previous_time())
        if not risk_on:
            for sym in targets:
                reasons[sym] = f"risk-off: {spec.regime.symbol if spec.regime else ''} filter"
            targets = {}
        elif review:
            stopped = set(reasons)
            chosen, why_all = self._selected(view, now)
            wanted = [
                s for s in chosen if s not in stopped and (s not in state.blocked or s in targets)
            ]
            if not isinstance(spec.signal, Rules):
                state.blocked = [s for s in state.blocked if s in stopped]
            fresh = self._sized(view, now, wanted)
            for sym in set(targets) | set(fresh):
                if (sym in fresh) != (sym in targets):
                    reasons.setdefault(sym, why_all.get(sym, "no longer selected"))
                elif abs(fresh[sym] - targets[sym]) >= spec.min_trade:
                    reasons.setdefault(sym, "resized")
            targets = fresh

        for sym in list(state.holdings):
            if sym not in targets:
                del state.holdings[sym]
        for sym in targets:
            if sym not in state.holdings:
                px = float(price[pos[sym]])
                state.holdings[sym] = Holding(entry_close=px, peak_close=px)
        state.targets = targets
        return Decision(targets=dict(targets), reasons=reasons, rebalanced=review)

    # -- backtest adapter --------------------------------------------------------------------

    def on_bar(self, ctx: Any, bars: Any) -> list[Signal]:
        """Backtest entry point: decide, then hand targets to the engine."""
        before = dict(self.state.targets)
        decision = self.decide(ctx.data, ctx.now)
        self.weight_log.append((ctx.now, decision.targets))
        if decision.rebalanced or decision.targets != before:
            ctx.submit_targets(
                decision.targets, min_trade=self.spec.min_trade, strategy_name=self.name
            )
        return [
            Signal(
                symbol=sym,
                timestamp=ctx.now,
                strength=decision.targets.get(sym, 0.0),
                strategy_name=self.name,
                target_weight=decision.targets.get(sym, 0.0),
                metadata={"reason": why},
            )
            for sym, why in decision.reasons.items()
            if (sym in decision.targets) != (sym in before)
        ]
