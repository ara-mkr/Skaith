"""LightGBM meta-model trained strictly with purged + embargoed K-fold CV and TreeSHAP."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

import lightgbm as lgb
import numpy as np
import numpy.typing as npt
from pydantic import BaseModel
from sklearn.metrics import log_loss, roc_auc_score

from helix.validation.cpcv import purged_kfold_splits


class MetaModelMetrics(BaseModel):
    """Out-of-fold purged CV evaluation metrics and exact TreeSHAP importances."""

    n_samples: int
    n_splits: int
    oof_log_loss: float
    oof_auc: float | None
    oof_accuracy: float
    shap_importance: dict[str, float]


class MetaModelTrainer:
    """Trains a binary LightGBM meta-labeling model exclusively via purged CV."""

    def __init__(
        self,
        *,
        feature_names: Sequence[str],
        n_splits: int = 5,
        embargo_pct: float = 0.02,
        random_state: int = 42,
        num_boost_round: int = 60,
        learning_rate: float = 0.05,
        num_leaves: int = 15,
    ) -> None:
        self.feature_names = list(feature_names)
        self.n_splits = n_splits
        self.embargo_pct = embargo_pct
        self.random_state = random_state
        self.num_boost_round = num_boost_round
        self.learning_rate = learning_rate
        self.num_leaves = num_leaves
        self.booster: lgb.Booster | None = None

    def fit_purged_cv(
        self,
        features: npt.NDArray[np.float64],
        labels: npt.NDArray[np.int64],
        label_starts: Sequence[datetime],
        label_ends: Sequence[datetime],
    ) -> MetaModelMetrics:
        """Evaluate OOF via purged K-fold, compute exact TreeSHAP, and fit final model."""
        n_samples, n_features = features.shape
        if n_features != len(self.feature_names):
            raise ValueError("features column count does not match feature_names")

        params: dict[str, Any] = {
            "objective": "binary",
            "metric": "binary_logloss",
            "learning_rate": self.learning_rate,
            "num_leaves": self.num_leaves,
            "min_child_samples": max(5, min(20, n_samples // 10)),
            "verbose": -1,
            "seed": self.random_state,
            "deterministic": True,
            "num_threads": 1,
        }

        oof_preds = np.full(n_samples, np.nan, dtype=np.float64)
        for fold in purged_kfold_splits(
            label_starts,
            label_ends,
            n_splits=self.n_splits,
            embargo_pct=self.embargo_pct,
        ):
            if fold.train_indices.size < 4 or fold.test_indices.size == 0:
                continue
            y_tr = labels[fold.train_indices]
            if np.unique(y_tr).size < 2:
                oof_preds[fold.test_indices] = float(np.mean(y_tr))
                continue
            dtrain = lgb.Dataset(
                features[fold.train_indices],
                label=y_tr,
                feature_name=self.feature_names,
            )
            fold_booster = lgb.train(params, dtrain, num_boost_round=self.num_boost_round)
            oof_preds[fold.test_indices] = fold_booster.predict(features[fold.test_indices])

        valid_mask = np.isfinite(oof_preds)
        y_val = labels[valid_mask]
        p_val = np.clip(oof_preds[valid_mask], 1e-6, 1.0 - 1e-6)
        if y_val.size == 0:
            raise ValueError("Purged CV produced zero valid out-of-fold predictions")

        loss = float(log_loss(y_val, p_val, labels=[0, 1]))
        auc = float(roc_auc_score(y_val, p_val)) if np.unique(y_val).size == 2 else None
        acc = float(np.mean((p_val >= 0.5).astype(np.int64) == y_val))

        # Fit final deployment booster on full training window (never holdout!).
        full_train = lgb.Dataset(features, label=labels, feature_name=self.feature_names)
        self.booster = lgb.train(params, full_train, num_boost_round=self.num_boost_round)

        # Native LightGBM exact TreeSHAP contributions (last column is bias).
        contrib = np.asarray(self.booster.predict(features, pred_contrib=True), dtype=np.float64)
        mean_abs_shap = np.mean(np.abs(contrib[:, :-1]), axis=0)
        shap_map = {name: float(mean_abs_shap[idx]) for idx, name in enumerate(self.feature_names)}

        return MetaModelMetrics(
            n_samples=n_samples,
            n_splits=self.n_splits,
            oof_log_loss=loss,
            oof_auc=auc,
            oof_accuracy=acc,
            shap_importance=shap_map,
        )

    def predict_proba(self, features: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
        if self.booster is None:
            raise RuntimeError("MetaModelTrainer must be trained before predicting")
        x = np.atleast_2d(features)
        return np.asarray(self.booster.predict(x), dtype=np.float64)
