"""Strategy 3: Short-term mean reversion (RSI(2) + Bollinger z) with trend filter."""

from __future__ import annotations

import math

import polars as pl

from helix.domain.trading import OrderSide, Signal
from helix.features.technical import bollinger_zscore, rsi, sma
from helix.strategies.base import BarSlice, Context


class MeanReversionStrategy:
    """Buys oversold pullbacks inside uptrends; exits on rebound or trend break."""

    def __init__(
        self,
        symbols: list[str],
        *,
        rsi_period: int = 2,
        rsi_entry: float = 15.0,
        rsi_exit: float = 70.0,
        bb_window: int = 20,
        bb_entry_z: float = -1.5,
        trend_window: int = 200,
        max_weight_per_asset: float = 0.20,
    ) -> None:
        self.name = "mean_reversion_rsi2"
        self.symbols = symbols
        self.rsi_period = rsi_period
        self.rsi_entry = rsi_entry
        self.rsi_exit = rsi_exit
        self.bb_window = bb_window
        self.bb_entry_z = bb_entry_z
        self.trend_window = trend_window
        self.max_weight_per_asset = max_weight_per_asset

    def warmup_bars(self) -> int:
        return max(self.trend_window, self.bb_window, self.rsi_period + 1)

    def on_bar(self, ctx: Context, bars: BarSlice) -> list[Signal]:
        lb = self.warmup_bars() + 2
        hist = ctx.data.get(self.symbols, as_of=ctx.now, lookback=lb)
        if hist.is_empty():
            return []

        signals: list[Signal] = []
        eq = ctx.equity
        for sym in self.symbols:
            closes = hist.filter(pl.col("symbol") == sym)["close"].to_numpy()
            if closes.size < self.warmup_bars():
                continue
            r = rsi(closes, self.rsi_period)
            z = bollinger_zscore(closes, self.bb_window)
            trend = sma(closes, self.trend_window)
            if r is None or z is None or trend is None:
                continue
            px = float(closes[-1])
            in_uptrend = px > trend
            cur_qty = ctx.position_qty(sym)

            if cur_qty == 0.0 and in_uptrend and (r <= self.rsi_entry or z <= self.bb_entry_z):
                qty = float(math.floor((eq * self.max_weight_per_asset) / px))
                if qty >= 1.0:
                    ctx.submit_order(sym, OrderSide.BUY, qty, strategy_name=self.name)
                    signals.append(
                        Signal(
                            symbol=sym,
                            timestamp=ctx.now,
                            strength=min(
                                1.0, (self.rsi_entry - r) / max(self.rsi_entry, 1.0) + 0.5
                            ),
                            strategy_name=self.name,
                            target_weight=self.max_weight_per_asset,
                            metadata={"rsi": r, "bb_z": z},
                        )
                    )
            elif cur_qty > 0.0 and (r >= self.rsi_exit or not in_uptrend):
                ctx.submit_order(sym, OrderSide.SELL, cur_qty, strategy_name=self.name)
                signals.append(
                    Signal(
                        symbol=sym,
                        timestamp=ctx.now,
                        strength=0.0,
                        strategy_name=self.name,
                        target_weight=0.0,
                    )
                )
        return signals
