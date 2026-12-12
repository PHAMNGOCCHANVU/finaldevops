from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import joblib

from app.core.config import settings
from app.core.features import (
    CLASS_LABELS,
    STAGE_FEATURES,
    build_feature_row,
)
from app.schemas.prediction import PredictionRequest

STAGES: tuple[str, ...] = ("stage1", "stage2", "stage3")


def resolve_stage(g1: float | None, g2: float | None) -> str:
    """Auto-Route to stage1, stage2, or stage3 based on available grades."""
    if g2 is not None and g1 is None:
        raise ValueError("Không thể dự báo Stage 3 khi chưa có điểm G1")
    if g1 is None and g2 is None:
        return "stage1"
    if g1 is not None and g2 is None:
        return "stage2"
    return "stage3"


class ModelService:
    def __init__(self) -> None:
        self.stages: dict[str, Any] = {s: None for s in STAGES}
        self.metadata: dict[str, Any] = {}
        self.model_version: str = settings.MODEL_VERSION
        self._lock = threading.Lock()
        self.metrics: dict[str, Any] = {
            "health_total": 0,
            "by_stage": {
                s: {
                    "predict_total": 0,
                    "predict_errors": 0,
                    "latency_sum_seconds": 0.0,
                }
                for s in STAGES
            },
        }

    def load_models(self, model_dir: str | None = None) -> None:
        base_dir = Path(model_dir or settings.MODEL_DIR)
        for stage in STAGES:
            artifact_path = base_dir / f"model_{stage}.joblib"
            if artifact_path.exists():
                self.stages[stage] = joblib.load(artifact_path)
            else:
                self.stages[stage] = None

        metadata_path = base_dir / "model_metadata.json"
        if metadata_path.exists():
            self.metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            self.model_version = self.metadata.get("model_version", settings.MODEL_VERSION)
        else:
            self.metadata = {}
            self.model_version = settings.MODEL_VERSION

    # Backwards-compatible alias
    def load_model(self) -> None:
        self.load_models()

    def all_stages_loaded(self) -> bool:
        return all(self.stages[s] is not None for s in STAGES)

    def stages_loaded_map(self) -> dict[str, bool]:
        return {s: self.stages[s] is not None for s in STAGES}

    def predict_profile(
        self,
        profile: dict[str, Any],
        g1: float | None = None,
        g2: float | None = None,
    ) -> dict[str, Any]:
        if not self.all_stages_loaded():
            self.load_models()

        stage = resolve_stage(g1, g2)
        pipeline = self.stages.get(stage)
        if pipeline is None:
            raise RuntimeError(f"Chưa nạp được artifact cho {stage}")

        X_row = build_feature_row(profile, stage, g1=g1, g2=g2)

        if hasattr(pipeline, "predict_proba"):
            proba_raw = pipeline.predict_proba(X_row)[0]
            classes = list(pipeline.classes_)
            prob_map = {str(cls): float(p) for cls, p in zip(classes, proba_raw)}
            probabilities = {
                lbl: round(prob_map.get(lbl, 0.0), 4) for lbl in CLASS_LABELS
            }
            predicted_label = max(probabilities, key=lambda k: probabilities[k])
            confidence = round(probabilities[predicted_label], 4)
        else:
            predicted_label = str(pipeline.predict(X_row)[0])
            probabilities = {
                lbl: (1.0 if lbl == predicted_label else 0.0) for lbl in CLASS_LABELS
            }
            confidence = 1.0

        return {
            "stage_used": stage,
            "predicted_label": predicted_label,
            "confidence": confidence,
            "probabilities": probabilities,
            "model_version": self.model_version,
            "environment": settings.APP_ENV,
        }

    def predict(self, payload: PredictionRequest) -> dict[str, Any]:
        profile = payload.model_dump(exclude={"g1", "g2", "semester_stage"})
        return self.predict_profile(profile, g1=payload.g1, g2=payload.g2)

    def record_prediction(
        self, stage: str, duration_s: float, error: bool = False
    ) -> None:
        target_stage = stage if stage in STAGES else "stage1"
        with self._lock:
            bucket = self.metrics["by_stage"][target_stage]
            bucket["predict_total"] += 1
            if error:
                bucket["predict_errors"] += 1
            bucket["latency_sum_seconds"] += duration_s

    def record_health(self) -> None:
        with self._lock:
            self.metrics["health_total"] += 1

    def render_prometheus_metrics(self) -> str:
        with self._lock:
            h_tot = self.metrics["health_total"]
            stage_snapshot = {
                s: dict(self.metrics["by_stage"][s]) for s in STAGES
            }

        lines = [
            "# HELP mlops_model_loaded Trang thai model stage da nap (1=san sang, 0=chua nap)",
            "# TYPE mlops_model_loaded gauge",
        ]
        for s in STAGES:
            loaded = 1 if self.stages[s] is not None else 0
            lines.append(
                f'mlops_model_loaded{{model_version="{self.model_version}",stage="{s}"}} {loaded}'
            )

        lines.extend(
            [
                "# HELP mlops_predictions_total Tong so yeu cau du bao theo stage",
                "# TYPE mlops_predictions_total counter",
            ]
        )
        for s in STAGES:
            snap = stage_snapshot[s]
            succ = snap["predict_total"] - snap["predict_errors"]
            err = snap["predict_errors"]
            lines.append(
                f'mlops_predictions_total{{model_version="{self.model_version}",stage="{s}",status="success"}} {succ}'
            )
            lines.append(
                f'mlops_predictions_total{{model_version="{self.model_version}",stage="{s}",status="error"}} {err}'
            )

        lines.extend(
            [
                "# HELP mlops_prediction_duration_seconds_sum Tong thoi gian xu ly du bao theo stage",
                "# TYPE mlops_prediction_duration_seconds_sum counter",
            ]
        )
        for s in STAGES:
            l_sum = stage_snapshot[s]["latency_sum_seconds"]
            lines.append(
                f'mlops_prediction_duration_seconds_sum{{model_version="{self.model_version}",stage="{s}"}} {l_sum:.6f}'
            )

        lines.extend(
            [
                "# HELP mlops_health_requests_total Tong so yeu cau health check",
                "# TYPE mlops_health_requests_total counter",
                f"mlops_health_requests_total {h_tot}",
            ]
        )
        return "\n".join(lines) + "\n"


model_service = ModelService()
