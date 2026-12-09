from pydantic import BaseModel, Field

class PredictionRequest(BaseModel):
    attendance_rate: float = Field(..., ge=0.0, le=1.0, description="Tỷ lệ chuyên cần (0.0 - 1.0)")
    assignment_score: float = Field(..., ge=0.0, le=10.0, description="Điểm bài tập (0.0 - 10.0)")
    midterm_score: float = Field(..., ge=0.0, le=10.0, description="Điểm giữa kỳ (0.0 - 10.0)")

class PredictionResponse(BaseModel):
    prediction: float
    grade_label: str
    model_version: str
    environment: str

class HealthResponse(BaseModel):
    status: str
    environment: str
    model_loaded: bool
    model_version: str

class ModelInfoResponse(BaseModel):
    model_name: str
    model_version: str
    features: list[str]
    artifact_loaded: bool
