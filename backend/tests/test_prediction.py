from fastapi.testclient import TestClient
from app.main import app

def test_predict_valid_input():
    with TestClient(app) as client:
        payload = {
            "attendance_rate": 0.85,
            "assignment_score": 7.5,
            "midterm_score": 6.8,
        }
        res = client.post("/predict", json=payload)
        assert res.status_code == 200
        data = res.json()
        assert 0.0 <= data["prediction"] <= 10.0

def test_predict_missing_field():
    with TestClient(app) as client:
        payload = {
            "attendance_rate": 0.85,
            "assignment_score": 7.5,
        }
        res = client.post("/predict", json=payload)
        assert res.status_code == 422

def test_predict_invalid_type_and_range():
    with TestClient(app) as client:
        res_type = client.post(
            "/predict",
            json={"attendance_rate": "abc", "assignment_score": 7.5, "midterm_score": 6.8},
        )
        assert res_type.status_code == 422

        res_range = client.post(
            "/predict",
            json={"attendance_rate": 1.5, "assignment_score": 12.0, "midterm_score": -1.0},
        )
        assert res_range.status_code == 422
