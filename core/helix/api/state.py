"""Shared FastAPI dashboard state, strategy catalog, demo bars, and backtest runner."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import polars as pl
from fastapi import WebSocket

from helix.ai.ensemble_router import EnsembleConfig
from helix.backtest import ALPACA_EQUITY_COSTS, BacktestConfig, BacktestEngine, compute_metrics
from helix.data.sources.free_market import fetch_free_bars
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


TIMEFRAME_STEPS: dict[str, int] = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3_600,
    "4h": 14_400,
    "1D": 86_400,
    "1W": 604_800,
}

WATCHLIST_UNIVERSE: list[tuple[str, str, str, float]] = [
    ("SPY", "SPDR S&P 500 ETF", "ETF", 450.0),
    ("QQQ", "Invesco QQQ Trust", "ETF", 485.0),
    ("IWM", "iShares Russell 2000", "ETF", 218.0),
    ("TLT", "iShares 20+ Yr Treasury", "ETF", 92.5),
    ("GLD", "SPDR Gold Shares", "ETF", 248.0),
    ("AAPL", "Apple Inc.", "Equity", 228.0),
    ("MSFT", "Microsoft Corp.", "Equity", 422.0),
    ("NVDA", "NVIDIA Corp.", "Equity", 136.0),
    ("META", "Meta Platforms Inc.", "Equity", 582.0),
    ("BTC/USD", "Bitcoin / USD", "Crypto", 68_400.0),
    ("ETH/USD", "Ethereum / USD", "Crypto", 3_420.0),
    ("SOL/USD", "Solana / USD", "Crypto", 184.0),
]

_BASE_PRICES: dict[str, float] = {sym: px for sym, _n, _c, px in WATCHLIST_UNIVERSE}


def generate_demo_bars(
    symbol: str = "SPY",
    count: int = 500,
    timeframe: str = "1D",
) -> list[dict[str, Any]]:
    """Deterministic OHLCV series clearly labeled `demo: true` when no store bars exist."""
    sym = symbol.upper()
    n = max(10, min(count, 100_000))
    tf = timeframe if timeframe in TIMEFRAME_STEPS else "1D"
    tf_scale = (TIMEFRAME_STEPS[tf] / 86_400.0) ** 0.5
    seed = sum(ord(ch) for ch in sym) + 42
    rng = np.random.default_rng(seed)
    drift = 0.0002 * tf_scale
    vol = (0.018 if "/" in sym else 0.009) * tf_scale
    base_price = _BASE_PRICES.get(sym, 150.0)
    rets = rng.normal(drift, vol, size=n)
    closes = base_price * np.exp(np.cumsum(rets))
    opens = np.concatenate([[base_price], closes[:-1]])
    spreads = np.abs(rng.normal(0.0, vol * 0.35, size=n))
    highs = np.maximum(opens, closes) * (1.0 + spreads)
    lows = np.minimum(opens, closes) * (1.0 - spreads)
    vols = rng.integers(500_000, 5_000_000, size=n)

    base_ts = int(datetime(2020, 1, 1, tzinfo=UTC).timestamp())
    step = 60 if n > 5_000 and tf == "1D" else TIMEFRAME_STEPS[tf]
    digits = 2 if base_price >= 10 else 4
    bars: list[dict[str, Any]] = []
    for i in range(n):
        bars.append(
            {
                "time": base_ts + i * step,
                "open": round(float(opens[i]), digits),
                "high": round(float(highs[i]), digits),
                "low": round(float(lows[i]), digits),
                "close": round(float(closes[i]), digits),
                "volume": int(vols[i]),
            }
        )
    return bars


def _compute_rsi14(closes: list[float], period: int = 14) -> float:
    if len(closes) <= period:
        return 50.0
    deltas = np.diff(np.array(closes[-(period * 3) :], dtype=np.float64))
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = float(np.mean(gains[-period:]))
    avg_loss = float(np.mean(losses[-period:]))
    if avg_loss <= 1e-12:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 1)


def build_demo_watchlist(*, allow_live_free: bool = False) -> list[dict[str, Any]]:
    """Compute watchlist stats from live zero-key feeds when enabled, else demo bars."""
    rows: list[dict[str, Any]] = []
    for sym, name, asset_class, _base in WATCHLIST_UNIVERSE:
        live = fetch_free_bars(sym, count=90, timeframe="1D") if allow_live_free else None
        if live is not None:
            bars, source = live
            is_demo = False
        else:
            bars = generate_demo_bars(sym, count=90, timeframe="1D")
            source = "demo"
            is_demo = True
        last_bar = bars[-1]
        prev_bar = bars[-2]
        closes = [float(b["close"]) for b in bars]
        vols = [float(b["volume"]) for b in bars[-21:-1]]
        avg_vol = sum(vols) / len(vols) if vols else float(last_bar["volume"])
        change = float(last_bar["close"]) - float(prev_bar["close"])
        change_pct = (change / float(prev_bar["close"])) if prev_bar["close"] else 0.0
        rows.append(
            {
                "symbol": sym,
                "name": name,
                "asset_class": asset_class,
                "last": last_bar["close"],
                "change": round(change, 2),
                "change_pct": round(change_pct * 100.0, 2),
                "volume": int(last_bar["volume"]),
                "rvol": round(float(last_bar["volume"]) / avg_vol, 2) if avg_vol > 0 else 1.0,
                "rsi14": _compute_rsi14(closes),
                "high": last_bar["high"],
                "low": last_bar["low"],
                "sparkline": closes[-28:],
                "demo": is_demo,
                "source": source,
            }
        )
    return rows


def _compute_monthly_returns(curve: list[tuple[datetime, float]]) -> list[dict[str, Any]]:
    by_ym: dict[tuple[int, int], tuple[float, float]] = {}
    for ts, eq in curve:
        key = (ts.year, ts.month)
        if key not in by_ym:
            by_ym[key] = (eq, eq)
        else:
            by_ym[key] = (by_ym[key][0], eq)
    out: list[dict[str, Any]] = []
    prev_end: float | None = None
    for (year, month), (first_eq, last_eq) in sorted(by_ym.items()):
        base = prev_end if prev_end is not None else first_eq
        ret = (last_eq / base - 1.0) if base > 0 else 0.0
        out.append({"year": year, "month": month, "return_pct": round(ret * 100.0, 2)})
        prev_end = last_eq
    return out


def run_demo_backtest(
    strategy_id: str, symbol: str = "SPY", bars_count: int = 360
) -> dict[str, Any]:
    """Execute a real Phase 2 backtest over demo bars so the UI runner works out of the box."""
    raw = generate_demo_bars(symbol, count=max(260, min(bars_count, 2000)), timeframe="1D")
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

    stride = max(1, len(res.equity_curve) // 180)
    sampled = res.equity_curve[::stride]
    raw_by_ts = {t: float(r["close"]) for t, r in zip(times, raw, strict=False)}
    bench0 = raw_by_ts.get(sampled[0].timestamp, float(raw[0]["close"])) if sampled else 1.0

    peak = 0.0
    drawdown_curve: list[dict[str, Any]] = []
    benchmark_curve: list[dict[str, Any]] = []
    for pt in sampled:
        peak = max(peak, pt.equity)
        dd = (pt.equity / peak - 1.0) if peak > 0 else 0.0
        drawdown_curve.append({"timestamp": pt.timestamp.isoformat(), "drawdown": round(dd, 5)})
        b_px = raw_by_ts.get(pt.timestamp, bench0)
        b_eq = 100_000.0 * (b_px / bench0) if bench0 > 0 else 100_000.0
        benchmark_curve.append({"timestamp": pt.timestamp.isoformat(), "equity": round(b_eq, 2)})

    monthly = _compute_monthly_returns([(pt.timestamp, pt.equity) for pt in res.equity_curve])
    trades = [
        {
            "fill_id": f.fill_id,
            "timestamp": f.timestamp.isoformat(),
            "symbol": f.symbol,
            "side": f.side.value,
            "quantity": round(f.quantity, 4),
            "price": round(f.price, 2),
            "total_cost": round(f.total_cost, 2),
        }
        for f in res.fills[:80]
    ]

    return {
        "strategy_id": strategy_id,
        "symbol": symbol.upper(),
        "bars_count": len(raw),
        "demo_data": True,
        "created_at": datetime.now(tz=UTC).isoformat(),
        "metrics": m.model_dump(),
        "dsr": round(dsr.dsr, 4),
        "pbo_estimate": None,
        "equity_curve": [
            {"timestamp": pt.timestamp.isoformat(), "equity": round(pt.equity, 2)} for pt in sampled
        ],
        "benchmark_curve": benchmark_curve,
        "drawdown_curve": drawdown_curve,
        "monthly_returns": monthly,
        "trades": trades,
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
        self.ensemble_config = EnsembleConfig()
        self.ws_clients: list[WebSocket] = []
