"""Strategy 4: Pairs / stat-arb with cointegration screen and Kalman-filter hedge ratio."""

from __future__ import annotations

import math

import numpy as np
import numpy.typing as npt
import polars as pl

from helix.domain.trading import OrderSide, Signal
from helix.strategies.base import BarSlice, Context


def engle_granger_stat(
    y: npt.NDArray[np.float64],
    x: npt.NDArray[np.float64],
) -> tuple[float, float, float]:
    """Return (hedge_ratio_beta, intercept, DF t-statistic) on residual stationarity.

    More negative DF t-statistic (e.g. < -2.86) suggests stronger mean-reversion / cointegration.
    """
    n = min(y.size, x.size)
    if n < 20:
        return 1.0, 0.0, 0.0
    yy = y[-n:]
    xx = x[-n:]
    design = np.column_stack([xx, np.ones(n)])
    coef, *_ = np.linalg.lstsq(design, yy, rcond=None)
    beta, alpha = float(coef[0]), float(coef[1])
    resid = yy - (beta * xx + alpha)
    dy = np.diff(resid)
    lag = resid[:-1]
    denom = float(np.dot(lag, lag))
    if denom <= 1e-12:
        return beta, alpha, 0.0
    phi = float(np.dot(lag, dy) / denom)
    err = dy - phi * lag
    s2 = float(np.dot(err, err) / max(n - 3, 1))
    se = math.sqrt(max(s2 / denom, 1e-12))
    return beta, alpha, phi / se


class KalmanHedgeFilter:
    """1D+intercept online Kalman filter estimating dynamic hedge ratio `y_t = b_t * x_t + a_t`."""

    def __init__(self, delta: float = 1e-4, obs_var: float = 1e-3) -> None:
        self.delta = delta
        self.obs_var = obs_var
        self.theta = np.zeros(2, dtype=np.float64)  # [beta, alpha]
        self.cov = np.eye(2, dtype=np.float64)
        self.proc_cov = (delta / (1.0 - delta)) * np.eye(2, dtype=np.float64)

    def update(self, x: float, y: float) -> tuple[float, float, float]:
        """Update filter with `(x, y)` and return `(beta, alpha, spread_residual)`."""
        h = np.array([x, 1.0], dtype=np.float64)
        self.cov = self.cov + self.proc_cov
        pred = float(np.dot(h, self.theta))
        resid = y - pred
        s = float(h @ self.cov @ h + self.obs_var)
        gain = (self.cov @ h) / max(s, 1e-12)
        self.theta = self.theta + gain * resid
        self.cov = self.cov - np.outer(gain, h) @ self.cov
        return float(self.theta[0]), float(self.theta[1]), resid


class PairsStatArbStrategy:
    """Trades spread z-score between two symbols using an online Kalman hedge ratio."""

    def __init__(
        self,
        sym_y: str,
        sym_x: str,
        *,
        z_window: int = 30,
        entry_z: float = 2.0,
        exit_z: float = 0.5,
        pair_notional_pct: float = 0.40,
        min_coint_tstat: float = -2.0,
    ) -> None:
        self.name = f"pairs_{sym_y}_{sym_x}"
        self.sym_y = sym_y
        self.sym_x = sym_x
        self.z_window = z_window
        self.entry_z = entry_z
        self.exit_z = exit_z
        self.pair_notional_pct = pair_notional_pct
        self.min_coint_tstat = min_coint_tstat
        self._kalman = KalmanHedgeFilter()
        self._spreads: list[float] = []

    def warmup_bars(self) -> int:
        return self.z_window

    def on_bar(self, ctx: Context, bars: BarSlice) -> list[Signal]:
        px_y = bars.close(self.sym_y)
        px_x = bars.close(self.sym_x)
        if px_y is None or px_x is None:
            return []

        beta, _alpha, spread = self._kalman.update(px_x, px_y)
        self._spreads.append(spread)
        if len(self._spreads) < self.z_window:
            return []

        window = np.array(self._spreads[-self.z_window :], dtype=np.float64)
        std = float(np.std(window, ddof=1))
        if std <= 1e-12:
            return []
        z = float((spread - float(np.mean(window))) / std)

        # Gate new entries on trailing cointegration t-stat.
        hist = ctx.data.get(
            [self.sym_y, self.sym_x], as_of=ctx.now, lookback=max(60, self.z_window * 2)
        )
        y_arr = hist.filter(pl.col("symbol") == self.sym_y)["close"].to_numpy()
        x_arr = hist.filter(pl.col("symbol") == self.sym_x)["close"].to_numpy()
        _, _, tstat = engle_granger_stat(y_arr, x_arr)

        pos_y = ctx.position_qty(self.sym_y)
        pos_x = ctx.position_qty(self.sym_x)
        leg_dollars = ctx.equity * (self.pair_notional_pct * 0.5)
        hedge_beta = max(0.25, min(4.0, abs(beta)))

        if pos_y == 0.0 and tstat <= self.min_coint_tstat:
            qty_y = float(math.floor(leg_dollars / px_y))
            qty_x = float(math.floor((leg_dollars * hedge_beta) / px_x))
            if qty_y < 1.0 or qty_x < 1.0:
                return []
            if z >= self.entry_z:
                # Spread too high: short Y, long X.
                ctx.submit_order(self.sym_y, OrderSide.SELL, qty_y, strategy_name=self.name)
                ctx.submit_order(self.sym_x, OrderSide.BUY, qty_x, strategy_name=self.name)
                return [
                    Signal(self.sym_y, ctx.now, -1.0, self.name, metadata={"z": z, "tstat": tstat}),
                    Signal(self.sym_x, ctx.now, 1.0, self.name, metadata={"z": z, "tstat": tstat}),
                ]
            if z <= -self.entry_z:
                # Spread too low: long Y, short X.
                ctx.submit_order(self.sym_y, OrderSide.BUY, qty_y, strategy_name=self.name)
                ctx.submit_order(self.sym_x, OrderSide.SELL, qty_x, strategy_name=self.name)
                return [
                    Signal(self.sym_y, ctx.now, 1.0, self.name, metadata={"z": z, "tstat": tstat}),
                    Signal(self.sym_x, ctx.now, -1.0, self.name, metadata={"z": z, "tstat": tstat}),
                ]
        elif pos_y != 0.0 and abs(z) <= self.exit_z:
            ctx.submit_order(
                self.sym_y,
                OrderSide.SELL if pos_y > 0.0 else OrderSide.BUY,
                abs(pos_y),
                strategy_name=self.name,
            )
            if pos_x != 0.0:
                ctx.submit_order(
                    self.sym_x,
                    OrderSide.SELL if pos_x > 0.0 else OrderSide.BUY,
                    abs(pos_x),
                    strategy_name=self.name,
                )
            return [
                Signal(self.sym_y, ctx.now, 0.0, self.name, metadata={"z": z}),
                Signal(self.sym_x, ctx.now, 0.0, self.name, metadata={"z": z}),
            ]
        return []
