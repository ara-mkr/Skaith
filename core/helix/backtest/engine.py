"""Fast event-driven backtesting engine enforcing strict point-in-time access.

Design notes:
- Aligns input bars onto contiguous 2D NumPy arrays `(T, S)` before stepping so
  10 years of daily bars x 500 symbols (~1.26M rows) runs well under 60 s.
- Signals on bar `t` queue orders stamped `created_at = timestamps[t]`; fills
  execute strictly at bar `t+1` open or later, never on the signal bar close.
- Calling `ctx.data.get(..., as_of=T)` with `T > ctx.now` raises `LookAheadError`.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import partial
from typing import TYPE_CHECKING

import numpy as np
import numpy.typing as npt
import polars as pl

from helix.backtest.accounting import PortfolioAccount
from helix.backtest.costs import ALPACA_EQUITY_COSTS, CostModel
from helix.backtest.fills import (
    BarQuote,
    build_bracket_children,
    evaluate_order_fill,
    should_expire_order,
)
from helix.domain.trading import (
    EquityPoint,
    Fill,
    LookAheadError,
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
    PDTWarning,
    Signal,
    TimeInForce,
    TradeRecord,
)
from helix.domain.types import Timeframe, ensure_utc
from helix.features.panel import compute_indicator, forward_fill
from helix.research.ranker import walk_forward_scores

if TYPE_CHECKING:
    from helix.research.spec import LearnedRank
    from helix.strategies.base import Strategy


@dataclass(frozen=True, slots=True)
class BacktestConfig:
    """Simulation parameters for an event-driven backtest."""

    initial_cash: float = 100_000.0
    timeframe: Timeframe = Timeframe.D1
    cost_model: CostModel = field(default_factory=lambda: ALPACA_EQUITY_COSTS)
    max_participation_rate: float = 0.05
    allow_short: bool = True
    margin_enabled: bool = False
    max_leverage: float = 1.0
    vol_lookback: int = 20
    adv_lookback: int = 20
    risk_free_rate_annual: float = 0.0
    pdt_equity_threshold: float = 25_000.0
    # Shrink a buy to the cash actually available at the fill (an overnight gap can make the
    # planned size unaffordable). Off by default for strategies that manage orders themselves.
    clip_buys_to_cash: bool = False


@dataclass(slots=True)
class _MarketMatrix:
    timestamps: list[datetime]
    symbols: list[str]
    sym_to_idx: dict[str, int]
    opens: npt.NDArray[np.float64]
    highs: npt.NDArray[np.float64]
    lows: npt.NDArray[np.float64]
    closes: npt.NDArray[np.float64]
    volumes: npt.NDArray[np.float64]
    sigmas: npt.NDArray[np.float64]
    advs: npt.NDArray[np.float64]
    bars_per_year: int = 252
    filled: dict[str, npt.NDArray[np.float64]] = field(default_factory=dict)
    cache: dict[tuple[object, ...], npt.NDArray[np.float64]] = field(default_factory=dict)

    def _fill(self, name: str) -> npt.NDArray[np.float64]:
        if name not in self.filled:
            self.filled[name] = forward_fill(getattr(self, name))
        return self.filled[name]

    def indicator(self, name: str, window: int) -> npt.NDArray[np.float64]:
        """Full causal indicator array, computed once per panel."""
        key = (name, window)
        if key not in self.cache:
            self.cache[key] = compute_indicator(
                name,
                window,
                highs=self._fill("highs"),
                lows=self._fill("lows"),
                closes=self._fill("closes"),
                volumes=self._fill("volumes"),
                bars_per_year=self.bars_per_year,
            )
        return self.cache[key]

    def ranker(self, params: LearnedRank, symbols: list[str]) -> npt.NDArray[np.float64]:
        """Walk-forward model scores for `symbols`, NaN elsewhere."""
        key = ("ranker", params.horizon, params.train_bars, params.retrain_every, *symbols)
        if key not in self.cache:
            cols = [self.sym_to_idx[s] for s in symbols if s in self.sym_to_idx]
            scores = np.full(self.closes.shape, np.nan)
            scores[:, cols] = walk_forward_scores(
                highs=self._fill("highs")[:, cols],
                lows=self._fill("lows")[:, cols],
                closes=self._fill("closes")[:, cols],
                volumes=self._fill("volumes")[:, cols],
                bars_per_year=self.bars_per_year,
                horizon=params.horizon,
                train_bars=params.train_bars,
                retrain_every=params.retrain_every,
            )
            self.cache[key] = scores
        return self.cache[key]


def _prepare_market_matrix(
    bars: pl.DataFrame,
    *,
    vol_lookback: int,
    adv_lookback: int,
    bars_per_year: int = 252,
) -> _MarketMatrix:
    if bars.is_empty():
        raise ValueError("Cannot backtest an empty bars DataFrame")

    required = {"symbol", "event_time", "open", "high", "low", "close", "volume"}
    missing = required - set(bars.columns)
    if missing:
        raise ValueError(f"Bars DataFrame missing columns: {sorted(missing)}")

    # Ensure UTC event_time and sorted order.
    ev_col = bars["event_time"]
    if isinstance(ev_col.dtype, pl.Datetime) and ev_col.dtype.time_zone is None:
        bars = bars.with_columns(pl.col("event_time").dt.replace_time_zone("UTC"))
    elif isinstance(ev_col.dtype, pl.Datetime):
        bars = bars.with_columns(pl.col("event_time").dt.convert_time_zone("UTC"))

    ordered = bars.sort(["event_time", "symbol"])
    raw_timestamps = ordered["event_time"].unique(maintain_order=True).to_list()
    timestamps = [
        ensure_utc(ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts) for ts in raw_timestamps
    ]
    symbols = sorted(str(s) for s in ordered["symbol"].unique().to_list())
    sym_to_idx = {s: i for i, s in enumerate(symbols)}
    ts_to_idx = {ts: i for i, ts in enumerate(raw_timestamps)}

    n_t = len(timestamps)
    n_s = len(symbols)
    opens = np.full((n_t, n_s), np.nan, dtype=np.float64)
    highs = np.full((n_t, n_s), np.nan, dtype=np.float64)
    lows = np.full((n_t, n_s), np.nan, dtype=np.float64)
    closes = np.full((n_t, n_s), np.nan, dtype=np.float64)
    volumes = np.full((n_t, n_s), np.nan, dtype=np.float64)

    sym_indices = ordered["symbol"].replace_strict(sym_to_idx).to_numpy()
    # Map timestamps via join-free lookup on integer epoch microseconds.
    ev_list = ordered["event_time"].to_list()
    t_indices = np.fromiter((ts_to_idx[ts] for ts in ev_list), dtype=np.int64, count=len(ev_list))

    opens[t_indices, sym_indices] = ordered["open"].to_numpy()
    highs[t_indices, sym_indices] = ordered["high"].to_numpy()
    lows[t_indices, sym_indices] = ordered["low"].to_numpy()
    closes[t_indices, sym_indices] = ordered["close"].to_numpy()
    volumes[t_indices, sym_indices] = ordered["volume"].to_numpy()

    # Trailing volatility & ADV computed strictly backward (shifted by 1 bar!).
    sigmas = np.zeros((n_t, n_s), dtype=np.float64)
    advs = np.zeros((n_t, n_s), dtype=np.float64)

    if n_t > 1:
        with np.errstate(divide="ignore", invalid="ignore"):
            prev_c = closes[:-1]
            curr_c = closes[1:]
            log_ret = np.where((prev_c > 0.0) & (curr_c > 0.0), np.log(curr_c / prev_c), np.nan)
        csum_r = np.vstack([np.zeros((1, n_s)), np.cumsum(np.nan_to_num(log_ret), axis=0)])
        csum_r2 = np.vstack([np.zeros((1, n_s)), np.cumsum(np.nan_to_num(log_ret) ** 2, axis=0)])
        cnt_r = np.vstack(
            [np.zeros((1, n_s)), np.cumsum(np.isfinite(log_ret).astype(np.float64), axis=0)]
        )
        for t in range(2, n_t):
            lo_idx = max(0, t - 1 - vol_lookback)
            hi_idx = t - 1  # strictly prior bar close
            n_obs = cnt_r[hi_idx] - cnt_r[lo_idx]
            mean_r = np.where(
                n_obs > 1, (csum_r[hi_idx] - csum_r[lo_idx]) / np.maximum(n_obs, 1.0), 0.0
            )
            var_r = np.where(
                n_obs > 1,
                np.maximum(
                    0.0, (csum_r2[hi_idx] - csum_r2[lo_idx]) / np.maximum(n_obs, 1.0) - mean_r**2
                ),
                0.0,
            )
            sigmas[t] = np.sqrt(var_r)

        vol_clean = np.nan_to_num(volumes, nan=0.0)
        csum_v = np.vstack([np.zeros((1, n_s)), np.cumsum(vol_clean, axis=0)])
        cnt_v = np.vstack(
            [np.zeros((1, n_s)), np.cumsum(np.isfinite(volumes).astype(np.float64), axis=0)]
        )
        for t in range(1, n_t):
            lo_idx = max(0, t - adv_lookback)
            hi_idx = t  # strictly prior bars [t-adv_lookback, t)
            n_obs = cnt_v[hi_idx] - cnt_v[lo_idx]
            advs[t] = np.where(
                n_obs > 0, (csum_v[hi_idx] - csum_v[lo_idx]) / np.maximum(n_obs, 1.0), 0.0
            )

    return _MarketMatrix(
        timestamps=timestamps,
        symbols=symbols,
        sym_to_idx=sym_to_idx,
        opens=opens,
        highs=highs,
        lows=lows,
        closes=closes,
        volumes=volumes,
        sigmas=sigmas,
        advs=advs,
        bars_per_year=bars_per_year,
    )


class BacktestBarSlice:
    """Fast read-only snapshot of bar `t` with look-ahead guard."""

    __slots__ = ("_matrix", "_t", "timestamp")

    def __init__(self, matrix: _MarketMatrix, t: int) -> None:
        self._matrix = matrix
        self._t = t
        self.timestamp = matrix.timestamps[t]

    def symbols(self) -> list[str]:
        row = self._matrix.closes[self._t]
        return [self._matrix.symbols[i] for i in np.flatnonzero(np.isfinite(row))]

    def open(self, symbol: str) -> float | None:
        idx = self._matrix.sym_to_idx.get(symbol)
        if idx is None:
            return None
        val = float(self._matrix.opens[self._t, idx])
        return val if math.isfinite(val) else None

    def close(self, symbol: str) -> float | None:
        idx = self._matrix.sym_to_idx.get(symbol)
        if idx is None:
            return None
        val = float(self._matrix.closes[self._t, idx])
        return val if math.isfinite(val) else None

    def volume(self, symbol: str) -> float | None:
        idx = self._matrix.sym_to_idx.get(symbol)
        if idx is None:
            return None
        val = float(self._matrix.volumes[self._t, idx])
        return val if math.isfinite(val) else None

    def bar_at_offset(self, symbol: str, offset: int) -> float | None:
        """Read historical close at `t + offset`; raises `LookAheadError` if `offset > 0`."""
        if offset > 0:
            raise LookAheadError(f"Look-ahead blocked: offset {offset} > 0 peeks into the future")
        target_t = self._t + offset
        if target_t < 0:
            return None
        idx = self._matrix.sym_to_idx.get(symbol)
        if idx is None:
            return None
        val = float(self._matrix.closes[target_t, idx])
        return val if math.isfinite(val) else None


class BacktestDataView:
    """Strict point-in-time data view backing `ctx.data.get(..., as_of=ctx.now)`."""

    __slots__ = ("_get_now", "_get_t", "_matrix")

    def __init__(
        self,
        matrix: _MarketMatrix,
        get_now: object,
        get_t: object,
    ) -> None:
        self._matrix = matrix
        self._get_now = get_now
        self._get_t = get_t

    @property
    def symbols(self) -> list[str]:
        return self._matrix.symbols

    def _row(self, as_of: datetime, ago: int) -> int:
        """Bar index for `as_of` minus `ago` closed bars, refusing anything in the future."""
        now: datetime = self._get_now()  # type: ignore[operator]
        t_idx: int = self._get_t()  # type: ignore[operator]
        if ensure_utc(as_of) > now or ago < 0:
            raise LookAheadError(
                f"Look-ahead blocked: as_of={as_of.isoformat()} ago={ago} ctx.now={now.isoformat()}"
            )
        while t_idx >= 0 and self._matrix.timestamps[t_idx] > ensure_utc(as_of):
            t_idx -= 1
        return t_idx - ago

    def feature(
        self, name: str, window: int, *, as_of: datetime, ago: int = 0
    ) -> npt.NDArray[np.float64]:
        """One row of a causal indicator, one value per symbol, as known at `as_of`."""
        row = self._row(as_of, ago)
        if row < 0:
            return np.full(len(self._matrix.symbols), np.nan)
        values: npt.NDArray[np.float64] = self._matrix.indicator(name, window)[row].copy()
        return values

    def learned_scores(
        self, params: LearnedRank, symbols: list[str], *, as_of: datetime
    ) -> npt.NDArray[np.float64]:
        """Walk-forward model scores as known at `as_of`."""
        row = self._row(as_of, 0)
        values: npt.NDArray[np.float64] = self._matrix.ranker(params, symbols)[row].copy()
        return values

    def previous_time(self) -> datetime | None:
        t_idx: int = self._get_t()  # type: ignore[operator]
        return self._matrix.timestamps[t_idx - 1] if t_idx > 0 else None

    def get(
        self,
        symbols: list[str],
        *,
        as_of: datetime,
        lookback: int | None = None,
    ) -> pl.DataFrame:
        now: datetime = self._get_now()  # type: ignore[operator]
        t_idx: int = self._get_t()  # type: ignore[operator]
        as_of_utc = ensure_utc(as_of)
        if as_of_utc > now:
            raise LookAheadError(
                f"Look-ahead blocked: as_of={as_of_utc.isoformat()} > ctx.now={now.isoformat()}"
            )

        # Find highest bar index whose timestamp <= as_of_utc and <= current t_idx.
        end_idx = t_idx
        while end_idx >= 0 and self._matrix.timestamps[end_idx] > as_of_utc:
            end_idx -= 1
        if end_idx < 0:
            return pl.DataFrame(
                schema={
                    "symbol": pl.String(),
                    "event_time": pl.Datetime("us", "UTC"),
                    "open": pl.Float64(),
                    "high": pl.Float64(),
                    "low": pl.Float64(),
                    "close": pl.Float64(),
                    "volume": pl.Float64(),
                }
            )

        start_idx = max(0, end_idx - lookback + 1) if lookback is not None and lookback > 0 else 0
        ts_slice = self._matrix.timestamps[start_idx : end_idx + 1]

        chunks: list[pl.DataFrame] = []
        for sym in symbols:
            idx = self._matrix.sym_to_idx.get(sym)
            if idx is None:
                continue
            c_col = self._matrix.closes[start_idx : end_idx + 1, idx]
            valid = np.flatnonzero(np.isfinite(c_col))
            if valid.size == 0:
                continue
            chunks.append(
                pl.DataFrame(
                    {
                        "symbol": [sym] * int(valid.size),
                        "event_time": [ts_slice[int(i)] for i in valid],
                        "open": self._matrix.opens[start_idx : end_idx + 1, idx][valid],
                        "high": self._matrix.highs[start_idx : end_idx + 1, idx][valid],
                        "low": self._matrix.lows[start_idx : end_idx + 1, idx][valid],
                        "close": c_col[valid],
                        "volume": self._matrix.volumes[start_idx : end_idx + 1, idx][valid],
                    }
                )
            )
        if not chunks:
            return pl.DataFrame(
                schema={
                    "symbol": pl.String(),
                    "event_time": pl.Datetime("us", "UTC"),
                    "open": pl.Float64(),
                    "high": pl.Float64(),
                    "low": pl.Float64(),
                    "close": pl.Float64(),
                    "volume": pl.Float64(),
                }
            )
        return pl.concat(chunks, how="vertical").sort(["event_time", "symbol"])


class BacktestContext:
    """Mutable engine-controlled execution context passed to strategies."""

    def __init__(
        self,
        matrix: _MarketMatrix,
        account: PortfolioAccount,
        open_orders: dict[str, Order],
        last_price_vec: npt.NDArray[np.float64],
    ) -> None:
        self._matrix = matrix
        self._account = account
        self._open_orders = open_orders
        self._last_price_vec = last_price_vec
        self._t = 0
        self._now = matrix.timestamps[0]
        self._order_seq = 0
        self._rejected_orders = 0
        self._data = BacktestDataView(
            matrix=matrix,
            get_now=lambda: self._now,
            get_t=lambda: self._t,
        )

    def _advance(self, t: int) -> None:
        self._t = t
        self._now = self._matrix.timestamps[t]

    @property
    def now(self) -> datetime:
        return self._now

    @property
    def data(self) -> BacktestDataView:
        return self._data

    @property
    def cash(self) -> float:
        return self._account.cash

    @property
    def equity(self) -> float:
        return self._account.equity()

    def position_qty(self, symbol: str) -> float:
        pos = self._account.positions.get(symbol)
        return pos.quantity if pos is not None else 0.0

    def submit_order(
        self,
        symbol: str,
        side: OrderSide,
        quantity: float,
        *,
        order_type: OrderType = OrderType.MARKET,
        limit_price: float | None = None,
        stop_price: float | None = None,
        time_in_force: TimeInForce = TimeInForce.GTC,
        take_profit: float | None = None,
        stop_loss: float | None = None,
        strategy_name: str = "",
        hard_to_borrow: bool = False,
    ) -> str:
        self._order_seq += 1
        order_id = f"ord-{self._order_seq}"
        s_idx = self._matrix.sym_to_idx.get(symbol)
        last_px = float(self._last_price_vec[s_idx]) if s_idx is not None else 0.0
        est_price = limit_price or stop_price or last_px
        ok, reason = self._account.can_submit_order(
            symbol,
            side,
            quantity,
            est_price,
            hard_to_borrow=hard_to_borrow,
        )
        order = Order(
            order_id=order_id,
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            limit_price=limit_price,
            stop_price=stop_price,
            time_in_force=time_in_force,
            take_profit=take_profit,
            stop_loss=stop_loss,
            created_at=self._now,
            strategy_name=strategy_name,
            hard_to_borrow=hard_to_borrow,
            status=OrderStatus.ACCEPTED if ok else OrderStatus.REJECTED,
            reject_reason=reason,
        )
        if ok:
            self._open_orders[order_id] = order
        else:
            self._rejected_orders += 1
        return order_id

    def submit_targets(
        self, targets: dict[str, float], *, min_trade: float = 0.0, strategy_name: str = ""
    ) -> None:
        """Replace working orders with the trades that move the book to `targets` weights.

        Sells are queued before buys so their proceeds fund the buys at the same open.
        """
        for oid in list(self._open_orders):
            self.cancel_order(oid)
        equity = self.equity
        if equity <= 0.0:
            return
        held = {s for s, p in self._account.positions.items() if abs(p.quantity) > 1e-12}
        plan: list[tuple[float, str, float]] = []
        for sym in sorted(held | set(targets)):
            price = float(self._last_price_vec[self._matrix.sym_to_idx[sym]])
            if price <= 0.0:
                continue
            want, have = targets.get(sym, 0.0), self.position_qty(sym)
            change = want - have * price / equity
            if want > 0.0 and abs(change) < min_trade:
                continue
            qty = -have if want <= 0.0 else change * equity / price
            if abs(qty) * price >= 1.0:
                plan.append((change, sym, qty))
        for _change, sym, qty in sorted(plan):
            self._order_seq += 1
            order = Order(
                order_id=f"ord-{self._order_seq}",
                symbol=sym,
                side=OrderSide.BUY if qty > 0.0 else OrderSide.SELL,
                order_type=OrderType.MARKET,
                quantity=abs(qty),
                time_in_force=TimeInForce.GTC,
                created_at=self._now,
                strategy_name=strategy_name,
                status=OrderStatus.ACCEPTED,
            )
            self._open_orders[order.order_id] = order

    def cancel_order(self, order_id: str) -> bool:
        order = self._open_orders.pop(order_id, None)
        if order is None:
            return False
        order.status = OrderStatus.CANCELED
        return True


@dataclass(slots=True)
class BacktestResult:
    """Complete output of an event-driven backtest run."""

    strategy_name: str
    config: BacktestConfig
    equity_curve: list[EquityPoint]
    fills: list[Fill]
    trades: list[TradeRecord]
    signals: list[Signal]
    pdt_warnings: list[PDTWarning]
    cost_breakdown: dict[str, float]
    rejected_orders: int
    benchmark_curve: list[tuple[datetime, float]]
    elapsed_seconds: float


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


def latest_view(matrix: _MarketMatrix) -> tuple[BacktestDataView, datetime]:
    """Data view positioned on the newest closed bar, for live decisions."""
    t = len(matrix.timestamps) - 1
    now = matrix.timestamps[t]
    return BacktestDataView(matrix=matrix, get_now=lambda: now, get_t=lambda: t), now


class BacktestEngine:
    """Event-driven multi-asset backtest engine."""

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

            # 1) Match orders created on earlier bars against current bar OHLCV.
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

            # 2) Mark open positions to close & apply borrow / funding accruals.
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

            # 3) Record vectorized mark-to-market equity point.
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

            # 4) Call strategy once warmup is satisfied.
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
