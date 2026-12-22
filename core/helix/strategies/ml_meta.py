"""Strategy 7: ML meta-model sizing wrapper over primary strategy signals."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from helix.domain.trading import Signal
from helix.features.technical import realized_volatility, rolling_return, volume_zscore
from helix.strategies.base import BarSlice, Context, Strategy

if TYPE_CHECKING:  # helix.ml imports the strategies package, so a real import would be circular
    from helix.ml.meta_model import MetaModelTrainer


class MLMetaSizingStrategy:
    """Sizes a primary strategy's signals using a trained LightGBM meta-model probability."""

    def __init__(
        self,
        primary: Strategy,
        trainer: MetaModelTrainer,
        *,
        prob_threshold: float = 0.50,
    ) -> None:
        self.name = f"ml_meta_{primary.name}"
        self.primary = primary
        self.trainer = trainer
        self.prob_threshold = prob_threshold

    def warmup_bars(self) -> int:
        return max(self.primary.warmup_bars(), 25)

    def on_bar(self, ctx: Context, bars: BarSlice) -> list[Signal]:
        base_signals = self.primary.on_bar(ctx, bars)
        if not base_signals:
            return []
        sized: list[Signal] = []
        for sig in base_signals:
            hist = ctx.data.get([sig.symbol], as_of=ctx.now, lookback=30)
            closes = hist["close"].to_numpy()
            volumes = hist["volume"].to_numpy()
            r5 = rolling_return(closes, 5) or 0.0
            r20 = rolling_return(closes, 20) or 0.0
            vol = realized_volatility(closes, 20) or 0.0
            vz = volume_zscore(volumes, 20) or 0.0
            x = np.array([[r5, r20, vol, vz]], dtype=np.float64)
            prob = float(self.trainer.predict_proba(x)[0])
            scale = max(0.0, (prob - self.prob_threshold) / max(1.0 - self.prob_threshold, 1e-6))
            sized.append(
                Signal(
                    symbol=sig.symbol,
                    timestamp=sig.timestamp,
                    strength=sig.strength * scale,
                    strategy_name=self.name,
                    target_weight=(sig.target_weight * scale)
                    if sig.target_weight is not None
                    else None,
                    metadata={"meta_prob": prob, "meta_scale": scale},
                )
            )
        return sized
