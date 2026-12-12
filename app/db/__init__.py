"""SQLite database package for students, gradebooks, and prediction history."""

from app.db.database import (
    bulk_update_class_grades,
    create_student,
    get_connection,
    get_student_gradebook,
    init_db,
    list_students_with_gradebooks,
    resolve_sqlite_path,
    update_student_grades,
)

__all__ = [
    "resolve_sqlite_path",
    "get_connection",
    "init_db",
    "list_students_with_gradebooks",
    "get_student_gradebook",
    "create_student",
    "update_student_grades",
    "bulk_update_class_grades",
]
