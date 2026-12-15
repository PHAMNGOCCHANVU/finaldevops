from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, model_validator


class StudentBaseFeatures(BaseModel):
    school: Literal["GP", "MS"] = Field("GP", description="Trường học (GP hoặc MS)")
    sex: Literal["F", "M"] = Field("F", description="Giới tính (F hoặc M)")
    age: int = Field(17, ge=15, le=22, description="Tuổi học sinh (15 - 22)")
    address: Literal["U", "R"] = Field("U", description="Khu vực sinh sống (U=Thành thị, R=Nông thôn)")
    famsize: Literal["LE3", "GT3"] = Field("GT3", description="Quy mô gia đình (LE3 hoặc GT3)")
    Pstatus: Literal["T", "A"] = Field("T", description="Tình trạng chung sống của bố mẹ (T hoặc A)")
    Medu: int = Field(3, ge=0, le=4, description="Trình độ học vấn của mẹ (0 - 4)")
    Fedu: int = Field(2, ge=0, le=4, description="Trình độ học vấn của bố (0 - 4)")
    Mjob: Literal["teacher", "health", "services", "at_home", "other"] = Field("other")
    Fjob: Literal["teacher", "health", "services", "at_home", "other"] = Field("other")
    reason: Literal["home", "reputation", "course", "other"] = Field("course")
    guardian: Literal["mother", "father", "other"] = Field("mother")
    traveltime: int = Field(1, ge=1, le=4, description="Thời gian đi học (1 - 4)")
    studytime: int = Field(2, ge=1, le=4, description="Thời gian tự học hàng tuần (1 - 4)")
    failures: int = Field(0, ge=0, le=4, description="Số lần trượt môn trước đó (0 - 4)")
    schoolsup: Literal["yes", "no"] = Field("no", description="Hỗ trợ học tập tại trường")
    famsup: Literal["yes", "no"] = Field("yes", description="Hỗ trợ học tập từ gia đình")
    paid: Literal["yes", "no"] = Field("no", description="Học thêm có trả phí")
    activities: Literal["yes", "no"] = Field("yes", description="Hoạt động ngoại khóa")
    nursery: Literal["yes", "no"] = Field("yes", description="Đã học mẫu giáo")
    higher: Literal["yes", "no"] = Field("yes", description="Nguyện vọng học đại học")
    internet: Literal["yes", "no"] = Field("yes", description="Có Internet tại nhà")
    romantic: Literal["yes", "no"] = Field("no", description="Đang có quan hệ tình cảm")
    famrel: int = Field(4, ge=1, le=5, description="Chất lượng quan hệ gia đình (1 - 5)")
    freetime: int = Field(3, ge=1, le=5, description="Thời gian rảnh sau giờ học (1 - 5)")
    goout: int = Field(3, ge=1, le=5, description="Tần suất đi chơi cùng bạn bè (1 - 5)")
    Dalc: int = Field(1, ge=1, le=5, description="Uống rượu ngày thường (1 - 5)")
    Walc: int = Field(2, ge=1, le=5, description="Uống rượu cuối tuần (1 - 5)")
    health: int = Field(4, ge=1, le=5, description="Tình trạng sức khỏe (1 - 5)")
    absences: int = Field(4, ge=0, le=93, description="Số buổi nghỉ học (0 - 93)")


class PredictionRequest(StudentBaseFeatures):
    g1: Optional[float] = Field(None, ge=0.0, le=20.0, description="Điểm kỳ 1 (0.0 - 20.0)")
    g2: Optional[float] = Field(None, ge=0.0, le=20.0, description="Điểm kỳ 2 (0.0 - 20.0)")
    semester_stage: Optional[int] = Field(None, ge=1, le=3, description="Mốc kỳ học (1, 2, 3)")

    @model_validator(mode="after")
    def validate_grade_progression(self) -> "PredictionRequest":
        if self.g2 is not None and self.g1 is None:
            raise ValueError("Không thể dự báo Stage 3 khi có g2 mà thiếu g1")
        return self


