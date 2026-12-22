"""Strategy 2: Cross-sectional 12-1 momentum, sector-neutral."""

from __future__ import annotations

import math

import polars as pl

from helix.domain.trading import OrderSide, Signal
from helix.features.cross_sectional import cross_sectional_zscore, sector_neutralize
from helix.strategies.base import BarSlice, Context


class CrossSectionalMomentumStrategy:
    """Ranks assets on 12-1 momentum (skipping most recent month), sector-neutralized."""

    def __init__(
        self,
        symbols: list[str],
        *,
        sector_map: dict[str, str] | None = None,
        lookback: int = 252,
        skip_bars: int = 21,
        rebalance_every: int = 21,
        gross_exposure_target: float = 0.90,
        allow_short: bool = True,
    ) -> None:
        self.name = "xs_momentum_12_1"
        self.symbols = symbols
        self.sector_map = sector_map or dict.fromkeys(symbols, "ALL")
        self.lookback = lookback
        self.skip_bars = skip_bars
        self.rebalance_every = rebalance_every
        self.gross_exposure_target = gross_exposure_target
        self.allow_short = allow_short
        self._step = 0

    def warmup_bars(self) -> int:
        return self.lookback + 1

    def on_bar(self, ctx: Context, bars: BarSlice) -> list[Signal]:
        self._step += 1
        if (self._step - 1) % self.rebalance_every != 0:
            return []

        hist = ctx.data.get(self.symbols, as_of=ctx.now, lookback=self.lookback + 1)
        if hist.is_empty():
            return []

        raw_scores: dict[str, float] = {}
        prices: dict[str, float] = {}
        for sym in self.symbols:
            closes = hist.filter(pl.col("symbol") == sym)["close"].to_numpy()
            if closes.size < self.lookback:
                continue
            ref_idx = -self.skip_bars - 1
            if abs(ref_idx) >= closes.size or closes[0] <= 0.0:
                continue
            raw_scores[sym] = float(closes[ref_idx] / closes[0] - 1.0)
            prices[sym] = float(closes[-1])

        if len(raw_scores) < 2:
            return []

        neutral = sector_neutralize(raw_scores, self.sector_map)
        zscores = cross_sectional_zscore(neutral)
        if not self.allow_short:
            zscores = {sym: max(0.0, z) for sym, z in zscores.items()}

        denom = sum(abs(z) for z in zscores.values())
        if denom <= 1e-12:
            return []

        signals: list[Signal] = []
        eq = ctx.equity
        for sym, z in zscores.items():
            weight = (z / denom) * self.gross_exposure_target
            signals.append(
                Signal(
                    symbol=sym,
                    timestamp=ctx.now,
                    strength=max(-1.0, min(1.0, z / 2.5)),
                    strategy_name=self.name,
                    target_weight=weight,
                )
            )
            px = prices[sym]
            target_qty = float(math.floor((eq * weight) / px))
            delta = target_qty - ctx.position_qty(sym)
            if delta >= 1.0:
                ctx.submit_order(sym, OrderSide.BUY, delta, strategy_name=self.name)
            elif delta <= -1.0:
                ctx.submit_order(sym, OrderSide.SELL, abs(delta), strategy_name=self.name)

        return signals
