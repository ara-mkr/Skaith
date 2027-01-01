"""Market watchlist and small helpers shared by the API."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import numpy as np

from helix.data.sources.free_market import fetch_free_bars
from helix.risk.limits import RiskLimits

MANAGED_SECRET_KEYS = [
    "ALPACA_API_KEY",
    "ALPACA_SECRET_KEY",
    "ALPACA_LIVE_API_KEY",
    "ALPACA_LIVE_SECRET_KEY",
    "ALPACA_OAUTH_CLIENT_ID",
    "ALPACA_OAUTH_CLIENT_SECRET",
    "ALPACA_OAUTH_TOKEN",
    "ALPACA_LIVE_OAUTH_TOKEN",
    "CCXT_API_KEY",
    "CCXT_SECRET",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "OPENROUTER_API_KEY",
    "KIMI_API_KEY",
    "META_API_KEY",
    "XAI_API_KEY",
    "FRED_API_KEY",
    "FINNHUB_API_KEY",
    "POLYGON_API_KEY",
    "TELEGRAM_BOT_TOKEN",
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

WATCHLIST_UNIVERSE: list[tuple[str, str, str]] = [
    ("SPY", "SPDR S&P 500 ETF", "ETF"),
    ("QQQ", "Invesco QQQ Trust", "ETF"),
    ("IWM", "iShares Russell 2000", "ETF"),
    ("TLT", "iShares 20+ Yr Treasury", "ETF"),
    ("GLD", "SPDR Gold Shares", "ETF"),
    ("AAPL", "Apple Inc.", "Equity"),
    ("MSFT", "Microsoft Corp.", "Equity"),
    ("NVDA", "NVIDIA Corp.", "Equity"),
    ("META", "Meta Platforms Inc.", "Equity"),
    ("BTC/USD", "Bitcoin / USD", "Crypto"),
    ("ETH/USD", "Ethereum / USD", "Crypto"),
    ("SOL/USD", "Solana / USD", "Crypto"),
]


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


def _watch_row(item: tuple[str, str, str]) -> dict[str, Any]:
    symbol, name, asset_class = item
    row: dict[str, Any] = {"symbol": symbol, "name": name, "asset_class": asset_class}
    found = fetch_free_bars(symbol, count=90, timeframe="1D")
    if found is None:
        return {**row, "available": False}
    bars, source = found
    last, previous = bars[-1], bars[-2]
    closes = [float(b["close"]) for b in bars]
    volumes = [float(b["volume"]) for b in bars[-21:-1]]
    average = sum(volumes) / len(volumes)
    change = float(last["close"]) - float(previous["close"])
    return {
        **row,
        "available": True,
        "last": last["close"],
        "change": round(change, 4),
        "change_pct": round(change / float(previous["close"]) * 100.0, 2),
        "volume": int(last["volume"]),
        "rvol": round(float(last["volume"]) / average, 2) if average > 0 else None,
        "rsi14": _compute_rsi14(closes),
        "high": last["high"],
        "low": last["low"],
        "sparkline": closes[-28:],
        "source": source,
    }


def build_watchlist() -> list[dict[str, Any]]:
    """Live watchlist rows. Symbols without a price say so instead of showing a stand-in."""
    with ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(_watch_row, WATCHLIST_UNIVERSE))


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
