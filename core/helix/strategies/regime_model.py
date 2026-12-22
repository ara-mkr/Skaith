"""Strategy 8: Regime model (GaussianMixture on vol, trend, and breadth)."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
from pydantic import BaseModel
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler


class RegimePrediction(BaseModel):
    """Classified market regime and posterior probabilities."""

    regime: str  # risk_on | transitional | risk_off
    probabilities: dict[str, float]


class RegimeModel:
    """Unsupervised GaussianMixture regime classifier fit strictly on training history."""

    def __init__(self, *, n_components: int = 3, random_state: int = 42) -> None:
        self.n_components = n_components
        self.scaler = StandardScaler()
        self.gmm = GaussianMixture(
            n_components=n_components,
            covariance_type="diag",
            random_state=random_state,
            n_init=3,
        )
        self._label_map: dict[int, str] = {}
        self._fitted = False

    def fit(self, features: npt.NDArray[np.float64]) -> RegimeModel:
        """Fit on `(T, 3)` array of `[trend, realized_vol, breadth]`."""
        if features.ndim != 2 or features.shape[0] < self.n_components * 5:
            raise ValueError("Need at least 5*n_components observations to fit RegimeModel")
        scaled = self.scaler.fit_transform(features)
        self.gmm.fit(scaled)
        # Rank clusters by trend - vol score: lowest = risk_off, highest = risk_on.
        means = self.gmm.means_
        scores = means[:, 0] - means[:, 1]
        order = np.argsort(scores)
        names = ["risk_off", "transitional", "risk_on"]
        self._label_map = {}
        for rank, cluster_idx in enumerate(order):
            if self.n_components == 3:
                self._label_map[int(cluster_idx)] = names[rank]
            elif rank == 0:
                self._label_map[int(cluster_idx)] = "risk_off"
            elif rank == self.n_components - 1:
                self._label_map[int(cluster_idx)] = "risk_on"
            else:
                self._label_map[int(cluster_idx)] = "transitional"
        self._fitted = True
        return self

    def predict(self, row: npt.NDArray[np.float64]) -> RegimePrediction:
        if not self._fitted:
            raise RuntimeError("RegimeModel must be fitted before calling predict()")
        x = np.atleast_2d(row)
        scaled = self.scaler.transform(x)
        probs = self.gmm.predict_proba(scaled)[0]
        named_probs: dict[str, float] = {}
        for idx, p in enumerate(probs):
            label = self._label_map[idx]
            named_probs[label] = named_probs.get(label, 0.0) + float(p)
        best = max(named_probs.items(), key=lambda kv: kv[1])[0]
        return RegimePrediction(regime=best, probabilities=named_probs)
