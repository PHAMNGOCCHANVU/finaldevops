import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.features import CLASS_LABELS
from app.main import app


@pytest.fixture
def isolated_client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_app.db"
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    with TestClient(app) as client:
        yield client


def test_01_frontend_ui(isolated_client):
    res = isolated_client.get("/")
    assert res.status_code == 200
    assert "DT11 MLOps" in res.text
    assert "class-select" in res.text
    assert "semester-select" in res.text
    assert "kpi-context-badge" in res.text
    assert "gradebook-tbody" in res.text
    assert "save-bulk-btn" in res.text
    assert "stage-tab-stage1" in res.text
    assert "stage-tab-stage2" in res.text
    assert "stage-tab-stage3" in res.text
    # Removed elements from UI redesign spec
    assert "tab-simulator" not in res.text


def test_02_health_and_model_info(isolated_client):
    h = isolated_client.get("/health")
    assert h.status_code == 200
    h_json = h.json()
    assert h_json["status"] == "ok"
    assert h_json["db_connected"] is True
    assert h_json["model_loaded"] is True
    assert h_json["stages_loaded"] == {
        "stage1": True,
        "stage2": True,
        "stage3": True,
    }

    m = isolated_client.get("/model-info")
    assert m.status_code == 200
    m_json = m.json()
    assert m_json["artifact_loaded"] is True
    assert m_json["model_version"] == "v2-multistage"
    assert m_json["quality_gate"]["passed"] is True
    assert set(m_json["stages"].keys()) == {"stage1", "stage2", "stage3"}


def test_03_predict_routing_all_stages(isolated_client):
    # Stage 1: neither g1 nor g2
    r1 = isolated_client.post("/predict", json={"failures": 0, "absences": 2})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["stage_used"] == "stage1"
    assert d1["predicted_label"] in CLASS_LABELS
    assert 0.0 <= d1["confidence"] <= 1.0
    assert abs(sum(d1["probabilities"].values()) - 1.0) < 1e-2

    # Stage 2: g1 only
    r2 = isolated_client.post("/predict", json={"g1": 15.0})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["stage_used"] == "stage2"
    assert d2["predicted_label"] in CLASS_LABELS
    assert abs(sum(d2["probabilities"].values()) - 1.0) < 1e-2

    # Stage 3: both g1 and g2
    r3 = isolated_client.post("/predict", json={"g1": 16.5, "g2": 17.0})
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["stage_used"] == "stage3"
    assert d3["predicted_label"] in CLASS_LABELS
    assert abs(sum(d3["probabilities"].values()) - 1.0) < 1e-2


def test_04_predict_validation_errors(isolated_client):
    # g2 without g1 -> 422
    missing_g1 = isolated_client.post("/predict", json={"g2": 14.0})
    assert missing_g1.status_code == 422

    # Negative grade -> 422
    negative_g1 = isolated_client.post("/predict", json={"g1": -1.0})
    assert negative_g1.status_code == 422

    # Grade > 20 -> 422
    over_max = isolated_client.post("/predict", json={"g1": 15.0, "g2": 21.5})
    assert over_max.status_code == 422


def test_05_gradebook_progression_and_history(isolated_client):
    students = isolated_client.get("/students")
    assert students.status_code == 200
    assert len(students.json()) >= 12

    # Create a new student -> Stage 1
    created = isolated_client.post(
        "/students",
        json={
            "student_code": "HS999",
            "full_name": "Test Student",
            "class_name": "12A9",
            "failures": 0,
            "absences": 1,
        },
    )
    assert created.status_code == 201
    sid = created.json()["id"]
    assert created.json()["current_stage"] == 1
    assert created.json()["stage_used"] == "stage1"
    assert len(created.json()["history"]) == 1

    # Invalid update: g2 without g1 -> 422
    bad_upd = isolated_client.put(
        f"/students/{sid}/grades",
        json={"g1": None, "g2": 14.0, "g3": None, "updated_by": "gv_test"},
    )
    assert bad_upd.status_code == 422

    # Progress to Stage 2 (G1 entered)
    s2 = isolated_client.put(
        f"/students/{sid}/grades",
        json={"g1": 14.0, "g2": None, "g3": None, "updated_by": "gv_test"},
    )
    assert s2.status_code == 200
    assert s2.json()["current_stage"] == 2
    assert s2.json()["stage_used"] == "stage2"
    assert len(s2.json()["history"]) == 2

    # Progress to Stage 3 (G1 + G2 entered)
    s3 = isolated_client.put(
        f"/students/{sid}/grades",
        json={"g1": 14.0, "g2": 16.0, "g3": None, "updated_by": "gv_test"},
    )
    assert s3.status_code == 200
    assert s3.json()["current_stage"] == 3
    assert s3.json()["stage_used"] == "stage3"
    assert len(s3.json()["history"]) == 3

    # Finalize G3
    fin = isolated_client.put(
        f"/students/{sid}/grades",
        json={"g1": 14.0, "g2": 16.0, "g3": 16.5, "updated_by": "gv_test"},
    )
    assert fin.status_code == 200
    assert fin.json()["g3"] == 16.5
    assert fin.json()["actual_performance"] == "Gioi"

    # Check detail endpoint history order
    detail = isolated_client.get(f"/students/{sid}/gradebook")
    assert detail.status_code == 200
    stages_hist = [h["stage_used"] for h in detail.json()["history"]]
    assert stages_hist == ["stage1", "stage2", "stage3", "stage3"]


