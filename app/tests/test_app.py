from fastapi.testclient import TestClient
from app.main import app

def test_01_frontend_ui():
    with TestClient(app) as client:
        res = client.get("/")
        assert res.status_code == 200
        assert "DT11 MLOps" in res.text

def test_02_health_and_model_info():
    with TestClient(app) as client:
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"
        assert h.json()["model_loaded"] is True

        m = client.get("/model-info")
        assert m.status_code == 200
        assert m.json()["model_version"] == "v1"

def test_03_predict_valid():
    with TestClient(app) as client:
        res = client.post(
            "/predict",
            json={"attendance_rate": 0.85, "assignment_score": 7.5, "midterm_score": 6.8},
        )
        assert res.status_code == 200
        data = res.json()
        assert 0.0 <= data["prediction"] <= 10.0
        assert data["model_version"] == "v1"

def test_04_predict_validation_error():
    with TestClient(app) as client:
        missing = client.post("/predict", json={"attendance_rate": 0.85})
        assert missing.status_code == 422

        out_of_range = client.post(
            "/predict",
            json={"attendance_rate": 1.5, "assignment_score": 11.0, "midterm_score": -2.0},
        )
        assert out_of_range.status_code == 422

def test_05_prometheus_metrics():
    with TestClient(app) as client:
        client.get("/health")
        res = client.get("/metrics")
        assert res.status_code == 200
        assert "mlops_model_loaded" in res.text
        assert "mlops_predictions_total" in res.text
