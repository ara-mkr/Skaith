"""A compiled `simulate` for the thousands of backtests a replay needs.

It must give the shipped `helix.research.evidence.simulate` numbers, which `check_fast.py` proves on
random strategies, down to whole evidence reports. Trades are booked by the shipped account.
"""

from __future__ import annotations

import math
from datetime import datetime
from types import SimpleNamespace
from typing import Any

import numpy as np
from numba import njit

from helix.backtest.accounting import PortfolioAccount
from helix.backtest.costs import CostModel
from helix.domain.trading import Fill, OrderSide
from helix.features import panel as panel_module
from helix.research import evidence, search
from helix.research.evidence import Run, make_config
from helix.research.spec import LearnedRank, Operand, Rotation, Rules, StrategySpec
from helix.research.strategy import SpecStrategy

SHIPPED = evidence.simulate
RULES, RANKED, ALWAYS = 0, 1, 2
NONE = -1.0


@njit(cache=True)
def _loop(
    op, cl, last, vol5, sig, adv, listed_from, warmup, review, risk_on, kind, uni, enter, leave,
    score, vol, slots, top_k, floor, inverse, max_gross, max_weight, target_vol,
    stop, trail, take, max_hold, min_trade, delayed, cash0, crypto, taker, half_spread, sec,
    taf, taf_max, impact,
):  # fmt: skip
    n_t, n_s = op.shape
    equity, weights = np.zeros(n_t), np.zeros((n_t, n_s))
    qty, order, filled = np.zeros(n_s), np.zeros(n_s), np.zeros(n_s)  # order: signed size
    rank = np.zeros(n_s, np.int64)  # execution order of working orders
    n_orders = 0
    target, fresh = np.zeros(n_s), np.zeros(n_s)
    held, blocked = np.zeros(n_s, np.bool_), np.zeros(n_s, np.bool_)
    entry, peak, bars = np.zeros(n_s), np.zeros(n_s), np.zeros(n_s, np.int64)
    cash = cash0
    fills = [(0, 0, 0.0, 0.0)][:0]  # bar, symbol, signed quantity, price
    for t in range(n_t):
        for k in range(n_orders):
            i = rank[k]
            left = abs(order[i]) - filled[i]
            if order[i] == 0.0 or left <= 1e-12 or not np.isfinite(cl[t, i]) or vol5[t, i] <= 0.0:
                continue
            q, px, buy = min(left, vol5[t, i]), op[t, i], order[i] > 0
            for _ in range(2):
                notional = q * px
                cost = notional * half_spread
                if crypto:
                    cost += notional * taker
                elif not buy and notional > 0:
                    cost += notional * sec + min(q * taf, taf_max)
                if impact > 0 and sig[t, i] > 0 and adv[t, i] > 0 and q > 0:
                    cost += notional * impact * sig[t, i] * math.sqrt(q / adv[t, i])
                if not buy or notional + cost <= cash:
                    break
                if _ == 1:
                    break
                q *= max(0.0, cash) / (notional + cost)
                order[i] = filled[i] + q
                if q * px < 1.0:
                    order[i] = 0.0
                    q = 0.0
                    break
            if q == 0.0:
                continue
            cash += -(q * px + cost) if buy else q * px - cost
            fills.append((t, i, q if buy else -q, px))
            qty[i] += q if buy else -q
            if abs(qty[i]) <= 1e-12:
                qty[i] = 0.0
            filled[i] += q
        value = cash
        for i in range(n_s):
            value += qty[i] * last[t, i]
        equity[t] = value
        if t < warmup:
            continue

        # Decide, as SpecStrategy.decide does.
        changed = False
        if delayed:
            weights[t] = target
            fresh[:] = target
        before = target.copy()
        if t >= listed_from:
            stopped = np.zeros(n_s, np.bool_)
            for i in range(n_s):
                if not held[i]:
                    continue
                px = last[t, i]
                bars[i] += 1
                peak[i] = max(peak[i], px)
                if (
                    (stop != NONE and px <= entry[i] * (1 - stop))
                    or (trail != NONE and px <= peak[i] * (1 - trail))
                    or (take != NONE and px >= entry[i] * (1 + take))
                    or (max_hold != NONE and bars[i] >= max_hold)
                ):
                    target[i] = 0.0
                    stopped[i] = blocked[i] = True
            if not risk_on[t]:
                target[:] = 0.0
            elif review[t]:
                had = target > 0
                pick = np.zeros(n_s, np.bool_)
                n_pick = 0
                chosen = np.zeros(n_s, np.int64)
                if kind == ALWAYS:
                    for i in uni:
                        chosen[n_pick] = i
                        n_pick += 1
                elif kind == RULES:
                    for i in uni:
                        if blocked[i] and not enter[t, i]:
                            blocked[i] = False
                        if held[i] and leave[t, i]:
                            continue
                        if held[i] or (enter[t, i] and not leave[t, i] and not blocked[i]):
                            chosen[n_pick] = i
                            n_pick += 1
                else:
                    for _ in range(top_k):
                        best = -1
                        for i in uni:
                            if pick[i] or not np.isfinite(score[t, i]):
                                continue
                            if (
                                best < 0
                                or score[t, i] > score[t, best]
                                or (score[t, i] == score[t, best] and i < best)
                            ):
                                best = i
                        if best < 0:
                            break
                        pick[best] = True
                        if score[t, best] > floor:
                            chosen[n_pick] = best
                            n_pick += 1
                n = 0
                for k in range(n_pick):
                    i = chosen[k]
                    if not stopped[i] and (not blocked[i] or had[i]):
                        chosen[n] = i
                        n += 1
                if kind != RULES:
                    blocked &= stopped
                target[:] = 0.0
                if n:
                    if inverse:
                        total, usable = 0.0, 0
                        for k in range(n):
                            v = vol[t, chosen[k]]
                            if np.isfinite(v) and v > 1e-6:
                                total += 1.0 / v
                                usable += 1
                        share = usable / max(slots if slots else n, usable, 1)
                        for k in range(n):
                            v = vol[t, chosen[k]]
                            if np.isfinite(v) and v > 1e-6:
                                target[chosen[k]] = share * (1.0 / v) / total
                    else:
                        for k in range(n):
                            target[chosen[k]] = 1.0 / max(slots if slots else n, n)
                    risk = 0.0
                    for i in range(n_s):
                        if target[i] > 0:
                            target[i] = min(target[i] * max_gross, max_weight)
                            if target_vol != NONE:
                                risk += target[i] * vol[t, i]
                    if target_vol != NONE:
                        if not np.isfinite(risk):
                            target[:] = 0.0
                        elif risk > target_vol:
                            for i in range(n_s):
                                target[i] = target[i] * target_vol / risk
                    for i in range(n_s):
                        if target[i] <= 1e-4:
                            target[i] = 0.0
            for i in range(n_s):
                if target[i] == 0.0:
                    held[i] = False
                elif not held[i]:
                    held[i] = True
                    entry[i] = peak[i] = last[t, i]
                    bars[i] = 0
            changed = bool(review[t])
        if not delayed:
            weights[t] = target
            fresh[:] = target
            if not changed:
                for i in range(n_s):
                    changed = changed or target[i] != before[i]
        else:
            changed = True
        if not changed:
            continue
        order[:] = 0.0
        filled[:] = 0.0
        n_orders = 0
        if value <= 0:
            continue
        gaps = np.zeros(n_s)
        for i in range(n_s):
            px = last[t, i]
            if px <= 0.0 or (abs(qty[i]) <= 1e-12 and fresh[i] == 0.0):
                continue
            gap = fresh[i] - qty[i] * px / value
            if fresh[i] > 0 and abs(gap) < min_trade:
                continue
            q = -qty[i] if fresh[i] <= 0 else gap * value / px
            if abs(q) * px >= 1.0:
                k = n_orders
                while k > 0 and gaps[k - 1] > gap:
                    gaps[k], rank[k] = gaps[k - 1], rank[k - 1]
                    k -= 1
                gaps[k], rank[k] = gap, i
                order[i] = q
                n_orders += 1
    return equity, weights, fills


