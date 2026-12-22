"""Broker commission, regulatory fee, spread, market-impact, borrow, and funding models."""

from __future__ import annotations

import math
from dataclasses import dataclass

from helix.domain.trading import OrderSide


@dataclass(frozen=True, slots=True)
class CostBreakdown:
    """Computed execution cost components for a single fill."""

    commission: float
    regulatory_fee: float
    spread_cost: float
    slippage_cost: float

    @property
    def total(self) -> float:
        return self.commission + self.regulatory_fee + self.spread_cost + self.slippage_cost


@dataclass(frozen=True, slots=True)
class CostModel:
    """Configurable transaction, market-impact, borrow, and funding cost model.

    Slippage follows the square-root impact formula:
        impact_bps_fraction = impact_k * sigma * sqrt(quantity / adv)
    where `sigma` is per-bar return volatility and `adv` is trailing average bar volume.
    """

    name: str = "alpaca_equity"
    per_share_commission: float = 0.0
    min_commission: float = 0.0
    max_commission_pct: float | None = None
    maker_fee_bps: float = 0.0
    taker_fee_bps: float = 0.0
    sec_fee_rate: float = 0.0000278  # applied to equity sells
    finra_taf_per_share: float = 0.000166  # applied to equity sells
    finra_taf_max: float = 8.30
    spread_bps: float = 1.0  # full bid-ask spread; fill pays half-spread
    impact_k: float = 0.1
    short_borrow_rate_annual: float = 0.02
    perp_funding_rate_per_bar: float = 0.0
    is_crypto: bool = False

    def compute_fill_costs(
        self,
        *,
        side: OrderSide,
        quantity: float,
        price: float,
        is_maker: bool,
        sigma: float = 0.0,
        adv: float = 0.0,
    ) -> CostBreakdown:
        """Compute commission, regulatory fees, half-spread, and sqrt impact slippage."""
        notional = quantity * price

        if self.is_crypto:
            fee_bps = self.maker_fee_bps if is_maker else self.taker_fee_bps
            commission = notional * (fee_bps / 10_000.0)
            regulatory_fee = 0.0
        else:
            commission = quantity * self.per_share_commission
            if self.min_commission > 0.0 and quantity > 0.0:
                commission = max(commission, self.min_commission)
            if self.max_commission_pct is not None and notional > 0.0:
                commission = min(commission, notional * self.max_commission_pct)
            if side is OrderSide.SELL and notional > 0.0:
                sec_fee = notional * self.sec_fee_rate
                finra_fee = min(quantity * self.finra_taf_per_share, self.finra_taf_max)
                regulatory_fee = sec_fee + finra_fee
            else:
                regulatory_fee = 0.0

        # Maker limits are assumed to rest at the book; takers cross the half-spread.
        half_spread_rate = 0.0 if is_maker else (self.spread_bps / 2.0) / 10_000.0
        spread_cost = notional * half_spread_rate

        if not is_maker and self.impact_k > 0.0 and sigma > 0.0 and adv > 0.0 and quantity > 0.0:
            impact_frac = self.impact_k * sigma * math.sqrt(quantity / adv)
            slippage_cost = notional * impact_frac
        else:
            slippage_cost = 0.0

        return CostBreakdown(
            commission=commission,
            regulatory_fee=regulatory_fee,
            spread_cost=spread_cost,
            slippage_cost=slippage_cost,
        )

    def borrow_cost_for_bar(self, short_market_value: float, bars_per_year: int) -> float:
        """Per-bar short borrow charge (always >= 0)."""
        if short_market_value >= 0.0 or bars_per_year <= 0 or self.short_borrow_rate_annual <= 0.0:
            return 0.0
        return abs(short_market_value) * (self.short_borrow_rate_annual / bars_per_year)

    def funding_payment_for_bar(self, signed_market_value: float) -> float:
        """Signed perp funding payment (>0 means position pays cash; <0 receives cash)."""
        if signed_market_value == 0.0 or self.perp_funding_rate_per_bar == 0.0:
            return 0.0
        return signed_market_value * self.perp_funding_rate_per_bar


ZERO_COSTS = CostModel(
    name="zero",
    per_share_commission=0.0,
    min_commission=0.0,
    maker_fee_bps=0.0,
    taker_fee_bps=0.0,
    sec_fee_rate=0.0,
    finra_taf_per_share=0.0,
    finra_taf_max=0.0,
    spread_bps=0.0,
    impact_k=0.0,
    short_borrow_rate_annual=0.0,
    perp_funding_rate_per_bar=0.0,
)

ALPACA_EQUITY_COSTS = CostModel(
    name="alpaca_equity",
    per_share_commission=0.0,
    min_commission=0.0,
    sec_fee_rate=0.0000278,
    finra_taf_per_share=0.000166,
    finra_taf_max=8.30,
    spread_bps=1.0,
    impact_k=0.1,
    short_borrow_rate_annual=0.02,
)

IBKR_EQUITY_COSTS = CostModel(
    name="ibkr_equity",
    per_share_commission=0.005,
    min_commission=1.0,
    max_commission_pct=0.01,
    sec_fee_rate=0.0000278,
    finra_taf_per_share=0.000166,
    finra_taf_max=8.30,
    spread_bps=1.0,
    impact_k=0.1,
    short_borrow_rate_annual=0.015,
)

CCXT_CRYPTO_COSTS = CostModel(
    name="ccxt_crypto",
    maker_fee_bps=2.0,
    taker_fee_bps=5.0,
    sec_fee_rate=0.0,
    finra_taf_per_share=0.0,
    finra_taf_max=0.0,
    spread_bps=2.0,
    impact_k=0.15,
    short_borrow_rate_annual=0.0,
    is_crypto=True,
)

# What a small account actually pays on a retail crypto venue. Research uses this, not the
# professional tier above, because fees decide whether most crypto signals survive.
RETAIL_CRYPTO_COSTS = CostModel(
    name="retail_crypto",
    maker_fee_bps=15.0,
    taker_fee_bps=25.0,
    sec_fee_rate=0.0,
    finra_taf_per_share=0.0,
    finra_taf_max=0.0,
    spread_bps=5.0,
    impact_k=0.15,
    short_borrow_rate_annual=0.0,
    is_crypto=True,
)
