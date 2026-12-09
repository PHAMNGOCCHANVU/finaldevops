from fastapi.testclient import TestClient
from app.main import app

def test_response_schema_and_model_version():
    with TestClient(app) as client:
        res = client.post(
            "/predict",
            json={"attendance_rate": 0.9, "assignment_score": 8.5, "midterm_score": 8.0},
        )
        assert res.status_code == 200
        data = res.json()
        assert isinstance(data["prediction"], float)
        assert isinstance(data["grade_label"], str)
        assert data["model_version"] == "v1"
