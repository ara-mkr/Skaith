"""Strategy library and protocols exported by `helix.strategies`."""

from helix.strategies.base import BarSlice, Context, DataView, Strategy
from helix.strategies.crypto_strategies import (
    CryptoMomentumCarryStrategy,
    basis_signal,
    funding_carry_signal,
)
from helix.strategies.ensemble import (
    DEFAULT_REGIME_TILTS,
    combine_signals,
    compute_ensemble_weights,
)
from helix.strategies.mean_reversion import MeanReversionStrategy
from helix.strategies.ml_meta import MLMetaSizingStrategy
from helix.strategies.pairs_stat_arb import (
    KalmanHedgeFilter,
    PairsStatArbStrategy,
    engle_granger_stat,
)
from helix.strategies.regime_model import RegimeModel, RegimePrediction
from helix.strategies.ts_momentum import TimeSeriesMomentumStrategy
from helix.strategies.vol_overlay import VolatilityOverlayStrategy
from helix.strategies.xs_momentum import CrossSectionalMomentumStrategy

__all__ = [
    "DEFAULT_REGIME_TILTS",
    "BarSlice",
    "Context",
    "CrossSectionalMomentumStrategy",
    "CryptoMomentumCarryStrategy",
    "DataView",
    "KalmanHedgeFilter",
    "MLMetaSizingStrategy",
    "MeanReversionStrategy",
    "PairsStatArbStrategy",
    "RegimeModel",
    "RegimePrediction",
    "Strategy",
    "TimeSeriesMomentumStrategy",
    "VolatilityOverlayStrategy",
    "basis_signal",
    "combine_signals",
    "compute_ensemble_weights",
    "engle_granger_stat",
    "funding_carry_signal",
]
