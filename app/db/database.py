"""SQLite storage layer for DT11 multi-stage gradebooks and prediction history."""

from __future__ import annotations

import csv
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from app.core.config import settings
from app.core.features import (
    CATEGORICAL_FEATURES,
    DEFAULT_BASE_PROFILE,
    RAW_NUMERICAL_FEATURES,
    classify_performance,
)

if TYPE_CHECKING:
    from app.services.model_service import ModelService

DEMO_STUDENTS_META = [
    ("HS001", "Nguyễn Minh Anh", "12A1", None, None, None),
    ("HS002", "Trần Quốc Bảo", "12A1", None, None, None),
    ("HS003", "Lê Thảo Chi", "12A1", None, None, None),
    ("HS004", "Phạm Gia Huy", "12A1", None, None, None),
    ("HS005", "Hoàng Ngọc Khánh", "12A2", 15.0, None, None),
    ("HS006", "Vũ Đức Long", "12A2", 11.5, None, None),
    ("HS007", "Đặng Thu Minh", "12A2", 8.0, None, None),
    ("HS008", "Bùi Tuấn Nam", "12A2", 14.0, None, None),
    ("HS009", "Đỗ Hải Phong", "12A3", 7.0, 6.5, None),
    ("HS010", "Ngô Phương Quỳnh", "12A3", 17.0, 17.5, None),
    ("HS011", "Tạ Quang Sơn", "12A3", 12.0, 13.0, None),
    ("HS012", "Lý Bảo Trâm", "12A3", 15.0, 15.5, None),
]

ACADEMIC_YEAR_DEFAULT = "2025-2026"


def resolve_sqlite_path(db_url: str | None = None) -> str:
    """Convert DATABASE_URL (e.g. sqlite:///data/app.db) into a filesystem path."""
    url = db_url or settings.DATABASE_URL
    if url.startswith("sqlite:///"):
        raw_path = url[len("sqlite:///") :]
    elif url.startswith("sqlite://"):
        raw_path = url[len("sqlite://") :]
    else:
        raw_path = url

    if raw_path != ":memory:":
        Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
    return raw_path


def get_connection(db_url: str | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with foreign_keys and WAL mode enabled."""
    db_path = resolve_sqlite_path(db_url)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    if db_path != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _compute_current_stage(g1: float | None, g2: float | None) -> int:
    if g1 is None and g2 is None:
        return 1
    if g1 is not None and g2 is None:
        return 2
    return 3


def _load_seed_profiles(count: int) -> list[dict[str, Any]]:
    csv_path = Path("data/student/student-mat.csv")
    profiles: list[dict[str, Any]] = []
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter=";")
            for idx, row in enumerate(reader):
                if idx >= count:
                    break
                prof: dict[str, Any] = {}
                for k in CATEGORICAL_FEATURES:
                    prof[k] = row[k]
                for k in RAW_NUMERICAL_FEATURES:
                    prof[k] = int(float(row[k]))
                profiles.append(prof)

    while len(profiles) < count:
        profiles.append(dict(DEFAULT_BASE_PROFILE))
    return profiles


def init_db(
    model_service: ModelService | None = None,
    db_url: str | None = None,
) -> None:
    """Initialize SQLite schema and seed demo students if empty."""
    conn = get_connection(db_url)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_code TEXT NOT NULL UNIQUE,
                full_name TEXT NOT NULL,
                class_name TEXT NOT NULL,
                school TEXT NOT NULL,
                sex TEXT NOT NULL,
                age INTEGER NOT NULL,
                studytime INTEGER NOT NULL,
                failures INTEGER NOT NULL,
                absences INTEGER NOT NULL,
                profile_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS gradebooks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL UNIQUE,
                academic_year TEXT NOT NULL DEFAULT '2025-2026',
                current_stage INTEGER NOT NULL DEFAULT 1 CHECK (current_stage IN (1, 2, 3)),
                g1 REAL CHECK (g1 IS NULL OR (g1 >= 0.0 AND g1 <= 20.0)),
                g2 REAL CHECK (g2 IS NULL OR (g2 >= 0.0 AND g2 <= 20.0)),
                g3 REAL CHECK (g3 IS NULL OR (g3 >= 0.0 AND g3 <= 20.0)),
                updated_by TEXT NOT NULL DEFAULT 'system',
                updated_at TEXT NOT NULL,
                CHECK (g2 IS NULL OR g1 IS NOT NULL),
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS prediction_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                stage_used TEXT NOT NULL CHECK (stage_used IN ('stage1', 'stage2', 'stage3')),
                predicted_label TEXT NOT NULL,
                confidence REAL NOT NULL,
                probabilities_json TEXT NOT NULL,
                model_version TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );
            """
        )

        existing = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        if existing == 0:
            _seed_demo_data(conn, model_service=model_service)
        conn.commit()
    finally:
        conn.close()