def test_06_prometheus_metrics_by_stage(isolated_client):
    isolated_client.get("/health")
    isolated_client.post("/predict", json={})
    isolated_client.post("/predict", json={"g1": 12.0})
    isolated_client.post("/predict", json={"g1": 12.0, "g2": 13.0})

    res = isolated_client.get("/metrics")
    assert res.status_code == 200
    text = res.text
    for stage in ("stage1", "stage2", "stage3"):
        assert f'mlops_model_loaded{{model_version="v2-multistage",stage="{stage}"}} 1' in text
        assert f'mlops_predictions_total{{model_version="v2-multistage",stage="{stage}",status="success"}}' in text
        assert f'mlops_prediction_duration_seconds_sum{{model_version="v2-multistage",stage="{stage}"}}' in text


def test_07_bulk_class_grade_progression_and_validation(isolated_client):
    students = isolated_client.get("/students").json()
    by_class = {}
    for s in students:
        by_class.setdefault(s["class_name"], []).append(s)

    # Seed alignment check: 12A1 at Stage 1, 12A2 at Stage 2, 12A3 at Stage 3
    assert all(s["g1"] is None and s["g2"] is None and s["g3"] is None for s in by_class["12A1"])
    assert all(s["g1"] is not None and s["g2"] is None for s in by_class["12A2"])
    assert all(s["g1"] is not None and s["g2"] is not None and s["g3"] is None for s in by_class["12A3"])

    class_12a1 = by_class["12A1"]
    assert len(class_12a1) == 4

    # Missing 1 student -> 422 and atomic rollback (DB remains untouched)
    missing_one = isolated_client.put(
        "/students/grades/bulk",
        json={
            "class_name": "12A1",
            "semester": "g1",
            "updated_by": "gv_test",
            "grades": [{"student_id": s["id"], "score": 14.0} for s in class_12a1[:-1]],
        },
    )
    assert missing_one.status_code == 422

    # Verify rollback: all 12A1 students still have g1=None
    after_fail = [s for s in isolated_client.get("/students").json() if s["class_name"] == "12A1"]
    assert all(s["g1"] is None for s in after_fail)

    # Out-of-order semester (g2 before g1 on 12A1) -> 422
    out_of_order = isolated_client.put(
        "/students/grades/bulk",
        json={
            "class_name": "12A1",
            "semester": "g2",
            "updated_by": "gv_test",
            "grades": [{"student_id": s["id"], "score": 14.0} for s in class_12a1],
        },
    )
    assert out_of_order.status_code == 422

    # Valid bulk G1 for 100% of 12A1 -> moves class to Stage 2
    r_g1 = isolated_client.put(
        "/students/grades/bulk",
        json={
            "class_name": "12A1",
            "semester": "g1",
            "updated_by": "gv_test",
            "grades": [
                {"student_id": class_12a1[0]["id"], "score": 16.5},
                {"student_id": class_12a1[1]["id"], "score": 13.5},
                {"student_id": class_12a1[2]["id"], "score": 11.0},
                {"student_id": class_12a1[3]["id"], "score": 8.0},
            ],
        },
    )
    assert r_g1.status_code == 200
    assert all(row["current_stage"] == 2 and row["stage_used"] == "stage2" for row in r_g1.json())

    # Valid bulk G2 for 100% of 12A1 -> moves class to Stage 3
    r_g2 = isolated_client.put(
        "/students/grades/bulk",
        json={
            "class_name": "12A1",
            "semester": "g2",
            "updated_by": "gv_test",
            "grades": [
                {"student_id": class_12a1[0]["id"], "score": 17.0},
                {"student_id": class_12a1[1]["id"], "score": 14.0},
                {"student_id": class_12a1[2]["id"], "score": 11.5},
                {"student_id": class_12a1[3]["id"], "score": 7.5},
            ],
        },
    )
    assert r_g2.status_code == 200
    assert all(row["current_stage"] == 3 and row["stage_used"] == "stage3" for row in r_g2.json())

    # Valid bulk G3 for 100% of 12A1 -> finalizes actual_performance
    r_g3 = isolated_client.put(
        "/students/grades/bulk",
        json={
            "class_name": "12A1",
            "semester": "g3",
            "updated_by": "gv_test",
            "grades": [
                {"student_id": class_12a1[0]["id"], "score": 17.5},
                {"student_id": class_12a1[1]["id"], "score": 14.5},
                {"student_id": class_12a1[2]["id"], "score": 11.0},
                {"student_id": class_12a1[3]["id"], "score": 7.0},
            ],
        },
    )
    assert r_g3.status_code == 200
    assert r_g3.json()[0]["actual_performance"] == "Gioi"
    assert r_g3.json()[3]["actual_performance"] == "Yeu"
    assert set(r_g3.json()[0]["stage_predictions"].keys()) == {"stage1", "stage2", "stage3"}

    # Check history of first student contains stage1, stage2, stage3
    detail = isolated_client.get(f"/students/{class_12a1[0]['id']}/gradebook").json()
    stages_seen = {h["stage_used"] for h in detail["history"]}
    assert stages_seen == {"stage1", "stage2", "stage3"}
