"""Declarative, validated strategy specification."""

from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from helix.data.history import is_crypto, normalize_symbol
from helix.features.panel import NEEDS_WINDOW, PRICE_LEVEL, IndicatorName

MAX_WINDOW = 400


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Operand(_Strict):
    """An indicator, optionally multiplied (e.g. 1.02 x 200-day average)."""

    indicator: IndicatorName
    window: int | None = Field(default=None, ge=2, le=MAX_WINDOW)
    multiplier: float = Field(default=1.0, gt=0.0, le=10.0)

    @model_validator(mode="after")
    def _window_matches(self) -> Operand:
        needs = self.indicator in NEEDS_WINDOW
        if needs and self.window is None:
            raise ValueError(f"{self.indicator} needs a window")
        if not needs and self.window is not None:
            raise ValueError(f"{self.indicator} does not take a window")
        return self

    def describe(self) -> str:
        w = self.window
        names = {
            "price": "price",
            "sma": f"its {w}-day average",
            "ema": f"its {w}-day exponential average",
            "highest": f"its previous {w}-day high",
            "lowest": f"its previous {w}-day low",
            "rsi": f"RSI({w})",
            "zscore": f"{w}-day z-score",
            "roc": f"{w}-day return",
            "volatility": f"{w}-day volatility",
            "atr_pct": f"ATR({w}) as % of price",
            "ibs": "position in the day's range",
            "drawdown": f"drop from {w}-day high",
            "volume_ratio": f"volume vs {w}-day average",
        }
        base = names[self.indicator]
        if self.multiplier == 1.0:
            return base
        gap = self.multiplier - 1.0
        return f"a line {abs(gap) * 100:.3g}% {'above' if gap > 0 else 'below'} {base}"


class Condition(_Strict):
    """`left op right`, where right is another indicator or a plain number."""

    left: Operand
    op: Literal["above", "below", "crosses_above", "crosses_below"]
    right: Operand | float

    @model_validator(mode="after")
    def _same_units(self) -> Condition:
        left_price = self.left.indicator in PRICE_LEVEL
        if isinstance(self.right, Operand):
            if left_price != (self.right.indicator in PRICE_LEVEL):
                raise ValueError("Cannot compare a price level with a ratio-type indicator")
        elif left_price:
            raise ValueError(
                "A price level must be compared with another price level, not a fixed number"
            )
        return self

    def describe(self) -> str:
        left, right = self.left.describe(), self.right
        verb = self.op.replace("_", " ") if "cross" in self.op else f"is {self.op}"
        if not isinstance(right, Operand):
            return f"{left} {verb} {right:g}"
        gap = right.multiplier - 1.0
        if (self.op == "below" and gap < 0) or (self.op == "above" and gap > 0):
            plain = right.model_copy(update={"multiplier": 1.0}).describe()
            return f"{left} is more than {abs(gap) * 100:.3g}% {self.op} {plain}"
        return f"{left} {verb} {right.describe()}"


class Momentum(_Strict):
    lookback: int = Field(ge=5, le=MAX_WINDOW)
    weight: float = Field(default=1.0, gt=0.0, le=10.0)


class Rules(_Strict):
    """Per-symbol entry (all must hold) and exit (any triggers)."""

    kind: Literal["rules"] = "rules"
    entry: list[Condition] = Field(min_length=1, max_length=6)
    exit: list[Condition] = Field(default_factory=list, max_length=6)


class Rotation(_Strict):
    """Hold the strongest `top_k` symbols by blended momentum."""

    kind: Literal["rotation"] = "rotation"
    scores: list[Momentum] = Field(min_length=1, max_length=5)
    skip: int = Field(default=0, ge=0, le=60)
    top_k: int = Field(ge=1, le=20)
    min_score: float | None = Field(
        default=0.0, description="Absolute-momentum floor; null disables it"
    )


class Allocation(_Strict):
    """Always hold the whole universe, weighted by the sizing method."""

    kind: Literal["allocation"] = "allocation"


class TrendSwitch(_Strict):
    """Hold the first symbol while it is above its average, and the second one while it is not."""

    kind: Literal["trend_switch"] = "trend_switch"
    window: int = Field(default=200, ge=20, le=MAX_WINDOW)


class LearnedRank(_Strict):
    """Gradient-boosted trees rank symbols by expected relative return, retrained walk-forward."""

    kind: Literal["learned_rank"] = "learned_rank"
    horizon: int = Field(default=21, ge=5, le=63)
    top_k: int = Field(default=3, ge=1, le=20)
    train_bars: int = Field(default=1260, ge=500, le=5000)
    retrain_every: int = Field(default=126, ge=21, le=504)


class Sizing(_Strict):
    method: Literal["equal", "inverse_vol"] = "equal"
    max_weight: float = Field(default=1.0, gt=0.0, le=1.0)
    max_gross: float = Field(default=1.0, gt=0.0, le=1.0, description="No leverage: 1.0 is the cap")
    target_volatility: float | None = Field(default=None, gt=0.01, le=1.0)
    vol_window: int = Field(default=20, ge=5, le=252)


class Exits(_Strict):
    """Checked on the daily close; the exit fills at the next open."""

    stop_loss: float | None = Field(default=None, gt=0.0, lt=1.0)
    take_profit: float | None = Field(default=None, gt=0.0, le=5.0)
    trailing_stop: float | None = Field(default=None, gt=0.0, lt=1.0)
    max_hold_bars: int | None = Field(default=None, ge=1, le=1000)


