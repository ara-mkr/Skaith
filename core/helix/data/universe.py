"""Survivorship-aware asset universes with explicit bias disclosure."""

from __future__ import annotations

from datetime import UTC, date, datetime

from pydantic import BaseModel

from helix.data.store import DataStore
from helix.domain.types import AssetClass, UniverseMember


class UniverseSpec(BaseModel):
    """Metadata and disclosure for a named trading universe."""

    name: str
    description: str
    asset_class: AssetClass
    symbols: tuple[str, ...]
    survivorship_bias_free: bool
    bias_note: str


US_CORE_20_ETFS: UniverseSpec = UniverseSpec(
    name="us_core_20",
    description="20 liquid US index, sector, treasury, and commodity ETFs.",
    asset_class=AssetClass.ETF,
    symbols=(
        "SPY",
        "QQQ",
        "IWM",
        "DIA",
        "VTI",
        "EFA",
        "EEM",
        "TLT",
        "IEF",
        "SHY",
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
    ),
    survivorship_bias_free=False,
    bias_note=(
        "Static basket of surviving liquid ETFs. Not survivorship-bias-free for general "
        "single-stock research; replace with point-in-time index constituent snapshots "
        "(e.g., paid Polygon/Norgate/CRSP) before making survivorship-sensitive claims."
    ),
)

CRYPTO_LIQUID_MAJOR: UniverseSpec = UniverseSpec(
    name="crypto_liquid_major",
    description="Major spot crypto pairs quoted in USDT.",
    asset_class=AssetClass.CRYPTO,
    symbols=(
        "BTC/USDT",
        "ETH/USDT",
        "SOL/USDT",
        "BNB/USDT",
        "XRP/USDT",
        "ADA/USDT",
        "AVAX/USDT",
        "LINK/USDT",
        "DOT/USDT",
        "LTC/USDT",
    ),
    survivorship_bias_free=False,
    bias_note=(
        "Static basket of major surviving pairs. Excludes delisted/failed tokens "
        "(e.g., LUNA, FTT); document and adjust for survivorship bias in backtests."
    ),
)

BUILTIN_UNIVERSES: dict[str, UniverseSpec] = {
    US_CORE_20_ETFS.name: US_CORE_20_ETFS,
    CRYPTO_LIQUID_MAJOR.name: CRYPTO_LIQUID_MAJOR,
}


def seed_builtin_universe(
    store: DataStore,
    name: str,
    *,
    start_date: date = date(2015, 1, 1),
    known_time: datetime | None = None,
) -> int:
    """Write a built-in universe definition into the point-in-time store."""
    spec = BUILTIN_UNIVERSES[name]
    stamp = known_time or datetime(start_date.year, start_date.month, start_date.day, tzinfo=UTC)
    members = [
        UniverseMember(
            universe=spec.name,
            symbol=symbol,
            asset_class=spec.asset_class,
            start_date=start_date,
            end_date=None,
            known_time=stamp,
            source="helix_builtin",
            survivorship_bias_free=spec.survivorship_bias_free,
        )
        for symbol in spec.symbols
    ]
    return store.write_universe(members)


def get_universe_symbols(
    store: DataStore,
    universe: str,
    *,
    as_of: datetime,
) -> list[str]:
    """Return active symbols for `universe` known at or before `as_of`."""
    df = store.get_universe(universe=universe, as_of=as_of)
    if df.is_empty():
        return []
    return sorted(str(s) for s in df["symbol"].unique().to_list())