def _insert_prediction_snapshot(
    conn: sqlite3.Connection,
    student_id: int,
    profile: dict[str, Any],
    g1: float | None,
    g2: float | None,
    model_service: ModelService,
    created_at: str | None = None,
) -> dict[str, Any]:
    pred = model_service.predict_profile(profile, g1=g1, g2=g2)
    ts = created_at or _utc_now()
    conn.execute(
        """
        INSERT INTO prediction_history (
            student_id, stage_used, predicted_label, confidence,
            probabilities_json, model_version, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            student_id,
            pred["stage_used"],
            pred["predicted_label"],
            pred["confidence"],
            json.dumps(pred["probabilities"], ensure_ascii=False),
            pred["model_version"],
            ts,
        ),
    )
    return pred


def _seed_demo_data(
    conn: sqlite3.Connection,
    model_service: ModelService | None = None,
) -> None:
    profiles = _load_seed_profiles(len(DEMO_STUDENTS_META))
    now = _utc_now()

    for (code, full_name, class_name, g1, g2, g3), prof in zip(
        DEMO_STUDENTS_META, profiles
    ):
        cur = conn.execute(
            """
            INSERT INTO students (
                student_code, full_name, class_name, school, sex, age,
                studytime, failures, absences, profile_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                code,
                full_name,
                class_name,
                str(prof["school"]),
                str(prof["sex"]),
                int(prof["age"]),
                int(prof["studytime"]),
                int(prof["failures"]),
                int(prof["absences"]),
                json.dumps(prof, ensure_ascii=False),
                now,
            ),
        )
        student_id = cur.lastrowid
        current_stage = _compute_current_stage(g1, g2)
        conn.execute(
            """
            INSERT INTO gradebooks (
                student_id, academic_year, current_stage, g1, g2, g3, updated_by, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                student_id,
                ACADEMIC_YEAR_DEFAULT,
                current_stage,
                g1,
                g2,
                g3,
                "seed",
                now,
            ),
        )

        if model_service is not None and model_service.all_stages_loaded():
            # Seed progression snapshots so UI history immediately shows evolution
            _insert_prediction_snapshot(
                conn, student_id, prof, None, None, model_service, created_at=now
            )
            if g1 is not None:
                _insert_prediction_snapshot(
                    conn, student_id, prof, g1, None, model_service, created_at=now
                )
            if g2 is not None:
                _insert_prediction_snapshot(
                    conn, student_id, prof, g1, g2, model_service, created_at=now
                )


def _format_student_row(
    row: sqlite3.Row,
    stage_predictions: dict[str, str] | None = None,
) -> dict[str, Any]:
    probs = (
        json.loads(row["probabilities_json"])
        if row["probabilities_json"] is not None
        else None
    )
    g3_val = row["g3"]
    return {
        "id": row["id"],
        "student_code": row["student_code"],
        "full_name": row["full_name"],
        "class_name": row["class_name"],
        "school": row["school"],
        "sex": row["sex"],
        "age": row["age"],
        "studytime": row["studytime"],
        "failures": row["failures"],
        "absences": row["absences"],
        "academic_year": row["academic_year"],
        "current_stage": row["current_stage"],
        "g1": row["g1"],
        "g2": row["g2"],
        "g3": g3_val,
        "actual_performance": classify_performance(g3_val)
        if g3_val is not None
        else None,
        "updated_by": row["updated_by"],
        "updated_at": row["updated_at"],
        "stage_used": row["stage_used"],
        "predicted_label": row["predicted_label"],
        "confidence": row["confidence"],
        "probabilities": probs,
        "stage_predictions": stage_predictions or {},
        "model_version": row["model_version"],
    }


def list_students_with_gradebooks(db_url: str | None = None) -> list[dict[str, Any]]:
    """Return all students joined with their gradebook and latest prediction snapshot."""
    conn = get_connection(db_url)
    try:
        rows = conn.execute(
            """
            SELECT
                s.id, s.student_code, s.full_name, s.class_name,
                s.school, s.sex, s.age, s.studytime, s.failures, s.absences,
                g.academic_year, g.current_stage, g.g1, g.g2, g.g3,
                g.updated_by, g.updated_at,
                ph.stage_used, ph.predicted_label, ph.confidence,
                ph.probabilities_json, ph.model_version
            FROM students s
            JOIN gradebooks g ON g.student_id = s.id
            LEFT JOIN prediction_history ph ON ph.id = (
                SELECT p2.id FROM prediction_history p2
                WHERE p2.student_id = s.id
                ORDER BY p2.id DESC
                LIMIT 1
            )
            ORDER BY s.student_code ASC
            """
        ).fetchall()
        hist_rows = conn.execute(
            """
            SELECT student_id, stage_used, predicted_label
            FROM prediction_history
            ORDER BY id ASC
            """
        ).fetchall()
        stage_preds_by_student: dict[int, dict[str, str]] = {}
        for h in hist_rows:
            sid = int(h["student_id"])
            stage_preds_by_student.setdefault(sid, {})[h["stage_used"]] = h["predicted_label"]

        return [
            _format_student_row(r, stage_preds_by_student.get(int(r["id"])))
            for r in rows
        ]
    finally:
        conn.close()


def get_student_gradebook(
    student_id: int, db_url: str | None = None
) -> dict[str, Any] | None:
    """Return detailed gradebook, base profile, and full prediction history for one student."""
    conn = get_connection(db_url)
    try:
        row = conn.execute(
            """
            SELECT
                s.id, s.student_code, s.full_name, s.class_name,
                s.school, s.sex, s.age, s.studytime, s.failures, s.absences,
                s.profile_json,
                g.academic_year, g.current_stage, g.g1, g.g2, g.g3,
                g.updated_by, g.updated_at,
                ph.stage_used, ph.predicted_label, ph.confidence,
                ph.probabilities_json, ph.model_version
            FROM students s
            JOIN gradebooks g ON g.student_id = s.id
            LEFT JOIN prediction_history ph ON ph.id = (
                SELECT p2.id FROM prediction_history p2
                WHERE p2.student_id = s.id
                ORDER BY p2.id DESC
                LIMIT 1
            )
            WHERE s.id = ?
            """,
            (student_id,),
        ).fetchone()
        if row is None:
            return None

        history_rows = conn.execute(
            """
            SELECT id, stage_used, predicted_label, confidence,
                   probabilities_json, model_version, created_at
            FROM prediction_history
            WHERE student_id = ?
            ORDER BY id ASC
            """,
            (student_id,),
        ).fetchall()

        history = [
            {
                "id": h["id"],
                "stage_used": h["stage_used"],
                "predicted_label": h["predicted_label"],
                "confidence": h["confidence"],
                "probabilities": json.loads(h["probabilities_json"]),
                "model_version": h["model_version"],
                "created_at": h["created_at"],
            }
            for h in history_rows
        ]

        stage_preds = {h["stage_used"]: h["predicted_label"] for h in history}
        detail = _format_student_row(row, stage_preds)
        detail["profile"] = json.loads(row["profile_json"])
        detail["history"] = history
        return detail
    finally:
        conn.close()


def create_student(
    student_code: str,
    full_name: str,
    class_name: str,
    profile: dict[str, Any],
    model_service: ModelService,
    academic_year: str = ACADEMIC_YEAR_DEFAULT,
    db_url: str | None = None,
) -> dict[str, Any]:
    """Create a new student, initialize an empty gradebook, and run Stage 1 prediction."""
    merged = dict(DEFAULT_BASE_PROFILE)
    for k, v in profile.items():
        if v is not None and k in DEFAULT_BASE_PROFILE:
            merged[k] = v

    now = _utc_now()
    conn = get_connection(db_url)
    try:
        cur = conn.execute(
            """
            INSERT INTO students (
                student_code, full_name, class_name, school, sex, age,
                studytime, failures, absences, profile_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                student_code,
                full_name,
                class_name,
                str(merged["school"]),
                str(merged["sex"]),
                int(merged["age"]),
                int(merged["studytime"]),
                int(merged["failures"]),
                int(merged["absences"]),
                json.dumps(merged, ensure_ascii=False),
                now,
            ),
        )
        student_id = cur.lastrowid
        conn.execute(
            """
            INSERT INTO gradebooks (
                student_id, academic_year, current_stage, g1, g2, g3, updated_by, updated_at
            ) VALUES (?, ?, 1, NULL, NULL, NULL, 'system', ?)
            """,
            (student_id, academic_year, now),
        )
        _insert_prediction_snapshot(
            conn, student_id, merged, None, None, model_service, created_at=now
        )
        conn.commit()
    finally:
        conn.close()

    detail = get_student_gradebook(student_id, db_url=db_url)
    assert detail is not None
    return detail


