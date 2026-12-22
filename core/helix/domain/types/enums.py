from __future__ import annotations

from datetime import timedelta
from enum import StrEnum


class AssetClass(StrEnum):
    EQUITY = "equity"
    ETF = "etf"
    CRYPTO = "crypto"
    MACRO = "macro"


class Timeframe(StrEnum):
    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    M30 = "30m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"

    @property
    def duration(self) -> timedelta:
        """Exact bar duration used to derive conservative default known_time."""
        mapping: dict[Timeframe, timedelta] = {
            Timeframe.M1: timedelta(minutes=1),
            Timeframe.M5: timedelta(minutes=5),
            Timeframe.M15: timedelta(minutes=15),
            Timeframe.M30: timedelta(minutes=30),
            Timeframe.H1: timedelta(hours=1),
            Timeframe.H4: timedelta(hours=4),
            Timeframe.D1: timedelta(days=1),
        }
        return mapping[self]

    @property
    def bars_per_year_equity(self) -> int:
        mapping: dict[Timeframe, int] = {
            Timeframe.M1: 252 * 390,
            Timeframe.M5: 252 * 78,
            Timeframe.M15: 252 * 26,
            Timeframe.M30: 252 * 13,
            Timeframe.H1: 252 * 7,
            Timeframe.H4: 252 * 2,
            Timeframe.D1: 252,
        }
        return mapping[self]

    @property
    def bars_per_year_crypto(self) -> int:
        """Approximate 24/7 crypto bars per calendar year."""
        return int(timedelta(days=365) / self.duration)


class CorporateActionType(StrEnum):
    SPLIT = "split"
    REVERSE_SPLIT = "reverse_split"
    DIVIDEND = "dividend"