@njit(cache=True)
def smooth(values, alpha, seed_window):
    """`helix.features.panel._smooth`, compiled."""
    n_t, n_s = values.shape
    out = np.full((n_t, n_s), np.nan)
    for j in range(n_s):
        state, seen, acc = np.nan, 0, 0.0
        for t in range(n_t):
            x = values[t, j]
            if np.isfinite(x):
                if np.isfinite(state):
                    state = state + alpha * (x - state)
                else:
                    acc += x
                    seen += 1
                    if seen >= seed_window:
                        state = acc / seen
            out[t, j] = state
    return out


def _shift(a: np.ndarray, ago: int) -> np.ndarray:
    if not ago:
        return a
    out = np.full(a.shape, np.nan)
    out[ago:] = a[:-ago]
    return out


def _truth(panel: Any, cond: Any) -> np.ndarray:
    def side(x: Any, ago: int) -> np.ndarray:
        if isinstance(x, Operand):
            return _shift(panel.indicator(x.indicator, x.window or 0), ago) * x.multiplier
        return np.full(panel.closes.shape, float(x))

    left, right = side(cond.left, 0), side(cond.right, 0)
    with np.errstate(invalid="ignore"):
        if cond.op == "above":
            return left > right
        if cond.op == "below":
            return left < right
        was_left, was_right = side(cond.left, 1), side(cond.right, 1)
        if cond.op == "crosses_above":
            return (left > right) & (was_left <= was_right)
        return (left < right) & (was_left >= was_right)


