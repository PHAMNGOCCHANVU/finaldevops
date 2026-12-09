import os
import pickle
import threading
from app.core.config import settings
from app.schemas.prediction import PredictionRequest

class ModelService:
    def __init__(self):
        self.model = None
        self.model_version = settings.MODEL_VERSION
        self.artifact_loaded = False
        self.features = ["attendance_rate", "assignment_score", "midterm_score"]
        self._lock = threading.Lock()
        self.metrics = {
            "predict_total": 0,
            "predict_errors": 0,
            "health_total": 0,
            "latency_sum_seconds": 0.0,
        }

    def load_model(self) -> None:
        model_path = settings.MODEL_PATH
        if os.path.exists(model_path):
            try:
                import joblib
                self.model = joblib.load(model_path)
            except Exception:
                with open(model_path, "rb") as f:
                    self.model = pickle.load(f)
            self.artifact_loaded = True
        else:
            self.model = {"weights": [2.0, 0.3, 0.5], "bias": 0.0}
            self.artifact_loaded = False

    def preprocess(self, payload: PredictionRequest) -> list[float]:
        return [
            float(payload.attendance_rate),
            float(payload.assignment_score),
            float(payload.midterm_score),
        ]

    def _classify(self, score: float) -> str:
        if score >= 8.0:
            return "Giỏi"
        if score >= 6.5:
            return "Khá"
        if score >= 5.0:
            return "Trung bình"
        return "Nguy cơ không đạt"

    def predict(self, payload: PredictionRequest) -> dict:
        if self.model is None:
            self.load_model()

        features = self.preprocess(payload)

        if hasattr(self.model, "predict"):
            raw_pred = float(self.model.predict([features])[0])
        elif isinstance(self.model, dict) and "weights" in self.model:
            w = self.model["weights"]
            b = self.model.get("bias", 0.0)
            raw_pred = sum(x * wi for x, wi in zip(features, w)) + b
        else:
            raise RuntimeError("Định dạng model artifact không hợp lệ")

        score = round(max(0.0, min(10.0, raw_pred)), 2)
        return {
            "prediction": score,
            "grade_label": self._classify(score),
            "model_version": self.model_version,
            "environment": settings.APP_ENV,
        }

    def record_prediction(self, duration_s: float, error: bool = False) -> None:
        with self._lock:
            self.metrics["predict_total"] += 1
            if error:
                self.metrics["predict_errors"] += 1
            self.metrics["latency_sum_seconds"] += duration_s

    def record_health(self) -> None:
        with self._lock:
            self.metrics["health_total"] += 1

    def render_prometheus_metrics(self) -> str:
        with self._lock:
            p_tot = self.metrics["predict_total"]
            p_err = self.metrics["predict_errors"]
            h_tot = self.metrics["health_total"]
            l_sum = self.metrics["latency_sum_seconds"]
        loaded = 1 if self.model is not None else 0
        lines = [
            "# HELP mlops_model_loaded Trang thai model da nap (1=san sang, 0=chua nap)",
            "# TYPE mlops_model_loaded gauge",
            f'mlops_model_loaded{{model_version="{self.model_version}"}} {loaded}',
            "# HELP mlops_predictions_total Tong so yeu cau du bao",
            "# TYPE mlops_predictions_total counter",
            f'mlops_predictions_total{{model_version="{self.model_version}",status="success"}} {p_tot - p_err}',
            f'mlops_predictions_total{{model_version="{self.model_version}",status="error"}} {p_err}',
            "# HELP mlops_prediction_duration_seconds_sum Tong thoi gian xu ly du bao",
            "# TYPE mlops_prediction_duration_seconds_sum counter",
            f'mlops_prediction_duration_seconds_sum{{model_version="{self.model_version}"}} {l_sum:.6f}',
            "# HELP mlops_health_requests_total Tong so yeu cau health check",
            "# TYPE mlops_health_requests_total counter",
            f"mlops_health_requests_total {h_tot}",
        ]
        return "\n".join(lines) + "\n"

model_service = ModelService()