class PredictionResponse(BaseModel):
    stage_used: Literal["stage1", "stage2", "stage3"]
    predicted_label: str
    confidence: float
    probabilities: dict[str, float]
    model_version: str
    environment: str


class GradeUpdateRequest(BaseModel):
    g1: Optional[float] = Field(None, ge=0.0, le=20.0, description="Điểm kỳ 1 (0.0 - 20.0)")
    g2: Optional[float] = Field(None, ge=0.0, le=20.0, description="Điểm kỳ 2 (0.0 - 20.0)")
    g3: Optional[float] = Field(None, ge=0.0, le=20.0, description="Điểm cuối kỳ thật (0.0 - 20.0)")
    updated_by: str = Field("teacher", min_length=1, max_length=64)

    @model_validator(mode="after")
    def validate_grades(self) -> "GradeUpdateRequest":
        if self.g2 is not None and self.g1 is None:
            raise ValueError("Không thể nhập điểm G2 khi chưa có điểm G1")
        if self.g3 is not None and (self.g1 is None or self.g2 is None):
            raise ValueError("Không thể nhập điểm cuối kỳ G3 khi chưa có đầy đủ G1 và G2")
        return self


class BulkGradeItem(BaseModel):
    student_id: int = Field(..., ge=1)
    score: float = Field(..., ge=0.0, le=20.0)


class BulkGradeUpdateRequest(BaseModel):
    class_name: str = Field(..., min_length=1, max_length=32)
    semester: Literal["g1", "g2", "g3"]
    updated_by: str = Field("gv_chunhiem", min_length=1, max_length=64)
    grades: list[BulkGradeItem] = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_unique_students(self) -> "BulkGradeUpdateRequest":
        seen: set[int] = set()
        dups: list[int] = []
        for item in self.grades:
            if item.student_id in seen:
                dups.append(item.student_id)
            seen.add(item.student_id)
        if dups:
            raise ValueError(f"Trùng lặp student_id trong danh sách: {sorted(set(dups))}")
        return self


class StudentCreateRequest(StudentBaseFeatures):
    student_code: str = Field(..., min_length=2, max_length=32)
    full_name: str = Field(..., min_length=2, max_length=120)
    class_name: str = Field("12A1", min_length=1, max_length=32)
    academic_year: str = Field("2025-2026", min_length=4, max_length=32)


class PredictionHistoryItem(BaseModel):
    id: int
    stage_used: str
    predicted_label: str
    confidence: float
    probabilities: dict[str, float]
    model_version: str
    created_at: str


class StudentGradebookRow(BaseModel):
    id: int
    student_code: str
    full_name: str
    class_name: str
    school: str
    sex: str
    age: int
    studytime: int
    failures: int
    absences: int
    academic_year: str
    current_stage: int
    g1: Optional[float] = None
    g2: Optional[float] = None
    g3: Optional[float] = None
    actual_performance: Optional[str] = None
    updated_by: str
    updated_at: str
    stage_used: Optional[str] = None
    predicted_label: Optional[str] = None
    confidence: Optional[float] = None
    probabilities: Optional[dict[str, float]] = None
    stage_predictions: dict[str, str] = Field(default_factory=dict)
    model_version: Optional[str] = None


class StudentGradebookDetail(StudentGradebookRow):
    profile: dict[str, Any]
    history: list[PredictionHistoryItem]


class HealthResponse(BaseModel):
    status: str
    environment: str
    db_connected: bool
    model_loaded: bool
    stages_loaded: dict[str, bool]
    model_version: str


class StageInfo(BaseModel):
    loaded: bool
    feature_count: int
    features: list[str]
    metrics: dict[str, Any] = Field(default_factory=dict)


class ModelInfoResponse(BaseModel):
    model_name: str
    model_version: str
    quality_gate: dict[str, Any] = Field(default_factory=dict)
    stages: dict[str, StageInfo]
    artifact_loaded: bool
