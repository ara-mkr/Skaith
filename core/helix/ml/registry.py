"""File-backed model registry storing trained LightGBM artifacts and metadata."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import joblib
from pydantic import BaseModel

from helix.ml.meta_model import MetaModelMetrics, MetaModelTrainer


class ModelEntry(BaseModel):
    """Metadata stored beside each serialized model."""

    model_id: str
    version: str
    created_at: datetime
    feature_names: list[str]
    metrics: MetaModelMetrics
    artifact_file: str


class ModelRegistry:
    """Stores versioned model artifacts + JSON metadata under `registry_dir`."""

    def __init__(self, registry_dir: Path) -> None:
        self.registry_dir = Path(registry_dir)
        self.registry_dir.mkdir(parents=True, exist_ok=True)

    def save(
        self,
        *,
        model_id: str,
        version: str,
        trainer: MetaModelTrainer,
        metrics: MetaModelMetrics,
    ) -> ModelEntry:
        folder = self.registry_dir / model_id / version
        folder.mkdir(parents=True, exist_ok=True)
        artifact_path = folder / "model.joblib"
        joblib.dump(trainer, artifact_path)
        entry = ModelEntry(
            model_id=model_id,
            version=version,
            created_at=datetime.now(tz=UTC),
            feature_names=trainer.feature_names,
            metrics=metrics,
            artifact_file=str(artifact_path),
        )
        (folder / "metadata.json").write_text(entry.model_dump_json(indent=2), encoding="utf-8")
        return entry

    def load(self, model_id: str, version: str) -> tuple[MetaModelTrainer, ModelEntry]:
        folder = self.registry_dir / model_id / version
        meta = ModelEntry.model_validate_json(
            (folder / "metadata.json").read_text(encoding="utf-8")
        )
        trainer = joblib.load(folder / "model.joblib")
        if not isinstance(trainer, MetaModelTrainer):
            raise TypeError(f"Unexpected artifact type for {model_id}@{version}")
        return trainer, meta

    def list_models(self) -> list[ModelEntry]:
        entries: list[ModelEntry] = []
        for meta_path in sorted(self.registry_dir.glob("*/*/metadata.json")):
            entries.append(
                ModelEntry.model_validate(json.loads(meta_path.read_text(encoding="utf-8")))
            )
        return entries
