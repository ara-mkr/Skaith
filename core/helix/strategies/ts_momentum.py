"""Strategy 1: Multi-lookback volatility-scaled time-series momentum (trend)."""

from __future__ import annotations

import math

import numpy as np
import polars as pl

from helix.domain.trading import OrderSide, Signal
from helix.features.technical import realized_volatility, rolling_return
from helix.features.volatility import vol_target_scale
from helix.strategies.base import BarSlice, Context


class TimeSeriesMomentumStrategy:
    """Trend strategy combining multiple lookbacks, inverse-volatility scaled."""

    def __init__(
        self,
        symbols: list[str],
        *,
        lookbacks: tuple[int, ...] = (21, 63, 126, 252),
        target_vol: float = 0.12,
        vol_window: int = 20,
        rebalance_every: int = 5,
        max_weight_per_asset: float = 0.25,
        bars_per_year: int = 252,
        allow_short: bool = False,
    ) -> None:
        self.name = "ts_momentum"
        self.symbols = symbols
        self.lookbacks = lookbacks
        self.target_vol = target_vol
        self.vol_window = vol_window
        self.rebalance_every = rebalance_every
        self.max_weight_per_asset = max_weight_per_asset
        self.bars_per_year = bars_per_year
        self.allow_short = allow_short
        self._step = 0

    def warmup_bars(self) -> int:
        return max(*self.lookbacks, self.vol_window) + 1

    def on_bar(self, ctx: Context, bars: BarSlice) -> list[Signal]:
        self._step += 1
        if (self._step - 1) % self.rebalance_every != 0:
            return []

        max_lb = max(*self.lookbacks, self.vol_window) + 2
        hist = ctx.data.get(self.symbols, as_of=ctx.now, lookback=max_lb)
        if hist.is_empty():
            return []

        signals: list[Signal] = []
        target_weights: dict[str, float] = {}
        latest_prices: dict[str, float] = {}
        n_syms = max(len(self.symbols), 1)

        for sym in self.symbols:
            closes = hist.filter(pl.col("symbol") == sym)["close"].to_numpy()
            if closes.size <= max(self.lookbacks):
                continue
            rets = [rolling_return(closes, lb) for lb in self.lookbacks]
            valid_rets = [r for r in rets if r is not None]
            if not valid_rets:
                continue
            raw_score = float(
                np.mean([1.0 if r > 0.0 else (-1.0 if r < 0.0 else 0.0) for r in valid_rets])
            )
            if not self.allow_short:
                raw_score = max(0.0, raw_score)
            vol = realized_volatility(closes, self.vol_window, bars_per_year=self.bars_per_year)
            scale = vol_target_scale(vol or 0.15, target_vol=self.target_vol, max_scale=1.5)
            weight = max(
                -self.max_weight_per_asset,
                min(self.max_weight_per_asset, (raw_score / n_syms) * scale),
            )
            target_weights[sym] = weight
            latest_prices[sym] = float(closes[-1])
            signals.append(
                Signal(
                    symbol=sym,
                    timestamp=ctx.now,
                    strength=max(-1.0, min(1.0, raw_score)),
                    strategy_name=self.name,
                    target_weight=weight,
                )
            )

        self._rebalance_to_weights(ctx, target_weights, latest_prices)
        return signals

    def _rebalance_to_weights(
        self,
        ctx: Context,
        target_weights: dict[str, float],
        prices: dict[str, float],
    ) -> None:
        eq = ctx.equity
        if eq <= 0.0:
            return
        for sym, weight in target_weights.items():
            px = prices.get(sym, 0.0)
            if px <= 0.0:
                continue
            target_qty = float(math.floor((eq * weight) / px))
            delta = target_qty - ctx.position_qty(sym)
            if delta >= 1.0:
                ctx.submit_order(sym, OrderSide.BUY, delta, strategy_name=self.name)
            elif delta <= -1.0:
                ctx.submit_order(sym, OrderSide.SELL, abs(delta), strategy_name=self.name)
