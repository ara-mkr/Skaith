"""Phase A: known answers and accounting, on real prices, through the shipped engine and desk."""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from typing import Any

import numpy as np
import polars as pl

from helix.backtest.costs import ALPACA_EQUITY_COSTS, RETAIL_CRYPTO_COSTS
from helix.backtest.engine import BacktestEngine, prepare_panel
from helix.domain.trading import OrderSide
from helix.research.catalog import CATALOG
from helix.research.evidence import make_config, simulate
from helix.research.spec import StrategySpec
from helix.research.strategy import SpecStrategy
from trials.data import MARKETS, frame
from trials.log import record, save

OUT: dict[str, Any] = {}


def panel(spec: StrategySpec, change: Any = None) -> Any:
    bars = pl.concat([frame(s) for s in spec.symbols()]).sort(["event_time", "symbol"])
    return prepare_panel(change(bars) if change else bars, make_config(spec))


def hold(symbol: str) -> StrategySpec:
    return StrategySpec.model_validate({
        "name": f"Hold {symbol}", "universe": [symbol], "benchmark": symbol,
        "signal": {"kind": "allocation"}, "min_trade": 0.0,
    })  # fmt: skip


def check(name: str, passed: bool, **facts: Any) -> None:
    OUT[name] = {"passed": bool(passed), **facts}
    record("A", name, "pass" if passed else "fail", **facts)
    print("PASS" if passed else "FAIL", name, facts)


def buy_and_hold() -> None:
    """Holding must equal the index, less one entry cost and the first night's gap."""
    for symbol, cost in (("SPY", 0.5e-4), ("BTC/USD", 27.5e-4)):
        spec = hold(symbol)
        result = BacktestEngine(make_config(spec)).run(panel(spec), SpecStrategy(spec))
        f = frame(symbol)
        first = next(x for x in result.fills)
        entry = f.filter(pl.col("event_time") == first.timestamp)["open"][0]
        ideal = f["close"][-1] / entry * (1 - cost)
        got = result.equity_curve[-1].equity / 100_000.0
        check(
            f"buy and hold {symbol}", abs(got / ideal - 1) < 0.01,
            engine_multiple=round(got, 4), by_hand=round(float(ideal), 4), fills=len(result.fills),
        )  # fmt: skip


def rebuild_fills() -> None:
    """Rebuild cash, holdings and value from the fills alone, with separately written costs."""
    rng = np.random.default_rng(1)
    for key in ("dual_momentum", "breakout_55", "crypto_trend"):
        spec = CATALOG[key]
        p = panel(spec)
        result = BacktestEngine(make_config(spec)).run(p, SpecStrategy(spec))
        fills, points = result.fills, result.equity_curve
        rows = {t: i for i, t in enumerate(p.timestamps)}
        wrong = 0
        for k in rng.choice(len(fills), size=min(50, len(fills)), replace=False):
            f = fills[int(k)]
            t, s = rows[f.timestamp], p.sym_to_idx[f.symbol]
            notional = f.quantity * p.opens[t, s]
            impact = 0.15 if spec.crypto else 0.1
            sigma, adv = p.sigmas[t, s], p.advs[t, s]
            slip = notional * impact * sigma * np.sqrt(f.quantity / adv) if adv > 0 else 0.0
            if spec.crypto:
                want = notional * (25 + 2.5) / 1e4 + slip
            else:
                want = notional * 0.5 / 1e4 + slip
                if f.side is OrderSide.SELL:
                    want += notional * 0.0000278 + min(f.quantity * 0.000166, 8.30)
            have = f.commission + f.regulatory_fee + f.spread_cost + f.slippage_cost
            wrong += abs(f.price - p.opens[t, s]) > 1e-9 or abs(want - have) > 1e-6 * notional
        cash, book, off, low = 100_000.0, np.zeros(len(p.symbols)), 0.0, np.inf
        by_day: dict[datetime, list[Any]] = {}
        for f in fills:
            by_day.setdefault(f.timestamp, []).append(f)
        last = np.zeros(len(p.symbols))
        for t, point in enumerate(points):
            for f in by_day.get(point.timestamp, []):
                sign = 1 if f.side is OrderSide.BUY else -1
                paid = f.commission + f.regulatory_fee + f.spread_cost + f.slippage_cost
                cash -= sign * f.quantity * f.price + paid
                book[p.sym_to_idx[f.symbol]] += sign * f.quantity
            last = np.where(np.isfinite(p.closes[t]), p.closes[t], last)
            value = cash + float(book @ last)
            off = max(off, abs(value / point.equity - 1))
            low = min(low, cash / point.equity, float(book.min()) + 0.0)
        check(
            f"fills and books rebuilt: {key}", wrong == 0 and off < 1e-9 and low > -1e-6,
            fills=len(fills), checked_by_hand=min(50, len(fills)), wrong=int(wrong),
            worst_daily_gap=f"{off:.1e}", lowest_cash_or_holding=f"{low:.1e}", days=len(points),
        )  # fmt: skip


