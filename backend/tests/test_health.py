from fastapi.testclient import TestClient
from app.main import app

def test_health_endpoint():
    with TestClient(app) as client:
        res = client.get("/health")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "ok"
        assert data["model_loaded"] is True
        assert "model_version" in data

def test_model_info_endpoint():
    with TestClient(app) as client:
        res = client.get("/model-info")
        assert res.status_code == 200
        data = res.json()
        assert data["model_version"] == "v1"
        assert data["features"] == ["attendance_rate", "assignment_score", "midterm_score"]