def _reviews(panel: Any, how: str) -> np.ndarray:
    key = ("review", how)
    if key not in panel.cache:
        ts = panel.timestamps
        if how == "daily":
            marks = [0] * len(ts)
        elif how == "weekly":
            marks = [d.isocalendar()[0] * 100 + d.isocalendar()[1] for d in ts]
        else:
            marks = [d.year * 100 + d.month for d in ts]
        m = np.array(marks)
        out = np.ones(len(ts), np.bool_)
        if how != "daily":
            out[1:] = m[1:] != m[:-1]
        panel.cache[key] = out
    return panel.cache[key]


def _array(panel: Any, name: str) -> np.ndarray:
    key = ("trial", name)
    if key not in panel.cache:
        if name == "last":
            panel.cache[key] = np.nan_to_num(panel._fill("closes"), nan=0.0)
        else:
            panel.cache[key] = np.nan_to_num(panel.volumes, nan=0.0)
    return panel.cache[key]


def simulate(
    spec: StrategySpec,
    panel: Any,
    *,
    costs: CostModel | None = None,
    delayed: bool = False,
    start: datetime | None = None,
    full: bool = False,
) -> Run:
    cfg, sig = make_config(spec, costs), spec.signal
    c = cfg.cost_model
    shape = panel.closes.shape
    price = panel._fill("closes")
    pos = panel.sym_to_idx
    uni = np.array([pos[s] for s in spec.universe], dtype=np.int64)
    known = np.all(np.isfinite(price[:, [pos[s] for s in spec.symbols()]]), axis=1)
    listed_from = int(np.argmax(known)) if known.any() else len(price)
    nothing, blank = np.zeros((1, shape[1]), np.bool_), np.zeros((1, shape[1]))
    enter = leave = np.broadcast_to(nothing, shape)
    score, floor, top_k, slots = np.broadcast_to(blank, shape), -np.inf, 0, 0
    if isinstance(sig, Rules):
        kind, slots = RULES, len(spec.universe)
        enter = np.logical_and.reduce([_truth(panel, x) for x in sig.entry])
        leave = np.logical_or.reduce([_truth(panel, x) for x in sig.exit]) if sig.exit else ~enter
    elif isinstance(sig, Rotation):
        kind, top_k = RANKED, sig.top_k
        slots = top_k
        total = np.zeros(shape)
        for m in sig.scores:
            total = total + m.weight * _shift(panel.indicator("roc", m.lookback), sig.skip)
        score = total / sum(m.weight for m in sig.scores)
        floor = -np.inf if sig.min_score is None else sig.min_score
    elif isinstance(sig, LearnedRank):
        kind, top_k, slots = RANKED, sig.top_k, sig.top_k
        score = panel.ranker(sig, spec.universe)
    else:
        kind = ALWAYS
    risk_on = np.ones(shape[0], np.bool_)
    if spec.regime:
        i = pos[spec.regime.symbol]
        for x in spec.regime.conditions:
            risk_on &= _truth(panel, x)[:, i]

    def opt(x: float | None) -> float:
        return NONE if x is None else float(x)

    warmup, ex, sz = SpecStrategy(spec).warmup_bars(), spec.exits, spec.sizing
    equity, weights, fills = _loop(
        panel.opens, panel.closes, _array(panel, "last"),
        _array(panel, "volumes") * cfg.max_participation_rate,
        panel.sigmas, panel.advs, listed_from, warmup, _reviews(panel, spec.rebalance), risk_on,
        kind, uni, np.ascontiguousarray(enter), np.ascontiguousarray(leave),
        np.ascontiguousarray(score), panel.indicator("volatility", sz.vol_window), slots, top_k,
        float(floor), sz.method == "inverse_vol", sz.max_gross, sz.max_weight,
        opt(sz.target_volatility), opt(ex.stop_loss), opt(ex.trailing_stop), opt(ex.take_profit),
        opt(ex.max_hold_bars), spec.min_trade, delayed, cfg.initial_cash, c.is_crypto,
        c.taker_fee_bps / 1e4, c.spread_bps / 2e4, c.sec_fee_rate, c.finra_taf_per_share,
        c.finra_taf_max, c.impact_k,
    )  # fmt: skip

    # From here on the same trimming as the shipped function.
    dates = panel.timestamps
    if len(dates) <= warmup:
        raise ValueError("Not enough history for this strategy to make a single decision")
    symbols = [s for s in panel.symbols if s in spec.universe]
    weights = weights[:, [pos[s] for s in symbols]]
    first = max(warmup, listed_from)
    if isinstance(sig, LearnedRank) and weights.any():
        first = max(first, int(np.argmax(weights.any(axis=1))))
    if start is not None:
        first = max(first, next((i for i, d in enumerate(dates) if d >= start), len(dates)) - 1)
    if len(dates) - first < 60:
        raise ValueError("Not enough history after the warm-up period to judge this strategy")
    kept, bench = equity[first:], price[first:, pos[spec.benchmark]]
    return Run(
        dates=dates[first + 1 :],
        returns=kept[1:] / kept[:-1] - 1.0,
        benchmark=bench[1:] / bench[:-1] - 1.0,
        weights=weights[first:-1],
        symbols=symbols,
        result=_result(spec, panel, cfg, equity, fills) if full else None,  # type: ignore[arg-type]
    )


