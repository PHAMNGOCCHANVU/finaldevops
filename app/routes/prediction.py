import time
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.features import STAGE_FEATURES
from app.db.database import (
    bulk_update_class_grades,
    check_db_connection,
    create_student,
    get_student_gradebook,
    list_students_with_gradebooks,
    update_student_grades,
)
from app.schemas.prediction import (
    BulkGradeUpdateRequest,
    GradeUpdateRequest,
    HealthResponse,
    ModelInfoResponse,
    PredictionRequest,
    PredictionResponse,
    StudentCreateRequest,
    StudentGradebookDetail,
    StudentGradebookRow,
)
from app.services.model_service import STAGES, model_service, resolve_stage

router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["System"])
def health_check():
    model_service.record_health()
    db_ok = check_db_connection()
    payload = {
        "status": "ok" if db_ok else "degraded",
        "environment": settings.APP_ENV,
        "db_connected": db_ok,
        "model_loaded": model_service.all_stages_loaded(),
        "stages_loaded": model_service.stages_loaded_map(),
        "model_version": model_service.model_version,
    }
    if not db_ok:
        return JSONResponse(status_code=503, content=payload)
    return payload


@router.get("/model-info", response_model=ModelInfoResponse, tags=["Model"])
def get_model_info():
    stages_meta = model_service.metadata.get("stages", {})
    stages_info = {}
    for stage in STAGES:
        meta = stages_meta.get(stage, {})
        metrics = {
            k: meta[k]
            for k in (
                "cv_train_f1",
                "cv_val_f1",
                "cv_gap",
                "test_accuracy",
                "test_f1_macro",
                "test_precision_macro",
                "test_recall_macro",
            )
            if k in meta
        }
        stages_info[stage] = {
            "loaded": model_service.stages[stage] is not None,
            "feature_count": len(STAGE_FEATURES[stage]),
            "features": STAGE_FEATURES[stage],
            "metrics": metrics,
        }

    return {
        "model_name": "MultiStageStudentPerformancePredictor",
        "model_version": model_service.model_version,
        "quality_gate": model_service.metadata.get("quality_gate", {}),
        "stages": stages_info,
        "artifact_loaded": model_service.all_stages_loaded(),
    }


@router.post("/predict", response_model=PredictionResponse, tags=["Prediction"])
def predict_score(request: PredictionRequest):
    t0 = time.perf_counter()
    stage = resolve_stage(request.g1, request.g2)
    try:
        result = model_service.predict(request)
        model_service.record_prediction(
            result["stage_used"], time.perf_counter() - t0, error=False
        )
        return result
    except Exception as exc:
        model_service.record_prediction(stage, time.perf_counter() - t0, error=True)
        raise HTTPException(status_code=500, detail=f"Lỗi xử lý dự báo: {exc}")


@router.get("/students", response_model=list[StudentGradebookRow], tags=["Gradebook"])
def get_students():
    return list_students_with_gradebooks()


@router.post(
    "/students",
    response_model=StudentGradebookDetail,
    status_code=201,
    tags=["Gradebook"],
)
def add_student(request: StudentCreateRequest):
    profile = request.model_dump(
        exclude={"student_code", "full_name", "class_name", "academic_year"}
    )
    t0 = time.perf_counter()
    try:
        detail = create_student(
            student_code=request.student_code,
            full_name=request.full_name,
            class_name=request.class_name,
            academic_year=request.academic_year,
            profile=profile,
            model_service=model_service,
        )
        model_service.record_prediction(
            "stage1", time.perf_counter() - t0, error=False
        )
        return detail
    except IntegrityError:
        raise HTTPException(
            status_code=409,
            detail=f"Mã học sinh '{request.student_code}' đã tồn tại",
        )


@router.get(
    "/students/{student_id}/gradebook",
    response_model=StudentGradebookDetail,
    tags=["Gradebook"],
)
def get_gradebook(student_id: int):
    detail = get_student_gradebook(student_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy học sinh")
    return detail


@router.put(
    "/students/grades/bulk",
    response_model=list[StudentGradebookRow],
    tags=["Gradebook"],
)
def bulk_update_grades(request: BulkGradeUpdateRequest):
    t0 = time.perf_counter()
    target_stage = "stage2" if request.semester == "g1" else "stage3"
    try:
        updated_rows, stage_used = bulk_update_class_grades(
            class_name=request.class_name,
            semester=request.semester,
            grades=[item.model_dump() for item in request.grades],
            updated_by=request.updated_by,
            model_service=model_service,
        )
        elapsed = time.perf_counter() - t0
        per_student_duration = elapsed / max(1, len(updated_rows))
        for _ in updated_rows:
            model_service.record_prediction(
                stage_used, per_student_duration, error=False
            )
        return updated_rows
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        model_service.record_prediction(
            target_stage, time.perf_counter() - t0, error=True
        )
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        model_service.record_prediction(
            target_stage, time.perf_counter() - t0, error=True
        )
        raise HTTPException(status_code=500, detail=f"Lỗi cập nhật bảng điểm lớp: {exc}")


@router.put(
    "/students/{student_id}/grades",
    response_model=StudentGradebookDetail,
    tags=["Gradebook"],
)
def update_grades(student_id: int, request: GradeUpdateRequest):
    t0 = time.perf_counter()
    stage = resolve_stage(request.g1, request.g2)
    try:
        detail = update_student_grades(
            student_id=student_id,
            g1=request.g1,
            g2=request.g2,
            g3=request.g3,
            updated_by=request.updated_by,
            model_service=model_service,
        )
        if detail is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy học sinh")
        model_service.record_prediction(stage, time.perf_counter() - t0, error=False)
        return detail
    except HTTPException:
        raise
    except ValueError as exc:
        model_service.record_prediction(stage, time.perf_counter() - t0, error=True)
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        model_service.record_prediction(stage, time.perf_counter() - t0, error=True)
        raise HTTPException(status_code=500, detail=f"Lỗi cập nhật bảng điểm: {exc}")


@router.get("/metrics", response_class=PlainTextResponse, tags=["Monitoring"])
def prometheus_metrics():
    return model_service.render_prometheus_metrics()
