"""Unit tests guaranteeing 100% branch coverage on `helix.backtest.fills`."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from helix.backtest.fills import (
    BarQuote,
    build_bracket_children,
    evaluate_order_fill,
    should_expire_order,
)
from helix.domain.trading import Order, OrderSide, OrderStatus, OrderType, TimeInForce

T0 = datetime(2024, 1, 2, tzinfo=UTC)
T1 = T0 + timedelta(days=1)
T2 = T0 + timedelta(days=2)


def _quote(
    ts: datetime = T1,
    op: float = 100.0,
    hi: float = 105.0,
    lo: float = 95.0,
    cl: float = 102.0,
    vol: float = 1000.0,
) -> BarQuote:
    return BarQuote(timestamp=ts, open=op, high=hi, low=lo, close=cl, volume=vol)


def _order(
    side: OrderSide = OrderSide.BUY,
    order_type: OrderType = OrderType.MARKET,
    qty: float = 10.0,
    status: OrderStatus = OrderStatus.ACCEPTED,
    **kwargs: object,
) -> Order:
    return Order(
        order_id="o-1",
        symbol="SPY",
        side=side,
        order_type=order_type,
        quantity=qty,
        created_at=T0,
        status=status,
        **kwargs,  # type: ignore[arg-type]
    )


def test_inactive_same_bar_and_volume_guards() -> None:
    assert evaluate_order_fill(_order(status=OrderStatus.FILLED), _quote()) is None
    assert evaluate_order_fill(_order(status=OrderStatus.CANCELED), _quote()) is None
    assert evaluate_order_fill(_order(status=OrderStatus.REJECTED), _quote()) is None
    # Cannot fill on signal bar (T0 <= T0)
    assert evaluate_order_fill(_order(), _quote(ts=T0)) is None
    # Remaining qty <= 0, zero volume, zero participation
    assert evaluate_order_fill(_order(filled_quantity=10.0), _quote()) is None
    assert evaluate_order_fill(_order(), _quote(vol=0.0)) is None
    assert evaluate_order_fill(_order(), _quote(), max_participation_rate=0.0) is None
    # Tiny non-positive underflow guard when vol * rate underflows to 0.0.
    assert (
        evaluate_order_fill(_order(qty=1.0), _quote(vol=1e-300), max_participation_rate=1e-300)
        is None
    )
    assert evaluate_order_fill(_order(qty=1e-12), _quote(vol=100.0)) is not None


def test_market_and_partial_fill_cap() -> None:
    cand = evaluate_order_fill(_order(qty=100.0), _quote(op=101.0, vol=1000.0))
    assert cand is not None
    assert cand.quantity == 50.0  # 5% of 1000
    assert cand.price == 101.0
    assert cand.is_maker is False


def test_limit_order_must_trade_through() -> None:
    # Missing limit price
    assert evaluate_order_fill(_order(order_type=OrderType.LIMIT), _quote()) is None
    # Buy limit touched (low == limit) does NOT fill
    buy_lim = _order(side=OrderSide.BUY, order_type=OrderType.LIMIT, limit_price=95.0)
    assert evaluate_order_fill(buy_lim, _quote(op=100.0, lo=95.0)) is None
    # Buy limit traded through fills at limit price
    fill_buy = evaluate_order_fill(buy_lim, _quote(op=100.0, lo=94.0))
    assert fill_buy is not None and fill_buy.price == 95.0 and fill_buy.is_maker is True
    # Buy limit with favorable gap open fills at open
    fill_buy_gap = evaluate_order_fill(buy_lim, _quote(op=92.0, lo=91.0))
    assert fill_buy_gap is not None and fill_buy_gap.price == 92.0

    # Sell limit touched (high == limit) does NOT fill
    sell_lim = _order(side=OrderSide.SELL, order_type=OrderType.LIMIT, limit_price=105.0)
    assert evaluate_order_fill(sell_lim, _quote(op=100.0, hi=105.0)) is None
    # Sell limit traded through fills at limit price
    fill_sell = evaluate_order_fill(sell_lim, _quote(op=100.0, hi=106.0))
    assert fill_sell is not None and fill_sell.price == 105.0
    # Sell limit with favorable gap open fills at open
    fill_sell_gap = evaluate_order_fill(sell_lim, _quote(op=108.0, hi=109.0))
    assert fill_sell_gap is not None and fill_sell_gap.price == 108.0


def test_stop_and_stop_limit_orders() -> None:
    # Stop without stop_price
    assert evaluate_order_fill(_order(order_type=OrderType.STOP), _quote()) is None
    # Triggered stop whose stop_price was cleared returns None
    bad_triggered = _order(order_type=OrderType.STOP, triggered=True, stop_price=None)
    assert evaluate_order_fill(bad_triggered, _quote()) is None

    # Buy stop not triggered then triggered with gap
    buy_stop = _order(side=OrderSide.BUY, order_type=OrderType.STOP, stop_price=106.0)
    assert evaluate_order_fill(buy_stop, _quote(hi=105.0)) is None
    fill_bs = evaluate_order_fill(buy_stop, _quote(op=108.0, hi=109.0))
    assert fill_bs is not None and fill_bs.price == 108.0 and fill_bs.is_maker is False
    # Already triggered re-evaluated fills at max(open, stop_price)
    fill_bs2 = evaluate_order_fill(buy_stop, _quote(op=102.0, hi=104.0))
    assert fill_bs2 is not None and fill_bs2.price == 106.0

    # Sell stop
    sell_stop = _order(side=OrderSide.SELL, order_type=OrderType.STOP, stop_price=94.0)
    assert evaluate_order_fill(sell_stop, _quote(lo=95.0)) is None
    fill_ss = evaluate_order_fill(sell_stop, _quote(op=92.0, lo=90.0))
    assert fill_ss is not None and fill_ss.price == 92.0

    # Stop-limit buy: triggers at 105, fails if low >= limit 103, fills if low < 103
    sl_buy = _order(
        side=OrderSide.BUY,
        order_type=OrderType.STOP_LIMIT,
        stop_price=104.0,
        limit_price=103.0,
    )
    assert evaluate_order_fill(sl_buy, _quote(op=100.0, hi=103.0, lo=99.0)) is None
    assert evaluate_order_fill(sl_buy, _quote(op=104.0, hi=106.0, lo=103.0)) is None
    assert sl_buy.triggered is True
    fill_sl = evaluate_order_fill(sl_buy, _quote(op=103.5, hi=105.0, lo=102.5))
    assert fill_sl is not None and fill_sl.price == 103.0 and fill_sl.is_maker is True


def test_expiration_and_bracket_children() -> None:
    assert should_expire_order(_order(status=OrderStatus.FILLED), T1) is False
    assert should_expire_order(_order(time_in_force=TimeInForce.IOC), T0) is False
    assert should_expire_order(_order(time_in_force=TimeInForce.IOC), T1) is True
    assert (
        should_expire_order(
            _order(time_in_force=TimeInForce.DAY),
            T0 + timedelta(hours=1),
        )
        is False
    )
    assert should_expire_order(_order(time_in_force=TimeInForce.DAY), T1) is True
    assert should_expire_order(_order(time_in_force=TimeInForce.GTC), T2) is False

    # No TP/SL
    assert (
        build_bracket_children(
            _order(),
            10.0,
            T1,
            oco_group_id="g1",
            tp_order_id="tp1",
            sl_order_id="sl1",
        )
        == []
    )

    # Buy parent -> sell TP + SL
    buy_children = build_bracket_children(
        _order(side=OrderSide.BUY, take_profit=110.0, stop_loss=95.0),
        10.0,
        T1,
        oco_group_id="g1",
        tp_order_id="tp1",
        sl_order_id="sl1",
    )
    assert len(buy_children) == 2
    assert buy_children[0].side is OrderSide.SELL and buy_children[0].order_type is OrderType.LIMIT
    assert buy_children[1].side is OrderSide.SELL and buy_children[1].order_type is OrderType.STOP

    # Sell parent -> buy TP only
    sell_children = build_bracket_children(
        _order(side=OrderSide.SELL, take_profit=90.0),
        5.0,
        T1,
        oco_group_id="g2",
        tp_order_id="tp2",
        sl_order_id="sl2",
    )
    assert len(sell_children) == 1
    assert sell_children[0].side is OrderSide.BUY
