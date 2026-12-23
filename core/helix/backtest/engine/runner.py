from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from functools import partial
from typing import TYPE_CHECKING

import numpy as np
import polars as pl

from helix.backtest.accounting import PortfolioAccount
from helix.backtest.fills import (
    BarQuote,
    build_bracket_children,
    evaluate_order_fill,
    should_expire_order,
)
from helix.domain.trading import (
    EquityPoint,
    Fill,
    Order,
    OrderSide,
    OrderStatus,
    Signal,
)

if TYPE_CHECKING:
    from helix.strategies.base import Strategy
from helix.backtest.engine.config import BacktestConfig
from helix.backtest.engine.context import BacktestContext
from helix.backtest.engine.matrix import _MarketMatrix, _prepare_market_matrix
from helix.backtest.engine.result import BacktestResult
from helix.backtest.engine.views import BacktestBarSlice, BacktestDataView


def prepare_panel(bars: pl.DataFrame, config: BacktestConfig) -> _MarketMatrix:
    """Align bars once so that many runs (parameter grids, stress tests) can share the work."""
    return _prepare_market_matrix(
        bars,
        vol_lookback=config.vol_lookback,
        adv_lookback=config.adv_lookback,
        bars_per_year=(
            config.timeframe.bars_per_year_crypto
            if config.cost_model.is_crypto
            else config.timeframe.bars_per_year_equity
        ),
    )


def view_at(matrix: _MarketMatrix, t: int) -> tuple[BacktestDataView, datetime]:
    """Data view positioned on closed bar `t`, for decisions outside a backtest."""
    now = matrix.timestamps[t]
    return BacktestDataView(matrix=matrix, get_now=lambda: now, get_t=lambda: t), now


