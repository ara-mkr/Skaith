from __future__ import annotations

from helix.domain.types import (
    AssetClass,
)


def asset_class_for_symbol(symbol: str, source: str) -> AssetClass:
    """Best-effort asset class classification for store metadata."""
    upper = symbol.upper()
    if source.lower() == "ccxt" or "/" in upper:
        return AssetClass.CRYPTO
    if upper in {
        "SPY",
        "QQQ",
        "IWM",
        "DIA",
        "TLT",
        "IEF",
        "GLD",
        "SLV",
        "XLF",
        "XLK",
        "XLE",
        "XLV",
        "XLI",
        "XLY",
        "XLP",
        "XLU",
        "XLB",
        "XLRE",
        "VTI",
        "EFA",
        "EEM",
    }:
        return AssetClass.ETF
    return AssetClass.EQUITY
