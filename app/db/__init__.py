"""SQLAlchemy database package for students, gradebooks, and prediction history."""

from app.db.database import (
    bulk_update_class_grades,
    check_db_connection,
    create_student,
    get_engine,
    get_student_gradebook,
    init_db,
    list_students_with_gradebooks,
    resolve_sqlite_path,
    update_student_grades,
)

__all__ = [
    "resolve_sqlite_path",
    "get_engine",
    "check_db_connection",
    "init_db",
    "list_students_with_gradebooks",
    "get_student_gradebook",
    "create_student",
    "update_student_grades",
    "bulk_update_class_grades",
]
