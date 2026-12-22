"""Built-in strategies and universes. Each one states why it might work, and none is tuned.

Parameters are the textbook values from the cited literature, deliberately not optimised here:
the evidence report should judge the published idea, not our ability to fit a backtest.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from helix.data.history import is_crypto
from helix.research.spec import StrategySpec

SECTORS = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
CROSS_ASSET = ["SPY", "EFA", "EEM", "TLT", "IEF", "GLD", "DBC", "VNQ"]
MEGA_CAPS = [
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "JPM", "XOM",
    "JNJ", "PG", "UNH", "HD", "KO", "WMT", "CAT",
]  # fmt: skip
CRYPTO = ["BTC/USD", "ETH/USD", "SOL/USD"]


class Universe(BaseModel):
    """A named symbol list with an honest note about its biases."""

    id: str
    name: str
    symbols: list[str]
    benchmark: str
    warning: str = ""


UNIVERSES: list[Universe] = [
    Universe(id="cross_asset", name="Cross-asset ETFs", symbols=CROSS_ASSET, benchmark="SPY"),
    Universe(id="sectors", name="US sector ETFs", symbols=SECTORS, benchmark="SPY"),
    Universe(id="us_index", name="US index ETFs", symbols=["SPY", "QQQ", "IWM"], benchmark="SPY"),
    Universe(
        id="crypto",
        name="Major crypto",
        symbols=CRYPTO,
        benchmark="BTC/USD",
        warning=(
            "These coins were picked knowing they survived. Dead coins are missing, so any "
            "backtest on them is flattered."
        ),
    ),
    Universe(
        id="mega_caps",
        name="US mega-caps",
        symbols=MEGA_CAPS,
        benchmark="SPY",
        warning=(
            "Survivorship bias: these are today's winners, chosen with hindsight. Past results on "
            "this list are inflated and should not be trusted on their own."
        ),
    ),
]


def survivorship_warning(symbols: list[str]) -> str:
    """Explain the hindsight bias in a symbol list, or return an empty string."""
    known = {s for u in UNIVERSES if not u.warning for s in u.symbols}
    if all(is_crypto(s) for s in symbols):
        return "" if symbols == ["BTC/USD"] else UNIVERSES[3].warning
    singles = [s for s in symbols if s not in known and s not in _KNOWN_FUNDS]
    return UNIVERSES[4].warning if singles else ""


_KNOWN_FUNDS = {"QQQ", "IWM", "DIA", "VTI", "AGG", "BND", "HYG", "LQD", "SHY", "SLV", "UUP", "XLRE",
                "XLC", "BIL", "VEA", "VWO", "ACWI"}  # fmt: skip


def _op(indicator: str, window: int | None = None, multiplier: float = 1.0) -> dict[str, Any]:
    out: dict[str, Any] = {"indicator": indicator, "multiplier": multiplier}
    if window is not None:
        out["window"] = window
    return out


def _when(left: dict[str, Any], op: str, right: dict[str, Any] | float) -> dict[str, Any]:
    return {"left": left, "op": op, "right": right}


_RAW: dict[str, dict[str, Any]] = {
    "trend_200": {
        "name": "Index trend filter",
        "thesis": (
            "Own the index above its 200-day average and sit in cash below it. Large bear markets "
            "tend to unfold slowly, so a slow filter can skip much of the damage (Faber, 2007)."
        ),
        "universe": ["SPY"],
        "benchmark": "SPY",
        "signal": {
            "kind": "rules",
            "entry": [_when(_op("price"), "above", _op("sma", 200))],
            "exit": [_when(_op("price"), "below", _op("sma", 200, 0.98))],
        },
    },
    "dual_momentum": {
        "name": "Cross-asset dual momentum",
        "thesis": (
            "Each month hold the three strongest asset classes, and only if they are rising. "
            "Relative strength and trend persist over 3 to 12 months across markets "
            "(Asness, Moskowitz & Pedersen, 2013; Antonacci, 2014)."
        ),
        "universe": CROSS_ASSET,
        "benchmark": "SPY",
        "signal": {
            "kind": "rotation",
            "scores": [{"lookback": 63}, {"lookback": 126}, {"lookback": 252}],
            "top_k": 3,
        },
        "sizing": {"method": "inverse_vol", "vol_window": 60, "max_weight": 0.5},
        "rebalance": "monthly",
    },
    "sector_momentum": {
        "name": "Sector rotation",
        "thesis": (
            "Industries that led over the past year, skipping the latest month, tend to keep "
            "leading (Moskowitz & Grinblatt, 1999). Moves to cash when the market trend is down."
        ),
        "universe": SECTORS,
        "benchmark": "SPY",
        "signal": {"kind": "rotation", "scores": [{"lookback": 231}], "skip": 21, "top_k": 3},
        "regime": {
            "symbol": "SPY",
            "conditions": [_when(_op("price"), "above", _op("sma", 200))],
        },
        "rebalance": "monthly",
    },
    "rsi2_pullback": {
        "name": "Short-term pullback",
        "thesis": (
            "Buy sharp two-day dips in index ETFs that are in a long-term uptrend, and sell the "
            "bounce. Pays for supplying liquidity to forced sellers (Connors & Alvarez, 2009)."
        ),
        "universe": ["SPY", "QQQ", "IWM"],
        "benchmark": "SPY",
        "signal": {
            "kind": "rules",
            "entry": [
                _when(_op("price"), "above", _op("sma", 200)),
                _when(_op("rsi", 2), "below", 10.0),
            ],
            "exit": [_when(_op("price"), "above", _op("sma", 5))],
        },
        "exits": {"max_hold_bars": 10},
        "min_trade": 0.01,
    },
    "breakout_55": {
        "name": "Cross-asset breakout",
        "thesis": (
            "Buy 55-day highs and exit on 20-day lows, the classic trend-following rule. Many "
            "small losses pay for a few long trends (Hurst, Ooi & Pedersen, 2017)."
        ),
        "universe": CROSS_ASSET,
        "benchmark": "SPY",
        "signal": {
            "kind": "rules",
            "entry": [_when(_op("price"), "above", _op("highest", 55))],
            "exit": [_when(_op("price"), "below", _op("lowest", 20))],
        },
    },
    "risk_parity": {
        "name": "Balanced risk portfolio",
        "thesis": (
            "Hold stocks, bonds, gold and commodities so each contributes similar risk. Relies on "
            "diversification rather than on a forecast."
        ),
        "universe": ["SPY", "TLT", "IEF", "GLD", "DBC"],
        "benchmark": "SPY",
        "signal": {"kind": "allocation"},
        "sizing": {"method": "inverse_vol", "vol_window": 60},
        "rebalance": "monthly",
    },
    "crypto_trend": {
        "name": "Crypto trend, volatility targeted",
        "thesis": (
            "Hold coins only while they trend up, with positions shrunk when volatility is high. "
            "Crypto trends have been strong but the history is short."
        ),
        "universe": ["BTC/USD", "ETH/USD"],
        "benchmark": "BTC/USD",
        "signal": {
            "kind": "rules",
            "entry": [
                _when(_op("price"), "above", _op("sma", 50)),
                _when(_op("roc", 28), "above", 0.0),
            ],
            "exit": [_when(_op("price"), "below", _op("sma", 50, 0.97))],
        },
        "sizing": {"target_volatility": 0.4, "vol_window": 30},
        "min_trade": 0.05,
    },
    "ml_sector_rank": {
        "name": "Machine-learned sector ranking",
        "thesis": (
            "Gradient-boosted trees combine momentum, volatility and mean-reversion features to "
            "rank sectors by next-month relative return, retrained every six months on the past."
        ),
        "universe": SECTORS,
        "benchmark": "SPY",
        "signal": {"kind": "learned_rank", "horizon": 21, "top_k": 3},
        "rebalance": "monthly",
    },
}

CATALOG: dict[str, StrategySpec] = {k: StrategySpec.model_validate(v) for k, v in _RAW.items()}
