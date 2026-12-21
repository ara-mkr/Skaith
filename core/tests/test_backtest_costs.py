"""Tests for transaction, regulatory, spread, impact, borrow, and funding cost models."""

from __future__ import annotations

import math

import pytest

from helix.backtest.costs import (
    ALPACA_EQUITY_COSTS,
    CCXT_CRYPTO_COSTS,
    IBKR_EQUITY_COSTS,
    ZERO_COSTS,
)
from helix.domain.trading import OrderSide


def test_zero_costs_are_strictly_zero() -> None:
    c = ZERO_COSTS.compute_fill_costs(
        side=OrderSide.SELL,
        quantity=1000.0,
        price=100.0,
        is_maker=False,
        sigma=0.02,
        adv=10_000.0,
    )
    assert c.total == 0.0
    assert ZERO_COSTS.borrow_cost_for_bar(-10_000.0, 252) == 0.0
    assert ZERO_COSTS.funding_payment_for_bar(10_000.0) == 0.0


def test_alpaca_ibkr_and_crypto_cost_formulas() -> None:
    # Alpaca buy: $0 comm, $0 reg fee, half-spread 0.5 bps, sqrt impact slippage.
    alp_buy = ALPACA_EQUITY_COSTS.compute_fill_costs(
        side=OrderSide.BUY,
        quantity=100.0,
        price=100.0,
        is_maker=False,
        sigma=0.02,
        adv=10_000.0,
    )
    assert alp_buy.commission == 0.0
    assert alp_buy.regulatory_fee == 0.0
    assert alp_buy.spread_cost == pytest.approx(10_000.0 * 0.5 / 10_000.0)
    assert alp_buy.slippage_cost == pytest.approx(
        10_000.0 * 0.1 * 0.02 * math.sqrt(100.0 / 10_000.0)
    )

    # Alpaca sell includes SEC + FINRA TAF.
    alp_sell = ALPACA_EQUITY_COSTS.compute_fill_costs(
        side=OrderSide.SELL,
        quantity=100.0,
        price=100.0,
        is_maker=False,
    )
    assert alp_sell.regulatory_fee == pytest.approx(10_000.0 * 0.0000278 + 100.0 * 0.000166)

    # IBKR min commission $1.00, capped at 1% notional.
    ib_small = IBKR_EQUITY_COSTS.compute_fill_costs(
        side=OrderSide.BUY,
        quantity=1.0,
        price=50.0,
        is_maker=True,
    )
    assert ib_small.commission == pytest.approx(0.50)  # 1% cap of $50
    assert ib_small.spread_cost == 0.0
    assert ib_small.slippage_cost == 0.0

    # Crypto maker vs taker bps.
    crypto_maker = CCXT_CRYPTO_COSTS.compute_fill_costs(
        side=OrderSide.BUY, quantity=1.0, price=10_000.0, is_maker=True
    )
    crypto_taker = CCXT_CRYPTO_COSTS.compute_fill_costs(
        side=OrderSide.BUY, quantity=1.0, price=10_000.0, is_maker=False
    )
    assert crypto_maker.commission == pytest.approx(2.0)
    assert crypto_taker.commission == pytest.approx(5.0)

    # Short borrow charge applies only to negative market value.
    assert ALPACA_EQUITY_COSTS.borrow_cost_for_bar(-25_200.0, 252) == pytest.approx(2.0)
    assert ALPACA_EQUITY_COSTS.borrow_cost_for_bar(25_200.0, 252) == 0.0
