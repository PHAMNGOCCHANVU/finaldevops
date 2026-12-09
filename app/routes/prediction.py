import time
from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse
from app.core.config import settings
from app.schemas.prediction import (
    PredictionRequest,
    PredictionResponse,
    HealthResponse,
    ModelInfoResponse,
)
from app.services.model_service import model_service

router = APIRouter()

@router.get("/health", response_model=HealthResponse, tags=["System"])
def health_check():
    model_service.record_health()
    return {
        "status": "ok",
        "environment": settings.APP_ENV,
        "model_loaded": model_service.model is not None,
        "model_version": model_service.model_version,
    }

@router.get("/model-info", response_model=ModelInfoResponse, tags=["Model"])
def get_model_info():
    return {
        "model_name": "StudentPerformancePredictor",
        "model_version": model_service.model_version,
        "features": model_service.features,
        "artifact_loaded": model_service.artifact_loaded,
    }

@router.post("/predict", response_model=PredictionResponse, tags=["Prediction"])
def predict_score(request: PredictionRequest):
    t0 = time.perf_counter()
    try:
        result = model_service.predict(request)
        model_service.record_prediction(time.perf_counter() - t0, error=False)
        return result
    except Exception as exc:
        model_service.record_prediction(time.perf_counter() - t0, error=True)
        raise HTTPException(status_code=500, detail=f"Lỗi xử lý dự báo: {exc}")

@router.get("/metrics", response_class=PlainTextResponse, tags=["Monitoring"])
def prometheus_metrics():
    return model_service.render_prometheus_metrics()
