"""Shared FastAPI dashboard state, strategy catalog, demo bars, and backtest runner."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import polars as pl
from fastapi import WebSocket

from helix.backtest import ALPACA_EQUITY_COSTS, BacktestConfig, BacktestEngine, compute_metrics
from helix.risk.limits import RiskLimits
from helix.strategies import (
    CrossSectionalMomentumStrategy,
    CryptoMomentumCarryStrategy,
    MeanReversionStrategy,
    TimeSeriesMomentumStrategy,
    VolatilityOverlayStrategy,
)
from helix.validation import deflated_sharpe_ratio

MANAGED_SECRET_KEYS = [
    "ALPACA_API_KEY",
    "ALPACA_SECRET_KEY",
    "CCXT_API_KEY",
    "CCXT_SECRET",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "FRED_API_KEY",
    "FINNHUB_API_KEY",
    "POLYGON_API_KEY",
    "TELEGRAM_BOT_TOKEN",
]

DEFAULT_STRATEGY_CATALOG: list[dict[str, Any]] = [
    {
        "id": "ts_momentum",
        "name": "Time-Series Momentum",
        "stage": "research",
        "enabled": True,
        "params": {"lookbacks": [21, 63, 126, 252], "target_vol": 0.12},
        "paper_days": 0,
    },
    {
        "id": "xs_momentum_12_1",
        "name": "Cross-Sectional Momentum (12-1)",
        "stage": "research",
        "enabled": True,
        "params": {"lookback": 252, "skip_bars": 21},
        "paper_days": 0,
    },
    {
        "id": "mean_reversion_rsi2",
        "name": "Mean Reversion (RSI2 + BB)",
        "stage": "research",
        "enabled": True,
        "params": {"rsi_entry": 15, "trend_window": 200},
        "paper_days": 0,
    },
    {
        "id": "pairs_stat_arb",
        "name": "Pairs / Kalman Stat-Arb",
        "stage": "research",
        "enabled": False,
        "params": {"z_window": 30, "entry_z": 2.0},
        "paper_days": 0,
    },
    {
        "id": "vol_overlay",
        "name": "Volatility Targeting Overlay",
        "stage": "research",
        "enabled": True,
        "params": {"target_vol": 0.12, "vol_window": 20},
        "paper_days": 0,
    },
    {
        "id": "crypto_momentum_carry",
        "name": "Crypto Funding / Carry / Momentum",
        "stage": "research",
        "enabled": False,
        "params": {"fast_window": 14, "slow_window": 60},
        "paper_days": 0,
    },
    {
        "id": "ml_meta_lgbm",
        "name": "LightGBM Meta-Model",
        "stage": "research",
        "enabled": False,
        "params": {"n_splits": 5, "embargo_pct": 0.02},
        "paper_days": 0,
    },
    {
        "id": "regime_gmm",
        "name": "GMM Regime Allocator",
        "stage": "research",
        "enabled": True,
        "params": {"n_components": 3},
        "paper_days": 0,
    },
]


def generate_demo_bars(symbol: str = "SPY", count: int = 500) -> list[dict[str, Any]]:
    """Deterministic OHLCV series clearly labeled `demo: true` when no store bars exist."""
    n = max(10, min(count, 100_000))
    seed = sum(ord(ch) for ch in symbol.upper()) + 42
    rng = np.random.default_rng(seed)
    rets = rng.normal(0.0002, 0.009, size=n)
    closes = 450.0 * np.exp(np.cumsum(rets))
    opens = np.concatenate([[450.0], closes[:-1]])
    spreads = np.abs(rng.normal(0.0, 0.003, size=n))
    highs = np.maximum(opens, closes) * (1.0 + spreads)
    lows = np.minimum(opens, closes) * (1.0 - spreads)
    vols = rng.integers(500_000, 5_000_000, size=n)

    base_ts = int(datetime(2020, 1, 1, tzinfo=UTC).timestamp())
    step = 86_400 if n <= 5_000 else 60
    bars: list[dict[str, Any]] = []
    for i in range(n):
        bars.append(
            {
                "time": base_ts + i * step,
                "open": round(float(opens[i]), 2),
                "high": round(float(highs[i]), 2),
                "low": round(float(lows[i]), 2),
                "close": round(float(closes[i]), 2),
                "volume": int(vols[i]),
            }
        )
    return bars


def run_demo_backtest(
    strategy_id: str, symbol: str = "SPY", bars_count: int = 360
) -> dict[str, Any]:
    """Execute a real Phase 2 backtest over demo bars so the UI runner works out of the box."""
    raw = generate_demo_bars(symbol, count=max(260, min(bars_count, 2000)))
    start = datetime(2020, 1, 2, tzinfo=UTC)
    times = [start + timedelta(days=i) for i in range(len(raw))]
    frame = pl.DataFrame(
        {
            "symbol": [symbol.upper()] * len(raw),
            "event_time": times,
            "open": [r["open"] for r in raw],
            "high": [r["high"] for r in raw],
            "low": [r["low"] for r in raw],
            "close": [r["close"] for r in raw],
            "volume": [float(r["volume"]) for r in raw],
        }
    )
    strat: Any
    if strategy_id == "mean_reversion_rsi2":
        strat = MeanReversionStrategy([symbol.upper()], trend_window=50)
    elif strategy_id == "xs_momentum_12_1":
        strat = CrossSectionalMomentumStrategy([symbol.upper()], lookback=126, skip_bars=21)
    elif strategy_id == "vol_overlay":
        strat = VolatilityOverlayStrategy(symbol.upper())
    elif strategy_id == "crypto_momentum_carry":
        strat = CryptoMomentumCarryStrategy([symbol.upper()])
    else:
        strat = TimeSeriesMomentumStrategy([symbol.upper()], lookbacks=(21, 63, 126))

    res = BacktestEngine(
        BacktestConfig(initial_cash=100_000.0, cost_model=ALPACA_EQUITY_COSTS)
    ).run(frame, strat, benchmark_symbol=symbol.upper())
    m = compute_metrics(res)
    eq = np.array([pt.equity for pt in res.equity_curve], dtype=np.float64)
    rets = eq[1:] / eq[:-1] - 1.0 if eq.size > 1 else np.zeros(1)
    dsr = deflated_sharpe_ratio(rets, num_trials=5)
    return {
        "strategy_id": strategy_id,
        "symbol": symbol.upper(),
        "demo_data": True,
        "created_at": datetime.now(tz=UTC).isoformat(),
        "metrics": m.model_dump(),
        "dsr": round(dsr.dsr, 4),
        "pbo_estimate": None,
        "equity_curve": [
            {"timestamp": pt.timestamp.isoformat(), "equity": round(pt.equity, 2)}
            for pt in res.equity_curve[:: max(1, len(res.equity_curve) // 120)]
        ],
    }


def is_risk_loosened(current: RiskLimits, proposed: RiskLimits) -> bool:
    """Return True if any risk limit becomes more permissive."""
    return (
        proposed.max_position_pct > current.max_position_pct
        or proposed.max_order_notional > current.max_order_notional
        or proposed.max_gross_exposure_pct > current.max_gross_exposure_pct
        or proposed.max_net_exposure_pct > current.max_net_exposure_pct
        or proposed.max_leverage > current.max_leverage
        or proposed.max_daily_loss_pct > current.max_daily_loss_pct
        or proposed.max_drawdown_pct > current.max_drawdown_pct
        or proposed.max_orders_per_minute > current.max_orders_per_minute
    )


class DashboardState:
    """In-process runtime state backing the dashboard REST + WebSocket endpoints."""

    def __init__(self) -> None:
        self.strategies: list[dict[str, Any]] = [dict(s) for s in DEFAULT_STRATEGY_CATALOG]
        self.backtest_runs: list[dict[str, Any]] = []
        self.role_providers: dict[str, str] = {
            "news_analyst": "ollama",
            "filings_analyst": "ollama",
            "macro_analyst": "ollama",
            "trade_explainer": "ollama",
            "research_assistant": "ollama",
            "daily_briefing": "ollama",
        }
        self.risk_limits = RiskLimits()
        self.ws_clients: list[WebSocket] = []
