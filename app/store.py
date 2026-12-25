"""SQLite storage. Photos are kept beside the database, outside git."""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, class_level INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS pages (
    id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id),
    media_type TEXT NOT NULL, status TEXT NOT NULL, readings TEXT NOT NULL DEFAULT '[]', upload_id TEXT,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id),
    page_id INTEGER NOT NULL REFERENCES pages(id), question TEXT NOT NULL, answer TEXT NOT NULL,
    concept TEXT, correct INTEGER NOT NULL);
"""


def folder():
    path = Path(os.environ.get("DATA_DIR", "data"))
    path.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def connect():
    db = sqlite3.connect(folder() / "app.db", timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def set_up():
    with connect() as db:
        db.executescript(SCHEMA)
        if "upload_id" not in {row["name"] for row in db.execute("PRAGMA table_info(pages)")}:
            db.execute("ALTER TABLE pages ADD COLUMN upload_id TEXT")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_page_per_upload ON pages (upload_id)")
        # A page still being read when the server stopped will never finish.
        db.execute("UPDATE pages SET status = 'failed' WHERE status = 'reading'")


def photo_path(page_id):
    return folder() / f"page-{int(page_id)}"


def history(db, student_id):
    rows = db.execute("SELECT concept, correct FROM answers WHERE student_id = ? AND concept IS NOT NULL ORDER BY id",
                      (student_id,))
    return [(row["concept"], bool(row["correct"])) for row in rows]


def finish_reading(page_id, status, readings=()):
    with connect() as db:
        db.execute("UPDATE pages SET status = ?, readings = ? WHERE id = ?",
                   (status, json.dumps(list(readings), ensure_ascii=False), page_id))