def update_student_grades(
    student_id: int,
    g1: float | None,
    g2: float | None,
    g3: float | None,
    updated_by: str,
    model_service: ModelService,
    db_url: str | None = None,
) -> dict[str, Any] | None:
    """Update student grades, auto-route inference when appropriate, and record history."""
    if g2 is not None and g1 is None:
        raise ValueError("Không thể lưu G2 khi chưa có điểm G1")
    if g3 is not None and (g1 is None or g2 is None):
        raise ValueError("Không thể lưu G3 khi chưa có đầy đủ điểm G1 và G2")

    conn = get_connection(db_url)
    try:
        row = conn.execute(
            "SELECT profile_json FROM students WHERE id = ?", (student_id,)
        ).fetchone()
        if row is None:
            return None

        profile = json.loads(row["profile_json"])
        current_stage = _compute_current_stage(g1, g2)
        now = _utc_now()

        conn.execute(
            """
            UPDATE gradebooks
            SET current_stage = ?, g1 = ?, g2 = ?, g3 = ?, updated_by = ?, updated_at = ?
            WHERE student_id = ?
            """,
            (current_stage, g1, g2, g3, updated_by, now, student_id),
        )

        # Run auto-routed inference to record prediction snapshot (before G3 is finalized,
        # or final Stage 3 comparison snapshot alongside G3)
        _insert_prediction_snapshot(
            conn, student_id, profile, g1, g2, model_service, created_at=now
        )
        conn.commit()
    finally:
        conn.close()

    return get_student_gradebook(student_id, db_url=db_url)