class RegimeFilter(_Strict):
    """Stay in cash unless every condition holds on `symbol`."""

    symbol: str
    conditions: list[Condition] = Field(min_length=1, max_length=4)

    @field_validator("symbol")
    @classmethod
    def _symbol(cls, v: str) -> str:
        return normalize_symbol(v)


class StrategySpec(_Strict):
    """Complete description of a long-only, unlevered, daily-bar strategy."""

    name: str = Field(min_length=3, max_length=80)
    thesis: str = Field(default="", max_length=800)
    universe: list[str] = Field(min_length=1, max_length=30)
    benchmark: str
    signal: Rules | Rotation | Allocation | TrendSwitch | LearnedRank = Field(discriminator="kind")
    sizing: Sizing = Field(default_factory=Sizing)
    exits: Exits = Field(default_factory=Exits)
    regime: RegimeFilter | None = None
    rebalance: Literal["daily", "weekly", "monthly"] = "daily"
    min_trade: float = Field(
        default=0.02, ge=0.0, le=0.2, description="Ignore weight changes smaller than this"
    )

    @field_validator("universe")
    @classmethod
    def _universe(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(normalize_symbol(s) for s in v))

    @field_validator("benchmark")
    @classmethod
    def _benchmark(cls, v: str) -> str:
        return normalize_symbol(v)

    @model_validator(mode="after")
    def _consistent(self) -> StrategySpec:
        if len({is_crypto(s) for s in self.symbols()}) > 1:
            raise ValueError("Crypto and stocks trade on different calendars; use one or the other")
        top_k = getattr(self.signal, "top_k", None)
        if top_k is not None and top_k >= len(self.universe) and len(self.universe) > 1:
            raise ValueError("top_k must be smaller than the universe, or nothing is being chosen")
        if isinstance(self.signal, TrendSwitch) and len(self.universe) != 2:
            raise ValueError("A trend switch needs two symbols: what to hold, and the refuge")
        if isinstance(self.signal, LearnedRank) and len(self.universe) < 5:
            raise ValueError("Ranking needs at least 5 symbols to compare")
        return self

    @property
    def crypto(self) -> bool:
        return is_crypto(self.universe[0])

    def symbols(self) -> list[str]:
        """Everything that must be loaded: traded symbols, benchmark and regime symbol."""
        extra = [self.benchmark] + ([self.regime.symbol] if self.regime else [])
        return list(dict.fromkeys([*self.universe, *extra]))

    def fingerprint(self) -> str:
        """Identity of the trading logic. Renaming a strategy does not make it a new idea."""
        logic = self.model_dump(mode="json", exclude={"name", "thesis"})
        return hashlib.sha256(json.dumps(logic, sort_keys=True).encode()).hexdigest()[:16]

    def family(self) -> str:
        """Every idea tried on the same symbols counts as an attempt against the same data."""
        key = ",".join(sorted(self.universe))
        return f"u-{hashlib.sha256(key.encode()).hexdigest()[:12]}"

    def describe(self) -> list[str]:
        """Plain-English rules, generated from the spec so they can never disagree with it."""
        out: list[str] = []
        sig = self.signal
        names = ", ".join(self.universe)
        if isinstance(sig, Rules):
            out.append(f"Trade {names}.")
            out.append("Buy when " + " and ".join(c.describe() for c in sig.entry) + ".")
            if sig.exit:
                out.append("Sell when " + " or ".join(c.describe() for c in sig.exit) + ".")
            else:
                out.append("Sell when the buy conditions stop holding.")
        elif isinstance(sig, Rotation):
            looks = ", ".join(f"{m.lookback}-day" for m in sig.scores)
            skip = f", skipping the latest {sig.skip} days" if sig.skip else ""
            out.append(f"Rank {names} by {looks} return{skip}. Hold the top {sig.top_k}.")
            if sig.min_score is not None:
                out.append(f"Only hold those with a score above {sig.min_score:.0%}; else cash.")
        elif isinstance(sig, LearnedRank):
            out.append(
                f"A gradient-boosted model ranks {names} by expected {sig.horizon}-day relative "
                f"return, retrained every {sig.retrain_every} days on past data only. "
                f"Hold the top {sig.top_k}."
            )
        elif isinstance(sig, TrendSwitch):
            hold, refuge = self.universe
            out.append(f"Hold {hold} while its price is above its {sig.window}-day average.")
            out.append(f"Hold {refuge} while it is not.")
        else:
            out.append(f"Always hold {names}.")
        sz = self.sizing
        how = "equally" if sz.method == "equal" else "by inverse volatility"
        out.append(f"Size positions {how}, at most {sz.max_weight:.0%} each, never leveraged.")
        if sz.target_volatility is not None:
            out.append(f"Scale down when volatility is above {sz.target_volatility:.0%} a year.")
        ex = self.exits
        if ex.stop_loss is not None:
            out.append(f"Stop out {ex.stop_loss:.0%} below entry.")
        if ex.trailing_stop is not None:
            out.append(f"Trail a stop {ex.trailing_stop:.0%} below the highest close.")
        if ex.take_profit is not None:
            out.append(f"Take profit {ex.take_profit:.0%} above entry.")
        if ex.max_hold_bars is not None:
            out.append(f"Sell after {ex.max_hold_bars} bars at the latest.")
        if self.regime:
            rules = " and ".join(c.describe() for c in self.regime.conditions)
            out.append(f"Go to cash unless, for {self.regime.symbol}, {rules}.")
        out.append(f"Review {self.rebalance}; orders fill at the next open.")
        return out