def _result(spec: StrategySpec, panel: Any, cfg: Any, equity: Any, fills: Any) -> Any:
    """Trades and costs, booked by the shipped cost model and account from the compiled fills."""
    account = PortfolioAccount(
        cfg.initial_cash, allow_short=cfg.allow_short, margin_enabled=cfg.margin_enabled,
        max_leverage=cfg.max_leverage, is_crypto=cfg.cost_model.is_crypto,
        pdt_equity_threshold=cfg.pdt_equity_threshold,
    )  # fmt: skip
    for n, (t, i, q, price) in enumerate(fills, start=1):
        side = OrderSide.BUY if q > 0 else OrderSide.SELL
        c = cfg.cost_model.compute_fill_costs(
            side=side, quantity=abs(q), price=price, is_maker=False,
            sigma=float(panel.sigmas[t, i]), adv=float(panel.advs[t, i]),
        )  # fmt: skip
        account.apply_fill(
            Fill(
                fill_id=f"fill-{n}", order_id="", symbol=panel.symbols[i], side=side,
                quantity=abs(q), price=price, timestamp=panel.timestamps[t],
                commission=c.commission, regulatory_fee=c.regulatory_fee,
                spread_cost=c.spread_cost, slippage_cost=c.slippage_cost, is_maker=False,
            ),
            strategy_name=spec.name,
        )  # fmt: skip
    total = (
        account.total_commission + account.total_regulatory_fee + account.total_spread_cost
        + account.total_slippage_cost
    )  # fmt: skip
    points = [
        SimpleNamespace(timestamp=t, equity=float(e))
        for t, e in zip(panel.timestamps, equity, strict=True)
    ]
    return SimpleNamespace(
        equity_curve=points, fills=account.fills, trades=account.trades, signals=[],
        cost_breakdown={"total": total},
    )  # fmt: skip


def choose(spec: StrategySpec, panel: Any, **kw: Any) -> Run:
    """The full run behind a verdict uses the shipped engine; its many variations are compiled."""
    if kw.get("start") is None:
        return SHIPPED(spec, panel, **kw)
    return simulate(spec, panel, **kw)


def install() -> None:
    panel_module._smooth = smooth
    evidence.lab.simulate = choose  # where the lab looks it up
    search.simulate = choose
