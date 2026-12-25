"""Storage: SQLite on your own computer, or Postgres when DATABASE_URL is set.

Online, the database is shared with another app, so everything here stays in its own
Postgres schema and nothing outside that schema is read or changed.
"""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

PG_SCHEMA = "chatr_sarvam"
TABLES = """
CREATE TABLE IF NOT EXISTS teachers (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, salt BLOB NOT NULL, password BLOB NOT NULL,
    demo_until INTEGER NOT NULL DEFAULT 0);
CREATE UNIQUE INDEX IF NOT EXISTS one_teacher_per_name ON teachers (lower(name));
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY, teacher_id INTEGER NOT NULL REFERENCES teachers(id), expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY, teacher_id INTEGER REFERENCES teachers(id), name TEXT NOT NULL, class_level INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS pages (
    id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id),
    media_type TEXT NOT NULL, status TEXT NOT NULL, readings TEXT NOT NULL DEFAULT '[]', upload_id TEXT,
    created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS photos (
    page_id INTEGER PRIMARY KEY REFERENCES pages(id), photo BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id),
    page_id INTEGER NOT NULL REFERENCES pages(id), question TEXT NOT NULL, answer TEXT NOT NULL,
    concept TEXT, correct INTEGER NOT NULL)
"""


def folder():
    path = Path(os.environ.get("DATA_DIR", "data"))
    path.mkdir(parents=True, exist_ok=True)
    return path


class _Postgres:
    """Lets the same SQL, written with ? marks, run on Postgres."""

    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, values=()):
        return self.connection.execute(sql.replace("?", "%s"), values)


@contextmanager
def connect():
    """One transaction: saved if the block finishes, undone if it fails."""
    if url := os.environ.get("DATABASE_URL"):
        with psycopg.connect(url, row_factory=dict_row, connect_timeout=10,
                             options=f"-c search_path={PG_SCHEMA}") as connection:
            yield _Postgres(connection)
        return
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
        tables = TABLES
        if isinstance(db, _Postgres):
            db.execute(f"CREATE SCHEMA IF NOT EXISTS {PG_SCHEMA}")
            tables = tables.replace("id INTEGER PRIMARY KEY,", "id SERIAL PRIMARY KEY,").replace("BLOB", "BYTEA")
            tables = tables.replace("page_id SERIAL", "page_id INTEGER")
        for statement in tables.split(";"):
            db.execute(statement)
        # Columns added since the first version.
        for table, column, kind in (("pages", "upload_id", "TEXT"),
                                    ("students", "teacher_id", "INTEGER REFERENCES teachers(id)"),
                                    ("teachers", "demo_until", "INTEGER NOT NULL DEFAULT 0")):
            if isinstance(db, _Postgres):
                db.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {kind}")
            elif column not in {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_page_per_upload ON pages (upload_id)")
        # A page still being read when the server stopped will never finish.
        db.execute("UPDATE pages SET status = 'failed' WHERE status = 'reading'")


def time_text(days_ago=0):
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%Y-%m-%d %H:%M:%S")


def photo(page_id):
    with connect() as db:
        row = db.execute("SELECT photo FROM photos WHERE page_id = ?", (page_id,)).fetchone()
    return bytes(row["photo"]) if row else None


def history(db, student_id):
    rows = db.execute("SELECT concept, correct FROM answers WHERE student_id = ? AND concept IS NOT NULL ORDER BY id",
                      (student_id,))
    return [(row["concept"], bool(row["correct"])) for row in rows]


def class_history(db, teacher_id):
    """Every child's history, by child, in one query."""
    result = {}
    for row in db.execute("""SELECT student_id, concept, correct FROM answers JOIN students ON students.id = student_id
                             WHERE teacher_id = ? AND concept IS NOT NULL ORDER BY answers.id""", (teacher_id,)):
        result.setdefault(row["student_id"], []).append((row["concept"], bool(row["correct"])))
    return result


def finish_reading(page_id, status, readings=()):
    with connect() as db:
        db.execute("UPDATE pages SET status = ?, readings = ? WHERE id = ?",
                   (status, json.dumps(list(readings), ensure_ascii=False), page_id))
