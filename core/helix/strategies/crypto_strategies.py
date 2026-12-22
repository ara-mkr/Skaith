"""Strategy 6: Crypto funding-rate carry, futures-spot basis, and momentum."""

from __future__ import annotations

import math

import polars as pl

from helix.domain.trading import OrderSide, Signal
from helix.features.technical import realized_volatility, rolling_return
from helix.features.volatility import vol_target_scale
from helix.strategies.base import BarSlice, Context


def funding_carry_signal(annualized_funding_rate: float, *, threshold: float = 0.05) -> float:
    """Delta-neutral carry signal in [-1, 1]; positive means short perp / long spot."""
    if abs(annualized_funding_rate) < threshold:
        return 0.0
    return max(-1.0, min(1.0, annualized_funding_rate / 0.25))


def basis_signal(perp_price: float, spot_price: float, *, threshold_bps: float = 20.0) -> float:
    """Normalized futures-spot basis signal (positive = contango carry opportunity)."""
    if spot_price <= 0.0 or perp_price <= 0.0:
        return 0.0
    basis_bps = ((perp_price - spot_price) / spot_price) * 10_000.0
    if abs(basis_bps) < threshold_bps:
        return 0.0
    return max(-1.0, min(1.0, basis_bps / 200.0))


class CryptoMomentumCarryStrategy:
    """Combines liquid crypto trend momentum with optional funding/basis carry filters."""

    def __init__(
        self,
        symbols: list[str],
        *,
        fast_window: int = 14,
        slow_window: int = 60,
        vol_window: int = 20,
        target_vol: float = 0.20,
        funding_rates: dict[str, float] | None = None,
        basis_bps_map: dict[str, float] | None = None,
        max_weight_per_asset: float = 0.30,
    ) -> None:
        self.name = "crypto_momentum_carry"
        self.symbols = symbols
        self.fast_window = fast_window
        self.slow_window = slow_window
        self.vol_window = vol_window
        self.target_vol = target_vol
        self.funding_rates = funding_rates or {}
        self.basis_bps_map = basis_bps_map or {}
        self.max_weight_per_asset = max_weight_per_asset

    def warmup_bars(self) -> int:
        return max(self.slow_window, self.vol_window) + 1

    def on_bar(self, ctx: Context, bars: BarSlice) -> list[Signal]:
        lb = self.warmup_bars() + 2
        hist = ctx.data.get(self.symbols, as_of=ctx.now, lookback=lb)
        if hist.is_empty():
            return []

        signals: list[Signal] = []
        eq = ctx.equity
        n = max(len(self.symbols), 1)
        for sym in self.symbols:
            closes = hist.filter(pl.col("symbol") == sym)["close"].to_numpy()
            if closes.size <= self.slow_window:
                continue
            r_fast = rolling_return(closes, self.fast_window) or 0.0
            r_slow = rolling_return(closes, self.slow_window) or 0.0
            mom = 1.0 if (r_fast > 0.0 and r_slow > 0.0) else 0.0
            carry = funding_carry_signal(self.funding_rates.get(sym, 0.0))
            basis_val = self.basis_bps_map.get(sym, 0.0) / 200.0
            # Blend momentum with positive carry confirmation; reduce on extreme negative carry.
            score = max(
                0.0, min(1.0, mom * (1.0 - 0.3 * max(0.0, carry)) + 0.1 * max(0.0, basis_val))
            )
            vol = realized_volatility(closes, self.vol_window, bars_per_year=365) or 0.50
            scale = vol_target_scale(vol, target_vol=self.target_vol, max_scale=1.0)
            weight = min(self.max_weight_per_asset, (score / n) * scale)
            px = float(closes[-1])
            target_qty = float(math.floor((eq * weight) / px))
            delta = target_qty - ctx.position_qty(sym)
            if delta >= 1.0:
                ctx.submit_order(sym, OrderSide.BUY, delta, strategy_name=self.name)
            elif delta <= -1.0:
                ctx.submit_order(sym, OrderSide.SELL, abs(delta), strategy_name=self.name)
            signals.append(
                Signal(
                    symbol=sym,
                    timestamp=ctx.now,
                    strength=score,
                    strategy_name=self.name,
                    target_weight=weight,
                    metadata={"carry": carry, "vol": vol},
                )
            )
        return signals