class BacktestEngine:
    def __init__(self, config: BacktestConfig | None = None) -> None:
        self.config = config or BacktestConfig()

    def run(
        self,
        bars: pl.DataFrame | _MarketMatrix,
        strategy: Strategy,
        *,
        benchmark_symbol: str | None = None,
        on_progress: Callable[[float], None] | None = None,
    ) -> BacktestResult:
        import time

        t0 = time.perf_counter()
        cfg = self.config
        matrix = bars if isinstance(bars, _MarketMatrix) else prepare_panel(bars, cfg)
        bars_per_year = (
            cfg.timeframe.bars_per_year_crypto
            if cfg.cost_model.is_crypto
            else cfg.timeframe.bars_per_year_equity
        )

        account = PortfolioAccount(
            cfg.initial_cash,
            allow_short=cfg.allow_short,
            margin_enabled=cfg.margin_enabled,
            max_leverage=cfg.max_leverage,
            is_crypto=cfg.cost_model.is_crypto,
            pdt_equity_threshold=cfg.pdt_equity_threshold,
        )
        open_orders: dict[str, Order] = {}
        last_price_vec = np.zeros(len(matrix.symbols), dtype=np.float64)
        qty_vec = np.zeros(len(matrix.symbols), dtype=np.float64)
        ctx = BacktestContext(matrix, account, open_orders, last_price_vec)

        equity_curve: list[EquityPoint] = []
        all_signals: list[Signal] = []
        fill_seq = 0
        bracket_seq = 0
        warmup = max(0, strategy.warmup_bars())

        bench_idx = matrix.sym_to_idx.get(benchmark_symbol) if benchmark_symbol else None
        bench_curve: list[tuple[datetime, float]] = []
        bench_base: float | None = None

        for t, ts in enumerate(matrix.timestamps):
            ctx._advance(t)
            if on_progress is not None and t % 250 == 0:
                on_progress(t / len(matrix.timestamps))
            close_row = matrix.closes[t]
            valid_mask = np.isfinite(close_row)
            last_price_vec = np.where(valid_mask, close_row, last_price_vec)
            ctx._last_price_vec = last_price_vec

            # Match orders created on earlier bars against current bar OHLCV.
            if open_orders:
                order_ids = list(open_orders.keys())
                canceled_oco: set[str] = set()
                new_children: list[Order] = []

                for oid in order_ids:
                    order = open_orders.get(oid)
                    if order is None or (order.oco_group_id and order.oco_group_id in canceled_oco):
                        continue
                    s_idx = matrix.sym_to_idx.get(order.symbol)
                    if s_idx is None or not valid_mask[s_idx]:
                        continue
                    quote = BarQuote(
                        timestamp=ts,
                        open=float(matrix.opens[t, s_idx]),
                        high=float(matrix.highs[t, s_idx]),
                        low=float(matrix.lows[t, s_idx]),
                        close=float(close_row[s_idx]),
                        volume=float(matrix.volumes[t, s_idx]),
                    )
                    cand = evaluate_order_fill(
                        order,
                        quote,
                        max_participation_rate=cfg.max_participation_rate,
                    )
                    if cand is None:
                        if should_expire_order(order, ts):
                            order.status = OrderStatus.CANCELED
                            open_orders.pop(oid, None)
                        continue

                    fill_qty = cand.quantity

                    price_costs = partial(
                        cfg.cost_model.compute_fill_costs,
                        side=order.side,
                        price=cand.price,
                        is_maker=cand.is_maker,
                        sigma=float(matrix.sigmas[t, s_idx]),
                        adv=float(matrix.advs[t, s_idx]),
                    )
                    costs = price_costs(quantity=fill_qty)
                    if cfg.clip_buys_to_cash and order.side is OrderSide.BUY:
                        needed = fill_qty * cand.price + costs.total
                        if needed > account.cash:
                            # Costs are proportional to size or steeper, so one rescale is enough.
                            fill_qty *= max(0.0, account.cash) / needed
                            order.quantity = order.filled_quantity + fill_qty
                            if fill_qty * cand.price < 1.0:
                                order.status = OrderStatus.CANCELED
                                open_orders.pop(oid, None)
                                continue
                            costs = price_costs(quantity=fill_qty)
                    fill_seq += 1
                    fill = Fill(
                        fill_id=f"fill-{fill_seq}",
                        order_id=order.order_id,
                        symbol=order.symbol,
                        side=order.side,
                        quantity=fill_qty,
                        price=cand.price,
                        timestamp=ts,
                        commission=costs.commission,
                        regulatory_fee=costs.regulatory_fee,
                        spread_cost=costs.spread_cost,
                        slippage_cost=costs.slippage_cost,
                        is_maker=cand.is_maker,
                    )
                    account.apply_fill(fill, strategy_name=order.strategy_name)
                    order.filled_quantity += fill_qty
                    qty_vec[s_idx] = account.positions[order.symbol].quantity

                    if order.remaining_quantity <= 1e-12:
                        order.status = OrderStatus.FILLED
                        open_orders.pop(oid, None)
                        if order.oco_group_id:
                            canceled_oco.add(order.oco_group_id)
                    else:
                        order.status = OrderStatus.PARTIAL
                        if should_expire_order(order, ts):
                            order.status = OrderStatus.CANCELED
                            open_orders.pop(oid, None)

                    if order.take_profit is not None or order.stop_loss is not None:
                        bracket_seq += 1
                        oco_id = f"oco-{bracket_seq}"
                        new_children.extend(
                            build_bracket_children(
                                order,
                                fill_qty,
                                ts,
                                oco_group_id=oco_id,
                                tp_order_id=f"ord-tp-{bracket_seq}",
                                sl_order_id=f"ord-sl-{bracket_seq}",
                            )
                        )

                if canceled_oco:
                    for oid in list(open_orders.keys()):
                        child = open_orders[oid]
                        if child.oco_group_id in canceled_oco:
                            child.status = OrderStatus.CANCELED
                            open_orders.pop(oid, None)

                for child in new_children:
                    open_orders[child.order_id] = child

            # Mark open positions to close & apply borrow / funding accruals.
            if account.positions:
                for sym, pos in account.positions.items():
                    if abs(pos.quantity) <= 1e-12:
                        continue
                    s_idx = matrix.sym_to_idx[sym]
                    if valid_mask[s_idx]:
                        pos.market_price = float(close_row[s_idx])
                    mv = pos.market_value
                    if mv < 0.0:
                        borrow = cfg.cost_model.borrow_cost_for_bar(mv, bars_per_year)
                        account.apply_borrow_charge(sym, borrow)
                    funding = cfg.cost_model.funding_payment_for_bar(mv)
                    if funding != 0.0:
                        account.apply_funding_payment(sym, funding)

            # Record vectorized mark-to-market equity point.
            positions_val = float(np.dot(qty_vec, last_price_vec))
            gross = float(np.dot(np.abs(qty_vec), last_price_vec))
            eq = account.cash + positions_val
            leverage = gross / eq if eq > 0.0 else 0.0
            realized = sum(p.realized_pnl for p in account.positions.values())
            unrealized = sum(p.unrealized_pnl for p in account.positions.values())
            equity_curve.append(
                EquityPoint(
                    timestamp=ts,
                    cash=account.cash,
                    positions_value=positions_val,
                    equity=eq,
                    gross_exposure=gross,
                    net_exposure=positions_val,
                    leverage=leverage,
                    realized_pnl=realized,
                    unrealized_pnl=unrealized,
                    borrow_paid=account.total_borrow_paid,
                    funding_paid=account.total_funding_paid,
                )
            )

            if bench_idx is not None and valid_mask[bench_idx]:
                b_price = float(close_row[bench_idx])
                if bench_base is None:
                    bench_base = b_price
                bench_curve.append((ts, cfg.initial_cash * (b_price / bench_base)))

            # Call strategy once warmup is satisfied.
            if t >= warmup:
                bar_slice = BacktestBarSlice(matrix, t)
                signals = strategy.on_bar(ctx, bar_slice)
                if signals:
                    all_signals.extend(signals)

        cost_breakdown = {
            "commission": account.total_commission,
            "regulatory_fee": account.total_regulatory_fee,
            "spread_cost": account.total_spread_cost,
            "slippage_cost": account.total_slippage_cost,
            "short_borrow": account.total_borrow_paid,
            "funding": account.total_funding_paid,
            "total": (
                account.total_commission
                + account.total_regulatory_fee
                + account.total_spread_cost
                + account.total_slippage_cost
                + account.total_borrow_paid
                + account.total_funding_paid
            ),
        }

        return BacktestResult(
            strategy_name=strategy.name,
            config=cfg,
            equity_curve=equity_curve,
            fills=account.fills,
            trades=account.trades,
            signals=all_signals,
            pdt_warnings=account.pdt_warnings,
            cost_breakdown=cost_breakdown,
            rejected_orders=ctx._rejected_orders,
            benchmark_curve=bench_curve,
            elapsed_seconds=time.perf_counter() - t0,
        )
