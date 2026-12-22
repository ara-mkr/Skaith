"""Rule-based request parser used when no AI model is connected. Always labelled as such."""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from helix.research.catalog import CATALOG, UNIVERSES
from helix.research.spec import StrategySpec

_TICKERS = {s for u in UNIVERSES for s in u.symbols} | {"QQQ", "IWM", "DIA", "VTI", "AGG", "SLV"}
_COINS = {
    "bitcoin": "BTC/USD",
    "btc": "BTC/USD",
    "ethereum": "ETH/USD",
    "eth": "ETH/USD",
    "solana": "SOL/USD",
    "sol": "SOL/USD",
}
_INTENTS: list[tuple[str, str]] = [
    (r"machine.?learn|\bml\b|\bmodel rank|gradient", "ml_sector_rank"),
    (r"sector", "sector_momentum"),
    (r"breakout|new high|donchian|turtle", "breakout_55"),
    (r"dip|pull.?back|oversold|rsi|mean.?revers|bounce", "rsi2_pullback"),
    (r"risk parity|balanced|all.?weather|diversif", "risk_parity"),
    (r"rotat|dual momentum|relative strength|momentum", "dual_momentum"),
    (r"trend|moving average|\bsma\b|golden cross", "trend_200"),
    (r"crypto|bitcoin|\bbtc\b|ethereum|\beth\b", "crypto_trend"),
]


def mentioned_symbols(text: str) -> list[str]:
    """Known tickers and coins named in the text, in order."""
    found: list[str] = []
    for word in re.findall(r"[A-Za-z]{2,}(?:/USD)?", text):
        sym = _COINS.get(word.lower()) or (word if word in _TICKERS else None)
        if sym and sym not in found:
            found.append(sym)
    return found


def parse_request(text: str) -> dict[str, Any]:
    """Map a plain-English request to one copilot action."""
    low = text.lower()
    if re.search(r"\b(search|find|discover|explore|look for|optimi[sz]e)\b", low) and re.search(
        r"strateg|idea|edge|best|something", low
    ):
        universe = next(
            (
                uid
                for uid, pattern in [
                    ("crypto", r"crypto|bitcoin|coin"),
                    ("sectors", r"sector"),
                    ("mega_caps", r"stock|mega|tech"),
                    ("us_index", r"index|s&p|nasdaq"),
                ]
                if re.search(pattern, low)
            ),
            "cross_asset",
        )
        return {"action": "search", "universe_id": universe}
    strategy_id = next((sid for pattern, sid in _INTENTS if re.search(pattern, low)), None)
    symbols = mentioned_symbols(text)
    if strategy_id is None and symbols:
        if re.search(r"price|how is|how's|doing|chart|quote", low):
            return {"action": "market", "symbols": symbols}
        strategy_id = "crypto_trend" if "/" in symbols[0] else "trend_200"
    if strategy_id is None:
        return {"action": "answer"}
    return {"action": "test_strategy", "strategy": customise(strategy_id, text, symbols)}


def customise(strategy_id: str, text: str, symbols: list[str]) -> StrategySpec:
    """Start from a catalog strategy and apply the details that were actually stated."""
    base = CATALOG[strategy_id]
    if strategy_id == "trend_200" and symbols and "/" in symbols[0]:
        base = CATALOG["crypto_trend"]
    raw = base.model_dump(mode="json")
    low, changed = text.lower(), False
    if symbols and base.signal.kind == "rules":
        same_class = [s for s in symbols if ("/" in s) == ("/" in symbols[0])]
        raw["universe"], raw["benchmark"] = (
            same_class,
            "BTC/USD" if "/" in same_class[0] else "SPY",
        )
        changed = raw["universe"] != list(base.universe)
    if (m := re.search(r"(\d{2,3})[- ]?day (?:moving )?(?:average|sma|ma|trend)", low)) and (
        base.signal.kind == "rules"
    ):
        days = min(max(int(m.group(1)), 2), 400)
        for cond in [*raw["signal"]["entry"], *raw["signal"]["exit"]]:
            right = cond["right"]
            if isinstance(right, dict) and right["indicator"] == "sma" and right["window"] >= 50:
                right["window"], changed = days, True
    if m := re.search(r"(\d{1,2}(?:\.\d+)?)\s*% (trailing )?stop", low) or re.search(
        r"(trailing )?stop(?:[- ]loss)?(?: of| at)? (\d{1,2}(?:\.\d+)?)\s*%", low
    ):
        number = next(g for g in m.groups() if g and g[0].isdigit())
        key = "trailing_stop" if "trailing" in m.group(0) else "stop_loss"
        raw["exits"][key], changed = float(number) / 100, True
    if m := re.search(r"take profit(?: of| at)? (\d{1,3})\s*%", low):
        raw["exits"]["take_profit"], changed = float(m.group(1)) / 100, True
    for word in ("daily", "weekly", "monthly"):
        if word in low and raw["rebalance"] != word:
            raw["rebalance"], changed = word, True
    if not changed:
        return base
    raw["name"] = f"{base.name} (custom)"
    try:
        return StrategySpec.model_validate(raw)
    except ValidationError:
        return base


CAPABILITIES = (
    "I can test a strategy you describe, search for new ones, look up markets, and explain "
    'reports. Try "buy dips in QQQ above the 200-day average with a 5% stop", "find a crypto '
    'strategy", or "how is SPY doing?".'
)