def bulk_update_class_grades(
    class_name: str,
    semester: str,
    grades: list[dict[str, Any]],
    updated_by: str,
    model_service: ModelService,
    db_url: str | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """Atomically update one semester's grades for 100% of students in a class."""
    if semester not in ("g1", "g2", "g3"):
        raise ValueError(f"Kỳ học không hợp lệ: {semester}")

    conn = get_connection(db_url)
    try:
        rows = conn.execute(
            """
            SELECT s.id, s.student_code, s.profile_json, g.g1, g.g2, g.g3
            FROM students s
            JOIN gradebooks g ON g.student_id = s.id
            WHERE s.class_name = ?
            ORDER BY s.student_code ASC
            """,
            (class_name,),
        ).fetchall()

        if not rows:
            raise LookupError(f"Không tìm thấy học sinh nào thuộc lớp '{class_name}'")

        expected_by_id = {int(r["id"]): r for r in rows}
        score_by_id = {int(g["student_id"]): float(g["score"]) for g in grades}

        missing_ids = [sid for sid in expected_by_id if sid not in score_by_id]
        extra_ids = [sid for sid in score_by_id if sid not in expected_by_id]
        if missing_ids:
            missing_codes = [expected_by_id[sid]["student_code"] for sid in missing_ids]
            raise ValueError(
                f"Phải nhập đủ 100% học sinh của lớp {class_name}. Còn thiếu: {', '.join(missing_codes)}"
            )
        if extra_ids:
            raise ValueError(
                f"Danh sách chứa student_id không thuộc lớp {class_name}: {extra_ids}"
            )

        now = _utc_now()
        updates: list[tuple[int, dict[str, Any], float | None, float | None, float | None]] = []

        for sid, row in expected_by_id.items():
            g1, g2, g3 = row["g1"], row["g2"], row["g3"]
            new_score = score_by_id[sid]
            code = row["student_code"]

            if semester == "g1":
                if g1 is not None:
                    raise ValueError(f"Học sinh {code} đã chốt điểm G1 trước đó")
                g1 = new_score
            elif semester == "g2":
                if g1 is None:
                    raise ValueError(f"Học sinh {code} chưa có điểm G1 nên không thể nhập G2")
                if g2 is not None:
                    raise ValueError(f"Học sinh {code} đã chốt điểm G2 trước đó")
                g2 = new_score
            else:
                if g1 is None or g2 is None:
                    raise ValueError(
                        f"Học sinh {code} chưa đủ điểm G1 và G2 nên không thể nhập G3"
                    )
                if g3 is not None:
                    raise ValueError(f"Học sinh {code} đã chốt điểm G3 trước đó")
                g3 = new_score

            updates.append((sid, json.loads(row["profile_json"]), g1, g2, g3))

        stage_used = "stage2" if semester == "g1" else "stage3"

        for sid, profile, g1, g2, g3 in updates:
            current_stage = _compute_current_stage(g1, g2)
            conn.execute(
                """
                UPDATE gradebooks
                SET current_stage = ?, g1 = ?, g2 = ?, g3 = ?, updated_by = ?, updated_at = ?
                WHERE student_id = ?
                """,
                (current_stage, g1, g2, g3, updated_by, now, sid),
            )
            _insert_prediction_snapshot(
                conn, sid, profile, g1, g2, model_service, created_at=now
            )

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    all_rows = list_students_with_gradebooks(db_url=db_url)
    class_rows = [r for r in all_rows if r["class_name"] == class_name]
    return class_rows, stage_used