def oracle() -> None:
    """A cheat that sees tomorrow must win hugely; the same rule told the truth must not."""
    spec = StrategySpec.model_validate({
        "name": "Buy after an up day", "universe": ["SPY"], "benchmark": "SPY",
        "signal": {"kind": "rules",
                   "entry": [{"left": {"indicator": "roc", "window": 2}, "op": "above",
                              "right": 0.0}]},
    })  # fmt: skip

    class Oracle(SpecStrategy):
        def decide(self, view: Any, now: datetime, *, force_review: bool = False) -> Any:
            real = super().decide(view, now, force_review=force_review)
            i = rows[now]
            up = i + 2 < len(opens) and opens[i + 2] > opens[i + 1]
            return type(real)({"SPY": 1.0} if up else {}, {}, True)

    begin = datetime(2021, 1, 4, tzinfo=UTC)  # short, so size never moves the price
    p = panel(spec, lambda bars: bars.filter(pl.col("event_time") >= begin))
    rows, opens = {t: i for i, t in enumerate(p.timestamps)}, p.opens[:, 0]
    grew = {}
    for name, strategy in (("oracle", Oracle(spec)), ("honest", SpecStrategy(spec))):
        r = BacktestEngine(make_config(spec)).run(p, strategy)
        grew[name] = float(r.equity_curve[-1].equity / 1e5)
    # By hand: collect every rising open-to-open day, paying half the spread and fees per switch.
    begin_at = SpecStrategy(spec).warmup_bars() + 1
    moves = opens[begin_at + 1 :] / opens[begin_at:-1]
    up = moves > 1
    buys = int(up[0]) + int((up[1:] & ~up[:-1]).sum())
    sells = int((up[:-1] & ~up[1:]).sum())
    ideal = float(np.prod(moves[up]) * (1 - 0.5e-4) ** buys * (1 - 0.8e-4) ** sells)
    check(
        "an oracle wins hugely, the honest rule does not",
        abs(grew["oracle"] / ideal - 1) < 0.03 and grew["oracle"] > 10 * grew["honest"],
        since="2021-01-04", oracle_multiple=round(grew["oracle"], 2),
        by_hand=round(ideal, 2), honest_multiple=round(grew["honest"], 2),
    )  # fmt: skip


def no_peeking() -> None:
    """Corrupt every price after a date. Decisions up to that date must not change at all."""
    wall = datetime(2015, 6, 30, tzinfo=UTC)
    rng = np.random.default_rng(5)

    def corrupt(bars: pl.DataFrame) -> pl.DataFrame:
        noise = pl.Series(rng.uniform(0.2, 5.0, bars.height))
        late = pl.col("event_time") > wall
        cols = ["open", "high", "low", "close", "volume"]
        return bars.with_columns(
            [pl.when(late).then(pl.col(c) * noise).otherwise(pl.col(c)) for c in cols]
        )

    wrong = []
    keys = [k for k in CATALOG if k != "crypto_trend"]
    for key in keys:
        spec = CATALOG[key]
        logs = []
        for change in (None, corrupt):
            s = SpecStrategy(spec)
            BacktestEngine(make_config(spec)).run(panel(spec, change), s)
            logs.append([(t, w) for t, w in s.weight_log if t <= wall])
        if repr(logs[0]) != repr(logs[1]) or not logs[0]:
            wrong.append(key)
    check("no strategy sees past the wall", not wrong, tested=len(keys), changed=wrong)


JOBS = {"hold": buy_and_hold, "books": rebuild_fills, "oracle": oracle, "peek": no_peeking}

if __name__ == "__main__":
    assert ALPACA_EQUITY_COSTS.spread_bps == 1.0 and RETAIL_CRYPTO_COSTS.taker_fee_bps == 25.0
    assert MARKETS and simulate
    for job in sys.argv[1:] or JOBS:
        JOBS[job]()
        save(f"a_known_{job}", OUT)
