"""Strategy 5: Volatility-targeting overlay with VIX term-structure regime filter."""

from __future__ import annotations

import math

import polars as pl

from helix.domain.trading import OrderSide, Signal
from helix.features.technical import realized_volatility
from helix.features.volatility import vix_term_structure_scale, vol_target_scale
from helix.strategies.base import BarSlice, Context


class VolatilityOverlayStrategy:
    """Allocates risk-budgeted exposure to `symbol`, scaled by vol & optional VIX term ratio."""

    def __init__(
        self,
        symbol: str,
        *,
        vix_front_symbol: str | None = None,
        vix_3m_symbol: str | None = None,
        target_vol: float = 0.12,
        vol_window: int = 20,
        max_weight: float = 1.0,
        rebalance_band: float = 0.05,
        bars_per_year: int = 252,
    ) -> None:
        self.name = "vol_overlay"
        self.symbol = symbol
        self.vix_front_symbol = vix_front_symbol
        self.vix_3m_symbol = vix_3m_symbol
        self.target_vol = target_vol
        self.vol_window = vol_window
        self.max_weight = max_weight
        self.rebalance_band = rebalance_band
        self.bars_per_year = bars_per_year

    def warmup_bars(self) -> int:
        return self.vol_window + 1

    def on_bar(self, ctx: Context, bars: BarSlice) -> list[Signal]:
        syms = [self.symbol]
        if self.vix_front_symbol and self.vix_3m_symbol:
            syms.extend([self.vix_front_symbol, self.vix_3m_symbol])
        hist = ctx.data.get(syms, as_of=ctx.now, lookback=self.vol_window + 2)
        closes = hist.filter(pl.col("symbol") == self.symbol)["close"].to_numpy()
        vol = realized_volatility(closes, self.vol_window, bars_per_year=self.bars_per_year)
        if vol is None or closes.size == 0:
            return []

        scale = vol_target_scale(vol, target_vol=self.target_vol, max_scale=self.max_weight)
        term_scale = 1.0
        if self.vix_front_symbol and self.vix_3m_symbol:
            front = bars.close(self.vix_front_symbol)
            v3m = bars.close(self.vix_3m_symbol)
            if front is not None and v3m is not None:
                term_scale = vix_term_structure_scale(front, v3m)

        weight = min(self.max_weight, scale * term_scale)
        px = float(closes[-1])
        eq = ctx.equity
        cur_qty = ctx.position_qty(self.symbol)
        cur_weight = (cur_qty * px) / eq if eq > 0.0 else 0.0
        if abs(weight - cur_weight) >= self.rebalance_band:
            target_qty = float(math.floor((eq * weight) / px))
            delta = target_qty - cur_qty
            if delta >= 1.0:
                ctx.submit_order(self.symbol, OrderSide.BUY, delta, strategy_name=self.name)
            elif delta <= -1.0:
                ctx.submit_order(self.symbol, OrderSide.SELL, abs(delta), strategy_name=self.name)

        return [
            Signal(
                symbol=self.symbol,
                timestamp=ctx.now,
                strength=max(0.0, min(1.0, weight)),
                strategy_name=self.name,
                target_weight=weight,
                metadata={"realized_vol": vol, "term_scale": term_scale},
            )
        ]
